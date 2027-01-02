"""AD-046 §17: the playblast in the real pyglet window (xvfb) with the real `install_handlers` and the panel layer: the
strip's button records the range in the Viewport and in LookDev, the pictures equal a still of the same frame, the bar
plays them, Esc and „Schließen“ bring the scene back as it was.

Needs pyglet, imgui-bundle and a display: `xvfb-run -a python -m pytest tests/test_gui_playblast_window.py -q` (own
process, like `test_gui_timeline_window.py`)."""

from __future__ import annotations

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401

pytest.importorskip("imgui_bundle")
pyglet = pytest.importorskip("pyglet")

try:
    import main as production  # importiert pyglet.window
except Exception as exc:  # kein Display
    pytest.skip(f"kein GL/Display: {exc}", allow_module_level=True)

from mirai.playblast import pack  # noqa: E402
from mirai.subdivision.preview import VIEW_CAGE, VIEW_OFF  # noqa: E402
from pyglet.window import key  # noqa: E402
from viewport.lookdev_pass import read_back_buffer  # noqa: E402

from tests.test_application_animation import SCENE, _keyed  # noqa: E402
from tests.test_gui_imgui_window import _center, _click, _frame, run  # noqa: E402

pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum rigging scene is not in this checkout")
LAST = 4


class _D:
    def __init__(self, app):
        self.app = app


@pytest.fixture()
def env():
    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    app.load_scene("file", scene_path=SCENE, **production.GL_TYPES)
    app.set_viewport_size(window.width, window.height)
    app.frame_scene()
    _keyed(_D(app))
    assert app.set_animation_settings(start=1, end=LAST * 6)
    app.set_animation_frame(LAST * 6)
    layer.timeline_open = True
    _frame(window, 3)
    yield window, app, layer
    layer.close()
    window.close()


def _step(window, app, dt=1 / 60):
    app.update_viewport(dt)
    run.render_frame(window)


def _record(window, app, limit=4000):
    for _ in range(limit):
        _step(window, app, 0.0)
        if not app.playblast.recording:
            return
    raise AssertionError("the recording did not end")


def _still(window, app, frame):
    """That frame's picture taken the way „Bild speichern“ does, with SubD on."""
    app.subdivision.set_view(VIEW_CAGE)
    app.set_animation_frame(frame)
    out = []
    app.update_viewport(0.0)
    app.viewport.request_capture(out.append)
    run.render_frame(window)
    app.subdivision.set_view(VIEW_OFF)
    return pack(out[0], 1)


def _mean_difference(a, b):
    return float(np.abs(a.astype(int) - b.astype(int)).mean())


def test_the_button_records_and_the_bar_plays_the_viewport(env):
    window, app, layer = env
    still = _still(window, app, 10)
    app.set_animation_frame(5)
    _step(window, app)
    _click(window, _center(layer.item_rects[("tl_playblast", 0)]))
    _frame(window, 2)
    assert not app.playblast.active
    _click(window, _center(layer.item_rects[("pb_record", 0)]))
    assert app.playblast.recording, app.status_message
    _record(window, app)
    film = app.playblast.film
    assert len(film.pictures) == LAST * 6 and film.playing
    assert film.pictures[0].shape == (window.height, window.width, 3)
    assert _mean_difference(film.pictures[9], still) < 0.05
    assert _mean_difference(film.pictures[0], film.pictures[-1]) > 0.1  # the jaw opens
    assert app.animation_frame == 5 and app.subdivision.view == VIEW_OFF
    # the window shows the picture itself: the centre, clear of the strip and the HUD
    app.playblast.show(9)
    run.render_frame(window)
    shown = pack(read_back_buffer(), 1)
    h, w = window.height, window.width
    box = (slice(h // 4, 3 * h // 4), slice(w // 4, 3 * w // 4))
    assert _mean_difference(shown[box], film.pictures[9][box]) < 0.05
    # the bar: only it is there; its buttons
    assert len(layer.panel_rects) == 1
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("pb_next", 0)]))
    assert film.index == 10
    _click(window, _center(layer.item_rects[("pb_play", 0)]))
    assert film.playing
    _click(window, _center(layer.item_rects[("pb_close", 0)]))
    assert not app.playblast.active
    _frame(window, 2)
    assert len(layer.panel_rects) > 1


@pytest.mark.parametrize("fine", [False, True])
def test_lookdev_records_its_own_look(env, fine):
    window, app, layer = env
    assert app.set_animation_settings(end=3)
    assert app.open_lookdev(), app.status_message
    for _ in range(10):
        _step(window, app)
    app.set_animation_frame(2)
    _step(window, app)
    activity, tier = app.lookdev.activity, app.lookdev_quality
    app.playblast.fine = fine
    assert app.playblast.start(), app.status_message
    _record(window, app)
    film = app.playblast.film
    assert len(film.pictures) == 3
    assert film.pictures[1].std() > 5  # a lit head, not an empty frame
    if fine:
        assert app.viewport.capture_refined is not None and app.viewport.capture_refined[0] == app.viewport.capture_refined[1]
    window.dispatch_event("on_key_press", key.ESCAPE, 0)
    run.render_frame(window)  # dispatches the queued event
    assert not app.playblast.active
    assert app.lookdev_open and app.lookdev.offline is None
    assert app.lookdev.activity is activity and app.lookdev_quality == tier
    for _ in range(3):
        _step(window, app)
    assert app.viewport.lookdev_config is not None and app.animation_frame == 2


def test_space_and_save_stay_out_and_a_new_scene_drops_the_pictures(env):
    window, app, layer = env
    assert app.set_animation_settings(end=2)
    assert app.playblast.start()
    _record(window, app)
    window.dispatch_event("on_key_press", key.SPACE, 0)
    window.dispatch_event("on_key_press", key.S, key.MOD_CTRL)
    run.render_frame(window)  # dispatches the queued events
    assert app.playblast.showing and not layer.popup_open
    app.load_scene("cube", **production.GL_TYPES)
    assert not app.playblast.active and app.playblast.film is None
    run.render_frame(window)


def test_a_fine_picture_waits_for_its_own_samples_when_ticks_outrun_the_draws(env, monkeypatch):
    """Manu, 2026-12-31: the rim light flickered. Two ticks before one draw took the last picture's finished samples for
    this one's; the capture then fell back to a plain render, without the samples' fill / rim occlusion."""
    window, app, layer = env
    assert app.set_animation_settings(end=4)
    assert app.open_lookdev(), app.status_message
    assert app.set_lookdev_studio_preset("Dramatic")
    assert app.set_lookdev_quality(refine=True, idle_tier="maximal")
    for _ in range(10):
        _step(window, app)
    app.lookdev.ceiling.drops = ("key_samples",)  # what a slow GPU's room has dropped: not in a playblast
    app.playblast.fine = True
    refined = []
    take = app.playblast._take
    monkeypatch.setattr(app.playblast, "_take", lambda rgba: (refined.append(app.viewport.capture_refined), take(rgba)))

    def record(ticks):
        refined.clear()
        assert app.playblast.start(), app.status_message
        while app.playblast.recording:
            for _ in range(ticks):
                app.update_viewport(0.0)
            run.render_frame(window)
        pictures = app.playblast.film.pictures
        app.playblast.close()
        return pictures

    even = record(1)
    assert len(refined) == 4 and None not in refined, refined
    outrun = record(3)
    assert len(refined) == 4 and None not in refined, refined
    assert app.lookdev.studio.rim.intensity > 0 and refined[0][1] >= 16  # the jittered key: fill and rim are occluded
    assert max(_mean_difference(a, b) for a, b in zip(even, outrun)) == 0.0


def test_the_options_come_before_the_recording(env):
    """Manu, 2027-01-02: they could only be set for a second recording."""
    window, app, layer = env
    pb = app.playblast

    def click(name):
        _click(window, _center(layer.item_rects[(name, 0)]))
        _frame(window, 2)

    click("tl_playblast")
    assert not pb.active and layer.timeline.playblast_setup
    right = max(x + w for x, _, w, _ in (layer.item_rects[("pb_cancel_setup", 0)],))
    assert right <= window.width  # every option fits the smallest window
    click("pb_fine")
    assert not pb.fine  # LookDev only
    click("pb_subd")
    click("pb_loop")
    assert not pb.subd and not pb.loop
    click("pb_cancel_setup")
    assert not pb.active and not layer.timeline.playblast_setup
    assert app.set_animation_settings(end=2)
    assert app.open_lookdev()
    for _ in range(10):
        _step(window, app)
    click("tl_playblast")
    assert not pb.subd  # kept for the session
    click("pb_fine")
    assert pb.fine
    _click(window, _center(layer.item_rects[("pb_record", 0)]))
    assert pb.recording and app.subdivision.view == VIEW_OFF and app.lookdev.offline == "fine"
    _record(window, app)
    assert len(pb.film.pictures) == 2 and not pb.film.loop
    pb.close()
    _frame(window, 2)
    assert ("tl_play", 0) in layer.item_rects and not layer.timeline.playblast_setup
