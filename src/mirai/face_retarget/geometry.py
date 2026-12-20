"""Small NumPy geometry kernels: closest points on triangle meshes, per-triangle frames and gradients, Laplacians,
thin-plate splines. No SciPy (the reference PC's pinned NumPy 2.2.6 is the only numerical package).

Promoted unchanged from `experiments/face_retargeting_spike/geometry.py` (AD-051 §9, A-1 Manu 2026-12-20); the spike
stays the equivalence oracle (`tests/test_face_retarget_equivalence.py`).
"""

from __future__ import annotations

import numpy as np


def closest_on_triangles(P: np.ndarray, V: np.ndarray, T: np.ndarray, chunk: int = 128):
    """For every point in P the closest point on the triangles V[T]: (tri index, barycentric (k, 3), point, dist).
    Ericson's region test, vectorised over all triangles for a chunk of points."""
    A, B, C = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    AB, AC = B - A, C - A
    out_t = np.empty(len(P), dtype=np.int64)
    out_b = np.empty((len(P), 3))
    out_p = np.empty((len(P), 3))
    out_d = np.empty(len(P))
    for s in range(0, len(P), chunk):
        p = P[s:s + chunk, None, :]
        AP = p - A
        d1, d2 = (AB * AP).sum(-1), (AC * AP).sum(-1)
        BP = p - B
        d3, d4 = (AB * BP).sum(-1), (AC * BP).sum(-1)
        CP = p - C
        d5, d6 = (AB * CP).sum(-1), (AC * CP).sum(-1)
        va = d3 * d6 - d5 * d4
        vb = d5 * d2 - d1 * d6
        vc = d1 * d4 - d3 * d2
        n = p.shape[0]
        u = np.zeros((n, len(T)))
        v = np.zeros((n, len(T)))
        w = np.zeros((n, len(T)))
        done = np.zeros((n, len(T)), bool)

        def put(mask, uu, vv, ww):
            m = mask & ~done
            u[m], v[m], w[m] = uu[m] if np.ndim(uu) else uu, vv[m] if np.ndim(vv) else vv, ww[m] if np.ndim(ww) else ww
            done[m] = True

        put((d1 <= 0) & (d2 <= 0), 1.0, 0.0, 0.0)
        put((d3 >= 0) & (d4 <= d3), 0.0, 1.0, 0.0)
        put((d6 >= 0) & (d5 <= d6), 0.0, 0.0, 1.0)
        with np.errstate(divide="ignore", invalid="ignore"):
            t_ab = d1 / (d1 - d3)
            put((vc <= 0) & (d1 >= 0) & (d3 <= 0), 1 - t_ab, t_ab, 0.0 * t_ab)
            t_ac = d2 / (d2 - d6)
            put((vb <= 0) & (d2 >= 0) & (d6 <= 0), 1 - t_ac, 0.0 * t_ac, t_ac)
            t_bc = (d4 - d3) / ((d4 - d3) + (d5 - d6))
            put((va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0), 0.0 * t_bc, 1 - t_bc, t_bc)
            den = 1.0 / (va + vb + vc)
            vv, ww = vb * den, vc * den
            put(np.ones_like(done), 1 - vv - ww, vv, ww)
        Q = u[..., None] * A + v[..., None] * B + w[..., None] * C
        D = ((Q - p) ** 2).sum(-1)
        D[~np.isfinite(D)] = np.inf
        k = np.argmin(D, axis=1)
        r = np.arange(n)
        out_t[s:s + n] = k
        out_b[s:s + n] = np.stack([u[r, k], v[r, k], w[r, k]], 1)
        out_p[s:s + n] = Q[r, k]
        out_d[s:s + n] = np.sqrt(D[r, k])
    return out_t, out_b, out_p, out_d


def tri_normals(V, T, unit=True):
    n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    return n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-300) if unit else n


def vertex_normals(V, T):
    n = tri_normals(V, T, unit=False)
    vn = np.zeros_like(V)
    for k in range(3):
        np.add.at(vn, T[:, k], n)
    return vn / (np.linalg.norm(vn, axis=1, keepdims=True) + 1e-300)


def tri_areas(V, T):
    return 0.5 * np.linalg.norm(tri_normals(V, T, unit=False), axis=1)


def frame4(V, T):
    """Sumner & Popović 2004 §3: per triangle the 3×3 frame [v2−v1, v3−v1, v4−v1] with v4 = v1 + n / sqrt(|n|)."""
    e1 = V[T[:, 1]] - V[T[:, 0]]
    e2 = V[T[:, 2]] - V[T[:, 0]]
    n = np.cross(e1, e2)
    n = n / np.sqrt(np.linalg.norm(n, axis=1, keepdims=True) + 1e-300)
    return np.stack([e1, e2, n], axis=2)  # columns


def deformation_gradients(V0, V1, T):
    """Q_j = Ṽ_j · V_j⁻¹ per triangle (3×3, maps rest edge/normal frame to deformed)."""
    F0, F1 = frame4(V0, T), frame4(V1, T)
    return F1 @ np.linalg.inv(F0)


def polar_rotation(F):
    """Nearest proper rotation of each 3×3 (SVD)."""
    U, _, Vt = np.linalg.svd(F)
    d = np.sign(np.linalg.det(U @ Vt))
    U[:, :, 2] *= d[:, None]
    return U @ Vt


def gradient_operator(V, T):
    """Per triangle the gradients of the three hat functions (m, 3, 3): grad[j, k] = ∇φ_k on triangle j."""
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    n = np.cross(b - a, c - a)
    dbl = np.linalg.norm(n, axis=1, keepdims=True)
    nu = n / (dbl + 1e-300)
    g = np.empty((len(T), 3, 3))
    g[:, 0] = np.cross(nu, c - b) / (dbl + 1e-300)
    g[:, 1] = np.cross(nu, a - c) / (dbl + 1e-300)
    g[:, 2] = np.cross(nu, b - a) / (dbl + 1e-300)
    return g, 0.5 * dbl[:, 0]


def poisson_matrix(V, T, weight):
    """Dense L = Σ_j w_j·A_j·G_jᵀG_j (the cotangent Laplacian scaled per triangle) and the gradient operator."""
    g, area = gradient_operator(V, T)
    n = len(V)
    L = np.zeros((n, n))
    wa = weight * area
    for k in range(3):
        for l in range(3):
            vals = wa * (g[:, k] * g[:, l]).sum(1)
            np.add.at(L, (T[:, k], T[:, l]), vals)
    return L, g, area


def poisson_rhs(T, g, area, weight, J, n):
    """b = Σ_j w_j·A_j·G_jᵀ·J_jᵀ: J (m, 3, 3) the target Jacobians (rows = output coordinate)."""
    b = np.zeros((n, 3))
    wa = (weight * area)[:, None]
    for k in range(3):
        # contribution to vertex T[:,k]: wa * (J @ g_k)
        contrib = wa * np.einsum("mij,mj->mi", J, g[:, k])
        np.add.at(b, T[:, k], contrib)
    return b


def uniform_laplacian(n, E):
    L = np.zeros((n, n))
    np.add.at(L, (E[:, 0], E[:, 1]), -1.0)
    np.add.at(L, (E[:, 1], E[:, 0]), -1.0)
    L[np.arange(n), np.arange(n)] = -L.sum(1)
    return L


def edges_of_tris(T):
    E = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), axis=1)
    return np.unique(E, axis=0)


class TPS:
    """3-D thin-plate spline (kernel φ(r) = r, the biharmonic kernel in 3-D) with an affine part and regularisation."""

    def __init__(self, src: np.ndarray, dst: np.ndarray, reg: float = 0.0):
        self.src = src
        k = len(src)
        K = np.linalg.norm(src[:, None] - src[None], axis=2)
        K = K + reg * np.eye(k)
        Pm = np.hstack([np.ones((k, 1)), src])
        A = np.zeros((k + 4, k + 4))
        A[:k, :k], A[:k, k:], A[k:, :k] = K, Pm, Pm.T
        rhs = np.zeros((k + 4, 3))
        rhs[:k] = dst
        sol = np.linalg.lstsq(A, rhs, rcond=None)[0]
        self.w, self.a = sol[:k], sol[k:]

    def __call__(self, X):
        K = np.linalg.norm(X[:, None] - self.src[None], axis=2)
        return K @ self.w + np.hstack([np.ones((len(X), 1)), X]) @ self.a
