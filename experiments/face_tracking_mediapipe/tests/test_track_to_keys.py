"""track_to_keys.py (Praxistest 1): sampling by real time, the blink hold, key reduction, and a written scene that
Mirai's loader accepts (on the repository's Gollum rig scene, gaze only - it has no lid controls). No MediaPipe."""

from __future__ import annotations

import csv
import json
import math
import os
import sys

import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "src"))

import export  # noqa: E402
import track_to_keys as ttk  # noqa: E402

SCENE = os.path.join(REPO, "scenes", "Gollum_Head_09_rigging_02.mirai.json")


def test_sample_by_time_and_ends():
    t, v = [0.0, 0.033, 0.070], [0.0, 1.0, 3.0]
    assert ttk.sample(t, v, -1.0) == 0.0 and ttk.sample(t, v, 1.0) == 3.0
    assert ttk.sample(t, v, 0.0165) == pytest.approx(0.5)
    assert ttk.sample(t, v, 0.0515) == pytest.approx(2.0)  # uneven spacing: by time, not by index


def test_hold_widens_and_keeps_last_good():
    v = [0.0, 0.1, 0.2, 5.0, 5.0, 0.5, 0.6, 0.7]
    bad = [False, False, False, True, True, False, False, False]
    assert ttk.held(v, bad, 1) == [0.0, 0.1, 0.1, 0.1, 0.1, 0.1, 0.6, 0.7]
    assert ttk.held([None, None, 2.0], [False] * 3, 0) == [2.0, 2.0, 2.0]


def test_reduce_keys_error_bound():
    frames = list(range(50))
    values = [math.sin(f / 8.0) * 30 for f in frames]
    kept = ttk.reduce_keys(frames, values, 0.3)
    assert kept[0] == (0, values[0]) and kept[-1] == (49, values[-1]) and len(kept) < 40
    kf, kv = zip(*kept)
    for f, v in zip(frames, values):  # every dropped key lies within tol of the kept polyline
        i = max(i for i, x in enumerate(kf) if x <= f)
        line = kv[i] if kf[i] == f else kv[i] + (kv[i + 1] - kv[i]) * (f - kf[i]) / (kf[i + 1] - kf[i])
        assert abs(line - v) <= 0.3 + 1e-9
    assert ttk.reduce_keys([0, 1, 2], [1.0, 1.0, 1.0], 0.1) == [(0, 1.0), (2, 1.0)]


def _track(tmp_path):
    rows, t = [], 0.0
    while t < 2000:
        blink = 900 <= t <= 1000
        r = {c: "" for c in export.COLUMNS}
        r.update(t_ms=f"{t:.3f}", frame=len(rows), face=1, gaze_valid=0 if blink else 1,
                 gaze_x=f"{math.sin(t / 1000 * math.pi):.4f}", gaze_y="1.2" if blink else "0.1",
                 L_closure="0.95" if blink else "0.02", R_closure="0.95" if blink else "0.02")
        rows.append(r)
        t += 33.3 + (5 if len(rows) % 3 else -7)
    base = str(tmp_path / "track")
    with open(base + ".csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=export.COLUMNS)
        w.writeheader()
        w.writerows(rows)
    with open(base + ".meta.json", "w", encoding="utf-8") as fh:
        json.dump({"schema": export.SCHEMA, "source": "test"}, fh)
    return base + ".csv"


@pytest.mark.skipif(not os.path.exists(SCENE), reason="the Gollum rigging scene is not in this checkout")
def test_writes_a_scene_mirai_loads(tmp_path):
    from core.serialization import ANIMATION_FORMAT_VERSION, scene_from_dict
    out = str(tmp_path / "out.mirai.json")
    assert ttk.main([SCENE, _track(tmp_path), "--out", out]) == 0
    with open(out, encoding="utf-8") as fh:
        data = json.load(fh)
    assert data["version"] >= ANIMATION_FORMAT_VERSION and "view" in data
    anim = scene_from_dict(data).animation
    assert anim.fps == 30.0 and anim.start == 1 and anim.end == 60
    kinds = {(t.channel.kind, t.channel.ref) for t in anim.tracks}
    assert kinds == {("gaze", ("yaw",))}  # no --pitch, and this scene has no lid controls
    yaw = anim.tracks[0]
    assert all(k.interp == "linear" for k in yaw.keys)
    assert max(k.value for k in yaw.keys) == pytest.approx(35.0, abs=1.0)
    # the blink (0.9-1.0 s = frames 28-31 from start 1, held 2 more each side) keeps the gaze of frame 25
    out2 = str(tmp_path / "every.mirai.json")
    assert ttk.main([SCENE, _track(tmp_path), "--out", out2, "--every-frame", "--smooth", "1", "--pitch"]) == 0
    with open(out2, encoding="utf-8") as fh:
        anim = scene_from_dict(json.load(fh)).animation
    by = {t.channel.ref[0]: {k.frame: k.value for k in t.keys} for t in anim.tracks}
    assert all(by["yaw"][f] == by["yaw"][25] for f in range(26, 34)) and by["yaw"][34] != by["yaw"][25]
    assert max(by["pitch"].values()) == pytest.approx(2.0)  # the blink's gaze_y spike (1.2 = 24 deg) never shows
