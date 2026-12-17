"""AD-049 reference-PC probe: what the LTC highlight and the filtered cube prefilter cost in the real app.

Usage (repo root; opens a hidden pyglet window for a few minutes):
    python experiments/lookdev_area_spec/probe_reference_pc.py                # 1024x768, 30 rounds, subd1
    python experiments/lookdev_area_spec/probe_reference_pc.py --draws 3      # container: a function check

Set the NVIDIA driver to "prefer maximum performance" first (REFERENCE_HARDWARE §2). The scene is the room probe's
(`scenes/Gollum_Head_05.mirai.json`, `drag_cost/probe_lookdev.py`), every LookDev effect the room has on.

Per highlight path - `ltc` (AD-049, the default) and `point` (the dev switch `LookdevPass.area_spec = False`, what
`MIRAI_LD_POINT_SPEC=1` selects: the widened lobe, Stage-3 samples with `KEY_SPEC_SET`):
- `interactive hoch framed / close`  tier Hoch, refinement off, `Viewport.render()` timed with GL_TIME_ELAPSED after 5
  unmeasured rounds, a small camera step before each (the room stays Interactive and redraws) - the working frame
  (gate: 60 Hz framed, i.e. GPU p50 <= 16.7 ms, as before);
- `fertig <idle> key <size>`  refinement on, idle tier Hoch and Maximal, the key as saved and at size 1: the wall time
  from the first refine tick to the room's „Fertig“ (every tick drawn and finished as in the app; dt 0.1 s per tick, so
  the room's own seconds are simulated - the wall ms are the measure), the frames and the room's status line.
Then the cube's build (`EnvCube.last_ms`: prefilter + read-back + upload) for each studio preset, 64 and 256 samples -
the filtered importance sampling (AD-049 E5) reads `ld_studio` with a lobe per sample (`pow` per sample, the same
sample count).

Plain ASCII output; prints the commit and the working-tree state. Changes nothing in `src/` or the scene file.
"""

from __future__ import annotations

import argparse
import ctypes
import sys
import time
from pathlib import Path

_EXPERIMENTS_DIR = Path(__file__).resolve().parent.parent
if str(_EXPERIMENTS_DIR) not in sys.path:
    sys.path.insert(0, str(_EXPERIMENTS_DIR))

from drag_cost._paths import ensure_paths  # noqa: E402

ensure_paths()

from drag_cost.probe_lookdev_room import (enter, frame, nudge, rounds, row, set_quality,  # noqa: E402
                                          settle)

PATHS = ("ltc", "point")


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--size", type=int, nargs=2, default=(1024, 768), metavar=("W", "H"))
    parser.add_argument("--draws", type=int, default=30)
    parser.add_argument("--surface", default="subd1", choices=("cage", "subd1"))
    parser.add_argument("--paths", default=",".join(PATHS), help="ltc,point")
    parser.add_argument("--no-cube", action="store_true", help="skip the cube build rows")
    args = parser.parse_args(argv)
    args.paths = tuple(p for p in args.paths.split(",") if p)
    if not set(args.paths) <= set(PATHS) or args.draws < 1:
        parser.error("--paths from ltc,point; --draws >= 1")
    return args


def use_path(window, size, query, app, path: str) -> None:
    """The highlight path for the following rows; the programs it needs compile in unmeasured frames."""
    viewport = app.viewport
    viewport.lookdev_pass.area_spec = path == "ltc"
    viewport._key_sample_cache = None
    if viewport.lookdev_prepare_needed():
        viewport.prepare_lookdev()
    for _ in range(3):
        app.update_viewport(0.0)
        frame(window, size, query, app)


def to_fertig(window, size, query, app, limit: int = 400) -> tuple[float, int, str]:
    """From a camera nudge to „Fertig“: (wall ms from the first refine tick, frames, the room's status line)."""
    nudge(app)
    app.update_viewport(0.0)
    frame(window, size, query, app)
    settle(window, size, query, app, "refine")
    start, frames = time.perf_counter(), 0
    while frames < limit:
        app.update_viewport(0.1)
        frame(window, size, query, app)
        frames += 1
        if app.lookdev_activity == "converged":
            break
    return (time.perf_counter() - start) * 1e3, frames, app.lookdev_quality_status()


def main(argv=None) -> int:
    from pyglet import gl

    from drag_cost._paths import source_state
    from drag_cost.probe_drag_gl import machine_info
    from drag_cost.probe_lookdev import SCENE, build_app, set_surface, set_view
    from mirai.lookdev_presets import PRESET_NAMES, preset

    args = parse_args(argv)
    window, app = build_app(tuple(args.size))
    size = window.get_framebuffer_size()
    print(f"AD-049 probe (LTC highlight + filtered cube prefilter), {size[0]}x{size[1]}, {args.draws} rounds")
    for line in machine_info(gl.gl_info.get_version_string(), gl.gl_info.get_renderer()):
        print(line)
    print(f"Source: {source_state()}")
    print(f"Scene: {SCENE.name}, surface {args.surface}")
    query = gl.GLuint()
    gl.glGenQueries(1, ctypes.byref(query))
    if not set_surface(app, args.surface):
        print(f"could not set the surface {args.surface}")
        return 1
    set_view(app, "framed")
    app.set_lookdev_quality(tier="hoch", refine=True, idle_tier="maximal")
    for line in enter(window, size, query, app, "entry"):
        print(line)
    key = app.viewport.lookdev_state.key
    print(f"Key as saved: size {key.size}, effects {', '.join(n for n, v in app.viewport.lookdev_state.effects.as_dict().items() if v)}")
    for path in args.paths:
        print()
        print(f"[{path}]")
        use_path(window, size, query, app, path)
        set_quality(window, size, query, app, tier="hoch", refine=False)
        for view in ("framed", "close"):
            set_view(app, view)
            # a camera step before each frame: the room stays Interactive and redraws (a quiet room shows its stored frame)
            gpu, wall = rounds(window, size, query, app, args.draws, step=lambda i: nudge(app))
            print(row(f"interactive hoch {view}", gpu, wall) + f"   ({app.lookdev_activity})")
        set_view(app, "framed")
        for key_size in (key.size, 1.0):
            app.set_lookdev_light("key", size=key_size)
            for idle in ("hoch", "maximal"):
                set_quality(window, size, query, app, tier="hoch", refine=True, idle_tier=idle)
                use_path(window, size, query, app, path)
                ms, frames, status = to_fertig(window, size, query, app)
                print(f"  fertig {idle:<7} key {key_size:4.2f}   wall {ms:8.0f} ms in {frames:3d} frames   ({status})")
        app.set_lookdev_light("key", size=key.size)
    if not args.no_cube:
        print()
        print("[cube build, filtered importance sampling]")
        set_quality(window, size, query, app, tier="hoch", refine=True, idle_tier="maximal")
        passes = app.viewport.lookdev_pass
        for name in PRESET_NAMES:
            for samples in (64, 256):
                cube = passes.env_cube(None if samples == 64 else samples)
                cube.update(preset(name).studio)
                print(f"  {name:<20} {samples:3d} samples   {cube.last_ms:7.1f} ms wall")
    app.close_lookdev()
    print()
    print(f"glGetError at the end: 0x{gl.glGetError():04X}")
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
