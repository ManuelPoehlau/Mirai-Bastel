"""Bone- und Skin-Panel, reine Logik (Bone tool 01, 2026-11-17, AD-028 Nachtrag; Layout und Texte `PROVISIONAL`).

Kein pyglet, kein imgui: nur Lesen über die öffentlichen `Application`-Zugriffe. Das Panel zeichnet `state(app)` und ruft bei
einer Eingabe dieselben Wege wie die Tasten bzw. das Werkzeug (`start_bone_chain`, `edit_bone`, `rename_bone`,
`select_bone`, `set_bones_hidden`, `delete_bone`, `fill_weights_value`, `set_weight_value`, `mirror_bones`,
`mirror_weights_value`); es hält keinen
Dokumentzustand (AD-030). Jede Änderung ist ein Undo-Schritt, jede Ablehnung steht in der Statuszeile; `*_blocker` sagt
vorab, warum etwas gerade nicht geht (das Panel graut den Knopf aus).

Knochen stehen weiter im Outliner; das Panel zeigt den aktuellen Knochen (Name, Parent, Kopf, Spitze, Roll, Ausblenden,
Löschen), die Verbindung starrer Teile (AD-036: die gewählten Objekte folgen dem aktuellen Knochen / folgen keinem) und
die Skinning-Aktionen (Füllen aus Auswahl mit Breite, Gewicht setzen mit Wert, Gewichtsansicht).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from core import SelectionMode
from mirai import jaw_controls as jc
from mirai import lid_controls as lc
from mirai import morph_drivers as md
from mirai.interaction import commands
from mirai.interaction.tools import resolve_selection_vertices
from mirai.soft_selection import RADIUS_STEPS_PERCENT


@dataclass(frozen=True)
class BoneDetail:
    id: object
    name: str
    parent: object  # BoneId | None
    parent_name: str | None
    head: tuple
    tail: tuple
    length: float
    roll_degrees: float
    hidden: bool


@dataclass(frozen=True)
class BoneRow:
    id: object
    name: str
    depth: int
    current: bool
    hidden: bool


@dataclass(frozen=True)
class BonePanelState:
    rows: tuple[BoneRow, ...]
    current: BoneDetail | None
    parent_choices: tuple[tuple[object, str], ...]  # (BoneId | None, Name): ohne den Knochen selbst und seine Kinder
    posed: bool
    edit_blocker: str | None
    chain_active: bool
    chain_blocker: str | None
    chain_snap: bool
    chain_parent_name: str | None  # Parent, den „Kette starten“ vergäbe (der aktuelle Knochen)
    selected_points: int
    soft_on: bool
    weight_view: bool
    falloff_percent: float  # Startbreite: die Soft-Radius-Stufe (wie die Taste)
    chain_axis: str  # Achsenzwang der Spitze: "free" | "x" | "y" | "z" | "object" (Bone-Werkzeug 02)
    axis_object: str | None  # das Objekt, dessen Achse „Objekt-Achse“ und der Knopf „Ausrichten“ nehmen (None = keins)
    align_blocker: str | None  # warum „Ausrichten“ gerade nicht geht (None = es geht)
    link_blocker: str | None = None  # AD-036: warum „folgt Knochen“ / „Lösen“ gerade nicht gehen (None = sie gehen)
    weight_room_open: bool = False  # AD-041: der Weight Room ist offen
    weight_room_blocker: str | None = None  # AD-041: warum „Gewichte malen …“ gerade nicht geht (None = es geht)
    pair_text: str | None = None  # AD-041 §6: Paar-Status des aktuellen Knochens („Paar: 'Lid_Rechts'“, warum nicht)
    mirror_blocker: str | None = None  # warum „Knochen spiegeln“ gerade nicht geht (None = es geht)
    weights_mirror_blocker: str | None = None  # warum „Gewichte spiegeln (L → R)“ nicht geht (None = es geht)
    weights_mirror_all_blocker: str | None = None  # dasselbe für „Alle Paare“
    lids: "LidPanelState | None" = None  # AD-043 slice 3: der Abschnitt „Lider“ (None = kein Rig)
    jaw: "JawPanelState | None" = None  # AD-044 slice 3: der Abschnitt „Kiefer“ (None = kein Rig)

    @property
    def has_bones(self) -> bool:
        return bool(self.rows)

    @property
    def count_text(self) -> str:
        n = len(self.rows)
        return f"{n} Knochen" if n != 1 else "1 Knochen"

    @property
    def can_edit(self) -> bool:
        return self.current is not None and self.edit_blocker is None

    @property
    def can_weights(self) -> bool:
        """Grob: es gibt einen Knochen und keine Interaktion läuft. Die feinen Ablehnungen (Objektebene, Symmetrie,
        keine Auswahl) kommen aus `Application` in die Statuszeile, wie bei den Tasten."""
        return self.current is not None and not self.chain_active  # (Gewichte gehen auch in der Pose, AD-028 §7.1)


def selected_point_count(app) -> int:
    """Die Punkte der Auswahl (Ecken gewählter Kanten und Flächen mit), die „Füllen aus Auswahl“ als Seeds nimmt; 0 auf
    Objektebene (AD-041 §3.4)."""
    selection = app.selection
    if selection.mode is SelectionMode.OBJECT:
        return 0
    return len(resolve_selection_vertices(app.scene.mesh, selection, selection.mode))


def _tree_rows(rig, current, hidden) -> tuple[BoneRow, ...]:
    """Die Knochen als Baum (Wurzeln und Geschwister nach Id), mit Einrückungstiefe."""
    rows: list[BoneRow] = []

    def walk(bone_id, depth: int) -> None:
        bone = rig.bone(bone_id)
        rows.append(BoneRow(bone_id, bone.name, depth, bone_id == current, bone_id in hidden))
        for child in rig.children(bone_id):
            walk(child, depth + 1)

    for bone in rig.bones:
        if bone.parent is None:
            walk(bone.id, 0)
    return tuple(rows)


def bone_rows(rig, current) -> tuple[BoneRow, ...]:
    """Die Knochen als Baum für eine Liste (auch das Weight-Room-Panel, AD-041 §7)."""
    return _tree_rows(rig, current, rig.hidden_ids())


def state(app) -> BonePanelState:
    rig = app.scene.rig
    current_id = app.current_bone
    rows: tuple[BoneRow, ...] = ()
    detail = None
    choices: tuple = ()
    if rig is not None and rig.bones:
        hidden = rig.hidden_ids()
        rows = _tree_rows(rig, current_id, hidden)
        if current_id is not None:
            b = rig.bone(current_id)
            detail = BoneDetail(
                id=b.id,
                name=b.name,
                parent=b.parent,
                parent_name=None if b.parent is None else rig.bone(b.parent).name,
                head=b.head,
                tail=b.tail,
                length=b.length,
                roll_degrees=math.degrees(b.roll),
                hidden=b.hidden,
            )
            choices = ((None, "(keiner, Wurzel)"),) + tuple(
                (o.id, o.name) for o in rig.bones if o.id != b.id and b.id not in rig.ancestors(o.id)
            )
    selected = selected_point_count(app)
    soft = app.soft_settings
    return BonePanelState(
        rows=rows,
        current=detail,
        parent_choices=choices,
        posed=app.posed,
        edit_blocker=app.bone_edit_blocker,
        chain_active=app.bone_chain_active,
        chain_blocker=app.bone_chain_blocker,
        chain_snap=app.bone_chain_snap,
        chain_parent_name=None if current_id is None else app.current_bone_name,
        selected_points=selected,
        soft_on=soft.enabled,
        weight_view=app.weight_view,
        falloff_percent=float(RADIUS_STEPS_PERCENT[soft.radius_step]),
        chain_axis=app.bone_chain_axis,
        axis_object=app.bone_axis_object_name,
        align_blocker=app.bone_align_blocker,
        link_blocker=app.bone_link_blocker,
        weight_room_open=app.weight_room_open,
        weight_room_blocker=None if app.weight_room_open else app.weight_room_refusal(),
        pair_text=app.bone_pair_text,
        mirror_blocker=app.bone_mirror_blocker,
        weights_mirror_blocker=app.weights_mirror_blocker(False),
        weights_mirror_all_blocker=app.weights_mirror_blocker(True),
        lids=lid_panel_state(app) if rig is not None and rig.bones else None,
        jaw=jaw_panel_state(app) if rig is not None and rig.bones else None,
    )


# -- AD-043 slice 3: der Abschnitt „Lider“ (Texte und Anordnung `PROVISIONAL`; Mirai UX gestaltet später) --------------


@dataclass(frozen=True)
class LidSlider:
    """Ein Regler: der Slot für `Application.set_lid_value`, seine Beschriftung und sein Wert (ganze Prozent)."""

    slot: tuple
    label: str
    value: int
    #: AD-046 §14.2: der Key-Zustand dieses Reglers bei diesem Bild (`Application.animation_key_state`) - der Diamant
    key_state: str = "none"


@dataclass(frozen=True)
class LidEyeRow:
    """Eine Lid-Einrichtung unter „Einrichten“ (ein Auge): die Knochen, der Stand der Übernahme, was die Knöpfe gerade
    sperrt, die Lidknochen mit Handdrehung (Review-Bedingung B) und die Warnungen."""

    eye: object  # BoneId
    eye_name: str
    side: str
    upper: object  # BoneId | None
    upper_name: str | None
    lower: object  # BoneId | None
    lower_name: str | None
    captured_text: str
    capture_blocker: str | None
    mirror_label: str
    mirror_blocker: str | None
    manual: tuple[tuple[object, str], ...]  # (BoneId, Name) der Lidknochen, deren Handdrehung nicht die Ruhe ist
    warnings: tuple[str, ...]
    #: AD-048 §13: wie weit Ober- / Unterlid dem Blick folgen, `(hoch, runter)` in 0…1 (die Vorschau beim Ziehen inklusive)
    upper_follow: tuple[float, float] = (0.0, 0.0)
    lower_follow: tuple[float, float] = (0.0, 0.0)


@dataclass(frozen=True)
class LidPanelState:
    sliders: tuple[LidSlider, ...]
    eyes: tuple[LidEyeRow, ...]
    bone_choices: tuple[tuple[object, str], ...]  # alle Knochen (Id, Name), für Ober- / Unterlid
    eye_choices: tuple[tuple[object, str], ...]  # Knochen, die ein neues Auge sein können (noch kein Auge, kein Lid)
    posed: bool  # die Lider posieren das Rig gerade (§5.1)
    busy: str | None  # eine Interaktion läuft: Knöpfe, Einrichten und Keys gesperrt (der Text dazu)
    #: die Regler „Öffnen“ / Lid und „auf 0“ (Ansichtswerte): neben dem Weight Room frei, nur nicht im Strich (AD-041 §4)
    value_busy: str | None = None
    #: AD-045 §6: „2 Korrektur-Targets folgen“ (nur Anzeige; "" = keins)
    followers: str = ""

    @property
    def any_value(self) -> bool:
        """Ein Regler steht nicht auf 0 („Lider auf 0“ hat etwas zu tun)."""
        return any(s.value for s in self.sliders)


_WORDS = {"blink": "Blinzeln", "upper": "Oberlid", "lower": "Unterlid"}


def captured_text(eye: lc.EyeLids) -> str:
    """„Oberlid 38°, Unterlid 9°“ - oder „noch nicht übernommen“; ein zugewiesenes Lid ohne Stellung „geschlossen“ heißt
    „Unterlid nicht übernommen“ (es bewegt sich beim Blinzeln nicht)."""
    sides = [(word, s) for word, s in (("Oberlid", eye.upper), ("Unterlid", eye.lower)) if s is not None]
    if not any(s.closed_degrees is not None for _, s in sides):
        return "noch nicht übernommen"
    return ", ".join(
        f"{word} {s.closed_degrees:.0f}°" if s.closed_degrees is not None else f"{word} nicht übernommen"
        for word, s in sides
    )


def lid_panel_state(app) -> LidPanelState:
    rig = app.scene.rig
    ls = app.lid_state()
    counts = app.lid_eye_weight_counts() if ls.eyes else {}
    def keyed(slot) -> str:
        return app.animation_key_state(app.lid_channel(slot))

    sliders = [LidSlider(lc.BLINK, "Blinzeln", ls.blink, keyed(lc.BLINK))]
    for kind in lc.KINDS:
        for e in ls.eyes:
            value = {"blink": e.blink, "upper": e.upper_value, "lower": e.lower_value}[kind]
            sliders.append(LidSlider((e.eye, kind), f"{_WORDS[kind]} {e.side}", value, keyed((e.eye, kind))))
    rows = []
    for e in ls.eyes:
        warnings = []
        for s in (e.upper, e.lower):
            if s is not None and s.head_off:
                warnings.append(f"{s.name!r}: Kopf nicht in der Augenmitte – {lc.TEXT_HEAD_OFF}")
        for name, n in counts.get(e.eye, ()):
            warnings.append(f"{name!r}: {n} Punkt{'e' if n != 1 else ''} mit Gewicht auf {e.eye_name!r} – Lidpunkte gehören "
                            "nur auf ihren Lidknochen (Weight Room: Subtract auf dem Augenknochen)")
        other = {"L": "Rechts aus Links", "R": "Links aus Rechts"}.get(e.side, "Auf die Gegenseite spiegeln")
        rows.append(LidEyeRow(
            eye=e.eye, eye_name=e.eye_name, side=e.side,
            upper=None if e.upper is None else e.upper.bone, upper_name=None if e.upper is None else e.upper.name,
            lower=None if e.lower is None else e.lower.bone, lower_name=None if e.lower is None else e.lower.name,
            captured_text=captured_text(e),
            capture_blocker=app.lid_capture_blocker(e.eye),
            mirror_label=other,
            mirror_blocker=app.lid_mirror_blocker(e.eye),
            manual=tuple((s.bone, s.name) for s in (e.upper, e.lower) if s is not None and s.manual),
            warnings=tuple(warnings),
            upper_follow=(0.0, 0.0) if e.upper is None else e.upper.follow,
            lower_follow=(0.0, 0.0) if e.lower is None else e.lower.follow,
        ))
    taken = {b for c in rig.lid_controls for b in c.bone_ids()}
    owner = app.interaction_owner
    return LidPanelState(
        sliders=tuple(sliders),
        eyes=tuple(rows),
        bone_choices=tuple((b.id, b.name) for b in rig.bones),
        eye_choices=tuple((b.id, b.name) for b in rig.bones if b.id not in taken),
        posed=ls.posed,
        busy=None if owner is None else f"not while the {owner} interaction runs",
        value_busy=app.pose_value_blocker,
        followers=followers_text(app.morph_followers(md.LID_KINDS)),
    )


def set_lid(app, slot, value: int, quiet: bool = False) -> bool:
    """Ein Regler: beim Ziehen `quiet` (keine Statuszeile je Schritt), beim Loslassen einmal mit Statuszeile."""
    return app.set_lid_value(slot, int(value), quiet=quiet)


def lids_to_zero(app) -> bool:
    """„Lider auf 0“: jeder Regler, der nicht auf 0 steht, auf 0 (Ansichtswerte, kein Undo-Schritt; wie `6`, nur ohne die
    Pose und ohne die Werte zum Zurückholen)."""
    st = lid_panel_state(app)
    nonzero = [s.slot for s in st.sliders if s.value]
    if not nonzero:
        return False
    for slot in nonzero:
        if not app.set_lid_value(slot, 0, quiet=True):
            return False
    app.set_lid_value(nonzero[-1], 0)  # eine Statuszeile
    return True


def add_lid_eye(app, eye) -> bool:
    """Ein neues Auge unter „Einrichten“: die Lid-Einrichtung ohne Lider (die Lider wählt man danach einzeln)."""
    return app.assign_lid_bones(eye, None, None)


#: AD-048 §13: die zwei Folge-Regler je Lid (Index in `(hoch, runter)`, Beschriftung)
FOLLOW_SLIDERS = ((0, "folgt hoch"), (1, "folgt runter"))


def follow_percent(row: LidEyeRow, side: str) -> tuple[int, int]:
    """Die Folge eines Lids in ganzen Prozent (`side` „upper“ / „lower“)."""
    follow = row.upper_follow if side == "upper" else row.lower_follow
    return round(follow[0] * 100), round(follow[1] * 100)


def _follow_with(row: LidEyeRow, side: str, index: int, percent: int) -> tuple[float, float]:
    follow = list(row.upper_follow if side == "upper" else row.lower_follow)
    follow[index] = max(0, min(100, int(percent))) / 100.0
    return follow[0], follow[1]


def preview_lid_follow(app, row: LidEyeRow, side: str, index: int, percent: int) -> bool:
    """„folgt hoch / runter“ beim Ziehen: nur die Ansicht (kein Undo-Schritt)."""
    return app.preview_lid_follow(row.eye, side, _follow_with(row, side, index, percent))


def commit_lid_follow(app, row: LidEyeRow, side: str, index: int, percent: int) -> bool:
    """„folgt hoch / runter“ beim Loslassen: ein Undo-Schritt (beendet die Vorschau; der gespeicherte Wert: kein Schritt)."""
    return app.set_lid_follow(row.eye, side, _follow_with(row, side, index, percent))


def set_lid_bone(app, row: LidEyeRow, which: str, bone) -> bool:
    """Ober- (`which` = "upper") oder Unterlid (`"lower"`) eines Auges wählen (None = keins); das andere bleibt."""
    upper, lower = (bone, row.lower) if which == "upper" else (row.upper, bone)
    return app.assign_lid_bones(row.eye, upper, lower)


# -- AD-044 slice 3: der Abschnitt „Kiefer“ (Texte und Anordnung `PROVISIONAL`; Mirai UX gestaltet später) ------------


@dataclass(frozen=True)
class JawRow:
    """Eine Kiefer-Einrichtung: der Regler „Öffnen“ (ganze Prozent), der Stand der Übernahme, der Gleit-Verlauf (0–100,
    gespeichert und gezeigt - während des Ziehens die Vorschau), was „Offen übernehmen“ gerade sperrt, „Handdrehung aktiv“
    (Review-Bedingung B von AD-043) und die Warnungen."""

    bone: object  # BoneId
    name: str
    value: int
    captured: bool
    captured_text: str
    curve: int
    shown_curve: int
    capture_blocker: str | None
    manual: bool
    warnings: tuple[str, ...]
    #: AD-046 §12.3: der Key-Zustand von „Öffnen“ bei diesem Bild (`Application.jaw_open_key_state`) - der Diamant
    key_state: str = "none"


@dataclass(frozen=True)
class JawPanelState:
    jaws: tuple[JawRow, ...]
    bone_choices: tuple[tuple[object, str], ...]  # Knochen, die ein Kiefer werden können (keiner schon, kein Auge / Lid)
    posed: bool  # der Kiefer posiert das Rig gerade (§5)
    busy: str | None  # eine Interaktion läuft: Knöpfe, Einrichten und Keys gesperrt (der Text dazu)
    #: die Regler „Öffnen“ / Lid und „auf 0“ (Ansichtswerte): neben dem Weight Room frei, nur nicht im Strich (AD-041 §4)
    value_busy: str | None = None
    #: AD-045 §6: „1 Korrektur-Target folgt“ (nur Anzeige; "" = keins)
    followers: str = ""

    @property
    def any_value(self) -> bool:
        """Ein Regler „Öffnen“ steht nicht auf 0 („Kiefer auf 0“ hat etwas zu tun)."""
        return any(j.value for j in self.jaws)


#: Die Warnung „außerhalb der Symmetrieebene“ (§6, §10; `PROVISIONAL`).
TEXT_OFF_PLANE = ("Kiefer liegt nicht auf der Symmetrieebene – „Offen übernehmen“ macht nichts symmetrisch; "
                  "Kopf und Spitze in Ruhe auf die Ebene setzen")


def _comma(x: float, digits: int) -> str:
    return f"{x:.{digits}f}".replace(".", ",")


def jaw_captured_text(info: jc.JawInfo) -> str:
    """„Drehung 24°, Gleiten 0,033 = 8 % der Knochenlänge“ (§10) - oder „noch nicht übernommen“."""
    if not info.captured:
        return "noch nicht übernommen"
    return (f"Drehung {info.open_degrees:.0f}°, Gleiten {_comma(info.slide, 3)} = "
            f"{info.slide_ratio * 100.0:.0f} % der Knochenlänge")


def jaw_panel_state(app) -> JawPanelState:
    rig = app.scene.rig
    js = app.jaw_state()
    rows = []
    for j in js.controls:
        rows.append(JawRow(
            bone=j.bone, name=j.name, value=j.value, captured=j.captured, captured_text=jaw_captured_text(j),
            curve=round(j.curve * 100.0), shown_curve=round(j.shown_curve * 100.0),
            capture_blocker=app.jaw_capture_blocker(j.bone), manual=j.manual,
            warnings=(f"{j.name!r}: {TEXT_OFF_PLANE}",) if j.off_plane else (),
            key_state=app.jaw_open_key_state(j.bone),
        ))
    taken = {c.bone for c in rig.jaw_controls} | {b for c in rig.lid_controls for b in c.bone_ids()}
    owner = app.interaction_owner
    return JawPanelState(
        jaws=tuple(rows),
        bone_choices=tuple((b.id, b.name) for b in rig.bones if b.id not in taken),
        posed=js.posed,
        busy=None if owner is None else f"not while the {owner} interaction runs",
        value_busy=app.pose_value_blocker,
        followers=followers_text(app.morph_followers((md.JAW_OPEN,))),
    )


def followers_text(count: int) -> str:
    """AD-045 §6: der Hinweis unter „Lider“ / „Kiefer“."""
    if not count:
        return ""
    return f"{count} Korrektur-Target{'s' if count != 1 else ''} folg{'en' if count != 1 else 't'}"


def set_jaw(app, bone, value: int, quiet: bool = False) -> bool:
    """Der Regler „Öffnen“: beim Ziehen `quiet` (keine Statuszeile je Schritt), beim Loslassen einmal mit Statuszeile."""
    return app.set_jaw_value(bone, int(value), quiet=quiet)


def jaw_to_zero(app) -> bool:
    """„Kiefer auf 0“: jeder Regler „Öffnen“, der nicht auf 0 steht, auf 0 (Ansichtswerte, kein Undo-Schritt)."""
    nonzero = [bone for bone, _ in app.jaw_values.bones]
    if not nonzero:
        return False
    for bone in nonzero:
        if not app.set_jaw_value(bone, 0, quiet=True):
            return False
    app.set_jaw_value(nonzero[-1], 0)  # eine Statuszeile
    return True


def preview_jaw_curve(app, bone, percent: int) -> bool:
    """„Gleit-Verlauf“ beim Ziehen: nur die Ansicht (kein Undo-Schritt)."""
    return app.preview_jaw_curve(bone, int(percent) / 100.0)


def commit_jaw_curve(app, bone, percent: int) -> bool:
    """„Gleit-Verlauf“ beim Loslassen: ein Undo-Schritt (beendet die Vorschau; derselbe Wert wie gespeichert: kein
    Schritt, die gespeicherte Kurve zeigt wieder)."""
    return app.set_jaw_curve(bone, int(percent) / 100.0)


# -- Aktionen: ein Aufruf an Application, mit denselben Ablehnungen wie die Tasten -------------------------------------


#: Nachkommastellen der Zahlenfelder. ImGui liest beim Verlassen eines bearbeiteten Felds den angezeigten Text zurück:
#: was weniger als eine halbe Stelle abweicht, ist Rundung der Anzeige, keine Eingabe (sonst schriebe schon ein
#: Hineinklicken eine gerundete Kopie in den Knochen und einen Undo-Schritt).
POSITION_DECIMALS = 4
ROLL_DECIMALS = 2


def differs(old: float, new: float, decimals: int) -> bool:
    return abs(float(new) - float(old)) > 0.6 * 10.0 ** -decimals


def merge_vec(current: tuple, edits: dict) -> tuple:
    """`current` mit den bearbeiteten Komponenten `{0|1|2: Wert}`; die anderen bleiben, wie sie sind (kein Rundungsfehler
    des Zahlenfelds in einer Komponente, die niemand angefasst hat). Eine „Eingabe“, die nur das Anzeigebild des alten Werts
    ist, bleibt der alte Wert."""
    return tuple(
        float(edits[i]) if i in edits and differs(current[i], edits[i], POSITION_DECIMALS) else float(current[i])
        for i in range(3)
    )


def set_head(app, bone, current: tuple, edits: dict) -> bool:
    return app.edit_bone(bone, head=merge_vec(current, edits))


def set_tail(app, bone, current: tuple, edits: dict) -> bool:
    return app.edit_bone(bone, tail=merge_vec(current, edits))


def set_roll_degrees(app, bone, current_degrees: float, degrees: float) -> bool:
    if not differs(current_degrees, degrees, ROLL_DECIMALS):
        return False
    return app.edit_bone(bone, roll=math.radians(degrees))


def set_parent(app, bone, parent) -> bool:
    return app.edit_bone(bone, parent=parent)


#: Die Schalterstellungen für die Spitze: (Wert, Beschriftung); „Objekt-Achse“ = Blickachse bei Augen (Bone-Werkzeug 02).
AXIS_CHOICES = (("free", "frei"), ("x", "X"), ("y", "Y"), ("z", "Z"), ("object", "Objekt-Achse"))


def set_chain_axis(app, mode: str) -> None:
    app.bone_chain_axis = mode


def align_to_object_axis(app, bone) -> bool:
    return app.align_bone_to_object_axis(bone)


def open_weight_room(app) -> bool:
    """„Gewichte malen …“ (AD-041 W-1): der Weight Room öffnet (offen: er schließt)."""
    return app.close_weight_room() if app.weight_room_open else app.open_weight_room()


def mirror_bones(app) -> bool:
    """„Knochen spiegeln“ (AD-041 W-8): der aktuelle Knochen und seine Kinder auf die andere Seite (ein Undo-Schritt)."""
    return app.mirror_bones()


def mirror_weights(app, all_pairs: bool = False) -> bool:
    """„Gewichte spiegeln (L → R)“ (AD-041 §6): der rechte Knochen des Paars wird das Spiegelbild des linken (ein Undo-Schritt)."""
    return app.mirror_weights_value(all_pairs)


def toggle_weight_view(app) -> bool:
    return app.dispatch_command(commands.WEIGHT_VIEW_TOGGLE)


def step_bone(app, step: int) -> bool:
    """Der vorige / nächste Knochen (wie `Alt+J` / `Ctrl+Alt+J`: überspringt ausgeblendete)."""
    return app.dispatch_command(commands.BONE_NEXT if step > 0 else commands.BONE_PREVIOUS)
