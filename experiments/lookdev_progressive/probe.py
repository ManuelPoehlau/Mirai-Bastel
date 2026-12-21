"""Stage-0 probe of the progressive-rendering reassessment (docs/research/LOOKDEV_PROGRESSIVE_RENDERING_GPU_CPU_
REASSESSMENT_2026-12-01.md §10.1): rows E-1 ... E-4 for the reference PC. Experiment only - nothing in `src/` changes; the
stored frame, the accumulator and the jitter exist only in this process.

Usage (repo root; a window opens for the E-1 rows - leave it uncovered):
    python experiments/lookdev_progressive/probe.py                       # everything, about 5-6 minutes
    python experiments/lookdev_progressive/probe.py --rows e2,e4          # some rows
    xvfb-run -a python experiments/lookdev_progressive/probe.py --quick   # container: a function check, no valid times

Set the NVIDIA driver to "prefer maximum performance" first (REFERENCE_HARDWARE §2). Scene
`scenes/Gollum_Head_05.mirai.json` as saved, every built LookDev effect allowed, tier Hoch (Mittel = Hoch minus S9 for
the samples of E-4), views framed (3/4) and close (the face filling the frame), 1024x768.

Rows:
- **E-1 the real loop** (`--loop-surface`, SubD 1): `--loop-seconds` of the app's own sequence per tick - `update_viewport
  (dt)`, clear, `Viewport.sync`, `Viewport.render`, `flip` (vsync as the window has it), events - measured after a 1 s
  pre-roll, at most `--loop-hz` (60) ticks per second as the app's clock (the first reference-PC run, 2026-12-01, showed
  that vsync alone does not hold the loop: 480 ticks/s): ticks per second, the tick interval, the GPU ms per frame (a non-blocking query ring, as the room's own
  timer), the GPU busy share (GPU ms x ticks / wall), the main thread's work share (the tick without the swap wait) and
  the process CPU (`process_time` / wall; above 100 % = more than one core, the driver's threads included). The HUD
  and the ImGui panels are not drawn (the app adds them). Modes: `modelling still` (the room closed), `lookdev orbit`
  (a camera step every tick: Interactive), `lookdev still` (Hoch, refinement off: today's still image), `lookdev still
  maximal` („In Ruhe verfeinern“, Maximal: today's idle image), `lookdev still stored` (the reassessment's §9.1: when
  the signature and the configuration are unchanged, the stored colour + depth are composited instead of a new frame).
- **E-2 copy and composite** (`timed`, `glFinish`): the still LookDev frame (meshes only), then the copy of its colour,
  of its depth (`glCopyTexSubImage2D` and the blit into a depth FBO), the composite of both, and a check that the
  composite gives back the frame (colour max difference, depth in units of 2^-24, GL errors).
- **E-3 accumulator stability** (offscreen, `--e3-sizes`, 1024x768 and 1920x1080 - no window resize): `GL_RGBA16` and
  `GL_RGBA16F`, by constant-alpha blending and by ping-pong, averaging "post" (decoded frames); and `GL_RGBA16F` with
  "inv" (the tone curve undone per frame, values above 1 - E-5's best form); `--e3-frames` frames of add (render into the target) ->
  composite (sample it) -> flip, a new mean every 64 frames, a row stopped after `--e3-row-seconds` (60) as too slow; GL errors, the first failing frame, the mean against NumPy
  (linear max error, display max difference), the GPU ms of an add and a composite, free VRAM before / after.
- **E-4 one refinement sample** (Mittel = Hoch minus S9): `sample cam` - a Halton camera offset, the frame, its copy,
  the add, the composite with the stored depth; `sample key` - the same with the jittered key (a dedicated 1024² map
  from a direction on the key's disc, full resolution, re-rendered every sample; the shading keeps the key);
  `sample whole` - the whole key moved to that direction with size 0 (the reference's construction, through the light
  setter; the environment cube does not depend on the key, so it is not rebuilt). `GL_TIMESTAMP` marks the frame, the
  depth pass inside it and the overhead (R-4: the bubble = the key frame's growth beyond its depth pass); the wall ms
  against the 50 ms ceiling; the room's own map renders during and after (L-8: it stays cached).

- **S-2 the production refinement** (AD-040 §15.3, LD-3b Stage 2 as built in `src/`; since Stage 3, §15.4 / §15.13, the
  Maximal rows are the whole jittered key - 16 or 32 samples, each with its own key map; `--rows s2`, not in the default
  run; `--loop-surface`, SubD 1): „In Ruhe verfeinern“ with the idle tier Hoch and Maximal, per view; for
  `--loop-seconds` cycles of a camera step and the ticks until the room is Converged (at most 4 s each), at the app's
  60 Hz clock: the time from the step to Converged, the samples in the mean, the room's own GPU ms per sample (its
  timer, what its scheduler is fed), the tick interval while refining (p50 / max: the input waits at most one sample),
  the samples' GPU share of the refinement's wall time (the scheduler's duty is 25 %; the composites between are not
  timed by the room, ≈ 0.2 ms each), then 2 s still: the GPU busy share of the converged room (the probe's timer).
  AD-040 §15.17: `s2` also runs Maximal under the Dramatic preset without / with the samples' fill / rim occlusion
  per view („S-2 occlusion Dramatic ohne / mit“, with the atlas's renders); the saved studio is restored after.

Each row prints at once; a failing row prints its error and the run goes on. Plain ASCII output.
"""

from __future__ import annotations

import argparse
import ctypes
import statistics
import sys
import time
import traceback
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import _setup  # noqa: E402,F401
import progressive_math as pm  # noqa: E402

ROWS = ("e1", "e2", "e3", "e4", "s2")
DEFAULT_ROWS = ("e1", "e2", "e3", "e4")  # s2 measures `src/` (Stage 2), run it on its own
VIEWS = ("framed", "close")
SURFACES = ("cage", "subd1")
WARMUP = 5
DEFAULT_DRAWS = 30
LOOP_SECONDS = 8.0
LOOP_HZ = 60.0           # E-1: the app's clock (`main.run`: `schedule_interval(_tick, 1 / 60)`)
E3_ROW_SECONDS = 60.0    # E-3: RGBA16 + blending ran at 1.8 s per add on the 9800 GTX (2026-12-01): 600 frames = 18 min
PREROLL_SECONDS = 1.0
E3_SAMPLES = 64          # a new mean every this many frames (even: the frames alternate A / B)
E4_SAMPLES = 32          # the jitter cycle: REF's count of key directions
KEY_SIZE = 0.45          # the spread of the jittered key's directions (Manu's „Weichheit“); the cost does not use it
CLEAR = (0.1, 0.1, 0.11)
QUICK = dict(draws=2, loop_seconds=1.0, e3_frames=8, e3_sizes=((256, 192),), views=("framed",), surfaces=("cage",))


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--rows", default=",".join(DEFAULT_ROWS), help="from e1,e2,e3,e4,s2")
    parser.add_argument("--size", type=int, nargs=2, default=(1024, 768), metavar=("W", "H"))
    parser.add_argument("--draws", type=int, default=DEFAULT_DRAWS)
    parser.add_argument("--surfaces", default=",".join(SURFACES))
    parser.add_argument("--views", default=",".join(VIEWS))
    parser.add_argument("--loop-surface", default="subd1", choices=SURFACES)
    parser.add_argument("--loop-seconds", type=float, default=LOOP_SECONDS)
    parser.add_argument("--loop-hz", type=float, default=LOOP_HZ,
                        help="E-1: at most this many ticks per second, as the app's 1/60 s clock (0 = as fast as it goes)")
    parser.add_argument("--e3-frames", type=int, default=pm.E3_FRAMES)
    parser.add_argument("--e3-sizes", default="1024x768,1920x1080")
    parser.add_argument("--e3-row-seconds", type=float, default=E3_ROW_SECONDS,
                        help="stop an E-3 row after this many seconds (a combination the driver runs in software)")
    parser.add_argument("--e4-format", default="rgba16f", choices=("rgba16", "rgba16f"))
    parser.add_argument("--quick", action="store_true", help="container function check: tiny counts, cage, framed")
    args = parser.parse_args(argv)
    args.rows = tuple(r for r in args.rows.lower().split(",") if r)
    args.surfaces = tuple(s for s in args.surfaces.split(",") if s)
    args.views = tuple(v for v in args.views.split(",") if v)
    try:
        args.e3_sizes = tuple(tuple(int(v) for v in item.lower().split("x")) for item in args.e3_sizes.split(",")
                              if item)
    except ValueError:
        parser.error("--e3-sizes: WxH[,WxH]")
    if args.quick:
        for name, value in QUICK.items():
            setattr(args, name, value)
        args.loop_surface = "cage"
    if (not set(args.rows) <= set(ROWS) or not set(args.surfaces) <= set(SURFACES) or not set(args.views) <= set(VIEWS)
            or args.draws < 1 or args.e3_frames < 1 or args.loop_seconds <= 0):
        parser.error("--rows from e1..e4,s2, --surfaces from cage,subd1, --views from framed,close, counts >= 1")
    return args


def say(line: str = "") -> None:
    print(line, flush=True)


def guarded(label: str, fn) -> None:
    """Run one row; a failure prints its error (and clears pending GL errors) instead of ending the run."""
    from drag_cost.probe_lookdev import drain_gl_errors

    try:
        fn()
    except Exception as exc:  # noqa: BLE001 - a probe row must never end the run
        say(f"  {label}: FAILED ({type(exc).__name__}: {exc})")
        for line in traceback.format_exc().strip().splitlines()[-4:]:
            say(f"    {line}")
        errors = drain_gl_errors()
        if errors:
            say(f"    GL errors drained: {', '.join(f'0x{e:04X}' for e in errors)}")


def ms(values) -> str:
    return f"{pm.p50(values):7.2f}" if values else "    n/a"


def gl_error() -> int:
    from pyglet import gl

    return int(gl.glGetError())


# -- the room --------------------------------------------------------------------------------------------------------

class Room:
    """The window, the app, the framebuffer size and one GL query, with the room's helpers of `probe_lookdev_room`."""

    def __init__(self, size) -> None:
        from pyglet import gl

        from drag_cost.probe_lookdev import build_app

        self.window, self.app = build_app(tuple(size))
        self.size = tuple(self.window.get_framebuffer_size())
        query = gl.GLuint()
        gl.glGenQueries(1, ctypes.byref(query))
        self.query = query.value

    def frame(self, draw=None) -> tuple[float, float]:
        from drag_cost.probe_lookdev import timed_frame

        return timed_frame(self.window, self.size, self.query, draw or self.app.viewport.render)

    def ticks(self, n: int = 1) -> None:
        for _ in range(n):
            self.app.update_viewport(0.0)
            self.frame()

    def set_quality(self, **changes) -> None:
        from drag_cost.probe_lookdev_room import set_quality

        set_quality(self.window, self.size, self.query, self.app, **changes)

    def view(self, view: str) -> None:
        from drag_cost.probe_lookdev import set_view

        set_view(self.app, view)
        self.ticks(2)

    def open(self) -> str:
        from drag_cost.probe_lookdev_room import enter

        line = enter(self.window, self.size, self.query, self.app, "entry")[0]
        self.ticks(2)
        return line.strip()

    def close(self) -> None:
        self.app.close_lookdev()
        self.ticks(1)

    def surface(self, kind: str) -> bool:
        from drag_cost.probe_lookdev import set_surface

        return set_surface(self.app, kind)

    def state(self) -> str:
        app = self.app
        config = app.viewport.lookdev_config if app.lookdev.open else None
        if config is None:
            return "room closed" if not app.lookdev.open else f"{app.lookdev_activity}"
        on = [n for n, v in config.effects.as_dict().items() if v]
        return (f"{app.lookdev_activity}; {len(on)} effects, S9 {config.effects.soft_shadow}, map {config.shadow_size}, "
                f"cube {config.cube_samples}")


# -- E-1: the real loop -----------------------------------------------------------------------------------------------

def loop_row(room: Room, seconds: float, draw=None, step=None, hz: float = 0.0) -> dict:
    """`seconds` of ticks as `main.run` / `on_draw` do them (no HUD, no ImGui), after a pre-roll."""
    from pyglet import gl

    from viewport.gpu_timer import GpuTimer

    window, app, size = room.window, room.app, room.size
    timer = GpuTimer(ring=8)
    state = {"i": 0, "last": time.perf_counter()}

    def tick(measure: bool) -> float:
        now = time.perf_counter()
        dt, state["last"] = now - state["last"], now
        if step is not None:
            step(state["i"])
        app.update_viewport(dt)
        window.switch_to()
        gl.glViewport(0, 0, *size)
        gl.glClearColor(*CLEAR, 1.0)
        window.clear()
        app.viewport.sync()
        began = measure and timer.begin(state["i"])
        (draw or app.viewport.render)()
        if began:
            timer.end()
        work = time.perf_counter() - now
        window.flip()
        window.dispatch_events()
        state["i"] += 1
        if hz > 0:  # the app ticks on a 1/60 s clock (`main.run`): wait out the rest of the period, as pyglet does
            rest = now + 1.0 / hz - time.perf_counter()
            if rest > 0:
                time.sleep(rest)
        return work

    end = time.perf_counter() + PREROLL_SECONDS
    while time.perf_counter() < end:
        tick(False)
    timer.take()
    works, intervals = [], []
    start = previous = time.perf_counter()
    cpu0 = time.process_time()
    while time.perf_counter() - start < seconds:
        works.append(tick(True))
        now = time.perf_counter()
        intervals.append((now - previous) * 1e3)
        previous = now
    elapsed = time.perf_counter() - start
    cpu = time.process_time() - cpu0
    gl.glFinish()
    gpu = [m for _tag, m in timer.take()]
    timer.release()
    ticks = len(works)
    return {"tps": ticks / elapsed, "interval": intervals, "gpu": gpu, "measured": len(gpu), "ticks": ticks,
            "gpu_busy": (statistics.fmean(gpu) * ticks / (elapsed * 1e3)) if gpu else float("nan"),
            "work": sum(works) / elapsed, "cpu": cpu / elapsed}


def loop_line(label: str, view: str, r: dict, note: str) -> str:
    return (f"  E-1 {label:<24} {view:<6} ticks/s {r['tps']:5.1f}  interval p50 {pm.p50(r['interval']):6.1f} "
            f"p95 {pm.p95(r['interval']):6.1f} ms  GPU/frame {ms(r['gpu'])} ms ({r['measured']}/{r['ticks']})  "
            f"GPU busy {100 * r['gpu_busy']:5.1f} %  main work {100 * r['work']:5.1f} %  process CPU "
            f"{100 * r['cpu']:5.1f} %   ({note})")


def stored_draw(room: Room, stored, counts: dict):
    """The reassessment's §9.1 as a draw: composite the stored frame while the signature and the configuration are the
    ones it was taken under, else render the meshes and store them; the overlays draw either way."""
    app, viewport = room.app, room.app.viewport

    def draw():
        key = (viewport.lookdev_signature(room.size, app.lookdev.quality_key()), viewport.lookdev_config)
        if stored.valid and stored.key == key:
            stored.composite()
            counts["composited"] += 1
        else:
            if viewport._render_meshes() is None:
                return
            stored.store(key)
            counts["rendered"] += 1
        viewport._render_overlays()

    return draw


def e1(room: Room, args) -> None:
    from drag_cost.probe_lookdev_room import nudge
    from progressive_gl import StoredFrame

    window, seconds, hz = room.window, args.loop_seconds, args.loop_hz
    cap = f"at most {hz:g} ticks/s as the app" if hz > 0 else "uncapped"
    say(f"E-1 the real loop ({args.loop_surface}, {seconds:g} s per row after {PREROLL_SECONDS:g} s; {cap}; window "
        f"vsync {window.vsync}; no HUD / ImGui)")
    window.set_visible(True)
    try:
        room.close()
        if not room.surface(args.loop_surface):
            say(f"  could not set the surface {args.loop_surface} - E-1 skipped")
            return
        for view in args.views:
            room.view(view)
            guarded(f"E-1 modelling still {view}",
                    lambda: say(loop_line("modelling still", view, loop_row(room, seconds, hz=hz), "room closed")))
        say(f"  {room.open()}")
        room.set_quality(tier="hoch", refine=False)
        for view in args.views:
            room.view(view)

            def orbit():
                r = loop_row(room, seconds, hz=hz, step=lambda i: nudge(room.app))
                say(loop_line("lookdev orbit", view, r, room.state()))

            def still():
                r = loop_row(room, seconds, hz=hz)
                say(loop_line("lookdev still", view, r, room.state()))

            def maximal():
                room.set_quality(refine=True, idle_tier="maximal")
                try:
                    r = loop_row(room, seconds, hz=hz)
                    say(loop_line("lookdev still maximal", view, r, room.state()))
                finally:
                    room.set_quality(refine=False, idle_tier="hoch")

            def stored_row():
                stored = StoredFrame(room.size)
                counts = {"rendered": 0, "composited": 0}
                try:
                    r = loop_row(room, seconds, hz=hz, draw=stored_draw(room, stored, counts))
                    say(loop_line("lookdev still stored", view, r, f"{room.state()}; rendered {counts['rendered']}, "
                                                                 f"composited {counts['composited']}"))
                finally:
                    stored.release()

            for name, fn in (("orbit", orbit), ("still", still), ("still maximal", maximal),
                             ("still stored", stored_row)):
                guarded(f"E-1 lookdev {name} {view}", fn)
    finally:
        window.set_visible(False)


# -- S-2: the production refinement (AD-040 §15.3) --------------------------------------------------------------------

REFINE_CAP_SECONDS = 6.0  # Stage 3's 32 samples (key size > 0.45) at a 300 ms interval fit
STILL_SECONDS = 2.0


def refine_cycles(room: Room, seconds: float, hz: float) -> dict:
    """Cycles of a camera step and the ticks until Converged, then `STILL_SECONDS` still (see the module docstring).
    While refining the room's own timer is read (a probe query around the frame would make the room skip its own, and
    its scheduler would never be fed); only the still phase, which renders nothing, is timed by the probe."""
    from pyglet import gl

    from drag_cost.probe_lookdev_room import nudge
    from viewport import lookdev_quality as lq
    from viewport.gpu_timer import GpuTimer

    window, app, size = room.window, room.app, room.size
    viewport = app.viewport
    times: list[tuple] = []
    take = viewport.take_lookdev_gpu_times

    def taken() -> list:
        got = take()
        times.extend(got)
        return got

    viewport.take_lookdev_gpu_times = taken
    clock = {"last": time.perf_counter()}
    probe_timer = {"timer": None}

    def tick() -> tuple[float, str]:
        now = time.perf_counter()
        dt, clock["last"] = now - clock["last"], now
        app.update_viewport(dt)
        state = app.lookdev_activity
        window.switch_to()
        gl.glViewport(0, 0, *size)
        gl.glClearColor(*CLEAR, 1.0)
        window.clear()
        viewport.sync()
        timer = probe_timer["timer"]
        began = timer is not None and timer.begin(state)
        viewport.render()
        if began:
            timer.end()
        window.flip()
        window.dispatch_events()
        if hz > 0:
            rest = now + 1.0 / hz - time.perf_counter()
            if rest > 0:
                time.sleep(rest)
        return now, state

    out = {"converge": [], "samples": [], "intervals": [], "unconverged": 0, "refine_wall": 0.0}
    try:
        for _ in range(int(PREROLL_SECONDS * max(hz, 30.0))):
            tick()
        times.clear()
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            nudge(app)
            start, _state = tick()
            previous, done = start, False
            while time.perf_counter() - start < REFINE_CAP_SECONDS:
                now, state = tick()
                if state == lq.REFINE:
                    out["intervals"].append((now - previous) * 1e3)
                previous = now
                if state == lq.CONVERGED:
                    out["converge"].append((now - start) * 1e3)
                    out["samples"].append(viewport.lookdev_samples() or 0)
                    done = True
                    break
            out["unconverged"] += 0 if done else 1
            out["refine_wall"] += previous - start
        for _ in range(3):  # the last results arrive 1-2 frames late
            tick()
        samples = [m for tag, m in times if isinstance(tag, tuple) and tag[0] in (lq.REFINE, lq.CONVERGED)]
        out["sample_ms"] = samples
        out["gpu_refine"] = sum(samples) / (out["refine_wall"] * 1e3) if out["refine_wall"] else float("nan")
        probe_timer["timer"] = GpuTimer(ring=8)
        still_start = time.perf_counter()
        while time.perf_counter() - still_start < STILL_SECONDS:
            tick()
        still_wall = time.perf_counter() - still_start
        gl.glFinish()
        out["gpu_still"] = sum(m for tag, m in probe_timer["timer"].take() if tag == lq.CONVERGED) / (still_wall * 1e3)
    finally:
        viewport.take_lookdev_gpu_times = take
        if probe_timer["timer"] is not None:
            probe_timer["timer"].release()
    return out


def s2(room: Room, args) -> None:
    window, seconds, hz = room.window, args.loop_seconds, args.loop_hz
    say(f"S-2 the production refinement (AD-040 §15.3; {args.loop_surface}; {seconds:g} s of cycles per row, at most "
        f"{hz:g} ticks/s; window vsync {window.vsync})")
    window.set_visible(True)
    try:
        if room.app.lookdev.open:
            room.close()
        if not room.surface(args.loop_surface):
            say(f"  could not set the surface {args.loop_surface} - S-2 skipped")
            return
        say(f"  {room.open()}")
        for idle_tier in ("hoch", "maximal"):
            room.set_quality(tier="hoch", refine=True, idle_tier=idle_tier)
            for view in args.views:
                room.view(view)

                def row():
                    r = refine_cycles(room, seconds, hz)
                    say(f"  S-2 refine {idle_tier:<8} {view:<6} cycles {len(r['converge'])} (not converged "
                        f"{r['unconverged']})  to Converged p50 {ms(r['converge'])} ms  samples "
                        f"{pm.p50(r['samples']):.0f}  sample GPU p50 {ms(r['sample_ms'])} ms  tick while refining "
                        f"p50 {pm.p50(r['intervals']):5.1f} max {max(r['intervals'], default=float('nan')):6.1f} ms  "
                        f"samples' GPU share {100 * r['gpu_refine']:5.1f} %  converged GPU busy {100 * r['gpu_still']:4.1f} %  "
                        f"({room.state()}; {room.app.lookdev_quality_status()})")

                guarded(f"S-2 {idle_tier} {view}", row)
        occlusion_rows(room, args)
        room.set_quality(refine=False, idle_tier="hoch")
    finally:
        window.set_visible(False)


def occlusion_rows(room: Room, args) -> None:
    """AD-040 §15.17: Maximal under the Dramatic preset (fill and rim lit) without and with the samples' fill / rim
    occlusion (the dev switch `LookdevPass.occlusion`): the sample's GPU time with and without the atlas's depth pass
    and the extra lookups. The saved studio is restored afterwards."""
    seconds, hz = args.loop_seconds, args.loop_hz
    app = room.app
    saved = app.lookdev.studio
    passes = app.viewport.lookdev_pass
    room.set_quality(tier="hoch", refine=True, idle_tier="maximal")
    app.set_lookdev_studio_preset("Dramatic")
    try:
        for view in args.views:
            room.view(view)
            for occlusion in (False, True):
                passes.occlusion = occlusion
                if passes.accum is not None:
                    passes.accum.key = None  # the mean's key does not hold the dev switch
                maps = passes.occ_maps
                before = maps.renders if maps is not None else 0
                label = "mit" if occlusion else "ohne"

                def row():
                    r = refine_cycles(room, seconds, hz)
                    after = passes.occ_maps.renders if passes.occ_maps is not None else 0
                    say(f"  S-2 occlusion Dramatic {label:<4} {view:<6} cycles {len(r['converge'])} (not converged "
                        f"{r['unconverged']})  to Converged p50 {ms(r['converge'])} ms  samples "
                        f"{pm.p50(r['samples']):.0f}  sample GPU p50 {ms(r['sample_ms'])} ms  tick while refining "
                        f"p50 {pm.p50(r['intervals']):5.1f} max {max(r['intervals'], default=float('nan')):6.1f} ms  "
                        f"atlas renders {after - before}  ({room.state()}; {app.lookdev_quality_status()})")

                guarded(f"S-2 occlusion {label} {view}", row)
    finally:
        passes.occlusion = True
        app.lookdev.set_studio_state(saved)


# -- E-2: copy and composite ------------------------------------------------------------------------------------------

def check_stored(room: Room, stored) -> str:
    """Render the frame, store it, clear to red / depth 0.25, composite: what differs from the frame."""
    from pyglet import gl

    import progressive_gl as pg

    room.app.update_viewport(0.0)
    room.window.switch_to()
    gl.glViewport(0, 0, *room.size)
    gl.glClearColor(*CLEAR, 1.0)
    gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
    room.app.viewport._render_meshes()
    gl.glFinish()
    colour, depth = pg.read_rgba8(room.size), pg.read_depth(room.size)
    stored.store()
    gl.glClearColor(1.0, 0.0, 0.0, 1.0)
    gl.glClearDepth(0.25)
    gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
    gl.glClearDepth(1.0)
    gl.glClearColor(*CLEAR, 1.0)
    stored.composite()
    gl.glFinish()
    got, got_depth = pg.read_rgba8(room.size), pg.read_depth(room.size)
    error = gl_error()
    diff = abs(got.astype(int) - colour.astype(int))
    depth_units = abs(got_depth - depth).max() / 2.0 ** -24
    covered = float((depth < 1.0).mean())
    return (f"colour max diff {int(diff.max())}/255 ({int((diff.max(axis=2) > 0).sum())} px), depth max diff "
            f"{depth_units:.1f} x 2^-24 ({100 * covered:.0f} % of the frame covered), GL error 0x{error:04X}")


def check_wire(room: Room) -> str:
    """L-2 end to end: the room with its wire overlay drawn normally, against the stored path (meshes, store, clear,
    composite colour + depth, then the same overlays) - the wire is depth-tested against the written-back depth."""
    from pyglet import gl

    import progressive_gl as pg

    app = room.app
    was = app.display.wireframe_overlay
    app.set_lookdev_wire(True)
    stored = pg.StoredFrame(room.size)
    try:
        room.ticks(2)

        def clear():
            room.window.switch_to()
            gl.glViewport(0, 0, *room.size)
            gl.glClearColor(*CLEAR, 1.0)
            gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)

        app.update_viewport(0.0)
        clear()
        app.viewport.render()
        gl.glFinish()
        normal = pg.read_rgba8(room.size)
        clear()
        app.viewport._render_meshes()
        meshes = pg.read_rgba8(room.size)
        stored.store()
        clear()
        stored.composite()
        app.viewport._render_overlays()
        gl.glFinish()
        got = pg.read_rgba8(room.size)
        diff = abs(got.astype(int) - normal.astype(int)).max(axis=2)
        wire = int((abs(normal.astype(int) - meshes.astype(int)).max(axis=2) > 0).sum())
        return (f"wire drawn on {wire} px; stored path vs normal: max diff {int(diff.max())}/255 on "
                f"{int((diff > 0).sum())} px, GL error 0x{gl_error():04X}")
    finally:
        stored.release()
        app.set_lookdev_wire(was)
        room.ticks(1)


def e2(room: Room, label: str, draws: int) -> None:
    from pyglet import gl

    from progressive_gl import StoredFrame, timed

    copytex, blit = StoredFrame(room.size, "copytex"), StoredFrame(room.size, "blit")
    t = {k: [] for k in ("frame_g", "frame_w", "colour_g", "colour_w", "dcopy_g", "dcopy_w", "dblit_g", "dblit_w",
                         "comp_g", "comp_w")}
    errors = {"copytex": 0, "blit": 0}
    try:
        for i in range(WARMUP + draws):
            room.app.update_viewport(0.0)
            row = {}
            row["frame"] = room.frame(room.app.viewport._render_meshes)
            row["colour"] = timed(room.query, copytex.store_colour)
            row["dcopy"] = timed(room.query, copytex.store_depth)
            errors["copytex"] += bool(gl_error())
            row["dblit"] = timed(room.query, blit.store_depth)
            errors["blit"] += bool(gl_error())
            gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
            row["comp"] = timed(room.query, copytex.composite)
            if i >= WARMUP:
                for k, (g, w) in row.items():
                    t[k + "_g"].append(g)
                    t[k + "_w"].append(w)
        copy_ok = pm.p50(t["colour_g"]) <= pm.COPY_MAX_MS and pm.p50(t["dcopy_g"]) <= pm.COPY_MAX_MS
        comp_ok = pm.p50(t["comp_g"]) <= pm.COMPOSITE_MAX_MS
        say(f"  E-2 {label} frame (meshes, today's still tick)  GPU {ms(t['frame_g'])} ms   wall {ms(t['frame_w'])} ms")
        say(f"  E-2 {label} copy colour                        GPU {ms(t['colour_g'])} ms   wall {ms(t['colour_w'])} ms")
        say(f"  E-2 {label} copy depth (copytex)               GPU {ms(t['dcopy_g'])} ms   wall {ms(t['dcopy_w'])} ms"
            f"   GL errors in {errors['copytex']} frames   [{pm.verdict(copy_ok)} copy <= {pm.COPY_MAX_MS:g} ms]")
        say(f"  E-2 {label} copy depth (blit)                  GPU {ms(t['dblit_g'])} ms   wall {ms(t['dblit_w'])} ms"
            f"   GL errors in {errors['blit']} frames")
        say(f"  E-2 {label} composite colour + depth           GPU {ms(t['comp_g'])} ms   wall {ms(t['comp_w'])} ms"
            f"   [{pm.verdict(comp_ok)} <= {pm.COMPOSITE_MAX_MS:g} ms]")
        saved_g = pm.p50(t["frame_g"]) - pm.p50(t["comp_g"])
        saved_w = pm.p50(t["frame_w"]) - pm.p50(t["comp_w"])
        say(f"  E-2 {label} a still tick, frame -> composite: GPU -{saved_g:.2f} ms "
            f"({100 * saved_g / max(pm.p50(t['frame_g']), 1e-9):.0f} %), wall -{saved_w:.2f} ms")
        say(f"  E-2 {label} check copytex: {check_stored(room, copytex)}")
        say(f"  E-2 {label} check blit:    {check_stored(room, blit)}")
        say(f"  E-2 {label} check wire:    {check_wire(room)}")
    finally:
        copytex.release()
        blit.release()


# -- E-3: accumulator stability ---------------------------------------------------------------------------------------

def synthetic(size, which: int):
    """A deterministic RGBA8 frame (h, w, 4): gradients, a checker and noise; `which` 1 is the inverse."""
    import numpy as np

    w, h = size
    y, x = np.mgrid[0:h, 0:w].astype(np.float64)
    base = np.stack([x / max(w - 1, 1), y / max(h - 1, 1), ((x // 8 + y // 8) % 2) * 0.8 + 0.1], axis=-1)
    if which:
        base = 1.0 - base
    noise = np.random.default_rng(40 + which).integers(-12, 13, (h, w, 3))
    img = np.empty((h, w, 4), np.uint8)
    img[..., :3] = np.clip(np.round(base * 255.0) + noise, 0, 255)
    img[..., 3] = 255
    return img


def e3(room: Room, frames: int, sizes, row_seconds: float = 60.0) -> None:
    import numpy as np

    import progressive_gl as pg
    from drag_cost.probe_lookdev import vram_free

    window = room.window
    vsync = window.vsync
    window.set_vsync(False)
    say(f"E-3 accumulator stability: {frames} frames of add -> composite -> flip per row (at most {row_seconds:g} s "
        f"per row), a new mean every {E3_SAMPLES} frames, offscreen")
    try:
        for size in sizes:
            images = [synthetic(size, 0), synthetic(size, 1)]
            textures = [pg.upload_rgba8(img) for img in images]
            target_tex, target_fbo, ok = pg.colour_target(size)
            if not ok:
                say(f"  E-3 {size[0]}x{size[1]}: the RGBA8 display target is incomplete - skipped")
                continue
            combos = [(f, m, "post") for f in pg.Accumulator.FORMATS for m in pg.Accumulator.MODES]
            combos += [("rgba16f", m, "inv") for m in pg.Accumulator.MODES]  # values above 1: float only
            for fmt, mode, averaging in combos:
                    label = f"E-3 {fmt:<7} {mode:<8} {averaging:<4} {size[0]}x{size[1]}"

                    def row():
                        before = vram_free()
                        acc = pg.Accumulator(size, fmt, mode, averaging)
                        try:
                            if not acc.complete:
                                say(f"  {label}: FBO incomplete   [NO-GO]")
                                return
                            errors, first, adds, shows = 0, None, [], []
                            started, done = time.perf_counter(), 0
                            for f in range(frames):
                                if time.perf_counter() - started > row_seconds:
                                    break
                                if f % E3_SAMPLES == 0:
                                    acc.reset()
                                adds.append(pg.timed(room.query, lambda: acc.add(textures[f % 2]))[0])
                                shows.append(pg.timed(room.query, lambda: acc.composite(target_fbo=target_fbo))[0])
                                window.flip()
                                code = gl_error()
                                if code:
                                    errors += 1
                                    first = first or (f, code)
                                done = f + 1
                            slow = done < frames
                            k = (done - 1) % E3_SAMPLES + 1
                            linear = [pm.srgb_decode(images[j % 2][..., :3] / 255.0) for j in range(k)]
                            if averaging == "inv":
                                linear = [pm.untone(x) for x in linear]
                            expected = pm.running_mean(linear)
                            lin_err = float(np.abs(acc.read() - expected).max() / max(1.0, float(expected.max())))
                            shown = pg.read_rgba8(size, target_fbo)[..., :3].astype(int)
                            want = pm.tone(expected) if averaging == "inv" else expected
                            disp = int(np.abs(shown - pm.to8(pm.srgb_encode(want)).astype(int)).max())
                            ok_row = errors == 0 and disp <= 1 and not slow
                            where = f", first at frame {first[0]} (0x{first[1]:04X})" if first else ""
                            cut = (f" - STOPPED after {time.perf_counter() - started:.0f} s (budget {row_seconds:g} s): "
                                   f"too slow" if slow else "")
                            say(f"  {label}: GL errors in {errors} of {done} frames{cut}{where}; mean of {k}: linear max "
                                f"rel err {lin_err:.2e}, display max diff {disp}/255; add GPU {ms(adds)} ms, composite "
                                f"GPU {ms(shows)} ms; {before} -> {vram_free()}   [{pm.verdict(ok_row)}]")
                        finally:
                            acc.release()

                    guarded(label, row)
            pg.delete_target(target_tex, target_fbo)
            pg._delete(textures)
    finally:
        window.set_vsync(vsync)


# -- E-4: one refinement sample ----------------------------------------------------------------------------------------

def e4(room: Room, label: str, draws: int, fmt: str) -> None:
    from pyglet import gl

    import progressive_gl as pg

    app = room.app
    room.set_quality(tier="mittel", refine=False)
    stamps = pg.Stamps()
    cam, key = pg.CameraJitter(app), pg.KeyJitter(app, stamps)
    acc = pg.Accumulator(room.size, fmt, "blend")
    if not acc.complete:
        acc.release()
        fmt = "rgba16f" if fmt == "rgba16" else "rgba16"
        acc = pg.Accumulator(room.size, fmt, "blend")
    stored = pg.StoredFrame(room.size)
    offsets = pm.halton_offsets(E4_SAMPLES)
    passes = app.viewport.lookdev_pass
    room_map = passes.shadow
    dirs = None

    light = app.lookdev.studio.key
    base = (light.azimuth, light.elevation, light.size, light.intensity)

    def whole_key_angles() -> list[tuple[float, float]]:
        """The cap's directions as the key's azimuth / elevation (studio frame, as `compare.render_reference`)."""
        import math

        import area_math as am

        s = float(am.size_to_sin(KEY_SIZE))
        l0 = am.direction(base[0], base[1])
        right, up = am.frame_for(l0)
        out = []
        for d in am.cap_directions(s, E4_SAMPLES):
            w = d[0] * right + d[1] * up + d[2] * l0
            out.append((math.degrees(math.atan2(w[0], w[2])), math.degrees(math.asin(max(-1.0, min(1.0, w[1]))))))
        return out

    angles = whole_key_angles()

    def sample(i: int, mode: str) -> dict:
        cam.set(offsets[i % E4_SAMPLES])
        if mode == "key":
            key.direction = dirs[i % E4_SAMPLES]
        elif mode == "whole":  # the whole key moves (size 0): its map follows through the dedicated instance
            az, el = angles[i % E4_SAMPLES]
            app.set_lookdev_light("key", azimuth=az, elevation=el, size=0.0)
        app.update_viewport(0.0)
        room.window.switch_to()
        gl.glViewport(0, 0, *room.size)
        gl.glClearColor(*CLEAR, 1.0)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        gl.glFinish()
        start = time.perf_counter()
        stamps.mark("f0")
        app.viewport._render_meshes()
        stamps.mark("f1")
        acc.copy_frame()
        acc.add()
        acc.composite(depth_texture=stored.depth)
        stamps.mark("f2")
        gl.glFinish()
        wall = (time.perf_counter() - start) * 1e3
        m = stamps.take()
        return {"render": pg.Stamps.ms(m, "f0", "f1"), "over": pg.Stamps.ms(m, "f1", "f2"),
                "map": pg.Stamps.ms(m, "map0", "map1"), "wall": wall}

    def run(mode: str) -> dict:
        acc.reset()
        out = {"render": [], "over": [], "map": [], "wall": []}
        for i in range(WARMUP + draws):
            r = sample(i, mode)
            if i >= WARMUP:
                for k, v in r.items():
                    if v is not None:
                        out[k].append(v)
        return out

    try:
        cam.install()
        room.ticks(2)
        room.frame(app.viewport._render_meshes)  # sample 0: unjittered, its depth is the overlays'
        stored.store()
        cam_rows = run("cam")
        before = room_map.renders if room_map is not None else None
        key.install()
        dirs = pm.world_cap_directions(key.central(), KEY_SIZE, E4_SAMPLES)
        key_rows = run("key")
        during = (room_map.renders - before) if room_map is not None else None
        key.direction = None
        try:
            whole_rows = run("whole")
        finally:
            app.set_lookdev_light("key", azimuth=base[0], elevation=base[1], size=base[2], intensity=base[3])
        key.uninstall()
        cam.set((0.0, 0.0))
        room.ticks(1)
        after = (room_map.renders - before - during) if room_map is not None else None

        def line(name, r, extra=""):
            ok = pm.p50(r["wall"]) <= pm.SAMPLE_WALL_MAX_MS
            return (f"  E-4 {label} {name:<12} render GPU {ms(r['render'])} ms (max {max(r['render']):6.2f})  "
                    f"copy+add+composite GPU {ms(r['over'])} ms  wall {ms(r['wall'])} ms (max {max(r['wall']):6.1f})"
                    f"{extra}   [{pm.verdict(ok)} wall <= {pm.SAMPLE_WALL_MAX_MS:g} ms]")

        say(line("sample cam", cam_rows) + f"  ({fmt}, {room.state()})")
        jittered = key_rows["map"]
        say(line("sample key", key_rows, f"  depth pass GPU {ms(jittered)} ms ({len(jittered)} of {draws} "
                                         f"samples rendered the jittered map)"))
        if key_rows["map"]:
            grow = pm.p50(key_rows["render"]) - pm.p50(cam_rows["render"])
            bubble = pm.bubble_ms(pm.p50(key_rows["render"]), pm.p50(cam_rows["render"]), pm.p50(key_rows["map"]))
            say(f"  E-4 {label} R-4: the key frame grows {grow:+.2f} ms GPU, its depth pass {pm.p50(key_rows['map']):.2f} "
                f"ms -> bubble {bubble:+.2f} ms")
        say(line("sample whole", whole_rows, f"  depth pass GPU {ms(whole_rows['map'])} ms (the key's direction and "
                                             f"size 0 per sample, through the light setter)"))
        say(f"  E-4 {label} L-8: the room's own map rendered {during} times during the key samples, {after} when the "
            f"room drew again")
    finally:
        key.uninstall()
        cam.uninstall()
        acc.release()
        stored.release()
        stamps.release()
        room.set_quality(tier="hoch", refine=False)


# -- the run ----------------------------------------------------------------------------------------------------------

def main(argv=None) -> int:
    from pyglet import gl

    from drag_cost._paths import source_state
    from drag_cost.probe_drag_gl import machine_info
    from drag_cost.probe_lookdev import SCENE, triangles, vram_free
    from viewport.lookdev_optics import LookdevEffects

    args = parse_args(argv)
    room = Room(args.size)
    app = room.app
    say(f"LookDev progressive Stage-0 probe (reassessment 2026-12-01 §10.1), {room.size[0]}x{room.size[1]}, rows "
        f"{','.join(args.rows)}, {args.draws} rounds after {WARMUP}{' (quick: no valid times)' if args.quick else ''}")
    for line in machine_info(gl.gl_info.get_version_string(), gl.gl_info.get_renderer()):
        say(line)
    say(f"Source: {source_state()}")
    say(f"Scene: {SCENE.name}, edit object {app.scene.edit_object.name!r}; {vram_free()}")
    for name in LookdevEffects.names():  # every built effect allowed; the tier decides what is drawn
        app.set_lookdev_effect(name, True)
    # the entry compiles Hoch, Mittel and Maximal (the union of AD-040 §5), so no row waits for a compile
    app.set_lookdev_quality(tier="auto", refine=True, idle_tier="maximal")
    say()
    if "e1" in args.rows:
        guarded("E-1", lambda: e1(room, args))
        say()
    if "s2" in args.rows:
        guarded("S-2", lambda: s2(room, args))
        say()
    rows = [r for r in ("e2", "e4") if r in args.rows]
    if rows:
        for surface in args.surfaces:
            if app.lookdev.open:
                room.close()
            if not room.surface(surface):
                say(f"[{surface}] could not set the surface - skipped")
                continue
            say(f"[{surface}] the head draws {triangles(app.viewport.surface_render_mesh or app.viewport.render_mesh)} "
                f"triangles; {room.open()}")
            room.set_quality(tier="hoch", refine=False)
            for view in args.views:
                room.view(view)
                label = f"{surface:<5} {view:<6}"
                if "e2" in rows:
                    guarded(f"E-2 {label}", lambda: e2(room, label, args.draws))
                if "e4" in rows:
                    guarded(f"E-4 {label}", lambda: e4(room, label, args.draws, args.e4_format))
            say()
    if "e3" in args.rows:
        guarded("E-3", lambda: e3(room, args.e3_frames, args.e3_sizes, args.e3_row_seconds))
        say()
    if app.lookdev.open:
        app.close_lookdev()
    say(f"glGetError at the end: 0x{gl_error():04X}; {vram_free()}")
    room.window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
