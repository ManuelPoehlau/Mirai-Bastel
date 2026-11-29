"""GestureController (AD-027 §3.4): the hold-key gestures as sessions in the slot (`GestureSession`, one kind per
gesture), their sticky constraint settings and the Soft live radius / flow of a running gesture.

A gesture is armed by its key (W/E/R, T, G, J, S / Alt+S, I in face mode, Ctrl+B) or by an LMB drag (a gizmo handle,
the `Tweak` drag command: `TWEAK_KEY`); nothing moves before the first motion (AD-016); the release of its key (or
of the LMB) commits at most one History entry, Esc restores the exact prior state. While it runs it is the slot's
session (owner `"transform"`): its `allows` is `can_run` stage 6 (a held gesture refuses the mode, placement and
topology commands, the other hold keys and the drag selections silently).

Behaviour as it was inside `Application` (AD-027 M6 moves it, nothing else). The kinds:

- `TransformGesture` - Move / Rotate / Scale on components through the `ToolManager` (also from the gizmo / Tweak);
- `ExtrudeGesture` - Extrude (hold T) through the `ToolManager`;
- `LoopSlideGesture`, `VertexSlideGesture` - hold G in edge / vertex mode, a journal from the first motion;
- `SurfaceSlideGesture` - Surface Slide (hold J): the vertices slide across the drawn surface (`mirai.surface_slide`);
- `SmoothGesture` - Smooth / Relax (hold S / Alt+S), a tap is one step; Soft live radius as W/E/R;
- `DeformGesture` - Inflate / Pinch (hold Shift+I / Shift+P), the Smooth gesture with a signed amount;
- `OffsetGesture` - Inset (hold I in face mode) / Bevel (hold Ctrl+B), topology built once past the threshold.

The axis / plane constraint, its mode (one-shot / sticky) and the transform space (World / Normal) are sticky
settings of this controller (AD-027 §3.1): a gesture reads them at `begin()`, the gizmo shows them.
"""

from __future__ import annotations

import dataclasses
import math
from typing import Callable, Optional

from core import EdgeId, FaceId, Mesh, ObjectId, Selection, SelectionMode, VertexId
from core.mesh import MeshChange
from core.operations import MeshDeltaCommand
from core.operations.transform import SeamConstraintError

from .. import regions as face_regions_api
from .. import symmetry_declarations, transform_space
from ..interaction import commands
from ..interaction.dial import PRECISION_GAIN
from ..interaction.session import (
    PASS,
    SILENT,
    Command,
    Drag,
    KeyRelease,
    Modifiers,
    Motion,
    Outcome,
    Press,
    Refusal,
    Release,
    RunContext,
)
from ..interaction.tools import resolve_selection_vertices
from ..mesh_geometry import circle_segments, mesh_center_and_radius
from ..mask import unblocked
from ..morph_targets import MORPH_COMMANDS
from ..soft_selection import (
    RADIUS_STEPS_PERCENT,
    SoftSettings,
    SoftSymmetryRefusal,
    soft_weights,
)
from ..surface_slide import (FLAG_BARRIER, FLAG_BOUNDARY, FLAG_CHAIN_END, SURFACE_SLIDE_LABEL, SlidePlan as SurfacePlan,
                             SlideSession, SlideStep, SurfaceSlideRefused, plan_surface_slide)
from ..symmetric_offset import SymmetricOffset
from ..symmetry import mirror_position
from ..symmetry_coordination import SymmetryIndex, SymmetryPairing, symmetry_pairing
from ..symmetric_ops import SymmetryRefusal
from ..topology.bevel import BEVEL_LABEL, BevelRefused, build_bevel, plan_bevel
from ..topology.connect_per_face import TopologyToolError
from ..topology.inset import INSET_LABEL, InsetRefused, build_inset, plan_inset
from ..topology.offset_build import OffsetBuild, OffsetRefused, face_normal
from ..topology.inflate_pinch import (
    INFLATE_LABEL,
    PINCH_DIRECTIONS,
    PINCH_LABEL,
    PINCH_PX_PER_UNIT,
    DeformPlan,
    DeformRefused,
    pinch_label,
    plan_inflate,
    plan_pinch,
)
from ..topology.smooth import PX_PER_STEP as SMOOTH_PX_PER_STEP, TAP_AMOUNT as SMOOTH_TAP_AMOUNT
from ..topology.smooth import RELAX_LABEL, SMOOTH_LABEL, SmoothPlan, SmoothRefused, plan_smooth
from ..topology.smooth_stroke import (
    MAX_DABS_PER_EVENT,
    MIN_SPACING_PX,
    SPACING as STROKE_SPACING,
    TANGENT_SMOOTHING,
    StrokeDirection,
    dab as stroke_dab,
    inflate_dab,
    pinch_dab,
)
from ..topology.loop_slide import LOOP_SLIDE_LABEL, LoopSlideRefused, SlidePlan, plan_loop_slide, slide_positions
from ..topology.vertex_slide import (
    VERTEX_SLIDE_LABEL,
    VertexSlidePlan,
    VertexSlideRefused,
    best_neighbour,
    plan_vertex_slide,
    vertex_slide_positions,
)
from ..viewport.picking import face_hit_position
from .services import AppServices
from viewport.overlay import TOOL_MIRROR_DIM_LAYER, TOOL_PREVIEW_LAYER

#: WP-06 B4 (E28): the hold-key gestures. Values: (label, verb, participle) for the status lines (E34, `PROVISIONAL`).
TRANSFORM_COMMANDS: dict[str, tuple[str, str, str]] = {
    commands.MOVE: ("Move", "move", "moved"),
    commands.ROTATE: ("Rotate", "rotate", "rotated"),
    commands.SCALE: ("Scale", "scale", "scaled"),
    commands.EXTRUDE: ("Extrude", "extrude", "extruded"),
    # 2026-10-15 (loop tools promoted): hold G, the same hold-key family as T.
    commands.LOOP_SLIDE: ("Loop Slide", "slide", "slid"),
    # Surface Slide (audit 2026-11-14 §13.4): hold J (Manu 2026-11-15, E6), the same hold-key family.
    commands.SURFACE_SLIDE: (SURFACE_SLIDE_LABEL, "slide", "slid"),
    # WP Toolbox Gaps C2: hold S / Alt+S, same family (a tap is one step).
    commands.SMOOTH: ("Smooth", "smooth", "smoothed"),
    commands.RELAX: ("Relax", "relax", "relaxed"),
    # Inflate / Pinch (2026-11-15, `PROVISIONAL`): hold Shift+I / Shift+P, the Smooth family with a signed amount.
    commands.INFLATE: (INFLATE_LABEL, "inflate", "inflated"),
    commands.PINCH: (PINCH_LABEL, "pinch", "pinched"),
    # 2026-10-29 (Manu: Inset, Bevel, Grundfunktion): hold I in face mode / hold Ctrl+B, the T family.
    commands.INSET: ("Inset", "inset", "inset"),
    commands.BEVEL: ("Bevel", "bevel", "beveled"),
}

#: The width gestures: topology built once when the drag starts, then only the new vertices move.
OFFSET_COMMANDS = (commands.INSET, commands.BEVEL)
#: WP Toolbox Gaps C2: the two hold keys of `mirai.topology.smooth`.
SMOOTH_COMMANDS = (commands.SMOOTH, commands.RELAX)
#: Inflate / Pinch (`mirai.topology.inflate_pinch`): the Smooth gesture with a signed amount (`DeformGesture`).
DEFORM_COMMANDS = (commands.INFLATE, commands.PINCH)
#: The stroke (LMB while S / Alt+S is held; Manu 2026-11-23): the modifiers its press may carry. Alt+S's Relax stroke
#: takes Alt+LMB, which is Orbit / SelectToggle otherwise - only while Alt+S is held (Manu's choice, 2026-11-23).
#: Inflate / Pinch strokes (2026-11-29) are held with Shift, and Ctrl (the sign) may be down at the press.
STROKE_PRESS_MODIFIERS = {
    commands.SMOOTH: frozenset(),
    commands.RELAX: frozenset({"alt"}),
    commands.INFLATE: frozenset({"shift", "ctrl"}),
    commands.PINCH: frozenset({"shift", "ctrl"}),
}
#: The transforms the gizmo drag (and the hold-key Tweak) can use (`Application.tweak_command`).
TWEAK_TRANSFORMS = (commands.MOVE, commands.ROTATE, commands.SCALE)

#: The pseudo key an LMB-drag transform (a gizmo handle drag; the `Tweak` drag command, unbound since 2026-10-28)
#: arms the gesture with; no key has this value, so a key release never ends it - the LMB release does. Not the
#: user-facing "Tweak", which is the hold-key gesture (Manu A2, 2026-10-28).
TWEAK_KEY = "LMB-tweak"

#: How long an axis / plane constraint lives (2026-10-28, Manu A1 + E1, `PROVISIONAL`; the switch is a session
#: setting for the comparison, `commands.CONSTRAINT_MODE_TOGGLE`, not saved). One-shot: the constraint applies to the
#: next Move / Rotate / Scale gesture (also when pressed while the key is armed) and its commit clears it; Esc keeps
#: it. Sticky: the B4.1 behaviour until 2026-10-28 - it stays until toggled off.
CONSTRAINT_ONE_SHOT = "one-shot"
CONSTRAINT_STICKY = "sticky"
CONSTRAINT_MODES = (CONSTRAINT_ONE_SHOT, CONSTRAINT_STICKY)

#: WP-06 B9 (E3, PROVISIONAL, agent-set): Extrude (and Inset / Bevel) mutate the topology when they begin, so unlike
#: Move/Rotate/Scale (AD-016: first motion begins) the pointer's net displacement since the arm must reach this many
#: logical pixels first; a tap or a hand tremble below it does nothing at all.
EXTRUDE_BEGIN_PX = 4.0
#: WP-06 B9 (E3, PROVISIONAL, agent-set): at release an Extrude whose |total distance| (an Inset / Bevel whose
#: width) is below this (world units) counts as cancelled - exact prior state, no history.
EXTRUDE_MIN_DISTANCE = 1e-6

#: WP-06 B4 (E32): constraint command -> `space` string (AD-012, `transform._resolve_space`).
CONSTRAINT_SPACES: dict[str, str] = {
    commands.CONSTRAIN_AXIS_X: "x",
    commands.CONSTRAIN_AXIS_Y: "y",
    commands.CONSTRAIN_AXIS_Z: "z",
    commands.CONSTRAIN_PLANE_XY: "xy",
    commands.CONSTRAIN_PLANE_XZ: "xz",
    commands.CONSTRAIN_PLANE_YZ: "yz",
}

#: AD-027 §3.3 stage 6: what a held W/E/R/T/G/S/I/Ctrl+B (armed or begun) refuses underneath it, silently (the
#: Playground session gate, AD-SYM-04 R-4, AD-021 M2-3): the mode, placement and topology commands, the other hold
#: keys, the morph keys and the drag selections. A second gesture key is refused by `GestureController.arm`, after
#: `Application` set `tweak_command` (so the HUD tool follows, as before).
GESTURE_REFUSES = frozenset(
    {
        *MORPH_COMMANDS,
        # AD-028: the rig, pose and weight commands (a bone gesture refuses them too: one rig change at a time)
        *commands.RIG_COMMANDS,
        commands.LASSO_ARM,
        commands.PIVOT_PLACE,
        commands.LIGHT_DRAG,
        *commands.MODE_COMMANDS,
        commands.APPLY_TRANSFORM,
        commands.CLEAR_TRANSFORM,
        commands.TOGGLE_REFERENCE,
        *commands.OBJECT_MANAGEMENT_COMMANDS,
        *commands.ATTACH_COMMANDS,
        commands.DETACH,
        commands.SELECT_LINKED,
        commands.WELD,
        commands.BRIDGE,
        commands.CONNECT,
        commands.COLLAPSE,
        commands.BORDER_SELECT,
        commands.CAP,
        commands.SYMMETRY_CYCLE,
        commands.RESYMMETRIZE,
        commands.SEAM_TO_PLANE,
        *commands.MASK_COMMANDS,
        *commands.HIDE_COMMANDS,
        *commands.POLYGROUP_COMMANDS,
        *commands.REMOVAL_COMMANDS,
        *commands.LOOP_COMMANDS,
        *commands.SELECTION_STEP_COMMANDS,
        commands.SELECT_DRAG,
        commands.SELECT_DRAG_ADD,
    }
)
#: ... and once it has begun: Undo/Redo (E23; only armed, the key disarms first) and `K` (its frame is fixed).
BEGUN_GESTURE_REFUSES = frozenset({commands.UNDO, commands.REDO, commands.TOGGLE_TRANSFORM_SPACE})
#: The gestures that ignore the constraint keys: Extrude is normal-only, Loop Slide runs along its edges, Smooth /
#: Relax and Inset / Bevel have no axis - neither the gesture nor the pending constraint changes.
UNCONSTRAINED_GESTURES = frozenset(
    {
        commands.EXTRUDE, commands.LOOP_SLIDE, commands.SURFACE_SLIDE, *SMOOTH_COMMANDS, *DEFORM_COMMANDS,
        *OFFSET_COMMANDS,
    }
)

#: Surface Slide: a summed pixel drag within this of 0 is the press point (float sums of the motion; Vertex Slide's
#: rule), so dragging back restores the press state bit for bit.
SURFACE_SLIDE_ZERO_PX = 1e-9


def shown_shift(services):
    """MODELING_ON_DEFORMED_SURFACES §15: `vid -> (dx, dy, dz)` from a vertex's rest position to where it is drawn
    (the morph mix), or None without a shown mix (0 %, no target: the rest shape, unchanged; posed: the posed surface
    is the cage too since §16, but every position edit is refused there, so no gesture reaches this). A base edit moves
    a drawn point by its rest delta (the mix adds a constant offset per point), so the shift holds for the gesture."""
    shown, mesh = services.query_mesh, services.scene.mesh
    if shown is mesh:
        return None

    def shift(vid):
        if not shown.is_valid_vertex(vid) or not mesh.is_valid_vertex(vid):
            return (0.0, 0.0, 0.0)
        a, b = shown.vertex_position(vid), mesh.vertex_position(vid)
        return (a[0] - b[0], a[1] - b[1], a[2] - b[2])

    return shift


def surface_slide_weights(plan: SurfacePlan) -> dict[VertexId, float]:
    """The weights a Surface Slide shows: the driven vertices' and, for each mirrored vertex, its driver's."""
    weights = dict(zip(plan.vertex_ids, plan.weights))
    weights.update({w: weights[d] for w, d in plan.mirrors.items()})
    return weights


def _plus(p, d):
    return (p[0] + d[0], p[1] + d[1], p[2] + d[2])


def element_vertices(mesh, element) -> set[VertexId]:
    """The vertices of one vertex / edge / face (the hover fallback of a gesture's target). A handle `mesh` no
    longer knows (a topology change since) gives an empty set instead of a `KeyError` - the viewport overlay's rule."""
    if isinstance(element, VertexId):
        return {element} if mesh.is_valid_vertex(element) else set()
    if isinstance(element, EdgeId):
        return set(mesh.edge_vertices(element)) if mesh.is_valid_edge(element) else set()
    if isinstance(element, FaceId):
        return set(mesh.face_vertices(element)) if mesh.is_valid_face(element) else set()
    return set()


def active_selection_contains(selection: Selection, element) -> bool:
    """Is `element` in the selection of the active mode (Playground `_sel_contains_hovered`)? The type is checked
    too - IDs are int subclasses."""
    kind, members = {
        SelectionMode.VERTEX: (VertexId, selection.vertices),
        SelectionMode.EDGE: (EdgeId, selection.edges),
        SelectionMode.FACE: (FaceId, selection.faces),
        SelectionMode.OBJECT: (ObjectId, selection.objects),
    }[selection.mode]
    return isinstance(element, kind) and element in members


def hovered_of_mode(mesh, selection: Selection):
    """The hovered element if it is a valid element of the active component mode, else None."""
    hovered = selection.hovered
    kind, valid = {
        SelectionMode.VERTEX: (VertexId, mesh.is_valid_vertex),
        SelectionMode.EDGE: (EdgeId, mesh.is_valid_edge),
        SelectionMode.FACE: (FaceId, mesh.is_valid_face),
    }.get(selection.mode, (None, None))
    if kind is None or not isinstance(hovered, kind) or not valid(hovered):
        return None
    return hovered


def constraint_label(space: str | None) -> str:
    """Status text of a constraint: "X", "YZ plane", "none"."""
    if space is None:
        return "none"
    return space.upper() if len(space) == 1 else f"{space.upper()} plane"


def constraint_suffix(space: str | None) -> str:
    return "" if space is None else f" (constraint {constraint_label(space)})"


def commit_hint(key: str) -> str:
    """The arm line's instruction; the hold-key gesture is named "Tweak" there (Manu A2)."""
    if key == TWEAK_KEY:
        return " - move the mouse, release the mouse button to commit"
    return f" - Tweak: move the mouse, release {key.upper()} to commit"


class GestureSession:
    """A held gesture (armed or begun) in the slot. The common part of every kind: `key` = the key that armed it
    (its release commits; compared by value, because the modifiers may change between press and release, e.g. Alt
    for orbit while W is held), `command`, `target` (the vertices fixed at the arm), `begun` (the first motion
    started it), `space` (the constraint it began with, None = free), `retouched` (a constraint key was pressed
    while it ran: that one is for the next gesture), the dial's press point and virtual cursor (`rotate_press`,
    `rotate_virtual`: the press point plus the summed deltas, so the window may warp the pointer across the
    viewport edge without a jump), `ctrl_snap_ok` (a Tweak that starts with Ctrl down snaps only after Ctrl was let
    go once), the Soft settings of a running Soft gesture (`soft`; `soft_reference` = the bounding radius its
    percent steps refer to, fixed for the gesture) and the display state it owns (`soft_op_running`: the influence
    shown is the op's own; `soft_shown`: the gesture put it there, so its end resumes the preview).

    A kind implements `step`, `release` (its part of the commit), `abort` (its part of Esc) and `cleanup`."""

    owner = "transform"
    exclusive = False
    #: Esc ends this kind with `abort()` and "cancelled" also before it began (Smooth / Relax).
    cancel_unbegun = False

    def __init__(self, controller: "GestureController", command: str, key: str, target, origin) -> None:
        self._controller = controller
        self.services: AppServices = controller.services
        self.command = command
        self.key = key
        self.target: frozenset[VertexId] = frozenset(target)
        self.begun = False
        self.space: str | None = None
        self.retouched = False
        self.rotate_press, self.ctrl_snap_ok = origin
        self.rotate_virtual = self.rotate_press
        self.soft: SoftSettings | None = None
        self.soft_reference = 0.0
        self.soft_op_running = False
        self.soft_shown = False

    @property
    def label(self) -> str:
        return TRANSFORM_COMMANDS[self.command][0]

    # -- the session protocol ------------------------------------------------------------------------

    def grabs(self, event) -> bool:
        return False

    def allows(self, command: str, ctx: RunContext) -> Optional[Refusal]:
        if command in GESTURE_REFUSES:
            return SILENT
        if self.begun and command in BEGUN_GESTURE_REFUSES:
            return SILENT
        if command in CONSTRAINT_SPACES and self.command in UNCONSTRAINED_GESTURES:
            return SILENT
        return None

    def handle(self, event) -> Outcome:
        if isinstance(event, Motion):
            return self.motion(event.dx, event.dy)
        if isinstance(event, KeyRelease):
            if event.input.value != self.key:
                return PASS
            self.commit()
            return True
        if isinstance(event, Modifiers):
            return self.ctrl_changed(event.ctrl)
        if isinstance(event, Command) and event.command == commands.CANCEL:
            return self.cancel()
        return PASS

    def commit(self) -> bool:
        """End the gesture: commit after motion, else just disarm. The release of its key or, for an LMB-drag
        gesture, of the LMB. A one-shot constraint is cleared by the commit of the Move / Rotate / Scale gesture
        that used it."""
        services = self.services
        consumed = self.begun and self.command in TWEAK_TRANSFORMS
        self.release()
        if consumed and self._controller.consume_constraint(self):
            services.status(f"{services.status_message} · free again (one-shot)")
        self.end()
        services.refresh_hover()
        return True

    def cancel(self) -> bool:
        """Esc: begun -> the exact prior state without History; only armed -> disarmed."""
        services = self.services
        label = self.label
        if self.begun or self.cancel_unbegun:
            self.abort()
            services.status(f"{label} cancelled")
        else:
            services.status(f"{label} disarmed")
        self.end()
        services.refresh_hover()
        return True

    # -- the common lifecycle ------------------------------------------------------------------------

    def motion(self, dx: float, dy: float, force: bool = False) -> bool:
        """A pointer motion while the gesture is held. The first one begins it (no threshold for Move / Rotate /
        Scale, AD-016); a zero step does not count as motion. Shift = precision (Rotate scales its own angle)."""
        if dx == 0 and dy == 0 and not force:
            return False
        if self.rotate_virtual is not None:
            self.rotate_virtual = (self.rotate_virtual[0] + dx, self.rotate_virtual[1] + dy)
        precise = (commands.MOVE, commands.SCALE, commands.SURFACE_SLIDE, *OFFSET_COMMANDS)
        if not force and self.services.modifiers[0] and self.command in precise:
            dx, dy = dx * PRECISION_GAIN, dy * PRECISION_GAIN
        return self.step(dx, dy)

    def ctrl_changed(self, held: bool) -> bool:
        """Ctrl = snap in a running Rotate; it shows at once. True = the gesture changed."""
        if not held:
            self.ctrl_snap_ok = True
        if not self.begun or self.command != commands.ROTATE or self.rotate_virtual is None:
            return False
        return self.motion(0.0, 0.0, force=True)

    def snap_held(self) -> bool:
        return self.services.modifiers[1] and self.ctrl_snap_ok

    def end(self) -> None:
        """The gesture leaves the slot: tool deactivated, journals released; the Soft preview resumes when the
        gesture had put its bands there."""
        resume_preview = self.soft_shown
        self.soft_op_running = False
        self.soft_shown = False
        self.soft = None
        self._controller.tool_manager.deactivate()
        self.services.interaction.end(self)
        self.cleanup()
        if resume_preview:
            self.services.soft_preview_refresh()

    def refused(self, text: str) -> bool:
        """A refusal while it begins (seam, symmetric Soft, ...): the gesture ends visibly, nothing changed."""
        self.end()
        self.services.status(text)
        self.services.refresh_hover()
        return False

    # -- what a kind implements ----------------------------------------------------------------------

    def step(self, dx: float, dy: float) -> bool:
        raise NotImplementedError

    def release(self) -> None:
        raise NotImplementedError

    def abort(self) -> None:
        raise NotImplementedError

    def cleanup(self) -> None:
        """A gesture that ended without release / abort stops its recording here (the mesh stays)."""

    # -- Soft live radius / flow (AD-020) ------------------------------------------------------------

    def live_tool(self):
        """The tool of a begun Soft Move / Rotate / Scale, else None."""
        return None

    def soft_live(self) -> bool:
        """The running gesture takes Soft radius / flow steps live."""
        return False

    def reweight(self, settings: SoftSettings) -> None:
        """Continue with `settings`' influence (only while `soft_live`)."""
        raise NotImplementedError

    def show_weights(self, weights) -> None:
        """The display shows the gesture's own weights (`weights` None = nothing): the gesture's display settings,
        also while hidden - the gesture owns the display, it just has nothing to show (S2d E7)."""
        display = self.soft or self.services.soft_settings
        if self.services.show_soft_weights(weights if display.bands_visible else None, display.view_mode):
            self.soft_op_running = True
            self.soft_shown = True


class TransformGesture(GestureSession):
    """Move / Rotate / Scale on components (W/E/R held, a gizmo handle drag, the `Tweak` drag): the `ToolManager`'s
    tool, `begin()` at the first motion."""

    def step(self, dx: float, dy: float) -> bool:
        services = self.services
        tool_manager = self._controller.tool_manager
        if not self.begun and not self._begin():
            return False
        width, height = services.viewport_size
        update = {"dx": float(dx), "dy": float(dy), "width": width, "height": height}
        if self.command == commands.ROTATE:
            update["precise"], update["snap"] = services.modifiers[0], self.snap_held()
            if self.rotate_mode() == "dial":
                update["x"], update["y"] = self.rotate_virtual
        tool_manager.update(**update)
        services.invalidate_picks()
        services.notify_vertices_moved(self.moved_vertex_ids())
        return True

    def _begin(self) -> bool:
        """`begin()` with the sticky settings read now (constraint, Soft, mask, Working Pivot, space, dial). WP-SYM-LAB-03
        H5: a start the tool refuses under symmetry (`SeamConstraintError`, INV-8: a seam vertex would leave the
        plane) or symmetric Soft refuses (AD-SYM-04 SS2: D-2, the open O-1 cases) ends the gesture visibly, without
        History and with the mesh unchanged (the tool aborts exactly by itself)."""
        controller = self._controller
        services = self.services
        self.space = controller.axis_constraint
        soft_settings = services.soft_settings
        soft = soft_settings if soft_settings.enabled else None
        begin_context = {
            "scene": services.scene,
            "camera": services.edit_camera,
            "vertex_ids": set(self.target),
            "space": self.space,
        }
        if soft is not None:
            begin_context["soft"] = soft  # absent when off: today's payload, unchanged
        mask = services.mask_values(self.target)
        if mask:
            begin_context["mask"] = mask  # absent without a mask: today's payload, unchanged
        shown = services.query_mesh
        if shown is not services.scene.mesh:
            begin_context["shown"] = shown  # §15: the drawn morph mix (absent at 0 % / without targets: unchanged)
        pivot = services.active_pivot if self.command in (commands.ROTATE, commands.SCALE) else None
        if pivot is not None:
            begin_context["pivot"] = pivot  # Working Pivot (U-1); Move and pivot off: today's payload
        if controller.orientation == transform_space.NORMAL and self.space is not None:
            refusal, normal_context = self._normal_space_context()
            if refusal is not None:
                return self.refused(f"{self.label}: refused — {refusal}")
            begin_context.update(normal_context)
        rotate_gizmo = self.rotate_mode()
        if rotate_gizmo is not None:
            width, height = services.viewport_size
            begin_context["gizmo"] = {"mode": rotate_gizmo, "press": self.rotate_press, "size": (int(width), int(height))}
        try:
            controller.tool_manager.begin_current_interaction(begin_context)
        except (SeamConstraintError, SoftSymmetryRefusal) as exc:
            hint = ""
            if pivot is not None and isinstance(exc, SeamConstraintError):
                hint = " (the Working Pivot is off the symmetry plane: place it on the plane or tap P to turn it off)"
            # Status text PROVISIONAL, like the other transform status lines.
            return self.refused(f"{self.label}: refused — {exc}{hint}")
        self.begun = True
        if soft is not None:
            self.soft = soft
            self.soft_reference = soft.world_radius * 100.0 / soft.radius_percent
            self.show_op_weights()
        return True

    def _normal_space_context(self) -> tuple[str | None, dict]:
        """(refusal, begin parameters) of a constrained gesture in Normal space: `space="normal"` with the
        constraint as `axis`, and the selection's current normals as `derived_geometry` (the tools' frame is the
        gizmo's frame, `transform_space`)."""
        services = self.services
        normals = transform_space.SelectionNormals(services.scene.mesh, services.selection)
        frame = transform_space.normal_frame(services.scene.mesh, services.selection, normals)
        refusal = transform_space.normal_refusal(frame, self.space, scale=self.command == commands.SCALE)
        return refusal, {"space": transform_space.NORMAL, "axis": self.space, "derived_geometry": normals}

    def rotate_mode(self) -> str | None:
        """How the running Rotate follows the pointer: `trackball` (gizmo centre), `dial` (every other cursor
        gesture: gizmo ring, R/E key, Tweak), None without a command or a cursor (dx fallback)."""
        if self.command != commands.ROTATE or self.rotate_press is None:
            return None
        gizmo = self.services.gizmo_press
        return "trackball" if gizmo is not None and gizmo.handle_id == "center" else "dial"

    def moved_vertex_ids(self) -> set[VertexId]:
        """The vertices the running tool moves (E29): `MoveTool.moves` (with the symmetry partners) or
        `TransformTool.vertex_ids` - deliberately not unified, MoveTool does not inherit from TransformTool."""
        tool = self._controller.tool_manager.active_tool
        moves = getattr(tool, "moves", None)
        return moves if moves is not None else tool.vertex_ids

    def release(self) -> None:
        services = self.services
        label, _, participle = TRANSFORM_COMMANDS[self.command]
        if not self.begun:
            services.status(f"{label}: tool set (no motion, nothing {participle})")
            return
        before = services.selection_snapshot()
        command = self._controller.tool_manager.commit()
        if command is not None:
            # Move/Rotate/Scale never change the selection itself, only vertex positions: before and after are the
            # same snapshot.
            services.record_selection_history(before)
        outcome = f"{label} committed" if command is not None else f"{label}: no change"
        services.status(outcome + constraint_suffix(self.space))

    def abort(self) -> None:
        services = self.services
        moved = self.moved_vertex_ids()
        self._controller.tool_manager.cancel()
        services.invalidate_picks()
        services.notify_vertices_moved(moved)

    def live_tool(self):
        if self.soft is None or not self.begun:
            return None
        tool = self._controller.tool_manager.active_tool
        return tool if getattr(tool, "is_soft_gesture", False) else None

    def soft_live(self) -> bool:
        return self.live_tool() is not None

    def reweight(self, settings: SoftSettings) -> None:
        """Cancel, begin again on the start geometry with the same seeds / pivot and the new influence, replay
        the intent (`reweight`); the display shows the new weights."""
        services = self.services
        self.soft = settings
        touched = self.live_tool().reweight(settings)
        services.invalidate_picks()
        services.notify_vertices_moved(touched)
        self.show_op_weights()

    def show_op_weights(self) -> None:
        """At `begin()` (and after a live step): the display becomes the op's own weights (E4), so the preview and
        the gesture cannot disagree; nothing is computed. Under symmetry the op's weights are the symmetric field,
        both sides (AD-SYM-04 D-5)."""
        tool = self._controller.tool_manager.active_tool
        display = self.soft or self.services.soft_settings
        self.show_weights(tool.operation.context.params["influence"] if display.bands_visible else None)


class ExtrudeGesture(GestureSession):
    """Extrude (WP-06 B9, hold T; `PROVISIONAL` baseline, key T = Artist Input Truth `topology.extrude` "for now",
    Manu 2026-10-09; the hold-key-hover activation and the hover fallback are engineering proposals). The W/E/R
    lifecycle with these differences: face mode only, the target is faces (`faces`), `begin()` mutates the topology
    (hence EXTRUDE_BEGIN_PX: `travel` = the net displacement since the arm), the viewport is told about a topology
    change, a zero extrusion is cancelled, and the selection-history `before` is the snapshot taken ahead of `begin()`
    (the tool remaps the selection to the caps during `begin()`)."""

    def __init__(self, controller: "GestureController", key: str, faces, origin) -> None:
        mesh = controller.services.scene.mesh
        target = (vid for f in faces for vid in element_vertices(mesh, f))
        super().__init__(controller, commands.EXTRUDE, key, target, origin)
        self.faces: frozenset[FaceId] = frozenset(faces)
        self.travel: tuple[float, float] = (0.0, 0.0)
        self.selection_before: tuple | None = None

    def step(self, dx: float, dy: float) -> bool:
        """Net displacement since the arm until EXTRUDE_BEGIN_PX, then `begin()`; the first update gets all of it,
        so the distance follows the pointer from where T went down."""
        services = self.services
        tool_manager = self._controller.tool_manager
        if not self.begun:
            px, py = self.travel[0] + dx, self.travel[1] + dy
            self.travel = (px, py)
            if math.hypot(px, py) < EXTRUDE_BEGIN_PX:
                return False
            if not self._begin():
                return False
            dx, dy = px, py
        width, height = services.viewport_size
        tool_manager.update(dx=float(dx), dy=float(dy), width=width, height=height)
        services.invalidate_picks()
        tool = tool_manager.active_tool
        moves = getattr(tool, "moves", None)
        services.notify_vertices_moved(moves if moves is not None else tool.vertex_ids)
        return True

    def _begin(self) -> bool:
        """Start the Extrude (topology changes here). False = refused, the gesture ended.

        AD-SYM-03 slice 7: whenever a symmetry definition is set the declared planner
        (`symmetry_declarations.EXTRUDE_COORDINATORS`, D-b - the declaration is the only switch) runs first, in MARK
        as in BLOCK (H2 amendment, "Runtime refusals are not G-3"): it refuses before any mutation (`SymmetryRefusal`:
        status text, mesh / history / selection untouched) or returns the plan - selection plus mirror partners as
        one intent - that the unchanged tool is handed. Without a definition the tool runs exactly as in B9."""
        services = self.services
        self.selection_before = services.selection_snapshot()
        faces = set(self.faces)
        mesh = services.scene.mesh
        context = {"scene": services.scene, "camera": services.edit_camera}
        shown = services.query_mesh
        if shown is not mesh:
            context["shown"] = shown  # §15: the drag plane at the drawn morph mix (absent otherwise: unchanged)
        planner = (
            symmetry_declarations.EXTRUDE_COORDINATORS.get(commands.EXTRUDE)
            if mesh.symmetry_definition is not None
            else None
        )
        if planner is not None:
            try:
                plan = planner(mesh, faces)
            except SymmetryRefusal as exc:
                return self.refused(str(exc))
            faces = set(plan.face_ids)
            context["symmetric_plan"] = plan
        context["face_ids"] = faces
        try:
            self._controller.tool_manager.begin_current_interaction(context)
        except TopologyToolError as exc:
            return self.refused(f"Extrude: refused — {exc}")
        self.begun = True
        self._controller.topology_changed()
        return True

    def release(self) -> None:
        """Commit, or - tap, jitter below EXTRUDE_BEGIN_PX, or a total distance below EXTRUDE_MIN_DISTANCE - leave
        everything exactly as it was."""
        services = self.services
        tool_manager = self._controller.tool_manager
        if not self.begun:
            services.status("Extrude: no change")
            return
        if abs(tool_manager.active_tool.total_distance) < EXTRUDE_MIN_DISTANCE:
            self.abort()
            services.status("Extrude: no change")
            return
        tool = tool_manager.active_tool
        tool_manager.commit()
        if tool.refusal is not None:
            # A symmetric commit the coordinator refused (delta): the tool has taken everything back, no history
            # entry. Same exact prior state as an abort, with the refusal as the visible status.
            services.restore_selection(self.selection_before)
            self._controller.topology_changed()
            services.status(tool.refusal)
            return
        services.record_selection_history(self.selection_before)
        self._controller.topology_changed()
        services.status("Extrude committed")

    def abort(self) -> None:
        """A begun Extrude: exact prior mesh (tool), exact prior selection, no history."""
        self._controller.tool_manager.cancel()
        self.services.restore_selection(self.selection_before)
        self._controller.topology_changed()


class _SlideGesture(GestureSession):
    """Hold G (2026-10-15, loop tools promoted): the plan is fixed at the arm, nothing moves before the first motion;
    from it the mesh records into a journal (`before`, with the selection snapshot `selection_before`): the release
    commits it as one entry, Esc rolls it back."""

    def __init__(self, controller: "GestureController", key: str, plan, origin,
                 command: str = commands.LOOP_SLIDE) -> None:
        super().__init__(controller, command, key, plan.vertex_ids, origin)
        self.plan = plan
        self.before: MeshChange | None = None
        self.selection_before: tuple | None = None
        #: every vertex written since the press (Esc tells the viewport about all of them, also after a re-plan)
        self.touched: set[VertexId] = set()

    def _record(self) -> None:
        if not self.begun:
            self.before = self.services.scene.mesh.begin_change()
            self.selection_before = self.services.selection_snapshot()
            self.begun = True

    def _write(self, positions: dict) -> None:
        mesh = self.services.scene.mesh
        for vid, position in positions.items():
            mesh.set_vertex_position(vid, position)
        self.touched.update(positions)
        self.services.invalidate_picks()
        self.services.notify_vertices_moved(set(positions))

    def release(self) -> None:
        services = self.services
        mesh = services.scene.mesh
        before = self.before
        label = self.label
        if not self.begun or before is None:
            services.status(f"{label}: no change")
            return
        self.before = None
        delta = mesh.end_change(before)
        if delta.empty:
            services.status(f"{label}: no change")
            return
        services.history.push(MeshDeltaCommand(mesh=mesh, delta=delta, description=label))
        services.record_selection_history(self.selection_before)
        services.soft_preview_refresh()
        services.status(f"{label} committed")

    def abort(self) -> None:
        before = self.before
        if before is None:
            return
        self.before = None
        self.services.scene.mesh.rollback_change(before)
        self.services.invalidate_picks()
        self.services.notify_vertices_moved(set(self.plan.vertex_ids) | self.touched)

    def cleanup(self) -> None:
        if self.before is not None:
            self.services.scene.mesh.release_change(self.before)
            self.before = None


class LoopSlideGesture(_SlideGesture):
    """Loop Slide (G in edge mode): the selected (else the hovered) edges slide along their side edges; `t` = the
    slide amount, `direction` = the screen direction of side A (px per unit t; None = fall back to horizontal)."""

    @property
    def label(self) -> str:
        return LOOP_SLIDE_LABEL

    def __init__(self, controller: "GestureController", key: str, plan: SlidePlan, origin) -> None:
        super().__init__(controller, key, plan, origin)
        self.t = 0.0
        self.direction = self._screen_direction()

    def _screen_direction(self) -> tuple[float, float] | None:
        """Mean screen vector from each driven vertex to its side-A target (px for t = 1)."""
        camera = self.services.edit_camera
        width, height = self.services.viewport_size
        shift = shown_shift(self.services)  # §15: the screen direction where the edges are drawn
        sx = sy = 0.0
        n = 0
        for vid, (orig, side_a, _) in self.plan.slides.items():
            if shift is not None:
                d = shift(vid)
                orig, side_a = _plus(orig, d), _plus(side_a, d)
            a = camera.project_to_screen(orig, width, height)
            b = camera.project_to_screen(side_a, width, height)
            if a is None or b is None:
                continue
            sx += b[0] - a[0]
            sy += b[1] - a[1]
            n += 1
        if n == 0 or math.hypot(sx / n, sy / n) < 1.0:
            return None
        return (sx / n, sy / n)

    def step(self, dx: float, dy: float) -> bool:
        plan = self.plan
        self._record()
        direction = self.direction
        if direction is None:
            # Edges seen end-on: the Playground's mapping (horizontal motion).
            self.t += dx / self.services.viewport_size[0] * 2.0
        else:
            self.t += (dx * direction[0] + dy * direction[1]) / (direction[0] ** 2 + direction[1] ** 2)
        self.t = max(-plan.max_t, min(plan.max_t, self.t))
        self._write(slide_positions(plan, self.t))
        return True


class VertexSlideGesture(_SlideGesture):
    """Vertex Slide (G in vertex mode, 2026-10-29): which edge each vertex takes is decided by the drag. `px` = the
    screen positions of each driven vertex and its candidate neighbours at the press, `drag` = the net drag since
    the press."""

    @property
    def label(self) -> str:
        return VERTEX_SLIDE_LABEL

    def __init__(self, controller: "GestureController", key: str, plan: VertexSlidePlan, px: dict, origin) -> None:
        super().__init__(controller, key, plan, origin)
        self.px = px
        self.drag: tuple[float, float] = (0.0, 0.0)

    def step(self, dx: float, dy: float) -> bool:
        """Every motion: each driven vertex takes the edge whose screen direction best matches the net drag since
        the press; the drag along the mean of those directions is the common amount (0 = start, 1 = on the
        neighbour). Recomputed from the press state, so dragging back restores it."""
        plan = self.plan
        self._record()
        drag = (self.drag[0] + dx, self.drag[1] + dy)
        self.drag = drag
        chosen: dict[VertexId, VertexId] = {}
        sx = sy = 0.0
        for vid in plan.origins:
            origin_px, candidates_px = self.px[vid]
            i = best_neighbour(origin_px, candidates_px, drag)
            if i is None:
                continue
            chosen[vid] = plan.candidates[vid][i][0]
            sx += candidates_px[i][0] - origin_px[0]
            sy += candidates_px[i][1] - origin_px[1]
        t = 0.0
        if chosen:
            sx, sy = sx / len(chosen), sy / len(chosen)
            length2 = sx * sx + sy * sy
            if length2 >= 1.0:
                t = max(0.0, min(plan.max_amount, (drag[0] * sx + drag[1] * sy) / length2))
                if t < 1e-9:
                    t = 0.0  # back at the press point (float sums of the motion): exactly the start
        self._write(vertex_slide_positions(plan, chosen, t))
        self.services.status(f"{VERTEX_SLIDE_LABEL}: {t * 100.0:.0f} %")
        return True


class SurfaceSlideGesture(_SlideGesture):
    """Surface Slide (hold J, audit 2026-11-14 §13.4): the vertices slide across the drawn surface of the press state
    (`mirai.surface_slide`). The plan and its `session` (the region capture) are made at the press; every motion maps
    the summed pixel drag since the press to one world vector at the pivot's drawn press position (`anchor`: rest
    position plus `shown_shift`, §15; mapping M1, E4) and writes `session.update(delta)` - driven vertices and the
    exact mirrors - through the journal. A summed drag of 0 (within `SURFACE_SLIDE_ZERO_PX`) is the press state bit
    for bit. The release commits what is shown (E7 default, no settle). `seeds` / `pivot` (the hovered seed, None =
    the plan's default) are kept for a Soft re-plan; `shown` = the positions last written."""

    def __init__(self, controller: "GestureController", key: str, plan: SurfacePlan, session: SlideSession, seeds,
                 pivot: VertexId | None, anchor, origin) -> None:
        super().__init__(controller, key, plan, origin, command=commands.SURFACE_SLIDE)
        self.session = session
        self.seeds: frozenset[VertexId] = frozenset(seeds)
        self.pivot = pivot
        self.anchor = anchor
        self.drag: tuple[float, float] = (0.0, 0.0)
        self.delta: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self.shown: dict | None = None

    def _mapped(self) -> tuple[float, float, float]:
        sx, sy = self.drag
        if abs(sx) <= SURFACE_SLIDE_ZERO_PX and abs(sy) <= SURFACE_SLIDE_ZERO_PX:
            return (0.0, 0.0, 0.0)
        width, height = self.services.viewport_size
        return tuple(self.services.edit_camera.screen_delta_to_world(self.anchor, sx, sy, width, height))

    def _show(self, step: SlideStep) -> None:
        self._write(step.positions)
        self.shown = step.positions
        self.services.status(self._status_line(step))

    def _status_line(self, step: SlideStep) -> str:
        """`PROVISIONAL`: the drag length in `h` and the rows stopped at a wall / a chain end / still lagging."""
        u, v = self.session.slide.tangent_of(self.delta)
        text = f"{SURFACE_SLIDE_LABEL}: {math.hypot(u, v) / self.plan.edge_scale:.1f} h"
        flags = step.flags
        walls = int(((flags & (FLAG_BOUNDARY | FLAG_BARRIER)) != 0).sum())
        ends = int(((flags & FLAG_CHAIN_END) != 0).sum())
        notes = [f"{walls} at a wall" if walls else "", f"{ends} at a chain end" if ends else "",
                 f"{step.lagging} lagging" if step.lagging else ""]
        return " · ".join([text, *filter(None, notes)])

    def step(self, dx: float, dy: float) -> bool:
        self._record()
        self.drag = (self.drag[0] + dx, self.drag[1] + dy)
        self.delta = self._mapped()
        self._show(self.session.update(self.delta))
        return True

    def soft_live(self) -> bool:
        """With Soft on at the press the wheel / flow keys step its radius live (as a Soft W/E/R)."""
        return self.soft is not None

    def reweight(self, settings: SoftSettings) -> None:
        """New radius / flow: back to the press positions, the plan and its capture again from there (same seeds and
        pivot), the current drag applied once; a refusal keeps the old plan and what it showed."""
        services = self.services
        self.soft = settings
        mesh = services.scene.mesh
        old = self.plan
        if self.begun:
            for vid, position in old.origins.items():
                mesh.set_vertex_position(vid, position)
        try:
            plan = self._controller.surface_slide_plan(self.seeds, self.pivot, settings)
            session = SlideSession(mesh, plan)
        except SurfaceSlideRefused:
            if self.begun and self.shown is not None:
                self._write(self.shown)
            return
        self.plan, self.session = plan, session
        self.target = frozenset(plan.vertex_ids)
        if self.begun:
            self._show(session.update(self.delta))
        else:
            services.invalidate_picks()
        services.notify_vertices_moved(set(old.origins) | set(plan.origins))
        self.show_weights(surface_slide_weights(plan))


@dataclasses.dataclass
class _Stroke:
    """One LMB stroke of a held Smooth / Relax: its journal from the press (None = no stroke; its drags and release are
    still the gesture's, nothing is written), the last dab's screen point, what moved."""

    before: MeshChange | None
    selection_before: tuple | None
    last: tuple[float, float] | None = None
    moved: set = dataclasses.field(default_factory=set)
    dabs: int = 0
    skipped: str | None = None
    #: Pinch stroke: the direction tracker, and the first hit still waiting for a direction `(face, point)`.
    direction: StrokeDirection | None = None
    pending: tuple | None = None


class SmoothGesture(GestureSession):
    """Smooth / Relax (WP Toolbox Gaps C2, hold S / Alt+S): the plan on the press selection (`seeds`), the strength
    in steps (`amount`); every motion recomputes the positions from the press state (no drift), right = more, left =
    fewer, down to the start. A tap (no motion) is one fixed step at the release. Journal from the first motion (as
    Loop Slide). With Soft on the plan carries the influence weights, and the wheel steps its radius live, as for a
    Soft W/E/R. Esc ends it with "cancelled" also before it began (instead of the tap step).

    The stroke (Brush research 2026-11-18 §6–§7, Manu 2026-11-23, `PROVISIONAL`): while the key is held, LMB (Relax:
    also Alt+LMB) and drag = dabs at the surface point under the cursor (`topology.smooth_stroke`), one History entry
    per stroke, Esc rolls the running stroke back. A press is the first dab (a click = one dab, the selection stays).
    Radius = the Soft radius (also with Soft off), spacing a quarter of it on screen, a ring at the cursor. An LMB press
    after the dial began drops the dial's writes (the press says "stroke"); after a stroke the motion is no dial and the
    release no tap. The key let go during a stroke: the stroke runs on to the LMB release, then the gesture ends.
    Inflate / Pinch (`DeformGesture`) use the same stroke (2026-11-29): Shift+I / Shift+P held, Ctrl (read at every dab)
    reverses the sign; the Pinch stroke runs towards the stroke's line (`smooth_stroke.StrokeDirection`), a click is one
    radial dab.
    With a morph mix shown (Manu 2026-11-25, lifts O-5) the dab is picked and drawn on the mix but smooths the base,
    like every other base edit under a mix (E2): the ring and the hit sit on the drawn surface, the writes on the rest."""

    cancel_unbegun = True

    def __init__(self, controller: "GestureController", command: str, key: str, plan: SmoothPlan, seeds, origin) -> None:
        super().__init__(controller, command, key, plan.movable, origin)
        self.plan = plan
        self.seeds: frozenset[VertexId] = frozenset(seeds)
        self.amount = 0.0
        self.before: MeshChange | None = None
        self.selection_before: tuple | None = None
        #: The running LMB stroke, `stroked` = an LMB stroke was pressed in this hold (the dial is over), `key_up` = the
        #: key went up during a stroke (the gesture ends at its LMB release), `ring` = the cursor ring is shown.
        self.stroke: _Stroke | None = None
        self.stroked = False
        self.key_up = False
        self.ring = False
        #: The press's symmetry pairing (None without a definition): valid for the whole gesture, the topology is fixed
        #: and every write keeps the pairs exact.
        self.pairing: SymmetryPairing | None = None

    def _write(self, amount: float) -> set[VertexId]:
        positions = self.plan.positions(amount)
        mesh = self.services.scene.mesh
        for vid, position in positions.items():
            mesh.set_vertex_position(vid, position)
        return set(positions)

    def step(self, dx: float, dy: float) -> bool:
        services = self.services
        plan = self.plan
        if plan is None or dx == 0 or self.stroked:
            return False
        if not self.begun:
            self.before = services.scene.mesh.begin_change()
            self.selection_before = services.selection_snapshot()
            self.begun = True
        self._advance(dx)
        moved = self._write(self.amount)
        services.invalidate_picks()
        services.notify_vertices_moved(moved)
        services.status(self._running_text())
        return True

    # -- what Inflate / Pinch (`DeformGesture`) change ---------------------------------------------------------

    #: The plan refusals a live re-plan swallows (the seeds did not change: the old field stays).
    replan_refusals: tuple = (SmoothRefused, SoftSymmetryRefusal)

    def _advance(self, dx: float) -> None:
        self.amount = max(0.0, self.amount + dx / SMOOTH_PX_PER_STEP)

    def _running_text(self) -> str:
        return f"{self.plan.label}: strength {self.amount:.2f} steps"

    def _committed_text(self) -> str:
        return f"{self.plan.label} committed ({self.amount:.2f} steps)"

    def _tap(self) -> None:
        services = self.services
        plan = self.plan
        changed = services.mesh_transaction(
            plan.label, lambda _mesh: self._write(SMOOTH_TAP_AMOUNT), moved_of=lambda moved: moved
        ).changed
        services.status(f"{plan.label}: one step" if changed else f"{plan.label}: no change")

    def _replan(self, mesh, weights, mask):
        return plan_smooth(
            mesh, self.seeds, relax=self.plan.relax, weights=weights, mask=mask, index=_index(self.pairing)
        )

    def release(self) -> None:
        """A drag commits its journal as one entry; a tap (no motion) is one fixed step (`TAP_AMOUNT`) through the
        one commit boundary."""
        services = self.services
        plan = self.plan
        if plan is None:
            return
        mesh = services.scene.mesh
        if self.stroked:
            return  # every stroke committed itself at its LMB release
        if not self.begun:
            self._tap()
            return
        before, self.before = self.before, None
        delta = mesh.end_change(before)
        if delta.empty:
            services.status(f"{plan.label}: no change")
            return
        services.history.push(MeshDeltaCommand(mesh=mesh, delta=delta, description=plan.label))
        services.record_selection_history(self.selection_before)
        services.soft_preview_refresh()
        services.status(self._committed_text())

    def abort(self) -> None:
        stroke, self.stroke = self.stroke, None
        if stroke is not None:
            if stroke.before is not None:  # Esc in a stroke: that stroke goes, the earlier ones of the hold stay
                self.services.scene.mesh.rollback_change(stroke.before)
                self.services.invalidate_picks()
                self.services.notify_vertices_moved(stroke.moved)
            return
        before, self.before = self.before, None
        if before is None or self.plan is None:
            return
        self.services.scene.mesh.rollback_change(before)
        self.services.invalidate_picks()
        self.services.notify_vertices_moved(set(self.plan.movable))

    def cleanup(self) -> None:
        mesh = self.services.scene.mesh
        if self.before is not None:
            mesh.release_change(self.before)
            self.before = None
        stroke, self.stroke = self.stroke, None
        if stroke is not None and stroke.before is not None:
            mesh.release_change(stroke.before)  # an interrupted stroke keeps what it wrote, as every gesture
        self._clear_ring()

    def soft_live(self) -> bool:
        """With Soft on (armed or dragging) the wheel steps its radius - not once a stroke was pressed (a stroke reads
        the sticky Soft radius at every dab, so the wheel steps that one)."""
        return (self.plan is not None and self.plan.weights is not None and self.soft is not None
                and not self.stroked)

    def reweight(self, settings: SoftSettings) -> None:
        """New radius / flow: back to the press geometry (only the movable vertices were written), the influence and
        plan again from there, the current strength replayed; the display shows the new weights."""
        services = self.services
        self.soft = settings
        mesh = services.scene.mesh
        old = self.plan
        if self.begun:
            for vid in old.movable:
                mesh.set_vertex_position(vid, old.start[vid])
        try:
            weights = self._controller.smooth_soft_weights(self.seeds, settings, self.pairing)
            plan = self._replan(mesh, weights, services.mask_values(self.seeds))
        except self.replan_refusals:
            plan = old  # the seeds did not change: keep the field it had
        self.plan = plan
        self.target = plan.movable
        if self.begun:
            self._write(self.amount)
        services.invalidate_picks()
        services.notify_vertices_moved(set(old.movable) | set(plan.movable))
        self.show_weights(self.plan.weights)

    # -- the stroke ------------------------------------------------------------------------------------------------

    def grabs(self, event) -> bool:
        if isinstance(event, Press):
            pressed = event.input
            return (self.stroke is None and pressed.kind == "mouse" and pressed.value == "LEFT"
                    and pressed.modifiers <= STROKE_PRESS_MODIFIERS[self.command])
        if isinstance(event, Drag):
            return event.command is None and self.stroke is not None
        if isinstance(event, Release):
            return event.raw and event.button == "LEFT" and self.stroke is not None
        return False

    def allows(self, command: str, ctx: RunContext) -> Optional[Refusal]:
        refusal = super().allows(command, ctx)
        if refusal is None and self.stroked and command in BEGUN_GESTURE_REFUSES:
            return SILENT  # Undo while held after a stroke would leave the stroke's symmetry pairing behind
        return refusal

    def handle(self, event) -> Outcome:
        if self.grabs(event):
            services = self.services
            if isinstance(event, Press):
                cursor = (event.x, event.y) if event.x is not None else services.cursor
                self._stroke_begin(cursor)
            elif isinstance(event, Drag):
                if services.cursor is not None:
                    self._stroke_step(*services.cursor)
            else:
                self._stroke_end()
            return True
        if self.stroke is not None and isinstance(event, KeyRelease) and event.input.value == self.key:
            self.key_up = True  # the stroke runs on to the LMB release (Manu 2026-11-23)
            return True
        if self.stroked and isinstance(event, Motion):
            self._show_ring(event.x, event.y)  # between strokes the motion is no dial
            return True
        return super().handle(event)

    def _stroke_label(self) -> str:
        label = {commands.RELAX: RELAX_LABEL, commands.INFLATE: INFLATE_LABEL, commands.PINCH: PINCH_LABEL}
        return f"{label.get(self.command, SMOOTH_LABEL)} stroke"

    def _stroke_begin(self, cursor) -> None:
        services = self.services
        mesh = services.scene.mesh
        self.stroked = True
        if self.begun:  # the dial had begun: the press says "stroke", the dial's writes go
            self.abort()
            self.begun = False
            self.amount = 0.0
        if self.soft_op_running:
            self.show_weights(None)
        self.stroke = stroke = _Stroke(mesh.begin_change(), services.selection_snapshot())
        if cursor is None:
            return
        stroke.last = cursor
        hit = self._stroke_hit(*cursor)
        if hit is not None:
            self._stroke_dab(hit)
        self._show_ring(*cursor)

    def _stroke_step(self, x: float, y: float) -> None:
        """Dabs every `SPACING` x the radius on screen along the way from the last dab (the Paint Room's Phase 2 rule)."""
        stroke = self.stroke
        if stroke.before is None:
            return
        if stroke.last is None:
            stroke.last = (x, y)
            return
        lx, ly = stroke.last
        distance = math.hypot(x - lx, y - ly)
        hit = self._stroke_hit(x, y)
        spacing = max(MIN_SPACING_PX, STROKE_SPACING * self._screen_radius(hit[1])) if hit else 4.0 * MIN_SPACING_PX
        count = int(distance // spacing)
        if count > 0:
            capped = count > MAX_DABS_PER_EVENT
            count = min(count, MAX_DABS_PER_EVENT)
            for i in range(1, count + 1):
                t = i / count if capped else i * spacing / distance
                sx, sy = lx + (x - lx) * t, ly + (y - ly) * t
                sample = self._stroke_hit(sx, sy)
                if sample is not None:
                    self._stroke_dab(sample)
                stroke.last = (sx, sy)
            if capped:
                stroke.last = (x, y)
        self._show_ring(x, y)

    def _stroke_end(self) -> None:
        services = self.services
        stroke, self.stroke = self.stroke, None
        label = self._stroke_label()
        if stroke is not None and stroke.before is not None:
            mesh = services.scene.mesh
            self._stroke_click(stroke)
            delta = mesh.end_change(stroke.before)
            if delta.empty:
                services.status(stroke.skipped or f"{label}: no change")
            else:
                services.history.push(MeshDeltaCommand(mesh=mesh, delta=delta, description=label))
                services.record_selection_history(stroke.selection_before)
                note = f" - skipped where {stroke.skipped}" if stroke.skipped else ""
                services.status(f"{label} committed ({stroke.dabs} dabs){note}")
        if self.key_up:
            self.end()
            services.refresh_hover()

    def _stroke_settings(self) -> SoftSettings:
        """The Soft settings a dab uses: the sticky ones (radius, curve, metric, flow), also with Soft off (O-3)."""
        soft = self.services.soft_settings
        if soft.world_radius <= 0.0:
            _, bounding = mesh_center_and_radius(self.services.scene.mesh)
            soft = soft.with_bounding_radius(bounding)
        return soft

    def _stroke_hit(self, x: float, y: float):
        """`(face, point)` under the screen point on the drawn surface, or None."""
        services = self.services
        face = services.pick_face(x, y)
        if face is None:
            return None
        width, height = services.viewport_size
        point = face_hit_position(services.edit_camera, services.query_mesh, face, x, y, width, height)
        return None if point is None else (face, point)

    def _stroke_dab(self, hit) -> None:
        """One dab at `hit` = `(face, point)`. Ctrl (live, also mid-stroke) turns Inflate / Pinch around."""
        services = self.services
        stroke = self.stroke
        mesh = services.scene.mesh
        face, point = hit
        seeds = mesh.face_vertices(face)
        soft = self._stroke_settings()
        mask = services.mask_values(seeds)
        sign = -1.0 if services.modifiers[1] else 1.0
        dabs = 1
        try:
            if self.command in SMOOTH_COMMANDS:
                moved = stroke_dab(mesh, seeds, soft, relax=self.command == commands.RELAX, pairing=self.pairing,
                                   mask=mask)
            elif self.command == commands.INFLATE:
                moved = inflate_dab(mesh, seeds, soft, sign=sign, pairing=self.pairing, mask=mask)
            else:
                moved, dabs = self._pinch_dabs(stroke, face, point, soft, sign)
        except (SmoothRefused, DeformRefused, SoftSymmetryRefusal) as exc:
            if stroke.skipped is None:
                stroke.skipped = str(exc)
                services.status(f"{self._stroke_label()}: dab skipped - {exc}")
            return
        stroke.dabs += dabs
        stroke.moved |= moved
        services.invalidate_picks()
        services.notify_vertices_moved(moved)

    def _pinch_dabs(self, stroke: _Stroke, face, point, soft, sign: float):
        """The Pinch stroke's dab(s) for the hit: the first hit waits for a direction (the path's first step), then
        both dab along it. -> (moved, dabs)."""
        services = self.services
        if stroke.direction is None:
            stroke.direction = StrokeDirection(TANGENT_SMOOTHING * soft.world_radius)
        tangent = stroke.direction.advance(point, face_normal(services.query_mesh, face))
        if tangent is None:
            if stroke.pending is None:
                stroke.pending = (face, point)
            return set(), 0
        hits = [(face, point)] if stroke.pending is None else [stroke.pending, (face, point)]
        stroke.pending = None
        mesh = services.scene.mesh
        moved: set = set()
        for f, p in hits:
            seeds = mesh.face_vertices(f)
            moved |= pinch_dab(mesh, seeds, soft, centre=self._base_point(f, p), tangent=tangent, sign=sign,
                               pairing=self.pairing, mask=services.mask_values(seeds))
        return moved, len(hits)

    def _base_point(self, face, point):
        """The hit (found on the drawn surface) in the written mesh's space: under a morph mix the face moved by the
        mean displacement of its points between the drawn and the written geometry (0 without a mix)."""
        services = self.services
        base, shown = services.scene.mesh, services.query_mesh
        if shown is base:
            return point
        vertices = base.face_vertices(face)
        shift = [sum(base.vertex_position(v)[i] - shown.vertex_position(v)[i] for v in vertices) / len(vertices)
                 for i in range(3)]
        return (point[0] + shift[0], point[1] + shift[1], point[2] + shift[2])

    def _stroke_click(self, stroke: _Stroke) -> None:
        """A Pinch stroke that never found a direction (a click, or less than one spacing of travel): one radial dab
        at its first hit - a pull towards the point."""
        pending, stroke.pending = stroke.pending, None
        if self.command != commands.PINCH or pending is None:
            return
        services = self.services
        mesh = services.scene.mesh
        face, point = pending
        seeds = mesh.face_vertices(face)
        sign = -1.0 if services.modifiers[1] else 1.0
        try:
            moved = pinch_dab(mesh, seeds, self._stroke_settings(), centre=point, sign=sign, pairing=self.pairing,
                              mask=services.mask_values(seeds))
        except (SmoothRefused, DeformRefused, SoftSymmetryRefusal) as exc:
            if stroke.skipped is None:
                stroke.skipped = str(exc)
            return
        stroke.dabs += 1
        stroke.moved |= moved
        services.invalidate_picks()
        services.notify_vertices_moved(moved)

    def _screen_radius(self, point) -> float:
        """The brush radius in pixels at `point` (object space): the spacing's unit."""
        services = self.services
        camera = services.edit_camera
        width, height = services.viewport_size
        _, right, _ = camera.basis()
        radius = self._stroke_settings().world_radius
        a = camera.project_to_screen(tuple(point), width, height)
        b = camera.project_to_screen(tuple(p + radius * r for p, r in zip(point, right)), width, height)
        if a is None or b is None:
            return 8.0
        return max(1.0, math.hypot(b[0] - a[0], b[1] - a[1]))

    def _show_ring(self, x: float, y: float) -> None:
        """The brush ring at the drawn surface under the cursor (and its mirror under symmetry), else none."""
        viewport = self.services.viewport
        if viewport is None:
            return
        hit = self._stroke_hit(x, y)
        if hit is None:
            self._clear_ring()
            return
        face, point = hit
        shown = self.services.query_mesh
        normal = face_normal(shown, face)
        radius = self._stroke_settings().world_radius
        segments = {TOOL_PREVIEW_LAYER: circle_segments(point, normal, radius)}
        definition = self.services.scene.mesh.symmetry_definition
        if definition is not None:
            origin = (0.0, 0.0, 0.0)
            mirrored = mirror_position(normal, origin, definition.plane_normal)
            segments[TOOL_MIRROR_DIM_LAYER] = circle_segments(
                mirror_position(point, definition.plane_point, definition.plane_normal), mirrored, radius
            )
        viewport.set_tool_overlay(segments=segments)
        self.ring = True

    def _clear_ring(self) -> None:
        if self.ring:
            self.ring = False
            viewport = self.services.viewport
            if viewport is not None:
                viewport.set_tool_overlay()


class DeformGesture(SmoothGesture):
    """Inflate / Pinch (`mirai.topology.inflate_pinch`, `PROVISIONAL`): the Smooth / Relax gesture with a signed
    amount - the plan on the press selection, every motion `plan.positions(amount)` from the press state (right = inflate /
    pinch, left = deflate / spread; Pinch clamped to the plan's range), the journal from the first motion, one History
    entry at the release, Esc exact. A tap changes nothing (the sign needs a drag). With Soft on the wheel steps the
    radius / flow live (re-plan from the press geometry, the amount replayed). `per_px` = amount per pointer pixel
    (Inflate: world units at the seeds' depth; Pinch: `1 / PINCH_PX_PER_UNIT`); `direction` = the Pinch direction the
    gesture runs with (None for Inflate)."""

    replan_refusals = (DeformRefused, SoftSymmetryRefusal)

    def __init__(self, controller: "GestureController", command: str, key: str, plan: DeformPlan, seeds, origin,
                 per_px: float, direction: str | None = None) -> None:
        super().__init__(controller, command, key, plan, seeds, origin)
        self.per_px = per_px
        self.direction = direction

    def _advance(self, dx: float) -> None:
        self.amount = self.plan.clamp(self.amount + dx * self.per_px)

    def _running_text(self) -> str:
        return f"{self.plan.label}: {self.amount:+.3f}"

    def _committed_text(self) -> str:
        return f"{self.plan.label} committed ({self.amount:+.3f})"

    def _tap(self) -> None:
        _, verb, _ = TRANSFORM_COMMANDS[self.command]
        self.services.status(f"{self.plan.label}: drag right / left to {verb} - no change")

    def _replan(self, mesh, weights, mask):
        index = _index(self.pairing)
        if self.command == commands.INFLATE:
            return plan_inflate(mesh, self.seeds, weights=weights, mask=mask, index=index)
        return plan_pinch(mesh, self.seeds, self.direction, weights=weights, mask=mask, index=index)


def _index(pairing: SymmetryPairing | None) -> SymmetryIndex | None:
    return None if pairing is None else pairing.index


def world_per_px(services, vertices) -> float:
    """World units per horizontal pointer pixel at the depth where the centroid of `vertices` is drawn (§15: the query
    mesh); the Inset / Bevel width and the Inflate amount."""
    mesh = services.query_mesh
    n = len(vertices)
    centre = tuple(sum(mesh.vertex_position(v)[i] for v in vertices) / n for i in range(3))
    width, height = services.viewport_size
    step = services.edit_camera.screen_delta_to_world(centre, 1.0, 0.0, width, height)
    return math.sqrt(sum(c * c for c in step)) or 0.01


class OffsetGesture(GestureSession):
    """Inset / Bevel (2026-10-29, Manu "Inset (Polygons), Chamfer/Bevel (Edges, Vertices)", Grundfunktion;
    `PROVISIONAL`): a width gesture in the T family. The press plans and refuses (nothing changes); the drag past
    EXTRUDE_BEGIN_PX builds the topology once (`build`), every further motion only moves the new vertices (right =
    wider, left = narrower, down to 0; Shift = fine); the release commits one History entry; Esc / a tap / width 0
    leave the mesh exactly as it was. Under a symmetry definition the declared planner
    (`symmetry_declarations.OFFSET_COORDINATORS`) expanded the selection by its partners and the coordinator
    (`symmetric`) keeps the result an exact mirror. `residue` sets the selection the commit leaves; `world_per_px`
    = the width per pixel at the anchor; `before` = the journal from the start of the drag, `selection_before` the
    snapshot taken before it."""

    def __init__(self, controller: "GestureController", command: str, key: str, origin, op_label: str, build,
                 symmetric: SymmetricOffset | None, residue, anchor_vertices) -> None:
        super().__init__(controller, command, key, anchor_vertices, origin)
        self.world_per_px = world_per_px(self.services, anchor_vertices)
        self.op_label = op_label
        self.build: Callable[[Mesh], OffsetBuild] = build
        self.symmetric = symmetric
        self.residue: Callable[[OffsetBuild], None] = residue
        self.travel: tuple[float, float] = (0.0, 0.0)
        self.width = 0.0
        self.result: OffsetBuild | None = None
        self.before: MeshChange | None = None
        self.selection_before: tuple | None = None

    def step(self, dx: float, dy: float) -> bool:
        services = self.services
        mesh = services.scene.mesh
        if not self.begun:
            px, py = self.travel[0] + dx, self.travel[1] + dy
            self.travel = (px, py)
            if math.hypot(px, py) < EXTRUDE_BEGIN_PX:
                return False
            self.selection_before = services.selection_snapshot()
            self.before = mesh.begin_change()
            try:
                self.result = self.build(mesh)
            except OffsetRefused as exc:
                mesh.rollback_change(self.before)
                self.before = None
                return self.refused(str(exc))
            except BaseException:
                mesh.rollback_change(self.before)
                self.before = None
                raise
            self.begun = True
            self._controller.topology_changed()
            dx = px
        result = self.result
        self.width = max(0.0, min(result.limit, self.width + dx * self.world_per_px))
        positions = result.positions(self.width)
        if self.symmetric is not None:
            positions = self.symmetric.place(result.keys, positions)
        for vid, position in positions.items():
            mesh.set_vertex_position(vid, position)
        services.invalidate_picks()
        services.notify_vertices_moved(set(positions))
        at_limit = " (limit)" if self.width >= result.limit else ""
        services.status(f"{self.op_label}: width {self.width:.4g}{at_limit}")
        return True

    def release(self) -> None:
        services = self.services
        mesh = services.scene.mesh
        if not self.begun or self.before is None:
            services.status(f"{self.op_label}: no change")
            return
        if self.width < EXTRUDE_MIN_DISTANCE:
            self.abort()
            services.status(f"{self.op_label}: no change")
            return
        try:
            if self.symmetric is not None:
                self.symmetric.finish(mesh, self.before)
            face_regions_api.inherit_into(mesh, self.before)
        except SymmetryRefusal as exc:
            self.abort()
            services.status(str(exc))
            return
        before, self.before = self.before, None
        services.history.push(MeshDeltaCommand(mesh=mesh, delta=mesh.end_change(before), description=self.op_label))
        self.residue(self.result)
        services.record_selection_history(self.selection_before)
        self._controller.topology_changed()
        services.status(f"{self.op_label} committed")

    def abort(self) -> None:
        """Exact prior mesh and selection, no History entry."""
        if self.before is None:
            return
        before, self.before = self.before, None
        self.services.scene.mesh.rollback_change(before)
        if self.selection_before is not None:
            self.services.restore_selection(self.selection_before)
        self._controller.topology_changed()

    def cleanup(self) -> None:
        if self.before is not None:
            # A width gesture that ended without release / abort: stop its recording, keep the mesh.
            self.services.scene.mesh.release_change(self.before)


class GestureController:
    """Arms the gestures, owns the constraint settings (`axis_constraint`: None = free; `constraint_mode`;
    `orientation`: World / Normal, WP Toolbox Gaps C1) and the Soft live steps of the running gesture."""

    def __init__(self, services: AppServices, tool_manager) -> None:
        self.services = services
        self.tool_manager = tool_manager
        # WP-06 B4.1 (Manu 2026-09-27, Playground WP-AP-INPUT-FIX-03 1:1): independent of the armed tool, survives
        # Cancel / a new arm and is read at every `begin()`. 2026-10-28 (Manu A1): one-shot by default - the commit
        # of the gesture that used it clears it; `sticky` keeps the B4.1 behaviour (session only).
        self.axis_constraint: str | None = None
        self.constraint_mode: str = CONSTRAINT_ONE_SHOT
        # WP Toolbox Gaps C1 (`PROVISIONAL`): what the constraints mean - world axes or the selection's normal frame
        # (`mirai.transform_space`). Sticky (never one-shot), read at `begin()` and by the gizmo; not saved.
        self.orientation: str = transform_space.WORLD
        # Inflate / Pinch (`PROVISIONAL`): the Pinch direction (radial / loop / ring), sticky, read at the press of
        # Pinch; not saved.
        self.pinch_direction: str = PINCH_DIRECTIONS[0]

    @property
    def session(self) -> GestureSession | None:
        session = self.services.interaction.session
        return session if isinstance(session, GestureSession) else None

    # -- arming --------------------------------------------------------------------------------------

    def origin(self, key: str) -> tuple:
        """(dial press point, `ctrl_snap_ok`) of a gesture armed now: the cursor; for an LMB-drag gesture the
        handle's press point, else the press point of the LMB gesture (a Tweak that starts with Ctrl down snaps
        only after Ctrl was let go once)."""
        services = self.services
        gizmo = services.gizmo_press
        if key == TWEAK_KEY:
            press = (None if gizmo is None else gizmo.press_xy) or services.press_point or services.cursor
        else:
            press = services.cursor
        press = None if press is None else (float(press[0]), float(press[1]))
        return press, not (services.modifiers[1] and key == TWEAK_KEY and gizmo is None)

    def arm_transform(self, command: str, key: str, origin) -> bool:
        """Move / Rotate / Scale (E21/E28): target = the resolved selection, else the vertices of the hovered
        element (vertex / edge / face, B5b), else refused. The tool is active, `begin()` waits for the motion."""
        services = self.services
        label, verb, _ = TRANSFORM_COMMANDS[command]
        selection = services.selection
        mesh = services.scene.mesh
        target = resolve_selection_vertices(mesh, selection, selection.mode)
        hovered = selection.hovered
        from_hover = not target and hovered is not None
        if from_hover:
            target = element_vertices(mesh, hovered)
        if not target:
            noun = selection.mode.name.lower()
            services.status(f"{label}: nothing to {verb} (select or hover a {noun})")
            return False
        if not unblocked(target, services.mask_values(target)):
            services.status(f"{label}: all selected points are masked (Ctrl+M unmasks)")
            return False
        services.flush_hover()  # (the ungated command path this activation took picked a stale hover first)
        self.tool_manager.activate(command)
        session = TransformGesture(self, command, key, target, origin)
        services.interaction.start(session)
        # No hover highlight on what is about to move (Playground WP-STAB-11 clear-on-arm).
        if from_hover or active_selection_contains(selection, hovered):
            services.set_hovered(None)
        if from_hover and services.soft_preview_refresh():
            session.soft_shown = True  # F11: a hover-armed gesture shows its bands once, here (no preview from hover)
        count = len(session.target)
        noun = "vertex" if count == 1 else "vertices"
        around = " around the Working Pivot" if command != commands.MOVE and services.active_pivot is not None else ""
        services.status(f"{label}: {count} {noun}{around}{constraint_suffix(self.axis_constraint)}{commit_hint(key)}")
        return True

    def arm_extrude(self, key: str, origin) -> bool:
        """Extrude: face mode with >= 1 selected face, else the hovered face, else refused with a status line. The
        tool is active, `begin()` waits for the pointer."""
        services = self.services
        selection = services.selection
        mesh = services.scene.mesh
        if selection.mode is not SelectionMode.FACE:
            services.status("Extrude: face mode needed")
            return False
        faces = {f for f in selection.faces if mesh.is_valid_face(f)}
        hovered = selection.hovered
        from_hover = not faces and isinstance(hovered, FaceId) and mesh.is_valid_face(hovered)
        if from_hover:
            faces = {hovered}
        if not faces:
            services.status("Extrude: select or hover a face")
            return False
        services.flush_hover()  # (as `arm_transform`)
        self.tool_manager.activate(commands.EXTRUDE)
        services.interaction.start(ExtrudeGesture(self, key, faces, origin))
        # Same clear-on-arm as the transforms: no hover highlight on what is extruded.
        if from_hover or active_selection_contains(selection, hovered):
            services.set_hovered(None)
        count = len(faces)
        services.status(f"Extrude: {count} {'face' if count == 1 else 'faces'} - move the mouse, release {key.upper()} to commit")
        return True

    def arm_slide(self, key: str, origin) -> bool:
        """Hold G: plan the slide of the selected (else the hovered) edges now; refusals are posted at the press,
        before anything moves. In vertex mode G is Vertex Slide."""
        services = self.services
        if services.selection.mode is SelectionMode.VERTEX:
            return self._arm_vertex_slide(key, origin)
        edges = services.loop_seed_edges(LOOP_SLIDE_LABEL)
        if edges is None:
            return False
        try:
            plan = plan_loop_slide(services.scene.mesh, edges)
        except LoopSlideRefused as exc:
            services.status(str(exc))
            return False
        services.interaction.start(LoopSlideGesture(self, key, plan, origin))
        services.set_hovered(None)
        services.status(f"{LOOP_SLIDE_LABEL}: {len(plan.vertex_ids)} vertices - move the mouse, release {key.upper()} to commit")
        return True

    def _arm_vertex_slide(self, key: str, origin) -> bool:
        """Hold G in vertex mode: plan the slide of the selected (else the hovered) vertices now; refusals are
        posted at the press."""
        services = self.services
        mesh = services.scene.mesh
        selection = services.selection
        vertices = {v for v in selection.vertices if mesh.is_valid_vertex(v)}
        hovered = selection.hovered
        if not vertices and isinstance(hovered, VertexId) and mesh.is_valid_vertex(hovered):
            vertices = {hovered}
        if not vertices:
            services.status(f"{VERTEX_SLIDE_LABEL}: select or hover a vertex")
            return False
        try:
            plan = plan_vertex_slide(
                mesh, vertices, blocked=frozenset(services.hidden_vertices()), mask=services.mask_values(vertices)
            )
        except VertexSlideRefused as exc:
            services.status(str(exc))
            return False
        camera = services.edit_camera
        w, h = services.viewport_size
        shift = shown_shift(services)  # §15: the vertex's drawn position (its own offset rides along the slide)
        zero = (0.0, 0.0, 0.0)
        px = {
            vid: (
                camera.project_to_screen(_plus(start, d), w, h),
                tuple(camera.project_to_screen(_plus(p, d), w, h) for _, p in plan.candidates[vid]),
            )
            for vid, start in plan.origins.items()
            for d in (shift(vid) if shift is not None else zero,)
        }
        services.interaction.start(VertexSlideGesture(self, key, plan, px, origin))
        services.set_hovered(None)
        count = len(plan.vertex_ids)
        noun = "vertex" if count == 1 else "vertices"
        services.status(
            f"{VERTEX_SLIDE_LABEL}: {count} {noun} - move the mouse towards an edge, release {key.upper()} to commit"
        )
        return True

    def surface_slide_plan(self, seeds, pivot: VertexId | None, soft: SoftSettings | None) -> SurfacePlan:
        """The Surface Slide plan of `seeds` on the edit mesh as it stands (the press state): the effective mask and
        the hidden faces of now, `soft` None = no falloff. Raises `SurfaceSlideRefused`."""
        services = self.services
        return plan_surface_slide(services.scene.mesh, seeds, pivot=pivot, influence=soft,
                                  mask=services.mask_values(seeds), hidden_faces=services.hidden_faces())

    def arm_surface_slide(self, key: str, origin) -> bool:
        """Hold J (audit 2026-11-14 §13.4): the resolved selection (edge / face selections too), else the hovered
        element's vertices; the pivot is the hovered vertex when it is a free seed, else the plan's default. The plan
        and the capture are made now, from the press state; refusals are posted at the press, before anything moves.
        On the base with a morph target dialled in the plan reads the rest shape (E2) and only the mapping point is
        the drawn one."""
        services = self.services
        services.flush_hover()  # (as `arm_transform`)
        mesh = services.scene.mesh
        selection = services.selection
        seeds = resolve_selection_vertices(mesh, selection, selection.mode)
        hovered = hovered_of_mode(mesh, selection)
        if not seeds and hovered is not None:
            seeds = element_vertices(mesh, hovered)
        pivot = None
        if isinstance(hovered, VertexId) and hovered in seeds and unblocked({hovered}, services.mask_values(seeds)):
            pivot = hovered
        soft = services.soft_settings if services.soft_settings.enabled else None
        try:
            plan = self.surface_slide_plan(seeds, pivot, soft)
            session = SlideSession(mesh, plan)
        except SurfaceSlideRefused as exc:
            services.status(str(exc))
            return False
        anchor = plan.origins[plan.pivot]
        shift = shown_shift(services)  # §15: the drag is mapped where the pivot is drawn
        if shift is not None:
            anchor = _plus(anchor, shift(plan.pivot))
        gesture = SurfaceSlideGesture(self, key, plan, session, seeds, pivot, anchor, origin)
        services.interaction.start(gesture)
        services.set_hovered(None)
        if soft is not None:
            gesture.soft = soft
            gesture.soft_reference = soft.world_radius * 100.0 / soft.radius_percent
            gesture.show_weights(surface_slide_weights(plan))
        count = len(plan.origins)
        noun = "vertex" if count == 1 else "vertices"
        notes = (" (Soft: wheel = radius)" if soft is not None else "") + (" (symmetric)" if plan.plane else "")
        services.status(f"{SURFACE_SLIDE_LABEL}: {count} {noun}{notes} - move the mouse, release {key.upper()} to commit")
        return True

    def arm_smooth(self, command: str, key: str, origin) -> bool:
        """Hold S / Alt+S: plan on the resolved selection (else the hovered element) now; refusals are posted at the
        press. Nothing moves before the first motion or the release (tap)."""
        services = self.services
        relax = command == commands.RELAX
        mesh = services.scene.mesh
        selection = services.selection
        target = resolve_selection_vertices(mesh, selection, selection.mode)
        if not target and selection.hovered is not None:
            target = element_vertices(mesh, selection.hovered)
        soft_settings = services.soft_settings
        soft = soft_settings if soft_settings.enabled else None
        pairing = symmetry_pairing(mesh)
        try:
            weights = None if soft is None or not target else self.smooth_soft_weights(target, soft, pairing)
            plan = plan_smooth(
                mesh, target, relax=relax, weights=weights, mask=services.mask_values(target), index=_index(pairing)
            )
        except (SmoothRefused, SoftSymmetryRefusal) as exc:
            label = RELAX_LABEL if relax else SMOOTH_LABEL
            text = str(exc)
            services.status(text if text.startswith(label) else f"{label}: refused — {text}")
            return False
        gesture = SmoothGesture(self, command, key, plan, target, origin)
        gesture.pairing = pairing
        services.interaction.start(gesture)
        services.set_hovered(None)
        if soft is not None:
            # The same gesture state as a Soft W/E/R: live radius / flow steps go through it.
            gesture.soft = soft
            gesture.soft_reference = soft.world_radius * 100.0 / soft.radius_percent
            gesture.show_weights(plan.weights)
        soft_note = " (Soft: wheel = radius)" if soft is not None else ""
        services.status(
            f"{plan.label}: {len(plan.movable)} points{soft_note} - tap for one step, or drag right/left for"
            f" more/less, release {key.upper()} to commit; LMB on the surface = stroke"
        )
        return True

    def arm_deform(self, command: str, key: str, origin) -> bool:
        """Hold Shift+I / Shift+P (Inflate / Pinch, `PROVISIONAL`): as `arm_smooth` - the plan on the resolved selection
        (else the hovered element) with the Soft field and the mask of the press; refusals are posted now. Pinch runs
        with the sticky `pinch_direction`. Nothing moves before the first motion."""
        services = self.services
        mesh = services.scene.mesh
        selection = services.selection
        target = resolve_selection_vertices(mesh, selection, selection.mode)
        if not target and selection.hovered is not None:
            target = element_vertices(mesh, selection.hovered)
        soft_settings = services.soft_settings
        soft = soft_settings if soft_settings.enabled else None
        inflate = command == commands.INFLATE
        direction = None if inflate else self.pinch_direction
        label = INFLATE_LABEL if inflate else pinch_label(direction)
        pairing = symmetry_pairing(mesh)
        try:
            weights = None if soft is None or not target else self.smooth_soft_weights(target, soft, pairing)
            mask = services.mask_values(target)
            if inflate:
                plan = plan_inflate(mesh, target, weights=weights, mask=mask, index=_index(pairing))
            else:
                plan = plan_pinch(mesh, target, direction, weights=weights, mask=mask, index=_index(pairing))
        except (DeformRefused, SoftSymmetryRefusal) as exc:
            text = str(exc)
            services.status(text if text.startswith(label) else f"{label}: refused — {text}")
            return False
        per_px = world_per_px(services, target) if inflate else 1.0 / PINCH_PX_PER_UNIT
        gesture = DeformGesture(self, command, key, plan, target, origin, per_px, direction)
        gesture.pairing = pairing
        services.interaction.start(gesture)
        services.set_hovered(None)
        if soft is not None:
            gesture.soft = soft
            gesture.soft_reference = soft.world_radius * 100.0 / soft.radius_percent
            gesture.show_weights(plan.weights)
        soft_note = " (Soft: wheel = radius)" if soft is not None else ""
        verbs = "inflate / deflate" if inflate else "pinch / spread"
        services.status(
            f"{plan.label}: {len(plan.movable)} points{soft_note} - drag right / left to {verbs},"
            f" release {key.upper()} to commit"
        )
        return True

    def cycle_pinch_direction(self) -> bool:
        """Radial -> Loop -> Ring (sticky, `PROVISIONAL`); a Pinch already held keeps the direction it began with."""
        index = PINCH_DIRECTIONS.index(self.pinch_direction)
        self.pinch_direction = PINCH_DIRECTIONS[(index + 1) % len(PINCH_DIRECTIONS)]
        session = self.session
        held = session is not None and session.command == commands.PINCH
        self.services.status(f"Pinch direction: {self.pinch_direction}" + (" (next Pinch)" if held else ""))
        return True

    def arm_inset(self, key: str, origin) -> bool:
        """Hold I in face mode: the selected faces, else the hovered face."""
        services = self.services
        selection = services.selection
        mesh = services.scene.mesh
        faces = {f for f in selection.faces if mesh.is_valid_face(f)}
        hovered = selection.hovered
        if not faces and isinstance(hovered, FaceId) and mesh.is_valid_face(hovered):
            faces = {hovered}
        if not faces:
            services.status(f"{INSET_LABEL}: select or hover a face")
            return False
        symmetric = None
        planner = (
            symmetry_declarations.OFFSET_COORDINATORS.get(commands.INSET)
            if mesh.symmetry_definition is not None
            else None
        )
        try:
            if planner is not None:
                faces, symmetric = planner(mesh, faces)
            plan = plan_inset(mesh, faces)
        except SymmetryRefusal as exc:
            services.status(str(exc))
            return False
        except InsetRefused as exc:
            services.status(str(exc))
            return False

        def residue(result: OffsetBuild) -> None:
            kept = {f for f in result.faces if mesh.is_valid_face(f)}
            if symmetric is not None:
                kept = symmetric.residue(mesh, kept, mesh.face_vertices)
            selection.clear()
            selection.mode = SelectionMode.FACE
            selection.add(kept)

        anchor = {v for f in plan.faces for v in mesh.face_vertices(f)}
        self._arm_offset(
            commands.INSET, key, origin, INSET_LABEL, lambda m: build_inset(m, plan), symmetric, residue, anchor
        )
        count = len(plan.faces)
        services.status(
            f"{INSET_LABEL}: {count} {'face' if count == 1 else 'faces'} - drag right / left for the width,"
            f" release {key.upper()} to commit"
        )
        return True

    def arm_bevel(self, key: str, origin) -> bool:
        """Hold Ctrl+B: the selected vertices / edges / faces of the active mode, else the hovered one. Face mode
        bevels the faces' inner edges. Residue (`PROVISIONAL`, Blender): the new vertices in vertex mode, the new
        faces' edges in edge mode, the new faces in face mode."""
        services = self.services
        selection = services.selection
        mesh = services.scene.mesh
        mode = selection.mode
        current = {
            SelectionMode.VERTEX: selection.vertices,
            SelectionMode.EDGE: selection.edges,
            SelectionMode.FACE: selection.faces,
        }.get(mode)
        if current is None:
            services.status(f"{BEVEL_LABEL}: vertex, edge or face mode needed (1/2/3)")
            return False
        valid = {
            SelectionMode.VERTEX: mesh.is_valid_vertex,
            SelectionMode.EDGE: mesh.is_valid_edge,
            SelectionMode.FACE: mesh.is_valid_face,
        }[mode]
        ids = {i for i in current if valid(i)}
        hovered = hovered_of_mode(mesh, selection)
        if not ids and hovered is not None:
            ids = {hovered}
        if not ids:
            services.status(f"{BEVEL_LABEL}: select or hover a {mode.name.lower()}")
            return False
        kind = SelectionMode.VERTEX if mode is SelectionMode.VERTEX else SelectionMode.EDGE
        if mode is SelectionMode.FACE:
            ids = {e for f in ids for e in mesh.face_edges(f) if len(mesh.edge_faces(e)) == 2}
        symmetric = None
        planner = (
            symmetry_declarations.OFFSET_COORDINATORS.get(commands.BEVEL)
            if mesh.symmetry_definition is not None
            else None
        )
        try:
            if planner is not None and ids:
                ids, symmetric = planner(mesh, kind, ids)
            plan = plan_bevel(mesh, kind, ids)
        except SymmetryRefusal as exc:
            services.status(str(exc))
            return False
        except BevelRefused as exc:
            services.status(str(exc))
            return False

        def residue(result: OffsetBuild) -> None:
            if mode is SelectionMode.VERTEX:
                kept, vertices_of = {v for v in result.vertices if mesh.is_valid_vertex(v)}, lambda v: (v,)
            elif mode is SelectionMode.EDGE:
                kept = {e for f in result.faces if mesh.is_valid_face(f) for e in mesh.face_edges(f)}
                vertices_of = mesh.edge_vertices
            else:
                kept, vertices_of = {f for f in result.faces if mesh.is_valid_face(f)}, mesh.face_vertices
            if symmetric is not None:
                kept = symmetric.residue(mesh, kept, vertices_of)
            selection.clear()
            selection.mode = mode
            selection.add(kept)

        anchor = set(plan.fans)
        self._arm_offset(
            commands.BEVEL, key, origin, BEVEL_LABEL, lambda m: build_bevel(m, plan), symmetric, residue, anchor
        )
        count = len(plan.vertices) if plan.vertex_mode else len(plan.edges)
        noun = ("vertex" if count == 1 else "vertices") if plan.vertex_mode else ("edge" if count == 1 else "edges")
        services.status(
            f"{BEVEL_LABEL}: {count} {noun} - drag right / left for the width, release {key.upper()} to commit"
        )
        return True

    def _arm_offset(self, command, key, origin, label, build, symmetric, residue, anchor_vertices) -> None:
        services = self.services
        services.interaction.start(
            OffsetGesture(self, command, key, origin, label, build, symmetric, residue, anchor_vertices)
        )
        services.set_hovered(None)

    def smooth_soft_weights(
        self, seeds, soft: SoftSettings, pairing: SymmetryPairing | None = None
    ) -> dict[VertexId, float]:
        """The influence of `seeds` by the same function and arguments as a Soft W/E/R (plain field, or under a
        definition the symmetric field; raises `SoftSymmetryRefusal` like W/E/R at `begin()`). `pairing`: the press's
        (or stroke's) `symmetry_pairing`, else the pairing is derived here."""
        return soft_weights(self.services.scene.mesh, seeds, soft, None if pairing is None else pairing.correspondence)

    def topology_changed(self) -> None:
        """After a topology gesture's begin / commit / cancel: caches, viewport and a dead-ID sweep (B6 lesson: a
        stale hovered / selected ID after a topology change crashed the draw loop)."""
        services = self.services
        services.invalidate_picks()
        services.prune_selection()
        if services.viewport is not None:
            services.viewport.on_topology_changed()
            services.viewport.on_selection_changed()
        services.soft_preview_refresh()

    def ctrl_changed(self, held: bool) -> bool:
        """The window's Ctrl report: snap in a running Rotate (`GestureSession.ctrl_changed`). True = it changed."""
        session = self.session
        return session is not None and session.ctrl_changed(held)

    # -- constraints and space -----------------------------------------------------------------------

    def constrain(self, space: str) -> bool:
        """A constraint key (B4.1, as the Playground): the same key again -> free, another replaces it. Works without
        an armed gesture too; while a gesture runs only the setting changes - its `space` is fixed from `begin()`,
        the new value is for the next gesture (one-shot: that one's commit clears it, not this one's)."""
        self.axis_constraint = None if self.axis_constraint == space else space
        session = self.session
        if session is not None and session.begun:
            session.retouched = True
        self.services.status(self.constraint_status())
        return True

    def constraint_status(self) -> str:
        if self.axis_constraint is None:
            return "Constraint: none"
        return f"Constraint: {constraint_label(self.axis_constraint)} ({self.constraint_mode})"

    def consume_constraint(self, session: GestureSession) -> bool:
        """One-shot (Manu A1, E1): the committed gesture used the constraint, so it goes - unless a constraint key
        was pressed during the gesture (that one is for the next gesture) or the gesture ignored it. True = cleared."""
        if (
            self.constraint_mode != CONSTRAINT_ONE_SHOT
            or session.retouched
            or self.axis_constraint is None
            or session.space is None  # not used: object Scale is always uniform
        ):
            return False
        self.axis_constraint = None
        return True

    def toggle_constraint_mode(self) -> bool:
        """One-shot <-> sticky constraints (2026-10-28 practical-test switch, not saved)."""
        index = CONSTRAINT_MODES.index(self.constraint_mode)
        self.constraint_mode = CONSTRAINT_MODES[(index + 1) % len(CONSTRAINT_MODES)]
        self.services.status(f"Constraints: {self.constraint_mode} (session setting)")
        return True

    def toggle_orientation(self) -> bool:
        """`K` (WP Toolbox Gaps C1, the Playground's key, `PROVISIONAL`): World <-> Normal. Clears the constraint like
        the Playground: the same letter is another direction in the other frame. Not during a begun gesture (its
        frame is fixed at `begin()`); an armed one takes the new value."""
        session = self.session
        if session is not None and session.begun:
            return False
        self.orientation = transform_space.NORMAL if self.orientation == transform_space.WORLD else transform_space.WORLD
        self.axis_constraint = None
        self.services.status(f"Transform space: {self.orientation.capitalize()} (constraint none)")
        return True

    # -- Soft live radius / flow (AD-020 "Live radius", "Loop / Ring flow", `PROVISIONAL`) -----------

    def live_tool(self):
        """The tool of a begun Soft Move / Rotate / Scale (key hold, Tweak or gizmo drag), else None."""
        session = self.session
        return None if session is None else session.live_tool()

    def soft_live(self) -> bool:
        """A running Soft gesture takes radius / flow steps live: a begun Soft W/E/R, or a held Smooth / Relax with
        Soft on (C2)."""
        session = self.session
        return session is not None and session.soft_live()

    def radius_live(self, delta: int) -> bool:
        """One radius step for the running Soft gesture: it is re-evaluated from its start geometry with the new
        influence, the display shows the new weights, and the sticky setting takes the same step. Clamped, no wrap;
        False at the end of the list (nothing recomputed). Metric, curve and display stay those of the gesture."""
        session = self.session
        settings = session.soft
        step = max(0, min(settings.radius_step + delta, len(RADIUS_STEPS_PERCENT) - 1))
        if step == settings.radius_step:
            return False
        settings = settings.with_radius_step(step, session.soft_reference)
        services = self.services
        services.set_soft_settings(
            dataclasses.replace(services.soft_settings, radius_step=step, world_radius=settings.world_radius)
        )
        session.reweight(settings)
        return True

    def flow_live(self, delta: int) -> bool:
        """One Loop / Ring balance step for the running Soft gesture: the same re-evaluation as a live radius step;
        the sticky setting takes the same step. Clamped, no wrap; False at the end of the list."""
        session = self.session
        settings = session.soft.with_flow_step(delta)
        if settings == session.soft:
            return False
        services = self.services
        services.set_soft_settings(dataclasses.replace(services.soft_settings, flow_step=settings.flow_step))
        session.reweight(settings)
        return True
