"""Echtes pyglet-Fenster (xvfb) mit den echten `install_handlers` und dem imgui-Layer: Eingabe-Hoheit und GL-Zustand.

Läuft nur mit pyglet, imgui-bundle und Display: `xvfb-run -a python -m pytest tests/test_gui_imgui_window.py -q` (eigener Prozess, siehe CLAUDE.md zu GL-Tests).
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

from gui.imgui_layer import ImguiLayer, snapshot_gl_state  # noqa: E402
from mirai.interaction import commands  # noqa: E402
from pyglet.window import key, mouse  # noqa: E402


class run:  # kleine Helfer, wie sie auch das Messskript (`experiments/gui_framework_spike/bench.py`) braucht
    @staticmethod
    def build(argv=("cube",), **layer_kwargs):
        window = production.create_window("gui test")
        app = production.Application(keymap_path=production.KEYMAP_PATH)
        app.gizmo_enabled = True
        app.init_scene("cube", **production.GL_TYPES)
        app.frame_scene()
        app.set_viewport_size(window.width, window.height)
        layer = ImguiLayer(window, app, **layer_kwargs)
        production.install_handlers(
            window, app, hud=production.Hud(app.bindings), triad=production.OrientationTriad(),
            gui=layer,
        )
        return window, app, layer

    @staticmethod
    def render_frame(window):
        """Ein Frame ohne Event-Loop: pyglet reiht Ereignisse außerhalb von `app.run()` in eine Queue, ohne
        `dispatch_pending_events` läuft `on_draw` nie."""
        window.switch_to()
        window.dispatch_event("on_draw")
        window.dispatch_pending_events()
        window.flip()

    @staticmethod
    def add_demo_objects(app):
        teeth = [app.add_primitive("cube", name=f"Zahn {i + 1}").id for i in range(4)]
        app.dispatch_command(commands.SET_OBJECT_MODE)
        app.selection.objects = set(teeth[:2])
        app.dispatch_command(commands.GROUP_OBJECTS)
        app.selection.objects = set()


@pytest.fixture()
def env():
    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    run.add_demo_objects(app)
    app.dispatch_command(commands.SET_OBJECT_MODE)
    calls = {"press": 0, "release": 0, "motion": 0, "drag": 0, "key": 0, "key_release": 0}
    for name, label in (("pointer_press", "press"), ("pointer_release", "release"), ("pointer_motion", "motion"),
                        ("pointer_drag", "drag"), ("key_press", "key"), ("key_release", "key_release")):
        original = getattr(app, name)

        def spy(*a, _o=original, _l=label, **k):
            calls[_l] += 1
            return _o(*a, **k)

        setattr(app, name, spy)
    for _ in range(3):
        run.render_frame(window)
    yield window, app, layer, calls
    layer.close()
    window.close()


def _frame(window, n=2):
    for _ in range(n):
        run.render_frame(window)


def _center(rect):
    x, y, w, h = rect
    return x + w / 2, y + h / 2


def _scroll_into_view(window, layer, item, zone="right"):
    """Mouse wheel over the zone until `item`'s middle is inside its visible part (a taller theme pushes rows below the fold)."""
    zx, zy, zw, zh = layer.zone_rect_now[zone]
    for _ in range(60):
        rect = layer.item_rects[item]
        cy = rect[1] + rect[3] / 2
        if zy + 70.0 < cy < zy + zh - 24.0:
            return rect
        window.dispatch_event("on_mouse_motion", zx + 40.0, window.height - (zy + 150.0), 0, 0)
        window.dispatch_event("on_mouse_scroll", zx + 40.0, window.height - (zy + 150.0), 0, -1 if cy > zy + zh / 2 else 1)
        _frame(window, 2)
    raise AssertionError(f"{item} not in view: {layer.item_rects.get(item)}")


def _to_pyglet(window, pos):
    return pos[0], window.height - pos[1]


def _click(window, pos, button=mouse.LEFT, modifiers=0):
    x, y = _to_pyglet(window, pos)
    window.dispatch_event("on_mouse_motion", x, y, 0, 0)
    _frame(window, 1)
    window.dispatch_event("on_mouse_press", x, y, button, modifiers)
    _frame(window, 1)
    window.dispatch_event("on_mouse_release", x, y, button, modifiers)
    _frame(window, 1)
    window.dispatch_pending_events()


def _id_of(app, name):
    return next(o.id for o in app.scene.objects.values() if o.name == name)


def test_click_on_row_selects_without_viewport_pick(env):
    window, app, layer, calls = env
    tooth = _id_of(app, "Zahn 3")
    _click(window, _center(layer.item_rects[("row", tooth)]))
    assert app.selection.objects == {tooth}
    assert calls["press"] == 0 and calls["release"] == 0  # Klick im Panel erreicht Application nie


def test_shift_click_adds_like_the_viewport(env):
    window, app, layer, calls = env
    a, b = _id_of(app, "Zahn 3"), _id_of(app, "Zahn 4")
    _click(window, _center(layer.item_rects[("row", a)]))
    _click(window, _center(layer.item_rects[("row", b)]), modifiers=key.MOD_SHIFT)
    assert app.selection.objects == {a, b}


def test_click_outside_panel_goes_to_application(env):
    window, app, layer, calls = env
    _click(window, (500.0, 300.0))  # the centre: no zone
    assert calls["press"] == 1 and calls["release"] == 1


def test_drag_from_viewport_over_panel_stays_with_application(env):
    window, app, layer, calls = env
    x0, y0 = 500, window.height - 300
    window.dispatch_event("on_mouse_press", x0, y0, mouse.LEFT, key.MOD_ALT)
    px, py = _to_pyglet(window, _center(layer.item_rects[("row", _id_of(app, "Zahn 3"))]))
    window.dispatch_event("on_mouse_drag", px, py, -300, 0, mouse.LEFT, key.MOD_ALT)
    window.dispatch_event("on_mouse_release", px, py, mouse.LEFT, key.MOD_ALT)
    _frame(window)
    assert calls["press"] == 1 and calls["drag"] >= 1 and calls["release"] == 1


def test_eye_hides_and_shows_one_object_and_undo_follows(env):
    window, app, layer, calls = env
    tooth = _id_of(app, "Zahn 3")
    _click(window, _center(layer.item_rects[("eye", tooth)]))
    assert app.scene.objects[tooth].hidden is True
    assert calls["press"] == 0
    _click(window, _center(layer.item_rects[("eye", tooth)]))  # zweiter Klick blendet nur dieses Objekt wieder ein
    assert app.scene.objects[tooth].hidden is False
    app.dispatch_command(commands.UNDO)
    assert app.scene.objects[tooth].hidden is True


def test_keys_in_text_field_trigger_no_command_and_w_release_is_not_lost(env):
    window, app, layer, calls = env
    window.dispatch_event("on_key_press", key.W, 0)  # W gehalten (Move)
    _frame(window)
    assert calls["key"] == 1
    _click(window, _center(layer.item_rects[("filter", 0)]))
    _frame(window)
    assert layer._keyboard_wanted()
    window.dispatch_event("on_key_press", key.H, 0)  # H: HUD an/aus
    window.dispatch_event("on_text", "h")
    window.dispatch_event("on_key_release", key.H, 0)
    _frame(window, 1)
    app.selection.objects = {_id_of(app, "Zahn 3")}
    window.dispatch_event("on_key_press", key.H, key.MOD_CTRL)  # Ctrl+H: HideObjects in Modus 4
    window.dispatch_event("on_key_release", key.H, key.MOD_CTRL)
    _frame(window, 1)
    assert calls["key"] == 1  # weder H noch Ctrl+H kamen bei Application an
    assert not app.scene.objects[_id_of(app, "Zahn 3")].hidden
    assert layer.filter_text == "h"
    window.dispatch_event("on_key_release", key.W, 0)
    _frame(window, 1)
    assert calls["key_release"] >= 1  # das Release der vor dem Textfeld gedrückten Taste geht durch


def test_motion_over_panel_does_not_reach_application_hover(env):
    window, app, layer, calls = env
    x, y = _to_pyglet(window, _center(layer.item_rects[("row", _id_of(app, "Zahn 3"))]))
    window.dispatch_event("on_mouse_motion", x, y, 1, 1)
    _frame(window, 1)
    assert calls["motion"] == 0


def _unchecked(fn):
    """The same GL entry point without pyglet's error check, to leave an error pending the way native code does."""
    import ctypes

    return type(fn).from_address(ctypes.addressof(fn))


def test_layer_survives_a_gl_error_left_pending_and_reports_it_once(capsys):
    """AD-039 §28 (Manu 2026-12-07, a studio switch on the default head ended the app): imgui's OpenGL3 backend is
    native and unchecked - an error flag it (or anything unchecked before it) leaves must not end the app at the next
    pyglet-checked call. The layer clears it and prints one report."""
    from pyglet import gl

    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    try:
        window.switch_to()
        run.render_frame(window)
        capsys.readouterr()
        for _ in range(2):
            before = snapshot_gl_state()
            _unchecked(gl.glActiveTexture)(0x1234)  # GL_INVALID_ENUM, left pending
            layer.draw()
            assert snapshot_gl_state() == before and gl.glGetError() == gl.GL_NO_ERROR
        out = capsys.readouterr().out
        assert out.count("[gl]") == 1 and "0x0500" in out
    finally:
        layer.close()
        window.close()


def test_isolated_bindings_restore_only_live_names():
    """A name that stopped being an object between the backup and the restore stays 0 instead of failing the bind
    (GL_INVALID_OPERATION) - the trap imgui's own backup/restore falls into; live names come back as they were."""
    from pyglet import gl

    from gui.imgui_layer import isolate_gl_bindings, restore_isolated_bindings

    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    try:
        window.switch_to()
        run.render_frame(window)
        saved = isolate_gl_bindings()
        assert restore_isolated_bindings(saved) == [] and isolate_gl_bindings() == saved
        restore_isolated_bindings(saved)
        stale = dict(saved, texture_2d=987654, vao=987655)
        assert restore_isolated_bindings(stale) == ["texture_2d=987654", "vao=987655"]
        assert gl.glGetError() == gl.GL_NO_ERROR
        assert isolate_gl_bindings()["texture_2d"] == 0
    finally:
        layer.close()
        window.close()


def test_layer_leaves_gl_state_as_found():
    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    try:
        window.switch_to()
        run.render_frame(window)
        before = snapshot_gl_state()
        layer.draw()
        assert snapshot_gl_state() == before
    finally:
        layer.close()
        window.close()


def test_move_gesture_follows_the_mouse_over_the_panel(env):
    """W gehalten (Move): Zeigerbewegung über dem Panel erreicht Application weiter (sonst stockt die Geste)."""
    window, app, layer, calls = env
    app.selection.objects = {_id_of(app, "Zahn 3")}
    window.dispatch_event("on_key_press", key.W, 0)
    _frame(window, 1)
    assert app.interaction_owner == "transform"
    x, y = _to_pyglet(window, _center(layer.item_rects[("row", _id_of(app, "Zahn 3"))]))
    window.dispatch_event("on_mouse_motion", x, y, 5, 5)
    _frame(window, 1)
    assert calls["motion"] == 1
    window.dispatch_event("on_key_release", key.W, 0)
    _frame(window, 1)


def _type(window, text):
    for ch in text:
        window.dispatch_event("on_text", ch)
        _frame(window, 1)


def _enter(window):
    window.dispatch_event("on_key_press", key.RETURN, 0)
    window.dispatch_event("on_key_release", key.RETURN, 0)
    _frame(window, 2)


def _double_click(window, pos):
    _click(window, pos)
    _click(window, pos)
    _frame(window, 2)


def test_double_click_renames_object_enter_commits_and_keys_stay_in_the_field(env):
    window, app, layer, calls = env
    tooth = _id_of(app, "Zahn 3")
    _double_click(window, _center(layer.item_rects[("row", tooth)]))
    assert layer.editing == ("o", tooth) and layer._keyboard_wanted()
    _type(window, "Eck")  # der Text ist beim Start markiert: er ersetzt den Namen
    _enter(window)
    assert app.scene.objects[tooth].name == "Eck"
    assert layer.editing is None
    assert calls["key"] == 0  # Enter und die Buchstaben kamen nie bei Application an
    app.dispatch_command(commands.UNDO)
    assert app.scene.objects[tooth].name == "Zahn 3"


def test_escape_cancels_the_rename_and_is_not_a_cancel_command(env):
    window, app, layer, calls = env
    tooth = _id_of(app, "Zahn 3")
    _double_click(window, _center(layer.item_rects[("row", tooth)]))
    _type(window, "X")
    window.dispatch_event("on_key_press", key.ESCAPE, 0)
    window.dispatch_event("on_key_release", key.ESCAPE, 0)
    _frame(window, 2)
    assert layer.editing is None and app.scene.objects[tooth].name == "Zahn 3"
    assert calls["key"] == 0


def _with_rig(app):
    from core import Bone, BoneId, Rig

    bones = (
        Bone(BoneId(0), "Root", None, (0, 0, 0), (0, 1, 0)),
        Bone(BoneId(1), "Spine", BoneId(0), (0, 1, 0), (0, 2, 0)),
    )
    app.scene.rig = Rig(bones=bones, bone_id_counter=2)
    return BoneId(0), BoneId(1)


def test_bones_listed_under_skeleton_click_selects_eye_hides_double_click_renames(env):
    window, app, layer, calls = env
    root, spine = _with_rig(app)
    _frame(window, 3)
    _click(window, _center(layer.item_rects[("bone", spine)]))
    assert app._skeleton.current_bone == spine and calls["press"] == 0
    _click(window, _center(layer.item_rects[("bone_eye", root)]))
    assert root in app._skeleton.hidden and spine not in app._skeleton.hidden
    _click(window, _center(layer.item_rects[("bone_eye", root)]))
    assert app._skeleton.hidden == set()
    _click(window, _center(layer.item_rects[("eye", "skeleton")]))
    assert app._skeleton.hidden == {root, spine}
    _double_click(window, _center(layer.item_rects[("bone", spine)]))
    assert layer.editing == ("b", spine)
    _type(window, "Wirbel")
    _enter(window)
    assert app.scene.rig.bone(spine).name == "Wirbel"


# -- AD-030 §13: das Morph-Panel ------------------------------------------------------------------------------------


def _morph_weights(app) -> dict:
    return {lid: w for lid, _, w, _ in app.morph_target_rows()}


def test_morph_panel_new_target_click_name_and_solo(env):
    window, app, layer, calls = env
    _frame(window, 2)
    assert ("morph_new", 0) in layer.item_rects and ("morph_zero", 0) not in layer.item_rects  # ohne Ziele nur „Neu“
    _click(window, _center(layer.item_rects[("morph_new", 0)]))
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("morph_new", 0)]))
    _frame(window, 2)
    lids = [r[0] for r in app.morph_target_rows()]
    assert len(lids) == 2 and app.morph_current_target == lids[1]
    assert calls["press"] == 0 and calls["key"] == 0  # alles im Panel, nichts an Application
    _click(window, _center(layer.item_rects[("morph_name", lids[0])]))
    assert app.morph_current_target == lids[0]
    _click(window, _center(layer.item_rects[("morph_solo", lids[1])]))
    assert _morph_weights(app) == {lids[0]: 0, lids[1]: 100} and app.morph_solo_target == lids[1]
    _click(window, _center(layer.item_rects[("morph_solo", lids[1])]))
    assert _morph_weights(app) == {lids[0]: 0, lids[1]: 0}
    app.dispatch_command(commands.UNDO)  # das zweite „Neu“: Gewichte und Wahl waren kein Undo-Schritt
    assert len(app.morph_target_rows()) == 1


def test_morph_panel_slider_drag_sets_the_weight_without_history(env):
    window, app, layer, calls = env
    app.create_morph_target()
    lid = app.morph_current_target
    _frame(window, 3)
    depth = len(app.history._undo_stack)
    x, y, w, h = layer.item_rects[("morph_weight", lid)]
    start, end = _to_pyglet(window, (x + 2, y + h / 2)), _to_pyglet(window, (x + w * 0.6, y + h / 2))
    window.dispatch_event("on_mouse_motion", *start, 0, 0)
    _frame(window, 1)
    window.dispatch_event("on_mouse_press", *start, mouse.LEFT, 0)
    _frame(window, 1)
    steps = 6
    for i in range(1, steps + 1):
        px = start[0] + (end[0] - start[0]) * i / steps
        window.dispatch_event("on_mouse_drag", px, start[1], (end[0] - start[0]) / steps, 0, mouse.LEFT, 0)
        _frame(window, 1)
    window.dispatch_event("on_mouse_release", *end, mouse.LEFT, 0)
    _frame(window, 2)
    weight = app.morph_weight
    assert 60 <= weight <= 110, weight  # 60 % of the -100..200 range (Manu 2026-11-16)
    assert len(app.history._undo_stack) == depth
    assert calls["press"] == 0 and calls["drag"] == 0
    assert f"{weight} %" in app.status_message  # eine Meldung beim Loslassen


def test_morph_panel_double_click_renames_and_view_greys_out_the_lifecycle(env):
    window, app, layer, calls = env
    app.create_morph_target()
    lid = app.morph_current_target
    _frame(window, 3)
    _double_click(window, _center(layer.item_rects[("morph_name", lid)]))
    assert layer.editing == ("m", lid)
    _type(window, "Smile")
    _enter(window)
    assert app.scene.mesh.point_layer_info(lid).name == "Smile"
    assert calls["key"] == 0
    app.dispatch_command(commands.SET_VERTEX_MODE)  # die Fixture steht in Modus 4; Tab geht aus 1/2/3
    _frame(window, 2)
    _click(window, _center(layer.item_rects[("morph_edit", lid)]))
    assert app.morph_view_open, app.status_message
    _click(window, _center(layer.item_rects[("morph_delete", 0)]))  # ausgegraut: nichts passiert
    assert app.morph_view_open and len(app.morph_target_rows()) == 1
    _click(window, _center(layer.item_rects[("morph_edit", lid)]))  # jetzt „Zurück“
    assert not app.morph_view_open


def _enter_slow(window):
    """Enter wie von Hand: zwischen Drücken und Loslassen liegen Frames (das Feld schließt schon beim Drücken)."""
    window.dispatch_event("on_key_press", key.RETURN, 0)
    _frame(window, 2)
    window.dispatch_event("on_key_release", key.RETURN, 0)
    _frame(window, 2)


def test_second_rename_after_enter_works_without_touching_the_viewport(env):
    window, app, layer, calls = env
    first, second = _id_of(app, "Zahn 3"), _id_of(app, "Zahn 4")
    _double_click(window, _center(layer.item_rects[("row", first)]))
    _type(window, "Eck")
    _enter_slow(window)
    assert app.scene.objects[first].name == "Eck"
    _double_click(window, _center(layer.item_rects[("row", second)]))
    _frame(window, 40)  # länger als die Wiederholverzögerung einer „hängenden“ Enter-Taste
    assert layer.editing == ("o", second), "das zweite Feld schloss sich sofort wieder"
    _type(window, "Molar")
    _enter_slow(window)
    assert app.scene.objects[second].name == "Molar"
    assert calls["key"] == 0 and calls["key_release"] == 0  # das Enter-Release ging an ImGui, nicht an Application


def test_eye_panel_draws_an_eye_and_leaves_gl_state_as_found():
    """AD-033 §6: the eye panel opens, shows the selected eye's values, and the frame with an eye drawn by the eye pass
    leaves the GL state as found (the layer's guard and the pass's own restore)."""
    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    try:
        eye = app.add_eye()
        app.set_eye_gaze(mode="camera")  # the eye pass with a gaze-turned matrix, the panel's gaze pad drawn
        run.render_frame(window)
        layer.eye_open = True  # opened after the first frame: Morph is open at start, the new panel is the selected one
        run.render_frame(window)  # first frame: the eye program, the procedural iris and the panel are created
        run.render_frame(window)
        before = snapshot_gl_state()
        run.render_frame(window)  # a whole frame with the eye pass and the open eye panel
        assert snapshot_gl_state() == before
        before = snapshot_gl_state()
        layer.draw()
        assert snapshot_gl_state() == before
        assert "eye" in layer._drawn  # the eye panel is drawn (in the right zone)
        assert app.viewport._eye_entries[eye.id].spec == eye.eye
        # Eye LookDev phase 2: the Eye Lab window opens beside the panel, draws, and leaves GL state as found.
        rects = len(layer.panel_rects)
        assert app.open_eye_lab() is True
        run.render_frame(window)  # the framing re-sends the entries once (as any gaze or camera change does)
        run.render_frame(window)
        before = snapshot_gl_state()
        run.render_frame(window)
        assert snapshot_gl_state() == before
        assert "eye_lab" in layer._drawn and len(layer.panel_rects) == rects  # the room takes the right zone's slot
        # Eye LookDev phase 3: a look drawn in the "full" tier (LOOK program, noise texture on its unit) with the lab
        # window's "Reflexe" section; still the GL state as found.
        assert app.set_eye(**{"look.wet_sclera": 0.7, "look.irregularity_deg": 0.5, "look.lid_band": 0.6}) is True
        run.render_frame(window)  # the change re-sends the entries once; the LOOK program and noise are created
        run.render_frame(window)
        before = snapshot_gl_state()
        run.render_frame(window)
        assert snapshot_gl_state() == before
        assert app.viewport.eye_pass._noise is not None
        # Eye LookDev phase 4: iris values (IRIS program, the derived relief texture of the procedural iris) with the
        # lab window's "Iris" section; still the GL state as found.
        assert app.set_eye(**{"look.iris.light": 1.0, "look.iris.crescent": 1.0, "look.iris.relief": 0.5,
                              "look.iris.pupil_edge_mm": 0.1}) is True
        run.render_frame(window)
        run.render_frame(window)
        before = snapshot_gl_state()
        run.render_frame(window)
        assert snapshot_gl_state() == before
        assert any(t is not None for t in app.viewport.eye_pass._relief.values())
        # Eye LookDev phase 5: the import draft open in the lab (the source image as a texture, both circles drawn),
        # then imported (the copy as the eye's texture, height from alpha); still the GL state as found.
        import tempfile
        from pathlib import Path

        import numpy as np

        from gui import iris_import_model as im
        from mirai import iris_import as ii

        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "iris.png"
            yy, xx = np.mgrid[0:96, 0:96]
            rr = np.hypot(xx - 47.5, yy - 47.5)
            rgba = np.full((96, 96, 4), 255, np.uint8)
            rgba[rr < 40, :3] = (90, 120, 160)
            rgba[rr < 12, :3] = 5
            source.write_bytes(ii.encode_png(rgba))
            lab = layer.eye_lab
            draft, message = im.open_draft(source)
            assert message == "" and draft is not None
            lab.importer.draft = draft
            lab.importer._set_texture(draft)
            run.render_frame(window)
            before = snapshot_gl_state()
            run.render_frame(window)
            assert snapshot_gl_state() == before and lab.importer._texture is not None
            from mirai.controllers import eye_room as eye_room_module

            old_dir = eye_room_module.EYE_IMPORT_DIR
            eye_room_module.EYE_IMPORT_DIR = Path(tmp) / "eye_import"
            try:
                assert im.run_import(app, draft) is True
            finally:
                eye_room_module.EYE_IMPORT_DIR = old_dir
            assert app.set_eye(**{"look.iris.relief": 0.6}) is True  # relief from the copy's alpha
            run.render_frame(window)
            run.render_frame(window)
            before = snapshot_gl_state()
            run.render_frame(window)
            assert snapshot_gl_state() == before
            lab.importer.draft = None
            lab.importer._set_texture(None)
        # AD-035 M1: a sclera colour map (the repository's synthetic map) drawn with the lab's "Lederhaut" section,
        # untinted in the lab (S-4); still the GL state as found.
        synthetic = (Path(__file__).resolve().parents[1] / "docs" / "research" / "eye_sclera_assets_2026-11-17"
                     / "synthetic_sclera_front_disc_1024.png")
        assert app.set_eye_sclera_image(str(synthetic)) is True
        run.render_frame(window)
        run.render_frame(window)
        before = snapshot_gl_state()
        run.render_frame(window)
        assert snapshot_gl_state() == before
        drawn = app.viewport._eye_entries[eye.id]
        assert drawn.sclera_texture == str(synthetic) and drawn.sclera_tint[3] == 0.0
        assert any(key[-1] for key in app.viewport.eye_pass.programs)  # the SCLERA_MAP program drew
        app.close_eye_lab()
        run.render_frame(window)
        assert len(layer.panel_rects) == rects
    finally:
        layer.close()
        window.close()


def test_paint_room_panel_and_a_stroke_through_the_window_upload_the_live_texture():
    """AD-037 §8 Phase 2: the Paint Room in the real window - the panel draws, a plain LMB drag in the viewport paints
    (one Undo step), the live texture is uploaded box by box, and frames leave the GL state as found; Phase 3: the layer
    list draws, layer steps keep the texture."""
    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")

    def _tick(app, window, n):  # the window's clock tick (`main._tick`) before each frame
        for _ in range(n):
            app.update_viewport(0.0)
            run.render_frame(window)

    try:
        mesh = app.scene.mesh
        for i, fid in enumerate(mesh.all_face_ids()):
            mesh.set_face_uvs(fid, [(i / 6 + du / 6, dv) for du, dv in ((0, 0), (1, 0), (1, 1), (0, 1))])
        app.viewport.on_topology_changed()  # the UVs reach the GL buffers
        app.set_paint_resolution(1024)
        assert app.open_paint_room() is True
        _tick(app, window, 3)
        rects = layer.panel_rects
        assert rects  # the room's panel
        px, py = _center(rects[-1])
        assert layer._over_panel(px, window.height - py)  # Manu 2026-11-18: the panel takes the mouse in the room
        before = snapshot_gl_state()
        _tick(app, window, 1)
        assert snapshot_gl_state() == before
        # a stroke in the middle of the viewport, away from every panel
        x0, y0 = window.width * 0.55, window.height * 0.5
        window.dispatch_event("on_mouse_motion", x0, y0, 0, 0)
        _tick(app, window, 1)
        window.dispatch_event("on_mouse_press", x0, y0, mouse.LEFT, 0)
        for i in range(1, 8):
            window.dispatch_event("on_mouse_drag", x0 + 4 * i, y0, 4, 0, mouse.LEFT, 0)
            _tick(app, window, 1)
        window.dispatch_event("on_mouse_release", x0 + 28, y0, mouse.LEFT, 0)
        _tick(app, window, 2)
        obj = app.scene.edit_object
        assert obj.paint is not None and len(app.history) == 1, app.status_message
        texture = app.paint_display.texture(obj)
        assert texture.gl_name is not None and texture.uploads >= 1
        uploads = texture.uploads
        window.dispatch_event("on_mouse_press", x0, y0 + 10, mouse.LEFT, 0)
        window.dispatch_event("on_mouse_release", x0, y0 + 10, mouse.LEFT, 0)
        _tick(app, window, 2)
        assert texture.uploads > uploads and len(app.history) == 2  # a dab: its boxes only
        # Phase 4a (§12): an alpha tip - the panel draws its rows (Spitze, Winkel, Kreismaske, Abstand), a stroke paints
        assert app.set_paint_tip("test/ader") is True
        _tick(app, window, 2)
        window.dispatch_event("on_mouse_press", x0, y0 - 10, mouse.LEFT, 0)
        for i in range(1, 8):
            window.dispatch_event("on_mouse_drag", x0 + 6 * i, y0 - 10, 6, 0, mouse.LEFT, 0)
            _tick(app, window, 1)
        window.dispatch_event("on_mouse_release", x0 + 42, y0 - 10, mouse.LEFT, 0)
        _tick(app, window, 3)
        assert len(app.history) == 3 and not app.paint_stroking, app.status_message
        assert app.set_paint_tip(None) is True
        # Phase 3: the layer list draws with two layers; a layer value is one step and re-sends only painted boxes
        assert app.add_paint_layer() is True
        _tick(app, window, 2)
        assert app.set_paint_layer("Ebene 1", blend="multiply") is True
        _tick(app, window, 2)
        assert len(app.history) == 5 and app.paint_display.texture(obj) is texture
        before = snapshot_gl_state()
        _tick(app, window, 1)
        assert snapshot_gl_state() == before
        assert app.close_paint_room() is True
        _tick(app, window, 2)
        assert app.viewport.render_mesh.material.texture is texture  # the paint stays shown outside the room
    finally:
        layer.close()
        window.close()


def test_paint_channels_the_channel_view_and_lookdev_inside_the_room_through_the_window():
    """AD-037 §15 (Phase 5): the panel draws the channel and view rows and a grey channel's value; a stroke on the relief
    channel through the window uploads that channel's live texture (shown by the "Kanal" view); LookDev opens inside
    the room, a stroke there paints the relief LookDev draws as a live map; frames leave the GL state as found; closing
    the room closes LookDev too."""
    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")

    def _tick(app, window, n):
        for _ in range(n):
            app.update_viewport(0.0)
            run.render_frame(window)

    def _stroke(x0, y0):
        window.dispatch_event("on_mouse_motion", x0, y0, 0, 0)
        _tick(app, window, 1)
        window.dispatch_event("on_mouse_press", x0, y0, mouse.LEFT, 0)
        for i in range(1, 8):
            window.dispatch_event("on_mouse_drag", x0 + 4 * i, y0, 4, 0, mouse.LEFT, 0)
            _tick(app, window, 1)
        window.dispatch_event("on_mouse_release", x0 + 28, y0, mouse.LEFT, 0)
        _tick(app, window, 3)

    try:
        mesh = app.scene.mesh
        for i, fid in enumerate(mesh.all_face_ids()):
            mesh.set_face_uvs(fid, [(i / 6 + du / 6, dv) for du, dv in ((0, 0), (1, 0), (1, 1), (0, 1))])
        app.viewport.on_topology_changed()
        app.set_paint_resolution(1024)
        assert app.open_paint_room() is True
        assert app.set_paint_channel("relief") and app.set_paint_view("channel")
        _tick(app, window, 3)
        x0, y0 = window.width * 0.55, window.height * 0.5
        _stroke(x0, y0)
        obj = app.scene.edit_object
        assert [layer_.channel for layer_ in obj.paint.layers] == ["relief"], app.status_message
        relief = app.paint_display.texture(obj, "relief")
        assert relief.gl_name is not None and relief.uploads >= 1
        assert app.viewport.render_mesh.material.texture is relief  # the "Kanal" view shows the channel
        assert app.set_paint_view("lookdev") and app.lookdev_open
        _tick(app, window, 8)  # LookDev prepares its shaders behind the status line first
        assert app.viewport.shading == "lookdev"
        uploads = relief.uploads
        _stroke(x0, y0 + 12)
        assert len(app.history) == 2 and relief.uploads > uploads, app.status_message
        assert app.lookdev.look_draw(obj).relief_map is relief
        before = snapshot_gl_state()
        _tick(app, window, 1)
        assert snapshot_gl_state() == before
        assert app.close_paint_room() is True and not app.lookdev_open
        _tick(app, window, 2)
    finally:
        layer.close()
        window.close()


def test_paint_brush_picker_thumbnails_import_card_and_release(tmp_path):
    """AD-037 §14 Phase 4c: the picker popup in the real window - both tabs draw their thumbnails as GL textures (within
    the per-frame budget), the popup owns the mouse, choosing a preset sets the brush; the import card imports an alpha
    into the user folder and sets the tip; frames leave the GL state as found; closing the room frees the textures."""
    import numpy as np

    from gui import brush_picker_model as bm
    from mirai.iris_import import encode_png
    from mirai.paint import library as lib

    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")

    def _tick(n):
        for _ in range(n):
            app.update_viewport(0.0)
            run.render_frame(window)

    try:
        app.set_paint_user_dir(tmp_path / "paint")
        mesh = app.scene.mesh
        for i, fid in enumerate(mesh.all_face_ids()):
            mesh.set_face_uvs(fid, [(i / 6 + du / 6, dv) for du, dv in ((0, 0), (1, 0), (1, 1), (0, 1))])
        app.viewport.on_topology_changed()
        assert app.open_paint_room() is True
        _tick(3)
        panel = layer.paint
        picker = panel.picker
        assert picker.textures  # the brush row's and the tip's previews
        picker.open(bm.TAB_BRUSHES)
        _tick(8)
        assert picker.is_open and layer.popup_open
        presets = len(app.paint_library.presets())
        assert sum(1 for key in picker.textures if key[0] == "preset") >= 3
        picker.open(bm.TAB_ALPHAS)
        _tick(8)
        assert picker.tab == bm.TAB_ALPHAS and sum(1 for key in picker.textures if key[0] == "alpha") >= 6
        assert all(seconds < 0.15 for seconds, _ in picker.thumb_frames), picker.thumb_frames
        before = snapshot_gl_state()
        _tick(1)
        assert snapshot_gl_state() == before
        app.select_paint_preset("builtin:poren_spray")
        assert app.paint_brush.dynamics.spray and presets >= 6
        # the import card (the file browser's pick is `open_card`)
        y, x = np.mgrid[0:64, 0:64]
        grey = (np.clip(1.0 - np.hypot(x - 31.5, y - 31.5) / 32.0, 0.0, 1.0) * 255).astype(np.uint8)
        rgba = np.dstack([grey, grey, grey, np.full_like(grey, 255)])
        source = tmp_path / "in" / "scheibe.png"
        source.parent.mkdir(parents=True)
        source.write_bytes(encode_png(rgba))
        assert picker.open_card(source)
        _tick(3)
        assert picker.card_rect is not None and picker.card_rect in layer.panel_rects
        entry = app.import_paint_alpha(picker.draft)
        picker.close_card()
        _tick(2)
        assert entry is not None and app.paint_brush.tip.alpha == entry.id
        assert entry.path.parent == tmp_path / "paint" / "alphas"
        # the room's close button: the room closes inside the frame that has already drawn the thumbnails (crashed with
        # GL_INVALID_OPERATION when they were freed before the render, Manu 2026-12-05)
        draw = panel.draw

        def draw_then_close() -> None:
            draw()
            panel.draw = draw
            assert app.close_paint_room() is True

        panel.draw = draw_then_close
        _tick(1)
        assert not app.paint_room_open
        _tick(1)
        assert not picker.textures and picker.draft is None and not layer.popup_open
        assert lib.PaintLibrary(tmp_path / "paint").alpha_entry(entry.id) is not None
    finally:
        layer.close()
        window.close()
