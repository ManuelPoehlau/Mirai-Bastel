"""Gaze, lid and head values from MediaPipe Face Landmarker output - pure NumPy, no MediaPipe import.

Everything here is computed by this spike, not delivered by MediaPipe. MediaPipe delivers 478 normalized landmarks
(468 face mesh + 10 iris), 52 blendshape scores and a 4x4 facial transformation matrix; see the report
docs/research/MEDIAPIPE_FACE_TRACKING_FEASIBILITY_2026-12-17.md §3.

Conventions (chosen to match Mirai, AD-048 and the Eye-room gaze pad):

* The camera image is used **unmirrored**. "Viewer's left" = image left = the subject's anatomical right eye.
  Eye keys "L"/"R" are viewer-relative, as Manu decided for bone names on 2026-12-17 ("Links" = seen from the front).
* Per eye: ``side`` + = toward that eye's temple, ``height`` + = up (as AD-048 ``GazeAngles``).
* Combined: ``gaze_x`` + = the eyes look toward the viewer's right (as the gaze pad: "yaw degrees right as seen facing
  the eyes"), ``gaze_y`` + = up.
* Head: ``yaw`` + = face turned toward the viewer's right, ``pitch`` + = face up, ``roll`` + = head tilted
  counter-clockwise as the viewer sees it. Degrees.

Raw eye values are ratios of image distances inside one eye (iris offset / eye width), so they do not depend on the
image resolution. Mapping them to -1..+1 needs a per-person calibration (``Calibration``); without one, ``DEFAULT_*``
ranges are used, which are assumptions, not measurements.
"""

from __future__ import annotations

import dataclasses
import json
import math
from typing import Optional

import numpy as np

# MediaPipe face mesh indices (canonical face model; anatomical sides of the subject).
# Subject's right eye = image left (unmirrored) = viewer's left -> key "L".
EYES = {
    "L": dict(outer=33, inner=133, upper=159, lower=145, iris=468, ring=(469, 470, 471, 472)),
    "R": dict(outer=263, inner=362, upper=386, lower=374, iris=473, ring=(474, 475, 476, 477)),
}
NUM_LANDMARKS_WITH_IRIS = 478

# Uncalibrated fallback: raw side/height that counts as full deflection (1.0). Assumption, not measured: the iris
# centre travels roughly a quarter of the eye width sideways and less vertically. eye_test.py replaces these.
DEFAULT_SIDE_RANGE = 0.25
DEFAULT_HEIGHT_RANGE = 0.12
DEFAULT_OPEN = 0.30  # lid gap / eye width of an open eye (assumption)

# Blendshape names MediaPipe uses. Which physical eye "Left" means is NOT assumed: eye_test.py measures it (wink step).
EYE_BLENDSHAPES = (
    "eyeBlinkLeft", "eyeBlinkRight", "eyeLookUpLeft", "eyeLookUpRight", "eyeLookDownLeft", "eyeLookDownRight",
    "eyeLookInLeft", "eyeLookInRight", "eyeLookOutLeft", "eyeLookOutRight", "eyeSquintLeft", "eyeSquintRight",
    "eyeWideLeft", "eyeWideRight", "jawOpen",
)


@dataclasses.dataclass
class EyeRaw:
    side: float      # + toward temple, iris offset from eye centre / eye width
    height: float    # + up, iris offset from the corner line / eye width
    openness: float  # lid gap (upper-lower lid landmark) / eye width
    width_px: float  # eye width in pixels (corner to corner) - for judging how many pixels the measurement rests on
    iris_px: float   # iris diameter in pixels (mean of the two ring diameters)


@dataclasses.dataclass
class Calibration:
    """Per eye: neutral raw values and the raw deflection that maps to +-1. Written by eye_test.py."""

    neutral: dict  # eye -> {"side":, "height":, "openness":}
    side_pos: dict  # eye -> raw side delta at full temple-ward look (positive number)
    side_neg: dict  # eye -> raw side delta at full nose-ward look (positive number)
    height_pos: dict
    height_neg: dict
    source: str = "eye_test"

    @classmethod
    def default(cls) -> "Calibration":
        n = {e: {"side": 0.0, "height": 0.0, "openness": DEFAULT_OPEN} for e in EYES}
        s = {e: DEFAULT_SIDE_RANGE for e in EYES}
        h = {e: DEFAULT_HEIGHT_RANGE for e in EYES}
        return cls(n, dict(s), dict(s), dict(h), dict(h), source="default (uncalibrated assumption)")

    def to_json(self) -> str:
        return json.dumps(dataclasses.asdict(self), indent=2)

    @classmethod
    def load(cls, path: str) -> "Calibration":
        with open(path, "r", encoding="utf-8") as fh:
            return cls(**json.load(fh))


def landmarks_px(landmarks, width: int, height: int) -> np.ndarray:
    """MediaPipe NormalizedLandmark list (or an (N,2/3) array in 0..1) -> (N,2) pixel coordinates."""
    if isinstance(landmarks, np.ndarray):
        arr = landmarks[:, :2].astype(np.float64)
    else:
        arr = np.array([(p.x, p.y) for p in landmarks], dtype=np.float64)
    return arr * np.array([width, height], dtype=np.float64)


def eye_raw(px: np.ndarray, eye: str) -> EyeRaw:
    """Raw iris position inside one eye. Corner-to-corner axis = x, its perpendicular toward the upper lid = up.
    Using the corner line as reference makes the value independent of head roll and of the image resolution."""
    ix = EYES[eye]
    inner, outer = px[ix["inner"]], px[ix["outer"]]
    axis = outer - inner
    width = float(np.hypot(*axis))
    if width < 1e-6:
        return EyeRaw(0.0, 0.0, 0.0, 0.0, 0.0)
    u = axis / width
    n = np.array([-u[1], u[0]])
    mid = (inner + outer) * 0.5
    if np.dot(px[ix["upper"]] - mid, n) < 0:  # make n point toward the upper lid (image y grows downward)
        n = -n
    iris = px[ix["iris"]]
    rel = iris - mid
    ring = px[list(ix["ring"])]
    iris_d = 0.5 * (np.hypot(*(ring[0] - ring[2])) + np.hypot(*(ring[1] - ring[3])))
    gap = float(np.dot(px[ix["upper"]] - px[ix["lower"]], n))
    return EyeRaw(
        side=float(np.dot(rel, u)) / width,
        height=float(np.dot(rel, n)) / width,
        openness=max(gap, 0.0) / width,
        width_px=width,
        iris_px=float(iris_d),
    )


def _scale(delta: float, pos: float, neg: float) -> float:
    r = delta / pos if delta >= 0 else delta / neg
    return float(max(-1.5, min(1.5, r)))


def normalize(raw: dict, calib: Calibration) -> dict:
    """raw: eye -> EyeRaw. Returns per-eye side/height in about -1..+1 (clipped at +-1.5 so overshoot stays visible),
    lid closure 0..1 from the geometry, and the combined viewer-relative gaze_x / gaze_y."""
    out = {}
    for e, r in raw.items():
        n = calib.neutral[e]
        side = _scale(r.side - n["side"], calib.side_pos[e], calib.side_neg[e])
        height = _scale(r.height - n["height"], calib.height_pos[e], calib.height_neg[e])
        open0 = max(n["openness"], 1e-6)
        closure = float(max(0.0, min(1.0, 1.0 - r.openness / open0)))
        out[e] = dict(side=side, height=height, closure=closure)
    # temple of the viewer-left eye is on the viewer's left: looking to the viewer's right = -side there.
    out["gaze_x"] = 0.5 * (-out["L"]["side"] + out["R"]["side"])
    out["gaze_y"] = 0.5 * (out["L"]["height"] + out["R"]["height"])
    return out


def blendshape_dict(categories) -> dict:
    """MediaPipe Category list -> {name: score}."""
    return {c.category_name: float(c.score) for c in categories}


def blendshape_gaze(bs: dict, left_means: str = "subject") -> dict:
    """Second gaze estimate from MediaPipe's own eye blendshapes, mapped to the same conventions as ``normalize``.
    ``left_means``: which eye MediaPipe's "...Left" names - "subject" (the subject's anatomical left = viewer's
    right, ARKit's convention) or "viewer". Not assumed: eye_test.py measures it with the wink step."""
    if left_means == "subject":
        name = {"L": "Right", "R": "Left"}  # viewer-left eye = subject's right
    else:
        name = {"L": "Left", "R": "Right"}
    out = {}
    for e, s in name.items():
        side = bs.get(f"eyeLookOut{s}", 0.0) - bs.get(f"eyeLookIn{s}", 0.0)
        height = bs.get(f"eyeLookUp{s}", 0.0) - bs.get(f"eyeLookDown{s}", 0.0)
        out[e] = dict(side=side, height=height, blink=bs.get(f"eyeBlink{s}", 0.0),
                      squint=bs.get(f"eyeSquint{s}", 0.0), wide=bs.get(f"eyeWide{s}", 0.0))
    out["gaze_x"] = 0.5 * (-out["L"]["side"] + out["R"]["side"])
    out["gaze_y"] = 0.5 * (out["L"]["height"] + out["R"]["height"])
    return out


def head_angles(matrix: Optional[np.ndarray]) -> Optional[dict]:
    """Facial transformation matrix (canonical face -> camera space; camera x = image right, y = up, looking down -z)
    -> yaw / pitch / roll in degrees plus the translation (MediaPipe's units, about cm)."""
    if matrix is None:
        return None
    m = np.asarray(matrix, dtype=np.float64)
    r = m[:3, :3]
    # Remove scale (the geometry pipeline may scale the canonical model).
    sx = np.linalg.norm(r[:, 0]) or 1.0
    sy = np.linalg.norm(r[:, 1]) or 1.0
    sz = np.linalg.norm(r[:, 2]) or 1.0
    rn = r / np.array([sx, sy, sz])
    fwd = rn[:, 2]  # where the face's front points, in camera space
    yaw = math.atan2(fwd[0], fwd[2])
    pitch = math.atan2(fwd[1], math.hypot(fwd[0], fwd[2]))
    # R = Ry(yaw) @ Rx(-pitch) @ Rz(roll): remove yaw and pitch, what is left turns about the face's forward axis.
    cy, sy_, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(-pitch), math.sin(-pitch)
    ry = np.array([[cy, 0, sy_], [0, 1, 0], [-sy_, 0, cy]])
    rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
    rz = (ry @ rx).T @ rn
    roll = math.degrees(math.atan2(rz[1, 0], rz[0, 0]))
    yaw, pitch = math.degrees(yaw), math.degrees(pitch)
    return dict(yaw=yaw, pitch=pitch, roll=roll, tx=float(m[0, 3]), ty=float(m[1, 3]), tz=float(m[2, 3]),
                scale=float((sx + sy + sz) / 3.0))


# Mouth landmarks (MediaPipe face mesh): chin, nose bridge, inner lip centre top / bottom, outer eye corners (scale).
CHIN, NOSE_BRIDGE, LIP_TOP, LIP_BOTTOM, EYE_OUTER_L, EYE_OUTER_R = 152, 168, 13, 14, 33, 263


def landmarks_3d(landmarks, width: int, height: int) -> Optional[np.ndarray]:
    """(N,3) in pixels; MediaPipe's z is on roughly the x scale (image width). None when the input has no z."""
    if isinstance(landmarks, np.ndarray):
        if landmarks.shape[1] < 3:
            return None
        arr = landmarks[:, :3].astype(np.float64)
    else:
        arr = np.array([(p.x, p.y, p.z) for p in landmarks], dtype=np.float64)
    return arr * np.array([width, height, width], dtype=np.float64)


def mouth_values(landmarks, width: int, height: int) -> Optional[dict]:
    """Jaw and lip opening from the landmarks, as ratios of the outer-eye-corner span (resolution independent; in 3-D,
    so a head turn or nod changes them much less than 2-D distances). ``jaw``: chin to nose bridge - grows when the jaw
    drops, whatever the lips do. ``lips``: inner lip gap - 0 with closed lips, even when the jaw is open. Both are raw
    (person-specific); track_to_keys maps them to 0-100 %."""
    p = landmarks_3d(landmarks, width, height)
    if p is None or len(p) <= max(CHIN, NOSE_BRIDGE, LIP_TOP, LIP_BOTTOM, EYE_OUTER_L, EYE_OUTER_R):
        return None
    span = float(np.linalg.norm(p[EYE_OUTER_L] - p[EYE_OUTER_R]))
    if span <= 1e-9:
        return None
    return dict(jaw=float(np.linalg.norm(p[CHIN] - p[NOSE_BRIDGE])) / span,
                lips=float(np.linalg.norm(p[LIP_TOP] - p[LIP_BOTTOM])) / span)


def frame_values(landmarks, width: int, height: int, blendshapes=None, matrix=None,
                 calib: Optional[Calibration] = None, left_means: str = "subject") -> dict:
    """All per-frame values the tracker shows and exports, from one face's MediaPipe output."""
    calib = calib or Calibration.default()
    px = landmarks_px(landmarks, width, height)
    raw = {e: eye_raw(px, e) for e in EYES}
    norm = normalize(raw, calib)
    bs = blendshape_dict(blendshapes) if blendshapes is not None and not isinstance(blendshapes, dict) else (
        blendshapes or {})
    return dict(raw=raw, norm=norm, bs=bs, bs_gaze=blendshape_gaze(bs, left_means) if bs else None,
                head=head_angles(matrix), mouth=mouth_values(landmarks, width, height), iris_px={e: px[EYES[e]["iris"]] for e in EYES}, px=px)
