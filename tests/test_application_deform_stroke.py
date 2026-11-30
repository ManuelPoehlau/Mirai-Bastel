"""The Inflate / Pinch brushes of the Brush Mode (Brush research 2026-11-18 §9 phase 3, Manu 2026-11-29; no mouse button during a
stroke): in the mode a held I / P and the mouse motion dab at the surface under the cursor; Ctrl turns it around (Deflate /
Spread), also mid-stroke, also as the chord Ctrl+I / Ctrl+P.

Inflate: along the vertex normals. Pinch: towards the *line of the stroke* (surface-aware direction, no topology), not
towards each dab's centre; reversing a stroke, or feeding it with fewer / more pointer events, gives practically the
same result. A tap (no travel) does nothing. One History entry per key hold; a shown morph mix writes to the base
points of the face found on the drawn surface. Pure parts: `StrokeDirection` on spheres, `plan_pinch_line`.
"""

from __future__ import annotations

import math

import pytest

import tests._bootstrap  # noqa: F401
from core import PointLayerInfo, SelectionMode
from mirai.symmetry import mirror_position, vertex_correspondence
from mirai.topology.inflate_pinch import plan_pinch_line
from mirai.topology.smooth_stroke import StrokeDirection, transport
from tests.mesh_invariants import assert_mesh_invariants
from tests.brush_support import CTRL_I, CTRL_P, ESC, I, P, REDO, UNDO, drive, hold, open_mode, release, set_radius, stroke
from tests.test_application_delete_dissolve import _app, _grid_vertex, _select
from tests.test_application_smooth_stroke import _path, _screen
from tests.test_inflate_pinch import as_mesh, field, near, norm
from tests.test_surface_slide_plan import head
from tests.test_symmetric_ops import assert_clean, make_app
from tests.surface_slide_fixtures import cube_sphere

N = 10
ROW = 5
INFLATE, PINCH = I, P


def _flat_app(percent: int = 26):
    app = _app(N)
    mesh = app.scene.mesh
    app.ids = {(r, c): _grid_vertex(app, r, c) for r in range(N) for c in range(N)}  # the points move: keep their ids
    open_mode(app)
    set_radius(app, "inflate", percent)
    set_radius(app, "pinch", percent)
    return app


def _z(app, row, col):
    return app.scene.mesh.vertex_position(app.ids[(row, col)])[2]


def _xy(app, row, col):
    return app.scene.mesh.vertex_position(app.ids[(row, col)])[:2]


def _resample(points, steps):
    (ax, ay), (bx, by) = points[0], points[-1]
    return [(ax + (bx - ax) * i / steps, ay + (by - ay) * i / steps) for i in range(steps + 1)]


# --- Inflate ----------------------------------------------------------------------------------------------------


def test_inflate_stroke_lifts_along_the_way_not_off_it_and_is_one_undo_entry():
    app = _flat_app()
    mesh = app.scene.mesh
    off = [_z(app, 2, c) for c in range(1, N)]
    selection = app._services.selection_snapshot()
    before = mesh.export_state()
    stroke(app, INFLATE, _path(app))
    on = [_z(app, ROW, c) for c in range(3, 8)]
    sign = math.copysign(1.0, on[0])
    assert all(z * sign > 0.0 for z in on)
    assert [_z(app, 2, c) for c in range(1, N)] == off  # out of the radius: untouched, bit for bit
    assert [c.description for c in app.history._undo_stack] == ["Inflate stroke"]
    assert app._services.selection_snapshot() == selection and app._gesture is None
    assert_mesh_invariants(mesh)
    after = mesh.export_state()
    app.key_press(UNDO)
    assert mesh.export_state() == before
    app.key_press(REDO)
    assert mesh.export_state() == after


def test_ctrl_deflates():
    plain, flipped = _flat_app(), _flat_app()
    stroke(plain, INFLATE, _path(plain))
    flipped.set_ctrl_held(True)
    stroke(flipped, INFLATE, _path(flipped))
    for c in range(3, 8):
        assert _z(plain, ROW, c) > 0.0 > _z(flipped, ROW, c) or _z(plain, ROW, c) < 0.0 < _z(flipped, ROW, c)
        assert abs(_z(flipped, ROW, c)) == pytest.approx(abs(_z(plain, ROW, c)), rel=0.3)  # normals follow the bump


def test_ctrl_mid_stroke_turns_it_around_from_there_on():
    app = _flat_app()
    path = _path(app, steps=48)
    hold(app, INFLATE, path[0])
    drive(app, path[:25])
    app.set_ctrl_held(True)
    drive(app, path[24:])
    release(app, INFLATE)
    first, second = _z(app, ROW, 3), _z(app, ROW, 7)
    assert first * second < 0.0 and abs(first) > 1e-3 and abs(second) > 1e-3
    assert len(app.history) == 1


def test_a_tap_does_nothing_and_keeps_the_selection():
    app = _flat_app()
    corner = _grid_vertex(app, 1, 1)
    _select(app, SelectionMode.VERTEX, {corner})
    selection = app._services.selection_snapshot()
    before = app.scene.mesh.export_state()
    point = _screen(app, (5.0, 5.0, 0.0))
    for brush in (INFLATE, PINCH):
        hold(app, brush, point)
        app.pointer_motion(point[0] + 1.0, point[1], 1.0, 0.0)  # less than one spacing
        release(app, brush)
    assert app.scene.mesh.export_state() == before and len(app.history) == 0
    assert app._services.selection_snapshot() == selection


def test_ctrl_i_starts_the_inverted_inflate_like_the_held_ctrl():
    plain, held, chord = _flat_app(), _flat_app(), _flat_app()
    stroke(plain, INFLATE, _path(plain))
    held.set_ctrl_held(True)
    stroke(held, INFLATE, _path(held))
    chord.set_ctrl_held(True)
    stroke(chord, CTRL_I, _path(chord))
    assert _z(chord, ROW, 5) == _z(held, ROW, 5)
    assert _z(plain, ROW, 5) * _z(chord, ROW, 5) < 0.0
    assert [c.description for c in chord.history._undo_stack] == ["Inflate stroke"]


def test_esc_rolls_a_running_inflate_stroke_back_exactly():
    app = _flat_app()
    mesh = app.scene.mesh
    before = mesh.export_state()
    path = _path(app)
    hold(app, INFLATE, path[0])
    drive(app, path)
    assert mesh.export_state() != before
    assert app.key_press(ESC) is True
    assert mesh.export_state() == before
    drive(app, list(reversed(path)))  # latched: the pointer moves on, nothing is drawn
    assert app.key_press(INFLATE) is True  # the repeat of the held key starts nothing
    drive(app, path)
    release(app, INFLATE)
    assert mesh.export_state() == before and len(app.history) == 0


def test_the_key_up_commits_at_once_and_later_motion_draws_nothing():
    app = _flat_app()
    path = _path(app, steps=48)
    hold(app, PINCH, path[0])
    drive(app, path[:25])
    release(app, PINCH)
    assert [c.description for c in app.history._undo_stack] == ["Pinch stroke"]
    state = app.scene.mesh.export_state()
    drive(app, path[24:])
    assert app.scene.mesh.export_state() == state and len(app.history) == 1


def test_masked_points_stay():
    app = _flat_app()
    mesh = app.scene.mesh
    held = [_grid_vertex(app, ROW, c) for c in (4, 5)]
    app._mask.set(held)
    stroke(app, INFLATE, _path(app))
    assert [mesh.vertex_position(v) for v in held] == [(4.0, 5.0, 0.0), (5.0, 5.0, 0.0)]
    assert [c.description for c in app.history._undo_stack] == ["Inflate stroke"]


# --- Pinch ------------------------------------------------------------------------------------------------------


def _pinch_run(path, ctrl=False, passes=1, percent=26):
    app = _flat_app(percent)
    app.set_ctrl_held(ctrl)
    for _ in range(passes):
        stroke(app, PINCH, path(app))
    return app


def test_pinch_stroke_pulls_towards_the_line_and_never_along_it():
    app = _pinch_run(lambda a: _path(a, cols=(1, 9)))
    moved = False
    for row in (4, 6):
        for col in range(3, 8):
            x, y = _xy(app, row, col)
            assert x == pytest.approx(float(col), abs=1e-9)  # nothing slides along the stroke
            assert abs(y - ROW) < 1.0 - 1e-3
            moved = True
            assert _z(app, row, col) == 0.0  # tangential on a flat surface
    assert moved
    for col in range(1, N):
        assert _xy(app, ROW, col) == pytest.approx((float(col), float(ROW)), abs=1e-9)  # on the line: stays
    assert [c.description for c in app.history._undo_stack] == ["Pinch stroke"]
    assert_mesh_invariants(app.scene.mesh)


def _long_pinch(path, steps):
    """A 30 x 30 grid, Soft radius 10 % (about two cells, ~25 dabs along the stroke), stroke along row 15."""
    app = _app(30)
    mesh = app.scene.mesh
    open_mode(app)
    set_radius(app, "pinch", 10)
    ids = {(r, c): _grid_vertex(app, r, c) for r in range(30) for c in range(30)}
    points = _path(app, row=15, cols=(3, 27), steps=48)
    points = path(points)
    stroke(app, PINCH, _resample(points, steps) if steps else points)
    for c in range(8, 23):  # nothing slides along the stroke, whatever the dabs
        assert mesh.vertex_position(ids[(14, c)])[0] == pytest.approx(float(c), abs=1e-9)
    return [1.0 - abs(mesh.vertex_position(ids[(14, c)])[1] - 15.0) for c in range(8, 23)], mesh, ids


def test_pinch_stroke_is_the_same_both_ways_and_whatever_the_event_rate():
    """Whole dabs are the only granularity: a stroke of ~25 dabs changes by one end dab (a few percent), the shape does
    not change (7 events or 200 for the same path; a whole stroke in one or two events is cut by the 24-dabs-per-event
    limit, as for Smooth), and the pull is flat along the stroke (no clumps at the dabs)."""
    forward, _, _ = _long_pinch(lambda p: p, 0)
    runs = {
        "backward": _long_pinch(lambda p: list(reversed(p)), 0)[0],
        "slow": _long_pinch(lambda p: p, 200)[0],
        "fast": _long_pinch(lambda p: p, 7)[0],
    }
    assert all(0.1 < v < 0.9 for v in forward)
    # Flat along the stroke up to the cell-scale ripple of face seeds (the same as a Smooth stroke has); no clumps.
    assert max(forward) / min(forward) < 1.6
    mean = lambda values: sum(values) / len(values)
    for name, values in runs.items():
        assert mean(values) / mean(forward) == pytest.approx(1.0, abs=0.1), name


def test_pinch_repeated_passes_converge_on_the_line_without_crossing_it():
    ys = []
    for passes in (1, 2, 4):
        app = _pinch_run(lambda a: _path(a, cols=(1, 9)), passes=passes)
        ys.append(_xy(app, 4, 5)[1])
    assert 4.0 < ys[0] < ys[1] < ys[2] < ROW
    assert len(app.history) == 4  # one entry per stroke (pass)


def test_pinch_ctrl_spreads_and_mid_stroke_ctrl_turns_it():
    app = _pinch_run(lambda a: _path(a, cols=(1, 9)), ctrl=True)
    assert _xy(app, 4, 5)[1] < 4.0  # pushed away from the line
    app = _flat_app()
    path = _path(app, cols=(1, 9), steps=48)
    hold(app, PINCH, path[0])
    drive(app, path[:25])
    app.set_ctrl_held(True)
    drive(app, path[24:])
    release(app, PINCH)
    assert _xy(app, 4, 3)[1] > 4.0 and _xy(app, 4, 7)[1] < 4.0
    assert len(app.history) == 1


def test_pinch_ctrl_chord_spreads_like_the_held_ctrl():
    held, chord = _flat_app(), _flat_app()
    held.set_ctrl_held(True)
    stroke(held, PINCH, _path(held, cols=(1, 9)))
    chord.set_ctrl_held(True)
    stroke(chord, CTRL_P, _path(chord, cols=(1, 9)))
    assert _xy(held, 4, 5) == _xy(chord, 4, 5) and _xy(chord, 4, 5)[1] < 4.0


# --- a shown morph mix: the writes go to the base points of the face found on the drawn surface --------------------


def _mixed_app(offset):
    app = _flat_app()
    mesh = app.scene.mesh
    lid = mesh.add_point_layer(PointLayerInfo("Shift"))
    for v in mesh.all_vertex_ids():
        mesh.set_layer_value(lid, v, offset)
    assert app.set_morph_weight(100, lid), app.status_message
    return app, mesh, lid


def test_an_inflate_stroke_on_a_shown_mix_writes_to_the_faces_base_points():
    app, mesh, lid = _mixed_app((1.0, 0.0, 0.0))  # drawn: every point one unit to the right
    layer_before = dict(mesh.layer_items(lid))
    path = [_screen(app, (5.5, 5.5 + 0.1 * i, 0.0)) for i in range(9)]  # a short stroke from the drawn face over base columns 4-5
    stroke(app, INFLATE, path)
    assert abs(_z(app, 5, 4)) > abs(_z(app, 5, 6)) > 0.0  # base columns 4-5 are the seeds, not the base point at x = 5.5
    assert dict(mesh.layer_items(lid)) == layer_before  # the layer is not touched (POSITION_ONLY)
    assert len(app.history) >= 1


def test_a_pinch_stroke_on_a_shown_mix_pulls_to_the_line_in_base_space():
    app, mesh, lid = _mixed_app((0.0, 1.0, 0.0))  # drawn: one unit up; the drawn row 6 is the base row 5
    path = _path(app, row=ROW + 1, cols=(1, 9))
    path = [(x, y) for x, y in (_screen(app, (1.0 + 8.0 * i / 24, 6.0, 0.0)) for i in range(25))]
    stroke(app, PINCH, path)
    assert _xy(app, 4, 5)[1] > 4.0 + 1e-3 and _xy(app, 6, 5)[1] < 6.0 - 1e-3  # towards base row 5, not row 6
    assert _xy(app, 4, 5)[0] == pytest.approx(5.0, abs=1e-9)


# --- Symmetry, layers ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("key", [INFLATE, PINCH])
def test_symmetric_stroke_keeps_the_pairs_exact(key):
    app = make_app("head_basemesh")
    open_mode(app)
    mesh = app.scene.mesh
    width, height = app._services.viewport_size
    centre = (width / 2.0, height / 2.0)
    assert app._services.pick_face(*centre) is not None
    path = [(centre[0] - 60.0 + 5.0 * i, centre[1] + 2.0 * i) for i in range(25)]
    stroke(app, key, path)
    assert len(app.history) == 1, app.status_message
    definition = mesh.symmetry_definition
    for vid, corr in vertex_correspondence(mesh).items():
        if corr.partner is not None and corr.partner != vid:
            expected = mirror_position(mesh.vertex_position(corr.partner), definition.plane_point,
                                       definition.plane_normal)
            assert mesh.vertex_position(vid) == pytest.approx(expected, abs=1e-12)
    assert_clean(mesh)


# --- the pure parts -----------------------------------------------------------------------------------------------


def _sphere_path(radius, tilt, n, arc=1.2):
    """Points on a unit-sphere circle of angular `radius` around the pole tilted by `tilt` (a curved stroke)."""
    pts = []
    for i in range(n + 1):
        a = -arc / 2 + arc * i / n
        p = (math.sin(radius) * math.cos(a), math.cos(radius), math.sin(radius) * math.sin(a))
        pts.append((p[0], p[1] * math.cos(tilt) - p[2] * math.sin(tilt), p[1] * math.sin(tilt) + p[2] * math.cos(tilt)))
    return pts


def _walk(points, length=0.15):
    tracker = StrokeDirection(length)
    return [tracker.advance(p, p) for p in points]  # a unit sphere: the normal is the point


@pytest.mark.parametrize("radius, closeness", [(0.4, 0.9), (1.0, 0.97), (1.5, 0.97)])
def test_stroke_direction_stays_on_the_surface_and_matches_the_circle(radius, closeness):
    """The smoothing length (here 0.15) lags a circle whose own radius (0.4 -> 0.37) is close to the brush's."""
    points = _sphere_path(radius, 0.3, 60)
    tangents = _walk(points)
    for p, t in list(zip(points, tangents))[5:]:
        assert abs(sum(a * b for a, b in zip(p, t))) < 1e-9  # tangent to the sphere
        assert norm(t) == pytest.approx(1.0, abs=1e-9)
    # the circle's own tangent at the last point: the smoothed direction lags a little but is close
    last, prev = points[-1], points[-2]
    exact = tuple(b - a for a, b in zip(prev, last))
    exact = tuple(c / norm(exact) for c in exact)
    assert sum(a * b for a, b in zip(tangents[-1], exact)) > closeness


@pytest.mark.parametrize("n", [20, 60, 180])
def test_stroke_direction_is_independent_of_the_sample_count_and_of_the_travel_direction(n):
    points = _sphere_path(1.0, 0.0, n)
    reference = _walk(_sphere_path(1.0, 0.0, 400))[-1]
    forward = _walk(points)[-1]
    assert sum(a * b for a, b in zip(forward, reference)) > 0.995
    # the same path walked the other way ends on the opposite direction (the line has no sense)
    there = _walk(_sphere_path(1.0, 0.0, 400))
    back = _walk(list(reversed(_sphere_path(1.0, 0.0, 400))))
    assert sum(a * b for a, b in zip(there[200], back[200])) < -0.97  # the midpoint: the same line, the other sense


def test_stroke_direction_over_a_sharp_turn_of_the_surface_does_not_collapse():
    """A path over a cube edge: the normal turns 90 degrees between two hits; the transported direction stays unit,
    tangent to each face, and follows the travel across the edge."""
    tracker = StrokeDirection(0.5)
    top, side = (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)
    tracker.advance((-0.4, 0.0, 1.0), top)
    t1 = tracker.advance((-0.1, 0.0, 1.0), top)
    t2 = tracker.advance((1.0, 0.0, 0.8), side)
    assert t1 == pytest.approx((1.0, 0.0, 0.0), abs=1e-9)
    assert norm(t2) == pytest.approx(1.0, abs=1e-9) and abs(t2[0]) < 1e-9 and t2[2] < 0.0  # down the side face
    assert transport((1.0, 0.0, 0.0), top, side) == pytest.approx((0.0, 0.0, -1.0), abs=1e-9)


def test_pinch_line_on_a_sphere_is_tangential_and_perpendicular_to_the_stroke():
    mesh = as_mesh(cube_sphere(12))
    seed = near(mesh, (0.0, 1.0, 0.0))
    centre = mesh.vertex_position(seed)
    tangent = (1.0, 0.0, 0.0)
    weights = field(mesh, [seed], 0.8)
    plan = plan_pinch_line(mesh, [seed], centre, tangent, weights=weights)
    reverse = plan_pinch_line(mesh, [seed], centre, (-1.0, 0.0, 0.0), weights=weights)
    assert reverse.offsets == plan.offsets  # the line has no direction
    out = plan.positions(0.5)
    checked = 0
    for v, q in out.items():
        p = mesh.vertex_position(v)
        d = tuple(b - a for a, b in zip(p, q))
        if norm(d) < 1e-9:
            continue
        checked += 1
        assert abs(sum(a * b for a, b in zip(d, p))) / (norm(d) * norm(p)) < 0.15  # along the surface
        assert abs(d[0]) < 0.25 * norm(d)  # not along the stroke direction (x), up to the sphere's curvature
        assert abs(q[2] - centre[2]) <= abs(p[2] - centre[2]) + 1e-9  # towards the line z = centre z
    assert checked > 10
