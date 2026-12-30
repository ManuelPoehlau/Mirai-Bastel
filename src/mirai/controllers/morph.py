"""MorphController (AD-027 §3.4): the morph targets of the edit object (AD-025 Phase 3/4, `mirai.morph_targets`;
keys and texts `PROVISIONAL`) - their lifecycle (new / rename / delete, one Undo step each), the current target and
its weight (view state), the A/B tap, the editing view of a target beside its base with its history translation,
and the weight drag as a hold key (`MorphWeightHold`, N held).

Behaviour as it was inside `Application` (AD-027 M4 moves it, nothing else). The editing view is a **mode**, not a
session: it owns no input, `can_run` stage 3 reads it (`view_refusal`: on a target's editing view only shapes change,
AD-025 §15).
"""

from __future__ import annotations

import dataclasses
from typing import Optional

from core import Mesh, PointLayerInfo, Scene, SceneObject, SelectionMode

from ..interaction import commands
from ..interaction.session import PASS, Motion, Outcome
from ..interaction.tools import resolve_selection_vertices
from ..layer_declarations import view_refusal
from ..mask import mask_weights, unblocked
from .. import object_space
from ..morph_import import MorphImportError, import_name, import_offsets
from ..morph_isolate import reset_positions, split_name, split_offsets
from ..scene_objects import clean_name
from ..soft_selection import SoftSymmetryRefusal, soft_weights
from ..symmetry import mirrored_selection
from .. import morph_drivers
from ..skinning import placement_of, skin_layer
from ..morph_targets import (
    DRAG_PIXELS_PER_PERCENT as MORPH_DRAG_PIXELS_PER_PERCENT,
    MAX_TARGETS as MORPH_MAX_TARGETS,
    FULL_WEIGHT as MORPH_FULL_WEIGHT,
    REST_WEIGHT as MORPH_REST_WEIGHT,
    WEIGHT_STEPS as MORPH_WEIGHT_STEPS,
    MorphDisplay,
    MorphWeightsCommand,
    PoseContext,
    TargetView,
    bake_positions,
    TranslatingHistory,
    morph_target_ids,
    new_target_name,
    next_target_name,
    view_placement,
    view_state,
    world_width,
)
from .services import AppServices


class MorphWeightHold:
    """`N` held (a hold key, AD-027 §3.2): mouse motion left/right sets the current target's weight until it is
    let go; a tap without motion toggles 0 % <-> the last weight. View state only. One object per app: its key,
    whether the hold moved and the sub-percent rest survive a second press of a key bound to the same command."""

    command = commands.MORPH_WEIGHT_DRAG

    def __init__(self, controller: "MorphController") -> None:
        self._controller = controller
        self.key: str | None = None
        self.moved = False
        self.rest = 0.0

    def arm(self, key: str) -> bool:
        controller = self._controller
        if controller.current_target is None:
            controller.services.status("Morph weight: this mesh has no target (Ctrl+N makes one)")
            return False
        if controller.driven_refused(controller.current_target):
            return False
        if self.key is None:
            self.moved = False
            self.rest = 0.0
            controller.services.status(
                f"Morph: move the mouse left/right for the weight ({controller.weight} %), release N"
            )
        self.key = key
        controller.services.interaction.hold(self)
        return True

    def claims(self, event) -> Outcome:
        return PASS

    def background(self, event) -> Outcome:
        if not isinstance(event, Motion):
            return PASS
        total = self.rest + event.dx / MORPH_DRAG_PIXELS_PER_PERCENT
        steps = int(total)
        self.rest = total - steps
        if steps == 0:
            return False
        self.moved = True
        controller = self._controller
        return controller.set_weight(controller.weight + steps)

    def release(self) -> bool:
        self.key = None
        self._controller.services.interaction.unhold(self)
        if not self.moved:
            return self._controller.toggle_ab()
        return True


class MorphController:
    """The morph cluster: `display` (the mix and its provider, public as `Application.morph`), the open editing view
    (`view`, None = none) and the camera shift it was opened with, the weight a tap returns to per
    (ObjectId, LayerId) (`ab`), and the weight drag (`weight_hold`)."""

    def __init__(self, services: AppServices) -> None:
        self.services = services
        # AD-025 Phase 3 (`mirai.morph_targets`): the weight per object and the mix display (view state: no
        # History, not saved).
        self.display = MorphDisplay(lambda: services.scene, services.status)
        self.view: TargetView | None = None
        self.view_shift: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self.ab: dict[tuple, int] = {}  # (ObjectId, LayerId) -> the weight a tap returns to
        # Morph panel solo (AD-030 §13, view state): ObjectId -> (the solo target, the weights before solo).
        self.solo_restore: dict = {}
        # AD-031 D11: ObjectId -> the LayerIds an Attach carried into it; their dial state goes when an Undo removes
        # them (`after_history`), so a Redo shows them at 0 %. Cleared with the other view state on a scene load.
        self.attached: dict = {}
        self.weight_hold = MorphWeightHold(self)
        #: AD-045 §3.3: the shown pose named for the texts (wired to `SkeletonController.pose_label`)
        self.pose_label = lambda: ""
        #: AD-046 D2: called with (ObjectId, LayerIds) before a manual weight change (wired to the animation
        #: controller's `manual_edit`: an animated target pauses playback); the evaluator sets weights directly
        self.manual_weight = lambda object_id, layer_ids: None
        #: AD-045 §4 (slice 3): what driven weights are computed from (wired to the skeleton controller's rig, lid and
        #: jaw values); None = nothing drives
        self.driver_inputs = lambda: None
        #: AD-048 §21 R3: the E6 gate changed without a pose step (a link, Undo, a load) - True when the shown pose must
        #: be re-derived first (wired to the object controller), and the call that does it (`SkeletonController.show_pose`;
        #: it ends in `update_driven` again)
        self.gaze_gate_stale = lambda: False
        self.reshow_pose = lambda: None
        #: AD-051 §6.2 (A-6): a temporary filter over the derived overlay ({ObjectId: {LayerId: weight}} -> the same) set
        #: by the Face Mapping room while „Kiefer-Korrektur mitzeigen“ is off; None = the weights as derived
        self.driven_filter = None
        #: AD-053 §21.3: (ObjectId, LayerId, new name) -> a not yet applied command that joins a rename's Undo step (the
        #: Face Mapping's character set keeps its target), None = nothing to follow
        self.rename_companion = lambda object_id, layer_id, new: None
        # what the open view's pose context was last computed from (rig, shown pose, base placement, weights, target)
        self._follow_key: tuple | None = None
        #: AD-053 §5.5: a target of the scene reads another target's weight (known since the last `update_driven`, which
        #: every link change ends in) - then a weight change re-derives the driven weights
        self._reads_weights = False
        self._updating_driven = False
        #: AD-053 P-12: `{ObjectId: {LayerId: percent}}` the Face Mapping preview shows without storing a weight - what
        #: a target that follows another one reads instead of the stored weights; {} = no preview
        self.previewed_weights: dict = {}
        self.display.before_refresh = self._weights_changed
        self.display.after_refresh = self.follow_pose

    # -- reads (the public `morph_*` API of `Application`) ---------------------------------------------

    @property
    def document_object(self) -> SceneObject:
        """The object the document means by "the edit object": the base while its target's editing view is open
        (the view is transient: never saved, exported or sent), else the edit object."""
        view = self.view
        return view.base_obj if view is not None else self.services.scene.edit_object

    @property
    def current_target(self):
        """The document edit object's current target (AD-025 Phase 4: the one Tab, N and +/- act on; view state),
        or None."""
        return self.display.provider.current_target(self.document_object.id)

    @property
    def weight(self) -> int:
        """The weight of the document edit object's current target in whole percent (view state)."""
        return self.display.provider.weight(self.document_object.id)

    @property
    def editing_target_name(self) -> str | None:
        """The name of the target whose editing view is open (the HUD's mode suffix), None = no view."""
        view = self.view
        return None if view is None else view.name

    def status_text(self) -> str | None:
        """The HUD's morph row (the current target): None = the document edit object has no target."""
        obj = self.document_object
        lid = self.current_target
        if lid is None:
            return None
        ids = morph_target_ids(obj.mesh)
        name = obj.mesh.point_layer_info(lid).name
        view = self.view
        if view is None:
            where = "base"
        elif view.context is not None:
            label = view.context.label
            where = f"editing target in der Pose{f' ({label})' if label else ''} (beside the base)"
        else:
            where = "editing target (beside the base)"
        text = f"{name} · {self.weight} % · {where}"
        if len(ids) > 1:
            text += f" · {ids.index(lid) + 1}/{len(ids)}"
        if self.display.blocked:
            text += " · mix hidden (another host holds the surface)"
        return text

    def targets_text(self, limit: int = 8) -> str | None:
        """The HUD's targets row (AD-025 Phase 4, `PROVISIONAL`): every target with its weight in display order,
        the current one in brackets; None with fewer than two targets."""
        obj = self.document_object
        ids = morph_target_ids(obj.mesh)
        if len(ids) < 2:
            return None
        provider, current = self.display.provider, self.current_target
        parts = []
        for lid in ids:
            entry = f"{obj.mesh.point_layer_info(lid).name} {provider.weight(obj.id, lid)}"
            parts.append(f"[{entry}]" if lid == current else entry)
        if len(parts) > limit:
            at = ids.index(current)
            start = max(0, min(at - limit // 2, len(parts) - limit))
            shown = parts[start:start + limit]
            more = len(parts) - limit
            return " · ".join(shown) + f" · +{more} more"
        return " · ".join(parts)

    def rows(self) -> list[tuple]:
        """The morph panel's rows (AD-030 §13): (LayerId, name, weight, is_current) in display order."""
        obj = self.document_object
        provider, current = self.display.provider, self.current_target
        return [
            (lid, obj.mesh.point_layer_info(lid).name, provider.weight(obj.id, lid), lid == current)
            for lid in morph_target_ids(obj.mesh)
        ]

    # -- AD-045 §4 (slice 3): a target follows a lid or the jaw -----------------------------------------------------

    def driver_of(self, lid, obj=None):
        """The `core.MorphDriver` of a target of `obj` (default: the document edit object), None = it follows nothing."""
        obj = self.document_object if obj is None else obj
        if lid not in morph_target_ids(obj.mesh):
            return None
        return obj.mesh.point_layer_info(lid).driver

    def follows_text(self, lid, obj=None) -> str | None:
        """„‚Lid zu L‘ folgt Oberlid L (72 %)“, with two sources „… folgt Kiefer Öffnen und ‚Lächeln‘ (60 %, Produkt)“ -
        or with a dead source „… (tot: Knochen fehlt)“; None = not driven."""
        obj = self.document_object if obj is None else obj
        driver = self.driver_of(lid, obj)
        if driver is None:
            return None
        provider = self.display.provider
        rig = self.services.scene.rig
        source = morph_drivers.link_label(driver, rig, obj.mesh)
        dead = provider.driven_dead.get(obj.id, {}).get(lid)
        name = obj.mesh.point_layer_info(lid).name
        state = f"tot: {dead}" if dead else f"{provider.weight(obj.id, lid)} %"
        inputs = self.driver_inputs()
        if driver.second is not None:
            if not dead:
                state += f", {morph_drivers.COMBINE_WORDS[driver.combine]}"
        elif not dead and inputs is not None and driver.kind in morph_drivers.GAZE_DRIVER_KINDS:
            # AD-048 §13: the angle beside the percent („38,5° von 45°“)
            state += ", " + morph_drivers.gaze_angle_text(driver, inputs.gaze)
        return f"‚{name}‘ folgt {source} ({state})"

    def combination_text(self, lid) -> str | None:
        """„100 % × 60 % = 60 %“ / „kleinster von 100 % und 60 % = 60 %“: how the two sources of a target of the document
        edit object make its weight now; None = not two live sources."""
        obj = self.document_object
        driver, inputs = self.driver_of(lid, obj), self.driver_inputs()
        if driver is None or driver.second is None or inputs is None:
            return None
        provider = self.display.provider
        shares = [morph_drivers.source_fraction(source, inputs, obj.mesh, self._source_weights(obj.id))
                  for source in driver.sources]
        if any(f is None for f in shares):
            return None
        a, b = (f"{morph_drivers.driven_weight(source, f)} %" for source, f in zip(driver.sources, shares))
        result = f"{provider.weight(obj.id, lid)} %"
        if driver.combine == morph_drivers.LOWEST:
            return f"kleinster von {a} und {b} = {result}"
        return f"{a} × {b} = {result}"

    def _source_weights(self, object_id):
        """LayerId -> the weight in percent a target of `object_id` that follows another one reads."""
        previewed = self.previewed_weights.get(object_id)
        if previewed is not None:
            return lambda lid: previewed.get(lid, MORPH_REST_WEIGHT)
        return lambda lid: self.display.provider.manual_weight(object_id, lid)

    def _weights_changed(self) -> None:
        """AD-053 §5.5 (SO-2.2): a stored weight changed (a slider, solo, „Alle 0 %“, the timeline, the bake's Undo, a
        loaded view): the targets that follow another target are re-derived before the mix is shown."""
        if self._reads_weights and not self._updating_driven:
            self.update_driven()

    def driven_refused(self, lid, label: str = "Morph weight") -> bool:
        """K4: a driven target's weight follows only - a manual change is refused (status set)."""
        obj = self.document_object
        if not self.display.provider.is_driven(obj.id, lid):
            return False
        self.services.status(f"{label}: {self.follows_text(lid)} - Regler gesperrt („Folgt: —“ löst)")
        return True

    def update_driven(self) -> bool:
        """AD-045 §4.2: re-derive every driven weight of the scene from the source values (after a shown-pose change,
        a link change, Undo / Redo, a load) and refresh the mix when a shown weight changed. True = changed.
        AD-048: when the E6 gate is stale the shown pose is re-derived first (it calls this again, consistent then);
        the objects with a live gaze-driven target keep their mix at 0 % while the gaze drives the eye bones (§7.3)."""
        if self.gaze_gate_stale():
            self.reshow_pose()
            return True
        self._updating_driven = True
        try:
            return self._update_driven()
        finally:
            self._updating_driven = False

    def _update_driven(self) -> bool:
        inputs = self.driver_inputs()
        provider = self.display.provider
        reads_weights = False
        driven: dict = {}
        dead: dict = {}
        gaze_held = set()
        if inputs is not None:
            view_id = None if self.view is None else self.view.view_obj.id
            gazing = bool(inputs.gaze.angles)
            for oid, obj in self.services.scene.objects.items():
                if oid == view_id:
                    continue
                found = morph_drivers.driven_targets(obj.mesh, inputs, self._source_weights(oid))
                if found:
                    links = {lid: obj.mesh.point_layer_info(lid).driver for lid in found}
                    reads_weights = reads_weights or any(
                        morph_drivers.has_kind(link, (morph_drivers.MORPH,)) for link in links.values())
                    driven[oid] = {lid: d.weight for lid, d in found.items()}
                    reasons = {lid: d.dead for lid, d in found.items() if d.dead is not None}
                    if reasons:
                        dead[oid] = reasons
                    if gazing and any(d.dead is None and morph_drivers.has_kind(links[lid], morph_drivers.GAZE_DRIVER_KINDS)
                                      for lid, d in found.items()):
                        gaze_held.add(oid)
        if self.driven_filter is not None:
            driven = self.driven_filter(driven)  # AD-051 §6.2 (A-6 OFF): the preview holds the jaw corrective at 0 %
        self._reads_weights = reads_weights
        provider.set_gaze_hold(gaze_held)
        changed = provider.set_driven(driven, dead)
        if changed:
            self.display.refresh()
        return changed

    def set_driver(self, driver, lid=None) -> bool:
        """§6: „Folgt:“ - link a target of the edit object (default: the current one) to a source (`core.MorphDriver`),
        or unlink it (`None`). One Undo step (`set_point_layer_info`, the `layer_meta` journal record); on the base
        only, outside every interaction. The new link keeps the old one's `a` / `b` (K5: 0 / 1 today). AD-053 §5.5: a
        link may read another target and have a second source (`morph_drivers.with_second`); refused with a reason: a
        chain in either direction, twice the same source."""
        services = self.services
        label = "Morph: Folgt"
        if self._lifecycle_refuses(label):
            return False
        mesh = services.scene.mesh
        lid = self.current_target if lid is None else lid
        if lid is None or lid not in morph_target_ids(mesh):
            services.status(f"{label}: this mesh has no target (Ctrl+N makes one)")
            return False
        info = mesh.point_layer_info(lid)
        old = info.driver
        if morph_drivers.same_link(old, driver):
            return False
        refusal = None if driver is None else self.link_refusal(driver, lid)
        if refusal is not None:
            services.status(f"{label}: {refusal}")
            return False
        if driver is not None and old is not None:
            driver = dataclasses.replace(driver, a=old.a, b=old.b)
            if driver.second is not None and old.second is not None:
                driver = dataclasses.replace(
                    driver, second=dataclasses.replace(driver.second, a=old.second.a, b=old.second.b))
        rig = services.scene.rig
        what = "—" if driver is None else morph_drivers.link_label(driver, rig, mesh)
        services.mesh_transaction(
            f"Morph target {info.name!r} folgt {what}",
            lambda m: m.set_point_layer_info(lid, dataclasses.replace(info, driver=driver)),
            moved_of=lambda _: set(),
        )
        self.solo_restore.pop(services.scene.edit_object_id, None)
        self.update_driven()
        self.display.refresh()
        if driver is None:
            services.status(f"Morph: {info.name!r} folgt nichts mehr - der Regler gilt wieder (Strg+Z nimmt es zurück)")
        else:
            services.status(f"Morph: {self.follows_text(lid)} - der Regler folgt nur (Strg+Z nimmt es zurück)")
        return True

    def link_refusal(self, driver, lid) -> str | None:
        """Why target `lid` of the document edit object cannot take the link `driver` (AD-053 §5.5: no chains), None =
        it can."""
        mesh = self.document_object.mesh
        blocked = self.source_refusal(lid)
        if blocked is not None:
            return blocked
        sources = driver.sources
        if len(sources) > 1 and morph_drivers.same_source(*sources):
            return "zweimal dieselbe Quelle"
        targets = morph_target_ids(mesh)
        for source in sources:
            if source.kind != morph_drivers.MORPH or source.layer not in targets:
                continue
            name = mesh.point_layer_info(source.layer).name
            if source.layer == lid:
                return f"‚{name}‘ kann nicht sich selbst folgen"
            if mesh.point_layer_info(source.layer).driver is not None:
                return f"‚{name}‘ folgt selbst einer Quelle"
        return None

    def source_refusal(self, lid) -> str | None:
        """Why target `lid` of the document edit object may follow nothing: another one reads it (no chains)."""
        mesh = self.document_object.mesh
        followers = morph_drivers.followers_of(mesh, lid)
        if not followers:
            return None
        names = ", ".join(f"‚{mesh.point_layer_info(x).name}‘" for x in followers)
        return f"‚{mesh.point_layer_info(lid).name}‘ ist selbst Quelle von {names} und kann nichts folgen"

    @property
    def solo_target(self):
        """The target the panel's solo shows alone (view state), None = no solo."""
        entry = self.solo_restore.get(self.document_object.id)
        if entry is None or entry[0] not in morph_target_ids(self.document_object.mesh):
            return None
        return entry[0]

    def document_scene(self) -> Scene:
        """The scene as a file holds it: without a target's editing view, the base as the edit object."""
        view = self.view
        scene = self.services.scene
        if view is None or view.view_obj.id not in scene.objects:
            return scene
        objects = [obj for oid, obj in scene.objects.items() if oid != view.view_obj.id]
        document = Scene.from_objects(
            objects,
            edit_object_id=view.base_obj.id,
            object_id_counter=scene.object_id_counter,
            mirror_pairs=scene.mirror_pairs,
        )
        # `from_objects` takes objects only: the scene-level values come along, or a save with the view open writes
        # `"rig": null` (C2, 2026-12-05).
        document.rig = scene.rig
        document.morph_targets = scene.morph_targets
        document.animation = scene.animation
        return document

    def view_refusal(self, key) -> Optional[str]:
        """`can_run` stage 3, the editing view's part (AD-025 §15): on a target's editing view only shapes change
        (`layer_declarations.view_refusal`); None without a view."""
        return None if self.view is None else view_refusal(key)

    # -- commands --------------------------------------------------------------------------------------

    def command(self, command: str) -> bool:
        if command == commands.MORPH_NEW:
            return self.create_target() is not None
        if command == commands.MORPH_RENAME:
            return self.rename_target()
        if command == commands.MORPH_DELETE:
            return self.delete_target()
        if command == commands.MORPH_EDIT_TOGGLE:
            return self.leave_target() if self.view is not None else self.edit_target()
        if command == commands.MORPH_WEIGHT_DRAG:
            return self.toggle_ab()
        if command in MORPH_WEIGHT_STEPS:
            return self.set_weight(self.weight + MORPH_WEIGHT_STEPS[command])
        if command == commands.MORPH_WEIGHT_FULL:
            return self.set_weight(MORPH_FULL_WEIGHT)
        if command == commands.MORPH_WEIGHT_ZERO:
            return self.set_weight(MORPH_REST_WEIGHT)
        if command in (commands.MORPH_NEXT, commands.MORPH_PREVIOUS):
            return self.step_target(1 if command == commands.MORPH_NEXT else -1)
        return False

    def _lifecycle_refuses(self, label: str) -> bool:
        """New / rename / delete run on the base, outside every interaction (one Undo step each)."""
        services = self.services
        owner = services.interaction_owner
        if owner is not None:
            services.status(f"{label}: not while the {owner} interaction runs")
            return True
        if self.view is not None:
            services.status(f"{label}: on the base only (Tab returns to it)")
            return True
        return False

    def create_target(self, name: str | None = None):
        """A new target on the edit object's mesh, equal to its current shape (all offsets zero): one Undo step, a
        layer-only mesh transaction; it becomes the current target (view state). At most `MAX_TARGETS` per mesh.
        Returns the new `LayerId` or None (refused, status set)."""
        services = self.services
        label = "New morph target"
        if self._lifecycle_refuses(label):
            return None
        mesh = services.scene.mesh
        if len(morph_target_ids(mesh)) >= MORPH_MAX_TARGETS:
            services.status(f"{label}: this mesh has {MORPH_MAX_TARGETS} targets, the most it can have")
            return None
        name = name or new_target_name(mesh)
        done = services.mesh_transaction(
            f"New morph target {name!r}", lambda m: m.add_point_layer(PointLayerInfo(name)), moved_of=lambda _: set()
        )
        self.display.provider.set_current(services.scene.edit_object_id, done.result)
        count = len(morph_target_ids(mesh))
        services.status(
            f"Morph target {name!r} created (= the current shape, {count} on this mesh). Tab edits it beside the base,"
            " N / +/- set its weight, Shift+N / Alt+N switch targets"
        )
        return done.result

    def import_target(self, path, name: str | None = None):
        """An OBJ file becomes a new target (Manu 2026-12-03): its points minus the rest shape are the offsets (file in
        world space like the export writes it; only points that moved). The file must be this mesh deformed (same
        points in the same order, same faces) - anything else is refused with the reason, before the scene is touched.
        The new target becomes the current one and shows at 100 % (weights are view state; Undo takes target and
        weight back together). One Undo step, on the base only. Returns the new `LayerId` or None (status set)."""
        from pathlib import Path

        services = self.services
        label = "Import morph target"
        if self._lifecycle_refuses(label):
            return None
        base = self.document_object
        mesh = base.mesh
        if len(morph_target_ids(mesh)) >= MORPH_MAX_TARGETS:
            services.status(f"{label}: this mesh has {MORPH_MAX_TARGETS} targets, the most it can have")
            return None
        path = Path(path)
        try:
            from loaders.obj_loader import load_obj  # lazy - `examples/` on sys.path, see `scene_factory`

            data = load_obj(path)
            offsets = import_offsets(mesh, data.vertices, data.faces, lambda p: object_space.to_object(base, p))
        except (MorphImportError, OSError, ValueError) as exc:  # `ObjLoadError` is a ValueError
            services.status(f"{label} {path.name!r}: {exc}")
            return None
        if not offsets:
            services.status(f"{label} {path.name!r}: the file equals the base shape - nothing to take")
            return None
        taken = {mesh.point_layer_info(x).name for x in mesh.point_layer_ids()}
        if name is None:
            name = import_name(taken, path.stem)
        else:
            name = clean_name(name)
            if name is None or name in taken:
                services.status(f"{label}: the name must be 1-64 printable characters and not taken")
                return None
        provider = self.display.provider
        before = provider.object_weights(base.id)
        description = f"Import morph target {name!r}"
        companion = MorphWeightsCommand(provider, base.id, before, before, self.display.refresh, description)

        def mutate(m: Mesh):
            new = m.add_point_layer(PointLayerInfo(name))
            for vid, d in offsets.items():
                m.set_layer_value(new, vid, d)
            companion.after[new] = MORPH_FULL_WEIGHT
            return new

        done = services.mesh_transaction(description, mutate, moved_of=lambda _: set(), companion=companion)
        if not done.changed:
            return None
        provider.set_current(base.id, done.result)
        self.display.refresh()
        services.status(
            f"Morph target {name!r} imported from {path.name!r} ({len(offsets)} of {len(mesh.all_vertex_ids())} points"
            " moved) - the current target at 100 % (Ctrl+Z undoes it)"
        )
        return done.result

    def rename_target(self, name: str | None = None, lid=None) -> bool:
        """Renames a target of the edit object (default: the current one; one Undo step); without `name` the next
        name of `morph_targets.RENAME_CYCLE` (the key), with `name` the panel's text field (1-64 printable characters,
        edges trimmed)."""
        services = self.services
        label = "Rename morph target"
        if self._lifecycle_refuses(label):
            return False
        mesh = services.scene.mesh
        lid = self.current_target if lid is None else lid
        if lid is None:
            services.status(f"{label}: this mesh has no target (Ctrl+N makes one)")
            return False
        if lid not in morph_target_ids(mesh):
            return False
        info = mesh.point_layer_info(lid)
        if name is not None:
            name = clean_name(name)
            if name is None:
                services.status(f"{label}: the name must be 1-64 printable characters")
                return False
            if name == info.name:
                return False
        new = name or next_target_name(mesh, info.name)
        if not new or new == info.name or new in {mesh.point_layer_info(x).name for x in mesh.point_layer_ids()}:
            services.status(f"{label}: {new!r} is not a free name")
            return False
        services.mesh_transaction(
            f"Rename morph target {info.name!r} {new!r}",
            lambda m: m.set_point_layer_info(lid, dataclasses.replace(info, name=new)),
            moved_of=lambda _: set(), companion=self.rename_companion(services.scene.edit_object_id, lid, new),
        )
        services.status(f"Morph target {info.name!r} is now {new!r} (again: next name)")
        return True

    def delete_target(self, lid=None) -> bool:
        """Deletes a target of the edit object (default: the current one) with its offsets (one Undo step; Undo
        brings it back exactly). Its weight goes with it; deleting the current one makes the next in the list current."""
        services = self.services
        label = "Delete morph target"
        if self._lifecycle_refuses(label):
            return False
        mesh = services.scene.mesh
        current = self.current_target
        lid = current if lid is None else lid
        if lid is None:
            services.status(f"{label}: this mesh has no target")
            return False
        ids = morph_target_ids(mesh)
        if lid not in ids:
            return False
        at = ids.index(lid)
        if lid != current:
            neighbour = current
        else:
            neighbour = ids[at + 1] if at + 1 < len(ids) else (ids[at - 1] if at > 0 else None)
        self.solo_restore.pop(services.scene.edit_object_id, None)
        name = mesh.point_layer_info(lid).name
        oid = services.scene.edit_object_id
        provider = self.display.provider
        readers = [mesh.point_layer_info(x).name for x in morph_drivers.followers_of(mesh, lid)]
        provider.set_weight(oid, MORPH_REST_WEIGHT, lid)
        self.ab.pop((oid, lid), None)
        services.mesh_transaction(f"Delete morph target {name!r}", lambda m: m.remove_point_layer(lid), moved_of=lambda _: set())
        if neighbour is not None:
            provider.set_current(oid, neighbour)
        self.update_driven()  # AD-053 §5.5: a target that followed it has a dead source now
        self.display.refresh()
        lost = f"; {', '.join(f'‚{n}‘' for n in readers)} folgte ihm und steht jetzt auf 0 %" if readers else ""
        services.status(f"Morph target {name!r} deleted (Ctrl+Z brings it back){lost}")
        return True

    def step_target(self, step: int) -> bool:
        """AD-025 Phase 4 (keys `PROVISIONAL`): the next / previous target of the document edit object becomes
        current (view state, no Undo step). With the editing view open, the view shows it."""
        services = self.services
        obj = self.document_object
        ids = morph_target_ids(obj.mesh)
        if not ids:
            services.status("Morph targets: this mesh has none (Ctrl+N makes one)")
            return False
        owner = services.interaction_owner
        if owner is not None:
            services.status(f"Morph targets: not while the {owner} interaction runs")
            return False
        if len(ids) == 1:
            services.status(f"Morph: {self.status_text()} (the only target; Ctrl+N makes another)")
            return False
        return self.select_target(ids[(ids.index(self.current_target) + step) % len(ids)])

    def select_target(self, lid) -> bool:
        """This target of the document edit object becomes current (view state, no Undo step; the panel's click on a
        name, `step_target` for the keys). With the editing view open, the view shows it."""
        services = self.services
        obj = self.document_object
        if lid not in morph_target_ids(obj.mesh):
            return False
        owner = services.interaction_owner
        if owner is not None:
            services.status(f"Morph targets: not while the {owner} interaction runs")
            return False
        if lid == self.current_target:
            return False
        self.display.provider.set_current(obj.id, lid)
        view = self.view
        if view is not None:
            moved = view.retarget(lid)
            view.view_obj.name = f"{obj.name} · {view.name}"
            if moved and services.viewport is not None:
                services.invalidate_picks()
                services.notify_vertices_moved(moved)
            services.soft_preview_refresh()
            services.refresh_hover()
        services.status(f"Morph: {self.status_text()}")
        return True

    def set_weight(self, weight: int, lid=None, quiet: bool = False) -> bool:
        """The weight of a target of the document edit object (default: the current one); view state: no Undo
        step, not saved. `quiet`: no status line (the panel's slider while it is dragged). Ends a panel solo."""
        obj = self.document_object
        lid = self.current_target if lid is None else lid
        if lid is None:
            self.services.status("Morph weight: this mesh has no target (Ctrl+N makes one)")
            return False
        if self.driven_refused(lid):
            return False
        self.manual_weight(obj.id, (lid,))
        self.solo_restore.pop(obj.id, None)
        weight = self.display.provider.set_weight(obj.id, weight, lid)
        if weight != MORPH_REST_WEIGHT:
            self.ab[(obj.id, lid)] = weight
        self.display.refresh()
        if not quiet:
            self.services.status(f"Morph: {self.weight_text(lid)}")
        return True

    def weight_text(self, lid) -> str:
        """`status_text` for the current target, else 'name · w %' of `lid`."""
        if lid == self.current_target:
            return self.status_text() or ""
        obj = self.document_object
        return f"{obj.mesh.point_layer_info(lid).name} · {self.display.provider.weight(obj.id, lid)} %"

    def solo(self, lid) -> bool:
        """The panel's solo (AD-030 §13, view state): only `lid` shown (at its weight, 100 % when it was 0), every
        other target at 0 %; again on the same target puts the weights back as they were. Any other weight change ends
        the solo (its memory is dropped)."""
        services = self.services
        obj = self.document_object
        ids = morph_target_ids(obj.mesh)
        if lid not in ids:
            return False
        if self.driven_refused(lid, "Morph solo"):
            return False
        self.manual_weight(obj.id, ids)
        provider = self.display.provider
        entry = self.solo_restore.pop(obj.id, None)
        if entry is not None and entry[0] == lid:
            for other, weight in entry[1].items():
                if other in ids:
                    provider.set_weight(obj.id, weight, other)
            self.display.refresh()
            services.status(f"Morph: solo {obj.mesh.point_layer_info(lid).name!r} ended, weights as before")
            return True
        before = entry[1] if entry is not None else {other: provider.weight(obj.id, other) for other in ids}
        for other in ids:
            if other != lid:
                provider.set_weight(obj.id, MORPH_REST_WEIGHT, other)
        if provider.weight(obj.id, lid) == MORPH_REST_WEIGHT:
            provider.set_weight(obj.id, self.ab.get((obj.id, lid), MORPH_FULL_WEIGHT), lid)
        self.solo_restore[obj.id] = (lid, before)
        self.display.refresh()
        services.status(f"Morph: solo {self.weight_text(lid)} (S again: weights as before)")
        return True

    def zero_all(self) -> bool:
        """Every target of the document edit object at 0 % (view state); the A/B memory stays, so tapping N brings
        the current one back. Ends a solo."""
        obj = self.document_object
        ids = morph_target_ids(obj.mesh)
        if not ids:
            return False
        self.manual_weight(obj.id, ids)
        self.solo_restore.pop(obj.id, None)
        provider = self.display.provider
        for lid in ids:
            provider.set_weight(obj.id, MORPH_REST_WEIGHT, lid)
        self.display.refresh()
        driven = sum(1 for lid in ids if provider.is_driven(obj.id, lid))
        follow = f" ({driven} folg{'en' if driven != 1 else 't'} weiter der Quelle)" if driven else ""
        self.services.status(f"Morph: every target at 0 %{follow}")
        return True

    def bake_mix(self) -> bool:
        """Manu 2026-11-16: the shown mix of the edit object's targets (every weight other than 0 %) becomes its rest
        shape and those weights go to 0 % - the picture stays. The targets stay (relative offsets, now on the new
        base). One Undo step: the positions and, as its companion, the weights (`MorphWeightsCommand`), so Ctrl+Z
        shows the old base with the sliders as they were. On the base only, outside every interaction."""
        services = self.services
        label = "Bake morph mix"
        if self._lifecycle_refuses(label):
            return False
        obj = services.scene.edit_object
        mesh = obj.mesh
        ids = morph_target_ids(mesh)
        if not ids:
            services.status(f"{label}: this mesh has no target (Ctrl+N makes one)")
            return False
        provider = self.display.provider
        weights = provider.object_weights(obj.id)
        if not weights:
            services.status(f"{label}: every target is at 0 % - nothing to bake")
            return False
        # AD-045 §4: a driven weight cannot go to 0 % - the baked correction would show twice
        driven = [lid for lid in ids if lid in weights and provider.is_driven(obj.id, lid)]
        if driven:
            two = self.driver_of(driven[0], obj).second is not None
            services.status(f"{label}: {self.follows_text(driven[0])} - erst "
                            f"{'eine der Quellen' if two else 'die Quelle'} auf 0 (6 = Ruhe)")
            return False
        positions = bake_positions(mesh, weights)
        names = ", ".join(f"{mesh.point_layer_info(lid).name} {weights[lid]} %" for lid in ids if lid in weights)
        description = f"Bake morph mix ({names})"
        self.solo_restore.pop(obj.id, None)
        companion = MorphWeightsCommand(provider, obj.id, weights, {}, self.display.refresh, description)

        def mutate(m: Mesh) -> None:
            for vid, p in positions.items():
                m.set_vertex_position(vid, p)

        done = services.mesh_transaction(description, mutate, moved_of=lambda _: set(positions), companion=companion)
        if not done.changed:
            return False
        services.status(
            f"Morph mix baked into the base ({len(positions)} points; {names} -> 0 %). Ctrl+Z brings it back"
        )
        return True

    # -- isolating a part of a target (Manu 2026-12-03; `mirai.morph_isolate`) --------------------------

    def _isolate_weights(self, label: str) -> dict | None:
        """The per-vertex weight an isolating action works with, from the edit object's component selection (same IDs
        on the base and on the target's editing view): the explicit selection only - never the hover, the action is
        destructive. Soft Selection on: its falloff (the field a W/E/R would use, symmetric under a definition); off:
        the selection at 1.0 plus, under a symmetry definition, its mirror partners. The mask scales every weight by
        `1 - m` (a fully masked or hidden point drops out). None = refused, status set."""
        services = self.services
        selection = services.selection
        if selection.mode is SelectionMode.OBJECT:
            services.status(f"{label}: select points / edges / faces first (1/2/3)")
            return None
        mesh = services.scene.mesh
        seeds = set(resolve_selection_vertices(mesh, selection, selection.mode))
        if not seeds:
            services.status(f"{label}: nothing selected")
            return None
        mask = services.mask_values(seeds)
        seeds = unblocked(seeds, mask)
        if not seeds:
            services.status(f"{label}: everything selected is masked or hidden")
            return None
        soft = services.soft_settings
        if soft.enabled:
            try:
                weights = soft_weights(mesh, seeds, soft)
            except SoftSymmetryRefusal as exc:
                services.status(f"{label}: refused - {exc}")
                return None
        else:
            # The partners come from the base (its rest shape is the symmetric one; a target's view is not, whenever the
            # target is asymmetric, and a geometric pairing on it would lose the partner).
            weights = {v: 1.0 for v in seeds | mirrored_selection(self.document_object.mesh, seeds)}
        return mask_weights(weights, (), mask)

    def reset_selection(self) -> bool:
        """On the target's editing view: the selected points (with the Soft falloff, the mask protecting) go back to
        the base shape - their offsets shrink by the weight, to exactly zero at weight 1. One Undo step on the base's
        layer (the view's own history translation writes it, like any shape edit there)."""
        services = self.services
        label = "Reset to base"
        view = self.view
        if view is None:
            services.status(f"{label}: open the target's editing view first (Tab)")
            return False
        owner = services.interaction_owner
        if owner is not None:
            services.status(f"{label}: not while the {owner} interaction runs")
            return False
        weights = self._isolate_weights(label)
        if weights is None:
            return False
        positions = reset_positions(view.view_mesh, view.base_mesh, weights)
        if not positions:
            services.status(f"{label}: the selected points already sit on the base shape")
            return False

        def mutate(m: Mesh) -> None:
            for vid, p in positions.items():
                m.set_vertex_position(vid, p)

        name = view.name
        done = services.mesh_transaction(
            f"Reset to base · target {name!r}", mutate, moved_of=lambda _: set(positions)
        )
        if not done.changed:
            return False
        soft = " with the Soft falloff" if services.soft_settings.enabled else ""
        services.status(f"Target {name!r}: {len(positions)} points back on the base shape{soft} (Ctrl+Z undoes it)")
        return True

    def split_selection(self, name: str | None = None) -> bool:
        """The selected part of the current target (Soft falloff, mask protecting - same weights as the reset) moves
        into a new target; the source keeps the rest. At the same weight both give the mix the source gave, and the new
        target takes the source's weight so the picture does not change. From the editing view this returns to the
        base first (a layer step belongs to the base), then one Undo step with the weights. The new target becomes
        the current one."""
        services = self.services
        label = "Split morph target"
        owner = services.interaction_owner
        if owner is not None:
            services.status(f"{label}: not while the {owner} interaction runs")
            return False
        base = self.document_object
        mesh = base.mesh
        lid = self.current_target
        if lid is None:
            services.status(f"{label}: this mesh has no target (Ctrl+N makes one)")
            return False
        if len(morph_target_ids(mesh)) >= MORPH_MAX_TARGETS:
            services.status(f"{label}: this mesh has {MORPH_MAX_TARGETS} targets, the most it can have")
            return False
        weights = self._isolate_weights(label)
        if weights is None:
            return False
        kept, moved = split_offsets(mesh, lid, weights)
        if not moved:
            services.status(f"{label}: the selection has no offset in {mesh.point_layer_info(lid).name!r}")
            return False
        info = mesh.point_layer_info(lid)
        taken = {mesh.point_layer_info(x).name for x in mesh.point_layer_ids()}
        if name is None:
            name = split_name(taken, info.name)
        else:
            name = clean_name(name)
            if name is None or name in taken:
                services.status(f"{label}: the name must be 1-64 printable characters and not taken")
                return False
        if self.view is not None and not self.leave_target():
            return False
        provider = self.display.provider
        before = provider.object_weights(base.id)
        description = f"Split morph target {info.name!r} -> {name!r}"
        companion = MorphWeightsCommand(provider, base.id, before, before, self.display.refresh, description)

        def mutate(m: Mesh):
            new = m.add_point_layer(dataclasses.replace(info, name=name))
            for vid, d in moved.items():
                m.set_layer_value(new, vid, d)
            for vid, d in kept.items():
                m.set_layer_value(lid, vid, d)
            if lid in before:  # the new target shows what the source showed: the picture stays
                companion.after[new] = before[lid]
            return new

        done = services.mesh_transaction(description, mutate, moved_of=lambda _: set(), companion=companion)
        if not done.changed:
            return False
        provider.set_current(base.id, done.result)
        self.display.refresh()
        soft = " with the Soft falloff" if services.soft_settings.enabled else ""
        services.status(
            f"Target {info.name!r}: {len(moved)} points split into {name!r}{soft} - now the current target"
            " (Ctrl+Z undoes it)"
        )
        return True

    def toggle_ab(self) -> bool:
        obj = self.document_object
        last = self.ab.get((obj.id, self.current_target), MORPH_FULL_WEIGHT)
        return self.set_weight(last if self.weight == MORPH_REST_WEIGHT else MORPH_REST_WEIGHT)

    # -- the editing view (H4, AD-025 §15) -------------------------------------------------------------

    def edit_target(self) -> bool:
        """Tab on the base (H4, AD-025 §15): the target's editing view beside the base becomes the edit object - an
        ID-identical copy at `b + d` (`morph_targets.view_state`), placed beside the base. The component selection
        carries over (same IDs); the camera follows by the same offset, so the shape stays where it was on screen.
        No Undo step (view state, like switching objects)."""
        services = self.services
        label = "Edit morph target"
        owner = services.interaction_owner
        if owner is not None:
            services.status(f"{label}: not while the {owner} interaction runs")
            return False
        if self.view is not None:
            services.status(f"{label}: the target is being edited already (Tab returns to the base)")
            return False
        if services.selection.mode is SelectionMode.OBJECT:
            services.status(f"{label}: works from points/edges/faces - press 1/2/3")
            return False
        scene = services.scene
        base = scene.edit_object
        lid = self.display.provider.current_target(base.id)
        if lid is None:
            services.status(f"{label}: this mesh has no target (Ctrl+N makes one)")
            return False
        name = base.mesh.point_layer_info(lid).name
        view_obj = scene.add_object(
            Mesh.from_state(view_state(base.mesh, lid)), name=f"{base.name} · {name}", texture=base.texture
        )
        view_obj.transform = view_placement(base, world_width(base, base.mesh))
        view_obj.pivot = base.pivot
        view_obj.material = base.material
        view_obj.look = base.look  # AD-038 §18: the view looks like its base in LookDev too
        view_obj.look_regions = base.look_regions  # AD-039 §9: with its region materials
        context = self.pose_context(base, lid)
        self.view = TargetView(base, lid, view_obj, context)
        self._follow_key = self._follow_signature()
        services.history.translate = self._translate
        shift = tuple(view_obj.transform.translation[i] - base.transform.translation[i] for i in range(3))
        self.view_shift = shift
        services.set_edit_object(view_obj.id)
        self._pan(shift)
        services.soft_preview_refresh()
        services.refresh_hover()
        posed = self._pose_words(context)
        services.status(
            f"Editing morph target {name!r}{posed} beside the base: W/E/R, Tweak, Soft, Smooth shape it"
            " (topology on the base only) - Tab returns to the base"
        )
        return True

    # -- the view in the pose (AD-045 §3) -----------------------------------------------------------------

    @staticmethod
    def _pose_words(context) -> str:
        if context is None:
            return ""
        return f" in der Pose ({context.label})" if context.label else " in der Pose"

    def pose_context(self, base_obj, lid) -> PoseContext | None:
        """AD-045 §3.1: the context of `lid`'s view while the rig is posed (AD-028 §7.1, lids and jaw included) and the
        base has a weights layer - the rig, the shown pose, the base's placement, its weights layer and the other
        targets' weights; None = the view at rest."""
        skin = self.services.skin.provider
        if not skin.posed():
            return None
        layer = skin_layer(base_obj.mesh)
        if layer is None:
            return None
        weights = self.display.provider.object_weights(base_obj.id)
        others = tuple(sorted(((x, w) for x, w in weights.items() if x != lid), key=lambda e: int(e[0])))
        return PoseContext(self.services.scene.rig, skin.pose, placement_of(base_obj), layer, others, self.pose_label())

    def _follow_signature(self) -> tuple | None:
        view = self.view
        if view is None:
            return None
        base = view.base_obj
        weights = self.display.provider.object_weights(base.id)
        return (
            self.services.scene.rig, self.services.skin.provider.pose, base.transform, base.pivot,
            tuple(sorted(weights.items(), key=lambda e: int(e[0]))), view.lid,
        )

    def follow_pose(self, force: bool = False) -> bool:
        """AD-045 §3.3: the open view follows the shown pose and the other targets' weights (the pose stays changeable
        while it is open): re-derived whole when its context changed. Not in the middle of a gesture - then the next
        refresh tries again. Cheap when nothing changed (a signature of the inputs); `force` after Undo / Redo."""
        view = self.view
        if view is None or not view.target_alive():
            return False
        key = self._follow_signature()
        if not force and key == self._follow_key:
            return False
        was = view.context
        context = self.pose_context(view.base_obj, view.lid)
        moved = view.set_context(context)
        if moved is None:
            return False
        self._follow_key = key
        services = self.services
        if moved and services.viewport is not None:
            services.invalidate_picks()
            services.notify_vertices_moved(moved)
        if (was is None) != (context is None):
            services.soft_preview_refresh()
            services.refresh_hover()
            if context is None:
                services.status(f"Target {view.name!r} in Ruhe: the view shows the rest shape")
            else:
                services.status(f"Target {view.name!r}{self._pose_words(context)}: strokes go back through the pose")
        return bool(moved)

    def leave_target(self) -> bool:
        """Tab on the editing view: the base is the edit object again; the view closes (`close_if_left`) and the
        camera follows back."""
        services = self.services
        view = self.view
        if view is None:
            services.status("Back to the base: no morph target is being edited")
            return False
        owner = services.interaction_owner
        if owner is not None:
            services.status(f"Back to the base: not while the {owner} interaction runs")
            return False
        services.set_edit_object(view.base_obj.id)
        services.soft_preview_refresh()
        services.refresh_hover()
        services.status(f"Base {view.base_obj.name!r} (target {view.name!r} at {self.weight} %)")
        return True

    def _pan(self, shift) -> None:
        services = self.services
        cam = services.camera
        cam.target = tuple(cam.target[i] + shift[i] for i in range(3))
        cam.camera_revision += 1
        services.camera_shifted(shift)  # AD-042 §5.6: the saved free view of a camera view moves with it
        if services.viewport is not None:
            width, height = services.viewport_size
            services.viewport.on_camera_changed(width / height)

    def close_if_left(self):
        """Closes the editing view once it is no longer the edit object (Tab, an Undo that brings back another edit
        object, a scene load). Back on its base, the camera follows back. Returns the closed view object's id (the
        app drops its mask; its hidden set is the base's), None when nothing closed."""
        view = self.view
        scene = self.services.scene
        if view is None or scene.edit_object_id == view.view_obj.id:
            return None
        self.drop_view()
        if view.view_obj.id in scene.objects:
            scene.remove_object(view.view_obj.id)
        if scene.edit_object_id == view.base_obj.id:
            self._pan(tuple(-c for c in self.view_shift))
        return view.view_obj.id

    def drop_view(self) -> None:
        view = self.view
        if view is None:
            return
        view.close()
        self.view = None
        self._follow_key = None
        history = self.services.history
        if isinstance(history, TranslatingHistory):
            history.translate = None

    def _translate(self, command):
        """`TranslatingHistory.translate` while the editing view is open (module `morph_targets`)."""
        services = self.services
        kept, refusal, moved = self.view.translate(command)
        if refusal is not None:
            services.history.refusal = refusal
            services.status(refusal)
            services.invalidate_picks()
            if services.viewport is not None:
                services.viewport.on_topology_changed()
        elif moved and services.viewport is not None:
            services.invalidate_picks()
            services.notify_vertices_moved(moved)
        return kept

    def note_attached(self, object_id, layer_ids) -> None:
        """An Attach carried the targets `layer_ids` into `object_id` (AD-031 D11)."""
        if layer_ids:
            self.attached.setdefault(object_id, set()).update(layer_ids)

    def _prune_attached(self) -> None:
        """D11: the dial state of a carried target whose layer is gone (the Attach was undone) is dropped - only for
        carried targets; any other dead layer keeps its hidden value as before (F13). An object that is not in the
        scene is left alone (its layers are not gone, the object is)."""
        provider = self.display.provider
        objects = self.services.scene.objects
        for oid, lids in self.attached.items():
            obj = objects.get(oid)
            if obj is None:
                continue
            for lid in lids - set(morph_target_ids(obj.mesh)):
                provider.set_weight(oid, MORPH_REST_WEIGHT, lid)
                self.ab.pop((oid, lid), None)

    def after_history(self) -> None:
        """After Undo / Redo: the dial state of undone carried targets goes (D11); the open view follows its base's
        offsets (or closes with its target)."""
        self._prune_attached()
        self.update_driven()  # AD-045 §4: a link, a target or a rig step changes what is driven
        services = self.services
        view = self.view
        if view is None:
            return
        if not view.target_alive():
            services.set_edit_object(view.base_obj.id)
            return
        moved = view.sync_from_base()
        if services.viewport is not None:
            services.invalidate_picks()
            if moved is None:
                services.viewport.on_topology_changed()
            elif moved:
                services.notify_vertices_moved(moved)
        self.follow_pose(force=True)  # AD-045: a rig, weights or target step can change the posed view's context
