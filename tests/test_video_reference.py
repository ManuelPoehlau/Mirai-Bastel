"""AD-047 §7: `media.video_reference.VideoReference` against a fake backend, headless - frame numbers, ±1 from a
pending target, clamping, play at the end, coalesced scrubbing and the release seek, the frame-step fallback without a
frame rate, the frame serial."""

from __future__ import annotations

import pytest

import tests._bootstrap  # noqa: F401

from mirai.media.video_reference import SCRUB_TIMEOUT, VideoReference
from tests._video_fake import FakeBackend


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def _open(fps=30.0, duration=20.0, **kw):
    backend = FakeBackend(fps=fps, duration=duration, **kw)
    clock = Clock()
    video = VideoReference(backend, "clip.mp4", clock=clock)
    backend.load("clip.mp4")
    backend.pump()
    assert video.tick()  # the first frame
    return video, backend, clock


def test_frames_from_time_and_rate():
    video, backend, _ = _open(fps=30.0, duration=20.0)
    assert video.ready and video.frames_rendered == 1
    assert (video.frame_count, video.last_frame) == (600, 599)
    backend.time_pos = 4.1
    assert video.shown_frame == 123  # round(4.1 * 30)
    backend.time_pos = 99.0
    assert video.shown_frame == 599  # clamped to the last frame


def test_step_seeks_exactly_to_the_neighbour_and_counts_from_a_pending_target():
    video, backend, _ = _open()
    backend.time_pos = 10 / 30
    assert video.step(1)
    assert backend.seeks() == [pytest.approx(11 / 30, abs=1e-6)]
    assert video.frame == 11 and video.pending
    # held button: the next step comes before mpv showed frame 11 - it counts from the target, not from the time
    assert video.step(1) and video.step(1)
    assert backend.seeks()[-1] == pytest.approx(13 / 30, abs=1e-6)
    backend.settle()
    video.tick()
    assert not video.pending and video.frame == 13
    assert video.step(-1)
    assert backend.seeks()[-1] == pytest.approx(12 / 30, abs=1e-6)


def test_step_clamps_at_both_ends_and_pauses_a_playing_video():
    video, backend, _ = _open(duration=1.0)  # 30 frames: 0 … 29
    assert not video.step(-1)  # at frame 0
    backend.time_pos = 29 / 30
    assert not video.step(1)
    backend.time_pos = 15 / 30
    assert video.play() and video.playing
    assert video.step(-1)
    assert ("pause", True) in backend.commands and not video.playing


def test_play_at_the_last_frame_starts_again_at_zero():
    video, backend, _ = _open(duration=1.0)
    backend.time_pos, backend.eof = 29 / 30, True
    assert video.play()
    assert backend.seeks()[-1] == 0.0 and video.playing
    assert video.pause() and not video.playing
    assert video.toggle() and video.playing


def test_scrub_coalesces_until_the_previous_seek_showed_its_frame():
    video, backend, clock = _open()
    for frame in (10, 20, 30):
        video.scrub(frame)
        video.tick()
    assert backend.seeks() == [pytest.approx(10 / 30, abs=1e-6)]  # 20 and 30 wait for 10's frame
    assert video.frame == 30  # the panel follows the pointer
    backend.settle()
    video.tick()
    assert backend.seeks()[-1] == pytest.approx(30 / 30, abs=1e-6)  # only the newest target, 20 is skipped
    video.scrub(40)
    video.tick()
    assert len(backend.seeks()) == 2  # still waiting for 30
    clock.now += SCRUB_TIMEOUT + 0.01  # a seek that never reports does not block the drag
    video.tick()
    assert backend.seeks()[-1] == pytest.approx(40 / 30, abs=1e-6)
    assert video.end_scrub(42)
    assert backend.seeks()[-1] == pytest.approx(42 / 30, abs=1e-6)
    assert video.frame == 42 and video.pending


def test_without_a_frame_rate_only_time_and_mpvs_own_step():
    video, backend, _ = _open(fps=None)
    assert video.frame_count is None and video.frame is None
    assert video.step(1) and video.step(-1)
    assert [c for c in backend.commands if c[0] == "step"] == [("step", 1), ("step", -1)]
    assert not video.seek_frame(10)
    video.scrub(5)
    video.tick()
    assert backend.seeks() == []


def test_nothing_moves_before_the_file_is_open_and_release_frees():
    backend = FakeBackend()
    video = VideoReference(backend, "clip.mp4")
    assert not video.step(1) and not video.play() and not video.seek_frame(3)
    assert not video.ready
    backend.load("clip.mp4")
    backend.pump()
    video.tick()
    assert video.ready and video.texture == 4242
    video.release()
    assert backend.released


def test_every_new_frame_counts_once():
    video, backend, _ = _open()
    assert not video.tick()  # no new frame: nothing to push
    video.seek_frame(50)
    backend.settle()
    assert video.tick() and video.frames_rendered == 2
    assert not video.tick()
