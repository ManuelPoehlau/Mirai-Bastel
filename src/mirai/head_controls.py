"""Head control (AD-053 §23.3): the head's turn, nod and tilt as three values in degrees on one bone. Pure, headless; names,
texts and ranges `PROVISIONAL`.

- **Values** (`HeadValues`, view state saved in `"view"."head"`, no Undo per drag, as the jaw's): `yaw` + = toward the
  viewer's right, `pitch` + = up, `roll` + = counter-clockwise as seen from the front (the axes of a take's head pose).
- **Bone** (`head_bone`): nothing is set up. The bone that carries the jaw, else the one that carries every lid
  control's eye, else one called Kopf / Head / Hals / Neck.
- **Channel** (`head_channels`): `M = Ry(yaw)·Rx(-pitch)·Rz(roll)` in world axes (a head faces +Z, Y up), about the bone's
  head, as a rest-frame rotation `R_bᵀ·M·R_b`. Composed as the jaw's („add“, `jaw_controls.shown_pose`), but first: the
  gaze is measured from the head-carried eyes.
- **Weights** (`carry`): a skull without weights on the bone stays at rest while jaw, lids and eyes turn - the face
  tears. „Kopf vorbereiten“ gives the bone what no other bone holds, faded out down the neck.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace
from typing import Optional

from core import BoneId
from core.rig import Rig, rest_frame

from .skinning import BonePose

YAW, PITCH, ROLL = "yaw", "pitch", "roll"
AXES = (YAW, PITCH, ROLL)
LABELS = {YAW: "Drehen", PITCH: "Nicken", ROLL: "Neigen"}
MAX_DEGREES = 60.0
DECIMALS = 1
_NAMES = re.compile(r"^(bone_)?(kopf|head|hals|neck)([_ .\-\d].*)?$", re.IGNORECASE)

#: how far up the neck bone (share of its length) the skull is fully carried
CARRY_FULL = 0.85
#: the head counts as carried when at most this share of its skull points is less than half held by bones
LOOSE_MOST = 0.05

TEXT_NO_BONE = "kein Kopf-Knochen: Kiefer oder Lider einrichten, oder einen Knochen „Kopf“ oder „Hals“ nennen"


def clamp(value: float) -> float:
    return round(min(max(float(value), -MAX_DEGREES), MAX_DEGREES), DECIMALS) + 0.0


@dataclass(frozen=True)
class HeadValues:
    yaw: float = 0.0
    pitch: float = 0.0
    roll: float = 0.0

    def __post_init__(self) -> None:
        for axis in AXES:
            object.__setattr__(self, axis, clamp(getattr(self, axis)))

    @property
    def is_zero(self) -> bool:
        return not (self.yaw or self.pitch or self.roll)

    def get(self, axis: str) -> float:
        if axis not in AXES:
            raise ValueError(f"Kopf: unbekannter Regler {axis!r}")
        return getattr(self, axis)

    def with_values(self, values: dict) -> "HeadValues":
        for axis in values:
            self.get(axis)
        return replace(self, **values)

    def to_dict(self) -> dict:
        return {axis: getattr(self, axis) for axis in AXES}

    @classmethod
    def from_dict(cls, raw) -> "HeadValues":
        """The saved form, strictly (a malformed section is skipped by the loader)."""
        if not isinstance(raw, dict):
            raise ValueError(f"head: kein Objekt: {raw!r}")
        values = {}
        for axis in AXES:
            value = raw.get(axis, 0.0)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"head: {axis} = {value!r}")
            values[axis] = float(value)
        return cls(**values)


ZERO = HeadValues()


def head_bone(rig: Optional[Rig]) -> Optional[BoneId]:
    """The bone the head turns on (module docstring), None without one."""
    if rig is None:
        return None
    taken = {c.bone for c in rig.jaw_controls} | {b for c in rig.lid_controls for b in c.bone_ids()}
    for control in rig.jaw_controls:
        parent = rig.bone(control.bone).parent
        if parent is not None and parent not in taken:
            return parent
    parents = {rig.bone(c.eye).parent for c in rig.lid_controls}
    if len(parents) == 1 and None not in parents and not parents & taken:
        return next(iter(parents))
    named = [(b, m.group(2).lower()) for b in rig.bones if b.id not in taken and (m := _NAMES.match(b.name))]
    named.sort(key=lambda item: item[1] in ("hals", "neck"))
    return named[0][0].id if named else None


def matrix(yaw: float, pitch: float, roll: float) -> tuple:
    """`Ry(yaw)·Rx(-pitch)·Rz(roll)`, degrees, rows."""
    cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
    cr, sr = math.cos(math.radians(roll)), math.sin(math.radians(roll))
    return ((cy * cr - sy * sp * sr, -cy * sr - sy * sp * cr, sy * cp),
            (cp * sr, cp * cr, sp),
            (-sy * cr - cy * sp * sr, sy * sr - cy * sp * cr, cy * cp))


def _mul(a, b) -> tuple:
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def head_channels(rig: Optional[Rig], values: HeadValues) -> dict:
    """`{head BoneId: BonePose}`, empty at zero or without a head bone."""
    if values.is_zero:
        return {}
    bone = head_bone(rig)
    if bone is None:
        return {}
    frame, _ = rest_frame(rig.bone(bone))
    back = tuple(zip(*frame))
    return {bone: BonePose(rotation=_mul(_mul(back, matrix(values.yaw, values.pitch, values.roll)), frame))}


def carry(rig: Rig, bone: BoneId, point) -> float:
    """How much of a world point's free share the head bone takes: 0 at its root and below, 1 from `CARRY_FULL` of its
    length on, smooth between. Measured up the bone and straight up, the larger one: the chin lies in front of a slanted
    neck bone, the back of the skull behind it."""
    b = rig.bone(bone)
    d = [b.tail[i] - b.head[i] for i in range(3)]
    length = math.sqrt(sum(x * x for x in d))
    if length <= 0.0:
        return 0.0
    p = [point[i] - b.head[i] for i in range(3)]
    along = sum(p[i] * d[i] for i in range(3)) / (length * length)
    up = p[1] / d[1] if d[1] > 0.25 * length else along
    t = min(max(max(along, up) / CARRY_FULL, 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def with_carry(value, bone: BoneId, amount: float, most: int = 4) -> tuple:
    """A vertex' weights with `amount` of its free share given to `bone` (what the other bones hold stays; a vertex that
    holds `most` bones already gives its smallest one up)."""
    shares = {int(k): float(w) for k, w in value}
    held = shares.pop(int(bone), 0.0)
    x = max(held, max(0.0, 1.0 - math.fsum(shares.values())) * amount)  # a second call changes nothing
    if x == held:
        return tuple(value)
    if x < 1e-4:
        return tuple(value)
    if len(shares) >= most:
        x += shares.pop(min(shares, key=lambda k: (shares[k], k)))
    shares[int(bone)] = min(x, 1.0)
    return tuple(sorted(shares.items()))


def carried(rig: Rig, bone: BoneId, rows) -> bool:
    """Whether bones hold the skull: `rows` are (world point, weights) of one mesh; any bone counts (an artist may split
    the skull between several)."""
    skull = loose = 0
    for point, value in rows:
        if carry(rig, bone, point) < 0.9:
            continue
        skull += 1
        if math.fsum(w for _, w in value) < 0.5:
            loose += 1
    return loose <= LOOSE_MOST * skull
