"""The Face Mapping room „Gesicht zuordnen“ (AD-051 Phase 1, A-1…A-6 Manu 2026-12-20). Texts, colours, sizes and
thresholds `PROVISIONAL`; no key (SPACE row „Gesicht zuordnen…“ only, until Manu's „Taste passt“).

A configuration of the same window like the Weight Room (AD-041 §4): `Application.open_face_map` checks the refusals,
the room saves the display state it changes (the pose goes to rest, the head's manual morph weights to 0) and restores
it on close. While it is open one **exclusive session** runs (`FaceMapSession`, owner ``"face_map"``):

- **LMB near an anchor** (`PICK_PX`) takes it; the drag slides it on the shown surface (`pick_face` + `face_hit`);
  the release commits **one** History step (`FaceMappingCommand`); Esc during the drag restores the press value
  without a step; Esc idle closes the room. With the head's symmetry on, the L/R partner moves mirrored in the same
  step. Only in Neutral (A-5): in a preview a press switches to Neutral.
- **The inset** (MediaPipe's canonical face in the main view's orientation, a corner of the viewport): wheel zooms
  1–6× about the cursor, MMB drag pans, double click resets; a press picks the **nearest** landmark (selects its
  correspondence; a landmark without one becomes the "new correspondence" source - the next click on Gollum places
  it). Hover shows „index · name · group“ and highlights the anchor. No editing on the inset.
- **Allowed** (`FACE_MAP_ALLOWS`): Undo / Redo (not during a drag), Esc, the views and display state, the SubD keys,
  the symmetry cycle. Everything else is silent. Alt+LMB orbit / pan and the wheel stay navigation.
  Beside the room (panels): the lid sliders and the camera view work, not during a drag; the jaw is the preview's.

The room owns the scene's `face_mapping_files.FaceMapDocument` while it lives (released with the scene) and the
background build (`face_retarget.worker.BuildWorker`, AD-051 §9.1): the result is applied in `frame()` (the main
thread) only while its input hash equals the current one; otherwise it is dropped and a new build starts. The quick
tier (`retargeter.quick`) runs synchronously after every mapping change. The preview (`face_map_preview`) shows the
residual of the chosen expression in rest space; the skin stage poses it with a temporary jaw value. Nothing here
writes a scene mesh, a layer or a saved slider.

**Phase 2 (AD-052, B-1…B-4 Manu 2026-12-21): the mode „Regionen“.** The head's faces carry a region proposed from the
correspondence (`face_retarget.regions`), corrected with a face brush; per region a strength 0–150 % (L/R linked by
default) and a lock, applied as one smoothed per-vertex field after the transfer and before the eye guard - a change is
shown at once, without „Neu anpassen“. In this mode the LMB is the **region brush** (the Weight Room's ray hit, stroke
sampling and radius steps; Shift+wheel = radius; the faces under the footprint go to the active region; with the head's
symmetry on the mirror image goes to the partner region; one History step per stroke; Esc cancels it), Ctrl+LMB picks
the region under the cursor, the anchors and the inset stay visible but take no press on the head. The display (the
Weight Room's shading sink): the regions as flat colours, the effective field as a heatmap, or off.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field, replace
from typing import Callable, Optional

import numpy as np

from .. import face_mapping as fm
from .. import face_mapping_files as fmf
from ..face_retarget import canonical as canon
from ..face_retarget import groups as tg
from ..face_retarget import register as rg
from ..face_retarget import regions as rgn
from ..face_retarget import retargeter as rt
from ..face_retarget import source as mf
from ..face_retarget import take as take_api
from ..face_retarget import worker as wk
from ..performer import solver as perf_solver
from ..face_retarget.target import TargetArrays, eye_sphere, target_arrays
from ..interaction import commands
from ..interaction.session import (
    PASS,
    SILENT,
    Drag,
    Hover,
    KeyPress,
    Leave,
    Modifiers,
    Motion,
    Outcome,
    Press,
    Refusal,
    Release,
    RunContext,
    Wheel,
)
from ..likeness_points import SurfaceIndex
from ..mesh_geometry import circle_segments, mesh_center_and_radius
from ..paint import dynamics as dynamics_api
from ..paint.brush import RADIUS_STEPS_PERCENT
from ..subdivision import SUBD_COMMANDS
from ..viewport.picking import face_hit
from ..weight_paint import CageRays
from viewport.overlay import TOOL_MIRROR_DIM_LAYER, TOOL_PREVIEW_LAYER
from . import face_map_regions as fmr
from .services import AppServices

#: a press this close to an anchor (window px) takes it
PICK_PX = 10.0
#: the inset's height (px) and its margin from the viewport's edges; its zoom range (AD-051 §5)
INSET_PX = 260.0
INSET_MARGIN = 14.0
INSET_ZOOM = (1.0, 6.0)
INSET_ZOOM_STEP = 1.25
DOUBLE_CLICK_S = 0.4
#: an artist anchor this far (in eye radii r) from the rule's proposal shows „Vorschlag weicht ab“ (design §4.4)
PROPOSAL_DIFFERS_R = 0.1
#: design §7.3: above this share of re-snapped (?) anchors among the enabled ones the profile opens read-only until
#: „Alle prüfen“
TRACKED_READ_ONLY = 0.2

#: the preview choices (session state, never in the profile)
NEUTRAL, COMPRESSED, STRETCHED, SYN_COMPRESSED, SYN_STRETCHED = (
    "neutral", "compressed", "stretched", "syn_compressed", "syn_stretched")
PREVIEW_LABELS = {NEUTRAL: "Neutral", COMPRESSED: "Compressed (Aufnahme)", STRETCHED: "Stretched (Aufnahme)",
                  SYN_COMPRESSED: "Compressed (synthetisch)", SYN_STRETCHED: "Stretched (synthetisch)"}
#: the build badges (design §4.4)
BADGE_FULL, BADGE_QUICK, BADGE_STALE, BADGE_NONE = "vollständig", "schnell", "Neu anpassen nötig", ""

#: the room's two modes (session state): Phase 1's correspondences, Phase 2's regions (AD-052 §6 item 1)
MODE_MAP, MODE_REGIONS = "map", "regions"
MODE_LABELS = {MODE_MAP: "Zuordnungen", MODE_REGIONS: "Regionen"}
#: the region brush's default radius: 5 % of the head's bounding radius (`PROVISIONAL`; the Weight Room's steps)
REGION_RADIUS_STEP = RADIUS_STEPS_PERCENT.index(5.0)
#: stroke sampling in brush diameters (the Weight Room's)
REGION_SPACING = 0.25

FACE_MAP_ALLOWS = frozenset(
    {
        commands.CANCEL,
        commands.SOFT_RADIUS_UP,
        commands.SOFT_RADIUS_DOWN,
        commands.UNDO,
        commands.REDO,
        commands.TOGGLE_ORTHO,
        commands.SYMMETRY_CYCLE,
        *commands.DISPLAY_COMMANDS,
        *commands.LOOK_COMMANDS,
        *SUBD_COMMANDS,
    }
)
_NOT_WHILE_DRAGGING = frozenset({commands.UNDO, commands.REDO, commands.SYMMETRY_CYCLE, *SUBD_COMMANDS})

#: the 6 contour ends the lid margins and the lip line are split at (rule names)
CORNER_RULES = ("eye_in_R", "eye_out_R", "eye_in_L", "eye_out_L", "mouth_R", "mouth_L")


# -- History --------------------------------------------------------------------------------------------------------


class FaceMappingCommand:
    """One mapping edit as a History entry: the document's value before / after (immutable `FaceMapping`s, AD-051
    §7). `changed` (the room's `after_history`) is called by the app after every Undo / Redo, not from here."""

    def __init__(self, document: fmf.FaceMapDocument, before, after, description: str) -> None:
        self.document = document
        self.before = before
        self.after = after
        self.description = description

    def undo(self) -> None:
        self.document.mapping = self.before
        self.document.dirty = True

    def redo(self) -> None:
        self.document.mapping = self.after
        self.document.dirty = True


# -- the host (what the room may change of the app's display; wired by `Application`) --------------------------------


@dataclass
class FaceMapHost:
    """The app's side the room drives (wired by `Application`, so this controller imports no other controller)."""

    #: the preview stage (`face_map_preview.FaceMapPreviewProvider`) and the chain refresh after `show` / `clear`
    preview: object
    refresh_preview: Callable[[], None]
    #: view state: the pose to rest and the head's manual morph weights to 0 (returns what `restore_view` needs)
    rest_view: Callable[[object], dict]
    restore_view: Callable[[dict], None]
    #: the temporary jaw value of the preview (whole percent; view state, bypasses nothing else)
    set_jaw_percent: Callable[[int], None]
    #: A-6: the head's `jaw_open`-driven targets follow the preview jaw (True) or are held at 0 % (False)
    set_jaw_corrective: Callable[[bool], None]
    #: names of the head's targets with a `jaw_open` driver
    jaw_corrective_names: Callable[[object], tuple]
    #: the loaded AD-050 face mesh reference (None = none)
    face_mesh: Callable[[], object]
    #: the cage the window shows for the edit object (preview stage / skin included), None = rest
    shown_surface: Callable[[], object]
    #: close the room (Esc idle)
    close: Callable[[], None]
    #: AD-053 SO-1.5 (slice 3): a not yet applied command that converts the capture's `expression` channels of newly
    #: bound names (head ObjectId, {name: LayerId}) to morph channels - it joins the binding's Undo step; None = none
    capture_binding: Callable[[object, dict], object] = lambda head, bound: None
    #: after such a command ran: the animation shows the converted curves
    capture_changed: Callable[[], None] = lambda: None


# -- the target snapshot ----------------------------------------------------------------------------------------------


def eye_objects(scene) -> list:
    """The scene's eye objects (AD-033), in the scene's order."""
    return [obj for obj in scene.objects.values() if getattr(obj, "eye", None) is not None]


def _to_object(obj, W: np.ndarray) -> np.ndarray:
    t = obj.transform
    R = np.array(t.rotation, dtype=np.float64)
    piv = np.array(obj.pivot, dtype=np.float64)
    return (W - piv - np.array(t.translation, dtype=np.float64)) @ R / float(t.scale) + piv


def eyes_of(scene, head) -> tuple:
    """((name, centre, radius), ...) of every eye object in the head's object space (the spike's `eye_spheres`)."""
    out = []
    for obj in eye_objects(scene):
        m = obj.mesh
        P = np.array([m.vertex_position(v) for v in m.all_vertex_ids()], dtype=np.float64)
        t = obj.transform
        centre, radius = eye_sphere(P, float(t.scale), t.rotation, t.translation, obj.pivot,
                                    lambda W: _to_object(head, W), float(head.transform.scale))
        out.append((obj.name, centre, radius))
    return tuple(out)


def jaw_of(rig):
    """(control, open angle in degrees or None) of the rig's first jaw control, (None, None) without."""
    if rig is None or not rig.jaw_controls:
        return None, None
    from .. import jaw_controls

    control = rig.jaw_controls[0]
    deg = None if control.open_rotation is None else jaw_controls.angle_degrees(control.open_rotation)
    return control, deg


def snapshot(scene, head) -> TargetArrays:
    """The head at rest as arrays (AD-051 §9.1 "snapshot in"; the spike's `mirai_io.target_mesh` order)."""
    mesh = head.mesh
    vids = list(mesh.all_vertex_ids())
    index = {v: i for i, v in enumerate(vids)}
    V = np.array([mesh.vertex_position(v) for v in vids], dtype=np.float64).reshape(-1, 3)
    fids = list(mesh.all_face_ids())
    faces = [tuple(index[v] for v in mesh.face_vertices(f)) for f in fids]
    _control, deg = jaw_of(scene.rig)
    return target_arrays([int(v) for v in vids], V, faces, eyes_of(scene, head), deg, [int(f) for f in fids])


def fingerprints(scene, head, eyes=None) -> dict:
    """design §7.2: topology, rest and rig of the head as it is now."""
    control, deg = jaw_of(scene.rig)
    rig = scene.rig
    lids = "" if rig is None else repr(getattr(rig, "lid_controls", ()))
    eyes = eyes_of(scene, head) if eyes is None else eyes
    return {"topology_sha256": fm.topology_sha256(head.mesh), "rest_sha256": fm.rest_sha256(head.mesh),
            "rig_sha256": fm.rig_sha256(deg, None if control is None else control.curve, lids, eyes)}


def target_block(index: int, head, prints: dict, scene) -> dict:
    """The profile's ``target`` block for the head at `index` of the saved object list."""
    return {"object_index": int(index), "object_name": head.name,
            "eye_objects": [obj.name for obj in eye_objects(scene)], **prints}


# -- pure helpers (tested headless) ------------------------------------------------------------------------------------


def anchor_rest(mesh, corners) -> Optional[tuple]:
    """Σ w·p of `corners` on `mesh` (a `Mesh` or a `SurfacePositions` by VertexId), None when a corner is gone."""
    from core.ids import VertexId

    out = np.zeros(3)
    for v, w in corners:
        vid = VertexId(int(v))
        if not mesh.is_valid_vertex(vid):
            return None
        out += w * np.asarray(mesh.vertex_position(vid), dtype=np.float64)
    return tuple(float(x) for x in out)


def share_a_face(mesh, corners) -> bool:
    """The live corners (weight > 0) of an anchor still lie on one face (design §7.3: a split between them lifts the
    point off the surface a little, so it is marked ?)."""
    from core.ids import VertexId

    ids = {VertexId(int(v)) for v, w in corners if w > 0.0}
    if len(ids) <= 1:
        return True
    first = next(iter(ids))
    for e in mesh.vertex_edges(first):
        for f in mesh.edge_faces(e):
            if ids <= set(mesh.face_vertices(f)):
                return True
    return False


def mirror_point(definition, p) -> np.ndarray:
    c = np.asarray(definition.plane_point, dtype=np.float64)
    n = np.asarray(definition.plane_normal, dtype=np.float64)
    p = np.asarray(p, dtype=np.float64)
    return p - 2.0 * float(np.dot(p - c, n)) * n


#: concept C (a free point on MediaPipe's surface) is parsed and kept, but Phase 1 does not compute it (design §5.0)
SURFACE_REFUSED = "Flächenpunkt der Quelle – in Stufe 1 nicht gerechnet (bleibt gespeichert)"


def unsupported(entry: fm.Correspondence) -> Optional[str]:
    """Why the Phase-1 algorithm leaves `entry` out although it is enabled and anchored (None = it is computed)."""
    return SURFACE_REFUSED if entry.source.kind != fm.LANDMARK else None


def pair_set(mapping: fm.FaceMapping, row_of: dict, excluded=frozenset()) -> rt.PairSet:
    """The intent as arrays (`retargeter.PairSet`): the enabled entries with an anchor and not `excluded` (group
    violations not confirmed, AD-051 §6 item 3), the rule entries first in `MARKERS` order, then the rest by id; the
    contour corners from the 6 corner rules (an entry's anchor counts for the split even when it is disabled - the
    contour follows its corners, design §4.3)."""
    def rows(entry):
        return (tuple(row_of[v] for v, _ in entry.target.corners), tuple(w for _, w in entry.target.corners))

    def usable(entry):
        return (entry.target is not None and entry.source.kind == fm.LANDMARK
                and all(v in row_of for v, _ in entry.target.corners))

    ruled = sorted((c for c in mapping.correspondences if c.rule in fm.RULE_ORDER), key=lambda c: fm.RULE_ORDER[c.rule])
    rest = sorted((c for c in mapping.correspondences if c.rule not in fm.RULE_ORDER), key=lambda c: c.id)
    points = []
    for c in (*ruled, *rest):
        if c.enabled and usable(c) and c.id not in excluded:
            r, w = rows(c)
            points.append(rt.Pair(c.source.index, r, w))
    corners = []
    for rule in CORNER_RULES:
        c = next((e for e in mapping.correspondences if e.rule == rule), None)
        if c is not None and usable(c):
            corners.append((rule, *rows(c)))
    return rt.PairSet(tuple(points), tuple(corners))


@dataclass
class InsetView:
    """The inset's zoom and pan (session state): `zoom` 1–6, `pan` the canonical (u, v) at the box centre offset."""

    zoom: float = 1.0
    pan: tuple = (0.0, 0.0)

    def reset(self) -> None:
        self.zoom, self.pan = 1.0, (0.0, 0.0)


def inset_project(points: np.ndarray, basis, box, view: InsetView) -> tuple[np.ndarray, float]:
    """Window pixels (k, 2) of `points` (head object space) in the inset `box` (x, y, w, h; origin bottom-left), seen
    along the main camera (`basis` = (forward, right, up) in the same space); returns (pixels, scale px per unit)."""
    _forward, right, up = (np.asarray(b, dtype=np.float64) for b in basis)
    c = points.mean(0)
    Q = points - c
    uv = np.stack([Q @ right, Q @ up], axis=1)
    extent = float(np.max(np.abs(uv))) if len(uv) else 1.0
    x, y, w, h = box
    s = 0.5 * min(w, h) / (extent * 1.08 or 1.0) * view.zoom
    px = np.empty_like(uv)
    px[:, 0] = x + 0.5 * w + (uv[:, 0] - view.pan[0]) * s
    px[:, 1] = y + 0.5 * h + (uv[:, 1] - view.pan[1]) * s
    return px, s


def inside(box, x: float, y: float) -> bool:
    bx, by, bw, bh = box
    return bx <= x <= bx + bw and by <= y <= by + bh


# -- what the window draws --------------------------------------------------------------------------------------------

#: anchor looks (design §4.4: colour by state)
LOOK_AUTO, LOOK_ARTIST, LOOK_DISABLED, LOOK_WARN, LOOK_TRACKED, LOOK_CONFIRMED = (
    "auto", "artist", "disabled", "warn", "tracked", "confirmed")


@dataclass(frozen=True)
class AnchorDraw:
    x: float
    y: float
    look: str
    selected: bool = False
    hollow: bool = False  # in a preview: shown at the displayed position, takes no press (A-5)


@dataclass(frozen=True)
class InsetDraw:
    box: tuple  # (x, y, w, h) window px, origin bottom-left
    px: np.ndarray = field(compare=False)  # (468, 2)
    looks: tuple  # per landmark: "" (no correspondence) or an anchor look
    selected: int = -1
    hovered: int = -1
    label: str = ""
    key: tuple = ()  # changes when px changed (the window rebuilds nothing else)
    #: per landmark an RGB (0..255) for the dots without a correspondence look: the regions (AD-052 §6 item 4)
    dot_rgb: Optional[tuple] = None


@dataclass(frozen=True)
class FaceMapDraw:
    anchors: tuple
    line: Optional[tuple]  # (x0, y0, x1, y1, look): the selected / hovered correspondence, inset dot -> anchor
    inset: Optional[InsetDraw]


# -- the session ------------------------------------------------------------------------------------------------------


class FaceMapSession:
    owner = "face_map"
    label = "Gesicht zuordnen"
    exclusive = True

    def __init__(self, room: "FaceMapRoom") -> None:
        self._room = room
        self.pressed: Optional[str] = None  # "LEFT" / "MIDDLE" while the session's own press is down
        self.dragging = False
        self.stroking = False  # a region brush stroke runs (AD-052 §6 item 2)
        self._last_click = (0.0, -1e9, -1e9)  # time, x, y of the last inset press (double click)

    def grabs(self, event) -> bool:
        room = self._room
        if isinstance(event, Press):
            if event.input.kind != "mouse" or self.pressed is not None:
                return False
            if event.input.value == "LEFT":
                return event.input.modifiers == frozenset() or (
                    room.mode == MODE_REGIONS and event.input.modifiers == frozenset({"ctrl"}))
            if event.input.value == "MIDDLE":
                x, y = (event.x, event.y) if event.x is not None else room.services.cursor or (-1, -1)
                return room.over_inset(x, y)
            return False
        if isinstance(event, Drag):
            return event.command is None and self.pressed is not None
        if isinstance(event, Release):
            return event.raw and self.pressed is not None and event.button == self.pressed
        if isinstance(event, Wheel):
            cursor = room.services.cursor
            if room.mode == MODE_REGIONS and event.command in (commands.SOFT_RADIUS_UP, commands.SOFT_RADIUS_DOWN):
                return True
            return cursor is not None and room.over_inset(*cursor)
        if isinstance(event, KeyPress):
            return room.services.bindings.command_for(event.input) == commands.CANCEL
        return isinstance(event, (Motion, Hover, Leave, Modifiers))

    def allows(self, command: str, ctx: RunContext) -> Optional[Refusal]:
        if command not in FACE_MAP_ALLOWS:
            return SILENT
        if command in _NOT_WHILE_DRAGGING and (self.dragging or self.stroking):
            return SILENT
        return None

    def handle(self, event) -> Outcome:
        if not self.grabs(event):
            return PASS
        room = self._room
        if isinstance(event, Press):
            x, y = (event.x, event.y) if event.x is not None else room.services.cursor or (None, None)
            self.pressed = event.input.value
            if x is None:
                return True
            if room.over_inset(x, y):
                if event.input.value == "LEFT":
                    t = time.monotonic()
                    lt, lx, ly = self._last_click
                    if t - lt < DOUBLE_CLICK_S and math.hypot(x - lx, y - ly) < 6.0:
                        room.inset_reset()
                        self._last_click = (0.0, -1e9, -1e9)
                    else:
                        room.inset_pick(x, y)
                        self._last_click = (t, x, y)
                return True
            if event.input.value == "LEFT" and room.mode == MODE_REGIONS:
                if event.input.modifiers:
                    room.pick_region(x, y)
                else:
                    self.stroking = room.stroke_begin(x, y)
                return True
            if event.input.value == "LEFT":
                self.dragging = room.press(x, y)
            return True
        if isinstance(event, Drag):
            if self.pressed == "MIDDLE":
                room.inset_pan(event.dx, event.dy)
                return True
            cursor = room.services.cursor
            if self.stroking and cursor is not None:
                room.stroke_step(*cursor)
            elif self.dragging and cursor is not None:
                room.drag_to(*cursor)
            return True
        if isinstance(event, Release):
            self.pressed = None
            if self.stroking:
                self.stroking = False
                return room.stroke_end()
            if self.dragging:
                self.dragging = False
                return room.release()
            return False
        if isinstance(event, Wheel):
            cursor = room.services.cursor
            if event.command in (commands.SOFT_RADIUS_UP, commands.SOFT_RADIUS_DOWN) and room.mode == MODE_REGIONS \
                    and not (cursor is not None and room.over_inset(*cursor)):
                room.brush_step(1 if event.command == commands.SOFT_RADIUS_UP else -1)
                return True
            room.inset_zoom(event.input.value == "UP", *cursor)
            return True
        if isinstance(event, KeyPress):
            if self.dragging or self.stroking:
                return self.cancel()
            room.host.close()
            return True
        if isinstance(event, (Motion, Hover)):
            if not self.dragging and not self.stroking:
                room.hover(event.x, event.y)
            return False
        if isinstance(event, Leave):
            room.hover(None, None)
            return False
        return False

    def cancel(self) -> bool:
        """Esc during a drag or a stroke: the press value back, no History step."""
        if self.stroking:
            self.stroking = False
            return self._room.stroke_cancel()
        if not self.dragging:
            return False
        self.dragging = False
        return self._room.cancel_drag()

    def commit(self) -> bool:
        return False


# -- the room ---------------------------------------------------------------------------------------------------------


@dataclass
class _Drag:
    cid: int
    before: fm.FaceMapping
    partner: Optional[int]
    index: Optional[SurfaceIndex]
    moved: bool = False


class FaceMapRoom:
    def __init__(self, services: AppServices, host: FaceMapHost) -> None:
        self.services = services
        self.host = host
        self.session: Optional[FaceMapSession] = None
        #: the scene's mapping document (None = no sidecar and nothing made yet); released with the scene
        self.document: Optional[fmf.FaceMapDocument] = None
        self.worker = wk.BuildWorker()
        self.algorithm = rt.Algorithm()
        self.head = None
        self.target: Optional[TargetArrays] = None
        self.prints: dict = {}
        self.derived: Optional[rt.Derived] = None
        #: the last full-tier result: an Undo back to its value shows it again instead of a quick re-solve
        self.full: Optional[rt.Derived] = None
        self.proposal: Optional[dict] = None
        self.contours: Optional[dict] = None
        #: cid -> reason of an anchor in the opposite group, not confirmed (excluded from the maths)
        self.violations: dict = {}
        #: cid -> True when an artist anchor differs from its rule's proposal by more than `PROPOSAL_DIFFERS_R`
        self.differs: dict = {}
        self.selected: Optional[int] = None
        self.source_pick: Optional[int] = None  # a landmark chosen in the inset for a new correspondence
        self.hover_landmark: int = -1
        self.hover_anchor: Optional[int] = None
        self.inset_view = InsetView()
        #: left / bottom of the free viewport area (px): the GUI's left zone and the HUD strip push the inset in
        self.inset_offset = (0.0, 0.0)
        self.preview = NEUTRAL
        self.compare = False  # A/B: "Vorher" shows the head at rest
        self.jaw_corrective = True  # A-6: default ON
        #: the take's frame numbers (session state, never in the profile): neutral range, compressed, stretched
        self.take_frames: dict = {"neutral": (0, 0), COMPRESSED: None, STRETCHED: None}
        self.last_error: Optional[str] = None
        self.last_build_s: Optional[float] = None
        self.last_quick_s: Optional[float] = None
        self.last_frame_s: Optional[float] = None
        self.preview_jaw_percent = 0
        self._saved_view: Optional[dict] = None
        self._drag: Optional[_Drag] = None
        self._shapes_cache: dict = {}
        self._pending_propose = False  # a proposer job runs to fill a new mapping
        self._repropose: Optional[object] = None  # "all" or a cid, waiting for a proposal
        # -- AD-053 §13 slice 2: the character set --
        self.performer_profile = None  # mirai.performer.profile.PerformerProfile, None = none loaded
        self.performer_profile_path = None
        self.performer_profile_error: Optional[str] = None
        self.character_preview = False  # P-12: a session-only preview on Gollum, never saved
        self._character_solver = None
        self._character_solver_key: Optional[tuple] = None
        self._character_settings = perf_solver.Settings()
        self._character_frame_key: Optional[tuple] = None
        self._character_frame_w: Optional[np.ndarray] = None
        self._character_preview_frame: Optional[tuple] = None
        #: `character_rows()` classifies every entry by hashing its layer's values - too costly to redo on every
        #: GUI frame (`gui.face_map_model.state` polls it for drawing). Bumped by `_changed()`/`enter()` (mesh or
        #: mapping may differ) and by `load_performer_profile` (changes which names are picked); the cache itself
        #: holds the last computed rows for that version pair.
        self._character_version = 0
        self._character_rows_cache_key: Optional[tuple] = None
        self._character_rows_cache: tuple = ()
        #: thread names that applied a build result (tests: always the main thread)
        self.applied_in: list = []
        # -- Phase 2: regions (AD-052) --
        self.mode = MODE_MAP
        self.region_display = fmr.DISPLAY_REGIONS
        self.active_region = "brow_R"
        #: the canonical label table (None = missing: „Regionen“ refused, AD-052 §11)
        self.region_table: Optional[np.ndarray] = None
        self.region_error: Optional[str] = None
        #: the proposed code per face (TargetArrays order) from the correspondence it was made for
        self.region_proposal: Optional[np.ndarray] = None
        self._proposal_corr = None
        #: target triangles whose correspondence label (lip / lid) is the opposite of their own side (diagnostic)
        self.region_mismatch: Optional[int] = None
        self.region_heat = fmr.RegionHeat()
        self.region_hover: Optional[tuple] = None  # (region name, effective value) under the cursor
        self.brush_radius_step = REGION_RADIUS_STEP
        self.region_reattached = 0
        self._field_key = None
        self._field: Optional[tuple] = None  # (f, hold)
        self._gain_before: Optional[fm.FaceMapping] = None  # a slider drag in progress
        self._stroke: Optional[dict] = None
        self._bounding_radius = 1.0

    # -- state --------------------------------------------------------------------------------------------------

    @property
    def open(self) -> bool:
        return self.session is not None

    @property
    def mapping(self) -> Optional[fm.FaceMapping]:
        doc = self.document
        return None if doc is None else doc.mapping

    @property
    def dragging(self) -> bool:
        """An anchor drag or a region stroke runs (the scene does not save meanwhile)."""
        return self._drag is not None or self._stroke is not None

    @property
    def saved_view(self) -> Optional[dict]:
        """What the room restores on close (the app's `rest_view` result), None while closed."""
        return self._saved_view

    @property
    def eye_r(self) -> float:
        return self.target.eye_radius if self.target is not None else 1.0

    def inputs_hash(self, mapping=None) -> str:
        mapping = self.mapping if mapping is None else mapping
        if mapping is None:
            return ""
        return fm.inputs_sha256(mapping, self.algorithm.to_dict(), self.prints, canon.ARRAYS_SHA256)

    @property
    def read_only(self) -> bool:
        """design §7.3: too many re-snapped anchors - nothing is edited until „Alle prüfen“."""
        mapping = self.mapping
        if mapping is None:
            return False
        enabled = [c for c in mapping.correspondences if c.enabled and c.target is not None]
        tracked = [c for c in enabled if c.tracked]
        return bool(enabled) and len(tracked) > TRACKED_READ_ONLY * len(enabled)

    def badge(self) -> str:
        d = self.derived
        if d is None:
            return BADGE_NONE
        if d.inputs_sha256 != self.inputs_hash():
            return BADGE_STALE
        return BADGE_FULL if d.tier == "full" else BADGE_QUICK

    # -- refusals -------------------------------------------------------------------------------------------------

    def refusal(self, head) -> Optional[str]:
        """Why the room cannot open on `head` (None = it can): AD-051 §11 rows of the room itself."""
        scene = self.services.scene
        if getattr(head, "eye", None) is not None:
            return "Gesicht zuordnen: das Edit-Objekt ist ein Auge – den Kopf wählen"
        if len(eye_objects(scene)) != 2:
            return f"Gesicht zuordnen: die Szene braucht zwei Augen-Objekte (gefunden: {len(eye_objects(scene))})"
        control, deg = jaw_of(scene.rig)
        if control is None:
            return "Gesicht zuordnen: kein Kiefer-Regler (Bone-Panel: Kiefer einrichten)"
        if deg is None or deg <= 1e-6:
            return "Gesicht zuordnen: der Kiefer-Regler hat keine Offen-Pose"
        try:
            canon.load()
        except canon.CanonicalMissing:
            return "Gesicht zuordnen: MediaPipe-Standardgesicht fehlt"
        doc = self.document
        if doc is not None and doc.mapping is not None and doc.mapping.object_id not in (None, head.id):
            other = scene.objects.get(doc.mapping.object_id)
            name = other.name if other is not None else "einem gelöschten Objekt"
            return f"Gesicht zuordnen: die Zuordnung dieser Szene gehört zu {name!r}"
        return None

    # -- open / close ---------------------------------------------------------------------------------------------

    def enter(self, head) -> None:
        """Open on `head` (refusals checked by the app): view state saved, the target snapshot, the document
        re-validated, the build started (or a valid cache reused)."""
        services = self.services
        scene = services.scene
        self.head = head
        self._saved_view = self.host.rest_view(head)
        self.target = snapshot(scene, head)
        self.prints = fingerprints(scene, head, self.target.eyes)
        self.preview, self.compare, self.selected, self.source_pick = NEUTRAL, False, None, None
        self.character_preview = False
        self._character_preview_frame = None
        self._character_version += 1
        self.hover_landmark, self.hover_anchor = -1, None
        self.last_error = None
        self.inset_view.reset()
        self.session = FaceMapSession(self)
        services.interaction.start(self.session)
        services.set_hovered(None)
        self._enter_regions(head)
        self.host.set_jaw_corrective(self.jaw_corrective)
        self._show_preview()
        doc = self.document
        cache = {} if doc is None else doc.cache
        cached = cache.get("derived")
        same = cache.get("prints") == self.prints
        self.derived = cached if cached is not None and same else None
        self.full = cache.get("full") if same else None
        self.proposal = cache.get("proposal") if cache.get("rest") == self.prints["rest_sha256"] else None
        if self.derived is not None:
            self.proposal = self.derived.proposal
        if doc is None or doc.mapping is None:
            note = ""
            if doc is not None and doc.state in (fmf.REFUSED, fmf.UNREADABLE):
                note = f" ({doc.reasons[0]})" if doc.reasons else ""
            self.propose_new()
            services.status(f"Gesicht zuordnen: {head.name!r} – Vorschlag wird erstellt{note}")
            return
        if doc.mapping.object_id is None:
            doc.mapping = replace(doc.mapping, object_id=head.id)
        self._resnap()
        self._reattach_regions()
        self._revalidate()
        if self.derived is None:
            self.request_build()
        elif self.derived.inputs_sha256 != self.inputs_hash():
            self._quick()  # the cached fit and correspondence, the anchors of now (an Undo while the room was closed)
        self._update_region_proposal()
        self._show_preview()
        reasons = "; ".join(doc.reasons) if doc.state == fmf.REVIEW else ""
        text = f"Gesicht zuordnen: {head.name!r} – Anker ziehen, Esc schließt"
        services.status(f"{text} · {reasons}" if reasons else text)

    def leave(self, status: Optional[str] = "Gesicht zuordnen geschlossen") -> bool:
        if self.session is None:
            return False
        services = self.services
        if self._drag is not None:
            self.cancel_drag()
        if self._stroke is not None:
            self.stroke_cancel()
        self.commit_region_gain()
        self._leave_regions()
        self.worker.cancel()
        self._pending_propose, self._repropose = False, None
        self._keep_cache()
        services.interaction.end(self.session)
        self.session = None
        self.host.preview.clear()
        self.host.refresh_preview()
        self.host.set_jaw_corrective(True)
        saved, self._saved_view = self._saved_view, None
        if saved is not None:
            self.host.restore_view(saved)
        self.head = None
        if status is not None:
            services.status(status)
        services.refresh_hover()
        return True

    def _keep_cache(self) -> None:
        doc = self.document
        if doc is None:
            return
        if self.derived is not None:
            doc.cache["derived"] = self.derived
            doc.cache["prints"] = dict(self.prints)
            doc.cache["full"] = self.full
        if self.proposal is not None:
            doc.cache["proposal"] = self.proposal
            doc.cache["rest"] = self.prints.get("rest_sha256")

    def set_document(self, document: Optional[fmf.FaceMapDocument]) -> None:
        """A loaded scene's document (or None)."""
        self.release()
        self.document = document

    def release(self) -> None:
        """The scene goes: the build is cancelled, the document and its derived data dropped."""
        if self.session is not None:
            self.leave(status=None)
        self.worker.cancel()
        self.document = None
        self.derived = self.full = self.proposal = self.contours = None
        self.violations, self.differs = {}, {}
        self.target = None
        self.region_proposal, self._proposal_corr, self.region_mismatch = None, None, None
        self._field_key = self._field = None

    def shutdown(self) -> None:
        self.worker.shutdown()

    def head_gone(self) -> bool:
        return self.head is None or self.head.id not in self.services.scene.objects

    # -- the document's value --------------------------------------------------------------------------------------

    def _push(self, after: fm.FaceMapping, description: str, before: Optional[fm.FaceMapping] = None,
              companion=None) -> bool:
        """One History entry for the mapping value; `companion` (a not yet applied command, the capture conversion of
        a binding) joins it."""
        doc = self.document
        before = doc.mapping if before is None else before
        if after == before:
            doc.mapping = before
            return False
        services = self.services
        selection_before = services.selection_snapshot()
        doc.mapping = after
        doc.dirty = True
        command = FaceMappingCommand(doc, before, after, description)
        if companion is not None:
            from ..scene_objects import CompositeCommand

            companion.redo()
            command = CompositeCommand([command, companion], description)
        services.history.push(command)
        services.record_selection_history(selection_before, mesh_step=False)
        self._changed()
        if companion is not None:
            self.host.capture_changed()
        return True

    def capture_bindings(self) -> tuple:
        """`(head ObjectId or None, {expression: LayerId})` for the capture import (AD-053 §6.2): the mapping's head
        and every character-set entry whose target is still there under the name it was bound with (§5.3's
        `layer_name` check: a renamed or deleted target counts as unbound, so its samples stay `expression`)."""
        from core.ids import LayerId

        mapping = self.mapping
        if mapping is None or mapping.object_id is None:
            return None, {}
        head = self.services.scene.objects.get(mapping.object_id)
        if head is None or head.mesh is None:
            return None, {}
        mesh = head.mesh
        live = {int(x): x for x in mesh.point_layer_ids()}
        bound = {}
        for entry in mapping.character_set.entries:
            lid = live.get(int(entry.layer_id))
            if lid is not None and mesh.point_layer_info(lid).name == entry.layer_name:
                bound[entry.expression] = LayerId(int(entry.layer_id))
        return mapping.object_id, bound

    def after_history(self) -> None:
        """After Undo / Redo (the app's hook): re-validate and refresh the quick preview."""
        if self.session is None or self.document is None or self.document.mapping is None:
            return
        if self.selected is not None and self.mapping.entry(self.selected) is None:
            self.selected = None
        self._changed()

    def _changed(self) -> None:
        self._revalidate()
        self._quick()
        self._show_preview()
        self._show_regions()
        self._character_version += 1

    # -- the character set (AD-053 §5.3, §13 slice 2) ----------------------------------------------------------------

    def load_performer_profile(self, path) -> bool:
        """A performer profile for the batch proposal and the Gollum preview (session state, like the Test-Aufnahme
        - not part of the document)."""
        from pathlib import Path

        from ..performer import profile as pf

        try:
            profile = pf.load(path)
        except pf.ProfileError as exc:
            self.performer_profile_error = str(exc)
            self.services.status(str(exc))
            return False
        self.performer_profile = profile
        self.performer_profile_path = Path(path)
        self.performer_profile_error = None
        self._character_version += 1
        self.services.status(
            f"Darsteller-Profil geladen: {profile.display_name or Path(path).name} ({len(profile.picked())} Ausdrücke)"
        )
        return True

    def character_rows(self) -> tuple:
        """One row per performer expression that is picked or already bound: `(expression, picked, entry, status)`;
        `status` is `character_propose.UNTOUCHED` / `.TOPOLOGY_ONLY` / `.EDITED`, ``"dead"`` (the target is gone) or
        None (no entry, nothing to compare). `classify()` hashes a layer's values, so this is cached across the GUI's
        per-frame polling (`gui.face_map_model.state`) and only recomputed when `_character_version` moves (a real
        mesh/mapping change, or a newly loaded profile) - Manu 2026-12-28, the batch proposal made the panel crawl."""
        key = self._character_version
        if self._character_rows_cache_key == key:
            return self._character_rows_cache
        from .. import character_propose as cp
        from ..performer.vocabulary import NAMES

        mapping = self.mapping
        character_set = fm.CharacterSet() if mapping is None else mapping.character_set
        picked = set(() if self.performer_profile is None else self.performer_profile.picked())
        mesh = self.head.mesh if self.head is not None else None
        live_ids = frozenset() if mesh is None else frozenset(int(x) for x in mesh.point_layer_ids())
        rows = []
        for name in NAMES:
            entry = character_set.entry(name)
            if entry is None and name not in picked:
                continue
            status = None
            if entry is not None:
                status = "dead" if entry.layer_id not in live_ids else cp.classify(mesh, entry.layer_id, entry)
            rows.append((name, name in picked, entry, status))
        self._character_rows_cache_key = key
        self._character_rows_cache = tuple(rows)
        return self._character_rows_cache

    def _free_layer_name(self, mesh, base: str) -> str:
        taken = {mesh.point_layer_info(x).name for x in mesh.point_layer_ids()}
        if base not in taken:
            return base
        k = 2
        while f"{base} ({k})" in taken:
            k += 1
        return f"{base} ({k})"

    def _apply_character_proposals(self, proposals: dict, description: str) -> bool:
        """Writes `proposals` (name -> `character_propose.Proposal`) as new or refreshed point layers, each with a
        fresh ``proposed`` `CharacterSetEntry` - one Undo step (the layer writes and one `FaceMappingCommand`, AD-053
        §5.3: "one `CompositeCommand`")."""
        from core import PointLayerInfo
        from core.ids import LayerId, VertexId

        from .. import character_propose as cp
        from ..performer.vocabulary import VOCABULARY_ID
        from ..scene_objects import CompositeCommand

        services = self.services
        mapping = self.mapping
        character_set = mapping.character_set
        if not character_set.vocabulary:
            character_set = replace(character_set, vocabulary=VOCABULARY_ID)
        performer_sha = None if self.performer_profile is None else self.performer_profile.content_sha256
        companion = FaceMappingCommand(self.document, mapping, None, description)
        # AD-053 SO-1.5: the capture's expression channels of the names bound here are converted in the same step
        bundle = CompositeCommand([companion], description)
        head_id = mapping.object_id if mapping.object_id is not None else (None if self.head is None else self.head.id)

        def mutate(m):
            result = character_set
            bound = {}
            for name, proposal in proposals.items():
                old = character_set.entry(name)
                if old is not None and int(old.layer_id) in [int(x) for x in m.point_layer_ids()]:
                    lid = LayerId(int(old.layer_id))
                    for vid in old.proposal_vertex_ids:
                        if vid not in proposal.offsets:
                            m.set_layer_value(lid, VertexId(vid), (0.0, 0.0, 0.0))
                else:
                    lid = m.add_point_layer(PointLayerInfo(self._free_layer_name(m, name)))
                for vid, offset in proposal.offsets.items():
                    m.set_layer_value(lid, VertexId(vid), offset)
                vertex_ids = proposal.vertex_ids()
                rows = [(v, proposal.offsets[v]) for v in vertex_ids]
                entry = fm.CharacterSetEntry(
                    name, int(lid), m.point_layer_info(lid).name, fm.PROPOSED, proposal.content_sha256(),
                    cp.offsets_sha256(rows), performer_sha, vertex_ids)
                result = result.with_entry(entry)
                bound[name] = lid
            companion.after = mapping.with_character_set(result)
            converted = self.host.capture_binding(head_id, bound)
            if converted is not None:
                bundle.commands.append(converted)
            return None

        done = services.mesh_transaction(description, mutate, moved_of=lambda _: set(), companion=bundle)
        if done.changed:
            self._changed()
            if len(bundle.commands) > 1:
                self.host.capture_changed()
        return done.changed

    def propose_character_set(self, names: Optional[tuple] = None) -> bool:
        """„Vorschläge für alle Ausdrücke machen“: batch-proposes Gollum targets from the performer profile through
        the current Face Mapping (`character_propose.propose`, the live preview's own pipeline). A `kept` / `artist`
        entry is never touched; a `proposed` entry whose layer drifted without protection is promoted to `artist`
        (never overwritten on its own); one still awaiting its „nur Topologie geändert“ confirmation is left for
        that action. Default `names`: every expression the profile has picked."""
        from .. import character_propose as cp

        services = self.services
        label = "Vorschläge (Gesicht zuordnen)"
        profile = self.performer_profile
        mapping = self.mapping
        if profile is None:
            services.status(f"{label}: erst ein Darsteller-Profil laden")
            return False
        if mapping is None or self.derived is None or self.target is None:
            services.status(f"{label}: erst einen vollständigen Aufbau abwarten")
            return False
        picked = profile.picked()
        names = picked if names is None else tuple(n for n in names if n in picked)
        if not names:
            services.status(f"{label}: das Profil hat noch keinen gewählten Ausdruck")
            return False
        mesh = services.scene.mesh
        character_set = mapping.character_set
        build_names, promote = [], []
        for name in names:
            entry = character_set.entry(name)
            if entry is None:
                build_names.append(name)
                continue
            if entry.state != fm.PROPOSED:
                continue  # kept / artist: never touched by a batch run
            status = cp.classify(mesh, entry.layer_id, entry)
            if status == cp.UNTOUCHED:
                build_names.append(name)
            elif status == cp.EDITED:
                promote.append(entry)
            # TOPOLOGY_ONLY: its own action first ("nur Topologie geändert")
        if not build_names and not promote:
            services.status(f"{label}: nichts zu tun (geschützt oder „nur Topologie geändert“ wartet)")
            return False
        f, hold = self.region_field() or (None, None)
        proposals = cp.propose(self.derived, self.target, profile, mapping.jaw_max_deg, mapping.strength, f, hold,
                               names=tuple(build_names))
        if promote:
            character_set = mapping.character_set
            for entry in promote:
                character_set = character_set.with_entry(replace(entry, state=fm.CHAR_ARTIST))
            self._push(mapping.with_character_set(character_set),
                       f"{label}: {len(promote)} bearbeitet - geschützt", before=mapping)
            mapping = self.mapping
        if not proposals:
            services.status(f"{label}: {len(promote)} bearbeitete Ziele geschützt, sonst nichts zu tun")
            return True
        n = len(proposals)
        description = f"{label} ({n} Ausdruck{'e' if n != 1 else ''})"
        done = self._apply_character_proposals(proposals, description)
        note = f" · {len(promote)} bearbeitete Ziele geschützt" if promote else ""
        services.status(f"{label}: {n} Ausdruck{'e' if n != 1 else ''} vorgeschlagen{note} (Strg+Z nimmt es zurück)")
        return done or bool(promote)

    def apply_character_proposal(self, name: str) -> bool:
        """„Vorschlag übernehmen“: a fresh proposal for exactly `name`, regardless of its protection - the explicit
        action a `kept` / `artist` / drifted entry needs (AD-053 §5.3)."""
        from .. import character_propose as cp

        services = self.services
        label = f"Vorschlag übernehmen ({name})"
        profile = self.performer_profile
        mapping = self.mapping
        if profile is None or mapping is None or self.derived is None or self.target is None:
            services.status(f"{label}: Darsteller-Profil und ein vollständiger Aufbau nötig")
            return False
        if name not in profile.picked():
            services.status(f"{label}: im Profil nicht gewählt")
            return False
        f, hold = self.region_field() or (None, None)
        proposals = cp.propose(self.derived, self.target, profile, mapping.jaw_max_deg, mapping.strength, f, hold,
                               names=(name,))
        done = self._apply_character_proposals(proposals, label)
        if done:
            services.status(f"{label}: übernommen (Strg+Z nimmt es zurück)")
        return done

    def keep_character(self, name: str) -> bool:
        """„Behalten“: a `proposed` entry becomes `kept` - protected like `artist`, one Undo step, no mesh change."""
        mapping = self.mapping
        if mapping is None:
            return False
        entry = mapping.character_set.entry(name)
        if entry is None or entry.state != fm.PROPOSED:
            return False
        after = mapping.with_character_set(mapping.character_set.with_entry(replace(entry, state=fm.KEPT)))
        done = self._push(after, f"Charakter-Ziel {name!r} behalten")
        if done:
            self.services.status(f"{name!r}: behalten (geschützt, Strg+Z nimmt es zurück)")
        return done

    def bind_existing_character(self, name: str, layer_id) -> bool:
        """„Dieses Ziel für diesen Ausdruck“: an existing Gollum target bound by hand - `artist`, no proposal (AD-053
        §5.3). No mesh change, one Undo step."""
        mesh = self.head.mesh if self.head is not None else None
        mapping = self.mapping
        if mesh is None or mapping is None:
            return False
        from core.ids import LayerId

        lid = LayerId(int(layer_id))
        if lid not in mesh.point_layer_ids():
            return False
        entry = fm.CharacterSetEntry(name, int(lid), mesh.point_layer_info(lid).name, fm.CHAR_ARTIST)
        after = mapping.with_character_set(mapping.character_set.with_entry(entry))
        companion = self.host.capture_binding(
            self.head.id if mapping.object_id is None else mapping.object_id, {name: lid})
        done = self._push(after, f"Charakter-Ziel {name!r}: {mesh.point_layer_info(lid).name!r} zugewiesen",
                          companion=companion)
        if done:
            self.services.status(f"{name!r}: {mesh.point_layer_info(lid).name!r} zugewiesen (Strg+Z nimmt es zurück)")
        return done

    def topology_only_names(self) -> tuple:
        """Expressions whose target only gained vertices (a Loop Insert) since the last proposal - shown as one
        group, one confirmation for all of them (AD-053 §5.3). Reads `character_rows()`'s own (cached) classification
        rather than hashing the layers again - this and `character_rows()` used to each run `classify()` once per
        entry, per GUI frame."""
        from .. import character_propose as cp

        return tuple(name for name, _picked, entry, status in self.character_rows()
                     if entry is not None and entry.state == fm.PROPOSED and status == cp.TOPOLOGY_ONLY)

    def confirm_topology_only(self) -> bool:
        """The „nur Topologie geändert“ group's one action: rebases every such entry's hashes and VertexIds on the
        target as it is now (the artist's values untouched) - no mesh change, one Undo step for the whole group."""
        from .. import character_propose as cp

        mapping = self.mapping
        names = self.topology_only_names()
        if mapping is None or not names:
            return False
        mesh = self.head.mesh
        character_set = mapping.character_set
        for name in names:
            entry = character_set.entry(name)
            lid = entry.layer_id
            full_hash = cp.layer_sha256(mesh, lid)
            vertex_ids = tuple(sorted(int(v) for v, _ in cp.layer_rows(mesh, lid)))
            character_set = character_set.with_entry(replace(
                entry, proposal_sha256=full_hash, proposal_vertices_sha256=full_hash, proposal_vertex_ids=vertex_ids))
        done = self._push(mapping.with_character_set(character_set),
                          f"„Nur Topologie geändert“ bestätigt ({len(names)})")
        if done:
            self.services.status(f"{len(names)} Ziel{'e' if len(names) != 1 else ''}: Topologie-Änderung bestätigt "
                                 "(Strg+Z nimmt es zurück)")
        return done

    # -- the session-only Gollum preview (P-12, decided) ---------------------------------------------------------------

    def character_preview_result(self) -> Optional[np.ndarray]:
        """P-12: the weighted mix of the bound targets for the shown take's current frame - `None` outside the
        preview or without everything it needs. Never a mesh write, never a key, never saved (module docstring: the
        preview stage only)."""
        if not self.character_preview or self.target is None:
            return None
        mapping = self.mapping
        profile = self.performer_profile
        ref = self.host.face_mesh()
        if mapping is None or profile is None or ref is None or ref.index is None:
            return None
        from .. import character_propose as cp
        from ..performer import prep
        from ..performer.solver import Solver

        asset = ref.asset
        row = int(ref.index)
        if not asset.face[row]:
            return None
        bound = tuple((e.expression, e.layer_id) for e in mapping.character_set.entries)
        names = tuple(sorted({n for n, _ in bound} & set(profile.picked())))
        if not names:
            return None
        solver_key = (profile.content_sha256, names)
        key = (id(asset), row, solver_key)
        solver = self._character_solver
        if solver is None or self._character_solver_key != solver_key:
            solver = Solver(profile.neutral, profile.solve_shapes(True), names, self._character_settings)
            self._character_solver, self._character_solver_key = solver, solver_key
        if self._character_frame_key == key:
            w = self._character_frame_w
        else:
            fr = prep.frame(asset.points[row], asset.matrix[row], asset.resolution, profile.depth_k, profile.neutral)
            w, _rebuilt = solver.fit(fr.residual[None])
            w = w[0]
            self._character_frame_key, self._character_frame_w = key, w
        mesh = self.head.mesh
        row_of = self.target.row_of()
        D = np.zeros_like(self.target.V)
        by_name = dict(bound)
        for name, weight in zip(names, w):
            if weight <= 0.0:
                continue
            lid = by_name.get(name)
            if lid is None:
                continue
            from core.ids import LayerId

            for vid, value in cp.layer_rows(mesh, LayerId(int(lid))):
                r = row_of.get(vid)
                if r is not None:
                    D[r] += float(weight) * np.asarray(value, dtype=np.float64)
        return D

    # -- validation (AD-051 §6) -------------------------------------------------------------------------------------

    def _corner_positions(self) -> dict:
        mapping = self.mapping
        out = {}
        for rule in CORNER_RULES:
            c = next((e for e in mapping.correspondences if e.rule == rule), None)
            if c is not None and c.target is not None:
                out[rule] = np.asarray(c.target.rest, dtype=np.float64)
        return out

    def _revalidate(self) -> None:
        mapping = self.mapping
        self.violations, self.differs = {}, {}
        if mapping is None or self.target is None:
            return
        V = self.target.V
        if self.proposal is not None:
            self.contours = rg.split_contours(V, self.proposal["contours"], self._corner_positions())
        else:
            self.contours = None
        for c in mapping.correspondences:
            if c.target is None:
                continue
            if self.contours is not None and c.source.kind == fm.LANDMARK:
                reason = fm.violation(c.group, tg.target_group(c.target.rest, self.contours))
                if reason is not None and not c.confirmed:
                    self.violations[c.id] = reason
            if self.proposal is not None and c.origin == fm.ARTIST and c.rule in self.proposal["rows"]:
                p = V[self.proposal["rows"][c.rule]]
                if np.linalg.norm(np.asarray(c.target.rest) - p) > PROPOSAL_DIFFERS_R * self.eye_r:
                    self.differs[c.id] = True

    def excluded(self) -> frozenset:
        return frozenset(self.violations)

    def pairs(self, mapping=None) -> rt.PairSet:
        mapping = self.mapping if mapping is None else mapping
        return pair_set(mapping, self.target.row_of(), self.excluded())

    def look(self, entry: fm.Correspondence) -> str:
        if not entry.enabled:
            return LOOK_DISABLED
        if entry.id in self.violations:
            return LOOK_WARN
        if entry.tracked:
            return LOOK_TRACKED
        if entry.confirmation is not None and entry.confirmed and fm.violation(
                entry.group, None if self.contours is None else tg.target_group(entry.target.rest, self.contours)):
            return LOOK_CONFIRMED
        return LOOK_AUTO if entry.origin == fm.AUTO else LOOK_ARTIST

    # -- re-snap after a topology edit (design §7.3) ----------------------------------------------------------------

    def _resnap(self) -> None:
        """Anchors whose corner vertices went are re-snapped to the nearest surface point of their stored rest
        (`tracked`, the confirmation dropped); anchors whose corners live get their rest re-evaluated. A load-time
        normalisation (no History step; the document is dirty)."""
        doc = self.document
        mapping = doc.mapping
        mesh = self.head.mesh
        topology_changed = doc.binding.get("topology_sha256") not in (None, self.prints["topology_sha256"])
        index = None
        changed = []
        for c in mapping.correspondences:
            if c.target is None:
                continue
            rest = anchor_rest(mesh, c.target.corners)
            if rest is not None:
                entry = c
                if np.max(np.abs(np.asarray(rest) - np.asarray(c.target.rest))) > 1e-9:
                    entry = c.with_rest(rest)
                if topology_changed and not share_a_face(mesh, c.target.corners):
                    entry = replace(entry, tracked=True)
                if entry != c:
                    changed.append(entry)
                continue
            index = index or SurfaceIndex(mesh)
            hit = index.closest(c.target.rest)
            if hit is None:
                continue
            position, corners = hit
            moved = c.with_target(fm.TargetAnchor.make(((int(v), w) for v, w in corners), position), origin=c.origin)
            changed.append(replace(moved, tracked=True))
        if changed:
            doc.mapping = mapping.with_entries(changed)
            doc.dirty = True

    # -- the build (AD-051 §9.1) -----------------------------------------------------------------------------------

    def _job(self, kind: str, mapping=None) -> wk.BuildInput:
        C, T = canon.load()
        mapping = self.mapping if mapping is None else mapping
        pairs = None if mapping is None else self.pairs(mapping)
        return wk.BuildInput(kind, self.target, C, T, self.algorithm, pairs, self.proposal,
                             "" if mapping is None else self.inputs_hash(mapping))

    def request_build(self) -> bool:
        """„Neu anpassen“: the full build in the worker (the last result stays shown until a valid one arrives)."""
        if self.session is None or self.mapping is None:
            return False
        if not self.pairs().points:
            self.services.status("Gesicht zuordnen: keine eingeschaltete Zuordnung – nichts zu rechnen")
            return False
        self.worker.request(self._job(wk.BUILD))
        self.last_error = None
        return True

    def cancel_build(self) -> bool:
        """„Abbrechen“."""
        if not self.worker.busy:
            return False
        self.worker.cancel()
        self._pending_propose, self._repropose = False, None
        self.services.status("Gesicht zuordnen: Rechnung abgebrochen")
        return True

    def propose_new(self) -> None:
        """„Vorschlag erstellen“: the proposer (in the worker when no proposal is cached), then one History step."""
        if self.proposal is not None:
            self._apply_new_proposal()
            return
        self._pending_propose = True
        self.worker.request(self._job(wk.PROPOSE, mapping=None))

    def repropose(self, which="all") -> bool:
        """„Neu vorschlagen“ (all automatic entries) or one entry (`cid`): the proposer's anchors; artist entries
        untouched. One History step."""
        if self.mapping is None:
            return False
        if self.proposal is None:
            self._repropose = which
            self.worker.request(self._job(wk.PROPOSE, mapping=None))
            return True
        return self._apply_repropose(which)

    def frame(self) -> None:
        """The room's tick (`Application.update_viewport`): a finished job is applied here, on the main thread."""
        if self.session is None:
            if self.worker.busy:
                self.worker.poll()
            return
        if self.head_gone():
            self.services.status("Gesicht zuordnen: der Kopf fehlt – Raum geschlossen")
            self.host.close()
            return
        if self.character_preview:
            ref = self.host.face_mesh()
            key = None if ref is None or ref.index is None else (id(ref.asset), int(ref.index))
            if key != self._character_preview_frame:
                self._character_preview_frame = key
                self._show_preview()
        result = self.worker.poll()
        if result is None:
            return
        import threading

        if result.cancelled:
            return
        if result.error is not None:
            self.last_error = result.error
            self.services.status(f"Gesicht zuordnen: Rechnung fehlgeschlagen ({result.error}) – letztes Ergebnis bleibt")
            return
        if result.kind == wk.PROPOSE:
            self.proposal = result.value
            if self._pending_propose:
                self._pending_propose = False
                self._apply_new_proposal()
            elif self._repropose is not None:
                which, self._repropose = self._repropose, None
                self._apply_repropose(which)
            else:
                self._revalidate()
            return
        derived = result.value
        if derived.inputs_sha256 != self.inputs_hash():
            if not self.worker.busy:
                self.request_build()  # stale: dropped, a new build from the current state
            return
        self.applied_in.append(threading.current_thread().name)
        self.derived = self.full = derived
        self.proposal = derived.proposal
        self.last_build_s = result.seconds
        self._keep_cache()
        self._revalidate()
        self._update_region_proposal()
        self._show_preview()
        self.services.status(f"Gesicht zuordnen: vollständig angepasst ({result.seconds:.1f} s)")

    def _apply_new_proposal(self) -> None:
        rows = self.proposal["rows"]
        vids = self.target.vids
        rows_vid = {rule: vids[row] for rule, row in rows.items()}
        rest_of = {vids[row]: self.target.V[row] for row in rows.values()}
        doc = self.document
        before = doc.mapping if doc is not None else None
        new = fm.from_proposal(rows_vid, rest_of, object_id=self.head.id)
        if doc is None:
            doc = self.document = fmf.FaceMapDocument(None, fmf.NEW, dirty=True)
        elif doc.state in (fmf.REFUSED,):
            doc.state, doc.raw, doc.reasons = fmf.NEW, None, ()
        self._push(new, "Face mapping: proposal", before=before)
        self.request_build()
        missing = [c.name for c in new.correspondences if c.target is None]
        text = "Gesicht zuordnen: Vorschlag erstellt (Strg+Z nimmt ihn zurück)"
        self.services.status(f"{text}; fehlt: {', '.join(missing)}" if missing else text)

    def _apply_repropose(self, which) -> bool:
        mapping = self.mapping
        rows = self.proposal["rows"]
        vids, V = self.target.vids, self.target.V
        changed = []
        for c in mapping.correspondences:
            if c.rule not in fm.RULES:
                continue
            if which == "all" and c.origin != fm.AUTO:
                continue
            if which != "all" and c.id != which:
                continue
            row = rows.get(c.rule)
            if row is None:
                continue
            anchor = fm.TargetAnchor(((int(vids[row]), 1.0),), tuple(float(x) for x in V[row]))
            if c.target != anchor or c.origin != fm.AUTO:
                changed.append(c.with_target(anchor, origin=fm.AUTO))
        if not changed:
            self.services.status("Gesicht zuordnen: Vorschlag unverändert")
            return False
        label = "Face mapping: re-propose" if which == "all" else "Face mapping: adopt proposal"
        self._push(mapping.with_entries(changed), label)
        self.services.status(f"Gesicht zuordnen: {len(changed)} Zuordnung(en) neu vorgeschlagen (Strg+Z nimmt es zurück)")
        return True

    def _quick(self) -> None:
        """The quick tier after a change (synchronous, AD-051 §9.1)."""
        d = self.derived
        if d is None or self.mapping is None:
            return
        pairs = self.pairs()
        if not pairs.points:
            return
        full = self.full
        if full is not None and full.inputs_sha256 == self.inputs_hash():
            self.derived = full  # back to the value of the last full build (an Undo): its result, not a re-solve
            return
        t0 = time.perf_counter()
        try:
            self.derived = rt.quick(d, pairs, self.inputs_hash())
        except (np.linalg.LinAlgError, ValueError) as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            return
        self.last_quick_s = time.perf_counter() - t0

    # -- artist actions (one History step each, AD-051 §7) ----------------------------------------------------------

    def _entry(self, cid: int) -> Optional[fm.Correspondence]:
        mapping = self.mapping
        return None if mapping is None else mapping.entry(cid)

    def set_enabled(self, cid: int, on: bool) -> bool:
        c = self._entry(cid)
        if c is None or c.enabled == bool(on):
            return False
        self._push(self.mapping.with_entry(replace(c, enabled=bool(on))),
                   f"Face mapping: {'enable' if on else 'disable'} {c.name}")
        self.services.status(f"Gesicht zuordnen: {c.name} {'eingeschaltet' if on else 'abgeschaltet'}")
        return True

    def remove(self, cid: int) -> bool:
        c = self._entry(cid)
        if c is None:
            return False
        self._push(self.mapping.removed(cid), f"Face mapping: remove {c.name}")
        if self.selected == cid:
            self.selected = None
        self.services.status(f"Gesicht zuordnen: {c.name} entfernt (Strg+Z holt sie zurück)")
        return True

    def confirm(self, cid: int) -> bool:
        """„Gruppe bestätigen“ (A-4): bound to exactly this pair (§6.1)."""
        c = self._entry(cid)
        if c is None or c.target is None or c.confirmed:
            return False
        self._push(self.mapping.with_entry(c.confirm()), f"Face mapping: confirm {c.name}")
        self.services.status(f"Gesicht zuordnen: {c.name} bestätigt – gilt nur für genau dieses Paar")
        return True

    def check_all(self) -> bool:
        """„Alle prüfen“: every re-snapped (?) anchor counts as looked at (one step; design §7.3)."""
        mapping = self.mapping
        tracked = [] if mapping is None else [replace(c, tracked=False) for c in mapping.correspondences if c.tracked]
        if not tracked:
            return False
        self._push(mapping.with_entries(tracked), "Face mapping: check all")
        self.services.status(f"Gesicht zuordnen: {len(tracked)} nachgeführte Anker geprüft")
        return True

    def place(self, cid: int, corners) -> bool:
        """An anchor set to `corners` ((VertexId, w), ...) on the base (what a drag's release commits; one step)."""
        c = self._entry(cid)
        rest = None if c is None else anchor_rest(self.head.mesh, corners)
        if rest is None:
            return False
        anchor = fm.TargetAnchor.make(((int(v), w) for v, w in corners), rest)
        return self._push(self.mapping.with_entry(c.with_target(anchor)), f"Face mapping: move {c.name}")

    def select(self, cid: Optional[int]) -> None:
        """A list row or an anchor: highlighted, its landmark scrolled into the inset."""
        self.selected = cid
        c = None if cid is None else self._entry(cid)
        if c is not None and c.source.kind == fm.LANDMARK:
            self._scroll_inset_to(c.source.index)

    def add_at(self, landmark: int, corners, position) -> bool:
        """A new correspondence: landmark -> the anchor `corners` (1 step)."""
        mapping = self.mapping
        if mapping is None:
            return False
        if any(c.source.kind == fm.LANDMARK and c.source.index == landmark for c in mapping.correspondences):
            self.services.status(f"Gesicht zuordnen: Punkt {landmark} hat schon eine Zuordnung")
            return False
        rest = anchor_rest(self.head.mesh, corners)
        if rest is None:
            return False
        base = next((name for _r, lm, name, _k in fm.MARKERS if lm == landmark), f"Punkt {landmark}")
        name = mapping.free_name(base)
        after, entry = mapping.added(name, fm.SourceRef.landmark(landmark),
                                     fm.TargetAnchor.make(((int(v), w) for v, w in corners), rest))
        self._push(after, f"Face mapping: add {name}")
        self.selected, self.source_pick = entry.id, None
        warn = self.violations.get(entry.id)
        text = f"Gesicht zuordnen: {name} angelegt"
        self.services.status(f"{text} – (!) {warn}" if warn else text)
        return True

    # -- preview (AD-051 §5, §6.2) ---------------------------------------------------------------------------------

    def set_preview(self, choice: str) -> bool:
        if choice not in PREVIEW_LABELS:
            raise ValueError(choice)
        if choice in (COMPRESSED, STRETCHED) and self._take_shapes(choice) is None:
            self.services.status("Gesicht zuordnen: keine Aufnahme geladen oder Bildnummern fehlen")
            return False
        self.preview = choice
        self._show_preview()
        return True

    def set_compare(self, before: bool) -> None:
        self.compare = bool(before)
        self._show_preview()

    def set_jaw_corrective(self, on: bool) -> None:
        """A-6: „Kiefer-Korrektur mitzeigen“ (default ON); OFF holds the head's `jaw_open`-driven weights at 0 % for
        the preview only (restored on close, never saved, no History step)."""
        self.jaw_corrective = bool(on)
        if self.session is not None:
            self.host.set_jaw_corrective(self.jaw_corrective)

    def set_character_preview(self, on: bool) -> bool:
        """P-12: „Aufnahme als Vorschau auf Gollum abspielen“ - view state, never saved, no keys."""
        on = bool(on)
        if on == self.character_preview:
            return False
        self.character_preview = on
        self._character_preview_frame = None
        if self.session is not None:
            self._show_preview()
        return True

    def set_take_frames(self, neutral=None, compressed=None, stretched=None) -> bool:
        if neutral is not None:
            a, b = int(neutral[0]), int(neutral[1])
            self.take_frames["neutral"] = (min(a, b), max(a, b))
        if compressed is not None:
            self.take_frames[COMPRESSED] = int(compressed)
        if stretched is not None:
            self.take_frames[STRETCHED] = int(stretched)
        self._shapes_cache.clear()
        if self.preview in (COMPRESSED, STRETCHED):
            self._show_preview()
        return True

    def _take_shapes(self, choice: str):
        """(neutral, shape) of a take frame, None without a face mesh or frame numbers."""
        ref = self.host.face_mesh()
        frame_no = self.take_frames.get(choice)
        if ref is None or frame_no is None:
            return None
        asset = ref.asset
        lo, hi = self.take_frames["neutral"]
        key = (id(asset), choice, frame_no, lo, hi)
        if key in self._shapes_cache:
            return self._shapes_cache[key]
        frames = np.asarray(asset.frame)
        face = np.asarray(asset.face, dtype=bool)
        neutral_rows = np.nonzero(face & (frames >= lo) & (frames <= hi))[0]
        rows = np.nonzero(face & (frames == frame_no))[0]
        if not len(neutral_rows) or not len(rows):
            return None
        C, _T = canon.load()
        points = np.asarray(asset.points[:, :mf.FACE], dtype=np.float64)
        try:
            N, (S,) = take_api.shapes(points, asset.matrix, asset.resolution, neutral_rows, [int(rows[0])], C)
        except (ValueError, np.linalg.LinAlgError):
            return None
        self._shapes_cache[key] = (N, S)
        return N, S

    def _source(self, choice: str):
        if choice in (SYN_COMPRESSED, SYN_STRETCHED):
            C, _T = canon.load()
            return C, mf.expression(C, "compressed" if choice == SYN_COMPRESSED else "stretched")
        return self._take_shapes(choice)

    def preview_result(self, choice: Optional[str] = None) -> Optional[rt.FrameResult]:
        """The current derived data applied to `choice` (default: the shown preview), None in Neutral / without
        derived data."""
        choice = self.preview if choice is None else choice
        if choice == NEUTRAL or self.derived is None or self.target is None:
            return None
        src = self._source(choice)
        if src is None:
            return None
        S0, S1 = src
        mapping = self.mapping
        t0 = time.perf_counter()
        f, hold = self.region_field() or (None, None)
        result = rt.frame(self.derived, self.target, S0, S1, mapping.jaw_max_deg, mapping.strength, f, hold)
        self.last_frame_s = time.perf_counter() - t0
        return result

    def _show_preview(self) -> None:
        if self.session is None:
            return
        host = self.host
        if not self.compare and self.character_preview:
            D = self.character_preview_result()
            if D is not None:
                from core.ids import VertexId

                host.preview.show(self.head.id, [VertexId(v) for v in self.target.vids], D)
                self.preview_jaw_percent = 0
                host.set_jaw_percent(self.preview_jaw_percent)
                host.refresh_preview()
                return
        result = None if self.compare else self.preview_result()
        if result is None:
            host.preview.clear()
            self.preview_jaw_percent = 0
        else:
            D = result.residual - self.target.V
            from core.ids import VertexId

            host.preview.show(self.head.id, [VertexId(v) for v in self.target.vids], D)
            self.preview_jaw_percent = int(round(100.0 * result.jaw_fraction))
        host.set_jaw_percent(self.preview_jaw_percent)
        host.refresh_preview()

    # -- anchors on the window ------------------------------------------------------------------------------------

    def _surface(self):
        """The mesh anchors are evaluated on: the shown cage in a preview, else the base (Neutral is the rest)."""
        if self.preview != NEUTRAL and not self.compare:
            shown = self.host.shown_surface()
            if shown is not None:
                return shown
        return self.head.mesh

    def anchor_px(self) -> dict:
        """cid -> window pixel of every anchor (front or back: the anchors are few and drawn on top)."""
        mapping = self.mapping
        if mapping is None or self.session is None:
            return {}
        services = self.services
        camera = services.edit_camera
        width, height = services.viewport_size
        surface = self._surface()
        out = {}
        for c in mapping.correspondences:
            if c.target is None:
                continue
            p = c.target.rest if surface is self.head.mesh else anchor_rest(surface, c.target.corners)
            if p is None:
                continue
            px = camera.project_to_screen(tuple(p), width, height)
            if px is not None:
                out[c.id] = px
        return out

    def anchor_at(self, x: float, y: float) -> Optional[int]:
        best, best_d = None, PICK_PX
        for cid, (px, py) in self.anchor_px().items():
            d = math.hypot(px - x, py - y)
            if d <= best_d:
                best, best_d = cid, d
        return best

    def _hit(self, x: float, y: float):
        services = self.services
        face = services.pick_face(x, y)
        if face is None:
            return None
        width, height = services.viewport_size
        return face_hit(services.edit_camera, services.query_mesh, face, x, y, width, height)

    # -- the drag -------------------------------------------------------------------------------------------------

    def press(self, x: float, y: float) -> bool:
        """A plain LMB press on the viewport: take an anchor (True = a drag runs), or place the new correspondence's
        anchor, or choose nothing."""
        services = self.services
        if self.mapping is None:
            services.status("Gesicht zuordnen: noch keine Zuordnung – der Vorschlag wird erstellt")
            return False
        if self.read_only:
            services.status("Gesicht zuordnen: viele Anker nachgeführt (?) – erst „Alle prüfen“")
            return False
        if self.preview != NEUTRAL:
            self.set_preview(NEUTRAL)  # A-5: anchors are edited in Neutral only
            services.status("Gesicht zuordnen: Anker nur in Neutral – zurück auf Neutral geschaltet")
            return False
        cid = self.anchor_at(x, y)
        if cid is None:
            if self.source_pick is not None:
                hit = self._hit(x, y)
                if hit is None:
                    services.status("Gesicht zuordnen: der Klick liegt nicht auf dem Kopf")
                    return False
                self.add_at(self.source_pick, hit[1], hit[0])
                return False
            self.selected = None
            return False
        self.select(cid)
        entry = self.mapping.entry(cid)
        partner = None
        definition = self.head.mesh.symmetry_definition
        if definition is not None:
            other = self.mapping.partner(cid)
            partner = None if other is None else other.id
        index = SurfaceIndex(self.head.mesh) if partner is not None else None
        self._drag = _Drag(cid, self.mapping, partner, index)
        services.status(f"Gesicht zuordnen: {entry.name} ziehen – Esc bricht ab")
        return True

    def drag_to(self, x: float, y: float) -> None:
        drag = self._drag
        if drag is None:
            return
        hit = self._hit(x, y)
        if hit is None:
            return
        position, corners = hit
        rest = anchor_rest(self.head.mesh, corners)
        if rest is None:
            return
        doc = self.document
        mapping = doc.mapping
        entry = mapping.entry(drag.cid)
        anchor = fm.TargetAnchor.make(((int(v), w) for v, w in corners), rest)
        changed = [entry.with_target(anchor)]
        if drag.partner is not None and drag.index is not None:
            mirrored = mirror_point(self.head.mesh.symmetry_definition, rest)
            snap = drag.index.closest(mirrored)
            if snap is not None:
                p, cs = snap
                changed.append(mapping.entry(drag.partner).with_target(
                    fm.TargetAnchor.make(((int(v), w) for v, w in cs), p)))
        doc.mapping = mapping.with_entries(changed)
        drag.moved = True

    def release(self) -> bool:
        """The release: one History step (none when the anchor did not move)."""
        drag, self._drag = self._drag, None
        if drag is None:
            return False
        if not drag.moved:
            self.document.mapping = drag.before
            return False
        entry = self.mapping.entry(drag.cid)
        pushed = self._push(self.document.mapping, f"Face mapping: move {entry.name}", before=drag.before)
        warn = self.violations.get(drag.cid)
        text = f"Gesicht zuordnen: {entry.name} gesetzt"
        self.services.status(f"{text} – (!) {warn} (nicht mitgerechnet, bis bestätigt)" if warn else text)
        return pushed

    def cancel_drag(self) -> bool:
        drag, self._drag = self._drag, None
        if drag is None:
            return False
        self.document.mapping = drag.before
        self.services.status("Gesicht zuordnen: Ziehen abgebrochen")
        return True

    # -- the inset ----------------------------------------------------------------------------------------------

    def inset_box(self) -> tuple:
        width, height = self.services.viewport_size
        size = min(INSET_PX, 0.45 * height, 0.45 * width)
        left, bottom = self.inset_offset
        return (left + INSET_MARGIN, bottom + INSET_MARGIN, size, size)

    def over_inset(self, x: float, y: float) -> bool:
        return self.session is not None and inside(self.inset_box(), x, y)

    def inset_points(self) -> np.ndarray:
        """The canonical face in the head's object space: after the fit's similarity when there is one."""
        d = self.derived
        if d is not None:
            return np.asarray(d.fit.S_sim)
        return canon.points()

    def _inset_px(self) -> tuple[np.ndarray, float]:
        return inset_project(self.inset_points(), self.services.edit_camera.basis(), self.inset_box(),
                             self.inset_view)

    def inset_landmark_at(self, x: float, y: float) -> int:
        px, _s = self._inset_px()
        return int(np.argmin(np.hypot(px[:, 0] - x, px[:, 1] - y)))

    def inset_pick(self, x: float, y: float) -> int:
        """A press in the inset: the nearest landmark (never nothing). With a correspondence it is selected; without
        one it becomes the source of a new correspondence (the next click on the head places it)."""
        lm = self.inset_landmark_at(x, y)
        mapping = self.mapping
        entry = None if mapping is None else next(
            (c for c in mapping.correspondences if c.source.kind == fm.LANDMARK and c.source.index == lm), None)
        if entry is not None:
            self.source_pick = None
            self.select(entry.id)
            self.services.status(f"Gesicht zuordnen: {self.landmark_label(lm)}")
        else:
            self.source_pick = lm
            self.selected = None
            self.services.status(f"Gesicht zuordnen: {self.landmark_label(lm)} – jetzt die Stelle auf dem Kopf klicken")
        return lm

    def inset_zoom(self, zoom_in: bool, x: float, y: float) -> None:
        view = self.inset_view
        box = self.inset_box()
        _px, s = self._inset_px()
        cx, cy = box[0] + 0.5 * box[2], box[1] + 0.5 * box[3]
        u = (x - cx) / s + view.pan[0]
        v = (y - cy) / s + view.pan[1]
        z = view.zoom * (INSET_ZOOM_STEP if zoom_in else 1.0 / INSET_ZOOM_STEP)
        z = min(max(z, INSET_ZOOM[0]), INSET_ZOOM[1])
        s2 = s * z / view.zoom
        view.zoom = z
        view.pan = (u - (x - cx) / s2, v - (y - cy) / s2)
        if z == INSET_ZOOM[0]:
            view.pan = (0.0, 0.0)

    def inset_pan(self, dx: float, dy: float) -> None:
        _px, s = self._inset_px()
        view = self.inset_view
        view.pan = (view.pan[0] - dx / s, view.pan[1] - dy / s)

    def inset_reset(self) -> None:
        self.inset_view.reset()

    def _scroll_inset_to(self, landmark: int) -> None:
        if self.session is None:
            return
        px, s = self._inset_px()
        box = self.inset_box()
        x, y = px[landmark]
        if not inside(box, x, y):
            cx, cy = box[0] + 0.5 * box[2], box[1] + 0.5 * box[3]
            view = self.inset_view
            view.pan = (view.pan[0] + (x - cx) / s, view.pan[1] + (y - cy) / s)

    def landmark_label(self, lm: int) -> str:
        """„78 · Mundwinkel R · mouth_corner_R“ (index · name where there is one · group)."""
        name = next((n for _r, m, n, _k in fm.MARKERS if m == lm), None)
        mapping = self.mapping
        if mapping is not None:
            entry = next((c for c in mapping.correspondences
                          if c.source.kind == fm.LANDMARK and c.source.index == lm), None)
            if entry is not None:
                name = entry.name
        group = fm.group_of(lm)
        parts = [str(lm)] + ([name] if name else []) + ([group] if group != fm.NONE_GROUP else [])
        return " · ".join(parts)

    # -- hover ------------------------------------------------------------------------------------------------------

    def hover(self, x: Optional[float], y: Optional[float]) -> None:
        if self.session is None:
            return
        if x is None:
            self.hover_landmark, self.hover_anchor = -1, None
            self.region_hover = None
            if self.mode == MODE_REGIONS:
                self._show_cursor(None)
            return
        if self.over_inset(x, y):
            self.hover_landmark = self.inset_landmark_at(x, y)
            self.hover_anchor = None
            if self.mode == MODE_REGIONS:
                self.region_hover = None
                self._show_cursor(None)
        elif self.mode == MODE_REGIONS:
            self.hover_landmark, self.hover_anchor = -1, None
            self._region_hover(x, y)
        else:
            self.hover_landmark = -1
            self.hover_anchor = self.anchor_at(x, y)

    # -- drawing --------------------------------------------------------------------------------------------------

    def draw_items(self) -> Optional[FaceMapDraw]:
        if self.session is None:
            return None
        mapping = self.mapping
        px = self.anchor_px()
        hollow = self.preview != NEUTRAL and not self.compare
        anchors = []
        if mapping is not None:
            for c in mapping.correspondences:
                p = px.get(c.id)
                if p is not None:
                    anchors.append(AnchorDraw(float(p[0]), float(p[1]), self.look(c), c.id == self.selected, hollow))
        inset_px, _s = self._inset_px()
        looks = [""] * len(inset_px)
        by_landmark = {}
        if mapping is not None:
            for c in mapping.correspondences:
                if c.source.kind == fm.LANDMARK and 0 <= c.source.index < len(looks):
                    looks[c.source.index] = self.look(c)
                    by_landmark[c.source.index] = c.id
        selected_lm = -1
        sel = None if self.selected is None or mapping is None else mapping.entry(self.selected)
        if sel is not None and sel.source.kind == fm.LANDMARK:
            selected_lm = sel.source.index
        elif self.source_pick is not None:
            selected_lm = self.source_pick
        hovered = self.hover_landmark
        if hovered < 0 and self.hover_anchor is not None and mapping is not None:
            h = mapping.entry(self.hover_anchor)
            hovered = h.source.index if h is not None and h.source.kind == fm.LANDMARK else -1
        label = self.landmark_label(hovered) if hovered >= 0 else ""
        box = self.inset_box()
        inset = InsetDraw(box, inset_px, tuple(looks), selected_lm, hovered, label,
                          key=(box, self.inset_view.zoom, self.inset_view.pan, inset_px[:3].tobytes(),
                               inset_px[-1].tobytes()), dot_rgb=self.inset_region_rgb())
        line = None
        focus = hovered if hovered >= 0 else selected_lm
        cid = by_landmark.get(focus)
        if cid is not None and cid in px and focus >= 0:
            x0, y0 = inset_px[focus]
            x1, y1 = px[cid]
            line = (float(x0), float(y0), float(x1), float(y1), self.look(mapping.entry(cid)))
        return FaceMapDraw(tuple(anchors), line, inset)

    # -- Phase 2: regions (AD-052) ---------------------------------------------------------------------------------

    def _enter_regions(self, head) -> None:
        """Opening: the table checked, the display rows built, the brush sized to the head."""
        try:
            self.region_table = np.asarray(rgn.load_table())
            self.region_error = None
        except rgn.RegionTableMissing as exc:
            self.region_table, self.region_error = None, str(exc)
            self.mode = MODE_MAP
        _c, radius = mesh_center_and_radius(head.mesh)
        self._bounding_radius = radius or 1.0
        if self.region_proposal is not None and len(self.region_proposal) != len(self.target.faces):
            self.region_proposal, self._proposal_corr = None, None  # from a build on another topology
        self.region_heat.build(head.mesh, self.target)
        self.region_hover = None
        self._field_key = self._field = None
        self._show_regions()

    def _leave_regions(self) -> None:
        self.services.set_weight_heat(None)
        self._clear_cursor()
        self.region_hover = None

    @property
    def regions(self) -> Optional[fm.RegionIntent]:
        mapping = self.mapping
        return None if mapping is None else mapping.regions

    def regions_refusal(self) -> Optional[str]:
        """Why „Regionen“ cannot be edited now (None = it can)."""
        if self.region_table is None:
            return f"Regionen: {self.region_error or 'Tabelle fehlt'}"
        if self.mapping is None:
            return "Regionen: noch keine Zuordnung"
        if not self.mapping.regions.readable:
            return "Regionen: aus einer neueren Mirai-Version – nur behalten, nicht bearbeitet"
        return None

    def set_mode(self, mode: str) -> bool:
        if mode not in MODE_LABELS:
            raise ValueError(mode)
        if mode == self.mode:
            return False
        if mode == MODE_REGIONS and self.region_table is None:
            self.services.status(self.regions_refusal())
            return False
        if self._drag is not None:
            self.cancel_drag()
        if self._stroke is not None:
            self.stroke_cancel()
        self.mode = mode
        self.source_pick = None
        self._clear_cursor()
        self._show_regions()
        if mode == MODE_REGIONS:
            self.services.status("Gesicht zuordnen: Regionen – LMB malt die aktive Region, Strg+LMB wählt sie, "
                                 "Shift+Rad Radius")
        return True

    def set_region_display(self, display: str) -> None:
        if display not in fmr.DISPLAY_LABELS:
            raise ValueError(display)
        self.region_display = display
        self._show_regions()

    def set_active_region(self, name: str) -> None:
        if name not in rgn.NAMES and name != fm.REGION_NONE:
            raise ValueError(name)
        self.active_region = name

    def _update_region_proposal(self) -> None:
        """The proposal from the current correspondence (only when that changed: a full build), the diagnostic count."""
        d = self.derived
        if d is None or self.region_table is None or self.target is None:
            return
        if self._proposal_corr is d.corr and self.region_proposal is not None:
            return
        t = self.target
        T = t.T
        area = 0.5 * np.linalg.norm(np.cross(t.V[T[:, 1]] - t.V[T[:, 0]], t.V[T[:, 2]] - t.V[T[:, 0]]), axis=1)
        outer_face = np.zeros(len(t.faces), dtype=bool)
        outer_face[t.tri_face[np.asarray(d.outer)[T].all(1)]] = True
        self.region_proposal = rgn.label_target(d.corr.t_tri, d.corr.t_weight, t.tri_face, area, len(t.faces),
                                                outer_face, self.region_table)
        self._proposal_corr = d.corr
        self._field_key = self._field = None
        self.region_mismatch = self._mismatch(d, area)
        self._show_regions()

    def _mismatch(self, d, area) -> Optional[int]:
        """Target triangles whose correspondence label is a lip / lid region and whose own side (the Phase-1 target
        groups) is the opposite one (AD-052 §6 item 7: a diagnostic instead of a dense-match restriction)."""
        if self.contours is None:
            return None
        table = self.region_table
        t = self.target
        count = 0
        cen = t.V[t.T].mean(1)
        for i in np.flatnonzero(d.corr.t_weight > 0.0):
            name = rgn.NAMES[int(table[d.corr.t_tri[i]])]
            if name not in fm.OPPOSITE:
                continue
            if tg.target_group(cen[i], self.contours) == fm.OPPOSITE[name]:
                count += 1
        return count

    def face_codes(self) -> Optional[np.ndarray]:
        """The shown code per face: the artist's correction where there is one, else the proposal (AD-052 §4)."""
        if self.target is None or self.region_table is None:
            return None
        proposal = self.region_proposal
        codes = (proposal.copy() if proposal is not None and len(proposal) == len(self.target.faces)
                 else np.full(len(self.target.faces), rgn.NONE_CODE, dtype=np.int64))
        regions = self.regions
        if regions is not None and regions.overrides:
            index = {f: i for i, f in enumerate(self.target.fids)}
            for face, name in regions.override_of().items():
                i = index.get(face)
                if i is not None:
                    codes[i] = rgn.CODE.get(name, rgn.NONE_CODE)
        return codes

    def region_field(self) -> Optional[tuple]:
        """(f, hold) of the current regions, None when they change nothing (all gains 1, no lock) or are unavailable.
        Cached on the value (a gain change costs one field, well under a millisecond on Head_09)."""
        regions = self.regions
        if regions is None or self.region_table is None or self.target is None or not regions.readable:
            return None
        if not regions.gains and not regions.locks:
            return None
        key = (regions.gains, regions.locks, regions.overrides, id(self.region_proposal))
        if key != self._field_key:
            t = self.target
            codes = self.face_codes()
            gains = np.array([regions.gain(n) for n in rgn.NAMES])
            locked = np.array([regions.locked(n) for n in rgn.NAMES])
            if getattr(self, "_topo_for", None) is not t:
                self._topo, self._areas, self._topo_for = rgn.topology(t.T, t.tri_face, len(t.V)), t.face_areas, t
            f = rgn.influence(len(t.V), t.T, t.tri_face, self._areas, codes, gains, locked, topo=self._topo)
            hold = rgn.held_rows(t.T, t.tri_face, codes, locked, len(t.V), topo=self._topo)
            self._field_key, self._field = key, (f, hold)
        return self._field

    def effect_at_rows(self) -> np.ndarray:
        field = self.region_field()
        return np.ones(len(self.target.V)) if field is None else field[0]

    def _show_regions(self) -> None:
        """The display on the head (only in „Regionen“; the Weight Room's sink)."""
        if self.session is None:
            return
        services = self.services
        if self.mode != MODE_REGIONS or self.region_display == fmr.DISPLAY_OFF or self.region_table is None:
            services.set_weight_heat(None)
            return
        f = self.effect_at_rows() if self.region_display == fmr.DISPLAY_EFFECT else None
        self.region_heat.set_colors(self.face_codes(), f, self.region_display)
        services.set_weight_heat(self.region_heat)

    def inset_region_rgb(self) -> Optional[tuple]:
        """Per landmark the colour of its region (the inset in „Regionen“), None otherwise."""
        if self.mode != MODE_REGIONS or self.region_table is None or self.region_display == fmr.DISPLAY_OFF:
            return None
        if self._inset_rgb is None:
            _C, T = canon.load()
            labels = rgn.vertex_labels(T, self.region_table, canon.LANDMARKS)
            self._inset_rgb = tuple(tuple(int(255 * c) for c in fm.REGION_RGB[rgn.NAMES[k]]) for k in labels)
        return self._inset_rgb

    _inset_rgb = None

    # the intent: gains, locks, link, corrections (one History step each, AD-052 §7)

    def _push_regions(self, regions: fm.RegionIntent, description: str, before=None) -> bool:
        refusal = self.regions_refusal()
        if refusal is not None:
            self.services.status(refusal)
            return False
        mapping = self.mapping if before is None else before
        after = self.document.mapping.with_regions(regions)
        return self._push(after, description, before=mapping)

    def set_region_gain(self, name: str, gain: float, live: bool = False) -> bool:
        """A strength slider: `live` while dragging (shown at once, no step), the release commits one step
        (`commit_region_gain`); without `live` one step at once."""
        if self.regions_refusal() is not None or name not in rgn.NAMES:
            return False
        doc = self.document
        regions = doc.mapping.regions.with_gain(name, gain)
        if live:
            if self._gain_before is None:
                self._gain_before = doc.mapping
            doc.mapping = doc.mapping.with_regions(regions)
            self._show_preview()
            self._show_regions()
            return True
        before, self._gain_before = self._gain_before, None
        return self._push_regions(regions, f"Face mapping: strength {name}", before=before)

    def commit_region_gain(self) -> bool:
        before, self._gain_before = self._gain_before, None
        if before is None or self.document is None:
            return False
        after = self.document.mapping
        changed = [n for n in rgn.NAMES if after.regions.gain(n) != before.regions.gain(n)]
        return self._push(after, f"Face mapping: strength {changed[0] if changed else ''}".rstrip(), before=before)

    def set_region_lock(self, name: str, on: bool) -> bool:
        regions = self.regions
        if regions is None or name not in rgn.NAMES or regions.locked(name) == bool(on):
            return False
        pushed = self._push_regions(regions.with_lock(name, on), f"Face mapping: {'lock' if on else 'unlock'} {name}")
        if pushed:
            self.services.status(f"Gesicht zuordnen: {fm.region_label(name)} "
                                 f"{'gesperrt – bewegt sich nicht' if on else 'frei'}")
        return pushed

    def set_link_sides(self, on: bool) -> bool:
        regions = self.regions
        if regions is None or regions.link_sides == bool(on):
            return False
        return self._push_regions(regions.with_link(on), f"Face mapping: link sides {'on' if on else 'off'}")

    def reset_overrides(self, name: Optional[str] = None) -> bool:
        """„Korrekturen zurücksetzen“: the corrections to `name` (linked: its partner's too), or all (None)."""
        regions = self.regions
        if regions is None or not regions.overrides:
            return False
        out = regions
        if name is None:
            out = regions.without_overrides()
        else:
            for n in {name, fm.region_partner(name) if regions.link_sides else name}:
                out = out.without_overrides(n)
        if out == regions:
            return False
        return self._push_regions(out, f"Face mapping: reset corrections {name or 'all'}")

    # the brush (E-10)

    def brush_radius(self) -> float:
        return RADIUS_STEPS_PERCENT[self.brush_radius_step] / 100.0 * self._bounding_radius

    def brush_step(self, step: int) -> bool:
        k = min(max(self.brush_radius_step + int(step), 0), len(RADIUS_STEPS_PERCENT) - 1)
        changed = k != self.brush_radius_step
        self.brush_radius_step = k
        self.services.status(f"Gesicht zuordnen: Pinsel {RADIUS_STEPS_PERCENT[k]:g} %")
        cursor = self.services.cursor
        if cursor is not None and self._stroke is None:
            self.hover(*cursor)
        return changed

    def _shown_rows(self) -> np.ndarray:
        """The shown surface's positions in the target's rows (the preview deforms it; painting works in every
        preview, AD-052 §6 item 2)."""
        from core.ids import VertexId

        t = self.target
        shown = self.services.query_mesh
        ids = [VertexId(v) for v in t.vids]
        if hasattr(shown, "table_slots"):
            try:
                return np.asarray(shown.position_array()[shown.table_slots(ids)], dtype=np.float64)
            except KeyError:
                pass
        return np.asarray(t.V, dtype=np.float64)

    def _rays(self, P: np.ndarray) -> CageRays:
        t = self.target
        return CageRays(P, t.T, np.asarray(t.fids, dtype=np.int64)[t.tri_face])

    def _ray(self, x: float, y: float):
        width, height = self.services.viewport_size
        return self.services.edit_camera.screen_to_ray(x, y, width, height)

    def _region_hit(self, x: float, y: float, P=None):
        P = self._shown_rows() if P is None else P
        return self._rays(P).hit(*self._ray(x, y)), P

    def pick_region(self, x: float, y: float) -> bool:
        """Ctrl+LMB: the region under the cursor becomes the active one."""
        hit, _P = self._region_hit(x, y)
        codes = self.face_codes()
        if hit is None or codes is None:
            self.services.status("Gesicht zuordnen: nichts vom Kopf unter dem Cursor")
            return False
        i = self.target.fids.index(int(hit.face))
        code = int(codes[i])
        self.active_region = rgn.NAMES[code] if code >= 0 else fm.REGION_NONE
        self.services.status(f"Gesicht zuordnen: aktive Region {fm.region_label(self.active_region)}")
        return True

    def stroke_begin(self, x: float, y: float) -> bool:
        refusal = self.regions_refusal()
        if refusal is not None:
            self.services.status(refusal)
            return False
        P = self._shown_rows()
        rays = self._rays(P)
        origin, direction = self._ray(x, y)
        hit = rays.hit(origin, direction)
        if hit is None:
            self.services.status("Gesicht zuordnen: nichts vom Kopf unter dem Cursor")
            return False
        radius = self.brush_radius()
        footprint = fmr.RegionFootprint(self.target, P)
        definition = self.head.mesh.symmetry_definition
        stroke = {"before": self.document.mapping, "assigned": {}, "footprint": footprint, "rays": rays,
                  "radius": radius, "mirror": definition, "region": self.active_region,
                  "index": {f: i for i, f in enumerate(self.target.fids)}, "screen": (x, y)}
        self._stroke = stroke
        stroke["queue"] = dynamics_api.StrokeQueue(lambda o, d: rays.hit(o, d), REGION_SPACING * 2.0 * radius,
                                                   4.0 * radius, directed=False, evaluate=self._dab, radius=radius)
        stroke["queue"].add_ray(origin, direction)
        stroke["queue"].run(None)
        self._show_cursor(hit)
        return True

    def _dab(self, placement) -> None:
        stroke = self._stroke
        if stroke is None:
            return
        fp = stroke["footprint"]
        faces = fp.faces(placement.point, stroke["radius"])
        region = stroke["region"]
        assigned = stroke["assigned"]
        for i in faces:
            assigned[self.target.fids[i]] = region
        if stroke["mirror"] is not None:
            mirrored = mirror_point(stroke["mirror"], placement.point)
            other = fm.region_partner(region) if region != fm.REGION_NONE else region
            for i in fp.faces(mirrored, stroke["radius"]):
                assigned.setdefault(self.target.fids[i], other)

    def stroke_step(self, x: float, y: float) -> None:
        stroke = self._stroke
        if stroke is None:
            return
        sx, sy = stroke["screen"]
        distance = math.hypot(x - sx, y - sy)
        if distance <= 0.0:
            return
        origin, direction = self._ray(x, y)
        stroke["queue"].add_ray(origin, direction, samples=max(1, math.ceil(distance / 4.0)))
        stroke["queue"].run(None)
        stroke["screen"] = (x, y)
        self._apply_stroke_live()
        hit = stroke["rays"].hit(origin, direction)
        if hit is not None:
            self._show_cursor(hit)

    def _stroke_value(self) -> fm.FaceMapping:
        stroke = self._stroke
        before = stroke["before"]
        centroids = self._rest_centroids()
        index = stroke["index"]
        current = before.regions.override_of()
        assigned = {f: (r, centroids[index[f]]) for f, r in stroke["assigned"].items() if current.get(f) != r}
        return before.with_regions(before.regions.with_overrides(assigned)) if assigned else before

    def _apply_stroke_live(self) -> None:
        self.document.mapping = self._stroke_value()
        self._show_regions()

    def _rest_centroids(self) -> np.ndarray:
        if getattr(self, "_centroids_for", None) is not self.target:
            t = self.target
            faces, rows = rgn.face_vertex_pairs(t.T, t.tri_face)
            acc = np.zeros((len(t.faces), 3))
            np.add.at(acc, faces, t.V[rows])
            self._centroids = acc / np.bincount(faces, minlength=len(t.faces))[:, None]
            self._centroids_for = t
        return self._centroids

    def stroke_end(self) -> bool:
        stroke = self._stroke
        if stroke is None:
            return False
        stroke["queue"].end_input()
        stroke["queue"].run(None)
        after = self._stroke_value()
        self._stroke = None
        before = stroke["before"]
        if after == before:
            self.document.mapping = before
            self._show_regions()
            self.services.status("Gesicht zuordnen: Strich ändert nichts")
            return False
        pushed = self._push(after, f"Face mapping: region stroke {stroke['region']}", before=before)
        n = len(after.regions.overrides) - len(before.regions.overrides)
        self.services.status(f"Gesicht zuordnen: {fm.region_label(stroke['region'])} gemalt "
                             f"({max(n, 0)} neue Korrekturen; Strg+Z nimmt den Strich zurück)")
        return pushed

    def stroke_cancel(self) -> bool:
        stroke, self._stroke = self._stroke, None
        if stroke is None:
            return False
        self.document.mapping = stroke["before"]
        self._show_regions()
        self.services.status("Gesicht zuordnen: Strich abgebrochen")
        return True

    def _show_cursor(self, hit) -> None:
        viewport = self.services.viewport
        if viewport is None:
            return
        if hit is None:
            viewport.set_tool_overlay()
            return
        radius = self.brush_radius()
        segments = {TOOL_PREVIEW_LAYER: circle_segments(tuple(hit.point), tuple(hit.normal), radius)}
        definition = self.head.mesh.symmetry_definition if self.head is not None else None
        if definition is not None:
            from ..paint.surface import mirror

            point, normal = mirror(definition, hit.point, hit.normal)
            segments[TOOL_MIRROR_DIM_LAYER] = circle_segments(tuple(point), tuple(normal), radius)
        viewport.set_tool_overlay(segments=segments)

    def _clear_cursor(self) -> None:
        viewport = self.services.viewport
        if viewport is not None:
            viewport.set_tool_overlay()

    def _region_hover(self, x: float, y: float) -> None:
        hit, _P = self._region_hit(x, y)
        codes = self.face_codes()
        if hit is None or codes is None:
            self.region_hover = None
            self._show_cursor(None)
            return
        i = self.target.fids.index(int(hit.face))
        code = int(codes[i])
        name = rgn.NAMES[code] if code >= 0 else fm.REGION_NONE
        rows = list(self.target.faces[i])
        value = float(np.mean(self.effect_at_rows()[rows]))
        self.region_hover = (name, value)
        self._show_cursor(hit)

    # topology (AD-052 §4)

    def _reattach_regions(self) -> None:
        """At open: corrections whose face went (an external round trip, an Undo past a cut) move to the nearest live
        face by rest centroid (a load-time normalisation like `_resnap`: no History step)."""
        doc = self.document
        regions = doc.mapping.regions
        if not regions.readable or not regions.overrides:
            self.region_reattached = 0
            return
        live = {f: i for i, f in enumerate(self.target.fids)}
        out, moved = fmr.reattach_overrides(regions, live, self._rest_centroids(), self.target.fids)
        self.region_reattached = moved
        if out != regions:
            doc.mapping = doc.mapping.with_regions(out)
            doc.dirty = True
            if moved:
                self.services.status(f"Gesicht zuordnen: {moved} Regionskorrektur(en) nachgeführt")

    def inherit_topology(self, mesh, change) -> bool:
        """After a topology edit of `mesh` inside its recording (`Application._hidden_inherit`): a new face whose
        parents all carry the same correction takes it (view state of the document like the hidden faces: no step)."""
        doc = self.document
        mapping = None if doc is None else doc.mapping
        if mapping is None or not mapping.regions.readable or not mapping.regions.overrides:
            return False
        head = self.services.scene.objects.get(mapping.object_id)
        if head is None or head.mesh is not mesh:
            return False

        def centroid(face):
            P = np.array([mesh.vertex_position(v) for v in mesh.face_vertices(face)], dtype=np.float64)
            return tuple(float(x) for x in P.mean(0))

        out = fmr.inherit_overrides(mapping.regions, mesh, change, centroid)
        if out is None:
            return False
        doc.mapping = mapping.with_regions(out)
        doc.dirty = True
        return True

    # -- the panel's rows -----------------------------------------------------------------------------------------

    def rows(self) -> list:
        """(entry, look, reason or "", differs) per correspondence, in list order (rules first, then by id)."""
        mapping = self.mapping
        if mapping is None:
            return []
        ordered = sorted(mapping.correspondences,
                         key=lambda c: (0, fm.RULE_ORDER[c.rule]) if c.rule in fm.RULE_ORDER else (1, c.id))
        return [(c, self.look(c) if c.target is not None else "missing",
                 self.violations.get(c.id) or unsupported(c) or "", bool(self.differs.get(c.id))) for c in ordered]

    def hud_text(self) -> str:
        badge = self.badge()
        stage = self.worker.stage if self.worker.busy else None
        parts = ["Gesicht zuordnen", PREVIEW_LABELS[self.preview] + (" · Vorher" if self.compare else "")]
        if self.mode == MODE_REGIONS:
            parts.insert(1, f"Regionen · Pinsel {fm.region_label(self.active_region)}")
            if self.region_hover is not None:
                name, value = self.region_hover
                parts.append(f"{fm.region_label(name)} {100.0 * value:.0f} %")
        if stage:
            parts.append(f"rechnet: {stage}")
        elif badge:
            parts.append(badge)
        return " · ".join(parts)
