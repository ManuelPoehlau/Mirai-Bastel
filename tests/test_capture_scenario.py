"""AD-053 §11 (slice 3): the capture scenario, as named steps in the AD-027 scenario style (the
`test_jaw_control_scenario` pattern), headless, on `scenes/Gollum_Head_09_angry_test.mirai.json`; synthetic performer
data only (MediaPipe's canonical face, `tests.performer_support` - no person's face, no personal take).

load Head_09 -> the character set binds one expression by hand (Face Mapping room) -> build the performer set -> import
a synthetic take (32 expressions still unbound) -> a hand key on a half-strength hand layer (the §5.4 formula) -> a
Loop Insert on the head -> Undo to the start / Redo to the end exact -> save -> load text-exact -> re-solve (the hand
layer stays valid) -> a second take (the old hand layer „aus früherer Aufnahme“, new keys in a new hand layer) -> bind
an unbound expression (its channel converted in the binding's own Undo step, Undo gives it back) -> sculpt a bound
target (the samples - the timing - unchanged) -> delete a target and Undo (its channel not live, then live again).
Through all of it every mesh's `face_regions` are the start's, except what the one Loop Insert wrote.

Mutation checks run by hand for the slice (AD-053 §20), each fails a step here: the layer order reversed in
`layers.value_at` (`a_hand_key_at_half_strength`), replace as `v = W·s` instead of `v + W·(s − v)` (same step, the
capture under a half-strength hand layer), the keying formula without `/ W` (same step), `Animation.remapped` leaving
the layers' channels alone (`save_and_load`: the loaded head has another ObjectId).
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401
from core.ids import LayerId, VertexId
from mirai import face_mapping_files as fmf
from mirai.animation import channels as kinds
from mirai.capture import source as csrc
from mirai.performer import profile as pf
from tests import performer_support as ps
from tests._video_fake import FakeBackend
from tests.interaction_trace import CTRL_Y, CTRL_Z, Driver, key
from tests.mesh_invariants import assert_layer_invariants
from tests.rig_support import POSE_TOGGLE
from tests.test_capture_room import add_eye_columns
from tests.test_face_map_characters import _wait as wait_build

SCENE = Path(__file__).resolve().parents[1] / "scenes" / "Gollum_Head_09_angry_test.mirai.json"
pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum Head_09 scene is not in this checkout")

HEAD_INDEX = 7
I = key("i")
BOUND, UNBOUND = "mouthSmileLeft", "browInnerUp"
TARGET_1, TARGET_2 = 9, 10  # „Target 1“, „Target 2“ of the head


# -- helpers ---------------------------------------------------------------------------------------------------------


def _head(app):
    return list(app.scene.objects.values())[HEAD_INDEX]


def _regions(app) -> dict:
    return {obj.name: obj.mesh.face_regions for obj in app.scene.objects.values() if obj.mesh is not None}


def _document(app):
    state = app.scene.mesh.export_state()
    mapping = app.face_map.mapping
    return ({k: v for k, v in state.items() if not k.endswith("_counter")}, app.scene.animation,
            None if mapping is None else mapping.character_set)


def _ticks(app, n=2):
    for _ in range(n):
        app.update_viewport(0.0)


def _video(app) -> None:
    room = app._likeness_room
    room.video_backend = lambda: FakeBackend(size=(640, 480), duration=4.0)
    room.video_availability = lambda: (True, "fake")
    assert app.new_likeness_camera()
    assert app.look_through(app.likeness.active)
    assert app.load_likeness_video(app.likeness.active, "rom_synthetic.mp4"), app.status_message
    _ticks(app, 4)


def _wait_import(app) -> None:
    capture = app._capture
    while capture.busy:
        capture.worker.wait(120.0)
        app.update_viewport(0.0)
    _ticks(app, 1)


def _capture_action(app, name, *args) -> None:
    assert app.capture_action(name, *args), app.status_message
    _wait_import(app)


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("capture_scenario")
    (tmp / "a").mkdir()
    (tmp / "b").mkdir()
    a, plan = ps.rom_take(tmp / "a")
    b, _ = ps.rom_take(tmp / "b", seed=11)
    add_eye_columns(a)
    add_eye_columns(b, gaze_x=-0.2, closure=0.1)
    return {"a": a, "b": b, "plan": plan, "tmp": tmp}


# -- the steps -------------------------------------------------------------------------------------------------------


def load(path=SCENE, renumber: bool = False) -> Driver:
    """`renumber`: the original scene loaded first, so the file's objects get other ObjectIds (the remap is real)."""
    d = Driver("cube")
    if renumber:
        d.app.load_scene("file", scene_path=str(SCENE))
    d.app.load_scene("file", scene_path=str(path))
    d.app.set_viewport_size(800, 600)
    d.app.update_viewport(0)
    return d


def bind_one_expression_by_hand(d) -> tuple:
    """Face Mapping: the build, then one expression bound to an existing target (the rest stay unbound). -> the
    document and the History depth before the binding (the scenario's start: the build itself is no Undo step)."""
    app = d.app
    assert app.open_face_map(), app.status_message
    wait_build(app)
    start = _document(app), len(app.history)
    room = app.face_map
    assert room.bind_existing_character(BOUND, TARGET_1), app.status_message
    app.close_face_map()
    return start


def build_the_performer_set(d, data) -> Path:
    """A synthetic profile from the ROM take, saved outside Git, loaded for the import."""
    asset = d.app.face_map.performer_profile  # none yet
    assert asset is None
    from mirai.media.face_mesh import load_face_mesh

    take = load_face_mesh(data["a"])
    profile = pf.build(ps.picked_draft(data["plan"]), take, rom_sha256=pf.file_sha256(data["a"]), display_name="Test")
    path = pf.save(profile, data["tmp"] / "Test.performer.npz")
    assert d.app.face_map.load_performer_profile(path)
    return path


def import_the_take(d, data) -> None:
    app = d.app
    _video(app)
    assert app.load_face_mesh(data["a"]), app.status_message
    steps = len(app.history)
    _capture_action(app, "import")
    assert len(app.history) == steps + 1
    capture, hand = app.scene.animation.layers
    head = _head(app)
    assert capture.sample(kinds.morph_channel(head.id, TARGET_1)) is not None  # the bound one
    assert UNBOUND in app._capture.unbound_names() and len(app._capture.unbound_names()) == 32
    assert hand.name == "Hand" and not hand.tracks


def a_hand_key_at_half_strength(d) -> None:
    """Desired 60 over what the capture gives: a = (60 − below) / 0.5 stored, 60 shown; the capture underneath at half
    strength mixes by `v + W·(s − v)`."""
    app = d.app
    capture, hand = app.scene.animation.layers
    bone = app.scene.rig.jaw_controls[0].bone
    jaw = kinds.jaw_channel(bone)
    assert app.capture_action("layer_weight", hand.id, 0.5)
    app.set_animation_frame(20)
    below = app._animation.value(jaw)
    s = capture.sample(jaw).values[20 - capture.sample(jaw).start]
    assert below == pytest.approx(s)  # rest 0 under a full-strength capture
    assert app.set_jaw_value(bone, 60) and app.key_jaw_open(bone)
    stored = app.scene.animation.layer(hand.id).track(jaw).key_at(20).value
    assert stored == pytest.approx((60 - below) / 0.5)
    app.set_animation_frame(21)
    app.set_animation_frame(20)
    assert app._animation.value(jaw) == pytest.approx(60.0) and app.jaw_value(bone) == 60
    # the capture at half strength over a base key of 40 (hand layer muted): 40 + 0.5 · (s − 40)
    assert app.capture_action("layer_muted", hand.id, True)
    assert app.capture_action("key_layer", 0)
    assert app.set_jaw_value(bone, 40) and app.key_jaw_open(bone)
    assert app.scene.animation.track(jaw).key_at(20).value == 40.0
    assert app.capture_action("layer_weight", capture.id, 0.5)
    assert s != 40.0 and app._animation.value(jaw) == pytest.approx(40.0 + 0.5 * (s - 40.0))
    for _ in range(3):
        assert app.key_press(CTRL_Z)
    assert app.capture_action("key_layer", None)
    assert app._animation.value(jaw) == pytest.approx(60.0)


def a_loop_insert_on_the_head(d) -> None:
    """`6` = rest, `2`, an edge, I, `6`: new vertices; the capture's samples (LayerIds, ObjectIds) are untouched."""
    app = d.app
    before = app.scene.animation
    mesh = app.scene.mesh
    count = len(list(mesh.all_vertex_ids()))
    d.tap(POSE_TOGGLE)
    d.tap(key("2"))
    edge = max(mesh.all_edge_ids(), key=lambda e: int(e))
    app.selection.edges = {edge}
    d.tap(I)
    assert app.status_message.startswith("Loop Insert"), app.status_message
    assert len(list(mesh.all_vertex_ids())) > count
    assert_layer_invariants(mesh)
    d.tap(POSE_TOGGLE)
    assert app.scene.animation is before


def undo_to_the_start_and_redo_to_the_end(d, start, depth) -> None:
    app = d.app
    end = _document(app)
    steps = len(app.history) - depth
    for _ in range(steps):
        assert app.key_press(CTRL_Z)
    assert _document(app) == start
    for _ in range(steps):
        assert app.key_press(CTRL_Y)
    assert _document(app) == end


def save_and_load(d, tmp: Path) -> Driver:
    app = d.app
    first = tmp / "capture.mirai.json"
    assert app.save_scene_file(first)
    raw = json.loads(first.read_text(encoding="utf-8"))
    assert raw["version"] == 24
    saved_head = _head(app).id
    loaded = load(first, renumber=True)
    assert _head(loaded.app).id != saved_head
    back = {new: old for new, old in zip(loaded.app.scene.objects, app.scene.objects)}
    assert loaded.app.scene.animation.remapped(back) == app.scene.animation  # every sample and weight, bit-exact
    second = tmp / "again.mirai.json"
    assert loaded.app.save_scene_file(second)
    again = json.loads(second.read_text(encoding="utf-8"))["animation"]
    assert again["layers"][1] == raw["animation"]["layers"][1]  # the hand layer names no object: the same text
    animation = loaded.app.scene.animation
    head = _head(loaded.app)
    assert animation.layers[0].sample(kinds.morph_channel(head.id, TARGET_1)) is not None  # remapped to the new id
    assert loaded.app.face_map.mapping.character_set.entry(BOUND) is not None
    return loaded


def resolve_keeps_the_hand_layer(d, data, profile) -> None:
    app = d.app
    _video(app)
    assert app.load_face_mesh(data["a"]) and app.face_map.load_performer_profile(profile)
    capture, hand = app.scene.animation.layers
    app.performer.set_size = 16
    _capture_action(app, "resolve", capture.id)
    after = app.scene.animation
    assert after.layer(hand.id) == hand and not csrc.earlier_take(after, hand)
    assert after.layer(capture.id).samples != capture.samples


def a_second_take(d, data) -> None:
    app = d.app
    capture, hand = app.scene.animation.layers
    assert app.load_face_mesh(data["b"]), app.status_message
    _capture_action(app, "retake", capture.id)
    after = app.scene.animation
    assert [layer.name for layer in after.layers] == ["Aufnahme", "Hand", "Hand 2"]
    assert csrc.earlier_take(after, after.layer(hand.id))
    bone = app.scene.rig.jaw_controls[0].bone
    app.set_animation_frame(12)
    assert app.set_jaw_value(bone, 25) and app.key_jaw_open(bone)
    assert app.scene.animation.layers[2].track(kinds.jaw_channel(bone)).key_at(12) is not None
    assert app.scene.animation.layer(hand.id) == after.layer(hand.id)


def bind_an_unbound_expression(d) -> None:
    app = d.app
    head = _head(app)
    expression = kinds.Channel(kinds.EXPRESSION, (UNBOUND,), object=head.id)
    morph = kinds.morph_channel(head.id, TARGET_2)
    capture = app.scene.animation.layers[0]
    values = capture.sample(expression).values
    assert app.open_face_map(), app.status_message
    steps = len(app.history)
    assert app.face_map.bind_existing_character(UNBOUND, TARGET_2), app.status_message
    app.close_face_map()
    assert len(app.history) == steps + 1  # the binding and the conversion: one step
    converted = app.scene.animation.layers[0]
    assert converted.sample(expression) is None and converted.sample(morph).values == values
    assert UNBOUND not in app._capture.unbound_names()
    assert app.key_press(CTRL_Z)
    assert app.scene.animation.layers[0].sample(expression).values == values
    assert app.face_map.mapping.character_set.entry(UNBOUND) is None
    assert app.key_press(CTRL_Y)
    assert app.scene.animation.layers[0].sample(morph).values == values


def sculpt_a_bound_target(d) -> None:
    """The look changes, the timing does not: the capture's samples are untouched by a target edit."""
    app = d.app
    before = app.scene.animation
    mesh = app.scene.mesh
    vid = next(iter(mesh.all_vertex_ids()))

    def sculpt(m):
        m.set_layer_value(LayerId(TARGET_1), VertexId(int(vid)), (0.01, 0.0, 0.0))

    assert app._mesh_transaction("Target 1 formen (Test)", sculpt, moved_of=lambda _: set()).changed
    assert app.scene.animation is before


def delete_a_target_and_undo(d) -> None:
    app = d.app
    head = _head(app)
    morph = kinds.morph_channel(head.id, TARGET_1)
    targets = app._animation.targets
    assert kinds.is_live(morph, targets)
    assert app.delete_morph_target(LayerId(TARGET_1)), app.status_message
    assert not kinds.is_live(morph, targets)
    assert app.scene.animation.layers[0].sample(morph) is not None  # kept, not live (D7)
    assert app.key_press(CTRL_Z)
    assert kinds.is_live(morph, targets)


def test_the_capture_scenario(data, tmp_path, monkeypatch):
    monkeypatch.setattr(pf, "PERFORMER_DIR", tmp_path / "performers")
    d = load()
    app = d.app
    regions_start = _regions(app)
    start, depth = bind_one_expression_by_hand(d)
    profile = build_the_performer_set(d, data)
    import_the_take(d, data)
    a_hand_key_at_half_strength(d)
    assert _regions(app) == regions_start
    a_loop_insert_on_the_head(d)
    regions_loop = _regions(app)
    assert {n for n in regions_loop if regions_loop[n] != regions_start[n]} <= {_head(app).name}
    undo_to_the_start_and_redo_to_the_end(d, start, depth)
    loaded = save_and_load(d, tmp_path)
    app.shutdown()
    resolve_keeps_the_hand_layer(loaded, data, profile)
    a_second_take(loaded, data)
    bind_an_unbound_expression(loaded)
    sculpt_a_bound_target(loaded)
    delete_a_target_and_undo(loaded)
    assert _regions(loaded.app) == regions_loop
    loaded.app.shutdown()
