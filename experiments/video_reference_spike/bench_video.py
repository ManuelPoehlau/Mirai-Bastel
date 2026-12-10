"""Video spike benchmark 1: frame accuracy, step / seek latency and playback cost per clip - libmpv alone, rendering
into the application-owned FBO on pyglet's own GL context (no Mirai scene; `bench_mirai.py` adds the viewport).

Usage (repo root):
    python experiments/video_reference_spike/bench_video.py                       # every clip in clips/manifest.json
    python experiments/video_reference_spike/bench_video.py --clips 720p30_h264_gop12.mp4 --hwdec dxva2-copy
    python experiments/video_reference_spike/bench_video.py --quick               # fewer steps (function check)
    python experiments/video_reference_spike/bench_video.py --file C:/ref/anna.mp4   # own footage: no frame codes,
                                                                                    # latencies and playback only
Per clip, in this order (every "correct" means: the frame code read back from the FBO equals the expected frame):
  load      open -> first frame drawn (ms)
  fwd step  `frame-step` from frame 100, N times: latency, wrong / repeated / skipped frames
  back step `frame-back-step` from the end of a GOP (frame 240), N times: latency, wrong frames
  seek ex.  `seek <pts> absolute+exact` to K random frames: latency, wrong frames
  seek kf.  `seek <pts> absolute+keyframes`: latency and how far the shown frame is from the target
  resume    play ~1 s, pause, then step +1 / -1 from the shown frame (consistency after pause / resume)
  drag      a 1 s timeline drag over 90 frames at 60 Hz, three ways (keyframes / exact / exact-coalesced):
            frames shown per second, the shown frame's distance to the pointer, then release -> exact frame (ms)
  play      real-time playback for S seconds at a 60 Hz app tick: tick time, video frames drawn, drops, CPU, memory
Latencies are raw (a tight 0.5 ms poll); in a 60 Hz app add up to one tick (16.7 ms) until the next draw.

Prints plain ASCII and writes the same numbers as JSON (`--json`, default results_<host>_<date>_<hwdec>_t<threads>.json, git-ignored).
"""

from __future__ import annotations

import argparse
import json
import platform
import random
import sys
import time
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from spike_common import (CpuMeter, fmt, read_code, rss_mb, settle, summary, vram_free_mb,  # noqa: E402
                          wait_frame)

TICK = 1.0 / 60.0


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--clips", nargs="*", default=None, help="file names from clips/manifest.json (default: all)")
    ap.add_argument("--clip-dir", type=Path, default=HERE / "clips")
    ap.add_argument("--file", type=Path, default=None, help="own footage without frame codes (latency + playback)")
    ap.add_argument("--hwdec", default="no", help="no (software, the baseline) | auto-copy | dxva2-copy | d3d11va-copy")
    ap.add_argument("--renderer", default="gpu", choices=("gpu", "gpu-next"))
    ap.add_argument("--vd-threads", type=int, default=0,
                    help="decoder threads (mpv vd-lavc-threads; 0 = mpv's default: all cores + 1)")
    ap.add_argument("--max-size", type=int, nargs=2, default=None, metavar=("W", "H"),
                    help="cap the video texture (mpv scales on the GPU), e.g. 1920 1080")
    ap.add_argument("--quick", action="store_true", help="10 steps / 8 seeks / 3 s playback")
    ap.add_argument("--steps", type=int, default=30)
    ap.add_argument("--seeks", type=int, default=20)
    ap.add_argument("--play-seconds", type=float, default=8.0)
    ap.add_argument("--skip", nargs="*", default=[], choices=("accuracy", "drag", "play"))
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args(argv)
    if args.quick:
        args.steps, args.seeks, args.play_seconds = 10, 8, 3.0
    return args


def frame_time(entry: dict, k: int) -> float:
    if entry.get("pts"):
        return entry["pts"][k]
    return k / entry["fps"]


def seek_exact(video, entry, k: int, timeout=10.0):
    video.command("seek", f"{frame_time(entry, k):.6f}", "absolute+exact")
    return wait_frame(video, k, timeout)


# -- the accuracy block -------------------------------------------------------------------------------------------

def run_seek_steps(video, entry, start: int, n: int, direction: int, how: str = "pts") -> dict:
    """The next / previous frame by an exact seek instead of `frame-step`: `pts` = `seek <pts of k+-1> absolute+exact`
    (the app knows the frame times), `cmd` = `frame-step +-1 seek` (mpv >= 0.38 syntax)."""
    lat, wrong, timeouts = [], 0, 0
    seek_exact(video, entry, start)
    cur = settle(video, 0.15)
    if cur is None:
        return {"error": "no start frame"}
    for _ in range(n):
        expect = cur + direction
        if expect < 0 or expect >= entry["frames"]:
            break
        if how == "pts":
            video.command("seek", f"{frame_time(entry, expect):.6f}", "absolute+exact")
        else:
            try:
                rid = video.command("frame-step", str(direction), "seek")
            except RuntimeError:  # mpv < 0.38: `frame-step` takes no arguments
                return {"unsupported": True}
        ms, _shown, _ = wait_frame(video, expect, timeout=8.0)
        if how == "cmd" and rid in video.replies and video.replies[rid] < 0:
            return {"unsupported": True}
        if ms is None:
            timeouts += 1
            wrong += 1
            got = settle(video, 0.2)
            if how == "cmd" and rid in video.replies and video.replies[rid] < 0:
                return {"unsupported": True}
            cur = got if got is not None else expect
            continue
        lat.append(ms)
        after = settle(video, 0.05, 0.5)
        if after != expect:
            wrong += 1
        cur = after if after is not None else expect
    return {"latency": summary(lat), "wrong": wrong, "timeouts": timeouts}


def run_steps(video, entry, start: int, n: int, direction: int) -> dict:
    lat, wrong, timeouts, detail = [], 0, 0, []
    ok_start = seek_exact(video, entry, start)[0] is not None
    settle(video, 0.15)
    cur = read_code(video)
    for _ in range(n):
        expect = cur + direction
        if expect < 0 or expect >= entry["frames"]:
            break
        if direction > 0:
            video.command("frame-step")
        else:
            video.command("frame-back-step")
        ms, shown, _ = wait_frame(video, expect, timeout=8.0)
        if ms is None:
            timeouts += 1
            # what is on screen after the step settles - wrong, repeated or skipped?
            got = settle(video, 0.2)
            detail.append((expect, got))
            wrong += 1
            cur = got if got is not None else expect
            continue
        lat.append(ms)
        extra = [c for c in shown[:-1] if c not in (cur, expect)]
        if extra:
            detail.append((expect, extra))
        # after the right frame: does anything else follow (an overshoot)?
        after = settle(video, 0.05, 0.5)
        if after != expect:
            wrong += 1
            detail.append((expect, after))
            cur = after if after is not None else expect
        else:
            cur = expect
    return {"start_ok": ok_start, "latency": summary(lat), "wrong": wrong, "timeouts": timeouts,
            "detail": detail[:10]}


def run_seeks(video, entry, k: int, mode: str, rng: random.Random) -> dict:
    lat, wrong, offsets, timeouts = [], 0, [], 0
    n = entry["frames"]
    for _ in range(k):
        target = rng.randrange(0, n - 1)
        t0 = time.perf_counter()
        if mode == "exact":
            video.command("seek", f"{frame_time(entry, target):.6f}", "absolute+exact")
            ms, _shown, last = wait_frame(video, target, timeout=10.0)
            if ms is None:
                timeouts += 1
                wrong += 1
                offsets.append((settle(video, 0.2) or -999) - target)
            else:
                lat.append(ms)
                after = settle(video, 0.05, 0.5)
                if after != target:
                    wrong += 1
                    offsets.append((after or -999) - target)
        else:
            video.command("seek", f"{frame_time(entry, target):.6f}", "absolute+keyframes")
            # the first frame shown after the seek is the result (a keyframe)
            restarts = len(video.events)
            ms, _shown, last = wait_frame(video, lambda c: c is not None and len(video.events) > restarts,
                                          timeout=10.0)
            last = settle(video, 0.05, 0.5)
            ms = (time.perf_counter() - t0) * 1e3 if ms is not None else None
            if ms is None:
                timeouts += 1
            else:
                lat.append(ms)
                offsets.append((last if last is not None else -999) - target)
    out = {"latency": summary(lat), "wrong": wrong, "timeouts": timeouts}
    if offsets:
        out["offset_frames"] = summary([abs(o) for o in offsets])
    return out


def run_resume(video, entry) -> dict:
    seek_exact(video, entry, 60)
    video.command("set", "pause", "no")
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < 1.0:
        video.pump()
        video.render_if_needed()
        time.sleep(0.002)
    video.command("set", "pause", "yes")
    shown = settle(video, 0.3)
    est = video.get_string("estimated-frame-number")
    res = {"paused_at": shown, "mpv_estimated_frame": est}
    if shown is None:
        return res
    video.command("frame-step")
    ms, _s, last = wait_frame(video, shown + 1, 5.0)
    res["step_fwd_ok"] = ms is not None and settle(video, 0.05, 0.5) == shown + 1
    video.command("frame-back-step")
    ms, _s, last = wait_frame(video, shown, 5.0)
    res["step_back_ok"] = ms is not None and settle(video, 0.05, 0.5) == shown
    return res


def run_drag(video, entry, mode: str, span: int = 90, seconds: float = 1.0) -> dict:
    """A timeline drag from frame 150 to 150 + span in `seconds` at 60 Hz, then release."""
    a, b = 150, min(150 + span, entry["frames"] - 2)
    seek_exact(video, entry, a)
    settle(video, 0.1)
    flag = "absolute+keyframes" if mode == "keyframes" else "absolute+exact"
    in_flight_until_restart = None
    pending = None
    shown, lags = 0, []
    t0 = time.perf_counter()
    next_tick = t0
    target = a
    sent = 0
    while True:
        now = time.perf_counter()
        u = (now - t0) / seconds
        if u >= 1.0:
            break
        target = round(a + (b - a) * u)
        if now >= next_tick:
            next_tick += TICK
            if mode == "exact-coalesced":
                if in_flight_until_restart is not None and len(video.events) > in_flight_until_restart:
                    in_flight_until_restart = None
                if in_flight_until_restart is None:
                    in_flight_until_restart = len(video.events)
                    video.command("seek", f"{frame_time(entry, target):.6f}", flag)
                    sent += 1
                    pending = None
                else:
                    pending = target
            else:
                video.command("seek", f"{frame_time(entry, target):.6f}", flag)
                sent += 1
        video.pump()
        if video.render_if_needed():
            code = read_code(video)
            shown += 1
            if code is not None:
                lags.append(abs(target - code))
        time.sleep(0.0005)
    # release: exact seek to the final frame
    t_rel = time.perf_counter()
    video.command("seek", f"{frame_time(entry, b):.6f}", "absolute+exact")
    ms, _s, _last = wait_frame(video, b, 10.0)
    final = settle(video, 0.1, 1.0)
    return {"mode": mode, "seeks_sent": sent, "frames_shown_per_s": round(shown / seconds, 1),
            "lag_frames": summary(lags), "release_ms": None if ms is None else round(ms, 1),
            "release_ok": final == b, "release_wall_ms": round((time.perf_counter() - t_rel) * 1e3, 1),
            "unused_pending": pending is not None}


def run_vfr_extra(video, entry) -> dict:
    """VFR: mpv's `estimated-frame-number` (time x fps) against the real frame index, and `frame-step 1 seek`."""
    mism = 0
    checked = 0
    for k in (5, 17, 33, 101, 250, 401):
        if k >= entry["frames"]:
            continue
        seek_exact(video, entry, k)
        settle(video, 0.1)
        est = video.get_string("estimated-frame-number")
        checked += 1
        if est is None or int(est) != k:
            mism += 1
    return {"estimated_frame_number_wrong": f"{mism}/{checked}"}


# -- playback -----------------------------------------------------------------------------------------------------

def run_play(video, entry, seconds: float, window) -> dict:
    from pyglet import gl

    start = min(30, entry["frames"] - 1) if entry else 0
    if entry:
        seek_exact(video, entry, start)
    settle(video, 0.1)
    video.pump()
    drops0 = (video.props.get("frame-drop-count") or 0, video.props.get("decoder-frame-drop-count") or 0)
    renders0 = video.stats.renders
    rw0 = len(video.stats.render_wall_ms)
    rss0 = rss_mb()
    vram0 = vram_free_mb()
    video.command("set", "pause", "no")
    ticks, codes = [], []
    cpu = CpuMeter()
    t0 = time.perf_counter()
    next_tick = t0
    w, h = window.get_framebuffer_size()
    while time.perf_counter() - t0 < seconds:
        a = time.perf_counter()
        video.pump()
        if video.render_if_needed() and entry:
            codes.append(read_code(video))
        if video.fbo:  # stand-in for the backdrop draw: blit the video texture to the window
            gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, video.fbo)
            gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, 0)
            gl.glBlitFramebuffer(0, 0, *video.size, 0, 0, w, h, gl.GL_COLOR_BUFFER_BIT, gl.GL_LINEAR)
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
        gl.glFinish()
        ticks.append((time.perf_counter() - a) * 1e3)
        next_tick += TICK
        delay = next_tick - time.perf_counter()
        if delay > 0:
            time.sleep(delay)
        else:
            next_tick = time.perf_counter()
    cpu_out = cpu.stop()
    video.command("set", "pause", "yes")
    settle(video, 0.1)
    video.pump()
    drops = ((video.props.get("frame-drop-count") or 0) - drops0[0],
             (video.props.get("decoder-frame-drop-count") or 0) - drops0[1])
    frames = video.stats.renders - renders0
    out = {"seconds": seconds, "tick": summary(ticks), "video_frames_drawn": frames,
           "video_fps": round(frames / seconds, 1), "vo_drops": drops[0], "decoder_drops": drops[1],
           "mpv_render_wall": summary(video.stats.render_wall_ms[rw0:]), "cpu": cpu_out,
           "rss_mb": None if rss0 is None else round(rss_mb(), 1), "rss_delta_mb": None if rss0 is None else round(rss_mb() - rss0, 1)}
    if video.time_gpu:
        out["mpv_render_gpu"] = summary(video.stats.render_gpu_ms[rw0:])
    if vram0 is not None:
        out["vram_used_mb"] = round(vram0 - (vram_free_mb() or vram0), 1)
    if entry and codes:
        valid = [c for c in codes if c is not None]
        repeats = sum(1 for x, y in zip(valid, valid[1:]) if y == x)
        jumps = [y - x for x, y in zip(valid, valid[1:]) if y - x > 1]
        out["sequence"] = {"first": valid[0] if valid else None, "last": valid[-1] if valid else None,
                           "repeats": repeats, "skipped_frames": sum(j - 1 for j in jumps), "unreadable": len(codes) - len(valid)}
    return out


# -- main ---------------------------------------------------------------------------------------------------------

def run_clip(args, window, path: Path, entry: dict | None) -> dict:
    import mpv_gl

    rss_before = rss_mb()
    vram_before = vram_free_mb()
    video = mpv_gl.VideoSource(hwdec=args.hwdec, renderer=args.renderer, extra=({"vd-lavc-threads": args.vd_threads} if args.vd_threads else None),
                               max_size=tuple(args.max_size) if args.max_size else None, time_gpu=True)
    res = {"file": path.name, "init_ms": round(video.init_ms, 1)}
    t0 = time.perf_counter()
    video.load(str(path))
    ms, _s, first = wait_frame(video, lambda c: video.fbo != 0, 15.0)
    res["load_first_frame_ms"] = None if ms is None else round((time.perf_counter() - t0) * 1e3, 1)
    video.pump()
    res["texture"] = list(video.size)
    res["hwdec_current"] = video.props.get("hwdec-current")
    res["codec"] = video.props.get("video-codec")
    if entry:
        res["first_code"] = read_code(video)
    print(f"\n== {path.name}  ({entry['width']}x{entry['height']} {entry['fps']} fps{' VFR' if entry and entry['vfr'] else ''}, "
          f"{entry['bytes'] / 1e6:.1f} MB, {entry['mb_per_min']} MB/min)" if entry else f"\n== {path.name}")
    print(f"  init {res['init_ms']} ms, first frame {res['load_first_frame_ms']} ms, texture {video.size}, "
          f"hwdec {res['hwdec_current']}, first code {res.get('first_code')}")
    rng = random.Random(1234)
    if entry and "accuracy" not in args.skip:
        fwd = run_steps(video, entry, 100, args.steps, +1)
        print(f"  fwd step   {fmt(fwd['latency'])}  wrong {fwd['wrong']}, timeouts {fwd['timeouts']} {fwd['detail'] or ''}")
        back = run_steps(video, entry, min(240, entry["frames"] - 1), args.steps, -1)
        print(f"  back step  {fmt(back['latency'])}  wrong {back['wrong']}, timeouts {back['timeouts']} {back['detail'] or ''}")
        sf = run_seek_steps(video, entry, 100, args.steps, +1)
        sb = run_seek_steps(video, entry, min(240, entry["frames"] - 1), args.steps, -1)
        print(f"  +1 by pts  {fmt(sf.get('latency', {}))}  wrong {sf.get('wrong')}   "
              f"-1 by pts {fmt(sb.get('latency', {}))}  wrong {sb.get('wrong')}")
        sc = run_seek_steps(video, entry, 100, min(args.steps, 10), +1, how="cmd")
        print("  frame-step 1 seek  " + ("unsupported by this mpv" if sc.get("unsupported") else
                                        f"{fmt(sc.get('latency', {}))}  wrong {sc.get('wrong')}"))
        res.update(step_fwd_by_pts=sf, step_back_by_pts=sb, frame_step_seek=sc)
        ex = run_seeks(video, entry, args.seeks, "exact", rng)
        print(f"  seek exact {fmt(ex['latency'])}  wrong {ex['wrong']}, timeouts {ex['timeouts']}"
              f"{'  off ' + fmt(ex['offset_frames'], 'fr') if 'offset_frames' in ex else ''}")
        kf = run_seeks(video, entry, args.seeks, "keyframes", rng)
        print(f"  seek kf    {fmt(kf['latency'])}  distance to target {fmt(kf.get('offset_frames', {}), 'fr')}")
        rs = run_resume(video, entry)
        print(f"  resume     paused at {rs.get('paused_at')} (mpv estimate {rs.get('mpv_estimated_frame')}), "
              f"step +1 {'ok' if rs.get('step_fwd_ok') else 'WRONG'}, step -1 {'ok' if rs.get('step_back_ok') else 'WRONG'}")
        res.update(fwd_step=fwd, back_step=back, seek_exact=ex, seek_keyframes=kf, resume=rs)
        if entry.get("vfr"):
            res["vfr"] = run_vfr_extra(video, entry)
            print(f"  vfr        mpv estimated-frame-number wrong {res['vfr']['estimated_frame_number_wrong']}")
    if entry and "drag" not in args.skip:
        res["drag"] = []
        for mode in ("keyframes", "exact", "exact-coalesced"):
            d = run_drag(video, entry, mode)
            res["drag"].append(d)
            print(f"  drag {mode:<15} shown {d['frames_shown_per_s']:5.1f}/s, lag {fmt(d['lag_frames'], 'fr')}, "
                  f"release {d['release_ms']} ms {'ok' if d['release_ok'] else 'WRONG'}")
    if "play" not in args.skip:
        p = run_play(video, entry, args.play_seconds, window)
        res["play"] = p
        seq = p.get("sequence", {})
        print(f"  play {p['seconds']:.0f}s   video {p['video_fps']} fps drawn, drops vo {p['vo_drops']} / dec {p['decoder_drops']}, "
              f"tick {fmt(p['tick'])}")
        print(f"             mpv render wall {fmt(p['mpv_render_wall'])}; gpu {fmt(p.get('mpv_render_gpu', {}))}")
        print(f"             CPU: process {p['cpu']['process_cores']} cores, main thread {p['cpu']['main_thread_cores']}, "
              f"other threads {p['cpu']['other_threads_cores']}{'  per core ' + str(p['cpu'].get('per_core_percent')) if 'per_core_percent' in p['cpu'] else ''}")
        print(f"             RSS {p['rss_mb']} MB (+{p['rss_delta_mb']} during play)"
              f"{', VRAM used ' + str(p['vram_used_mb']) + ' MB' if 'vram_used_mb' in p else ''}"
              f"{'  sequence ' + str(seq) if seq else ''}")
    res["rss_with_video_mb"] = None if rss_before is None else round(rss_mb() - rss_before, 1)
    if vram_before is not None:
        res["vram_with_video_mb"] = round(vram_before - (vram_free_mb() or vram_before), 1)
    res["release_ms"] = round(video.release(), 1)
    res["rss_after_release_mb"] = None if rss_before is None else round(rss_mb() - rss_before, 1)
    if vram_before is not None:
        res["vram_after_release_mb"] = round(vram_before - (vram_free_mb() or vram_before), 1)
    print(f"  memory     with video +{res['rss_with_video_mb']} MB RSS"
          f"{', +' + str(res.get('vram_with_video_mb')) + ' MB VRAM' if 'vram_with_video_mb' in res else ''}; "
          f"release {res['release_ms']} ms -> +{res['rss_after_release_mb']} MB RSS"
          f"{', +' + str(res.get('vram_after_release_mb')) + ' MB VRAM' if 'vram_after_release_mb' in res else ''}")
    return res


def main(argv=None) -> int:
    args = parse_args(argv)
    import pyglet

    window = pyglet.window.Window(1024, 768, visible=False, caption="video spike bench")
    window.switch_to()
    from spike_common import header

    lines = header("Video reference spike - bench_video (libmpv render API -> own FBO)")
    lines.append(f"Options: hwdec={args.hwdec} renderer={args.renderer} vd-threads={args.vd_threads or 'default'} max_size={args.max_size} steps={args.steps} "
                 f"seeks={args.seeks} play={args.play_seconds}s")
    print("\n".join(lines))
    results = {"header": lines, "clips": []}
    if args.file is not None:
        results["clips"].append(run_clip(args, window, args.file, None))
    else:
        manifest = json.loads((args.clip_dir / "manifest.json").read_text())
        results["ffmpeg_used_for_clips"] = manifest.get("ffmpeg")
        names = args.clips or sorted(manifest["clips"])
        for name in names:
            entry = manifest["clips"][name]
            path = args.clip_dir / name
            if not path.exists():
                print(f"\n== {name}: missing, skipped")
                continue
            try:
                results["clips"].append(run_clip(args, window, path, entry))
            except Exception as exc:  # one clip failing must not hide the others
                print(f"  FAILED: {exc!r}")
                results["clips"].append({"file": name, "error": repr(exc)})
    out = args.json or HERE / (f"results_{platform.node()}_{date.today().isoformat()}_{args.hwdec}"
                                    f"_t{args.vd_threads or 'auto'}.json")
    out.write_text(json.dumps(results, indent=1, default=str))
    print(f"\nJSON: {out}")
    window.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
