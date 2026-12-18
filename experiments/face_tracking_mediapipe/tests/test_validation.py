"""Phase 4 validation tools without MediaPipe: flash latency, frame grabber, oriented sizes, eye-test metrics
(response to the jumping target, repeatability, per-eye signs, lid coupling). pytest ... -q; needs OpenCV."""

import os
import sys
import time

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("cv2")

import common  # noqa: E402
import gaze  # noqa: E402
import phone_source as ps  # noqa: E402
import eye_test  # noqa: E402


def test_oriented_keeps_portrait():
    assert common.oriented((480, 360), (640, 480, 3)) == (360, 480)
    assert common.oriented((480, 360), (480, 640, 3)) == (480, 360)
    assert common.oriented((640, 480), (640, 480, 3)) == (480, 640)


def test_flash_delays_finds_the_step():
    # 30 fps frames, screen toggles at 1.0 / 2.2 / 3.3 s, camera shows it 120 ms later
    toggles = [(1.0, 1), (2.2, 0), (3.3, 1)]
    frames = []
    for i in range(150):
        t = i / 30.0
        level = 0
        for tt, lv in toggles:
            if t >= tt + 0.12:
                level = lv
        frames.append((t, t * 1000.0 - 5.0, 20.0 + 150.0 * level))
    r = ps.flash_delays(frames, toggles)
    assert len(r["delays_ms"]) == 3 and r["skipped"] == 0
    for d in r["delays_ms"]:
        assert 120.0 <= d < 120.0 + 34.0  # the next frame after the change
    assert r["clock_offset_ms"] == pytest.approx(-5.0)


def test_flash_delays_skips_flat_light():
    frames = [(i / 30.0, None, 50.0) for i in range(90)]
    r = ps.flash_delays(frames, [(1.0, 1)])
    assert r["delays_ms"] == [] and r["skipped"] == 1


def test_frame_grabber_keeps_newest_and_counts_unused():
    n = {"i": 0}
    seen = []

    def read():
        n["i"] += 1
        if n["i"] > 20:
            return None, dict(end=True)
        time.sleep(0.002)
        return np.full((2, 2, 3), n["i"], np.uint8), dict(seq=n["i"])

    g = common.FrameGrabber(read, lambda f, info: seen.append(info["seq"])).start()
    time.sleep(0.2)
    frame, info, k = g.newest(0, timeout=1.0)
    assert info["seq"] == 20 and k == 20 and "recv" in info
    assert seen == list(range(1, 21))  # every frame went to the recorder
    assert g.unused == 19
    assert g.newest(k, timeout=0.05)[0] is None
    g.stop()


def test_phone_cap_counts_drops():
    import benchmark

    class Src:
        skipped, waiting, fps, last_age_ms = 0, False, 30.0, 0.7

        def __init__(self):
            self.k = 0

        def read(self):
            self.k += 1
            self.skipped += 1  # each pull skipped one phone frame
            return np.zeros((640, 480, 3), np.uint8), self.k * 33.0, 0.0

    s = Src()
    cap = benchmark.PhoneCap(s)
    for _ in range(3):
        ok, f = cap.read()
        assert ok and f.shape == (640, 480, 3)
    assert cap.skipped == 3 and cap.ages == [0.7] * 3


def test_saccade_delay():
    # gaze jumps 250 ms after each target jump, frames every 33 ms
    events = [(1.0, 1), (2.5, -1), (3.8, 1)]
    rows = []
    for i in range(160):
        t = i / 30.0
        x = 0.0
        for te, side in events:
            if t >= te + 0.25:
                x = 0.8 * side
        rows.append(dict(t=t, gaze_x=x))
    js = eye_test.saccade_delays(rows, events)
    assert len(js) == 3
    for j in js:
        assert 250.0 <= j["delay_ms"] < 250.0 + 34.0


def _frame(t, side_l, side_r, height=0.0, openness=0.3, blink_l=0.0, blink_r=0.0, yaw=0.0):
    raw = {"L": dict(side=side_l, height=height, openness=openness, width_px=30.0, iris_px=8.0),
           "R": dict(side=side_r, height=height, openness=openness, width_px=30.0, iris_px=8.0)}
    bs = {k: 0.0 for k in gaze.EYE_BLENDSHAPES}
    # subject convention: viewer-left eye "L" = eyeBlinkRight
    bs["eyeBlinkRight"], bs["eyeBlinkLeft"] = blink_l, blink_r
    return dict(t=t, face=True, raw=raw, bs=bs, head=dict(yaw=yaw, pitch=0.0, roll=0.0))


def _protocol(rng):
    """Synthetic raw frames per step: own left look = viewer-right eye R to its temple (+), L to its nose (-)."""
    spec = {"center": (0, 0, 0), "left": (-0.05, 0.05, 0), "right": (0.05, -0.05, 0), "up": (0, 0, 0.02),
            "down": (0, 0, -0.02), "nose": (-0.03, -0.03, 0), "center2": (0, 0, 0), "left#2": (-0.049, 0.05, 0),
            "right#2": (0.05, -0.05, 0), "up#2": (0, 0, 0.02), "down#2": (0, 0, -0.02), "nose#2": (-0.03, -0.03, 0)}
    data = {}
    for k, (sl, sr, h) in spec.items():
        data[k] = [_frame(i / 30, sl + rng.normal(0, 0.002), sr + rng.normal(0, 0.002), h + rng.normal(0, 0.002))
                   for i in range(60)]
    # half-closed lids that also drop the iris reading a little (as real lids can)
    data["half_closed"] = [_frame(i / 30, 0, 0, -0.01, openness=0.15) for i in range(60)]
    data["wink_left"] = [_frame(i / 30, 0, 0, openness=0.3, blink_r=0.9) for i in range(60)]
    data["wink_right"] = [_frame(i / 30, 0, 0, openness=0.3, blink_l=0.9) for i in range(60)]
    return data


def test_quality_metrics_on_synthetic_protocol():
    data = _protocol(np.random.default_rng(3))
    calib = eye_test.calibrate(data)
    A = eye_test.analyse(data, calib, "subject")
    # every eye on its own separates left/right
    per_eye = {(p["a"], p["b"], p["value"]): p["d_landmarks"] for p in A["pairs"]}
    assert per_eye[("left", "right", "L_side")] > 10 and per_eye[("left", "right", "R_side")] > 10
    # expected signs, both eyes nasal in the nose step
    assert A["sides"]["left"]["landmarks"]["ok"] and A["sides"]["right"]["landmarks"]["ok"]
    assert A["sides"]["nose"]["landmarks"]["ok"]
    # repeat almost identical
    assert A["repeat"]["left"]["landmarks"]["pct_of_half_range"] < 10
    # half closed lids: half of the down look's gaze_y (-0.01 of -0.02)
    assert A["lid_vs_vertical"]["fake_down_ratio:landmarks"] == pytest.approx(0.5, abs=0.15)
    # winks: blendshapes see one eye only
    assert A["wink_independence"]["wink_left"]["blendshapes"]["crosstalk"] == pytest.approx(0.0, abs=0.01)
    assert eye_test.wink_verdict(A["wink"])["blendshape_left_means"] == "subject"
    # neutral: drift of center2 against center is ~0
    assert abs(A["neutral"]["center2"]["gaze_x"]["drift"]) < 0.1


def test_degrees_per_unit():
    sac = {"landmarks": dict(jumps=[dict(jump=1.6), dict(jump=-1.6)])}
    d = eye_test.degrees_per_unit(sac, dict(screen_cm=50.0, distance_cm=60.0))
    half = np.degrees(np.arctan(22.5 / 60.0))
    assert d["landmarks"] == pytest.approx(2 * half / 1.6)


def test_eye_test_instruction_view_and_wrap():
    """Self-paced protocol: the instruction is wrapped and drawn under the preview in every phase."""
    lines = eye_test.wrap("Nur die Augen: ganz nach LINKS (deine linke Seite). Kopf still.", 20)
    assert all(len(ln) <= 20 for ln in lines) and " ".join(lines).startswith("Nur die Augen")
    frame = np.zeros((1280, 720, 3), np.uint8)  # portrait phone frame
    for phase in ("wait", "prep", "rec"):
        img = eye_test.instruction_view(frame, 480 / 1280, "left", "Nur die Augen nach links.", phase, 1, 30,
                                        1.0, 3.0, True)
        assert img.shape[1] >= 900 and img.shape[0] > 480


def test_tracker_review_buffer():
    """Look-back (key B): keeps the last N seconds, freezes a snapshot, steps and seeks inside it."""
    import tracker
    r = tracker.Review(1.0)
    for i in range(40):  # 40 frames at 20/s = 2 s; only the last ~1 s stays
        r.add(i * 0.05, 1000 + i, np.full((100, 200, 3), i, np.uint8))
    assert 20 <= len(r.buf) <= 21 and r.buf[-1][1] == 1039
    assert r.toggle() and r.idx == len(r.snap) - 1
    r.add(2.0, 2000, np.zeros((100, 200, 3), np.uint8))  # tracking goes on: the snapshot does not move
    assert r.snap[-1][1] == 1039
    r.step(-3)
    assert r.snap[r.idx][1] == 1036
    r.seek(0.0)
    assert r.idx == 0
    r.seek(1.5)
    assert r.idx == len(r.snap) - 1
    img = r.view()
    assert img.shape == (100, 200, 3) and not np.shares_memory(img, r.snap[-1][2])
    assert not r.toggle() and not r.active
    off = tracker.Review(0)
    off.add(0.0, 1, np.zeros((10, 10, 3), np.uint8))
    assert not off.toggle()
