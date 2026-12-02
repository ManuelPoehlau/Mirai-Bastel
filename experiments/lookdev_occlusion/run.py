"""Fill / rim / environment occlusion on Gollum_Head_08: light breakdown, OCC_REF and two cheap candidates
(2026-12-02; reassessment 2026-12-01 §8.1 / §8.3 / Q-PR-6). Container (llvmpipe): the images are valid, no time is.

    xvfb-run -a python experiments/lookdev_occlusion/run.py                    # everything, about 10 min
    xvfb-run -a python experiments/lookdev_occlusion/run.py --quick            # 1 configuration, 128 env directions
    xvfb-run -a python experiments/lookdev_occlusion/run.py --empty            # every map empty: OCC_REF must be today

Nothing in `src/`, `tests/`, `config/` or the scene changes: the scene is only read, every studio / material change
lives in this process. The app is built as `main.py` builds it (`load_scene`: Manu's saved camera, studio, effects,
SubD level), the room on a fixed tier (Hoch, no idle refinement), eyes as saved (shown).

1. **Light breakdown** (`occ_gl.render` with term masks, linear): per view and configuration the images
   `FULL` (today), `K1` (key with S4 backscatter), `K0` (key without it), `KN` (key, its wrap excess under the plain
   lookup: no lift), `F` / `R` / `E` (fill, rim, environment = SH9 diffuse + the cube reflection). Key = `K0`,
   backscatter = `K1 - K0`, the lift = `K1 - KN`; `K1 + F + R + E = FULL` (checked per frame, logged). Configurations:
   studios „Manu“ (as saved: Dramatic, key 2.2 at 54 / 20, 4800 K, fill and rim off), „Dramatic“, „Soft Studio“
   (presets) x key size 0.16 / 0.45 x the head's wrap 0.43 (Manu's Creature Skin) / 0.
2. **OCC_REF** (`occ_math` docstring): per point (the views' pixels and the surfaces' vertices) the visibility of
   `--env` Fibonacci directions (radiance-weighted per studio content, and unweighted: the openness) and of `--light`
   directions on each fill / rim disc, from hard 2048² depth maps (`occ_gl.DepthMaps`); applied to F, R, E only.
3. **Candidates** (image only): `a` = the same visibilities at the vertices of the evaluated surfaces (SubD level as
   displayed; eyes and teeth their meshes), interpolated over the pixel's triangle; `a1` = one scalar per vertex (the
   openness) on all three terms; `b` = screen-space AO with a large radius (`--ssao`, world units), `b-mid` a smaller
   one, one scalar on all three terms.

Outputs (`--out`): `metrics.json`, `tables.md` (shares and errors, every configuration), `log.txt`, `regions_<view>.png`
(the masks over today), per region `board_<region>.png` (rows: Manu, Dramatic, Soft Studio at key 0.16 then 0.45,
wrap 0.43; columns: heute | ohne Key-Anhebung | Referenz | Kandidat a | Kandidat b), `boards_wrap0/` the same with
wrap 0, `frames/` every display image, `accum.npz` (the visibility sums, for re-analysis).
"""

from __future__ import annotations

import argparse
import dataclasses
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

import occ_gl as og  # noqa: E402
import occ_math as om  # noqa: E402

SCENE = _setup.REPO / "scenes" / "Gollum_Head_08.mirai.json"
STUDIOS = ("Manu", "Dramatic", "Soft Studio")
SIZES = (0.16, 0.45)
WRAPS = ("saved", 0.0)
VIEWS = ("manu", "face")
#: the view each region's board crops from (the one that shows it best)
BOARD_VIEW = {"nostril": "face", "eye_socket": "face", "mouth_corner": "face", "inner_ear": "manu"}
#: the views a region is measured in
REGION_VIEWS = {"inner_ear": ("manu",)}
COLUMNS = ("today", "nolift", "ref", "a", "b")
CANDIDATES = ("today", "nolift", "a", "a1", "b", "b-mid")
TERMS = ("key", "lift", "fill", "rim", "env", "back")


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--out", default=str(_HERE / "out"))
    p.add_argument("--size", type=int, nargs=2, default=(1024, 768))
    p.add_argument("--env", type=int, default=om.ENV_DIRECTIONS, help="environment directions (whole sphere)")
    p.add_argument("--light", type=int, default=om.LIGHT_DIRECTIONS, help="directions per fill / rim disc")
    p.add_argument("--map", type=int, default=2048, help="depth map size")
    p.add_argument("--ssao", type=float, nargs=2, default=(0.15, 0.06), help="SSAO radii of b and b-mid (world)")
    p.add_argument("--studios", default=",".join(STUDIOS))
    p.add_argument("--sizes", default=",".join(f"{s:g}" for s in SIZES))
    p.add_argument("--wraps", default="saved,0")
    p.add_argument("--quick", action="store_true", help="Manu / 0.16 / saved wrap, 128 env, 16 per disc")
    p.add_argument("--empty", action="store_true", help="every depth map empty (the zero-occluder check)")
    a = p.parse_args(argv)
    if a.quick:
        a.env, a.light, a.studios, a.sizes, a.wraps = 128, 16, "Manu", "0.16", "saved"
    a.studios = tuple(s for s in a.studios.split(",") if s)
    a.sizes = tuple(float(s) for s in a.sizes.split(","))
    a.wraps = tuple("saved" if w == "saved" else float(w) for w in a.wraps.split(","))
    return a


# -- the app's state ---------------------------------------------------------------------------------------------------

def set_camera(app, view: str, saved: dict) -> None:
    from drag_cost.probe_lookdev import set_view
    from mirai import view_state

    if view == "manu":
        view_state._apply_camera(app, saved)
        app.viewport.on_camera_changed()
        app.update_viewport(0.0)
    else:
        set_view(app, view)


def set_studio(app, name: str, saved_state) -> None:
    if name == "Manu":
        app._set_lookdev_studio_state(saved_state)
    else:
        app.set_lookdev_studio_preset(name)


def head(app):
    return app.scene.edit_object


def set_head_wrap(app, wrap: float) -> None:
    obj = head(app)
    app.select_objects([obj.id])
    app.set_lookdev_material_values(wrap=float(wrap))
    app.select_objects([])


def studio_of(name: str, saved_state):
    from mirai.lookdev_presets import preset

    return saved_state if name == "Manu" else dataclasses.replace(preset(name), effects=saved_state.effects)


# -- G-buffers ---------------------------------------------------------------------------------------------------------

def gbuffer(window, app, capture) -> dict:
    pos, mask = og.render(window, app, capture, og.Patch(gbuffer="pos"))
    nrm, _ = og.render(window, app, capture, og.Patch(gbuffer="nrm"))
    mat, _ = og.render(window, app, capture, og.Patch(gbuffer="mat"))
    kind = np.rint(pos[..., 3]).astype(int)
    valid = mask & ((kind == 1) | (kind == 2))
    n = nrm[..., :3]
    n = n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-12)
    ys, xs = np.where(valid)
    store = app.viewport.render_mesh.store
    cam = list(store.uniform_data("camera_uniforms"))
    return {"pos": pos[..., :3], "nrm": n, "kind": kind, "valid": valid, "mask": mask, "ys": ys, "xs": xs,
            "prim": np.rint(mat[..., 3]).astype(np.int64), "view": cam[:16], "proj": cam[16:32]}


def wrap_scalar(window, app, capture, g: dict) -> np.ndarray:
    """The pixels' wrap luminance (skin: the material's / region slot's u_wrap; eye: 0) under the current material."""
    mat, _ = og.render(window, app, capture, og.Patch(gbuffer="mat"))
    w = mat[..., :3] @ om.LUMA
    w = np.where(g["kind"] == 1, w, 0.0)
    return w[g["ys"], g["xs"]]


# -- the visibility sums -----------------------------------------------------------------------------------------------

def env_radiance(dirs, state) -> np.ndarray:
    """Luminance of the studio's radiance toward world `dirs` (a soft lobe, `ENV_WEIGHT_ROUGHNESS`)."""
    from viewport import lookdev_optics as lo

    frame = lo.studio_frame(state)
    local = dirs @ frame  # world -> studio (frame's columns are the studio axes in the world)
    return np.maximum(lo.ld_studio(local, om.ENV_WEIGHT_ROUGHNESS, state.studio) @ om.LUMA, 0.0) \
        * float(state.env_intensity)


def light_sets(studios, saved_state, count: int) -> dict:
    """(studio, light) -> world directions on its disc, for every fill / rim that is on."""
    from viewport import lookdev_optics as lo

    out = {}
    for name in studios:
        state = studio_of(name, saved_state)
        dirs = lo.light_directions(state)
        for i, which in ((1, "fill"), (2, "rim")):
            light = state.lights()[i]
            if light.on and light.intensity > 0:
                out[(name, which)] = om.disc_directions(dirs[i], light.size, count)
    return out


def accumulate(maps, points, normals, env_dirs, contents: dict, lights: dict, empty: bool, log) -> dict:
    """The visibility sums per point: `open` (cosine), `env:<content>` (cosine x radiance), `<studio>/<light>`
    (Lambert over the disc)."""
    n = len(points)
    acc = {"open": om.Accum.zeros(n)}
    acc.update({f"env:{c}": om.Accum.zeros(n) for c in contents})
    acc.update({f"{s}/{l}": om.Accum.zeros(n) for s, l in lights})
    t0 = time.perf_counter()
    jobs = [("env", j, d) for j, d in enumerate(env_dirs)]
    jobs += [((s, l), j, d) for (s, l), dirs in lights.items() for j, d in enumerate(dirs)]
    for k, (what, j, d) in enumerate(jobs):
        depth, vp = maps.render(d, empty=empty)
        vis = og.visibility(depth, vp, points, normals, d, maps.texel)
        cos = np.maximum(normals @ d, 0.0)
        if what == "env":
            acc["open"].add(cos, vis)
            for c, radiance in contents.items():
                acc[f"env:{c}"].add(cos * radiance[j], vis)
        else:
            acc[f"{what[0]}/{what[1]}"].add(cos, vis)
        if (k + 1) % 128 == 0:
            log(f"    maps {k + 1}/{len(jobs)} ({time.perf_counter() - t0:.0f} s)")
    return acc


# -- one configuration -------------------------------------------------------------------------------------------------

def term_images(window, app, capture) -> dict:
    r = lambda patch, mask=(1, 1, 1, 1): og.render(window, app, capture, patch, mask)[0][..., :3]  # noqa: E731
    full = r(og.Patch())
    k1 = r(og.Patch(), (1, 0, 0, 0))
    k0 = r(og.Patch(back=0.0), (1, 0, 0, 0))
    kn = r(og.Patch(nolift=True), (1, 0, 0, 0))
    fill = r(og.Patch(), (0, 1, 0, 0))
    rim = r(og.Patch(), (0, 0, 1, 0))
    env = r(og.Patch(), (0, 0, 0, 1))
    og.use(app, og.Patch())
    return {"full": full, "key": k0, "back": k1 - k0, "lift": k1 - kn, "kn": kn, "k1": k1, "fill": fill, "rim": rim,
            "env": env}


def visibilities(g: dict, sl: slice, acc: dict, studio: str, content: str, lights: dict, wrap) -> dict:
    """V_fill / V_rim / V_env per valid pixel of the view from the sums of the points `sl`."""
    n = g["nrm"][g["ys"], g["xs"]]
    v_open = acc["open"].num[sl], acc["open"].den[sl]
    v_open = om.ratio(*v_open)
    env = acc[f"env:{content}"]
    out = {"env": om.ratio(env.num[sl], env.den[sl])}
    for which in ("fill", "rim"):
        key = (studio, which)
        if key not in lights:
            out[which] = np.ones(len(n))
            continue
        sa, sb = om.light_weights(n, wrap, lights[key])
        a = acc[f"{studio}/{which}"]
        out[which] = om.light_visibility(om.ratio(a.num[sl], a.den[sl]), sa, v_open, sb)
    out["open"] = v_open
    return out


def vertex_visibilities(g: dict, loc, surfs, vsl: list, acc: dict, studio: str, content: str, lights: dict,
                        wrap) -> tuple[dict, dict]:
    """Candidate a (per-term) and a1 (the openness on all three): the vertex sums interpolated over each pixel's
    triangle, then the same ratios as REF (the Lambert / wrap split with the pixel's own normal and wrap)."""
    which, weights, prims = loc
    n = g["nrm"][g["ys"], g["xs"]]

    def interp(name):
        num = [acc[name].num[s] for s in vsl]
        den = [acc[name].den[s] for s in vsl]
        both = [np.stack([a, b], -1) for a, b in zip(num, den)]
        v = om.interpolate(both, which, weights, prims, surfs)
        return om.ratio(v[:, 0], v[:, 1])

    v_open = interp("open")
    a = {"env": interp(f"env:{content}")}
    for w in ("fill", "rim"):
        key = (studio, w)
        if key not in lights:
            a[w] = np.ones(len(n))
            continue
        sa, sb = om.light_weights(n, wrap, lights[key])
        a[w] = om.light_visibility(interp(f"{studio}/{w}"), sa, v_open, sb)
    a1 = {w: v_open for w in ("fill", "rim", "env")}
    return a, a1


def to_image(values, g: dict, fill: float = 1.0) -> np.ndarray:
    out = np.full(g["valid"].shape, fill)
    out[g["ys"], g["xs"]] = values
    return out


# -- images ------------------------------------------------------------------------------------------------------------

def display(linear, mask) -> np.ndarray:
    from run_compare import display as rc_display

    return rc_display(linear, mask)


def write_png(path: Path, rgb) -> None:
    from run_compare import write_png as rc_write

    rc_write(path, rgb)


def box_of(mask, pad: float = 0.35, square: bool = True) -> tuple:
    ys, xs = np.where(mask)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    cy, cx = (y0 + y1) / 2, (x0 + x1) / 2
    hh, hw = (y1 - y0) / 2 * (1 + pad), (x1 - x0) / 2 * (1 + pad)
    if square:
        hh = hw = max(hh, hw, 40)
    h, w = mask.shape
    return (int(max(cy - hh, 0)), int(min(cy + hh, h)), int(max(cx - hw, 0)), int(min(cx + hw, w)))


def outline(img, mask, colour=(80, 220, 120)) -> np.ndarray:
    edge = mask & ~(np.roll(mask, 1, 0) & np.roll(mask, -1, 0) & np.roll(mask, 1, 1) & np.roll(mask, -1, 1))
    out = img.copy()
    out[edge] = colour
    return out


def fit(img, target: int = 240) -> np.ndarray:
    """Nearest-neighbour scale so the longer side is about `target` (integer factors up, strides down)."""
    side = max(img.shape[:2])
    if side < target:
        k = max(1, int(round(target / side)))
        return np.repeat(np.repeat(img, k, 0), k, 1)
    k = int(math.ceil(side / (target * 1.5)))
    return img[::k, ::k] if k > 1 else img


def sheet(rows, gap: int = 4) -> np.ndarray:
    h = max(i.shape[0] for r in rows for i in r)
    w = max(i.shape[1] for r in rows for i in r)
    out = np.full((len(rows) * (h + gap) - gap, len(rows[0]) * (w + gap) - gap, 3), 12, np.uint8)
    for i, row in enumerate(rows):
        for j, img in enumerate(row):
            out[i * (h + gap):i * (h + gap) + img.shape[0], j * (w + gap):j * (w + gap) + img.shape[1]] = img
    return out


# -- the run -----------------------------------------------------------------------------------------------------------

def main(argv=None) -> int:
    args = parse_args(argv)
    out = Path(args.out)
    (out / "frames").mkdir(parents=True, exist_ok=True)
    lines = []

    def log(text):
        print(text, flush=True)
        lines.append(text)

    from drag_cost._paths import source_state
    from mirai import view_state

    log(f"lookdev_occlusion run, {args.size[0]}x{args.size[1]}, env {args.env}, light {args.light} per disc, "
        f"map {args.map}², SSAO {args.ssao}, empty maps {args.empty}")
    log(f"Source: {source_state()}")
    og.install()
    window, app = og.build_app(SCENE, tuple(args.size))
    capture = og.Capture(window.get_framebuffer_size())
    og.prepare(window, app, capture)
    saved_state = app.lookdev.studio
    saved_camera = view_state.camera_fields(app.camera)
    saved_wrap = float(head(app).look.wrap)
    log(f"saved studio: key {saved_state.key}, fill on {saved_state.fill.on}, rim on {saved_state.rim.on}, "
        f"effects {saved_state.effects}; head wrap {saved_wrap:.3f}; surface "
        f"{'SubD' if app.viewport.surface_render_mesh is not None else 'cage'}")

    # G-buffers and the points
    gbs = {}
    for view in VIEWS:
        set_camera(app, view, saved_camera)
        gbs[view] = gbuffer(window, app, capture)
        log(f"view {view}: {len(gbs[view]['ys'])} object pixels ({int((gbs[view]['kind'] == 2).sum())} eye)")
    set_camera(app, "manu", saved_camera)
    surfs = og.surfaces(app)
    for s in surfs:
        log(f"surface {s.name}: {len(s.positions)} vertices, {int((s.triangles[:, 0] >= 0).sum())} triangles"
            f"{' (eye)' if s.eye else ''}")
    points, normals, slices, offset = [], [], {}, 0
    for view, g in gbs.items():
        k = len(g["ys"])
        points.append(g["pos"][g["ys"], g["xs"]])
        normals.append(g["nrm"][g["ys"], g["xs"]])
        slices[view] = slice(offset, offset + k)
        offset += k
    vsl = []
    for s in surfs:
        points.append(s.positions)
        normals.append(s.normals)
        vsl.append(slice(offset, offset + len(s.positions)))
        offset += len(s.positions)
    points, normals = np.concatenate(points), np.concatenate(normals)
    locs = {}
    for view, g in gbs.items():
        p = g["pos"][g["ys"], g["xs"]]
        prim = g["prim"][g["ys"], g["xs"]]
        which, weights, dist = om.locate(p, prim, surfs)
        locs[view] = (which, weights, prim)
        log(f"view {view}: candidate a - pixels on a triangle {np.mean(which >= 0) * 100:.2f} %, plane distance "
            f"median {np.median(dist[which >= 0]):.2e}, 99 % {np.percentile(dist[which >= 0], 99):.2e}")

    # the sums
    env_dirs = om.fibonacci_sphere(args.env)
    contents = {}
    for name in args.studios:
        state = studio_of(name, saved_state)
        key = "Dramatic" if state.studio == studio_of("Dramatic", saved_state).studio else name
        contents.setdefault(key, env_radiance(env_dirs, state))
    content_of = {name: ("Dramatic" if studio_of(name, saved_state).studio
                         == studio_of("Dramatic", saved_state).studio else name) for name in args.studios}
    lights = light_sets(args.studios, saved_state, args.light)
    log(f"env contents {list(contents)}; discs {[f'{s}/{l}' for s, l in lights]}")
    maps = og.DepthMaps(args.map)
    log(f"depth maps over a sphere of radius {maps.radius:.3f} (texel {maps.texel:.2e}); casters "
        f"{len(maps.casters)} skins + {len(maps.eyes)} eyes")
    t0 = time.perf_counter()
    acc = accumulate(maps, points, normals, env_dirs, contents, lights, args.empty, log)
    log(f"visibility sums: {time.perf_counter() - t0:.0f} s for {args.env + sum(len(d) for d in lights.values())} "
        f"maps x {len(points)} points")
    np.savez_compressed(out / "accum.npz", **{f"{k}.num": a.num for k, a in acc.items()},
                        **{f"{k}.den": a.den for k, a in acc.items()})
    maps.release()

    # SSAO per view (geometry only: once)
    ao = {view: {name: om.ssao(g["pos"], g["nrm"], g["valid"], g["view"], g["proj"], r)
                 for name, r in (("b", args.ssao[0]), ("b-mid", args.ssao[1]))} for view, g in gbs.items()}
    masks = {view: om.region_masks(g["pos"], g["valid"]) for view, g in gbs.items()}
    for view in masks:  # a region counts only in the views that show it (the front close-up shows no inner ear)
        for name, views in REGION_VIEWS.items():
            if view not in views:
                masks[view][name] = np.zeros_like(masks[view][name])
    for view, m in masks.items():
        log(f"view {view}: region pixels " + ", ".join(f"{k} {int(v.sum())}" for k, v in m.items()))

    results, boards = {}, {}
    check = []
    for studio in args.studios:
        set_studio(app, studio, saved_state)
        for size in args.sizes:
            app.set_lookdev_light("key", size=size)
            for wrap in args.wraps:
                wrap_value = saved_wrap if wrap == "saved" else wrap
                set_head_wrap(app, wrap_value)
                og.settle(window, app, capture)
                cfg = f"{studio}/key {size:g}/wrap {wrap_value:.2f}"
                t1 = time.perf_counter()
                for view, g in gbs.items():
                    set_camera(app, view, saved_camera)
                    terms = term_images(window, app, capture)
                    w = wrap_scalar(window, app, capture, g)
                    valid = g["valid"]
                    s_sum = terms["k1"] + terms["fill"] + terms["rim"] + terms["env"]
                    check.append(float(np.abs(s_sum - terms["full"])[valid].max()))
                    v_ref = visibilities(g, slices[view], acc, studio, content_of[studio], lights, w)
                    v_a, v_a1 = vertex_visibilities(g, locs[view], surfs, vsl, acc, studio, content_of[studio],
                                                    lights, w)
                    occ = {t: terms[t] for t in om.OCCLUDED_TERMS}
                    images = {
                        "today": terms["full"],
                        "nolift": terms["full"] - terms["k1"] + terms["kn"],
                        "ref": om.compose(terms["full"], occ, {t: to_image(v_ref[t], g) for t in om.OCCLUDED_TERMS}),
                        "a": om.compose(terms["full"], occ, {t: to_image(v_a[t], g) for t in om.OCCLUDED_TERMS}),
                        "a1": om.compose(terms["full"], occ, {t: to_image(v_a1[t], g) for t in om.OCCLUDED_TERMS}),
                        "b": om.compose(terms["full"], occ, {t: ao[view]["b"] for t in om.OCCLUDED_TERMS}),
                        "b-mid": om.compose(terms["full"], occ, {t: ao[view]["b-mid"] for t in om.OCCLUDED_TERMS}),
                    }
                    shown = {k: display(v, valid) for k, v in images.items()}
                    tag = f"{studio.replace(' ', '')}_k{int(round(size * 100)):03d}_w{int(round(wrap_value * 100)):03d}_{view}"
                    for k, img in shown.items():
                        write_png(out / "frames" / f"{tag}_{k}.png", img)
                    entry = results.setdefault(cfg, {}).setdefault(view, {})
                    entry["V_mean"] = {t: float(np.mean(v_ref[t])) for t in ("fill", "rim", "env", "open")}
                    for region, m in {"head": valid, **masks[view]}.items():
                        if not m.any():
                            continue
                        e = entry.setdefault(region, {})
                        e["shares"] = om.shares({t: terms[t] for t in TERMS}, terms["full"], m)
                        e["lum"] = float(om.luminance(terms["full"])[m].sum())
                        e["errors"] = {c: om.region_metrics(shown[c], shown["ref"], shown["today"], m)
                                       for c in CANDIDATES}
                    boards.setdefault((wrap, view), {})[(studio, size)] = shown
                log(f"{cfg} ({time.perf_counter() - t1:.0f} s)")
                for view in gbs:
                    for region in ("head", *masks[view]):
                        e = results[cfg][view].get(region)
                        if e is None:
                            continue
                        sh = e["shares"]
                        er = e["errors"]
                        log(f"    {view:<5} {region:<13} key {sh['key'] * 100:5.1f} % (lift {sh['lift'] * 100:4.1f}) "
                            f"fill {sh['fill'] * 100:4.1f} rim {sh['rim'] * 100:4.1f} env {sh['env'] * 100:5.1f} "
                            f"back {sh['back'] * 100:4.1f} | mae vs REF: "
                            + " ".join(f"{c} {er[c]['mae']:4.1f}" for c in CANDIDATES)
                            + f" | REF darkens {er['today']['drop_ref']:4.1f}/255")
    set_head_wrap(app, saved_wrap)
    log(f"term sum check: max |K1 + F + R + E - FULL| on object pixels = {max(check):.2e}")
    if args.empty:
        worst = max(abs(results[c][v][r]["errors"]["today"]["mae"]) for c in results for v in results[c]
                    for r in results[c][v] if r != "V_mean")
        log(f"empty maps: OCC_REF vs today, largest region mae {worst:.3f}/255")

    # region overviews and boards
    write_overviews(out, gbs, masks, boards, args)
    write_boards(out, gbs, masks, boards, args)
    write_tables(out, results, args)
    (out / "metrics.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    (out / "log.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    capture.release()
    og.uninstall()
    window.close()
    return 0


def write_overviews(out: Path, gbs, masks, boards, args) -> None:
    colours = {"nostril": (255, 80, 80), "eye_socket": (80, 160, 255), "mouth_corner": (255, 210, 60),
               "inner_ear": (120, 255, 120)}
    for view, g in gbs.items():
        shown = boards[(args.wraps[0], view)][(args.studios[0], args.sizes[0])]["today"].astype(np.float64)
        for name, m in masks[view].items():
            shown[m] = shown[m] * 0.55 + np.array(colours[name]) * 0.45
        write_png(out / f"regions_{view}.png", np.clip(shown, 0, 255).astype(np.uint8))


def write_boards(out: Path, gbs, masks, boards, args) -> None:
    for wrap in args.wraps:
        folder = out if wrap == args.wraps[0] else out / f"boards_wrap{int(round(float(wrap) * 100)):03d}"
        folder.mkdir(parents=True, exist_ok=True)
        for region, view in BOARD_VIEW.items():
            m = masks[view][region]
            if not m.any():
                continue
            box = box_of(m)
            rows = []
            for size in args.sizes:
                for studio in args.studios:
                    shown = boards[(wrap, view)][(studio, size)]
                    row = []
                    for j, c in enumerate(COLUMNS):
                        crop = shown[c][box[0]:box[1], box[2]:box[3]]
                        if j == 0:
                            crop = outline(crop, m[box[0]:box[1], box[2]:box[3]])
                        row.append(fit(crop))
                    rows.append(row)
            write_png(folder / f"board_{region}.png", sheet(rows))


def write_tables(out: Path, results: dict, args) -> None:
    from occ_math import REGIONS

    labels = {"head": "ganzer Kopf", **{r.name: r.label for r in REGIONS}}
    md = ["# lookdev_occlusion - Tabellen (generiert von run.py)", ""]
    md += ["## Anteile an der Luminanz (linear), beide Ansichten zusammen", "",
           "| Konfiguration | Region | Key | davon Anhebung | Fill | Rim | Umgebung | Backscatter |",
           "|---|---|---:|---:|---:|---:|---:|---:|"]
    for cfg, views in results.items():
        for region in ("head", "nostril", "eye_socket", "mouth_corner", "inner_ear"):
            parts = [views[v][region] for v in views if region in views[v]]
            if not parts:
                continue
            lum = sum(p["lum"] for p in parts)
            sh = {t: sum(p["shares"][t] * p["lum"] for p in parts) / lum for t in TERMS}
            md.append(f"| {cfg} | {labels[region]} | {sh['key'] * 100:.1f} % | {sh['lift'] * 100:.1f} % | "
                      f"{sh['fill'] * 100:.1f} % | {sh['rim'] * 100:.1f} % | {sh['env'] * 100:.1f} % | "
                      f"{sh['back'] * 100:.1f} % |")
    md += ["", "## Fehler gegen OCC_REF (Luminanz, 0-255; mae / Vorzeichen-Mittel; Reichweite = Anteil der "
           "Abdunklung der Referenz, den das Bild trifft)", "",
           "| Konfiguration | Ansicht | Region | REF dunkelt ab | heute | ohne Anhebung | a | a1 | b | b-mid |",
           "|---|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for cfg, views in results.items():
        for view, regions in views.items():
            for region in ("head", "nostril", "eye_socket", "mouth_corner", "inner_ear"):
                e = regions.get(region)
                if e is None:
                    continue
                er = e["errors"]

                def cell(c):
                    m = er[c]
                    reach = "–" if m["reach"] is None else f"{m['reach'] * 100:.0f} %"
                    return f"{m['mae']:.1f} / {m['bias']:+.1f} ({reach})"
                md.append(f"| {cfg} | {view} | {labels[region]} | {er['today']['drop_ref']:.1f} | "
                          + " | ".join(cell(c) for c in CANDIDATES) + " |")
    (out / "tables.md").write_text("\n".join(md) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
