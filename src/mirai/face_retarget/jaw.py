"""Jaw separation: the character's own jaw rig does the articulation, the transfer only the soft tissue (AD-051 §6
item 4: an invariant - the whole rigid jaw is always removed from the source and given to the jaw control).

Promoted unchanged from `experiments/face_retargeting_spike/jaw.py` (A-1, Manu 2026-12-20); the fixed weight maps the
spike kept for its comparison (`weights_by_height`, `weights`) stay there.

1. ``estimate``: the rigid motion of MediaPipe's mandible landmarks (the outline below the mouth corners and the chin)
   between the neutral and the frame, after head motion is removed -> opening angle about the x axis.
2. ``remove``: that rigid motion taken out of the source frame with the measured per-landmark share
   (`participation`) -> the residual frame.
3. The residual goes through the normal transfer; Gollum's jaw control is set to angle / its captured open angle;
   Mirai evaluates morph first, skin second (AD-028 §5.1), so the final surface is LBS_jaw(base + residual morph).
"""

from __future__ import annotations

import math

import numpy as np

from . import source as mf


def mandible_landmarks(C: np.ndarray, T_mp: np.ndarray, half_width: float = 3.5) -> np.ndarray:
    """The chin: outline landmarks clearly below the mouth corners and within `half_width` cm of the midline, plus
    175 / 199 / 200. The skin over the jaw angle follows the bone only partly (masseter, cheek), the chin almost
    rigidly, so the chin alone gives the better opening angle (`PROVISIONAL`)."""
    oval = mf.boundary_loops(T_mp)["oval"]
    y_corner = C[[mf.MOUTH_OUT["R"], mf.MOUTH_OUT["L"]], 1].mean()
    low = [i for i in oval if C[i, 1] < y_corner - 1.0 and abs(C[i, 0]) < half_width]
    return np.array(sorted(set(low) | {175, 199, 152, 200}))


def kabsch(A, B):
    ca, cb = A.mean(0), B.mean(0)
    U, _, Vt = np.linalg.svd((B - cb).T @ (A - ca))
    d = np.sign(np.linalg.det(U @ Vt))
    R = U @ np.diag([1, 1, d]) @ Vt
    return R, cb - R @ ca


def estimate(S0: np.ndarray, S1: np.ndarray, idx: np.ndarray):
    """(angle_deg about +x (positive = opening), R, t) of the mandible landmarks S0[idx] -> S1[idx]."""
    R, t = kabsch(S0[idx], S1[idx])
    angle = math.degrees(math.atan2(R[2, 1], R[1, 1]))
    return angle, R, t


def participation(S0: np.ndarray, S1: np.ndarray, R: np.ndarray, t: np.ndarray, T_mp: np.ndarray,
                  smooth_steps: int = 0) -> np.ndarray:
    """How much each landmark actually moved *with* the jaw in this frame: its displacement projected onto the
    rigid jaw motion at that point, clamped to 0..1, 0 above the subnasale (near the hinge the jaw motion is too
    small to measure). No smoothing by default: it can only lower w (never amplify), and at the lip line it eroded
    the lower lip to 0.84 (2 steps), leaving 0.8 cm of jaw in the residual at 25°; pixel noise only changes w by
    noise / jaw arc and cannot make a residual longer than the displacement. Removing w·(jaw motion) never makes a displacement longer, so a
    point that did not follow the jaw cannot be thrown the other way - the failure of every fixed weight map
    (research doc §6.3: a fixed map that disagrees with the face by Δw leaves Δw × the jaw's arc, centimetres)."""
    d = S1 - S0
    j = (S0 @ R.T + t) - S0
    jj = (j * j).sum(1)
    w = np.where(jj > 1e-4 * jj.max(), (d * j).sum(1) / np.maximum(jj, 1e-30), 0.0)
    w = np.clip(w, 0.0, 1.0)
    w[S0[:, 1] > S0[mf.SUBNASALE, 1]] = 0.0
    if smooth_steps <= 0:
        return w  # the edge table below costs more than the rest of a frame
    E = np.unique(np.sort(np.concatenate([T_mp[:, [0, 1]], T_mp[:, [1, 2]], T_mp[:, [2, 0]]]), 1), axis=0)
    deg = np.bincount(E.ravel(), minlength=len(w)).astype(float)
    for _ in range(smooth_steps):
        acc = np.zeros_like(w)
        np.add.at(acc, E[:, 0], w[E[:, 1]])
        np.add.at(acc, E[:, 1], w[E[:, 0]])
        w = np.minimum(w, 0.5 * w + 0.5 * acc / np.maximum(deg, 1))  # smoothing may only lower w: never amplify
    return w


def remove(S1: np.ndarray, R: np.ndarray, t: np.ndarray, w: np.ndarray) -> np.ndarray:
    """Undo the rigid jaw motion with per-landmark weights (linear blend of identity and the inverse)."""
    back = (S1 - t) @ R  # R⁻¹·(x − t) for row vectors
    return S1 + w[:, None] * (back - S1)


def gollum_fraction(angle_deg: float, open_deg: float) -> float:
    """Same angle as the performer, as a fraction of Gollum's captured open pose (`PROVISIONAL`: other mappings - same
    mouth opening relative to face height, a gain - are an artistic choice, research doc §11)."""
    return angle_deg / open_deg if open_deg else 0.0


def skin(X: np.ndarray, M: np.ndarray, t: np.ndarray) -> np.ndarray:
    return np.einsum("vij,vj->vi", M, X) + t


def pull_back(Y: np.ndarray, M: np.ndarray, t: np.ndarray) -> np.ndarray:
    """The rest-space input whose skinning is Y (AD-045 §2.1: LBS is affine per point, M⁻¹·(Y − t))."""
    return np.einsum("vij,vj->vi", np.linalg.inv(M), Y - t)
