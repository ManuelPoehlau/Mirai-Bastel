"""AD-053 slice 4 (§5.5, §13): a target follows two sources at once, through `Application` on the Gollum rigging scene.

Pinned: the two rules; every way a weight changes re-derives the corrective in the same frame (slider, solo, „Alle 0 %“,
timeline with jaw and smile keyed - the frame's own smile, not the last one's -, scene load, bake's Undo); shaped in the
pose it shows exactly there and nothing at either source alone; no chains, with a reason; a deleted source; Attach,
Detach and the object mirror remap the LayerIds; the C1 hold; the panel model. Headless."""

from __future__ import annotations

import pytest

import tests._bootstrap  # noqa: F401
from core import BoneId, LayerId, MorphDriver, ObjectTransform, PointLayerInfo, SelectionMode
from core.serialization import scene_to_dict
from gui import morph_model as mm
from mirai import morph_drivers as md
from mirai.interaction import commands
from mirai.mesh_assembly import NAME_SEPARATOR as SEP
from mirai.mesh_assembly import extract_faces
from mirai.object_mirror import mirror_mesh
from tests.test_application_animation import _jaw_setup, _render_meshes
from tests.test_application_lids import SCENE, _load
from tests.test_attach import _app, _part, _select as _select_objects
from tests.test_mesh_change_journal import _grid
from tests.test_morph_follows import ORACLE, _definition, _shown, _weight
from tests.test_posed_target_view import CTRL_Z, TAB, _drag, _posed_points, _select, _symmetry_off

V = SelectionMode.VERTEX
needs_scene = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum rigging scene is not in this checkout")


def _pair(jaw, smile, rule=md.PRODUCT) -> MorphDriver:
    return md.with_second(MorphDriver(md.JAW_OPEN, jaw), MorphDriver(md.MORPH, layer=smile), rule)


@pytest.fixture
def g():
    """(app, jaw bone, smile, fix): „Lächeln“ moves some skin; „Lächeln offen“ follows jaw and smile, still empty."""
    app = _load().app
    _symmetry_off(app)
    jaw = _jaw_setup(app)
    head = app.scene.edit_object
    smile = app.create_morph_target("Lächeln")
    for vid in _posed_points(head, (jaw,))[:60]:
        head.mesh.set_layer_value(smile, vid, (0.02, 0.01, 0.0))
    fix = app.create_morph_target("Lächeln offen")
    assert app.set_morph_driver(_pair(jaw, smile), fix), app.status_message
    return app, jaw, smile, fix


# -- the rule -----------------------------------------------------------------------------------------------------------


def test_product_and_lowest_and_each_source_has_its_own_range():
    pair = _pair(BoneId(1), LayerId(1))
    low = md.with_second(pair, pair.second, md.LOWEST)
    for jaw, smile, product, lowest in ((1, 1, 100, 100), (1, 0, 0, 0), (0, 1, 0, 0), (.5, .5, 25, 50), (.8, .5, 40, 50)):
        assert md.combined_weight(pair, (jaw, smile)) == product
        assert md.combined_weight(low, (jaw, smile)) == lowest
    assert md.combined_weight(pair, (1.0, None)) == md.combined_weight(low, (None, 1.0)) == 0
    late = MorphDriver("jaw_open", BoneId(1), 0.5, 1.0, second=pair.second, combine=md.LOWEST)
    assert md.combined_weight(late, (0.75, 1.0)) == 50


@needs_scene
def test_only_both_together_drive_it_and_every_weight_change_refreshes(g):
    app, jaw, smile, fix = g
    app.set_jaw_value(jaw, 100)
    assert _weight(app, fix) == 0
    app.set_morph_weight(60, smile)
    assert _weight(app, fix) == 60
    app.set_jaw_value(jaw, 50)
    assert _weight(app, fix) == 30
    assert app.morph_follows_text(fix) == "‚Lächeln offen‘ folgt Kiefer Öffnen und ‚Lächeln‘ (30 %, Produkt)"
    assert app.set_morph_driver(_pair(jaw, smile, md.LOWEST), fix)
    assert _weight(app, fix) == 50
    app.set_morph_weight(150, smile)  # above 100 % counts as 100, below 0 as 0
    assert _weight(app, fix) == 50
    app.set_morph_weight(-40, smile)
    assert _weight(app, fix) == 0
    app.set_morph_weight(80, smile)
    app.zero_morph_weights()
    assert _weight(app, fix) == 0
    assert app.solo_morph_target(smile) and _weight(app, smile) == 80 and _weight(app, fix) == 50
    assert app.solo_morph_target(smile) and _weight(app, fix) == 0


@needs_scene
def test_two_expressions_without_the_jaw(g):
    app, _, smile, fix = g
    frown = app.create_morph_target("Brauen runter")
    link = md.with_second(MorphDriver(md.MORPH, layer=smile), MorphDriver(md.MORPH, layer=frown))
    assert app.set_morph_driver(link, fix), app.status_message
    app.set_morph_weight(50, smile)
    app.set_morph_weight(80, frown)
    assert _weight(app, fix) == 40


# -- shaped in the pose ---------------------------------------------------------------------------------------------------


@needs_scene
def test_shaped_in_the_pose_it_shows_there_and_nowhere_else(g):
    app, jaw, smile, fix = g
    before = {}
    for state in ((0, 0), (100, 0), (0, 100)):
        app.set_jaw_value(jaw, state[0])
        app.set_morph_weight(state[1], smile)
        before[state] = _shown(app)
    app.set_jaw_value(jaw, 100)
    assert _weight(app, fix) == 100
    head = app.scene.edit_object
    app._morph.select_target(fix)
    app.scene.selection.mode = V
    assert app.key_press(TAB), app.status_message
    view = app._morph.view
    assert dict(view.context.weights)[smile] == 100  # the smile is in the picture that is shaped
    _select(app, V, _posed_points(head, (jaw,))[:30])
    _drag(app, "w")
    shaped = {v: tuple(view.view_mesh.vertex_position(v)) for v in head.mesh.all_vertex_ids()}
    assert app.key_press(TAB), app.status_message
    both = _shown(app)
    assert both != before[(100, 0)]
    assert max(max(abs(both[v][i] - shaped[v][i]) for i in range(3)) for v in shaped) <= ORACLE
    for state, picture in before.items():
        app.set_jaw_value(jaw, state[0])
        app.set_morph_weight(state[1], smile)
        assert _shown(app) == picture, state


# -- the timeline ---------------------------------------------------------------------------------------------------------


@needs_scene
def test_the_timeline_uses_the_frames_own_smile_and_holds_the_surface(g):
    app, jaw, smile, fix = g
    head = app.scene.edit_object
    head.mesh.set_layer_value(fix, head.mesh.all_vertex_ids()[0], (0.0, 0.05, 0.0))
    for frame, opened, smiling in ((1, 0, 100), (11, 100, 0), (21, 0, 100)):
        app.set_animation_frame(frame)
        app.set_jaw_value(jaw, opened)
        app.set_morph_weight(smiling, smile)
        assert app.key_jaw_open(jaw) and app.key_property(app.morph_channel(smile)), app.status_message
    app.set_animation_settings(end=21, loop=True)
    crossed = 0
    for frame in (6, 1, 11, 16, 4, 21, 9):
        app.set_animation_frame(frame)
        j, s = app.jaw_value(jaw), _weight(app, smile)
        assert _weight(app, fix) == round(j * s / 100), frame
        crossed += _weight(app, fix) > 0
        assert _shown(app) == _definition(app)
    assert crossed >= 3
    assert head.id in app.morph.provider.held
    app.play_animation()
    app.update_viewport(1 / 24)
    app.update_viewport(0)
    rebuilt = 0
    for _ in range(45):
        meshes = _render_meshes(app)
        app.update_viewport(1 / 24)
        rebuilt += len(_render_meshes(app) - meshes)
    assert rebuilt == 0
    app.pause_animation()


# -- the link: Undo, chains, a deleted source, the file -------------------------------------------------------------------


@needs_scene
def test_the_link_is_one_undo_step_and_chains_are_refused_with_a_reason(g):
    app, jaw, smile, fix = g
    mesh = app.scene.edit_object.mesh
    app.set_jaw_value(jaw, 100)
    app.set_morph_weight(100, smile)
    depth = len(app.history)
    assert app.set_morph_driver(md.with_second(app.morph_driver(fix), None), fix)
    assert len(app.history) == depth + 1 and mesh.point_layer_info(fix).driver == MorphDriver(md.JAW_OPEN, jaw)
    app.set_morph_weight(0, smile)
    assert _weight(app, fix) == 100
    assert app.key_press(CTRL_Z)
    assert mesh.point_layer_info(fix).driver == _pair(jaw, smile) and _weight(app, fix) == 0
    assert not app.set_morph_driver(_pair(jaw, smile), fix)  # the same link: no step
    depth = len(app.history)
    assert not app.set_morph_driver(MorphDriver(md.JAW_OPEN, jaw), smile)
    assert "ist selbst Quelle von ‚Lächeln offen‘" in app.status_message
    third = app.create_morph_target("Dritte")
    depth = len(app.history)
    assert not app.set_morph_driver(MorphDriver(md.MORPH, layer=fix), third)
    assert "folgt selbst einer Quelle" in app.status_message
    assert not app.set_morph_driver(MorphDriver(md.MORPH, layer=third), third)
    jaws = md.with_second(MorphDriver(md.JAW_OPEN, jaw), MorphDriver(md.JAW_OPEN, jaw))
    assert not app.set_morph_driver(jaws, third) and "zweimal dieselbe Quelle" in app.status_message
    assert len(app.history) == depth


@needs_scene
def test_a_deleted_source_drives_zero_says_so_and_undo_makes_it_live(g):
    app, jaw, smile, fix = g
    app.set_jaw_value(jaw, 100)
    app.set_morph_weight(100, smile)
    assert app.delete_morph_target(smile) and "‚Lächeln offen‘" in app.status_message
    assert _weight(app, fix) == 0
    assert app.morph_follows_text(fix) == "‚Lächeln offen‘ folgt Kiefer Öffnen und gelöschtes Ziel (tot: Ziel fehlt)"
    assert app.key_press(CTRL_Z)
    app.set_morph_weight(100, smile)
    assert _weight(app, fix) == 100


@needs_scene
def test_save_and_reload_keep_the_combination_and_the_picture(g, tmp_path):
    app, jaw, smile, fix = g
    head = app.scene.edit_object
    head.mesh.set_layer_value(fix, head.mesh.all_vertex_ids()[0], (0.0, 0.05, 0.0))
    app.set_jaw_value(jaw, 80)
    app.set_morph_weight(50, smile)
    before = _shown(app)
    assert scene_to_dict(app.scene)["version"] == 25
    path = tmp_path / "combination.mirai.json"
    assert app.save_scene_file(path), app.status_message
    loaded = _load(path).app
    assert loaded.morph_driver(fix) == _pair(jaw, smile)
    assert _weight(loaded, fix) == 40 and _shown(loaded) == before


# -- copies: LayerIds are per mesh ------------------------------------------------------------------------------------------


def _targets(obj) -> tuple:
    """On `obj`: a spare target (so ids differ between meshes), the source „Smile“ and „Fix“ following it and the jaw."""
    mesh = obj.mesh
    smile = mesh.add_point_layer(PointLayerInfo("Smile"))
    fix = mesh.add_point_layer(PointLayerInfo("Fix", driver=_pair(BoneId(4), smile)))
    return smile, fix


def _named(mesh) -> dict:
    return {mesh.point_layer_info(lid).name: lid for lid in mesh.point_layer_ids()}


def test_attach_remaps_the_source_to_the_carried_target():
    app = _app()
    dst = app.scene.edit_object
    for name in ("A", "B", "C"):  # the destination already has other targets under the ear's ids
        dst.mesh.add_point_layer(PointLayerInfo(name))
    ear = _part(app, "Ear", ObjectTransform(translation=(3.0, 0.0, 0.0)))
    smile, fix = _targets(ear)
    dead = ear.mesh.add_point_layer(PointLayerInfo("Weg"))
    lost = ear.mesh.add_point_layer(PointLayerInfo("Tot", driver=MorphDriver(md.MORPH, layer=dead)))
    ear.mesh.remove_point_layer(dead)
    _select_objects(app, ear)
    assert app.dispatch_command(commands.ATTACH), app.status_message
    now = _named(dst.mesh)
    new_smile, new_fix = now[f"Ear{SEP}Smile"], now[f"Ear{SEP}Fix"]
    assert new_smile != smile  # the old id is another target here
    assert dst.mesh.point_layer_info(new_fix).driver == _pair(BoneId(4), new_smile)
    # a source that was already gone stays gone: no id that could be another target here
    assert dst.mesh.point_layer_info(now[f"Ear{SEP}Tot"]).driver == MorphDriver(md.MORPH)
    assert app.dispatch_command(commands.UNDO)
    assert ear.mesh.point_layer_info(fix).driver == _pair(BoneId(4), smile)
    assert ear.mesh.point_layer_info(lost).driver == MorphDriver(md.MORPH, layer=dead)


def test_detach_and_the_object_mirror_remap_too():
    mesh = _grid(2)
    mesh.remove_point_layer(mesh.add_point_layer(PointLayerInfo("Weg")))  # the copies number from the start again
    fix = mesh.add_point_layer(PointLayerInfo("Fix"))
    smile = mesh.add_point_layer(PointLayerInfo("Smile"))  # the source after its follower in display order
    mesh.set_point_layer_info(fix, PointLayerInfo("Fix", driver=_pair(BoneId(4), smile)))
    for copy in (extract_faces(mesh, mesh.all_face_ids()[:1]).mesh, mirror_mesh(mesh, (1.0, 0.0, 0.0))):
        now = _named(copy)
        assert list(now) == ["Fix", "Smile"] and now["Smile"] != smile
        assert copy.point_layer_info(now["Fix"]).driver == _pair(BoneId(4), now["Smile"])


# -- the panel's model ------------------------------------------------------------------------------------------------------


@needs_scene
def test_the_panel_model_offers_the_second_source_and_the_rule(g):
    app, jaw, smile, fix = g
    app.set_jaw_value(jaw, 100)
    app.set_morph_weight(60, smile)
    app._morph.select_target(fix)
    st = mm.state(app)
    assert (st.current_follow, st.current_second, st.current_combine) == ("Kiefer Öffnen", "‚Lächeln‘", "Produkt")
    assert st.combination == "100 % × 60 % = 60 %" and st.follow_refusal is None
    first, second = dict(st.follow_options), dict(st.second_options)
    assert "‚Lächeln‘" not in first and "Kiefer Öffnen" not in second and "‚Lächeln offen‘" not in second
    other = next(label for label in first if label.startswith("‚"))
    assert first[other].second == app.morph_driver(fix).second  # a new first source keeps the second
    assert app.set_morph_driver(dict(st.combine_options)["Kleinster Wert"], fix)
    st = mm.state(app)
    assert st.current_combine == "Kleinster Wert" and st.combination == "kleinster von 100 % und 60 % = 60 %"
    assert app.set_morph_driver(dict(st.second_options)["—"], fix)
    st = mm.state(app)
    assert st.current_second == "—" and st.combine_options == () and st.combination is None
    assert app.key_press(CTRL_Z)
    app._morph.select_target(smile)
    st = mm.state(app)
    assert st.current_follow == "—" and st.second_options == () and "selbst Quelle" in st.follow_refusal
