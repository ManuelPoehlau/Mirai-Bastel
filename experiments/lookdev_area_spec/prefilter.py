"""AD-049 E5: the studio cube's GGX prefilter with filtered importance sampling against a high-sample reference.

Each level's texels (a subset of every face) are prefiltered three ways in the NumPy twin (`lookdev_optics.prefilter_ggx`):
the reference (`--reference` samples of the sharp studio, default 4096), the old prefilter (64 / 256 samples of the sharp
studio, the softboxes' ghost copies) and the filtered one (each sample reads `ld_studio(l, r_eff)`, its lobe as wide as
the sample's solid angle, `CUBE_FILTER_K` x sqrt(Omega_s / 2 pi)). Reported per preset and level: RMSE and the largest
error, both relative to the reference's mean.

    python experiments/lookdev_area_spec/prefilter.py [--k 0.5,0.75,1.0] [--reference 4096] [--stride 8]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from mirai.lookdev_presets import PRESET_NAMES, preset  # noqa: E402
from viewport import lookdev_optics as lo  # noqa: E402
from viewport.lookdev_shaders import CUBE_LEVELS, CUBE_SIZE  # noqa: E402


def directions(level: int, stride: int) -> np.ndarray:
    side = CUBE_SIZE >> level
    step = max(1, side // max(1, (CUBE_SIZE >> stride.bit_length()) if False else stride))
    return np.concatenate([lo.cube_texel_directions(f, side)[::step, ::step].reshape(-1, 3) for f in range(6)])


def errors(got, ref) -> tuple[float, float]:
    scale = float(ref.mean())
    d = np.abs(got - ref)
    return float(np.sqrt(np.mean(d * d)) / scale), float(d.max() / scale)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", default=None, help="comma-separated filter factors (default: CUBE_FILTER_K)")
    ap.add_argument("--reference", type=int, default=4096)
    ap.add_argument("--stride", type=int, default=4)
    ap.add_argument("--presets", default=",".join(PRESET_NAMES))
    args = ap.parse_args()
    ks = [float(k) for k in args.k.split(",")] if args.k else [lo.CUBE_FILTER_K]
    print("preset | level r | old 64 rmse/max | old 256 | " + " | ".join(f"FIS k={k} 64 / 256" for k in ks))
    for name in args.presets.split(","):
        studio = preset(name).studio
        for level in range(1, CUBE_LEVELS):
            r = lo.cube_level_roughness(level)
            n = directions(level, args.stride)
            ref = lo.prefilter_ggx(n, r, studio, args.reference, filtered=False)
            row = [f"{name} | {level} {r:.2f}"]
            for samples in (64, 256):
                row.append("%.3f/%.3f" % errors(lo.prefilter_ggx(n, r, studio, samples, filtered=False), ref))
            for k in ks:
                cells = []
                for samples in (64, 256):
                    cells.append("%.3f/%.3f" % errors(lo.prefilter_ggx(n, r, studio, samples, k=k), ref))
                row.append(" ".join(cells))
            print(" | ".join(row), flush=True)


if __name__ == "__main__":
    main()
