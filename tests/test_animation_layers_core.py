"""AD-053 §5.4: animation layers and sampled tracks in the Core (format 24, CORE_V1_FREEZE §7.1 2026-12-28) - contract
tests.

Pinned here: every value rule of `SampledTrack` / `AnimationLayer` / `Animation.layers` refused, the pure updates (a
sampled layer takes no keys, ids never reused, a channel weight of 1 is never stored), `remapped` on the base, the
layers' tracks, samples **and** channel weights with the dead-object rule - including two deleted objects meeting on one
dead channel -, the file shape (no keys without layers, both keys together), and format 24: written only with layer
data, byte-identical without, 2-25 read, layers below 24 and every malformed layer refused with the input unchanged.
"""

from __future__ import annotations

import copy
import json
from dataclasses import replace
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401

from core import Animation, AnimationLayer, Channel, Key, Mesh, ObjectId, SampledTrack, Scene, Track
from core.animation import MAX_SAMPLES, MAX_SOURCE_BYTES
from core.serialization import (ANIMATION_FORMAT_VERSION, ANIMATION_LAYER_FORMAT_VERSION, GAZE_FORMAT_VERSION,
                                scene_from_dict, scene_from_json, scene_to_dict, scene_to_json)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = [ROOT / "scenes" / name for name in ("Maus.mirai.json", "Gollum_Head_09_rigging_02.mirai.json")]

JAW = Channel("jaw.open", (7,))
SMILE = Channel("morph", (3,), ObjectId(1))
EXPR = Channel("expression", ("mouthRollLower",), ObjectId(1))


def _capture() -> AnimationLayer:
    return AnimationLayer(1, "Aufnahme", "replace", samples=(SampledTrack(JAW, 1, (0, 10, 20.5)),
                                                            SampledTrack(SMILE, 2, (5.0, 6.0))),
                          channel_weights=((SMILE, 0.5),), source='{"schema": "mirai-capture-source/1"}')


def _hand() -> AnimationLayer:
    return AnimationLayer(2, "Hand", "add", weight=0.5, tracks=(Track(JAW, (Key(2, 80.0, "linear"),)),))


def _anim() -> Animation:
    base = Animation().with_key(JAW, Key(1, 0))
    return replace(base, layers=(_capture(), _hand()), next_layer_id=3)


# -- SampledTrack -----------------------------------------------------------------------------------------------------


def test_a_sampled_track_converts_ints_normalizes_minus_zero_and_knows_its_end():
    s = SampledTrack(JAW, 5, [1, -0.0, 2.5])
    assert s.values == (1.0, 0.0, 2.5) and all(isinstance(v, float) for v in s.values)
    assert str(s.values[1]) == "0.0" and s.end == 7
    assert s.to_dict() == {"kind": "jaw.open", "ref": [7], "start": 5, "values": [1, 0, 2.5]}
    assert SampledTrack.from_dict(json.loads(json.dumps(s.to_dict()))) == s


@pytest.mark.parametrize("kwargs", [
    dict(values=()), dict(values=(1.0, float("nan"))), dict(values=(float("inf"),)), dict(values=(True,)),
    dict(values=("1",)), dict(start=1.5), dict(start=True), dict(values=5), dict(channel="jaw"),
])
def test_a_sampled_track_refuses_bad_values(kwargs):
    args = dict(channel=JAW, start=1, values=(1.0,))
    args.update(kwargs)
    with pytest.raises(ValueError):
        SampledTrack(**args)


def test_a_sampled_track_has_a_length_cap():
    SampledTrack(JAW, 1, (0.0,) * MAX_SAMPLES)
    with pytest.raises(ValueError, match="höchstens"):
        SampledTrack(JAW, 1, (0.0,) * (MAX_SAMPLES + 1))


@pytest.mark.parametrize("raw", [
    {"kind": "jaw.open", "ref": [7], "start": 1},
    {"kind": "jaw.open", "ref": [7], "start": 1, "values": [1], "keys": []},
    {"kind": "jaw.open", "ref": [7], "start": 1, "values": "1"},
    {"kind": "jaw.open", "ref": 7, "start": 1, "values": [1]},
    {"kind": "morph", "ref": [3], "object": None, "start": 1, "values": [1]},
    {"kind": "morph", "ref": [3], "dead_object": False, "start": 1, "values": [1]},
])
def test_a_sampled_track_file_entry_is_strict(raw):
    with pytest.raises(ValueError):
        SampledTrack.from_dict(raw)


# -- AnimationLayer ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("kwargs", [
    dict(id=0), dict(id=-1), dict(id=1.0), dict(id=True), dict(name=None), dict(mode="multiply"), dict(mode="Add"),
    dict(weight=1.5), dict(weight=-0.1), dict(weight=float("nan")), dict(weight=True), dict(muted=1),
    dict(outside="loop"), dict(tracks=(Track(JAW, (Key(1, 1),)),), samples=(SampledTrack(JAW, 1, (1,)),)),
    dict(tracks=(Track(JAW, (Key(1, 1),)), Track(JAW, (Key(2, 1),)))),
    dict(samples=(SampledTrack(JAW, 1, (1,)), SampledTrack(JAW, 9, (1,)))),
    dict(channel_weights=((JAW, 0.5), (JAW, 0.2))), dict(channel_weights=((JAW, 2.0),)),
    dict(channel_weights=((JAW,),)), dict(channel_weights=(("jaw", 0.5),)), dict(source=None),
    dict(source="x" * (MAX_SOURCE_BYTES + 1)), dict(source="ä" * (MAX_SOURCE_BYTES // 2 + 1)),
    dict(tracks=("track",)), dict(samples=(Track(JAW, (Key(1, 1),)),)),
])
def test_a_layer_refuses_bad_values(kwargs):
    args = dict(id=1, name="L", mode="add")
    args.update(kwargs)
    with pytest.raises(ValueError):
        AnimationLayer(**args)


def test_dead_channels_may_meet_in_a_layer_like_in_the_base():
    dead = Channel("morph", (3,), None, dead_object=True)
    layer = AnimationLayer(1, "A", "replace", samples=(SampledTrack(dead, 1, (1,)), SampledTrack(dead, 1, (2,))),
                           channel_weights=((dead, 0.5), (dead, 0.0)))
    assert len(layer.samples) == 2 and len(layer.channel_weights) == 2


def test_a_layer_with_samples_takes_no_keys_and_a_keyed_layer_edits_like_the_base():
    with pytest.raises(ValueError, match="Aufnahme-Ebene"):
        _capture().with_key(JAW, Key(1, 1.0))
    hand = _hand().with_key(JAW, Key(5, 10.0)).with_key(JAW, Key(2, 70.0, "smooth")).with_key(SMILE, Key(1, 3.0))
    assert [k.frame for k in hand.track(JAW).keys] == [2, 5] and hand.track(JAW).key_at(2).value == 70.0
    assert hand.channels() == (JAW, SMILE)
    hand = hand.without_key(JAW, 2).without_key(JAW, 5)
    assert hand.track(JAW) is None and hand.channels() == (SMILE,)
    with pytest.raises(ValueError):
        hand.without_key(JAW, 5)
    with pytest.raises(ValueError):
        hand.with_key(Channel("morph", (3,), None, dead_object=True), Key(1, 1.0))


def test_a_channel_weight_of_one_is_never_stored():
    layer = _capture()
    assert layer.channel_weight(SMILE) == 0.5 and layer.channel_weight(JAW) == 1.0
    layer = layer.with_channel_weight(JAW, 0.0).with_channel_weight(SMILE, 0.25)
    assert layer.channel_weights == ((SMILE, 0.25), (JAW, 0.0))
    assert layer.with_channel_weight(SMILE, 1.0).with_channel_weight(JAW, 1).channel_weights == ()
    with pytest.raises(ValueError):
        layer.with_channel_weight(JAW, 1.01)


# -- Animation.layers -------------------------------------------------------------------------------------------------


def test_layer_ids_are_unique_below_next_layer_id_and_never_reused():
    with pytest.raises(ValueError, match="doppelt"):
        Animation(layers=(_capture(), replace(_hand(), id=1)), next_layer_id=3)
    with pytest.raises(ValueError, match="next_layer_id"):
        Animation(layers=(_capture(),), next_layer_id=1)
    with pytest.raises(ValueError):
        Animation(next_layer_id=0)
    with pytest.raises(ValueError):
        Animation(layers=("layer",), next_layer_id=2)
    a = Animation().with_new_layer("Aufnahme", "replace").with_new_layer("Hand", "add", weight=0.5)
    assert [layer.id for layer in a.layers] == [1, 2] and a.next_layer_id == 3
    a = a.without_layer(1)
    assert a.layer(1) is None and a.next_layer_id == 3
    a = a.with_new_layer("Hand 2", "add")
    assert [layer.id for layer in a.layers] == [2, 3]
    a = a.with_layer(replace(a.layer(2), muted=True))
    assert a.layer(2).muted and [layer.id for layer in a.layers] == [2, 3]
    with pytest.raises(ValueError):
        a.with_layer(replace(a.layer(2), id=9))
    with pytest.raises(ValueError):
        a.without_layer(1)


def test_remapped_maps_base_tracks_layer_tracks_samples_and_channel_weights():
    a = _anim()
    hand = a.layer(2).with_key(SMILE, Key(4, 1.0))
    a = a.with_layer(hand)
    out = a.remapped({ObjectId(1): ObjectId(7)})
    seven = Channel("morph", (3,), ObjectId(7))
    assert out.layer(1).sample(seven).values == (5.0, 6.0)
    assert out.layer(1).channel_weight(seven) == 0.5
    assert out.layer(2).track(seven).keys == (Key(4, 1.0),)
    assert out.layer(1).sample(JAW) == a.layer(1).sample(JAW)
    gone = a.remapped({})
    dead = Channel("morph", (3,), None, dead_object=True)
    assert gone.layer(1).sample(dead) is not None and gone.layer(1).channel_weight(dead) == 0.5
    assert gone.layer(2).track(dead) is not None


def test_two_deleted_objects_meet_on_one_dead_channel_in_samples_and_channel_weights():
    one, two = Channel("morph", (3,), ObjectId(1)), Channel("morph", (3,), ObjectId(2))
    layer = AnimationLayer(1, "A", "replace", samples=(SampledTrack(one, 1, (1,)), SampledTrack(two, 1, (2,))),
                           channel_weights=((one, 0.5), (two, 0.25)))
    a = Animation(layers=(layer,), next_layer_id=2)
    out = a.remapped({})
    assert [s.values for s in out.layer(1).samples] == [(1.0,), (2.0,)]
    assert [w for _c, w in out.layer(1).channel_weights] == [0.5, 0.25]
    text = scene_to_json(_scene(out))
    assert scene_from_json(text).animation == out


# -- the file ---------------------------------------------------------------------------------------------------------


def _scene(animation: Animation | None) -> Scene:
    scene = Scene()
    scene.mesh.add_vertex((0.0, 0.0, 0.0))
    scene.add_object(Mesh(), name="Zwei")
    scene.animation = animation
    return scene


def test_the_layer_shape():
    data = scene_to_dict(_scene(_anim()))
    assert data["version"] == ANIMATION_LAYER_FORMAT_VERSION == 24
    raw = data["animation"]
    assert list(raw) == ["fps", "start", "end", "loop", "tracks", "layers", "next_layer_id"]
    assert raw["next_layer_id"] == 3
    assert raw["layers"][0] == {
        "id": 1, "name": "Aufnahme", "mode": "replace", "weight": 1.0, "muted": False, "outside": "none",
        "tracks": [],
        "samples": [{"kind": "jaw.open", "ref": [7], "start": 1, "values": [0, 10, 20.5]},
                    {"kind": "morph", "ref": [3], "object": 1, "start": 2, "values": [5, 6]}],
        "channel_weights": [{"kind": "morph", "ref": [3], "object": 1, "weight": 0.5}],
        "source": '{"schema": "mirai-capture-source/1"}',
    }
    assert raw["layers"][1]["tracks"] == [{"kind": "jaw.open", "ref": [7], "keys": [[2, 80.0, "linear"]]}]


def test_round_trip_is_text_identical_and_equal():
    text = scene_to_json(_scene(_anim()))
    loaded = scene_from_json(text)
    assert loaded.animation == _anim()
    assert scene_to_json(loaded) == text


def test_without_layers_the_text_and_the_version_stay_as_before():
    plain = _scene(Animation().with_key(JAW, Key(1, 0)))
    data = scene_to_dict(plain)
    assert data["version"] == ANIMATION_FORMAT_VERSION and "layers" not in data["animation"]
    plain.animation = _anim()
    plain.animation = Animation().with_key(JAW, Key(1, 0))  # an Undo back to the layer-free value
    assert scene_to_dict(plain) == data


def test_an_id_once_given_out_keeps_format_24_even_without_layers():
    a = _anim().without_layer(1).without_layer(2)
    data = scene_to_dict(_scene(a))
    assert data["version"] == 24 and data["animation"]["layers"] == [] and data["animation"]["next_layer_id"] == 3
    assert scene_from_dict(json.loads(json.dumps(data))).animation == a


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.name)
def test_existing_fixtures_are_written_unchanged(path):
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    data = json.loads(path.read_text(encoding="utf-8"))
    data.pop("view", None)
    text = json.dumps(data, indent=2)
    assert json.dumps(json.loads(scene_to_json(scene_from_json(text))), indent=2) == text


def test_versions_2_to_25_read_and_layers_below_24_are_refused():
    layered = json.loads(scene_to_json(_scene(_anim())))
    plain = json.loads(scene_to_json(_scene(Animation().with_key(JAW, Key(1, 0)))))
    for version in range(ANIMATION_FORMAT_VERSION, 27):
        data = copy.deepcopy(plain)
        data["version"] = version
        assert scene_from_dict(data).animation.tracks
    for version in range(ANIMATION_FORMAT_VERSION, ANIMATION_LAYER_FORMAT_VERSION):
        data = copy.deepcopy(layered)
        data["version"] = version
        before = copy.deepcopy(data)
        with pytest.raises(ValueError, match="Ebenen erst ab Version 24"):
            scene_from_dict(data)
        assert data == before
    assert GAZE_FORMAT_VERSION + 1 == ANIMATION_LAYER_FORMAT_VERSION
    layered["version"] = 27
    with pytest.raises(ValueError):
        scene_from_dict(layered)


def _set(path: list, value):
    def apply(raw):
        node = raw["animation"]
        for step in path[:-1]:
            node = node[step]
        if value is _DELETE:
            del node[path[-1]]
        else:
            node[path[-1]] = value
    return apply


_DELETE = object()


@pytest.mark.parametrize("change", [
    _set(["layers"], _DELETE), _set(["next_layer_id"], _DELETE), _set(["next_layer_id"], 1), _set(["next_layer_id"], 2),
    _set(["next_layer_id"], "3"), _set(["layers"], {}), _set(["layers", 0, "id"], 2), _set(["layers", 0, "id"], 3),
    _set(["layers", 0, "mode"], "mix"), _set(["layers", 0, "weight"], 2), _set(["layers", 0, "muted"], "no"),
    _set(["layers", 0, "outside"], None), _set(["layers", 0, "source"], 5), _set(["layers", 0, "source"], _DELETE),
    _set(["layers", 0, "extra"], 1), _set(["layers", 0, "tracks"], [{"kind": "jaw.open", "ref": [7], "keys": [[1, 1.0, "linear"]]}]),
    _set(["layers", 0, "samples", 0, "values"], []), _set(["layers", 0, "samples", 0, "values"], [1, None]),
    _set(["layers", 0, "samples", 1], {"kind": "jaw.open", "ref": [7], "start": 9, "values": [1]}),
    _set(["layers", 0, "samples", 1, "object"], None),
    _set(["layers", 0, "channel_weights", 0, "weight"], -1), _set(["layers", 0, "channel_weights", 0, "weight"], _DELETE),
    _set(["layers", 0, "channel_weights"], [{"kind": "jaw.open", "ref": [7], "weight": 0.1},
                                            {"kind": "jaw.open", "ref": [7], "weight": 0.2}]),
    _set(["layers", 1, "samples"], [{"kind": "jaw.open", "ref": [7], "start": 1, "values": [1]}]),
])
def test_malformed_layers_refuse_the_file_and_leave_the_input_untouched(change):
    data = json.loads(scene_to_json(_scene(_anim())))
    change(data)
    before = copy.deepcopy(data)
    with pytest.raises(ValueError):
        scene_from_dict(data)
    assert data == before
