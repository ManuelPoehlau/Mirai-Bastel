"""AD-046 §7 / §12.4: `mirai.animation.curves.evaluate` - endpoints exact, the linear midpoint, „Smooth“ symmetric,
monotone and flat at the keys (zero tangents, no overshoot), hold before the first and after the last key, a single key
constant, the left key's interpolation rules its segment."""

from __future__ import annotations

import pytest

import tests._bootstrap  # noqa: F401
from core.animation import Key
from mirai.animation.curves import evaluate

LIN = (Key(1, 0.0, "linear"), Key(25, 100.0, "linear"))
SMOOTH = (Key(1, 0.0, "smooth"), Key(25, 100.0, "smooth"))


def test_endpoints_are_exact_and_values_hold_outside():
    for keys in (LIN, SMOOTH):
        assert evaluate(keys, 1) == 0.0 and evaluate(keys, 25) == 100.0
        assert evaluate(keys, -100) == 0.0 and evaluate(keys, 1000) == 100.0
    three = (Key(1, 0.3), Key(7, 71.7, "linear"), Key(9, -4.25))
    assert [evaluate(three, f) for f in (1, 7, 9)] == [0.3, 71.7, -4.25]


def test_linear_midpoint_and_a_single_key():
    assert evaluate(LIN, 13) == 50.0
    assert evaluate(LIN, 7) == pytest.approx(25.0)
    assert all(evaluate((Key(5, 42.0),), f) == 42.0 for f in (-3, 5, 6, 1e6))


def test_smooth_is_symmetric_monotone_flat_at_the_keys_and_never_overshoots():
    assert evaluate(SMOOTH, 13) == 50.0
    for i in range(1, 12):
        assert evaluate(SMOOTH, 13 - i) + evaluate(SMOOTH, 13 + i) == pytest.approx(100.0)
    samples = [evaluate(SMOOTH, 1 + i / 100) for i in range(0, 2401)]
    assert all(a <= b for a, b in zip(samples, samples[1:]))
    assert min(samples) == 0.0 and max(samples) == 100.0
    h = 1e-4
    assert (evaluate(SMOOTH, 1 + h) - 0.0) / h == pytest.approx(0.0, abs=1e-2)  # zero slope at the keys
    assert (100.0 - evaluate(SMOOTH, 25 - h)) / h == pytest.approx(0.0, abs=1e-2)
    assert evaluate(SMOOTH, 7) < evaluate(LIN, 7)  # eases in


def test_the_left_keys_interpolation_rules_its_segment():
    keys = (Key(0, 0.0, "linear"), Key(10, 10.0, "smooth"), Key(20, 20.0, "linear"))
    assert evaluate(keys, 5) == 5.0  # linear segment
    assert evaluate(keys, 12) == pytest.approx(10.0 + 10.0 * (0.2 * 0.2 * (3 - 0.4)))  # smooth segment
    assert evaluate(keys, 15) == 15.0  # the smooth midpoint is the midpoint


def test_no_keys_is_refused():
    with pytest.raises(ValueError):
        evaluate((), 1)
