"""The per-frame solve (AD-053 §6.2): how much of each of the performer's expressions is in a frame.

Minimize over the weights w (one per active name):

    Σ_i ρ_i ‖x_i − n_i − Σ_k w_k d_ki‖² + λ‖w‖² + μ‖w − p‖²

with `x` the jaw-removed frame, `n` the neutral, `d_k` the performer shapes, `ρ` 0 on the lid margins (lids have
their own path) and 1 elsewhere, `p` MediaPipe's score of the same name („MediaPipe-Hilfe“, μ = 0 when off or where a
frame has no score). „Begrenzt“: w ∈ [lo, hi] by projected gradient (FISTA) on the K × K Gram matrix `G = DᵀρD` built
once; unbounded: the same quadratic solved exactly (ridge). λ and μ are relative to trace(G)/K, so they do not depend
on the face's size. NumPy only (no SciPy on the reference PC). Constants `PROVISIONAL` (AD-053 §6.2, §12.1).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import prep
from .vocabulary import INDEX

LO, HI = 0.0, 1.2  # Lewis 2014 §7.5: bounds slightly relaxed beyond [0, 1]
LAMBDA_REL = 1e-3
PRIOR_REL = 0.1
ITERATIONS = 150


@dataclass(frozen=True)
class Settings:
    bounded: bool = True
    prior: bool = False
    lo: float = LO
    hi: float = HI
    lambda_rel: float = LAMBDA_REL
    prior_rel: float = PRIOR_REL
    iterations: int = ITERATIONS

    def as_dict(self) -> dict:
        return {"bounded": self.bounded, "prior": self.prior, "lo": self.lo, "hi": self.hi,
                "lambda_rel": self.lambda_rel, "prior_rel": self.prior_rel, "iterations": self.iterations}


def point_weights() -> np.ndarray:
    rho = np.ones(prep.FACE)
    rho[prep.lid_margin_points()] = 0.0
    return rho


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
        self.G = (D * self.rho3) @ D.T if K else np.zeros((0, 0))
        scale = float(np.trace(self.G)) / K if K else 0.0
        self.lam = settings.lambda_rel * scale
        self.mu = settings.prior_rel * scale if settings.prior else 0.0

    @property
    def K(self) -> int:
        return len(self.names)

    def _box(self, H: np.ndarray, C: np.ndarray) -> np.ndarray:
        """min ½wᵀHw − cᵀw on [lo, hi]^K for every row of C (FISTA, warm start from the clipped exact solution)."""
        lo, hi = self.settings.lo, self.settings.hi
        L = float(np.linalg.eigvalsh(H).max())
        if not np.isfinite(L) or L <= 0.0:
            return np.clip(np.zeros_like(C), lo, hi)
        W = np.clip(np.linalg.solve(H, C.T).T, lo, hi)
        Y, t = W.copy(), 1.0
        step = 1.0 / L
        for _ in range(self.settings.iterations):
            Wn = np.clip(Y - step * (Y @ H - C), lo, hi)
            tn = 0.5 * (1.0 + np.sqrt(1.0 + 4.0 * t * t))
            Y = Wn + ((t - 1.0) / tn) * (Wn - W)
            W, t = Wn, tn
        return W

    def solve(self, residuals: np.ndarray, prior: np.ndarray | None = None) -> np.ndarray:
        """(F, K) weights for `residuals` ((F, 468, 3) jaw-removed frames, or (468, 3)); `prior` (F, K) scores, NaN =
        none for that frame."""
        X = np.asarray(residuals, dtype=np.float64)
        single = X.ndim == 2
        if single:
            X = X[None]
        F = len(X)
        if self.K == 0:
            out = np.zeros((F, 0))
            return out[0] if single else out
        R = (X - self.neutral).reshape(F, -1)
        B = (R * self.rho3) @ self.D.T  # (F, K)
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
        W = np.zeros((F, self.K))
        for rows, H, C in groups:
            if not len(rows):
                continue
            W[rows] = self._box(H, C) if self.settings.bounded else np.linalg.solve(H, C.T).T
        return W[0] if single else W

    def rebuild(self, weights: np.ndarray) -> np.ndarray:
        """(…, 468, 3): neutral + Σ w_k d_k."""
        W = np.asarray(weights, dtype=np.float64)
        flat = W.reshape(-1, self.K) @ self.D if self.K else np.zeros((int(np.prod(W.shape[:-1]) or 1), self.D.shape[1]))
        return self.neutral + flat.reshape(W.shape[:-1] + (prep.FACE, 3))
