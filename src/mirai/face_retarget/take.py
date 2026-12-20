"""A face-mesh take (AD-050 `.facemesh.npz`, already loaded by `mirai.media.face_mesh`) as source shapes for the
preview (AD-051 §5 "Preview"): a neutral from a frame range (averaged) and any frames, in aligned source space (cm).

The spike's `run_spike.main` path for ``--facemesh`` (research doc §5.3): with matrices each frame is un-projected
perspectively (MediaPipe's 63° vertical field of view), the depth calibration `k` comes from the neutral frames; without
matrices the orthographic "Frei" shapes are used and `k` is fitted on the neutral (`_real_states`). Then everything is
aligned to the canonical face and the frames to the neutral (head motion out). The frame numbers are session state of
the room, never part of the profile.
"""

from __future__ import annotations

import numpy as np

from . import source as mf


def _cal(P, ref, k):
    P = mf.align_to(P, ref)
    c = P.mean(0)
    P[:, 2] = c[2] + (P[:, 2] - c[2]) * k
    return mf.align_to(P, ref)


def shapes(points, matrices, resolution, neutral_rows, rows, canonical, vfov_deg=mf.MEDIAPIPE_VERTICAL_FOV_DEG):
    """(neutral (468, 3), [shape (468, 3) per row of `rows`]). `points`: the take's (N, ≥468, 3) normalized landmarks,
    `matrices`: (N, 4, 4) or None, `neutral_rows`: the rows averaged into the neutral (non-empty)."""
    neutral_rows = list(neutral_rows)
    if not neutral_rows:
        raise ValueError("no neutral frame")
    C = canonical
    res = tuple(int(v) for v in resolution)
    if matrices is not None:
        foc = mf.focal_px(res, vfov_deg)
        k = float(np.mean([mf.calibrate_depth(points[i], res, matrices[i], foc, C, C) for i in neutral_rows]))
        un = lambda i: mf.unproject(points[i], res, matrices[i], foc, k, C)  # noqa: E731
        neutral = np.mean([mf.align_to(un(i), C) for i in neutral_rows], axis=0)
        base = mf.align_to(neutral, C)
        N = _cal(base, C, 1.0)
        return N, [_cal(un(i), N, 1.0) for i in rows]
    frei = lambda i: mf.frei(points[i], res)  # noqa: E731
    neutral = np.mean([mf.align_to(frei(i), C) for i in neutral_rows], axis=0)
    base = mf.align_to(neutral, C)
    k = mf.depth_scale(base, C)
    N = _cal(base, C, k)
    return N, [_cal(frei(i), N, k) for i in rows]
