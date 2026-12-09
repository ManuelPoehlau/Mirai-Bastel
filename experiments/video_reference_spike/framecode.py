"""A machine-readable frame number burnt into every test frame, and its reader.

Layout (top-left corner of the picture, sized from the frame height so it survives scaling and lossy codecs):
one row of `2 + BITS` square cells - a white then a black guard cell, then BITS data bits (MSB first, white = 1) -
and a second row below with the inverted bits. A read is valid only when both rows agree (each data cell is the
opposite of the cell under it), so a smeared or half-decoded frame reads as `None`, never as a wrong number.
"""

from __future__ import annotations

import numpy as np

BITS = 14  # 0 .. 16383 frames (9 min at 30 fps)


def cell_size(height: int) -> int:
    return max(8, height // 24)  # 30 px at 720p, 45 px at 1080p


def stamp(frame: np.ndarray, number: int) -> None:
    """Writes `number` into an (h, w, 3) uint8 RGB frame, in place."""
    h = frame.shape[0]
    c = cell_size(h)
    x0 = y0 = c // 2
    bits = [(number >> (BITS - 1 - i)) & 1 for i in range(BITS)]
    row = [1, 0] + bits
    inv = [0, 1] + [1 - b for b in bits]
    frame[y0 - c // 4:y0 + 2 * c + c // 4, x0 - c // 4:x0 + (2 + BITS) * c + c // 4] = 128  # a quiet zone
    for i, (a, b) in enumerate(zip(row, inv)):
        frame[y0:y0 + c, x0 + i * c:x0 + (i + 1) * c] = 255 if a else 0
        frame[y0 + c:y0 + 2 * c, x0 + i * c:x0 + (i + 1) * c] = 255 if b else 0


def region(height: int) -> tuple[int, int, int, int]:
    """(x, y, w, h) of the code in image pixels, top-left origin."""
    c = cell_size(height)
    return c // 2, c // 2, (2 + BITS) * c, 2 * c


def read(image: np.ndarray, height: int) -> int | None:
    """The number in `image`, an (h, w, >=1) uint8 crop of the code region (top row first), or None."""
    c = cell_size(height)
    lum = image[..., :3].mean(axis=2) if image.ndim == 3 else image
    k = max(2, c // 4)

    def cell(r: int, i: int) -> float:
        cy, cx = r * c + c // 2, i * c + c // 2
        return float(lum[cy - k:cy + k, cx - k:cx + k].mean())

    top = [cell(0, i) for i in range(2 + BITS)]
    bot = [cell(1, i) for i in range(2 + BITS)]
    if not (top[0] > 160 and top[1] < 96 and bot[0] < 96 and bot[1] > 160):
        return None
    value = 0
    for a, b in zip(top[2:], bot[2:]):
        if abs(a - b) < 64:
            return None
        value = (value << 1) | (1 if a > b else 0)
    return value
