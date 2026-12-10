"""Topology edits next to hidden geometry under symmetry (Manu 2026-12-10, `mirai.hidden`).

A symmetric topology edit rewrites the mirror side as well. With that side hidden (Alt+Shift+H, or an isolated group
whose mirror group is hidden) the faces it creates there stay hidden (`HiddenSet.inherit`, read from the edit's change
journal like the region inheritance), so the edit is allowed; only hidden geometry that is in the way
(`HiddenSet.blocking`: its mirror partner is hidden too) still refuses it.

The mesh is a flat grid centred on the YZ plane (x from -4 to 4, y from 0 to 4), symmetry X, seam at x = 0.
"""

from __future__ import annotations

import pytest

import tests._bootstrap  # noqa: F401
from core import Mesh, SelectionMode
from core.mesh import SymmetryDefinition
from mirai.application import Application
from mirai.hidden import half_faces
from mirai.interaction import commands as cmd
from mirai.interaction.input import Input
from mirai.symmetry import SymmetryState, symmetry_state
from mirai.topology.knife_pick import knife_pick
from tests.mesh_invariants import assert_mesh_invariants

WIDTH, HEIGHT = 800, 600
HALF, ROWS = 4, 4


def _key(value: str, *modifiers: str) -> Input:
    return Input("key", value, frozenset(modifiers))


T, I_KEY, C_KEY, ENTER = _key("t"), _key("i"), _key("c"), _key("enter")
DELETE, BACKSPACE = _key("delete"), _key("backspace")
UNDO, REDO = _key("z", "ctrl"), _key("y", "ctrl")
HIDE_HALF, ALT_H = _key("h", "alt", "shift"), _key("h", "alt")
MISS = (2.0, 2.0)


def _grid() -> Mesh:
    mesh = Mesh()
    ids = {}
    for r in range(ROWS + 1):
        for c in range(-HALF, HALF + 1):
            ids[c, r] = mesh.add_vertex((float(c), float(r), 0.0))
    for r in range(ROWS):
        for c in range(-HALF, HALF):
            mesh.add_face([ids[c, r], ids[c + 1, r], ids[c + 1, r + 1], ids[c, r + 1]])
    return mesh


def _app() -> Application:
    app = Application()
    app.init_scene("cube")
    mesh = app.scene.mesh
    mesh.load_state(_grid().export_state())
    seam = frozenset(
        e for e in mesh.all_edge_ids() if all(mesh.vertex_position(v)[0] == 0.0 for v in mesh.edge_vertices(e))
    )
    mesh.symmetry_definition = SymmetryDefinition((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), seam)
    app.viewport.on_topology_changed()
    app.frame_scene()
    app.set_viewport_size(WIDTH, HEIGHT)
    app.pointer_motion(*MISS)
    return app


def _v(app, c: float, r: float):
    mesh = app.scene.mesh
    return next(v for v in mesh.all_vertex_ids() if mesh.vertex_position(v) == (float(c), float(r), 0.0))


def _f(app, c: int, r: int):
    """The quad whose lower left corner is (c, r)."""
    mesh = app.scene.mesh
    corners = {_v(app, c, r), _v(app, c + 1, r), _v(app, c + 1, r + 1), _v(app, c, r + 1)}
    return next(f for f in mesh.all_face_ids() if set(mesh.face_vertices(f)) == corners)


def _e(app, a, b):
    mesh = app.scene.mesh
    a, b = _v(app, *a), _v(app, *b)
    return next(e for e in mesh.vertex_edges(a) if b in mesh.edge_vertices(e))


def _select(app, mode: SelectionMode, ids) -> None:
    sel = app.selection
    sel.clear()
    sel.mode = mode
    sel.add(set(ids))
    app.viewport.on_selection_changed()


def _hide_half(app) -> int:
    """Hide one half (the one facing the camera, nothing hovered); returns its side (+1 / -1). The visible side is the
    other one."""
    app.selection.mode = SelectionMode.FACE
    app.pointer_motion(*MISS)
    assert app.key_press(HIDE_HALF), app.status_message
    mesh = app.scene.mesh
    side = 1 if app._hidden.faces() == half_faces(mesh, True) else -1
    assert app._hidden.faces() == half_faces(mesh, side > 0)
    return side


def _side(app, face) -> int:
    mesh = app.scene.mesh
    x = sum(mesh.vertex_position(v)[0] for v in mesh.face_vertices(face))
    return (x > 1e-9) - (x < -1e-9)


def _hidden_faces(app) -> set:
    mesh = app.scene.mesh
    return set(app._hidden.resolve(mesh).faces)


def _assert_half_hidden(app, side: int) -> None:
    """Exactly the faces on the hidden side are hidden (also every face an edit created there); drawing and the pick
    cache agree; the selection holds nothing hidden; the mesh stays symmetric."""
    mesh = app.scene.mesh
    expected = {f for f in mesh.all_face_ids() if _side(app, f) == side}
    assert _hidden_faces(app) == expected
    app.update_viewport(0.0)
    assert app.viewport.render_mesh.hidden_faces == app._hidden.faces()
    assert app._pick_cache.hidden_faces == frozenset(expected)
    assert not (app.selection.faces & expected)
    assert symmetry_state(mesh) is SymmetryState.VALID
    assert_mesh_invariants(mesh, context="hidden half")


def _extrude(app, faces) -> None:
    _select(app, SelectionMode.FACE, faces)
    app.pointer_motion(400.0, 300.0)
    assert app.key_press(T), app.status_message
    x, y = 400.0, 300.0
    for _ in range(4):
        x, y = x, y - 20.0
        app.pointer_motion(x, y, 0.0, -20.0)
    app.key_release(T)


def _screen(app, point):
    return app.camera.project_to_screen(point, WIDTH, HEIGHT)


def _click(app, pos) -> bool:
    app.pointer_motion(*pos)
    app.pointer_press(Input("mouse", "LEFT"), *pos)
    return app.pointer_release("LEFT", *pos)


def _knife(app, a, b, c, d) -> None:
    """A knife cut from the midpoint of edge a-b to the midpoint of edge c-d (grid coordinates)."""
    app.selection.clear()
    assert app.key_press(C_KEY), app.status_message
    assert app.knife_active
    for p, q in ((a, b), (c, d)):
        point = tuple((s + t) / 2 for s, t in zip((*p, 0.0), (*q, 0.0)))
        pos = _screen(app, point)
        target = knife_pick(app.camera, app.scene.mesh, *pos, WIDTH, HEIGHT)
        assert target["kind"] == "edge", target
        assert _click(app, pos)
    assert app.key_press(ENTER), app.status_message
    assert "Knife committed" in app.status_message, app.status_message


# -- a hidden mirror half (Alt+Shift+H) -------------------------------------------------------------------


@pytest.mark.parametrize("at_seam", [False, True])
def test_extrude_on_the_visible_half_leaves_its_mirror_hidden(at_seam):
    app = _app()
    side = _hide_half(app)
    c = 0 if at_seam else 2
    face = _f(app, -side * c - (1 if side > 0 else 0), 1)
    assert _side(app, face) == -side
    n_faces = len(app.scene.mesh.all_face_ids())
    _extrude(app, {face})
    assert "Extrude committed" in app.status_message, app.status_message
    assert len(app.scene.mesh.all_face_ids()) > n_faces + 2
    _assert_half_hidden(app, side)
    assert app.selection.faces  # the visible cap
    assert all(_side(app, f) == -side for f in app.selection.faces)


def test_extrude_keeps_the_mirror_hidden_while_dragged():
    app = _app()
    side = _hide_half(app)
    face = _f(app, -2 if side > 0 else 1, 1)
    _select(app, SelectionMode.FACE, {face})
    app.pointer_motion(400.0, 300.0)
    assert app.key_press(T)
    for i in range(3):
        app.pointer_motion(400.0, 280.0 - 20.0 * i, 0.0, -20.0)
    mesh = app.scene.mesh
    assert _hidden_faces(app) == {f for f in mesh.all_face_ids() if _side(app, f) == side}
    assert app.selection.faces and not (app.selection.faces & _hidden_faces(app))  # the visible cap only
    app.update_viewport(0.0)
    assert app.viewport.render_mesh.hidden_faces == app._hidden.faces()
    app.key_release(T)
    _assert_half_hidden(app, side)


@pytest.mark.parametrize("column", [2, 0])
def test_loop_insert_on_the_visible_half_is_mirrored_hidden(column):
    """A ring across the columns (vertical seed edge), mid half or on the seam edge itself; and one along a column."""
    app = _app()
    side = _hide_half(app)
    x = -side * column
    n_faces = len(app.scene.mesh.all_face_ids())
    _select(app, SelectionMode.EDGE, {_e(app, (x, 1), (x, 2))})
    app.pointer_motion(400.0, 300.0)
    assert app.key_press(I_KEY), app.status_message
    assert app.status_message == "Loop Insert", app.status_message
    assert len(app.scene.mesh.all_face_ids()) > n_faces
    _assert_half_hidden(app, side)


def test_loop_insert_along_a_column_of_the_visible_half():
    app = _app()
    side = _hide_half(app)
    x = -side * 2
    _select(app, SelectionMode.EDGE, {_e(app, (x, 2), (x - side, 2))})
    app.pointer_motion(400.0, 300.0)
    assert app.key_press(I_KEY), app.status_message
    assert app.status_message == "Loop Insert", app.status_message
    _assert_half_hidden(app, side)


def test_knife_on_the_visible_half_is_mirrored_hidden():
    app = _app()
    side = _hide_half(app)
    x = -side * 2
    n_faces = len(app.scene.mesh.all_face_ids())
    _knife(app, (x, 1), (x, 2), (x - side, 1), (x - side, 2))
    assert len(app.scene.mesh.all_face_ids()) == n_faces + 2  # the visible face and its hidden mirror split
    _assert_half_hidden(app, side)


def test_knife_across_the_seam_is_mirrored_hidden():
    app = _app()
    side = _hide_half(app)
    x = -side
    _knife(app, (x, 1), (x, 2), (0, 1), (0, 2))  # ends on the seam edge
    _assert_half_hidden(app, side)


def test_inset_on_the_visible_half_is_mirrored_hidden_also_while_dragged():
    """The offset gesture (Inset, I in face mode; Bevel shares it) builds its topology at the first motion."""
    app = _app()
    side = _hide_half(app)
    mesh = app.scene.mesh
    _select(app, SelectionMode.FACE, {_f(app, -2 if side > 0 else 1, 1)})
    app.pointer_motion(400.0, 300.0)
    n_faces = len(mesh.all_face_ids())
    assert app.key_press(I_KEY), app.status_message
    for _ in range(4):
        app.pointer_motion(400.0, 300.0, 10.0, 0.0)
    assert len(mesh.all_face_ids()) == n_faces + 8  # the face and its mirror, four walls each
    assert _hidden_faces(app) == {f for f in mesh.all_face_ids() if _side(app, f) == side}
    assert app.key_release(I_KEY)
    assert app.status_message == "Inset committed", app.status_message
    _assert_half_hidden(app, side)


@pytest.mark.parametrize("at_seam", [False, True])
def test_delete_and_dissolve_on_the_visible_half(at_seam):
    app = _app()
    side = _hide_half(app)
    mesh = app.scene.mesh
    x = 0 if at_seam else -side * 2
    _select(app, SelectionMode.VERTEX, {_v(app, x, 2)})
    app.pointer_motion(400.0, 300.0)
    n_faces = len(mesh.all_face_ids())
    # Dissolve merges the faces around (symmetry does not dissolve on the seam yet); on the seam, Delete takes the
    # faces around the seam vertex, the hidden ones with their visible partners
    assert app.key_press(DELETE if at_seam else BACKSPACE), app.status_message
    assert len(mesh.all_face_ids()) == n_faces - (4 if at_seam else 6)
    _assert_half_hidden(app, side)
    _select(app, SelectionMode.FACE, {_f(app, -side * 3 - (1 if side > 0 else 0), 0)})
    app.pointer_motion(400.0, 300.0)
    n_faces = len(mesh.all_face_ids())
    assert app.key_press(DELETE), app.status_message
    assert len(mesh.all_face_ids()) == n_faces - 2  # the pair
    _assert_half_hidden(app, side)


def test_undo_and_redo_keep_the_hidden_half_exact():
    app = _app()
    side = _hide_half(app)
    before = app._hidden.faces()
    _extrude(app, {_f(app, -2 if side > 0 else 1, 1)})
    after = _hidden_faces(app)
    assert app.key_press(UNDO)
    assert _hidden_faces(app) == set(before)
    _assert_half_hidden(app, side)
    assert app.key_press(REDO)
    assert _hidden_faces(app) == after
    _assert_half_hidden(app, side)
    # a Hide command in between drops no dead ID: Redo brings the children back hidden, Undo the parents
    assert app.key_press(UNDO)
    corner = _f(app, -4 if side > 0 else 3, 3)  # a visible corner face (its mirror is hidden already)
    _select(app, SelectionMode.FACE, {corner})
    assert app.key_press(_key("h", "ctrl")), app.status_message
    mesh = app.scene.mesh
    for step in (REDO, UNDO):
        assert app.key_press(step)
        assert _hidden_faces(app) == {f for f in mesh.all_face_ids() if _side(app, f) == side} | {corner}


def test_show_all_after_an_edit_shows_the_mirrored_result():
    app = _app()
    side = _hide_half(app)
    _extrude(app, {_f(app, -2 if side > 0 else 1, 1)})
    assert app.key_press(ALT_H)
    assert not _hidden_faces(app)
    assert symmetry_state(app.scene.mesh) is SymmetryState.VALID


# -- an isolated group whose mirror group is hidden -------------------------------------------------------


def _isolate_left_block(app) -> set:
    """Isolate the group x in [-4, -1], y in [0, 3] (3x3 faces) as Shift+Ctrl+click on a group does (exactly its
    faces, `REGION_ISOLATE`): its mirror group on +x is hidden with everything else."""
    block = {_f(app, c, r) for c in (-4, -3, -2) for r in (0, 1, 2)}
    assert app._hide_faces(cmd.ISOLATE_SELECTION, set(block)), app.status_message
    assert _hidden_faces(app) == set(app.scene.mesh.all_face_ids()) - block
    return block


def test_isolated_group_inside_edit_keeps_the_border_and_hides_the_mirror():
    app = _app()
    _isolate_left_block(app)
    mesh = app.scene.mesh
    outside = _hidden_faces(app)
    _extrude(app, {_f(app, -3, 1)})  # the centre face of the block
    assert "Extrude committed" in app.status_message, app.status_message
    new = set(mesh.all_face_ids()) - outside - set(_isolated_block_faces(app))
    hidden = _hidden_faces(app)
    assert {f for f in outside if mesh.is_valid_face(f)} <= hidden  # the border stays
    inside_new = {f for f in new if _side(app, f) < 0}
    outside_new = {f for f in new if _side(app, f) > 0}
    assert inside_new and outside_new
    assert not inside_new & hidden  # new faces inside stay visible
    assert outside_new <= hidden  # the mirror outside stays hidden
    assert symmetry_state(mesh) is SymmetryState.VALID


def _isolated_block_faces(app):
    mesh = app.scene.mesh
    return [f for f in mesh.all_face_ids() if not app._hidden.is_hidden_face(mesh, f) and _side(app, f) < 0
            and all(-4.0 <= mesh.vertex_position(v)[0] <= -1.0 for v in mesh.face_vertices(f))
            and all(mesh.vertex_position(v)[2] == 0.0 for v in mesh.face_vertices(f))]


def test_isolated_group_loop_insert_ends_at_the_border_and_hides_the_mirror():
    app = _app()
    _isolate_left_block(app)
    mesh = app.scene.mesh
    outside = _hidden_faces(app)
    _select(app, SelectionMode.EDGE, {_e(app, (-3, 1), (-3, 2))})
    app.pointer_motion(400.0, 300.0)
    assert app.key_press(I_KEY), app.status_message
    assert app.status_message == "Loop Insert", app.status_message
    hidden = _hidden_faces(app)
    assert all(f in hidden for f in outside if mesh.is_valid_face(f))
    visible_new = [f for f in mesh.all_face_ids() if f not in hidden and _side(app, f) > 0]
    assert not visible_new  # nothing of the mirror side became visible
    assert symmetry_state(mesh) is SymmetryState.VALID


def _isolate_both_blocks(app) -> set:
    """Isolate a symmetric group: the block x in [-4, -1] and its mirror x in [1, 4], y in [0, 3]; the column
    x in [-1, 1] and the top row stay hidden on both sides (in the way)."""
    block = {_f(app, c, r) for c in (-4, -3, -2, 1, 2, 3) for r in (0, 1, 2)}
    assert app._hide_faces(cmd.ISOLATE_SELECTION, set(block)), app.status_message
    return block


def _hidden_shapes(app) -> dict:
    """The hidden faces in the way (a hidden mirror group receives the mirrored edit instead)."""
    mesh = app.scene.mesh
    return {f: tuple(mesh.face_vertices(f)) for f in app._hidden.blocking(mesh).faces}


def _content(mesh) -> dict:
    """The mesh state without the ID counters (a rolled back edit has used IDs; AD-001 never reuses them)."""
    return {k: v for k, v in mesh.export_state().items() if not k.endswith("_counter")}


@pytest.mark.parametrize("isolate", [_isolate_left_block, _isolate_both_blocks])
def test_isolated_group_extrude_and_inset_at_its_border(isolate):
    """Manu 2026-12-10: at the border of an isolated group (also a symmetric one) Extrude and Inset of faces work -
    they leave the hidden neighbours as they are."""
    for tool in ("extrude", "inset"):
        app = _app()
        isolate(app)
        mesh = app.scene.mesh
        shapes = _hidden_shapes(app)
        face = _f(app, -2, 1)  # touches the hidden column x in [-1, 0]
        if tool == "extrude":
            _extrude(app, {face})
            assert "Extrude committed" in app.status_message, app.status_message
        else:
            _select(app, SelectionMode.FACE, {face})
            app.pointer_motion(400.0, 300.0)
            assert app.key_press(I_KEY), app.status_message
            for _ in range(4):
                app.pointer_motion(400.0, 300.0, 10.0, 0.0)
            assert app.key_release(I_KEY)
            assert app.status_message == "Inset committed", app.status_message
        assert all(mesh.is_valid_face(f) and tuple(mesh.face_vertices(f)) == vs for f, vs in shapes.items())
        assert symmetry_state(mesh) is SymmetryState.VALID
        assert_mesh_invariants(mesh)


@pytest.mark.parametrize("isolate", [_isolate_left_block, _isolate_both_blocks])
def test_isolated_group_delete_at_its_border(isolate):
    app = _app()
    isolate(app)
    mesh = app.scene.mesh
    shapes = _hidden_shapes(app)
    _select(app, SelectionMode.FACE, {_f(app, -2, 1)})
    app.pointer_motion(400.0, 300.0)
    assert app.key_press(DELETE), app.status_message
    assert all(mesh.is_valid_face(f) and tuple(mesh.face_vertices(f)) == vs for f, vs in shapes.items())
    assert symmetry_state(mesh) is SymmetryState.VALID


@pytest.mark.parametrize("isolate", [_isolate_left_block, _isolate_both_blocks])
def test_isolated_group_dissolve_across_its_border_is_refused(isolate):
    """An edge on the border between the group and the hidden rest: dissolving it would merge a hidden face."""
    app = _app()
    isolate(app)
    _select(app, SelectionMode.EDGE, {_e(app, (-1, 1), (-1, 2))})
    app.pointer_motion(400.0, 300.0)
    n = len(app.scene.history)
    before = _content(app.scene.mesh)
    assert not app.key_press(BACKSPACE)
    assert "hidden geometry in the way" in app.status_message, app.status_message
    assert len(app.scene.history) == n
    assert _content(app.scene.mesh) == before


def test_isolated_group_bevel_at_its_border_is_still_refused():
    """Bevel cuts the faces next to the edge: up front, at the border the hidden rest is in the way."""
    app = _app()
    _isolate_both_blocks(app)
    _select(app, SelectionMode.EDGE, {_e(app, (-1, 1), (-1, 2))})
    assert app._hidden_refusal(cmd.BEVEL) is not None


def test_symmetric_isolated_group_knife_inside_and_to_the_border():
    """The Knife is no longer refused just because something is in the way (Manu 2026-12-10): inside the group it cuts
    as always; a cut that ends on the border only adds a point on the hidden neighbour's edge, its corners stay."""
    app = _app()
    _isolate_both_blocks(app)
    _knife(app, (-3, 1), (-3, 2), (-2, 1), (-2, 2))
    assert symmetry_state(app.scene.mesh) is SymmetryState.VALID
    shapes = _hidden_shapes(app)
    _knife(app, (-2, 1), (-1, 1), (-1, 1), (-1, 2))
    mesh = app.scene.mesh
    for f, corners in shapes.items():
        now = mesh.face_vertices(f)
        assert mesh.is_valid_face(f) and set(corners) <= set(now)
    assert symmetry_state(mesh) is SymmetryState.VALID
    assert_mesh_invariants(mesh)


def test_rewrites_refuses_a_hidden_face_that_loses_a_corner():
    from mirai.hidden import HiddenSet

    mesh = _grid()
    hidden = HiddenSet()
    face = next(iter(mesh.all_face_ids()))
    hidden.hide_faces({face})
    a, b, c, d = mesh.face_vertices(face)
    change = mesh.begin_change()
    mesh.remove_face(face)
    mesh.add_face([a, b, c])
    assert hidden.rewrites(mesh, change, {face})
    mesh.rollback_change(change)
    change = mesh.begin_change()
    mesh.split_edge(next(e for e in mesh.vertex_edges(a) if b in mesh.edge_vertices(e)))
    assert not hidden.rewrites(mesh, change, {face})  # a point on its edge, the corners stay in order
    mesh.rollback_change(change)


# -- replacement surfaces ---------------------------------------------------------------------------------


def _dead_faces(rm) -> set:
    return {
        f for f, slots in rm._face_triangles.items()
        if slots and all(rm._triangle_hidden(t, rm._triangle_indices[t]) for t in slots)
    }


def test_subd_surface_hides_the_mirrored_new_faces():
    from mirai.subdivision import VIEW_CAGE

    app = _app()
    side = _hide_half(app)
    for _ in range(4):
        if app.subdivision.view == VIEW_CAGE:
            break
        assert app.key_press(_key("v"))
    assert app.subdivision.view == VIEW_CAGE
    _extrude(app, {_f(app, -2 if side > 0 else 1, 1)})
    assert "Extrude committed" in app.status_message, app.status_message
    app.update_viewport(0.0)
    hidden = _hidden_faces(app)
    rm = app.viewport.surface_render_mesh
    provider = app.subdivision.provider
    assert rm is not None and rm.mesh is provider.surface_mesh
    _level, _vids, derived = provider.derived_elements()
    per_face = len(derived) // len(app.scene.mesh.all_face_ids())
    assert len(_dead_faces(rm)) == len(hidden) * per_face
    _assert_half_hidden(app, side)


def test_morph_mix_hides_the_mirrored_new_faces():
    from core import PointLayerInfo

    app = _app()
    mesh = app.scene.mesh
    lid = mesh.add_point_layer(PointLayerInfo("Smile"))
    for v in mesh.all_vertex_ids():
        x, y, _ = mesh.vertex_position(v)
        mesh.set_layer_value(lid, v, (0.0, 0.0, 0.1 * abs(x)))
    app.set_morph_weight(50, lid)
    app.update_viewport(0.0)
    side = _hide_half(app)
    x = -side * 2
    _knife(app, (x, 1), (x, 2), (x - side, 1), (x - side, 2))
    app.update_viewport(0.0)
    rm = app.viewport.surface_render_mesh
    assert rm is not None and rm.mesh is app.morph.provider.surface_mesh
    assert _dead_faces(rm) == _hidden_faces(app)
    _assert_half_hidden(app, side)
