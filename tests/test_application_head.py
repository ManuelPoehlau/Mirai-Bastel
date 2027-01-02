"""AD-053 §23.3: the head's turn, nod and tilt - the bone, the matrix' directions, the values as view state (saved, `6`,
clamped, refused without a bone), the gaze carried along, keys, and a take's head pose as sampled tracks."""

import json
import math

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401
from mirai import head_controls as hc
from mirai.animation import channels as kinds
from mirai.capture import importer, regions
from mirai.skinning import skin_transforms
from tests.test_application_jaw import SCENE, _ids, _load
from tests.rig_support import E as KEY_E

pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum rigging scene is not in this checkout")


@pytest.fixture()
def d():
    return _load()


def _turn(app, v):
    """`v` (a world direction at rest) as the shown head bone carries it."""
    m, _t = skin_transforms(app.scene.rig, app.skin.provider.pose)[app.head_bone()]
    return tuple(sum(m[i][k] * v[k] for k in range(3)) for i in range(3))


def test_the_head_bone_is_found_without_a_setup(d):
    app = d.app
    assert app.head_bone() == _ids(app)["Hals"]
    assert app.head_channel("yaw") == kinds.head_channel(_ids(app)["Hals"], "yaw")


def test_the_three_values_turn_the_face_the_way_their_names_say(d):
    app = d.app
    assert app.set_head_value("yaw", 30)
    x, y, z = _turn(app, (0.0, 0.0, 1.0))  # the nose
    assert x == pytest.approx(0.5) and y == pytest.approx(0.0, abs=1e-9) and z > 0.8
    app.reset_head()
    assert app.head_values.is_zero and not app.posed
    app.set_head_value("pitch", 30)
    assert _turn(app, (0.0, 0.0, 1.0))[1] == pytest.approx(0.5)  # up
    app.reset_head()
    app.set_head_value("roll", 30)
    assert _turn(app, (0.0, 1.0, 0.0))[0] == pytest.approx(-0.5)  # the crown goes to the viewer's left


def test_values_are_view_state_clamped_and_go_to_rest_with_the_pose(d):
    app = d.app
    steps = len(app.history)
    app.set_head_value("yaw", 500)
    assert app.head_values.yaw == hc.MAX_DEGREES and len(app.history) == steps and app.posed
    assert "Kopf" in app._skeleton.pose_label()
    assert not app.set_head_value("yaw", float("nan"))
    app._skeleton.toggle_rest()
    assert app.head_values.is_zero and not app.posed
    app._skeleton.toggle_rest()
    assert app.head_values.yaw == hc.MAX_DEGREES


def test_values_are_saved_only_when_set_and_come_back(d, tmp_path):
    app, path = d.app, tmp_path / "head.mirai.json"
    assert app.save_scene_file(path) and "head" not in json.loads(path.read_text())["view"]
    app.set_head_value("yaw", 12.5)
    shown = dict(app.skin.provider.pose)
    assert app.save_scene_file(path)
    loaded = _load(path).app
    assert loaded.head_values == app.head_values and loaded.skin.provider.pose == shown


def test_keys_are_evaluated_and_undo_takes_them_back(d):
    app = d.app
    yaw = app.head_channel("yaw")
    app.set_animation_frame(1)
    assert app.key_property(yaw), app.status_message
    app.set_animation_frame(11)
    app.set_head_value("yaw", 20)
    assert app.key_property(yaw)
    app.set_animation_frame(6)
    assert 0 < app.head_values.yaw < 20
    app.set_animation_frame(11)
    assert app.head_values.yaw == 20
    app.history.undo()
    assert len(app.scene.animation.track(yaw).keys) == 1


def test_a_gesture_on_a_turned_head_follows_the_mouse(d):
    """The pose gesture works on the shown bone, as on an open jaw (AD-044 §17 point 4)."""
    app = d.app
    app.set_head_value("yaw", 40)
    head = app.head_bone()
    from mirai.controllers.skeleton import BoneGesture
    from mirai.interaction import commands

    gesture = BoneGesture(app._skeleton, commands.ROTATE, KEY_E, (0.0, 0.0), head)
    gesture.axis, gesture.angle = (1.0, 0.0, 0.0), math.radians(10)
    before = np.array(skin_transforms(app.scene.rig, app.skin.provider.pose)[head][0])
    app._skeleton.set_pose({head: gesture._local_now()})
    after = np.array(skin_transforms(app.scene.rig, app.skin.provider.pose)[head][0])
    c, s = math.cos(math.radians(10)), math.sin(math.radians(10))
    assert after @ before.T == pytest.approx(np.array([[1, 0, 0], [0, c, -s], [0, s, c]]), abs=1e-9)


def test_a_takes_head_pose_becomes_three_curves_around_its_own_middle(d):
    yaw = np.array([10.0, 10.0, 10.0, 25.0, np.nan])
    matrices = np.zeros((5, 4, 4))
    for i, y in enumerate(yaw):
        if np.isfinite(y):
            matrices[i, :3, :3] = np.array(hc.matrix(y, 5.0, 2.0)) * 1.3  # MediaPipe's pose carries a scale
    face = np.isfinite(yaw)
    turn = importer.head_angles(matrices, face)
    assert turn[:3] == pytest.approx(np.zeros((3, 3)), abs=1e-6) and turn[3, 0] == pytest.approx(15.0, abs=0.3)
    assert np.isnan(turn[4]).all()
    none = np.zeros(0)
    plan = importer.plan(t_ms=np.arange(5) * 100.0, face=face, rows=none, weights=none, jaw_deg=none, names=(), eyes=None,
                         rig=d.app.scene.rig, head=None, bound={}, head_turn=turn,
                         opts=importer.Options(fps=10.0, start=1, head_smooth=1))
    assert [s.channel for s in plan.samples] == [d.app.head_channel(a) for a in hc.AXES]
    assert plan.samples[0].values[4] == plan.samples[0].values[3]  # held without a face
    assert {regions.of_channel(s.channel, {}) for s in plan.samples} == {"kopf"}
    assert importer.head_angles(matrices, np.zeros(5, bool)) is None


def test_preparing_the_head_makes_the_skull_follow_in_one_undo_step(d):
    """Without weights the skull stays while jaw, lids and eyes turn: the face tears."""
    app = d.app
    obj = app.scene.edit_object
    mesh = obj.mesh
    top = max(mesh.all_vertex_ids(), key=lambda v: mesh.vertex_position(v)[1])
    from mirai.skinning import skin_layer

    layer = skin_layer(mesh)
    before = {v: mesh.layer_value(layer, v) for v in mesh.all_vertex_ids()}
    assert not app.head_ready()
    app.set_head_value("yaw", 10)
    steps = len(app.history)
    assert app.prepare_head(), app.status_message
    assert app.head_ready() and len(app.history) == steps + 1
    head = int(app.head_bone())
    assert dict(mesh.layer_value(layer, top))[head] == pytest.approx(1.0)
    for v, old in before.items():
        new = dict(mesh.layer_value(layer, v))
        assert sum(new.values()) <= 1.0 + 1e-6 and len(new) <= 4
        if len(old) < 4:
            assert all(new[k] == pytest.approx(w) for k, w in old if k != head)  # the other bones keep theirs
    upper = [o for o in app.scene.objects.values() if o.name.startswith("UpperTeeth")]
    assert upper and all(o.bone == head for o in upper)
    assert not app.prepare_head() and "nichts zu tun" in app.status_message
    app.history.undo()
    assert not app.head_ready() and {v: mesh.layer_value(layer, v) for v in before} == before
    assert all(o.bone is None for o in upper)


def test_the_fade_runs_up_the_neck_and_ignores_the_slant(d):
    rig, bone = d.app.scene.rig, d.app.head_bone()
    b = rig.bone(bone)
    low = tuple(b.head[i] - 0.5 * (b.tail[i] - b.head[i]) for i in range(3))
    assert hc.carry(rig, bone, low) == 0.0 and hc.carry(rig, bone, b.tail) == 1.0
    in_front = (b.tail[0], b.tail[1], b.tail[2] + 5.0)
    assert hc.carry(rig, bone, in_front) == 1.0
