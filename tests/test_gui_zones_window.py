"""Fixed GUI zones (AD-030 §15) in the real pyglet window (xvfb) with the real `install_handlers` and the imgui layer: which
panel sits in which zone, the rectangles, the variants T / S / T+M, folding, a room opening into the right zone, and the
`InputGate` unchanged at the zone edge.

Needs pyglet, imgui-bundle and a display: `xvfb-run -a python -m pytest tests/test_gui_zones_window.py -q` (own process).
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

from gui import zone_layout as zl  # noqa: E402
from pyglet.window import mouse  # noqa: E402

from tests.test_gui_imgui_window import _center, _click, _frame, run  # noqa: E402


@pytest.fixture()
def env():
    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    run.add_demo_objects(app)
    calls = {"press": 0, "release": 0}
    for name, label in (("pointer_press", "press"), ("pointer_release", "release")):
        original = getattr(app, name)

        def spy(*a, _o=original, _l=label, **k):
            calls[_l] += 1
            return _o(*a, **k)

        setattr(app, name, spy)
    _frame(window, 3)
    yield window, app, layer, calls
    layer.close()
    window.close()


def _inside(inner, outer) -> bool:
    return (inner[0] >= outer[0] - 1 and inner[1] >= outer[1] - 1
            and inner[0] + inner[2] <= outer[0] + outer[2] + 1 and inner[1] + inner[3] <= outer[1] + outer[3] + 1)


def _open(window, layer, chip):
    """A panel the way the user opens it: its chip in the toggle row."""
    _click(window, _center(layer.item_rects[("toggle", chip)]))
    _frame(window, 3)


def test_at_the_start_the_outliner_is_left_and_morph_right_and_nothing_overlaps(env):
    window, app, layer, _ = env
    zones = layer.zone_rect_now
    left, right = zones["left"], zones["right"]
    assert left is not None and right is not None
    assert not (left[0] < right[0] + right[2] and right[0] < left[0] + left[2])  # no overlap
    assert left[2] + right[2] <= zl.MAX_FRACTION * window.width + 1  # together at most 55 % of the width
    assert left[0] < window.width * 0.3 and right[0] + right[2] > window.width * 0.7
    # the Outliner's rows are in the left zone, Morph (open at the start) in the right one
    some_row = next(rect for (kind, _), rect in layer.item_rects.items() if kind == "row")
    assert _inside(some_row, left)
    assert layer.zone.selected == "morph" and "morph" in layer._drawn
    assert _inside(layer.item_rects[("morph_new", 0)], right)  # Morph's own button, in the right zone (not under the Outliner)
    assert "outliner" not in layer._drawn  # the left zone holds the Outliner only, no panel of the right one
    # the viewport centre is free
    centre = (window.width / 2, window.height / 2)
    assert not any(r[0] <= centre[0] < r[0] + r[2] and r[1] <= centre[1] < r[1] + r[3] for r in layer.panel_rects)


def test_panel_rects_are_the_bar_the_chip_row_and_the_two_zones_only(env):
    window, app, layer, _ = env
    for chip in ("bone", "likeness"):
        _open(window, layer, chip)
    assert layer.bone_open and layer.likeness_open
    assert len(layer.panel_rects) == 3  # chip row, left zone, right zone (no menu bar in this fixture): no rect per panel
    assert layer.panel_rects[1:] == [pytest.approx(layer.zone_rect_now["left"], abs=1.0),
                                     pytest.approx(layer.zone_rect_now["right"], abs=1.0)]
    # the chip row stays a rectangle of its own (a click on a chip never reaches the viewport) and is above the zones
    chips = layer.panel_rects[0]
    assert chips[1] + chips[3] <= layer.zone_rect_now["left"][1] and chips[1] + chips[3] <= layer.zone_rect_now["right"][1]


def test_the_zones_keep_clear_of_the_hud_strip_at_the_bottom(env):
    window, app, layer, _ = env
    top, bottom = layer.hud_insets
    assert bottom > 0 and top == 0  # the strip is at the bottom by default
    for zone in layer.zone_rect_now.values():
        assert zone[1] + zone[3] <= window.height - bottom


def test_opening_a_panel_selects_its_tab_and_only_that_panel_draws_in_variant_t(env):
    window, app, layer, _ = env
    _open(window, layer, "bone")
    assert layer.zone.selected == "bone" and layer._drawn == {"bone"}
    assert ("bone_chain", 0) in layer.item_rects and _inside(layer.item_rects[("bone_chain", 0)], layer.zone_rect_now["right"])
    _open(window, layer, "likeness")
    assert layer.zone.selected == "likeness" and layer._drawn == {"likeness"}
    _click(window, _center(layer.item_rects[("zone_tab", "morph")]))  # the user picks a tab
    _frame(window, 2)
    assert layer.zone.selected == "morph" and layer._drawn == {"morph"}


def test_variant_s_stacks_every_open_panel_in_one_scrolling_column(env):
    window, app, layer, _ = env
    _open(window, layer, "eye")
    _click(window, _center(layer.item_rects[("zone_variant", zl.STACKED)]))
    _frame(window, 3)
    assert layer.zone.variant == zl.STACKED
    assert layer._drawn == {"morph", "eye"}  # both at once, in the one right-zone window
    assert ("zone_section", "morph") in layer.item_rects and ("zone_section", "eye") in layer.item_rects
    right = layer.zone_rect_now["right"]
    assert _inside(layer.item_rects[("zone_section", "morph")], right)
    # a section folds by its header: the panel's content is not drawn then
    _click(window, _center(layer.item_rects[("zone_section", "morph")]))
    _frame(window, 2)
    assert layer._drawn == {"eye"}
    _click(window, _center(layer.item_rects[("zone_section", "morph")]))
    _frame(window, 2)
    assert layer._drawn == {"morph", "eye"}


def test_variant_tm_pins_morph_above_the_tabs_and_morph_is_not_a_tab(env):
    window, app, layer, _ = env
    _open(window, layer, "bone")
    _click(window, _center(layer.item_rects[("zone_variant", zl.TABS_MORPH)]))
    _frame(window, 3)
    assert layer.zone.variant == zl.TABS_MORPH
    assert layer._drawn == {"morph", "bone"}  # Morph stays visible next to the selected tab
    assert layer.zone.selected == "bone"
    # the pinned Morph sits above the tab bar and the selected panel under it, both inside the zone
    new_btn, chain = layer.item_rects[("morph_new", 0)], layer.item_rects[("bone_chain", 0)]
    assert new_btn[1] < layer.item_rects[("zone_tab", "bone")][1] < chain[1]
    assert _inside(new_btn, layer.zone_rect_now["right"]) and _inside(chain, layer.zone_rect_now["right"])
    # switching back to T: Morph is a tab again, only the selected panel draws
    _click(window, _center(layer.item_rects[("zone_variant", zl.TABS)]))
    _frame(window, 3)
    assert layer._drawn == {"bone"}


def test_each_zone_folds_with_its_button_and_its_chip_opens_it_again(env):
    window, app, layer, calls = env
    _click(window, _center(layer.item_rects[("zone_fold", "left")]))
    _frame(window, 2)
    assert not layer.open_panel and layer.zone_rect_now["left"] is None
    _click(window, _center(layer.item_rects[("zone_fold", "right")]))
    _frame(window, 2)
    assert not layer.zone.open and layer.zone_rect_now["right"] is None
    assert len(layer.panel_rects) == 1  # the chip row alone: the whole window is the viewport
    for x in (60.0, 400.0, 900.0):  # a click anywhere in the window now reaches the viewport
        before = calls["press"]
        _click(window, (x, 300.0))
        assert calls["press"] == before + 1
    _click(window, _center(layer.item_rects[("toggle", "properties")]))
    _click(window, (60.0, 20.0))  # the Outliner chip is the first one
    _frame(window, 2)
    assert layer.zone.open and layer.open_panel
    assert layer.zone_rect_now["left"] is not None and layer.zone_rect_now["right"] is not None


def test_opening_a_panel_unfolds_the_folded_right_zone(env):
    window, app, layer, _ = env
    _click(window, _center(layer.item_rects[("zone_fold", "right")]))
    _frame(window, 2)
    assert layer.zone_rect_now["right"] is None
    _open(window, layer, "likeness")
    assert layer.zone.open and layer.zone_rect_now["right"] is not None and layer.zone.selected == "likeness"


def test_the_gate_is_unchanged_at_the_zone_edge(env):
    window, app, layer, calls = env
    left, right = layer.zone_rect_now["left"], layer.zone_rect_now["right"]
    y = 300.0
    for x, hits_viewport in ((left[0] + left[2] + 3.0, True), (left[0] + left[2] - 3.0, False),
                             (right[0] - 3.0, True), (right[0] + 3.0, False), (window.width / 2, True)):
        before = calls["press"]
        _click(window, (x, y))
        assert calls["press"] == before + (1 if hits_viewport else 0), x
    assert layer._over_panel(right[0] + 5.0, window.height - 300.0)
    assert not layer._over_panel(right[0] - 5.0, window.height - 300.0)


def test_a_room_opens_into_the_right_zone_and_closing_it_goes_back(env):
    window, app, layer, _ = env
    from mirai.interaction.input import Input

    _open(window, layer, "bone")
    app.key_press(Input("key", "3"))  # face mode: the Weight Room opens in 1/2/3
    assert app.open_weight_room(), app.status_message
    _frame(window, 3)
    right = layer.zone_rect_now["right"]
    assert layer.zone.selected == "weight" and layer._drawn == {"weight"}
    assert ("weight_op", "smooth") in layer.item_rects and _inside(layer.item_rects[("weight_op", "smooth")], right)
    assert len(layer.panel_rects) == 3  # no extra window for the room
    # switching rooms (Application closes the first): the new one is selected
    assert app.open_lookdev(), app.status_message  # Application closes the Weight Room first
    _frame(window, 4)
    assert app.lookdev_open and not app.weight_room_open
    assert layer.zone.selected == "lookdev" and layer._drawn == {"lookdev"} and len(layer.panel_rects) == 3
    app.close_lookdev()
    _frame(window, 3)
    assert "lookdev" not in layer._drawn and layer.zone.selected in ("bone", "morph")


def test_the_room_tab_has_a_close_button_that_behaves_like_before(env):
    window, app, layer, _ = env
    from mirai.interaction.input import Input

    app.key_press(Input("key", "3"))
    assert app.open_weight_room(), app.status_message
    _frame(window, 3)
    tab = layer.item_rects[("zone_tab", "weight")]
    _click(window, (tab[0] + tab[2] - 8.0, tab[1] + tab[3] / 2))  # the X at the tab's right end
    _frame(window, 2)
    assert not app.weight_room_open
    assert "weight" not in layer._drawn and layer.zone.selected in ("morph",)


def test_the_brush_mode_never_shares_the_zone_with_a_room(env):
    """Verified for Manu's question 'Brush Mode vs the rooms' (handoff): the mode is a session (owner "brush"); LookDev, Eye
    Lab, Paint and Weight room refuse while it runs and it refuses while one is open - one slot, like a room."""
    window, app, layer, _ = env
    from mirai.interaction.input import Input

    app.key_press(Input("key", "3"))
    assert app.open_brush_mode(), app.status_message
    assert not app.open_weight_room() and not app.open_lookdev()
    app.close_brush_mode()
    assert app.open_weight_room()
    assert not app.open_brush_mode()
