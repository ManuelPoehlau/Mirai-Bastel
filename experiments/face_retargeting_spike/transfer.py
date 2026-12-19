"""Four ways to turn a source deformation S0 -> S1 (MediaPipe topology, aligned source space, cm) into a deformation
of the target's own mesh (object space), all with the same correspondence (`register.correspond`):

- ``rbf``      landmark displacements only (the markers), interpolated over the target with a thin-plate spline;
- ``dense``    every target vertex takes the displacement of its corresponding source point (barycentric), scaled by
               the global similarity - the common "wrap and copy the offsets" approach;
- ``dt``       Deformation Transfer (Sumner & Popović 2004): per source triangle the deformation gradient
               Q = Ṽ·V⁻¹, carried to the target triangles through the correspondence, and the target positions found
               by one linear least-squares (Poisson) solve - relative, scale-free motion on the target's own shape;
- ``dt_local`` the same with each Q turned into the target's local surface frame (Q' = R·Q·Rᵀ, R = rotation of the
               fit at that source triangle), so "outward along the skin" stays outward on a differently tilted surface.

Every method blends to "no motion" with the coverage weight, and the DT solve keeps every vertex with zero weight
fixed (Dirichlet), so the back of the head, ears and neck cannot drift. Non-skin triangles (mouth bag, eye sockets,
inner lids) get a low stiffness so they follow the lips and lids instead of holding them.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

import geometry as G


@dataclass
class TransferSetup:
    """Everything that does not depend on the frame: built once per character (and solver factorised once)."""

    V: np.ndarray
    T: np.ndarray
    srt: tuple  # source -> target similarity
    S_sim: np.ndarray
    S_fit: np.ndarray
    T_mp: np.ndarray
    corr: object
    outer: np.ndarray
    marker_idx: np.ndarray  # landmarks used as RBF centres
    marker_rows: np.ndarray  # target rows of those markers
    skin_stiffness: float = 1.0
    inner_stiffness: float = 0.02
    cache: dict = field(default_factory=dict)

    @property
    def R(self):
        return self.srt[1]

    @property
    def s(self):
        return self.srt[0]

    def fixed(self):
        """Rows held at rest in the DT solve: zero coverage weight and every incident triangle without weight."""
        if "fixed" not in self.cache:
            tw = np.zeros(len(self.V))
            np.maximum.at(tw, self.T.ravel(), np.repeat(self.corr.t_weight, 3))
            self.cache["fixed"] = (self.corr.v_weight <= 1e-6) & (tw <= 1e-6)
        return self.cache["fixed"]

    def solver(self):
        """(free rows, fixed rows, L_ff⁻¹, L_fc, g, area, stiffness) - the Poisson system factorised once (dense inverse:
        the free block is ~1.5-2k rows for this head; per frame the solve is one matrix product)."""
        if "solver" not in self.cache:
            kappa = np.where(self.outer[self.T].all(1), self.skin_stiffness, self.inner_stiffness)
            L, g, area = G.poisson_matrix(self.V, self.T, kappa)
            fix = self.fixed()
            free = np.where(~fix)[0]
            fixed = np.where(fix)[0]
            Lff = L[np.ix_(free, free)]
            Linv = np.linalg.inv(Lff)
            self.cache["solver"] = (free, fixed, Linv, L[np.ix_(free, fixed)], g, area, kappa)
        return self.cache["solver"]


    def anchored_solver(self, mu):
        """The same system with soft position constraints μ·‖x_m − p_m‖² at the marker rows (one more dense inverse,
        once per character and μ)."""
        key = ("anchored", mu)
        if key not in self.cache:
            free, fixed, _, Lfc, g, area, kappa = self.solver()
            L, _, _ = G.poisson_matrix(self.V, self.T, kappa)
            pos = {int(v): i for i, v in enumerate(free)}
            rows = np.array([pos[int(r)] for r in self.marker_rows if int(r) in pos])
            A = L[np.ix_(free, free)].copy()
            A[rows, rows] += mu
            self.cache[key] = (np.linalg.inv(A), rows)
        return self.cache[key]


def _vertex_average(Q, T_mp, n):
    """Area-free average of the incident triangles' matrices at each source vertex (smooth interpolation)."""
    acc = np.zeros((n, 3, 3))
    cnt = np.zeros(n)
    for k in range(3):
        np.add.at(acc, T_mp[:, k], Q)
        np.add.at(cnt, T_mp[:, k], 1.0)
    return acc / cnt[:, None, None]


def source_gradients(setup: TransferSetup, S0, S1, local: bool):
    """Q per source triangle, expressed in the target's object frame (and, `local`, the target's surface frame)."""
    Q = G.deformation_gradients(S0, S1, setup.T_mp)
    R = setup.R
    Q = R @ Q @ R.T  # into the target's object frame (the similarity's scale cancels)
    if local:
        if "R_fit" not in setup.cache:
            setup.cache["R_fit"] = G.polar_rotation(G.deformation_gradients(setup.S_sim, setup.S_fit, setup.T_mp))
        Rf = setup.cache["R_fit"]
        Q = Rf @ Q @ np.transpose(Rf, (0, 2, 1))
    return Q


def dt(setup: TransferSetup, S0, S1, local=False, weight_power=1.0, anchors=0.0):
    """Deformation Transfer: target positions (n, 3). `anchors` = μ > 0 adds soft position constraints at the markers:
    each marker vertex is pulled toward rest + the landmark's displacement (scaled by the global similarity, like
    `dense`), so a large sliding motion (brows over the skull, mouth corners) is carried in full instead of being
    absorbed by the strain-only solve; between the markers the gradients still shape the skin."""
    Q = source_gradients(setup, S0, S1, local)
    Qv = _vertex_average(Q, setup.T_mp, len(S0))
    c = setup.corr
    Qt = np.einsum("tk,tkij->tij", c.t_bary, Qv[setup.T_mp[c.t_tri]])
    w = c.t_weight[:, None, None] ** weight_power
    J = w * Qt + (1 - w) * np.eye(3)[None]
    free, fixed, Linv, Lfc, g, area, kappa = setup.solver()
    b = G.poisson_rhs(setup.T, g, area, kappa, J, len(setup.V))
    X = setup.V.copy()
    rhs = b[free] - Lfc @ setup.V[fixed]
    if anchors:
        Ainv, rows = setup.anchored_solver(anchors)
        d = setup.s * (S1 - S0)[setup.marker_idx] @ setup.R.T
        target = setup.V[setup.marker_rows] + setup.corr.v_weight[setup.marker_rows, None] * d
        keep = np.isin(setup.marker_rows, free[rows])
        rhs = rhs.copy()
        rhs[rows] += anchors * target[keep]
        X[free] = Ainv @ rhs
        return X
    X[free] = Linv @ rhs
    return X


def dense(setup: TransferSetup, S0, S1):
    d_src = S1 - S0
    c = setup.corr
    d = np.einsum("vk,vki->vi", c.v_bary, d_src[setup.T_mp[c.v_tri]])
    d = setup.s * d @ setup.R.T
    return setup.V + c.v_weight[:, None] * d


def rbf(setup: TransferSetup, S0, S1):
    d_src = (S1 - S0)[setup.marker_idx]
    d = setup.s * d_src @ setup.R.T
    tps = G.TPS(setup.V[setup.marker_rows], d, reg=0.0)
    return setup.V + setup.corr.v_weight[:, None] * tps(setup.V)


METHODS = {
    "rbf": lambda st, a, b: rbf(st, a, b),
    "dense": lambda st, a, b: dense(st, a, b),
    "dt": lambda st, a, b: dt(st, a, b, local=False),
    "dt_local": lambda st, a, b: dt(st, a, b, local=True),
    "dt_anchored": lambda st, a, b: dt(st, a, b, local=True, anchors=ANCHOR_MU),
}
ANCHOR_MU = 4.0  # PROVISIONAL (research doc §3.4): strong enough to carry the brows, weak enough to stay smooth


def eye_guard(V0, X, eyes, reach=1.6, smooth_steps=3, T=None):
    """Keep the lids off Gollum's own eyeballs (research doc §6.1): no vertex near an eye may end up nearer the
    eyeball centre than min(its rest distance, the radius) - vertices that were outside stay outside, vertices that
    already sat inside at rest (socket lining) go no deeper. The correction is radial (the lid slides over the ball,
    as Gollum's lid bones do, AD-043) and is blended into the neighbours with a few uniform smoothing steps of the
    correction field, then enforced once more. A geometric guard, not a lid model: the eyeballs only rotate about
    their centres (gaze), so it holds for every gaze."""
    X = X.copy()
    for _ in range(2):
        corr = np.zeros_like(X)
        hit = np.zeros(len(X), bool)
        for _, c, rad in eyes:
            near = np.where(np.linalg.norm(V0 - c, axis=1) < reach * rad)[0]
            d0 = np.linalg.norm(V0[near] - c, axis=1)
            v = X[near] - c
            d1 = np.linalg.norm(v, axis=1)
            floor = np.minimum(d0, rad)
            bad = d1 < floor
            idx = near[bad]
            corr[idx] = v[bad] / d1[bad, None] * (floor[bad] - d1[bad])[:, None]
            hit[idx] = True
        if not hit.any():
            break
        if T is not None and smooth_steps:
            E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
            E = np.unique(np.sort(E, 1), axis=0)
            deg = np.bincount(E.ravel(), minlength=len(X)).astype(float)
            field = corr.copy()
            for _ in range(smooth_steps):
                acc = np.zeros_like(field)
                np.add.at(acc, E[:, 0], field[E[:, 1]])
                np.add.at(acc, E[:, 1], field[E[:, 0]])
                avg = acc / np.maximum(deg, 1)[:, None]
                field = np.where(hit[:, None], corr, 0.5 * field + 0.5 * avg)
            corr = field
        X = X + corr
    for _, c, rad in eyes:  # hard guarantee after the blending
        near = np.where(np.linalg.norm(V0 - c, axis=1) < reach * rad)[0]
        d0 = np.linalg.norm(V0[near] - c, axis=1)
        v = X[near] - c
        d1 = np.linalg.norm(v, axis=1)
        floor = np.minimum(d0, rad) * (1 + 1e-9)
        bad = d1 < floor
        X[near[bad]] = c + v[bad] / d1[bad, None] * floor[bad, None]
    return X
