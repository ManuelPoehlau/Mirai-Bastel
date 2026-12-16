"""AD-046 §14.3: lids, gaze and morph weights as animation channels through `Application` on
`scenes/Gollum_Head_09_rigging_02.mirai.json` (left lid control as `test_application_lids` sets it up, the scene's two
eyes, one morph target on the edit object, the C1 probe's jaw).

Pinned here: every kind keyed at two frames evaluates, and `set_animation_frame(f)` from a fresh app equals stepping
1 → f and random-order scrubbing (values, gaze angles, morph weight and the head's shown surface bit-exact); the kinds are
applied jaw → lids → morph → gaze, the gaze's two axes in one call; a key edit re-shows only its own curve (another
control's manual value stays until the next frame change, D2); a manual change of each control pauses playback (D2);
gaze keying is refused in mode „Ruhe“; a removed lid control, a deleted morph target and a deleted object leave dead
tracks (D7) and Undo makes them live again; save → reload keeps every track, remaps the morph track's object and opens
the same picture; a keyed weight through 0 % while playing builds no new surface `RenderMesh` (the morph stage's C1
hold, §15); the timeline poses the rig beside the open Weight Room, time standing during a stroke (AD-041 §4).
Headless."""

from __future__ import annotations

import random

import pytest

import tests._bootstrap  # noqa: F401
from core.selection import SelectionMode
from mirai import lid_controls as lc
from mirai.animation import channels as kinds
from tests.interaction_trace import CTRL_Z, HEIGHT, WIDTH, key
from tests.test_application_animation import SCENE, _jaw_setup, _load, _render_meshes

pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum rigging scene is not in this checkout")


def _lid_eye(app):
    names = {b.name: b.id for b in app.scene.rig.bones}
    eye = names["Bone_Auge_Links"]
    if app.scene.rig.lid_control(eye) is None:
        assert app.assign_lid_bones(eye, names["Bone_Upper_Lid_Left"], names["Bone_Lower_Lid_Left"])
    return eye


def _morph(app):
    lids = [row[0] for row in app.morph_target_rows() if row[1] == "Smile"]
    return lids[0] if lids else app.create_morph_target("Smile")


FRAMES = {1: (0, 0, 0.0, 0.0, 0, 0), 24: (60, -30, 20.0, -10.0, 80, 70)}


def _set(app, eye, lid, jaw, values):
    blink, upper, yaw, pitch, weight, opening = values
    app.set_lid_value(lc.BLINK, blink)
    app.set_lid_value((eye, "upper"), upper)
    app.set_eye_gaze_angles(yaw, pitch)
    app.set_morph_weight(weight, lid)
    app.set_jaw_value(jaw, opening)


def _all_keyed(d):
    app = d.app
    eye, lid, jaw = _lid_eye(app), _morph(app), _jaw_setup(app)
    for frame, values in FRAMES.items():
        assert app.set_animation_frame(frame)
        _set(app, eye, lid, jaw, values)
        for slot in (lc.BLINK, (eye, "upper")):
            assert app.key_property(app.lid_channel(slot)), app.status_message
        assert app.key_gaze(), app.status_message
        assert app.key_property(app.morph_channel(lid)), app.status_message
        assert app.key_jaw_open(jaw), app.status_message
    return eye, lid, jaw


@pytest.fixture
def d():
    return _load()


def _state(app, eye, lid, jaw):
    app.update_viewport(0)
    head = app.scene.edit_object
    surface = app.skin.provider.surface_mesh or app._morph.display.provider.surface_mesh
    points = None if surface is None else tuple(surface.vertex_position(v) for v in head.mesh.all_vertex_ids())
    return (app.lid_value(lc.BLINK), app.lid_value((eye, "upper")), app._animation.targets.gaze_angles(),
            app._morph.display.provider.weight(head.id, lid), app.jaw_value(jaw), points)


def test_every_kind_evaluates_and_scrubbing_is_deterministic(d):
    app = d.app
    eye, lid, jaw = _all_keyed(d)
    assert app.set_animation_frame(24)
    blink, upper, gaze, weight, opening, _ = _state(app, eye, lid, jaw)
    assert (blink, upper, weight, opening) == (60, -30, 80, 70)
    assert gaze == pytest.approx((20.0, -10.0))
    app.set_animation_frame(12)
    mid = _state(app, eye, lid, jaw)
    assert 0 < mid[0] < 60 and -30 < mid[1] < 0 and 0 < mid[3] < 80 and 0 < mid[4] < 70
    assert 0.0 < mid[2][0] < 20.0 and -10.0 < mid[2][1] < 0.0
    for state in ("keyed", "animated"):
        app.set_animation_frame(24 if state == "keyed" else 12)
        assert app.gaze_key_state() == state
        assert app.animation_key_state(app.lid_channel(lc.BLINK)) == state
        assert app.animation_key_state(app.morph_channel(lid)) == state
    targets = (5, 17, 9)
    stepped = {}
    app.set_animation_frame(1)
    for f in range(2, 18):
        app.step_animation(1)
        if f in targets:
            stepped[f] = _state(app, eye, lid, jaw)
    order = list(range(1, 25))
    random.Random(7).shuffle(order)
    for f in order:
        app.set_animation_frame(f)
    for f in targets:
        app.set_animation_frame(f)
        assert _state(app, eye, lid, jaw) == stepped[f]
    # a fresh app with the same keys
    fresh = _load()
    fapp = fresh.app
    _lid_eye(fapp)
    flid = _morph(fapp)
    _jaw_setup(fapp)
    fapp.scene.animation = app.scene.animation
    for f in targets:
        fapp.set_animation_frame(f)
        assert _state(fapp, eye, flid, jaw) == stepped[f]


def test_kinds_apply_in_order_and_the_gaze_in_one_call(d, monkeypatch):
    app = d.app
    _all_keyed(d)
    calls = []
    for name, kind in kinds.KINDS.items():
        original = kind.apply_all
        monkeypatch.setattr(kind, "apply_all",
                            lambda items, targets, _n=name, _o=original: calls.append((_n, len(items))) or _o(items, targets))
    app.set_animation_frame(12)
    assert calls == [("jaw.open", 1), ("lid", 2), ("morph", 1), ("gaze", 2)]


def test_a_key_edit_leaves_other_manual_values_until_the_next_frame(d):
    app = d.app
    eye, lid, jaw = _all_keyed(d)
    app.set_animation_frame(24)
    app.set_lid_value(lc.BLINK, 10)  # manual, not keyed
    app.set_morph_weight(40, lid)
    assert app.key_property(app.morph_channel(lid))  # keys the weight only
    assert app.lid_value(lc.BLINK) == 10 and app.animation_key_state(app.lid_channel(lc.BLINK)) == "modified"
    app.set_animation_frame(23)
    app.set_animation_frame(24)
    assert app.lid_value(lc.BLINK) == 60  # the next frame change re-evaluates (D2)
    assert app._morph.display.provider.weight(app.scene.edit_object.id, lid) == 40


def test_the_timeline_poses_the_rig_beside_the_weight_room(d):
    """Manu 2026-12-16: the jaw's deformation is checked while its weights are painted - scrubbing and playing in the
    open Weight Room show the same picture as outside it; during a stroke time stands (its surface is frozen at the
    press) and the jaw stays, after the release playback goes on."""
    app = d.app
    eye, lid, jaw = _all_keyed(d)
    shown = {}
    for f in (12, 24, 1):
        app.set_animation_frame(f)
        shown[f] = _state(app, eye, lid, jaw)
    assert app.open_weight_room(), app.status_message
    assert app.interaction_owner == "weight"
    for f in (24, 12, 1):
        assert app.set_animation_frame(f)
        assert _state(app, eye, lid, jaw) == shown[f]
    assert app.play_animation()
    app.update_viewport(0.5)  # 12 frames at 24 FPS
    assert app.animation_frame == 13 and 0 < app.jaw_value(jaw) < 70
    d.motion(WIDTH / 2, HEIGHT / 2)
    d.press()
    d.motion(WIDTH / 2 + 4, HEIGHT / 2)
    assert app.weight_stroking
    opening = app.jaw_value(jaw)
    app.update_viewport(0.25)
    assert app.animation_frame == 13 and app.jaw_value(jaw) == opening and app.animation_playing
    d.release()
    assert not app.weight_stroking, app.status_message
    assert app.animation_playing, app.status_message
    app.update_viewport(0.25)
    assert app.animation_frame == 19 and app.jaw_value(jaw) > opening
    app.pause_animation()
    d.motion(WIDTH / 2, HEIGHT / 2)
    d.press()
    d.motion(WIDTH / 2 + 4, HEIGHT / 2)
    assert not app.set_jaw_value(jaw, 0) and "Strich" in app.status_message  # the slider beside the room, not mid-stroke
    d.release()
    assert app.set_jaw_value(jaw, 0) and app.jaw_value(jaw) == 0


@pytest.mark.parametrize("control", ["lid", "gaze", "morph"])
def test_a_manual_change_pauses_playback(d, control):
    app = d.app
    eye, lid, _ = _all_keyed(d)
    app.set_animation_frame(1)
    assert app.play_animation()
    app.update_viewport(0.1)
    if control == "lid":
        app.set_lid_value((eye, "upper"), 50)
    elif control == "gaze":
        app.set_eye_gaze_angles(-5.0, 5.0)
    else:
        app.set_morph_weight(150, lid)
    assert not app.animation_playing  # paused (the setter's own status line follows the pause's)


def test_gaze_keying_is_refused_at_rest(d):
    app = d.app
    assert app.display.eye_gaze.mode == "rest"
    depth = len(app.history._undo_stack)
    assert not app.key_gaze()
    assert "Blick erst aufs Pad setzen" in app.status_message
    assert app.scene.animation is None and len(app.history._undo_stack) == depth
    assert app.set_eye_gaze_angles(3.0, 4.0) and app.key_gaze()
    assert len(app.history._undo_stack) == depth + 1  # both tracks in one step
    yaw, pitch = app.gaze_channels()
    assert app.scene.animation.track(yaw) and app.scene.animation.track(pitch)
    app.set_eye_gaze(mode="rest")
    assert app.gaze_key_state() == "modified"
    app.set_animation_frame(2)
    assert app.display.eye_gaze.mode == "target"  # evaluating a live gaze track: mode „Ziel“
    assert app._animation.targets.gaze_angles() == pytest.approx((3.0, 4.0))


def test_removed_controls_leave_dead_tracks_and_undo_revives_them(d):
    app = d.app
    eye, lid, _ = _all_keyed(d)
    upper, morph = app.lid_channel((eye, "upper")), app.morph_channel(lid)
    assert app.clear_lid_control(eye)
    assert app.animation_key_state(upper) == "dead"
    assert app.animation_key_state(app.lid_channel(lc.BLINK)) == "dead"  # no lid control left in the rig
    labels = {channel: label for channel, label, live, _ in app.animation_tracks() if not live}
    assert labels[upper] == "Oberlid L (Lid fehlt)"
    app.set_animation_frame(5)  # dead tracks are skipped
    assert app.scene.animation.track(upper) is not None
    d.tap(CTRL_Z)
    assert app.scene.rig.lid_control(eye) is not None
    assert app.animation_key_state(upper) != "dead"
    assert app.delete_morph_target(lid)
    assert app.animation_key_state(morph) == "dead"
    d.tap(CTRL_Z)
    assert app.animation_key_state(morph) != "dead"


def test_a_deleted_object_leaves_a_dead_morph_track(d):
    app = d.app
    _, lid, _ = _all_keyed(d)
    morph = app.morph_channel(lid)
    head = app.scene.edit_object
    d.tap(key("4"))
    assert app.selection.mode is SelectionMode.OBJECT
    assert app.select_objects([head.id])
    assert app._objects.delete_selected(), app.status_message
    assert head.id not in app.scene.objects
    assert app.animation_key_state(morph) == "dead"
    app.set_animation_frame(7)  # skipped, kept
    assert app.scene.animation.track(morph) is not None
    d.tap(CTRL_Z)
    assert head.id in app.scene.objects and app.animation_key_state(morph) != "dead"


def test_save_and_reload_remaps_the_morph_object(d, tmp_path):
    app = d.app
    eye, lid, jaw = _all_keyed(d)
    app.set_animation_frame(12)
    before = _state(app, eye, lid, jaw)
    path = tmp_path / "kinds.mirai.json"
    assert app.save_scene_file(path)
    loaded = _load(path).app
    assert loaded.animation_frame == 12
    rows = loaded.animation_tracks()
    assert [c.kind for c, *_ in rows] == ["lid", "lid", "gaze", "gaze", "morph", "jaw.open"]
    assert all(live for _, _, live, _ in rows)
    channel = next(c for c, *_ in rows if c.kind == "morph")
    assert channel.object == loaded.scene.edit_object.id
    after = _state(loaded, eye, lid, jaw)
    assert after[:5] == before[:5] and after[2] == before[2]
    assert after[5] == before[5]


def test_a_keyed_weight_through_rest_builds_no_new_render_mesh(d):
    app = d.app
    lid = _morph(app)
    channel = app.morph_channel(lid)
    for frame, weight in ((1, 0), (6, 60), (12, 0), (18, 60), (24, 0)):
        app.set_animation_frame(frame)
        app.set_morph_weight(weight, lid)
        assert app.key_property(channel)
    app.set_animation_settings(end=24, loop=True)
    app.set_animation_frame(1)
    assert app._morph.display.provider.held == {app.scene.edit_object.id}
    app.play_animation()
    app.update_viewport(1 / 24)
    app.update_viewport(0)
    assert _render_meshes(app)
    rebuilt = 0
    for _ in range(60):
        before = _render_meshes(app)
        app.update_viewport(1 / 24)
        rebuilt += len(_render_meshes(app) - before)
    assert rebuilt == 0
    app.pause_animation()
    app.delete_animation_track(channel)  # no animated weight left: the hold ends
    assert not app._morph.display.provider.held and not app._animation.held
