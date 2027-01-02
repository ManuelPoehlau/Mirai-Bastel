"""The live performer on Gollum (AD-053 §24, trial): `capture.live` against the import of the same take, and
`controllers.live_face` through the `Application` with real packets over the loopback - nothing stored, everything put
back, ends by itself. Synthetic performer data only (`tests.performer_support`)."""

from __future__ import annotations

import math
import socket
import time

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401
from core.ids import LayerId
from mirai.animation import channels as kinds
from mirai.capture import live, live_link
from tests.test_capture_room import (SCENE, head_of, make_app, run, takes)  # noqa: F401  (takes: fixture)

pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum Head_09 scene is not in this checkout")


def packet(asset, i, number=None, t_ms=None, **eyes) -> live_link.Packet:
    e = dict(gaze_x=0.0, gaze_y=0.0, L_closure=0.1, R_closure=0.1, L_raw_open=0.3, R_raw_open=0.3, eye_width_px=30.0,
             bs_gaze_y=0.0)
    e.update(eyes)
    now = time.perf_counter()
    return live_link.Packet(i if number is None else number, bool(asset.face[i]), tuple(asset.resolution),
                            float(asset.t_ms[i]) if t_ms is None else t_ms, now - 0.05, now - 0.01, e,
                            np.asarray(asset.matrix[i], dtype=np.float64), np.asarray(asset.points[i], dtype=np.float64))


def raw(p) -> bytes:
    body = np.concatenate([[p.eyes[k] for k in live_link.EYES], p.matrix.ravel(), p.points.ravel()])
    return live_link.HEADER.pack(live_link.MAGIC, p.number, int(p.face), *p.resolution, p.t_ms, p.arrived_s,
                                 p.sent_s) + body.astype("<f4").tobytes()


@pytest.fixture
def app(takes, monkeypatch, tmp_path):  # noqa: F811
    app = make_app(takes, monkeypatch, tmp_path)
    app.live_face.port = 0
    app.live_face.host.bindings = app._capture.host.bindings
    yield app
    app.shutdown()


@pytest.fixture
def asset(takes):  # noqa: F811
    from mirai.media.face_mesh import load_face_mesh

    return load_face_mesh(takes["a"])


def send(app, *packets) -> None:
    out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    for p in packets:
        out.sendto(raw(p), ("127.0.0.1", app.live_face.receiver.port))
    out.close()
    app.update_viewport(0.0)


def controls(app) -> tuple:
    bone = app.scene.rig.jaw_controls[0].bone
    return (app.jaw_value(bone), str(app._skeleton.lid_values), app.head_values, app.display.eye_gaze,
            dict(app.morph.provider.weights.get(head_of(app).id, {})))


# -- the values ------------------------------------------------------------------------------------------------------


def test_expressions_and_jaw_equal_the_import_of_the_same_take(app, asset):
    app.performer.smooth = False  # the offline filter knows the future, the synthetic holds last only 3 frames
    run(app, "import")
    samples = {s.channel: s for s in app.scene.animation.layers[0].samples}
    face = app.live_face
    face._look_up()
    solve = live.LiveSolve(face.solve.profile, face.solve.solver.names, app.performer.settings(), live.OFF)
    bone = app.scene.rig.jaw_controls[0].bone
    shown = [v for v in (solve.values(packet(asset, i), face._who) for i in range(asset.frames)) if v]
    for channel, limit in ((kinds.morph_channel(head_of(app).id, 9), 6.0), (kinds.jaw_channel(bone), 6.0)):
        want = np.array(samples[channel].values)
        got = np.array([v[channel] for v in shown])[: len(want)]
        assert np.abs(got - want[: len(got)]).max() < limit, channel
    assert max(v[kinds.morph_channel(head_of(app).id, 9)] for v in shown) > 60.0


def neutral_solve(app, asset, level=live.OFF, **eyes):
    face = app.live_face
    face._look_up()
    solve = live.LiveSolve(face.solve.profile, face.solve.solver.names, app.performer.settings(), level)
    for i in range(40):
        solve.values(packet(asset, 0, i, 33.0 * i, **eyes), face._who)
    assert not solve.asking
    return solve, face._who


def test_the_neutral_second_is_gaze_straight_ahead_and_lids_at_rest(app, asset):
    solve, who = neutral_solve(app, asset, gaze_x=0.2, gaze_y=-0.1, L_raw_open=0.25, R_raw_open=0.25)
    values = solve.values(packet(asset, 0, 41, 1400.0, gaze_x=0.2, gaze_y=-0.1, L_raw_open=0.25, R_raw_open=0.25), who)
    yaw, pitch = kinds.gaze_channels()
    assert values[yaw] == pytest.approx(0.0, abs=1e-6) and values[pitch] == pytest.approx(0.0, abs=1e-6)
    lids = [v for c, v in values.items() if c.kind == kinds.LID]
    assert len(lids) == 2 and max(map(abs, lids)) < 1.0
    values = solve.values(packet(asset, 0, 42, 1433.0, gaze_x=0.5, gaze_y=-0.1, L_raw_open=0.01, R_raw_open=0.25), who)
    lids = sorted(v for c, v in values.items() if c.kind == kinds.LID)
    assert lids[1] > 80.0 and lids[0] < 20.0  # one eye shut


def test_a_blink_keeps_the_look_from_before_it(app, asset):
    solve, who = neutral_solve(app, asset)
    yaw, pitch = kinds.gaze_channels()
    for i in range(41, 46):
        before = solve.values(packet(asset, 0, i, 33.0 * i, gaze_x=0.3), who)
    shut = solve.values(packet(asset, 0, 46, 33.0 * 46, gaze_x=-0.9, gaze_y=0.9, L_closure=1.0, R_closure=1.0), who)
    assert shut[yaw] == pytest.approx(before[yaw]) and shut[pitch] == pytest.approx(before[pitch])
    assert before[yaw] != 0.0


def test_no_face_gives_no_values(app, asset):
    solve, who = neutral_solve(app, asset)
    p = packet(asset, 0)
    assert solve.values(live_link.Packet(1, False, p.resolution, 0.0, 0.0, 0.0, p.eyes, p.matrix, p.points), who) == {}


def test_smoothing_calms_noise_and_keeps_a_still_value():
    rng = np.random.default_rng(3)
    noisy = 10.0 + rng.normal(scale=0.5, size=(200, 1, 1))
    spread = {}
    for level in (live.LIGHT, live.STRONG):
        f = live.OneEuro(*live.LEVELS[level][1])
        out = np.array([f(x, i / 30.0)[0, 0] for i, x in enumerate(noisy)])[60:]
        spread[level] = out.std()
        assert out.mean() == pytest.approx(10.0, abs=0.2)
    assert spread[live.STRONG] < spread[live.LIGHT] < noisy[60:].std()


def test_a_frame_is_at_most_two_pose_updates_and_reads_no_target_twice(app, asset, monkeypatch):
    """Head, jaw and lids together, then the gaze (it reads the turned head); a target that comes and goes keeps its
    offsets while live, and only then."""
    from mirai.morph_mix import MixSurface

    face = app.live_face
    assert face.start()
    at = strongest(app, asset)
    send(app, packet(asset, at, 1))
    loads, poses = [], []
    load, provider = MixSurface._load, app._skeleton.services.skin.provider
    set_pose = provider.set_pose
    monkeypatch.setattr(MixSurface, "_load", lambda self, lid: loads.append(lid) or load(self, lid))
    monkeypatch.setattr(provider, "set_pose", lambda pose: poses.append(1) or set_pose(pose))
    for n, i in enumerate((0, at, 0, at), start=2):
        poses.append(0)
        send(app, packet(asset, i, n, L_closure=0.2 + 0.1 * n, R_closure=0.9 - 0.1 * n))
        assert poses[::-1].index(0) <= 2
    assert sum(poses) > 0 and loads == []
    surface = app.morph.provider._surfaces[head_of(app).id]
    send(app, packet(asset, 0, 9))
    assert LayerId(9) in surface._offsets and LayerId(9) not in surface.weights
    face.stop()
    app.update_viewport(0.0)
    assert set(surface._offsets) <= set(surface.weights) or head_of(app).id not in app.morph.provider._surfaces


# -- through the app ---------------------------------------------------------------------------------------------------


def strongest(app, asset) -> int:
    """The take's frame with the most of the bound expression."""
    face = app.live_face
    solve = live.LiveSolve(face.solve.profile, face.solve.solver.names, app.performer.settings(), live.OFF)
    channel = kinds.morph_channel(head_of(app).id, 9)
    return int(np.argmax([solve.values(packet(asset, i), face._who)[channel] for i in range(asset.frames)]))


def test_live_moves_gollum_stores_nothing_and_puts_everything_back(app, asset):
    bone = app.scene.rig.jaw_controls[0].bone
    assert app.set_jaw_value(bone, 30)
    before, steps, animation = controls(app), len(app.history), app.scene.animation
    face = app.live_face
    face.level = live.OFF
    assert face.start(), app.status_message
    at = strongest(app, asset)
    send(app, packet(asset, 0, 1), packet(asset, 1, 2), packet(asset, at, 3))
    weights = app.morph.provider.weights[head_of(app).id]
    assert weights.get(9, 0) > 60 and controls(app) != before
    assert face.dropped == 0 and face.packet.number == 3  # the first tick knows no earlier number
    send(app, packet(asset, 0, 4), packet(asset, 0, 6))
    assert face.dropped == 2
    assert len(app.history) == steps and app.scene.animation is animation
    assert face.stop()
    app.update_viewport(0.0)
    assert controls(app) == before and len(app.history) == steps and app.scene.animation is animation
    assert not app._animation.held and app._animation.live_before is None


def test_a_picture_without_a_face_holds_the_pose(app, asset):
    face = app.live_face
    assert face.start()
    at = strongest(app, asset)
    send(app, packet(asset, at, 1))
    shown = controls(app)
    p = packet(asset, 0, 2)
    send(app, live_link.Packet(2, False, p.resolution, 99.0, p.arrived_s, p.sent_s, p.eyes, p.matrix, p.points))
    assert controls(app) == shown and face.on and not face.packet.face


def test_live_ends_when_the_timeline_plays_and_an_imported_capture_wins_again(app, asset):
    run(app, "import")
    app.set_animation_frame(5)
    before = controls(app)
    face = app.live_face
    assert face.start()
    send(app, packet(asset, strongest(app, asset), 1))
    assert controls(app) != before
    face.stop()
    assert controls(app) == before
    assert face.start() and app.toggle_animation_play()
    app.update_viewport(0.0)
    assert not face.on and app.animation_playing


def test_saving_and_a_new_scene_end_it(app, asset, tmp_path):
    face, before = app.live_face, controls(app)
    assert face.start()
    send(app, packet(asset, strongest(app, asset), 1))
    assert controls(app) != before
    assert app.save_scene_file(tmp_path / "live.mirai.json"), app.status_message
    assert not face.on and controls(app) == before
    assert face.start()
    app.load_scene("file", scene_path=str(SCENE))
    assert not face.on and app._animation.live_before is None


def test_without_a_profile_it_says_why_and_stays_off():
    from mirai.application import Application

    app = Application()
    app.init_scene("cube")
    assert not app.live_face.start() and app.status_message.startswith("Live: ")
    app.shutdown()


def test_a_used_port_is_named(app):
    other = live_link.Receiver(0)
    app.live_face.port = other.port
    assert not app.live_face.start() and "belegt" in app.status_message
    other.close()


def test_the_report_holds_numbers_and_no_geometry(app, asset, tmp_path):
    face = app.live_face
    assert face.start() and face.write_report(tmp_path) is None
    for i in range(1, 8):
        send(app, packet(asset, 0, i))
    path = face.write_report(tmp_path)
    text = path.read_text(encoding="utf-8")
    assert "Gezeigt: 6 Ergebnisse" in text and "Bild im PC bis auf dem Bildschirm" in text and len(text) < 2000
    assert math.isfinite(face.numbers()["age"][0])
