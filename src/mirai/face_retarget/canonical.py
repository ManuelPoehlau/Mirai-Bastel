"""MediaPipe's canonical face (AD-051 §9, E-6): 468 points (cm; x = subject's left, y up, z toward the viewer) and the
852 triangles of the face-mesh tessellation, vendored as a data asset so the room does not need the git-ignored
``face_landmarker.task``.

Source: the geometry metadata (``geometry_pipeline_metadata_landmarks.binarypb``, `GeometryPipelineMetadata.canonical_mesh`)
inside MediaPipe's ``face_landmarker.task`` (float16/1, sha256 64184e22…9ff); the tessellation as every
``mirai-face-mesh/1`` file carries it. Both are MediaPipe's, Apache-2.0 (``data/NOTICE``). `SOURCE_SHA256` is the hash
of that metadata block (the profile's ``source.canonical_sha256``, design §7.1); `ARRAYS_SHA256` the hash of the arrays
as stored here - `load` refuses a file that does not match it.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parent / "data" / "mediapipe_canonical_face.npz"
SCHEME = "mediapipe-face-mesh-468"
SOURCE_SHA256 = "bdbcda96dfcb7da883da124aaa2c55dee49770d934f0fcc71747f8c21bdc75b4"
ARRAYS_SHA256 = "2c189b7c9524be9e55aaeaae5d89d3195a43cc69bcd5737d03ec937e277d4852"
LANDMARKS = 468


class CanonicalMissing(RuntimeError):
    """The vendored canonical face is missing or does not match its hash (AD-051 §11: the room is refused)."""


def arrays_sha256(points: np.ndarray, triangles: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(points, dtype="<f8").tobytes()
                          + np.ascontiguousarray(triangles, dtype="<i4").tobytes()).hexdigest()


@lru_cache(maxsize=1)
def load() -> tuple[np.ndarray, np.ndarray]:
    """(points (468, 3) float64, triangles (852, 3) int64), read-only arrays. Raises `CanonicalMissing`."""
    try:
        with np.load(DATA, allow_pickle=False) as z:
            points = np.asarray(z["points"], dtype=np.float64)
            triangles = np.asarray(z["triangles"], dtype=np.int64)
    except (OSError, KeyError, ValueError) as exc:
        raise CanonicalMissing(f"MediaPipe-Standardgesicht fehlt ({DATA.name}: {exc})") from exc
    if points.shape != (LANDMARKS, 3) or triangles.ndim != 2 or triangles.shape[1] != 3:
        raise CanonicalMissing("MediaPipe-Standardgesicht fehlt (falsche Form)")
    if arrays_sha256(points, triangles) != ARRAYS_SHA256:
        raise CanonicalMissing("MediaPipe-Standardgesicht fehlt (Prüfsumme weicht ab)")
    points.flags.writeable = False
    triangles.flags.writeable = False
    return points, triangles


def points() -> np.ndarray:
    return load()[0]


def topology() -> np.ndarray:
    return load()[1]
