"""AD-049 comparison images (container, NumPy twins - the GLSL matches them, `tests/test_gl_lookdev_ltc.py`).

1. `highlight_size_<s>.png`, one per key size 0 / 0.25 / 0.45 / 1: a sphere seen head-on, the key's highlight alone (f0
   0.04, single lobe), rows roughness 0.1 / 0.2 / 0.35 / 0.6, columns
   - "vorher Arbeitsbild": the widened point lobe (`ld_lobe`, AD-040 §15.15) the interactive frame drew,
   - "vorher Fertig": the mean of 128 point highlights over the disc (A128 / B's 32 x 4, AD-040 §15.14) - the dots,
   - "neu (LTC)": `ld_ltc_direct`, the same in the working frame and after "Fertig",
   - "Referenz": the brute-force disc integral (`disc_specular_reference`, `--count` directions, default 4096),
   - "|neu - Ref| x 4".
   Each row shares one exposure (the reference's peak).
2. `ltc_residual.png`: where the LTC visibly differs from the reference (the stop point of AD-049 §6), 160² spheres
   at size 0.25 / roughness 0.6 and size 1 / roughness 0.2: vorher Arbeitsbild, neu (LTC), Referenz and the signed
   difference x 4 (red: LTC brighter, blue: darker) - the highlight's falloff toward the key's terminator and the
   grazing silhouette (the LTC is clipped at its own horizon, not the surface's).
3. `cube_<preset>.png`: a mirror sphere reading the studio cube's prefilter at roughness 1/3, 1/2 and 2/3 (cube levels
   2-4) - "vorher 64" (the sharp studio, 64 samples: the softboxes' copies), "neu 64" (filtered importance sampling,
   AD-049 E5), "neu 256" (Maximal's cube) and "Referenz 4096".

    python experiments/lookdev_area_spec/compare_images.py [--res 96] [--count 4096] [--out DIR] [--skip-cube]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from accuracy import key_dir, sphere  # noqa: E402
from viewport import lookdev_optics as lo  # noqa: E402

SIZES = (0.0, 0.25, 0.45, 1.0)
ROUGH = (0.1, 0.2, 0.35, 0.6)
KEY = (35.0, 25.0)
F0 = 0.04
LABEL = 18
GAP = 4


def tone(x: np.ndarray, peak: float) -> np.ndarray:
    y = np.maximum(x, 0.0) / max(peak, 1e-9) * 2.0
    y = y / (1.0 + y)
    srgb = np.where(y <= 0.0031308, 12.92 * y, 1.055 * np.power(y, 1.0 / 2.4) - 0.055)
    return (np.clip(srgb, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)


def grid(cells: list[list[np.ndarray]], columns: list[str], rows: list[str]) -> Image.Image:
    h, w = cells[0][0].shape[:2]
    side = 76
    img = Image.new("RGB", (side + len(columns) * (w + GAP), LABEL + len(rows) * (h + GAP)), (24, 24, 24))
    draw = ImageDraw.Draw(img)
    for j, name in enumerate(columns):
        draw.text((side + j * (w + GAP) + 2, 3), name, fill=(220, 220, 220))
    for i, name in enumerate(rows):
        draw.text((3, LABEL + i * (h + GAP) + h // 2 - 6), name, fill=(220, 220, 220))
        for j, cell in enumerate(cells[i]):
            rgb = cell if cell.ndim == 3 else np.repeat(cell[..., None], 3, -1)
            img.paste(Image.fromarray(rgb), (side + j * (w + GAP), LABEL + i * (h + GAP)))
    return img


def highlight_images(res: int, count: int, out: Path) -> None:
    n, inside = sphere(res)
    v = np.array([0.0, 0.0, 1.0])
    pts = n[inside]
    key = key_dir(KEY)
    for size in SIZES:
        rows = []
        for rough in ROUGH:
            def paint(values):
                img = np.zeros(n.shape[:2])
                img[inside] = values
                return img

            ref = paint(lo.disc_specular_reference(pts, v, key, rough, size, F0, count if size > 0 else 1))
            old = paint(lo.direct_specular(pts, v, key, lo.ld_lobe(rough, size), F0))
            dots = paint(lo.disc_specular_reference(pts, v, key, rough, size, F0, 128 if size > 0 else 1))
            new = paint(lo.ld_ltc_direct(pts, v, key, rough, size, F0))
            peak = float(ref.max())
            err = np.abs(new - ref) * 4.0
            rows.append([tone(old, peak), tone(dots, peak), tone(new, peak), tone(ref, peak), tone(err, peak)])
            print(f"size {size} rough {rough}: max |new - ref| {100 * np.abs(new - ref).max() / peak:.1f} % of peak",
                  flush=True)
        image = grid(rows, ["vorher Arbeitsbild", "vorher Fertig", "neu (LTC)", f"Referenz {count}",
                            "|neu-Ref| x4"], [f"r {r}" for r in ROUGH])
        image.save(out / f"highlight_size_{size:.2f}.png")


def residual_image(count: int, out: Path, res: int = 160) -> None:
    n, inside = sphere(res)
    v = np.array([0.0, 0.0, 1.0])
    pts = n[inside]
    key = key_dir(KEY)
    rows = []
    for size, rough in ((0.25, 0.6), (1.0, 0.2)):
        ref, new, old = (np.zeros(n.shape[:2]) for _ in range(3))
        ref[inside] = lo.disc_specular_reference(pts, v, key, rough, size, F0, count)
        new[inside] = lo.ld_ltc_direct(pts, v, key, rough, size, F0)
        old[inside] = lo.direct_specular(pts, v, key, lo.ld_lobe(rough, size), F0)
        peak = float(ref.max())
        d = (new - ref) / peak * 4.0
        signed = np.zeros(n.shape[:2] + (3,), np.uint8)
        signed[..., 0] = np.clip(d * 255.0, 0, 255)
        signed[..., 2] = np.clip(-d * 255.0, 0, 255)
        rows.append([tone(old, peak), tone(new, peak), tone(ref, peak), signed])
    grid(rows, ["vorher Arbeitsbild", "neu (LTC)", f"Referenz {count}", "neu-Ref x4 (rot +, blau -)"],
         ["0.25 / r 0.6", "1.0 / r 0.2"]).save(out / "ltc_residual.png")


def cube_images(res: int, out: Path, reference: int) -> None:
    from mirai.lookdev_presets import preset

    n, inside = sphere(res)
    v = np.array([0.0, 0.0, 1.0])
    pts = n[inside]
    r = 2.0 * np.sum(pts * v, -1, keepdims=True) * pts - v  # the mirror direction (studio frame = view frame)
    for name in ("Portrait", "Dramatic"):
        studio = preset(name).studio
        rows, labels = [], []
        for level in (2, 3, 4):
            rough = lo.cube_level_roughness(level)
            cells = []
            images = [lo.prefilter_ggx(r, rough, studio, 64, filtered=False), lo.prefilter_ggx(r, rough, studio, 64),
                      lo.prefilter_ggx(r, rough, studio, 256), lo.prefilter_ggx(r, rough, studio, reference,
                                                                                 filtered=False)]
            peak = float(images[-1].max())
            for values in images:
                img = np.zeros(n.shape[:2] + (3,))
                img[inside] = values
                cells.append(tone(img, peak))
            rows.append(cells)
            labels.append(f"r {rough:.2f}")
            print(f"cube {name} level {level} done", flush=True)
        grid(rows, ["vorher 64", "neu 64", "neu 256", f"Referenz {reference}"], labels).save(
            out / f"cube_{name.lower()}.png")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--res", type=int, default=96)
    ap.add_argument("--count", type=int, default=4096)
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "images"))
    ap.add_argument("--skip-cube", action="store_true")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    highlight_images(a.res, a.count, out)
    residual_image(a.count, out)
    if not a.skip_cube:
        cube_images(a.res, out, a.count)


if __name__ == "__main__":
    main()
