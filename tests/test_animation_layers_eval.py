"""AD-053 §5.4 / §7 (slice 3): the layer-aware evaluation in `mirai.animation.layers` - pure, no app.

The formulas: replace `v += W·(s − v)`, add `v += W·a`, `W = weight · channel_weight`; the base or the kind's rest value
underneath (never the control's current value); muted layers and samples outside their frames under ``none`` skipped;
the keying formula `a = (desired − below) / W` (the AD's worked example: below 20, W 0.5, desired 60 → a = 80)."""

from __future__ import annotations

import pytest

import tests._bootstrap  # noqa: F401
from core.animation import Animation, AnimationLayer, Channel, Key, SampledTrack, Track
from core.ids import ObjectId
from mirai.animation import layers as lay

JAW = Channel("jaw.open", (1,))
LID = Channel("lid", (5, "blink"))
EXPR = Channel("expression", ("mouthSmileLeft",), object=ObjectId(3))


def _keys(*pairs) -> tuple:
    return tuple(Key(f, v, "linear") for f, v in pairs)


def _anim(base=(), layers=(), next_id=None) -> Animation:
    next_id = (max([layer.id for layer in layers], default=0) + 1) if next_id is None else next_id
    return Animation(fps=24.0, start=1, end=100, tracks=tuple(base), layers=tuple(layers), next_layer_id=next_id)


def _capture(values, start=1, **kw) -> AnimationLayer:
    return AnimationLayer(id=kw.pop("id", 1), name="Aufnahme", mode="replace",
                          samples=(SampledTrack(JAW, start, tuple(values)),), **kw)


def _hand(keys, **kw) -> AnimationLayer:
    return AnimationLayer(id=kw.pop("id", 2), name="Hand", mode="add", tracks=(Track(JAW, keys),), **kw)


# -- the order and the two formulas -----------------------------------------------------------------------------------


def test_rest_value_under_a_replace_layer_at_full_weight_is_replaced():
    a = _anim(layers=(_capture([10, 30, 50]),))
    assert lay.value_at(a, JAW, 2, rest=0.0) == 30


def test_replace_at_half_weight_mixes_with_the_base_not_the_control():
    base = Track(JAW, _keys((1, 40), (100, 40)))
    a = _anim(base=(base,), layers=(_capture([80, 80, 80], weight=0.5),))
    assert lay.value_at(a, JAW, 2, rest=0.0) == pytest.approx(60.0)  # 40 + 0.5 · (80 − 40)


def test_add_layer_adds_its_weighted_value_on_top_of_what_is_below():
    a = _anim(layers=(_capture([20, 20, 20]), _hand(_keys((1, 10), (3, 10)), weight=0.5)))
    assert lay.value_at(a, JAW, 2, rest=0.0) == pytest.approx(25.0)  # 20 + 0.5 · 10


def test_layer_order_matters_replace_on_top_erases_the_add_below():
    hand = _hand(_keys((1, 10)), id=1)
    cap = _capture([20, 20, 20], id=2)
    a = _anim(layers=(hand, cap))
    assert lay.value_at(a, JAW, 2, rest=0.0) == 20.0  # (0 + 10) replaced by 20
    b = _anim(layers=(cap, _hand(_keys((1, 10)), id=1)))
    assert lay.value_at(b, JAW, 2, rest=0.0) == 30.0


def test_channel_weight_multiplies_the_layer_weight():
    cap = _capture([100, 100, 100], weight=0.5, channel_weights=((JAW, 0.5),))
    a = _anim(layers=(cap,))
    assert lay.value_at(a, JAW, 2, rest=0.0) == pytest.approx(25.0)


def test_muted_layer_and_weight_zero_have_no_effect():
    a = _anim(layers=(_capture([90, 90, 90], muted=True),))
    assert lay.value_at(a, JAW, 2, rest=7.0) == 7.0
    b = _anim(layers=(_capture([90, 90, 90], weight=0.0),))
    assert lay.value_at(b, JAW, 2, rest=7.0) == 7.0
    c = _anim(layers=(_capture([90, 90, 90], channel_weights=((JAW, 0.0),)),))
    assert lay.value_at(c, JAW, 2, rest=7.0) == 7.0


def test_outside_none_leaves_other_frames_alone_and_hold_keeps_the_ends():
    none = _anim(layers=(_capture([10, 20], start=5),))
    assert lay.value_at(none, JAW, 4, rest=3.0) == 3.0
    assert lay.value_at(none, JAW, 7, rest=3.0) == 3.0
    hold = _anim(layers=(_capture([10, 20], start=5, outside="hold"),))
    assert lay.value_at(hold, JAW, 1, rest=3.0) == 10.0
    assert lay.value_at(hold, JAW, 99, rest=3.0) == 20.0


def test_two_takes_each_act_on_their_own_frames():
    first = _capture([10, 10, 10], start=1, id=1)
    second = AnimationLayer(id=2, name="Aufnahme 2", mode="replace", samples=(SampledTrack(JAW, 11, (50, 50)),))
    a = _anim(layers=(first, second))
    assert lay.value_at(a, JAW, 2, rest=0.0) == 10.0
    assert lay.value_at(a, JAW, 12, rest=0.0) == 50.0
    assert lay.value_at(a, JAW, 6, rest=0.0) == 0.0


def test_fractional_frame_between_two_samples_is_linear():
    sample = SampledTrack(JAW, 1, (0.0, 10.0))
    assert lay.sample_at(sample, 1.25, "none") == pytest.approx(2.5)


def test_below_stops_under_the_given_layer():
    a = _anim(layers=(_capture([20, 20, 20]), _hand(_keys((1, 10)), weight=0.5)))
    assert lay.value_at(a, JAW, 2, rest=0.0, below=2) == 20.0
    assert lay.value_at(a, JAW, 2, rest=0.0, below=1) == 0.0


# -- keying (SO-1.1) --------------------------------------------------------------------------------------------------


def test_the_worked_example_below_20_weight_half_desired_60_stores_80():
    hand = AnimationLayer(id=2, name="Hand", mode="add", weight=0.5)
    assert lay.key_value(hand, JAW, 60.0, 20.0) == pytest.approx(80.0)
    keyed = hand.with_key(JAW, Key(2, 80.0, "linear"))
    a = _anim(layers=(_capture([20, 20, 20]), keyed))
    assert lay.value_at(a, JAW, 2, rest=0.0) == pytest.approx(60.0)


def test_a_keyed_replace_layer_stores_what_reaches_the_desired_value():
    layer = AnimationLayer(id=1, name="Ersatz", mode="replace", weight=0.25)
    stored = lay.key_value(layer, JAW, 60.0, 20.0)
    a = _anim(base=(Track(JAW, _keys((1, 20))),), layers=(layer.with_key(JAW, Key(2, stored, "linear")),))
    assert lay.value_at(a, JAW, 2, rest=0.0) == pytest.approx(60.0)


@pytest.mark.parametrize("layer, text", [
    (AnimationLayer(id=1, name="Aufnahme", mode="replace", samples=(SampledTrack(JAW, 1, (1,)),)), "Aufnahme-Ebene"),
    (AnimationLayer(id=1, name="Hand", mode="add", muted=True), "stumm"),
    (AnimationLayer(id=1, name="Hand", mode="add", weight=0.0), "Stärke 0"),
    (AnimationLayer(id=1, name="Hand", mode="add", channel_weights=((JAW, 0.0),)), "Stärke 0"),
])
def test_key_refusals(layer, text):
    assert text in lay.key_refusal(layer, JAW)
    if not layer.samples:
        with pytest.raises(ValueError):
            lay.key_value(layer, JAW, 1.0, 0.0)


def test_a_usable_layer_has_no_refusal():
    assert lay.key_refusal(AnimationLayer(id=1, name="Hand", mode="add", weight=0.3), JAW) is None


# -- channels and data ------------------------------------------------------------------------------------------------


def test_channels_lists_base_then_layers_once():
    base = Track(LID, _keys((1, 5)))
    a = _anim(base=(base,), layers=(
        AnimationLayer(id=1, name="Aufnahme", mode="replace",
                       samples=(SampledTrack(JAW, 1, (1,)), SampledTrack(EXPR, 1, (2,)), SampledTrack(LID, 1, (3,)))),
        _hand(_keys((1, 1)))))
    assert lay.channels(a) == (LID, JAW, EXPR)


def test_has_data_sees_a_muted_layer_too():
    a = _anim(layers=(_capture([1], muted=True),))
    assert lay.has_data(a, JAW)
    assert not lay.has_data(a, LID)
    assert not lay.has_data(None, JAW)


def test_a_dead_base_track_is_not_evaluated():
    dead = Channel("morph", (4,), object=None, dead_object=True)
    a = _anim(base=(Track(dead, _keys((1, 50))),))
    assert lay.value_at(a, dead, 1, rest=0.0) == 0.0


def test_the_index_follows_a_new_animation_value():
    a = _anim(layers=(_capture([10, 10, 10]),))
    assert lay.value_at(a, JAW, 2, rest=0.0) == 10.0
    b = a.with_layer(_capture([30, 30, 30]))
    assert lay.value_at(b, JAW, 2, rest=0.0) == 30.0
    assert lay.value_at(a, JAW, 2, rest=0.0) == 10.0
