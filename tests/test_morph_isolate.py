"""Isolating a part of a morph target (Manu 2026-12-03): "Reset to base" on the editing view and "Split" into a new target.

Headless. The pure arithmetic (`mirai.morph_isolate`), then the app: one Undo step each, the mask protecting masked
points, the Soft falloff scaling the weight, the split keeping the shown mix, the panel's enable rules.
"""

from __future__ import annotations

import tests._bootstrap  # noqa: F401

from core import SelectionMode
from gui import morph_model
from mirai import morph_isolate, morph_targets
from tests.test_application_delete_dissolve import _app, _select
from tests.test_morph_multi import CTRL_N, CTRL_Y, CTRL_Z, TAB, _shown_equals_definition

V = SelectionMode.VERTEX
ZERO = (0.0, 0.0, 0.0)


def _setup(n: int = 4):
    """A grid app with one target: every point offset by a distinct vector (so every point has something to reset)."""
    app = _app(n)
    assert app.key_press(CTRL_N), app.status_message
    mesh = app.scene.mesh
    lid = morph_targets.morph_target_ids(mesh)[0]
    ids = sorted(mesh.all_vertex_ids(), key=int)
    for i, v in enumerate(ids):
        mesh.set_layer_value(lid, v, (0.05 * (i + 1), -0.02 * (i + 1), 0.01 * (i + 1)))
    return app, mesh, lid, ids


def _offsets(mesh, lid) -> dict:
    return {v: tuple(d) for v, d in mesh.layer_items(lid)}


# -- the arithmetic ---------------------------------------------------------------------------------


def test_split_name_is_free_and_fits_the_limit():
    assert morph_isolate.split_name({"A"}, "A") == "A (split)"
    assert morph_isolate.split_name({"A", "A (split)"}, "A") == "A (split 2)"
    long = morph_isolate.split_name(set(), "x" * 64)
    assert len(long) == 64 and long.endswith(" (split)")


def test_split_offsets_move_exactly_at_full_weight_and_add_up_below():
    app, mesh, lid, ids = _setup()
    a, b = ids[0], ids[1]
    kept, moved = morph_isolate.split_offsets(mesh, lid, {a: 1.0, b: 0.25})
    assert kept[a] == ZERO and moved[a] == tuple(mesh.layer_value(lid, a))
    d = tuple(mesh.layer_value(lid, b))
    assert moved[b] == tuple(0.25 * c for c in d)
    assert all(abs(kept[b][i] + moved[b][i] - d[i]) < 1e-15 for i in range(3))


# -- reset to base ----------------------------------------------------------------------------------


def test_reset_needs_the_editing_view():
    app, mesh, lid, ids = _setup()
    _select(app, V, {ids[0]})
    assert app.reset_morph_selection() is False and "Tab" in app.status_message


def test_reset_takes_the_selection_back_to_the_base_in_one_undo_step():
    app, mesh, lid, ids = _setup()
    before = _offsets(mesh, lid)
    chosen = set(ids[:3])
    assert app.key_press(TAB), app.status_message
    _select(app, V, chosen)
    steps = len(app.history)
    assert app.reset_morph_selection(), app.status_message
    assert len(app.history) == steps + 1
    after = _offsets(mesh, lid)
    assert all(v not in after for v in chosen)  # the default is not stored
    assert {v: d for v, d in after.items()} == {v: d for v, d in before.items() if v not in chosen}
    view = app._morph.view.view_mesh
    for v in chosen:
        assert tuple(view.vertex_position(v)) == tuple(mesh.vertex_position(v))
    assert app.key_press(CTRL_Z)
    assert _offsets(mesh, lid) == before
    assert app.key_press(CTRL_Y)
    assert all(v not in _offsets(mesh, lid) for v in chosen)


def test_reset_without_a_selection_or_offset_changes_nothing():
    app, mesh, lid, ids = _setup()
    assert app.key_press(TAB)
    _select(app, V, set())
    steps = len(app.history)
    assert app.reset_morph_selection() is False and "nothing selected" in app.status_message
    _select(app, V, {ids[0]})
    assert app.reset_morph_selection()  # now it works ...
    assert app.reset_morph_selection() is False and "already" in app.status_message  # ... and again is a no-op
    assert len(app.history) == steps + 1


def test_reset_leaves_masked_points_alone():
    app, mesh, lid, ids = _setup()
    assert app.key_press(TAB)
    _select(app, V, set(ids[:4]))
    app._mask.set([ids[1], ids[2]])
    before = _offsets(mesh, lid)
    assert app.reset_morph_selection(), app.status_message
    after = _offsets(mesh, lid)
    assert after[ids[1]] == before[ids[1]] and after[ids[2]] == before[ids[2]]
    assert ids[0] not in after and ids[3] not in after


def test_reset_with_everything_masked_is_refused():
    app, mesh, lid, ids = _setup()
    assert app.key_press(TAB)
    _select(app, V, {ids[0]})
    app._mask.set([ids[0]])
    before, steps = _offsets(mesh, lid), len(app.history)
    assert app.reset_morph_selection() is False and "masked" in app.status_message
    assert _offsets(mesh, lid) == before and len(app.history) == steps


def test_reset_with_soft_selection_fades_the_neighbours():
    app, mesh, lid, ids = _setup(5)
    assert app.key_press(TAB)
    centre = ids[12]
    _select(app, V, {centre})
    assert app.dispatch_command("SoftToggle")
    assert app.soft_settings.enabled
    for _ in range(4):
        app.dispatch_command("SoftRadiusUp")
    before = _offsets(mesh, lid)
    assert app.reset_morph_selection(), app.status_message
    after = _offsets(mesh, lid)
    assert centre not in after  # the seed is fully back on the base
    partial = [v for v in after if after[v] != before.get(v)]
    assert partial, "the falloff must reach neighbours"
    for v in partial:  # shrunk towards zero, never flipped or grown
        for i in range(3):
            assert abs(after[v][i]) < abs(before[v][i]) or before[v][i] == 0.0


def _mirrored_app():
    """Two mirrored quads (a symmetry definition on the X = 0 plane) with a target that offsets every point."""
    from core.mesh import Mesh, SymmetryDefinition

    mesh = Mesh()
    ids = {
        "l0": mesh.add_vertex((-1.0, 0.0, 0.0)), "l1": mesh.add_vertex((-1.0, 1.0, 0.0)),
        "s0": mesh.add_vertex((0.0, 0.0, 0.0)), "s1": mesh.add_vertex((0.0, 1.0, 0.0)),
        "r0": mesh.add_vertex((1.0, 0.0, 0.0)), "r1": mesh.add_vertex((1.0, 1.0, 0.0)),
    }
    seam = mesh.add_edge(ids["s0"], ids["s1"])
    mesh.add_face([ids["l0"], ids["s0"], ids["s1"], ids["l1"]])
    mesh.add_face([ids["s0"], ids["r0"], ids["r1"], ids["s1"]])
    mesh.symmetry_definition = SymmetryDefinition(
        plane_point=(0.0, 0.0, 0.0), plane_normal=(1.0, 0.0, 0.0), seam_edges=frozenset({seam})
    )
    app = _app()
    app.scene.mesh.load_state(mesh.export_state())
    app.viewport.on_topology_changed()
    app.frame_scene()
    assert app.key_press(CTRL_N), app.status_message
    lid = morph_targets.morph_target_ids(app.scene.mesh)[0]
    for i, v in enumerate(sorted(app.scene.mesh.all_vertex_ids(), key=int)):
        app.scene.mesh.set_layer_value(lid, v, (0.0, 0.0, 0.1 * (i + 1)))
    return app, app.scene.mesh, lid, ids


def test_reset_covers_the_mirror_partner_under_symmetry():
    app, mesh, lid, ids = _mirrored_app()
    assert app.key_press(TAB)
    _select(app, V, {ids["l0"]})
    assert app.reset_morph_selection(), app.status_message
    after = _offsets(mesh, lid)
    assert ids["l0"] not in after and ids["r0"] not in after  # the partner went with it
    assert ids["l1"] in after and ids["r1"] in after


def test_split_covers_the_mirror_partner_under_symmetry():
    app, mesh, lid, ids = _mirrored_app()
    _select(app, V, {ids["l1"]})
    assert app.split_morph_selection(), app.status_message
    new = app.morph_current_target
    assert set(_offsets(mesh, new)) == {ids["l1"], ids["r1"]}
    assert ids["l1"] not in _offsets(mesh, lid) and ids["r1"] not in _offsets(mesh, lid)


# -- split ------------------------------------------------------------------------------------------


def test_split_moves_the_selection_into_a_new_target_and_keeps_the_picture():
    app, mesh, lid, ids = _setup()
    assert app.set_morph_weight(70, lid)
    app.update_viewport(0.0)
    chosen = set(ids[:5])
    before = _offsets(mesh, lid)
    _select(app, V, chosen)
    assert app.split_morph_selection(), app.status_message
    new = app.morph_current_target
    assert new != lid and morph_targets.morph_target_ids(mesh) == [lid, new]
    assert mesh.point_layer_info(new).name.endswith("(split)")
    assert _offsets(mesh, new) == {v: d for v, d in before.items() if v in chosen}
    assert _offsets(mesh, lid) == {v: d for v, d in before.items() if v not in chosen}
    assert app.morph.provider.object_weights(mesh_owner(app)) == {lid: 70, new: 70}
    _shown_equals_definition(app)
    mixed = {v: tuple(app.morph.provider.surface_mesh.vertex_position(v)) for v in mesh.all_vertex_ids()}
    assert all(abs(mixed[v][i] - (tuple(mesh.vertex_position(v))[i] + 0.7 * before[v][i])) < 1e-12
               for v in chosen for i in range(3))


def mesh_owner(app):
    return app.morph_document_object.id


def test_split_is_one_undo_step_with_the_weights():
    app, mesh, lid, ids = _setup()
    app.set_morph_weight(40, lid)
    before = _offsets(mesh, lid)
    _select(app, V, set(ids[:3]))
    steps = len(app.history)
    assert app.split_morph_selection(), app.status_message
    assert len(app.history) == steps + 1
    new = app.morph_current_target
    assert app.key_press(CTRL_Z)
    assert morph_targets.morph_target_ids(mesh) == [lid]
    assert _offsets(mesh, lid) == before
    assert app.morph.provider.object_weights(mesh_owner(app)) == {lid: 40}
    assert app.key_press(CTRL_Y)
    assert morph_targets.morph_target_ids(mesh) == [lid, new]
    assert app.morph.provider.object_weights(mesh_owner(app)) == {lid: 40, new: 40}


def test_split_from_the_editing_view_returns_to_the_base():
    app, mesh, lid, ids = _setup()
    assert app.key_press(TAB)
    _select(app, V, set(ids[:2]))
    assert app.split_morph_selection(), app.status_message
    assert not app.morph_view_open and app.scene.edit_object.mesh is mesh
    assert len(morph_targets.morph_target_ids(mesh)) == 2


def test_split_respects_the_mask_and_refuses_without_offsets():
    app, mesh, lid, ids = _setup()
    _select(app, V, set(ids[:3]))
    app._mask.set([ids[0]])
    assert app.split_morph_selection(), app.status_message
    new = app.morph_current_target
    assert ids[0] not in _offsets(mesh, new) and ids[0] in _offsets(mesh, lid)
    other = app.create_morph_target()  # an empty target: nothing to split
    assert other is not None
    _select(app, V, set(ids[:3]))
    count = len(app.history)
    assert app.split_morph_selection() is False and "no offset" in app.status_message
    assert len(app.history) == count


def test_split_with_a_name_and_the_object_mode_refusal():
    app, mesh, lid, ids = _setup()
    _select(app, V, {ids[0]})
    assert app.split_morph_selection("Mund") and mesh.point_layer_info(app.morph_current_target).name == "Mund"
    app.scene.selection.mode = SelectionMode.OBJECT
    assert app.split_morph_selection() is False and "select" in app.status_message


# -- panel ------------------------------------------------------------------------------------------


def test_panel_state_enables_the_isolate_buttons():
    app, mesh, lid, ids = _setup()
    st = morph_model.state(app)
    assert st.can_split and not st.can_reset
    assert app.key_press(TAB)
    st = morph_model.state(app)
    assert st.can_split and st.can_reset
