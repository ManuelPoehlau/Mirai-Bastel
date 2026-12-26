"""AD-053 slice 1 in the real pyglet window (xvfb, GL 3.3 core, llvmpipe here) with the production GL types: the
section „Darsteller“ in the Animation area opens the room, its buttons pick frames and step the room's own history,
the two faces are drawn (tracked orange, rebuilt violet) and the gap points and the strip in the video lane draw
without a GL error. Synthetic takes only (`tests.performer_support`).

`xvfb-run -a python -m pytest tests/test_gui_performer_window.py -q` (own process, like the other window tests)."""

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

from gui import area_model as am  # noqa: E402
from mirai.performer import profile as pf  # noqa: E402
from tests import performer_support as ps  # noqa: E402
from tests.test_gui_face_mesh_window import _draw_once, _pixels  # noqa: E402,F401
from tests.test_gui_imgui_window import _center, _click, _frame, _scroll_into_view, run  # noqa: E402
from tests.test_gui_video_lane_window import GLFakeBackend  # noqa: E402


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(pf, "PERFORMER_DIR", tmp_path / "performers")
    try:
        window, app, layer = run.build(argv=["cube"], areas=True)
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    room = app._likeness_room
    room.video_backend = lambda: GLFakeBackend(size=(640, 480), duration=4.0)
    room.video_availability = lambda: (True, "fake")
    run.render_frame(window)
    yield window, app, layer
    layer.close()
    window.close()


def _press(window, layer, *item):
    rect = _scroll_into_view(window, layer, item) if item[0].startswith("performer") else layer.item_rects[item]
    _click(window, _center(rect))
    _frame(window, 2)


def _violet(px: np.ndarray) -> int:
    r, g, b = px[..., 0].astype(int), px[..., 1].astype(int), px[..., 2].astype(int)
    return int(((r > 150) & (r < 220) & (g > 110) & (g < 170) & (b > 220)).sum())


def test_the_section_opens_the_room_and_its_buttons_work(env, tmp_path):
    window, app, layer = env
    _press(window, layer, "area", am.ANIMATION)
    layer.areas.unfold.add("performer")
    _frame(window, 2)
    assert ("performer_open", 0) in layer.item_rects
    _press(window, layer, "performer_open", 0)
    assert app.performer_open, layer.last_note
    path, plan = ps.rom_take(tmp_path)
    assert app.new_likeness_camera() and app.look_through(app.likeness.active)
    assert app.load_likeness_video(app.likeness.active, "rom_synthetic.mp4")
    for _ in range(4):
        app.update_viewport(0.0)
        _draw_once(window)
    assert app.load_face_mesh(path)
    layer.item_rects.clear()
    _frame(window, 2)
    _press(window, layer, "performer_adopt", 0)
    assert app.performer.rom is not None, layer.last_note
    backend = app.likeness.video.backend
    for frame, end in ((0, "start"), (9, "end")):
        assert app.seek_likeness_video_frame(frame)
        backend.settle()
        app.update_viewport(0.0)
        _frame(window, 2)
        _press(window, layer, f"performer_neutral_{end}", 0)
    assert app.performer.draft.neutral == (0, 9), layer.last_note
    assert app.performer.profile is not None
    layer.item_rects.clear()
    _frame(window, 2)
    _press(window, layer, "performer_step", "mouthSmile-")  # „<“ is the first step button of the row
    assert app.performer.draft.pick("mouthSmileLeft")[1] == pf.ARTIST, layer.last_note
    _press(window, layer, "performer_undo", 0)
    assert app.performer.draft.pick("mouthSmileLeft")[1] == pf.SUGGESTED, layer.last_note
    assert not app.history.can_undo()  # the scene's history is untouched
    # the two faces, the gap points and the strip draw
    backend.settle()
    app.performer_action("option", "gaps_on", True)
    app.performer.worker.wait(60)
    for _ in range(3):
        app.update_viewport(0.0)
    layer.item_rects.clear()
    _frame(window, 2)
    assert app.performer.strip is not None
    tracked, rebuilt, points = app._performer_overlays
    assert tracked.visible and rebuilt.visible and points.visible
    app.leave_camera_view(status=None)
    app.camera.target, app.camera.distance = (0.0, 0.0, 0.0), 90.0
    app._camera_changed()
    layer.zone.open = False  # the faces, not the panel's colours
    _frame(window, 2)
    px = _draw_once(window)
    assert _violet(px) > 50
    assert gl.glGetError() == gl.GL_NO_ERROR
    layer.zone.open = True
    _frame(window, 2)
    _press(window, layer, "performer_close", 0)
    assert app.performer_open  # unsaved: refused once, „Verwerfen und schließen“ offered
    layer.item_rects.clear()
    _frame(window, 2)
    _press(window, layer, "performer_discard", 0)
    assert not app.performer_open and app._performer_overlays is None, (layer.last_note, app.performer.close_asked)
