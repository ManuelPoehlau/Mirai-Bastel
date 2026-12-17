"""Performance benchmark for the reference PC: several resolutions (and modes), each for a fixed time.

    python benchmark.py                                  # webcam, 640x480 / 480x360 / 320x240, 60 s each, VIDEO mode
    python benchmark.py --modes video,live_stream        # also MediaPipe's asynchronous mode
    python benchmark.py --soak 600 --res 480x360         # one 10-minute run: does it get slower over time?
    python benchmark.py --video clip.mp4                 # a video file (looped) instead of the webcam: no camera limit
    python benchmark.py --phone-start --camera-id 1 --orientation 270 --size 640x480 --serial b88e1d73 \
                        --modes video,live_stream     # phone camera; --res = PC-side size (aspect kept, never larger)
    python benchmark.py ... --no-blendshapes             # what MediaPipe's blendshape network costs

Sit still and look into the camera while it runs (the jitter figures assume a still face). The window shows the
tracking (its cost is measured separately as "draw"); ``--no-show`` measures without any window.

Measured per frame and kept apart: capture (waiting for / decoding the frame), convert (BGR->RGB + MediaPipe image),
inference (the MediaPipe call), post (this spike's gaze maths), draw (overlay + imshow). Every second: process CPU,
system CPU, memory. Writes results/bench_<time>.json (all numbers) and results/bench_<time>.md (tables).
Latency here = frame delivered -> values ready; the camera's own delay before delivery cannot be measured in software
(for the phone: ``phone_source.py --flash`` measures screen -> frame on the PC). With the phone, also: frames the
phone delivered that MediaPipe did not take (drops), the frame's age in the service, and the capture service's own CPU
and memory (it decodes the phone's video, so it belongs to the cost).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

import cv2
import numpy as np

import common
import overlay
import phone_source
from pipeline import FacePipeline

WARMUP_S = 3.0


class PhoneCap:
    """The phone (Darts frame pipe) behind the cv2.VideoCapture-like read() the benchmark loop uses. Each read takes
    the newest frame (frames MediaPipe could not take are skipped in the service = the phone path's frame drops)."""

    def __init__(self, src):
        self.src = src
        self.skipped0 = src.skipped
        self.ages = []

    def read(self):
        while True:
            frame, _ts, _ = self.src.read()
            if frame is not None:
                self.ages.append(self.src.last_age_ms)
                return True, frame
            if not getattr(self.src, "waiting", False):
                return False, None
            print("  ", self.src.wait_reason)

    def release(self):
        pass

    @property
    def skipped(self):
        return self.src.skipped - self.skipped0


def open_source(a, size):
    if a.phone:
        cap = PhoneCap(a.phone_src)
        ok, frame = cap.read()
        if not ok:
            raise SystemExit("Handy liefert kein Bild")
        return cap, (frame.shape[1], frame.shape[0]), a.phone_src.fps or float(a.fps)
    if a.video:
        cap = cv2.VideoCapture(a.video)
        if not cap.isOpened():
            raise SystemExit(f"Kann {a.video} nicht oeffnen")
        return cap, (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))), \
            cap.get(cv2.CAP_PROP_FPS) or 30.0
    cap, native = common.open_camera(a.camera, *size, backend=a.backend)
    return cap, native, cap.get(cv2.CAP_PROP_FPS) or 0.0


def run_one(a, res_key: str, mode: str, duration: float, meters: common.Meters, window: str):
    size = common.RESOLUTIONS[res_key]
    cap, native, cam_fps = open_source(a, size)
    t_create0 = time.perf_counter()
    pipe = FacePipeline(mode, blendshapes=not a.no_blendshapes)
    create_s = time.perf_counter() - t_create0
    frames = []
    samples = []
    t_start = time.perf_counter()
    t_last_sample = t_start
    meters.sample()
    vid_i = 0
    first_infer = None
    while True:
        now = time.perf_counter()
        el = now - t_start
        if el > duration + WARMUP_S:
            break
        if a.video and not a.unpaced:  # behave like a camera: a new frame every 1/fps s, never earlier
            due = t_start + vid_i / cam_fps
            if due > now:
                time.sleep(due - now)
        t0 = time.perf_counter()
        ok, frame = cap.read()
        if not ok and a.video:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = cap.read()
        if not ok:
            print("  Bildquelle liefert nichts mehr")
            break
        target = common.oriented(size, frame.shape) if a.phone else size
        if a.phone and target[0] >= frame.shape[1]:
            target = (frame.shape[1], frame.shape[0])  # the phone's own size: never scaled up
        if (frame.shape[1], frame.shape[0]) != target:
            frame = cv2.resize(frame, target, interpolation=cv2.INTER_AREA)
        t1 = time.perf_counter()
        ts = vid_i * 1000.0 / cam_fps if a.video else (t1 - t_start) * 1000.0
        vid_i += 1
        r = pipe.process(frame, ts)
        if first_infer is None:
            first_infer = r["infer_ms"]
        t2 = time.perf_counter()
        draw_ms = 0.0
        if window:
            disp = frame.copy()
            if r["values"] is not None:
                overlay.draw_face(disp, r["values"])
            cv2.putText(disp, f"{res_key} {mode} {el:5.1f}/{duration + WARMUP_S:.0f}s  Q = abbrechen", (8, 18),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, (60, 220, 230), 1)
            cv2.imshow(window, disp)
            if (cv2.waitKey(1) & 0xFF) in (ord("q"), 27):
                raise KeyboardInterrupt
            draw_ms = (time.perf_counter() - t2) * 1000.0
        v = r["values"]
        frames.append(dict(
            t=t1 - t_start, capture_ms=(t1 - t0) * 1000.0, convert_ms=r["convert_ms"], infer_ms=r["infer_ms"],
            post_ms=r["post_ms"], draw_ms=draw_ms, latency_ms=r["latency_ms"], face=v is not None,
            result_ts=r["result_ts"], size=(frame.shape[1], frame.shape[0]),
            gaze_x=v["norm"]["gaze_x"] if v else None, gaze_y=v["norm"]["gaze_y"] if v else None,
            raw_side=(v["raw"]["L"].side + v["raw"]["R"].side) / 2 if v else None,
            yaw=v["head"]["yaw"] if v and v["head"] else None, eye_px=v["raw"]["L"].width_px if v else None))
        if now - t_last_sample >= 1.0:
            s = meters.sample()
            s["t"] = el
            samples.append(s)
            t_last_sample = now
    submitted, received = pipe.submitted, pipe.received
    pipe.close()
    cap.release()
    out = summarize(res_key, mode, native, cam_fps, create_s, first_infer, frames, samples, submitted, received,
                    duration)
    out["processed_size"] = list(frames[-1]["size"]) if frames else None
    if a.phone:
        meas = [f for f in frames if f["t"] >= WARMUP_S]
        n_ages = len(cap.ages)
        ages = cap.ages[n_ages - len(frames):] if n_ages >= len(frames) else cap.ages
        ages = [g for g, f in zip(ages, frames) if f["t"] >= WARMUP_S]
        lat = [f["latency_ms"] for f in meas]
        out["phone"] = dict(
            skipped=cap.skipped, phone_fps=a.phone_src.fps,
            drop_rate=cap.skipped / (cap.skipped + len(frames)) if frames else None,
            age_ms=common.stats(ages),
            # frame age when it left the service + our processing (+ the pipe transfer, < 1 ms): from the moment
            # the decoded frame existed to the values. The phone's own camera/USB/decode delay is not in it
            # (phone_source.py --flash measures that).
            pc_latency_ms=common.stats([g + (l or 0.0) for g, l in zip(ages, lat)]))
    return out


def jitter(seq):
    """Median absolute frame-to-frame change - a still face should give ~0."""
    v = np.array([x for x in seq if x is not None], dtype=float)
    return float(np.median(np.abs(np.diff(v)))) if len(v) > 2 else None


def summarize(res_key, mode, native, cam_fps, create_s, first_infer, frames, samples, submitted, received,
              duration):
    meas = [f for f in frames if f["t"] >= WARMUP_S]
    # Jitter only over frames that carry a NEW result (live_stream repeats the last result on frames it skipped).
    fresh = [f for p, f in zip([None] + meas, meas) if p is None or f["result_ts"] != p["result_ts"]]
    ts = np.array([f["t"] for f in meas])
    inst_fps = 1.0 / np.diff(ts) if len(ts) > 2 else np.array([])
    # FPS per 1-s window: min/max without single-frame noise.
    win_fps = []
    if len(ts):
        for k in range(int(ts[0]), int(ts[-1])):
            win_fps.append(float(np.sum((ts >= k) & (ts < k + 1))))
    gaps = np.diff(ts) * 1000.0 if len(ts) > 2 else np.array([])
    nominal = 1000.0 / cam_fps if cam_fps else None
    late = int(np.sum(gaps > 1.5 * nominal)) if nominal and len(gaps) else None
    # Degradation: inference mean in the first vs last third.
    thirds = np.array_split(np.array([f["infer_ms"] for f in meas]), 3) if len(meas) >= 9 else None
    if mode == "live_stream":  # what the user sees: how often a NEW result arrived
        res_ts = [f["result_ts"] for f in meas]
        new_results = sum(1 for p, q in zip(res_ts, res_ts[1:]) if q is not None and q != p)
        result_fps = new_results / (ts[-1] - ts[0]) if len(ts) > 2 else None
    else:
        result_fps = None
    s_meas = [s for s in samples if s["t"] >= WARMUP_S]
    out = dict(
        res=res_key, mode=mode, camera_native=list(native), camera_fps=cam_fps, frames=len(meas),
        duration_s=float(ts[-1] - ts[0]) if len(ts) > 1 else 0.0, model_create_s=create_s,
        first_infer_ms=first_infer,
        fps=dict(mean=len(meas) / (ts[-1] - ts[0]) if len(ts) > 1 else 0.0,
                 window_min=min(win_fps) if win_fps else None, window_max=max(win_fps) if win_fps else None,
                 inst=common.stats(inst_fps.tolist())),
        result_fps=result_fps,
        capture_ms=common.stats([f["capture_ms"] for f in meas]),
        convert_ms=common.stats([f["convert_ms"] for f in meas]),
        infer_ms=common.stats([f["infer_ms"] for f in meas]),
        post_ms=common.stats([f["post_ms"] for f in meas]),
        draw_ms=common.stats([f["draw_ms"] for f in meas]),
        latency_ms=common.stats([f["latency_ms"] for f in meas]),
        frame_gap_ms=common.stats(gaps.tolist()), late_frames=late,
        live_dropped=(submitted - received) if mode == "live_stream" else None,
        live_submitted=submitted if mode == "live_stream" else None,
        face_rate=sum(f["face"] for f in meas) / max(len(meas), 1),
        jitter=dict(gaze_x=jitter(f["gaze_x"] for f in fresh), raw_side=jitter(f["raw_side"] for f in fresh),
                    head_yaw_deg=jitter(f["yaw"] for f in fresh)),
        eye_width_px=common.stats([f["eye_px"] for f in meas]),
        infer_thirds_ms=[float(t.mean()) for t in thirds] if thirds is not None else None,
        cpu_proc=common.stats([s["cpu_proc"] for s in s_meas]),
        cpu_sys=common.stats([s["cpu_sys"] for s in s_meas]),
        cpu_service=common.stats([s.get("cpu_other") for s in s_meas]),
        rss_service_mb=common.stats([s.get("rss_other_mb") for s in s_meas]),
        rss_mb=common.stats([s["rss_mb"] for s in s_meas]),
        threads=max((s.get("threads") or 0) for s in s_meas) if s_meas else None,
        windows_30s=[dict(start=int(w0), infer_ms=float(np.mean([f["infer_ms"] for f in meas
                                                                  if w0 <= f["t"] < w0 + 30] or [np.nan])),
                          fps=float(sum(1 for f in meas if w0 <= f["t"] < w0 + 30) / 30.0))
                     for w0 in np.arange(WARMUP_S, WARMUP_S + duration - 29, 30)] if duration >= 60 else None,
    )
    return out


def fmt(x, d=1):
    return "-" if x is None else f"{x:.{d}f}"


def source_text(args) -> str:
    if args.phone:
        return (f"phone (Darts service, asked {args.size} @ {args.fps} fps, orientation {args.orientation}); "
                f"PC-side size per run (aspect kept)")
    if args.video:
        return "video " + os.path.basename(args.video) + (" unpaced" if args.unpaced else " paced at its fps")
    return "camera %d (%s)" % (args.camera, args.backend)


def markdown(header, results, args) -> str:
    ref = common.is_reference_pc(header)
    lines = [f"# MediaPipe face benchmark {header['time']}", "",
             f"**Machine:** {header.get('cpu_name', header['processor'])}, {header['platform']}, "
             f"Python {header['python']}, mediapipe {header.get('mediapipe')}, numpy {header.get('numpy')}, "
             f"opencv {header.get('opencv')}",
             "" if ref else "**NOT the reference PC (Q9550) - these numbers do not stand for it.**", "",
             f"Source: {source_text(args)}; blendshapes {'OFF' if args.no_blendshapes else 'on'}"
             f"{'; ' + args.label if args.label else ''}; "
             f"window: {'yes' if not args.no_show else 'no'}; {WARMUP_S:.0f} s warm-up not counted.", "",
             "| res | mode | FPS mean | FPS 1-s min/max | infer ms mean / p95 / max | capture ms | convert | post | draw "
             "| latency p50/p95 | CPU proc % (sys %) | RAM MB | face % | late / dropped |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        drop = r["late_frames"] if r["mode"] != "live_stream" else f"{r['live_dropped']}/{r['live_submitted']} drop"
        fps = fmt(r["fps"]["mean"])
        if r["result_fps"] is not None:
            fps += f" (results {fmt(r['result_fps'])})"
        lines.append(
            f"| {r['res']} | {r['mode']} | {fps} | {fmt(r['fps']['window_min'], 0)}/{fmt(r['fps']['window_max'], 0)} "
            f"| {fmt(r['infer_ms'].get('mean'))} / {fmt(r['infer_ms'].get('p95'))} / {fmt(r['infer_ms'].get('max'))} "
            f"| {fmt(r['capture_ms'].get('mean'))} | {fmt(r['convert_ms'].get('mean'))} "
            f"| {fmt(r['post_ms'].get('mean'), 2)} | {fmt(r['draw_ms'].get('mean'))} "
            f"| {fmt(r['latency_ms'].get('p50'))}/{fmt(r['latency_ms'].get('p95'))} "
            f"| {fmt(r['cpu_proc'].get('mean'), 0)} ({fmt(r['cpu_sys'].get('mean'), 0)}) "
            f"| {fmt(r['rss_mb'].get('max'), 0)} | {fmt(100 * r['face_rate'], 0)} | {drop} |")
    lines += ["", "| res | mode | camera delivers | eye width px | jitter gaze_x / raw side / head yaw deg "
                  "| infer ms by thirds | model create s | first infer ms |", "|---|---|---|---|---|---|---|---|"]
    for r in results:
        j = r["jitter"]
        lines.append(f"| {r['res']} | {r['mode']} | {r['camera_native'][0]}x{r['camera_native'][1]} @ "
                     f"{fmt(r['camera_fps'], 0)} | {fmt(r['eye_width_px'].get('mean'))} "
                     f"| {fmt(j['gaze_x'], 3)} / {fmt(j['raw_side'], 4)} / {fmt(j['head_yaw_deg'], 2)} "
                     f"| {', '.join(fmt(x) for x in r['infer_thirds_ms'] or [])} | {fmt(r['model_create_s'], 2)} "
                     f"| {fmt(r['first_infer_ms'])} |")
    ph = [r for r in results if r.get("phone")]
    if ph:
        lines += ["", "Phone path (Darts capture service): drops = phone frames MediaPipe did not take; PC latency = "
                  "frame age in the service + processing (without the phone/USB delay: see the flash test).", "",
                  "| res | mode | processed | phone fps | drops (rate) | PC latency ms p50/p95 | service CPU % | "
                  "service RAM MB | total = proc + service CPU % |", "|---|---|---|---|---|---|---|---|---|"]
        for r in ph:
            p = r["phone"]
            tot = (r["cpu_proc"].get("mean") or 0) + (r["cpu_service"].get("mean") or 0)
            lines.append(f"| {r['res']} | {r['mode']} | {'x'.join(map(str, r['processed_size'] or []))} "
                         f"| {fmt(p['phone_fps'])} | {p['skipped']} ({fmt(100 * (p['drop_rate'] or 0), 0)} %) "
                         f"| {fmt(p['pc_latency_ms'].get('p50'))}/{fmt(p['pc_latency_ms'].get('p95'))} "
                         f"| {fmt(r['cpu_service'].get('mean'), 0)} | {fmt(r['rss_service_mb'].get('max'), 0)} "
                         f"| {fmt(tot, 0)} |")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--backend", default="dshow", choices=["dshow", "msmf", "any"])
    ap.add_argument("--video", default=None)
    ap.add_argument("--res", default="640x480,480x360,320x240")
    ap.add_argument("--modes", default="video", help="comma list of video, live_stream, image")
    ap.add_argument("--duration", type=float, default=60.0, help="seconds per run (after warm-up)")
    ap.add_argument("--soak", type=float, default=0.0, help="one long run of this many seconds (first --res)")
    ap.add_argument("--no-show", action="store_true")
    ap.add_argument("--unpaced", action="store_true",
                    help="video file: read frames as fast as possible (max throughput) instead of at the file's fps")
    ap.add_argument("--no-blendshapes", action="store_true",
                    help="switch MediaPipe's blendshape network off (measures what it costs)")
    ap.add_argument("--label", default="", help="free text stored with the results (e.g. 'Handy 15 fps')")
    phone_source.add_phone_args(ap)
    a = ap.parse_args()
    session = None
    if a.phone_start or a.phone:
        session, a.phone_src = phone_source.open_phone(a, ap)

    header = common.machine_header()
    t0 = time.perf_counter()
    common.import_mediapipe()
    header["import_mediapipe_s"] = time.perf_counter() - t0
    common.ensure_model()
    meters = common.Meters(common.SERVICE_PROCESS if a.phone else None)
    window = None if a.no_show else "Benchmark"
    plan = []
    resolutions = a.res.split(",")
    if a.soak:
        plan = [(resolutions[0], a.modes.split(",")[0], a.soak)]
    else:
        plan = [(r, m, a.duration) for m in a.modes.split(",") for r in resolutions]
    print(f"Plan: {len(plan)} Laeufe, je {WARMUP_S:.0f} s Aufwaermen + Messzeit; ca. "
          f"{sum(p[2] + WARMUP_S + 2 for p in plan) / 60:.1f} min")
    results = []
    try:
        for res_key, mode, dur in plan:
            print(f"-> {res_key} {mode} {dur:.0f} s")
            r = run_one(a, res_key, mode, dur, meters, window)
            results.append(r)
            print(f"   FPS {r['fps']['mean']:.1f}, Inferenz {r['infer_ms'].get('mean', 0):.1f} ms, "
                  f"CPU {fmt(r['cpu_proc'].get('mean'), 0)} %, Gesicht {100 * r['face_rate']:.0f} %")
    except KeyboardInterrupt:
        print("abgebrochen - speichere, was da ist")
    finally:
        if session:
            session.close()
        if a.phone:
            a.phone_src.release()
    if window:
        cv2.destroyAllWindows()
    os.makedirs(common.RESULTS_DIR, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    base = os.path.join(common.RESULTS_DIR, f"bench_{'soak_' if a.soak else ''}{stamp}")
    with open(base + ".json", "w", encoding="utf-8") as fh:
        json.dump(dict(header=header, args={k: v for k, v in vars(a).items() if k != "phone_src"},
                       phone_session=session.describe() if session else None, results=results), fh, indent=2)
    md = markdown(header, results, a)
    with open(base + ".md", "w", encoding="utf-8") as fh:
        fh.write(md)
    print("\n" + md)
    print("Gespeichert:", base + ".json", "und .md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
