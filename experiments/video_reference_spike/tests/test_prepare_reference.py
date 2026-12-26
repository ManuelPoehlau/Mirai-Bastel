"""prepare_reference: ffprobe's "0/0" rates must not crash (Manu 2026-12-26, a Darts session.mkv)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import prepare_reference as pr  # noqa: E402


def _fake_probe(monkeypatch, stream: dict, fmt: dict | None = None) -> list:
    calls = []

    def run(cmd, *args, **kwargs):
        calls.append(cmd)
        if Path(cmd[0]).name.startswith("ffprobe"):
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"streams": [stream], "format": fmt or {}}), "")
        Path(cmd[-1]).write_bytes(b"x")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(pr.subprocess, "run", run)
    return calls


def test_rate_reads_unknown_rates_as_zero():
    assert pr.rate("30000/1001") == Fraction(30000, 1001)
    assert pr.rate("0/0") == 0
    assert pr.rate(None) == 0
    assert pr.rate("25") == 25


def test_a_video_without_frames_is_refused_with_a_message(monkeypatch, tmp_path):
    _fake_probe(monkeypatch, {"codec_name": "h264", "width": 1080, "height": 2400, "avg_frame_rate": "0/0",
                              "r_frame_rate": "0/0", "nb_read_packets": "0"})
    with pytest.raises(SystemExit) as err:
        pr.main([str(tmp_path / "session.mkv"), "--out", str(tmp_path / "o.mp4"), "--fps", "30",
                 "--ffmpeg", "ffmpeg"])
    assert "keine Bilder" in str(err.value)


def test_unknown_rates_with_frames_still_make_the_copy(monkeypatch, tmp_path):
    calls = _fake_probe(monkeypatch, {"codec_name": "h264", "width": 1080, "height": 2400, "avg_frame_rate": "0/0",
                                      "r_frame_rate": "0/0", "nb_read_packets": "300"}, {"duration": "10.0"})
    out = tmp_path / "o.mp4"
    assert pr.main([str(tmp_path / "session.mkv"), "--out", str(out), "--fps", "30", "--ffmpeg", "ffmpeg"]) == 0
    assert any(a.startswith("fps=30,") for a in calls[-1])
    # without --fps the measured rate stands in for the unknown nominal one
    pr.main([str(tmp_path / "session.mkv"), "--out", str(out), "--ffmpeg", "ffmpeg"])
    assert any(a.startswith("fps=30,") for a in calls[-1])


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_a_real_live_matroska_without_duration(tmp_path):
    raw, mkv, out = tmp_path / "raw.h264", tmp_path / "session.mkv", tmp_path / "session_ref.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30", "-t", "1",
                    "-c:v", "libx264", "-bf", "0", "-f", "h264", str(raw)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-r", "30", "-i", str(raw), "-c", "copy", "-live", "1",
                    "-f", "matroska", str(mkv)], check=True)
    assert pr.main([str(mkv), "--out", str(out), "--height", "240", "--fps", "30"]) == 0
    assert out.stat().st_size > 0
