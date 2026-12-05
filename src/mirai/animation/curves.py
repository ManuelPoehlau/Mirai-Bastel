"""Curve evaluation (AD-046 §7, D3): a track's value at a frame, deterministic and direct (no state, no stepping).

- Before the first key and after the last the value holds (E4: keys outside start…end are held, never clipped).
- The left key's `interp` rules its segment (Blender's convention, §3.2): `"linear"` or `"smooth"` - a cubic Hermite
  with zero tangents at both keys (smoothstep `3t² - 2t³`), which never overshoots the two values.
- At a key's frame the result is that key's value exactly (t = 0 of the segment that starts there).
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence

from core.animation import Key


def evaluate(keys: Sequence[Key], frame: float) -> float:
    """The value of `keys` (at least one, strictly increasing by frame) at `frame`."""
    if not keys:
        raise ValueError("evaluate braucht mindestens einen Key")
    first, last = keys[0], keys[-1]
    if frame <= first.frame:
        return first.value
    if frame >= last.frame:
        return last.value
    frames = [key.frame for key in keys]
    i = bisect_right(frames, frame) - 1  # keys[i].frame <= frame < keys[i + 1].frame
    left, right = keys[i], keys[i + 1]
    t = (frame - left.frame) / (right.frame - left.frame)
    if left.interp == "smooth":
        t = t * t * (3.0 - 2.0 * t)
    return left.value + (right.value - left.value) * t
