"""Manu's comparison sheets from the frames of one or more `compare_gl.py` runs (the frames are deterministic, so REF is
the same in every run). Per view and material: `vergleich_<view>_<material>.png` - rows = key sizes, columns =
COLUMNS; each tile the broadest highlight of the skin (the same spot in every column, x2) shaded (top) and the isolated key
highlight (bottom); `kopf_<view>_<material>.png` - the whole head for KOPF.

    python experiments/lookdev_skin_specular/make_sheets.py OUT RUN_DIR [RUN_DIR ...]
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

COLUMNS = ("Stufe3", "A128", "B-M4-lokal", "B-M8-lokal", "B-M4-lokal+D", "D-Zelle", "C-RP", "Interaktiv", "REF")
KOPF = ("Stufe3", "B-M4-lokal", "REF")
TITLES = {"Stufe3": "Stufe 3 heute (16/32)", "A128": "A: 128 Proben", "B-M4-lokal": "B: 16/32 + 4 Glanzpunkte",
          "B-M8-lokal": "B: 16/32 + 8 Glanzpunkte", "B-M4-lokal+D": "B+D: 4 Glanzpunkte, verbreitert", "D-Zelle": "D: Zelle verbreitert", "C-RP": "C: analytisch (RP)",
          "Interaktiv": "Arbeitsbild-Glanz", "REF": "Referenz 256/512"}
SIZES = ("025", "045", "100")


def load(runs, name):
    for r in runs:
        p = Path(r) / "frames" / name
        if p.exists():
            return np.asarray(Image.open(p).convert("RGB"))
    return None


def label(img, text):
    im = Image.fromarray(np.ascontiguousarray(img))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 8 + 6 * len(text), 14), fill=(0, 0, 0))
    d.text((4, 1), text, fill=(255, 255, 255))
    return np.asarray(im)


def grid(rows, gap=4):
    h = max(t.shape[0] for r in rows for t in r)
    w = max(t.shape[1] for r in rows for t in r)
    out = np.full((len(rows) * (h + gap), max(len(r) for r in rows) * (w + gap), 3), 30, np.uint8)
    for i, r in enumerate(rows):
        for j, t in enumerate(r):
            out[i * (h + gap):i * (h + gap) + t.shape[0], j * (w + gap):j * (w + gap) + t.shape[1]] = t
    return out


def zoom_box(spec, half=56, b=32):
    bright = spec.mean(axis=2) > 130
    hh, ww = bright.shape
    blocks = bright[: hh // b * b, : ww // b * b].reshape(hh // b, b, ww // b, b).sum(axis=(1, 3))
    by, bx = np.unravel_index(int(np.argmax(blocks)), blocks.shape)
    cy, cx = by * b + b // 2, bx * b + b // 2
    y0, x0 = min(max(cy - half, 0), hh - 2 * half), min(max(cx - half, 0), ww - 2 * half)
    return y0, y0 + 2 * half, x0, x0 + 2 * half


def main(argv) -> int:
    out, runs = Path(argv[0]), argv[1:]
    out.mkdir(parents=True, exist_ok=True)
    tags = sorted({p.name.rsplit("_s", 1)[0] for r in runs for p in (Path(r) / "frames").glob("*_REF.png")})
    for tag in tags:
        rows, head = [], []
        ref_spec = load(runs, f"{tag}_s045_REF_spec.png")
        if ref_spec is None:
            continue
        box = zoom_box(ref_spec)
        for s in SIZES:
            row = []
            for c in COLUMNS:
                im, sp = load(runs, f"{tag}_s{s}_{c}.png"), load(runs, f"{tag}_s{s}_{c}_spec.png")
                if im is None:
                    continue
                y0, y1, x0, x1 = box
                z = np.concatenate([im[y0:y1, x0:x1], sp[y0:y1, x0:x1]], axis=0).repeat(2, 0).repeat(2, 1)
                row.append(label(z, f"{TITLES[c]} | Key {int(s) / 100:g}"))
            rows.append(row)
            hrow = []
            for c in KOPF:
                im = load(runs, f"{tag}_s{s}_{c}.png")
                if im is not None:
                    im = im.copy()
                    y0, y1, x0, x1 = box
                    im[y0, x0:x1] = im[y1 - 1, x0:x1] = (255, 255, 0)
                    im[y0:y1, x0] = im[y0:y1, x1 - 1] = (255, 255, 0)
                    hrow.append(label(im, f"{TITLES[c]} | Key {int(s) / 100:g}"))
            head.append(hrow)
        Image.fromarray(grid(rows)).save(out / f"vergleich_{tag}.png")
        Image.fromarray(grid(head)).save(out / f"kopf_{tag}.png")
        print(tag, box)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
