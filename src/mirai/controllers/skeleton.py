"""SkeletonController (AD-028 §6-§8, AD-027 §3.5): the scene rig's bones and their pose, the pose mode, the weight
gestures and the three stage-7 policies. Names, keys and texts `PROVISIONAL`.

- **Rig commands** (History entries, a `RigCommand` with the rig before / after): `BONE_ADD` (head = the Working
  Pivot, tail = the centre of the component selection, both to world; parent = the current bone; creates the rig if
  absent), `BONE_RENAME` (a name list), `BONE_DELETE` (a `CompositeCommand`: one `MeshDeltaCommand` per bound mesh -
  the bone's share to its parent, `skin_weights.delete_bone_weights` - and the rig without the bone).
- **Bone tool 01** (2026-11-17, AD-028 addendum): the chain-click tool (`bone_chain.BoneChainSession`, begun by
  `begin_chain`: no key), `edit_bone` (a bone's name, parent, head, tail, roll at rest, one Undo step; refused while
  posed), `delete_bone` by id, and the two weight operations as values (`fill_weights_value`,
  `set_weight_value`: the gestures' own stroke, committed at once, for the panel).
- **Pose** (view state, §6; no History, not saved, a load starts at rest): `BoneId -> BonePose`, the current bone,
  the last pose (for the rest <-> pose toggle) and the pose mode. Written to the skin stage through
  `services.skin.provider.set_pose`. A deleted bone's pose channel goes with it and does not come back on Undo.
- **Lid controls** (AD-043 slice 2, `mirai.lid_controls`): the slider values `lid_values` / `last_lid_values` (view
  state beside `pose` / `last_pose`; saved in `"view"."lids"`, no Undo per drag); "posed" includes a non-zero lid
  fraction (§5.1) and `6` takes both to rest and back (§5.2). The setup commands - assign, clear, capture („Geschlossen
  übernehmen“, with a companion that restores the captured user channels and the eye's sliders: bake semantics, §4.5)
  and „Rechts aus Links“ - are one `RigCommand` step each, at rest or in a pose, refused during an interaction.
- **Jaw controls** (AD-044 slice 2, `mirai.jaw_controls`): the „Öffnen“ values `jaw_values` / `last_jaw_values` beside
  the lid values (saved in `"view"."jaw"`); "posed" includes a jaw channel and `6` takes them with the pose and the lids
  (§5). Assign, clear, curve and capture („Offen übernehmen“, symmetrized on the plane, with the bake-semantics companion
  `JawCaptureCommand`) are one `RigCommand` step each; `edit_bone` of a jaw bone carries its control in world space in
  the same step (§4.3); a pose gesture on an open jaw moves and turns it through the jaw channel (§17 point 4).
- **Gesture kinds** (`gestures.GestureSession` subclasses - the second user of the one controller dependency,
  AD-027 §7.1 M7): `BoneGesture` (W/E/R in pose mode, also the gizmo at the bone head), `FalloffGesture`
  (fill from the selection, mouse = falloff width) and `WeightGesture` (the current bone's weight on the
  selection, mouse = value). The two weight gestures run inside one open recording: release = one entry, Esc =
  `rollback_change`; every step is computed from the values at the press (`skin_weights.WeightStroke`).
- **Policies** (`can_run` stage 7, pure, in order): (1) pose mode - only pose, rig and view-state commands;
  (2) posed and bound - position and topology edits of the bound edit mesh refused (the gate's classification,
  `layer_declarations.edits_positions_or_topology`); (3) bound placement - object W/E/R, Clear transform and a mirror
  partner's follow refused for a bound object. "Bound" = a weights layer with a stored value and a rig; cached per
  mesh behind a `Mesh.watch()` (re-read only when that mesh's layers changed - never a layer scan per frame).
"""

from __future__ import annotations

import dataclasses
import math
import re
from collections.abc import Callable
from contextlib import contextmanager
from typing import Optional

from core import Bone, BoneId, ObjectState, PointLayerInfo, SelectionMode
from core.mesh import LayerKind, MeshChange
from core.operations import MeshDeltaCommand, record_mesh_change
from core.operations.transform import SEAM_TOLERANCE
from core.rig import Rig, rest_frame

from .. import bone_links, bone_mirror, eye_gaze, head_controls, jaw_controls, lid_controls, object_space, transform_space
from ..interaction import commands
from ..interaction.dial import DialAngle
from ..interaction.session import Refusal, RunContext
from ..interaction.tools import resolve_selection_vertices
from ..interaction.tools.rotate import RotateTool
from ..interaction.tools.scale import ScaleTool
from ..interaction.tools.selection_helpers import selection_pivot
from ..interaction.tools.transform import _resolve_space
from ..layer_declarations import edits_positions_or_topology
from ..mask import FULL as MASK_FULL
from ..mesh_geometry import mesh_center_and_radius
from ..morph_targets import WEIGHT_COMMANDS as MORPH_WEIGHT_COMMANDS
from ..scene_objects import CompositeCommand, group_leaves
from ..skin_weights import WeightStroke, bone_share, delete_bone_weights, parent_function, soft_target
from ..skinning import REST, BonePose, is_posed, placement_of, skin_layer, skin_transforms
from ..soft_selection import RADIUS_STEPS_PERCENT, SoftSymmetryRefusal, compute_influence
from ..subdivision import SUBD_COMMANDS
from ..subdivision.preview import key_label
from ..symmetry import vertex_correspondence
from ..viewport import gizmo as _gizmo
from .bone_chain import AXIS_MODES, BoneChainSession
from .gestures import (
    TRANSFORM_COMMANDS,
    GestureController,
    GestureSession,
    commit_hint,
    constraint_suffix,
)
from .services import AppServices

#: The skin layer's name (AD-028 §3.3; one per bound mesh).
SKIN_LAYER_NAME = "Skin"
#: `BONE_RENAME` cycles these (the app has no text field yet), as the morph rename.
BONE_NAMES = ("Jaw", "Head", "Neck", "Spine", "Chest", "Eye L", "Eye R", "Tongue")
#: A click picks the nearest bone whose projected head-tail segment is this close (px, §8.4).
PICK_RADIUS_PX = 10.0
#: Weight gesture: pixels of mouse travel for the full 0 -> 1; Ctrl snaps to `WEIGHT_SNAP`.
WEIGHT_PX_PER_UNIT = 300.0
WEIGHT_SNAP = 0.1
#: Falloff gesture: pixels per percent of the mesh's bounding radius; the width stays in [0, `FALLOFF_MAX_PERCENT`].
FALLOFF_PX_PER_PERCENT = 2.0
FALLOFF_MAX_PERCENT = 200.0
#: The Soft display mode the weight gestures show the current bone's share in (face shading, §8.4).
SHARE_VIEW_MODE = "faces"
#: AD-041 §3.4: the fill's label and its refusal for an empty selection (texts `PROVISIONAL`).
FILL_LABEL = "Fill from selection"
SELECT_FIRST = "select points or faces first"

#: Bone line items (look `PROVISIONAL`): bone yellow, the current bone brighter and thicker, dimmed outside pose mode.
COLOR_BONE = (0.95, 0.85, 0.3, 1.0)
COLOR_BONE_CURRENT = (1.0, 0.55, 0.1, 1.0)
BONE_DIM_ALPHA = 0.45
BONE_LINE_WIDTH = 2.5
BONE_LINE_WIDTH_CURRENT = 4.0
BONE_CROSS_RATIO = 0.15

#: Commands that run in pose mode (§8.2 policy 1): the pose and rig commands except Add (component modes), the
#: transforms (the bone gesture; the gizmo drag), the constraint and space keys, view state (navigation, display,
#: Look, ortho, light, SubD view, the morph weight and target switch, Soft settings), the session switches, Undo /
#: Redo, Cancel, the mode keys (they leave pose mode) and the clicks (they pick a bone).
POSE_MODE_ALLOWS = frozenset(
    {
        *(c for c in commands.RIG_COMMANDS if c != commands.BONE_ADD),
        commands.MOVE, commands.ROTATE, commands.SCALE, commands.TWEAK,
        *commands.CONSTRAINT_COMMANDS, commands.TOGGLE_TRANSFORM_SPACE,
        commands.CONSTRAINT_MODE_TOGGLE, commands.GIZMO_SIZE_CYCLE,
        commands.ORBIT, commands.PAN, commands.ZOOM, commands.TOGGLE_ORTHO, commands.LIGHT_DRAG,
        *commands.DISPLAY_COMMANDS, *commands.LOOK_COMMANDS, *SUBD_COMMANDS,
        *MORPH_WEIGHT_COMMANDS, commands.MORPH_WEIGHT_DRAG, commands.MORPH_NEXT, commands.MORPH_PREVIOUS,
        commands.SOFT_TOGGLE, commands.SOFT_RADIUS_UP, commands.SOFT_RADIUS_DOWN, commands.SOFT_CURVE_CYCLE,
        commands.SOFT_METRIC_CYCLE, commands.SOFT_CURVE_SHAPE_ROUNDER, commands.SOFT_CURVE_SHAPE_SHARPER,
        commands.SOFT_BANDS_TOGGLE, commands.SOFT_VIEW_MODE_CYCLE, commands.SOFT_LOOK_CYCLE,
        commands.SOFT_FLOW_LOOP, commands.SOFT_FLOW_RING, commands.WEIGHT_VIEW_TOGGLE,
        commands.UNDO, commands.REDO, commands.CANCEL,
        *commands.MODE_COMMANDS,
        commands.SELECT, commands.SELECT_ADD, commands.SELECT_REMOVE, commands.SELECT_TOGGLE,
        *commands.WINDOW_COMMANDS,
    }
)
POSE_MODE_REFUSAL = "Pose mode: bones only (1/2/3 to model)"

#: §7.2: what a bound object's placement refuses (mode `4`).
_PLACEMENT_LABELS = {
    commands.MOVE: "Object Move",
    commands.ROTATE: "Object Rotate",
    commands.SCALE: "Object Scale",
    commands.TWEAK: "Object Tweak",
    commands.CLEAR_TRANSFORM: "Clear transform",
}

_I3 = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))

#: `edit_bone`: a field left at this is not changed (None is a value: no parent).
KEEP = object()


# -- small vector maths (rows, as `object_space`) ------------------------------------------------------------


def _mul(m, v):
    return (
        m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
        m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
        m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2],
    )


def _t(m):
    return ((m[0][0], m[1][0], m[2][0]), (m[0][1], m[1][1], m[2][1]), (m[0][2], m[1][2], m[2][2]))


def _affine_point(affine, p):
    if affine is None:
        return tuple(p)
    m, c = affine
    q = _mul(m, p)
    return (q[0] + c[0], q[1] + c[1], q[2] + c[2])


def _linear_scale(m) -> float:
    """The uniform scale of a similarity's linear part (its first column's length)."""
    return math.sqrt(m[0][0] ** 2 + m[1][0] ** 2 + m[2][0] ** 2)


def _unit(v):
    n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    return (v[0] / n, v[1] / n, v[2] / n) if n > 0.0 else v


def command_label(key) -> str:
    """A command's name for a status line: the gesture labels, else the constant split into words ("LoopInsert" ->
    "Loop Insert"); a `CContext` by its name."""
    if isinstance(key, str):
        if key in TRANSFORM_COMMANDS:
            return TRANSFORM_COMMANDS[key][0]
        return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", key)
    return getattr(key, "name", str(key))


class RigCommand:
    """A rig change as one History entry: `Scene.rig` before / after (both immutable values)."""

    def __init__(self, scene, before: Optional[Rig], after: Optional[Rig], description: str) -> None:
        self.scene = scene
        self.before = before
        self.after = after
        self.description = description

    def undo(self) -> None:
        self.scene.rig = self.before

    def redo(self) -> None:
        self.scene.rig = self.after


class LidCaptureCommand:
    """AD-043 §4.5: the capture's companion (bake semantics, review condition C) - the captured lid bones' user channels
    and the eye's lid slider values at capture time: Undo puts `before` back (the channels and the sliders as they were
    just before the capture), Redo the state right after it (those channels at rest, `Blinzeln <Seite>` at 100), whatever
    the sliders or channels show at that moment. Writes view state only; the app's Undo shows it (`after_history`)."""

    def __init__(self, skeleton: "SkeletonController", channels: dict, before_values: dict, after_values: dict,
                 description: str) -> None:
        self.skeleton = skeleton
        self.channels = dict(channels)
        self.before_values = dict(before_values)
        self.after_values = dict(after_values)
        self.description = description

    def _put(self, channels: dict, values: dict) -> None:
        skeleton = self.skeleton
        pose = {b: p for b, p in skeleton.pose.items() if b not in self.channels}
        pose.update(channels)
        skeleton.pose = pose
        lids = skeleton.lid_values
        for slot, percent in values.items():
            lids = lids.with_value(slot, percent)
        skeleton.lid_values = lids

    def undo(self) -> None:
        self._put(self.channels, self.before_values)

    def redo(self) -> None:
        self._put({}, self.after_values)


class JawCaptureCommand:
    """AD-044 §4.5: the jaw capture's companion (bake semantics, AD-043 condition C) - the jaw bone's user channel and
    its „Öffnen“ value at capture time: Undo puts them back, Redo the state right after the capture (the channel at rest,
    „Öffnen“ = 100), whatever they show at that moment. View state only; the app's Undo shows it (`after_history`)."""

    def __init__(self, skeleton: "SkeletonController", bone: BoneId, channel, before_value: int, after_value: int,
                 description: str) -> None:
        self.skeleton = skeleton
        self.bone = bone
        self.channel = channel
        self.before_value = before_value
        self.after_value = after_value
        self.description = description

    def _put(self, channel, value: int) -> None:
        skeleton = self.skeleton
        pose = {b: p for b, p in skeleton.pose.items() if b != self.bone}
        if channel is not None:
            pose[self.bone] = channel
        skeleton.pose = pose
        skeleton.jaw_values = skeleton.jaw_values.with_value(self.bone, value)

    def undo(self) -> None:
        self._put(self.channel, self.before_value)

    def redo(self) -> None:
        self._put(None, self.after_value)


class ObjectLinkCommand:
    """AD-036 §4.4: links of objects to bones as one History entry: `(object, before, after)` per object (`BoneId` or
    None each)."""

    def __init__(self, changes: list, description: str) -> None:
        self.changes = list(changes)
        self.description = description

    def undo(self) -> None:
        for obj, before, _ in self.changes:
            obj.bone = before

    def redo(self) -> None:
        for obj, _, after in self.changes:
            obj.bone = after


def _placed(placement, p) -> tuple:
    """An object-space point in the world (`skinning.placement_of`)."""
    if placement is None:
        return tuple(p)
    transform, pivot = placement
    q = [transform.scale * (p[i] - pivot[i]) for i in range(3)]
    return tuple(sum(transform.rotation[i][k] * q[k] for k in range(3)) + pivot[i] + transform.translation[i]
                 for i in range(3))


def has_stored_weights(mesh) -> bool:
    lid = skin_layer(mesh)
    return lid is not None and bool(mesh.layer_items(lid))


# -- gesture kinds -----------------------------------------------------------------------------------------


class _RigGesture(GestureSession):
    """What every rig gesture shares: the label, and the rig commands refused underneath it (`GESTURE_REFUSES`
    holds them for every gesture)."""

    def __init__(self, skeleton: "SkeletonController", command: str, key: str, origin) -> None:
        super().__init__(skeleton.gestures, command, key, (), origin)
        self.skeleton = skeleton


class BoneGesture(_RigGesture):
    """W/E/R in pose mode (§8.4; owner "transform"): E rotates the current bone about its posed head (constraint keys
    X/Y/Z; `K` = World / bone-local), W translates it on the camera plane, R scales it uniformly. Every step computes
    the bone's local pose from the press pose (no drift); release commits (no History entry: the pose is view
    state), Esc restores the press pose exactly."""

    def __init__(self, skeleton: "SkeletonController", command: str, key: str, origin, bone: BoneId) -> None:
        super().__init__(skeleton, command, key, origin)
        self.bone = bone
        self.pose_before = dict(skeleton.pose)
        self.local = skeleton.pose.get(bone, REST)
        rig = skeleton.rig
        b = rig.bone(bone)
        # AD-044 §17 point 4: on an open jaw the shown channel is `L_jaw ∘ L_user`; the gesture works on the shown bone
        # (its head, its parent as shown) and reaches the user channel through the jaw rotation
        # (AD-053 §23.3: the head bone's value composes the same way, and a turned head carries every bone on it)
        head = skeleton.head_channels()
        jaw = skeleton.jaw_channels().get(bone) or head.get(bone)
        shown = jaw is not None or bool(head)
        transforms = skin_transforms(rig, skeleton.pose_filter(skeleton.pose) if shown else skeleton.pose)
        parent = transforms.get(b.parent) if b.parent is not None else None
        pm = _I3 if parent is None else parent[0]
        self.parent_scale = _linear_scale(pm)
        rp = tuple(tuple(x / self.parent_scale for x in row) for row in pm)
        rc, _ = rest_frame(b)
        # F maps the bone's local (rest-frame) directions to world through its parent's pose; on an open jaw F·R_j, so
        # a user delta `Fᵀ·d` shows as `F·R_j·R_jᵀ·Fᵀ·d = d` and a turn `Fᵀ·Q·F` of the user rotation as `Q` of the shown one
        self.frame = object_space.matmul3(rp, rc if jaw is None else object_space.matmul3(rc, jaw.rotation))
        self.head = _affine_point(transforms.get(bone), b.head)
        self.axis = None
        self.mask = None  # Move: the constraint's mask in the constraint frame
        self.axes = None  # Move: the constraint frame (world columns), None = world
        self.move = (0.0, 0.0, 0.0)
        self.pixels = 0.0
        self.angle = 0.0
        self.dial: DialAngle | None = None

    @property
    def label(self) -> str:
        return f"Pose {TRANSFORM_COMMANDS[self.command][0]}"

    def _bone_axes(self):
        """The bone's current axes in world (columns of F·R_L): the bone-local frame of `K`."""
        return object_space.matmul3(self.frame, self.local.rotation)

    def step(self, dx: float, dy: float) -> bool:
        services = self.services
        camera = services.camera
        command = self.command
        controller = self._controller
        if not self.begun:
            space = None if command == commands.SCALE else controller.axis_constraint
            self.space = space
            local = controller.orientation == transform_space.NORMAL
            frame = self._bone_axes() if local else None
            if command == commands.ROTATE:
                if space is None:
                    self.axis = camera.basis()[0]
                else:
                    a = _resolve_space(space, for_rotation=True)
                    self.axis = _unit(_mul(frame, a)) if frame is not None else a
            elif command == commands.MOVE and space is not None:
                self.mask = _resolve_space(space, for_rotation=False)
                self.axes = frame
            self.begun = True
        if command == commands.MOVE:
            width, height = services.viewport_size
            delta = camera.screen_delta_to_world(self.head, dx, dy, width, height)
            if self.mask is not None:
                if self.axes is None:
                    delta = tuple(d * m for d, m in zip(delta, self.mask))
                else:
                    u = _mul(_t(self.axes), delta)
                    delta = _mul(self.axes, tuple(x * m for x, m in zip(u, self.mask)))
            self.move = tuple(self.move[i] + delta[i] for i in range(3))
        elif command == commands.ROTATE:
            self._rotate_angle(dx)
        else:
            self.pixels += dx + dy
        pose = dict(self.pose_before)
        pose[self.bone] = self._local_now()
        self.skeleton.set_pose(pose)
        return True

    def _rotate_angle(self, dx: float) -> None:
        services = self.services
        width, height = (int(v) for v in services.viewport_size)
        shift = services.modifiers[0]
        if self.rotate_virtual is None:
            self.angle += RotateTool.RADIANS_PER_PIXEL * dx * (0.2 if shift else 1.0)
            return
        if self.dial is None:
            self.dial = DialAngle(services.camera, self.head, self.axis, self.rotate_press, width, height)
        self.angle = self.dial.update(*self.rotate_virtual, width, height, shift, self.snap_held())

    def _local_now(self) -> BonePose:
        """The bone's local pose from the press pose `L = (R, t, s)` (AD-028 §5.1; F = the parent-posed rest frame,
        `s_p` the parent's scale): Rotate about the posed head, `R' = Fᵀ·Q·F·R`, `t` kept; Move, `t' = t + Fᵀ·d / s_p`;
        Scale about the posed head, `s' = f·s`. Exactly the press pose while nothing has accumulated."""
        local = self.local
        command = self.command
        if command == commands.MOVE:
            if self.move == (0.0, 0.0, 0.0):
                return local
            e = _mul(_t(self.frame), self.move)
            t = tuple(local.translation[i] + e[i] / self.parent_scale for i in range(3))
            return dataclasses.replace(local, translation=t)
        if command == commands.ROTATE:
            if self.angle == 0.0:
                return local
            q = object_space.axis_angle_rotation(self.axis, self.angle)
            f = self.frame
            rl = object_space.matmul3(object_space.matmul3(_t(f), q), f)
            rotation = object_space.orthonormalize(object_space.matmul3(rl, local.rotation))
            return dataclasses.replace(local, rotation=rotation)
        factor = max(ScaleTool.MIN_SCALE, 1.0 + ScaleTool.SCALE_PER_PIXEL * self.pixels)
        if factor == 1.0:
            return local
        return dataclasses.replace(local, scale=local.scale * factor)

    def release(self) -> None:
        services = self.services
        name = self.skeleton.rig.bone(self.bone).name if self.skeleton.rig.has_bone(self.bone) else "bone"
        if not self.begun:
            services.status(f"{self.label}: no motion, {name!r} unchanged")
            return
        what = {commands.MOVE: "moved", commands.ROTATE: "rotated", commands.SCALE: "scaled"}[self.command]
        extra = f" {math.degrees(self.angle):.1f}°" if self.command == commands.ROTATE else ""
        toggle = self.skeleton.key_text(commands.POSE_TOGGLE_REST)
        services.status(
            f"Pose: {name!r} {what}{extra}{constraint_suffix(self.space)} (view state, no Undo step;"
            f" {toggle} = rest pose)"
        )

    def abort(self) -> None:
        self.skeleton.set_pose(self.pose_before)


class _WeightsGesture(_RigGesture):
    """The weight gestures' common lifecycle (§8.4): nothing is written before the first motion; from it the mesh
    records into one journal (the "Skin" layer created inside it if absent) and every step writes
    `WeightStroke.step(targets)` from the press values; release = `end_change` -> one layer-only entry, Esc =
    `rollback_change`. Under symmetry the partners get the same target (the bone is on the plane, checked at the
    arm). Masked vertices keep their values; a partial mask scales the change."""

    def __init__(self, skeleton: "SkeletonController", command: str, key: str, origin, bone: BoneId) -> None:
        super().__init__(skeleton, command, key, origin)
        services = self.services
        self.bone = bone
        self.mesh = services.scene.mesh
        self.travel = 0.0
        self.before: MeshChange | None = None
        self.stroke: WeightStroke | None = None
        self.selection_before = services.selection_snapshot()
        lid = skin_layer(self.mesh)
        # the vertices that have the bone at the press (a narrowed field leaves no trace of a wider one)
        self.had_bone = (
            frozenset(v for v, value in self.mesh.layer_items(lid) if any(k == bone for k, _ in value))
            if lid is not None else frozenset()
        )
        #: AD-041 §3.4: run inside the Weight Room, which holds the slot - the gesture is then not in it (`end` leaves the
        #: slot alone) and shows no face shading over the heatmap
        self.detached = False
        self.partners = {}
        #: AD-041 §6: an off-centre bone with a partner under symmetry writes the partner bone at the partner vertices
        #: (`bone_mirror.PairWrite`); a bone on the plane writes itself there (`partners`)
        self.pair = skeleton.pair_write(self.mesh, bone)
        if self.mesh.symmetry_definition is not None and self.pair is None:
            self.partners = {
                v: c.partner for v, c in vertex_correspondence(self.mesh).items()
                if getattr(c, "partner", None) is not None
            }

    @property
    def label(self) -> str:
        return FILL_LABEL if self.command == commands.WEIGHTS_FILL else "Set weight"

    # what a kind gives: the targets {vertex: x} for its current gesture value
    def targets(self) -> dict:
        raise NotImplementedError

    def describe(self) -> str:
        raise NotImplementedError

    def _record(self) -> None:
        if self.before is not None:
            return
        mesh = self.mesh
        self.before = mesh.begin_change()
        lid = skin_layer(mesh)
        if lid is None:
            lid = mesh.add_point_layer(PointLayerInfo(SKIN_LAYER_NAME, LayerKind.WEIGHTS))
        self.stroke = WeightStroke(mesh, lid, self.bone, self.skeleton.rig, ())
        self.begun = True

    def _masked(self, targets: dict) -> dict:
        """Mask (and Hide) protect: a fully masked vertex keeps its press value, a partial mask m scales the change by
        (1 - m) (`soft_target`)."""
        mask = self.services.mask_values(set(targets))
        if not mask:
            return targets
        stroke = self.stroke
        out = {}
        for v, x in targets.items():
            m = mask.get(v, 0.0)
            if m >= MASK_FULL:
                continue
            if m > 0.0:
                x = soft_target(stroke.press_share(v), x, 1.0 - m)
            out[v] = x
        return out

    def pair_goals(self) -> dict:
        """`{vertex: (goal, strength)}` of the gesture now - the target of a vertex is `soft_target(old, goal, strength)`
        (what a pair needs to apply the same operation to the partner bone)."""
        raise NotImplementedError

    def _write_pair(self) -> None:
        """An off-centre pair under symmetry (AD-041 §6): the operation on the bone at `v` and, the same operation, on the
        partner bone at `partner(v)`; a seam vertex gets the pair's total (W-12). Every value from the press values."""
        pair, stroke, mesh = self.pair, self.stroke, self.mesh
        a, b = pair.bone, pair.partner
        goals = self.pair_goals()
        every = pair.affected(goals)
        for u in every:
            if u not in stroke.press and mesh.is_valid_vertex(u):
                stroke.press[u] = mesh.layer_value(stroke.layer, u)
        mask = self.services.mask_values(set(every))
        direct, mirrored, seam = {}, {}, {}

        def target(u, old: float, goal: float, strength: float) -> float | None:
            m = mask.get(u, 0.0)
            if m >= MASK_FULL:
                return None
            x = max(0.0, min(1.0, soft_target(old, goal, strength)))
            return x if m <= 0.0 else soft_target(old, x, 1.0 - m)

        for v, (goal, strength) in goals.items():
            if v not in stroke.press:
                continue
            if v in pair.seam:
                x = target(v, bone_mirror.pair_total(stroke.press[v], a, b), goal, strength)
                if x is not None:
                    seam[v] = x
                continue
            x = target(v, bone_share(stroke.press[v], a), goal, strength)
            if x is not None:
                direct[v] = x
            p = pair.mirror.get(v)
            if p is not None and p in stroke.press:
                x = target(p, bone_share(stroke.press[p], b), goal, strength)
                if x is not None:
                    mirrored[p] = x
        stroke.step_pair(pair, direct, mirrored, seam)
        self._show_share()
        self.services.status(self.describe())

    def _write(self) -> None:
        self._record()
        if self.pair is not None:
            self._write_pair()
            return
        stroke = self.stroke
        mesh = self.mesh
        targets = self.targets()
        if self.partners:
            for v, x in list(targets.items()):
                p = self.partners.get(v)
                if p is not None and p not in targets:
                    targets[p] = x
        for v in list(targets) + list(self.had_bone):
            if v not in stroke.press and mesh.is_valid_vertex(v):
                stroke.press[v] = mesh.layer_value(stroke.layer, v)  # untouched so far: the press value
        targets = {v: max(0.0, min(1.0, x)) for v, x in targets.items() if v in stroke.press}
        stroke.step(self._masked(targets))
        self._show_share()
        self.services.status(self.describe())

    def apply_once(self) -> bool:
        """A value that did not come from the mouse (the panel): one write from the press values, one History entry -
        the gesture's own stroke, committed at once."""
        try:
            self._write()
        except Exception:
            self.abort()
            self.end()
            raise
        return self.commit()

    def _show_share(self) -> None:
        """The current bone's share on the shading overlay (§8.4), so the width shows also at rest."""
        if self.detached:
            return
        stroke = self.stroke
        shares = bone_shares(self.mesh, stroke.layer, self.bone, stroke.press)
        if self.services.show_soft_weights(shares, SHARE_VIEW_MODE):
            self.soft_op_running = True
            self.soft_shown = True

    def step(self, dx: float, dy: float) -> bool:
        if dx == 0:
            return False
        self.travel += dx
        self._write()
        return True

    def ctrl_changed(self, held: bool) -> bool:
        if not held:
            self.ctrl_snap_ok = True
        if not self.begun:
            return False
        self._write()
        return True

    def release(self) -> None:
        services = self.services
        if self.before is None:
            services.status(f"{self.label}: no change")
            return
        before, self.before = self.before, None
        mesh = self.mesh
        delta = mesh.end_change(before)
        if delta.empty:
            services.status(f"{self.label}: no change")
            return
        services.history.push(MeshDeltaCommand(mesh=mesh, delta=delta, description=self.label))
        services.record_selection_history(self.selection_before, mesh_step=False)
        services.status(f"{self.describe()} - committed (Ctrl+Z takes it back)")

    def abort(self) -> None:
        before, self.before = self.before, None
        if before is not None:
            self.mesh.rollback_change(before)

    def cleanup(self) -> None:
        # a weight gesture that ended without release / abort (refused, Undo while armed): nothing stays
        self.abort()

    def end(self) -> None:
        if self.detached:  # it never entered the slot: only its own recording is released
            self.cleanup()
            return
        super().end()


class FalloffGesture(_WeightsGesture):
    """Fill from the selection (AD-041 §3.4, hold; AD-028 §8.4 as "weights from the group"): seeds = the selected points
    (the corners of selected edges and faces; a group is only one way to select them), the field from the Soft
    settings' metric and curve (`symmetric_influence` under symmetry), its width in % of the mesh's bounding radius
    (mouse left / right, starting at the Soft radius step). Each step sets the current bone to the field on the field ∪
    the vertices that had the bone at the press - it replaces the bone's weights. A tap = the start width."""

    def __init__(self, skeleton, key, origin, bone, seeds) -> None:
        super().__init__(skeleton, commands.WEIGHTS_FILL, key, origin, bone)
        services = self.services
        self.seeds = frozenset(seeds)
        soft = services.soft_settings
        self.start_percent = float(RADIUS_STEPS_PERCENT[soft.radius_step])
        _, self.bounding_radius = mesh_center_and_radius(self.mesh)
        self.percent = self.start_percent
        self._cache: tuple | None = None
        self.field()  # raises SoftSymmetryRefusal at the arm (asymmetric group under symmetry)

    def field(self) -> dict:
        percent = self.percent
        if self._cache is not None and self._cache[0] == percent:
            return self._cache[1]
        soft = self.services.soft_settings
        settings = dataclasses.replace(soft, world_radius=self.bounding_radius * percent / 100.0)
        weights = self.skeleton.soft_field(self.seeds, settings, plain=self.pair is not None)
        self._cache = (percent, weights)
        return weights

    def targets(self) -> dict:
        self.percent = max(0.0, min(FALLOFF_MAX_PERCENT, self.start_percent + self.travel / FALLOFF_PX_PER_PERCENT))
        field = self.field()
        targets = {v: field.get(v, 0.0) for v in set(field) | set(self.had_bone)}
        return targets

    def pair_goals(self) -> dict:
        return {v: (x, 1.0) for v, x in self.targets().items()}

    def describe(self) -> str:
        name = self.skeleton.bone_name(self.bone)
        n = len(self.seeds)
        mirror = f" (+ {self.skeleton.bone_name(self.pair.partner)!r} gespiegelt)" if self.pair is not None else ""
        return f"{FILL_LABEL} ({n} point{'s' if n != 1 else ''}) -> {name!r}{mirror}: falloff {self.percent:.0f} %"

    def release(self) -> None:
        if self.before is None:  # a tap: the start width
            self._write()
        super().release()


class WeightGesture(_WeightsGesture):
    """Set the current bone's weight on the selection (§8.4, hold): mouse left / right = the value 0-1 (Ctrl snaps
    to 0.1), starting at the selection's mean share. With Soft on the change falls off outside the selection
    (`soft_target` with the Soft field; the wheel steps its radius live). A tap writes nothing."""

    def __init__(self, skeleton, key, origin, bone, seeds, field: dict) -> None:
        super().__init__(skeleton, commands.WEIGHT_SET, key, origin, bone)
        self.seeds = frozenset(seeds)
        self.field_weights = field
        mesh = self.mesh
        lid = skin_layer(mesh)
        shares = [bone_share(mesh.layer_value(lid, v), bone) if lid is not None else 0.0 for v in sorted(self.seeds)]
        self.start = math.fsum(shares) / len(shares)
        self.value = self.start
        if field is not None:
            self.soft = self.services.soft_settings
            self.soft_reference = self.soft.world_radius * 100.0 / self.soft.radius_percent

    def _value_now(self) -> float:
        x = max(0.0, min(1.0, self.start + self.travel / WEIGHT_PX_PER_UNIT))
        if self.snap_held():
            x = round(x / WEIGHT_SNAP) * WEIGHT_SNAP
        self.value = x
        return x

    def pair_goals(self) -> dict:
        x = self._value_now()
        if self.field_weights is None:
            return {v: (x, 1.0) for v in self.seeds}
        return {v: (x, s) for v, s in self.field_weights.items()}

    def targets(self) -> dict:
        x = self._value_now()
        stroke = self.stroke
        mesh = self.mesh
        layer = stroke.layer
        if self.field_weights is None:
            return {v: x for v in self.seeds}
        out = {}
        for v, s in self.field_weights.items():
            old = bone_share(stroke.press[v] if v in stroke.press else mesh.layer_value(layer, v), self.bone)
            out[v] = soft_target(old, x, s)
        return out

    def describe(self) -> str:
        name = self.skeleton.bone_name(self.bone)
        soft = " (Soft)" if self.field_weights is not None else ""
        mirror = f" (+ {self.skeleton.bone_name(self.pair.partner)!r} gespiegelt)" if self.pair is not None else ""
        return f"Set weight {name!r}{mirror}: {self.value:.2f} on {len(self.seeds)} points{soft}"

    def soft_live(self) -> bool:
        return self.field_weights is not None and self.soft is not None

    def reweight(self, settings) -> None:
        self.soft = settings
        try:
            self.field_weights = self.skeleton.soft_field(self.seeds, settings, plain=self.pair is not None)
        except SoftSymmetryRefusal:
            return
        if self.begun:
            self._write()


def bone_shares(mesh, layer, bone: BoneId, vertices=None) -> dict:
    """`{vertex: share > 0}` of `bone` in the weights `layer` - over `vertices`, or every stored value (a vertex at the
    layer default has no bone). What the weight display shows (§8.4; the weight view, GUI Phase A3)."""
    if vertices is None:
        items = mesh.layer_items(layer)
    else:
        items = ((v, mesh.layer_value(layer, v)) for v in vertices)
    shares = {}
    for v, value in items:
        w = bone_share(value, bone)
        if w > 0.0:
            shares[v] = w
    return shares


class ShareCache:
    """The weight view's share (GUI Phase A3): `bone_shares` of one (mesh, layer, bone), recomputed only when that key
    changed or the mesh's layers or topology changed since the last read (a `Mesh.watch()`); positions alone never
    recompute it. `computes` counts the recomputations (tests, probe)."""

    def __init__(self) -> None:
        self._watch = None
        self._key: tuple | None = None
        self.shares: dict = {}
        self.computes = 0

    def get(self, mesh, layer, bone: BoneId) -> dict:
        watch = self._watch
        if watch is None or watch.mesh is not mesh:
            if watch is not None:
                watch.close()
            self._watch = mesh.watch()
            self._key = None
        else:
            change = watch.take()
            if change.layers_touched or change.edges or change.faces:
                self._key = None
        key = (id(mesh), layer, bone)
        if self._key != key:
            self.shares = bone_shares(mesh, layer, bone)
            self._key = key
            self.computes += 1
        return self.shares

    def close(self) -> None:
        if self._watch is not None:
            self._watch.close()
        self._watch, self._key, self.shares = None, None, {}


# -- the controller ------------------------------------------------------------------------------------------


class SkeletonController:
    """The rig cluster (module docstring): `pose`, `last_pose`, `current` (the current bone's id, None = none
    chosen) and `pose_mode`; the bound cache."""

    def __init__(self, services: AppServices, gestures: GestureController) -> None:
        self.services = services
        self.gestures = gestures
        self.pose: dict = {}
        self.last_pose: dict = {}
        #: AD-043 §4.1 / §5.2: the lid slider values and the ones `6` brought to rest (view state, `lid_controls`)
        self.lid_values: lid_controls.LidValues = lid_controls.ZERO
        self.last_lid_values: lid_controls.LidValues = lid_controls.ZERO
        self._lid_cache: tuple | None = None  # (rig, values, channels): the channels of the current rig and values
        #: AD-048 §23 R7: the panel's „folgt hoch / runter“ while dragged, `(eye, side, (up, down))` - view only, not
        #: saved, no Undo step; the release commits one `RigCommand`
        self.lid_follow_preview: tuple | None = None
        self._follow_cache: tuple | None = None  # (rig, preview, controls)
        #: AD-044 §4.1 / §5: the „Öffnen“ values and the ones `6` brought to rest (view state, `jaw_controls`)
        self.jaw_values: jaw_controls.JawValues = jaw_controls.ZERO
        self.last_jaw_values: jaw_controls.JawValues = jaw_controls.ZERO
        #: AD-044 §4.5: the panel's „Gleit-Verlauf“ while dragged, `(bone, k)` - view only, not saved, no Undo step
        self.jaw_preview: tuple | None = None
        self._jaw_cache: tuple | None = None  # (rig, values, preview, channels)
        #: AD-053 §23.3: the head's turn / nod / tilt and the ones `6` brought to rest (view state, `head_controls`)
        self.head_values: head_controls.HeadValues = head_controls.ZERO
        self.last_head_values: head_controls.HeadValues = head_controls.ZERO
        self._head_cache: tuple | None = None  # (rig, values, channels)
        self._head_weights: dict = {}  # id(mesh) -> [mesh, watch, rig, placement, carried] (`head_ready`)
        self.current: Optional[BoneId] = None
        self._one_pose: bool | None = None  # inside `one_pose`: whether `show_pose` was asked for
        self.pose_mode = False
        #: the chain tool snaps to object pivots and bone ends (view state, not saved; the panel's checkbox)
        self.chain_snap = True
        #: the chain tool's constraint for the tip (`bone_chain.AXIS_MODES`; view state, not saved; the panel's switch)
        self.chain_axis = "free"
        self._bound: dict = {}  # id(mesh) -> [mesh, watch, bound]
        #: AD-043 slice 3: the panel's eye-bone weight count, (eyes, {id(mesh): (mesh, watch)}, {eye: count}) - re-read only
        #: when the controls' eyes, the weighted meshes or a mesh's layers / topology changed
        self._eye_weights: tuple | None = None
        #: the edit mesh's bounding radius for the seam tolerance, [mesh, watch, radius] (the O(n) read is redone only when
        #: the topology changed - the tolerance needs the radius to a few digits, not after every vertex move)
        self._radius: list | None = None
        #: AD-036 §5.2: the pose the skin stage and the links are shown - the user's `pose` with the gaze-driven eye
        #: bones' channels replaced (`ObjectController.shown_pose`); `pose` / `last_pose` stay the user's. Wired by the app.
        self.pose_filter = lambda pose: pose
        #: called after the shown pose changed (the app re-draws the linked objects)
        self.on_pose_shown = lambda: None
        #: AD-048 E6: the gaze counts as a pose (mode „target“ with a gaze follower; wired to
        #: `ObjectController.gaze_poses`), and the gaze `6` parked (an `eye_gaze.GazeState`, None = none; view state)
        self.gaze_posed: Callable[[], bool] = lambda: False
        self.last_gaze = None
        #: the three stage-7 policies, in order (AD-028 §8.2)
        self.policies = (self.pose_mode_refusal, self.posed_refusal, self.placement_refusal)

    # -- reads ----------------------------------------------------------------------------------------

    @property
    def rig(self) -> Optional[Rig]:
        return self.services.scene.rig

    @property
    def hidden(self) -> frozenset:
        """The bones hidden by the outliner's eye (AD-030, 2026-11-07): `Bone.hidden`, saved with the scene and an
        Undo step. Not drawn, not picked, skipped by next / previous."""
        rig = self.rig
        return frozenset() if rig is None else rig.hidden_ids()

    @property
    def chain(self) -> Optional[BoneChainSession]:
        """The running bone chain session, None without one."""
        session = self.services.interaction.session
        return session if isinstance(session, BoneChainSession) else None

    @property
    def current_bone(self) -> Optional[BoneId]:
        """The current bone: the chosen one while the rig has it, else the rig's last bone; None without bones."""
        rig = self.rig
        if rig is None or not rig.bones:
            return None
        if self.current is not None and rig.has_bone(self.current):
            return self.current
        return rig.bones[-1].id

    def bone_name(self, bone) -> str:
        rig = self.rig
        return rig.bone(bone).name if rig is not None and rig.has_bone(bone) else "?"

    def posed(self) -> bool:
        """AD-043 §5.1 / AD-044 §5: the user's pose has a non-identity channel, a lid control resolves to a non-zero
        fraction on a lid bone with a closed rotation, or a jaw control with an open pose has a non-zero value;
        AD-048 E6: or a „Fester Punkt“ gaze that a morph target follows."""
        return (is_posed(self.rig, self.pose) or bool(self.lid_channels()) or bool(self.jaw_channels())
                or bool(self.head_channels()) or self.gaze_posed())

    def pose_label(self) -> str:
        """AD-045 §3.3: the shown pose in a few words for the texts of a morph view in the pose - the jaw „Öffnen“
        values, the lid sliders (per side, the clamped sums of §4.1) and „Pose“ for a user pose; "" at rest."""
        rig = self.rig
        if rig is None:
            return ""
        parts = []
        for control in rig.jaw_controls:
            value = self.jaw_values.get(control.bone)
            if value and rig.has_bone(control.bone):
                parts.append(f"{self.bone_name(control.bone)} Öffnen {value} %")
        if self.head_channels():
            parts.append("Kopf gedreht")
        values = self.lid_values
        for control in rig.lid_controls:
            if not rig.has_bone(control.eye):
                continue
            upper, lower = values.sums(control.eye)
            side = lid_controls.side_label(rig, control.eye)
            if upper:
                parts.append(f"Oberlid {side} {upper} %")
            if lower:
                parts.append(f"Unterlid {side} {lower} %")
        if self.gaze_posed():
            parts.append("Blick")
        if is_posed(rig, self.pose):
            parts.append("Pose")
        return ", ".join(parts)

    def jaw_channels(self) -> dict:
        """`{jaw BoneId: BonePose}` of the current rig, „Öffnen“ values and curve preview (`jaw_controls.jaw_channels`),
        cached per (rig, values, preview) - all immutable values."""
        rig, values, preview = self.rig, self.jaw_values, self.jaw_preview
        cache = self._jaw_cache
        if cache is None or cache[0] is not rig or cache[1] != values or cache[2] != preview:
            cache = self._jaw_cache = (rig, values, preview, jaw_controls.jaw_channels(rig, values, preview))
        return cache[3]

    def head_channels(self) -> dict:
        """`{head BoneId: BonePose}` of the head values (`head_controls.head_channels`), cached per (rig, values)."""
        rig, values = self.rig, self.head_values
        cache = self._head_cache
        if cache is None or cache[0] is not rig or cache[1] != values:
            cache = self._head_cache = (rig, values, head_controls.head_channels(rig, values))
        return cache[2]

    def lid_channels(self) -> dict:
        """`{lid BoneId: slider rotation}` of the current rig and lid values (`lid_controls.lid_channels`), cached per
        (rig, values) - both immutable values."""
        rig, values = self.rig, self.lid_values
        cache = self._lid_cache
        if cache is None or cache[0] is not rig or cache[1] != values:
            cache = self._lid_cache = (rig, values, lid_controls.lid_channels(rig, values))
        return cache[2]

    def bound(self, mesh) -> bool:
        """AD-028 §7.1 "bound": a rig exists and the mesh has a weights layer with a stored value. Cached per mesh
        behind a watch: re-read only after that mesh's layers changed."""
        if self.rig is None:
            return False
        entry = self._bound.get(id(mesh))
        if entry is None or entry[0] is not mesh:
            objects = self.services.scene.objects
            live = {id(obj.mesh) for obj in objects.values()}
            for key in [k for k in self._bound if k not in live]:
                self._bound.pop(key)[1].close()
            entry = self._bound[id(mesh)] = [mesh, mesh.watch(), has_stored_weights(mesh)]
            return entry[2]
        watch = entry[1]
        if watch.peek().layers_touched:
            watch.take()
            entry[2] = has_stored_weights(mesh)
        return entry[2]

    def linked(self, obj) -> Optional[BoneId]:
        """AD-036 §4.1: the bone `obj` follows now (its link while the rig has the bone), None otherwise."""
        return bone_links.link_of(self.rig, obj)

    def key_text(self, command: str) -> str:
        """The first key bound to `command` (for the texts), or the command name."""
        for inp in self.services.bindings.inputs_for(command):
            if inp.kind == "key":
                return key_label(inp)
        return command

    # -- view state -----------------------------------------------------------------------------------

    def set_pose(self, pose) -> None:
        """The pose (identity entries dropped) - the controller's and, through `pose_filter`, the skin stage's (§6)."""
        self.pose = {b: p for b, p in pose.items() if not p.is_identity}
        self.show_pose()

    def show_pose(self) -> None:
        """AD-036 §5.2: hand the shown pose (the user's, the gaze-driven eye bones replaced) to the skin stage and the
        links. Also after a gaze or link change, which can change the shown pose without a pose step."""
        if self._one_pose is not None:
            self._one_pose = True
            return
        self.services.skin.provider.set_pose(self.pose_filter(self.pose))
        self.on_pose_shown()

    @contextmanager
    def one_pose(self):
        """Several control values of one animation frame (head, jaw, lids) in one pose update: inside, `show_pose` only
        notes that it was asked for."""
        if self._one_pose is not None:
            yield
            return
        self._one_pose = False
        try:
            yield
        finally:
            asked, self._one_pose = self._one_pose, None
            if asked:
                self.show_pose()

    def reset(self) -> None:
        """A new scene: rest pose, no current bone, pose mode off (the pose is not saved, §6)."""
        chain = self.chain
        if chain is not None:
            chain.end(quiet=True)  # a loaded scene has no chain to continue
        self.pose, self.last_pose = {}, {}
        self.lid_values = self.last_lid_values = lid_controls.ZERO
        self.jaw_values = self.last_jaw_values = jaw_controls.ZERO
        self.head_values = self.last_head_values = head_controls.ZERO
        self.jaw_preview = None
        self.lid_follow_preview = None
        self.last_gaze = None
        self.current = None
        self.pose_mode = False
        for entry in self._bound.values():
            entry[1].close()
        self._bound.clear()
        self._close_eye_weights()
        self._close_head_weights()
        if self._radius is not None:
            self._radius[1].close()
            self._radius = None
        self.services.skin.provider.set_pose({})

    def _prune(self) -> None:
        """Pose channels of bones the rig no longer has go (they do not come back on Undo, §6)."""
        rig = self.rig
        has = (lambda b: False) if rig is None else rig.has_bone
        if any(not has(b) for b in self.pose):
            self.set_pose({b: p for b, p in self.pose.items() if has(b)})
        self.last_pose = {b: p for b, p in self.last_pose.items() if has(b)}
        # AD-043: a lid value belongs to its control and goes with it (like a pose channel, not back on Undo)
        eyes = () if rig is None else [c.eye for c in rig.lid_controls]
        self.lid_values = self.lid_values.only_eyes(eyes)
        self.last_lid_values = self.last_lid_values.only_eyes(eyes)
        if self.lid_follow_preview is not None and self.lid_follow_preview[0] not in eyes:
            self.lid_follow_preview = None
        # AD-044 §5: a jaw value belongs to its control and goes with it, as a lid value does
        jaws = () if rig is None else [c.bone for c in rig.jaw_controls]
        self.jaw_values = self.jaw_values.only_bones(jaws)
        self.last_jaw_values = self.last_jaw_values.only_bones(jaws)
        if self.jaw_preview is not None and self.jaw_preview[0] not in jaws:
            self.jaw_preview = None
        if not (self.head_values.is_zero and self.last_head_values.is_zero) and head_controls.head_bone(rig) is None:
            self.head_values = self.last_head_values = head_controls.ZERO
        if self.current_bone is None:
            self.pose_mode = False

    def after_history(self) -> None:
        """After Undo / Redo: the rig may have lost or regained bones; a running chain follows the history; a link step
        may change which eye bones the gaze drives (the shown pose)."""
        self._prune()
        self.show_pose()
        chain = self.chain
        if chain is not None:
            chain.resync()

    def leave_pose_mode(self) -> None:
        if self.pose_mode:
            self.pose_mode = False

    # -- commands -------------------------------------------------------------------------------------

    def command(self, command: str) -> bool:
        if command == commands.BONE_ADD:
            return self.add_bone()
        if command == commands.BONE_DELETE:
            return self.delete_bone()
        if command == commands.BONE_RENAME:
            return self.rename_bone()
        if command in (commands.BONE_NEXT, commands.BONE_PREVIOUS):
            return self.step_bone(1 if command == commands.BONE_NEXT else -1)
        if command == commands.POSE_MODE:
            return self.toggle_pose_mode()
        if command == commands.POSE_TOGGLE_REST:
            return self.toggle_rest()
        if command == commands.POSE_RESET_BONE:
            return self.reset_bone()
        return False

    def _busy_reason(self, beside_room: bool = False, jaw: bool = False) -> Optional[str]:
        """Why a rig edit or pose value is refused now (None = it may run): an interaction runs. `beside_room`: a pose
        value (jaw / lid „Öffnen“, view state like `6`) may change beside the Weight Room - the timeline drives the jaw
        while its deformation is painted (Manu 2026-12-16) - but not during a stroke, whose surface is frozen at its
        press. Beside the Face Mapping room the lid sliders move too (Manu 2026-12-21: lock the lids there and pose them
        by hand to compare), not during an anchor drag or a region stroke; the `jaw` stays the preview's (each
        expression sets its own opening, AD-051 §5)."""
        services = self.services
        owner = services.interaction_owner
        if beside_room and owner == "weight":
            return "nicht während eines Strichs" if services.weight_stroking else None
        if beside_room and owner == "playblast":
            return None  # AD-046 §17: the recording steps the timeline; its session keeps every other input out
        if beside_room and owner == "face_map":
            if jaw:
                return "im Raum „Gesicht zuordnen“ stellt die Vorschau Kopf und Kiefer"
            return "nicht während eines Ziehens im Raum „Gesicht zuordnen“" if services.face_map_dragging else None
        return None if owner is None else f"not while the {owner} interaction runs"

    def _busy(self, label: str, beside_room: bool = False, jaw: bool = False) -> bool:
        reason = self._busy_reason(beside_room, jaw)
        if reason is not None:
            self.services.status(f"{label}: {reason}")
            return True
        return False

    def _push_rig(self, after: Rig, description: str, extra: list = ()) -> None:
        services = self.services
        scene = services.scene
        before_selection = services.selection_snapshot()
        rig_command = RigCommand(scene, scene.rig, after, description)
        scene.rig = after
        command = rig_command if not extra else CompositeCommand([*extra, rig_command], description)
        services.history.push(command)
        services.record_selection_history(before_selection, mesh_step=False)

    def add_bone(self) -> bool:
        """`BONE_ADD` (§8.3): head = the Working Pivot, tail = the centre of the component selection (both to world),
        parent = the current bone, name `Bone n`, roll 0; creates the rig if absent; the new bone is current."""
        services = self.services
        label = "Add bone"
        if self._busy(label):
            return False
        selection = services.selection
        if selection.mode is SelectionMode.OBJECT:
            services.status(f"{label}: works from points/edges/faces - press 1/2/3")
            return False
        pivot = services.active_pivot
        if pivot is None:
            services.status(
                f"{label}: place the pivot ({self.key_text(commands.PIVOT_PLACE)}) in the joint first"
            )
            return False
        mesh = services.scene.mesh
        vertices = resolve_selection_vertices(mesh, selection, selection.mode)
        if not vertices:
            services.status(f"{label}: select the points / faces the bone points to (its tip goes to their centre)")
            return False
        edit = services.scene.edit_object
        head = object_space.to_world(edit, pivot)
        tail = object_space.to_world(edit, selection_pivot(mesh, vertices))
        if math.dist(head, tail) <= 1e-9 * max(1.0, max(abs(c) for c in head)):
            services.status(f"{label}: the pivot sits on the selection's centre - the bone would have no length")
            return False
        scene = services.scene
        rig = scene.rig if scene.rig is not None else Rig()
        name = self.free_bone_name(rig)
        parent = self.current_bone
        after, bid = rig.with_new_bone(name, head, tail, parent=parent)
        self._push_rig(after, f"Add bone {name!r}")
        self.current = bid
        under = f" under {self.bone_name(parent)!r}" if parent is not None else ""
        services.status(
            f"Bone {name!r} added{under} (pivot -> selection centre). {self.key_text(commands.WEIGHTS_FILL)}"
            f" held = fill weights from the selection, {self.key_text(commands.POSE_MODE)} = pose mode"
        )
        return True

    def rename_bone(self, name: str | None = None, bone: BoneId | None = None) -> bool:
        """The current bone, or `bone` (the outliner's double click, AD-030), gets `name` (without: the next of
        `BONE_NAMES`). A name another bone has is refused (bone names are unique)."""
        services = self.services
        label = "Rename bone"
        if self._busy(label):
            return False
        if bone is None:
            bone = self.current_bone
        elif self.rig is None or not self.rig.has_bone(bone):
            return False
        if bone is None:
            services.status(f"{label}: no bone yet ({self.key_text(commands.BONE_ADD)} adds one)")
            return False
        rig = self.rig
        old = rig.bone(bone).name
        taken = {b.name for b in rig.bones} - {old}
        if name is None:
            start = BONE_NAMES.index(old) + 1 if old in BONE_NAMES else 0
            name = next(
                (BONE_NAMES[(start + i) % len(BONE_NAMES)] for i in range(len(BONE_NAMES))
                 if BONE_NAMES[(start + i) % len(BONE_NAMES)] not in taken
                 and BONE_NAMES[(start + i) % len(BONE_NAMES)] != old),
                None,
            )
        name = name.strip() if isinstance(name, str) else name
        if not name or name == old or name in taken or len(name) > 64 or not name.isprintable():
            services.status(f"{label}: {name!r} is not a free name")
            return False
        self._push_rig(rig.with_name(bone, name), f"Rename bone {old!r} {name!r}")
        services.status(f"Bone {old!r} is now {name!r} (again: next name)")
        return True

    def delete_bone(self, bone: Optional[BoneId] = None) -> bool:
        """`BONE_DELETE` (§8.3): the current bone (or `bone`, the panel's button); its weights to its parent (or the
        object) in every bound mesh (`skin_weights.delete_bone_weights`), its children re-parented; one entry for all of
        it. Its pose channel goes; the parent becomes current."""
        services = self.services
        label = "Delete bone"
        if self._busy(label):
            return False
        if bone is None:
            bone = self.current_bone
        elif self.rig is None or not self.rig.has_bone(bone):
            return False
        if bone is None:
            services.status(f"{label}: no bone")
            return False
        rig = self.rig
        gone = rig.bone(bone)
        parts = []
        seen = set()
        for obj in services.scene.objects.values():
            mesh = obj.mesh
            if id(mesh) in seen:
                continue
            seen.add(id(mesh))
            lid = skin_layer(mesh)
            if lid is None:
                continue
            delta, count = record_mesh_change(mesh, lambda mesh=mesh, lid=lid: delete_bone_weights(mesh, lid, bone, rig))
            if count:
                parts.append(MeshDeltaCommand(mesh=mesh, delta=delta, description=f"Delete bone weights {obj.name!r}"))
        # AD-036 §4.4: the objects linked to it follow its parent (a root's are unlinked); an eye is unlinked (its link is
        # its own eye bone, §5.1). Before the rig changes, so Undo restores the links with the bone.
        relinks = []
        for obj in services.scene.objects.values():
            if obj.bone == bone:
                after = None if obj.eye is not None else gone.parent
                relinks.append((obj, obj.bone, after))
        for obj, _, after in relinks:
            obj.bone = after
        if relinks:
            parts.append(ObjectLinkCommand(relinks, f"Delete bone {gone.name!r}: links"))
        self._push_rig(rig.without_bone(bone), f"Delete bone {gone.name!r}", parts)
        self.current = gone.parent
        self._prune()
        self.show_pose()
        to = repr(self.bone_name(gone.parent)) if gone.parent is not None else "the object"
        note = ""
        if relinks:
            moved = [o.name for o, _, a in relinks if a is not None]
            freed = [o.name for o, _, a in relinks if a is None]
            note = "".join([f"; {', '.join(map(repr, moved))} now follow {to}" if moved else "",
                            f"; {', '.join(map(repr, freed))} follow no bone" if freed else ""])
        services.status(f"Bone {gone.name!r} deleted; its weights went to {to}{note} (Ctrl+Z brings it back)")
        return True

    # -- AD-036 §4.4: links of rigid parts (Bone panel; names and texts PROVISIONAL, no key) ----------------------

    def link_blocker(self) -> Optional[str]:
        """Why Link / Unlink cannot run now (None = they can; the panel greys its buttons)."""
        owner = self.services.interaction_owner
        if owner is not None:
            return f"not while the {owner} interaction runs"
        if self.posed():
            return f"the rig is posed - links change in the rest pose ({self.key_text(commands.POSE_TOGGLE_REST)})"
        if self.services.selection.mode is not SelectionMode.OBJECT or not self.services.selection.objects:
            return "select the parts in mode 4 (or in the Outliner)"
        return None

    def _link_targets(self, label: str) -> Optional[list]:
        services = self.services
        reason = self.link_blocker()
        if reason is not None:
            services.status(f"{label}: {reason}")
            return None
        selected = group_leaves(services.scene, services.selection.objects)  # a group stands for its members
        targets = [obj for obj in selected if obj.state is not ObjectState.REFERENCE]
        if not targets:
            services.status(f"{label}: only References selected - they stay where they are")
            return None
        return targets

    def link_selected(self, bone: Optional[BoneId] = None) -> bool:
        """Every selected object (group leaves, not References) follows `bone` (default: the current bone) - one Undo
        step. Refused as a whole while posed, for a bound mesh (linked xor bound, §4.1) and for an eye whose centre is
        not the bone's head (§5.1). At rest nothing moves (the link is rest-relative, §4.2)."""
        services = self.services
        label = "Link to bone"
        if bone is None:
            bone = self.current_bone
        rig = self.rig
        if bone is None or rig is None or not rig.has_bone(bone):
            services.status(f"{label}: no bone yet (Bone panel: start a chain)")
            return False
        targets = self._link_targets(label)
        if targets is None:
            return False
        name = self.bone_name(bone)
        for obj in targets:
            if self.bound(obj.mesh):
                services.status(f"{label}: {obj.name!r} has weights - a part follows a bone or is weighted, not both")
                return False
            if obj.eye is not None and not bone_links.eye_fits_bone(obj, rig, bone):
                services.status(
                    f"{label}: {obj.name!r} is an eye - it follows its own eye bone (head at the eyeball's centre:"
                    f" Bone panel, snap to the eye); {name!r} is not one"
                )
                return False
        changes = [(obj, obj.bone, bone) for obj in targets if obj.bone != bone]
        if not changes:
            services.status(f"{label}: {', '.join(repr(o.name) for o in targets)} already follow {name!r}")
            return False
        self._push_links(changes, f"Link to bone {name!r}")
        services.status(f"{', '.join(repr(o.name) for o, _, _ in changes)} follow {name!r} (Ctrl+Z takes it back)")
        return True

    def unlink_selected(self) -> bool:
        """The selected objects follow no bone - one Undo step; refused while posed (the part would jump)."""
        services = self.services
        label = "Unlink"
        targets = self._link_targets(label)
        if targets is None:
            return False
        changes = [(obj, obj.bone, None) for obj in targets if obj.bone is not None]
        if not changes:
            services.status(f"{label}: {', '.join(repr(o.name) for o in targets)} follow no bone")
            return False
        self._push_links(changes, "Unlink from bone")
        services.status(f"{', '.join(repr(o.name) for o, _, _ in changes)} follow no bone (Ctrl+Z takes it back)")
        return True

    def _push_links(self, changes: list, description: str) -> None:
        services = self.services
        before = services.selection_snapshot()
        for obj, _, after in changes:
            obj.bone = after
        services.history.push(ObjectLinkCommand(changes, description))
        services.record_selection_history(before, mesh_step=False)
        self.show_pose()  # an eye's link changes which bones the gaze drives; the links redraw

    def step_bone(self, step: int) -> bool:
        services = self.services
        rig = self.rig
        if rig is None or not rig.bones:
            services.status(f"Bones: none yet ({self.key_text(commands.BONE_ADD)} adds one)")
            return False
        ids = rig.bone_ids()
        at = ids.index(self.current_bone)
        for i in range(1, len(ids) + 1):  # the next bone that is not hidden (the outliner's eye)
            candidate = ids[(at + step * i) % len(ids)]
            if candidate not in self.hidden:
                break
        else:
            services.status("Bones: all hidden (outliner eye)")
            return False
        self.current = candidate
        services.status(f"Current bone: {self.bone_name(self.current)!r} ({ids.index(self.current) + 1}/{len(ids)})")
        return True

    def select(self, bone: BoneId) -> bool:
        """The outliner's click on a bone row: it becomes the current bone (as a click in pose mode, in any mode)."""
        rig = self.rig
        if rig is None or not rig.has_bone(bone) or self.gestures.session is not None:
            return False
        if self.current == bone:
            return False
        self.current = bone
        self.services.status(f"Current bone: {self.bone_name(bone)!r}")
        return True

    def set_hidden(self, bones, hidden: bool) -> bool:
        """The outliner's eye on bones: hide / show these, one Undo step (the flag is part of the rig and of the scene
        file). True = something changed."""
        rig = self.rig
        label = "Hide bone" if hidden else "Show bone"
        if rig is None or self._busy(label):
            return False
        known = {b for b in bones if rig.has_bone(b)}
        changed = (known - self.hidden) if hidden else (known & self.hidden)
        if not changed:
            return False
        names = ", ".join(repr(self.bone_name(b)) for b in sorted(changed))
        self._push_rig(rig.with_hidden(changed, hidden), f"{label} {names}")
        self.services.status(f"{'Hidden' if hidden else 'Shown'} bone {names}")
        return True

    def toggle_pose_mode(self) -> bool:
        services = self.services
        if self.pose_mode:
            self.pose_mode = False
            services.status(f"Pose mode off (the pose stays shown; {self.key_text(commands.POSE_TOGGLE_REST)} = rest)")
            return True
        if self.current_bone is None:
            services.status(f"Pose mode: no bone yet ({self.key_text(commands.BONE_ADD)} adds one)")
            return False
        self.pose_mode = True
        services.set_hovered(None)
        services.status(
            f"Pose mode: {self.bone_name(self.current_bone)!r} - click a bone, hold"
            f" {self.key_text(commands.ROTATE)} / {self.key_text(commands.MOVE)} / {self.key_text(commands.SCALE)}"
            " and move the mouse (view state, no Undo step); 1/2/3 to model"
        )
        return True

    def toggle_rest(self) -> bool:
        """`POSE_TOGGLE_REST` (§6): the pose <-> rest; from rest back to the last pose."""
        services = self.services
        display = services.display
        if self.posed():
            # AD-043 §5.2 (L4) / AD-044 §5: the pose, the lid values and the jaw values go to rest together;
            # AD-048 E6: a posing gaze goes to „Ruhe“ with them (its point kept for the way back)
            gaze = display.eye_gaze
            self.last_gaze = gaze if self.gaze_posed() else None
            if self.last_gaze is not None:
                display.eye_gaze = dataclasses.replace(gaze, mode="rest")
            self.last_pose = dict(self.pose)
            self.last_lid_values = self.lid_values
            self.lid_values = lid_controls.ZERO
            self.last_jaw_values = self.jaw_values
            self.jaw_values = jaw_controls.ZERO
            self.last_head_values = self.head_values
            self.head_values = head_controls.ZERO
            self.set_pose({})
            parked = ", Blick in Ruhe" if self.last_gaze is not None else ""
            services.status(f"Rest pose{parked} ({self.key_text(commands.POSE_TOGGLE_REST)} = back to the pose)")
            return True
        rig = self.rig
        last = {b: p for b, p in self.last_pose.items() if rig is not None and rig.has_bone(b)}
        last_lids = self.last_lid_values
        last_jaws = self.last_jaw_values
        last_head = self.last_head_values
        # the parked gaze comes back only while the gaze is still at rest (a mode chosen since wins)
        last_gaze = self.last_gaze if self.last_gaze is not None and display.eye_gaze.mode == "rest" else None
        if not last and last_lids.is_zero and last_jaws.is_zero and last_head.is_zero and last_gaze is None:
            services.status(
                f"Pose: no pose yet ({self.key_text(commands.POSE_MODE)}, click the bone,"
                f" hold {self.key_text(commands.ROTATE)})"
            )
            return False
        if not last_lids.is_zero:
            self.lid_values = last_lids
        if not last_jaws.is_zero:
            self.jaw_values = last_jaws
        if not last_head.is_zero:
            self.head_values = last_head
        if last_gaze is not None:
            display.eye_gaze = dataclasses.replace(display.eye_gaze, mode=last_gaze.mode, target=last_gaze.target)
        self.set_pose(last)
        services.status(f"Pose again ({self.key_text(commands.POSE_TOGGLE_REST)} = rest pose)")
        return True

    def reset_bone(self, bone=None) -> bool:
        """"Reset bone": the current bone's user channel back to rest. With `bone` (AD-043 slice 3, the „Lider“ panel's
        „Handdrehung aktiv“ reset) that bone's, the current bone unchanged; refused during an interaction."""
        services = self.services
        if bone is not None:
            if self._busy("Reset bone"):
                return False
            if self.rig is None or not self.rig.has_bone(bone):
                services.status(f"Reset bone: no bone {bone!r}")
                return False
            if bone not in self.pose:
                services.status(f"Reset bone: {self.bone_name(bone)!r} is at rest")
                return False
        else:
            bone = self.current_bone
        if bone is None or bone not in self.pose:
            services.status("Reset bone: the current bone is at rest")
            return False
        pose = dict(self.pose)
        del pose[bone]
        self.set_pose(pose)
        services.status(f"Bone {self.bone_name(bone)!r} back at rest")
        return True

    # -- AD-043 slice 2: lid controls (no keys; names and texts PROVISIONAL) -----------------------------------------

    def set_lid_value(self, slot, percent, quiet: bool = False) -> bool:
        """A lid slider (§4.1): `lid_controls.BLINK` or `(eye BoneId, "blink" | "upper" | "lower")` to whole percent,
        clamped to the range; view state, no History. Refused during an interaction and for an eye without a control."""
        services = self.services
        label = "Lider"
        try:
            slot = lid_controls.check_slot(slot)
        except ValueError as exc:
            services.status(str(exc))
            return False
        if isinstance(percent, bool) or not isinstance(percent, (int, float)) or not math.isfinite(percent):
            services.status(f"{label}: kein Prozentwert {percent!r}")
            return False
        if self._busy(label, beside_room=True):
            return False
        eye, kind = slot
        rig = self.rig
        if eye is not None and (rig is None or rig.lid_control(eye) is None):
            services.status(f"{label}: kein Lid für dieses Auge eingerichtet")
            return False
        self.lid_values = self.lid_values.with_value(slot, int(round(percent)))
        self.show_pose()
        if not quiet:
            services.status(f"{label}: {self.lid_slot_name(slot)} {self.lid_values.get(slot)} %")
        return True

    def set_lid_values(self, values) -> bool:
        """The animation evaluator (AD-046 §14.1): several lid sliders `{slot: percent}` of one frame with one pose
        update; no status line. Refused like `set_lid_value` (an interaction, an eye without a control)."""
        if not values or self._busy_reason(beside_room=True) is not None:
            return False
        rig = self.rig
        lid_values = self.lid_values
        for slot, percent in values.items():
            eye, _kind = lid_controls.check_slot(slot)
            if eye is not None and (rig is None or rig.lid_control(eye) is None):
                return False
            lid_values = lid_values.with_value(slot, int(round(percent)))
        self.lid_values = lid_values
        self.show_pose()
        return True

    def lid_slot_name(self, slot) -> str:
        """„Blinzeln“, „Blinzeln L“, „Oberlid R“, „Unterlid <Augenknochen>“ (§4.1)."""
        eye, kind = lid_controls.check_slot(slot)
        word = {"blink": "Blinzeln", "upper": "Oberlid", "lower": "Unterlid"}[kind]
        rig = self.rig
        if eye is None:
            return word
        side = lid_controls.side_label(rig, eye) if rig is not None and rig.has_bone(eye) else "?"
        return f"{word} {side}"

    def load_lid_values(self, values: "lid_controls.LidValues") -> None:
        """A loaded scene's saved lid values (§5.3, L5: it opens with the lids as saved); entries for an eye bone without
        a control are left out."""
        rig = self.rig
        eyes = () if rig is None else [c.eye for c in rig.lid_controls]
        self.lid_values = values.only_eyes(eyes)
        self.show_pose()

    def lid_state(self) -> "lid_controls.LidState":
        """What the panel reads (§10; condition B: each lid side says whether its user channel is not the identity;
        AD-048: each lid's follow, a dragged preview included)."""
        return lid_controls.lid_state(self.rig, self.lid_values, self.pose, self.lid_follow_controls())

    # -- AD-048 slice 3: the lids follow the gaze up / down (rig data; names and texts PROVISIONAL) ------------------

    def lid_follow_controls(self) -> tuple:
        """The rig's lid controls as shown: the panel's follow preview applied (cached per (rig, preview))."""
        rig, preview = self.rig, self.lid_follow_preview
        if rig is None:
            return ()
        cache = self._follow_cache
        if cache is None or cache[0] is not rig or cache[1] != preview:
            cache = self._follow_cache = (rig, preview, lid_controls.previewed(rig.lid_controls, preview))
        return cache[2]

    def _follow_args(self, label: str, eye, side, follow) -> Optional[tuple]:
        """(rig, control, new control) for a follow of `eye`'s `side`, or None with the status line set."""
        services = self.services
        rig = self._lid_eye(label, eye)
        if rig is None:
            return None
        control = rig.lid_control(eye)
        if control is None:
            services.status(f"{label}: kein Lid für dieses Auge eingerichtet")
            return None
        try:
            new = lid_controls.with_follow(control, side, follow)
        except (ValueError, TypeError, IndexError) as exc:
            services.status(f"{label}: {exc}")
            return None
        return rig, control, new

    def set_lid_follow(self, eye, side, follow) -> bool:
        """AD-048 §13 / §23 R7: how far `eye`'s `side` lid („upper“ / „lower“) follows the gaze, `(up, down)` in [0, 1] -
        one Undo step (`RigCommand`); ends a live preview. The stored value again commits nothing (a release without a
        change). Refused: an interaction, an eye without a control, a side without a lid bone (the Core's rule)."""
        services = self.services
        label = "Lid folgt dem Blick"
        self.lid_follow_preview = None
        args = self._follow_args(label, eye, side, follow)
        if args is None:
            self.show_pose()
            return False
        rig, control, new = args
        if new == control:
            self.show_pose()
            return False
        word = "Oberlid" if side == "upper" else "Unterlid"
        name = f"{word} {lid_controls.side_label(rig, eye)}"
        up, down = lid_controls.follow_of(new, side)
        self._lid_rig_step(rig.with_lid_control(new), f"Lid follow {name}")
        services.status(f"{label}: {name} folgt hoch {round(up * 100)} %, runter {round(down * 100)} % "
                        "(Strg+Z nimmt es zurück)")
        return True

    def preview_lid_follow(self, eye, side, follow) -> bool:
        """The panel's follow while dragged: shown (the pose, the lid frame and the gaze gate follow it) without a History
        step; `follow` None ends the preview. A value the Core refuses is ignored (the last preview stays)."""
        if follow is None:
            if self.lid_follow_preview is None:
                return False
            self.lid_follow_preview = None
            self.show_pose()
            return True
        rig = self.rig
        control = None if rig is None or eye is None or not rig.has_bone(eye) else rig.lid_control(eye)
        if control is None:
            return False
        try:
            lid_controls.with_follow(control, side, follow)
        except (ValueError, TypeError, IndexError):
            return False
        self.lid_follow_preview = (eye, side, (float(follow[0]), float(follow[1])))
        self.show_pose()
        return True

    def eye_weight_counts(self) -> dict:
        """AD-043 §10 / §11: per controlled eye bone, `((object name, points), ...)` - the points with a weight share on it,
        per weighted mesh of the scene (a shared mesh once, under its first object's name), only meshes with such points.
        By the lid method the eye bone carries the eyeball (its link) and no lid weight, so the panel names the count (a
        warning, not a fix). Cached behind the meshes' watches."""
        rig = self.rig
        eyes = () if rig is None else tuple(c.eye for c in rig.lid_controls)
        meshes: dict = {}
        if eyes:
            for obj in self.services.scene.objects.values():
                if id(obj.mesh) not in meshes:
                    meshes[id(obj.mesh)] = (obj.mesh, obj.name)
        cache = self._eye_weights
        if cache is not None and cache[0] == eyes and cache[1].keys() == meshes.keys() and all(
            cache[1][k][0] is m and cache[1][k][1] == name for k, (m, name) in meshes.items()
        ):
            dirty = False
            for _, _, watch in cache[1].values():
                change = watch.peek()
                if change.layers_touched or change.edges or change.faces or change.vertices:
                    dirty = True
                    watch.take()
            if not dirty:
                return cache[2]
            watches = cache[1]
        else:
            self._close_eye_weights()
            watches = {k: (m, name, m.watch()) for k, (m, name) in meshes.items()}
        counts: dict = {eye: [] for eye in eyes}
        for mesh, name in meshes.values():
            layer = skin_layer(mesh)
            if layer is None:
                continue
            per = dict.fromkeys(eyes, 0)
            for _, value in mesh.layer_items(layer):
                for eye in eyes:
                    if bone_share(value, eye) > 0.0:
                        per[eye] += 1
            for eye, n in per.items():
                if n:
                    counts[eye].append((name, n))
        result = {eye: tuple(rows) for eye, rows in counts.items()}
        self._eye_weights = (eyes, watches, result)
        return result

    def _close_eye_weights(self) -> None:
        if self._eye_weights is not None:
            for *_, watch in self._eye_weights[1].values():
                watch.close()
            self._eye_weights = None

    def _lid_rig_step(self, after: Rig, description: str, extra: list = ()) -> None:
        self._push_rig(after, description, extra)
        self._prune()
        self.show_pose()

    def _lid_eye(self, label: str, eye) -> Optional[Rig]:
        """The rig when `eye` is one of its bones and no interaction runs, else None (status set)."""
        services = self.services
        if self._busy(label):
            return None
        rig = self.rig
        if rig is None or eye is None or not rig.has_bone(eye):
            services.status(f"{label}: kein Augenknochen")
            return None
        return rig

    def assign_lid_bones(self, eye, upper=None, lower=None) -> bool:
        """„Lider einrichten“ (§3.4): `eye`'s control gets these lid bones (None = no bone on that side); a closed
        rotation stays where the same bone keeps its side. One Undo step (`RigCommand`), at rest or in a pose. Refused:
        a bone the rig does not have, a lid bone whose head is not at the eye bone's head (§3.4), and what the Core
        refuses (a lid bone of another control, an eye bone as a lid)."""
        services = self.services
        label = "Lider einrichten"
        rig = self._lid_eye(label, eye)
        if rig is None:
            return False
        for bone in (upper, lower):
            if bone is not None and not rig.has_bone(bone):
                services.status(f"{label}: unbekannter Knochen {bone!r}")
                return False
        for bone in (upper, lower):
            if bone is not None and bone != eye and not lid_controls.head_at_eye(rig, eye, bone):
                services.status(f"{label}: {rig.bone(bone).name!r} – {lid_controls.TEXT_HEAD_OFF}")
                return False
        try:
            control = lid_controls.assigned(rig, eye, upper, lower)
            after = rig.with_lid_control(control)
        except (ValueError, KeyError, TypeError) as exc:
            services.status(f"{label}: {exc}")
            return False
        if after.lid_controls == rig.lid_controls:
            services.status(f"{label}: unverändert")
            return False
        name = rig.bone(eye).name
        self._lid_rig_step(after, f"Assign lids {name!r}")
        lids = ", ".join(repr(rig.bone(b).name) for b in control.lid_ids()) or "keine Lidknochen"
        services.status(f"{label} {name!r}: {lids} (Strg+Z nimmt es zurück)")
        return True

    def clear_lid_control(self, eye) -> bool:
        """The eye's lid control removed - one Undo step; its slider values go with it."""
        services = self.services
        label = "Lider entfernen"
        rig = self._lid_eye(label, eye)
        if rig is None:
            return False
        if rig.lid_control(eye) is None:
            services.status(f"{label}: kein Lid für dieses Auge eingerichtet")
            return False
        name = rig.bone(eye).name
        self._lid_rig_step(rig.without_lid_control(eye), f"Clear lids {name!r}")
        services.status(f"{label} {name!r} (Strg+Z nimmt es zurück)")
        return True

    def capture_blocker(self, eye) -> Optional[str]:
        """Why „Geschlossen übernehmen“ cannot run for `eye` now (None = it can; pure, for the panel)."""
        owner = self.services.interaction_owner
        if owner is not None:
            return f"not while the {owner} interaction runs"
        return lid_controls.plan_capture(self.rig, eye, self.pose, self.lid_values).refusal

    def capture_lid_closed(self, eye) -> bool:
        """„Geschlossen übernehmen“ (§4.5): each assigned lid bone's user rotation becomes its closed rotation; in the
        same step the captured channels go to rest and `Blinzeln <Seite>` to 100 % - the picture stays. One Undo step:
        the `RigCommand` and a companion (`LidCaptureCommand`) with the capture-time values (bake semantics, condition
        C)."""
        services = self.services
        label = "Geschlossen übernehmen"
        rig = self._lid_eye(label, eye)
        if rig is None:
            return False
        plan = lid_controls.plan_capture(rig, eye, self.pose, self.lid_values)
        if plan.refusal is not None:
            services.status(f"{label}: {plan.refusal}")
            return False
        try:
            after = rig.with_lid_control(plan.control)
        except (ValueError, KeyError) as exc:
            services.status(f"{label}: {exc}")
            return False
        slots = (lid_controls.BLINK,) + tuple((eye, kind) for kind in lid_controls.KINDS)
        before_values = {slot: self.lid_values.get(slot) for slot in slots}
        after_values = dict(before_values)
        after_values[(eye, "blink")] = lid_controls.MAX_PERCENT
        companion = LidCaptureCommand(
            self, {b: self.pose[b] for b in plan.captured}, before_values, after_values,
            f"Capture closed lids {rig.bone(eye).name!r}",
        )
        companion.redo()
        self._lid_rig_step(after, companion.description, [companion])
        control = plan.control
        closed = {control.upper: control.upper_closed, control.lower: control.lower_closed}
        names = ", ".join(f"{rig.bone(b).name!r} {lid_controls.angle_degrees(closed[b]):.1f}°" for b in plan.captured)
        rest = "".join(f"; {rig.bone(b).name!r} in Ruhe – bewegt sich beim Blinzeln nicht" for b in plan.at_rest)
        services.status(f"{label}: {names}; {self.lid_slot_name((eye, 'blink'))} = 100 %{rest} (Strg+Z nimmt es zurück)")
        return True

    def mirror_lid_blocker(self, eye) -> Optional[str]:
        """Why „Rechts aus Links“ cannot run for `eye` now (None = it can; pure, for the panel)."""
        owner = self.services.interaction_owner
        if owner is not None:
            return f"not while the {owner} interaction runs"
        return self._mirror_lid_plan(eye)[0]

    def _mirror_lid_plan(self, eye) -> tuple:
        """(refusal, the partner control or None)."""
        rig = self.rig
        control = None if rig is None or eye is None or not rig.has_bone(eye) else rig.lid_control(eye)
        if control is None:
            return "kein Lid für dieses Auge eingerichtet", None
        plane, tolerance = self.mirror_plane(), self.mirror_tolerance()
        partners = {}
        for bone in control.bone_ids():
            info = bone_mirror.pair_info(rig, bone, plane, tolerance)
            if info.state is bone_mirror.PairState.ON_PLANE:
                return f"{rig.bone(bone).name!r} liegt auf der Symmetrie-Ebene – kein Spiegel-Knochen", None
            if info.state is not bone_mirror.PairState.PAIR:
                return info.note, None
            partners[bone] = info.partner
        try:
            partner = lid_controls.mirrored_control(rig, control, partners, plane)
            after = rig.with_lid_control(partner)
        except (ValueError, KeyError) as exc:
            return str(exc), None
        if after.lid_controls == rig.lid_controls:
            return f"{rig.bone(partner.eye).name!r} ist schon gespiegelt", None
        return None, after

    def mirror_lid_control(self, eye) -> bool:
        """„Rechts aus Links“ (§6): `eye`'s control mirrored to its partner eye (the AD-041 pairs against the edit mesh's
        symmetry plane, else the world YZ plane): created or replaced, the closed rotations mirrored (`F·C·F` for mirror
        frames). One Undo step; the partner side is its own afterwards."""
        services = self.services
        label = "Rechts aus Links"
        rig = self._lid_eye(label, eye)
        if rig is None:
            return False
        refusal, after = self._mirror_lid_plan(eye)
        if refusal is not None:
            services.status(f"{label}: {refusal}")
            return False
        partner = next(c for c in after.lid_controls if c not in rig.lid_controls)
        name, other = rig.bone(eye).name, rig.bone(partner.eye).name
        self._lid_rig_step(after, f"Mirror lids {name!r} -> {other!r}")
        services.status(f"{label}: {name!r} → {other!r} (danach eigenständig; Strg+Z nimmt es zurück)")
        return True

    # -- AD-053 §23.3: the head's turn, nod and tilt (no keys; names and texts PROVISIONAL) ---------------------------

    def set_head_values(self, values: dict, quiet: bool = False) -> bool:
        """`{axis: degrees}` (`head_controls.AXES`), clamped; view state, no History. Refused during an interaction and
        without a head bone."""
        services = self.services
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in values.values()):
            services.status(f"Kopf: keine Gradzahl {values!r}")
            return False
        if self._busy("Kopf", beside_room=True, jaw=True):
            return False
        if head_controls.head_bone(self.rig) is None:
            services.status(f"Kopf: {head_controls.TEXT_NO_BONE}")
            return False
        self.head_values = self.head_values.with_values(values)
        self.show_pose()
        if not quiet:
            now = " · ".join(f"{head_controls.LABELS[a]} {self.head_values.get(a):.1f}°".replace(".", ",") for a in values)
            services.status(f"Kopf: {now}")
        return True

    def head_ready(self) -> bool:
        """The head bone carries the head: no visible weighted mesh leaves skull points without a bone
        (`head_controls.carried`). Without that a turn tears the face (`head_controls`, „Weights“). Cached behind the
        meshes' watches; while an interaction runs (a weight stroke) the last answer stands."""
        rig = self.rig
        bone = head_controls.head_bone(rig)
        if bone is None:
            return False
        scene = self.services.scene
        running = self.services.interaction_owner is not None
        cache, weighted = self._head_weights, {}
        for obj in scene.objects.values():
            if self.bound(obj.mesh) and not scene.is_hidden(obj.id):
                weighted.setdefault(id(obj.mesh), obj)
        for key, obj in weighted.items():
            mesh, place = obj.mesh, placement_of(obj)
            entry = cache.get(key)
            if entry is not None and entry[0] is mesh:
                if running:
                    continue
                change = entry[1].peek()
                dirty = change.layers_touched or change.edges or change.faces or change.vertices
                if not dirty and entry[2] is rig and entry[3] == place:
                    continue
                if dirty:
                    entry[1].take()
                watch = entry[1]
            else:
                if entry is not None:
                    entry[1].close()
                watch = mesh.watch()
            layer = skin_layer(mesh)
            rows = ((_placed(place, mesh.vertex_position(v)), mesh.layer_value(layer, v)) for v in mesh.all_vertex_ids())
            cache[key] = [mesh, watch, rig, place, layer is not None and head_controls.carried(rig, bone, rows)]
        return all(cache[key][4] for key in weighted)

    def _close_head_weights(self) -> None:
        for entry in self._head_weights.values():
            entry[1].close()
        self._head_weights.clear()

    def prepare_head(self) -> bool:
        """„Kopf vorbereiten“ (`head_controls`, „Weights“): in every visible weighted mesh the head bone gets the share no
        other bone holds, and a visible part without bone or weights inside such a mesh (the upper teeth) is linked to
        it. Measured on the meshes at rest, so a pose may stand. One Undo step."""
        services, rig = self.services, self.rig
        label = "Kopf vorbereiten"
        if self._busy(label):
            return False
        bone = head_controls.head_bone(rig)
        if bone is None:
            services.status(f"{label}: {head_controls.TEXT_NO_BONE}")
            return False
        parts, seen, boxes, points = [], set(), [], 0
        for obj in services.scene.objects.values():
            mesh = obj.mesh
            if id(mesh) in seen or not self.bound(mesh) or services.scene.is_hidden(obj.id):
                continue
            seen.add(id(mesh))
            layer, placement = skin_layer(mesh), placement_of(obj)
            world = {v: _placed(placement, mesh.vertex_position(v)) for v in mesh.all_vertex_ids()}
            boxes.append([(min(p[i] for p in world.values()), max(p[i] for p in world.values())) for i in range(3)])

            def give(mesh=mesh, layer=layer, world=world) -> int:
                count = 0
                for v, p in world.items():
                    old = mesh.layer_value(layer, v)
                    new = head_controls.with_carry(old, bone, head_controls.carry(rig, bone, p))
                    if new != tuple(old):
                        mesh.set_layer_value(layer, v, new)
                        count += 1
                return count

            delta, count = record_mesh_change(mesh, give)
            if count:
                points += count
                parts.append(MeshDeltaCommand(mesh=mesh, delta=delta, description=f"Head weights {obj.name!r}"))
        links = []
        for obj in services.scene.objects.values():
            if (obj.bone is not None or obj.eye is not None or obj.state is ObjectState.REFERENCE
                    or self.bound(obj.mesh) or services.scene.is_hidden(obj.id)):
                continue
            placement = placement_of(obj)
            at = [_placed(placement, obj.mesh.vertex_position(v)) for v in obj.mesh.all_vertex_ids()]
            if not at:
                continue
            middle = tuple((min(p[i] for p in at) + max(p[i] for p in at)) / 2.0 for i in range(3))
            inside = any(all(lo <= middle[i] <= hi for i, (lo, hi) in enumerate(box)) for box in boxes)
            if inside and head_controls.carry(rig, bone, middle) > 0.5:
                links.append((obj, None, bone))
        for obj, _, after in links:
            obj.bone = after
        if links:
            parts.append(ObjectLinkCommand(links, "Head links"))
        if not parts:
            services.status(f"{label}: nichts zu tun, {self.bone_name(bone)!r} trägt den Kopf schon")
            return False
        before = services.selection_snapshot()
        services.history.push(CompositeCommand(parts, label))
        services.record_selection_history(before, mesh_step=False)
        self.show_pose()
        names = f", {', '.join(repr(o.name) for o, _, _ in links)} hängt jetzt daran" if links else ""
        services.status(f"{label}: {self.bone_name(bone)!r} trägt {points} Punkte{names} (Strg+Z nimmt es zurück)")
        return True

    def load_head_values(self, values: "head_controls.HeadValues") -> None:
        """A loaded scene's saved head values (as the jaw's)."""
        self.head_values = values if head_controls.head_bone(self.rig) is not None else head_controls.ZERO
        self.show_pose()

    # -- AD-044 slice 2: jaw controls (no keys; names and texts PROVISIONAL) -----------------------------------------

    def _jaw_known(self, label: str, bone, beside_room: bool = False) -> Optional[Rig]:
        """The rig when `bone` has a jaw control and no interaction runs (`_busy`), else None (status set)."""
        services = self.services
        if self._busy(label, beside_room, jaw=True):
            return None
        rig = self.rig
        if rig is None or bone is None or not rig.has_bone(bone) or rig.jaw_control(bone) is None:
            services.status(f"{label}: {jaw_controls.TEXT_NO_CONTROL}")
            return None
        return rig

    def set_jaw_value(self, bone, percent, quiet: bool = False) -> bool:
        """„Öffnen“ (§4.1) of `bone`'s jaw control to whole percent, clamped to 0…100; view state, no History. Refused
        during an interaction and for a bone without a control."""
        services = self.services
        label = "Kiefer"
        if isinstance(percent, bool) or not isinstance(percent, (int, float)) or not math.isfinite(percent):
            services.status(f"{label}: kein Prozentwert {percent!r}")
            return False
        rig = self._jaw_known(label, bone, beside_room=True)
        if rig is None:
            return False
        self.jaw_values = self.jaw_values.with_value(bone, int(round(percent)))
        self.show_pose()
        if not quiet:
            services.status(f"{label}: Öffnen {rig.bone(bone).name!r} {self.jaw_values.get(bone)} %")
        return True

    def load_jaw_values(self, values: "jaw_controls.JawValues") -> None:
        """A loaded scene's saved „Öffnen“ values (§5, the AD-043 L5 rule: it opens with the jaw as saved); entries for a
        bone without a control are left out."""
        rig = self.rig
        self.jaw_values = values.only_bones(() if rig is None else [c.bone for c in rig.jaw_controls])
        self.show_pose()

    def _jaw_off_plane(self) -> tuple:
        """The jaw bones off the edit mesh's symmetry plane while it has one (§10: a warning in the panel)."""
        rig = self.rig
        if rig is None or not rig.jaw_controls or self.services.scene.mesh.symmetry_definition is None:
            return ()
        plane, tolerance = self.mirror_plane(), self.mirror_tolerance()
        return tuple(c.bone for c in rig.jaw_controls if not bone_mirror.on_plane(rig.bone(c.bone), plane, tolerance))

    def jaw_state(self) -> "jaw_controls.JawState":
        """What the panel reads (§10; AD-043 condition B: whether the jaw bone's user channel is not the identity)."""
        return jaw_controls.jaw_state(self.rig, self.jaw_values, self.pose, self.jaw_preview, self._jaw_off_plane())

    def _jaw_rig_step(self, after: Rig, description: str, extra: list = ()) -> None:
        self.jaw_preview = None
        self._push_rig(after, description, extra)
        self._prune()
        self.show_pose()

    def assign_jaw_bone(self, bone) -> bool:
        """„Kiefer einrichten“ (§3.3 / §4.5): `bone` gets a jaw control (no open pose yet, the default curve). One Undo
        step, at rest or in a pose. Refused: a bone the rig does not have, a bone an eye object links to, and what the
        Core refuses (an eye or lid bone of a lid control)."""
        services = self.services
        label = "Kiefer einrichten"
        if self._busy(label):
            return False
        rig = self.rig
        if rig is None or bone is None or not rig.has_bone(bone):
            services.status(f"{label}: unbekannter Knochen {bone!r}")
            return False
        name = rig.bone(bone).name
        if rig.jaw_control(bone) is not None:
            services.status(f"{label}: {name!r} unverändert")
            return False
        if any(obj.eye is not None and obj.bone == bone for obj in self.services.scene.objects.values()):
            services.status(f"{label}: {name!r} – {jaw_controls.TEXT_EYE_BONE}")
            return False
        try:
            after = rig.with_jaw_control(jaw_controls.JawControl(BoneId(int(bone))))
        except (ValueError, KeyError, TypeError) as exc:
            services.status(f"{label}: {exc}")
            return False
        self._jaw_rig_step(after, f"Assign jaw {name!r}")
        services.status(f"{label}: {name!r} (Strg+Z nimmt es zurück)")
        return True

    def clear_jaw_control(self, bone) -> bool:
        """„Entfernen“: the bone's jaw control removed - one Undo step; its „Öffnen“ value goes with it."""
        services = self.services
        label = "Kiefer entfernen"
        rig = self._jaw_known(label, bone)
        if rig is None:
            return False
        name = rig.bone(bone).name
        self._jaw_rig_step(rig.without_jaw_control(bone), f"Clear jaw {name!r}")
        services.status(f"{label}: {name!r} (Strg+Z nimmt es zurück)")
        return True

    def set_jaw_curve(self, bone, k) -> bool:
        """„Gleit-Verlauf“ (§4.2, J3): the control's `k` in [0, 1] - one Undo step; ends a live preview. A value equal to
        the stored one commits nothing (the panel's drag without change)."""
        services = self.services
        label = "Gleit-Verlauf"
        rig = self._jaw_known(label, bone)
        if rig is None:
            return False
        control = rig.jaw_control(bone)
        self.jaw_preview = None
        try:
            new = dataclasses.replace(control, curve=k)
        except (ValueError, TypeError) as exc:
            self.show_pose()
            services.status(f"{label}: {exc}")
            return False
        if new == control:
            self.show_pose()
            return False
        self._jaw_rig_step(rig.with_jaw_control(new), f"Jaw curve {rig.bone(bone).name!r}")
        services.status(f"{label}: {rig.bone(bone).name!r} {round(new.curve * 100)} (Strg+Z nimmt es zurück)")
        return True

    def preview_jaw_curve(self, bone, k) -> bool:
        """The panel's curve while dragged (§4.5): `k` shown for `bone` without a History step; `k` None ends the
        preview (the stored curve shows again). A value outside [0, 1] is refused (the last preview stays)."""
        if k is None:
            if self.jaw_preview is None:
                return False
            self.jaw_preview = None
            self.show_pose()
            return True
        rig = self.rig
        if rig is None or bone is None or not rig.has_bone(bone) or rig.jaw_control(bone) is None:
            return False
        if isinstance(k, bool) or not isinstance(k, (int, float)) or not 0.0 <= k <= 1.0:
            return False
        self.jaw_preview = (bone, float(k))
        self.show_pose()
        return True

    def _jaw_normal(self, rig: Rig, bone) -> Optional[tuple]:
        """§6: the symmetry plane's normal in `bone`'s rest frame when the edit mesh has a symmetry plane and the bone
        lies on it; None otherwise (nothing is symmetrized)."""
        if self.services.scene.mesh.symmetry_definition is None:
            return None
        plane = self.mirror_plane()
        if not bone_mirror.on_plane(rig.bone(bone), plane, self.mirror_tolerance()):
            return None
        return jaw_controls.normal_in_frame(rig, bone, plane.normal)

    def jaw_capture_blocker(self, bone) -> Optional[str]:
        """Why „Offen übernehmen“ cannot run for `bone` now (None = it can; pure, for the panel)."""
        owner = self.services.interaction_owner
        if owner is not None:
            return f"not while the {owner} interaction runs"
        rig = self.rig
        if rig is None or bone is None or not rig.has_bone(bone):
            return jaw_controls.TEXT_NO_CONTROL
        return jaw_controls.plan_capture(rig, bone, self.pose, self.jaw_values, self._jaw_normal(rig, bone)).refusal

    def capture_jaw_open(self, bone) -> bool:
        """„Offen übernehmen“ (§4.5): the jaw bone's user rotation and slide become the open pose (symmetrized on the
        plane, §6); in the same step the user channel goes to rest and „Öffnen“ to 100 % - the picture stays. One Undo
        step: the `RigCommand` and the companion `JawCaptureCommand` (bake semantics, AD-043 condition C)."""
        services = self.services
        label = "Offen übernehmen"
        rig = self._jaw_known(label, bone)
        if rig is None:
            return False
        plan = jaw_controls.plan_capture(rig, bone, self.pose, self.jaw_values, self._jaw_normal(rig, bone))
        if plan.refusal is not None:
            services.status(f"{label}: {plan.refusal}")
            return False
        try:
            after = rig.with_jaw_control(plan.control)
        except (ValueError, KeyError) as exc:
            services.status(f"{label}: {exc}")
            return False
        name = rig.bone(bone).name
        companion = JawCaptureCommand(self, bone, self.pose[bone], self.jaw_values.get(bone), jaw_controls.MAX_PERCENT,
                                      f"Capture open jaw {name!r}")
        companion.redo()
        self._jaw_rig_step(after, companion.description, [companion])
        control = plan.control
        slide = math.sqrt(sum(c * c for c in control.open_translation))
        def de(value: float, digits: int) -> str:
            return f"{value:.{digits}f}".replace(".", ",")

        text = (f"{label}: {name!r} {de(jaw_controls.angle_degrees(control.open_rotation), 1)}°, Gleiten {de(slide, 3)}"
                f"; Öffnen = 100 %")
        symmetry = plan.symmetry
        if symmetry is not None and symmetry.changed:
            text += (f"; Kiefer symmetrisch übernommen ({de(symmetry.swing_degrees, 1)}° / {de(symmetry.side_slide, 3)}"
                     f" korrigiert)")
        services.status(text + " (Strg+Z nimmt es zurück)")
        return True

    # -- Bone tool 01: the chain tool, editing a bone, the panel's weight values (2026-11-17) -------------------

    @staticmethod
    def free_bone_name(rig: Rig) -> str:
        """`Bone n`, the first not taken (n from the bone count + 1)."""
        names = {b.name for b in rig.bones}
        n = len(rig.bones) + 1
        while f"Bone {n}" in names:
            n += 1
        return f"Bone {n}"

    def chain_blocker(self) -> Optional[str]:
        """Why the chain tool cannot start now (pure; the panel greys its button with it), None = it can: an
        interaction runs, a selection drag runs, no viewport, a morph target's editing view, or the rig is posed."""
        services = self.services
        owner = services.interaction_owner
        if owner is not None:
            return f"not while the {owner} interaction runs"
        if services.drag_select is not None:
            return "not while a selection drag runs"
        if services.viewport is None:
            return "no viewport"
        if services.morph_view_shift is not None:
            return "on the base only (Tab returns to it)"
        if self.posed():
            return f"the rig is posed - {self.key_text(commands.POSE_TOGGLE_REST)} = rest pose first"
        return None

    def edit_blocker(self) -> Optional[str]:
        """Why a bone cannot be edited now (pure), None = it can: an interaction runs, or the rig is posed (a bone's
        rest frame is edited at rest)."""
        owner = self.services.interaction_owner
        if owner is not None:
            return f"not while the {owner} interaction runs"
        if self.posed():
            return f"the rig is posed - {self.key_text(commands.POSE_TOGGLE_REST)} = rest pose first (a bone's rest frame is edited at rest)"
        return None

    def axis_object(self, head=None):
        """The object whose axis the "object axis" constraint and the align button use (Bone tool 02): the one selected
        object, else - with `head` - the object whose pivot sits on `head`; None = none. Hidden objects count (they are
        still the one selected / the pivot the head was snapped to)."""
        services = self.services
        objects = services.scene.objects
        picked = [objects[o] for o in services.selection.objects if o in objects]
        if len(picked) == 1:
            return picked[0]
        if head is not None:
            for obj in objects.values():
                if math.dist(object_space.pivot_world(obj), head) <= 1e-9:
                    return obj
        return None

    def set_chain_axis(self, mode: str) -> None:
        if mode not in AXIS_MODES:
            raise ValueError(f"chain axis: one of {AXIS_MODES}, got {mode!r}")
        self.chain_axis = mode

    def align_blocker(self, bone: Optional[BoneId] = None) -> Optional[str]:
        """Why a bone cannot be aligned to an object's axis now (pure; the panel greys its button): `edit_blocker`, no
        bone, or not exactly one selected object."""
        reason = self.edit_blocker()
        if reason is not None:
            return reason
        rig = self.rig
        if bone is None:
            bone = self.current_bone
        if rig is None or bone is None or not rig.has_bone(bone):
            return "no bone"
        if self.axis_object() is None:
            return "select exactly one object (mode 4, outliner)"
        return None

    def align_bone_to_axis(self, bone: Optional[BoneId] = None, obj=None) -> bool:
        """Aligns a bone (default: the current one) with the axis of an object (default: the one selected; `obj` a
        `SceneObject`): its direction becomes the object's local +Z in world (`eye_gaze.rest_forward`, an eye's gaze axis),
        its **head and length stay**, its roll too; the tail moves. One Undo step through `edit_bone`, at rest only (the
        refusals of `edit_bone`). Children keep their own rest frames (a rest edit, AD-028 addendum 2026-11-17)."""
        services = self.services
        label = "Align bone"
        rig = self.rig
        if bone is None:
            bone = self.current_bone
        if rig is None or bone is None or not rig.has_bone(bone):
            services.status(f"{label}: no bone")
            return False
        if obj is None:
            obj = self.axis_object()
            if obj is None:
                services.status(f"{label}: select exactly one object first (mode 4, outliner click)")
                return False
        b = rig.bone(bone)
        direction = eye_gaze.rest_forward(obj)
        tail = tuple(b.head[i] + direction[i] * b.length for i in range(3))
        if math.dist(tail, b.tail) <= 1e-12 * max(1.0, b.length):  # (rounding of head + d * length is no change)
            services.status(f"{label}: {b.name!r} already lies on the axis of {obj.name!r}")
            return False
        if not self.edit_bone(bone, tail=tail):
            return False
        services.status(
            f"Bone {b.name!r} aligned to the axis of {obj.name!r} (head and length kept; Ctrl+Z takes it back)"
        )
        return True

    def begin_chain(self, root: bool = False) -> bool:
        """Starts the chain tool (`bone_chain`; the panel's button, no key). The first bone's parent is the current
        bone, or none for `root`. Refused (`chain_blocker`): while an interaction runs, while posed, in a morph target's
        editing view and without a viewport."""
        services = self.services
        reason = self.chain_blocker()
        if reason is not None:
            if services.viewport is not None:
                services.status(f"Bone chain: {reason}")
            return False
        self.leave_pose_mode()
        parent = None if root else self.current_bone
        session = BoneChainSession(self, parent)
        services.interaction.start(session)
        services.set_hovered(None)
        services.refresh_hover()
        services.status(session.hint())
        return True

    def end_chain(self) -> bool:
        """The panel's "end chain" (Esc does the same through `Application`). True = a chain ended."""
        chain = self.chain
        return chain is not None and chain.end()

    def finish_chain(self, session: BoneChainSession) -> None:
        """The session leaves the slot (`BoneChainSession.end`); the weight view shows the share of the bone that is
        current now."""
        self.services.interaction.end(session)
        self.services.soft_preview_refresh()

    def add_chain_bone(self, head, tail, parent: Optional[BoneId]) -> Optional[Bone]:
        """One chain click's bone: `head` -> `tail` (world) under `parent`, one History step (`BONE_ADD`'s
        `RigCommand`), current from now on. None (a status line says why) = nothing changed."""
        services = self.services
        scene = services.scene
        rig = scene.rig if scene.rig is not None else Rig()
        if parent is not None and not rig.has_bone(parent):
            parent = None  # an Undo went past the bone the chain was started under
            services.status("Bone chain: its parent bone is gone (Undo) - the new bone has no parent")
        name = self.free_bone_name(rig)
        try:
            after, bid = rig.with_new_bone(name, head, tail, parent=parent)
        except ValueError as exc:
            services.status(f"Bone chain: {exc}")
            return None
        self._push_rig(after, f"Add bone {name!r}")
        self.current = bid
        return after.bone(bid)

    def edit_bone(
        self, bone: BoneId, *, name=KEEP, parent=KEEP, head=KEEP, tail=KEEP, roll=KEEP
    ) -> bool:
        """Edit a bone's rest frame, name or parent - one Undo step, at rest only (a bone's rest frame under a pose
        would move the posed surface under the user's hands, AD-028 §7.1: "rest pose first").

        `head` / `tail` are world positions, `roll` radians, `parent` a `BoneId` or None (a root); a field left at `KEEP`
        stays. What it does to the rest of the scene (AD-028 addendum 2026-11-17):

        - **Weights** are keyed by `BoneId` and are not touched; the mesh and its rest shape are not touched either, so
          the rest display is bit-identical before and after. Only a later pose deforms around the new rest frame.
        - **Children** keep their own rest frames (world space): moving a bone does not drag its children; re-parenting
          changes the hierarchy only (`Rig.with_bone`).
        - **Pose values** are local to the bone's rest frame (`BonePose`): while posed the edit is refused, and a
          remembered pose (the rest <-> pose toggle) is applied in the new frame afterwards - the jaw opens about the
          new hinge by the same turn."""
        services = self.services
        label = "Edit bone"
        rig = self.rig
        if rig is None or not rig.has_bone(bone):
            services.status(f"{label}: no such bone")
            return False
        reason = self.edit_blocker()
        if reason is not None:
            services.status(f"{label}: {reason}")
            return False
        old = rig.bone(bone)
        changes = {}
        parts = []
        if name is not KEEP:
            taken = {b.name for b in rig.bones} - {old.name}
            clean = name.strip() if isinstance(name, str) else name
            if not clean or clean in taken or len(clean) > 64 or not clean.isprintable():
                services.status(f"{label}: {clean!r} is not a free name")
                return False
            if clean != old.name:
                changes["name"] = clean
                parts.append("name")
        if parent is not KEEP:
            if parent is not None and not rig.has_bone(parent):
                services.status(f"{label}: no such parent bone")
                return False
            if parent is not None and (parent == bone or bone in rig.ancestors(parent)):
                where = "itself" if parent == bone else f"its own child {rig.bone(parent).name!r}"
                services.status(f"{label}: {old.name!r} cannot be a child of {where} (a bone hierarchy has no cycle)")
                return False
            if parent != old.parent:
                changes["parent"] = parent
                parts.append("parent")
        for field, value in (("head", head), ("tail", tail)):
            if value is not KEEP:
                point = tuple(float(c) for c in value)
                if point != getattr(old, field):
                    changes[field] = point
                    parts.append(field)
        if roll is not KEEP and float(roll) != old.roll:
            changes["roll"] = float(roll)
            parts.append("roll")
        if not changes:
            return False
        try:
            new = dataclasses.replace(old, **changes)  # `Bone` validates: finite, a length > 0
            after = rig.with_bone(new)
            # AD-044 §4.3: a jaw control keeps its open pose in world space across a rest edit - in the same rig value,
            # so one Undo step restores bone and control together
            jaw = after.jaw_control(bone)
            if jaw is not None:
                moved = jaw_controls.carried(jaw, old, new)
                if moved is not jaw:
                    after = after.with_jaw_control(moved)
        except (ValueError, TypeError) as exc:
            services.status(f"{label}: {exc}")
            return False
        self._push_rig(after, f"Edit bone {old.name!r}: {', '.join(parts)}")
        services.status(
            f"Bone {new.name!r}: {', '.join(parts)} changed (rest edit - weights stay, the rest shape is untouched;"
            f" Ctrl+Z takes it back)"
        )
        return True

    def _weight_work_ready(self, label: str) -> bool:
        """The panel's weight operations: no interaction running (a gesture, a chain), a viewport."""
        services = self.services
        if services.viewport is None or self._busy(label):
            return False
        return True

    def fill_weights_value(self, percent: float) -> bool:
        """"Fill from selection" with a width given as a number (the panel): the `FalloffGesture`'s stroke at `percent`
        of the mesh's bounding radius, committed at once - one History entry, the refusals of the key (AD-041 §3.4)."""
        label = FILL_LABEL
        services = self.services
        in_room = services.interaction_owner == "weight"  # the room holds the slot; the fill then runs beside it
        if in_room:
            if services.weight_stroking:
                services.status(f"{label}: not during a stroke")
                return False
        elif not self._weight_work_ready(label):
            return False
        gesture = self._falloff_gesture(label, None, (None, True))
        if gesture is None:
            return False
        gesture.start_percent = max(0.0, min(FALLOFF_MAX_PERCENT, float(percent)))
        gesture._cache = None
        if in_room:
            gesture.detached = True
        else:
            services.interaction.start(gesture)
        return gesture.apply_once()

    def set_weight_value(self, value: float) -> bool:
        """"Set weight" with a value given as a number (the panel): the `WeightGesture`'s stroke - the selection, the
        Soft field if Soft is on - at `value` 0-1, committed at once; one History entry, the refusals of the key."""
        label = "Set weight"
        if not self._weight_work_ready(label):
            return False
        gesture = self._weight_gesture(label, None, (None, True))
        if gesture is None:
            return False
        gesture.start = gesture.value = max(0.0, min(1.0, float(value)))
        gesture.ctrl_snap_ok = False  # a number is not snapped to tenths
        self.services.interaction.start(gesture)
        return gesture.apply_once()

    # -- the gestures -------------------------------------------------------------------------------

    def arm_bone_gesture(self, command: str, key: str, origin) -> bool:
        services = self.services
        bone = self.current_bone
        if bone is None:
            services.status("Pose mode: no bone")
            return False
        session = BoneGesture(self, command, key, origin, bone)
        services.interaction.start(session)
        label = TRANSFORM_COMMANDS[command][0]
        space = None if command == commands.SCALE else self.gestures.axis_constraint
        services.status(f"Pose {label}: {self.bone_name(bone)!r}{constraint_suffix(space)}{commit_hint(key)}")
        return True

    def _weights_refusal(self, label: str) -> tuple | None:
        """(bone, mesh) the weight gestures act on, or None with the refusal posted: a current bone, component work
        on the base, and under symmetry a bone on the plane or with an L/R partner (AD-041 §6)."""
        services = self.services
        bone = self.current_bone
        if bone is None:
            services.status(f"{label}: no bone yet ({self.key_text(commands.BONE_ADD)} adds one)")
            return None
        if services.selection.mode is SelectionMode.OBJECT:
            services.status(f"{label}: works from points/edges/faces - press 1/2/3")
            return None
        mesh = services.scene.mesh
        edit = services.scene.edit_object
        if edit.bone is not None:
            services.status(
                f"{label}: {edit.name!r} follows bone {self.bone_name(edit.bone)!r} - a part follows a bone or is"
                f" weighted, not both (unlink it first: Bone panel)"
            )
            return None
        reason = self.symmetry_refusal(bone)
        if reason is not None:
            services.status(f"{label}: {reason}")
            return None
        return bone, mesh

    def bone_on_plane(self, bone, definition) -> bool:
        """Head and tail of `bone` lie on the edit mesh's symmetry plane `definition` (§8.4; the Weight Room asks too)."""
        return self._on_plane(bone, definition)

    def _seam_radius(self, mesh) -> float:
        """The mesh's bounding radius, read again only after a topology change (see `_radius`)."""
        entry = self._radius
        if entry is None or entry[0] is not mesh:
            if entry is not None:
                entry[1].close()
            entry = self._radius = [mesh, mesh.watch(), mesh_center_and_radius(mesh)[1]]
            return entry[2]
        change = entry[1].take()
        if change.edges or change.faces:
            entry[2] = mesh_center_and_radius(mesh)[1]
        return entry[2]

    def _on_plane(self, bone, definition) -> bool:
        edit = self.services.scene.edit_object
        b = self.rig.bone(bone)
        tolerance = SEAM_TOLERANCE * max(1.0, self._seam_radius(edit.mesh))
        n, o = definition.plane_normal, definition.plane_point
        for p in (b.head, b.tail):
            q = object_space.to_object(edit, p)
            if abs(sum((q[i] - o[i]) * n[i] for i in range(3))) > tolerance:
                return False
        return True

    # -- AD-041 §6, slice 4: L/R pairs, mirrored writes, "Knochen spiegeln", "Gewichte spiegeln (L → R)" ------------------

    def soft_field(self, seeds, settings, plain: bool = False) -> dict:
        """The Soft field of `seeds` for a weight gesture: as every Soft gesture computes it (the symmetric field under
        a symmetry definition), or - `plain`, for an off-centre pair, whose mirror side is written by the pair - the plain
        field of the seeds alone."""
        if not plain:
            return self.gestures.smooth_soft_weights(seeds, settings)
        return compute_influence(
            self.services.scene.mesh, set(seeds), settings.world_radius, metric=settings.metric, curve=settings.curve,
            curve_power=settings.curve_power, flow_ratio=settings.flow_ratio,
        )

    def mirror_plane(self) -> bone_mirror.MirrorPlane:
        """The plane bones mirror across: the edit mesh's symmetry plane in world space, else the world YZ plane."""
        edit = self.services.scene.edit_object
        definition = edit.mesh.symmetry_definition
        return bone_mirror.WORLD_YZ if definition is None else bone_mirror.world_plane(edit, definition)

    def mirror_tolerance(self) -> float:
        """The seam tolerance in world units (`_on_plane`'s, scaled by the edit object's placement)."""
        edit = self.services.scene.edit_object
        return SEAM_TOLERANCE * max(1.0, self._seam_radius(edit.mesh)) * edit.transform.scale

    def pair_info(self, bone: Optional[BoneId] = None) -> Optional[bone_mirror.PairInfo]:
        """`bone`'s (default: the current one's) L/R pairing against the mirror plane (`bone_mirror.pair_info`), None
        without a bone. Derived each time - no state."""
        rig = self.rig
        if bone is None:
            bone = self.current_bone
        if rig is None or bone is None or not rig.has_bone(bone):
            return None
        return bone_mirror.pair_info(rig, bone, self.mirror_plane(), self.mirror_tolerance())

    def pair_text(self, bone: Optional[BoneId] = None) -> Optional[str]:
        """The pair status of a bone for the panels ("Paar: 'Lid_Rechts'", "liegt auf der Symmetrie-Ebene", why not)."""
        info = self.pair_info(bone)
        return None if info is None else info.note

    def symmetry_refusal(self, bone) -> Optional[str]:
        """Why a weight write of `bone` is refused under the edit mesh's symmetry (None = it can write; always None with
        symmetry off): a bone on the plane or in an L/R pair writes, anything else needs its mirror bone (AD-041 §6)."""
        definition = self.services.scene.mesh.symmetry_definition
        if definition is None or self._on_plane(bone, definition):
            return None
        info = self.pair_info(bone)
        return bone_mirror.symmetry_refusal_text(info)

    def _pair_partner(self, mesh, bone) -> Optional[BoneId]:
        """The partner of an off-centre `bone` that writes mirrored under `mesh`'s symmetry, else None (no symmetry, a bone
        on the plane, no valid partner). Cheap: no vertex correspondence."""
        definition = mesh.symmetry_definition
        rig = self.rig
        if definition is None or rig is None or not rig.has_bone(bone) or self._on_plane(bone, definition):
            return None
        info = self.pair_info(bone)
        return info.partner if info is not None and info.state is bone_mirror.PairState.PAIR else None

    def pair_write(self, mesh, bone) -> Optional[bone_mirror.PairWrite]:
        """The mirrored write of an off-centre bone with a partner under `mesh`'s symmetry (AD-041 §6), None for a bone
        on the plane, without symmetry or without a partner."""
        partner = self._pair_partner(mesh, bone)
        if partner is None:
            return None
        definition, rig = mesh.symmetry_definition, self.rig
        return bone_mirror.PairWrite(
            mesh, definition, bone, partner, self._bone_side(bone, definition), parent_function(rig)
        )

    def _bone_side(self, bone, definition) -> int:
        """+1 / -1: the side of the symmetry plane (mesh space) the bone's middle lies on."""
        edit = self.services.scene.edit_object
        b = self.rig.bone(bone)
        mid = object_space.to_object(edit, tuple((b.head[i] + b.tail[i]) / 2.0 for i in range(3)))
        d = sum((mid[i] - definition.plane_point[i]) * definition.plane_normal[i] for i in range(3))
        return 1 if d >= 0.0 else -1

    def mirror_blocker(self, bone: Optional[BoneId] = None) -> Optional[str]:
        """Why "Knochen spiegeln" cannot run now (None = it can; pure, the panel greys its button): at rest only, no
        bone, or a plan that refuses (a bone on the plane, a name without a side)."""
        reason = self.edit_blocker()
        if reason is not None:
            return reason
        rig = self.rig
        if bone is None:
            bone = self.current_bone
        if rig is None or bone is None or not rig.has_bone(bone):
            return "kein Knochen"
        return bone_mirror.plan_mirror(rig, bone, self.mirror_plane(), self.mirror_tolerance()).refusal

    def mirror_bones(self, bone: Optional[BoneId] = None) -> bool:
        """"Knochen spiegeln" (AD-041 W-8): `bone` (default: the current one) and its descendants mirrored across the
        edit mesh's symmetry plane (the world YZ plane without one) - a new partner per bone, an existing partner updated;
        one Undo step (`RigCommand`), no weights written, at rest only (`edit_blocker`)."""
        services = self.services
        label = "Knochen spiegeln"
        rig = self.rig
        if bone is None:
            bone = self.current_bone
        if rig is None or bone is None or not rig.has_bone(bone):
            services.status(f"{label}: kein Knochen")
            return False
        reason = self.edit_blocker()
        if reason is not None:
            services.status(f"{label}: {reason}")
            return False
        plan = bone_mirror.plan_mirror(rig, bone, self.mirror_plane(), self.mirror_tolerance())
        if plan.refusal is not None:
            services.status(f"{label}: {plan.refusal}")
            return False
        try:
            result = bone_mirror.apply_plan(rig, plan)
        except (ValueError, KeyError) as exc:
            services.status(f"{label}: {exc}")
            return False
        if not result.created and not result.updated:
            services.status(f"{label}: {', '.join(map(repr, result.unchanged))} ist schon gespiegelt")
            return False
        guard = self._eye_link_guard(rig, result.rig)
        if guard is not None:
            services.status(f"{label}: {guard}")
            return False
        name = rig.bone(bone).name
        self._push_rig(result.rig, f"Mirror bone {name!r}")
        notes = []
        if result.created:
            notes.append("neu: " + ", ".join(map(repr, result.created)))
        if result.updated:
            notes.append("aktualisiert: " + ", ".join(map(repr, result.updated)))
        if plan.shared_parents:
            notes.append(f"Parent {', '.join(map(repr, plan.shared_parents))} hat keinen Spiegel – die Gegenseite hängt am selben Parent")
        services.status(f"{label} {name!r}: {'; '.join(notes)} (Gewichte nicht angefasst; Strg+Z nimmt es zurück)")
        return True

    def _eye_link_guard(self, before: Rig, after: Rig) -> Optional[str]:
        """AD-036 §5.1: an eye follows its eye bone only while the bone's head is the eyeball's centre. A mirror that
        updates such a bone and would move its head off the centre is refused as a whole (None = fine)."""
        for obj in self.services.scene.objects.values():
            bone = obj.bone
            if obj.eye is None or bone is None or not before.has_bone(bone) or not after.has_bone(bone):
                continue
            if before.bone(bone) != after.bone(bone) and bone_links.eye_fits_bone(obj, before, bone) \
                    and not bone_links.eye_fits_bone(obj, after, bone):
                return (f"{before.bone(bone).name!r} ist der Augenknochen von {obj.name!r} (Kopf in der Augapfelmitte) - der "
                        f"Spiegel würde den Kopf von der Mitte wegsetzen; erst das Auge oder den Knochen angleichen")
        return None

    def weights_mirror_blocker(self, bone: Optional[BoneId] = None, all_pairs: bool = False) -> Optional[str]:
        """Why "Gewichte spiegeln (L → R)" cannot run now (None = it can; pure): no interaction, a rig and a bone, the
        edit mesh's symmetry on, skin weights present, and a pair (the current bone's, or any with `all_pairs`)."""
        services = self.services
        owner = services.interaction_owner
        if owner is not None and owner != "weight":
            return f"not while the {owner} interaction runs"
        if services.weight_stroking:
            return "nicht während eines Strichs"
        if services.selection.mode is SelectionMode.OBJECT:
            return "in 1/2/3"
        rig = self.rig
        if rig is None or not rig.bones:
            return "kein Knochen"
        mesh = services.scene.mesh
        if mesh.symmetry_definition is None:
            return "Symmetrie einschalten (Shift+S) – sie bestimmt die Spiegel-Punkte"
        if skin_layer(mesh) is None:
            return f"{services.scene.edit_object.name!r} hat keine Gewichte"
        if all_pairs:
            if not bone_mirror.all_pairs(rig, self.mirror_plane(), self.mirror_tolerance()):
                return "kein L/R-Paar (Knochen spiegeln legt die Gegenseite an)"
            return None
        info = self.pair_info(bone)
        if info is None:
            return "kein Knochen"
        if info.state is bone_mirror.PairState.ON_PLANE:
            return f"{self.bone_name(bone if bone is not None else self.current_bone)!r} liegt auf der Symmetrie-Ebene – kein Gegenstück"
        if info.state is not bone_mirror.PairState.PAIR:
            return info.note
        return None

    def mirror_weights(self, bone: Optional[BoneId] = None, all_pairs: bool = False) -> bool:
        """"Gewichte spiegeln (L → R)" (AD-041 §6): the right-token bone of the pair of `bone` (default: the current
        one; with `all_pairs` every pair) becomes the mirror image of the left-token one over the whole edit mesh - the
        mirrored write of the left bone's weights, seam vertices shared equally (W-12); one recording, one Undo step,
        masked points keep theirs."""
        services = self.services
        label = "Gewichte spiegeln"
        reason = self.weights_mirror_blocker(bone, all_pairs)
        if reason is not None:
            services.status(f"{label}: {reason}")
            return False
        rig = self.rig
        plane, tol = self.mirror_plane(), self.mirror_tolerance()
        if all_pairs:
            pairs = bone_mirror.all_pairs(rig, plane, tol)
        else:
            info = self.pair_info(bone)
            current = self.current_bone if bone is None else bone
            pairs = [bone_mirror.left_right(rig, current, info.partner)]
        mesh = services.scene.mesh
        lid = skin_layer(mesh)
        parent_of = parent_function(rig)
        correspondence = vertex_correspondence(mesh)
        mask = services.mask_values(mesh.all_vertex_ids())
        before = services.selection_snapshot()
        delta, (count, unpaired) = record_mesh_change(
            mesh, lambda: bone_mirror.mirror_weights(mesh, lid, pairs, parent_of, correspondence, mask)
        )
        names = ", ".join(f"{self.bone_name(l)!r} → {self.bone_name(r)!r}" for l, r in pairs)
        if not count:
            services.status(f"{label}: {names} – nichts zu ändern (schon gespiegelt)")
            return False
        services.history.push(MeshDeltaCommand(mesh=mesh, delta=delta, description=f"Mirror weights {names}"))
        services.record_selection_history(before, mesh_step=False, focus=False)
        note = f"; {unpaired} Punkte ohne Spiegel-Partner blieben" if unpaired else ""
        services.status(f"{label}: {names}, {count} Punkt{'e' if count != 1 else ''}{note} (Strg+Z nimmt es zurück)")
        return True

    def _falloff_gesture(self, label: str, key, origin) -> Optional[FalloffGesture]:
        """The `FalloffGesture` for the current bone on the selection, or None with the refusal posted (AD-041 §3.4: an
        empty selection is refused; a masked-out one too). Not yet in the slot."""
        services = self.services
        picked = self._weights_refusal(label)
        if picked is None:
            return None
        bone, mesh = picked
        selection = services.selection
        seeds = resolve_selection_vertices(mesh, selection, selection.mode)
        if not seeds:
            services.status(f"{label}: {SELECT_FIRST}")
            return None
        mask = services.mask_values(seeds)
        if mask and all(mask.get(v, 0.0) >= MASK_FULL for v in seeds):
            services.status(f"{label}: all selected points are masked (Ctrl+M unmasks)")
            return None
        try:
            return FalloffGesture(self, key, origin, bone, seeds)
        except SoftSymmetryRefusal as exc:
            services.status(f"{label}: refused - {exc}")
            return None

    def arm_falloff(self, key: str, origin) -> bool:
        services = self.services
        label = FILL_LABEL
        gesture = self._falloff_gesture(label, key, origin)
        if gesture is None:
            return False
        services.interaction.start(gesture)
        services.set_hovered(None)
        services.status(
            f"{label} ({len(gesture.seeds)} points) -> {self.bone_name(gesture.bone)!r}: mouse left/right = falloff width"
            f" ({gesture.start_percent:.0f} %), release {key.upper()} to commit, Esc cancels"
        )
        return True

    def _weight_gesture(self, label: str, key, origin) -> Optional[WeightGesture]:
        """The `WeightGesture` for the current bone on the selection (the Soft field if Soft is on), or None with the
        refusal posted. Not yet in the slot."""
        services = self.services
        picked = self._weights_refusal(label)
        if picked is None:
            return None
        bone, mesh = picked
        selection = services.selection
        seeds = resolve_selection_vertices(mesh, selection, selection.mode)
        mask = services.mask_values(seeds)
        if not seeds:
            services.status(f"{label}: select points first")
            return None
        if mask and all(mask.get(v, 0.0) >= MASK_FULL for v in seeds):
            services.status(f"{label}: all selected points are masked (Ctrl+M unmasks)")
            return None
        soft = services.soft_settings
        field = None
        if soft.enabled:
            try:
                field = self.soft_field(seeds, soft, plain=self._pair_partner(mesh, bone) is not None)
            except SoftSymmetryRefusal as exc:
                services.status(f"{label}: refused - {exc}")
                return None
        return WeightGesture(self, key, origin, bone, seeds, field)

    def arm_weight(self, key: str, origin) -> bool:
        services = self.services
        label = "Set weight"
        gesture = self._weight_gesture(label, key, origin)
        if gesture is None:
            return False
        services.interaction.start(gesture)
        services.set_hovered(None)
        soft_note = " (Soft: wheel = radius)" if gesture.field_weights is not None else ""
        services.status(
            f"{label} {self.bone_name(gesture.bone)!r}: {len(gesture.seeds)} points at {gesture.start:.2f}{soft_note} -"
            f" mouse left/right = value (Ctrl: steps of 0.1), release {key.upper()} to commit"
        )
        return True

    # -- picking and drawing ------------------------------------------------------------------------

    def posed_segments(self) -> list:
        """(BoneId, head, tail) per bone in its posed placement (world)."""
        rig = self.rig
        if rig is None:
            return []
        transforms = skin_transforms(rig, self.services.skin.provider.pose)  # the shown pose (a gaze-driven eye bone, AD-036)
        out = []
        for b in rig.bones:
            a = transforms.get(b.id)
            out.append((b.id, _affine_point(a, b.head), _affine_point(a, b.tail)))
        return out

    def pick_bone(self, x: float, y: float) -> bool:
        """A click in pose mode: the nearest bone whose projected head-tail segment is within `PICK_RADIUS_PX`
        becomes current. True = a bone was hit."""
        bone = self.bone_at(x, y)
        if bone is None:
            return False
        self.current = bone
        self.services.status(f"Current bone: {self.bone_name(bone)!r}")
        return True

    def bone_at(self, x: float, y: float) -> Optional[BoneId]:
        """The shown bone whose projected (posed) head-tail segment is nearest to the screen point and within
        `PICK_RADIUS_PX`, None if none is (pure; also the Weight Room's click on a bone line, AD-041 W-5)."""
        services = self.services
        camera = services.camera
        width, height = services.viewport_size
        best = None
        for bid, head, tail in self.posed_segments():
            if bid in self.hidden:
                continue
            a = camera.project_to_screen(head, width, height)
            b = camera.project_to_screen(tail, width, height)
            if a is None or b is None:
                continue
            dx, dy = b[0] - a[0], b[1] - a[1]
            length2 = dx * dx + dy * dy
            t = 0.0 if length2 == 0.0 else max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / length2))
            d = math.hypot(a[0] + t * dx - x, a[1] + t * dy - y)
            if d <= PICK_RADIUS_PX and (best is None or d < best[0]):
                best = (d, bid)
        return None if best is None else best[1]

    def gizmo_pivot(self):
        """The gizmo in pose mode: at the current bone's posed head (world)."""
        bone = self.current_bone
        if bone is None:
            return None
        for bid, head, _ in self.posed_segments():
            if bid == bone:
                return head
        return None

    def bone_items(self, camera, scale: float) -> list:
        """Line items in world space (§8.5): a line head -> tail per bone in its posed placement and a small cross at
        its head; the current bone highlighted; dimmed outside pose mode."""
        segments = self.posed_segments()
        chain = self.chain
        current = self.current_bone
        items = []
        for bid, head, tail in segments:
            if bid in self.hidden:
                continue
            color = COLOR_BONE_CURRENT if bid == current else COLOR_BONE
            if not self.pose_mode and chain is None:  # (a bone chain draws them at full strength)
                color = color[:3] + (BONE_DIM_ALPHA,)
            width = BONE_LINE_WIDTH_CURRENT if bid == current else BONE_LINE_WIDTH
            arm = _gizmo.gizmo_size(camera, head, scale) * BONE_CROSS_RATIO
            cross = []
            for _, d in _gizmo.WORLD_AXES:
                cross += [head[0] - d[0] * arm, head[1] - d[1] * arm, head[2] - d[2] * arm,
                          head[0] + d[0] * arm, head[1] + d[1] * arm, head[2] + d[2] * arm]
            items.append(_gizmo.DrawItem((*head, *tail), color, "lines", width))
            items.append(_gizmo.DrawItem(tuple(cross), color, "lines", BONE_LINE_WIDTH))
        if chain is not None:
            items += chain.items(camera, scale)  # the pending bone and the marker under the cursor
        return items

    def status_text(self) -> str | None:
        """The HUD's "Rig" row (§8.5; only with a rig): current bone · n bones · rest / posed · pose mode."""
        rig = self.rig
        if rig is None:
            return None
        n = len(rig.bones)
        current = self.current_bone
        parts = [repr(self.bone_name(current)) if current is not None else "no bone",
                 f"{n} bone{'s' if n != 1 else ''}", "posed" if self.posed() else "rest"]
        if self.pose_mode:
            parts.append("pose mode")
        if self.chain is not None:
            parts.append("bone chain")
        return " · ".join(parts)

    # -- the stage-7 policies (pure) ----------------------------------------------------------------

    def pose_mode_refusal(self, command: str, ctx: RunContext) -> Refusal | None:
        """(1) In pose mode only pose, rig and view-state commands run (§8.2)."""
        if not self.pose_mode or command in POSE_MODE_ALLOWS:
            return None
        return Refusal(POSE_MODE_REFUSAL)

    def posed_text(self, key) -> str | None:
        """(2) §7.1: the refusal text if `key` (a command or a method name) would change the positions or topology of
        a posed, bound edit mesh; None otherwise. Pure."""
        services = self.services
        if not self.posed() or not edits_positions_or_topology(key):
            return None
        if not self.bound(services.scene.mesh) and self.linked(services.scene.edit_object) is None:
            return None  # AD-036 §4.5: a linked edit object is refused like a bound one
        rest = self.key_text(commands.POSE_TOGGLE_REST)
        gaze = f" - Blick in Ruhe: {rest}" if self.gaze_posed() else ""  # AD-048 §13
        return f"{command_label(key)}: the mesh is posed ({rest} = rest pose){gaze}"

    def posed_refusal(self, command: str, ctx: RunContext) -> Refusal | None:
        if self.pose_mode and command in POSE_MODE_ALLOWS:
            return None  # W/E/R / the gizmo drag pose bones there
        if self.services.selection.mode is SelectionMode.OBJECT:
            return None  # object level (placement: policy 3; Delete removes objects)
        text = self.posed_text(command)
        return None if text is None else Refusal(text)

    def placement_refusal(self, command: str, ctx: RunContext) -> Refusal | None:
        """(3) §7.2: object W/E/R, Clear transform and a mirror partner's follow are refused for a bound object (mode
        `4`; reads the object selection, so only with `ctx.operands`)."""
        label = _PLACEMENT_LABELS.get(command)
        services = self.services
        if label is None or not ctx.operands or services.selection.mode is not SelectionMode.OBJECT:
            return None
        if self.pose_mode and command in POSE_MODE_ALLOWS:
            return None  # W/E/R pose the current bone there, not the selected objects (as `posed_refusal`)
        if self.rig is None:
            return None
        scene = services.scene
        for oid in sorted(services.selection.objects):
            obj = scene.objects.get(oid)
            if obj is None:
                continue
            candidates = [obj]
            pair = scene.mirror_pair_of(oid)
            if pair is not None and command != commands.CLEAR_TRANSFORM:
                partner = scene.objects.get(pair.other(oid))
                if partner is not None:
                    candidates.append(partner)
            for target in candidates:
                if self.bound(target.mesh):
                    return Refusal(f"{label}: {target.name!r} is locked while bound to the rig")
                linked = self.linked(target)
                if linked is not None and self.posed():
                    # AD-036 §4.5 (E3): a linked part moves at rest; in a pose it rides its bone
                    return Refusal(
                        f"{label}: {target.name!r} follows {self.bone_name(linked)!r} - the rig is posed"
                        f" ({self.key_text(commands.POSE_TOGGLE_REST)} = rest pose)"
                    )
        return None

