"""AD-042 §8.2: the panel „Kamera“ in the real pyglet window (xvfb) with the imgui layer - „Neu aus Ansicht“,
„Durchschauen“, a focal button and „Kamera fixieren“ reach `Application`; the frame draws the gate and a photo; the
panel holds no document state.

Needs pyglet, imgui-bundle and a display: `xvfb-run -a python -m pytest tests/test_gui_likeness_panel_window.py -q`
(own process, like `test_gui_imgui_window.py`)."""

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

from tests.test_gui_imgui_window import _center, _click, _frame, run  # noqa: E402


@pytest.fixture()
def env():
    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    run.render_frame(window)  # Morph is open at start; a panel the user opens afterwards is the selected one
    layer.likeness_open = True
    for _ in range(3):
        run.render_frame(window)
    yield window, app, layer
    layer.close()
    window.close()


def test_the_panel_creates_looks_through_and_fixes_a_camera(env, tmp_path):
    from mirai.iris_import import encode_png

    window, app, layer = env
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_new", 0)]))
    assert app.likeness.cameras and app.likeness.cameras[0].name == "Kamera 1", app.status_message
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_look", 0)]))
    assert app.camera_view_open, app.status_message
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_focal", 85)]))
    assert app.likeness.cameras[0].lens.focal_mm == 85.0 and app.view_text.endswith("85 mm")
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_fix", 0)]))
    assert app.likeness.cameras[0].fixed
    _click(window, _center(layer.item_rects[("likeness_more", 0)]))
    path = tmp_path / "p.png"
    path.write_bytes(encode_png(np.full((60, 80, 4), 180, np.uint8)))
    assert app.load_likeness_photo(0, path)
    for _ in range(3):  # the window's tick (scheduled on the clock in `main`) - here by hand
        app.update_viewport(1 / 60)
    _frame(window, 3)  # frames with the photo, the gate and „Mehr“ open
    assert app.likeness.cameras[0].photo is not None and app.viewport.backdrop.image is not None
    assert app.viewport.backdrop_pass.uploads == 1
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_look", 0)]))  # „Verlassen“
    assert not app.camera_view_open and app.viewport.backdrop is None


def test_the_m2_rows_compare_and_hold_the_photo(env, tmp_path):
    """AD-042 §18.6: the compare radio reaches `Application`, „Nur Foto (halten)“ holds while pressed only."""
    from mirai.iris_import import encode_png

    window, app, layer = env
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_new", 0)]))
    path = tmp_path / "p.png"
    path.write_bytes(encode_png(np.full((60, 80, 4), 180, np.uint8)))
    assert app.load_likeness_photo(0, path)
    for _ in range(3):
        app.update_viewport(1 / 60)
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_look", 0)]))
    assert app.camera_view_open
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_compare", "front")]))
    assert app.likeness.compare == "front" and app.viewport.backdrop.placement == "front"
    _frame(window, 2)
    x, y = _center(layer.item_rects[("likeness_flip", 0)])
    px, py = x, window.height - y
    window.dispatch_event("on_mouse_motion", px, py, 0, 0)
    _frame(window, 1)
    window.dispatch_event("on_mouse_press", px, py, pyglet.window.mouse.LEFT, 0)
    _frame(window, 2)
    assert app.likeness.flip_held and app.viewport.backdrop.opacity == 1.0
    window.dispatch_event("on_mouse_release", px, py, pyglet.window.mouse.LEFT, 0)
    _frame(window, 2)
    assert not app.likeness.flip_held
    assert app.dolly_zoom_likeness(0, 100.0)  # the drag row's call, as the panel makes it
    _frame(window, 2)
    assert ("likeness_dolly", 0) in layer.item_rects


def test_the_check_section_turns_the_outline_on(env):
    """AD-042 §19.7: „Prüfen“ → „Umriss“, its style and colour reach `Application`; the real frame draws it."""
    window, app, layer = env
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_new", 0)]))
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_look", 0)]))
    assert app.camera_view_open
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_outline", 0)]))
    assert app.likeness.outline and app.viewport.outline is not None
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_outline_style", "inner")]))
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_outline_colour", "yellow")]))
    _frame(window, 2)
    assert app.viewport.outline.style == "inner" and app.viewport.outline.colour == (1.0, 1.0, 0.0)
    assert app.viewport.outline_pass.draws > 0 and not app.viewport.outline_pass.failed


def test_the_marks_section_places_a_mark_and_the_frame_draws_it(env, tmp_path):
    """AD-042 §20.4 / §20.5: „Merkpunkte“ → „Setzen“ starts the tool, a click in the viewport places the first name, the
    window draws the mark over the frame (white while hovered), „Fertig“ ends the tool."""
    from pyglet import gl

    from mirai.iris_import import encode_png

    window, app, layer = env
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_new", 0)]))
    path = tmp_path / "p.png"
    path.write_bytes(encode_png(np.full((60, 80, 4), 90, np.uint8)))
    assert app.load_likeness_photo(0, path)
    for _ in range(3):
        app.update_viewport(1 / 60)
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_look", 0)]))
    assert app.camera_view_open
    _frame(window, 2)
    hx, hy, _hw, hh = layer.item_rects[("likeness_marks", 0)]
    _click(window, (hx + 30, hy + hh / 2))  # the header opens (it spans the panel's width: click its text)
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_marks_tool", 0)]))
    assert app.likeness_marks_tool is not None, app.status_message
    first = app.likeness.mark_names[0].name
    cx, cy = app.viewport_width / 2, app.viewport_height / 2
    _click(window, (cx, window.height - cy))
    assert first in app.likeness.cameras[0].marks, app.status_message
    _frame(window, 2)
    items = app.likeness_mark_items()
    assert len(items) == 1 and items[0].label == first
    assert [m for m, _parts in production._MARKS_DRAW["marks"]] == items
    # the ring is drawn: a white pixel near the mark (the photo is a flat grey 90)
    x0, y0 = int(items[0].x) - 10, int(items[0].y) - 10
    buf = (gl.GLubyte * (21 * 21 * 4))()
    gl.glReadPixels(x0, y0, 21, 21, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, buf)
    px = np.frombuffer(buf, np.uint8).reshape(21, 21, 4)
    assert (px[..., :3].min(axis=2) > 230).any()
    _frame(window, 2)
    # the panel works while the tool runs: a click on a name row chooses it and places nothing
    bottom = max(r[1] + r[3] for r in layer.panel_rects)
    pick = next(n.name for n in app.likeness.mark_names[2:]
                if layer.item_rects[("likeness_mark", n.name)][1] + 20 < bottom)  # a row the panel shows unscrolled
    rx, ry, _rw, rh = layer.item_rects[("likeness_mark", pick)]
    _click(window, (rx + 20, ry + rh / 2))
    assert app.likeness.mark_current == pick and list(app.likeness.cameras[0].marks) == [first]
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_marks_tool", 0)]))  # „Fertig“
    assert app.likeness_marks_tool is None and list(app.likeness.cameras[0].marks) == [first]


def test_the_model_target_places_a_model_point_and_the_frame_draws_its_arrow(env, tmp_path):
    """AD-042 §21.6 / §21.7: „Klick auf: Modell“ in the real window, a click on the cube places a model point; with a
    photo mark of the same name beside it the frame shows the yellow arrow between them."""
    from pyglet import gl

    from mirai import likeness_points as P
    from mirai.iris_import import encode_png

    window, app, layer = env
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_new", 0)]))
    path = tmp_path / "p.png"
    path.write_bytes(encode_png(np.full((60, 80, 4), 90, np.uint8)))
    assert app.load_likeness_photo(0, path)
    for _ in range(3):
        app.update_viewport(1 / 60)
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_look", 0)]))
    assert app.camera_view_open
    _frame(window, 2)
    hx, hy, _hw, hh = layer.item_rects[("likeness_marks", 0)]
    _click(window, (hx + 30, hy + hh / 2))
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_marks_tool", 0)]))
    assert app.likeness_marks_tool is not None, app.status_message
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("likeness_mark_target", "model")]))
    assert app.likeness.mark_target == "model"
    first = app.likeness.mark_current
    cx, cy = app.viewport_width / 2, app.viewport_height / 2
    _click(window, (cx, window.height - cy))
    assert list(app.likeness.model_points) == [first], app.status_message
    p = app._likeness_room.model_point_px()[first]
    assert abs(p[0] - cx) < 1.0 and abs(p[1] - cy) < 1.0
    assert app.place_likeness_mark(0, first, *app._likeness_room.uv_at(0, p[0] + 80.0, p[1]))
    _frame(window, 3)
    arrows = [i for i in app.likeness_mark_items() if isinstance(i, P.ArrowDraw)]
    assert len(arrows) == 1
    # the shaft's middle is yellow
    x0, y0 = int(p[0] + 40.0) - 3, int(p[1]) - 3
    buf = (gl.GLubyte * (7 * 7 * 4))()
    gl.glReadPixels(x0, y0, 7, 7, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, buf)
    px = np.frombuffer(buf, np.uint8).reshape(7, 7, 4)
    yellow = (px[..., 0] > 200) & (px[..., 1] > 170) & (px[..., 2] < 120)
    assert yellow.any()


def test_a_moving_arrow_keeps_its_shapes(env):
    """AD-042 §21.7: a point that moves (a stroke) moves its square and re-points its arrow - the same shapes."""
    from mirai.likeness_points import ArrowDraw, PointDraw

    items = [ArrowDraw(100.0, 100.0, 160.0, 120.0), PointDraw(100.0, 100.0, "")]
    production.draw_likeness_marks(items)
    before = [parts for _m, parts in production._MARKS_DRAW["marks"]]
    production.draw_likeness_marks([ArrowDraw(110.0, 95.0, 160.0, 120.0), PointDraw(110.0, 95.0, "")])
    after = [parts for _m, parts in production._MARKS_DRAW["marks"]]
    assert after[0] is before[0] and after[1] is before[1]
    shaft = after[0][3]  # the first yellow stroke (after the three shadow strokes)
    assert (shaft.x, shaft.y, shaft.x2, shaft.y2) == (110.0, 95.0, 160.0, 120.0)
    production.draw_likeness_marks([])
    assert production._MARKS_DRAW["marks"] == []


def test_the_mark_drawing_rebuilds_only_what_changed(env):
    """AD-042 §20.5: a mark that only moved keeps its shapes (shifted), one whose look changed is rebuilt, the others
    are kept; an empty list clears the batch."""
    from mirai.likeness_marks import HELD, MarkDraw

    window, app, layer = env
    items = [MarkDraw(100.0 + 20 * i, 200.0, f"P{i}", anchor=i == 0) for i in range(5)]
    production.draw_likeness_marks(items)
    before = [parts for _m, parts in production._MARKS_DRAW["marks"]]
    moved = list(items)
    moved[2] = MarkDraw(150.0, 230.0, "P2", HELD)
    production.draw_likeness_marks(moved)
    after = [parts for _m, parts in production._MARKS_DRAW["marks"]]
    assert all(after[i] is before[i] for i in (0, 1, 3, 4)) and after[2] is not before[2]  # the look changed
    held = after[2]
    dragged = list(moved)
    dragged[2] = MarkDraw(175.0, 210.0, "P2", HELD)
    production.draw_likeness_marks(dragged)
    after = [parts for _m, parts in production._MARKS_DRAW["marks"]]
    assert after[2] is held  # only moved: the same shapes, shifted
    ring, label = held[1], held[-1]
    assert (ring.x, ring.y) == (175.0, 210.0)
    fresh = production._mark_shapes(dragged[2], production._MARKS_DRAW["batch"], production._MARKS_DRAW["groups"])
    assert (label.x, label.y) == (fresh[-1].x, fresh[-1].y)  # where a rebuild would put it
    for part in fresh:
        part.delete()
    production.draw_likeness_marks(moved[:3])
    assert len(production._MARKS_DRAW["marks"]) == 3
    production.draw_likeness_marks([])
    assert production._MARKS_DRAW["marks"] == []
