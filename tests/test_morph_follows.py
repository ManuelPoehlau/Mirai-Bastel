"""AD-045 slice 3 (§4, §6, §7 row 3): a morph target follows a lid or the jaw, through `Application` on
`scenes/Gollum_Head_09_rigging_02.mirai.json` (left lids assigned and captured as `test_application_lids` does it, the C1
probe's jaw as `test_application_animation` does it).

Pinned here: the scenario of §7 row 3 (lid 100 % -> new target -> follow -> shape in the pose -> lid 0 % shows the rest
shape bit-exact, 100 % the shaped pose as the view showed it); the rule (`round(100·f)`, a wider-open lid drives 0 %);
K4 (the weight follows only: slider, N, solo, key and the timeline refuse or skip it; unlinking gives the manual weight
back); the link is one Undo step; `6` drives every driven target to 0 % and back; a dead source drives 0 % and says so,
Undo makes it live; save -> reload keeps link and picture; bake refuses a driven weight; a keyed jaw drives the
corrective through 0 % while playing without a new surface `RenderMesh` (the C1 hold); the panels' models. Headless."""

from __future__ import annotations

import pytest

import tests._bootstrap  # noqa: F401
from core import BoneId, MorphDriver, SelectionMode
from gui import bone_model as bm
from gui import morph_model as mm
from mirai import lid_controls as lc
from mirai import morph_drivers as md
from mirai import morph_mix
from mirai.skinning import evaluate, placement_of
from tests.interaction_trace import key
from tests.test_application_animation import _jaw_setup, _render_meshes
from tests.test_application_lids import SCENE, _captured, _load
from tests.test_posed_target_view import CTRL_Z, CTRL_Y, TAB, _drag, _posed_points, _select, _symmetry_off

pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum rigging scene is not in this checkout")

V = SelectionMode.VERTEX
ORACLE = 1e-12
REST_TOGGLE = key("6")


@pytest.fixture
def d():
    return _load()


def _shown(app) -> dict:
    """The edit object's surface as the viewport shows it (the skin stage's, else the mix, else the rest shape)."""
    app.update_viewport(0)
    head = app.scene.edit_object
    chain = app.surface_chain
    surface = None
    for provider in (app.skin.provider, app.morph.provider):  # the last stage the chain runs is the one shown
        if chain.wanted(provider) and provider.surface_mesh is not None:
            surface = provider.surface_mesh
            break
    mesh = head.mesh if surface is None else surface
    return {v: tuple(mesh.vertex_position(v)) for v in head.mesh.all_vertex_ids()}


def _definition(app, weights=None) -> dict:
    """The edit object by the definition: the skin of the mix of `weights` (default: the provider's shown weights)."""
    head = app.scene.edit_object
    weights = app.morph.provider.object_weights(head.id) if weights is None else weights
    mix = morph_mix.evaluate(head.mesh, weights)
    return evaluate(head.mesh, mix, app.scene.rig, app.skin.provider.pose, placement_of(head))


def _linked(d, name="Lid zu L"):
    """Left lids captured (`Blinzeln L` = 100 %), a new target following „Oberlid L“."""
    app = d.app
    eye, up, lo = _captured(d)
    lid = app.create_morph_target(name)
    assert lid is not None, app.status_message
    assert app.set_morph_driver(MorphDriver(md.LID_UPPER, eye), lid), app.status_message
    return eye, up, lid


def _weight(app, lid) -> int:
    return app.morph.provider.weight(app.scene.edit_object.id, lid)


# -- §7 row 3: the scenario ---------------------------------------------------------------------------------------------


def test_lid_closed_new_target_follow_shape_in_pose_then_rest_is_exact_and_closed_is_the_shaped_pose(d):
    app = d.app
    _symmetry_off(app)
    rest = _shown(app)  # at rest, before anything: the picture lid 0 % must give back
    eye, up, lid = _linked(d)
    assert app.lid_value((eye, "blink")) == 100 and _weight(app, lid) == 100
    head = app.scene.edit_object
    app._morph.select_target(lid)
    app.scene.selection.mode = V
    assert app.key_press(TAB), app.status_message
    view = app._morph.view
    assert view is not None and view.lid == lid and view.context is not None  # the view in the pose (slice 1)
    points = _posed_points(head, (up,))
    assert len(points) >= 30
    _select(app, V, points[:30])
    _drag(app, "w")
    mesh = head.mesh
    assert any(any(c for c in mesh.layer_value(lid, v)) for v in points[:30])  # the stroke wrote the target
    shaped = {v: tuple(view.view_mesh.vertex_position(v)) for v in mesh.all_vertex_ids()}
    assert app.key_press(TAB), app.status_message  # back to the base
    assert app._morph.view is None
    # lid at 100 %: the base shows the shaped pose (the target driven to 100 %)
    closed = _shown(app)
    assert max(max(abs(closed[v][i] - shaped[v][i]) for i in range(3)) for v in shaped) <= ORACLE
    # lid at 0 %: the rest shape, bit for bit
    assert app.set_lid_value((eye, "blink"), 0)
    assert _weight(app, lid) == 0
    assert _shown(app) == rest
    # half closed: the corrective at 50 %, the picture by the definition
    assert app.set_lid_value((eye, "blink"), 50)
    assert _weight(app, lid) == 50
    assert _shown(app) == _definition(app)


# -- the rule, K4 and the link ------------------------------------------------------------------------------------------


def test_the_weight_is_the_source_percent_and_a_wider_open_lid_drives_zero(d):
    app = d.app
    eye, _, lid = _linked(d)
    for blink, upper, expected in ((100, 0, 100), (30, 0, 30), (30, 25, 55), (0, -40, 0), (100, 50, 100)):
        app.set_lid_value((eye, "blink"), blink)
        app.set_lid_value((eye, "upper"), upper)
        assert _weight(app, lid) == expected, (blink, upper)
    lower = app.create_morph_target("Unterlid zu L")
    assert app.set_morph_driver(MorphDriver(md.LID_LOWER, eye), lower)
    app.set_lid_value((eye, "upper"), 0)
    app.set_lid_value((eye, "lower"), -20)
    app.set_lid_value((eye, "blink"), 70)
    assert _weight(app, lower) == 50 and _weight(app, lid) == 70


def test_a_driven_weight_follows_only(d):
    app = d.app
    eye, _, lid = _linked(d)
    head = app.scene.edit_object
    assert app.morph_driven(lid)
    assert not app.set_morph_weight(30, lid) and "folgt Oberlid L" in app.status_message
    assert _weight(app, lid) == 100
    assert not app.solo_morph_target(lid)
    assert not app.key_property(app.morph_channel(lid)) and "die Quelle keyen" in app.status_message
    app._morph.select_target(lid)
    assert not app._morph.weight_hold.arm("n")
    text = app.morph_follows_text(lid)
    assert text == "‚Lid zu L‘ folgt Oberlid L (100 %)"
    # the manual weight underneath comes back when unlinked
    app.morph.provider.set_weight(head.id, 40, lid)
    assert _weight(app, lid) == 100
    assert app.set_morph_driver(None, lid)
    assert not app.morph_driven(lid) and _weight(app, lid) == 40
    assert app.set_morph_weight(30, lid)


def test_the_link_is_one_undo_step(d):
    app = d.app
    eye, _, lid = _linked(d)
    mesh = app.scene.edit_object.mesh
    assert mesh.point_layer_info(lid).driver == MorphDriver(md.LID_UPPER, eye)
    assert app.morph_driver(lid) == MorphDriver(md.LID_UPPER, eye)
    assert not app.set_morph_driver(MorphDriver(md.LID_UPPER, eye), lid)  # the same source: no step
    history = len(app.history)
    jaw = _jaw_setup(app)
    history = len(app.history)
    assert app.set_morph_driver(MorphDriver(md.JAW_OPEN, jaw), lid)
    assert len(app.history) == history + 1
    assert _weight(app, lid) == 0  # the jaw is at 0
    app.set_jaw_value(jaw, 40)
    assert _weight(app, lid) == 40
    assert app.key_press(CTRL_Z)
    assert mesh.point_layer_info(lid).driver == MorphDriver(md.LID_UPPER, eye) and _weight(app, lid) == 100
    assert app.key_press(CTRL_Y)
    assert mesh.point_layer_info(lid).driver.kind == md.JAW_OPEN and _weight(app, lid) == 40


def test_the_link_is_refused_on_the_view_and_the_options_name_every_source(d):
    app = d.app
    eye, _, lid = _linked(d)
    jaw = _jaw_setup(app)
    labels = [label for label, _ in app.morph_driver_options()]
    # AD-048 §13: then the gaze kinds per linked eye bone
    gaze = [f"{w} {side}" for side in "LR" for w in ("Blick Schläfe", "Blick Nase", "Blick hoch", "Blick runter")]
    others = [f"‚{name}‘" for x, name, _, _ in app.morph_target_rows() if x != lid]  # AD-053 §5.5: then the other targets
    assert others and labels == ["Kiefer Öffnen", "Oberlid L", "Unterlid L"] + gaze + others
    app._morph.select_target(lid)
    app.scene.selection.mode = V
    assert app.key_press(TAB)
    assert not app.set_morph_driver(MorphDriver(md.JAW_OPEN, jaw), lid)
    assert "base only" in app.status_message


# -- §4.4 rest toggle, §4.3 dead source ---------------------------------------------------------------------------------


def test_rest_toggle_drives_every_driven_target_to_zero_and_back(d):
    app = d.app
    _, _, lid = _linked(d)
    jaw = _jaw_setup(app)
    second = app.create_morph_target("Kiefer offen")
    assert app.set_morph_driver(MorphDriver(md.JAW_OPEN, jaw), second)
    app.set_jaw_value(jaw, 60)
    assert (_weight(app, lid), _weight(app, second)) == (100, 60)
    assert app.key_press(REST_TOGGLE)
    assert (_weight(app, lid), _weight(app, second)) == (0, 0)
    assert not app.morph.provider.object_weights(app.scene.edit_object.id).get(lid)
    assert app.key_press(REST_TOGGLE)
    assert (_weight(app, lid), _weight(app, second)) == (100, 60)


def test_a_dead_source_drives_zero_says_so_and_undo_makes_it_live(d):
    app = d.app
    eye, _, lid = _linked(d)
    assert app.clear_lid_control(eye), app.status_message
    assert _weight(app, lid) == 0
    assert "tot: Lider nicht eingerichtet" in app.morph_follows_text(lid)
    row = next(r for r in mm.state(app).rows if r.lid == lid)
    assert row.follows is not None and "tot" in row.follows
    assert app.key_press(CTRL_Z)
    assert app.scene.rig.lid_control(eye) is not None
    assert app.morph_follows_text(lid) == "‚Lid zu L‘ folgt Oberlid L (0 %)"
    app.set_lid_value((eye, "blink"), 80)
    assert _weight(app, lid) == 80


def test_a_deleted_bone_is_a_dead_source_by_the_rule():
    driver = MorphDriver(md.JAW_OPEN, BoneId(99))
    assert md.dead_reason(driver, None) == "Knochen fehlt"
    assert md.driven_weight(driver, None) == 0
    assert md.driven_weight(MorphDriver(md.LID_UPPER, BoneId(1), 0.25, 0.75), 0.5) == 50


# -- file, bake, the C1 hold --------------------------------------------------------------------------------------------


def test_save_and_reload_keep_the_link_and_the_picture(d, tmp_path):
    app = d.app
    eye, _, lid = _linked(d)
    app.set_lid_value((eye, "blink"), 70)
    before = _shown(app)
    path = tmp_path / "follows.mirai.json"
    assert app.save_scene_file(path)
    loaded = _load(path).app
    assert loaded.scene.edit_object.mesh.point_layer_info(lid).driver == MorphDriver(md.LID_UPPER, eye)
    assert loaded.morph.provider.weight(loaded.scene.edit_object.id, lid) == 70
    assert _shown(loaded) == before


def test_bake_refuses_a_driven_weight(d):
    app = d.app
    _, _, lid = _linked(d)
    assert not app.bake_morph_mix()
    assert "erst die Quelle auf 0" in app.status_message
    assert not mm.state(app).can_bake


def test_a_keyed_jaw_drives_the_corrective_through_zero_without_a_new_render_mesh(d):
    app = d.app
    jaw = _jaw_setup(app)
    lid = app.create_morph_target("Kiefer offen")
    assert app.set_morph_driver(MorphDriver(md.JAW_OPEN, jaw), lid)
    for frame, value in ((1, 0), (6, 60), (12, 0), (18, 60), (24, 0)):
        app.set_animation_frame(frame)
        app.set_jaw_value(jaw, value)
        assert app.key_jaw_open(jaw), app.status_message
    app.set_animation_settings(end=24, loop=True)
    app.set_animation_frame(6)
    assert _weight(app, lid) == 60
    assert app.scene.edit_object.id in app.morph.provider.held
    app.play_animation()
    app.update_viewport(1 / 24)
    app.update_viewport(0)
    assert _render_meshes(app)
    rebuilt = 0
    for _ in range(60):
        before = _render_meshes(app)
        app.update_viewport(1 / 24)
        rebuilt += len(_render_meshes(app) - before)
    assert rebuilt == 0
    app.pause_animation()


# -- panels -------------------------------------------------------------------------------------------------------------


def test_the_panel_models_show_the_link(d):
    app = d.app
    _, _, lid = _linked(d)
    st = mm.state(app)
    row = next(r for r in st.rows if r.lid == lid)
    assert row.driven and row.follows == "‚Lid zu L‘ folgt Oberlid L (100 %)"
    assert st.follow_options[0] == ("—", None)
    others = [f"‚{r.name}‘" for r in st.rows if r.lid != lid]
    assert [label for label, _ in st.follow_options[1:]] == ["Oberlid L", "Unterlid L"] + [f"{w} {side}" for side in "LR" for w in ("Blick Schläfe", "Blick Nase", "Blick hoch", "Blick runter")] + others
    app._morph.select_target(lid)
    assert mm.state(app).current_follow == "Oberlid L"
    assert bm.lid_panel_state(app).followers == "1 Korrektur-Target folgt"
    assert bm.jaw_panel_state(app).followers == ""
