"""AD-044 slice 2: jaw controls through `Application` on `scenes/Gollum_Head_09_rigging_02.mirai.json` - assign / clear /
curve / capture („Offen übernehmen“) as one Undo step each with their refusals (§4.5), „Öffnen“ as view state (no
History, clamped 0…100, refused during an interaction), "posed" and the rest toggle (§5), the shown pose (user -> gaze ->
lids -> jaw "add", §4.4) and pivot invariance in the app, the capture's companion (bake semantics, AD-043 condition C),
the symmetrization at capture (§6) with exact mirror images on the shown surface, the curve preview, the rest edit of the
jaw bone carried in world space in one Undo step (§4.3), a jaw bone's delete, the saved values (`"view"."jaw"`), and a
`W` drag on an open jaw following the mouse (§17 point 4). Headless."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401
from core.rig import JawControl, LidControl, rest_frame
from mirai import jaw_controls as jc
from mirai import lid_controls as lc
from mirai.skinning import BonePose, evaluate, placement_of, skin_transforms
from mirai.symmetry import vertex_correspondence
from tests.interaction_trace import CTRL_Y, CTRL_Z, HEIGHT, OVERLAYS, WIDTH, Driver
from tests.rig_support import E, POSE_MODE, POSE_TOGGLE, W

SCENE = Path(__file__).resolve().parents[1] / "scenes" / "Gollum_Head_09_rigging_02.mirai.json"
pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum rigging scene is not in this checkout")


def _mul(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def _t(a):
    return tuple(tuple(a[j][i] for j in range(3)) for i in range(3))


def _app(m, v):
    return tuple(sum(m[i][k] * v[k] for k in range(3)) for i in range(3))


def _close(a, b, tol):
    return all(abs(a[i][j] - b[i][j]) <= tol for i in range(3) for j in range(3))


def _vclose(a, b, tol):
    return all(abs(a[i] - b[i]) <= tol for i in range(3))


def _x_turn(degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return ((1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c))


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


def _jaw(app):
    return _ids(app)["Kiefer"]


def _local_slide(app, world):
    """A slide given in world terms (forward = +Z, down = −Y) in the jaw's rest frame."""
    rb, _ = rest_frame(app.scene.rig.bone(_jaw(app)))
    return _app(_t(rb), world)


#: An opening as E (about X) and W (forward-down, on the plane) leave it: symmetric by construction.
OPEN = _x_turn(23.0)
SLIDE_WORLD = (0.0, -0.012, 0.03)


def _assigned(d):
    app = d.app
    jaw = _jaw(app)
    assert app.assign_jaw_bone(jaw), app.status_message
    return jaw


def _opened_by_hand(d, rotation=OPEN, slide_world=SLIDE_WORLD):
    jaw = _assigned(d)
    d.app._skeleton.set_pose({jaw: BonePose(rotation=rotation, translation=_local_slide(d.app, slide_world))})
    return jaw


def _captured(d):
    jaw = _opened_by_hand(d)
    assert d.app.capture_jaw_open(jaw), d.app.status_message
    return jaw


def _edit_surface(app) -> dict:
    """The edit object's shown surface by the definition (`skinning.evaluate` of the shown pose, mesh space)."""
    edit = app.scene.edit_object
    return evaluate(edit.mesh, None, app.scene.rig, app.skin.provider.pose, placement_of(edit))


def _shown_head(app, bone):
    m, c = skin_transforms(app.scene.rig, app.skin.provider.pose)[bone]
    h = app.scene.rig.bone(bone).head
    return tuple(sum(m[i][k] * h[k] for k in range(3)) + c[i] for i in range(3))


# -- assign / clear ---------------------------------------------------------------------------------------------------


def test_assign_is_one_undo_step_with_refusals(d):
    app = d.app
    ids = _ids(app)
    jaw, eye, up = ids["Kiefer"], ids["Bone_Auge_Links"], ids["Bone_Upper_Lid_Left"]
    depth, rig = len(app.history), app.scene.rig
    assert not app.assign_jaw_bone(eye) and jc.TEXT_EYE_BONE in app.status_message  # `Auge_Links` links to it
    assert not app.assign_jaw_bone(999) and not app.assign_jaw_bone(None)
    assert app.assign_lid_bones(eye, up, None)
    depth += 1
    assert not app.assign_jaw_bone(up)  # the Core's rule: a lid bone cannot be the jaw
    assert "Kiefer einrichten" in app.status_message
    assert app.scene.rig.jaw_controls == () and len(app.history) == depth
    assert app.assign_jaw_bone(jaw)
    assert len(app.history) == depth + 1 and app.scene.rig.jaw_controls == (JawControl(jaw),)
    assert not app.assign_jaw_bone(jaw) and "unverändert" in app.status_message and len(app.history) == depth + 1
    d.tap(CTRL_Z)
    assert app.scene.rig.jaw_controls == () and app.scene.rig.lid_controls == (LidControl(eye, up),)
    d.tap(CTRL_Y)
    assert app.scene.rig.jaw_controls == (JawControl(jaw),)
    assert rig.jaw_controls == ()


def test_clear_removes_the_control_and_its_value(d):
    app = d.app
    jaw = _captured(d)
    assert app.jaw_value(jaw) == 100 and app.posed
    depth = len(app.history)
    assert app.clear_jaw_control(jaw)
    assert len(app.history) == depth + 1 and app.scene.rig.jaw_controls == ()
    assert app.jaw_values.is_zero and not app.posed
    assert not app.clear_jaw_control(jaw) and jc.TEXT_NO_CONTROL in app.status_message
    d.tap(CTRL_Z)
    assert app.scene.rig.jaw_control(jaw).open_rotation is not None
    assert app.jaw_values.is_zero  # a value goes with its control and does not come back (like a lid value)


def test_setup_commands_are_refused_during_an_interaction(d):
    app = d.app
    jaw = _captured(d)
    app.set_jaw_value(jaw, 0)
    app._skeleton.current = jaw
    d.tap(POSE_MODE)
    d.key_down(E)
    d.nudge(20, 0)
    assert app.interaction_owner is not None
    depth, rig = len(app.history), app.scene.rig
    assert not app.set_jaw_value(jaw, 50)
    assert not app.capture_jaw_open(jaw)
    assert not app.set_jaw_curve(jaw, 0.2)
    assert not app.clear_jaw_control(jaw)
    assert not app.assign_jaw_bone(_ids(app)["Hals"])
    assert app.jaw_capture_blocker(jaw) is not None
    d.key_up(E.value)
    assert app.scene.rig is rig and len(app.history) == depth and app.jaw_values.is_zero


# -- „Öffnen“, posed, the rest toggle (§4.1, §5) -----------------------------------------------------------------------


def test_value_is_view_state_clamped_and_needs_a_control(d):
    app = d.app
    jaw = _assigned(d)
    neck = _ids(app)["Hals"]
    depth = len(app.history)
    assert not app.set_jaw_value(neck, 50) and jc.TEXT_NO_CONTROL in app.status_message
    assert not app.set_jaw_value(jaw, float("nan")) and not app.set_jaw_value(jaw, True)
    assert app.set_jaw_value(jaw, 250)
    assert app.jaw_value(jaw) == 100 and app.status_message == "Kiefer: Öffnen 'Kiefer' 100 %"
    assert app.set_jaw_value(jaw, -40, quiet=True) and app.jaw_value(jaw) == 0  # J4: nothing negative
    assert app.set_jaw_value(jaw, 33.4, quiet=True) and app.jaw_value(jaw) == 33
    assert len(app.history) == depth
    assert not app.posed  # nothing captured: the slider has nothing to drive


def test_open_jaw_poses_and_locks_like_a_pose(d):
    app = d.app
    jaw = _captured(d)
    assert app.posed and app.edit_mesh_posed_and_bound
    assert app._skeleton.edit_blocker() is not None  # a jaw-only pose locks bone edits too
    app.set_jaw_value(jaw, 0)
    assert not app.posed and not app.edit_mesh_posed_and_bound
    assert app.set_jaw_value(jaw, 1)
    assert app.posed and set(app.skin.provider.pose) == {jaw}
    assert app.jaw_state().posed


def test_rest_toggle_takes_pose_lids_and_jaw_together(d):
    app = d.app
    ids = _ids(app)
    eye, up = ids["Bone_Auge_Links"], ids["Bone_Upper_Lid_Left"]
    jaw = _captured(d)
    app.set_jaw_value(jaw, 45)
    assert app.assign_lid_bones(eye, up, None)
    app._skeleton.set_pose({up: BonePose(rotation=lc.rodrigues((1.0, 0.0, 0.0), 0.3))})
    assert app.capture_lid_closed(eye)
    app.set_lid_value((eye, "blink"), 60)
    app._skeleton.set_pose({ids["Hals"]: BonePose(rotation=_x_turn(2.0))})
    jaws, lids, pose = app.jaw_values, app.lid_values, dict(app.pose)
    d.tap(POSE_TOGGLE)
    assert not app.posed and app.jaw_values.is_zero and app.lid_values.is_zero and app.skin.provider.pose == {}
    d.tap(POSE_TOGGLE)
    assert app.jaw_values == jaws and app.lid_values == lids and app.pose == pose
    # a jaw-only pose toggles too
    app._skeleton.set_pose({})
    app.set_lid_value((eye, "blink"), 0)
    d.tap(POSE_TOGGLE)
    assert app.jaw_values.is_zero and not app.posed
    d.tap(POSE_TOGGLE)
    assert app.jaw_values == jaws and app.posed


# -- the shown pose (§4.4) and pivot invariance ------------------------------------------------------------------------


def test_shown_pose_adds_the_jaw_onto_the_manual_channel_after_the_lids(d):
    app = d.app
    ids = _ids(app)
    jaw = _captured(d)
    eye, up = ids["Bone_Auge_Links"], ids["Bone_Upper_Lid_Left"]
    assert app.assign_lid_bones(eye, up, None)
    app._skeleton.set_pose({up: BonePose(rotation=lc.rodrigues((1.0, 0.0, 0.0), 0.3))})
    assert app.capture_lid_closed(eye)
    manual = BonePose(rotation=lc.rodrigues((0.0, 1.0, 0.0), 0.04), translation=(0.001, 0.0, 0.002))
    app._skeleton.set_pose({jaw: manual})
    app.set_jaw_value(jaw, 40)
    shown = app.skin.provider.pose
    channel = jc.jaw_channel(app.scene.rig.jaw_control(jaw), 0.4)
    rt = _app(channel.rotation, manual.translation)  # "add": R_j·R_u, R_j·t_u + t_j
    assert shown[jaw] == BonePose(rotation=_mul(channel.rotation, manual.rotation),
                                  translation=tuple(a + b for a, b in zip(rt, channel.translation)))
    assert shown[up] == lc.compose(app.scene.rig.lid_control(eye).upper_closed, None)  # the lids as before
    assert app.pose == {jaw: manual}  # the user's pose is never written
    app.set_jaw_value(jaw, 0)
    assert app.skin.provider.pose[jaw] == manual  # f = 0 shows the manual channel unchanged
    assert app.jaw_state().manual == (jaw,)  # condition B's state


def test_the_shown_head_slides_along_the_rest_frame_for_every_curve(d):
    app = d.app
    jaw = _captured(d)
    rb, h = rest_frame(app.scene.rig.bone(jaw))
    t1 = app.scene.rig.jaw_control(jaw).open_translation
    for k in (0.0, 0.5, 1.0):
        assert app.set_jaw_curve(jaw, k) or app.scene.rig.jaw_control(jaw).curve == k
        for percent in (10, 50, 90, 100):
            app.set_jaw_value(jaw, percent)
            f = percent / 100.0
            g = 1.0 if percent == 100 else f * ((1.0 - k) + k * f)  # g_k (§4.2), written out
            expected = tuple(h[i] + _app(rb, tuple(g * c for c in t1))[i] for i in range(3))
            assert _vclose(_shown_head(app, jaw), expected, 1e-15)
    # the lower teeth follow the jaw (`S_b ∘ T`)
    teeth = next(o for o in app.scene.objects.values() if o.name == "LowerTeeth ZBrush")
    assert app._skeleton.linked(teeth) == jaw


# -- capture (§4.5, §6, bake semantics) --------------------------------------------------------------------------------


def test_capture_keeps_the_picture_and_is_one_step(d):
    app = d.app
    jaw = _opened_by_hand(d)
    before_pose = dict(app.skin.provider.pose)
    before_surface = _edit_surface(app)
    depth = len(app.history)
    assert app.jaw_capture_blocker(jaw) is None
    assert app.capture_jaw_open(jaw)
    assert len(app.history) == depth + 1
    control = app.scene.rig.jaw_control(jaw)
    assert control.open_rotation == OPEN and control.open_translation == before_pose[jaw].translation
    assert control.curve == jc.JawControl(jaw).curve
    assert app.pose == {} and app.jaw_value(jaw) == 100
    assert "Öffnen = 100 %" in app.status_message and "symmetrisch" not in app.status_message
    assert app.skin.provider.pose == before_pose  # f = 1 shows the stored pose: the picture is unchanged, bit-exact
    assert _edit_surface(app) == before_surface


def test_capture_refusals_through_the_app(d):
    app = d.app
    jaw = _assigned(d)
    neck = _ids(app)["Hals"]
    assert not app.capture_jaw_open(neck) and jc.TEXT_NO_CONTROL in app.status_message
    assert not app.capture_jaw_open(jaw) and "in Ruhe" in app.status_message
    for pose, text in ((BonePose(translation=(0.0, 0.0, 0.01)), jc.TEXT_ROTATE),
                       (BonePose(rotation=OPEN, scale=1.1), jc.TEXT_NO_SCALE),
                       (BonePose(rotation=_x_turn(100.0)), "90"),
                       (BonePose(rotation=_mul(lc.rodrigues((0.0, 0.0, 1.0), math.radians(3.0)), OPEN)),
                        jc.TEXT_ASYMMETRIC)):
        app._skeleton.set_pose({jaw: pose})
        assert not app.capture_jaw_open(jaw) and text in app.status_message
    app._skeleton.set_pose({jaw: BonePose(rotation=OPEN)})
    app.set_jaw_value(jaw, 10)
    assert app.jaw_capture_blocker(jaw) == jc.TEXT_VALUE_NOT_ZERO
    assert not app.capture_jaw_open(jaw) and jc.TEXT_VALUE_NOT_ZERO in app.status_message
    assert app.scene.rig.jaw_control(jaw) == JawControl(jaw)


def test_capture_symmetrizes_a_slightly_skewed_jaw_and_the_surface_mirrors_exactly(d):
    """§6: a capture with a small sideways turn and slide is made symmetric (named in the status line); the shown
    surface then has exact mirror images at every mirror pair of the edit mesh, at every opening."""
    app = d.app
    skew = _mul(lc.rodrigues((0.0, 0.0, 1.0), math.radians(0.4)), _x_turn(21.0))
    jaw = _opened_by_hand(d, skew, (0.0015, -0.01, 0.03))
    assert app.capture_jaw_open(jaw)
    assert "symmetrisch übernommen" in app.status_message and "korrigiert" in app.status_message
    control = app.scene.rig.jaw_control(jaw)
    r = control.open_rotation
    assert r[0] == (1.0, 0.0, 0.0) and r[1][0] == 0.0 and r[2][0] == 0.0 and control.open_translation[0] == 0.0
    # the picture moved only by the removed parts
    edit = app.scene.edit_object
    pairs = [(v, c.partner) for v, c in vertex_correspondence(edit.mesh).items()
             if c.partner is not None and int(v) < int(c.partner)]
    assert len(pairs) > 1000
    for percent in (30, 100):
        app.set_jaw_value(jaw, percent)
        surface = _edit_surface(app)
        for v, w in pairs:
            a, b = surface[v], surface[w]
            assert a[0] == -b[0] and a[1] == b[1] and a[2] == b[2]


def test_capture_undo_restores_capture_time_value_and_channel(d):
    """Condition C: capture -> move the slider and nudge the jaw by hand -> Undo shows the capture-time channel and
    value (the picture before the capture), Redo the post-capture state - whatever they showed - bit-exact."""
    app = d.app
    jaw = _opened_by_hand(d)
    pre = (app.jaw_values, dict(app.pose), dict(app.skin.provider.pose), _edit_surface(app), app.scene.rig)
    assert app.capture_jaw_open(jaw)
    post = (app.jaw_values, dict(app.pose), dict(app.skin.provider.pose), _edit_surface(app), app.scene.rig)
    assert post[0] == jc.JawValues(((jaw, 100),)) and post[1] == {}
    app.set_jaw_value(jaw, 40)
    app._skeleton.set_pose({jaw: BonePose(rotation=_x_turn(4.0))})
    d.tap(CTRL_Z)
    assert app.scene.rig is pre[4]
    assert app.jaw_values == pre[0] and app.pose == pre[1]
    assert app.skin.provider.pose == pre[2] and _edit_surface(app) == pre[3]
    app.set_jaw_value(jaw, 0)  # moved again before Redo (the control exists after the Undo: assign is a step of its own)
    app._skeleton.set_pose({})
    d.tap(CTRL_Y)
    assert app.scene.rig is post[4]
    assert app.jaw_values == post[0] and app.pose == post[1]
    assert app.skin.provider.pose == post[2] and _edit_surface(app) == post[3]
    assert post[2] == pre[2] and post[3] == pre[3]  # and the capture itself did not change the picture


# -- the curve (§4.2, §4.5) -------------------------------------------------------------------------------------------


def test_curve_is_one_step_and_its_preview_is_view_only(d):
    app = d.app
    jaw = _captured(d)
    app.set_jaw_value(jaw, 50)
    depth, rig = len(app.history), app.scene.rig
    stored = dict(app.skin.provider.pose)
    assert app.preview_jaw_curve(jaw, 1.0)
    assert len(app.history) == depth and app.scene.rig is rig
    assert app.skin.provider.pose[jaw] == jc.jaw_channel(rig.jaw_control(jaw), 0.5, curve=1.0)
    assert app.jaw_state().controls[0].shown_curve == 1.0 and app.jaw_state().controls[0].curve == 0.5
    assert not app.preview_jaw_curve(jaw, 1.5)  # refused, the last preview stays
    assert app.jaw_state().controls[0].shown_curve == 1.0
    assert app.preview_jaw_curve(jaw, None)
    assert app.skin.provider.pose == stored
    # a release without change commits nothing
    assert app.preview_jaw_curve(jaw, 0.5)
    assert not app.set_jaw_curve(jaw, 0.5) and len(app.history) == depth
    assert app.skin.provider.pose == stored
    assert not app.set_jaw_curve(jaw, 1.2) and not app.set_jaw_curve(jaw, "x") and len(app.history) == depth
    assert app.preview_jaw_curve(jaw, 0.9)
    assert app.set_jaw_curve(jaw, 0.2)
    assert len(app.history) == depth + 1 and app.scene.rig.jaw_control(jaw).curve == 0.2
    assert app._skeleton.jaw_preview is None
    assert app.skin.provider.pose[jaw] == jc.jaw_channel(app.scene.rig.jaw_control(jaw), 0.5)
    d.tap(CTRL_Z)
    assert app.scene.rig is rig and app.skin.provider.pose == stored


# -- the rest edit of the jaw bone (§4.3) ------------------------------------------------------------------------------


def test_moving_the_joint_keeps_the_open_pose_in_world_space_in_one_step(d):
    app = d.app
    jaw = _captured(d)
    d.tap(POSE_TOGGLE)  # rest: bone edits need it
    rig = app.scene.rig
    old = rig.bone(jaw)
    world = jc.world_open(rig.jaw_control(jaw), old)
    depth = len(app.history)
    assert app.edit_bone(jaw, head=(0.0, 0.36, -0.13))  # J1: up and back, towards the ear
    assert len(app.history) == depth + 1
    new = app.scene.rig.bone(jaw)
    moved = app.scene.rig.jaw_control(jaw)
    assert moved != rig.jaw_control(jaw)  # the bone's pitch changed: the local values had to turn
    c2, t2 = jc.world_open(moved, new)
    assert _close(c2, world[0], 1e-12) and _vclose(t2, world[1], 1e-12)
    # back in the pose: the jaw opens by the same world turn and slides by the same world vector, about the new joint
    d.tap(POSE_TOGGLE)
    assert app.jaw_value(jaw) == 100
    m, _ = skin_transforms(app.scene.rig, app.skin.provider.pose)[jaw]
    assert _close(m, world[0], 1e-12)
    assert _vclose(tuple(a - b for a, b in zip(_shown_head(app, jaw), new.head)), world[1], 1e-12)
    d.tap(POSE_TOGGLE)
    d.tap(CTRL_Z)  # one step restores bone and control together
    assert app.scene.rig is rig
    # an edit that keeps the rest frame (a rename) leaves the control as it is
    assert app.edit_bone(jaw, name="Unterkiefer")
    assert app.scene.rig.jaw_control(jaw) is rig.jaw_control(jaw)


# -- a jaw bone's delete -----------------------------------------------------------------------------------------------


def test_deleting_the_jaw_bone_while_open_and_undo(d):
    app = d.app
    jaw = _captured(d)
    app.set_jaw_value(jaw, 60)
    rig = app.scene.rig
    assert app.delete_bone(jaw)
    assert app.scene.rig.jaw_controls == () and app.jaw_values.is_zero and not app.posed
    d.tap(CTRL_Z)
    assert app.scene.rig.jaw_controls == rig.jaw_controls
    assert app.jaw_values.is_zero  # the value went with the bone (like a pose channel)


# -- saved values (§5) ------------------------------------------------------------------------------------------------


def test_jaw_values_are_saved_and_the_scene_opens_with_them(d, tmp_path):
    app = d.app
    jaw = _captured(d)
    app.set_jaw_curve(jaw, 0.8)
    app.set_jaw_value(jaw, 65)
    shown, surface = dict(app.skin.provider.pose), _edit_surface(app)
    path = tmp_path / "jaw.mirai.json"
    assert app.save_scene_file(path)
    raw = json.loads(path.read_text())
    assert raw["view"]["jaw"] == {"bones": [[int(jaw), 65]]}
    assert raw["version"] == 19 and raw["rig"]["jaw_controls"][0]["curve"] == 0.8
    loaded = _load(path).app
    assert loaded.jaw_values == app.jaw_values and loaded.scene.rig.jaw_controls == app.scene.rig.jaw_controls
    assert loaded.posed and loaded.pose == {}  # opens posed through the jaw; the manual pose is not saved
    assert loaded.skin.provider.pose == shown
    assert _edit_surface(loaded) == surface
    # an entry for a bone without a control is left out; a malformed section is skipped
    raw["view"]["jaw"] = {"bones": [[int(_ids(app)["Hals"]), 50], [int(jaw), 20]]}
    path.write_text(json.dumps(raw))
    assert _load(path).app.jaw_values == jc.JawValues(((jaw, 20),))
    raw["view"]["jaw"] = {"bones": [[int(jaw), "x"]]}
    path.write_text(json.dumps(raw))
    reloaded = _load(path).app
    assert reloaded.jaw_values.is_zero and "jaw" in reloaded.status_message


# -- the pose gesture on an open jaw (§17 point 4) ---------------------------------------------------------------------


def test_w_drag_on_an_open_jaw_follows_the_mouse(d):
    """W moves the shown jaw head by the camera-plane delta under the mouse - not turned by the open rotation - and E
    about X keeps the shown head (the joint) where it is."""
    app = d.app
    jaw = _captured(d)
    app.set_jaw_value(jaw, 70)
    app._skeleton.current = jaw
    d.tap(POSE_MODE)
    d.motion(WIDTH / 2, HEIGHT / 2)
    before = _shown_head(app, jaw)
    d.key_down(W)
    d.nudge(15, -10)
    after = _shown_head(app, jaw)
    d.key_up(W.value)
    expected = app.camera.screen_delta_to_world(before, 15, -10, WIDTH, HEIGHT)
    assert _vclose(tuple(b - a for a, b in zip(before, after)), expected, 1e-12)
    assert app.jaw_value(jaw) == 70 and jaw in app.pose  # the hand slide is the user's channel ("add")
    # E on the open jaw turns about the shown joint
    joint = _shown_head(app, jaw)
    d.key_down(E)
    d.nudge(25, 0)
    assert _vclose(_shown_head(app, jaw), joint, 1e-12)
    d.key_up(E.value)
