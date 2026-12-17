"""AD-049 acceptance numbers (container, NumPy): the skin's LTC disc highlight (`lookdev_optics.ld_ltc_direct`) and the
working frame's widened point lobe before it (`ld_lobe`, AD-040 §15.15) against the brute-force disc integral
(`disc_specular_reference`, 4096 point highlights over the disc) on a sphere seen head-on, per key size and roughness.

    python experiments/lookdev_area_spec/accuracy.py [--res 96] [--count 4096] [--key 35,25] [--dual]

Per cell: RMSE and max abs error in % of the reference's peak, the energy (sum ratio) and the peak ratio.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from viewport import lookdev_optics as lo  # noqa: E402

SIZES = (0.0, 0.1, 0.25, 0.45, 1.0)
ROUGH = (0.1, 0.2, 0.35, 0.6)


def sphere(res: int):
    c = (np.arange(res) + 0.5) / res * 2.0 - 1.0
    x, y = np.meshgrid(c, -c)
    inside = x * x + y * y < 1.0
    z = np.sqrt(np.clip(1.0 - x * x - y * y, 0.0, 1.0))
    return np.stack([x, y, z], -1), inside


def key_dir(az_el):
    az, el = (math.radians(a) for a in az_el)
    return np.array([math.sin(az) * math.cos(el), math.sin(el), math.cos(az) * math.cos(el)])


def images(res, size, rough, key, count, dual, f0=0.04):
    n, inside = sphere(res)
    v = np.array([0.0, 0.0, 1.0])
    pts = n[inside]
    ref = np.zeros(n.shape[:2])
    ltc = np.zeros(n.shape[:2])
    old = np.zeros(n.shape[:2])
    ref[inside] = lo.disc_specular_reference(pts, v, key, rough, size, f0, count, dual)
    ltc[inside] = (lo.ld_ltc_dual if dual else lo.ld_ltc_direct)(pts, v, key, rough, size, f0)
    old[inside] = (lo.ld_direct_dual(pts, v, key, rough, size, f0) if dual
                   else lo.direct_specular(pts, v, key, lo.ld_lobe(rough, size), f0))
    return ref, ltc, old, inside


def stats(img, ref):
    peak = ref.max()
    err = img - ref
    return (100 * math.sqrt(np.mean(err ** 2)) / peak, 100 * np.abs(err).max() / peak, img.sum() / ref.sum(),
            img.max() / peak)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--res", type=int, default=96)
    ap.add_argument("--count", type=int, default=4096)
    ap.add_argument("--key", default="35,25")
    ap.add_argument("--dual", action="store_true")
    ap.add_argument("--f0", type=float, default=0.04)
    a = ap.parse_args(argv)
    key = key_dir([float(x) for x in a.key.split(",")])
    print(f"key {a.key}, f0 {a.f0}, {'dual lobe' if a.dual else 'single lobe'}, {a.res}² sphere, reference {a.count} directions")
    print("size  rough | LTC: rmse%  max%  energy  peak | widened lobe: rmse%  max%  energy  peak")
    for size in SIZES:
        for rough in ROUGH:
            ref, ltc, old, _ = images(a.res, size, rough, key, a.count if size > 0 else 1, a.dual, a.f0)
            s1, s2 = stats(ltc, ref), stats(old, ref)
            print(f"{size:4.2f}  {rough:4.2f}  | {s1[0]:6.2f} {s1[1]:6.2f}  {s1[2]:5.3f} {s1[3]:5.3f} |"
                  f" {s2[0]:6.2f} {s2[1]:6.2f}  {s2[2]:5.3f} {s2[3]:5.3f}")


if __name__ == "__main__":
    main()
