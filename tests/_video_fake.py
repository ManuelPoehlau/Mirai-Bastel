"""A fake video backend for AD-047's headless tests: the surface `media.video_reference.VideoReference` drives on
`media.libmpv.MpvVideo`, with mpv's asynchrony made explicit - a seek is sent, and shows its frame only when the test
calls `settle()` (as mpv reports `MPV_EVENT_PLAYBACK_RESTART` and a new frame later)."""

from __future__ import annotations


class FakeBackend:
    instances: list["FakeBackend"] = []

    def __init__(self, fps: float | None = 30.0, duration: float = 20.0, size=(1280, 720), fail_open: str | None = None):
        self.fps = fps
        self.duration_value = duration
        self._size = tuple(size)
        self.fail_open = fail_open
        self.loaded = False
        self.error: str | None = None
        self.time_pos: float | None = None
        self.paused = True
        self.eof = False
        self.restarts = 0
        self.texture = 0
        self.texture_size = (0, 0)
        self.commands: list[tuple] = []
        self.pending_seek: float | None = None
        self.frame_ready = False
        self.released = False
        self.renders = 0
        FakeBackend.instances.append(self)

    # what VideoReference reads
    @property
    def duration(self):
        return self.duration_value if self.loaded else None

    @property
    def size(self):
        return self._size if self.loaded else (0, 0)

    # what VideoReference drives
    def load(self, path) -> None:
        self.commands.append(("load", str(path)))

    def pump(self) -> None:
        if not self.loaded and self.error is None and any(c[0] == "load" for c in self.commands):
            if self.fail_open is not None:
                self.error = self.fail_open
                return
            self.loaded = True
            self.time_pos = 0.0
            self.frame_ready = True

    def seek(self, seconds: float) -> None:
        self.commands.append(("seek", round(seconds, 6)))
        self.pending_seek = seconds

    def step(self, direction: int) -> None:
        self.commands.append(("step", direction))

    def set_pause(self, paused: bool) -> None:
        self.commands.append(("pause", paused))
        self.paused = paused

    def settle(self) -> None:
        """mpv finished the last seek: the time moves, a playback restart, a new frame."""
        if self.pending_seek is not None:
            self.time_pos = self.pending_seek
            self.pending_seek = None
            self.restarts += 1
            self.frame_ready = True
            self.eof = False

    def render_if_needed(self) -> bool:
        if not self.frame_ready:
            return False
        self.frame_ready = False
        if not self.texture:
            self.texture, self.texture_size = 4242, self._size
        self.renders += 1
        return True

    def release(self) -> None:
        self.released = True
        self.texture = 0
        self.texture_size = (0, 0)

    def seeks(self) -> list[float]:
        return [c[1] for c in self.commands if c[0] == "seek"]
