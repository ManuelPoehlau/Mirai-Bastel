"""AD-045 slice 1 (part A, Manu 2026-12-04 K2/K3): a morph target's editing view in the pose, on
`scenes/Gollum_Head_09_rigging_02.mirai.json` - the view is the pose of the mix with the target at 100 % and the other
targets as dialled (`skinning.evaluate` of `morph_mix.evaluate`, bit for bit), every stroke goes back through the
point's skin map (the oracle `evaluate(b + d') == V_old + Δ` <= 1e-12 for W / E / R, Soft, Smooth and a Brush Mode
stroke, jaw and lid poses, a second target dialled), Undo / Redo exact, the view follows pose and weight changes (never
in the middle of a gesture), topology stays refused, an ill-conditioned point refuses the stroke, a mutation (`p − b`)
fails the oracle, the twins beside a posed view are drawn posed. At rest the view is unchanged (`test_morph_targets`,
`test_morph_view_twins`). Headless."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401
from core import SelectionMode
from core.mesh import LayerKind
from mirai import morph_mix, morph_targets, object_space
from mirai.controllers.objects import VIEW_TWIN
from mirai.interaction.input import Input
from mirai.skinning import BonePose, evaluate, placement_of, point_affine, skin_layer
from tests.brush_support import I, open_mode, set_radius, stroke
from tests.interaction_trace import HEIGHT, OVERLAYS, WIDTH, Driver

SCENE = Path(__file__).resolve().parents[1] / "scenes" / "Gollum_Head_09_rigging_02.mirai.json"
pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum rigging scene is not in this checkout")

V, F = SelectionMode.VERTEX, SelectionMode.FACE
ORACLE = 1e-12


def _key(value: str, *modifiers: str) -> Input:
    return Input("key", value, frozenset(modifiers))


TAB, CTRL_Z, CTRL_Y, SOFT, SHIFT_S = _key("tab"), _key("z", "ctrl"), _key("y", "ctrl"), _key("o"), _key("s", "shift")


def _x_turn(degrees: float):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return ((1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c))


def _load():
    d = Driver("cube")
    app = d.app
    app.load_scene("file", scene_path=SCENE, **OVERLAYS)
    app.set_viewport_size(WIDTH, HEIGHT)
    app.update_viewport(0)
    return app


def _bones(app) -> dict:
    return {b.name: b.id for b in app.scene.rig.bones}


#: name -> (bones, degrees about the rest frame's X): the probe poses of AD-045 §2.2
POSES = {
    "jaw 25": (("Kiefer",), 25.0),
    "jaw 40": (("Kiefer",), 40.0),
    "lids 35": (("Bone_Upper_Lid_Left", "Bone_Upper_Lid_Right"), 35.0),
    "lids 70": (("Bone_Upper_Lid_Left", "Bone_Upper_Lid_Right"), 70.0),
}


def _pose(app, name: str) -> tuple:
    names, degrees = POSES[name]
    ids = _bones(app)
    app._skeleton.set_pose({ids[n]: BonePose(rotation=_x_turn(degrees)) for n in names})
    return tuple(ids[n] for n in names)


def _symmetry_off(app) -> None:
    """Shift+S until „Symmetrie aus“ (on the base, before the view opens): the oracle's gestures then need no
    mirror-symmetric shape (Smooth and the brushes refuse a point without a partner)."""
    for _ in range(4):
        if app.scene.mesh.symmetry_definition is None:
            return
        app.key_press(SHIFT_S)
    assert app.scene.mesh.symmetry_definition is None, app.status_message


def _open(app, second: int = 40):
    """The edit object's first target current, its second dialled at `second` %, `1`, Tab."""
    base = app.scene.edit_object
    lids = morph_targets.morph_target_ids(base.mesh)
    app._morph.select_target(lids[0])
    app._morph.set_weight(second, lids[1])
    app.scene.selection.mode = V
    assert app.key_press(TAB), app.status_message
    view = app._morph.view
    assert view is not None and view.lid == lids[0]
    return base, view


def _definition(app, base, view, pose=None) -> dict:
    """The posed view by the definition: `skinning.evaluate` of the mix with the target at 100 % (K3)."""
    weights = dict(app.morph.provider.object_weights(base.id))
    weights[view.lid] = morph_targets.FULL_WEIGHT
    mix = morph_mix.evaluate(base.mesh, weights)
    pose = app.skin.provider.pose if pose is None else pose
    return evaluate(base.mesh, mix, app.scene.rig, pose, placement_of(base))


def _view_positions(view) -> dict:
    mesh = view.view_mesh
    return {v: tuple(mesh.vertex_position(v)) for v in mesh.all_vertex_ids()}


def _assert_view_is_the_definition(app, base, view) -> None:
    assert _view_positions(view) == _definition(app, base, view)


def _error(a: dict, b: dict, keys=None) -> float:
    keys = a.keys() if keys is None else keys
    return max(max(abs(a[v][i] - b[v][i]) for i in range(3)) for v in keys)


def _capture(view) -> list:
    """Every `translate` the view gets records the view as the gesture left it (`V_old + Δ`) first."""
    shots: list = []
    translate = view.translate

    def recording(command):
        shots.append(_view_positions(view))
        return translate(command)

    view.translate = recording
    return shots


def _posed_points(base, bones) -> list:
    """The base's points with a key of `bones`, the front-most (+Z) first."""
    mesh = base.mesh
    layer = skin_layer(mesh)
    wanted = set(bones)
    points = [v for v in mesh.all_vertex_ids() if any(k in wanted for k, _ in mesh.layer_value(layer, v))]
    return sorted(points, key=lambda v: (-mesh.vertex_position(v)[2], int(v)))


def _select(app, mode, ids) -> None:
    selection = app.scene.selection
    selection.mode = mode
    selection.clear()
    selection.add(set(ids))


def _drag(app, key: str, steps=((12.0, -7.0), (9.0, 4.0), (5.0, 5.0))) -> None:
    assert app.key_press(_key(key)), app.status_message
    for dx, dy in steps:
        app.pointer_motion(400, 300, dx, dy)
    app.key_release(_key(key))


def _screen(app, point):
    return app._objects.edit_camera.project_to_screen(tuple(point), *app._services.viewport_size)


# -- the gestures of the oracle ----------------------------------------------------------------------------------------


def _w(app, points):
    _select(app, V, points[:30])
    _drag(app, "w")


def _e(app, points):
    _select(app, V, points[:30])
    _drag(app, "e", steps=((25.0, 0.0), (20.0, 10.0)))


def _r(app, points):
    _select(app, V, points[:30])
    _drag(app, "r", steps=((15.0, 0.0), (10.0, 0.0)))


def _soft(app, points):
    _select(app, V, points[:3])
    assert app.key_press(SOFT)
    _drag(app, "w")
    assert app.key_press(SOFT)


def _smooth(app, points):
    _select(app, V, points[:80])
    _drag(app, "s", steps=((30.0, 0.0), (30.0, 0.0)))


def _brush(app, points):
    """An Inflate stroke of the Brush Mode across the posed region of the view, as drawn."""
    mesh = app.scene.mesh  # the view
    front = points[:40]
    xs = sorted(front, key=lambda v: mesh.vertex_position(v)[0])
    a, b = _screen(app, mesh.vertex_position(xs[0])), _screen(app, mesh.vertex_position(xs[-1]))
    path = [(a[0] + (b[0] - a[0]) * i / 16, a[1] + (b[1] - a[1]) * i / 16) for i in range(17)]
    open_mode(app)
    set_radius(app, "inflate", 5)
    stroke(app, I, path)
    assert app.close_brush_mode(), app.status_message


GESTURES = {"W": _w, "E": _e, "R": _r, "Soft": _soft, "Smooth": _smooth, "Brush": _brush}


@pytest.mark.parametrize("pose", list(POSES))
def test_every_stroke_on_the_posed_view_lands_where_it_was_drawn_and_undo_redo_are_exact(pose):
    app = _load()
    _symmetry_off(app)
    bones = _pose(app, pose)
    base, view = _open(app)
    assert view.context is not None and view.context.weights  # posed, a second target dialled
    _assert_view_is_the_definition(app, base, view)
    mesh, lid = base.mesh, view.lid
    rest = {v: mesh.vertex_position(v) for v in mesh.all_vertex_ids()}
    points = _posed_points(base, bones)
    assert len(points) >= 80
    shots = _capture(view)
    steps = [(None, dict(mesh.layer_items(lid)), _view_positions(view))]
    for name, gesture in GESTURES.items():
        history = len(app.history)
        gesture(app, points)
        assert len(app.history) == history + 1, (name, app.status_message)
        command = app.history._undo_stack[-1]
        assert command.mesh is mesh  # the step lives on the base
        assert set(command.delta.layer_values) == {lid}  # only the target's offsets
        # the oracle: the pose of b + d' is where the gesture left every point of the view
        error = _error(_definition(app, base, view), shots[-1])
        assert error <= ORACLE, (name, error)
        _assert_view_is_the_definition(app, base, view)
        assert {v: mesh.vertex_position(v) for v in mesh.all_vertex_ids()} == rest  # the rest shape untouched
        steps.append((name, dict(mesh.layer_items(lid)), _view_positions(view)))
    moved = {name for (name, offsets, _), (_, before, _) in zip(steps[1:], steps) if offsets != before}
    assert moved == set(GESTURES)
    for name, offsets, positions in reversed(steps[:-1]):
        assert app.key_press(CTRL_Z)
        assert dict(mesh.layer_items(lid)) == offsets, name
        assert _view_positions(view) == positions, name
    for _, offsets, positions in steps[1:]:
        assert app.key_press(CTRL_Y)
        assert dict(mesh.layer_items(lid)) == offsets
        assert _view_positions(view) == positions


def test_the_inverse_is_the_rule_a_mutation_to_p_minus_b_fails_the_oracle(monkeypatch):
    app = _load()
    bones = _pose(app, "jaw 40")
    base, view = _open(app, second=0)
    shots = _capture(view)

    def p_minus_b(self, touched):
        out = {}
        for v in touched:
            p, b = self.view_mesh.vertex_position(v), self.base_mesh.vertex_position(v)
            out[v] = (p[0] - b[0], p[1] - b[1], p[2] - b[2])
        return out

    monkeypatch.setattr(morph_targets.TargetView, "_posed_offsets", p_minus_b)
    _w(app, _posed_points(base, bones))
    assert _error(_definition(app, base, view), shots[-1]) > 1e-3


def test_the_view_follows_pose_jaw_and_weight_changes_and_goes_back_to_rest():
    app = _load()
    _pose(app, "jaw 25")
    base, view = _open(app)
    first = view.context
    _pose(app, "jaw 40")
    assert view.context != first
    _assert_view_is_the_definition(app, base, view)
    other = morph_targets.morph_target_ids(base.mesh)[2]
    assert app._morph.set_weight(70, other)  # another target dialled: the posed view shows it
    assert dict(view.context.weights)[other] == 70
    _assert_view_is_the_definition(app, base, view)
    assert app._morph.set_weight(150)  # the target's own weight does not change the view (K3: at 100 %)
    _assert_view_is_the_definition(app, base, view)
    app._skeleton.set_pose({})  # rest: the view is `b + d` again, bit for bit
    assert view.context is None and "in Ruhe" in app.status_message
    mesh, lid = base.mesh, view.lid
    assert _view_positions(view) == {
        v: tuple(b + d for b, d in zip(mesh.vertex_position(v), mesh.layer_value(lid, v))) for v in mesh.all_vertex_ids()
    }
    _pose(app, "lids 35")
    assert view.context is not None and "in der Pose" in app.status_message
    _assert_view_is_the_definition(app, base, view)


def test_the_jaw_control_opens_the_view_in_the_pose_and_names_it():
    app = _load()
    jaw = _bones(app)["Kiefer"]
    assert app.assign_jaw_bone(jaw), app.status_message
    app._skeleton.set_pose({jaw: BonePose(rotation=_x_turn(23.0))})
    assert app.capture_jaw_open(jaw), app.status_message  # „Öffnen“ = 100 %, the user channel at rest
    base, view = _open(app)
    assert "in der Pose (Kiefer Öffnen 100 %)" in app.status_message
    assert "in der Pose (Kiefer Öffnen 100 %)" in app.morph_status_text()
    _assert_view_is_the_definition(app, base, view)
    assert app.set_jaw_value(jaw, 50), app.status_message
    assert view.context.label == "Kiefer Öffnen 50 %"
    _assert_view_is_the_definition(app, base, view)


def test_a_pose_change_during_a_gesture_waits_for_its_end():
    """The gesture is written through the map it was drawn on; the view follows the new pose afterwards."""
    app = _load()
    bones = _pose(app, "jaw 25")
    base, view = _open(app)
    old = dict(app.skin.provider.pose)
    shots = _capture(view)
    _select(app, V, _posed_points(base, bones)[:30])
    assert app.key_press(_key("w"))
    app.pointer_motion(400, 300, 12.0, -7.0)
    context = view.context
    _pose(app, "jaw 40")  # e.g. a gaze that follows the mouse
    assert view.context is context  # waits: the view's journal holds the gesture
    app.key_release(_key("w"))
    assert _error(_definition(app, base, view, pose=old), shots[-1]) <= ORACLE
    app.update_viewport(0)  # the frame refresh tries again
    assert view.context is not context
    _assert_view_is_the_definition(app, base, view)


def test_topology_stays_refused_on_the_posed_view():
    app = _load()
    _pose(app, "jaw 25")
    base, view = _open(app)
    before = (base.mesh.export_state(), view.view_mesh.export_state(), len(app.history))
    _select(app, F, {view.view_mesh.all_face_ids()[0]})
    assert app.key_press(_key("delete")) is False
    assert "on the base only" in app.status_message, app.status_message
    face = view.view_mesh.all_face_ids()[0]
    assert app.apply_mesh_change("host deletes a face", lambda: view.view_mesh.delete_faces([face])) is True
    assert "topology only on the base" in app.status_message
    assert (base.mesh.export_state(), view.view_mesh.export_state(), len(app.history)) == before


def test_a_stroke_on_a_point_whose_skin_map_folds_is_refused_before_it_writes():
    """Half on a jaw turned by 180°: `M = ½(I + R)` is singular (AD-045 §2.2's worst case)."""
    app = _load()
    jaw = _bones(app)["Kiefer"]
    base = app.scene.edit_object
    mesh = base.mesh
    layer = skin_layer(mesh)
    point = _posed_points(base, (jaw,))[0]
    assert app.apply_mesh_change("half on the jaw", lambda: mesh.set_layer_value(layer, point, ((jaw, 0.5),)) or set())
    app._skeleton.set_pose({jaw: BonePose(rotation=((1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, -1.0)))})
    base, view = _open(app, second=0)
    m, _ = point_affine(mesh.layer_value(layer, point), view.context.flat)
    assert abs(m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
               + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0])) < 1e-12
    offsets, positions, history = dict(mesh.layer_items(view.lid)), _view_positions(view), len(app.history)
    _select(app, V, {point})
    _drag(app, "w")
    assert app.status_message == morph_targets.POSED_REFUSAL
    assert len(app.history) == history
    assert dict(mesh.layer_items(view.lid)) == offsets
    assert _view_positions(view) == positions


def test_the_twins_beside_a_posed_view_are_drawn_posed():
    """AD-045 §3.5: a tooth linked to the jaw follows it beside the view; a bound object shows its posed surface."""
    app = _load()
    objects = {o.name: o for o in app.scene.objects.values()}
    objects["Gollum"].hidden = False  # the scene's other bound head, hidden in the file
    _pose(app, "jaw 40")
    base, view = _open(app)
    app.update_viewport(0)
    teeth = objects["LowerTeeth ZBrush"]
    shift = app._services.morph_view_shift[1]
    entries = app.viewport.object_entries
    drawn = app._objects.drawn_matrix(teeth)
    twin = entries[(VIEW_TWIN, teeth.id)].model_matrix
    assert list(twin[:12]) == list(drawn[:12])
    assert all(abs(twin[12 + i] - (drawn[12 + i] + shift[i])) <= 1e-12 for i in range(3))
    assert list(drawn) != list(object_space.placement_matrix(teeth.transform, teeth.pivot))  # it follows the jaw
    head = objects["Gollum"]  # bound: its twin is drawn from the same posed table as its entry
    drawn_surfaces = app.viewport.entry_surface_render_meshes
    assert drawn_surfaces[(VIEW_TWIN, head.id)].mesh is drawn_surfaces[head.id].mesh
    app._skeleton.set_pose({})  # rest: the twins at rest beside the view again (AD-036 §5.5)
    app.update_viewport(0)
    assert (VIEW_TWIN, head.id) not in app.viewport.entry_surface_render_meshes
    rest = entries[(VIEW_TWIN, teeth.id)].model_matrix
    placed = app._objects.model_matrix(teeth)
    assert placed is None or list(rest[:12]) == list(placed[:12])


def test_the_view_at_rest_has_no_context_and_is_b_plus_d():
    app = _load()
    base, view = _open(app)
    assert view.context is None and "in der Pose" not in app.status_message
    mesh, lid = base.mesh, view.lid
    assert _view_positions(view) == {
        v: tuple(b + d for b, d in zip(mesh.vertex_position(v), mesh.layer_value(lid, v))) for v in mesh.all_vertex_ids()
    }
    assert mesh.point_layer_info(skin_layer(mesh)).kind is LayerKind.WEIGHTS
