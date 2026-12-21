"""AD-040 §15.17 image check: the production fill / rim occlusion of Stage-3 samples on the Gollum heads (container,
llvmpipe: the images count, no time does).

For each scene, view and studio the room's Maximal idle configuration (`lookdev_quality.resolve`, refinement on) is
refined to its full sample count twice - without (`LookdevPass.occlusion = False`, the dev switch) and with the
occlusion - and read back as the room composites it. Sheets: „ohne | mit | Differenz ×4“ per row (blue = darker with
occlusion), and `metrics.json` (per image: pixels darker by > 2 / > 8 / 255, the mean change on the object, and any
pixel brighter by > 2 / 255, which must stay 0).

    xvfb-run -a python experiments/lookdev_occlusion/stage3_check.py            # about 10 min
    xvfb-run -a python experiments/lookdev_occlusion/stage3_check.py --quick    # one row

Scenes: `Gollum_Head_08` (Manu's LookDev scene, views „manu“ and „face“) and `Gollum_Head_09_angry_test` (loads with
the jaw open: the mouth's interior, view „face“). Studios: Manu's saved one, Dramatic, Soft Studio. Nothing in `src/`
changes; the app is built as `main.py` builds it (`occ_gl.build_app`).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (ROOT / "src", ROOT / "experiments", ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import numpy as np  # noqa: E402

SCENES = {"Gollum_Head_08": ("manu", "face"), "Gollum_Head_09_angry_test": ("face",)}
STUDIOS = ("Manu", "Dramatic", "Soft Studio")


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(HERE / "out_stage3"))
    ap.add_argument("--size", default="768x576")
    ap.add_argument("--quick", action="store_true")
    return ap.parse_args(argv)


def read_window(w: int, h: int) -> np.ndarray:
    from pyglet import gl

    gl.glFinish()
    buf = (gl.GLubyte * (w * h * 3))()
    gl.glPixelStorei(gl.GL_PACK_ALIGNMENT, 1)
    gl.glReadPixels(0, 0, w, h, gl.GL_RGB, gl.GL_UNSIGNED_BYTE, buf)
    return np.frombuffer(bytes(buf), np.uint8).reshape(h, w, 3)[::-1].copy()


def refined(window, app, size, occlusion: bool) -> tuple[np.ndarray, int]:
    """The Maximal mean as the room composites it, after all its samples; (image, samples)."""
    from pyglet import gl

    from viewport import lookdev_quality as lq

    vp = app.viewport
    passes = vp.lookdev_pass
    passes.occlusion = occlusion
    vp._occ_sample_cache = None
    if passes.accum is not None:
        passes.accum.key = None  # the mean's key does not hold the dev switch
    key_size = float(vp.lookdev_frame()["u_ld_light_size"][0])
    config = lq.resolve("hoch", vp.lookdev_effects(), passes.feature_report(), refine=True, state=lq.REFINE,
                        idle_tier="maximal", key_size=key_size)
    w, h = size
    image = None
    for _ in range(config.samples + 1):
        window.switch_to()
        app.update_viewport(0.0)
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
        gl.glViewport(0, 0, w, h)
        gl.glClearColor(0.0, 0.0, 0.0, 1.0)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        vp.sync()
        vp.set_lookdev_config(config, key=vp.lookdev_signature((w, h), ("check",)), sample=True)
        vp._render_meshes()
        image = read_window(w, h)
    n = passes.accum.n if passes.accum is not None else 0
    if n != config.samples:
        raise RuntimeError(f"refinement stopped at {n} of {config.samples}")
    return image, n


def diff_image(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    d = (b.astype(float) - a.astype(float)).mean(axis=2) * 4.0
    out = np.full(a.shape, 255.0)
    out[..., 0] -= np.clip(-d, 0, 255)  # darker: blue
    out[..., 1] -= np.clip(np.abs(d), 0, 255)
    out[..., 2] -= np.clip(d, 0, 255)   # brighter: red
    return out.clip(0, 255).astype(np.uint8)


def label(img: np.ndarray, text: str) -> np.ndarray:
    from PIL import Image, ImageDraw

    im = Image.fromarray(img)
    ImageDraw.Draw(im).text((8, 6), text, fill=(255, 255, 0))
    return np.asarray(im)


def main(argv=None) -> int:
    import pyglet  # noqa: F401
    from PIL import Image

    from lookdev_occlusion import occ_gl as og
    from lookdev_occlusion.run import set_camera, set_studio

    args = parse_args(argv)
    w, h = (int(v) for v in args.size.split("x"))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    metrics = {}
    for scene, views in SCENES.items():
        window, app = og.build_app(ROOT / "scenes" / f"{scene}.mirai.json", (w, h))
        capture = og.Capture((w, h))
        app.open_lookdev()
        og.settle(window, app, capture)
        from mirai import view_state

        saved_camera = view_state.camera_fields(app.camera)
        saved_state = app.lookdev.studio
        rows = []
        for view in views:
            set_camera(app, view, saved_camera)
            for studio in STUDIOS:
                set_studio(app, studio, saved_state)
                og.settle(window, app, capture)
                off, n = refined(window, app, (w, h), False)
                on, _ = refined(window, app, (w, h), True)
                d = on.astype(int) - off.astype(int)
                lum = d.mean(axis=2)
                obj = (off.max(axis=2) > 0) | (on.max(axis=2) > 0)
                name = f"{scene}_{view}_{studio.replace(' ', '_')}"
                metrics[name] = {"samples": n, "darker_2": int((lum < -2).sum()), "darker_8": int((lum < -8).sum()),
                                 "brighter_2": int((lum > 2).sum()),
                                 "mean_change_on_object": float(lum[obj].mean()) if obj.any() else 0.0,
                                 "max_darker": float(-lum.min())}
                print(name, metrics[name], flush=True)
                Image.fromarray(off).save(out / f"{name}_ohne.png")
                Image.fromarray(on).save(out / f"{name}_mit.png")
                rows.append(np.concatenate([label(off, f"{view} · {studio} · ohne Verdeckung"),
                                            label(on, "mit Verdeckung (Fill + Rim)"),
                                            label(diff_image(off, on), "Differenz x4 (blau = dunkler)")], axis=1))
                if args.quick:
                    break
            if args.quick:
                break
        Image.fromarray(np.concatenate(rows, axis=0)).save(out / f"sheet_{scene}.png")
        capture.release()
        app.viewport.lookdev_pass.release()
        window.close()
        if args.quick:
            break
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    bad = [k for k, m in metrics.items() if m["brighter_2"] > 0]
    print("brighter anywhere:", bad or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
