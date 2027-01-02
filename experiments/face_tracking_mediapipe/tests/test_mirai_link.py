"""`mirai_link.py` (this folder) and `src/mirai/capture/live_link.py` state the same packet: what one packs, the other
reads (AD-053 §24, trial). No MediaPipe, no Mirai window."""

import importlib.util
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

HERE = Path(__file__).resolve()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import mirai_link as ml  # noqa: E402

_spec = importlib.util.spec_from_file_location("live_link", HERE.parents[3] / "src/mirai/capture/live_link.py")
ll = importlib.util.module_from_spec(_spec)
sys.modules["live_link"] = ll
_spec.loader.exec_module(ll)


def values(seed=1):
    rng = np.random.default_rng(seed)
    eye = lambda o: SimpleNamespace(openness=o, width_px=40.0)  # noqa: E731
    return {"norm": {"gaze_x": 0.1, "gaze_y": -0.2, "L": {"closure": 0.3}, "R": {"closure": 0.4}},
            "raw": {"L": eye(0.31), "R": eye(0.29)}, "bs_gaze": {"gaze_y": 0.05},
            "matrix": rng.normal(size=(4, 4)).astype(np.float32),
            "landmarks": rng.random((478, 3)).astype(np.float32)}


def test_both_files_state_the_same_layout():
    assert (ml.PORT, ml.MAGIC, ml.HEADER.format, ml.EYES, ml.FLOATS) == (
        ll.PORT, ll.MAGIC, ll.HEADER.format, ll.EYES, ll.FLOATS)


def test_a_result_arrives_as_it_was_packed():
    v = values()
    p = ll.unpack(ml.pack(7, v, 1234.5, 10.25, (480, 640), 10.5))
    assert (p.number, p.face, p.resolution, p.t_ms, p.arrived_s, p.sent_s) == (7, True, (480, 640), 1234.5, 10.25, 10.5)
    assert np.array_equal(p.matrix, v["matrix"]) and np.array_equal(p.points, v["landmarks"])
    assert p.eyes == pytest.approx(dict(gaze_x=0.1, gaze_y=-0.2, L_closure=0.3, R_closure=0.4, L_raw_open=0.31,
                                        R_raw_open=0.29, eye_width_px=40.0, bs_gaze_y=0.05))


def test_a_frame_without_a_face_and_things_that_are_no_packet():
    data = ml.pack(1, None, 0.0, 0.0, (480, 640), 0.0)
    assert ll.unpack(data).face is False
    assert ll.unpack(data[:-4]) is None and ll.unpack(b"XXXX" + data[4:]) is None and ll.unpack(b"") is None


def test_the_receiver_gives_only_the_newest_and_a_sender_without_mirai_does_not_fail():
    receiver = ll.Receiver(0)
    sender = ml.Sender(receiver.port)
    try:
        assert receiver.newest() is None
        for i in range(5):
            sender.send(values(i), 33.0 * i, 0.0, (480, 640))
        with pytest.raises(OSError):
            ll.Receiver(receiver.port)
        assert receiver.newest().number == 4 and receiver.newest() is None
    finally:
        receiver.close()
    for i in range(3):
        sender.send(values(i), 0.0, 0.0, (480, 640))  # nobody listens
    sender.close()
