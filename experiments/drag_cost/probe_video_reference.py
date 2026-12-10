"""Video reference probe (AD-047 §12, 2026-12-10): what the likeness camera's video backdrop costs in the app frame on
the production path (`LikenessRoom` + `media.libmpv.MpvVideo` + `BackdropPass`), paused, playing, stepping, scrubbing,
under a stroke, in LookDev.

Usage (from the repo root; opens a hidden pyglet window; needs libmpv, AD-047 §4):
    python experiments/drag_cost/probe_video_reference.py                         # the spike's 720p all-intra clip
    python experiments/drag_cost/probe_video_reference.py --video C:/ref/anna_ref_720p30_g1.mp4
    python experiments/drag_cost/probe_video_reference.py --draws 20              # container: a function check

Without `--video` it takes `experiments/video_reference_spike/clips/720p30_h264_intra.mp4` (made by the spike's
`make_test_clips.py`), else makes a 10 s 720p30 all-intra test clip with ffmpeg in a temporary folder.
Set the NVIDIA driver to "prefer maximum performance" first (as for `probe_lookdev.py`). The scene is
`scenes/Gollum_Head_05.mirai.json` as saved, framed at the ¾ angle; 60 Hz pacing (the app's tick).

Each round = one app tick (`update_viewport`: mpv's events, the scrub, mpv's render call for a new frame) plus one
`Viewport.render()`; GPU = GL_TIME_ELAPSED of the render only (mpv's own GPU work runs in the tick: render.h forbids
wrapping it in another TIME_ELAPSED query). Rows:
- `free`                         no camera view;
- `photo 1280x720 behind`        the camera view with a still photo (the floor for the video rows);
- `video paused`                 the video instead of the photo, paused;
- `video playing`                playing in real time (frames shown counted);
- `video playing + lane`         the same plus the video lane's model work per tick (AD-047 §15);
- `back step every 4th`          ±1 back by an exact seek every 4th tick (AD-047 §7);
- `scrub (coalesced)`            the timeline dragged across 3 s, a new target every tick;
- `stroke, video paused` /       the head's vertices move every tick (a stand-in for a sculpt stroke), paused / playing;
  `stroke + video playing`
- `lookdev video paused` /       the same in LookDev (Portrait): playing re-renders the stored frame per video frame
  `lookdev video playing`        (AD-047 §2, accepted);
- `free after`                   the video removed, the view left: must equal `free`.

Targets (`PROVISIONAL`, AD-047 §12): `video paused` within +1 ms (tick + frame p95) of the photo row; every other row
tick + frame p95 < 16.7 ms. In the container this is a function check only; the reference PC decides.
Plain ASCII output; prints the commit, the machine and the libmpv build. Changes nothing in `src/`.
"""

from __future__ import annotations

import argparse
import ctypes
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

_EXPERIMENTS_DIR = Path(__file__).resolve().parent.parent
if str(_EXPERIMENTS_DIR) not in sys.path:
    sys.path.insert(0, str(_EXPERIMENTS_DIR))

from drag_cost._paths import ensure_paths  # noqa: E402

ensure_paths()

WARMUP_ROUNDS = 10
DEFAULT_DRAWS = 120
TICK_S = 1.0 / 60.0
FRAME_MS = 1000.0 / 60.0
PAUSED_MS = 1.0
SPIKE_CLIP = _EXPERIMENTS_DIR / "video_reference_spike" / "clips" / "720p30_h264_intra.mp4"


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--size", type=int, nargs=2, default=(1024, 768), metavar=("W", "H"))
    parser.add_argument("--draws", type=int, default=DEFAULT_DRAWS)
    parser.add_argument("--video", type=Path, default=None)
    parser.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "ffmpeg")
    args = parser.parse_args(argv)
    if args.draws < 10:
        parser.error("--draws >= 10")
    if args.video is not None and not args.video.is_file():
        parser.error(f"--video: no file {args.video}")
    return args


def make_clip(ffmpeg: str, folder: Path) -> Path:
    out = folder / "probe_720p30_intra.mp4"
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "testsrc2=size=1280x720:rate=30:duration=10", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                    "-g", "1", "-bf", "0", "-pix_fmt", "yuv420p", str(out)], check=True)
    return out


def p95(values) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))]


class Rows:
    def __init__(self, window, size, query, app, draws: int) -> None:
        self.window, self.size, self.query, self.app, self.draws = window, size, query, app, draws

    def run(self, step=None) -> dict:
        from drag_cost.probe_lookdev import timed_frame

        app = self.app
        ticks, frames, gpus = [], [], []
        video = app.likeness.video
        shown0 = None if video is None else video.frames_rendered
        start = None
        next_at = time.perf_counter()
        for i in range(WARMUP_ROUNDS + self.draws):
            if i == WARMUP_ROUNDS:
                start = time.perf_counter()
                shown0 = None if video is None else video.frames_rendered
            if step is not None:
                step(i)
            t0 = time.perf_counter()
            app.update_viewport(TICK_S)
            tick = (time.perf_counter() - t0) * 1e3
            gpu, wall = timed_frame(self.window, self.size, self.query, app.viewport.render)
            if i >= WARMUP_ROUNDS:
                ticks.append(tick)
                frames.append(tick + wall)
                gpus.append(gpu)
            next_at += TICK_S
            delay = next_at - time.perf_counter()
            if delay > 0:
                time.sleep(delay)
            else:
                next_at = time.perf_counter()
        seconds = time.perf_counter() - start
        rate = None if video is None or app.likeness.video is None else (video.frames_rendered - shown0) / seconds
        return {"frame": frames, "tick": ticks, "gpu": gpus, "video_fps": rate}

    @staticmethod
    def line(name: str, r: dict, floor: float | None = None, floor_name: str = "photo", limit: float = FRAME_MS) -> str:
        f50, f95 = statistics.median(r["frame"]), p95(r["frame"])
        text = (f"  {name:<26} tick+frame p50 {f50:6.2f} / p95 {f95:6.2f} ms (max {max(r['frame']):6.1f})  "
                f"tick p95 {p95(r['tick']):6.2f}  GPU p50 {statistics.median(r['gpu']):6.2f} ms")
        if r["video_fps"] is not None:
            text += f"  video frames {r['video_fps']:5.1f}/s"
        if floor is not None:
            delta = f95 - floor
            text += f"   p95 vs {floor_name} {delta:+6.2f} ms {'ok' if delta <= limit else 'OVER'}"
        else:
            text += f"   {'ok' if f95 < FRAME_MS else 'OVER'} (< {FRAME_MS:.1f})"
        return text


def main(argv=None) -> int:
    from pyglet import gl

    from drag_cost._paths import source_state
    from drag_cost.probe_drag_gl import machine_info
    from drag_cost.probe_likeness import test_photo
    from drag_cost.probe_lookdev import SCENE, build_app, set_view
    from mirai.iris_import import encode_png
    from mirai.media import libmpv

    args = parse_args(argv)
    ok, where = libmpv.availability()
    if not ok:
        print(where)
        return 2
    window, app = build_app(tuple(args.size))
    size = window.get_framebuffer_size()
    print(f"Video reference probe (AD-047), {size[0]}x{size[1]}, {args.draws} rounds after {WARMUP_ROUNDS}, 60 Hz")
    for line in machine_info(gl.gl_info.get_version_string(), gl.gl_info.get_renderer()):
        print(line)
    print(f"Source: {source_state()}")
    lib = libmpv.load_library()
    print(f"libmpv: {where} (client API {'.'.join(map(str, libmpv.api_version(lib)))}); options: "
          f"hwdec={libmpv.OPTIONS['hwdec']}, vd-lavc-threads={libmpv.OPTIONS['vd-lavc-threads']}")
    print(f"Scene: {SCENE.name}, edit object {app.scene.edit_object.name!r}, view framed (3/4)")
    set_view(app, "framed")
    query = gl.GLuint()
    gl.glGenQueries(1, ctypes.byref(query))
    rows = Rows(window, size, query.value, app, args.draws)

    with tempfile.TemporaryDirectory(prefix="mirai_video_probe_") as folder:
        folder = Path(folder)
        clip = args.video or (SPIKE_CLIP if SPIKE_CLIP.is_file() else make_clip(args.ffmpeg, folder))
        print(f"Clip: {clip}")
        r = rows.run()
        print(rows.line("free", r))
        free = p95(r["frame"])

        assert app.new_likeness_camera() and app.look_through(0), app.status_message
        photo = folder / "photo_1280.png"
        photo.write_bytes(encode_png(test_photo((1280, 720)), level=1))
        assert app.load_likeness_photo(0, photo)
        while app.likeness.pending_photo is not None:
            app.update_viewport(0.0)
        r = rows.run()
        print(rows.line("photo 1280x720 behind", r))
        photo_p95 = p95(r["frame"])

        t0 = time.perf_counter()
        assert app.load_likeness_video(0, clip), app.status_message
        while app.likeness.video is None or not app.likeness.video.ready:
            app.update_viewport(0.0)
            if time.perf_counter() - t0 > 20.0:
                raise SystemExit(f"the video did not open: {app.status_message}")
            time.sleep(0.002)
        video = app.likeness.video
        print(f"  ({app._likeness_room.video_line(prefix=True)}; open -> first frame "
              f"{(time.perf_counter() - t0) * 1e3:.0f} ms incl. {2} status ticks)")
        assert app.viewport.backdrop.texture, "the backdrop has no video texture"
        r = rows.run()
        print(rows.line("video paused", r, photo_p95, limit=PAUSED_MS))

        assert app.toggle_likeness_video_play()
        r = rows.run()
        assert app.toggle_likeness_video_play()
        print(rows.line("video playing", r))

        # AD-047 §15: the video lane's per-frame model work (state, range, ticks) on top of playing; its ImGui
        # draw-list part is measured in `tests/test_gui_video_lane_window.py::test_the_lane_costs_little`
        from gui import video_lane_model as lane_model

        assert app.set_likeness_video_range(0, min(166, video.last_frame or 166))
        for _ in range(3):  # mpv's `pause` property arrives with the events of the next ticks
            app.update_viewport(TICK_S)
        assert app.toggle_likeness_video_play()
        r = rows.run(lambda i: (lambda st: lane_model.ticks(st.lo, st.hi, 870.0))(lane_model.lane_state(app)))
        assert app.toggle_likeness_video_play()
        app.clear_likeness_video_range()
        print(rows.line("video playing + lane", r))

        assert app.seek_likeness_video_frame(min(200, video.last_frame or 200))
        r = rows.run(lambda i: i % 4 == 0 and app.step_likeness_video(-1))
        print(rows.line("back step every 4th", r))

        last = video.last_frame or 0
        span = min(last, 90)
        r = rows.run(lambda i: app.scrub_likeness_video(int(span * (i % 60) / 59)))
        app.end_likeness_video_scrub(span)
        print(rows.line("scrub (coalesced)", r))

        mesh = app.scene.mesh
        verts = list(mesh.all_vertex_ids())[:2000]
        rest = {v: mesh.vertex_position(v) for v in verts}

        def stroke(i: int) -> None:
            d = 0.002 * ((i % 20) - 10)
            for v in verts:
                x, y, z = rest[v]
                mesh.set_vertex_position(v, (x + d, y, z))

        r = rows.run(stroke)
        print(rows.line(f"stroke, video paused", r))
        assert app.toggle_likeness_video_play()
        r = rows.run(stroke)
        assert app.toggle_likeness_video_play()
        print(rows.line("stroke + video playing", r))
        for v, p in rest.items():
            mesh.set_vertex_position(v, p)

        app.open_lookdev()
        for _ in range(app.lookdev.PREPARE_FRAMES + 2):
            app.update_viewport(0.0)
            app.viewport.render()
        assert app.viewport.shading == "lookdev" and app.camera_view_open
        r = rows.run()
        print(rows.line("lookdev video paused", r))
        assert app.toggle_likeness_video_play()
        r = rows.run()
        assert app.toggle_likeness_video_play()
        print(rows.line("lookdev video playing", r))
        app.close_lookdev()

        t0 = time.perf_counter()
        assert app.remove_likeness_video()
        print(f"  (release {(time.perf_counter() - t0) * 1e3:.1f} ms, paused)")
        app.leave_camera_view()
        r = rows.run()
        print(rows.line("free after", r, free, "free", limit=1.0))
    window.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
