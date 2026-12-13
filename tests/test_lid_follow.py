"""AD-048 slice 3 (§14 row 3, §23): the lids follow the gaze up / down, through `Application` on
`scenes/Gollum_Head_09_rigging_02.mirai.json` (both eyes linked to their eye bones; the left lids assigned and captured
as in `test_application_lids`). Headless.

Pinned here: follow 0 is the shown pose of before, bit-exact (no channel, the same lid frame, no gate); a look up / down
turns each lid about its head (= the eye bone's head, AD-043 §3.4) by `k·height` about the eye's horizontal axis, with
`k` = up / down and the height the eye bone shows (an independent oracle from the drawn eye); the order
`L_slider ∘ L_follow ∘ L_user`; the fade `1 − max(f, 0)` - at `Blinzeln` 100 % both lids are exactly at their captured
closed pose whatever the gaze (no crossing), a wider-open lid follows fully; the shading's lid frame turns with the upper
lid's follow as composed (§11, E9); a following lid makes a „Fester Punkt“ gaze a pose (E6), camera / mouse never on
their own; the panel's „folgt hoch / runter“ previews while dragged and commits one Undo step per release; re-assigning
keeps the follow, „Rechts aus Links“ copies it (§19.5 R4); save / reload (format 23); and the mutation check: without
the fade the blink test fails."""

from __future__ import annotations

import json
import math

import pytest

import tests._bootstrap  # noqa: F401
from core.rig import NO_FOLLOW, rest_frame
from gui import bone_model as bm
from gui import eye_model as em
from mirai import bone_links, eye_gaze
from mirai import lid_controls as lc
from mirai.skinning import BonePose
from tests.interaction_trace import key
from tests.test_application_lids import SCENE, _bones, _captured, _load
from tests.test_gaze_correctives import REST_TOGGLE, _oracle, _pad, _refused

pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum rigging scene is not in this checkout")

EXACT = 1e-12
UPPER = (0.5, 0.9)  # (up, down)
LOWER = (0.2, 0.4)


@pytest.fixture
def d():
    return _load()


def _setup(d, upper=UPPER, lower=LOWER) -> tuple:
    """The left lids captured (Blinzeln L back at 0) and following; returns (eye, up, lo)."""
    app = d.app
    eye, up, lo = _captured(d)
    assert app.set_lid_value((eye, "blink"), 0)
    if upper != NO_FOLLOW:
        assert app.set_lid_follow(eye, "upper", upper), app.status_message
    if lower != NO_FOLLOW:
        assert app.set_lid_follow(eye, "lower", lower), app.status_message
    return eye, up, lo


def _eye_obj(app, eye):
    return bone_links.gaze_bones(app.scene.rig, app._objects.gaze_eyes())[eye]


def _axis_angle_deg(m):
    axis, angle = lc.axis_angle(m)
    return axis, math.degrees(angle)


def _mat(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def _t(a):
    return tuple(tuple(a[j][i] for j in range(3)) for i in range(3))


def _apply(m, v):
    return tuple(sum(m[i][k] * v[k] for k in range(3)) for i in range(3))


def _col(m, j):
    return tuple(m[i][j] for i in range(3))


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _follow_of_shown(app, lid) -> float:
    """The lid's follow channel in degrees (0 when it has none)."""
    channel = app._objects.lid_follow.get(lid)
    return 0.0 if channel is None else lc.angle_degrees(channel)


# -- follow 0 = today ------------------------------------------------------------------------------------------------


def test_follow_zero_is_the_shown_pose_of_before_bit_exact(d, monkeypatch):
    app = d.app
    eye, up, lo = _setup(d, NO_FOLLOW, NO_FOLLOW)
    obj = _eye_obj(app, eye)
    _pad(app, 10.0, -30.0)
    assert not app.posed and app.skin.provider.pose == {}  # no follower: the pad is no pose (as today)
    assert app.set_lid_value(lc.BLINK, 40)  # a pose from the lids: the gaze drives the eye bones
    pose = dict(app.skin.provider.pose)
    frame = app._objects.lid_transform(obj)
    assert app._objects.lid_follow == {} and app._objects.gaze_angles
    # the same pose without the follow step at all
    monkeypatch.setattr(lc, "follow_channels", lambda *args: {})
    app._skeleton.show_pose()
    assert app.skin.provider.pose == pose
    assert app._objects.lid_transform(obj) == frame
    assert frame == bone_links.head_carried(obj, app.scene.rig, app._objects.shown_transforms())


# -- the channel: k·height about the eye's horizontal axis, about the lid bone's head ---------------------------------


@pytest.mark.parametrize("yaw,pitch", [(10.0, -30.0), (-25.0, -12.0), (0.0, 20.0), (30.0, 34.0)])
def test_a_look_up_or_down_turns_each_lid_by_k_height_about_the_eye_centre(d, yaw, pitch):
    app = d.app
    eye, up, lo = _setup(d)
    _pad(app, yaw, pitch)
    assert app.posed and app.gaze_posed  # a following lid makes „Fester Punkt“ a pose (E6)
    height = _oracle(app)[eye][1]  # the height the eye bone shows, read from the drawn eye
    assert (height > 0) == (pitch > 0)
    obj = _eye_obj(app, eye)
    f = eye_gaze.rest_forward(obj)
    u = _col(obj.transform.rotation, 1)
    rig = app.scene.rig
    transforms = app._objects.shown_transforms()
    for lid, (k_up, k_down) in ((up, UPPER), (lo, LOWER)):
        k = k_up if height > 0 else k_down
        m, t = transforms[lid]  # the lid bone's world skin transform (its parent, the head, is at rest)
        head = rig.bone(lid).head
        assert max(abs(x - y) for x, y in zip(_apply(m, head), (h - c for h, c in zip(head, t)))) <= EXACT
        assert max(abs(x - y) for x, y in zip(rig.bone(lid).head, rig.bone(eye).head)) == 0.0  # the eye bone's head
        axis, angle = _axis_angle_deg(m)
        assert abs(angle - abs(k * height)) <= 1e-9
        # about the eye's horizontal axis: the eye's rest forward is lifted by exactly k·height
        lifted = _apply(m, f)
        assert abs(math.degrees(math.asin(_dot(lifted, u))) - k * height) <= 1e-9
        assert abs(_dot(axis, f)) <= 1e-9 and abs(_dot(axis, u)) <= 1e-9
    # the other eye has no lid control: its lid bones stay at rest
    *_, up_r, lo_r = _bones(app)
    assert up_r not in app.skin.provider.pose and lo_r not in app.skin.provider.pose


def test_the_follow_composes_under_the_slider_and_over_the_hand_turn(d):
    app = d.app
    eye, up, lo = _setup(d)
    hand = BonePose(rotation=lc.rodrigues((0.0, 0.0, 1.0), math.radians(3.0)))
    app._skeleton.set_pose({up: hand})
    _pad(app, 5.0, -25.0)
    assert app.set_lid_value((eye, "upper"), 30)
    closed = app.scene.rig.lid_control(eye).upper_closed
    follow = app._objects.lid_follow[up]
    f_upper = app.lid_values.fractions(eye)[0]
    expected = lc.compose(lc.lid_rotation(closed, f_upper), lc.compose(follow, hand))
    assert app.skin.provider.pose[up] == expected  # L_slider ∘ L_follow ∘ L_user, bit-exact


# -- blink wins ----------------------------------------------------------------------------------------------------


def _blink_wins(app, eye, up, lo) -> None:
    """At Blinzeln 100 % both lids are exactly their captured closed pose, whatever the gaze."""
    control = app.scene.rig.lid_control(eye)
    assert app.set_lid_value(lc.BLINK, 100)
    for pitch in (-35.0, -10.0, 25.0):
        _pad(app, 15.0, pitch)
        assert app._objects.gaze_angles[eye][1] != 0.0
        pose = app.skin.provider.pose
        assert pose[up] == BonePose(rotation=control.upper_closed)
        assert pose[lo] == BonePose(rotation=control.lower_closed)


def test_blink_at_100_is_exactly_the_closed_pose_during_a_down_look(d):
    app = d.app
    eye, up, lo = _setup(d, (0.5, 1.0), (0.3, 0.5))
    _pad(app, 0.0, -35.0)
    assert _follow_of_shown(app, up) > 20.0
    _blink_wins(app, eye, up, lo)
    transforms = app._objects.shown_transforms()
    closed_up, closed_lo = transforms[up], transforms[lo]
    _pad(app, -30.0, 30.0)
    assert app._objects.shown_transforms()[up] == closed_up and app._objects.shown_transforms()[lo] == closed_lo
    # the shading's frame is back at the head-carried placement (the follow is faded out)
    obj = _eye_obj(app, eye)
    assert app._objects.lid_transform(obj) == bone_links.head_carried(obj, app.scene.rig, app._objects.shown_transforms())


@pytest.mark.parametrize("blink", [0, 25, 50, 75, 90, 100, -50])
def test_the_follow_fades_with_the_lid_fraction(d, blink):
    app = d.app
    eye, up, lo = _setup(d)
    _pad(app, 0.0, -30.0)
    assert app.set_lid_value(lc.BLINK, blink)
    height = app._objects.gaze_angles[eye][1]
    f = blink / 100.0
    for lid, (_, k_down) in ((up, UPPER), (lo, LOWER)):
        assert abs(_follow_of_shown(app, lid) - abs(k_down * height) * (1.0 - max(f, 0.0))) <= 1e-9
    assert (up in app._objects.lid_follow) == (blink != 100)


# -- the lid frame of the shading (§11, E9) -----------------------------------------------------------------------------


def test_the_lid_frame_turns_with_the_upper_lid_follow_as_composed(d):
    app = d.app
    eye, up, lo = _setup(d)
    obj = _eye_obj(app, eye)
    _pad(app, -10.0, -28.0)
    assert app.set_lid_value(lc.BLINK, 40)
    rig = app.scene.rig
    carried = bone_links.head_carried(obj, rig, app._objects.shown_transforms())
    frame = app._objects.lid_transform(obj)
    turn = _mat(frame.rotation, _t(carried.rotation))
    axis, angle = _axis_angle_deg(turn)
    height = app._objects.gaze_angles[eye][1]
    assert abs(angle - abs(UPPER[1] * height) * 0.6) <= 1e-9  # the upper lid's follow after the fade of Blinzeln 40 %
    # the same turn as the upper lid bone's follow in the world
    r, _ = rest_frame(rig.bone(up))
    world = _mat(_mat(r, app._objects.lid_follow[up]), _t(r))
    assert max(abs(turn[i][j] - world[i][j]) for i in range(3) for j in range(3)) <= 1e-12
    # a lower-lid follow alone leaves the frame where it was
    d2 = _load()
    eye2, *_ = _setup(d2, NO_FOLLOW, LOWER)
    obj2 = _eye_obj(d2.app, eye2)
    _pad(d2.app, -10.0, -28.0)
    assert d2.app._objects.lid_follow
    assert d2.app._objects.lid_transform(obj2) == bone_links.head_carried(
        obj2, d2.app.scene.rig, d2.app._objects.shown_transforms())


# -- the gate (E6) --------------------------------------------------------------------------------------------------------


def test_a_following_lid_poses_a_target_gaze_and_6_parks_it_camera_and_mouse_never(d):
    app = d.app
    eye, up, lo = _setup(d)
    assert app.gaze_lid_followers() == 2 and app.gaze_followers() == 0
    st = em.state(app)
    assert st.followers_text == "2 Lider folgen dem Blick" and st.pose_text == "Fester Punkt = Pose (6 = Ruhe)"
    for mode in ("camera", "mouse"):
        assert app.set_eye_gaze(mode=mode)
        app.update_viewport(0)
        assert not app.posed and app._objects.lid_follow == {} and _refused(app) is None
    _pad(app, 0.0, -30.0)
    assert app.posed and _refused(app) == "Loop Insert: the mesh is posed (6 = rest pose) - Blick in Ruhe: 6"
    assert up in app.skin.provider.pose
    assert app.key_press(REST_TOGGLE)
    assert app.display.eye_gaze.mode == "rest" and not app.posed and app.skin.provider.pose == {}
    assert app.key_press(REST_TOGGLE)
    assert app.display.eye_gaze.mode == "target" and up in app.skin.provider.pose
    # in a pose from another source a camera gaze drives the follow per frame (F-9)
    assert app.set_lid_value(lc.BLINK, 30)
    assert app.set_eye_gaze(mode="camera")
    seen = set()
    for elevation in (-0.5, 0.4):
        app.camera.set_view(0.0, elevation)
        app.update_viewport(0)
        seen.add(round(app._objects.gaze_angles[eye][1], 6))
        assert up in app._objects.lid_follow
    assert len(seen) == 2


# -- the panel: preview while dragged, one Undo step per release -----------------------------------------------------------


def _row(app, eye):
    return next(r for r in bm.lid_panel_state(app).eyes if r.eye == eye)


def test_the_follow_sliders_preview_and_commit_one_undo_step_per_release(d):
    app = d.app
    eye, up, lo = _setup(d, NO_FOLLOW, NO_FOLLOW)
    _pad(app, 0.0, -30.0)
    assert not app.posed
    depth = len(app.history)
    for percent in (10, 40, 80):  # a drag: previews only
        assert bm.preview_lid_follow(app, _row(app, eye), "upper", 1, percent)
        assert len(app.history) == depth and app.posed  # the gate follows the preview live
        assert abs(_follow_of_shown(app, up) - 0.01 * percent * abs(app._objects.gaze_angles[eye][1])) <= 1e-9
    assert bm.follow_percent(_row(app, eye), "upper") == (0, 80)
    assert app.scene.rig.lid_control(eye).upper_follow == NO_FOLLOW
    assert bm.commit_lid_follow(app, _row(app, eye), "upper", 1, 80)  # the release
    assert len(app.history) == depth + 1 and app._skeleton.lid_follow_preview is None
    assert app.scene.rig.lid_control(eye).upper_follow == (0.0, 0.8)
    assert app.status_message == "Lid folgt dem Blick: Oberlid L folgt hoch 0 %, runter 80 % (Strg+Z nimmt es zurück)"
    # a release without a change is no step
    assert not bm.commit_lid_follow(app, _row(app, eye), "upper", 1, 80)
    assert len(app.history) == depth + 1
    # the other slider of the same lid keeps the first value
    assert bm.commit_lid_follow(app, _row(app, eye), "upper", 0, 50)
    assert app.scene.rig.lid_control(eye).upper_follow == (0.5, 0.8) and len(app.history) == depth + 2
    shown = dict(app.skin.provider.pose)
    assert app.key_press(key("z", "ctrl"))
    assert app.scene.rig.lid_control(eye).upper_follow == (0.0, 0.8)
    assert app.key_press(key("z", "ctrl"))
    assert app.scene.rig.lid_control(eye).upper_follow == NO_FOLLOW
    assert not app.posed and app.skin.provider.pose == {}  # the stale gate re-derives the pose (§21 R3)
    assert app.key_press(key("y", "ctrl")) and app.key_press(key("y", "ctrl"))
    assert app.skin.provider.pose == shown
    # a preview ended without a release shows the stored value again
    assert bm.preview_lid_follow(app, _row(app, eye), "lower", 1, 100)
    assert lo in app._objects.lid_follow
    assert app.preview_lid_follow(eye, "lower", None)
    assert lo not in app._objects.lid_follow and app.skin.provider.pose == shown


def test_follow_refusals(d):
    app = d.app
    eye, up, lo, eye_r, *_ = _bones(app)
    assert not app.set_lid_follow(eye, "upper", (0.5, 0.5)) and "kein Lid" in app.status_message
    assert app.assign_lid_bones(eye, up, None)
    depth = len(app.history)
    assert not app.set_lid_follow(eye, "lower", (0.5, 0.5))  # no lower lid bone (the Core's rule)
    assert not app.set_lid_follow(eye, "upper", (1.5, 0.0))
    assert not app.set_lid_follow(eye, "side", (0.5, 0.0))
    assert not app.preview_lid_follow(eye, "upper", (-0.1, 0.0))
    assert len(app.history) == depth and app.scene.rig.lid_control(eye).upper_follow == NO_FOLLOW


# -- assign and mirror keep the follow (§19.5 R4) --------------------------------------------------------------------------


def test_reassigning_keeps_the_follow_and_mirroring_copies_it(d):
    app = d.app
    eye, up, lo = _setup(d)
    *_, eye_r, up_r, lo_r = _bones(app)
    rig = app.scene.rig
    control = lc.assigned(rig, eye, up, lo)
    assert (control.upper_follow, control.lower_follow) == (UPPER, LOWER)
    assert lc.assigned(rig, eye, up, None).upper_follow == UPPER
    swapped = lc.assigned(rig, eye, None, lo)
    assert swapped.upper_follow == NO_FOLLOW and swapped.lower_follow == LOWER
    assert app.assign_lid_bones(eye, up, None)  # the lower lid goes: its follow with it
    assert app.scene.rig.lid_control(eye).upper_follow == UPPER
    assert app.scene.rig.lid_control(eye).lower_follow == NO_FOLLOW
    assert app.key_press(key("z", "ctrl"))
    assert app.mirror_lid_control(eye), app.status_message
    right = app.scene.rig.lid_control(eye_r)
    assert (right.upper, right.lower) == (up_r, lo_r)
    assert (right.upper_follow, right.lower_follow) == (UPPER, LOWER)
    # the right lids follow the right eye's own height, mirrored like the closures
    _pad(app, 0.0, -30.0)
    follow = app._objects.lid_follow
    h_l, h_r = app._objects.gaze_angles[eye][1], app._objects.gaze_angles[eye_r][1]
    assert abs(lc.angle_degrees(follow[up_r]) - abs(UPPER[1] * h_r)) <= 1e-9
    assert abs(h_l - h_r) <= 1e-9 and abs(lc.angle_degrees(follow[up]) - lc.angle_degrees(follow[up_r])) <= 1e-9


# -- save / reload ---------------------------------------------------------------------------------------------------------


def test_save_and_reload_keep_the_follow_and_the_picture(d, tmp_path):
    app = d.app
    eye, up, lo = _setup(d)
    _pad(app, -12.0, -26.0)
    assert app.set_lid_value(lc.BLINK, 20)
    pose = dict(app.skin.provider.pose)
    rig_controls = app.scene.rig.lid_controls
    path = tmp_path / "follow.mirai.json"
    assert app.save_scene_file(path)
    assert json.loads(path.read_text())["version"] == 23
    loaded = _load(path).app
    assert loaded.scene.rig.lid_controls == rig_controls
    assert loaded.lid_values == app.lid_values
    _pad(loaded, -12.0, -26.0)  # the gaze itself is view state, not saved
    assert loaded.skin.provider.pose == pose


# -- mutation check (§14 row 3) ---------------------------------------------------------------------------------------------


def test_mutation_without_the_fade_the_blink_no_longer_wins(d, monkeypatch):
    app = d.app
    eye, up, lo = _setup(d)
    original = lc.follow_angle
    monkeypatch.setattr(lc, "follow_angle", lambda follow, height, f: original(follow, height, -1.0))
    with pytest.raises(AssertionError):
        _blink_wins(app, eye, up, lo)
