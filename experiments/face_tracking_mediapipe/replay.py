"""Replay a recorded face track WITHOUT MediaPipe (needs only OpenCV + NumPy): shows that recorded data can drive
eyes on its own, the way Mirai would read it later. Two cartoon eyes follow gaze and close with blink.

    python replay.py recordings/track_20261217_150000.csv
    python replay.py recordings/x.csv --source blendshapes   # MediaPipe's eyeLook*/eyeBlink instead of landmarks
    python replay.py recordings/x.csv --summary              # only print statistics, no window

Keys: SPACE pause, Q/ESC quit. Plays at the recorded timestamps.
"""

from __future__ import annotations

import argparse
import sys
import time

import numpy as np

from export import read_track


def summary(meta, rows):
    print(f"{meta['source']}  {meta['resolution']}  {meta['frames']} Bilder, {meta['duration_ms'] / 1000:.1f} s, "
          f"Gesicht {meta['frames_with_face']}")
    for k in ("gaze_x", "gaze_y", "bs_gaze_x", "bs_gaze_y", "L_closure", "R_closure", "L_blink", "R_blink",
              "head_yaw", "head_pitch", "head_roll", "infer_ms", "eye_width_px"):
        v = np.array([r[k] for r in rows if r.get(k) is not None])
        if len(v):
            print(f"  {k:12s} mean {v.mean():+8.3f}  std {v.std():7.3f}  min {v.min():+8.3f}  max {v.max():+8.3f}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("track")
    ap.add_argument("--source", default="landmarks", choices=["landmarks", "blendshapes"])
    ap.add_argument("--summary", action="store_true")
    a = ap.parse_args()
    meta, rows = read_track(a.track)
    summary(meta, rows)
    if a.summary:
        return 0
    import cv2
    W, H = 640, 300
    win = "Replay (ohne MediaPipe)"
    t0 = time.perf_counter()
    i = 0
    paused = False
    while i < len(rows):
        r = rows[i]
        img = np.full((H, W, 3), 40, np.uint8)
        if a.source == "landmarks":
            gx, gy = r["gaze_x"], r["gaze_y"]
            close = {"L": r["L_closure"], "R": r["R_closure"]}
        else:
            gx, gy = r["bs_gaze_x"], r["bs_gaze_y"]
            close = {"L": r["L_blink"], "R": r["R_blink"]}
        for e, cx in (("L", W // 2 - 110), ("R", W // 2 + 110)):
            cy = H // 2
            cv2.ellipse(img, (cx, cy), (80, 50), 0, 0, 360, (230, 230, 230), -1)
            if gx is not None and gy is not None:
                px = int(cx + max(-1.3, min(1.3, gx)) * 45)
                py = int(cy - max(-1.3, min(1.3, gy)) * 25)
                cv2.circle(img, (px, py), 22, (120, 80, 40), -1)
                cv2.circle(img, (px, py), 9, (10, 10, 10), -1)
            c = close[e]
            if c is not None:
                lid = int(100 * max(0.0, min(1.0, c)))
                cv2.rectangle(img, (cx - 85, cy - 55), (cx + 85, cy - 55 + lid), (90, 120, 170), -1)
            cv2.putText(img, e, (cx - 5, cy + 75), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
        head = "" if r["head_yaw"] is None else \
            f"Kopf yaw {r['head_yaw']:+.0f} pitch {r['head_pitch']:+.0f} roll {r['head_roll']:+.0f}"
        cv2.putText(img, f"t {r['t_ms'] / 1000:6.2f}s  {a.source}  {head}", (10, 20), cv2.FONT_HERSHEY_SIMPLEX,
                    0.45, (200, 200, 200), 1)
        if not r["face"]:
            cv2.putText(img, "kein Gesicht", (10, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (80, 80, 230), 1)
        cv2.imshow(win, img)
        wait = max(1, int(r["t_ms"] - (time.perf_counter() - t0) * 1000)) if not paused else 30
        k = cv2.waitKey(wait) & 0xFF
        if k in (ord("q"), 27):
            break
        if k == ord(" "):
            paused = not paused
            t0 = time.perf_counter() - r["t_ms"] / 1000
        if not paused:
            i += 1
    cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
