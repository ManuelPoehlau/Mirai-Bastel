"""The Smooth / Relax brushes of the Brush Mode (Brush research 2026-11-18 §6-§7, Manu 2026-11-23; Manu 2026-11-29: no mouse
button during a stroke): in the mode a held S / R and the mouse motion dab Smooth / Relax at the surface under the cursor,
one History entry per key hold, Esc rolls the running stroke back and latches the key.

A tap (no travel) does nothing, the first dab sits where the key went down, Undo / Redo wait for the key, the viewport LMB is
inert, Alt never orbits the stroke. The radius is the brush's own (the Soft radius is not read). Symmetry: pairs stay exact;
a shown morph mix smooths the base (2026-11-25).
"""

from __future__ import annotations

import pytest

import tests._bootstrap  # noqa: F401
from core import SelectionMode
from mirai.interaction.input import Input
from mirai.symmetry import mirror_position, vertex_correspondence
from tests.brush_support import ALT_B, ESC, R, REDO, S, UNDO, drive, hold, open_mode, release, set_radius, stroke
from tests.mesh_invariants import assert_mesh_invariants
from tests.test_application_delete_dissolve import _app, _grid_vertex, _select
from tests.test_symmetric_ops import assert_clean, make_app

LMB, ALT_LMB = Input("mouse", "LEFT", frozenset()), Input("mouse", "LEFT", frozenset({"alt"}))
N = 10
ON_PATH, OFF_PATH = 5, 2  # grid rows: the stroke runs along row 5; row 2 is three units away


def _bumpy_app(mode: bool = True):
    """10×10 grid, every interior point of rows 5 and 2 lifted by ±0.3 (alternating); the mode is open, the radius 10 %."""
    app = _app(N)
    mesh = app.scene.mesh
    for row in (ON_PATH, OFF_PATH):
        for col in range(1, N):
            v = _grid_vertex(app, row, col)
            mesh.set_vertex_position(v, (float(col), float(row), 0.3 if col % 2 else -0.3))
    app.viewport.on_topology_changed()
    if mode:
        open_mode(app)
    set_radius(app, "smooth", 10)
    set_radius(app, "relax", 10)
    return app


def _screen(app, point):
    return app._objects.edit_camera.project_to_screen(tuple(point), *app._services.viewport_size)


def _row_z(app, row):
    mesh = app.scene.mesh
    return [mesh.vertex_position(_grid_vertex(app, row, col))[2] for col in range(1, N)]


def _path(app, row=ON_PATH, cols=(2, 8), steps=24):
    mesh = app.scene.mesh
    a = _screen(app, mesh.vertex_position(_grid_vertex(app, row, cols[0]))[:2] + (0.0,))
    b = _screen(app, mesh.vertex_position(_grid_vertex(app, row, cols[1]))[:2] + (0.0,))
    return [(a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps) for i in range(steps + 1)]


def test_a_stroke_smooths_along_its_way_and_is_one_undo_entry():
    app = _bumpy_app()
    mesh = app.scene.mesh
    off_before = _row_z(app, OFF_PATH)
    on_before = _row_z(app, ON_PATH)
    selection = app._services.selection_snapshot()
    before = mesh.export_state()
    stroke(app, S, _path(app))
    on_after = _row_z(app, ON_PATH)
    assert sum(abs(z) for z in on_after[1:8]) < 0.5 * sum(abs(z) for z in on_before[1:8])
    assert _row_z(app, OFF_PATH) == off_before  # out of the radius: untouched, bit for bit
    assert len(app.history) == 1 and app.history._undo_stack[-1].description == "Smooth stroke"
    assert app._services.selection_snapshot() == selection
    assert app._gesture is None and app.brush_mode_open and not app.brush_held
    assert_mesh_invariants(mesh)
    after = mesh.export_state()
    app.key_press(UNDO)
    assert mesh.export_state() == before
    app.key_press(REDO)
    assert mesh.export_state() == after


def test_relax_is_its_own_brush_on_r():
    app = _bumpy_app()
    stroke(app, R, _path(app))
    assert [c.description for c in app.history._undo_stack] == ["Relax stroke"]
    assert app.brush_editing == "relax"


def test_the_first_dab_sits_where_the_key_went_down_and_none_behind_the_start():
    app = _bumpy_app()
    path = _path(app)
    stroke(app, S, path[8:])  # starts mid-row: the points before the start stay
    z = _row_z(app, ON_PATH)
    assert z[0] == 0.3 and z[1] == -0.3  # columns 1-2 are out of the radius of the start at column ~4
    assert abs(z[4]) < 0.3  # column 5 is under the path


def test_two_key_holds_are_two_entries_and_undo_waits_for_the_key():
    app = _bumpy_app()
    path = _path(app)
    hold(app, S, path[0])
    drive(app, path[:12])
    before = len(app.history)
    assert app.key_press(UNDO) is False  # refused while a brush key is held
    assert app.key_press(R) is True  # a second brush key is refused too (nothing starts)
    assert app.history is not None and len(app.history) == before
    release(app, S)
    assert len(app.history) == 1
    stroke(app, S, path[12:])
    assert [c.description for c in app.history._undo_stack] == ["Smooth stroke", "Smooth stroke"]
    mesh = app.scene.mesh
    after_two = mesh.export_state()
    assert app.key_press(UNDO) is True  # between strokes Undo runs
    assert mesh.export_state() != after_two and len(app.history) == 1


def test_a_tap_without_travel_does_nothing_and_leaves_the_selection():
    app = _bumpy_app()
    mesh = app.scene.mesh
    corner = _grid_vertex(app, 1, 1)
    _select(app, SelectionMode.VERTEX, {corner})
    selection = app._services.selection_snapshot()
    target = _grid_vertex(app, ON_PATH, 5)
    before = mesh.export_state()
    point = _screen(app, mesh.vertex_position(target)[:2] + (0.0,))
    hold(app, S, point)
    app.pointer_motion(point[0] + 1.0, point[1], 1.0, 0.0)  # less than one spacing
    release(app, S)
    assert mesh.export_state() == before and len(app.history) == 0
    assert app._services.selection_snapshot() == selection


def test_esc_rolls_the_running_stroke_back_exactly_and_latches_the_key():
    app = _bumpy_app()
    mesh = app.scene.mesh
    before = mesh.export_state()
    path = _path(app)
    hold(app, S, path[0])
    drive(app, path[:14])
    assert mesh.export_state() != before
    assert app.key_press(ESC) is True
    assert mesh.export_state() == before
    assert app.brush_mode_open  # Esc during a stroke does not leave the mode
    drive(app, path[13:])  # the pointer goes on: nothing is drawn (latched)
    assert app.key_press(S) is True  # the OS repeat of the held key starts nothing
    drive(app, list(reversed(path)))
    assert mesh.export_state() == before
    release(app, S)
    assert mesh.export_state() == before and len(app.history) == 0
    stroke(app, S, path)  # the latch is gone with the release
    assert len(app.history) == 1


def test_esc_with_no_key_down_leaves_the_mode():
    app = _bumpy_app()
    assert app.key_press(ESC) is True
    assert not app.brush_mode_open and app.interaction_owner is None


def test_the_viewport_buttons_are_inert_but_the_camera_chord_stays():
    app = _bumpy_app()
    mesh = app.scene.mesh
    before = mesh.export_state()
    selection = app._services.selection_snapshot()
    path = _path(app)
    app.pointer_press(LMB, *path[0])  # a click and a drag with the plain LMB: no select, no box, no stroke
    for (px, py), (qx, qy) in zip(path, path[1:]):
        app.pointer_drag(qx - px, qy - py, qx, qy)
    app.pointer_release("LEFT", *path[-1])
    assert mesh.export_state() == before and len(app.history) == 0
    assert app._services.selection_snapshot() == selection and app.selection_box is None
    yaw = app.camera.yaw
    app.set_alt_held(True)
    app.pointer_press(ALT_LMB, *path[0])
    app.pointer_drag(30.0, 0.0, path[0][0] + 30.0, path[0][1])
    app.pointer_release("LEFT", path[0][0] + 30.0, path[0][1])
    app.set_alt_held(False)
    assert app.camera.yaw != yaw  # Alt+LMB still orbits


def test_alt_held_during_a_stroke_does_not_orbit_or_navigate():
    app = _bumpy_app()
    path = _path(app)
    camera = (app.camera.yaw, app.camera.pitch, app.camera.distance)
    app.set_alt_held(True)
    stroke(app, S, path)
    app.set_alt_held(False)
    assert (app.camera.yaw, app.camera.pitch, app.camera.distance) == camera
    assert [c.description for c in app.history._undo_stack] == ["Smooth stroke"]


def test_the_pointer_leaving_breaks_the_line_and_a_camera_change_resets_the_last_dab():
    app = _bumpy_app()
    path = _path(app)
    hold(app, S, path[0])
    drive(app, path[:10])
    z = _row_z(app, ON_PATH)
    app.pointer_leave()  # over a panel / outside the window
    app.pointer_motion(*path[20], 0.0, 0.0)  # it comes back far away: no dab across the gap
    assert _row_z(app, ON_PATH) == z
    drive(app, path[20:])  # and the stroke goes on from there
    release(app, S)
    assert _row_z(app, ON_PATH) != z
    assert len(app.history) == 1
    app2 = _bumpy_app()
    hold(app2, S, path[0])
    drive(app2, path[:10])
    z2 = _row_z(app2, ON_PATH)
    app2.camera.yaw += 0.2
    app2._camera_changed()  # (a zoom or an orbit during the hold)
    app2.pointer_motion(*path[20], 0.0, 0.0)
    assert _row_z(app2, ON_PATH) == z2
    release(app2, S)


def test_losing_the_focus_commits_what_is_drawn():
    app = _bumpy_app()
    path = _path(app)
    hold(app, S, path[0])
    drive(app, path[:14])
    app.focus_lost()
    assert len(app.history) == 1 and not app.brush_held
    drive(app, path[14:])
    assert len(app.history) == 1
    release(app, S)  # the release that never came, if it does come late: harmless
    assert len(app.history) == 1


def test_alt_b_and_the_chip_toggle_the_mode_and_the_wheel_edits_the_active_brush():
    app = _bumpy_app()
    assert app.key_press(ALT_B) is True and not app.brush_mode_open
    assert app.key_press(ALT_B) is True and app.brush_mode_open
    app.set_brush_editing("smooth")
    step = app.brush_settings("smooth").radius_step
    soft_step = app.soft_settings.radius_step
    app.pointer_scroll(Input("wheel", "UP", frozenset({"shift"})))
    assert app.brush_settings("smooth").radius_step == step + 1
    assert app.soft_settings.radius_step == soft_step  # the Soft radius is not touched in the mode
    strength = app.brush_settings("smooth").strength_step
    app.pointer_scroll(Input("wheel", "UP", frozenset({"alt"})))
    assert app.brush_settings("smooth").strength_step == strength + 1
    assert app.brush_settings("relax").strength_step == strength  # per brush
    app.close_brush_mode()
    app.pointer_scroll(Input("wheel", "UP", frozenset({"shift"})))
    assert app.soft_settings.radius_step == soft_step + 1  # outside the mode Shift+wheel is the Soft radius


def test_masked_points_stay():
    app = _bumpy_app()
    mesh = app.scene.mesh
    held = [_grid_vertex(app, ON_PATH, c) for c in (4, 5)]
    app._mask.set(held)
    before = {v: mesh.vertex_position(v) for v in held}
    path = _path(app)
    stroke(app, S, path)
    assert {v: mesh.vertex_position(v) for v in held} == before
    assert len(app.history) == 1


def test_a_dialled_in_morph_target_does_not_refuse_the_stroke():
    """Manu 2026-11-25 (lifts O-5): the stroke smooths the base, picked and drawn on the mix."""
    app = _bumpy_app(mode=False)
    mesh = app.scene.mesh
    lid = app.create_morph_target("Smile")
    assert lid is not None, app.status_message
    assert app.set_morph_weight(40, lid), app.status_message
    open_mode(app)
    entries = len(app.history)
    before = _row_z(app, ON_PATH)
    path = _path(app)
    stroke(app, S, path)
    assert "dialled in" not in app.status_message
    assert len(app.history) == entries + 1
    assert _row_z(app, ON_PATH) != before
    assert_mesh_invariants(mesh)


def test_symmetric_stroke_keeps_the_pairs_exact():
    app = make_app("head_basemesh")
    open_mode(app)
    mesh = app.scene.mesh
    camera = app._objects.edit_camera
    width, height = app._services.viewport_size
    centre = (width / 2.0, height / 2.0)
    face = app._services.pick_face(*centre)
    assert face is not None
    path = [(centre[0] - 60.0 + 5.0 * i, centre[1] + 2.0 * i) for i in range(25)]
    stroke(app, S, path)
    assert len(app.history) == 1, app.status_message
    definition = mesh.symmetry_definition
    for vid, corr in vertex_correspondence(mesh).items():
        if corr.partner is not None and corr.partner != vid:
            expected = mirror_position(mesh.vertex_position(corr.partner), definition.plane_point,
                                       definition.plane_normal)
            assert mesh.vertex_position(vid) == pytest.approx(expected, abs=1e-12)
    assert_clean(mesh)
    assert camera is app._objects.edit_camera
