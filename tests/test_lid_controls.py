"""AD-043 slice 2: the pure lid-control functions (`mirai.lid_controls`) - values and fractions (§4.1), the lid channel
(§4.2: f = 0 none, f = 1 the stored matrix bit-exact, Rodrigues otherwise, f < 0 the other way), the "add" composition
(§4.4), the capture plan and its refusals (§4.5), the assignment rule (§3.4), the mirror (§6: `F·C·F` for mirror frames,
twice = C bit-exact; the general formula otherwise) and `lid_state` (review condition B prepared)."""

from __future__ import annotations

import dataclasses
import math

import pytest

import tests._bootstrap  # noqa: F401
from core import BoneId
from core.rig import Bone, LidControl, Rig, rest_frame
from mirai import bone_mirror
from mirai import lid_controls as lc
from mirai.skinning import BonePose

I3 = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
EYE_L, EYE_R, UP_L, LO_L, UP_R, LO_R, NECK = (BoneId(i) for i in (5, 6, 7, 8, 9, 10, 0))


def _rot(axis, degrees):
    n = math.sqrt(sum(c * c for c in axis))
    return lc.rodrigues(tuple(c / n for c in axis), math.radians(degrees))


def _mul(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def _t(a):
    return tuple(tuple(a[j][i] for j in range(3)) for i in range(3))


def _close(a, b, tol=1e-12):
    return all(abs(a[i][j] - b[i][j]) <= tol for i in range(3) for j in range(3))


C_UP = _rot((1.0, 0.1, 0.05), 38.45)
C_LO = _rot((-1.0, 0.0, 0.2), 9.0)


def gollum_like_rig(controls=()) -> Rig:
    """The `Gollum_Head_09_rigging_02` bones that matter (heads / tails / rolls as in the file, rounded): a neck, two
    eye bones and two lid bones per eye at the eye bone's head; the right side made by mirroring the left."""
    left_eye = Bone(EYE_L, "Bone_Auge_Links", NECK, (-0.168, 0.4949, 0.2002), (-0.1806, 0.4949, 0.3902), 0.0)
    neck = Bone(NECK, "Hals", None, (0.0, -0.1181, -0.3387), (0.0, 0.2809, -0.0182), 0.0)

    def mirrored(bone, bid, name):
        head, tail, roll = bone_mirror.mirror_bone_geometry(bone, bone_mirror.WORLD_YZ)
        return Bone(bid, name, NECK, head, tail, roll)

    up_l = dataclasses.replace(left_eye, id=UP_L, name="Bone_Upper_Lid_Left")
    lo_l = dataclasses.replace(left_eye, id=LO_L, name="Bone_Lower_Lid_Left", tail=(-0.17, 0.52, 0.39))
    bones = (neck, left_eye, mirrored(left_eye, EYE_R, "Bone_Auge_Rechts"), up_l, lo_l,
             mirrored(up_l, UP_R, "Bone_Upper_Lid_Right"), mirrored(lo_l, LO_R, "Bone_Lower_Lid_Right"))
    return Rig(tuple(sorted(bones, key=lambda b: int(b.id))), 11, tuple(controls))


LEFT = LidControl(EYE_L, UP_L, LO_L, C_UP, C_LO)


# -- axis / angle, Rodrigues ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("degrees", [0.001, 9.0, 38.45, 90.0, 120.0, 170.0, 179.0, 179.99])
@pytest.mark.parametrize("axis", [(1, 0, 0), (0, 1, 0), (0.3, -0.5, 0.8), (-1, 0.2, 0.1)])
def test_axis_angle_inverts_rodrigues(axis, degrees):
    m = _rot(axis, degrees)
    a, angle = lc.axis_angle(m)
    assert math.degrees(angle) == pytest.approx(degrees, abs=1e-9)
    assert _close(lc.rodrigues(a, angle), m, 1e-12)


def test_axis_angle_of_identity():
    assert lc.axis_angle(I3) == ((1.0, 0.0, 0.0), 0.0)


# -- the channel (§4.2) --------------------------------------------------------------------------------------------


def test_lid_rotation_zero_is_no_channel_and_one_is_the_stored_matrix():
    assert lc.lid_rotation(C_UP, 0.0) is None
    assert lc.lid_rotation(C_UP, 1.0) is C_UP  # bit-exact: the stored matrix itself, no Rodrigues


@pytest.mark.parametrize("f", [0.01, 0.25, 0.5, 0.99, -0.3, -1.0])
def test_lid_rotation_scales_the_angle_about_the_same_axis(f):
    axis, angle = lc.axis_angle(C_UP)
    m = lc.lid_rotation(C_UP, f)
    got_axis, got_angle = lc.axis_angle(m)
    assert got_angle == pytest.approx(abs(f) * angle, abs=1e-12)
    sign = 1.0 if f > 0 else -1.0
    assert got_axis == pytest.approx(tuple(sign * c for c in axis), abs=1e-12)  # f < 0: the other way
    assert _close(_mul(m, _t(m)), I3, 1e-14)
    BonePose(rotation=m)  # a valid pose channel


def test_half_and_full_reproduce_the_probe():
    """§4.2 probe [C]: a 38.45° closure at f = 0.5 is 19.23°; twice the half is the whole within rounding."""
    half = lc.lid_rotation(C_UP, 0.5)
    assert lc.angle_degrees(half) == pytest.approx(19.225, abs=1e-9)
    assert _close(_mul(half, half), C_UP, 1e-15)


# -- values (§4.1) ------------------------------------------------------------------------------------------------


def test_values_clamp_store_only_non_zero_and_sort():
    v = lc.LidValues(250, ((EYE_R, 0, 0, 0), (EYE_L, -300, 5, 0)))
    assert v.blink == 100
    assert v.eyes == ((EYE_L, -100, 5, 0),)
    v = v.with_value((EYE_R, "upper"), 30).with_value((EYE_L, "upper"), 0).with_value((EYE_L, "blink"), 0)
    assert v.eyes == ((EYE_R, 0, 30, 0),)
    assert v.get(lc.BLINK) == 100 and v.get((EYE_R, "upper")) == 30 and v.get((EYE_L, "lower")) == 0
    assert lc.ZERO.is_zero and not v.is_zero
    with pytest.raises(ValueError):
        lc.LidValues(0, ((EYE_L, 1, 0, 0), (EYE_L, 2, 0, 0)))


def test_fractions_sum_in_integers_clamp_and_divide_once():
    v = lc.LidValues(30, ((EYE_L, 50, 40, -10),))
    assert v.sums(EYE_L) == (100, 70)  # 120 clamps to 100
    assert v.fractions(EYE_L) == (1.0, 0.7)  # exactly 1.0 at the clamp
    assert lc.LidValues(-60, ((EYE_L, -70, 0, 0),)).fractions(EYE_L) == (-1.0, -1.0)
    assert lc.LidValues(10, ()).fractions(EYE_R) == (0.1, 0.1)  # the scene-wide one alone


@pytest.mark.parametrize("slot", [("blink",), (None, "upper"), (EYE_L, "jaw"), (True, "blink"), ("5", "blink"), "blink"])
def test_unknown_slots_are_refused(slot):
    with pytest.raises(ValueError):
        lc.check_slot(slot)


def test_values_dict_round_trip_and_strict_read():
    v = lc.LidValues(-20, ((EYE_L, 100, 0, -5), (EYE_R, 0, 30, 0)))
    raw = v.to_dict()
    assert raw == {"blink": -20, "eyes": [[5, 100, 0, -5], [6, 0, 30, 0]]}
    assert lc.LidValues.from_dict(raw) == v
    assert lc.LidValues.from_dict({"blink": 500, "eyes": [[5, 0, 0, 0]]}) == lc.LidValues(100)
    for bad in ([], {"blink": 1.5}, {"blink": True}, {"eyes": [[5, 1, 2]]}, {"eyes": [[5, 1, 2, "3"]]}, {"eyes": [5]}):
        with pytest.raises(ValueError):
            lc.LidValues.from_dict(bad)


def test_only_eyes_drops_rows_of_other_eyes():
    v = lc.LidValues(10, ((EYE_L, 1, 0, 0), (EYE_R, 2, 0, 0)))
    assert v.only_eyes([EYE_R]) == lc.LidValues(10, ((EYE_R, 2, 0, 0),))


# -- channels of a rig, composition (§4.4) ---------------------------------------------------------------------------


def test_channels_only_for_non_zero_fractions_with_a_closed_rotation():
    rig = gollum_like_rig((LEFT, LidControl(EYE_R, UP_R, LO_R)))
    assert lc.lid_channels(rig, lc.ZERO) == {}
    assert lc.lid_channels(None, lc.LidValues(50)) == {}
    v = lc.LidValues(0, ((EYE_L, 100, -100, 0), (EYE_R, 100, 0, 0)))
    ch = lc.lid_channels(rig, v)
    assert set(ch) == {LO_L}  # upper left sums to 0; the right control has nothing captured
    assert ch[LO_L] is rig.lid_control(EYE_L).lower_closed and ch[LO_L] == C_LO  # the stored matrix, bit-exact
    ch = lc.lid_channels(rig, lc.LidValues(50))
    assert set(ch) == {UP_L, LO_L}


def test_compose_adds_the_slider_after_the_user_channel():
    slider = lc.lid_rotation(C_UP, 0.4)
    assert lc.compose(C_UP, None).rotation == C_UP  # no user channel: the stored matrix as it is
    assert lc.compose(C_UP, BonePose()).rotation == C_UP
    user = BonePose(rotation=_rot((0, 0, 1), 7.0), translation=(0.01, -0.02, 0.003), scale=1.1)
    shown = lc.compose(slider, user)
    assert _close(shown.rotation, _mul(slider, user.rotation), 0.0)
    assert shown.scale == 1.1
    t = user.translation
    assert shown.translation == pytest.approx(tuple(sum(slider[i][k] * t[k] for k in range(3)) for i in range(3)), abs=1e-17)
    # as maps: shown(x) = S·(user(x))
    x = (0.3, -0.2, 0.9)
    ux = tuple(user.scale * sum(user.rotation[i][k] * x[k] for k in range(3)) + t[i] for i in range(3))
    sx = tuple(sum(slider[i][k] * ux[k] for k in range(3)) for i in range(3))
    got = tuple(shown.scale * sum(shown.rotation[i][k] * x[k] for k in range(3)) + shown.translation[i] for i in range(3))
    assert got == pytest.approx(sx, abs=1e-15)


def test_shown_pose_composes_onto_lid_bones_and_leaves_the_pose_alone():
    user = {UP_L: BonePose(rotation=_rot((0, 0, 1), 5.0)), NECK: BonePose(translation=(0.0, 0.1, 0.0))}
    frozen = dict(user)
    assert lc.shown_pose(user, {}) is user  # f = 0 everywhere: the manual channels unchanged
    shown = lc.shown_pose(user, {UP_L: C_UP, LO_L: C_LO})
    assert user == frozen
    assert shown[NECK] is user[NECK]
    assert shown[LO_L].rotation == C_LO
    assert _close(shown[UP_L].rotation, _mul(C_UP, user[UP_L].rotation), 0.0)


# -- assignment (§3.4) -----------------------------------------------------------------------------------------------


def test_head_at_eye():
    rig = gollum_like_rig()
    assert lc.head_at_eye(rig, EYE_L, UP_L) and lc.head_at_eye(rig, EYE_L, LO_L)
    assert not lc.head_at_eye(rig, EYE_L, NECK) and not lc.head_at_eye(rig, EYE_L, UP_R)
    moved = rig.with_bone(dataclasses.replace(rig.bone(UP_L), head=(-0.168, 0.4949, 0.2002 + 1e-5)))
    assert not lc.head_at_eye(moved, EYE_L, UP_L)


def test_assigned_keeps_a_closed_rotation_only_for_the_same_bone_on_the_same_side():
    rig = gollum_like_rig((LEFT,))
    assert lc.assigned(rig, EYE_L, UP_L, LO_L) == LEFT
    assert lc.assigned(rig, EYE_L, UP_L, None) == LidControl(EYE_L, UP_L, None, C_UP, None)
    assert lc.assigned(rig, EYE_L, LO_L, UP_L) == LidControl(EYE_L, LO_L, UP_L)  # swapped: captures dropped
    assert lc.assigned(rig, EYE_R, UP_R, None) == LidControl(EYE_R, UP_R)


# -- the capture plan (§4.5) -----------------------------------------------------------------------------------------


def test_capture_takes_the_user_rotations():
    rig = gollum_like_rig((LidControl(EYE_L, UP_L, LO_L),))
    pose = {UP_L: BonePose(rotation=C_UP), LO_L: BonePose(rotation=C_LO), NECK: BonePose(translation=(0, 0.1, 0))}
    plan = lc.plan_capture(rig, EYE_L, pose, lc.LidValues(0, ((EYE_R, 100, 0, 0),)))  # the other eye may blink
    assert plan.refusal is None
    assert plan.control == LidControl(EYE_L, UP_L, LO_L, C_UP, C_LO)
    assert plan.captured == (UP_L, LO_L) and plan.at_rest == ()


def test_capture_with_one_lid_at_rest_keeps_no_rotation_for_it():
    rig = gollum_like_rig((LEFT,))
    plan = lc.plan_capture(rig, EYE_L, {UP_L: BonePose(rotation=C_LO)}, lc.ZERO)
    assert plan.control == LidControl(EYE_L, UP_L, LO_L, C_LO, None)  # capturing again replaces
    assert plan.captured == (UP_L,) and plan.at_rest == (LO_L,)


@pytest.mark.parametrize("case, text", [
    ("no control", "kein Lid für dieses Auge eingerichtet"),
    ("eye only", "kein Lidknochen eingerichtet"),
    ("blink", lc.TEXT_SLIDERS_NOT_ZERO),
    ("eye slider", lc.TEXT_SLIDERS_NOT_ZERO),
    ("cancelling sum", lc.TEXT_SLIDERS_NOT_ZERO),
    ("translation", lc.TEXT_ROTATE_ONLY),
    ("scale", lc.TEXT_ROTATE_ONLY),
    ("too far", "höchstens 179°"),
    ("at rest", "die Lider sind in Ruhe"),
    ("near identity", "die Lider sind in Ruhe"),
])
def test_capture_refusals(case, text):
    rig = gollum_like_rig((LidControl(EYE_L, UP_L, LO_L),))
    pose = {UP_L: BonePose(rotation=C_UP)}
    values = lc.ZERO
    eye = EYE_L
    if case == "no control":
        eye = EYE_R
    elif case == "eye only":
        rig = gollum_like_rig((LidControl(EYE_L),))
    elif case == "blink":
        values = lc.LidValues(5)
    elif case == "eye slider":
        values = lc.LidValues(0, ((EYE_L, 0, 0, 3),))
    elif case == "cancelling sum":
        values = lc.LidValues(20, ((EYE_L, 0, -20, -20),))  # f = 0, but Blinzeln L = 100 would not give f = 1
    elif case == "translation":
        pose = {UP_L: BonePose(rotation=C_UP, translation=(0.0, 0.001, 0.0))}
    elif case == "scale":
        pose = {UP_L: BonePose(scale=1.01)}
    elif case == "too far":
        pose = {UP_L: BonePose(rotation=_rot((1, 0, 0), 179.5))}
    elif case == "at rest":
        pose = {NECK: BonePose(rotation=C_UP)}
    elif case == "near identity":
        pose = {UP_L: BonePose(rotation=_rot((1, 0, 0), 1e-8))}
    plan = lc.plan_capture(rig, eye, pose, values)
    assert plan.refusal is not None and text in plan.refusal
    assert plan.control is None


# -- mirror (§6) -----------------------------------------------------------------------------------------------------


def test_flip_x_twice_is_bit_exact():
    for c in (C_UP, C_LO, _rot((0.2, 0.7, -0.4), 120.0)):
        once = lc.flip_x(c)
        assert once != c
        assert lc.flip_x(once) == c


def test_mirror_of_mirror_frames_is_flip_x_and_agrees_with_the_general_formula():
    rig = gollum_like_rig()
    left, right = rig.bone(UP_L), rig.bone(UP_R)
    plane = bone_mirror.WORLD_YZ
    got = lc.mirror_closed(C_UP, left, right, plane)
    assert got == lc.flip_x(C_UP)  # the bit-exact branch
    assert lc.mirror_closed(got, right, left, plane) == C_UP  # mirroring twice gives C back exactly
    m = lc.reflection(plane)
    r_l, r_r = rest_frame(left)[0], rest_frame(right)[0]
    general = _mul(_mul(_t(r_r), _mul(_mul(m, _mul(_mul(r_l, C_UP), _t(r_l))), m)), r_r)
    assert _close(general, got, 1e-14)


def test_mirror_general_formula_when_the_frames_are_not_mirror_images():
    """A right lid bone with its own roll: the world turn is still the mirror image of the left one's."""
    rig = gollum_like_rig()
    left = rig.bone(UP_L)
    right = dataclasses.replace(rig.bone(UP_R), roll=0.4)
    plane = bone_mirror.WORLD_YZ
    got = lc.mirror_closed(C_UP, left, right, plane)
    assert got != lc.flip_x(C_UP)
    r_l, r_r = rest_frame(left)[0], rest_frame(right)[0]
    world_l = _mul(_mul(r_l, C_UP), _t(r_l))
    world_r = _mul(_mul(r_r, got), _t(r_r))
    m = lc.reflection(plane)
    assert _close(world_r, _mul(_mul(m, world_l), m), 1e-14)
    assert _close(_mul(got, _t(got)), I3, 1e-14)
    assert lc.angle_degrees(got) == pytest.approx(lc.angle_degrees(C_UP), abs=1e-9)


def test_mirrored_control_maps_every_bone_to_its_partner():
    rig = gollum_like_rig((LidControl(EYE_L, UP_L, LO_L, C_UP),))
    partners = {EYE_L: EYE_R, UP_L: UP_R, LO_L: LO_R}
    got = lc.mirrored_control(rig, rig.lid_control(EYE_L), partners, bone_mirror.WORLD_YZ)
    assert got == LidControl(EYE_R, UP_R, LO_R, lc.flip_x(C_UP), None)
    rig2 = rig.with_lid_control(got)
    back = lc.mirrored_control(rig2, got, {v: k for k, v in partners.items()}, bone_mirror.WORLD_YZ)
    assert back == rig.lid_control(EYE_L)


# -- what the panel reads ---------------------------------------------------------------------------------------------


def test_side_label():
    rig = gollum_like_rig()
    assert lc.side_label(rig, EYE_L) == "L" and lc.side_label(rig, EYE_R) == "R"
    assert lc.side_label(rig, NECK) == "Hals"


def test_lid_state_names_manual_channels_and_heads_off_the_eye():
    rig = gollum_like_rig((LEFT, LidControl(EYE_R, UP_R)))
    rig = rig.with_bone(dataclasses.replace(rig.bone(UP_R), head=(0.17, 0.4949, 0.2002)))
    pose = {LO_L: BonePose(rotation=_rot((0, 0, 1), 3.0)), UP_R: BonePose()}
    state = lc.lid_state(rig, lc.LidValues(50, ((EYE_L, 0, 0, -20),)), pose)
    left, right = state.eyes
    assert (left.side, left.blink, left.upper_value, left.lower_value) == ("L", 0, 0, -20)
    assert left.upper.closed_degrees == pytest.approx(38.45, abs=1e-9)
    assert left.upper.fraction == 0.5 and left.lower.fraction == pytest.approx(0.3)
    assert state.manual == (LO_L,) and left.manual == (LO_L,)  # condition B: the identity channel does not count
    assert right.upper.closed_degrees is None and right.lower is None
    assert right.upper.head_off and not left.upper.head_off
    assert state.posed and state.blink == 50
    assert not lc.lid_state(rig, lc.LidValues(0, ((EYE_R, 100, 0, 0),)), {}).posed  # nothing captured on the right
    assert lc.lid_state(None, lc.ZERO, {}) == lc.LidState(0, (), False)
