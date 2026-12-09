"""Likeness camera probe (AD-042 M1 §10.4, M2 §18.8, 2026-11-27; M4a §19.9, M5a §20.8, M5b §21.10, 2026-12-09): what
the camera view, the gate and a photo cost in the app frame - behind the model, in front of it, wiped, rotated - the
outline over it, the photo marks, and the model points with their residual arrows.

Usage (from the repo root; opens a hidden pyglet window):
    python experiments/drag_cost/probe_likeness.py                     # 1024x768, 30 rounds
    python experiments/drag_cost/probe_likeness.py --draws 5           # container: a function check
    python experiments/drag_cost/probe_likeness.py --photo C:/fotos/anna.jpg   # also time a real JPEG (pyglet / WIC)

Set the NVIDIA driver to "prefer maximum performance" first (as for `probe_lookdev.py`). The scene is
`scenes/Gollum_Head_05.mirai.json` as saved, framed at the ¾ angle (`probe_lookdev.set_view("framed")`).

Rows, `Viewport.render()` exactly as `main.py` calls it (overlays included), GL_TIME_ELAPSED after 5 unmeasured rounds:
- `free`                      the Worklight frame, no camera view (today's floor);
- `camera view`               looking through a camera „Neu aus Ansicht“: gate and passepartout, no photo;
- `camera view + outline`     the same with the outline (M4a): outer, `+ outline inner`, `+ outline mask`; each also
                              against `camera view` (target <= +0.5 ms);
- `photo 4096 behind`         a generated 4096 x 3072 photo behind the model, Worklight;
- `photo 4096 front`          the same photo over the model at opacity 0.5 (M2, „Vor“);
- `photo 4096 wipe`           the wipe at the middle (M2, „Wischen“);
- `photo 4096 front, turned`  „Vor“ with the photo turned 5° and shifted (M2 fit: other corners, the same draw);
- `photo + 22 marks`          the photo behind with every suggested name placed, names shown (M5a): the frame plus
                              `main.draw_likeness_marks`, against `photo 4096 behind` (target <= +0.5 ms GPU and
                              <= +1 ms CPU);
- `  + one mark dragged`      the same while one mark moves every frame (its shapes rebuilt each frame; CPU counts);
- `photo + marks + 22 points` (M5b) every name also as a model point on the head (picked on a grid over the window,
                              as a click places it), arrows on: against `photo + 22 marks` (target <= +0.5 ms GPU and
                              <= +1 ms CPU);
- `  stroke, no points` /     the corner vertices of those points move every frame (a stand-in for a sculpt stroke:
  `  + points follow a stroke` the frame re-uploads them), first without, then with the points: the second against the
                              first is what the points add to a stroke (target <= +1 ms CPU);
- `points tick` / `re-snap`   wall ms of the per-tick check of 22 points (`model_points_step`) and of one re-snap on the
                              head (the surface index build + one nearest-point query; target <= 500 ms);
- `lookdev photo 4096 behind` the same in LookDev (Portrait);
- `lookdev photo + outline`   the LookDev photo row with the outline, against it;
- `free after`                left again, LookDev closed: must equal `free`;
- `photo load`                wall ms of read + cap + upload for a generated 6000 x 4000 PNG (`encode_png`), and for
                              `--photo PATH` (a JPEG: the pyglet decode).

Targets (`PROVISIONAL`, AD-042 §10.4): each camera-view row <= its free row + 0.5 ms GPU; `free after` = `free`;
`photo load` of a 24 MP JPEG <= 3 s. In the container this is a function check only; the reference PC decides.

Plain ASCII output; prints the commit and the working-tree state. Changes nothing in `src/`; the generated photos go to
a temporary folder (nothing is written to `scenes/` or the repository).
"""

from __future__ import annotations

import argparse
import ctypes
import statistics
import sys
import tempfile
import time
from pathlib import Path

_EXPERIMENTS_DIR = Path(__file__).resolve().parent.parent
if str(_EXPERIMENTS_DIR) not in sys.path:
    sys.path.insert(0, str(_EXPERIMENTS_DIR))

from drag_cost._paths import ensure_paths  # noqa: E402

ensure_paths()

WARMUP_ROUNDS = 5
DEFAULT_DRAWS = 30
FRAME_BUDGET_MS = 1000.0 / 30.0
TARGET_MS = 0.5
MARKS_CPU_MS = 1.0  # AD-042 §20.8: the marks are Python-side shapes and labels, so their CPU counts too
RESNAP_MS = 500.0  # AD-042 §21.10: one re-snap after a delete (a one-off, not per frame)
PHOTO_SIZE = (4096, 3072)
LOAD_SIZE = (6000, 4000)


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--size", type=int, nargs=2, default=(1024, 768), metavar=("W", "H"))
    parser.add_argument("--draws", type=int, default=DEFAULT_DRAWS)
    parser.add_argument("--photo", type=Path, default=None, help="a photo of your own to time the decode (JPEG)")
    args = parser.parse_args(argv)
    if args.draws < 1:
        parser.error("--draws >= 1")
    if args.photo is not None and not args.photo.is_file():
        parser.error(f"--photo: no file {args.photo}")
    return args


def test_photo(size: tuple[int, int]):
    """A deterministic RGBA photo (a gradient with a grid) of `size` (w, h)."""
    import numpy as np

    w, h = size
    y, x = np.mgrid[0:h, 0:w]
    out = np.empty((h, w, 4), np.uint8)
    out[..., 0] = (x * 255 // max(w - 1, 1)).astype(np.uint8)
    out[..., 1] = (y * 255 // max(h - 1, 1)).astype(np.uint8)
    out[..., 2] = np.where(((x // 64) + (y // 64)) % 2 == 0, 200, 60).astype(np.uint8)
    out[..., 3] = 255
    return out


def rounds(window, size, query, app, draws: int, draw=None, step=None) -> tuple[list[float], list[float]]:
    from drag_cost.probe_lookdev import timed_frame

    gpu, wall = [], []
    for i in range(WARMUP_ROUNDS + draws):
        if step is not None:
            step(i)
        app.update_viewport(0.0)
        g, w = timed_frame(window, size, query, draw or app.viewport.render)
        if i >= WARMUP_ROUNDS:
            gpu.append(g)
            wall.append(w)
    return gpu, wall


def row(name: str, gpu, wall, floor: float | None = None) -> str:
    p50 = statistics.median(gpu)
    text = (f"  {name:<27} GPU p50 {p50:7.2f} ms (min {min(gpu):6.2f}, max {max(gpu):6.2f})  "
            f"{100.0 * p50 / FRAME_BUDGET_MS:5.1f} % of 33.3 ms   CPU p50 {statistics.median(wall):7.2f} ms")
    if floor is not None:
        delta = p50 - floor
        text += f"   vs free {delta:+6.2f} ms {'ok' if delta <= TARGET_MS else 'OVER'}"
    return text


def vs_view(gpu, floor: float, name: str = "view") -> str:
    """AD-042 §19.9: an outline row against the row without it (target <= +0.5 ms GPU)."""
    delta = statistics.median(gpu) - floor
    return f"   vs {name} {delta:+6.2f} ms {'ok' if delta <= TARGET_MS else 'OVER'}"


def load_photo(window, size, query, app, path: Path) -> tuple[float, float, str]:
    """Wall ms of the photo's read + cap (the tick) and of the upload (the first frame that draws it)."""
    from drag_cost.probe_lookdev import timed_frame

    assert app.load_likeness_photo(0, path)
    start = time.perf_counter()
    while app.likeness.pending_photo is not None:
        app.update_viewport(0.0)
    read = (time.perf_counter() - start) * 1e3
    status = app.status_message
    uploads = app.viewport.backdrop_pass.uploads if app.viewport._backdrop_pass is not None else 0
    _gpu, upload = timed_frame(window, size, query, app.viewport.render)
    assert app.viewport.backdrop_pass.uploads == uploads + 1, "the photo was not uploaded"
    return read, upload, status


def model_rows(window, size, query, app, draws: int, names, with_marks, floor: float) -> None:
    """AD-042 §21.10 (M5b): the model points and their arrows, a stroke moving their corners, the tick and a re-snap."""
    from mirai import likeness_points as points_math

    room = app._likeness_room
    gpu, wall = rounds(window, size, query, app, draws, with_marks)
    marks_gpu, marks_cpu = statistics.median(gpu), statistics.median(wall)

    def vs_marks(gpu, wall, base_gpu=marks_gpu, base_cpu=marks_cpu, name="marks") -> str:
        dg, dc = statistics.median(gpu) - base_gpu, statistics.median(wall) - base_cpu
        return (f"   vs {name} {dg:+6.2f} ms {'ok' if dg <= TARGET_MS else 'OVER'}"
                f"   CPU vs {name} {dc:+6.2f} ms {'ok' if dc <= MARKS_CPU_MS else 'OVER'}")

    w, h = app.viewport_width, app.viewport_height
    grid = [(w * (0.3 + 0.4 * i / 7), h * (0.25 + 0.5 * j / 7)) for j in range(8) for i in range(8)]
    placed = 0
    for x, y in grid:
        if placed == len(names):
            break
        hit = room.model_hit(x, y)
        if hit is not None and app.place_likeness_model_point(names[placed], app.scene.edit_object_id, hit[1]):
            placed += 1
    assert placed == len(names), f"only {placed} model points on the head"
    assert app.set_likeness_arrows(shown=True, scale=3)
    gpu, wall = rounds(window, size, query, app, draws, with_marks)
    print(row(f"photo + marks + {placed} points", gpu, wall, floor) + vs_marks(gpu, wall))

    mesh = app.scene.mesh
    corners = sorted({v for p in app.likeness.model_points.values() for v, _w in p.corners})
    rest = {v: mesh.vertex_position(v) for v in corners}

    def stroke(i: int) -> None:  # every corner vertex moves a little each frame, as under a brush
        d = 0.002 * ((i % 20) - 10)
        for v in corners:
            x, y, z = rest[v]
            mesh.set_vertex_position(v, (x + d, y, z + d))

    points = app.likeness.model_points
    app.likeness.model_points = {}
    gpu0, wall0 = rounds(window, size, query, app, draws, with_marks, stroke)
    print(row("  stroke, no points", gpu0, wall0, floor))
    app.likeness.model_points = points
    gpu, wall = rounds(window, size, query, app, draws, with_marks, stroke)
    print(row("  + points follow a stroke", gpu, wall, floor)
          + vs_marks(gpu, wall, statistics.median(gpu0), statistics.median(wall0), "stroke"))
    for v, p in rest.items():
        mesh.set_vertex_position(v, p)

    start = time.perf_counter()
    for _ in range(100):
        room.model_points_step()
    tick = (time.perf_counter() - start) * 10.0
    point = next(iter(points.values()))
    start = time.perf_counter()
    index = points_math.SurfaceIndex(mesh)
    built = time.perf_counter()
    assert index.closest(point.rest) is not None
    done = time.perf_counter()
    total = (done - start) * 1e3
    print(f"  points tick ({placed} points)     wall {tick:7.3f} ms per tick")
    print(f"  re-snap after delete        wall {total:7.1f} ms (index {1e3 * (built - start):.1f} + query "
          f"{1e3 * (done - built):.1f})   {'ok' if total <= RESNAP_MS else 'OVER'} (target <= {RESNAP_MS:.0f} ms)")
    assert app.clear_likeness_model_points()


def main(argv=None) -> int:
    from pyglet import gl

    from drag_cost._paths import source_state
    from drag_cost.probe_drag_gl import machine_info
    from drag_cost.probe_lookdev import SCENE, build_app, set_view
    from mirai.iris_import import encode_png

    args = parse_args(argv)
    window, app = build_app(tuple(args.size))
    size = window.get_framebuffer_size()
    print(f"Likeness camera probe (AD-042 M1 + M2 + M4a + M5a + M5b), {size[0]}x{size[1]}, {args.draws} rounds after {WARMUP_ROUNDS}")
    for line in machine_info(gl.gl_info.get_version_string(), gl.gl_info.get_renderer()):
        print(line)
    print(f"Source: {source_state()}")
    print(f"Scene: {SCENE.name}, edit object {app.scene.edit_object.name!r}, view framed (3/4)")
    set_view(app, "framed")
    query = gl.GLuint()
    gl.glGenQueries(1, ctypes.byref(query))
    query = query.value

    gpu, wall = rounds(window, size, query, app, args.draws)
    floor = statistics.median(gpu)
    print(row("free", gpu, wall))

    assert app.new_likeness_camera() and app.look_through(0), app.status_message
    cam = app.likeness.cameras[0]
    print(f"  ({cam.name}: {cam.lens.focal_mm:.1f} mm KB from the view, overscan {app.likeness.overscan})")
    gpu, wall = rounds(window, size, query, app, args.draws)
    print(row("camera view", gpu, wall, floor))
    view_floor = statistics.median(gpu)
    # AD-042 §19.9 (M4a): the outline over the camera view - the depth copy and one full-screen triangle
    for style, name in (("outer", "camera view + outline"), ("inner", "  + outline inner"),
                        ("mask", "  + outline mask")):
        assert app.set_likeness_outline(on=True, style=style)
        gpu, wall = rounds(window, size, query, app, args.draws)
        print(row(name, gpu, wall, floor) + vs_view(gpu, view_floor))
    assert app.set_likeness_outline(on=False, style="outer")
    assert app.viewport._outline_pass is None or not app.viewport.outline_pass.failed, "the depth copy failed"

    with tempfile.TemporaryDirectory(prefix="mirai_likeness_probe_") as folder:
        folder = Path(folder)
        photo = folder / "photo_4096.png"
        photo.write_bytes(encode_png(test_photo(PHOTO_SIZE), level=1))
        read, upload, _status = load_photo(window, size, query, app, photo)
        gpu, wall = rounds(window, size, query, app, args.draws)
        print(row("photo 4096 behind", gpu, wall, floor))
        app.set_likeness_view(compare="front", photo_opacity=0.5)
        gpu, wall = rounds(window, size, query, app, args.draws)
        print(row("photo 4096 front", gpu, wall, floor))
        app.set_likeness_view(compare="wipe", wipe=0.5)
        gpu, wall = rounds(window, size, query, app, args.draws)
        print(row("photo 4096 wipe", gpu, wall, floor))
        app.set_likeness_view(compare="front")
        app.set_likeness_photo_fit(0, rotation_deg=5.0, offset_x=0.02)
        gpu, wall = rounds(window, size, query, app, args.draws)
        print(row("photo 4096 front, turned", gpu, wall, floor))
        app.reset_likeness_photo_fit(0)
        app.set_likeness_view(compare="behind", photo_opacity=1.0)
        # AD-042 §20.8 (M5a): the photo marks, drawn by the window after the frame (as `main.py`'s on_draw)
        import main as window_main

        gpu, wall = rounds(window, size, query, app, args.draws)
        behind, behind_cpu = statistics.median(gpu), statistics.median(wall)

        def cpu_vs(wall) -> str:
            delta = statistics.median(wall) - behind_cpu
            return f"   CPU vs behind {delta:+6.2f} ms {'ok' if delta <= MARKS_CPU_MS else 'OVER'}"
        names = [n.name for n in app.likeness.mark_names]
        for i, name in enumerate(names):
            assert app.place_likeness_mark(0, name, 0.2 + 0.6 * (i % 6) / 5, 0.15 + 0.7 * (i // 6) / 3)

        def with_marks():
            app.viewport.render()
            window_main.draw_likeness_marks(app.likeness_mark_items())

        gpu, wall = rounds(window, size, query, app, args.draws, with_marks)
        print(row("photo + 22 marks", gpu, wall, floor) + vs_view(gpu, behind, "behind") + cpu_vs(wall))
        gpu, wall = rounds(window, size, query, app, args.draws, with_marks,
                           lambda i: app.place_likeness_mark(0, names[0], 0.2 + 0.001 * (i % 100), 0.15))
        print(row("  + one mark dragged", gpu, wall, floor) + vs_view(gpu, behind, "behind") + cpu_vs(wall))
        assert app.place_likeness_mark(0, names[0], 0.2, 0.15)
        model_rows(window, size, query, app, args.draws, names, with_marks, floor)
        window_main.draw_likeness_marks([])
        assert app.clear_likeness_marks(0)

        from drag_cost.probe_lookdev import timed_frame

        app.open_lookdev()
        for _ in range(app.lookdev.PREPARE_FRAMES + 2):
            app.update_viewport(0.0)
            timed_frame(window, size, query, app.viewport.render)
        assert app.viewport.shading == "lookdev" and app.camera_view_open
        gpu_ld, wall_ld = rounds(window, size, query, app, args.draws)
        app.set_likeness_view(photo_shown=False)
        gpu_ld0, wall_ld0 = rounds(window, size, query, app, args.draws)
        app.set_likeness_view(photo_shown=True)
        print(row("lookdev (gate, no photo)", gpu_ld0, wall_ld0))
        print(row("lookdev photo 4096 behind", gpu_ld, wall_ld)
              + f"   vs lookdev {statistics.median(gpu_ld) - statistics.median(gpu_ld0):+6.2f} ms")
        assert app.set_likeness_outline(on=True)
        gpu, wall = rounds(window, size, query, app, args.draws)
        assert app.set_likeness_outline(on=False)
        print(row("lookdev photo + outline", gpu, wall) + vs_view(gpu, statistics.median(gpu_ld), "lookdev"))
        app.close_lookdev()
        app.leave_camera_view()
        gpu, wall = rounds(window, size, query, app, args.draws)
        print(row("free after", gpu, wall, floor))

        print("Photo load (wall ms: read + cap in the tick, then the frame that uploads it):")
        print(f"  4096 x 3072 PNG             read {read:8.1f} ms   upload frame {upload:7.1f} ms")
        assert app.look_through(0)
        big = folder / "photo_6000.png"
        big.write_bytes(encode_png(test_photo(LOAD_SIZE), level=1))
        read, upload, status = load_photo(window, size, query, app, big)
        print(f"  6000 x 4000 PNG             read {read:8.1f} ms   upload frame {upload:7.1f} ms   ({status})")
        if args.photo is not None:
            read, upload, status = load_photo(window, size, query, app, args.photo)
            total = read + upload
            print(f"  {args.photo.name:<27} read {read:8.1f} ms   upload frame {upload:7.1f} ms   ({status})"
                  f"   {'ok' if total <= 3000.0 else 'OVER'} (target <= 3 s)")
        app.leave_camera_view()
    window.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
