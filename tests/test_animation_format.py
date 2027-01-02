"""AD-046 §5: scene format v20, `"animation"` (CORE_V1_FREEZE §7.1 2026-12-05, Manu „E1–E5 wie empfohlen“) - contract
tests (§8.5).

Pinned here: the shape of §5.1, a round trip text-identical, the version by content (no animation → today's version and
the same text; any `Animation`, an empty one too, → 20), versions 2-19 read with `"animation": null`, a non-null
`"animation"` below 20 and every malformed value refuse the file with the input unchanged, an unknown kind is kept
through load and save (D7), the dead-object marker round-trips, and `replace_scene` remaps object references (E3).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401

from core import Animation, Channel, Key, Mesh, ObjectId, Scene, Track
from core.serialization import (ANIMATION_FORMAT_VERSION, FORMAT_VERSION, JAW_CONTROL_FORMAT_VERSION, scene_from_dict,
                                scene_from_json, scene_to_dict, scene_to_json)
from mirai.scene_objects import replace_scene

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = [ROOT / "scenes" / name for name in ("Maus.mirai.json", "Gollum_Head_09_rigging_02.mirai.json")]

JAW = Channel("jaw.open", (7,))


def _scene(animation: Animation | None) -> Scene:
    scene = Scene()
    scene.mesh.add_vertex((0.0, 0.0, 0.0))
    scene.add_object(Mesh(), name="Zwei")
    scene.animation = animation
    return scene


def _anim() -> Animation:
    morph = Channel("morph", (3,), ObjectId(1))
    return (Animation().with_key(JAW, Key(1, 0)).with_key(JAW, Key(12, 70, "smooth")).with_key(JAW, Key(24, 0, "linear"))
            .with_key(morph, Key(1, 0, "linear")).with_key(morph, Key(24, 100, "linear")))


def _core_text(path: Path) -> str:
    data = json.loads(path.read_text(encoding="utf-8"))
    data.pop("view", None)
    return json.dumps(data, indent=2)


def test_the_shape_of_5_1():
    data = scene_to_dict(_scene(_anim()))
    assert data["version"] == ANIMATION_FORMAT_VERSION == 20
    assert data["animation"] == {
        "fps": 24.0, "start": 1, "end": 48, "loop": False,
        "tracks": [
            {"kind": "jaw.open", "ref": [7], "keys": [[1, 0.0, "smooth"], [12, 70.0, "smooth"], [24, 0.0, "linear"]]},
            {"kind": "morph", "ref": [3], "object": 1, "keys": [[1, 0.0, "linear"], [24, 100.0, "linear"]]},
        ],
    }


def test_round_trip_is_text_identical_and_equal():
    text = scene_to_json(_scene(_anim()))
    loaded = scene_from_json(text)
    assert loaded.animation == _anim()
    assert scene_to_json(loaded) == text
    # ints in a hand-written file load as floats and are written as floats from then on
    data = json.loads(text)
    data["animation"]["tracks"][0]["keys"][1][1] = 70
    data["animation"]["fps"] = 24
    assert scene_from_dict(data).animation == _anim()


def test_no_animation_keeps_the_version_and_the_text():
    scene = _scene(None)
    data = scene_to_dict(scene)
    assert data["version"] == FORMAT_VERSION and data["animation"] is None
    scene.animation = Animation()  # an empty animation is still written at 20 (§3.1)
    empty = scene_to_dict(scene)
    assert empty["version"] == 20 and empty["animation"]["tracks"] == []
    assert scene_from_dict(json.loads(json.dumps(empty))).animation == Animation()
    scene.animation = None
    assert scene_to_dict(scene) == data


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.name)
def test_existing_fixtures_are_written_unchanged(path):
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    text = _core_text(path)
    loaded = scene_from_json(text)
    assert loaded.animation is None
    assert json.dumps(json.loads(scene_to_json(loaded)), indent=2) == text
    assert json.loads(text)["version"] <= JAW_CONTROL_FORMAT_VERSION


def test_versions_2_to_19_read_with_null_and_refuse_animation_below_20():
    plain = scene_to_dict(_scene(None))
    for version in range(2, 27):
        data = copy.deepcopy(plain)
        data["version"] = version
        assert scene_from_dict(data).animation is None
    animated = json.loads(scene_to_json(_scene(_anim())))
    for version in range(2, 20):
        data = copy.deepcopy(animated)
        data["version"] = version
        with pytest.raises(ValueError, match="animation"):
            scene_from_dict(data)
    animated["version"] = 27  # 26: eye wrap (AD-039 §29); 25: combination drivers (AD-053); 24: animation layers (AD-053); 23: gaze correctives / lid follow (AD-048); 22: morph drivers (AD-045)
    with pytest.raises(ValueError):
        scene_from_dict(animated)


def test_an_unknown_kind_survives_load_and_save():
    future = Channel("cloth.wind", ("strength", 2))
    scene = _scene(Animation().with_key(future, Key(5, 0.25)))
    text = scene_to_json(scene)
    assert scene_to_json(scene_from_json(text)) == text
    assert scene_from_json(text).animation.track(future).keys == (Key(5, 0.25),)


def test_the_dead_object_marker_round_trips():
    dead = Channel("morph", (3,), None, dead_object=True)
    scene = _scene(Animation(tracks=(Track(dead, (Key(1, 5),)), Track(dead, (Key(1, 6),)))))
    data = scene_to_dict(scene)
    assert data["animation"]["tracks"][0] == {"kind": "morph", "ref": [3], "dead_object": True, "keys": [[1, 5.0, "smooth"]]}
    assert scene_from_dict(json.loads(json.dumps(data))).animation == scene.animation


def _break(path: list, value):
    def apply(data):
        node = data["animation"]
        for step in path[:-1]:
            node = node[step]
        if value is _DELETE:
            del node[path[-1]]
        else:
            node[path[-1]] = value
    return apply


_DELETE = object()


@pytest.mark.parametrize("damage", [
    _break(["fps"], 0),
    _break(["fps"], "24"),
    _break(["fps"], _DELETE),
    _break(["start"], 100),
    _break(["loop"], 0),
    _break(["extra"], 1),
    _break(["tracks"], {}),
    _break(["tracks", 0, "kind"], ""),
    _break(["tracks", 0, "ref"], [True]),
    _break(["tracks", 0, "ref"], 7),
    _break(["tracks", 0, "keys"], []),
    _break(["tracks", 0, "keys", 1, 0], 1),  # frames not increasing
    _break(["tracks", 0, "keys", 1, 0], 12.0),
    _break(["tracks", 0, "keys", 1, 1], None),
    _break(["tracks", 0, "keys", 1, 2], "bezier"),
    _break(["tracks", 0, "keys", 1], [12, 70]),
    _break(["tracks", 1, "object"], None),
    _break(["tracks", 1, "object"], True),
    _break(["tracks", 1, "dead_object"], True),  # with an object
    _break(["tracks", 0, "dead_object"], False),  # written only as true
    _break(["tracks", 0, "extra"], 1),
])
def test_malformed_animation_refuses_the_file_with_the_input_unchanged(damage):
    data = json.loads(scene_to_json(_scene(_anim())))
    damage(data)
    before = copy.deepcopy(data)
    with pytest.raises(ValueError):
        scene_from_dict(data)
    assert data == before


def test_a_channel_twice_refuses_the_file():
    data = json.loads(scene_to_json(_scene(_anim())))
    data["animation"]["tracks"].append(copy.deepcopy(data["animation"]["tracks"][0]))
    with pytest.raises(ValueError, match="doppelt"):
        scene_from_dict(data)


# -- replace_scene (the app's load, §3.4 / E3) -----------------------------------------------------------------------


def test_replace_scene_remaps_object_references_and_marks_missing_ones_dead():
    file_scene = _scene(None)
    second = ObjectId(1)
    assert second in file_scene.objects
    gone = Channel("morph", (4,), ObjectId(9))  # an object deleted before the save
    file_scene.animation = _anim().with_key(gone, Key(3, 30))
    loaded = scene_from_json(scene_to_json(file_scene))
    target = Scene()
    target.add_object(Mesh(), name="alt")  # the session's ids run on: the file's ids are not the new ones
    replace_scene(target, loaded)
    new_second = next(oid for oid, obj in target.objects.items() if obj.name == "Zwei")
    assert new_second != second
    channels = [t.channel for t in target.animation.tracks]
    assert channels == [JAW, Channel("morph", (3,), new_second), Channel("morph", (4,), None, dead_object=True)]
    assert [t.keys for t in target.animation.tracks] == [t.keys for t in loaded.animation.tracks]


def test_replace_scene_without_animation_keeps_none():
    target = Scene()
    target.animation = _anim()
    replace_scene(target, scene_from_json(scene_to_json(_scene(None))))
    assert target.animation is None
