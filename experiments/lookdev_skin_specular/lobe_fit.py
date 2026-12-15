"""AD-040 §15.15: fit of the skin's lobe widening for a light's size against the disc (the mean of 512 point lobes,
production's Vogel set and intensity scale) on a curved patch: LD-2's alpha + size vs alpha' = sqrt(alpha^2 + (k
tan(sigma / 2))^2) (and k tan(sigma)), k on a grid. Prints RMSE % of the disc's peak, energy and peak ratios.
`python experiments/lookdev_skin_specular/lobe_fit.py` (NumPy, about 10 min)."""
import sys, math
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
import _setup  # noqa
import numpy as np
import spec_math as sm
from viewport import eye_optics as eo
from viewport import lookdev_optics as lo
from viewport.lookdev_shaders import DUAL_LOBE_MIX, DUAL_LOBE_SCALES

V = np.array([0.0, 0.0, 1.0])
KEY = eo.normalize(np.array([math.sin(math.radians(50)) * math.cos(math.radians(20)), math.sin(math.radians(20)), math.cos(math.radians(50)) * math.cos(math.radians(20))]))
F0 = 0.04
def widened(n, rough, size, k, mode):
    s = sm.sin_sigma(size); sig = math.asin(s)
    t = math.tan(sig / 2.0) if mode == "half" else math.tan(sig)
    out = 0.0
    for sc, w in ((DUAL_LOBE_SCALES[0], DUAL_LOBE_MIX), (DUAL_LOBE_SCALES[1], 1 - DUAL_LOBE_MIX)):
        a = max(rough * sc, eo.MIN_DIRECT_ROUGHNESS) ** 2
        a2 = math.sqrt(a * a + (k * t) ** 2)
        out = out + w * lo.direct_specular(n, V, KEY, math.sqrt(min(a2, 1.0)), F0)
    return out
res = {}
cases = [(r, s) for r in (0.17, 0.35, 0.65) for s in (0.1, 0.25, 0.35, 0.45, 0.7, 1.0)]
refs = {}
for r, s in cases:
    span = 0.25 + 0.5 * s
    n = sm.patch(KEY, V, res=90, span=span)
    ref = sm.point(n, V, KEY, r, F0, s, 512)
    cur = sum(w * lo.direct_specular(n, V, KEY, lo.ld_lobe_alpha_size(r * sc, s), F0)  # LD-2's alpha + size
              for sc, w in ((DUAL_LOBE_SCALES[0], DUAL_LOBE_MIX), (DUAL_LOBE_SCALES[1], 1 - DUAL_LOBE_MIX)))
    refs[(r, s)] = (n, ref, cur)
def score(f):
    out = []
    for (r, s), (n, ref, cur) in refs.items():
        img = f(n, r, s)
        pk = ref.max()
        out.append((r, s, 100 * np.sqrt(np.mean((img - ref) ** 2)) / pk, img.sum() / ref.sum(), img.max() / pk))
    return out
cur = score(lambda n, r, s: refs[(r, s)][2])
print("LD-2 alpha + size: rmse%, energy, peak ratio")
for c in cur: print("  r %.2f size %.2f  %5.1f  %.2f  %.2f" % c)
best = None
for mode in ("half", "full"):
    for k in np.arange(0.3, 1.6, 0.05):
        sc = score(lambda n, r, s: widened(n, r, s, k, mode))
        m = np.mean([c[2] for c in sc]); mx = max(c[2] for c in sc)
        if best is None or m < best[0]: best = (m, mx, mode, k, sc)
print("best", best[2], round(best[3], 2), "mean rmse", round(best[0], 2), "max", round(best[1], 2))
for c in best[4]: print("  r %.2f size %.2f  %5.1f  %.2f  %.2f" % c)
