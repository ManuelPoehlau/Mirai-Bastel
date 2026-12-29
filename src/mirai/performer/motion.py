"""Frame suggestions from the measured face motion, for the movements MediaPipe's scores do not see (AD-053 §6.1 step
4, §21.1, 2026-12-29).

MediaPipe's classifier stays at ~0 for `cheekPuff`, `cheekSquint` and `noseSneer` (measured on a ROM take: never above
0.003, every other movement above 0.5), so the frame of its „peak“ is noise - Manu 2026-12-29: „Das falsche Bild /Frame
für CheekPuff war zB falsch gewählt, dadurch wurde jetzt auch ein falsche morphtarget erstellt“. The face mesh itself
moves, so here each of the three has one plain distance on the aligned face:

- `noseSneer`   how far the nose wings go up;
- `cheekSquint` how far the cheeks go up;
- `cheekPuff`   how far the cheeks bulge out along their own normal, only while the lips are closed, less what the mouth
  corners go down: a pout pushes the cheeks out just as far (4-5 mm here) but pulls the corners down with it.

A peak under the movement's minimum is „not found“, never a guess. Numbers `PROVISIONAL`: tuned on **one** person, and
that take holds no real cheek puff - it says what a puff is not (a pout), never that a real one passes.

The whole take is aligned in one NumPy pass (~1700 frames in a few hundredths of a second), without the jaw split: a
suggestion does not need it, the profile's own build does it properly for the picked frame.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..face_retarget import source as mf
from . import prep
from .vocabulary import BY_KEY, INDEX, NAMES

#: a score peak below this says nothing (the three above never pass 0.003, the weakest real one reached 0.5)
MIN_SCORE = 0.1  # PROVISIONAL
#: how many frames stand in for the neutral look while the artist has not set the range: MediaPipe's calmest ones
CALM_FRAMES = 30
#: two candidates are at least this far apart
APART_FRAMES = 25
CANDIDATES = 4
LIPS_CLOSED_CM = 0.3

_WINGS = (48, 278, 64, 294, 98, 327)
_CHEEKS_UP = (50, 280, 117, 346, 118, 347)
_CHEEKS_OUT = (205, 425, 187, 411, 207, 427, 50, 280)
_LIP_INNER = (13, 14)
_CORNERS = (61, 291)

#: movement -> the least motion (cm) that counts as found
MIN_CM = {"cheekPuff": 0.35, "cheekSquint": 0.25, "noseSneer": 0.3}  # PROVISIONAL
MEASURED = tuple(MIN_CM)
#: other movements that also push the cheeks out: a frame MediaPipe names one of these is not offered as a cheek puff
_PUFF_RIVALS = ("mouthShrugLower", "mouthFrown", "mouthSmile", "mouthStretch", "mouthFunnel", "mouthDimple",
                "mouthLeft", "mouthRight", "mouthUpperUp", "mouthLowerDown")
RIVAL_SCORE = 0.5  # PROVISIONAL


@dataclass(frozen=True)
class Found:
    """The search for one movement: `candidates` = (source frame, motion in cm), best first; `sure` = the best one
    passes the movement's minimum."""

    candidates: tuple = ()
    sure: bool = False

    @property
    def frame(self) -> int | None:
        return self.candidates[0][0] if self.sure else None


def calm_rows(scores: np.ndarray, usable: np.ndarray) -> np.ndarray:
    """The rows with the least expression by MediaPipe's own scores - the stand-in neutral look."""
    activity = np.where(usable, np.nansum(scores, axis=1), np.inf)
    order = np.argsort(activity, kind="stable")[:CALM_FRAMES]
    return np.sort(order[np.isfinite(activity[order])])


def aligned(points: np.ndarray, matrices: np.ndarray, resolution, k: float, neutral: np.ndarray) -> np.ndarray:
    """(F, 468, 3) every frame in face space, head motion out: `prep.frame`'s un-projection and similarity (its first
    pass, without the forehead anchors) for all frames at once."""
    C = prep._canon()[0]
    W, H = (int(v) for v in resolution)
    foc = mf.focal_px((W, H))
    n = np.asarray(points[:, :prep.FACE], dtype=np.float64)
    M = np.asarray(matrices, dtype=np.float64)
    d0 = -(M[:, 2, :3] @ C.mean(0) + M[:, 2, 3])
    z = n[..., 2] - n[..., 2].mean(axis=1, keepdims=True)
    depth = d0[:, None] * (1.0 + z * W / foc * k)
    P = np.stack([(n[..., 0] * W - W / 2) * depth / foc, -(n[..., 1] * H - H / 2) * depth / foc, -depth], axis=-1)
    idx, w = prep._A_IDX, prep._A_W / prep._A_W.sum()
    A, B = P[:, idx], neutral[idx]
    ca, cb = np.einsum("i,fij->fj", w, A), w @ B
    A0, B0 = A - ca[:, None], B - cb
    U, S, Vt = np.linalg.svd(np.einsum("ij,i,fik->fjk", B0, w, A0))
    sign = np.sign(np.linalg.det(U @ Vt))
    U = U * np.stack([np.ones_like(sign), np.ones_like(sign), sign], axis=-1)[:, None, :]
    S = S * np.stack([np.ones_like(sign), np.ones_like(sign), sign], axis=-1)
    R = U @ Vt
    s = S.sum(1) / np.einsum("i,fij->f", w, A0 ** 2)
    return s[:, None, None] * np.einsum("fij,fkj->fki", R, P - ca[:, None]) + cb


def _normals(neutral: np.ndarray) -> np.ndarray:
    T = prep._canon()[1]
    fn = np.cross(neutral[T[:, 1]] - neutral[T[:, 0]], neutral[T[:, 2]] - neutral[T[:, 0]])
    out = np.zeros_like(neutral)
    for c in range(3):
        np.add.at(out, T[:, c], fn)
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)


def _peaks(values: np.ndarray, frames: np.ndarray) -> tuple:
    out = []
    for r in np.argsort(-values, kind="stable"):
        if not np.isfinite(values[r]) or values[r] <= 0.0:
            break
        if all(abs(int(frames[r]) - f) >= APART_FRAMES for f, _v in out):
            out.append((int(frames[r]), float(values[r])))
            if len(out) == CANDIDATES:
                break
    return tuple(out)


def search(asset, scores: np.ndarray, usable: np.ndarray, neutral_rows=None) -> dict:
    """{movement key: `Found`} for `MEASURED`. `usable`: the rows a suggestion may name (a face, outside the neutral
    range); `neutral_rows`: the artist's neutral range, None = the calmest frames stand in. {} when the take cannot be
    measured (no head matrices, no calm face)."""
    if asset.matrix is None:
        return {}
    face = np.asarray(asset.face, dtype=bool)
    rows = calm_rows(scores, face) if neutral_rows is None else np.asarray(neutral_rows, dtype=np.int64)
    if not len(rows):
        return {}
    try:
        k, N = prep.calibrate(asset.points, asset.matrix, asset.resolution, rows)
    except (prep.PrepError, np.linalg.LinAlgError):
        return {}
    at = np.flatnonzero(face & usable)
    if not len(at):
        return {}
    try:
        S = aligned(asset.points[at], asset.matrix[at], asset.resolution, k, N)
    except np.linalg.LinAlgError:
        return {}
    D = S - N
    normals = _normals(N)
    gap = np.linalg.norm(S[:, _LIP_INNER[0]] - S[:, _LIP_INNER[1]], axis=1)
    rest_gap = float(np.linalg.norm(N[_LIP_INNER[0]] - N[_LIP_INNER[1]]))
    puff = np.einsum("fij,ij->fi", D[:, _CHEEKS_OUT], normals[list(_CHEEKS_OUT)]).mean(1)
    puff = puff - np.maximum(0.0, -D[:, _CORNERS, 1].mean(1))
    rival = np.nan_to_num(scores[at][:, [INDEX[n] for key in _PUFF_RIVALS for n in BY_KEY[key].names]]).max(1)
    puff = np.where((gap <= rest_gap + LIPS_CLOSED_CM) & (rival < RIVAL_SCORE), puff, -np.inf)
    values = {"cheekPuff": puff, "cheekSquint": D[:, _CHEEKS_UP, 1].mean(1), "noseSneer": D[:, _WINGS, 1].mean(1)}
    frames = np.asarray(asset.frame)[at]
    out = {}
    for key, v in values.items():
        peaks = _peaks(v, frames)
        out[key] = Found(peaks, bool(peaks) and peaks[0][1] >= MIN_CM[key])
    return out


assert set(MEASURED) <= set(BY_KEY) and all(n in NAMES for key in MEASURED for n in BY_KEY[key].names)
