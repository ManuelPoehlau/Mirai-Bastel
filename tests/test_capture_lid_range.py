"""AD-053 §23.1 / §23.2: the performer's own lid range (shut, rest, wide), no double lowering on a lid that follows the gaze,
and the strength per expression above 100 %. Synthetic arrays only."""

from dataclasses import replace

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401
from core.animation import Animation
from core.ids import BoneId, LayerId
from core.rig import LidControl
from mirai import lid_controls
from mirai.animation import channels as kinds
from mirai.animation import layers as lay
from mirai.capture import compose, lid_range
from mirai.capture import source as csrc
from tests.test_capture_import import EYE_L, EYE_R, HEAD, _eyes, _plan, _rig, _rot_x, _sample

RANGE = {"L": (0.30, 0.0, 0.48), "R": (0.30, 0.0, 0.48)}


def _raw(values):
    column = np.asarray(values, dtype=np.float64)
    return replace(_eyes(len(column)), raw_open={"L": column, "R": column})


def test_the_range_is_measured_on_the_take():
    raw = np.concatenate([np.full(20, 0.3), np.zeros(5), np.full(20, 0.48), np.full(55, 0.3)])
    got = lid_range.measure({"L": raw, "R": raw}, np.ones(100), np.arange(20))
    assert got == {"L": [0.3, 0.0, 0.48], "R": [0.3, 0.0, 0.48]}
    assert lid_range.checked(got) == RANGE
    assert lid_range.measure(None, np.ones(100), np.arange(20)) is None


def test_a_take_without_blink_and_wide_eyes_gets_an_assumed_range():
    raw = np.full(50, 0.3)
    neutral, closed, wide = lid_range.measure({"L": raw, "R": raw}, np.ones(50), np.arange(10))["L"]
    assert closed < 0.03 and wide > 0.35 and neutral == 0.3


@pytest.mark.parametrize("raw", [None, {}, {"L": [1, 2, 3]}, {"L": [0.3, 0.4, 0.5], "R": [0.3, 0.0, 0.5]}])
def test_a_broken_range_is_no_range(raw):
    assert lid_range.checked(raw) is None


def test_rest_is_zero_shut_is_hundred_and_wide_eyes_open_the_lids_further():
    plan = _plan(n=5, eyes=_raw([0.30, 0.29, 0.0, 0.45, 0.9]), lids=RANGE)
    values = _sample(plan, kinds.LID, (int(EYE_L), "blink")).values
    assert values[:3] == (0.0, 0.0, 100.0)
    assert values[3] == pytest.approx(-44.0)  # half the gap wider, less the dead zone
    assert values[4] == pytest.approx(-54.0)  # held at the performer's own widest


def test_without_raw_openings_or_a_range_the_old_mapping_stays():
    eyes = _eyes(3, closure=[0.10, 0.475, 0.85])
    for kw in ({}, {"lids": RANGE}):
        assert _sample(_plan(n=3, eyes=eyes, **kw), kinds.LID, (int(EYE_L), "blink")).values == (0.0, 50.0, 100.0)


@pytest.mark.parametrize("pitch", [-20.0, -5.0, 8.0])
@pytest.mark.parametrize("fraction", [0.0, 0.3, 0.9, -0.2])
def test_a_following_lid_shows_what_the_performer_did(pitch, fraction):
    follow, closed = (0.6, 0.8), 40.0
    f = float(lid_range.without_follow(np.array([fraction]), np.array([pitch]), follow, closed)[0])
    turn = np.degrees(lid_controls.follow_angle(follow, pitch, f))  # + lifts the lid
    assert f * closed - turn == pytest.approx(fraction * closed)


def test_the_import_takes_the_follow_off():
    rig = _rig()
    rig.lid_controls = (LidControl(EYE_L, upper=BoneId(7), upper_closed=_rot_x(40.0), upper_follow=(0.5, 0.5)), LidControl(EYE_R))
    down = replace(_eyes(6, gaze_y=[0.0, 0.0, 0.0, -0.8, -0.8, -0.8]),
                   raw_open={"L": np.array([0.3, 0.3, 0.3, 0.2, 0.2, 0.2]), "R": np.full(6, 0.2)})
    plan = _plan(n=6, eyes=down, rig=rig, lids=RANGE)
    left = _sample(plan, kinds.LID, (int(EYE_L), "blink")).values[-1]
    right = _sample(plan, kinds.LID, (int(EYE_R), "blink")).values[-1]
    assert left < right  # the right lid does not follow: it gets the whole lowering


def test_a_strength_above_hundred_scales_the_samples_and_survives_neu_rechnen():
    plan = _plan(n=3, weights=[[0.2], [0.4], [0.6]], bound={"mouthSmileLeft": LayerId(9)})
    src = csrc.CaptureSource("a.facemesh.npz", "ab", 30.0, 1, plan.frames, expressions=plan.expressions,
                             gains={"mouthSmileLeft": 1.5})
    animation, lid = compose.new_capture(Animation(fps=30.0, start=1, end=3), plan, src)
    smile, jaw = kinds.morph_channel(HEAD, 9), _sample(plan, kinds.JAW_OPEN).channel
    assert lay.value_at(animation, smile, 2, 0) == pytest.approx(60.0)
    assert lay.layer_value(animation.layer(lid), smile, 2) == pytest.approx(60.0)
    assert lay.value_at(animation, jaw, 2, 0) == 0.0
    half = animation.with_layer(replace(animation.layer(lid), weight=0.5))
    assert lay.value_at(half, smile, 2, 0) == pytest.approx(30.0)
    again = compose.replace_capture(animation, lid, plan, replace(src, gains={}))
    assert csrc.of(again.layer(lid)).gains == {"mouthSmileLeft": 1.5}


def test_the_source_reads_its_strengths_back_within_their_limits():
    src = csrc.CaptureSource("a", "b", 30.0, 1, gains={"mund": 7.0, "blick": 0.5})
    assert csrc.parse(src.to_text()).gains == {"mund": csrc.MAX_GAIN, "blick": 0.5}
    assert "gains" not in csrc.CaptureSource("a", "b", 30.0, 1).to_text()


def test_a_neutral_range_inside_a_blink_falls_back_to_the_usual_opening():
    raw = np.concatenate([np.full(10, 0.1), np.full(70, 0.3), np.zeros(10), np.full(10, 0.45)])
    assert lid_range.measure({"L": raw, "R": raw}, np.ones(100), np.arange(10))["L"][0] == 0.3
