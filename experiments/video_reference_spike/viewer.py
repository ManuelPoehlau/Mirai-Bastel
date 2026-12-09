"""Interactive prototype: a video rendered by libmpv into an application-owned FBO, shown in a pyglet window, with
play / pause, frame steps both ways and a timeline scrubber. Deliberately plain (no Mirai UI).

Usage (repo root):
    python experiments/video_reference_spike/viewer.py experiments/video_reference_spike/clips/720p30_h264_gop12.mp4
    python experiments/video_reference_spike/viewer.py C:/ref/anna.mp4 --hwdec dxva2-copy
    (or start without a file and drop one onto the window)

Keys (spike only, not Mirai bindings):
    Space           play / pause
    Right / Left    one frame forward / back (hold: repeats)
    Shift+Right/Left  10 frames forward / back (exact seek)
    Home / End      first / last frame
    M               scrub mode while dragging the timeline: exact-coalesced (default) / keyframes / exact
    C               read the burnt-in frame code of the test clips (shows "code" next to mpv's frame number)
    Esc             quit (releases mpv and the GL objects, prints the release time)
Mouse: drag on the timeline at the bottom; on release the exact frame under the pointer is shown.
"""

from __future__ import annotations

import argparse
import collections
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

MODES = ("exact-coalesced", "keyframes", "exact")
BAR_H = 28


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("file", nargs="?", type=Path)
    ap.add_argument("--hwdec", default="no")
    ap.add_argument("--renderer", default="gpu", choices=("gpu", "gpu-next"))
    ap.add_argument("--vd-threads", type=int, default=0,
                    help="decoder threads (mpv vd-lavc-threads; 0 = mpv's default: all cores + 1)")
    ap.add_argument("--size", type=int, nargs=2, default=(1280, 800))
    args = ap.parse_args(argv)

    import pyglet
    from pyglet import gl
    from pyglet.window import key, mouse

    import mpv_gl
    from spike_common import read_code

    window = pyglet.window.Window(*args.size, caption="Mirai video spike", resizable=True, file_drops=True)
    keys = key.KeyStateHandler()
    window.push_handlers(keys)
    batch = pyglet.graphics.Batch()
    bar_bg = pyglet.shapes.Rectangle(0, 0, 10, BAR_H, color=(40, 40, 44), batch=batch)
    bar_fg = pyglet.shapes.Rectangle(0, 0, 0, BAR_H, color=(70, 110, 160), batch=batch)
    marker = pyglet.shapes.Rectangle(0, 0, 2, BAR_H, color=(255, 220, 80), batch=batch)
    hud = pyglet.text.Label("", x=8, y=BAR_H + 8, font_size=11, color=(255, 255, 255, 255), batch=batch,
                            multiline=True, width=1200, anchor_y="bottom")
    video = mpv_gl.VideoSource(hwdec=args.hwdec, renderer=args.renderer, extra=({"vd-lavc-threads": args.vd_threads} if args.vd_threads else None), time_gpu=False)
    print(mpv_gl.libmpv_info())
    st = {"mode": 0, "drag": False, "drag_target": None, "in_flight": None, "code": False, "last_code": None,
          "fps": 30.0}
    ticks = collections.deque(maxlen=120)
    if args.file:
        video.load(str(args.file))

    def duration() -> float:
        return video.props.get("duration") or 0.0

    def fps() -> float:
        return video.props.get("container-fps") or st["fps"]

    def seek_to(t: float, flag: str) -> None:
        video.command("seek", f"{max(0.0, min(duration(), t)):.6f}", f"absolute+{flag}")

    def x_to_time(x: float) -> float:
        return max(0.0, min(1.0, x / max(1, window.width))) * duration()

    @window.event
    def on_file_drop(_x, _y, paths):
        video.load(paths[0])

    @window.event
    def on_key_press(symbol, modifiers):
        if symbol == key.SPACE:
            video.command("cycle", "pause")
        elif symbol in (key.RIGHT, key.LEFT) and modifiers & key.MOD_SHIFT:
            pos = video.props.get("time-pos") or 0.0
            seek_to(pos + (10 if symbol == key.RIGHT else -10) / fps(), "exact")
        elif symbol == key.HOME:
            seek_to(0.0, "exact")
        elif symbol == key.END:
            video.command("seek", "100", "absolute-percent+exact")
        elif symbol == key.M:
            st["mode"] = (st["mode"] + 1) % len(MODES)
        elif symbol == key.C:
            st["code"] = not st["code"]
        elif symbol == key.ESCAPE:
            shutdown()
            window.close()
            return pyglet.event.EVENT_HANDLED

    @window.event
    def on_text_motion(motion):  # arrows, with the OS key repeat
        if keys[key.LSHIFT] or keys[key.RSHIFT]:
            return  # Shift+arrow: the 10-frame seek in on_key_press
        if motion == key.MOTION_RIGHT:
            video.command("frame-step")
        elif motion == key.MOTION_LEFT:
            video.command("frame-back-step")

    @window.event
    def on_mouse_press(x, y, button, _mods):
        if button == mouse.LEFT and y <= BAR_H:
            st["drag"] = True
            st["drag_target"] = x_to_time(x)

    @window.event
    def on_mouse_drag(x, _y, _dx, _dy, buttons, _mods):
        if st["drag"] and buttons & mouse.LEFT:
            st["drag_target"] = x_to_time(x)

    @window.event
    def on_mouse_release(x, _y, button, _mods):
        if st["drag"] and button == mouse.LEFT:
            st["drag"] = False
            seek_to(x_to_time(x), "exact")  # release: the exact frame under the pointer
            st["in_flight"] = None

    def scrub_tick() -> None:
        if not st["drag"] or st["drag_target"] is None:
            return
        mode = MODES[st["mode"]]
        if mode == "exact-coalesced":
            if st["in_flight"] is not None and len(video.events) <= st["in_flight"]:
                return  # the previous seek has not shown a frame yet: wait, keep only the newest target
            st["in_flight"] = len(video.events)
            seek_to(st["drag_target"], "exact")
        else:
            seek_to(st["drag_target"], "keyframes" if mode == "keyframes" else "exact")
        st["drag_target_sent"] = st["drag_target"]

    @window.event
    def on_draw():
        a = time.perf_counter()
        window.clear()
        if video.fbo:
            vw, vh = video.size
            ww, wh = window.get_framebuffer_size()
            avail_h = wh - BAR_H
            s = min(ww / vw, avail_h / vh)
            dw, dh = int(vw * s), int(vh * s)
            x0, y0 = (ww - dw) // 2, BAR_H + (avail_h - dh) // 2
            gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, video.fbo)
            gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, 0)
            gl.glBlitFramebuffer(0, 0, vw, vh, x0, y0, x0 + dw, y0 + dh, gl.GL_COLOR_BUFFER_BIT, gl.GL_LINEAR)
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
        d = duration()
        pos = video.props.get("time-pos") or 0.0
        bar_bg.width = window.width
        bar_fg.width = window.width * (pos / d if d else 0.0)
        marker.x = window.width * ((st["drag_target"] if st["drag"] else pos) / d if d else 0.0)
        render = video.stats.render_wall_ms[-60:]
        t = sorted(ticks)
        p95 = t[int(0.95 * (len(t) - 1))] if t else 0.0
        frame_no = round(pos * fps())  # mpv's own estimate is the same product (time x fps): wrong for VFR footage
        code = f"  code {st['last_code']}" if st["code"] else ""
        hud.text = (f"{'PAUSE' if video.props.get('pause') else 'PLAY'}  t {pos:7.3f} / {d:7.3f} s  frame {frame_no}{code}"
                    f"  ({fps():.3f} fps)   scrub mode [M]: {MODES[st['mode']]}\n"
                    f"{video.size[0]}x{video.size[1]} {video.props.get('video-codec') or ''}  hwdec {video.props.get('hwdec-current')}"
                    f"  mpv render {max(render) if render else 0:5.2f} ms max (last 60)  app frame p95 {p95:5.2f} ms"
                    f"  drops {video.props.get('frame-drop-count')}/{video.props.get('decoder-frame-drop-count')}")
        batch.draw()
        ticks.append((time.perf_counter() - a) * 1e3)

    def tick(_dt):
        video.pump()
        scrub_tick()
        if video.render_if_needed() and st["code"]:
            st["last_code"] = read_code(video)

    pyglet.clock.schedule_interval(tick, 1 / 120.0)

    def shutdown():
        if video.handle is None:
            return
        pyglet.clock.unschedule(tick)
        window.switch_to()
        print(f"released mpv + FBO in {video.release():.1f} ms")

    @window.event
    def on_close():
        shutdown()

    pyglet.app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
