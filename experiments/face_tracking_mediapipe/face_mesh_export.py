"""Animated face-mesh export (AD-050 §3): all 478 MediaPipe landmarks of every processed frame, one ``.facemesh.npz``.

The CSV export (``export.py``, ``mirai-face-track/0``) keeps the derived values (gaze, lids, jaw); this file keeps the
geometry beside it, written by the same run (``analyze_video.py``, ``tracker.py`` recording ``R``):

    recordings/session.csv + session.meta.json      the derived values (unchanged)
    recordings/session.facemesh.npz                  the geometry (this module)

Schema ``mirai-face-mesh/1`` - one NumPy ``.npz`` (uncompressed zip of ``.npy`` arrays, read with ``numpy.load``,
``allow_pickle=False``). The arrays and their conventions are listed in ``ARRAYS`` and written into the file's own
``meta_json`` (``conventions``), so a reader needs neither MediaPipe nor this module. Mirai's reader is
``src/mirai/media/face_mesh.py``; both follow docs/architecture/AD-050-FACE-MESH-REFERENCE.md §3.

- Every processed frame is a row (``t_ms``, ``frame``, ``face``): a frame without a face is a row with ``face = 0`` and
  NaN points - never left out, never filled in. Times are the frames' own times (VFR stays VFR, gaps stay gaps).
- The topology is stored once: MediaPipe's official Face Landmarker tessellation (``FACE_LANDMARKS_TESSELATION``,
  2 556 connections = 852 closed triangles, in MediaPipe's order) plus the two iris rings and centres.
- Points are MediaPipe's normalized landmarks exactly as returned (float32): x, y in 0..1 of the analysed image
  (x right, y down, unmirrored), z relative depth in roughly the scale of x (smaller = closer to the camera, origin near
  the head's centre). **z is not metric depth**: the geometry is an estimated surface, not a measurement.

Writing streams the points to ``<base>.facemesh.part`` (constant memory for long recordings) and packs the ``.npz`` on
``close()``. Needs NumPy only; ``mediapipe_topology()`` imports MediaPipe lazily, so the tests run without it.
"""

from __future__ import annotations

import hashlib
import json
import os
from typing import Optional

import numpy as np

SCHEMA = "mirai-face-mesh/1"
EXTENSION = ".facemesh.npz"
LANDMARKS = 478  # 468 face + 10 iris (MediaPipe Face Landmarker with refined irises)
FACE_LANDMARKS = 468

#: name -> (dtype, shape, meaning). ``N`` = processed frames, ``L`` = landmarks, ``T`` = triangles.
ARRAYS = {
    "meta_json": ("uint8", "(bytes,)", "UTF-8 JSON: schema, source, resolution, counts, conventions"),
    "t_ms": ("float64", "(N,)", "frame time in ms from the first processed frame (the source's own time)"),
    "frame": ("int64", "(N,)", "frame index in the source (phone: the service's seq; gaps = frames not processed)"),
    "face": ("uint8", "(N,)", "1 = a face was tracked in this frame, 0 = none (its points are NaN)"),
    "points": ("float32", "(N, L, 3)", "MediaPipe normalized landmarks x, y (0..1 of the image), z (relative)"),
    "matrix": ("float32", "(N, 4, 4)", "optional: facial transformation matrix (canonical face cm -> MediaPipe camera "
                                       "space, column vectors), NaN where none"),
    "triangles": ("int32", "(T, 3)", "MediaPipe's tessellation as triangles, MediaPipe's winding"),
    "iris_loops": ("int32", "(2, 4)", "iris ring landmarks; row 0 = viewer's left eye (subject's right), row 1 = right"),
    "iris_centres": ("int32", "(2,)", "iris centre landmarks, rows as iris_loops"),
}

CONVENTIONS = dict(
    points="MediaPipe normalized landmarks: x right and y down in 0..1 of the analysed (unmirrored) image; z = relative "
           "depth, roughly the scale of x (x * width = pixels, z * width = depth in the same pixels), smaller = closer "
           "to the camera, origin near the head's centre. Not metric: an estimated surface, not a measurement.",
    image="the analysed image (resolution), unmirrored camera / video image",
    missing="face = 0: no face in that frame; its points (and matrix) are NaN. Nothing is interpolated.",
    time="t_ms = the frame's own time from the first processed frame (see time_source); irregular intervals and gaps "
         "are kept as recorded",
    eyes="L / R = viewer's left / right (L = subject's right eye), as the CSV export",
    triangles="MediaPipe FACE_LANDMARKS_TESSELATION, 3 consecutive connections = 1 triangle; counter-clockwise seen "
              "from the front in a y-up frame (x right, y up, z toward the viewer)",
    matrix="facial transformation matrix: canonical metric face (cm) -> MediaPipe's virtual camera (x right, y up, "
           "looking down -z), column vectors, translation in [:3, 3]; MediaPipe's own estimate, not a calibration",
)


def mediapipe_topology() -> dict:
    """The topology from the installed MediaPipe (the official source): triangles from the tessellation's closed
    triples, the iris rings and centres. Raises ValueError if the tessellation is not made of closed triples."""
    from mediapipe.tasks.python.vision.face_landmarker import FaceLandmarksConnections as C

    import mediapipe

    tess = C.FACE_LANDMARKS_TESSELATION
    tris = []
    for i in range(0, len(tess) - 2, 3):
        a, b, c = tess[i], tess[i + 1], tess[i + 2]
        if not (a.end == b.start and b.end == c.start and c.end == a.start):
            raise ValueError(f"tessellation connection {i} does not start a closed triangle")
        tris.append((a.start, b.start, c.start))

    def ring(conns):
        return [c.start for c in conns]

    # MediaPipe's LEFT/RIGHT are the subject's: the subject's right eye is the viewer's left (row 0, export "L")
    loops = [ring(C.FACE_LANDMARKS_RIGHT_IRIS), ring(C.FACE_LANDMARKS_LEFT_IRIS)]
    return dict(triangles=np.asarray(tris, dtype=np.int32), iris_loops=np.asarray(loops, dtype=np.int32),
                iris_centres=np.asarray([468, 473], dtype=np.int32),
                source=f"mediapipe {getattr(mediapipe, '__version__', '?')} "
                       f"FaceLandmarksConnections.FACE_LANDMARKS_TESSELATION ({len(tess)} connections, "
                       f"{len(tris)} triangles) + FACE_LANDMARKS_RIGHT_IRIS / LEFT_IRIS")


def landmarks_array(landmarks) -> np.ndarray:
    """MediaPipe NormalizedLandmark list (or an (L, 3) array) -> (L, 3) float32."""
    if isinstance(landmarks, np.ndarray):
        return np.asarray(landmarks[:, :3], dtype=np.float32)
    return np.asarray([(p.x, p.y, p.z) for p in landmarks], dtype=np.float32)


class FaceMeshWriter:
    """Streams one row per processed frame; ``close()`` writes ``<base>.facemesh.npz`` and returns its path.

    ``topology``: ``mediapipe_topology()`` (default, needs MediaPipe at close) or a dict like it (tests)."""

    def __init__(self, path_base: str, meta: dict, topology: Optional[dict] = None, landmarks: int = LANDMARKS):
        os.makedirs(os.path.dirname(os.path.abspath(path_base)) or ".", exist_ok=True)
        self.path = path_base + EXTENSION
        self.part_path = path_base + ".facemesh.part"
        self.meta = dict(meta)
        self.topology = topology
        self.landmarks = int(landmarks)
        self._fh = open(self.part_path, "wb")
        self._t: list[float] = []
        self._frame: list[int] = []
        self._face: list[int] = []
        self._matrix: list[np.ndarray] = []
        self._any_matrix = False
        self._nan_row = np.full((self.landmarks, 3), np.nan, dtype=np.float32)
        self._nan_matrix = np.full((4, 4), np.nan, dtype=np.float32)
        self.closed = False

    @property
    def frames(self) -> int:
        return len(self._t)

    @property
    def faces(self) -> int:
        return sum(self._face)

    def write(self, t_ms: float, frame: int, landmarks=None, matrix=None) -> None:
        """One processed frame. ``landmarks`` None = no face in this frame (a NaN row, ``face = 0``)."""
        if self.closed:
            raise ValueError("writer is closed")
        t_ms = float(t_ms)
        if self._t and not t_ms >= self._t[-1]:
            raise ValueError(f"time goes back: {t_ms} after {self._t[-1]}")
        if landmarks is None:
            row, face = self._nan_row, 0
        else:
            row = landmarks_array(landmarks)
            if row.shape != (self.landmarks, 3):
                raise ValueError(f"expected {self.landmarks} landmarks, got {row.shape}")
            face = 1
        self._fh.write(np.ascontiguousarray(row, dtype="<f4").tobytes())
        if matrix is not None and face:
            self._matrix.append(np.asarray(matrix, dtype=np.float32).reshape(4, 4))
            self._any_matrix = True
        else:
            self._matrix.append(self._nan_matrix)
        self._t.append(t_ms)
        self._frame.append(int(frame))
        self._face.append(face)

    def write_values(self, t_ms: float, frame: int, values: Optional[dict]) -> None:
        """The tracker / analysis ``values`` dict (``pipeline.FacePipeline``): its ``landmarks`` and ``matrix``."""
        if values is None or values.get("landmarks") is None:
            self.write(t_ms, frame, None)
        else:
            self.write(t_ms, frame, values["landmarks"], values.get("matrix"))

    def close(self) -> str:
        """Pack the ``.npz`` (and delete the ``.part``); returns the path."""
        if self.closed:
            return self.path
        self._fh.close()
        self.closed = True
        topology = self.topology if self.topology is not None else mediapipe_topology()
        n = len(self._t)
        points = np.fromfile(self.part_path, dtype="<f4").reshape(n, self.landmarks, 3) if n else \
            np.zeros((0, self.landmarks, 3), dtype=np.float32)
        t = np.asarray(self._t, dtype=np.float64)
        meta = dict(self.meta)
        meta.update(
            schema=SCHEMA,
            landmarks=self.landmarks,
            frames=n,
            frames_with_face=int(sum(self._face)),
            duration_ms=round(float(t[-1] - t[0]), 3) if n else 0.0,
            first_t_ms=float(t[0]) if n else 0.0,
            topology=dict(source=topology.get("source", "?"), triangles=int(len(topology["triangles"]))),
            has_matrix=self._any_matrix,
            arrays={k: list(v) for k, v in ARRAYS.items()},
            conventions=CONVENTIONS,
            geometry_sha256=hashlib.sha256(np.ascontiguousarray(points).tobytes()).hexdigest(),
        )
        arrays = dict(
            meta_json=np.frombuffer(json.dumps(meta, indent=1).encode("utf-8"), dtype=np.uint8),
            t_ms=t, frame=np.asarray(self._frame, dtype=np.int64), face=np.asarray(self._face, dtype=np.uint8),
            points=points,
            triangles=np.asarray(topology["triangles"], dtype=np.int32),
            iris_loops=np.asarray(topology.get("iris_loops", np.zeros((0, 4))), dtype=np.int32),
            iris_centres=np.asarray(topology.get("iris_centres", np.zeros((0,))), dtype=np.int32),
        )
        if self._any_matrix:
            arrays["matrix"] = np.stack(self._matrix) if n else np.zeros((0, 4, 4), dtype=np.float32)
        tmp = self.path + ".tmp.npz"
        np.savez(tmp, **arrays)
        os.replace(tmp, self.path)
        os.remove(self.part_path)
        self.meta = meta
        return self.path


def read_face_mesh(path: str) -> tuple[dict, dict]:
    """-> (meta, arrays) - a plain reader for the experiment's own checks (Mirai's validating reader is
    ``src/mirai/media/face_mesh.py``)."""
    with np.load(path, allow_pickle=False) as z:
        arrays = {k: z[k] for k in z.files}
    meta = json.loads(bytes(arrays.pop("meta_json")).decode("utf-8"))
    return meta, arrays
