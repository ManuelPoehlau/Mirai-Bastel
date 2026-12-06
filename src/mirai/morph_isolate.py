"""Isolating a part of a morph target (Manu 2026-12-03): take an area of a target back to the rest shape, or split it
into a target of its own. The pure arithmetic of both, on the target's offsets `d(v)` (module `morph_targets`).

Both act on a per-vertex weight `w in (0, 1]` (the selection, the Soft Selection falloff and the mask have already
been folded into it by `MorphController`; a fully masked or hidden vertex is simply absent):

- **Reset** (`reset_positions`): the editing view's point goes to `p + w * (b - p)` - `w == 1` is exactly `b`, so the
  offset written back is exactly zero. The view's own history translation turns that position change into the offset
  write, like every other shape edit on the view.
- **Revert dab** (`revert_dab`, the Brush Mode's Revert brush): one dab of a stroke, the Soft field of the hit face's points
  times `REVERT_DAB_AMOUNT` x the brush strength is the share of the way back to the base, from the current state (dabs
  accumulate; at 1.0 a point is exactly `b`).
- **Split** (`split_offsets`): the part `w * d` moves into a new target, the source keeps `d - w * d`. At `w == 1` the
  move is exact (`d` / zero), otherwise the two add up to `d` (up to one rounding), so the mix of both targets at the
  same weight is the mix the source had.
"""

from __future__ import annotations

from collections.abc import Mapping

from core import Mesh, VertexId

from .mask import mask_weights, unblocked
from .soft_selection import soft_weights

_ZERO = (0.0, 0.0, 0.0)


def reset_positions(view: Mesh, base: Mesh, weights: Mapping[VertexId, float]) -> dict[VertexId, tuple]:
    """The view positions after taking each weighted point `w` of the way back to its base position; only points that
    actually change are listed."""
    out: dict[VertexId, tuple] = {}
    for vid, w in weights.items():
        if not (view.is_valid_vertex(vid) and base.is_valid_vertex(vid)) or w <= 0.0:
            continue
        p, b = tuple(view.vertex_position(vid)), tuple(base.vertex_position(vid))
        new = b if w >= 1.0 else tuple(p[i] + w * (b[i] - p[i]) for i in range(3))
        if new != p:
            out[vid] = new
    return out


def split_offsets(base: Mesh, lid, weights: Mapping[VertexId, float]) -> tuple[dict, dict]:
    """(`kept`, `moved`): per weighted point with a non-zero offset in layer `lid`, the offset the source keeps and
    the offset the new target gets. Points without an offset are not listed."""
    kept: dict[VertexId, tuple] = {}
    moved: dict[VertexId, tuple] = {}
    for vid, w in weights.items():
        if w <= 0.0 or not base.is_valid_vertex(vid):
            continue
        d = tuple(base.layer_value(lid, vid))
        if d == _ZERO:
            continue
        if w >= 1.0:
            kept[vid], moved[vid] = _ZERO, d
        else:
            part = tuple(w * c for c in d)
            kept[vid], moved[vid] = tuple(d[i] - part[i] for i in range(3)), part
    return kept, moved


def split_name(taken: set[str], source: str, limit: int = 64) -> str:
    """The new target's name: `<source> (split)`, then `<source> (split 2)` ... - the first free one, trimmed to the
    name limit by shortening the source part."""
    n = 1
    while True:
        suffix = " (split)" if n == 1 else f" (split {n})"
        name = source[: max(1, limit - len(suffix))] + suffix
        if name not in taken:
            return name
        n += 1


#: PROVISIONAL: the share of the way back to the base one dab takes at full Soft weight and brush strength 100 %
#: (with the stroke's spacing a point under the line gets about four dabs per pass).
REVERT_DAB_AMOUNT = 0.25


def revert_dab(view: Mesh, base: Mesh, seeds, soft, *, pairing=None, mask=None, amount: float = REVERT_DAB_AMOUNT) -> set:
    """One Revert dab on the editing view `view` of `base`'s target (same contract as `smooth_stroke.dab`): the Soft field of
    `seeds` (masked ones dropped first, the mask scaling the rest by `1 - m`), each point `weight x amount` of the way back
    to its base position. Returns the moved points; raises `SoftSymmetryRefusal` like every Soft gesture."""
    seeds = unblocked(seeds, mask)
    if not seeds:
        return set()
    weights = mask_weights(soft_weights(view, seeds, soft, None if pairing is None else pairing.correspondence), (), mask)
    moved: set = set()
    for vid, w in weights.items():
        share = min(1.0, w * amount)
        if share <= 0.0 or not base.is_valid_vertex(vid):
            continue
        p, b = tuple(view.vertex_position(vid)), tuple(base.vertex_position(vid))
        new = b if share >= 1.0 else tuple(p[i] + share * (b[i] - p[i]) for i in range(3))
        if new != p:
            view.set_vertex_position(vid, new)
            moved.add(vid)
    return moved
