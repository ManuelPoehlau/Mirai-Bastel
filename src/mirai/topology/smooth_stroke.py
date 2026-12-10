"""Smooth / Relax / Inflate / Pinch stroke (Brush research 2026-11-18 §6–§7 and §9 phase 3, Manu 2026-11-23: O-1 = yes,
O-2..O-8 as proposed; 2026-11-29: Pinch along the stroke line, Ctrl reverses both; Brush Mode M1) - `PROVISIONAL`.

Headless: one dab of a stroke (`dab` Smooth / Relax, `inflate_dab`, `pinch_dab`; same arguments, same Soft field) and the
surface-aware stroke direction of the Pinch stroke (`StrokeDirection`; AD-020 "Inflate / Pinch stroke"). The stroke itself
(the hit under the cursor, spacing, journal, cursor ring) lives in `controllers.brush_mode.BrushStroke`: an LMB drag of
the Brush Mode with the brush chosen by P / I / S / R (the LMB stroke on the keys S / Shift+I / Shift+P outside it is gone).

A dab is the existing Smooth / Relax plan (`plan_smooth`) at the points of the hit face, with the Soft field around them
(curve, metric and flow of the sticky Soft settings, also while Soft itself is off; the radius is the brush's own), applied
a small amount from the *current* state - dabs accumulate (a dial computes from the press state instead). The amount is the
constant below times the brush's `strength` (1.0 = the constant). Symmetry: the stroke's one pairing (`SymmetryPairing`, built
per stroke), the plan's driver rule writes each partner as its driver's mirror (O-7). The mask holds points as in every tool;
the selection does not limit a stroke (O-6).
"""

from __future__ import annotations

import math
from typing import Iterable, Mapping

from core import Mesh, VertexId

from ..soft_selection import soft_weights
from ..symmetry_coordination import SymmetryPairing
from .inflate_pinch import PINCH_MAX, PINCH_RADIAL, plan_inflate, plan_pinch, plan_pinch_line
from .smooth import plan_smooth

#: PROVISIONAL (agent-set, Manu's practical test decides): Smooth steps per dab (`plan_smooth` amount; one step moves a
#: point half-way to its neighbours' average at full weight). With the spacing below a point under the stroke's centre
#: line gets about four dabs per pass, about two steps.
DAB_AMOUNT = 0.5

#: PROVISIONAL: dab spacing as a fraction of the brush radius on screen (the Paint Room's Phase 2 rule; since AD-037
#: Phase 4a the room spaces in world arc length with a stamp queue, §12).
SPACING = 0.25

#: Dabs per pointer event at most (a fast drag fills the rest of its way with the last sample; the Paint Room's Phase 2
#: limit).
MAX_DABS_PER_EVENT = 24

#: The smallest dab spacing in pixels (a tiny radius on screen must not dab per pixel).
MIN_SPACING_PX = 2.0

#: PROVISIONAL (Inflate / Pinch strokes, 2026-11-29): Inflate moves a dab's full-weight points this share of the brush
#: radius along their normals (Ctrl: the negative).
INFLATE_DAB_FRACTION = 0.02

#: PROVISIONAL: Pinch share of the way to the stroke line per dab (<= `PINCH_MAX`); with the spacing a point under the
#: stroke is pulled about four times per pass.
PINCH_DAB_AMOUNT = 0.05

#: PROVISIONAL: the stroke direction forgets its past over this arc length, as a share of the brush radius. Long enough
#: to ride out the pointer's pixel noise, short enough to follow a bend.
TANGENT_SMOOTHING = 0.5

_EPS = 1e-9


def dab(
    mesh: Mesh,
    seeds: Iterable[VertexId],
    soft,
    *,
    relax: bool,
    pairing: SymmetryPairing | None = None,
    mask: Mapping[VertexId, float] | None = None,
    amount: float = DAB_AMOUNT,
    pinned=frozenset(),
) -> set[VertexId]:
    """One dab at `seeds` (the hit face's points): their Soft field with `soft` (`SoftSettings`, its `world_radius`),
    `plan_smooth` on it from the current positions, `amount` steps written. Returns the moved points. Raises
    `SmoothRefused` / `SoftSymmetryRefusal` like the held gesture (a seed without a partner, only border or masked
    points): the caller skips that dab."""
    seeds = set(seeds)
    weights = soft_weights(mesh, seeds, soft, None if pairing is None else pairing.correspondence)
    plan = plan_smooth(
        mesh, seeds, relax=relax, weights=weights, mask=mask, index=None if pairing is None else pairing.index,
        pinned=pinned,
    )
    positions = plan.positions(amount)
    for vid, position in positions.items():
        mesh.set_vertex_position(vid, position)
    return set(positions)


def _apply(mesh: Mesh, plan, amount: float) -> set[VertexId]:
    positions = plan.positions(amount)
    for vid, position in positions.items():
        mesh.set_vertex_position(vid, position)
    return set(positions)


def inflate_dab(
    mesh: Mesh,
    seeds: Iterable[VertexId],
    soft,
    *,
    sign: float = 1.0,
    pairing: SymmetryPairing | None = None,
    mask: Mapping[VertexId, float] | None = None,
    strength: float = 1.0,
) -> set[VertexId]:
    """One Inflate dab (same contract as `dab`): `plan_inflate` on the Soft field of `seeds` from the current state,
    `sign` x `strength` x `INFLATE_DAB_FRACTION` x the brush radius along the normals (`sign` -1 = Deflate, Ctrl; O-4;
    `strength` 1.0 = the constant, the Brush Mode's per-brush scale)."""
    seeds = set(seeds)
    weights = soft_weights(mesh, seeds, soft, None if pairing is None else pairing.correspondence)
    plan = plan_inflate(mesh, seeds, weights=weights, mask=mask, index=None if pairing is None else pairing.index)
    return _apply(mesh, plan, sign * strength * INFLATE_DAB_FRACTION * soft.world_radius)


def pinch_dab(
    mesh: Mesh,
    seeds: Iterable[VertexId],
    soft,
    *,
    centre,
    tangent=None,
    sign: float = 1.0,
    pairing: SymmetryPairing | None = None,
    mask: Mapping[VertexId, float] | None = None,
    strength: float = 1.0,
) -> set[VertexId]:
    """One Pinch dab (same contract as `dab`): towards the stroke line through `centre` (the hit, in the written
    mesh's space) along `tangent`; without a `tangent` towards the seeds' centre, radially. `sign` -1 = spread apart
    (Ctrl); `strength` scales `PINCH_DAB_AMOUNT` (the share of the way, never above `PINCH_MAX`)."""
    seeds = set(seeds)
    weights = soft_weights(mesh, seeds, soft, None if pairing is None else pairing.correspondence)
    index = None if pairing is None else pairing.index
    if tangent is None:
        plan = plan_pinch(mesh, seeds, PINCH_RADIAL, weights=weights, mask=mask, index=index)
    else:
        plan = plan_pinch_line(mesh, seeds, centre, tangent, weights=weights, mask=mask, index=index)
    return _apply(mesh, plan, sign * min(strength * PINCH_DAB_AMOUNT, PINCH_MAX))


def _unit(v):
    length = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    return None if length < _EPS else (v[0] / length, v[1] / length, v[2] / length)


def _tangential(v, n):
    k = v[0] * n[0] + v[1] * n[1] + v[2] * n[2]
    return (v[0] - k * n[0], v[1] - k * n[1], v[2] - k * n[2])


def transport(vector, from_normal, to_normal):
    """`vector` (tangent to the surface at `from_normal`) turned the shortest way onto the tangent plane of
    `to_normal` (Rodrigues rotation about `from x to`): the direction of travel as seen on the next dab's surface."""
    axis = (from_normal[1] * to_normal[2] - from_normal[2] * to_normal[1],
            from_normal[2] * to_normal[0] - from_normal[0] * to_normal[2],
            from_normal[0] * to_normal[1] - from_normal[1] * to_normal[0])
    sin = math.sqrt(axis[0] ** 2 + axis[1] ** 2 + axis[2] ** 2)
    cos = sum(a * b for a, b in zip(from_normal, to_normal))
    if sin < _EPS:
        return _tangential(vector, to_normal)  # same (or opposite) normal: just keep it tangent
    k = (axis[0] / sin, axis[1] / sin, axis[2] / sin)
    kxv = (k[1] * vector[2] - k[2] * vector[1], k[2] * vector[0] - k[0] * vector[2], k[0] * vector[1] - k[1] * vector[0])
    kv = sum(a * b for a, b in zip(k, vector))
    rotated = tuple(vector[i] * cos + kxv[i] * sin + k[i] * kv * (1.0 - cos) for i in range(3))
    return _tangential(rotated, to_normal)


class StrokeDirection:
    """The local direction of a stroke on a curved surface (the Pinch stroke's line, 2026-11-29): the dab hits' path,
    smoothed *on the surface*. Each new hit's step is projected onto that hit's tangent plane; the running direction is
    first transported to that plane (`transport`, so a turn of the surface is not mistaken for a turn of the stroke)
    and then blended with the step by arc length (`1 - exp(-distance / length)`): the result depends on the path
    and on where the dabs sit, not on how many pointer events delivered it. Pure; no mesh."""

    def __init__(self, length: float) -> None:
        self.length = max(length, _EPS)
        self.point = None
        self.normal = None
        self.tangent = None

    def advance(self, point, normal):
        """The unit stroke direction at `point` (surface normal `normal`), None for the first hit or while the path
        has no tangential direction yet."""
        n = _unit(normal)
        if n is None:
            return self.tangent
        if self.point is None:
            self.point, self.normal = point, n
            return None
        step = (point[0] - self.point[0], point[1] - self.point[1], point[2] - self.point[2])
        distance = math.sqrt(step[0] ** 2 + step[1] ** 2 + step[2] ** 2)
        if distance < _EPS:
            return self.tangent
        raw = _unit(_tangential(step, n))
        if raw is None:
            return self.tangent
        if self.tangent is None:
            tangent = raw
        else:
            old = _unit(transport(self.tangent, self.normal, n)) or raw
            a = 1.0 - math.exp(-distance / self.length)
            tangent = _unit(tuple(old[i] * (1.0 - a) + raw[i] * a for i in range(3))) or raw
        self.point, self.normal, self.tangent = point, n, tangent
        return tangent
