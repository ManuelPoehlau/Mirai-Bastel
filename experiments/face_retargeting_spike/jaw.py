"""Jaw separation: the character's own jaw rig does the articulation, the transfer only the soft tissue.

1. ``estimate``: the rigid motion of MediaPipe's mandible landmarks (the outline below the mouth corners and the chin)
   between the neutral and the frame, after head motion is removed -> opening angle about the x axis.
2. ``remove``: that rigid motion taken out of the source frame with a jaw weight map on MediaPipe's topology
   (`weights`, a one-time asset; here a smooth band between the lips, `PROVISIONAL`) -> the residual frame.
3. The residual goes through the normal transfer; Gollum's jaw control is set to angle / its captured open angle;
   Mirai evaluates morph first, skin second (AD-028 §5.1), so the final surface is LBS_jaw(base + residual morph).
"""

from __future__ import annotations

import math

import numpy as np

import mediapipe_face as mf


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


def weights(C: np.ndarray) -> np.ndarray:
    """Jaw weight per MediaPipe landmark: 0 above the inner upper lip, 1 below the inner lower lip, smooth between
    (deliberately simpler than the synthetic generator's band so the synthetic test is not self-fulfilling)."""
    y_up, y_lo = C[mf.UPPER_LIP_IN, 1], C[mf.LOWER_LIP_IN, 1]
    x = np.clip((y_up - C[:, 1]) / (y_up - y_lo + 0.8), 0, 1)
    return x * x * (3 - 2 * x)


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
