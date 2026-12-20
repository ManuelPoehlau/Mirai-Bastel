"""The MediaPipe side of the spike: topology, the canonical neutral face, semantic landmark sets, head-motion removal,
the synthetic Compressed / Stretched source, and readers for real input (a ``.facemesh.npz`` or frozen objects).

Space used for every source shape ("aligned source space", cm): x = subject's left, y up, z toward the viewer -
MediaPipe's canonical face model (inside ``face_landmarker.task``) and Mirai's convention (AD-033 / AD-050 "Frei").

Reuses (read-only) the sibling experiment ``face_tracking_mediapipe``: ``make_sample_face_mesh.canonical_face`` (the
model reader), ``project`` (MediaPipe's normalized landmark convention) and the committed example file (MediaPipe's
own tessellation, so this spike needs no MediaPipe install).
"""

from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
MP_DIR = HERE.parent / "face_tracking_mediapipe"
if str(MP_DIR) not in sys.path:
    sys.path.append(str(MP_DIR))

EXAMPLE_NPZ = MP_DIR / "example" / "synthetic_face_mesh.facemesh.npz"
MODEL = MP_DIR / "models" / "face_landmarker.task"
FACE = 468

# -- semantic landmarks (MediaPipe face-mesh indices; R = subject's right = viewer's left = -x) -----------------------
NOSE_TIP, NASION, SUBNASALE, NOSE_BRIDGE = 1, 168, 2, 6
UPPER_LIP_OUT, LOWER_LIP_OUT, UPPER_LIP_IN, LOWER_LIP_IN = 0, 17, 13, 14
CHIN_FRONT, MENTON, FOREHEAD_TOP, FOREHEAD_MID = 175, 152, 10, 151
EYE_OUT = {"R": 33, "L": 263}
EYE_IN = {"R": 133, "L": 362}
LID_UP = {"R": 159, "L": 386}
LID_LO = {"R": 145, "L": 374}
MOUTH_IN = {"R": 78, "L": 308}
MOUTH_OUT = {"R": 61, "L": 291}
BROW_IN = {"R": 107, "L": 336}
BROW_MID = {"R": 105, "L": 334}
BROW_OUT = {"R": 46, "L": 276}
ALA = {"R": 129, "L": 358}
CHEEK = {"R": 50, "L": 280}
CHEEKBONE = {"R": 116, "L": 345}
TEMPLE = {"R": 127, "L": 356}
JAW_ANGLE = {"R": 172, "L": 397}

#: head-pose alignment points and weights (`PROVISIONAL`): nasal bones and inner canthi move least with expression;
#: outer canthi, temples and the upper forehead help with rotation but move somewhat (squint, frontalis).
STABLE = {168: 1.0, 6: 1.0, 197: 1.0, 195: 0.8, 5: 0.5, 133: 1.0, 362: 1.0, 33: 0.4, 263: 0.4,
          127: 0.4, 356: 0.4, 162: 0.3, 389: 0.3, 10: 0.2, 151: 0.2, 9: 0.5, 8: 0.6}


def topology() -> np.ndarray:
    """(852, 3) MediaPipe's tessellation (stored in every ``.facemesh.npz``; read from the committed example)."""
    with np.load(EXAMPLE_NPZ, allow_pickle=False) as z:
        return np.asarray(z["triangles"], dtype=np.int64)


def canonical(model_path=None) -> np.ndarray:
    """(468, 3) MediaPipe's canonical face (cm). Needs the model file (the face_tracking_mediapipe experiment
    downloads it into its ``models/`` folder; ``model_path`` overrides)."""
    import make_sample_face_mesh as msm

    path = Path(model_path) if model_path else MODEL
    if not path.exists():
        import common

        path = Path(common.ensure_model(str(MODEL)))
    return msm.canonical_face(str(path))


def boundary_loops(T: np.ndarray) -> dict:
    """The four holes of MediaPipe's surface as ordered loops: ``oval`` (36), ``lips`` (20, inner lip line),
    ``eye_R`` / ``eye_L`` (16 each, the lid margins)."""
    count = defaultdict(int)
    for t in T:
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            count[(min(a, b), max(a, b))] += 1
    adj = defaultdict(list)
    for (a, b), k in count.items():
        if k == 1:
            adj[a].append(b)
            adj[b].append(a)
    seen, loops = set(), []
    for s in sorted(adj):
        if s in seen:
            continue
        loop, prev, cur = [s], None, s
        seen.add(s)
        while True:
            nxt = [v for v in adj[cur] if v != prev and v not in seen]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            loop.append(cur)
            seen.add(cur)
        loops.append(loop)
    out = {}
    for loop in loops:
        if len(loop) == 36:
            out["oval"] = loop
        elif len(loop) == 20:
            out["lips"] = loop
        elif len(loop) == 16:
            out["eye_R" if EYE_OUT["R"] in loop else "eye_L"] = loop
    assert set(out) == {"oval", "lips", "eye_R", "eye_L"}, f"unexpected boundary loops {[len(l) for l in loops]}"
    return out


def contour_halves(loop: list, start: int, end: int) -> tuple[list, list]:
    """Split a closed loop into the two paths from `start` to `end` (both including the ends)."""
    i, j = loop.index(start), loop.index(end)
    n = len(loop)
    a = [loop[(i + k) % n] for k in range((j - i) % n + 1)]
    b = [loop[(i - k) % n] for k in range((i - j) % n + 1)]
    return a, b


# -- alignment ---------------------------------------------------------------------------------------------------------


def similarity(A: np.ndarray, B: np.ndarray, w=None, scale=True):
    """Weighted Umeyama: (s, R, t) minimising Σ w‖s·R·a + t − b‖² (proper rotation)."""
    w = np.ones(len(A)) if w is None else np.asarray(w, dtype=float)
    w = w / w.sum()
    ca, cb = w @ A, w @ B
    A0, B0 = A - ca, B - cb
    C = (B0 * w[:, None]).T @ A0
    U, S, Vt = np.linalg.svd(C)
    d = np.sign(np.linalg.det(U @ Vt))
    D = np.diag([1.0, 1.0, d])
    R = U @ D @ Vt
    s = float((S * np.diag(D)).sum() / (w @ (A0 ** 2).sum(1))) if scale else 1.0
    return s, R, cb - s * R @ ca


def apply(srt, P):
    s, R, t = srt
    return s * P @ R.T + t


def align_to(P: np.ndarray, ref: np.ndarray, scale=True) -> np.ndarray:
    """P (468, 3) rigidly (+ uniform scale) onto `ref` with the STABLE points: head motion removed."""
    idx = np.array(list(STABLE))
    w = np.array(list(STABLE.values()))
    return apply(similarity(P[idx], ref[idx], w, scale), P)


def depth_scale(P: np.ndarray, ref: np.ndarray) -> float:
    """MediaPipe's z is relative, not metric (AD-050 §3: measured slope 0.7-0.84 against ground truth). The factor
    `k` that best maps P's depth onto the reference face's depth after alignment (least squares over all points,
    `PROVISIONAL` per-performer calibration from a neutral frame; the canonical face is an average adult)."""
    A = align_to(P, ref)
    za, zr = A[:, 2] - A[:, 2].mean(), ref[:, 2] - ref[:, 2].mean()
    return float(za @ zr / (za @ za))


def frei(points_norm: np.ndarray, resolution) -> np.ndarray:
    """MediaPipe normalized landmarks -> AD-050 "Frei"-like space: pixels (x·W, y·H, z·W), y and z flipped to Y-up /
    +Z-front, scaled to MediaPipe's canonical outer eye-corner span 8.89 cm (`controllers/face_mesh.py`)."""
    W, H = resolution
    p = np.asarray(points_norm[:FACE], dtype=np.float64) * np.array([W, H, W])
    p = p * np.array([1.0, -1.0, -1.0])
    span = np.linalg.norm(p[EYE_OUT["R"]] - p[EYE_OUT["L"]])
    return (p - p.mean(0)) * (8.89 / span)


def matrix_frontal(points_norm, resolution, matrix) -> np.ndarray:
    """Head rotation removed with MediaPipe's facial transformation matrix (the AD-050 "Frontal" rule): Frei, then
    the matrix's nearest proper rotation undone about the centroid. Compare with `align_to` (Procrustes)."""
    P = frei(points_norm, resolution)
    U, _, Vt = np.linalg.svd(np.asarray(matrix, dtype=float)[:3, :3])
    R = U @ Vt
    if np.linalg.det(R) < 0:
        U[:, -1] *= -1
        R = U @ Vt
    c = P.mean(0)
    return (P - c) @ R + c  # R⁻¹ applied (row vectors: P·R = (Rᵀ·p)ᵀ)


MEDIAPIPE_VERTICAL_FOV_DEG = 63.0  # the pinhole Face Landmarker's geometry pipeline assumes (research doc §5.3)


def focal_px(resolution, vertical_fov_deg=MEDIAPIPE_VERTICAL_FOV_DEG) -> float:
    return resolution[1] / 2 / math.tan(math.radians(vertical_fov_deg) / 2)


def unproject(points_norm, resolution, matrix, focal, k=1.0, canon=None) -> np.ndarray:
    """Perspective-correct source shape (cm, camera space, Y up / +Z toward the camera): each landmark on its camera
    ray at the depth of the face centroid (the canonical centroid placed by the facial transformation matrix) plus its
    relative depth, MediaPipe's z being "in the scale of x" at that depth and scaled by the calibration `k`.
    Unlike `frei` (orthographic, AD-050 "Frei"), the near nose is no longer magnified against the far cheeks, and the
    magnification no longer changes when the head turns or moves between frames."""
    W, H = resolution
    n = np.asarray(points_norm[:FACE], dtype=np.float64)
    M = np.asarray(matrix, dtype=np.float64)
    c = (np.zeros(3) if canon is None else np.asarray(canon).mean(0))
    d0 = -(M[:3, :3] @ c + M[:3, 3])[2]
    # z about its own mean: MediaPipe's z origin is "the centre of the head", whose depth we do not know; the
    # centroid's depth comes from the matrix instead, so the unknown offset drops out
    depth = d0 + (n[:, 2] - n[:, 2].mean()) * W * d0 / focal * k
    x = (n[:, 0] * W - W / 2) * depth / focal
    y = -(n[:, 1] * H - H / 2) * depth / focal
    return np.stack([x, y, -depth], axis=1)


def calibrate_depth(points_norm, resolution, matrix, focal, ref, canon, iters=4) -> float:
    """`k` for `unproject` from a neutral frame: depth of the un-projected neutral fitted to the reference face's
    depth, repeated because the un-projection itself depends on k. PROVISIONAL: `ref` = MediaPipe's average adult
    face, so a performer with an unusually deep or flat face biases k; AD-050 measured z slopes of 0.7-0.84."""
    k = 1.0
    for _ in range(iters):
        k *= depth_scale(unproject(points_norm, resolution, matrix, focal, k, canon), ref)
    return k


# -- synthetic Compressed / Stretched (no person; documented, analytic) -----------------------------------------------


def _smooth(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def _g(P, c, sigma, axes=(0, 1, 2)):
    d = P[:, axes] - np.asarray(c)[list(axes)]
    return np.exp(-(d ** 2).sum(1) / (2 * sigma ** 2))


def _rot_x(P, angle, y0, z0, w):
    out = P.copy()
    a = angle * w
    dy, dz = P[:, 1] - y0, P[:, 2] - z0
    out[:, 1] = y0 + dy * np.cos(a) - dz * np.sin(a)
    out[:, 2] = z0 + dy * np.sin(a) + dz * np.cos(a)
    return out


def expression(C: np.ndarray, kind: str, amount: float = 1.0, jaw_deg: float = 14.0) -> np.ndarray:
    """A synthetic expression on the canonical face `C` (cm). ``stretched``: jaw dropped 14°, brows and forehead up,
    upper lids up, lower lids down, mouth corners in and down, cheeks pulled down. ``compressed``: brows down and
    together, squint, nose wrinkled, upper lip raised, lips pushed forward and narrowed, cheeks raised, chin up.
    Left/right symmetric. A stand-in for Manu's recording (not in Git): it exercises every region the transfer must
    handle; it is not a model of a real face's muscles."""
    D = np.zeros_like(C)
    x, y = C[:, 0], C[:, 1]
    eye_c = {s: C[[EYE_OUT[s], EYE_IN[s], LID_UP[s], LID_LO[s]]].mean(0) for s in "RL"}
    eye_y = eye_c["R"][1]
    brow_y = C[BROW_MID["R"], 1]
    lateral = np.maximum(*(np.exp(-(x - C[BROW_MID[s], 0]) ** 2 / (2 * 2.3 ** 2)) for s in "RL"))
    below = _smooth((y - eye_y - 0.45) / (brow_y - eye_y - 0.45))
    above = 0.3 + 0.7 * np.exp(-np.clip(y - brow_y, 0, None) / 1.6)
    brow_field = lateral * np.where(y < brow_y, below, above)
    for s, sx in (("R", -1.0), ("L", 1.0)):
        up = _g(C, C[LID_UP[s]], 0.75) * (y > eye_c[s][1] - 0.05)
        lo = _g(C, C[LID_LO[s]], 0.7) * (y < eye_c[s][1] + 0.05)
        cw = _g(C, C[MOUTH_OUT[s]], 1.3)
        cheek = _g(C, C[CHEEK[s]], 1.6)
        ala = _g(C, C[ALA[s]], 0.8)
        crow = _g(C, C[EYE_OUT[s]] + np.array([sx * 0.6, 0, -0.3]), 0.9)
        biw = _g(C, C[BROW_IN[s]], 1.1, (0, 1)) * _smooth((y - eye_y - 0.2) / 1.0)
        if kind == "stretched":
            D[:, 1] += 0.38 * up - 0.16 * lo
            D[:, 0] += -sx * 0.30 * cw
            D[:, 1] += -0.25 * cw
            D[:, 1] += -0.30 * cheek
            D[:, 2] += -0.15 * cheek
            D[:, 0] += -sx * 0.06 * ala
        elif kind == "compressed":
            D[:, 1] += -0.30 * biw
            D[:, 0] += -sx * 0.30 * biw
            D[:, 1] += -0.22 * up + 0.28 * lo
            D[:, 0] += -sx * 0.12 * crow
            D[:, 1] += 0.42 * cheek
            D[:, 2] += 0.28 * cheek
            D[:, 1] += 0.30 * ala
            D[:, 0] += sx * 0.10 * ala
            D[:, 0] += -sx * 0.50 * cw
            D[:, 2] += 0.30 * cw
        else:
            raise ValueError(kind)
    mouth = _g(C, C[[UPPER_LIP_IN, LOWER_LIP_IN]].mean(0), 1.4)
    upper_lip = _g(C, C[UPPER_LIP_OUT], 1.2) * (y > C[UPPER_LIP_IN, 1] - 0.1)
    chin = _g(C, C[CHIN_FRONT], 1.6)
    nasion = _g(C, C[NASION], 0.9)
    if kind == "stretched":
        D[:, 1] += 0.95 * brow_field
    else:
        D[:, 1] += -0.45 * brow_field
        D[:, 1] += 0.30 * upper_lip + 0.20 * _g(C, C[NOSE_TIP], 0.9) - 0.20 * nasion
        D[:, 2] += 0.42 * mouth
        D[:, 1] += 0.35 * chin + 0.15 * _g(C, C[LOWER_LIP_OUT], 1.0)
    P = C + amount * D
    if kind == "stretched":  # the jaw turns about an axis near the ears (TMJ): lower lip, chin, lower cheeks
        band = 0.55 + 0.45 * np.abs(x)  # wider transition toward the sides (masseter), no shear at the outline
        w = _smooth((C[UPPER_LIP_IN, 1] - 0.05 - y) / band)
        P = _rot_x(P, math.radians(jaw_deg) * amount, 0.3, -6.5, w)
    return P


def capture(P: np.ndarray, yaw=0.0, pitch=0.0, roll=0.0, distance=45.0, shift=(0.0, 0.0), z_gain=0.78,
            noise_px=0.0, seed=0, resolution=(640, 480)):
    """Simulated MediaPipe output for a shape P (cm): posed, projected through a pinhole into MediaPipe's normalized
    convention (``make_sample_face_mesh.project``), its relative depth scaled by `z_gain` (MediaPipe's z is not
    metric: AD-050 measured 0.7-0.84) and optional pixel noise. Returns ((478, 3) normalized points, 4×4 matrix)."""
    import make_sample_face_mesh as msm

    R = msm._rot(math.radians(yaw), math.radians(pitch), math.radians(roll))
    t = np.array([shift[0], shift[1], -distance])
    pts = np.vstack([P, np.repeat(P[[EYE_IN["R"]]], 10, axis=0)])  # iris points: unused, kept for the 478 layout
    cam = pts @ R.T + t
    n = msm.project(cam, size=resolution).astype(np.float64)
    n[:, 2] *= z_gain
    if noise_px:
        rng = np.random.default_rng(seed)
        W, H = resolution
        n[:, :2] += rng.normal(0, noise_px, (len(n), 2)) / np.array([W, H])
        n[:, 2] += rng.normal(0, 1.5 * noise_px, len(n)) / W
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = R, t
    return n.astype(np.float32), M


# -- real input --------------------------------------------------------------------------------------------------------


def facemesh_frames(path, indices, by_frame=False) -> tuple[list, dict]:
    """Frames of a ``mirai-face-mesh/1`` file (AD-050 §3) as Frei-space (cm) shapes plus the raw normalized points and
    matrix; `indices` = row numbers, or the source frame numbers (`by_frame`, the number in a frozen object's name
    "Face Mesh Frame 042")."""
    with np.load(path, allow_pickle=False) as z:
        meta = json.loads(bytes(z["meta_json"]).decode("utf-8"))
        pts, face = z["points"], z["face"]
        mats = z["matrix"] if "matrix" in z.files else None
        if by_frame:
            frames = np.asarray(z["frame"])
            rows = []
            for n in indices:
                hit = np.where(frames == n)[0]
                if not len(hit):
                    raise ValueError(f"frame {n} is not in {path}")
                rows.append(int(hit[0]))
            indices = rows
        out = []
        for i in indices:
            if not face[i]:
                raise ValueError(f"frame row {i} has no face")
            out.append(dict(frei=frei(pts[i], meta["resolution"]), norm=pts[i],
                            matrix=None if mats is None else mats[i]))
    return out, meta


def frozen_objects(scene_path, names) -> list:
    """"Bild einfrieren" objects (AD-050 §6: 468 vertices in landmark order, MediaPipe's triangles) from a Mirai scene,
    in world space as displayed when frozen. A name "Obj/Target" reads the object's base plus that morph target at
    100 %. Checks the vertex count and the triangle set against MediaPipe's tessellation."""
    import mirai_io as io

    info = io.load_scene(scene_path)
    by_name = {r[1]: r[0] for r in info.objects}
    T = topology()
    want = {frozenset(map(int, t)) for t in T}
    out = []
    for name in names:
        obj, _, tgt = name.partition("/")
        if obj not in by_name:
            raise ValueError(f"no object {obj!r} in {scene_path} (have: {sorted(by_name)})")
        tm = io.target_mesh(info, by_name[obj])
        if len(tm.vids) != FACE:
            raise ValueError(f"{obj!r} has {len(tm.vids)} vertices, a frozen face mesh has {FACE}")
        order = np.argsort([int(v) for v in tm.vids])
        P = tm.world(tm.V)
        if tgt:
            P = tm.world(tm.V + tm.morphs[tgt])
        P = P[order]
        got = {frozenset(int(order.tolist().index(i)) for i in f) for f in tm.faces}
        if got != want:
            raise ValueError(f"{obj!r}: triangles differ from MediaPipe's tessellation (edited topology?)")
        out.append(P)
    return out
