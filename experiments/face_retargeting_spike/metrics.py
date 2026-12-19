"""Validation measures for a transferred deformation of the target mesh (rest V0 -> deformed X, same topology).

Every number is relative so it reads the same on any head size: lengths in eye radii `r` (Gollum's eyeball radius in
object space), ratios for triangle quality.
"""

from __future__ import annotations

import numpy as np

import geometry as G


def triangle_quality(V0, X, T, mask=None):
    m = np.ones(len(T), bool) if mask is None else mask
    n0, n1 = G.tri_normals(V0, T, unit=False)[m], G.tri_normals(X, T, unit=False)[m]
    a0, a1 = np.linalg.norm(n0, axis=1), np.linalg.norm(n1, axis=1)
    ok = a0 > 1e-14
    ratio = a1[ok] / a0[ok]
    flips = int(((n0 * n1).sum(1)[ok] <= 0).sum())

    def aspect(P):
        e = np.stack([P[T[m, 1]] - P[T[m, 0]], P[T[m, 2]] - P[T[m, 1]], P[T[m, 0]] - P[T[m, 2]]], 1)
        L2 = (e ** 2).sum(2).max(1)
        A = 0.5 * np.linalg.norm(np.cross(e[:, 0], -e[:, 2]), axis=1)
        return L2 / (4 / np.sqrt(3) * A + 1e-300)

    asp = aspect(X)[ok] / aspect(V0)[ok]
    return dict(area_ratio_min=float(ratio.min()), area_ratio_p1=float(np.percentile(ratio, 1)),
                area_ratio_p99=float(np.percentile(ratio, 99)), area_ratio_max=float(ratio.max()),
                aspect_worsening_p99=float(np.percentile(asp, 99)), aspect_worsening_max=float(asp.max()),
                flipped=flips)


def _seg_tri(p, q, a, b, c):
    """Vectorised segment pq vs triangle abc (Möller-Trumbore on the segment), strict interior hits."""
    d = q - p
    e1, e2 = b - a, c - a
    h = np.cross(d, e2)
    det = (e1 * h).sum(-1)
    ok = np.abs(det) > 1e-18
    f = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    s = p - a
    u = f * (s * h).sum(-1)
    qv = np.cross(s, e1)
    v = f * (d * qv).sum(-1)
    t = f * (e2 * qv).sum(-1)
    eps = 1e-9
    return ok & (u > eps) & (v > eps) & (u + v < 1 - eps) & (t > eps) & (t < 1 - eps)


def self_intersections(X, T, tri_mask=None, cell=None, pairs=False):
    """Number of (edge, triangle) crossings between elements that share no vertex - a surface passing through itself
    (lips through lips, a lid through the brow). Uniform-grid broad phase over the triangles in `tri_mask`. With
    `pairs`, the set of crossings as (edge vertex a, edge vertex b, triangle index), to compare against the rest pose
    (Gollum's closed lips already cross at rest)."""
    tm = np.where(np.ones(len(T), bool) if tri_mask is None else tri_mask)[0]
    TT = T[tm]
    E = G.edges_of_tris(TT)
    lo_t, hi_t = X[TT].min(1), X[TT].max(1)
    ext = (X[TT].max((0, 1)) - X[TT].min((0, 1))).max()
    cell = cell or ext / 40
    origin = X[TT].min((0, 1))
    grid = {}
    for k in range(len(TT)):
        i0 = np.floor((lo_t[k] - origin) / cell).astype(int)
        i1 = np.floor((hi_t[k] - origin) / cell).astype(int)
        for i in range(i0[0], i1[0] + 1):
            for j in range(i0[1], i1[1] + 1):
                for l in range(i0[2], i1[2] + 1):
                    grid.setdefault((i, j, l), []).append(k)
    pairs_e, pairs_t = [], []
    for ei, (a, b) in enumerate(E):
        lo = np.minimum(X[a], X[b])
        hi = np.maximum(X[a], X[b])
        i0 = np.floor((lo - origin) / cell).astype(int)
        i1 = np.floor((hi - origin) / cell).astype(int)
        cand = set()
        for i in range(i0[0], i1[0] + 1):
            for j in range(i0[1], i1[1] + 1):
                for l in range(i0[2], i1[2] + 1):
                    cand.update(grid.get((i, j, l), ()))
        for k in cand:
            t = TT[k]
            if a in t or b in t:
                continue
            pairs_e.append(ei)
            pairs_t.append(k)
    if not pairs_e:
        return set() if pairs else 0
    pe, pt = np.array(pairs_e), np.array(pairs_t)
    hit = _seg_tri(X[E[pe, 0]], X[E[pe, 1]], X[TT[pt, 0]], X[TT[pt, 1]], X[TT[pt, 2]])
    if pairs:
        return {(int(E[e, 0]), int(E[e, 1]), int(tm[k])) for e, k in zip(pe[hit], pt[hit])}
    return int(hit.sum())


def eye_clearance(V0, X, eyes, r):
    """Per eye: the smallest (distance to the eyeball centre − radius) of head vertices near the eye, at rest and
    deformed (negative = inside the eyeball), and how many vertices go inside that were outside at rest."""
    out = {}
    for name, c, rad in eyes:
        near = np.linalg.norm(V0 - c, axis=1) < 1.6 * rad
        d0 = np.linalg.norm(V0[near] - c, axis=1) - rad
        d1 = np.linalg.norm(X[near] - c, axis=1) - rad
        out[name] = dict(rest_min=float(d0.min() / r), deformed_min=float(d1.min() / r),
                         new_inside=int(((d0 >= 0) & (d1 < 0)).sum()))
    return out


def smoothness(V0, X, T):
    """Mean |uniform Laplacian of the displacement| / mean |displacement| over moving vertices (lower = smoother)."""
    D = X - V0
    E = G.edges_of_tris(T)
    n = len(V0)
    acc = np.zeros((n, 3))
    cnt = np.zeros(n)
    np.add.at(acc, E[:, 0], D[E[:, 1]])
    np.add.at(acc, E[:, 1], D[E[:, 0]])
    np.add.at(cnt, E[:, 0], 1)
    np.add.at(cnt, E[:, 1], 1)
    lap = D - acc / np.maximum(cnt, 1)[:, None]
    mv = np.linalg.norm(D, axis=1) > 1e-9
    if not mv.any():
        return 0.0
    return float(np.linalg.norm(lap[mv], axis=1).mean() / np.linalg.norm(D[mv], axis=1).mean())


def edge_strain(V0, X, T):
    """Largest relative change of an edge's length (stretch / squash peaks: seams of a falloff show here)."""
    E = G.edges_of_tris(T)
    l0 = np.linalg.norm(V0[E[:, 0]] - V0[E[:, 1]], axis=1)
    l1 = np.linalg.norm(X[E[:, 0]] - X[E[:, 1]], axis=1)
    s = l1 / np.maximum(l0, 1e-300)
    return dict(stretch_max=float(s.max()), squash_min=float(s.min()), p99=float(np.percentile(s, 99)),
                p1=float(np.percentile(s, 1)))


def mirror_partners(V, plane_normal=(1.0, 0.0, 0.0), tol=None):
    """Row of each vertex's mirror image (nearest vertex to the reflection), -1 if none within `tol`."""
    n = np.asarray(plane_normal, float)
    n = n / np.linalg.norm(n)
    Rf = V - 2 * (V @ n)[:, None] * n
    ext = np.linalg.norm(V.max(0) - V.min(0))
    tol = tol or 1e-4 * ext
    out = np.full(len(V), -1)
    for s in range(0, len(V), 512):
        d = np.linalg.norm(Rf[s:s + 512, None] - V[None], axis=2)
        k = d.argmin(1)
        good = d[np.arange(len(k)), k] < tol
        out[s:s + 512] = np.where(good, k, -1)
    return out


def symmetry_error(V0, X, partners):
    """max / mean |d_v − mirror(d_partner)| relative to max |d| (0 = perfectly mirrored motion)."""
    D = X - V0
    ok = partners >= 0
    Dm = D[partners[ok]] * np.array([-1.0, 1.0, 1.0])
    err = np.linalg.norm(D[ok] - Dm, axis=1)
    big = np.linalg.norm(D, axis=1).max() + 1e-300
    return dict(max=float(err.max() / big), mean=float(err.mean() / big))


def feature_ratios(P, rows: dict) -> dict:
    """Proportions of the face read from marker rows: eye apertures and mouth opening relative to their widths, mouth
    width and brow height relative to the eye width."""
    def g(n):
        return P[rows[n]]

    out = {}
    for s in "RL":
        w = np.linalg.norm(g(f"eye_out_{s}") - g(f"eye_in_{s}"))
        out[f"eye_aperture_{s}"] = float(np.linalg.norm(g(f"lid_up_{s}") - g(f"lid_lo_{s}")) / w)
        out[f"brow_height_{s}"] = float((g(f"brow_mid_{s}")[1] - g(f"lid_up_{s}")[1]) / w)
    mw = np.linalg.norm(g("mouth_R") - g("mouth_L"))
    ew = np.linalg.norm(g("eye_out_R") - g("eye_in_R"))
    out["mouth_opening"] = float(np.linalg.norm(g("stomion_up") - g("stomion_lo")) / mw)
    out["mouth_width"] = float(mw / ew)
    out["nose_to_lip"] = float(np.linalg.norm(g("subnasale") - g("lip_up_out")) / ew)
    out["chin_height"] = float(np.linalg.norm(g("lip_lo_out") - g("menton")) / ew)
    return out


def source_feature_ratios(S, lm: dict) -> dict:
    """The same proportions on a MediaPipe shape, `lm` = marker name -> landmark index (features.MARKER_MAP)."""
    return feature_ratios(S, lm)


def direction_fidelity(V0, X, rows, src_d, R):
    """Per marker: cosine between the target's displacement and the source displacement turned into the target frame
    (1 = same direction), for markers that move noticeably in the source."""
    out = {}
    for name, (row, ds) in zip(rows, zip(rows.values(), src_d)):
        dt_ = X[row] - V0[row]
        dsr = R @ ds
        if np.linalg.norm(dsr) < 1e-9 or np.linalg.norm(dt_) < 1e-12:
            continue
        out[name] = float(dt_ @ dsr / (np.linalg.norm(dt_) * np.linalg.norm(dsr)))
    return out
