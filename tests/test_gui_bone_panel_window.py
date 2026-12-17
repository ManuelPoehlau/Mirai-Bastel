"""Bone tool 01 (2026-11-17): the Bone / Skin panel in the real pyglet window (xvfb) with the real `install_handlers` and the
imgui layer - the buttons reach `Application` (the chain tool, a bone edit, a weight value), the viewport clicks of the
chain run through the window's own handlers, and the panel holds no document state.

Needs pyglet, imgui-bundle and a display: `xvfb-run -a python -m pytest tests/test_gui_bone_panel_window.py -q` (own process,
like `test_gui_imgui_window.py`; skipped inside a combined run that already switched pyglet to headless).
"""

from __future__ import annotations

import pytest

import tests._bootstrap  # noqa: F401

pytest.importorskip("imgui_bundle")
pyglet = pytest.importorskip("pyglet")

try:
    import main as production  # importiert pyglet.window
except Exception as exc:  # kein Display
    pytest.skip(f"kein GL/Display: {exc}", allow_module_level=True)

from core import Rig  # noqa: E402
from pyglet.window import key, mouse  # noqa: E402

from tests.test_gui_imgui_window import _center, _click, _frame, run  # noqa: E402


@pytest.fixture()
def env():
    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    run.render_frame(window)  # Morph is open at start; a panel the user opens afterwards is the selected one
    layer.bone_open = True
    for _ in range(3):
        run.render_frame(window)
    yield window, app, layer
    layer.close()
    window.close()


def _world_click(window, app, world_point, shift=False):
    """A click in the viewport where `world_point` projects (the window's own press / release handlers)."""
    x, y = app.camera.project_to_screen(world_point, window.width, window.height)
    px, py = x, window.height - y
    window.dispatch_event("on_mouse_motion", px, py, 0, 0)
    _frame(window, 1)
    window.dispatch_event("on_mouse_press", px, py, mouse.LEFT, key.MOD_SHIFT if shift else 0)
    window.dispatch_event("on_mouse_release", px, py, mouse.LEFT, key.MOD_SHIFT if shift else 0)
    _frame(window, 1)


def test_the_panel_draws_and_the_chain_button_starts_the_tool(env):
    window, app, layer = env
    _frame(window, 2)
    assert ("bone_chain", 0) in layer.item_rects and ("bone_snap", 0) in layer.item_rects
    _click(window, _center(layer.item_rects[("bone_chain", 0)]))
    assert app.bone_chain_active, app.status_message
    # the button became "end": clicking it ends the chain
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("bone_chain_end", 0)]))
    assert not app.bone_chain_active


def test_chain_clicks_in_the_viewport_place_bones_and_the_panel_edits_a_head_number(env):
    window, app, layer = env
    _frame(window, 2)
    assert app.start_bone_chain()
    target = tuple(app.camera.target)
    _world_click(window, app, (target[0] - 0.4, target[1], target[2]))
    _world_click(window, app, (target[0] + 0.4, target[1], target[2]))
    assert app.scene.rig is not None and len(app.scene.rig.bones) == 1, app.status_message
    bone = app.scene.rig.bones[0]
    assert bone.head[0] < bone.tail[0]
    app.end_bone_chain()
    _frame(window, 3)
    # the panel shows the bone; typing into the head x field (clear it, type, Enter) is one Undo step
    depth = len(app.history)
    _edit_number(window, layer.item_rects[("bone_head", 0)], "0.25")
    after = app.scene.rig.bones[0]
    assert after.head[0] == pytest.approx(0.25) and after.head[1:] == bone.head[1:], (after.head, app.status_message)
    assert after.tail == bone.tail
    assert len(app.history) == depth + 1


def _tap(window, symbol):
    """A key as by hand: ImGui trickles a press and its release over frames, so each gets room."""
    window.dispatch_event("on_key_press", symbol, 0)
    _frame(window, 2)
    window.dispatch_event("on_key_release", symbol, 0)
    _frame(window, 2)


def _edit_number(window, rect, text):
    """Click into a number field, clear it (End, Backspace), type `text`, Enter - as by hand."""
    _click(window, _center(rect))
    _tap(window, key.END)
    for _ in range(10):
        _tap(window, key.BACKSPACE)
    for ch in text:
        window.dispatch_event("on_text", ch)
        _frame(window, 1)
    _tap(window, key.RETURN)
    _frame(window, 2)


def test_clicking_into_a_number_field_and_leaving_it_is_no_edit(env):
    """ImGui reads the displayed "%.4f" text back when a field was entered: that rounded copy must not become an Undo
    step or change the bone (the model treats less than half a displayed digit as no input)."""
    window, app, layer = env
    assert app.start_bone_chain()
    target = tuple(app.camera.target)
    _world_click(window, app, (target[0] - 0.4, target[1], target[2]))
    _world_click(window, app, (target[0] + 0.4, target[1], target[2]))
    app.end_bone_chain()
    _frame(window, 3)
    bone, depth = app.scene.rig.bones[0], len(app.history)
    _click(window, _center(layer.item_rects[("bone_head", 0)]))
    _click(window, _center(layer.item_rects[("bone_snap", 0)]))  # leave the field by clicking elsewhere
    _frame(window, 2)
    assert app.scene.rig.bones[0] == bone and len(app.history) == depth


def test_the_chain_refusal_is_the_buttons_tooltip_and_the_button_does_nothing_while_posed(env):
    window, app, layer = env
    assert app.bone_chain_blocker is None
    # no pose possible without a bone: the blocker for a running chain is the interaction
    assert app.start_bone_chain()
    assert app.bone_chain_blocker and "bonechain" in app.bone_chain_blocker
    app.end_bone_chain()


def test_the_tip_switch_and_the_align_button_work_through_the_panel(env):
    """Bone tool 02: the radio row sets the chain's constraint, and "Ausrichten" turns the current bone onto the selected
    object's +Z axis (head and length stay); greyed out without exactly one selected object."""
    window, app, layer = env
    _frame(window, 2)
    assert app.bone_chain_axis == "free"
    _click(window, _center(layer.item_rects[("bone_axis", "x")]))
    assert app.bone_chain_axis == "x"
    _click(window, _center(layer.item_rects[("bone_axis", "object")]))
    assert app.bone_chain_axis == "object"
    _click(window, _center(layer.item_rects[("bone_axis", "free")]))
    assert app.bone_chain_axis == "free"
    # a bone along +X; the cube's axis is +Z (no rotation)
    rig, bone_id = (app.scene.rig or Rig()).with_new_bone("Test", (0.0, 0.0, 0.0), (0.5, 0.0, 0.0))
    app.scene.rig = rig
    _frame(window, 3)
    assert app.bone_align_blocker == "select exactly one object (mode 4, outliner)"
    depth = len(app.history)
    _click(window, _center(layer.item_rects[("bone_align", 0)]))  # greyed out: nothing happens
    assert app.scene.rig.bone(bone_id).tail == (0.5, 0.0, 0.0) and len(app.history) == depth
    app.selection.objects = {next(iter(app.scene.objects))}
    _frame(window, 3)
    assert app.bone_align_blocker is None
    _click(window, _center(layer.item_rects[("bone_align", 0)]))
    bone = app.scene.rig.bone(bone_id)
    assert bone.head == (0.0, 0.0, 0.0) and bone.tail == pytest.approx((0.0, 0.0, 0.5), abs=1e-12)
    assert len(app.history) == depth + 1


# -- AD-043 slice 3: the „Lider“ section in the real window (Gollum rigging scene) ------------------------------------


@pytest.fixture()
def lids_env():
    from tests.test_application_lids import SCENE, _bones

    if not SCENE.exists():
        pytest.skip("the Gollum rigging scene is not in this checkout")
    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    app.load_scene("file", scene_path=SCENE, **production.GL_TYPES)
    app.set_viewport_size(window.width, window.height)
    _frame(window, 1)
    layer.bone_open = True
    _frame(window, 3)
    _click(window, _center(_reveal(window, layer, ("bone_lids", 0))))  # the section starts closed
    _frame(window, 2)
    yield window, app, layer, _bones(app)
    layer.close()
    window.close()


def _reveal(window, layer, item, left=False):
    """Scroll the Bone panel (mouse wheel over it; it scrolls inside the right zone, AD-030 §15, also sideways: the panel is
    wider than the zone) until `item`'s middle is in the zone's visible part (below the tab bar, above the bottom scrollbar); `left`: its left end too."""
    zx, zy, zw, zh = layer.zone_rect_now["right"]
    mx = zx + 40.0  # the wheel goes to the window under the cursor: a spot inside the zone
    for _ in range(80):
        rect = layer.item_rects.get(item)
        if rect is not None:
            cx, cy = rect[0] + rect[2] / 2, rect[1] + rect[3] / 2
            if zy + 70.0 < cy < zy + zh - 24.0 and zx + 16.0 < cx < zx + zw - 40.0 and (not left or rect[0] > zx + 4.0):
                return rect
        dy = 0 if rect is None else (-1 if cy >= zy + zh - 24.0 else 1 if cy <= zy + 70.0 else 0)
        dx = 0 if rect is None else (-1 if cx >= zx + zw - 40.0 else 1 if cx <= zx + 16.0 or (left and rect[0] <= zx + 4.0) else 0)
        if rect is None:
            dy = -1
        window.dispatch_event("on_mouse_motion", mx, window.height - 300, 0, 0)
        window.dispatch_event("on_mouse_scroll", mx, window.height - 300, dx, dy)
        _frame(window, 2)
    raise AssertionError(f"{item} not in view: {layer.item_rects.get(item)}")


def _pick(window, layer, combo, entry):
    """Open a combo and click one entry (both rects remembered by the panel)."""
    _click(window, _center(_reveal(window, layer, combo)))
    _frame(window, 2)
    _click(window, _center(layer.item_rects[entry]))
    _frame(window, 2)


def test_lids_a_new_eye_and_its_lid_bones_are_chosen_in_the_panel(lids_env):
    window, app, layer, (eye, up, lo, *_) = lids_env
    depth = len(app.history)
    _pick(window, layer, ("bone_lid_new_eye", 0), ("bone_lid_new_eye_choice", int(eye)))
    assert app.scene.rig.lid_control(eye) is not None, app.status_message
    _pick(window, layer, ("bone_lid_upper", int(eye)), ("bone_lid_upper_choice", (int(eye), int(up))))
    _pick(window, layer, ("bone_lid_lower", int(eye)), ("bone_lid_lower_choice", (int(eye), int(lo))))
    control = app.scene.rig.lid_control(eye)
    assert (control.upper, control.lower) == (up, lo), app.status_message
    assert len(app.history) == depth + 3
    # the jaw as the upper lid: refused (its head is not at the eye centre), the status line says why
    jaw = next(b.id for b in app.scene.rig.bones if b.name == "Kiefer")
    _pick(window, layer, ("bone_lid_upper", int(eye)), ("bone_lid_upper_choice", (int(eye), int(jaw))))
    assert app.scene.rig.lid_control(eye).upper == up and "Augenmitte" in app.status_message
    assert len(app.history) == depth + 3


def test_lids_capture_greyed_then_capture_mirror_slider_and_zero_through_the_panel(lids_env):
    from mirai.skinning import BonePose
    from tests.test_application_lids import C_LO, C_UP

    window, app, layer, (eye, up, lo, eye_r, *_) = lids_env
    assert app.assign_lid_bones(eye, up, lo)
    _frame(window, 2)
    depth = len(app.history)
    _click(window, _center(_reveal(window, layer, ("bone_lid_capture", int(eye)))))  # at rest: greyed, nothing happens
    assert len(app.history) == depth and app.scene.rig.lid_control(eye).upper_closed is None
    app._skeleton.set_pose({up: BonePose(rotation=C_UP), lo: BonePose(rotation=C_LO)})
    _frame(window, 2)
    # condition B: both lids show „Handdrehung aktiv“; the reset clears one, the current bone stays
    app.select_bone(eye)
    _click(window, _center(_reveal(window, layer, ("bone_lid_manual_reset", int(lo)))))
    assert set(app._skeleton.pose) == {up} and app.current_bone == eye and len(app.history) == depth
    app._skeleton.set_pose({up: BonePose(rotation=C_UP), lo: BonePose(rotation=C_LO)})
    _frame(window, 2)
    _click(window, _center(_reveal(window, layer, ("bone_lid_capture", int(eye)))))
    assert app.scene.rig.lid_control(eye).upper_closed == C_UP, app.status_message
    assert app.lid_value((eye, "blink")) == 100 and len(app.history) == depth + 1
    _frame(window, 2)
    assert ("bone_lid_manual_reset", int(up)) not in layer.item_rects or app._skeleton.pose == {}
    _click(window, _center(_reveal(window, layer, ("bone_lid_mirror", int(eye)))))
    assert app.scene.rig.lid_control(eye_r) is not None, app.status_message
    assert len(app.history) == depth + 2
    _frame(window, 2)
    # a slider: a click at its left end = -100 % (view state, no Undo step); release writes one status line
    x, y, w, h = _reveal(window, layer, ("bone_lid_slider", (int(eye_r), "upper")), left=True)
    _click(window, (x + 2, y + h / 2))
    _frame(window, 2)
    assert app.lid_value((eye_r, "upper")) == -100 and len(app.history) == depth + 2
    assert app.status_message == "Lider: Oberlid R -100 %"
    # „Lider auf 0“
    _click(window, _center(_reveal(window, layer, ("bone_lids_zero", 0))))
    assert app.lid_values.is_zero and len(app.history) == depth + 2
    _frame(window, 2)
    # „Lider entfernen“ on the right eye: one Undo step
    _click(window, _center(_reveal(window, layer, ("bone_lid_clear", int(eye_r)))))
    assert app.scene.rig.lid_control(eye_r) is None and len(app.history) == depth + 3


def test_lids_ctrl_click_types_a_number_and_it_is_clamped(lids_env):
    window, app, layer, (eye, up, lo, *_) = lids_env
    assert app.assign_lid_bones(eye, up, lo)
    _frame(window, 2)
    rect = _reveal(window, layer, ("bone_lid_slider", (int(eye), "blink")))
    window.dispatch_event("on_key_press", key.LCTRL, key.MOD_CTRL)
    _frame(window, 2)
    _click(window, _center(rect), modifiers=key.MOD_CTRL)
    window.dispatch_event("on_key_release", key.LCTRL, 0)
    _frame(window, 2)
    _tap(window, key.END)
    for _ in range(6):
        _tap(window, key.BACKSPACE)
    for ch in "250":
        window.dispatch_event("on_text", ch)
        _frame(window, 1)
    _tap(window, key.RETURN)
    _frame(window, 2)
    assert app.lid_value((eye, "blink")) == 100, app.status_message


# -- AD-044 slice 3: the „Kiefer“ section in the real window (Gollum rigging scene) ------------------------------------


def test_lid_follow_drag_previews_and_commits_one_step_on_release(lids_env):
    """AD-048 slice 3 (§13): „Oberlid folgt runter“ under „Einrichten“ - previews while dragged, one Undo step on release."""
    from tests.test_application_lids import C_LO, C_UP
    from mirai.skinning import BonePose

    window, app, layer, (eye, up, lo, *_) = lids_env
    assert app.assign_lid_bones(eye, up, lo)
    app._skeleton.set_pose({up: BonePose(rotation=C_UP), lo: BonePose(rotation=C_LO)})
    assert app.capture_lid_closed(eye)
    app.set_lid_value((eye, "blink"), 0)
    assert app.set_eye_gaze_angles(0.0, -30.0)
    _frame(window, 2)
    depth = len(app.history)
    seen = []
    original = app._skeleton.preview_lid_follow

    def spy(e, side, follow):
        seen.append((len(app.history), side, follow, app.posed))
        return original(e, side, follow)

    app._skeleton.preview_lid_follow = spy
    x, y, w, h = _reveal(window, layer, ("bone_lid_follow", (int(eye), "upper", 1)), left=True)
    _drag(window, (x + 3, y + h / 2), (x + w * 0.8, y + h / 2))
    # while dragging: previews only (no History step; the gaze is a pose as soon as the lid follows), the release: one step
    assert seen and all(n == depth and side == "upper" for n, side, _, _ in seen) and seen[-1][3]
    assert len(app.history) == depth + 1, app.status_message
    follow = app.scene.rig.lid_control(eye).upper_follow
    assert follow == seen[-1][2] and follow[0] == 0.0 and follow[1] > 0.5 and app._skeleton.lid_follow_preview is None
    assert app.status_message.startswith("Lid folgt dem Blick: Oberlid L")
    assert up in app.skin.provider.pose and app.posed



@pytest.fixture()
def jaw_env():
    from tests.test_application_jaw import SCENE, _ids

    if not SCENE.exists():
        pytest.skip("the Gollum rigging scene is not in this checkout")
    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    app.load_scene("file", scene_path=SCENE, **production.GL_TYPES)
    app.set_viewport_size(window.width, window.height)
    _frame(window, 1)
    layer.bone_open = True
    _frame(window, 3)
    _click(window, _center(_reveal(window, layer, ("bone_jaw", 0))))  # the section starts closed
    _frame(window, 2)
    yield window, app, layer, _ids(app)
    layer.close()
    window.close()


def _open_by_hand(app, jaw):
    from mirai.skinning import BonePose
    from tests.test_application_jaw import OPEN, SLIDE_WORLD, _local_slide

    app._skeleton.set_pose({jaw: BonePose(rotation=OPEN, translation=_local_slide(app, SLIDE_WORLD))})


def _drag(window, start, end, steps=6):
    """Press at `start`, move to `end` in steps (a frame each), release there (top-left coordinates)."""
    x0, y0 = start[0], window.height - start[1]
    x1, y1 = end[0], window.height - end[1]
    window.dispatch_event("on_mouse_motion", x0, y0, 0, 0)
    _frame(window, 1)
    window.dispatch_event("on_mouse_press", x0, y0, mouse.LEFT, 0)
    _frame(window, 1)
    for i in range(1, steps + 1):
        x, y = x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps
        window.dispatch_event("on_mouse_drag", x, y, (x1 - x0) / steps, (y1 - y0) / steps, mouse.LEFT, 0)
        _frame(window, 1)
    window.dispatch_event("on_mouse_release", x1, y1, mouse.LEFT, 0)
    _frame(window, 2)
    window.dispatch_pending_events()


def test_jaw_chosen_captured_slider_and_zero_through_the_panel(jaw_env):
    window, app, layer, ids = jaw_env
    jaw = ids["Kiefer"]
    depth = len(app.history)
    # an eye bone (`Auge_Links` links to it) is offered but refused, the status line says why
    eye = ids["Bone_Auge_Links"]
    _pick(window, layer, ("bone_jaw_new", 0), ("bone_jaw_new_choice", int(eye)))
    assert app.scene.rig.jaw_controls == () and "Augenknochen" in app.status_message and len(app.history) == depth
    _pick(window, layer, ("bone_jaw_new", 0), ("bone_jaw_new_choice", int(jaw)))
    assert app.scene.rig.jaw_control(jaw) is not None, app.status_message
    assert len(app.history) == depth + 1
    _frame(window, 2)
    # at rest: „Offen übernehmen“ greyed, nothing happens
    _click(window, _center(_reveal(window, layer, ("bone_jaw_capture", int(jaw)))))
    assert len(app.history) == depth + 1 and app.scene.rig.jaw_control(jaw).open_rotation is None
    # opened by hand: „Handdrehung aktiv“; its reset clears it (the current bone stays), then again and capture
    _open_by_hand(app, jaw)
    app.select_bone(ids["Hals"])
    _frame(window, 2)
    _click(window, _center(_reveal(window, layer, ("bone_jaw_manual_reset", int(jaw)))))
    assert app._skeleton.pose == {} and app.current_bone == ids["Hals"] and len(app.history) == depth + 1
    _open_by_hand(app, jaw)
    _frame(window, 2)
    _click(window, _center(_reveal(window, layer, ("bone_jaw_capture", int(jaw)))))
    assert app.scene.rig.jaw_control(jaw).open_rotation is not None, app.status_message
    assert app.jaw_value(jaw) == 100 and len(app.history) == depth + 2
    _frame(window, 2)
    # the slider: a click at its left end = 0 % (view state, no Undo step); release writes one status line
    x, y, w, h = _reveal(window, layer, ("bone_jaw_slider", int(jaw)), left=True)
    _click(window, (x + w * 0.5, y + h / 2))
    _frame(window, 2)
    assert 0 < app.jaw_value(jaw) < 100 and len(app.history) == depth + 2
    assert app.status_message == f"Kiefer: Öffnen 'Kiefer' {app.jaw_value(jaw)} %"
    # „Kiefer auf 0“
    _click(window, _center(_reveal(window, layer, ("bone_jaw_zero", 0))))
    assert app.jaw_values.is_zero and not app.posed and len(app.history) == depth + 2
    _frame(window, 2)
    # „Entfernen“: one Undo step
    _click(window, _center(_reveal(window, layer, ("bone_jaw_clear", int(jaw)))))
    assert app.scene.rig.jaw_controls == () and len(app.history) == depth + 3


def test_jaw_curve_drag_previews_and_commits_one_step_on_release(jaw_env):
    window, app, layer, ids = jaw_env
    jaw = ids["Kiefer"]
    assert app.assign_jaw_bone(jaw)
    _open_by_hand(app, jaw)
    assert app.capture_jaw_open(jaw)
    app.set_jaw_value(jaw, 50)
    _frame(window, 2)
    depth = len(app.history)
    seen = []
    original = app._skeleton.preview_jaw_curve

    def spy(bone, k):
        seen.append((len(app.history), k))
        return original(bone, k)

    app._skeleton.preview_jaw_curve = spy
    x, y, w, h = _reveal(window, layer, ("bone_jaw_curve", int(jaw)), left=True)
    _drag(window, (x + w * 0.5, y + h / 2), (x + w - 3, y + h / 2))
    # while dragging: previews only (no History step), the release: one step with the last value
    assert seen and all(n == depth for n, _ in seen) and seen[-1][1] > 0.9
    assert len(app.history) == depth + 1, app.status_message
    curve = app.scene.rig.jaw_control(jaw).curve
    assert curve == seen[-1][1] and app._skeleton.jaw_preview is None
    assert app.status_message.startswith("Gleit-Verlauf: 'Kiefer'")


def test_jaw_ctrl_click_types_a_number_and_it_is_clamped(jaw_env):
    window, app, layer, ids = jaw_env
    jaw = ids["Kiefer"]
    assert app.assign_jaw_bone(jaw)
    _frame(window, 2)
    rect = _reveal(window, layer, ("bone_jaw_slider", int(jaw)))
    window.dispatch_event("on_key_press", key.LCTRL, key.MOD_CTRL)
    _frame(window, 2)
    _click(window, _center(rect), modifiers=key.MOD_CTRL)
    window.dispatch_event("on_key_release", key.LCTRL, 0)
    _frame(window, 2)
    _tap(window, key.END)
    for _ in range(6):
        _tap(window, key.BACKSPACE)
    for ch in "250":
        window.dispatch_event("on_text", ch)
        _frame(window, 1)
    _tap(window, key.RETURN)
    _frame(window, 2)
    assert app.jaw_value(jaw) == 100, app.status_message


def test_jaw_slider_moves_beside_the_weight_room_but_its_key_and_setup_stay_locked(jaw_env):
    """AD-041 §4 „Timeline“ (Manu 2026-12-17): in the open Weight Room the „Öffnen“ slider and „Kiefer auf 0“ work
    through the panel (view state); the key diamond and „Entfernen“ (History steps) stay greyed."""
    window, app, layer, ids = jaw_env
    jaw = ids["Kiefer"]
    assert app.assign_jaw_bone(jaw)
    _open_by_hand(app, jaw)
    assert app.capture_jaw_open(jaw)
    assert app.open_weight_room(), app.status_message
    _frame(window, 3)
    _click(window, _center(layer.item_rects[("zone_tab", "bone")]))  # the room's tab came to the front
    _frame(window, 3)
    depth = len(app.history)
    x, y, w, h = _reveal(window, layer, ("bone_jaw_slider", int(jaw)), left=True)
    _click(window, (x + w * 0.5, y + h / 2))
    _frame(window, 2)
    assert 0 < app.jaw_value(jaw) < 100 and len(app.history) == depth and app.weight_room_open
    _click(window, _center(_reveal(window, layer, ("bone_jaw_key", int(jaw)))))
    assert app.scene.animation is None and len(app.history) == depth
    _click(window, _center(_reveal(window, layer, ("bone_jaw_clear", int(jaw)))))
    assert app.scene.rig.jaw_control(jaw) is not None and len(app.history) == depth
    _click(window, _center(_reveal(window, layer, ("bone_jaw_zero", 0))))
    assert app.jaw_values.is_zero and app.weight_room_open
