"""Offline: video file -> face-track export (CSV + meta JSON), no window, every frame analysed (VIDEO mode).

    python analyze_video.py mein_gesicht.mp4
    python analyze_video.py mein_gesicht.mp4 --res 480x360 --calib results/calibration_....json

Timestamps come from the frame number and the file's frame rate, so the export lines up with the video frame by frame
(Mirai's video reference, AD-047, uses the same frame grid). Prints how much faster or slower than real time it ran.
"""

from __future__ import annotations

import argparse
import os
import sys
import time

import cv2

import common
import export
import gaze
from pipeline import FacePipeline


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--res", default=None, choices=list(common.RESOLUTIONS),
                    help="scale frames to this size first (default: keep the video's size)")
    ap.add_argument("--out", default=None, help="output path without extension (default recordings/<video name>)")
    ap.add_argument("--calib", default=None)
    ap.add_argument("--left-means", default="subject", choices=["subject", "viewer"])
    ap.add_argument("--max-frames", type=int, default=0)
    a = ap.parse_args()

    cap = cv2.VideoCapture(a.video)
    if not cap.isOpened():
        raise SystemExit(f"Kann {a.video} nicht oeffnen")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    n_total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    native = (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    size = common.RESOLUTIONS[a.res] if a.res else native
    calib = gaze.Calibration.load(a.calib) if a.calib else gaze.Calibration.default()
    pipe = FacePipeline("video", calib, a.left_means)
    base = a.out or os.path.join(common.RECORDINGS_DIR, os.path.splitext(os.path.basename(a.video))[0])
    w = export.TrackWriter(base, export.standard_meta(
        os.path.basename(a.video), *size, common.MODEL_PATH, calib.source, a.left_means, "video",
        dict(video_fps=fps, video_native=list(native), machine=common.machine_header())))
    t_start = time.perf_counter()
    decode_ms = infer_ms = 0.0
    i = 0
    while True:
        t0 = time.perf_counter()
        ok, frame = cap.read()
        if not ok or (a.max_frames and i >= a.max_frames):
            break
        if (frame.shape[1], frame.shape[0]) != size:
            frame = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
        decode_ms += (time.perf_counter() - t0) * 1000
        ts = i * 1000.0 / fps
        r = pipe.process(frame, ts)
        infer_ms += r["infer_ms"]
        w.write(export.row_from_values(ts, i, r["values"], r["infer_ms"], a.left_means))
        i += 1
        if i % 100 == 0:
            el = time.perf_counter() - t_start
            print(f"  {i}/{n_total or '?'} Bilder, {i / el:.1f} Bilder/s")
    wall = time.perf_counter() - t_start
    w.meta.update(processing=dict(wall_s=wall, frames_per_s=i / wall if wall else 0, realtime_factor=(
        i / fps) / wall if wall else 0, decode_ms_mean=decode_ms / max(i, 1), infer_ms_mean=infer_ms / max(i, 1)))
    w.close()
    pipe.close()
    print(f"{i} Bilder in {wall:.1f} s = {i / wall:.1f} Bilder/s ({(i / fps) / wall:.2f}x Echtzeit); "
          f"Gesicht in {w.faces}/{i}; Inferenz {infer_ms / max(i, 1):.1f} ms, Dekodieren {decode_ms / max(i, 1):.1f} ms")
    print("Export:", w.csv_path, "+", os.path.basename(w.meta_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
