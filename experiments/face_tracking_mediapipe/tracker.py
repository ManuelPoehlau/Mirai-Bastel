"""Live webcam tracker (the prototype). Minimal OpenCV window: image with landmarks left, values right.

    python tracker.py                      # webcam 0, 640x480, VIDEO mode
    python tracker.py --mode live_stream   # MediaPipe's asynchronous mode (drops frames it cannot keep up with)
    python tracker.py --video clip.mp4     # a video file instead of the webcam

Tasten / keys (window must have focus):
    SPACE  Tracking an/aus (start/stop)      1/2/3/4  640x480 / 480x360 / 320x240 / 1280x720
    C      Neutral kalibrieren: 1 s geradeaus in die Kamera schauen
    R      Aufnahme an/aus -> recordings/<zeit>.csv + .meta.json
    M      Vorschau spiegeln (nur Anzeige, die Daten bleiben ungespiegelt)
    D      alle 468 Punkte zeigen            Q / ESC  beenden
"""

from __future__ import annotations

import argparse
import collections
import os
import sys
import time

import cv2
import numpy as np

import common
import export
import gaze
import overlay
from pipeline import FacePipeline

RES_KEYS = {ord("1"): "640x480", ord("2"): "480x360", ord("3"): "320x240", ord("4"): "1280x720"}


class Source:
    """Webcam or video file. Delivers frames at the selected processing size (camera asked for it; if it delivers
    something else, the frame is scaled and ``scaled_from`` says so)."""

    def __init__(self, a):
        self.a = a
        self.video = a.video
        self.cap = None
        self.size = common.RESOLUTIONS[a.res]
        self.native = None
        self.open()

    def open(self):
        if self.cap is not None:
            self.cap.release()
        if self.video:
            self.cap = cv2.VideoCapture(self.video)
            self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30.0
            self.native = (int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
            self.frame_idx = 0
        else:
            self.cap, self.native = common.open_camera(self.a.camera, *self.size, backend=self.a.backend)
            self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 0.0
        self.t0 = time.perf_counter()

    def set_res(self, key: str):
        self.size = common.RESOLUTIONS[key]
        if not self.video:
            self.open()

    @property
    def scaled_from(self):
        return None if self.native == self.size else self.native

    def read(self):
        """-> (frame or None, timestamp ms, capture ms)."""
        t0 = time.perf_counter()
        ok, frame = self.cap.read()
        t1 = time.perf_counter()
        if not ok:
            return None, 0, 0
        if self.video:
            ts = self.frame_idx * 1000.0 / self.fps
            self.frame_idx += 1
            due = self.t0 + ts / 1000.0  # play at the file's speed, like a camera
            if due > t1:
                time.sleep(due - t1)
        else:
            ts = (t1 - self.t0) * 1000.0
        if (frame.shape[1], frame.shape[0]) != self.size:
            frame = cv2.resize(frame, self.size, interpolation=cv2.INTER_AREA)
        return frame, ts, (t1 - t0) * 1000.0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--backend", default="dshow", choices=["dshow", "msmf", "any"])
    ap.add_argument("--video", default=None, help="video file instead of the webcam")
    ap.add_argument("--res", default="640x480", choices=list(common.RESOLUTIONS))
    ap.add_argument("--mode", default="video", choices=["video", "live_stream", "image"])
    ap.add_argument("--calib", default=None, help="calibration JSON from eye_test.py")
    ap.add_argument("--left-means", default="subject", choices=["subject", "viewer"],
                    help="which eye MediaPipe's '...Left' blendshapes describe (eye_test.py measures it)")
    ap.add_argument("--save-canvas", default=None, help=argparse.SUPPRESS)  # testing: write the window image
    ap.add_argument("--exit-after", type=int, default=0, help=argparse.SUPPRESS)  # testing: stop after N frames
    ap.add_argument("--auto-keys", default="", help=argparse.SUPPRESS)  # testing: "30:c,60:r" = key at frame
    a = ap.parse_args()

    calib = gaze.Calibration.load(a.calib) if a.calib else gaze.Calibration.default()
    _, _, _, t_import = common.import_mediapipe()
    pipe = FacePipeline(a.mode, calib, a.left_means)
    src = Source(a)
    meters = common.Meters()
    win = "Mirai MediaPipe Face Test"
    cv2.namedWindow(win, cv2.WINDOW_AUTOSIZE)

    tracking, mirror, all_pts = True, False, False
    writer = None
    rec_t0 = 0.0
    calib_buf = None
    calib_t0 = 0.0
    auto_keys = {int(k): v for k, v in (x.split(":") for x in a.auto_keys.split(",") if x)}
    hist = collections.defaultdict(lambda: collections.deque(maxlen=60))
    frame_times = collections.deque(maxlen=60)
    meter = dict(cpu_proc=None, cpu_sys=None, rss_mb=None)
    last_meter = 0.0
    frame_no = 0
    status_msg, status_until = f"import {t_import:.1f}s, Modell {pipe.create_s:.1f}s", time.time() + 5
    values = None
    while True:
        frame, ts, cap_ms = src.read()
        if frame is None:
            break
        frame_no += 1
        now = time.perf_counter()
        frame_times.append(now)
        hist["capture"].append(cap_ms)
        if tracking:
            r = pipe.process(frame, ts)
            values = r["values"]
            for k in ("convert_ms", "infer_ms", "post_ms"):
                hist[k].append(r[k])
            if r["latency_ms"] is not None:
                hist["latency"].append(r["latency_ms"])
            if writer:
                writer.write(export.row_from_values(ts - rec_t0, frame_no, values, r["infer_ms"], a.left_means))
            if calib_buf is not None:
                if values is not None:
                    calib_buf.append(values["raw"])
                if time.perf_counter() - calib_t0 > 1.0:
                    if len(calib_buf) >= 5:
                        for e in gaze.EYES:
                            calib.neutral[e] = {k: float(np.median([b[e].__dict__[k] for b in calib_buf]))
                                                for k in ("side", "height", "openness")}
                        calib.source = "neutral via C key (ranges uncalibrated)"
                        pipe.calib = calib
                        status_msg = f"Neutral kalibriert ({len(calib_buf)} Bilder)"
                    else:
                        status_msg = "Kalibrierung: zu wenig Bilder mit Gesicht"
                    status_until = time.time() + 3
                    calib_buf = None
        else:
            values = None

        t_draw0 = time.perf_counter()
        scale = 480.0 / frame.shape[0] if frame.shape[0] < 480 else 1.0
        disp = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST) if scale != 1 else \
            frame.copy()
        if mirror:
            disp = cv2.flip(disp, 1)
        if values is not None:
            overlay.draw_face(disp, values, all_pts, mirror, scale)
        if now - last_meter > 0.5:
            meter = meters.sample()
            last_meter = now
        fps = (len(frame_times) - 1) / (frame_times[-1] - frame_times[0]) if len(frame_times) > 2 else 0.0
        m = lambda k: (sum(hist[k]) / len(hist[k])) if hist[k] else 0.0  # noqa: E731
        lines = [
            (f"{'TRACKING' if tracking else 'PAUSE'}  {a.mode}  {src.size[0]}x{src.size[1]}"
             + (f" (von {src.scaled_from[0]}x{src.scaled_from[1]})" if src.scaled_from else ""), overlay.GREEN),
            (f"FPS {fps:5.1f}   Kamera {src.fps:.0f} fps", overlay.WHITE),
            (f"Inferenz {m('infer_ms'):5.1f} ms  Konv {m('convert_ms'):4.1f}  Post {m('post_ms'):4.1f}",
             overlay.WHITE),
            (f"Kamera-Warten {m('capture'):5.1f} ms  Zeichnen {m('draw'):4.1f} ms", overlay.WHITE),
            (f"Latenz {m('latency'):5.1f} ms" + (f"  verworfen {pipe.submitted - pipe.received}"
                                                  if a.mode == "live_stream" else ""), overlay.WHITE),
            (f"CPU Prozess {meter['cpu_proc'] or 0:4.0f}%  System {meter['cpu_sys'] or 0:4.0f}%  "
             f"RAM {meter['rss_mb'] or 0:4.0f} MB", overlay.WHITE),
        ]
        if writer:
            lines.append((f"AUFNAHME {writer.frames} Bilder", overlay.RED))
        if time.time() < status_until:
            lines.append((status_msg, overlay.YELLOW))
        lines.append(("SPACE C R M D 1-4 Q", overlay.GREY))
        panel = overlay.build_panel(disp.shape[0], dict(lines=lines, calib=calib.source.split(" ")[0]), values)
        h = max(disp.shape[0], panel.shape[0])
        canvas = np.zeros((h, disp.shape[1] + panel.shape[1], 3), np.uint8)
        canvas[:disp.shape[0], :disp.shape[1]] = disp
        canvas[:panel.shape[0], disp.shape[1]:] = panel
        cv2.imshow(win, canvas)
        key = cv2.waitKey(1) & 0xFF
        if frame_no in auto_keys:
            key = ord(auto_keys[frame_no])
        if a.exit_after and frame_no >= a.exit_after:
            if a.save_canvas:
                cv2.imwrite(a.save_canvas, canvas)
            key = ord("q")
        hist["draw"].append((time.perf_counter() - t_draw0) * 1000.0)

        if key in (ord("q"), 27):
            break
        if key == ord(" "):
            tracking = not tracking
        elif key == ord("m"):
            mirror = not mirror
        elif key == ord("d"):
            all_pts = not all_pts
        elif key == ord("c"):
            calib_buf, calib_t0 = [], time.perf_counter()
            status_msg, status_until = "Kalibrierung: geradeaus schauen ...", time.time() + 2
        elif key == ord("r"):
            if writer:
                writer.close()
                status_msg, status_until = f"Gespeichert: {writer.csv_path}", time.time() + 5
                print("Gespeichert:", writer.csv_path)
                writer = None
            else:
                base = os.path.join(common.RECORDINGS_DIR, time.strftime("track_%Y%m%d_%H%M%S"))
                writer = export.TrackWriter(base, export.standard_meta(
                    a.video or f"camera {a.camera}", *src.size, common.MODEL_PATH, calib.source, a.left_means,
                    a.mode, dict(machine=common.machine_header(), calibration_values=calib.__dict__)))
                rec_t0 = ts
        elif key in RES_KEYS:
            if writer:  # one recording = one resolution (the meta file states it)
                writer.close()
                print("Gespeichert (Aufloesung gewechselt):", writer.csv_path)
                status_msg, status_until = "Aufnahme beendet: Aufloesung gewechselt", time.time() + 5
                writer = None
            src.set_res(RES_KEYS[key])
            frame_times.clear()
            for d in hist.values():
                d.clear()
    if writer:
        writer.close()
        print("Gespeichert:", writer.csv_path)
    pipe.close()
    cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
