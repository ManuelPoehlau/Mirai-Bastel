"""Playblast (AD-046 §17), the pure part: the recorded pictures, the scale that fits them into memory, the playback
clock. No GL, no app. Names and constants `PROVISIONAL`.

The pictures stay uncompressed in RAM: what playback costs per picture is one texture upload, whatever the scene cost to
draw. A long range or a large window is stored smaller by a whole factor instead of being cut off.
"""

from __future__ import annotations

import math

import numpy as np

#: the pictures together may take this much memory (the reference PC has 8 GB)
BUDGET_BYTES = 1_500_000_000
#: a picture's side is divided by 1 … this to fit the budget
MAX_FACTOR = 4


def choose_factor(width: int, height: int, count: int, budget: int = BUDGET_BYTES) -> int | None:
    """The smallest whole factor whose `count` RGB pictures fit `budget`; None = not even the largest one does."""
    for factor in range(1, MAX_FACTOR + 1):
        if (width // factor) * (height // factor) * 3 * count <= budget:
            return factor
    return None


def max_frames(width: int, height: int, budget: int = BUDGET_BYTES) -> int:
    """How many pictures fit at the largest factor."""
    return budget // max(1, (width // MAX_FACTOR) * (height // MAX_FACTOR) * 3)


def pack(rgba: np.ndarray, factor: int) -> np.ndarray:
    """A captured picture (`(h, w, 4)`, top row first) as stored: RGB, bottom row first (GL's order, so playback uploads
    it as it lies), averaged over `factor` × `factor` pixels."""
    rgb = rgba[::-1, :, :3]
    if factor == 1:
        return np.ascontiguousarray(rgb)
    h, w = rgb.shape[0] // factor, rgb.shape[1] // factor
    total = np.zeros((h, w, 3), np.uint16)
    for dy in range(factor):
        for dx in range(factor):
            total += rgb[dy:h * factor:factor, dx:w * factor:factor]
    return ((total + factor * factor // 2) // (factor * factor)).astype(np.uint8)


class Film:
    """The recorded pictures and where playback stands (`index` 0 …)."""

    def __init__(self, start: int, fps: float) -> None:
        self.start, self.fps = int(start), float(fps)
        self.pictures: list[np.ndarray] = []
        self.factor = 1
        self.index = 0
        self.playing = False
        self.loop = True
        self._origin, self._elapsed = 0, 0.0

    @property
    def last(self) -> int:
        return max(0, len(self.pictures) - 1)

    @property
    def frame(self) -> int:
        """The timeline frame of the shown picture."""
        return self.start + self.index

    def play(self) -> None:
        if self.index >= self.last and not self.loop:
            self.index = 0
        self._origin, self._elapsed, self.playing = self.index, 0.0, True

    def pause(self) -> None:
        self.playing = False

    def show(self, index: int) -> None:
        """A picture chosen by hand: playback pauses."""
        self.playing = False
        self.index = min(max(int(index), 0), self.last)

    def tick(self, dt: float) -> None:
        """Real time with frame skipping, as the timeline's own clock (AD-046 D8)."""
        if not self.playing:
            return
        self._elapsed += max(0.0, float(dt))
        index = self._origin + math.floor(self._elapsed * self.fps + 1e-9)
        if index > self.last:
            if self.loop:
                index %= self.last + 1
            else:
                index, self.playing = self.last, False
        self.index = index
