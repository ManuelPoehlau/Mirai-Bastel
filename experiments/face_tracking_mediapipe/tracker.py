"""Live webcam tracker (the prototype). Minimal OpenCV window: image with landmarks left, values right.

    python tracker.py                      # webcam 0, 640x480, VIDEO mode
    python tracker.py --mode live_stream   # MediaPipe's asynchronous mode (drops frames it cannot keep up with)
    python tracker.py --video clip.mp4     # a video file instead of the webcam
    python tracker.py --phone              # phone camera via the Darts capture service (session already running)
    python tracker.py --phone --phone-start --facing front --size 640x480   # tracker starts service + session
    python tracker.py --mirai --mode live_stream   # also sends every result to a running Mirai („Live-Vorschau“)

Tasten / keys (window must have focus):
    SPACE  Tracking an/aus (start/stop)      1/2/3/4  640x480 / 480x360 / 320x240 / 1280x720 (nicht bei --phone)
    C      Neutral kalibrieren: 1 s geradeaus in die Kamera schauen
    R      Aufnahme an/aus -> recordings/<zeit>.csv + .meta.json (+ .facemesh.npz, alle 478 Punkte; --no-mesh: ohne)
    M      Vorschau spiegeln (nur Anzeige, die Daten bleiben ungespiegelt)
    D      alle 468 Punkte zeigen            Q / ESC  beenden
    B      Rueckblick an/aus: die letzten Sekunden (--review, Standard 3 s) anhalten und mit der Maus (ziehen)
           oder den Pfeiltasten links/rechts (oder , .) durchgehen; das Tracking und eine Aufnahme laufen weiter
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
import face_mesh_export
import gaze
import mirai_link
import overlay
import phone_source
from pipeline import FacePipeline

RES_KEYS = {ord("1"): "640x480", ord("2"): "480x360", ord("3"): "320x240", ord("4"): "1280x720"}
ARROW_LEFT = (0x250000, 65361, 2)  # cv2.waitKeyEx codes: Windows, GTK, Cocoa
ARROW_RIGHT = (0x270000, 65363, 3)
REVIVE_S = 5.0  # phone: no frame for this long -> restart our session (STOP + START), again every REVIVE_S
MAX_DISPLAY_H = 720  # portrait phone frames (720x1280) are shown smaller; landmarks and data stay full size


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
        size = common.oriented(self.size, frame.shape)  # a portrait video is scaled, never squashed
        if (frame.shape[1], frame.shape[0]) != size:
            frame = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
        return frame, ts, (t1 - t0) * 1000.0


class Review:
    """The last ``seconds`` of finished tracker images (picture, overlay and value panel), to look back at what the
    tracker did while one looked away. It keeps references to images that are drawn anyway (no copy, no encoding);
    memory ~ seconds x fps x image size (3 s at 18/s of a 720x830 image ~ 100 MB). ``toggle`` freezes a snapshot:
    tracking and recording go on behind it. Each entry also keeps the frame id (phone: the service's seq), so a later
    link to the Darts ring buffer can find the same frame."""

    def __init__(self, seconds: float):
        self.seconds = max(0.0, seconds)
        self.buf = collections.deque()
        self.snap = None
        self.idx = 0

    def add(self, t: float, frame_id, canvas):
        if self.seconds <= 0:
            return
        self.buf.append((t, frame_id, canvas))
        while self.buf and t - self.buf[0][0] > self.seconds:
            self.buf.popleft()

    @property
    def active(self) -> bool:
        return self.snap is not None

    def toggle(self) -> bool:
        if self.snap is None and len(self.buf) > 1:
            self.snap = list(self.buf)
            self.idx = len(self.snap) - 1
        else:
            self.snap = None
        return self.active

    def step(self, d: int):
        if self.snap:
            self.idx = min(max(self.idx + d, 0), len(self.snap) - 1)

    def seek(self, frac: float):
        if self.snap:
            self.idx = int(round(min(max(frac, 0.0), 1.0) * (len(self.snap) - 1)))

    def view(self):
        t, frame_id, canvas = self.snap[self.idx]
        img = canvas.copy()
        h, w = img.shape[:2]
        dt = t - self.snap[-1][0]
        cv2.rectangle(img, (0, h - 46), (w, h), (25, 25, 25), -1)
        x = int(round(self.idx / max(len(self.snap) - 1, 1) * (w - 1)))
        cv2.line(img, (0, h - 8), (w, h - 8), overlay.GREY, 2)
        cv2.line(img, (x, h - 16), (x, h), overlay.RED, 4)
        cv2.putText(img, f"RUECKBLICK {dt:+.2f} s  Bild {frame_id}   Maus ziehen / Pfeile, B = live", (8, h - 24),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, overlay.YELLOW, 1, cv2.LINE_AA)
        return img


def window_closed(win: str) -> bool:
    """The window's X was clicked (otherwise the next imshow would open it again)."""
    try:
        return cv2.getWindowProperty(win, cv2.WND_PROP_VISIBLE) < 1
    except cv2.error:
        return True


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--backend", default="dshow", choices=["dshow", "msmf", "any"])
    ap.add_argument("--video", default=None, help="video file instead of the webcam")
    ap.add_argument("--res", default="640x480", choices=list(common.RESOLUTIONS))
    ap.add_argument("--mode", default="video", choices=["video", "live_stream", "image"])
    ap.add_argument("--calib", default=None, help="calibration JSON from eye_test.py")
    ap.add_argument("--review", type=float, default=3.0,
                    help="seconds kept for the look-back (key B); 0 = off")
    ap.add_argument("--left-means", default="subject", choices=["subject", "viewer"],
                    help="which eye MediaPipe's '...Left' blendshapes describe (eye_test.py measures it)")
    ap.add_argument("--mirai", action="store_true",
                    help="send every result to Mirai on this computer (panel Live-Vorschau); the picture here is then "
                         "redrawn only a few times per second, and without --calib the newest calibration is used")
    ap.add_argument("--mirai-port", type=int, default=mirai_link.PORT)
    phone_source.add_phone_args(ap)
    ap.add_argument("--save-canvas", default=None, help=argparse.SUPPRESS)  # testing: write the window image
    ap.add_argument("--exit-after", type=int, default=0, help=argparse.SUPPRESS)  # testing: stop after N frames
    ap.add_argument("--auto-keys", default="", help=argparse.SUPPRESS)  # testing: "30:c,60:r" = key at frame
    ap.add_argument("--no-mesh", action="store_true",
                    help="record no face-mesh geometry (<zeit>.facemesh.npz beside the CSV; AD-050)")
    a = ap.parse_args()
    if a.phone_start:
        a.phone = True
    if a.phone and a.video:
        ap.error("--phone und --video schliessen sich aus")
    if a.phone and not sys.platform.startswith("win"):
        ap.error("--phone gibt es nur unter Windows (rbe_capture_service.exe)")

    if a.mirai and a.calib is None:
        from analyze_video import newest_calibration  # the same one „Video analysieren“ takes
        a.calib = newest_calibration()
        print("Kalibrierung:", a.calib or "keine")
    calib = gaze.Calibration.load(a.calib) if a.calib else gaze.Calibration.default()
    _, _, _, t_import = common.import_mediapipe()
    pipe = FacePipeline(a.mode, calib, a.left_means)
    link = None
    if a.mirai:
        link = mirai_link.Sender(a.mirai_port)
        pipe.listener = link.send
    session = None
    if a.phone:
        session, src = phone_source.open_phone(a, ap)
    else:
        src = Source(a)
    meters = common.Meters()
    win = "Mirai MediaPipe Face Test"
    cv2.namedWindow(win, cv2.WINDOW_AUTOSIZE)
    review = Review(a.review)

    def on_mouse(event, x, _y, flags, _param):
        if review.active and canvas is not None and (event == cv2.EVENT_LBUTTONDOWN or (
                event == cv2.EVENT_MOUSEMOVE and flags & cv2.EVENT_FLAG_LBUTTON)):
            review.seek(x / max(canvas.shape[1] - 1, 1))
    cv2.setMouseCallback(win, on_mouse)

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
    rec_skip0 = 0
    submitted = {}  # live_stream: submitted timestamp (ms) -> frame id
    last_row_ts = None
    last_revive = 0.0
    hinted = False
    shown_wait = ""
    canvas = None
    last_draw = 0.0

    def finish_recording(w):
        if a.phone:
            w.meta["phone"]["frames_skipped"] = src.skipped - rec_skip0
            w.meta["phone"]["session_restarts_total"] = session.restarts if session else None
        w.close()
        if w.mesh is not None:  # AD-050: the geometry beside the CSV, same rows
            w.mesh.meta.update(time_source=w.meta.get("time_source", "camera clock (perf_counter)"))
            print("Face Mesh:", w.mesh.close())

    def record(w, t_ms, frame, values, infer_ms):
        w.write(export.row_from_values(t_ms, frame, values, infer_ms, a.left_means))
        if w.mesh is not None:
            w.mesh.write_values(t_ms, frame, values)

    while True:
        frame, ts, cap_ms = src.read()
        if frame is None:
            if not getattr(src, "waiting", False):
                break
            if src.wait_reason != shown_wait:  # phone: no new frame; keep the window, ask again
                print(" ", src.wait_reason)
                shown_wait = src.wait_reason
            if session and session.started and src.since_frame_s > REVIVE_S and \
                    time.perf_counter() - last_revive > REVIVE_S:
                last_revive = time.perf_counter()  # USB back? the dead scrcpy session must be started again
                print("  Sitzung neu starten:", session.revive())
            elif not session and src.since_frame_s > REVIVE_S and not hinted:
                hinted = True
                print("  Kommt nichts mehr: Sitzung im AHK-Tool neu starten (der Tracker wartet weiter).")
            if canvas is not None:
                cv2.putText(canvas, "WARTE AUF BILD", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, overlay.RED, 2)
                cv2.imshow(win, canvas)
            if (cv2.waitKey(1) & 0xFF) in (ord("q"), 27) or window_closed(win):
                break
            continue
        shown_wait, hinted = "", False
        frame_no += 1
        frame_id = src.frame_id if a.phone else frame_no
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
            if a.mode == "live_stream":  # remember which frame each submitted timestamp was (pipeline may bump it)
                submitted[pipe._last_ts] = frame_id
                while len(submitted) > 256:
                    submitted.pop(next(iter(submitted)))
            if writer and a.mode != "live_stream":
                record(writer, ts - rec_t0, frame_id, values, r["infer_ms"])
            elif writer and r["result_ts"] is not None and r["result_ts"] != last_row_ts:
                # LIVE_STREAM: the values belong to an earlier frame (result_ts), and a frame MediaPipe dropped has
                # none: one row per NEW result, with that frame's own time and number (phone audit Phase 4 fix)
                last_row_ts = r["result_ts"]
                if r["result_ts"] >= rec_t0:
                    record(writer, r["result_ts"] - rec_t0, submitted.get(r["result_ts"], frame_id), values,
                           r["infer_ms"])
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

        if link is not None and not a.exit_after and now - last_draw < mirai_link.PREVIEW_S and canvas is not None \
                and not review.active:
            # sending to Mirai: the picture here costs time the two programs need, so it is refreshed only now and then
            key_ex = cv2.waitKeyEx(1)
            if window_closed(win):
                break
            if key_ex == -1:
                continue
        else:
            key_ex = None
        last_draw = now
        t_draw0 = time.perf_counter()
        scale = 480.0 / frame.shape[0] if frame.shape[0] < 480 else \
            (MAX_DISPLAY_H / frame.shape[0] if frame.shape[0] > MAX_DISPLAY_H else 1.0)
        disp = cv2.resize(frame, None, fx=scale, fy=scale,
                          interpolation=cv2.INTER_NEAREST if scale > 1 else cv2.INTER_AREA) if scale != 1 else \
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
            (f"FPS {fps:5.1f}   {'Handy' if a.phone else 'Kamera'} {src.fps:.0f} fps", overlay.WHITE),
            (f"Inferenz {m('infer_ms'):5.1f} ms  Konv {m('convert_ms'):4.1f}  Post {m('post_ms'):4.1f}",
             overlay.WHITE),
            (f"Kamera-Warten {m('capture'):5.1f} ms  Zeichnen {m('draw'):4.1f} ms", overlay.WHITE),
            (f"Latenz {m('latency'):5.1f} ms" + (f"  verworfen {pipe.submitted - pipe.received}"
                                                  if a.mode == "live_stream" else ""), overlay.WHITE),
            (f"CPU Prozess {meter['cpu_proc'] or 0:4.0f}%  System {meter['cpu_sys'] or 0:4.0f}%  "
             f"RAM {meter['rss_mb'] or 0:4.0f} MB", overlay.WHITE),
        ]
        if a.phone:
            lines.append((f"Handy: Alter {src.last_age_ms:4.1f} ms  verworfen {src.skipped}  "
                          f"Warten {src.timeouts}", overlay.WHITE))
        if link is not None:
            lines.append((f"An Mirai: {link.sent} Ergebnisse" + (f"  ({link.failed} nicht gesendet)" if link.failed else ""),
                          overlay.GREEN))
        if writer:
            lines.append((f"AUFNAHME {writer.frames} Bilder", overlay.RED))
        if time.time() < status_until:
            lines.append((status_msg, overlay.YELLOW))
        lines.append(("SPACE C R M D B 1-4 Q", overlay.GREY))
        panel = overlay.build_panel(disp.shape[0], dict(lines=lines, calib=calib.source.split(" ")[0]), values)
        h = max(disp.shape[0], panel.shape[0])
        canvas = np.zeros((h, disp.shape[1] + panel.shape[1], 3), np.uint8)
        canvas[:disp.shape[0], :disp.shape[1]] = disp
        canvas[:panel.shape[0], disp.shape[1]:] = panel
        review.add(now, frame_id, canvas)
        cv2.imshow(win, review.view() if review.active else canvas)
        pressed = cv2.waitKeyEx(1)
        key_ex = pressed if key_ex in (None, -1) else key_ex  # a key pressed while the picture was not redrawn
        key = key_ex & 0xFF
        if frame_no in auto_keys:
            key = ord(auto_keys[frame_no])
        if a.exit_after and frame_no >= a.exit_after:
            if a.save_canvas:
                cv2.imwrite(a.save_canvas, canvas)
            key = ord("q")
        hist["draw"].append((time.perf_counter() - t_draw0) * 1000.0)

        if key in (ord("q"), 27) or window_closed(win):
            break
        if review.active and (key_ex in ARROW_LEFT or key == ord(",")):
            review.step(-1)
        elif review.active and (key_ex in ARROW_RIGHT or key == ord(".")):
            review.step(+1)
        elif key == ord("b"):
            if not review.toggle() and a.review <= 0:
                status_msg, status_until = "Rueckblick aus (--review 0)", time.time() + 3
        elif key == ord(" "):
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
                finish_recording(writer)
                status_msg, status_until = f"Gespeichert: {writer.csv_path}", time.time() + 5
                print("Gespeichert:", writer.csv_path)
                writer = None
            else:
                base = os.path.join(common.RECORDINGS_DIR, time.strftime("track_%Y%m%d_%H%M%S"))
                extra = dict(machine=common.machine_header(), calibration_values=calib.__dict__)
                if a.phone:
                    extra.update(time_source=phone_source.TIME_SOURCE, frame_column="service seq (gaps = skipped)",
                                 phone=dict(pipe=phone_source.FEED_PIPE, flipped_in_tracker=a.flip,
                                            session=session.describe() if session else "started outside the tracker",
                                            phone_fps_at_start=round(src.fps, 2)))
                writer = export.TrackWriter(base, export.standard_meta(
                    "phone (Darts capture service)" if a.phone else (a.video or f"camera {a.camera}"), *src.size,
                    common.MODEL_PATH, calib.source, a.left_means, a.mode, extra))
                writer.mesh = None if a.no_mesh else face_mesh_export.FaceMeshWriter(base, dict(
                    source=writer.meta["source"], resolution=list(src.size), running_mode=a.mode,
                    model=os.path.basename(common.MODEL_PATH), producer="tracker.py"))
                rec_t0 = ts
                rec_skip0 = src.skipped if a.phone else 0  # webcam/video sources have no skip count
        elif key in RES_KEYS and a.phone:
            status_msg, status_until = "Handy: Groesse mit --size / im AHK-Tool waehlen", time.time() + 3
        elif key in RES_KEYS:
            if writer:  # one recording = one resolution (the meta file states it)
                finish_recording(writer)
                print("Gespeichert (Aufloesung gewechselt):", writer.csv_path)
                status_msg, status_until = "Aufnahme beendet: Aufloesung gewechselt", time.time() + 5
                writer = None
            src.set_res(RES_KEYS[key])
            frame_times.clear()
            for d in hist.values():
                d.clear()
    if writer:
        finish_recording(writer)
        print("Gespeichert:", writer.csv_path)
    pipe.close()
    if link is not None:
        link.close()
        print(f"An Mirai gesendet: {link.sent} Ergebnisse")
    if a.phone:
        src.release()
        print(f"Handy: {src.frames} Bilder verarbeitet, {src.skipped} verworfen, {src.timeouts} mal gewartet")
    if session:
        session.close()
    cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
