"""Morph-Panel, reine Logik (AD-030 §13, Manu 2026-11-07, `PROVISIONAL`).

Kein pyglet, kein imgui: nur Lesen über die öffentlichen `Application.morph_*`-Zugriffe. Das Panel zeichnet `state(app)`
und ruft bei einem Klick dieselben Wege wie die Tasten (`select_morph_target`, `set_morph_weight`, `edit_morph_target`,
...); es hält keinen Dokumentzustand. Gewichte und Solo sind Ansicht (kein Undo, nicht gespeichert), Neu / Umbenennen /
Löschen je ein Undo-Schritt. Seit 2026-11-16 (Manu): Gewichte -100..200 %, mit der Szene gespeichert (`view_state`);
„In Basis backen“ macht die Mischung zur Ruheform (ein Undo-Schritt, der auch die Regler zurückholt).
Seit 2026-12-03 (Manu): „Auswahl auf Basis“ (Bearbeitungsansicht) und „Auswahl abspalten“ isolieren einen Teil des
aktuellen Ziels - Soft-Abfall und Maske gelten, je ein Undo-Schritt. „Aus OBJ“ (Manu 2026-12-03): eine OBJ-Datei, die dieses
Mesh verformt zeigt (gleiche Punkte in gleicher Reihenfolge), wird ein neues Ziel (`Application.import_morph_target`).
"""

from __future__ import annotations

from dataclasses import dataclass

from mirai.capture.regions import REGIONS, of_expression
from mirai.morph_drivers import COMBINE_WORDS, same_source, with_first, with_second
from mirai.morph_targets import MAX_TARGETS, REST_WEIGHT
from mirai.performer.vocabulary import german

from .capture_model import latin1


OWN = "eigene"
SEARCH_FROM = 9  # ab so vielen Zielen gibt es das Suchfeld (`PROVISIONAL`)


@dataclass(frozen=True)
class MorphRow:
    lid: object
    name: str
    weight: int
    current: bool
    editing: bool  # die Bearbeitungsansicht (Tab) zeigt dieses Ziel
    solo: bool
    #: AD-046 §14.2: der Key-Zustand des Gewichts bei diesem Bild (`Application.animation_key_state`) - der Diamant
    key_state: str = "none"
    #: AD-045 §6: das Gewicht folgt einer Quelle (K4: der Regler ist ausgegraut) und der Text dazu
    #: („‚Lid zu L‘ folgt Oberlid L (72 %)“ oder „… (tot: Knochen fehlt)“)
    driven: bool = False
    follows: str | None = None
    #: der Ausdruck der Aufnahme, der dieses Ziel bewegt („Lächeln links“), und die Gesichtsregion der Liste
    expression: str | None = None
    region: str = OWN


@dataclass(frozen=True)
class MorphPanelState:
    object_name: str
    rows: tuple[MorphRow, ...]
    view_open: bool  # die Bearbeitungsansicht eines Ziels ist das Edit-Objekt
    object_mode: bool  # Modus 4: "Bearbeiten" geht nur aus 1/2/3
    #: AD-045 §6: die Auswahl von „Folgt:“ - („—“, None) und je Quelle (Text, `core.MorphDriver`)
    follow_options: tuple = (("—", None),)
    #: was das aktuelle Ziel gerade folgt („—“ = nichts; eine tote Quelle mit ihrem Text)
    current_follow: str = "—"
    #: AD-053 §5.5: „und:“ - dieselbe Auswahl ohne die erste Quelle, jeder Eintrag schon die ganze neue Verknüpfung;
    #: leer, solange das Ziel nichts folgt
    second_options: tuple = ()
    current_second: str = "—"
    #: „Produkt“ / „Kleinster Wert“ (Text, Verknüpfung) - leer ohne zweite Quelle - und die geltende Regel
    combine_options: tuple = ()
    current_combine: str = ""
    #: „100 % × 60 % = 60 %“ (None: keine zwei lebenden Quellen)
    combination: str | None = None
    #: warum das aktuelle Ziel nichts folgen darf (es ist selbst eine Quelle), None = es darf
    follow_refusal: str | None = None

    @property
    def has_targets(self) -> bool:
        return bool(self.rows)

    @property
    def can_lifecycle(self) -> bool:
        """Neu / Umbenennen / Löschen laufen nur an der Basis (die Controller lehnen sie in der Ansicht ab)."""
        return not self.view_open

    @property
    def can_bake(self) -> bool:
        """„In Basis backen“: an der Basis, sobald ein Regler nicht auf 0 % steht (Manu 2026-11-16)."""
        return (self.can_lifecycle and any(r.weight != REST_WEIGHT for r in self.rows)
                and not any(r.driven and r.weight != REST_WEIGHT for r in self.rows))  # AD-045 §4: erst die Quelle auf 0

    @property
    def can_reset(self) -> bool:
        """„Auswahl auf Basis“: nur in der Bearbeitungsansicht eines Ziels, aus 1/2/3 (Manu 2026-12-03)."""
        return self.view_open and self.has_targets and not self.object_mode

    @property
    def can_split(self) -> bool:
        """„Auswahl abspalten“: aus der Basis oder der Ansicht (sie kehrt zur Basis zurück), aus 1/2/3, solange Platz ist."""
        return self.has_targets and not self.object_mode and len(self.rows) < MAX_TARGETS

    @property
    def can_create(self) -> bool:
        return self.can_lifecycle and len(self.rows) < MAX_TARGETS

    @property
    def can_import(self) -> bool:
        """„Aus OBJ“: wie „+ Neues Ziel“ nur an der Basis, solange Platz ist (Manu 2026-12-03)."""
        return self.can_create

    @property
    def can_edit(self) -> bool:
        """Der Knopf "Bearbeiten" (Tab): aus 1/2/3; "Zurück" in der Ansicht immer."""
        return self.view_open or not self.object_mode

    @property
    def count_text(self) -> str:
        return f"{len(self.rows)} / {MAX_TARGETS} Ziele"

    @property
    def header(self) -> str:
        editing = next((r for r in self.rows if r.editing), None)
        where = f"Ziel {editing.name!r} daneben" if editing is not None else "Basis"
        return f"{self.object_name} · {where}"

    @property
    def current(self) -> MorphRow | None:
        return next((r for r in self.rows if r.current), None)


def state(app) -> MorphPanelState:
    view_open = app.morph_view_open
    editing = app.morph_editing_target_name
    solo = app.morph_solo_target
    bound = _expressions(app)
    rows = tuple(
        MorphRow(
            lid=lid,
            name=name,
            weight=weight,
            current=current,
            editing=view_open and current and name == editing,
            solo=lid == solo,
            key_state=app.animation_key_state(app.morph_channel(lid)),
            driven=app.morph_driven(lid),
            follows=app.morph_follows_text(lid),
            expression=None if int(lid) not in bound else latin1(german(bound[int(lid)])),
            region=region_of(name, bound.get(int(lid))),
        )
        for lid, name, weight, current in app.morph_target_rows()
    )
    options = tuple(app.morph_driver_options())
    driver = app.morph_driver()
    current, second_label = "—", "—"
    second_options: tuple = ()
    combine_options: tuple = ()
    combination = None
    if driver is not None:
        second = driver.second
        current = _label(options, driver)
        second_label = "—" if second is None else _label(options, second)
        second_options = (("—", with_second(driver, None)),) + tuple(
            (label, with_second(driver, d)) for label, d in options if not same_source(d, driver))
        # eine neue erste Quelle behält die zweite; „—“ löst beide
        options = tuple((label, with_first(driver, d)) for label, d in options if not same_source(d, second))
        if second is not None:
            combine_options = tuple((word, with_second(driver, second, rule)) for rule, word in COMBINE_WORDS.items())
            combination = app.morph_combination_text(app.morph_current_target)
    return MorphPanelState(
        object_name=app.morph_document_object.name,
        rows=rows,
        view_open=view_open,
        object_mode=app.selection.mode.name == "OBJECT",
        follow_options=(("—", None),) + options,
        current_follow=current,
        second_options=second_options,
        current_second=second_label,
        combine_options=combine_options,
        current_combine="" if driver is None or driver.second is None else COMBINE_WORDS[driver.combine],
        combination=combination,
        follow_refusal=app.morph_link_refusal(),
    )


def _expressions(app) -> dict:
    """{LayerId als Zahl: Ausdruck} - was „Gesicht zuordnen“ mit den Zielen dieses Objekts verbunden hat."""
    head, bound = app.face_map.capture_bindings()
    if head is None or head != app.morph_document_object.id:
        return {}
    return {int(lid): name for name, lid in bound.items()}


def region_of(name: str, expression: str | None) -> str:
    """Die Region eines Ziels: sein Ausdruck, sonst der Anfang seines Namens („Brows_Up“), sonst „Eigene Ziele“."""
    return of_expression(expression or name[:1].lower() + name[1:]) or OWN


def groups(rows, search: str = "") -> tuple:
    """((Schlüssel, Titel, Zeilen), ...) in der Reihenfolge der Regionen; `search` passt auf Name, Ausdruck, Region."""
    want = search.strip().lower()
    out = []
    for key, title in (*REGIONS, (OWN, "Eigene Ziele")):
        found = tuple(r for r in rows if r.region == key and
                      (not want or want in r.name.lower() or want in (r.expression or "").lower()
                       or want in title.lower()))
        if found:
            out.append((key, title, found))
    return tuple(out)


def _label(options, source) -> str:
    return next((label for label, d in options if same_source(d, source)), None) or "tot"
