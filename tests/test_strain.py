"""The stretch / compression measure and its heat (docs/research/ANATOMICAL_FACE_ANIMATION_2026-12-30.md §17).
Headless: `pytest tests/test_strain.py -q`."""

import _bootstrap  # noqa: F401
import numpy as np
import pytest

from core import Mesh
from mirai import strain
from mirai.soft_selection.gl_shading import GLSoftShadingOverlay

N = 5


def grid(n=N):
    """A flat (n+1)² vertex grid of unit squares, two triangles each."""
    V = np.array([(x, y, 0.0) for y in range(n + 1) for x in range(n + 1)], dtype=float)
    q = [(y * (n + 1) + x, y * (n + 1) + x + 1, (y + 1) * (n + 1) + x + 1, (y + 1) * (n + 1) + x)
         for y in range(n) for x in range(n)]
    return V, np.array([t for a, b, c, d in q for t in ((a, b, c), (a, c, d))])


def rotation(axis, degrees):
    k = np.asarray(axis, dtype=float) / np.linalg.norm(axis)
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    r = np.radians(degrees)
    return np.eye(3) + np.sin(r) * K + (1 - np.cos(r)) * K @ K


def bumpy():
    V, T = grid()
    V[:, 2] = 0.4 * np.sin(V[:, 0]) * np.cos(1.3 * V[:, 1])
    return V, T


def grid_mesh(n=2):
    V, _ = grid(n)
    mesh = Mesh()
    ids = [mesh.add_vertex(tuple(p)) for p in V]
    for y in range(n):
        for x in range(n):
            a = y * (n + 1) + x
            mesh.add_face([ids[a], ids[a + 1], ids[a + n + 2], ids[a + n + 1]])
    return mesh, ids


# -- the measure -----------------------------------------------------------------------------------------------------


def test_no_deformation_reads_zero_everywhere():
    V, T = bumpy()
    high, low = strain.Reference(V, T).measure(V)
    assert np.abs(high).max() < 1e-7 and np.abs(low).max() < 1e-7


def test_uniform_stretch_along_one_axis():
    V, T = grid()
    high, low = strain.Reference(V, T).measure(V * (1.4, 1.0, 1.0))
    assert np.allclose(high, 0.4) and np.allclose(low, 0.0)
    assert np.allclose(strain.stronger(high, low), 0.4)


def test_uniform_compression_along_one_axis():
    V, T = grid()
    high, low = strain.Reference(V, T).measure(V * (1.0, 0.6, 1.0))
    assert np.allclose(high, 0.0) and np.allclose(low, -0.4)
    assert np.allclose(strain.stronger(high, low), -0.4)


def test_the_measure_does_not_depend_on_the_direction_of_the_edges():
    """Stretched along 37 degrees: no edge of the grid runs that way, the principal stretch still says 40 %."""
    V, T = grid()
    R = rotation((0, 0, 1), 37)
    X = (V @ R * (1.4, 1.0, 1.0)) @ R.T
    high, low = strain.Reference(V, T).measure(X)
    assert np.allclose(high, 0.4) and np.allclose(low, 0.0, atol=1e-9)


def test_stretch_with_cross_compression_is_not_averaged_away():
    V, T = grid()
    high, low = strain.Reference(V, T).measure(V * (1.35, 0.65, 1.0))
    assert np.allclose(high, 0.35) and np.allclose(low, -0.35)


def test_a_rigid_motion_is_no_strain():
    V, T = bumpy()
    X = V @ rotation((1, 2, -0.5), 71).T + (12.0, -3.0, 40.0)
    high, low = strain.Reference(V, T).measure(X)
    assert np.abs(high).max() < 1e-6 and np.abs(low).max() < 1e-6


def test_only_the_deformed_part_reads():
    V, T = grid()
    X = V.copy()
    X[V[:, 0] >= 4, 0] += 0.5  # the column between x = 3 and 4 grows by half
    high, _ = strain.Reference(V, T).measure(X)
    assert np.allclose(high[V[:, 0] < 3], 0.0)
    assert high[V[:, 0] == 3].min() > 0.1 and high[V[:, 0] == 4].min() > 0.1


@pytest.mark.parametrize("broken", ["point", "line", "needle"])
def test_a_degenerate_reference_triangle_carries_no_value(broken):
    V, T = grid(1)
    corner = {"point": V[0], "line": V[0] + (2.0, 0.0, 0.0), "needle": V[0] + (0.5, 1e-5, 0.0)}[broken]
    V2, T2 = np.vstack([V, corner]), np.vstack([T, (0, 1, 4)])
    ref = strain.Reference(V2, T2)
    assert ref.usable.tolist() == [True, True, False]
    high, low = ref.measure(V2 * (1.2, 1.0, 1.0) + np.array([[0, 0, 0]] * 4 + [[0, 3, 0]]))
    assert np.allclose(high[:4], 0.2) and np.allclose(low[:4], 0.0)  # the broken neighbour does not spoil them
    assert np.isnan(high[4]) and np.isnan(low[4])


def test_a_missing_reference_and_a_broken_current_point_give_no_value():
    V, T = grid()
    R = V.copy()
    R[0] = np.nan
    high, _ = strain.Reference(R, T).measure(V)
    assert np.isnan(high[0]) and np.allclose(high[2:], 0.0)
    X = V.copy()
    X[0] = np.inf
    high, low = strain.Reference(V, T).measure(X)
    assert np.isnan(high[0]) and np.isnan(low[0]) and np.allclose(high[2:], 0.0, atol=1e-7)


def test_a_mesh_without_triangles():
    high, low = strain.Reference(np.zeros((3, 3)), np.zeros((0, 3), int)).measure(np.zeros((3, 3)))
    assert np.isnan(high).all() and np.isnan(low).all()


# -- the colours -----------------------------------------------------------------------------------------------------


def test_the_colour_scale():
    c = strain.colors(np.array([-0.3, -0.1, 0.0, 0.1, 0.3]), 0.3)
    blue, blueish, neutral, orangeish, orange = c[:, :3]
    assert blue[2] > blue[0] + 0.4 and blueish[2] > blueish[0] + 0.1
    assert np.ptp(neutral) < 0.05
    assert orangeish[0] > orangeish[2] + 0.1 and orange[0] > orange[2] + 0.4
    assert np.allclose(c[:, 3], strain.ALPHA)


def test_the_colour_stops_at_the_range_and_follows_it():
    full = strain.colors(np.array([0.3, 5.0, -0.3, -0.9]), 0.3)
    assert np.allclose(full[0], full[1]) and np.allclose(full[2], full[3])
    assert np.allclose(strain.colors(np.array([0.1]), 0.1), full[0])


def test_no_value_is_not_the_neutral_colour():
    none, neutral = strain.colors(np.array([np.nan, 0.0]))
    assert np.allclose(none[:3], strain.NO_VALUE_RGB) and neutral[0] - none[0] > 0.5


def test_the_summary_counts_area_not_vertices():
    high = np.array([0.5] * 10 + [0.0])
    s = strain.Summary(high, np.zeros(11), np.array([0.01] * 10 + [0.9]), 0.3)
    assert s.stretched == pytest.approx(0.1) and s.compressed == 0.0
    assert not strain.Summary(np.array([np.nan]), np.array([np.nan]), np.ones(1), 0.3).measured


# -- the heat and its sink ----------------------------------------------------------------------------------------------


class Cage:
    """The part of `SurfacePositions` the sink reads."""

    def __init__(self, mesh, points):
        self.ids = list(mesh.all_vertex_ids())
        self.points = np.asarray(points, dtype=float)
        self.moved = False

    def table_slots(self, ids):
        row = {v: i for i, v in enumerate(self.ids)}
        return np.array([row[v] for v in ids])

    def position_array(self):
        return self.points

    def watch(self):
        from types import SimpleNamespace as NS
        cage = self

        def take():
            moved, cage.moved = cage.moved, False
            return NS(vertices=moved)
        return NS(peek=lambda: NS(vertices=cage.moved), take=take, close=lambda: None)

    def move(self, points):
        self.points, self.moved = np.asarray(points, dtype=float), True


def shown(mesh, heat, cage=None):
    overlay = GLSoftShadingOverlay()
    overlay.set_cage_source(lambda: cage)
    overlay.set_heat(heat)
    overlay.sync(mesh, None)
    return overlay


def P(mesh):
    return np.array([mesh.vertex_position(v) for v in mesh.all_vertex_ids()])


def test_the_sink_draws_the_strain_of_the_form_it_shows():
    mesh, _ = grid_mesh()
    heat = strain.StrainHeat()
    heat.show(mesh)
    cage = Cage(mesh, P(mesh) * (1.3, 1, 1))
    overlay = shown(mesh, heat, cage)
    positions, colors, tris = overlay.heat_arrays()
    assert np.allclose(positions, cage.points) and len(tris) == 8
    assert np.allclose(colors, strain.colors(np.full(9, 0.3)), atol=1e-4)
    assert not overlay.dirty
    cage.move(P(mesh) * (0.7, 1, 1))
    assert overlay.dirty
    overlay._heat_pending["colors"] = []
    overlay.sync(mesh, None)
    assert np.allclose(overlay.heat_arrays()[1], strain.colors(np.full(9, -0.3)), atol=1e-4)
    assert overlay._heat_pending["colors"] is None  # the new colours go up with the new positions, not a frame later


def test_an_idle_frame_measures_nothing():
    mesh, _ = grid_mesh()
    heat = strain.StrainHeat()
    heat.show(mesh)
    overlay = shown(mesh, heat, Cage(mesh, P(mesh)))
    before = heat.measures
    for _ in range(3):
        heat.show(mesh)
        assert not overlay.dirty
        overlay.sync(mesh, None)
    assert heat.measures == before


def test_the_reference_follows_an_edit_of_the_undeformed_form():
    mesh, ids = grid_mesh()
    heat = strain.StrainHeat()
    heat.show(mesh)
    overlay = shown(mesh, heat)
    assert np.allclose(heat.values(), 0.0)
    mesh.set_vertex_position(ids[4], (1.4, 1.2, 0.0))
    assert overlay.dirty
    overlay.sync(mesh, None)
    assert np.allclose(heat.values(), 0.0, atol=1e-6) and heat.reference_builds == 2


def test_a_captured_form_as_reference_and_back():
    mesh, ids = grid_mesh()
    heat = strain.StrainHeat()
    heat.show(mesh)
    cage = Cage(mesh, P(mesh) * (1.3, 1, 1))
    overlay = shown(mesh, heat, cage)
    heat.capture({v: tuple(p) for v, p in zip(cage.ids, cage.points)})
    assert overlay.dirty
    overlay.sync(mesh, None)
    assert np.allclose(heat.values(), 0.0, atol=1e-6)  # compared with itself
    heat.capture({v: tuple(p) for v, p in zip(cage.ids[1:], cage.points[1:])})  # a corner the capture never knew
    overlay.sync(mesh, None)
    assert np.isnan(heat.values()[0]) and np.isfinite(heat.values()[8])
    heat.capture(None)
    overlay.sync(mesh, None)
    assert np.allclose(heat.values(), 0.3, atol=1e-6)


def test_the_base_mesh_is_the_reference_of_an_open_target():
    base, _ = grid_mesh()
    view, ids = grid_mesh()
    for v in ids:
        x, y, z = view.vertex_position(v)
        view.set_vertex_position(v, (x, 1.25 * y, z))
    heat = strain.StrainHeat()
    heat.show(view, reference_mesh=base)
    shown(view, heat)
    assert np.allclose(heat.high, 0.25, atol=1e-6)


def test_the_range_changes_colours_without_moving_anything():
    mesh, _ = grid_mesh()
    heat = strain.StrainHeat()
    heat.show(mesh)
    overlay = shown(mesh, heat, Cage(mesh, P(mesh) * (1.1, 1, 1)))
    before = overlay.heat_arrays()[1].copy()
    assert heat.set_range(0.1) and not heat.set_range(0.1)
    assert overlay.dirty
    overlay.sync(mesh, None)
    after = overlay.heat_arrays()[1]
    assert np.allclose(after, strain.colors(np.full(9, 0.1), 0.1), atol=1e-4) and not np.allclose(before, after)


def test_hidden_faces_are_not_drawn_and_not_counted_but_still_measured():
    mesh, ids = grid_mesh()
    heat = strain.StrainHeat()
    heat.show(mesh)
    X = P(mesh)
    X[X[:, 0] == 2, 0] = 2.5  # the right column is stretched by half
    overlay = shown(mesh, heat, Cage(mesh, X))
    assert heat.summary().stretched > 0.2
    values = heat.values().copy()
    right = [f for f in mesh.all_face_ids() if any(mesh.vertex_position(v)[0] == 2 for v in mesh.face_vertices(f))]
    heat.show(mesh, right)
    assert overlay.dirty
    overlay.sync(mesh, None)
    assert len(overlay.heat_arrays()[2]) == 4 and np.allclose(heat.values(), values)
    assert heat.summary().stretched < 0.5


def test_a_topology_change_rebuilds():
    mesh, ids = grid_mesh()
    heat = strain.StrainHeat()
    heat.show(mesh)
    overlay = shown(mesh, heat)
    mesh.remove_face(next(iter(mesh.all_face_ids())))
    assert overlay.dirty
    overlay.sync(mesh, None)
    assert len(overlay.heat_arrays()[2]) == 6 and np.allclose(heat.values()[1:], 0.0, atol=1e-6)


def test_the_value_under_the_pointer():
    mesh, ids = grid_mesh()
    heat = strain.StrainHeat()
    assert heat.at([ids[0]]) is None
    heat.show(mesh)
    shown(mesh, heat, Cage(mesh, P(mesh) * (1.2, 0.9, 1)))
    assert heat.at(ids[:2]) == pytest.approx((0.2, -0.1), abs=1e-6) and heat.at([]) is None
