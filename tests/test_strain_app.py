"""Deformation diagnostics in the app (docs/research/ANATOMICAL_FACE_ANIMATION_2026-12-30.md §17), on the Gollum test
scene Head_09: the colours follow the shown form and touch nothing; the lines come from the Face Mapping; the course over
the timeline through the real pipeline. Headless with the data side of the real sink: `pytest tests/test_strain_app.py -q`
(about a minute: one Face Mapping build)."""

import tests._bootstrap  # noqa: F401
import numpy as np
import pytest

from core import SelectionMode
from mirai import strain
from mirai import strain_lines as sl
from mirai.skinning import skin_layer
from mirai.weight_heatmap import WeightHeat
from tests.interaction_trace import OVERLAYS, make_app
from tests.test_capture_scenario import SCENE, _capture_action, _video, build_the_performer_set, data, wait_build  # noqa: F401


def load():
    app = make_app("cube")
    app.init_scene("file", scene_path=str(SCENE), **OVERLAYS)
    app.set_viewport_size(800, 600)
    app.update_viewport(0.0)
    return app


def jaw(app, value):
    app.set_jaw_value(app.scene.rig.jaw_controls[0].bone, value)
    app.update_viewport(0.0)


def repaint(app, v):
    """One vertex's weights turned over to one of its bones (what a brush stroke does to the layer)."""
    mesh, layer = app.scene.mesh, skin_layer(app.scene.mesh)
    bone = app.scene.rig.jaw_controls[0].bone
    value = mesh.layer_value(layer, v)
    mesh.set_layer_value(layer, v, {bone: 1.0} if isinstance(value, dict) else type(value)(((bone, 1.0),)))


@pytest.fixture()
def app():
    app = load()
    yield app
    app.shutdown()


@pytest.fixture(scope="module")
def mapped():
    app = load()
    assert app.open_face_map(), app.status_message
    wait_build(app)
    app.close_face_map()
    app.update_viewport(0.0)
    yield app
    app.shutdown()


# -- the colours --------------------------------------------------------------------------------------------------------


def test_opening_the_jaw_stretches_more_surface_and_only_the_view_changes(app):
    s = app.strain
    before = app.scene.mesh.export_state(), len(app.history), app.scene.rig, app.scene.animation
    assert s.set_on(True) and not s.set_on(True)
    shares = []
    for value in (0, 50, 100):
        jaw(app, value)
        assert app._soft_shading_overlay.heat is s.heat
        shares.append(s.heat.summary().stretched)
    assert shares[0] < shares[1] < shares[2] and shares[2] > 0.02
    positions, colors, _ = app._soft_shading_overlay.heat_arrays()
    cage = app._shown_cage()
    assert np.allclose(positions, cage.position_array()[cage.table_slots(s.heat.ids)], atol=1e-6)
    assert np.allclose(colors, strain.colors(s.heat.values(), s.range))
    assert s.set_on(False)
    app.update_viewport(0.0)
    assert app._soft_shading_overlay.heat is None
    assert (app.scene.mesh.export_state(), len(app.history), app.scene.rig, app.scene.animation) == before


def test_the_camera_changes_nothing_and_an_idle_tick_measures_nothing(app):
    s = app.strain
    s.set_on(True)
    jaw(app, 60)
    values, count = s.heat.values().copy(), s.heat.measures
    app.camera.orbit(0.7, 0.3)
    for _ in range(3):
        app.update_viewport(0.0)
    assert s.heat.measures == count and np.array_equal(s.heat.values(), values, equal_nan=True)


def test_a_captured_form_as_comparison(app):
    s = app.strain
    assert not s.capture_reference()  # nothing shown to compare
    s.set_on(True)
    jaw(app, 40)
    assert s.capture_reference() and s.captured
    app.update_viewport(0.0)
    assert np.nanmax(np.abs(s.heat.values())) < 1e-3
    jaw(app, 100)
    assert s.heat.summary().stretched > 0.0
    assert s.rest_reference() and not s.rest_reference()


def test_the_strain_stays_on_while_weights_are_painted(app):
    s = app.strain
    s.set_on(True)
    jaw(app, 80)
    assert app.open_weight_room(), app.status_message
    app.update_viewport(0.0)
    overlay = app._soft_shading_overlay
    assert overlay.heat is s.heat
    s.set_on(False)
    assert isinstance(overlay.heat, WeightHeat) and overlay.heat is app._weight_room.heat
    s.set_on(True)
    app.update_viewport(0.0)
    count = s.heat.measures
    repaint(app, s.heat.ids[int(np.nanargmin(np.abs(s.heat.values())))])
    app.update_viewport(0.0)
    assert s.heat.measures == count + 1
    assert app.close_weight_room()
    app.update_viewport(0.0)
    assert overlay.heat is s.heat


def test_the_face_mapping_room_keeps_its_regions(app):
    s = app.strain
    s.set_on(True)
    regions = object()
    assert s.heat_for(regions) is regions
    assert s.heat_for(None) is s.heat


def test_the_value_under_the_pointer(app):
    app.strain.set_on(True)
    jaw(app, 100)
    v = app.scene.mesh.all_vertex_ids()
    v = next(iter(v))
    app.selection.mode = SelectionMode.VERTEX
    assert app.strain_under_pointer() is None
    app.selection.hovered = v
    assert app.strain_under_pointer() == app.strain.heat.at([v])


def test_a_new_scene_drops_what_was_measured_and_keeps_the_switch(app):
    s = app.strain
    s.set_on(True)
    s.capture_reference()
    app.init_scene("cube", **OVERLAYS)
    app.update_viewport(0.0)
    assert s.on and not s.captured and len(s.heat.ids) == 8
    assert app._soft_shading_overlay.heat is s.heat
    assert np.allclose(s.heat.values(), 0.0)


# -- the lines ----------------------------------------------------------------------------------------------------------


def test_without_a_mapping_the_lines_say_what_to_do(app):
    s = app.strain
    s.set_lines(True)
    app.update_viewport(0.0)
    assert s.sampler is None and "Gesicht zuordnen" in s.line_hint()
    assert all(r.character is None and r.performer is None for r in s.rows())
    assert not s.measure_course() and app.status_message == s.line_hint()


def test_the_lines_of_gollum_follow_the_jaw(mapped):
    app, s = mapped, mapped.strain
    s.set_lines(True)
    values = {}
    for value in (0, 100):
        jaw(app, value)
        assert s.line_hint() is None
        values[value] = {r.key: r.character for r in s.rows()}
        assert not any(r.problem for r in s.rows())
    for key in ("mouth_jaw_R", "mouth_jaw_L", "mouth_lower", "cheek_jaw_R", "cheek_jaw_L"):
        assert values[100][key] > values[0][key] + 0.1, key
    for key in ("forehead_R", "frown", "sneer_L"):
        assert values[100][key] == pytest.approx(values[0][key], abs=0.02), key
    (segments, colours, wide), wire = s.drawn()
    assert len(segments) == len(s.sampler.first) and wire is None
    assert wide.sum() == len(sl.BY_KEY[s.selected].landmarks) - 1
    s.set_lines(False)
    app.update_viewport(0.0)
    assert s.sampler is None


def test_a_missing_corner_ends_only_its_line(mapped):
    app, s = mapped, mapped.strain
    s.set_lines(True)
    app.update_viewport(0.0)
    mesh = app.scene.mesh
    chin = next(t for t in s.sampler.traces if t.line.key == "chin")
    others = {int(v) for t in s.sampler.traces if t.line.key != "chin" for v in t.vertices.reshape(-1)}
    gone = next(int(v) for v in chin.vertices.reshape(-1) if int(v) not in others)
    traces = s._traces
    s._traces = tuple(t if t.line.key != "chin" else sl.Trace(t.line, np.where(t.vertices == gone, 10 ** 9, t.vertices),
                                                              t.weights) for t in traces)
    s._build_sampler(mesh)
    s._sample()
    rows = {r.key: r for r in s.rows()}
    assert rows["chin"].problem == sl.TEXT_GONE and rows["chin"].character is None
    assert rows["frown"].problem is None and rows["frown"].character is not None
    s._traces = traces
    s._build_sampler(mesh)


def test_performer_beside_gollum_over_the_timeline(mapped, data):  # noqa: F811
    """A synthetic take, imported: both sides at the same frame, the course through the pipeline, "before" after a
    change, the frame and the video untouched."""
    from types import SimpleNamespace

    app, s = mapped, mapped.strain
    d = SimpleNamespace(app=app)
    s.set_lines(True)
    app.update_viewport(0.0)
    assert "keine Aufnahme" in s.performer_hint()
    build_the_performer_set(d, data)
    app.update_viewport(0.0)
    _video(app)
    assert app.load_face_mesh(data["a"]), app.status_message
    _capture_action(app, "import")
    s.wait_track(120)
    app.update_viewport(0.0)
    assert s.performer_hint() is None, s.performer_hint()
    settings = app.animation_settings()
    k = s.index_of("mouth_jaw_R")
    frames, human = s.performer_series(k)
    assert len(frames) > 50 and np.nanmax(np.abs(human)) > 0.02
    middle = int(frames[int(np.nanargmax(np.abs(human)))])
    app.set_animation_frame(middle)
    app.update_viewport(0.0)
    row = next(r for r in s.rows() if r.key == "mouth_jaw_R")
    assert row.performer == pytest.approx(human[list(frames).index(middle)], abs=1e-6)
    (segments, _, _), wire = s.drawn()
    assert wire.shape == (468, 3) and len(segments) == 2 * len(s.sampler.first)
    gollum = np.array([p for p in s.sampler.points(s._neutral)])
    assert wire[:, 0].min() > gollum[:, 0].max()  # beside, not on top

    history, video = len(app.history), app.likeness.video.frame
    assert s.measure_course()
    for _ in range(2000):
        if not s.course_busy:
            break
        app.update_viewport(0.0)
    assert not s.course_busy and app.animation_frame == middle
    assert len(app.history) == history and app.likeness.video.frame == video
    measured, values = s.course.series(k)
    assert measured[0] == settings.start and measured[-1] == settings.end and len(measured) == settings.end
    # what the course says is what the frame shows
    for frame in (measured[3], middle):
        app.set_animation_frame(frame)
        app.update_viewport(0.0)
        assert next(r for r in s.rows() if r.key == "mouth_jaw_R").character == pytest.approx(values[frame - 1], abs=1e-5)

    assert s.before is None
    repaint(app, next(v for v, _ in app.scene.mesh.layer_items(skin_layer(app.scene.mesh))))
    app.update_viewport(0.0)
    assert len(s.before.frames) == len(measured) and not s.course.frames
    s.forget_before()
    assert s.before is None
