"""E-5 of the Stage-0 probe (reassessment 2026-12-01 §10.1, §5.2): does a jittered key converge to the 32-key area
reference, and how does it compare with production's S1 (P) and S9 („Weicher Schatten“)? Two forms, both without a
shader change: JK moves only the *map* over the key's disc (the shading keeps the central key and „Weiches Licht“'s
band - the reassessment's §9.3), JKF moves the whole key (its direction, size 0, the intensity normalised - the
reference's own construction with fewer samples; in production the key's uniforms per sample). Container (llvmpipe):
the images are valid, no time is.

    xvfb-run -a python experiments/lookdev_progressive/images.py                        # 24 sets, about 30-40 min
    xvfb-run -a python experiments/lookdev_progressive/images.py --quick                # 1 set, small, a function check
    python experiments/lookdev_pcss/analyze.py experiments/lookdev_progressive/out      # per-region numbers after

Built on the PCSS study (`experiments/lookdev_pcss/compare.py`, `experiments/lookdev_diffuse_area/run_compare.py`), so
the numbers are comparable with its 24 sets: the same scenes, views („manu“, „face“, „framed“, the shapes), materials
(Neutral, „Creature Skin*“), lights, key sizes 0.25 / 0.45 / 1, „Weiches Licht“ on, Schatten + Doppel-Glanz on, eyes
hidden, diffuse-only, captured linear (RGBA32F) and tone-mapped with production's twin. Nothing in `src/` changes.

Per set (variants = columns of the sheet):
- `P`       production S1 (the map at its effective resolution 1024 / (1 + 5 size));
- `S9`      production with „Weicher Schatten“ (AD-039 §24);
- `JK<n>`   the jittered key: n samples, each with a hard 1024² map at full resolution rendered from one direction of
            the reference's cap (`progressive_math.world_cap_directions`, the same Vogel set as REF for n = --ref), S9
            off, the shading unchanged; averaged in linear light before the tone curve (the ideal accumulator);
- `JK<n>-post`  the same samples, each tone-mapped and encoded to 8 bit as the LookDev frame is, then decoded,
            averaged and encoded again - what the proposed GL accumulator computes (reassessment §9.2);
- `JK<n>-inv`   the same 8-bit samples decoded with the tone curve undone, averaged, tone-mapped again - the light's
            mean from 8-bit frames (needs a float accumulator);
- `JK<n>-enc`   the same 8-bit samples averaged as encoded values - the error L-1 names;
- `JKF<n>`  (+ `-post` / `-inv` / `-enc` for the largest n below --ref) the whole key on n directions of the cap - REF's
            construction, so only counts below --ref are rendered (n = --ref is REF itself);
- `REF`     the whole key (shading and shadow) moved over `--ref` directions of the cap, key size 0, averaged in linear
            light (`compare.render_reference`).
With `--spec` every image (REF included) keeps the highlight (the PCSS study's `--spec`); default diffuse-only.
With `--camera-jitter` every multi-sample image (and P / S9, as the mean of as many frames) also gets the Halton
camera offsets of the accumulator, REF included, so the edges stay comparable.

Metrics against REF on the object's pixels (luminance, display values 0..255): `mae`, the share > 8/255 brighter /
darker, and `new+` - pixels > 8/255 brighter than REF in the variant but not in P (light a variant adds: a leak).
Outputs (`--out`): frames `<scene>_<view>_<material>_s<size>_<variant>.png` (the naming `lookdev_pcss/analyze.py`
reads), a sheet and a diff sheet (red brighter / blue darker than REF, x4) per scene / view / material, `metrics.json`,
`log.txt`, and a summary with the go / no-go of §10.1 for each form and accumulator: its largest count's -post / -inv
at most S9's error (and at most 1.83 / 255) with no more new light than S9.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import _setup  # noqa: E402,F401
import numpy as np  # noqa: E402

import progressive_math as pm  # noqa: E402

SCENES = ("gollum", "shapes")
SIZES = (0.25, 0.45, 1.0)
COUNTS = (8, 16, 32)
MATERIALS = ("Neutral", "Creature Skin*")
THRESHOLD = 8.0
QUICK = dict(scenes=("gollum",), views=("manu",), materials=("Creature Skin*",), sizes=(0.45,), counts=(4, 8),
             ref=16, size=(320, 240))


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", default=str(_HERE / "out"))
    parser.add_argument("--scene", default=",".join(SCENES))
    parser.add_argument("--views", default=None, help="gollum: manu,face,framed (default all); shapes: front")
    parser.add_argument("--materials", default=",".join(MATERIALS))
    parser.add_argument("--sizes", default=",".join(f"{s:g}" for s in SIZES))
    parser.add_argument("--counts", default=",".join(str(c) for c in COUNTS), help="jittered-key sample counts")
    parser.add_argument("--ref", type=int, default=32, help="REF: key directions on the cap")
    parser.add_argument("--size", type=int, nargs=2, default=(1024, 768))
    parser.add_argument("--camera-jitter", action="store_true", help="Halton camera offsets on every sampled image")
    parser.add_argument("--spec", action="store_true",
                        help="with the highlight (every image and REF): the whole key's averaged point highlights "
                             "against production's widened lobe")
    parser.add_argument("--quick", action="store_true", help="one small set: a function check")
    args = parser.parse_args(argv)
    args.scenes = tuple(s for s in args.scene.split(",") if s)
    args.views = None if args.views is None else tuple(v for v in args.views.split(",") if v)
    args.materials = tuple(m for m in args.materials.split(",") if m)
    args.sizes = tuple(float(s) for s in args.sizes.split(",") if s)
    args.counts = tuple(sorted({int(c) for c in args.counts.split(",") if c}))
    if args.quick:
        for name, value in QUICK.items():
            setattr(args, name, value)
    if not set(args.scenes) <= set(SCENES) or not args.counts or min(args.counts) < 1 or args.ref < 1:
        parser.error("--scene from gollum,shapes; counts and --ref >= 1")
    if any(s <= 0.0 for s in args.sizes):
        parser.error("--sizes > 0 (at size 0 every direction is the key itself)")
    return args


class JitteredCapture:
    """The study's RGBA32F capture with a Halton camera offset per render (`--camera-jitter`), else plain."""

    def __init__(self, capture, camera=None) -> None:
        self.capture, self.camera = capture, camera
        self.size = capture.size
        self.k = 0

    def restart(self) -> None:
        self.k = 0

    def render(self, window, app):
        if self.camera is not None:
            offsets = pm.halton_offsets(64)
            self.camera.set(offsets[self.k % len(offsets)])
            self.k += 1
        return self.capture.render(window, app)


def mean_render(window, app, capture, n: int):
    """The mean of `n` captures (n > 1 only with camera jitter) and the union of their masks."""
    capture.restart()
    acc, mask = None, None
    for _ in range(n):
        img, m = capture.render(window, app)
        acc = img if acc is None else acc + img
        mask = m if mask is None else (mask | m)
    return acc / n, mask


def new_plus(img8, ref8, p8, mask) -> float:
    """The share of the object's pixels > 8/255 brighter than REF in `img8` but not in P (analyze.py's `new+`)."""
    luma = np.array([0.2126, 0.7152, 0.0722])
    d = (img8.astype(np.float64)[mask] - ref8.astype(np.float64)[mask]) @ luma
    dp = (p8.astype(np.float64)[mask] - ref8.astype(np.float64)[mask]) @ luma
    return float(np.mean((d > THRESHOLD) & (dp <= THRESHOLD)))


def jittered_key(window, app, capture, size: float, counts, rc, area_variant) -> tuple[dict, np.ndarray, int]:
    """The JK images for each count; the largest also as -post and -enc. Returns ({name: uint8 image}, the mask, how
    many times the jittered map rendered)."""
    import compare as cmp
    import progressive_gl as pg

    cmp.use(app, area_variant, None)
    app.set_lookdev_effect("soft_shadow", False)
    rc.settle(window, app, capture.capture)
    key = pg.KeyJitter(app)
    images, mask_all = {}, None
    key.install()
    try:
        for n in counts:
            dirs = pm.world_cap_directions(key.central(), size, n)
            capture.restart()
            samples, mask = [], None
            for d in dirs:
                key.direction = d
                img, m = capture.render(window, app)
                samples.append(img)
                mask = m if mask is None else (mask | m)
            mask_all = mask if mask_all is None else (mask_all | mask)
            images[f"JK{n}"] = rc.display(np.mean(samples, axis=0), mask)
            if n == max(counts):
                eight = [rc.display(s, mask) for s in samples]
                for mode in pm.AVERAGING:
                    images[f"JK{n}-{mode}"] = pm.average_display(eight, mode)
        renders = key.shadow.renders
    finally:
        key.uninstall()
    return images, mask_all, renders


def whole_key(window, app, capture, size: float, counts, key_dir, ref_count: int, rc) -> tuple[dict, int]:
    """JKF: the whole key on n directions of the cap for each count below `ref_count` (key size 0, intensity x
    2 / (1 + cos sigma), as `compare.render_reference`); the largest also -post / -enc. Returns (images, renders)."""
    import math

    import area_math as am

    wanted = [n for n in counts if n < ref_count]
    if not wanted:
        return {}, 0
    s = float(am.size_to_sin(size))
    key = app.lookdev.studio.key
    base = key.intensity
    l0 = am.direction(*key_dir)
    right, up = am.frame_for(l0)
    norm = 2.0 / (1.0 + math.sqrt(1.0 - s * s))
    images, renders = {}, 0
    app.set_lookdev_light("key", size=0.0, intensity=base * norm)
    try:
        for n in wanted:
            capture.restart()
            samples, mask = [], None
            for d in am.cap_directions(s, n):
                w = d[0] * right + d[1] * up + d[2] * l0
                app.set_lookdev_light("key", azimuth=math.degrees(math.atan2(w[0], w[2])),
                                      elevation=math.degrees(math.asin(max(-1.0, min(1.0, w[1])))))
                img, m = capture.render(window, app)
                samples.append(img)
                mask = m if mask is None else (mask | m)
                renders += 1
            images[f"JKF{n}"] = rc.display(np.mean(samples, axis=0), mask)
            if n == max(wanted):
                eight = [rc.display(x, mask) for x in samples]
                for mode in pm.AVERAGING:
                    images[f"JKF{n}-{mode}"] = pm.average_display(eight, mode)
    finally:
        app.set_lookdev_light("key", azimuth=key_dir[0], elevation=key_dir[1], intensity=base, size=size)
    return images, renders


def run_scene(scene: str, args, out: Path, log) -> dict:
    import compare as cmp
    import run_compare as rc
    from drag_cost.probe_lookdev import set_surface

    import progressive_gl as pg

    path = rc.GOLLUM if scene == "gollum" else rc.shapes_scene(Path(tempfile.mkdtemp(prefix="ldx_prog_")) / "s.mirai.json")
    window, app = rc.build_app(path, args.size)
    if scene == "gollum" and not set_surface(app, "subd1"):
        raise RuntimeError("SubD 1 could not be set")
    plain = rc.Capture(window.get_framebuffer_size())
    rc.prepare(window, app, plain)
    # LD-3a's Auto (the machine setting's default) steps down on slow frames - in llvmpipe at once, which silently drops
    # S9 (Mittel) and more (Entwurf). The study draws a fixed tier: Hoch, every allowed effect, no idle refinement.
    app.set_lookdev_quality(tier="hoch", refine=False)
    cmp.set_effects(app, eyes=False, area=True)
    cam = pg.CameraJitter(app) if args.camera_jitter else None
    if cam is not None:
        cam.install()
    capture = JitteredCapture(plain, cam)
    n_frames = max(args.counts) if args.camera_jitter else 1
    results = {}
    try:
        for view in cmp.views_for(scene, args.views):
            key_dir = cmp.light_manu(app) if view == "manu" else cmp.light_study(app)
            cmp.set_camera(app, scene, view)
            for material in args.materials:
                cmp.set_material(app, material)
                rc.settle(window, app, plain)
                mtag = f"{scene}_{view}_{material.replace(' ', '').replace('*', 'M')}"
                grid, diffs, box = [], [], None
                for size in args.sizes:
                    t0 = time.perf_counter()
                    app.set_lookdev_light("key", size=size)
                    rc.settle(window, app, plain)
                    images = {}
                    cmp.use(app, cmp.DIFFUSE, None)
                    rc.settle(window, app, plain)
                    plain.render(window, app)  # compiles
                    img, mask = mean_render(window, app, capture, n_frames)
                    images["P"] = rc.display(img, mask)
                    app.set_lookdev_effect("soft_shadow", True)
                    rc.settle(window, app, plain)
                    plain.render(window, app)
                    img, mask = mean_render(window, app, capture, n_frames)
                    images["S9"] = rc.display(img, mask)
                    drawn = app.viewport.lookdev_config
                    if drawn is None or not drawn.effects.soft_shadow:
                        raise RuntimeError(f"S9 was not drawn ({drawn}): the room's quality held it back")
                    jk, _jmask, renders = jittered_key(window, app, capture, size, args.counts, rc, cmp.DIFFUSE)
                    images.update(jk)
                    jkf, _n = whole_key(window, app, capture, size, args.counts, key_dir, args.ref, rc)
                    images.update(jkf)
                    capture.restart()
                    ref, rmask = cmp.render_reference(window, app, capture, size, args.ref, key_dir)
                    images["REF"] = rc.display(ref, rmask)
                    names = [n for n in images if n != "REF"]
                    key = f"{scene}/{view}/{material}/size {size:g}"
                    results[key] = {}
                    for name in names:
                        m = rc.metrics(images[name], images["REF"], rmask)
                        m["new+"] = new_plus(images[name], images["REF"], images["P"], rmask)
                        results[key][name] = m
                    log(f"{key}  ({time.perf_counter() - t0:.0f} s; jittered maps rendered {renders})")
                    for name in names:
                        m = results[key][name]
                        log(f"    {name:<10} mae {m['mae']:5.2f}/255  brighter>8 {100 * m['brighter']:5.2f} %  "
                            f"darker>8 {100 * m['darker']:5.2f} %  new+ {100 * m['new+']:5.2f} %")
                    tag = f"{mtag}_s{int(round(size * 100)):03d}"
                    if box is None:
                        box = rc.crop_box(rmask)
                    cropped = {k: rc.crop(v, box) for k, v in images.items()}
                    cmask = rc.crop(rmask, box)
                    for name, im in cropped.items():
                        rc.write_png(out / "frames" / f"{tag}_{name}.png", im)
                    grid.append([cropped[n] for n in names] + [cropped["REF"]])
                    diffs.append([rc.diff_map(cropped[n], cropped["REF"], cmask) for n in names])
                rc.write_png(out / f"sheet_{mtag}.png", rc.sheet(grid))
                rc.write_png(out / f"diff_{mtag}.png", rc.sheet(diffs))
    finally:
        if cam is not None:
            cam.uninstall()
        cmp.pg.uninstall()
        cmp.ag.uninstall()
        app.close_lookdev()
        window.close()
    return results


def summary(results: dict, counts, log) -> bool:
    """Mean metrics per variant over every set, and the go / no-go of §10.1."""
    names = list(next(iter(results.values())))
    means = {n: {k: float(np.mean([r[n][k] for r in results.values()])) for k in ("mae", "brighter", "darker", "new+")}
             for n in names}
    log(f"Summary over {len(results)} sets (mean):")
    for n in names:
        m = means[n]
        log(f"  {n:<10} mae {m['mae']:5.2f}/255  brighter>8 {100 * m['brighter']:5.2f} %  darker>8 "
            f"{100 * m['darker']:5.2f} %  new+ {100 * m['new+']:5.2f} %")
    any_ok = False
    for best in [n for n in names if n.endswith(("-post", "-inv"))]:
        ok = (means[best]["mae"] <= means["S9"]["mae"] and means[best]["mae"] <= pm.S9_MAE
              and means[best]["new+"] <= means["S9"]["new+"] + 1e-9)
        any_ok = any_ok or ok
        log(f"E-5 {best}: mae {means[best]['mae']:.2f} vs S9 {means['S9']['mae']:.2f} (and <= {pm.S9_MAE}), new+ "
            f"{100 * means[best]['new+']:.2f} % vs S9 {100 * means['S9']['new+']:.2f} %   [{pm.verdict(ok)}]")
    return any_ok


def main(argv=None) -> int:
    args = parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    lines = []

    def log(text):
        print(text, flush=True)
        lines.append(text)

    from pyglet import gl  # noqa: F401 - opens the shadow context first

    from drag_cost._paths import source_state

    if args.spec:  # as `compare.py --spec`: every render (REF included) with the specular on
        import compare as cmp

        cmp.DIFFUSE = cmp.BEAUTY_AREA

    log(f"E-5 jittered key vs REF, {args.size[0]}x{args.size[1]}, REF {args.ref} directions, counts "
        f"{','.join(map(str, args.counts))}, camera jitter {'on' if args.camera_jitter else 'off'}, "
        f"{'with the highlight' if args.spec else 'diffuse only'}"
        f"{' (quick)' if args.quick else ''}")
    log(f"Source: {source_state()}")
    results = {}
    for scene in args.scenes:
        results.update(run_scene(scene, args, out, log))
    (out / "metrics.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    if results:
        summary(results, args.counts, log)
    (out / "log.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
