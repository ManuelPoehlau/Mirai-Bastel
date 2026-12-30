"""AD-045 §6 (slice 3): the Morph panel's „Folgt:“ combo and the greyed slider of a driven target in the real pyglet
window (xvfb) with the imgui layer - picking „Oberlid L“ links the current target (one Undo step), its slider then
follows only (a click on it changes nothing), „—“ unlinks it.

Needs pyglet, imgui-bundle and a display: `xvfb-run -a python -m pytest tests/test_gui_morph_follow_window.py -q`
(own process, like `test_gui_animation_diamonds_window.py`).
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
    eye = names["Bone_Auge_Links"]
    assert app.assign_lid_bones(eye, names["Bone_Upper_Lid_Left"], names["Bone_Lower_Lid_Left"])
    run.render_frame(window)
    layer.morph_open, layer.eye_open, layer.bone_open = True, False, False
    _frame(window, 3)
    yield window, app, layer, eye
    layer.close()
    window.close()


def test_folgt_links_the_target_and_greys_its_slider(env):
    window, app, layer, eye = env
    lid = app.create_morph_target("Lid zu L")
    app.set_lid_value((eye, "blink"), 70)
    _frame(window, 3)
    depth = len(app.history._undo_stack)
    _click(window, _center(layer.item_rects[("morph_follow", lid)]))
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("morph_follow_option", "Oberlid L")]))
    _frame(window, 2)
    driver = app.morph_driver(lid)
    assert driver is not None and driver.kind == "lid_upper" and driver.bone == eye, app.status_message
    assert len(app.history._undo_stack) == depth + 1
    head = app.scene.edit_object.id
    assert app.morph.provider.weight(head, lid) == 70
    rect = layer.item_rects[("morph_weight", lid)]
    _click(window, (rect[0] + rect[2] * 0.1, rect[1] + rect[3] / 2))  # far left: would be about -70 %
    _frame(window, 2)
    assert app.morph.provider.weight(head, lid) == 70
    assert app.morph.provider.manual_weight(head, lid) == 0
    app.set_lid_value(lc.BLINK, 0)
    _click(window, _center(layer.item_rects[("morph_follow", lid)]))
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("morph_follow_option", "—")]))
    _frame(window, 2)
    assert app.morph_driver(lid) is None and len(app.history._undo_stack) == depth + 2


def test_folgt_offers_the_gaze_and_the_eye_panel_draws_the_gaze_rule(env):
    """AD-048 §13: „Blick Schläfe L“ in the combo links the target to the left eye's temple; the eye panel then draws
    the follower count and „Fester Punkt = Pose (6 = Ruhe)“ (orange while the pad gaze is a pose) without an error."""
    window, app, layer, eye = env
    lid = app.create_morph_target("Blick Schläfe L")
    _frame(window, 3)
    _click(window, _center(layer.item_rects[("morph_follow", lid)]))
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("morph_follow_option", "Blick Schläfe L")]))
    _frame(window, 2)
    driver = app.morph_driver(lid)
    assert driver is not None and driver.kind == "gaze_temporal" and driver.bone == eye, app.status_message
    assert app.set_eye_gaze_angles(-45.0, 0.0)
    assert app.gaze_posed and app.morph.provider.weight(app.scene.edit_object.id, lid) == 86
    layer.morph_open, layer.eye_open = False, True
    _frame(window, 3)
    assert app.set_eye_gaze(mode="camera")
    _frame(window, 2)
    assert not app.gaze_posed


def _pick(window, layer, kind: str, lid, label: str) -> None:
    _click(window, _center(layer.item_rects[(f"morph_{kind}", lid)]))
    _frame(window, 2)
    _click(window, _center(layer.item_rects[(f"morph_{kind}_option", label)]))
    _frame(window, 2)


def test_und_links_a_second_source_and_the_rule_is_switched_with_the_mouse(env):
    """AD-053 §5.5: „Folgt:“ lid, „und:“ another target, „Kleinster Wert“ - one Undo step each; the source target itself
    cannot follow anything."""
    window, app, layer, eye = env
    smile = app.create_morph_target("Lächeln")
    fix = app.create_morph_target("Lächeln zu")
    app.set_lid_value((eye, "blink"), 50)
    app.set_morph_weight(60, smile)
    _frame(window, 3)
    assert ("morph_second", fix) not in layer.item_rects
    depth = len(app.history._undo_stack)
    _pick(window, layer, "follow", fix, "Oberlid L")
    _pick(window, layer, "second", fix, "‚Lächeln‘")
    head, provider = app.scene.edit_object.id, app.morph.provider
    assert app.morph_driver(fix).second.layer == smile and app.morph_driver(fix).combine == "product", app.status_message
    assert provider.weight(head, fix) == 30
    _click(window, _center(layer.item_rects[("morph_combine", "Kleinster Wert")]))
    _frame(window, 2)
    assert app.morph_driver(fix).combine == "lowest" and provider.weight(head, fix) == 50
    assert len(app.history._undo_stack) == depth + 3
    app.select_morph_target(smile)
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("morph_follow", smile)]))
    _frame(window, 2)
    assert app.morph_driver(smile) is None and len(app.history._undo_stack) == depth + 3
