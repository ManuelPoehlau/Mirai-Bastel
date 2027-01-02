"""AD-046 §12.3: the timeline strip and the key diamond beside „Öffnen“ in the real pyglet window (xvfb) with the real
`install_handlers` and the imgui layer - Manu's workflow through the panel: the diamond keys „Öffnen“ at a frame, the
transport buttons move the frame, Play advances on the app tick, Shift+click deletes a key, Loop is one Undo step, and
the zones end above the strip.

Needs pyglet, imgui-bundle and a display: `xvfb-run -a python -m pytest tests/test_gui_timeline_window.py -q` (own
process, like `test_gui_imgui_window.py`; skipped inside a combined run that already switched pyglet to headless).
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401

pytest.importorskip("imgui_bundle")
pyglet = pytest.importorskip("pyglet")

try:
    import main as production  # importiert pyglet.window
except Exception as exc:  # kein Display
    pytest.skip(f"kein GL/Display: {exc}", allow_module_level=True)

from core.rig import rest_frame  # noqa: E402
from gui import timeline_model as tm  # noqa: E402
from mirai import lid_controls as lc  # noqa: E402
from mirai.animation.channels import jaw_channel  # noqa: E402
from mirai.skinning import BonePose  # noqa: E402
from pyglet.window import key  # noqa: E402

from tests.test_gui_bone_panel_window import _drag, _reveal  # noqa: E402
from tests.test_gui_imgui_window import _center, _click, _frame, run  # noqa: E402

SCENE = Path(__file__).resolve().parents[1] / "scenes" / "Gollum_Head_09_rigging_02.mirai.json"
pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum rigging scene is not in this checkout")


def _jaw_setup(app):
    rig = app.scene.rig
    jaw = next(b.id for b in rig.bones if b.name == "Kiefer")
    rb, _ = rest_frame(rig.bone(jaw))
    world = (0.0, -0.012, 0.03)
    local = tuple(sum(rb[k][i] * world[k] for k in range(3)) for i in range(3))
    assert app.assign_jaw_bone(jaw)
    app._skeleton.set_pose({jaw: BonePose(rotation=lc.rodrigues((1.0, 0.0, 0.0), math.radians(23.0)),
                                          translation=local)})
    assert app.capture_jaw_open(jaw), app.status_message
    app.set_jaw_value(jaw, 0)
    return jaw


@pytest.fixture()
def env():
    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    app.load_scene("file", scene_path=SCENE, **production.GL_TYPES)
    app.set_viewport_size(window.width, window.height)
    jaw = _jaw_setup(app)
    run.render_frame(window)
    layer.bone_open = True
    layer.timeline_open = True
    _frame(window, 3)
    if ("bone_jaw_key", int(jaw)) not in layer.item_rects:  # „Kiefer“ starts closed: open its header
        _click(window, _center(_reveal(window, layer, ("bone_jaw", 0))))
        _frame(window, 2)
    yield window, app, layer, jaw
    layer.close()
    window.close()


def test_the_workflow_through_the_panel(env):
    window, app, layer, jaw = env
    rects = layer.item_rects
    for kind in ("tl_first", "tl_prev", "tl_play", "tl_next", "tl_last", "tl_frame", "tl_scrub", "tl_fps", "tl_start",
                 "tl_end", "tl_loop"):
        assert (kind, 0) in rects, kind
    assert ("bone_jaw_key", int(jaw)) in rects
    depth = len(app.history._undo_stack)
    # frame 1, „Öffnen“ 0 → diamond
    assert app.animation_frame == 1
    _click(window, _center(_reveal(window, layer, ("bone_jaw_key", int(jaw)), left=True)))
    assert app.scene.animation.track(jaw_channel(jaw)).key_at(1) is not None, app.status_message
    assert len(app.history._undo_stack) == depth + 1
    # another frame: „>|“ goes to the end, „<“ one back
    _click(window, _center(rects[("tl_last", 0)]))
    _click(window, _center(rects[("tl_prev", 0)]))
    assert app.animation_frame == 47
    app.set_jaw_value(jaw, 70)  # the slider (its own tests drive it); the diamond shows „modified“
    _frame(window, 2)
    assert app.jaw_open_key_state(jaw) == "modified"
    _click(window, _center(_reveal(window, layer, ("bone_jaw_key", int(jaw)), left=True)))
    assert app.jaw_open_key_state(jaw) == "keyed" and len(app.history._undo_stack) == depth + 2
    # Play from the start: the app tick advances the frame; the strip shows „Pause“
    _click(window, _center(layer.item_rects[("tl_first", 0)]))
    _click(window, _center(layer.item_rects[("tl_play", 0)]))
    assert app.animation_playing, app.status_message
    app.update_viewport(0.5)
    _frame(window, 1)
    assert app.animation_frame == 13 and 0 < app.jaw_value(jaw) < 70
    _click(window, _center(layer.item_rects[("tl_play", 0)]))
    assert not app.animation_playing
    assert len(app.history._undo_stack) == depth + 2  # frames and play are no Undo steps
    # Shift+click on the diamond at a keyed frame deletes that key
    app.set_animation_frame(47)
    _frame(window, 2)
    _click(window, _center(_reveal(window, layer, ("bone_jaw_key", int(jaw)), left=True)), modifiers=key.MOD_SHIFT)
    assert app.scene.animation.track(jaw_channel(jaw)).key_at(47) is None, app.status_message
    # Loop: one Undo step
    _click(window, _center(layer.item_rects[("tl_loop", 0)]))
    assert app.animation_settings().loop and len(app.history._undo_stack) == depth + 4


def test_the_zones_end_above_the_strip(env):
    window, app, layer, jaw = env
    _frame(window, 2)
    strip = tm.strip_rect(*window.get_size(), float(layer.hud_insets[1]))
    for rect in layer.zone_rect_now.values():
        if rect is not None:
            assert rect[1] + rect[3] <= strip[1] + 0.5
    assert any(abs(r[1] - strip[1]) < 1.0 and abs(r[3] - strip[3]) < 1.0 for r in layer.panel_rects)
    layer.timeline_open = False
    _frame(window, 2)
    assert not any(abs(r[1] - strip[1]) < 1.0 and abs(r[3] - strip[3]) < 1.0 for r in layer.panel_rects)


def test_the_track_list_deletes_keys_and_tracks(env):
    """AD-046 §16: „Spuren“ opens the list above the strip; a mark jumps / Shift+click deletes that key, the row's
    buttons delete the key here and the whole track, the header the keys of every track at this frame."""
    window, app, layer, jaw = env
    rects = layer.item_rects
    blink = app.lid_channel((None, "blink"))
    for frame, value in ((1, 0), (24, 70), (48, 20)):
        app.set_animation_frame(frame)
        app.set_jaw_value(jaw, value)
        assert app.key_jaw_open(jaw)
    app.set_animation_frame(24)
    lids = app.key_property(blink)  # only with a lid control in the scene
    _click(window, _center(rects[("tl_tracks", 0)]))
    _frame(window, 2)
    list_rect = tm.tracks_rect(*window.get_size(), float(layer.hud_insets[1]), False,
                               layer.timeline.tracks_height(window.get_size()[1]))
    for rect in layer.zone_rect_now.values():
        if rect is not None:
            assert rect[1] + rect[3] <= list_rect[1] + 0.5
    channel = jaw_channel(jaw)
    frames = lambda: app.animation_key_frames(channel)  # noqa: E731
    row = (0, 0)
    x, y, w, h = rects[("tl_track_lane", row)]
    first = (x + tm.MARK_REACH, y + h / 2)
    last = (x + w - tm.MARK_REACH, y + h / 2)
    _click(window, last)
    assert app.animation_frame == 48 and frames() == (1, 24, 48)
    _click(window, first, modifiers=key.MOD_SHIFT)
    assert frames() == (24, 48) and app.animation_frame == 48, app.status_message
    _click(window, _center(rects[("tl_track_key", row)]))
    assert frames() == (24,)
    app.set_animation_frame(24)
    _frame(window, 2)
    depth = len(app.history._undo_stack)
    _click(window, _center(rects[("tl_keys_here", 0)]))
    assert app.scene.animation.tracks == () and len(app.history._undo_stack) == depth + 1
    app.history.undo()
    app._animation.after_history()
    _frame(window, 2)
    assert len(app.scene.animation.tracks) == 1 + bool(lids)
    _click(window, _center(rects[("tl_track_delete", row)]))
    assert app.scene.animation.track(channel) is None, app.status_message


def test_a_track_shows_its_curve_and_a_dragged_range_is_edited(env):
    """AD-046 §18: a click on the name opens the curve, dragging in it picks frames, the buttons work on them."""
    window, app, layer, jaw = env
    rects, channel = layer.item_rects, jaw_channel(jaw)
    for frame, value in ((1, 0), (20, 70), (24, 0), (48, 20)):
        app.set_animation_frame(frame)
        app.set_jaw_value(jaw, value)
        assert app.key_jaw_open(jaw)
    _click(window, _center(rects[("tl_tracks", 0)]))
    _frame(window, 2)
    _click(window, _center(rects[("tl_track_name", (0, 0))]))
    _frame(window, 2)
    x, y, w, h = rects[("tl_curve", 0)]
    at = lambda f: (x + tm.MARK_REACH + (w - 2 * tm.MARK_REACH) * (f - 1) / 47, y + h / 2)  # noqa: E731
    _click(window, at(12))  # a click goes to the frame
    _frame(window, 1)
    assert app.animation_frame == 12 and layer.timeline.curve.range is None
    _drag(window, at(18), at(26))
    assert layer.timeline.curve.range == (18, 26)
    depth = len(app.history._undo_stack)
    _click(window, _center(rects[("tl_curve_smooth", 0)]))
    assert app.scene.animation.track(channel).key_at(20).value < 70, app.status_message
    _click(window, _center(rects[("tl_curve_clear", 0)]))
    assert app.animation_key_frames(channel) == (1, 48) and len(app.history._undo_stack) == depth + 2
    _click(window, _center(rects[("tl_curve_zoom", 0)]))
    assert layer.timeline.curve.view == (13, 31)
    _click(window, _center(rects[("tl_curve_fit", 0)]))
    assert layer.timeline.curve.view is None and layer.timeline.curve.range == (1, 48)
    _click(window, _center(rects[("tl_curve_close", 0)]))
    _frame(window, 2)
    assert layer.timeline.curve.key is None
