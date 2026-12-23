"""Timestamped face-track export: one CSV (one row per frame) + one JSON sidecar (``<name>.meta.json``).

Deliberately tiny and readable without MediaPipe: replay.py and a future Mirai reader only need ``csv`` and ``json``.
Schema "mirai-face-track/0" is a proposal for discussion, not a Mirai format (no Mirai integration in this spike).
"""

from __future__ import annotations

import csv
import json
import os
from typing import Optional

SCHEMA = "mirai-face-track/0"

#: MediaPipe's full Face Landmarker blendshape set (52, `kBlendshapeNames` in its `face_blendshapes_graph.cc`,
#: the "52 ARKit expression blendshapes" the model guide names, plus MediaPipe's own `_neutral`; no `tongueOut` -
#: MediaPipe does not estimate the tongue). **Subject-relative** (ARKit's own convention: `...Left` is the
#: subject's left, e.g. their right eye as the camera sees it) - unlike this schema's `L_*` / `R_*` columns below,
#: which are viewer-relative. Written as its own columns (additive, §below) beside those derived ones, not instead
#: of them: existing readers (and older CSVs without these columns) are unaffected.
ARKIT_BLENDSHAPES = (
    "_neutral", "browDownLeft", "browDownRight", "browInnerUp", "browOuterUpLeft", "browOuterUpRight", "cheekPuff",
    "cheekSquintLeft", "cheekSquintRight", "eyeBlinkLeft", "eyeBlinkRight", "eyeLookDownLeft", "eyeLookDownRight",
    "eyeLookInLeft", "eyeLookInRight", "eyeLookOutLeft", "eyeLookOutRight", "eyeLookUpLeft", "eyeLookUpRight",
    "eyeSquintLeft", "eyeSquintRight", "eyeWideLeft", "eyeWideRight", "jawForward", "jawLeft", "jawOpen", "jawRight",
    "mouthClose", "mouthDimpleLeft", "mouthDimpleRight", "mouthFrownLeft", "mouthFrownRight", "mouthFunnel",
    "mouthLeft", "mouthLowerDownLeft", "mouthLowerDownRight", "mouthPressLeft", "mouthPressRight", "mouthPucker",
    "mouthRight", "mouthRollLower", "mouthRollUpper", "mouthShrugLower", "mouthShrugUpper", "mouthSmileLeft",
    "mouthSmileRight", "mouthStretchLeft", "mouthStretchRight", "mouthUpperUpLeft", "mouthUpperUpRight",
    "noseSneerLeft", "noseSneerRight",
)

# Column order of the CSV. Empty cell = no value (no face, or the value is undefined in that frame).
COLUMNS = [
    "t_ms",          # timestamp in ms from the start of the recording (camera/video time, monotonic)
    "frame",         # frame index in the source
    "face",          # 1 = a face was tracked in this frame, 0 = none
    "gaze_valid",    # 1 = both eyes open enough and wide enough in pixels for a gaze value (see meta.validity)
    "gaze_x", "gaze_y",                      # combined, viewer-relative, calibrated (-1..+1, clipped +-1.5)
    "L_side", "L_height", "L_closure",       # viewer-left eye (= subject's right eye), from landmarks
    "R_side", "R_height", "R_closure",       # viewer-right eye (= subject's left eye)
    "L_blink", "R_blink",                    # MediaPipe eyeBlink blendshape, mapped to the viewer-relative eye
    "L_squint", "R_squint", "L_wide", "R_wide",
    "bs_gaze_x", "bs_gaze_y",                # the same gaze from MediaPipe's eyeLook* blendshapes (second estimate)
    "jaw_open",                              # MediaPipe jawOpen blendshape 0..1
    "jaw_lm", "lips_lm",                     # landmark jaw (chin - nose bridge) and inner lip gap / eye-corner span
    "head_yaw", "head_pitch", "head_roll",   # degrees, from the facial transformation matrix
    "head_tx", "head_ty", "head_tz",         # matrix translation (MediaPipe units, about cm)
    "L_raw_side", "L_raw_height", "L_raw_open", "R_raw_side", "R_raw_height", "R_raw_open",  # uncalibrated ratios
    "eye_width_px", "iris_px",               # mean over both eyes: how many pixels the eye values rest on
    "infer_ms",                              # MediaPipe call time for this frame
    *ARKIT_BLENDSHAPES,                      # the full set, 0..1, subject-relative (added here, column order kept
                                              # stable for everything above - an older CSV just lacks these)
]

# Gaze is only marked valid when the measurement rests on enough pixels and the lids are open (spike heuristics).
MIN_EYE_WIDTH_PX = 18.0
MAX_CLOSURE_FOR_GAZE = 0.6


def row_from_values(t_ms: float, frame: int, values: Optional[dict], infer_ms: float, left_means: str) -> dict:
    row = {c: "" for c in COLUMNS}
    row.update(t_ms=f"{t_ms:.3f}", frame=frame, face=0, gaze_valid=0, infer_ms=f"{infer_ms:.3f}")
    if values is None:
        return row
    n, raw, head, bs = values["norm"], values["raw"], values["head"], values["bs"]
    ew = 0.5 * (raw["L"].width_px + raw["R"].width_px)
    ok = ew >= MIN_EYE_WIDTH_PX and max(n["L"]["closure"], n["R"]["closure"]) <= MAX_CLOSURE_FOR_GAZE
    f = lambda v: f"{v:.5f}"  # noqa: E731
    row.update(face=1, gaze_valid=int(ok), gaze_x=f(n["gaze_x"]), gaze_y=f(n["gaze_y"]),
               eye_width_px=f"{ew:.2f}", iris_px=f"{0.5 * (raw['L'].iris_px + raw['R'].iris_px):.2f}")
    for e in ("L", "R"):
        row[f"{e}_side"] = f(n[e]["side"])
        row[f"{e}_height"] = f(n[e]["height"])
        row[f"{e}_closure"] = f(n[e]["closure"])
        row[f"{e}_raw_side"] = f(raw[e].side)
        row[f"{e}_raw_height"] = f(raw[e].height)
        row[f"{e}_raw_open"] = f(raw[e].openness)
    g = values.get("bs_gaze")
    if g:
        for e in ("L", "R"):
            row[f"{e}_blink"] = f(g[e]["blink"])
            row[f"{e}_squint"] = f(g[e]["squint"])
            row[f"{e}_wide"] = f(g[e]["wide"])
        row["bs_gaze_x"] = f(g["gaze_x"])
        row["bs_gaze_y"] = f(g["gaze_y"])
        row["jaw_open"] = f(bs.get("jawOpen", 0.0))
    m = values.get("mouth")
    if m:
        row["jaw_lm"] = f(m["jaw"])
        row["lips_lm"] = f(m["lips"])
    if head:
        for k in ("yaw", "pitch", "roll", "tx", "ty", "tz"):
            row[f"head_{k}"] = f"{head[k]:.3f}"
    for name in ARKIT_BLENDSHAPES:  # the full set, raw (empty when run with --no-blendshapes: `bs` is then {})
        if name in bs:
            row[name] = f(bs[name])
    return row


class TrackWriter:
    """Streams rows to ``<path>.csv`` and writes ``<path>.meta.json`` on close (frame count, duration)."""

    def __init__(self, path_base: str, meta: dict):
        os.makedirs(os.path.dirname(os.path.abspath(path_base)) or ".", exist_ok=True)
        self.csv_path = path_base + ".csv"
        self.meta_path = path_base + ".meta.json"
        self.meta = dict(schema=SCHEMA, columns=COLUMNS, **meta)
        self._fh = open(self.csv_path, "w", newline="", encoding="utf-8")
        self._w = csv.DictWriter(self._fh, fieldnames=COLUMNS)
        self._w.writeheader()
        self.frames = 0
        self.faces = 0
        self.last_t = 0.0

    def write(self, row: dict) -> None:
        self._w.writerow(row)
        self.frames += 1
        self.faces += int(row["face"])
        self.last_t = float(row["t_ms"])

    def close(self) -> None:
        self._fh.close()
        self.meta.update(frames=self.frames, frames_with_face=self.faces, duration_ms=round(self.last_t, 3))
        with open(self.meta_path, "w", encoding="utf-8") as fh:
            json.dump(self.meta, fh, indent=2)


def read_track(path_base: str):
    """-> (meta dict, list of row dicts with floats; empty cells become None). Needs no MediaPipe."""
    if path_base.endswith(".csv"):
        path_base = path_base[:-4]
    with open(path_base + ".meta.json", "r", encoding="utf-8") as fh:
        meta = json.load(fh)
    rows = []
    with open(path_base + ".csv", "r", newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            rows.append({k: (float(v) if v != "" else None) for k, v in r.items()})
    return meta, rows


def standard_meta(source: str, width: int, height: int, model: str, calib_source: str, left_means: str,
                  running_mode: str, extra: Optional[dict] = None) -> dict:
    meta = dict(
        source=source,
        resolution=[width, height],
        model=os.path.basename(model),
        running_mode=running_mode,
        calibration=calib_source,
        blendshape_left_means=left_means,
        conventions=dict(
            image="unmirrored camera image",
            eyes="L/R = viewer's left/right seen from the front (L = subject's right eye)",
            side="+ toward that eye's temple", height="+ up",
            gaze_x="+ eyes look toward the viewer's right", gaze_y="+ up",
            head="yaw + face turned to viewer's right, pitch + up, roll + counter-clockwise as seen; degrees",
            closure="0 open (calibrated neutral) .. 1 closed, from lid landmarks",
            blink="MediaPipe eyeBlink blendshape score 0..1",
            jaw_lm="chin to nose bridge / outer eye-corner span, 3-D landmarks (raw, person-specific)",
            lips_lm="inner lip gap / outer eye-corner span, 3-D landmarks (raw; 0 = lips closed)",
        ),
        validity=dict(min_eye_width_px=MIN_EYE_WIDTH_PX, max_closure_for_gaze=MAX_CLOSURE_FOR_GAZE,
                      note="MediaPipe's Tasks API returns no per-frame confidence; 'face' and 'gaze_valid' are "
                           "this spike's flags"),
    )
    if extra:
        meta.update(extra)
    return meta
