"""AD-047 in the app, headless (TraceStore) with a fake video backend: the two-step load, the backdrop carries the
video's texture and aspect instead of the photo, the photo returns on „Entfernen“, marks hidden and their tool refused,
leaving the camera view pauses, deleting the camera / a new scene / another video release it, the scene file names it
only in `view.references` (`test_scene_references.py`), a missing libmpv or a file mpv cannot open is one status line."""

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


def test_the_cameras_section_of_the_scene_file_has_no_video(app, tmp_path):
    index = _camera_with_photo(app, tmp_path)
    _load_video(app, index)
    scene = tmp_path / "s.mirai.json"
    assert app.save_scene_file(scene), app.status_message
    text = scene.read_text(encoding="utf-8")
    view = json.loads(text)["view"]
    assert "video" not in view["likeness"] and view["references"]["video"]["file"].endswith("clip.mp4")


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
    assert (vs.lo, vs.hi, vs.ranged) == (0, 599, False)  # AD-047 §15: the lane's range rows
    assert app.set_likeness_video_range(78, 244)
    vs = lm.video_state(app)
    assert (vs.lo, vs.hi, vs.ranged) == (78, 244, True)
    st = lm.state(app)
    assert st.video and st.photo.line.endswith("(Video davor)")
    assert st.angles_line == lm.angles_line(app.likeness.cameras[index].lens, (1280, 720))
    assert app.new_likeness_camera()  # the active camera is another one now
    vs = lm.video_state(app)
    assert not vs.here and vs.line == f"Video liegt auf ›{app.likeness.cameras[index].name}‹"
    app._likeness_room.video_availability = lambda: (False, "libmpv fehlt")
    vs = lm.video_state(app)
    assert not vs.available and vs.refusal == "Video: libmpv fehlt"


# -- AD-047 §15: the video lane's navigation range (session only, no Undo; playback ignores it) ------------------------

def _range_video(app, tmp_path):
    index = _camera_with_photo(app, tmp_path)
    assert app.look_through(index)
    return index, _load_video(app, index)


def test_the_range_clamps_keeps_two_frames_and_the_edited_end_wins(app, tmp_path):
    _range_video(app, tmp_path)
    depth = len(app.history._undo_stack)
    assert app.likeness_video_range() == (0, 599) and app.likeness.video_range is None
    assert app.set_likeness_video_range(78, 244) and app.likeness_video_range() == (78, 244)
    assert app.status_message == "Bereich: Bild 78 – 244"
    assert app.set_likeness_video_range(lo=300)  # „Von“ past „Bis“: „Bis“ goes to the last frame
    assert app.likeness_video_range() == (300, 599) and "Bis auf 599" in app.status_message
    assert app.set_likeness_video_range(hi=100)  # „Bis“ before „Von“: „Von“ goes to 0
    assert app.likeness_video_range() == (0, 100) and "Von auf 0" in app.status_message
    assert app.set_likeness_video_range(hi=5000) and app.likeness.video_range is None  # 0…last = the whole video
    assert app.set_likeness_video_range(lo=-20, hi=50) and app.likeness_video_range() == (0, 50)
    assert app.set_likeness_video_range(lo=599) and app.likeness_video_range() == (598, 599)  # at least two frames
    assert app.set_likeness_video_range(lo=10, hi=10) and app.likeness_video_range() == (10, 599)
    assert app.clear_likeness_video_range() and app.likeness.video_range is None
    assert not app.clear_likeness_video_range()
    assert len(app.history._undo_stack) == depth  # no Undo step


def test_start_and_end_take_the_current_frame_also_while_a_step_is_pending(app, tmp_path):
    _, backend = _range_video(app, tmp_path)
    assert app.seek_likeness_video_frame(78)
    backend.settle()
    _ticks(app, 1)
    assert app.likeness_video_range_to_current("start") and app.likeness_video_range() == (78, 599)
    assert app.step_likeness_video(1) and app.step_likeness_video(1)  # two ±1 on their way, not shown yet
    assert app.likeness.video.frame == 80 and app.likeness.video.shown_frame == 78
    assert app.likeness_video_range_to_current("end") and app.likeness_video_range() == (78, 80)


def test_the_range_resets_on_remove_another_load_camera_delete_and_scene_reset(app, tmp_path):
    index, _ = _range_video(app, tmp_path)
    assert app.set_likeness_video_range(78, 244)
    assert app.remove_likeness_video() and app.likeness.video_range is None
    _load_video(app, index)
    assert app.likeness_video_range() == (0, 599)
    assert app.set_likeness_video_range(78, 244)
    _load_video(app, index, "other.mp4")
    assert app.likeness.video_range is None
    assert app.set_likeness_video_range(78, 244)
    assert app.delete_likeness_camera(index) and app.likeness.video_range is None
    index = _camera_with_photo(app, tmp_path)
    _load_video(app, index)
    assert app.set_likeness_video_range(78, 244)
    app.init_scene("cube")
    assert app.likeness.video_range is None
    assert not app.set_likeness_video_range(1, 2) and "kein Video" in app.status_message


def test_the_range_is_saved_with_the_video_not_with_the_cameras(app, tmp_path):
    _range_video(app, tmp_path)
    assert app.set_likeness_video_range(78, 244)
    scene = tmp_path / "s.mirai.json"
    assert app.save_scene_file(scene), app.status_message
    text = scene.read_text(encoding="utf-8")
    view = json.loads(text)["view"]
    assert view["references"]["video"]["range"] == [78, 244] and "244" not in json.dumps(view["likeness"])


def test_playback_runs_past_the_range_and_steps_are_not_clamped_to_it(app, tmp_path):
    from gui import video_lane_model as vm

    _, backend = _range_video(app, tmp_path)
    assert app.set_likeness_video_range(78, 244)
    assert app.seek_likeness_video_frame(240)
    backend.settle()
    _ticks(app, 3)  # the pending target settles
    assert app.toggle_likeness_video_play() and not backend.paused
    seeks = len(backend.seeks())
    backend.time_pos = 250 / 30.0  # mpv plays on past „Bis“
    _ticks(app, 1)
    assert app.likeness.video.frame == 250 and len(backend.seeks()) == seeks  # nothing jumped back
    st = vm.lane_state(app)
    assert st.side == 1 and st.frame_line.startswith("Bild 250 / 599")
    assert app.toggle_likeness_video_play() and backend.paused
    assert app.step_likeness_video(1) and app.likeness.video.frame == 251  # not clamped to the range
    backend.settle()
    _ticks(app, 3)
    assert app.step_likeness_video(-1) and app.likeness.video.frame == 250
    assert app.seek_likeness_video_frame(10)
    assert vm.lane_state(app).side == -1 and app.likeness_video_range() == (78, 244)


def test_play_from_the_last_frame_restarts_at_zero_not_at_von(app, tmp_path):
    _, backend = _range_video(app, tmp_path)
    assert app.set_likeness_video_range(78, 244)
    assert app.seek_likeness_video_frame(599)
    backend.settle()
    _ticks(app, 3)
    assert app.toggle_likeness_video_play()
    assert backend.seeks()[-1] == 0.0


def test_a_lane_drag_seeks_inside_the_range_and_the_release_is_exact(app, tmp_path):
    from gui import video_lane_model as vm

    _, backend = _range_video(app, tmp_path)
    assert app.set_likeness_video_range(78, 244)
    x0, width = 300.0, 870.0
    for x in (250.0, 400.0, 700.0, 1300.0):  # what the lane panel does while the track is active
        app.scrub_likeness_video(vm.frame_at_x(x, x0, width, 78, 244))
        _ticks(app, 1)
        backend.settle()
    assert all(78 / 30.0 - 1e-6 <= s <= 244 / 30.0 + 1e-6 for s in backend.seeks())
    assert app.likeness.video.frame == 244  # beyond the end: clamped to „Bis“
    target = vm.frame_at_x(512.0, x0, width, 78, 244)
    assert app.end_likeness_video_scrub(target)
    assert backend.seeks()[-1] == round(target / 30.0, 6) and app.likeness.video.frame == target
