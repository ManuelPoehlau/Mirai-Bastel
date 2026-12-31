"""AD-046 §17: the playblast without GL - the pure part (scale, packing, clock) and the controller through
`Application` on the Gollum rigging scene, the draw replaced by handing the requested capture a picture."""

from __future__ import annotations

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401
from mirai import playblast as pb
from mirai.interaction.input import Input
from mirai.subdivision.preview import VIEW_CAGE, VIEW_ISO, VIEW_OFF
from tests.test_application_animation import SCENE, _keyed, _load


def test_the_factor_grows_with_the_range_and_ends_in_a_refusal():
    w, h = 1200, 1920
    assert pb.choose_factor(w, h, 200) == 1
    assert pb.choose_factor(w, h, 400) == 2
    limit = pb.max_frames(w, h)
    assert pb.choose_factor(w, h, limit) == pb.MAX_FACTOR
    assert pb.choose_factor(w, h, limit + 1) is None


def test_pack_flips_drops_alpha_and_averages():
    rgba = np.zeros((4, 5, 4), np.uint8)
    rgba[0, :, 0] = 200  # the top row
    full = pb.pack(rgba, 1)
    assert full.shape == (4, 5, 3) and full.flags.c_contiguous
    assert (full[3, :, 0] == 200).all() and not full[:3].any()
    half = pb.pack(rgba, 2)
    assert half.shape == (2, 2, 3)
    assert (half[1, :, 0] == 100).all() and not half[0].any()


def test_the_clock_is_real_time_skips_pictures_and_loops():
    film = pb.Film(5, 24.0)
    film.pictures = [None] * 48
    film.play()
    film.tick(0.5)
    assert (film.index, film.frame) == (12, 17)
    film.tick(1.75)
    assert film.index == 6 and film.playing  # 54 pictures on: wrapped
    film.loop = False
    film.tick(10.0)
    assert film.index == 47 and not film.playing
    film.play()
    assert film.index == 0
    film.show(99)
    assert film.index == 47 and not film.playing


# -- through the Application -------------------------------------------------------------------------------------------

needs_scene = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum rigging scene is not in this checkout")


@pytest.fixture
def d():
    d = _load()
    _keyed(d)
    assert d.app.set_animation_settings(start=1, end=6)
    d.app.set_animation_frame(3)
    d.app.update_viewport(0)
    return d


def _draw(app, shape=(8, 10, 4)):
    """What `Viewport.render()` does with a requested capture (headless there is no camera to draw with)."""
    capture, app.viewport._capture_request = app.viewport._capture_request, None
    if capture is not None:
        capture(np.zeros(shape, np.uint8))
    return capture is not None


def _record(app, seen=None, limit=60):
    for _ in range(limit):
        app.update_viewport(1 / 60)
        if app.playblast.showing or not app.playblast.active:
            return
        if _draw(app) and seen is not None:
            seen.append((app.animation_frame, app.subdivision.view, app.subdivision.active, app.viewport.meshes_only))
    raise AssertionError("the recording did not end")


@needs_scene
def test_every_frame_is_recorded_with_subd_and_the_view_comes_back(d):
    app = d.app
    undo = len(app.history._undo_stack) if hasattr(app.history, "_undo_stack") else None
    assert app.subdivision.view == VIEW_OFF
    seen = []
    assert app.playblast.start(), app.status_message
    assert app.interaction_owner == "playblast"
    _record(app, seen)
    assert seen == [(f, VIEW_CAGE, True, True) for f in range(1, 7)]
    film = app.playblast.film
    assert len(film.pictures) == 6 and film.playing and film.fps == 24
    assert app.animation_frame == 3 and app.subdivision.view == VIEW_OFF and not app.viewport.meshes_only
    if undo is not None:
        assert len(app.history._undo_stack) == undo
    app.update_viewport(2 / 24)
    assert film.index == 2 and app.animation_frame == 3  # the picture runs, the timeline stands
    assert app.playblast.close()
    assert app.interaction_owner is None and app.playblast.film is None


@needs_scene
def test_subd_that_is_on_keeps_its_view_and_off_records_the_cage(d):
    app = d.app
    app.subdivision.set_view(VIEW_ISO)
    seen = []
    assert app.playblast.start()
    _record(app, seen)
    assert {s[1] for s in seen} == {VIEW_ISO} and app.subdivision.view == VIEW_ISO
    app.subdivision.set_view(VIEW_OFF)
    app.playblast.close()
    app.playblast.subd = False
    seen.clear()
    assert app.playblast.start()
    _record(app, seen)
    assert {s[1] for s in seen} == {VIEW_OFF}


@needs_scene
def test_escape_cancels_and_restores_and_other_input_does_nothing(d):
    app = d.app
    assert app.playblast.start()
    app.update_viewport(1 / 60)
    _draw(app)
    app.update_viewport(1 / 60)
    assert app.animation_frame == 2
    camera = app.camera.camera_revision
    app.pointer_scroll(Input("wheel", "UP"))
    app.key_press(Input("key", "V"))  # SubD's key
    assert app.camera.camera_revision == camera and app.subdivision.view == VIEW_CAGE
    app.key_press(Input("key", "ESCAPE"))
    assert not app.playblast.active, app.status_message
    assert app.animation_frame == 3 and app.subdivision.view == VIEW_OFF and not app.viewport.capture_pending


@needs_scene
def test_a_resize_and_a_range_too_long_end_the_recording_with_a_reason(d, monkeypatch):
    app = d.app
    assert app.playblast.start()
    app.update_viewport(0)
    _draw(app)
    app.update_viewport(0)
    _draw(app, (9, 10, 4))
    app.update_viewport(0)
    assert not app.playblast.active and "Fenstergröße" in app.status_message
    monkeypatch.setattr("mirai.controllers.playblast.choose_factor", lambda *a: None)
    assert app.playblast.start()
    app.update_viewport(0)
    _draw(app)
    app.update_viewport(0)
    assert not app.playblast.active and "Speicher" in app.status_message


@needs_scene
def test_refused_without_animation_or_during_an_interaction(d):
    app = d.app
    assert app.open_weight_room() and app.interaction_owner == "weight"
    assert not app.playblast.start() and "Weight Room" in app.status_message
    app.close_weight_room()
    app.load_scene("cube")
    assert not app.playblast.start() and "keine Animation" in app.status_message


@needs_scene
def test_the_recorded_shapes_are_the_timelines_for_every_kind_of_track():
    """The session holds the slot, and the jaw, lids, gaze and weights must move all the same."""
    from tests.test_application_animation_kinds import _all_keyed, _state

    d = _load()
    app = d.app
    ids = _all_keyed(d)
    assert app.set_animation_settings(start=1, end=6)
    expected = []
    for frame in range(1, 7):
        app.set_animation_frame(frame)
        expected.append(_state(app, *ids))
    assert len({state[-1] for state in expected}) >= 5  # the eased start holds one whole percent for two frames
    seen = []
    assert app.playblast.start()
    while app.playblast.recording:
        app.update_viewport(0)
        if app.viewport.capture_pending:
            seen.append(_state(app, *ids))
            _draw(app)
    assert seen == expected
