"""Brush Mode M1 (Manu 2026-11-29; every default `PROVISIONAL`): the `brush` binding context and its resolution (the keys choose the
brush, the LMB drag strokes, Shift = Smooth), the keys checked against every other layer, the session's allow-list, the
per-brush settings, strength and radius, the cursor wrap, the interruptions, the ring and the HUD. The stroke lifecycle itself
(one entry, click, Esc rollback + latch, Undo between strokes, Ctrl inversion, Alt) is in `test_application_smooth_stroke.py` / `test_application_deform_stroke.py`.
"""

from __future__ import annotations

import dataclasses

import pytest

import tests._bootstrap  # noqa: F401
from mirai.application import Application
from mirai.controllers import brush_mode as bmod
from mirai.controllers.brush_mode import BRUSHES, STRENGTH_STEPS_PERCENT, BrushModeSettings
from mirai.interaction import commands as cmd
from mirai.interaction.bindings import KEYMAP_PATH, build_default_bindings
from mirai.interaction.input import (
    BRUSH_CONTEXT, KNIFE_CONTEXT, MORPH_CONTEXT, SUBD_CONTEXT, TOPOLOGY_CONTEXT, WINDOW_CONTEXT, BindingSet, Input,
)
from mirai.interaction.session import RunContext
from mirai.morph_targets import MORPH_KEYS
from mirai.soft_selection import RADIUS_STEPS_PERCENT
from mirai.subdivision import SUBD_KEYS
from tests.brush_support import (
    ALT_B, CTRL_I, CTRL_P, ESC, I, P, R, S, UNDO, drive, hold, key, open_mode, release, set_radius, stroke,
)
from tests.test_application_delete_dissolve import _app
from tests.test_application_smooth_stroke import _bumpy_app, _path, _row_z, _screen, ON_PATH, OFF_PATH
from tests.test_application_deform_stroke import _flat_app, _z, ROW
from viewport.overlay import TOOL_ACTIVE_LAYER, TOOL_MIRROR_DIM_LAYER, TOOL_PREVIEW_LAYER

BRUSH_KEYS = (P, CTRL_P, I, CTRL_I, S, R)


# --- bindings: the context, and every key checked against the other layers ---------------------------------------------


def test_the_brush_context_binds_the_four_brushes_and_the_two_inverted_chords():
    bindings = build_default_bindings()
    expect = {P: cmd.BRUSH_PINCH, CTRL_P: cmd.BRUSH_PINCH, I: cmd.BRUSH_INFLATE, CTRL_I: cmd.BRUSH_INFLATE,
              S: cmd.BRUSH_SMOOTH, R: cmd.BRUSH_RELAX, ALT_B: cmd.BRUSH_MODE_TOGGLE}
    for input, command in expect.items():
        assert bindings.command_for(input, BRUSH_CONTEXT) == command, input
    assert BRUSH_CONTEXT == "brush" and set(cmd.BRUSH_COMMANDS) <= cmd.HOLD_COMMANDS


def test_ctrl_s_is_not_a_brush_key_and_stays_save():
    bindings = build_default_bindings()
    ctrl_s = key("s", "ctrl")
    assert bindings.command_for(ctrl_s, BRUSH_CONTEXT) is None
    assert bindings.command_for(ctrl_s, WINDOW_CONTEXT) == cmd.SAVE_SCENE
    app = _bumpy_app()
    assert app._brush.session.grabs(__import__("mirai.interaction.session", fromlist=["KeyPress"]).KeyPress(ctrl_s)) is False
    assert app.key_press(ctrl_s) is False and app.brush_mode_open and not app.brush_held


def test_the_new_keys_are_free_in_every_other_layer():
    """Re-checked 2026-11-29 (open point of the assessment): `Alt+B`, `Ctrl+P`, `Ctrl+I` are unbound in the global defaults,
    `SUBD_KEYS`, `MORPH_KEYS` and Manu's `config/keymap.json`; the bare letters are bound globally (Pivot, Loop Insert / Inset,
    Smooth, Scale) and the brush context shadows them only while the session runs - Manu's file binds only `R` (Scale)."""
    defaults = build_default_bindings()
    fresh = (ALT_B, CTRL_P, CTRL_I)
    taken_by_subd = {entry.input for entry in SUBD_KEYS}
    taken_by_morph = {entry.input for entry in MORPH_KEYS}
    user = BindingSet.from_json_file(KEYMAP_PATH)
    entries = {(ctx, inp): command for ctx, inp, command in user.user_entries()}
    for input in fresh:
        assert defaults.command_for(input) is None, input
        for context in (KNIFE_CONTEXT, TOPOLOGY_CONTEXT, SUBD_CONTEXT, MORPH_CONTEXT):
            assert defaults.command_for(input, context) is None, (input, context)
        assert input not in taken_by_subd and input not in taken_by_morph
        assert not [k for k in entries if k[1] == input], f"{input} is in config/keymap.json"
    assert not [k for k in entries if k[0] == BRUSH_CONTEXT]
    letters = {k[1].value: (k[0], command) for k, command in entries.items() if k[1] in (P, I, S, R)}
    assert letters == {"r": ("global", cmd.SCALE)}  # the only bare brush letter Manu's file binds
    assert defaults.command_for(P) == cmd.PIVOT_PLACE and defaults.command_for(S) == cmd.SMOOTH


def test_alt_b_is_not_a_global_binding_so_the_morph_lab_still_starts():
    """The Morph Lab owns Alt+B (`LAB_KEYS`) and refuses to start when a global context binds it: the toggle sits in the
    brush context and `Application._resolve_key` takes it only where nothing else binds the key."""
    defaults = build_default_bindings()
    assert defaults.command_for(ALT_B) is None and defaults.command_for(ALT_B, KNIFE_CONTEXT) is None
    app = Application()
    assert app._resolve_key(ALT_B) == cmd.BRUSH_MODE_TOGGLE
    assert app._resolve_key(P) == cmd.PIVOT_PLACE  # a brush letter resolves globally while the mode is off


# --- the session resolves its context first; V and N stay reachable ----------------------------------------------------


def test_while_the_mode_runs_the_brush_letters_are_brushes_not_their_global_commands():
    app = _bumpy_app()
    app.pointer_motion(*_screen(app, (5.0, 5.0, 0.0)))
    for input, brush in ((P, "pinch"), (I, "inflate"), (S, "smooth"), (R, "relax")):
        assert app.key_press(input) is True
        assert app._gesture is None and not app.brush_held  # no Pivot, no Inset / Loop Insert, no dial, no Scale
        assert app.brush_editing == brush  # the key only chooses the brush
    assert app.history is not None and len(app.history) == 0
    assert app.key_press(CTRL_P) is True and app.brush_editing == "pinch"  # the chords choose too


def test_the_mode_off_the_brush_letters_are_what_they_were():
    app = _app(6)
    app.pointer_motion(*_screen(app, (3.0, 3.0, 0.0)))
    assert app.key_press(S) is True and app._gesture is not None and app._gesture.command == cmd.SMOOTH
    release(app)


def test_v_and_n_stay_reachable_in_the_mode():
    app = _bumpy_app()
    view = app.subdivision.view
    assert app.key_press(key("v")) is True
    assert app.subdivision.view != view  # V = the SubD view
    assert app._resolve_key(key("n")) == cmd.MORPH_WEIGHT_DRAG
    assert app.can_run(cmd.MORPH_WEIGHT_DRAG, RunContext("key", key("n"))) is None
    assert app.brush_mode_open


# --- the allow-list ----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("input", [key("w"), key("e"), key("t"), key("g"), key("1"), key("2"), key("4"), key("delete"),
                                   key("c"), key("b", "ctrl"), key("j"), key("x"), key("5"), key("tab")])
def test_transforms_topology_and_mode_switches_are_refused_silently(input):
    app = _bumpy_app()
    state = app.scene.mesh.export_state()
    mode = app.selection.mode
    assert app.key_press(input) is False
    assert app.scene.mesh.export_state() == state and app.selection.mode is mode
    assert app.brush_mode_open and app.interaction_owner == "brush" and app._gesture is None


@pytest.mark.parametrize("input", [key("d"), key("o"), key("m", "ctrl"), key("shift+s".split("+")[1], "shift")])
def test_display_soft_mask_and_symmetry_are_allowed_between_strokes(input):
    app = _bumpy_app()
    assert app.can_run(app._resolve_key(input), RunContext("key", input)) is None


def test_undo_symmetry_and_mask_wait_for_the_key():
    app = _bumpy_app()
    path = _path(app)
    stroke(app, S, path)
    assert app.can_run(cmd.UNDO, RunContext("key", UNDO)) is None
    hold(app, S, path[0])
    for command in (cmd.UNDO, cmd.REDO, cmd.SYMMETRY_CYCLE, cmd.MASK_TOGGLE, cmd.SUBD_CYCLE_VIEW):
        refusal = app.can_run(command, RunContext("key"))
        assert refusal is not None and refusal.text is None, command  # silent
    assert app.can_run(cmd.CYCLE_DISPLAY_MODE, RunContext("key")) is None  # the display stays
    release(app)
    assert app.can_run(cmd.UNDO, RunContext("key", UNDO)) is None


def test_the_scene_saves_between_strokes_but_not_while_a_key_is_held(tmp_path):
    app = _bumpy_app()
    path = tmp_path / "scene.mirai.json"
    assert app.save_scene_file(path) is not False and path.is_file()  # the mode is view state: saving is fine
    hold(app, S, _path(app)[0])
    assert app.save_scene_file(tmp_path / "held.mirai.json") is False
    assert "brush" in app.status_message
    release(app)


# --- the mode: open, refuse, leave -------------------------------------------------------------------------------------


def test_the_mode_opens_and_closes_cleanly_and_a_second_open_is_a_no_op():
    app = _app(6)
    assert app.open_brush_mode() and app.open_brush_mode() and app.interaction_owner == "brush"
    app.pointer_motion(*_screen(app, (3.0, 3.0, 0.0)))
    assert app.viewport.tool_line_layers[TOOL_PREVIEW_LAYER]  # the ring follows the cursor
    assert app.close_brush_mode() is True and app.interaction_owner is None and not app.brush_mode_open
    assert not app.viewport.tool_line_layers[TOOL_PREVIEW_LAYER]
    assert app.close_brush_mode() is False


def test_the_mode_is_refused_in_object_mode_and_inside_it_the_mode_switches_are():
    app = _app(6)
    app.key_press(key("4"))
    assert app.open_brush_mode() is False and "1/2/3" in app.status_message
    app.key_press(key("3"))
    assert app.open_brush_mode() is True
    assert app.key_press(key("4")) is False  # the mode switches are refused inside


def test_the_mode_is_refused_while_a_gesture_is_held():
    app = _app(6)
    app.pointer_motion(*_screen(app, (3.0, 3.0, 0.0)))
    assert app.key_press(key("w")) is True and app.interaction_owner == "transform"
    assert app.open_brush_mode() is False and "not while the transform interaction runs" in app.status_message
    assert app.interaction_owner == "transform"


def test_the_mode_ends_with_its_object_and_with_the_scene():
    app = _app(6)
    open_mode(app)
    app._brush.obj = object()  # the edit object changed
    app.update_viewport(0.0)
    assert not app.brush_mode_open and "edit object changed" in app.status_message
    open_mode(app)
    app.shutdown()
    assert not app.brush_mode_open


def test_alt_b_toggles_and_esc_idle_leaves():
    app = _app(6)
    assert app.key_press(ALT_B) is True and app.brush_mode_open
    assert app.key_press(ALT_B) is True and not app.brush_mode_open
    open_mode(app)
    assert app.key_press(ESC) is True and not app.brush_mode_open


def test_alt_b_is_refused_while_a_key_is_held():
    app = _bumpy_app()
    hold(app, S, _path(app)[0])
    assert app.key_press(ALT_B) is False and app.brush_mode_open
    release(app)


# --- hover and display -------------------------------------------------------------------------------------------------


def test_the_selection_hover_and_the_soft_bands_are_hidden_in_the_mode():
    app = _app(6)
    point = _screen(app, (3.0, 3.0, 0.0))
    app.pointer_motion(*point)
    assert app.selection.hovered is not None
    app.key_press(key("o"))  # Soft on: its bands would show at the hover
    open_mode(app)
    assert app.selection.hovered is None
    app.pointer_motion(point[0] + 2.0, point[1], 2.0, 0.0)
    assert app.selection.hovered is None
    assert app._soft_preview_refresh() is False
    assert app.key_press(key("o")) is True  # the Soft toggle is allowed in the mode


def test_the_ring_is_the_outer_radius_and_the_half_influence_dashed_for_a_turned_brush_and_mirrored_under_symmetry():
    app = _flat_app()
    point = _screen(app, (5.0, 5.0, 0.0))
    app.pointer_motion(*point)
    layers = app.viewport.tool_line_layers
    outer, inner = layers[TOOL_PREVIEW_LAYER], layers[TOOL_ACTIVE_LAYER]
    assert len(outer) == len(inner) == 48 and not layers[TOOL_MIRROR_DIM_LAYER]
    app.set_brush_editing("inflate")
    app.set_ctrl_held(True)  # Ctrl turns Inflate around: the ring is dashed
    assert len(app.viewport.tool_line_layers[TOOL_PREVIEW_LAYER]) == 24
    app.set_ctrl_held(False)
    assert len(app.viewport.tool_line_layers[TOOL_PREVIEW_LAYER]) == 48
    app.set_brush_editing("smooth")
    app.set_ctrl_held(True)  # Smooth has no inversion: not dashed
    assert len(app.viewport.tool_line_layers[TOOL_PREVIEW_LAYER]) == 48
    app.set_ctrl_held(False)


def test_the_inner_ring_is_where_the_influence_is_half():
    soft = dataclasses.replace(_app(6).soft_settings, curve="smooth")
    assert bmod.inner_fraction(soft) == pytest.approx(0.5)  # smoothstep(0.5) = 0.5
    assert bmod.inner_fraction(dataclasses.replace(soft, curve="linear")) == pytest.approx(0.5)
    assert bmod.inner_fraction(dataclasses.replace(soft, curve="sharp")) == pytest.approx(1.0 - 0.5 ** 0.5, abs=1e-6)


def test_the_hud_names_the_mode_the_brush_and_the_turned_ctrl():
    from hud import hud_state

    app = _bumpy_app()
    assert hud_state(app).active.startswith("Brush Mode · Pinch · radius 10 % · strength 100 %")
    app.set_brush_editing("inflate")
    app.set_ctrl_held(True)
    assert "Ctrl: Deflate" in hud_state(app).active
    app.set_ctrl_held(False)
    app.close_brush_mode()
    assert hud_state(app).active is None


# --- settings ---------------------------------------------------------------------------------------------------------


def test_the_settings_are_frozen_clamped_and_per_brush():
    settings = BrushModeSettings()
    assert settings.radius_percent == 10 and settings.strength_percent == 100 and settings.strength == 1.0
    with pytest.raises(dataclasses.FrozenInstanceError):
        settings.radius_step = 3  # type: ignore[misc]
    with pytest.raises(ValueError):
        BrushModeSettings(radius_step=len(RADIUS_STEPS_PERCENT))
    with pytest.raises(ValueError):
        BrushModeSettings(strength_step=-1)
    assert settings.with_(radius_step=999).radius_step == len(RADIUS_STEPS_PERCENT) - 1
    assert settings.with_(strength_step=-5).strength_step == 0
    assert settings.stepped("radius_step", 2).radius_percent == RADIUS_STEPS_PERCENT[settings.radius_step + 2]
    with pytest.raises(ValueError):
        settings.with_(falloff="x")
    assert settings.world_radius(20.0) == pytest.approx(2.0)
    assert 100 in STRENGTH_STEPS_PERCENT and list(STRENGTH_STEPS_PERCENT) == sorted(STRENGTH_STEPS_PERCENT)


def test_the_application_edits_one_brush_at_a_time_and_reports_whether_it_changed():
    app = _app(6)
    open_mode(app)
    assert app.set_brush_settings("pinch", radius_step=app.brush_settings("pinch").radius_step) is False
    assert app.set_brush_settings("pinch", radius_step=3, strength_step=1) is True
    assert app.brush_settings("pinch").radius_step == 3 and app.brush_settings("pinch").strength_step == 1
    assert app.brush_settings("inflate") == BrushModeSettings()  # the others did not move
    with pytest.raises(ValueError):
        app.set_brush_settings("grab", radius_step=3)
    with pytest.raises(ValueError):
        app.set_brush_editing("grab")
    assert [b.id for b in BRUSHES] == ["pinch", "inflate", "smooth", "relax", "revert"]
    assert app.set_brush_curve("sharp") is True and app.soft_settings.curve == "sharp"
    assert app.set_brush_curve("sharp") is False
    with pytest.raises(ValueError):
        app.set_brush_curve("wobbly")


def test_the_settings_belong_to_the_session_not_the_scene_file(tmp_path):
    app = _app(6)
    open_mode(app)
    app.set_brush_settings("smooth", radius_step=3)
    assert app.save_scene_file(tmp_path / "scene.mirai.json") is not False
    text = (tmp_path / "scene.mirai.json").read_text(encoding="utf-8")
    assert "brush" not in text.lower()


def test_strength_scales_the_dab_and_100_percent_is_the_old_constant():
    ratios = []
    for percent in (100, 200):
        app = _flat_app()
        app.set_brush_settings("inflate", strength_step=STRENGTH_STEPS_PERCENT.index(percent))
        stroke(app, I, _path(app))
        ratios.append(abs(_z(app, ROW, 5)))
    assert ratios[1] / ratios[0] == pytest.approx(2.0, rel=0.02)
    weak, strong = _bumpy_app(), _bumpy_app()
    weak.set_brush_settings("smooth", strength_step=STRENGTH_STEPS_PERCENT.index(25))
    stroke(weak, S, _path(weak))
    stroke(strong, S, _path(strong))
    assert sum(abs(z) for z in _row_z(strong, ON_PATH)) < sum(abs(z) for z in _row_z(weak, ON_PATH))


def test_the_radius_is_the_brushs_own_and_the_soft_radius_is_not_read():
    narrow, wide = _bumpy_app(), _bumpy_app()
    set_radius(wide, "smooth", 40)
    soft_before = narrow.soft_settings
    for app in (narrow, wide):
        stroke(app, S, _path(app))
    assert _row_z(narrow, OFF_PATH) == _row_z(_bumpy_app(), OFF_PATH)  # 10 %: row 2 is out of reach
    assert _row_z(wide, OFF_PATH) != _row_z(_bumpy_app(), OFF_PATH)  # 40 %: it is not
    assert narrow.soft_settings == soft_before
    soft_radius = _bumpy_app()
    soft_radius.key_press(key("o"))
    soft_radius._soft = soft_radius._soft.with_radius_step(RADIUS_STEPS_PERCENT.index(100), 10.0)
    stroke(soft_radius, S, _path(soft_radius))
    assert _row_z(soft_radius, OFF_PATH) == _row_z(_bumpy_app(), OFF_PATH)  # the sticky Soft radius changed nothing


# --- cursor wrap, interruptions ----------------------------------------------------------------------------------------


def test_the_cursor_wrap_stays_off_for_a_stroke():
    app = _bumpy_app()
    assert app.cursor_wrap_active is False
    hold(app, S, _path(app)[0])
    assert app.cursor_wrap_active is False and app.brush_stroking
    drive(app, _path(app)[:8])
    assert app.cursor_wrap_active is False
    release(app)
    classic = _app(6)
    classic.pointer_motion(*_screen(classic, (3.0, 3.0, 0.0)))
    classic.key_press(S)
    assert classic.cursor_wrap_active is True  # the dials still wrap


def test_a_brush_key_during_a_stroke_does_not_change_the_brush():
    app = _bumpy_app()
    path = _path(app)
    hold(app, S, path[0])
    drive(app, path[:10])
    first = app._brush.session.stroke
    assert app.key_press(R) is True and app.key_press(S) is True  # swallowed: no other brush while the button is down
    assert app._brush.session.stroke is first and app.brush_editing == "smooth"
    assert app.brush_held
    release(app)
    assert not app.brush_held and len(app.history) == 1


def test_the_pairing_is_built_per_stroke_at_the_first_dab(monkeypatch):
    from tests.test_symmetric_ops import make_app

    app = make_app("head_basemesh")
    open_mode(app)
    calls = []
    real = bmod.symmetry_pairing
    monkeypatch.setattr(bmod, "symmetry_pairing", lambda mesh: calls.append(1) or real(mesh))
    width, height = app._services.viewport_size
    centre = (width / 2.0, height / 2.0)
    hold(app, S, centre)
    drive(app, [centre, (centre[0] + 1.0, centre[1])])
    release(app)  # a click: nothing built
    assert calls == []
    path = [(centre[0] - 60.0 + 5.0 * i, centre[1] + 2.0 * i) for i in range(25)]
    stroke(app, S, path)
    stroke(app, S, path)
    assert calls == [1, 1]


def test_the_morph_weight_hold_is_refused_while_a_brush_key_is_held():
    app = _bumpy_app()
    hold(app, S, _path(app)[0])
    assert app.can_run(cmd.MORPH_WEIGHT_DRAG, RunContext("key")).text is None  # refused while the stroke button is down
    release(app)


def test_shift_is_smooth_for_the_stroke_whatever_the_brush_and_the_ring_shows_it():
    """Manu 2026-11-30: "Shift ist Smooth". Shift at the press = the Smooth brush (its own radius and strength) for that stroke."""
    app = _bumpy_app()
    app.set_brush_editing("inflate")
    set_radius(app, "inflate", 3)  # a tiny inflate radius: it would change next to nothing
    app.set_shift_held(True)
    assert app._brush.effective_brush().id == "smooth"
    app.pointer_motion(*_screen(app, (5.0, 5.0, 0.0)))
    path = _path(app)
    stroke(app, None, path)
    assert [c.description for c in app.history._undo_stack] == ["Smooth stroke"]
    assert app.brush_editing == "inflate"  # the active brush did not change
    app.set_shift_held(False)
    assert app._brush.effective_brush().id == "inflate"


def test_the_left_button_strokes_the_active_brush_and_the_other_buttons_are_inert():
    app = _bumpy_app()
    before = app.scene.mesh.export_state()
    point = _screen(app, (5.0, 5.0, 0.0))
    for button in ("RIGHT", "MIDDLE"):
        app.pointer_press(Input("mouse", button, frozenset()), *point)
        app.pointer_drag(30.0, 0.0, point[0] + 30.0, point[1])
        app.pointer_release(button, point[0] + 30.0, point[1])
    assert app.scene.mesh.export_state() == before and len(app.history) == 0
    app.set_brush_editing("relax")
    stroke(app, None, _path(app))
    assert [c.description for c in app.history._undo_stack] == ["Relax stroke"]


# --- performance structure: picks before dabs, one step per frame when the window coalesces ----------------------------------


def test_one_move_picks_every_hit_before_its_first_dab_and_the_ring_shares_the_pick(monkeypatch):
    """A dab moves the surface, so every pick after it re-renders the GPU ID buffer: a move picks first (spacing, ring and the
    dabs' samples from the same state), then dabs."""
    app = _bumpy_app()
    path = _path(app, steps=2)  # two long events: several dabs each
    hold(app, S, path[0])
    sequence = []
    real_pick = app._services.pick_face
    monkeypatch.setattr(type(app._services), "pick_face", lambda self, x, y: sequence.append("pick") or real_pick(x, y))
    stroke_obj = app._brush.session.stroke
    real_dab = stroke_obj._dab
    monkeypatch.setattr(stroke_obj, "_dab", lambda hit: sequence.append("dab") or real_dab(hit))
    drive(app, path[:2])
    assert "dab" in sequence and sequence.count("dab") >= 2
    first_dab = sequence.index("dab")
    assert "pick" not in sequence[first_dab:], sequence  # no pick after the first dab of the move
    release(app)


def test_a_coalescing_window_steps_the_stroke_once_per_frame_and_release_flushes():
    app = _bumpy_app()
    app.coalesce_hover = True  # what `src/main.py` sets
    path = _path(app)
    hold(app, S, path[0])
    before = app.scene.mesh.export_state()
    drive(app, path[:12])  # many mouse events, no frame yet: nothing is dabbed
    assert app.scene.mesh.export_state() == before
    app.update_viewport(0.0)  # the frame tick takes the step to the latest position
    assert app.scene.mesh.export_state() != before
    mid = app.scene.mesh.export_state()
    drive(app, path[12:])
    release(app)  # the way not yet dabbed is flushed, then one entry
    assert app.scene.mesh.export_state() != mid and len(app.history) == 1
    assert app._brush.session.goal is None


def test_a_frame_budget_trails_the_pointer_and_esc_drops_the_goal(monkeypatch):
    from mirai.controllers import brush_mode

    app = _bumpy_app()
    app.coalesce_hover = True
    monkeypatch.setattr(brush_mode, "FRAME_BUDGET_S", 0.0)  # every frame is over budget after its first dab
    path = _path(app, steps=40)
    hold(app, S, path[0])
    app.pointer_drag(0.0, 0.0, *path[-1])
    session = app._brush.session
    assert session.goal is not None
    counts = []
    for _ in range(3):
        app.update_viewport(0.0)
        counts.append(session.stroke.dabs)
    assert counts == sorted(counts) and counts[-1] > counts[0] >= 1  # it trails: a few dabs per frame, not all at once
    assert app.key_press(ESC) is True and session.goal is None
    assert len(app.history) == 0
    release(app)
