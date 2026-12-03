"""AD-043 slice 2: lid controls through `Application` on `scenes/Gollum_Head_09_rigging_02.mirai.json` - assign / clear /
capture / „Rechts aus Links“ as one Undo step each with their refusals (§3.4 / §4.5 / §6), the sliders as view state
(no History, clamped, refused during an interaction), "posed" and the rest toggle (§5.1 / §5.2), the shown pose's order
(user pose -> gaze -> lids "add", §4.4), the capture's companion (review condition C: bake semantics, bit-exact), the
mirror's bit-exactness (`F·C·F`, twice = C), a lid bone's delete, and the saved values (`"view"."lids"`, §5.3: the
scene opens with the lids as saved). Headless."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401
from core.rig import LidControl
from mirai import eye_gaze
from mirai import lid_controls as lc
from mirai.skinning import BonePose, evaluate, skin_transforms
from tests.interaction_trace import CTRL_Y, CTRL_Z, HEIGHT, OVERLAYS, WIDTH, Driver
from tests.rig_support import E, POSE_MODE, POSE_TOGGLE

SCENE = Path(__file__).resolve().parents[1] / "scenes" / "Gollum_Head_09_rigging_02.mirai.json"
pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum rigging scene is not in this checkout")



def _mul(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


# Closures as two E strokes leave them (a product, so Rodrigues of their own axis and angle is not bit-identical to them:
# the capture's "picture unchanged" then depends on f = 1 using the stored matrix, §4.2).
C_UP = _mul(lc.rodrigues((1.0, 0.0, 0.0), math.radians(27.0)), lc.rodrigues((0.0, 0.0, 1.0), math.radians(4.0)))
C_LO = _mul(lc.rodrigues((-1.0, 0.0, 0.0), math.radians(8.0)), lc.rodrigues((0.0, 1.0, 0.0), math.radians(2.0)))


def _load(path=SCENE) -> Driver:
    d = Driver("cube")
    app = d.app
    app.load_scene("file", scene_path=path, **OVERLAYS)
    app.set_viewport_size(WIDTH, HEIGHT)
    app.update_viewport(0)
    return d


@pytest.fixture
def d() -> Driver:
    return _load()


def _ids(app) -> dict:
    return {b.name: b.id for b in app.scene.rig.bones}


def _bones(app):
    b = _ids(app)
    return (b["Bone_Auge_Links"], b["Bone_Upper_Lid_Left"], b["Bone_Lower_Lid_Left"],
            b["Bone_Auge_Rechts"], b["Bone_Upper_Lid_Right"], b["Bone_Lower_Lid_Right"])


def _head(app):
    return next(o for o in app.scene.objects.values() if o.name == "Gollum")


def _surface(app) -> dict:
    """The head's posed surface by the definition (`skinning.evaluate` of the shown pose)."""
    head = _head(app)
    return evaluate(head.mesh, None, app.scene.rig, app.skin.provider.pose)


def _assigned(d) -> tuple:
    app = d.app
    eye, up, lo, *_ = _bones(app)
    assert app.assign_lid_bones(eye, up, lo), app.status_message
    return eye, up, lo


def _closed_by_hand(d) -> tuple:
    """Left lids assigned and turned by hand (the user's channels: what E in pose mode writes)."""
    eye, up, lo = _assigned(d)
    d.app._skeleton.set_pose({up: BonePose(rotation=C_UP), lo: BonePose(rotation=C_LO)})
    return eye, up, lo


def _captured(d) -> tuple:
    eye, up, lo = _closed_by_hand(d)
    assert d.app.capture_lid_closed(eye), d.app.status_message
    return eye, up, lo


# -- assign / clear (§3.4) --------------------------------------------------------------------------------------------


def test_assign_is_one_undo_step_and_refuses_a_lid_off_the_eye_centre(d):
    app = d.app
    eye, up, lo, eye_r, up_r, _ = _bones(app)
    jaw = _ids(app)["Kiefer"]
    depth, rig = len(app.history), app.scene.rig
    assert not app.assign_lid_bones(eye, jaw, lo)
    assert lc.TEXT_HEAD_OFF in app.status_message and "'Kiefer'" in app.status_message
    assert not app.assign_lid_bones(eye, up_r, None)  # the right lid's head is at the right eye
    assert not app.assign_lid_bones(eye, 999, None)
    assert not app.assign_lid_bones(None, up, None)
    assert app.scene.rig is rig and len(app.history) == depth
    assert app.assign_lid_bones(eye, up, lo)
    assert len(app.history) == depth + 1
    assert app.scene.rig.lid_controls == (LidControl(eye, up, lo),)
    assert not app.assign_lid_bones(eye, up, lo) and "unverändert" in app.status_message
    assert len(app.history) == depth + 1
    # what the Core refuses comes back as a status line: a lid bone of another control, an eye as a lid
    assert app.assign_lid_bones(eye_r, up_r, None)
    assert not app.assign_lid_bones(eye_r, up, None)
    assert app.scene.rig.lid_control(eye_r) == LidControl(eye_r, up_r)
    d.tap(CTRL_Z)
    d.tap(CTRL_Z)
    assert app.scene.rig.lid_controls == ()
    d.tap(CTRL_Y)
    assert app.scene.rig.lid_controls == (LidControl(eye, up, lo),)


def test_reassign_keeps_captures_of_bones_that_stay(d):
    app = d.app
    eye, up, lo = _captured(d)
    closed = app.scene.rig.lid_control(eye)
    assert app.assign_lid_bones(eye, up, None)
    assert app.scene.rig.lid_control(eye) == LidControl(eye, up, None, closed.upper_closed, None)


def test_clear_removes_the_control_and_its_values(d):
    app = d.app
    eye, up, lo = _captured(d)
    assert app.lid_value((eye, "blink")) == 100
    depth = len(app.history)
    assert app.clear_lid_control(eye)
    assert len(app.history) == depth + 1 and app.scene.rig.lid_controls == ()
    assert app.lid_values.is_zero and not app.posed
    assert not app.clear_lid_control(eye) and "kein Lid" in app.status_message
    d.tap(CTRL_Z)
    assert app.scene.rig.lid_control(eye) is not None
    assert app.lid_values.is_zero  # a value goes with its control and does not come back (like a pose channel)


def test_setup_commands_are_refused_during_an_interaction(d):
    app = d.app
    eye, up, lo = _assigned(d)
    app._skeleton.current = up
    d.tap(POSE_MODE)
    d.key_down(E)
    d.nudge(20, 0)
    assert app.interaction_owner is not None
    depth, rig = len(app.history), app.scene.rig
    assert not app.set_lid_value(lc.BLINK, 50)
    assert not app.assign_lid_bones(eye, up, None)
    assert not app.capture_lid_closed(eye)
    assert not app.mirror_lid_control(eye)
    assert not app.clear_lid_control(eye)
    assert app.lid_capture_blocker(eye) is not None and app.lid_mirror_blocker(eye) is not None
    d.key_up(E.value)
    assert app.scene.rig is rig and len(app.history) == depth and app.lid_values.is_zero


# -- sliders, posed, the rest toggle (§4.1, §5.1, §5.2) ---------------------------------------------------------------


def test_slider_is_view_state_clamped_and_needs_a_control(d):
    app = d.app
    eye, up, lo = _assigned(d)
    eye_r = _bones(app)[3]
    depth = len(app.history)
    assert not app.set_lid_value((eye_r, "upper"), 50) and "kein Lid" in app.status_message
    assert not app.set_lid_value(("x", "blink"), 50)
    assert not app.set_lid_value(lc.BLINK, float("nan"))
    assert app.set_lid_value((eye, "upper"), 250)
    assert app.lid_value((eye, "upper")) == 100 and app.status_message == "Lider: Oberlid L 100 %"
    assert app.set_lid_value(lc.BLINK, -40.4, quiet=True)
    assert app.lid_value(lc.BLINK) == -40
    assert len(app.history) == depth
    assert not app.posed  # nothing captured: the sliders have nothing to drive


def test_lid_fraction_poses_and_locks_like_a_pose(d):
    app = d.app
    eye, up, lo = _captured(d)
    assert app.posed and app.edit_mesh_posed_and_bound
    assert app._skeleton.edit_blocker() is not None  # a lid-only pose locks bone edits too
    app.set_lid_value((eye, "blink"), 0)
    assert not app.posed and not app.edit_mesh_posed_and_bound
    assert app.set_lid_value((eye, "lower"), 1)
    assert app.posed and set(app.skin.provider.pose) == {lo}


def test_rest_toggle_takes_pose_and_lids_together(d):
    app = d.app
    eye, up, lo = _captured(d)
    jaw = _ids(app)["Kiefer"]
    app.set_lid_value(lc.BLINK, -30)
    app._skeleton.set_pose({jaw: BonePose(rotation=lc.rodrigues((1.0, 0.0, 0.0), 0.2))})
    values, pose = app.lid_values, dict(app.pose)
    d.tap(POSE_TOGGLE)
    assert not app.posed and app.lid_values.is_zero and app.pose == {} and app.skin.provider.pose == {}
    d.tap(POSE_TOGGLE)
    assert app.lid_values == values and app.pose == pose
    # a lid-only pose toggles too
    app._skeleton.set_pose({})
    d.tap(POSE_TOGGLE)
    assert app.lid_values.is_zero and not app.posed
    d.tap(POSE_TOGGLE)
    assert app.lid_values == values and app.posed


# -- the shown pose (§4.4) ------------------------------------------------------------------------------------------


def test_shown_pose_adds_the_slider_onto_the_manual_channel(d):
    app = d.app
    eye, up, lo = _captured(d)
    manual = BonePose(rotation=lc.rodrigues((0.0, 0.0, 1.0), 0.05))
    app._skeleton.set_pose({up: manual})
    app.set_lid_value((eye, "blink"), 40)
    shown = app.skin.provider.pose
    slider = lc.lid_rotation(app.scene.rig.lid_control(eye).upper_closed, 0.4)
    assert shown[up] == lc.compose(slider, manual)
    assert app.pose == {up: manual}  # the user's pose is never written
    app.set_lid_value((eye, "blink"), 0)
    assert app.skin.provider.pose == {up: manual}  # f = 0 shows the manual channel unchanged
    assert app.lid_state().manual == (up,)  # condition B's state


def test_gaze_drives_the_eye_bones_in_a_lid_only_pose(d):
    """§5.1: a non-zero lid fraction is a pose, so the gaze (E2) turns the eye bones - and the lids compose after."""
    app = d.app
    eye, up, lo = _captured(d)
    app.set_lid_value((eye, "blink"), 0)
    target = eye_gaze.pad_target(app._objects.gaze_frame(), 20.0, 10.0, 25.0)
    assert app.set_eye_gaze(mode="target", target=target)
    assert eye not in app.skin.provider.pose  # at rest the gaze turns the drawn eyes, not the bones
    app.set_lid_value(lc.BLINK, 50)
    shown = app.skin.provider.pose
    assert eye in shown and _bones(app)[3] in shown  # both eye bones gaze-driven
    closed = app.scene.rig.lid_control(eye)
    assert shown[up] == lc.compose(lc.lid_rotation(closed.upper_closed, 0.5), None)
    assert app.pose == {}


# -- capture (§4.5, condition C) ------------------------------------------------------------------------------------


def test_capture_keeps_the_picture_and_is_one_step(d):
    app = d.app
    eye, up, lo = _closed_by_hand(d)
    before_pose = dict(app.skin.provider.pose)
    before_surface = _surface(app)
    before_skin = skin_transforms(app.scene.rig, before_pose)
    depth = len(app.history)
    assert app.lid_capture_blocker(eye) is None
    assert app.capture_lid_closed(eye)
    assert len(app.history) == depth + 1
    control = app.scene.rig.lid_control(eye)
    assert control.upper_closed == C_UP and control.lower_closed == C_LO
    assert app.pose == {} and app.lid_value((eye, "blink")) == 100
    assert "Blinzeln L = 100 %" in app.status_message
    # the picture is unchanged, bit-exact: f = 1 shows the stored matrix
    assert app.skin.provider.pose == before_pose
    assert skin_transforms(app.scene.rig, app.skin.provider.pose) == before_skin
    assert _surface(app) == before_surface


def test_capture_refusals_through_the_app(d):
    app = d.app
    eye, up, lo = _assigned(d)
    eye_r = _bones(app)[3]
    assert not app.capture_lid_closed(eye_r) and "kein Lid" in app.status_message
    assert not app.capture_lid_closed(eye) and "in Ruhe" in app.status_message
    app._skeleton.set_pose({up: BonePose(rotation=C_UP, translation=(0.0, 0.0, 0.01))})
    assert not app.capture_lid_closed(eye) and lc.TEXT_ROTATE_ONLY in app.status_message
    app._skeleton.set_pose({up: BonePose(rotation=C_UP)})
    app.set_lid_value((eye, "lower"), 10)
    assert not app.capture_lid_closed(eye) and lc.TEXT_SLIDERS_NOT_ZERO in app.status_message
    assert app.lid_capture_blocker(eye) == lc.TEXT_SLIDERS_NOT_ZERO
    assert app.scene.rig.lid_control(eye) == LidControl(eye, up, lo)


def test_capture_undo_restores_capture_time_sliders_and_channels(d):
    """Review condition C: capture -> move the sliders -> Undo shows the capture-time sliders and manual channels (the
    picture before the capture), Redo the post-capture state - whatever the sliders showed - bit-exact."""
    app = d.app
    eye, up, lo, eye_r, *_ = _bones(app)
    assert app.assign_lid_bones(eye_r, _bones(app)[4], None)
    _assigned(d)
    app._skeleton.set_pose({up: BonePose(rotation=C_UP), lo: BonePose(rotation=C_LO)})
    app.set_lid_value((eye_r, "upper"), 35)  # another eye's slider: not the capture's business
    pre = (app.lid_values, dict(app.pose), dict(app.skin.provider.pose), _surface(app), app.scene.rig)
    assert app.capture_lid_closed(eye)
    post = (app.lid_values, dict(app.pose), dict(app.skin.provider.pose), _surface(app), app.scene.rig)
    assert post[0] == lc.LidValues(0, ((eye, 100, 0, 0), (eye_r, 0, 35, 0)))
    # move the sliders (view state, no History) and nudge a captured bone by hand
    app.set_lid_value((eye, "blink"), 40)
    app.set_lid_value((eye, "upper"), -15)
    app.set_lid_value(lc.BLINK, 20)
    app._skeleton.set_pose({up: BonePose(rotation=lc.rodrigues((0.0, 0.0, 1.0), 0.1))})
    d.tap(CTRL_Z)
    assert app.scene.rig is pre[4]
    assert app.lid_values == pre[0]
    assert app.pose == pre[1]
    assert app.skin.provider.pose == pre[2]
    assert _surface(app) == pre[3]
    app.set_lid_value(lc.BLINK, -60)  # moved again before Redo
    d.tap(CTRL_Y)
    assert app.scene.rig is post[4]
    assert app.lid_values == post[0] and app.pose == post[1]
    assert app.skin.provider.pose == post[2] and _surface(app) == post[3]
    assert post[2] == pre[2] and post[3] == pre[3]  # and the capture itself did not change the picture


# -- mirror (§6) ------------------------------------------------------------------------------------------------------


def test_mirror_right_from_left_is_bit_exact_and_twice_gives_c(d):
    app = d.app
    eye, up, lo, eye_r, up_r, lo_r = _bones(app)
    _captured(d)
    depth = len(app.history)
    assert app.lid_mirror_blocker(eye) is None
    assert app.mirror_lid_control(eye), app.status_message
    assert len(app.history) == depth + 1
    right = app.scene.rig.lid_control(eye_r)
    assert right == LidControl(eye_r, up_r, lo_r, lc.flip_x(C_UP), lc.flip_x(C_LO))
    # mirroring back gives the left closure exactly: nothing to do
    assert app.lid_mirror_blocker(eye_r) == "'Bone_Auge_Links' ist schon gespiegelt"
    assert not app.mirror_lid_control(eye_r) and len(app.history) == depth + 1
    rig = app.scene.rig
    for left_bone, right_bone, c in ((up, up_r, C_UP), (lo, lo_r, C_LO)):
        once = lc.mirror_closed(c, rig.bone(left_bone), rig.bone(right_bone), app._skeleton.mirror_plane())
        assert lc.mirror_closed(once, rig.bone(right_bone), rig.bone(left_bone), app._skeleton.mirror_plane()) == c
    # the right side blinks as the mirror image of the left one
    app.set_lid_value((eye, "blink"), 0)
    app.set_lid_value((eye_r, "blink"), 100)
    assert set(app.skin.provider.pose) == {up_r, lo_r}
    d.tap(CTRL_Z)
    assert app.scene.rig.lid_control(eye_r) is None and app.lid_value((eye_r, "blink")) == 0


def test_mirror_refuses_a_bone_without_a_partner(d):
    app = d.app
    neck = _ids(app)["Hals"]
    assert app.assign_lid_bones(neck)  # an eye-only control (valid; the panel picks the lids later)
    depth = len(app.history)
    assert not app.mirror_lid_control(neck)
    assert "Symmetrie-Ebene" in app.status_message and len(app.history) == depth
    eye = _bones(app)[0]
    assert not app.mirror_lid_control(eye) and "kein Lid" in app.status_message


# -- a lid bone's delete --------------------------------------------------------------------------------------------


def test_deleting_a_lid_bone_while_blinking_and_undo(d):
    app = d.app
    eye, up, lo = _captured(d)
    app.set_lid_value((eye, "blink"), 50)
    d.tap(POSE_TOGGLE)  # rest: deleting is fine in a pose too, but a rest edit is the common case
    d.tap(POSE_TOGGLE)
    rig = app.scene.rig
    assert app.delete_bone(up)
    assert app.scene.rig.lid_control(eye) == LidControl(eye, None, lo, None, rig.lid_control(eye).lower_closed)
    assert set(app.skin.provider.pose) == {lo}
    d.tap(CTRL_Z)
    assert app.scene.rig.lid_control(eye) == rig.lid_control(eye)
    assert set(app.skin.provider.pose) == {up, lo}


# -- saved values (§5.3) --------------------------------------------------------------------------------------------


def test_lid_values_are_saved_and_the_scene_opens_with_them(d, tmp_path):
    app = d.app
    eye, up, lo, eye_r, *_ = _bones(app)
    _captured(d)
    app.set_lid_value((eye, "blink"), 60)
    app.set_lid_value((eye, "lower"), -10)
    app.set_lid_value(lc.BLINK, 5)
    shown, surface = dict(app.skin.provider.pose), _surface(app)
    path = tmp_path / "lids.mirai.json"
    assert app.save_scene_file(path)
    raw = json.loads(path.read_text())
    assert raw["view"]["lids"] == {"blink": 5, "eyes": [[int(eye), 60, 0, -10]]}
    assert raw["version"] == 18 and raw["rig"]["lid_controls"][0]["eye"] == int(eye)
    loaded = _load(path).app
    assert loaded.lid_values == app.lid_values
    assert loaded.posed and loaded.pose == {}  # opens posed through the lids; the manual pose is not saved
    assert loaded.skin.provider.pose == shown
    assert _surface(loaded) == surface
    # an entry for an eye bone without a control is left out; a malformed section is skipped
    raw["view"]["lids"] = {"blink": 0, "eyes": [[int(eye_r), 100, 0, 0], [int(eye), 20, 0, 0]]}
    path.write_text(json.dumps(raw))
    assert _load(path).app.lid_values == lc.LidValues(0, ((eye, 20, 0, 0),))
    raw["view"]["lids"] = {"blink": "x"}
    path.write_text(json.dumps(raw))
    reloaded = _load(path).app
    assert reloaded.lid_values.is_zero and "lids" in reloaded.status_message
