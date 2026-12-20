"""The target side of the semantic correspondence groups (AD-051 §6 item 2, design §6.1a): which of the character's
lip / lid areas a point lies in, from his own lip line and lid margins (the proposer's contours). The source side - the
fixed table of which MediaPipe landmark belongs to which group - is `mirai.face_mapping.GROUPS` (the profile's scheme).

Rule (`constraint_probe.target_groups`, measured there for vertices; here for one point): near the mouth (within twice
the lip line's half width of its centre, frontal xy) and inside its x span, a point above the mid line between the
upper and the lower lip polyline is ``lip_upper``, below it ``lip_lower``; near an eye (within 1.6 eye radii of its
centre) and inside the lid margin's x span, above / below the mid line of the two lid polylines is ``lid_upper_<s>`` /
``lid_lower_<s>`` (s = R for the eye on -x). Anything else: None. `PROVISIONAL` reach values (the probe's).
"""

from __future__ import annotations

import numpy as np

LIP_REACH = 2.0
EYE_REACH = 1.6


def _side(p, poly_a, poly_b, xs_lo, xs_hi) -> int:
    """+1 above / -1 below the mid line of two polylines (frontal y), 0 outside [xs_lo, xs_hi]."""
    a = poly_a[np.argsort(poly_a[:, 0])]
    b = poly_b[np.argsort(poly_b[:, 0])]
    if not xs_lo <= p[0] <= xs_hi:
        return 0
    mid = 0.5 * (np.interp(p[0], a[:, 0], a[:, 1]) + np.interp(p[0], b[:, 0], b[:, 1]))
    return int(np.sign(p[1] - mid))


def target_group(p, contours: dict) -> str | None:
    """The lip / lid area of the object-space point `p` (module docstring), None outside them."""
    p = np.asarray(p, dtype=np.float64)
    lips = contours["lips"]
    xs = np.r_[lips["upper"][:, 0], lips["lower"][:, 0]]
    c = np.r_[lips["upper"], lips["lower"]].mean(0)
    if np.linalg.norm((p - c)[:2]) < 0.5 * np.ptp(xs) * LIP_REACH:
        side = _side(p, lips["upper"], lips["lower"], xs.min(), xs.max())
        if side > 0:
            return "lip_upper"
        if side < 0:
            return "lip_lower"
    for s in "RL":
        e = contours[f"eye_{s}"]
        xs = np.r_[e["upper"][:, 0], e["lower"][:, 0]]
        if np.linalg.norm(p - e["centre"]) < EYE_REACH * e["radius"]:
            side = _side(p, e["upper"], e["lower"], xs.min(), xs.max())
            if side > 0:
                return f"lid_upper_{s}"
            if side < 0:
                return f"lid_lower_{s}"
    return None
