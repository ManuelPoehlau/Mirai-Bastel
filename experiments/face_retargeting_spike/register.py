"""Correspondence between MediaPipe's face surface and the character: markers -> similarity -> thin-plate warp ->
regularised closest-point fit (non-rigid ICP in the spirit of Amberg et al. 2007, with a Laplacian instead of per-vertex
affine stiffness) -> per target vertex / triangle a location on the fitted source surface and a coverage weight.

The fit is done once per character on a *neutral* source shape (MediaPipe's canonical face by default). Because every
MediaPipe frame of every performer has the same 468-vertex topology, the result - "target vertex v lies on source
triangle s at barycentric b" - is reusable for every recording (research doc §4).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

import geometry as G
import mediapipe_face as mf
from features import MARKER_MAP, resample


@dataclass
class Fit:
    srt: tuple  # similarity source -> target object space (s, R, t)
    S_sim: np.ndarray  # source neutral after the similarity
    S_tps: np.ndarray  # after the thin-plate warp
    S_fit: np.ndarray  # after the closest-point refinement
    src_idx: np.ndarray  # landmark index of each marker pair
    dst: np.ndarray  # target position of each marker pair
    kind: list  # "point" / "contour"
    log: list


def _arc_params(P):
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    return s / s[-1]


def _on_polyline(poly, u):
    s = _arc_params(poly)
    return np.stack([np.interp(u, s, poly[:, k]) for k in range(3)], 1)


def marker_pairs(S0: np.ndarray, T_mp: np.ndarray, mk: dict):
    """(landmark indices, target positions, kinds): the point markers of `features.MARKER_MAP` plus every vertex of
    MediaPipe's lid and inner-lip contours, placed on the character's lid margin / lip line at the same relative arc
    length (corner to corner, upper and lower half separately)."""
    loops = mf.boundary_loops(T_mp)
    idx, dst, kind = [], [], []
    for name, lm in MARKER_MAP.items():
        if name in mk["points"]:
            idx.append(lm)
            dst.append(mk["points"][name])
            kind.append("point")
    spec = [("eye_R", mf.EYE_IN["R"], mf.EYE_OUT["R"], mf.LID_UP["R"]),
            ("eye_L", mf.EYE_IN["L"], mf.EYE_OUT["L"], mf.LID_UP["L"]),
            ("lips", mf.MOUTH_IN["R"], mf.MOUTH_IN["L"], mf.UPPER_LIP_IN)]
    for loop_name, start, end, upper_mark in spec:
        a, b = mf.contour_halves(loops[loop_name], start, end)
        upper, lower = (a, b) if upper_mark in a else (b, a)
        for half, path in (("upper", upper), ("lower", lower)):
            u = _arc_params(S0[path])
            pos = _on_polyline(mk["contours"][loop_name][half], u)
            for k, (lm, p) in enumerate(zip(path, pos)):
                if lm in idx:
                    continue
                idx.append(lm)
                dst.append(p)
                kind.append("contour")
    return np.asarray(idx), np.asarray(dst), kind


def fit(S0: np.ndarray, T_mp: np.ndarray, V: np.ndarray, T: np.ndarray, outer: np.ndarray, mk: dict, scale_unit: float,
        alphas=(30.0, 10.0, 3.0, 1.0, 0.5), marker_weight=50.0, iters_per_alpha=2) -> Fit:
    """Fit the neutral source S0 (cm) onto the target (object space). `scale_unit` = the target's eye radius (the
    distance unit for rejection thresholds)."""
    idx, dst, kind = marker_pairs(S0, T_mp, mk)
    log = []
    pts = np.array([k == "point" for k in kind])
    srt = mf.similarity(S0[idx[pts]], dst[pts])
    S_sim = mf.apply(srt, S0)
    tps = G.TPS(S_sim[idx], dst, reg=0.02 * scale_unit)
    S_tps = tps(S_sim)
    log.append(f"similarity scale {srt[0]:.5f} (target units per cm); marker rms after similarity "
               f"{np.sqrt(((S_sim[idx] - dst) ** 2).sum(1).mean()) / scale_unit:.3f} r, after TPS "
               f"{np.sqrt(((S_tps[idx] - dst) ** 2).sum(1).mean()) / scale_unit:.3f} r")
    # closest-point refinement onto the outer skin
    Tout = T[outer[T].all(1)]
    n_t = G.tri_normals(V, Tout)
    E = G.edges_of_tris(T_mp)
    L = G.uniform_laplacian(len(S0), E)
    ref_lap = L @ S_tps
    X = S_tps.copy()
    loops = mf.boundary_loops(T_mp)
    oval = np.zeros(len(S0), bool)
    oval[loops["oval"]] = True
    for alpha in alphas:
        for _ in range(iters_per_alpha):
            ti, _, cp, d = G.closest_on_triangles(X, V, Tout)
            nx = G.vertex_normals(X, T_mp)
            ok = (d < 0.6 * scale_unit) & ((nx * n_t[ti]).sum(1) > 0.3)
            w = np.where(ok, 1.0, 0.0) * np.where(oval, 0.3, 1.0)
            A = alpha * (L.T @ L) + np.diag(w)
            rhs = alpha * (L.T @ ref_lap) + w[:, None] * cp
            A[idx, idx] += marker_weight
            rhs[idx] += marker_weight * dst
            X = np.linalg.solve(A, rhs)
        res = np.sqrt(((X[idx] - dst) ** 2).sum(1))
        log.append(f"alpha {alpha}: data pairs {int(ok.sum())}/{len(X)}, surface distance median "
                   f"{np.median(d[ok]) / scale_unit:.4f} r, marker rms {np.sqrt((res ** 2).mean()) / scale_unit:.4f} r")
    return Fit(srt, S_sim, S_tps, X, idx, dst, kind, log)


@dataclass
class Correspondence:
    v_tri: np.ndarray  # per target vertex: source triangle
    v_bary: np.ndarray  # per target vertex: barycentric on it
    v_dist: np.ndarray  # distance to the fitted source surface
    v_weight: np.ndarray  # coverage weight 0..1
    t_tri: np.ndarray  # per target triangle (centroid)
    t_bary: np.ndarray
    t_weight: np.ndarray


def graph_distance(P, E, sources):
    """Dijkstra-free approximation: Bellman-Ford sweeps over edges (468 vertices: a few hundred sweeps at most)."""
    n = len(P)
    d = np.full(n, np.inf)
    d[sources] = 0.0
    lw = np.linalg.norm(P[E[:, 0]] - P[E[:, 1]], axis=1)
    for _ in range(n):
        nd = d.copy()
        np.minimum.at(nd, E[:, 0], d[E[:, 1]] + lw)
        np.minimum.at(nd, E[:, 1], d[E[:, 0]] + lw)
        if np.array_equal(nd, d):
            break
        d = nd
    return d


def smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def correspond(S_fit, T_mp, V, T, scale_unit, near=0.25, far=0.9, oval_band=1.2) -> Correspondence:
    """Target vertices and triangle centroids -> closest point on the fitted source. Coverage weight =
    (distance falloff from `near`·r to `far`·r) × (graph distance from MediaPipe's outer oval, ramp over
    `oval_band`·r): no transfer where MediaPipe has no surface, a soft seam where its unreliable outline lies.
    The eye and mouth holes get no falloff of their own (`PROVISIONAL` values)."""
    loops = mf.boundary_loops(T_mp)
    E = G.edges_of_tris(T_mp)
    d_oval = graph_distance(S_fit, E, loops["oval"])
    w_src = smoothstep(d_oval / (oval_band * scale_unit))
    vt, vb, _, vd = G.closest_on_triangles(V, S_fit, T_mp)
    cen = V[T].mean(1)
    tt, tb, _, td = G.closest_on_triangles(cen, S_fit, T_mp)

    def weight(tri, bary, dist):
        w_o = (bary * w_src[T_mp[tri]]).sum(1)
        w_d = 1.0 - smoothstep((dist / scale_unit - near) / (far - near))
        return w_o * w_d

    return Correspondence(vt, vb, vd, weight(vt, vb, vd), tt, tb, weight(tt, tb, td))
