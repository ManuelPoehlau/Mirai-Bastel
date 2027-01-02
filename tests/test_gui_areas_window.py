"""Work areas (AD-030 §16) in the real pyglet window (xvfb): the row, the sections, pins, rooms, the way back.

Needs pyglet, imgui-bundle and a display: `xvfb-run -a python -m pytest tests/test_gui_areas_window.py -q` (own process).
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

from gui import area_model as am  # noqa: E402
from mirai.interaction import commands  # noqa: E402

from tests.test_gui_imgui_window import _center, _click, _frame, run  # noqa: E402


@pytest.fixture()
def env():
    try:
        window, app, layer = run.build(argv=["cube"], areas=True)
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    app.dispatch_command(commands.SET_VERTEX_MODE)
    _frame(window, 3)
    yield window, app, layer
    layer.close()
    window.close()


def _press(window, layer, *item):
    _click(window, _center(layer.item_rects[item]))
    _frame(window, 2)


def _shown(window, layer):
    layer.item_rects.clear()
    _frame(window, 2)
    return {k for kind, k in layer.item_rects if kind == "area_section"}


def test_each_area_draws_its_sections_and_changes_no_document_or_view_state(env):
    window, app, layer = env
    undo, camera, mode = app.history.can_undo(), app.camera.camera_revision, app.selection.mode
    for area in am.AREAS:
        if area != layer.areas.area:
            _press(window, layer, "area", area)
        assert layer.areas.area == area
        layer.areas.unfold |= {s.key for s in am.SECTIONS[area]}  # every section draws unfolded too
        assert _shown(window, layer) == {s.key for s in am.SECTIONS[area]}
        assert ("tl_play", 0) in layer.item_rects  # the timeline is not the area's
    assert app.camera.camera_revision == camera and app.selection.mode is mode
    assert app.history.can_undo() == undo


def test_a_pinned_control_stays_in_every_area(env):
    window, app, layer = env
    _press(window, layer, "area", am.ANIMATION)
    _press(window, layer, "area_pin", "jaw")
    assert layer.areas.pinned == ["jaw"]
    _press(window, layer, "area", am.MODELLING)
    assert "jaw" in _shown(window, layer)
    _press(window, layer, "area_pin", "jaw")
    assert "jaw" not in _shown(window, layer)


def test_a_mode_opened_elsewhere_brings_its_area_and_ends_when_the_artist_leaves(env):
    window, app, layer = env
    _press(window, layer, "area", am.RIGGING)
    assert app.open_brush_mode(), app.status_message
    _frame(window, 3)
    assert layer.areas.area == am.MODELLING and "brush" in layer._drawn
    _press(window, layer, "area", am.ANIMATION)
    assert layer.areas.area == am.ANIMATION and not app.brush_mode_open


def test_the_bone_chain_ends_with_its_panel(env):
    window, app, layer = env
    _press(window, layer, "area", am.RIGGING)
    _press(window, layer, "bone_chain", 0)
    assert app.bone_chain_active
    _press(window, layer, "area", am.SKINNING)
    assert not app.bone_chain_active


def test_the_lookdev_light_stays_on_and_the_row_switches_it_off(env):
    window, app, layer = env
    _press(window, layer, "area", am.LOOKDEV)
    _press(window, layer, "area_room", "lookdev")
    assert app.lookdev_open, app.status_message
    _press(window, layer, "area", am.MODELLING)
    assert app.lookdev_open and layer.areas.area == am.MODELLING
    _press(window, layer, "area_lookdev_off", 0)
    assert not app.lookdev_open


def test_the_old_arrangement_and_back(env):
    window, app, layer = env
    _press(window, layer, "area_mode", 0)
    layer.item_rects.clear()
    _frame(window, 2)
    assert not layer.areas.on and ("toggle", "morph") in layer.item_rects and ("area", am.RIGGING) not in layer.item_rects
    assert app.open_weight_room(), app.status_message
    _frame(window, 2)
    _press(window, layer, "area_mode", 0)
    assert layer.areas.on and layer.areas.area == am.SKINNING and app.weight_room_open


WIDGETS = ("button", "small_button", "checkbox", "radio_button", "selectable", "collapsing_header", "tree_node", "tree_node_ex",
           "slider_float", "slider_int", "slider_float2", "slider_float3", "drag_float", "drag_float2", "drag_float3", "drag_int",
           "input_text", "input_float", "input_int", "combo", "color_edit3", "color_edit4", "color_button", "invisible_button",
           "image_button", "menu_item", "begin_combo", "arrow_button", "v_slider_float", "input_text_with_hint", "input_double")


def _conflicts(window, layer, monkeypatch) -> dict[str, list[str]]:
    """Labels that share one ImGui ID within a frame (ImGui itself reports a conflict only under the mouse)."""
    imgui, seen = layer.area_panel.imgui, {}
    with monkeypatch.context() as patch:
        for name in WIDGETS:
            original = getattr(imgui, name, None)
            if original is None:
                continue

            def record(label, *args, _original=original, _name=name, **kwargs):
                seen.setdefault(imgui.get_id(label), []).append(f"{_name}:{label}")
                return _original(label, *args, **kwargs)

            patch.setattr(imgui, name, record)
        _frame(window, 1)
    assert seen, "the recorder saw no widget"
    return {i: labels for i, labels in seen.items() if len(labels) > 1}


@pytest.mark.parametrize("pins", [(), am.PINNABLE])
def test_no_two_items_share_an_id_in_any_area(env, monkeypatch, pins):
    """Manu 2026-12-23: header and button „Gewichte malen“ were one ID; ImGui showed its error in the artist's window."""
    window, app, layer = env
    layer.areas.pinned = list(pins)
    for area in am.AREAS:
        layer.area_panel.go(area)
        layer.areas.unfold |= {s.key for s in am.SECTIONS[area]}
        _frame(window, 2)
        assert _conflicts(window, layer, monkeypatch) == {}, area


def test_the_eye_lab_shares_no_id_with_the_eye_look_above_it(env, monkeypatch):
    """Both draw a „Pupille“ slider, in one section."""
    window, app, layer = env
    app.add_eye()
    layer.area_panel.go(am.LOOKDEV)
    assert app.open_eye_lab(), app.status_message
    layer.areas.unfold |= {s.key for s in am.SECTIONS[am.LOOKDEV]}
    _frame(window, 3)
    assert layer.areas.area == am.LOOKDEV and _conflicts(window, layer, monkeypatch) == {}


def test_the_timeline_switch_holds_in_every_area_and_beside_weight_painting(env):
    """Manu 2026-12-23 / 12-25: the timeline while weights are painted; one switch for all areas."""
    window, app, layer = env
    assert app.open_weight_room(), app.status_message
    _frame(window, 3)
    assert layer.areas.area == am.SKINNING
    _press(window, layer, "tl_next", 0)
    assert app.animation_frame == 2 and app.weight_room_open
    _press(window, layer, "toggle", "timeline")
    for area in (am.SKINNING, am.ANIMATION, am.MODELLING):
        layer.area_panel.go(area)
        layer.item_rects.clear()
        _frame(window, 2)
        assert ("tl_play", 0) not in layer.item_rects
    _press(window, layer, "toggle", "timeline")
    assert ("tl_play", 0) in layer.item_rects


def test_no_face_section_needs_sideways_scrolling(env):
    """Manu 2026-12-29: every name readable, no sideways scrolling in the Animation area (every step unfolded)."""
    window, app, layer = env
    layer.area_panel.go(am.ANIMATION)
    for name in ("mouthSmileLeft", "Ein_sehr_langer_Name_fuer_ein_Morph_Ziel_0123456789"):
        app.create_morph_target()
        app.rename_morph_target(name, app.morph_current_target)
    assert app.open_performer(), app.status_message
    layer.areas.unfold |= {s.key for s in am.SECTIONS[am.ANIMATION]}
    _frame(window, 4)
    layer.item_rects.clear()
    _frame(window, 2)
    left = min(x for (kind, _k), (x, _y, _w, _h) in layer.item_rects.items() if kind == "area_section")
    right = max(x + w for (kind, _k), (x, _y, w, _h) in layer.item_rects.items() if kind == "area_section")
    wide = {item: x + w - right for item, (x, y, w, _h) in layer.item_rects.items()
            if x >= left and y > 60 and not item[0].startswith("tl_") and x + w > right + 1.0}
    wide.pop(("zone_fold", "right"), None)
    assert wide == {}


def test_the_workflow_line_brings_the_next_step_into_sight(env):
    window, app, layer = env
    layer.area_panel.go(am.ANIMATION)
    _frame(window, 3)
    assert ("face_mesh_load", 0) not in layer.item_rects
    _press(window, layer, "step_go", "video")
    assert ("face_mesh_load", 0) in layer.item_rects
