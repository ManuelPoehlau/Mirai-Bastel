"""The performer's own lid range (AD-053 §23.1): how far each eye stands open at rest, when shut and when wide, measured on
the range-of-motion take, and the lid value of a frame inside that range. Pure; constants `PROVISIONAL`.

The unit is the CSV's raw lid opening (lid gap / eye width, `track_csv.EyeColumns.raw_open`). A lid slider's 100 % turns
the lid over the whole neutral gap, so a frame's value is its share of the performer's neutral gap - positive toward shut,
negative (wider) in the same unit: eyes 1.5 times as open as at rest give -50 %.
"""

from __future__ import annotations

import numpy as np

SIDES = ("L", "R")
META_KEY = "lids"  # in the performer profile's meta: {"L": [neutral, closed, wide], "R": [...]}
REST_ZONE = 0.10  # up to this share of the way to shut counts as the neutral look
SHUT_AT = 0.90  # from here on the eye is shut (the landmarks rarely meet)
WIDE_ZONE = 0.06  # the same dead zone on the wide side
SHUT_PERCENTILE, WIDE_PERCENTILE = 1.0, 99.5
#: a take without a blink / without wide eyes: the range is assumed
NO_BLINK, ASSUMED_CLOSED = 0.5, 0.05
NO_WIDE, ASSUMED_WIDE = 1.15, 1.35
USUAL = (0.75, 1.33)  # how far the neutral range may lie from the take's usual opening


def measure(raw_open: dict | None, face: np.ndarray, neutral_rows: np.ndarray) -> dict | None:
    """{side: [neutral, closed, wide]} of the take; None when its CSV holds no raw opening for both eyes."""
    if raw_open is None:
        return None
    seen = np.nan_to_num(np.asarray(face, dtype=np.float64), nan=0.0) >= 0.5
    out = {}
    for side in SIDES:
        raw = np.asarray(raw_open[side], dtype=np.float64)
        rest = raw[neutral_rows]
        rest = rest[np.isfinite(rest)]
        every = raw[seen & np.isfinite(raw)]
        if not len(rest) or not len(every):
            return None
        neutral = float(np.median(rest))
        # a neutral range that caught a blink or a squint would shift every value: then the take's usual opening counts
        usual = float(np.median(every[every > 0.5 * np.percentile(every, 75.0)])) if every.max() > 0.0 else 0.0
        if not USUAL[0] * usual <= neutral <= USUAL[1] * usual:
            neutral = usual
        if neutral <= 1e-3:
            return None
        closed, wide = (float(x) for x in np.percentile(every, (SHUT_PERCENTILE, WIDE_PERCENTILE)))
        if closed > NO_BLINK * neutral:
            closed = ASSUMED_CLOSED * neutral
        if wide < NO_WIDE * neutral:
            wide = ASSUMED_WIDE * neutral
        out[side] = [round(neutral, 4), round(closed, 4), round(wide, 4)]
    return out


def checked(raw) -> dict | None:
    """The range as a profile's meta carries it, None when it is missing or broken."""
    try:
        out = {side: tuple(float(x) for x in raw[side]) for side in SIDES}
    except (TypeError, KeyError, ValueError):
        return None
    for v in out.values():
        if len(v) != 3 or not all(np.isfinite(v)) or not v[1] < v[0] < v[2]:
            return None
    return out


def of_profile(profile) -> dict | None:
    return None if profile is None else checked(profile.meta.get(META_KEY))


def closing(raw: np.ndarray, rng: tuple) -> np.ndarray:
    """The lid fraction of each opening: 0 at rest, 1 shut, negative = wider than at rest."""
    neutral, closed, wide = rng
    c = (neutral - np.maximum(raw, 0.0)) / (neutral - closed)
    lowest = (neutral - wide) / (neutral - closed)
    shut = np.clip((c - REST_ZONE) / (SHUT_AT - REST_ZONE), 0.0, 1.0)
    open_ = np.minimum(np.maximum(c, lowest) + WIDE_ZONE, 0.0)
    return np.where(c >= 0.0, shut, open_)


def without_follow(fraction: np.ndarray, pitch: np.ndarray, follow: tuple, closed_degrees: float) -> np.ndarray:
    """The slider fraction that shows `fraction` on a lid that also follows the gaze (`lid_controls.follow_angle`: the follow
    turn is scaled by `1 - max(f, 0)`): the performer's tracked lid already holds the lowering of a look down, so what
    the character adds by itself comes off."""
    up, down = follow
    if closed_degrees <= 1e-6 or (up == 0.0 and down == 0.0):
        return fraction
    share = np.clip(-np.where(pitch > 0.0, up, down) * pitch / closed_degrees, -0.9, 0.9)
    left = fraction - share
    return np.where(left >= 0.0, left / (1.0 - share), left)
