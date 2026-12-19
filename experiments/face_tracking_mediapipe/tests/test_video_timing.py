"""analyze_video.py frame times on a variable-rate recording (no MediaPipe; needs OpenCV, skipped without it):
pytest experiments/face_tracking_mediapipe/tests -q

``data/vfr_gaps.mkv`` (6 KB) is built like the Darts ``SessionRecorder`` writes ``session.mkv``: H.264 access units
muxed into Matroska with time base 1/1000, no declared frame rate, one time per frame. 60 frames of 96x64, frame k at
``k*33 + 7*(k%3) + 250*(k>=20) + 400*(k>=40)`` ms: irregular spacing plus two gaps (250 ms, 400 ms).
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

cv2 = pytest.importorskip("cv2")

import analyze_video  # noqa: E402

VFR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "vfr_gaps.mkv")
TRUE_MS = [k * 33 + 7 * (k % 3) + 250 * (k >= 20) + 400 * (k >= 40) for k in range(60)]


def _read(mode):
    cap = cv2.VideoCapture(VFR)
    assert cap.isOpened()
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    out = [(t, src) for _, t, src in analyze_video.iter_frames(cap, fps, mode)]
    cap.release()
    return fps, out


def test_pts_mode_keeps_the_real_frame_times():
    _, out = _read("pts")
    assert len(out) == len(TRUE_MS)
    assert {src for _, src in out} == {"container_pts"}
    assert max(abs(t - true) for (t, _), true in zip(out, TRUE_MS)) < 0.5


def test_grid_mode_is_the_old_behaviour_and_drifts_on_this_file():
    fps, out = _read("grid")
    assert [t for t, _ in out] == pytest.approx([k * 1000.0 / fps for k in range(len(out))])
    assert abs(out[-1][0] - TRUE_MS[-1]) > 500  # the reason for the change: 650 ms of gaps are lost


def test_timing_summary_counts_bursts_gaps_and_end_error():
    times = [0.0, 33.0, 66.0, 67.0, 100.0, 300.0, 333.0]
    s = analyze_video.timing_summary(times, 30.0, 9)
    assert s["frames_read"] == 7 and s["frames_reported"] == 9
    assert s["bursts"] == 1  # 66 -> 67
    assert s["gaps"] == 1  # 100 -> 300
    assert s["non_increasing"] == 0
    assert s["grid_minus_time_at_end_ms"] == pytest.approx(6 * 1000.0 / 30.0 - 333.0, abs=1e-3)
    assert s["frame_delta_ms"]["max"] == pytest.approx(200.0)


def test_timing_summary_single_frame():
    assert analyze_video.timing_summary([0.0], 30.0, 1) == dict(frames_read=1, fps_reported=30.0, frames_reported=1)


def test_newest_session_default(tmp_path):
    """Without a video argument: the newest session.mkv in the Sessions folder or one folder below."""
    assert analyze_video.newest_session(str(tmp_path / "missing")) is None
    for rel, t in (("a/session.mkv", 100), ("session.mkv", 200), ("b/session.mkv", 300), ("c/other.mkv", 400)):
        p = tmp_path / rel
        p.parent.mkdir(exist_ok=True)
        p.write_bytes(b"")
        os.utime(p, (t, t))
    assert analyze_video.newest_session(str(tmp_path)) == str(tmp_path / "b" / "session.mkv")


def test_newest_session_counts_a_hand_copied_file_as_new(tmp_path, monkeypatch):
    """A session.mkv copied in keeps its old modification time (Windows); its creation time, the copy time, counts
    too (Manu 2026-12-19)."""
    created = {}
    for d, mtime, ctime in (("old", 3_000_000, 3_000_000), ("copied", 1_000_000, 4_000_000)):
        (tmp_path / d).mkdir()
        path = tmp_path / d / "session.mkv"
        path.write_bytes(b"v")
        os.utime(path, (mtime, mtime))
        created[str(path)] = ctime
    monkeypatch.setattr(analyze_video.os.path, "getctime", lambda p: created[str(p)])
    assert analyze_video.newest_session(str(tmp_path)) == str(tmp_path / "copied" / "session.mkv")
