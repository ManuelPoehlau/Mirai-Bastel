"""The eye columns of a take's CSV (``mirai-face-track/0``, written by ``analyze_video.py`` beside the ``.facemesh.npz``):
what the gaze and the lids are keyed from (AD-053 §6.3, P-10: the mappings of ``track_to_keys.py``).

Columns read (viewer-relative ``L_*`` / ``R_*``, as the export writes them): ``face``, ``gaze_x``, ``gaze_y`` (the
combined landmark gaze, calibrated to the person's own extremes, + = toward the viewer's right / up), ``L_closure`` /
``R_closure`` (0 open .. 1 closed, from the lid landmarks), ``eye_width_px``, and ``L_raw_open`` / ``R_raw_open`` (lid
gap / eye width, also above the calibrated opening: wide eyes) and
``bs_gaze_y`` (MediaPipe's own up / down score), both optional. A take without the CSV, or a CSV
without these columns, has no gaze and no lid values: the import then keys neither.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass

import numpy as np

from ..performer.scores import csv_path_for

COLUMNS = ("face", "gaze_x", "gaze_y", "L_closure", "R_closure", "eye_width_px", "L_raw_open", "R_raw_open",
           "bs_gaze_y")


@dataclass(frozen=True)
class EyeColumns:
    """Per row of the take (its frame numbers), NaN where the CSV has no value."""

    face: np.ndarray  # (N,) 0 / 1
    gaze_x: np.ndarray
    gaze_y: np.ndarray
    closure: dict  # "L" / "R" -> (N,)
    eye_width_px: np.ndarray
    openness: np.ndarray | None = None  # mean lid gap / eye width of both eyes; None = the CSV does not carry it
    raw_open: dict | None = None  # "L" / "R" -> (N,) lid gap / eye width per eye (`lid_range`)
    score_y: np.ndarray | None = None  # MediaPipe's look-up minus look-down score, + = up

    @property
    def has_gaze(self) -> bool:
        return bool(np.isfinite(self.gaze_x).any())

    def has_lid(self, side: str) -> bool:
        return bool(np.isfinite(self.closure[side]).any())


def read(face_mesh_path, frames: np.ndarray) -> EyeColumns | None:
    """The eye columns for the rows whose source frame numbers are `frames`; None without a usable CSV."""
    path = csv_path_for(face_mesh_path)
    if not path.is_file():
        return None
    by_frame: dict[int, list[float]] = {}
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            fields = reader.fieldnames or []
            if "frame" not in fields or not any(c in fields for c in COLUMNS[1:]):
                return None
            for row in reader:
                try:
                    f = int(row["frame"])
                except (TypeError, ValueError):
                    continue
                vals = []
                for c in COLUMNS:
                    try:
                        vals.append(float(row.get(c) or "nan"))
                    except ValueError:
                        vals.append(float("nan"))
                by_frame[f] = vals
    except (OSError, UnicodeDecodeError, csv.Error):
        return None
    out = np.full((len(frames), len(COLUMNS)), np.nan)
    for i, f in enumerate(np.asarray(frames, dtype=np.int64)):
        vals = by_frame.get(int(f))
        if vals is not None:
            out[i] = vals
    if not np.isfinite(out[:, 1:]).any():
        return None
    openness = 0.5 * (out[:, 6] + out[:, 7])
    return EyeColumns(face=out[:, 0], gaze_x=out[:, 1], gaze_y=out[:, 2],
                      closure={"L": out[:, 3], "R": out[:, 4]}, eye_width_px=out[:, 5],
                      openness=openness if np.isfinite(openness).any() else None,
                      raw_open={"L": out[:, 6], "R": out[:, 7]} if np.isfinite(out[:, 6:8]).any() else None,
                      score_y=out[:, 8] if np.isfinite(out[:, 8]).any() else None)
