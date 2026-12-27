"""Synthetic performer takes for the AD-053 slice-1 tests: MediaPipe's canonical face (no person) with analytic
expression fields, posed, projected with MediaPipe's 63° pinhole and written as a ``mirai-face-mesh/1`` file plus the
``mirai-face-track/0`` CSV beside it (ARKit score columns). Nothing here is anyone's face."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import numpy as np

import tests._bootstrap  # noqa: F401

from mirai.face_retarget import canonical
from mirai.face_retarget import source as mf
from mirai.performer import profile as pf
from mirai.performer.vocabulary import INDEX, MOVEMENTS, NAMES

W, H = 640, 480
DISTANCE = 50.0
FPS = 30.0


def canon():
    return canonical.load()


def _rot(yaw: float, pitch: float, roll: float) -> np.ndarray:
    cy, sy, cp, sp, cr, sr = (math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch), math.cos(roll),
                              math.sin(roll))
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
    rz = np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]])
    return ry @ rx @ rz


def project(P: np.ndarray, R: np.ndarray, t: np.ndarray):
    """(points (478, 3) normalized landmarks, matrix (4, 4)) of the face `P` (468, 3) posed by R, t."""
    foc = mf.focal_px((W, H))
    cam = P @ R.T + t
    depth = -cam[:, 2]
    x = (W / 2 + foc * cam[:, 0] / depth) / W
    y = (H / 2 - foc * cam[:, 1] / depth) / H
    d0 = float(np.mean(depth))
    z = (depth - d0) * (foc / d0) / W
    pts = np.zeros((478, 3), np.float32)
    pts[:468] = np.stack([x, y, z], 1)
    pts[468:] = pts[[468 - 1] * 10]
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = R, t
    return pts, M.astype(np.float32)


def fields(seed: int = 7, quiet_anchors: bool = True) -> np.ndarray:
    """(33, 468, 3) a smooth synthetic displacement per name, inside its mask (cm, ~0.3-0.5 cm peak); with
    `quiet_anchors` zero on the head-alignment points and the chin."""
    C, _T = canon()
    rng = np.random.default_rng(seed)
    out = np.zeros((len(NAMES), 468, 3))
    for m in MOVEMENTS:
        base = pf.mask(m.names[0]) if not m.paired else np.maximum(pf.mask(m.names[0]), pf.mask(m.names[1]))
        core = np.nonzero(base > 0.99)[0]
        g = np.zeros((468, 3))
        for _ in range(3):
            c = C[rng.choice(core)]
            d = rng.normal(size=3)
            d *= rng.uniform(0.25, 0.45) / np.linalg.norm(d)
            g += np.exp(-((C - c) ** 2).sum(1) / (2 * 1.2 ** 2))[:, None] * d
        for n in m.names:
            out[INDEX[n]] = g * pf.mask(n)[:, None]
    if quiet_anchors:  # the alignment points and the chin stay put: the measurement is then the field itself
        out[:, anchor_points()] = 0.0
    return out


def anchor_points() -> np.ndarray:
    from mirai.face_retarget import jaw as jaw_split

    C, T = canon()
    return np.array(sorted(set(mf.STABLE) | set(jaw_split.mandible_landmarks(C, T).tolist())))


def closed_sneer() -> np.ndarray:
    """(468, 3) a sneer that lifts the nose and both lips together: the lips stay closed (the inner-lip gaps do not
    change), as in Manu's ROM sneer (Praxistest 2026-12-27)."""
    C, _T = canon()
    centre = C[[2, 0]].mean(0)  # between the nose tip's base and the upper lip
    g = np.zeros((468, 3))
    g[:, 1] = 0.35 * np.exp(-((C[:, :2] - centre[:2]) ** 2).sum(1) / (2 * 1.6 ** 2))
    from mirai.performer.solver import LIP_PAIRS

    for u, lo in LIP_PAIRS:  # exactly closed: the lower lip goes up as far as the upper one above it
        g[lo] = g[u]
    g[anchor_points()] = 0.0
    return g


def lip_gaps(X: np.ndarray) -> np.ndarray:
    """(…, 9) the vertical inner-lip gaps (upper minus lower y) of (…, 468, 3)."""
    from mirai.performer.solver import LIP_PAIRS

    up, lo = (list(v) for v in zip(*LIP_PAIRS))
    return X[..., up, 1] - X[..., lo, 1]


def jaw_open(P: np.ndarray, deg: float) -> np.ndarray:
    """The lower face turned about an axis near the ears (the AD-050 sample's jaw)."""
    p = P.copy()
    low = p[:, 1] < -2.5
    w = np.clip((-2.5 - p[:, 1]) / 2.0, 0.0, 1.0)[low]
    ang = math.radians(deg) * w
    y0, z0 = -1.0, -6.0
    dy, dz = p[low, 1] - y0, p[low, 2] - z0
    p[low, 1] = y0 + dy * np.cos(ang) - dz * np.sin(ang)
    p[low, 2] = z0 + dy * np.sin(ang) + dz * np.cos(ang)
    return p


def write_take(path: Path, faces: list, poses: list | None = None, scores: list | None = None,
               missing: set = frozenset(), with_matrix: bool = True) -> Path:
    """A ``.facemesh.npz`` (+ ``.csv`` when `scores` is given) of `faces` ((468, 3) each, aligned space)."""
    C, T = canon()
    n = len(faces)
    pts = np.full((n, 478, 3), np.nan, np.float32)
    mats = np.zeros((n, 4, 4), np.float32)
    face = np.ones(n, bool)
    for i, P in enumerate(faces):
        if i in missing:
            face[i] = False
            continue
        yaw, pitch, roll = poses[i] if poses is not None else (0.0, 0.0, 0.0)
        R = _rot(math.radians(yaw), math.radians(pitch), math.radians(roll))
        pts[i], mats[i] = project(P, R, np.array([0.0, 0.0, -DISTANCE]))
    t = np.arange(n) * (1000.0 / FPS)
    meta = {"schema": "mirai-face-mesh/1", "resolution": [W, H], "source": path.name.replace(".facemesh.npz", ".mp4")}
    arrays = dict(meta_json=np.frombuffer(json.dumps(meta).encode(), np.uint8), t_ms=t, frame=np.arange(n),
                  face=face.astype(np.uint8), points=pts, triangles=np.asarray(T, np.int32))
    if with_matrix:
        arrays["matrix"] = mats
    np.savez(path, **arrays)
    if scores is not None:
        csv_path = path.with_name(path.name[: -len(".facemesh.npz")] + ".csv")
        with open(csv_path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["t_ms", "frame", "face", *NAMES])
            for i in range(n):
                s = scores[i]
                w.writerow([f"{t[i]:.3f}", i, int(face[i]), *[("" if s is None else f"{s.get(nm, 0.0):.5f}")
                                                              for nm in NAMES]])
    return path


def rom_take(tmp: Path, seed: int = 7, noise_cm: float = 0.0, neutral_frames: int = 10, hold: int = 3,
             F: np.ndarray | None = None, warp=None):
    """(path, plan): a ROM take - `neutral_frames` neutral, then each movement held `hold` frames at full strength
    (pairs both sides at once), neutral between. `plan` maps movement key -> the middle frame of its hold; the CSV's
    score of a movement's names peaks there (0.8 on the other frames of the hold; the geometry is the same on all).
    `warp(key, P) -> P` changes a movement's held face (the tracker's own motion around it)."""
    C, _T = canon()
    F = fields(seed) if F is None else F
    rng = np.random.default_rng(seed + 1)
    faces, scores, poses = [], [], []
    plan = {}

    def add(P, s, pose=(0.0, 0.0, 0.0)):
        if noise_cm:
            P = P + rng.normal(scale=noise_cm, size=P.shape)
        faces.append(P)
        scores.append(s)
        poses.append(pose)

    for i in range(neutral_frames):
        add(C.copy(), {}, (2.0 * math.sin(i), 1.0 * math.cos(i), 0.0))
    for m in MOVEMENTS:
        D = sum(F[INDEX[n]] for n in m.names)
        for h in range(hold):
            amount = 1.0 if h == hold // 2 else 0.8
            if h == hold // 2:
                plan[m.key] = len(faces)
            add(C + D if warp is None else warp(m.key, C + D), {n: amount for n in m.names}, (5.0, -3.0, 1.0))
        add(C.copy(), {}, (0.0, 0.0, 0.0))
    path = write_take(Path(tmp) / "rom_synthetic.facemesh.npz", faces, poses, scores)
    return path, plan


def picked_draft(plan: dict, neutral_frames: int = 10, keys=None) -> pf.Draft:
    d = pf.Draft().with_neutral(0, neutral_frames - 1)
    for key, frame in plan.items():
        if keys is None or key in keys:
            d = d.with_pick(key, frame, pf.ARTIST)
    return d
