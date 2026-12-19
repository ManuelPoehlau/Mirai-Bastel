"""Writes the synthetic face-mesh sample ``example/synthetic_face_mesh.facemesh.npz`` (AD-050 §9) - no person, no video.

The face is MediaPipe's own canonical face model (the 468-vertex mesh inside the pinned ``face_landmarker.task``,
``geometry_pipeline_metadata_landmarks.binarypb``), animated (head turn and nod, jaw opening, blink) and projected
through a pinhole camera into MediaPipe's normalized landmark convention (x, y in 0..1 of a 640 × 480 image, z in the
scale of x), with a facial transformation matrix per frame and ten synthetic iris points. 60 frames at ~30 fps with
the irregularities a real take has: frames 20-24 without a face, one dropped stretch (an 80 ms step) and a 1 ms burst.

    python make_sample_face_mesh.py                 # needs the experiment venv (MediaPipe for the topology)
    python make_sample_face_mesh.py --out other.facemesh.npz --frames 120

The topology comes from the installed MediaPipe exactly as in a real export (``face_mesh_export.mediapipe_topology``).
``synthetic_frames`` is also used by the tests (with a canonical mesh they pass in).
"""

from __future__ import annotations

import argparse
import math
import os
import struct
import sys
import zipfile

import numpy as np

import common
import face_mesh_export

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.join(HERE, "example", "synthetic_face_mesh")
SIZE = (640, 480)
FOCAL_PX = 600.0
DISTANCE_CM = 45.0


def _varint(b: bytes, i: int):
    r = s = 0
    while True:
        c = b[i]
        i += 1
        r |= (c & 0x7F) << s
        s += 7
        if c < 0x80:
            return r, i


def _fields(b: bytes):
    i = 0
    while i < len(b):
        k, i = _varint(b, i)
        f, w = k >> 3, k & 7
        if w == 0:
            v, i = _varint(b, i)
        elif w == 2:
            n, i = _varint(b, i)
            v, i = b[i:i + n], i + n
        elif w == 5:
            v, i = b[i:i + 4], i + 4
        elif w == 1:
            v, i = b[i:i + 8], i + 8
        else:
            raise ValueError(f"protobuf wire type {w}")
        yield f, w, v


def canonical_face(model_path: str) -> np.ndarray:
    """(468, 3) float64 vertices of MediaPipe's canonical face (cm; x = subject's left, y up, z toward the viewer),
    read from the model bundle's geometry metadata (GeometryPipelineMetadata.canonical_mesh, 5 floats per vertex)."""
    data = zipfile.ZipFile(model_path).read("geometry_pipeline_metadata_landmarks.binarypb")
    mesh = next(v for f, w, v in _fields(data) if f == 1 and w == 2)
    floats = [struct.unpack("<f", v)[0] for f, w, v in _fields(mesh) if f == 3 and w == 5]
    return np.asarray(floats, dtype=np.float64).reshape(-1, 5)[:, :3]


def _rot(yaw: float, pitch: float, roll: float) -> np.ndarray:
    cy, sy, cp, sp, cr, sr = (math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch), math.cos(roll),
                              math.sin(roll))
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
    rz = np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]])
    return ry @ rx @ rz


EYE_RINGS = {  # MediaPipe eye contours (subject's right / left eye) for the synthetic iris centre
    "right": (33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246),
    "left": (263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466),
}


def pose_frame(canon: np.ndarray, k: int, n: int):
    """The canonical face in frame k of n: posed points (478, 3) in MediaPipe's camera space (cm, y up, looking down
    -z) and the 4×4 transformation matrix."""
    s = k / max(n - 1, 1)
    yaw = math.radians(25.0 * math.sin(2 * math.pi * s))
    pitch = math.radians(8.0 * math.sin(4 * math.pi * s))
    roll = math.radians(4.0 * math.sin(2 * math.pi * s + 1.0))
    jaw = 0.5 - 0.5 * math.cos(2 * math.pi * s)  # 0 closed .. 1 open
    p = canon.copy()
    low = p[:, 1] < -2.5  # below the mouth corners: the jaw turns about an axis behind the ears
    w = np.clip((-2.5 - p[:, 1]) / 2.0, 0.0, 1.0)[low]
    ang = math.radians(14.0) * jaw * w
    y0, z0 = -1.0, -6.0
    dy, dz = p[low, 1] - y0, p[low, 2] - z0
    p[low, 1] = y0 + dy * np.cos(ang) - dz * np.sin(ang)
    p[low, 2] = z0 + dy * np.sin(ang) + dz * np.cos(ang)
    iris = []
    for side in ("right", "left"):  # MediaPipe order: 468 = subject's right centre, 469-472 its ring; 473-477 left
        ring = p[list(EYE_RINGS[side])]
        c = ring.mean(axis=0) + np.array([0.0, 0.0, 0.3])
        iris.append(c)
        for a in (0.0, 0.5 * math.pi, math.pi, 1.5 * math.pi):
            iris.append(c + 0.55 * np.array([math.cos(a), math.sin(a), 0.0]))
    p = np.vstack([p, np.asarray(iris)])
    r = _rot(yaw, pitch, roll)
    t = np.array([1.5 * math.sin(2 * math.pi * s), 0.8 * math.sin(2 * math.pi * s + 0.7), -DISTANCE_CM])
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = r, t
    return p @ r.T + t, m


def project(cam_pts: np.ndarray, size=SIZE, focal=FOCAL_PX) -> np.ndarray:
    """MediaPipe's normalized landmark convention from camera-space points: x, y in 0..1 (y down), z = depth relative
    to the head's centre in the scale of x (smaller = closer)."""
    w, h = size
    depth = -cam_pts[:, 2]
    x = (w / 2 + focal * cam_pts[:, 0] / depth) / w
    y = (h / 2 - focal * cam_pts[:, 1] / depth) / h
    d0 = float(np.mean(depth[:468]))
    z = (depth - d0) * (focal / d0) / w
    return np.stack([x, y, z], axis=1).astype(np.float32)


def synthetic_frames(canon: np.ndarray, n: int = 60, missing=range(20, 25)):
    """[(t_ms, frame, points or None, matrix or None)]: ~30 fps with a dropped stretch and a burst."""
    out, t = [], 0.0
    for k in range(n):
        if k:
            t += 80.0 if k == 40 else (1.0 if k == 50 else 33.333)
        pts, m = pose_frame(canon, k, n)
        if k in missing:
            out.append((t, k, None, None))
        else:
            out.append((t, k, project(pts), m.astype(np.float32)))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=DEFAULT_OUT, help="output path without .facemesh.npz")
    ap.add_argument("--frames", type=int, default=60)
    a = ap.parse_args(argv)
    canon = canonical_face(common.ensure_model())
    w = face_mesh_export.FaceMeshWriter(a.out, dict(
        source="synthetic_face_mesh.mp4", resolution=list(SIZE), producer="make_sample_face_mesh.py",
        note="synthetic: MediaPipe's canonical face model (Apache-2.0), animated and projected; no person",
        time_source="synthetic (~30 fps, a dropped stretch at frame 40, a 1 ms burst at frame 50)"))
    for t, k, pts, m in synthetic_frames(canon, a.frames):
        w.write(t, k, pts, m)
    print("wrote", w.close(), f"({w.faces}/{w.frames} frames with a face)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
