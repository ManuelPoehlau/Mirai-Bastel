"""Brush Mode M1 in the real pyglet window (xvfb) with the real `install_handlers` and the imgui layer: the chip opens the mode,
its panel draws and reaches `Application` (legend, sliders), a stroke through the window's own key and motion handlers
(no mouse button) writes one History entry, and the pointer over the panel keeps the panel's mouse and breaks the line.

Needs pyglet, imgui-bundle and a display: `xvfb-run -a python -m pytest tests/test_gui_brush_mode_window.py -q` (own process,
like the other window tests).
"""

from __future__ import annotations

import pytest

import tests._bootstrap  # noqa: F401

pytest.importorskip("imgui_bundle")
pyglet = pytest.importorskip("pyglet")

try:
    import main as production  # noqa: F401  (imports pyglet.window)
except Exception as exc:  # no display
    pytest.skip(f"kein GL/Display: {exc}", allow_module_level=True)

from pyglet.window import key, mouse  # noqa: E402

from tests.test_gui_imgui_window import _center, _click, _frame, _to_pyglet, run  # noqa: E402
from tests.test_gui_weight_room_window import _front_point  # noqa: E402


def _send(window, name, *args):
    """One window event, handled now (pyglet queues events outside its event loop until `dispatch_pending_events`)."""
    window.dispatch_event(name, *args)
    window.dispatch_pending_events()


@pytest.fixture()
def env():
    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    from mirai.interaction.input import Input

    app.key_press(Input("key", "3"))  # face mode
    for _ in range(3):
        run.render_frame(window)
    yield window, app, layer
    layer.close()
    window.close()


def test_the_chip_opens_the_mode_the_panel_edits_the_brush_and_the_chip_closes_it(env):
    window, app, layer = env
    _frame(window, 2)
    assert ("toggle", "brush") in layer.item_rects and not app.brush_mode_open
    _click(window, _center(layer.item_rects[("toggle", "brush")]))
    assert app.brush_mode_open, app.status_message
    _frame(window, 3)
    for brush in ("pinch", "inflate", "smooth", "relax"):
        assert ("brush_row", brush) in layer.item_rects
    assert ("brush_radius", 0) in layer.item_rects and ("brush_strength", 0) in layer.item_rects
    _click(window, _center(layer.item_rects[("brush_row", "relax")]))
    assert app.brush_editing == "relax"
    _frame(window, 2)
    x, y, w, h = layer.item_rects[("brush_radius", 0)]  # drag the radius slider to the right
    start, end = _to_pyglet(window, (x + 2, y + h / 2)), _to_pyglet(window, (x + w * 0.8, y + h / 2))
    before = app.brush_settings("relax").radius_step
    window.dispatch_event("on_mouse_motion", *start, 0, 0)
    _frame(window, 1)
    window.dispatch_event("on_mouse_press", *start, mouse.LEFT, 0)
    _frame(window, 1)
    for i in range(1, 7):
        window.dispatch_event("on_mouse_drag", start[0] + (end[0] - start[0]) * i / 6, start[1],
                              (end[0] - start[0]) / 6, 0, mouse.LEFT, 0)
        _frame(window, 1)
    window.dispatch_event("on_mouse_release", *end, mouse.LEFT, 0)
    _frame(window, 2)
    assert app.brush_settings("relax").radius_step > before
    assert app.brush_settings("pinch").radius_step == before  # per brush
    _click(window, _center(layer.item_rects[("toggle", "brush")]))
    assert not app.brush_mode_open


def test_a_stroke_through_the_window_handlers_needs_no_mouse_button(env):
    window, app, layer = env
    app.open_brush_mode()
    _frame(window, 3)
    px, py = _front_point(window, app)
    history = len(app.history)
    _send(window, "on_mouse_motion", px, py, 0, 0)
    _frame(window, 1)
    _send(window, "on_key_press", key.I, 0)
    assert app.brush_held and app.brush_stroking
    for i in range(1, 12):
        _send(window, "on_mouse_motion", px - 3 * i, py, -3, 0)
        _frame(window, 1)
    _send(window, "on_key_release", key.I, 0)
    _frame(window, 2)
    assert not app.brush_held
    assert len(app.history) == history + 1, app.status_message
    assert app.history._undo_stack[-1].description == "Inflate stroke"
    assert not app.pointer.active  # no button was ever down
    app.key_press(__import__("mirai.interaction.input", fromlist=["Input"]).Input("key", "z", frozenset({"ctrl"})))
    assert len(app.history) == history


def test_the_pointer_over_the_panel_keeps_the_panels_mouse_and_breaks_the_line(env):
    window, app, layer = env
    app.open_brush_mode()
    _frame(window, 3)
    assert not layer._gesture_running()  # the mode's session leaves the panels usable
    rect = layer.panel_rects[-1]
    inside = _center(rect)
    px, py = _front_point(window, app)
    _send(window, "on_mouse_motion", px, py, 0, 0)
    _frame(window, 1)
    _send(window, "on_key_press", key.S, 0)
    for i in range(1, 6):
        _send(window, "on_mouse_motion", px - 2 * i, py, -2, 0)
    stroke = app._brush.session.stroke
    assert stroke is not None and stroke.last is not None
    x, y = _to_pyglet(window, inside)
    _send(window, "on_mouse_motion", x, y, 40, 0)  # over a panel: the panel takes it, the line breaks
    _frame(window, 1)
    assert layer.gate.hovering_panel and stroke.last is None
    _send(window, "on_key_release", key.S, 0)
    _frame(window, 1)
    assert not app.brush_held


from tests.test_gui_menus import env as menu_env  # noqa: E402,F401  (the fixture: a window with the SPACE menu wired)


def test_space_opens_the_menu_between_strokes_but_not_while_a_brush_key_is_held(menu_env):
    window, app, layer, files, calls = menu_env
    app.key_press(__import__("mirai.interaction.input", fromlist=["Input"]).Input("key", "3"))
    assert app.open_brush_mode(), app.status_message
    _send(window, "on_mouse_motion", 400, 300, 0, 0)
    _send(window, "on_key_press", key.I, 0)
    assert app.brush_held
    _send(window, "on_key_press", key.SPACE, 0)
    _frame(window, 3)
    assert not layer.popup_open  # a key is down: no menu in the middle of a stroke
    _send(window, "on_key_release", key.SPACE, 0)
    _send(window, "on_key_release", key.I, 0)
    assert not app.brush_held
    _send(window, "on_key_press", key.SPACE, 0)
    _frame(window, 3)
    assert layer.popup_open  # between strokes the SPACE menu (and with it the row "Brush Mode schließen") opens
    from gui import brush_model

    assert brush_model.menu_label(app) == brush_model.MENU_CLOSE
    assert brush_model.toggle(app) is True and not app.brush_mode_open
    assert brush_model.menu_label(app) == brush_model.MENU_OPEN
