"""AD-046 §12.4: Jaw Open animation through `Application` on `scenes/Gollum_Head_09_rigging_02.mirai.json` with the
C1 probe's jaw setup (23°, a slide; `experiments/drag_cost/probe_morph_gl._probe_jaw_setup`).

Pinned here: keys 0 % at frame 1 and 70 % at 24 - `set_animation_frame(f)` from a fresh app equals stepping 1 → f and
random-order scrubbing (jaw value, shown pose, skinned positions bit-exact); playback with a synthetic `dt` (frame
skipping, no loop, the end holds; loop wraps); the auto-pause on a manual change (D2); the refusal while a morph view is
open (D12); one History entry per key edit and none for frames / play; Undo / Redo re-applies the frame; the key states;
save → reload opens at the saved frame with an identical surface; after „Entfernen“ of the jaw control the track is kept
and skipped (dead, D7); a recapture of „offen“ changes every keyed frame; crossing 0 % while playing builds no new
surface `RenderMesh` after the first frame (C1). Headless."""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401
from core.animation import Animation, Channel, Key
from core.rig import rest_frame
from mirai import lid_controls as lc
from mirai.animation.channels import jaw_channel
from mirai.skinning import BonePose
from tests.interaction_trace import CTRL_Y, CTRL_Z, HEIGHT, OVERLAYS, WIDTH, Driver

SCENE = Path(__file__).resolve().parents[1] / "scenes" / "Gollum_Head_09_rigging_02.mirai.json"
pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum rigging scene is not in this checkout")


def _load(path=SCENE):
    d = Driver("cube")
    app = d.app
    app.load_scene("file", scene_path=path, **OVERLAYS)
    app.set_viewport_size(WIDTH, HEIGHT)
    app.update_viewport(0)
    return d


def _jaw_setup(app, degrees: float = 23.0):
    """The C1 probe's jaw setup through the `Application` API: 23° about the bone's X and a slide, captured."""
    rig = app.scene.rig
    if rig.jaw_controls:
        return rig.jaw_controls[0].bone
    jaw = next(b.id for b in rig.bones if b.name == "Kiefer")
    rb, _ = rest_frame(rig.bone(jaw))
    world = (0.0, -0.012, 0.03)
    local = tuple(sum(rb[k][i] * world[k] for k in range(3)) for i in range(3))
    assert app.assign_jaw_bone(jaw)
    app._skeleton.set_pose({jaw: BonePose(rotation=lc.rodrigues((1.0, 0.0, 0.0), math.radians(degrees)),
                                          translation=local)})
    assert app.capture_jaw_open(jaw), app.status_message
    app.set_jaw_value(jaw, 0)
    return jaw


def _keyed(d):
    app = d.app
    jaw = _jaw_setup(app)
    assert app.set_animation_frame(1)
    assert app.key_jaw_open(jaw)
    assert app.set_animation_frame(24)
    app.set_jaw_value(jaw, 70)
    assert app.key_jaw_open(jaw)
    return jaw


@pytest.fixture
def d():
    return _load()


def _surface(app):
    app.update_viewport(0)
    surface = app.skin.provider.surface_mesh
    if surface is None:
        return None
    return tuple(surface.vertex_position(v) for v in app.scene.mesh.all_vertex_ids())


def _shown(app, jaw):
    return (app.jaw_value(jaw), app._objects.shown_pose(app._skeleton.pose).get(jaw), _surface(app))


def _render_meshes(app) -> set:
    vp = app.viewport
    meshes = list(vp.entry_surface_render_meshes.values())
    if vp.surface_render_mesh is not None:
        meshes.append(vp.surface_render_mesh)
    return {id(rm) for rm in meshes}


# -- keys, evaluation, determinism -----------------------------------------------------------------------------------


def test_keys_are_document_data_and_frames_evaluate(d):
    app = d.app
    jaw = _keyed(d)
    track = app.scene.animation.track(jaw_channel(jaw))
    assert track.keys == (Key(1, 0.0), Key(24, 70.0))
    app.set_animation_frame(1)
    assert app.jaw_value(jaw) == 0
    app.set_animation_frame(12)
    assert 0 < app.jaw_value(jaw) < 70
    app.set_animation_frame(30)  # after the last key: held
    assert app.jaw_value(jaw) == 70
    assert app.set_animation_frame(1000) and app.animation_frame == 48  # clamped to the range
    assert app.set_animation_frame(-5) and app.animation_frame == 1


def test_scrubbing_is_deterministic(d):
    app = d.app
    jaw = _keyed(d)
    expected = {}
    app.set_animation_frame(1)
    for f in range(1, 25):  # stepping 1 → f
        if f > 1:
            app.step_animation(1)
        assert app.animation_frame == f
        expected[f] = _shown(app, jaw)
    order = list(range(1, 25))
    random.Random(46).shuffle(order)
    for f in order:  # random-order scrubbing
        app.set_animation_frame(f)
        assert _shown(app, jaw) == expected[f]
    for f in (12, 24, 5):  # a fresh app, straight to f
        fresh = _load()
        fresh_jaw = _keyed(fresh)
        fresh.app.set_animation_frame(f)
        assert _shown(fresh.app, fresh_jaw) == expected[f]


def test_key_states(d):
    app = d.app
    jaw = _jaw_setup(app)
    channel = jaw_channel(jaw)
    assert app.jaw_open_key_state(jaw) == "none"
    app.set_animation_frame(1)
    app.key_jaw_open(jaw)
    assert app.jaw_open_key_state(jaw) == "keyed"
    app.set_animation_frame(10)
    assert app.jaw_open_key_state(jaw) == "animated"
    app.set_jaw_value(jaw, 40)
    assert app.jaw_open_key_state(jaw) == "modified"
    app.set_animation_frame(11)  # D2: the next frame change re-evaluates
    assert app.jaw_value(jaw) == 0 and app.jaw_open_key_state(jaw) == "animated"
    app.set_animation_frame(1)
    app.set_jaw_value(jaw, 5)
    assert app.jaw_open_key_state(jaw) == "modified"
    assert app.animation_key_frames(channel) == (1,)


# -- History ---------------------------------------------------------------------------------------------------------


def test_one_history_entry_per_key_edit_and_none_for_frames_or_play(d):
    app = d.app
    jaw = _jaw_setup(app)
    depth = len(app.history._undo_stack)
    app.set_animation_frame(1)
    app.key_jaw_open(jaw)
    assert len(app.history._undo_stack) == depth + 1
    app.set_animation_frame(24)
    app.step_animation(-1)
    app.play_animation()
    app.update_viewport(0.5)
    app.pause_animation()
    assert len(app.history._undo_stack) == depth + 1
    app.set_animation_frame(24)
    app.set_jaw_value(jaw, 70)
    app.key_jaw_open(jaw)
    app.set_jaw_value(jaw, 60)
    app.key_jaw_open(jaw)  # replace at 24
    assert not app.key_jaw_open(jaw)  # unchanged: no entry
    app.delete_jaw_open_key(jaw)
    assert len(app.history._undo_stack) == depth + 4
    assert app.set_animation_settings(fps=30, end=60, loop=True)
    assert not app.set_animation_settings(fps=30)  # unchanged
    assert not app.set_animation_settings(start=100)  # after end: refused
    assert len(app.history._undo_stack) == depth + 5
    assert app.animation_settings() == app.scene.animation and app.animation_settings().fps == 30.0


def test_undo_redo_reapplies_the_frame(d):
    app = d.app
    jaw = _keyed(d)
    app.set_animation_frame(24)
    app.set_jaw_value(jaw, 50)
    app.key_jaw_open(jaw)
    assert app.jaw_value(jaw) == 50
    d.tap(CTRL_Z)
    assert app.scene.animation.track(jaw_channel(jaw)).key_at(24).value == 70.0
    assert app.jaw_value(jaw) == 70  # the restored curve, shown
    d.tap(CTRL_Y)
    assert app.jaw_value(jaw) == 50
    d.tap(CTRL_Z)
    d.tap(CTRL_Z)  # the 70 % key goes: the track keeps the 0 % key
    assert app.jaw_value(jaw) == 0
    d.tap(CTRL_Z)  # the first key goes: no animation, the value stays as it is
    assert app.scene.animation == Animation() or app.scene.animation is None
    d.tap(CTRL_Y)
    d.tap(CTRL_Y)
    assert app.jaw_value(jaw) == 70


def test_deleting_the_last_key_keeps_the_current_value(d):
    app = d.app
    jaw = _jaw_setup(app)
    app.set_animation_frame(5)
    app.set_jaw_value(jaw, 30)
    app.key_jaw_open(jaw)
    assert app.delete_jaw_open_key(jaw)
    assert app.scene.animation == Animation()  # the empty value stays (fps / range survive)
    assert app.jaw_value(jaw) == 30 and app.jaw_open_key_state(jaw) == "none"
    assert not app.delete_jaw_open_key(jaw)


# -- playback --------------------------------------------------------------------------------------------------------


def test_playback_skips_frames_and_stops_at_the_end(d):
    app = d.app
    jaw = _keyed(d)
    app.set_animation_frame(1)
    assert app.play_animation() and app.animation_playing
    app.update_viewport(1 / 24)
    assert app.animation_frame == 2
    app.update_viewport(0.25)  # 6 frames in one tick: skipped, evaluated directly
    assert app.animation_frame == 8
    expected = _load()
    expected_jaw = _keyed(expected)
    expected.app.set_animation_frame(8)
    assert app.jaw_value(jaw) == expected.app.jaw_value(expected_jaw)
    app.update_viewport(10.0)
    assert app.animation_frame == 48 and not app.animation_playing  # no loop: the end holds
    assert app.jaw_value(jaw) == 70
    assert app.play_animation() and app.animation_frame == 1  # at the end: from the start
    app.pause_animation()
    app.set_animation_settings(loop=True)
    app.set_animation_frame(47)
    app.play_animation()
    app.update_viewport(3 / 24)  # 47 → 50 wraps to 2
    assert app.animation_playing and app.animation_frame == 2


def test_a_manual_change_pauses_playback(d):
    app = d.app
    jaw = _keyed(d)
    app.set_animation_frame(1)
    app.play_animation()
    app.update_viewport(0.2)
    frame = app.animation_frame
    assert app.animation_playing
    app.set_jaw_value(jaw, 33)
    assert not app.animation_playing and app.animation_frame == frame
    assert app.jaw_value(jaw) == 33 and app.jaw_open_key_state(jaw) == "modified"


def test_playback_refused_while_a_morph_view_is_open(d):
    app = d.app
    _keyed(d)
    lid = app.create_morph_target()
    assert lid is not None and app.edit_morph_target() and app.morph_view_open
    assert not app.play_animation() and not app.animation_playing
    assert "Morph" in app.status_message


# -- save / load -----------------------------------------------------------------------------------------------------


def test_save_and_reload_open_at_the_saved_frame(d, tmp_path):
    app = d.app
    jaw = _keyed(d)
    app.set_animation_frame(12)
    shown = _shown(app, jaw)
    path = tmp_path / "anim.mirai.json"
    assert app.save_scene_file(path)
    raw = json.loads(path.read_text())
    assert raw["version"] == 20 and raw["view"]["animation"] == {"frame": 12}
    assert raw["animation"]["tracks"] == [{"kind": "jaw.open", "ref": [int(jaw)],
                                           "keys": [[1, 0.0, "smooth"], [24, 70.0, "smooth"]]}]
    loaded = _load(path)
    assert loaded.app.animation_frame == 12
    assert loaded.app.scene.animation == app.scene.animation
    assert _shown(loaded.app, jaw) == shown


def test_saving_with_a_morph_view_open_keeps_the_keys(d, tmp_path):
    app = d.app
    _keyed(d)
    lid = app.create_morph_target()
    assert lid is not None and app.edit_morph_target()
    path = tmp_path / "view.mirai.json"
    assert app.save_scene_file(path)
    assert json.loads(path.read_text())["animation"] == json.loads(json.dumps(app.scene.animation.to_dict()))


# -- dead tracks and recapture ---------------------------------------------------------------------------------------


def test_a_removed_jaw_control_leaves_a_dead_track(d):
    app = d.app
    jaw = _keyed(d)
    assert app.clear_jaw_control(jaw)
    assert app.scene.animation.track(jaw_channel(jaw)) is not None  # kept (D7)
    assert app.jaw_open_key_state(jaw) == "dead"
    app.set_animation_frame(12)  # skipped, no error
    assert not app.key_jaw_open(jaw)
    d.tap(CTRL_Z)  # the control is back: live again
    assert app.jaw_open_key_state(jaw) in ("animated", "keyed")


def test_an_unknown_kind_is_dead_and_kept(d):
    app = d.app
    future = Channel("tail.wag", ("left",))  # a newer build's kind (gaze is known since §14)
    app.scene.animation = Animation().with_key(future, Key(1, 10))
    app.set_animation_frame(5)
    assert app.animation_key_state(future) == "dead"


def test_a_recapture_changes_every_keyed_frame(d):
    app = d.app
    jaw = _keyed(d)
    app.set_animation_frame(24)
    before = _surface(app)
    # recapture „offen“ at 30°: the keys stay (values on the control, AD-044 §8.3), the opening they mean changes
    app.set_jaw_value(jaw, 0)
    rig = app.scene.rig
    rb, _ = rest_frame(rig.bone(jaw))
    app._skeleton.set_pose({jaw: BonePose(rotation=lc.rodrigues((1.0, 0.0, 0.0), math.radians(30.0)))})
    assert app.capture_jaw_open(jaw), app.status_message
    app.set_animation_frame(23)
    app.set_animation_frame(24)
    assert app.jaw_value(jaw) == 70
    assert _surface(app) != before


# -- C1: the surface hold --------------------------------------------------------------------------------------------


def test_crossing_rest_while_playing_builds_no_new_render_mesh(d):
    app = d.app
    jaw = _jaw_setup(app)
    for frame, value in ((1, 0), (6, 60), (12, 0), (18, 60), (24, 0)):
        app.set_animation_frame(frame)
        app.set_jaw_value(jaw, value)
        app.key_jaw_open(jaw)
    app.set_animation_settings(end=24, loop=True)
    app.set_animation_frame(1)
    app.play_animation()
    app.update_viewport(1 / 24)  # the first frame builds the surfaces once
    app.update_viewport(0)
    first = _render_meshes(app)
    assert first
    rebuilt = 0
    for _ in range(60):  # 2.5 loops: several 0 % crossings
        before = _render_meshes(app)
        app.update_viewport(1 / 24)
        rebuilt += len(_render_meshes(app) - before)
    assert rebuilt == 0
    assert app.skin.provider.hold
    app.pause_animation()
    app.set_animation_frame(1)  # at rest, still held (scrub)
    assert app.jaw_value(jaw) == 0 and app.skin.provider.hold and not app._skeleton.posed()


def test_the_hold_ends_with_a_modelling_step_or_without_a_posing_track(d):
    app = d.app
    jaw = _keyed(d)
    app.set_animation_frame(1)
    assert app.skin.provider.hold
    app.delete_jaw_open_key(jaw)
    app.set_animation_frame(24)
    app.delete_jaw_open_key(jaw)  # no track left
    assert not app.skin.provider.hold
    app.set_animation_frame(1)
    assert not app.skin.provider.hold
    _keyed_again = app.key_jaw_open(jaw)
    assert _keyed_again
    app.set_animation_frame(2)
    assert app.skin.provider.hold
    app._animation.modelling_step()
    assert not app.skin.provider.hold
