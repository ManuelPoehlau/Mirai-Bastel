"""Correspondence between MediaPipe's face surface and the character: markers -> similarity -> thin-plate warp ->
regularised closest-point fit (non-rigid ICP in the spirit of Amberg et al. 2007, with a Laplacian instead of per-vertex
affine stiffness) -> per target vertex / triangle a location on the fitted source surface and a coverage weight.

The fit is done once per character on a *neutral* source shape (MediaPipe's canonical face). Because every MediaPipe
frame of every performer has the same 468-vertex topology, the result - "target vertex v lies on source triangle s at
barycentric b" - is reusable for every recording.

Promoted from `experiments/face_retargeting_spike/register.py` (A-1, Manu 2026-12-20), behaviour unchanged. What
changed is only where the marker pairs come from (AD-051 §9 extensions): the spike read its 29 rule markers from the
proposer; here `marker_pairs` takes the point pairs the mapping's intent provides - each target position is the
anchor's barycentric rest position (a vertex anchor (w = 1, 0, 0) gives the vertex itself), disabled and group-violating
entries are simply not passed, extra correspondences come in like the 29 markers - plus the proposer's contours split
at the current corner anchors (`split_contours`; at the proposed corners the spike's split). `cancelled` is checked
between the stiffness steps and between the correspondence's chunks (AD-051 §9.1).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np

from . import geometry as G
from . import source as mf


class Cancelled(Exception):
    """A build was cancelled between two stages (AD-051 §9.1): it returns nothing."""


def _never() -> bool:
    return False


def check(cancelled: Callable[[], bool]) -> None:
    if cancelled():
        raise Cancelled()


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


def _ring_split(V, ring, inner_pos, outer_pos):
    """The proposer's lid split (features.gollum_markers), at the ring vertices nearest the two corner positions."""
    ring_l = list(ring)
    inner = ring_l[int(np.argmin(np.linalg.norm(V[ring] - inner_pos, axis=1)))]
    outer_c = ring_l[int(np.argmin(np.linalg.norm(V[ring] - outer_pos, axis=1)))]
    i, j = ring_l.index(inner), ring_l.index(outer_c)
    n = len(ring_l)
    a = [ring_l[(i + k) % n] for k in range((j - i) % n + 1)]
    b = [ring_l[(i - k) % n] for k in range((i - j) % n + 1)]
    upper, lower = (a, b) if V[a, 1].mean() > V[b, 1].mean() else (b, a)
    return V[upper], V[lower]


def split_contours(V: np.ndarray, contours: dict, corners: dict) -> dict:
    """The lid margins and the lip line as upper / lower polylines between the corners in `corners`
    (``eye_in_R`` … ``mouth_L`` -> object-space position; missing ones keep the proposer's split). At the proposed
    corners the result is the proposer's own (`features.gollum_markers`)."""
    out = {}
    for side in "RL":
        key = f"eye_{side}"
        c = contours[key]
        a, b = corners.get(f"eye_in_{side}"), corners.get(f"eye_out_{side}")
        if a is None or b is None or "ring" not in c:
            out[key] = c
            continue
        upper, lower = _ring_split(V, c["ring"], np.asarray(a, float), np.asarray(b, float))
        out[key] = dict(c, upper=upper, lower=lower)
    lips = contours["lips"]
    cr, cl = corners.get("mouth_R"), corners.get("mouth_L")
    if cr is None or cl is None or "line" not in lips:
        out["lips"] = lips
    else:
        lip = lips["line"]
        corner_R, corner_L = np.asarray(cr, float), np.asarray(cl, float)
        stomion_y = lips["stomion_y"]
        line = np.interp(V[lip, 0], [corner_R[0], 0, corner_L[0]], [corner_R[1], stomion_y, corner_L[1]])
        upper = lip[V[lip, 1] >= line - 1e-9]
        lower = lip[V[lip, 1] <= line + 1e-9]
        out["lips"] = dict(lips, upper=V[upper[np.argsort(V[upper, 0])]], lower=V[lower[np.argsort(V[lower, 0])]])
    return out


def marker_pairs(S0: np.ndarray, T_mp: np.ndarray, points, contours: dict):
    """(landmark indices, target positions, kinds): the point pairs `points` ((landmark, position) in order - the
    spike's `features.MARKER_MAP` markers, then extra correspondences) plus every vertex of MediaPipe's lid and
    inner-lip contours, placed on the character's lid margin / lip line at the same relative arc length (corner to
    corner, upper and lower half separately)."""
    loops = mf.boundary_loops(T_mp)
    idx, dst, kind = [], [], []
    for lm, p in points:
        idx.append(int(lm))
        dst.append(np.asarray(p, dtype=np.float64))
        kind.append("point")
    spec = [("eye_R", mf.EYE_IN["R"], mf.EYE_OUT["R"], mf.LID_UP["R"]),
            ("eye_L", mf.EYE_IN["L"], mf.EYE_OUT["L"], mf.LID_UP["L"]),
            ("lips", mf.MOUTH_IN["R"], mf.MOUTH_IN["L"], mf.UPPER_LIP_IN)]
    for loop_name, start, end, upper_mark in spec:
        a, b = mf.contour_halves(loops[loop_name], start, end)
        upper, lower = (a, b) if upper_mark in a else (b, a)
        for half, path in (("upper", upper), ("lower", lower)):
            u = _arc_params(S0[path])
            pos = _on_polyline(contours[loop_name][half], u)
            for k, (lm, p) in enumerate(zip(path, pos)):
                if lm in idx:
                    continue
                idx.append(lm)
                dst.append(p)
                kind.append("contour")
    return np.asarray(idx), np.asarray(dst), kind


def fit(S0: np.ndarray, T_mp: np.ndarray, V: np.ndarray, T: np.ndarray, outer: np.ndarray, pairs, scale_unit: float,
        alphas=(30.0, 10.0, 3.0, 1.0, 0.5), marker_weight=50.0, iters_per_alpha=2,
        cancelled: Callable[[], bool] = _never) -> Fit:
    """Fit the neutral source S0 (cm) onto the target (object space). `pairs` = `marker_pairs(...)`; `scale_unit` =
    the target's eye radius (the distance unit for rejection thresholds)."""
    idx, dst, kind = pairs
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
            check(cancelled)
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


#: points per cancellation check in `correspond` (a multiple of `closest_on_triangles`' own chunk of 128, so the
#: arithmetic per point is the same as one call over all points)
CORRESPOND_CHUNK = 512


def _closest_chunked(P, S_fit, T_mp, cancelled):
    parts = []
    for s in range(0, len(P), CORRESPOND_CHUNK):
        check(cancelled)
        parts.append(G.closest_on_triangles(P[s:s + CORRESPOND_CHUNK], S_fit, T_mp))
    if not parts:
        return G.closest_on_triangles(P, S_fit, T_mp)
    return tuple(np.concatenate([p[k] for p in parts]) for k in range(4))


def correspond(S_fit, T_mp, V, T, scale_unit, near=0.25, far=0.9, oval_band=1.2,
               cancelled: Callable[[], bool] = _never) -> Correspondence:
    """Target vertices and triangle centroids -> closest point on the fitted source. Coverage weight =
    (distance falloff from `near`·r to `far`·r) × (graph distance from MediaPipe's outer oval, ramp over
    `oval_band`·r): no transfer where MediaPipe has no surface, a soft seam where its unreliable outline lies.
    The eye and mouth holes get no falloff of their own (`PROVISIONAL` values)."""
    loops = mf.boundary_loops(T_mp)
    E = G.edges_of_tris(T_mp)
    d_oval = graph_distance(S_fit, E, loops["oval"])
    w_src = smoothstep(d_oval / (oval_band * scale_unit))
    vt, vb, _, vd = _closest_chunked(V, S_fit, T_mp, cancelled)
    cen = V[T].mean(1)
    tt, tb, _, td = _closest_chunked(cen, S_fit, T_mp, cancelled)

    def weight(tri, bary, dist):
        w_o = (bary * w_src[T_mp[tri]]).sum(1)
        w_d = 1.0 - smoothstep((dist / scale_unit - near) / (far - near))
        return w_o * w_d

    return Correspondence(vt, vb, vd, weight(vt, vb, vd), tt, tb, weight(tt, tb, td))
