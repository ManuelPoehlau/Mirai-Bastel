"""L/R bone pairs, bone mirroring and the mirrored weight write (AD-041 §6, slice 4): pure, headless. Names, texts
and tolerances `PROVISIONAL`. No Core field, no file format: a pair is *derived* each time from the rig and the
edit mesh's symmetry plane (a few bones, cheap).

**Pairing (W-7).** A name ends with a side token - case-insensitive, separator `_`, `.` or space, the list is fixed:
`Links`/`Rechts`, `L`/`R`, `Left`/`Right`. The partner has the same stem and the other token (`Wange_Links` ->
`Wange_Rechts`, `Eye.L` -> `Eye.R`; the partner keeps the token's case style). A name match is a pair only if the
partner's head and tail lie within `max(seam tolerance, 1 % of the bone length)` of the mirrored head and tail
(`PairState.PAIR`); a name match that fails this is `MISPLACED` and the text names it ("Wange_Rechts liegt nicht
gespiegelt"). A bone on the plane (head and tail within the seam tolerance) is its own partner (`ON_PLANE`). Which side
is "left" is the name's business, not the plane's: in the Gollum scenes `Auge_Links` sits at -X.

**Mirror plane.** The edit mesh's symmetry plane mapped to world through the object placement (`world_plane`), else the
world YZ plane (`WORLD_YZ`) when the mesh declares none.

**Mirroring a bone (W-8, `plan_mirror` / `apply_plan`).** The bone and its descendants across the plane. Head and tail
are reflected. The roll is chosen so that the mirrored bone's rest frame is the mirror image of the source's up to the
handedness flip: `y` and `z` mirror, `x` flips (`x' = -M x`, Blender's convention). Across the world YZ plane, for a bone
whose roll is referenced to the world X axis (`core.rig.rest_frame`: any bone not along X) this is `roll' = -roll`: a bone
with roll 0 mirrors to roll 0 and the same local pose values move both sides as mirror images (a bone along X references
the world Z axis and gets `roll' = pi - roll`). A name without a side token refuses; a partner that
exists is updated (head, tail, roll, parent), not duplicated; the parent is the partner of the parent if there is one,
else the same parent (an on-plane parent like "Hals"); a descendant on the plane is its own mirror and is left alone.

**Mirrored weight write (§6).** Under symmetry a write of bone `b` with target `x` at vertex `v` also writes `b'` at
`partner(v)` (`PairWrite`). Two vertices of one dab may receive both (a brush across the plane): they are applied in
a fixed order - **the vertex's own side's bone last** - so the result is exactly the mirror image (`PairWrite.write`).
A *seam* vertex (its own partner) is written jointly (W-12, `set_pair_weight`): the pair's **total** share is set by
the write rule as if it were one bone and split equally, so `b = b' = total / 2`.
"""

from __future__ import annotations

import dataclasses
import math
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from core import BoneId
from core.rig import Bone, Rig, rest_frame

from . import object_space
from .skin_weights import MAX_INFLUENCES, bone_share, set_bone_weight, soft_target
from .symmetry import CorrespondenceState, _signed_distance, vertex_correspondence

Vec3 = tuple[float, float, float]

#: W-7: the fixed side tokens, (left, right) each, matched case-insensitively after `_`, `.` or a space.
SIDE_TOKENS = (("links", "rechts"), ("l", "r"), ("left", "right"))
SEPARATORS = "_. "
_SIDE_NAME = re.compile(r"^(?P<stem>.+?)(?P<sep>[_. ])(?P<token>[A-Za-z]+)$")
#: §6: a name match must lie within this fraction of the bone length of the mirrored position (and never within less
#: than the seam tolerance).
PAIR_LENGTH_TOLERANCE = 0.01


# -- names -------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SideName:
    """A name split at its side token: `stem` + `sep` + `token`; `side` 0 = the left token, 1 = the right one."""

    stem: str
    sep: str
    token: str
    side: int

    def opposite(self) -> str:
        left, right = next(p for p in SIDE_TOKENS if p[self.side].lower() == self.token.lower())
        other = (left, right)[1 - self.side]
        return self.stem + self.sep + _match_case(self.token, other)


def _match_case(like: str, word: str) -> str:
    if like.isupper():
        return word.upper()
    if like.islower():
        return word.lower()
    return word.capitalize()


def split_side(name: str) -> Optional[SideName]:
    """The side token of `name`, None when the name has none (`Hals`, `Wange`, `Left` alone, `Eye_Lid`)."""
    m = _SIDE_NAME.match(name)
    if m is None:
        return None
    token = m.group("token").lower()
    for index, pair in enumerate(SIDE_TOKENS):
        for side in (0, 1):
            if pair[side] == token:
                return SideName(m.group("stem"), m.group("sep"), m.group("token"), side)
    return None


def partner_name(name: str) -> Optional[str]:
    """The name with the other side token (`Wange_Links` -> `Wange_Rechts`), None without a side token."""
    split = split_side(name)
    return None if split is None else split.opposite()


# -- the plane ---------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class MirrorPlane:
    """A plane in world space: `point` on it, `normal` a unit vector."""

    point: Vec3
    normal: Vec3

    def distance(self, p) -> float:
        return sum((p[i] - self.point[i]) * self.normal[i] for i in range(3))

    def reflect(self, p) -> Vec3:
        d = self.distance(p)
        return tuple(p[i] - 2.0 * d * self.normal[i] for i in range(3))  # type: ignore[return-value]

    def reflect_direction(self, v) -> Vec3:
        d = sum(v[i] * self.normal[i] for i in range(3))
        return tuple(v[i] - 2.0 * d * self.normal[i] for i in range(3))  # type: ignore[return-value]


#: The plane used when no mesh declares one (AD-041 §6): world YZ (mirror in X).
WORLD_YZ = MirrorPlane((0.0, 0.0, 0.0), (1.0, 0.0, 0.0))


def world_plane(edit_object, definition) -> MirrorPlane:
    """The symmetry `definition` (mesh space) of `edit_object` as a plane in world space."""
    point = object_space.to_world(edit_object, definition.plane_point)
    n = object_space.delta_to_world(edit_object, definition.plane_normal)
    length = math.sqrt(sum(c * c for c in n))
    return MirrorPlane(tuple(point), tuple(c / length for c in n))  # type: ignore[arg-type]


# -- pairs -------------------------------------------------------------------------------------------------------------


class PairState(Enum):
    ON_PLANE = "on_plane"      # head and tail on the plane: its own partner
    PAIR = "pair"              # a name match that lies mirrored
    NO_SIDE = "no_side"        # off the plane and the name has no side token
    NO_PARTNER = "no_partner"  # a side token, but no bone of the other name
    MISPLACED = "misplaced"    # a bone of the other name, not mirrored


@dataclass(frozen=True)
class PairInfo:
    """One bone's pairing: `partner` is the other bone (`PAIR`) or the bone itself (`ON_PLANE`), else None;
    `note` says it in German for the panels and the HUD."""

    state: PairState
    partner: Optional[BoneId]
    note: str

    @property
    def ok(self) -> bool:
        """The bone can take mirrored writes: on the plane or in a pair."""
        return self.state in (PairState.ON_PLANE, PairState.PAIR)


#: The refusal's closing words (AD-041 §6): what to do about a bone without a partner.
NEEDS_MIRROR_BONE = "braucht Spiegel-Knochen – ‚Knochen spiegeln‘ im Bone-Panel"


def on_plane(bone: Bone, plane: MirrorPlane, tolerance: float) -> bool:
    return all(abs(plane.distance(p)) <= tolerance for p in (bone.head, bone.tail))


def _mirrored_within(a: Bone, b: Bone, plane: MirrorPlane, tolerance: float) -> bool:
    """`b`'s head and tail lie at `a`'s mirrored head and tail (within the pair tolerance, symmetric in a, b)."""
    tol = max(tolerance, PAIR_LENGTH_TOLERANCE * max(a.length, b.length))
    return (math.dist(plane.reflect(a.head), b.head) <= tol and math.dist(plane.reflect(a.tail), b.tail) <= tol)


def pair_info(rig: Rig, bone: BoneId, plane: MirrorPlane, tolerance: float,
              by_name: Mapping[str, Bone] | None = None) -> PairInfo:
    """`bone`'s pairing against `plane` (module docstring); `tolerance` is the seam tolerance in world units. `by_name`:
    the rig's bones by name when the caller asks for many bones (`all_pairs`)."""
    b = rig.bone(bone)
    if on_plane(b, plane, tolerance):
        return PairInfo(PairState.ON_PLANE, b.id, "liegt auf der Symmetrie-Ebene")
    other = partner_name(b.name)
    if other is None:
        return PairInfo(PairState.NO_SIDE, None,
                        f"{b.name!r} liegt nicht auf der Symmetrie-Ebene und hat keine Seite im Namen (_Links …) – "
                        f"{NEEDS_MIRROR_BONE}")
    found = by_name.get(other) if by_name is not None else next((c for c in rig.bones if c.name == other), None)
    if found is None:
        return PairInfo(PairState.NO_PARTNER, None, f"{b.name!r} {NEEDS_MIRROR_BONE} (Name {other!r})")
    if not _mirrored_within(b, found, plane, tolerance) or on_plane(found, plane, tolerance):
        return PairInfo(PairState.MISPLACED, None, f"{other!r} liegt nicht gespiegelt zu {b.name!r}")
    return PairInfo(PairState.PAIR, found.id, f"Paar: {other!r}")


def symmetry_refusal_text(info: PairInfo) -> Optional[str]:
    """Why a mirrored write is refused under symmetry (None = it can write): the AD-041 §6 text (`info.note` names the
    bone)."""
    if info.ok:
        return None
    return f"{info.note}; Shift+S schaltet Symmetrie aus"


def left_right(rig: Rig, a: BoneId, b: BoneId) -> tuple[BoneId, BoneId]:
    """The two bones of a pair as (left-token bone, right-token bone)."""
    split = split_side(rig.bone(a).name)
    return (a, b) if split is not None and split.side == 0 else (b, a)


def all_pairs(rig: Rig, plane: MirrorPlane, tolerance: float) -> list[tuple[BoneId, BoneId]]:
    """Every pair of the rig once, as (left-token bone, right-token bone), in bone order."""
    out = []
    by_name = {b.name: b for b in rig.bones}
    for bone in rig.bones:
        info = pair_info(rig, bone.id, plane, tolerance, by_name)
        if info.state is PairState.PAIR:
            left, right = left_right(rig, bone.id, info.partner)
            if (left, right) not in out:
                out.append((left, right))
    return out


# -- mirroring a bone --------------------------------------------------------------------------------------------------


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def mirror_bone_geometry(bone: Bone, plane: MirrorPlane) -> tuple[Vec3, Vec3, float]:
    """`(head, tail, roll)` of the mirrored bone (module docstring: `y` and `z` mirror, `x` flips)."""
    head = plane.reflect(bone.head)
    tail = plane.reflect(bone.tail)
    rows, _ = rest_frame(bone)
    x = (rows[0][0], rows[1][0], rows[2][0])
    wanted = tuple(-c for c in plane.reflect_direction(x))
    base_rows, _ = rest_frame(dataclasses.replace(bone, head=head, tail=tail, roll=0.0))
    x0 = (base_rows[0][0], base_rows[1][0], base_rows[2][0])
    y = (base_rows[0][1], base_rows[1][1], base_rows[2][1])
    roll = math.atan2(_dot(wanted, _cross(y, x0)), _dot(wanted, x0))  # x = cos·x0 + sin·(y × x0), rig.rest_frame
    return head, tail, roll


@dataclass(frozen=True)
class MirrorStep:
    """One bone of a mirror plan. `existing` = the partner bone to update (None = a new bone); `parent` is
    `("bone", id-or-None)` (an existing bone, None = root) or `("plan", source id)` (the mirror of a bone planned
    earlier in the same plan)."""

    source: BoneId
    name: str
    existing: Optional[BoneId]
    head: Vec3
    tail: Vec3
    roll: float
    parent: tuple


@dataclass(frozen=True)
class MirrorPlan:
    steps: tuple = ()
    #: why nothing can be mirrored (None = the plan is valid)
    refusal: Optional[str] = None
    #: bones on the plane inside the branch (their own mirror: left alone)
    on_plane: tuple = ()
    #: parents that have no mirror: the new bone hangs on the same parent (names for the status line)
    shared_parents: tuple = ()


def _descendants(rig: Rig, start: BoneId) -> list[BoneId]:
    out = []

    def walk(bone):
        out.append(bone)
        for child in rig.children(bone):
            walk(child)

    walk(start)
    return out


def plan_mirror(rig: Rig, start: BoneId, plane: MirrorPlane, tolerance: float) -> MirrorPlan:
    """The plan that mirrors `start` and its descendants across `plane` (module docstring). Pure; a refusal is a
    `MirrorPlan.refusal` text, not an exception."""
    source = rig.bone(start)
    if on_plane(source, plane, tolerance):
        return MirrorPlan(refusal=f"{source.name!r} liegt auf der Symmetrie-Ebene – einen seitlichen Knochen wählen "
                                  f"(…_Links), der Spiegel entsteht auf der anderen Seite")
    order = _descendants(rig, start)
    planned: dict = {}  # source id -> MirrorStep
    on_plane_ids = []
    shared = []
    names_in_branch = {rig.bone(b).name for b in order}
    for bid in order:
        bone = rig.bone(bid)
        if bid != start and on_plane(bone, plane, tolerance):
            on_plane_ids.append(bid)
            continue
        other = partner_name(bone.name)
        if other is None:
            return MirrorPlan(refusal=f"Name braucht eine Seite (_Links …): {bone.name!r}")
        if other in names_in_branch:
            return MirrorPlan(refusal=f"{bone.name!r} und {other!r} liegen beide in dem Ast, der gespiegelt wird")
        existing = next((c for c in rig.bones if c.name == other), None)
        head, tail, roll = mirror_bone_geometry(bone, plane)
        parent = bone.parent
        if parent is None:
            where: tuple = ("bone", None)
        elif parent in planned:
            where = ("plan", parent)
        elif parent in on_plane_ids or on_plane(rig.bone(parent), plane, tolerance):
            where = ("bone", parent)
        else:
            info = pair_info(rig, parent, plane, tolerance)
            if info.state is PairState.PAIR:
                where = ("bone", info.partner)
            else:
                where = ("bone", parent)
                shared.append(rig.bone(parent).name)
        planned[bid] = MirrorStep(bid, other, None if existing is None else existing.id, head, tail, roll, where)
    return MirrorPlan(tuple(planned.values()), None, tuple(on_plane_ids), tuple(dict.fromkeys(shared)))


@dataclass(frozen=True)
class MirrorResult:
    rig: Rig
    created: tuple  # names
    updated: tuple  # names
    unchanged: tuple  # names


def apply_plan(rig: Rig, plan: MirrorPlan) -> MirrorResult:
    """The rig with the plan applied: new partners are added (in plan order, parents first), existing ones updated.
    Raises `ValueError` where the rig would be invalid (a re-parent that makes a cycle)."""
    made: dict = {}
    created, updated, unchanged = [], [], []
    for step in plan.steps:
        kind, ref = step.parent
        parent = made[ref] if kind == "plan" else ref
        if step.existing is None:
            rig, bid = rig.with_new_bone(step.name, step.head, step.tail, parent=parent, roll=step.roll)
            made[step.source] = bid
            created.append(step.name)
            continue
        old = rig.bone(step.existing)
        new = dataclasses.replace(old, head=step.head, tail=step.tail, roll=step.roll, parent=parent)
        made[step.source] = old.id
        if new == old:
            unchanged.append(step.name)
            continue
        rig = rig.with_bone(new)
        updated.append(step.name)
    return MirrorResult(rig, tuple(created), tuple(updated), tuple(unchanged))


# -- the write rule for a pair -----------------------------------------------------------------------------------------


def set_pair_weight(value, a: int, b: int, total: float, parent_of: Callable[[int], Optional[int]]) -> tuple:
    """W-12 on one vertex value (pure): the pair `(a, b)`'s **total** share is set to `total` by the write rule of
    `skin_weights.set_bone_weight`, as if the pair were one bone, and split equally: `a = b = total / 2`.

    - raising: every other share and the object's is scaled by `(1 - total) / (1 - old)`;
    - lowering: the freed share goes to the parents of `a` and `b` (half each; the one parent if they share it; the
      object for a root; a pair member as a parent is skipped up to its first outside ancestor);
    - more than four keys: the pair keeps two keys, so at most two others stay (the largest, ties the smaller key);
      the dropped shares go to the remaining others proportionally, the object's included.

    Returns the pairs in ascending key order (the Core canonicalizes them when written)."""
    if not (math.isfinite(total) and 0.0 <= total <= 1.0):
        raise ValueError(f"a weight lies in [0, 1]: {total!r}")
    a, b = int(a), int(b)
    shares = {int(k): float(w) for k, w in value}
    rest = max(0.0, 1.0 - math.fsum(shares.values()))
    old = shares.pop(a, 0.0) + shares.pop(b, 0.0)
    delta = total - old
    if delta > 0.0:
        scale = (1.0 - total) / (1.0 - old)
        shares = {k: w * scale for k, w in shares.items()}
        rest *= scale
    elif delta < 0.0:
        freed = -delta
        targets = []
        for member in (a, b):
            parent = parent_of(member)
            while parent is not None and int(parent) in (a, b):
                parent = parent_of(int(parent))
            targets.append(None if parent is None else int(parent))
        for parent, mass in ((targets[0], freed / 2.0), (targets[1], freed / 2.0)):
            if parent is None:
                rest += mass
            else:
                shares[parent] = shares.get(parent, 0.0) + mass
    shares = {k: w for k, w in shares.items() if w > 0.0}
    keys = 2 if total > 0.0 else 0
    if len(shares) + keys > MAX_INFLUENCES:
        keep = MAX_INFLUENCES - keys
        ranked = sorted(shares.items(), key=lambda kw: (-kw[1], kw[0]))
        kept, dropped = dict(ranked[:keep]), ranked[keep:]
        mass = math.fsum(w for _, w in dropped)
        remaining = math.fsum(kept.values()) + rest
        if remaining > 0.0:
            grow = (remaining + mass) / remaining
            kept = {k: w * grow for k, w in kept.items()}
        shares = kept
    if total > 0.0:
        shares[a] = shares[b] = total / 2.0
    return tuple(sorted(shares.items()))


def pair_total(value, a: int, b: int) -> float:
    return bone_share(value, a) + bone_share(value, b)


class PairWrite:
    """The mirrored write of one off-centre pair `(bone, partner)` on a mesh under its symmetry `definition`
    (module docstring, "Mirrored weight write"). `bone_side` = the sign (+1 / -1) of the side of the plane `bone` lies on
    (mesh space). Derived once per stroke / gesture from the mesh's correspondence (the topology does not change while
    one runs)."""

    def __init__(self, mesh, definition, bone: int, partner: int, bone_side: int,
                 parent_of: Callable[[int], Optional[int]], correspondence: Mapping | None = None) -> None:
        corr = vertex_correspondence(mesh) if correspondence is None else correspondence
        self.mesh = mesh
        self.definition = definition
        self.bone = int(bone)
        self.partner = int(partner)
        self.bone_side = 1 if bone_side >= 0 else -1
        self.parent_of = parent_of
        #: vertex -> its mirror vertex (a paired, off-plane vertex)
        self.mirror: dict = {v: c.partner for v, c in corr.items()
                             if c.state is CorrespondenceState.PAIRED and c.partner is not None}
        #: vertices that are their own partner (the declared seam): written jointly (W-12)
        self.seam: frozenset = frozenset(v for v, c in corr.items() if c.state is CorrespondenceState.SEAM)
        self._sides: dict = {}

    def side_of(self, v) -> int:
        side = self._sides.get(v)
        if side is None:
            d = _signed_distance(self.mesh.vertex_position(v), self.definition.plane_point, self.definition.plane_normal)
            side = self._sides[v] = 1 if d >= 0.0 else -1
        return side

    def affected(self, vertices: Iterable) -> tuple:
        """`vertices` and their mirror vertices (what a write of them touches), first-seen order."""
        out: dict = {}
        for v in vertices:
            out[v] = None
            p = self.mirror.get(v)
            if p is not None:
                out[p] = None
        return tuple(out)

    def order(self, v) -> tuple:
        """The bones in the order they are applied at `v`: **the vertex's own side's bone last**."""
        if self.side_of(v) == self.bone_side:
            return (self.partner, self.bone)
        return (self.bone, self.partner)

    def write(self, value, v, x_bone: Optional[float], x_partner: Optional[float]) -> tuple:
        """`value` with `bone` set to `x_bone` and `partner` to `x_partner` (None = not written), applied in `order(v)`
        by the write rule, each from the result of the one before."""
        targets = {self.bone: x_bone, self.partner: x_partner}
        for k in self.order(v):
            x = targets[k]
            if x is not None:
                value = set_bone_weight(value, k, x, self.parent_of)
        return value

    def write_seam(self, value, total: float) -> tuple:
        return set_pair_weight(value, self.bone, self.partner, total, self.parent_of)


# -- mirroring the weights (L -> R) ------------------------------------------------------------------------------------


def mirror_weights(mesh, layer, pairs: Iterable[tuple[int, int]], parent_of: Callable[[int], Optional[int]],
                   correspondence: Mapping, mask: Mapping | None = None) -> tuple[int, int]:
    """"Gewichte spiegeln (L → R)" (AD-041 §6) over the whole mesh, inside the caller's recording: for every pair
    `(left, right)` the **right** bone becomes the mirror image of the left one - its share at `u` is the left bone's
    share at `partner(u)` (0 where there is none: a replace, the freed share goes to the parent by the write rule). A seam
    vertex gets the pair's total shared equally (W-12; idempotent). Left bones are not touched, except at seam vertices.
    Masked vertices keep their values (`m >= 1`), a partial mask scales the change by `1 - m`.
    Returns (vertices rewritten, weighted vertices without a partner - left as they were)."""
    mask = mask or {}
    changed: set = set()
    unpaired = 0
    for left, right in pairs:
        left, right = int(left), int(right)
        source = dict(mesh.layer_items(layer))  # the shares before this pair is written
        seen: set = set()
        for v, value in source.items():
            if bone_share(value, left) <= 0.0 and bone_share(value, right) <= 0.0:
                continue
            c = correspondence.get(v)
            if c is not None and c.state is CorrespondenceState.SEAM:
                seen.add(v)
            elif c is not None and c.state is CorrespondenceState.PAIRED and c.partner is not None:
                seen.add(v)
                seen.add(c.partner)
            else:
                unpaired += 1
        for u in sorted(seen):
            m = mask.get(u, 0.0)
            if m >= 1.0:
                continue
            c = correspondence[u]
            current = mesh.layer_value(layer, u)
            if c.state is CorrespondenceState.SEAM:
                old = pair_total(current, left, right)
                new = set_pair_weight(current, left, right, old, parent_of)
                if m > 0.0:
                    half = soft_target(bone_share(current, right), bone_share(new, right), 1.0 - m)
                    new = set_bone_weight(current, right, half, parent_of)
            else:
                src = source.get(c.partner, ())
                x = bone_share(src, left)
                old = bone_share(current, right)
                if m > 0.0:
                    x = soft_target(old, x, 1.0 - m)
                new = set_bone_weight(current, right, min(1.0, max(0.0, x)), parent_of)
            if new != current:
                mesh.set_layer_value(layer, u, new)
                changed.add(u)
    return len(changed), unpaired


__all__ = [
    "MirrorPlan", "MirrorPlane", "MirrorResult", "MirrorStep", "NEEDS_MIRROR_BONE", "PairInfo", "PairState",
    "PairWrite", "SIDE_TOKENS", "SideName", "WORLD_YZ", "all_pairs", "apply_plan", "left_right", "mirror_bone_geometry",
    "mirror_weights", "on_plane", "pair_info", "pair_total", "partner_name", "plan_mirror", "set_pair_weight",
    "split_side", "symmetry_refusal_text", "world_plane",
]
