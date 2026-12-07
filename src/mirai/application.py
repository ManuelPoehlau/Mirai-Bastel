"""Produktions-Application-Orchestrator (window-frei).

Gate 3 (Application Foundation): Erstellt und verbindet die
Core-Strukturen (Scene/Selection/History), die Viewport-State-Komponenten
(OrbitCamera/DisplayState, ohne Rendering), das Tool-Registry/ToolManager-
System und die Default-Input-Bindings.

Architekturpfad:

    Input (physikalisch)
      ↓ BindingSet.command_for(input)      [mirai.interaction.input]
    Command (semantisch)
      ↓ Application.dispatch_command(...)  [dieses Modul]
    Tool-Aktivierung | direkte Aktion      [mirai.interaction.tool_manager]
      ↓
    Operation (Core)                        [src.core]
      ↓
    Mesh / History

Wichtig:
- Kein Fenster, kein pyglet, kein Rendering — der gesamte Zustand ist
  headless testbar.
- Import des Cores erfolgt als top-level Paket `core` (realer Produktions-
  Pfad `src/core/`), nicht als `mirai.core` — der Core bleibt eigenständig
  und frozen (ADR-001 erlaubt nur die dokumentierte Transform-Promotion).
- Gate 5 implementiert den v0.2-Viewport (`src/viewport`) inkl. der
  Render-/GPU-Ressourcen; hier halten wir nur den window-freien State.
- Gate 7 verbindet Application.camera mit dem V0.2-Viewport: `init_scene()`
  erstellt den Viewport und bindet die OrbitCamera (Duck-Typing). Application
  bleibt window-frei; `src/viewport` bleibt unabhängig von `src/mirai`.
"""

from __future__ import annotations

import dataclasses
import json
import math
import os
import time
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Iterable, Mapping, Optional

from core import (
    EdgeId,
    FaceId,
    HistoryStack,
    Mesh,
    ObjectId,
    ObjectState,
    Scene,
    SceneObject,
    Selection,
    SelectionMode,
    VertexId,
)
from core.operations import CollapseRefused, MeshDeltaCommand
from core.serialization import scene_from_dict, scene_to_dict
from core.scene import LOOK_MAP_FIELDS

from viewport import Viewport  # Gate 7: V0.2 Rendering-Viewport (unabhängig von mirai)
from viewport.resource_store import ResourceStore, TraceStore

from . import attach as attach_api
from . import detach as detach_api
from . import regions as face_regions_api
from .hidden import HiddenSet, mirrored_faces, touches_hidden
from .mask import (
    VertexMask,
    effective_mask,
    mask_symmetric_influence,
    mask_weights,
    unblocked,
)
from .interaction import BindingSet, Input, ToolManager, commands
from .interaction.bindings import KNIFE_MIRROR_VARIANT_KEY, KeymapLoad, build_default_bindings, load_keymap
from .interaction.input import BRUSH_CONTEXT, MORPH_CONTEXT, SUBD_CONTEXT
from .interaction.pointer import Click, DragStep, PointerGestures
from .interaction.routing import tool_for_command
from .interaction.tools import resolve_selection_vertices
from .interaction.tools.selection_helpers import selection_pivot
from .mesh_assembly import (
    AssemblyRefused,
    append_objects,
    check_append,
    derived_symmetry,
    extract_faces,
    incoming_unweighted,
    linked_faces,
    look_differences,
)
from .mesh_geometry import mesh_center_and_radius
from . import object_space
from . import texture_files
from . import view_state
from .orbit_focus import FocusTracker, OrbitFocus, focus_point
from .viewport import lens as lens_math
from .viewport import photo_fit as fit_math
from . import likeness_files
from .likeness_files import CLIP_RANGE, SENSOR_SIDE_MM
from .pivot import WorkingPivot
from . import view_state
from .scene_objects import (
    CompositeCommand,
    ObjectTextureCommand,
    editable_material,
    group_leaves,
    replace_scene,
    reset_scene,
    unique_object_name,
)
from .soft_selection import (
    EMPTY_BANDS,
    RADIUS_STEPS_PERCENT,
    SoftBands,
    SoftSettings,
    SoftSymmetryRefusal,
    compute_influence,
    has_flow_direction,
    symmetric_influence,
)
from .topology.connect_per_face import EDGE_CONNECT_LABEL, TopologyToolError, apply_connect_edges
from .topology.connect_vertices_per_face import (
    VERTEX_CONNECT_LABEL,
    VertexConnectError,
    apply_connect_vertices,
)
from .symmetry_coordination import (
    SymmetryIndex,
    canonical_edges,
    canonical_faces,
    canonical_vertices,
    expand_faces,
    is_exact_plane,
)
from .symmetric_ops import (
    TEXT_NON_EXACT_PLANE,
    TEXT_UNPAIRED,
    SymmetryRefusal,
    on_residue_sides,
    plan_symmetric_bridge,
    plan_symmetric_weld,
    residue_sides,
)
from .symmetry_axis import current_axis
from .symmetry import mirrored_selection
from .symmetry_display import SymmetryDisplay
from .resymmetrize import ResymPlan
from .animation.channels import gaze_channels, jaw_channel, lid_channel, morph_channel
from .controllers.animation import AnimationController
from .controllers.services import AppServices
from .controllers.gestures import (
    CONSTRAINT_ONE_SHOT,
    SMOOTH_COMMANDS,
    DEFORM_COMMANDS,
    TRANSFORM_COMMANDS,
    TWEAK_KEY,
    TWEAK_TRANSFORMS,
    CONSTRAINT_SPACES,
    GestureController,
    GestureSession,
    element_vertices,
    hovered_of_mode,
)
from .controllers.brush_mode import BrushModeController
from .controllers.knife import KnifeController
from .controllers.likeness import NAME_LIMIT as LIKENESS_NAME_LIMIT, LikenessSession
from .controllers import likeness as likeness_ctl
from .controllers.lookdev_room import LookdevRoom
from .controllers.morph import MorphController
from .controllers.paint_room import RESOLUTIONS as PAINT_RESOLUTIONS, PaintRoomController
from .controllers.weight_room import WeightRoomController
from .controllers.objects import OBJECT_MODE_ROUTES, PLACEMENT_COMMANDS, ObjectController, selection_state
from .controllers.pointer_tools import PointerToolsController
from .controllers.skeleton import SHARE_VIEW_MODE, ShareCache, SkeletonController
from .controllers.symmetry import SymmetryController
from .interaction.session import (
    PASS,
    Command,
    Drag,
    Hover,
    InteractionSlot,
    KeyPress,
    KeyRelease,
    Leave,
    Modifiers,
    Motion,
    Press,
    Refusal,
    Release,
    RunContext,
    Wheel,
)
from . import symmetry_declarations
from .layer_declarations import PER_TARGET_COMMANDS, kind_refusal, layer_refusal
from .topology.contextual_c import CContext, resolve_c_context
from .topology.border import BORDER_LABEL, CAP_LABEL, CapRefused, apply_cap, border_select
from .topology.collapse import COLLAPSE_LABEL, apply_collapse
from .topology.delete_dissolve import RemovalRefused, apply_removal, removal_label
from .topology import bridge as bridge_api
from .topology import weld as weld_api
from .topology.knife_preview import KnifeRenderData
from .topology.loop_ring import LoopRingError, edge_loop, edge_ring, edges_between
from .topology import selection_steps
from .subdivision import SUBD_COMMANDS, SubdivisionPreview, install_subd_bindings
from .morph_targets import MORPH_COMMANDS, MorphDisplay, TranslatingHistory, install_morph_bindings, morph_target_ids
from . import morph_drivers
from .morph_drivers import DriverInputs
from .skinning import SkinDisplay, skin_layer
from .surface_chain import SurfaceChain
from .surface_positions import SurfacePositions
from .paint import files as paint_files
from .paint import layers as paint_layers_api
from .paint import uv_transfer as paint_uv_transfer
from .paint import uv_health as uv_health_api
from .paint.display import PaintDisplay
from .paint.store import PaintStore
from .paint.uv_check_display import UVCheckState, uv_check_tints
from .viewport import DisplayMode, DisplayState, OrbitCamera
from .viewport.camera import nearest_standard_view
from .viewport.box_select import (
    elements_in_polygon,
    elements_in_rect,
    normalized_rect,
    point_in_polygon,
    polygon_bounds,
)
from .viewport import gizmo as _gizmo
from . import transform_space
from .viewport.look_controls import (
    LOOK_ROWS,
    MaterialRow,
    LookRow,
    light_row,
)
from .viewport.gpu_picking import gpu_elements_in_rect, gpu_elements_in_region, gpu_pick_component
from .viewport.picking import pick_component, pick_face
from .viewport.picking_cache import PickCache


#: Orbit-Rate (rad/px) und Dolly-Faktoren — aus `src/main.py` (Stage A/B1)
#: hierher verschoben, Werte unverändert (WP-06 B2, E11).
ORBIT_RADIANS_PER_PX = 0.005
DOLLY_IN_FACTOR = 0.9
DOLLY_OUT_FACTOR = 1.1

# AD-042 (likeness camera M1)
CAMERA_VIEW_FRAMING = "Kameraansicht: die Kamera ist die Rahmung"
CAMERA_FIXED_LEFT = "Kamera fixiert – freie Ansicht ab der Kamera (Durchschauen kehrt zurück)"
LIKENESS_PHOTO_FRAMES = 2  # the photo decodes after the frames that show "Foto wird geladen …"
_SENSOR_SHORT = {"equiv35": "KB", "full_frame": "Vollformat", "aps_c": "APS-C", "custom": "eigener Sensor"}


def _mm_text(value: float) -> str:
    """85 -> "85", 25.734 -> "25,7" (German decimal comma)."""
    return f"{value:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def _sensor_short(lens) -> str:
    return _SENSOR_SHORT.get(lens.sensor, lens.sensor)


def _finite(value) -> float:
    if isinstance(value, bool):
        raise ValueError(f"not a number: {value!r}")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"not finite: {value!r}")
    return value

#: Two LMB clicks on the same edge within this many seconds are a double-click (loop select / range).
EDGE_DOUBLE_CLICK_S = 0.4

_SELECT_COMMANDS = (
    commands.SELECT,
    commands.SELECT_ADD,
    commands.SELECT_REMOVE,
    commands.SELECT_TOGGLE,
)


#: 2026-10-15: the loop commands that run once on a key press (Shift+L, Shift+R, I).
_LOOP_COMMANDS = commands.LOOP_COMMANDS

#: WP Toolbox Gaps A1 (2026-10-23): the selection steps (`_selection_step`), once per press.
_SELECTION_STEP_COMMANDS = commands.SELECTION_STEP_COMMANDS

#: 2026-10-28 practical-test switches (session only): `Application._session_switch`.
_SESSION_SWITCH_COMMANDS = (commands.CONSTRAINT_MODE_TOGGLE, commands.GIZMO_SIZE_CYCLE)

#: The gizmo's name for the tool a handle drag runs (`Application.tweak_command`, the last W/E/R).
_GIZMO_TOOLS = {commands.MOVE: "move", commands.ROTATE: "rotate", commands.SCALE: "scale"}


#: WP-06 B5a (E42) and AD-024 §8: the display and Look commands (groups in `commands` since AD-027 M3).
_DISPLAY_COMMANDS = commands.DISPLAY_COMMANDS
_LOOK_COMMANDS = commands.LOOK_COMMANDS

_SET_DISPLAY_MODES: dict[str, DisplayMode] = {
    commands.SET_SHADED: DisplayMode.SHADED,
    commands.SET_FLAT_SHADED: DisplayMode.FLAT_SHADED,
    commands.SET_WIREFRAME: DisplayMode.WIREFRAME,
}


#: WP-SOFT-01 S2a (AD-020, `PROVISIONAL`): the state commands of Soft Selection. They start
#: no interaction and change no mesh, like the constraints: they set the sticky
#: `SoftSettings`, which the next gesture reads at `begin()`.
_MASK_COMMANDS = commands.MASK_COMMANDS
_HIDE_COMMANDS = commands.HIDE_COMMANDS
_REGION_COMMANDS = commands.POLYGROUP_COMMANDS

#: Commands that rewrite topology next to their selection: with hidden geometry around the selection they are
#: refused instead of silently changing faces the artist cannot see (`Application._hidden_refusal`). Loop Insert is not in
#: the list: its ring ends at hidden faces (`edge_ring(..., blocked)`) and `_edge_connect` guards the rest.
_TOPOLOGY_COMMANDS = frozenset(
    {
        commands.CONNECT,
        commands.COLLAPSE,
        commands.CAP,
        commands.EXTRUDE,
        commands.LOOP_SLIDE,
        commands.INSET,
        commands.BEVEL,
        commands.RESYMMETRIZE,
        commands.DELETE,
        commands.DISSOLVE,
        commands.DISSOLVE_NO_CLEANUP,
        commands.DETACH,
    }
)

_SOFT_COMMANDS = (
    commands.SOFT_TOGGLE,
    commands.SOFT_RADIUS_UP,
    commands.SOFT_RADIUS_DOWN,
    commands.SOFT_CURVE_CYCLE,
    commands.SOFT_METRIC_CYCLE,
    commands.SOFT_CURVE_SHAPE_ROUNDER,
    commands.SOFT_CURVE_SHAPE_SHARPER,
    commands.SOFT_BANDS_TOGGLE,
    commands.SOFT_VIEW_MODE_CYCLE,
    commands.SOFT_LOOK_CYCLE,
    commands.SOFT_FLOW_LOOP,
    commands.SOFT_FLOW_RING,
)

#: `Application._gpu_pick`: the window cannot serve this pick, ask the CPU picker.
_CPU = object()


@dataclasses.dataclass(frozen=True)
class _MeshTransaction:
    """Outcome of `Application._mesh_transaction`: whether an entry was pushed, and what the
    mutation returned."""

    changed: bool
    result: Any


#: WP Delete/Dissolve: Command → (dissolve, cleanup) für `remove_selected`.
_REMOVAL_COMMANDS: dict[str, tuple[bool, bool]] = {
    commands.DELETE: (False, False),
    commands.DISSOLVE: (True, True),
    commands.DISSOLVE_NO_CLEANUP: (True, False),
}

#: WP-06 B5b (E43): Component-Modi 1/2/3 (Selection Lab KEEP, `PROMOTED`); AD-021 M1: `4` =
#: Objekt-Modus (V1_SPEC §2).
_MODE_COMMANDS: dict[str, SelectionMode] = {
    commands.SET_VERTEX_MODE: SelectionMode.VERTEX,
    commands.SET_EDGE_MODE: SelectionMode.EDGE,
    commands.SET_FACE_MODE: SelectionMode.FACE,
    commands.SET_OBJECT_MODE: SelectionMode.OBJECT,
}

#: A command handler of the table (AD-027 §3.4): (command, where it comes from, the API's tool context) -> bool.
Handler = Callable[[str, RunContext, Optional[dict]], bool]
_API = RunContext("api")


@dataclasses.dataclass(frozen=True)
class CommandGate:
    """Data-only command gate (WP-SYM-LAB-03 H2, AD-013 H2 addendum, proposal G).

    `refused`: command → status text (block-list). `allowed`: allow-list
    (None = no allow-list); a command outside it is refused with
    `not_allowed_text`. `refused_contexts` (H2 amendment G-2, 2026-10-08):
    resolved `C` context → status text; it can only refuse `C` after a gate
    that let `Connect` through (`CContext.NONE` is no operation and may not be
    listed). Immutable: a host replaces `Application.command_gate` as a whole,
    never edits it. `Application` checks it in `key_press` (after the Knife
    routing), for click commands before `select_at`, and for the `C` context in
    `_connect_command`; it calls no host code."""

    refused: Mapping[str, str] = dataclasses.field(default_factory=dict)
    allowed: frozenset[str] | None = None
    not_allowed_text: str = ""
    refused_contexts: Mapping[CContext, str] = dataclasses.field(default_factory=dict)

    def __post_init__(self) -> None:
        if CContext.NONE in self.refused_contexts:
            raise ValueError("CommandGate.refused_contexts may not list CContext.NONE (no operation)")
        object.__setattr__(self, "refused", MappingProxyType(dict(self.refused)))
        object.__setattr__(self, "refused_contexts", MappingProxyType(dict(self.refused_contexts)))
        if self.allowed is not None:
            object.__setattr__(self, "allowed", frozenset(self.allowed))

    def refusal(self, command: str) -> str | None:
        """Status text if `command` is refused, else None."""
        if command in self.refused:
            return self.refused[command]
        if self.allowed is not None and command not in self.allowed:
            return self.not_allowed_text
        return None

    def context_refusal(self, context: CContext) -> str | None:
        """Status text if the resolved `C` context is refused, else None."""
        return self.refused_contexts.get(context)


#: Eye LookDev phase 5: imported iris images of a scene that has no file yet (gitignored; `save_scene_file` copies them
#: beside the scene). Like `config/eye_presets/`, relative to the repository root.
EYE_IMPORT_DIR = Path(__file__).resolve().parents[2] / "eye_import"
#: AD-038 §18 (LD-2): "Bild speichern" of a scene that has no file yet (gitignored; with a file: `<stem>_lookdev/`
#: beside it).
LOOKDEV_IMAGE_DIR = Path(__file__).resolve().parents[2] / "lookdev_images"


def _look_maps_resolved(look, scene_dir: Path):
    """AD-039 §10: a material's map paths as read from a scene file in `scene_dir` -> absolute in memory."""
    maps = look.maps
    paths = {kind: texture_files.resolve(getattr(maps, kind), scene_dir) for kind in LOOK_MAP_FIELDS
             if getattr(maps, kind) is not None}
    return dataclasses.replace(look, maps=dataclasses.replace(maps, **paths))


class _AnimationTargets:
    """What the animation controller's kinds reach of the app (AD-046 §12.2 / §14.1; `mirai.animation.channels`): the
    rig, the jaw and lid values and their setters (the skeleton controller's), the gaze pad's angles, the morph weights
    of any object, and whether a morph editing view is open (D12). Forwarded, so the controller imports no other
    controller. The evaluator's own sets never count as manual: they bypass `Application`'s manual paths or run while
    `AnimationController.evaluating` is set."""

    __slots__ = ("_app",)

    def __init__(self, app) -> None:
        self._app = app

    @property
    def rig(self):
        return self._app.scene.rig

    def jaw_value(self, bone) -> int:
        return self._app._skeleton.jaw_values.get(bone)

    def set_jaw_value(self, bone, percent, quiet: bool = True) -> bool:
        return self._app._skeleton.set_jaw_value(bone, percent, quiet)

    def lid_value(self, slot) -> int:
        return self._app._skeleton.lid_values.get(slot)

    def set_lid_values(self, values) -> bool:
        return self._app._skeleton.set_lid_values(values)

    def has_eyes(self) -> bool:
        return self._app._objects.gaze_frame() is not None

    def gaze_angles(self):
        """(yaw, pitch) of the gaze now: the stored target in mode „Ziel“ (exact, not the last drawn point), the drawn
        point in „Kamera“ / „Maus“, None in „Ruhe“ or without eyes."""
        from .eye_gaze import pad_angles

        app = self._app
        gaze = app.display.eye_gaze
        if gaze.mode == "rest":
            return None
        frame = app._objects.gaze_frame()
        target = gaze.target if gaze.mode == "target" and gaze.target is not None else app._objects.gaze_drawn
        return None if frame is None or target is None else pad_angles(frame, target)

    def set_gaze_angles(self, yaw: float, pitch: float) -> bool:
        return self._app.set_eye_gaze_angles(yaw, pitch)

    def _object(self, object_id):
        return self._app.scene.objects.get(object_id)

    def morph_target_ids(self, object_id):
        obj = self._object(object_id)
        return None if obj is None else morph_target_ids(obj.mesh)

    def morph_weight(self, object_id, layer_id) -> int:
        return self._app._morph.display.provider.weight(object_id, layer_id)

    def set_morph_weights(self, changes) -> bool:
        display = self._app._morph.display
        for object_id, layer_id, weight in changes:
            display.provider.set_weight(object_id, weight, layer_id)
        display.refresh()
        return True

    def object_name(self, object_id):
        obj = self._object(object_id)
        return None if obj is None else obj.name

    def morph_target_name(self, object_id, layer_id):
        obj = self._object(object_id)
        if obj is None or layer_id not in morph_target_ids(obj.mesh):
            return None
        return obj.mesh.point_layer_info(layer_id).name

    def morph_view_open(self) -> bool:
        return self._app._morph.view is not None

    def morph_follows(self, object_id, layer_id) -> Optional[str]:
        """AD-045 §4: the text of a target that follows a source (its weight is not the timeline's), None = it does not."""
        obj = self._object(object_id)
        if obj is None or not self._app._morph.display.provider.is_driven(object_id, layer_id):
            return None
        return self._app._morph.follows_text(layer_id, obj)


class Application:
    """Window-unabhängiger Produktions-Orchestrator."""

    def __init__(self, keymap_path: Optional[str | Path] = None) -> None:
        # Core-Strukturen
        self.scene: Scene = Scene()
        self.selection: Selection = self.scene.selection
        # AD-025 Phase 3: the app's history translates pushes while a morph target's editing view is
        # open (`morph_targets.TranslatingHistory`; Core `HistoryStack` unchanged).
        self.history: HistoryStack = TranslatingHistory()
        self.scene.history = self.history

        # Viewport-State (kein Rendering in Gate 3)
        self.camera: OrbitCamera = OrbitCamera()
        self.display: DisplayState = DisplayState()
        # AD-024 §6/§8: the Look row the arrow keys edit (index into `look_controls.LOOK_ROWS`).
        self._look_row_index = 0

        # WP-06 B8 (picking speed + occlusion, PROVISIONAL): screen-space pick
        # cache, refreshed lazily per camera/mesh state (`picking_cache.py`).
        # Orbit/zoom/pan invalidate it automatically (keyed on
        # `camera.camera_revision`); every other trigger from the handoff
        # (Move/Rotate/Scale commit, Undo/Redo, Split/Connect, Knife cut,
        # display-mode change) calls `self._pick_cache.invalidate()`
        # explicitly at its existing mutation/notification call site.
        self._pick_cache: PickCache = PickCache()
        # AD-022 B2-out (2026-10-21): hover / click / Paint and Box of vertices, edges and faces pick
        # from the viewport's ID buffers when the window has a GL store; False = always the CPU picker
        # (comparison runs, the probes; `MIRAI_CPU_PICKING=1` in the environment as the escape hatch
        # if a driver draws wrong IDs).
        self.gpu_picking: bool = os.environ.get("MIRAI_CPU_PICKING") != "1"
        # Gate 7: V0.2 Viewport wird in init_scene() mit dem Mesh gebunden.
        # Bliebt None, bis init_scene() aufgerufen wurde (kein Mesh verfügbar).
        self.viewport: Viewport | None = None

        # Tools
        self.tool_manager: ToolManager = ToolManager()
        self._setup_tools()

        # Input
        # Gate 6 (Input Config): Default → optionales keymap.json → BindingSet.
        # Das Overlay wird genau einmal beim Application-Start geladen. Seit dem
        # AD-013-Addendum 2026-10-28 blockiert eine ungültige Datei den Start nicht
        # mehr: sie wird ganz verworfen, die Defaults gelten, `keymap_load` sagt warum
        # (Statuszeile, HUD, Konsole des Hosts). Kein Runtime-Hot-Reload.
        self.bindings: BindingSet = build_default_bindings()
        # 2026-10-23: the SubD preview's provisional keys, context "subd" (checked against the
        # defaults here, before a keymap.json may rebind anything).
        install_subd_bindings(self.bindings)
        # AD-025 Phase 3: the morph-target keys, context "morph" (resolved after global and SubD).
        install_morph_bindings(self.bindings)
        #: What loading `keymap_path` did (None = no path given, defaults only).
        self.keymap_load: KeymapLoad | None = (
            None if keymap_path is None else load_keymap(self.bindings, keymap_path)
        )

        # WP-06 B2 (AD-019): Pointer-Gesten laufen über dieselben Bindings.
        # Größe in logischen Fenster-Pixeln (gleiche Einheit wie die
        # Maus-Koordinaten); der Entry-Point setzt sie über set_viewport_size().
        self.pointer: PointerGestures = PointerGestures(self.bindings)
        self.viewport_width: int = 1
        self.viewport_height: int = 1
        # WP-06 B2b (E20): letzte bekannte Cursor-Position (None = unbekannt
        # bzw. Cursor außerhalb des Fensters) - für das Hover-Re-Pick nach Zoom.
        self._cursor: tuple[float, float] | None = None
        # WP-VIEW-PERF-01 Slice 2 (option 5, coalescing): with `coalesce_hover` a plain mouse
        # move or a zoom notch only marks the hover stale; the frame tick (`update_viewport`)
        # picks once at the latest cursor, and every input that may read the hover first
        # (`key_press`, `pointer_press`, `dispatch_command`) picks it before (`flush_hover`).
        # The window loop (`src/main.py run`) switches it on; off (default) every move picks
        # at once, as before - the headless tests and hosts without a tick rely on that.
        self.coalesce_hover: bool = False
        self._hover_stale: bool = False

        # WP-06 B3 (E26, `PROVISIONAL` bis ein HUD existiert): letzte
        # Statusmeldung für den Nutzer. `status_serial` zählt jede Meldung,
        # damit der Entry-Point auch eine wiederholte, gleichlautende Meldung
        # (z. B. zweimal "Undo") erkennt.
        self.status_message: str = ""
        self.status_serial: int = 0
        if self.keymap_load is not None and self.keymap_load.problem is not None:
            self._set_status(self.keymap_load.problem)

        # WP-SYM-LAB-03 H2 (AD-013 H2 addendum): optional `CommandGate` of one
        # host (the Symmetry Lab, H2-R6). None = nothing is refused;
        # `src/main.py` never sets it.
        self.command_gate: CommandGate | None = None
        # H2 (same addendum): pauses the selection hover while a host's modal
        # interaction is open. Backing field, because `viewport` is None until
        # `init_scene()`; see `hover_suspended`. (Its only writer, the Lab's
        # Re-Symmetrize preview, became an `Application` session in AD-SYM-04 A3, AD-027 M1.)
        self._hover_suspended: bool = False
        # AD-027 §3.2: the slot for the running session (the Re-Symmetrize preview since M1) and the held
        # keys; `_services` is what the controllers get instead of this object (§3.4).
        self.interaction: InteractionSlot = InteractionSlot()
        self._services = AppServices(self)
        # `can_run` stage 7 (AD-027 §3.5): (command, ctx) -> Refusal | None per mode; the skeleton's three below.
        self._mode_policies: tuple[Callable[[str, RunContext], Refusal | None], ...] = ()

        # The hold-key gestures (W/E/R, T, G, S, I, Ctrl+B; the gizmo / Tweak drag) as sessions in the slot, their
        # constraint settings and Soft live steps (`controllers.gestures` since AD-027 M6).
        self._gestures = GestureController(self._services, self.tool_manager)
        # The objects: add / delete, mirror pairs, Reference, Apply / Clear, material, their views, cameras and pick
        # caches, the edit-object switch, the object click and the object gesture (`controllers.objects`, AD-027 M7).
        self._objects = ObjectController(self._services, self._gestures)
        # WP-SOFT-01 S2a (AD-020, `PROVISIONAL`, off by default): sticky Soft Selection
        # settings with the semantics of the sticky axis constraint above - they survive commit,
        # cancel, re-arm and Undo and are read once per gesture at `begin()`. A gesture
        # that is armed but has not begun takes a new value; a running one keeps its own -
        # except the radius and the Loop / Ring balance, which a running Soft gesture takes live
        # (AD-020 "Live radius", "Loop / Ring flow").
        # The radius is held in world units (computed on switch-on, on a step change and
        # on scene load) so that the tool and the later preview read one value.
        self._soft: SoftSettings = SoftSettings()
        # AD-037: the pixels of every painted object (`SceneObject.paint` is the document value); cleared on a reset.
        self.paint = PaintStore(loader=paint_files.read_layer)
        # AD-037 §8 Phase 2: what each painted object shows (its composite as a live texture, updated per frame).
        self.paint_display = PaintDisplay(self.paint)
        # AD-037 Phase 1a: the UV check while it shows (`UVCheckState`: mesh, its watch, `UVHealth`); None = off. View
        # state only.
        self._uv_check: UVCheckState | None = None
        # Mask Geometry (`mirai.mask`): protection state, not mesh data - no History, cleared on scene load.
        self._masks: dict[ObjectId, VertexMask] = {}
        self._mask_overlay = None
        # Hide / Isolate (`mirai.hidden`): the same kind of state, per edit object.
        self._hiddens: dict[ObjectId, HiddenSet] = {}
        # Polygroups (AD-REGIONS-01): the groups themselves live in the Mesh; this is the name of the active one.
        self._active_regions: dict[ObjectId, str] = {}
        #: Mask by Polygroup (Ctrl+Alt+Shift+M, ZBrush-like): gestures only move the groups of what they act on.
        self.group_mask = False
        self._tints_seen: tuple | None = None  # (mesh, face_regions, viewport) the viewport last got colours for
        # WP-SOFT-01 S2b (AD-020 §5, `PROVISIONAL`): the influence bands shown in the window.
        # `_soft_overlay` is the host-supplied sink (None = headless: no overlay work at all),
        # `_soft_bands` what it currently shows. While a gesture shows its own weights it owns them
        # (`GestureSession.soft_op_running` / `soft_shown`).
        self._soft_overlay = None
        self._soft_bands: SoftBands = EMPTY_BANDS
        # 2026-10-22: the second display mode (face shading) - its sink and the weights it shows
        # ({} = nothing). View state only: never in the scene file or the history. Exactly one of
        # `_soft_bands` / `_soft_shading` is non-empty at a time.
        self._soft_shading_overlay = None
        self._soft_shading: dict[VertexId, float] = {}
        # GUI Phase A3 (W1a, Manu 2026-11-03, `PROVISIONAL`): the weight view - a display owner inside the same
        # routing: while on (and no Soft / weight gesture owns the display) the face-shading sink shows the current
        # bone's share on the edit mesh and the Soft preview shows nothing. Session state: not saved, no History,
        # kept across scene loads. None = off; on = its `ShareCache` (per (mesh, layer, bone) behind a `Mesh.watch()`,
        # re-read only after that mesh's layers or topology changed), so the Soft triggers that land here cost nothing.
        self._weight_view: ShareCache | None = None
        # Shift+S, the symmetry display and its report cache, Re-Symmetrize (AD-027 M1, `controllers.symmetry`).
        self._symmetry = SymmetryController(self._services)

        # WP-06 B6 Follow-up (Artist-Entscheidung Manu 2026-09-28): Undo/Redo
        # stellt jetzt auch die Selection wieder her, nicht nur das Mesh.
        # `HistoryStack` (core, frozen) kennt kein Selection-Konzept und
        # bietet keinen Hook vor/nach push() - deshalb führt Application
        # einen eigenen Stack von (before, after)-Selection-Snapshots parallel
        # zu jedem `history.push()`, den sie selbst auslöst (Split/Edge
        # Connect/Vertex Connect in `_connect_command`, Transform-Commit in
        # `key_release`, Knife-Commit, seit WP-SYM-LAB-03 H3 auch
        # `apply_mesh_change` für Änderungen eines Hosts). `before` =
        # Snapshot unmittelbar vor der Mutation, `after` = Snapshot danach
        # (die von `_connect_command` gesetzte Residue-Auswahl bzw. bei
        # Transformen dieselbe Auswahl, da Move/Rotate/Scale die Selection
        # nicht ändern). Struktur und Semantik spiegeln `HistoryStack`
        # bewusst 1:1 (ein `_record_selection_history()` pro Push, Redo-Stack
        # wird dabei geleert). Ist der Mirror-Stack leer, obwohl History
        # Undo/Redo erlaubt (z. B. künftiger Push-Pfad, der hier noch nicht
        # verdrahtet ist), fällt `_apply_undo_redo()` auf reines Pruning
        # zurück statt zu crashen.
        # AD-021 M1 (§4.6, E-5): an entry is (before, after, mesh_step); `mesh_step` False marks
        # an object step (add object, state change), whose Undo/Redo refreshes the object
        # entries only, not the edit object's render mesh.
        # AD-021 M2-3: a fourth element names the *other* objects whose mesh the step changed
        # (Apply transform on a non-edit object), so their render entries rebuild on Undo/Redo.
        self._selection_undo_stack: list[tuple[tuple, tuple, bool, frozenset]] = []
        self._selection_redo_stack: list[tuple[tuple, tuple, bool, frozenset]] = []
        # Whether the last Undo/Redo touched the edit object's mesh (`_apply_undo_redo`).
        self._last_undo_redo_mesh_step: bool = True

        # SubD preview of the edit mesh (2026-10-23, `mirai.subdivision`): view state only - no
        # document state, no History. Survives scene loads like `DisplayState`; re-attached to every
        # new viewport in `init_scene`.
        self.subdivision: SubdivisionPreview = SubdivisionPreview(set_status=self._set_status)
        # AD-025 Phase 3/4 (`controllers.morph` since AD-027 M4): the morph targets, their weights and mix display
        # (`morph`, view state), the editing view and the weight drag.
        self._morph = MorphController(self._services)
        self.morph: MorphDisplay = self._morph.display
        # AD-028 §5.2: the skin stage (view state; the pose is set through `skin.provider.set_pose`) between
        # the mix and SubD - wanted only while the rig is posed and the edit mesh (or the morph base beside
        # its editing view) has a weights layer.
        self.skin = SkinDisplay(lambda: self.scene, self._morph_entries_for_skin, self._skin_beside)
        # AD-025 Phase 4 (H5b): the viewport's replacement surface as a chain - the morph mix, the skin
        # (AD-028), then the SubD preview of the cage before it (`mirai.surface_chain`); one alone sits in
        # the slot itself.
        self.surface_chain = SurfaceChain((self.morph.provider, self.skin.provider, self.subdivision.provider))
        self.morph.chain = self.surface_chain
        self.skin.chain = self.surface_chain
        self.subdivision.chain = self.surface_chain
        # AD-028 §6-§8 (`controllers.skeleton`): bones, the pose (view state, written to `skin.provider`), the pose
        # mode, the weight gestures; its three policies are `can_run` stage 7 (pose mode, posed + bound, placement).
        self._skeleton = SkeletonController(self._services, self._gestures)
        self._mode_policies = self._skeleton.policies
        # AD-036 §5.2: in a pose the gaze drives the eye bones - the skin stage and the linked objects show the user's
        # pose with those channels replaced; a shown-pose change redraws the linked objects (§4.6).
        self._skeleton.pose_filter = self._objects.shown_pose
        self._skeleton.on_pose_shown = self._on_pose_shown
        # AD-045 §3.3: an open morph view in the pose names it in its texts
        self._morph.pose_label = self._skeleton.pose_label
        # AD-045 §4 (slice 3): driven morph weights follow the lid and jaw slider values
        self._morph.driver_inputs = lambda: DriverInputs(
            self.scene.rig, self._skeleton.lid_values, self._skeleton.jaw_values)
        # AD-045 §3.5: a bound twin beside a morph view in the pose shows its original's posed surface
        self.skin.provider.twin_keys = self._objects.posed_twin_keys
        self._objects.refresh_pose = self._skeleton.show_pose
        # AD-043 §4.4: the lid sliders compose onto the lid bones after the gaze (`ObjectController.shown_pose`)
        self._objects.lid_channels = self._skeleton.lid_channels
        # AD-044 §4.4: the jaw channels compose onto the jaw bones after the lids
        self._objects.jaw_channels = self._skeleton.jaw_channels
        # AD-046 §12.2: keys on control values - the current frame, playback and key edits (Undo); the C1 surface hold
        # keeps the skin stage's posed set while the timeline drives a posing track
        self._animation = AnimationController(self._services, _AnimationTargets(self))
        self._animation.hold_surfaces = self.skin.provider.set_hold
        self._animation.hold_morph = self._morph.display.provider.set_hold
        self._animation.driven_objects = self._morph.display.provider.driven_objects
        # AD-046 §14.1 D2: a manual morph weight change of an animated target pauses playback
        self._morph.manual_weight = lambda oid, lids: [self._animation.manual_edit(morph_channel(oid, lid))
                                                       for lid in lids]

        # The Knife session (AD-017, `controllers.knife` since AD-027 M3): its settings live in the controller.
        self._knife = KnifeController(self._services)
        # The Paint Room (AD-037 §8 Phase 2): its session, the shown paint surface, the brush and the strokes.
        self._paint_room = PaintRoomController(self._services)
        # The Weight Room (AD-041 §4): its session, the weight brush, the strokes and the heatmap model.
        self._weight_room = WeightRoomController(self._services, self._skeleton)
        # The Brush Mode (Manu 2026-11-29, M1): its session in the slot, the per-brush settings and the button-free stroke.
        self._brush = BrushModeController(self._services, self._gestures)
        # The LookDev room (AD-038 §2): view configuration + session studio and materials; no interaction session.
        self._lookdev = LookdevRoom(self._services)
        self._likeness = LikenessSession()  # AD-042: session likeness cameras and the camera view (view state only)
        # WP-KNIFE-01 UX2b: any Shift key held, as the window reports it
        # (`set_shift_held`). Only the Knife's hover reads it (the midpoint before
        # the click); a click keeps deciding by its press modifiers (A2, AD-019).
        self._shift_held: bool = False
        # Transform modifiers (2026-10-22, Blender): Shift = precision, Ctrl = snap while a transform runs.
        self._ctrl_held: bool = False
        # Alt held during a transform (2026-10-22, `PROVISIONAL`, Manu "Alt halten um zu orbiten"): the motion
        # navigates (Orbit, Alt+Shift Pan) instead of driving the gesture; letting Alt go resumes it.
        self._alt_held: bool = False

        # 2026-10-15 (Playground tools promoted, Manu): the press point of the current LMB
        # gesture (Box/Paint/Tweak decide by it) and the transform a Tweak uses (the last W/E/R
        # pressed; Move until then, below).
        self._press_point: tuple[float, float] | None = None
        # The hold keys of the pointer (Working Pivot, Lasso, light drag), the Working Pivot itself and the press
        # sessions of an LMB press (Box / Paint / Lasso, a gizmo handle press, a refused drag gesture)
        # (`controllers.pointer_tools` since AD-027 M4 / M5).
        self._pointer_tools = PointerToolsController(self._services)
        # WP Ortho / Views (V-1/V-2, 2026-10-28): the virtual orbit angles of the running Alt+LMB orbit (None = no
        # orbit gesture), the standard view the camera is snapped to (None = free) and whether its ortho came from
        # the snap (V-2 "Auto Perspective": a free orbit leaves it) rather than the toggle key.
        self._orbit_virtual: tuple[float, float] | None = None
        self._view_name: str | None = None
        self._ortho_auto: bool = False
        # Dynamic Orbit Focus (docs/WP_DYNAMIC_ORBIT_FOCUS.md, `PROVISIONAL`): the last worked area (set only by
        # committed geometric work, `_update_orbit_focus`), the watch it is read from and the world point the
        # running orbit gesture turns about (resolved on its first step, `_orbit_anchor_point`). Separate from
        # the Working Pivot: neither reads nor moves the other.
        self.dynamic_orbit_focus: bool = True
        self._orbit_focus: OrbitFocus | None = None
        self._focus_tracker = FocusTracker()
        self._orbit_anchor: tuple | None = None  # (point or None,) once resolved for the running gesture
        self._loaded_view = None  # the `view` of the scene file `init_scene` just read (see `load_scene`)
        # The scene file this document was read from or last saved to (absolute; None = not saved yet). Its directory
        # resolves scene-relative texture paths and holds `<stem>_textures/` (`mirai.texture_files`, phase 5).
        self.scene_path: Path | None = None
        # Transform gizmo (2026-10-21, AD-016 D3; promoted from the Playground, Manu). Off unless the host
        # draws it (`src/main.py` sets `gizmo_enabled`): Labs on `Application` get no invisible handles.
        # The handle press itself is a press session (`pointer_tools.GizmoPress`); `_gizmo_cache` = (key, pivot).
        self.gizmo_enabled: bool = False
        self._gizmo_cache: tuple | None = None
        self._gizmo_frame_cache: tuple | None = None  # (pivot cache key, NormalFrame | None), Normal space
        # The session size of the gizmo (2026-10-28, Manu A4, `GIZMO_SIZE_CYCLE`, not saved).
        self.gizmo_size_name: str = _gizmo.GIZMO_SIZE_DEFAULT
        self.tweak_command: str = commands.MOVE
        # AD-027 §3.4: the command table - one handler per command, built once (`_command_table`).
        self._handlers: Mapping[str, Handler] = self._command_table()

    def _setup_tools(self) -> None:
        """Registriert die Default-Tools (Move/Rotate/Scale/Extrude) im ToolManager."""
        for command, tool_class in (
            (commands.MOVE, tool_for_command(commands.MOVE)),
            (commands.ROTATE, tool_for_command(commands.ROTATE)),
            (commands.SCALE, tool_for_command(commands.SCALE)),
            (commands.EXTRUDE, tool_for_command(commands.EXTRUDE)),
        ):
            if tool_class:
                self.tool_manager.register(command, tool_class)

    def init_scene(
        self,
        geometry_type: str = "cube",
        store_type: type[ResourceStore] = TraceStore,
        obj_path: str | Path | None = None,
        point_overlay_type: type | None = None,
        line_overlay_type: type | None = None,
        face_overlay_type: type | None = None,
        soft_overlay_type: type | None = None,
        soft_shading_overlay_type: type | None = None,
        symmetry_overlay_type: type | None = None,
        scene_path: str | Path | None = None,
        subd_overlay_type: type | None = None,
        mask_overlay_type: type | None = None,
    ) -> None:
        """Initialisiert die Default-Szene (Würfel, OBJ-Import oder Szenendatei).

        `store_type` (Stage A, AD-018 §5/§6): additiv durchgereicht an
        `Viewport(...)`. Default bleibt `TraceStore` (headless, kein GL-
        Kontext nötig) — bestehende Aufrufstellen/Tests bleiben unverändert.
        Ein Entry-Point mit echtem Fenster übergibt hier `GLRenderStore`
        (`src/viewport/gl_render_store.py`), um durch den echten Draw-Pfad
        zu rendern.

        `geometry_type="obj"` (WP-06 Slice B1): lädt `obj_path` über
        `scene_factory.build_core_scene_from_obj` (lazy `examples/`-Import
        dort, siehe dessen Moduldocstring) und übernimmt nur dessen `.mesh`
        — `self.scene` selbst bleibt dieselbe Instanz (Scene-Identität,
        siehe Klassen-/Moduldocstring), damit `Selection`/`HistoryStack`
        an derselben Scene hängen bleiben wie vor `init_scene()`.
        `obj_path` ist bei `geometry_type="obj"` erforderlich.

        AD-021 M1 (§5.2, review R-4): das Laden ist ein Scene-Reset - alle Objekte werden durch
        genau ein neues, bearbeitbares Objekt ersetzt (Name: `cube` bzw. der Dateistamm), das
        Edit-Objekt wird (`scene_objects.reset_scene`); der `scene.mesh`-Setter bedeutet nur
        noch "Mesh dieses Objekts tauschen".

        `geometry_type="file"` (Szenen speichern/laden, Manu 2026-10-15): lädt die Szenendatei
        `scene_path` (`core.serialization`, alle Objekte samt Edit-Objekt) über
        `scene_objects.replace_scene`. Gelesen und geparst wird vor jeder Änderung, ein
        Fehler lässt die Szene also unverändert.

        `point_overlay_type` (WP-06 B2b, E17): gleiches Durchreich-Muster wie
        `store_type`. Default `None` = kein GL-Punkt-Overlay (headless); der
        Entry-Point übergibt `GLPointOverlay`.

        `line_overlay_type` (WP-06 B5a, E38): dasselbe Muster für das
        Edge-Linien-Overlay; der Entry-Point übergibt `GLLineOverlay`. Der
        aktuelle `DisplayState` wird sofort an den neuen Viewport gegeben.

        `face_overlay_type` (WP-06 B5b, E45): dasselbe Muster für selektierte
        bzw. gehoverte Faces; der Entry-Point übergibt `GLTriangleOverlay`.

        `soft_overlay_type` (WP-SOFT-01 S2b, AD-020 §5): dasselbe Muster für die Influence-
        Bänder der Soft Selection; der Entry-Point übergibt `GLSoftBandOverlay`. Es hängt als
        Zusatz-Overlay (`Viewport.add_overlay`, H1) am Viewport, den es nicht kennt. Default
        `None` = keine Band-Arbeit (headless).

        `soft_shading_overlay_type` (2026-10-22): die GL-Senke für den zweiten Anzeige-Modus der
        Soft Selection (Face-Shading, `GLSoftShadingOverlay`); sie hängt wie die Bänder als
        Zusatz-Overlay am Viewport. Es ist immer nur einer der beiden Modi sichtbar. Default `None`.

        `symmetry_overlay_type` (AD-SYM-04 A2, Q-2 = S-2): die GL-Senke für Ebenen-Umriss und
        Problem-Marker; der Entry-Point übergibt `GLSymmetryOverlay`. `Application` hängt sie
        in ihr eigenes `SymmetryDisplay` (`mirai.symmetry_display`), das als Zusatz-Overlay nach
        den Bändern am Viewport hängt und während eines Transforms aufschiebt. Default `None` =
        keine Symmetrie-Anzeige (headless).

        `subd_overlay_type` (2026-10-23): die GL-Senke der SubD-Linien (Käfig / Isolinien,
        `mirai.subdivision.gl_lines.GLSubdLineOverlay`). Die SubD-Vorschau (`self.subdivision`) hängt
        sich an jeden neuen Viewport; ohne Senke rechnet sie headless dieselben Segmente."""
        self._morph.drop_view()  # the reset replaces every object, the view included
        if self._paint_room.session is not None:  # AD-037: the room ends with its object
            self.close_paint_room()
        if self._weight_room.session is not None:  # AD-041: the room ends with its object
            self.close_weight_room()
        self.close_brush_mode(status=None)  # the mode ends with its object
        if self._lookdev.open:  # AD-038 §2.1: the room closes before the scene is replaced
            self.close_lookdev()
        if self._likeness.view is not None:  # AD-042 §5.5: the new scene frames itself
            self.leave_camera_view(status=None)
        self._likeness.reset()  # Q-LC-3: the cameras belong to the scene; a file brings its own (`view.likeness`)
        self._lookdev.clear()  # its session materials belong to the objects that go
        self.paint.clear()  # AD-037: every object is new
        self.paint_display.clear()
        if geometry_type in ("cube", "obj", "empty"):
            reset_scene(self.scene, *self._build_mesh(geometry_type, obj_path))
            self.scene_path = None
        elif geometry_type == "file":
            if scene_path is None:
                raise ValueError('geometry_type="file" requires scene_path')
            scene_path = Path(os.path.abspath(scene_path))
            data = json.loads(scene_path.read_text(encoding="utf-8"))
            loaded = scene_from_dict(data)
            for obj in loaded.objects.values():  # phase 5: a scene-relative texture path is absolute in memory
                if obj.texture is not None:
                    obj.texture = texture_files.resolve(obj.texture, scene_path.parent)
                if obj.eye is not None and obj.eye.sclera_texture is not None:  # AD-035: the sclera's map likewise
                    obj.eye = dataclasses.replace(
                        obj.eye, sclera_texture=texture_files.resolve(obj.eye.sclera_texture, scene_path.parent))
                if obj.paint is not None:  # AD-037: the paint layers' images likewise
                    obj.paint = paint_files.resolve_stack(obj.paint, scene_path.parent)
                if obj.look is not None and obj.look.maps is not None:  # AD-039 §10: the LookDev maps likewise
                    obj.look = _look_maps_resolved(obj.look, scene_path.parent)
            replace_scene(self.scene, loaded)
            self.scene_path = scene_path
            # View state (`mirai.view_state`) rides in the file beside the core envelope; `load_scene` applies it.
            self._loaded_view = data.get(view_state.VIEW_KEY) if isinstance(data, dict) else None
        # AD-029 §5: object IDs of a loaded file may repeat earlier ones; a ZBrush link of this session must not reach
        # an object of another scene through them (the bridge's session key includes this count)
        self.scene_generation = getattr(self, "scene_generation", 0) + 1
        self._soft_refresh_radius()  # a scene load is one of the three radius events

        # Gate 7: Produktionsintegration — verbindet Application.camera mit
        # dem V0.2-Viewport. Die dieselbe OrbitCamera-Instanz wird über
        # Duck-Typing an RenderMesh.bind_camera() übergeben (siehe
        # VIEWPORT_V02_ARCHITECTURE.md §9). Es entsteht KEINE zweite
        # Kamera-Repräsentation.
        self.viewport = Viewport(
            self.scene.mesh,
            selection=self.scene.selection,
            store_type=store_type,
            point_overlay_type=point_overlay_type,
            line_overlay_type=line_overlay_type,
            face_overlay_type=face_overlay_type,
        )
        self.viewport.bind_camera(self.camera)
        self.viewport.set_cage_source(self._query_cage)  # §15: picks and overlays on the drawn morph mix
        self._soft_overlay = None
        self._soft_bands = EMPTY_BANDS
        self._soft_shading_overlay = None
        self._soft_shading = {}
        self._symmetry.reset_reports()
        if soft_overlay_type is not None:
            self._soft_overlay = soft_overlay_type()
            self.viewport.add_overlay(self._soft_overlay)
        if soft_shading_overlay_type is not None:
            self._soft_shading_overlay = soft_shading_overlay_type()
            if hasattr(self._soft_shading_overlay, "set_cage_source"):
                self._soft_shading_overlay.set_cage_source(self._shown_cage)
            self.viewport.add_overlay(self._soft_shading_overlay)
        self._masks.clear()  # their IDs belong to the old meshes
        self._hiddens.clear()
        self._active_regions.clear()
        self._pick_cache.set_hidden(())
        self._mask_overlay = None
        if mask_overlay_type is not None:
            self._mask_overlay = mask_overlay_type()
            self.viewport.add_overlay(self._mask_overlay)
        self._soft_apply_look()
        if self._soft_overlay is not None or self._soft_shading_overlay is not None:
            self._soft_preview_refresh()  # a scene load is one of the preview triggers (E3)
        self._symmetry.attach_display(symmetry_overlay_type)
        self.surface_chain.attach(self.viewport)
        self.subdivision.attach(
            self.viewport, subd_overlay_type() if subd_overlay_type is not None else None
        )
        self.morph.attach(self.viewport)
        self.skin.attach(self.viewport)  # a load starts at rest (the pose is not saved, AD-028 §6)
        self._skeleton.reset()
        self._animation.reset()  # AD-046: stopped at the scene's start frame, its curves shown (a view section may move it)
        self._weight_view_follow()  # the view stays on across a load; the new scene's current bone is shown
        self._morph.ab.clear()
        self._morph.solo_restore.clear()
        self._morph.attached.clear()
        self._objects.pick_caches = {}
        self._objects.sync_views()
        self._apply_display()
        self._orbit_focus = None  # its object id belongs to the old scene
        self._orbit_anchor = None
        self._focus_tracker.bind(self.scene.mesh)

    @staticmethod
    def _build_mesh(geometry_type: str, obj_path: str | Path | None) -> tuple[Mesh, str, str | None]:
        """Das Mesh einer Szene bzw. eines hinzugefügten Objekts, sein Objektname und seine Textur
        (AD-026: die einer OBJ-Datei, `loaders.obj_loader.find_texture`; sonst None)."""
        from .scene_factory import PRIMITIVES

        if geometry_type in PRIMITIVES:
            return PRIMITIVES[geometry_type](), geometry_type, None
        if geometry_type == "empty":
            return Mesh(), "object", None  # File > New: one empty edit object (a Scene always has one)
        if geometry_type == "obj":
            if obj_path is None:
                raise ValueError('geometry_type="obj" requires obj_path')
            return Application._load_obj(Path(obj_path))
        raise ValueError(f"unknown geometry_type {geometry_type!r}")

    @staticmethod
    def _load_obj(path: Path) -> tuple[Mesh, str, str | None]:
        from loaders.obj_loader import find_texture, load_obj  # lazy - `examples/` on sys.path, see scene_factory

        from .scene_factory import mesh_from_obj_data

        data = load_obj(path)
        texture = find_texture(path, data) if data.has_uvs else None
        return mesh_from_obj_data(data), path.stem, None if texture is None else str(texture.resolve())

    # -- Objects (AD-021; `controllers.objects` since AD-027 M7) ----------------------------------------

    def add_reference(
        self,
        geometry_type: str = "cube",
        obj_path: str | Path | None = None,
        name: str | None = None,
    ) -> SceneObject | None:
        """Fügt ein Objekt als Referenz hinzu, statt die Szene zu ersetzen (AD-021 M1, A-1;
        Q-10: Shift+Klick im `SPACE`-Menü).

        Ein Undo-Schritt (Q-3); die Kamera bleibt stehen (Q-9); Edit-Objekt, Auswahl und das
        Mesh des Edit-Objekts bleiben unberührt. Abgelehnt (Statuszeile, None), solange eine
        Interaktion die Tasten hält. Ein Ladefehler fliegt wie bei `init_scene` (der Aufrufer
        meldet ihn). Gibt das neue Objekt zurück."""
        if self.viewport is None:
            raise RuntimeError("add_reference() before init_scene()")
        if self._objects.refused_during_interaction("Add object") or self._objects.layer_refused("add_reference", ()):
            return None
        mesh, default_name, texture = self._build_mesh(geometry_type, obj_path)
        return self._objects.add_reference(mesh, name or default_name, texture)

    def add_primitive(self, kind: str, name: str | None = None) -> SceneObject | None:
        """Add Mesh (Track A1, 2026-10-23, `PROVISIONAL`; `scene_factory.PRIMITIVES`: plane, cube,
        sphere, cylinder): ein neues, **bearbeitbares** Objekt am Ursprung - keine Referenz.

        Wechselwirkung mit Modus und Edit-Objekt: die Application geht in Modus `4`, das neue
        Objekt ist die einzige Objekt-Auswahl (sichtbar hervorgehoben, W/E/R bewegen es sofort) und
        die Komponenten-Auswahl wird geleert; das **Edit-Objekt bleibt** - `1`/`2`/`3` machen das
        neue Objekt über die Q-5-Geste (ein ausgewähltes Normal-Objekt) zum Edit-Objekt. Ein
        Undo-Schritt (`AddObjectCommand` + ein Spiegel-Eintrag): Undo entfernt das Objekt und stellt
        Modus, Auswahl und Edit-Objekt davor wieder her, Redo setzt dieselbe Instanz (gleiche
        ObjectId) wieder ein. Abgelehnt (Statuszeile, None), solange eine Interaktion die Tasten
        hält; ein unbekannter `kind` fliegt als ValueError. Gibt das neue Objekt zurück."""
        if self.viewport is None:
            raise RuntimeError("add_primitive() before init_scene()")
        from .scene_factory import PRIMITIVES

        if kind not in PRIMITIVES:
            raise ValueError(f"unknown primitive {kind!r}")
        return self._objects.add_mesh_object(
            lambda: PRIMITIVES[kind](), name or unique_object_name(self.scene, kind), f"Add {kind}"
        )

    # -- eyes (AD-033) ------------------------------------------------------------------------------------------

    def add_eye(self, name: str | None = None) -> SceneObject | None:
        """Add an eye (AD-033 §4): a parametric eye object with the default eye values and its generated shell,
        2.4 units across (1 unit = 1 cm), selected in mode `4`; one Undo step. See `ObjectController.add_eye`."""
        if self.viewport is None:
            raise RuntimeError("add_eye() before init_scene()")
        return self._objects.add_eye(name or unique_object_name(self.scene, "Eye"))

    def set_eye(self, **changes) -> bool:
        """Set eye values (`core.EyeSpec` fields) on every selected eye; one Undo step. See `ObjectController.set_eye`."""
        return self._objects.set_eye(**changes)

    def set_eye_display(self, **changes) -> bool:
        """The eye view state (AD-033 §6, Q-E3): any of `preview` (bool), `reflection` ("studio" / "key"),
        `refraction` ("V2" / "V3"), `tier` ("fast" / "full", Eye LookDev phase 2). Not saved, no Undo step. An invalid
        value is refused with the reason; True = it changed."""
        from viewport.eye_pass import EyeDisplay

        display = self.display
        current = dict(preview=display.eye_preview, reflection=display.eye_reflection,
                       refraction=display.eye_refraction, tier=display.eye_tier)
        try:
            wanted = EyeDisplay(**{**current, **changes})
        except (TypeError, ValueError) as exc:
            self._set_status(f"Eye view: {exc}")
            return False
        if dataclasses.asdict(wanted) == current:
            return False
        display.eye_preview, display.eye_reflection = bool(wanted.preview), wanted.reflection
        display.eye_refraction, display.eye_tier = wanted.refraction, wanted.tier
        self._apply_display()
        self._set_status(f"Eye view: preview {'on' if wanted.preview else 'off'}, {wanted.reflection}, "
                         f"{wanted.refraction}, {wanted.tier}")
        return True

    def set_eyes_shown(self, shown: bool) -> bool:
        """Every eye drawn or not (Eye LookDev phase 2, Manu 2026-11-16 I-3: view state - not saved, no Undo step,
        unlike the outliner's per-object Hide). A not-shown eye has no render entry and no pick cache. True = it
        changed."""
        shown = bool(shown)
        if self.display.eyes_shown == shown:
            return False
        self.display.eyes_shown = shown
        self._pick_cache.invalidate()
        self._objects.sync_views()
        self._set_status(f"Eyes: {'shown' if shown else 'not shown (view only)'}")
        return True

    def set_eye_isolate(self, on: bool) -> bool:
        """The Eye Lab's isolation (view state): only the eyes and the edit object (the head) are drawn and pickable.
        True = it changed."""
        on = bool(on)
        if self.display.eye_isolate == on:
            return False
        self.display.eye_isolate = on
        self._pick_cache.invalidate()
        self._objects.sync_views()
        self._set_status(f"Eye Lab: {'only the eyes and the edit object' if on else 'every object'} drawn")
        return True

    def preview_eye(self, **changes) -> bool:
        """Live preview of eye values while a control is held (assessment §D change 2): the selected eyes are drawn
        with `changes` applied, nothing in the document changes, no Undo step. The release commits with `set_eye`
        (one Undo step), which ends the preview; `preview_eye()` without values ends it without a change. An invalid
        combination is refused (status line) and the last valid preview stays. True = the drawing changed."""
        return self._objects.preview_eye(**changes)

    # -- eye look presets (Eye LookDev phase 2) ------------------------------------------------------------

    def eye_presets(self) -> list:
        """The look presets (`mirai.eye_presets.EyePreset`): the built-in ones, then the saved ones by name."""
        from . import eye_presets

        presets, problems = eye_presets.load_presets()
        for problem in problems:
            self._set_status(f"Eye preset: {problem}")
        return presets

    def apply_eye_preset(self, name: str) -> bool:
        """The preset's values on every selected eye, one Undo step (the iris image and its fit stay). True = an eye
        changed."""
        preset = next((p for p in self.eye_presets() if p.name == name), None)
        if preset is None:
            self._set_status(f"Eye preset: no preset {name!r}")
            return False
        from . import eye_presets

        return self._objects.set_eye(f"Eye preset {name}", keep_relief_source=True,
                                     **eye_presets.set_eye_changes(preset))

    def reset_eye_iris(self) -> bool:
        """"Iris zurücksetzen": the selected eyes without iris values (neutral, as before phase 4), one Undo step; each
        keeps its relief's height source (phase 5: it belongs to the iris image's import)."""
        from .eye_object import IRIS_PREFIX

        return self._objects.set_eye("Reset iris", keep_relief_source=True, **{IRIS_PREFIX[:-1]: None})

    def save_eye_preset(self, name: str) -> bool:
        """The first selected eye's look as a preset file (`mirai.eye_presets`); a saved preset of the same name is
        replaced, a built-in name is refused. No Undo step (a file, not the document). True = written."""
        from . import eye_presets

        eyes = self._objects.eye_targets("Save eye preset")
        if eyes is None:
            return False
        try:
            path = eye_presets.save_preset(name, eyes[0].eye)
        except (OSError, ValueError) as exc:
            self._set_status(f"Save eye preset: {exc}")
            return False
        self._set_status(f"Saved eye preset {name.strip()!r}: {path}")
        return True

    # -- the Eye Lab window (Eye LookDev phase 2, Manu 2026-11-16 I-1: a window in the app) ----------------------

    @property
    def eye_lab_open(self) -> bool:
        return self.display.eye_lab is not None

    def open_eye_lab(self) -> bool:
        """Open the Eye Lab: remember the camera, the isolation and the tier, raise the tier to "full" and frame the
        first selected eye frontally. View state only (no Undo, not saved). Refused without a selected eye; True =
        opened (opening it again only frames again). AD-038 §2.1 (LD-14): refused while the LookDev room is open."""
        if self._lookdev.open:
            self._set_status("Eye Lab: erst LookDev schließen")
            return False
        eyes = self._objects.eye_targets("Eye Lab")
        if eyes is None:
            return False
        if self._likeness.view is not None:  # AD-042 §5.5: the Eye Lab owns the camera; its snapshot is the free view
            self.leave_camera_view(status=None)
        if self.display.eye_lab is None:
            cam = self.camera
            self.display.eye_lab = {
                "camera": (cam.target, cam.distance, cam.yaw, cam.pitch, cam.ortho),
                "isolate": self.display.eye_isolate, "tier": self.display.eye_tier,
            }
            self.set_eye_display(tier="full")
            self._objects.sync_views()  # AD-035 S-4: the lab's eyes are drawn without the selection tint
        self.frame_eye(eyes[0], frontal=True)
        self._set_status(f"Eye Lab: {eyes[0].name!r} (closing it restores camera, isolation and quality)")
        return True

    def close_eye_lab(self) -> bool:
        """Close the Eye Lab: the camera, the isolation and the tier as they were when it opened. True = it was open."""
        lab = self.display.eye_lab
        if lab is None:
            return False
        self.display.eye_lab = None
        cam = self.camera
        cam.target, cam.distance, cam.yaw, cam.pitch = lab["camera"][:4]
        cam.set_ortho(lab["camera"][4])
        cam.follow_clip()  # AD-042 §6.2
        cam.camera_revision += 1
        self.restore_camera_state()
        self.set_eye_isolate(lab["isolate"])
        self.set_eye_display(tier=lab["tier"])
        self._objects.sync_views()  # AD-035 S-4: the selection tint is back on a selected eye
        self._set_status("Eye Lab closed")
        return True

    # -- the likeness camera (AD-042 M1: session cameras, the camera view, the backdrop) -------------------------

    @property
    def likeness(self) -> LikenessSession:
        """The session's likeness cameras and view values - read by the panel; changed through the methods below."""
        return self._likeness

    @property
    def camera_view_open(self) -> bool:
        return self._likeness.view is not None

    @property
    def camera_view_text(self) -> str | None:
        """„Kamera ›Kamera 1‹ · 85 mm“ (+ „ · fixiert“) in the camera view, None in the free view (AD-042 §5.7)."""
        cam = self._likeness.viewing
        if cam is None:
            return None
        text = f"Kamera ›{cam.name}‹ · {_mm_text(cam.lens.focal_mm)} mm"
        return f"{text} · fixiert" if cam.fixed else text

    def likeness_refusal(self) -> str | None:
        """Why the camera view cannot be entered now (None = it can): an exclusive interaction (Knife, Bone chain, ...),
        a paint or weight stroke, a held gesture, the LookDev room preparing its shaders (the `lookdev_refusal` shape)."""
        session = self.interaction.session
        if session is not None and session.owner not in ("paint", "weight"):
            return f"Kameraansicht: nicht während {session.owner or session.label} läuft"
        if self._paint_room.stroking or self._weight_room.stroking:
            return "Kameraansicht: nicht während eines Strichs"
        if self._gesture is not None:
            return "Kameraansicht: nicht während einer Geste"
        if self._lookdev.preparing:
            return "Kameraansicht: LookDev bereitet noch Shader vor"
        return None

    def _on_pose_shown(self) -> None:
        """A shown-pose change: an open morph view follows it (AD-045 §3.3; first, so its twins are drawn as it is
        now), then the linked objects redraw (AD-036 §4.6). Before both: the driven morph weights follow the lid and
        jaw values (AD-045 §4.2), so the view's context and the mix see them."""
        self._morph.update_driven()
        self._morph.follow_pose()
        self._objects.sync_views()

    def _likeness_shift(self) -> tuple[float, float, float]:
        """The morph editing view's camera translation (AD-042 §5.6), zero without one."""
        shift = self._services.morph_view_shift
        return (0.0, 0.0, 0.0) if shift is None else tuple(shift[1])

    def _likeness_aspects(self, cam) -> tuple[float, float]:
        """(frame aspect, window aspect) of a likeness camera now."""
        a = lens_math.frame_aspect(cam.lens, None if cam.photo is None else cam.photo.size)
        return a, self.viewport_width / self.viewport_height

    def _likeness_index(self, index, what: str) -> int | None:
        cams = self._likeness.cameras
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(cams):
            self._set_status(f"{what}: keine Kamera {index!r}")
            return None
        return index

    def new_likeness_camera(self) -> bool:
        """„Neu aus Ansicht“ (AD-042 §4.4): a camera where the view is now, with the focal length that gives today's
        FOV (looking through then changes nothing but the gate). Not entered; it becomes the active camera."""
        from .likeness import LikenessCamera, default_clip

        session = self._likeness
        camera = self.camera
        shift = self._likeness_shift()
        lens = lens_math.Lens()
        a = lens_math.frame_aspect(lens, None)  # no photo yet: the sensor's 3 : 2
        focal = lens_math.focal_from_fov(camera.fov_degrees, lens, a, self.viewport_width / self.viewport_height,
                                         session.overscan)
        lo, hi = lens_math.FOCAL_RANGE_MM
        lens = dataclasses.replace(lens, focal_mm=max(lo, min(hi, focal)))
        near, far = default_clip(camera.distance)
        name = session.next_name()
        session.add(LikenessCamera(
            name=name, target=tuple(camera.target[i] - shift[i] for i in range(3)), distance=camera.distance,
            yaw=camera.yaw, pitch=camera.pitch, lens=lens, clip_near=near, clip_far=far))
        suffix = " (perspektivisch)" if camera.ortho else ""
        self._set_status(f"{name} aus der Ansicht{suffix} · {_mm_text(lens.focal_mm)} mm {_sensor_short(lens)}")
        return True

    def look_through(self, index: int) -> bool:
        """Enter the camera view of camera `index` (AD-042 §5.1): the free view is saved (eight fields, the clip flag,
        a snapped view), the camera gets the likeness camera's pose, lens and clip. Pose, morph, gaze and SubD are not
        touched (R-1). Refused with a status line; True = looking through it."""
        if self._likeness_index(index, "Durchschauen") is None:
            return False
        session = self._likeness
        if session.view is not None and session.view.index == index:
            return True
        self._paint_room.settle()  # a finishing stroke is finished first (bounded, as `open_lookdev`)
        refusal = self.likeness_refusal()
        if refusal is not None:
            self._set_status(refusal)
            return False
        if self.eye_lab_open:  # the Eye Lab owns the camera: its camera comes back first
            self.close_eye_lab()
        from .controllers.likeness import CameraView
        from .likeness import FreeView

        camera = self.camera
        if session.view is None:
            saved = FreeView.of(camera, self._view_name, self._ortho_auto)
        else:  # a switch: the record looked through is up to date (§5.4), the saved free view stays
            saved = session.view.saved
        cam = session.cameras[index]
        shift = self._likeness_shift()
        camera.target = tuple(cam.target[i] + shift[i] for i in range(3))
        camera.distance = cam.distance
        camera.yaw = cam.yaw
        camera.pitch = cam.pitch
        camera.ortho = False
        camera.near, camera.far = cam.clip_near, cam.clip_far
        camera.clip_follows_distance = False
        a, a_w = self._likeness_aspects(cam)
        camera.fov_degrees = lens_math.view_fov_degrees(cam.lens, a, a_w, session.overscan)
        camera.camera_revision += 1
        self._view_name = None
        self._ortho_auto = False
        self._orbit_anchor = None
        session.view = CameraView(index, saved)
        session.active = index
        self._camera_changed()
        self._push_backdrop()
        self._refresh_hover()
        self._set_status(f"Kameraansicht ›{cam.name}‹ · {_mm_text(cam.lens.focal_mm)} mm {_sensor_short(cam.lens)}")
        return True

    def leave_camera_view(self, status: str | None = "Kameraansicht verlassen") -> bool:
        """Back to the free view exactly as it was saved (AD-042 §5.2); the record keeps its pose. True = it was open."""
        session = self._likeness
        view = session.view
        if view is None:
            return False
        saved = view.saved
        camera = self.camera
        saved.write(camera)
        self._view_name = saved.view_name
        self._ortho_auto = saved.ortho_auto
        self._orbit_anchor = None
        if self._orbit_virtual is not None:  # a running orbit gesture continues from the free view (K7)
            self._orbit_virtual = (camera.yaw, camera.pitch)
        session.view = None
        session.flip_held = False
        if self.viewport is not None:
            self.viewport.set_backdrop(None)
        self._camera_changed()
        self._refresh_hover()
        if status is not None:
            self._set_status(status)
        return True

    def toggle_camera_view(self) -> bool:
        """The SPACE row: leave the camera view, or look through the active camera."""
        session = self._likeness
        if session.view is not None:
            return self.leave_camera_view()
        if session.active is None:
            self._set_status("Kameraansicht: erst eine Kamera anlegen („Neu aus Ansicht“)")
            return False
        return self.look_through(session.active)

    def _apply_likeness_lens(self) -> None:
        """Re-apply the camera looked through after a lens, photo, overscan or window change (AD-042 §5.3): the FOV
        (one revision bump) and the backdrop; the pose is not touched, so the model keeps its place in the gate."""
        session = self._likeness
        cam = session.viewing
        if cam is None:
            return
        a, a_w = self._likeness_aspects(cam)
        camera = self.camera
        camera.fov_degrees = lens_math.view_fov_degrees(cam.lens, a, a_w, session.overscan)
        camera.near, camera.far = cam.clip_near, cam.clip_far
        camera.camera_revision += 1
        self._push_backdrop()

    def _likeness_changed(self, index: int) -> None:
        """A setter changed camera `index`: re-applied at once when it is the one looked through."""
        view = self._likeness.view
        if view is not None and view.index == index:
            self._apply_likeness_lens()
            self._camera_changed()
            self._refresh_hover()

    def _push_backdrop(self) -> None:
        """The gate, passepartout and photo of the camera looked through, to the viewport (AD-042 §7.1)."""
        if self.viewport is None:
            return
        from viewport.backdrop import BEHIND as BACKDROP_BEHIND, FRONT as BACKDROP_FRONT, Backdrop

        session = self._likeness
        cam = session.viewing
        if cam is None:
            self.viewport.set_backdrop(None)
            return
        a, a_w = self._likeness_aspects(cam)
        gate = lens_math.gate_rect_ndc(a, a_w, session.overscan)
        flip = session.flip_held
        photo = cam.photo if session.photo_shown or flip else None
        # AD-042 §18.2: „Umschalten“ shows the photo alone (in front, full strength) while held; the wipe shows it in
        # front at full strength left of the line; „vor dem Modell“ blends it over the model at the opacity
        placement, opacity, wipe = BACKDROP_BEHIND, session.photo_opacity, None
        if flip:
            placement, opacity = BACKDROP_FRONT, 1.0
        elif session.compare == likeness_ctl.FRONT:
            placement = BACKDROP_FRONT
        elif session.compare == likeness_ctl.WIPE:
            placement, opacity = BACKDROP_FRONT, 1.0
            wipe = -gate[0] + 2.0 * gate[0] * session.wipe
        self.viewport.set_backdrop(Backdrop(
            gate=gate, passepartout=session.passepartout,
            image=None if photo is None else photo.rgba, image_serial=0 if photo is None else photo.serial,
            corners=() if photo is None else fit_math.photo_corners(gate, a_w, cam.photo_fit), opacity=opacity,
            placement=placement, wipe=None if photo is None else wipe))

    def set_active_likeness_camera(self, index: int) -> bool:
        """The camera the panel's lens and photo rows edit and the SPACE row looks through."""
        if self._likeness_index(index, "Kamera") is None:
            return False
        self._likeness.active = index
        return True

    def rename_likeness_camera(self, index: int, name: str) -> bool:
        if self._likeness_index(index, "Umbenennen") is None:
            return False
        name = (name or "").strip()
        if not name:
            self._set_status("Umbenennen: der Name ist leer")
            return False
        if len(name) > LIKENESS_NAME_LIMIT:
            self._set_status(f"Umbenennen: höchstens {LIKENESS_NAME_LIMIT} Zeichen")
            return False
        self._likeness.cameras[index].name = name
        self._set_status(f"Kamera heißt jetzt ›{name}‹")
        return True

    def delete_likeness_camera(self, index: int) -> bool:
        """Delete a camera; its camera view is left first."""
        if self._likeness_index(index, "Löschen") is None:
            return False
        session = self._likeness
        if session.view is not None and session.view.index == index:
            self.leave_camera_view(status=None)
        cam = session.remove(index)
        self._set_status(f"›{cam.name}‹ gelöscht")
        return True

    def set_likeness_lens(self, index: int, **changes) -> bool:
        """`focal_mm`, `sensor` (a preset's width, height and fit), `sensor_w_mm`, `sensor_h_mm` (custom), `fit`;
        clamped to the ranges. True = changed."""
        if self._likeness_index(index, "Objektiv") is None:
            return False
        unknown = set(changes) - {"focal_mm", "sensor", "sensor_w_mm", "sensor_h_mm", "fit"}
        if unknown:
            raise TypeError(f"unknown lens fields {sorted(unknown)}")
        cam = self._likeness.cameras[index]
        lens = cam.lens
        try:
            if "sensor" in changes:
                lens = lens_math.with_sensor(lens, changes["sensor"])
            for side in ("sensor_w_mm", "sensor_h_mm"):
                if side in changes:
                    value = _finite(changes[side])
                    lens = dataclasses.replace(lens, **{side: max(SENSOR_SIDE_MM[0], min(SENSOR_SIDE_MM[1], value))},
                                               sensor=lens_math.CUSTOM)
            if "fit" in changes:
                if changes["fit"] not in lens_math.FITS:
                    raise ValueError(f"unknown fit {changes['fit']!r}")
                lens = dataclasses.replace(lens, fit=changes["fit"])
            if "focal_mm" in changes:
                lo, hi = lens_math.FOCAL_RANGE_MM
                lens = dataclasses.replace(lens, focal_mm=max(lo, min(hi, _finite(changes["focal_mm"]))))
        except ValueError as exc:
            self._set_status(f"Objektiv: {exc}")
            return False
        if lens == cam.lens:
            return False
        cam.lens = lens
        self._likeness_changed(index)
        return True

    def set_likeness_clip(self, index: int, near: float | None = None, far: float | None = None) -> bool:
        """The camera's clip (`0.001 <= near < far <= 100 000`), refused otherwise."""
        if self._likeness_index(index, "Clip") is None:
            return False
        cam = self._likeness.cameras[index]
        try:
            n = cam.clip_near if near is None else _finite(near)
            f = cam.clip_far if far is None else _finite(far)
        except ValueError as exc:
            self._set_status(f"Clip: {exc}")
            return False
        if not CLIP_RANGE[0] <= n < f <= CLIP_RANGE[1]:
            self._set_status(f"Clip: es gilt {CLIP_RANGE[0]:g} ≤ nah < fern ≤ {CLIP_RANGE[1]:g}")
            return False
        if (n, f) == (cam.clip_near, cam.clip_far):
            return False
        cam.clip_near, cam.clip_far = n, f
        self._likeness_changed(index)
        return True

    def set_likeness_fixed(self, index: int, on: bool) -> bool:
        """LC-D3 „Kamera fixieren“: navigation leaves into the free view, the camera stays."""
        if self._likeness_index(index, "Fixieren") is None:
            return False
        cam = self._likeness.cameras[index]
        on = bool(on)
        if cam.fixed == on:
            return False
        cam.fixed = on
        self._set_status(f"›{cam.name}‹ fixiert" if on else f"›{cam.name}‹ folgt der Navigation")
        return True

    def load_likeness_photo(self, index: int, path: str | Path) -> bool:
        """„Laden …“ (AD-042 §8.1): step one - the status line; the next tick reads and caps the file."""
        if self._likeness_index(index, "Foto") is None:
            return False
        session = self._likeness
        session.pending_photo = (index, Path(path))
        session.pending_frames = LIKENESS_PHOTO_FRAMES
        self._set_status("Foto wird geladen …")
        return True

    def _likeness_photo_step(self) -> None:
        """The photo's step two, once the status line was drawn: read, cap, set (nothing changes on an error)."""
        session = self._likeness
        session.pending_frames -= 1
        if session.pending_frames > 0:
            return
        index, path = session.pending_photo
        session.pending_photo = None
        start = time.perf_counter()
        try:
            photo = likeness_files.read_photo(path, 0, session.next_serial())
        except Exception as exc:  # OSError, ValueError and pyglet's decoder errors: a status line, nothing changes
            self._set_status(f"Foto ›{path.name}‹: nicht lesbar ({exc})")
            return
        seconds = time.perf_counter() - start
        cam = session.cameras[index]
        before = cam.photo
        if before is None or Path(before.path).resolve() != Path(path).resolve():
            cam.photo_fit = fit_math.PhotoFit()  # AD-042 §18.3: a new photo fills the gate; the same file keeps its fit
        cam.photo, cam.photo_missing = photo, None
        source = photo.source_size
        w, h = cam.photo.size
        origin = "" if (w, h) == source else f" (aus {source[0]} × {source[1]})"
        self._likeness_changed(index)
        took = f"{seconds:.1f}".replace(".", ",")
        extra = ""
        if photo.exif.orientation != 1:
            extra += " · nach EXIF ausgerichtet"
        suggestion = self.likeness_exif_suggestion(index)
        if suggestion is not None:
            kind = "KB" if suggestion[1] else "echt"
            extra += f" · EXIF {_mm_text(suggestion[0])} mm {kind} (Übernehmen im Panel)"
        self._set_status(f"Foto ›{path.name}‹: {w} × {h}{origin}, {took} s{extra}")

    def turn_likeness_photo(self, index: int) -> bool:
        """„90° drehen“: the photo turned clockwise (lossless, new serial); the frame aspect inverts and re-applies."""
        if self._likeness_index(index, "Foto drehen") is None:
            return False
        session = self._likeness
        cam = session.cameras[index]
        if cam.photo is None:
            self._set_status("Foto drehen: kein Foto geladen")
            return False
        import numpy as np

        photo = cam.photo
        cam.photo = dataclasses.replace(photo, rgba=np.ascontiguousarray(np.rot90(photo.rgba, k=-1)),
                                        serial=session.next_serial(), turns=(photo.turns + 1) % 4,
                                        source_size=(photo.source_size[1], photo.source_size[0]))
        self._likeness_changed(index)
        return True

    def remove_likeness_photo(self, index: int) -> bool:
        if self._likeness_index(index, "Foto entfernen") is None:
            return False
        cam = self._likeness.cameras[index]
        if cam.photo is None and cam.photo_missing is None:
            return False
        cam.photo = cam.photo_missing = None
        self._likeness_changed(index)
        self._set_status("Foto entfernt")
        return True

    def set_likeness_view(self, **changes) -> bool:
        """Session view values: `overscan` (1.0 … 1.5), `photo_opacity` (0 … 1), `photo_shown`, and (AD-042 §18.2)
        `compare` (`behind` / `front` / `wipe`) and `wipe` (the line across the gate, 0 … 1); clamped."""
        unknown = set(changes) - {"overscan", "photo_opacity", "photo_shown", "compare", "wipe"}
        if unknown:
            raise TypeError(f"unknown view fields {sorted(unknown)}")
        session = self._likeness
        before = (session.overscan, session.photo_opacity, session.photo_shown, session.compare, session.wipe)
        try:
            if "overscan" in changes:
                lo, hi = lens_math.OVERSCAN_RANGE
                overscan = max(lo, min(hi, _finite(changes["overscan"])))
            if "photo_opacity" in changes:
                opacity = max(0.0, min(1.0, _finite(changes["photo_opacity"])))
            if "wipe" in changes:
                wipe = max(0.0, min(1.0, _finite(changes["wipe"])))
            if "compare" in changes and changes["compare"] not in likeness_ctl.COMPARE_MODES:
                raise ValueError(f"unknown compare mode {changes['compare']!r}")
        except ValueError as exc:
            self._set_status(f"Ansicht: {exc}")
            return False
        if "overscan" in changes:
            session.overscan = overscan
        if "photo_opacity" in changes:
            session.photo_opacity = opacity
        if "wipe" in changes:
            session.wipe = wipe
        if "compare" in changes:
            session.compare = changes["compare"]
        if "photo_shown" in changes:
            session.photo_shown = bool(changes["photo_shown"])
        if (session.overscan, session.photo_opacity, session.photo_shown, session.compare, session.wipe) == before:
            return False
        if session.view is not None:
            if session.overscan != before[0]:
                self._likeness_changed(session.view.index)
            else:
                self._push_backdrop()
        return True

    def set_likeness_flip(self, held: bool) -> bool:
        """„Umschalten“ (AD-042 §18.2): while held the photo is shown alone, in front at full strength; released, the
        comparison is back. The panel sends the button's held state every frame; only a change does anything. Not
        saved; leaving the camera view releases it. True = changed."""
        session = self._likeness
        held = bool(held) and session.view is not None
        if session.flip_held == held:
            return False
        session.flip_held = held
        self._push_backdrop()
        return True

    def set_likeness_photo_fit(self, index: int, **changes) -> bool:
        """The photo's fit in the gate (AD-042 §18.3): `rotation_deg` (LC-D4, counter-clockwise), `offset_x` /
        `offset_y` (gate heights, = lens shift), `cropped` and `scale` („beschnittenes Foto“), `mirror`; clamped. The
        lens and the pose are not touched: the model stays where it is in the gate. True = changed."""
        if self._likeness_index(index, "Foto einpassen") is None:
            return False
        names = {f.name for f in dataclasses.fields(fit_math.PhotoFit)}
        unknown = set(changes) - names
        if unknown:
            raise TypeError(f"unknown photo fit fields {sorted(unknown)}")
        cam = self._likeness.cameras[index]
        try:
            numbers = {k: _finite(v) for k, v in changes.items() if k not in ("cropped", "mirror")}
            flags = {k: bool(v) for k, v in changes.items() if k in ("cropped", "mirror")}
            fit = fit_math.clamped(dataclasses.replace(cam.photo_fit, **numbers, **flags))
        except ValueError as exc:
            self._set_status(f"Foto einpassen: {exc}")
            return False
        if fit == cam.photo_fit:
            return False
        cam.photo_fit = fit
        self._likeness_fit_changed(index)
        return True

    def reset_likeness_photo_fit(self, index: int) -> bool:
        """„Zurücksetzen“: the photo fills the gate again, unturned, unshifted, unmirrored."""
        if self._likeness_index(index, "Foto einpassen") is None:
            return False
        cam = self._likeness.cameras[index]
        if cam.photo_fit == fit_math.PhotoFit():
            return False
        cam.photo_fit = fit_math.PhotoFit()
        self._likeness_fit_changed(index)
        self._set_status("Foto füllt den Rahmen wieder")
        return True

    def _likeness_fit_changed(self, index: int) -> None:
        view = self._likeness.view
        if view is not None and view.index == index:
            self._push_backdrop()  # the corners only: no lens, no pose, no camera revision

    def likeness_exif_suggestion(self, index: int) -> tuple[float, bool] | None:
        """The photo's EXIF focal length as (mm, is 35 mm equivalent), None without one (AD-042 §18.4)."""
        cams = self._likeness.cameras
        if not 0 <= index < len(cams) or cams[index].photo is None:
            return None
        info = cams[index].photo.exif
        if info.focal_35mm is not None:
            return info.focal_35mm, True
        if info.focal_mm is not None:
            return info.focal_mm, False
        return None

    def adopt_likeness_exif(self, index: int) -> bool:
        """„Übernehmen“: the EXIF suggestion becomes the lens. A 35 mm equivalent value sets the sensor „Kleinbild-
        Äquivalent“ with its diagonal fit (LC-D5); a real focal length only sets the focal length (the sensor is
        Manu's choice: EXIF does not name it reliably)."""
        if self._likeness_index(index, "EXIF") is None:
            return False
        suggestion = self.likeness_exif_suggestion(index)
        if suggestion is None:
            self._set_status("EXIF: das Foto nennt keine Brennweite")
            return False
        mm, equiv = suggestion
        changes = {"sensor": "equiv35", "focal_mm": mm} if equiv else {"focal_mm": mm}
        changed = self.set_likeness_lens(index, **changes)
        lens = self._likeness.cameras[index].lens
        self._set_status(f"Objektiv aus EXIF: {_mm_text(lens.focal_mm)} mm {_sensor_short(lens)}"
                         + ("" if equiv else " (echte Brennweite: Sensor prüfen)"))
        return changed

    def dolly_zoom_likeness(self, index: int, focal_mm: float) -> bool:
        """The dolly zoom (AD-042 §18.5, proposal §5.2 - the main likeness lever): the focal length and the distance
        change together (distance / focal stays), so the target plane keeps its size in the gate and only the
        perspective changes. The target and the view direction stay; the factor is limited so that both stay in
        their ranges (the ratio is kept exactly). True = changed."""
        if self._likeness_index(index, "Dolly-Zoom") is None:
            return False
        from .viewport.camera import MAX_DISTANCE, MIN_DISTANCE

        cam = self._likeness.cameras[index]
        try:
            wanted = _finite(focal_mm)
        except ValueError as exc:
            self._set_status(f"Dolly-Zoom: {exc}")
            return False
        f0, d0 = cam.lens.focal_mm, cam.distance
        lo, hi = lens_math.FOCAL_RANGE_MM
        k_lo = max(lo / f0, MIN_DISTANCE / d0)
        k_hi = min(hi / f0, MAX_DISTANCE / d0)
        k = max(k_lo, min(k_hi, wanted / f0)) if wanted > 0.0 else k_lo
        if k == 1.0:
            return False
        cam.lens = dataclasses.replace(cam.lens, focal_mm=f0 * k)
        cam.distance = d0 * k
        view = self._likeness.view
        if view is not None and view.index == index:
            self.camera.distance = cam.distance
        self._likeness_changed(index)
        return True

    def _camera_view_route(self, kind: str) -> None:
        """AD-042 §5.4, before a navigation step: Ortho and the Shift snap leave the camera view; orbit / pan / dolly
        leave it when the camera is fixed (the step then runs on the free view). Otherwise nothing."""
        session = self._likeness
        cam = session.viewing
        if cam is None:
            return
        if kind in ("snap", "ortho"):
            self.leave_camera_view("Kameraansicht verlassen: Ortho und Einrasten gibt es nur in der freien Ansicht")
        elif cam.fixed:
            self._leave_at_camera(cam)

    def _leave_at_camera(self, cam) -> None:
        """Q-LC-2 (Manu 2026-11-27: „beginnt in der Kamera-Position“): navigating a fixed camera leaves the camera view,
        and the free view starts where the camera is (its pose, the morph shift included) instead of jumping back to
        the saved free view. The free view keeps its own lens: its saved FOV, perspective, the clip following the
        distance. The camera stays as it is."""
        self.leave_camera_view(CAMERA_FIXED_LEFT)
        camera = self.camera
        shift = self._likeness_shift()
        camera.target = tuple(cam.target[i] + shift[i] for i in range(3))
        camera.distance = cam.distance
        camera.yaw = cam.yaw
        camera.pitch = cam.pitch
        camera.ortho = False
        camera.follow_clip()
        camera.camera_revision += 1
        self._view_name = None
        self._ortho_auto = False
        self._orbit_anchor = None
        if self._orbit_virtual is not None:  # a running orbit gesture continues from here
            self._orbit_virtual = (camera.yaw, camera.pitch)
        self._camera_changed()

    def _camera_view_follow(self) -> None:
        """AD-042 §5.4, after a navigation step: the camera looked through takes the pose (exact copies, the morph
        shift subtracted) unless it is fixed."""
        cam = self._likeness.viewing
        if cam is None or cam.fixed:
            return
        camera = self.camera
        shift = self._likeness_shift()
        cam.target = tuple(camera.target[i] - shift[i] for i in range(3))
        cam.distance = camera.distance
        cam.yaw = camera.yaw
        cam.pitch = camera.pitch

    def _load_likeness_section(self, raw) -> None:
        """Q-LC-3: the cameras of a loaded scene file (`view.likeness`), photos read and capped now. A broken section
        raises (view_state skips it: no camera); a photo that cannot be read leaves its camera without one (path kept,
        a status line)."""
        session = self._likeness
        scene_dir = Path(self.scene_path).parent if self.scene_path is not None else Path.cwd()
        cameras, values = likeness_files.parse(raw, scene_dir)
        missing = []
        for cam, wanted in cameras:
            if wanted is None:
                continue
            path, turns, oriented = wanted
            try:
                cam.photo = likeness_files.read_photo(path, turns, session.next_serial(), orient=oriented)
            except Exception:  # missing or unreadable: the camera stays, its photo path with it
                cam.photo_missing = (path, turns)
                cam.photo_missing_oriented = oriented
                missing.append(Path(path).name)
        session.cameras = [cam for cam, _wanted in cameras]
        session.active = values["active"]
        session.overscan = values["overscan"]
        session.photo_opacity = values["photo_opacity"]
        session.photo_shown = values["photo_shown"]
        session.compare = values["compare"]
        session.wipe = values["wipe"]
        if missing:
            self._set_status(f"Kamera-Fotos nicht gefunden (Pfad bleibt): {', '.join(missing)}")

    def _likeness_camera_shifted(self, shift) -> None:
        """The morph editing view moved the camera (AD-042 §5.6): the saved free view moves with it."""
        view = self._likeness.view
        if view is None:
            return
        saved = view.saved
        view.saved = dataclasses.replace(saved, target=tuple(saved.target[i] + shift[i] for i in range(3)))

    # -- the Paint Room (AD-037 §8 Phase 2, P-2: a configuration of the same window) -----------------------------

    @property
    def paint_room_open(self) -> bool:
        return self._paint_room.session is not None

    def paint_room_refusal(self) -> str | None:
        """Why the Paint Room cannot open on the edit object now (None = it can): an eye (P-14), no UVs, another
        interaction or a morph target's editing view. A morph mix and a pose are allowed (Manu 2026-11-25, lifts
        P-8): the room writes no mesh data and its texel map reads any `SurfacePositions` (`_query_cage`), so it paints
        on the surface the window shows."""
        obj = self.scene.edit_object
        session = self.interaction.session
        if session is not None and session.owner != "paint":
            return f"Paint Room: not while the {session.owner or session.label} interaction runs"
        if obj.eye is not None:
            return f"Paint Room: {obj.name!r} is an eye - eyes keep their own maps (P-14)"
        if not obj.mesh.has_face_uvs():
            return f"Paint Room: {obj.name!r} has no UVs - nothing can be painted (UVs come from ZBrush, UV Master)"
        if self.morph_view_open:
            return "Paint Room: not in a morph target's editing view"
        return None

    def open_paint_room(self) -> bool:
        """Open the Paint Room on the edit object (SPACE menu row; no key until Manu's "Taste passt"): the view state
        (display mode, wire overlay, texture display, region colours) is saved and set for painting - shaded, textured,
        no wire, no region colours -, the brush session starts and the shown surface's texel map is built (P-10: the
        SubD surface when SubD shows). View state only: no Undo step, nothing saved; the first stroke makes the paint
        (one Undo step). Refused with a status line (`paint_room_refusal`). True = open."""
        if self._paint_room.session is not None:
            return True
        if self._weight_room.session is not None and not self._weight_room.stroking:
            self.close_weight_room(status=None)  # AD-041: one room at a time
        refusal = self.paint_room_refusal()
        if refusal is not None:
            self._set_status(refusal)  # AD-038 §2.1: an open LookDev room stays open (R-1)
            return False
        if self._lookdev.open:
            self.close_lookdev(status=None)  # its display values come back first; the Paint Room saves those
        if self.eye_lab_open:
            self.close_eye_lab()
        display = self.display
        saved = {
            "mode": display.mode, "wire": display.wireframe_overlay, "texture": display.show_texture,
            "regions": display.region_tint,
        }
        display.set_mode(DisplayMode.SHADED)
        display.set_wireframe_overlay(False)
        display.show_texture = True
        display.region_tint = False
        self._apply_display()
        self._objects.sync_views()
        self._set_hovered(None)
        obj = self.scene.edit_object
        self._paint_room.start(obj, saved)
        # the composite is read and shown now, not at the first dab (Manu 2026-11-18: "Erster Tupfer ... 7 Sekunden")
        self.paint_display.prepare(obj, *self._paint_room.size())
        self._objects.sync_views()
        self._set_status(self.paint_room_status())
        return True

    def close_paint_room(self, status: str = "Paint Room closed") -> bool:
        """Close the Paint Room: a running stroke is cancelled, the view state as it was when the room opened. The paint
        stays (it is the document's). True = it was open."""
        if self._paint_room.session is None:
            return False
        if self._lookdev.open:  # AD-037 §15: LookDev opened inside the room closes first (its saved values are ours)
            self.close_lookdev(status=None)
        obj = self._paint_room.obj
        state = self._paint_room.stop()
        self.paint_display.unprepare(obj)
        self.paint_display.view_channel.pop(id(obj), None)
        display = self.display
        display.set_mode(state["mode"])
        display.set_wireframe_overlay(state["wire"])
        display.show_texture = state["texture"]
        display.region_tint = state["regions"]
        self._apply_display()
        self._objects.sync_views()
        self._set_status(status)
        self._refresh_hover()
        return True

    def paint_room_status(self) -> str:
        """The room's status line: the object, the surface it paints on, the map's build time, faces without texels."""
        room = self._paint_room
        surface = room.surface()
        if surface is None:
            return "Paint Room closed"
        text = f"Paint Room: {room.obj.name!r} {room.surface_text()}"
        if room.last_build is not None:
            text += f" (Karte {room.last_build[1]:.2f} s"
            prepared = self.paint_display.last_prepare
            if prepared is not None:
                text += f", Basisbild gelesen {prepared[0]:.2f} s, Bild {prepared[1]:.2f} s"
            text += ")"
        if surface.unpaintable:
            faces = "Flächen" if surface.kind == "cage" else "SubD-Flächen"
            text += f"; {surface.unpaintable} {faces} ohne malbare UV-Fläche (UV-Prüfung: SPACE)"
        return text + " - LMB ziehen malt, Shift+Rad Radius, Alt+Rad Deckkraft"

    @property
    def paint_brush(self):
        """The Paint Room's brush (`mirai.paint.brush.BrushSettings`; view state, not saved)."""
        return self._paint_room.brush

    # -- the Brush Mode (Manu 2026-11-29, M1; a session in the slot, keys `PROVISIONAL`: Alt+B and the SPACE row) -------

    @property
    def brush_mode_open(self) -> bool:
        return self._brush.open

    @property
    def brush_held(self) -> bool:
        """The stroke button is down (a stroke runs, or Esc latched it): the SPACE menu keeps its hands off."""
        return self._brush.held

    @property
    def brush_stroking(self) -> bool:
        return self._brush.stroking

    @property
    def brush_hud_text(self) -> str | None:
        """The HUD's entry while the mode is open ("Brush Mode · Smooth · radius 10 % · strength 100 %"), else None."""
        return self._brush.hud_text() if self._brush.open else None

    @property
    def brush_editing(self) -> str:
        """The brush the panel and the wheel edit (`controllers.brush_mode.BRUSH_BY_ID`); the last key used."""
        return self._brush.editing

    def brush_settings(self, brush_id: str):
        """One brush's `BrushModeSettings` (radius step, strength step; session only, not saved)."""
        return self._brush.settings[brush_id]

    def set_brush_settings(self, brush_id: str, **changes) -> bool:
        """The panel's values for one brush (`radius_step`, `strength_step`; clamped). True = something changed."""
        return self._brush.set_settings(brush_id, **changes)

    def set_brush_editing(self, brush_id: str) -> bool:
        """The panel's legend: this brush becomes the one the panel and the wheel edit."""
        return self._brush.set_editing(brush_id)

    def set_brush_curve(self, curve: str) -> bool:
        """The panel's falloff curve: the sticky Soft curve, which the dabs read too (one curve for the Soft field and the
        brushes; the radius is the brush's own). True = changed."""
        new = dataclasses.replace(self._soft, curve=curve)  # validates the name
        if new == self._soft:
            return False
        self._soft = new
        self._brush.refresh_ring()
        return True

    def brush_mode_refusal(self) -> str | None:
        """Why the Brush Mode cannot open now (None = it can): another interaction (a held gesture, a room, the Knife ...),
        a room, object mode (`4` edits objects, not points), no viewport."""
        session = self.interaction.session
        if session is not None:
            return f"Brush Mode: not while the {session.owner or session.label} interaction runs"
        if self._lookdev.open or self.eye_lab_open:
            return "Brush Mode: close the LookDev room / Eye Lab first"
        if self.selection.mode is SelectionMode.OBJECT:
            return "Brush Mode: open it in 1/2/3 (points, edges, faces) - the brushes edit points"
        if self.viewport is None:
            return "Brush Mode: no view to stroke in"
        return None

    def open_brush_mode(self) -> bool:
        """Alt+B / the SPACE row / the panel chip: the mode starts (a session in the slot, the ring follows the cursor, the
        Soft bands and the selection hover are hidden). View state only: no Undo step, nothing saved. True = open."""
        if self._brush.open:
            return True
        refusal = self.brush_mode_refusal()
        if refusal is not None:
            self._set_status(refusal)
            return False
        self._set_hovered(None)
        self._brush.start()
        self._soft_preview_refresh()
        self._set_status(
            "Brush Mode: P Pinch / I Inflate / S Smooth / R Relax choose the brush, drag with the left mouse button = stroke"
            " (one Undo step); Shift = Smooth, Ctrl turns Inflate / Pinch around; Shift+wheel radius, Alt+wheel strength;"
            " Esc / Alt+B leaves"
        )
        return True

    def close_brush_mode(self, status: str | None = "Brush Mode closed") -> bool:
        """The mode ends (a running stroke keeps what it wrote). True = it was open."""
        if not self._brush.open:
            return False
        self._brush.stop()
        self._soft_preview_refresh()
        if status is not None:
            self._set_status(status)
        self._refresh_hover()
        return True

    def toggle_brush_mode(self) -> bool:
        return self.close_brush_mode() if self._brush.open else self.open_brush_mode()

    def focus_lost(self) -> None:
        """The window lost the focus (`src/main.py` `on_deactivate`): a brush key's release will never arrive, so what the
        stroke has drawn is committed and nothing stays held."""
        self._brush.focus_lost()

    def _stroke_refusal(self, command: str) -> Refusal | None:
        """`can_run` for a stroke the exclusive Brush Mode session arms: the stages its allow-list replaced - the host's gate,
        the layer / morph-view gate, object mode, the mode policies (pose) - asked with the classic command of the brush
        (Smooth / Relax / Inflate / Pinch), so a stroke is refused exactly where the held key was. Pure."""
        ctx = RunContext("key")
        gate = self.command_gate
        if gate is not None:
            text = gate.refusal(command)
            if text is not None:
                return Refusal(text)
        text = self._layer_refusal(command)
        if text is None:
            text = self._objects.mode_refusal(command)
        if text is not None:
            return Refusal(text)
        for policy in self._mode_policies:
            refusal = policy(command, ctx)
            if refusal is not None:
                return refusal
        return None

    # -- the Weight Room (AD-041 §4, slice 2: a configuration of the same window, like the Paint Room) ---------------

    @property
    def weight_room_open(self) -> bool:
        return self._weight_room.session is not None

    def weight_room_refusal(self) -> str | None:
        """Why the Weight Room cannot open on the edit object now (None = it can): another interaction or a held
        gesture, a morph target's editing view, object level (`4`), an eye (eyes follow their bone by a link, AD-036)."""
        session = self.interaction.session
        if session is not None and session.owner not in ("weight", "paint"):
            return f"Weight Room: not while the {session.owner or session.label} interaction runs"
        if self._paint_room.stroking:
            return "Weight Room: nicht während eines Paint-Strichs"
        if self._gesture is not None:
            return "Weight Room: not while a gesture is held"
        if self.morph_view_open:
            return "Weight Room: nicht in der Bearbeitungsansicht eines Morph-Ziels"
        obj = self.scene.edit_object
        if obj.eye is not None:
            return f"Weight Room: {obj.name!r} ist ein Auge - Augen folgen ihrem Knochen über eine Verbindung"
        if self.selection.mode is SelectionMode.OBJECT:
            return "Weight Room: in 1/2/3 (Punkte, Kanten, Flächen) öffnen"
        return None

    def open_weight_room(self) -> bool:
        """Open the Weight Room on the edit object (SPACE row "Gewichte malen", the Bone panel; no key, W-1): an open
        Paint Room, LookDev or Eye Lab closes first; the weight view (`9`) and the Soft preview are hidden and saved for
        the exit; the heatmap of the current bone shows (AD-041 §5) and the brush session starts. Pose, morph, gaze and
        SubD stay as they are (AD-038 R-1). View state only: no Undo step; every stroke is one. True = open."""
        if self._weight_room.session is not None:
            return True
        refusal = self.weight_room_refusal()
        if refusal is not None:
            self._set_status(refusal)
            return False
        if self._paint_room.session is not None:
            self.close_paint_room(status="Paint Room closed")
        if self._lookdev.open:
            self.close_lookdev(status=None)
        if self.eye_lab_open:
            self.close_eye_lab()
        saved = {"weight_view": self._weight_view is not None}
        if self._weight_view is not None:
            self._weight_view.close()
            self._weight_view = None
        self._set_hovered(None)
        self._weight_room.start(self.scene.edit_object, saved)
        overlay = self._soft_shading_overlay
        if overlay is not None and hasattr(overlay, "set_heat"):
            overlay.set_heat(self._weight_room.heat)
        self._soft_preview_refresh()  # the room owns the display: the Soft preview shows nothing
        blocker = self._weight_room.paint_blocker()
        text = f"Weight Room: {self.scene.edit_object.name!r} - LMB ziehen malt, Shift+Rad Radius, Alt+Rad Stärke"
        self._set_status(text if blocker is None else f"{text}; gesperrt: {blocker}")
        return True

    def close_weight_room(self, status: str | None = "Weight Room geschlossen") -> bool:
        """Close the Weight Room: a running stroke is rolled back, the heatmap goes, the weight view and the Soft
        preview come back as they were. The weights stay (they are the document's). True = it was open."""
        if self._weight_room.session is None:
            return False
        state = self._weight_room.stop()
        overlay = self._soft_shading_overlay
        if overlay is not None and hasattr(overlay, "set_heat"):
            overlay.set_heat(None)
        if state.get("weight_view") and self._weight_view is None:
            self._weight_view = ShareCache()
        self._soft_preview_refresh()
        if status is not None:
            self._set_status(status)
        self._refresh_hover()
        return True

    @property
    def weight_brush(self):
        """The Weight Room's brush (`controllers.weight_room.WeightRoomBrush`; view state, not saved)."""
        return self._weight_room.brush

    def set_weight_brush(self, **changes) -> bool:
        """The panel's brush values (operation, radius_step, flow, opacity, hardness, curve, value, connected,
        front_only); clamped. True = something changed."""
        return self._weight_room.set_brush(**changes)

    @property
    def weight_stroking(self) -> bool:
        """A Weight Room stroke runs (the panel then keeps its hands off the mouse)."""
        return self._weight_room.stroking

    @property
    def weight_paint_blocker(self) -> str | None:
        """Why a Weight Room stroke would be refused now (None = it paints)."""
        return self._weight_room.paint_blocker() if self._weight_room.session is not None else None

    @property
    def weight_room_text(self) -> str | None:
        """The HUD's entry while the room is open ("Weight Room · <bone> · <operation>"), else None."""
        return self._weight_room.hud_text() if self._weight_room.session is not None else None

    @property
    def weight_heat(self):
        """The room's heatmap model (`mirai.weight_heatmap.WeightHeat`; tests, the probe)."""
        return self._weight_room.heat

    def clean_weights_value(self, threshold: float = 0.01) -> bool:
        """"Aufräumen" (AD-041 §3.3, W-9): every bone's share below `threshold` on the edit mesh goes to its parent (or
        the object) by the write rule - one Undo step; masked points keep theirs. In the room and outside it (1/2/3)."""
        return self._weight_room.clean(threshold)

    # -- the LookDev room (AD-038 §2: a configuration of the same window, no interaction session) -----------------

    #: The LookDev frames shown before the room's programs compile, so the status line is on screen during the stall.
    LOOKDEV_PREPARE_FRAMES = 2

    @property
    def lookdev_open(self) -> bool:
        return self._lookdev.open

    @property
    def lookdev(self) -> LookdevRoom:
        """The room's session state (studio, materials) - read by the panel; changed through the setters below."""
        return self._lookdev

    def lookdev_refusal(self) -> str | None:
        """Why the room cannot open now (None = it can): an exclusive interaction (Knife, Bone chain, ...), a paint
        stroke, a held gesture. Nothing else blocks it: LookDev shows any state (pose, morph, SubD) as it is (R-1)."""
        session = self.interaction.session
        if session is not None and session.owner != "paint":
            return f"LookDev: not while the {session.owner or session.label} interaction runs"
        if self._paint_room.stroking:
            return "LookDev: not during a paint stroke"
        if self._gesture is not None:
            return "LookDev: not while a gesture is held"
        return None

    def open_lookdev(self, keep_paint: bool = False) -> bool:
        """Open the LookDev room (SPACE menu row; no key, D-L9): an open Eye Lab closes (LD-D14), an open Paint Room
        closes between strokes (its display values come back first); `mode` Shaded, no wire, no region colours, the
        eye tier "full" - saved for the exit. Camera, textures, light rig and selection are not touched (LD-D4), nor
        pose, morph, gaze or SubD (R-1). View state only: no Undo, nothing saved. The programs the room draws compile
        before the first LookDev frame, behind a status line (§9). Refused with a status line; True = open."""
        if self._lookdev.open:
            return True
        self._paint_room.settle()  # AD-037 §12: a finishing stroke is finished first (bounded)
        if self._weight_room.session is not None and not self._weight_room.stroking:
            self.close_weight_room(status=None)  # AD-041: one room at a time
        refusal = self.lookdev_refusal()
        if refusal is not None:
            self._set_status(refusal)
            return False
        if self.eye_lab_open:
            self.close_eye_lab()
        if self._paint_room.session is not None and not keep_paint:
            self.close_paint_room(status="Paint Room closed")
        display = self.display
        saved = {"mode": display.mode, "wire": display.wireframe_overlay, "regions": display.region_tint,
                 "tier": display.eye_tier}
        display.set_mode(DisplayMode.SHADED)
        display.set_wireframe_overlay(False)
        display.region_tint = False
        display.eye_tier = "full"
        self._lookdev.start(saved)
        self._apply_display()
        self._objects.sync_views()  # the LookDraws, no selection tint (LD-D3)
        self._set_hovered(None)
        viewport = self.viewport
        self._start_quality()
        if viewport is not None:
            # AD-039: the effects its programs need, the studio its environment cube shows; AD-040 §5: every
            # configuration the quality manager can reach
            self._push_lookdev_effects(self._lookdev.studio)
        if viewport is not None and viewport.lookdev_prepare_needed():
            self._lookdev.preparing = self.LOOKDEV_PREPARE_FRAMES
            self._set_status("LookDev: Shader werden vorbereitet …")
        else:
            self._apply_lookdev()
            self._set_status(self.lookdev_status())
            self._lookdev_feature_status()
        return True

    def _prepare_lookdev_step(self) -> None:
        """Per tick while preparing: wait the frames that show the status line, then compile and switch. A cube
        rebuild never shares a call with the accumulator's first compile (`Viewport.prepare_lookdev`, AD-039 §28
        addendum); if one is still pending after the other, one more preparing cycle follows before the room shows
        the new frame."""
        import time

        room = self._lookdev
        room.preparing -= 1
        if room.preparing > 0:
            return
        start = time.perf_counter()
        viewport = self.viewport
        if viewport is not None:
            self._push_lookdev_effects(room.studio)
        count = viewport.prepare_lookdev() if viewport is not None else 0
        seconds = time.perf_counter() - start
        if viewport is not None and viewport.lookdev_accum_deferred():
            room.preparing = self.LOOKDEV_PREPARE_FRAMES
            self._set_status("LookDev: Shader werden vorbereitet …")
            return
        self._apply_lookdev()
        if count:
            self._set_status(f"{self.lookdev_status()} ({count} Shader in {seconds:.1f} s vorbereitet)")
        else:  # AD-039 §8: only the environment cube was prefiltered (a studio preset switch)
            self._set_status(f"{self.lookdev_status()} (Umgebung in {seconds:.2f} s vorbereitet)")
        self._lookdev_feature_status()

    def _lookdev_feature_status(self) -> None:
        """AD-039 §2.2: a P3 feature this GL context lacks turns its effect off; its status line is shown once."""
        notices = self.viewport.take_lookdev_notices() if self.viewport is not None else []
        if notices:
            self._set_status(" · ".join(notices))

    def close_lookdev(self, status: str | None = "LookDev closed") -> bool:
        """Close the room: the display values as they were when it opened, the Worklight again. The session studio and
        materials stay for the next opening. True = it was open."""
        if not self._lookdev.open:
            return False
        saved = self._lookdev.stop()
        self._lookdev.preview.clear()  # a held material preview ends without a step
        self._stop_quality()
        display = self.display
        display.set_mode(saved["mode"])
        display.set_wireframe_overlay(saved["wire"])
        display.region_tint = saved["regions"]
        display.eye_tier = saved["tier"]
        self._apply_lookdev()
        self._apply_display()
        self._objects.sync_views()  # every LookDraw cleared: the entries are exactly today's
        if status is not None:
            self._set_status(status)
        self._refresh_hover()
        return True

    def _apply_lookdev(self) -> None:
        """The viewport's shading from the room: "lookdev" with the session studio while open and prepared."""
        viewport = self.viewport
        if viewport is None:
            return
        room = self._lookdev
        if room.open and not room.preparing:
            viewport.set_shading("lookdev", room.studio)
        elif room.open and viewport.shading == "lookdev":
            pass  # AD-039 §2.1: an effect's programs compile behind the status line; the frame before stays until then
        elif viewport.shading != "worklight":
            viewport.set_shading("worklight")

    # The studio (AD-038 §6): view state - no Undo, saved in `view.lookdev` (§18). The materials (§7): document data
    # since LD-2 (`SceneObject.look`, one Undo step each).

    def _set_lookdev_studio_state(self, state) -> bool:
        """The session studio. AD-039 §8: a new studio *content* (a preset) whose environment cube is not prefiltered
        yet takes the I-10 path - the frame before stays one frame with the status line, then the prefilter (12 ms +
        the copy's 17-24 ms on the reference PC, §11.1 run 5). True = it waits for that."""
        room, viewport = self._lookdev, self.viewport
        room.studio = state
        if room.open and not room.preparing and viewport is not None and viewport.shading == "lookdev":
            self._push_lookdev_effects(state)
            if viewport.lookdev_prepare_needed():
                room.preparing = self.LOOKDEV_PREPARE_FRAMES
                self._set_status("LookDev: Umgebung wird vorbereitet …" if viewport.lookdev_cube_needed()
                                 else "LookDev: Shader werden vorbereitet …")
                return True
        self._apply_lookdev()
        return False

    def set_lookdev_studio_preset(self, name: str) -> bool:
        """Pick a studio preset (`mirai.lookdev_presets`): lights, environment, exposure, background; the P3 effect
        switches stay. True = changed."""
        import dataclasses

        from . import lookdev_presets

        try:
            state = lookdev_presets.preset(name)
        except ValueError as exc:
            self._set_status(str(exc))
            return False
        # AD-039 §2.1: the effect switches are the room's, not the preset's - a preset switch keeps them
        state = dataclasses.replace(state, effects=self._lookdev.studio.effects)
        if state == self._lookdev.studio:
            return False
        if not self._set_lookdev_studio_state(state):
            self._set_status(f"LookDev: Studio {name!r}")
        return True

    #: (low, high) of the studio's numeric values; a value outside is refused with a status line
    LOOKDEV_STUDIO_RANGES = {"rotation": (-360.0, 360.0), "env_intensity": (0.0, 8.0), "exposure": (-6.0, 6.0)}
    LOOKDEV_LIGHT_RANGES = {"intensity": (0.0, 10.0), "azimuth": (-360.0, 360.0), "elevation": (-90.0, 90.0),
                            "kelvin": (2500.0, 10000.0), "size": (0.0, 1.0)}

    def set_lookdev_studio(self, **changes) -> bool:
        """Change the session studio: `rotation` (degrees about the vertical; lights and environment together),
        `env_intensity`, `exposure` (EV), `tone_curve` ("reinhard" / "clamp"), `follow_camera` ("Licht folgt Kamera"),
        `background` ((bottom rgb, top rgb), display values as picked), `background_gradient`. Rotation, intensity and
        exposure are uniforms: SH9 is never re-projected for them. True = changed."""
        import dataclasses

        state = self._lookdev.studio
        for name, value in changes.items():
            bounds = self.LOOKDEV_STUDIO_RANGES.get(name)
            if bounds is not None and not (bounds[0] <= float(value) <= bounds[1]):
                self._set_status(f"LookDev: {name} needs {bounds[0]:g} .. {bounds[1]:g}")
                return False
        if "background" in changes:
            bottom, top = changes["background"]
            changes["background"] = (tuple(float(c) for c in bottom), tuple(float(c) for c in top))
            if not all(0.0 <= c <= 1.0 for colour in changes["background"] for c in colour):
                self._set_status("LookDev: background colours need 0 .. 1")
                return False
        try:
            wanted = dataclasses.replace(state, **changes)
        except (TypeError, ValueError) as exc:
            self._set_status(f"LookDev: {exc}")
            return False
        if wanted == state:
            return False
        self._set_lookdev_studio_state(wanted)
        return True

    def set_lookdev_light(self, which: str, **changes) -> bool:
        """Change the key, fill or rim of the session studio: `on`, `intensity`, `azimuth`, `elevation`, `kelvin`,
        `size` (the highlight's softness). Directions are in the studio's frame (fixed to the world, LD-D5). True =
        changed."""
        import dataclasses

        from viewport.lookdev_optics import LIGHT_NAMES

        if which not in LIGHT_NAMES:
            self._set_status(f"LookDev: light {which!r} is not one of {', '.join(LIGHT_NAMES)}")
            return False
        for name, value in changes.items():
            bounds = self.LOOKDEV_LIGHT_RANGES.get(name)
            if bounds is not None and not (bounds[0] <= float(value) <= bounds[1]):
                self._set_status(f"LookDev: {which} {name} needs {bounds[0]:g} .. {bounds[1]:g}")
                return False
        state = self._lookdev.studio
        try:
            light = dataclasses.replace(getattr(state, which), **changes)
        except TypeError as exc:
            self._set_status(f"LookDev: {exc}")
            return False
        if light == getattr(state, which):
            return False
        self._set_lookdev_studio_state(dataclasses.replace(state, **{which: light}))
        return True

    def set_lookdev_effect(self, name: str, on: bool) -> bool:
        """AD-039 §2.1: switch one P3 effect (`viewport.lookdev_optics.LookdevEffects`: `shadow`). View state like the
        studio (no Undo, saved in `view.lookdev.effects`); the panel's block „Effekte“. A switch whose programs are not
        compiled yet takes the I-10 path (AD-038 §17.2): the frame before stays one frame with the status line, then
        the compile. True = changed."""
        import dataclasses

        from viewport.lookdev_optics import LookdevEffects

        if name not in LookdevEffects.names():
            self._set_status(f"LookDev: no effect {name!r} ({', '.join(LookdevEffects.names())})")
            return False
        room = self._lookdev
        state = room.studio
        wanted = dataclasses.replace(state, effects=dataclasses.replace(state.effects, **{name: bool(on)}))
        if wanted == state:
            return False
        room.studio = wanted
        viewport = self.viewport
        if room.open and not room.preparing and viewport is not None:
            self._push_lookdev_effects(wanted)
            if viewport.lookdev_prepare_needed():
                room.preparing = self.LOOKDEV_PREPARE_FRAMES
                self._set_status("LookDev: Shader werden vorbereitet …")
                return True
        self._apply_lookdev()
        self._lookdev_feature_status()
        return True

    # -- the quality manager (AD-040, LD-3a): a machine setting, the activity state, Auto --------------------------

    def set_lookdev_quality_path(self, path: str | Path | None) -> None:
        """AD-040 §8.2: where the quality settings live (`main.py`: `~/.mirai_bastel/lookdev_quality.json`); read once
        here, written on every change. None = in memory only (tests, the probes)."""
        from . import lookdev_quality_settings

        self._lookdev.quality_path = Path(path) if path is not None else None
        self._lookdev.quality = lookdev_quality_settings.load(self._lookdev.quality_path)

    @property
    def lookdev_quality(self):
        """The quality settings (`lookdev_quality_settings.QualitySettings`): tier, refine, idle_tier, wait,
        drag_updates."""
        return self._lookdev.quality

    def set_lookdev_quality(self, **changes) -> bool:
        """AD-040 §8.1: the block „Qualität“ - `tier` (auto / hoch / mittel / entwurf), `refine` („In Ruhe
        verfeinern“), `idle_tier` (hoch / maximal), `wait` (0.1-2 s), `drag_updates` (every / every_2nd / frozen, the
        key map while a caster is dragged, Q-LD3-1). A machine setting: written to the settings file, never to the
        scene, `view.lookdev` or Undo. Refused while an interaction owns the input. A setting whose programs are not
        compiled yet takes the I-10 path (the frame before stays with the status line). True = changed."""
        from . import lookdev_quality_settings

        refusal = self._lookdev_material_refusal()
        if refusal is not None:
            self._set_status(refusal.replace("LookDev material", "LookDev Qualität"))
            return False
        if "wait" in changes:
            from viewport.lookdev_quality import clamp_wait

            changes["wait"] = clamp_wait(changes["wait"])
        try:
            wanted = dataclasses.replace(self._lookdev.quality, **changes)
        except (TypeError, ValueError) as exc:
            self._set_status(f"LookDev Qualität: {exc}")
            return False
        if wanted == self._lookdev.quality:
            return False
        before, self._lookdev.quality = self._lookdev.quality, wanted
        lookdev_quality_settings.save(self._lookdev.quality_path, wanted)
        if (before.refine, before.idle_tier) != (wanted.refine, wanted.idle_tier):
            self._lookdev.ceiling.reset()  # AD-040 §4.2: the drops belong to the idle configuration they measured
        if wanted.tier == "auto" and before.tier != "auto":
            self._lookdev.auto.reset()  # Auto starts at Hoch (§2.2)
        if self._lookdev.activity is not None:
            self._lookdev.activity.wait = wanted.wait
        room, viewport = self._lookdev, self.viewport
        if room.open and not room.preparing and viewport is not None and viewport.shading == "lookdev":
            self._push_lookdev_effects(room.studio)
            if viewport.lookdev_prepare_needed():
                room.preparing = self.LOOKDEV_PREPARE_FRAMES
                self._set_status("LookDev: Shader werden vorbereitet …")
        return True

    def _quality_tier(self) -> str:
        """The interactive tier in force: the chosen one, or Auto's."""
        return self._lookdev.auto.tier if self._lookdev.quality.tier == "auto" else self._lookdev.quality.tier

    def _quality_key(self) -> tuple:
        """What of the quality settings the frame signature holds (AD-040 §3.1) - never the activity state or the
        ceiling's drops, which are derived from the signature and the measurements."""
        q = self._lookdev.quality
        return (self._quality_tier(), q.refine, q.idle_tier, q.drag_updates)

    def _start_quality(self) -> None:
        """A room entry: a new activity tracker, Auto at Hoch, no drops (AD-040 §2.2 / §3.2 / §4.2)."""
        from viewport.lookdev_quality import ActivityTracker

        self._lookdev.activity = ActivityTracker(self._lookdev.quality.wait)
        self._lookdev.auto.reset()
        self._lookdev.ceiling.reset()
        self._lookdev.scheduler.reset()
        self._lookdev.refine_clock, self._lookdev.refine_took = 0.0, None
        self._lookdev.quality_frame = None

    def _stop_quality(self) -> None:
        """The room closes: no tracker, no configuration, no timing - the Worklight has none of them (Q4)."""
        self._lookdev.activity = None
        self._lookdev.quality_frame = None
        if self.viewport is not None:
            self.viewport.set_lookdev_config(None, reachable=())
            self.viewport.lookdev_timing = False

    def _push_lookdev_effects(self, state) -> None:
        """The room's effects and studio for the next compile (AD-039) and every configuration the quality manager can
        reach with them (AD-040 §5: `prepare_lookdev` compiles the union)."""
        from viewport.lookdev_quality import reachable

        viewport = self.viewport
        viewport.set_lookdev_effects(state.effects, state.studio)
        q = self._lookdev.quality
        viewport.set_lookdev_reachable(reachable(q.tier, state.effects, viewport.lookdev_features(), q.refine,
                                                 q.idle_tier, q.drag_updates))

    def _quality_held(self) -> bool:
        """AD-040 §3.2: something holds the room Interactive although a tick left the frame unchanged - an interaction
        session, a gesture, a paint stroke, a held viewport button (a slow orbit), a held material control."""
        return (self.interaction.session is not None or self._gesture is not None or self._paint_room.stroking
                or self._weight_room.stroking or self.pointer.active or bool(self._lookdev.preview))

    def _quality_step(self, dt: float) -> None:
        """AD-040 §3.2 / §4: once per tick while the room shows LookDev, after the refreshes and `Viewport.sync` (the
        signature sees this tick's mesh state): the GPU times that arrived feed Auto (Interactive frames only, Q8) or the
        idle ceiling; the tracker advances on the frame signature; the configuration for the next frame is resolved.
        AD-040 §15.3 (LD-3b Stage 2): with refinement the tracker counts the samples the viewport accumulated, the
        scheduler says when the next one is due (the Refine times feed it), and the crossfade runs from the tick that
        entered Refine."""
        from viewport.lookdev_quality import CONVERGED, INTERACTIVE, REFINE, crossfade, resolve

        viewport, room, q = self.viewport, self._lookdev, self._lookdev.quality
        if room.activity is None:
            self._start_quality()
        room.quality_clock += max(0.0, float(dt))
        viewport.lookdev_timing = True
        for tag, ms in viewport.take_lookdev_gpu_times():
            if not isinstance(tag, tuple):
                continue  # a frame drawn without the room's configuration
            state, tier, refine = tag
            if state == INTERACTIVE and q.tier == "auto":
                room.auto.feed(ms, tier, room.quality_clock)
            elif state in (REFINE, CONVERGED) and refine and q.refine:
                room.ceiling.feed(ms)
                room.scheduler.feed(ms)
        if q.tier == "auto" and room.auto.available and viewport.lookdev_timer_available() is False:
            room.auto.unavailable()  # AD-040 §4.1: Auto holds Mittel
        tier = self._quality_tier()
        features = viewport.lookdev_features()
        signature = viewport.lookdev_signature((self.viewport_width, self.viewport_height), self._quality_key())
        idle = resolve(tier, room.studio.effects, features, q.refine, REFINE, q.idle_tier, room.ceiling.drops,
                       q.drag_updates)
        done = viewport.lookdev_samples() if idle.samples > 1 else None
        room.activity.samples = idle.samples if done is not None else 1
        was_idle = room.activity.idle
        state = room.activity.step(signature, self._quality_held(), dt, done)
        config = resolve(tier, room.studio.effects, features, q.refine, state, q.idle_tier, room.ceiling.drops,
                         q.drag_updates)
        if not room.activity.idle:
            room.refine_clock, room.refine_took = 0.0, None
            room.scheduler.restart()
        elif was_idle:
            room.refine_clock += max(0.0, float(dt))
        if state == CONVERGED and room.refine_took is None:
            room.refine_took = room.refine_clock
        elif state == REFINE:
            room.refine_took = None
        sample = state == REFINE and config.samples > 1 and room.scheduler.due(room.quality_clock)
        room.quality_frame = (state, tier)
        # AD-040 §15.2: the signature as the key turns the stored frame on (a still room composites it); §15.3: with
        # samples, the due flag and the crossfade
        viewport.set_lookdev_config(config, tag=(state, tier, q.refine), key=signature, sample=sample,
                                    fade=crossfade(room.refine_clock) if room.activity.idle else 1.0)

    @property
    def lookdev_activity(self) -> str | None:
        """AD-040 §3.2: the room's activity state (interactive / settling / refine / converged), None while closed."""
        return self._lookdev.activity.state if self._lookdev.activity is not None else None

    def lookdev_quality_status(self) -> str:
        """AD-040 §8.1: the block's status line („Interaktiv – Mittel (Auto: 14 ms > 12 ms)“, „Ruhe – Maximal“)."""
        from viewport.lookdev_quality import INTERACTIVE, accumulation_available, status_line

        q, room = self._lookdev.quality, self._lookdev
        state = room.activity.state if room.activity is not None else INTERACTIVE
        config = self.viewport.lookdev_config if self.viewport is not None else None
        progress = None
        samples = self.viewport.lookdev_samples() if self.viewport is not None else None
        if room.activity is not None and config is not None and config.samples > 1 and samples is not None:
            took = room.refine_took if room.refine_took is not None else room.refine_clock
            progress = (samples, config.samples, took)  # the samples in the mean the room shows
        features = self.viewport.lookdev_features() if self.viewport is not None else None
        return status_line(state, self._quality_tier(), room.auto if q.tier == "auto" else None, q.refine,
                           q.idle_tier, room.ceiling, progress, accumulation_available(features))

    def lookdev_effect_tiers(self) -> dict:
        """AD-040 §8.1: per effect held back by the configuration in force, where it is drawn („aktiv in: Hoch, Maximal“
        / „in Ruhe“) - an effect not held back has no entry."""
        from viewport.lookdev_quality import held_back

        viewport = self.viewport
        config = viewport.lookdev_config if viewport is not None and self._lookdev.open else None
        if config is None:
            return {}
        q = self._lookdev.quality
        features = viewport.lookdev_features()
        return held_back(config, self._lookdev.studio.effects, features, q.tier, q.refine, q.idle_tier)

    def lookdev_effect_reasons(self) -> dict:
        """Why each P3 effect is greyed in the panel (None = available): a feature this context lacks, or the effect
        it needs being off (`lookdev_optics.effect_reasons`)."""
        from viewport.lookdev_optics import effect_reasons

        features = self.viewport.lookdev_features() if self.viewport is not None else None
        return effect_reasons(self._lookdev.studio.effects, features)

    def lookdev_material_targets(self) -> list:
        """The objects a material change applies to: the selected objects in mode `4` (eyes and References left out -
        an eye keeps its own panel), else the edit object."""
        from core import ObjectState

        scene = self.scene
        chosen = [scene.objects[oid] for oid in sorted(self._objects.highlighted(), key=int) if oid in scene.objects]
        if not chosen:
            chosen = [scene.edit_object]
        return [obj for obj in chosen
                if obj.eye is None and obj.state is not ObjectState.REFERENCE and obj.state is not ObjectState.GROUP]

    def set_lookdev_wire(self, on: bool) -> bool:
        """The wire overlay inside the room (the panel's "Wire"); closing the room restores the value from before."""
        if bool(on) == self.display.wireframe_overlay:
            return False
        self.display.set_wireframe_overlay(bool(on))
        self._apply_display()
        return True

    def lookdev_eye_selected(self) -> bool:
        """An eye is among the selected objects (the panel says its values stay in the panel "Auge")."""
        objects = self.scene.objects
        return any(objects[oid].eye is not None for oid in self._objects.highlighted() if oid in objects)

    def frame_lookdev(self, yaw_degrees: float, pitch_degrees: float) -> None:
        """The room's framing (Front / ¾ / Profil): the edit object framed, seen from `yaw` / `pitch`. View only."""
        import math

        if self.viewport is None:
            return
        if self._likeness.view is not None:  # AD-042 §5.5: the likeness camera is the framing
            self._set_status(CAMERA_VIEW_FRAMING)
            return
        self.frame_scene()
        self._leave_view()
        self.camera.set_view(math.radians(yaw_degrees), math.radians(pitch_degrees))
        self.camera.camera_revision += 1

    def _lookdev_material_refusal(self) -> str | None:
        owner = self.interaction_owner
        if owner is not None:
            return f"LookDev material: not while the {owner} interaction runs"
        return None

    def _lookdev_material_targets_or_status(self) -> list | None:
        refusal = self._lookdev_material_refusal()
        if refusal is not None:
            self._set_status(refusal)
            return None
        targets = self.lookdev_material_targets()
        if not targets:
            self._set_status("LookDev material: no object (eyes keep the panel Auge)")
            return None
        return targets

    # AD-039 §9 (S6): the panel's „Bereich“ - „Ganzes Objekt“ (None: `SceneObject.look`) or a face region of the targets
    # (its entry in `SceneObject.look_regions`). The material controls edit the area; the maps stay the object's.

    @property
    def lookdev_area(self) -> str | None:
        return self._lookdev.area

    def lookdev_area_choices(self) -> list[tuple[str, bool, bool]]:
        """The regions the „Bereich“ offers for the material targets: `(name, has an entry, missing)` - the targets'
        mesh regions in their order, then entries whose region no target's mesh has any more (missing: kept, not
        drawn)."""
        room = self._lookdev
        targets = self.lookdev_material_targets()
        names: list[str] = []
        for obj in targets:
            regions = obj.mesh.face_regions
            names += [r.name for r in (regions.regions if regions is not None else ()) if r.name not in names]
        for obj in targets:
            names += [entry.region for entry in obj.look_regions if entry.region not in names]
        return [(name, any(room.region_entry(obj, name) is not None for obj in targets),
                 not any(room.has_region(obj, name) for obj in targets)) for name in names]

    def set_lookdev_area(self, name: str | None) -> bool:
        """The „Bereich“ the material controls edit: None = „Ganzes Objekt“, else a region the targets have (or had:
        an entry of a missing region). View state, no Undo; a held preview ends. True = changed."""
        room = self._lookdev
        if name is not None and name not in [choice[0] for choice in self.lookdev_area_choices()]:
            self._set_status(f"LookDev Bereich: keine Region {name!r} an der Auswahl")
            return False
        if name == room.area:
            return False
        self.end_lookdev_material_preview()
        room.area = name
        self._objects.sync_views()
        self._set_status("LookDev Bereich: Ganzes Objekt" if name is None else f"LookDev Bereich: Region {name!r}")
        return True

    def _lookdev_area_targets_or_status(self) -> list | None:
        """The material targets of the current area: every target for „Ganzes Objekt“, else those whose mesh has the
        region or that have its entry (None + status line when none)."""
        targets = self._lookdev_material_targets_or_status()
        area = self._lookdev.area
        if targets is None or area is None:
            return targets
        room = self._lookdev
        targets = [obj for obj in targets if room.has_region(obj, area) or room.region_entry(obj, area) is not None]
        if not targets:
            self._set_status(f"LookDev Bereich {area!r}: keine Auswahl hat diese Region")
            return None
        return targets

    def _commit_lookdev(self, targets: list, make, label: str) -> bool:
        """One Undo step for the current area: `make(obj)` is the area's new material (None = none: the object's look
        removed, or the region's entry). A fifth region refuses the whole step with the reason."""
        from . import lookdev_material

        area = self._lookdev.area
        if area is None:
            return self._objects.commit_looks([(obj, obj.look, make(obj)) for obj in targets], label)
        changes = []
        for obj in targets:
            try:
                changes.append((obj, obj.look_regions, lookdev_material.with_region(obj.look_regions, area, make(obj))))
            except ValueError as exc:
                self._set_status(f"{exc} ({obj.name!r})")
                self._objects.sync_views()
                return False
        return self._objects.commit_looks(changes, f"{label} · {area}", field="look_regions")

    def move_lookdev_region(self, step: int) -> bool:
        """AD-039 §9: the current area's entry one place up (`step` -1: drawn under the later ones) or down (+1: over
        them) on every target that has it; one Undo step. True = changed."""
        from . import lookdev_material

        area = self._lookdev.area
        if area is None:
            self._set_status("LookDev: erst einen Bereich wählen")
            return False
        targets = self._lookdev_area_targets_or_status()
        if targets is None:
            return False
        self._lookdev.preview.clear()
        changes = [(obj, obj.look_regions, lookdev_material.moved_region(obj.look_regions, area, step))
                   for obj in targets]
        changed = self._objects.commit_looks(changes, f"LookDev Reihenfolge · {area}", field="look_regions")
        if changed:
            self._set_status(f"LookDev Bereich {area!r} {'nach oben' if step < 0 else 'nach unten'}"
                             " (bei Überlappung gewinnt der untere)")
        return changed

    def set_lookdev_material(self, name: str) -> bool:
        """Give the material targets the preset `name` (`mirai.lookdev_material`): `SceneObject.look`, one Undo step,
        saved with the scene (AD-038 §18, LD-2). AD-039 §9: in a region's „Bereich“ the region's entry (added last
        when it has none; at most four). True = changed."""
        from . import lookdev_material

        try:
            material = lookdev_material.preset(name)
        except ValueError as exc:
            self._set_status(str(exc))
            return False
        targets = self._lookdev_area_targets_or_status()
        if targets is None:
            return False
        self._lookdev.preview.clear()
        # AD-039 §10: a preset has no maps; the object's maps stay (like an eye preset keeps its images)
        area = self._lookdev.area
        changed = self._commit_lookdev(
            targets, (lambda obj: lookdev_material.keep_maps(material, obj.look)) if area is None else
            (lambda obj: material), f"LookDev {name}")
        if changed:
            where = "" if area is None else f" (Region {area!r})"
            self._set_status(f"LookDev material {name!r}{where}: {', '.join(repr(o.name) for o in targets)}")
        return changed

    def set_lookdev_map(self, kind: str, path: str | Path | None) -> bool:
        """AD-039 §10 (S7): the material targets' `kind` map ("roughness" / "normal" / "translucency") is the image at
        `path` (stored absolute, copied beside the scene on save), None removes it; one Undo step for all targets. A
        target without a look gets the Neutral fallback with the map. Refused with the reason (status line) for a
        missing file, an unknown format or an image above `look_maps.MAX_SIZE`. The maps use the object's UVs; an
        object without UVs keeps the map but draws without it. True = changed."""
        from . import look_maps, lookdev_material

        if kind not in look_maps.KINDS:
            self._set_status(f"LookDev map: one of {', '.join(look_maps.KINDS)}, not {kind!r}")
            return False
        label = look_maps.LABELS[kind]
        note = ""
        if path is not None:
            path = Path(os.path.abspath(path))
            if not path.is_file():
                self._set_status(f"LookDev {label}: {path} nicht gefunden")
                return False
            result = look_maps.check(path)
            if not result.usable:
                self._set_status(f"LookDev {label}: {path.name}: {result.problem}")
                return False
            note = f" ({result.note})" if result.note else ""
        targets = self._lookdev_material_targets_or_status()
        if targets is None:
            return False
        room = self._lookdev
        room.preview.clear()
        value = None if path is None else str(path)
        changes = [(obj, obj.look, lookdev_material.with_map(room.committed(obj), kind, value)) for obj in targets]
        changes = [(obj, before, after) for obj, before, after in changes if (before.maps if before else None)
                   != after.maps]
        changed = self._objects.commit_looks(changes, f"LookDev {label}")
        if changed:
            names = ", ".join(repr(obj.name) for obj, _, _ in changes)
            what = "entfernt" if path is None else path.name + note
            no_uvs = [obj.name for obj, _, _ in changes if not obj.mesh.has_face_uvs()]
            self._set_status(f"LookDev {label} {what}: {names}"
                             + (f" - ohne UVs nicht sichtbar: {', '.join(no_uvs)}" if no_uvs else ""))
        return changed

    def _lookdev_values(self, targets: list, changes: dict) -> dict | None:
        """`{oid: material}` of the targets' committed materials with `changes` (None + status line = refused)."""
        from .lookdev_material import with_values

        room = self._lookdev
        try:
            return {obj.id: with_values(room.committed_area(obj, room.area), **changes) for obj in targets}
        except (TypeError, ValueError) as exc:
            self._set_status(f"LookDev material: {exc}")
            return None

    def set_lookdev_material_values(self, **changes) -> bool:
        """Change values of the targets' material (`base_color`, `albedo_source`, `roughness`, `specular`, `wrap`,
        `backscatter`, `backscatter_color`; AD-039 §10 the normal map's `normal_strength` and `normal_green_down`, on
        targets that have maps); the preset name stays, marked "angepasst" (not for the map values). One Undo step (a
        slider's release); a held preview ends. AD-039 §9: in a region's „Bereich“ its entry (created from what the region
        shows). True = changed."""
        targets = self._lookdev_area_targets_or_status()
        if targets is None:
            self.end_lookdev_material_preview()
            return False
        updated = self._lookdev_values(targets, changes)
        self._lookdev.preview.clear()
        if updated is None:
            self._objects.sync_views()
            return False
        changed = self._commit_lookdev(targets, lambda obj: updated[obj.id], "LookDev material")
        if not changed:
            self._objects.sync_views()  # the preview (if any) is gone: the committed values again
        return changed

    def preview_lookdev_material_values(self, **changes) -> bool:
        """A held slider or colour picker (AD-038 §7 / §18): the targets drawn with `changes`, nothing in the document
        changes, no Undo step - until `set_lookdev_material_values` (the release) or `end_lookdev_material_preview`.
        True = the drawing changed."""
        if self._lookdev_material_refusal() is not None:
            return False
        targets = self.lookdev_material_targets()
        area, room = self._lookdev.area, self._lookdev
        if area is not None:
            targets = [obj for obj in targets if room.has_region(obj, area) or room.region_entry(obj, area) is not None]
        if not targets:
            return False
        updated = self._lookdev_values(targets, changes)
        if updated is None:
            return False
        preview = self._lookdev.preview
        if all(preview.get(oid) == m for oid, m in updated.items()) and len(preview) == len(updated):
            return False
        preview.clear()
        preview.update(updated)
        self._objects.sync_views()
        return True

    def end_lookdev_material_preview(self) -> bool:
        """The preview ends without a step: the committed materials again. True = a preview was shown."""
        if not self._lookdev.preview:
            return False
        self._lookdev.preview.clear()
        self._objects.sync_views()
        return True

    def reset_lookdev_material(self) -> bool:
        """"Zurücksetzen": the targets lose their look (`SceneObject.look = None`) and draw the Neutral fallback again;
        one Undo step. AD-039 §9: in a region's „Bereich“ the region loses its entry (it draws the object's material
        again); the other regions' entries stay either way. True = changed."""
        targets = self._lookdev_area_targets_or_status()
        if targets is None:
            return False
        self._lookdev.preview.clear()
        area = self._lookdev.area
        changed = self._commit_lookdev(targets, lambda obj: None, "LookDev reset")
        if changed:
            names = ", ".join(repr(o.name) for o in targets)
            self._set_status(f"LookDev material: {names} Neutral (kein Material)" if area is None
                             else f"LookDev Region {area!r}: {names} wieder mit dem Material des Objekts")
        return changed

    def lookdev_image_path(self) -> Path:
        """Where "Bild speichern" writes: `<scene stem>_lookdev/<stem>_<date-time>.png` beside the scene file, else
        `lookdev_images/` in the repository (gitignored); a number is added when the name exists."""
        stem = "lookdev" if self.scene_path is None else texture_files.scene_stem(self.scene_path)
        folder = LOOKDEV_IMAGE_DIR if self.scene_path is None else self.scene_path.parent / f"{stem}_lookdev"
        name = f"{stem}_{time.strftime('%Y%m%d-%H%M%S')}"
        path, n = folder / f"{name}.png", 2
        while path.exists():
            path, n = folder / f"{name}_{n}.png", n + 1
        return path

    def save_lookdev_image(self, path: str | Path | None = None) -> bool:
        """"Bild speichern" (AD-038 §18, LD-2): a PNG of the current LookDev view **without overlays** (no wire,
        gizmo, HUD or panels), at window resolution - written in the next frame (one extra render of the meshes into
        the back buffer, `glReadPixels`, then the normal frame). A screenshot of what the room shows, not a render
        export (P5). Nothing in the document changes. True = requested."""
        if not self._lookdev.open:
            self._set_status("LookDev image: only inside the LookDev room")
            return False
        if self._lookdev.preparing:
            self._set_status("LookDev image: the room is still preparing its shaders")
            return False
        viewport = self.viewport
        if viewport is None:
            self._set_status("LookDev image: no viewport")
            return False
        target = Path(os.path.abspath(path)) if path is not None else self.lookdev_image_path()
        viewport.request_capture(lambda rgba: self._write_lookdev_image(target, rgba))
        self._set_status("LookDev image: wird gespeichert …")
        return True

    def _write_lookdev_image(self, path: Path, rgba) -> None:
        from .iris_import import encode_png

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_bytes(encode_png(rgba))
            os.replace(tmp, path)
        except OSError as exc:
            self._set_status(f"LookDev image: not written ({exc})")
            return
        self._lookdev.last_image = path
        self._set_status(f"LookDev image saved: {path} ({rgba.shape[1]}×{rgba.shape[0]}) – "
                         f"{self._capture_state_text()}")

    def _capture_state_text(self) -> str:
        """AD-040 §7: what the saved image shows - the configuration in force when it was rendered („interaktiv
        (Hoch)“, „Ruhe (Maximal)“); LD-3b (§15.5) adds the refinement's progress: „Ruhe (Maximal, verfeinert 8/8)“,
        „Ruhe (Hoch, Verfeinerung 3/8)“, or „Ruhe (Maximal, ohne Verfeinerung)“ when a backdrop photo behind made the
        capture render."""
        from viewport.lookdev_quality import REFINE, CONVERGED, TIER_LABELS

        frame = self._lookdev.quality_frame
        if frame is None:
            return "interaktiv"
        state, tier = frame
        q = self._lookdev.quality
        if state in (REFINE, CONVERGED):
            name = TIER_LABELS[q.idle_tier if q.refine else tier]
            viewport = self.viewport
            config = viewport.lookdev_config if viewport is not None else None
            if not q.refine or config is None or config.samples <= 1:
                return f"Ruhe ({name})"
            refined = viewport.capture_refined
            if refined is None:
                return f"Ruhe ({name}, ohne Verfeinerung)"
            n, total = refined
            return f"Ruhe ({name}, verfeinert {n}/{total})" if n >= total else \
                f"Ruhe ({name}, Verfeinerung {n}/{total})"
        return f"interaktiv ({TIER_LABELS[tier]})"

    def lookdev_status(self) -> str:
        studio = self._lookdev.studio
        return f"LookDev: Studio {studio.preset!r} - Material und Studio werden mit der Szene gespeichert"

    def set_paint_brush(self, **changes) -> bool:
        """Change the brush (any `BrushSettings` field; clamped). True = changed."""
        return self._paint_room.set_brush(**changes)

    def set_paint_tip(self, alpha: str | None) -> bool:
        """The brush tip (AD-037 §12, §14): None = round, else a library alpha's id (`paint_library`); switching kind sets
        its default spacing."""
        return self._paint_room.set_tip(alpha)

    # -- the brush library (AD-037 §14 Phase 4c; view state and the user's files - no Undo, nothing in the scene) -----

    @property
    def paint_library(self):
        """The alphas and brush presets (`mirai.paint.library.PaintLibrary`) - read by the picker."""
        return self._paint_room.library

    def set_paint_user_dir(self, path) -> None:
        """Where the user's alphas and presets live (`src/main.py`: `~/.mirai_bastel/paint/`; nothing is written
        elsewhere). Without one, saving and importing are refused."""
        self._paint_room.set_user_dir(path)

    @property
    def paint_preset(self):
        """The preset the brush came from (`BrushPreset`), or None."""
        return self._paint_room.preset

    @property
    def paint_brush_changed(self) -> bool:
        """The brush differs from its preset (the panel's "geändert")."""
        return self._paint_room.brush_changed

    @property
    def paint_alpha_missing(self) -> bool:
        """The tip's alpha is not in the library: the brush paints round and keeps the reference."""
        return self._paint_room.alpha_missing()

    def select_paint_preset(self, preset_id: str) -> bool:
        """Take a preset's values (colour, tool, mirror stay; the radius too with "Größe behalten")."""
        return self._paint_room.select_preset(preset_id)

    def reset_paint_preset(self) -> bool:
        """„Zurücksetzen“: the preset's values again."""
        room = self._paint_room
        return room.preset_id is not None and room.select_preset(room.preset_id)

    def save_paint_preset(self) -> bool:
        """„Speichern“: the user preset takes the brush's values (a built-in refuses: „Speichern als …“)."""
        room = self._paint_room
        if room.preset_id is None:
            self._set_status("Pinsel-Bibliothek: kein Pinsel gewählt - „Speichern als …“")
            return False
        saved = room.library_call(lambda: room.library.save_preset(room.preset_id, room.brush),
                                  lambda p: f"Pinsel „{p.name}“ gespeichert")
        return saved is not None

    def save_paint_preset_as(self, name: str, category: str = "") -> bool:
        """„Speichern als …“: a new user preset from the brush; the brush now comes from it."""
        room = self._paint_room
        saved = room.library_call(lambda: room.library.save_preset_as(name, category, room.brush),
                                  lambda p: f"Pinsel „{p.name}“ gespeichert ({p.path})")
        if saved is not None:
            room.preset_id = saved.id
        return saved is not None

    def duplicate_paint_preset(self, preset_id: str) -> bool:
        room = self._paint_room
        return room.library_call(lambda: room.library.duplicate_preset(preset_id),
                                 lambda p: f"Pinsel „{p.name}“ angelegt") is not None

    def rename_paint_preset(self, preset_id: str, name: str) -> bool:
        room = self._paint_room
        renamed = room.library_call(lambda: room.library.rename_preset(preset_id, name),
                                    lambda p: f"Pinsel heißt jetzt „{p.name}“")
        if renamed is not None and room.preset_id == preset_id:
            room.preset_id = renamed.id
        return renamed is not None

    def set_paint_preset_category(self, preset_id: str, category: str) -> bool:
        room = self._paint_room
        return room.library_call(lambda: room.library.set_preset_category(preset_id, category),
                                 lambda p: f"Pinsel „{p.name}“: Kategorie {p.category}") is not None

    def delete_paint_preset(self, preset_id: str) -> bool:
        """Delete a user preset's file; a brush that came from it keeps its values (no preset any more)."""
        room = self._paint_room
        preset = room.library.preset(preset_id)
        done = room.library_call(lambda: room.library.delete_preset(preset_id) or True,
                                 lambda _r: f"Pinsel „{preset.name if preset else preset_id}“ gelöscht")
        if done is not None and room.preset_id == preset_id:
            room.preset_id = None
        return done is not None

    def set_paint_favourite(self, item_id: str, on: bool) -> bool:
        room = self._paint_room
        return room.library_call(lambda: room.library.set_favourite(item_id, on) or True,
                                 lambda _r: "Favorit gesetzt" if on else "Favorit entfernt") is not None

    def set_paint_keep_size(self, on: bool) -> bool:
        """„Größe behalten“ (P-20): switching presets keeps the current radius."""
        room = self._paint_room
        return room.library_call(lambda: room.library.set_keep_size(on) or True,
                                 lambda _r: "Größe behalten: an" if on else "Größe behalten: aus") is not None

    def import_paint_alpha(self, draft, use: bool = True):
        """„Importieren“ (the import card's `library.ImportDraft`): the normalised alpha into the user folder (the same
        pixels already there: that alpha); `use` sets it as the tip. Returns the `AlphaEntry`, or None (status)."""
        room = self._paint_room

        def run():
            return room.library.import_alpha(draft.preview(), draft.name, draft.category)

        result = room.library_call(run, lambda r: (f"Alpha „{r[0].name}“ importiert" if r[1]
                                                    else f"Alpha schon vorhanden: „{r[0].name}“ (gleiche Pixel)"))
        if result is None:
            return None
        if use:
            message = self.status_message
            room.set_tip(result[0].id)
            self._set_status(message)  # the import's line, not the brush's
        return result[0]

    def rename_paint_alpha(self, alpha_id: str, name: str) -> bool:
        room = self._paint_room
        return room.library_call(lambda: room.library.rename_alpha(alpha_id, name),
                                 lambda e: f"Alpha heißt jetzt „{e.name}“") is not None

    def set_paint_alpha_category(self, alpha_id: str, category: str) -> bool:
        room = self._paint_room
        return room.library_call(lambda: room.library.set_alpha_category(alpha_id, category),
                                 lambda e: f"Alpha „{e.name}“: Kategorie {e.category}") is not None

    def delete_paint_alpha(self, alpha_id: str) -> bool:
        """Delete a user alpha's file (a brush using it paints round and says „Alpha fehlt“)."""
        room = self._paint_room
        entry = room.library.alpha_entry(alpha_id)
        return room.library_call(lambda: room.library.delete_alpha(alpha_id) or True,
                                 lambda _r: f"Alpha „{entry.name if entry else alpha_id}“ gelöscht") is not None

    @property
    def paint_resolution(self) -> int:
        """The size of the edit object's paint (its stack's), or of the stack the first stroke will make (P-5)."""
        return self._paint_room.size()[0] if self._paint_room.obj is not None else self._paint_room.resolution

    @property
    def paint_resolutions(self) -> tuple[int, ...]:
        return PAINT_RESOLUTIONS

    def set_paint_resolution(self, size: int) -> bool:
        """The size of the stack the first stroke makes (2048² default, 1024² fast; refused once the stack exists)."""
        changed = self._paint_room.set_resolution(size)
        if changed and self.paint_room_open:
            self.paint_display.prepare(self._paint_room.obj, size, size)
            self._objects.sync_views()
            self._set_status(self.paint_room_status())
        return changed

    @property
    def paint_stroking(self) -> bool:
        return self._paint_room.stroking

    @property
    def paint_surface_text(self) -> str:
        """Which surface the room paints on and at which size ("malt auf der SubD-Fläche (Stufe 1), 2048²")."""
        return self._paint_room.surface_text()

    # -- paint layers (AD-037 Phase 3): every change one Undo step, only in the Paint Room and between strokes ----------

    @property
    def paint_active_layer(self) -> str | None:
        """The layer the room's strokes paint on (view state; None before the first stroke)."""
        return self._paint_room.active_layer()

    def set_paint_active_layer(self, name: str) -> bool:
        return self._paint_room.set_active_layer(name)

    def add_paint_layer(self) -> bool:
        """A transparent layer above the active one in the active channel (the channel's first when it has none; the
        object needs paint already - its first stroke makes it); it becomes the active one."""
        room = self._paint_room
        return room.layer_step(lambda: paint_layers_api.add(self.paint, room.obj, room.active_layer(), room.channel))

    # -- paint channels (AD-037 §15, Phase 5): view state, no Undo ---------------------------------------------------

    @property
    def paint_channel(self) -> str:
        """The channel the room's strokes paint ("color", "roughness", "specular", "relief", "translucency")."""
        return self._paint_room.channel

    def set_paint_channel(self, channel: str) -> bool:
        """The channel strokes paint. Its composite is prepared (shown by LookDev and the "Kanal" view before its first
        stroke). True = changed."""
        room = self._paint_room
        if not room.set_channel(channel):
            return False
        if room.obj is not None:
            self.paint_display.prepare(room.obj, *room.size(), channel)
            self._apply_paint_view()
        return True

    @property
    def paint_value(self) -> float | None:
        """The brush value of the active grey channel (None on colour)."""
        room = self._paint_room
        return room.values.get(room.channel)

    def set_paint_value(self, value: float) -> bool:
        return self._paint_room.set_value(value)

    @property
    def paint_view(self) -> str:
        """What the room shows: "lookdev" (LookDev opened inside it), "channel" (the active channel's composite on the
        Worklight) or "color"."""
        if self._lookdev.open and self.paint_room_open:
            return "lookdev"
        return "channel" if self._paint_room.channel_view else "color"

    def set_paint_view(self, view: str) -> bool:
        """The room's view (`paint_view`); "lookdev" opens the LookDev room inside the Paint Room (both panels, the
        brush keeps painting), the others close it. View state only. True = the view is `view` now."""
        if view not in ("color", "channel", "lookdev"):
            raise ValueError(f"paint view one of color, channel, lookdev, got {view!r}")
        if not self.paint_room_open:
            return False
        if view == "lookdev":
            return self._lookdev.open or self.open_lookdev(keep_paint=True)
        if self._lookdev.open:
            self.close_lookdev(status=None)
        self._paint_room.channel_view = view == "channel"
        self._apply_paint_view()
        self._set_status("Paint Room: Ansicht " + ("Kanal" if view == "channel" else "Farbe"))
        return True

    def _apply_paint_view(self) -> None:
        room = self._paint_room
        if room.obj is None:
            return
        views = self.paint_display.view_channel
        if room.channel_view and room.channel != "color":
            views[id(room.obj)] = room.channel
        else:
            views.pop(id(room.obj), None)
        self._objects.sync_views()

    def delete_paint_layer(self, name: str) -> bool:
        room = self._paint_room
        stack = room.obj.paint if room.obj is not None else None
        below = None
        if stack is not None:
            names = [layer.name for layer in stack.channel_layers(room.channel)]
            if name in names and len(names) > 1:
                i = names.index(name)
                below = names[i - 1] if i > 0 else names[1]
        return room.layer_step(lambda: paint_layers_api.delete(self.paint, room.obj, name), below)

    def rename_paint_layer(self, name: str, new: str) -> bool:
        room = self._paint_room
        return room.layer_step(lambda: paint_layers_api.rename(self.paint, room.obj, name, new), new.strip())

    def move_paint_layer(self, name: str, step: int) -> bool:
        """One place up (`step` > 0) or down."""
        room = self._paint_room
        return room.layer_step(lambda: paint_layers_api.move(room.obj, name, step))

    def set_paint_layer(self, name: str, **values) -> bool:
        """A layer's `opacity`, `visible` or `blend` (one Undo step; ends a running `preview_paint_layer`)."""
        return self._paint_room.set_layer_values(name, **values)

    def preview_paint_layer(self, name: str, **values) -> bool:
        """A held slider: the layer drawn with `values`, no Undo step until `set_paint_layer` or `end_paint_layer_preview`."""
        return self._paint_room.preview_layer(name, **values)

    def end_paint_layer_preview(self) -> bool:
        return self._paint_room.end_preview()

    def merge_paint_layer_down(self, name: str) -> bool:
        """The layer into the one beneath it (both shown, the same blend); the composite stays the same."""
        room = self._paint_room
        stack = room.obj.paint if room.obj is not None else None
        below = None
        if stack is not None:
            names = [layer.name for layer in stack.channel_layers(room.channel)]
            if name in names and names.index(name) > 0:
                below = names[names.index(name) - 1]
        return room.layer_step(lambda: paint_layers_api.merge_down(self.paint, room.obj, name), below)

    def clear_paint_layer(self, name: str) -> bool:
        room = self._paint_room
        return room.layer_step(lambda: paint_layers_api.clear(self.paint, room.obj, name))

    def frame_eye(self, eye: SceneObject | None = None, frontal: bool = False) -> bool:
        """Frame one eye (the first selected one by default) close up; `frontal` also turns the camera to look into
        it along its drawn axis (the gaze included). View only. True = framed. AD-042 §5.5: refused in the camera view."""
        if self._likeness.view is not None:
            self._set_status("Auge rahmen: erst Kameraansicht verlassen")
            return False
        if eye is None:
            eyes = self._objects.eye_targets("Frame eye")
            if eyes is None:
                return False
            eye = eyes[0]
        center, radius = mesh_center_and_radius(eye.mesh)
        center, radius = object_space.world_center_and_radius(self._objects.placed(eye), center, radius)
        cam = self.camera
        if frontal:
            matrix = self._objects.drawn_matrix(eye)
            axis = (matrix[8], matrix[9], matrix[10])
            length = math.sqrt(sum(c * c for c in axis))
            if length > 0.0:
                x, y, z = (c / length for c in axis)
                cam.set_view(math.atan2(x, z), math.asin(max(-1.0, min(1.0, y))), ortho=False)
        cam.frame_on_bounds(center, radius, margin=2.0)  # room for the Eye Lab window beside it
        self.restore_camera_state()
        return True

    def set_eye_gaze(self, **changes) -> bool:
        """Where every eye looks (`mirai.eye_gaze`, view state: not saved, no Undo step): any of `mode` ("rest" /
        "camera" / "mouse" / "target"), `focus` (eye radii) and `target` (a world point). Switching to "target" without
        a point freezes the point the eyes look at now; a new focus in "target" keeps the direction. An invalid value
        is refused with the reason; True = it changed. An animated gaze pauses playback (AD-046 D2)."""
        from .eye_gaze import GazeState, pad_angles, pad_target

        for channel in gaze_channels():
            self._animation.manual_edit(channel)
        current = self.display.eye_gaze
        wanted = {"mode": current.mode, "focus": current.focus, "target": current.target, **changes}
        frame = self._objects.gaze_frame()
        if wanted["mode"] == "target" and "target" not in changes and (current.mode != "target" or current.target is None):
            wanted["target"] = self._objects.gaze_drawn or (
                None if frame is None else pad_target(frame, 0.0, 0.0, wanted["focus"]))
        elif "focus" in changes and "target" not in changes and wanted["target"] is not None and frame is not None:
            angles = pad_angles(frame, wanted["target"])
            if angles is not None:
                try:
                    wanted["target"] = pad_target(frame, *angles, float(wanted["focus"]))
                except (TypeError, ValueError):
                    pass  # GazeState refuses the focus below
        try:
            gaze = GazeState(**wanted)
        except (TypeError, ValueError) as exc:
            self._set_status(f"Eye gaze: {exc}")
            return False
        if gaze == current:
            return False
        self.display.eye_gaze = gaze
        if gaze.mode != current.mode or gaze.focus != current.focus:
            self._set_status(f"Eye gaze: {gaze.mode}, focus {gaze.focus:.3g} eye radii")
        self._objects.gaze_changed()  # AD-036: in a pose the gaze drives the eye bones
        return True

    def set_eye_gaze_angles(self, yaw: float, pitch: float) -> bool:
        """The gaze pad: every eye looks at the point `yaw` degrees right / `pitch` up (as seen facing the eyes) of
        their mean rest direction, `focus` eye radii away; mode "target". Refused without an eye in the scene."""
        from .eye_gaze import pad_target

        frame = self._objects.gaze_frame()
        if frame is None:
            self._set_status("Eye gaze: no eye in the scene")
            return False
        return self.set_eye_gaze(mode="target", target=pad_target(frame, yaw, pitch, self.display.eye_gaze.focus))

    def eye_gaze_angles(self) -> tuple[float, float] | None:
        """(yaw, pitch) in degrees of the point the eyes look at now, as the gaze pad shows it; None in mode "rest" or
        without eyes."""
        from .eye_gaze import pad_angles

        target = self._objects.gaze_drawn
        frame = self._objects.gaze_frame()
        return None if target is None or frame is None else pad_angles(frame, target)

    def set_eye_iris_image(self, path: str | Path | None) -> bool:
        """The iris image of every selected eye (AD-033 §4.1: the object's texture, AD-026), one Undo step. A JSON beside
        the image with the same name (the eye lab's `iris_custom.json` format: `pupil`, `limbus`, optional
        `hold_outer_color`) sets the radial fit in the same step; without one the fit is cleared (planar). None removes
        the image. True = something changed."""
        return self._objects.set_eye_iris_image(None if path is None else Path(path))

    def set_eye_sclera_image(self, path: str | Path | None) -> bool:
        """AD-035 M1 (Manu 2026-11-17): the sclera's colour map of every selected eye (`EyeSpec.sclera_texture`; the
        front-disc layout, `mirai.sclera_map`), one Undo step; assign, replace (another image) and remove (None) alike.
        Refused with the reason for a missing file, an unknown format or an image above 2048². True = an eye changed."""
        return self._objects.set_eye_sclera_image(None if path is None else Path(path))

    def import_eye_iris(self, source: str | Path, landmarks, kind: str = "photo", correct: bool = True,
                        keep_alpha: bool = False, hold_outer_color: bool = True) -> bool:
        """Eye LookDev phase 5 (Manu 2026-11-16): import an iris image for every selected eye (`mirai.iris_import`).
        `kind` "photo" (a frontal photo; `correct` bakes the exact inverse of the cornea's refraction for the first
        selected eye's anatomy) or "flat" (flat / unrefracted / painted); `landmarks` the pupil and iris circles in the
        source's pixels. The copy - the height in its alpha (`eye_optics.iris_height`, or the source's own alpha with
        `keep_alpha`) - is written under its content name into the scene's `<stem>_textures/`, or into `eye_import/`
        while the scene has no file (`Application.save_scene_file` copies it beside the scene). One Undo step: the
        texture, the fit and the relief's source "alpha". Nothing runs at draw time. True = imported."""
        from . import iris_import
        from .eye_object import IRIS_PREFIX

        label = "Iris import"
        eyes = self._objects.eye_targets(label)
        if eyes is None:
            return False
        source = Path(source)
        try:
            rgba = iris_import.read_rgba(source)
            result = iris_import.build_copy(rgba, landmarks, kind, eyes[0].eye, correct=correct,
                                            keep_alpha=keep_alpha, hold_outer_color=hold_outer_color,
                                            refraction=self.display.eye_refraction)
            png = iris_import.encode_png(result.rgba)
            directory = (EYE_IMPORT_DIR if self.scene_path is None
                         else texture_files.scene_texture_dir(self.scene_path))
            path = texture_files.store(png, directory, texture_files.hashed_name(f"{source.stem}_iris", png, ".png"))
        except (OSError, ValueError) as exc:
            self._set_status(f"{label}: {source.name}: {exc}")
            return False
        changes = {"fit_pupil": result.fit_pupil, "fit_limbus": result.fit_limbus,
                   "hold_outer_color": result.hold_outer_color, IRIS_PREFIX + "relief_source": "alpha"}
        if not self._objects.apply_iris_image(eyes, str(path), changes, label):
            return False
        error = iris_import.frontal_error(result, landmarks, kind, eyes[0].eye, correct, self.display.eye_refraction)
        notes = [f"landmark error {100 * error:.1f} %"]
        if result.note:
            notes.append(result.note)
        self._set_status(f"{label}: {path.name} ({'; '.join(notes)})")
        return True

    def select_objects(self, object_ids) -> bool:
        """Outliner click (AD-030): the object selection becomes exactly `object_ids` (mode `4` only; hidden and
        unknown ids are left out). True = it changed. See `ObjectController.select_objects`."""
        return self._objects.select_objects(object_ids)

    def set_objects_hidden(self, object_ids, hidden: bool) -> bool:
        """Outliner eye (AD-030): hide or show these objects by id, one Undo step. The edit object and its groups
        stay visible. See `ObjectController.set_hidden`."""
        return self._objects.set_hidden(object_ids, hidden)

    def rename_object(self, object_id, name: str) -> bool:
        """Outliner rename (AD-030): one Undo step; a taken name gets a `.001` suffix. See `ObjectController.rename`."""
        return self._objects.rename(object_id, name)

    def rename_bone(self, bone_id, name: str) -> bool:
        """Outliner rename of a bone by id (AD-030); bone names are unique, a taken one is refused."""
        return self._skeleton.rename_bone(name, bone=bone_id)

    def select_bone(self, bone_id) -> bool:
        """Outliner / Bone panel click on a bone: it becomes the current bone (the weight view follows it)."""
        changed = self._skeleton.select(bone_id)
        if changed:
            self._weight_view_follow()
        return changed

    def set_bones_hidden(self, bone_ids, hidden: bool) -> bool:
        """Outliner eye on bones (view state: no Undo step, not saved). See `SkeletonController.set_hidden`."""
        return self._skeleton.set_hidden(bone_ids, hidden)

    # -- Bone tool 01 (2026-11-17, `controllers.bone_chain`, AD-028 addendum; the panel's entries, no keys) -----

    def start_bone_chain(self, root: bool = False) -> bool:
        """Starts the chain tool: clicks place bones (head, then a tail per click; each bone one Undo step), Esc or
        `end_bone_chain` ends it. The first bone is a child of the current bone, or a root with `root`. See
        `SkeletonController.begin_chain` for the refusals."""
        return self._skeleton.begin_chain(root)

    def end_bone_chain(self) -> bool:
        """Ends a running chain (as Esc). True = a chain ended."""
        return self._skeleton.end_chain()

    @property
    def bone_chain_active(self) -> bool:
        return self._skeleton.chain is not None

    @property
    def bone_chain_blocker(self) -> str | None:
        """Why the chain tool cannot start now (None = it can); pure, for the panel."""
        return self._skeleton.chain_blocker()

    @property
    def bone_edit_blocker(self) -> str | None:
        """Why a bone cannot be edited now (None = it can; posed, or an interaction runs); pure, for the panel."""
        return self._skeleton.edit_blocker()

    @property
    def bone_chain_snap(self) -> bool:
        """The chain tool snaps to object pivots and bone heads / tails (view state, not saved; default on)."""
        return self._skeleton.chain_snap

    @bone_chain_snap.setter
    def bone_chain_snap(self, on: bool) -> None:
        self._skeleton.chain_snap = bool(on)

    @property
    def bone_chain_axis(self) -> str:
        """The chain tool's constraint for the tip (Bone tool 02, `PROVISIONAL`): "free", "x" / "y" / "z" (the world axis
        through the head) or "object" (the axis of the selected object - or of the object the head sits on - through its
        pivot, along its local +Z: an eye's gaze axis). View state, not saved; the panel's switch, no key."""
        return self._skeleton.chain_axis

    @bone_chain_axis.setter
    def bone_chain_axis(self, mode: str) -> None:
        self._skeleton.set_chain_axis(mode)

    @property
    def bone_axis_object_name(self) -> str | None:
        """The object the "object axis" would use now (the selected one, else the one whose pivot the chain's head sits
        on), None = none; pure, for the panel."""
        chain = self._skeleton.chain
        obj = self._skeleton.axis_object(None if chain is None else chain.anchor)
        return None if obj is None else obj.name

    @property
    def bone_align_blocker(self) -> str | None:
        """Why the current bone cannot be aligned to the selected object's axis now (None = it can); pure, for the panel."""
        return self._skeleton.align_blocker()

    def align_bone_to_object_axis(self, bone_id=None, object_id=None) -> bool:
        """Aligns a bone (default: the current one) with the axis of an object (default: the one selected): direction =
        the object's local +Z (an eye's gaze axis), head, length and roll stay; one Undo step; at rest only. See
        `SkeletonController.align_bone_to_axis`."""
        obj = None
        if object_id is not None:
            obj = self.scene.objects.get(object_id)
            if obj is None:
                return False
        return self._skeleton.align_bone_to_axis(bone_id, obj)

    def edit_bone(self, bone_id, **fields) -> bool:
        """Edit a bone at rest: `name`, `parent` (a BoneId or None), `head` / `tail` (world positions), `roll`
        (radians); one Undo step; refused while posed. Weights stay (keyed by BoneId). See `SkeletonController.edit_bone`."""
        return self._skeleton.edit_bone(bone_id, **fields)

    def delete_bone(self, bone_id=None) -> bool:
        """Delete a bone (default: the current one) like `BONE_DELETE`: its weights go to its parent, one Undo step."""
        return self._skeleton.delete_bone(bone_id)

    # -- AD-041 §6 (slice 4): L/R bone pairs, "Knochen spiegeln", "Gewichte spiegeln (L → R)" ------------------------

    def mirror_bones(self, bone_id=None) -> bool:
        """"Knochen spiegeln" (AD-041 W-8): the bone (default: the current one) and its descendants mirrored across the edit
        mesh's symmetry plane (the world YZ plane without one) - new partners (`Wange_Links` -> `Wange_Rechts`), an existing
        partner updated; one Undo step, no weights written, at rest only. See `SkeletonController.mirror_bones`."""
        return self._skeleton.mirror_bones(bone_id)

    @property
    def bone_mirror_blocker(self) -> str | None:
        """Why "Knochen spiegeln" cannot run now for the current bone (None = it can); pure, for the panel."""
        return self._skeleton.mirror_blocker()

    @property
    def bone_pair_text(self) -> str | None:
        """The current bone's L/R pair status in words ("Paar: 'Lid_Oben_Rechts'", "liegt auf der Symmetrie-Ebene", or why
        it has no partner); None without a bone. Derived, no state."""
        return self._skeleton.pair_text()

    def mirror_weights_value(self, all_pairs: bool = False) -> bool:
        """"Gewichte spiegeln (L → R)" (AD-041 §6): the right-token bone of the current bone's pair (every pair with
        `all_pairs`) becomes the mirror image of the left-token bone over the whole edit mesh; one Undo step. See
        `SkeletonController.mirror_weights`."""
        return self._skeleton.mirror_weights(None, all_pairs)

    def weights_mirror_blocker(self, all_pairs: bool = False) -> str | None:
        """Why "Gewichte spiegeln (L → R)" cannot run now (None = it can); pure, for the panels."""
        return self._skeleton.weights_mirror_blocker(None, all_pairs)

    # -- AD-043 slice 2: lid controls (no keys; the panel is slice 3) ------------------------------------------------

    def set_lid_value(self, slot, percent, quiet: bool = False) -> bool:
        """A lid slider (AD-043 §4.1): `lid_controls.BLINK` („Blinzeln“, both eyes) or `(eye BoneId, "blink" | "upper" |
        "lower")` to whole percent in −100…100 (clamped). View state: no Undo step, saved with the scene's view; refused
        during an interaction. `quiet`: no status line (the panel's slider while dragged). An animated slider pauses
        playback (AD-046 D2); the next frame change re-evaluates it."""
        try:
            self._animation.manual_edit(lid_channel(slot))
        except ValueError:
            pass  # the setter refuses the slot with the reason
        return self._skeleton.set_lid_value(slot, percent, quiet)

    def lid_value(self, slot) -> int:
        """A lid slider's value in whole percent."""
        return self._skeleton.lid_values.get(slot)

    @property
    def lid_values(self):
        """All lid slider values (`lid_controls.LidValues`, immutable)."""
        return self._skeleton.lid_values

    def lid_state(self):
        """What the „Lider“ panel reads (`lid_controls.LidState`): the sliders, each control's bones, captured angles,
        fractions, the lid bones whose user channel is not the identity (review condition B) and heads off the eye."""
        return self._skeleton.lid_state()

    def assign_lid_bones(self, eye, upper=None, lower=None) -> bool:
        """„Lider einrichten“ (AD-043 §3.4): the eye bone's upper / lower lid bone (None = none); one Undo step. Refused
        for a lid bone whose head is not at the eye bone's head. See `SkeletonController.assign_lid_bones`."""
        return self._skeleton.assign_lid_bones(eye, upper, lower)

    def clear_lid_control(self, eye) -> bool:
        """The eye bone's lid control removed; one Undo step."""
        return self._skeleton.clear_lid_control(eye)

    def capture_lid_closed(self, eye) -> bool:
        """„Geschlossen übernehmen“ (AD-043 §4.5): the lid bones' manual rotations become the closed pose; the picture
        stays (`Blinzeln <Seite>` = 100 %). One Undo step that also restores the manual rotations and the sliders."""
        return self._skeleton.capture_lid_closed(eye)

    def lid_capture_blocker(self, eye) -> str | None:
        """Why „Geschlossen übernehmen“ cannot run for `eye` now (None = it can); pure, for the panel."""
        return self._skeleton.capture_blocker(eye)

    def mirror_lid_control(self, eye) -> bool:
        """„Rechts aus Links“ (AD-043 §6): the eye's control mirrored to its partner eye (AD-041 pairs); one Undo step."""
        return self._skeleton.mirror_lid_control(eye)

    def lid_mirror_blocker(self, eye) -> str | None:
        """Why „Rechts aus Links“ cannot run for `eye` now (None = it can); pure, for the panel."""
        return self._skeleton.mirror_lid_blocker(eye)

    # -- AD-043 slice 3: what the „Lider“ panel needs beyond slice 2 ---------------------------------------------------

    def reset_bone_pose(self, bone) -> bool:
        """„Handdrehung aktiv“ → reset (AD-043 §10, review condition B): `bone`'s user channel back to rest ("Reset bone"
        for that bone; the current bone stays). View state, no Undo step; refused during an interaction."""
        return self._skeleton.reset_bone(bone)

    def lid_eye_weight_counts(self) -> dict:
        """`{eye BoneId: ((object name, points), ...)}` for each lid control: per weighted mesh the points with a weight
        share on the eye bone (AD-043 §10 / §11: lid points belong to their lid bone only; the panel warns with the count,
        it fixes nothing). Cached."""
        return self._skeleton.eye_weight_counts()

    # -- AD-044 slice 2: jaw controls (no keys; the panel is slice 3) ------------------------------------------------

    def set_jaw_value(self, bone, percent, quiet: bool = False) -> bool:
        """„Öffnen“ (AD-044 §4.1) of the jaw control on `bone` to whole percent in 0…100 (clamped). View state: no Undo
        step, saved with the scene's view; refused during an interaction. `quiet`: no status line (the panel's slider
        while dragged). An animated jaw pauses playback (AD-046 D2); the next frame change re-evaluates it."""
        if isinstance(bone, int) and not isinstance(bone, bool):
            self._animation.manual_edit(jaw_channel(bone))
        return self._skeleton.set_jaw_value(bone, percent, quiet)

    def jaw_value(self, bone) -> int:
        """„Öffnen“ of the jaw control on `bone` in whole percent."""
        return self._skeleton.jaw_values.get(bone)

    @property
    def jaw_values(self):
        """All „Öffnen“ values (`jaw_controls.JawValues`, immutable)."""
        return self._skeleton.jaw_values

    def jaw_state(self):
        """What the „Kiefer“ panel reads (`jaw_controls.JawState`): per control the bone, „Öffnen“, the captured angle
        and slide, the stored and the shown curve, „Handdrehung aktiv“ (AD-043 condition B) and off the symmetry plane."""
        return self._skeleton.jaw_state()

    def assign_jaw_bone(self, bone) -> bool:
        """„Kiefer einrichten“ (AD-044 §4.5): `bone` becomes a jaw (no open pose yet); one Undo step. Refused for a bone
        an eye links to and for an eye / lid bone of a lid control."""
        return self._skeleton.assign_jaw_bone(bone)

    def clear_jaw_control(self, bone) -> bool:
        """„Entfernen“: the jaw control on `bone` removed; one Undo step."""
        return self._skeleton.clear_jaw_control(bone)

    def capture_jaw_open(self, bone) -> bool:
        """„Offen übernehmen“ (AD-044 §4.5): the jaw bone's manual rotation and slide become the open pose (symmetrized on
        the symmetry plane, §6); the picture stays („Öffnen“ = 100 %). One Undo step that also restores the manual
        channel and the value (bake semantics)."""
        return self._skeleton.capture_jaw_open(bone)

    def jaw_capture_blocker(self, bone) -> str | None:
        """Why „Offen übernehmen“ cannot run for `bone` now (None = it can); pure, for the panel."""
        return self._skeleton.jaw_capture_blocker(bone)

    def set_jaw_curve(self, bone, k) -> bool:
        """„Gleit-Verlauf“ (AD-044 §4.2): `k` in [0, 1] of the jaw control on `bone`; one Undo step, ends a preview."""
        return self._skeleton.set_jaw_curve(bone, k)

    def preview_jaw_curve(self, bone, k) -> bool:
        """The curve shown while the panel's slider is dragged (view only, not saved); `k` None ends the preview."""
        return self._skeleton.preview_jaw_curve(bone, k)

    # -- AD-046 §12: animation (keys on control values; names PROVISIONAL) -----------------------------------------

    @property
    def animation_frame(self) -> int:
        """The current frame (view state, saved under `"view"."animation"`)."""
        return self._animation.frame

    @property
    def animation_playing(self) -> bool:
        return self._animation.playing

    def animation_settings(self):
        """FPS, start, end and loop (`core.animation.Animation`; the defaults while the scene has no animation)."""
        return self._animation.settings()

    def set_animation_frame(self, frame) -> bool:
        """The timeline's frame (scrub, field): clamped to start…end, pauses playback, re-evaluates the curves. View
        state, no Undo step."""
        return self._animation.set_frame(frame)

    def step_animation(self, delta: int) -> bool:
        """One frame (or `delta`) forward / back; view state."""
        return self._animation.step(delta)

    def jump_animation(self, to_end: bool) -> bool:
        """To the start or the end frame; view state."""
        return self._animation.jump(to_end)

    def play_animation(self) -> bool:
        """Real-time playback with frame skipping (D8); refused while a morph target's editing view is open (D12)."""
        return self._animation.play()

    def pause_animation(self) -> bool:
        return self._animation.pause()

    def toggle_animation_play(self) -> bool:
        return self._animation.toggle_play()

    def set_animation_settings(self, **changes) -> bool:
        """`fps`, `start`, `end`, `loop` (E2): one Undo step; refused (status) for invalid values."""
        return self._animation.set_settings(**changes)

    def key_property(self, channel) -> bool:
        """The diamond: a key at the current frame with the control's current value (one Undo step)."""
        return self._animation.key_channel(channel)

    def delete_key(self, channel) -> bool:
        """Removes the key at the current frame (one Undo step); the last key removes the track (D2)."""
        return self._animation.delete_key(channel)

    def animation_key_state(self, channel) -> str:
        """`keyed` · `animated` · `modified` · `dead` · `none` (`controllers.animation`)."""
        return self._animation.key_state(channel)

    def animation_key_frames(self, channel) -> tuple:
        return self._animation.key_frames(channel)

    def animation_tracks(self) -> tuple:
        """`(channel, label, live, key frames)` per track (the timeline's ticks and its dead-track marker, D7)."""
        return self._animation.track_rows()

    def delete_animation_track(self, channel) -> bool:
        """A whole track removed (one Undo step); the only way a dead track goes (D7)."""
        return self._animation.delete_track(channel)

    # -- AD-046 §14: lids, gaze and morph weights as animation channels (names `PROVISIONAL`) ---------------------

    @staticmethod
    def lid_channel(slot):
        """The animation channel of a lid slider (`lid_controls.BLINK` or `(eye, "blink" | "upper" | "lower")`)."""
        return lid_channel(slot)

    @staticmethod
    def gaze_channels() -> tuple:
        """The gaze pad's two animation channels (yaw, pitch; degrees)."""
        return gaze_channels()

    def morph_channel(self, lid, object_id=None):
        """The animation channel of a morph target's weight; `object_id` default: the document edit object (with a
        target's editing view open, the base: §14.1, D12)."""
        return morph_channel(self._morph.document_object.id if object_id is None else object_id, lid)

    def key_gaze(self) -> bool:
        """The gaze pad's diamond: yaw and pitch keyed together at this frame (one Undo step). Refused in gaze mode
        „Ruhe“ („Blick erst aufs Pad setzen“)."""
        return self._animation.key_channels(gaze_channels())

    def delete_gaze_key(self) -> bool:
        """Shift+click on the gaze pad's diamond: both keys at this frame removed (one Undo step)."""
        return self._animation.delete_keys(gaze_channels())

    def gaze_key_state(self) -> str:
        """The gaze pad's diamond: the weaker state of yaw and pitch (modified > animated > keyed)."""
        return self._animation.joint_key_state(gaze_channels())

    def key_jaw_open(self, bone) -> bool:
        """The diamond beside „Öffnen“ of the jaw control on `bone`."""
        return self._animation.key_channel(jaw_channel(bone))

    def delete_jaw_open_key(self, bone) -> bool:
        return self._animation.delete_key(jaw_channel(bone))

    def jaw_open_key_state(self, bone) -> str:
        return self._animation.key_state(jaw_channel(bone))

    # -- AD-036: rigid parts follow a bone (Bone panel; no key) ------------------------------------------------------

    def link_selected_to_bone(self, bone_id=None) -> bool:
        """The selected objects (mode `4`; a group stands for its members) follow a bone (default: the current one) as
        rigid parts - one Undo step, at rest only; refused for a weighted mesh and for an eye unless the bone's head is
        the eyeball's centre (its eye bone). See `SkeletonController.link_selected`."""
        return self._skeleton.link_selected(bone_id)

    def unlink_selected(self) -> bool:
        """The selected objects follow no bone - one Undo step, at rest only."""
        return self._skeleton.unlink_selected()

    @property
    def bone_link_blocker(self) -> str | None:
        """Why Link / Unlink cannot run now (None = they can); pure, for the panel."""
        return self._skeleton.link_blocker()

    def object_bone(self, object_id) -> str | None:
        """The name of the bone the object follows now; None for no link or a dead one (AD-036 §4.1)."""
        obj = self.scene.objects.get(object_id)
        bone = None if obj is None else self._skeleton.linked(obj)
        return None if bone is None else self._skeleton.bone_name(bone)

    def drawn_transform(self, object_id):
        """The placement an object is seen with now (AD-036 §4.2): its bone's pose included."""
        return self._objects.drawn_transform(self.scene.objects[object_id])

    def fill_weights_value(self, percent: float) -> bool:
        """Fill from selection (AD-041 §3.4): the current bone's weights from the selected points at a falloff width in % of
        the mesh's bounding radius (the key's gesture with a number instead of the mouse); one Undo step."""
        return self._skeleton.fill_weights_value(percent)

    def set_weight_value(self, value: float) -> bool:
        """The current bone's weight `value` (0-1) on the selection, with the Soft field if Soft is on (the key's gesture
        with a number instead of the mouse); one Undo step."""
        return self._skeleton.set_weight_value(value)

    def import_obj(self, path: str | Path) -> SceneObject | None:
        """OBJ import (SPACE menu, `src/obj_files.py`): the file becomes a new editable object like an
        Add-Mesh primitive (same Undo step, selection and status behaviour), named after the file.
        Parse errors fly as exceptions (`ObjLoadError`, OSError) before the scene is touched.

        AD-026: the file's UVs come along as the mesh's face-corner UVs, and its texture (`map_Kd` of
        its MTL file, else an image of the same name beside it) becomes the object's texture."""
        if self.viewport is None:
            raise RuntimeError("import_obj() before init_scene()")
        path = Path(path)
        loaded = {}

        def build() -> Mesh:
            mesh, _name, loaded["texture"] = self._load_obj(path)
            return mesh

        obj = self._objects.add_mesh_object(build, unique_object_name(self.scene, path.stem), "Import OBJ")
        if obj is not None and loaded.get("texture"):
            obj.texture = loaded["texture"]
            self._objects.sync_views()
            self._set_status(f"{self.status_message} - texture {Path(obj.texture).name}")
        return obj

    def export_obj(self, path: str | Path) -> bool:
        """OBJ export (SPACE menu): the edit object in world space (object transform applied), one
        `o` record. True = written. Refused during an interaction like `save_scene_file`."""
        return self._objects.export_obj(path)

    def mirror_copy(self, axis: str = "X") -> SceneObject | None:
        """Mirror copy of the one selected object, paired with it (OBJECT_MIRROR_SYMMETRY_PROPOSAL §5.5, the
        Shift+M menu): `ObjectController.mirror_copy`."""
        return self._objects.mirror_copy(axis)

    def duplicate_objects(self) -> bool:
        """Duplicate the selected objects (and the members of selected groups) as independent copies (Outliner,
        2026-11-07): `ObjectController.duplicate_selected`. Same as the `DuplicateObjects` command."""
        return self._objects.duplicate_selected()

    def pair_selected(self, axis: str = "X") -> bool:
        """Pair two selected objects (proposal §5.5): `ObjectController.pair_selected`."""
        return self._objects.pair_selected(axis)

    def break_mirror_pairs(self) -> bool:
        """Break the pairs of the selected objects (proposal §5.5): `ObjectController.break_mirror_pairs`."""
        return self._objects.break_mirror_pairs()

    def resync_mirror_pairs(self) -> bool:
        """Re-sync the pairs of the selected objects (proposal §5.7): `ObjectController.resync_mirror_pairs`."""
        return self._objects.resync_mirror_pairs()

    def toggle_texture_display(self) -> bool:
        """Textures on/off (SPACE menu row, `src/obj_files.py`): pure view state, no Undo step.
        Returns the new state."""
        return self._objects.toggle_texture_display()

    @property
    def reference_ghost(self) -> bool:
        """AD-021 M2-0 (§7.3 RD-2): all References drawn as Ghost (`Alt+D`); display state, not an Undo step,
        kept across scene loads like `DisplayState`."""
        return self._objects.reference_ghost

    @reference_ghost.setter
    def reference_ghost(self, value: bool) -> None:
        self._objects.reference_ghost = value

    @property
    def last_edit_switch_seconds(self) -> float:
        """AD-021 M2-4: how long the last Q-5 switch of the edit object took (s, `time.perf_counter`; measured,
        not optimised - the viewport rebuilds the entries of both objects)."""
        return self._objects.last_edit_switch_seconds

    def _follow_edit_object(self) -> None:
        """Everything that hangs on the edit object's mesh follows `scene.edit_object_id`. Called
        by `ObjectController.set_edit_object`, by Delete of the edit object, and by Undo/Redo of a step whose
        command changed the edit object itself (`DeleteObjectsCommand`, `AddObjectCommand`): the
        scene is already switched there, only the view is behind. A morph target's editing view lives
        while it is the edit object: it closes here when another object became the edit object."""
        view = self._morph.view
        closed = self._morph.close_if_left()
        if closed is not None:
            focus = self._orbit_focus
            if focus is not None and focus.object_id == closed and view is not None:
                # The view and its base share one object space (only shifted beside it, like the camera): the
                # work on the target stays the focus, now on the base.
                self._orbit_focus = OrbitFocus(view.base_obj.id, focus.position, focus.source)
            self._masks.pop(closed, None)  # the view's hidden set is its base's (`_hidden_owner`): nothing to drop
        obj = self.scene.edit_object
        self._focus_tracker.bind(obj.mesh)
        self._pick_cache.invalidate()
        self.selection.hovered = None
        if self.viewport is not None:
            self.viewport.remove_object_entry(obj.id)
            self.viewport.set_edit_mesh(obj.mesh, self._objects.model_matrix(obj))
        self._tints_seen = None  # the new RenderMesh has no region colours yet
        self._hidden_push()  # the new edit object keeps its own hidden set and mask
        self._soft_refresh_radius()
        self._objects.sync_views()

    def frame_scene(self) -> None:
        """Richtet die Kamera auf die Bounds des aktuellen Meshs aus (WP-06 B1).

        Reiner View-Effekt (wie `OrbitCamera.frame_on_bounds`): kein Mesh-
        Wechsel, kein History-Eintrag. No-op vor `init_scene()` oder wenn
        das Mesh keine Vertices hat (portiert aus `playground/app.py::
        _frame_camera`, jetzt als Production-API in `Application`)."""
        if self.viewport is None:
            return
        mesh = self.scene.mesh
        if not mesh.all_vertex_ids():
            return
        center, radius = mesh_center_and_radius(mesh)
        # AD-021 M2-1: the edit object's bounds in world.
        center, radius = object_space.world_center_and_radius(
            self.scene.edit_object, center, radius
        )
        self.camera.frame_on_bounds(center, radius)

    def load_scene(
        self,
        geometry_type: str = "cube",
        store_type: type[ResourceStore] = TraceStore,
        obj_path: str | Path | None = None,
        point_overlay_type: type | None = None,
        line_overlay_type: type | None = None,
        face_overlay_type: type | None = None,
        soft_overlay_type: type | None = None,
        soft_shading_overlay_type: type | None = None,
        symmetry_overlay_type: type | None = None,
        scene_path: str | Path | None = None,
        subd_overlay_type: type | None = None,
        mask_overlay_type: type | None = None,
    ) -> None:
        """Lädt eine Szene zur Laufzeit und setzt den mesh-gebundenen Zustand
        zurück (temporärer Scene-Loader `src/scene_menu.py`, PROVISIONAL).

        `init_scene(...)` tauscht Mesh und Viewport, lässt aber Selection,
        History und Hover der *alten* Szene stehen — deren IDs gehören zum
        alten Mesh. Deshalb danach:
        - Auswahl leeren (keine Geister-IDs im neuen Mesh);
        - frische `HistoryStack` für `scene.history` UND `app.history`
          (derselbe Alias wie in `__init__`, `core/history.py` bleibt
          unangetastet) plus die Selection-Mirror-Stacks leeren, damit
          Undo/Redo nach dem Wechsel keine Einträge der alten Szene sieht;
        - Hover löschen und den Pick-Cache invalidieren (der Cache hängt an
          der Application, nicht am Viewport, und die Kamera-Revision bleibt
          nach dem Tausch gleich);
        - Viewport-Größe/Aspect erneut melden (neuer Viewport) und die
          Kamera neu ausrichten;
        - die Soft-Selection-Vorschau neu rechnen: `init_scene` hat sie noch mit
          der *alten* Auswahl gerechnet, die jetzt geleert ist.
        Alle GL-Backends (`*_type`, auch `soft_overlay_type` und `symmetry_overlay_type`) gehen unverändert
        an `init_scene` — dort ist das Wiring die einzige Stelle.
        Kein History-Eintrag, keine Core-Änderung; der Aufrufer setzt bei
        Bedarf selbst einen Namen-Status (`set_status`)."""
        lab = self.display.eye_lab
        if lab is not None:  # the new scene gets its own framing; the lab's view state ends
            self.display.eye_isolate, self.display.eye_tier, self.display.eye_lab = lab["isolate"], lab["tier"], None
        self.init_scene(
            geometry_type,
            store_type=store_type,
            obj_path=obj_path,
            point_overlay_type=point_overlay_type,
            line_overlay_type=line_overlay_type,
            face_overlay_type=face_overlay_type,
            soft_overlay_type=soft_overlay_type,
            soft_shading_overlay_type=soft_shading_overlay_type,
            symmetry_overlay_type=symmetry_overlay_type,
            scene_path=scene_path,
            subd_overlay_type=subd_overlay_type,
            mask_overlay_type=mask_overlay_type,
        )
        self.selection.clear()
        self.selection.clear_objects()
        self._pointer_tools.working_pivot = None  # its object id belongs to the old scene
        self.history = TranslatingHistory()
        self.scene.history = self.history
        self._selection_undo_stack.clear()
        self._selection_redo_stack.clear()
        self._set_hovered(None)
        self._pick_cache.invalidate()
        self._soft_preview_refresh()
        self.set_viewport_size(self.viewport_width, self.viewport_height)
        self.frame_scene()
        view = self._loaded_view if geometry_type == "file" else None
        self._loaded_view = None
        if view is not None:
            skipped = view_state.apply(self, view)  # after the framing: the saved camera wins
            if skipped:
                self._set_status(f"Scene view: could not restore {', '.join(skipped)}")
        self._morph.update_driven()  # AD-045 §4: the loaded links and slider values

    def restore_camera_state(self) -> None:
        """The camera's fields were set from outside (`view_state`): leave a snapped standard view, refresh derived
        state. View only - no History."""
        self._orbit_anchor = None
        self._view_name = None
        self._ortho_auto = False
        self._camera_changed()
        self._refresh_hover()

    def save_scene_file(self, path: str | Path) -> bool:
        """Schreibt die Szene als Szenendatei (`core.serialization`, Manu 2026-10-15; Strg+S
        und das SPACE-Menü, `src/scene_files.py`). True = geschrieben.

        Abgelehnt (Statuszeile, False), solange eine Interaktion die Tasten hält: mitten in
        W/E/R/T oder einer Knife-Session stünde ein halber Zustand im Mesh. Atomar über eine
        Nachbardatei, damit ein Fehler die alte Datei nicht zerstört. Kein History-Eintrag;
        Selection und History werden nicht gespeichert (Format, V1_SPEC §12); der Ansichts-Zustand (Display,
        Licht, Kamera, ... `mirai.view_state`) reist unter `"view"` mit."""
        self._paint_room.settle()  # AD-037 §12: a finishing stroke is finished first (bounded)
        owner = self.interaction_owner
        if owner == "paint" and not self._paint_room.stroking:
            owner = None  # AD-037: the Paint Room saves between strokes (its view state is not the document)
        if owner == "weight" and not self._weight_room.stroking:
            owner = None  # AD-041: the Weight Room too
        if owner == "brush" and not self._brush.held:
            owner = None  # Brush Mode: between strokes the scene saves (the mode is view state)
        if owner is not None:
            self._set_status(f"Save scene: not while the {owner} interaction runs")
            return False
        path = Path(os.path.abspath(path))
        document = self._morph.document_scene()
        path.parent.mkdir(parents=True, exist_ok=True)
        # OSError: nothing written, nothing changed
        copies, sclera_copies, missing = self._copy_eye_images(document, path)
        map_copies = self._copy_look_maps(document, path, missing)  # AD-039 §10: the LookDev maps likewise
        paint = paint_files.prepare_save(document.objects.values(), self.paint, path)  # AD-037: layer PNGs first
        # Q-LC-3 / LC-D9: the likeness cameras in `view.likeness`, their photos copied to `<stem>_photos/` first
        likeness, photo_copies = likeness_files.prepare_save(self._likeness, path)
        data = scene_to_dict(document)
        data[view_state.VIEW_KEY] = view_state.capture(self)
        if self._likeness.cameras:
            data[view_state.VIEW_KEY][likeness_files.SECTION] = likeness
        lookdev = self._lookdev.saved_view
        if lookdev is not None:  # AD-038 §2.1: the view the room restores (the eye tier is not part of the view)
            data[view_state.VIEW_KEY]["display"].update(mode=lookdev["mode"].name, wireframe_overlay=lookdev["wire"],
                                                         region_tint=lookdev["regions"])
        if self._likeness.view is not None:  # AD-042 §5.5: the file keeps the free view, never the likeness camera's
            data[view_state.VIEW_KEY]["camera"] = view_state.camera_fields(self._likeness.view.saved)
        room = self._paint_room.saved_view
        if room is not None:  # AD-037: the file keeps the view the room restores, not the room's own
            data[view_state.VIEW_KEY]["display"].update(mode=room["mode"].name, wireframe_overlay=room["wire"],
                                                         region_tint=room["regions"], show_texture=room["texture"])
        for raw in data["objects"]:
            texture = raw.get("texture")
            if texture is not None:
                raw["texture"] = texture_files.to_file(copies.get(raw["id"], texture), path.parent)
            eye = raw.get("eye")
            if eye is not None and eye.get("sclera_texture") is not None:  # AD-035: the sclera's map likewise
                eye["sclera_texture"] = texture_files.to_file(sclera_copies.get(raw["id"], eye["sclera_texture"]),
                                                              path.parent)
            if raw.get("paint") is not None:
                raw["paint"] = paint.file_stack(raw["id"], path.parent)
            maps = (raw.get("look") or {}).get("maps")
            if maps is not None:  # AD-039 §10: the LookDev maps, scene-relative
                for kind in LOOK_MAP_FIELDS:
                    if maps.get(kind) is not None:
                        maps[kind] = texture_files.to_file(map_copies.get((raw["id"], kind), maps[kind]), path.parent)
        text = json.dumps(data, indent=2)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
        # Only now, with the copies and the file written, do the eyes point at their copies (the same image; no Undo
        # step: an Undo restores the old path, which still exists - nothing here deletes a file).
        for obj in document.objects.values():
            if int(obj.id) in copies:
                obj.texture = copies[int(obj.id)]
            if int(obj.id) in sclera_copies:
                obj.eye = dataclasses.replace(obj.eye, sclera_texture=sclera_copies[int(obj.id)])
            moved = {kind: copy for (oid, kind), copy in map_copies.items() if oid == int(obj.id)}
            if moved:  # the same images; an Undo restores the old paths, which still exist
                obj.look = dataclasses.replace(obj.look, maps=dataclasses.replace(obj.look.maps, **moved))
        paint.apply(self.paint)
        cams = self._likeness.cameras
        for index, copy in photo_copies.items():  # the same pixels, read from the copy from now on
            cams[index].photo = likeness_files.pointed_at(cams[index].photo, copy)
        if copies or sclera_copies or map_copies:
            self._objects.sync_views()  # the entries draw from the copy from now on
        self.scene_path = path
        notes = []
        folder = texture_files.scene_texture_dir(path).name
        if copies:
            notes.append(f"iris image copied to {folder}/")
        if sclera_copies:
            notes.append(f"sclera image copied to {folder}/")
        if map_copies:
            count = len(set(map_copies.values()))
            notes.append(f"LookDev map{'s' if count != 1 else ''} copied to {folder}/")
        if photo_copies:
            notes.append(f"Fotos in {likeness_files.photo_dir(path).name}/")
        if missing:
            notes.append(f"image not found, path kept: {', '.join(sorted(missing))}")
        if paint.written or paint.flats or paint.channel_flats:
            flats = [*paint.flats.values(), *paint.channel_flats.values()]
            notes.append(f"paint: {paint.written} layer image{'s' if paint.written != 1 else ''} written"
                         + (f", flattened {', '.join(Path(p).name for p in flats)}" if flats else ""))
        self._set_status(f"Saved scene: {path}" + (f" ({'; '.join(notes)})" if notes else ""))
        return True

    def _copy_eye_images(self, document, path: Path) -> tuple[dict[int, str], dict[int, str], set[str]]:
        """Phase 5 (I-9, Manu 2026-11-16) and AD-035 S-10 (2026-11-17): every eye's images - the iris image
        (`obj.texture`) and the sclera's colour map (`EyeSpec.sclera_texture`) - that are not yet in the scene's own
        `<stem>_textures/` are copied there byte for byte under their content name (`texture_files.copy_into`; never
        overwrites, never deletes). Returns ({object id: the iris copy}, {object id: the sclera copy}, names of images
        that do not exist - their path is kept). Only an eye's images: other textures are not copied (they are written
        scene-relative when they lie below the scene directory). `OSError` when a copy fails (the caller writes nothing
        then)."""
        directory = texture_files.scene_texture_dir(path)
        copies: dict[int, str] = {}
        sclera_copies: dict[int, str] = {}
        missing: set[str] = set()
        done: dict[str, str] = {}
        for obj in document.objects.values():
            if obj.eye is None:
                continue
            for image, out in ((obj.texture, copies), (obj.eye.sclera_texture, sclera_copies)):
                if image is None or texture_files.inside(image, directory):
                    continue
                if image not in done:
                    if not os.path.isfile(image):
                        missing.add(Path(image).name)
                        continue
                    done[image] = str(texture_files.copy_into(image, directory))
                out[int(obj.id)] = done[image]
        return copies, sclera_copies, missing

    def _copy_look_maps(self, document, path: Path, missing: set[str]) -> dict[tuple[int, str], str]:
        """AD-039 §10 (the AD-035 S-10 rule): every LookDev map not yet in the scene's own `<stem>_textures/` is copied
        there byte for byte under its content name (`texture_files.copy_into`; never overwrites, never deletes).
        Returns {(object id, map kind): the copy}; a map that does not exist keeps its path and its name goes into
        `missing`. `OSError` when a copy fails (the caller writes nothing then)."""
        directory = texture_files.scene_texture_dir(path)
        copies: dict[tuple[int, str], str] = {}
        done: dict[str, str] = {}
        for obj in document.objects.values():
            maps = obj.look.maps if obj.look is not None else None
            if maps is None:
                continue
            for kind in LOOK_MAP_FIELDS:
                image = getattr(maps, kind)
                if image is None or texture_files.inside(image, directory):
                    continue
                if image not in done:
                    if not os.path.isfile(image):
                        missing.add(Path(image).name)
                        continue
                    done[image] = str(texture_files.copy_into(image, directory))
                copies[(int(obj.id), kind)] = done[image]
        return copies

    def dispatch_command(
        self, command: str, context: Optional[dict] = None, **params
    ) -> bool:
        """Dispatchet ein Command (True = wurde behandelt).

        Tool-Commands → ToolManager (Pattern A: nur aktivieren; Pattern B:
        mit `context` sofort `begin(**context)`).
        Undo/Redo → History.
        Display-Commands → `DisplayState` + Viewport (WP-06 B5a, E42).
        Modus-Commands → `Selection.mode` (WP-06 B5b, E43).
        Symmetrie-Zyklus → Definition des Meshs (AD-SYM-04 A1, `SymmetryController.cycle`).
        Alles andere → False (bewusst minimal gehalten).

        AD-027 M2: the gated public entry - `can_run(command, RunContext("api"))` first, with the gates
        the key has (a GUI button, a script); a refusal posts its text and returns False. `Application`'s
        own calls, which run after their gate, use `_execute`.
        """
        self.flush_hover()
        ctx = RunContext("api")
        refusal = self.can_run(command, ctx)
        if refusal is not None:
            return self._refused(refusal)
        # AD-017 history isolation: during a Knife session never the global history - also not through the API.
        grabbed = self.interaction.grab(Command(command, ctx))
        if grabbed is not PASS:
            return grabbed
        return self._execute(command, context, ctx)

    def _execute(self, command: str, context: Optional[dict] = None, ctx: RunContext = _API) -> bool:
        """The command's handler, ungated (AD-027 M2): called after `can_run` (or the gate of the path that
        reached it)."""
        self.flush_hover()
        handler = self._handlers.get(command)
        return False if handler is None else handler(command, ctx, context)

    def _command_table(self) -> Mapping[str, Handler]:
        """AD-027 §3.4: every command `Application` runs, with its one handler `(command, ctx, context) -> bool`
        (`context`: the API's tool context). A static table, not a plugin system: nothing registers at runtime
        (AD-013 H2 alternative E stays rejected). Where key and API differ today both stay, keyed on `ctx.source`
        (§3.3): a gesture key arms its gesture, the API activates its tool; Undo from a key posts its status and
        rebuilds the view; the hold keys, the constraint keys, Cancel and the session switches run from a key only."""
        table: dict[str, Handler] = {}

        def add(names, handler: Handler) -> None:
            for name in names:
                assert name not in table, f"two handlers for {name!r}"
                table[name] = handler

        def key_only(run: Callable[[str, Input], bool]) -> Handler:
            return lambda command, ctx, context: ctx.source == "key" and run(command, ctx.input)

        def plain(run: Callable[[str], bool]) -> Handler:
            return lambda command, ctx, context: run(command)

        objects, gestures, tools = self._objects, self._gestures, self._pointer_tools
        add(MORPH_COMMANDS, self._run_morph)
        add(commands.RIG_COMMANDS, self._run_rig)
        add(TRANSFORM_COMMANDS, self._run_gesture)
        add((commands.UNDO, commands.REDO), self._run_undo_redo)
        add(_SESSION_SWITCH_COMMANDS, key_only(lambda command, input: self._session_switch(command)))
        add((commands.LASSO_ARM,), key_only(lambda command, input: tools.lasso.arm(input.value)))
        add((commands.PIVOT_PLACE,), key_only(lambda command, input: tools.pivot.arm(input.value)))
        add((commands.LIGHT_DRAG,), key_only(lambda command, input: tools.light.arm(input.value)))
        add(CONSTRAINT_SPACES, key_only(lambda command, input: gestures.constrain(CONSTRAINT_SPACES[command])))
        add((commands.CANCEL,), key_only(lambda command, input: self._cancel()))
        add((commands.TOGGLE_TRANSFORM_SPACE,), plain(lambda command: gestures.toggle_orientation()))
        add((commands.PINCH_DIRECTION_CYCLE,), plain(lambda command: gestures.cycle_pinch_direction()))
        add((commands.BRUSH_MODE_TOGGLE,), plain(lambda command: self.toggle_brush_mode()))
        add((commands.TOGGLE_ORTHO,), plain(lambda command: self._toggle_ortho()))
        add(_DISPLAY_COMMANDS, plain(self._display_command))
        add(_LOOK_COMMANDS, plain(self._look_command))
        add(_SOFT_COMMANDS, plain(self._soft_command))
        add((commands.WEIGHT_VIEW_TOGGLE,), plain(lambda command: self._weight_view_toggle()))
        add(SUBD_COMMANDS, plain(self._subd_command))
        add(_MODE_COMMANDS, plain(self._run_mode))
        add(PLACEMENT_COMMANDS, plain(objects.placement_command))
        add((commands.TOGGLE_REFERENCE,), plain(lambda command: objects.reference_command()))
        add(commands.OBJECT_MANAGEMENT_COMMANDS, plain(objects.management_command))
        add(commands.ATTACH_COMMANDS, plain(
            lambda command: self.attach_objects(take_destination_look=command == commands.ATTACH_TAKE_LOOK)
        ))
        add((commands.DETACH,), plain(lambda command: self.detach_faces()))
        add((commands.SELECT_LINKED,), plain(lambda command: self.select_linked()))
        add((commands.WELD,), plain(lambda command: self.weld_vertices()))
        add((commands.BRIDGE,), plain(lambda command: self.bridge_borders()))
        add((commands.CONNECT,), plain(lambda command: self._connect_command()))
        add(_REMOVAL_COMMANDS, plain(self._run_removal))
        add((commands.COLLAPSE,), plain(lambda command: self._collapse_command()))
        add((commands.BORDER_SELECT,), plain(lambda command: self._border_select()))
        add((commands.CAP,), plain(lambda command: self._cap_command()))
        add((commands.SYMMETRY_CYCLE,), plain(lambda command: self._symmetry.cycle()))
        add((commands.RESYMMETRIZE,), plain(lambda command: self._symmetry.open()))
        add((commands.SEAM_TO_PLANE,), plain(lambda command: self._symmetry.seam_to_plane()))
        add(_MASK_COMMANDS, plain(self._mask_command))
        def object_routed(run: Callable[[str], bool]) -> Handler:
            """Mode `4`: the hide and group keys work on objects (`OBJECT_MODE_ROUTES`), else on components."""

            def handler(command: str, ctx, context) -> bool:
                if self.selection.mode is SelectionMode.OBJECT and command in OBJECT_MODE_ROUTES:
                    return objects.management_command(OBJECT_MODE_ROUTES[command])
                return run(command)

            return handler

        add(_HIDE_COMMANDS, object_routed(self._hide_command))
        add(_REGION_COMMANDS, object_routed(self._region_command))
        add((commands.EDGE_LOOP, commands.EDGE_RING), plain(self._loop_select))
        add((commands.LOOP_INSERT,), plain(lambda command: self._loop_insert()))
        add(_SELECTION_STEP_COMMANDS, plain(self._selection_step))
        return MappingProxyType(table)

    def _run_morph(self, command: str, ctx: RunContext, context: Optional[dict]) -> bool:
        """The morph keys (`MorphController.command`); N from a key holds the weight drag."""
        if command == commands.MORPH_WEIGHT_DRAG and ctx.source == "key":
            return self._morph.weight_hold.arm(ctx.input.value)
        return self._morph.command(command)

    def _run_rig(self, command: str, ctx: RunContext, context: Optional[dict]) -> bool:
        """The rig, pose and weight commands (`SkeletonController`, AD-028 §8.3); the two weight gestures are hold keys
        (a key arms them; there is nothing to hold from the API)."""
        if command in (commands.WEIGHTS_FILL, commands.WEIGHT_SET):
            if ctx.source != "key" or self._gesture is not None or self.viewport is None:
                return False
            origin = self._gestures.origin(ctx.input.value)
            if command == commands.WEIGHTS_FILL:
                return self._skeleton.arm_falloff(ctx.input.value, origin)
            return self._skeleton.arm_weight(ctx.input.value, origin)
        done = self._skeleton.command(command)
        self._weight_view_follow()  # the current bone may have changed (Alt+J, add, delete)
        return done

    def _run_mode(self, command: str) -> bool:
        """1/2/3/4: leave pose mode (AD-028 §8.2), then the mode."""
        self._skeleton.leave_pose_mode()
        return self._set_selection_mode(_MODE_COMMANDS[command])

    def _run_gesture(self, command: str, ctx: RunContext, context: Optional[dict]) -> bool:
        """A hold-key gesture: a key arms it (W/E/R also set the tool the gizmo uses - a tap sets it, "tool set");
        the API activates its tool, with `context` begun at once (Pattern B), as before."""
        if ctx.source == "key":
            if command in TWEAK_TRANSFORMS:
                self.tweak_command = command
            return self._transform_arm(command, ctx.input.value)
        if tool_for_command(command) is None:
            return False
        return self.tool_manager.activate(command, context=context)

    def _run_undo_redo(self, command: str, ctx: RunContext, context: Optional[dict]) -> bool:
        """E23: from a key a gesture that is only armed is disarmed first (a begun one refused it in `can_run`), and
        the step posts its status and rebuilds the view; from the API only the step."""
        chain = self._skeleton.chain
        if chain is not None and command == commands.UNDO and chain.drop_head():
            return True  # a pending head with no bone is no history entry: Undo takes the head back first
        if ctx.source != "key":
            self._apply_undo_redo(command)
            return True
        gesture = self._gesture
        if gesture is not None:
            gesture.end()
            self._refresh_hover()
        return self._undo_redo(command)

    def _run_removal(self, command: str) -> bool:
        """Delete / Dissolve; in mode `4` Delete removes the selected objects."""
        if command == commands.DELETE and self.selection.mode is SelectionMode.OBJECT:
            return self._objects.delete_selected()
        return self._removal_command(command)

    # -- Symmetry (AD-SYM-04 A1-A3; `controllers.symmetry` since AD-027 M1) ------------------------

    @property
    def resymmetrize_preview(self) -> ResymPlan | None:
        """The open Re-Symmetrize preview (its plan), None = closed."""
        return self._symmetry.preview_plan()

    @property
    def symmetry_display(self) -> SymmetryDisplay | None:
        """Plane outline and problem markers (AD-SYM-04 A2), None without a
        `symmetry_overlay_type` (headless)."""
        return self._symmetry.display

    def toggle_symmetry_display(self) -> bool | None:
        """Shift+Ctrl+S: show / hide the symmetry plane and the seam / problem markers (display only,
        the symmetry definition is untouched). Returns the new visibility, None without a display."""
        return self._symmetry.toggle_display()

    # -- Component-Modi (WP-06 B5b) ---------------------------------------------

    def _set_selection_mode(self, mode: SelectionMode) -> bool:
        """1/2/3 wie Playground `window.py`: Modus setzen, Auswahl leeren, Hover
        löschen (R-SEL-2). Auch der bereits aktive Modus leert die Auswahl
        (Playground-Verhalten). Kein History-Eintrag; der Hover kommt mit der
        nächsten Mausbewegung im neuen Modus zurück. `4` (AD-021 M1) genauso; `clear()`
        leert nur die Komponenten, die Objekt-Auswahl bleibt (§4.4).

        AD-021 M2-4 (Q-5): from `4` to `1`/`2`/`3` with exactly one Normal object selected, that
        object becomes the edit object first (E-14; order §4.4: read `objects`, set the edit
        object, clear the components). No Undo step; the next step's mirror snapshot carries it.
        Several objects or a Reference selected: no switch, the status line says why."""
        note = ""
        if mode is not SelectionMode.OBJECT and self.selection.mode is SelectionMode.OBJECT:
            note = self._objects.edit_from_selection()
        self.selection.mode = mode
        self.selection.clear()
        self.selection.hovered = None
        if self.viewport is not None:
            self.viewport.on_selection_changed()
        self._soft_preview_refresh()
        text = f"Mode: {mode.name.capitalize()}{note}"
        edit = self.scene.edit_object
        if mode is not SelectionMode.OBJECT and not object_space.is_identity(edit.transform):
            # AD-021 Q-6 (status line first, L-4): the edit object carries a placement.
            text += f" · object {edit.name!r} is placed (object level)"
        self._set_status(text)
        self._objects.sync_highlight()
        return True

    # -- Contextual C: Split / Edge Connect / Vertex Connect (WP-06 B6, AD-017) --

    def _connect_command(self) -> bool:
        """`C`: resolves the selection context (`resolve_c_context`, same
        dispatch as the Playground `window.py`) and applies Split / Edge
        Connect / Vertex Connect through the shared `mirai.topology`
        implementation; an empty selection begins a Knife session (WP-06
        B7, `KnifeController.begin`). Mutates only through
        `Mesh.split_edge`/`Mesh.connect_vertices` (ARCH-02); exactly one
        `MeshDeltaCommand` per success, mesh and history untouched on
        rejection or no-op. Each success branch reports the topology change
        through `_notify_topology_changed()`, which also re-anchors the hover
        (the hovered edge/face handle can be gone after Split/Connect), and
        records the pre-mutation selection for Undo/Redo restore (WP-06 B6
        follow-up, `_record_selection_history`).

        Whenever a symmetry definition is set, the selection is first
        canonicalised to one side (A2 = A, AD-SYM-03 §6) on a temporary value,
        for every context; that one canonical value is resolved in the one
        `resolve_c_context` call and read by the branches. A host's
        `command_gate.refused_contexts` (H2 amendment G-2) is checked right
        after that call, before any branch: a listed context posts its text and
        returns False with mesh, history and `self.selection` untouched.

        A declared Connect context with a definition set runs its coordinator
        (`_connect_op`) inside the same single transaction; a `SymmetryRefusal`
        restores the mesh, posts its text, records no history entry and leaves
        the selection untouched. Under symmetry Edge Connect selects the created
        edges on the side(s) where the live selection had elements (only the
        plane -> the normal's side; created edges on the plane stay;
        `residue_sides`, Artist ITERATE 2026-10-08), Split (slice 4) the same
        for its new vertices (engineering default, judged in the practical
        test; a seam edge's new vertex lies on the plane and stays); Vertex
        Connect keeps the live selection (AD-017 residue)."""
        selection = self.selection
        effective = self._canonical_c_selection()
        ctx = resolve_c_context(effective)
        if self._context_refuses(ctx) or self._layer_gate_refuses(ctx):
            return False

        if ctx is CContext.SPLIT:
            mesh = self.scene.mesh
            # Taken from the live selection before the transaction (and before canonicalisation
            # reaches the mesh): the sides the artist worked on.
            sides = (
                residue_sides(mesh, selection.edges, mesh.edge_vertices)
                if self._connect_coordinator(ctx) is not None
                else None
            )

            def split_plain(mesh: Mesh, edge_ids: set) -> list:
                (edge_id,) = edge_ids
                return [mesh.split_edge(edge_id)[0]]

            def residue(created) -> None:
                kept = set(created)
                if sides is not None:
                    kept = on_residue_sides(mesh, kept, sides, lambda v: (v,))
                selection.mode = SelectionMode.VERTEX
                selection.clear()
                selection.add(kept)

            try:
                self._mesh_transaction(
                    "Split Edge",
                    lambda mesh: self._connect_op(ctx, split_plain)(mesh, set(effective.edges)),
                    on_applied=residue,
                )
            except SymmetryRefusal as exc:
                self._set_status(str(exc))
                return False
            self._set_status("Split")
            return True

        if ctx is CContext.EDGE_CONNECT:
            return self._edge_connect(
                selection.edges, effective.edges, EDGE_CONNECT_LABEL, "Connect Edges"
            )

        if ctx is CContext.VERTEX_CONNECT:
            # Residue (AD-017): the original vertices stay selected, Vertex
            # mode unchanged — no `on_applied`, the selection is not touched.
            try:
                outcome = self._mesh_transaction(
                    VERTEX_CONNECT_LABEL,
                    lambda mesh: self._connect_op(ctx, apply_connect_vertices)(
                        mesh, set(effective.vertices)
                    ),
                )
            except (VertexConnectError, SymmetryRefusal) as exc:
                self._set_status(str(exc))
                return False
            if not outcome.changed:
                self._set_status("Vertex Connect: nothing connectable")
                return False
            self._set_status("Vertex Connect")
            return True

        if ctx is CContext.KNIFE:
            return self._knife.begin(self._connect_coordinator(ctx))

        # CContext.NONE: 1 vertex, Face mode, or another combination with no
        # C meaning (AD-017 §7).
        self._set_status("C: nothing to do here")
        return False

    def _edge_connect(self, live_edges, effective_edges, description: str, status: str) -> bool:
        """Edge Connect of `effective_edges` (canonical under symmetry) as one transaction; the
        created edges become the selection, under symmetry on the sides `live_edges` had
        (`residue_sides`). Shared by `C` (2+ edges) and Loop Insert (`I`, the ring's edges)."""
        ctx = CContext.EDGE_CONNECT
        selection = self.selection
        mesh = self.scene.mesh
        # Taken from the live edges before the transaction (and before canonicalisation
        # reaches the mesh): the sides the artist worked on.
        sides = (
            residue_sides(mesh, set(live_edges), mesh.edge_vertices)
            if self._connect_coordinator(ctx) is not None
            else None
        )

        def residue(result) -> None:
            created = set(result.created)
            if sides is not None:
                created = on_residue_sides(mesh, created, sides, mesh.edge_vertices)
            selection.clear()
            selection.add(created)

        def mutate(mesh):
            result = self._connect_op(ctx, apply_connect_edges)(mesh, set(effective_edges))
            if guarded and not all(mesh.is_valid_face(f) for f in guarded):
                # e.g. a ring that closes around the hidden part (or a mirrored ring) would cut a hidden quad
                raise TopologyToolError(f"{description}: hidden geometry in the way (Alt+H shows all)")
            return result

        hidden = self._hidden
        guarded = (
            [f for f in mesh.all_face_ids() if hidden.is_hidden_face(mesh, f)] if hidden else []
        )
        try:
            self._mesh_transaction(description, mutate, on_applied=residue)
        except (TopologyToolError, SymmetryRefusal) as exc:
            self._set_status(str(exc))
            return False
        self._set_status(status)
        return True

    def _connect_op(self, context: CContext, plain: Callable) -> Callable:
        """The mutation `_connect_command` runs for a declared context: the coordinator
        declared for `context` (`mirai.symmetry_declarations`, AD-SYM-03 slices 3b/4) whenever a
        symmetry definition is set — in MARK as in BLOCK, its refusals are part of a supported
        operation, not a gate (H2 amendment, "Runtime refusals are not G-3") — otherwise the
        unchanged `plain` function. Both run inside the caller's one `_mesh_transaction`."""
        coordinator = self._connect_coordinator(context)
        return plain if coordinator is None else coordinator

    def _connect_coordinator(self, context: CContext) -> Callable | None:
        """The coordinator that runs `context` now: declared and a definition set; else None."""
        if self.scene.mesh.symmetry_definition is None:
            return None
        return symmetry_declarations.C_CONTEXT_COORDINATORS.get(context)

    def _canonical_c_selection(self) -> Selection:
        """The selection `C` reads (AD-SYM-03 §6 A2 = A; AD-013 H2 amendment,
        canonicalisation): without a symmetry definition the live selection;
        with one, a temporary copy in which each mirror pair counts once
        (`canonical_*` keep the normal's side). Never written back: a refused
        or failed `C` leaves `self.selection` (mode and every id set) as it was.
        This is the meaning of `C` under symmetry, not a support policy (G-3)."""
        mesh = self.scene.mesh
        selection = self.selection
        if mesh.symmetry_definition is None:
            return selection
        index = SymmetryIndex(mesh)
        effective = Selection()
        effective.mode = selection.mode
        effective.vertices = canonical_vertices(index, selection.vertices)
        effective.edges = canonical_edges(index, selection.edges)
        effective.faces = canonical_faces(index, selection.faces)
        return effective

    def _context_refuses(self, context: CContext) -> bool:
        """H2 amendment G-2: True (and the refusal posted as status) if
        `command_gate.refused_contexts` lists the resolved `C` context. The
        third gate site, below `dispatch_command`; one `None` test or one
        empty lookup with the defaults."""
        gate = self.command_gate
        if gate is None:
            return False
        text = gate.context_refusal(context)
        if text is None:
            return False
        self._set_status(text)
        return True

    # -- Loop tools (2026-10-15, promoted from the Playground, Manu) ----------------------
    #
    # Shift+L / Shift+R add the edge loops / rings of the selected edges (else of the hovered
    # edge) to the selection; I inserts a loop through the ring of each such edge (the ring's
    # edges through the shared Edge Connect, so the symmetric coordinator of `C` covers it);
    # hold G slides the selected loop(s) (`mirai.topology.loop_slide`). Edge mode only;
    # `PROVISIONAL` (no Artist verdict for the loop tools yet).

    def _loop_seed_edges(self, label: str) -> set[EdgeId] | None:
        """The selected edges, else the hovered edge; None (status posted) outside edge mode
        or without either."""
        selection = self.selection
        mesh = self.scene.mesh
        if selection.mode is not SelectionMode.EDGE:
            self._set_status(f"{label}: edge mode needed (2)")
            return None
        edges = {e for e in selection.edges if mesh.is_valid_edge(e)}
        hovered = selection.hovered
        if not edges and isinstance(hovered, EdgeId) and mesh.is_valid_edge(hovered):
            edges = {hovered}
        if not edges:
            self._set_status(f"{label}: select or hover an edge")
            return None
        return edges

    def _loop_select(self, command: str) -> bool:
        label = "Edge Loop" if command == commands.EDGE_LOOP else "Edge Ring"
        seeds = self._loop_seed_edges(label)
        if seeds is None:
            return False
        walk = edge_loop if command == commands.EDGE_LOOP else edge_ring
        mesh = self.scene.mesh
        blocked = self._hidden.resolve(mesh)  # a loop / ring ends at hidden geometry, it does not run through it
        found: set[EdgeId] = set()
        # Von-Bis (Manu 2026-11-18): exactly two selected edges on one loop / ring select the edges between them.
        if len(seeds) == 2 and len(self.selection.edges) == 2:
            first, second = sorted(seeds)
            between = edges_between(walk(mesh, first, blocked), first, second)
            if between is not None:
                return self._select_edges_added(label, between, "range")
        for edge in sorted(seeds):
            if edge in found:
                continue
            try:
                found.update(walk(mesh, edge, blocked).edges)
            except LoopRingError as exc:
                self._set_status(f"{label}: {exc}")
                return False
        return self._select_edges_added(label, found)

    def _select_edges_added(self, label: str, edges, what: str = "") -> bool:
        selection = self.selection
        before = len(selection.edges)
        selection.add(self._drop_hidden(set(edges)))
        if self.viewport is not None:
            self.viewport.on_selection_changed()
        self._soft_preview_refresh()
        added = len(selection.edges) - before
        suffix = f" {what}" if what else ""
        self._set_status(f"{label}{suffix}: {len(selection.edges)} edges selected (+{added})")
        return True

    # -- Double-click loop select (Manu 2026-11-18, `PROVISIONAL`) -----------------------
    # Double-click an edge: its whole loop replaces the selection. Click an edge, Shift+double-click a second one
    # on the same loop (else ring): the edges between them are added. Edge mode only; a selection change, no History.

    def _edge_double_click(self, command: str, hit, anchor) -> bool:
        mesh = self.scene.mesh
        blocked = self._hidden.resolve(mesh)
        if command == commands.SELECT_ADD and isinstance(anchor, EdgeId) and anchor != hit and mesh.is_valid_edge(anchor):
            for label, walk in (("Edge Loop", edge_loop), ("Edge Ring", edge_ring)):
                between = edges_between(walk(mesh, hit, blocked), anchor, hit)
                if between is not None:
                    return self._select_edges_added(label, between, "range")
            self._set_status("Edge range: the two edges share no loop or ring")
            return False
        loop = self._drop_hidden(set(edge_loop(mesh, hit, blocked).edges))
        if command == commands.SELECT:
            self.selection.set(loop)
            if self.viewport is not None:
                self.viewport.on_selection_changed()
            self._soft_preview_refresh()
            self._set_status(f"Edge Loop: {len(loop)} edges selected")
            return True
        return self._select_edges_added("Edge Loop", loop)

    # -- Selection steps (WP Toolbox Gaps A1, Manu 2026-10-23) ---------------------------
    #
    # Ctrl++ / Ctrl+- grow / shrink the selection in the active mode; Shift+Up / Shift+Down grow
    # / shrink the selected loop pieces at both ends; Shift+Right / Shift+Left move them to the
    # parallel loop on that screen side. Like Shift+L: a selection change, no History step;
    # the loop steps need edge mode. Not mirrored under symmetry (no selection command is);
    # `PROVISIONAL`.

    def _selection_step(self, command: str) -> bool:
        selection = self.selection
        mesh = self.scene.mesh
        mode = selection.mode
        if command in (commands.SELECT_GROW, commands.SELECT_SHRINK):
            label = "Grow" if command == commands.SELECT_GROW else "Shrink"
            current = {
                SelectionMode.VERTEX: selection.vertices,
                SelectionMode.EDGE: selection.edges,
                SelectionMode.FACE: selection.faces,
            }[mode]
            valid = {
                SelectionMode.VERTEX: mesh.is_valid_vertex,
                SelectionMode.EDGE: mesh.is_valid_edge,
                SelectionMode.FACE: mesh.is_valid_face,
            }[mode]
            ids = {i for i in current if valid(i)}
            if not ids:
                self._set_status(f"{label}: nothing selected")
                return False
            step = selection_steps.grow if command == commands.SELECT_GROW else selection_steps.shrink
            return self._apply_selection_step(label, step(mesh, mode, ids))
        labels = {
            commands.LOOP_GROW: "Loop grow",
            commands.LOOP_SHRINK: "Loop shrink",
            commands.LOOP_NEXT: "Next loop",
            commands.LOOP_PREVIOUS: "Previous loop",
        }
        label = labels[command]
        if mode is not SelectionMode.EDGE:
            self._set_status(f"{label}: edge mode needed (2)")
            return False
        edges = {e for e in selection.edges if mesh.is_valid_edge(e)}
        if not edges:
            self._set_status(f"{label}: select edges of a loop")
            return False
        blocked = self._hidden.resolve(mesh)
        if command == commands.LOOP_GROW:
            return self._apply_selection_step(label, selection_steps.loop_grow(mesh, edges, blocked))
        if command == commands.LOOP_SHRINK:
            return self._apply_selection_step(label, selection_steps.loop_shrink(mesh, edges, blocked))
        return self._loop_shift(label, edges, rightwards=command == commands.LOOP_NEXT)

    def _drop_hidden(self, ids: set) -> set:
        """`ids` (of the active mode) without the hidden elements: a step or loop never selects what cannot be seen."""
        hidden = self._hidden
        if not hidden or not ids:
            return ids
        resolved = hidden.resolve(self.scene.mesh)
        gone = {
            SelectionMode.VERTEX: resolved.vertices,
            SelectionMode.EDGE: resolved.edges,
            SelectionMode.FACE: resolved.faces,
        }.get(self.selection.mode)
        return ids if gone is None else {i for i in ids if i not in gone}

    def _apply_selection_step(self, label: str, ids: set, note: str = "") -> bool:
        selection = self.selection
        before = selection_state(selection)
        ids = self._drop_hidden(ids)
        selection.set(ids)
        count = len(ids)
        if selection_state(selection) == before:
            self._set_status(f"{label}: no change ({count} selected){note}")
            return False
        if self.viewport is not None:
            self.viewport.on_selection_changed()
        self._soft_preview_refresh()
        self._set_status(f"{label}: {count} selected{note}")
        return True

    def _loop_shift(self, label: str, edges: set[EdgeId], rightwards: bool) -> bool:
        """Each loop piece moves to its parallel piece on the screen side asked for: right
        (Shift+Right) or left; for a piece whose neighbours lie above / below each other on
        screen, up counts as right. A piece without quads on that side stays."""
        mesh = self.scene.mesh
        blocked = self._hidden.resolve(mesh)
        out: set[EdgeId] = set()
        stuck = 0
        for piece in selection_steps.loop_pieces(mesh, edges, blocked):
            sides = {
                left: selection_steps.shifted_piece(mesh, piece, left, blocked) for left in (True, False)
            }
            left = self._screen_side(piece.edges, sides, rightwards)
            target = sides[left]
            if target is None:
                stuck += 1
                out.update(piece.edges)
            else:
                out.update(target)
        note = f" - {stuck} piece(s) at a border or non-quad stayed" if stuck else ""
        return self._apply_selection_step(label, out, note)

    def _screen_side(self, piece_edges, sides: dict, rightwards: bool) -> bool:
        """The winding side (`left` key of `sides`) that lies towards screen right / up when
        `rightwards`, else the other one. Without a usable projection: right = the left side."""
        centre = self._edges_screen_centre(piece_edges)
        offsets = {}
        if centre is not None:
            for left, shifted in sides.items():
                if shifted is None:
                    continue
                c = self._edges_screen_centre(shifted)
                if c is not None:
                    offsets[left] = (c[0] - centre[0], c[1] - centre[1])
        if True in offsets and False in offsets:
            dx = offsets[True][0] - offsets[False][0]
            dy = offsets[True][1] - offsets[False][1]
        elif offsets:
            ((left, (dx, dy)),) = offsets.items()
            if not left:
                dx, dy = -dx, -dy
        else:
            dx = dy = 0.0
        # (dx, dy): screen direction from the right-hand to the left-hand winding side.
        along = dx if abs(dx) >= abs(dy) else dy
        if abs(along) < 1e-6:
            return rightwards
        return (along > 0) == rightwards

    def _edges_screen_centre(self, edge_ids) -> tuple[float, float] | None:
        mesh = self.scene.mesh
        vertices = {v for e in edge_ids for v in mesh.edge_vertices(e)}
        if not vertices or self.viewport_width <= 0 or self.viewport_height <= 0:
            return None
        n = len(vertices)
        x = sum(mesh.vertex_position(v)[0] for v in vertices) / n
        y = sum(mesh.vertex_position(v)[1] for v in vertices) / n
        z = sum(mesh.vertex_position(v)[2] for v in vertices) / n
        return self._objects.edit_camera.project_to_screen((x, y, z), self.viewport_width, self.viewport_height)

    def _loop_insert(self) -> bool:
        seeds = self._loop_seed_edges("Loop Insert")
        if seeds is None:
            return False
        mesh = self.scene.mesh
        blocked = self._hidden.resolve(mesh)  # the ring ends at hidden geometry (Isolate): only visible quads are cut
        ring: set[EdgeId] = set()
        for edge in sorted(seeds):
            if edge not in ring:
                ring.update(edge_ring(mesh, edge, blocked).edges)
        if len(ring) < 2:
            self._set_status(
                "Loop Insert: no edge ring through this edge (needs visible quads)" if blocked
                else "Loop Insert: no edge ring through this edge (needs quads)"
            )
            return False
        effective = ring
        if mesh.symmetry_definition is not None:
            effective = canonical_edges(SymmetryIndex(mesh), ring)
        return self._edge_connect(ring, effective, "Loop Insert", "Loop Insert")

    # -- Delete / Dissolve (WP Delete/Dissolve) ----------------------------------

    def _removal_command(self, command: str) -> bool:
        """Entf / Rücktaste / Ctrl+Rücktaste on the selection of the active
        component mode (`mirai.topology.delete_dissolve`). Exactly one
        `MeshDeltaCommand` per success, mesh and history untouched on refusal
        or no-op. Residue (first default, refinement is material for the
        practice check): Face Dissolve selects the merged faces, everything
        else clears the selection; the mode stays.

        With a symmetry definition set and the command declared
        (`symmetry_declarations.REMOVAL_COORDINATORS`, AD-SYM-03 slice 3c) the
        coordinator runs the removal on the selection and its partners inside
        the same single transaction, in MARK as in BLOCK; a `SymmetryRefusal`
        posts its text, records no history entry and leaves mesh and selection
        untouched. Under symmetry Face Dissolve selects the merged faces on the
        side(s) where the live selection had faces (`residue_sides`, engineering
        default). Without a definition the unchanged `apply_removal` runs."""
        selection = self.selection
        mode = selection.mode
        ids = {
            SelectionMode.VERTEX: selection.vertices,
            SelectionMode.EDGE: selection.edges,
            SelectionMode.FACE: selection.faces,
        }.get(mode)
        dissolve, cleanup = _REMOVAL_COMMANDS[command]
        if not ids:
            verb = "Dissolve" if dissolve else "Delete"
            self._set_status(f"{verb}: nothing selected")
            return False
        label = removal_label(mode, dissolve=dissolve, cleanup=cleanup)
        if command == commands.DISSOLVE_NO_CLEANUP and mode is SelectionMode.VERTEX:
            # §0.2.2: Vertex Dissolve has no variant, so this command does nothing.
            self._set_status("Dissolve (no cleanup): no variant in Vertex mode")
            return False

        mesh = self.scene.mesh
        coordinator = (
            symmetry_declarations.REMOVAL_COORDINATORS.get(command)
            if mesh.symmetry_definition is not None
            else None
        )
        sides = (
            residue_sides(mesh, selection.faces, mesh.face_vertices)
            if coordinator is not None and dissolve and mode is SelectionMode.FACE
            else None
        )

        def mutate(mesh) -> list[FaceId]:
            if coordinator is not None:
                return coordinator(mesh, mode, set(ids))
            return apply_removal(mesh, mode, set(ids), dissolve=dissolve, cleanup=cleanup)

        def residue(new_faces) -> None:
            selection.clear()
            if dissolve and mode is SelectionMode.FACE:
                kept = set(new_faces)
                if sides is not None:
                    kept = on_residue_sides(mesh, kept, sides, mesh.face_vertices)
                selection.add(kept)

        try:
            outcome = self._mesh_transaction(label, mutate, on_applied=residue)
        except RemovalRefused as exc:
            self._set_status(f"{label}: {exc}")
            return False
        except SymmetryRefusal as exc:
            self._set_status(str(exc))
            return False
        if not outcome.changed:
            self._set_status(f"{label}: nothing to do")
            return False
        self._set_status(label)
        return True

    # -- Collapse (WP Toolbox Gaps B1) --------------------------------------------

    def _collapse_command(self) -> bool:
        """Shift+C on the selection of the active component mode (`mirai.topology.collapse`):
        each connected group (over selected edges, the edges of selected faces, or in vertex mode
        the edges between two selected vertices) falls into one point at its centroid; a vertex
        without such an edge stays. Exactly one `MeshDeltaCommand` per success, mesh and history
        untouched on refusal or no-op. Residue (P-4, `PROVISIONAL`): the resulting vertices,
        mode switches to Vertex.

        With a symmetry definition set and the command declared
        (`symmetry_declarations.COLLAPSE_COORDINATORS`) the coordinator runs on the selection and
        its partners inside the same single transaction; a `SymmetryRefusal` posts its text and
        changes nothing. Under symmetry the residue keeps the result vertices on the side(s) where
        the live selection was (`residue_sides`, as Split), vertices on the plane always stay."""
        selection = self.selection
        mode = selection.mode
        ids = {
            SelectionMode.VERTEX: selection.vertices,
            SelectionMode.EDGE: selection.edges,
            SelectionMode.FACE: selection.faces,
        }.get(mode)
        if not ids:
            self._set_status(f"{COLLAPSE_LABEL}: nothing selected")
            return False

        mesh = self.scene.mesh
        coordinator = (
            symmetry_declarations.COLLAPSE_COORDINATORS.get(commands.COLLAPSE)
            if mesh.symmetry_definition is not None
            else None
        )
        sides = None
        if coordinator is not None:
            vertices_of = {
                SelectionMode.VERTEX: lambda v: (v,),
                SelectionMode.EDGE: mesh.edge_vertices,
                SelectionMode.FACE: mesh.face_vertices,
            }[mode]
            sides = residue_sides(mesh, ids, vertices_of)

        def mutate(mesh) -> list[VertexId]:
            if coordinator is not None:
                return coordinator(mesh, mode, set(ids))
            return apply_collapse(mesh, mode, set(ids))

        def residue(survivors) -> None:
            kept = {v for v in survivors if mesh.is_valid_vertex(v)}
            if sides is not None:
                kept = on_residue_sides(mesh, kept, sides, lambda v: (v,))
            selection.clear()
            selection.mode = SelectionMode.VERTEX
            selection.add(kept)
            if self.viewport is not None:
                self.viewport.on_selection_changed()

        try:
            outcome = self._mesh_transaction(COLLAPSE_LABEL, mutate, on_applied=residue)
        except CollapseRefused as exc:
            self._set_status(f"{COLLAPSE_LABEL}: {exc}")
            return False
        except SymmetryRefusal as exc:
            self._set_status(str(exc))
            return False
        if not outcome.changed:
            self._set_status(f"{COLLAPSE_LABEL}: nothing to do (no selected edge joins two points)")
            return False
        self._set_status(f"{COLLAPSE_LABEL}: {len(outcome.result)} point(s)")
        return True

    # -- Border Select / Cap (Manu 2026-10-25, keys PROVISIONAL) -------------------------

    def _border_select(self) -> bool:
        """B (`mirai.topology.border.border_select`): in vertex / edge mode the whole open border(s)
        the selection touches replace it; nothing selected = the border under the cursor, else every
        border of the mesh. In face mode the outline of the selected faces becomes the edge
        selection. A selection change like Shift+L, no History step."""
        selection = self.selection
        mesh = self.scene.mesh
        mode = selection.mode
        current = {
            SelectionMode.VERTEX: selection.vertices,
            SelectionMode.EDGE: selection.edges,
            SelectionMode.FACE: selection.faces,
        }[mode]
        valid = {
            SelectionMode.VERTEX: mesh.is_valid_vertex,
            SelectionMode.EDGE: mesh.is_valid_edge,
            SelectionMode.FACE: mesh.is_valid_face,
        }[mode]
        ids = {i for i in current if valid(i)}
        hovered = self._hovered_of_mode()
        if not ids and mode is not SelectionMode.FACE and hovered is not None:
            ids = {hovered}
            if not border_select(mesh, mode, ids)[1]:
                ids = set()
        if not ids and mode is SelectionMode.FACE:
            self._set_status(f"{BORDER_LABEL}: select faces (outline) or use 1/2 for holes")
            return False
        new_mode, found = border_select(mesh, mode, ids)
        if not found:
            self._set_status(f"{BORDER_LABEL}: no open border here")
            return False
        if new_mode is not mode:
            selection.clear()
            selection.mode = new_mode
        return self._apply_selection_step(BORDER_LABEL, found)

    def _hovered_of_mode(self):
        """The hovered element if it is a valid element of the active component mode, else None."""
        return hovered_of_mode(self.scene.mesh, self.selection)

    def _cap_command(self) -> bool:
        """Shift+B (`mirai.topology.border.apply_cap`): each closed border the selection (else the hovered
        element) touches is closed with one face, wound against its neighbours. One
        `MeshDeltaCommand`; mesh and history untouched on refusal. Residue (`PROVISIONAL`): the new
        faces in face mode, ready for T / W. Under symmetry the coordinator
        (`symmetry_declarations.CAP_COORDINATORS`) caps the mirror border too and splits a hole
        across the plane into two mirror faces along the seam."""
        selection = self.selection
        mesh = self.scene.mesh
        mode = selection.mode
        ids = {
            SelectionMode.VERTEX: selection.vertices,
            SelectionMode.EDGE: selection.edges,
            SelectionMode.FACE: selection.faces,
        }.get(mode)
        if not ids and self._hovered_of_mode() is not None:
            ids = {self._hovered_of_mode()}
        if not ids:
            self._set_status(f"{CAP_LABEL}: select or hover a border edge of the hole")
            return False
        coordinator = (
            symmetry_declarations.CAP_COORDINATORS.get(commands.CAP)
            if mesh.symmetry_definition is not None
            else None
        )
        sides = None
        if coordinator is not None:
            vertices_of = {
                SelectionMode.VERTEX: lambda v: (v,),
                SelectionMode.EDGE: mesh.edge_vertices,
                SelectionMode.FACE: mesh.face_vertices,
            }[mode]
            sides = residue_sides(mesh, ids, vertices_of)

        def mutate(mesh) -> list[FaceId]:
            if coordinator is not None:
                return coordinator(mesh, mode, set(ids))
            return apply_cap(mesh, mode, set(ids))

        def residue(new_faces) -> None:
            kept = {f for f in new_faces if mesh.is_valid_face(f)}
            if sides is not None:
                kept = on_residue_sides(mesh, kept, sides, mesh.face_vertices)
            selection.clear()
            selection.mode = SelectionMode.FACE
            selection.add(kept)
            if self.viewport is not None:
                self.viewport.on_selection_changed()

        try:
            outcome = self._mesh_transaction(CAP_LABEL, mutate, on_applied=residue)
        except CapRefused as exc:
            self._set_status(f"{CAP_LABEL}: {exc}")
            return False
        except SymmetryRefusal as exc:
            self._set_status(str(exc))
            return False
        if not outcome.changed:
            self._set_status(f"{CAP_LABEL}: nothing to do")
            return False
        self._set_status(f"{CAP_LABEL}: {len(outcome.result)} face(s)")
        return True

    def _notify_topology_changed(self) -> None:
        """Meldet dem Viewport eine Topologie-Änderung und richtet den Hover
        neu aus.

        Grund (WP-06 B6 fix, gefunden im Praxistest `C` → Split): Split und
        Connect entfernen die Edge-IDs, die sie ersetzen. War eine davon
        gehovert (oder selektiert), zeigt `selection.hovered` danach auf ein
        Element, das es nicht mehr gibt — im Praxistest crashte genau das den
        Draw-Loop (`KeyError: EdgeId(11)` in `mesh.edge_vertices`, siehe
        `viewport/overlay.py`). `_refresh_hover()` pickt am ruhenden Cursor im
        dann aktuellen Modus neu — dasselbe Muster wie nach Undo/Redo
        (`_undo_redo`). Ist kein Cursor bekannt, bleibt `selection.hovered`
        bewusst unangetastet; der Viewport überspringt die stale ID beim
        Aufbau der Overlays (AD-001: Gültigkeit wird über
        `mesh.is_valid_*()` geprüft, nie über die ID selbst).
        """
        self._pick_cache.invalidate()
        if self.viewport is not None:
            self.viewport.on_topology_changed()
        self._soft_preview_refresh()
        self._refresh_hover()

    # -- Knife session (WP-06 B7 / B7.1, AD-017; `controllers.knife` since AD-027 M3) ----------------------
    #
    # The session, its routing and its render data are `KnifeController` / `KnifeSession`'s; `C` begins it
    # (`_connect_command`), the slot routes its input. What stays here is the public read API.

    @property
    def knife_active(self) -> bool:
        """A Knife session is running (`C` with an empty selection)."""
        return self._knife.session is not None

    @property
    def knife_render_data(self) -> KnifeRenderData | None:
        """What the running session shows (headless), None without a session."""
        return self._knife.render_data()

    @property
    def knife_clock(self) -> Callable[[], float]:
        """The Knife's double-click clock (`time.monotonic`; injectable for headless tests)."""
        return self._knife.clock

    @knife_clock.setter
    def knife_clock(self, clock: Callable[[], float]) -> None:
        self._knife.clock = clock

    @property
    def knife_mirror_variant(self) -> str:
        """The provisional mirror preview variant of a symmetric Knife session (AD-SYM-03 slice 6c), kept across
        sessions of this app."""
        return self._knife.mirror_variant

    @knife_mirror_variant.setter
    def knife_mirror_variant(self, variant: str) -> None:
        self._knife.mirror_variant = variant

    def set_shift_held(self, held: bool) -> bool:
        """The window reports whether any Shift key is held (WP-KNIFE-01 UX2b).
        During a Knife session the hover preview at the known cursor follows it
        at once (the midpoint before the click); without a session, a cursor or
        while a button is held it is only stored. True = the preview changed."""
        held = bool(held)
        if held == self._shift_held:
            return False
        self._shift_held = held
        if self._orbit_virtual is not None:
            # V-1: Shift during a running Alt+LMB orbit snaps (and its release frees) the view at once.
            self._apply_orbit_virtual()
            self._camera_changed()
            return True
        if self._cursor is None or self.pointer.active:
            return False
        grabbed = self.interaction.grab(Modifiers(held, self._ctrl_held, self._alt_held))  # the Knife's preview
        return False if grabbed is PASS else grabbed

    # -- Display (WP-06 B5a) ----------------------------------------------------

    def _display_command(self, command: str) -> bool:
        if command == commands.TOGGLE_REFERENCE_GHOST:
            return self._objects.toggle_reference_ghost()
        if command == commands.TOGGLE_REGION_TINT:
            self.display.toggle_region_tint()
            self._apply_display()
            self._set_status(f"Region colours: {'on' if self.display.region_tint else 'off'}")
            return True
        if command in (commands.CYCLE_LIGHT_PRESET, commands.TOGGLE_LIGHT_SPACE):
            if command == commands.CYCLE_LIGHT_PRESET:
                self.display.cycle_light_preset()
            else:
                self.display.toggle_light_space()
            self._apply_display()
            self._set_status(f"Light: {self.display.light_label}")
            return True
        if (
            command == commands.TOGGLE_WIREFRAME_OVERLAY
            and self.subdivision.enabled
            and self.display.show_faces
        ):
            # SubD view (Manu 2026-10-23, option A): Shift+D shows / hides the preview's cage or
            # isolines instead of the wire overlay (which the preview replaces while it is on).
            self.subdivision.toggle_lines()
            return True
        if command == commands.CYCLE_DISPLAY_MODE:
            self.display.cycle()
        elif command == commands.TOGGLE_WIREFRAME_OVERLAY:
            self.display.toggle_wireframe_overlay()
        else:
            self.display.set_mode(_SET_DISPLAY_MODES[command])
        self._apply_display()
        self._set_status(f"Display: {self.display.label}")
        return True

    # -- Worklight and Look rows (AD-024 §8, `PROVISIONAL`) ------------------------------

    def set_light(self, **changes) -> bool:
        """The edit path of the Worklight (keys now, the GUI later): any `LightRig` field, clamped to
        the Shading Lab's ranges (`DisplayState.set_light`). View state - no Undo step, not saved. True
        = the light changed; the viewport gets it at once (a uniform update at draw time, AD-018)."""
        before = self.display.light_rig
        if self.display.set_light(**changes) == before:
            return False
        if self.viewport is not None:
            self.viewport.set_light(self.display.light_rig)
        return True

    def step_light(self, row_id: str, direction: int, fine: bool = False) -> bool:
        """One value step of the Look row `row_id` (`look_controls.LIGHT_ROWS`, the Lab's steps);
        `direction` -1 / +1. A row that does not apply (fill off / coupled) is refused with a status
        line. True = the light changed."""
        row = light_row(row_id)
        rig = self.display.light_rig
        if not row.applies(rig):
            self._set_status(f"Light: {row.label} inaktiv - {row.inactive_reason}")
            return False
        stepped = row.step(rig, direction, fine)
        changed = self.set_light(
            **{name: value for name, value in stepped.to_dict().items() if getattr(rig, name) != value}
        )
        suffix = "" if changed else " (Grenze)"
        self._set_status(f"Light: {row.label} {row.format(self.display.light_rig)}{suffix}")
        return changed

    # -- Object material (AD-024 §6/§7, `PROVISIONAL` keys; `controllers.objects` since AD-027 M7) --------------

    def set_object_material(self, **changes) -> bool:
        """The edit path of the object material (keys now, the GUI later): any of `base_color`,
        `specular`, `glossiness`, clamped to [0, 1], set on every target (the selected objects in `4`, the edit
        object in `1/2/3`); one Undo step. True = a material changed. An object without a material starts from the
        default look."""
        return self._objects.set_material(**changes)

    def step_object_material(self, row_id: str, direction: int, fine: bool = False) -> bool:
        """One value step of the material row `row_id` on every target, each from its own values
        (`look_controls.MATERIAL_ROWS`); one Undo step. True = a material changed."""
        return self._objects.step_material(row_id, direction, fine)

    # -- Look rows (AD-024 §6/§8) ------------------------------------------------------------

    @property
    def look_row(self) -> LookRow | MaterialRow:
        """The row the arrow keys edit."""
        return LOOK_ROWS[self._look_row_index]

    @property
    def look_text(self) -> str:
        """The active row and its value (HUD, status line). A material row shows the object it reads."""
        row = self.look_row
        if isinstance(row, MaterialRow):
            obj = self._objects.material_preview()
            if obj is None:
                return f"{row.label} (kein Objekt gewählt)"
            values = editable_material(obj, self.display.surface_finish)
            text = f"{row.label} {row.format(values)} ({obj.name})"
            return text if row.applies(values) else f"{text} (inaktiv)"
        rig = self.display.light_rig
        text = f"{row.label} {row.format(rig)}"
        return text if row.applies(rig) else f"{text} (inaktiv)"

    def _look_command(self, command: str) -> bool:
        if command in (commands.LOOK_ROW_PREV, commands.LOOK_ROW_NEXT):
            step = -1 if command == commands.LOOK_ROW_PREV else 1
            self._look_row_index = (self._look_row_index + step) % len(LOOK_ROWS)
            self._set_status(f"Look: {self.look_text}")
            return True
        direction = -1 if command in (commands.LOOK_VALUE_DEC, commands.LOOK_VALUE_DEC_FINE) else 1
        fine = command in (commands.LOOK_VALUE_DEC_FINE, commands.LOOK_VALUE_INC_FINE)
        row = self.look_row
        if isinstance(row, MaterialRow):
            return self.step_object_material(row.id, direction, fine)
        return self.step_light(row.id, direction, fine)

    def _subd_command(self, command: str) -> bool:
        """SubD preview keys (2026-10-23, `mirai.subdivision`, `PROVISIONAL`): view state only - no
        mesh change, no History, no Undo step. Refused visibly while an interaction owns the keys
        (W/E/R/T/G, a drag selection, the Knife): a running gesture keeps the view it began with."""
        owner = self.interaction_owner
        if owner == "paint" and not self._paint_room.stroking:
            owner = None  # AD-037 P-10: the Paint Room paints on whatever is shown, SubD on or off
        if owner == "weight" and not self._weight_room.stroking:
            owner = None  # AD-041: the Weight Room keeps SubD as it is (R-1)
        if owner == "brush" and not self._brush.held:
            owner = None  # Brush Mode: V stays reachable between strokes; the stroke's surface is fixed while a key is held
        if owner is not None or self._pointer_tools.drag_select is not None:
            self._set_status(f"SubD: ignoriert — {owner or 'Auswahl'} läuft")
            return False
        return self.subdivision.run(command)

    def _apply_display(self) -> None:
        """E36: `DisplayState` → Grundwerte für `Viewport.set_display` (der
        Viewport kennt kein `DisplayState`). WP-06 B8: the pick cache's
        occlusion pre-filter depends on `show_faces` - invalidated on every
        display-mode change, including the initial one from `init_scene()`."""
        self._pick_cache.invalidate()
        if self.viewport is None:
            return
        self.viewport.set_display(
            show_faces=self.display.show_faces,
            show_edges=self.display.show_edges,
            flat=self.display.mode is DisplayMode.FLAT_SHADED,
        )
        self.viewport.set_region_tint(self.display.region_tint or self._uv_check is not None)  # AD-037: the UV check
        self.viewport.set_light(self.display.light_rig)
        self.viewport.set_eye_display(
            preview=self.display.eye_preview,
            reflection=self.display.eye_reflection,
            refraction=self.display.eye_refraction,
            tier=self.display.eye_tier,
        )
        if self.viewport.set_surface_finish(self.display.surface_finish):
            # The global finish resets every entry; the objects' own materials go back on (AD-024 §4).
            self._objects.sync_views()
        self.subdivision.set_faces_shown(self.display.show_faces)

    # -- Tasten (WP-06 B3) ------------------------------------------------------

    @property
    def _gesture(self) -> GestureSession | None:
        """The held gesture in the slot (`controllers.gestures`), else None."""
        return self._gestures.session

    @property
    def move_armed(self) -> bool:
        """Move-Taste gehalten (scharf oder bereits laufend)."""
        return self.transform_command == commands.MOVE

    @property
    def move_interacting(self) -> bool:
        """Move läuft (erste Mausbewegung nach dem Scharfschalten erfolgt)."""
        return self.move_armed and self.transform_interacting

    @property
    def move_target(self) -> frozenset[VertexId]:
        """Beim Scharfschalten fixierte Ziel-Vertices (leer = nicht scharf)."""
        return self.transform_target if self.move_armed else frozenset()

    @property
    def transform_command(self) -> str | None:
        """Scharf geschalteter Hold-Key-Transform (MOVE/ROTATE/SCALE, seit WP-06 B9
        auch EXTRUDE; None = keiner)."""
        gesture = self._gesture
        return None if gesture is None else gesture.command

    @property
    def transform_interacting(self) -> bool:
        """Der scharfe Transform läuft (erste Mausbewegung erfolgt)."""
        gesture = self._gesture
        return gesture is not None and gesture.begun

    @property
    def transform_target(self) -> frozenset[VertexId]:
        """Beim Scharfschalten fixierte Ziel-Vertices (leer = nicht scharf)."""
        gesture = self._gesture
        return frozenset() if gesture is None else gesture.target

    @property
    def transform_space(self) -> str | None:
        """`space` der laufenden Geste, fix ab `begin()` (None = frei bzw.
        keine Geste)."""
        gesture = self._gesture
        return None if gesture is None else gesture.space

    @property
    def transform_orientation(self) -> str:
        """`world` or `normal` (WP Toolbox Gaps C1): the frame the axis constraints and the gizmo use."""
        return self._gestures.orientation

    @property
    def axis_constraint(self) -> str | None:
        """Achsen-/Ebenen-Constraint als `space`-String (None = frei); one-shot or sticky (`constraint_mode`)."""
        return self._gestures.axis_constraint

    @property
    def constraint_mode(self) -> str:
        """How long a constraint lives: `gestures.CONSTRAINT_ONE_SHOT` (default) or `CONSTRAINT_STICKY`."""
        return self._gestures.constraint_mode

    @constraint_mode.setter
    def constraint_mode(self, mode: str) -> None:
        self._gestures.constraint_mode = mode

    @property
    def soft_settings(self) -> SoftSettings:
        """The sticky Soft Selection settings (immutable; `enabled` False = off)."""
        return self._soft

    @property
    def interaction_owner(self) -> str | None:
        """Which of `Application`'s own interactions owns the keys right now
        (AD-013 H2 addendum, H2-R2): `"transform"` while W/E/R (and, WP-06 B9, T =
        Extrude - the same hold-key family, no new value) is armed or running,
        `"knife"` during a Knife session, `"resymmetrize"` while the Re-Symmetrize
        preview is open (AD-SYM-04 A3), else None: the slot's session (AD-027 §3.2). Camera gestures
        (orbit, pan, zoom) own no keys and are never an owner."""
        return self.interaction.owner

    @property
    def hover_suspended(self) -> bool:
        """H2 (AD-013 H2 addendum, review CLAUDE-001 F3): while True the
        selection hover stays cleared on every hover path (motion, zoom, the
        refreshes after Undo/Redo, commit, cancel and `apply_mesh_change`),
        because they all go through `_update_hover`. The cursor is still
        tracked. Default False; `src/main.py` never sets it. The Knife hover
        is not affected. The app's own Re-Symmetrize preview pauses the hover
        without it (`_update_hover`)."""
        return self._hover_suspended

    @hover_suspended.setter
    def hover_suspended(self, value: bool) -> None:
        value = bool(value)
        if value == self._hover_suspended:
            return
        self._hover_suspended = value
        if value:
            self._set_hovered(None)
        else:
            # Re-pick at the last cursor, as after a zoom.
            self._refresh_hover()

    def key_press(self, input: Input) -> bool:
        """Taste gedrückt (`input.kind == "key"`), aufgelöst über die Bindings
        (GLOBAL; während einer Knife-Session zuerst KNIFE_CONTEXT). True = der
        Druck hat etwas bewirkt. Ein von `command_gate` abgelehntes Command
        (H2) postet den Ablehnungstext und gibt False zurück; die Knife-Session
        liegt davor und wird nie gegatet."""
        self.flush_hover()
        grabbed = self.interaction.grab(KeyPress(input))  # the Knife, the Re-Symmetrize preview
        if grabbed is not PASS:
            return grabbed
        command = self._resolve_key(input)
        refusal = self.can_run(command, RunContext("key", input))
        if refusal is not None:
            return self._refused(refusal)
        return self._key_command(command, input)

    def _resolve_key(self, input: Input) -> str | None:
        """A key's command: global, then the SubD keys (context "subd"), the morph keys (context "morph") and the Brush Mode
        toggle (context "brush") only where the global context binds nothing; I is Inset in face mode. The brush keys
        themselves are the Brush Mode session's (it resolves them first, like the Knife its context)."""
        command = self.bindings.command_for(input)
        if command is None:
            subd = self.bindings.command_for(input, SUBD_CONTEXT)
            if subd in SUBD_COMMANDS:
                command = subd
            else:
                morph = self.bindings.command_for(input, MORPH_CONTEXT)
                if morph in MORPH_COMMANDS:
                    command = morph
                elif self.bindings.command_for(input, BRUSH_CONTEXT) == commands.BRUSH_MODE_TOGGLE:
                    command = commands.BRUSH_MODE_TOGGLE  # Alt+B: the Brush Mode's own context (the brush keys never)
        if command == commands.LOOP_INSERT and self.selection.mode is SelectionMode.FACE:
            command = commands.INSET  # I: Loop Insert in edge mode, Inset in face mode (2026-10-29, Blender)
        return command

    def _key_command(self, command: str | None, input: Input) -> bool:
        """A key's command after `can_run` let it through (AD-027 M2): its handler from the table (§3.4)."""
        handler = self._handlers.get(command)
        return False if handler is None else handler(command, RunContext("key", input), None)

    def key_release(self, input: Input) -> bool:
        """Taste losgelassen. True = das Loslassen hat etwas bewirkt.

        Loslassen der Transform-Taste committet, wenn seit dem Scharfschalten
        eine Mausbewegung kam; ein bloßes Antippen entschärft nur (E21). Loslassen der
        Lasso-Taste beendet den Lasso-Modus (ein laufender Lasso-Drag läuft bis zum LMB-Release)."""
        # The hold keys end on their own key's release (AD-027 §3.2), in this order: two holds may share a key
        # value (other modifiers), the first one here lets go.
        tools = self._pointer_tools
        for hold in (tools.lasso, tools.pivot, self._morph.weight_hold, tools.light):
            if hold.key is not None and input.value == hold.key:
                return hold.release()
        return self.interaction.handle(KeyRelease(input)) is True  # the held gesture's key: its commit

    @property
    def tweak_running(self) -> bool:
        """True while W/E/R is held for a gesture (armed or begun): the user-facing "Tweak" (Manu A2, 2026-10-28) -
        not a gizmo drag (LMB) and not T / G / S."""
        gesture = self._gesture
        return gesture is not None and gesture.key != TWEAK_KEY and gesture.command in TWEAK_TRANSFORMS

    def _transform_arm(self, command: str, key: str) -> bool:
        """Arm a hold-key gesture (E21/E28; `controllers.gestures`). Refused while one is held already."""
        if self._gesture is not None or self.viewport is None:
            return False
        origin = self._gestures.origin(key)
        if self._skeleton.pose_mode and command in TWEAK_TRANSFORMS:
            return self._skeleton.arm_bone_gesture(command, key, origin)  # W/E/R pose the current bone (AD-028 §8.4)
        if command == commands.EXTRUDE:
            return self._gestures.arm_extrude(key, origin)
        if command == commands.LOOP_SLIDE:
            return self._gestures.arm_slide(key, origin)
        if command == commands.SURFACE_SLIDE:
            return self._gestures.arm_surface_slide(key, origin)
        if command in SMOOTH_COMMANDS:
            return self._gestures.arm_smooth(command, key, origin)
        if command in DEFORM_COMMANDS:
            return self._gestures.arm_deform(command, key, origin)
        if command == commands.INSET:
            return self._gestures.arm_inset(key, origin)
        if command == commands.BEVEL:
            return self._gestures.arm_bevel(key, origin)
        if self.selection.mode is SelectionMode.OBJECT:
            return self._objects.arm_gesture(command, key, origin)
        return self._gestures.arm_transform(command, key, origin)

    def _session_switch(self, command: str) -> bool:
        """The session switches of the 2026-10-28 practical test (not saved, `PROVISIONAL` keys): one-shot <->
        sticky constraints, and the gizmo size S -> M -> L. State only, allowed at any time."""
        if command == commands.CONSTRAINT_MODE_TOGGLE:
            return self._gestures.toggle_constraint_mode()
        names = list(_gizmo.GIZMO_SIZES)
        self.gizmo_size_name = names[(names.index(self.gizmo_size_name) + 1) % len(names)]
        self._set_status(f"Gizmo size: {self.gizmo_size_name} (session setting)")
        self._refresh_hover()
        return True

    @property
    def cursor_wrap_active(self) -> bool:
        """True while the window should warp the pointer across the viewport edge (a running transform;
        a reusable gate for later slider drags)."""
        return self._gesture is not None

    def cursor_wrapped(self, jump_x: float, jump_y: float) -> None:
        """The window moved the pointer by (jump_x, jump_y) to the opposite edge. Gestures run on deltas (the
        warp's own event is swallowed), so only the stored cursor follows."""
        if self._cursor is not None:
            self._cursor = (self._cursor[0] + jump_x, self._cursor[1] + jump_y)

    def set_alt_held(self, held: bool) -> bool:
        """The window reports whether any Alt key is held. During a transform, motion then navigates
        (`_navigate_during_transform`); during a Box / Lasso drag it switches the release to select
        through the mesh (`selection_through`); otherwise it is only stored. True = the state changed."""
        held = bool(held)
        if held == self._alt_held:
            return False
        self._alt_held = held
        if not held and not self.pointer.active:
            self._orbit_anchor = None  # the Alt-orbit during a transform has no button release: Alt up ends it
        return True

    def set_ctrl_held(self, held: bool) -> bool:
        """The window reports whether any Ctrl key is held. Ctrl = snap in a running transform (a Tweak needs
        Ctrl let go once first); the snap shows at once. True = the transform changed."""
        held = bool(held)
        if held == self._ctrl_held:
            return False
        self._ctrl_held = held
        if self._brush.session is not None:
            self._brush.refresh_ring()  # the ring is dashed while Ctrl turns Inflate / Pinch around
        return self._gestures.ctrl_changed(held)

    # -- Soft Selection settings (WP-SOFT-01 S2a, AD-020, PROVISIONAL) ------------------

    # -- Mask Geometry (`mirai.mask`) ----------------------------------------------

    @property
    def _mask(self) -> VertexMask:
        """The edit object's mask (each object keeps its own: its IDs mean nothing on another mesh)."""
        return self._masks.setdefault(self.scene.edit_object_id, VertexMask())

    @property
    def _hidden_owner(self) -> ObjectId:
        """Whose hidden set the edit object shows: the document object - the base while its morph target's editing view
        is open (Manu 2026-11-04, I2 "share one visibilty": the view is ID-identical, Base and Target hide the same
        geometry), else the edit object. Other objects keep their own sets."""
        return self._morph.document_object.id

    @property
    def _hidden(self) -> HiddenSet:
        return self._hiddens.setdefault(self._hidden_owner, HiddenSet())

    def _mask_values(self, seeds: Iterable[VertexId] = ()) -> dict[VertexId, float]:
        """The mask a gesture on `seeds` begins with (stale IDs dropped, symmetric pairs protected alike); `{}` = none.
        Hidden vertices count as fully masked: nothing the artist cannot see is moved. With Mask by Polygroup on,
        everything outside the seeds' groups is masked too, for this gesture only (`mirai.regions.group_lock`)."""
        hidden = self._hidden
        mesh = self.scene.mesh
        locked: set[VertexId] = set()
        if self.group_mask and mesh.face_regions is not None:
            seeds = set(seeds)
            if seeds and mesh.symmetry_definition is not None:
                seeds |= mirrored_selection(mesh, seeds)  # the mirror side's group is free as well
            locked = face_regions_api.group_lock(mesh, seeds)
        if not self._mask and not hidden and not locked:
            return {}
        # Hidden vertices - also a corner whose faces are all hidden - are fully masked; a corner a visible face
        # still uses moves with it (Blender).
        return effective_mask(mesh, self._mask, extra_full=hidden.resolve(mesh).vertices | locked)

    def _mask_changed(self, status: str) -> bool:
        self._mask.prune(self.scene.mesh)
        self._mask_push()
        self._set_status(status)
        return True

    def _mask_push(self) -> None:
        """The mask overlay shows the edit object's mask without its hidden vertices."""
        if self._mask_overlay is None:
            return
        hidden = self._hidden.resolve(self.scene.mesh).vertices
        values = {v: m for v, m in self._mask.values().items() if v not in hidden}
        self._mask_overlay.set_values(values)
        if self.viewport is not None:
            self.viewport.on_vertices_moved(set(values))  # re-syncs the overlay

    # -- Hide / Isolate (`mirai.hidden`) --------------------------------------------

    def _hidden_push(self) -> None:
        """Everything that draws or picks learns the hidden set; the selection never keeps a hidden element."""
        mesh = self.scene.mesh
        hidden = self._hidden
        hidden.prune(mesh)
        vertices, faces = hidden.vertices(), hidden.faces()
        if self.viewport is not None:
            self.viewport.set_hidden(vertices, faces, hidden.resolve(mesh))
        self._pick_cache.set_hidden(vertices, faces)
        self._prune_hidden_selection()
        self._mask_push()
        self._soft_preview_refresh()

    def _prune_hidden_selection(self) -> None:
        hidden = self._hidden
        if not hidden:
            return
        mesh = self.scene.mesh
        resolved = hidden.resolve(mesh)
        selection = self.selection
        selection.vertices = {v for v in selection.vertices if v not in resolved.vertices}
        selection.edges = {e for e in selection.edges if mesh.is_valid_edge(e) and e not in resolved.edges}
        selection.faces = {f for f in selection.faces if mesh.is_valid_face(f) and f not in resolved.faces}
        h = selection.hovered
        if (  # IDs of different kinds compare equal as ints: test the kind first
            (isinstance(h, VertexId) and h in resolved.vertices)
            or (isinstance(h, EdgeId) and h in resolved.edges)
            or (isinstance(h, FaceId) and h in resolved.faces)
        ):
            selection.hovered = None

    def _hidden_refusal(self, command: str) -> str | None:
        """The refusal text (`can_run` stage 5) if `command` would rewrite geometry the artist has hidden: the
        selection (else the hovered element) touches a hidden vertex, or - the Knife, `C` with nothing
        selected - anything is hidden at all. Cheap exit when nothing is hidden. Pure (reads, never creates,
        the edit object's `HiddenSet`)."""
        hidden = self._hiddens.get(self._hidden_owner)
        if not hidden or self.selection.mode is SelectionMode.OBJECT:
            return None
        mesh = self.scene.mesh
        selection = self.selection
        vertices = set(resolve_selection_vertices(mesh, selection, selection.mode))
        if not vertices and selection.hovered is not None and command != commands.CONNECT:
            vertices = set(element_vertices(mesh, selection.hovered))
        if not vertices:
            if command != commands.CONNECT:
                return None  # the command's own "nothing selected" refusal speaks
            text = "Knife"
        elif touches_hidden(mesh, hidden, vertices):
            text = "Topology edit"
        else:
            return None
        return f"{text}: hidden geometry in the way (Alt+H shows all)"

    def _hide_command(self, command: str) -> bool:
        """Ctrl+H / Ctrl+Shift+H / Alt+H: hide the selection, isolate it (hide everything else), show all.
        No History, no mesh change; the selection loses what became hidden. Refused during a running gesture.
        Face mode hides exactly the selected faces (Manu 2026-11-04, I1 "Hide exactly the selected Polygons"): a
        neighbour that shares a corner stays whole. Vertex and edge mode hide the selected vertices (a face or edge
        with one of them goes)."""
        if self._gesture is not None:
            return False
        mesh = self.scene.mesh
        hidden = self._hidden
        if command == commands.SHOW_ALL:
            if not hidden:
                self._set_status("Nothing is hidden")
                return False
            count = hidden.describe()
            hidden.show_all()
            self._hidden_push()
            self._set_status(f"Shown all ({count})")
            return True
        selection = self.selection
        if selection.mode is SelectionMode.FACE:
            faces = {f for f in selection.faces if mesh.is_valid_face(f)}
            if not faces:
                self._set_status("Hide: select faces first (Ctrl+H)")
                return False
            if mesh.symmetry_definition is not None:
                faces |= mirrored_faces(mesh, faces)  # a pair is hidden together
            return self._hide_faces(command, faces)
        target = set(resolve_selection_vertices(mesh, selection, selection.mode))
        if not target:
            self._set_status("Hide: select vertices first (Ctrl+H)")
            return False
        if mesh.symmetry_definition is not None:
            target |= mirrored_selection(mesh, target)  # a pair is hidden together
        return self._hide_vertices(command, target)

    def _hide_vertices(self, command: str, target: set[VertexId]) -> bool:
        """Hide or isolate the vertices `target` (vertex and edge mode)."""
        mesh = self.scene.mesh
        hidden = self._hidden
        if command == commands.ISOLATE_SELECTION:
            hidden.isolate(mesh, target)
            label = f"Isolated {len(target)} points"
        else:
            hidden.hide(target)
            label = f"Hid {len(target)} points"
        return self._hide_applied(label)

    def _hide_faces(self, command: str, faces: set[FaceId]) -> bool:
        """Hide or isolate exactly the faces `faces` (face mode, the group isolate / hide)."""
        mesh = self.scene.mesh
        hidden = self._hidden
        if command == commands.ISOLATE_SELECTION:
            hidden.isolate_faces(mesh, faces)
            label = f"Isolated {len(faces)} faces"
        else:
            hidden.hide_faces(faces)
            label = f"Hid {len(faces)} faces"
        return self._hide_applied(label)

    def _hide_applied(self, label: str) -> bool:
        hidden = self._hidden
        if hidden.hides_everything(self.scene.mesh):
            hidden.show_all()  # nothing visible is a trap: refuse instead
            self._hidden_push()
            self._set_status("Hide: everything would be hidden")
            return False
        self._hidden_push()  # a hidden element leaves the selection; Isolate keeps what it isolated
        self._set_status(f"{label} ({hidden.describe()} hidden, Alt+H shows all)")
        return True

    def _mask_command(self, command: str) -> bool:
        """Ctrl+M / Ctrl+Shift+M / Alt+Shift+M: mask the selection (or unmask it when it is fully masked),
        invert, clear. No History, no selection or mesh change; refused during a running gesture."""
        if self._gesture is not None:
            return False
        mesh = self.scene.mesh
        if command == commands.MASK_CLEAR:
            self._mask.clear()
            return self._mask_changed("Mask cleared")
        if command == commands.MASK_INVERT:
            self._mask.invert(mesh)
            return self._mask_changed(f"Mask inverted: {len(self._mask.full())} points masked")
        selection = self.selection
        target = set(resolve_selection_vertices(mesh, selection, selection.mode))
        if not target:
            self._set_status("Mask: select vertices first (Ctrl+M)")
            return False
        selected = frozenset(target)
        if mesh.symmetry_definition is not None:
            target |= mirrored_selection(mesh, target)  # a pair is masked together
        return self._mask_vertices(target, decide_by=selected)

    def _mask_vertices(self, target: set[VertexId], decide_by: frozenset[VertexId] | None = None) -> bool:
        """Mask `target`, or unmask it when it is already fully masked (Ctrl+M and the region mask). `decide_by` is
        what the toggle looks at: the selection itself, not its mirror partners - a side masked before symmetry was
        switched on would otherwise make Ctrl+M on a masked selection mask the other side instead of unmasking."""
        if (target if decide_by is None else decide_by) <= self._mask.full():
            self._mask.set(target, 0.0)
            return self._mask_changed(f"Unmasked {len(target)} points ({len(self._mask.full())} masked)")
        self._mask.set(target)
        return self._mask_changed(f"Masked {len(target)} points ({len(self._mask.full())} masked)")

    # -- Saved regions (`mirai.regions`, AD-REGIONS-01) -----------------------------------

    @property
    def active_region(self) -> str | None:
        """The active group: the one last made, picked or clicked; when that one is gone (Undo, Delete) the last group
        in the list; None without groups."""
        regions = self.scene.mesh.face_regions
        if regions is None:
            return None
        name = self._active_regions.get(self.scene.edit_object_id)
        if name is not None and regions.get(name) is not None:
            return name
        return regions.regions[-1].name

    def _set_active_region(self, name: str) -> None:
        self._active_regions[self.scene.edit_object_id] = name

    @property
    def region_count(self) -> int:
        """How many groups the edit mesh has (read-only, for the HUD)."""
        regions = self.scene.mesh.face_regions
        return 0 if regions is None else len(regions.regions)

    def _push_region_tints(self) -> None:
        """The regions' colours go to the viewport whenever the edit mesh's `face_regions` value (or the mesh, or
        the viewport) changed: assign, Undo / Redo, load and Knife rollback all replace that value."""
        if self.viewport is None:
            return
        mesh = self.scene.mesh
        seen = self._tints_seen
        if self._uv_check is not None:  # AD-037: while the UV check shows, its faces take the region colours' place
            health = self._current_uv_check().health
            if seen is not None and seen[0] is mesh and seen[1] is health and seen[2] is self.viewport:
                return
            self._tints_seen = (mesh, health, self.viewport)
            self.viewport.set_face_tints(uv_check_tints(health))
            return
        if seen is not None and seen[0] is mesh and seen[1] is mesh.face_regions and seen[2] is self.viewport:
            return
        self._tints_seen = (mesh, mesh.face_regions, self.viewport)
        self.viewport.set_face_tints(face_regions_api.region_tints(mesh))

    # -- UV check (AD-037 Phase 1a) ---------------------------------------------------------------------------------

    @property
    def uv_check_on(self) -> bool:
        return self._uv_check is not None

    def toggle_uv_check(self) -> bool:
        """The UV check of the edit object on / off (SPACE menu row; no key until Manu's "Taste passt"): read-only,
        no Undo step. On: the status line names faces without UVs, without UV area, overlapping or outside 0-1, the
        UV islands and the texel-density spread (`mirai.paint.uv_health`), and those faces are coloured in the
        viewport in place of the region colours (red: no UVs / no UV area, orange: overlapping, violet: outside 0-1).
        It follows topology and UV edits and the edit-object switch while on. Returns the new state."""
        if self._uv_check is not None:
            self._uv_check = None
            self._apply_display()
            self._set_status("UV check: off")
            return False
        self._uv_check = UVCheckState.of(self.scene.mesh)
        self._apply_display()
        self._set_status(self._uv_check.health.status_line())
        return True

    def uv_health(self):
        """The edit object's current `UVHealth` (computed now when the check is off)."""
        return self._current_uv_check().health if self._uv_check is not None else uv_health_api.check(self.scene.mesh)

    def _current_uv_check(self) -> "UVCheckState":
        state = self._uv_check
        if state.mesh is not self.scene.mesh or state.stale():
            state = UVCheckState.of(self.scene.mesh)
            self._uv_check = state
        return state

    @property
    def active_region_faces(self) -> int:
        """How many faces the active group still has (read-only, for the HUD)."""
        name = self.active_region
        return 0 if name is None else len(face_regions_api.live_faces(self.scene.mesh, name))

    def _region_summary(self, name: str) -> str:
        mesh = self.scene.mesh
        live = len(face_regions_api.live_faces(mesh, name))
        lost = face_regions_api.lost_count(mesh, name)
        text = f"{name}: {live} faces"
        if lost:
            text += f" ({lost} lost to topology edits)"
        return text

    def _region_command(self, command: str) -> bool:
        """Ctrl+G (new group), Shift+G / Shift+Alt+G (active group), Ctrl+Shift+G / Ctrl+Alt+G (add, remove),
        Ctrl+Alt+N (save as named set), Alt+G / Ctrl+Alt+Shift+G (select), Ctrl+Alt+H (isolate), Ctrl+Alt+M (mask),
        Ctrl+Alt+Backspace (delete). Edits of the stored groups are one Undo step (`_mesh_transaction`); select /
        isolate / mask only read them. Refused during a gesture."""
        if self._gesture is not None:
            return False
        mesh = self.scene.mesh
        if command == commands.GROUP_MASK_TOGGLE:
            self.group_mask = not self.group_mask
            self._soft_preview_refresh()
            self._set_status(
                "Mask by Polygroup: on (W/E/R, Smooth / Relax only move the groups of the selection or hover)"
                if self.group_mask else "Mask by Polygroup: off"
            )
            return True
        if command == commands.REGION_NEW:
            return self._region_edit(command, face_regions_api.new_group_name(mesh.face_regions))
        name = self.active_region
        if name is None:
            self._set_status("No groups yet (select faces, Ctrl+G makes a group)")
            return False
        if command in (commands.REGION_NEXT, commands.REGION_PREV):
            names = [r.name for r in mesh.face_regions.regions]
            step = 1 if command == commands.REGION_NEXT else -1
            name = names[(names.index(name) + step) % len(names)]
            self._set_active_region(name)
            self._set_status(f"Active group {names.index(name) + 1}/{len(names)}: {self._region_summary(name)}")
            return True
        if command in (commands.REGION_ADD, commands.REGION_REMOVE):
            return self._region_edit(command, name)
        if command == commands.REGION_NAME:
            new = face_regions_api.next_name(mesh.face_regions, name)
            if new == name:
                self._set_status(f"{name}: every set name is taken")
                return False
            # AD-039 §9: the edit object's region material follows the rename in the same Undo step
            from . import lookdev_material
            from .scene_objects import ObjectLookCommand

            edit = self.scene.edit_object
            carried = lookdev_material.renamed_region(edit.look_regions, name, new)
            companion = None if carried == edit.look_regions else ObjectLookCommand(
                [(edit, edit.look_regions, carried)], f"Name {name} {new}", "look_regions")
            self._mesh_transaction(
                f"Name {name} {new}",
                lambda m: setattr(m, "face_regions", face_regions_api.renamed(m.face_regions, name, new)),
                moved_of=lambda _: set(),
                companion=companion,
            )
            if self._lookdev.area == name:
                self._lookdev.area = new
            self._set_active_region(new)
            self._set_status(f"{name} saved as {new} (Ctrl+Alt+N again: next name)")
            return True
        if command == commands.REGION_DELETE:
            self._mesh_transaction(
                f"Delete {name}",
                lambda m: setattr(m, "face_regions", face_regions_api.deleted(m.face_regions, name)),
                moved_of=lambda _: set(),
            )
            self._set_status(f"{name} deleted")
            return True
        faces = face_regions_api.live_faces(mesh, name)
        if not faces:
            self._set_status(f"{name}: no faces left")
            return False
        # Isolate and mask act on the whole group, hidden parts included (Isolate shows them again); only the
        # selection skips what is hidden. Isolate keeps exactly the group's faces (polygon-exact Hide).
        if command == commands.REGION_ISOLATE:
            return self._hide_faces(commands.ISOLATE_SELECTION, set(faces))
        if command == commands.REGION_MASK:
            return self._mask_vertices(face_regions_api.region_vertices(mesh, faces))
        selection = self.selection
        if selection.mode is SelectionMode.OBJECT:
            return False
        hidden = self._hidden
        faces = frozenset(f for f in faces if not hidden.is_hidden_face(mesh, f))
        elements = face_regions_api.elements_of(mesh, selection.mode, faces)
        if command == commands.REGION_SELECT:
            selection.set(elements)
        else:
            selection.add(elements)
        self._prune_hidden_selection()
        if self.viewport is not None:
            self.viewport.on_selection_changed()
        self._soft_preview_refresh()
        self._set_status(self._region_summary(name) + " selected")
        return True

    def _pick_face_at(self, x: float, y: float):
        """The face under (x, y) whatever the selection mode is (GPU ID buffer, else the CPU picker), else None."""
        face = self._gpu_pick(SelectionMode.FACE, x, y)
        if face is not _CPU:
            return face
        return pick_face(
            self._objects.edit_camera, self._query_mesh(), x, y, self.viewport_width, self.viewport_height,
            cache=self._pick_cache,
        )

    def _region_click(self, x: float, y: float) -> bool:
        """Shift+Ctrl+click (`commands.REGION_CLICK`, ZBrush-like, Manu 2026-10-25) on the groups G under the cursor:
        every group a hovered vertex or edge touches (a face: its group). Nothing hidden: G is isolated. G is all that
        is visible: the visibility inverts (the rest visible, G hidden). Something else is hidden already: G is hidden
        as well. Empty space shows everything. View state only: no History, no selection or mesh change. Ignored in
        object mode and during a gesture."""
        if self.viewport is None or self._gesture is not None or self.selection.mode is SelectionMode.OBJECT:
            return False
        mesh = self.scene.mesh
        hidden = self._hidden
        touched = face_regions_api.faces_around(mesh, self._pick(x, y))
        if not touched:
            face = self._pick_face_at(x, y)
            if face is None:
                return self._hide_command(commands.SHOW_ALL)
            touched = {face}
        touched = {f for f in touched if not hidden.is_hidden_face(mesh, f)}
        names = face_regions_api.regions_of_faces(mesh, touched, prefer=self.active_region)
        if not names:
            self._set_status("Face has no group (Ctrl+G makes the selection a group)")
            return False
        self._set_active_region(names[0])
        group: set[FaceId] = set()
        for name in names:
            group |= face_regions_api.live_faces(mesh, name)
        label = " + ".join(names)
        # Polygon-exact (Manu 2026-11-04, I1): the group's faces themselves are hidden or kept, so a neighbour that
        # shares its border stays whole and a group without interior vertices can be hidden too.
        if not hidden:
            hidden.isolate_faces(mesh, group)
            self._hidden_push()
            self._set_status(f"{label} isolated (Shift+Ctrl+click again inverts, on empty space shows all)")
            return True
        rest = [f for f in mesh.all_face_ids() if f not in group and not hidden.is_hidden_face(mesh, f)]
        if not rest:
            # G is everything that is visible: invert (the whole rest visible, only G hidden).
            hidden.show_all()
            hidden.hide_faces(group)
            if hidden.hides_everything(mesh):
                hidden.show_all()
                self._hidden_push()
                self._set_status(f"{label} is the whole mesh; everything is visible")
                return True
            self._hidden_push()
            self._set_status(f"{label} hidden, the rest is visible (Shift+Ctrl+click on empty space shows all)")
            return True
        hidden.hide_faces(group)
        self._hidden_push()
        self._set_status(f"{label} hidden ({hidden.describe()} hidden, Shift+Ctrl+click on empty space shows all)")
        return True

    def _region_edit(self, command: str, name: str) -> bool:
        """New group `name` from / add to / remove from group `name` the faces of the selection (all corners selected).
        A face is in one group: new and add take it out of its old group."""
        mesh = self.scene.mesh
        selection = self.selection
        if selection.mode is SelectionMode.OBJECT:
            return False
        if selection.mode is SelectionMode.FACE:
            faces = {f for f in selection.faces if mesh.is_valid_face(f)}
        else:
            faces = face_regions_api.faces_from_vertices(
                mesh, resolve_selection_vertices(mesh, selection, selection.mode)
            )
        if not faces:
            self._set_status("Group: select faces first")
            return False
        if mesh.symmetry_definition is not None:
            faces |= set(expand_faces(SymmetryIndex(mesh), faces).union)  # a pair belongs together
        if command == commands.REGION_REMOVE:
            change = lambda regions: face_regions_api.removed(regions, name, faces)  # noqa: E731
            verb = "removed from"
        else:
            add = command == commands.REGION_ADD
            change = lambda regions: face_regions_api.grouped(regions, name, faces, add=add)  # noqa: E731
            verb = "added to" if add else "grouped as"
        done = self._mesh_transaction(
            f"New {name}" if command == commands.REGION_NEW else name,
            lambda m: setattr(m, "face_regions", change(m.face_regions)),
            moved_of=lambda _: set(),
        )
        if not done.changed:
            self._set_status(f"{name}: no change")
            return False
        if command != commands.REGION_REMOVE:
            self._set_active_region(name)
        summary = self._region_summary(name) if face_regions_api.region_named(mesh, name) else f"{name} (now empty, gone)"
        self._set_status(f"{len(faces)} faces {verb} {summary}")
        return True

    def _soft_refresh_radius(self) -> None:
        """Recompute the world radius from the mesh's bounding radius for the current step
        (the one place that does it: switch-on, step change, scene load)."""
        _, bounding_radius = mesh_center_and_radius(self.scene.mesh)
        self._soft = self._soft.with_bounding_radius(bounding_radius)

    def _soft_command(self, command: str) -> bool:
        """O / Shift+wheel / Shift+O / Ctrl+O / Ctrl+wheel / Ctrl+Shift+wheel / Alt+O / Alt+Shift+O: change the sticky settings
        and post the full state. Never touches mesh, selection or history. False only for a
        radius or shape step that is already at the end of the list (clamped, no wrap) and
        changes nothing - the status line is posted anyway, so the end of the list is visible."""
        soft = self._soft
        changed = True
        if command == commands.SOFT_TOGGLE:
            self._soft = soft.toggled()
            if self._soft.enabled:
                self._soft_refresh_radius()
        elif command in (commands.SOFT_RADIUS_UP, commands.SOFT_RADIUS_DOWN) and self._gestures.soft_live():
            changed = self._gestures.radius_live(1 if command == commands.SOFT_RADIUS_UP else -1)
        elif command in (commands.SOFT_FLOW_LOOP, commands.SOFT_FLOW_RING):
            delta = 1 if command == commands.SOFT_FLOW_LOOP else -1
            if self._gestures.soft_live():
                changed = self._gestures.flow_live(delta)
            else:
                self._soft = soft.with_flow_step(delta)
                changed = self._soft != soft
        elif command in (commands.SOFT_RADIUS_UP, commands.SOFT_RADIUS_DOWN):
            step = soft.radius_step + (1 if command == commands.SOFT_RADIUS_UP else -1)
            step = max(0, min(step, len(RADIUS_STEPS_PERCENT) - 1))
            changed = step != soft.radius_step
            _, bounding_radius = mesh_center_and_radius(self.scene.mesh)
            self._soft = soft.with_radius_step(step, bounding_radius)
        elif command == commands.SOFT_CURVE_CYCLE:
            self._soft = soft.with_next_curve()
        elif command == commands.SOFT_METRIC_CYCLE:
            self._soft = soft.with_next_metric()
        elif command in (commands.SOFT_CURVE_SHAPE_ROUNDER, commands.SOFT_CURVE_SHAPE_SHARPER):
            # Rounder = smaller exponent = towards the front of the step list.
            delta = -1 if command == commands.SOFT_CURVE_SHAPE_ROUNDER else 1
            self._soft = soft.with_custom_shape_step(delta)
            changed = self._soft != soft
        elif command == commands.SOFT_BANDS_TOGGLE:
            self._soft = soft.with_bands_toggled()
        elif command == commands.SOFT_VIEW_MODE_CYCLE:
            self._soft = soft.with_next_view_mode()
        elif command == commands.SOFT_LOOK_CYCLE:
            # Colours only: applied at once, also mid-gesture (the weights and what is shown stay).
            self._soft = soft.with_next_look()
            self._soft_apply_look()
        if changed:
            self._soft_preview_refresh()
        status = self._soft.status_text()
        if command in (commands.SOFT_FLOW_LOOP, commands.SOFT_FLOW_RING):
            status += self._soft_flow_hint()
        self._set_status(status)
        return changed

    def _soft_flow_hint(self) -> str:
        """Status suffix for a flow step: says when the seeds give no Loop / Ring direction, so the field
        stays round (AD-020 "Loop / Ring flow": one vertex, one quad, a square block ...)."""
        gesture = self._gesture
        soft = (None if gesture is None else gesture.soft) or self._soft
        if soft.flow_ratio == 1.0 or soft.metric != "geodesic":
            return ""
        tool = self._gestures.live_tool()
        seeds = set(tool.soft_seeds) if tool is not None else self._soft_seeds()
        if not seeds or has_flow_direction(self.scene.mesh, seeds):
            return ""
        return " (no loop/ring direction here: round)"

    def _soft_apply_look(self) -> None:
        """Push the look (`SoftSettings.look`) to the influence sinks that exist."""
        for sink in (self._soft_overlay, self._soft_shading_overlay):
            if sink is not None and hasattr(sink, "set_look"):
                sink.set_look(self._soft.look)

    # -- Soft Selection bands (WP-SOFT-01 S2b, AD-020 §5, PROVISIONAL) -------------------
    #
    # The overlays only show; `Application` computes. Influence is computed here at most once
    # per triggering event (selection, mode, settings, scene load, Undo/Redo, topology change,
    # gesture end, and - since 2026-10-22 - a change of the hovered component while there is no
    # explicit selection) - never per mouse move over the same component: during a gesture the
    # display is the op's own weights (fixed at `begin()`), and the overlay merely re-reads the
    # live positions when the viewport syncs after `on_vertices_moved`. Two display modes
    # (vertex bands / face shading, `SoftSettings.view_mode`) are routed from the same weights;
    # only one is ever non-empty.

    @property
    def soft_bands(self) -> SoftBands:
        """The bands the window currently shows (`EMPTY_BANDS` = no band points; also in the
        face-shading mode)."""
        return self._soft_bands

    @property
    def soft_shading(self) -> dict[VertexId, float]:
        """The weights the face shading currently shows ({} = no shading; also in the bands mode)."""
        return dict(self._soft_shading)

    def _soft_show(self, weights: dict[VertexId, float] | None, mode: str | None = None) -> None:
        """Route `weights` (None = nothing to show) to the display mode `mode` (default: the active one)
        and clear the other, so bands and face shading are never visible together. Pushes only what
        changed."""
        mode = self._soft.view_mode if mode is None else mode
        bands = SoftBands.from_weights(weights) if weights and mode == "bands" else EMPTY_BANDS
        shading = dict(weights) if weights and mode == "faces" else {}
        if bands != self._soft_bands:
            self._soft_bands = bands
            if self._soft_overlay is not None:
                self._soft_overlay.set_bands(bands)
        if shading != self._soft_shading:
            self._soft_shading = shading
            if self._soft_shading_overlay is not None:
                self._soft_shading_overlay.set_weights(shading)

    # -- the weight view (GUI Phase A3, W1a; AD-028 §8.4 / §8.5 addendum, AD-020 §5 note; `PROVISIONAL`) -----------

    @property
    def weight_view(self) -> bool:
        """The weight view is on (session state: not saved, no History)."""
        return self._weight_view is not None

    @property
    def weight_share_computes(self) -> int:
        """How often the weight view computed the share since it was switched on (diagnostics: tests, probe)."""
        return 0 if self._weight_view is None else self._weight_view.computes

    @property
    def weight_view_text(self) -> str | None:
        """The HUD's "Weights" entry: None = the view is off; else the current bone's name, or "— (<why>)" when
        there is nothing to show. Read-only (no share is computed)."""
        if self._weight_view is None:
            return None
        target = self._weight_view_target()
        if isinstance(target, str):
            return f"— ({target})"
        return self._skeleton.bone_name(target[2])

    def _weight_view_target(self):
        """(mesh, skin layer, bone) the weight view shows, or the reason it shows nothing (a short text). In the
        morph target editing view the share is not shown on the target (`PROVISIONAL`: the view object is an unbound
        copy without layers, AD-025 §15 / AD-028 §5.2); at object level (`4`) nothing is shown either."""
        if self.morph_editing_target_name is not None:
            return "target view"
        if self.selection.mode is SelectionMode.OBJECT and not self._skeleton.pose_mode:
            return "object level"
        rig = self.scene.rig
        if rig is None or not rig.bones:
            return "no rig"
        bone = self._skeleton.current_bone
        if bone is None:
            return "no bone"
        mesh = self.scene.mesh
        lid = skin_layer(mesh)
        if lid is None:
            return f"no weights on {self.scene.edit_object.name!r}"
        return mesh, lid, bone

    def _shown_cage(self) -> SurfacePositions | None:
        """The deformed cage the window shows for the edit mesh (same IDs and topology; a `SurfacePositions`, O1): the
        skin stage's posed surface, else the morph mix; None = the rest shape. The face shading sits on it (GUI Phase A3)."""
        chain = self.surface_chain
        cage = None
        for stage in (self.morph.provider, self.skin.provider):
            if stage.surface_mesh is not None and chain.holds(stage):
                cage = stage.surface_mesh
        return cage

    def _weight_view_share(self) -> dict[VertexId, float]:
        """The current bone's share on the edit mesh ({} = nothing to show). Recomputed only when the mesh, its
        skin layer or the bone changed, or the mesh's layers / topology changed since the last read (its watch)."""
        target = self._weight_view_target()
        if isinstance(target, str) or self._weight_view is None:
            return {}
        return self._weight_view.get(*target)

    def _weight_view_follow(self) -> None:
        """A weight-view trigger the Soft triggers do not cover (the current bone: rig commands, a pose-mode pick, a
        scene load's skeleton reset): show the share again. An edit-object change needs none (`_hidden_push`)."""
        if self._weight_view is not None:
            self._soft_preview_refresh()

    def _weight_view_toggle(self) -> bool:
        """`WEIGHT_VIEW_TOGGLE`: the view on / off. Off = the Soft preview returns through its normal refresh. In
        component modes and pose mode (refused at object level, `4`)."""
        view = self._weight_view
        if view is None and self.selection.mode is SelectionMode.OBJECT and not self._skeleton.pose_mode:
            self._set_status("Weights view: in 1/2/3 or pose mode (5)")
            return False
        if view is None:
            self._weight_view = ShareCache()
        else:
            view.close()
            self._weight_view = None
        self._soft_preview_refresh()
        key = self._skeleton.key_text(commands.WEIGHT_VIEW_TOGGLE)
        if self._weight_view is None:
            soft = " - Soft preview back" if self._soft.enabled else ""
            self._set_status(f"Weights view off{soft}")
            return True
        what = self.weight_view_text
        hidden = " · Soft preview hidden" if self._soft.enabled else ""
        self._set_status(f"Weights view: {what}{hidden} ({key} = off)")
        return True

    def _soft_selection_seeds(self) -> set[VertexId]:
        selection = self.selection
        return set(resolve_selection_vertices(self.scene.mesh, selection, selection.mode))

    def _soft_seeds(self) -> set[VertexId]:
        """What the next W/E/R would use as the primary selection (`_transform_arm`): the armed
        target while a Move/Rotate/Scale is armed, else the explicit selection, else - with none -
        the vertices of the hovered component. An existing selection is never replaced by the
        hover."""
        gesture = self._gesture
        if gesture is not None and gesture.command in (commands.MOVE, commands.ROTATE, commands.SCALE):
            return set(gesture.target)
        seeds = self._soft_selection_seeds()
        if not seeds and self.selection.hovered is not None:
            seeds = element_vertices(self.scene.mesh, self.selection.hovered)
        return seeds

    def _soft_hover_changed(self) -> None:
        """The hovered component changed (identity, `_set_hovered`): with Soft on, shown and no
        explicit selection, the hover is the preview target. Not while a transform is armed or
        running (its target owns the display), and never for a pointer move over the same
        component."""
        soft = self._soft
        if not (soft.enabled and soft.bands_visible) or self._gesture is not None or self._weight_view is not None:
            return  # (the weight view owns the display: a hover changes nothing it shows)
        if self._soft_overlay is None and self._soft_shading_overlay is None:
            return
        if self._soft_selection_seeds():
            return  # the explicit selection is the target; hover is only the highlight
        self._soft_preview_refresh()

    def _soft_preview_refresh(self) -> bool:
        """Recompute the preview (E3). No-op without a sink, and while a running op owns the
        display. Soft off, hidden (`bands_visible` False) or no target (no selection and no hovered
        component) show nothing; under a symmetry definition the preview is the symmetric field
        (AD-SYM-04 D-5, slice SS3). The display mode (`view_mode`) only routes the same weights.
        True = weights are shown now (a hover-armed gesture then owns them, `GestureSession.soft_shown`).

        The weight view (GUI Phase A3, W1a) is the other display owner: while it is on, this routing point shows the
        current bone's share in the face shading instead (never the preview; False - a gesture does not own the
        share), so every trigger that ends here - and a gesture's end - returns to the share."""
        gesture = self._gesture
        if (self._soft_overlay is None and self._soft_shading_overlay is None) or (
            gesture is not None and gesture.soft_op_running
        ):
            return False
        if self._weight_room.session is not None:
            self._soft_show(None)  # AD-041 §5: the Weight Room's heatmap owns the display
            return False
        if self._brush.session is not None:
            self._soft_show(None)  # Brush Mode: the ring is the display, no Soft bands
            return False
        if self._weight_view is not None:
            self._soft_show(self._weight_view_share() or None, SHARE_VIEW_MODE)
            return False
        soft = self._soft
        # Hidden (S2d E7): no influence work for display, nothing shown.
        shown = soft.enabled and soft.bands_visible
        seeds = self._soft_seeds() if shown else None
        weights = self._soft_preview_weights(seeds) if seeds else None
        self._soft_show(weights)
        return weights is not None

    def _soft_preview_weights(self, seeds: set[VertexId]) -> dict[VertexId, float] | None:
        """The weights the next gesture's `begin()` computes for `seeds`, by the same function
        with the same arguments (preview == op weights, F9). Under a definition: the symmetric
        field, its correspondence from the shared report of the current geometry (the tool
        derives its own, equal one at `begin()`). None = nothing shown: a selection symmetric Soft
        refuses (D-2) shows none (`PROVISIONAL`), never plain Soft's field; the refusal itself
        is shown by the gesture, at `begin()`, as before."""
        soft = self._soft
        mesh = self.scene.mesh
        mask = self._mask_values(seeds)  # the same mask the tools apply at `begin()` (Mask Geometry, Hide, groups)
        seeds = unblocked(seeds, mask)
        if mesh.symmetry_definition is None:
            weights = compute_influence(
                mesh, seeds, soft.world_radius, metric=soft.metric, curve=soft.curve,
                curve_power=soft.curve_power, flow_ratio=soft.flow_ratio,
            )
            return mask_weights(weights, seeds, mask)
        correspondence = self._symmetry.reports.current(mesh).correspondence
        try:
            field = symmetric_influence(
                mesh, seeds, soft.world_radius, metric=soft.metric, curve=soft.curve,
                curve_power=soft.curve_power, correspondence=correspondence,
                flow_ratio=soft.flow_ratio,
            )
        except SoftSymmetryRefusal:
            return None
        return mask_symmetric_influence(field, mask).weights

    def _cancel(self) -> bool:
        """Esc = nur Abbrechen (B1 A3: kein Quit, E22). Laufender Transform →
        exakter Vorzustand ohne History; nur scharf → entschärfen; idle →
        nichts. Eine Box/Paint-Geste wird verworfen (Auswahl wie vor der Geste)."""
        room = self._paint_room.session
        if room is not None:
            return room.cancel()  # AD-037: Esc in the Paint Room undoes the running stroke only
        weights = self._weight_room.session
        if weights is not None:
            return weights.cancel()  # AD-041: Esc in the Weight Room rolls the running stroke back only
        brush = self._brush.session
        if brush is not None:
            return brush.cancel() or self.close_brush_mode()  # a key down: its stroke goes, the key latches; idle: leave
        drag = self._pointer_tools.drag_select  # (a drag selection and a held pivot never coexist)
        if drag is not None:
            return drag.cancel()
        claimed = self.interaction.claim(Command(commands.CANCEL, RunContext("key")))  # the Working Pivot
        if claimed is not PASS:
            return claimed
        chain = self._skeleton.chain
        if chain is not None:
            return chain.cancel()  # Esc ends the bone chain (the bones it made stay)
        gesture = self._gesture
        if gesture is None:
            return False
        if gesture.key == TWEAK_KEY:
            # The LMB is still down: the rest of this drag must not arm a new one.
            self._pointer_tools.swallow()
            gizmo = self._pointer_tools.gizmo_press
            if gizmo is not None and self._gestures.constraint_mode == CONSTRAINT_ONE_SHOT:
                # E2: the handle's axis was for this drag only; Esc keeps what was pending before the press.
                self._gestures.axis_constraint = gizmo.constraint_before
        return gesture.cancel()

    def _undo_redo(self, command: str) -> bool:
        can = self.history.can_undo() if command == commands.UNDO else self.history.can_redo()
        if not can:
            self._set_status(f"{command}: nothing to {command.lower()}")
            return False
        self._execute(command)
        # E23: `HistoryStack` bietet keinen öffentlichen Zugriff auf das
        # gerade rückgängig gemachte Command (und `core/history.py` ist
        # tabu) - daher der gröbere, aber für jedes Command korrekte Rebuild
        # statt `on_vertices_moved(ids)`. Selection-Restore und Ghost-Pruning
        # laufen bereits in `dispatch_command` (`_apply_undo_redo`), auch für
        # Aufrufer, die `dispatch_command(UNDO/REDO)` direkt statt über
        # `key_press` erreichen.
        if self._last_undo_redo_mesh_step:
            self._pick_cache.invalidate()
            if self.viewport is not None:
                self.viewport.on_topology_changed()
        self._set_status(command)
        self._refresh_hover()
        return True

    def _apply_undo_redo(self, command: str) -> None:
        """Führt `history.undo()`/`redo()` aus und stellt dabei die Selection
        wieder her (WP-06 B6 Follow-up, Artist-Entscheidung Manu 2026-09-28).

        `HistoryStack` (core, frozen) kennt kein Selection-Konzept; Application
        führt deshalb einen eigenen Mirror-Stack aus (before, after)-Snapshots,
        einen pro `history.push()`, den sie selbst über `_record_selection_
        history()` befüllt (Split/Edge Connect/Vertex Connect, Transform-
        Commit, Knife-Commit, Delete/Dissolve, `apply_mesh_change`). Der
        Mirror-Pop läuft in
        derselben Reihenfolge wie `HistoryStack`s eigener Undo-/Redo-Stack
        (LIFO), Undo restauriert den `before`-Snapshot (Auswahl, wie sie vor
        der Mutation war), Redo den `after`-Snapshot (die von der Mutation
        gesetzte Residue-Auswahl). Ist der Mirror-Stack leer, obwohl History
        Undo/Redo erlaubt (Desync, z. B. ein künftiger Push-Pfad, der hier noch
        nicht verdrahtet ist), bleibt es beim reinen Pruning (Fallback, kein
        Crash) - `_prune_ghost_selection()` läuft danach in jedem Fall als
        Sicherheitsnetz, auch nach einem erfolgreichen Restore (dort ein
        No-op, weil der restaurierte Snapshot per Konstruktion gültig ist)."""
        restored = None
        # Without a mirror entry (desync fallback) the step is treated as a mesh step: the
        # full rebuild is correct for every command.
        self._last_undo_redo_mesh_step = True
        object_meshes: frozenset = frozenset()
        if command == commands.UNDO and self._selection_undo_stack:
            entry = self._selection_undo_stack.pop()
            self._selection_redo_stack.append(entry)
            restored = entry[0]
            self._last_undo_redo_mesh_step = entry[2]
            object_meshes = entry[3]
        elif command == commands.REDO and self._selection_redo_stack:
            entry = self._selection_redo_stack.pop()
            self._selection_undo_stack.append(entry)
            restored = entry[1]
            self._last_undo_redo_mesh_step = entry[2]
            object_meshes = entry[3]

        edit_before_step = self.scene.edit_object_id
        if command == commands.UNDO:
            self.history.undo()
        else:
            self.history.redo()
        if self.scene.edit_object_id != edit_before_step:
            # A command that carries the edit object itself (Delete of the edit object, Add with
            # an edit switch) switched the scene; viewport, caches and hover follow.
            self._follow_edit_object()

        if restored is not None:
            self._restore_selection(restored)
            if self.viewport is not None:
                self.viewport.on_selection_changed()  # an object step can change mode / selection
        self._morph.after_history()
        # After the morph view followed the base (P4: Undo / Redo of geometry moves the focus to where it changed).
        self._orbit_anchor = None
        self._update_orbit_focus(self._focus_tracker.take(), (self._selection_snapshot(),), source="undo")
        self._skeleton.after_history()
        self._animation.after_history()  # AD-046 §6: the restored curves at the current frame
        self._prune_ghost_selection()
        # AD-021 §4.6: refresh the view of the objects an object step touched; an object step
        # may be a placement (M2-2), so the pick caches re-project too (`ObjectController.placement_changed`).
        self._objects.meshes_changed(object_meshes)
        if self._last_undo_redo_mesh_step and not object_meshes:
            self._objects.sync_views()
        else:
            self._objects.placement_changed()
        self._soft_preview_refresh()

    def apply_mesh_change(
        self, description: str, mutate: Callable[[], set[VertexId] | None]
    ) -> bool:
        """The one entry for a mesh change made outside `Application`
        (WP-SYM-LAB-03 H3, AD-013 H2 addendum, review CLAUDE-002 N1).

        `mutate()` changes `scene.mesh` through core operations and returns
        the moved vertex IDs (positions only) or None (topology changed).
        Raises `RuntimeError` before anything changes while
        `interaction_owner` is set (D3). If `mutate` raises, the mesh is
        restored exactly and the exception propagates (ID counters
        stay forward, AD-001). An unchanged mesh records nothing
        and returns False. Otherwise: one `MeshDeltaCommand(description)`, the
        selection-mirror entry (so Undo/Redo restores the selection, B6
        follow-up), pick cache invalidated, viewport notified, hover
        re-picked; returns True."""
        owner = self.interaction_owner
        if owner is not None:
            raise RuntimeError(
                f"apply_mesh_change({description!r}) while the {owner} interaction runs"
            )
        posed = self._skeleton.posed_text("apply_mesh_change")
        if posed is not None:
            # AD-028 §7.1: a posed, bound edit mesh refuses position and topology edits - also the host's (False,
            # status posted, nothing changed).
            self._set_status(posed.replace("apply_mesh_change", description, 1))
            return False
        return self._mesh_transaction(
            description, lambda _mesh: mutate(), moved_of=lambda moved: moved
        ).changed

    # -- Attach (AD-031 P2, §15; texts `PROVISIONAL`) -------------------------------------------------------------

    def attach_plan(self, *, take_destination_look: bool = False, accept_unweighted: bool = False) -> "attach_api.AttachPlan":
        """What Attach would do now (AD-031 §15.3), read-only: the destination (the edit object, O-1), the sources (the
        selected visible objects, a group standing for its leaves, without the destination) and the first refusal in
        the order of §15.3 - interaction, mode `4`, the morph editing view, no source, a Reference, a dial above 0 % or
        a posed rig with a bound mesh (D3; the `can_run` posed stage skips mode `4`), the point-layer gate, the
        kernel's static refusals, the look (D1) and the unweighted points into a bound destination (O-5). The GUI
        reads it to show the O-5 count before the artist confirms the override."""
        label = attach_api.LABEL
        scene = self.scene
        plan = attach_api.AttachPlan
        owner = self.interaction_owner
        if owner is not None:
            return plan(None, (), f"{label}: not while the {owner} interaction runs")
        if self.selection.mode is not SelectionMode.OBJECT:
            return plan(None, (), f"{label}: works on objects - press 4, select the parts, then {label}")
        if self._morph.view is not None:
            return plan(None, (), f"{label}: on the base only (Tab returns to it)")
        dst = scene.edit_object
        sources = tuple(obj for obj in group_leaves(scene, self.selection.objects) if obj.id != dst.id)
        if not sources:
            return plan(dst, (), f"{label}: select the objects to attach to {dst.name!r} (mode 4) - none selected")
        for src in sources:
            if src.state is ObjectState.REFERENCE:
                return plan(dst, sources, f"{label}: {src.name!r} is a Reference - locked (Alt+R makes it Normal)")
            if src.eye is not None:
                return plan(dst, sources, f"{label}: {src.name!r} is an eye - it stays its own object (AD-033)")
        provider = self._morph.display.provider
        involved = (dst, *sources)
        for obj in involved:
            if provider.object_weights(obj.id):
                return plan(dst, sources, f"{label}: {obj.name!r} has a morph target dialled in - set it to 0 % first")
        if self._skeleton.posed():
            for obj in involved:
                if self._skeleton.bound(obj.mesh):
                    rest = self._skeleton.key_text(commands.POSE_TOGGLE_REST)
                    return plan(dst, sources, f"{label}: {obj.name!r} is posed - go to the rest pose first ({rest})")
        text = self._layer_refusal("attach_objects", [obj.mesh for obj in involved])
        if text is not None:
            return plan(dst, sources, text)
        try:
            check_append(dst, sources)
        except AssemblyRefused as exc:
            return plan(dst, sources, f"{label}: {exc}")
        for src in sources:  # AD-037 P-13 (Manu 2026-11-18): one paint per object, two images cannot be merged
            if (src.paint is not None or dst.paint is not None) and not self.paint.same_paint(src, dst):
                painted = src if src.paint is not None else dst
                return plan(dst, sources, (
                    f"{label}: {painted.name!r} is painted and {src.name!r} / {dst.name!r} do not share that paint -"
                    f" the paint would be lost; not attached"))
        differ = look_differences(dst, sources)
        unweighted = incoming_unweighted(sources)
        needs_override = unweighted > 0 and self._skeleton.bound(dst.mesh)
        full = dict(look_differences=differ, unweighted=unweighted, needs_override=needs_override)
        if differ and not take_destination_look:
            src = differ[0]
            return plan(dst, sources, (
                f"{label}: {src.name!r} has another {attach_api.look_text(dst, src)} than {dst.name!r} - use"
                f" '{attach_api.TAKE_LOOK_LABEL}' to give it {dst.name!r}'s look"
            ), **full)
        if needs_override and not accept_unweighted:
            return plan(dst, sources, attach_api.override_refusal(unweighted), override_only=True, **full)
        return plan(dst, sources, None, **full)

    def attach_objects(self, *, take_destination_look: bool = False, accept_unweighted: bool = False) -> bool:
        """Attach (AD-031 §2.1, §15): the selected objects become islands in the edit object's mesh (world shape kept,
        targets, weights, UVs and regions carried, ungrouped faces in a region named after their object, O-7) and are
        removed - one Undo step (`_mesh_transaction` with the pair breaks and `DeleteObjectsCommand` as its companion).
        `take_destination_look`: the D1 variant. `accept_unweighted`: the O-5 override. Refused with a status line and
        nothing changed when `attach_plan` refuses, or when the result would introduce or worsen an AMBIGUOUS symmetry
        correspondence (D4; rolled back exactly). Afterwards mode `4` with the destination selected."""
        attach = self.attach_plan(take_destination_look=take_destination_look, accept_unweighted=accept_unweighted)
        if attach.refusal is not None:
            self._set_status(attach.refusal)
            return False
        scene, dst, sources = self.scene, attach.destination, attach.sources
        companion, pair_notes = attach_api.attach_companion(scene, dst, sources)

        def mutate(mesh):
            assert mesh is dst.mesh  # the editing view is closed: the transaction's mesh is the destination's
            return append_objects(dst, sources, ungrouped_region=True)

        applied = []

        def on_applied(result) -> None:
            applied.append(True)
            selection = self.selection
            selection.objects = {dst.id}
            selection.hovered = None
            targets = set(morph_target_ids(dst.mesh))  # the weights layer is not a target: it has no dial
            carried = [lid for layers in result.layer_maps.values() for lid in layers.values() if lid in targets]
            self._morph.note_attached(dst.id, carried)

        try:
            done = self._mesh_transaction(
                attach_api.description(dst, sources), mutate, companion=companion, on_applied=on_applied
            )
        except AssemblyRefused as exc:
            self._set_status(f"{attach_api.LABEL}: {exc}")
            return False
        if not applied:  # sources without mesh data change no mesh: the transaction pushed the object step alone
            on_applied(done.result)
        self._objects.sync_views()
        if self.viewport is not None:
            self.viewport.on_selection_changed()
        self._soft_preview_refresh()
        self._refresh_hover()
        self._set_status(attach_api.result_text(
            dst, sources, done.result,
            attach.look_differences if take_destination_look else (),
            pair_notes,
            weights_note=done.result.unweighted > 0 and skin_layer(dst.mesh) is not None,
        ))
        return True

    # -- Detach and Select Linked (AD-031 P3, §2.2, §17; texts `PROVISIONAL`) -------------------------------------

    def detach_plan(self) -> "detach_api.DetachPlan":
        """What Detach would do now (AD-031 §17.3), read-only: the source (the edit object), the faces that leave it and
        the first refusal - interaction, face mode, the morph editing view, no face, a dial above 0 % or a posed rig
        with the mesh bound (D3), the point-layer gate, hidden geometry at the selection (as Delete), the symmetry
        expansion (an inexact plane, an unpaired face: `TEXT_UNPAIRED`) and a selection that would leave no face."""
        label = detach_api.LABEL
        plan = detach_api.DetachPlan
        owner = self.interaction_owner
        if owner is not None:
            return plan(None, frozenset(), f"{label}: not while the {owner} interaction runs")
        selection = self.selection
        if selection.mode is not SelectionMode.FACE:
            return plan(None, frozenset(), (
                f"{label}: works on faces - press 3, select the faces ({detach_api.LINKED_LABEL} picks a whole part),"
                f" then {label}"
            ))
        if self._morph.view is not None:
            return plan(None, frozenset(), f"{label}: on the base only (Tab returns to it)")
        src = self.scene.edit_object
        mesh = src.mesh
        faces = frozenset(f for f in selection.faces if mesh.is_valid_face(f))
        if not faces:
            return plan(src, faces, f"{label}: select the faces to detach (mode 3) - none selected")
        if self._morph.display.provider.object_weights(src.id):
            return plan(src, faces, f"{label}: {src.name!r} has a morph target dialled in - set it to 0 % first")
        if self._skeleton.posed() and self._skeleton.bound(mesh):
            rest = self._skeleton.key_text(commands.POSE_TOGGLE_REST)
            return plan(src, faces, f"{label}: {src.name!r} is posed - go to the rest pose first ({rest})")
        text = self._layer_refusal("detach_faces", [mesh])
        if text is None:
            text = self._hidden_refusal(commands.DETACH)
        if text is not None:
            return plan(src, faces, text)
        mirrored = 0
        definition = mesh.symmetry_definition
        if definition is not None:
            # Symmetric Delete's expansion (AD-031 D5): the pair leaves together, an unpaired face refuses.
            if not is_exact_plane(definition):
                return plan(src, faces, TEXT_NON_EXACT_PLANE)
            expansion = expand_faces(SymmetryIndex(mesh), faces)
            if expansion.unpaired:
                return plan(src, faces, TEXT_UNPAIRED)
            union = frozenset(expansion.union)
            mirrored, faces = len(union - faces), union
        if len(faces) == len(mesh.all_face_ids()):
            return plan(src, faces, f"{label}: every face of {src.name!r} is selected - nothing would stay", mirrored)
        return plan(src, faces, None, mirrored)

    def detach_faces(self) -> bool:
        """Detach (AD-031 §2.2, §17): the selected faces - with their mirror partners under a symmetry definition - become
        a new object with the edit object's placement and look (`extract_faces`: positions bit-identical, every point
        layer, corner UVs, the regions restricted to them; the symmetry definition Shift+S would derive, only when
        VALID) and leave the edit object (Delete's path: `apply_removal`, or `coordinate_delete` under symmetry) - one
        Undo step (`_mesh_transaction` with `AddObjectCommand` as its companion). Refused with a status line and nothing
        changed when `detach_plan` refuses or the symmetric deletion's delta check does. Afterwards (O-8, Manu
        2026-11-10 "KEEP"): face mode, the same edit object, no component selected."""
        detach = self.detach_plan()
        if detach.refusal is not None:
            self._set_status(detach.refusal)
            return False
        scene, src, faces = self.scene, detach.source, detach.faces
        axis = current_axis(src.mesh)
        extracted = extract_faces(src.mesh, faces)  # read-only: before the deletion
        if axis is not None:
            extracted.mesh.symmetry_definition = derived_symmetry(extracted.mesh, axis)  # None unless VALID
        obj, companion = detach_api.detached_object(scene, src, extracted.mesh)
        self.paint.copy_object(src, obj)  # AD-037: the part keeps the source's current pixels
        coordinator = (
            symmetry_declarations.REMOVAL_COORDINATORS[commands.DELETE] if src.mesh.symmetry_definition is not None
            else None
        )

        def mutate(mesh):
            assert mesh is src.mesh  # the editing view is closed: the transaction's mesh is the source's
            if coordinator is not None:
                return coordinator(mesh, SelectionMode.FACE, set(faces))
            return apply_removal(mesh, SelectionMode.FACE, set(faces), dissolve=False, cleanup=False)

        def on_applied(_result) -> None:
            selection = self.selection
            selection.clear()  # the faces are gone; the mode and the object selection stay (O-8)
            selection.hovered = None

        try:
            self._mesh_transaction(
                detach_api.description(src, obj, len(faces)), mutate, companion=companion, on_applied=on_applied
            )
        except (RemovalRefused, SymmetryRefusal) as exc:
            self._set_status(f"{detach_api.LABEL}: {exc}" if isinstance(exc, RemovalRefused) else str(exc))
            return False
        self._objects.sync_views()
        if self.viewport is not None:
            self.viewport.on_selection_changed()
        self._soft_preview_refresh()
        self._refresh_hover()
        self._set_status(detach_api.result_text(src, obj, detach, axis))
        return True

    def linked_seed(self) -> "detach_api.LinkedSeed | None":
        """The element under the cursor now, for Select Linked from a menu: the SPACE menu remembers it when it opens,
        because the pointer over a menu clears the hover (`pointer_leave`). None in mode `4` or over nothing."""
        self.flush_hover()
        hovered = self.selection.hovered
        if self.selection.mode is SelectionMode.OBJECT or not isinstance(hovered, (VertexId, EdgeId, FaceId)):
            return None
        return detach_api.LinkedSeed(self.scene.edit_object_id, self.selection.mode, hovered)

    def select_linked(self, seed: "detach_api.LinkedSeed | None" = None) -> bool:
        """Select Linked (AD-031 P3, `docs/future_ideas/SELECTION.md`): adds the face-connected part
        (`mesh_assembly.linked_faces`, the island of Detach and Separate by Islands) of the element under the cursor to
        the selection - its faces, edges or points by the active mode; hidden ones stay out. `seed`: the element a menu
        remembered (`linked_seed`), else the hovered one now. A selection change like Shift+L (no Undo step), not
        mirrored under symmetry (no selection command is; Detach adds the mirror side). Refused with a status line in
        mode `4`, during an interaction, and without a valid element under the cursor."""
        label = detach_api.LINKED_LABEL
        owner = self.interaction_owner
        if owner is not None:
            self._set_status(f"{label}: not while the {owner} interaction runs")
            return False
        selection = self.selection
        mode = selection.mode
        if mode is SelectionMode.OBJECT:
            self._set_status(f"{label}: works on points, edges or faces - press 1/2/3 and point at the part")
            return False
        mesh = self.scene.mesh
        if seed is None:
            self.flush_hover()
            element = selection.hovered
        elif seed.object_id != self.scene.edit_object_id or seed.mode is not mode:
            self._set_status(f"{label}: the edit object or the mode changed since - point at the part again")
            return False
        else:
            element = seed.element
        if isinstance(element, FaceId) and mesh.is_valid_face(element):
            seeds = {element}
        elif isinstance(element, EdgeId) and mesh.is_valid_edge(element):
            seeds = set(mesh.edge_faces(element))
        elif isinstance(element, VertexId) and mesh.is_valid_vertex(element):
            seeds = {f for e in mesh.vertex_edges(element) for f in mesh.edge_faces(e)}
        else:
            self._set_status(f"{label}: nothing under the cursor - point at a face of the part")
            return False
        if not seeds:
            self._set_status(f"{label}: no face at the element under the cursor (a loose point or edge)")
            return False
        island = linked_faces(mesh, seeds)
        if mode is SelectionMode.FACE:
            ids, noun = set(island), "face"
        elif mode is SelectionMode.EDGE:
            ids, noun = {e for f in island for e in mesh.face_edges(f)}, "edge"
        else:
            ids, noun = {v for f in island for v in mesh.face_vertices(f)}, "point"
        ids = self._drop_hidden(ids)
        current = {SelectionMode.VERTEX: selection.vertices, SelectionMode.EDGE: selection.edges}.get(
            mode, selection.faces
        )
        added = len(ids - current)
        selection.add(ids)
        if self.viewport is not None:
            self.viewport.on_selection_changed()
        self._soft_preview_refresh()
        self._set_status(
            f"{label}: a part of {len(island)} face(s) - {len(current)} {noun}(s) selected (+{added})"
        )
        return True

    # -- Weld (AD-031 P4, §4; texts `PROVISIONAL`) ------------------------------------------------------------------

    def weld_default_threshold(self) -> float | None:
        """D10 (AD-031 §4.1, provisional reference, not artist-approved): 0.001 × the diagonal of the edit object's
        world-space axis-aligned bounding box; None for an empty or flat-to-a-point mesh (the field waits for an
        entry)."""
        obj = self.scene.edit_object
        mesh = obj.mesh
        lo = [math.inf] * 3
        hi = [-math.inf] * 3
        for v in mesh.all_vertex_ids():
            p = object_space.to_world(obj, mesh.vertex_position(v))
            for i in range(3):
                lo[i] = min(lo[i], p[i])
                hi[i] = max(hi[i], p[i])
        if lo[0] > hi[0]:
            return None
        return weld_api.world_threshold_default(math.dist(lo, hi))

    def weld_plan(self, threshold: float | None = None) -> "weld_api.WeldPlan":
        """What Weld would merge now (AD-031 §4), read-only: the groups of the selected points within the world-space
        `threshold` (None: `weld_default_threshold`) and the first refusal - an interaction, not point mode, the morph
        editing view, a symmetry definition without a declared coordinator, no distance, nothing selected, a posed rig
        with the mesh bound, the point-layer gate, no two points within the distance, a group touching hidden geometry
        (W10), and the kernel's W2-W4 / W6 (`topology.weld.plan_weld`). Under a definition (AD-031 P6-a) the plan is
        `symmetric_ops.plan_symmetric_weld`'s: the selection and its mirror image (every point at the mirror position)
        as whole groups; its refusals (plane not exact, a point without an image) come in the kernel's place. The
        preview of "Mesh > Weld…" shows its groups and points."""
        label = weld_api.LABEL
        plan = weld_api.WeldPlan
        owner = self.interaction_owner
        if owner is not None:
            return plan((), f"{label}: not while the {owner} interaction runs", threshold=threshold)
        selection = self.selection
        if selection.mode is not SelectionMode.VERTEX:
            return plan((), f"{label}: works on points - press 1, select the points to weld, then {label}",
                        threshold=threshold)
        if self._morph.view is not None:
            return plan((), f"{label}: on the base only (Tab returns to it)", threshold=threshold)
        obj = self.scene.edit_object
        mesh = obj.mesh
        symmetric = mesh.symmetry_definition is not None
        if symmetric and commands.WELD not in symmetry_declarations.declared_weld_commands():
            key = self._skeleton.key_text(commands.SYMMETRY_CYCLE)
            return plan((), f"{label}: not with symmetry on - turn it off first ({key})", threshold=threshold)
        if threshold is None:
            threshold = self.weld_default_threshold()
            if threshold is None:
                return plan((), f"{label}: enter a distance (the mesh has no extent for a default)")
        vertices = {v for v in selection.vertices if mesh.is_valid_vertex(v)}
        if not vertices:
            return plan((), f"{label}: select the points to weld (mode 1) - none selected", threshold=threshold)
        if self._skeleton.posed() and self._skeleton.bound(mesh):
            rest = self._skeleton.key_text(commands.POSE_TOGGLE_REST)
            return plan((), f"{label}: {obj.name!r} is posed - go to the rest pose first ({rest})", threshold=threshold)
        text = self._layer_refusal("weld_vertices", [mesh])
        if text is not None:
            return plan((), text, threshold=threshold)
        # World threshold -> object space (uniform scale, AD-021 Q-4); a non-number stays a refusal of the kernel.
        valid = isinstance(threshold, (int, float)) and math.isfinite(threshold) and threshold > 0.0
        distance = threshold / obj.transform.scale if valid else threshold
        if symmetric and valid:
            kernel = plan_symmetric_weld(mesh, vertices, distance)
        else:
            kernel = weld_api.plan_weld(mesh, vertices, distance)
        kernel = dataclasses.replace(kernel, threshold=threshold)
        if kernel.refusal is None and not kernel.groups:
            return dataclasses.replace(kernel, refusal=(
                f"{label}: no two selected points within {threshold:.6g} - nothing to weld (raise the distance)"
            ))
        hidden = self._hiddens.get(self._hidden_owner)
        if hidden and any(touches_hidden(mesh, hidden, g) for g in kernel.groups):
            return dataclasses.replace(kernel, refusal=f"{label}: hidden geometry in the way (Alt+H shows all)")
        return kernel

    def weld_vertices(self, threshold: float | None = None) -> bool:
        """Weld (AD-031 §4, W1-W11): the selected, unconnected points within the world-space `threshold` (None:
        the provisional default, `weld_default_threshold`) fall into one point per group - the group's smallest
        `VertexId` survives at the centroid of the original positions with the per-layer group mean
        (`topology.weld.weld`), whatever the selection order; UVs per face and regions stay. One Undo step
        (`_mesh_transaction`); refused with a status line and nothing changed when `weld_plan` refuses, and rolled back
        exactly when the result fails W4 or W6 after the change. Afterwards: point mode, the selected points that remain
        stay selected (the survivors among them). The status line names the groups, the points, the distance used and
        how many points averaged differing layer values (W11), and the points where two parts touch at one point only
        (W5: allowed since Manu's "Change W5", 2026-11-10 - a seam may be welded point by point). Under a symmetry
        definition (AD-031 P6) the declared coordinator (`symmetry_declarations.WELD_COORDINATORS`) welds the plan's
        groups on both sides in the same step, keeps the pairs exact and extends the seam (P6-a/b); a `SymmetryRefusal`
        rolls back like the kernel's."""
        weld_plan = self.weld_plan(threshold)
        if weld_plan.refusal is not None:
            self._set_status(weld_plan.refusal)
            return False
        mesh = self.scene.mesh
        groups = weld_plan.groups
        differing = weld_api.differing_points(mesh, groups)
        kept = set(self.selection.vertices)

        def on_applied(_survivors) -> None:
            selection = self.selection
            remaining = {v for v in kept if mesh.is_valid_vertex(v)}
            selection.clear()
            selection.add(remaining)
            if self.viewport is not None:
                self.viewport.on_selection_changed()

        coordinator = (
            symmetry_declarations.WELD_COORDINATORS.get(commands.WELD) if mesh.symmetry_definition is not None else None
        )

        def mutate(m):
            if coordinator is not None:
                return coordinator(m, weld_plan)
            return weld_api.weld(m, weld_plan)

        description = f"Weld {weld_plan.points} points into {len(groups)}"
        try:
            self._mesh_transaction(description, mutate, on_applied=on_applied)
        except SymmetryRefusal as exc:
            self._set_status(str(exc))
            return False
        except (weld_api.WeldRefused, CollapseRefused) as exc:
            text = str(exc)
            self._set_status(text if text.startswith(weld_api.LABEL) else f"{weld_api.LABEL}: {text}")
            return False
        mirrored = ", mirrored" if coordinator is not None else ""
        text = (
            f"{weld_api.LABEL}: {weld_plan.points} points into {len(groups)}"
            f" (distance {weld_plan.threshold:.6g}{mirrored})"
        )
        if differing:
            text += f" - {differing} point(s) averaged differing target / weight values"
        if weld_plan.bowties:
            text += (
                f" - {len(weld_plan.bowties)} point(s) join parts at that point only (weld the neighbours to close the"
                f" seam)"
            )
        self._set_status(text)
        return True

    # -- Bridge (AD-031 P5, §5; texts `PROVISIONAL`) ----------------------------------------------------------------

    def bridge_plan(self) -> "bridge_api.BridgePlan":
        """What Bridge would add now (AD-031 §5), read-only: the quads between the two closed borders the selection
        touches and the first refusal - an interaction, not point or edge mode, the morph editing view, a symmetry
        definition without a declared coordinator, nothing selected, a posed rig with the mesh bound, the point-layer
        gate, hidden geometry at a border, and the kernel's (`topology.bridge.plan_bridge`: two closed borders of equal
        size without a shared point, consistent normals, no rung that already has a face). Under a definition (AD-031
        P6-c) the plan is `symmetric_ops.plan_symmetric_bridge`'s: two borders on one side are bridged together with
        their mirror image, two borders across the plane by one mirror-symmetric bridge; the other cases refuse."""
        label = bridge_api.LABEL
        refused = bridge_api.BridgePlan
        owner = self.interaction_owner
        if owner is not None:
            return refused((), (), f"{label}: not while the {owner} interaction runs")
        selection = self.selection
        mode = selection.mode
        if mode not in (SelectionMode.VERTEX, SelectionMode.EDGE):
            return refused((), (), f"{label}: works on borders - press 1 or 2, select a point or edge of each border")
        if self._morph.view is not None:
            return refused((), (), f"{label}: on the base only (Tab returns to it)")
        obj = self.scene.edit_object
        mesh = obj.mesh
        symmetric = mesh.symmetry_definition is not None
        if symmetric and commands.BRIDGE not in symmetry_declarations.declared_bridge_commands():
            key = self._skeleton.key_text(commands.SYMMETRY_CYCLE)
            return refused((), (), f"{label}: not with symmetry on - turn it off first ({key})")
        ids = selection.vertices if mode is SelectionMode.VERTEX else selection.edges
        if not ids:
            return refused((), (), f"{label}: select a point or edge of each of the two borders - none selected")
        if self._skeleton.posed() and self._skeleton.bound(mesh):
            rest = self._skeleton.key_text(commands.POSE_TOGGLE_REST)
            return refused((), (), f"{label}: {obj.name!r} is posed - go to the rest pose first ({rest})")
        text = self._layer_refusal("bridge_borders", [mesh])
        if text is not None:
            return refused((), (), text)
        plan = (plan_symmetric_bridge if symmetric else bridge_api.plan_bridge)(mesh, mode, set(ids))
        hidden = self._hiddens.get(self._hidden_owner)
        if plan.loops and hidden and touches_hidden(mesh, hidden, [v for loop in plan.loops for v in loop]):
            return dataclasses.replace(plan, quads=(), refusal=f"{label}: hidden geometry in the way (Alt+H shows all)")
        return plan

    def bridge_borders(self) -> bool:
        """Bridge (AD-031 §5): `n` quads between the two closed borders of `n` points the selection touches, paired by
        the minimal summed squared distance, wound against the neighbour faces (`topology.bridge`) - no new points
        (layers untouched), no UVs (D8), no region (D9). One Undo step (`_mesh_transaction`); refused with a status
        line and nothing changed when `bridge_plan` refuses, rolled back exactly when the edges do not end manifold.
        Afterwards (§5): face mode, the new faces selected - under a symmetry definition (AD-031 P6-c, the declared
        coordinator `symmetry_declarations.BRIDGE_COORDINATORS` adds the mirror quads in the same step) those on the
        selection's side, as Cap's residue (`residue_sides`)."""
        bridge_plan = self.bridge_plan()
        if bridge_plan.refusal is not None:
            self._set_status(bridge_plan.refusal)
            return False
        mesh = self.scene.mesh
        coordinator = (
            symmetry_declarations.BRIDGE_COORDINATORS.get(commands.BRIDGE)
            if mesh.symmetry_definition is not None
            else None
        )
        sides = None
        if coordinator is not None:
            selection = self.selection
            if selection.mode is SelectionMode.VERTEX:
                sides = residue_sides(mesh, selection.vertices, lambda v: (v,))
            else:
                sides = residue_sides(mesh, selection.edges, mesh.edge_vertices)

        def mutate(m):
            if coordinator is not None:
                return coordinator(m, bridge_plan)
            return bridge_api.bridge(m, bridge_plan)

        def on_applied(faces) -> None:
            selection = self.selection
            kept = {f for f in faces if mesh.is_valid_face(f)}
            if sides is not None:
                kept = on_residue_sides(mesh, kept, sides, mesh.face_vertices)
            selection.clear()
            selection.mode = SelectionMode.FACE
            selection.add(kept)
            if self.viewport is not None:
                self.viewport.on_selection_changed()

        n = len(bridge_plan.quads)
        try:
            self._mesh_transaction(f"Bridge {n} quads", mutate, on_applied=on_applied)
        except SymmetryRefusal as exc:
            self._set_status(str(exc))
            return False
        except bridge_api.BridgeRefused as exc:
            self._set_status(str(exc))
            return False
        points = len(bridge_plan.loops[0])
        if len(bridge_plan.loops) > 2:
            text = f"{n} quads (mirrored) between two borders of {points} points on each side"
        else:
            text = f"{n} quads between two borders of {points} points"
        self._set_status(f"{bridge_api.LABEL}: {text} (no UVs, no group)")
        return True

    def apply_goz_return(self, plan) -> bool:
        """Apply a ZBrush return (AD-029 §6; `interop.goz.bridge.ReturnPlan`, planned right before this call by
        `src/zbrush_bridge.py`). The artist's confirm (D1) is the caller's.

        `IN_PLACE`: the moved points and, when ZBrush changed polygroups (P2a), the new face regions into the edit object
        inside one `_mesh_transaction` - one Undo step restores both, exact rollback, topology, IDs, UVs and point layers
        untouched. Refused (status, False, nothing changed) during an
        interaction, while the mesh is posed and bound (AD-028 §7.1), while a morph target's editing view is open, and
        when the object is not the edit object (PROVISIONAL, audit Q8: no silent edit-object switch). A painted object
        whose UVs ZBrush changed keeps its paint: every layer is re-sampled onto the new UVs in the same Undo step
        (AD-037 Phase 3, `mirai.paint.uv_transfer`; it lifted the P-13 refusal).
        `CONFLICT` / `TOPOLOGY_CHANGED` / `UNKNOWN_OBJECT`: a new object beside the original (fresh IDs, identity
        placement, one Undo step); the original is never touched. Any other kind: status only."""
        from interop.goz.bridge import mesh_from_goz

        if plan.new_object:
            name = unique_object_name(self.scene, f"{plan.label} ZBrush")
            obj = self._objects.add_mesh_object(lambda: mesh_from_goz(plan.goz), name, "ZBrush return")
            if obj is not None:
                textured = plan.texture is not None and obj.mesh.has_face_uvs()
                if textured:
                    obj.texture = plan.texture  # part of the object the Add step adds and removes
                self._set_status(f"ZBrush: added {obj.name!r} as a new object - {plan.reason}" + (
                    " - with its texture (shown once it is not selected in mode 4)" if textured else ""))
            return obj is not None
        if not plan.in_place:
            self._set_status(plan.summary())
            return False
        label = f"ZBrush {plan.label!r}"
        owner = self.interaction_owner
        if owner is not None:
            self._set_status(f"{label}: not while the {owner} interaction runs")
            return False
        scene = self.scene
        obj = scene.objects.get(plan.object_id)
        if obj is None:
            self._set_status(f"{label}: the object is gone")
            return False
        if self.morph_document_object is not scene.edit_object:
            self._set_status(f"{label}: close the morph target's editing view first")
            return False
        if obj is not scene.edit_object:
            self._set_status(f"{label}: make it the edit object first (mode 4: select it, then 1/2/3)")
            return False
        posed = self._skeleton.posed_text("apply_goz_return")
        if posed is not None:
            self._set_status(f"{label}: {posed.split(': ', 1)[-1]}")
            return False
        positions = dict(plan.positions)
        description = f"ZBrush return {obj.name}"
        paint_step = None
        texture, texture_changed, moved_texture = plan.texture, plan.texture_changed, None
        started = time.perf_counter()
        ignored_texture = False
        plans = {}
        if plan.uvs and (obj.paint is not None or obj.texture is not None):
            # AD-037 Phase 3 (P-13 lifted): the paint follows the new UVs - one Undo step with the return; so does the
            # texture the object shows (Manu 2026-11-19: „Die Textur wirkt allerdings verschoben“ / „Ist es nicht so
            # gedacht, dass die alte Textur auf die neuen UV´s projeziert wird?“). UV Master does not re-lay a texture
            # map, so a texture ZBrush sends with new UVs is its old one in the old layout: not taken. The old file
            # stays; a new PNG is shown.
            try:
                if obj.texture is not None:
                    ignored_texture = plan.texture_changed
                    moved_texture, base_plan = paint_uv_transfer.transfer_texture(obj.texture, obj.mesh, plan.uvs,
                                                                                  positions)
                    plans[(base_plan.width, base_plan.height)] = base_plan
                    texture, texture_changed = moved_texture, moved_texture != obj.texture
                if obj.paint is not None:
                    paint_step = paint_uv_transfer.transfer_command(
                        self.paint, obj, obj.mesh, plan.uvs, positions, description,
                        plans.get((obj.paint.width, obj.paint.height)))
            except (OSError, ValueError) as exc:  # PaintError is a ValueError
                what = "paint" if obj.paint is not None else "texture"
                self._set_status(f"{label}: ZBrush changed the UVs of {len(plan.uvs)} face(s) - the {what} of"
                                 f" {obj.name!r} could not be moved to them ({exc}); not applied")
                return False
        transfer_seconds = time.perf_counter() - started

        def mutate(mesh: Mesh) -> set[VertexId]:
            for vertex_id, position in positions.items():
                mesh.set_vertex_position(vertex_id, position)
            if plan.regions_changed:
                mesh.face_regions = plan.regions
            for face_id, uvs in plan.uvs.items():
                mesh.set_face_uvs(face_id, uvs)
            for vertex_id, offset in plan.layer_offsets.items():
                mesh.set_layer_value(plan.target_layer, vertex_id, offset)
            return set(positions)

        companions = [ObjectTextureCommand(obj, obj.texture, texture, description)] if texture_changed else []
        if paint_step is not None:
            companions.append(paint_step)
        companion = (None if not companions else companions[0] if len(companions) == 1
                     else CompositeCommand(companions, description))
        # A return can move most of the mesh: no localized worked area, the orbit focus stays (P9). New UVs or groups are
        # not moves: the viewport must re-read the faces (Manu 2026-11-19: „dass die neuen UV´s nicht in Mirai ankommen“ -
        # with no point moved the viewport was told "nothing moved" and kept drawing the old UVs).
        faces_changed = bool(plan.uvs) or plan.regions_changed
        changed = self._mesh_transaction(description, mutate,
                                         moved_of=lambda moved: None if faces_changed else moved,
                                         companion=companion, focus=False).changed
        moved_paint = ""
        if changed and (paint_step is not None or moved_texture is not None):
            parts = []
            if moved_texture is not None:
                parts.append("texture")
            if paint_step is not None:
                layers = len(obj.paint.layers)
                parts.append(f"{layers} paint layer{'s' if layers != 1 else ''}")
            maps = {id(p): p for p in plans.values()}
            if paint_step is not None:
                maps[id(paint_step.plan)] = paint_step.plan
            mapped = sum(p.seconds for p in maps.values())
            layers_s = paint_step.layer_seconds if paint_step is not None else 0.0
            split = [f"map {mapped:.1f}"]  # where the time goes (the reference PC: 7.3 s, AD-037 §11.4)
            if moved_texture is not None:
                split.append(f"texture {max(transfer_seconds - mapped - layers_s, 0.0):.1f}")
            if paint_step is not None:
                split.append(f"layers {layers_s:.1f}")
            moved_paint = (f" - {' and '.join(parts)} moved to the new UVs ({transfer_seconds:.1f} s:"
                           f" {', '.join(split)})") + (
                " - ZBrush's texture not taken (laid out for the old UVs)" if ignored_texture else "")
        self._set_status(plan.summary() + moved_paint
                         + (" - applied (Ctrl+Z undoes it)" if changed else " - nothing to apply"))
        return changed

    def _mesh_transaction(
        self,
        description: str,
        mutate: Callable[[Mesh], Any],
        *,
        on_applied: Callable[[Any], None] | None = None,
        moved_of: Callable[[Any], set[VertexId] | None] | None = None,
        companion=None,
        focus: bool = True,
    ) -> "_MeshTransaction":
        """The one commit boundary for a mesh change `Application` makes (AD-SYM-03 §2.2 T-a);
        `apply_mesh_change` is its external-host entry.

        `mutate(mesh)` changes the mesh and returns a result. If it raises, the mesh is restored
        exactly (change journal) and the exception propagates. An unchanged mesh records
        nothing (`changed` False). Otherwise: one `MeshDeltaCommand(description)`,
        `on_applied(result)` (sets the selection residue), then the selection-mirror entry
        taken from the snapshot made before the mutation, pick cache invalidated, viewport
        notified (`moved_of(result)` = moved vertex IDs for a positions-only change, None or no
        `moved_of` = topology changed), hover re-picked."""
        mesh = self.scene.mesh
        selection_before = self._selection_snapshot()
        # Change journal (AD-023 H1): the entry holds only what `mutate` changed; a raising
        # `mutate` is rolled back exactly, an unchanged mesh records nothing.
        # Saved regions: a face this edit creates inherits its parents' regions inside the same recording (Undo restores
        # the mesh and the regions together; a raising `mutate` or hook is rolled back exactly).
        change = mesh.begin_change()
        try:
            result = mutate(mesh)
            face_regions_api.inherit_into(mesh, change)
        except BaseException:
            mesh.rollback_change(change)
            raise
        delta = mesh.end_change(change)
        # `companion`: a not yet applied non-mesh Command (a ZBrush return's texture, WP_GOZ_P3 §4) that joins this
        # step: applied here, one Undo step with the mesh delta, or alone when the mesh did not change.
        if companion is not None:
            companion.redo()
        if delta.empty:
            if companion is not None:
                self.history.push(companion)
                self._record_selection_history(selection_before, mesh_step=False, focus=focus)
                return _MeshTransaction(True, result)
            return _MeshTransaction(False, result)
        command = MeshDeltaCommand(mesh=mesh, delta=delta, description=description)
        self.history.push(command if companion is None else CompositeCommand([command, companion], description))
        if on_applied is not None:
            on_applied(result)
        # AD-025 §4.2: a change of point layers only moves nothing the viewport draws (the rest
        # shape): no topology rebuild now, and none on its Undo / Redo (a non-mesh mirror entry).
        layer_only = not (delta.vertices or delta.edges or delta.faces or delta.face_uvs) and (
            delta.symmetry is None and delta.regions is None
        )  # face-corner UVs are drawn data: a UV-only change is not layer-only (Manu 2026-11-19, GoZ UV Master)
        self._record_selection_history(selection_before, mesh_step=not layer_only, focus=focus)
        moved = set() if layer_only else moved_of(result) if moved_of is not None else None
        if moved is None:
            self._notify_topology_changed()
        else:
            self._pick_cache.invalidate()
            if self.viewport is not None:
                self.viewport.on_vertices_moved(set(moved))
            self._soft_preview_refresh()
            self._refresh_hover()
        return _MeshTransaction(True, result)

    def _selection_snapshot(self) -> tuple:
        """Momentaufnahme von Modus + Auswahl (kein Hover - der wird nach
        Undo/Redo ohnehin über `_refresh_hover()` neu am Cursor gepickt,
        nicht wiederhergestellt). AD-021 §4.4/§4.6: dazu die Objekt-Auswahl und das
        Edit-Objekt - die Komponenten-IDs gelten nur zusammen mit ihm."""
        selection = self.selection
        return (
            selection.mode,
            frozenset(selection.vertices),
            frozenset(selection.edges),
            frozenset(selection.faces),
            frozenset(selection.objects),
            self.scene.edit_object_id,
        )

    def _restore_selection(self, snapshot: tuple) -> None:
        mode, vertices, edges, faces, objects, edit_object_id = snapshot
        scene = self.scene
        # An Undo that removed an object drops it from the object selection (§4.6, R-9). Q-8
        # (M2-4): the edit object of the step comes back with the entry, through E-14 so the
        # viewport and the caches follow; RF-5: a Reference never becomes the edit object.
        target = scene.objects.get(edit_object_id)
        if (
            target is not None
            and edit_object_id != scene.edit_object_id
            and target.state is not ObjectState.REFERENCE
        ):
            self._objects.set_edit_object(edit_object_id)
        selection = self.selection
        selection.mode = mode
        selection.vertices = set(vertices)
        selection.edges = set(edges)
        selection.faces = set(faces)
        selection.objects = {oid for oid in objects if oid in scene.objects}

    def _record_selection_history(
        self, before: tuple, mesh_step: bool = True, object_meshes: frozenset = frozenset(), focus: bool = True
    ) -> None:
        """Von jedem Aufrufer, der gerade `history.push()` ausgelöst hat (bzw.
        gleich auslösen wird - siehe Aufrufstellen), mit dem VOR der Mutation
        genommenen `_selection_snapshot()` aufzurufen. Spiegelt `HistoryStack.
        push()`: ein neuer Eintrag verwirft den Mirror-Redo-Zweig genau wie
        dort den echten. `mesh_step` False = ein Objekt-Schritt (AD-021 M1), dessen
        Undo/Redo das Mesh des Edit-Objekts nicht neu aufbaut. `object_meshes` (M2-3): die
        Nicht-Edit-Objekte, deren Mesh der Schritt geändert hat. `focus` False = a whole-mesh rewrite (Apply
        Transform, Re-Symmetrize, a ZBrush return) that is no worked area: the orbit focus stays."""
        # Orbit Focus: the watch is drained on every step, also a swallowed one (a refused morph-view edit wrote the
        # view and undid it), so nothing leaks into the next step.
        change = self._focus_tracker.take()
        self._orbit_anchor = None
        if getattr(self.history, "swallowed", False):
            # The push before this call kept nothing (a morph target's editing view translated it to
            # no change, `TranslatingHistory`): no mirror entry either, the stacks stay 1:1.
            self.history.swallowed = False
            return
        if mesh_step:
            self._animation.modelling_step()  # AD-046 C1: a modelling step ends the surface hold
        after = self._selection_snapshot()
        if focus:
            self._update_orbit_focus(change, (after, before))
        self._selection_undo_stack.append((before, after, mesh_step, frozenset(object_meshes)))
        self._selection_redo_stack.clear()

    def _prune_ghost_selection(self) -> None:
        """Entfernt jedes Handle, das `mesh` nicht mehr kennt ("ghost
        selection") - Sicherheitsnetz nach `_apply_undo_redo()`.

        Das Mesh-Command stellt das Mesh wieder her; ohne den Selection-
        Restore oben blieben Handles von Elementen, die die Mutation entfernt
        hatte, als tote IDs in `selection` liegen. Der B6-Crash-Fix
        (`_notify_topology_changed`, `element_vertices`, `resolve_selection_
        vertices`) machte Konsumenten nur tolerant gegenüber solchen IDs; sie
        zählten aber weiter in `len(selection.edges/vertices/faces)`, was z. B.
        `resolve_c_context` in den falschen Kontext auflösen konnte. Dieselbe
        `is_valid_*`-Prüfung wie dort, kein zweiter Mechanismus. Läuft nach
        jedem Undo/Redo, auch nach einem erfolgreichen Restore (dort ein
        No-op) - der einzige Fall, in dem hier tatsächlich noch etwas entfernt
        wird, ist der Mirror-Stack-Desync-Fallback in `_apply_undo_redo()`."""
        mesh = self.scene.mesh
        selection = self.selection
        selection.vertices = {v for v in selection.vertices if mesh.is_valid_vertex(v)}
        selection.edges = {e for e in selection.edges if mesh.is_valid_edge(e)}
        selection.faces = {f for f in selection.faces if mesh.is_valid_face(f)}
        selection.objects = {oid for oid in selection.objects if oid in self.scene.objects}
        hovered = selection.hovered
        if isinstance(hovered, VertexId) and not mesh.is_valid_vertex(hovered):
            selection.hovered = None
        elif isinstance(hovered, EdgeId) and not mesh.is_valid_edge(hovered):
            selection.hovered = None
        elif isinstance(hovered, FaceId) and not mesh.is_valid_face(hovered):
            selection.hovered = None
        elif isinstance(hovered, ObjectId) and hovered not in self.scene.objects:
            selection.hovered = None
        self._prune_hidden_selection()  # an Undo may have brought back what is hidden

    def _set_status(self, message: str) -> None:
        self.status_message = message
        self.status_serial += 1

    # -- can_run (AD-027 §3.3): one availability check for keys, clicks, drags, wheel, API, HUD ---------

    def can_run(self, command: str | None, ctx: RunContext) -> Refusal | None:
        """May `command` run now from `ctx.source`? None = yes; else the `Refusal` (its text None = silent).

        Pure: no status line, no hover flush, no state change. An unbound input (None) is never refused.
        Exactly the checks that ran before the command's first side effect, in the key path's order:

        1. a running session that grabs input (the Knife, the Re-Symmetrize preview): its `allows` alone;
        2. the host's `CommandGate` (AD-013 H2);
        3. the point-layer gate and the morph target's editing view (AD-025 §4.4, §15);
        4. object mode (AD-021 L-1);
        5. hidden geometry next to a topology command (`ctx.operands`: reads selection and hover);
        6. the running session's `allows` (a held gesture, a drag selection);
        7. mode policies (AD-028 §8.2, `SkeletonController.policies`): pose mode; a posed, bound edit mesh refuses
           position and topology edits; a bound object's placement is locked.

        A check that runs after a side effect stays in the command as its outcome (a second W/E/R after it set
        `tweak_command`, every "nothing selected", `C: nothing to do here`)."""
        if command is None:
            return None
        session = self.interaction.session
        if session is not None and session.exclusive:
            return session.allows(command, ctx)
        gate = self.command_gate
        if gate is not None:
            text = gate.refusal(command)
            if text is not None:
                return Refusal(text)
        text = self._layer_refusal(command)
        if text is None:
            text = self._objects.mode_refusal(command)
        if text is None and ctx.operands and command in _TOPOLOGY_COMMANDS:
            text = self._hidden_refusal(command)
        if text is not None:
            return Refusal(text)
        refusal = self._session_refusal(command, ctx)
        if refusal is not None:
            return refusal
        for policy in self._mode_policies:
            refusal = policy(command, ctx)
            if refusal is not None:
                return refusal
        return None

    def _session_refusal(self, command: str, ctx: RunContext) -> Refusal | None:
        """`can_run` stage 6: the slot's sessions (a held gesture refuses its list silently, a drag selection lets
        through only its list)."""
        return self.interaction.allows(command, ctx)

    def _refused(self, refusal: Refusal) -> bool:
        """Posts a refusal's text (unless silent); always False - the event did nothing."""
        if refusal.text is not None:
            self._set_status(refusal.text)
        return False

    def _layer_refusal(self, key, meshes=None) -> str | None:
        """AD-025 §4.4: the refusal text if `key` (a command, a resolved `C` context or a method name) is
        not allowed on a target mesh with point layers (`mirai.layer_declarations`). `meshes`: the meshes the
        operation changes or copies (default: the edit mesh). Without layers there is no lookup. Unbound
        input (None) is never refused. Pure (`can_run` stage 3)."""
        if key is None:
            return None
        if self._morph.view is not None:
            # AD-025 §15: on a target's editing view only shapes change (`MorphController.view_refusal`).
            text = self._morph.view_refusal(key)
            if text is not None:
                return text
            if meshes is None:
                return None
        if meshes is None and key in PER_TARGET_COMMANDS:
            return None
        targets = (self.scene.mesh,) if meshes is None else meshes
        if not any(mesh.has_point_layers() for mesh in targets):
            return None
        return layer_refusal(key) or kind_refusal(key, targets)

    def _layer_gate_refuses(self, key, meshes=None) -> bool:
        """`_layer_refusal` at an operation's own site (a method, a `C` context, Apply on several meshes):
        True and the text posted when refused."""
        text = self._layer_refusal(key, meshes)
        if text is None:
            return False
        self._set_status(text)
        return True

    # -- Morph targets (AD-025 Phase 3, `mirai.morph_targets`; keys and texts PROVISIONAL) -------------

    @property
    def morph_view_open(self) -> bool:
        """True while a morph target's editing view is the edit object (H4)."""
        return self._morph.view is not None

    def _morph_entries_for_skin(self) -> dict:
        """AD-028 §5.2 (H7-E): the morph stage's entry surfaces while that stage runs - the skin stage's
        input for the base beside the editing view (mix + pose); {} when the stage is not shown."""
        if self.surface_chain.wanted(self.morph.provider):
            return self.morph.provider.entry_surfaces
        return {}

    def _skin_beside(self) -> tuple:
        """AD-028 §5.3: the object shown posed beside the edit object - the morph base beside its view."""
        view = self._morph.view
        return () if view is None else (view.base_obj.id,)

    @property
    def morph_document_object(self) -> SceneObject:
        """The object the document means by "the edit object": the base while its target's editing
        view is open (the view is transient: never saved, exported or sent), else the edit object."""
        return self._morph.document_object

    @property
    def morph_current_target(self):
        """The document edit object's current target (AD-025 Phase 4: the one Tab, N and +/- act on;
        view state), or None."""
        return self._morph.current_target

    @property
    def morph_weight(self) -> int:
        """The weight of the document edit object's current target in whole percent (view state)."""
        return self._morph.weight

    @property
    def morph_editing_target_name(self) -> str | None:
        """The name of the target whose editing view is open (the HUD's mode suffix), None = no view."""
        return self._morph.editing_target_name

    def morph_status_text(self) -> str | None:
        """The HUD's morph row (the current target): None = the document edit object has no target."""
        return self._morph.status_text()

    def morph_targets_text(self, limit: int = 8) -> str | None:
        """The HUD's targets row (AD-025 Phase 4, `PROVISIONAL`): every target with its weight in display
        order, the current one in brackets; None with fewer than two targets."""
        return self._morph.targets_text(limit)

    def create_morph_target(self, name: str | None = None):
        """A new target on the edit object's mesh, equal to its current shape: one Undo step; it becomes the
        current target. Returns the new `LayerId` or None (refused, status set)."""
        return self._morph.create_target(name)

    def morph_target_rows(self) -> list[tuple]:
        """The morph panel's rows (AD-030 §13): (LayerId, name, weight, is_current) of the document edit object."""
        return self._morph.rows()

    def morph_driver_options(self) -> list:
        """AD-045 §6: the „Folgt:“ combo's sources now - `[(label, core.MorphDriver)]` (jaw controls, then upper / lower
        lid per lid control); „—“ (unlink) is `set_morph_driver(None)`."""
        return morph_drivers.source_options(self.scene.rig)

    def morph_driver(self, lid=None):
        """The `core.MorphDriver` a target of the document edit object follows (default: the current one), None = none."""
        lid = self._morph.current_target if lid is None else lid
        return None if lid is None else self._morph.driver_of(lid)

    def morph_follows_text(self, lid) -> Optional[str]:
        """„‚Lid zu L‘ folgt Oberlid L (72 %)“ (or „(tot: …)“) for a driven target of the document edit object."""
        return self._morph.follows_text(lid)

    def morph_driven(self, lid) -> bool:
        """The target's weight follows a source (K4: its slider follows only)."""
        return self._morph.display.provider.is_driven(self._morph.document_object.id, lid)

    def set_morph_driver(self, driver, lid=None) -> bool:
        """„Folgt:“ (AD-045 §6): link a target of the edit object to a source or unlink it (`None`); one Undo step, on the
        base only. Refused during an interaction and on a target's editing view."""
        return self._morph.set_driver(driver, lid)

    def morph_followers(self, kinds) -> int:
        """The Bone panel's hint (AD-045 §6): how many targets in the scene follow a source of `kinds`
        (`morph_drivers.JAW_OPEN` / `LID_KINDS`)."""
        count = 0
        for obj in self.scene.objects.values():
            mesh = obj.mesh
            for lid in morph_target_ids(mesh):
                driver = mesh.point_layer_info(lid).driver
                if driver is not None and driver.kind in kinds:
                    count += 1
        return count

    @property
    def morph_solo_target(self):
        """The target the morph panel's solo shows alone, None = no solo (view state)."""
        return self._morph.solo_target

    def select_morph_target(self, lid) -> bool:
        """This target of the document edit object becomes current (the panel's click; view state)."""
        return self._morph.select_target(lid)

    def solo_morph_target(self, lid) -> bool:
        """The panel's solo: only this target shown, again = weights as before (view state)."""
        return self._morph.solo(lid)

    def zero_morph_weights(self) -> bool:
        """Every target of the document edit object at 0 % (view state)."""
        return self._morph.zero_all()

    def bake_morph_mix(self) -> bool:
        """The shown mix becomes the edit object's rest shape, its weights go to 0 % (one Undo step with the weights,
        Manu 2026-11-16)."""
        return self._morph.bake_mix()

    def reset_morph_selection(self) -> bool:
        """On a target's editing view: the selected points (Soft falloff, mask protecting) go back to the base shape
        (one Undo step; Manu 2026-12-03)."""
        return self._morph.reset_selection()

    def split_morph_selection(self, name: str | None = None) -> bool:
        """The selected part of the current target (Soft falloff, mask protecting) moves into a new target (one Undo
        step; Manu 2026-12-03). From the editing view it returns to the base first."""
        return self._morph.split_selection(name)

    def import_morph_target(self, path: str | Path, name: str | None = None):
        """An OBJ that is the edit object's mesh deformed (same points, same order) becomes a new target, named after
        the file, current and shown at 100 % (one Undo step; Manu 2026-12-03). Returns the new `LayerId` or None
        (status set)."""
        return self._morph.import_target(path, name)

    def rename_morph_target(self, name: str | None = None, lid=None) -> bool:
        """Renames the edit object's target (one Undo step); without `name` the next name of
        `morph_targets.RENAME_CYCLE`; `lid` default = the current target."""
        return self._morph.rename_target(name, lid)

    def delete_morph_target(self, lid=None) -> bool:
        """Deletes a target of the edit object (default: the current one) with its offsets (one Undo step)."""
        return self._morph.delete_target(lid)

    def step_morph_target(self, step: int) -> bool:
        """The next / previous target of the document edit object becomes current (view state)."""
        return self._morph.step_target(step)

    def set_morph_weight(self, weight: int, lid=None, quiet: bool = False) -> bool:
        """The weight of a target of the document edit object (default: the current one); view state. `quiet`: no
        status line (the panel's slider while dragged)."""
        return self._morph.set_weight(weight, lid, quiet)

    def edit_morph_target(self) -> bool:
        """Tab on the base (H4, AD-025 §15): the target's editing view beside the base becomes the edit object."""
        return self._morph.edit_target()

    def leave_morph_target(self) -> bool:
        """Tab on the editing view: the base is the edit object again; the view closes."""
        return self._morph.leave_target()

    def set_status(self, message: str) -> None:
        """Public form of `_set_status` (WP-SYM-LAB-03 H4, AD-013 H2 addendum):
        a host posts its own messages and refusals through the same
        `status_message`/`status_serial`, so a repeated text still counts."""
        self._set_status(message)

    # -- Pointer / Navigation (WP-06 B2, AD-019) ------------------------------

    def set_viewport_size(self, width: int, height: int) -> None:
        """Setzt die Viewport-Größe (Maus-Koordinaten-Einheit) und meldet den
        neuen Aspect an den Viewport."""
        self.viewport_width = max(int(width), 1)
        self.viewport_height = max(int(height), 1)
        if self._likeness.view is not None:  # AD-042 §5.3: the gate keeps the model in its place
            self._apply_likeness_lens()
        self._camera_changed()

    def pointer_press(
        self, input: Input, x: float | None = None, y: float | None = None
    ) -> None:
        """Maustaste gedrückt (`input.kind == "mouse"`, Modifier beim Press).
        `x`/`y` (optional, B7): Cursor beim Press - ohne Angabe gilt die
        letzte bekannte Cursor-Position."""
        self.flush_hover()
        if x is not None and y is not None:
            self._cursor = (x, y)
        if not self.pointer.active:
            press = Press(input, x, y)
            outcome = self.interaction.grab(press)  # the Knife's point / pen lift
            if outcome is PASS:
                outcome = self.interaction.claim(press)  # the Working Pivot's placement
            if outcome is True:
                return
            self._press_point = self._cursor
            if outcome is PASS:
                outcome = self.interaction.handle(press)  # no gizmo press under the preview or a press session
            if outcome is PASS:
                self._gizmo_press(input)
        self.pointer.press(input)

    def pointer_drag(
        self, dx: float, dy: float, x: float | None = None, y: float | None = None
    ) -> bool:
        """Mausbewegung mit gedrückter Taste. True = ein Command wurde ausgeführt.
        Während einer Knife-Geste (B7.1) zählt nur die Distanz für die
        Klick-Schwelle - `x`/`y` werden nicht für eine Vorschau verwendet."""
        if x is not None and y is not None:
            self._cursor = (x, y)
        raw = Drag(None, dx, dy)
        outcome = self.interaction.grab(raw)  # the Knife's click-threshold gesture
        if outcome is PASS:
            outcome = self.interaction.claim(raw)  # the Working Pivot's LMB placement
        if outcome is not PASS:
            return outcome
        gesture = self._gesture
        if self._alt_held and gesture is not None and gesture.key == TWEAK_KEY:
            # A gizmo / Tweak drag: Alt borrows the motion for the camera, the gesture keeps running.
            return self._navigate_during_transform(dx, dy)
        step = self.pointer.drag(dx, dy)
        return step is not None and self._execute_drag(step)

    def pointer_release(self, button: str, x: float, y: float) -> bool:
        """Maustaste losgelassen. True = ein Klick-Command wurde ausgeführt
        bzw. der Knife hat einen Punkt gesetzt / den Stift abgesetzt."""
        self._cursor = (x, y)
        raw = Release(button, x, y, raw=True)
        outcome = self.interaction.grab(raw)  # the Knife's own press: its click
        if outcome is PASS:
            outcome = self.interaction.claim(raw)  # the end of the Working Pivot's LMB placement
        if outcome is not PASS:
            return outcome
        click = self.pointer.release(button, x, y)
        if not self.pointer.active:
            self._orbit_virtual = None  # the orbit gesture (if any) is over; a snapped view stays
            self._orbit_anchor = None
        if button == "LEFT":
            tools = self._pointer_tools
            gizmo = tools.gizmo_press
            if gizmo is not None:
                return self._gizmo_release(gizmo, click is not None)
            drag = tools.drag_select
            if drag is not None:
                return drag.commit()
            gesture = self._gesture
            if gesture is not None and gesture.key == TWEAK_KEY:
                return gesture.commit()
            tools.end_swallowed()
        # The Knife's session gate (every release); the Re-Symmetrize preview refuses the select / region clicks.
        grabbed = self.interaction.grab(Release(button, x, y, None if click is None else click.command))
        if grabbed is not PASS:
            return grabbed
        return click is not None and self._execute_click(click, button)

    def pointer_scroll(self, input: Input) -> bool:
        """Wheel-Input (`kind == "wheel"`), aufgelöst über die Bindings. Ein Wheel mit
        gehaltener Shift-Taste trägt `{"shift"}` und ist (Default) die Soft-Radius-Stufe, eines
        mit Ctrl `{"ctrl"}` die Form der Soft-Kurve `custom` (S2d); beide zoomen nie
        (WP-SOFT-01 S2a, AD-020). In einer Knife-Session tun sie nichts.

        Live radius (AD-020, `PROVISIONAL`): während einer begonnenen Soft-Geste (Move/Rotate/Scale,
        auch per Gizmo/Tweak) ist das Zoom-Rad die Radius-Stufe dieser Geste und zoomt nicht."""
        command = self.bindings.command_for(input)
        if self.interaction.owner in ("paint", "weight", "brush"):
            grabbed = self.interaction.grab(Wheel(input, command))  # AD-037 / AD-041 / Brush Mode: radius / opacity-strength wheel
            if grabbed is not PASS:
                return grabbed
        if command is None and "alt" in input.modifiers:
            # the window reports Alt on the wheel since AD-037 Phase 2 (the room's opacity); everywhere else an unbound
            # Alt+wheel stays what it always was - the wheel without Alt (zoom)
            input = Input(input.kind, input.value, input.modifiers - {"alt"})
            command = self.bindings.command_for(input)
        if command == commands.ZOOM and self._gestures.soft_live():
            command = commands.SOFT_RADIUS_UP if input.value == "UP" else commands.SOFT_RADIUS_DOWN
        if command in _SOFT_COMMANDS:
            grabbed = self.interaction.grab(Wheel(input, command))
            if grabbed is not PASS:
                return grabbed
            refusal = self.can_run(command, RunContext("wheel", input))
            if refusal is not None:
                return self._refused(refusal)
            return self._execute(command)
        if command != commands.ZOOM:
            return False
        self._camera_view_route("dolly")
        self.camera.dolly(DOLLY_IN_FACTOR if input.value == "UP" else DOLLY_OUT_FACTOR)
        self._camera_view_follow()
        self._camera_changed()
        # Unter dem ruhenden Cursor liegt nach dem Zoom ggf. ein anderer Vertex.
        if self.coalesce_hover and self.interaction.owner != "knife":
            self._hover_stale = True  # a burst of notches picks once, at the next tick
        else:
            self._refresh_hover()
        return True

    # -- Hover (WP-06 B2b, E20) -------------------------------------------------

    def pointer_motion(self, x: float, y: float, dx: float = 0.0, dy: float = 0.0) -> bool:
        """Mausbewegung ohne gedrückte Taste.

        Transform scharf (W/E/R gehalten, B3/B4): `dx`/`dy` treiben den
        Transform, kein Hover (E24). Sonst Hover unter dem Cursor im aktiven
        Modus (Vertex B2b, Edge/Face B5b). Während einer laufenden
        Pointer-Geste (Kamera) passiert beides nicht — Navigation gewinnt. True = ein Transform-Schritt lief bzw.
        `selection.hovered` hat sich geändert."""
        self._cursor = (x, y)
        if self.pointer.active:
            return False
        motion = Motion(x, y, dx, dy)
        grabbed = self.interaction.grab(motion)  # the Knife's preview
        if grabbed is not PASS:
            return grabbed
        gesture = self._gesture
        if gesture is not None and self._alt_held and gesture.command not in SMOOTH_COMMANDS:
            # Relax is held with Alt (Alt+S): for Smooth / Relax Alt never borrows the camera.
            return self._navigate_during_transform(dx, dy)
        outcome = self.interaction.handle(motion)  # the held gesture
        if outcome is not PASS:
            return outcome
        outcome = self.interaction.background(motion)  # the light drag, then the Morph weight
        if outcome is not PASS:
            return outcome
        if self.coalesce_hover:
            self._hover_stale = True
            return False
        return self._update_hover(x, y)

    def flush_hover(self) -> bool:
        """Picks a hover that `coalesce_hover` left stale (a mouse move or zoom notch since the
        last pick), at the current cursor - the pick the move would have made, for the state
        that is current now. The frame tick calls it, and every input that may read the hover
        first. True = `selection.hovered` changed."""
        if not self._hover_stale:
            return False
        self._hover_stale = False
        before = self.selection.hovered
        self._refresh_hover()
        after = self.selection.hovered
        return not (type(before) is type(after) and before == after)

    def _refresh_hover(self) -> None:
        """Hover an der letzten Cursor-Position neu picken (nach Zoom bzw.
        wenn sich das Mesh unter dem ruhenden Cursor bewegt hat). Während
        einer Knife-Session statt des Selection-Hovers die Knife-Vorschau."""
        cursor = None if self.pointer.active else self._cursor
        if self.interaction.grab(Leave() if cursor is None else Hover(*cursor)) is not PASS:
            return  # the Knife's preview (or the Re-Symmetrize preview's paused hover)
        if cursor is not None and self._gesture is None:
            self._update_hover(*cursor)

    def pointer_leave(self) -> bool:
        """Cursor hat das Fenster verlassen: Hover (bzw. Knife-Vorschau) löschen."""
        self._cursor = None
        self._hover_stale = False
        grabbed = self.interaction.grab(Leave())  # the Knife's preview
        if grabbed is not PASS:
            return grabbed
        return self._set_hovered(None)

    def _update_hover(self, x: float, y: float) -> bool:
        # Hover im aktiven Modus: Vertex (B2b), Edge oder Face (B5b).
        if self.viewport is None:
            return False
        if self._hover_suspended:
            return self._set_hovered(None)
        grabbed = self.interaction.grab(Hover(x, y))
        if grabbed is not PASS:
            return grabbed
        claimed = self.interaction.claim(Hover(x, y))  # placing the Working Pivot: its marker preview
        if claimed is not PASS:
            return claimed
        if self._gizmo_handle_at(x, y) is not None:
            # E3 (2026-10-28): inside a handle's pick zone the handle wins - no mesh hover under it, so the
            # highlight never suggests a click would select (the press goes to the handle, `_gizmo_press`).
            return self._set_hovered(None)
        if self.selection.mode is SelectionMode.OBJECT:
            # AD-021 M1 (`PROVISIONAL`): no object hover yet - it would have no look, and an
            # object pick per motion costs the full picking of every object (gollum,
            # REFERENCE_HARDWARE §2). Only a click picks in mode `4`.
            return self._set_hovered(None)
        return self._set_hovered(self._pick(x, y))

    #: Nearest-on-face (Silo / ZBrush, Manu 2026-11-24): in vertex / edge mode the cursor anywhere on a face hovers
    #: and clicks the nearest corner / edge of that face when nothing lies within the pick radius. Off the mesh the
    #: radius still decides (empty space stays empty: click clears, Box starts there).
    pick_nearest_on_face: bool = True

    def _pick(self, x: float, y: float):
        """E43: Element unter dem Cursor im aktiven Selection-Modus (oder None).
        WP-06 B8: cached (`self._pick_cache`) and occlusion-aware - only
        visible vertices/edges are pickable while faces are shown (Shaded/
        Flat Shaded); Wireframe leaves everything pickable, as before B8.
        AD-021 M1: in mode `4` the ObjectId under the cursor; every other mode looks at the
        edit object's mesh only, so a Reference never blocks it (RF-6)."""
        if self.selection.mode is SelectionMode.OBJECT:
            return self._objects.pick(x, y)
        hit = self._gpu_pick(self.selection.mode, x, y, nearest_on_face=self.pick_nearest_on_face)
        if hit is not _CPU:
            return hit
        return pick_component(
            self._objects.edit_camera,
            self._query_mesh(),
            self.selection.mode,
            x,
            y,
            self.viewport_width,
            self.viewport_height,
            cache=self._pick_cache,
            occlusion=self.display.show_faces,
            nearest_on_face=self.pick_nearest_on_face,
        )

    def _query_cage(self) -> SurfacePositions | None:
        """MODELING_ON_DEFORMED_SURFACES §15 (Manu 2026-11-03) and §16 (the pose): the surface the window shows for the
        edit object (a `SurfacePositions`, O1) - the cage hover, picks, overlays and screen mappings read.
        - **Posed and bound** (the skin stage shows the edit object): the posed surface, which already includes a
          morph mix underneath (the skin stage reads it). Selection and Soft bands sit where the pose draws them;
          position and topology edits stay refused there (AD-028 §7.1), so no write ever maps through it.
        - **Else the morph mix** while a target is dialled in above 0 % and the chain shows it.
        None = the rest shape: no target or 0 % and not posed (bit-identical to before), a foreign host in the slot.
        The viewport's cage source (`Viewport.set_cage_source`); never written back."""
        skin = self.skin.provider
        if skin.surface_mesh is not None and self.surface_chain.holds(skin) and skin.posed():
            return skin.surface_mesh
        morph = self.morph.provider
        if morph.surface_mesh is None or not self.surface_chain.holds(morph):
            return None
        return morph.mix_of(self.scene.edit_object_id)

    def _query_mesh(self) -> Mesh | SurfacePositions:
        """The mesh hover, click, Box / Lasso / Paint, the Knife and the drag mappings read (same IDs and topology as
        the edit mesh): the shown cage (`_query_cage`, brought up to date first), else the edit mesh. Edits always
        write the edit mesh."""
        viewport = self.viewport
        if viewport is None:
            return self.scene.mesh
        if (viewport.cage_mesh is None and not self.morph.provider.object_weights(self.scene.edit_object_id)
                and not self.skin.provider.pose):
            return self.scene.mesh  # no target above 0 % and no pose: nothing is synced early, exactly as before
        cage = viewport.sync_cage()
        return cage if cage is not None else self.scene.mesh

    def _gpu_pick_mesh(self):
        """The edit `RenderMesh` when the window can pick from its ID buffers (AD-022 B2-out), else None
        (headless, `TraceStore`, `gpu_picking` off): the CPU picker then answers."""
        if not self.gpu_picking or self.viewport is None:
            return None
        self._query_mesh()  # §15: the cage up to date first (inert without a target above 0 %)
        return self.viewport.gpu_pick_mesh(sync_cage=False)

    def _gpu_failed(self, exc: BaseException) -> None:
        """A GL error in the ID pass (driver, FBO at resize): the CPU picker takes over for the rest of
        the session (AD-022 §9 abort criterion 4) and the status line says so."""
        self.gpu_picking = False
        self._set_status(f"GPU picking off ({type(exc).__name__}: {exc}) - CPU picker")

    def _gpu_pick(self, mode, x: float, y: float, *, nearest_on_face: bool = False):
        """The GPU pick of `mode` at (x, y), or `_CPU` when the window cannot serve it."""
        rm = self._gpu_pick_mesh()
        if rm is None:
            return _CPU
        try:
            return gpu_pick_component(
                self.viewport.gpu_picker, rm, self._objects.edit_camera, self._query_mesh(), mode,
                x, y, int(self.viewport_width), int(self.viewport_height),
                occlusion=self.display.show_faces, cache=self._pick_cache, nearest_on_face=nearest_on_face,
            )
        except Exception as exc:  # noqa: BLE001 - any GL failure falls back, never breaks picking
            self._gpu_failed(exc)
            return _CPU

    def _elements_in_rect(self, rect, occlusion: bool) -> set:
        """Box Select's pick: the elements of the active mode inside `rect` (window pixels) - from the GPU ID buffers
        when the window has them (AD-022 B2-out), else (or after a GL failure, `_gpu_failed`) the CPU picker."""
        mode = self.selection.mode
        rm = self._gpu_pick_mesh()
        if rm is not None:
            try:
                return gpu_elements_in_rect(
                    self.viewport.gpu_picker, rm, self._objects.edit_camera, self._query_mesh(), mode,
                    rect, int(self.viewport_width), int(self.viewport_height),
                    cache=self._pick_cache, occlusion=occlusion,
                )
            except Exception as exc:  # noqa: BLE001 - see `_gpu_failed`
                self._gpu_failed(exc)
        return elements_in_rect(
            self._objects.edit_camera,
            self._query_mesh(),
            mode,
            rect,
            self.viewport_width,
            self.viewport_height,
            cache=self._pick_cache,
            occlusion=occlusion,
        )

    def _elements_in_polygon(self, polygon, occlusion: bool) -> set:
        """Lasso Select's pick: the elements of the active mode whose corners all lie inside `polygon` (window
        pixels) - the GPU ID buffers, else the CPU picker (as `_elements_in_rect`)."""
        mode = self.selection.mode
        width, height = int(self.viewport_width), int(self.viewport_height)
        found = None
        rm = self._gpu_pick_mesh()
        if rm is not None:
            try:
                found = gpu_elements_in_region(
                    self.viewport.gpu_picker, rm, self._objects.edit_camera, self._query_mesh(), mode,
                    lambda p: point_in_polygon(p, polygon), polygon_bounds(polygon), width, height,
                    cache=self._pick_cache, occlusion=occlusion,
                )
            except Exception as exc:  # noqa: BLE001 - see `_gpu_failed`
                self._gpu_failed(exc)
        if found is None:
            found = elements_in_polygon(
                self._objects.edit_camera, self._query_mesh(), mode, polygon, width, height,
                cache=self._pick_cache, occlusion=occlusion,
            )
        return found

    def _set_hovered(self, hovered) -> bool:
        """Setzt `selection.hovered` (reiner UI-State, kein History-Eintrag) und
        benachrichtigt den Viewport nur bei einer echten Änderung."""
        current = self.selection.hovered
        # IDs sind int-Subklassen: VertexId(3) == EdgeId(3) - Typ mitvergleichen.
        if type(current) is type(hovered) and current == hovered:
            return False
        self.selection.hovered = hovered
        if self.viewport is not None:
            self.viewport.on_selection_changed()
        self._soft_hover_changed()
        return True

    def _execute_drag(self, step: DragStep) -> bool:
        drag = Drag(step.command, step.dx, step.dy)
        outcome = self.interaction.grab(drag)
        if outcome is not PASS:
            # The open preview owns the mesh and the selection; navigation still runs. (A handle
            # pressed before the preview opened would arm a Tweak here.)
            return outcome
        outcome = self.interaction.handle(drag)  # a running drag selection; a refused gesture swallows its drags
        if outcome is not PASS:
            return outcome
        gizmo = self._pointer_tools.gizmo_press
        if gizmo is not None and step.command in (commands.SELECT_DRAG, commands.SELECT_DRAG_ADD):
            return self._gizmo_step(gizmo, step.dx, step.dy)
        if step.command in (commands.SELECT_DRAG, commands.SELECT_DRAG_ADD):
            return self._pointer_tools.start_drag_select(step.command)
        if step.command == commands.TWEAK:
            return self._tweak_step(step.dx, step.dy)
        if not self._navigate(step.command, step.dx, step.dy, snap=True):
            return False
        # Eine laufende Orbit-/Pan-Geste löscht Hover (während einer Knife-
        # Session die Knife-Vorschau; Start und Pfad bleiben); er kehrt mit
        # der nächsten Mausbewegung nach dem Release zurück.
        if self.interaction.grab(Leave()) is PASS:
            self._set_hovered(None)
        return True

    def _navigate(self, command: str, dx: float, dy: float, *, snap: bool = False) -> bool:
        """Orbit / Pan one step. `snap` (the pointer ORBIT gesture only, V-1): Shift held snaps the camera to the
        nearest standard view; the transform's Alt-orbit (`_navigate_during_transform`) never snaps."""
        if command == commands.ORBIT:
            self._camera_view_route("orbit")
            self._orbit_step(-dx * ORBIT_RADIANS_PER_PX, -dy * ORBIT_RADIANS_PER_PX, snap)
        elif command == commands.PAN:
            self._camera_view_route("pan")
            self.camera.pan(dx, dy, self.viewport_width, self.viewport_height)
        else:
            return False
        self._camera_view_follow()
        self._camera_changed()
        return True

    # -- Views: ortho / standard views (WP Ortho / Views, Manu V-1/V-2 2026-10-28) ------------------------

    @property
    def view_name(self) -> str | None:
        """The standard view the camera is snapped to ("Front", ...), None = a free view."""
        return self._view_name

    @property
    def view_text(self) -> str:
        """HUD / status text of the view: "Persp", "Ortho", "Front · Ortho", "Front · Persp"; in the camera view
        „Kamera ›Kamera 1‹ · 85 mm“ (AD-042 §5.7)."""
        likeness = self.camera_view_text
        if likeness is not None:
            return likeness
        projection = "Ortho" if self.camera.ortho else "Persp"
        return projection if self._view_name is None else f"{self._view_name} · {projection}"

    def _orbit_step(self, d_yaw: float, d_pitch: float, snap: bool) -> None:
        """One orbit step. In the pointer ORBIT gesture (`snap`) the gesture keeps virtual angles: with Shift held
        the camera shows the nearest standard view of them, orthographic (V-1, V-2); Shift up returns to them.
        A free step from a snapped view leaves the view and, unless ortho was switched on by hand, ortho too."""
        camera = self.camera
        if not snap:
            self._leave_view()
            anchor = self._orbit_anchor_point()
            if anchor is None:
                camera.orbit(d_yaw, d_pitch)
            else:
                camera.orbit_about(anchor, d_yaw, d_pitch)
            return
        if self._orbit_virtual is None:
            self._orbit_virtual = (camera.yaw, camera.pitch)
        yaw, pitch = self._orbit_virtual
        max_pitch = math.radians(85)
        self._orbit_virtual = (yaw + d_yaw, max(-max_pitch, min(max_pitch, pitch + d_pitch)))
        self._apply_orbit_virtual()

    def _apply_orbit_virtual(self) -> None:
        """The camera for the running orbit gesture's virtual angles and the held Shift."""
        if self._shift_held:
            self._camera_view_route("snap")  # AD-042 §5.4: leaving re-seeds the virtual angles from the free view
        yaw, pitch = self._orbit_virtual
        if self._shift_held:
            name, snap_yaw, snap_pitch = nearest_standard_view(yaw, pitch)
            if self._view_name is None:
                self._ortho_auto = not self.camera.ortho
            self._view_name = name
            self._set_view(snap_yaw, snap_pitch, ortho=True)
            self._set_status(f"View: {self.view_text}")
        else:
            self._leave_view()
            self._set_view(yaw, pitch)

    def _set_view(self, yaw: float, pitch: float, ortho: bool | None = None) -> None:
        """The orbit gesture's absolute angles, turned about the orbit anchor (Dynamic Orbit Focus) or the target."""
        anchor = self._orbit_anchor_point()
        if anchor is None:
            self.camera.set_view(yaw, pitch, ortho=ortho)
        else:
            self.camera.set_view_about(anchor, yaw, pitch, ortho=ortho)

    # -- Dynamic Orbit Focus (docs/WP_DYNAMIC_ORBIT_FOCUS.md) ------------------------------------------------

    @property
    def orbit_focus(self) -> OrbitFocus | None:
        """The remembered worked area (object space of its object), None = none yet."""
        return self._orbit_focus

    def orbit_focus_world(self) -> tuple | None:
        """The focus (last click or worked area) in world while its object exists, None otherwise."""
        focus = self._orbit_focus
        obj = None if focus is None else self.scene.objects.get(focus.object_id)
        return None if obj is None else object_space.to_world(self._objects.placed(obj), focus.position)

    def set_orbit_focus_world(self, point, object_id=None) -> None:
        """Puts the focus at a world point in the space of `object_id` (default: the focus's own object); used to
        keep it in place across a change of that object's space (Apply Transform). None clears it."""
        if point is None:
            self._orbit_focus = None
            return
        oid = object_id if object_id is not None else (
            self._orbit_focus.object_id if self._orbit_focus is not None else self.scene.edit_object_id)
        obj = self.scene.objects.get(oid)
        if obj is None:
            self._orbit_focus = None
            return
        source = self._orbit_focus.source if self._orbit_focus is not None else "work"
        self._orbit_focus = OrbitFocus(oid, object_space.to_object(self._objects.placed(obj), tuple(point)), source)

    def _update_orbit_focus(self, change, snapshots: tuple, source: str = "work") -> None:
        """The worked area of one committed step (or Undo / Redo) becomes the focus; a step without geometric work
        keeps it. `snapshots` = selections whose vertices are preferred, in order (after the step, before it)."""
        if change is None:
            return
        mesh = self.scene.mesh
        if self._focus_tracker.mesh is not mesh:
            self._focus_tracker.bind(mesh)  # a desync (edit object switched without `_follow_edit_object`): skip
            return
        edit_id = self.scene.edit_object_id
        preferred = [self._snapshot_vertices(mesh, snap) for snap in snapshots if snap[5] == edit_id]
        point = focus_point(change, mesh, self._query_mesh(), preferred)
        if point is not None:
            self._orbit_focus = OrbitFocus(edit_id, point, source)

    @staticmethod
    def _snapshot_vertices(mesh: Mesh, snapshot: tuple) -> set:
        """Vertex ids of a `_selection_snapshot` (removed vertices kept: Delete prefers what it removed)."""
        mode, vertices, edges, faces = snapshot[:4]
        if mode is SelectionMode.VERTEX:
            return set(vertices)
        out: set = set()
        if mode is SelectionMode.EDGE:
            for eid in edges:
                if mesh.is_valid_edge(eid):
                    out.update(mesh.edge_vertices(eid))
        elif mode is SelectionMode.FACE:
            for fid in faces:
                if mesh.is_valid_face(fid):
                    out.update(mesh.face_vertices(fid))
        return out

    def _orbit_anchor_point(self):
        """The world point the running orbit gesture turns about, resolved once on its first step; None = the
        camera target (the classic orbit). Order: the worked area (its object is the edit object, modes 1-3), the
        selection's centre (mode 4: the selected objects' pivots), else the target. Never the Working Pivot."""
        if self._orbit_anchor is None:
            point = self._resolve_orbit_anchor() if self.dynamic_orbit_focus else None
            if point is not None and self.camera.project_to_screen(point, max(1, self.viewport_width),
                                                                   max(1, self.viewport_height)) is None:
                point = None  # behind the camera: turning about it would swing the view away
            self._orbit_anchor = (point,)
        return self._orbit_anchor[0]

    def _resolve_orbit_anchor(self):
        # Manu 2026-11-08: "Priorität hat allerdings immer die Auswahl" - the selection first, the focus (last
        # click or work) only without one.
        scene = self.scene
        if self.selection.mode is SelectionMode.OBJECT:
            point = self._gizmo_object_pivot()
        else:
            vertex_ids = resolve_selection_vertices(scene.mesh, self.selection, self.selection.mode)
            point = None if not vertex_ids else object_space.to_world(
                scene.edit_object, selection_pivot(self._query_mesh(), vertex_ids))
        return point if point is not None else self.orbit_focus_world()

    def focus_on_elements(self, ids) -> None:
        """A click / Box / Lasso / Paint picked these components of the edit object: their centroid (on the drawn
        mesh, like the selection centre) becomes the focus (Manu 2026-11-08: "Ein Klick auf ein Objekt oder ein
        Element setzt immer den Fokuspunkt neu"). Nothing known = no change."""
        mesh, shown = self.scene.mesh, self._query_mesh()
        vertex_ids: set = set()
        for hit in ids:
            if isinstance(hit, VertexId):
                if mesh.is_valid_vertex(hit):
                    vertex_ids.add(hit)
            elif isinstance(hit, EdgeId):
                if mesh.is_valid_edge(hit):
                    vertex_ids.update(mesh.edge_vertices(hit))
            elif isinstance(hit, FaceId) and mesh.is_valid_face(hit):
                vertex_ids.update(mesh.face_vertices(hit))
        if vertex_ids:
            self._orbit_focus = OrbitFocus(self.scene.edit_object_id, selection_pivot(shown, vertex_ids), "select")

    def focus_on_object(self, object_id) -> None:
        """A click on an object in mode `4`: its pivot becomes the focus."""
        obj = self.scene.objects.get(object_id)
        if obj is not None:
            self._orbit_focus = OrbitFocus(object_id, tuple(obj.pivot), "select")

    def _leave_view(self) -> None:
        """Out of a snapped standard view; its automatic ortho goes with it (V-2)."""
        if self._view_name is None:
            return
        self._view_name = None
        if self._ortho_auto:
            self.camera.set_ortho(False)
        self._ortho_auto = False
        self._set_status(f"View: {self.view_text}")

    def _toggle_ortho(self) -> bool:
        """`TOGGLE_ORTHO` (V-2): Ortho <-> Persp at any time; view state only (no History, not saved). Ortho set by
        hand stays when a free orbit leaves a snapped view."""
        self._camera_view_route("ortho")
        self.camera.set_ortho(not self.camera.ortho)
        self._ortho_auto = False
        self._camera_changed()
        self._set_status(f"View: {self.view_text}")
        self._refresh_hover()
        return True

    def _navigate_during_transform(self, dx: float, dy: float) -> bool:
        """Alt held while a transform is armed or runs: Orbit (Alt+Shift: Pan) like Alt+LMB, without a
        button. The gesture is not stepped - Move/Scale continue in the new view (they read the camera per
        step); the Rotate dial keeps its virtual cursor but re-projects its pivot, so its angle can jump."""
        if dx == 0 and dy == 0:
            return False
        return self._navigate(commands.PAN if self._shift_held else commands.ORBIT, dx, dy)

    def _execute_click(self, click: Click, button: str) -> bool:
        if click.command == commands.REGION_CLICK or click.command in _SELECT_COMMANDS:
            refusal = self.can_run(click.command, RunContext("click"))
            if refusal is not None:
                return self._refused(refusal)
        if click.command == commands.REGION_CLICK:
            return self._region_click(click.x, click.y)
        if click.command in _SELECT_COMMANDS:
            self.select_at(click.command, click.x, click.y)
            return True
        return False

    _edge_click_last: tuple[float, EdgeId] | None = None  # (time, edge) of the latest edge click
    _edge_click_prev: EdgeId | None = None  # the edge clicked before it: the "from" of a Shift+double-click range

    def select_at(self, command: str, x: float, y: float) -> bool:
        """Klick-Selektion, Modifier-Variante AP-03 (WP-06 B2, A7/E13), im
        aktiven Modus (Vertex/Edge/Face, B5b E43).

        Treffer: SELECT ersetzt, SELECT_ADD fügt hinzu, SELECT_REMOVE entfernt,
        SELECT_TOGGLE schaltet um. Klick ins Leere: nur SELECT leert, die
        Modifier-Commands lassen die Auswahl unverändert. `Selection.mode`
        wird nicht angefasst, kein History-Eintrag. True = die Auswahl hat
        sich tatsächlich geändert (nur dann wird der Viewport benachrichtigt)."""
        if self.viewport is None:
            return False
        if self._skeleton.pose_mode:
            picked = self._skeleton.pick_bone(x, y)  # AD-028 §8.4: a click in pose mode picks a bone
            if picked:
                self._weight_view_follow()
            return picked
        if self.selection.mode is SelectionMode.OBJECT:
            return self._objects.select_at(command, x, y)
        selection = self.selection
        before = selection_state(selection)
        hit = self._pick(x, y)
        if hit is not None:
            self.focus_on_elements((hit,))  # also when the selection does not change (a selected element)
        if (
            isinstance(hit, EdgeId)
            and selection.mode is SelectionMode.EDGE
            and command in (commands.SELECT, commands.SELECT_ADD)
        ):
            now = self.knife_clock()
            last = self._edge_click_last
            if last is not None and last[1] == hit and now - last[0] <= EDGE_DOUBLE_CLICK_S:
                self._edge_click_last = None  # a third click starts over
                self._edge_double_click(command, hit, self._edge_click_prev)
                self.viewport.on_selection_changed()
                return selection_state(selection) != before
            if last is not None and last[1] != hit:
                self._edge_click_prev = last[1]
            self._edge_click_last = (now, hit)
        if hit is None:
            if command == commands.SELECT:
                selection.clear()
        elif command == commands.SELECT:
            selection.set({hit})
        elif command == commands.SELECT_ADD:
            selection.add({hit})
        elif command == commands.SELECT_REMOVE:
            selection.remove({hit})
        elif command == commands.SELECT_TOGGLE:
            selection.toggle(hit)
        if selection_state(selection) == before:
            return False
        self.viewport.on_selection_changed()
        self._soft_preview_refresh()
        return True

    #: B2-Name, bleibt als Weiterleitung (E43).
    select_vertex_at = select_at

    # -- Box / Paint Select (2026-10-15, Playground tools promoted, Manu) ------------------
    #
    # Box: Selection Lab KEEP (`playground/experiments/selection/decision.md`). Paint: planned
    # there ("Paint Select"), first built here. Manu 2026-10-15: the press point decides - in
    # empty space a box, on the mesh a paint stroke; no modifier replaces, Shift adds. Ctrl+drag
    # is Tweak ("Auswahl weicht"), so removing works by click only. Like a click, neither is a
    # History step. Not in mode `4` (`PROVISIONAL`).

    @property
    def selection_box(self) -> tuple[float, float, float, float] | None:
        """The rubber band of a running Box Select (min x, min y, max x, max y in window
        pixels), for the window to draw; None otherwise."""
        drag = self._pointer_tools.drag_select
        if drag is None or drag.kind != "box" or drag.cancelled:
            return None
        return normalized_rect(drag.start, drag.end)

    @property
    def selection_lasso(self) -> list[tuple[float, float]] | None:
        """The outline of a running Lasso Select (window pixels, in drawing order; the window
        closes it back to the first point), for the window to draw; None otherwise."""
        drag = self._pointer_tools.drag_select
        if drag is None or drag.kind != "lasso" or drag.cancelled:
            return None
        return list(drag.points)

    @property
    def selection_through(self) -> bool:
        """True while a running Box / Lasso would select through the mesh if released now: Alt is
        held (WP Toolbox Gaps A2, Manu 2026-10-23: "nach dem Gummiband-Aufziehen Alt gedrückt
        halten"). Alt at the press is still Orbit - by then the drag is no selection. The window
        draws the band in the through colour."""
        drag = self._pointer_tools.drag_select
        return drag is not None and drag.kind in ("box", "lasso") and not drag.cancelled and self._alt_held

    # -- Working Pivot (2026-10-28, Manu U-1..U-4, AD-012 addendum; `mirai.pivot`) ----------------------
    # Hold the key + LMB click places it, a tap switches it off / on (U-1); a click on the mesh lands inside the
    # volume, Shift on a vertex / edge point (U-2); it stays until replaced or off, and is no undo step (U-3); W/E/R
    # keep World axes and turn / scale around it (U-4). Mode `4` keeps the objects' own pivots (AD-021 Q-13). The
    # hold key and the pivot are `controllers.pointer_tools`' since AD-027 M4.

    @property
    def working_pivot(self) -> WorkingPivot | None:
        """The placed Working Pivot (also while off or on another object); None = never placed."""
        return self._pointer_tools.working_pivot

    @property
    def active_pivot(self):
        """The Working Pivot's position (edit-object space) when W/E/R use it - placed, on, of the edit object, not
        in mode `4`; None = the selection centre as before."""
        pivot = self._pointer_tools.working_pivot
        if pivot is None or not pivot.enabled or pivot.object_id != self.scene.edit_object_id:
            return None
        if self.selection.mode is SelectionMode.OBJECT:
            return None
        return pivot.position

    @property
    def pivot_placing(self) -> bool:
        """True while the placement key is held."""
        return self._pointer_tools.pivot.key is not None

    def pivot_marker_items(self) -> list:
        """What the window draws for the Working Pivot (`viewport.gizmo.pivot_marker_items`): the active pivot,
        also during a gesture, and the dimmed preview while placing; [] otherwise."""
        if self.viewport is None or self.knife_active:
            return []
        items = []
        edit = self.scene.edit_object
        pivot = self.active_pivot
        if pivot is not None:
            world = object_space.to_world(edit, pivot)
            items += _gizmo.pivot_marker_items(self.camera, world, scale=self.gizmo_scale)
        hold = self._pointer_tools.pivot
        if hold.key is not None and hold.preview is not None and not hold.dragging:
            world = object_space.to_world(edit, hold.preview)
            items += _gizmo.pivot_marker_items(self.camera, world, scale=self.gizmo_scale, preview=True)
        return items

    # -- Skeleton (AD-028 §6-§8, `controllers.skeleton`; keys and texts `PROVISIONAL`) ------------------------

    def bone_items(self) -> list:
        """What the window draws for the bones (`viewport.gizmo.DrawItem`, world space, AD-028 §8.5): a line head ->
        tail per bone in its posed placement and a cross at its head, the current bone highlighted, dimmed outside pose
        mode; [] without a rig or viewport, and during a Knife session."""
        if self.viewport is None or self.knife_active:
            return []
        return self._skeleton.bone_items(self.camera, self.gizmo_scale)

    @property
    def pose_mode(self) -> bool:
        """True while pose mode is on (a mode read by `can_run`, AD-028 §8.2)."""
        return self._skeleton.pose_mode

    @property
    def current_bone(self):
        """The current bone's `BoneId` (the one pose, Reset and the weight gestures act on), None without bones."""
        return self._skeleton.current_bone

    @property
    def pose(self) -> dict:
        """The pose (view state, AD-028 §6): `BoneId -> skinning.BonePose`, rest bones absent."""
        return dict(self._skeleton.pose)

    @property
    def posed(self) -> bool:
        """Some bone of the rig has a non-identity pose (AD-028 §7.1)."""
        return self._skeleton.posed()

    def rig_status_text(self) -> str | None:
        """The HUD's "Rig" row (AD-028 §8.5): current bone · n bones · rest / posed · pose mode; None without a rig."""
        return self._skeleton.status_text()

    @property
    def current_bone_name(self) -> str | None:
        """The current bone's name (what `7` / `8` and the pose gestures act on), None without bones."""
        bone = self._skeleton.current_bone
        return None if bone is None else self._skeleton.bone_name(bone)

    @property
    def edit_mesh_posed_and_bound(self) -> bool:
        """AD-028 §7.1: the rig is posed and the edit mesh is bound - position and topology edits are refused
        (`can_run` stage 7, policy 2). Read-only; the HUD's warning badge."""
        skeleton = self._skeleton
        return skeleton.posed() and skeleton.bound(self.scene.mesh)

    @property
    def gesture_label(self) -> str | None:
        """The running hold-key gesture's own label ("Pose Rotate", "Set weight", ...), None = no gesture."""
        gesture = self._gesture
        return None if gesture is None else getattr(gesture, "label", None)

    # -- Transform gizmo (2026-10-21, promoted from the Playground, Manu "Gizmo nach src/") -----
    #
    # AD-016 D3 (Artist verdict 2026-09-21): the gizmo is an entry point. An LMB press on a handle (no
    # modifier) takes priority over the selection click: a click only sets the axis constraint (like X/Y/Z),
    # click + drag also runs the current tool - the last W/E/R, Move until one is pressed (D2) - along it, the
    # release commits, Esc cancels. A miss falls through unchanged. The drag is the LMB-drag transform
    # (`_transform_arm` / `GestureSession.motion` with `TWEAK_KEY` and the selection as the target), so it is one
    # History step, honours Soft Selection and Symmetry, and is refused where W/E/R is.
    # 2026-10-28 (Manu A1/A4/A5, E2/E3/E5): with one-shot constraints a handle click sets the one-shot constraint
    # (like X) and a handle drag is constrained for that drag only (commit clears, Esc restores what was pending);
    # inside a handle's pick zone the handle wins over the mesh hover; session sizes `gizmo_size_name`.
    # World frame only (normal space is not in the app); shown for point / edge / face selections, also of a
    # placed edit object (2026-10-23: at the selection's world position, in the world camera; the tools turn
    # the world axes into object space, E-8), hidden while any gesture runs. Look and sizes `PROVISIONAL` (`viewport.gizmo`).
    # Object level (2026-10-23): in mode `4` it sits at the centroid of the selected non-Reference objects'
    # world pivots and drives the object gesture (`ObjectController.arm_gesture`, the same Tweak path), in the world camera.

    def _gizmo_pivot(self):
        """The selection's centroid (world), cached until the selection or the vertex positions change;
        None when the gizmo is not shown: off, no viewport, Knife session, nothing selected. In
        mode `4` see `_gizmo_object_pivot`. With a placed edit object the centroid is mapped to world
        (`object_space.to_world`, an exact pass-through while the placement is identity); the cache
        holds the object-space centroid, so a placement change needs no invalidation."""
        viewport = self.viewport
        if not self.gizmo_enabled or viewport is None or self.knife_active:
            return None
        if self._skeleton.pose_mode:
            return self._skeleton.gizmo_pivot()  # AD-028 §8.4: at the current bone's posed head
        if self.selection.mode is SelectionMode.OBJECT:
            return self._gizmo_object_pivot()
        ids = self._pointer_tools.active_selection_ids()
        if not ids:
            return None
        shown = self._query_mesh()  # §15: the centroid of the drawn mix while a target is dialled in
        key = (viewport.geometry_revision, id(self.scene.mesh), id(shown), self.selection.mode, len(ids),
               hash(frozenset(ids)))
        cache = self._gizmo_cache
        if cache is not None and cache[0] == key:
            pivot = cache[1]
        else:
            mesh = self.scene.mesh
            vertex_ids = resolve_selection_vertices(mesh, self.selection, self.selection.mode)
            pivot = selection_pivot(shown, vertex_ids) if vertex_ids else None
            self._gizmo_cache = (key, pivot)  # also with a Working Pivot: `_gizmo_frame` keys on it
        if pivot is not None and self.active_pivot is not None:
            # The gizmo shows where W/E/R turn and scale: the Working Pivot while it is on (U-1).
            pivot = self.active_pivot
        return None if pivot is None else object_space.to_world(self.scene.edit_object, pivot)

    def _gizmo_object_pivot(self):
        """Mode `4`: the centroid of the selected objects' world pivots, References excluded (they are
        locked, `ObjectController.targets`); None when no movable object is selected. Cheap, so not cached."""
        scene = self.scene
        targets = [
            obj
            for obj in group_leaves(scene, self.selection.objects)  # a selected group stands for its members
            if obj.state is not ObjectState.REFERENCE
        ]
        # A mirror pair is one unit (proposal §5.4): with both selected the gizmo sits on the driver.
        ids = {obj.id for obj in targets}
        followers = set()
        for obj in targets:
            pair = scene.mirror_pair_of(obj.id)
            if pair is not None and pair.other(obj.id) in ids:
                followers.add(max(pair.a, pair.b))
        targets = [obj for obj in targets if obj.id not in followers]
        if not targets:
            return None
        points = [object_space.to_world(obj, obj.pivot) for obj in targets]
        return tuple(sum(p[i] for p in points) / len(points) for i in range(3))

    def _gizmo_frame(self) -> tuple[list, list]:
        """The gizmo's axes and planes in world space: the world axes, or in Normal space (C1) the
        selection's frame (`transform_space.normal_frame`: X/Y/Z for one face, Z only otherwise, nothing
        but the free handles when the selection has no normal). Mode `4` stays on the world axes (the
        object gesture). Cached with the same key as the pivot."""
        if (
            self._gestures.orientation == transform_space.WORLD
            or self.selection.mode is SelectionMode.OBJECT
            or self._skeleton.pose_mode
        ):
            return _gizmo.WORLD_AXES, _gizmo.WORLD_PLANES
        # The pivot is computed first (`_gizmo_pivot`), so its cache key is current here.
        key = self._gizmo_cache[0] if self._gizmo_cache is not None else None
        cache = self._gizmo_frame_cache
        if key is None or cache is None or cache[0] != key:
            frame = transform_space.normal_frame(self.scene.mesh, self.selection)
            self._gizmo_frame_cache = (key, frame)
        else:
            frame = cache[1]
        if frame is None:
            return [], []
        edit = self.scene.edit_object

        def world(v):
            return object_space.axis_to_world(edit, v)

        axes = [(name, world(d)) for name, d in frame.axes()]
        planes = [(name, world(a), world(b)) for name, a, b in frame.planes()]
        return axes, planes

    @property
    def _gizmo_camera(self):
        """The gizmo lives in world space, at both levels: the pivot is a world point and the handles
        are the world axes. (While the edit object is unplaced this is the same camera as before.)"""
        return self.camera

    def gizmo_camera_uniforms(self) -> list[float]:
        """The `view` + `proj` uniforms `draw_gizmo` needs: no model matrix, the items are world points."""
        return self.viewport.world_camera_uniforms()

    def _gizmo_pivot_if_shown(self):
        """`_gizmo_pivot()` while the gizmo is up: not while a transform key is down, any drag gesture runs
        or the Re-Symmetrize preview is open."""
        if (
            self._gesture is not None
            or self._pointer_tools.drag_select is not None
            or self.resymmetrize_preview is not None
        ):
            return None
        return self._gizmo_pivot()

    @property
    def gizmo_tool(self) -> str:
        """The tool the gizmo shows and a handle drag runs (`move` / `rotate` / `scale`)."""
        return _GIZMO_TOOLS.get(self.tweak_command, "move")

    @property
    def gizmo_constraint(self) -> str | None:
        return self._gestures.axis_constraint

    def gizmo_items(self) -> list:
        """What the window draws for the gizmo (`viewport.gizmo.draw_items`), [] while it is not shown.
        The handle under the cursor is highlighted (hover feedback; it never arms anything)."""
        pivot = self._gizmo_pivot_if_shown()
        if pivot is None:
            return []
        camera = self._gizmo_camera
        hover = None
        if self._cursor is not None and not self.pointer.active:
            hover = self._gizmo_handle_at(*self._cursor, pivot=pivot)
        axes, planes = self._gizmo_frame()
        return _gizmo.draw_items(
            camera, pivot, self.gizmo_tool, self._gestures.axis_constraint, hover, axes, planes, scale=self.gizmo_scale
        )

    @property
    def gizmo_scale(self) -> float:
        """The session size as the gizmo's fraction of the eye distance (`viewport.gizmo.GIZMO_SIZES`)."""
        return _gizmo.GIZMO_SIZES[self.gizmo_size_name]

    def _gizmo_handle_at(self, x: float, y: float, pivot=None) -> str | None:
        pivot = self._gizmo_pivot_if_shown() if pivot is None else pivot
        if pivot is None:
            return None
        axes, planes = self._gizmo_frame()
        return _gizmo.pick_handle(
            self._gizmo_camera, pivot, axes, planes, self.gizmo_tool, x, y,
            int(self.viewport_width), int(self.viewport_height), scale=self.gizmo_scale,
        )

    def _gizmo_press(self, input: Input) -> None:
        """LMB press without a modifier on a handle: it owns the gesture and sets the constraint now."""
        if not self.gizmo_enabled or input.value != "LEFT" or input.modifiers or self._cursor is None:
            return
        handle = self._gizmo_handle_at(*self._cursor)
        if handle is None:
            return
        gestures = self._gestures
        self._pointer_tools.press_gizmo(handle, tuple(self._cursor), gestures.axis_constraint)
        # `center` (free Move / Rotate trackball / uniform Scale) and `screen` (Rotate about the view axis)
        # are the unconstrained handles.
        gestures.axis_constraint = None if handle in ("center", "screen") else handle
        self._set_hovered(None)
        self._set_status(gestures.constraint_status())

    def _gizmo_step(self, gizmo, dx: float, dy: float) -> bool:
        """A drag step of a gesture that started on a handle (`gizmo`, the press session; refused drags it swallowed
        itself): the first one arms the current tool on the selection (an LMB-drag transform with the selection as
        target), every step drives it."""
        gesture = self._gesture
        if gesture is None:
            if self.viewport is None or self._refused_tweak():
                gizmo.refused = True
                return False
            if not self._transform_arm(self.tweak_command, TWEAK_KEY):
                gizmo.refused = True
                return False
            gesture = self._gesture
        elif gesture.key != TWEAK_KEY:
            return False
        stepped = gesture.motion(dx, dy)
        if self._gesture is None:
            gizmo.refused = True  # refused at begin (seam, symmetric Soft)
        return stepped

    def _refused_tweak(self) -> bool:
        """The first step of a gizmo / Tweak drag asks `can_run(TWEAK)` (a Knife session, the host gate)."""
        refusal = self.can_run(commands.TWEAK, RunContext("drag"))
        if refusal is None:
            return False
        self._refused(refusal)
        return True

    def _gizmo_release(self, gizmo, clicked: bool) -> bool:
        """LMB released: commit a running handle drag; a plain click on a handle leaves just the constraint."""
        self.interaction.end_press(gizmo)
        gesture = self._gesture
        if gesture is not None and gesture.key == TWEAK_KEY:
            return gesture.commit()
        self._refresh_hover()
        return clicked

    # -- `Tweak` drag command (2026-10-15, Tweak Lab V2 "Silo" KEEP, Manu: "Ctrl+LMB, Auswahl weicht") ------
    # 2026-10-28 (Manu A3): its Ctrl+LMB-drag binding is removed (keymap.json and the code default); the command
    # stays bindable (E4). "Tweak" in user-facing text now means the hold-key gesture (A2).

    def _tweak_step(self, dx: float, dy: float) -> bool:
        """The `Tweak` drag: the first step arms `tweak_command` (the last W/E/R, Move by default)
        like holding its key - target = the selection, else the element under the press point
        (Tweak Lab rule; the selection is not changed) - and every step drives it. Ctrl may be
        let go during the drag; the LMB release commits, Esc cancels (`_cancel`). A refused drag swallows the rest
        of its steps (`pointer_tools.swallow`)."""
        tools = self._pointer_tools
        gesture = self._gesture
        if gesture is None:
            if self.viewport is None or self._refused_tweak():
                tools.swallow()
                return False
            if self.selection.mode is not SelectionMode.OBJECT:
                press = self._press_point if self._press_point is not None else self._cursor
                if not tools.active_selection_ids() and press is not None:
                    self._set_hovered(self._pick(*press))
            if not self._transform_arm(self.tweak_command, TWEAK_KEY):
                tools.swallow()
                return False
            gesture = self._gesture
        elif gesture.key != TWEAK_KEY:
            return False
        stepped = gesture.motion(dx, dy)
        if self._gesture is None:
            # Refused at begin (seam, symmetric Soft): no re-arm until the release.
            tools.swallow()
        return stepped

    def _camera_changed(self) -> None:
        self._brush.camera_changed()  # a running brush stroke forgets its last dab (screen points mean nothing now)
        if self.viewport is not None:
            self.viewport.on_camera_changed(self.viewport_width / self.viewport_height)

    def update_viewport(self, delta_t: float) -> None:
        """Viewport-Tick (delta_t in Sekunden).

        Gate 3: bewusst ein No-op (kein Viewport vorhanden). Existiert als
        stabiler Integrationspunkt.
        Gate 7: Ruft `Viewport.sync()` auf, wenn ein Viewport gebunden ist
        (nach `init_scene()`). Dadurch fließen Kamera-/Geometry-/Selection-
        Dirty-States in die GPU-Ressourcen. Ohne gebundenen Viewport
        (z. B. vor `init_scene()`) bleibt es ein No-Op.
        WP-VIEW-PERF-01 Slice 2: picks a hover left stale by `coalesce_hover` first
        (`flush_hover`), once per tick.
        """
        self._paint_room.frame()  # AD-037 §12: the stroke's placements within the frame budget (and its finish)
        self._weight_room.frame()  # AD-041 §4: the weight stroke's placements within the frame budget
        self._brush.frame()  # Brush Mode: a coalesced stroke's step for this frame (time-budgeted dabs)
        if self._likeness.pending_photo is not None:
            self._likeness_photo_step()  # AD-042 §8.1: the decode after the frame that showed the status line
        if self.viewport is not None:
            self.flush_hover()
            if self._paint_room.session is not None and self._paint_room.obj is not self.scene.edit_object:
                self.close_paint_room("Paint Room closed: the edit object changed")
            if self._brush.session is not None and self._brush.obj is not self.scene.edit_object:
                self.close_brush_mode("Brush Mode closed: the edit object changed")
            if self._weight_room.session is not None:
                if self._weight_room.obj is not self.scene.edit_object:
                    self.close_weight_room("Weight Room geschlossen: das Edit-Objekt hat gewechselt")
                else:
                    self._weight_room.show_heat()  # AD-041 §5: the current bone, its layer, the hidden faces
            if self._lookdev.preparing:
                self._prepare_lookdev_step()
            self._objects.sync_highlight()
            self.paint_display.update()  # AD-037: the changed tiles of every painted object to its live texture
            self._animation.tick(delta_t)  # AD-046 §12.2: playback (one bool check when idle), before the gaze
            self._objects.sync_gaze()
            self._push_region_tints()
            # skin first: the morph stage keeps its surface while a later stage (skin, SubD) reads it
            self.skin.refresh()
            self.morph.refresh()
            self.viewport.sync()
            if self._lookdev.open and self.viewport.shading == "lookdev":
                self._quality_step(delta_t)  # AD-040 §3.2: after the refreshes, so the signature sees this tick

    def shutdown(self) -> None:
        """Sauberes Herunterfahren: aktives Tool deaktivieren (kein stale State);
        eine laufende Knife-Session wird verworfen (wie Esc)."""
        self._knife.shutdown()
        if self._paint_room.session is not None:
            self.close_paint_room()
        if self._weight_room.session is not None:
            self.close_weight_room()
        self.close_brush_mode(status=None)
        if self._lookdev.open:
            self.close_lookdev()
        if self._likeness.view is not None:
            self.leave_camera_view(status=None)
        chain = self._skeleton.chain
        if chain is not None:
            chain.end(quiet=True)
        self.tool_manager.deactivate()