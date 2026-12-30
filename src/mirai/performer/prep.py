"""The performer side of a take (AD-053 §4, §6.1, §6.2): each frame un-projected, head motion out, jaw out - in the
performer's own aligned space (cm, x = subject's left, y up, z toward the viewer).

The steps are the Face Mapping preview's (`face_retarget.take.shapes`, research doc §5.3), split so a whole take can be
prepared against one stored neutral: the depth calibration `k` and the neutral come from the ROM take's neutral range
(`calibrate`), every other frame - of the ROM take or a later take of the same performer - is un-projected with that
`k` and aligned to that neutral (`frame`). The jaw is the existing split (`face_retarget.jaw`: mandible landmarks,
rigid estimate, per-landmark participation, removal) against the neutral; an opening angle ≤ 0 removes nothing, as in
`retargeter.frame`. The facial transformation matrices are required (perspective un-projection; AD-053 §1.1).
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from ..face_retarget import canonical
from ..face_retarget import jaw as jaw_split
from ..face_retarget import source as mf

FACE = mf.FACE


class PrepError(ValueError):
    """A take the performer side cannot use; the message is the status line (German)."""


@dataclass(frozen=True)
class Frame:
    aligned: np.ndarray  # (468, 3) the frame, head motion out
    residual: np.ndarray  # (468, 3) the same with the jaw removed (what the expressions explain)
    jaw_deg: float  # the jaw's opening angle (positive = open)


@lru_cache(maxsize=1)
def _canon():
    C, T = canonical.load()
    return C, T, jaw_split.mandible_landmarks(C, T)


def lid_margin_points() -> np.ndarray:
    """The 32 points of the two lid margins (the eye holes' loops): weight 0 in the solve (lids have their own path)."""
    _C, T, _m = _canon()
    loops = mf.boundary_loops(T)
    return np.array(sorted(set(loops["eye_R"]) | set(loops["eye_L"])), dtype=np.int64)


def check_take(asset) -> None:
    if asset.matrix is None:
        raise PrepError(f"Darsteller: ›{asset.path.name}‹ hat keine Kopfmatrizen (mit analyze_video.py neu erzeugen)")


def _unproject(points_norm, matrix, resolution, k):
    C = _canon()[0]
    foc = mf.focal_px(resolution)
    return mf.unproject(points_norm, resolution, matrix, foc, k, C)


#: the head alignment's anchors are Face Mapping's (`source.STABLE`), but its six forehead points (10, 151, 9, 8, 162,
#: 389) count only where they stay put. Raised or lowered brows move them, and the alignment then tipped the whole face
#: to follow - Manu 2026-12-27: „Der Kopf scheint immer noch leicht nach vorn zu kippen auch zB bei Brauen hoch“
#: (3 mm of forehead lift moved the chin 0.7 mm). Left out entirely, the alignment loses its lever above the eyes
#: (more pitch error from MediaPipe's depth), so they keep a weight that falls off with their distance after a first
#: alignment without them: e^-(d/FOREHEAD_SIGMA_CM)² (0.3 mm noise keeps ~90 %, 2 mm of brow lift ~2 %).
FOREHEAD_ANCHORS = (10, 151, 9, 8, 162, 389)
FOREHEAD_SIGMA_CM = 0.1  # PROVISIONAL
ANCHORS = {i: w for i, w in mf.STABLE.items() if i not in FOREHEAD_ANCHORS}
_A_IDX = np.array(list(ANCHORS))
_A_W = np.array(list(ANCHORS.values()))
_F_IDX = np.array(FOREHEAD_ANCHORS)
_F_W = np.array([mf.STABLE[i] for i in FOREHEAD_ANCHORS])


def _align(P: np.ndarray, ref: np.ndarray) -> np.ndarray:
    """P onto `ref` (similarity): first without the forehead anchors, then with them weighted by how well they fit."""
    first = mf.apply(mf.similarity(P[_A_IDX], ref[_A_IDX], _A_W), P)
    d = np.linalg.norm(first[_F_IDX] - ref[_F_IDX], axis=1)
    idx = np.concatenate([_A_IDX, _F_IDX])
    w = np.concatenate([_A_W, _F_W * np.exp(-(d / FOREHEAD_SIGMA_CM) ** 2)])
    return mf.apply(mf.similarity(P[idx], ref[idx], w), P)


def calibrate(points: np.ndarray, matrices: np.ndarray, resolution, neutral_rows) -> tuple[float, np.ndarray]:
    """(k, neutral (468, 3)) from the neutral rows of a take (non-empty, all with a face)."""
    rows = [int(r) for r in neutral_rows]
    if not rows:
        raise PrepError("Darsteller: kein Bild mit Gesicht im neutralen Bereich")
    C = _canon()[0]
    res = tuple(int(v) for v in resolution)
    foc = mf.focal_px(res)
    k = float(np.mean([mf.calibrate_depth(points[i][:FACE], res, matrices[i], foc, C, C) for i in rows]))
    if not np.isfinite(k) or k <= 0.0:
        raise PrepError("Darsteller: Tiefe nicht kalibrierbar (neutralen Bereich prüfen)")
    first = np.mean([_align(_unproject(points[i], matrices[i], res, k), C) for i in rows], axis=0)
    base = _align(first, C)
    neutral = np.mean([_align(_unproject(points[i], matrices[i], res, k), base) for i in rows], axis=0)
    return k, _align(neutral, base)


def aligned(points_norm: np.ndarray, matrix: np.ndarray, resolution, k: float, neutral: np.ndarray) -> np.ndarray:
    """(468, 3) one frame in the neutral's space: head motion out, the jaw's opening kept."""
    return _align(_unproject(points_norm, matrix, tuple(int(v) for v in resolution), k), neutral)


def frame(points_norm: np.ndarray, matrix: np.ndarray, resolution, k: float, neutral: np.ndarray) -> Frame:
    """One frame against the stored calibration."""
    _C, T, mandible = _canon()
    S = aligned(points_norm, matrix, resolution, k, neutral)
    angle, R, t = jaw_split.estimate(neutral, S, mandible)
    residual = S
    if angle > 0.0:
        w = jaw_split.participation(neutral, S, R, t, T)
        residual = jaw_split.remove(S, R, t, w)
    return Frame(S, residual, float(angle))


def noise(points: np.ndarray, matrices: np.ndarray, resolution, k: float, neutral: np.ndarray,
          neutral_rows) -> np.ndarray:
    """(468,) per-point rms of the jaw-removed neutral frames about the neutral (the gap view's unit, §5.7)."""
    acc = np.zeros(FACE)
    rows = [int(r) for r in neutral_rows]
    for i in rows:
        d = frame(points[i], matrices[i], resolution, k, neutral).residual - neutral
        acc += (d * d).sum(1)
    return np.sqrt(acc / max(len(rows), 1))
