"""The performer panel's logic (AD-053 slice 1; AD-030: pure logic headless, `performer_panel` only draws). Texts German
and Latin-1 only (the default ImGui font has no „“ – …, `video_lane_model`); layout, colours and texts `PROVISIONAL`.

The panel reads `state(app)` and calls `Application.performer_action` (one call per button) and `open_performer` /
`close_performer`; it holds no state of its own beyond the name field's text.
"""

from __future__ import annotations

from dataclasses import dataclass

from mirai.controllers.performer_room import MEASURED, UNSURE
from mirai.performer import gap
from mirai.performer import profile as pf
from mirai.performer.vocabulary import CORE_16, MOVEMENTS, NAMES

TITLE = "Darsteller"
OPEN = "Darsteller öffnen"
HINT_TAKE = ('Video und .facemesh.npz oben unter "Video und Face Mesh" laden; '
             "dann hier als Bewegungs-Aufnahme übernehmen")
#: two neutral inputs, two purposes: each says what it is for (`face_map_model.NEUTRAL_HINT` is the other one)
NEUTRAL_HINT = "Dein ruhiges Gesicht in der Bewegungs-Aufnahme. Von hier aus wird jeder Ausdruck gemessen."

BIN_RGBA = {gap.GREEN: (0.35, 0.85, 0.4, 1.0), gap.YELLOW: (1.0, 0.85, 0.2, 1.0), gap.RED: (1.0, 0.3, 0.25, 1.0)}
SUGGESTED_RGBA = (0.45, 0.82, 1.0, 1.0)
ARTIST_RGBA = (1.0, 0.65, 0.25, 1.0)
MISSING_RGBA = (0.6, 0.6, 0.62, 1.0)
WARN_RGBA = (1.0, 0.45, 0.4, 1.0)
STRIP_NONE_RGBA = (0.3, 0.3, 0.32, 1.0)
ORIGIN_WORDS = {pf.SUGGESTED: "Vorschlag", pf.ARTIST: "gewählt"}


@dataclass(frozen=True)
class PickCell:
    side: str | None  # None = the movement's one pick (unsided or split), "L" / "R" for an unsplit pair's side
    frame: int | None
    origin: str | None
    doubt: str | None = None  # `performer_room.MEASURED` / `UNSURE` for a suggestion that wants a look
    searched: bool = False  # Mirai looked for this movement and found nothing it would vouch for

    @property
    def text(self) -> str:
        if self.frame is None:
            return "nicht gefunden" if self.searched else "fehlt"
        return f"Bild {self.frame}" + (" ?" if self.doubt == UNSURE else "")

    @property
    def tip(self) -> str:
        if self.frame is None:
            if self.searched:
                return ("In dieser Aufnahme ist die Bewegung nicht sicher zu erkennen: im Video selbst hinspringen und "
                        "'Hier'")
            return "Noch kein Bild: im Video hinspringen und 'Hier'"
        if self.doubt == UNSURE:
            return (f"Bild {self.frame}: unsicher. MediaPipe erkennt die Bewegung hier nicht - bitte ansehen, sonst "
                    "entsteht ein falsches Gollum-Ziel")
        if self.doubt == MEASURED:
            return f"Bild {self.frame}: Vorschlag aus der gemessenen Bewegung, bitte ansehen"
        return f"Bild {self.frame}: {ORIGIN_WORDS.get(self.origin, self.origin)}"

    @property
    def rgba(self) -> tuple:
        if self.frame is None:
            return WARN_RGBA if self.searched else MISSING_RGBA
        if self.doubt == UNSURE:
            return WARN_RGBA
        return SUGGESTED_RGBA if self.origin == pf.SUGGESTED else ARTIST_RGBA


@dataclass(frozen=True)
class MovementRow:
    key: str
    label: str
    paired: bool
    split: bool
    in_set: bool  # part of the chosen set (16 / 33)
    selected: bool
    cells: tuple[PickCell, ...]
    candidates: int = 0  # frames the measured motion offers („Kandidat“)

    @property
    def still_open(self) -> bool:
        """Missing, or a suggestion nobody confirmed."""
        return any(c.frame is None or c.origin == pf.SUGGESTED for c in self.cells)


@dataclass(frozen=True)
class PanelState:
    open: bool
    rom_name: str | None
    rom_loaded: bool
    take_name: str | None  # the loaded face mesh
    has_scores: bool
    neutral: tuple[int, int] | None
    profile_line: str
    profile_error: str | None
    display_name: str
    dirty: bool
    close_asked: bool
    can_undo: bool
    can_redo: bool
    set_size: int
    bounded: bool
    smooth: bool
    smooth_ready: bool
    prior: bool
    gaps_on: bool
    side_by_side: bool
    offset_cm: float
    rows: tuple[MovementRow, ...]
    frame_line: str  # the frame shown: its number, jaw angle, worst region
    weights: tuple[tuple[str, float], ...]  # the frame's largest weights
    strip_line: str
    profiles: tuple[tuple[str, str], ...]  # (label, path) in performers/
    pose: bool = True  # „Kopf nachführen“
    carry: bool = True  # „Mitbewegung“
    smooth_progress: float = 1.0  # „Glätten“ 0..1


def _cells(room, m) -> tuple[PickCell, ...]:
    d = room.draft
    searched = room.rom is not None and room.rom_scores is not None

    def cell(side, name):
        p = d.pick(name)
        if p is None:
            return PickCell(side, None, None, None, searched)
        return PickCell(side, p[0], p[1], room.doubt(m.key, side))

    if m.paired and not d.split(m.key):
        return cell("L", m.names[0]), cell("R", m.names[1])
    return (cell(None, m.names[0]),)


def _frame_line(room) -> str:
    v = room.view
    ref = room.host.face_mesh()
    if ref is None:
        return "kein Face Mesh geladen"
    if v is None:
        if room.profile is None:
            return "noch kein Darsteller-Satz"
        return ref.frame_label()
    code = int(gap.worst(v.gaps)[0])
    worst = gap.REGION_LABELS.get(gap.REGIONS[code], gap.REGIONS[code])
    jaw = f"{v.jaw_deg:.1f}".replace(".", ",")
    mm = f"{10.0 * float(v.errors_cm[code]):.1f}".replace(".", ",")
    return (f"{ref.frame_label()} - Kiefer {jaw} Grad - größte Lücke: {worst} {share_text(float(v.gaps[code]))} "
            f"({mm} mm)")


def share_text(value: float) -> str:
    """The unexplained share as Manu reads it: „30 % fehlt“."""
    return f"{round(100 * min(value, 9.99))} % fehlt"


def _strip_line(room) -> str:
    if not room.gaps_on:
        return ""
    if room.strip_error:
        return f"Streifen Lücke: Fehler ({room.strip_error})"
    if room.strip_busy:
        return f"Streifen Lücke: wird berechnet ({int(100 * room.worker.progress)} %)"
    if room.strip is not None:
        secs = f"{room.strip.seconds:.1f}".replace(".", ",")
        return f"Streifen Lücke unter der Videoleiste ({len(room.strip.rows)} Bilder, {secs} s)"
    return "Streifen Lücke: braucht ein Face Mesh und gewählte Ausdrücke"


def state(app) -> PanelState:
    room = app.performer
    take = room.current_asset()
    prof = room.profile
    if prof is not None:
        n = len(room.active_names())
        miss = len(room.missing_names())
        name = prof.display_name or room.display_name or "(ohne Namen)"
        profile_line = f"{name}: {n} Ausdrücke im Satz {room.set_size}" + (f", {miss} fehlen" if miss else "")
    else:
        profile_line = "noch kein Darsteller-Satz"
    rows = tuple(
        MovementRow(m.key, m.label, m.paired, room.draft.split(m.key), all(n in (CORE_16 if room.set_size == 16
                    else NAMES) for n in m.names), m.key == room.selected, _cells(room, m), len(room.candidates(m.key)))
        for m in MOVEMENTS)
    weights = ()
    if room.view is not None:
        weights = tuple(sorted(((n, w) for n, w in room.view.weights.items() if abs(w) >= 0.01),
                               key=lambda nw: -abs(nw[1]))[:8])
    profiles = tuple((p.name[: -len(pf.EXTENSION)], str(p)) for p in pf.list_profiles())
    return PanelState(
        room.open, None if room.rom is None else room.rom.path.name, room.rom_loaded(),
        None if take is None else take.path.name, room.rom_scores is not None, room.draft.neutral, profile_line,
        room.profile_error, room.display_name, room.dirty, room.close_asked, room.can_undo(), room.can_redo(),
        room.set_size, room.bounded, room.smooth, room.filtered_ready(), room.prior, room.gaps_on, room.side_by_side,
        room.offset_cm, rows, _frame_line(room), weights, _strip_line(room), profiles, room.pose, room.carry,
        room.filter_progress)


def neutral_text(neutral) -> str:
    return "nicht gesetzt" if neutral is None else f"Bild {neutral[0]} bis {neutral[1]}"


def weight_text(name: str, w: float) -> str:
    return f"{name} {round(100 * w)} %"


def strip_tooltip(cell) -> str:
    if cell is None:
        return "Lücke: kein Bild der Aufnahme"
    b, code, value = cell
    region = gap.REGION_LABELS.get(gap.REGIONS[code], gap.REGIONS[code])
    return f"Lücke: {region} {share_text(value)} ({gap.BIN_LABELS[b]})"
