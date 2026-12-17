"""The LookDev skin's LTC table (AD-049 E4): our own fit of Linearly Transformed Cosines to the skin's GGX highlight.

Why our own fit: the published LTC tables / fitting code could not be checked for a licence from this repository's
session (its GitHub scope is this repository only), so - as AD-049 E4 says - the table is fitted here from the published
*method* (Heitz, Dupuy, Hill, Neubelt 2016, "Real-Time Polygonal-Light Shading with Linearly Transformed Cosines" §4),
with NumPy only, against **our** BRDF: `eye_shaders.direct_specular` (GGX D, the height-correlated Smith visibility,
N.L; roughness clamped to `MIN_DIRECT_ROUGHNESS`, alpha = r²). Our own work, the repository's terms.

The fit, per cell (perceptual roughness r, view angle theta; view v = (sin theta, 0, cos theta), normal z):
- `A` = the integral of f = D x V x N.L over the sphere (F = 1, the directional albedo), `B` = the same with the Schlick
  weight (1 - v.h)^5 (so the highlight's Fresnel is f0 A + (1 - f0) B), and the lobe's average direction - each from
  `AMP_N`² visible-normal (VNDF) samples on a fixed grid.
- The LTC M = [X Y Z] x [[m11, 0, 0], [0, m22, 0], [m13, 0, 1]] with Z the average direction, X = (Z.z, 0, -Z.x),
  Y = (0, 1, 0); (m11, m22, m13) minimise the L3 error of f against A x D_ltc (paper §4.2), estimated with multiple
  importance sampling from both distributions (`FIT_N`² fixed grid samples each), by Nelder-Mead. theta = 0 is
  isotropic (m11 = m22, m13 = 0, one parameter). Warm starts as the paper's code: the theta = 0 column from rough to
  smooth, then each roughness row from theta = 0 upward (rows in parallel).
- Then a refinement the paper's form cannot reach: the free matrix [[a, 0, b], [0, c, 0], [d, 0, 1]] (four parameters),
  started from the three-parameter result and from the previous theta's free matrix; the better of the three is kept.
  Around the average direction the fit leaves 2-40 x the L3 error at grazing angles (AD-049 §3.2).

Stored (`src/viewport/data/lookdev_ltc.npz`): `matrix` (64, 64, 4) = the **forward** M's a, b, d, e of
[[a, 0, b], [0, 1, 0], [d, 0, e]] (M divided by its m22 - an LTC does not change with M's scale), `amplitude` (64, 64, 2)
= (A, B), `sphere` (64, 64) = the horizon-clipped sphere's integral over its unclipped form factor (Heitz & Hill 2017's
table, from the closed form `sphere_clipped`), and the fit's L3 error per cell. Axes, index [j, i]: i = roughness
r_i = i / 63 (clamped to `MIN_DIRECT_ROUGHNESS` for the fit), j = sqrt(1 - cos theta) = j / 63 (theta capped
`THETA_MAX`); the sphere table: i = (cos elevation x 0.5 + 0.5) x 63, j = form factor x 63.

Usage (repo root; about 5 minutes on 4 cores):
    python tools/lookdev_ltc_fit.py                # writes src/viewport/data/lookdev_ltc.npz
    python tools/lookdev_ltc_fit.py --check        # 6 cells: the stored fit is no worse than a fresh paper fit
"""

from __future__ import annotations

import argparse
import math
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "src" / "viewport" / "data" / "lookdev_ltc.npz"
SIZE = 64
FIT_N = 32          # the error's samples per distribution: FIT_N² (the paper's code: 32)
AMP_N = 192         # A, B and the average direction: AMP_N² VNDF samples
MIN_ROUGHNESS = 0.03  # = eye_optics.MIN_DIRECT_ROUGHNESS (asserted in tests/test_lookdev_ltc.py)
THETA_MAX = math.radians(89.0)
NM_ITERATIONS = 600
NM_TOLERANCE = 1e-6


# -- the BRDF (eye_shaders.direct_specular with F = 1) ---------------------------------------------------------------

def _normalize(x):
    return x / np.linalg.norm(x, axis=-1, keepdims=True)


def ggx_d(nh, alpha):
    a2 = alpha * alpha
    d = nh * nh * (a2 - 1.0) + 1.0
    return a2 / (math.pi * d * d)


def smith_vis(nl, nv, alpha):
    a2 = alpha * alpha
    gv = nl * np.sqrt(nv * nv * (1.0 - a2) + a2)
    gl = nv * np.sqrt(nl * nl * (1.0 - a2) + a2)
    return 0.5 / np.maximum(gv + gl, 1e-12)


def brdf_cos(l, v, alpha):
    """f x N.L (F = 1) and v.h at unit directions l (..., 3); the normal is z."""
    nl = l[..., 2]
    h = _normalize(v + l)
    nh = np.maximum(h[..., 2], 0.0)
    vh = np.maximum(np.sum(v * h, -1), 0.0)
    nlc = np.maximum(nl, 1e-12)
    f = ggx_d(nh, alpha) * smith_vis(nlc, v[2], alpha) * nlc
    return np.where(nl > 0.0, f, 0.0), vh


def g1(nv, alpha):
    return 2.0 * nv / (nv + math.sqrt(alpha * alpha + (1.0 - alpha * alpha) * nv * nv))


def vndf_sample(v, alpha, u1, u2):
    """Heitz 2018 visible-normal sampling: the reflected directions l and their pdf (per solid angle of l)."""
    vh = _normalize(np.array([alpha * v[0], alpha * v[1], v[2]]))
    lensq = vh[0] ** 2 + vh[1] ** 2
    t1 = np.array([-vh[1], vh[0], 0.0]) / math.sqrt(lensq) if lensq > 0 else np.array([1.0, 0.0, 0.0])
    t2 = np.cross(vh, t1)
    r = np.sqrt(u1)
    phi = 2.0 * math.pi * u2
    p1 = r * np.cos(phi)
    p2 = r * np.sin(phi)
    s = 0.5 * (1.0 + vh[2])
    p2 = (1.0 - s) * np.sqrt(np.maximum(1.0 - p1 * p1, 0.0)) + s * p2
    nh = (p1[..., None] * t1 + p2[..., None] * t2
          + np.sqrt(np.maximum(1.0 - p1 * p1 - p2 * p2, 0.0))[..., None] * vh)
    h = _normalize(np.stack([alpha * nh[..., 0], alpha * nh[..., 1], np.maximum(nh[..., 2], 1e-9)], -1))
    l = 2.0 * np.sum(v * h, -1, keepdims=True) * h - v
    return l, brdf_pdf(l, v, alpha)


def brdf_pdf(l, v, alpha):
    """The VNDF sampling pdf of l: G1(v) D(h) / (4 n.v) where v.h > 0."""
    h = _normalize(v + l)
    vh = np.sum(v * h, -1)
    pdf = g1(v[2], alpha) * ggx_d(np.maximum(h[..., 2], 0.0), alpha) / (4.0 * v[2])
    return np.where(vh > 0.0, pdf, 0.0)


def grid(n):
    u = (np.arange(n) + 0.5) / n
    a, b = np.meshgrid(u, u, indexing="ij")
    return a.ravel(), b.ravel()


def moments(v, alpha, n=AMP_N):
    """(A, B, the average direction) of f x N.L."""
    u1, u2 = grid(n)
    l, pdf = vndf_sample(v, alpha, u1, u2)
    f, vh = brdf_cos(l, v, alpha)
    w = np.where(pdf > 0, f / np.maximum(pdf, 1e-300), 0.0)
    a = float(np.mean(w))
    b = float(np.mean(w * (1.0 - vh) ** 5))
    avg = np.sum(w[:, None] * l, 0)
    avg[1] = 0.0
    return a, b, avg / np.linalg.norm(avg)


# -- the LTC ------------------------------------------------------------------------------------------------------------

def ltc_matrix(params, avg):
    m11, m22, m13 = abs(params[0]), abs(params[1]), params[2]
    m11, m22 = max(m11, 1e-7), max(m22, 1e-7)
    z = avg
    x = np.array([z[2], 0.0, -z[0]])
    y = np.array([0.0, 1.0, 0.0])
    return np.column_stack([x, y, z]) @ np.array([[m11, 0.0, 0.0], [0.0, m22, 0.0], [m13, 0.0, 1.0]])


def ltc_eval(l, minv, det_minv):
    lo = l @ minv.T
    length = np.linalg.norm(lo, axis=-1)
    z = lo[..., 2] / length
    return np.maximum(z, 0.0) / math.pi * abs(det_minv) / length ** 3


def ltc_sample(m, u1, u2):
    r = np.sqrt(u1)
    phi = 2.0 * math.pi * u2
    lo = np.stack([r * np.cos(phi), r * np.sin(phi), np.sqrt(np.maximum(1.0 - u1, 0.0))], -1)
    return _normalize(lo @ m.T)


class Cell:
    """One (roughness, theta) fit: its fixed sample sets and the error of a parameter vector."""

    def __init__(self, r, theta):
        self.alpha = max(r, MIN_ROUGHNESS) ** 2
        self.v = np.array([math.sin(theta), 0.0, math.cos(theta)])
        self.isotropic = theta == 0.0
        self.a, self.b, avg = moments(self.v, self.alpha)
        self.avg = np.array([0.0, 0.0, 1.0]) if self.isotropic else avg
        self.u1, self.u2 = grid(FIT_N)
        self.l_brdf, self.p_brdf = vndf_sample(self.v, self.alpha, self.u1, self.u2)
        self.f_brdf, _ = brdf_cos(self.l_brdf, self.v, self.alpha)

    def matrix(self, params):
        if self.isotropic:
            return ltc_matrix((params[0], params[0], 0.0), self.avg)
        return ltc_matrix(params, self.avg)

    def error(self, params):
        return self.error_of(self.matrix(params))

    def error_of(self, m):
        """The L3 error of the LTC with matrix `m` against f, multiple importance sampled (the paper's code)."""
        minv = np.linalg.inv(m)
        det_minv = np.linalg.det(minv)
        # samples of the LTC
        l = ltc_sample(m, self.u1, self.u2)
        d = ltc_eval(l, minv, det_minv)
        f, _ = brdf_cos(l, self.v, self.alpha)
        p = brdf_pdf(l, self.v, self.alpha)
        e1 = np.abs(f - self.a * d) ** 3 / np.maximum(d + p, 1e-300)
        # samples of the BRDF
        d2 = ltc_eval(self.l_brdf, minv, det_minv)
        e2 = np.abs(self.f_brdf - self.a * d2) ** 3 / np.maximum(d2 + self.p_brdf, 1e-300)
        return float((np.sum(e1) + np.sum(e2)) / len(self.u1))


def nelder_mead(fn, x0, step=0.05, iterations=NM_ITERATIONS, tolerance=NM_TOLERANCE):
    """The textbook Nelder-Mead (reflection 1, expansion 2, contraction 0.5, shrink 0.5)."""
    x0 = np.asarray(x0, dtype=np.float64)
    n = len(x0)
    simplex = [x0] + [x0 + step * np.eye(n)[i] * max(abs(x0[i]), 0.1) for i in range(n)]
    values = [fn(x) for x in simplex]
    for _ in range(iterations):
        order = np.argsort(values)
        simplex = [simplex[i] for i in order]
        values = [values[i] for i in order]
        spread = max(float(np.max(np.abs(x - simplex[0]))) for x in simplex[1:])
        if spread <= tolerance * (1.0 + float(np.max(np.abs(simplex[0])))):  # the simplex, not the values: a flat
            break                                                            # valley must not stop it early
        centroid = np.mean(simplex[:-1], axis=0)
        worst = simplex[-1]
        xr = centroid + (centroid - worst)
        fr = fn(xr)
        if fr < values[0]:
            xe = centroid + 2.0 * (centroid - worst)
            fe = fn(xe)
            simplex[-1], values[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < values[-2]:
            simplex[-1], values[-1] = xr, fr
        else:
            xc = centroid + 0.5 * (worst - centroid) if fr >= values[-1] else centroid + 0.5 * (xr - centroid)
            fc = fn(xc)
            if fc < min(fr, values[-1]):
                simplex[-1], values[-1] = xc, fc
            else:
                best = simplex[0]
                simplex = [best] + [best + 0.5 * (x - best) for x in simplex[1:]]
                values = [values[0]] + [fn(x) for x in simplex[1:]]
    i = int(np.argmin(values))
    return simplex[i], values[i]


def axes():
    rough = np.arange(SIZE) / (SIZE - 1.0)
    t = np.arange(SIZE) / (SIZE - 1.0)
    theta = np.minimum(np.arccos(np.clip(1.0 - t * t, -1.0, 1.0)), THETA_MAX)
    return rough, theta


def free_matrix(q):
    """The free form [[a, 0, b], [0, c, 0], [d, 0, 1]] of q = (a, b, d, c) (AD-049 §3.2: the refinement)."""
    return np.array([[q[0], 0.0, q[1]], [0.0, q[3], 0.0], [q[2], 0.0, 1.0]])


def free_error(cell, q):
    m = free_matrix(q)
    if q[3] <= 1e-7 or np.linalg.det(m) <= 1e-12:
        return 1e30
    return cell.error_of(m)


def fit_cell(r, theta, x0, q0=None):
    """One cell: the paper's three-parameter fit around the lobe's average direction (warm start `x0`), then the free
    four-parameter matrix refined from it and from the previous cell's free matrix `q0` - the better one is kept (the
    average-direction form leaves 2-40 x the L3 error at grazing angles, AD-049 §3.2)."""
    cell = Cell(r, theta)
    if cell.isotropic:
        x, err = nelder_mead(lambda p: cell.error((p[0],)), np.array([x0[0]]))
        x = np.array([abs(x[0]), abs(x[0]), 0.0])
        m = cell.matrix(x)
    else:
        x, err = nelder_mead(cell.error, x0)
        x = np.array([abs(x[0]), abs(x[1]), x[2]])
        m = cell.matrix(x)
        best = (m, err)
        starts = [m / m[2, 2]] + ([free_matrix(q0)] if q0 is not None else [])
        for start in starts:
            q, e = nelder_mead(lambda q: free_error(cell, q), np.array([start[0, 0], start[0, 2], start[2, 0],
                                                                        start[1, 1]]), iterations=4 * NM_ITERATIONS)
            if e < best[1]:
                best = (free_matrix(q), e)
        m, err = best
    m = m / m[1, 1]
    q = np.array([m[0, 0], m[0, 2], m[2, 0], 1.0]) / m[2, 2]
    return x, (m[0, 0], m[0, 2], m[2, 0], m[2, 2]), (cell.a, cell.b), err / max(cell.a, 1e-30) ** 3, q


def fit_row(args):
    i, x_start = args
    rough, theta = axes()
    out = []
    x = np.array(x_start, dtype=np.float64)
    q = None
    for j in range(SIZE):
        x, abcd, amp, err, q = fit_cell(rough[i], theta[j], x if j else np.array([x_start[0], x_start[0], 0.0]), q)
        out.append((abcd, amp, err))
    return i, out


# -- the horizon-clipped sphere (Heitz & Hill 2017's second table) ------------------------------------------------------

def sphere_clipped(z, form_factor):
    """The integral of max(0, cos) / pi over a spherical cap of sin² sigma = `form_factor` whose axis is at cos = z
    from the normal, over the form factor (the cap's unclipped integral / cos ... = 1 at z = 1). Snyder 1996's closed
    form for the partly visible sphere (as Lagarde & de Rousiers 2014 write it)."""
    z = np.clip(np.asarray(z, dtype=np.float64), -1.0, 1.0)
    f = np.clip(np.asarray(form_factor, dtype=np.float64), 1e-9, 1.0)
    sin_t = np.sqrt(np.maximum(1.0 - z * z, 1e-18))
    full = np.maximum(z, 0.0) * f
    x = np.sqrt(np.maximum(1.0 / f - 1.0, 0.0))
    y = np.clip(-x * z / sin_t, -1.0, 1.0)
    st = sin_t * np.sqrt(np.maximum(1.0 - y * y, 0.0))
    partial = ((z * np.arccos(y) - x * st) * f + np.arctan2(st, x)) / math.pi
    out = np.where(z * z > f, full, np.maximum(partial, 0.0))
    return out / f


def sphere_table():
    z = np.arange(SIZE) / (SIZE - 1.0) * 2.0 - 1.0
    f = np.arange(SIZE) / (SIZE - 1.0)
    zz, ff = np.meshgrid(z, f)  # [j = form factor, i = z]
    table = sphere_clipped(zz, np.maximum(ff, 1e-6))
    table[0] = np.maximum(z, 0.0)  # a vanishing cap: the cosine at its axis
    return table


def fit_all(workers: int = 4):
    rough, theta = axes()
    # the theta = 0 column, rough to smooth, each from the previous
    start = [None] * SIZE
    x = np.array([1.0])
    for i in range(SIZE - 1, -1, -1):
        x, _abcd, _amp, _err, _q = fit_cell(rough[i], 0.0, np.array([x[0], x[0], 0.0]))
        start[i] = x
        print(f"theta 0, r {rough[i]:.3f}: m {x[0]:.5g}", flush=True)
    matrix = np.zeros((SIZE, SIZE, 4))
    amplitude = np.zeros((SIZE, SIZE, 2))
    error = np.zeros((SIZE, SIZE))
    with Pool(workers) as pool:
        for i, row in pool.imap_unordered(fit_row, [(i, start[i]) for i in range(SIZE)]):
            for j, (abcd, amp, err) in enumerate(row):
                matrix[j, i] = abcd
                amplitude[j, i] = amp
                error[j, i] = err
            print(f"row r {rough[i]:.3f} done, max rel L3 error {error[:, i].max():.3g}", flush=True)
    return matrix, amplitude, error


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--check", action="store_true", help="refit a few cells and compare with the stored table")
    args = parser.parse_args(argv)
    if args.check:
        return check(np.load(args.out))
    matrix, amplitude, error = fit_all(args.workers)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(args.out, matrix=matrix.astype(np.float32), amplitude=amplitude.astype(np.float32),
                        sphere=sphere_table().astype(np.float32), error=error.astype(np.float32),
                        min_roughness=np.float32(MIN_ROUGHNESS), theta_max=np.float32(THETA_MAX))
    print(f"wrote {args.out}")
    return 0


def check(stored) -> int:
    """Six cells: the stored matrix's L3 error (recomputed on the cell's fixed samples) is at most the paper's
    three-parameter fit's from a cold start, and the stored amplitudes A, B are the cell's moments (1e-4)."""
    rough, theta = axes()
    ok = True
    for i, j in ((63, 0), (40, 20), (20, 40), (10, 10), (30, 60), (5, 50)):
        cell = Cell(rough[i], theta[j])
        a, b, d, e = stored["matrix"][j, i].astype(np.float64)
        err_stored = cell.error_of(np.array([[a, 0.0, b], [0.0, 1.0, 0.0], [d, 0.0, e]]))
        if cell.isotropic:
            _x, err_paper = nelder_mead(lambda p: cell.error((p[0],)), np.array([0.5]))
        else:
            _x, err_paper = nelder_mead(cell.error, np.array([0.5, 0.5, 0.0]))
        amp = stored["amplitude"][j, i].astype(np.float64)
        amp_ok = np.allclose(amp, (cell.a, cell.b), rtol=1e-4, atol=1e-6)
        cell_ok = err_stored <= err_paper * 1.001 + 1e-12 and amp_ok
        ok &= bool(cell_ok)
        print(f"cell r {rough[i]:.3f} theta {math.degrees(theta[j]):.1f}: L3 stored {err_stored:.3e} vs three-parameter "
              f"{err_paper:.3e}; A, B {'ok' if amp_ok else 'DIFFER'} -> {'ok' if cell_ok else 'FAIL'}", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
