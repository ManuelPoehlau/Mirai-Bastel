"""„Stauchung und Dehnung“ in the real pyglet window (xvfb, GL 3.3 core, llvmpipe here), on the Gollum test scene: the
section's controls reach the app by mouse, the jaw's stretch is orange pixels on the cheek, the undeformed surface is
drawn without flicker, the lines and the graph appear and a click in the graph sets the frame. Nothing reaches History.

`xvfb-run -a python -m pytest tests/test_gui_strain_window.py -q` (own process, like the other window tests)."""

from __future__ import annotations

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401

pytest.importorskip("imgui_bundle")
pyglet = pytest.importorskip("pyglet")

try:
    import main as production  # noqa: F401  (imports pyglet.window)
except Exception as exc:  # no display
    pytest.skip(f"kein GL/Display: {exc}", allow_module_level=True)

from pyglet import gl  # noqa: E402

from core import SelectionMode  # noqa: E402
from gui import area_model as am  # noqa: E402
from gui import strain_model as sm  # noqa: E402
from tests.test_capture_scenario import SCENE, wait_build  # noqa: E402
from tests.test_gui_imgui_window import _center, _click, _frame, _scroll_into_view, run  # noqa: E402


@pytest.fixture(scope="module")
def env():
    try:
        window, app, layer = run.build(argv=["cube"], areas=True)
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    app.init_scene("file", scene_path=str(SCENE), **production.GL_TYPES)
    app.set_viewport_size(window.width, window.height)
    for lid in app.scene.mesh.point_layer_ids():
        app.set_morph_weight(0, lid)
    app.frame_scene()
    app.selection.mode = SelectionMode.OBJECT
    _tick(window, app)
    yield window, app, layer
    layer.close()
    window.close()


def _tick(window, app, n=2):
    for _ in range(n):
        app.update_viewport(0.0)
        _frame(window, 1)


def _press(window, app, layer, *item):
    _click(window, _center(_scroll_into_view(window, layer, item)))
    _tick(window, app)


def _pixels(window):
    window.switch_to()
    window.dispatch_event("on_draw")
    w, h = window.get_framebuffer_size()
    data = (gl.GLubyte * (w * h * 4))()
    gl.glReadPixels(0, 0, w, h, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, data)
    window.flip()
    return np.frombuffer(data, dtype=np.uint8).reshape(h, w, 4)[::-1, :, :3].astype(int)


def _jaw(window, app, value):
    app.set_jaw_value(app.scene.rig.jaw_controls[0].bone, value)
    _tick(window, app)


def _orange(image):
    r, g, b = image[..., 0], image[..., 1], image[..., 2]
    return (r > 130) & (r > 2 * b) & (r > g + 60)


def test_colours_by_mouse(env):
    window, app, layer = env
    _click(window, _center(layer.item_rects[("area", am.SKINNING)]))
    layer.areas.unfold.add("strain")
    _tick(window, app, 3)
    _jaw(window, app, 0)
    steps = len(app.history)
    plain = _pixels(window)
    _press(window, app, layer, "strain_on", 0)
    assert app.strain.on and layer.last_note == app.status_message
    for item in ("strain_legend", "strain_range", "strain_capture"):
        assert (item, 0) in layer.item_rects

    # at rest: one calm neutral surface over the head's middle, no speckles of the skin below (z-fighting)
    h, w = plain.shape[:2]
    middle = _pixels(window)[int(0.22 * h):int(0.30 * h), int(0.45 * w):int(0.55 * w)]
    brightness = middle.sum(-1)
    assert np.abs(np.diff(brightness, axis=1)).max() < 120 and brightness.mean() > plain[
        int(0.22 * h):int(0.30 * h), int(0.45 * w):int(0.55 * w)].sum(-1).mean() + 100

    centre = (slice(None), slice(int(0.3 * w), int(0.66 * w)))
    before = _orange(_pixels(window)[centre]).sum()
    _jaw(window, app, 100)
    after = _orange(_pixels(window)[centre]).sum()
    assert after > before + 1500
    assert app.strain.heat.summary().stretched > 0.02

    _press(window, app, layer, "strain_capture", 0)
    assert app.strain.captured and ("strain_rest", 0) in layer.item_rects
    assert _orange(_pixels(window)[centre]).sum() < before + 300
    _press(window, app, layer, "strain_rest", 0)
    assert not app.strain.captured
    _press(window, app, layer, "strain_range", 0)  # a click in the slider's middle
    assert app.strain.range == pytest.approx(0.52, abs=0.05)
    app.strain.set_range(0.3)
    _press(window, app, layer, "strain_on", 0)
    assert not app.strain.on
    assert len(app.history) == steps and gl.glGetError() == gl.GL_NO_ERROR


def test_lines_and_graph_by_mouse(env):
    window, app, layer = env
    _click(window, _center(layer.item_rects[("area", am.SKINNING)]))
    layer.areas.unfold.add("strain")
    layer.areas.timeline_open = True
    _tick(window, app, 3)
    zone = layer.zone_rect_now["right"][3]
    _press(window, app, layer, "strain_lines", 0)
    assert app.strain.lines_on and app.strain.sampler is None  # no mapping yet: the section says so, nothing is drawn
    assert layer.zone_rect_now["right"][3] == pytest.approx(zone - sm.graph_inset(0.0, True), abs=1.0)
    assert app.open_face_map(), app.status_message
    wait_build(app)
    assert app.close_face_map()
    _click(window, _center(layer.item_rects[("area", am.SKINNING)]))
    layer.areas.unfold.add("strain")
    _jaw(window, app, 0)
    _jaw(window, app, 100)
    assert app.strain.line_hint() is None
    wire, lines, _ = app._strain_overlays
    assert not wire.visible and len(lines.data) == 6 * len(app.strain.sampler.first) and lines.uploads >= 1
    centre = slice(int(0.3 * window.width), int(0.66 * window.width))
    assert _orange(_pixels(window)[:, centre]).sum() > 100  # the lines alone carry the colour

    _press(window, app, layer, "strain_row", "chin")
    assert app.strain.selected == "chin"
    _press(window, app, layer, "strain_course", 0)
    for _ in range(300):
        if not app.strain.course_busy:
            break
        _tick(window, app, 1)
    settings = app.animation_settings()
    assert len(app.strain.course.frames) == settings.end - settings.start + 1
    x, y, w, h = layer.item_rects[("strain_graph_area", 0)]
    scrub = layer.item_rects[("tl_scrub", 0)]
    assert scrub[0] <= x and x + w <= scrub[0] + scrub[2]  # one axis with the slider under it
    _click(window, (x + 0.75 * w, y + 0.5 * h))
    assert app.animation_frame == sm.frame_at(x + 0.75 * w, settings.start, settings.end, x, w)
    _press(window, app, layer, "strain_lines", 0)
    assert not app.strain.lines_on and app._strain_overlays is None
    assert gl.glGetError() == gl.GL_NO_ERROR
