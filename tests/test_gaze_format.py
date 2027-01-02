"""AD-048 slice 1 (§6 / §19, CORE_V1_FREEZE §7.1 2026-12-13): the data of gaze correctives and the lids' gaze follow.

Contract tests for the four gaze kinds of `MorphDriver` (construction, equality, file form, Undo of a link through the
existing `layer_meta` record), `LidControl.upper_follow` / `lower_follow` (range, NaN / inf, `-0.0`, a follow without its
lid bone refused, `without_side` clearing it, default text unchanged, the rig command's Undo), and the file: format 23
only with a gaze kind or a follow (the v23 round trip on the JSON text; every other file - the Gollum rigging scene too
- written exactly as before; 2-25 read, 26 refused; a gaze kind or a follow below 23 refused with the input untouched;
a dead eye bone loads). Plus the app's guard (§19.5 R5): a gaze source is dead until slice 2 evaluates it.
"""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401

from core import (DRIVER_KINDS, GAZE_DRIVER_KINDS, BoneId, HistoryStack, LidControl, MorphDriver, PointLayerInfo,
                  Scene)
from core.mesh import MeshError
from core.operations import MeshDeltaCommand, record_mesh_change
from core.rig import NO_FOLLOW
from core.serialization import (DRIVER_FORMAT_VERSION, GAZE_FORMAT_VERSION, LID_CONTROL_FORMAT_VERSION, scene_from_dict,
                                scene_from_json, scene_to_dict, scene_to_json)
from mirai import morph_drivers as md
from mirai.controllers.skeleton import RigCommand
from tests.test_lid_control_format import EYE_L, EYE_R, LEFT, LO_L, UP_L, _rig
from tests.test_morph_driver import JAW, _driven

GOLLUM = Path(__file__).resolve().parents[1] / "scenes" / "Gollum_Head_09_rigging_02.mirai.json"
TEMPLE_L = MorphDriver("gaze_temporal", EYE_L)
FOLLOWING = LidControl(EYE_L, UP_L, LO_L, upper_follow=(0.5, 0.9), lower_follow=(0.2, 0.4))


# -- the kinds --------------------------------------------------------------------------------------------------------


def test_the_four_gaze_kinds_are_appended_to_the_driver_kinds():
    assert GAZE_DRIVER_KINDS == ("gaze_temporal", "gaze_nasal", "gaze_up", "gaze_down")
    assert DRIVER_KINDS == ("jaw_open", "lid_upper", "lid_lower") + GAZE_DRIVER_KINDS + ("morph",)  # AD-053 §5.5


@pytest.mark.parametrize("kind", GAZE_DRIVER_KINDS)
def test_a_gaze_driver_is_a_driver_like_any_other(kind):
    d = MorphDriver(kind, BoneId(2), 0.1, 0.8)
    assert (d.kind, d.bone, d.a, d.b) == (kind, BoneId(2), 0.1, 0.8)
    assert d == MorphDriver(kind, BoneId(2), 0.1, 0.8) and hash(d) == hash(MorphDriver(kind, BoneId(2), 0.1, 0.8))
    assert d != MorphDriver(kind, BoneId(3), 0.1, 0.8)
    assert MorphDriver.from_dict(d.to_dict()) == d
    assert d.to_dict() == {"kind": kind, "bone": 2, "a": 0.1, "b": 0.8}


@pytest.mark.parametrize("kind", ["gaze", "gaze_left", "Gaze_up", "gaze_temporal "])
def test_near_misses_are_still_unknown_kinds(kind):
    with pytest.raises(MeshError):
        MorphDriver(kind, BoneId(2))


def test_linking_a_gaze_source_is_one_undo_step_and_redo_is_exact():
    mesh, driven, _plain = _driven(3, None)
    history = HistoryStack()
    before = mesh.export_state()
    watch = mesh.watch()
    delta, _ = record_mesh_change(mesh, lambda: mesh.set_point_layer_info(driven, PointLayerInfo("Lid zu L",
                                                                                                 driver=TEMPLE_L)))
    history.push(MeshDeltaCommand(mesh, delta, "Folgt Blick"))
    assert watch.take().layers_touched
    after = mesh.export_state()
    assert mesh.point_layer_info(driven).driver == TEMPLE_L
    history.undo()
    assert mesh.export_state() == before and mesh.point_layer_info(driven).driver is None
    history.redo()
    assert mesh.export_state() == after and mesh.point_layer_info(driven).driver == TEMPLE_L


def test_the_mesh_state_carries_a_gaze_kind_without_a_file_version():
    mesh, driven, _ = _driven(2, MorphDriver("gaze_down", BoneId(5)))
    state = mesh.export_state()
    again, *_ = _driven(2, None)
    again.load_state(state)
    assert again.export_state() == state


# -- the follow values ------------------------------------------------------------------------------------------------


def test_the_follow_defaults_to_none_and_is_stored_as_floats():
    plain = LidControl(EYE_L, UP_L, LO_L)
    assert plain.upper_follow == plain.lower_follow == NO_FOLLOW == (0.0, 0.0)
    c = LidControl(EYE_L, UP_L, LO_L, upper_follow=(1, 0), lower_follow=[0.25, 1.0])
    assert c.upper_follow == (1.0, 0.0) and all(type(v) is float for v in c.upper_follow + c.lower_follow)
    assert c.lower_follow == (0.25, 1.0) and isinstance(c.lower_follow, tuple)
    z = LidControl(EYE_L, UP_L, upper_follow=(-0.0, 0.5))
    assert math.copysign(1.0, z.upper_follow[0]) == 1.0
    assert LidControl(EYE_L, UP_L, upper_follow=(-0.0, -0.0)) == LidControl(EYE_L, UP_L)
    assert c == LidControl(EYE_L, UP_L, LO_L, upper_follow=(1.0, 0.0), lower_follow=(0.25, 1.0))
    assert hash(c) == hash(LidControl(EYE_L, UP_L, LO_L, upper_follow=(1.0, 0.0), lower_follow=(0.25, 1.0)))
    assert c != LidControl(EYE_L, UP_L, LO_L, upper_follow=(1.0, 0.0))


def test_the_positional_form_stays_valid():
    c = LidControl(EYE_L, UP_L, LO_L, None, None)
    assert c.upper_follow == c.lower_follow == NO_FOLLOW


@pytest.mark.parametrize("follow", [
    (0.5,), (0.5, 0.5, 0.5), 0.5, None, "ab", (math.nan, 0.0), (0.0, math.inf), (-math.inf, 0.0), (-0.01, 0.0),
    (0.0, 1.01), (True, 0.0), ("0.5", 0.0), (None, 0.0),
])
def test_invalid_follow_values_are_refused(follow):
    with pytest.raises(ValueError):
        LidControl(EYE_L, UP_L, LO_L, upper_follow=follow)
    with pytest.raises(ValueError):
        LidControl(EYE_L, UP_L, LO_L, lower_follow=follow)


def test_a_follow_needs_its_lid_bone():
    with pytest.raises(ValueError, match="upper_follow ohne"):
        LidControl(EYE_L, None, LO_L, upper_follow=(0.5, 0.5))
    with pytest.raises(ValueError, match="lower_follow ohne"):
        LidControl(EYE_L, UP_L, None, lower_follow=(0.0, 0.3))
    assert LidControl(EYE_L, None, LO_L, upper_follow=(0.0, 0.0)).upper_follow == NO_FOLLOW


@pytest.mark.parametrize("gone, expected", [
    (UP_L, LidControl(EYE_L, None, LO_L, lower_follow=(0.2, 0.4))),
    (LO_L, LidControl(EYE_L, UP_L, None, upper_follow=(0.5, 0.9))),
])
def test_deleting_a_lid_bone_clears_that_sides_follow_and_undo_restores_it(gone, expected):
    scene = Scene()
    scene.rig = _rig().with_lid_control(FOLLOWING)
    before = scene.rig
    after = before.without_bone(gone)
    assert after.lid_controls == (expected,)
    history = HistoryStack()
    command = RigCommand(scene, before, after, "Knochen löschen")
    command.redo()
    history.push(command)
    history.undo()
    assert scene.rig == before and scene.rig.lid_controls == (FOLLOWING,)
    history.redo()
    assert scene.rig == after


def test_a_follow_change_is_one_rig_command():
    scene = Scene()
    scene.rig = _rig().with_lid_control(LEFT)
    before = scene.rig
    after = before.with_lid_control(LidControl(LEFT.eye, LEFT.upper, LEFT.lower, LEFT.upper_closed, LEFT.lower_closed,
                                               upper_follow=(0.5, 0.9)))
    history = HistoryStack()
    command = RigCommand(scene, before, after, "Lid-Folge")
    command.redo()
    history.push(command)
    assert scene.rig.lid_control(EYE_L).upper_follow == (0.5, 0.9)
    assert scene.rig.lid_control(EYE_L).upper_closed == LEFT.upper_closed  # the rest of the control is carried
    history.undo()
    assert scene.rig == before
    history.redo()
    assert scene.rig == after


def test_the_file_form_writes_a_follow_only_when_non_zero():
    assert LidControl(EYE_L, UP_L, LO_L).to_dict() == {"eye": 2, "upper": 4, "lower": 5}
    raw = FOLLOWING.to_dict()
    assert list(raw) == ["eye", "upper", "lower", "upper_follow", "lower_follow"]
    assert raw["upper_follow"] == [0.5, 0.9] and raw["lower_follow"] == [0.2, 0.4]
    assert LidControl.from_dict(raw) == FOLLOWING
    one = LidControl(EYE_L, UP_L, LO_L, LEFT.upper_closed, lower_follow=(0.0, 0.3)).to_dict()
    assert list(one) == ["eye", "upper", "lower", "upper_closed", "lower_follow"]


@pytest.mark.parametrize("bad", [
    None, [0, 0], [0.0, -0.0], [0.5], [0.5, 0.5, 0.5], (0.5, 0.5), {"up": 0.5, "down": 0.5}, 0.5, "0.5",
    [0.5, None], [1.5, 0.0], [True, 0.0],
])
def test_a_malformed_follow_in_the_file_form_is_refused(bad):
    raw = {"eye": 2, "upper": 4, "upper_follow": bad}
    with pytest.raises(ValueError):
        LidControl.from_dict(raw)


def test_a_follow_key_without_its_lid_bone_is_refused_in_the_file_form():
    with pytest.raises(ValueError):
        LidControl.from_dict({"eye": 2, "lower": 5, "upper_follow": [0.5, 0.5]})


# -- the file ---------------------------------------------------------------------------------------------------------


def _gaze_scene(driver: MorphDriver | None = TEMPLE_L, control: LidControl | None = None) -> Scene:
    scene = Scene()
    mesh, _, _ = _driven(2, driver)
    scene.mesh.load_state(mesh.export_state())
    rig = _rig()
    scene.rig = rig if control is None else rig.with_lid_control(control)
    return scene


@pytest.mark.parametrize("driver, control", [
    (TEMPLE_L, None), (MorphDriver("gaze_up", EYE_R, 0.2, 0.9), LEFT), (None, FOLLOWING), (JAW, FOLLOWING),
    (TEMPLE_L, FOLLOWING),
])
def test_gaze_data_writes_v23_and_round_trips_to_the_same_text(driver, control):
    scene = _gaze_scene(driver, control)
    assert scene_to_dict(scene)["version"] == GAZE_FORMAT_VERSION == 23
    text = scene_to_json(scene)
    again = scene_from_json(text)
    assert scene_to_json(again) == text
    lid = again.mesh.point_layer_ids()[0]
    assert again.mesh.point_layer_info(lid).driver == driver
    if control is not None:
        assert again.rig.lid_control(control.eye) == control


@pytest.mark.parametrize("driver, control, version", [
    (JAW, LEFT, DRIVER_FORMAT_VERSION), (MorphDriver("lid_upper", EYE_L), None, DRIVER_FORMAT_VERSION),
    (None, LEFT, LID_CONTROL_FORMAT_VERSION),
])
def test_without_gaze_data_the_version_is_as_before(driver, control, version):
    scene = _gaze_scene(driver, control)
    assert scene_to_dict(scene)["version"] == version
    text = scene_to_json(scene)
    assert "follow" not in text and "gaze" not in text


def test_a_follow_set_back_to_zero_writes_the_text_of_never_set():
    plain = _gaze_scene(None, LEFT)
    followed = _gaze_scene(None, LidControl(EYE_L, UP_L, LO_L, LEFT.upper_closed, LEFT.lower_closed,
                                            upper_follow=(0.5, 0.0)))
    assert scene_to_dict(followed)["version"] == 23
    back = followed.rig.with_lid_control(LEFT)
    followed.rig = back
    assert scene_to_json(followed) == scene_to_json(plain)


def test_the_gollum_scene_loads_and_saves_byte_identical():
    data = json.loads(GOLLUM.read_text(encoding="utf-8"))
    data.pop("view", None)
    text = json.dumps(data, indent=2)
    scene = scene_from_json(text)
    assert scene_to_dict(scene)["version"] == data["version"] < GAZE_FORMAT_VERSION
    assert json.dumps(json.loads(scene_to_json(scene)), indent=2) == text


def test_versions_2_to_26_read_and_27_is_refused():
    data = scene_to_dict(_gaze_scene(None))
    data["rig"].pop("lid_controls", None)
    for version in range(2, 27):
        data["version"] = version
        scene_from_dict(json.loads(json.dumps(data)))
    gaze = json.loads(scene_to_json(_gaze_scene(TEMPLE_L, FOLLOWING)))
    assert scene_from_dict(copy.deepcopy(gaze)).rig.lid_control(EYE_L) == FOLLOWING
    gaze["version"] = 27  # 26: eye wrap (AD-039 §29); 25: combination drivers (AD-053); 24: animation layers (AD-053)
    with pytest.raises(ValueError, match="Version"):
        scene_from_dict(gaze)


@pytest.mark.parametrize("version", [2, 5, LID_CONTROL_FORMAT_VERSION, 21, DRIVER_FORMAT_VERSION])
@pytest.mark.parametrize("kind", GAZE_DRIVER_KINDS)
def test_a_gaze_kind_below_23_refuses_the_file_and_leaves_the_input_untouched(version, kind):
    data = json.loads(scene_to_json(_gaze_scene(MorphDriver(kind, EYE_L))))
    data["version"] = version
    text = json.dumps(data)
    with pytest.raises(ValueError, match="driver" if version < DRIVER_FORMAT_VERSION else "Blick-Quelle"):
        scene_from_dict(data)
    assert json.dumps(data) == text


def test_a_gaze_kind_in_a_version_1_file_is_refused():
    mesh, _, _ = _driven(1, TEMPLE_L)
    with pytest.raises(ValueError, match="driver"):
        scene_from_dict({"version": 1, "mesh": mesh.export_state()})


@pytest.mark.parametrize("version", [LID_CONTROL_FORMAT_VERSION, 19, 20, 21, DRIVER_FORMAT_VERSION])
@pytest.mark.parametrize("key", ["upper_follow", "lower_follow"])
def test_a_follow_below_23_refuses_the_file_and_leaves_the_input_untouched(version, key):
    data = json.loads(scene_to_json(_gaze_scene(None, FOLLOWING)))
    data["version"] = version
    data["rig"]["lid_controls"][0].pop("lower_follow" if key == "upper_follow" else "upper_follow")
    text = json.dumps(data)
    with pytest.raises(ValueError, match="Lid-Folge"):
        scene_from_dict(data)
    assert json.dumps(data) == text


@pytest.mark.parametrize("bad", [None, [0, 0], [0.5], [2.0, 0.0], "x", {"up": 1}])
def test_a_malformed_follow_refuses_a_v23_file_and_leaves_the_input_untouched(bad):
    data = json.loads(scene_to_json(_gaze_scene(None, FOLLOWING)))
    data["rig"]["lid_controls"][0]["upper_follow"] = bad
    text = json.dumps(data)
    with pytest.raises(ValueError):
        scene_from_dict(data)
    assert json.dumps(data) == text


def test_a_follow_without_its_lid_bone_refuses_the_file():
    data = json.loads(scene_to_json(_gaze_scene(None, FOLLOWING)))
    del data["rig"]["lid_controls"][0]["upper"]
    with pytest.raises(ValueError):
        scene_from_dict(data)


def test_a_dead_eye_bone_loads():
    scene = _gaze_scene(MorphDriver("gaze_nasal", BoneId(999)))  # the rig has no bone 999
    again = scene_from_json(scene_to_json(scene))
    lid = again.mesh.point_layer_ids()[0]
    assert again.mesh.point_layer_info(lid).driver == MorphDriver("gaze_nasal", BoneId(999))
    no_rig = Scene()
    no_rig.mesh.load_state(scene.mesh.export_state())
    assert scene_from_json(scene_to_json(no_rig)).rig is None


# -- the app's guard (§19.5 R5; since slice 2: dead only without a gaze eye on the bone, §21 R2) ---------------------------


@pytest.mark.parametrize("kind, word", [("gaze_temporal", "Blick Schläfe"), ("gaze_nasal", "Blick Nase"),
                                        ("gaze_up", "Blick hoch"), ("gaze_down", "Blick runter")])
def test_a_gaze_source_without_an_eye_on_its_bone_is_dead_and_named(kind, word):
    rig = _rig().with_lid_control(LEFT)
    driver = MorphDriver(kind, EYE_L)
    assert md.dead_reason(driver, rig) == md.TEXT_NO_EYE
    inputs = md.DriverInputs(rig)
    assert md.source_fraction(driver, inputs) is None
    mesh, driven, _ = _driven(2, driver)
    assert md.driven_targets(mesh, inputs)[driven] == md.Driven(0, md.TEXT_NO_EYE)
    assert md.source_label(driver, rig) == f"{word} L"
    assert md.source_label(MorphDriver(kind, BoneId(999)), rig) == f"{word} (Knochen 999)"
    assert md.dead_reason(MorphDriver(kind, BoneId(999)), rig) == "Knochen fehlt"
