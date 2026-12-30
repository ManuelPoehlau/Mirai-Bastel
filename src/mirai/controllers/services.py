"""`AppServices` (AD-027 §3.4): everything a controller may use of the app, and nothing else.

A controller gets this object, never the `Application`. The member list is fixed by AD-027 §3.4; a new
member needs a reason in its commit. The bridge holds the app only to forward to it (`_app`, which no
controller reads - checked by AD-027 E5 (ii)); this module imports nothing from `mirai.application`.
"""

from __future__ import annotations

from typing import Any, Callable


class AppServices:
    """Read access to the app's state plus the shared operations (status, transactions, picking,
    notifications, hover). Services another controller owns are forwarded, so controllers never import
    each other."""

    __slots__ = ("_app",)

    def __init__(self, app) -> None:
        self._app = app

    # -- read access -------------------------------------------------------------------------------

    @property
    def scene(self):
        return self._app.scene

    @property
    def selection(self):
        return self._app.selection

    @property
    def history(self):
        return self._app.history

    @property
    def camera(self):
        return self._app.camera

    @property
    def paint(self):
        """The `PaintStore` (AD-037). Reason for the member: Duplicate and mirror copy give the copy the source's current
        (unsaved) pixels, not its last saved layer images."""
        return self._app.paint

    @property
    def paint_display(self):
        """The `PaintDisplay` (AD-037 §8 Phase 2). Reason for the member: the object controller draws a painted object's
        composite (its live texture) in place of the texture path, and the Paint Room asks it for a picked colour and
        ends a stroke's mipmaps there."""
        return self._app.paint_display

    @property
    def lookdev(self):
        """The LookDev room (`controllers.lookdev_room.LookdevRoom`, AD-038). Reason for the member: while it is open the
        object controller resolves each object's `LookDraw` from the room's session material table and drops the
        selection tint (LD-D3); read only."""
        return self._app.lookdev

    @property
    def subdivision(self):
        """The SubD preview (`SubdivisionPreview`). Reason for the member (AD-037 P-10, Manu 2026-11-18): the Paint Room
        paints on the surface that is shown - the preview's derived mesh while SubD shows; read only."""
        return self._app.subdivision

    @property
    def display(self):
        return self._app.display

    @property
    def bindings(self):
        return self._app.bindings

    @property
    def viewport(self):
        return self._app.viewport

    @property
    def interaction(self):
        """The `InteractionSlot`."""
        return self._app.interaction

    @property
    def interaction_owner(self) -> str | None:
        """AD-013 H2's owner: the slot's session's (since AD-027 M6 every interaction that owns keys is one)."""
        return self._app.interaction_owner

    @property
    def face_map_dragging(self) -> bool:
        """An anchor drag or a region stroke runs in the Face Mapping room (the lid sliders wait for its release)."""
        return self._app.face_map.dragging

    @property
    def weight_stroking(self) -> bool:
        """A Weight Room stroke runs. Reason for the member (AD-041 §3.4): the room's panel fills from the selection
        while the room owns the slot, never while one of its strokes runs."""
        return self._app.weight_stroking

    @property
    def cursor(self):
        return self._app._cursor

    @property
    def press_point(self):
        return self._app._press_point

    @property
    def coalesce_input(self) -> bool:
        """The window coalesces pointer input to the frame tick (`Application.coalesce_hover`, set by `src/main.py`). Reason for
        the member (Brush Mode): a stroke then takes one step per frame with a time budget instead of one per mouse event."""
        return self._app.coalesce_hover

    @property
    def viewport_size(self) -> tuple[int, int]:
        return self._app.viewport_width, self._app.viewport_height

    @property
    def modifiers(self) -> tuple[bool, bool, bool]:
        """(Shift, Ctrl, Alt) held, as the window reports them."""
        app = self._app
        return app._shift_held, app._ctrl_held, app._alt_held

    @property
    def edit_camera(self):
        return self._app._objects.edit_camera

    @property
    def status_message(self) -> str:
        """The status line as it stands (public on `Application`). Reason for the member (AD-027 M6): a gesture's
        commit appends "free again (one-shot)" to the line its kind just posted."""
        return self._app.status_message

    @property
    def active_pivot(self):
        """The Working Pivot's position when W/E/R use it (`Application.active_pivot`), else None. Reason for the
        member (AD-027 M6): Rotate / Scale turn about it; the pivot is the pointer tools', its "active" rule (edit
        object, on, not mode `4`) `Application`'s."""
        return self._app.active_pivot

    @property
    def gizmo_press(self):
        """The running gizmo handle press (`pointer_tools.GizmoPress`), else None. Reason for the member (AD-027
        M6): a gesture armed from a handle drag reads its press point and handle (the Rotate trackball); forwarded,
        so the gesture controller does not import the pointer tools."""
        return self._app._pointer_tools.gizmo_press

    @property
    def drag_select(self):
        """The running Box / Paint / Lasso drag (`pointer_tools.DragSelect`), else None. Reason for the member (AD-027
        M7): a material edit is refused while a drag selection runs; forwarded, so the object controller does not
        import the pointer tools."""
        return self._app._pointer_tools.drag_select

    @property
    def document_object(self):
        """The object the document means by "the edit object" (`MorphController.document_object`: the base while
        its target's editing view is open). Reason for the member (AD-027 M7): OBJ export writes it; forwarded."""
        return self._app._morph.document_object

    @property
    def morph_view_shift(self):
        """(the base's ObjectId, the world offset of its target's editing view beside it) while that view is open, else
        None. Reason for the member (AD-033 §14): the object controller draws view-only twins of the base's companion
        objects (eyes, teeth) beside the view; forwarded, so it does not import the morph controller."""
        morph = self._app._morph
        view = morph.view
        return None if view is None else (view.base_obj.id, tuple(morph.view_shift))

    @property
    def morph_base_mesh(self):
        """The base mesh of the open morph target editing view, None without one. Reason for the member (Revert brush,
        2026-12-06): the brush reads the rest positions; forwarded, so it does not import the morph controller."""
        view = self._app._morph.view
        return None if view is None else view.base_mesh

    @property
    def morph_view_posed(self) -> bool:
        """The open morph view shows the pose (AD-045 §3). Reason for the member (§3.5): its twins beside it are then
        drawn posed, as the base beside it is; forwarded like `morph_view_shift`."""
        view = self._app._morph.view
        return view is not None and view.context is not None

    @property
    def soft_settings(self):
        """The sticky Soft Selection settings (`Application.soft_settings`). Reason for the member (AD-027 M6): a
        gesture reads them at `begin()`; Soft settings stay in `Application` (§3.4)."""
        return self._app._soft

    @property
    def active_region(self):
        """The edit object's active polygroup (`Application.active_region`), None without groups. Reason for the member
        (AD-028 §8.1, F-11): the groups stay in `Application`. Since AD-041 §3.4 the weight fill takes the selection, not
        the group; the group is one way to select (the Weight Room's fill and the Outliner use it)."""
        return self._app.active_region

    @property
    def skin(self):
        """The skin stage (`skinning.SkinDisplay`; its provider takes the pose). Reason for the member (AD-028 §8.1):
        the pose is the skeleton controller's view state and the stage shows it - wired as the morph display is."""
        return self._app.skin

    @property
    def pick_cache(self):
        """The edit object's screen-space pick cache. Reason for the member (AD-027 M3): the Knife picks with its
        own occlusion tests on the shared cache (`knife_pick`, `snap_own_point`, the planner's `set_view`);
        picking stays in `Application` (§3.4), the cache is the one it keeps."""
        return self._app._pick_cache

    @property
    def query_mesh(self):
        """The mesh picks, previews and screen <-> world mappings read: the drawn morph mix of the edit object while a
        target is dialled in, or its posed surface while the rig is posed and the mesh bound (§16; same IDs and
        topology), else the edit mesh (`Application._query_mesh`). Never written:
        edits go to `scene.mesh`. Reason for the member (MODELING_ON_DEFORMED_SURFACES §15, Manu 2026-11-03): the
        Knife and the drag gestures aim on what is drawn; which cage is shown stays `Application`'s."""
        return self._app._query_mesh()

    def object_surface(self, object_id):
        """`(the shown surface, the object's camera)` of `object_id`, None when it is missing or hidden: the edit
        object's `query_mesh`, another object's posed surface, else its mesh (what `ObjectController.pick` reads), and
        `camera_for` (object space). Reason for the member (AD-042 §21.4): a likeness model point is evaluated on what
        is drawn and projected through its object's camera; which surface is shown and the object cameras stay
        `Application`'s and the object controller's."""
        app = self._app
        scene = app.scene
        obj = scene.objects.get(object_id)
        if obj is None or scene.is_hidden(object_id):
            return None
        objects = app._objects
        if object_id == scene.edit_object_id:
            surface = app._query_mesh()
        else:
            surface = objects.posed_surfaces().get(object_id, obj.mesh)
        return surface, objects.camera_for(obj)

    # -- operations --------------------------------------------------------------------------------

    def status(self, text: str) -> None:
        self._app._set_status(text)


    def commit_status(self, text: str) -> None:
        """A gesture's commit text right after its push - unless that step was refused (the morph view in the pose, AD-045 §3.4):
        then the refusal stays the visible status."""
        refusal = getattr(self.history, "refusal", None)
        self.status(refusal if refusal is not None else text)

    def camera_shifted(self, shift) -> None:
        """The morph editing view translated the camera by `shift` (AD-042 §5.6). Reason for the member: in the camera
        view the saved free view moves with it, so leaving gives the free view the single camera would have."""
        self._app._likeness_camera_shifted(shift)

    def can_run(self, command: str | None, ctx) -> Any:
        return self._app.can_run(command, ctx)

    def stroke_refusal(self, command: str) -> Any:
        """The refusal (or None) of a brush stroke armed under the exclusive Brush Mode session, asked with the classic command
        of the brush: the host's gate, the layer gate, object mode and the mode policies, which the session's allow-list
        replaces in `can_run`. Reason for the member (Brush Mode M1): the session arms strokes itself, outside the key path."""
        return self._app._stroke_refusal(command)

    def selection_snapshot(self) -> tuple:
        return self._app._selection_snapshot()

    def restore_selection(self, snapshot: tuple) -> None:
        self._app._restore_selection(snapshot)

    def orbit_focus_world(self):
        """The orbit focus in world (`Application.orbit_focus_world`). Reason for the member: Apply Transform
        changes the space the focus is stored in and puts it back at the same world point."""
        return self._app.orbit_focus_world()

    def set_orbit_focus_world(self, point) -> None:
        self._app.set_orbit_focus_world(point)

    def focus_on_elements(self, ids) -> None:
        """Box / Lasso / Paint picked these components: they become the orbit focus (`Application.focus_on_elements`)."""
        self._app.focus_on_elements(ids)

    def focus_on_object(self, object_id) -> None:
        self._app.focus_on_object(object_id)

    def record_selection_history(self, before: tuple, **kwargs) -> None:
        self._app._record_selection_history(before, **kwargs)

    def mesh_transaction(self, description: str, mutate: Callable, **kwargs):
        return self._app._mesh_transaction(description, mutate, **kwargs)

    def invalidate_picks(self) -> None:
        self._app._pick_cache.invalidate()

    def notify_vertices_moved(self, ids) -> None:
        if self._app.viewport is not None:
            self._app.viewport.on_vertices_moved(ids)

    def notify_topology_changed(self) -> None:
        self._app._notify_topology_changed()

    def notify_selection_changed(self) -> None:
        if self._app.viewport is not None:
            self._app.viewport.on_selection_changed()

    def set_hovered(self, hovered) -> bool:
        return self._app._set_hovered(hovered)

    def refresh_hover(self) -> None:
        self._app._refresh_hover()

    def pick(self, x: float, y: float):
        return self._app._pick(x, y)

    def pick_face(self, x: float, y: float):
        return self._app._pick_face_at(x, y)

    def pick_in_rect(self, rect, occlusion: bool) -> set:
        """The elements of the active mode inside a window rectangle (GPU ID buffers, else the CPU picker). Reason
        for the member (AD-027 M5): Box Select's release picks a region; picking stays in `Application` (§3.4)."""
        return self._app._elements_in_rect(rect, occlusion)

    def pick_in_polygon(self, polygon, occlusion: bool) -> set:
        """The elements of the active mode inside a window polygon (as `pick_in_rect`). Reason for the member
        (AD-027 M5): Lasso Select's release."""
        return self._app._elements_in_polygon(polygon, occlusion)

    def prune_selection(self) -> None:
        """Drop selected / hovered IDs the mesh no longer has (`Application._prune_ghost_selection`). Reason for the
        member (AD-027 M6): a topology gesture (Extrude, Inset / Bevel) sweeps after its begin, commit and cancel."""
        self._app._prune_ghost_selection()

    def soft_preview_refresh(self) -> bool:
        """True = the preview shows weights now (AD-027 M6: a hover-armed gesture then owns the bands it put there)."""
        return self._app._soft_preview_refresh()

    def set_soft_settings(self, settings) -> None:
        """Reason for the member (AD-027 M6): a live radius / flow step of a running Soft gesture takes the sticky
        setting along (AD-020 "Live radius")."""
        self._app._soft = settings

    def show_soft_weights(self, weights, mode: str) -> bool:
        """Route `weights` (None = nothing) to the Soft display mode `mode`; False (nothing done) without an
        influence sink (headless). Reason for the member (AD-027 M6): a running Soft gesture shows its own weights;
        the display stays in `Application` (§3.4)."""
        app = self._app
        if app._soft_overlay is None and app._soft_shading_overlay is None:
            return False
        app._soft_show(weights, mode)
        return True

    def mask_values(self, seeds=()) -> dict:
        """The protection weights for `seeds` (Mask Geometry, Hide, groups: `Application._mask_values`). Reason for
        the member (AD-027 M6): the gestures pass them to their tools; mask / hide stay in `Application` (§3.4)."""
        return self._app._mask_values(seeds)

    def hidden_vertices(self) -> set:
        """The edit object's hidden vertices (`mirai.hidden`; also a corner whose faces are all hidden). Reason for the
        member (AD-027 M6): Vertex Slide ends at hidden geometry; Hide stays in `Application` (§3.4)."""
        app = self._app
        return set(app._hidden.resolve(app.scene.mesh).vertices)

    def smooth_pinned(self) -> frozenset:
        """The border of what is visible (`HiddenSet.border`): Smooth / Relax keep it fixed like a mesh border
        (Manu 2026-12-10). Reason for the member (AD-027 M6): the smooth gesture and brush plan with it; Hide stays
        in `Application` (§3.4)."""
        app = self._app
        return app._hidden.border(app.scene.mesh)

    def inherit_hidden(self, mesh, change, parents=None, guard=None, label: str = "Topology edit") -> bool:
        """After a topology edit, inside its active recording: new faces made out of hidden geometry stay hidden
        (`Application._hidden_inherit`, pushed at once); with `guard` (`hidden_guard`, taken before the edit) an edit
        that rewrote a hidden face in the way raises `HiddenInTheWay`. Reason for the member (AD-027 M6): the Extrude,
        Bevel / Inset and Knife gestures commit on their own; Hide stays in `Application` (§3.4)."""
        return self._app._hidden_inherit(mesh, change, parents, guard=guard, label=label)

    def hidden_guard(self) -> frozenset:
        """The hidden faces in the way right now (`Application._hidden_guard`), for `inherit_hidden`'s check. Reason
        for the member (AD-027 M6): the Knife commits on its own; Hide stays in `Application` (§3.4)."""
        return self._app._hidden_guard()

    def hidden_faces(self) -> set:
        """The edit object's hidden faces (`mirai.hidden`; also a face whose corners are hidden). Reason for the member
        (AD-027 M6): Surface Slide never enters hidden faces (walls); Hide stays in `Application` (§3.4)."""
        app = self._app
        return set(app._hidden.resolve(app.scene.mesh).faces)

    def loop_seed_edges(self, label: str):
        """The selected edges, else the hovered edge; None (status posted) outside edge mode or without either
        (`Application._loop_seed_edges`). Reason for the member (AD-027 M6): Loop Slide plans from the seeds the
        loop commands (which stay in `Application`) use."""
        return self._app._loop_seed_edges(label)

    def layer_refusal(self, key, meshes=None) -> str | None:
        """AD-025 §4.4: the refusal text if `key` (a command or a method name) is not allowed on `meshes` (default the
        edit mesh), else None; pure. Reason for the member (AD-027 M7): Add object, mirror copy and Apply transform ask
        it at their own site (`Application._layer_refusal`, `can_run` stage 3)."""
        return self._app._layer_refusal(key, meshes)

    def flush_hover(self) -> None:
        """Pick a hover `coalesce_hover` left stale. Reason for the member (AD-027 M6): a gesture's tool activation
        went through `Application._execute`, which flushes first; the gesture keeps that order."""
        self._app.flush_hover()

    @property
    def scene_path(self):
        """The scene's file (`Path`), None before the first save. Reason for the member (Application split step 1,
        2026-12-08): the LookDev room's „Bild speichern“ writes beside the scene file."""
        return self._app.scene_path

    def apply_display(self) -> None:
        """Hand the `DisplayState` to the viewport (`Application._apply_display`). Reason for the member (Application
        split step 1, 2026-12-08): the LookDev room sets and restores display values when it opens and closes; display
        stays in `Application` (AD-027 §3.4)."""
        self._app._apply_display()

    def set_light(self, **changes) -> bool:
        """The Worklight's edit path (`Application.set_light`). Reason for the member (AD-027 M4): the light drag
        (a hold key, `controllers.pointer_tools`) turns the key light; display and the Worklight look stay in
        `Application` (§3.4)."""
        return self._app.set_light(**changes)

    def toggle_ortho(self) -> bool:
        """Ortho <-> Persp (view state, `Application._toggle_ortho`). Reason for the member (AD-027 M3): the Knife
        session's own ortho key (resolved in the `knife` context) runs the view command `Application` owns
        (navigation and views stay there, §3.4)."""
        return self._app._toggle_ortho()

    def set_edit_object(self, object_id) -> None:
        self._app._objects.set_edit_object(object_id)

    def follow_edit_object(self) -> None:
        self._app._follow_edit_object()

    @property
    def weight_view(self) -> bool:
        """The weight view (`9`) is on (`Application.weight_view`). Reason for the member (Application split step 2,
        2026-12-09): the Weight Room hides it while open and restores it on close; the view stays in `Application`
        (AD-027 §3.4), shared with Soft Selection's display."""
        return self._app.weight_view

    def close_weight_view(self) -> None:
        """Turn the weight view off, without its own status line. Reason for the member: see `weight_view`."""
        view = self._app._weight_view
        if view is not None:
            view.close()
            self._app._weight_view = None

    def reopen_weight_view(self) -> None:
        """Turn the weight view back on, without its own status line. Reason for the member: see `weight_view`."""
        from .skeleton import ShareCache

        self._app._weight_view = ShareCache()

    def manual_gaze_edit(self) -> None:
        """Pause an animated gaze (AD-046 D2): `manual_edit` on both its channels, like a lid or jaw slider pauses
        its own. Reason for the member (Application split step 3, 2026-12-09): the Eye Room's gaze setter pauses
        playback before it changes the gaze; the animation controller stays in `Application` (AD-027 §3.4)."""
        from ..animation.channels import gaze_channels

        for channel in gaze_channels():
            self._app._animation.manual_edit(channel)

    def set_weight_heat(self, heat) -> None:
        """Give the shading overlay a room's heatmap (None clears it). Reason for the member (Application split step 2,
        2026-12-09): the Weight Room sets and clears it when it opens and closes; the overlay sink stays in
        `Application` (AD-027 §3.4), which shows the strain colours in its place while they are on
        (`StrainController.heat_for`)."""
        self._app._strain.room_heat = heat
        self._app._push_heat()

    def likeness_changed(self, index: int, *, distance: float | None = None) -> None:
        """A Likeness Room setter changed camera `index` (lens, clip or photo; `distance` additionally for a dolly
        zoom): re-applied to the viewport camera at once when it is the one looked through. Reason for the member
        (Application split step 4, 2026-12-09): the room's setters change the camera when it is the one looked
        through; the camera view stays in `Application` (AD-027 §3.4)."""
        app = self._app
        if distance is not None:
            view = app._likeness_room.session.view
            if view is not None and view.index == index:
                app.camera.distance = distance
        app._likeness_changed(index)

    def push_likeness_backdrop(self) -> None:
        """Re-draw the camera view's backdrop (gate, passepartout, photo) from the session as it stands. Reason for
        the member (Application split step 4, 2026-12-09): the room's view and flip setters change what the backdrop
        shows; the viewport sink stays in `Application` (AD-027 §3.4)."""
        self._app._push_backdrop()

    def leave_likeness_view(self) -> None:
        """Leave the camera view without a status line (the caller posts its own, e.g. "deleted"). Reason for the
        member (Application split step 4, 2026-12-09): deleting the camera looked through leaves it first; the
        camera view stays in `Application` (AD-027 §3.4)."""
        self._app.leave_camera_view(status=None)
