"""The animated face-mesh asset (AD-050 §3, §5): read and check a ``mirai-face-mesh/1`` file, find the frame for a
time. Pure NumPy - no MediaPipe, no GL.

The file is written by ``experiments/face_tracking_mediapipe/face_mesh_export.py`` (``analyze_video.py`` and the
tracker's recording): one ``.npz`` with the times, the face flag and the 478 normalized landmarks of every processed
frame, plus the tessellation once. This module is the only place in ``src/`` that knows the layout; it refuses what it
cannot trust (`FaceMeshError`, a German sentence for the status line) instead of guessing.

Sampling (§5): the video shows discrete frames, so the mesh shows the **recorded frame nearest in time** (`index_at`);
`points_at(..., interpolate=True)` blends two neighbouring recorded frames only when both have a face and they are no
further apart than `GAP_FACTOR` times the usual interval - never across a missing face or a dropped stretch. Outside
the track (more than half an interval before the first or after the last frame) there is no frame.
"""

from __future__ import annotations

import json
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

SCHEMA = "mirai-face-mesh/1"
SCHEMA_FAMILY = "mirai-face-mesh/"
EXTENSION = ".facemesh.npz"
LANDMARKS = 478
FACE_LANDMARKS = 468
#: two recorded frames further apart than this many median intervals are a gap: no interpolation across it
GAP_FACTOR = 1.5
#: the file may not be larger than this (a 10-minute 30 fps recording is ~100 MB)
MAX_BYTES = 1 << 30

_REQUIRED = ("meta_json", "t_ms", "frame", "face", "points", "triangles")


class FaceMeshError(ValueError):
    """A face-mesh file Mirai does not accept; the message is the status line."""


@dataclass(frozen=True)
class FaceMeshAsset:
    """One loaded face-mesh file (immutable: the original tracking data, AD-050 §7)."""

    path: Path
    meta: dict
    t_ms: np.ndarray  # (N,) float64, non-decreasing
    frame: np.ndarray  # (N,) int64, the source frame index
    face: np.ndarray  # (N,) bool
    points: np.ndarray  # (N, L, 3) float32 normalized landmarks, NaN rows where face is False
    triangles: np.ndarray  # (T, 3) int32, indices < FACE_LANDMARKS
    iris_loops: np.ndarray  # (k, 4) int32
    iris_centres: np.ndarray  # (k,) int32
    matrix: np.ndarray | None  # (N, 4, 4) float32 or None
    resolution: tuple[int, int]
    median_dt_ms: float

    @property
    def frames(self) -> int:
        return int(len(self.t_ms))

    @property
    def frames_with_face(self) -> int:
        return int(self.face.sum())

    @property
    def duration_ms(self) -> float:
        return float(self.t_ms[-1] - self.t_ms[0]) if self.frames else 0.0

    @property
    def source(self) -> str:
        return str(self.meta.get("source") or "")

    @property
    def edges(self) -> np.ndarray:
        """(E, 2) int32: every tessellation edge once, then the iris rings and spokes (the wire the reference draws)."""
        return _edges(self.triangles, self.iris_loops, self.iris_centres)

    def belongs_to(self, video_path) -> bool:
        """The asset was made from this video, or from the file this working copy was made of
        (``prepare_reference.py`` writes ``<name>_ref_<height>p<fps>_g<gop>.mp4``)."""
        source = Path(self.source).stem.lower()
        video = Path(video_path).stem.lower()
        return bool(source) and (video == source or video.startswith(source + "_ref_"))

    # -- time -> frame ------------------------------------------------------------------------------------------------

    def index_at(self, t_ms: float) -> int | None:
        """The recorded frame nearest to `t_ms` (ms from the first frame), None outside the track. The frame may have
        no face (check `face`)."""
        n = self.frames
        if n == 0 or not np.isfinite(t_ms):
            return None
        t = self.t_ms
        half = 0.5 * self.median_dt_ms
        if t_ms < t[0] - half or t_ms > t[-1] + half:
            return None
        i = int(np.searchsorted(t, t_ms))
        if i <= 0:
            return 0
        if i >= n:
            return n - 1
        return i if (t[i] - t_ms) <= (t_ms - t[i - 1]) else i - 1

    def points_at(self, t_ms: float, interpolate: bool = False, out: np.ndarray | None = None):
        """-> (index, points) for `t_ms`: the nearest recorded frame's (L, 3) points (a view or `out`), or (index,
        None) without a face / (None, None) outside the track. `interpolate` blends the two recorded frames around
        `t_ms` when both have a face and no gap lies between them (module docstring)."""
        i = self.index_at(t_ms)
        if i is None or not self.face[i]:
            return i, None
        if interpolate:
            t = self.t_ms
            j = int(np.searchsorted(t, t_ms, side="right")) - 1  # the frame at or before t_ms
            if 0 <= j < self.frames - 1 and self.face[j] and self.face[j + 1]:
                dt = t[j + 1] - t[j]
                if 0.0 < dt <= GAP_FACTOR * self.median_dt_ms and t[j] <= t_ms <= t[j + 1]:
                    w = np.float32((t_ms - t[j]) / dt)
                    a, b = self.points[j], self.points[j + 1]
                    if out is None:
                        return i, a + w * (b - a)
                    np.subtract(b, a, out=out)
                    out *= w
                    out += a
                    return i, out
        if out is None:
            return i, self.points[i]
        out[...] = self.points[i]
        return i, out


def _edges(triangles: np.ndarray, iris_loops: np.ndarray, iris_centres: np.ndarray) -> np.ndarray:
    tri = np.asarray(triangles, dtype=np.int64)
    pairs = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]) if len(tri) else np.zeros((0, 2), np.int64)
    pairs = np.sort(pairs, axis=1)
    _, first = np.unique(pairs[:, 0] * 100000 + pairs[:, 1], return_index=True)
    edges = [pairs[np.sort(first)]]
    for k, ring in enumerate(np.asarray(iris_loops, dtype=np.int64)):
        edges.append(np.stack([ring, np.roll(ring, -1)], axis=1))
        if k < len(iris_centres):
            edges.append(np.stack([np.full(len(ring), int(iris_centres[k])), ring], axis=1))
    return np.concatenate(edges).astype(np.int32)


def _fail(text: str) -> FaceMeshError:
    return FaceMeshError(f"Face Mesh: {text}")


def load_face_mesh(path) -> FaceMeshAsset:
    """Read and check a face-mesh file; `FaceMeshError` (with the reason) for anything Mirai cannot trust."""
    path = Path(path)
    name = path.name
    try:
        size = path.stat().st_size
    except OSError:
        raise _fail(f"›{name}‹ nicht gefunden") from None
    if size > MAX_BYTES:
        raise _fail(f"›{name}‹ ist zu groß ({size / 1e6:.0f} MB)")
    try:
        with np.load(path, allow_pickle=False) as z:
            missing = [k for k in _REQUIRED if k not in z.files]
            if missing:
                raise _fail(f"›{name}‹ ist keine Face-Mesh-Datei (es fehlt {', '.join(missing)})")
            arrays = {k: z[k] for k in z.files}
    except FaceMeshError:
        raise
    except (OSError, ValueError, EOFError, zipfile.BadZipFile) as exc:
        raise _fail(f"›{name}‹ lässt sich nicht lesen ({type(exc).__name__})") from None
    try:
        meta = json.loads(bytes(np.asarray(arrays["meta_json"], dtype=np.uint8)).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError):
        raise _fail(f"›{name}‹: Kopfdaten unlesbar") from None
    if not isinstance(meta, dict):
        raise _fail(f"›{name}‹: Kopfdaten unlesbar")
    schema = str(meta.get("schema", ""))
    if not schema.startswith(SCHEMA_FAMILY):
        raise _fail(f"›{name}‹ ist keine Face-Mesh-Datei (Schema {schema or '?'})")
    if schema != SCHEMA:
        raise _fail(f"›{name}‹ hat die Version {schema[len(SCHEMA_FAMILY):]}, Mirai kennt {SCHEMA[len(SCHEMA_FAMILY):]}")

    t = np.asarray(arrays["t_ms"])
    frame = np.asarray(arrays["frame"])
    face = np.asarray(arrays["face"])
    points = np.asarray(arrays["points"])
    tris = np.asarray(arrays["triangles"])
    n = len(t)
    if t.ndim != 1 or frame.shape != (n,) or face.shape != (n,):
        raise _fail(f"›{name}‹: Bildtabelle beschädigt")
    if points.ndim != 3 or points.shape[0] != n or points.shape[2] != 3 or points.shape[1] < FACE_LANDMARKS:
        raise _fail(f"›{name}‹: Punkte beschädigt ({points.shape})")
    if n == 0:
        raise _fail(f"›{name}‹ enthält keine Bilder")
    t = t.astype(np.float64)
    if not np.all(np.isfinite(t)) or np.any(np.diff(t) < 0):
        raise _fail(f"›{name}‹: Zeiten beschädigt (nicht steigend)")
    face = face.astype(bool)
    points = points.astype(np.float32, copy=False)
    if not face.any():
        raise _fail(f"›{name}‹: in keinem Bild ein Gesicht")
    if not np.all(np.isfinite(points[face])):
        raise _fail(f"›{name}‹: Punkte beschädigt (ungültige Werte in Bildern mit Gesicht)")
    if np.abs(points[face]).max() > 100.0:
        raise _fail(f"›{name}‹: Punkte beschädigt (außerhalb jedes Bildes)")
    if tris.ndim != 2 or tris.shape[1] != 3 or len(tris) == 0 or tris.min() < 0 or tris.max() >= points.shape[1]:
        raise _fail(f"›{name}‹: Topologie beschädigt")
    if np.any((tris[:, 0] == tris[:, 1]) | (tris[:, 1] == tris[:, 2]) | (tris[:, 0] == tris[:, 2])):
        raise _fail(f"›{name}‹: Topologie beschädigt (entartete Dreiecke)")
    loops = np.asarray(arrays.get("iris_loops", np.zeros((0, 4))), dtype=np.int64)
    centres = np.asarray(arrays.get("iris_centres", np.zeros((0,))), dtype=np.int64)
    if loops.size and (loops.ndim != 2 or loops.min() < 0 or loops.max() >= points.shape[1]):
        raise _fail(f"›{name}‹: Iris-Topologie beschädigt")
    if centres.size and (centres.min() < 0 or centres.max() >= points.shape[1]):
        raise _fail(f"›{name}‹: Iris-Topologie beschädigt")
    matrix = arrays.get("matrix")
    if matrix is not None:
        matrix = np.asarray(matrix, dtype=np.float32)
        if matrix.shape != (n, 4, 4):
            raise _fail(f"›{name}‹: Matrizen beschädigt")
        if not np.all(np.isfinite(matrix[face])):
            matrix = None  # optional data: a file without usable matrices simply has none
    res = meta.get("resolution")
    try:
        resolution = (int(res[0]), int(res[1]))
    except (TypeError, ValueError, IndexError):
        raise _fail(f"›{name}‹: Auflösung fehlt") from None
    if resolution[0] <= 0 or resolution[1] <= 0:
        raise _fail(f"›{name}‹: Auflösung ungültig")
    dts = np.diff(t)
    dts = dts[dts > 0]
    median_dt = float(np.median(dts)) if len(dts) else 1000.0 / 30.0
    points.setflags(write=False)
    return FaceMeshAsset(path=path, meta=meta, t_ms=t - t[0], frame=frame.astype(np.int64), face=face, points=points,
                         triangles=tris.astype(np.int32), iris_loops=loops.astype(np.int32).reshape(-1, 4) if loops.size
                         else np.zeros((0, 4), np.int32), iris_centres=centres.astype(np.int32).reshape(-1),
                         matrix=matrix, resolution=resolution, median_dt_ms=median_dt)
