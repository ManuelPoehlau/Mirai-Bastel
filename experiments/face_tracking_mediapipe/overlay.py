"""OpenCV drawing for the tracker window: landmarks on the image, a text/bar panel beside it. Technical, minimal."""

from __future__ import annotations

import cv2
import numpy as np

import gaze

PANEL_W = 340
FONT = cv2.FONT_HERSHEY_SIMPLEX
WHITE, GREY, GREEN, CYAN, YELLOW, RED, ORANGE = ((235, 235, 235), (140, 140, 140), (90, 220, 90), (230, 200, 60),
                                                 (60, 220, 230), (70, 70, 230), (40, 150, 250))
# Eye contours (face mesh) for drawing only.
EYE_CONTOUR = {
    "L": [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246],
    "R": [263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466],
}
SPARSE = [1, 4, 6, 10, 152, 234, 454, 61, 291, 13, 14, 70, 300, 105, 334]


def draw_face(img: np.ndarray, values: dict, all_points: bool = False, mirror: bool = False,
              scale: float = 1.0) -> None:
    """img may be the camera frame scaled by ``scale`` for display; landmarks are in camera-frame pixels."""
    px = values["px"] * scale
    w = img.shape[1]

    def P(i):
        x, y = px[i]
        return (int(round(w - 1 - x if mirror else x)), int(round(y)))

    if all_points:
        for i in range(min(468, len(px))):
            cv2.circle(img, P(i), 1, GREY, -1, cv2.LINE_AA)
    for i in SPARSE:
        cv2.circle(img, P(i), 2, CYAN, -1, cv2.LINE_AA)
    for e, idx in EYE_CONTOUR.items():
        pts = np.array([P(i) for i in idx], np.int32)
        cv2.polylines(img, [pts], True, GREEN, 1, cv2.LINE_AA)
        ix = gaze.EYES[e]
        r = max(1, int(round(values["raw"][e].iris_px * scale / 2)))
        cv2.circle(img, P(ix["iris"]), r, YELLOW, 1, cv2.LINE_AA)
        cv2.circle(img, P(ix["iris"]), 1, RED, -1)
        cv2.line(img, P(ix["inner"]), P(ix["outer"]), ORANGE, 1, cv2.LINE_AA)
        cv2.putText(img, e, (P(ix["outer"])[0] - 6, P(ix["outer"])[1] - 14), FONT, 0.4, ORANGE, 1, cv2.LINE_AA)


class Panel:
    def __init__(self, height: int):
        self.img = np.zeros((max(height, 780), PANEL_W, 3), np.uint8)
        self.y = 18

    def text(self, s: str, color=WHITE, scale=0.42):
        cv2.putText(self.img, s, (8, self.y), FONT, scale, color, 1, cv2.LINE_AA)
        self.y += 16

    def bar(self, label: str, v, lo=-1.0, hi=1.0, color=GREEN):
        x0, x1 = 120, PANEL_W - 50
        cv2.putText(self.img, label, (8, self.y), FONT, 0.38, WHITE, 1, cv2.LINE_AA)
        cv2.rectangle(self.img, (x0, self.y - 9), (x1, self.y - 1), (60, 60, 60), -1)
        if v is not None:
            zero = x0 + (x1 - x0) * (0 - lo) / (hi - lo) if lo < 0 else x0
            pos = x0 + (x1 - x0) * (min(max(v, lo), hi) - lo) / (hi - lo)
            cv2.rectangle(self.img, (int(min(zero, pos)), self.y - 9), (int(max(zero, pos)), self.y - 1), color, -1)
            cv2.putText(self.img, f"{v:+.2f}", (x1 + 4, self.y), FONT, 0.36, WHITE, 1, cv2.LINE_AA)
        self.y += 14

    def pad(self, pts, size=110):
        """2-D gaze pad: x = gaze_x (viewer's right +), y = gaze_y (up +). pts: [(x, y, color)]."""
        x0, y0 = 8, self.y
        cv2.rectangle(self.img, (x0, y0), (x0 + size, y0 + size), (70, 70, 70), 1)
        c = (x0 + size // 2, y0 + size // 2)
        cv2.line(self.img, (c[0], y0), (c[0], y0 + size), (50, 50, 50), 1)
        cv2.line(self.img, (x0, c[1]), (x0 + size, c[1]), (50, 50, 50), 1)
        for x, y, col in pts:
            if x is None:
                continue
            p = (int(c[0] + max(-1.2, min(1.2, x)) * size / 2.4),
                 int(c[1] - max(-1.2, min(1.2, y)) * size / 2.4))
            cv2.circle(self.img, p, 5, col, -1, cv2.LINE_AA)
        cv2.putText(self.img, "gruen=Landmarks  gelb=Blendshapes", (x0 + size + 6, y0 + 12), FONT, 0.32, GREY, 1)
        self.y += size + 14


def build_panel(height: int, status: dict, values) -> np.ndarray:
    p = Panel(height)
    for line, col in status.get("lines", []):
        p.text(line, col)
    p.y += 4
    if values is None:
        p.text("kein Gesicht / no face", RED)
        return p.img
    n, g, hd = values["norm"], values["bs_gaze"], values["head"]
    p.text(f"Blick (Landmarks, {status.get('calib', '')})", CYAN)
    p.bar("gaze_x", n["gaze_x"])
    p.bar("gaze_y", n["gaze_y"])
    for e in ("L", "R"):
        p.bar(f"{e} side/temple", n[e]["side"])
        p.bar(f"{e} height", n[e]["height"])
        p.bar(f"{e} closure", n[e]["closure"], 0, 1, ORANGE)
    if g:
        p.text("Blendshapes (MediaPipe)", CYAN)
        p.bar("bs gaze_x", g["gaze_x"], color=YELLOW)
        p.bar("bs gaze_y", g["gaze_y"], color=YELLOW)
        bs = values["bs"]
        for k in ("eyeBlinkLeft", "eyeBlinkRight", "eyeSquintLeft", "eyeSquintRight", "eyeWideLeft", "eyeWideRight",
                  "eyeLookInLeft", "eyeLookInRight", "eyeLookOutLeft", "eyeLookOutRight", "eyeLookUpLeft",
                  "eyeLookUpRight", "eyeLookDownLeft", "eyeLookDownRight", "jawOpen"):
            p.bar(k.replace("eye", "").replace("Left", " Le").replace("Right", " Ri"), bs.get(k, 0.0), 0, 1, YELLOW)
    if hd:
        p.text(f"Kopf yaw {hd['yaw']:+5.1f}  pitch {hd['pitch']:+5.1f}  roll {hd['roll']:+5.1f}", CYAN)
    p.pad([(n["gaze_x"], n["gaze_y"], GREEN), (g["gaze_x"] if g else None, g["gaze_y"] if g else None, YELLOW)])
    raw = values["raw"]
    p.text(f"Auge {0.5 * (raw['L'].width_px + raw['R'].width_px):.0f}px breit, Iris "
           f"{0.5 * (raw['L'].iris_px + raw['R'].iris_px):.1f}px", GREY)
    return p.img
