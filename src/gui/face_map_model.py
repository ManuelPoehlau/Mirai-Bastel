"""The Face Mapping panel's logic (AD-051 §5; AD-030: pure logic headless, `face_map_panel` only draws). Labels German;
every layout choice, colour and text `PROVISIONAL`.

The panel reads the room's state (`state(app)`) and calls `Application.face_map_action` (one call per button; History
steps per AD-051 §7) and `close_face_map`; it holds no document state.
"""

from __future__ import annotations

from dataclasses import dataclass

from mirai import character_propose as cp
from mirai import face_mapping as fm
from mirai.controllers import face_map_characters as fmc
from mirai.controllers import face_map_regions as fmr
from mirai.controllers import face_map_room as fr
from mirai.face_retarget import regions as rgn
from mirai.paint.brush import RADIUS_STEPS_PERCENT
from mirai.morph_targets import morph_target_ids
from mirai.performer import profile as pf
from mirai.performer.vocabulary import german

TITLE = "Gesicht zuordnen"
MENU_OPEN = "Gesicht zuordnen…"
MENU_CLOSE = "Gesicht zuordnen schließen"

#: list colours per look (RGBA 0..1; design §4.4: auto / artist / disabled / ⚠ / ?)
LOOK_RGBA = {
    fr.LOOK_AUTO: (0.45, 0.82, 1.0, 1.0),
    fr.LOOK_ARTIST: (1.0, 0.65, 0.25, 1.0),
    fr.LOOK_DISABLED: (0.55, 0.55, 0.58, 1.0),
    fr.LOOK_WARN: (1.0, 0.9, 0.2, 1.0),
    fr.LOOK_TRACKED: (0.95, 0.45, 0.95, 1.0),
    fr.LOOK_CONFIRMED: (0.75, 0.95, 0.45, 1.0),
    "missing": (0.9, 0.35, 0.35, 1.0),
}
LOOK_WORDS = {
    fr.LOOK_AUTO: "Vorschlag", fr.LOOK_ARTIST: "gesetzt", fr.LOOK_DISABLED: "aus", fr.LOOK_WARN: "(!) Gruppe",
    fr.LOOK_TRACKED: "? nachgeführt", fr.LOOK_CONFIRMED: "bestätigt", "missing": "fehlt",
}
NEUTRAL_HINT = ("Nur für die Vorschau hier: das ruhige Gesicht der geladenen Aufnahme. Der neutrale Bereich für die "
                "Ausdrücke steht im Darsteller.")
PREVIEW_ROWS = tuple(fr.PREVIEW_LABELS.items())


@dataclass(frozen=True)
class Row:
    cid: int
    name: str
    landmark: str
    look: str
    enabled: bool
    reason: str
    differs: bool
    selected: bool
    has_rule: bool

    @property
    def word(self) -> str:
        return LOOK_WORDS.get(self.look, self.look)


@dataclass(frozen=True)
class RegionRow:
    """One row of the region list (AD-052 §6 item 3): with linked sides one row per R/L pair (named by its R side)."""

    name: str
    label: str
    rgb: tuple
    gain: float
    locked: bool
    corrections: int
    active: bool


@dataclass(frozen=True)
class RegionPanel:
    mode: str
    refusal: str | None
    display: str
    active: str
    link: bool
    rows: tuple
    hover: str
    mismatch: int | None
    brush_percent: float
    corrections: int
    unknown: tuple
    reattached: int


def region_panel(room) -> RegionPanel:
    regions = room.regions
    rows = []
    overrides = {} if regions is None else regions.override_of()
    counts: dict = {}
    for name in overrides.values():
        counts[name] = counts.get(name, 0) + 1
    link = True if regions is None else regions.link_sides
    for name in rgn.NAMES:
        if link and name.endswith("_L"):
            continue
        paired = link and name.endswith("_R")
        label = fm.region_family_label(name) if paired else fm.region_label(name)
        n = counts.get(name, 0) + (counts.get(fm.region_partner(name), 0) if paired else 0)
        active = room.active_region in ((name, fm.region_partner(name)) if paired else (name,))
        rows.append(RegionRow(name, label, fm.REGION_RGB[name], 1.0 if regions is None else regions.gain(name),
                              False if regions is None else regions.locked(name), n, active))
    hover = ""
    if room.region_hover is not None:
        name, value = room.region_hover
        hover = f"{fm.region_label(name)} · Wirkung {100.0 * value:.0f} %"
    return RegionPanel(
        mode=room.mode, refusal=room.regions_refusal(), display=room.region_display, active=room.active_region,
        link=link, rows=tuple(rows), hover=hover, mismatch=room.region_mismatch,
        brush_percent=RADIUS_STEPS_PERCENT[room.brush_radius_step], corrections=len(overrides),
        unknown=() if regions is None else regions.unknown_names(), reattached=room.region_reattached)


#: AD-053 §13 slice 2 / §21.2: what a character row says about its target - one word beside the expression's name, the
#: whole story in the tooltip (German, `PROVISIONAL`)
CHAR_STATE_LABELS = {fm.PROPOSED: "Vorschlag", fm.KEPT: "behalten", fm.CHAR_ARTIST: "gesetzt"}
CHAR_STATUS_LABELS = {fmc.DEAD: "Ziel fehlt", fmc.RENAMED: "umbenannt", cp.EDITED: "bearbeitet",
                      cp.TOPOLOGY_ONLY: "Topologie"}
#: a proposal measured from another frame than the one picked now (§21.2); a protected target is only told
OUTDATED, OUTDATED_PROTECTED = "veraltet", "Bild geändert"
NO_TARGET = "ohne Ziel"


@dataclass(frozen=True)
class CharacterRow:
    expression: str
    picked: bool
    layer_name: str | None
    state: str | None
    status: str | None
    outdated: str | None = None  # why the proposal no longer fits the profile
    by_hand: bool = False  # an existing target the artist bound: nothing was proposed, nothing to compare

    @property
    def label(self) -> str:
        return german(self.expression)

    @property
    def word(self) -> str:
        """The one word that matters now: a lost or renamed target, then an out-of-date shape, then who made it."""
        if self.state is None:
            return NO_TARGET
        if self.status in (fmc.DEAD, fmc.RENAMED):
            return CHAR_STATUS_LABELS[self.status]
        if self.outdated is not None:
            return OUTDATED if self.state == fm.PROPOSED else OUTDATED_PROTECTED
        if self.state != fm.KEPT and not self.by_hand and self.status in CHAR_STATUS_LABELS:
            return CHAR_STATUS_LABELS[self.status]
        return CHAR_STATE_LABELS[self.state]

    @property
    def tip(self) -> str:
        """The tooltip of the row's name (Latin-1)."""
        lines = [f"MediaPipe-Name: {self.expression}"]
        if self.layer_name is not None:
            lines.append(f"Morph-Ziel: {self.layer_name} ({CHAR_STATE_LABELS[self.state]})")
        if self.outdated is not None:
            lines.append(f"Der Vorschlag {_panel(self.outdated)}" if self.outdated.startswith("stammt")
                         else _panel(self.outdated[0].upper() + self.outdated[1:]))
        if self.status == fmc.RENAMED:
            lines.append("Das Morph-Ziel hat jetzt einen anderen Namen: 'Wieder verbinden'")
        return "\n".join(lines)

    @property
    def fetch_label(self) -> str:
        return "Neu holen" if self.has_entry else "Holen"

    @property
    def fetch_tip(self) -> str:
        if not self.has_entry:
            return "Macht aus deinem Gesicht ein Gollum-Ziel für diesen Ausdruck"
        if self.state == fm.PROPOSED and self.status in (cp.UNTOUCHED, cp.TOPOLOGY_ONLY, fmc.RENAMED):
            return "Holt die Form neu aus dem Darsteller-Profil, in dasselbe Ziel (Strg+Z nimmt es zurück)"
        return ("Holt die Form neu aus dem Darsteller-Profil. Dein jetziges Ziel bleibt, wie es ist: die neue Form "
                "wird ein eigenes Ziel und bekommt die Verbindung (Strg+Z nimmt es zurück)")

    @property
    def can_reconnect(self) -> bool:
        return self.status == fmc.RENAMED

    @property
    def has_entry(self) -> bool:
        return self.state is not None

    @property
    def can_keep(self) -> bool:
        return self.state == fm.PROPOSED

    @property
    def badge_rgba(self) -> tuple:
        if self.status == fmc.DEAD:
            return (0.9, 0.35, 0.35, 1.0)
        if self.status == fmc.RENAMED or (self.outdated is not None and self.state == fm.PROPOSED):
            return (1.0, 0.62, 0.35, 1.0)
        if self.status == cp.EDITED and not self.by_hand:
            return (1.0, 0.62, 0.35, 1.0)
        if self.status == cp.TOPOLOGY_ONLY:
            return (1.0, 0.9, 0.2, 1.0)
        if self.state in (fm.KEPT, fm.CHAR_ARTIST):
            return (0.75, 0.95, 0.45, 1.0)
        if self.has_entry:
            return (0.45, 0.82, 1.0, 1.0)
        return (0.55, 0.55, 0.58, 1.0)


@dataclass(frozen=True)
class CharacterPanel:
    profile_name: str
    profile_error: str | None
    profiles: tuple
    rows: tuple
    topology_pending: tuple
    preview: bool
    can_preview: bool
    targets: tuple  # ((layer_id, name), ...) every existing Gollum morph target, for "Zuweisen"
    live: bool = False  # the profile is the one of the performer room, not a file loaded here


def _panel(text: str) -> str:
    """German status text for the panel font (Latin-1)."""
    return text.translate({ord("„"): '"', ord("“"): '"', ord("–"): "-", ord("…"): "..."})


def character_panel(room) -> CharacterPanel:
    profile = room.current_profile()
    outdated = room.outdated_targets()
    rows = tuple(CharacterRow(name, picked, None if entry is None else entry.layer_name,
                              None if entry is None else entry.state, status, outdated.get(name),
                              entry is not None and not entry.has_proposal)
                 for name, picked, entry, status in room.character_rows())
    targets = ()
    if room.head is not None:
        mesh = room.head.mesh
        targets = tuple((int(lid), mesh.point_layer_info(lid).name) for lid in morph_target_ids(mesh))
    return CharacterPanel(
        profile_name="" if profile is None else (profile.display_name or "(ohne Namen)"),
        profile_error=room.performer_profile_error,
        profiles=tuple((p.name[: -len(pf.EXTENSION)], str(p)) for p in pf.list_profiles()),
        rows=rows, topology_pending=room.topology_only_names(), preview=room.character_preview,
        can_preview=profile is not None, targets=targets,
        live=profile is not None and profile is not room.performer_profile)


MODE_ROWS = tuple(fr.MODE_LABELS.items())
DISPLAY_ROWS = tuple(fmr.DISPLAY_LABELS.items())
#: the brush's choices: every region and „keine“
BRUSH_ROWS = tuple((n, fm.region_label(n)) for n in (*rgn.NAMES, fm.REGION_NONE))


@dataclass(frozen=True)
class FaceMapPanelState:
    open: bool
    head: str
    has_mapping: bool
    rows: tuple
    badge: str
    busy: bool
    stage: str | None
    preview: str
    compare: bool
    corrective: bool
    corrective_names: tuple
    has_take: bool
    frames: dict
    jaw_percent: int
    error: str | None
    source_pick: str | None
    doc_state: str | None
    reasons: tuple
    quick_s: float | None
    build_s: float | None
    read_only: bool = False
    regions: RegionPanel | None = None
    character: CharacterPanel | None = None


def state(app) -> FaceMapPanelState:
    room = app.face_map
    head = room.head
    rows = []
    for entry, look, reason, differs in room.rows():
        rows.append(Row(entry.id, entry.name, entry.source.label, look, entry.enabled, reason, differs,
                        entry.id == room.selected, entry.rule is not None))
    doc = room.document
    names = room.host.jaw_corrective_names(head) if head is not None else ()
    return FaceMapPanelState(
        open=room.open, head="" if head is None else head.name, has_mapping=room.mapping is not None,
        rows=tuple(rows), badge=room.badge(), busy=room.worker.busy, stage=room.worker.stage,
        preview=room.preview, compare=room.compare, corrective=room.jaw_corrective, corrective_names=tuple(names),
        has_take=app.face_mesh is not None, frames=dict(room.take_frames), jaw_percent=room.preview_jaw_percent,
        error=room.last_error, source_pick=None if room.source_pick is None else room.landmark_label(room.source_pick),
        doc_state=None if doc is None else doc.state, reasons=() if doc is None else tuple(doc.reasons),
        quick_s=room.last_quick_s, build_s=room.last_build_s, read_only=room.read_only,
        regions=region_panel(room) if room.open else None,
        character=character_panel(room) if room.open else None)


def menu_label(app) -> str | None:
    """The SPACE menu row (no key until „Taste passt“); None for an eye."""
    if app.face_map_open:
        return MENU_CLOSE
    if app.scene.edit_object.eye is not None:
        return None
    return MENU_OPEN


def toggle(app) -> bool:
    return app.close_face_map() if app.face_map_open else app.open_face_map()


def badge_rgba(badge: str) -> tuple:
    if badge == fr.BADGE_FULL:
        return (0.5, 0.9, 0.5, 1.0)
    if badge == fr.BADGE_QUICK:
        return (0.45, 0.82, 1.0, 1.0)
    return (1.0, 0.62, 0.35, 1.0)
