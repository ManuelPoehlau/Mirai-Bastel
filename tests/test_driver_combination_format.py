"""AD-053 §5.5 (slice 4, CORE_V1_FREEZE §7.1 2026-12-30): the Core data of a combination corrective - `DriverSource`, a
`MorphDriver` with a second source and a rule, the `"morph"` source kind, no chains in either direction, and file
format 25 (written only when a driver uses one of the new parts; every other file text as before; a combination below 25
and every malformed one refused with the input unchanged)."""

from __future__ import annotations

import copy
import json

import pytest

import tests._bootstrap  # noqa: F401

from core import (DRIVER_COMBINE_RULES, BoneId, DriverSource, HistoryStack, LayerId, LayerKind, MorphDriver,
                  PointLayerInfo, Scene, VertexId)
from core.animation import Animation, AnimationLayer
from core.mesh import Mesh, MeshError
from core.operations import MeshDeltaCommand, record_mesh_change
from core.serialization import (ANIMATION_LAYER_FORMAT_VERSION, DRIVER_COMBINATION_FORMAT_VERSION, DRIVER_FORMAT_VERSION,
                                GAZE_FORMAT_VERSION, scene_from_dict, scene_from_json, scene_to_dict, scene_to_json)
from tests.test_mesh_change_journal import _grid, _snapshot

JAW = DriverSource("jaw_open", BoneId(1))


def _morph(lid, a=0.0, b=1.0) -> DriverSource:
    return DriverSource("morph", None, a, b, LayerId(int(lid)))


def _pair(lid, rule="product") -> MorphDriver:
    return MorphDriver("jaw_open", BoneId(1), 0.0, 1.0, None, _morph(lid, 0.25, 0.75), rule)


def _mesh(rule="product"):
    """Smile (plain), its combination corrective with the jaw, a skin layer."""
    mesh = _grid(2)
    smile = mesh.add_point_layer(PointLayerInfo("Smile"))
    fix = mesh.add_point_layer(PointLayerInfo("Smile offen", driver=_pair(smile, rule)))
    skin = mesh.add_point_layer(PointLayerInfo("Skin", LayerKind.WEIGHTS))
    for vid in mesh.all_vertex_ids():
        mesh.set_layer_value(fix, vid, (0.1, 0.0, 0.0))
    return mesh, smile, fix, skin


def _scene(mesh=None) -> Scene:
    scene = Scene()
    scene.mesh.load_state((_mesh()[0] if mesh is None else mesh).export_state())
    return scene


# -- the value --------------------------------------------------------------------------------------------------------


def test_the_rules_and_the_sources():
    assert DRIVER_COMBINE_RULES == ("product", "lowest")
    pair = _pair(3)
    assert pair.sources == (JAW, _morph(3, 0.25, 0.75))
    single = MorphDriver("jaw_open", BoneId(1))
    assert single.sources == (JAW,) and single.second is None and single.combine is None
    assert _pair(3) == _pair(3) and hash(_pair(3)) == hash(_pair(3))
    assert len({_pair(3), _pair(4), _pair(3, "lowest"), single}) == 4


@pytest.mark.parametrize("build", [
    lambda: DriverSource("morph", BoneId(1)),
    lambda: DriverSource("morph", BoneId(1), layer=LayerId(1)),
    lambda: DriverSource("morph", layer=1),
    lambda: DriverSource("morph", layer=VertexId(1)),
    lambda: DriverSource("morph", layer=LayerId(-1)),
    lambda: DriverSource("jaw_open"),
    lambda: DriverSource("jaw_open", BoneId(1), layer=LayerId(1)),
    lambda: MorphDriver("jaw_open", BoneId(1), combine="product"),
    lambda: MorphDriver("jaw_open", BoneId(1), second=JAW),
    lambda: MorphDriver("jaw_open", BoneId(1), second=JAW, combine="sum"),
    lambda: MorphDriver("jaw_open", BoneId(1), second=MorphDriver("lid_upper", BoneId(2)), combine="product"),
    lambda: MorphDriver("jaw_open", BoneId(1), second=JAW.to_dict(), combine="product"),
])
def test_impossible_records_are_refused(build):
    with pytest.raises(MeshError):
        build()


def test_the_file_form_a_plain_driver_keeps_its_four_keys():
    assert MorphDriver("jaw_open", BoneId(1)).to_dict() == {"kind": "jaw_open", "bone": 1, "a": 0.0, "b": 1.0}
    assert _pair(3).to_dict() == {
        "kind": "jaw_open", "bone": 1, "a": 0.0, "b": 1.0,
        "second": {"kind": "morph", "layer": 3, "a": 0.25, "b": 0.75}, "combine": "product"}
    gone = MorphDriver("morph")
    assert gone.to_dict() == {"kind": "morph", "layer": None, "a": 0.0, "b": 1.0}
    for driver in (_pair(3), _pair(0, "lowest"), gone, MorphDriver("morph", layer=LayerId(2), second=JAW, combine="lowest")):
        assert MorphDriver.from_dict(json.loads(json.dumps(driver.to_dict()))) == driver


# -- the mesh: no chains ------------------------------------------------------------------------------------------------


def test_no_chains_in_either_direction_and_a_refused_change_leaves_the_mesh():
    mesh, smile, fix, skin = _mesh()
    before = _snapshot(mesh)
    for lid, driver in (
        (smile, MorphDriver("jaw_open", BoneId(1))),  # a source gets a driver
        (smile, MorphDriver("morph", layer=smile)),  # itself
        (fix, MorphDriver("morph", layer=fix)),
        (fix, MorphDriver("morph", layer=skin)),  # no morph target
        (fix, MorphDriver("morph", layer=LayerId(99))),  # an id never given out
    ):
        with pytest.raises(MeshError):
            mesh.set_point_layer_info(lid, PointLayerInfo(mesh.point_layer_info(lid).name, driver=driver))
    with pytest.raises(MeshError):  # a new target on a driven one, and on the id it is about to get
        mesh.add_point_layer(PointLayerInfo("Kette", driver=MorphDriver("morph", layer=fix)))
    coming = LayerId(mesh.export_state()["layer_id_counter"])
    with pytest.raises(MeshError):
        mesh.add_point_layer(PointLayerInfo("Kette", driver=MorphDriver("morph", layer=coming)))
    assert _snapshot(mesh) == before
    assert mesh.add_point_layer(PointLayerInfo("frei")) == coming  # a refused add gives out no id


def test_a_deleted_source_is_dead_and_undo_brings_it_back():
    mesh, smile, fix, _ = _mesh()
    history = HistoryStack()
    before = _snapshot(mesh)
    delta, _ = record_mesh_change(mesh, lambda: mesh.remove_point_layer(smile))
    history.push(MeshDeltaCommand(mesh, delta, "delete"))
    assert mesh.point_layer_info(fix).driver == _pair(smile)  # the link stays, its source is dead
    again = Mesh.from_state(json.loads(json.dumps(mesh.export_state())))  # and it loads
    assert again.point_layer_info(fix).driver == _pair(smile)
    assert again.add_point_layer(PointLayerInfo("Neu")) != smile  # never another target under the old id
    history.undo()
    assert _snapshot(mesh) == before


def test_a_state_with_a_chain_is_refused_whole():
    mesh, smile, fix, skin = _mesh()
    good = mesh.export_state()
    target = _grid(1)
    before = _snapshot(target)
    for index, driver in ((0, MorphDriver("jaw_open", BoneId(1))), (1, MorphDriver("morph", layer=fix)),
                          (1, MorphDriver("morph", layer=skin)), (1, MorphDriver("morph", layer=LayerId(99)))):
        state = copy.deepcopy(good)
        state["point_layers"][index]["driver"] = driver.to_dict()
        with pytest.raises(MeshError):
            target.load_state(state)
    assert _snapshot(target) == before


# -- the file ---------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("driver", [_pair(1), _pair(1, "lowest"), MorphDriver("morph", layer=LayerId(1)),
                                    MorphDriver("gaze_up", BoneId(2), second=JAW, combine="product")])
def test_a_combination_writes_v25_and_round_trips_to_the_same_text(driver):
    mesh, smile, fix, _ = _mesh()
    assert smile == LayerId(1)
    mesh.set_point_layer_info(fix, PointLayerInfo("Smile offen", driver=driver))
    text = scene_to_json(_scene(mesh))
    assert json.loads(text)["version"] == DRIVER_COMBINATION_FORMAT_VERSION == 25
    again = scene_from_json(text)
    assert scene_to_json(again) == text and again.mesh.point_layer_info(fix).driver == driver


def test_other_files_keep_their_version_and_text():
    mesh, _, fix, _ = _mesh()
    mesh.set_point_layer_info(fix, PointLayerInfo("Smile offen", driver=MorphDriver("jaw_open", BoneId(1))))
    single = _scene(mesh)
    assert scene_to_dict(single)["version"] == DRIVER_FORMAT_VERSION
    assert not {"second", "combine", "layer"} & set(scene_to_dict(single)["objects"][0]["mesh"]["point_layers"][1]["driver"])
    single.animation = Animation(layers=(AnimationLayer(1, "Hand", "add"),), next_layer_id=2)
    assert scene_to_dict(single)["version"] == ANIMATION_LAYER_FORMAT_VERSION
    both = _scene()
    both.animation = single.animation
    assert scene_to_dict(both)["version"] == DRIVER_COMBINATION_FORMAT_VERSION
    assert scene_from_json(scene_to_json(both)).animation == single.animation


@pytest.mark.parametrize("version", [21, DRIVER_FORMAT_VERSION, GAZE_FORMAT_VERSION, ANIMATION_LAYER_FORMAT_VERSION])
def test_a_combination_below_25_refuses_the_file(version):
    mesh, smile, fix, _ = _mesh()
    for driver in (_pair(smile), MorphDriver("morph", layer=smile),
                   MorphDriver("jaw_open", BoneId(1), second=DriverSource("lid_upper", BoneId(2)), combine="lowest")):
        mesh.set_point_layer_info(fix, PointLayerInfo("Smile offen", driver=driver))
        data = json.loads(scene_to_json(_scene(mesh)))
        data["version"] = version
        text = json.dumps(data)
        with pytest.raises(ValueError, match="erst ab Version"):
            scene_from_dict(data)
        assert json.dumps(data) == text


GOOD = _pair(1).to_dict()


@pytest.mark.parametrize("bad", [
    {k: v for k, v in GOOD.items() if k != "combine"}, {k: v for k, v in GOOD.items() if k != "second"},
    {**GOOD, "combine": None}, {**GOOD, "combine": "sum"}, {**GOOD, "second": None}, {**GOOD, "second": GOOD},
    {**GOOD, "second": {**GOOD["second"], "bone": 1}}, {**GOOD, "second": {**GOOD["second"], "layer": True}},
    {**GOOD, "second": {**GOOD["second"], "layer": "1"}}, {**GOOD, "second": {**GOOD["second"], "layer": -1}},
    {**GOOD, "layer": 1}, {**GOOD, "third": {}}, {"kind": "morph", "bone": 1, "a": 0.0, "b": 1.0},
    {"kind": "jaw_open", "bone": None, "a": 0.0, "b": 1.0},
])
def test_a_malformed_combination_refuses_the_file(bad):
    data = json.loads(scene_to_json(_scene()))
    data["objects"][0]["mesh"]["point_layers"][1]["driver"] = bad
    with pytest.raises(ValueError):
        scene_from_dict(data)
