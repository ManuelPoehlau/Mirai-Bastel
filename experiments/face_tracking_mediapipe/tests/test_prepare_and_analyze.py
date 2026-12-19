"""prepare_and_analyze.py (start/Video analysieren.bat): the working copy is made only when missing or stale, a
``*_ref.mp4`` is analysed as it is, the analysis is named after the original video (so track_to_keys' default
recordings/session.csv still matches a Darts session), extra options reach analyze_video. No MediaPipe, no ffmpeg."""

from __future__ import annotations

import os
import sys
import types

import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import prepare_and_analyze as pa  # noqa: E402


@pytest.fixture
def fakes(monkeypatch):
    calls = {"prepare": [], "analyze": []}
    analyze = types.ModuleType("analyze_video")
    analyze.SESSIONS_DIR = "nowhere"
    analyze.newest_session = lambda: None
    analyze.main = lambda argv: calls["analyze"].append(argv) or 0
    prepare = types.ModuleType("prepare_reference")

    def fake_prepare(argv):
        calls["prepare"].append(argv)
        open(argv[argv.index("--out") + 1], "wb").close()
        return 0

    prepare.main = fake_prepare
    monkeypatch.setitem(sys.modules, "analyze_video", analyze)
    monkeypatch.setitem(sys.modules, "prepare_reference", prepare)
    monkeypatch.setattr(pa, "find_ffmpeg", lambda: "ffmpeg.exe")
    return calls, analyze


def test_names():
    assert pa.working_copy_path(os.path.join("S", "session.mkv")) == os.path.join("S", "session_ref.mp4")
    assert pa.is_working_copy("clip_ref.mp4") and not pa.is_working_copy("clip_ref.mkv")
    assert not pa.is_working_copy("clip.mp4")
    assert pa.analysis_base("x/clip_ref.mp4") == pa.analysis_base("y/clip.mp4") == os.path.join(HERE, "recordings", "clip")


def test_makes_copy_then_analyses_it(tmp_path, fakes):
    calls, _ = fakes
    video = tmp_path / "session.mkv"
    video.write_bytes(b"v")
    assert pa.main([str(video), "--calib", "none"]) == 0
    copy = str(tmp_path / "session_ref.mp4")
    (prep,) = calls["prepare"]
    assert prep[0] == str(video) and prep[prep.index("--out") + 1] == copy
    assert prep[prep.index("--height") + 1] == "720" and prep[prep.index("--fps") + 1] == "30"
    assert prep[prep.index("--ffmpeg") + 1] == "ffmpeg.exe"
    (an,) = calls["analyze"]
    assert an == [copy, "--out", os.path.join(HERE, "recordings", "session"), "--calib", "none"]


def test_fresh_copy_is_reused_stale_copy_is_remade(tmp_path, fakes):
    calls, _ = fakes
    video = tmp_path / "clip.mov"
    video.write_bytes(b"v")
    copy = tmp_path / "clip_ref.mp4"
    pa.main([str(video)])  # first run makes the copy and its stamp
    assert len(calls["prepare"]) == 1 and os.path.isfile(pa.stamp_path(str(copy)))
    pa.main([str(video)])
    assert len(calls["prepare"]) == 1 and calls["analyze"][1][0] == str(copy)
    os.utime(video, (3000, 3000))
    pa.main([str(video)])
    assert len(calls["prepare"]) == 2


def test_working_copy_and_keep_size_skip_prepare(tmp_path, fakes):
    calls, _ = fakes
    ref = tmp_path / "clip_ref.mp4"
    ref.write_bytes(b"c")
    raw = tmp_path / "raw.mp4"
    raw.write_bytes(b"v")
    pa.main([str(ref)])
    pa.main([str(raw), "--keep-size"])
    assert calls["prepare"] == []
    assert [a[0] for a in calls["analyze"]] == [str(ref), str(raw)]


def test_default_is_newest_session_and_missing_is_explained(tmp_path, fakes, monkeypatch):
    calls, analyze = fakes
    with pytest.raises(SystemExit, match="Kein Video"):
        pa.main([])
    video = tmp_path / "session.mkv"
    video.write_bytes(b"v")
    analyze.newest_session = lambda: str(video)
    pa.main([])
    assert calls["analyze"][0][0] == str(tmp_path / "session_ref.mp4")
    monkeypatch.setattr(pa, "find_ffmpeg", lambda: None)
    other = tmp_path / "other.mkv"
    other.write_bytes(b"v")
    with pytest.raises(SystemExit, match="ffmpeg nicht gefunden"):
        pa.main([str(other)])


def test_hand_copied_video_with_old_modification_time_refreshes_the_copy(tmp_path):
    """Manu 2026-12-19: a new session.mkv copied over an old one keeps the recording's modification time on Windows,
    so the old working copy looked current and the old video was analysed. The stamp names the exact source."""
    video = tmp_path / "session.mkv"
    copy = tmp_path / "session_ref.mp4"
    video.write_bytes(b"old take")
    copy.write_bytes(b"copy of old take")
    open(pa.stamp_path(str(copy)), "w").write(pa.source_stamp(str(video)))
    assert not pa.needs_copy(str(video), str(copy))
    video.write_bytes(b"the new, longer take")
    os.utime(video, (1_000_000, 1_000_000))  # copied in by hand: older modification time than the copy
    assert pa.needs_copy(str(video), str(copy))
    os.remove(pa.stamp_path(str(copy)))  # copies made before the stamp existed are made again once
    assert pa.needs_copy(str(video), str(copy))
