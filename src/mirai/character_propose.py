"""Slice 2 (AD-053 §5.3, §13): batch-proposing Gollum targets from a performer profile through Face Mapping, and
telling an untouched proposal from a topology edit from an artist's own work. Pure maths and value objects only -
nothing here holds a mesh, a scene or a session; `controllers.face_map_room` applies a `Proposal` as point-layer
offsets and turns it into a `face_mapping.CharacterSetEntry`.

    propose(derived, target, profile, ...)  -> {name: Proposal}     one `retargeter.frame` per performer shape
    classify(mesh, entry)                   -> UNTOUCHED / TOPOLOGY_ONLY / EDITED   the re-run / protection check

The shape fed to `retargeter.frame` is `PerformerProfile.shapes` (masked, jaw-removed), never `solve_shapes()`: that
adds the whole-face "Mitbewegung" correction the *solve* needs (AD-053 §18.7) - a sculpted target must not carry a
correction for MediaPipe's own perspective artefacts (slice-1 review, 2026-12-28).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Optional

import numpy as np

from .face_mapping import PerformerPick
from .face_retarget import retargeter as rt
from .performer.vocabulary import INDEX, MOVEMENT_OF

UNTOUCHED, TOPOLOGY_ONLY, EDITED = "untouched", "topology_only", "edited"
#: a point moved by less than this (cm) is not part of the proposal (AD-053 §5.3's content-hash payload)
MOVE_EPSILON_CM = 1e-6


def _round_offsets(rows: list) -> list:
    """[[VertexId, [x,y,z]], ...] rounded to 1e-6 cm, sorted (the content-hash payload, AD-053 §5.3)."""
    return sorted(([int(v), [round(float(c), 6) for c in o]] for v, o in rows), key=lambda r: r[0])


def _sha(payload) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def offsets_sha256(rows: list) -> str:
    """`rows`: [(VertexId, (x, y, z)), ...], the moved points only - `proposal_sha256` / `proposal_vertices_sha256`
    (the same function, a different vertex subset)."""
    return _sha(_round_offsets(rows))


@dataclass(frozen=True)
class Proposal:
    """One expression's retargeted shape, ready to become - or refresh - a Gollum point layer. `offsets`:
    {VertexId(int): (x, y, z)}, the moved points only; `jaw_fraction` / `jaw_angle_deg` are `retargeter.frame`'s
    diagnostic jaw estimate for this shape (``mouthClose`` is jaw-dependent by definition, AD-053 §5.1)."""

    expression: str
    offsets: dict
    jaw_fraction: float
    jaw_angle_deg: float

    def vertex_ids(self) -> tuple:
        return tuple(sorted(self.offsets))

    def content_sha256(self) -> str:
        return offsets_sha256(list(self.offsets.items()))


def propose(derived, target, profile, jaw_max_deg: Optional[float] = None, strength: float = 1.0,
            influence: Optional[np.ndarray] = None, hold: Optional[np.ndarray] = None,
            names: Optional[tuple] = None) -> dict:
    """One `Proposal` per name of `profile` (default: every picked expression, `PerformerProfile.picked()`) -
    `retargeter.frame` of the performer's own neutral against its masked, jaw-removed shape. `jaw_max_deg`,
    `strength`, `influence`, `hold`: the mapping's own calibration (`FaceMapping.jaw_max_deg` / `.strength`,
    `FaceMapRoomController.region_field()`) - the same pipeline the live preview uses."""
    names = profile.picked() if names is None else tuple(names)
    S0 = np.asarray(profile.neutral, dtype=np.float64)
    vids = [int(v) for v in target.vids]
    out = {}
    for name in names:
        S1 = S0 + np.asarray(profile.shapes[INDEX[name]], dtype=np.float64)
        result = rt.frame(derived, target, S0, S1, jaw_max_deg, strength, influence, hold)
        d = result.residual - target.V
        moved = np.flatnonzero(np.any(np.abs(d) > MOVE_EPSILON_CM, axis=1))
        offsets = {vids[r]: (float(d[r, 0]), float(d[r, 1]), float(d[r, 2])) for r in moved}
        out[name] = Proposal(name, offsets, result.jaw_fraction, result.jaw_angle_deg)
    return out


def pick_of(profile, name: str) -> Optional[PerformerPick]:
    """What `profile` measured expression `name` from (`face_mapping.PerformerPick`), None when it does not say."""
    if profile is None or name not in profile.picked():
        return None
    meta = profile.meta
    rom = str((meta.get("rom_take") or {}).get("sha256") or "")
    if not rom:
        return None
    draft = profile.draft()
    return PerformerPick(rom, int(draft.pick(name)[0]), draft.neutral, draft.split(MOVEMENT_OF[name].key),
                         int(meta.get("build", 1)))


def outdated(entry, profile, profile_sha256: str = "") -> Optional[str]:
    """Why the proposal of `entry` no longer fits `profile` (German, for the panel), None = it does, or there is nothing
    to compare (no proposal, the expression is not picked). An entry of an older sidecar without a `performer_pick`
    only knows the whole profile's hash (`profile_sha256` = the hash of `profile` now)."""
    if not entry.has_proposal or profile is None or entry.expression not in profile.picked():
        return None
    now, then = pick_of(profile, entry.expression), entry.performer_pick
    if then is None or now is None:
        if entry.performer_sha256 in (None, "") or entry.performer_sha256 == profile_sha256:
            return None
        return "das Darsteller-Profil wurde seitdem geändert"
    if then == now:
        return None
    if then.rom_sha256 != now.rom_sha256:
        return "stammt aus einer anderen Bewegungs-Aufnahme"
    if then.frame != now.frame:
        return f"stammt aus Bild {then.frame}, gewählt ist jetzt Bild {now.frame}"
    if then.neutral != now.neutral:
        return "der neutrale Bereich wurde seitdem geändert"
    if then.split != now.split:
        return "„L/R geteilt“ wurde seitdem umgestellt"
    return "Mirai schneidet die Ausdrücke inzwischen genauer aus"


# -- re-run / protection (AD-053 §5.3) ---------------------------------------------------------------------------------


def layer_rows(mesh, layer_id) -> list:
    """[(VertexId(int), (x, y, z)), ...] of `layer_id`'s stored (non-default) values."""
    from core.ids import LayerId

    return [(int(v), tuple(float(c) for c in value)) for v, value in mesh.layer_items(LayerId(int(layer_id)))]


def layer_sha256(mesh, layer_id, vertex_ids: Optional[tuple] = None) -> str:
    """`proposal_sha256` (``vertex_ids=None``, every moved point) or `proposal_vertices_sha256` (restricted to
    `vertex_ids`, a zero offset for one gone from the layer - it moved there once, so leaving it out would hide an
    edit that put it back to rest)."""
    rows = layer_rows(mesh, layer_id)
    if vertex_ids is None:
        return offsets_sha256(rows)
    by_id = dict(rows)
    return offsets_sha256([(v, by_id.get(v, (0.0, 0.0, 0.0))) for v in vertex_ids])


def classify(mesh, layer_id, entry) -> str:
    """UNTOUCHED (the layer still matches its last proposal exactly), TOPOLOGY_ONLY (only new, Loop-Insert vertices
    were added - the entry's own vertices are exactly as proposed) or EDITED (anything else: protected, AD-053
    §5.3). An `entry` without a proposal (bound by hand) is always EDITED - there is nothing to compare against."""
    if not entry.has_proposal:
        return EDITED
    if layer_sha256(mesh, layer_id) == entry.proposal_sha256:
        return UNTOUCHED
    own_ids = entry.proposal_vertex_ids
    if own_ids and layer_sha256(mesh, layer_id, own_ids) == entry.proposal_vertices_sha256:
        current_ids = {v for v, _ in layer_rows(mesh, layer_id)}
        if set(own_ids) <= current_ids:
            return TOPOLOGY_ONLY
    return EDITED
