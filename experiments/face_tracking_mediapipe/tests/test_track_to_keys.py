"""track_to_keys.py (Praxistest 1 + the combined Praxistest's morph mapping): sampling by real time, the blink hold,
key reduction, and a written scene that Mirai's loader accepts (on the repository's Gollum rig scene, gaze only - it
has no lid controls). No MediaPipe."""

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


def _jaw_track(tmp_path):
    """2 s: mouth closed, a wide opening 0.5-1.0 s (jaw ratio 1.30 -> 1.70, lips 0 -> 0.5), closed again; one
    frame without a face in the middle of the opening."""
    rows, t = [], 0.0
    while t < 2000:
        w = max(0.0, math.sin((t - 500) / 500 * math.pi)) if 500 <= t <= 1000 else 0.0
        r = {c: "" for c in export.COLUMNS}
        face = 0 if 740 <= t <= 760 else 1
        r.update(t_ms=f"{t:.3f}", frame=len(rows), face=face, gaze_valid=1, gaze_x="0", gaze_y="0",
                 L_closure="0.02", R_closure="0.02")
        if face:
            r.update(jaw_open=f"{0.05 + 0.55 * w:.4f}", jaw_lm=f"{1.30 + 0.40 * w:.4f}", lips_lm=f"{0.5 * w:.4f}")
        rows.append(r)
        t += 33.3
    base = str(tmp_path / "jaw")
    with open(base + ".csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=export.COLUMNS)
        wr.writeheader()
        wr.writerows(rows)
    with open(base + ".meta.json", "w", encoding="utf-8") as fh:
        json.dump({"schema": export.SCHEMA, "source": "test"}, fh)
    return base + ".csv"


def _scene_with_jaw(tmp_path):
    from core.serialization import ANIMATION_FORMAT_VERSION
    with open(SCENE, encoding="utf-8") as fh:
        data = json.load(fh)
    kiefer = next(b["id"] for b in data["rig"]["bones"] if b["name"] == "Kiefer")
    c, s = math.cos(math.radians(20)), math.sin(math.radians(20))
    data["rig"]["jaw_controls"] = [{"bone": kiefer, "open_rotation": [[1, 0, 0], [0, c, -s], [0, s, c]], "curve": 0.0}]
    data["version"] = max(int(data["version"]), ANIMATION_FORMAT_VERSION)
    path = str(tmp_path / "jaw_scene.mirai.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    return path, kiefer


@pytest.mark.skipif(not os.path.exists(SCENE), reason="the Gollum rigging scene is not in this checkout")
@pytest.mark.parametrize("source", ["blendshape", "chin", "lips"])
def test_jaw_keys(tmp_path, source):
    from core.serialization import scene_from_dict
    scene, kiefer = _scene_with_jaw(tmp_path)
    out = str(tmp_path / f"out_{source}.mirai.json")
    assert ttk.main([scene, _jaw_track(tmp_path), "--out", out, "--jaw", source, "--every-frame"]) == 0
    with open(out, encoding="utf-8") as fh:
        anim = scene_from_dict(json.load(fh)).animation
    jaw = [t for t in anim.tracks if t.channel.kind == "jaw.open"]
    assert len(jaw) == 1 and jaw[0].channel.ref == (kiefer,)
    v = {k.frame: k.value for k in jaw[0].keys}
    assert v[1] == 0 and v[60] == 0                       # closed before and after
    assert max(v.values()) >= 95                          # the wide opening reaches (about) 100 %
    assert all(0 <= x <= 100 and x == int(x) for x in v.values())
    peak = max(v, key=v.get)
    assert 20 <= peak <= 26                               # 0.75 s at 30 fps from frame 1 (+ the no-face hold)


@pytest.mark.skipif(not os.path.exists(SCENE), reason="the Gollum rigging scene is not in this checkout")
def test_jaw_off_and_missing(tmp_path, capsys):
    from core.serialization import scene_from_dict
    scene, _ = _scene_with_jaw(tmp_path)
    out = str(tmp_path / "off.mirai.json")
    assert ttk.main([scene, _jaw_track(tmp_path), "--out", out, "--jaw", "off"]) == 0
    with open(out, encoding="utf-8") as fh:
        assert not [t for t in scene_from_dict(json.load(fh)).animation.tracks if t.channel.kind == "jaw.open"]
    # an older CSV without the landmark columns: a message, no jaw keys, the rest still written
    assert ttk.main([scene, _track(tmp_path), "--out", out, "--jaw", "chin"]) == 0
    assert "keine Werte in 'jaw_lm'" in capsys.readouterr().out
    # the repository scene has no jaw control
    assert ttk.main([SCENE, _jaw_track(tmp_path), "--out", out]) == 0
    assert "Kein Kiefer-Regler" in capsys.readouterr().out


# -- morph mapping (combined Praxistest, report §11.3) ---------------------------------------------------------------


def _gollum_targets(path=SCENE):
    """-> (object id, {target name: layer id}) of the repository scene's head object."""
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    obj = next(o for o in data["objects"] if o["name"] == "Gollum")
    targets = {p["name"]: p["id"] for p in obj["mesh"]["point_layers"] if p["kind"] == "vector"}
    return obj["id"], targets


def _morph_track(tmp_path, column="L_squint"):
    """2 s: ``column`` ramps 0 -> 0.8 -> 0, with a no-face gap mid-ramp (held)."""
    rows, t = [], 0.0
    while t < 2000:
        w = max(0.0, math.sin(t / 2000 * math.pi))
        face = 0 if 900 <= t <= 1000 else 1
        r = {c: "" for c in export.COLUMNS}
        r.update(t_ms=f"{t:.3f}", frame=len(rows), face=face, gaze_valid=0, gaze_x="0", gaze_y="0",
                 L_closure="0.02", R_closure="0.02")
        if face:
            r[column] = f"{0.8 * w:.4f}"
        rows.append(r)
        t += 33.3
    base = str(tmp_path / "morph")
    with open(base + ".csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=export.COLUMNS)
        wr.writeheader()
        wr.writerows(rows)
    with open(base + ".meta.json", "w", encoding="utf-8") as fh:
        json.dump({"schema": export.SCHEMA, "source": "test"}, fh)
    return base + ".csv"


def _write_map(tmp_path, entries, name="map.json"):
    path = str(tmp_path / name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(entries, fh)
    return path


@pytest.mark.skipif(not os.path.exists(SCENE), reason="the Gollum rigging scene is not in this checkout")
def test_load_morph_map_list_and_entries_form(tmp_path):
    a = ttk.load_morph_map(_write_map(tmp_path, [{"column": "L_squint", "target": "Smile", "gain": 50}]))
    assert a == [{"column": "L_squint", "target": "Smile", "object": None, "gain": 50.0, "offset": 0.0}]
    b = ttk.load_morph_map(_write_map(tmp_path, {"_hinweis": "comment", "entries": [
        {"column": "R_wide", "target": "Brows_Up", "object": "Gollum", "offset": 5}]}, name="map2.json"))
    assert b == [{"column": "R_wide", "target": "Brows_Up", "object": "Gollum", "gain": 100.0, "offset": 5.0}]
    with pytest.raises(SystemExit):
        ttk.load_morph_map(_write_map(tmp_path, [{"column": "L_squint"}], name="bad.json"))


@pytest.mark.skipif(not os.path.exists(SCENE), reason="the Gollum rigging scene is not in this checkout")
def test_resolve_morph_entries_skips_missing_target(capsys):
    from core.serialization import scene_from_dict
    with open(SCENE, encoding="utf-8") as fh:
        scene = scene_from_dict(json.load(fh))
    out = ttk.resolve_morph_entries(scene, [{"column": "L_squint", "target": "Keinsoeintarget", "object": None,
                                              "gain": 100.0, "offset": 0.0}])
    assert out == []
    assert "übersprungen" in capsys.readouterr().out


@pytest.mark.skipif(not os.path.exists(SCENE), reason="the Gollum rigging scene is not in this checkout")
def test_resolve_morph_entries_ambiguous_needs_object(tmp_path):
    from core.serialization import ANIMATION_FORMAT_VERSION, scene_from_dict
    with open(SCENE, encoding="utf-8") as fh:
        data = json.load(fh)
    tooth = next(o for o in data["objects"] if o["name"] == "tooth")
    tooth["mesh"]["point_layers"] = [{"id": 1, "name": "Smile", "kind": "vector", "new_point": "interpolate",
                                      "values": {}}]
    data["version"] = max(int(data["version"]), ANIMATION_FORMAT_VERSION)
    scene = scene_from_dict(data)
    entries = [{"column": "L_squint", "target": "Smile", "object": None, "gain": 100.0, "offset": 0.0}]
    with pytest.raises(SystemExit):
        ttk.resolve_morph_entries(scene, entries)
    # naming the object resolves it
    resolved = ttk.resolve_morph_entries(scene, [dict(entries[0], object="Gollum")])
    assert len(resolved) == 1 and resolved[0]["object_name"] == "Gollum"


@pytest.mark.skipif(not os.path.exists(SCENE), reason="the Gollum rigging scene is not in this checkout")
def test_morph_keys_written_with_gain_and_summary(tmp_path, capsys):
    from core.serialization import scene_from_dict
    oid, targets = _gollum_targets()
    out = str(tmp_path / "morph_out.mirai.json")
    mapping = _write_map(tmp_path, [{"column": "L_squint", "target": "Smile", "gain": 50}])
    assert ttk.main([SCENE, _morph_track(tmp_path), "--out", out, "--every-frame", "--morph-map", mapping]) == 0
    assert "Morph 'Smile'" in capsys.readouterr().out
    anim = scene_from_dict(json.load(open(out, encoding="utf-8"))).animation
    morph = [t for t in anim.tracks if t.channel.kind == "morph"]
    assert len(morph) == 1
    assert morph[0].channel.ref == (targets["Smile"],) and int(morph[0].channel.object) == oid
    v = {k.frame: k.value for k in morph[0].keys}
    assert v[1] == 0  # ramp starts at 0
    assert max(v.values()) == pytest.approx(40.0, abs=2.0)  # 0.8 * gain 50 = 40 %
    assert all(0 <= x <= 200 and x == int(x) for x in v.values())


@pytest.mark.skipif(not os.path.exists(SCENE), reason="the Gollum rigging scene is not in this checkout")
def test_morph_keys_from_full_arkit_blendshape_column(tmp_path):
    """The full 52-blendshape set (export.ARKIT_BLENDSHAPES, subject-relative) works as a mapping column too, not
    just the viewer-relative L_/R_ columns."""
    from core.serialization import scene_from_dict
    assert "browInnerUp" in export.ARKIT_BLENDSHAPES
    oid, targets = _gollum_targets()
    out = str(tmp_path / "morph_arkit.mirai.json")
    mapping = _write_map(tmp_path, [{"column": "browInnerUp", "target": "Brows_Up", "gain": 100}])
    assert ttk.main([SCENE, _morph_track(tmp_path, column="browInnerUp"), "--out", out, "--every-frame",
                     "--morph-map", mapping]) == 0
    anim = scene_from_dict(json.load(open(out, encoding="utf-8"))).animation
    morph = next(t for t in anim.tracks if t.channel.kind == "morph")
    assert morph.channel.ref == (targets["Brows_Up"],) and int(morph.channel.object) == oid
    assert max(k.value for k in morph.keys) == pytest.approx(80.0, abs=2.0)  # 0.8 * gain 100


@pytest.mark.skipif(not os.path.exists(SCENE), reason="the Gollum rigging scene is not in this checkout")
def test_morph_unmapped_target_untouched(tmp_path):
    from core.serialization import ANIMATION_FORMAT_VERSION, scene_from_dict
    oid, targets = _gollum_targets()
    with open(SCENE, encoding="utf-8") as fh:
        data = json.load(fh)
    data["animation"] = {"fps": 24.0, "start": 1, "end": 48, "loop": False, "tracks": [
        {"kind": "morph", "ref": [targets["Angry"]], "object": oid, "keys": [[1, 37.0, "linear"]]}]}
    data["version"] = max(int(data["version"]), ANIMATION_FORMAT_VERSION)
    scene_path = str(tmp_path / "scene_with_angry.mirai.json")
    with open(scene_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    out = str(tmp_path / "out.mirai.json")
    mapping = _write_map(tmp_path, [{"column": "L_squint", "target": "Smile"}])
    assert ttk.main([scene_path, _morph_track(tmp_path), "--out", out, "--morph-map", mapping]) == 0
    anim = scene_from_dict(json.load(open(out, encoding="utf-8"))).animation
    angry = next(t for t in anim.tracks if t.channel.kind == "morph" and t.channel.ref == (targets["Angry"],))
    assert [k.value for k in angry.keys] == [37.0]  # unchanged
    assert any(t.channel.kind == "morph" and t.channel.ref == (targets["Smile"],) for t in anim.tracks)


@pytest.mark.skipif(not os.path.exists(SCENE), reason="the Gollum rigging scene is not in this checkout")
def test_morph_variants_off_on_gain_1_5(tmp_path):
    from core.serialization import scene_from_dict
    _, targets = _gollum_targets()
    out = str(tmp_path / "variant.mirai.json")
    mapping = _write_map(tmp_path, [{"column": "L_squint", "target": "Smile", "gain": 50}])
    assert ttk.main([SCENE, _morph_track(tmp_path), "--out", out, "--every-frame",
                     "--morph-map", mapping, "--morph-variants"]) == 0
    def morph_track(path):
        anim = scene_from_dict(json.load(open(path, encoding="utf-8"))).animation
        return next((t for t in anim.tracks if t.channel.kind == "morph"), None)

    off = morph_track(str(tmp_path / "variant_off.mirai.json"))
    on = morph_track(str(tmp_path / "variant_on.mirai.json"))
    x1_5 = morph_track(str(tmp_path / "variant_x1.5.mirai.json"))
    assert off is None  # no morph keys at all
    assert on is not None and x1_5 is not None
    on_max = max(k.value for k in on.keys)
    x1_5_max = max(k.value for k in x1_5.keys)
    assert x1_5_max == pytest.approx(1.5 * on_max, rel=0.05)


def test_morph_variants_needs_morph_map():
    with pytest.raises(SystemExit):
        ttk.main([SCENE, os.path.join(HERE, "recordings", "session.csv"), "--morph-variants"])
