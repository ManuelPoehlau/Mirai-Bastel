"""AD-053 §13 slice 3 through `Application`, headless, on `scenes/Gollum_Head_09_angry_test.mirai.json` (a jaw
control, two lid controls, two eyes): the capture import as one Undo step (a capture layer + an empty hand layer),
the jaw / lid / gaze / expression samples, the evaluation, a hand key at half layer strength, region mute, re-solve
(hand layer stays valid), re-take (old hand layer „aus früherer Aufnahme“, keys in a new one), save / load text-exact,
and the video sync with the fake mpv backend (video drives the timeline, timeline scrub / step seek the video, loop
and end rules, a removed video hands the timeline its own clock). Synthetic takes and profile only
(`tests.performer_support`); the Gollum targets bound by a test host override (the Face Mapping path is in
`test_capture_scenario.py`)."""

from __future__ import annotations

import csv
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401
from core.ids import LayerId
from mirai.animation import channels as kinds
from mirai.application import Application
from mirai.capture import regions
from mirai.capture import source as csrc
from mirai.controllers import capture as cap
from mirai.interaction.input import Input
from mirai.media.face_mesh import load_face_mesh
from mirai.performer import profile as pf
from tests import performer_support as ps
from tests._video_fake import FakeBackend

ROOT = Path(__file__).resolve().parents[1]
SCENE = ROOT / "scenes" / "Gollum_Head_09_angry_test.mirai.json"
HEAD_INDEX = 7

pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum Head_09 scene is not in this checkout")

CTRL_Z = Input("key", "z", frozenset({"ctrl"}))
CTRL_Y = Input("key", "y", frozenset({"ctrl"}))


def add_eye_columns(take: Path, gaze_x: float = 0.4, closure: float = 0.25) -> None:
    """The take's CSV with the eye columns `analyze_video.py` writes (constant values: easy to check)."""
    path = take.with_name(take.name[: -len(".facemesh.npz")] + ".csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    fields = list(rows[0].keys()) + ["gaze_x", "gaze_y", "L_closure", "R_closure", "eye_width_px"]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for row in rows:
            row.update(gaze_x=gaze_x, gaze_y=0.0, L_closure=closure, R_closure=closure, eye_width_px=30.0)
            w.writerow(row)


@pytest.fixture(scope="module")
def takes(tmp_path_factory):
    """Two synthetic takes (other seeds: another SHA) and a profile built from the first."""
    tmp = tmp_path_factory.mktemp("capture")
    (tmp / "a").mkdir()
    (tmp / "b").mkdir()
    a, plan = ps.rom_take(tmp / "a")
    b, _ = ps.rom_take(tmp / "b", seed=11)
    add_eye_columns(a)
    add_eye_columns(b, gaze_x=-0.2, closure=0.1)
    asset = load_face_mesh(a)
    prof = pf.build(ps.picked_draft(plan), asset, rom_sha256=pf.file_sha256(a), display_name="Test")
    return {"a": a, "b": b, "profile": pf.save(prof, tmp / "Test.performer.npz")}


def _ticks(app, n: int = 2) -> None:
    for _ in range(n):
        app.update_viewport(0.0)


def make_app(takes, monkeypatch, tmp_path, video: bool = True) -> Application:
    monkeypatch.setattr(pf, "PERFORMER_DIR", tmp_path / "performers")
    app = Application()
    app.init_scene("cube")
    app.set_viewport_size(1000, 700)
    app.load_scene("file", scene_path=str(SCENE))
    FakeBackend.instances.clear()
    room = app._likeness_room
    room.video_backend = lambda: FakeBackend(size=(640, 480), duration=4.0)
    room.video_availability = lambda: (True, "fake")
    if video:
        assert app.new_likeness_camera()
        index = app.likeness.active
        assert app.look_through(index)
        assert app.load_likeness_video(index, "rom_synthetic.mp4"), app.status_message
        _ticks(app, 4)
    assert app.load_face_mesh(takes["a"]), app.status_message
    assert app.face_map.load_performer_profile(takes["profile"])
    head = head_of(app)
    app._capture.host.bindings = lambda: (head.id, {"mouthSmileLeft": LayerId(9)})
    return app


def head_of(app):
    return list(app.scene.objects.values())[HEAD_INDEX]


def wait_import(app, timeout: float = 120.0) -> None:
    capture = app._capture
    while capture.busy:
        capture.worker.wait(timeout)
        app.update_viewport(0.0)
    _ticks(app, 1)


def run(app, name, *args) -> bool:
    done = app.capture_action(name, *args)
    assert done, app.status_message
    wait_import(app)
    return done


@pytest.fixture
def app(takes, monkeypatch, tmp_path):
    app = make_app(takes, monkeypatch, tmp_path)
    yield app
    app.shutdown()


def _layers(app):
    return {layer.name: layer for layer in app.scene.animation.layers}


# -- the import ------------------------------------------------------------------------------------------------------


def test_import_is_one_undo_step_with_a_capture_and_an_empty_hand_layer(app):
    steps = len(app.history)
    run(app, "import")
    animation = app.scene.animation
    assert len(app.history) == steps + 1
    capture, hand = animation.layers
    assert (capture.name, capture.mode, capture.outside) == ("Aufnahme", "replace", "none")
    assert (hand.name, hand.mode, hand.tracks) == ("Hand", "add", ())
    src = csrc.of(capture)
    assert isinstance(src, csrc.CaptureSource) and src.take_name == "rom_synthetic.facemesh.npz"
    assert src.video_name == "rom_synthetic.mp4" and src.profile_name == "Test" and src.fps == 30.0
    assert isinstance(csrc.of(hand), csrc.HandSource) and csrc.of(hand).capture_layer == capture.id
    assert animation.fps == 30.0 and animation.end == capture.samples[0].end  # a scene without animation: the take's rate
    assert app.key_press(CTRL_Z)
    assert app.scene.animation is None
    assert app.key_press(CTRL_Y)
    assert app.scene.animation == animation


def test_import_writes_jaw_lids_gaze_and_bound_and_unbound_expressions(app):
    run(app, "import")
    capture = app.scene.animation.layers[0]
    head = head_of(app)
    by_kind = {}
    for s in capture.samples:
        by_kind.setdefault(s.channel.kind, []).append(s.channel)
    rig = app.scene.rig
    assert by_kind[kinds.JAW_OPEN] == [kinds.jaw_channel(rig.jaw_controls[0].bone)]
    assert set(by_kind[kinds.LID]) == {kinds.lid_channel((c.eye, "blink")) for c in rig.lid_controls}
    assert by_kind[kinds.GAZE] == list(kinds.gaze_channels())
    assert by_kind[kinds.MORPH] == [kinds.morph_channel(head.id, 9)]
    assert len(by_kind[kinds.EXPRESSION]) == 32 and all(c.object == head.id for c in by_kind[kinds.EXPRESSION])
    lid = capture.sample(by_kind[kinds.LID][0])
    assert set(lid.values) == {20.0}  # closure 0.25 everywhere: (0.25 − 0.10) / 0.75 (open enough for the gaze)
    gaze = capture.sample(by_kind[kinds.GAZE][0])
    assert max(gaze.values) == pytest.approx(14.0)  # 35 · 0.4
    assert "32 Ausdrücke noch ohne Gollum-Ziel" in app.status_message
    assert app._capture.unbound_names()[0] == "browDownLeft"


def test_the_capture_drives_the_controls_and_expressions_are_not_dead(app):
    run(app, "import")
    capture = app.scene.animation.layers[0]
    lid_channel = next(s.channel for s in capture.samples if s.channel.kind == kinds.LID)
    app.set_animation_frame(5)
    assert app._animation.value(lid_channel) == 20.0
    assert app.animation_key_state(lid_channel) == "animated"
    from gui import timeline_model as tm

    assert tm.timeline_state(app).dead == ()  # unbound expressions wait, they are not dead tracks


def test_a_second_import_of_the_same_take_is_refused(app):
    run(app, "import")
    assert not app.capture_action("import")
    assert "Neu rechnen" in app.status_message


# -- keys in the hand layer, layer and region weights -----------------------------------------------------------------


def test_a_hand_key_at_half_layer_strength_gives_exactly_the_desired_value(app):
    run(app, "import")
    capture, hand = app.scene.animation.layers
    bone = app.scene.rig.jaw_controls[0].bone
    jaw = kinds.jaw_channel(bone)
    assert app.capture_action("layer_weight", hand.id, 0.5)
    app.set_animation_frame(8)
    below = app._animation.value(jaw)
    assert app.set_jaw_value(bone, 60)
    steps = len(app.history)
    assert app.key_jaw_open(bone)
    assert len(app.history) == steps + 1
    hand = app.scene.animation.layer(hand.id)
    assert hand.track(jaw).key_at(8).value == pytest.approx((60 - below) / 0.5)
    assert app.scene.animation.layer(capture.id).samples == capture.samples  # the capture untouched
    app.set_animation_frame(9)
    app.set_animation_frame(8)
    assert app._animation.value(jaw) == pytest.approx(60.0)
    assert app.jaw_value(bone) == 60


def test_keying_a_muted_hand_layer_is_refused(app):
    run(app, "import")
    _capture, hand = app.scene.animation.layers
    bone = app.scene.rig.jaw_controls[0].bone
    assert app.capture_action("layer_muted", hand.id, True)
    steps = len(app.history)
    assert not app.key_jaw_open(bone)
    assert "stumm" in app.status_message and len(app.history) == steps


def test_without_a_usable_hand_layer_the_first_key_makes_one_in_the_same_step(app):
    run(app, "import")
    _capture, hand = app.scene.animation.layers
    assert app.capture_action("delete_layer", hand.id)
    bone = app.scene.rig.jaw_controls[0].bone
    assert app.set_jaw_value(bone, 40)
    steps = len(app.history)
    assert app.key_jaw_open(bone)
    assert len(app.history) == steps + 1
    names = [layer.name for layer in app.scene.animation.layers]
    assert names == ["Aufnahme", "Hand"]
    assert app.scene.animation.next_layer_id == 4  # ids are never reused
    assert app.key_press(CTRL_Z)
    assert [layer.name for layer in app.scene.animation.layers] == ["Aufnahme"]


def test_region_mute_is_one_step_and_silences_only_that_region(app):
    run(app, "import")
    capture = app.scene.animation.layers[0]
    head = head_of(app)
    smile = kinds.morph_channel(head.id, 9)
    bone = app.scene.rig.jaw_controls[0].bone
    jaw = kinds.jaw_channel(bone)
    rows = dict((r, w) for r, _label, w in app._capture.region_rows(capture.id))
    assert set(rows) == {"brauen", "lider", "blick", "blickhoehe", "wangen", "nase", "mund", "kiefer"} and set(rows.values()) == {1.0}
    steps = len(app.history)
    assert app.capture_action("region_weight", capture.id, "mund", 0.0)
    assert len(app.history) == steps + 1
    muted = app.scene.animation.layer(capture.id)
    assert muted.channel_weight(smile) == 0.0
    assert muted.channel_weight(jaw) == 1.0  # the jaw is its own region
    mouth_names = [c.ref[0] for c in muted.channels() if c.kind == kinds.EXPRESSION and c.ref[0].startswith("mouth")]
    assert mouth_names and all(muted.channel_weight(c) == 0.0 for c in muted.channels()
                               if c.kind == kinds.EXPRESSION and c.ref[0].startswith("mouth"))
    assert app.capture_action("region_weight", capture.id, "mund", 1.0)
    assert app.scene.animation.layer(capture.id).channel_weights == ()


# -- re-solve and re-take (P-7) --------------------------------------------------------------------------------------


def test_resolve_keeps_the_hand_layer_valid_and_its_keys(app):
    run(app, "import")
    capture, hand = app.scene.animation.layers
    bone = app.scene.rig.jaw_controls[0].bone
    app.set_animation_frame(6)
    assert app.set_jaw_value(bone, 70) and app.key_jaw_open(bone)
    keyed = app.scene.animation.layer(hand.id)
    app.performer.set_size = 16  # another set: other samples
    run(app, "resolve", capture.id)
    after = app.scene.animation
    assert [layer.id for layer in after.layers] == [capture.id, hand.id]
    assert after.layer(hand.id) == keyed
    assert not csrc.earlier_take(after, keyed)
    assert after.layer(capture.id).samples != capture.samples
    assert app.animation_key_layer.id == hand.id


def test_resolve_refuses_when_the_layers_take_is_nowhere_to_be_found(app, takes, tmp_path):
    run(app, "import")
    capture = app.scene.animation.layers[0]
    gone = replace(csrc.of(capture), take_name="weg.facemesh.npz", take_sha256="0" * 64)
    assert not app.capture.finds_take(gone)
    assert app._animation.commit(app.scene.animation.with_layer(replace(capture, source=gone.to_text())), "Test")
    assert not app.capture_action("resolve", capture.id)
    assert "weg.facemesh.npz" in app.status_message


def test_a_muted_region_gets_its_strength_back(app, tmp_path):
    run(app, "import")
    capture = app.scene.animation.layers[0]
    weight = lambda: {k: w for k, _label, w in app.capture.region_rows(capture.id)}["mund"]  # noqa: E731
    assert app.capture_action("region_weight", capture.id, "mund", 0.4)
    steps = len(app.history)
    assert app.capture_action("region_muted", capture.id, "mund", True) and weight() == 0.0
    app.performer.set_size = 16
    run(app, "resolve", capture.id)  # the strength outlives „Neu rechnen“
    assert weight() == 0.0
    assert app.capture_action("region_muted", capture.id, "mund", False) and weight() == 0.4
    assert len(app.history) == steps + 3
    assert app.key_press(CTRL_Z) and weight() == 0.0


def test_a_new_channel_takes_the_strength_of_its_region(app):
    """„Mund stumm“ stays the whole mouth when „Neu rechnen“ brings more expressions along."""
    app.performer.set_size = 16
    run(app, "import")
    capture = app.scene.animation.layers[0]
    assert app.capture_action("region_muted", capture.id, "mund", True)
    before = set(capture.channels())
    app.performer.set_size = 33
    run(app, "resolve", capture.id)
    after = app.scene.animation.layer(capture.id)
    src = csrc.of(after)
    new = [c for c in after.channels() if c not in before and regions.of_channel(c, src.expressions) == "mund"]
    assert new and all(after.channel_weight(c) == 0.0 for c in new)


def test_curves_are_stale_once_the_profile_or_a_target_changed(app, takes, tmp_path):
    run(app, "import")
    capture = app.scene.animation.layers[0]
    assert app.capture.stale_layers() == {}
    head = head_of(app)
    app._capture.host.bindings = lambda: (head.id, {"mouthSmileLeft": LayerId(9), "browInnerUp": LayerId(10)})
    assert "anderes Gollum-Ziel" in app.capture.stale_layers()[capture.id]
    app._capture.host.bindings = lambda: (head.id, {"mouthSmileLeft": LayerId(9)})
    assert app.capture.stale_layers() == {}
    prof = pf.load(takes["profile"])
    shapes = prof.shapes.copy()
    shapes[0] *= 1.1
    app.face_map.load_performer_profile(pf.save(replace(prof, shapes=shapes), tmp_path / "Neu.performer.npz"))
    assert "Darsteller-Profils" in app.capture.stale_layers()[capture.id]
    assert app.load_face_mesh(takes["b"])
    assert app.capture.resolve_all() == 1
    wait_import(app)
    assert app.capture.stale_layers() == {}


def test_retake_marks_the_old_hand_layer_and_new_keys_go_to_a_new_one(app, takes):
    run(app, "import")
    capture, hand = app.scene.animation.layers
    assert app.load_face_mesh(takes["b"]), app.status_message
    before = app.scene.animation
    run(app, "resolve", capture.id)  # „Neu rechnen“ finds the layer's own take, though another one is loaded (§21.2)
    assert app.scene.animation == before  # the same take, the same curves
    run(app, "retake", capture.id)
    after = app.scene.animation
    names = [layer.name for layer in after.layers]
    assert names == ["Aufnahme", "Hand", "Hand 2"]
    assert csrc.earlier_take(after, after.layer(hand.id))
    roles = {layer.name: role for layer, role, _src in app._capture.layer_rows()}
    assert roles == {"Aufnahme": cap.CAPTURE, "Hand": cap.EARLIER, "Hand 2": cap.HAND}
    bone = app.scene.rig.jaw_controls[0].bone
    assert app.set_jaw_value(bone, 30) and app.key_jaw_open(bone)
    assert app.scene.animation.layers[2].track(kinds.jaw_channel(bone)) is not None
    assert app.scene.animation.layer(hand.id).tracks == ()
    assert not app.capture_action("key_layer", hand.id)  # „aus früherer Aufnahme“: no new keys


# -- save / load -----------------------------------------------------------------------------------------------------


def test_save_load_save_is_text_identical(app, tmp_path):
    run(app, "import")
    capture, hand = app.scene.animation.layers
    assert app.capture_action("region_weight", capture.id, "brauen", 0.25)
    bone = app.scene.rig.jaw_controls[0].bone
    assert app.set_jaw_value(bone, 55) and app.key_jaw_open(bone)
    first = tmp_path / "one.mirai.json"
    assert app.save_scene_file(first)
    raw = json.loads(first.read_text(encoding="utf-8"))
    assert raw["version"] == 24 and raw["animation"]["next_layer_id"] == 3
    other = Application()
    other.init_scene("cube")
    other.load_scene("file", scene_path=str(first))
    second = tmp_path / "two.mirai.json"
    assert other.save_scene_file(second)
    a = json.loads(first.read_text(encoding="utf-8"))
    b = json.loads(second.read_text(encoding="utf-8"))
    assert a["animation"] == b["animation"]
    assert other.scene.animation.layers[1].track(kinds.jaw_channel(bone)) is not None
    other.shutdown()


# -- video sync (§5.8) -----------------------------------------------------------------------------------------------


def _backend():
    return FakeBackend.instances[-1]


def test_the_video_drives_the_timeline_while_synced(app):
    run(app, "import")
    capture = app._capture
    assert capture.sync_refusal() is None
    backend = _backend()
    assert app.play_animation()  # synced: the video plays, the timeline follows
    assert not backend.paused and app.animation_playing and not app._animation.playing
    backend.time_pos = 10 / 30.0
    _ticks(app, 1)
    assert app.animation_frame == 11  # video frame 10 = animation frame 11 (equal rates, start 1)
    assert app.pause_animation()
    assert backend.paused and not app.animation_playing


def test_timeline_scrub_and_step_seek_the_video(app):
    run(app, "import")
    backend = _backend()
    _ticks(app, 1)
    app.set_animation_frame(21)
    _ticks(app, 1)
    assert backend.seeks()[-1] == pytest.approx(20 / 30.0, abs=1e-6)  # the coalesced scrub seek
    backend.settle()
    _ticks(app, 1)
    assert app.animation_frame == 21  # no feedback jump
    assert app.step_animation(1)
    assert backend.seeks()[-1] == pytest.approx(21 / 30.0, abs=1e-6)
    backend.settle()
    _ticks(app, 2)
    assert app.animation_frame == 22


def test_a_paused_video_stepped_on_its_lane_moves_the_timeline(app):
    run(app, "import")
    backend = _backend()
    _ticks(app, 1)
    assert app.seek_likeness_video_frame(30)
    backend.settle()
    _ticks(app, 2)
    assert app.animation_frame == 31


def test_at_the_range_end_the_video_pauses_or_loops(app):
    run(app, "import")
    end = app.animation_settings().end
    backend = _backend()
    assert app.play_animation()
    backend.time_pos = (end + 3) / 30.0
    _ticks(app, 1)
    assert backend.paused and app.animation_frame == end and not app.animation_playing
    assert app.set_animation_settings(loop=True)
    assert app.play_animation()
    backend.settle()  # the seek to the timeline's frame arrived
    _ticks(app, 1)
    backend.time_pos = (end + 3) / 30.0
    _ticks(app, 1)
    assert backend.seeks()[-1] == pytest.approx(0.0) and app.animation_frame == 1 and app.animation_playing


def test_sync_off_or_a_removed_video_leaves_the_timeline_its_own_clock(app):
    run(app, "import")
    backend = _backend()
    assert app.play_animation()
    backend.time_pos = 5 / 30.0
    _ticks(app, 1)
    assert app.animation_frame == 6
    assert app.remove_likeness_video()
    _ticks(app, 1)
    assert app._animation.playing and app.animation_frame == 6  # no jump, the own clock goes on
    assert not app._capture.driving
    app.pause_animation()
    assert app.capture_action("sync", False)
    assert app._capture.sync_refusal() == "aus"


def test_without_looking_through_the_video_camera_the_timeline_plays_alone(app):
    run(app, "import")
    assert app.leave_camera_view() or True
    backend = _backend()
    _ticks(app, 1)
    assert app.play_animation()
    assert backend.paused and app._animation.playing


def test_another_take_loaded_breaks_the_sync(app, takes):
    run(app, "import")
    assert app._capture.sync_refusal() is None
    assert app.load_face_mesh(takes["b"])
    assert "keiner Aufnahme-Ebene" in app._capture.sync_refusal()


def test_a_changed_scene_rate_is_named_on_the_capture_row(app):
    """§5.4: the samples stay on the frames of the import rate; the panel says so once the scene runs at another one."""
    from gui import capture_model as cm

    run(app, "import")
    capture = app.scene.animation.layers[0]
    row = next(r for r in cm.state(app).layers if r.id == capture.id)
    assert row.fps_note is None
    imported = csrc.of(capture).fps
    assert app.set_animation_settings(fps=imported * 2)
    row = next(r for r in cm.state(app).layers if r.id == capture.id)
    assert row.fps_note is not None and "Bildrate" in row.fps_note
    assert app.key_press(CTRL_Z)
    row = next(r for r in cm.state(app).layers if r.id == capture.id)
    assert row.fps_note is None


# -- AD-046 §16: the track list deletes on every layer --------------------------------------------------------------------


def _rows(app, layer_id):
    return [row for row in app.stored_animation_tracks() if row.layer_id == layer_id]


def test_the_track_list_deletes_on_every_layer_in_one_step(app):
    bone = app.scene.rig.jaw_controls[0].bone
    assert app.key_jaw_open(bone)  # a base key, before any layer exists
    run(app, "import")
    capture, hand = app.scene.animation.layers
    assert app.set_jaw_value(bone, 60) and app.key_jaw_open(bone)
    app.set_animation_frame(8)
    assert app.set_jaw_value(bone, 30) and app.key_jaw_open(bone)
    assert [row.layer_id for row in app.stored_animation_tracks()][0] == hand.id  # the top layer first, the base last
    assert app.stored_animation_tracks()[-1].layer_id == 0
    # one key, on a frame that is not the current one
    steps = len(app.history)
    assert app.delete_stored_tracks(_rows(app, hand.id), 1)
    assert len(app.history) == steps + 1 and _rows(app, hand.id)[0].frames == (8,)
    assert not app.delete_stored_tracks(_rows(app, hand.id), 1) and "kein Key" in app.status_message
    # the base's track goes although the diamond keys the hand layer; the other layers stay
    layers = app.scene.animation.layers
    assert app.delete_stored_tracks(_rows(app, 0))
    assert app.scene.animation.tracks == () and app.scene.animation.layers == layers
    # one capture curve
    jaw = next(row for row in _rows(app, capture.id) if row.track.channel.kind == "jaw.open")
    assert jaw.frames == ()
    assert app.delete_stored_tracks([jaw])
    left = app.scene.animation.layer(capture.id)
    assert left.samples == tuple(s for s in capture.samples if s.channel.kind != "jaw.open")
    assert not app.delete_stored_tracks([jaw])  # a stale row hits nothing
    # all of them: an empty capture layer would take keys, so it goes too - in one step
    steps = len(app.history)
    assert app.delete_stored_tracks(_rows(app, capture.id))
    assert app.scene.animation.layer(capture.id) is None and len(app.history) == steps + 1
    for _ in range(4):
        assert app.key_press(CTRL_Z)
    assert app.scene.animation.layer(capture.id).samples == capture.samples
    assert _rows(app, hand.id)[0].frames == (1, 8) and len(app.scene.animation.tracks) == 1
