"""AD-047 in the app, headless (TraceStore) with a fake video backend: the two-step load, the backdrop carries the
video's texture and aspect instead of the photo, the photo returns on „Entfernen“, marks hidden and their tool refused,
leaving the camera view pauses, deleting the camera / a new scene / another video release it, nothing reaches the scene
file, a missing libmpv or a file mpv cannot open is one status line."""

from __future__ import annotations

import json

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401

from mirai.application import Application
from mirai.iris_import import encode_png
from mirai.viewport import lens as L
from tests._video_fake import FakeBackend

WIDTH, HEIGHT = 800, 600


@pytest.fixture
def app() -> Application:
    app = Application()
    app.init_scene("cube")
    app.frame_scene()
    app.set_viewport_size(WIDTH, HEIGHT)
    FakeBackend.instances.clear()
    room = app._likeness_room
    room.video_backend = FakeBackend
    room.video_availability = lambda: (True, "fake")
    return app


def _photo(tmp_path, w: int = 60, h: int = 40):
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[..., 3] = 255
    path = tmp_path / "photo.png"
    path.write_bytes(encode_png(rgba))
    return path


def _ticks(app, n: int = 4) -> None:
    for _ in range(n):
        app.update_viewport(0.0)


def _camera_with_photo(app, tmp_path) -> int:
    assert app.new_likeness_camera()
    index = len(app.likeness.cameras) - 1
    assert app.load_likeness_photo(index, _photo(tmp_path))
    _ticks(app, 3)
    assert app.likeness.cameras[index].photo is not None, app.status_message
    return index


def _load_video(app, index: int, name: str = "clip.mp4"):
    before = len(FakeBackend.instances)
    assert app.load_likeness_video(index, name), app.status_message
    assert app.status_message == "Video wird geladen …"
    assert len(FakeBackend.instances) == before  # the backend comes in the tick after the status line (GL current)
    _ticks(app)
    backend = FakeBackend.instances[-1]
    assert ("load", name) in backend.commands
    return backend


def test_the_video_replaces_the_photo_with_its_own_aspect(app, tmp_path):
    index = _camera_with_photo(app, tmp_path)
    assert app.look_through(index)
    photo_gate = app.viewport.backdrop.gate
    assert app.viewport.backdrop.image is not None
    backend = _load_video(app, index)
    bd = app.viewport.backdrop
    assert bd.image is None and bd.texture == 4242 and bd.texture_size == (1280, 720) and bd.has_image
    assert bd.gate != photo_gate
    a = L.frame_aspect(app.likeness.cameras[index].lens, (1280, 720))
    assert bd.gate == pytest.approx(L.gate_rect_ndc(a, WIDTH / HEIGHT, app.likeness.overscan))
    assert app.likeness.cameras[index].photo is not None  # the photo stays on the camera
    assert "1280 × 720 · 30 fps · 600 Bilder" in app.status_message
    serial = bd.image_serial
    assert app.step_likeness_video(1)
    backend.settle()
    _ticks(app, 1)
    assert app.viewport.backdrop.image_serial != serial  # a new frame = a new serial (LookDev's signature sees it)
    assert app.remove_likeness_video()
    bd = app.viewport.backdrop
    assert bd.image is not None and not bd.texture and bd.gate == pytest.approx(photo_gate)
    assert backend.released and app.likeness.video is None


def test_compare_modes_and_fit_apply_to_the_video(app, tmp_path):
    index = _camera_with_photo(app, tmp_path)
    assert app.look_through(index)
    _load_video(app, index)
    assert app.set_likeness_view(compare="wipe", wipe=0.25)
    bd = app.viewport.backdrop
    assert bd.texture and bd.wipe is not None and bd.placement == "front"
    assert app.set_likeness_photo_fit(index, rotation_deg=5.0)
    assert app.viewport.backdrop.texture and app.viewport.backdrop.corners != ()
    assert app.set_likeness_view(photo_shown=False)
    assert not app.viewport.backdrop.has_image


def test_marks_are_hidden_and_their_tool_refused_while_the_video_shows(app, tmp_path):
    index = _camera_with_photo(app, tmp_path)
    assert app.look_through(index)
    names = [n.name for n in app.likeness.mark_names]
    assert app.place_likeness_mark(index, names[0], 0.5, 0.5)
    assert app.likeness_mark_items()
    _load_video(app, index)
    assert app.likeness_mark_items() == []
    assert "Video" in app.likeness_marks_refusal()
    assert not app.start_likeness_marks()
    assert app.remove_likeness_video()
    assert app.likeness_mark_items() and app.likeness_marks_refusal() is None


def test_leaving_the_camera_view_pauses_and_play_needs_the_view(app, tmp_path):
    index = _camera_with_photo(app, tmp_path)
    assert app.look_through(index)
    backend = _load_video(app, index)
    assert app.toggle_likeness_video_play() and not backend.paused
    assert app.leave_camera_view()
    assert backend.paused
    assert not app.toggle_likeness_video_play()
    assert "Kamera" in app.status_message
    assert app.look_through(index)
    assert app.viewport.backdrop.texture == 4242  # the same frame is shown again


def test_delete_scene_reset_and_another_load_release_it(app, tmp_path):
    first = _camera_with_photo(app, tmp_path)
    second = _camera_with_photo(app, tmp_path)
    one = _load_video(app, first)
    two = _load_video(app, second)  # one video per session
    assert one.released and not two.released and app.likeness.video_camera == second
    assert app.delete_likeness_camera(first)
    assert app.likeness.video_camera == 0 and not two.released  # the index followed
    assert app.delete_likeness_camera(0)
    assert two.released and app.likeness.video is None
    index = _camera_with_photo(app, tmp_path)
    three = _load_video(app, index)
    app.init_scene("cube")
    assert three.released and app.likeness.video is None


def test_nothing_reaches_the_scene_file(app, tmp_path):
    index = _camera_with_photo(app, tmp_path)
    _load_video(app, index)
    scene = tmp_path / "s.mirai.json"
    assert app.save_scene_file(scene), app.status_message
    text = scene.read_text(encoding="utf-8")
    assert "clip.mp4" not in text and "video" not in json.loads(text)["view"]["likeness"]


def test_missing_libmpv_and_unopenable_files_are_one_status_line(app, tmp_path):
    index = _camera_with_photo(app, tmp_path)
    room = app._likeness_room
    room.video_availability = lambda: (False, "libmpv fehlt (test)")
    assert app.likeness_video_refusal() == "Video: libmpv fehlt (test)"
    assert not app.load_likeness_video(index, "clip.mp4")
    assert app.status_message == "Video: libmpv fehlt (test)"
    room.video_availability = lambda: (True, "fake")
    room.video_backend = lambda: FakeBackend(fail_open="unrecognized file format")
    assert app.look_through(index)
    assert app.load_likeness_video(index, "broken.mp4")
    _ticks(app)
    assert app.likeness.video is None and FakeBackend.instances[-1].released
    assert "lässt sich nicht öffnen" in app.status_message
    assert app.viewport.backdrop.image is not None  # the photo is back

    def boom():
        raise RuntimeError("mpv_create failed")

    room.video_backend = boom
    assert app.load_likeness_video(index, "clip.mp4")
    _ticks(app)
    assert app.likeness.video is None and "startet nicht" in app.status_message


def test_the_panel_rows(app, tmp_path):
    from gui import likeness_model as lm

    index = _camera_with_photo(app, tmp_path)
    vs = lm.video_state(app)
    assert vs.available and not vs.here and not vs.loaded
    assert app.load_likeness_video(index, "clip.mp4")
    vs = lm.video_state(app)
    assert vs.here and vs.pending and vs.line == "wird geladen …"
    _ticks(app)
    vs = lm.video_state(app)
    assert vs.loaded and vs.stepped and (vs.frame, vs.last) == (0, 599)
    assert vs.line == "clip.mp4 · 1280 × 720 · 30 fps · 600 Bilder" and vs.frame_line == "Bild 0 / 599 · 0,00 s"
    st = lm.state(app)
    assert st.video and st.photo.line.endswith("(Video davor)")
    assert st.angles_line == lm.angles_line(app.likeness.cameras[index].lens, (1280, 720))
    assert app.new_likeness_camera()  # the active camera is another one now
    vs = lm.video_state(app)
    assert not vs.here and vs.line == f"Video liegt auf ›{app.likeness.cameras[index].name}‹"
    app._likeness_room.video_availability = lambda: (False, "libmpv fehlt")
    vs = lm.video_state(app)
    assert not vs.available and vs.refusal == "Video: libmpv fehlt"
