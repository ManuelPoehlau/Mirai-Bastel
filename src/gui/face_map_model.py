"""The Face Mapping panel's logic (AD-051 §5; AD-030: pure logic headless, `face_map_panel` only draws). Labels German;
every layout choice, colour and text `PROVISIONAL`.

The panel reads the room's state (`state(app)`) and calls `Application.face_map_action` (one call per button; History
steps per AD-051 §7) and `close_face_map`; it holds no document state.
"""

from __future__ import annotations

from dataclasses import dataclass

from mirai.controllers import face_map_room as fr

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
        quick_s=room.last_quick_s, build_s=room.last_build_s, read_only=room.read_only)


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
