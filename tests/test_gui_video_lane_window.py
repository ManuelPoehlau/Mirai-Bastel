"""AD-047 §15: the video lane in the real pyglet window (xvfb) with the real `install_handlers` and the imgui layer, a
fake video backend (`tests/_video_fake`, with a real 1×1 GL texture): the lane shows only with a loaded video, sits
right above the timeline strip (or above the HUD while the strip is closed), the zones end above it; pressing,
dragging and releasing on its track move the video only, the timeline strip moves the animation only; the hover
tooltip; the panel „Kamera“ lost its slider and got the range rows.

Needs pyglet, imgui-bundle and a display: `xvfb-run -a python -m pytest tests/test_gui_video_lane_window.py -q` (own
process, like `test_gui_timeline_window.py`)."""

from __future__ import annotations

import ctypes
import time

import pytest

import tests._bootstrap  # noqa: F401

pytest.importorskip("imgui_bundle")
pyglet = pytest.importorskip("pyglet")

try:
    import main as production  # importiert pyglet.window
except Exception as exc:  # kein Display
    pytest.skip(f"kein GL/Display: {exc}", allow_module_level=True)

from gui import timeline_model as tm  # noqa: E402
from gui import video_lane_model as vm  # noqa: E402
from pyglet import gl  # noqa: E402
from pyglet.window import mouse  # noqa: E402

from tests._video_fake import FakeBackend  # noqa: E402
from tests.test_gui_bone_panel_window import _edit_number  # noqa: E402
from tests.test_gui_imgui_window import _center, _click, _frame, _to_pyglet, run  # noqa: E402


class GLFakeBackend(FakeBackend):
    """The fake with a real (1×1) GL texture, so the camera view's backdrop pass binds a valid name."""

    def render_if_needed(self) -> bool:
        if self.frame_ready and not self.texture:
            tex = gl.GLuint()
            gl.glGenTextures(1, ctypes.byref(tex))
            gl.glBindTexture(gl.GL_TEXTURE_2D, tex.value)
            pixel = (gl.GLubyte * 4)(90, 120, 150, 255)
            gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA8, 1, 1, 0, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, pixel)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR)
            gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
            self.texture, self.texture_size = tex.value, self._size
        return super().render_if_needed()


@pytest.fixture()
def env():
    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    room = app._likeness_room
    room.video_backend = GLFakeBackend
    room.video_availability = lambda: (True, "fake")
    run.render_frame(window)
    yield window, app, layer
    layer.close()
    window.close()


def _ticks(app, n: int = 4) -> None:
    for _ in range(n):
        app.update_viewport(0.0)


def _load(window, app, layer, look: bool = True):
    assert app.new_likeness_camera()
    if look:
        assert app.look_through(0), app.status_message
    assert app.load_likeness_video(0, "clip.mp4")
    _ticks(app)
    _frame(window, 3)
    return app.likeness.video.backend


def _lane(window, layer, strip_open: bool):
    return tm.video_lane_rect(*window.get_size(), float(layer.hud_insets[1]), strip_open)


def _has(layer, rect) -> bool:
    return any(abs(r[1] - rect[1]) < 1.0 and abs(r[3] - rect[3]) < 1.0 for r in layer.panel_rects)


def _drag(window, start, end, steps: int = 6) -> None:
    x0, y0 = _to_pyglet(window, start)
    x1, y1 = _to_pyglet(window, end)
    window.dispatch_event("on_mouse_motion", x0, y0, 0, 0)
    _frame(window, 1)
    window.dispatch_event("on_mouse_press", x0, y0, mouse.LEFT, 0)
    _frame(window, 1)
    for i in range(1, steps + 1):
        x, y = x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps
        window.dispatch_event("on_mouse_drag", x, y, (x1 - x0) / steps, (y1 - y0) / steps, mouse.LEFT, 0)
        _frame(window, 1)
    window.dispatch_event("on_mouse_release", x1, y1, mouse.LEFT, 0)
    _frame(window, 1)
    window.dispatch_pending_events()


def _track_x(layer, frame: int, lo: int, hi: int) -> float:
    x, _, w, _ = layer.item_rects[("vl_track", 0)]
    return vm.x_of_frame(frame, x, w, lo, hi)


def test_the_lane_shows_only_with_a_loaded_video_above_the_strip_or_the_hud(env):
    window, app, layer = env
    _frame(window, 2)
    assert not _has(layer, _lane(window, layer, False))
    assert app.new_likeness_camera() and app.load_likeness_video(0, "clip.mp4")
    _frame(window, 2)  # loading: no lane yet
    assert not _has(layer, _lane(window, layer, False))
    _ticks(app)
    _frame(window, 2)
    alone = _lane(window, layer, False)
    assert _has(layer, alone)
    for kind in ("vl_prev", "vl_play", "vl_next", "vl_frame", "vl_track", "vl_range"):
        assert (kind, 0) in layer.item_rects, kind
    for rect in layer.zone_rect_now.values():
        if rect is not None:
            assert rect[1] + rect[3] <= alone[1] + 0.5
    layer.timeline_open = True
    _frame(window, 2)
    strip = tm.strip_rect(*window.get_size(), float(layer.hud_insets[1]))
    on_strip = _lane(window, layer, True)
    assert _has(layer, strip) and _has(layer, on_strip)
    assert on_strip[1] + on_strip[3] <= strip[1]  # no overlap
    for rect in layer.zone_rect_now.values():
        if rect is not None:
            assert rect[1] + rect[3] <= on_strip[1] + 0.5
    assert app.remove_likeness_video()
    _frame(window, 2)
    assert not _has(layer, on_strip) and _has(layer, strip)


def test_the_track_moves_the_video_only_and_the_strip_the_animation_only(env):
    window, app, layer = env
    backend = _load(window, app, layer)
    layer.timeline_open = True
    assert app.set_likeness_video_range(78, 244)
    _frame(window, 3)
    video = app.likeness.video
    frame_before = app.animation_frame
    track = layer.item_rects[("vl_track", 0)]
    y = track[1] + track[3] / 2
    # press, drag, release over known frames: scrub then an exact seek to the frame under the pointer
    start, end = _track_x(layer, 100, 78, 244), _track_x(layer, 200, 78, 244)
    _drag(window, (start, y), (end, y))
    assert backend.seeks()[-1] == round(200 / 30.0, 6) and video.frame == 200, backend.seeks()
    assert backend.paused and app.animation_frame == frame_before
    # a click on a single cell: exactly that frame
    backend.settle()
    _ticks(app, 2)
    _click(window, (_track_x(layer, 123, 78, 244), y))
    assert video.frame == 123 and backend.seeks()[-1] == round(123 / 30.0, 6)
    # beyond the track's end: „Bis“, never past it
    _drag(window, (_track_x(layer, 240, 78, 244), y), (track[0] + track[2] + 80.0, y), steps=3)
    assert video.frame == 244
    # the other way round: the animation strip moves the animation only
    backend.settle()
    _ticks(app, 2)
    seeks, frame = len(backend.seeks()), video.frame
    scrub = layer.item_rects[("tl_scrub", 0)]
    _drag(window, (scrub[0] + 20.0, scrub[1] + scrub[3] / 2), (scrub[0] + scrub[2] - 20.0, scrub[1] + scrub[3] / 2))
    assert app.animation_frame != frame_before
    _click(window, _center(layer.item_rects[("tl_play", 0)]))
    app.update_viewport(0.2)
    _frame(window, 1)
    if app.animation_playing:
        _click(window, _center(layer.item_rects[("tl_play", 0)]))
    assert len(backend.seeks()) == seeks and video.frame == frame and backend.paused


def test_transport_buttons_and_the_off_range_marker(env):
    window, app, layer = env
    backend = _load(window, app, layer)
    assert app.set_likeness_video_range(78, 244)
    _frame(window, 2)
    assert vm.lane_state(app).side == -1  # frame 0, before „Von“: marker at the left edge, nothing jumps
    _click(window, _center(layer.item_rects[("vl_next", 0)]))
    assert app.likeness.video.frame == 1  # ±1 not clamped to the range
    backend.settle()
    _ticks(app, 2)
    _click(window, _center(layer.item_rects[("vl_play", 0)]))
    assert not backend.paused, layer.last_note
    _click(window, _center(layer.item_rects[("vl_play", 0)]))
    assert backend.paused
    # Play needs the camera view (the existing refusal, a status line)
    assert app.leave_camera_view()
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("vl_play", 0)]))
    assert backend.paused and "Kamera" in layer.last_note


def test_hover_shows_the_frame_under_the_pointer(env):
    window, app, layer = env
    _load(window, app, layer)
    assert app.set_likeness_video_range(78, 244)
    _frame(window, 2)
    track = layer.item_rects[("vl_track", 0)]
    window.dispatch_event("on_mouse_motion", *_to_pyglet(window, (_track_x(layer, 150, 78, 244),
                                                                  track[1] + track[3] / 2)), 0, 0)
    _frame(window, 2)
    imgui = layer._imgui
    assert vm.frame_at_x(imgui.get_io().mouse_pos.x, track[0], track[2], 78, 244) == 150


def test_the_panel_has_the_range_rows_and_no_slider(env):
    window, app, layer = env
    layer.likeness_open = True
    _frame(window, 2)
    _load(window, app, layer)
    layer.item_rects.clear()
    _frame(window, 3)
    rects = layer.item_rects
    for gone in ("likeness_video_scrub", "likeness_video_play", "likeness_video_prev", "likeness_video_next"):
        assert (gone, 0) not in rects, gone
    for kind in ("likeness_video_from", "likeness_video_to", "likeness_video_from_now", "likeness_video_to_now",
                 "likeness_video_all"):
        assert (kind, 0) in rects, kind
    assert app.seek_likeness_video_frame(78)
    _click(window, _center(rects[("likeness_video_from_now", 0)]))
    assert app.likeness_video_range() == (78, 599), layer.last_note
    # typing into „Bis“ commits on Enter (as by hand: click in, clear, type, Enter)
    _edit_number(window, rects[("likeness_video_to", 0)], "244")
    assert app.likeness_video_range() == (78, 244), layer.last_note
    _click(window, _center(rects[("likeness_video_all", 0)]))
    assert app.likeness.video_range is None


def test_the_lane_costs_little(env):
    """The lane's body per frame (state, transport, ticks, playhead) measured around `VideoLanePanel.draw`: a CPU
    budget check in the container (llvmpipe does not matter, it is draw-list work only)."""
    window, app, layer = env
    _load(window, app, layer)
    panel = layer.video_lane
    original = panel.draw
    times: list[float] = []

    def timed() -> None:
        t0 = time.perf_counter()
        original()
        times.append((time.perf_counter() - t0) * 1e3)

    panel.draw = timed
    try:
        _frame(window, 40)
        assert app.set_likeness_video_range(78, 244)
        _frame(window, 40)
    finally:
        panel.draw = original
    times.sort()
    p95 = times[int(0.95 * (len(times) - 1))]
    print(f"video lane draw: p50 {times[len(times) // 2]:.3f} ms, p95 {p95:.3f} ms over {len(times)} frames")
    assert p95 < 1.0
