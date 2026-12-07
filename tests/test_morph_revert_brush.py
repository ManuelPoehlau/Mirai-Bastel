"""The Revert brush (Brush Mode, Manu 2026-12-06, key B `PROVISIONAL`): on a morph target's editing view the stroke takes the
points under it back to the base shape, along the stroke, with the Soft field around the hit; one Undo step on the target's
layer; the mask protects; refused on the base. Headless."""

from __future__ import annotations

import tests._bootstrap  # noqa: F401

from core import SelectionMode
from mirai import morph_targets
from tests.brush_support import UNDO, key, open_mode, set_radius, stroke
from tests.test_application_delete_dissolve import _app, _grid_vertex, _select
from tests.test_application_smooth_stroke import N, ON_PATH, OFF_PATH, _path
from tests.test_morph_multi import CTRL_N, TAB

B = key("b")


def _setup():
    """10x10 grid, one target that lifts every interior point of the rows 5 and 2 by 0.3; its editing view open, Brush Mode on it."""
    app = _app(N)
    assert app.key_press(CTRL_N), app.status_message
    mesh = app.scene.mesh
    lid = morph_targets.morph_target_ids(mesh)[0]
    for row in (ON_PATH, OFF_PATH):
        for col in range(1, N):
            mesh.set_layer_value(lid, _grid_vertex(app, row, col), (0.0, 0.0, 0.3))
    app.viewport.on_topology_changed()
    _select(app, SelectionMode.VERTEX, {_grid_vertex(app, 0, 0)})
    assert app.key_press(TAB), app.status_message
    open_mode(app)
    set_radius(app, "revert", 10)
    return app, mesh, lid


def _offset_z(mesh, lid, app, row):
    return [mesh.layer_value(lid, _grid_vertex(app, row, col))[2] for col in range(1, N)]


def test_the_revert_brush_has_its_key_and_is_a_hold_command():
    app, mesh, lid = _setup()
    assert app.key_press(B) is True and app.brush_editing == "revert"


def test_a_stroke_takes_the_points_under_it_back_to_the_base_in_one_undo_step():
    app, mesh, lid = _setup()
    before = _offset_z(mesh, lid, app, ON_PATH), _offset_z(mesh, lid, app, OFF_PATH)
    steps = len(app.history)
    stroke(app, B, _path(app))
    assert len(app.history) == steps + 1
    on, off = _offset_z(mesh, lid, app, ON_PATH), _offset_z(mesh, lid, app, OFF_PATH)
    assert all(a < b for a, b in zip(on[2:-2], before[0][2:-2]))  # along the stroke: shrunk ...
    assert all(0.0 <= a <= 0.3 for a in on)  # ... never grown or flipped
    assert off == before[1]  # three units away: untouched
    assert app.key_press(UNDO)
    assert _offset_z(mesh, lid, app, ON_PATH) == before[0]


def test_the_mask_protects_points_from_the_revert_brush():
    app, mesh, lid = _setup()
    masked = [_grid_vertex(app, ON_PATH, col) for col in (4, 5)]
    app._mask.set(masked)
    before = {v: tuple(mesh.layer_value(lid, v)) for v in masked}
    stroke(app, B, _path(app))
    assert {v: tuple(mesh.layer_value(lid, v)) for v in masked} == before


def test_the_brush_is_refused_on_the_base():
    app = _app(N)
    assert app.key_press(CTRL_N)
    open_mode(app)
    app.key_press(B)
    steps = len(app.history)
    stroke(app, B, _path(app))
    assert len(app.history) == steps and "editing view" in app.status_message
