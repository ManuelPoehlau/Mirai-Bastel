"""Step 2 of the skin-specular study (AD-040 §15.13, Q-LD3B-4): the remedies through the real LookDev pass on
Gollum_Head_08, against a dense point-sample reference. Container (llvmpipe): images valid, no time is.

    xvfb-run -a python experiments/lookdev_skin_specular/compare_gl.py --quick            # function check, ~1 min
    xvfb-run -a python experiments/lookdev_skin_specular/compare_gl.py                    # the full run (hours)

Every image is Stage 3 as production draws it - the whole key moved over the Vogel directions of the disc (size 0 per
sample, intensity x 2 / (1 + cos sigma), each sample with its own full-resolution map, S9 off, the eyes shown with the
eye look's soft highlight on the central key, Q-LD3B-6 = C), captured linear (RGBA32F), averaged in linear light and
tone-mapped with production's twin - built on `lookdev_progressive/images.py` (E-5) and its patches. Only the skin's key
specular term differs between the variants (`spec_glsl.py`); diffuse, shadow, fill, rim, environment and eyes are the
same code in every column.

Scene `scenes/Gollum_Head_08.mirai.json` (only read; the studio as saved: Dramatic, key 60 / 36, 2.2, 4800 K, fill and
rim off; the effects as saved except „Weicher Schatten“, which Stage 3 turns off in its samples), SubD 1.
Materials (the skin only, in this process): `gespeichert` (Creature Skin as saved: roughness 0.65, specular 0.51),
`glaenzend` (test-only roughness 0.35), `unregelmaessig` (0.35 x a test-only world-space noise 0.55..1.45).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import _setup  # noqa: E402,F401
import numpy as np  # noqa: E402

GOLLUM = _HERE.parents[1] / "scenes" / "Gollum_Head_08.mirai.json"
SCENE_KEY = dict(azimuth=60.0, elevation=36.0, intensity=2.2, kelvin=4800.0)
MATERIALS = {"gespeichert": (None, False), "glaenzend": (0.35, False), "unregelmaessig": (0.35, True)}
SIZES = (0.25, 0.45, 1.0)
VIEWS = ("manu", "framed")
#: the sheet's columns, in order (name -> how it is drawn); N = production's count for the size
VARIANTS = ("Stufe3", "A64", "A128", "D-Zelle", "B-M4", "B-M8", "B-M4+D", "C-RP", "Interaktiv")
#: added after the first run (B's spread subsets lose 5-10 % at key size 1: visibility and highlight decorrelate)
LOCAL = ("B-M4-lokal", "B-M8-lokal", "B-M4-lokal+D", "B-M4-zugeordnet")


def prod_n(size: float) -> int:
    from viewport.lookdev_quality import KEY_SAMPLES, KEY_SAMPLES_LARGE, KEY_SAMPLES_SIZE

    return KEY_SAMPLES if size <= KEY_SAMPLES_SIZE else KEY_SAMPLES_LARGE


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=str(_HERE / "out_gl"))
    ap.add_argument("--size", type=int, nargs=2, default=(960, 720))
    ap.add_argument("--views", default=",".join(VIEWS))
    ap.add_argument("--materials", default=",".join(MATERIALS))
    ap.add_argument("--sizes", default=",".join(f"{s:g}" for s in SIZES))
    ap.add_argument("--variants", default=",".join(VARIANTS))
    ap.add_argument("--ref", type=int, default=256, help="REF: point directions (each its own render and map)")
    ap.add_argument("--ref-large", type=int, default=512, help="REF at key size > 0.45")
    ap.add_argument("--quick", action="store_true")
    a = ap.parse_args(argv)
    a.views = tuple(x for x in a.views.split(",") if x)
    a.materials = tuple(x for x in a.materials.split(",") if x)
    a.sizes = tuple(float(x) for x in a.sizes.split(",") if x)
    a.variants = tuple(x for x in a.variants.split(",") if x)
    if a.quick:
        a.size, a.views, a.materials, a.sizes, a.ref, a.ref_large = (400, 300), ("face",), ("glaenzend",), (0.45,), 32, 32
        a.variants = ("Stufe3", "B-M4", "C-RP")
    return a


# -- the app ---------------------------------------------------------------------------------------------------------------

def setup(size):
    import compare as cmp
    import eyes
    import run_compare as rc
    from drag_cost.probe_lookdev import set_surface

    import spec_glsl

    window, app = rc.build_app(GOLLUM, size)
    if not set_surface(app, "subd1"):
        raise RuntimeError("SubD 1 could not be set")
    plain = rc.Capture(window.get_framebuffer_size())
    rc.prepare(window, app, plain)
    app.set_eyes_shown(True)
    app.set_lookdev_quality(tier="hoch", refine=False)
    from viewport.lookdev_optics import LookdevEffects

    saved = {"shadow", "eye_shadow", "dual_lobe", "thickness", "cube", "regions", "maps", "area_diffuse"}
    for name in LookdevEffects.names():
        app.set_lookdev_effect(name, name in saved)
    app.set_lookdev_studio(rotation=0.0, follow_camera=False, exposure=0.0, tone_curve="reinhard")
    app.set_lookdev_light("fill", on=False)
    app.set_lookdev_light("rim", on=False)
    app.set_lookdev_light("key", size=0.25, **SCENE_KEY)
    cmp.DIFFUSE = cmp.BEAUTY_AREA
    cmp.use(app, cmp.BEAUTY_AREA, None)  # the skin's output linear (+ the PCSS hook, unused)
    eyes.install(app)
    spec_glsl.install(app)
    rc.settle(window, app, plain)
    return window, app, plain


def skin_ids(app):
    from core import ObjectState

    return [oid for oid, obj in app.scene.objects.items()
            if obj.eye is None and obj.state is ObjectState.NORMAL and not obj.hidden]


def set_material(app, name: str, saved_roughness: float) -> None:
    import spec_glsl

    rough, noise = MATERIALS[name]
    skin = [oid for oid in skin_ids(app) if app.scene.objects[oid].name.startswith("Gollum")]
    app.select_objects(skin)
    app.set_lookdev_material_values(roughness=saved_roughness if rough is None else rough)
    app.select_objects([])
    spec_glsl.state["u_xs_rnoise"] = 1.0 if noise else 0.0


def central_key(app) -> np.ndarray:
    return np.asarray(app.viewport.lookdev_frame()["u_ld_light_dir"][0], dtype=np.float64)


def aim(app, d) -> None:
    d = np.asarray(d, dtype=np.float64)
    app.set_lookdev_light("key", azimuth=math.degrees(math.atan2(d[0], d[2])),
                          elevation=math.degrees(math.asin(max(-1.0, min(1.0, d[1])))))


def render_variant(window, app, capture, key0, size: float, variant: str, ref_n: int, specout: bool, acc8=None):
    """The variant's linear mean over its renders (and the union mask). With `acc8` (a list) it also appends the mean
    as production's accumulator forms it: each render tone-mapped and encoded to 8 bit (the LookDev frame), decoded,
    the tone curve undone (`lookdev_accum`, UNTONE_MAX), averaged - linear, so `display` shows it as production does."""
    import progressive_math as pm
    import eyes
    import spec_glsl
    from viewport import lookdev_optics as lo

    n = prod_n(size)
    m, widen, mode, count = 1, 0.0, 0, n
    if variant == "A64":
        count = 64
    elif variant == "A128":
        count = 128
    elif variant == "REF":
        count = ref_n
    elif variant == "D-Zelle":
        widen = math.tan(cell_rho(size, n))
    elif variant == "B-M4-zugeordnet":  # production's `key_spec_sets` (AD-040 §15.14)
        m = 4
    elif variant in ("B-M4-lokal", "B-M8-lokal", "B-M4-lokal+D"):
        m = 8 if variant.startswith("B-M8") else 4
        if variant.endswith("+D"):  # each sub-point prefiltered over its share (1/(N M) of the disc)
            widen = math.tan(cell_rho(size, n * m))
    elif variant in ("B-M4", "B-M8", "B-M4+D"):
        m = 8 if variant == "B-M8" else 4
        if variant.endswith("+D"):
            widen = math.tan(cell_rho(size, n * m))
    elif variant == "C-RP":
        mode = 1
    elif variant == "Interaktiv":
        mode = 2
    elif variant != "Stufe3":
        raise ValueError(variant)
    s = size * lo_sin_max()
    sc = lo.key_sample_scale(size)
    dirs = lo.key_cap_directions(key0, size, count)
    local = "-lokal" in variant
    assigned = lo.key_spec_sets(key0, size, count, m) if variant == "B-M4-zugeordnet" else None
    fine = (lo.key_cap_directions(key0, size, count * m) if m > 1 and not local and variant != "B-M4-zugeordnet"
            else None)
    f = app.viewport.lookdev_frame()
    base_int = app.lookdev.studio.key.intensity
    eyes.state.update(centre=(tuple(f["u_key_dir"]), tuple(f["u_ld_key_up"]), tuple(f["u_ld_key_right"]), 1.0 / sc))
    st = spec_glsl.state
    st.update(u_xs_mode=mode, u_xs_m=m, u_xs_widen=widen, u_xs_centre=tuple(key0), u_xs_sin=s, u_xs_size=size,
              u_xs_inv_scale=1.0 / sc, u_xs_specout=1.0 if specout else 0.0)
    app.set_lookdev_light("key", size=0.0, intensity=base_int * sc)
    acc, mask, inv = None, None, None
    try:
        for k, d in enumerate(dirs):
            aim(app, d)
            got = np.asarray(app.viewport.lookdev_frame()["u_ld_light_dir"][0])
            if not np.allclose(got, d, atol=1e-5):
                raise RuntimeError(f"key aimed at {d}, frame has {got}")
            if assigned is not None:
                sub = assigned[k]
                st["u_xs_dirs"] = [tuple(x) for x in sub] + [(0.0, 0.0, 1.0)] * (spec_glsl.MAX_DIRS - len(sub))
            elif local:  # M directions on the render's own cell (a cap of 1/N of the disc around its direction)
                from viewport import eye_optics as eo

                sub = eo.cap_directions(d, math.sin(cell_rho(size, count)), m)
                st["u_xs_dirs"] = [tuple(x) for x in sub] + [(0.0, 0.0, 1.0)] * (spec_glsl.MAX_DIRS - len(sub))
            elif fine is not None:
                sub = fine[k::count][:m]
                st["u_xs_dirs"] = [tuple(x) for x in sub] + [(0.0, 0.0, 1.0)] * (spec_glsl.MAX_DIRS - len(sub))
            else:
                st["u_xs_dirs"] = [tuple(d)] * spec_glsl.MAX_DIRS
            eyes.invalidate_stored(app)
            img, mk = capture.render(window, app)
            acc = img if acc is None else acc + img
            mask = mk if mask is None else (mask | mk)
            if acc8 is not None:
                lin = pm.untone(pm.srgb_decode(display(img, mk).astype(np.float64) / 255.0))
                inv = lin if inv is None else inv + lin
    finally:
        eyes.state.update(centre=None)
        st.update(spec_glsl.defaults() | {"u_xs_rnoise": st["u_xs_rnoise"]})
        app.set_lookdev_light("key", size=size, intensity=base_int)
        aim(app, key0)
    if acc8 is not None:
        acc8.append(inv / len(dirs))
    return acc / len(dirs), mask, len(dirs)


def lo_sin_max() -> float:
    from viewport.lookdev_shaders import AREA_SIN_MAX

    return AREA_SIN_MAX


def cell_rho(size: float, n: int) -> float:
    s = size * lo_sin_max()
    omega = 2.0 * math.pi * (1.0 - math.sqrt(1.0 - s * s)) / n
    return math.acos(max(1.0 - omega / (2.0 * math.pi), -1.0))


# -- images ---------------------------------------------------------------------------------------------------------------

def display(img, mask):
    import run_compare as rc

    return rc.display(img, mask)


def spec_display(img, mask, peak):
    """The isolated key highlight for the eye: x = 3 x linear / peak (peak = REF's 99.9th percentile on the skin, one
    per set), Reinhard x / (1 + x) - so the peak sits at 0.75 and nothing clips - then sRGB-like gamma 2.2, 8 bit."""
    out = np.zeros(img.shape)
    x = 3.0 * np.maximum(img[mask], 0.0) / peak
    out[mask] = (x / (1.0 + x)) ** (1 / 2.2)
    return np.clip(np.round(out * 255.0), 0, 255).astype(np.uint8)


def label(img, text):
    from PIL import Image, ImageDraw

    im = Image.fromarray(img)
    dr = ImageDraw.Draw(im)
    dr.rectangle((0, 0, 8 + 7 * len(text), 16), fill=(0, 0, 0))
    dr.text((4, 2), text, fill=(255, 255, 255))
    return np.asarray(im)


def main(argv=None) -> int:
    args = parse_args(argv)
    out = Path(args.out)
    (out / "frames").mkdir(parents=True, exist_ok=True)
    lines = []

    def log(t):
        print(t, flush=True)
        lines.append(t)

    from pyglet import gl  # noqa: F401
    from drag_cost._paths import source_state

    import eyes
    import run_compare as rc

    log(f"skin specular study, {args.size[0]}x{args.size[1]}, REF {args.ref} / {args.ref_large} point directions")
    log(f"Source: {source_state()}")
    window, app, plain = setup(args.size)
    skin_obj = next(app.scene.objects[o] for o in skin_ids(app) if app.scene.objects[o].name.startswith("Gollum"))
    saved_rough = float(skin_obj.look.roughness) if skin_obj.look is not None else 0.65
    log(f"skin look as saved: {skin_obj.look.to_dict() if skin_obj.look is not None else None}")
    results = {}
    luma = np.array([0.2126, 0.7152, 0.0722])
    try:
        for view in args.views:
            import compare as cmp

            cmp.set_camera(app, "gollum", view)
            for mat in args.materials:
                set_material(app, mat, saved_rough)
                rc.settle(window, app, plain)
                skin, cornea, sclera = eyes.kinds(window, app, plain)
                grid, sgrid, dgrid, zgrid, box, zbox = [], [], [], [], None, None
                for size in args.sizes:
                    t0 = time.perf_counter()
                    app.set_lookdev_light("key", size=size)
                    rc.settle(window, app, plain)
                    key0 = central_key(app)
                    ref_n = args.ref if size <= 0.45 else args.ref_large
                    full, spec, renders = {}, {}, {}
                    for name in args.variants + ("REF",):
                        acc8 = [] if name == "Stufe3" else None
                        img, mask, cnt = render_variant(window, app, plain, key0, size, name, ref_n, False, acc8)
                        if acc8:
                            full["Stufe3-acc"] = (acc8[0], mask)
                        simg, smask, _ = render_variant(window, app, plain, key0, size, name, ref_n, True)
                        simg[~skin] = 0.0
                        full[name], spec[name], renders[name] = (img, mask), simg, cnt
                    rmask = full["REF"][1]
                    smask = skin & rmask
                    sref = spec["REF"]
                    slum = sref @ luma
                    peak = float(np.percentile(slum[smask], 99.9)) if smask.any() else 1.0
                    # the highlight region: where REF's key specular is above 10 % of its peak
                    hl = smask & (slum > 0.1 * peak)
                    key = f"{view}/{mat}/size {size:g}"
                    results[key] = {}
                    ref8 = display(*full["REF"])
                    names = list(args.variants) + (["Stufe3-acc"] if "Stufe3-acc" in full else [])
                    for name in names:
                        d8 = display(*full[name])
                        dl = (d8.astype(float) - ref8.astype(float)) @ luma
                        sl = (spec.get(name, spec["Stufe3"] if name == "Stufe3-acc" else None) - sref) @ luma
                        results[key][name] = {
                            "renders": renders.get(name, renders.get("Stufe3")),
                            "mae_skin": float(np.mean(np.abs(dl[smask]))),
                            "p99_skin": float(np.percentile(np.abs(dl[smask]), 99)),
                            "spec_rmse_pct": float(100 * np.sqrt(np.mean(sl[hl] ** 2)) / peak) if hl.any() else 0.0,
                            "spec_p99_pct": float(100 * np.percentile(np.abs(sl[hl]), 99) / peak) if hl.any() else 0.0,
                            "spec_energy": float((spec.get(name, spec["Stufe3"]) @ luma)[smask].sum()
                                                 / max(slum[smask].sum(), 1e-12)),
                        }
                    log(f"{key}  ({time.perf_counter() - t0:.0f} s; highlight pixels {int(hl.sum())}, REF {ref_n})")
                    for name in names:
                        r = results[key][name]
                        log(f"    {name:<11} renders {r['renders']:4d}  skin mae {r['mae_skin']:5.2f} p99 {r['p99_skin']:5.1f}"
                            f" /255   key-spec rmse {r['spec_rmse_pct']:5.1f} % p99 {r['spec_p99_pct']:5.1f} %"
                            f"  energy {r['spec_energy']:.3f}")
                    if box is None:
                        box = rc.crop_box(rmask)
                        # the zoom: the 48-px block with the most highlight pixels (the broadest highlight)
                        b = 48
                        hh_, ww_ = hl.shape
                        blocks = hl[: hh_ // b * b, : ww_ // b * b].reshape(hh_ // b, b, ww_ // b, b).sum(axis=(1, 3))
                        by, bx = np.unravel_index(int(np.argmax(blocks)), blocks.shape)
                        cy, cx = by * b + b // 2, bx * b + b // 2
                        hh = max(40, args.size[1] // 8)
                        zbox = (max(cy - hh, 0), min(cy + hh, hh_), max(cx - hh, 0), min(cx + hh, ww_))
                    tag = f"{view}_{mat}_s{int(round(size * 100)):03d}"
                    cols = list(args.variants) + ["REF"]
                    row, srow, drow, zrow = [], [], [], []
                    for c in cols:
                        im8 = display(*full[c])
                        s8 = spec_display(spec[c], skin, peak)
                        rc.write_png(out / "frames" / f"{tag}_{c}.png", rc.crop(im8, box))
                        rc.write_png(out / "frames" / f"{tag}_{c}_spec.png", rc.crop(s8, box))
                        row.append(label(rc.crop(im8, box), f"{c} s{size:g}"))
                        srow.append(label(rc.crop(s8, box), f"{c} s{size:g}"))
                        z = rc.crop(im8, zbox)
                        zs = rc.crop(s8, zbox)
                        zrow.append(label(np.concatenate([np.repeat(np.repeat(z, 2, 0), 2, 1),
                                                          np.repeat(np.repeat(zs, 2, 0), 2, 1)], axis=0), c))
                        if c != "REF":
                            drow.append(label(rc.diff_map(rc.crop(im8, box), rc.crop(ref8, box), rc.crop(rmask, box)), c))
                    grid.append(row)
                    sgrid.append(srow)
                    dgrid.append(drow)
                    zgrid.append(zrow)
                mtag = f"{view}_{mat}"
                rc.write_png(out / f"sheet_{mtag}.png", rc.sheet(grid))
                rc.write_png(out / f"spec_{mtag}.png", rc.sheet(sgrid))
                rc.write_png(out / f"diff_{mtag}.png", rc.sheet(dgrid))
                rc.write_png(out / f"zoom_{mtag}.png", rc.sheet(zgrid))
                (out / "metrics.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    finally:
        import spec_glsl

        spec_glsl.uninstall(app)
        eyes.uninstall(app)
        cmp.pg.uninstall()
        cmp.ag.uninstall()
        app.close_lookdev()
        window.close()
    (out / "metrics.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    names = args.variants
    log("Summary (mean over sets): skin mae /255, key-spec rmse % of peak, energy")
    for nme in names:
        vals = [r[nme] for r in results.values()]
        log(f"  {nme:<11} {np.mean([v['mae_skin'] for v in vals]):6.2f}  {np.mean([v['spec_rmse_pct'] for v in vals]):6.1f} %"
            f"  {np.mean([v['spec_energy'] for v in vals]):.3f}")
    (out / "log.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
