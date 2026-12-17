"""AD-048 slice 2 (§14 row 2): a morph target follows the gaze of one eye, through `Application` on
`scenes/Gollum_Head_09_rigging_02.mirai.json` (both eyes linked to their eye bones, `Auge_Links` at -X). Headless.

Pinned here: the per-eye angle (§3.2) equals the angle the eye bone shows after `shown_pose` (an independent oracle from
the drawn eyes, ≤ 1e-12°), 0 while the gaze drives no bone; the four kinds per eye with temple / nose per side (§4) and
their scale 45° / 35° (§5); vergence (focus 3 vs 300); „Ruhe“ → 0 %; camera / mouse never pose on their own (AD-036
E2) but drive the correctives in a pose from another source (F-9); E6: „Fester Punkt“ + a follower is a pose - S5
refuses, `6` parks the gaze and brings it back, a link change flips it without a pose step (§21 R3); a keyed gaze plays,
steps and scrubs bit-exact with its driven weights, also in a fresh app; the scenario link → pad → Tab → shape → Tab
(100 % = the shaped view, pad 0 = the rest picture, the pad edge = the definition); save / reload; dead sources; the
§7.3 hold (a pad sweep through 0 % builds no new surface `RenderMesh`); the panel models; and mutation checks: the
per-eye oracle catches pad angles instead of per-eye angles and a world sign instead of temple / nose, the posed checks
catch a removed E6 gate, the sweep catches a removed hold."""

from __future__ import annotations

import math
import random

import pytest

import tests._bootstrap  # noqa: F401
from core import MorphDriver, SelectionMode
from gui import eye_model as em
from gui import morph_model as mm
from mirai import bone_links, eye_gaze, morph_mix
from mirai import lid_controls as lc
from mirai import morph_drivers as md
from mirai.interaction import commands
from mirai.interaction.input import Input
from mirai.interaction.session import RunContext
from mirai.skinning import evaluate, placement_of, skin_layer
from tests.interaction_trace import key
from tests.test_application_animation import _render_meshes
from tests.test_application_lids import SCENE, _captured, _load
from tests.test_morph_follows import _shown
from tests.test_posed_target_view import TAB, _drag, _select, _symmetry_off

pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum rigging scene is not in this checkout")

V = SelectionMode.VERTEX
ORACLE = 1e-12
REST_TOGGLE = key("6")
TEST_KEY = Input("key", "f12")
WORDS = {md.GAZE_TEMPORAL: "Blick Schläfe", md.GAZE_NASAL: "Blick Nase", md.GAZE_UP: "Blick hoch",
         md.GAZE_DOWN: "Blick runter"}


@pytest.fixture
def d():
    return _load()


def _bones(app) -> dict:
    ids = {b.name: b.id for b in app.scene.rig.bones}
    return {"L": ids["Bone_Auge_Links"], "R": ids["Bone_Auge_Rechts"]}


def _target(app, kind, side="L", name=None):
    """A new target of the head following `kind` of the `side` eye; returns (eye bone, LayerId)."""
    bone = _bones(app)[side]
    lid = app.create_morph_target(name or f"{WORDS[kind]} {side}")
    assert lid is not None, app.status_message
    assert app.set_morph_driver(MorphDriver(kind, bone), lid), app.status_message
    return bone, lid


def _weight(app, lid) -> int:
    return app.morph.provider.weight(app.scene.edit_object.id, lid)


def _pad(app, yaw, pitch=0.0) -> None:
    assert app.set_eye_gaze_angles(yaw, pitch) or app.display.eye_gaze.mode == "target", app.status_message


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _col(rotation, j):
    return tuple(rotation[i][j] for i in range(3))


def _oracle(app) -> dict:
    """{eye bone: (side°, height°)} read back from what is drawn: each eye's drawn forward (through its bone) in its
    head-carried rest frame; temple = away from the mid point of the eye centres, along the eye's own horizontal."""
    rig, objects = app.scene.rig, app._objects
    transforms = objects.shown_transforms()
    eyes = bone_links.gaze_bones(rig, objects.gaze_eyes())
    carried = {b: bone_links.head_carried(o, rig, transforms) for b, o in eyes.items()}
    centres = {b: eye_gaze.eye_center(bone_links.Placed(o, carried[b])) for b, o in eyes.items()}
    mid = tuple(sum(c[i] for c in centres.values()) / len(centres) for i in range(3))
    out = {}
    for bone, obj in eyes.items():
        rotation = carried[bone].rotation
        f, u = _col(rotation, 2), _col(rotation, 1)
        across = _cross(u, f)
        t = tuple(c * math.copysign(1.0, _dot(_sub(centres[bone], mid), across)) for c in across)
        aim = _col(objects.drawn_transform(obj).rotation, 2)
        out[bone] = (math.degrees(math.atan2(_dot(aim, t), _dot(aim, f))),
                     math.degrees(math.asin(max(-1.0, min(1.0, _dot(aim, u))))))
    return out


def _assert_per_eye(app) -> None:
    """The angles the source reads (`gaze_source`) are the angles the eye bones show (the §3.2 claim)."""
    source = app._objects.gaze_source()
    assert source.angles, "the gaze drives no eye bone"
    oracle = _oracle(app)
    for bone, (side, height) in oracle.items():
        got = source.of(bone)
        assert abs(got[0] - side) <= ORACLE and abs(got[1] - height) <= ORACLE, (bone, got, (side, height))


def _refused(app) -> str | None:
    refusal = app.can_run(commands.LOOP_INSERT, RunContext("key", TEST_KEY))
    return None if refusal is None else refusal.text


# -- §3.2: the per-eye angle ---------------------------------------------------------------------------------------------


def test_the_per_eye_angle_is_the_angle_the_eye_bone_shows_and_zero_at_rest(d):
    app = d.app
    _target(app, md.GAZE_TEMPORAL)
    assert app._objects.gaze_source().angles == {}  # „Ruhe“: no bone driven
    for yaw, pitch in ((30.0, 0.0), (-45.0, 20.0), (12.0, -35.0), (0.0, 0.0), (45.0, 35.0)):
        _pad(app, yaw, pitch)
        _assert_per_eye(app)
    # §3.3: focus 25, pad 30° toward +X - `Auge_Links` (at -X) turns 36.9° to the nose, `Auge_Rechts` 22.9° to the temple
    _pad(app, 30.0, 0.0)
    bones = _bones(app)
    source = app._objects.gaze_source()
    assert source.of(bones["L"])[0] == pytest.approx(-36.9, abs=0.05)
    assert source.of(bones["R"])[0] == pytest.approx(22.9, abs=0.05)
    assert app.set_eye_gaze(mode="rest")
    assert app._objects.gaze_source().angles == {} and not app.posed


def test_the_four_kinds_per_eye_read_temple_nose_up_and_down_on_their_own_side(d):
    app = d.app
    links = {(kind, side): _target(app, kind, side)[1] for kind in md.GAZE_DRIVER_KINDS for side in "LR"}
    bones = _bones(app)

    def expected(kind, side):
        s, h = app._objects.gaze_source().of(bones[side])
        value = {md.GAZE_TEMPORAL: s, md.GAZE_NASAL: -s, md.GAZE_UP: h, md.GAZE_DOWN: -h}[kind]
        full = 45.0 if kind in (md.GAZE_TEMPORAL, md.GAZE_NASAL) else 35.0
        return int(round(100.0 * min(max(value, 0.0) / full, 1.0)))

    for yaw, pitch in ((-30.0, 0.0), (30.0, 0.0), (0.0, 25.0), (0.0, -25.0), (-40.0, -30.0)):
        _pad(app, yaw, pitch)
        for (kind, side), lid in links.items():
            assert _weight(app, lid) == expected(kind, side), (kind, side, yaw, pitch)
    # a look to the viewer's left (-X): the left eye (at -X) to its temple, the right eye to its nose
    _pad(app, -30.0, 0.0)
    assert _weight(app, links[(md.GAZE_TEMPORAL, "L")]) > 0 and _weight(app, links[(md.GAZE_NASAL, "L")]) == 0
    assert _weight(app, links[(md.GAZE_NASAL, "R")]) > 0 and _weight(app, links[(md.GAZE_TEMPORAL, "R")]) == 0
    _pad(app, 30.0, 0.0)  # mirrored
    assert _weight(app, links[(md.GAZE_NASAL, "L")]) > 0 and _weight(app, links[(md.GAZE_TEMPORAL, "L")]) == 0
    assert _weight(app, links[(md.GAZE_TEMPORAL, "R")]) > 0 and _weight(app, links[(md.GAZE_NASAL, "R")]) == 0
    # up / down are the head-carried height, the same sign for both eyes
    _pad(app, 0.0, 25.0)
    assert _weight(app, links[(md.GAZE_UP, "L")]) > 0 and _weight(app, links[(md.GAZE_UP, "R")]) > 0
    assert _weight(app, links[(md.GAZE_DOWN, "L")]) == 0 == _weight(app, links[(md.GAZE_DOWN, "R")])
    # the pad's corner: the 50° swing splits into side and height - both act (§10); the side stays below 100 %
    # (measured: the height reaches 100 %, its 35° fit inside the 50° swing)
    _pad(app, -45.0, 35.0)
    assert 0 < _weight(app, links[(md.GAZE_TEMPORAL, "L")]) < 100 and _weight(app, links[(md.GAZE_UP, "L")]) > 0


def test_full_scale_is_45_degrees_to_the_side_and_35_up_and_clamps(d):
    app = d.app
    _, nasal = _target(app, md.GAZE_NASAL)
    _pad(app, 45.0, 0.0)  # the left eye 50° to the nose (clamped by the swing): above 45° = 100 %
    assert app._objects.gaze_source().of(_bones(app)["L"])[0] == pytest.approx(-50.0, abs=1e-9)
    assert _weight(app, nasal) == 100
    driver = MorphDriver(md.GAZE_UP, _bones(app)["L"])
    inputs = md.DriverInputs(app.scene.rig, gaze=md.GazeAngles(frozenset({driver.bone}), {driver.bone: 1.0}, {driver.bone: (0.0, 17.5)}))
    assert md.source_fraction(driver, inputs) == 0.5  # 17.5° of 35°


def test_vergence_near_and_far_focus_differ(d):
    app = d.app
    _, nasal = _target(app, md.GAZE_NASAL)
    weights = {}
    for focus in (3.0, 300.0):
        assert app.set_eye_gaze(focus=focus) or app.display.eye_gaze.focus == focus
        _pad(app, 0.0, 0.0)
        _assert_per_eye(app)
        weights[focus] = _weight(app, nasal)
    # §3.3: straight ahead the left eye turns 31.9° to the nose at 3 eye radii, 4.1° at 300
    assert weights[3.0] == round(100 * 31.9 / 45) and weights[300.0] == round(100 * 4.1 / 45)


# -- E6: the gaze as a pose -----------------------------------------------------------------------------------------------


def test_rest_mode_drives_zero(d):
    app = d.app
    _, temporal = _target(app, md.GAZE_TEMPORAL)
    _pad(app, -45.0)
    assert _weight(app, temporal) > 0
    assert app.set_eye_gaze(mode="rest")
    assert _weight(app, temporal) == 0 and not app.posed


def test_camera_and_mouse_never_pose_on_their_own_and_modelling_stays_allowed(d):
    app = d.app
    _, temporal = _target(app, md.GAZE_TEMPORAL)
    for mode in ("camera", "mouse"):
        assert app.set_eye_gaze(mode=mode)
        app.update_viewport(0)
        assert not app.posed and not app.gaze_posed and app._objects.gaze_driven == {}
        assert _weight(app, temporal) == 0
        assert _refused(app) is None


def test_a_camera_gaze_in_a_pose_from_another_source_drives_the_corrective_per_frame(d):
    app = d.app
    eye, _, _ = _captured(d)  # Blinzeln L at 100 %: a pose from the lids
    _, temporal = _target(app, md.GAZE_TEMPORAL)
    _, nasal = _target(app, md.GAZE_NASAL)
    assert app.set_eye_gaze(mode="camera")
    seen = set()
    for azimuth in (-0.9, -0.4, 0.4, 0.9):  # an orbit: `sync_gaze` re-derives the pose, `update_driven` follows (F-9)
        app.camera.set_view(azimuth, 0.1)
        app.update_viewport(0)
        _assert_per_eye(app)
        side = app._objects.gaze_source().of(eye)[0]
        assert _weight(app, temporal) == round(100 * min(max(side, 0) / 45, 1))
        assert _weight(app, nasal) == round(100 * min(max(-side, 0) / 45, 1))
        seen.add((_weight(app, temporal) > 0, _weight(app, nasal) > 0))
    assert {(True, False), (False, True)} <= seen


def test_a_target_gaze_with_a_follower_is_a_pose_s5_refuses_and_6_parks_and_restores(d):
    app = d.app
    _pad(app, -40.0, 10.0)
    assert not app.posed and _refused(app) is None  # no follower: the pad gaze is not a pose (as today)
    _, temporal = _target(app, md.GAZE_TEMPORAL)  # the link flips the gate without a pose step (§21 R3)
    assert app.gaze_posed and app.posed and app._objects.gaze_driven
    weight = _weight(app, temporal)
    assert weight > 0
    assert _refused(app) == "Loop Insert: the mesh is posed (6 = rest pose) - Blick in Ruhe: 6"
    target = app.display.eye_gaze.target
    assert app.key_press(REST_TOGGLE)
    assert app.display.eye_gaze.mode == "rest" and "Blick in Ruhe" in app.status_message
    assert not app.posed and _weight(app, temporal) == 0 and _refused(app) is None
    assert app.key_press(REST_TOGGLE)
    assert app.display.eye_gaze.mode == "target" and app.display.eye_gaze.target == target
    assert app.posed and _weight(app, temporal) == weight
    # a mode chosen while parked wins: `6` does not bring the parked gaze back over it
    assert app.key_press(REST_TOGGLE)
    assert app.set_eye_gaze(mode="camera")
    app.key_press(REST_TOGGLE)
    assert app.display.eye_gaze.mode == "camera"


def test_6_leaves_a_gaze_without_followers_alone(d):
    app = d.app
    eye, _, _ = _captured(d)
    _pad(app, -30.0)
    assert app.key_press(REST_TOGGLE)  # the lids go to rest, the gaze stays „Fester Punkt“
    assert app.display.eye_gaze.mode == "target" and app.lid_value((eye, "blink")) == 0


def test_undo_of_the_link_ends_the_gaze_pose_and_redo_brings_it_back(d):
    app = d.app
    _pad(app, -40.0)
    _, temporal = _target(app, md.GAZE_TEMPORAL)
    assert app.posed
    assert app.key_press(key("z", "ctrl"))
    assert app.morph_driver(temporal) is None and not app.posed and app._objects.gaze_driven == {}
    assert app.key_press(key("y", "ctrl"))
    assert app.posed and _weight(app, temporal) > 0
    _assert_per_eye(app)


# -- dead sources --------------------------------------------------------------------------------------------------------


def test_dead_sources_say_why_and_the_options_follow_the_eyes(d):
    app = d.app
    bones = _bones(app)
    rig = app.scene.rig
    lids = {b.name: b.id for b in rig.bones}
    lid = app.create_morph_target("Am Lid")
    assert app.set_morph_driver(MorphDriver(md.GAZE_UP, lids["Bone_Upper_Lid_Left"]), lid)
    assert app.morph.provider.driven_dead[app.scene.edit_object.id][lid] == md.TEXT_NO_EYE
    _, temporal = _target(app, md.GAZE_TEMPORAL)
    _, up = _target(app, md.GAZE_UP)
    right = next(o for o in app._objects.gaze_eyes() if bone_links.link_of(rig, o) == bones["R"])
    right.hidden = True  # one gaze eye left: its side comes from the bone name (addendum 2026-12-17) - nothing is dead
    _pad(app, -40.0)
    dead = app.morph.provider.driven_dead[app.scene.edit_object.id]
    assert temporal not in dead and up not in dead
    labels = [label for label, _ in app.morph_driver_options()]
    assert "Blick hoch L" in labels and "Blick Schläfe L" in labels and "Blick hoch R" not in labels
    # a bone name without a side token: that eye has no known side - Schläfe / Nase are dead and not offered, hoch stays
    assert app.rename_bone(bones["L"], "Bone_Auge_Mitte"), app.status_message
    _pad(app, -40.1)
    dead = app.morph.provider.driven_dead[app.scene.edit_object.id]
    assert dead[temporal] == md.TEXT_NO_SIDE and up not in dead
    labels = [label for label, _ in app.morph_driver_options()]
    assert "Blick hoch Bone_Auge_Mitte" in labels and not any("Schläfe" in label or "Nase" in label for label in labels)
    assert "tot: " + md.TEXT_NO_SIDE in app.morph_follows_text(temporal)


# -- addendum 2026-12-17: a single eye takes its side from the bone name ------------------------------------------------


def _world_gaze(app, point) -> None:
    assert app.set_eye_gaze(mode="target", target=point) or app.display.eye_gaze.target == point, app.status_message


def _hide(app, bone) -> None:
    """Hide the drawn eye linked to the eye bone `bone` (an id: the names may have been changed by the test)."""
    next(o for o in app._objects.gaze_eyes() if bone_links.link_of(app.scene.rig, o) == bone).hidden = True


@pytest.mark.parametrize("side", ["L", "R"])
def test_a_single_eye_reads_the_same_side_angle_as_in_the_pair(d, side):
    """The same world target: the eye's side angle and its Schläfe / Nase weights do not depend on the other eye."""
    app = d.app
    bone = _bones(app)[side]
    _, temporal = _target(app, md.GAZE_TEMPORAL, side)
    _, nasal = _target(app, md.GAZE_NASAL, side)
    centre = app._objects.gaze_frame().center
    point = (centre[0] - 0.9, centre[1] + 0.2, centre[2] + 2.0)
    _world_gaze(app, point)
    pair = app._objects.gaze_source()
    assert pair.of(bone)[0] != 0.0
    pair_weights = (_weight(app, temporal), _weight(app, nasal))
    _hide(app, _bones(app)["R" if side == "L" else "L"])
    _world_gaze(app, (point[0], point[1], point[2] + 1e-9))  # re-derive
    single = app._objects.gaze_source()
    assert single.sides == {bone: pytest.approx(-1.0 if side == "L" else 1.0)}
    assert single.of(bone) == pytest.approx(pair.of(bone), abs=1e-6)
    assert (_weight(app, temporal), _weight(app, nasal)) == pair_weights
    assert max(pair_weights) > 0


def test_the_left_token_is_the_viewers_left_the_right_token_the_other_way(d):
    app = d.app
    bones = _bones(app)
    rig = app.scene.rig
    assert {n: md.lid_controls.name_side_sign(rig, b) for n, b in bones.items()} == {"L": -1.0, "R": 1.0}
    assert app.rename_bone(bones["L"], "Bone_Auge_Mitte")
    rig = app.scene.rig  # a rename gives a new rig value
    assert md.lid_controls.name_side_sign(rig, bones["R"]) == 1.0
    assert md.lid_controls.name_side_sign(rig, bones["L"]) == 0.0


def test_two_eyes_keep_their_geometry_and_a_swapped_name_only_warns(d):
    app = d.app
    bones = _bones(app)
    _, temporal = _target(app, md.GAZE_TEMPORAL, "L")
    _pad(app, -30.0, 0.0)
    before = (_weight(app, temporal), dict(app._objects.gaze_source().angles))
    assert before[0] > 0 and app.gaze_side_conflicts() == []
    assert em.state(app).side_warning == ""
    # the names swapped: the left-sitting eye now says „Rechts“ - the geometry still wins, the panel warns
    assert app.rename_bone(bones["L"], "Bone_Auge_Tmp") and app.rename_bone(bones["R"], "Bone_Auge_Links")
    assert app.rename_bone(bones["L"], "Bone_Auge_Rechts")
    _pad(app, -30.1, 0.0)
    _pad(app, -30.0, 0.0)
    assert (_weight(app, temporal), dict(app._objects.gaze_source().angles)) == before
    assert sorted(app.gaze_side_conflicts()) == ["Bone_Auge_Links", "Bone_Auge_Rechts"]
    assert "Bone_Auge_Links" in em.state(app).side_warning
    # hidden second eye: the name now decides, and the swapped name flips the side (this is what the warning guards)
    _hide(app, bones["R"])
    _pad(app, -30.0, 1e-9)
    assert app._objects.gaze_source().sides == {bones["L"]: 1.0}


def test_mutation_a_single_eye_that_ignores_its_name_has_no_side(d, monkeypatch):
    app = d.app
    _, temporal = _target(app, md.GAZE_TEMPORAL, "L")
    _hide(app, _bones(app)["R"])
    monkeypatch.setattr(md.lid_controls, "name_side_sign", lambda rig, bone: 0.0)
    _pad(app, -40.0)
    assert app.morph.provider.driven_dead[app.scene.edit_object.id][temporal] == md.TEXT_NO_SIDE
    assert _weight(app, temporal) == 0


# -- §7: order, animation, the hold ---------------------------------------------------------------------------------------


def _keyed_gaze(app):
    """A gaze keyed at 1 (straight ahead), 12 (temple of the left eye) and 24 (down-nose), and two correctives."""
    _, temporal = _target(app, md.GAZE_TEMPORAL)
    _, down = _target(app, md.GAZE_DOWN)
    for frame, (yaw, pitch) in ((1, (0.0, 0.0)), (12, (-45.0, 5.0)), (24, (30.0, -30.0))):
        app.set_animation_frame(frame)
        _pad(app, yaw, pitch)
        assert app.key_gaze(), app.status_message
    app.set_animation_settings(end=24, loop=True)
    return temporal, down


def _frame_state(app, temporal, down):
    head = app.scene.edit_object.id
    return (_weight(app, temporal), _weight(app, down), app.morph.provider.object_weights(head),
            dict(app._objects.gaze_source().angles))


def test_a_keyed_gaze_plays_steps_and_scrubs_bit_exact_with_its_driven_weights(d):
    app = d.app
    temporal, down = _keyed_gaze(app)
    stepped = {}
    app.set_animation_frame(1)
    stepped[1] = _frame_state(app, temporal, down)
    for f in range(2, 25):
        app.step_animation(1)
        stepped[f] = _frame_state(app, temporal, down)
    assert stepped[12][0] > 0 and stepped[24][1] > 0 and stepped[1][:2] == (0, 0)
    order = list(range(1, 25))
    random.Random(11).shuffle(order)
    for f in order:
        app.set_animation_frame(f)
        assert _frame_state(app, temporal, down) == stepped[f], f
    fresh = _load().app
    ftemporal, fdown = _target(fresh, md.GAZE_TEMPORAL)[1], _target(fresh, md.GAZE_DOWN)[1]
    assert (ftemporal, fdown) == (temporal, down)
    fresh.scene.animation = app.scene.animation
    fresh.set_animation_settings(end=24, loop=True)
    for f in (24, 3, 12, 7):
        fresh.set_animation_frame(f)
        assert _frame_state(fresh, temporal, down) == stepped[f], f


def test_playing_a_keyed_gaze_builds_no_new_surface(d):
    app = d.app
    temporal, _ = _keyed_gaze(app)
    app.set_animation_frame(1)
    app.play_animation()
    app.update_viewport(1 / 24)
    app.update_viewport(0)
    assert _render_meshes(app)
    rebuilt, crossed = 0, set()
    for _ in range(48):
        before = _render_meshes(app)
        app.update_viewport(1 / 24)
        rebuilt += len(_render_meshes(app) - before)
        crossed.add(_weight(app, temporal) > 0)
    app.pause_animation()
    assert crossed == {True, False} and rebuilt == 0


def _sweep(app) -> int:
    """The pad dragged from the left eye's temple through 0 % to its nose and back: new surface `RenderMesh` objects."""
    _pad(app, -45.0)
    app.update_viewport(0)
    rebuilt = 0
    for yaw in list(range(-45, 46, 5)) + list(range(45, -46, -5)):
        before = _render_meshes(app)
        _pad(app, float(yaw))
        app.update_viewport(0)
        rebuilt += len(_render_meshes(app) - before)
    return rebuilt


def _head_as_entry(app):
    """The tongue becomes the edit object: the head is an entry of the chain (its mix is not kept by
    `keep_edit_surface`, which holds the edit object's mix while the skin stage reads it)."""
    head = app.scene.edit_object
    tongue = next(o for o in app.scene.objects.values() if o.name == "Tongue ZBrush")
    app._objects.set_edit_object(tongue.id)
    return head


def test_a_pad_drag_through_zero_holds_the_surface(d):
    app = d.app
    head = app.scene.edit_object
    _target(app, md.GAZE_TEMPORAL)
    assert _sweep(app) == 0  # the head as the edit object
    assert head.id in app.morph.provider.gaze_held
    _head_as_entry(app)
    assert _sweep(app) == 0  # the head as an entry
    assert app.set_eye_gaze(mode="rest")
    assert app.morph.provider.gaze_held == frozenset()


def test_mutation_without_the_hold_the_sweep_rebuilds(d, monkeypatch):
    app = d.app
    _target(app, md.GAZE_TEMPORAL)
    _head_as_entry(app)
    monkeypatch.setattr(app.morph.provider, "set_gaze_hold", lambda objects: None)
    assert _sweep(app) > 0


# -- §14 row 2: the scenario ----------------------------------------------------------------------------------------------


def _far_left(app) -> None:
    """A fixed point far to the left eye's temple (beyond the pad): the eye turns the full 50°, the source is 100 %."""
    frame = app._objects.gaze_frame()
    assert app.set_eye_gaze(mode="target", target=eye_gaze.pad_target(frame, -80.0, 0.0, 25.0))


def _definition(app) -> dict:
    head = app.scene.edit_object
    mix = morph_mix.evaluate(head.mesh, app.morph.provider.object_weights(head.id))
    return evaluate(head.mesh, mix, app.scene.rig, app.skin.provider.pose, placement_of(head))


def test_link_pad_tab_shape_tab_then_full_is_the_shaped_view_pad_zero_the_rest_and_the_edge_the_definition(d):
    app = d.app
    _symmetry_off(app)
    rest = _shown(app)
    eye, temporal = _target(app, md.GAZE_TEMPORAL)
    _far_left(app)
    assert _weight(app, temporal) == 100 and app.posed
    head = app.scene.edit_object
    app._morph.select_target(temporal)
    app.scene.selection.mode = V
    assert app.key_press(TAB), app.status_message
    view = app._morph.view
    assert view is not None and view.lid == temporal and view.context is not None  # the view in the gaze pose
    assert "Blick" in view.context.label
    centre = eye_gaze.eye_center(next(o for o in app._objects.gaze_eyes() if bone_links.link_of(app.scene.rig, o) == eye))
    mesh = head.mesh
    points = sorted(mesh.all_vertex_ids(), key=lambda v: (math.dist(mesh.vertex_position(v), centre), int(v)))[:30]
    _select(app, V, points)
    _drag(app, "w")
    assert any(any(c for c in mesh.layer_value(temporal, v)) for v in points)
    shaped = {v: tuple(view.view_mesh.vertex_position(v)) for v in mesh.all_vertex_ids()}
    assert app.key_press(TAB), app.status_message
    assert app._morph.view is None
    full = _shown(app)
    assert max(max(abs(full[v][i] - shaped[v][i]) for i in range(3)) for v in shaped) <= ORACLE
    # pad straight ahead: the left eye converges to the nose, the temple corrective is at 0 % - the rest picture,
    # except the points this scene weights to an eye bone (89 on `Bone_Auge_Links`): they ride the turned eye bone, as
    # in every pose; `6` gives the rest picture bit for bit
    _pad(app, 0.0, 0.0)
    assert _weight(app, temporal) == 0 and app.posed
    shown = _shown(app)
    layer = skin_layer(mesh)
    eye_bones = set(_bones(app).values())
    riding = {v for v in mesh.all_vertex_ids() if any(k in eye_bones and w for k, w in mesh.layer_value(layer, v))}
    assert {v for v in rest if shown[v] != rest[v]} <= riding
    assert shown == _definition(app)
    assert app.key_press(REST_TOGGLE)
    assert _shown(app) == rest
    assert app.key_press(REST_TOGGLE)
    # the pad's edge: the temple eye at 38.5° (§3.3) - 86 %, the picture by the definition
    _pad(app, -45.0, 0.0)
    assert _weight(app, temporal) == 86
    assert _shown(app) == _definition(app)


def test_save_and_reload_keep_the_link_and_the_keyed_picture(d, tmp_path):
    app = d.app
    temporal, down = _keyed_gaze(app)
    app.set_animation_frame(12)
    before, state = _shown(app), _frame_state(app, temporal, down)
    path = tmp_path / "gaze.mirai.json"
    assert app.save_scene_file(path)
    loaded = _load(path).app
    assert loaded.scene.edit_object.mesh.point_layer_info(temporal).driver.kind == md.GAZE_TEMPORAL
    loaded.set_animation_frame(12)
    assert _frame_state(loaded, temporal, down) == state
    assert _shown(loaded) == before


# -- panels ---------------------------------------------------------------------------------------------------------------


def test_the_panel_models_name_the_source_the_angle_and_the_rule(d):
    app = d.app
    st = em.state(app)
    assert st.followers_text == "" and st.pose_text == "" and not st.gaze_posed
    _, temporal = _target(app, md.GAZE_TEMPORAL)
    _pad(app, -45.0)
    row = next(r for r in mm.state(app).rows if r.lid == temporal)
    assert row.driven and row.follows == "‚Blick Schläfe L‘ folgt Blick Schläfe L (86 %, 38,5° von 45°)"
    app._morph.select_target(temporal)
    assert mm.state(app).current_follow == "Blick Schläfe L"
    st = em.state(app)
    assert st.followers_text == "1 Korrektur folgt dem Blick"
    assert st.pose_text == "Fester Punkt = Pose (6 = Ruhe)" and st.gaze_posed
    _target(app, md.GAZE_UP)
    assert em.state(app).followers_text == "2 Korrekturen folgen dem Blick"
    assert app.set_eye_gaze(mode="camera")
    st = em.state(app)
    assert st.pose_text and not st.gaze_posed


# -- mutation checks (§14 row 2) ------------------------------------------------------------------------------------------


def test_mutation_pad_angles_instead_of_per_eye_angles_are_caught(d, monkeypatch):
    app = d.app
    _target(app, md.GAZE_TEMPORAL)
    _pad(app, 30.0, 10.0)
    yaw, pitch = app.eye_gaze_angles()
    monkeypatch.setattr(eye_gaze, "eye_angles", lambda eye, target, temporal: (temporal * yaw, pitch))
    _pad(app, 30.0, 10.0 + 1e-9)  # re-derive with the mutant
    with pytest.raises(AssertionError):
        _assert_per_eye(app)


def test_mutation_a_world_sign_instead_of_temple_nose_is_caught(d, monkeypatch):
    app = d.app
    _target(app, md.GAZE_TEMPORAL)
    monkeypatch.setattr(eye_gaze, "temporal_sign", lambda frame, eye: 1.0)
    _pad(app, 30.0, 0.0)
    with pytest.raises(AssertionError):
        _assert_per_eye(app)


def test_mutation_without_the_e6_gate_the_pad_drives_nothing(d, monkeypatch):
    app = d.app
    _, temporal = _target(app, md.GAZE_TEMPORAL)
    monkeypatch.setattr(type(app._objects), "gaze_poses", lambda self: False)
    monkeypatch.setattr(app._skeleton, "gaze_posed", lambda: False)
    _pad(app, -45.0)
    # what the E6 tests above assert - posed, a driven weight, S5 - all fail without the gate
    assert not app.posed and _weight(app, temporal) == 0 and _refused(app) is None
