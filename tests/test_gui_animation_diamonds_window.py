"""AD-046 §14.2 / §14.3: one key-diamond click per panel in the real pyglet window (xvfb) with the imgui layer - the
„Blinzeln“ slider's diamond (Bone panel, „Lider“), the gaze pad's diamond (Auge panel; yaw and pitch in one Undo step,
Shift+click deletes both) and a morph target's diamond (Morph panel; the base's weight).

Needs pyglet, imgui-bundle and a display: `xvfb-run -a python -m pytest tests/test_gui_animation_diamonds_window.py -q`
(own process, like `test_gui_timeline_window.py`).
"""

from __future__ import annotations

from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401

pytest.importorskip("imgui_bundle")
pyglet = pytest.importorskip("pyglet")

try:
    import main as production  # importiert pyglet.window
except Exception as exc:  # kein Display
    pytest.skip(f"kein GL/Display: {exc}", allow_module_level=True)

from mirai import lid_controls as lc  # noqa: E402
from pyglet.window import key  # noqa: E402

from tests.test_gui_bone_panel_window import _reveal  # noqa: E402
from tests.test_gui_imgui_window import _center, _click, _frame, run  # noqa: E402

SCENE = Path(__file__).resolve().parents[1] / "scenes" / "Gollum_Head_09_rigging_02.mirai.json"
pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum rigging scene is not in this checkout")


@pytest.fixture()
def env():
    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    app.load_scene("file", scene_path=SCENE, **production.GL_TYPES)
    app.set_viewport_size(window.width, window.height)
    names = {b.name: b.id for b in app.scene.rig.bones}
    assert app.assign_lid_bones(names["Bone_Auge_Links"], names["Bone_Upper_Lid_Left"], names["Bone_Lower_Lid_Left"])
    run.render_frame(window)
    layer.morph_open = layer.eye_open = layer.bone_open = False
    yield window, app, layer
    layer.close()
    window.close()


def _only(window, layer, panel):
    layer.morph_open, layer.eye_open, layer.bone_open = panel == "morph", panel == "eye", panel == "bone"
    _frame(window, 3)


def test_the_lid_diamond_keys_blinzeln(env):
    window, app, layer = env
    _only(window, layer, "bone")
    _click(window, _center(_reveal(window, layer, ("bone_lids", 0))))  # the section starts closed
    _frame(window, 2)
    app.set_lid_value(lc.BLINK, 40)
    depth = len(app.history._undo_stack)
    _click(window, _center(_reveal(window, layer, ("bone_lid_key", ("all", "blink")), left=True)))
    track = app.scene.animation.track(app.lid_channel(lc.BLINK))
    assert track is not None and track.key_at(1).value == 40, app.status_message
    assert len(app.history._undo_stack) == depth + 1
    assert app.animation_key_state(app.lid_channel(lc.BLINK)) == "keyed"


def test_the_gaze_diamond_keys_both_axes_in_one_step(env):
    window, app, layer = env
    _only(window, layer, "eye")
    rect = layer.item_rects[("eye_gaze_key", 0)]
    depth = len(app.history._undo_stack)
    _click(window, _center(rect))  # mode „Ruhe“: refused
    assert app.scene.animation is None and "Blick erst aufs Pad setzen" in app.status_message
    assert app.set_eye_gaze_angles(15.0, -5.0)
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("eye_gaze_key", 0)]))
    yaw, pitch = app.gaze_channels()
    animation = app.scene.animation
    assert animation.track(yaw).key_at(1).value == pytest.approx(15.0)
    assert animation.track(pitch).key_at(1).value == pytest.approx(-5.0)
    assert len(app.history._undo_stack) == depth + 1 and app.gaze_key_state() == "keyed"
    _click(window, _center(layer.item_rects[("eye_gaze_key", 0)]), modifiers=key.MOD_SHIFT)
    assert app.scene.animation.track(yaw) is None and app.scene.animation.track(pitch) is None
    assert len(app.history._undo_stack) == depth + 2


def test_the_morph_diamond_keys_the_weight(env):
    window, app, layer = env
    lid = app.create_morph_target("Smile")
    app.set_morph_weight(60, lid)
    _only(window, layer, "morph")
    depth = len(app.history._undo_stack)
    _click(window, _center(layer.item_rects[("morph_key", lid)]))
    track = app.scene.animation.track(app.morph_channel(lid))
    assert track is not None and track.key_at(1).value == 60, app.status_message
    assert track.channel.object == app.scene.edit_object.id
    assert len(app.history._undo_stack) == depth + 1
