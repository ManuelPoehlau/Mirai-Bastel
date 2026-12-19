"""Offline: video file -> face-track export (CSV + meta JSON), no window, every frame analysed (VIDEO mode).

    python analyze_video.py mein_gesicht.mp4
    python analyze_video.py session.mkv --res 640x480 --calib results/calibration_....json

Timestamps: each frame's own time from the container (``CAP_PROP_POS_MSEC``, minus the first frame's), so a
variable-rate recording keeps its real timing. That matters for the Darts phone recording ``session.mkv`` (one time per
frame as it arrived at the PC, no fixed frame rate): frame number / fps drifted by about 200 ms over 65 s there
(audit docs/research/PHONE_CAMERA_MEDIAPIPE_SOURCE_AUDIT_2026-12-17.md). On a constant-rate file both are the same.
``--time grid`` gives the old frame number / fps time (Mirai's video reference, AD-047, uses that grid on CFR copies).
Beside the CSV it writes ``<name>.facemesh.npz`` (all 478 landmarks per frame, AD-050; ``--no-mesh`` skips it) - for
Mirai's face-mesh reference analyse the same file you load as the video (the working copy), so the times match.
The meta file says which time was used and how regular the frames were. Prints the speed relative to real time.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from typing import Iterator, Optional, Tuple

import cv2

import common
import export
import face_mesh_export
import gaze

BURST_MS = 5.0  # two frames closer than this arrived together (e.g. after a USB stall); they were not filmed this close


def iter_frames(cap, fps: float, time_mode: str = "pts") -> Iterator[Tuple[object, float, str]]:
    """Yield (frame, t_ms, time_source) for every frame. ``pts``: the container time of the frame just read, relative
    to the first frame. If the backend gives no usable time (the second frame reports <= the first), the whole file
    falls back to ``grid`` = index * 1000 / fps, and time_source says so. Times are never smoothed or resampled."""
    first = None
    source = "container_pts" if time_mode == "pts" else "frame_grid"
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            return
        grid = i * 1000.0 / fps
        if source == "container_pts":
            pos = cap.get(cv2.CAP_PROP_POS_MSEC)
            if first is None:
                first = pos
            elif i == 1 and not pos > first:
                source = "frame_grid (container gave no frame times)"
            t = pos - first if source == "container_pts" else grid
        else:
            t = grid
        yield frame, t, source
        i += 1


def timing_summary(times_ms, fps_reported: float, frames_reported: int) -> dict:
    """How regular the frame times are, and how far frame number / fps would be off at the last frame."""
    n = len(times_ms)
    out = dict(frames_read=n, fps_reported=fps_reported, frames_reported=frames_reported)
    if n < 2:
        return out
    deltas = [b - a for a, b in zip(times_ms, times_ms[1:])]
    st = common.stats(deltas)
    med = st["p50"]
    duration = times_ms[-1] - times_ms[0]
    out.update(
        duration_ms=round(duration, 3),
        fps_measured=round((n - 1) * 1000.0 / duration, 4) if duration > 0 else None,
        frame_delta_ms={k: round(st[k], 3) for k in ("min", "p50", "p95", "max", "std")},
        bursts=sum(d < BURST_MS for d in deltas),
        gaps=sum(d > 1.5 * med for d in deltas) if med > 0 else 0,
        non_increasing=sum(d <= 0 for d in deltas),
        grid_minus_time_at_end_ms=round((n - 1) * 1000.0 / fps_reported - times_ms[-1], 3) if fps_reported else None,
    )
    return out


# Manu 2026-12-18 („vorübergehend als Standardpfad“): without a video argument, take session.mkv from here - copied in
# by hand, or the newest Darts session folder below it (the folder name changes with every recording).
SESSIONS_DIR = r"C:\Users\Manuel\Projects\ScrcpyTrainer\Sessions"


def arrived(path: str) -> float:
    """When the file came to this place: the later of modification and creation time. Windows keeps the modification
    time when Explorer copies a file, so a session.mkv copied in by hand looks as old as the recording; its creation
    time is the copy time (Manu 2026-12-19: the wrong video was taken)."""
    return max(os.path.getmtime(path), os.path.getctime(path))


def newest_session(root: str = SESSIONS_DIR) -> Optional[str]:
    """The newest ``session.mkv`` directly in ``root`` or one folder below, by ``arrived``; None if there is none."""
    found = []
    for path in [os.path.join(root, "session.mkv")] + [os.path.join(root, d, "session.mkv")
                                                       for d in (os.listdir(root) if os.path.isdir(root) else ())]:
        if os.path.isfile(path):
            found.append((arrived(path), path))
    return max(found)[1] if found else None


def newest_calibration() -> Optional[str]:
    if not os.path.isdir(common.RESULTS_DIR):
        return None
    files = [os.path.join(common.RESULTS_DIR, f) for f in os.listdir(common.RESULTS_DIR)
             if f.startswith("calibration_") and f.endswith(".json")]
    return max(files, key=os.path.getmtime) if files else None


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", nargs="?", default=None,
                    help=f"video file (default: the newest session.mkv in {SESSIONS_DIR} or one folder below)")
    ap.add_argument("--res", default=None, choices=list(common.RESOLUTIONS),
                    help="scale frames to this size first (default: keep the video's size)")
    ap.add_argument("--out", default=None, help="output path without extension (default recordings/<video name>)")
    ap.add_argument("--calib", default="newest",
                    help="calibration JSON (default: the newest results/calibration_*.json; 'none' = uncalibrated)")
    ap.add_argument("--left-means", default="subject", choices=["subject", "viewer"])
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--time", default="pts", choices=["pts", "grid"],
                    help="pts = each frame's own container time (default); grid = frame number / fps")
    ap.add_argument("--no-mesh", action="store_true",
                    help="no face-mesh geometry (<name>.facemesh.npz, all 478 landmarks per frame; AD-050)")
    a = ap.parse_args(argv)
    if a.video is None:
        a.video = newest_session()
        if a.video is None:
            raise SystemExit(f"Kein Video angegeben und keine session.mkv in {SESSIONS_DIR}")
        print(f"Neueste Session: {a.video} ({time.strftime('%d.%m. %H:%M', time.localtime(arrived(a.video)))})")
        if a.res is None:
            a.res = "640x480"  # the phone default (turned to portrait below); report §12.8: size barely matters
    if a.calib == "newest":
        a.calib = newest_calibration()
    elif a.calib == "none":
        a.calib = None
    print(f"Video: {a.video}\nKalibrierung: {a.calib or 'keine'}; Groesse: {a.res or 'wie das Video'}")

    from pipeline import FacePipeline  # MediaPipe only when really analysing (tests import this file without it)

    cap = cv2.VideoCapture(a.video)
    if not cap.isOpened():
        raise SystemExit(f"Kann {a.video} nicht oeffnen")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    n_total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    native = (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    # Turned to the video's orientation: a portrait phone recording asked for 640x480 is analysed at 480x640, never
    # squashed (a squashed face reads as nearly closed lids - Manu's first Darts session, 2026-12-18).
    size = common.oriented(common.RESOLUTIONS[a.res], (native[1], native[0])) if a.res else native
    calib = gaze.Calibration.load(a.calib) if a.calib else gaze.Calibration.default()
    pipe = FacePipeline("video", calib, a.left_means)
    base = a.out or os.path.join(common.RECORDINGS_DIR, os.path.splitext(os.path.basename(a.video))[0])
    w = export.TrackWriter(base, export.standard_meta(
        os.path.basename(a.video), *size, common.MODEL_PATH, calib.source, a.left_means, "video",
        dict(video_fps=fps, video_native=list(native), machine=common.machine_header())))
    mesh = None if a.no_mesh else face_mesh_export.FaceMeshWriter(base, dict(
        source=os.path.basename(a.video), resolution=list(size), video_native=list(native), video_fps=fps,
        model=os.path.basename(common.MODEL_PATH), running_mode="video", producer="analyze_video.py"))
    t_start = time.perf_counter()
    decode_ms = infer_ms = 0.0
    times = []
    source = "container_pts" if a.time == "pts" else "frame_grid"
    i = 0
    t0 = time.perf_counter()
    for frame, ts, source in iter_frames(cap, fps, a.time):
        if a.max_frames and i >= a.max_frames:
            break
        if i == 0 and a.res and common.oriented(size, frame.shape) != size:  # decoded orientation differs
            size = common.oriented(size, frame.shape)
            w.meta["resolution"] = list(size)
            if mesh is not None:
                mesh.meta["resolution"] = list(size)
        if (frame.shape[1], frame.shape[0]) != size:
            frame = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
        decode_ms += (time.perf_counter() - t0) * 1000
        r = pipe.process(frame, ts)
        infer_ms += r["infer_ms"]
        w.write(export.row_from_values(ts, i, r["values"], r["infer_ms"], a.left_means))
        if mesh is not None:
            mesh.write_values(ts, i, r["values"])
        times.append(ts)
        i += 1
        if i % 100 == 0:
            el = time.perf_counter() - t_start
            print(f"  {i}/{n_total or '?'} Bilder, {i / el:.1f} Bilder/s")
        t0 = time.perf_counter()
    wall = time.perf_counter() - t_start
    timing = timing_summary(times, fps, n_total)
    real_s = (times[-1] + 1000.0 / fps) / 1000.0 if times else 0.0  # video duration covered (last frame lasts 1/fps)
    w.meta.update(time_source=source, timing=timing,
                  processing=dict(wall_s=wall, frames_per_s=i / wall if wall else 0,
                                  realtime_factor=real_s / wall if wall else 0,
                                  decode_ms_mean=decode_ms / max(i, 1), infer_ms_mean=infer_ms / max(i, 1)))
    w.close()
    if mesh is not None:
        mesh.meta.update(time_source=source, timing=timing)
        mesh.close()
    pipe.close()
    print(f"{i} Bilder in {wall:.1f} s = {i / max(wall, 1e-9):.1f} Bilder/s ({real_s / max(wall, 1e-9):.2f}x Echtzeit); "
          f"Gesicht in {w.faces}/{i}; Inferenz {infer_ms / max(i, 1):.1f} ms, Dekodieren {decode_ms / max(i, 1):.1f} ms")
    line = f"Zeit: {source}"
    if "frame_delta_ms" in timing:
        fd = timing["frame_delta_ms"]
        line += (f"; Bildabstand Median {fd['p50']:.1f} ms, p95 {fd['p95']:.1f}, max {fd['max']:.1f}; "
                 f"gebuendelt {timing['bursts']}, Luecken {timing['gaps']}; "
                 f"Bildnummer/fps waere am Ende {timing['grid_minus_time_at_end_ms']:+.0f} ms daneben")
    print(line)
    if n_total and n_total != i and not a.max_frames:
        print(f"Hinweis: die Datei meldet {n_total} Bilder, gelesen wurden {i} (bei variabler Bildrate normal).")
    print("Export:", w.csv_path, "+", os.path.basename(w.meta_path))
    if mesh is not None:
        print("Face Mesh:", mesh.path, f"({mesh.faces}/{mesh.frames} Bilder mit Gesicht) - in Mirai: Panel Kamera ->"
              " Face Mesh laden")
    return 0


if __name__ == "__main__":
    sys.exit(main())
