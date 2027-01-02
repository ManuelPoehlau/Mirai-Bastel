# Mirai-Bastel Core V1 — Produktions-Freeze

**Status:** FROZEN (with authorized exceptions; see §7.1)
**Datum:** 2026-08-27
**Revidiert:** 2027-01-02 (AD-039 §29: `EyeLook.wrap`, format version 26); previously 2026-12-30 (AD-053 slice 4: `DriverSource`, `MorphDriver.second` / `combine`, kind `morph`, format version 25); previously 2026-12-28 (AD-053 slice 3: `core.animation` - `AnimationLayer`, `SampledTrack`, `Animation.layers` / `next_layer_id` -, format version 24); previously 2026-12-13 (AD-048 slice 1: the four gaze kinds in `DRIVER_KINDS` / `GAZE_DRIVER_KINDS`, `LidControl.upper_follow` / `lower_follow`, format version 23); previously 2026-12-07 (AD-045 slice 2: `MorphDriver`, `DRIVER_KINDS`, `PointLayerInfo.driver`, format version 22); previously 2026-12-06 (AD-037 Phase 5: `PaintLayer.channel`, `PaintStack.channel_layers` / `channels`, format version 21); previously 2026-12-05 (AD-046: `core.animation` - `Animation`, `Track`, `Key`, `Channel` -, `Scene.animation` checked, format version 20); previously 2026-12-04 (AD-044 slice 1: `JawControl`, `Rig.jaw_controls`, the rotation validator shared with `LidControl`, format version 19); previously 2026-12-03 (AD-043 slice 1: `LidControl`, `Rig.lid_controls`, the rig updates via `dataclasses.replace`, format version 18); previously 2026-11-24 (AD-039 §9 S6: `RegionLook`, `SceneObject.look_regions`, format version 17); previously 2026-11-24 (AD-039 §10 S7: `LookMaps`, `LookMaterial.maps`, format version 16); previously 2026-11-21 (AD-038 §18 LD-2: `LookMaterial`, `SceneObject.look`, format version 15); previously 2026-11-18 (AD-037 Phase 1d: `PaintLayer`, `PaintStack`, `SceneObject.paint`, format version 14); previously 2026-11-18 (AD-036 slice 1: `SceneObject.bone`, format version 13); previously 2026-11-17 (AD-035 M1: `EyeSpec.sclera_texture`, format version 12); previously 2026-11-16 (Eye LookDev phase 4: `EyeIris`, `EyeLook.iris`, format version 11); previously 2026-11-16 (Eye LookDev phase 3: `EyeLook`, `EyeSpec.look`, format version 10); previously 2026-11-15 (AD-033 eyes: `EyeSpec`, `SceneObject.eye`, format version 9); previously 2026-11-02 (AD-028 skeleton and skinning: the WEIGHTS point-layer kind, `PackedWeights`, `BoneId`, `core.rig`, `Scene.rig: Rig | None`, format version 7); previously 2026-10-29 (AD-026 face-corner UVs on the Mesh, `SceneObject.texture`, format version 6); previously 2026-10-24 (object material: `ObjectMaterial`, `SceneObject.material`, format version 4); previously 2026-10-23 (object mirror pairs: `MirrorPair`, `Scene.mirror_pairs`, format version 3); previously 2026-10-21 (AD-023 §9: Mesh change journal, `MeshDeltaCommand`, vertex → edge index); previously 2026-10-15 (AD-021 M0: Scene objects, `ObjectId`, `Selection.objects`, format version 2); previously 2026-10-14 (AD-SYM-05 SS1: weighted transforms in the Core loop, `params["influence"]`); previously 2026-10-06 (WP Delete/Dissolve: `Mesh.dissolve_vertex/dissolve_edges/dissolve_faces` and `delete_vertices/delete_edges/delete_faces` added); previously 2026-10-01 (AD-017 K1 `Mesh.split_face` extension added, WP-KNIFE-00); previously 2026-09-24 (AD-SYM-02 symmetric Move extension added, WP-SYM-01 Slice 2); previously 2026-09-24 (AD-SYM-01 SymmetryDefinition extension added); previously 2026-09-22 (AD-017 split_edge(t) extension added); previously 2026-09-17 (AP-05 `add_edge()` precedent added; previously 2026-09-04, ADR-001 precedent added)
**Grundlage:** Hardening-Phasen A–E + Gesamtarchitektur-Review

## 1. Entscheidung

`src/core/` wird nach Abschluss des Hardening- und Architektur-Reviews als **Core V1 eingefroren**.

Freeze bedeutet nicht, dass der Core niemals wieder geändert werden darf. Es bedeutet:

> Eine Änderung an `src/core/` benötigt ab jetzt eine konkrete neue Anforderung, die zeigt, dass der bestehende V1-Vertrag nicht ausreicht.

Zukünftige Systeme werden nicht vorsorglich in den Core eingebaut.

### §7.1 Authorized Exceptions (Precedent)

**Decision:** ADR-001 (2026-09-04, ACCEPTED)

Transform operations (`RotateOperation`, `ScaleOperation`) are promoted from experiments to `src/core/operations/transform.py` as authorized production extensions.

**Rationale:** These operations are fundamental modeling operations, not speculative future systems. They are production-grade (per Gate 2 classification) and belong in Core as first-class citizenship.

**Process for future exceptions:** Follow same analysis as ADR-001 (classify operation, justify promotion, document precedent).

**Decision:** AP-05 (2026-09-14, commit `50fbee8`)

`Mesh.add_edge()` is promoted from the topology experiment (Connect Edges' "kind v" / FreeConnect
case) to `src/core/mesh.py` as an authorized production extension — a minimal, public mutation
primitive for a free edge between two vertices without a shared face. Covered by an
architecture-contract test including error cases and invariants (`tests/test_core.py:128-165`).
Follows exactly the flow this document's own §7 (below) and `docs/architecture/ROADMAP.md §13`
describe: experiment demonstrated the need (Connect Edges' "kind v" case), finding documented, Core
extended, existing methods (`split_edge`/`connect_vertices`) left unchanged.

**Decision:** AD-017 (2026-09-22)

`Mesh.split_edge(edge_id, t=0.5)` is extended with an optional `t` parameter (default 0.5,
bit-identical to the existing midpoint behaviour). Rationale: Knife mode makes non-midpoint splits
the normal case; the documented "splits at the midpoint" contract would otherwise misrepresent the
result; the rigging experiment's midpoint-matching fallback (FINDINGS-3C, 3C-2) fails for t ≠ 0.5,
leaving the (edge, t) pair as the reliable provenance path (AD-017 B5/B1b). Backward compatible:
all callers that call `split_edge(eid)` are unaffected. Covered by new contract tests in
`tests/test_core.py`. `Mesh.add_edge()` retained unchanged; no active production consumer after
strip Connect was rejected; retained for potential future construction/curve work (AD-017 §13).

**Decision:** AD-SYM-01 (2026-09-24, WP-SYM-01 Slice 1)

`Mesh` gains a `symmetry_definition: SymmetryDefinition | None` attribute (`src/core/mesh.py`) —
Plane (point + unit normal) and a declared set of Seam `EdgeId`s, default `None` ("symmetry off").
Authorized by `docs/architecture/AD-SYM-01-SYMMETRY-DEFINITION-STORAGE.md` (DECIDED): the
Definition is bound to the Mesh's own ID space and must not outlive a Mesh replacement or
desynchronize from an Undo — both already hold for Mesh's own containers, neither holds for a
Scene-level location (measured regression in AD-SYM-01 §1.1). `export_state()`/`load_state()` gain
an additive, optional `"symmetry"` key (no `FORMAT_VERSION` bump; `state.get("symmetry")` so a dict
without the key still loads); `MeshStateCommand` therefore carries the Definition through Undo/Redo
without any new History machinery (AD-SYM-02 §5). Mesh stores this declaration only — it does not
interpret it; Correspondence-Ableitung and State-Aggregation live in `src/mirai/symmetry.py`
(outside the frozen Core, same placement rationale as `scene_factory.py`/`mesh_geometry.py`,
AD-008). Covered by `tests/test_symmetry.py` (storage/roundtrip, the AD-SYM-01 §1.1 regression case,
all four Correspondence states, all Symmetry State outcomes) and a roundtrip regression added to
`tests/test_scene_serialization.py`. No operation, tool, or Undo/Redo *behavior* for the Definition
itself in this slice (Definition is set directly, e.g. `mesh.symmetry_definition = ...`) — that is
explicitly out of scope for WP-SYM-01 Slice 1.

**Decision:** AD-SYM-02 (2026-09-24, WP-SYM-01 Slice 2)

`Operation` (`src/core/operation.py`) gains `supports_symmetry: bool = False`, a class attribute
following the same precedent as `description` — an Operation-level statement, not touching the
lifecycle, abstractly queryable before any `begin()` and even without an instance. `MoveOperation`
overrides it to `True`; `RotateOperation`/`ScaleOperation` keep the default `False` (symmetric
Rotate/Scale is explicitly out of scope for this slice). Authorized by
`docs/architecture/AD-SYM-02-SYMMETRIC-OPERATION-HISTORY-CONTRACT.md` (DECIDED) §2.3.

`VertexTransformOperation._on_update()` (`src/core/operations/transform.py`) additionally passes
`vertex_id=vid` into `_transform_position()` — the one minimal extension of the shared Move/
Rotate/Scale loop needed for per-vertex differentiation (analogous to the existing `self._weights`
soft-selection placeholder). `RotateOperation`/`ScaleOperation` are unaffected (both already accept
arbitrary kwargs via `**_`); only `MoveOperation` (`src/core/operations/move.py`) uses it, to apply
one of three vertex-category deltas per AD-SYM-02 §2.4: directly selected vertices get the plain
`delta`; mirrored partner vertices (inferred via `mirai.symmetry.vertex_correspondence()`, resolved
by `MoveTool` before `begin()`, never a vertex already part of the Artist's explicit selection — see
`core/operations/move.py` module docstring for the full edge-case rationale) get the delta *vector*
reflected across `plane_normal` (`d' = d - 2*(d·n)*n`); Seam vertices among the selected get the
delta projected onto the plane (`d_proj = d - (d·n)*n`, INV-2). The symmetry context travels through
the existing, unmodified `OperationContext.params["symmetry"]` (same channel `pivot` already uses,
AD-SYM-02 §2.2) — no new field on `OperationContext`, no `MirrorResult` structure, no History
extension: one symmetric Move is still exactly one `Operation` instance and exactly one History
entry (AD-SYM-02 §2.1, already guaranteed by the existing `Operation.commit()` contract). Covered by
`tests/test_symmetric_move.py` (mirrored-delta math, the mirror invariant held after the move,
multi-update incrementality, single History entry + Undo/Redo across both sides, Cancel restoring
both sides exactly, Seam projection staying exactly on the plane, the unaffected no-symmetry
regression case, the explicit-both-sides-selected edge case, and the `supports_symmetry` flag) plus
`SymmetricMoveIntegrationTests` in `tests/test_tool_integration.py` (same behavior through the real
`MoveTool`/`Application` pipeline, not just the Operation layer). `mirai.symmetry` additionally gains
`mirrored_selection()` (pure function, no cache, AR-1) — covered by `TestMirroredSelection` in
`tests/test_symmetry.py`.

**Decision:** AD-017 K1 (2026-10-01, WP-KNIFE-00)

`Mesh.split_face(face_id, v_a, v_b, positions=())` is added to `src/core/mesh.py` as an authorized production
extension — one additive primitive that splits a face along a path `v_a → positions… → v_b` (the B2c sketch of
`docs/research/topology/KNIFE_FACE_CUT_DISCOVERY.md` §3). Rationale: the Artist KEEP'd the Q5 face constructions
(notch, closed shape, loop at a point) and chose K1 for the One Knife (Manu, 2026-10-01); the public API can build
them only by face surgery in the tool (`remove_face` + `add_vertex` + `add_face`), which contradicts AD-017 B5 and
the V1_SPEC mutation-layer principle; a primitive that knows the parent face, the path and both sides is also the
natural provenance hook (ARCH-02). With `positions == ()` it is bit-identical to `connect_vertices` (one documented
refusal more: a chord that is already an edge of another face). The accepted contract and the freeze-rule table are
in `docs/architecture/AD-017_FINAL_DECISIONS_2026-09-22.md`, Addendum 2026-10-01. Covered by the `test_split_face_*`
contract tests in `tests/test_core.py` (ID continuity, `connect_vertices` twin, notch, unchanged mesh incl. allocator
counters on every error, winding, both argument orders, serialization and `MeshStateCommand` Undo/Redo round trips,
symmetry definition untouched) and by `experiments/knife_oracle/tests/test_split_face_equivalence.py` (same faces as the Lab
stand-ins on grid, cube and head). `connect_vertices` and `split_edge` unchanged; no new `Operation`, no
serialization change.

**Decision:** AD-SYM-02 §2.4 follow-up (2026-10-03, WP-SYM-LAB-02 S2)

`RotateOperation`/`ScaleOperation` (`src/core/operations/transform.py`) become symmetric the same way
`MoveOperation` did, and flip `supports_symmetry` to `True` (both inherit it from a new private
intermediate class `_PivotTransformOperation(VertexTransformOperation)`; `Move`, `Operation`,
`OperationContext` and History are untouched). The symmetry context travels through the existing
`OperationContext.params["symmetry"]` (`plane_normal`, `mirrored_vertex_ids`, `seam_vertex_ids`, plus
`plane_point` — a pivot is a *position* and can only be mirrored with a plane point). Three vertex
categories, one interaction, one History entry: directly selected vertices get the ordinary transform
about the pivot; mirrored partners get the *conjugated intent* — rotation about mirror(pivot) around
mirror(axis) by −angle, scale about mirror(pivot) with factor b_i applied along mirror(b_i) (a
reflection reverses handedness), computed as `mirror(T(mirror(p)))` so the partner is the *bit-exact*
mirror of the source position (`mirai.symmetry` finds partners by exact position equality, AR-1; an
approximation would silently degrade a pair to UNPAIRED); Seam vertices get the ordinary transform,
projected exactly onto the plane afterwards. The Operation hard-codes no centroid: the pivot is
`params["pivot"]` (mirrored for partners) or, as before, the centroid of the affected vertices;
`RotateTool`/`ScaleTool` (shared `TransformTool._on_begin`, helper `resolve_symmetry()` in
`selection_helpers.py`, same resolution as `MoveTool.begin()`) pass the affected set (selection ∪
partners; an explicitly selected partner wins and the pair then moves as a rigid group) and, when no
pivot is given under symmetry, the centroid over selection ∪ partners (a single vertex turns about the
pair midpoint). *Superseded 2026-10-03 (Artist decision, WP-SYM-LAB-03 joint session, `src/mirai`
only, no Core change):* the default is now the centroid of the explicit selection, per side, mirrored
for the partners by the operation; fallback to selection ∪ partners when a seam vertex is affected and
the own centroid is off the plane (`selection_helpers.symmetric_default_pivot`). Seam contract (INV-2/INV-8): a Seam vertex stays on the plane only if the pivot is on
the plane AND rotation axis ∥ plane normal / scale is uniform or normal-aligned (normal is an
eigenvector of the scale matrix); otherwise the tool refuses *before the first motion* with the new
`SeamConstraintError` (the Operation raises the same error as a backstop, before touching any vertex).
Agent assumption: "on the plane / parallel" is decided with an absolute tolerance
`SEAM_TOLERANCE = 1e-9`, inside which the Seam result is projected exactly onto the plane (centroids
carry ~1e-17 rounding residue; the existing VIOLATED check is exact). Production behaviour is
unchanged: no symmetry can be switched on in the Production app, so `params` carries no `"symmetry"`
key and the maths is the previous code path (asserted in `tests/test_symmetric_transform.py`).
Covered by `tests/test_symmetric_transform.py` (bit-exact mirror equivalence over random axes/angles/
factors and 60 incremental updates with pivot on and off plane, oblique-plane tolerance case,
documented-formula equivalence, rotation sense for normal vs. in-plane axis, single vertex, rigid
explicit pair, Seam allow/refuse cases staying exactly on the plane, cancel/commit/Undo) and
`tests/test_symmetric_move.py` (flag flipped). Free pivots and a pivot UI remain out of scope.

**Decision:** WP Delete/Dissolve (2026-10-06, `docs/WP_DELETE_DISSOLVE_PLAN.md`)

Six additive removal primitives are added to `src/core/mesh.py` as an authorized production extension: the
preserving `dissolve_vertex(vertex_id)`, `dissolve_edges(edge_ids, *, cleanup)`, `dissolve_faces(face_ids, *,
cleanup)` and the destructive `delete_vertices(vertex_ids)`, `delete_edges(edge_ids)`, `delete_faces(face_ids)`.
Freeze rule (§7): (1) requirement — Delete/Dissolve on all three element levels in the Production app (Artist
decisions Manu 2026-10-06, plan §0.2); until now collapse was the only removal. (2) Not solvable with the public API:
no public operation removes an edge or a vertex, and merging faces through `remove_face` + `add_face` is the same face
surgery in the tool that AD-017 B5 / K1 ruled out. (3)/(4) Smallest extension: one internal planner
(`_region_outline` / `_plan_dissolve`, read-only, every precondition checked before the first mutation — on
`MeshError` the mesh incl. allocator counters is unchanged) and one apply step shared by all three dissolves; one
internal delete core shared by the three deletes. Decisions made while building (plan Status: "beim Bauen
entschieden"): `cleanup` is keyword-only without a default (the variant is a binding choice, §0.2.2, and part of the
public signature, never silent); the plan's `dissolve_edge(edge_id, cleanup)` became `dissolve_edges(edge_ids, *,
cleanup)` — atomic over a selection, because with per-edge cleanup the first edge can remove the endpoint the next
selected edge hangs on (two edges at a cube corner); for one edge it is the plan's operation. Vertex and Edge Delete
got own primitives (no public edge removal exists); Delete removes the given elements, their faces, every edge of
those faces that is left without a face (inner edges and former mesh-border edges alike) and vertices left without an
edge; edges still used by a remaining face stay as the hole border (plan §0.2.3 as clarified by Manu 2026-10-06: "a
floating edge goes"). `remove_face` keeps its V1 contract (edges stay). A dissolve that merges faces creates one new `FaceId`
per region (all region `FaceId`s become invalid); removing a 2-valent vertex creates one new `EdgeId` per chain and
keeps the neighbour face's `FaceId` (its boundary loses the vertex) — the exact inverse of `split_edge` up to the new
id. Each method documents its ID continuity in the docstring. `collapse_edge`, `remove_face` and every existing
method unchanged; the Symmetry Definition is not touched (symmetry behaviour is out of scope); no new `Operation`, no
serialization change; Undo/Redo through the existing `MeshStateCommand`. Covered by
`tests/test_core_delete_dissolve.py` (43: ID continuity, no-op, error with unchanged state incl. counters, the
2×2-grid cases (corner face, two faces), cube both variants, 3×3 loop to pure quads, shared chain, degenerate/existing-edge skips, hole and
self-touching regions, bowtie, winding, MeshStateCommand Undo/Redo + serialization round trip, symmetry definition
untouched) and `tests/test_application_delete_dissolve.py` (Production path).

**Note (docs only, no Core change):** *Superseded 2026-10-14 by the AD-SYM-05 entry below (the weighting moved into the
Core, the soft ops became thin subclasses of the Core ops, the F3 tripwires flipped); kept as the record.* WP-SOFT-01 S2a (2026-10-10, AD-020 Q2-D, review F3). `src/mirai/soft_selection`
(`SoftMoveOperation`, `SoftRotateOperation`, `SoftScaleOperation`) subclasses `VertexTransformOperation` from
`core.operations.transform` — the first `src/mirai` class that subclasses a Core `Operation`. It uses the protected
template-method hooks `_on_begin` / `_on_update` / `_transform_position` of that unexported class and the public
`pivot`, `vertex_ids` and `rotate_around_axis`; **no Core private member and no private helper**. What it relies on is
pinned by tripwire tests in `tests/test_soft_selection_ops.py` (AD-020 §13 F3), so a later Core edit — e.g. filling the
inert `_weights` soft-selection placeholder — fails loudly instead of silently double-weighting. This is "solvable
without a Core change" (§1), not "with the public API" (§7 step 2). Whether the weighting moves into the Core is the
promotion decision of AD-020 §12/§13 F4, after the S2c verdict.

**Decision:** AD-SYM-05 (2026-10-14, AD-SYM-04 slice SS1; Manu's go 2026-10-14 after review CLAUDE-001)

`VertexTransformOperation`, `MoveOperation`, `RotateOperation`, `ScaleOperation` (`src/core/operations/transform.py`,
`move.py`) read **`params["influence"]`**, the soft weights (`VertexId -> w`, `w` in (0, 1], keys exactly the op's vertex
set; `ValueError` otherwise, before anything is stored). Freeze rule (§7): (1) requirement — symmetric Soft Selection with
P-a (AD-SYM-04 Q-4, M-5 "Core opened once"); (2) not solvable without a Core change: the mirror logic of the transform
family and both seam checks live in the Core (AD-SYM-02 §1 "genau eine Stelle"), soft ops outside it would need a second
copy; (3) documented in AD-SYM-04 §4 and [AD-SYM-05](AD-SYM-05-WEIGHTED-TRANSFORMS-IN-CORE.md); (4) smallest extension: one
`params` key already in use, one new category key `falloff_seam_vertex_ids` inside the existing `params["symmetry"]`, the
inert placeholder blend `pos + w·(T(pos) − pos)` deleted, accumulated totals only where an absolute path needs them, **no
new public API** (`Mesh`, `Operation` lifecycle, `OperationContext`, History, `VertexTransformCommand`, topology untouched).
**Without the key every gesture is byte-identical to before** (the old loop; asserted by the existing Core suites and
`tests/test_weighted_transforms.py` T-2). With it each op weights its own parameter (Move `w·Δ`, Rotate `w·θ`, Scale
`1 + w(F − 1)`), then the category applies (plain / conjugate / selected seam / falloff seam); `w == 1` takes the unweighted
arithmetic. Rotate/Scale need `params["pivot"]`; a selected seam vertex must carry `w = 1`. **Documented deviation from
the incremental contract** (`core/operation.py`): Scale evaluates `w < 1` vertices, and Rotate/Scale evaluate falloff seam
vertices, absolutely from the `begin()` snapshot; a weighted Scale fixes the basis for the gesture, a weighted Rotate with
falloff seam vertices fixes the axis and refuses a non-finite angle — without weights nothing is accumulated or fixed. P-a:
falloff seam vertices slide in the plane and are exempt from both seam checks, which keep their scope (`seam_vertex_ids`).
Pair consistency (one weight per pair, opposite categories) is a caller precondition; the Core derives no correspondence.
`src/mirai/soft_selection/ops.py` migrated in the same commit (thin subclasses, M-b: label, symmetry backstop until SS2,
stale-ID filter, `weights`; no arithmetic); `scale_formula`/`"power"` left `src`. No visible behaviour change: the app still
refuses Soft + symmetry (AD-SYM-04 I-8) until SS2. Covered by `tests/test_weighted_transforms.py` (T-2, T-5–T-8 incl. the R-6
straddling fixtures), `tests/test_soft_selection_replay.py` (T-3: non-symmetric Soft bit-identical to Q2-D via a pure replay
function), the ported `tests/test_soft_selection_ops.py` (T-4, flipped tripwires) and the Mehlsack/S1 suites (T-9).

**Decision:** AD-021 M0 (2026-10-15, ARCH-01; Manu's go for M0 2026-10-15 after review CLAUDE-001)

The Scene holds objects. Freeze rule (§7): (1) requirement — a second object in the scene with a Reference state, later
per-object transform/pivot and multi-object editing (Artist decisions A-1…A-5); (2) solvable short-term in the App only
(A′), rejected because it builds a second scene model that the first save or multi-object editing must replace; (3)
documented in [AD-021](AD-021-OBJECT-COMPONENT-MODEL.md); (4) smallest extension per its §5.1–§5.3; (6) Manu's go.
`src/core/ids.py` gains `ObjectId` (an `ElementId` subclass so it reuses `IdAllocator`, AD-021 E-3; same contract:
monotonic, never reused, serialized with its counter). `src/core/scene.py` gains `SceneObject` (`id`, `name`, `mesh`,
`transform`, `pivot`, `state`), `ObjectState` (`NORMAL`/`REFERENCE`) and `ObjectTransform` (translation, rotation as a
3×3 matrix, one uniform `scale > 0`; only similarities are representable — Q-4; the rotation representation is the
agent's choice for E-1, `PROVISIONAL`, `ROTATION_TOLERANCE = 1e-9`); `Scene.objects` is a read-only view ordered by ID,
changed only through `add_object` / `remove_object` (returns the instance; the edit object is refused) /
`restore_object` (re-inserts the same instance and ID, only an ID this scene allocated); `Scene.edit_object_id` lives on
the Scene, validated, persisted (review R-3); `Scene.from_objects(...)` for loading. `Scene()` still starts with one
empty, editable object that is the edit object. **`Scene.mesh` becomes a compatibility property:** get = the edit
object's Mesh (fails loudly if it is missing), set = swap the edit object's Mesh, keeping ID, name, transform, pivot and
state (AD-SYM-01's swap semantics unchanged); today's assignment sites mean "load a new scene", which coincides with
one object (review R-4; M1 routes the app's scene load through an explicit scene reset). `src/core/selection.py` gains
`objects: set[ObjectId]` and `clear_objects()`; `_active_set()` maps `OBJECT` to `objects` (mode `4` was a silent
no-op); **`clear()` and `is_empty()` stay component-only** (review R-2). `src/core/serialization.py` writes format
**version 2** (`object_id_counter`, `edit_object`, `objects[]` with the unchanged `Mesh.export_state()` under `"mesh"`)
and still reads version 1 as one Normal identity object that is the edit object — the first migration, one read branch,
no engine (review R-15; V1_SPEC §12 and the module docstring updated in the same commit). Not touched: `Mesh`,
`Operation`, `OperationContext`, `HistoryStack`, `MeshStateCommand`, `VertexTransformCommand`, every operation; no app
behaviour (M1). Existing tests unchanged except the two that asserted a top-level `"mesh"` key
(`test_scene_serialization.py::…::test_reserved_subsystem_slots_present_and_null_in_v1`,
`test_core.py::test_ad001_serialization_roundtrip`). Covered by `tests/test_scene_objects.py` (default scene, `ObjectId`
never reused and typed, add/remove/restore keeps instance and order, edit object cannot be removed, accessor follows the
edit object, Mesh swap keeps state and placement, transform validation, `Selection.objects` with `clear()`/`is_empty()`
unchanged, P-1 as a Core test — one stack, two objects —, v2 round trip incl. dead IDs, v1 load, inconsistent v2 refused).

**Decision:** AD-023 §9 (2026-10-21; Manu 2026-10-21: "core freeze bedeutet nicht, dass er nicht verändert werden
darf. Bringen uns Veränderungen am Core einen deutlichen Gewinn, sind Core-Änderungen ein Muss.")

`Mesh` gains a **change journal**: `begin_change` / `end_change` (→ `MeshDelta`) / `rollback_change` / `revert_change` /
`release_change` / `apply_delta` / `watch` (`MeshWatch`), and `core.operations.MeshDeltaCommand` / `record_mesh_change`.
Freeze rule (§7): (1) requirement — a topology op and its Undo on 20k took 1-2 s (AD-023 §1); (2) not solvable outside the
Core without per-op touched-set declarations (AD-023 §4 risk) or whole-mesh snapshots; (3) documented in AD-023 §9;
(4) smallest extension: first-touch `_touch_*` hooks in the existing mutation methods, one apply path, a vertex → edge
index (internal), `symmetry_definition` becomes a property with the same get/set; (5) contract tests
`tests/test_mesh_change_journal.py`. **Public behaviour unchanged**: every query returns what it did (`vertex_edges` in
ascending ID order = the old scan's order under the new ascending-order invariant, which `load_state` now establishes);
`export_state` / `load_state` / `MeshStateCommand` unchanged in result. Whole existing Core suite green.

**Decision:** Object mirror pairs (2026-10-23; Manu's go for the recommended architecture of
[OBJECT_MIRROR_SYMMETRY_PROPOSAL](../research/symmetry/OBJECT_MIRROR_SYMMETRY_PROPOSAL.md), the M0 precedent above)

Freeze rule (§7): (1) requirement — two independent mesh objects (left/right eye) whose placements stay mirror images across a
world plane, persistent through Undo/Redo and save/load (proposal §1); (2) not solvable with the existing public API without
storing the relationship twice or outside the scene file (proposal §5.1, §9 decision 1); (3) documented in the proposal;
(4) smallest extension, **data only** like M0: `src/core/scene.py` gains `MirrorPair` (frozen: `a`, `b` ObjectIds, unit
`normal`, `offset`; `a != b` and a unit normal enforced) and on `Scene` `mirror_pairs` (tuple, read-only), `mirror_pair_of`,
`add_mirror_pair` (both objects exist, each object in at most one pair), `remove_mirror_pair`, a `mirror_pairs=` argument of
`from_objects`; `remove_object` refuses a paired object (a pair never points at a missing object — the app breaks the pair
first in the same Undo step). `src/core/serialization.py` writes **version 3** (`"mirror_pairs"` next to the reserved places)
and reads version 2 as version 3 without pairs; an invalid pair makes the file invalid (`ValueError`). Whether placements are
mirrored is **not** a Core invariant (an out-of-sync pair loads as it is and is reported by the app). The coupling maths,
commands and gesture live in `src/mirai` (`object_mirror.py`, `scene_objects.py`, `Application`). Not touched: `Mesh`,
`Operation`, `HistoryStack`, `ObjectTransform` (negative scale stays impossible). Existing tests unchanged except the three
assertions that pinned the version number 2 (`test_scene_objects.py::TestSerializationV2::test_format_is_version_3_with_objects`
(renamed), `…::test_version_1_dict_loads_as_one_normal_edit_object`, `test_scene_files.py::test_save_then_load_round_trips_…`).
(5) contract tests `tests/test_mirror_pairs.py` (value, invariants, v3 round trip, v2 load, invalid pairs refused, `from_objects`).

**Decision:** Object material (2026-10-24; [AD-024](AD-024-OBJECT-MATERIAL-AND-WORKLIGHT-EDITING.md), reviewed and
approved, Manu: "Material pro Objekt, mit der Szene gespeichert"; the mirror-pairs precedent above)

Freeze rule (§7): (1) requirement — every object carries base colour, specular and glossiness through Undo/Redo, save/load,
delete/undo and the scene reset (AD-024 §1); (2) not solvable with the public API: `SceneObject` has `__slots__`, and a
side table keyed by `ObjectId` would store object data outside the scene file format and need a remap on every load
(AD-024 §1.2); (3) documented in AD-024; (4) smallest extension, **data only**: `src/core/scene.py` gains `ObjectMaterial`
(frozen: `base_color` RGB, `specular`, `glossiness`, each finite in [0, 1], invalid values refused with `ValueError`) and
`SceneObject.material: ObjectMaterial | None = None` (one slot, one keyword argument; `None` = the app's default look —
the Core holds no default numbers). `src/core/serialization.py` writes **version 4** (`"material"` per object, `null` or
the three values) and reads versions 2 and 3 as version 4 without material; an invalid material makes the file invalid.
Exported from `core`. The meaning of the values (gloss exponent, fill highlight, selection tint, Reference look), the
Undo command (`ObjectMaterialCommand`) and the setters live in `src/mirai` / `src/viewport`. Not touched: `Mesh`,
`Operation`, `HistoryStack`, `ObjectTransform`, `Selection`. Existing tests unchanged except the three assertions that
pinned the version number 3 (`test_scene_objects.py::TestSerializationV2::test_format_is_version_4_with_objects`
(renamed), `test_scene_files.py::test_save_then_load_round_trips_…`, `test_mirror_pairs.py::test_file_roundtrip_keeps_pairs_and_ids`
(renamed)). (5) contract tests `tests/test_object_material.py` (value, validation, default None, v4 round trip, v2/v3
load, missing key, invalid material refused).

**Decision:** Outliner data — groups and hiding (2026-11-07; Manu: "Core darf erweitert werden", group of objects with
member objects, no multi-mesh object; [AD-021 §6.8](AD-021-OBJECT-COMPONENT-MODEL.md))

Freeze rule (§7): (1) requirement — an Outliner needs to hide whole objects and to hold several mesh objects (the teeth)
under one container that moves, hides, duplicates and deletes as a unit, saved with the scene; (2) not solvable with the
public API: `SceneObject` has `__slots__` and the object list is flat, a side table keyed by `ObjectId` would live outside
the file format; (3) documented in AD-021 §6.8; (4) smallest extension, **data and invariants only**: `ObjectState.GROUP`
(an object with an empty mesh), `SceneObject.hidden: bool = False`, `SceneObject.parent: ObjectId | None = None`;
`Scene` gains `children_of`, `descendants_of`, `ancestors_of`, `is_hidden`, `set_parent` (the parent must be a group, no
cycle), `add_object(..., parent=)`; `remove_object` refuses an object that still has members (like a mirror pair); a group
is never the edit object. `src/core/serialization.py` writes **version 8** only when an object is a group, hidden or has a
parent (`"hidden": true`, `"parent": <id>` per object, absent = default), reads 2-8, and refuses a file whose parent is
missing or not a group, whose groups form a cycle, or whose edit object is a group or hidden. Not touched: `Mesh`,
`Operation`, `HistoryStack`, `ObjectTransform`, `Selection`. A group has **no placement of its own**: W/E/R, hide,
duplicate and delete on a group act on its members (`src/mirai`), so no transform chain exists. (5) contract tests
`tests/test_object_outliner.py` (round trip v8, invalid hierarchy refused, remove with members refused via the commands).

**Decision:** Bone visibility (2026-11-07; Manu: "Sichtbarkeit von Knochen auch in die Szenendatei"; outliner eye,
[AD-030](AD-030-GUI-FRAMEWORK.md) §10)

Freeze rule (§7): (1) requirement — hiding a bone in the outliner must survive saving and loading, like `hidden` of an
object; (2) not solvable with the public API: `Bone` is frozen and the file has no place for view flags outside the
rig; (3) documented in AD-030 §10; (4) smallest extension, data only: `Bone.hidden: bool = False` (validated bool),
`Rig.with_hidden(ids, hidden)`, `Rig.hidden_ids()`; `with_name` / `without_bone` keep the flag. `Bone.to_dict` writes
`"hidden": true` only when set (absent = visible) and `from_dict` reads it with default False (a non-bool is refused);
`serialization.scene_to_dict` writes **version 8** also when a bone is hidden (a rig without hidden bones still writes 7,
unchanged), reads 2-8. Not touched: `Scene`, `Mesh`, history, the rest frame, the skinning. (5) contract tests
`tests/test_rig.py` (validation, round trip, absent key) and `tests/test_gui_bones.py` (version 7 stays 7, hidden = 8,
round trip, Undo).

**Decision:** WP Toolbox Gaps B1 Collapse V/E/F (2026-10-23; promotion by Manu,
[WP_TOOLBOX_GAPS_PLAN](../WP_TOOLBOX_GAPS_PLAN.md) B1)

`src/core/operations/collapse.py` gains `collapse_groups` / `collapse_elements` / `CollapseRefused` (a `MeshError`):
each connected group of the given edges falls into one point at its centroid, as a chain of the existing
`Mesh.collapse_edge` plus one `set_vertex_position`. Freeze rule (§7): (1) requirement — Collapse of vertex, edge and
face selections in Production (the command existed but was dead); (2) solvable with the public API, so **`Mesh` is not
touched** — the module only composes `collapse_edge`, the queries and the journal (a nested `begin_change` /
`rollback_change` undoes a half-merged group); (3) documented in the plan; (4) smallest extension: one module next to
`topology.py`, exported from `core.operations`; refusals happen before the first mutation (a face that would hold a vertex
twice, two faces that would coincide, an edge on more than two faces — `tests/mesh_invariants.py` forbids all three);
(5) contract tests `tests/test_core_collapse.py` (edge, edge chain, face group, quad strip, border edge, triangle
degeneration, cube face, the three refusals, 40 randomised selections on sphere / cube / grid: valid with exact
Undo/Redo or refused untouched).

**Decision:** WP Toolbox Gaps C2 Smooth / Relax (2026-10-23; same promotion)

`src/core/operations/smooth.py` gains `smooth_positions` / `SMOOTH_FACTOR`: a **pure function on positions** (Laplace
step toward the neighbour mean, Relax = the step projected onto the vertex's tangent plane, continuous `amount`).
Freeze rule (§7): (1) requirement — Smooth and Relax in Production (MODELING.md priority 1); (2)/(4) no `Mesh` change at
all — the function reads mappings and returns positions, the caller writes them through `set_vertex_position` inside its
own journal; (3) documented in the plan; (5) tests `tests/test_smooth.py`.

**Decision:** AD-REGIONS-01 Face Regions (2026-10-25; [AD-REGIONS-01](AD-REGIONS-01-FACE-REGIONS-STORAGE.md), Manu)

`Mesh` gains `face_regions: FaceRegions | None` (new frozen value types `FaceRegion`, `FaceRegions` in
`src/core/mesh.py`, exported from `core`): named, possibly overlapping sets of `FaceId`s, owned and journaled like
`symmetry_definition` (`MeshChange.regions`, `MeshDelta.regions`; `end_change` / `rollback_change` / `revert_change` /
`apply_delta`), saved as the additive key `"face_regions"` (no `FORMAT_VERSION` bump). Freeze rule (§7): (1) requirement —
saved regions / polygroups for the Character workflow (MODELING.md priority 1) need Undo, Knife-checkpoint rollback and
the scene file, which a Scene- or Application-level store cannot give (AD-SYM-01 §1.1, AD-021 §4.9); (2) additive only,
no existing method or record changed; the Core knows no region semantics and no provenance; (3) AD-REGIONS-01; (4)
`tests/test_mesh_change_journal.py` (random sequences with a `regions` mutation, delta, nested rollback, watch),
`tests/test_scene_serialization.py` (round trip, file without the key); (5) `knife_resolve.SessionStart.unchanged()` reads the
new journal slot.

**Decision:** AD-025 Phase 2 point layers (2026-10-27; [AD-025](AD-025-TOPOLOGY-PROVENANCE-AND-POINT-LAYERS.md) §8,
review CLAUDE-001 dispositioned, Manu's go for the Core change)

`Mesh` owns **point layers**: per-vertex data keyed by `VertexId` (a morph target = one vector layer of offsets). New in
the Core: `LayerId` (`core/ids.py`); `LayerKind`, `PointLayerInfo` (name, kind, new-point rule H2), the layer API
(`point_layer_ids`, `point_layer_info`, `layer_value`, `layer_items`, `has_point_layers`, `add_point_layer`,
`remove_point_layer`, `set_point_layer_info`, `set_point_layer_order`, `set_layer_value`, `map_vector_layers`) and
`add_vertex(position, origin=None)` (`core/mesh.py`, exported from `core`). Origins are **applied, not stored**: `split_edge`
blends (1 − t, t) in the position's own expression, `collapse_edge` averages, `collapse_elements` gives the survivor the
group mean of the original values (`core/operations/collapse.py`), `add_vertex` combines a caller's origin and refuses
`None` on a layered mesh, `split_face` refuses interior points on a layered mesh (both before the first mutation: the Core
backstop), `_delete_vertex` deletes the values. Journal: `MeshChange` / `MeshDelta` gain layer slots in two record shapes —
per element, and one whole-layer record for bulk operations (`map_vector_layers`, `remove_point_layer`, a layer created or
dropped by `load_state`) with copy-on-write of shared value dicts; a `MeshWatch` records layer keys, never values. File:
additive keys `"layer_id_counter"` and `"point_layers"` in `export_state()`, validated whole before the first write;
`serialization.py` writes **version 5** only when a mesh has layers (else 4) and reads 2–5. Freeze rule (§7): (1)
requirement — persistent morph targets that ride Undo, Knife checkpoints, rollback and the file (AD-025 §8.1); (2) not
solvable outside the Mesh (AD-025 X-1, X-2, X-8); (3) AD-025 and the mesh-architecture audit; (4) smallest extension as AD-025
§8.4 lists it — **without layers the behaviour is byte-identical** apart from the two additive export keys; not touched:
`Operation`, `OperationContext`, `HistoryStack`, `MeshDeltaCommand`, `MeshStateCommand`, `Scene`, `Selection`, every existing
signature (`add_vertex` gains a keyword with a default); (5) contract tests `tests/test_point_layers.py`,
`tests/test_mesh_change_journal.py` (layered random sequences, nested rollback, checkpoints, watches, copy-on-write),
`tests/test_layer_gate.py` (the app gate in `src/mirai/layer_declarations.py`, the `SessionStart` reader). Phase 5's
`split_face(…, origins=…)` is its own small entry (below).

**Decision:** AD-025 Phase 5 Knife origins (2026-10-27; [AD-025](AD-025-TOPOLOGY-PROVENANCE-AND-POINT-LAYERS.md) §4.1
"Phase 5", §16; Manu's go for the Phase 5 Core change)

`Mesh.split_face(face_id, v_a, v_b, positions=(), origins=None)` gains the keyword `origins`: one `VertexOrigin` per
interior position, in path order, with any live vertices as sources (the Knife passes the barycentric weights of the hit
triangle over the original face's corners, which `split_face` never deletes). On a mesh with point layers it is required
for k ≥ 1 (else `MeshError`, the Phase 2 backstop with a new text); each origin is validated and combined like
`add_vertex(origin=…)` (`_origin_values`: live sources, finite weights, |Σw − 1| ≤ 1e-9, the `zero` rule) **before the
first mutation**, so a refusal leaves the mesh and the counters unchanged; the values are written through the one
journaled per-element path (`_write_value`), so Undo, rollback, Knife checkpoints and the file need nothing new. A wrong
length raises `MeshError` with or without layers; without layers the origins are otherwise ignored and the behaviour is
byte-identical. Freeze rule (§7): (1) requirement — the Knife on a mesh with morph targets (AD-025 Phase 5, H5a: topology
after morphs before skinning); (2) not solvable outside the primitive: `split_face` creates the interior vertices after
deleting the parent, and `add_vertex` cannot be called for them from outside (AD-017 K1: the Knife cuts only through
`split_face` / `split_edge`); (3) AD-025 §4.1 (the evidence for barycentric origins, X-10); (4) smallest extension — one
keyword with a default and its validation, no new record shape, no triangulation in the Core; not touched: every other
signature, the journal, `MeshDelta`, the file; (5) contract tests `tests/test_point_layers.py` (rule per layer incl. `zero`
and `()`, every refusal with mesh and counters unchanged, the length check without layers, Undo / Redo exact),
`tests/test_mesh_change_journal.py` (T-1: the layered random sequences call `split_face(…, origins=…)`), the Knife's
`tests/test_layer_knife.py` (T-6) and `experiments/knife_oracle/tests` (no layers there: unchanged).

**Decision:** AD-025 Phase 4 packed point-layer storage (2026-10-27; [AD-025](AD-025-TOPOLOGY-PROVENANCE-AND-POINT-LAYERS.md)
§4.2 "packed storage", §17; Manu's go for the Phase 4 Core internals, given with the Phase 4 assignment)

A Core-internal change behind the unchanged public API (§7: internals change when profiling justifies it). Each layer's
values were one `dict[VertexId, tuple]` (≈ 190 bytes per stored value); 50 dense targets on gollum_20k held **204 MiB**
against the 50 MB budget of the audit (§G), 50 on gollum (87.5k) 818 MiB [C]. New module `src/core/layer_storage.py`:
`LayerSlots` (one per mesh, `VertexId` → slot, **append-only** — a slot is never freed or reused, so a value array held by a
journal record or a history delta keeps its meaning without a journal of its own; AD-001's "an ID is never an array index"
holds: the ID goes through the map) and `PackedValues` (a `MutableMapping` over three float64 per slot in one `array('d')`
plus a presence byte: 25 bytes per slot, values bit-exact). `core/mesh.py`: `_layer_values` holds `PackedValues`
(`_packed` converts a plain dict at the one whole-layer entry `_bulk_set`), copy-on-write copies the buffers,
`map_vector_layers` maps a layer as whole buffers (`PackedValues.mapped`, the same per-component arithmetic), a load packs
the parsed values in one pass; `layer_storage_bytes()` is a read-only measuring aid. Freeze rule (§7): (1) requirement —
50 targets ≤ 50 MB at 20k (audit §G Phase 4), measured: 29.7 MiB for 50 dense, 25.7 MiB for 50 sparse; (2) no public
change can do it: the API returns values, the storage is internal; (3) AD-025 §4.2 / §17 and the measurements there;
(4) smallest change — not touched: every public signature, `MeshChange` / `MeshDelta` (their layer slots now hold
`PackedValues`, which compare equal to the dicts they replace), the file format, the journal's record shapes; (5) tests:
**every existing layer test and the T-1 / T-2 oracles unchanged and green** (`tests/test_point_layers.py`,
`tests/test_mesh_change_journal.py`), plus `tests/test_layer_storage.py` (dict semantics against a dict oracle through
random operations, equality incl. −0.0 and deleted slots, copy independence, the append-only map, 25 bytes per point).
Cost [C]: per-element reads ≈ 0.3 µs instead of ≈ 0.04 µs (a dense target written per element 11 → 37 ms at 20k); bulk
map 215 → 95 ms for 10 dense layers at 20k; details in AD-025 §17.

**Decision:** AD-026 face-corner UVs and an object texture (2026-10-29; [AD-026](AD-026-FACE-CORNER-UVS-AND-TEXTURE.md);
Manu's request of 2026-10-29 — import an OBJ with UVs and a texture from ZBrush and keep the texture while modelling — is
the requirement; no separate Go was asked, the change is additive and Manu can overturn it in the B24 practical test)

`Mesh` gains a corner domain: per face one `(u, v)` per boundary corner (`_face_uvs`, one write path `_write_uvs`), API
`has_face_uvs` / `face_uvs` / `corner_uv` / `set_face_uvs`, `add_face(…, uvs=None, *, infer_uvs=True)`. Every topology
primitive carries the UVs by a documented rule (AD-026 §3: `split_edge` per face, `connect_vertices` / `split_face` from
the parent with mean value coordinates for interior points — new module `src/core/corner_uvs.py` —, `collapse_edge`,
Dissolve, deletions; `add_face` without UVs infers them from the neighbours). Journal: `MeshChange.face_uvs`,
`MeshDelta.face_uvs`, handled by `end_change` / `rollback_change` / `revert_change` / `apply_delta` / `load_state`.
File: additive key `"face_uvs"` in `export_state()`; `SceneObject.texture` (`Scene.add_object(…, texture=)`); scene format
version 6 only when UVs or a texture exist (4 / 5 files unchanged). Freeze rule (§7): (1) requirement — above; (2) the
public API had no corner domain, and data outside the Mesh does not survive the journal's rollbacks (AD-025 X-2);
(3) audit 2026-10-20 K2 / A4, AD-025 §4.5; (4) smallest extension — one dict, one record slot, additive keywords and keys;
untouched: every existing signature's behaviour on a mesh without UVs (export: one more key, `null`), the face / edge /
vertex record shapes, point layers; (5) tests `tests/test_core_face_uvs.py` (every primitive incl. seams, journal
exactness, file validation, random sequences against U1 and exact Undo), `tests/mesh_invariants.assert_uv_invariants`,
`tests/test_obj_uvs.py`, `tests/test_point_layers.py` (the pinned export key list now ends with `"face_uvs"`).

**Decision:** AD-039 §29, the eye's own diffuse wrap, Core part (2027-01-02; [AD-039](AD-039-LOOKDEV-P3.md) §29; Manu
2026-12-14, Q-A1-2: an own, independent setting, and 2027-01-02: „Lidschatten und weicher Übergang“)

Freeze rule (§7): (1) requirement - the softness of the eye's shadow edge is saved with the eye; (2) not solvable with the
public API: `EyeLook` has no field for it; (3) documented in AD-039 §29; (4) smallest extension, **data only**:
`EyeLook.wrap: float | None = None` (0..1; `None` = not set, the app's start value, absent in the dict - the
`EyeLook.iris` precedent). `src/core/serialization.py` writes **version 26** (`EYE_WRAP_FORMAT_VERSION`) at the top of the
cascade only when a look sets it (else 4-25 as before); reads 2-26; the key in a file below 26 is refused. Existing tests
unchanged except the pins of „26 is the first unknown version“ (now 27); (5) contract tests in `tests/test_eye_object.py`.

**Decision:** AD-053 slice 4, combination drivers, Core part (2026-12-30;
[AD-053](AD-053-PERFORMANCE-CAPTURE-PERFORMER-CHARACTER-SETS.md) §5.5 / §9 / §13 / §22; Manu 2026-12-26: „P1-P12 wie
empfohlen“ - P-8 releases this Core build - and 2026-12-30: „Würde jetzt mit Slice 2 starten“; the second opinion of record
is DEVCHAT-001, AD-053 §15, SO-2)

Freeze rule (§7): (1) requirement - a corrective target that acts only while two movements are there together, one of them
possibly another target; (2) not solvable with the public API: `MorphDriver` held one source, and only a bone's;
(3) documented in AD-053 §5.5; (4) smallest extension, **data only**: `src/core/mesh.py` gains `DriverSource` (frozen:
`kind`, `bone` or `layer`, `a`, `b`), `MorphDriver(DriverSource)` with `second: DriverSource | None` and `combine` in
`DRIVER_COMBINE_RULES = ("product", "lowest")` (only together), and `MORPH_DRIVER_KIND = "morph"` appended to `DRIVER_KINDS`.
A `morph` source names a `LayerId` of the same mesh; `None` or a deleted layer is a dead source, an id never given out is
refused. No chains: a driven target is no source and a source is not driven (`add_point_layer`, `set_point_layer_info`,
state load, before the first write). `src/core/serialization.py` writes **version 25**
(`DRIVER_COMBINATION_FORMAT_VERSION`) at the top of the cascade only when a driver has a second source or kind `morph`
(else 4-24 as before; a plain driver keeps exactly its four keys); reads 2-25; either part in a file below 25 is refused, the
input untouched. Exported from `core`: `DriverSource`, `DRIVER_COMBINE_RULES`, `MORPH_DRIVER_KIND`. Not touched: the journal
(a link is still one `layer_meta` record), every existing signature, `Rig`, `Scene`, `Animation`; the Core evaluates
nothing. Existing tests unchanged except the thirteen pins of „25 is the first unknown version“ (now 26), the kinds
assertion in `test_gaze_format.py` and two option lists in `test_morph_follows.py` (the app now offers other targets). (5) contract tests `tests/test_driver_combination_format.py`; the app's side
`tests/test_morph_combination.py`.

**Decision:** AD-053 slice 3, animation layers and sampled tracks, Core part (2026-12-28;
[AD-053](AD-053-PERFORMANCE-CAPTURE-PERFORMER-CHARACTER-SETS.md) §5.4 / §9 / §11 / §13 / §20; Manu 2026-12-26: „P1-P12
wie empfohlen“ - P-6 releases this Core build - and 2026-12-28: „slice 3 angehen“; the second opinion of record is
DEVCHAT-001, AD-053 §15, whose SO-1 fixed the data model before it was built)

Freeze rule (§7): (1) requirement - a performance take becomes animation the artist corrects by hand without touching
the take's curves, and a re-solve or another take keeps those corrections, saved with the scene (Manu 2026-12-21 „eine
Mischung“, AD-053 E-a / E-h / P-7); (2) not solvable with the public API: `Animation.tracks` holds keys only, one track
per channel - per-frame samples as keys would be one key per frame that a hand key overwrites, and a re-solve would
erase the hand keys; a second track per channel is refused by `_unique_channels` (AD-053 §3.2); (3) documented in
AD-053 §5.4 / §9; (4) smallest extension, **data only**, in `src/core/animation.py`: `SampledTrack` (a channel, an int
`start`, one finite value per frame - ints converted, `-0.0` normalized, at least one and at most `MAX_SAMPLES` =
216 000), `AnimationLayer` (`id` an int ≥ 1, a `name` string (display only), `mode` ∈ {`replace`, `add`}, `weight` in [0, 1],
`muted`, `outside` ∈ {`none`, `hold`}, keyed `tracks` **or** `samples`, never both - a sampled layer takes no key -, a
channel at most once per layer except dead-object channels, `channel_weights` in [0, 1] (`with_channel_weight` drops an
entry set back to 1, so the default is never written by the app), `source`
an app string the Core never reads, ≤ `MAX_SOURCE_BYTES` = 4096 UTF-8 bytes; pure `with_key` / `without_key` /
`with_channel_weight` / `remapped`), `Animation.layers` (ids unique and below `next_layer_id`) and
`Animation.next_layer_id` (≥ 1; ids are never reused: `with_new_layer` takes it and counts up, `without_layer` leaves
it); `Animation.remapped` maps the layers' tracks, samples **and** channel weights by the AD-046 §3.4 rule, two deleted
objects meeting on one dead channel included. `to_dict` writes `"layers"` and `"next_layer_id"` after `"tracks"` only
when `next_layer_id` > 1 (`has_layers`), so an animation without layers is the AD-046 text character for character;
every layer writes all ten keys; a whole sampled value is written as an int. `src/core/serialization.py` writes
**version 24** (`ANIMATION_LAYER_FORMAT_VERSION`) at the top of the cascade only then (else 4-23 as before, byte for
byte); reads 2-24; invalid (the file is refused, the input untouched): either key in an animation of a file below 24,
one key without the other, a `"next_layer_id"` below 2 and every malformed layer, sample or weight. `AnimationLayer`
and `SampledTrack` exported from `core`. Not touched: `Track`, `Key`, `Channel`, `Scene`, `Mesh`, `Rig`, the journal,
every existing signature (`layers` and `next_layer_id` are the last fields of `Animation`); no NumPy in the Core; the
Core neither evaluates a layer nor reads `source` (the app does, `mirai.animation.layers`, `mirai.capture.source`).
Existing tests unchanged except the twelve pins of „24 is the first unknown version“ (now 25, and 24 read:
`test_rig.py`, `test_eye_sclera.py`, `test_bone_link_format.py`, `test_paint_format.py`, `test_look_format.py`,
`test_look_maps_format.py`, `test_look_regions_format.py`, `test_lid_control_format.py`, `test_jaw_control_format.py`,
`test_animation_format.py`, `test_morph_driver.py`, `test_gaze_format.py`). (5) contract tests
`tests/test_animation_layers_core.py` (every value rule refused, a sampled layer refusing keys, a channel weight set back to 1
dropped, ids unique and never reused, the remap of base tracks, layer tracks, samples and channel weights incl. two
deleted objects on one dead channel, the layer shape, the round trip text-identical, an animation without layers the
same text, a given-out id keeping version 24, the Maus and Gollum rigging fixtures byte-identical, 20-24 read, layers
below 24 refused with the input untouched, 25 refused, every malformed layer); the app's side
`tests/test_capture_scenario.py` (AD-053 §11).

**Decision:** AD-048 slice 1, gaze correctives and the lids' gaze follow, Core part (2026-12-13;
[AD-048](AD-048-GAZE-CORRECTIVES.md) §4 / §5 / §6 / §9.2 / §19 / §20; Manu 2026-12-13: „OK, wie 1-9 wie empfohlen“ - E4
releases this Core build - and „Slice 1 in neuer Session bauen“; the review of record §19.5 agreed with §19 in every
point, so it was built directly as ordered)

Freeze rule (§7): (1) requirement - a target follows one eye's gaze direction, and a lid follows the gaze up / down,
saved with the scene (Manu 2026-12-12; AD-043 §8.2; AD-048 §2); (2) not solvable with the public API: `DRIVER_KINDS` is
closed (an app-side kind would refuse the file on load), and a per-lid value saved with the scene and carried with the
lid setup through bone delete, Undo and save / load belongs on `LidControl` (as `upper_closed` / `lower_closed`);
(3) documented in AD-048 §6 / §19.5; (4) smallest extension, **data only**: `src/core/mesh.py` gains
`GAZE_DRIVER_KINDS = ("gaze_temporal", "gaze_nasal", "gaze_up", "gaze_down")`, appended to `DRIVER_KINDS`; `MorphDriver`
is otherwise unchanged and stays version-free (`bone` = the eye bone, opaque to the mesh; a missing bone is a dead source
that loads). **The kinds' file meaning** (AD-048 §4 / §5, E3; computing it is `src/mirai`'s, slice 2): the angle the gaze
gives that eye bone relative to the eye's rest forward in the head-carried frame - side away from the eyes' mid point
(temporal) / toward it (nasal) divided by 45°, up / down divided by 35°, each clamped to [0, 1]; a change of these
constants is new kinds. `src/core/rig.py`: `LidControl.upper_follow` / `lower_follow` (`Follow = tuple[float, float]`,
`(up, down)`, each finite in [0, 1], stored as float, `-0.0` normalized, default `NO_FOLLOW = (0.0, 0.0)`; last fields,
so every positional call stays valid; a non-zero follow without its lid bone refused; `without_side` clears the side's
follow with its bone and closed rotation, so a bone delete stays one rig value). `to_dict` writes `"upper_follow"` /
`"lower_follow": [up, down]` after the closed rotations only when non-zero (every existing control is the same text);
`from_dict` refuses a written `[0, 0]`, `null`, a non-list, not two numbers, out of range. `src/core/serialization.py`
writes **version 23** (`GAZE_FORMAT_VERSION`) at the top of the cascade only when a driver has a gaze kind or a lid
control a non-zero follow (else 4-22 as before, byte for byte); reads 2-23; invalid (the file is refused, the input
untouched): a gaze kind in a layer entry of a file below 23 (version 1 included; below 22 the `"driver"` key itself
already refuses), a follow key in a lid control of a file below 23, and every malformed value. `GAZE_DRIVER_KINDS`
exported from `core`. Not touched: `PointLayerInfo`, the journal records (a gaze link is the existing `layer_meta`
record; a follow change is a rig value swapped by the app's `RigCommand`), `Rig` otherwise, `JawControl`, every existing
signature; no NumPy in the Core. The Core flips nothing on a mirror (AD-048 §19.5 R4: the kinds are eye-relative and the
follow values scalars per lid; only the bone changes, the app's). Outside the Core (§19.5 R5, the AD-045 R5 precedent):
`mirai.morph_drivers` treats a gaze kind as a dead source („Blick wird noch nicht ausgewertet“, 0 %) and names it
(„Blick Schläfe L“) until slice 2 evaluates it - before, the app read any non-jaw kind as a lid. Existing tests unchanged
except the eleven pins of „23 is the first unknown version“ (now 24, and 23 read: `test_rig.py`, `test_eye_sclera.py`,
`test_bone_link_format.py`, `test_paint_format.py`, `test_look_format.py`, `test_look_maps_format.py`,
`test_look_regions_format.py`, `test_lid_control_format.py`, `test_jaw_control_format.py`, `test_animation_format.py`,
`test_morph_driver.py`; `test_goz_format.py` holds none) and `test_morph_driver.py`'s kinds assertion (the first three).
(5) contract tests `tests/test_gaze_format.py` (the kinds: construction, equality / hashing, file form, near misses
refused, a link as one Undo step with Redo exact and the watch, a mesh state with a gaze kind; the follow: defaults,
floats, `-0.0`, equality, the positional form, every malformed value, a follow without its lid bone, a lid bone delete
clearing its follow with the `RigCommand`'s Undo / Redo, a follow change as one `RigCommand`, the file form with key
order and refusals; the file: the v23 round trip on the JSON text for gaze-only, follow-only and both, the version as
before without gaze data, a follow set back to zero writing the never-set text, the Gollum rigging scene byte-identical,
2-23 read and 24 refused, each gaze kind below 23 (2, 5, 18, 21, 22) and in a v1 file refused, each follow key below 23
(18-22) refused with the input untouched, every malformed follow in a v23 file, a follow without its lid bone, a dead eye
bone loads; the app's guard).

**Decision:** AD-045 slice 2, a morph target follows a source, Core part (2026-12-07;
[AD-045](AD-045-CORRECTIVES-SHAPED-IN-THE-POSE.md) §4.3 / §14 / §15; Manu 2026-12-04: „K1–K5 wie empfohlen“ - K1 orders
part B - and „slice 2 in neuer session“; 2026-12-07: „Slice 2 bauen“ on the review of record §14.5, whose S2-1 to S2-4
are built as recommended)

Freeze rule (§7): (1) requirement - the link „this target follows the jaw's Öffnen / a lid's closing share“ is document
data: it must survive Undo, save / load, rename, split, Attach, the object mirror and delete with the target (Manu
2026-12-04, AD-045 §4); (2) not solvable with the public API: a value saved with the scene and carried with a point layer
must be part of the layer's metadata (an app-level table keyed by object and layer would need a remap on every copy and
an Undo step across the mesh and the rig, §14.5 R1; an older build would drop it silently); (3) documented in AD-045
§4.3 / §14.5; (4) smallest extension, **data only**: `src/core/mesh.py` gains `DRIVER_KINDS = ("jaw_open", "lid_upper",
"lid_lower")` and `MorphDriver` (frozen: `kind` in `DRIVER_KINDS`; `bone` a non-negative `BoneId` - the jaw bone, or the
eye bone for a lid source, §14.5 R2 - opaque to the mesh, never checked against the rig, so a missing bone is a dead
source that loads; `a` / `b` finite numbers with `0 <= a < b <= 1`, stored as float, `-0.0` normalized, default 0 / 1;
`to_dict` / `from_dict` with exactly the keys `kind`, `bone`, `a`, `b` - missing, unknown, null and a non-int bone
refused; every refusal a `MeshError`) and `PointLayerInfo.driver: MorphDriver | None = None` (fourth field; a driver on a
WEIGHTS layer refused). Link / unlink is `set_point_layer_info` - the existing `layer_meta` journal record, one Undo step,
`layers_touched` in a watch; no new journal record. `export_state` writes `"driver"` after `"new_point"` in a layer
entry only when it is set (a state without drivers is the same text); `load_state` / `from_state` parse it fail-closed
before anything is written. `src/core/serialization.py` writes **version 22** (`DRIVER_FORMAT_VERSION`; 20 is AD-046's animation, 21 AD-037's
paint channels - whichever was built first, AD-045 header) at the top of the cascade only when a layer has a driver
(else 4-21 as before); reads 2-22; invalid (the file is refused): a `"driver"` in a layer entry of a file below 22
(incl. version 1) and every malformed driver. `MorphDriver`, `DRIVER_KINDS` exported from `core`. Not
touched: `LayerKind`, the layer values and their storage, the change journal's records, `Rig`, `LidControl`,
`JawControl`, every existing signature (`PointLayerInfo(name, kind, new_point)` keeps working); no NumPy in the Core.
Outside the Core one line: `mirai.mesh_assembly` (Attach) now copies a source target's info with `dataclasses.replace`
(it rebuilt it and would have dropped the driver, §14.5 R5). The object mirror copies the value unchanged (no side flip,
§14.5 R3); Duplicate still refuses an object with point layers. What a driver does (the weight from the source, the rest
toggle, the panel) is `src/mirai`'s (slice 3). Existing tests unchanged except the ten assertions that pinned 22 as the
first unknown version (`test_rig.py`, `test_eye_sclera.py`, `test_bone_link_format.py`, `test_paint_format.py`,
`test_look_format.py`, `test_look_maps_format.py`, `test_look_regions_format.py`, `test_lid_control_format.py`,
`test_jaw_control_format.py`, `test_animation_format.py`: now 23, and 22 read). (5) contract tests `tests/test_morph_driver.py` (the value rules,
equality / hashing, WEIGHTS refused, the file form; link / unlink / relink as one Undo step with Redo exact and the
watch, rename and delete with Undo, a refused change changing nothing; the state round trip with the key order and no key
without a driver, a malformed state changing nothing; Split / Knife / Delete primitives and 150 random operations keeping
every layer info; the v22 round trip on the JSON text, unchanged text without drivers and for the Gollum rigging scene,
2-22 read and 23 refused, a driver below 22 (incl. 19, 20, 21) and in a v1 file refused with the input untouched, every malformed driver and
a driver on the weights layer refused, a dead bone loads) and `tests/test_morph_driver_copies.py` (rename, split with
Undo, Attach with Undo / Redo, the object mirror, Duplicate's refusal, save / load through the app).

**Decision:** AD-046 animation data, Core part (2026-12-05; [AD-046](AD-046-ANIMATION-CORE-DATA.md) §3-§5 / §8 / §12.1;
Manu 2026-12-05: „E1–E5 wie empfohlen“ - E5 releases this Core build - and „Jaw Open in neuer Session bauen“)

Freeze rule (§7): (1) requirement - authored keys on control values must survive save / load (with ObjectId
renumbering), Undo / Redo, bone / target / object deletes (as dead tracks, D7) and an older build (refused, not lost)
(Manu 2026-12-05, D1 / D7); (2) not solvable with the public API: an untyped `Scene.animation` would be passed through
unchecked and ungated, and the app's `"view"` section is dropped silently by an older build (AD-046 §2 B / C);
(3) documented in AD-046 §3-§5; (4) smallest extension, **data only**: a new `src/core/animation.py` with `Key` (frozen:
`frame` an int, `value` a finite float - ints converted, never clamped -, `interp` ∈ {`linear`, `smooth`}, default
`smooth` `PROVISIONAL`), `Channel` (`kind` a non-empty string the Core does not interpret, `ref` up to 4 ints /
non-empty strings, `object: ObjectId | None`, `dead_object` only without an object), `Track` (a channel and at least one
key, frames strictly increasing) and `Animation` (`fps` in (0, 240], default 24; `start <= end`, default 1…48
`PROVISIONAL`; `loop`, default false, E2; tracks in insertion order, channels unique except dead-object channels, which a
load can make meet and which are all kept); pure updates `with_key` (insert / replace, the track created on demand),
`without_key` (the last key removes the track; an empty `Animation` stays), `without_track`, `with_settings`, `track`,
`remapped` (an `object` through the load's id map; an id not in it becomes `object None, dead_object True`, E3);
`to_dict` / `from_dict` strict (unknown keys, nulls, a `dead_object` other than true refused). `src/core/scene.py`:
`Scene.animation` becomes a checked property (`Animation | None`, `TypeError` otherwise), `None` the default.
`src/core/serialization.py` writes **version 20** (E1: built before AD-045 slice 2, which now takes 21) at the top of the
cascade whenever `scene.animation is not None` - an empty animation too - (else 4-19 as before and `"animation": null`,
the same text); reads 2-20; invalid (the file is refused): a non-null `"animation"` in a file below 20 and every
malformed value. Unknown kinds are valid and kept (D7). `Animation`, `Channel`, `Key`, `Track` exported from `core`.
Not touched: `Rig` (no pruning on bone delete), `SceneObject`, `Mesh`, `HistoryStack` (`AnimationCommand` lives in
`src/mirai`, like `RigCommand`), every existing signature. App side, outside the Core: `replace_scene` calls `remapped`.
Existing tests unchanged except the assertions that pinned 20 as the first unknown version (`test_rig.py`,
`test_eye_sclera.py`, `test_bone_link_format.py`, `test_paint_format.py`, `test_look_format.py`,
`test_look_maps_format.py`, `test_look_regions_format.py`, `test_lid_control_format.py`, `test_jaw_control_format.py`:
now 21, the read loops 2-20). (5) contract tests `tests/test_animation_core.py` (every value rule of §4 refused, the
update semantics, `remapped` with the dead-object rule, the `Scene.animation` type check) and
`tests/test_animation_format.py` (the §5.1 shape, round trip text-identical, the version by content incl. an empty
animation at 20, two fixture scenes byte-identical without animation, 2-19 read with null, non-null below 20 and every
malformed value refused with the input unchanged, an unknown kind kept through load and save, the dead-object marker,
`replace_scene` remapping incl. a missing object).

**Decision:** AD-044 slice 1, the jaw control of the rig, Core part (2026-12-04;
[AD-044](AD-044-JAW-CONTROL.md) §3.3 / §3.5 / §17; Manu 2026-12-03: J2 „der rest wie empfohlen von dir“ - J2 is this
Core record and format 19 - and „ok, go“; 2026-12-04: „Slice 1 in neuer Session bauen, ohne Zweitmeinung“ - Manu waives
the review of record; AD-044 §17 answers the points of §14)

Freeze rule (§7): (1) requirement - an artist-captured jaw setup (the jaw bone, its captured open rotation and slide,
the slide's curve) must survive Undo, save / load, rename and delete with the bone it names (Manu 2026-12-03, AD-044
§3.5); (2) not solvable with the public API: the AD-043 reasoning (a value saved with the scene and validated against
the rig belongs in the Core's model; an app-level section would be lost silently by an older build); (3) documented in
AD-044 §3.3 / §3.5; (4) smallest extension, **data only**: `src/core/rig.py` gains `JawControl` (frozen: `bone` a
`BoneId`; `open_rotation: Mat3 | None` with the closed-lid rule - orthonormal within 1e-9, det +1, not the identity,
below 180°; `open_translation: Vec3`, finite, `(0, 0, 0)` by default, non-zero only with a rotation, a zero normalized
to `+0.0`; `curve: float` in `[0, 1]`, default `JAW_CURVE_DEFAULT` = 0.5 `PROVISIONAL`; `to_dict` / `from_dict` with an
absent rotation = None, an absent translation = zero, `curve` always written, unknown keys, explicit nulls and a written
zero translation refused) and `Rig.jaw_controls: tuple[JawControl, ...] = ()` (fourth field), validated fail-closed on
construction (the bone exists, strictly ascending by bone - one per bone -, never the eye or a lid bone of a
`LidControl`, whichever of the two is added second); `Rig.jaw_control(bone)`, `with_jaw_control(control)` (insert or
replace by bone), `without_jaw_control(bone)` (`KeyError` when absent), via `dataclasses.replace` (AD-043 condition A).
`without_bone(b)` drops the jaw control whose bone is `b`; re-parenting unchanged. The closed-lid validator is now the
shared `_proper_turn` (renamed from `_lid_rotation`; the same accept / refuse behaviour, the identity refusal's text
generalized). `src/core/serialization.py` writes **version 19** only when the rig has a jaw control (else 4-18 as before;
a rig without jaw controls is the same text), the rig key `"jaw_controls"` after `"lid_controls"` (a non-empty list in
bone order); reads 2-19; invalid (the file is refused): a `"jaw_controls"` key in a file below 19, an empty list and
every invalid control. `JawControl` exported from `core`. Not touched: `Bone`, `BonePose` (it is `src/mirai`'s),
`Mesh`, `Mesh.face_regions`, the weights kind, `Scene`, `HistoryStack`, `LidControl`'s fields and file form, every
existing signature (`Rig(bones, counter, lid_controls)` keeps working); no NumPy in the Core. The world-space carry of a
rest edit (AD-044 §4.3) and everything a slider does are `src/mirai`'s business (slice 2). Existing tests unchanged
except the seven assertions that pinned 19 as the first unknown version (`test_rig.py`, `test_eye_sclera.py`,
`test_bone_link_format.py`, `test_paint_format.py`, `test_look_format.py`, `test_look_maps_format.py`,
`test_look_regions_format.py`: now 20) and in `test_lid_control_format.py` the same pin (now: 2-19 read, 20 refused)
and two carry cases for the two new update methods (the pinned method list). (5) contract tests
`tests/test_jaw_control_format.py` (the control's and the rig's value rules incl. the lid cross-check from both sides,
the rotation rule shared with `LidControl` on the same matrices, a refused update changes nothing, insert / replace /
remove, every pure rig update carries the jaw control - one case per method, the method list pinned -, `without_bone`,
no-control equivalence incl. `Gollum_Head_09_rigging_02` byte-identical at v17 and a lid-only rig at v18, v19 round trip
on the JSON text with key order, the version by content, 2-19 read and 20 refused, "jaw_controls" below 19 and every
invalid value refused with the input unchanged).

**Decision:** AD-043 slice 1, the lid controls of the rig, Core part (2026-12-03;
[AD-043](AD-043-LID-CONTROLS.md) §3.4 / §3.5 / §17; Manu 2026-12-03: „OK, L1-L8 ja“ - L7 is this Core field and format
18 - and „Slice 1 in neuer Session bauen“; the planning-project review §14.1 with conditions A-C is the review of record)

Freeze rule (§7): (1) requirement - an artist-captured lid setup (per eye: the eye bone, the upper / lower lid bone and
their captured closed rotations) must survive Undo, save / load, rename and delete with the bones it names (Manu
2026-12-02, AD-043 §3.5); (2) not solvable with the public API: a value saved with the scene and validated against the
rig must be in the Core's model (`core.serialization` cannot import `src/mirai`; the `Rig` / `SceneObject.bone`
precedent), and an app-level section (option C) would be lost silently by an older build and need an Undo companion for
every bone delete (§3.3); (3) documented in AD-043 §3.4 / §3.5; (4) smallest extension, **data only**: `src/core/rig.py`
gains `LidControl` (frozen: `eye` a `BoneId`, `upper` / `lower` `BoneId | None`, `upper_closed` / `lower_closed` a
closed rotation only with its bone - 3x3 rows, orthonormal within 1e-9 and det +1 (the `ObjectTransform` check), not the
identity, `1 + trace > 1e-9` i.e. below 180° (`PROVISIONAL` tolerance); eye / upper / lower distinct; `to_dict` /
`from_dict` with absent keys = None, unknown keys and explicit nulls refused) and `Rig.lid_controls: tuple[LidControl,
...] = ()`, validated fail-closed on construction (every referenced bone exists, ascending by eye with at most one per
eye, a lid bone in at most one control and never another control's eye); `Rig.lid_control(eye)`,
`with_lid_control(control)` (insert or replace by eye), `without_lid_control(eye)` (`KeyError` when absent).
`without_bone(b)` drops a control whose eye is `b` and clears the side (bone and closed rotation) whose lid bone is `b`;
re-parenting unchanged, so a bone delete stays one rig value and Undo restores the setup. **Review condition A:** every
`Rig.with_*` and `without_bone` now builds its result with `dataclasses.replace(self, ...)` (before: `Rig(bones,
counter)` by hand), so a field it does not touch is carried structurally. `src/core/serialization.py` writes **version
18** only when the rig has a control (else 4-17 as before; a rig without controls is the same text), the rig key
`"lid_controls"` (a non-empty list in eye order; absent = none); reads 2-18; invalid (the file is refused): a
`"lid_controls"` key in a file below 18 (`Rig.from_dict` alone would read it, F-7 / AD-036 §13.1 tightening), an empty
list and every invalid control. `LidControl` exported from `core`. Not touched: `Bone`, `Mesh`, the weights kind,
`Scene`, `HistoryStack`, every existing signature (`Rig`'s positional `(bones, bone_id_counter)` keeps working; the new
field is third with a default); no NumPy in the Core. What a slider does with a control is `src/mirai`'s business
(AD-043 §4, slice 2). Existing tests unchanged except the seven assertions that pinned 18 as the first unknown version
(`test_rig.py`, `test_eye_sclera.py`, `test_bone_link_format.py`, `test_paint_format.py`, `test_look_format.py`,
`test_look_maps_format.py`, `test_look_regions_format.py`: now 19). (5) contract tests `tests/test_lid_control_format.py`
(the control's and the rig's value rules, a refused update changes nothing, insert / replace / remove, every pure rig
update carries the controls - one case per method, the method list itself pinned -, `without_bone`'s rules, no-control
equivalence incl. `Gollum_Head_09_rigging_02` byte-identical at v17, v18 round trip on the JSON text with key order,
the version by content, 2-18 read and 19 refused, "lid_controls" below 18 and every invalid value refused with the input
unchanged).

**Decision:** AD-039 §9 (S6), the region materials of an object, Core part (2026-11-24;
[AD-039](AD-039-LOOKDEV-P3.md) §9 / §22; Manu on LD-D8 (Q-P3-1), 2026-11-24: „A, Regionen wie vorgeschlagen“ - face
regions at the object (`core.RegionLook`, `SceneObject.look_regions`, ≤ 4 entries, the later one wins on overlap, by
region name, a rename carries the entry, a missing region is ignored) - the go for this change, §12 point 5)

Freeze rule (§7): (1) requirement - the mouth interior, the wet lip line and the like need their own LookDev material on
part of the head mesh, which is posed, morphed and subdivided as one object; the materials belong to the object and
travel with it through Undo / Redo, save / load, Duplicate, mirror copy, Detach and the scene reset like `look` itself
(AD-039 §9); (2) not solvable with the public API: `SceneObject.look` is one `LookMaterial` and `LookMaterial.from_dict`
takes exactly its field names, so a per-region material cannot ride beside it; a session table would lose the materials
on save (the AD-038 §18 reason); a separate mouth object (Detach, no code) opens a boundary along the lip line where
SubD rounds differently (§9 "why not a separate object"); (3) documented in AD-039 §9 / §22; (4) smallest extension,
**data only**: `src/core/scene.py` gains `RegionLook` (frozen: `region` a non-empty name text, `look` a `LookMaterial`;
`to_dict` / `from_dict` with exactly those two keys), `LOOK_REGIONS_MAX` = 4 and `SceneObject.look_regions: tuple
[RegionLook, ...] = ()` - a property whose setter refuses anything but a tuple of `RegionLook`, more than four entries or
a repeated region name (`TypeError` / `ValueError`, never repaired); the order is kept and is the meaning (the later
entry wins on overlap). Whether the region exists in the mesh, which faces it holds, how a rename carries the entry and
how it is drawn are `src/mirai`'s / `src/viewport`'s business (the Core does not look into `Mesh.face_regions` for it).
`src/core/serialization.py` writes **version 17** only when an object has region materials (else 4-16 as before; a scene
without them is the same text), the object key `"look_regions"` (a non-empty list of entries; absent = none); reads
2-17; invalid (the file is refused): a `"look_regions"` key in a file below 17, an empty list and every invalid entry.
Exported from `core`. Not touched: `Mesh` (its `face_regions` stay as they were), `LookMaterial`, `LookMaps`,
`Operation`, `HistoryStack`, `Selection`, every other field and signature; no NumPy in the Core. Existing tests unchanged
except the six assertions that pinned 17 as the first unknown version (`test_rig.py`, `test_eye_sclera.py`,
`test_bone_link_format.py`, `test_paint_format.py`, `test_look_format.py`, `test_look_maps_format.py`: now 18). (5)
contract tests `tests/test_look_regions_format.py` (value rules, ≤ 4 and unique names, the order kept, a refused value
changes nothing, an object without region materials = the v16 / v15 text, v17 round trip on the JSON text, the version
by content, "look_regions" below 17 and 18 refused, every invalid group refused, several objects) and
`tests/test_look_regions.py` (the application part).

**Decision:** AD-039 §10 (S7), the image maps of a LookDev material, Core part (2026-11-24;
[AD-039](AD-039-LOOKDEV-P3.md) §10 / §20; Manu on Q-P3-2 „Map-Pfade“ and „S7 jetzt vorziehen“, 2026-11-24 — the paint
channel decision and the go for this change, §12 point 5)

Freeze rule (§7): (1) requirement - roughness, normal and translucency maps (ZBrush or external painting) belong to the
object's LookDev material and travel with it through Undo / Redo, save / load, Duplicate, mirror copy, Detach and the
scene reset like the material itself (AD-039 §10); (2) not solvable with the public API: `LookMaterial` is frozen and
`from_dict` takes exactly its field names, so a map path cannot ride beside it; a session table would lose the maps on
save (the AD-038 §18 reason); (3) documented in AD-039 §10 / §20; (4) smallest extension, **data only**:
`src/core/scene.py` gains `LookMaps` (frozen: `roughness` / `normal` / `translucency` each a non-empty path text or
None, at least one set; `normal_strength` a number in [0, `LOOK_NORMAL_STRENGTH_MAX` = 2]; `normal_green_down` a bool;
`ValueError` otherwise, never clamped; `to_dict` writes only the set maps and both values, `from_dict` takes exactly
those keys) and `LookMaterial.maps: LookMaps | None = None` (the `EyeLook.iris` precedent: absent in the dict = none,
so every v15 look keeps its text; `"maps": null` is refused). `src/core/serialization.py` writes **version 16** only
when a material has maps (else 4-15 as before; a scene without maps is the same text); reads 2-16; invalid (the file is
refused): a `"maps"` key in a file below 16 and every invalid map group. Exported from `core`. What a path means
(scene-relative, the copy into `<scene>_textures/` on save), the size check, the Undo step (`ObjectLookCommand`) and the
drawing live in `src/mirai` / `src/viewport`. Not touched: `Mesh`, `Operation`, `HistoryStack`, `Selection`,
`ObjectMaterial`, every other field and signature; no NumPy in the Core. Existing tests unchanged except the five
assertions that pinned 16 as the first unknown version (`test_rig.py`, `test_eye_sclera.py`,
`test_bone_link_format.py`, `test_paint_format.py`, `test_look_format.py`: now 17). (5) contract tests
`tests/test_look_maps_format.py` (value rules, defaults, the field's type, a material without maps = the v15 text, v16
round trip on the JSON text, the version by content, "maps" below 16 and 17 refused, every invalid group refused) and
`tests/test_look_maps.py` (the application part).

**Decision:** AD-038 §18 (LD-2), the LookDev material of an object, Core part (2026-11-21;
[AD-038](AD-038-LOOKDEV-ROOM-M1.md) §13.4 / §18; Manu: „LookDev LD-2 umsetzen“ — the go for this change, LD-D12)

Freeze rule (§7): (1) requirement - the organic LookDev material an artist picks per object travels with the object
through Undo / Redo, save / load, Duplicate, mirror copy, Detach and the scene reset (proposal §5, LD-D12); (2) not
solvable with the public API: `SceneObject` has `__slots__`; the M1 session table keyed by `ObjectId` is transient and
would need a remap on every load for persistence (AD-024 §1.2, the same reason as AD-037 D2); `ObjectMaterial` is the
Worklight's and is never mapped (proposal §4.3); (3) documented in AD-038 §7 / §18 and the proposal §4 / §5;
(4) smallest extension, **data only**: `src/core/scene.py` gains `LookMaterial` (frozen: `preset` non-empty text,
`base_color` / `wrap_tint` / `backscatter_color` three numbers in [0, 1], `albedo_source` in `LOOK_ALBEDO_SOURCES` =
("texture", "color"), `roughness` / `specular` / `wrap` / `backscatter` numbers in [0, 1], `adjusted` a bool;
`ValueError` otherwise, never clamped; `to_dict` / `from_dict` with exactly the field names) and
`SceneObject.look: LookMaterial | None = None` (a slot and a keyword; `TypeError` otherwise). The field set is M1's
(AD-038 §7), unchanged. `src/core/serialization.py` writes `"look"` only when set and **version 15** only when an object
has one (else 4-14 as before; a scene without looks is the same text); reads 2-15; invalid (the file is refused): a
`"look"` key in a file below 15 and every invalid material. Exported from `core`. Presets, the Neutral fallback, F0
(0.08 x level), the Undo step (`ObjectLookCommand`, the Core `Command` protocol) and the drawing live in `src/mirai` /
`src/viewport`. Not touched: `Mesh`, `Operation`, `HistoryStack`, `Selection`, `ObjectMaterial`, every other field and
signature; no NumPy in the Core. Existing tests unchanged except the four assertions that pinned 15 as the first unknown
version (`test_rig.py`, `test_eye_sclera.py`, `test_bone_link_format.py`, `test_paint_format.py`: now 16). (5) contract
tests `tests/test_look_format.py` (value rules, defaults, the field's type, no-look equivalence on the text of a v12 and
the painted v14 Gollum scene, v15 round trip on the JSON text, the version by content, 2-14 read and 16 refused, a
"look" key below 15 and every invalid material refused) and `tests/test_lookdev_persistence.py` (the application part).

**Decision:** AD-037 Phase 1d, the paint layers of an object, Core part (2026-11-18;
[AD-037](AD-037-TEXTURE-PAINT.md) §2; Manu: „P-1 ja, P-2 ja, P-3 Go, P-4 ja, P-6 ja“ on the
[Paint Room audit](../research/TEXTURE_PAINT_ROOM_ARCHITECTURE_AUDIT_2026-11-18.md) §11 — P-3 is the go for this change)

Freeze rule (§7): (1) requirement - paint layers painted in UV space travel with their object through Undo / Redo, save /
load, Duplicate, mirror copy, Detach, delete / Undo and the scene reset, with the object's texture untouched beneath them
(audit §4.3, P-4); (2) not solvable with the public API: `SceneObject` has `__slots__`, a side table keyed by `ObjectId`
would need a remap on every load and puts the object's data in two places (AD-024 §1.2, audit option D2); pixels in the
Mesh or its journal were rejected (images are not mesh data, AD-026 §1.3; megabytes per stroke in the journal, audit D3);
(3) documented in AD-037 §2 and the audit §4.3; (4) smallest extension, **data only, no pixels**: `src/core/scene.py`
gains `PaintLayer` (frozen: `name` non-empty text, `image: str | None` a path or None = transparent without a file,
`opacity` a number in [0, 1], `visible` a bool, `blend` in `PAINT_BLEND_MODES` = ("normal",); `ValueError` otherwise),
`PaintStack` (frozen: `width`, `height` integers 1..`PAINT_MAX_SIZE` = 8192, `layers` a non-empty tuple with unique
names; `to_dict` / `from_dict` with exactly the field names) and `SceneObject.paint: PaintStack | None = None` (a slot
and a keyword; `TypeError` otherwise). `src/core/serialization.py` writes `"paint"` only when set and **version 14** only
when an object has paint (else 4-13 as before; a scene without paint is the same text); reads 2-14; invalid (the file is
refused): a `"paint"` key in a file below 14 and every invalid stack. Exported from `core`. Pixels, strokes, their Undo
(`PaintStrokeCommand`, the Core `Command` protocol), the texel map and the PNG files live in `src/mirai/paint`. Not
touched: `Mesh`, `Operation`, `HistoryStack`, `Selection`, `ObjectTransform`, every other field and signature; no NumPy in
the Core. Existing tests unchanged except the three assertions that pinned 14 as the first unknown version
(`test_rig.py`, `test_eye_sclera.py`, `test_bone_link_format.py`: now 15). (5) contract tests `tests/test_paint_format.py`
(value rules, defaults, the field's type, no-paint equivalence on the Gollum scene's text, v14 round trip on the JSON
text, the version by content, 2-13 read and 15 refused, a "paint" key below 14 and every invalid stack refused).

**Addendum 2026-11-19 (AD-037 Phase 3, P-12; Manu: „Normal + Multiply“):** `PAINT_BLEND_MODES` gains `"multiply"`
(now `("normal", "multiply")`) - one more allowed value of the existing `PaintLayer.blend`, no new field, no signature
change; the format stays **v14** (a build that knows only `"normal"` refuses such a file with the validation error, as
planned in Phase 1). Contract test `tests/test_paint_format.py` (the tuple pinned; an unknown blend such as `"screen"`
still refused).

**Addendum 2026-12-06 (AD-037 Phase 5, material channels; Manu 2026-12-06: „Dasselbe + Durchscheinen“, „Ebene gehört
einem Kanal (Empfohlen)“, „LookDev-Licht im Raum (Empfohlen)“ - the build of the channels, read as the go for this
field):** Freeze rule (§7): (1) requirement - painted roughness / specular / relief / translucency layers must travel
with their object exactly like colour layers (Undo, save / load, Duplicate, UV transfer) and an older build must refuse,
not misread, them (a grey layer read as colour would paint grey over the skin); (2) not solvable with the public API:
the channel is a property of each layer (Mari's model, decided), a side table or a name convention would break on
rename and merge; (3) documented in [AD-037](AD-037-TEXTURE-PAINT.md) §15; (4) smallest extension, **data only**:
`PaintLayer.channel` (one of `PAINT_CHANNELS` = ("color", "roughness", "specular", "relief", "translucency"),
default "color", `ValueError` otherwise), `PaintStack.channel_layers(channel)` and `PaintStack.channels` (read-only
helpers); `to_dict` writes `"channel"` only when not "color", `from_dict` refuses `"channel": "color"`.
`src/core/serialization.py` writes **version 21** (`PAINT_CHANNEL_FORMAT_VERSION`) at the top of the cascade when a
stack has a layer outside "color" (else as before: a colour stack is the same text); reads 2-21; refused: a
`"channel"` key below 21. Version 21 had been planned for AD-045 slice 2 (drivers), not yet built: by the rule
„whichever is built first“ (AD-046 §5.3) the channels take 21 and the drivers 22 (AD-045 header). Not touched: pixels
(still none in the Core), `PAINT_BLEND_MODES`, every other field and signature. Existing tests unchanged except the
assertions that pinned 21 as the first unknown version (now 22; the read loops 2-21). (5) contract tests
`tests/test_paint_format.py` (one channel per layer, "color" absent in the file, the helpers, v21 only with a channel,
refused below 21 and with an unknown channel).

**Decision:** AD-036 slice 1, the bone link of a rigid part, Core part (2026-11-18;
[AD-036](AD-036-EYES-TEETH-AND-LIDS-ON-THE-RIG.md) §9, checklist §13.1; Manu: „Baue AD-036, Scheiben 1–2; §13 zuerst als
Checkliste“ — the build of the slice that is this change, read as the E4 go)

Freeze rule (§7): (1) requirement - rigid parts (eyes, teeth) follow a bone, and the relation is saved with the scene
and is an Undo step (AD-036 §0, §4.1); (2) not solvable with the public API: a relation saved with the scene must be in
the Core's model (`core.serialization` cannot import `src/mirai`; the `MirrorPair` / `Rig` precedent); weights cannot
carry an eye (AD-036 §3.2, F-7), the `"view"` section has no Undo and is view state; `SceneObject.parent` is group
membership (F-10); (3) documented in AD-036 §9.1 and the §13.1 checklist; (4) smallest extension, **data only**:
`src/core/scene.py` gains `SceneObject.bone: BoneId | None = None` (a slot and a keyword; a `BoneId` >= 0, else
`TypeError` / `ValueError`; whether the rig has the bone is not checked in memory - a dead link follows nothing, AD-036
§4.1). `src/core/serialization.py` writes `"bone"` only when set and **version 13** only when an object has a link (else
4-12 as before; a scene without a link is the same text); reads 2-13; invalid (the file is refused): a `"bone"` key in a
file below 13, a value that is not a non-negative int (`bool` refused), a link without a rig, an id at or above the rig's
`bone_id_counter`; an id below it that the rig lacks loads as a dead link. Not touched: `Rig`, `Bone`, `Mesh`, the
weights kind, every operation, `HistoryStack`, `MeshDeltaCommand`, every other field and signature. Existing tests
unchanged except the two assertions that pinned 13 as the first unknown version (`test_rig.py`, `test_eye_sclera.py`:
now 14). (5) contract tests `tests/test_bone_link_format.py` (the field's types, no-link equivalence on the Gollum
scene's text, v13 round trip on the JSON text, the version by content, 2-12 read and 14 refused, every invalid case,
the dead link).

**Decision:** AD-035 M1, the sclera's colour map, Core part (2026-11-17; [AD-035](AD-035-SCLERA-COLOUR-MAP.md) §2,
[research audit](../research/EYE_LOOKDEV_SCLERA_SURFACE_ASSESSMENT_2026-11-17.md) §6 option O1; Manu: "M1 is approved
for implementation … This task authorizes the required additive Core change and scene format v12", S-2)

Freeze rule (§7): (1) requirement - an eye's sclera colour map survives Undo / Redo, save / load, Save As, duplicate,
mirror copy and the morph-view twins like every eye value, independently of the iris image (`SceneObject.texture`);
(2) not solvable with the public API: it belongs to the eye's value, which the Core validates and the file carries (the
`EyeSpec` / `EyeLook` precedent); `SceneObject.texture` is the iris image (AD-033 §4.1) and a second object slot would
need every copy path extended by hand (audit §6 O2); (3) documented in AD-035 and the audit; (4) smallest extension,
**data only**: `src/core/scene.py` gains `EyeSpec.sclera_texture: str | None = None` (the 19th field, after `look`;
`None` = no map; otherwise a non-empty string without NUL, else `ValueError`; a plain path string whose meaning -
scene-relative on disk, the image's layout - `src/mirai` decides, as for `SceneObject.texture`). `EyeSpec.to_dict`
writes `"sclera_texture"` only when set and `from_dict` accepts it as optional (absent or `null` = none), so **v9-v11
files read unchanged**. `src/core/serialization.py` writes **version 12** only when an eye has a map (else 4-11 as
before) and reads 2-12; an invalid path makes the file invalid. Not touched: `Mesh`, `Operation`, `HistoryStack`,
`SceneObject`, `EyeLook`, `EyeIris`, every other field and signature. Existing tests unchanged except the assertion
that pinned 12 as the first unknown version (`test_rig.py::test_versions_2_to_8_are_read`: now 13). (5) contract tests
`tests/test_eye_sclera.py` (validation, optional, v9-v11 written and read as before, v12 only with a map and the older
version again without it, 13 refused, an invalid path refused; the app path: Undo, copies, save / load, presets).

**Decision:** Eye LookDev phase 4, the iris values, Core part (2026-11-16; [AD-033](AD-033-EYE-PREVIEW-IN-THE-WORKLIGHT.md)
§18, [assessment](../research/EYE_LOOKDEV_PHASE2_ASSESSMENT_2026-11-16.md) §C roadmap #4, #5, #7; Manu: "1 go (v11)")

Freeze rule (§7): (1) requirement - the iris's values (key through the cornea, crescent, rim shadow, relief, pupil edge
and margin) survive Undo / Redo, save / load, duplicate, mirror copy and presets like every look value; (2) not
solvable with the public API: they belong to the eye's look, which the Core validates and the file carries (the
`EyeLook` precedent); (3) documented in AD-033 §18 and the assessment; (4) smallest extension, **data only**:
`src/core/scene.py` gains `EyeIris` (frozen, 9 fields, validated with `ValueError`: `light`, `rim_shadow`, `relief`,
`pupil_margin` in [0, 1], `crescent` in [0, 2], `pupil_edge_mm` in [0, 2], positive `rim_shadow_mm` / `relief_mm`,
`relief_source` one of `EYE_RELIEF_SOURCES` ("luminance", "alpha"); `to_dict` / `from_dict` with exactly the field names)
and `EyeLook.iris: EyeIris | None = None` (the 12th field, the only one with a default; `None` = neutral; no default
numbers in the Core - the app's are `mirai.eye_object.DEFAULT_IRIS`). `EyeLook.to_dict` writes `"iris"` only when set and
`from_dict` accepts it as optional, so a look without iris values is written as in v10 and **v10 files read unchanged**
(Manu's phase 3 files). `src/core/serialization.py` writes **version 11** only when a look has iris values (else 4–10 as
before) and reads 2–11; an invalid iris makes the file invalid. Exported from `core`. Not touched: `Mesh`,
`Operation`, `HistoryStack`, `SceneObject`, `EyeSpec`, every other field and signature. Existing tests unchanged except
the assertion that pinned 11 as the first unknown version (`test_rig.py::test_versions_2_to_8_are_read`: now 12).
(5) contract tests `tests/test_eye_iris.py` (validation, optional and typed, v11 only with iris values and the v10 file
again without them, a v10 file read as before, an invalid iris refused; the app path: Undo, preview, save / load).

**Decision:** Eye LookDev phase 3, the eye's look, Core part (2026-11-16; [AD-033](AD-033-EYE-PREVIEW-IN-THE-WORKLIGHT.md)
§17, [assessment](../research/EYE_LOOKDEV_PHASE2_ASSESSMENT_2026-11-16.md) §D change 1; Manu I-5: "Core Change erlaubt")

Freeze rule (§7): (1) requirement - the eye's reflection and lid values (wet sclera, irregularity, soft key highlight,
lid shadow, lid band) survive Undo / Redo, save / load, duplicate, mirror copy and presets like every eye value;
(2) not solvable with the public API: they belong to the eye's value, which the Core validates and the file carries
(the `EyeSpec` precedent); a side table would live outside the file format; (3) documented in AD-033 §17 and the
assessment; (4) smallest extension, **data only**: `src/core/scene.py` gains `EyeLook` (frozen, 11 fields, validated
with `ValueError`: four amounts in [0, 1], `irregularity_deg` in [0, 10], positive sizes, `sclera_roughness` in (0, 1],
`seed` an int in [0, 2**31), `-1 < lid_lower < lid_upper < 1`; `to_dict` / `from_dict` with exactly the field names) and
`EyeSpec.look: EyeLook | None = None` (the 18th field, the only one with a default; `None` = neutral; no default numbers
in the Core - the app's are `mirai.eye_object.DEFAULT_LOOK`). `EyeSpec.to_dict` writes `"look"` only when set and
`from_dict` accepts it as optional, so an eye without a look is written as in v9. `src/core/serialization.py` writes
**version 10** only when an eye has a look (else 4–9 as before) and reads 2–10; an invalid look makes the file invalid.
Exported from `core`. Not touched: `Mesh`, `Operation`, `HistoryStack`, `SceneObject`, every other field and
signature. Existing tests unchanged except the assertion that pinned 10 as the first unknown version
(`test_rig.py::test_versions_2_to_8_are_read`: now 11). (5) contract tests `tests/test_eye_object.py` (look validation,
optional and typed, v10 only with a look and the v9 file again without one, an invalid look refused) and
`tests/test_eye_lab.py` (the app path: Undo, preview, save / load).

**Decision:** AD-033 eye object, Core part (2026-11-15; [AD-033](AD-033-EYE-PREVIEW-IN-THE-WORKLIGHT.md) §4; Manu:
"Q-E1 ja, Q-E2 ja, Rest wie vorgeschlagen, Einheit cm")

Freeze rule (§7): (1) requirement — a parametric eye object whose values (anatomy, iris fit, limbus look) survive Undo /
Redo, save / load, duplicate, delete / undo and the scene reset (AD-033 §1, §4); (2) not solvable with the public API:
`SceneObject` has `__slots__`, a side table keyed by `ObjectId` would live outside the file format and need a remap on
every load (AD-024 §1.2); (3) documented in AD-033; (4) smallest extension, **data only**: `src/core/scene.py` gains
`EyeSpec` (frozen, 17 fields, every value validated with `ValueError`: the anatomy in eye-local units with its
geometric constraints, the iris fit (both or neither, `0 < pupil < limbus <= 1`), the limbus look (`limbus_level` 0–3,
`colour_source` "shader" / "image", `limbal_colour` in [0, 1], positive widths, `strength` in [0, 1], `overlap_mm` >= 0,
booleans as booleans); `to_dict` / `from_dict` with exactly the field names) and `SceneObject.eye: EyeSpec | None =
None` (one slot, one keyword argument; `None` = not an eye; no default numbers in the Core — the app's defaults are
`mirai.eye_object.DEFAULT_EYE`). `src/core/serialization.py` writes **version 9** only when an object is an eye
(`"eye": {...}`, absent = not an eye; else 4–8 as before) and reads 2–9; an invalid eye makes the file invalid. Exported
from `core`. The shell mesh, the refusals (component editing, Apply transform, Attach, a front-to-back mirror), the
Undo command (`ObjectEyeCommand`) and the drawing live in `src/mirai` / `src/viewport`. Not touched: `Mesh`,
`Operation`, `HistoryStack`, `ObjectTransform`, `Selection`. Existing tests unchanged except the assertion that pinned 9
as an unknown version (`test_rig.py::test_versions_2_to_8_are_read`: now 10). (5) contract tests `tests/test_eye_object.py`
(value, validation, default None, v9 round trip, v8 without eyes, invalid eye refused, the shell) and
`tests/test_application_eye.py` (the app path).

**Decision:** AD-028 skeleton and skinning, Core part (2026-11-02; [AD-028](AD-028-SKELETON-AND-SKINNING.md) §3, §9;
Manu's go 2026-11-02: "Go for AD-028 and the Core change with C1–C3; S1–S8 as recommended")

The reserved `LayerKind.WEIGHTS` is built, and the Scene's reserved `rig` slot holds a typed value. **Weights**
(`core/mesh.py`): a value is 1–4 pairs `(key, w)` — opaque int keys in `[0, 2^31)` (the app's `BoneId`s), `0 < w ≤ 1`,
keys ascending, `Σw ≤ 1` with the object's share `1 − Σw` implicit, the default `()` never stored; every write
canonicalizes (W1–W4: zero weights dropped, sorted, `Σw ≤ 1 + 1e-9` divided out, the snap — `Σw` within 1e-12 of 1
becomes exactly 1.0 by `math.fsum`, the smallest weight taking the last ulp so the form is idempotent); invalid values
raise `MeshError` before any write. **One per-kind combiner** `combine_values(kind, sources, rule)` (exported) is
used by all four places that combine values — `_origin_values` (`add_vertex(origin=…)`, `split_face(origins=…)`),
`_blend_values` (`split_edge`), `collapse_edge` and `collapse.py` `_layer_means`; for weights the convex combination
per key, the four largest kept (ties: the smaller key) and renormalized, then the snap; for vectors each place keeps
its AD-025 Phase 2 expression bit for bit (rules `"affine"`, `"midpoint"`, `"mean"`). Storage
(`core/layer_storage.py`): `PackedWeights` over the same append-only `LayerSlots` — four 32-bit keys, four float64
weights and a count byte per slot (49 bytes), the `PackedValues` mapping semantics, copy-on-write unchanged. File:
the layer entry with `"kind": "weights"`, values `[[key, w], …]`, accepted only in canonical form. **Rig**
(`core/rig.py`, new): `Bone` / `Rig` (frozen, validated: ids below the counter and unique, parents exist, no cycle,
unique names, no degenerate bone), pure updates (`with_new_bone` never reuses an id; `without_bone` re-parents the
children), `rest_frame` (AD-028 §3.1), dict round trip; `BoneId` (`core/ids.py`); `Scene.rig: Rig | None` (a typed
property, `None` as before). `serialization.py` writes **version 7** only when the scene has a rig or a mesh a weights
layer (else 4 / 5 / 6 as before) and reads 2–7; an invalid rig makes the file invalid. Freeze rule (§7):
(1) requirement — the jaw scenario: bones and weights that survive topology edits, Undo, Knife checkpoints,
rollback and save / load (Manu 2026-10-29); (2) weights outside the Mesh desynchronize on Undo, checkpoints and
rollback and give new points no values (AD-025 X-1, X-2); the rig needs a typed, immutable value for History and a
validated file, which the Core can only do for a type it knows (the `MirrorPair` / `ObjectMaterial` precedent);
(3) AD-028 and its review DEVCHAT-001; (4) smallest extension — not touched: `Operation`, `OperationContext`,
`HistoryStack`, `MeshDeltaCommand`, `MeshStateCommand`, `Selection`, the journal's record shapes, every existing
signature's behaviour; **a mesh without a weights layer and a scene without a rig are byte-identical** (export,
file version; checked by a differential run against `main` and pinned bit-wise for the moved vector arithmetic);
(5) contract tests `tests/test_weights_layer.py` (T-1: W1–W4, the combiner against an exact rational oracle, each
primitive's rule, refusals with mesh and counters unchanged, layered random journal sequences with a weights layer,
nested rollback, the file, `PackedWeights` against a dict oracle, the vector branch bit for bit),
`tests/test_rig.py` (T-2), `tests/mesh_invariants.assert_weights_value`; every existing layer test and the T-1 / T-2
journal oracles unchanged and green, except the one assertion that pinned the reservation itself
(`test_point_layers.test_layer_info_validation`: a weights layer now exists and refuses a vector value).

## 2. Was vor dem Freeze validiert wurde

### Phase A — Invarianten

- gültige Vertex-/Edge-/Face-Referenzen
- keine doppelten Vertices in Face-Boundaries
- bidirektionale Edge↔Face-Adjazenz
- keine Self-Loops
- maximal zwei Faces pro Edge für die V1-Manifold-Annahme
- keine stale Edge-Endpunkte nach Collapse

### Phase B — Topologie

`split_edge`, `collapse_edge` und `connect_vertices` wurden in relevanten Boundary-/Interior-/Fan-/Merge-Szenarien geprüft.

### Phase C — Identitätskontinuität

Für jede Topologieoperation wurden die vollständigen Mengen von Vertex-, Edge- und Face-IDs vor und nach der Mutation verglichen. Damit ist nicht nur die Existenz einzelner IDs, sondern auch nachvollziehbar, welche Elemente bleiben, verschwinden oder neu entstehen.

Der Core liefert dafür bewusst noch kein allgemeines Change-Set-/Provenance-System. Die vollständigen Diffs sind über die öffentliche Query-API extern rekonstruierbar.

### Phase D — Undo / Redo

Topologieänderungen können über `MeshStateCommand` mit Vorher-/Nachher-Snapshots exakt rückgängig gemacht und wiederhergestellt werden.

`Mesh.load_state()` stellt den Zustand in-place wieder her. Der ID-Allocator bleibt dabei monoton; Undo darf keine bereits verwendete ID erneut verfügbar machen.

Die Topologie-Mutationen bleiben bewusst History-unabhängig. Ein Aufrufer entscheidet explizit, wann eine atomare Mutation als History-Command erfasst wird.

### Phase E — Serialisierung

Scene-/Mesh-Zustände wurden nach echten Topologie-Mutationssequenzen per Dict und JSON roundtripped.

Geprüft wurden unter anderem:

- vollständige Topologiebeziehungen
- exakte Allocator-Zählerstände
- Kollisionsfreiheit für Vertex/Edge/Face-IDs nach dem Laden
- bewusster Ausschluss von Selection und History aus der Persistenz
- reservierte V1-Subsystem-Plätze für Morph Targets, Rig und Animation
- Versionsprüfung
- leere Scene

Die reproduzierbare Standard-Core-Suite umfasst **29 `unittest`-Tests**. Die Architekturverträge aus `tests/test_core.py` werden anschließend separat ausgeführt und enthalten zusätzlich die Basis-Serialisierungsprüfungen. Die dedizierten 8 Phase-E-Tests in `tests/test_scene_serialization.py` existieren als ergänzende, separat ausführbare Regressionstests, sind aber aktuell **nicht Bestandteil von `tests.run_core_suite`**.

**Gesamtergebnis der Standard-Suite:** 29/29 `unittest`-Tests + Architekturvertrags-Checks, PASS.

## 3. Architekturabgleich mit der langfristigen Vision

Die langfristige Vision ist kein größerer Modellierer um seiner selbst willen, sondern ein lebendes, erweiterbares 3D-System, in dem Modellierung, Deformation, Rigging, Morphs und Animation auf einer gemeinsamen Scene weiterarbeiten können.

Der V1-Core verbaut diese Richtung nicht:

- stabile opaque IDs schaffen eine Grundlage für spätere Referenzen
- kontrollierte Topologie-Queries verhindern, dass spätere Systeme von konkreten Containern abhängen müssen
- History und Serialization sind eigenständige Core-Verantwortlichkeiten
- UI, Viewport und Renderer sind nicht Teil des Core
- zukünftige Deformations-/Morph-/Rig-Systeme sind nicht vorweggenommen

Wichtig: **Stable IDs allein lösen noch kein Skin-/Morph-Remapping.** Bei zukünftigen Topologieänderungen wird voraussichtlich ein zusätzliches Change-/Provenance-/Remapping-Konzept benötigt. Dieses gehört in eine spätere, durch konkrete Anforderungen motivierte Phase.

Damit bleibt insbesondere der gewünschte langfristige Workflow möglich:

```text
Model
  ↓
Rig / Deformation testen
  ↓
fehlende Geometrie erkennen
  ↓
Mesh weiter bearbeiten
  ↓
Deformation / Animation weiterverwenden
```

Der V1-Core muss diesen Workflow noch nicht vollständig implementieren; er darf ihn aber nicht durch falsche V1-Annahmen unnötig verhindern.

## 4. Bewusst NICHT Teil des Freeze

Folgende Systeme werden nicht nachträglich in Core V1 hineingezogen:

- Half-Edge-/Winged-Edge-Neuimplementierung
- generisches Change-Set-System — *seit 2026-10-21 als Änderungs-Journal im Core (§7.1, AD-023 §9)*
- Herkunfts-/Provenance-Metadaten — *bleibt draußen: seit 2026-10-27 werden Herkünfte beim Erzeugen eines Vertex
  angewendet, nicht gespeichert ([AD-025](AD-025-TOPOLOGY-PROVENANCE-AND-POINT-LAYERS.md) §4.1, §7.1)*
- Skin-Weight-Remapping — *seit 2026-11-02 im Core als Gewichts-Layer: Gewichte sind ein Punkt-Layer der Art
  WEIGHTS, neue Punkte bekommen ihre Gewichte über die angewendeten Herkünfte (Kantenmischung, baryzentrisch,
  Kopie, Mittelwert) wie Morph-Ziele ([AD-028](AD-028-SKELETON-AND-SKINNING.md) §3.3–§3.5, §7.1)*
- Morph Targets — *Speicherung seit 2026-10-27 im Core als Punkt-Layer (AD-025 Phase 2, §7.1; seit Phase 4 gepackt, §7.1);
  Auswertung (die Mischung mehrerer Ziele), Editier-Ansicht und Gewichte bleiben außerhalb (`src/mirai`)*
- Rigging / Bones — *seit 2026-11-02 liegen nur die Ruhedaten im Core (`core.rig`: Knochen mit Ruhelage,
  `Scene.rig`; AD-028 §3.1, §7.1); Pose, Auswertung (Skinning), Commands und Anzeige bleiben außerhalb (`src/mirai`)*
- Animation
- Soft Selection / Influence-System
- vollständiges Extension-/Plugin-System
- AI-Integration
- Renderer
- UI / Viewport

Diese Punkte bleiben zukünftige Architektur- und Implementierungsaufgaben.

## 5. Konsequenz für `src/`

`src/core/` ist ab diesem Punkt **Referenz- und Vertragsbasis** für die nächsten Produktionsschichten.

Neue Produktionssysteme sollen den Core konsumieren, nicht ihn für jede neue UI-/Viewport-/Tool-Anforderung umbauen.

Grundrichtung:

```text
UI ──────────┐
             │
Tools ───────┼──► Core (FROZEN V1)
             │
Viewport ────┘
```

Die konkrete Produktionsstruktur außerhalb des Core wird erst aus den inzwischen gewachsenen Experimenten und echten Anforderungen abgeleitet.

## 6. Beziehung zu den Experimenten

Die Experimente bleiben bewusst erhalten. Sie sind Erkenntnis- und Validierungsräume, keine automatisch zu übernehmenden Produktionsmodule.

Insbesondere der Viewport-V1-Praxistest hat die Core→Viewport-Schnittstelle praktisch validiert, ist aber weiterhin ein Experiment.

## 7. Freeze-Regel für die Zukunft

Vor einer Änderung am gefrorenen Core gilt:

1. konkrete neue Anforderung benennen
2. prüfen, ob sie mit den bestehenden öffentlichen APIs lösbar ist
3. falls nicht: Architekturproblem dokumentieren
4. kleinste notwendige Core-Erweiterung bestimmen
5. Tests/Vertrag ergänzen
6. Änderung erst dann durchführen

Damit bleibt V1 klein, stabil und verständlich, ohne die Weiterentwicklung des Gesamtsystems zu blockieren.
