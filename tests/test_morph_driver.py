"""AD-045 slice 2 (§14, CORE_V1_FREEZE §7.1 2026-12-07): the data of „a target follows a source“.

Contract tests for `MorphDriver` and `PointLayerInfo.driver` (construction and validation, equality / hashing, a
VECTOR layer only), the journal (link / unlink as one Undo step, Redo exact, the watch names the layers), the state
round trip, topology operations keeping the layer info, and the file (format 22 only with a driver - 20 is animation,
21 paint channels -, every other file unchanged, a driver below 22 and every malformed driver refused, a dead bone
loads). The copies through the app live in `test_morph_driver_copies.py`.
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401

from core import DRIVER_KINDS, BoneId, HistoryStack, LayerKind, MorphDriver, PointLayerInfo, Scene, VertexId
from core.mesh import Mesh, MeshError
from core.operations import MeshDeltaCommand, record_mesh_change
from core.serialization import (
    ANIMATION_FORMAT_VERSION, DRIVER_FORMAT_VERSION, JAW_CONTROL_FORMAT_VERSION, PAINT_CHANNEL_FORMAT_VERSION,
    scene_from_dict, scene_from_json, scene_to_dict, scene_to_json,
)
from tests.mesh_invariants import assert_layer_invariants, assert_mesh_invariants
from tests.test_mesh_change_journal import _grid, _random_op, _snapshot

GOLLUM = Path(__file__).resolve().parents[1] / "scenes" / "Gollum_Head_09_rigging_02.mirai.json"
LID_L = MorphDriver("lid_upper", BoneId(2))
JAW = MorphDriver("jaw_open", BoneId(1), 0.25, 0.75)


def _driven(n: int = 3, driver: MorphDriver | None = LID_L) -> tuple[Mesh, object, object]:
    """A grid with a driven target (dense offsets), an undriven one and a weights layer."""
    mesh = _grid(n)
    driven = mesh.add_point_layer(PointLayerInfo("Lid zu L", driver=driver))
    plain = mesh.add_point_layer(PointLayerInfo("Smile"))
    skin = mesh.add_point_layer(PointLayerInfo("Skin", LayerKind.WEIGHTS))
    rng = random.Random(3)
    for vid in mesh.all_vertex_ids():
        mesh.set_layer_value(driven, vid, (rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)))
        mesh.set_layer_value(plain, vid, (rng.uniform(-1, 1), 0.0, 0.0))
        mesh.set_layer_value(skin, vid, ((1, 0.5),))
    return mesh, driven, plain


# -- the value --------------------------------------------------------------------------------------------------------


def test_the_kinds_are_the_three_sources_of_section_4_1():
    assert DRIVER_KINDS[:3] == ("jaw_open", "lid_upper", "lid_lower")  # then AD-048's gaze kinds (test_gaze_format.py)


def test_defaults_conversion_and_one_spelling_of_zero():
    d = MorphDriver("lid_lower", BoneId(7))
    assert (d.kind, d.bone, d.a, d.b) == ("lid_lower", BoneId(7), 0.0, 1.0)
    e = MorphDriver("jaw_open", BoneId(0), 0, 1)
    assert type(e.a) is float and type(e.b) is float
    z = MorphDriver("jaw_open", BoneId(0), -0.0, 0.5)
    assert math.copysign(1.0, z.a) == 1.0


def test_equality_and_hashing_of_the_frozen_value():
    assert MorphDriver("lid_upper", BoneId(2)) == LID_L
    assert hash(MorphDriver("lid_upper", BoneId(2), 0, 1)) == hash(LID_L)
    assert len({LID_L, MorphDriver("lid_upper", BoneId(2)), JAW}) == 2
    assert LID_L != MorphDriver("lid_upper", BoneId(3)) != MorphDriver("lid_lower", BoneId(3))
    with pytest.raises(AttributeError):
        LID_L.bone = BoneId(4)  # type: ignore[misc]


@pytest.mark.parametrize("args", [
    ("blink", BoneId(1)), ("", BoneId(1)), (None, BoneId(1)),
    ("jaw_open", 1), ("jaw_open", VertexId(1)), ("jaw_open", True), ("jaw_open", BoneId(-1)),
    ("jaw_open", BoneId(1), True, 1.0), ("jaw_open", BoneId(1), "0", 1.0), ("jaw_open", BoneId(1), 0.0, None),
    ("jaw_open", BoneId(1), math.nan, 1.0), ("jaw_open", BoneId(1), 0.0, math.inf),
    ("jaw_open", BoneId(1), -0.1, 1.0), ("jaw_open", BoneId(1), 0.0, 1.1), ("jaw_open", BoneId(1), 0.5, 0.5),
    ("jaw_open", BoneId(1), 0.6, 0.4),
])
def test_invalid_drivers_are_refused(args):
    with pytest.raises(MeshError):
        MorphDriver(*args)


def test_a_driver_only_on_a_vector_layer():
    assert PointLayerInfo("T").driver is None
    assert PointLayerInfo("T", LayerKind.VECTOR, "zero", LID_L).driver is LID_L  # positional, the fourth field
    with pytest.raises(MeshError):
        PointLayerInfo("Skin", LayerKind.WEIGHTS, driver=LID_L)
    with pytest.raises(MeshError):
        PointLayerInfo("T", driver={"kind": "lid_upper", "bone": 2, "a": 0.0, "b": 1.0})  # type: ignore[arg-type]


def test_file_form_round_trip_and_strictness():
    assert JAW.to_dict() == {"kind": "jaw_open", "bone": 1, "a": 0.25, "b": 0.75}
    assert MorphDriver.from_dict(JAW.to_dict()) == JAW
    assert MorphDriver.from_dict(json.loads(json.dumps(LID_L.to_dict()))) == LID_L
    good = LID_L.to_dict()
    for bad in (None, [], {k: v for k, v in good.items() if k != "a"}, {**good, "c": 1.0}, {**good, "bone": True},
                {**good, "bone": 2.0}, {**good, "bone": "2"}, {**good, "bone": -1}, {**good, "kind": "gaze"},
                {**good, "a": None}, {**good, "b": 0.0}):
        with pytest.raises(MeshError):
            MorphDriver.from_dict(bad)


# -- the journal ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("change", ["link", "unlink", "relink"])
def test_link_and_unlink_are_one_undo_step_and_redo_is_exact(change):
    mesh, driven, plain = _driven()
    lid, info = {
        "link": (plain, PointLayerInfo("Smile", driver=JAW)),
        "unlink": (driven, PointLayerInfo("Lid zu L")),
        "relink": (driven, PointLayerInfo("Lid zu L", driver=MorphDriver("lid_upper", BoneId(3)))),
    }[change]
    history = HistoryStack()
    before = _snapshot(mesh)
    watch = mesh.watch()
    delta, _ = record_mesh_change(mesh, lambda: mesh.set_point_layer_info(lid, info))
    history.push(MeshDeltaCommand(mesh, delta, "driver"))
    assert mesh.point_layer_info(lid) == info
    assert watch.take().layers_touched  # derived data (the morph stage) hears of it
    after = _snapshot(mesh)
    assert len(history) == 1 and history.can_undo()

    history.undo()
    assert _snapshot(mesh) == before
    assert watch.take().layers_touched
    history.redo()
    assert _snapshot(mesh) == after and mesh.point_layer_info(lid) == info


def test_rename_and_delete_carry_the_driver_and_undo_brings_it_back():
    mesh, driven, _ = _driven()
    history = HistoryStack()
    info = mesh.point_layer_info(driven)
    renamed = PointLayerInfo("Oberlid zu", driver=LID_L)
    delta, _ = record_mesh_change(mesh, lambda: mesh.set_point_layer_info(driven, renamed))
    history.push(MeshDeltaCommand(mesh, delta, "rename"))
    assert mesh.point_layer_info(driven).driver == LID_L
    before = _snapshot(mesh)
    delta, _ = record_mesh_change(mesh, lambda: mesh.remove_point_layer(driven))
    history.push(MeshDeltaCommand(mesh, delta, "delete"))
    assert driven not in mesh.point_layer_ids()
    history.undo()
    assert _snapshot(mesh) == before and mesh.point_layer_info(driven).driver == LID_L
    history.undo()
    assert mesh.point_layer_info(driven) == info


def test_a_refused_change_leaves_the_driver():
    mesh, driven, plain = _driven()
    before = _snapshot(mesh)
    with pytest.raises(MeshError):  # the name is taken: nothing changes
        mesh.set_point_layer_info(plain, PointLayerInfo("Lid zu L", driver=JAW))
    assert _snapshot(mesh) == before


# -- the state --------------------------------------------------------------------------------------------------------


def test_state_round_trip_is_exact_and_a_mesh_without_drivers_writes_no_key():
    mesh, driven, plain = _driven()
    state = mesh.export_state()
    entries = {e["name"]: e for e in state["point_layers"]}
    assert entries["Lid zu L"]["driver"] == LID_L.to_dict()
    assert list(entries["Lid zu L"]) == ["id", "name", "kind", "new_point", "driver", "values"]
    assert "driver" not in entries["Smile"] and "driver" not in entries["Skin"]
    copy = Mesh.from_state(json.loads(json.dumps(state)))
    assert copy.export_state() == state and copy.point_layer_info(driven) == mesh.point_layer_info(driven)
    other = _grid(1)
    other.load_state(state)
    assert other.export_state() == state


@pytest.mark.parametrize("bad", [None, {"kind": "lid_upper", "bone": 2}, {**LID_L.to_dict(), "a": 1.0}])
def test_a_malformed_driver_in_a_state_changes_nothing(bad):
    mesh, driven, _ = _driven()
    state = mesh.export_state()
    state["point_layers"][0]["driver"] = bad
    target = _grid(1)
    before = _snapshot(target)
    with pytest.raises(MeshError):
        target.load_state(state)
    assert _snapshot(target) == before


def test_a_driver_on_a_weights_layer_in_a_state_is_refused():
    mesh, _, _ = _driven()
    state = mesh.export_state()
    state["point_layers"][2]["driver"] = LID_L.to_dict()
    with pytest.raises(MeshError):
        Mesh.from_state(state)


# -- topology ---------------------------------------------------------------------------------------------------------


def test_topology_operations_keep_the_layer_info():
    mesh, driven, plain = _driven(4)
    infos = {lid: mesh.point_layer_info(lid) for lid in mesh.point_layer_ids()}
    kinds: dict = {}
    # the Loop Insert / Knife / Delete primitives, then a random sequence
    mesh.split_edge(mesh.all_edge_ids()[0], 0.3)
    face = mesh.all_face_ids()[0]
    boundary = mesh.face_vertices(face)
    mesh.split_face(face, boundary[0], boundary[2])
    mesh.delete_faces([mesh.all_face_ids()[-1]])
    rng = random.Random(11)
    for _ in range(150):
        try:
            _random_op(mesh, rng)
        except MeshError:
            pass
        assert {lid: mesh.point_layer_info(lid) for lid in mesh.point_layer_ids()} == infos
        assert_layer_invariants(mesh, kinds=kinds)
    assert_mesh_invariants(mesh)
    assert mesh.point_layer_info(driven).driver == LID_L and mesh.point_layer_info(plain).driver is None


# -- the file ---------------------------------------------------------------------------------------------------------


def _scene(driver: MorphDriver | None = LID_L) -> Scene:
    scene = Scene()
    mesh, _, _ = _driven(2, driver)
    scene.mesh.load_state(mesh.export_state())
    return scene


def test_a_driver_writes_v22_and_round_trips_to_the_same_text():
    scene = _scene(JAW)
    data = scene_to_dict(scene)
    assert data["version"] == DRIVER_FORMAT_VERSION == 22
    text = scene_to_json(scene)
    again = scene_from_json(text)
    assert scene_to_json(again) == text
    lid = again.mesh.point_layer_ids()[0]
    assert again.mesh.point_layer_info(lid).driver == JAW


def test_without_a_driver_the_file_is_as_before():
    plain = _scene(None)
    assert scene_to_dict(plain)["version"] < DRIVER_FORMAT_VERSION
    assert "driver" not in scene_to_json(plain)
    linked = _scene(LID_L)
    lid = linked.mesh.point_layer_ids()[0]
    linked.mesh.set_point_layer_info(lid, PointLayerInfo("Lid zu L"))  # unlinked again: the same text as never linked
    assert scene_to_json(linked) == scene_to_json(plain)


def test_the_gollum_scene_loads_and_saves_unchanged():
    data = json.loads(GOLLUM.read_text(encoding="utf-8"))
    data.pop("view", None)
    text = json.dumps(data, indent=2)
    scene = scene_from_json(text)
    assert all(obj.mesh.point_layer_info(lid).driver is None
               for obj in scene.objects.values() for lid in obj.mesh.point_layer_ids())
    assert json.dumps(json.loads(scene_to_json(scene)), indent=2) == text


def test_versions_2_to_26_read_files_without_drivers_and_27_is_refused():
    data = scene_to_dict(_scene(None))
    for version in range(2, 27):
        data["version"] = version
        scene = scene_from_dict(json.loads(json.dumps(data)))
        assert all(scene.mesh.point_layer_info(lid).driver is None for lid in scene.mesh.point_layer_ids())
    data["version"] = 27  # 26: eye wrap (AD-039 §29); 25: combination drivers (AD-053); 24: animation layers (AD-053); 23: gaze correctives / lid follow (AD-048)
    with pytest.raises(ValueError):
        scene_from_dict(data)


@pytest.mark.parametrize(
    "version", [2, 5, JAW_CONTROL_FORMAT_VERSION, ANIMATION_FORMAT_VERSION, PAINT_CHANNEL_FORMAT_VERSION]
)
def test_a_driver_below_22_refuses_the_file(version):
    data = json.loads(scene_to_json(_scene(LID_L)))
    data["version"] = version
    text = json.dumps(data)
    with pytest.raises(ValueError, match="driver"):
        scene_from_dict(data)
    assert json.dumps(data) == text  # the input is not touched


def test_a_driver_in_a_version_1_file_is_refused():
    mesh, _, _ = _driven(1)
    data = {"version": 1, "mesh": mesh.export_state()}
    with pytest.raises(ValueError, match="driver"):
        scene_from_dict(data)


@pytest.mark.parametrize("bad", [
    None, {}, {"kind": "lid_upper", "bone": 2, "a": 0.0}, {"kind": "lid_upper", "bone": 2, "a": 0.0, "b": 1.0, "c": 0},
    {"kind": "gaze", "bone": 2, "a": 0.0, "b": 1.0}, {"kind": "lid_upper", "bone": -2, "a": 0.0, "b": 1.0},
    {"kind": "lid_upper", "bone": 2.5, "a": 0.0, "b": 1.0}, {"kind": "lid_upper", "bone": 2, "a": 0.7, "b": 0.2},
    {"kind": "lid_upper", "bone": 2, "a": 0.0, "b": "1"},
])
def test_a_malformed_driver_refuses_the_file(bad):
    data = json.loads(scene_to_json(_scene(LID_L)))
    data["objects"][0]["mesh"]["point_layers"][0]["driver"] = bad
    with pytest.raises(ValueError):
        scene_from_dict(data)


def test_a_driver_on_the_weights_layer_refuses_the_file():
    data = json.loads(scene_to_json(_scene(LID_L)))
    skin = [e for e in data["objects"][0]["mesh"]["point_layers"] if e["kind"] == "weights"][0]
    skin["driver"] = JAW.to_dict()
    with pytest.raises(ValueError):
        scene_from_dict(data)


def test_a_dead_bone_loads():
    scene = _scene(MorphDriver("lid_upper", BoneId(999)))  # no rig at all, and a bone no rig has
    assert scene.rig is None
    again = scene_from_json(scene_to_json(scene))
    lid = again.mesh.point_layer_ids()[0]
    assert again.mesh.point_layer_info(lid).driver == MorphDriver("lid_upper", BoneId(999))
