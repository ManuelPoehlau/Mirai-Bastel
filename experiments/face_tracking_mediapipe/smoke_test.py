"""Schritt 0 / step 0: does MediaPipe Face Landmarker start and compute on THIS CPU?

The Linux build of mediapipe 1.4.0 refuses CPUs without AVX/AES/SSE4.2 (checked under a Penryn emulator, report §2).
The Windows DLL has no such check and is mostly SSE2 code; only the Q9550 itself can prove it runs. This script:
import, model load, one IMAGE-mode inference on a test portrait (or one webcam frame with --camera), and prints
what came back. A crash with no Python traceback ("Illegal instruction", or the window just closes) = the CPU lacks
an instruction the build needs.

    python smoke_test.py            # test portrait (downloaded once from MediaPipe's public test assets)
    python smoke_test.py --camera 0 # one frame from the webcam instead
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request

import numpy as np

import common
import gaze

PORTRAIT_URL = "https://storage.googleapis.com/mediapipe-assets/portrait.jpg"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--camera", type=int, default=None, help="use one webcam frame instead of the test portrait")
    ap.add_argument("--image", default=None, help="use this image file")
    ap.add_argument("--backend", default="dshow", choices=["dshow", "msmf", "any"])
    a = ap.parse_args()

    header = common.machine_header()
    print("Maschine:", json.dumps(header, ensure_ascii=False))
    t0 = time.perf_counter()
    import cv2
    t_cv = time.perf_counter() - t0
    mp, vision, _, t_mp = common.import_mediapipe()
    print(f"[1/4] import ok: opencv {t_cv:.2f} s, mediapipe {t_mp:.2f} s")

    model = common.ensure_model()
    t0 = time.perf_counter()
    lm = common.create_landmarker("image", model)
    t_create = time.perf_counter() - t0
    print(f"[2/4] Modell geladen / model created: {t_create:.2f} s")

    if a.camera is not None:
        cap, size = common.open_camera(a.camera, 640, 480, a.backend)
        ok, bgr = cap.read()
        cap.release()
        src = f"camera {a.camera} {size}"
    else:
        path = a.image or os.path.join(common.HERE, "models", "portrait.jpg")
        if not os.path.exists(path):
            urllib.request.urlretrieve(PORTRAIT_URL, path)
        bgr = cv2.imread(path)
        src = os.path.basename(path)
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    img = common.to_mp_image(rgb)
    times = []
    res = None
    for _ in range(6):
        t0 = time.perf_counter()
        res = lm.detect(img)
        times.append((time.perf_counter() - t0) * 1000)
    print(f"[3/4] Inferenz / inference on {src} {rgb.shape[1]}x{rgb.shape[0]}: first {times[0]:.1f} ms, "
          f"then {np.median(times[1:]):.1f} ms (median of 5)")

    if not res.face_landmarks:
        print("[4/4] KEIN Gesicht gefunden / no face found. MediaPipe laeuft aber (kein Absturz).")
        return 2
    v = gaze.frame_values(res.face_landmarks[0], rgb.shape[1], rgb.shape[0], res.face_blendshapes[0],
                          res.facial_transformation_matrixes[0] if res.facial_transformation_matrixes else None)
    bs = v["bs"]
    print(f"[4/4] Gesicht gefunden: {len(res.face_landmarks[0])} landmarks, {len(bs)} blendshapes, "
          f"matrix {'ja' if v['head'] else 'nein'}")
    print("      head yaw/pitch/roll: " + ", ".join(f"{v['head'][k]:+.1f}" for k in ("yaw", "pitch", "roll")))
    print(f"      gaze_x {v['norm']['gaze_x']:+.2f}  gaze_y {v['norm']['gaze_y']:+.2f} (uncalibrated)")
    print("      " + "  ".join(f"{k}={bs.get(k, 0):.2f}" for k in ("eyeBlinkLeft", "eyeBlinkRight", "jawOpen")))
    lm.close()
    print("\nERGEBNIS: MediaPipe laeuft auf dieser CPU. / RESULT: MediaPipe runs on this CPU.")
    os.makedirs(common.RESULTS_DIR, exist_ok=True)
    out = os.path.join(common.RESULTS_DIR, f"smoke_{time.strftime('%Y%m%d_%H%M%S')}.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(dict(header=header, import_s=dict(opencv=t_cv, mediapipe=t_mp), create_s=t_create,
                       infer_ms=times, source=src, landmarks=len(res.face_landmarks[0]), blendshapes=len(bs)),
                  fh, indent=2)
    print("Gespeichert:", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
