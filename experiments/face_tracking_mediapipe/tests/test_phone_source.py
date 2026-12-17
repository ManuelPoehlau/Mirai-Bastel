"""phone_source.py protocol and counting against an in-process fake of FrameFeedServer (no Windows, no pipe):
pytest experiments/face_tracking_mediapipe/tests -q"""

import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import phone_source as ps  # noqa: E402


class FakeFeed:
    """Answers NEXT requests like FrameFeedServer.hpp from a list of (seq, capture_us, image or None=timeout).
    Hands out data in small pieces to exercise partial reads."""

    def __init__(self, script, stride_pad=0, piece=1000):
        self.script = list(script)
        self.stride_pad = stride_pad
        self.piece = piece
        self.out = b""
        self.requests = []

    def write(self, data):
        self.requests.append(data.decode("ascii"))
        seq, cap_us, img = self.script.pop(0)
        if img is None:
            self.out += ps.pack_header(ps.STATUS_TIMEOUT, seq)
            return len(data)
        h, w = img.shape[:2]
        stride = w * 3 + self.stride_pad
        rows = np.zeros((h, stride), np.uint8)
        rows[:, :w * 3] = img.reshape(h, w * 3)
        payload = rows.tobytes()
        self.out += ps.pack_header(ps.STATUS_FRAME, seq, cap_us, cap_us + 2500, w, h, stride, ps.FORMAT_BGR24,
                                   len(payload)) + payload
        return len(data)

    def readinto(self, view):
        n = min(len(view), self.piece, len(self.out))
        view[:n] = self.out[:n]
        self.out = self.out[n:]
        return n

    def close(self):
        pass


def img(w, h, value):
    a = np.zeros((h, w, 3), np.uint8)
    a[..., 0], a[..., 1], a[..., 2] = value, value + 1, value + 2
    a[0, 0] = (9, 8, 7)
    return a


def test_header_is_64_bytes_like_the_cpp_static_assert():
    assert ps.HEADER.size == 64
    assert len(ps.pack_header(0, 1)) == 64


def test_frames_timeouts_and_request_sequence():
    a, b = img(8, 4, 10), img(8, 4, 20)
    fake = FakeFeed([(5, 1_000_000, a), (5, 0, None), (9, 1_066_000, b)])
    c = ps.FeedClient(fake)
    f1 = c.next_frame(500)
    assert f1.seq == 5 and f1.capture_ms == 1000.0 and f1.age_ms == 2.5
    assert np.array_equal(f1.image, a)
    assert c.next_frame(500) is None
    f2 = c.next_frame(250)
    assert f2.seq == 9 and np.array_equal(f2.image, b)
    assert fake.requests == ["NEXT 0 500\n", "NEXT 5 500\n", "NEXT 5 250\n"]
    assert f1.image is not f2.image and np.array_equal(f1.image, a)  # own copies, buffer reuse does not leak


def test_padded_stride_is_cut_off():
    a = img(5, 3, 30)
    c = ps.FeedClient(FakeFeed([(1, 0, a)], stride_pad=1))
    assert np.array_equal(c.next_frame().image, a)


def test_bad_magic_and_closed_pipe_raise():
    class Bad(FakeFeed):
        def write(self, data):
            self.out = b"XXXX" + bytes(60)
            return len(data)
    with pytest.raises(ConnectionError):
        ps.FeedClient(Bad([])).next_frame()

    class Closed(FakeFeed):
        def write(self, data):
            return len(data)
    with pytest.raises(ConnectionError):
        ps.FeedClient(Closed([])).next_frame()


def test_probe_stats_counts_skips_sizes_and_monotony():
    st = ps.ProbeStats()
    for seq, cap, w in [(1, 0.0, 8), (2, 33.0, 8), (5, 133.0, 8), (6, 133.0, 16)]:
        st.add(ps.FeedFrame(seq, cap, 3.0, np.zeros((4, w, 3), np.uint8)), 1.0)
    s = st.summary(1.0)
    assert s["frames"] == 4 and s["skipped"] == 2 and s["service_fps"] == 6.0
    assert s["sizes"] == [[8, 4], [16, 4]]
    assert s["capture_time_non_increasing"] == 1
    assert s["age_ms"]["p50"] == 3.0


def test_start_command_matches_capture_service_keys():
    cmd = ps.start_command("front", "640x480", 30, 90, 1.0, "R58X")
    assert cmd == ("CONFIGURE source=camera cameraFacing=front cameraSize=640x480 cameraFps=30 "
                   "captureOrientation=90 bufferSeconds=1 record=0 deviceSerial=R58X")


# -- tracker source (Phase 3) --

def test_phone_source_times_are_capture_times_and_frame_id_is_seq():
    a, b, c = img(8, 4, 10), img(8, 4, 20), img(8, 4, 30)
    # seq 3 at 1000 ms, a timeout, seq 4 at 1041 ms, seq 7 at 1140 ms (two skipped)
    fake = FakeFeed([(3, 1_000_000, a), (3, 0, None), (4, 1_041_000, b), (7, 1_140_000, c)])
    src = ps.PhoneSource(timeout_ms=500, connect=lambda: ps.FeedClient(fake))
    f, ts, _ = src.read()
    assert np.array_equal(f, a) and ts == 0.0 and src.frame_id == 3 and not src.waiting
    assert src.size == (8, 4)
    f, ts, _ = src.read()
    assert f is None and src.waiting and "500 ms" in src.wait_reason and src.timeouts == 1
    f, ts, _ = src.read()
    assert ts == 41.0 and src.frame_id == 4 and not src.waiting
    f, ts, _ = src.read()
    assert ts == 140.0 and src.frame_id == 7 and src.skipped == 2 and src.frames == 3
    assert src.last_age_ms == 2.5
    assert abs(src.fps - 4 * 1000.0 / 140.0) < 1e-9  # seq 3..7 in 140 ms: the phone's rate, skips included


def test_phone_source_reconnects_after_the_pipe_breaks():
    feeds = []

    def connect():
        if len(feeds) == 1:
            feeds.append(None)
            raise FileNotFoundError("service restarting")
        fake = FakeFeed([(1, 5_000_000, img(4, 2, 1))] if not feeds else [(1, 9_000_000, img(4, 2, 2))])
        feeds.append(fake)
        return ps.FeedClient(fake)

    src = ps.PhoneSource(connect=connect)
    assert src.read()[0] is not None
    # the first feed has nothing left -> its stream reports closed -> source drops it
    feeds[0].write = lambda data: len(data)
    ps.time.sleep, real_sleep = (lambda s: None), ps.time.sleep
    try:
        assert src.read()[0] is None and src.waiting and src.client is None
        assert src.read()[0] is None and "nicht erreichbar" in src.wait_reason  # connect fails once
        f, ts, _ = src.read()
    finally:
        ps.time.sleep = real_sleep
    assert f is not None and ts == 4000.0  # same service clock, so time keeps running across the restart
    assert src.skipped == 0  # seq restarted at 1: not counted as skipped


def test_phone_session_stops_only_what_it_started():
    sent = []

    def control(answers):
        def send(cmd):
            sent.append(cmd)
            return answers.pop(0)
        return send

    s = ps.PhoneSession(size="640x480", control=control(["OK CONFIGURED", "OK STARTED", "OK STOPPED"]))
    assert s.started and not s.already_running and sent[0].startswith("CONFIGURE ") and sent[1] == "START"
    s.close()
    assert sent[-1] == "STOP"

    sent.clear()
    s = ps.PhoneSession(control=control(["OK CONFIGURED", "OK ALREADY_RUNNING"]))
    assert s.already_running and not s.started
    s.close()
    assert sent == [sent[0], "START"]  # the AHK's running session is left alone
    assert s.describe()["already_running"] is True


def test_service_env_puts_msys_bin_first_once():
    # no drive letters here: os.pathsep is ':' on the Linux test machine, ';' on Windows
    env = ps.service_env("/msys64/ucrt64/bin", {"PATH": "/windows"})
    assert env["PATH"].split(ps.os.pathsep) == ["/msys64/ucrt64/bin", "/windows"]
    again = ps.service_env("/msys64/ucrt64/bin", env)
    assert again["PATH"] == env["PATH"]


def test_camera_id_wins_over_facing_like_the_ahk():
    assert "cameraId=0 " in ps.start_command("front", "640x480", 30, 90, 1.0, "", "0")
    assert "cameraFacing" not in ps.start_command("front", "640x480", 30, 90, 1.0, "", "0")


def test_flip_mirrors_left_right():
    a = img(4, 2, 10)
    src = ps.PhoneSource(connect=lambda: ps.FeedClient(FakeFeed([(1, 0, a)])), flip=True)
    f, _, _ = src.read()
    assert np.array_equal(f, a[:, ::-1]) and f[0, 3].tolist() == [9, 8, 7]


def test_revive_restarts_only_our_own_session():
    sent = []

    def send(cmd):
        sent.append(cmd)
        return {"START": "OK STARTED"}.get(cmd, "OK")

    s = ps.PhoneSession(control=send)
    sent.clear()
    assert "OK STARTED" in s.revive() and s.restarts == 1
    assert sent[0] == "STOP" and sent[1].startswith("CONFIGURE ") and sent[2] == "START"

    s2 = ps.PhoneSession(control=lambda cmd: "OK ALREADY_RUNNING" if cmd == "START" else "OK")
    assert s2.revive() == "" and s2.restarts == 0
