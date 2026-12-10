"""Video spike benchmark 2: the video as an AD-042 backdrop behind Mirai's real viewport - what it costs the app frame
while the model is drawn, orbited and sculpted (scenarios A-J of the spike brief).

Usage (repo root; hidden pyglet window, the production `Application` and `Viewport` from `src/`, nothing changed there):
    python experiments/video_reference_spike/bench_mirai.py
    python experiments/video_reference_spike/bench_mirai.py --frames 90                 # shorter
    python experiments/video_reference_spike/bench_mirai.py --hwdec dxva2-copy
    python experiments/video_reference_spike/bench_mirai.py --clip720 720p30_h264_intra.mp4 --clip1080 1080p30_h264_intra.mp4

The video reaches the production `BackdropPass` without a NumPy copy: the pass is given a placeholder `Backdrop.image`
(2 x 2) with a fixed serial, and the spike puts the video texture's GL name into the pass's texture slot before every
frame (`attach_video`) - the pass then samples the texture libmpv rendered, with the same gate, corners, opacity and
placement as a photo. This is a spike shortcut through a private field; production would add an explicit texture source
to the backdrop seam (see the research report §8).

Scenarios (each `--frames` app frames, paced at 60 Hz like the app's clock; the scene is Gollum_Head_05 framed 3/4,
as `drag_cost/probe_likeness.py`):
  A  no video (the free frame)              A2 a 1280x720 still photo behind (today's AD-042 path)
  B  720p video loaded, paused, behind      C  720p playing          D  1080p playing
  E  forward step every 4th frame           F  back step every 4th frame
  G  timeline scrub: an exact seek to a random-walk position whenever the previous one finished
  H  720p playing while orbiting (the camera turns every frame)
  I  720p playing during a sculpt-stroke stand-in (vertices move every frame; the viewport re-uploads them)
  J  video closed: the frame against A, memory against before, three more open/close cycles (leaks)
Columns: `frame` = wall ms of the whole app frame (mpv events + mpv render into the FBO + tick + viewport render +
glFinish), `view GPU` = GL_TIME_ELAPSED of `Viewport.render()` (the backdrop draw included, mpv's render excluded),
`mpv` = wall ms of `mpv_render_context_render` (frames that drew a new video frame), `cpu` = process cores (all threads)
and the share outside the main thread (libmpv's demux / decode threads).
"""

from __future__ import annotations

import argparse
import ctypes
import json
import math
import platform
import sys
import time
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
for p in (HERE, REPO_ROOT / "src", REPO_ROOT, REPO_ROOT / "examples"):
    if str(p) not in sys.path:
        sys.path.insert(1 if p != HERE else 0, str(p))

from spike_common import CpuMeter, rss_mb, summary, vram_free_mb  # noqa: E402

SCENE = REPO_ROOT / "scenes" / "Gollum_Head_05.mirai.json"
CLEAR = (0.1, 0.1, 0.11)
TICK = 1.0 / 60.0
VIDEO_SERIAL = -4242  # never an image serial of the app


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--size", type=int, nargs=2, default=(1024, 768), metavar=("W", "H"))
    ap.add_argument("--frames", type=int, default=180)
    ap.add_argument("--clip-dir", type=Path, default=HERE / "clips")
    ap.add_argument("--clip720", default="720p30_h264_gop12.mp4")
    ap.add_argument("--clip1080", default="1080p30_h264_gop12.mp4")
    ap.add_argument("--hwdec", default="no")
    ap.add_argument("--renderer", default="gpu", choices=("gpu", "gpu-next"))
    ap.add_argument("--vd-threads", type=int, default=0,
                    help="decoder threads (mpv vd-lavc-threads; 0 = mpv's default: all cores + 1)")
    ap.add_argument("--json", type=Path, default=None)
    return ap.parse_args(argv)


def build_app(size):
    import pyglet

    import main as src_main
    from mirai.application import Application

    window = pyglet.window.Window(width=size[0], height=size[1], visible=False)
    app = Application()
    app.init_scene("file", scene_path=str(SCENE), **src_main.GL_TYPES)
    app.set_viewport_size(*size)
    app.update_viewport(0.0)
    return window, app


def frame_view(app) -> None:
    """The 3/4 view of `drag_cost/probe_lookdev.set_view("framed")` (copied, not imported: no cross-experiment imports)."""
    from mirai.mesh_geometry import mesh_center_and_radius

    centre, radius = mesh_center_and_radius(app.scene.mesh)
    cam = app.camera
    cam.set_view(math.radians(35.0), math.radians(8.0))
    cam.frame_on_bounds(centre, radius)
    app.viewport.on_camera_changed()
    app.update_viewport(0.0)


def backdrop_for(image, serial: int, aspect: float, window_aspect: float):
    """A gate of the video's aspect inside the window, the image filling it (the M1 `gate_corners` quad)."""
    import numpy as np  # noqa: F401

    from viewport.backdrop import BEHIND, Backdrop, gate_corners

    if aspect >= window_aspect:
        gate = (0.95, 0.95 * window_aspect / aspect)
    else:
        gate = (0.95 * aspect / window_aspect, 0.95)
    return Backdrop(gate=gate, passepartout=0.5, image=image, image_serial=serial, corners=gate_corners(gate),
                    opacity=1.0, placement=BEHIND)


PLACEHOLDER = None


def attach_video(app, video, window_aspect: float) -> None:
    """Spike seam: the backdrop pass samples the video texture (no NumPy, no upload by the pass)."""
    import numpy as np

    global PLACEHOLDER
    if PLACEHOLDER is None:
        PLACEHOLDER = np.zeros((2, 2, 4), np.uint8)
    w, h = video.size if video.size[0] else (16, 9)
    vp = app.viewport
    if vp.backdrop is None or vp.backdrop.image_serial != VIDEO_SERIAL:
        vp.set_backdrop(backdrop_for(PLACEHOLDER, VIDEO_SERIAL, w / h, window_aspect))
    bp = vp.backdrop_pass
    bp._texture = video.texture  # the pass never uploads: its serial matches the backdrop's
    bp._serial = VIDEO_SERIAL if video.texture else None


def detach_video(app) -> None:
    bp = app.viewport._backdrop_pass
    if bp is not None:
        bp._texture = 0  # not ours to delete: the video owns it
        bp._serial = None
    app.viewport.set_backdrop(None)


def run(window, app, query, frames: int, *, video=None, step=None, aspect=None) -> dict:
    from pyglet import gl

    size = window.get_framebuffer_size()
    frame_ms, gpu_ms, mpv_ms = [], [], []
    mpv0 = len(video.stats.render_wall_ms) if video else 0
    renders0 = video.stats.renders if video else 0
    cpu = CpuMeter()
    next_tick = time.perf_counter()
    for i in range(frames):
        a = time.perf_counter()
        if step is not None:
            step(i)
        if video is not None:
            video.pump()
            video.render_if_needed()
            attach_video(app, video, aspect)
        app.update_viewport(TICK)
        window.switch_to()
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
        gl.glViewport(0, 0, *size)
        gl.glClearColor(*CLEAR, 1.0)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        gl.glBeginQuery(gl.GL_TIME_ELAPSED, query)
        try:
            app.viewport.render()
        finally:
            gl.glEndQuery(gl.GL_TIME_ELAPSED)
        gl.glFinish()
        frame_ms.append((time.perf_counter() - a) * 1e3)
        v = ctypes.c_uint64()
        gl.glGetQueryObjectui64v(query, gl.GL_QUERY_RESULT, ctypes.byref(v))
        gpu_ms.append(v.value / 1e6)
        next_tick += TICK
        delay = next_tick - time.perf_counter()
        if delay > 0:
            time.sleep(delay)
        else:
            next_tick = time.perf_counter()
    out = {"frame": summary(frame_ms), "view_gpu": summary(gpu_ms), "cpu": cpu.stop()}
    if video is not None:
        out["mpv_render"] = summary(video.stats.render_wall_ms[mpv0:])
        out["video_frames"] = video.stats.renders - renders0
        video.pump()
        out["drops"] = (video.props.get("frame-drop-count"), video.props.get("decoder-frame-drop-count"))
    return out


def line(name: str, r: dict, base: dict | None = None) -> str:
    f, g = r["frame"], r["view_gpu"]
    text = (f"  {name:<34} frame p50 {f['p50']:6.2f} p95 {f['p95']:6.2f} max {f['max']:7.2f} | view GPU p50 {g['p50']:6.2f}"
            f" p95 {g['p95']:6.2f}")
    if "mpv_render" in r and r["mpv_render"].get("n"):
        m = r["mpv_render"]
        text += f" | mpv p50 {m['p50']:5.2f} p95 {m['p95']:5.2f} max {m['max']:6.2f} ({r['video_frames']} fr)"
    text += f" | cpu {r['cpu']['process_cores']:.2f} (other thr {r['cpu']['other_threads_cores']:.2f})"
    if base is not None:
        text += f" | vs A frame p95 {f['p95'] - base['frame']['p95']:+6.2f}"
    return text


def backdrop_code(app, window, video) -> int | None:
    """The frame code as the window shows it through the production `BackdropPass` (upright and unmirrored only if
    the video texture's orientation matches the photo convention): the window read back, the code region resampled
    from the gate to the video's resolution."""
    import numpy as np
    from pyglet import gl

    import framecode

    W, H = window.get_framebuffer_size()
    buf = (ctypes.c_ubyte * (W * H * 4))()
    gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, 0)
    gl.glPixelStorei(gl.GL_PACK_ALIGNMENT, 1)
    gl.glReadPixels(0, 0, W, H, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, buf)
    img = np.frombuffer(buf, np.uint8).reshape(H, W, 4)[::-1]
    gx, gy = app.viewport.backdrop.gate
    vw, vh = video.size
    rx, ry, rw, rh = framecode.region(vh)
    ys, xs = np.mgrid[ry:ry + rh, rx:rx + rw]
    u, v = (xs + 0.5) / vw, (ys + 0.5) / vh
    px = ((1.0 + (-gx + 2.0 * gx * u)) * 0.5 * W).astype(int).clip(0, W - 1)
    py = ((1.0 - (gy - 2.0 * gy * v)) * 0.5 * H).astype(int).clip(0, H - 1)
    return framecode.read(img[py, px], vh)


def wait_loaded(video, timeout=15.0) -> None:
    t0 = time.perf_counter()
    while not video.fbo and time.perf_counter() - t0 < timeout:
        video.pump()
        video.render_if_needed()
        time.sleep(0.002)
    if not video.fbo:
        raise RuntimeError("video did not start: " + "; ".join(video.log[-5:]))


def main(argv=None) -> int:
    args = parse_args(argv)
    from pyglet import gl

    import mpv_gl
    from spike_common import header

    window, app = build_app(tuple(args.size))
    window.switch_to()
    lines = header("Video reference spike - bench_mirai (video as the AD-042 backdrop behind the real viewport)")
    lines.append(f"Scene: {SCENE.name}, {args.size[0]}x{args.size[1]}, {args.frames} frames per row at 60 Hz, "
                 f"hwdec={args.hwdec}, renderer={args.renderer}, vd-threads={args.vd_threads or 'default'}")
    print("\n".join(lines))
    frame_view(app)
    q = gl.GLuint()
    gl.glGenQueries(1, ctypes.byref(q))
    query = q.value
    w, h = window.get_framebuffer_size()
    aspect = w / h
    res = {"header": lines}

    run(window, app, query, 30)  # warm-up
    rss_a, vram_a = rss_mb(), vram_free_mb()
    res["A"] = a = run(window, app, query, args.frames)
    print(line("A  no video", a))

    import numpy as np

    photo = np.full((720, 1280, 4), 128, np.uint8)
    photo[..., 3] = 255
    app.viewport.set_backdrop(backdrop_for(photo, 1, 1280 / 720, aspect))
    run(window, app, query, 10)
    res["A2"] = r = run(window, app, query, args.frames)
    print(line("A2 still photo 1280x720 behind", r, a))
    app.viewport.set_backdrop(None)

    def open_video(name):
        v = mpv_gl.VideoSource(hwdec=args.hwdec, renderer=args.renderer, extra=({"vd-lavc-threads": args.vd_threads} if args.vd_threads else None), time_gpu=False)
        v.load(str(args.clip_dir / name))
        wait_loaded(v)
        return v

    t0 = time.perf_counter()
    video = open_video(args.clip720)
    res["open_720_ms"] = round((time.perf_counter() - t0) * 1e3, 1)
    print(f"  (open {args.clip720}: {res['open_720_ms']} ms to the first frame, init {video.init_ms:.1f} ms)")
    res["B"] = r = run(window, app, query, args.frames, video=video, aspect=aspect)
    print(line("B  720p loaded, paused", r, a))
    from spike_common import read_code

    res["orientation"] = {"fbo_code": read_code(video), "window_code": backdrop_code(app, window, video)}
    print(f"  orientation through BackdropPass: FBO code {res['orientation']['fbo_code']}, window code "
          f"{res['orientation']['window_code']} -> {'upright, ok' if res['orientation']['window_code'] == res['orientation']['fbo_code'] is not None else 'WRONG (flipped / mirrored / unreadable)'}")
    rss_b = rss_mb()
    video.command("set", "pause", "no")
    res["C"] = r = run(window, app, query, args.frames, video=video, aspect=aspect)
    print(line("C  720p playing", r, a))

    # E / F: a step every 4th frame (a held key's repeat rate), paused
    video.command("set", "pause", "yes")
    video.command("seek", "4.0", "absolute+exact")
    res["E"] = r = run(window, app, query, args.frames, video=video, aspect=aspect,
                       step=lambda i: video.command("frame-step") if i % 4 == 0 else None)
    print(line("E  fwd step every 4th frame", r, a))
    res["F"] = r = run(window, app, query, args.frames, video=video, aspect=aspect,
                       step=lambda i: video.command("frame-back-step") if i % 4 == 0 else None)
    print(line("F  back step every 4th frame", r, a))

    # G: scrub - an exact seek to a random-walk position whenever the previous one has restarted playback
    import random

    rng = random.Random(7)
    state = {"pos": 6.0, "events": None}

    def scrub(_i):
        if state["events"] is not None and len(video.events) <= state["events"]:
            return
        state["pos"] = min(19.0, max(0.5, state["pos"] + rng.uniform(-0.4, 0.4)))
        state["events"] = len(video.events)
        video.command("seek", f"{state['pos']:.3f}", "absolute+exact")

    res["G"] = r = run(window, app, query, args.frames, video=video, aspect=aspect, step=scrub)
    print(line("G  scrub (exact, coalesced)", r, a))

    # H: playing + orbit
    cam = app.camera
    yaw0, pitch0 = cam.yaw, cam.pitch

    def orbit(i):
        cam.set_view(yaw0 + 0.01 * i, pitch0)
        app.viewport.on_camera_changed()

    video.command("set", "pause", "no")
    res["H"] = r = run(window, app, query, args.frames, video=video, aspect=aspect, step=orbit)
    print(line("H  720p playing + orbit", r, a))
    cam.set_view(yaw0, pitch0)
    app.viewport.on_camera_changed()
    detach_video(app)
    res["H0"] = r = run(window, app, query, args.frames, step=orbit)
    print(line("H0 orbit, no video", r, a))
    cam.set_view(yaw0, pitch0)
    app.viewport.on_camera_changed()

    # I: playing + a sculpt-stroke stand-in (as probe_likeness: vertices move every frame)
    mesh = app.scene.mesh
    ids = mesh.all_vertex_ids()
    verts = ids[:: max(1, len(ids) // 400)][:400]
    rest = {v: mesh.vertex_position(v) for v in verts}

    def stroke(i):
        d = 0.002 * ((i % 20) - 10)
        for v in verts:
            x, y, z = rest[v]
            mesh.set_vertex_position(v, (x + d, y, z + d))

    res["I0"] = r = run(window, app, query, args.frames, step=stroke)
    print(line(f"I0 stroke ({len(verts)} verts), no video", r, a))
    res["I"] = r = run(window, app, query, args.frames, video=video, aspect=aspect, step=stroke)
    print(line("I  720p playing + stroke", r, a))
    for v, p in rest.items():
        mesh.set_vertex_position(v, p)

    vram_v = vram_free_mb()
    detach_video(app)
    t0 = time.perf_counter()
    res["release_720_ms"] = round(video.release(), 1)

    # D: 1080p
    video = open_video(args.clip1080)
    video.command("set", "pause", "no")
    res["D"] = r = run(window, app, query, args.frames, video=video, aspect=aspect)
    print(line("D  1080p playing", r, a))
    detach_video(app)
    res["release_1080_ms"] = round(video.release(), 1)

    # J: closed
    res["J"] = r = run(window, app, query, args.frames)
    print(line("J  video closed", r, a))
    rss_j = rss_mb()
    cycles = []
    for _ in range(3):
        v = open_video(args.clip720)
        v.command("set", "pause", "no")
        run(window, app, query, 30, video=v, aspect=aspect)
        detach_video(app)
        v.release()
        cycles.append(rss_mb())
    vram_j = vram_free_mb()
    mem = {"rss_A_mb": rss_a, "rss_with_720_paused_mb": rss_b, "rss_after_close_mb": rss_j,
           "rss_after_3_more_cycles_mb": cycles, "vram_free_A_mb": vram_a, "vram_free_with_video_mb": vram_v,
           "vram_free_after_mb": vram_j}
    res["memory"] = mem

    def mb(x):
        return "n/a" if x is None else f"{x:.0f}"
    print(f"  memory: RSS A {mb(rss_a)} MB, 720p paused {mb(rss_b)} MB, after close {mb(rss_j)} MB, "
          f"after 3 more open/close cycles {[mb(c) for c in cycles]} MB")
    if vram_a is not None:
        print(f"  VRAM free (NVX): A {mb(vram_a)} MB, with 720p {mb(vram_v)} MB, after close {mb(vram_j)} MB")
    print(f"  release: 720p {res['release_720_ms']} ms, 1080p {res['release_1080_ms']} ms")
    out = args.json or HERE / (f"results_mirai_{platform.node()}_{date.today().isoformat()}_{args.hwdec}"
                                    f"_t{args.vd_threads or 'auto'}.json")
    out.write_text(json.dumps(res, indent=1, default=str))
    print(f"JSON: {out}")
    window.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
