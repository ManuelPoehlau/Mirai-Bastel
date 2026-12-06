"""AD-044 §12 (slice 3): the jaw-control scenario, as readable named steps in the AD-027 scenario style (the
`test_lid_scenario` pattern) - every step one or a few events through the public entry points, headless, on
`scenes/Gollum_Head_09_rigging_02.mirai.json` (edit object `Gollum_backup_noscale1 ZBrush`).

load -> assign `Kiefer` (an eye bone and a lid bone refused first) -> open it by hand in pose mode (E about X, W forward
and down) -> „Offen übernehmen“ (the picture unchanged, „Öffnen“ = 100) -> 50 % with the curve at 0 / 0.5 / 1 (the shown
head on `h + R_b·g_k(f)·t₁`) -> the shown surface equals `skinning.evaluate` with the expected channel -> the lower teeth
follow (`S_b ∘ T`) -> a manual nudge adds -> a Loop Insert refused while open -> `6` -> Loop Insert -> `6` -> the new
points follow -> Undo to the start and Redo to the end exact -> save -> load bit-exact (rig with the control,
`"view"."jaw"`, the shown surface) -> bone delete of `Kiefer` and Undo. Through all of it: `face_regions` and the
weights layer of every mesh are never written by a jaw command, and at the end they are what the start plus the one
Loop Insert give (the Loop Insert is the only step that writes them).

Mutation checks run by hand for the slice (AD-044 §19), each fails a step here: `f = 1` not the stored pose
(`capture_keeps_the_picture`), the slide turned with the jaw (`R·t` instead of `t`) and `g_k` replaced by `f`
(`half_open_on_every_curve`), override instead of add (`a_manual_nudge_adds`), the toggle leaving the jaw
(`loop_insert_at_the_jaw`), `without_bone` keeping a dead reference (`delete_the_jaw_bone_and_undo`).
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401
from core import Mesh
from core.rig import rest_frame
from mirai import bone_links, object_space
from mirai import jaw_controls as jc
from mirai import lid_controls as lc
from mirai.skin_weights import bone_share
from mirai.skinning import BonePose, evaluate, placement_of, skin_layer, skin_transforms
from tests.interaction_trace import CTRL_Y, CTRL_Z, HEIGHT, OVERLAYS, WIDTH, Driver, key
from tests.mesh_invariants import assert_layer_invariants
from tests.rig_support import E, POSE_MODE, POSE_TOGGLE, W, hold

SCENE = Path(__file__).resolve().parents[1] / "scenes" / "Gollum_Head_09_rigging_02.mirai.json"
pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum rigging scene is not in this checkout")

I, X, Y, Z = key("i"), key("x"), key("y"), key("z")
EDIT_OBJECT = "Gollum_backup_noscale1 ZBrush"
LOWER_TEETH = "LowerTeeth ZBrush"


# -- helpers ---------------------------------------------------------------------------------------------------------


def _bone(app, name):
    return next(b.id for b in app.scene.rig.bones if b.name == name)


def _obj(app, name):
    return next(o for o in app.scene.objects.values() if o.name == name)


def _app(m, v):
    return tuple(sum(m[i][k] * v[k] for k in range(3)) for i in range(3))


def _regions_and_weights(app) -> dict:
    """Per mesh object: its `face_regions` and its weights layer (`{point: value}`; None = no weights layer)."""
    out = {}
    for obj in app.scene.objects.values():
        mesh = obj.mesh
        if mesh is None:
            continue
        layer = skin_layer(mesh)
        out[obj.name] = (mesh.face_regions, None if layer is None else dict(mesh.layer_items(layer)))
    return out


class Untouched:
    """Every jaw command runs through `step`: regions and weights of every mesh are the same before and after it."""

    def __init__(self, app) -> None:
        self.app = app
        self.calls = 0

    def step(self, name: str, *args, **kw):
        before = _regions_and_weights(self.app)
        result = getattr(self.app, name)(*args, **kw)
        assert _regions_and_weights(self.app) == before, name
        self.calls += 1
        return result


def _shown_surface(app) -> dict:
    """What the edit object shows (the skin stage's surface mesh; at rest the mesh itself)."""
    app.update_viewport(0)
    surface = app.skin.provider.surface_mesh
    mesh = app.scene.mesh
    source = mesh if surface is None else surface
    return {v: tuple(source.vertex_position(v)) for v in mesh.all_vertex_ids()}


def _expected_channel(app, jaw):
    """The jaw channel by the AD's rule, computed here (§4.2): `f = 0` -> none; `f = 1` -> the stored `(C, t₁)`;
    else Rodrigues about `C`'s axis by `f·θ` and the slide `g_k(f)·t₁` with `g_k(f) = f·((1 − k) + k·f)`."""
    control = app.scene.rig.jaw_control(jaw)
    percent = app.jaw_value(jaw)
    if control is None or control.open_rotation is None or percent == 0:
        return None
    if percent == 100:
        return BonePose(rotation=control.open_rotation, translation=control.open_translation)
    f, k = percent / 100.0, control.curve
    axis, angle = lc.axis_angle(control.open_rotation)
    g = f * ((1.0 - k) + k * f)
    return BonePose(rotation=lc.rodrigues(axis, f * angle), translation=tuple(g * c for c in control.open_translation))


def _expected_pose(app) -> dict:
    """The user's pose with the expected jaw channel "added" on top (§4.4: `R_j·R_u`, `R_j·t_u + t_j`)."""
    pose = dict(app._skeleton.pose)
    jaw = next((b.id for b in app.scene.rig.bones if b.name == "Kiefer"), None)
    channel = None if jaw is None else _expected_channel(app, jaw)
    if channel is None:
        return pose
    user = pose.get(jaw)
    if user is None:
        pose[jaw] = channel
    else:
        rt = _app(channel.rotation, user.translation)
        rotation = tuple(tuple(sum(channel.rotation[i][m] * user.rotation[m][j] for m in range(3)) for j in range(3))
                         for i in range(3))
        pose[jaw] = BonePose(rotation=rotation, translation=tuple(a + b for a, b in zip(rt, channel.translation)),
                             scale=user.scale)
    return pose


def assert_the_shown_surface_is_the_definition(app) -> dict:
    """The edit object's drawn surface = `skinning.evaluate` with the user's pose and the expected jaw channel."""
    mesh = app.scene.mesh
    shown = _shown_surface(app)
    pose = _expected_pose(app)
    assert app.skin.provider.pose == pose or (not pose and not app.skin.provider.pose)
    edit = _obj(app, EDIT_OBJECT)
    expected = evaluate(mesh, None, app.scene.rig, pose, placement_of(edit)) if pose else {
        v: tuple(mesh.vertex_position(v)) for v in mesh.all_vertex_ids()}
    assert all(shown[v] == tuple(expected[v]) for v in mesh.all_vertex_ids())
    return shown


def _shown_head(app, bone):
    m, c = skin_transforms(app.scene.rig, app.skin.provider.pose)[bone]
    h = app.scene.rig.bone(bone).head
    return tuple(sum(m[i][k] * h[k] for k in range(3)) + c[i] for i in range(3))


def _jaw_points(app, jaw, share=0.5) -> list:
    mesh = app.scene.mesh
    return [v for v, value in mesh.layer_items(skin_layer(mesh)) if bone_share(value, jaw) > share]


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
    assert _obj(app, EDIT_OBJECT).mesh is app.scene.mesh
    assert app.scene.rig.jaw_controls == () and not app.posed
    return d


def assign_the_jaw(d, guard) -> object:
    """An eye bone (an eye object links to it) and a lid bone of a lid control are refused; then `Kiefer`, one step."""
    app = d.app
    jaw, eye = _bone(app, "Kiefer"), _bone(app, "Bone_Auge_Links")
    depth = len(app.history)
    assert not guard.step("assign_jaw_bone", eye) and jc.TEXT_EYE_BONE in app.status_message
    assert app.assign_lid_bones(eye, _bone(app, "Bone_Upper_Lid_Left"), None)
    assert not guard.step("assign_jaw_bone", _bone(app, "Bone_Upper_Lid_Left"))
    d.tap(CTRL_Z)  # the lid control was only the foil for the refusal
    assert len(app.history) == depth and app.scene.rig.lid_controls == ()
    assert guard.step("assign_jaw_bone", jaw), app.status_message
    assert len(app.history) == depth + 1 and app.scene.rig.jaw_controls == (jc.JawControl(jaw),)
    return jaw


def open_the_jaw_by_hand(d, jaw) -> None:
    """Pose mode (5), `Kiefer` current, X + E held (opening), then Z + W (forward) and Y + W (down)."""
    app = d.app
    d.motion(WIDTH * 0.5, HEIGHT * 0.6)
    d.tap(POSE_MODE)
    app.select_bone(jaw)
    rest_tail = app.scene.rig.bone(jaw).tail
    d.tap(X)
    hold(d, E, ((0, -25), (4, -20)))
    assert "rotated" in app.status_message and "constraint X" in app.status_message, app.status_message
    d.tap(Z)
    hold(d, W, ((0, 10),))
    d.tap(Y)
    hold(d, W, ((0, -6),))
    assert "moved" in app.status_message, app.status_message
    user = app._skeleton.pose[jaw]
    assert set(app._skeleton.pose) == {jaw} and user.translation != (0.0, 0.0, 0.0)
    rb, _ = rest_frame(app.scene.rig.bone(jaw))
    slide = _app(rb, user.translation)
    assert slide[1] < 0.0 < slide[2] and slide[0] == 0.0  # forward-down, on the plane
    m, c = skin_transforms(app.scene.rig, app.skin.provider.pose)[jaw]
    assert _app(m, rest_tail)[1] + c[1] < rest_tail[1]  # the chin goes down: it opens
    assert app.jaw_state().manual == (jaw,)  # condition B


def capture_keeps_the_picture(d, jaw, guard) -> None:
    """„Offen übernehmen“: the hand pose becomes the open pose, the drawn surface stays bit-exact, „Öffnen“ = 100, the
    user channel at rest. One Undo step."""
    app = d.app
    before = _shown_surface(app)
    user = app._skeleton.pose[jaw]
    depth = len(app.history)
    assert guard.step("jaw_capture_blocker", jaw) is None
    assert guard.step("capture_jaw_open", jaw), app.status_message
    assert len(app.history) == depth + 1
    control = app.scene.rig.jaw_control(jaw)
    assert control.open_rotation == user.rotation and control.open_translation == user.translation  # on the plane
    assert app._skeleton.pose == {} and app.jaw_value(jaw) == 100 and app.posed
    assert _shown_surface(app) == before  # f = 1 is the stored pose (§4.2)
    assert_the_shown_surface_is_the_definition(app)


def half_open_on_every_curve(d, jaw, guard) -> None:
    """50 % (and 25 / 75 %) with the curve at 0 / 0.5 / 1: the shown head on `h + R_b·g_k(f)·t₁` (pivot invariance and
    the slide along the rest frame, never turned by the jaw), the surface the definition. The curve: one step each."""
    app = d.app
    rb, h = rest_frame(app.scene.rig.bone(jaw))
    t1 = app.scene.rig.jaw_control(jaw).open_translation
    depth = len(app.history)
    for k in (0.0, 0.5, 1.0):
        guard.step("set_jaw_curve", jaw, k)
        assert app.scene.rig.jaw_control(jaw).curve == k
        for percent in (25, 50, 75):
            assert guard.step("set_jaw_value", jaw, percent)
            f = percent / 100.0
            g = f * ((1.0 - k) + k * f)
            expected = tuple(h[i] + _app(rb, tuple(g * c for c in t1))[i] for i in range(3))
            assert all(abs(a - b) <= 1e-15 for a, b in zip(_shown_head(app, jaw), expected)), (k, percent)
            assert_the_shown_surface_is_the_definition(app)
    assert len(app.history) == depth + 3  # 0.5 -> 0 -> 0.5 -> 1: one step each
    assert guard.step("set_jaw_curve", jaw, 0.5) and not guard.step("set_jaw_curve", jaw, 0.5)  # unchanged: no step
    assert len(app.history) == depth + 4
    assert guard.step("set_jaw_value", jaw, 50)


def the_lower_teeth_follow(d, jaw) -> None:
    """`LowerTeeth ZBrush` follows `Kiefer` (AD-036): its drawn placement is `S_b ∘ T` with the jaw's shown transform."""
    app = d.app
    teeth = _obj(app, LOWER_TEETH)
    assert teeth.bone == jaw
    skin = skin_transforms(app.scene.rig, app.skin.provider.pose)[jaw]
    app.update_viewport(0)
    drawn = app.viewport.object_entries[teeth.id].model_matrix
    expected = object_space.placement_matrix(bone_links.follow(teeth.transform, teeth.pivot, skin), teeth.pivot)
    assert len(drawn) == len(expected) == 16 and max(abs(a - b) for a, b in zip(drawn, expected)) <= 1e-12
    rest = object_space.placement_matrix(teeth.transform, teeth.pivot)
    assert max(abs(a - b) for a, b in zip(drawn, rest)) > 1e-4  # it moved


def a_manual_nudge_adds(d, jaw) -> None:
    """While half open, W on the jaw: the drawn channel is "add" (`R_j·t_u + t_j`), not the slider alone; the panel's
    state names it (condition B); its reset brings the pure slider channel back."""
    app = d.app
    app.select_bone(jaw)
    d.tap(Z)
    hold(d, W, ((0, 4),))
    user = app._skeleton.pose[jaw]
    assert user.translation != (0.0, 0.0, 0.0) and app.jaw_state().manual == (jaw,)
    slider = _expected_channel(app, jaw)
    assert app.skin.provider.pose[jaw] == _expected_pose(app)[jaw] != slider
    assert_the_shown_surface_is_the_definition(app)
    assert app.reset_bone_pose(jaw), app.status_message
    assert app._skeleton.pose == {} and app.jaw_state().manual == ()
    assert app.skin.provider.pose[jaw] == slider


def loop_insert_at_the_jaw(d, jaw) -> Mesh:
    """Refused while open (the text names `6`); `6` = rest (the jaw at 0, nothing posed), `2`, an edge in the jaw's
    points, I; `6` = the jaw again (the value as before)."""
    app = d.app
    d.tap(POSE_MODE)  # leave pose mode: the edit tools again
    mesh = app.scene.mesh
    point = max(_jaw_points(app, jaw), key=lambda v: int(v))
    d.tap(key("2"))
    edge = max(mesh.vertex_edges(point), key=lambda e: int(e))
    app.selection.edges = {edge}
    state = mesh.export_state()
    values = app.jaw_values
    d.tap(I)
    assert app.status_message == "Loop Insert: the mesh is posed (6 = rest pose)" and mesh.export_state() == state
    d.tap(POSE_TOGGLE)
    assert not app.posed and app.jaw_values.is_zero
    ref = Mesh.from_state(mesh.export_state())
    app.selection.edges = {edge}
    d.tap(I)
    assert app.status_message.startswith("Loop Insert"), app.status_message
    assert len(list(mesh.all_vertex_ids())) > len(state["vertices"])
    assert_layer_invariants(mesh)
    d.tap(POSE_TOGGLE)
    assert app.posed and app.jaw_values == values
    return ref


def the_new_points_follow_the_jaw(d, jaw, ref) -> None:
    app = d.app
    mesh = app.scene.mesh
    new = [v for v in mesh.all_vertex_ids() if not ref.is_valid_vertex(v)]
    on_jaw = [v for v in new if bone_share(mesh.layer_value(skin_layer(mesh), v), jaw) > 0.0]
    assert on_jaw, "the loop crosses the jaw's points"
    shown = assert_the_shown_surface_is_the_definition(app)
    assert any(math.dist(shown[v], mesh.vertex_position(v)) > 1e-6 for v in on_jaw)


def undo_to_the_start_and_redo_to_the_end(d, start, start_depth, regions_start) -> None:
    """Exact on the document (mesh, rig with its control). „Öffnen“ is view state: it goes with its control on Undo and
    does not come back on Redo, except the capture's companion (100 %, bake semantics)."""
    app = d.app
    end = _document(app)
    steps = len(app.history) - start_depth
    for _ in range(steps):
        d.tap(CTRL_Z)
    assert _document(app) == start and app.jaw_values.is_zero
    assert _regions_and_weights(app) == regions_start
    for _ in range(steps):
        d.tap(CTRL_Y)
    assert _document(app) == end
    assert_the_shown_surface_is_the_definition(app)


def save_and_load(d, jaw, tmp_path, guard) -> Driver:
    """Saved at 60 %: the loaded scene has the same rig (the control), the same value (it opens posed, the L5 rule),
    and draws the same surface, bit-exact."""
    app = d.app
    app._skeleton.set_pose({})
    assert guard.step("set_jaw_value", jaw, 60)
    rig, values = app.scene.rig, app.jaw_values
    shown = _shown_surface(app)
    path = tmp_path / "jaw.mirai.json"
    assert app.save_scene_file(path), app.status_message
    e = Driver("cube")
    other = e.app
    other.load_scene("file", scene_path=path, **OVERLAYS)
    other.set_viewport_size(WIDTH, HEIGHT)
    assert other.scene.rig == rig and other.jaw_values == values and other.posed
    assert _shown_surface(other) == shown
    assert_the_shown_surface_is_the_definition(other)
    assert _regions_and_weights(other) == _regions_and_weights(app)
    return e


def delete_the_jaw_bone_and_undo(d) -> None:
    """Deleting `Kiefer` takes its control in the same Undo step (no dead reference); Undo brings bone, weights and the
    control back."""
    app = d.app
    jaw = _bone(app, "Kiefer")
    control = app.scene.rig.jaw_control(jaw)
    before, regions = _document(app), _regions_and_weights(app)
    app.select_bone(jaw)
    assert app.delete_bone(jaw), app.status_message
    assert app.scene.rig.jaw_controls == () and app.jaw_values.is_zero
    assert_the_shown_surface_is_the_definition(app)
    d.tap(CTRL_Z)
    assert _document(app) == before and app.scene.rig.jaw_control(jaw) == control
    assert _regions_and_weights(app) == regions


# -- the scenario ----------------------------------------------------------------------------------------------------


def test_the_jaw_control_scenario(tmp_path):
    d = load()
    app = d.app
    guard = Untouched(app)
    start, start_depth = _document(app), len(app.history)
    regions_start = _regions_and_weights(app)
    jaw = assign_the_jaw(d, guard)
    open_the_jaw_by_hand(d, jaw)
    capture_keeps_the_picture(d, jaw, guard)
    half_open_on_every_curve(d, jaw, guard)
    the_lower_teeth_follow(d, jaw)
    a_manual_nudge_adds(d, jaw)
    assert _regions_and_weights(app) == regions_start  # nothing before the Loop Insert wrote them
    ref = loop_insert_at_the_jaw(d, jaw)
    regions_loop = _regions_and_weights(app)
    assert {n for n in regions_loop if regions_loop[n] != regions_start[n]} == {EDIT_OBJECT}
    the_new_points_follow_the_jaw(d, jaw, ref)
    undo_to_the_start_and_redo_to_the_end(d, start, start_depth, regions_start)
    assert _regions_and_weights(app) == regions_loop
    loaded = save_and_load(d, jaw, tmp_path, guard)
    delete_the_jaw_bone_and_undo(loaded)
    # from start to end: every mesh's regions and weights are the start's, except what the one Loop Insert wrote
    assert _regions_and_weights(loaded.app) == regions_loop
    assert guard.calls == 21  # every jaw command of the scenario went through the guard
