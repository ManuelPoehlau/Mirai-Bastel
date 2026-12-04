"""AD-044 slice 2: the pure jaw-control functions (`mirai.jaw_controls`) - values (§4.1), the curve `g_k` and the jaw
channel (§4.2: f = 0 none, f = 1 the stored pose bit-exact, the slide through `g_k` along the rest-frame axes), pivot
invariance (the posed head is `h + R_b·g_k(f)·t₁`), the "add" composition with a manual channel (§4.4), the world-space
carry of a rest edit (§4.3), the symmetrization (§6: exact on symmetric input, twist / side slide removed otherwise),
the capture plan and its refusals (§4.5) and `jaw_state`."""

from __future__ import annotations

import dataclasses
import math

import pytest

import tests._bootstrap  # noqa: F401
from core import BoneId
from core.rig import JawControl, LidControl, Rig, rest_frame
from mirai import jaw_controls as jc
from mirai import lid_controls as lc
from mirai.skinning import BonePose, skin_transforms

I3 = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
X = (1.0, 0.0, 0.0)


def _rot(axis, degrees):
    n = math.sqrt(sum(c * c for c in axis))
    return lc.rodrigues(tuple(c / n for c in axis), math.radians(degrees))


def _mul(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def _t(a):
    return tuple(tuple(a[j][i] for j in range(3)) for i in range(3))


def _app(m, v):
    return tuple(sum(m[i][k] * v[k] for k in range(3)) for i in range(3))


def _close(a, b, tol=1e-12):
    return all(abs(a[i][j] - b[i][j]) <= tol for i in range(3) for j in range(3))


def _vclose(a, b, tol=1e-12):
    return all(abs(a[i] - b[i]) <= tol for i in range(3))


def _x_turn(degrees):
    """A turn about X with exact zeros in the X row and column (what a symmetric jaw opening is)."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return ((1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c))


# The Gollum-like jaw: `Hals` (0) and `Kiefer` (1) on the YZ plane, the jaw pointing down-forward, roll 0.
HEAD = (0.0, 0.28085628164885196, -0.01818817089985961)
TAIL = (0.0, 0.11586358153724563, 0.33208321704199323)


def _rig():
    rig, neck = Rig().with_new_bone("Hals", (0.0, -0.12, -0.34), HEAD)
    rig, jaw = rig.with_new_bone("Kiefer", HEAD, TAIL, parent=neck)
    rig, eye = rig.with_new_bone("Auge", (-0.17, 0.49, 0.2), (-0.18, 0.49, 0.39), parent=neck)
    rig, lid = rig.with_new_bone("Lid", (-0.17, 0.49, 0.2), (-0.18, 0.49, 0.39), parent=neck)
    return rig.with_lid_control(LidControl(eye, lid)), neck, jaw, eye, lid


# An open pose as two strokes would leave it: a product (so Rodrigues of its own axis is not bit-identical to it), turning
# mostly about X with a small sideways part, and a slide forward-down in the rest frame.
C = _mul(_rot(X, 24.0), _rot((0.0, 0.0, 1.0), 3.0))
T1 = (0.004, -0.012, 0.031)


def _control(k=0.5, rotation=C, translation=T1):
    rig, _, jaw, *_ = _rig()
    return JawControl(jaw, rotation, translation, k)


# -- values (§4.1) ----------------------------------------------------------------------------------------------------


def test_values_are_clamped_sorted_and_drop_zero_rows():
    v = jc.JawValues(((BoneId(3), 150), (BoneId(1), -20), (BoneId(2), 40)))
    assert v.bones == ((BoneId(2), 40), (BoneId(3), 100))
    assert v.get(BoneId(1)) == 0 and v.fraction(BoneId(3)) == 1.0 and v.fraction(BoneId(2)) == 0.4
    assert v.with_value(BoneId(2), 0) == jc.JawValues(((BoneId(3), 100),))
    assert v.only_bones([BoneId(3)]) == jc.JawValues(((BoneId(3), 100),))
    assert jc.ZERO.is_zero and not v.is_zero
    with pytest.raises(ValueError):
        jc.JawValues(((BoneId(1), 10), (BoneId(1), 20)))


def test_values_round_trip_and_strict_reading():
    v = jc.JawValues(((BoneId(1), 55),))
    assert v.to_dict() == {"bones": [[1, 55]]}
    assert jc.JawValues.from_dict(v.to_dict()) == v
    assert jc.JawValues.from_dict({}) == jc.ZERO
    assert jc.JawValues.from_dict({"bones": [[1, 250]]}).get(BoneId(1)) == 100
    for bad in ([1, 2], {"bones": [[1]]}, {"bones": [[1, "x"]]}, {"bones": [[True, 3]]}, {"bones": [[1, 2.5]]}):
        with pytest.raises(ValueError):
            jc.JawValues.from_dict(bad)


# -- the curve and the channel (§4.2) ---------------------------------------------------------------------------------


def test_curve_endpoints_monotone_and_overlapping():
    for k in (0.0, 0.25, 0.5, 0.75, 1.0):
        assert jc.slide_fraction(0.0, k) == 0.0 and jc.slide_fraction(1.0, k) == 1.0
        values = [jc.slide_fraction(i / 200.0, k) for i in range(201)]
        assert all(b >= a for a, b in zip(values, values[1:]))
        if k < 1.0:
            assert jc.slide_fraction(0.01, k) > 0.0  # the slide starts with the first percent: overlap, no phase
    assert jc.slide_fraction(0.5, 0.0) == 0.5  # k = 0: proportional to the rotation
    assert jc.slide_fraction(0.5, 1.0) == 0.25  # k = 1: f²
    assert jc.slide_fraction(0.5, 0.5) == 0.5 * (0.5 + 0.25)


def test_channel_none_at_zero_stored_pose_at_one_and_scaled_between():
    control = _control()
    assert jc.jaw_channel(control, 0.0) is None
    assert jc.jaw_channel(JawControl(control.bone), 0.6) is None  # nothing captured: nothing to drive
    full = jc.jaw_channel(control, 1.0)
    assert full.rotation == C and full.translation == T1  # bit-exact, not Rodrigues of its own axis
    assert lc.rodrigues(*lc.axis_angle(C)) != C  # (which would not be)
    half = jc.jaw_channel(control, 0.5)
    axis, angle = lc.axis_angle(C)
    assert _close(half.rotation, lc.rodrigues(axis, 0.5 * angle), 0.0)
    g = jc.slide_fraction(0.5, 0.5)
    assert half.translation == tuple(g * c for c in T1)
    assert lc.angle_degrees(half.rotation) == pytest.approx(0.5 * lc.angle_degrees(C), abs=1e-12)
    # the preview curve overrides k without touching the control
    preview = jc.jaw_channel(control, 0.5, curve=1.0)
    assert preview.translation == tuple(0.25 * c for c in T1) and control.curve == 0.5


@pytest.mark.parametrize("k", [0.0, 0.5, 1.0])
def test_pivot_invariance_the_head_slides_along_the_rest_frame(k):
    """The posed head is `h + R_b·g_k(f)·t₁` for every f: the jaw turns about its sliding joint, the slide is not turned
    by the opening (a slide `R·t` would put the head elsewhere)."""
    rig, _, jaw, *_ = _rig()
    rig = rig.with_jaw_control(JawControl(jaw, C, T1, k))
    control = rig.jaw_control(jaw)
    rb, h = rest_frame(rig.bone(jaw))
    for i in range(0, 101, 5):
        f = i / 100.0
        channels = jc.jaw_channels(rig, jc.JawValues(((jaw, i),)))
        transforms = skin_transforms(rig, channels)
        if f == 0.0:
            assert channels == {} and transforms == {}
            continue
        m, c = transforms[jaw]
        posed_head = tuple(sum(m[r][j] * h[j] for j in range(3)) + c[r] for r in range(3))
        g = jc.slide_fraction(f, k)
        expected = tuple(h[r] + _app(rb, tuple(g * t for t in T1))[r] for r in range(3))
        assert _vclose(posed_head, expected, 1e-15)
        turned = tuple(h[r] + _app(rb, _app(channels[jaw].rotation, tuple(g * t for t in T1)))[r] for r in range(3))
        if f > 0.2:
            assert not _vclose(posed_head, turned, 1e-6)  # the mutation "R·t" is visible
    assert control.curve == k


# -- composition (§4.4) -----------------------------------------------------------------------------------------------


def test_compose_adds_the_jaw_after_the_manual_channel():
    jaw = BonePose(rotation=_x_turn(20.0), translation=(0.0, -0.01, 0.02))
    assert jc.compose(jaw, None) is jaw and jc.compose(jaw, BonePose()) is jaw
    user = BonePose(rotation=_rot((0.0, 1.0, 0.0), 5.0), translation=(0.003, 0.0, 0.001), scale=1.1)
    shown = jc.compose(jaw, user)
    assert _close(shown.rotation, _mul(jaw.rotation, user.rotation))
    assert _vclose(shown.translation, tuple(a + b for a, b in zip(_app(jaw.rotation, user.translation),
                                                                   jaw.translation)))
    assert shown.scale == 1.1
    # as maps: x -> R_j·(s·R_u·x + t_u) + t_j
    x = (0.3, -0.2, 0.5)
    inner = tuple(user.scale * v + t for v, t in zip(_app(user.rotation, x), user.translation))
    outer = tuple(v + t for v, t in zip(_app(jaw.rotation, inner), jaw.translation))
    direct = tuple(shown.scale * v + t for v, t in zip(_app(shown.rotation, x), shown.translation))
    assert _vclose(outer, direct)
    # shown_pose: the user's pose untouched, the channels composed on
    pose = {BoneId(1): user, BoneId(0): BonePose(rotation=_x_turn(3.0))}
    out = jc.shown_pose(pose, {BoneId(1): jaw})
    assert out[BoneId(1)] == shown and out[BoneId(0)] is pose[BoneId(0)] and pose[BoneId(1)] is user
    assert jc.shown_pose(pose, {}) is pose


# -- the rest edit (§4.3) ---------------------------------------------------------------------------------------------


def test_rest_edit_carries_the_open_pose_in_world_space():
    rig, _, jaw, *_ = _rig()
    control = JawControl(jaw, C, T1, 0.3)
    old = rig.bone(jaw)
    world_c, world_t = jc.world_open(control, old)
    for head, tail, roll in (((0.0, 0.35, -0.12), TAIL, 0.0),  # J1: the joint moved up and back
                             (HEAD, (0.05, 0.1, 0.3), 0.0),  # tail moved off the plane
                             (HEAD, TAIL, 0.4)):  # roll
        new = dataclasses.replace(old, head=head, tail=tail, roll=roll)
        moved = jc.carried(control, old, new)
        assert moved.curve == 0.3 and moved.bone == jaw
        c2, t2 = jc.world_open(moved, new)
        assert _close(c2, world_c, 1e-12) and _vclose(t2, world_t, 1e-12)
        assert lc.angle_degrees(moved.open_rotation) == pytest.approx(lc.angle_degrees(C), abs=1e-9)
    # the same rest frame (a parent change, the head moved along the bone) keeps the control as it is
    assert jc.carried(control, old, dataclasses.replace(old, parent=None)) is control
    assert jc.carried(JawControl(jaw), old, dataclasses.replace(old, head=(0.0, 0.3, -0.1))) == JawControl(jaw)
    # an on-plane jaw moved within the plane: the opening axis stays X, only the slide's frame turns
    sym = JawControl(jaw, _x_turn(20.0), (0.0, -0.01, 0.03))
    moved = jc.carried(sym, old, dataclasses.replace(old, head=(0.0, 0.35, -0.12)))
    assert _close(moved.open_rotation, sym.open_rotation, 1e-15)
    assert moved.open_translation[0] == pytest.approx(0.0, abs=1e-15)


# -- symmetry (§6) ----------------------------------------------------------------------------------------------------


def test_symmetrize_is_exact_on_symmetric_input():
    rotation, slide = _x_turn(23.0), (0.0, -0.011, 0.029)
    out = jc.symmetrize(rotation, slide, X)
    assert out.rotation is rotation and out.translation is slide
    assert out.swing_degrees == 0.0 and out.side_slide == 0.0 and not out.changed
    # a turn about X from Rodrigues (not exactly symmetric in its entries) comes back exactly symmetric, ≈ the same
    rough = lc.rodrigues(X, math.radians(23.0))
    out = jc.symmetrize(rough, slide, X)
    assert out.rotation[0] == (1.0, 0.0, 0.0) and out.rotation[1][0] == 0.0 and out.rotation[2][0] == 0.0
    assert _close(out.rotation, rough, 1e-15) and not out.changed


def test_symmetrize_removes_swing_and_side_slide():
    twist = _x_turn(20.0)
    swing = _rot((0.0, 0.0, 1.0), 0.6)
    out = jc.symmetrize(_mul(swing, twist), (0.002, -0.01, 0.03), X)
    assert out.swing_degrees == pytest.approx(0.6, abs=1e-9)
    assert out.side_slide == pytest.approx(0.002, abs=1e-15)
    assert out.translation == (0.0, -0.01, 0.03)
    assert _close(out.rotation, twist, 1e-12) and out.changed
    assert jc.symmetrize(out.rotation, out.translation, X).swing_degrees == 0.0  # idempotent
    # a general (not axis-aligned) normal
    n = tuple(c / math.sqrt(3.0) for c in (1.0, 1.0, 1.0))
    out = jc.symmetrize(_mul(_rot((1.0, -1.0, 0.0), 0.5), lc.rodrigues(n, 0.4)), (0.0, 0.0, 0.0), n)  # swing ⟂ n
    assert _vclose(_app(out.rotation, n), n, 1e-12) and out.swing_degrees == pytest.approx(0.5, abs=1e-6)
    # a half-turn swing has no twist
    assert jc.symmetrize(_rot((0.0, 1.0, 0.0), 180.0), (0.0, 0.0, 0.0), X).rotation is None


# -- capture (§4.5) ---------------------------------------------------------------------------------------------------


def test_capture_plan_and_refusals():
    rig, neck, jaw, eye, lid = _rig()
    rig = rig.with_jaw_control(JawControl(jaw, curve=0.7))
    user = BonePose(rotation=_x_turn(22.0), translation=(0.0, -0.01, 0.03))
    zero = jc.ZERO
    plan = jc.plan_capture(rig, jaw, {jaw: user}, zero)
    assert plan.refusal is None and plan.symmetry is None
    assert plan.control == JawControl(jaw, user.rotation, user.translation, 0.7)  # the curve stays
    assert jc.plan_capture(rig, neck, {jaw: user}, zero).refusal == jc.TEXT_NO_CONTROL
    assert jc.plan_capture(None, jaw, {jaw: user}, zero).refusal == jc.TEXT_NO_CONTROL
    assert jc.plan_capture(rig, jaw, {}, zero).refusal == jc.TEXT_AT_REST
    assert jc.plan_capture(rig, jaw, {jaw: user}, jc.JawValues(((jaw, 1),))).refusal == jc.TEXT_VALUE_NOT_ZERO
    scaled = dataclasses.replace(user, scale=1.05)
    assert jc.plan_capture(rig, jaw, {jaw: scaled}, zero).refusal == jc.TEXT_NO_SCALE
    slide_only = BonePose(translation=(0.0, -0.01, 0.03))
    assert jc.plan_capture(rig, jaw, {jaw: slide_only}, zero).refusal == jc.TEXT_ROTATE
    wide = BonePose(rotation=_x_turn(95.0))
    assert "90" in jc.plan_capture(rig, jaw, {jaw: wide}, zero).refusal
    # on the plane: symmetrized within the tolerance, refused above it
    n = jc.normal_in_frame(rig, jaw, X)
    assert n == (1.0, 0.0, 0.0)  # roll 0 on the YZ plane: the local X is the world X exactly
    skew = BonePose(rotation=_mul(_rot((0.0, 0.0, 1.0), 0.3), _x_turn(22.0)), translation=(0.002, -0.01, 0.03))
    plan = jc.plan_capture(rig, jaw, {jaw: skew}, zero, n)
    assert plan.refusal is None and plan.symmetry.changed
    assert plan.control.open_translation == (0.0, -0.01, 0.03)
    assert _close(plan.control.open_rotation, _x_turn(22.0), 1e-12)
    assert jc.plan_capture(rig, jaw, {jaw: user}, zero, n).control.open_rotation == user.rotation  # exact input kept
    tilted = BonePose(rotation=_mul(_rot((0.0, 1.0, 0.0), 2.0), _x_turn(22.0)))
    assert jc.plan_capture(rig, jaw, {jaw: tilted}, zero, n).refusal == jc.TEXT_ASYMMETRIC
    shifted = BonePose(rotation=_x_turn(22.0), translation=(0.01 * rig.bone(jaw).length * 1.5, 0.0, 0.0))
    assert jc.plan_capture(rig, jaw, {jaw: shifted}, zero, n).refusal == jc.TEXT_ASYMMETRIC


def test_core_keeps_the_jaw_off_eye_and_lid_bones():
    rig, neck, jaw, eye, lid = _rig()
    for bone in (eye, lid):
        with pytest.raises(ValueError):
            rig.with_jaw_control(JawControl(bone))


# -- what the panel reads ---------------------------------------------------------------------------------------------


def test_jaw_state():
    rig, neck, jaw, *_ = _rig()
    rig = rig.with_jaw_control(JawControl(jaw, C, T1, 0.4))
    values = jc.JawValues(((jaw, 30),))
    pose = {jaw: BonePose(rotation=_x_turn(2.0))}
    state = jc.jaw_state(rig, values, pose, (jaw, 0.9), off_plane=[jaw])
    (info,) = state.controls
    assert info.bone == jaw and info.name == "Kiefer" and info.value == 30 and info.captured
    assert info.open_degrees == pytest.approx(lc.angle_degrees(C))
    assert info.slide == pytest.approx(math.sqrt(sum(c * c for c in T1)))
    assert info.slide_ratio == pytest.approx(info.slide / rig.bone(jaw).length)
    assert info.curve == 0.4 and info.shown_curve == 0.9 and info.manual and info.off_plane
    assert state.posed and state.manual == (jaw,)
    bare = jc.jaw_state(rig.with_jaw_control(JawControl(jaw)), jc.ZERO, {})
    assert not bare.posed and not bare.controls[0].captured and bare.controls[0].slide == 0.0
    assert jc.jaw_state(None, values, {}) == jc.JawState((), False)
