"""VideoReference (AD-047 §6, §7): one video's transport over a backend - pure logic, no GL, no libmpv.

The backend (`libmpv.MpvVideo`, or a fake in the tests) does the work; this class decides what to ask for:
- **frame numbers** `round(t · fps)` with the container's frame rate - exact on constant-frame-rate footage (the
  working copy `prepare_reference.py` makes, spike §5.1 point 6); without a frame rate only the time is known;
- **±1** = an exact seek to the neighbour's time (spike §5.1 point 3), counted from a still pending target so a held
  button never loses a frame; a step while playing pauses first; without a frame rate mpv's own frame step;
- **timeline drag** = coalesced exact seeks: the next one only after the previous one showed its frame (a playback
  restart) or after `SCRUB_TIMEOUT`; the release seeks exactly to the frame under the pointer;
- **play** at the last frame starts again at 0;
- `tick()` renders a new frame when the backend has one and counts it (`frames_rendered`): the caller pushes a new
  backdrop serial then.
"""

from __future__ import annotations

import time
from pathlib import Path

#: a coalesced scrub seek that never reported its frame is replaced after this many seconds
SCRUB_TIMEOUT = 0.5
#: a ±1 target that never reported its frame stops counting as pending after this many seconds
TARGET_TIMEOUT = 2.0


class VideoReference:
    def __init__(self, backend, path, clock=time.perf_counter) -> None:
        self.backend = backend
        self.path = Path(path)
        self.clock = clock
        self.frames_rendered = 0
        self._target: int | None = None  # the frame a ±1 / exact seek is on its way to
        self._target_restarts = 0
        self._target_at = 0.0
        self._scrub: int | None = None  # the newest timeline target while dragging
        self._scrub_sent: int | None = None
        self._scrub_restarts = 0
        self._scrub_at = 0.0

    # -- what the video is --------------------------------------------------------------------------------------------

    @property
    def loaded(self) -> bool:
        return bool(self.backend.loaded)

    @property
    def error(self) -> str | None:
        return self.backend.error

    @property
    def ready(self) -> bool:
        """A first frame is in the texture: the backdrop can show it."""
        return bool(self.backend.texture) and self.frames_rendered > 0

    @property
    def size(self) -> tuple[int, int]:
        """The video's display size, (0, 0) before it is known."""
        return tuple(self.backend.size)

    @property
    def texture(self) -> int:
        return int(self.backend.texture)

    @property
    def texture_size(self) -> tuple[int, int]:
        return tuple(self.backend.texture_size)

    @property
    def fps(self) -> float | None:
        return self.backend.fps

    @property
    def duration(self) -> float | None:
        return self.backend.duration

    @property
    def time(self) -> float:
        t = self.backend.time_pos
        return 0.0 if t is None else max(0.0, t)

    @property
    def frame_count(self) -> int | None:
        fps, duration = self.fps, self.duration
        if fps is None or duration is None:
            return None
        return max(1, int(round(duration * fps)))

    @property
    def last_frame(self) -> int | None:
        count = self.frame_count
        return None if count is None else count - 1

    def frame_at(self, seconds: float) -> int | None:
        fps = self.fps
        if fps is None:
            return None
        return self._clamp(int(round(seconds * fps)))

    @property
    def shown_frame(self) -> int | None:
        """The frame mpv shows now (from its time)."""
        return self.frame_at(self.time)

    @property
    def frame(self) -> int | None:
        """The frame the panel shows: a pending target (±1, a release) or a scrub target first, else the shown one."""
        if self._scrub is not None:
            return self._scrub
        if self._target is not None:
            return self._target
        return self.shown_frame

    @property
    def playing(self) -> bool:
        return not self.backend.paused

    @property
    def pending(self) -> bool:
        return self._target is not None

    def _clamp(self, frame: int) -> int:
        last = self.last_frame
        frame = max(0, frame)
        return frame if last is None else min(frame, last)

    # -- transport ------------------------------------------------------------------------------------------------

    def play(self) -> bool:
        if not self.loaded or self.playing:
            return False
        last = self.last_frame
        if self.backend.eof or (last is not None and self.frame is not None and self.frame >= last):
            self.seek_frame(0)
        self._scrub = None
        self.backend.set_pause(False)
        return True

    def pause(self) -> bool:
        if not self.loaded or not self.playing:
            return False
        self.backend.set_pause(True)
        return True

    def toggle(self) -> bool:
        return self.pause() if self.playing else self.play()

    def seek_frame(self, frame: int) -> bool:
        """An exact seek to `frame` (clamped). False without a frame rate or before the file is open."""
        fps = self.fps
        if not self.loaded or fps is None:
            return False
        frame = self._clamp(int(frame))
        self.backend.seek(frame / fps)
        self._target = frame
        self._target_restarts = self.backend.restarts
        self._target_at = self.clock()
        return True

    def step(self, direction: int) -> bool:
        """±1 frame (AD-047 §7). True = a step was asked for."""
        if not self.loaded or direction == 0:
            return False
        if self.playing:
            self.backend.set_pause(True)
        if self.fps is None:
            self.backend.step(1 if direction > 0 else -1)
            return True
        base = self._target if self._target is not None else self.shown_frame
        if base is None:
            return False
        frame = self._clamp(base + (1 if direction > 0 else -1))
        if frame == base:
            return False
        return self.seek_frame(frame)

    def scrub(self, frame: int) -> None:
        """The timeline is dragged to `frame`: sent by `tick()` once the previous seek showed its frame."""
        if not self.loaded or self.fps is None:
            return
        if self.playing:
            self.backend.set_pause(True)
        self._scrub = self._clamp(int(frame))

    def end_scrub(self, frame: int) -> bool:
        """The timeline was released over `frame`: an exact seek there."""
        self._scrub = self._scrub_sent = None
        return self.seek_frame(frame)

    def tick(self) -> bool:
        """Once per app tick, on the GL thread: settle the pending target, send the next scrub seek, render a new
        frame. True = the texture changed."""
        now = self.clock()
        restarts = self.backend.restarts
        if self._target is not None and (restarts > self._target_restarts or now - self._target_at > TARGET_TIMEOUT):
            self._target = None
        if self._scrub is not None and self._scrub != self._scrub_sent:
            waiting = self._scrub_sent is not None and restarts <= self._scrub_restarts \
                and now - self._scrub_at < SCRUB_TIMEOUT
            if not waiting:
                self.backend.seek(self._scrub / self.fps)
                self._scrub_sent = self._scrub
                self._scrub_restarts = restarts
                self._scrub_at = now
        changed = bool(self.backend.render_if_needed())
        if changed:
            self.frames_rendered += 1
        return changed

    def release(self) -> None:
        """Free the backend (≈ 200 ms while playing, a few ms paused: mpv joins its threads, spike §5.1 point 9)."""
        self.backend.release()
