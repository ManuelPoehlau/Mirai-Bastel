"""The frame code reads back what was stamped, and a damaged code reads as None (never as a wrong number)."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import framecode  # noqa: E402


def _frame(h: int, n: int) -> np.ndarray:
    img = np.full((h, h * 16 // 9, 3), 90, np.uint8)
    framecode.stamp(img, n)
    return img


def _crop(img: np.ndarray) -> np.ndarray:
    x, y, w, h = framecode.region(img.shape[0])
    return img[y:y + h, x:x + w]


def test_round_trip_720_and_1080():
    for h in (720, 1080):
        for n in (0, 1, 2, 255, 1000, 2 ** framecode.BITS - 1):
            assert framecode.read(_crop(_frame(h, n)), h) == n


def test_flipped_or_mirrored_is_unreadable():
    crop = _crop(_frame(720, 1234))
    assert framecode.read(crop[::-1], 720) is None
    assert framecode.read(crop[:, ::-1], 720) is None


def test_noise_and_blend_tolerance():
    rng = np.random.default_rng(0)
    crop = _crop(_frame(720, 777)).astype(np.int16)
    noisy = np.clip(crop + rng.integers(-40, 40, crop.shape), 0, 255).astype(np.uint8)
    assert framecode.read(noisy, 720) == 777
    other = _crop(_frame(720, 778)).astype(np.int16)
    half = ((crop + other) // 2).astype(np.uint8)  # a blend of two frames must not read as either
    assert framecode.read(half, 720) is None
