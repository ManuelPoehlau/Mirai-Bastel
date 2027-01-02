"""The per-frame solve (AD-053 §6.2): how much of each of the performer's expressions is in a frame.

Minimize over the weights w (one per active name):

    Σ_i ρ_i ‖x_i − n_i − Σ_k w_k d_ki‖² + β Σ_j ‖g_j(x) − g_j(n) − Σ_k w_k g_j(d_k)‖² + λ‖w‖² + μ‖w − p‖²

with `x` the jaw-removed frame, `n` the neutral, `d_k` the performer shapes, `ρ` 0 on the lid margins (lids have
their own path) and 1 elsewhere, `g_j` the gap between the j-th pair of inner-lip points (upper minus lower, the
mouth's opening: with β > 0 a rebuilt mouth is open exactly where the tracked one is - unweighted, nine pairs among
436 points let the solve trade the mouth's closure for a better nose; Manu's Praxistest 2026-12-27), `p` MediaPipe's
score of the same name („MediaPipe-Hilfe“, μ = 0 when off or where a frame has no score). „Begrenzt“: w ∈ [lo, hi],
solved exactly by a primal active set on the K × K Gram matrix `G` built once (projected gradient stopped after a
fixed count left the weights up to 0.1 off and frame-to-frame arbitrary); unbounded: the same quadratic solved
exactly (ridge). λ and μ are relative to trace(G)/K, so they do not depend on the face's size. NumPy only (no SciPy on
the reference PC). Constants `PROVISIONAL` (AD-053 §6.2, §12.1).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import prep
from .vocabulary import INDEX

LO, HI = 0.0, 1.2  # Lewis 2014 §7.5: bounds slightly relaxed beyond [0, 1]
LAMBDA_REL = 1e-3
PRIOR_REL = 0.1
LIP_GAP_WEIGHT = 25.0  # β: one lip pair's gap counts like 25 points
#: inner-lip point pairs, upper over lower (MediaPipe topology; 13/14 the midline, 78/308 the corners are shared)
LIP_PAIRS = ((191, 95), (80, 88), (81, 178), (82, 87), (13, 14), (312, 317), (311, 402), (310, 318), (415, 324))


@dataclass(frozen=True)
class Settings:
    bounded: bool = True
    prior: bool = False
    lo: float = LO
    hi: float = HI
    lambda_rel: float = LAMBDA_REL
    prior_rel: float = PRIOR_REL
    lip_gap: float = LIP_GAP_WEIGHT
    pose: bool = True
    carry: bool = True  # „Mitbewegung“: each expression brings the tracker's own motion outside its mask (AD-053 §18.7)

    def as_dict(self) -> dict:
        return {"bounded": self.bounded, "prior": self.prior, "lo": self.lo, "hi": self.hi,
                "lambda_rel": self.lambda_rel, "prior_rel": self.prior_rel, "lip_gap": self.lip_gap,
                "pose": self.pose, "carry": self.carry}


def point_weights() -> np.ndarray:
    rho = np.ones(prep.FACE)
    rho[prep.lid_margin_points()] = 0.0
    return rho


def _lip_gaps(X: np.ndarray) -> np.ndarray:
    """(…, 27): the upper-minus-lower vectors of the inner-lip pairs of (…, 468, 3)."""
    up, lo = (np.array(v) for v in zip(*LIP_PAIRS))
    return (X[..., up, :] - X[..., lo, :]).reshape(X.shape[:-2] + (3 * len(LIP_PAIRS),))


POSE_NAMES = ("tx", "ty", "tz", "rx", "ry", "rz", "scale", "depth")


def pose_basis(neutral: np.ndarray) -> np.ndarray:
    """(8, 468, 3) small whole-face motions about the neutral: three shifts, three turns about its centre, a uniform
    scale and a scale of depth alone, each normalised to 1 cm rms per point. „Kopf nachführen“ solves them with the
    expressions in every frame (unbounded, nearly free), so what the head alignment and MediaPipe's depth leave of the
    head's own motion is not read as an expression or a gap: on Manu's ROM take everything but the frames around the
    neutral range was red at the forehead, brows and lids while no expression was active (Praxistest 2026-12-27)."""
    N = np.asarray(neutral, dtype=np.float64)
    c = N.mean(0)
    Q = N - c
    out = [np.broadcast_to(np.eye(3)[a], N.shape) for a in range(3)]
    out += [np.cross(np.eye(3)[a], Q) for a in range(3)]
    out += [Q, Q * np.array([0.0, 0.0, 1.0])]
    B = np.stack(out).astype(np.float64)
    return B / np.sqrt((B * B).sum(-1).mean(-1))[:, None, None]


def carry_basis(neutral: np.ndarray) -> np.ndarray:
    """(10, 468, 3) `pose_basis` plus two tilts of depth alone (z += α·y, z += β·x), same normalisation: the motions an
    expression's „Mitbewegung“ may have outside its mask. The depth tilts are what a head turn MediaPipe imagines does
    to its relative depth, which stays in the shape after any rigid alignment."""
    B = pose_basis(neutral)
    Q = np.asarray(neutral, dtype=np.float64) - np.asarray(neutral, dtype=np.float64).mean(0)
    tilts = np.zeros((2,) + Q.shape)
    tilts[0, :, 2], tilts[1, :, 2] = Q[:, 1], Q[:, 0]
    tilts /= np.sqrt((tilts * tilts).sum(-1).mean(-1))[:, None, None]
    return np.concatenate([B, tilts])


def box_qp(H: np.ndarray, c: np.ndarray, lo: float, hi: float, w0: np.ndarray | None = None) -> np.ndarray:
    """The exact minimum of ½wᵀHw − cᵀw on lo ≤ w ≤ hi (H symmetric positive definite): a primal active set from the
    feasible start `w0` (default all at `lo`). Each outer step frees the bound variable that most wants to leave its
    bound; the inner loop solves on the free set and walks back to the first bound it crosses. Strict convexity makes
    the minimum unique, so it is a continuous function of `c`: smooth input gives smooth weights."""
    K = len(c)
    w = np.full(K, lo, dtype=np.float64) if w0 is None else np.clip(np.asarray(w0, dtype=np.float64), lo, hi)
    free = (w > lo) & (w < hi)
    tol = 1e-12 * max(1.0, float(np.abs(c).max()))
    for _ in range(4 * K + 8):
        for _ in range(K + 1):
            z = w.copy()
            f = np.nonzero(free)[0]
            if len(f):
                b = np.nonzero(~free)[0]
                z[f] = np.linalg.solve(H[np.ix_(f, f)], c[f] - H[np.ix_(f, b)] @ w[b])
            inside = (z[f] > lo) & (z[f] < hi)
            if inside.all():
                w = z
                break
            d = z - w
            with np.errstate(divide="ignore", invalid="ignore"):
                a = np.where(free & (d < 0.0), (lo - w) / d, np.where(free & (d > 0.0), (hi - w) / d, np.inf))
            j = int(np.argmin(a))
            w = np.clip(w + min(1.0, max(0.0, float(a[j]))) * d, lo, hi)
            w[j] = lo if d[j] < 0.0 else hi
            free[j] = False
        g = H @ w - c
        want = np.where(~free & (w <= lo) & (g < -tol), -g, 0.0) + np.where(~free & (w >= hi) & (g > tol), g, 0.0)
        if want.max(initial=0.0) <= 0.0:
            break
        free[int(np.argmax(want))] = True
    return w


class Solver:
    """The Gram matrix of one profile's active names; `solve` maps jaw-removed frames to weights."""

    def __init__(self, neutral: np.ndarray, shapes: np.ndarray, names: tuple[str, ...], settings: Settings,
                 rho: np.ndarray | None = None) -> None:
        self.names = tuple(names)
        self.settings = settings
        self.neutral = np.asarray(neutral, dtype=np.float64)
        idx = [INDEX[n] for n in self.names]
        self.index = np.array(idx, dtype=np.int64)
        D = np.asarray(shapes, dtype=np.float64)[idx].reshape(len(idx), -1)  # (K, 1404)
        self.D = D
        rho = point_weights() if rho is None else np.asarray(rho, dtype=np.float64)
        self.rho3 = np.repeat(rho, 3)
        K = len(idx)
        self.beta = float(settings.lip_gap)
        self.Dg = _lip_gaps(D.reshape(K, prep.FACE, 3)) if K else np.zeros((0, 3 * len(LIP_PAIRS)))
        self.G = (D * self.rho3) @ D.T + self.beta * self.Dg @ self.Dg.T if K else np.zeros((0, 0))
        scale = float(np.trace(self.G)) / K if K else 0.0
        self.lam = settings.lambda_rel * scale
        self.mu = settings.prior_rel * scale if settings.prior else 0.0
        # „Kopf nachführen“: the pose terms are unbounded, so they are eliminated (Schur complement) and the box QP
        # keeps its K × K size; θ = Gpp⁻¹ (b_p − Gpd w) comes back after
        self.P = None
        if settings.pose:
            P = pose_basis(self.neutral)
            self.P = P.reshape(len(P), -1)
            self.Pg = _lip_gaps(P)
            Gpp = (self.P * self.rho3) @ self.P.T + self.beta * self.Pg @ self.Pg.T
            self.Gpp = Gpp + 1e-9 * float(np.trace(Gpp)) * np.eye(len(Gpp))
            self.Gdp = ((D * self.rho3) @ self.P.T + self.beta * self.Dg @ self.Pg.T) if K else np.zeros((0, len(P)))
            self.A = np.linalg.solve(self.Gpp, self.Gdp.T).T  # (K, 8) = Gdp Gpp⁻¹
            if K:
                self.G = self.G - self.A @ self.Gdp.T
                self.G = 0.5 * (self.G + self.G.T)

    @property
    def K(self) -> int:
        return len(self.names)

    def _box(self, H: np.ndarray, C: np.ndarray, start: np.ndarray | None = None) -> np.ndarray:
        """`box_qp` for every row of C, each frame warm-started from the one before (a take's neighbours share most
        of their active set)."""
        lo, hi = self.settings.lo, self.settings.hi
        W = np.zeros_like(C)
        prev = start
        for i, c in enumerate(C):
            prev = W[i] = box_qp(H, c, lo, hi, prev)
        return W

    def solve(self, residuals: np.ndarray, prior: np.ndarray | None = None,
              start: np.ndarray | None = None) -> np.ndarray:
        """(F, K) weights for `residuals` ((F, 468, 3) jaw-removed frames, or (468, 3)); `prior` (F, K) scores, NaN =
        none for that frame; `start` (K,): the frame before, only faster (the minimum is unique)."""
        return self.fit(residuals, prior, start)[0]

    def fit(self, residuals: np.ndarray, prior: np.ndarray | None = None,
            start: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
        """(weights (F, K), rebuilt (F, 468, 3)) - the rebuilt face includes the head terms of „Kopf nachführen“; both
        without the leading F for a single (468, 3) frame."""
        X = np.asarray(residuals, dtype=np.float64)
        single = X.ndim == 2
        if single:
            X = X[None]
        F = len(X)
        R = X - self.neutral
        Rf = R.reshape(F, -1) * self.rho3
        gR = _lip_gaps(R)
        W = np.zeros((F, self.K))
        Bp = None
        if self.P is not None:
            Bp = Rf @ self.P.T + self.beta * gR @ self.Pg.T  # (F, 8)
        if self.K:
            B = Rf @ self.D.T + self.beta * gR @ self.Dg.T  # (F, K)
            if Bp is not None:
                B = B - Bp @ self.A.T
            I = np.eye(self.K)
            H0 = self.G + self.lam * I
            groups = [(np.arange(F), H0, B)]
            if self.mu > 0.0 and prior is not None:
                P = np.asarray(prior, dtype=np.float64).reshape(F, self.K)
                has = np.all(np.isfinite(P), axis=1)
                if has.any():
                    Hp = H0 + self.mu * I
                    groups = [(np.nonzero(~has)[0], H0, B[~has]),
                              (np.nonzero(has)[0], Hp, B[has] + self.mu * P[has])]
            for rows, H, C in groups:
                if not len(rows):
                    continue
                W[rows] = self._box(H, C, start) if self.settings.bounded else np.linalg.solve(H, C.T).T
        rebuilt = self.rebuild(W)
        if Bp is not None:
            theta = np.linalg.solve(self.Gpp, (Bp - W @ self.Gdp).T).T  # (F, 8)
            rebuilt = rebuilt + (theta @ self.P).reshape(F, prep.FACE, 3)
        return (W[0], rebuilt[0]) if single else (W, rebuilt)

    def rebuild(self, weights: np.ndarray) -> np.ndarray:
        """(…, 468, 3): neutral + Σ w_k d_k."""
        W = np.asarray(weights, dtype=np.float64)
        flat = W.reshape(-1, self.K) @ self.D if self.K else np.zeros((int(np.prod(W.shape[:-1]) or 1), self.D.shape[1]))
        return self.neutral + flat.reshape(W.shape[:-1] + (prep.FACE, 3))  # without the head terms (`fit`)
