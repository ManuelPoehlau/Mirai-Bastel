"""The point-layer operation gate (AD-025 §4.4, ARCH-02 Phase 2): which operations may run on a mesh
that has point layers (morph targets). Module name and texts `PROVISIONAL`.

Fail-closed, keyed as in AD-SYM-03 D-b: an operation runs on a layered mesh only if it is
classified as not changing a mesh, as changing positions only (the edit rule, §4.3: layers are left
as they are), or declared in `LAYER_SAFE_OPERATIONS` - whose value is the implementation the app
runs (plain and symmetric), so a rename fails loudly and `tests/test_layer_gate.py` runs every entry
against its rule on a plain and a symmetric layered fixture. Everything else is locked with a
status line. The table is H1 (AD-025 §10, decided by Manu 2026-10-27): allowed are Delete, Dissolve,
Vertex Connect, Cap and every position-only tool; Split, Edge Connect, Loop Insert, Knife, Extrude,
Collapse and mirror copy were locked until Phase 5 and are declared since then (2026-10-27, AD-025 §16),
each with its rule test on a plain and a symmetric layered fixture (`tests/test_layer_topology_ops.py`,
`tests/test_layer_knife.py`). Apply transform is declared since Phase 3
(2026-10-27): `scene_objects.apply_placement` maps the vector layers by the placement's linear part
(`Mesh.map_vector_layers(s·R)`) in the same recording as the positions (AD-025 §4.3, F-7).

Phase 3 adds a second, stricter table for the morph target's **editing view** (`view_refusal`,
AD-025 §15): on the view only what changes no mesh data or positions only runs; topology, the symmetry
definition, saved regions, mode `4` and the object methods stay on the base.

Key space: every `mirai.interaction.commands` constant (`COMMAND_CLASSES`), the resolved `C` context
(`CContext`, checked after `resolve_c_context`) and the public `Application` methods that can change
or copy a mesh (`METHOD_CLASSES`, incl. the `scene_menu.MIRROR_ENTRIES` methods). The enumeration
test lists them from the code; an unclassified one fails. Checked per target mesh: the edit mesh for
component commands, every baked object's mesh for Apply transform, the source for mirror copy. No
layers: no lookup. The Core backstop (`Mesh.add_vertex` without an origin, `split_face` with interior
points) catches what a forgotten declaration would let through on the host path
(`apply_mesh_change`, labs). The module depends on `core`, `mirai.topology`, the symmetric coordinators
(`symmetric_ops`, `symmetric_knife`, `symmetric_extrude`) and `object_mirror`, never on `application`.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Any, Mapping

from core import Mesh
from core.mesh import LayerKind

from .interaction import commands
from .mesh_assembly import append_objects, extract_faces
from .object_mirror import mirror_mesh
from .scene_objects import apply_placement
from .symmetric_extrude import plan_extrude
from .symmetric_offset import plan_bevel as plan_symmetric_bevel, plan_inset as plan_symmetric_inset
from .symmetric_knife import coordinate_knife
from .symmetric_ops import (
    coordinate_bridge,
    coordinate_cap,
    coordinate_collapse,
    coordinate_delete,
    coordinate_dissolve,
    coordinate_dissolve_no_cleanup,
    coordinate_edge_connect,
    coordinate_split,
    coordinate_vertex_connect,
    coordinate_weld,
)
from .topology.border import apply_cap
from .topology.collapse import apply_collapse
from .topology.connect_per_face import apply_connect_edges
from .topology.connect_vertices_per_face import apply_connect_vertices
from .topology.contextual_c import CContext
from .topology.delete_dissolve import apply_removal
from .topology.extrude import ExtrudeTool
from .topology.bevel import build_bevel
from .topology.inset import build_inset
from .topology.knife_resolve import resolve_cross_face
from .topology.bridge import bridge
from .topology.weld import weld

#: Declared operations: key -> (plain implementation, symmetric implementation), exactly the functions
#: `Application` runs for that key. The H1 "allowed" rows create no vertex (Vertex Connect, Cap) or only
#: remove vertices (Delete, Dissolve; the Core deletes their values). The Phase 5 rows (AD-025 §3, §16)
#: create or merge vertices by a rule the Core applies: midpoint splits (Split, Edge Connect, Loop
#: Insert: the edge blend), the group average (Collapse; the symmetric snap moves positions only), the
#: cap copies (Extrude: `add_vertex(origin=((v, 1.0),))`), the Knife (edge blend; interior points the
#: barycentric origin picked with them, `split_face(origins=...)`; the symmetric replay at the mapped t
#: with the mirrored origins) and the mirror copy (layers through the index map, v -> H·v).
LAYER_SAFE_OPERATIONS: Mapping[Any, tuple] = MappingProxyType(
    {
        CContext.VERTEX_CONNECT: (apply_connect_vertices, coordinate_vertex_connect),
        commands.DELETE: (apply_removal, coordinate_delete),
        commands.DISSOLVE: (apply_removal, coordinate_dissolve),
        commands.DISSOLVE_NO_CLEANUP: (apply_removal, coordinate_dissolve_no_cleanup),
        commands.CAP: (apply_cap, coordinate_cap),
        # AD-025 Phase 5 (2026-10-27)
        CContext.SPLIT: (Mesh.split_edge, coordinate_split),
        CContext.EDGE_CONNECT: (apply_connect_edges, coordinate_edge_connect),
        commands.LOOP_INSERT: (apply_connect_edges, coordinate_edge_connect),
        CContext.KNIFE: (resolve_cross_face, coordinate_knife),
        commands.COLLAPSE: (apply_collapse, coordinate_collapse),
        commands.EXTRUDE: (ExtrudeTool, plan_extrude),
        # 2026-10-29: Inset's new vertices are copies of their outline vertex (`add_vertex(origin=((v, 1.0),))`).
        commands.INSET: (build_inset, plan_symmetric_inset),
        # 2026-10-29: Bevel's new vertices are copies of the vertex they grew from.
        commands.BEVEL: (build_bevel, plan_symmetric_bevel),
        # A new mesh from a layered one (AD-025 §4.3): its layers through the index map, v -> H·v.
        "mirror_copy": (mirror_mesh, mirror_mesh),
        # A frame change (AD-025 §4.3): positions p -> to_world(p), vector values v -> s·R·v; one
        # function for plain and symmetric meshes (the symmetry plane moves with `axis`).
        commands.APPLY_TRANSFORM: (apply_placement, apply_placement),
        # AD-031 P2: Attach appends whole meshes; every source layer becomes a new layer (targets mapped by the
        # placements' linear part, weights merged unchanged), the destination's targets get the default for the new
        # points; one function for plain and symmetric destinations (the definition is never edited, D4).
        commands.ATTACH: (append_objects, append_objects),
        commands.ATTACH_TAKE_LOOK: (append_objects, append_objects),
        "attach_objects": (append_objects, append_objects),
        # AD-031 P3: Detach copies every layer of the extracted points into the new mesh by identity (same infos, same
        # values) and removes the faces from the source like Delete (the Core deletes the values of removed points);
        # one function for plain and symmetric sources (the symmetric deletion is Delete's coordinator).
        commands.DETACH: (extract_faces, extract_faces),
        "detach_faces": (extract_faces, extract_faces),
        # AD-031 P4: Weld merges selected points through `collapse_elements`, whose group rule writes the per-layer
        # group mean (W7, H3); no vertex is created. P6 (P6-a/d): under a definition the coordinator welds the
        # selection and its image as whole groups with the same rule (the snap moves positions only).
        commands.WELD: (weld, coordinate_weld),
        "weld_vertices": (weld, coordinate_weld),
        # AD-031 P5: Bridge adds faces between existing points only - no vertex is created or removed, so every layer
        # value stays as it is; P6-c/d: the symmetric coordinator adds the mirror quads the same way.
        commands.BRIDGE: (bridge, coordinate_bridge),
        "bridge_borders": (bridge, coordinate_bridge),
    }
)

#: Keys of `LAYER_SAFE_OPERATIONS` that are `Application` methods, not command constants.
_DECLARED_METHODS = frozenset({"mirror_copy", "attach_objects", "detach_faces", "weld_vertices", "bridge_borders"})

NON_MESH = "non-mesh"
POSITION_ONLY = "position-only"
DECLARED = "declared"
MORPH = "morph"  # the target lifecycle, weight and view keys (`mirai.morph_targets`): they handle layers
RESOLVED = "resolved"  # gated where the operation is resolved (C: the context)
#: AD-028 §8.6: the rig, pose and weight commands (`commands.RIG_COMMANDS`, `controllers.skeleton`): like MORPH they
#: handle the weights layer themselves (the bones live on the Scene, the weights through `skin_weights`).
RIG = "rig"
LOCKED = "locked"

_NON_MESH_COMMANDS = (
    commands.SET_VERTEX_MODE, commands.SET_EDGE_MODE, commands.SET_FACE_MODE, commands.SET_OBJECT_MODE,
    commands.UNDO, commands.REDO, commands.CANCEL, commands.CLEAR_SELECTION,
    commands.SELECT, commands.SELECT_ADD, commands.SELECT_REMOVE, commands.SELECT_TOGGLE,
    *commands.SELECT_DRAG_COMMANDS, commands.LASSO_ARM,
    commands.SELECT_GROW, commands.SELECT_SHRINK, commands.SELECT_LINKED, commands.LOOP_GROW, commands.LOOP_SHRINK,
    commands.LOOP_NEXT, commands.LOOP_PREVIOUS, commands.EDGE_LOOP, commands.EDGE_RING, commands.BORDER_SELECT,
    commands.CONSTRAIN_AXIS_X, commands.CONSTRAIN_AXIS_Y, commands.CONSTRAIN_AXIS_Z,
    commands.CONSTRAIN_PLANE_XY, commands.CONSTRAIN_PLANE_XZ, commands.CONSTRAIN_PLANE_YZ,
    commands.TOGGLE_TRANSFORM_SPACE, commands.CONSTRAINT_MODE_TOGGLE, commands.GIZMO_SIZE_CYCLE,
    commands.PINCH_DIRECTION_CYCLE,  # a sticky gesture setting, never mesh data
    commands.PIVOT_PLACE,  # app state: the Working Pivot is a point, never mesh data
    commands.ORBIT, commands.PAN, commands.ZOOM, commands.TOGGLE_ORTHO,
    commands.CYCLE_DISPLAY_MODE, commands.TOGGLE_WIREFRAME_OVERLAY, commands.SET_SHADED,
    commands.SET_FLAT_SHADED, commands.SET_WIREFRAME, commands.TOGGLE_REGION_TINT,
    commands.TOGGLE_REFERENCE_GHOST, commands.CYCLE_LIGHT_PRESET, commands.TOGGLE_LIGHT_SPACE,
    commands.LOOK_ROW_PREV, commands.LOOK_ROW_NEXT, commands.LOOK_VALUE_DEC, commands.LOOK_VALUE_INC,
    commands.LOOK_VALUE_DEC_FINE, commands.LOOK_VALUE_INC_FINE, commands.LIGHT_DRAG,
    # window commands (context "window", AD-013 addendum 2026-10-28): `Application` never resolves them; the
    # app methods a window hook calls (add_primitive, mirror_copy, ...) are gated on their own
    *sorted(commands.WINDOW_COMMANDS),
    # object level: placement, state and objects, never a mesh's content (Delete in `4` removes objects)
    commands.CLEAR_TRANSFORM, commands.TOGGLE_REFERENCE,
    # Outliner (2026-11-07): visibility and groups are object state; Duplicate copies whole meshes and refuses
    # point layers at its own site
    *commands.OBJECT_MANAGEMENT_COMMANDS,
    # the symmetry definition, mask, hide and saved regions are not layer data
    commands.SYMMETRY_CYCLE, commands.MASK_TOGGLE, commands.MASK_INVERT, commands.MASK_CLEAR,
    commands.GROUP_MASK_TOGGLE, commands.HIDE_SELECTION, commands.ISOLATE_SELECTION, commands.SHOW_ALL,
    commands.HIDE_HALF,
    commands.REGION_NEXT, commands.REGION_PREV, commands.REGION_NEW, commands.REGION_NAME, commands.REGION_ADD,
    commands.REGION_REMOVE, commands.REGION_SELECT, commands.REGION_SELECT_ADD, commands.REGION_ISOLATE,
    commands.REGION_MASK, commands.REGION_DELETE, commands.REGION_CLICK,
    commands.SOFT_TOGGLE, commands.SOFT_RADIUS_UP, commands.SOFT_RADIUS_DOWN, commands.SOFT_CURVE_CYCLE,
    commands.SOFT_METRIC_CYCLE, commands.SOFT_CURVE_SHAPE_ROUNDER, commands.SOFT_CURVE_SHAPE_SHARPER,
    commands.SOFT_BANDS_TOGGLE, commands.SOFT_VIEW_MODE_CYCLE, commands.SOFT_LOOK_CYCLE,
    commands.SOFT_FLOW_LOOP, commands.SOFT_FLOW_RING,
    # GUI Phase A3: the weight view only shows (the Soft face-shading sink)
    commands.WEIGHT_VIEW_TOGGLE,
    commands.SUBD_CYCLE_VIEW, commands.SUBD_LEVEL_1, commands.SUBD_LEVEL_2, commands.SUBD_LEVEL_3,
    commands.SUBD_TOGGLE_CAGE_DEPTH, commands.SUBD_CYCLE_SECONDARY,
)

#: Positions only (AD-025 §4.3 edit rule; contract test: layers bit-identical afterwards). In `4`,
#: W/E/R are the object gesture (placement only).
_POSITION_ONLY_COMMANDS = (
    commands.MOVE, commands.ROTATE, commands.SCALE, commands.TWEAK, commands.LOOP_SLIDE,
    commands.SURFACE_SLIDE, commands.SMOOTH, commands.RELAX, commands.INFLATE, commands.PINCH, commands.RESYMMETRIZE,
    commands.SEAM_TO_PLANE,
)

#: Locked: constants no `Application` path handles (fail-closed). Phase 5 lifted the H1 locks.
_LOCKED_COMMANDS = (commands.SPLIT_EDGE, commands.ARTICULATION_RESTORE)

#: The Knife session's keys act only inside a session, which is gated where it starts (`C`,
#: `CContext.KNIFE`); outside one they change nothing.
_KNIFE_SESSION_COMMANDS = (commands.KNIFE_COMMIT, commands.KNIFE_LIFT, commands.KNIFE_MIRROR_VARIANT)
#: AD-037 Phase 2: the Paint Room's brush settings (view state; the strokes write pixels, no mesh data).
_PAINT_SESSION_COMMANDS = (commands.PAINT_OPACITY_UP, commands.PAINT_OPACITY_DOWN)
#: Brush Mode M1: the toggle is view state; the four brush keys are resolved by the mode's session, which arms each stroke
#: under the gates of the brush's classic command (Smooth / Relax / Inflate / Pinch, position-only, `Application._stroke_refusal`).
_BRUSH_SESSION_COMMANDS = (commands.BRUSH_MODE_TOGGLE, *commands.BRUSH_COMMANDS)

_MORPH_COMMANDS = (
    commands.MORPH_NEW, commands.MORPH_RENAME, commands.MORPH_DELETE, commands.MORPH_EDIT_TOGGLE,
    commands.MORPH_WEIGHT_UP, commands.MORPH_WEIGHT_DOWN, commands.MORPH_WEIGHT_UP_FINE,
    commands.MORPH_WEIGHT_DOWN_FINE, commands.MORPH_WEIGHT_FULL, commands.MORPH_WEIGHT_ZERO,
    commands.MORPH_WEIGHT_DRAG, commands.MORPH_NEXT, commands.MORPH_PREVIOUS,
)

#: Commands whose target meshes are not the edit mesh: checked at their own site with every mesh
#: they change (Apply transform bakes every placed object of the selection, F-7; Attach writes the edit mesh from
#: every selected source, AD-031), not at dispatch.
PER_TARGET_COMMANDS = frozenset({commands.APPLY_TRANSFORM, *commands.ATTACH_COMMANDS})

#: Command constant -> class. Declared commands are the command keys of `LAYER_SAFE_OPERATIONS`.
COMMAND_CLASSES: Mapping[str, str] = MappingProxyType(
    {
        **{c: NON_MESH for c in _NON_MESH_COMMANDS},
        **{c: POSITION_ONLY for c in _POSITION_ONLY_COMMANDS},
        **{c: NON_MESH for c in _KNIFE_SESSION_COMMANDS},
        **{c: NON_MESH for c in _PAINT_SESSION_COMMANDS},
        **{c: NON_MESH for c in _BRUSH_SESSION_COMMANDS},
        **{c: LOCKED for c in _LOCKED_COMMANDS},
        **{c: MORPH for c in _MORPH_COMMANDS},
        **{c: RIG for c in commands.RIG_COMMANDS},
        commands.CONNECT: RESOLVED,
        **{c: DECLARED for c in LAYER_SAFE_OPERATIONS if isinstance(c, str) and c not in _DECLARED_METHODS},
    }
)

#: Resolved `C` context -> class (the declared one is in `LAYER_SAFE_OPERATIONS`).
CONTEXT_CLASSES: Mapping[CContext, str] = MappingProxyType(
    {
        CContext.SPLIT: DECLARED,
        CContext.EDGE_CONNECT: DECLARED,
        CContext.KNIFE: DECLARED,
        CContext.VERTEX_CONNECT: DECLARED,
        CContext.NONE: NON_MESH,  # resolves to no operation
    }
)

#: Public `Application` methods that can reach a mesh change or build a mesh from another -> how they
#: are gated. "commands": through the command classes above (key / pointer / dispatch paths);
#: "new mesh": a new ID space without layers, or a file that restores its own layers; "host": the
#: external-host entry, which gets the Core backstop (AD-025 §4.4); "non-mesh": objects / pairs only;
#: DECLARED: in `LAYER_SAFE_OPERATIONS` (mirror copy, since Phase 5).
METHOD_CLASSES: Mapping[str, str] = MappingProxyType(
    {
        "dispatch_command": "commands",
        "key_press": "commands",
        "key_release": "commands",
        "pointer_drag": "commands",
        "pointer_motion": "commands",
        "pointer_release": "commands",
        "pointer_scroll": "commands",
        "set_ctrl_held": "commands",
        "add_primitive": "new mesh",
        # AD-050: „Bild einfrieren“ builds a new object from the face-mesh frame (a new ID space, no layers)
        "freeze_face_mesh": "new mesh",
        # AD-033: a new eye (a generated shell, no layers); its values may rebuild that shell (a new ID space, no
        # layers - an eye is never edited by hand); the iris image is the texture path and the fit values only
        "add_eye": "new mesh",
        "set_eye": "new mesh",
        "set_eye_iris_image": "non-mesh",
        # Eye LookDev phase 5: the import writes an image file and sets texture, fit and height source; the reset of
        # the iris values never changes the shell's shape
        "import_eye_iris": "non-mesh",
        "reset_eye_iris": "non-mesh",
        "add_reference": "new mesh",
        "import_obj": "new mesh",
        "init_scene": "new mesh",
        "load_scene": "new mesh",
        "apply_mesh_change": "host",
        # AD-029: a ZBrush return - positions only (same topology, layers keyed by VertexId stay valid) or a new object
        "apply_goz_return": "host",
        "pair_selected": "non-mesh",
        "break_mirror_pairs": "non-mesh",
        "resync_mirror_pairs": "non-mesh",
        "mirror_copy": DECLARED,
        # AD-031 P2: the destination and every source mesh, checked at its own site
        "attach_objects": DECLARED,
        # read-only: what Attach would do (the scan sees `key_text`, merged by name with a mutating method)
        "attach_plan": "non-mesh",
        # AD-031 P3: the edit mesh's faces into a new object, checked at its own site; the plan and the seed read only,
        # Select Linked changes the selection only
        "detach_faces": DECLARED,
        "detach_plan": "non-mesh",
        "linked_seed": "non-mesh",
        "select_linked": "non-mesh",
        # AD-031 P4: Weld on the edit mesh, checked at its own site; the plan and the default distance read only
        "weld_vertices": DECLARED,
        "weld_plan": "non-mesh",
        "weld_default_threshold": "non-mesh",
        # AD-031 P5: Bridge on the edit mesh, checked at its own site; the plan reads only
        "bridge_borders": DECLARED,
        "bridge_plan": "non-mesh",
        # Outliner: refuses a mesh with point layers at its own site (`ObjectController.duplicate_selected`)
        "duplicate_objects": "non-mesh",
        # AD-030 outliner: a bone's name only (`RigCommand`, no mesh change; the scan sees the name `rename_bone` of the
        # controller, whose sibling `delete_bone` does rewrite weights)
        "rename_bone": "non-mesh",
        # AD-030: the eye on bones sets `Bone.hidden` (a `RigCommand`, no mesh change)
        "set_bones_hidden": "non-mesh",
        # Bone tool 01 (2026-11-17): the chain tool and bone edits change the rig only (a `RigCommand` each); a bone's
        # delete and the two weight values rewrite weights themselves, as their keys do (RIG, like BONE_DELETE)
        "bone_chain_blocker": "non-mesh",
        "bone_edit_blocker": "non-mesh",
        "bone_align_blocker": "non-mesh",
        "align_bone_to_object_axis": "non-mesh",
        "start_bone_chain": "non-mesh",
        "end_bone_chain": "non-mesh",
        "edit_bone": "non-mesh",
        "delete_bone": RIG,
        "fill_weights_value": RIG,
        "set_weight_value": RIG,
        # AD-041 (slice 2): "Aufräumen" rewrites the weights layer itself (one recording, the write rule), as the weight
        # values do; the Weight Room's strokes come through the pointer paths ("commands"), its brush is view state
        "clean_weights_value": RIG,
        # AD-041 slice 4: "Knochen spiegeln" changes the rig only (a `RigCommand`); "Gewichte spiegeln" rewrites the weights
        # layer itself (one recording, the write rule), as "Aufräumen" does; the blockers and the pair text only read
        "mirror_bones": "non-mesh",
        "bone_mirror_blocker": "non-mesh",
        "bone_pair_text": "non-mesh",
        "mirror_weights_value": RIG,
        "weights_mirror_blocker": "non-mesh",
        # AD-036: links of rigid parts change `SceneObject.bone` only (an `ObjectLinkCommand`, no mesh change); the
        # blocker reads only
        "link_selected_to_bone": "non-mesh",
        "unlink_selected": "non-mesh",
        "bone_link_blocker": "non-mesh",
        # AD-043 slice 2: lid controls change the rig only (a `RigCommand`; the capture's companion writes view state) and
        # the sliders are view state; the blockers and the state only read
        "set_lid_value": "non-mesh",
        "assign_lid_bones": "non-mesh",
        "clear_lid_control": "non-mesh",
        "capture_lid_closed": "non-mesh",
        "mirror_lid_control": "non-mesh",
        "lid_capture_blocker": "non-mesh",
        "lid_mirror_blocker": "non-mesh",
        "lid_state": "non-mesh",
        # AD-048 slice 3: the lid follow is rig data (a `RigCommand`); its preview is view state
        "set_lid_follow": "non-mesh",
        "preview_lid_follow": "non-mesh",
        # AD-043 slice 3: the panel's reset of a lid bone's manual turn (the pose, view state) and the eye-weight count (reads)
        "reset_bone_pose": "non-mesh",
        "lid_eye_weight_counts": "non-mesh",
        # AD-044 slice 2: jaw controls change the rig only (a `RigCommand`; the capture's companion writes view state), the
        # „Öffnen“ values and the curve preview are view state; the blocker and the state only read
        "set_jaw_value": "non-mesh",
        # AD-053 §23.3: the head's turn, nod and tilt are view state
        "set_head_value": "non-mesh",
        "reset_head": "non-mesh",
        "head_ready": "non-mesh",
        "prepare_head": RIG,
        "head_bone": "non-mesh",
        "head_channel": "non-mesh",
        "jaw_value": "non-mesh",
        "jaw_state": "non-mesh",
        "assign_jaw_bone": "non-mesh",
        "clear_jaw_control": "non-mesh",
        "capture_jaw_open": "non-mesh",
        "jaw_capture_blocker": "non-mesh",
        "set_jaw_curve": "non-mesh",
        "preview_jaw_curve": "non-mesh",
        # AD-025 Phase 3: the target lifecycle (one layer-only Undo step each) and the editing view
        "create_morph_target": MORPH,
        "rename_morph_target": MORPH,
        "delete_morph_target": MORPH,
        "edit_morph_target": MORPH,
        "leave_morph_target": MORPH,
        # Manu 2026-11-16: "In Basis backen" - the shown mix becomes the rest shape and the weights go to 0 % in one Undo
        # step; the morph controller rewrites positions and layers itself (and refuses in a target's editing view)
        "bake_morph_mix": MORPH,
        # Manu 2026-12-03: isolate a part of a target - reset runs on the editing view (positions written as offsets by the
        # view's own translation), split writes a new layer and moves offsets on the base (it returns there first)
        "reset_morph_selection": MORPH,
        "split_morph_selection": MORPH,
        # Manu 2026-12-03: an OBJ becomes a new target (a layer-only step, like New; refuses in the editing view)
        "import_morph_target": MORPH,
        # AD-045 §6 "Folgt:": links a target to a lid / the jaw - one layer-only Undo step on the base, like Rename
        "set_morph_driver": MORPH,
    }
)

#: Status text per locked key (`PROVISIONAL`).
_LABELS: Mapping[Any, str] = MappingProxyType(
    {
        CContext.SPLIT: "Split",
        CContext.EDGE_CONNECT: "Connect Edges",
        CContext.KNIFE: "Knife",
        commands.EXTRUDE: "Extrude",
        commands.INSET: "Inset",
        commands.BEVEL: "Bevel",
        commands.COLLAPSE: "Collapse",
        commands.LOOP_INSERT: "Loop Insert",
        "mirror_copy": "Mirror copy",
        commands.ATTACH: "Attach",
        commands.ATTACH_TAKE_LOOK: "Attach",
        "attach_objects": "Attach",
        commands.DETACH: "Detach",
        "detach_faces": "Detach",
        commands.WELD: "Weld",
        "weld_vertices": "Weld",
        commands.BRIDGE: "Bridge",
        "bridge_borders": "Bridge",
    }
)


def layer_refusal(key: Any) -> str | None:
    """The refusal text for `key` (a command constant, a `CContext` or a method name) on a mesh with
    point layers; None = allowed. Unknown keys are refused (fail-closed)."""
    if key in LAYER_SAFE_OPERATIONS:
        return None
    if isinstance(key, CContext):
        cls = CONTEXT_CLASSES.get(key)
    else:
        cls = COMMAND_CLASSES.get(key)
        if cls is None:
            cls = METHOD_CLASSES.get(key)
    if cls in (NON_MESH, POSITION_ONLY, RESOLVED, MORPH, RIG, "commands", "new mesh", "host", "non-mesh"):
        return None
    label = _LABELS.get(key, getattr(key, "name", None) or str(key))
    return f"{label}: locked while this mesh has morph targets"


#: AD-028 §8.6 (S8): declared operations whose rule holds for vector layers only. Mirror copy: a copy bound to the
#: same bones would deform mirrored geometry with the source side's bones - deterministic but wrong for any
#: off-centre bone - so a source with a weights layer is refused until bones can be mirrored
#: (`object_mirror.mirror_mesh` raises as the backstop).
VECTOR_ONLY_OPERATIONS = frozenset({"mirror_copy"})


def kind_refusal(key: Any, meshes) -> str | None:
    """The kind-aware part of the gate (AD-028 §8.6): the refusal text if `key` is declared for vector layers only
    and one of `meshes` has a weights layer; None otherwise. Pure."""
    if key not in VECTOR_ONLY_OPERATIONS:
        return None
    if not any(_has_weights_layer(mesh) for mesh in meshes):
        return None
    label = _LABELS.get(key, str(key))
    return f"{label}: locked while this mesh has skin weights (bones cannot be mirrored yet)"


def _has_weights_layer(mesh) -> bool:
    return any(mesh.point_layer_info(lid).kind is LayerKind.WEIGHTS for lid in mesh.point_layer_ids())


#: AD-028 §7.1: the classes that change a mesh's positions or topology - refused on a posed, bound edit mesh
#: (the stage-7 policy reads them through `edits_positions_or_topology`). Apply transform keeps the world shape of
#: the pose (§3.2) and stays allowed.
_EDITING_CLASSES = frozenset({POSITION_ONLY, DECLARED, RESOLVED, LOCKED})
_EDITING_METHODS = frozenset({"apply_mesh_change", "apply_goz_return"})


def edits_positions_or_topology(key: Any) -> bool:
    """True if `key` (a command constant, a `CContext` or a method name) changes positions or topology by the gate's
    classification: position-only, declared, resolved (`C`) and locked - except Apply transform - and the host
    method `apply_mesh_change`. Unknown keys count as editing (fail-closed)."""
    if key == commands.APPLY_TRANSFORM:
        return False
    if key in _EDITING_METHODS:
        return True
    if isinstance(key, CContext):
        return key is not CContext.NONE
    cls = COMMAND_CLASSES.get(key)
    if cls is None:
        cls = METHOD_CLASSES.get(key)
    if cls is None:
        return True
    return cls in _EDITING_CLASSES


# -- the editing view of a morph target (AD-025 §15, H4: shape edits on the view, topology on the base) --

#: Non-mesh commands that still write mesh data (the symmetry definition, saved regions) or leave the
#: component level (mode `4` and the object commands): base only.
_VIEW_BASE_ONLY = frozenset(
    {
        commands.SYMMETRY_CYCLE, commands.SEAM_TO_PLANE, commands.REGION_NEW, commands.REGION_NAME,
        commands.REGION_ADD, commands.REGION_REMOVE, commands.REGION_DELETE, commands.SET_OBJECT_MODE,
        commands.CLEAR_TRANSFORM, commands.TOGGLE_REFERENCE,
        *commands.OBJECT_MANAGEMENT_COMMANDS,
    }
)
#: Methods that run on the view: the host entry (positions are written as offsets, the rest is reverted
#: by `TargetView.translate`), scene loads (they close the view) and the morph methods.
_VIEW_METHODS = frozenset({"init_scene", "load_scene", "apply_mesh_change"})
#: AD-028 §8.2: on the editing view the pose commands run (view state); the bone and weight commands are base-only.
_VIEW_RIG_ALLOWED = frozenset(
    {commands.POSE_MODE, commands.POSE_TOGGLE_REST, commands.POSE_RESET_BONE, commands.BONE_NEXT, commands.BONE_PREVIOUS}
)

_VIEW_HINT = "on the base only (Tab returns to it)"


def view_refusal(key: Any) -> str | None:
    """The refusal text for `key` while the edit object is a morph target's editing view; None =
    allowed. Allowed: non-mesh and position-only commands, the morph keys, and `_VIEW_METHODS`.
    Everything else - every topology operation (declared or not), Apply transform, the base-only
    commands above, unknown keys - is refused (fail-closed)."""
    if isinstance(key, CContext):
        cls = None if key is CContext.NONE else LOCKED
    else:
        cls = COMMAND_CLASSES.get(key)
        if cls is None:
            cls = METHOD_CLASSES.get(key)
    if key in _VIEW_BASE_ONLY:
        cls = LOCKED
    if cls == RIG:
        cls = NON_MESH if key in _VIEW_RIG_ALLOWED else LOCKED
    if cls in (NON_MESH, POSITION_ONLY, MORPH, "commands") or key in _VIEW_METHODS or key is CContext.NONE:
        return None
    label = _LABELS.get(key, getattr(key, "name", None) or str(key))
    return f"{label}: {_VIEW_HINT}"
