"""AD-050 in the real pyglet window (xvfb, GL 3.3 core like the reference PC's ceiling, llvmpipe here) with the
production GL types: the face-mesh wire is drawn by `GLReferenceLines` in its own colour, a new video frame only
rewrites the points (one vertex list for the whole session), the panel „Kamera“ has the section „Face Mesh“ and its
„Bild einfrieren“ makes the object, and with no reference loaded nothing of it is drawn.

`xvfb-run -a python -m pytest tests/test_gui_face_mesh_window.py -q` (own process, like the other window tests)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401

pytest.importorskip("imgui_bundle")
pyglet = pytest.importorskip("pyglet")

try:
    import main as production  # importiert pyglet.window
except Exception as exc:  # kein Display
    pytest.skip(f"kein GL/Display: {exc}", allow_module_level=True)

from pyglet import gl  # noqa: E402

from tests.test_gui_imgui_window import _center, _click, _frame, run  # noqa: E402
from tests.test_gui_video_lane_window import GLFakeBackend  # noqa: E402
from viewport.gl_reference_lines import GLReferenceLines  # noqa: E402

SAMPLE = (Path(__file__).resolve().parents[1] / "experiments" / "face_tracking_mediapipe" / "example"
          / "synthetic_face_mesh.facemesh.npz")


@pytest.fixture()
def env():
    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    room = app._likeness_room
    room.video_backend = lambda: GLFakeBackend(size=(640, 480), duration=2.0)
    room.video_availability = lambda: (True, "fake")
    run.render_frame(window)
    yield window, app, layer
    layer.close()
    window.close()


def _pixels(window) -> np.ndarray:
    w, h = window.get_framebuffer_size()
    buf = (gl.GLubyte * (w * h * 4))()
    gl.glReadPixels(0, 0, w, h, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, buf)
    return np.frombuffer(buf, dtype=np.uint8).reshape(h, w, 4)


def _orange(px: np.ndarray) -> int:
    r, g, b = px[..., 0].astype(int), px[..., 1].astype(int), px[..., 2].astype(int)
    return int(((r > 200) & (g > 100) & (g < 190) & (b < 80)).sum())


def _draw_once(window):
    """One frame drawn, the back buffer read before the flip (the wire, not the panel's colours)."""
    window.switch_to()
    window.dispatch_event("on_draw")
    window.dispatch_pending_events()  # outside app.run() the draw runs here
    px = _pixels(window)
    window.flip()
    return px


def test_the_wire_is_drawn_and_a_new_frame_only_rewrites_its_points(env):
    window, app, layer = env
    layer.likeness_open = False
    base = _orange(_draw_once(window))
    assert app.load_face_mesh(SAMPLE), app.status_message
    assert app.face_mesh.presentation == "free"
    app.frame_scene()
    app.update_viewport(0.0)
    overlay = app._face_mesh_overlay
    assert isinstance(overlay, GLReferenceLines)
    shown = _orange(_draw_once(window))
    assert shown > base + 200, (base, shown)  # the wire, in its own colour
    assert overlay.creations == 1
    # the video's camera, a new frame: the same vertex list, only the points written
    assert app.new_likeness_camera() and app.look_through(app.likeness.active)
    assert app.load_likeness_video(app.likeness.active, "synthetic_face_mesh.mp4")
    for _ in range(4):
        app.update_viewport(0.0)
        _draw_once(window)
    writes = overlay.position_writes
    backend = app.likeness.video.backend
    for frame in (10, 11, 12):
        assert app.seek_likeness_video_frame(frame)
        backend.settle()
        app.update_viewport(0.0)
        _draw_once(window)
    assert overlay.creations == 1 and overlay.position_writes == writes + 3
    assert app.face_mesh.index == 12
    assert gl.glGetError() == gl.GL_NO_ERROR
    assert app.remove_face_mesh()
    after = _orange(_draw_once(window))
    assert after < shown - 200


def test_the_panel_section_freezes_the_frame(env):
    window, app, layer = env
    layer.likeness_open = True
    _frame(window, 2)
    assert ("face_mesh_load", 0) in layer.item_rects  # also without a camera (Frei / Frontal need none)
    assert ("face_mesh_freeze", 0) not in layer.item_rects
    assert app.load_face_mesh(SAMPLE)
    layer.item_rects.clear()
    _frame(window, 3)
    rects = layer.item_rects
    for kind in ("face_mesh_remove", "face_mesh_show", "face_mesh_image", "face_mesh_free", "face_mesh_frontal",
                 "face_mesh_freeze"):
        assert (kind, 0) in rects, kind
    count = len(app.scene.objects)
    _click(window, _center(rects[("face_mesh_freeze", 0)]))
    assert len(app.scene.objects) == count + 1, layer.last_note
    assert "Face Mesh Frame 000" in {o.name for o in app.scene.objects.values()}
    _click(window, _center(layer.item_rects[("face_mesh_frontal", 0)]))
    assert app.face_mesh.presentation == "frontal", layer.last_note
    _click(window, _center(layer.item_rects[("face_mesh_remove", 0)]))
    assert app.face_mesh is None and len(app.scene.objects) == count + 1
