"""Work areas (AD-030 §16), the pure part: every panel has a place, pins, rooms, the timeline per area."""

import pytest

import tests._bootstrap  # noqa: F401

from gui import area_model as am
from gui import zone_layout as zl


def test_every_room_of_the_right_zone_has_a_home_that_shows_it():
    assert set(am.ROOM_HOMES) == set(zl.CLOSABLE)
    for area, section in am.ROOM_HOMES.values():
        assert section in {s.key for s in am.SECTIONS[area]}


def test_every_section_is_drawn_by_the_panel_and_the_cameras_are_everywhere():
    from gui.area_panel import AreaPanel

    for sections in am.SECTIONS.values():
        keys = [s.key for s in sections]
        assert len(keys) == len(set(keys)) and "cameras" in keys
        assert all(callable(getattr(AreaPanel, f"_{k}")) for k in keys)


def test_a_pinned_section_is_on_top_everywhere_and_never_twice():
    st = am.AreaState(True)
    st.toggle_pin("morph_weights")
    st.toggle_pin("jaw")
    for area in am.AREAS:
        st.area = area
        assert [s.key for s in st.pinned_sections()] == ["jaw", "morph_weights"]
        assert not {"jaw", "morph_weights"} & {s.key for s in st.sections()}
    st.toggle_pin("jaw")
    assert st.pinned == ["morph_weights"]
    with pytest.raises(ValueError):
        st.toggle_pin("goz")


def test_a_room_that_opens_brings_its_area_once():
    st = am.AreaState(True)
    assert st.follow_rooms(["weight"]) and st.area == am.SKINNING and "weight" in st.unfold
    st.area = am.RIGGING
    assert not st.follow_rooms(["weight"]) and st.area == am.RIGGING


def test_leaving_ends_what_holds_the_mouse_but_not_the_lookdev_light():
    assert am.rooms_to_close(am.RIGGING, ["paint", "lookdev"]) == ["paint"]
    assert am.rooms_to_close(am.LOOKDEV, ["paint", "eye_lab", "lookdev"]) == []


def test_the_timeline_is_open_in_animation_and_switched_per_area():
    st = am.AreaState(True)
    assert not st.timeline_open
    st.toggle_timeline()
    assert st.timeline_open
    st.area = am.ANIMATION
    assert st.timeline_open
    st.toggle_timeline()
    st.area = am.MODELLING
    assert st.timeline_open
