"""The algorithm contract (AD-051 §9): arrays and the intent's pairs in, derived data and per-frame residuals out.
Nothing here sees the UI, the viewport or a scene object.

    propose(target)                       -> proposal (rule markers, contours, outer skin)      [design §5.4]
    build(target, pairs, algorithm, ...)  -> Derived  (fit, correspondence, factorisations)    [the full tier]
    quick(derived, pairs)                 -> Derived  (anchors moved, correspondence kept)     [the quick tier]
    frame(derived, neutral, shape, ...)   -> FrameResult (rest-space residual, jaw fraction)   [one preview shape]

The hybrid (spike verdict, research doc §8): correspondence once on MediaPipe's canonical face, the whole rigid jaw
removed per frame and given to the jaw control (angle / the control's open angle, clamped 0..1), local-frame
Deformation Transfer with soft anchors (μ = `Algorithm.anchor_mu`), the eyeball guard. With the 29 rule markers as
vertex anchors this is `experiments/face_retargeting_spike/run_spike.Character.hybrid` bit for bit (the equivalence
test). The AD-051 extensions: barycentric anchors (`Pair.rows` / `Pair.weights`), disabled and group-violating entries
left out of `PairSet.points` by the caller, extra correspondences (any landmark) as further points.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field, replace
from typing import Callable

import numpy as np

from . import jaw
from . import proposer as ft
from . import register as rg
from . import transfer as tr
from .register import Cancelled, check
from .target import TargetArrays, sphere

__all__ = ["Algorithm", "Pair", "PairSet", "Derived", "FrameResult", "Cancelled", "propose", "build", "quick",
           "frame", "anchor_position"]


@dataclass(frozen=True)
class Algorithm:
    """The profile's ``algorithm`` block (design §7.1). Values `PROVISIONAL` (the spike's)."""

    name: str = "hybrid"
    version: int = 1
    anchor_mu: float = tr.ANCHOR_MU
    coverage_near_r: float = 0.25
    coverage_far_r: float = 0.9
    oval_band_r: float = 1.2
    inner_stiffness: float = 0.02

    PARAMS = ("anchor_mu", "coverage_near_r", "coverage_far_r", "oval_band_r", "inner_stiffness")

    def to_dict(self) -> dict:
        return {"name": self.name, "version": self.version,
                "params": {k: float(getattr(self, k)) for k in self.PARAMS}}

    @classmethod
    def from_dict(cls, raw) -> "Algorithm":
        if not isinstance(raw, dict):
            raise ValueError("algorithm is not an object")
        name, version = raw.get("name", "hybrid"), raw.get("version", 1)
        if name != "hybrid" or isinstance(version, bool) or not isinstance(version, int):
            raise ValueError(f"unknown algorithm {name!r} version {version!r}")
        params = raw.get("params", {}) or {}
        if not isinstance(params, dict):
            raise ValueError("algorithm.params is not an object")
        values = {}
        for k in cls.PARAMS:
            if k in params:
                v = params[k]
                if isinstance(v, bool) or not isinstance(v, (int, float)) or not np.isfinite(v):
                    raise ValueError(f"algorithm.params.{k} is not a number")
                values[k] = float(v)
        return cls(name=name, version=version, **values)


@dataclass(frozen=True)
class Pair:
    """One correspondence as the maths needs it: a MediaPipe landmark and its anchor on the target (up to three rows
    with barycentric weights summing to 1)."""

    landmark: int
    rows: tuple
    weights: tuple


@dataclass(frozen=True)
class PairSet:
    """The intent as arrays: `points` the enabled, valid correspondences in order (the 29 rule markers first, in
    `proposer.MARKER_MAP` order, then the extra ones); `corners` the contour ends (``eye_in_R`` … ``mouth_L`` ->
    (rows, weights)) the lid margins and the lip line are split at (design §4.3: contours follow their corners)."""

    points: tuple
    corners: tuple = ()  # ((name, rows, weights), ...)

    def corner_positions(self, V) -> dict:
        return {name: anchor_position(V, rows, weights) for name, rows, weights in self.corners}


def anchor_position(V, rows, weights) -> np.ndarray:
    """Σ w·V[r]; a single corner of weight 1 is the vertex itself (no arithmetic, the spike's vertex markers)."""
    live = [(int(r), float(w)) for r, w in zip(rows, weights) if w != 0.0]
    if len(live) == 1 and live[0][1] == 1.0:
        return V[live[0][0]].copy()
    out = np.zeros(3)
    for r, w in live:
        out = out + w * V[r]
    return out


def _anchor_arrays(points) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    idx = np.array([p.landmark for p in points], dtype=np.int64)
    rows = np.zeros((len(points), 3), dtype=np.int64)
    weights = np.zeros((len(points), 3))
    for k, p in enumerate(points):
        rr, ww = list(p.rows), list(p.weights)
        while len(rr) < 3:
            rr.append(rr[0])
            ww.append(0.0)
        rows[k], weights[k] = rr[:3], ww[:3]
    return idx, rows, weights


@dataclass
class Derived:
    """Everything computed from the target, the intent and the algorithm (the profile's ``derived`` block; never
    saved in Phase 1). `inputs_sha256` is the hash the caller built it for (AD-051 §9.1: applied only while it equals
    the current state's); `tier` ``full`` or ``quick``."""

    proposal: dict
    fit: rg.Fit
    corr: rg.Correspondence
    setup: tr.TransferSetup
    pairs: PairSet
    algorithm: Algorithm
    mandible: np.ndarray
    inputs_sha256: str = ""
    tier: str = "full"
    timing: dict = field(default_factory=dict)

    @property
    def outer(self) -> np.ndarray:
        return self.proposal["outer"]

    def marker_residual(self, scale_unit: float) -> dict:
        """Fit residual per point pair (in r), landmark -> value: the second reliability signal (design §5.4)."""
        out = {}
        for k, lm in enumerate(self.fit.src_idx):
            if self.fit.kind[k] == "point":
                out[int(lm)] = float(np.linalg.norm(self.fit.S_fit[lm] - self.fit.dst[k]) / scale_unit)
        return out


@dataclass(frozen=True)
class FrameResult:
    residual: np.ndarray  # (n, 3) rest-space positions of the residual shape (base + residual)
    jaw_fraction: float  # 0..1 for the jaw control
    jaw_angle_deg: float  # the performer's opening, measured


def _never() -> bool:
    return False


def propose(target: TargetArrays, cancelled: Callable[[], bool] = _never) -> dict:
    """The rule markers (`proposer.gollum_markers`), the head's eyeballs as occluders."""
    check(cancelled)
    occ = [sphere(c, r) for _, c, r in target.eyes]
    mk = ft.gollum_markers(target.V, list(target.faces), target.T, list(target.eyes), occ)
    check(cancelled)
    return mk


def build(target: TargetArrays, canonical: np.ndarray, T_mp: np.ndarray, pairs: PairSet, algorithm: Algorithm,
          proposal: dict | None = None, cancelled: Callable[[], bool] = _never,
          stage: Callable[[str], None] = lambda s: None, inputs_sha256: str = "") -> Derived:
    """The full tier: proposer (when no proposal is given), fit, correspondence, both factorisations."""
    timing = {}
    r = target.eye_radius
    t0 = time.perf_counter()
    if proposal is None:
        stage("proposer")
        proposal = propose(target, cancelled)
        timing["proposer_s"] = time.perf_counter() - t0
    stage("fit")
    t0 = time.perf_counter()
    V = target.V
    contours = rg.split_contours(V, proposal["contours"], pairs.corner_positions(V))
    points = [(p.landmark, anchor_position(V, p.rows, p.weights)) for p in pairs.points]
    mp = rg.marker_pairs(canonical, T_mp, points, contours)
    fit = rg.fit(canonical, T_mp, V, target.T, proposal["outer"], mp, r, cancelled=cancelled)
    timing["fit_s"] = time.perf_counter() - t0
    stage("correspond")
    t0 = time.perf_counter()
    corr = rg.correspond(fit.S_fit, T_mp, V, target.T, r, near=algorithm.coverage_near_r,
                         far=algorithm.coverage_far_r, oval_band=algorithm.oval_band_r, cancelled=cancelled)
    timing["correspondence_s"] = time.perf_counter() - t0
    stage("factorise")
    t0 = time.perf_counter()
    idx, rows, weights = _anchor_arrays(pairs.points)
    setup = tr.TransferSetup(V, target.T, fit.srt, fit.S_sim, fit.S_fit, T_mp, corr, proposal["outer"], idx, rows,
                             weights, inner_stiffness=algorithm.inner_stiffness)
    setup.solver()
    check(cancelled)
    setup.anchored_solver(algorithm.anchor_mu)
    check(cancelled)
    timing["factorise_s"] = time.perf_counter() - t0
    return Derived(proposal, fit, corr, setup, pairs, algorithm, jaw.mandible_landmarks(canonical, T_mp),
                   inputs_sha256, "full", timing)


def quick(derived: Derived, pairs: PairSet, inputs_sha256: str = "") -> Derived:
    """The quick tier (design §5.3): the anchors of `pairs`, the fit and the correspondence of `derived` kept; one
    anchored inverse (0.2-0.3 s container). An entry the fit has not seen (added, re-enabled) is anchored only."""
    idx, rows, weights = _anchor_arrays(pairs.points)
    setup = derived.setup.with_anchors(idx, rows, weights)
    setup.anchored_solver(derived.algorithm.anchor_mu)
    return replace(derived, setup=setup, pairs=pairs, inputs_sha256=inputs_sha256, tier="quick", timing={})


def frame(derived: Derived, target: TargetArrays, S0: np.ndarray, S1: np.ndarray, jaw_max_deg: float | None = None,
          strength: float = 1.0, influence: np.ndarray | None = None, hold: np.ndarray | None = None) -> FrameResult:
    """One source shape `S1` (aligned source space, cm) against its neutral `S0` -> the rest-space residual and the
    jaw fraction (spike `Character.hybrid`, method ``dt_anchored``, eye guard on, the whole jaw removed). `strength`
    scales the residual before the eye guard (design §8.2 step 4; 1 = the spike); `influence` (n,) the regional field
    (`regions.influence`, AD-052 §5) multiplies it per vertex, `hold` (n,) the locked rows the eye guard's blending
    leaves alone. The jaw is estimated before and given to the jaw control unchanged: the field scales the residual
    only. No field (or a field of exactly 1) and strength 1: the arithmetic of Phase 1, bit for bit."""
    angle, R, t = jaw.estimate(S0, S1, derived.mandible)
    open_deg = target.jaw_open_deg or 0.0
    ref = jaw_max_deg or open_deg
    f = min(max(jaw.gollum_fraction(angle, ref), 0.0), 1.0)
    S_res = S1
    if f > 0:
        w = jaw.participation(S0, S1, R, t, derived.setup.T_mp)
        S_res = jaw.remove(S1, R, t, w)
    X = tr.dt(derived.setup, S0, S_res, local=True, anchors=derived.algorithm.anchor_mu)
    scaled = influence is not None and not np.all(influence == 1.0)
    if scaled:
        X = target.V + (float(strength) * np.asarray(influence, dtype=np.float64))[:, None] * (X - target.V)
    elif strength != 1.0:
        X = target.V + float(strength) * (X - target.V)
    X = tr.eye_guard(target.V, X, list(target.eyes), T=target.T,
                     hold=hold if hold is not None and hold.any() else None)
    return FrameResult(X, f, float(angle))
