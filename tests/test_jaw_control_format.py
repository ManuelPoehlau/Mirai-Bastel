"""AD-044 slice 1: `JawControl`, `Rig.jaw_controls` and scene format v19 (CORE_V1_FREEZE §7.1 2026-12-04, Manu J2 „wie
empfohlen“, „Slice 1 in neuer Session bauen, ohne Zweitmeinung“) - contract tests (AD-044 §3.5 point 5).

The record is data only; what the „Öffnen“ slider does with it lives in `src/mirai` (slice 2). Pinned here: the value
rules of a control and of the rig's controls (§3.3) incl. the cross-check against the lid controls, the rotation rule
shared with `LidControl`, `with_jaw_control` / `without_jaw_control`, every pure rig update carries the jaw controls
(AD-043 review condition A, the method list pinned), `without_bone`'s rule, a rig without jaw controls is written exactly
as before (same text, same version), v19 only with a control and the older text again without it (order-sensitive on
the JSON text), versions 2-21 read (20: animation, AD-046; 21: paint channels, AD-037 §15), 26 is the first unknown (25: combination drivers, AD-053; 24: animation layers, AD-053; 23: gaze correctives, AD-048; 22: morph drivers, AD-045), and invalid values refuse the file with the input unchanged.
"""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401

from core import Bone, BoneId, JawControl, LidControl, Rig, Scene
from core.rig import JAW_CURVE_DEFAULT
from core.serialization import (JAW_CONTROL_FORMAT_VERSION, LID_CONTROL_FORMAT_VERSION, LOOK_REGIONS_FORMAT_VERSION,
                                RIG_FORMAT_VERSION, scene_from_dict, scene_from_json, scene_to_dict, scene_to_json)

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


OPEN = _turn((1.0, 0.0, 0.0), 24.0)  # an opening about the bone's X (AD-044 §4.5)
SLIDE = (0.0, -0.0123, 0.0331)  # forward-down in the bone's rest frame (illustrative, not a proposed value)
IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def _rig() -> Rig:
    """Hals 0, Kiefer 1, eyes 2 / 3, left lids 4 / 5, right lids 6 / 7, Kiefer_2 8 (a second jaw for the order)."""
    rig, neck = Rig().with_new_bone("Hals", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    rig, _jaw = rig.with_new_bone("Kiefer", (0.0, 1.0, 0.0), (0.0, 0.6, 0.9), parent=neck)
    for side, x in (("L", 0.3), ("R", -0.3)):
        rig, _eye = rig.with_new_bone(f"Auge_{side}", (x, 2.0, 0.5), (x, 2.0, 0.6), parent=neck)
    for side, x in (("L", 0.3), ("R", -0.3)):
        rig, _ = rig.with_new_bone(f"Lid_oben_{side}", (x, 2.0, 0.5), (x, 2.1, 0.6), parent=neck)
        rig, _ = rig.with_new_bone(f"Lid_unten_{side}", (x, 2.0, 0.5), (x, 1.9, 0.6), parent=neck)
    rig, _ = rig.with_new_bone("Kiefer_2", (2.0, 1.0, 0.0), (2.0, 0.6, 0.9), parent=neck)
    return rig


NECK, JAW, EYE_L, EYE_R, UP_L, LO_L, UP_R, LO_R, JAW_2 = (BoneId(i) for i in range(9))
JAW_OPEN = JawControl(JAW, OPEN, SLIDE, 0.25)
JAW_2_BARE = JawControl(JAW_2)
LIDS_L = LidControl(EYE_L, UP_L, LO_L)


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


def test_a_control_is_a_bone_with_an_optional_open_pose_and_a_curve():
    bare = JawControl(JAW)
    assert (bare.open_rotation, bare.open_translation, bare.curve) == (None, (0.0, 0.0, 0.0), JAW_CURVE_DEFAULT)
    assert JAW_CURVE_DEFAULT == 0.5 and not bare.has_slide
    assert JAW_OPEN.has_slide and JAW_OPEN.open_rotation == OPEN and JAW_OPEN.open_translation == SLIDE
    listed = JawControl(JAW, [list(row) for row in OPEN], list(SLIDE), 1)  # normalized to tuples of floats
    assert listed == JawControl(JAW, OPEN, SLIDE, 1.0)
    assert isinstance(listed.open_rotation[0], tuple) and isinstance(listed.open_translation, tuple)
    assert type(listed.curve) is float
    assert JawControl(JAW, OPEN).open_translation == (0.0, 0.0, 0.0)  # rotation only: no slide
    assert JawControl(JAW, _turn((1.0, 0.0, 0.0), 179.9)).open_rotation is not None
    for k in (0.0, 1.0):
        assert JawControl(JAW, curve=k).curve == k


def test_a_zero_slide_has_one_spelling():
    for zero in ((-0.0, 0.0, -0.0), [0, 0, 0]):
        control = JawControl(JAW, OPEN, zero)
        assert control.open_translation == (0.0, 0.0, 0.0)
        assert all(math.copysign(1.0, v) == 1.0 for v in control.open_translation)  # +0.0, not -0.0
        assert JawControl(JAW, open_translation=zero) == JawControl(JAW)  # a zero slide needs no rotation


@pytest.mark.parametrize("values, error", [
    (dict(bone=1), TypeError),  # an int is not a BoneId
    (dict(bone=BoneId(-1)), ValueError),
    (dict(bone=JAW, open_rotation=IDENTITY), ValueError),  # not the identity
    (dict(bone=JAW, open_rotation=_turn((1.0, 0.0, 0.0), 180.0)), ValueError),  # < 180°
    (dict(bone=JAW, open_rotation=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, -1.0))), ValueError),  # det -1
    (dict(bone=JAW, open_rotation=((2.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))), ValueError),
    (dict(bone=JAW, open_rotation=OPEN[:2]), ValueError),
    (dict(bone=JAW, open_rotation=((math.nan, 0.0, 0.0),) + OPEN[1:]), ValueError),
    (dict(bone=JAW, open_rotation=3.0), ValueError),
    (dict(bone=JAW, open_translation=SLIDE), ValueError),  # a slide only with a rotation
    (dict(bone=JAW, open_rotation=OPEN, open_translation=(0.0, math.nan, 0.0)), ValueError),
    (dict(bone=JAW, open_rotation=OPEN, open_translation=(0.0, math.inf, 0.0)), ValueError),
    (dict(bone=JAW, open_rotation=OPEN, open_translation=(0.0, 0.1)), ValueError),
    (dict(bone=JAW, open_rotation=OPEN, open_translation="vorn"), ValueError),
    (dict(bone=JAW, open_rotation=OPEN, open_translation=None), ValueError),
    (dict(bone=JAW, curve=-0.01), ValueError),
    (dict(bone=JAW, curve=1.01), ValueError),
    (dict(bone=JAW, curve=math.nan), ValueError),
    (dict(bone=JAW, curve=math.inf), ValueError),
    (dict(bone=JAW, curve=True), ValueError),
    (dict(bone=JAW, curve="0.5"), ValueError),
    (dict(bone=JAW, curve=None), ValueError),
])
def test_invalid_controls_are_refused(values, error):
    with pytest.raises(error):
        JawControl(**values)


ROTATIONS = [
    OPEN,
    _turn((0.3, -1.0, 0.2), 0.001),
    _turn((0.0, 0.0, 1.0), 179.9),
    _turn((0.0, 1.0, 0.0), 180.0),
    IDENTITY,
    tuple(tuple(v + (1e-12 if i == j == 0 else 0.0) for j, v in enumerate(row)) for i, row in enumerate(IDENTITY)),
    tuple(tuple(v + (1e-8 if i == j == 0 else 0.0) for j, v in enumerate(row)) for i, row in enumerate(OPEN)),
    ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, -1.0)),
    ((0.0, 1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
]


@pytest.mark.parametrize("matrix", ROTATIONS)
def test_lid_and_jaw_share_the_rotation_rule(matrix):
    """One validator (AD-044 §3.5 point 4): a matrix is accepted as an open jaw exactly when it is accepted as a closed
    lid, and normalized to the same value."""
    def accept(build):
        try:
            return build()
        except ValueError:
            return None
    lid = accept(lambda: LidControl(EYE_L, UP_L, upper_closed=matrix))
    jaw = accept(lambda: JawControl(JAW, matrix))
    assert (lid is None) == (jaw is None)
    if lid is not None:
        assert lid.upper_closed == jaw.open_rotation


# -- the rig's controls ----------------------------------------------------------------------------------------------


def test_a_rig_holds_valid_controls_ascending_by_bone():
    base = _rig()
    rig = Rig(base.bones, base.bone_id_counter, (LIDS_L,), (JAW_OPEN, JAW_2_BARE))
    assert rig.jaw_controls == (JAW_OPEN, JAW_2_BARE) and rig.lid_controls == (LIDS_L,)
    assert rig.jaw_control(JAW) == JAW_OPEN and rig.jaw_control(JAW_2) == JAW_2_BARE
    assert rig.jaw_control(NECK) is None
    assert Rig(base.bones, base.bone_id_counter, jaw_controls=[JAW_OPEN]).jaw_controls == (JAW_OPEN,)  # a tuple
    assert base.jaw_controls == ()


@pytest.mark.parametrize("lids, jaws", [
    ((), (JawControl(BoneId(99)),)),  # an unknown bone
    ((), (JAW_OPEN, JawControl(JAW))),  # two controls for one bone
    ((), (JAW_2_BARE, JAW_OPEN)),  # not ascending by bone
    ((LIDS_L,), (JawControl(EYE_L),)),  # an eye bone of a lid control
    ((LIDS_L,), (JawControl(UP_L),)),  # an upper lid bone
    ((LIDS_L,), (JawControl(LO_L),)),  # a lower lid bone
    ((LidControl(EYE_R),), (JawControl(EYE_R),)),  # an eye-only lid control's eye
])
def test_invalid_rig_controls_are_refused(lids, jaws):
    base = _rig()
    with pytest.raises(ValueError):
        Rig(base.bones, base.bone_id_counter, lids, jaws)


def test_lid_and_jaw_bones_stay_disjoint_from_either_side():
    """The cross-check holds whichever control comes second (AD-044 §3.3)."""
    with pytest.raises(ValueError, match="Lid"):
        _rig().with_lid_control(LIDS_L).with_jaw_control(JawControl(UP_L))
    with pytest.raises(ValueError, match="Lid"):
        _rig().with_jaw_control(JawControl(UP_L)).with_lid_control(LIDS_L)
    with pytest.raises(ValueError):
        _rig().with_jaw_control(JawControl(EYE_R)).with_lid_control(LidControl(EYE_R))
    other_eye = _rig().with_lid_control(LIDS_L).with_jaw_control(JawControl(EYE_R))  # not an eye of any control
    assert other_eye.jaw_control(EYE_R) == JawControl(EYE_R)


def test_a_control_must_be_a_jaw_control():
    base = _rig()
    with pytest.raises(TypeError):
        Rig(base.bones, base.bone_id_counter, (), ({"bone": 1},))
    with pytest.raises(TypeError):
        Rig(base.bones, base.bone_id_counter, (), (LIDS_L,))
    with pytest.raises(TypeError):
        base.with_jaw_control({"bone": 1})
    with pytest.raises(TypeError):
        base.with_jaw_control(LIDS_L)


def test_with_jaw_control_inserts_in_bone_order_and_replaces_by_bone():
    rig = _rig().with_jaw_control(JAW_2_BARE).with_jaw_control(JAW_OPEN)
    assert rig.jaw_controls == (JAW_OPEN, JAW_2_BARE)
    recaptured = JawControl(JAW, _turn((1.0, 0.0, 0.0), 30.0), (0.0, -0.02, 0.04), 0.25)
    replaced = rig.with_jaw_control(recaptured)
    assert replaced.jaw_controls == (recaptured, JAW_2_BARE)
    assert replaced.without_jaw_control(JAW).jaw_controls == (JAW_2_BARE,)
    assert replaced.without_jaw_control(JAW).without_jaw_control(JAW_2).jaw_controls == ()
    with pytest.raises(KeyError):
        replaced.without_jaw_control(NECK)
    assert rig.jaw_controls == (JAW_OPEN, JAW_2_BARE)  # the before value is untouched


def test_a_refused_update_leaves_the_rig_unchanged():
    scene = _scene(_rig().with_lid_control(LIDS_L).with_jaw_control(JAW_OPEN))
    before = scene.rig
    with pytest.raises(ValueError):
        scene.rig = scene.rig.with_jaw_control(JawControl(LO_L))
    with pytest.raises(ValueError):
        scene.rig = scene.rig.with_lid_control(LidControl(EYE_R, JAW))  # the jaw as a lid
    with pytest.raises(ValueError):
        scene.rig = scene.rig.with_lid_control(LidControl(JAW))  # the jaw as an eye
    assert scene.rig is before and scene.rig.jaw_controls == (JAW_OPEN,) and scene.rig.lid_controls == (LIDS_L,)


# -- every pure update carries the controls (AD-043 review condition A) ----------------------------------------------


CARRY_CASES = {
    "with_new_bone": lambda rig: rig.with_new_bone("Neu", (0.0, 3.0, 0.0), (0.0, 4.0, 0.0), parent=NECK)[0],
    "with_bone": lambda rig: rig.with_bone(Bone(JAW, "Kiefer", NECK, (0.0, 1.2, -0.1), (0.0, 0.6, 0.9), 0.0)),
    "with_name": lambda rig: rig.with_name(JAW, "Unterkiefer"),
    "with_hidden": lambda rig: rig.with_hidden([NECK, JAW], True),
    "without_bone": lambda rig: rig.without_bone(JAW_2),
    "with_lid_control": lambda rig: rig.with_lid_control(LidControl(EYE_R, UP_R)),
    "without_lid_control": lambda rig: rig.without_lid_control(EYE_L),
    "with_jaw_control": lambda rig: rig.with_jaw_control(JawControl(JAW_2, OPEN)),
    "without_jaw_control": lambda rig: rig.without_jaw_control(JAW_2),
}


def test_every_pure_update_has_a_carry_case():
    updates = {name for name in dir(Rig) if name.startswith(("with_", "without_")) and callable(getattr(Rig, name))}
    assert updates == set(CARRY_CASES)


@pytest.mark.parametrize("name", sorted(CARRY_CASES))
def test_every_pure_update_carries_the_jaw_control(name):
    rig = _rig().with_lid_control(LIDS_L).with_jaw_control(JAW_OPEN).with_jaw_control(JAW_2_BARE)
    updated = CARRY_CASES[name](rig)
    assert updated.jaw_control(JAW) == JAW_OPEN  # the exact value, open pose and curve included
    assert updated.jaw_controls[0] is JAW_OPEN


def test_a_rest_edit_in_the_core_keeps_the_stored_values():
    """`with_bone` is data only: the world-space carry of a rest edit (AD-044 §4.3) is the app's `edit_bone` (slice 2),
    which writes the converted control in the same rig value."""
    rig = _rig().with_jaw_control(JAW_OPEN)
    moved = CARRY_CASES["with_bone"](rig)
    assert moved.bone(JAW).head != rig.bone(JAW).head and moved.jaw_control(JAW) == JAW_OPEN


# -- without_bone ----------------------------------------------------------------------------------------------------


def test_deleting_the_jaw_bone_drops_its_control():
    rig = _rig().with_lid_control(LIDS_L).with_jaw_control(JAW_OPEN).with_jaw_control(JAW_2_BARE)
    after = rig.without_bone(JAW)
    assert after.jaw_controls == (JAW_2_BARE,) and after.lid_controls == (LIDS_L,)
    assert rig.jaw_controls == (JAW_OPEN, JAW_2_BARE)  # the before value is untouched: Undo restores it


def test_deleting_the_jaws_parent_re_parents_as_before_and_keeps_the_control():
    rig, tip = _rig().with_new_bone("Kinn", (0.0, 0.6, 0.9), (0.0, 0.5, 1.0), parent=JAW)
    rig = rig.with_jaw_control(JAW_OPEN)
    after = rig.without_bone(NECK)
    assert after.bone(JAW).parent is None and after.bone(JAW).head == rig.bone(JAW).head
    assert after.jaw_controls == (JAW_OPEN,)
    child = rig.without_bone(tip)
    assert child.jaw_controls == (JAW_OPEN,)


def test_deleting_a_lid_bone_keeps_the_jaw_control():
    rig = _rig().with_lid_control(LIDS_L).with_jaw_control(JAW_OPEN)
    after = rig.without_bone(UP_L).without_bone(EYE_L)
    assert after.jaw_controls == (JAW_OPEN,) and after.lid_controls == ()


# -- the file: no control, no change ---------------------------------------------------------------------------------


def test_a_rig_without_jaw_controls_is_written_exactly_as_before():
    rig = _rig()
    assert rig == Rig(rig.bones, rig.bone_id_counter, (), ())
    assert list(rig.to_dict()) == ["bone_id_counter", "bones"]
    assert scene_to_dict(_scene(rig))["version"] == RIG_FORMAT_VERSION
    removed = rig.with_jaw_control(JAW_OPEN).without_jaw_control(JAW)
    assert scene_to_json(_scene(removed)) == scene_to_json(_scene(rig))
    lids = rig.with_lid_control(LIDS_L)
    assert list(lids.to_dict()) == ["bone_id_counter", "bones", "lid_controls"]
    assert scene_to_dict(_scene(lids))["version"] == LID_CONTROL_FORMAT_VERSION
    assert scene_to_json(_scene(lids.with_jaw_control(JAW_OPEN).without_jaw_control(JAW))) == scene_to_json(_scene(lids))


def test_the_gollum_scene_without_controls_round_trips_byte_identical():
    text = _core_text(GOLLUM)
    scene = scene_from_json(text)
    assert scene.rig.jaw_controls == ()
    data = scene_to_dict(scene)
    assert data["version"] == LOOK_REGIONS_FORMAT_VERSION == json.loads(text)["version"]
    assert json.dumps(json.loads(json.dumps(data)), indent=2) == text


# -- the file: with controls -----------------------------------------------------------------------------------------


def test_a_control_writes_v19_and_round_trips_to_the_same_text():
    rotation_only = JawControl(JAW_2, OPEN, curve=1.0)
    scene = _scene(_rig().with_lid_control(LIDS_L).with_jaw_control(JAW_OPEN).with_jaw_control(rotation_only))
    text = scene_to_json(scene)
    data = json.loads(text)
    assert data["version"] == JAW_CONTROL_FORMAT_VERSION == 19
    assert list(data["rig"]) == ["bone_id_counter", "bones", "lid_controls", "jaw_controls"]
    jaw, second = data["rig"]["jaw_controls"]
    assert list(jaw) == ["bone", "open_rotation", "open_translation", "curve"]
    assert jaw == {"bone": 1, "open_rotation": [list(row) for row in OPEN], "open_translation": list(SLIDE),
                   "curve": 0.25}
    assert second == {"bone": 8, "open_rotation": [list(row) for row in OPEN], "curve": 1.0}  # a zero slide is absent
    loaded = scene_from_json(text)
    assert loaded.rig == scene.rig
    assert loaded.rig.jaw_control(JAW).open_rotation == OPEN  # floats bit-exact through JSON
    assert loaded.rig.jaw_control(JAW).open_translation == SLIDE
    assert scene_to_json(loaded) == text


def test_a_bare_control_is_bone_and_curve():
    scene = _scene(_rig().with_jaw_control(JawControl(JAW)))
    data = json.loads(scene_to_json(scene))
    assert data["version"] == JAW_CONTROL_FORMAT_VERSION
    assert data["rig"]["jaw_controls"] == [{"bone": 1, "curve": 0.5}]
    assert scene_from_dict(data).rig == scene.rig


def test_the_version_follows_the_content():
    rig = _rig().with_lid_control(LIDS_L).with_jaw_control(JawControl(JAW))
    assert scene_to_dict(_scene(rig))["version"] == JAW_CONTROL_FORMAT_VERSION
    assert scene_to_dict(_scene(rig.without_jaw_control(JAW)))["version"] == LID_CONTROL_FORMAT_VERSION
    assert scene_to_dict(_scene(rig.without_bone(JAW)))["version"] == LID_CONTROL_FORMAT_VERSION  # the bone took it
    jaw_only = _rig().with_jaw_control(JawControl(JAW))
    assert scene_to_dict(_scene(jaw_only))["version"] == JAW_CONTROL_FORMAT_VERSION
    assert scene_to_dict(_scene(jaw_only.without_bone(JAW)))["version"] == RIG_FORMAT_VERSION


def test_the_gollum_scene_with_a_jaw_control_is_v19_and_keeps_everything_else():
    text = _core_text(GOLLUM)
    scene = scene_from_json(text)
    ids = {b.name: b.id for b in scene.rig.bones}
    assert ids["Kiefer"] == JAW  # the AD's example (§3.5, F-14)
    lids = LidControl(ids["Bone_Auge_Links"], ids["Bone_Upper_Lid_Left"], ids["Bone_Lower_Lid_Left"])
    jaw = JawControl(ids["Kiefer"], OPEN, SLIDE)
    scene.rig = scene.rig.with_jaw_control(jaw).with_lid_control(lids)
    with pytest.raises(ValueError):
        scene.rig.with_jaw_control(JawControl(ids["Bone_Upper_Lid_Left"]))
    saved = scene_to_json(scene)
    assert json.loads(saved)["version"] == 19
    assert json.loads(saved)["rig"]["jaw_controls"][0]["bone"] == 1
    loaded = scene_from_json(saved)
    assert loaded.rig.jaw_controls == (jaw,) and loaded.rig.lid_controls == (lids,)
    assert scene_to_json(loaded) == saved
    loaded.rig = loaded.rig.without_jaw_control(jaw.bone).without_lid_control(lids.eye)
    assert json.dumps(json.loads(scene_to_json(loaded)), indent=2) == text


# -- older versions --------------------------------------------------------------------------------------------------


def test_versions_2_to_26_read_without_jaw_controls_and_27_is_refused():
    data = json.loads(scene_to_json(_scene(_rig())))
    for version in range(2, 27):
        data["version"] = version
        assert scene_from_dict(data).rig.jaw_controls == ()
    data["version"] = 27  # 26: eye wrap (AD-039 §29); 25: combination drivers (AD-053); 24: animation layers (AD-053); 23: gaze correctives / lid follow (AD-048); 22: morph drivers (AD-045)
    with pytest.raises(ValueError):
        scene_from_dict(data)


# -- invalid values refuse the file ----------------------------------------------------------------------------------


def _v19() -> dict:
    rig = _rig().with_lid_control(LIDS_L).with_jaw_control(JAW_OPEN).with_jaw_control(JawControl(JAW_2, OPEN))
    return json.loads(scene_to_json(_scene(rig)))


_DROP = object()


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


def _reverse(data: dict) -> None:
    data["rig"]["jaw_controls"].reverse()  # not ascending by bone


@pytest.mark.parametrize("change", [
    _set("jaw_controls", []),  # an empty list is never written
    _set("jaw_controls", None),
    _set("jaw_controls", {"bone": 1, "curve": 0.5}),
    _set("jaw_controls.0", "Kiefer"),
    _set("jaw_controls.0.bone", _DROP),
    _set("jaw_controls.0.bone", True),
    _set("jaw_controls.0.bone", 1.0),
    _set("jaw_controls.0.bone", -1),
    _set("jaw_controls.0.bone", 99),  # an unknown bone
    _set("jaw_controls.0.bone", 2),  # the lid control's eye
    _set("jaw_controls.0.bone", 4),  # the lid control's upper lid
    _set("jaw_controls.1.bone", 1),  # two controls for one bone
    _reverse,
    _set("jaw_controls.0.side", 0.0),  # an unknown key
    _set("jaw_controls.0.curve", _DROP),  # always written
    _set("jaw_controls.0.curve", None),  # absent, not null
    _set("jaw_controls.0.curve", -0.5),
    _set("jaw_controls.0.curve", 1.5),
    _set("jaw_controls.0.curve", "0.5"),
    _set("jaw_controls.0.curve", True),
    _set("jaw_controls.0.open_rotation", None),
    _set("jaw_controls.0.open_rotation", _DROP),  # a slide without a rotation
    _set("jaw_controls.0.open_rotation", [list(row) for row in IDENTITY]),
    _set("jaw_controls.0.open_rotation", [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, -1.0]]),
    _set("jaw_controls.0.open_rotation", [list(row) for row in _turn((1.0, 0.0, 0.0), 180.0)]),
    _set("jaw_controls.0.open_rotation", [[1.0, 0.0], [0.0, 1.0], [0.0, 0.0]]),
    _set("jaw_controls.0.open_rotation", "offen"),
    _set("jaw_controls.0.open_translation", None),
    _set("jaw_controls.0.open_translation", [0.0, 0.0, 0.0]),  # a zero slide is absent, not written
    _set("jaw_controls.0.open_translation", [0.0, 0.1]),
    _set("jaw_controls.0.open_translation", [0.0, "vorn", 0.0]),
])
def test_invalid_controls_refuse_the_file_and_leave_the_input_unchanged(change):
    data = _v19()
    change(data)
    before = copy.deepcopy(data)
    with pytest.raises(ValueError):
        scene_from_dict(data)
    assert data == before


@pytest.mark.parametrize("version", [2, 3, RIG_FORMAT_VERSION, LOOK_REGIONS_FORMAT_VERSION, LID_CONTROL_FORMAT_VERSION])
def test_jaw_controls_in_a_file_below_19_refuse_the_file(version):
    data = json.loads(scene_to_json(_scene(_rig().with_jaw_control(JAW_OPEN))))
    data["version"] = version
    with pytest.raises(ValueError, match="jaw_controls"):
        scene_from_dict(data)


def test_a_v19_file_may_hold_a_rig_without_controls_or_no_rig():
    for rig in (_rig(), _rig().with_lid_control(LIDS_L), None):
        data = json.loads(scene_to_json(_scene(rig)))
        data["version"] = JAW_CONTROL_FORMAT_VERSION
        assert scene_from_dict(data).rig == rig
