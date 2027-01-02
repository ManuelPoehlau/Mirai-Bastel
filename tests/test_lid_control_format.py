"""AD-043 slice 1: `LidControl`, `Rig.lid_controls` and scene format v18 (CORE_V1_FREEZE §7.1 2026-12-03, Manu L7 „ja“)
- contract tests (AD-043 §3.5 point 5).

The record is data only; what a slider does with it lives in `src/mirai` (slice 2). Pinned here: the value rules of a
control and of the rig's controls (§3.4), `with_lid_control` / `without_lid_control`, every pure rig update carries the
controls (review condition A), `without_bone`'s reference rules, a rig without controls is written exactly as before
(same text, same version), v18 only with a control and the older text again without it (order-sensitive on the JSON
text), versions 2-18 read without controls (19, the jaw controls of AD-044, 20, animation of AD-046, and 21, paint channels of AD-037 §15, too; 26 is the first unknown (25: combination drivers, AD-053; 24: animation layers, AD-053; 23: gaze correctives, AD-048; 22: morph drivers, AD-045)), and invalid
values refuse the file with the input unchanged.
"""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401

from core import Bone, BoneId, JawControl, LidControl, Rig, Scene
from core.serialization import (LID_CONTROL_FORMAT_VERSION, LOOK_REGIONS_FORMAT_VERSION, RIG_FORMAT_VERSION,
                                scene_from_dict, scene_from_json, scene_to_dict, scene_to_json)

GOLLUM = Path(__file__).resolve().parents[1] / "scenes" / "Gollum_Head_09_rigging_02.mirai.json"


def _turn(axis: tuple[float, float, float], degrees: float) -> tuple:
    """Rodrigues: rows of the rotation by `degrees` about the unit `axis`."""
    x, y, z = axis
    n = math.sqrt(x * x + y * y + z * z)
    x, y, z = x / n, y / n, z / n
    t = math.radians(degrees)
    c, s, v = math.cos(t), math.sin(t), 1.0 - math.cos(t)
    return ((c + x * x * v, x * y * v - z * s, x * z * v + y * s),
            (y * x * v + z * s, c + y * y * v, y * z * v - x * s),
            (z * x * v - y * s, z * y * v + x * s, c + z * z * v))


UP = _turn((1.0, 0.0, 0.0), 38.45)  # the probe's closure (AD-043 §4.2)
DOWN = _turn((1.0, 0.2, 0.0), -12.5)
IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def _rig() -> Rig:
    """Hals 0, Kiefer 1, eyes 2 / 3, left lids 4 / 5, right lids 6 / 7 (heads at the eye centres)."""
    rig, neck = Rig().with_new_bone("Hals", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    rig, _jaw = rig.with_new_bone("Kiefer", (0.0, 1.0, 0.0), (0.0, 1.0, 1.0), parent=neck)
    for side, x in (("L", 0.3), ("R", -0.3)):
        rig, _eye = rig.with_new_bone(f"Auge_{side}", (x, 2.0, 0.5), (x, 2.0, 0.6), parent=neck)
    for side, x in (("L", 0.3), ("R", -0.3)):
        rig, _ = rig.with_new_bone(f"Lid_oben_{side}", (x, 2.0, 0.5), (x, 2.1, 0.6), parent=neck)
        rig, _ = rig.with_new_bone(f"Lid_unten_{side}", (x, 2.0, 0.5), (x, 1.9, 0.6), parent=neck)
    return rig


EYE_L, EYE_R, UP_L, LO_L, UP_R, LO_R = (BoneId(i) for i in (2, 3, 4, 5, 6, 7))
LEFT = LidControl(EYE_L, UP_L, LO_L, UP, DOWN)
RIGHT = LidControl(EYE_R, UP_R, LO_R, UP)


def _scene(rig: Rig | None) -> Scene:
    scene = Scene()
    scene.mesh.add_vertex((0.0, 0.0, 0.0))
    scene.rig = rig
    return scene


def _core_text(path: Path) -> str:
    """The scene file without the app's `"view"` section (`mirai.view_state`, not the Core's)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    data.pop("view", None)
    return json.dumps(data, indent=2)


# -- the control -----------------------------------------------------------------------------------------------------


def test_a_control_is_an_eye_with_optional_lids_and_closed_rotations():
    bare = LidControl(EYE_L)
    assert (bare.upper, bare.lower, bare.upper_closed, bare.lower_closed) == (None, None, None, None)
    assert bare.bone_ids() == (EYE_L,) and bare.lid_ids() == ()
    assert LEFT.bone_ids() == (EYE_L, UP_L, LO_L) and LEFT.lid_ids() == (UP_L, LO_L)
    listed = LidControl(EYE_L, UP_L, upper_closed=[list(row) for row in UP])  # normalized to tuples of floats
    assert listed.upper_closed == UP and isinstance(listed.upper_closed[0], tuple)
    assert LidControl(EYE_L, UP_L, upper_closed=_turn((0.0, 0.0, 1.0), 179.9)).upper_closed is not None


@pytest.mark.parametrize("values, error", [
    (dict(eye=2), TypeError),  # an int is not a BoneId
    (dict(eye=BoneId(-1)), ValueError),
    (dict(eye=EYE_L, upper=4), TypeError),
    (dict(eye=EYE_L, upper=EYE_L), ValueError),  # eye / upper / lower distinct
    (dict(eye=EYE_L, upper=UP_L, lower=UP_L), ValueError),
    (dict(eye=EYE_L, upper_closed=UP), ValueError),  # a closed rotation only with its bone
    (dict(eye=EYE_L, upper=UP_L, lower_closed=UP), ValueError),
    (dict(eye=EYE_L, upper=UP_L, upper_closed=IDENTITY), ValueError),  # not the identity
    (dict(eye=EYE_L, upper=UP_L, upper_closed=_turn((0.0, 1.0, 0.0), 180.0)), ValueError),  # < 180°
    (dict(eye=EYE_L, upper=UP_L, upper_closed=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, -1.0))), ValueError),
    (dict(eye=EYE_L, upper=UP_L, upper_closed=((2.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))), ValueError),
    (dict(eye=EYE_L, upper=UP_L, upper_closed=UP[:2]), ValueError),
    (dict(eye=EYE_L, upper=UP_L, upper_closed=((math.nan, 0.0, 0.0),) + UP[1:]), ValueError),
    (dict(eye=EYE_L, upper=UP_L, upper_closed=3.0), ValueError),
])
def test_invalid_controls_are_refused(values, error):
    with pytest.raises(error):
        LidControl(**values)


# -- the rig's controls ----------------------------------------------------------------------------------------------


def test_a_rig_holds_valid_controls_ascending_by_eye():
    rig = Rig(_rig().bones, _rig().bone_id_counter, (LEFT, RIGHT))
    assert rig.lid_controls == (LEFT, RIGHT)
    assert rig.lid_control(EYE_R) == RIGHT and rig.lid_control(BoneId(0)) is None
    assert Rig(_rig().bones, _rig().bone_id_counter, [LEFT]).lid_controls == (LEFT,)  # normalized to a tuple


@pytest.mark.parametrize("controls", [
    (LidControl(BoneId(99)),),  # an unknown eye
    (LidControl(EYE_L, BoneId(99)),),  # an unknown lid bone
    (LEFT, LidControl(EYE_L, UP_R)),  # two controls for one eye
    (RIGHT, LEFT),  # not ascending by eye
    (LEFT, LidControl(EYE_R, UP_L)),  # a lid bone in two controls
    (LidControl(EYE_L, EYE_R), LidControl(EYE_R, UP_R)),  # a lid bone that is another control's eye
    (LidControl(EYE_L, UP_L), LidControl(UP_L, UP_R)),  # the same, the other way round
])
def test_invalid_rig_controls_are_refused(controls):
    base = _rig()
    with pytest.raises(ValueError):
        Rig(base.bones, base.bone_id_counter, controls)


def test_a_control_must_be_a_lid_control():
    base = _rig()
    with pytest.raises(TypeError):
        Rig(base.bones, base.bone_id_counter, ({"eye": 2},))
    with pytest.raises(TypeError):
        base.with_lid_control({"eye": 2})


def test_with_lid_control_inserts_in_eye_order_and_replaces_by_eye():
    rig = _rig().with_lid_control(RIGHT).with_lid_control(LEFT)
    assert rig.lid_controls == (LEFT, RIGHT)
    upper_only = LidControl(EYE_L, UP_L, upper_closed=DOWN)
    replaced = rig.with_lid_control(upper_only)
    assert replaced.lid_controls == (upper_only, RIGHT)
    assert replaced.without_lid_control(EYE_L).lid_controls == (RIGHT,)
    with pytest.raises(KeyError):
        replaced.without_lid_control(BoneId(0))


def test_a_refused_update_leaves_the_rig_unchanged():
    scene = _scene(_rig().with_lid_control(LEFT))
    before = scene.rig
    with pytest.raises(ValueError):
        scene.rig = scene.rig.with_lid_control(LidControl(EYE_R, UP_L))  # UP_L already belongs to LEFT
    assert scene.rig is before and scene.rig.lid_controls == (LEFT,)


# -- every pure update carries the controls (review condition A) -----------------------------------------------------


CARRY_CASES = {
    "with_new_bone": lambda rig: rig.with_new_bone("Neu", (0.0, 3.0, 0.0), (0.0, 4.0, 0.0), parent=BoneId(0))[0],
    "with_bone": lambda rig: rig.with_bone(Bone(BoneId(1), "Kiefer", BoneId(0), (0.0, 1.0, 0.0), (0.0, 1.0, 2.0), 0.3)),
    "with_name": lambda rig: rig.with_name(BoneId(1), "Unterkiefer"),
    "with_hidden": lambda rig: rig.with_hidden([BoneId(0), UP_L], True),
    "without_bone": lambda rig: rig.without_bone(BoneId(1)),
    "with_lid_control": lambda rig: rig.with_lid_control(LidControl(EYE_R, UP_R)),
    "without_lid_control": lambda rig: rig.without_lid_control(EYE_R),
    "with_jaw_control": lambda rig: rig.with_jaw_control(JawControl(BoneId(1))),  # AD-044
    "without_jaw_control": lambda rig: rig.with_jaw_control(JawControl(BoneId(1))).without_jaw_control(BoneId(1)),
}


def test_every_pure_update_has_a_carry_case():
    updates = {name for name in dir(Rig) if name.startswith(("with_", "without_")) and callable(getattr(Rig, name))}
    assert updates == set(CARRY_CASES)


@pytest.mark.parametrize("name", sorted(CARRY_CASES))
def test_every_pure_update_carries_the_other_controls(name):
    rig = _rig().with_lid_control(LEFT).with_lid_control(RIGHT)
    updated = CARRY_CASES[name](rig)
    assert updated.lid_control(EYE_L) == LEFT
    assert updated.lid_controls[0] == LEFT


# -- without_bone ----------------------------------------------------------------------------------------------------


def test_deleting_an_eye_bone_drops_its_control():
    rig = _rig().with_lid_control(LEFT).with_lid_control(RIGHT).without_bone(EYE_L)
    assert rig.lid_controls == (RIGHT,)
    assert rig.bone(UP_L).parent == BoneId(0)  # the lid bones stay


@pytest.mark.parametrize("gone, expected", [
    (UP_L, LidControl(EYE_L, lower=LO_L, lower_closed=DOWN)),
    (LO_L, LidControl(EYE_L, upper=UP_L, upper_closed=UP)),
])
def test_deleting_a_lid_bone_clears_that_side(gone, expected):
    rig = _rig().with_lid_control(LEFT).with_lid_control(RIGHT).without_bone(gone)
    assert rig.lid_controls == (expected, RIGHT)
    emptied = rig.without_bone(expected.lid_ids()[0])
    assert emptied.lid_controls == (LidControl(EYE_L), RIGHT)  # a control without lid bones stays (its eye does)


def test_deleting_a_parent_re_parents_as_before_and_keeps_the_controls():
    rig, child = _rig().with_new_bone("Lid_Spitze", (0.3, 2.1, 0.6), (0.3, 2.2, 0.7), parent=UP_L)
    rig = rig.with_lid_control(LEFT)
    after = rig.without_bone(UP_L)
    assert after.bone(child).parent == BoneId(0) and after.bone(child).head == rig.bone(child).head
    assert after.lid_controls == (LidControl(EYE_L, lower=LO_L, lower_closed=DOWN),)
    assert rig.lid_controls == (LEFT,)  # the before value is untouched: Undo of the RigCommand restores it


# -- the file: no control, no change ---------------------------------------------------------------------------------


def test_a_rig_without_controls_is_written_exactly_as_before():
    rig = _rig()
    assert rig == Rig(rig.bones, rig.bone_id_counter, ())
    assert "lid_controls" not in rig.to_dict()
    assert list(rig.to_dict()) == ["bone_id_counter", "bones"]
    data = scene_to_dict(_scene(rig))
    assert data["version"] == RIG_FORMAT_VERSION
    removed = rig.with_lid_control(LEFT).without_lid_control(EYE_L)
    assert scene_to_json(_scene(removed)) == scene_to_json(_scene(rig))


def test_the_gollum_scene_without_controls_round_trips_byte_identical():
    text = _core_text(GOLLUM)
    scene = scene_from_json(text)
    assert scene.rig.lid_controls == ()
    data = scene_to_dict(scene)
    assert data["version"] == LOOK_REGIONS_FORMAT_VERSION == json.loads(text)["version"]
    assert json.dumps(json.loads(json.dumps(data)), indent=2) == text


# -- the file: with controls -----------------------------------------------------------------------------------------


def test_a_control_writes_v18_and_round_trips_to_the_same_text():
    scene = _scene(_rig().with_lid_control(LEFT).with_lid_control(RIGHT))
    text = scene_to_json(scene)
    data = json.loads(text)
    assert data["version"] == LID_CONTROL_FORMAT_VERSION == 18
    assert list(data["rig"]) == ["bone_id_counter", "bones", "lid_controls"]
    left, right = data["rig"]["lid_controls"]
    assert list(left) == ["eye", "upper", "lower", "upper_closed", "lower_closed"]
    assert right == {"eye": 3, "upper": 6, "lower": 7, "upper_closed": [list(row) for row in UP]}  # absent = None
    loaded = scene_from_json(text)
    assert loaded.rig == scene.rig
    assert loaded.rig.lid_control(EYE_L).upper_closed == UP  # floats bit-exact through JSON
    assert scene_to_json(loaded) == text


def test_the_version_follows_the_content():
    rig = _rig().with_lid_control(LidControl(EYE_L))
    assert scene_to_dict(_scene(rig))["version"] == LID_CONTROL_FORMAT_VERSION
    assert scene_to_dict(_scene(rig.without_lid_control(EYE_L)))["version"] == RIG_FORMAT_VERSION
    assert scene_to_dict(_scene(rig.without_bone(EYE_L)))["version"] == RIG_FORMAT_VERSION  # the eye took its control


def test_the_gollum_scene_with_controls_is_v18_and_keeps_everything_else():
    text = _core_text(GOLLUM)
    scene = scene_from_json(text)
    ids = {b.name: b.id for b in scene.rig.bones}
    left = LidControl(ids["Bone_Auge_Links"], ids["Bone_Upper_Lid_Left"], ids["Bone_Lower_Lid_Left"], UP, DOWN)
    right = LidControl(ids["Bone_Auge_Rechts"], ids["Bone_Upper_Lid_Right"], ids["Bone_Lower_Lid_Right"], UP)
    scene.rig = scene.rig.with_lid_control(right).with_lid_control(left)
    saved = scene_to_json(scene)
    assert json.loads(saved)["version"] == 18
    assert json.loads(saved)["rig"]["lid_controls"][0]["eye"] == 5  # the AD's example (§3.5)
    loaded = scene_from_json(saved)
    assert loaded.rig.lid_controls == (left, right)
    assert scene_to_json(loaded) == saved
    loaded.rig = loaded.rig.without_lid_control(left.eye).without_lid_control(right.eye)
    assert json.dumps(json.loads(scene_to_json(loaded)), indent=2) == text


# -- older versions --------------------------------------------------------------------------------------------------


def test_versions_2_to_26_read_without_controls_and_27_is_refused():
    data = json.loads(scene_to_json(_scene(_rig())))
    for version in range(2, 27):  # 19: the jaw controls (AD-044)
        data["version"] = version
        assert scene_from_dict(data).rig.lid_controls == ()
    data["version"] = 27  # 26: eye wrap (AD-039 §29); 25: combination drivers (AD-053); 24: animation layers (AD-053); 23: gaze correctives / lid follow (AD-048); 22: morph drivers (AD-045)
    with pytest.raises(ValueError):
        scene_from_dict(data)


# -- invalid values refuse the file ----------------------------------------------------------------------------------


def _v18() -> dict:
    return json.loads(scene_to_json(_scene(_rig().with_lid_control(LEFT).with_lid_control(RIGHT))))


def _set(path: str, value):
    def change(data: dict) -> None:
        target = data["rig"]
        *keys, last = path.split(".")
        for key in keys:
            target = target[int(key)] if isinstance(target, list) else target[key]
        if isinstance(target, list):
            target[int(last)] = value
        elif value is _DROP:
            del target[last]
        else:
            target[last] = value
    return change


_DROP = object()


def _reverse(data: dict) -> None:
    data["rig"]["lid_controls"].reverse()  # not ascending by eye


@pytest.mark.parametrize("change", [
    _set("lid_controls", []),  # an empty list is never written
    _set("lid_controls", None),
    _set("lid_controls", {"eye": 2}),
    _set("lid_controls.0", "Auge"),
    _set("lid_controls.0.eye", _DROP),
    _set("lid_controls.0.eye", True),
    _set("lid_controls.0.eye", 2.0),
    _set("lid_controls.0.eye", -1),
    _set("lid_controls.0.eye", 99),  # an unknown bone
    _set("lid_controls.0.upper", None),  # absent, not null
    _set("lid_controls.0.upper", 99),
    _set("lid_controls.0.upper", 2),  # the eye itself
    _set("lid_controls.0.upper", 6),  # the right control's lid
    _set("lid_controls.0.upper", 3),  # the right control's eye
    _set("lid_controls.0.blink", 1.0),  # an unknown key
    _set("lid_controls.1.eye", 2),  # two controls for one eye
    _reverse,
    _set("lid_controls.0.upper", _DROP),  # a closed rotation without its bone
    _set("lid_controls.0.upper_closed", [list(row) for row in IDENTITY]),
    _set("lid_controls.0.upper_closed", [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, -1.0]]),
    _set("lid_controls.0.upper_closed", [[1.0, 0.0], [0.0, 1.0], [0.0, 0.0]]),
    _set("lid_controls.0.upper_closed", "geschlossen"),
])
def test_invalid_controls_refuse_the_file_and_leave_the_input_unchanged(change):
    data = _v18()
    change(data)
    before = copy.deepcopy(data)
    with pytest.raises(ValueError):
        scene_from_dict(data)
    assert data == before


@pytest.mark.parametrize("version", [2, 3, RIG_FORMAT_VERSION, LOOK_REGIONS_FORMAT_VERSION])
def test_controls_in_a_file_below_18_refuse_the_file(version):
    data = _v18()
    data["version"] = version
    with pytest.raises(ValueError, match="lid_controls"):
        scene_from_dict(data)


def test_a_v18_file_may_hold_a_rig_without_controls_or_no_rig():
    for rig in (_rig(), None):
        data = json.loads(scene_to_json(_scene(rig)))
        data["version"] = LID_CONTROL_FORMAT_VERSION
        assert scene_from_dict(data).rig == rig

