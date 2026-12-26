"""MediaPipe's own blend-shape scores of a take (AD-053 §6.1 step 4, §6.2 prior): read from the CSV
``mirai-face-track/0`` that ``analyze_video.py`` writes beside the ``.facemesh.npz`` (same base name).

The scores are a classifier's output, never a measurement (AD-053 E-b): they only suggest a frame per expression in
the ROM take and, with „MediaPipe-Hilfe“ on, pull the solve towards them. A take without the CSV, or a CSV without the
ARKit columns (older exports), simply has no scores.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from .vocabulary import NAMES

MEDIA_SUFFIX = ".facemesh.npz"


def csv_path_for(face_mesh_path) -> Path:
    p = Path(face_mesh_path)
    name = p.name
    base = name[: -len(MEDIA_SUFFIX)] if name.lower().endswith(MEDIA_SUFFIX) else p.stem
    return p.with_name(base + ".csv")


def read_scores(face_mesh_path, frames: np.ndarray) -> np.ndarray | None:
    """(N, 33) float32 per row of the take (its source frame numbers `frames`), NaN where the CSV has no value; None
    without a usable CSV."""
    path = csv_path_for(face_mesh_path)
    if not path.is_file():
        return None
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            fields = reader.fieldnames or []
            if "frame" not in fields or not any(n in fields for n in NAMES):
                return None
            by_frame: dict[int, list[float]] = {}
            for row in reader:
                try:
                    f = int(row["frame"])
                except (TypeError, ValueError):
                    continue
                vals = []
                for n in NAMES:
                    try:
                        vals.append(float(row.get(n) or "nan"))
                    except ValueError:
                        vals.append(float("nan"))
                by_frame[f] = vals
    except (OSError, UnicodeDecodeError, csv.Error):
        return None
    out = np.full((len(frames), len(NAMES)), np.nan, dtype=np.float32)
    for i, f in enumerate(np.asarray(frames, dtype=np.int64)):
        vals = by_frame.get(int(f))
        if vals is not None:
            out[i] = vals
    if not np.isfinite(out).any():
        return None
    return out
