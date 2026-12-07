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

from mirai.morph_drivers import same_source
from mirai.morph_targets import MAX_TARGETS, REST_WEIGHT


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
        )
        for lid, name, weight, current in app.morph_target_rows()
    )
    options = (("—", None),) + tuple(app.morph_driver_options())
    driver = app.morph_driver()
    current = "—"
    if driver is not None:
        current = next((label for label, d in options[1:] if same_source(d, driver)), None) or "tot"
    return MorphPanelState(
        object_name=app.morph_document_object.name,
        rows=rows,
        view_open=view_open,
        object_mode=app.selection.mode.name == "OBJECT",
        follow_options=options,
        current_follow=current,
    )
