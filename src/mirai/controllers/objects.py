"""ObjectController (AD-027 §3.4): the scene's objects - add / import / export / delete, mirror pairs, Reference on / off,
Apply / Clear transform, per-object material and texture display (AD-024, AD-026), the objects' views (render entries,
highlight, cameras, pick caches), the edit-object switch (AD-021 M2-4, E-14), the object click and the object gesture
of mode `4` (`ObjectGesture`, a gesture kind) - and `can_run` stage 4, the object-mode refusal (AD-021 L-1).

Behaviour as it was inside `Application` (AD-027 M7 moves it, nothing else). The object gesture is a gesture kind:
it subclasses `gestures.GestureSession` and the controller gets the `GestureController` at construction (the axis
constraint, the one-shot commit) - the one dependency between controllers, one-way (AD-027 §7.1, M7). Everything an
edit-object switch moves outside the objects (mask, hidden set, region tints, Soft radius, the morph editing view) stays
with `Application`, which `services.follow_edit_object()` reaches.
"""

from __future__ import annotations

import dataclasses
import os
import time
from pathlib import Path
from typing import Callable

from core import (
    Mesh,
    MirrorPair,
    ObjectId,
    ObjectMaterial,
    ObjectState,
    ObjectTransform,
    SceneObject,
    Selection,
    SelectionMode,
)
from core.operations import MeshDeltaCommand, record_mesh_change
from core.rig import NO_FOLLOW
from core.scene import IDENTITY_TRANSFORM

from viewport.eye_pass import EyeDraw
from viewport.gl_render_store import DEFAULT_BASE_COLOR

from .. import bone_links, eye_gaze, jaw_controls, lid_controls, morph_drivers, object_space, sclera_map
from ..eye_object import (
    DEFAULT_EYE,
    cornea_triangles,
    eye_material,
    eye_transform,
    keep_relief_source as keep_relief_source_of,
    read_fit_sidecar,
    shape_changed,
    shell_mesh,
    with_changes,
)
from ..interaction import commands
from ..interaction.dial import PRECISION_GAIN, DialAngle
from ..interaction.tools.rotate import RotateTool
from ..interaction.tools.scale import ScaleTool
from ..interaction.tools.transform import _resolve_space
from ..morph_targets import morph_target_ids
from ..object_mirror import PLANES as MIRROR_PLANES, in_sync, mirror_mesh, mirror_placement, mirror_transform
from ..object_space import ObjectSpaceCamera
from ..scene_objects import (
    clean_name,
    free_object_name,
    REFERENCE_GHOST_ALPHA,
    AddObjectCommand,
    ApplyRefused,
    CompositeCommand,
    DeleteObjectsCommand,
    DeleteRefused,
    MirrorPairCommand,
    MirrorRefused,
    ObjectHiddenCommand,
    ObjectNameCommand,
    ObjectLookCommand,
    ObjectMaterialCommand,
    ObjectParentCommand,
    ObjectPivotCommand,
    ObjectStateCommand,
    ObjectTransformCommand,
    applied_symmetry_axis,
    apply_placement,
    check_pairable,
    describe_pair,
    editable_material,
    group_leaves,
    object_base_color,
    object_finish,
    out_of_sync_text,
    pair_existing_command,
    pair_names,
    plan_object_delete,
    resync_command,
    SELECTED_TINT,
    SELECTED_TINT_SHARE,
    selected_color,
    subtree_depth_first,
    unique_object_name,
    without_riders,
    ObjectEyeCommand,
    ObjectTextureCommand,
)
from ..viewport.look_controls import clamp_material_values, material_row
from ..skinning import is_posed, skin_transforms
from ..viewport.picking import pick_object
from ..viewport.picking_cache import PickCache
from .gestures import TRANSFORM_COMMANDS, GestureController, GestureSession, commit_hint, constraint_suffix
from .services import AppServices

#: AD-033 §14: the first part of the viewport key of a view twin (`ObjectController.view_twins`); the second is the
#: ObjectId of the object it repeats.
VIEW_TWIN = "morph_view"

#: AD-021 M2-2 (E-11): in mode `4` W/E/R arm the object gesture instead of a component tool; T (Extrude) stays
#: component work.
OBJECT_TRANSFORM_COMMANDS = frozenset({commands.MOVE, commands.ROTATE, commands.SCALE})

#: AD-021 M2-3 (L-3): the two explicit level conversions, mode `4` only. Labels for the status line (`PROVISIONAL`).
PLACEMENT_COMMANDS: dict[str, str] = {
    commands.APPLY_TRANSFORM: "Apply transform",
    commands.CLEAR_TRANSFORM: "Clear transform",
}

#: Outliner (Manu 2026-11-07, "ja, die Tasten sind ok"): in mode `4` the hide and group keys act on objects instead of
#: components - the same pattern as Delete. Key -> object command; every other component command stays refused.
OBJECT_MODE_ROUTES: dict[str, str] = {
    commands.HIDE_SELECTION: commands.HIDE_OBJECTS,
    commands.ISOLATE_SELECTION: commands.ISOLATE_OBJECTS,
    commands.SHOW_ALL: commands.SHOW_ALL_OBJECTS,
    commands.REGION_NEW: commands.GROUP_OBJECTS,
    commands.REGION_SELECT: commands.SELECT_OBJECT_GROUP,
    commands.REGION_REMOVE: commands.UNGROUP_OBJECTS,
}

#: AD-021 M1 (L-1: one gesture writes one level): commands that work on the edit object's components. In mode `4`
#: they are refused with a status line, except the object transforms; a Reference is locked (RF-4, Q-1). Undo/Redo,
#: display, Soft settings and constraints are state or history, not component work, and stay allowed.
COMPONENT_COMMANDS = frozenset(
    {
        *TRANSFORM_COMMANDS,
        commands.CONNECT,
        *commands.REMOVAL_COMMANDS,
        commands.COLLAPSE,
        commands.BORDER_SELECT,
        commands.CAP,
        commands.SYMMETRY_CYCLE,
        commands.RESYMMETRIZE,
        commands.SEAM_TO_PLANE,
        *commands.MASK_COMMANDS,
        *commands.HIDE_COMMANDS,
        *commands.POLYGROUP_COMMANDS,
        *commands.LOOP_COMMANDS,
        *commands.SELECTION_STEP_COMMANDS,
    }
)


def selection_state(selection: Selection) -> tuple[frozenset, ...]:
    return (
        frozenset(selection.vertices),
        frozenset(selection.edges),
        frozenset(selection.faces),
        frozenset(selection.objects),
    )


def objects_text(objects: list[SceneObject]) -> str:
    names = ", ".join(repr(obj.name) for obj in objects)
    return f"Object {names}" if len(objects) == 1 else f"Objects {names}"


def references_note(references: tuple[str, ...]) -> str:
    if not references:
        return ""
    names = ", ".join(repr(name) for name in references)
    return f" - Reference {names} stays (locked)"


def mirror_note(followers: list) -> str:
    if not followers:
        return ""
    names = ", ".join(f"{f.name!r} mirrors {d.name!r}" for f, _, d, _, _ in followers)
    return f" - {names}"


def _shifted(matrix, offset) -> list[float]:
    """A column-major 4x4 `matrix` moved by the world `offset` (None = as it is)."""
    out = list(matrix)
    if offset is not None:
        for i in range(3):
            out[12 + i] += offset[i]
    return out


class ObjectGesture(GestureSession):
    """A W/E/R gesture in mode `4` (AD-021 M2-2, E-11): the targets with their start transforms (Esc restores exactly
    these), the References of the selection that stay where they are, the selection snapshot for the mirror entry,
    and what the motion has accumulated so far. Every step recomputes each transform from its start, so nothing
    drifts inside one gesture. Mirror pairs (OBJECT_MIRROR_SYMMETRY_PROPOSAL §5.4): `followers` = (follower, its
    start, driver, driver's start, pair); the follower is F(driver) after every step - stateless."""

    def __init__(self, controller: "ObjectController", command: str, key: str, origin, targets, references,
                 followers) -> None:
        super().__init__(controller.gestures, command, key, (), origin)
        self._objects = controller
        self.targets: list[tuple[SceneObject, ObjectTransform]] = [(obj, obj.transform) for obj in targets]
        self.references: tuple[str, ...] = references
        self.selection_before = self.services.selection_snapshot()
        self.followers: list = followers
        self.axis: tuple[float, float, float] | None = None
        self.mask: tuple[float, float, float] | None = None
        self.move: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self.pixels = 0.0
        self.angle = 0.0  # Rotate: the total angle (rad), from the dial or the dx fallback
        self.dial: DialAngle | None = None

    @property
    def label(self) -> str:
        return f"Object {super().label}"

    def step(self, dx: float, dy: float) -> bool:
        """One motion. The first one fixes the constraint (sticky axis, read once as at `begin()`; Q-4: Scale is always
        uniform) and, for Rotate, the axis: the camera's view direction without a constraint, else the world axis or
        the plane's normal. Move: world delta on the camera plane through the first target's pivot, masked by the
        world constraint, `t' = t_start + Σdelta`. Rotate: `R' = Q(axis, angle)·R_start` about each object's own
        pivot (its world position `t + c` does not depend on R and s, so no translation is corrected). Scale:
        `s' = s_start·f`. The factors are the component tools' (`RotateTool`, `ScaleTool`)."""
        services = self.services
        camera = services.camera
        command = self.command
        if not self.begun:
            space = None if command == commands.SCALE else self._controller.axis_constraint
            self.space = space
            if command == commands.ROTATE:
                self.axis = camera.basis()[0] if space is None else _resolve_space(space, for_rotation=True)
            elif command == commands.MOVE and space is not None:
                self.mask = _resolve_space(space, for_rotation=False)
            self.begun = True
        if command == commands.MOVE:
            anchor = self.targets[0][0]
            width, height = services.viewport_size
            delta = camera.screen_delta_to_world(object_space.to_world(anchor, anchor.pivot), dx, dy, width, height)
            if self.mask is not None:
                delta = tuple(d * m for d, m in zip(delta, self.mask))
            self.move = tuple(self.move[i] + delta[i] for i in range(3))
        elif command == commands.ROTATE:
            self.pixels += dx
            self._rotate_angle(dx)
        else:
            self.pixels += dx + dy
        for obj, start in self.targets:
            obj.transform = self._transform_from(start)
        for follower, follower_start, driver, driver_start, pair in self.followers:
            follower.transform = (
                follower_start
                if driver.transform == driver_start
                else mirror_transform(driver.transform, pair.normal, pair.offset)
            )
        self._objects.placement_changed()
        return True

    def _rotate_angle(self, dx: float) -> None:
        """The Rotate angle: the dial about the first object's pivot when the pointer is known (as the mesh Rotate),
        else the dx fallback."""
        services = self.services
        width, height = (int(v) for v in services.viewport_size)
        shift = services.modifiers[0]
        if self.rotate_virtual is None:
            self.angle += RotateTool.RADIANS_PER_PIXEL * dx * (PRECISION_GAIN if shift else 1.0)
            return
        if self.dial is None:
            anchor = self.targets[0][0]
            pivot = object_space.to_world(anchor, anchor.pivot)
            self.dial = DialAngle(services.camera, pivot, self.axis, self.rotate_press, width, height)
        self.angle = self.dial.update(*self.rotate_virtual, width, height, shift, self.snap_held())

    def _transform_from(self, start: ObjectTransform) -> ObjectTransform:
        """The transform the running gesture gives an object that started at `start`; exactly `start` while the
        gesture has accumulated nothing."""
        command = self.command
        if command == commands.MOVE:
            if self.move == (0.0, 0.0, 0.0):
                return start
            translation = tuple(start.translation[i] + self.move[i] for i in range(3))
            return dataclasses.replace(start, translation=translation)
        if command == commands.ROTATE:
            angle = self.angle
            if angle == 0.0:
                return start
            turn = object_space.axis_angle_rotation(self.axis, angle)
            rotation = object_space.orthonormalize(object_space.matmul3(turn, start.rotation))
            return dataclasses.replace(start, rotation=rotation)
        factor = max(ScaleTool.MIN_SCALE, 1.0 + ScaleTool.SCALE_PER_PIXEL * self.pixels)
        if factor == 1.0:
            return start
        return dataclasses.replace(start, scale=start.scale * factor)

    def release(self) -> None:
        """One `ObjectTransformCommand` for every object that changed (Q-3: one Undo step; mirror entry with
        `mesh_step=False`), status line on the level (Q-6); a tap or a gesture that ends where it started records
        nothing."""
        services = self.services
        label, _, participle = TRANSFORM_COMMANDS[self.command]
        if not self.begun:
            services.status(f"Object {label}: no motion, nothing {participle}")
            return
        starts = self.targets + [(f, start) for f, start, _, _, _ in self.followers]
        changes = [(obj, start, obj.transform) for obj, start in starts if obj.transform != start]
        if not changes:
            services.status(f"Object {label}: no change")
            return
        objects = [obj for obj, _, _ in changes]
        services.history.push(ObjectTransformCommand(changes, f"Object {label.lower()}"))
        services.record_selection_history(self.selection_before, mesh_step=False)
        services.status(
            f"{objects_text(objects)}: {participle} (object level)"
            f"{constraint_suffix(self.space)}"
            f"{mirror_note(self.followers)}"
            f"{references_note(self.references)}"
        )

    def abort(self) -> None:
        """Esc: every target gets its start transform back - the same instance, exactly."""
        for obj, start in self.targets + [(f, start) for f, start, _, _, _ in self.followers]:
            obj.transform = start
        self._objects.placement_changed()


class ObjectController:
    """The objects of the scene and their views. `pick_caches` = the pick caches of the objects other than the edit
    object (mode `4` picking; the edit object shares the app's cache), `cameras` = one object-space camera per
    placed object (stable, so that a `PickCache` keyed on `id(camera)` keeps working), `highlight_key` = what the
    selection highlight in mode `4` was last drawn for, `reference_ghost` = all References drawn as Ghost (`Alt+D`;
    display state, kept across scene loads), `last_edit_switch_seconds` = how long the last Q-5 switch took."""

    def __init__(self, services: AppServices, gestures: GestureController) -> None:
        self.services = services
        self.gestures = gestures
        self.pick_caches: dict[ObjectId, PickCache] = {}
        self.highlight_key: tuple | None = None
        self.cameras: dict[ObjectId, ObjectSpaceCamera] = {}
        self.reference_ghost: bool = False
        #: Ctrl+C: the ids of the objects Ctrl+V copies (view state, no Undo step; an id that is gone is skipped)
        self.clipboard: tuple[ObjectId, ...] = ()
        self.last_edit_switch_seconds: float = 0.0
        #: Eye gaze (`mirai.eye_gaze`, view state): the point the drawn eyes look at (None = their own rotation) and
        #: the last point a moving mode resolved (the cursor left the viewport: the eyes keep it; `target` freezes it).
        self.gaze_drawn = None
        self.gaze_last = None
        #: Live eye preview (Eye LookDev phase 2, `preview_eye`): id -> (the spec it was made from, the previewed spec,
        #: its shell). Used only while the object's spec is still the one it was made from (an Undo or a commit ends it).
        self.eye_previews: dict[ObjectId, tuple] = {}
        #: AD-036 §5.2: the eye bones the gaze drives in the shown pose (BoneId -> the eye; {} at rest or without a
        #: gaze), set by `shown_pose`; and the call that re-derives the shown pose (wired to
        #: `SkeletonController.show_pose`; without a rig cluster: redraw only)
        self.gaze_driven: dict = {}
        #: AD-048 §3.2: per driven eye bone `(side°, height°)` of the turn the gaze gives it in the shown pose ({} while
        #: the gaze drives no bone), and the E6 gate (`gaze_poses`) the shown pose was built with (§21 R3: a link change
        #: without a pose step makes it stale, `MorphController.update_driven` re-derives the pose then)
        self.gaze_angles: dict = {}
        self.gaze_gate: bool = False
        self.refresh_pose: Callable[[], None] = self.sync_views
        #: AD-043 §4.4: the lid sliders' channels (`{lid BoneId: rotation}`; wired to `SkeletonController.lid_channels`)
        self.lid_channels: Callable[[], dict] = dict
        #: AD-048 part B (§9.2): the lid slider values (for the fade) and the lid controls as shown (a follow preview
        #: applied; wired to `SkeletonController.lid_values` / `lid_follow_controls`; None = the rig's), and the follow
        #: channels of the shown pose (`{lid BoneId: rotation}`, {} while no lid follows)
        self.lid_values: Callable[[], lid_controls.LidValues] = lambda: lid_controls.ZERO
        self.lid_follow_controls: Callable[[], tuple] | None = None
        self.lid_follow: dict = {}
        #: AD-044 §4.4: the jaw channels (`{jaw BoneId: BonePose}`; wired to `SkeletonController.jaw_channels`)
        self.jaw_channels: Callable[[], dict] = dict
        #: AD-053 §23.3: the head channel (wired to `SkeletonController.head_channels`)
        self.head_channels: Callable[[], dict] = dict
        self._shown_key: tuple | None = None
        self._shown_transforms: dict = {}
        self._drawn_cache: dict = {}  # ObjectId -> (transform, pivot, skin, drawn): the last composition per object
        #: the view twins' keys as the last `sync_views` drew them (AD-045 §3.5, `posed_twin_keys`)
        self.twin_keys_drawn: tuple = ()

    # -- AD-036: the drawn placement of a linked object -------------------------------------------------------

    def shown_transforms(self) -> dict:
        """The bones' world skin transforms of the shown pose (the skin stage's), cached per (rig, pose) value."""
        rig = self.services.scene.rig
        pose = self.services.skin.provider.pose
        key = self._shown_key
        if key is None or key[0] is not rig or key[1] is not pose:
            self._shown_key = (rig, pose)
            self._shown_transforms = skin_transforms(rig, pose)
        return self._shown_transforms

    def drawn_transform(self, obj: SceneObject) -> ObjectTransform:
        """AD-036 §4.2: the placement `obj` is seen with - `S_b ∘ T` while its bone moves, else its own `transform`
        (the same object). View consumers read this; document consumers keep `transform` (§4.3)."""
        if obj.bone is None:
            return obj.transform
        rig = self.services.scene.rig
        bone = bone_links.link_of(rig, obj)
        skin = None if bone is None else self.shown_transforms().get(bone)
        if skin is None:
            return obj.transform
        hit = self._drawn_cache.get(obj.id)
        if hit is not None and hit[0] is obj.transform and hit[1] == obj.pivot and hit[2] is skin:
            return hit[3]
        drawn = bone_links.follow(obj.transform, obj.pivot, skin)
        self._drawn_cache[obj.id] = (obj.transform, obj.pivot, skin, drawn)
        return drawn

    def placed(self, obj: SceneObject):
        """`obj` as drawn, for `object_space` (`to_world` / `to_object` read `transform` and `pivot`)."""
        drawn = self.drawn_transform(obj)
        return obj if drawn is obj.transform else bone_links.Placed(obj, drawn)

    def model_matrix(self, obj: SceneObject) -> list[float] | None:
        """The object -> world matrix it is drawn with (None = identity), the drawn placement included."""
        drawn = self.drawn_transform(obj)
        return None if object_space.is_identity(drawn) else object_space.placement_matrix(drawn, obj.pivot)

    def lid_transform(self, obj: SceneObject) -> ObjectTransform:
        """AD-036 §5.2: an eye's lid frame - its placement carried by its eye bone's parent (the head), never by its own
        turn; its placement itself when it follows no bone or the parent is at rest. AD-048 §11 (E9): turned by the upper
        lid's follow as composed (after the blink's fade), so the shading's lid edge stays on the following upper lid."""
        if obj.bone is None:
            return obj.transform
        rig = self.services.scene.rig
        transforms = self.shown_transforms()
        carried = bone_links.head_carried(obj, rig, transforms)
        if not self.lid_follow or rig is None:
            return carried
        bone = bone_links.link_of(rig, obj)
        control = None if bone is None else rig.lid_control(bone)
        channel = None if control is None or control.upper is None else self.lid_follow.get(control.upper)
        if channel is None:
            return carried
        parent = rig.bone(control.upper).parent
        turn = lid_controls.follow_turn(rig, control.upper, channel, None if parent is None else transforms.get(parent))
        return bone_links.follow(carried, obj.pivot, turn)

    def head_carried_eyes(self, transforms: dict | None = None) -> list:
        """The gaze eyes with their head-carried placements (the gaze pad's and the mouse plane's frame, §5.2)."""
        rig = self.services.scene.rig
        transforms = self.shown_transforms() if transforms is None else transforms
        out = []
        for obj in self.gaze_eyes():
            carried = bone_links.head_carried(obj, rig, transforms) if obj.bone is not None else obj.transform
            out.append(obj if carried is obj.transform else bone_links.Placed(obj, carried))
        return out

    def gaze_frame(self, transforms: dict | None = None):
        """`eye_gaze.gaze_frame` of the head-carried eyes (None without eyes)."""
        return eye_gaze.gaze_frame(self.head_carried_eyes(transforms))

    def shown_pose(self, pose: dict) -> dict:
        """The pose the skin stage and the links show, in a fixed order (AD-043 §4.4): the user's `pose` -> the head's
        turn (AD-053 §23.3) -> the gaze
        replaces the eye bones' channels (AD-036 §5.2, E2 "ja": in a pose the channel of every eye bone a drawn eye is
        linked to comes from the gaze while the gaze is on) -> the lid sliders compose onto the lid bones ("add",
        `lid_controls.shown_pose`) -> the jaw channels compose onto the jaw bones ("add" with the slide,
        `jaw_controls.shown_pose`, AD-044 §4.4). "In a pose" is AD-043 §5.1's / AD-044 §5's: the user's pose, a
        non-zero lid fraction or an open jaw. The user's pose itself is never written. AD-048 part B (§9.2, §23 R1):
        between the gaze and the sliders the lids follow the gaze up / down - `L_slider ∘ L_follow ∘ L_user`."""
        lids = self.lid_channels()
        jaw = self.jaw_channels()
        pose = jaw_controls.shown_pose(pose, self.head_channels())  # first: the gaze starts at the carried eyes
        gazed = self._gaze_pose(pose, bool(lids) or bool(jaw))
        shown = lid_controls.shown_pose(lid_controls.shown_pose(gazed, self._follow_channels()), lids)
        return jaw_controls.shown_pose(shown, jaw)

    def _lid_controls_shown(self) -> tuple:
        if self.lid_follow_controls is not None:
            return self.lid_follow_controls()
        rig = self.services.scene.rig
        return () if rig is None else rig.lid_controls

    def _follow_channels(self) -> dict:
        """AD-048 §9.2: the follow channels of the lids whose eye bone the gaze drives now (the heights `_gaze_pose`
        just computed); kept as `lid_follow` for the lid frame (§11)."""
        self.lid_follow = {}
        if not self.gaze_angles:
            return self.lid_follow
        heights = {bone: angles[1] for bone, angles in self.gaze_angles.items()}
        axes = {bone: eye_gaze.lift_axis(eye) for bone, eye in self.gaze_driven.items()}
        self.lid_follow = lid_controls.follow_channels(self.services.scene.rig, self._lid_controls_shown(),
                                                       self.lid_values(), heights, axes)
        return self.lid_follow

    def _gaze_pose(self, pose: dict, lids_posed: bool) -> dict:
        scene = self.services.scene
        rig = scene.rig
        self.gaze_driven = {}
        self.gaze_angles = {}
        # AD-048 E6 (§8.2 Z): a „Fester Punkt“ gaze that something follows is a pose of its own
        self.gaze_gate = gaze_posed = self.gaze_poses()
        if self.services.display.eye_gaze.mode == "rest" or not (lids_posed or gaze_posed or is_posed(rig, pose)):
            return pose
        driven = bone_links.gaze_bones(rig, self.gaze_eyes())
        if not driven:
            return pose
        user = skin_transforms(rig, pose)
        frame = self.gaze_frame(user)
        target = self.gaze_target(frame)
        if target is None:
            return pose
        shown = dict(pose)
        angles = {}
        placed = {}
        for bone, eye in driven.items():
            parent = rig.bone(bone).parent
            skin = None if parent is None else user.get(parent)
            channel = bone_links.gaze_channel(eye, rig, bone, skin, target)
            if channel.is_identity:
                shown.pop(bone, None)
            else:
                shown[bone] = channel
            # §3.2: the same head-carried eye and target as the channel, so the angle is the one the bone shows
            placed[bone] = eye if skin is None else bone_links.Placed(eye, bone_links.follow(eye.transform, eye.pivot, skin))
        sides, _ = self._eye_sides(placed, frame, len(self.gaze_eyes()))
        for bone, carried in placed.items():
            angles[bone] = eye_gaze.eye_angles(carried, target, sides.get(bone, 0.0))
        self.gaze_driven = driven
        self.gaze_angles = angles
        return shown

    def _eye_sides(self, carried: dict, frame, eyes: int) -> tuple[dict, frozenset]:
        """AD-048 §4.2 (addendum 2026-12-17): per eye bone (`carried`: bone -> its head-carried eye) the temporal sign
        `eye_gaze.eye_side` - the geometry with two or more gaze `eyes`, else the bone name's side token - and the bones
        whose name contradicts the geometry. Bones with no known side are left out of the sides."""
        rig = self.services.scene.rig
        sides, conflicts = {}, set()
        for bone, eye in carried.items():
            named = lid_controls.name_side_sign(rig, bone)
            sign = eye_gaze.eye_side(frame, eye, named, eyes)
            if sign:
                sides[bone] = sign
            if eye_gaze.side_conflict(frame, eye, named, eyes):
                conflicts.add(bone)
        return sides, frozenset(conflicts)

    def gaze_source(self, with_angles: bool = True) -> morph_drivers.GazeAngles:
        """AD-048 §3.2 / §4.2: the gaze as a morph source now - the eye bones a drawn eye follows, the temporal sign of
        each (`sides`), and (`with_angles`) the per-eye angles of the shown pose."""
        rig = self.services.scene.rig
        eyes = self.gaze_eyes()
        placed = self.head_carried_eyes()
        carried: dict = {}
        for eye, drawn in zip(eyes, placed):
            bone = bone_links.link_of(rig, eye)
            if bone is not None and bone not in carried:
                carried[bone] = drawn
        sides, conflicts = self._eye_sides(carried, eye_gaze.gaze_frame(placed), len(eyes))
        angles = {b: a for b, a in self.gaze_angles.items() if b in carried} if with_angles else {}
        return morph_drivers.GazeAngles(frozenset(carried), sides, angles, conflicts)

    def gaze_side_conflicts(self) -> list[str]:
        """The names of the eye bones whose side token contradicts where the eye sits (two or more eyes), for the eye panel."""
        rig = self.services.scene.rig
        if rig is None:
            return []
        return sorted(rig.bone(b).name for b in self.gaze_source(with_angles=False).conflicts)

    def gaze_followers(self) -> int:
        """AD-048 §8.2 / §13: how many morph targets in the scene follow a live gaze source (a gaze kind whose eye
        bone a drawn eye follows; Schläfe / Nase of an eye with a known side). The following lids are `gaze_lid_followers`."""
        scene = self.services.scene
        rig = scene.rig
        if rig is None:
            return 0
        source = None
        count = 0
        for obj in scene.objects.values():
            mesh = obj.mesh
            for lid in morph_target_ids(mesh):
                driver = mesh.point_layer_info(lid).driver
                if driver is None or not morph_drivers.has_kind(driver, morph_drivers.GAZE_DRIVER_KINDS):
                    continue
                if source is None:
                    source = self.gaze_source(with_angles=False)
                if morph_drivers.dead_reason(driver, rig, source, mesh) is None:
                    count += 1
        return count

    def gaze_lid_followers(self) -> int:
        """AD-048 §23 R6: how many lids follow the gaze - a non-zero follow on a lid of a control whose eye bone a drawn
        eye follows (the controls as shown: a panel preview counts while it is dragged)."""
        controls = self._lid_controls_shown()
        if not controls:
            return 0
        bones = bone_links.gaze_bones(self.services.scene.rig, self.gaze_eyes())
        return sum(1 for c in controls if c.eye in bones
                   for bone, follow in ((c.upper, c.upper_follow), (c.lower, c.lower_follow))
                   if bone is not None and follow != NO_FOLLOW)

    def gaze_poses(self) -> bool:
        """AD-048 E6 (§8.2 Z): the gaze counts as a pose - mode „target“ (the pad, an animated gaze) with a point, and
        a live gaze follower in the scene: a gaze-driven target or a following lid (§23 R6). „Camera“ / „mouse“ never
        on their own (AD-036 E2 as before)."""
        gaze = self.services.display.eye_gaze
        return (gaze.mode == "target" and gaze.target is not None
                and (self.gaze_lid_followers() > 0 or self.gaze_followers() > 0))

    def gaze_changed(self) -> None:
        """The gaze's mode, focus or target changed: re-derive the shown pose (in a pose the gaze drives the eye bones)
        and redraw."""
        self.refresh_pose()

    # -- adding, importing, exporting, deleting (AD-021 M1, Track A1/A2) -----------------------------

    def add_reference(self, mesh: Mesh, name: str, texture: str | None) -> SceneObject:
        """A built mesh as a new Reference (A-1, Q-10): one Undo step; the camera stays (Q-9); edit object, selection
        and the edit object's mesh are untouched."""
        services = self.services
        before = services.selection_snapshot()
        obj = services.scene.add_object(mesh, name=name, state=ObjectState.REFERENCE, texture=texture)
        services.history.push(AddObjectCommand(services.scene, obj))
        services.record_selection_history(before, mesh_step=False)
        self.sync_views()
        services.status(f"Added {obj.name!r} as Reference")
        return obj

    def refused_during_interaction(self, label: str) -> bool:
        """True (status posted) while an interaction holds the keys."""
        owner = self.services.interaction_owner
        if owner is None:
            return False
        self.services.status(f"{label}: not while the {owner} interaction runs")
        return True

    def layer_refused(self, key, meshes) -> bool:
        """AD-025 §4.4 at an operation's own site: True and the text posted when refused."""
        text = self.services.layer_refusal(key, meshes)
        if text is None:
            return False
        self.services.status(text)
        return True

    def add_mesh_object(self, build: Callable[[], Mesh], name: str, label: str) -> SceneObject | None:
        """A new editable object (Add Mesh, Import OBJ): mode `4`, the new object is the only object selection, the
        components are cleared, the edit object stays. One Undo step."""
        if self.refused_during_interaction(label):
            return None
        if self.layer_refused("add_primitive", ()):
            return None
        services = self.services
        mesh = build()
        scene, selection = services.scene, services.selection
        before = services.selection_snapshot()
        obj = scene.add_object(mesh, name=name)
        services.history.push(AddObjectCommand(scene, obj))
        selection.mode = SelectionMode.OBJECT
        selection.clear()
        selection.objects = {obj.id}
        selection.hovered = None
        services.record_selection_history(before, mesh_step=False)
        services.viewport.on_selection_changed()
        services.soft_preview_refresh()
        self.sync_views()
        services.refresh_hover()
        services.status(f"Added {obj.name!r} - selected (Object mode); W/E/R place it, 1/2/3 edit it")
        return obj

    # -- eyes (AD-033) --------------------------------------------------------------------------------------------

    def add_eye(self, name: str) -> SceneObject | None:
        """A new eye (AD-033 §4): the default eye values, its generated shell, 2.4 units across (Q-E6: 1 unit = 1 cm),
        at the origin looking down +Z. Like `add_mesh_object`: mode `4`, the eye is the object selection, the edit
        object stays (an eye never becomes the edit object, Q-E5). One Undo step."""
        label = "Add eye"
        if self.refused_during_interaction(label) or self.layer_refused("add_primitive", ()):
            return None
        services = self.services
        scene, selection = services.scene, services.selection
        before = services.selection_snapshot()
        obj = scene.add_object(shell_mesh(DEFAULT_EYE), name=name)
        obj.eye = DEFAULT_EYE
        obj.transform = eye_transform()
        obj.material = eye_material()
        services.history.push(AddObjectCommand(scene, obj))
        selection.mode = SelectionMode.OBJECT
        selection.clear()
        selection.objects = {obj.id}
        selection.hovered = None
        services.record_selection_history(before, mesh_step=False)
        services.viewport.on_selection_changed()
        services.soft_preview_refresh()
        self.sync_views()
        services.refresh_hover()
        services.status(f"Added eye {obj.name!r} - selected (Object mode); W/E/R place it")
        return obj

    def eye_targets(self, label: str) -> list[SceneObject] | None:
        """The selected eyes (mode `4`; a selected group stands for its members). None (refusal posted) while an
        interaction owns the keys or no eye is selected."""
        services = self.services
        owner = services.interaction_owner
        if owner is not None or services.drag_select is not None:
            services.status(f"{label}: not while the {owner or 'selection'} interaction runs")
            return None
        eyes = [obj for obj in group_leaves(services.scene, services.selection.objects) if obj.eye is not None]
        if services.selection.mode is not SelectionMode.OBJECT or not eyes:
            services.status(f"{label}: select an eye first (press 4 and click it)")
            return None
        return eyes

    def set_eye(self, label: str = "Eye", keep_relief_source: bool = False, **changes) -> bool:
        """Set any `EyeSpec` values on every selected eye; one Undo step. A change of the anatomy that shapes the shell
        (`eye_object.SHAPE_FIELDS`) rebuilds the shell. An invalid combination is refused with the reason (status line)
        and nothing changes. True = an eye changed. `keep_relief_source` (presets, "Iris zurücksetzen"; phase 5): each
        eye keeps its relief's height source, which belongs to its iris image (`eye_object.keep_relief_source`)."""
        had_preview = bool(self.eye_previews)
        self.eye_previews.clear()  # a commit (or its refusal) ends the live preview
        eyes = self.eye_targets(label)
        if eyes is None:
            if had_preview:
                self.sync_views()
            return False
        services = self.services
        planned = []
        for obj in eyes:
            try:
                after = with_changes(obj.eye, **changes)
                if keep_relief_source:
                    after = keep_relief_source_of(obj.eye, after)
            except ValueError as exc:
                services.status(f"{label}: {exc}")
                if had_preview:
                    self.sync_views()
                return False
            if after == obj.eye:
                continue
            mesh_after = shell_mesh(after) if shape_changed(obj.eye, after) else obj.mesh
            planned.append((obj, obj.eye, after, obj.mesh, mesh_after))
        if not planned:
            services.status(f"{label}: unchanged")
            if had_preview:
                self.sync_views()
            return False
        before = services.selection_snapshot()
        for obj, _, after, _, mesh_after in planned:
            obj.eye, obj.mesh = after, mesh_after
        names = ", ".join(repr(obj.name) for obj, *_ in planned)
        services.history.push(ObjectEyeCommand(planned, f"{label} {names}"))
        rebuilt = frozenset(obj.id for obj, _, _, mesh_before, mesh_after in planned if mesh_before is not mesh_after)
        services.record_selection_history(before, mesh_step=False, object_meshes=rebuilt)
        self.meshes_changed(rebuilt)
        self.sync_views()
        services.status(f"{label}: {names}")
        return True

    def preview_eye(self, **changes) -> bool:
        """Draw the selected eyes with `changes` applied (`Application.preview_eye`); no document change, no Undo.
        Without values: end the preview. True = the drawing changed."""
        if not changes:
            if not self.eye_previews:
                return False
            self.eye_previews.clear()
            self.sync_views()
            return True
        services = self.services
        if services.selection.mode is not SelectionMode.OBJECT:
            return False
        eyes = [obj for obj in group_leaves(services.scene, services.selection.objects) if obj.eye is not None]
        if not eyes:
            return False
        previews = {}
        for obj in eyes:
            try:
                after = with_changes(obj.eye, **changes)
            except ValueError as exc:
                services.status(f"Eye preview: {exc}")
                return False
            old = self.eye_previews.get(obj.id)
            if old is not None and old[0] == obj.eye and old[1] == after:
                previews[obj.id] = old
                continue
            if not shape_changed(obj.eye, after):
                mesh = obj.mesh
            elif old is not None and old[0] == obj.eye and not shape_changed(old[1], after):
                mesh = old[2]
            else:
                mesh = shell_mesh(after)
            previews[obj.id] = (obj.eye, after, mesh)
        if previews == self.eye_previews:
            return False
        self.eye_previews = previews
        self.sync_views()
        return True

    def set_eye_iris_image(self, path: Path | None) -> bool:
        """The iris image of every selected eye (its texture, AD-026) and the radial fit from a same-name JSON beside it
        (`eye_object.read_fit_sidecar`; none = planar), one Undo step. An unreadable or invalid JSON is refused with the
        reason. None removes the image. True = something changed."""
        label = "Iris image"
        eyes = self.eye_targets(label)
        if eyes is None:
            return False
        services = self.services
        texture = None if path is None else os.path.abspath(path)
        if path is not None and not path.is_file():
            services.status(f"{label}: {path} not found")
            return False
        fit, note = (None, "") if path is None else read_fit_sidecar(path)
        if note:
            services.status(f"{label}: {note}")
            return False
        fit_values = dict(fit_pupil=None, fit_limbus=None, hold_outer_color=False) if fit is None else fit
        if not self.apply_iris_image(eyes, texture, fit_values, label):
            return False
        fit_text = "planar" if fit is None else f"fit pupil {fit['fit_pupil']:g} / iris edge {fit['fit_limbus']:g}"
        services.status(f"{label}: {'removed' if texture is None else Path(texture).name} ({fit_text})")
        return True

    def set_eye_sclera_image(self, path: Path | None) -> bool:
        """AD-035 M1: the sclera's colour map of every selected eye (`EyeSpec.sclera_texture`, an absolute path), one
        Undo step (`set_eye`: assign, replace and remove alike). A missing file, an unknown format or one larger than
        `sclera_map.MAX_SIZE` is refused with the reason and nothing changes. None removes the map. The iris image, its
        fit and the look are not touched. True = an eye changed."""
        label = "Sclera image"
        services = self.services
        note = ""
        if path is not None:
            if not path.is_file():
                services.status(f"{label}: {path} not found")
                return False
            result = sclera_map.check(path)
            if not result.usable:
                services.status(f"{label}: {path.name}: {result.problem}")
                return False
            note = f" ({result.note})" if result.note else ""
        if not self.set_eye(label, sclera_texture=None if path is None else os.path.abspath(path)):
            return False
        services.status(f"{label}: {'removed, base colour' if path is None else path.name}{note}")
        return True

    def apply_iris_image(self, eyes, texture: str | None, changes: dict, label: str) -> bool:
        """`texture` and the eye values `changes` (the fit, phase 5 also the relief's height source) on `eyes` as one Undo
        step. False (status line) when nothing changes or a value is refused."""
        services = self.services
        planned, textures = [], []
        for obj in eyes:
            try:
                after = with_changes(obj.eye, **changes)
            except ValueError as exc:
                services.status(f"{label}: {exc}")
                return False
            if after != obj.eye:
                planned.append((obj, obj.eye, after, obj.mesh, obj.mesh))
            if obj.texture != texture:
                textures.append(ObjectTextureCommand(obj, obj.texture, texture, label))
        if not planned and not textures:
            services.status(f"{label}: unchanged")
            return False
        before = services.selection_snapshot()
        steps = []
        if planned:
            for obj, _, after, _, _ in planned:
                obj.eye = after
            steps.append(ObjectEyeCommand(planned, label))
        for command in textures:
            command.obj.texture = command.after
            steps.append(command)
        services.history.push(steps[0] if len(steps) == 1 else CompositeCommand(steps, label))
        services.record_selection_history(before, mesh_step=False)
        self.sync_views()
        return True

    def export_obj(self, path: str | Path) -> bool:
        """The edit object in world space (object transform applied), one `o` record. True = written."""
        from ..obj_export import mesh_to_obj

        if self.refused_during_interaction("Export OBJ"):
            return False
        services = self.services
        obj = services.document_object  # the rest shape of the base, never the editing view
        path = Path(path)
        text = mesh_to_obj(obj.mesh, obj.name, lambda p: object_space.to_world(obj, p))
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
        services.status(f"Exported OBJ: {path}")
        return True

    def delete_selected(self) -> bool:
        """`Delete` in mode `4` (Track A2): remove the selected objects - **not** points/edges/faces (the component
        Delete is unchanged). One Undo step (`DeleteObjectsCommand` + one mirror entry) however many objects; the same
        instances come back on Undo with their ids, and Undo restores the selection and the edit object of before.
        Deleting the edit object hands the edit role to a surviving Normal object (`plan_object_delete`); the last
        object, or leaving only References, is refused with a status line - the scene has no empty state."""
        label = "Delete object"
        if self.refused_during_interaction(label):
            return False
        services = self.services
        scene, selection = services.scene, services.selection
        # A group takes its members with it (Outliner 2026-11-07); members first so `Scene.remove_object` never meets
        # a group that still has members, and Undo brings the same instances back.
        selected = [obj.id for obj in subtree_depth_first(scene, without_riders(scene, selection.objects))]
        if not selected:
            services.status(f"{label}: no object selected - click one first")
            return False
        try:
            doomed, edit_after = plan_object_delete(scene, selected)
        except DeleteRefused as exc:
            services.status(f"{label}: {exc}")
            return False
        doomed.sort(key=lambda obj: -len(scene.ancestors_of(obj.id)))
        before = services.selection_snapshot()
        edit_before = scene.edit_object_id
        edit_changed = edit_after != edit_before
        # Mirror pairs (proposal §5.5): a pair with a deleted object is broken in the same Undo step - first, so
        # the scene never holds a pair to a missing object; Undo restores both.
        doomed_ids = {obj.id for obj in doomed}
        broken = [pair for pair in scene.mirror_pairs if pair.a in doomed_ids or pair.b in doomed_ids]
        pair_notes = []
        for pair in broken:
            survivors = [scene.objects[oid] for oid in (pair.a, pair.b) if oid not in doomed_ids]
            if survivors:
                pair_notes.append(f"mirror pair with {survivors[0].name!r} broken")
            else:
                pair_notes.append(f"mirror pair {pair_names(scene, pair)} removed")
            scene.remove_mirror_pair(pair)
        scene.edit_object_id = edit_after
        for obj in doomed:
            scene.remove_object(obj.id)
        delete = DeleteObjectsCommand(scene, doomed, edit_before, edit_after)
        if broken:
            delete = CompositeCommand(
                [MirrorPairCommand(scene, pair, create=False) for pair in broken] + [delete],
                delete.description,
            )
        services.history.push(delete)
        selection.objects -= {obj.id for obj in doomed}
        if edit_changed:
            selection.clear()  # component ids belong to the deleted edit object's mesh
        selection.hovered = None
        services.record_selection_history(before, mesh_step=edit_changed)
        if edit_changed:
            services.follow_edit_object()
        else:
            self.sync_views()
        services.soft_preview_refresh()
        services.refresh_hover()
        names = ", ".join(repr(obj.name) for obj in doomed)
        text = f"Deleted {names}"
        for note in pair_notes:
            text += f" - {note}"
        if edit_changed:
            text += f" - now editing {scene.edit_object.name!r}"
        services.status(text)
        return True

    # -- Mirror pairs (OBJECT_MIRROR_SYMMETRY_PROPOSAL §5, 2026-10-23, `PROVISIONAL`) ----------------
    #
    # Window-level commands (the Shift+M menu, `src/scene_menu.py`), mode `4` only. Each is one Undo step built from
    # the existing commands; pair state changes only through `MirrorPairCommand`. Planes: X = 0 / Y = 0 / Z = 0
    # (`object_mirror.PLANES`, proposal §9 decision 7 default).

    def _mirror_selection(self, label: str) -> list[SceneObject] | None:
        if self.refused_during_interaction(label):
            return None
        services = self.services
        if services.selection.mode is not SelectionMode.OBJECT:
            services.status(f"{label}: works on objects - press 4 and select them")
            return None
        scene = services.scene
        selected = [scene.objects[oid] for oid in sorted(services.selection.objects) if oid in scene.objects]
        if not selected:
            services.status(f"{label}: no object selected - click one first")
            return None
        return selected

    def _selected_pairs(self, selected: list[SceneObject]) -> list[MirrorPair]:
        pairs: list[MirrorPair] = []
        for obj in selected:
            pair = self.services.scene.mirror_pair_of(obj.id)
            if pair is not None and pair not in pairs:
                pairs.append(pair)
        return pairs

    def mirror_copy(self, axis: str = "X") -> SceneObject | None:
        """Mirror copy (proposal §5.5): a new Normal object B with the selected object's mesh reflected across the
        world plane (`object_mirror.mirror_mesh`: positions `H p`, winding reversed, no symmetry definition) at
        `F(A)`, paired with A. One Undo step (`AddObjectCommand` + `MirrorPairCommand`); B becomes the object
        selection (`PROVISIONAL`), named by `unique_object_name`. Refused (status line, None) without exactly one
        selected object, for a Reference or an object already in a pair."""
        label = "Mirror copy"
        normal, offset = MIRROR_PLANES[axis]
        selected = self._mirror_selection(label)
        if selected is None:
            return None
        services = self.services
        if len(selected) != 1:
            services.status(f"{label}: select one object ({len(selected)} are selected)")
            return None
        scene, selection = services.scene, services.selection
        source = selected[0]
        if self.layer_refused("mirror_copy", [source.mesh]):
            return None
        try:
            check_pairable(scene, [source])
        except MirrorRefused as exc:
            services.status(f"{label}: {exc}")
            return None
        if source.eye is not None and normal[2] != 0.0:
            services.status(f"{label}: {source.name!r} is an eye - mirrored front to back it would look backwards")
            return None
        before = services.selection_snapshot()
        # AD-033: an eye's copy gets a fresh shell (rotationally symmetric about the eye's axis, so the mirrored
        # placement alone mirrors it for the X / Y planes) and the source's eye values.
        mesh = mirror_mesh(source.mesh, normal) if source.eye is None else shell_mesh(source.eye)
        obj = scene.add_object(mesh, name=unique_object_name(scene, source.name))
        obj.eye = source.eye
        obj.transform, obj.pivot = mirror_placement(source, normal, offset)
        obj.material = source.material  # AD-024 Q-M2: the copy keeps the source's material
        obj.texture = source.texture  # AD-026: and its texture (the UVs come with the mesh)
        obj.paint = source.paint  # AD-037: and its paint, with the current pixels
        obj.look = source.look  # AD-038 §18: and its LookDev material
        obj.look_regions = source.look_regions  # AD-039 §9: and its region materials (by name)
        self.services.paint.copy_object(source, obj)
        # AD-036 §4.4: the copy keeps the link only for a bone on the mirror plane (the AD-028 §8.4 seam rule)
        link_note = ""
        if source.bone is not None:
            rig = scene.rig
            if rig is not None and rig.has_bone(source.bone) and bone_links.bone_on_plane(rig.bone(source.bone), normal, offset):
                obj.bone = source.bone
            else:
                link_note = " - it follows no bone: its mirror bone is needed (not yet), link it by hand"
        add = AddObjectCommand(scene, obj)
        pair = MirrorPair(source.id, obj.id, normal=normal, offset=offset)
        scene.add_mirror_pair(pair)
        services.history.push(
            CompositeCommand([add, MirrorPairCommand(scene, pair, create=True)], f"Mirror copy {source.name!r}")
        )
        selection.objects = {obj.id}
        selection.hovered = None
        services.record_selection_history(before, mesh_step=False)
        if services.viewport is not None:
            services.viewport.on_selection_changed()
        self.sync_views()
        services.refresh_hover()
        services.status(
            f"Mirror copy: {describe_pair(scene, pair)} - paired: moving either moves both mirrored;"
            f" the meshes stay independent{link_note}"
        )
        return obj

    def pair_selected(self, axis: str = "X") -> bool:
        """Pair two selected objects (proposal §5.5): the lower ObjectId drives and stays, the other is placed at
        `F(driver)` (transform, scale and pivot - announced), then the pair. One Undo step. The meshes are not
        inspected. Refused unless exactly two objects are selected, for a Reference or an object already in a pair."""
        label = "Mirror pair"
        normal, offset = MIRROR_PLANES[axis]
        selected = self._mirror_selection(label)
        if selected is None:
            return False
        services = self.services
        if len(selected) != 2:
            services.status(
                f"{label}: select exactly two objects ({len(selected)} are selected) - the first created"
                " stays, the other is placed at its mirror"
            )
            return False
        driver, follower = selected
        if normal[2] != 0.0 and (driver.eye is not None or follower.eye is not None):
            services.status(f"{label}: an eye mirrored front to back would look backwards - pair across X or Y")
            return False
        before = services.selection_snapshot()
        try:
            command = pair_existing_command(services.scene, driver, follower, normal, offset)
        except MirrorRefused as exc:
            services.status(f"{label}: {exc}")
            return False
        services.history.push(command)
        services.record_selection_history(before, mesh_step=False)
        self.placement_changed()
        pair = services.scene.mirror_pair_of(driver.id)
        services.status(
            f"{label}: {follower.name!r} is placed at the mirror of {driver.name!r}"
            f" - paired {describe_pair(services.scene, pair)}"
        )
        return True

    def break_mirror_pairs(self) -> bool:
        """Break the pairs of the selected objects (proposal §5.5): both objects stay exactly where they are; one Undo
        step however many pairs."""
        label = "Break pair"
        selected = self._mirror_selection(label)
        if selected is None:
            return False
        services = self.services
        pairs = self._selected_pairs(selected)
        if not pairs:
            services.status(f"{label}: no selected object is in a mirror pair")
            return False
        scene = services.scene
        names = ", ".join(pair_names(scene, pair) for pair in pairs)
        before = services.selection_snapshot()
        parts = []
        for pair in pairs:
            scene.remove_mirror_pair(pair)
            parts.append(MirrorPairCommand(scene, pair, create=False))
        services.history.push(parts[0] if len(parts) == 1 else CompositeCommand(parts, "Break mirror pairs"))
        services.record_selection_history(before, mesh_step=False)
        services.status(f"Mirror pair {names} broken - both stay where they are")
        return True

    def resync_mirror_pairs(self) -> bool:
        """Re-sync the pairs of the selected objects (proposal §5.7): B is placed at `F(A)` again (`pair.a` = the
        driver at creation). One Undo step; nothing for a pair in sync; refused, before anything changes, when a B to
        move is a Reference."""
        label = "Re-sync"
        selected = self._mirror_selection(label)
        if selected is None:
            return False
        services = self.services
        pairs = self._selected_pairs(selected)
        if not pairs:
            services.status(f"{label}: no selected object is in a mirror pair")
            return False
        scene = services.scene
        todo = [p for p in pairs if not in_sync(scene.objects[p.a], scene.objects[p.b], p)]
        if not todo:
            names = ", ".join(pair_names(scene, pair) for pair in pairs)
            services.status(f"{label}: mirror pair {names} is in sync - nothing to do")
            return False
        for pair in todo:
            b = scene.objects[pair.b]
            if b.state is ObjectState.REFERENCE:
                services.status(
                    f"{label}: {b.name!r} (mirror partner of {scene.objects[pair.a].name!r}) is a Reference - locked"
                )
                return False
        before = services.selection_snapshot()
        parts = [resync_command(scene, pair) for pair in todo]
        services.history.push(parts[0] if len(parts) == 1 else CompositeCommand(parts, "Re-sync mirror pairs"))
        services.record_selection_history(before, mesh_step=False)
        self.placement_changed()
        moved = ", ".join(repr(scene.objects[pair.b].name) for pair in todo)
        services.status(f"{label}: {moved} placed at the mirror of its partner again")
        return True

    def _mirror_followers(self, label: str, targets: list[SceneObject]) -> tuple[list[SceneObject], list] | None:
        """The object gesture's drivers and followers (proposal §5.4): a pair is one unit - the partner of a driven
        object follows; with both selected the lower ObjectId drives. None (refusal posted) when a partner is a
        Reference (locked) or a pair is out of sync."""
        services = self.services
        scene = services.scene
        ids = {obj.id for obj in targets}
        drivers: list[SceneObject] = []
        followers: list = []
        for obj in targets:
            pair = scene.mirror_pair_of(obj.id)
            if pair is None:
                drivers.append(obj)
                continue
            partner = scene.objects[pair.other(obj.id)]
            if partner.id in ids and partner.id < obj.id:
                continue  # the partner drives this one
            if partner.state is ObjectState.REFERENCE:
                services.status(f"{label}: {partner.name!r} (mirror partner of {obj.name!r}) is a Reference - locked")
                return None
            if not in_sync(scene.objects[pair.a], scene.objects[pair.b], pair):
                services.status(f"{label}: {out_of_sync_text(scene, pair)}")
                return None
            drivers.append(obj)
            followers.append((partner, partner.transform, obj, obj.transform, pair))
        return drivers, followers

    # -- Outliner commands (Manu 2026-11-07, `PROVISIONAL`): hide, duplicate, group --------------------------------
    #
    # Mode `4`, the object selection; each is one Undo step. A selected group stands for its members. The edit object
    # (and the groups it hangs in) is never hidden - it is the object `1/2/3` work on and the viewport draws it
    # itself. No default keys yet (Manu decides); `management_command` is the one entry.

    def management_command(self, command: str) -> bool:
        return {
            commands.HIDE_OBJECTS: self.hide_selected,
            commands.ISOLATE_OBJECTS: self.isolate_selected,
            commands.SHOW_ALL_OBJECTS: self.show_all,
            commands.DUPLICATE_OBJECTS: self.duplicate_selected,
            commands.GROUP_OBJECTS: self.group_selected,
            commands.UNGROUP_OBJECTS: self.ungroup_selected,
            commands.SELECT_OBJECT_GROUP: self.select_group,
            commands.COPY_OBJECTS: self.copy_selected,
            commands.PASTE_OBJECTS: self.paste,
        }[command]()

    def _selection_changed(self) -> None:
        services = self.services
        services.selection.hovered = None
        if services.viewport is not None:
            services.viewport.on_selection_changed()
        self.sync_views()
        services.refresh_hover()

    def _visibility_changed(self, before: tuple, changes: list, description: str, removed: set | None = None) -> None:
        """The common tail of a hide/show: one Undo step; hidden objects leave the object selection."""
        services = self.services
        services.history.push(ObjectHiddenCommand(changes, description))
        if removed:
            services.selection.objects = {oid for oid in services.selection.objects if oid not in removed}
        services.record_selection_history(before, mesh_step=False)
        self._selection_changed()

    def _kept_visible(self) -> set:
        scene = self.services.scene
        edit = scene.edit_object_id
        return {edit, *(group.id for group in scene.ancestors_of(edit))}

    def hide_selected(self) -> bool:
        label = "Hide object"
        selected = self._mirror_selection(label)
        if selected is None:
            return False
        services = self.services
        scene = services.scene
        keep = self._kept_visible()
        targets, blocked = [], []
        for obj in without_riders(scene, [obj.id for obj in selected]):
            if obj.hidden:
                continue
            (blocked if obj.id in keep else targets).append(obj)
        if not targets:
            services.status(
                f"{label}: {blocked[0].name!r} holds the edit object {scene.edit_object.name!r} - it stays visible"
                if blocked
                else f"{label}: already hidden"
            )
            return False
        before = services.selection_snapshot()
        removed: set = set()
        for obj in targets:
            obj.hidden = True
            removed.add(obj.id)
            removed.update(member.id for member in scene.descendants_of(obj.id))
        self._visibility_changed(before, [(obj, False, True) for obj in targets], label, removed)
        text = f"Hidden {', '.join(repr(obj.name) for obj in targets)}"
        if blocked:
            text += f" ({blocked[0].name!r} holds the edit object - stays visible)"
        services.status(text)
        return True

    def isolate_selected(self) -> bool:
        label = "Isolate object"
        selected = self._mirror_selection(label)
        if selected is None:
            return False
        services = self.services
        scene = services.scene
        leaves = group_leaves(scene, [obj.id for obj in selected])
        if not leaves:
            services.status(f"{label}: nothing visible is selected")
            return False
        keep = self._kept_visible()
        for leaf in leaves:
            keep.add(leaf.id)
            keep.update(group.id for group in scene.ancestors_of(leaf.id))
        changes = [
            (obj, obj.hidden, obj.id not in keep) for obj in scene.objects.values() if obj.hidden != (obj.id not in keep)
        ]
        if not changes:
            services.status(f"{label}: everything else is already hidden")
            return False
        before = services.selection_snapshot()
        for obj, _, after in changes:
            obj.hidden = after
        self._visibility_changed(before, changes, label)
        services.status(f"Isolated {', '.join(repr(obj.name) for obj in leaves)} - Show all brings the rest back")
        return True

    def show_all(self) -> bool:
        label = "Show all objects"
        if self.refused_during_interaction(label):
            return False
        services = self.services
        hidden = [obj for obj in services.scene.objects.values() if obj.hidden]
        if not hidden:
            services.status(f"{label}: nothing is hidden")
            return False
        before = services.selection_snapshot()
        for obj in hidden:
            obj.hidden = False
        self._visibility_changed(before, [(obj, True, False) for obj in hidden], label)
        services.status(f"Shown {', '.join(repr(obj.name) for obj in hidden)}")
        return True

    # -- Panel entries (GUI framework AD-030, 2026-11-07, Manu "Go"): by object id, not by the object selection -------

    def select_objects(self, object_ids) -> bool:
        """The object selection becomes exactly these objects (the outliner's click; the same effect as a viewport
        click in mode `4`, without a pick). Only in mode `4`, never under a held W/E/R, hidden and unknown objects
        are left out. True = the selection changed; no history entry (as a click)."""
        services = self.services
        if self.gestures.session is not None or services.interaction_owner is not None:
            return False
        selection = services.selection
        if selection.mode is not SelectionMode.OBJECT:
            return False
        scene = services.scene
        wanted = {oid for oid in object_ids if oid in scene.objects and not scene.is_hidden(oid)}
        if wanted == set(selection.objects):
            return False
        selection.objects = wanted
        self._selection_changed()
        self.sync_highlight()
        return True

    def set_hidden(self, object_ids, hidden: bool) -> bool:
        """Hide / show these objects (the outliner's eye), one Undo step, in any mode. A group stands for its members
        (they follow its flag); the edit object and the groups it hangs in stay visible (as `hide_selected`); a
        member whose group is also named rides along. Hiding drops the objects from the selection."""
        label = "Hide object" if hidden else "Show object"
        if self.refused_during_interaction(label):
            return False
        services = self.services
        scene = services.scene
        keep = self._kept_visible()
        targets, blocked = [], []
        for obj in without_riders(scene, object_ids):
            if obj.hidden == hidden:
                continue
            (blocked if hidden and obj.id in keep else targets).append(obj)
        if not targets:
            services.status(
                f"{label}: {blocked[0].name!r} holds the edit object {scene.edit_object.name!r} - it stays visible"
                if blocked
                else f"{label}: already {'hidden' if hidden else 'shown'}"
            )
            return False
        before = services.selection_snapshot()
        removed: set = set()
        for obj in targets:
            obj.hidden = hidden
            if hidden:
                removed.add(obj.id)
                removed.update(member.id for member in scene.descendants_of(obj.id))
        self._visibility_changed(before, [(obj, not hidden, hidden) for obj in targets], label, removed or None)
        services.status(f"{'Hidden' if hidden else 'Shown'} {', '.join(repr(obj.name) for obj in targets)}")
        return True

    def rename(self, object_id, raw: str) -> bool:
        """The outliner's rename (double click, Enter): the object (or group) gets this name, one Undo step. A name
        another object carries gets a `.001` suffix (as new objects do); empty, over-long or unprintable text is
        refused. Same name = no step. True = renamed."""
        label = "Rename object"
        if self.refused_during_interaction(label):
            return False
        services = self.services
        scene = services.scene
        obj = scene.objects.get(object_id)
        if obj is None:
            return False
        wanted = clean_name(raw)
        if wanted is None:
            services.status(f"{label}: the name must be 1-64 printable characters")
            return False
        name = free_object_name(scene, obj.id, wanted)
        if name == obj.name:
            return False
        before, old = services.selection_snapshot(), obj.name
        obj.name = name
        services.history.push(ObjectNameCommand([(obj, old, name)], f"Rename {old!r} {name!r}"))
        services.record_selection_history(before, mesh_step=False)
        services.status(f"{old!r} is now {name!r}" + ("" if name == wanted else " (name was taken)"))
        return True

    def group_selected(self) -> bool:
        """A new group (an object with an empty mesh) holding the selected objects; a selected member whose own group
        is also selected rides along with it. The group hangs where the members hung when they all shared one group,
        else on the top level, and becomes the object selection (W/E/R then move all members)."""
        label = "Group objects"
        selected = self._mirror_selection(label)
        if selected is None:
            return False
        services = self.services
        scene = services.scene
        roots = without_riders(scene, [obj.id for obj in selected])
        parents = {obj.parent for obj in roots}
        parent = parents.pop() if len(parents) == 1 else None
        before = services.selection_snapshot()
        group = scene.add_object(Mesh(), name=unique_object_name(scene, "Group"), state=ObjectState.GROUP, parent=parent)
        changes = [(obj, obj.parent, group.id) for obj in roots]
        for obj in roots:
            scene.set_parent(obj.id, group.id)
        services.history.push(
            CompositeCommand([AddObjectCommand(scene, group), ObjectParentCommand(changes, label)], label)
        )
        services.selection.objects = {group.id}
        services.record_selection_history(before, mesh_step=False)
        self._selection_changed()
        services.status(f"{group.name!r}: {len(roots)} object(s) grouped - W/E/R move them together")
        return True

    def ungroup_selected(self) -> bool:
        """A selected group is dissolved (its members move up to its own group); a selected member leaves its group
        (to the group's group). One Undo step; the freed members stay selected."""
        label = "Ungroup"
        selected = self._mirror_selection(label)
        if selected is None:
            return False
        services = self.services
        scene = services.scene
        dissolved = [obj for obj in selected if obj.state is ObjectState.GROUP]
        dissolved_ids = {obj.id for obj in dissolved}
        leaving = [
            obj for obj in selected
            if obj.state is not ObjectState.GROUP and obj.parent is not None and obj.parent not in dissolved_ids
        ]
        if not dissolved and not leaving:
            services.status(f"{label}: nothing in a group is selected")
            return False

        def surviving(group_id):
            while group_id in dissolved_ids:
                group_id = scene.objects[group_id].parent
            return group_id

        changes = []
        for group in dissolved:
            for child in scene.children_of(group.id):
                if child.id not in dissolved_ids:
                    changes.append((child, group.id, surviving(group.parent)))
        for obj in leaving:
            changes.append((obj, obj.parent, surviving(scene.objects[obj.parent].parent)))
        before = services.selection_snapshot()
        for obj, _, after in changes:
            obj.parent = after
        steps: list = [ObjectParentCommand(changes, label)]
        doomed = sorted(dissolved, key=lambda obj: -len(scene.ancestors_of(obj.id)))
        for group in doomed:
            scene.remove_object(group.id)
        if doomed:
            edit = scene.edit_object_id
            steps.append(DeleteObjectsCommand(scene, doomed, edit, edit))
        services.history.push(steps[0] if len(steps) == 1 else CompositeCommand(steps, label))
        services.selection.objects = (services.selection.objects - dissolved_ids) | {obj.id for obj, _, _ in changes}
        services.record_selection_history(before, mesh_step=False)
        self._selection_changed()
        names = ", ".join(repr(obj.name) for obj in dissolved)
        services.status(f"Ungrouped {names}" if dissolved else f"{len(leaving)} object(s) left their group")
        return True

    def select_group(self) -> bool:
        """The selection becomes the group(s) the selected objects hang in (a selected group: its own group)."""
        label = "Select group"
        selected = self._mirror_selection(label)
        if selected is None:
            return False
        services = self.services
        groups = {obj.parent for obj in selected if obj.parent is not None}
        if not groups:
            services.status(f"{label}: the selection is not in a group")
            return False
        before = services.selection_snapshot()
        services.selection.objects = set(groups)
        services.record_selection_history(before, mesh_step=False)
        self._selection_changed()
        names = ", ".join(repr(services.scene.objects[oid].name) for oid in sorted(groups))
        services.status(f"Group {names} selected")
        return True

    def copy_selected(self) -> bool:
        """Ctrl+C in mode `4`: remember the selected objects (a group stands for itself and its members). No scene
        change, no Undo step."""
        label = "Copy"
        selected = self._mirror_selection(label)
        if selected is None:
            return False
        roots = without_riders(self.services.scene, [obj.id for obj in selected])
        self.clipboard = tuple(obj.id for obj in roots)
        self.services.status(f"Copied {', '.join(repr(obj.name) for obj in roots)} - Ctrl+V pastes a copy")
        return True

    def paste(self) -> bool:
        """Ctrl+V in mode `4`: an independent copy of the copied objects that still exist."""
        label = "Paste"
        services = self.services
        if self.refused_during_interaction(label):
            return False
        if services.selection.mode is not SelectionMode.OBJECT:
            services.status(f"{label}: works on objects - press 4 (Ctrl+C copies the selected objects)")
            return False
        alive = [oid for oid in self.clipboard if oid in services.scene.objects]
        if not alive:
            services.status(f"{label}: nothing copied - select objects and press Ctrl+C")
            return False
        return self._duplicate(alive, label)

    def duplicate_selected(self) -> bool:
        label = "Duplicate"
        selected = self._mirror_selection(label)
        if selected is None:
            return False
        return self._duplicate([obj.id for obj in selected], label)

    def _duplicate(self, ids, label: str) -> bool:
        """An independent copy (no instance) of the objects, with their groups' members: mesh (incl. its symmetry,
        regions, UVs), placement, pivot, material, texture, state and hidden flag. Copies of members stay in their
        group, a copied group's members hang in the copy. Not paired, same place (W moves the copy, which is the object
        selection). Refused for a mesh with point layers (morph targets / weights, AD-025 §4.4). One Undo step."""
        services = self.services
        scene = services.scene
        roots = without_riders(scene, ids)
        sources = subtree_depth_first(scene, roots)
        layered = next((obj for obj in sources if obj.mesh.has_point_layers()), None)
        if layered is not None:
            services.status(f"{label}: {layered.name!r} has morph targets or weights - a copy is not supported yet")
            return False
        before = services.selection_snapshot()
        copies: dict = {}
        steps = []
        for source in sources:
            parent = copies[source.parent].id if source.parent in copies else source.parent
            obj = scene.add_object(
                Mesh.from_state(source.mesh.export_state()),
                name=unique_object_name(scene, source.name),
                state=source.state,
                texture=source.texture,
                parent=parent,
            )
            obj.transform, obj.pivot, obj.material, obj.hidden = source.transform, source.pivot, source.material, source.hidden
            obj.eye = source.eye  # AD-033: a copied eye stays an eye
            obj.bone = source.bone  # AD-036 §4.4: same place, same bone
            obj.paint = source.paint  # AD-037: the same paint, with the current pixels
            obj.look = source.look  # AD-038 §18: and the same LookDev material
            obj.look_regions = source.look_regions  # AD-039 §9: and its region materials
            services.paint.copy_object(source, obj)
            copies[source.id] = obj
            steps.append(AddObjectCommand(scene, obj))
        services.history.push(steps[0] if len(steps) == 1 else CompositeCommand(steps, f"{label} {len(steps)} objects"))
        services.selection.objects = {copies[obj.id].id for obj in roots}
        services.record_selection_history(before, mesh_step=False)
        self._selection_changed()
        names = ", ".join(repr(copies[obj.id].name) for obj in roots)
        services.status(f"{label}: {names} (selected; W/E/R move the copy)")
        return True

    # -- the objects' views (AD-021 §4.6) ------------------------------------------------------------

    def sync_views(self) -> None:
        """Match the render entries and pick caches of the non-edit objects with `scene.objects` (AD-021 §4.6 "App
        consequences"): a removed object loses its entry, a new one gets one, a state change only changes the colour.
        Runs after every object step, after Undo/Redo and on loading. The viewport draws the edit object itself, with
        the selection overlays (§4.4 "Drawing")."""
        services = self.services
        scene = services.scene
        # Groups have no geometry and a hidden object (or one in a hidden group) is not drawn: neither has a render
        # entry or a pick cache (the edit object is never hidden, `hide_selected`).
        others = {
            oid: obj
            for oid, obj in scene.objects.items()
            if oid != scene.edit_object_id and obj.state is not ObjectState.GROUP and not scene.is_hidden(oid)
        }
        # Eye LookDev phase 2 (view state): eyes not shown, or only the eyes beside the edit object (the Eye Lab).
        display = services.display
        if not display.eyes_shown or display.eye_isolate:
            others = {oid: obj for oid, obj in others.items()
                      if (display.eyes_shown if obj.eye is not None else not display.eye_isolate)}
        for oid in [oid for oid in self.pick_caches if oid not in others]:
            del self.pick_caches[oid]
        for oid in [oid for oid in self.cameras if oid not in scene.objects]:
            del self.cameras[oid]
        viewport = services.viewport
        if viewport is None:
            return
        # M2-1: the edit object's placement (mesh uniform + `view·model` for its overlays).
        viewport.set_model_matrix(self.model_matrix(scene.edit_object))  # AD-036: a linked edit object rides its bone
        twins = self.view_twins(others)
        self.twin_keys_drawn = tuple(twins)
        for key in [key for key in viewport.object_entries if key not in others and key not in twins]:
            viewport.remove_object_entry(key)
        highlighted = self.highlighted()
        # AD-035 S-4 (Manu 2026-11-17): while the Eye Lab is open an eye is drawn in its own colour, never tinted as
        # selected (its colour, base or map, is what is being judged); other objects keep the tint.
        # AD-038 §2.1 (LD-D3): in the LookDev room no object is tinted; each Normal non-eye object gets its LookDraw.
        eye_lab = display.eye_lab is not None
        lookdev = services.lookdev
        lookdev_open = lookdev.open
        if lookdev_open:
            lookdev.prune()
        self.gaze_drawn = gaze = self.gaze_target()
        shift = services.morph_view_shift
        offset = None if shift is None else shift[1]
        # AD-045 §3.5: beside a view in the pose the twins are its originals as drawn, shifted (a linked tooth follows
        # the jaw); beside a view at rest they stay at rest (AD-036 §5.5)
        posed_twins = offset is not None and services.morph_view_posed
        entries = [(oid, oid, obj, None) for oid, obj in others.items()]
        entries += [(key, key[1], obj, offset) for key, obj in twins.items()]
        for key, oid, obj, twin_offset in entries:
            reference = obj.state is ObjectState.REFERENCE
            tinted = oid in highlighted and not (lookdev_open or (eye_lab and obj.eye is not None))
            colour = selected_color(obj, DEFAULT_BASE_COLOR) if tinted else object_base_color(obj)
            finish = object_finish(obj, display.surface_finish)
            # AD-033: a Normal eye is drawn by the eye pass (its iris image goes there, not to the Worklight store).
            eye, mesh = None, obj.mesh
            if obj.eye is not None and not reference:
                spec, preview = obj.eye, self.eye_previews.get(oid)
                if preview is not None and preview[0] == obj.eye:
                    spec, mesh = preview[1], preview[2]
                # Phase 3: the look's lid stays with the head (the rest frame, when the gaze turns the eye), and the
                # irregularity pattern is the object's own (its id). AD-036 §5.2: the lid frame is the placement
                # carried by the eye bone's parent, passed whenever it differs from the drawn matrix.
                rest = None
                if spec.look is not None:
                    if twin_offset is not None and not posed_twins:
                        rest = None if gaze is None else tuple(self._drawn_matrix(obj, None, twin_offset))
                    else:
                        lid = object_space.placement_matrix(self.lid_transform(obj), obj.pivot)
                        drawn = self._drawn_matrix(obj, gaze)
                        if drawn is None:
                            drawn = object_space.placement_matrix(IDENTITY_TRANSFORM, obj.pivot)
                        rest = None if lid == list(drawn) else tuple(_shifted(lid, twin_offset))
                # AD-035: the sclera's map when its file is usable (else the base colour), the tint over it.
                eye = EyeDraw(spec, obj.texture, tuple(colour), finish, cornea_triangles(), rest_matrix=rest,
                              variation=int(oid), sclera_texture=sclera_map.drawable(spec.sclera_texture),
                              sclera_tint=(*SELECTED_TINT, SELECTED_TINT_SHARE) if tinted else (0.0, 0.0, 0.0, 0.0))
            viewport.set_object_entry(
                key,
                mesh,
                colour,
                model_matrix=self._drawn_matrix(obj, gaze, twin_offset, posed_twins),
                # M2-0 (§7.3): RD-1 Ghost for every Reference on `Alt+D`; RD-3 a Reference is drawn in Wireframe too -
                # a Normal object follows the display mode.
                alpha=REFERENCE_GHOST_ALPHA if reference and self.reference_ghost else 1.0,
                ignores_wireframe=reference,
                finish=finish,
                texture=None if eye is not None else self._shown_texture(obj, oid in highlighted),
                eye=eye,
                look=lookdev.look_draw(obj) if lookdev_open and obj.eye is None and not reference else None,
            )
        edit = scene.edit_object
        edit_tinted = edit.id in highlighted and not lookdev_open
        viewport.set_edit_base_color(
            selected_color(edit, DEFAULT_BASE_COLOR) if edit_tinted else object_base_color(edit),
            object_finish(edit, display.surface_finish),
            self._shown_texture(edit, edit.id in highlighted),
        )
        viewport.set_edit_look(lookdev.look_draw(edit) if lookdev_open and edit.state is not ObjectState.REFERENCE
                               else None)
        self.highlight_key = self._highlight_signature()

    def posed_twin_keys(self) -> dict:
        """AD-045 §3.5: `{ObjectId: twin key}` of the twins beside a morph view in the pose (the skin stage gives a
        bound one its original's posed surface); {} otherwise. The twins as the last `sync_views` drew them."""
        if not self.services.morph_view_posed:
            return {}
        return {key[1]: key for key in self.twin_keys_drawn}

    def view_twins(self, others: dict) -> dict:
        """AD-033 §14 (Manu 2026-11-16: "morph twins for eyes and teeth"): while a morph target's editing view is open,
        `(VIEW_TWIN, ObjectId) -> object` for every drawn Normal object other than the base (`others` = the drawn
        non-edit objects of `sync_views`) - what sits in or on the base (eyes, teeth) is drawn a second time beside the
        view, shifted as the view is, so the target is shaped around it. Viewport entries only: no scene object, no
        pick cache, not selectable, never saved, no Undo. A Reference stays where it is (`PROVISIONAL`). {} without a
        view."""
        shift = self.services.morph_view_shift
        if shift is None:
            return {}
        base_id = shift[0]
        return {
            (VIEW_TWIN, oid): obj
            for oid, obj in others.items()
            if oid != base_id and obj.state is ObjectState.NORMAL
        }

    def drawn_matrix(self, obj: SceneObject) -> list[float]:
        """The matrix `obj` is drawn with now (its placement, its bone's pose, an eye turned to the gaze point)."""
        matrix = self._drawn_matrix(obj, self.gaze_drawn)
        return matrix if matrix is not None else object_space.placement_matrix(obj.transform, obj.pivot)

    def _drawn_matrix(self, obj: SceneObject, gaze, twin_offset=None, posed_twin: bool = False) -> list[float] | None:
        """The matrix an object's entry is drawn with: its own placement, an eye turned to the gaze point
        (`mirai.eye_gaze`), and for a view twin (`view_twins`) that placement moved by the editing view's shift. A twin
        eye aims from its own place - at the same point as its original in the modes that follow something (`camera`,
        `mouse`), in the same direction for a fixed `target` (the pad sets a direction as seen facing the eyes).
        `posed_twin` (AD-045 §3.5): the twin of a view in the pose is its original as drawn, shifted."""
        if twin_offset is None or posed_twin:
            # AD-036 §5.2: a linked eye whose bone the gaze drives (in a pose) turns through its bone - the drawn
            # placement; otherwise the gaze turns the eye from its placement as before (E2: at rest).
            if gaze is None or obj.eye is None or any(e is obj for e in self.gaze_driven.values()):
                matrix = self.model_matrix(obj)
            else:
                matrix = object_space.placement_matrix(eye_gaze.aimed_transform(obj, gaze), obj.pivot)
            if twin_offset is None:
                return matrix
            if matrix is None:
                matrix = object_space.placement_matrix(IDENTITY_TRANSFORM, obj.pivot)
            return _shifted(matrix, twin_offset)
        # AD-036 §5.5: beside a view at rest a twin stays at rest (the view shows the target on an unbound copy at rest)
        transform = obj.transform
        if gaze is not None and obj.eye is not None:
            fixed = self.services.display.eye_gaze.mode == "target"
            point = gaze if fixed else tuple(gaze[i] - twin_offset[i] for i in range(3))
            transform = eye_gaze.aimed_transform(obj, point)
        matrix = object_space.placement_matrix(transform, obj.pivot)
        for i in range(3):
            matrix[12 + i] += twin_offset[i]
        return matrix

    def gaze_eyes(self) -> list[SceneObject]:
        """The eyes the gaze turns: every drawn eye (an eye is never the edit object)."""
        scene = self.services.scene
        return [obj for oid, obj in scene.objects.items()
                if obj.eye is not None and oid != scene.edit_object_id and not scene.is_hidden(oid)]

    def gaze_target(self, frame=None):
        """The world point the eyes look at in the current gaze mode (`mirai.eye_gaze`), None for `rest` or without
        eyes. `mouse` with the cursor outside the viewport (or the camera dragging) keeps the last point. `frame`: the
        eyes' frame (default: the head-carried eyes of the shown pose, AD-036 §5.2)."""
        services = self.services
        gaze = services.display.eye_gaze
        if gaze.mode == "rest":
            return None
        if frame is None:
            frame = self.gaze_frame()
        if frame is None:
            return None
        if gaze.mode == "camera":
            target = eye_gaze.camera_target(services.camera)
        elif gaze.mode == "target" and gaze.target is not None:
            target = gaze.target
        else:
            target = None
            cursor = services.cursor
            if gaze.mode == "mouse" and cursor is not None:
                width, height = (int(v) for v in services.viewport_size)
                target = eye_gaze.mouse_target(services.camera, cursor, width, height, frame, gaze.focus)
            if target is None:
                target = self.gaze_last or eye_gaze.pad_target(frame, 0.0, 0.0, gaze.focus)
        self.gaze_last = target
        return target

    def sync_gaze(self) -> None:
        """Per frame (`Application.update_viewport`): redraw the eyes when the gaze point moved (camera, cursor); in a
        pose the gaze drives the eye bones (AD-036 §5.2), so the shown pose follows it first."""
        if self.services.viewport is not None and self.gaze_target() != self.gaze_drawn:
            if self.gaze_driven:
                self.refresh_pose()
            else:
                self.sync_views()

    def _shown_texture(self, obj: SceneObject, highlighted: bool) -> str | None:
        """The texture the viewport draws for `obj` (AD-026): its own while textures are shown
        (`DisplayState.show_texture`); a highlighted object (mode `4` selection) shows its selection tint instead,
        so the selection stays visible on a textured object (`PROVISIONAL`)."""
        if highlighted or not self.services.display.show_texture:
            return None
        paint = self.services.paint_display
        live = paint.shown_texture(obj)  # AD-037 §8 Phase 2: painted, or the Paint Room's object: its composite, live
        if live is not None:  # (AD-037 §15: or the channel the room's "Kanal" view shows)
            return live
        if obj.texture is None:
            return None
        return obj.texture

    def toggle_texture_display(self) -> bool:
        """Textures on/off: pure view state, no Undo step. Returns the new state."""
        display = self.services.display
        display.show_texture = not display.show_texture
        self.sync_views()
        self.services.status(f"Textures: {'on' if display.show_texture else 'off'}")
        return display.show_texture

    def toggle_reference_ghost(self) -> bool:
        self.reference_ghost = not self.reference_ghost
        self.sync_views()
        self.services.status(f"References: {'ghost' if self.reference_ghost else 'shaded'}")
        return True

    def highlighted(self) -> frozenset:
        """The objects drawn as selected: the object selection, in mode `4` only (2026-10-16, Manu: "man kann nicht
        wirklich sehen, welches Objekt ausgewählt ist"; look `PROVISIONAL`)."""
        services = self.services
        if services.selection.mode is not SelectionMode.OBJECT:
            return frozenset()
        return frozenset(obj.id for obj in group_leaves(services.scene, services.selection.objects))

    def _highlight_signature(self) -> tuple:
        scene = self.services.scene
        return (
            self.highlighted(),
            self.services.display.eye_lab is not None,  # AD-035 S-4: no selection tint on eyes in the Eye Lab
            scene.edit_object_id,
            tuple(
                (oid, obj.state, obj.material, obj.texture, obj.hidden, obj.parent, obj.eye, id(obj.mesh), obj.paint,
                 obj.look, obj.look_regions, obj.mesh.face_regions if obj.look_regions else None)
                for oid, obj in scene.objects.items()
            ),
        )

    def sync_highlight(self) -> None:
        """Redraws the selection highlight when the object selection, the mode, the edit object or a state changed
        since it was last drawn - every path that changes them (click, box, Undo, key `4`, ...) is covered by the
        per-frame call in `Application.update_viewport`."""
        if self.services.viewport is not None and self._highlight_signature() != self.highlight_key:
            self.sync_views()

    def placement_changed(self) -> None:
        """An object's `transform` / `pivot` changed (AD-021 M2-1; the object gesture and its Undo call this).
        Positions in object space are unchanged, so nothing is rebuilt: the matrices go to the viewport, every pick
        cache re-projects (the edit object's camera revision already carries its transform; the explicit invalidation
        also covers the switch between `OrbitCamera` and its adapter), the hover is re-picked. Soft weights and
        symmetry live in object space and stay as they are (§4.8)."""
        self.services.invalidate_picks()
        for cache in self.pick_caches.values():
            cache.invalidate()
        self.sync_views()
        self.services.refresh_hover()

    def meshes_changed(self, object_ids) -> None:
        """The mesh of these non-edit objects changed (Apply transform, its Undo/Redo): their render entries rebuild
        and their pick caches re-project."""
        viewport = self.services.viewport
        for oid in object_ids:
            cache = self.pick_caches.get(oid)
            if cache is not None:
                cache.invalidate()
            for key in (oid, (VIEW_TWIN, oid)):  # the object's entry and its twin beside a morph view (`view_twins`)
                if viewport is not None and key in viewport.object_entries:
                    viewport.object_entries[key].mark_topology_dirty()

    # -- the edit object (AD-021 M2-4, E-14) ---------------------------------------------------------

    def set_edit_object(self, object_id: ObjectId) -> None:
        """**The one place** that changes the edit object. Sets `scene.edit_object_id` and moves everything that hangs
        on the edit object's mesh with it (`services.follow_edit_object`: the viewport's overlay entry, the pick
        caches, the hover, the soft radius - the fourth radius event, §4.8 - and these views). The symmetry report
        cache is keyed by the mesh's geometry and needs nothing. The caller owns the component sets (§4.4: the Q-5
        gesture clears them, Undo/Redo restores the ones of the step), the soft preview that follows from them, and
        the refusals (a running interaction, a Reference - RF-5)."""
        scene = self.services.scene
        if object_id == scene.edit_object_id:
            return
        scene.edit_object_id = object_id
        self.services.follow_edit_object()

    def edit_from_selection(self) -> str:
        """Q-5: switch the edit object to the one Normal object selected in `4` (E-14). Returns the status-line note:
        whom `1`/`2`/`3` now edit, or why the edit object stayed."""
        services = self.services
        scene = services.scene
        selected = [scene.objects[oid] for oid in sorted(services.selection.objects) if oid in scene.objects]
        edit = scene.edit_object
        if not selected:
            return ""
        if len(selected) > 1:
            return f" · {len(selected)} objects selected - still editing {edit.name!r}"
        (obj,) = selected
        if obj.state is ObjectState.GROUP:
            return f" · {obj.name!r} is a group - still editing {edit.name!r}"
        if obj.state is ObjectState.REFERENCE:
            return f" · {obj.name!r} is a Reference - still editing {edit.name!r}"
        if obj.eye is not None:
            # AD-033 Q-E5: an eye's shape comes from its values; component editing is refused.
            return f" · {obj.name!r} is an eye - its shape comes from its eye values - still editing {edit.name!r}"
        if obj.id == edit.id:
            return f" · editing {edit.name!r}"
        owner = services.interaction_owner
        if owner is not None:
            return f" · not while the {owner} interaction runs - still editing {edit.name!r}"
        started = time.perf_counter()
        self.set_edit_object(obj.id)
        self.last_edit_switch_seconds = time.perf_counter() - started
        return f" · editing {obj.name!r}"

    def camera_for(self, obj: SceneObject):
        """The camera as the object's own space sees it (AD-021 M2-1, E-7): the `OrbitCamera` itself while the
        placement is identity (bit-exact as before), else its stable `ObjectSpaceCamera`."""
        camera = self.services.camera
        if object_space.is_identity(self.drawn_transform(obj)):
            return camera
        adapter = self.cameras.get(obj.id)
        # AD-036 §4.3: a linked object's camera reads its drawn placement live (its revision follows the pose); an
        # unlinked one reads the object itself, as before
        live = obj.bone is not None
        if (adapter is None or adapter.camera is not camera or isinstance(adapter.obj, bone_links.LivePlacement) != live
                or getattr(adapter.obj, "obj", adapter.obj) is not obj):
            target = bone_links.LivePlacement(obj, self.drawn_transform) if live else obj
            adapter = self.cameras[obj.id] = ObjectSpaceCamera(camera, target)
        return adapter

    @property
    def edit_camera(self):
        """The camera every component path uses (picking, Knife, W/E/R/T): in the edit object's space (L-5)."""
        return self.camera_for(self.services.scene.edit_object)

    # -- picking and clicking in mode `4` (AD-021 M1) ------------------------------------------------

    def pick(self, x: float, y: float) -> ObjectId | None:
        """The object whose surface is front-most under the cursor - every object, References included (RF-3)."""
        services = self.services
        scene = services.scene
        candidates = []
        posed = self.posed_surfaces()
        for oid, obj in scene.objects.items():
            if obj.state is ObjectState.GROUP or scene.is_hidden(oid):
                continue
            if oid == scene.edit_object_id:
                cache, mesh = services.pick_cache, services.query_mesh  # what is drawn: the posed surface, the mix
            else:
                cache, mesh = self.pick_caches.setdefault(oid, PickCache()), posed.get(oid, obj.mesh)
            candidates.append((oid, mesh, cache, self.camera_for(obj), self.drawn_transform(obj).scale))
        width, height = services.viewport_size
        return pick_object(candidates, x, y, width, height)

    def posed_surfaces(self) -> dict:
        """AD-036 §4.6: ObjectId -> the posed surface the skin stage draws for a bound object other than the edit object
        (a `SurfacePositions` with the `Mesh` queries); {} at rest."""
        provider = self.services.skin.provider
        surfaces = provider.entry_surfaces
        if not surfaces or not provider.posed():
            return {}
        shown = provider.shown()
        return {oid: mesh for oid, mesh in surfaces.items() if oid in shown and mesh is not None}

    def select_at(self, command: str, x: float, y: float) -> bool:
        """A click in mode `4` (AD-021 M1): changes only the object selection. A plain click selects exactly this
        object (into empty space: none), Shift / Ctrl / Alt as for components. Q-12 revised (Manu 2026-10-16): Reference
        on / off is `Alt+R`. True = the selection changed."""
        services = self.services
        if self.gestures.session is not None:
            # M2-2: no selection or state change underneath a held W/E/R (its targets are fixed).
            return False
        selection = services.selection
        before_state = selection_state(selection)
        hit = self.pick(x, y)
        if hit is not None:
            services.focus_on_object(hit)  # a click on an object sets the orbit focus (Manu 2026-11-08)
        if hit is None:
            if command == commands.SELECT:
                selection.clear_objects()
        elif command == commands.SELECT:
            selection.set({hit})
        elif command == commands.SELECT_ADD:
            selection.add({hit})
        elif command == commands.SELECT_REMOVE:
            selection.remove({hit})
        elif command == commands.SELECT_TOGGLE:
            selection.toggle(hit)
        changed = selection_state(selection) != before_state
        if hit is not None and command == commands.SELECT:
            scene = services.scene
            obj = scene.objects[hit]
            if hit == scene.edit_object_id:
                services.status(f"Object {obj.name!r} selected (being edited)")
            elif obj.state is ObjectState.REFERENCE:
                services.status(f"Object {obj.name!r} selected (Reference - Alt+R makes it Normal)")
            else:
                services.status(f"Object {obj.name!r} selected - 1/2/3 edits it")
        self.sync_highlight()
        return changed

    # -- Reference on / off, Apply / Clear (AD-021 M1, M2-3) -----------------------------------------

    def reference_command(self) -> bool:
        """`Alt+R` in mode `4`: switch every selected object except the edit object Normal <-> Reference, one Undo step
        (Q-3; Q-12 revised 2026-10-16, key `PROVISIONAL`). The edit object never becomes a Reference (RF-2/RF-5)."""
        label = "Reference on/off"
        services = self.services
        if services.interaction_owner is not None:
            return False
        if services.selection.mode is not SelectionMode.OBJECT:
            services.status(f"{label}: works on objects - press 4 and select them")
            return False
        scene = services.scene
        selected = [scene.objects[oid] for oid in sorted(services.selection.objects) if oid in scene.objects]
        if not selected:
            services.status(f"{label}: no object selected - click one first")
            return False
        edit = scene.edit_object
        targets = [obj for obj in selected if obj.id != edit.id]
        if not targets:
            services.status(f"Object {edit.name!r} is being edited - it cannot become a Reference")
            return False
        before = services.selection_snapshot()
        if len(targets) == len(selected) == 1:
            return self.switch_state(targets[0].id, before)
        steps = []
        for obj in targets:
            old = obj.state
            new = ObjectState.NORMAL if old is ObjectState.REFERENCE else ObjectState.REFERENCE
            obj.state = new
            steps.append(ObjectStateCommand(obj, old, new))
        services.history.push(steps[0] if len(steps) == 1 else CompositeCommand(steps, label))
        services.record_selection_history(before, mesh_step=False)
        self.sync_views()
        text = ", ".join(f"{obj.name!r}: {obj.state.name.capitalize()}" for obj in targets)
        if len(targets) < len(selected):
            text += f" ({edit.name!r} is being edited - stays Normal)"
        services.status(f"Object {text}")
        return True

    def switch_state(self, object_id: ObjectId, selection_before: tuple) -> bool:
        """Normal <-> Reference as one Undo step (Q-3). The edit object never becomes a Reference (RF-2, RF-5)."""
        services = self.services
        obj = services.scene.objects[object_id]
        if object_id == services.scene.edit_object_id:
            services.status(f"Object {obj.name!r} is being edited - it cannot become a Reference")
            return False
        before = obj.state
        after = ObjectState.NORMAL if before is ObjectState.REFERENCE else ObjectState.REFERENCE
        obj.state = after
        services.history.push(ObjectStateCommand(obj, before, after))
        services.record_selection_history(selection_before, mesh_step=False)
        self.sync_views()
        services.status(f"Object {obj.name!r}: {after.name.capitalize()}")
        return True

    def mode_refusal(self, command: str | None) -> str | None:
        """`can_run` stage 4 (AD-021 M1, L-1, RF-4): the refusal text for component work in mode `4`. M2-2: W/E/R
        pass - in `4` they are the object gesture, which refuses on its own (`arm_gesture`: nothing selected, only
        References)."""
        if self.services.selection.mode is not SelectionMode.OBJECT or command not in COMPONENT_COMMANDS:
            return None
        if command in OBJECT_TRANSFORM_COMMANDS or command == commands.DELETE or command in OBJECT_MODE_ROUTES:
            return None  # Delete in `4` deletes the selected objects (`delete_selected`); hide / group keys route
        # (`OBJECT_MODE_ROUTES`)
        return (
            "Object mode: T, G, S, I, Ctrl+B, C, Shift+C, Dissolve, Shift+L/R, Shift+S, Alt+M, Shift+arrows and Ctrl+/- work"
            " on points/edges/faces"
            " - press 1/2/3 (Delete removes the selected objects; Ctrl+H, Ctrl+G ... work on objects)"
        )

    def targets(self, label: str, hint: str) -> tuple[list[SceneObject], tuple[str, ...]] | None:
        """The selected objects an object command works on, and the names of the selected References it leaves alone
        (RF-4, Q-1). None (refusal posted) when nothing or only References are selected."""
        services = self.services
        scene = services.scene
        selected = group_leaves(scene, services.selection.objects)  # a selected group stands for its members
        targets = [obj for obj in selected if obj.state is not ObjectState.REFERENCE]
        references = tuple(obj.name for obj in selected if obj.state is ObjectState.REFERENCE)
        if not selected:
            services.status(f"{label}: no object selected - click one first ({hint})")
            return None
        if not targets:
            services.status(f"Object mode: {references[0]!r} is a Reference - locked (select or switch only)")
            return None
        return targets, references

    def placement_command(self, command: str) -> bool:
        """Apply / Clear transform (AD-021 M2-3, L-3) on the selected non-Reference objects, mode `4` only. Objects
        without a placement are left alone; one Undo step for all of them."""
        label = PLACEMENT_COMMANDS[command]
        services = self.services
        if services.interaction_owner is not None:
            return False
        if services.selection.mode is not SelectionMode.OBJECT:
            services.status(f"{label}: works on objects - press 4 and select them")
            return False
        picked = self.targets(label, "press 4 and click the object")
        if picked is None:
            return False
        targets, references = picked
        placed = [obj for obj in targets if not object_space.is_identity(obj.transform)]
        if not placed:
            services.status(f"{label}: nothing to do - {objects_text(targets)} not placed")
            return False
        eyes = [obj for obj in placed if obj.eye is not None]
        if eyes and command != commands.CLEAR_TRANSFORM:
            # AD-033 §4.3: the eye pass works in the eye's own space (eye-local 1 = the sclera radius); baking the
            # placement into the shell would break that.
            services.status(f"{label}: {eyes[0].name!r} is an eye - its placement stays an object transform")
            return False
        paired = [obj for obj in placed if services.scene.mirror_pair_of(obj.id) is not None]
        if paired:
            # PROVISIONAL (proposal §5.7 / §9 decision 4): Apply/Clear would change the placement and the mesh/pivot
            # relation the pair assumes - refused in v1, the way out named.
            services.status(f"{label}: {paired[0].name!r} is in a mirror pair - break the pair first (Shift+M)")
            return False
        if command == commands.CLEAR_TRANSFORM:
            return self._clear_transform(placed, references)
        return self._apply_transform(placed, references)

    def _clear_transform(self, placed: list[SceneObject], references: tuple[str, ...]) -> bool:
        """Clear (L-3): placement back to identity, the mesh stays, the object jumps; the pivot stays. One
        `ObjectTransformCommand` (an object step, `mesh_step=False`)."""
        services = self.services
        before = services.selection_snapshot()
        changes = [(obj, obj.transform, IDENTITY_TRANSFORM) for obj in placed]
        for obj, _, after in changes:
            obj.transform = after
        services.history.push(ObjectTransformCommand(changes, "Clear transform"))
        services.record_selection_history(before, mesh_step=False)
        self.placement_changed()
        services.status(
            f"{objects_text(placed)}: transform cleared (object level, mesh unchanged){references_note(references)}"
        )
        return True

    def _apply_transform(self, placed: list[SceneObject], references: tuple[str, ...]) -> bool:
        """Apply (L-3, Max "Reset XForm"): every mesh position becomes its world position, the placement becomes
        identity, and the pivot moves to its old world position `t + c` (`PROVISIONAL`: a later Rotate/Scale turns
        about the same place as before; the alternative, pivot = origin, is a question for Manu). One
        `CompositeCommand` per press (E-13): a `MeshDeltaCommand` per object, then the transforms, then the pivots.
        Refused as a whole, before anything changes, when one object's symmetry definition would not survive the bake
        (`applied_symmetry_axis`), or when one object's mesh has point layers (AD-025 §4.4)."""
        if self.layer_refused(commands.APPLY_TRANSFORM, [obj.mesh for obj in placed]):
            return False
        services = self.services
        try:
            axes = [applied_symmetry_axis(obj) for obj in placed]
        except ApplyRefused as exc:
            services.status(f"Apply transform: refused - {exc}")
            return False
        before = services.selection_snapshot()
        focus_world = services.orbit_focus_world()  # the objects' spaces change, the worked area must not move
        parts: list = []
        transforms, pivots = [], []
        for obj, axis in zip(placed, axes):
            mesh = obj.mesh
            delta, _ = record_mesh_change(mesh, lambda obj=obj, axis=axis: apply_placement(obj, axis))
            parts.append(MeshDeltaCommand(mesh=mesh, delta=delta, description=f"Apply transform {obj.name!r}"))
            pivots.append((obj, obj.pivot, object_space.to_world(obj, obj.pivot)))
            transforms.append((obj, obj.transform, IDENTITY_TRANSFORM))
        for obj, _, after in transforms:
            obj.transform = after
        for obj, _, after in pivots:
            obj.pivot = after
        parts += [ObjectTransformCommand(transforms, "Apply transform"), ObjectPivotCommand(pivots)]
        services.history.push(CompositeCommand(parts, "Apply transform"))
        edit_id = services.scene.edit_object_id
        others = frozenset(obj.id for obj in placed if obj.id != edit_id)
        edit_changed = len(others) < len(placed)
        services.record_selection_history(before, mesh_step=edit_changed, object_meshes=others, focus=False)
        services.set_orbit_focus_world(focus_world)
        self.meshes_changed(others)
        if edit_changed:
            services.notify_topology_changed()
        self.placement_changed()
        services.status(
            f"{objects_text(placed)}: transform applied (object level -> mesh;"
            f" placement is identity now){references_note(references)}"
        )
        return True

    # -- the object gesture (AD-021 M2-2, E-11/E-12) -------------------------------------------------

    def arm_gesture(self, command: str, key: str, origin) -> bool:
        """W/E/R in mode `4`: arm the object gesture on the selected objects without the References (RF-4, Q-1: locked;
        in a mixed selection they stay where they are and the status line says so, `PROVISIONAL`). Refused with a
        status line when nothing or only References are selected. Nothing moves before the first motion (AD-016)."""
        services = self.services
        label, verb, _ = TRANSFORM_COMMANDS[command]
        picked = self.targets(f"Object {label}", f"to {verb} points/edges/faces press 1/2/3")
        if picked is None:
            return False
        targets, references = picked
        paired = self._mirror_followers(f"Object {label}", targets)
        if paired is None:
            return False
        targets, followers = paired
        services.interaction.start(ObjectGesture(self, command, key, origin, targets, references, followers))
        constraint = self.gestures.axis_constraint
        if command == commands.SCALE:
            suffix = " (uniform - X/Y/Z do not apply)" if constraint else ""
        else:
            suffix = constraint_suffix(constraint)
        services.status(
            f"Object {label}: {', '.join(repr(obj.name) for obj in targets)}{suffix}"
            f"{mirror_note(followers)}{references_note(references)}{commit_hint(key)}"
        )
        return True

    # -- object material (AD-024 §6/§7, `PROVISIONAL` keys) ------------------------------------------

    def material_preview(self) -> SceneObject | None:
        """The object whose values the Look row shows (no status line): the edit object in `1/2/3`, the first selected
        non-Reference in `4` (None = none)."""
        services = self.services
        scene = services.scene
        if services.selection.mode is not SelectionMode.OBJECT:
            return scene.edit_object
        for oid in sorted(services.selection.objects):
            obj = scene.objects.get(oid)
            if obj is not None and obj.state is not ObjectState.REFERENCE:
                return obj
        return None

    def _material_targets(self, label: str) -> tuple[list[SceneObject], tuple[str, ...]] | None:
        """AD-024 §6: the selected objects in `4` (References skipped - locked, Q-M3), the edit object in `1/2/3`. None
        (refusal posted) while an interaction owns the keys or nothing can be edited."""
        services = self.services
        owner = services.interaction_owner
        if owner is not None or services.drag_select is not None:
            services.status(f"{label}: not while the {owner or 'selection'} interaction runs")
            return None
        if services.selection.mode is SelectionMode.OBJECT:
            return self.targets(label, "or press 1/2/3 for the edited object")
        return [services.scene.edit_object], ()

    def _commit_materials(self, changes: list) -> bool:
        """One Undo step for `(obj, before, after)` (unchanged ones dropped) and the view; the caller posts the status
        line. True = something changed."""
        changes = [(obj, before, after) for obj, before, after in changes if before != after]
        if not changes:
            return False
        services = self.services
        before = services.selection_snapshot()
        for obj, _, after in changes:
            obj.material = after
        names = ", ".join(repr(obj.name) for obj, _, _ in changes)
        services.history.push(ObjectMaterialCommand(changes, f"Material {names}"))
        services.record_selection_history(before, mesh_step=False)
        self.sync_views()
        return True

    def commit_looks(self, changes: list, label: str, field: str = "look") -> bool:
        """AD-038 §18 (LD-2): one Undo step (`ObjectLookCommand`) for `(obj, before, after)` LookDev materials
        (unchanged ones dropped) and the view; the caller posts the status line. True = something changed. AD-039 §9:
        `field="look_regions"` commits the objects' region materials instead."""
        changes = [(obj, before, after) for obj, before, after in changes if before != after]
        if not changes:
            return False
        services = self.services
        before = services.selection_snapshot()
        for obj, _, after in changes:
            setattr(obj, field, after)
        names = ", ".join(repr(obj.name) for obj, _, _ in changes)
        services.history.push(ObjectLookCommand(changes, f"{label} {names}", field))
        services.record_selection_history(before, mesh_step=False)
        self.sync_views()
        return True

    def set_material(self, **changes) -> bool:
        """Any of `base_color`, `specular`, `glossiness`, clamped to [0, 1], set on every target; one Undo step. True =
        a material changed. An object without a material starts from the default look."""
        values = clamp_material_values(changes)
        picked = self._material_targets("Material")
        if picked is None:
            return False
        targets, references = picked
        default = self.services.display.surface_finish
        planned = []
        for obj in targets:
            current = editable_material(obj, default)
            after = ObjectMaterial(
                values.get("base_color", current.base_color),
                specular=values.get("specular", current.specular),
                glossiness=values.get("glossiness", current.glossiness),
            )
            planned.append((obj, obj.material, after))
        changed = self._commit_materials(planned)
        self.services.status(("Material set" if changed else "Material unchanged") + references_note(references))
        return changed

    def step_material(self, row_id: str, direction: int, fine: bool = False) -> bool:
        """One value step of the material row `row_id` on every target, each from its own values
        (`look_controls.MATERIAL_ROWS`); one Undo step. True = a material changed."""
        row = material_row(row_id)
        picked = self._material_targets(row.label)
        if picked is None:
            return False
        services = self.services
        targets, references = picked
        default = services.display.surface_finish
        planned = []
        for obj in targets:
            current = editable_material(obj, default)
            if row.applies(current):
                planned.append((obj, obj.material, row.step(current, direction, fine)))
        if not planned:
            services.status(f"{row.label} inaktiv - {row.inactive_reason}")
            return False
        changed = self._commit_materials(planned)
        shown = editable_material(planned[0][0], default)
        suffix = "" if changed else " (Grenze)"
        names = ", ".join(repr(obj.name) for obj, _, _ in planned)
        services.status(f"{row.label} {row.format(shown)}{suffix} - {names}" + references_note(references))
        return changed
