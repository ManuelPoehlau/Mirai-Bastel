"""Morph targets in Production (AD-025 Phases 3 and 4, ARCH-02): several persistent targets per mesh.
Names, keys and texts `PROVISIONAL`.

What a target is: one vector point layer of the base mesh (`core.Mesh` point layers, AD-025 §4.2) —
offsets keyed by `VertexId` (Manu J-3 "relativ": the target follows later base edits). The Core owns
the values, their journal, Undo and the file; this module gives them their meaning:

- **Lifecycle** (`Application.create_morph_target` / `rename_` / `delete_`): one Undo step each, a
  layer-only `_mesh_transaction`. Phase 4: up to `MAX_TARGETS` per mesh; one of them is the
  **current target** (`MorphSurfaceProvider.current`, view state) that Tab, `N` and `+`/`-` act on,
  switched with `MORPH_NEXT` / `MORPH_PREVIOUS`; a new target becomes current.
- **Weight** (`MorphSurfaceProvider.weights`): view state per object and target in whole percent, -100 .. 200 —
  no Undo step (F-11, Manu 2026-10-17); saved with the scene in its `"view"` section (`mirai.view_state`, Manu
  2026-11-16). **Bake** (`MorphController.bake_mix`, Manu 2026-11-16): the shown mix becomes the base's rest shape,
  its weights go to 0 % - one Undo step that brings back positions and weights (`MorphWeightsCommand` as companion). The viewport shows the additive mix `b + Σ wᵢ·dᵢ`
  (`morph_mix`, the evaluation rule and its drift guard) through the H7 replacement surface: the edit
  object's faces (`surface_mesh`) and, H7-E, object entries (`entry_surfaces`, the base beside the
  editing view). The wire follows the mix (`wire_follows_surface`, Manu 2026-10-27). Since 2026-11-03
  (Manu, MODELING_ON_DEFORMED_SURFACES §15; AD-013 H7-R2 addendum) hover, picking, the overlays, the Knife and
  the drag mappings act on the edit object's mix too (`mix_of`, the app's `_query_cage`), read only: every
  edit still writes the base (rest positions); at 0 % and on the editing view the rest shape stays the cage, and in a
  pose the cage is the posed surface (MODELING_ON_DEFORMED_SURFACES §16, 2026-11-17; position and topology edits stay
  refused there) - Morph Lab 6a "Picking auf der Ruheform" superseded for base editing above 0 %. Morph + SubD together (H5b, Phase 4): the provider is the first stage of the app's
  `surface_chain.SurfaceChain`, the SubD preview reads the mixed cage (`MorphDisplay`).
- **Editing view** (H4, the §11 "editing-view mechanics" decided here, AD-025 §15): `TargetView`.
  The target is edited *beside* the base, as in the Morph Lab (J-5): a transient scene object whose
  mesh is an ID-identical copy of the base with positions `b + d`, placed beside the base, becomes
  the edit object. Every app tool runs on it unchanged (W/E/R, Tweak, Soft, Symmetry, Smooth, Relax,
  Loop Slide, Re-Symmetrize). It is never a document: never saved, never in the history. Every
  history push while it is open goes through `TranslatingHistory`: the view's change journal
  (`Mesh.watch`, keys only) names the points the gesture touched, their new offsets `p − b` are
  written into the base's layer in **one** recording, and that `MeshDeltaCommand` on the base mesh is
  what History keeps (F-8: a gesture on the view is not a position write; only touched points are
  written). The view's command itself is dropped — the view already shows its result; the view is
  then re-derived as `b + d` on those points (the definition, exact). Undo / Redo change the base's
  layer and the view follows (`TargetView.sync_from_base`). Anything on the view that is not a
  position change is refused before it runs by the view gate (`layer_declarations.view_refusal`:
  topology only on the base); `translate` is the fail-closed backstop (it reverts such a change).
  The view lives while it is the edit object: an Undo that brings back another edit object, `4`
  (refused), a scene load or the toggle key close it. Base and view share one visibility (Manu 2026-11-04, I2):
  Hide / Isolate / Show All on either act on the base's hidden set (`Application._hidden_owner`; same IDs).
  What sits in or on the base (eyes, teeth - every drawn Normal object) is drawn a second time beside the view,
  as viewport entries only (AD-033 §14, `ObjectController.view_twins`, Manu 2026-11-16).
- **The view in the pose** (AD-045 §3, slice 1, Manu 2026-12-04 K2/K3): while the rig is posed and the base bound,
  the view shows the pose - `V = skin(b + Σ_{i≠T} wᵢ·dᵢ + d_T)`, the other targets as dialled and the target at
  100 % (`PoseContext`; the same rules as `morph_mix.evaluate` and `skinning.evaluate`, so V equals the base beside
  it with the target at 100 %, bit for bit). The view stays unbound (no layers), so every tool sees plain positions.
  A gesture's move `Δ` of a point goes back through the point's skin map: `d_T' = d_T + M_v⁻¹·Δ`
  (`skinning.point_affine`; LBS is affine per point, so this is exact, not crazyspace). A stroke touching a point
  whose map is ill-conditioned or folds (`POSED_COND_LIMIT`, `det <= 0`) is refused before it writes. A pose or
  weight change re-derives the whole view (`set_context`), never in the middle of a gesture (the view's journal
  must be empty). At rest the view is `b + d` exactly as before.

The module depends on `core` (plus `interaction` for the keys, `skinning` for the posed view); `Application` wires it.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Optional

from core import HistoryStack, Mesh
from core.mesh import LayerKind
from core.operations import MeshDeltaCommand, record_mesh_change

from .morph_mix import MixSurface, factor, mix_position, offset_keys as _offset_keys, rest_state as _rest_state
from .morph_mix import topology_touched as _topology_touched
from .skinning import SkinSurface, flat_transforms, point_affine
from .surface_positions import SurfacePositions

from viewport.packed_geometry import np  # NumPy behind its pinned-version check (AD-032 §2)

from .interaction import commands
from .interaction.input import (
    GLOBAL_CONTEXT,
    KNIFE_CONTEXT,
    MORPH_CONTEXT,
    SUBD_CONTEXT,
    TOPOLOGY_CONTEXT,
    BindingSet,
    Input,
)

#: AD-025 Phase 4: several targets per mesh, capped (`PROVISIONAL`): above the audit's 20-50 per character, under
#: what the HUD and the measured budget (50 targets <= 50 MB at 20k, AD-025 §17) can carry.
MAX_TARGETS = 64
#: New targets are called "Target 1", "Target 2", ... (first free number).
NEW_TARGET_PREFIX = "Target"
#: What MORPH_RENAME (the key) cycles through; the morph panel's text field (AD-030 §13) passes any name to
#: `rename_morph_target(name, lid)`. `PROVISIONAL`.
RENAME_CYCLE = ("Smile", "Blink", "Jaw open", "Brow up", "Frown", "Pucker", "Cheek puff", "Sneer")
#: Weight range and steps in whole percent (Morph Lab F-8: exact at 0 % and 100 %). Manu 2026-11-16: below 0 (the
#: opposite direction) and above 100 % (exaggerated), -100 .. 200 %.
MIN_WEIGHT, MAX_WEIGHT = -100, 200
#: The weight that shows no offset (the rest shape; "off") and the full target (the A/B default, Alt+Plus).
REST_WEIGHT, FULL_WEIGHT = 0, 100
WEIGHT_STEP, WEIGHT_FINE_STEP = 10, 1
#: Hold-key weight drag (Manu J-4 "Schieberegler", without window UI yet): pixels per percent.
DRAG_PIXELS_PER_PERCENT = 3.0
#: Centre distance of the editing view from the base, in widths of the base's world bounds, along +X.
VIEW_SPACING = 1.25
#: AD-045 §3.4 (`PROVISIONAL`): a stroke on the posed view is refused where a touched point's skin map has a larger
#: condition number than this, or folds (`det <= 0`); faces stay near 1 (measured: <= 1.22, §2.2).
POSED_COND_LIMIT = 50.0
POSED_REFUSAL = "Pose zu stark verdreht an diesem Punkt — weniger Pose oder in Ruhe formen"

_ZERO = (0.0, 0.0, 0.0)


# -- names and reading ------------------------------------------------------------------------------


def morph_target_ids(mesh: Mesh) -> list:
    """The mesh's morph targets: its vector point layers, in display order."""
    return [lid for lid in mesh.point_layer_ids() if mesh.point_layer_info(lid).kind is LayerKind.VECTOR]


def morph_target(mesh: Mesh):
    """The mesh's first target, or None (the app works with its current one, `MorphSurfaceProvider.current_target`)."""
    ids = morph_target_ids(mesh)
    return ids[0] if ids else None


def target_name(mesh: Mesh, lid) -> str:
    return mesh.point_layer_info(lid).name


def new_target_name(mesh: Mesh) -> str:
    taken = {mesh.point_layer_info(lid).name for lid in mesh.point_layer_ids()}
    n = 1
    while f"{NEW_TARGET_PREFIX} {n}" in taken:
        n += 1
    return f"{NEW_TARGET_PREFIX} {n}"


def next_target_name(mesh: Mesh, current: str) -> Optional[str]:
    """The next free name of `RENAME_CYCLE` after `current` (from the start for any other name)."""
    taken = {mesh.point_layer_info(lid).name for lid in mesh.point_layer_ids()} - {current}
    start = RENAME_CYCLE.index(current) + 1 if current in RENAME_CYCLE else 0
    for i in range(len(RENAME_CYCLE)):
        name = RENAME_CYCLE[(start + i) % len(RENAME_CYCLE)]
        if name not in taken and name != current:
            return name
    return None


def clamp_weight(weight: int) -> int:
    return max(MIN_WEIGHT, min(MAX_WEIGHT, int(weight)))


def blend(b, d, weight: int) -> tuple:
    """One target's evaluated position: `b` at 0 %, exactly `b + d` at 100 %, else `b + w·d` (exact where
    the offset is zero, exactly mirrored for mirrored inputs). Several targets: `morph_mix.mix_position`,
    which equals this for one."""
    if weight == REST_WEIGHT:
        return tuple(b)
    return mix_position(b, [(factor(weight), d)])


# -- keys (context `morph`, PROVISIONAL) -------------------------------------------------------------


@dataclass(frozen=True)
class MorphKey:
    input: Input
    command: str
    label: str


def _key(value: str, *modifiers: str) -> Input:
    return Input("key", value, frozenset(modifiers))


#: Engineering keys, not Artist Input Truth. They avoid every app key and every Morph Lab key
#: (`experiments/morph_lab/lab_app.LAB_KEYS`: M, Alt+B, `,` `.`, J, Alt/Ctrl+arrows), so the Lab, which
#: runs this `Application`, still starts.
MORPH_KEYS: tuple[MorphKey, ...] = (
    MorphKey(_key("n", "ctrl"), commands.MORPH_NEW, "Morph-Ziel: neu (aus der Form des Edit-Objekts)"),
    MorphKey(_key("n", "ctrl", "shift"), commands.MORPH_RENAME, "Morph-Ziel: nächster Name"),
    MorphKey(_key("n", "alt", "shift"), commands.MORPH_DELETE, "Morph-Ziel: löschen"),
    MorphKey(_key("tab"), commands.MORPH_EDIT_TOGGLE, "Ziel daneben bearbeiten <-> zurück zur Basis"),
    MorphKey(_key("n"), commands.MORPH_WEIGHT_DRAG, "Gewicht: N halten + Maus links/rechts; antippen = 0 % <-> zuletzt"),
    MorphKey(_key("plus"), commands.MORPH_WEIGHT_UP, f"Gewicht +{WEIGHT_STEP} %"),
    MorphKey(_key("minus"), commands.MORPH_WEIGHT_DOWN, f"Gewicht -{WEIGHT_STEP} %"),
    MorphKey(_key("plus", "shift"), commands.MORPH_WEIGHT_UP_FINE, f"Gewicht +{WEIGHT_FINE_STEP} %"),
    MorphKey(_key("minus", "shift"), commands.MORPH_WEIGHT_DOWN_FINE, f"Gewicht -{WEIGHT_FINE_STEP} %"),
    MorphKey(_key("plus", "alt"), commands.MORPH_WEIGHT_FULL, f"Gewicht {FULL_WEIGHT} %"),
    MorphKey(_key("minus", "alt"), commands.MORPH_WEIGHT_ZERO, "Gewicht 0 %"),
    MorphKey(_key("n", "shift"), commands.MORPH_NEXT, "Nächstes Ziel (Tab, N und +/- wirken auf das aktuelle)"),
    MorphKey(_key("n", "alt"), commands.MORPH_PREVIOUS, "Voriges Ziel"),
)
MORPH_COMMANDS = frozenset(entry.command for entry in MORPH_KEYS)
#: Weight commands: view state (ignored under a held W/E/R, like the mode keys).
WEIGHT_COMMANDS = frozenset(
    {
        commands.MORPH_WEIGHT_UP, commands.MORPH_WEIGHT_DOWN, commands.MORPH_WEIGHT_UP_FINE,
        commands.MORPH_WEIGHT_DOWN_FINE, commands.MORPH_WEIGHT_FULL, commands.MORPH_WEIGHT_ZERO,
    }
)
WEIGHT_STEPS = {
    commands.MORPH_WEIGHT_UP: WEIGHT_STEP,
    commands.MORPH_WEIGHT_DOWN: -WEIGHT_STEP,
    commands.MORPH_WEIGHT_UP_FINE: WEIGHT_FINE_STEP,
    commands.MORPH_WEIGHT_DOWN_FINE: -WEIGHT_FINE_STEP,
}

#: Contexts `Application` resolves before this one; a morph key bound there would be unreachable.
_EARLIER_CONTEXTS = (GLOBAL_CONTEXT, KNIFE_CONTEXT, TOPOLOGY_CONTEXT, SUBD_CONTEXT)


class MorphBindingConflict(RuntimeError):
    """A morph default key is already bound in a context the app resolves first."""


def install_morph_bindings(bindings: BindingSet) -> None:
    conflicts = []
    for entry in MORPH_KEYS:
        for context in _EARLIER_CONTEXTS:
            bound = bindings.command_for(entry.input, context)
            if bound is not None:
                conflicts.append(f"{entry.input} is bound to {bound!r} in {context!r}")
    if conflicts:
        raise MorphBindingConflict("Morph keys not free: " + "; ".join(conflicts))
    for entry in MORPH_KEYS:
        bindings.set_default(entry.input, entry.command, context=MORPH_CONTEXT)


# -- history ---------------------------------------------------------------------------------------


class TranslatingHistory(HistoryStack):
    """The app's `HistoryStack` with one hook (Core `history.py` unchanged): while `translate` is set
    (an editing view is open) every pushed command goes through it first; it returns the command to
    keep or None (nothing is kept - `swallowed` tells the caller's selection mirror, which records one
    entry per push, to skip this one)."""

    def __init__(self) -> None:
        super().__init__()
        self.translate: Optional[Callable] = None
        self.swallowed = False
        #: why the last push was refused (set by the translator, AD-045 §3.4), None = it was not; the gestures' commit
        #: text gives way to it (`AppServices.commit_status`)
        self.refusal: Optional[str] = None

    def push(self, command) -> None:
        self.swallowed = False
        self.refusal = None
        if self.translate is not None:
            command = self.translate(command)
            if command is None:
                self.swallowed = True
                return
        super().push(command)


# -- editing view (H4) -----------------------------------------------------------------------------


def view_state(base: Mesh, lid) -> dict:
    """The editing view's mesh state: the base's topology and IDs, positions `b + d`, no layers."""
    state = _rest_state(base)
    vertices = state["vertices"]
    for vid, d in base.layer_items(lid):
        p = vertices[int(vid)]
        vertices[int(vid)] = [p[0] + d[0], p[1] + d[1], p[2] + d[2]]
    return state


@dataclass(frozen=True)
class PoseContext:
    """AD-045 §3.1: what the posed view is a function of besides the base and its target - the rig, the shown pose and
    the base's placement (the skin stage's inputs), the base's weights layer, and the other targets' weights
    `((LayerId, percent), ...)` (the target itself is shown at 100 %, K3). `label` names the pose for the texts; `flat`
    (the skin transforms in the base's object space, `skinning.flat_transforms`) follows from the rest. Neither is
    compared."""

    rig: object
    pose: dict
    placement: object
    layer: object
    weights: tuple = ()
    label: str = field(default="", compare=False)
    flat: dict = field(default=None, compare=False, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "pose", dict(self.pose))
        object.__setattr__(self, "flat", flat_transforms(self.rig, self.pose, self.placement))


class TargetView:
    """One open editing view: the base object, its target, the transient view object and the two
    change journals (keys only) that connect them (module docstring). `context` None = the view at rest (`b + d`),
    else the view in the pose (AD-045): its positions come from a private mix and skin stage over the base
    (`morph_mix.MixSurface` -> `skinning.SkinSurface`, the array paths the viewport's stages use, patched from the
    base's journal), so a pose step costs what it costs the base beside it."""

    def __init__(self, base_obj, lid, view_obj, context: Optional[PoseContext] = None) -> None:
        self.base_obj = base_obj
        self.lid = lid
        self.view_obj = view_obj
        self._base_watch = base_obj.mesh.watch()
        self._view_watch = view_obj.mesh.watch()
        #: what the last `translate` wrote (points) - for the status line and the tests
        self.last_written = 0
        self.context: Optional[PoseContext] = None
        self._mix: Optional[MixSurface] = None
        self._skin: Optional[SkinSurface] = None
        if context is not None:
            self.set_context(context)

    @property
    def base_mesh(self) -> Mesh:
        return self.base_obj.mesh

    @property
    def view_mesh(self) -> Mesh:
        return self.view_obj.mesh

    @property
    def name(self) -> str:
        return target_name(self.base_mesh, self.lid)

    def close(self) -> None:
        self._base_watch.close()
        self._view_watch.close()
        self._close_stages()

    def target_alive(self) -> bool:
        return self.lid in self.base_mesh.point_layer_ids()

    @property
    def posed(self) -> bool:
        return self.context is not None

    # -- the posed definition (AD-045 §3.1) ------------------------------------------------------------

    def _close_stages(self) -> None:
        if self._skin is not None:
            self._skin.close()
        if self._mix is not None:
            self._mix.close()
        self._mix = self._skin = None

    def _mix_weights(self) -> dict:
        """The posed view's mix: the other targets at their weights, the target at 100 % (K3)."""
        weights = {lid: w for lid, w in self.context.weights if lid != self.lid}
        weights[self.lid] = FULL_WEIGHT
        return weights

    def _refresh(self) -> Optional[set]:
        """The private stages show the context and the base now. Returns the points whose posed position changed,
        None = every point (the stages were just built)."""
        context = self.context
        if self._mix is None:
            self._mix = MixSurface(self.base_mesh)
            self._mix.update(self._mix_weights())
            self._skin = SkinSurface(self.base_mesh, self._mix.mesh)
            self._skin.update(context.rig, context.pose, context.placement)
            return None
        self._mix.update(self._mix_weights())
        _, changed = self._skin.update(context.rig, context.pose, context.placement)
        return changed

    def _follow(self, also=()) -> set:
        """Posed: the stages refreshed, the view written where they changed (and on `also`)."""
        changed = self._refresh()
        if changed is None:
            return self._rederive(self.base_mesh.all_vertex_ids())
        return self._rederive(set(changed).union(also))

    def position(self, vid) -> tuple:
        """The view's position of `vid` by the definition: `b + d` at rest, else the pose of the mix with the target
        at 100 % (module docstring; the stages must show the base as it is - `_refresh`)."""
        if self.context is not None:
            return self._skin.mesh.vertex_position(vid)
        base = self.base_mesh
        b, d = base.vertex_position(vid), base.layer_value(self.lid, vid)
        return (b[0] + d[0], b[1] + d[1], b[2] + d[2])

    def retarget(self, lid) -> set:
        """AD-025 Phase 4: the view shows another target of the same base (`b + d` of `lid`): same
        topology and IDs, only positions change. Returns the moved view vertices."""
        self._view_watch.take()
        self._base_watch.take()
        self.lid = lid
        if self.context is not None:
            self._refresh()
        moved = self._rederive(self.base_mesh.all_vertex_ids())
        self._view_watch.take()
        return moved

    def set_context(self, context: Optional[PoseContext]) -> Optional[set]:
        """AD-045 §3.3: the view follows the pose (None = rest). Returns the moved view vertices, or None when it
        waits - a gesture runs (the view's journal holds its moves) or a base change is not synced yet; the caller
        tries again later."""
        if context == self.context:
            if context is not None:
                self.context = context  # the label may differ
            return set()
        if not self._view_watch.peek().is_empty() or not self._base_watch.peek().is_empty():
            return None
        self.context = context
        if context is None:
            self._close_stages()
            moved = self._rederive(self.base_mesh.all_vertex_ids())
        else:
            moved = self._follow()
        self._view_watch.take()
        return moved

    def translate(self, command) -> tuple:
        """(command to keep or None, refusal text or None, view vertices re-derived). See module."""
        change = self._view_watch.take()
        if change.is_empty():
            return command, None, set()
        view, base, lid = self.view_mesh, self.base_mesh, self.lid
        if (
            _topology_touched(change, view)
            or change.symmetry_touched
            or change.regions_touched
            or change.layers_touched
            or not self.target_alive()
        ):
            command.undo()  # fail-closed: the view goes back to b + d, nothing is kept
            self._view_watch.take()
            return None, "Target editing: only shapes change on the target - topology only on the base", set()
        touched = sorted(change.vertices)
        if self.context is None:

            def write() -> None:
                for vid in touched:
                    p, b = view.vertex_position(vid), base.vertex_position(vid)
                    base.set_layer_value(lid, vid, (p[0] - b[0], p[1] - b[1], p[2] - b[2]))

        else:
            offsets = self._posed_offsets(touched)
            if offsets is None:
                command.undo()  # fail-closed as for topology: the view goes back, nothing is kept
                self._view_watch.take()
                return None, POSED_REFUSAL, set()

            def write() -> None:
                for vid, d in offsets.items():
                    base.set_layer_value(lid, vid, d)

        delta, _ = record_mesh_change(base, write)
        moved = self._rederive(touched) if self.context is None else self._follow(touched)
        self._view_watch.take()
        self._base_watch.take()
        self.last_written = len(delta.layer_values.get(lid, ()))
        if delta.empty:
            return None, None, moved
        description = f"{getattr(command, 'description', 'Edit')} · target {self.name!r}"
        return MeshDeltaCommand(mesh=base, delta=delta, description=description), None, moved

    def _posed_offsets(self, touched) -> Optional[dict]:
        """AD-045 §3.2: the target's new offsets of the touched points that moved, `d_T + M_v⁻¹·(p − V_old)` (`V_old`
        by the definition: the view is that before every gesture), or None = refused (§3.4: a moved point's map is
        ill-conditioned or folds)."""
        view, base, lid, context = self.view_mesh, self.base_mesh, self.lid, self.context
        self._refresh()
        rows, plain, maps = [], {}, []
        for vid in touched:
            if not base.is_valid_vertex(vid):
                continue
            p, old = view.vertex_position(vid), self.position(vid)
            move = (p[0] - old[0], p[1] - old[1], p[2] - old[2])
            if move == _ZERO:
                continue
            d = base.layer_value(lid, vid)
            affine = point_affine(base.layer_value(context.layer, vid), context.flat)
            if affine is None:  # no posed key: the skin is the identity here
                plain[vid] = (d[0] + move[0], d[1] + move[1], d[2] + move[2])
            else:
                rows.append((vid, d, move))
                maps.append(affine[0])
        if not rows:
            return plain
        m = np.asarray(maps, dtype=float)
        det = np.linalg.det(m)
        if not np.all(np.isfinite(m)) or np.any(det <= 0.0) or np.any(np.linalg.cond(m) > POSED_COND_LIMIT):
            return None
        moves = np.asarray([row[2] for row in rows], dtype=float)
        x = np.linalg.solve(m, moves[:, :, None])[:, :, 0].tolist()
        out = plain
        for (vid, d, _), (x0, x1, x2) in zip(rows, x):
            out[vid] = (d[0] + x0, d[1] + x1, d[2] + x2)
        return out

    def _rederive(self, vids) -> set:
        """View position = the definition on `vids` (`position`: `b + d` at rest, bit-exact); returns the ones that
        moved."""
        view, base = self.view_mesh, self.base_mesh
        moved = set()
        for vid in vids:
            if not base.is_valid_vertex(vid):
                continue
            exact = self.position(vid)
            if tuple(view.vertex_position(vid)) != exact:
                view.set_vertex_position(vid, exact)
                moved.add(vid)
        return moved

    def sync_from_base(self) -> Optional[set]:
        """Brings the view to its definition after the base changed (Undo / Redo of an offset write or of an
        older step). Returns the moved view vertices, or None when the topology was rebuilt."""
        change = self._base_watch.take()
        if change.is_empty() or not self.target_alive():
            return set()
        view, base = self.view_mesh, self.base_mesh
        if _topology_touched(change, base):
            view.load_state(view_state(base, self.lid))
            if self.context is not None:
                self._refresh()
                self._rederive(base.all_vertex_ids())
            self._view_watch.take()
            return None
        if change.symmetry_touched:
            view.symmetry_definition = base.symmetry_definition
        if change.regions_touched:
            view.face_regions = base.face_regions
        if self.context is not None:  # the stages read the base's journal: weights, every target, positions
            moved = self._follow(change.vertices)
            self._view_watch.take()
            return moved
        keys = _offset_keys(change, self.lid)
        vids = set(change.vertices) | (set(base.all_vertex_ids()) if keys is None else keys)
        moved = self._rederive(vids)
        self._view_watch.take()
        return moved


def view_placement(base_obj, world_width: float):
    """The view beside the base: the base's rotation and scale, shifted along world +X."""
    from core import ObjectTransform

    t = base_obj.transform
    dx = VIEW_SPACING * (world_width or 1.0)
    return ObjectTransform(
        translation=(t.translation[0] + dx, t.translation[1], t.translation[2]),
        rotation=t.rotation,
        scale=t.scale,
    )


# -- bake (Manu 2026-11-16) ------------------------------------------------------------------------


def bake_positions(base: Mesh, weights: dict) -> dict:
    """The mix of `weights` (LayerId -> whole percent) at every vertex it moves: VertexId -> position, by the module
    rule (`mix_position`, ascending LayerId order - bit-identical to `morph_mix.evaluate` and the shown surface).
    Sparse: only vertices with a non-zero offset in an active target."""
    order = sorted((lid for lid, w in weights.items() if w != 0), key=int)
    touched = set()
    for lid in order:
        touched.update(v for v, d in base.layer_items(lid) if d != _ZERO)
    out = {}
    for v in sorted(touched, key=int):
        if not base.is_valid_vertex(v):
            continue
        terms = []
        for lid in order:
            d = base.layer_value(lid, v)
            if d != _ZERO:
                terms.append((factor(weights[lid]), d))
        out[v] = mix_position(base.vertex_position(v), terms)
    return out


class MorphWeightsCommand:
    """The weights of one object as a History step (only as the bake's companion, `MorphController.bake_mix`): Undo
    puts `before` back, Redo `after` - so Ctrl+Z after a bake shows the old base with its sliders as they were."""

    def __init__(self, provider: "MorphSurfaceProvider", object_id, before: dict, after: dict,
                 refresh: Callable[[], None], description: str = "Morph weights") -> None:
        self.provider = provider
        self.object_id = object_id
        self.before = dict(before)
        self.after = dict(after)
        self.refresh = refresh
        self.description = description

    def _show(self, weights: dict) -> None:
        provider = self.provider
        for lid in set(provider.weights.get(self.object_id, {})) | set(weights):
            provider.set_weight(self.object_id, weights.get(lid, REST_WEIGHT), lid)
        self.refresh()

    def undo(self) -> None:
        self._show(self.before)

    def redo(self) -> None:
        self._show(self.after)


# -- display (H7 provider) -------------------------------------------------------------------------


class MorphSurfaceProvider:
    """H7 provider (`sync(mesh, selection) -> moved`, `surface_mesh`, `dirty`, H7-E `entry_surfaces` /
    `entry_moved`): the mix `b + Σ wᵢ·dᵢ` (`morph_mix`) of every object with a target other than 0 %. Never
    writes a scene mesh. Weights and the current target are view state per object (F-11): no Undo
    step (saved with the scene, `view_state`, 2026-11-16); a weight belongs to a target and goes with it."""

    def __init__(self, scene_of: Callable) -> None:
        self._scene_of = scene_of
        #: ObjectId -> {LayerId: weight in whole percent} (other than 0 only; view state, F-11)
        self.weights: dict = {}
        #: ObjectId -> the current target (AD-025 Phase 4): the one Tab, N and +/- act on
        self.current: dict = {}
        #: the edit object's mix (a `SurfacePositions` over its mesh's topology, O1 2026-11-11), None = not shown
        self.surface_mesh: Optional[SurfacePositions] = None
        self.entry_surfaces: dict = {}
        self.entry_moved: dict = {}
        #: H7: the edit object's surface mesh kept its identity but its topology was patched (Phase 5)
        self.surface_topology_changed = False
        #: H7-E: ObjectIds whose entry surface was patched in place the same way
        self.entry_topology_changed: set = set()
        self._surfaces: dict = {}
        self._dirty = False
        #: H7 (viewport): the wire is drawn at the mix, not at the rest shape (Manu 2026-10-27: "das Wireframe geht
        #: nicht mit"); since 2026-11-03 selection, hover and picking follow it too (§15, `mix_of`).
        self.wire_follows_surface = True
        #: AD-025 Phase 4 (stage chain): show the edit object's mix even at 0 % while a later stage reads it
        self.keep_edit_surface = False
        #: AD-046 §14.1 C1 (measured, §15): ObjectIds whose mix stays shown at 0 % while the animation timeline drives
        #: their weights, so a keyed weight through 0 % costs a patch, not a surface rebuild; `set_hold` only
        self.held: frozenset = frozenset()
        #: AD-048 §7.3: ObjectIds whose mix stays shown at 0 % while the gaze drives the eye bones and a target follows
        #: the gaze (a pad drag through 0 % patches instead of rebuilding); separate from `held`, so neither releases
        #: the other (`set_gaze_hold`, set by `MorphController.update_driven`)
        self.gaze_held: frozenset = frozenset()
        #: AD-045 §4 (slice 3): ObjectId -> {LayerId: driven weight} of every target that follows a lid or the jaw
        #: (0 % included, so a driven target reads as driven at 0 %), and ObjectId -> {LayerId: why its source is dead}.
        #: A derived overlay (`set_driven`, `mirai.morph_drivers`): it wins over the stored (manual) weight, which stays
        #: underneath and comes back when the target is unlinked. Never saved.
        self.driven: dict = {}
        self.driven_dead: dict = {}
        self.last_update_ms: Optional[float] = None
        self.last_changed = 0

    def reset(self) -> None:
        """A new scene: the ObjectIds of the old one mean nothing (weights are not saved)."""
        for surface in self._surfaces.values():
            surface.close()
        self._surfaces.clear()
        self.weights.clear()
        self.current.clear()
        self.driven, self.driven_dead = {}, {}
        self.gaze_held = frozenset()
        self.surface_mesh = None
        self.entry_surfaces, self.entry_moved = {}, {}
        self._dirty = True

    def _mesh_of(self, object_id):
        obj = self._scene_of().objects.get(object_id)
        return None if obj is None else obj.mesh

    def current_target(self, object_id):
        """The object's current target: the one set (while it exists), else its first; None = no target."""
        mesh = self._mesh_of(object_id)
        if mesh is None:
            return None
        ids = morph_target_ids(mesh)
        lid = self.current.get(object_id)
        if lid in ids:
            return lid
        return ids[0] if ids else None

    def set_current(self, object_id, lid) -> None:
        self.current[object_id] = lid

    def weight(self, object_id, lid=None) -> int:
        """The shown weight of `lid` (default: the current target) in whole percent: the driven one for a target that
        follows a source (AD-045 §4), else the stored one."""
        lid = self.current_target(object_id) if lid is None else lid
        driven = self.driven.get(object_id)
        if driven is not None and lid in driven:
            return driven[lid]
        return self.weights.get(object_id, {}).get(lid, REST_WEIGHT)

    def manual_weight(self, object_id, lid) -> int:
        """The stored (manual) weight of `lid`, whether or not a source drives it."""
        return self.weights.get(object_id, {}).get(lid, REST_WEIGHT)

    def is_driven(self, object_id, lid) -> bool:
        """`lid` follows a source (AD-045 §4: its slider follows only, K4)."""
        return lid in self.driven.get(object_id, ())

    def object_weights(self, object_id) -> dict:
        """{LayerId: weight} of the object's targets other than 0 % (only targets that exist): the stored weights with
        every driven target's replaced by its driven weight (AD-045 §4)."""
        mesh = self._mesh_of(object_id)
        if mesh is None:
            return {}
        alive = set(morph_target_ids(mesh))
        driven = self.driven.get(object_id, {})
        out = {lid: w for lid, w in self.weights.get(object_id, {}).items() if lid in alive and lid not in driven}
        out.update((lid, w) for lid, w in driven.items() if w != REST_WEIGHT and lid in alive)
        return out

    def driven_objects(self) -> frozenset:
        """The objects with a target that follows a live source (the C1 hold of AD-046 keeps their mix at 0 %)."""
        return frozenset(oid for oid, per in self.driven.items()
                         if any(lid not in self.driven_dead.get(oid, ()) for lid in per))

    def set_driven(self, driven: dict, dead: dict) -> bool:
        """AD-045 §4: the driven overlay (`driven`: ObjectId -> {LayerId: weight}; `dead`: ObjectId -> {LayerId:
        reason}). True (and dirty) when a shown weight changed."""
        if driven == self.driven and dead == self.driven_dead:
            return False
        before = {oid: self.object_weights(oid) for oid in set(self.driven) | set(driven)}
        self.driven, self.driven_dead = driven, dead
        changed = any(self.object_weights(oid) != weights for oid, weights in before.items())
        if changed:
            self._dirty = True
        return changed

    def set_weight(self, object_id, weight: int, lid=None) -> int:
        lid = self.current_target(object_id) if lid is None else lid
        weight = clamp_weight(weight)
        if lid is None:
            return weight
        if weight != self.manual_weight(object_id, lid):
            per = self.weights.setdefault(object_id, {})
            if weight == REST_WEIGHT:
                per.pop(lid, None)
                if not per:
                    self.weights.pop(object_id, None)
            else:
                per[lid] = weight
            self._dirty = True
        return weight

    def shown(self, edit_mesh=None) -> dict:
        """ObjectId -> (object, {LayerId: weight}) of what is to be shown now (`edit_mesh`: kept at 0 %
        while a later stage of the chain reads its mix, `keep_edit_surface`)."""
        scene = self._scene_of()
        out = {}
        for oid in list(self.weights) + [o for o in self.driven if o not in self.weights]:
            obj = scene.objects.get(oid)
            if obj is None:
                continue
            weights = self.object_weights(oid)
            if weights:
                out[oid] = (obj, weights)
        if self.keep_edit_surface and edit_mesh is not None:
            for oid, obj in scene.objects.items():
                if obj.mesh is edit_mesh and oid not in out and morph_target_ids(obj.mesh):
                    out[oid] = (obj, {})
        for oid in self.held | self.gaze_held:
            obj = scene.objects.get(oid)
            if obj is not None and oid not in out and morph_target_ids(obj.mesh):
                out[oid] = (obj, {})
        return out

    def set_hold(self, object_ids) -> None:
        """The AD-046 C1 hold of the morph stage (`held`)."""
        held = frozenset(object_ids)
        if held != self.held:
            self.held = held
            self._dirty = True

    def set_gaze_hold(self, object_ids) -> None:
        """The AD-048 §7.3 hold of the morph stage while the gaze drives a corrective (`gaze_held`)."""
        held = frozenset(object_ids)
        if held != self.gaze_held:
            self.gaze_held = held
            self._dirty = True

    def wants_surface(self) -> bool:
        return bool(self.shown())

    def mix_of(self, object_id) -> Optional[SurfacePositions]:
        """The object's evaluated mix (a `SurfacePositions`: its mesh's IDs and topology, the mix's positions) while
        one of its targets is other than 0 %, else None (0 %, no target, not synced yet). MODELING_ON_DEFORMED_SURFACES
        §15: the cage the base is picked and edited on - read only (the view has no write path)."""
        surface = self._surfaces.get(object_id)
        obj = self._scene_of().objects.get(object_id)
        if surface is None or obj is None or surface.base is not obj.mesh or surface.mesh is None:
            return None
        if surface.weights != self.object_weights(object_id) or not surface.weights:
            return None  # stale (a weight step not synced yet) or 0 %
        return surface.mesh

    @property
    def dirty(self) -> bool:
        return self._dirty or any(s.pending() for s in self._surfaces.values())

    @dirty.setter
    def dirty(self, value: bool) -> None:
        self._dirty = bool(value)

    def sync(self, mesh, selection) -> set:
        started = time.perf_counter()
        self._dirty = False
        shown = self.shown(mesh)
        scene = self._scene_of()
        for oid, surface in list(self._surfaces.items()):
            # Kept at 0 % (a tap back to the last weight costs a patch, not a rebuild); dropped with
            # its object, its mesh or its last target.
            obj = scene.objects.get(oid)
            if obj is None or obj.mesh is not surface.base or not morph_target_ids(obj.mesh):
                self._surfaces.pop(oid).close()
        self.surface_mesh = None
        self.entry_surfaces, self.entry_moved = {}, {}
        self.surface_topology_changed, self.entry_topology_changed = False, set()
        moved_edit: set = set()
        changed_total = 0
        for oid, (obj, weights) in shown.items():
            surface = self._surfaces.get(oid)
            if surface is None:
                surface = self._surfaces[oid] = MixSurface(obj.mesh)
            surface.keep = oid in self.held
            rebuilt, changed = surface.update(weights)
            changed_total += len(changed)
            if obj.mesh is mesh:
                self.surface_mesh = surface.mesh
                moved_edit = set() if rebuilt else changed
                self.surface_topology_changed = surface.topology_changed
            else:
                self.entry_surfaces[oid] = surface.mesh
                self.entry_moved[oid] = set() if rebuilt else changed
                if surface.topology_changed:
                    self.entry_topology_changed.add(oid)
        if shown:
            self.last_update_ms = (time.perf_counter() - started) * 1000.0
            self.last_changed = changed_total
        return moved_edit


class MorphDisplay:
    """The provider and its stage in the viewport's surface chain (`mirai.surface_chain`, AD-025 Phase 4:
    morph -> SubD, H5b). Without a chain (a host that never set one up) it claims the single H7 slot
    as in Phase 3: taken while something is to be shown and the slot is free, given back at 0 %; a slot
    held by another host is reported once (`blocked`)."""

    def __init__(self, scene_of: Callable, set_status: Callable[[str], None]) -> None:
        self.provider = MorphSurfaceProvider(scene_of)
        self._set_status = set_status
        self.viewport = None
        self.blocked = False
        #: the app's `SurfaceChain` (set by `Application`); None = the Phase 3 single-slot behaviour
        self.chain = None
        #: called at the end of every `refresh` (AD-045 §3.3: the posed editing view follows a weight change; the
        #: app's frame refresh retries what had to wait)
        self.after_refresh: Optional[Callable[[], object]] = None
        #: called first in every `refresh` (AD-053 §5.5, SO-2.2: a weight changed, so a target that follows another
        #: target is re-derived before the mix is asked for)
        self.before_refresh: Optional[Callable[[], object]] = None

    def attach(self, viewport) -> None:
        self.viewport = viewport
        self.provider.reset()
        self.blocked = False

    def owns_slot(self) -> bool:
        if self.viewport is None:
            return False
        if self.chain is not None:
            return self.chain.holds(self.provider)
        return self.viewport.surface_provider is self.provider

    def refresh(self) -> None:
        if self.before_refresh is not None:
            self.before_refresh()
        vp = self.viewport
        if vp is None:
            return
        provider = self.provider
        # a later stage (SubD) reads the edit object's mix: keep it at 0 % too, so a weight step patches
        # SubD's positions instead of switching its input mesh (a rebuild)
        provider.keep_edit_surface = self.chain is not None and self.chain.later_stage_wanted(provider)
        wants = provider.wants_surface() or bool(
            provider.keep_edit_surface and vp.mesh is not None and morph_target_ids(vp.mesh)
        )
        if self.chain is not None:
            self.chain.want(self.provider, wants)
        elif wants and vp.surface_provider is None:
            vp.set_surface_provider(self.provider)
        elif not wants and self.owns_slot():
            vp.set_surface_provider(None)
        blocked = wants and not self.owns_slot()
        if blocked and not self.blocked:
            self._set_status("Morph: the mix is not shown while another host holds the viewport's surface")
        self.blocked = blocked
        if self.after_refresh is not None:
            self.after_refresh()


def world_width(obj, mesh: Mesh) -> float:
    """Width of the object's world bounds along X (for the view's distance)."""
    from . import object_space

    xs = [object_space.to_world(obj, mesh.vertex_position(v))[0] for v in mesh.all_vertex_ids()]
    return (max(xs) - min(xs)) if xs else 1.0
