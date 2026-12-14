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

**With the eyes (default since 2026-12-14, AD-040 §15.12.4).** The run above had the eyes hidden; it is kept as
`--no-eyes`. With the eyes (`eyes.py` holds the eye program's in-process patches and the region masks):
- scene `scenes/Gollum_Head_08.mirai.json` (the eyes' look as Manu saved it: wet film 0.34, sclera roughness 0.112, soft
  highlight 0.45; no eye value is changed), the views manu / face / framed, skin „Creature Skin*“ as before, the eyes
  shown, „Augen-Schatten“ on, the highlight on in every image (the cornea's and the film's reflections are the point;
  the skin's `--spec` form);
- the eye's output linear like the skin's (one NumPy tone curve for both);
- the whole key moved through the studio (`set_lookdev_light`), so every key entry (`u_ld_light_*[0]`, `u_key_dir`,
  `u_key_color`, `u_ld_key_up` / `u_ld_key_right`), the eye's map and the iris's table follow one key - what §15.12.2's
  `key_sample_frame` must equal (gate S3-1); `check_frame` asserts it per sample;
- variants: `P` (the interactive frame), `S9`, `JKF8`, `JKF16` (+ -post / -inv / -enc), `JKF16-zelle` (Q-LD3B-7:
  each sample a key of the cell's size, size / sqrt(n), the map at full resolution as Stage 3's sample map, the
  intensity so that the cells sum to the disc), `JKF16-mitte` (Q-LD3B-6: the eye look's soft highlight stays on the
  central key in every sample, everything else moves), `REF` (32 hard keys);
- regions per view and size (`eyes.REGIONS`): Haut, Sklera, Iris, Hornhaut-Reflex, Tränenfilm-Glanz; the highlight
  regions are where the key's reflections add > 8/255 in P or in REF (`eyes.highlight_mask`, a render with the key's
  reflections off for both); per region the mean absolute error and its p99 against REF (`metrics.json` "regions");
- sheets: the face (`sheet_*`), the eye with more of the key's highlight (at the first size) enlarged (`eyes_*`, x3; each tile also as
  `frames/*_auge.png`; `*_regions.png` colours the regions) and the difference (`diff_*`); columns P, S9, JKF16,
  JKF16-zelle, JKF16-mitte, REF.

    xvfb-run -a python experiments/lookdev_progressive/images.py                     # eyes: 9 sets, about 15-25 min
    xvfb-run -a python experiments/lookdev_progressive/images.py --no-eyes           # the 2026-11-30 run (24 sets)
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
#: the eye run's scene: the eyes as Manu last saved them (A1 was judged on it)
GOLLUM_EYES = _HERE.parents[1] / "scenes" / "Gollum_Head_08.mirai.json"
EYE_MATERIALS = ("Creature Skin*",)
#: the eye run's columns of the sheets
EYE_SHEET = ("P", "S9", "JKF{n}", "JKF{n}-zelle", "JKF{n}-mitte", "REF")
EYE_ZOOM = 3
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
    parser.add_argument("--no-eyes", dest="eyes", action="store_false",
                        help="the 2026-11-30 run: eyes hidden, both scenes and materials, diffuse-only unless --spec")
    parser.add_argument("--map-only", action="store_true", help="also JK<n> (only the map moves; dropped by AD-040 "
                        "§15.6). Default on with --no-eyes")
    args = parser.parse_args(argv)
    if args.eyes:
        if args.scene == ",".join(SCENES):
            args.scene = "gollum"
        if args.materials == ",".join(MATERIALS):
            args.materials = ",".join(EYE_MATERIALS)
        if args.counts == ",".join(str(c) for c in COUNTS):
            args.counts = "8,16"
        args.spec = True
    else:
        args.map_only = True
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
    if args.eyes and args.scenes != ("gollum",):
        parser.error("the shapes have no eyes: --scene gollum (or --no-eyes)")
    if args.quick and args.eyes:
        args.materials, args.counts = EYE_MATERIALS, (4, 8)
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
        # AD-040 §15.2: the room's stored frame answers a render whose signature is unchanged - and the map-only key,
        # the eye patches' switches and the camera jitter are not in it (found 2026-12-14: JK<n> had become P)
        import eyes

        eyes.invalidate_stored(app)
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


def check_frame(app, size: float) -> None:
    """Gate S3-1's condition on the experiment's key: every key entry of the room's frame describes one light - the
    shared entries and the eye's aliases agree, and the key frame is `key_frame` of the direction."""
    from viewport.lookdev_optics import key_frame

    f = app.viewport.lookdev_frame()
    d = np.asarray(f["u_ld_light_dir"][0])
    up, right = key_frame(d)
    ok = (np.allclose(f["u_key_dir"], d, atol=1e-6) and np.allclose(f["u_key_color"], f["u_ld_light_color"][0], atol=1e-6)
          and np.allclose(f["u_ld_key_up"], up, atol=1e-6) and np.allclose(f["u_ld_key_right"], right, atol=1e-6)
          and abs(f["u_ld_light_size"][0] - size) < 1e-9)
    if not ok:
        raise RuntimeError(f"the frame's key entries disagree: {f['u_key_dir']} {f['u_ld_light_dir'][0]}")


def key_samples(window, app, capture, size: float, n: int, key_dir, sample_size: float = 0.0,
                soft_centre: bool = False, nokey: bool = False):
    """The whole key on `n` directions of the cap of `size` (the Vogel set of REF / JKF), each sample a key of
    `sample_size` (0: a point, §15.4; > 0: Q-LD3B-7's cell, its map at full resolution as Stage 3's sample map) with the
    intensity that makes the n samples sum to the disc; `soft_centre` (Q-LD3B-6): the eye's soft highlight stays on the
    central key; `nokey`: the key's reflections off (the highlight masks). Returns ([linear images], mask)."""
    import math

    import area_math as am
    import eyes
    from viewport import lookdev_optics

    s = float(am.size_to_sin(size))
    key = app.lookdev.studio.key
    base = key.intensity
    l0 = am.direction(*key_dir)
    right, up = am.frame_for(l0)

    def norm(sin_s):
        return 2.0 / (1.0 + math.sqrt(1.0 - sin_s * sin_s))

    scale = norm(s) / norm(float(am.size_to_sin(sample_size)))
    centre = None
    if soft_centre:
        f = app.viewport.lookdev_frame()  # the key at its own direction (the caller's state)
        centre = (tuple(f["u_key_dir"]), tuple(f["u_ld_key_up"]), tuple(f["u_ld_key_right"]), 1.0 / scale)
    original_resolution = lookdev_optics.shadow_resolution
    if sample_size > 0.0:  # Stage 3's sample map: full resolution whatever the sample's size
        lookdev_optics.shadow_resolution = lambda size_, map_size=lookdev_optics.SHADOW_SIZE: \
            original_resolution(0.0, map_size)
    eyes.state.update(nokey=nokey, centre=centre)
    app.set_lookdev_light("key", size=sample_size, intensity=base * scale)
    samples, mask = [], None
    try:
        capture.restart()
        for d in am.cap_directions(s, n):
            w = d[0] * right + d[1] * up + d[2] * l0
            app.set_lookdev_light("key", azimuth=math.degrees(math.atan2(w[0], w[2])),
                                  elevation=math.degrees(math.asin(max(-1.0, min(1.0, w[1])))))
            check_frame(app, sample_size)
            img, m = capture.render(window, app)
            samples.append(img)
            mask = m if mask is None else (mask | m)
    finally:
        eyes.state.update(nokey=False, centre=None)
        lookdev_optics.shadow_resolution = original_resolution
        app.set_lookdev_light("key", azimuth=key_dir[0], elevation=key_dir[1], intensity=base, size=size)
    return samples, mask


def run_scene_eyes(scene: str, args, out: Path, log) -> dict:
    """The corrected E-5 (AD-040 §15.12.4): the eyes shown, per region against REF. See the module docstring."""
    import math

    import compare as cmp
    import eyes
    import run_compare as rc
    from drag_cost.probe_lookdev import set_surface

    window, app = rc.build_app(GOLLUM_EYES, args.size)
    if not set_surface(app, "subd1"):
        raise RuntimeError("SubD 1 could not be set")
    plain = rc.Capture(window.get_framebuffer_size())
    rc.prepare(window, app, plain)  # hides the eyes
    app.set_eyes_shown(True)
    app.set_lookdev_quality(tier="hoch", refine=False)
    cmp.set_effects(app, eyes=True, area=True)
    eyes.install(app)
    capture = JitteredCapture(plain, None)
    looks = {app.scene.objects[oid].name: app.scene.objects[oid].eye.look for oid in app.scene.objects
             if app.scene.objects[oid].eye is not None}
    for name, look in looks.items():
        log(f"  eye {name}: look as saved {look.to_dict() if look is not None else None}")
    results = {}
    big = max(args.counts)

    def disp(img, mask):
        return rc.display(img, mask)

    try:
        for view in cmp.views_for(scene, args.views):
            key_dir = cmp.light_manu(app) if view == "manu" else cmp.light_study(app)
            cmp.set_camera(app, scene, view)
            for material in args.materials:
                cmp.set_material(app, material)
                cmp.use(app, cmp.DIFFUSE, None)
                eyes.reset_programs(app)
                rc.settle(window, app, plain)
                skin, cornea, sclera = eyes.kinds(window, app, capture)
                log(f"{scene}/{view}: pixels skin {skin.sum()}, cornea area {cornea.sum()}, sclera {sclera.sum()}")
                mtag = f"{scene}_{view}_{material.replace(' ', '').replace('*', 'M')}"
                grid, zoom, diffs, box, ebox = [], [], [], None, None
                for size in args.sizes:
                    t0 = time.perf_counter()
                    app.set_lookdev_light("key", size=size)
                    rc.settle(window, app, plain)
                    check_frame(app, size)
                    images = {}
                    plain.render(window, app)  # compiles
                    img, mask = mean_render(window, app, capture, 1)
                    images["P"] = disp(img, mask)
                    eyes.state["nokey"] = True
                    img, _m = mean_render(window, app, capture, 1)
                    eyes.state["nokey"] = False
                    p_nokey = disp(img, mask)
                    app.set_lookdev_effect("soft_shadow", True)
                    rc.settle(window, app, plain)
                    plain.render(window, app)
                    img, mask = mean_render(window, app, capture, 1)
                    images["S9"] = disp(img, mask)
                    drawn = app.viewport.lookdev_config
                    if drawn is None or not drawn.effects.soft_shadow:
                        raise RuntimeError(f"S9 was not drawn ({drawn}): the room's quality held it back")
                    app.set_lookdev_effect("soft_shadow", False)
                    rc.settle(window, app, plain)
                    if args.map_only:
                        jk, _jmask, _renders = jittered_key(window, app, capture, size, args.counts, rc, cmp.DIFFUSE)
                        images.update(jk)
                    for n in args.counts:
                        if n >= args.ref:
                            continue
                        samples, m = key_samples(window, app, capture, size, n, key_dir)
                        images[f"JKF{n}"] = disp(np.mean(samples, axis=0), m)
                        if n == big:
                            eight = [disp(x, m) for x in samples]
                            for mode in pm.AVERAGING:
                                images[f"JKF{n}-{mode}"] = pm.average_display(eight, mode)
                    cell = size / math.sqrt(big)
                    samples, m = key_samples(window, app, capture, size, big, key_dir, sample_size=cell)
                    images[f"JKF{big}-zelle"] = disp(np.mean(samples, axis=0), m)
                    samples, m = key_samples(window, app, capture, size, big, key_dir, soft_centre=True)
                    images[f"JKF{big}-mitte"] = disp(np.mean(samples, axis=0), m)
                    samples, rmask = key_samples(window, app, capture, size, args.ref, key_dir)
                    images["REF"] = disp(np.mean(samples, axis=0), rmask)
                    samples, _m = key_samples(window, app, capture, size, args.ref, key_dir, nokey=True)
                    ref_nokey = disp(np.mean(samples, axis=0), rmask)
                    del samples
                    eye = (cornea | sclera) & rmask
                    hl = (eyes.highlight_mask(images["P"], p_nokey, eye, THRESHOLD)
                          | eyes.highlight_mask(images["REF"], ref_nokey, eye, THRESHOLD))
                    regions = eyes.region_masks(skin & rmask, cornea & rmask, sclera & rmask, hl)
                    names = [n for n in images if n != "REF"]
                    key = f"{scene}/{view}/{material}/size {size:g}"
                    results[key] = {}
                    for name in names:
                        mm = rc.metrics(images[name], images["REF"], rmask)
                        mm["new+"] = new_plus(images[name], images["REF"], images["P"], rmask)
                        mm["regions"] = eyes.region_metrics(images[name], images["REF"], regions)
                        results[key][name] = mm
                    counts = ", ".join(f"{r} {int(regions[r].sum())}" for r in eyes.REGIONS)
                    log(f"{key}  ({time.perf_counter() - t0:.0f} s; pixels: {counts})")
                    log("    " + " " * 13 + "".join(f"{r[:15]:>17}" for r in eyes.REGIONS) + "   (mae / p99 vs REF)")
                    for name in names:
                        rr = results[key][name]["regions"]
                        cells = "".join(f"{rr[r]['mae']:8.2f}/{rr[r]['p99']:6.1f}  " for r in eyes.REGIONS)
                        log(f"    {name:<13}{cells}")
                    tag = f"{mtag}_s{int(round(size * 100)):03d}"
                    if box is None:
                        box = rc.crop_box(rmask)
                        ebox = eye_box(eye & rmask, cornea & rmask, hl)
                    cropped = {k: rc.crop(v, box) for k, v in images.items()}
                    cmask = rc.crop(rmask, box)
                    for name, im in cropped.items():
                        rc.write_png(out / "frames" / f"{tag}_{name}.png", im)
                    hl_img = images["REF"].copy()
                    for rname, colour in (("Hornhaut-Reflex", (255, 0, 255)), ("Tränenfilm-Glanz", (0, 255, 255)),
                                          ("Iris", (255, 160, 0)), ("Sklera", (40, 90, 255))):
                        hl_img[regions[rname]] = colour
                    rc.write_png(out / "frames" / f"{tag}_regions.png", zoomed(rc.crop(hl_img, ebox)))
                    cols = [c.format(n=big) for c in EYE_SHEET]
                    grid.append([cropped[c] for c in cols])
                    zoom.append([zoomed(rc.crop(images[c], ebox)) for c in cols])
                    for c, tile in zip(cols, zoom[-1]):
                        rc.write_png(out / "frames" / f"{tag}_{c}_auge.png", tile)
                    diffs.append([rc.diff_map(cropped[c], cropped["REF"], cmask) for c in cols if c != "REF"])
                rc.write_png(out / f"sheet_{mtag}.png", rc.sheet(grid))
                rc.write_png(out / f"eyes_{mtag}.png", rc.sheet(zoom))
                rc.write_png(out / f"diff_{mtag}.png", rc.sheet(diffs))
    finally:
        eyes.uninstall(app)
        cmp.pg.uninstall()
        cmp.ag.uninstall()
        app.close_lookdev()
        window.close()
    return results


def eye_box(eye, cornea, highlight, pad: int = 10):
    """The crop box of the eye with more of the key's highlight, else the larger visible cornea (the eye mask split at
    the widest empty column gap)."""
    cols = np.where(eye.any(axis=0))[0]
    gaps = np.diff(cols)
    parts = [eye]
    if gaps.size and gaps.max() > 1:
        cut = cols[int(np.argmax(gaps))] + 1
        left, right = eye.copy(), eye.copy()
        left[:, cut:] = False
        right[:, :cut] = False
        parts = [left, right]
    best = max(parts, key=lambda m: (int((m & highlight).sum()), int((m & cornea).sum())))
    rows, cs = np.where(best.any(axis=1))[0], np.where(best.any(axis=0))[0]
    h, w = eye.shape
    return (max(rows[0] - pad, 0), min(rows[-1] + pad + 1, h), max(cs[0] - pad, 0), min(cs[-1] + pad + 1, w))


def zoomed(img, k: int = EYE_ZOOM):
    return np.repeat(np.repeat(img, k, axis=0), k, axis=1)


def summary_eyes(results: dict, log) -> None:
    """Per variant and region: the mean over every set of the mean absolute error and of the p99 against REF."""
    import eyes

    names = list(next(iter(results.values())))
    log(f"Summary over {len(results)} sets (mean of each set's mae / p99 against REF, luminance 0..255):")
    log(" " * 14 + "".join(f"{r[:15]:>17}" for r in eyes.REGIONS) + "      object")
    for n in names:
        cells = ""
        for r in eyes.REGIONS:
            vals = [s[n]["regions"][r] for s in results.values() if s[n]["regions"][r]["n"] > 0]
            if vals:
                cells += f"{np.mean([v['mae'] for v in vals]):8.2f}/{np.mean([v['p99'] for v in vals]):6.1f}  "
            else:
                cells += f"{'-':>15}  "
        obj = np.mean([s[n]["mae"] for s in results.values()])
        log(f"  {n:<12}{cells}  {obj:6.2f}")
    for r in eyes.REGIONS:
        sets = [k for k, s in results.items() if s["P"]["regions"][r]["n"] > 0]
        log(f"  {r}: present in {len(sets)} of {len(results)} sets")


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

    log(f"E-5 jittered key vs REF{', eyes shown (AD-040 §15.12.4)' if args.eyes else ', eyes hidden'}, "
        f"{args.size[0]}x{args.size[1]}, REF {args.ref} directions, counts "
        f"{','.join(map(str, args.counts))}, camera jitter {'on' if args.camera_jitter else 'off'}, "
        f"{'with the highlight' if args.spec else 'diffuse only'}"
        f"{' (quick)' if args.quick else ''}")
    log(f"Source: {source_state()}")
    results = {}
    for scene in args.scenes:
        results.update((run_scene_eyes if args.eyes else run_scene)(scene, args, out, log))
    (out / "metrics.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    if results and args.eyes:
        summary_eyes(results, log)
    elif results:
        summary(results, args.counts, log)
    (out / "log.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
