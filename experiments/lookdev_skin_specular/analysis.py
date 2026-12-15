"""Step 1 of the skin-specular study (NumPy, production's BRDF twins): why the Stage-3 key highlight breaks into spots,
and how each remedy converges against a dense reference. Writes `out/analysis.json`, `out/analysis_*.png`.

    python experiments/lookdev_skin_specular/analysis.py [--out DIR] [--res 160] [--ref 2048]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402

import spec_math as sm  # noqa: E402

ROUGH = {"gespeichert 0.65": 0.65, "glänzend 0.35": 0.35, "sehr glänzend 0.2": 0.2}
SIZES = (0.25, 0.45, 1.0)
F0 = 0.08 * 0.51
V = np.array([0.0, 0.0, 1.0])
KEY = np.array([math.sin(math.radians(50)) * math.cos(math.radians(20)), math.sin(math.radians(20)),
                math.cos(math.radians(50)) * math.cos(math.radians(20))])


def prod_n(size: float) -> int:
    return 16 if size <= 0.45 else 32


def variants(size: float):
    n = prod_n(size)
    return {
        "Stufe3 (N)": lambda N, r: sm.point(N, V, KEY, r, F0, size, n),
        "A 64": lambda N, r: sm.point(N, V, KEY, r, F0, size, 64),
        "A 128": lambda N, r: sm.point(N, V, KEY, r, F0, size, 128),
        "A 256": lambda N, r: sm.point(N, V, KEY, r, F0, size, 256),
        "D Zelle c.5 (N)": lambda N, r: sm.cell(N, V, KEY, r, F0, size, n, 0.5),
        "D Zelle q1 (N)": lambda N, r: sm.cell(N, V, KEY, r, F0, size, n, 1.0, quadrature=True),
        "B split M2 (Nx2)": lambda N, r: sm.split(N, V, KEY, r, F0, size, n, 2),
        "B split M4 (Nx4)": lambda N, r: sm.split(N, V, KEY, r, F0, size, n, 4),
        "B split M8 (Nx8)": lambda N, r: sm.split(N, V, KEY, r, F0, size, n, 8),
        "C RP c.5": lambda N, r: sm.rp(N, V, KEY, r, F0, size, 0.5),
        "C RP c.25": lambda N, r: sm.rp(N, V, KEY, r, F0, size, 0.25),
        "Interaktiv (ld_lobe)": lambda N, r: sm.lobe(N, V, KEY, r, F0, size),
    }


def tone(x, peak):
    return np.clip(x / peak, 0, 1) ** (1 / 2.2)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HERE / "out"))
    ap.add_argument("--res", type=int, default=160)
    ap.add_argument("--ref", type=int, default=2048)
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    from PIL import Image

    res = {}
    for surf, bumps in (("glatt", 0.0), ("unregelmaessig", 0.12)):
        N = sm.patch(KEY, V, args.res, bumps=bumps)
        rmul = sm.rough_noise(args.res) if bumps else 1.0
        for rname, r0 in ROUGH.items():
            r = r0 * rmul
            rows = []
            for size in SIZES:
                ref = sm.point(N, V, KEY, r, F0, size, args.ref)
                peak = float(np.percentile(ref, 99.9))
                row = [tone(ref, peak)]
                cell = {}
                for name, fn in variants(size).items():
                    img = fn(N, r)
                    err = img - ref
                    cell[name] = {"rmse_pct": float(100 * np.sqrt(np.mean(err ** 2)) / peak),
                                  "p99_pct": float(100 * np.percentile(np.abs(err), 99) / peak),
                                  "energy": float(img.sum() / ref.sum()),
                                  "ratio": sm.spacing_ratio(r0, size, prod_n(size))}
                    row.append(tone(img, peak))
                res[f"{surf}/{rname}/size {size:g}"] = cell
                rows.append(np.concatenate(row, axis=1))
            sheet = np.concatenate(rows, axis=0)
            Image.fromarray((sheet * 255).astype(np.uint8)).save(out / f"analysis_{surf}_{r0:g}.png")
    (out / "analysis.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    names = list(next(iter(res.values())))
    print("columns: REF | " + " | ".join(names))
    print(f"{'set':<38}" + "".join(f"{n[:14]:>15}" for n in names))
    for k, cell in res.items():
        print(f"{k:<38}" + "".join(f"{cell[n]['rmse_pct']:7.1f}/{cell[n]['energy']:5.2f}  " for n in names))
    print("spacing ratio (sample step / sharp-lobe HWHM, production N):")
    for rname, r0 in ROUGH.items():
        print("  ", rname, [round(sm.spacing_ratio(r0, s, prod_n(s)), 2) for s in SIZES],
              " N=64:", [round(sm.spacing_ratio(r0, s, 64), 2) for s in SIZES],
              " N=128:", [round(sm.spacing_ratio(r0, s, 128), 2) for s in SIZES])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
