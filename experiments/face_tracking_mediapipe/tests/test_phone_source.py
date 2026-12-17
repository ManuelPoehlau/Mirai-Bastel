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
