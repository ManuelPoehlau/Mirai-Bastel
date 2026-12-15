"""Pure NumPy helpers of the skin-specular study (AD-040 §15.13, Q-LD3B-4): the key's specular on a patch of normals,
evaluated with production's own twins (`viewport.lookdev_optics.direct_specular` / `ld_direct_dual`), for each way of
treating the key's disc. No GL; nothing in `src/` changes.

The key is a disc of half angle sigma (sin sigma = size x sin 40°, `AREA_SIN_MAX`). Its radiance-weighted point samples
carry the colour x 2 / (1 + cos sigma) / N (production's `key_sample_scale`), so every estimator below converges to the
same integral; they differ in how the N renders of Stage 3 see it:

- `point(N)`      production Stage 3: N Vogel directions, size 0 each (the patchy one).
- `cell(N, c)`    each sample a point, its lobe widened by its own cell: alpha + c x tan(rho), rho = the angular radius of
                  a disc of 1/N of the key's solid angle (`ld_lobe` with that size) - the D variant.
- `split(N, M)`   specular decoupled from the render sample: in each of the N renders the shader evaluates the key's GGX
                  for M directions (render k gets the k-th interleaved subset of the N x M Vogel set), times that render's
                  visibility - B with an in-shader integral (converges to the exact disc for N x M -> inf).
- `rp(c)`         representative point (Karis 2013): the disc's point closest to the reflection vector, the lobe widened to
                  alpha + c x tan(sigma) and renormalised by (alpha / alpha')^2 - B/C analytic, identical in every render.
- `lobe()`        the interactive frame's widened lobe (`ld_lobe`: alpha + size around the key's centre) - "the old one".
- `ref(K)`        K Vogel point directions (K >> N): the reference.
"""

from __future__ import annotations

import math

import numpy as np

from viewport import eye_optics as eo
from viewport import lookdev_optics as lo
from viewport.lookdev_shaders import AREA_SIN_MAX, DUAL_LOBE_MIX, DUAL_LOBE_SCALES

GOLDEN = math.pi * (3.0 - math.sqrt(5.0))


def sin_sigma(size: float) -> float:
    return min(max(size, 0.0), 1.0) * AREA_SIN_MAX


def scale(size: float) -> float:
    s = sin_sigma(size)
    return 2.0 / (1.0 + math.sqrt(1.0 - s * s))


def cap(axis, size: float, n: int) -> np.ndarray:
    """Production's Vogel set (`lookdev_optics.key_cap_directions`)."""
    return lo.key_cap_directions(axis, size, n)


def cell_rho(size: float, n: int) -> float:
    """The angular radius of one sample's share (1/n of the cap's solid angle) as a small disc."""
    s = sin_sigma(size)
    omega = 2.0 * math.pi * (1.0 - math.sqrt(1.0 - s * s)) / n
    return math.acos(max(1.0 - omega / (2.0 * math.pi), -1.0))


def dual(n, v, l, rough, extra, f0):
    """`ld_direct_dual` with `extra` added to each lobe's alpha (production's `size` argument)."""
    return lo.ld_direct_dual(n, v, l, rough, extra, f0)


def point(n, v, key, rough, f0, size, count, extra=0.0, dirs=None):
    dirs = cap(key, size, count) if dirs is None else dirs
    acc = 0.0
    for d in dirs:
        acc = acc + dual(n, v, d, rough, extra, f0)
    return acc * scale(size) / len(dirs)


def cell(n, v, key, rough, f0, size, count, c=0.5, quadrature=False):
    """Each sample's lobe widened by its cell: alpha + c tan(rho) (linear, like `ld_lobe`), or with `quadrature`
    sqrt(alpha^2 + (c tan rho)^2) - which leaves a lobe already wider than the cell nearly unchanged."""
    w = c * math.tan(cell_rho(size, count))
    if not quadrature:
        return point(n, v, key, rough, f0, size, count, extra=w)
    dirs = cap(key, size, count)
    rough = np.asarray(rough, dtype=np.float64)
    acc = 0.0
    for d in dirs:
        for sc, wt in ((DUAL_LOBE_SCALES[0], DUAL_LOBE_MIX), (DUAL_LOBE_SCALES[1], 1.0 - DUAL_LOBE_MIX)):
            a = np.maximum(rough * sc, eo.MIN_DIRECT_ROUGHNESS) ** 2
            a2 = np.sqrt(a * a + w * w)
            acc = acc + wt * lo.direct_specular(n, v, d, np.sqrt(a2), f0)
    return acc * scale(size) / len(dirs)


def split(n, v, key, rough, f0, size, count, m):
    """N renders x M in-shader directions = the N x M Vogel set (render k: indices k, k + N, ...)."""
    return point(n, v, key, rough, f0, size, count * m)


def rp(n, v, key, rough, f0, size, c=0.5):
    """Representative point per lobe (two lobes as `ld_direct_dual`), no colour scale (the disc's energy is the light's)."""
    n = np.asarray(n, dtype=np.float64)
    v = np.asarray(v, dtype=np.float64)
    key = eo.normalize(np.asarray(key, dtype=np.float64))
    s = sin_sigma(size)
    cs = math.sqrt(1.0 - s * s)
    r = 2.0 * np.sum(n * v, -1)[..., None] * n - v
    cos_t = np.sum(r * key, -1)
    t = r - cos_t[..., None] * key
    t = t / np.maximum(np.linalg.norm(t, axis=-1, keepdims=True), 1e-9)
    l = np.where((cos_t >= cs)[..., None], r, cs * key + s * t)
    out = 0.0
    rough = np.asarray(rough, dtype=np.float64)
    for sc, w in ((DUAL_LOBE_SCALES[0], DUAL_LOBE_MIX), (DUAL_LOBE_SCALES[1], 1.0 - DUAL_LOBE_MIX)):
        rr = np.maximum(rough * sc, eo.MIN_DIRECT_ROUGHNESS)
        a = rr * rr
        a2 = np.minimum(a + c * s / cs, 1.0)
        out = out + w * lo.direct_specular(n, v, l, rr, f0) * (a / a2) ** 2  # Karis: D(alpha) x (alpha/alpha')^2
    return out


def lobe(n, v, key, rough, f0, size):
    return dual(n, v, key, rough, size, f0)


# -- the test patch -------------------------------------------------------------------------------------------------------

def patch(key, v, res: int = 200, span: float = 0.55, bumps: float = 0.0, seed: int = 3):
    """(res, res, 3) normals around the key's mirror normal (a broad, gently curved surface seen close: the cheek / the
    cranium), optionally with irregular bumps of `bumps` radians (smooth noise at a skin-pore-to-wrinkle scale)."""
    h0 = eo.normalize(np.asarray(key, float) + np.asarray(v, float))
    ref = np.array([0.0, 1.0, 0.0])
    e1 = eo.normalize(np.cross(ref, h0))
    e2 = np.cross(h0, e1)
    x = np.linspace(-span, span, res)
    xx, yy = np.meshgrid(x, -x)
    n = h0 + xx[..., None] * e1 + yy[..., None] * e2
    if bumps > 0.0:
        rng = np.random.default_rng(seed)
        for freq, amp in ((9.0, 1.0), (23.0, 0.55), (51.0, 0.3)):
            for _ in range(3):
                kx, ky = rng.normal(size=2) * freq
                ph = rng.uniform(0, 2 * math.pi)
                g = amp * np.cos(kx * xx + ky * yy + ph)
                n = n + bumps * (g * (-kx / freq))[..., None] * e1 / 3 + bumps * (g * (-ky / freq))[..., None] * e2 / 3
    return eo.normalize(n)


def rough_noise(res: int, lo_: float = 0.55, hi: float = 1.45, seed: int = 5) -> np.ndarray:
    """A smooth irregular roughness multiplier (blotches), as a painted roughness map would give."""
    rng = np.random.default_rng(seed)
    x = np.linspace(0, 1, res)
    xx, yy = np.meshgrid(x, x)
    g = np.zeros((res, res))
    for freq, amp in ((4.0, 1.0), (11.0, 0.6), (27.0, 0.35)):
        for _ in range(3):
            kx, ky = rng.normal(size=2) * freq
            g += amp * np.cos(2 * math.pi * (kx * xx + ky * yy) + rng.uniform(0, 2 * math.pi))
    g = (g - g.min()) / (g.max() - g.min())
    return lo_ + (hi - lo_) * g


def spacing_ratio(rough: float, size: float, n: int) -> float:
    """How far apart two neighbouring sample highlights sit, in units of the sharp lobe's half width at half maximum
    (half-vector angles: a sample step of delta on the disc moves the mirror normal by delta / 2; GGX's HWHM in tan
    theta_h is alpha x sqrt(sqrt(2) - 1)). Above ~1 the highlights separate."""
    a = max(rough * DUAL_LOBE_SCALES[0], eo.MIN_DIRECT_ROUGHNESS) ** 2
    s = sin_sigma(size)
    step = math.asin(s) * math.sqrt(math.pi / n)  # mean nearest-neighbour step of n points on the disc
    return (0.5 * step) / (a * math.sqrt(math.sqrt(2.0) - 1.0))
