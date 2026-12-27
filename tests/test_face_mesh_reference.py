"""AD-050: the animated face-mesh reference, headless (TraceStore, a fake video backend) - the file reader and its
refusals, time -> frame (nearest, interpolation never across a missing face or a gap), the three placements (free:
size and axes; frontal: the head's rotation taken out; image: lies exactly on the video in the camera view, mirrored
with the picture), the video's clock (seek, step, play, pause, a frame without a face), the lifecycle (load, replace,
remove, a scene load), „Bild einfrieren“ (a normal object: count, topology, positions, selection, sculpt, save and
reload, independent of the reference) and the isolation (never a scene object, never in `Scene.animation`).

The data is the committed synthetic sample (MediaPipe's canonical face animated and projected, no person) and small
files written here; no MediaPipe, no webcam."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401

from mirai.application import Application
from mirai.controllers import face_mesh as fm
from mirai.interaction.input import Input
from mirai.media import face_mesh as mfm
from mirai.viewport import photo_fit as fit_math
from tests._video_fake import FakeBackend
from tests.brush_support import S, open_mode, set_radius, stroke
from tests.mesh_invariants import assert_mesh_invariants
from viewport.gl_reference_lines import GLReferenceLines

REPO = Path(__file__).resolve().parents[1]
SAMPLE = REPO / "experiments" / "face_tracking_mediapipe" / "example" / "synthetic_face_mesh.facemesh.npz"
WIDTH, HEIGHT = 800, 600


# -- helpers ----------------------------------------------------------------------------------------------------------


def _arrays(path=SAMPLE) -> dict:
    with np.load(path, allow_pickle=False) as z:
        return {k: z[k] for k in z.files}


def _meta(arrays) -> dict:
    return json.loads(bytes(arrays["meta_json"]).decode("utf-8"))


def _write(path, arrays, **meta_changes) -> Path:
    arrays = dict(arrays)
    if meta_changes:
        meta = _meta(arrays)
        meta.update(meta_changes)
        arrays["meta_json"] = np.frombuffer(json.dumps(meta).encode("utf-8"), dtype=np.uint8)
    np.savez(path, **arrays)
    return Path(path)


@pytest.fixture
def app() -> Application:
    app = Application()
    app.init_scene("cube", face_mesh_overlay_type=GLReferenceLines)
    app.frame_scene()
    app.set_viewport_size(WIDTH, HEIGHT)
    FakeBackend.instances.clear()
    room = app._likeness_room
    room.video_backend = lambda: FakeBackend(size=(640, 480), duration=2.0)  # the sample's image, 60 frames
    room.video_availability = lambda: (True, "fake")
    return app


def _ticks(app, n: int = 3) -> None:
    for _ in range(n):
        app.update_viewport(0.0)


def _video(app, name="synthetic_face_mesh_ref_480p30_g1.mp4"):
    assert app.new_likeness_camera()
    index = app.likeness.active
    assert app.look_through(index)
    assert app.load_likeness_video(index, name), app.status_message
    _ticks(app, 4)
    return index, FakeBackend.instances[-1]


def _seek(app, backend, frame: int) -> None:
    assert app.seek_likeness_video_frame(frame)
    backend.settle()
    _ticks(app, 1)


def _overlay(app) -> GLReferenceLines:
    return app._face_mesh_overlay


# -- the file --------------------------------------------------------------------------------------------------------


def test_the_sample_loads_with_its_counts_times_and_topology():
    a = mfm.load_face_mesh(SAMPLE)
    assert a.meta["schema"] == mfm.SCHEMA == "mirai-face-mesh/1"
    assert a.frames == 60 and a.frames_with_face == 55 and a.points.shape == (60, 478, 3)
    assert a.resolution == (640, 480) and a.matrix is not None and a.matrix.shape == (60, 4, 4)
    # irregular times kept: ~33 ms, one 80 ms step (frame 40), one 1 ms burst (frame 50)
    dt = np.diff(a.t_ms)
    assert dt[39] == pytest.approx(80.0) and dt[49] == pytest.approx(1.0) and np.median(dt) == pytest.approx(33.333)
    # missing faces are rows, flagged and NaN - nothing filled in
    assert not a.face[20:25].any() and np.isnan(a.points[20:25]).all() and np.isfinite(a.points[a.face]).all()
    # topology once: MediaPipe's 852 tessellation triangles over the 468 face landmarks, consistently wound
    tris = a.triangles
    assert tris.shape == (852, 3) and tris.max() == 467 and len({tuple(sorted(t)) for t in tris}) == 852
    directed = {(int(t[i]), int(t[(i + 1) % 3])) for t in tris for i in range(3)}
    assert len(directed) == 3 * 852  # no directed edge twice: one orientation, manifold
    assert a.iris_loops.tolist() == [[469, 470, 471, 472], [474, 475, 476, 477]] and a.iris_centres.tolist() == [468, 473]
    edges = a.edges
    assert len({tuple(sorted(e)) for e in edges.tolist()}) == len(edges)  # every wire edge once
    assert len(edges) == 1234 + 88 + 2 * 8  # inner + boundary tessellation edges, then ring and spokes per iris
    assert a.duration_ms == pytest.approx(a.t_ms[-1]) and a.t_ms[0] == 0.0
    assert a.belongs_to("synthetic_face_mesh.mp4") and a.belongs_to("synthetic_face_mesh_ref_720p30_g1.mp4")
    assert not a.belongs_to("other.mp4")


@pytest.mark.parametrize("change, words", [
    (dict(schema="mirai-face-mesh/2"), "Version 2"),
    (dict(schema="something/1"), "keine Face-Mesh-Datei"),
    (dict(resolution=None), "Auflösung"),
])
def test_wrong_versions_and_headers_are_refused(tmp_path, change, words):
    path = _write(tmp_path / "x.facemesh.npz", _arrays(), **change)
    with pytest.raises(mfm.FaceMeshError, match=words):
        mfm.load_face_mesh(path)


def _corrupt(arrays, what):
    arrays = dict(arrays)
    if what == "missing":
        del arrays["points"]
    elif what == "nan":
        p = arrays["points"].copy()
        p[3, 10] = np.nan  # a frame WITH a face
        arrays["points"] = p
    elif what == "time":
        t = arrays["t_ms"].copy()
        t[10] = t[9] - 5.0
        arrays["t_ms"] = t
    elif what == "triangle":
        tr = arrays["triangles"].copy()
        tr[0, 0] = 999
        arrays["triangles"] = tr
    elif what == "degenerate":
        tr = arrays["triangles"].copy()
        tr[5] = (7, 7, 8)
        arrays["triangles"] = tr
    elif what == "shape":
        arrays["face"] = arrays["face"][:-1]
    elif what == "empty":
        arrays["face"] = np.zeros_like(arrays["face"])
    return arrays


@pytest.mark.parametrize("what, words", [
    ("missing", "es fehlt points"), ("nan", "ungültige Werte"), ("time", "nicht steigend"),
    ("triangle", "Topologie"), ("degenerate", "entartete"), ("shape", "Bildtabelle"), ("empty", "keinem Bild"),
])
def test_corrupted_geometry_is_refused_with_the_reason(tmp_path, what, words):
    path = _write(tmp_path / "x.facemesh.npz", _corrupt(_arrays(), what))
    with pytest.raises(mfm.FaceMeshError, match=words):
        mfm.load_face_mesh(path)


def test_unreadable_and_missing_files_are_refused(tmp_path):
    broken = tmp_path / "broken.facemesh.npz"
    broken.write_bytes(SAMPLE.read_bytes()[:5000])  # a cut-off download
    with pytest.raises(mfm.FaceMeshError, match="nicht lesen"):
        mfm.load_face_mesh(broken)
    with pytest.raises(mfm.FaceMeshError, match="nicht gefunden"):
        mfm.load_face_mesh(tmp_path / "nope.facemesh.npz")
    (tmp_path / "text.facemesh.npz").write_text("hello")
    with pytest.raises(mfm.FaceMeshError):
        mfm.load_face_mesh(tmp_path / "text.facemesh.npz")


def test_the_asset_is_read_only():
    a = mfm.load_face_mesh(SAMPLE)
    with pytest.raises(ValueError):
        a.points[0, 0, 0] = 1.0


# -- time -> frame -----------------------------------------------------------------------------------------------------


def test_the_nearest_recorded_frame_by_real_time_and_nothing_outside_the_take():
    a = mfm.load_face_mesh(SAMPLE)
    t = a.t_ms
    assert a.index_at(0.0) == 0 and a.index_at(t[15]) == 15
    assert a.index_at(t[15] + 10.0) == 15 and a.index_at(t[15] + 20.0) == 16  # nearest, by time
    mid_gap = 0.5 * (t[39] + t[40])  # the 80 ms dropped stretch: the nearer side
    assert a.index_at(mid_gap - 1.0) == 39 and a.index_at(mid_gap + 1.0) == 40
    assert a.index_at(-20.0) is None and a.index_at(t[-1] + 20.0) is None
    assert a.index_at(-10.0) == 0 and a.index_at(t[-1] + 10.0) == 59  # within half an interval: the end frames
    i, pts = a.points_at(t[22])
    assert i == 22 and pts is None  # a frame without a face is reported as such


def test_interpolation_only_between_two_faces_without_a_gap():
    a = mfm.load_face_mesh(SAMPLE)
    t = a.t_ms
    half = 0.5 * (t[10] + t[11])
    _, p = a.points_at(half, interpolate=True)
    assert np.allclose(p, 0.5 * (a.points[10] + a.points[11]), atol=1e-6)
    out = np.zeros((478, 3), np.float32)
    _, p2 = a.points_at(half, interpolate=True, out=out)
    assert p2 is out and np.allclose(out, p, atol=1e-7)
    # next to a missing face: the nearest recorded frame, never a blend into NaN
    _, p = a.points_at(t[19] + 5.0, interpolate=True)
    assert np.array_equal(p, a.points[19])
    # across the dropped stretch (80 ms > 1.5 × 33 ms): the nearest frame, not a blend
    _, p = a.points_at(t[39] + 30.0, interpolate=True)
    assert np.array_equal(p, a.points[39])


# -- placement ---------------------------------------------------------------------------------------------------------


def test_free_is_centimetres_y_up_and_faces_plus_z():
    ref = fm.FaceMeshReference.load(SAMPLE)
    assert ref.update(1.0, None)
    p = ref.positions.astype(np.float64)
    a, b = fm.EYE_CORNERS
    spans = [np.linalg.norm(p[a] - p[b])]
    for t in (0.2, 1.6):
        ref.update(t, None)
        q = ref.positions.astype(np.float64)
        spans.append(np.linalg.norm(q[a] - q[b]))
    assert np.median(spans) == pytest.approx(fm.CANONICAL_EYE_SPAN_CM, rel=0.05)  # the take's median span
    ref.update(1.0, None)
    assert p[10, 1] > p[1, 1] > p[152, 1]  # forehead above the nose tip above the chin (Y up)
    assert p[1, 2] > p[33, 2] and p[1, 2] > p[234, 2]  # the nose tip is nearest to +Z (the front looks down +Z)
    assert p[263, 0] > p[33, 0]  # the subject's left eye corner at +X: seen from the front it is on the viewer's right
    tris = ref.asset.triangles
    n = np.cross(p[tris[:, 1]] - p[tris[:, 0]], p[tris[:, 2]] - p[tris[:, 0]])
    assert (n[:, 2] > 0).mean() > 0.95  # MediaPipe's winding: outward = toward +Z
    assert np.linalg.norm(p[:468].mean(axis=0)) < 3.0  # about the origin


def test_frontal_takes_the_head_rotation_out():
    ref = fm.FaceMeshReference.load(SAMPLE)
    upper = ref.asset.points[0][:468, 1] < ref.asset.points[0][1, 1]  # above the nose tip: no jaw in it
    shapes = {}
    for mode in (fm.FREE, fm.FRONTAL):
        ref.presentation = mode
        got = []
        for t in (0.3, 1.5):  # head turned about +20° and -20°
            ref.update(t, None)
            q = ref.positions[:468][upper].astype(np.float64)
            got.append(q - q.mean(axis=0))
        shapes[mode] = np.abs(got[0] - got[1]).max()
    assert shapes[fm.FRONTAL] < 0.35 * shapes[fm.FREE]
    ref.presentation = fm.FRONTAL
    ref.update(0.3, None)
    p = ref.positions.astype(np.float64)
    assert abs(p[33, 2] - p[263, 2]) < 0.5  # both eye corners at the same depth: it looks straight down +Z


def test_frontal_needs_matrices_and_image_needs_a_camera(tmp_path):
    arrays = _arrays()
    del arrays["matrix"]
    ref = fm.FaceMeshReference.load(_write(tmp_path / "m.facemesh.npz", arrays))
    assert not ref.has_matrix and "Kopfmatrizen" in ref.available(fm.FRONTAL, True)
    assert "Kamera" in ref.available(fm.IMAGE, False) and ref.available(fm.FREE, False) is None
    ref.presentation = fm.IMAGE
    assert ref.update(0.0, None)  # without a camera „Im Bild“ shows free
    assert np.linalg.norm(ref.positions[:468].mean(axis=0)) < 3.0


def _ndc(app, points):
    cam = app.camera
    view = np.array(cam.build_view_matrix(), dtype=np.float64).reshape(4, 4).T
    proj = np.array(cam.build_projection_matrix(WIDTH / HEIGHT), dtype=np.float64).reshape(4, 4).T
    h = np.hstack([points.astype(np.float64), np.ones((len(points), 1))])
    clip = (proj @ view @ h.T).T
    return clip[:, :2] / clip[:, 3:4]


def test_image_lies_exactly_on_the_video_in_the_camera_view(app):
    index, backend = _video(app)
    assert app.load_face_mesh(SAMPLE), app.status_message
    ref = app.face_mesh
    assert ref.presentation == fm.IMAGE  # with a camera there, it starts on the video
    assert "gehört zum Video" in app.status_message
    for fit in (dict(), dict(rotation_deg=7.0, offset_x=0.05, scale=1.2)):
        if fit:
            assert app.set_likeness_photo_fit(index, **fit)
        _seek(app, backend, 12)
        assert ref.index == 12
        corners = app.viewport.backdrop.corners
        uv = ref.asset.points[12][:, :2].astype(np.float64)
        expect = np.array([fit_math.photo_point_ndc(corners, u, v) for u, v in uv])
        assert np.abs(_ndc(app, ref.positions) - expect).max() < 1e-4
    # real 3-D: it sits at the depth of the camera's target, with the face's relief in depth
    cam = app.likeness.cameras[index]
    eye = np.array(app.camera.eye())
    depth = np.linalg.norm(ref.positions.astype(np.float64) - eye, axis=1)
    assert abs(np.median(depth) - cam.distance) < 0.1 * cam.distance
    assert depth[1] < depth[234]  # the nose tip is nearer to the camera than the cheek's edge
    assert not ref.mirrored


def test_a_mirrored_picture_mirrors_the_mesh_and_the_frozen_winding(app):
    index, backend = _video(app)
    assert app.load_face_mesh(SAMPLE)
    ref = app.face_mesh
    assert app.set_likeness_photo_fit(index, mirror=True)
    _seek(app, backend, 5)
    assert ref.mirrored
    positions, triangles = ref.freeze_data()
    p = np.asarray(positions)
    tris = np.asarray(triangles)
    n = np.cross(p[tris[:, 1]] - p[tris[:, 0]], p[tris[:, 2]] - p[tris[:, 0]])
    to_camera = np.array(app.camera.eye()) - p[tris[:, 0]]
    facing = np.einsum("ij,ij->i", n, to_camera) > 0
    assert facing.mean() > 0.85  # still faces the camera (the rest are side triangles near the silhouette)


# -- the video's clock -------------------------------------------------------------------------------------------------


def test_seek_step_play_pause_drive_the_mesh(app):
    index, backend = _video(app)
    assert app.load_face_mesh(SAMPLE)
    ref = app.face_mesh
    overlay = _overlay(app)
    assert ref.index == 0 and overlay.visible
    _seek(app, backend, 30)
    assert ref.index == 30 and np.allclose(overlay.positions, ref.positions)
    assert app.step_likeness_video(1)
    assert ref.index == 30  # the step is on its way: the mesh shows what the video shows
    backend.settle()
    _ticks(app, 1)
    assert ref.index == 31
    assert app.toggle_likeness_video_play() and not backend.paused
    backend.time_pos = 1.4  # mpv plays on
    _ticks(app, 1)
    assert ref.index == ref.asset.index_at(1400.0) == 41  # the times after the dropped stretch, by real time
    assert app.toggle_likeness_video_play() and backend.paused
    frozen = ref.positions.copy()
    _ticks(app, 3)
    assert np.array_equal(ref.positions, frozen)  # paused: both stand


def test_a_frame_without_a_face_hides_the_mesh_and_refuses_the_freeze(app):
    index, backend = _video(app)
    assert app.load_face_mesh(SAMPLE)
    _seek(app, backend, 22)
    ref = app.face_mesh
    assert ref.index == 22 and not ref.has_face and not _overlay(app).visible
    assert "kein Gesicht" in app.face_mesh_freeze_refusal()
    count = len(app.scene.objects)
    assert app.freeze_face_mesh() is None and "kein Gesicht" in app.status_message
    assert len(app.scene.objects) == count
    _seek(app, backend, 26)
    assert ref.has_face and _overlay(app).visible and app.face_mesh_freeze_refusal() is None


def test_without_a_video_it_shows_the_first_frame(app):
    assert app.load_face_mesh(SAMPLE)
    ref = app.face_mesh
    assert ref.presentation == fm.FREE and ref.index == 0 and ref.has_face  # no camera: free
    assert not app.set_face_mesh_presentation(fm.IMAGE) and "Kamera" in app.status_message


def test_unchanged_time_writes_nothing(app):
    index, backend = _video(app)
    assert app.load_face_mesh(SAMPLE)
    ref = app.face_mesh
    revision = ref.revision
    _ticks(app, 5)
    assert ref.revision == revision  # no new frame, no new positions, no upload


# -- lifecycle -----------------------------------------------------------------------------------------------------------


def test_load_replace_remove_and_a_scene_load(app, tmp_path):
    vp = app.viewport
    assert app.load_face_mesh(SAMPLE)
    first = _overlay(app)
    assert first in vp.extra_overlays and first.edge_count == len(app.face_mesh.asset.edges)
    other = _write(tmp_path / "other.facemesh.npz", _arrays())
    assert app.load_face_mesh(other)
    second = _overlay(app)
    assert second is not first and first not in vp.extra_overlays and second in vp.extra_overlays
    assert app.face_mesh.asset.path == other
    assert not app.load_face_mesh(tmp_path / "missing.facemesh.npz")  # a refused file keeps the loaded one
    assert app.face_mesh.asset.path == other and "nicht gefunden" in app.status_message
    assert app.remove_face_mesh() and app.face_mesh is None and second not in vp.extra_overlays
    assert app.status_message == "Face Mesh entfernt" and not app.remove_face_mesh()
    assert app.load_face_mesh(SAMPLE)
    app.init_scene("cube", face_mesh_overlay_type=GLReferenceLines)
    assert app.face_mesh is None and not any(isinstance(o, GLReferenceLines) for o in app.viewport.extra_overlays)


def test_show_and_hide(app):
    assert app.load_face_mesh(SAMPLE)
    assert app.set_face_mesh_shown(False) and not _overlay(app).visible
    _ticks(app)
    assert not _overlay(app).visible  # stays hidden through ticks
    assert app.set_face_mesh_shown(True) and _overlay(app).visible
    assert not app.set_face_mesh_shown(True)


# -- isolation --------------------------------------------------------------------------------------------------------


def test_the_reference_is_never_a_scene_object(app, tmp_path):
    objects = list(app.scene.objects)
    vertices = len(list(app.scene.mesh.all_vertex_ids()))
    animation = app.scene.animation
    index, backend = _video(app)
    assert app.load_face_mesh(SAMPLE)
    _seek(app, backend, 30)
    assert list(app.scene.objects) == objects
    assert len(list(app.scene.mesh.all_vertex_ids())) == vertices and app.scene.animation is animation
    assert not app.selection.objects and app.selection.hovered is None
    scene = tmp_path / "s.mirai.json"
    assert app.save_scene_file(scene), app.status_message
    data = json.loads(scene.read_text(encoding="utf-8"))
    assert data["view"].pop("references")["face_mesh"]["file"].endswith(SAMPLE.name)  # AD-047 §16: its name only
    text = json.dumps(data)
    assert "facemesh" not in text and "Face Mesh" not in text


# -- „Bild einfrieren“ ------------------------------------------------------------------------------------------------


def test_freeze_makes_a_normal_object_of_the_frame_shown(app):
    index, backend = _video(app)
    assert app.load_face_mesh(SAMPLE)
    _seek(app, backend, 31)
    ref = app.face_mesh
    shown = ref.positions[:468].astype(np.float64).copy()
    before = len(app.history)
    obj = app.freeze_face_mesh()
    assert obj is not None and obj.name == "Face Mesh Frame 031"
    assert "synthetic_face_mesh.mp4" in app.status_message and "1,03 s" in app.status_message
    mesh = obj.mesh
    verts = mesh.all_vertex_ids()
    assert len(verts) == 468 and len(mesh.all_face_ids()) == 852
    got = np.array([mesh.vertex_position(v) for v in verts])
    assert np.allclose(got, shown, atol=1e-5)  # vertex i = landmark i, as displayed
    faces = {tuple(sorted(verts.index(v) for v in mesh.face_vertices(f))) for f in mesh.all_face_ids()}
    assert faces == {tuple(sorted(t)) for t in ref.asset.triangles.tolist()}
    assert_mesh_invariants(mesh)
    assert app.selection.objects == {obj.id} and app.scene.edit_object_id != obj.id  # like Add Mesh
    assert len(app.history) == before + 1
    # a second freeze of the same frame gets its own name
    assert app.freeze_face_mesh().name != obj.name


def test_the_frozen_object_is_independent_of_the_reference(app):
    index, backend = _video(app)
    assert app.load_face_mesh(SAMPLE)
    _seek(app, backend, 10)
    obj = app.freeze_face_mesh()
    mesh = obj.mesh
    before = [mesh.vertex_position(v) for v in mesh.all_vertex_ids()]
    _seek(app, backend, 45)
    assert app.set_face_mesh_presentation(fm.FREE)
    _ticks(app)
    assert [mesh.vertex_position(v) for v in mesh.all_vertex_ids()] == before  # playback never moves it
    assert app.remove_face_mesh()
    assert obj.id in set(app.scene.objects)  # removing the reference keeps it
    assert [mesh.vertex_position(v) for v in mesh.all_vertex_ids()] == before


def test_the_frozen_object_sculpts_and_saves(app, tmp_path):
    assert app.load_face_mesh(SAMPLE)  # free: about the origin, centimetres
    obj = app.freeze_face_mesh()
    assert app.key_press(Input("key", "1", frozenset())) is not False  # Q-5: the selected object becomes the edit one
    assert app.scene.edit_object_id == obj.id
    app.frame_scene()
    mesh = app.scene.mesh
    assert mesh is obj.mesh
    before = {v: mesh.vertex_position(v) for v in mesh.all_vertex_ids()}
    open_mode(app)
    set_radius(app, "smooth", 26)
    cam = app._objects.edit_camera
    size = app._services.viewport_size
    a = cam.project_to_screen(before[list(before)[234]], *size)  # across the face, cheek to cheek
    b = cam.project_to_screen(before[list(before)[454]], *size)
    path = [(a[0] + (b[0] - a[0]) * i / 30, a[1] + (b[1] - a[1]) * i / 30) for i in range(31)]
    stroke(app, S, path)
    moved = sum(1 for v, p in before.items() if mesh.vertex_position(v) != p)
    assert moved > 20, app.status_message  # the Smooth brush works on it like on any mesh
    assert_mesh_invariants(mesh)
    app.close_brush_mode()
    scene = tmp_path / "frozen.mirai.json"
    assert app.save_scene_file(scene), app.status_message
    app2 = Application()
    app2.init_scene("cube")
    app2.load_scene("file", scene_path=scene)
    names = {o.name: o for o in app2.scene.objects.values()}
    assert obj.name in names
    m2 = names[obj.name].mesh
    assert len(m2.all_vertex_ids()) == 468 and len(m2.all_face_ids()) == 852
    assert sorted(m2.vertex_position(v) for v in m2.all_vertex_ids()) == pytest.approx(
        sorted(mesh.vertex_position(v) for v in mesh.all_vertex_ids()))


def test_freeze_without_a_reference_is_refused(app):
    assert app.face_mesh_freeze_refusal() == "Einfrieren: kein Face Mesh geladen"
    assert app.freeze_face_mesh() is None


# -- the overlay's data path (no GL) ------------------------------------------------------------------------------------


def test_the_overlay_keeps_one_buffer_and_checks_its_topology():
    o = GLReferenceLines()
    o.set_topology([(0, 1), (1, 2)], 3)
    buf = o.positions
    o.set_positions(np.ones((3, 3), np.float32))
    assert o.positions is buf and o.edge_count == 2 and (buf == 1.0).all()
    with pytest.raises(ValueError):
        o.set_topology([(0, 5)], 3)
    with pytest.raises(ValueError):
        o.set_positions(np.ones((4, 3), np.float32))
    assert math.isfinite(float(buf.sum()))
