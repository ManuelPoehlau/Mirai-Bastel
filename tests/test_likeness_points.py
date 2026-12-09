"""AD-042 M5b (§21) headless (TraceStore): the model points and residual arrows - Σ w·p follows Move, a morph target and a
pose, the projection is the camera's, the arrow is 0 on an exact match and the known offset otherwise, a deleted corner
vertex re-snaps the point onto the surface (`tracked`), a split keeps it, the nearest surface point against brute force,
the reference distance, the tool with the click target „Modell“, the name list, the scene-file round trip and the panel
model."""

from __future__ import annotations

import json
import math
import random

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401

from gui import likeness_model as lm
from mirai import likeness_marks as M
from mirai import likeness_points as P
from mirai.application import Application
from mirai.controllers.services import AppServices
from mirai.interaction import commands
from mirai.interaction.input import Input
from mirai.iris_import import encode_png

WIDTH, HEIGHT = 800, 600
LMB = Input("mouse", "LEFT")
ESC = Input("key", "ESCAPE")


@pytest.fixture
def app() -> Application:
    app = Application()
    app.init_scene("cube")
    app.frame_scene()
    app.set_viewport_size(WIDTH, HEIGHT)
    return app


def _with_photo(app, tmp_path, look: bool = True) -> int:
    path = tmp_path / "photo.png"
    path.write_bytes(encode_png(np.full((40, 60, 4), 90, np.uint8)))
    assert app.new_likeness_camera()
    index = len(app.likeness.cameras) - 1
    assert app.load_likeness_photo(index, path)
    for _ in range(3):
        app.update_viewport(0.0)
    if look:
        assert app.look_through(index)
    return index


def _click(app, x: float, y: float) -> None:
    app.pointer_motion(x, y)
    app.pointer_press(LMB, x, y)
    app.pointer_release("LEFT", x, y)


def _front_face(mesh):
    """The cube face that faces the camera framed by `frame_scene` (the one under the window's centre)."""
    return max(mesh.all_face_ids(), key=lambda f: sum(mesh.vertex_position(v)[2] for v in mesh.face_vertices(f)))


def _weighted(mesh, corners):
    return tuple(sum(w * mesh.vertex_position(v)[i] for v, w in corners) for i in range(3))


def _place(app, name: str = "Nasenspitze", weights=(0.2, 0.3, 0.5)):
    mesh = app.scene.mesh
    face = app._pick_face_at(WIDTH / 2, HEIGHT / 2)
    corners = tuple(zip(mesh.face_vertices(face)[:3], weights))
    assert app.place_likeness_model_point(name, app.scene.edit_object_id, corners), app.status_message
    return corners


def _px(app, name: str):
    return app._likeness_room.model_point_px()[name]


# -- the pure parts ------------------------------------------------------------------------------------------------


def test_the_closest_point_on_triangles_matches_brute_force():
    rng = np.random.default_rng(7)
    for _ in range(40):
        a, b, c = (rng.normal(size=(1, 3)) for _ in range(3))
        q = rng.normal(size=3) * 2.0
        point, bary = P.closest_on_triangles(q, a, b, c)
        assert abs(bary.sum() - 1.0) < 1e-12 and (bary >= -1e-12).all()
        assert np.allclose(point[0], bary[0, 0] * a[0] + bary[0, 1] * b[0] + bary[0, 2] * c[0])
        s, t = np.meshgrid(np.linspace(0, 1, 301), np.linspace(0, 1, 301))
        keep = s + t <= 1.0
        samples = a + s[keep, None] * (b - a) + t[keep, None] * (c - a)
        brute = np.linalg.norm(samples - q, axis=1).min()
        assert np.linalg.norm(point[0] - q) <= brute + 1e-12
        assert np.linalg.norm(point[0] - q) >= brute - 0.02  # the sampling's own spacing
    # a degenerate triangle answers its nearest corner
    a = np.array([[0.0, 0.0, 0.0]])
    point, bary = P.closest_on_triangles((5.0, 0.0, 0.0), a, a, np.array([[1.0, 0.0, 0.0]]))
    assert np.allclose(point[0], (1.0, 0.0, 0.0)) and np.isfinite(bary).all()


def test_the_surface_index_finds_the_nearest_point_of_the_cube(app):
    index = P.SurfaceIndex(app.scene.mesh)
    for q in ((3.0, 0.2, 0.1), (0.1, 0.2, 0.3), (2.0, 2.0, 2.0), (-0.5, 1.5, 0.0)):
        position, corners = index.closest(q)
        want = np.clip(q, -1.0, 1.0)
        if max(abs(c) for c in q) < 1.0:  # inside: the nearest face
            axis = int(np.argmax(np.abs(q)))
            want = np.array(q)
            want[axis] = math.copysign(1.0, q[axis])
        assert np.allclose(position, want, atol=1e-12)
        assert np.allclose(_weighted(app.scene.mesh, corners), position, atol=1e-12)


def test_the_reference_distance_chain():
    eyes = {"Pupille L": (300.0, 200.0), "Pupille R": (200.0, 200.0), "Augenwinkel außen L": (330.0, 200.0),
            "Augenwinkel außen R": (170.0, 200.0)}
    assert P.reference(eyes, 400.0) == (100.0, "Pupillenabstand")
    del eyes["Pupille R"]
    assert P.reference(eyes, 400.0) == (160.0, "Abstand äußere Augenwinkel")
    assert P.reference({}, 400.0) == (400.0, P.GATE_LABEL)
    assert P.residual_percent((0.0, 0.0), (30.0, 40.0), 100.0) == pytest.approx(50.0)
    assert P.arrow_end((10.0, 10.0), (13.0, 14.0), 3) == (19.0, 22.0)


# -- following the surface -----------------------------------------------------------------------------------------


def test_a_model_point_follows_a_move_and_projects_through_the_camera(app, tmp_path):
    _with_photo(app, tmp_path)
    mesh = app.scene.mesh
    corners = _place(app)
    want = app.camera.project_to_screen(_weighted(mesh, corners), WIDTH, HEIGHT)  # the cube sits at the origin
    assert math.dist(_px(app, "Nasenspitze"), want) < 1e-9
    v = corners[2][0]
    x, y, z = mesh.vertex_position(v)
    mesh.set_vertex_position(v, (x + 0.1, y - 0.2, z + 0.05))
    app.update_viewport(0.0)
    point = app.likeness.model_points["Nasenspitze"]
    assert P.evaluate(point, mesh) == _weighted(mesh, corners) and point.rest == _weighted(mesh, corners)
    want = app.camera.project_to_screen(_weighted(mesh, corners), WIDTH, HEIGHT)
    assert math.dist(_px(app, "Nasenspitze"), want) < 1e-9
    assert not point.tracked


def test_a_model_point_follows_a_morph_target(app, tmp_path):
    _with_photo(app, tmp_path)
    mesh = app.scene.mesh
    corners = _place(app)
    lid = app.create_morph_target("Breit")
    assert lid is not None, app.status_message
    offsets = {v: (0.05 * i, 0.1, -0.02 * i) for i, (v, _w) in enumerate(corners)}
    for v, d in offsets.items():
        mesh.set_layer_value(lid, v, d)
    assert app.set_morph_weight(100, lid), app.status_message
    app.update_viewport(0.0)
    drawn = tuple(sum(w * (mesh.vertex_position(v)[i] + offsets[v][i]) for v, w in corners) for i in range(3))
    assert np.allclose(P.evaluate(app.likeness.model_points["Nasenspitze"], app._query_mesh()), drawn, atol=1e-12)
    want = app.camera.project_to_screen(drawn, WIDTH, HEIGHT)
    assert math.dist(_px(app, "Nasenspitze"), want) < 1e-9
    # the rest stays on the base (the morph is not a sculpt)
    assert app.likeness.model_points["Nasenspitze"].rest == _weighted(mesh, corners)


def test_a_model_point_follows_a_pose(tmp_path):
    from tests.test_posed_picking import _drawn, _posed_grid

    app = _posed_grid(4)
    app.set_viewport_size(WIDTH, HEIGHT)
    _with_photo(app, tmp_path)
    mesh = app.scene.mesh
    drawn = _drawn(app)
    face = max(mesh.all_face_ids(), key=lambda f: max(math.dist(drawn[v], mesh.vertex_position(v))
                                                       for v in mesh.face_vertices(f)))
    corners = tuple(zip(mesh.face_vertices(face)[:3], (0.25, 0.25, 0.5)))
    assert app.place_likeness_model_point("Kinnspitze", app.scene.edit_object_id, corners), app.status_message
    posed = tuple(sum(w * drawn[v][i] for v, w in corners) for i in range(3))
    assert math.dist(posed, _weighted(mesh, corners)) > 0.05  # the pose really moves it
    camera = app._objects.edit_camera
    want = camera.project_to_screen(posed, WIDTH, HEIGHT)
    assert math.dist(_px(app, "Kinnspitze"), want) < 1e-9


# -- residuals and arrows ------------------------------------------------------------------------------------------


def test_the_arrow_is_zero_on_an_exact_match_and_the_offset_otherwise(app, tmp_path):
    index = _with_photo(app, tmp_path)
    room = app._likeness_room
    _place(app)
    p = _px(app, "Nasenspitze")
    assert app.place_likeness_mark(index, "Nasenspitze", *room.uv_at(index, *p))
    residuals, label = app.likeness_residuals()
    assert residuals["Nasenspitze"] < 1e-6 and label == P.GATE_LABEL
    assert not [i for i in app.likeness_mark_items() if isinstance(i, P.ArrowDraw)]  # nothing to point at
    assert app.place_likeness_mark(index, "Nasenspitze", *room.uv_at(index, p[0] + 30.0, p[1] + 40.0))
    residuals, _label = app.likeness_residuals()
    assert residuals["Nasenspitze"] == pytest.approx(100.0 * 50.0 / room.gate_height_px(index))
    assert app.set_likeness_arrows(scale=3)
    arrows = [i for i in app.likeness_mark_items() if isinstance(i, P.ArrowDraw)]
    assert len(arrows) == 1
    a = arrows[0]
    assert math.dist((a.x0, a.y0), p) < 1e-9 and math.dist((a.x1, a.y1), (p[0] + 90.0, p[1] + 120.0)) < 1e-6
    # with both pupils on the photo the % refers to their distance
    assert app.place_likeness_mark(index, "Pupille L", 0.6, 0.4) and app.place_likeness_mark(index, "Pupille R", 0.4, 0.4)
    pupils = room.mark_points(index)
    ref = math.dist(pupils["Pupille L"], pupils["Pupille R"])
    residuals, label = app.likeness_residuals()
    assert label == "Pupillenabstand" and residuals["Nasenspitze"] == pytest.approx(100.0 * 50.0 / ref)
    # „Pfeile“ off: no arrow; „Zeigen“ off: nothing; the free view: nothing
    assert app.set_likeness_arrows(shown=False)
    assert not [i for i in app.likeness_mark_items() if isinstance(i, P.ArrowDraw)]
    assert app.set_likeness_marks_view(shown=False) and app.likeness_mark_items() == []
    assert app.set_likeness_marks_view(shown=True)
    assert app.leave_camera_view()
    assert app.likeness_mark_items() == [] and app.likeness_residuals() is None


def test_the_draw_items_of_the_model_points(app, tmp_path):
    index = _with_photo(app, tmp_path)
    _place(app, "Nasenspitze")
    items = [i for i in app.likeness_mark_items() if isinstance(i, P.PointDraw)]
    assert len(items) == 1 and items[0].label == "Nasenspitze"  # no photo mark: it names itself
    assert app.place_likeness_mark(index, "Nasenspitze", 0.3, 0.3)
    items = app.likeness_mark_items()
    assert [type(i) for i in items] == [P.ArrowDraw, P.PointDraw, M.MarkDraw]  # arrows under the points
    assert items[1].label == ""  # the photo mark names it
    app.likeness.model_points["Nasenspitze"].tracked = True
    items = app.likeness_mark_items()
    assert items[1].tracked and items[1].label == "Nasenspitze ?"
    # a hidden object draws nothing
    app.scene.edit_object.hidden = True
    assert not [i for i in app.likeness_mark_items() if isinstance(i, (P.PointDraw, P.ArrowDraw))]


# -- topology ------------------------------------------------------------------------------------------------------


def test_deleting_a_corner_vertex_resnaps_the_point_onto_the_surface(app, tmp_path):
    _with_photo(app, tmp_path)
    mesh = app.scene.mesh
    corners = _place(app)
    before = _weighted(mesh, corners)
    gone = corners[0][0]
    app.dispatch_command(commands.SET_VERTEX_MODE)
    app.selection.clear()
    app.selection.vertices = {gone}
    assert app.dispatch_command(commands.DELETE), app.status_message
    assert not mesh.is_valid_vertex(gone)
    app.update_viewport(0.0)
    point = app.likeness.model_points["Nasenspitze"]
    assert point.tracked and "nachgeführt" in app.status_message
    assert all(mesh.is_valid_vertex(v) for v, _w in point.corners)
    position = P.evaluate(point, mesh)
    nearest, _corners = P.SurfaceIndex(mesh).closest(position)
    assert math.dist(position, nearest) <= 1e-6  # on the surface
    assert math.dist(position, P.SurfaceIndex(mesh).closest(before)[0]) <= 1e-9  # the nearest to where it was
    # placing it again confirms it; „Nachgeführte bestätigen“ does too
    assert app.confirm_likeness_model_points() and not point.tracked
    assert not app.confirm_likeness_model_points()


def test_a_split_keeps_the_corners(app, tmp_path):
    _with_photo(app, tmp_path)
    mesh = app.scene.mesh
    corners = _place(app)
    a, b = corners[0][0], corners[1][0]
    edge = next(e for e in mesh.vertex_edges(a) if set(mesh.edge_vertices(e)) == {a, b})
    mesh.split_edge(edge)
    app.update_viewport(0.0)
    point = app.likeness.model_points["Nasenspitze"]
    assert point.corners == corners and not point.tracked


def test_a_point_whose_object_is_gone_is_kept_and_not_drawn(app, tmp_path):
    _with_photo(app, tmp_path)
    corners = _place(app)
    room = app._likeness_room
    point = app.likeness.model_points["Nasenspitze"]
    point.object_id = type(point.object_id)(999)
    app.update_viewport(0.0)
    assert app.likeness.model_points["Nasenspitze"].corners == corners and room.model_point_px() == {}


# -- the tool ------------------------------------------------------------------------------------------------------


def test_the_tool_places_model_points_in_order_and_drags_them_along_the_surface(app, tmp_path):
    _with_photo(app, tmp_path)
    names = [n.name for n in app.likeness.mark_names]
    assert app.start_likeness_marks()
    assert app.set_likeness_mark_target("model") and "Modell" in app.status_message
    _click(app, 400, 300)
    _click(app, 380, 320)
    points = app.likeness.model_points
    assert list(points) == names[:2] and app.likeness.cameras[0].marks == {}  # the photo keeps no mark
    assert math.dist(_px(app, names[0]), (400, 300)) < 1e-6
    assert app.likeness.mark_current == names[2] and "nächster" in app.status_message
    # off the model: refused
    _click(app, 5, 5)
    assert len(points) == 2 and "nicht auf dem Modell" in app.status_message
    # a press on a point drags it along the surface; Esc puts it back
    before = points[names[0]]
    app.pointer_motion(402, 301)
    app.pointer_press(LMB, 402, 301)
    app.pointer_drag(20, 0, 422, 301)
    assert math.dist(_px(app, names[0]), (422, 301)) < 1e-6
    held = [i for i in app.likeness_mark_items() if isinstance(i, P.PointDraw) and i.state == M.HELD]
    assert len(held) == 1
    app.key_press(ESC)
    app.pointer_release("LEFT", 422, 301)
    assert points[names[0]] is before
    # dragging a tracked point and letting go confirms it
    before.tracked = True
    app.pointer_press(LMB, 400, 300)
    app.pointer_drag(-15, 5, 385, 305)
    app.pointer_release("LEFT", 385, 305)
    assert not points[names[0]].tracked and "verschoben" in app.status_message
    assert math.dist(_px(app, names[0]), (385, 305)) < 1e-6
    # Esc on a new point while held removes it
    nxt = app.likeness.mark_current
    app.pointer_press(LMB, 430, 260)
    assert nxt in points
    app.key_press(ESC)
    app.pointer_release("LEFT", 430, 260)
    assert nxt not in points
    # the photo target takes only photo marks: a click on a model point places a photo mark there
    assert app.set_likeness_mark_target("photo")
    _click(app, 385, 305)
    assert nxt in app.likeness.cameras[0].marks and points[names[0]] is not None


def test_no_model_point_during_the_morph_editing_view(app, tmp_path, monkeypatch):
    _with_photo(app, tmp_path)
    _place(app)
    monkeypatch.setattr(AppServices, "morph_view_shift", property(lambda self: (None, (5.0, 0.0, 0.0))))
    assert app._likeness_room.model_point_px() == {}
    assert app.start_likeness_marks() and app.set_likeness_mark_target("model")
    _click(app, 300, 300)
    assert list(app.likeness.model_points) == ["Nasenspitze"] and "Morph" in app.status_message


def test_the_name_list_carries_and_guards_the_model_point(app, tmp_path):
    _with_photo(app, tmp_path)
    _place(app, "Nasenspitze")
    assert not app.delete_likeness_mark_name("Nasenspitze") and "Modellpunkt" in app.status_message
    assert app.rename_likeness_mark_name("Nasenspitze", "Nase vorn")
    assert list(app.likeness.model_points) == ["Nase vorn"]
    assert app.delete_likeness_model_point("Nase vorn") and app.likeness.model_points == {}
    assert app.delete_likeness_mark_name("Nase vorn")
    _place(app, "Kinnspitze")
    assert app.clear_likeness_model_points() and not app.clear_likeness_model_points()


def test_the_arrow_settings_are_clamped(app):
    assert app.set_likeness_arrows(scale=9) and app.likeness.arrow_scale == 5
    assert app.set_likeness_arrows(scale=0.4) and app.likeness.arrow_scale == 1
    assert not app.set_likeness_arrows(scale=1)
    with pytest.raises(TypeError):
        app.set_likeness_arrows(colour="red")
    with pytest.raises(ValueError):
        app.set_likeness_mark_target("both")


# -- the scene file ------------------------------------------------------------------------------------------------


def _save_and_load(app, tmp_path, edit=None):
    scene = tmp_path / "scenes" / "head.mirai.json"
    assert app.save_scene_file(scene), app.status_message
    if edit is not None:
        data = json.loads(scene.read_text(encoding="utf-8"))
        edit(data["view"]["likeness"])
        scene.write_text(json.dumps(data), encoding="utf-8")
    fresh = Application()
    fresh.init_scene("cube")
    fresh.set_viewport_size(WIDTH, HEIGHT)
    fresh.load_scene("file", scene_path=scene)
    return fresh


def test_the_model_points_round_trip_through_the_scene_file(app, tmp_path):
    _with_photo(app, tmp_path)
    corners = _place(app, "Nasenspitze")
    _place(app, "Kinnspitze", (0.6, 0.2, 0.2))
    app.likeness.model_points["Kinnspitze"].tracked = True
    assert app.set_likeness_arrows(shown=False, scale=4)
    fresh = _save_and_load(app, tmp_path)
    points = fresh.likeness.model_points
    assert list(points) == ["Nasenspitze", "Kinnspitze"]
    assert points["Nasenspitze"].object_id == fresh.scene.edit_object_id
    assert points["Nasenspitze"].corners == corners and not points["Nasenspitze"].tracked
    assert points["Kinnspitze"].tracked
    assert (fresh.likeness.arrows_shown, fresh.likeness.arrow_scale) == (False, 4)


def test_an_older_file_reads_without_model_points_and_broken_entries_are_skipped(app, tmp_path):
    _with_photo(app, tmp_path)
    corners = _place(app)

    def older(section):
        for key in ("model_points", "arrows_shown", "arrow_scale"):
            del section[key]
    fresh = _save_and_load(app, tmp_path, older)
    assert fresh.likeness.model_points == {} and fresh.likeness.arrows_shown and fresh.likeness.arrow_scale == 1

    def broken(section):
        good = section["model_points"][0]
        section["model_points"] = [
            {"name": "Ohne Objekt", "object": 7, "corners": good["corners"], "rest": good["rest"]},
            {"name": "Kaputt", "object": 0, "corners": [[-1, 1.0]], "rest": good["rest"]},
            {"name": "Eigener Punkt", "object": 0, "corners": good["corners"], "rest": good["rest"]},
            {"object": 0},
            {**good, "corners": [[9999, 1.0]]},  # a vertex the mesh lacks: re-snapped on the first tick
        ]
        section["arrow_scale"] = "groß"
    fresh = _save_and_load(app, tmp_path, broken)
    points = fresh.likeness.model_points
    assert set(points) == {"Eigener Punkt", "Nasenspitze"} and fresh.likeness.arrow_scale == 1
    assert "Eigener Punkt" in [n.name for n in fresh.likeness.mark_names]
    assert points["Eigener Punkt"].corners == corners
    fresh.update_viewport(0.0)
    snapped = fresh.likeness.model_points["Nasenspitze"]
    assert snapped.tracked and math.dist(P.evaluate(snapped, fresh.scene.mesh), _weighted(app.scene.mesh, corners)) < 1e-9


# -- the panel model ------------------------------------------------------------------------------------------------


def test_the_panel_model(app, tmp_path):
    index = _with_photo(app, tmp_path)
    ms = lm.marks_state(app)
    assert ms.target == "photo" and ms.model_line == "" and ms.residual_line == ""
    _place(app, "Nasenspitze")
    p = _px(app, "Nasenspitze")
    room = app._likeness_room
    assert app.place_likeness_mark(index, "Nasenspitze", *room.uv_at(index, p[0], p[1] + 0.02 * room.gate_height_px(index)))
    _place(app, "Kinnspitze", (0.1, 0.1, 0.8))
    app.likeness.model_points["Kinnspitze"].tracked = True
    assert app.set_likeness_mark_target("model")
    ms = lm.marks_state(app)
    rows = {r.name: r for r in ms.rows}
    assert rows["Nasenspitze"].model == "set" and rows["Kinnspitze"].model == "tracked"
    assert rows["Pupille L"].model == "none" and rows["Pupille L"].residual is None
    assert rows["Nasenspitze"].residual == pytest.approx(2.0)
    assert ms.target == "model" and ms.tracked == 1 and ms.model_line == "2 Modellpunkte · 1 nachgeführt"
    assert ms.residual_line == "Abweichung Ø 2,0 % · max 2,0 % (Nasenspitze) · in % Bildhöhe"
    assert app.leave_camera_view()
    ms = lm.marks_state(app)
    assert ms.residual_line == "" and rows["Nasenspitze"].residual is not None
    assert all(r.residual is None for r in ms.rows)


def test_random_points_stay_on_the_surface_of_a_dense_mesh():
    """The re-snap on a mesh with many faces: every snapped point lies on the surface and is the nearest one."""
    from core import Mesh

    app = Application()
    app.init_scene("cube")
    mesh: Mesh = app.scene.mesh
    rng = random.Random(3)
    for _ in range(3):  # a denser cube: split every edge a few times
        for e in list(mesh.all_edge_ids()):
            if mesh.is_valid_edge(e) and rng.random() < 0.5:
                mesh.split_edge(e)
    index = P.SurfaceIndex(mesh)
    for _ in range(20):
        q = tuple(rng.uniform(-2.0, 2.0) for _ in range(3))
        position, corners = index.closest(q)
        assert np.allclose(_weighted(mesh, corners), position, atol=1e-12)
        assert max(abs(c) for c in position) == pytest.approx(1.0)  # on the cube's surface
