"""Deformation Transfer with soft anchors (Sumner & Popović 2004 + soft position constraints), in the target's local
surface frame, and the eyeball guard - the residual half of the hybrid (AD-051 §9).

Per source triangle the deformation gradient Q = Ṽ·V⁻¹, carried to the target triangles through the correspondence
(`register.correspond`), turned into the target's local surface frame (Q' = R·Q·Rᵀ, R = rotation of the fit at that
source triangle) and the target positions found by one linear least-squares (Poisson) solve. Every vertex with zero
coverage weight is held at rest (Dirichlet), so the back of the head, ears and neck cannot drift. Non-skin triangles
(mouth bag, eye sockets, inner lids) get a low stiffness so they follow the lips and lids instead of holding them.

Promoted from `experiments/face_retargeting_spike/transfer.py` (A-1, Manu 2026-12-20): the `dt` path and `eye_guard`
unchanged; the comparison methods (rbf, dense) stay in the spike. The only change (AD-051 §9 extension 1): an anchor is
a barycentric point on the target (three rows and weights) instead of one row - the constraint
μ·‖Σ wₖ·x_cₖ − p‖² adds μ·w·wᵀ to the three rows; a vertex anchor (w = 1, 0, 0) adds exactly the spike's μ on its
row, so the result is bit-identical (`tests/test_face_retarget_equivalence.py`).

Memory (AD-052 §9, E-11): the anchored system is ``L_ff + μ·U·Uᵀ`` (U: free rows × anchors, the barycentric weights),
solved with the Woodbury identity on the plain inverse - ``x = y − Z·K⁻¹·(Uᵀ·y)``, ``y = L_ff⁻¹·rhs``,
``Z = L_ff⁻¹·U``, ``K = I/μ + Uᵀ·Z`` - so only ``L_ff⁻¹`` is held densely (no copy of ``L_ff``, no second inverse) and
the free-fixed coupling ``L_fc`` (a few hundred non-zeros) is stored sparse. A new anchor set (the quick tier) costs one
``L_ff⁻¹·U`` product instead of a dense inverse. Equal to the dense anchored inverse to ~1e-13 r (the spike oracle).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import geometry as G

ANCHOR_MU = 4.0  # PROVISIONAL (research doc §3.4): strong enough to carry the brows, weak enough to stay smooth


@dataclass
class TransferSetup:
    """Everything that does not depend on the frame: built once per character (and solver factorised once).
    Anchors: `marker_idx` (k,) the source landmark of each, `anchor_rows` (k, 3) its target rows, `anchor_weights`
    (k, 3) its barycentric weights."""

    V: np.ndarray
    T: np.ndarray
    srt: tuple  # source -> target similarity
    S_sim: np.ndarray
    S_fit: np.ndarray
    T_mp: np.ndarray
    corr: object
    outer: np.ndarray
    marker_idx: np.ndarray
    anchor_rows: np.ndarray
    anchor_weights: np.ndarray
    skin_stiffness: float = 1.0
    inner_stiffness: float = 0.02
    cache: dict = field(default_factory=dict)

    @property
    def R(self):
        return self.srt[1]

    @property
    def s(self):
        return self.srt[0]

    def with_anchors(self, marker_idx, anchor_rows, anchor_weights) -> "TransferSetup":
        """The same setup with other anchors (the quick tier, design §5.3): the fit, the correspondence and the plain
        Poisson factorisation are shared; only the anchored inverse is rebuilt."""
        keep = {k: v for k, v in self.cache.items()
                if not (isinstance(k, tuple) and k[0] == "anchored") and k != "anchor_terms"}  # both name the anchors
        return TransferSetup(self.V, self.T, self.srt, self.S_sim, self.S_fit, self.T_mp, self.corr, self.outer,
                             np.asarray(marker_idx, dtype=np.int64), np.asarray(anchor_rows, dtype=np.int64),
                             np.asarray(anchor_weights, dtype=np.float64), self.skin_stiffness, self.inner_stiffness,
                             keep)

    def fixed(self):
        """Rows held at rest in the DT solve: zero coverage weight and every incident triangle without weight."""
        if "fixed" not in self.cache:
            tw = np.zeros(len(self.V))
            np.maximum.at(tw, self.T.ravel(), np.repeat(self.corr.t_weight, 3))
            self.cache["fixed"] = (self.corr.v_weight <= 1e-6) & (tw <= 1e-6)
        return self.cache["fixed"]

    def solver(self):
        """(free rows, fixed rows, L_ff⁻¹, L_fc, g, area, stiffness) - the Poisson system factorised once (dense inverse:
        the free block is ~1.5-2k rows for this head; per frame the solve is one matrix product). `L_fc` is a
        `SparseBlock` (only its non-zeros are held, AD-052 §9)."""
        if "solver" not in self.cache:
            kappa = np.where(self.outer[self.T].all(1), self.skin_stiffness, self.inner_stiffness)
            L, g, area = G.poisson_matrix(self.V, self.T, kappa)
            fix = self.fixed()
            free = np.where(~fix)[0]
            fixed = np.where(fix)[0]
            Linv = np.linalg.inv(L[np.ix_(free, free)])
            Lfc = SparseBlock(L[np.ix_(free, fixed)])
            del L  # the dense n × n matrix is not kept (AD-052 §9)
            self.cache["solver"] = (free, fixed, Linv, Lfc, g, area, kappa)
        return self.cache["solver"]

    def anchor_terms(self):
        """Per anchor its free-row positions and weights (k, 3) (-1 = a fixed row: its known position goes to the
        right-hand side) - shared by the matrix and the right-hand side."""
        if "anchor_terms" not in self.cache:
            free = self.solver()[0]
            pos = np.full(len(self.V), -1, dtype=np.int64)
            pos[free] = np.arange(len(free))
            self.cache["anchor_terms"] = pos[self.anchor_rows] if len(self.anchor_rows) else np.zeros((0, 3), np.int64)
        return self.cache["anchor_terms"]

    def anchor_basis(self) -> np.ndarray:
        """U (free rows × k): column k holds anchor k's barycentric weights on its free rows (a row named twice adds
        up), so the anchored matrix is ``L_ff + μ·U·Uᵀ`` - exactly the μ·wᵢ·wⱼ terms the dense form added."""
        rows = self.anchor_terms()
        W = self.anchor_weights
        U = np.zeros((len(self.solver()[0]), len(rows)))
        for k in range(len(rows)):
            for i in range(3):
                if rows[k, i] >= 0 and W[k, i] != 0.0:
                    U[rows[k, i], k] += W[k, i]
        return U

    def anchored_solver(self, mu) -> "AnchoredSolve":
        """The same system with soft position constraints μ·‖Σ wₖ·x_cₖ − p‖² at the anchors, as a low-rank update of
        the plain inverse (Woodbury, AD-052 §9): once per anchor set and μ, one (free × k) product."""
        key = ("anchored", mu)
        if key not in self.cache:
            Linv = self.solver()[2]
            U = self.anchor_basis()
            Z = Linv @ U
            K = np.eye(U.shape[1]) / mu + U.T @ Z
            self.cache[key] = AnchoredSolve(Linv, U, Z, np.linalg.inv(K) if len(K) else K)
        return self.cache[key]


class SparseBlock:
    """A mostly-zero dense block kept as its non-zeros (row, column, value); ``block @ X`` sums them per row."""

    def __init__(self, M: np.ndarray) -> None:
        self.shape = M.shape
        self.rows, self.cols = np.nonzero(M)
        self.vals = M[self.rows, self.cols]

    def __matmul__(self, X: np.ndarray) -> np.ndarray:
        X = np.asarray(X, dtype=np.float64)
        out = np.zeros((self.shape[0],) + X.shape[1:])
        np.add.at(out, self.rows, self.vals.reshape((-1,) + (1,) * (X.ndim - 1)) * X[self.cols])
        return out

    @property
    def nbytes(self) -> int:
        return int(self.rows.nbytes + self.cols.nbytes + self.vals.nbytes)


@dataclass
class AnchoredSolve:
    """``(L_ff + μ·U·Uᵀ)⁻¹`` applied without forming it (Woodbury): ``x = y − Z·(K⁻¹·(Uᵀ·y))``, ``y = L_ff⁻¹·rhs``.
    `Linv` is the plain inverse shared with the setup (not a copy)."""

    Linv: np.ndarray
    U: np.ndarray
    Z: np.ndarray
    Kinv: np.ndarray

    def __matmul__(self, rhs: np.ndarray) -> np.ndarray:
        y = self.Linv @ rhs
        if not self.U.shape[1]:
            return y
        return y - self.Z @ (self.Kinv @ (self.U.T @ y))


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
    """Deformation Transfer: target positions (n, 3). `anchors` = μ > 0 adds soft position constraints at the anchors:
    each anchor point is pulled toward its rest position + the landmark's displacement (scaled by the global
    similarity), so a large sliding motion (brows over the skull, mouth corners) is carried in full instead of being
    absorbed by the strain-only solve; between the anchors the gradients still shape the skin."""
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
        Ainv = setup.anchored_solver(anchors)
        rows, W, cr = setup.anchor_terms(), setup.anchor_weights, setup.anchor_rows
        d = setup.s * (S1 - S0)[setup.marker_idx] @ setup.R.T
        rhs = rhs.copy()
        for k in range(len(rows)):
            wk = W[k]
            live = [i for i in range(3) if wk[i] != 0.0]
            if not any(rows[k, i] >= 0 for i in live):
                continue
            if len(live) == 1:  # a vertex anchor: the spike's own arithmetic, bit for bit
                i = live[0]
                rest, cover = setup.V[cr[k, i]], setup.corr.v_weight[cr[k, i]]
            else:
                rest = sum(wk[i] * setup.V[cr[k, i]] for i in live)
                cover = sum(wk[i] * setup.corr.v_weight[cr[k, i]] for i in live)
            target = rest + cover * d[k]
            known = sum((wk[i] * setup.V[cr[k, i]] for i in live if rows[k, i] < 0), np.zeros(3))
            goal = target - known if any(rows[k, i] < 0 for i in live) else target
            for i in live:
                if rows[k, i] >= 0:
                    rhs[rows[k, i]] += anchors * wk[i] * goal if len(live) > 1 else anchors * goal
        X[free] = Ainv @ rhs
        return X
    X[free] = Linv @ rhs
    return X


def eye_guard(V0, X, eyes, reach=1.6, smooth_steps=3, T=None, hold=None):
    """Keep the lids off the character's own eyeballs (research doc §6.1): no vertex near an eye may end up nearer the
    eyeball centre than min(its rest distance, the radius) - vertices that were outside stay outside, vertices that
    already sat inside at rest (socket lining) go no deeper. The correction is radial (the lid slides over the ball,
    as the lid bones do, AD-043) and is blended into the neighbours with a few uniform smoothing steps of the
    correction field, then enforced once more. A geometric guard, not a lid model: the eyeballs only rotate about
    their centres (gaze), so it holds for every gaze. `hold` (n,) bool: rows the blending must not move (a locked
    region, AD-052 §5) - only their own hard correction applies to them."""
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
                if hold is not None:
                    field[hold & ~hit] = 0.0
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
