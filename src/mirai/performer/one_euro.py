"""The source filter (AD-053 E-b, §6.2): a One-Euro filter (Casiez, Roussel, Vogel 2012) on the landmarks of a whole
take, offline - run forward and backward over the real frame times and averaged, so the result has no lag.

Works in image pixels (x·W, y·H, z·W) so the parameters do not depend on the video's size: the cutoff per frame is
``min_cutoff + beta · speed`` with the speed of each landmark in px/s (low-pass filtered with ``d_cutoff``). A frame
without a face, or a gap longer than `GAP_FACTOR` median intervals, starts the filter fresh: nothing is smeared across a
lost face. Defaults `PROVISIONAL` (AD-053 §5.2: the profile records them in its solve settings).
"""

from __future__ import annotations

import math

import numpy as np

MIN_CUTOFF_HZ = 1.0
BETA = 0.05  # 1/px: 30 px/s of motion raise the cutoff by 1.5 Hz
D_CUTOFF_HZ = 1.0
GAP_FACTOR = 1.5


def _alpha(cutoff, dt):
    tau = 1.0 / (2.0 * math.pi * cutoff)
    return 1.0 / (1.0 + tau / dt)


def _pass(px: np.ndarray, t_s: np.ndarray, rows: np.ndarray, gap_s: float, min_cutoff: float, beta: float,
          d_cutoff: float, tick=None) -> np.ndarray:
    out = np.empty_like(px)
    prev = None
    prev_t = 0.0
    dx_hat = None
    for n, r in enumerate(rows):
        if tick is not None and n % 64 == 0:
            tick(n)
        x = px[r]
        t = float(t_s[r])
        dt = abs(t - prev_t)
        if prev is None or dt <= 0.0 or dt > gap_s:
            prev, dx_hat = x.copy(), np.zeros(len(x))
            out[r] = x
            prev_t = t
            continue
        dx = np.linalg.norm(x - prev, axis=1) / dt
        dx_hat = dx_hat + _alpha(d_cutoff, dt) * (dx - dx_hat)
        cutoff = min_cutoff + beta * dx_hat
        tau = 1.0 / (2.0 * math.pi * cutoff)
        a = (1.0 / (1.0 + tau / dt))[:, None]
        prev = prev + a * (x - prev)
        out[r] = prev
        prev_t = t
    return out


def filter_take(points: np.ndarray, t_ms: np.ndarray, face: np.ndarray, resolution, median_dt_ms: float,
                min_cutoff: float = MIN_CUTOFF_HZ, beta: float = BETA, d_cutoff: float = D_CUTOFF_HZ,
                progress=None) -> np.ndarray:
    """(N, L, 3) float32: `points` (normalized landmarks) filtered forward and backward and averaged; rows without a
    face are returned unchanged. `progress(fraction)` is called along the way (from the calling thread)."""
    points = np.asarray(points)
    w, h = (float(v) for v in resolution)
    scale = np.array([w, h, w])
    px = points.astype(np.float64) * scale
    rows = np.nonzero(np.asarray(face, dtype=bool))[0]
    out = points.astype(np.float32, copy=True)
    if not len(rows):
        return out
    t_s = np.asarray(t_ms, dtype=np.float64) / 1000.0
    gap_s = GAP_FACTOR * max(float(median_dt_ms), 1e-3) / 1000.0
    n = len(rows)
    tick = (lambda half: (lambda k: progress((half * n + k) / (2 * n)))) if progress is not None else (lambda half: None)
    fwd = _pass(px, t_s, rows, gap_s, min_cutoff, beta, d_cutoff, tick(0))
    bwd = _pass(px, t_s, rows[::-1], gap_s, min_cutoff, beta, d_cutoff, tick(1))
    if progress is not None:
        progress(1.0)
    out[rows] = (0.5 * (fwd[rows] + bwd[rows]) / scale).astype(np.float32)
    return out
