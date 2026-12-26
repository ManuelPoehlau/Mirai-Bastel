"""Fixed GUI zones (AD-030 §15, Manu 2026-12-01/03, `PROVISIONAL`): the pure layout and the right zone's state, headless."""

from __future__ import annotations

import pytest

import tests._bootstrap  # noqa: F401

from gui import zone_layout as zl  # noqa: E402


def _overlap(a, b) -> bool:
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def test_two_zones_sit_at_the_window_edges_with_the_centre_free():
    left, right = zl.zone_rects(1600.0, 900.0, 40.0, 0.0, True, True)
    assert left[2] == zl.LEFT_WIDTH and right[2] == zl.RIGHT_WIDTH  # the constants, wide window
    assert left[0] == zl.MARGIN and right[0] + right[2] == pytest.approx(1600.0 - zl.MARGIN)
    assert not _overlap(left, right)
    assert left[1] == right[1] == 40.0 and left[3] == right[3] == 900.0 - zl.MARGIN - 40.0
    centre_x = (left[0] + left[2], right[0])
    assert centre_x[1] - centre_x[0] > 800.0  # the viewport keeps the middle


def test_both_zones_together_take_at_most_55_percent_of_the_window_width():
    for width in (1024.0, 1280.0, 800.0, 640.0):
        left, right = zl.zone_rects(width, 768.0, 40.0, 0.0, True, True)
        assert left[2] + right[2] <= zl.MAX_FRACTION * width + 1e-6
        assert left[2] / right[2] == pytest.approx(zl.LEFT_WIDTH / zl.RIGHT_WIDTH)  # shrunk in proportion
    assert zl.zone_widths(2000.0, True, True) == (zl.LEFT_WIDTH, zl.RIGHT_WIDTH)
    # one zone alone is capped at the fraction too, never wider than its constant
    assert zl.zone_widths(400.0, False, True) == (0.0, pytest.approx(0.55 * 400.0))


def test_a_folded_zone_has_no_rectangle_and_the_strip_at_the_bottom_is_kept_clear():
    left, right = zl.zone_rects(1280.0, 800.0, 40.0, 66.0, False, True)
    assert left is None and right is not None
    assert right[1] + right[3] == pytest.approx(800.0 - 66.0 - zl.MARGIN)
    assert zl.zone_rects(1280.0, 800.0, 40.0, 0.0, False, False) == (None, None)
    assert zl.zone_rects(1280.0, 100.0, 40.0, 66.0, True, True)[0][3] == zl.MIN_HEIGHT  # a tiny window keeps a usable height


def test_only_the_outliner_is_in_the_left_zone():
    assert zl.zone_of("outliner") == "left"
    assert all(zl.zone_of(k) == "right" for k in zl.ORDER)


def test_entries_keep_one_order_with_the_room_first_and_rooms_and_brush_are_closable():
    keys = ["goz", "morph", "bone", "paint", "eye", "likeness", "brush"]
    got = zl.entries(keys)
    assert [e.key for e in got] == ["paint", "brush", "morph", "bone", "eye", "likeness", "goz"]
    assert {e.key for e in got if e.closable} == {"paint", "brush"}
    assert zl.entries([]) == []
    with pytest.raises(ValueError):
        zl.entries(["outliner"])


def test_every_panel_of_the_handoff_has_a_title_and_a_slot():
    assert set(zl.TITLES) == set(zl.ORDER) == {"eye_lab", "paint", "weight", "face_map", "performer", "lookdev",
                                                "brush", "morph", "bone", "eye", "likeness", "goz"}  # AD-053: performer


def test_the_first_frame_selects_the_first_entry_and_a_newly_opened_one_is_selected():
    zone = zl.RightZone()
    view = zone.update(zl.entries(["morph"]))
    assert view.selected == "morph" and [e.key for e in view.body] == ["morph"] and view.pinned is None
    view = zone.update(zl.entries(["morph", "bone"]))
    assert view.selected == "bone" and view.force_selected  # opening selects it
    view = zone.update(zl.entries(["morph", "bone"]))
    assert view.selected == "bone" and not view.force_selected  # then it stays, nothing forced
    zone.select("morph")  # the user clicks the other tab
    assert zone.update(zl.entries(["morph", "bone"])).selected == "morph"


def test_a_room_that_opens_is_selected_and_closing_it_falls_back_to_the_first_entry():
    zone = zl.RightZone()
    zone.update(zl.entries(["morph", "bone"]))
    view = zone.update(zl.entries(["lookdev", "morph", "bone"]))
    assert view.selected == "lookdev" and view.force_selected
    view = zone.update(zl.entries(["morph", "bone"]))  # the room closes (any way: its X, Esc, the toggle)
    assert view.selected == "morph" and view.force_selected
    assert zone.update([]).selected is None


def test_switching_rooms_selects_the_new_room():
    zone = zl.RightZone()
    zone.update(zl.entries(["paint", "morph"]))
    view = zone.update(zl.entries(["weight", "morph"]))  # Application closed the Paint Room, the Weight Room opened
    assert view.selected == "weight" and [e.key for e in view.body] == ["weight", "morph"]


def test_two_panels_opening_in_one_frame_select_the_foremost_of_them():
    zone = zl.RightZone()
    view = zone.update(zl.entries(["goz", "eye", "bone"]))
    assert view.selected == "bone"


def test_opening_a_panel_unfolds_a_folded_zone_but_an_open_one_stays_folded():
    zone = zl.RightZone()
    zone.update(zl.entries(["morph"]))
    zone.open = False
    zone.update(zl.entries(["morph"]))
    assert zone.open is False  # nothing new: it stays folded
    zone.update(zl.entries(["morph", "eye"]))
    assert zone.open is True


def test_the_pinned_variant_keeps_morph_above_the_tabs():
    zone = zl.RightZone()
    zone.set_variant(zl.TABS_MORPH)
    view = zone.update(zl.entries(["morph", "bone", "eye"]))
    assert view.pinned.key == "morph" and [e.key for e in view.body] == ["bone", "eye"]
    assert view.selected in ("bone", "eye")  # the pinned panel is never a tab
    view = zone.update(zl.entries(["bone", "eye"]))  # Morph folded away: nothing pinned
    assert view.pinned is None
    zone.set_variant(zl.TABS)
    assert zone.update(zl.entries(["morph", "bone"])).pinned is None  # plain T: Morph is a tab again
    with pytest.raises(ValueError):
        zone.set_variant("floating")


def test_a_modal_inside_an_entry_keeps_it_selected():
    zone = zl.RightZone()
    zone.update(zl.entries(["paint", "morph"]))
    zone.select("morph")
    view = zone.update(zl.entries(["paint", "morph"]), keep="paint")  # the brush picker of the Paint Room is open
    assert view.selected == "paint" and view.force_selected
