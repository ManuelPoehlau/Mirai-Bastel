"""AD-043 §12 (slice 3): the lid scenario, as readable named steps in the AD-027 scenario style (the `test_jaw_scenario` /
`test_rigid_parts_scenario` pattern) - every step one or a few events through the public entry points, headless, on
`scenes/Gollum_Head_09_rigging_02.mirai.json` (edit object `Gollum_backup_noscale1 ZBrush`).

load -> assign the left control (a lid bone off the eye centre refused, then the real bones) -> pose both left lid bones
in pose mode (E) -> capture (the picture unchanged, `Blinzeln L` = 100) -> „Rechts aus Links“ (the right closed rotation
= `F·C·F`) -> each slider alone at 50 / 100 / −30 % and the sums (clamp at 100) -> the shown surface equals
`skinning.evaluate` with the expected channels -> a manual nudge during a blink adds (condition B names it) -> a Loop
Insert across the upper lid refused while blinking -> `6` -> Loop Insert -> `6` -> the new points follow the lid -> Undo
to the start and Redo to the end exact -> save -> load bit-exact (rig with controls, view lid values, the shown surface)
-> bone delete of a lid bone and Undo.

Mutation checks run by hand for the slice (AD-043 §19), each fails a step here: `f = 1` not the stored matrix
(`capture_keeps_the_picture`), override instead of add (`a_manual_nudge_adds`), the toggle leaving the lids
(`loop_insert_across_the_upper_lid`), the mirror without the flips (`mirror_to_the_right`), `without_bone` keeping a dead
reference (`delete_a_lid_bone_and_undo`).
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401
from core import Mesh
from mirai import lid_controls as lc
from mirai.skin_weights import bone_share
from mirai.skinning import BonePose, evaluate, placement_of, skin_layer
from tests.interaction_trace import CTRL_Y, CTRL_Z, HEIGHT, OVERLAYS, WIDTH, Driver, key
from tests.mesh_invariants import assert_layer_invariants
from tests.rig_support import E, POSE_MODE, POSE_TOGGLE, hold

SCENE = Path(__file__).resolve().parents[1] / "scenes" / "Gollum_Head_09_rigging_02.mirai.json"
pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum rigging scene is not in this checkout")

I = key("i")
EDIT_OBJECT = "Gollum_backup_noscale1 ZBrush"
SLOTS_PER_EYE = ("blink", "upper", "lower")


# -- helpers ---------------------------------------------------------------------------------------------------------


def _bone(app, name):
    return next(b.id for b in app.scene.rig.bones if b.name == name)


def _lids(app):
    """(eye, upper, lower) left and right."""
    names = ("Bone_Auge_Links", "Bone_Upper_Lid_Left", "Bone_Lower_Lid_Left",
             "Bone_Auge_Rechts", "Bone_Upper_Lid_Right", "Bone_Lower_Lid_Right")
    ids = [_bone(app, n) for n in names]
    return tuple(ids[:3]), tuple(ids[3:])


def _shown_surface(app) -> dict:
    """What the edit object shows (the skin stage's surface mesh)."""
    app.update_viewport(0)
    surface = app.skin.provider.surface_mesh
    mesh = app.scene.mesh
    if surface is None:  # at rest: the mesh itself
        return {v: tuple(mesh.vertex_position(v)) for v in mesh.all_vertex_ids()}
    return {v: tuple(surface.vertex_position(v)) for v in mesh.all_vertex_ids()}


def _expected_channels(app) -> dict:
    """The lid channels by the AD's rule, computed here (§4.1 / §4.2): per lid `f = clamp(B + B_s + L_s, ±100) / 100`,
    `f = 0` -> none, `f = 1` -> the stored closed matrix, else Rodrigues about its axis by `f` times its angle."""
    rig, values = app.scene.rig, app.lid_values
    out = {}
    for c in rig.lid_controls:
        b, u, lo = values.eye(c.eye)
        for bone, closed, own in ((c.upper, c.upper_closed, u), (c.lower, c.lower_closed, lo)):
            if bone is None or closed is None:
                continue
            percent = max(-100, min(100, values.blink + b + own))
            if percent == 0:
                continue
            if percent == 100:
                out[bone] = closed
            else:
                axis, angle = lc.axis_angle(closed)
                out[bone] = lc.rodrigues(axis, percent / 100.0 * angle)
    return out


def _expected_pose(app) -> dict:
    """The user's pose with the expected lid channels composed on top ("add", §4.4)."""
    pose = dict(app._skeleton.pose)
    for bone, rotation in _expected_channels(app).items():
        pose[bone] = lc.compose(rotation, pose.get(bone))
    return pose


def assert_the_shown_surface_is_the_definition(app) -> dict:
    """The edit object's drawn surface = `skinning.evaluate` with the user's pose and the expected lid channels."""
    mesh = app.scene.mesh
    shown = _shown_surface(app)
    pose = _expected_pose(app)
    assert app.skin.provider.pose == pose or (not pose and not app.skin.provider.pose)
    edit = next(o for o in app.scene.objects.values() if o.mesh is mesh)
    expected = evaluate(mesh, None, app.scene.rig, pose, placement_of(edit)) if pose else {
        v: tuple(mesh.vertex_position(v)) for v in mesh.all_vertex_ids()}
    assert all(shown[v] == tuple(expected[v]) for v in mesh.all_vertex_ids())
    return shown


def _fcf(c):
    """`F·C·F` with `F = diag(−1, 1, 1)` as a plain matrix product (the test's own oracle, not `lid_controls.flip_x`)."""
    f = ((-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))

    def mul(a, b):
        return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))

    return mul(mul(f, c), f)


def _lid_points(app, bone, share=0.5) -> list:
    mesh = app.scene.mesh
    layer = skin_layer(mesh)
    return [v for v, value in mesh.layer_items(layer) if bone_share(value, bone) > share]


def _document(app):
    state = app.scene.mesh.export_state()
    return {k: v for k, v in state.items() if not k.endswith("_counter")}, app.scene.rig


# -- the steps -------------------------------------------------------------------------------------------------------


def load() -> Driver:
    d = Driver("cube")
    app = d.app
    app.load_scene("file", scene_path=SCENE, **OVERLAYS)
    app.set_viewport_size(WIDTH, HEIGHT)
    app.update_viewport(0)
    edit = next(o for o in app.scene.objects.values() if o.mesh is app.scene.mesh)
    assert edit.name == EDIT_OBJECT and app.scene.rig.lid_controls == () and not app.posed
    return d


def assign_the_left_control(d, left) -> None:
    """The jaw as the upper lid is refused (its head is not at the eye centre); then the real bones, one Undo step."""
    app = d.app
    eye, up, lo = left
    depth = len(app.history)
    assert not app.assign_lid_bones(eye, _bone(app, "Kiefer"), lo)
    assert lc.TEXT_HEAD_OFF in app.status_message and len(app.history) == depth
    assert app.assign_lid_bones(eye, up, lo), app.status_message
    assert len(app.history) == depth + 1


def close_the_left_eye_by_hand(d, left) -> None:
    """Pose mode (5), each lid bone current in turn, E held with the mouse (free turn about the view axis)."""
    app = d.app
    _, up, lo = left
    d.motion(WIDTH * 0.62, HEIGHT * 0.42)
    d.tap(POSE_MODE)
    for bone, steps in ((up, ((0, -30), (6, -24))), (lo, ((0, 12), (3, 6)))):
        app.select_bone(bone)
        hold(d, E, steps)
        assert app.status_message.startswith("Pose:"), app.status_message
    pose = app._skeleton.pose
    assert set(pose) == {up, lo} and all(pose[b].translation == (0.0, 0.0, 0.0) for b in (up, lo))
    # condition B: both lid bones carry a manual turn
    assert app.lid_state().manual == (up, lo)


def capture_keeps_the_picture(d, left) -> tuple:
    """„Geschlossen übernehmen“: the manual turns become the closed pose, the drawn surface stays bit-exact, `Blinzeln L`
    = 100, the manual channels at rest. One Undo step."""
    app = d.app
    eye, up, lo = left
    before = _shown_surface(app)
    pose = dict(app._skeleton.pose)
    depth = len(app.history)
    assert app.capture_lid_closed(eye), app.status_message
    assert len(app.history) == depth + 1
    control = app.scene.rig.lid_control(eye)
    assert control.upper_closed == pose[up].rotation and control.lower_closed == pose[lo].rotation
    assert app._skeleton.pose == {} and app.lid_value((eye, "blink")) == 100 and app.posed
    assert _shown_surface(app) == before  # the picture unchanged (f = 1 is the stored matrix, §4.2)
    assert_the_shown_surface_is_the_definition(app)
    return control.upper_closed, control.lower_closed


def mirror_to_the_right(d, left, right, closed) -> None:
    """„Rechts aus Links“: the right control on the AD-041 pairs, its closed rotations `F·C·F` bit-exact."""
    app = d.app
    depth = len(app.history)
    assert app.mirror_lid_control(left[0]), app.status_message
    assert len(app.history) == depth + 1
    c = app.scene.rig.lid_control(right[0])
    assert (c.upper, c.lower) == right[1:]
    assert c.upper_closed == _fcf(closed[0]) and c.lower_closed == _fcf(closed[1])
    assert c.upper_closed != closed[0] and c.lower_closed != closed[1]


def each_slider_alone_and_the_sums(d, left, right) -> None:
    """Each of the seven sliders alone at 50 / 100 / −30 %, then sums that clamp at 100; after every step the drawn
    surface is `evaluate` with the expected channels. View state: no History entry."""
    app = d.app
    depth = len(app.history)
    assert app.set_lid_value((left[0], "blink"), 0)
    assert app.lid_values.is_zero and not app.posed
    slots = [lc.BLINK] + [(eye, kind) for kind in SLOTS_PER_EYE for eye in (left[0], right[0])]
    moved_any = set()
    for slot in slots:
        for percent in (50, 100, -30):
            assert app.set_lid_value(slot, percent)
            assert app.lid_value(slot) == percent and app.posed
            channels = _expected_channels(app)
            assert channels, slot
            moved_any |= set(channels)
            assert_the_shown_surface_is_the_definition(app)
        assert app.set_lid_value(slot, 0)
    assert moved_any == {left[1], left[2], right[1], right[2]}
    # the sums: 60 + 30 + 30 = 120 -> the upper left lid clamps at 100 (exactly the closed pose); the lower at 90
    assert app.set_lid_value(lc.BLINK, 60)
    assert app.set_lid_value((left[0], "blink"), 30)
    assert app.set_lid_value((left[0], "upper"), 30)
    assert app.lid_values.fractions(left[0]) == (1.0, 0.9)
    assert app.lid_values.fractions(right[0]) == (0.6, 0.6)
    channels = _expected_channels(app)
    assert channels[left[1]] == app.scene.rig.lid_control(left[0]).upper_closed
    assert_the_shown_surface_is_the_definition(app)
    # a slider value outside the range is clamped
    assert app.set_lid_value((right[0], "lower"), 250) and app.lid_value((right[0], "lower")) == 100
    assert app.set_lid_value((right[0], "lower"), 0)
    assert len(app.history) == depth


def a_manual_nudge_adds(d, left) -> None:
    """While blinking, E on the upper lid: the drawn channel is slider ∘ manual ("add", L3), not the slider alone; the
    panel's state names the manual turn (condition B); its reset brings the pure slider channel back."""
    app = d.app
    _, up, _ = left
    app.select_bone(up)
    hold(d, E, ((5, -6),))
    user = app._skeleton.pose[up]
    assert not user.is_identity and up in app.lid_state().manual
    slider = _expected_channels(app)[up]
    assert app.skin.provider.pose[up] == lc.compose(slider, user) != BonePose(rotation=slider)
    assert_the_shown_surface_is_the_definition(app)
    assert app.reset_bone_pose(up), app.status_message
    assert up not in app._skeleton.pose and app.lid_state().manual == ()
    assert app.skin.provider.pose[up] == BonePose(rotation=slider)


def loop_insert_across_the_upper_lid(d, left) -> tuple:
    """Refused while blinking (the text names `6`); `6` = rest (sliders 0, nothing posed), `2`, an edge across the
    upper lid, I; `6` = the lids again (the values as before)."""
    app = d.app
    _, up, _ = left
    d.tap(POSE_MODE)  # leave pose mode: the edit tools again
    mesh = app.scene.mesh
    lid = max(_lid_points(app, up), key=lambda v: int(v))
    d.tap(key("2"))
    edge = max(mesh.vertex_edges(lid), key=lambda e: int(e))
    app.selection.edges = {edge}
    state = mesh.export_state()
    values = app.lid_values
    d.tap(I)
    assert app.status_message == "Loop Insert: the mesh is posed (6 = rest pose)" and mesh.export_state() == state
    d.tap(POSE_TOGGLE)
    assert not app.posed and app.lid_values.is_zero
    ref = Mesh.from_state(mesh.export_state())
    app.selection.edges = {edge}
    d.tap(I)
    assert app.status_message.startswith("Loop Insert"), app.status_message
    assert len(list(mesh.all_vertex_ids())) > len(state["vertices"])
    assert_layer_invariants(mesh)
    d.tap(POSE_TOGGLE)
    assert app.posed and app.lid_values == values
    return ref


def the_new_points_follow_the_lid(d, left, ref) -> None:
    app = d.app
    mesh = app.scene.mesh
    new = [v for v in mesh.all_vertex_ids() if not ref.is_valid_vertex(v)]
    on_lid = [v for v in new if bone_share(mesh.layer_value(skin_layer(mesh), v), left[1]) > 0.0]
    assert on_lid, "the loop crosses the upper lid"
    shown = assert_the_shown_surface_is_the_definition(app)
    assert any(math.dist(shown[v], mesh.vertex_position(v)) > 1e-6 for v in on_lid)


def undo_to_the_start_and_redo_to_the_end(d, start, start_depth) -> None:
    """Exact on the document (mesh, rig with its controls). The sliders are view state: a value goes with its control on
    Undo and does not come back on Redo, except the capture's companion (`Blinzeln L` = 100, bake semantics)."""
    app = d.app
    end = _document(app)
    steps = len(app.history) - start_depth
    for _ in range(steps):
        d.tap(CTRL_Z)
    assert _document(app) == start and app.lid_values.is_zero
    for _ in range(steps):
        d.tap(CTRL_Y)
    assert _document(app) == end
    assert_the_shown_surface_is_the_definition(app)


def save_and_load(d, tmp_path) -> Driver:
    """Saved with some slider values: the loaded scene has the same rig (controls), the same values (it opens posed,
    L5) and draws the same surface, bit-exact."""
    app = d.app
    left, right = _lids(app)
    app._skeleton.set_pose({})
    assert app.set_lid_value(lc.BLINK, 35) and app.set_lid_value((right[0], "upper"), -20)
    rig, values = app.scene.rig, app.lid_values
    shown = _shown_surface(app)
    path = tmp_path / "lids.mirai.json"
    assert app.save_scene_file(path), app.status_message
    e = Driver("cube")
    other = e.app
    other.load_scene("file", scene_path=path, **OVERLAYS)
    other.set_viewport_size(WIDTH, HEIGHT)
    assert other.scene.rig == rig and other.lid_values == values and other.posed
    assert _shown_surface(other) == shown
    assert_the_shown_surface_is_the_definition(other)
    return e


def delete_a_lid_bone_and_undo(d) -> None:
    """Deleting the lower left lid bone: the control loses that side in the same Undo step (no dead reference); Undo
    brings the bone, its weights and the control back."""
    app = d.app
    left, _ = _lids(app)
    control = app.scene.rig.lid_control(left[0])
    before = _document(app)
    app.select_bone(left[2])
    assert app.delete_bone(left[2]), app.status_message
    after = app.scene.rig.lid_control(left[0])
    assert after.lower is None and after.lower_closed is None and after.upper == control.upper
    assert left[2] not in {b for c in app.scene.rig.lid_controls for b in c.bone_ids()}
    assert_the_shown_surface_is_the_definition(app)
    d.tap(CTRL_Z)
    assert _document(app) == before and app.scene.rig.lid_control(left[0]) == control


# -- the scenario ----------------------------------------------------------------------------------------------------


def test_the_lid_scenario(tmp_path):
    d = load()
    app = d.app
    left, right = _lids(app)
    start, start_depth = _document(app), len(app.history)
    assign_the_left_control(d, left)
    close_the_left_eye_by_hand(d, left)
    closed = capture_keeps_the_picture(d, left)
    mirror_to_the_right(d, left, right, closed)
    each_slider_alone_and_the_sums(d, left, right)
    a_manual_nudge_adds(d, left)
    ref = loop_insert_across_the_upper_lid(d, left)
    the_new_points_follow_the_lid(d, left, ref)
    undo_to_the_start_and_redo_to_the_end(d, start, start_depth)
    loaded = save_and_load(d, tmp_path)
    delete_a_lid_bone_and_undo(loaded)
