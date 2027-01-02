"""The section „Live-Vorschau“ in the real pyglet window (AD-053 §24, trial): it draws, its controls reach the app, and
it needs no sideways scrolling.

`xvfb-run -a python -m pytest tests/test_gui_live_window.py -q` (own process, like the other window tests)."""

from __future__ import annotations

import pytest

import tests._bootstrap  # noqa: F401

pytest.importorskip("imgui_bundle")
pytest.importorskip("pyglet")

try:
    import main as production  # noqa: F401  (imports pyglet.window)
except Exception as exc:  # no display
    pytest.skip(f"kein GL/Display: {exc}", allow_module_level=True)

from gui import area_model as am  # noqa: E402
from mirai.capture import live_link  # noqa: E402
from tests.test_gui_areas_window import _press, env  # noqa: E402,F401  (env: fixture)
from tests.test_gui_imgui_window import _frame  # noqa: E402


def test_the_section_draws_and_its_controls_reach_the_app(env):  # noqa: F811
    window, app, layer = env
    layer.area_panel.go(am.ANIMATION)
    layer.areas.unfold.add("live")
    _frame(window, 3)
    face = app.live_face
    _press(window, layer, "live_level", "stark")
    assert face.level == "stark"
    _press(window, layer, "live_on", 0)
    assert not face.on and app.status_message.startswith("Live: ")  # no performer profile: it says so
    face.receiver = live_link.Receiver(0)  # as if it ran and nothing came yet
    _frame(window, 2)
    assert face.silent
    _press(window, layer, "live_on", 0)
    assert not face.on and app.status_message.startswith("Live aus")
    for item in (("live_neutral", 0), ("live_report", 0)):
        assert item in layer.item_rects, item
