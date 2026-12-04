"""Jaw controls, the app part (AD-044 §4-§6, slice 2): pure, headless. Names, texts, ranges and tolerances
`PROVISIONAL`.

The setup lives in the Core (`core.rig.JawControl`, `Rig.jaw_controls`, slice 1); this module turns the „Öffnen“
values into jaw-bone channels and holds the pure pieces of the app commands (capture plan, symmetrization, the
world-space carry of a rest edit, what the panel reads).

- **Values** (`JawValues`, view state - saved in `"view"."jaw"`, no Undo per drag, §4.1 / §5): per jaw bone a whole
  percent in `[0, 100]` (J4: nothing negative), `f = value / 100`.
- **Channel** (§4.2, `jaw_channel`): `f = 0` -> none; `f = 1` -> `BonePose(C, t₁)` as stored (bit-exact); otherwise
  `BonePose(R(a, f·θ), g_k(f)·t₁)` - Rodrigues about the open rotation's axis by `f` times its angle (the lid module's
  `axis_angle` / `rodrigues`, not a copy) and the slide through `g_k(f) = f·((1 − k) + k·f)`. The slide stays along the
  rest-frame axes and is not turned by the rotation (`skinning._bone_world`: the head goes to `h + R_b·g_k(f)·t₁`).
- **Composition** ("add", §4.4, `compose`): `L_shown = L_jaw ∘ L_user` - `x -> R_j·(s·R_u·x + t_u) + t_j`, i.e.
  `BonePose(R_j·R_u, R_j·t_u + t_j, s)`. Its own function: the lid `compose` has no translation and stays untouched.
- **Symmetry** (§6, `symmetrize`): with `n` the plane normal in the bone's rest frame, the rotation becomes its twist
  about `n` (swing-twist of the quaternion) and the slide loses its `n` component. An input that already turns about
  `n` and slides perpendicular to it (exactly) comes back as it is.
- **Rest edit** (§4.3, `carried`): a rest-frame change of the jaw bone carries the control in world space -
  `C' = R'ᵀ·R·C·Rᵀ·R'`, `t₁' = R'ᵀ·R·t₁`; an unchanged frame keeps the control as it is.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Optional

from core import BoneId
from core.rig import JawControl, Rig, rest_frame

from .lid_controls import axis_angle, is_near_identity, rodrigues
from .skinning import BonePose

Vec3 = tuple[float, float, float]
Mat3 = tuple[Vec3, Vec3, Vec3]

#: §4.1 / J4: the „Öffnen“ range in whole percent (0 = rest, 100 = the captured open pose).
MIN_PERCENT = 0
MAX_PERCENT = 100
#: §4.5: the widest opening a capture takes (degrees, `PROVISIONAL`).
MAX_CAPTURE_DEGREES = 90.0
#: §6: the largest swing (degrees) and side slide (fraction of the bone length) symmetrized; above = refused.
SYMMETRY_SWING_DEGREES = 1.0
SYMMETRY_SLIDE_FRACTION = 0.01
#: §6: a correction above this (degrees / world units) is named in the status line.
SYMMETRY_REPORT = 1e-9

_I3: Mat3 = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
_ZERO: Vec3 = (0.0, 0.0, 0.0)

# -- texts (German, `PROVISIONAL`) -------------------------------------------------------------------------------------

TEXT_NO_CONTROL = "kein Kiefer eingerichtet"
TEXT_VALUE_NOT_ZERO = "Kiefer-Regler erst auf 0"
TEXT_NO_SCALE = "ein Kiefer öffnet durch Drehen und Gleiten, nicht durch Skalieren"
TEXT_ROTATE = "ein Kiefer öffnet durch Drehen"
TEXT_AT_REST = "der Kiefer ist in Ruhe – erst im Pose-Modus öffnen (E um X, W nach vorn-unten), dann übernehmen"
TEXT_ASYMMETRIC = "Kiefer seitlich gedreht oder verschoben: mit X öffnen, mit Y/Z gleiten"
TEXT_EYE_BONE = "ein Augenknochen kann nicht der Kiefer sein"


# -- small matrix helpers ----------------------------------------------------------------------------------------------


def _matmul(a: Mat3, b: Mat3) -> Mat3:
    return tuple(  # type: ignore[return-value]
        tuple(a[i][0] * b[0][j] + a[i][1] * b[1][j] + a[i][2] * b[2][j] for j in range(3)) for i in range(3)
    )


def _transpose(a: Mat3) -> Mat3:
    return ((a[0][0], a[1][0], a[2][0]), (a[0][1], a[1][1], a[2][1]), (a[0][2], a[1][2], a[2][2]))


def _apply(m: Mat3, v: Vec3) -> Vec3:
    return (
        m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
        m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
        m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2],
    )


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _length(v: Vec3) -> float:
    return math.sqrt(_dot(v, v))


# -- the curve and the channel -----------------------------------------------------------------------------------------


def slide_fraction(f: float, k: float) -> float:
    """§4.2: `g_k(f) = f·((1 − k) + k·f)` - 0 at 0, 1 at 1 (exactly), monotone on [0, 1] for every k in [0, 1]."""
    if f == 1.0:
        return 1.0
    return f * ((1.0 - k) + k * f)


_AXIS_CACHE: dict = {}


def _cached_axis_angle(rotation: Mat3) -> tuple[Vec3, float]:
    """`axis_angle` once per open rotation (§4.2: read once, cached; a matrix is a hashable tuple)."""
    hit = _AXIS_CACHE.get(rotation)
    if hit is None:
        if len(_AXIS_CACHE) > 256:
            _AXIS_CACHE.clear()
        hit = _AXIS_CACHE[rotation] = axis_angle(rotation)
    return hit


def jaw_channel(control: JawControl, f: float, curve: Optional[float] = None) -> Optional[BonePose]:
    """§4.2: the jaw channel at fraction `f` (`curve` overrides the control's `k`: the panel's live preview). None at
    `f = 0` or without a captured open pose; the stored pose itself at `f = 1`."""
    rotation = control.open_rotation
    if rotation is None or f == 0.0:
        return None
    if f == 1.0:
        return BonePose(rotation=rotation, translation=control.open_translation)
    axis, angle = _cached_axis_angle(rotation)
    g = slide_fraction(f, control.curve if curve is None else curve)
    t = control.open_translation
    return BonePose(rotation=rodrigues(axis, f * angle), translation=(g * t[0], g * t[1], g * t[2]))


# -- values ------------------------------------------------------------------------------------------------------------


def clamp_percent(value: int) -> int:
    return max(MIN_PERCENT, min(MAX_PERCENT, int(value)))


def _int(value) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"not an int: {value!r}")
    return value


@dataclass(frozen=True)
class JawValues:
    """The „Öffnen“ values (module docstring): `(bone, percent)` rows in ascending bone order, only non-zero ones.
    Immutable, so a History companion can hold one."""

    bones: tuple[tuple[BoneId, int], ...] = ()

    def __post_init__(self) -> None:
        rows = []
        for bone, percent in self.bones:
            row = (BoneId(int(bone)), clamp_percent(percent))
            if row[1]:
                rows.append(row)
        rows.sort(key=lambda r: int(r[0]))
        if len({int(r[0]) for r in rows}) != len(rows):
            raise ValueError("JawValues: ein Knochen zweimal")
        object.__setattr__(self, "bones", tuple(rows))

    @property
    def is_zero(self) -> bool:
        return not self.bones

    def get(self, bone: BoneId) -> int:
        for b, percent in self.bones:
            if b == bone:
                return percent
        return 0

    def fraction(self, bone: BoneId) -> float:
        """`f = value / 100` (100 % gives exactly 1.0)."""
        return self.get(bone) / 100.0

    def with_value(self, bone: BoneId, percent: int) -> "JawValues":
        bone = BoneId(int(bone))
        return JawValues(tuple(r for r in self.bones if r[0] != bone) + ((bone, clamp_percent(percent)),))

    def only_bones(self, bones: Iterable[BoneId]) -> "JawValues":
        """These values without the rows of bones not in `bones` (a jaw whose control is gone)."""
        keep = set(bones)
        return JawValues(tuple(r for r in self.bones if r[0] in keep))

    def to_dict(self) -> dict:
        """`{"bones": [[bone, percent], ...]}` (§5)."""
        return {"bones": [[int(b), p] for b, p in self.bones]}

    @classmethod
    def from_dict(cls, raw) -> "JawValues":
        """The saved form, strictly: a malformed entry raises (the view section is then skipped); values clamped."""
        if not isinstance(raw, dict):
            raise ValueError(f"jaw: kein Objekt: {raw!r}")
        rows = []
        for entry in raw.get("bones", []):
            if not isinstance(entry, list) or len(entry) != 2:
                raise ValueError(f"jaw: Eintrag {entry!r}")
            rows.append((_int(entry[0]), _int(entry[1])))
        return cls(tuple(rows))  # type: ignore[arg-type]


ZERO = JawValues()


# -- channels and the shown pose ---------------------------------------------------------------------------------------


def jaw_channels(rig: Optional[Rig], values: JawValues, preview: Optional[tuple] = None) -> dict:
    """`{jaw BoneId: BonePose}` of every control with an open pose and a non-zero value. `preview`: `(bone, k)` - the
    panel's curve while dragged (view only). Empty = the jaw adds nothing (§5: not posed by the jaw)."""
    out: dict = {}
    if rig is None or values.is_zero:
        return out
    for control in rig.jaw_controls:
        curve = preview[1] if preview is not None and preview[0] == control.bone else None
        channel = jaw_channel(control, values.fraction(control.bone), curve)
        if channel is not None:
            out[control.bone] = channel
    return out


def compose(jaw: BonePose, user: Optional[BonePose]) -> BonePose:
    """§4.4 "add": `L_jaw ∘ L_user` = `BonePose(R_j·R_u, R_j·t_u + t_j, s)`. Without a user channel the jaw channel as
    it is (so `f = 1` shows the stored pose exactly)."""
    if user is None or user.is_identity:
        return jaw
    rj, tj = jaw.rotation, jaw.translation
    rt = _apply(rj, user.translation)
    return BonePose(rotation=_matmul(rj, user.rotation), translation=(rt[0] + tj[0], rt[1] + tj[1], rt[2] + tj[2]),
                    scale=user.scale)


def shown_pose(pose: Mapping, channels: Mapping) -> Mapping:
    """The pose with the jaw channels composed onto the jaw bones (§4.4's last step, after the lids); `pose` itself is
    not written and comes back as it is when there are no channels."""
    if not channels:
        return pose
    shown = dict(pose)
    for bone, channel in channels.items():
        shown[bone] = compose(channel, pose.get(bone))
    return shown


# -- symmetry (§6) -----------------------------------------------------------------------------------------------------


def _quaternion(m: Mat3) -> tuple[float, float, float, float]:
    """`(w, x, y, z)` of a rotation (rows), `w >= 0` (Shepperd: the largest diagonal term first)."""
    trace = m[0][0] + m[1][1] + m[2][2]
    if trace > 0.0:
        s = 2.0 * math.sqrt(trace + 1.0)
        q = (0.25 * s, (m[2][1] - m[1][2]) / s, (m[0][2] - m[2][0]) / s, (m[1][0] - m[0][1]) / s)
    elif m[0][0] >= m[1][1] and m[0][0] >= m[2][2]:
        s = 2.0 * math.sqrt(1.0 + m[0][0] - m[1][1] - m[2][2])
        q = ((m[2][1] - m[1][2]) / s, 0.25 * s, (m[0][1] + m[1][0]) / s, (m[0][2] + m[2][0]) / s)
    elif m[1][1] >= m[2][2]:
        s = 2.0 * math.sqrt(1.0 + m[1][1] - m[0][0] - m[2][2])
        q = ((m[0][2] - m[2][0]) / s, (m[0][1] + m[1][0]) / s, 0.25 * s, (m[1][2] + m[2][1]) / s)
    else:
        s = 2.0 * math.sqrt(1.0 + m[2][2] - m[0][0] - m[1][1])
        q = ((m[1][0] - m[0][1]) / s, (m[0][2] + m[2][0]) / s, (m[1][2] + m[2][1]) / s, 0.25 * s)
    return q if q[0] >= 0.0 else (-q[0], -q[1], -q[2], -q[3])


def _matrix(q: tuple[float, float, float, float]) -> Mat3:
    w, x, y, z = q
    return (
        (1.0 - 2.0 * (y * y + z * z), 2.0 * (x * y - w * z), 2.0 * (x * z + w * y)),
        (2.0 * (x * y + w * z), 1.0 - 2.0 * (x * x + z * z), 2.0 * (y * z - w * x)),
        (2.0 * (x * z - w * y), 2.0 * (y * z + w * x), 1.0 - 2.0 * (x * x + y * y)),
    )


@dataclass(frozen=True)
class Symmetrized:
    """`symmetrize`'s result: the symmetric rotation and slide (None = undefined twist, a half-turn swing), and the
    removed parts - the swing angle (degrees) and the side slide `|t·n|`."""

    rotation: Optional[Mat3]
    translation: Vec3
    swing_degrees: float
    side_slide: float

    @property
    def changed(self) -> bool:
        return self.swing_degrees > SYMMETRY_REPORT or self.side_slide > SYMMETRY_REPORT


def symmetrize(rotation: Mat3, translation: Vec3, normal: Vec3) -> Symmetrized:
    """§6: the rotation's twist about the unit `normal` (the quaternion's vector part projected onto it, renormalized)
    and the slide without its `normal` component. Bit-exact identity for an input that already turns about `normal`
    (`R·n = n = Rᵀ·n` exactly) and slides perpendicular to it (`t·n = 0` exactly)."""
    tn = _dot(translation, normal)
    if _apply(rotation, normal) == tuple(normal) and _apply(_transpose(rotation), normal) == tuple(normal):
        if tn == 0.0:
            return Symmetrized(rotation, translation, 0.0, 0.0)
        twist = rotation
        swing = 0.0
    else:
        w, x, y, z = _quaternion(rotation)
        p = x * normal[0] + y * normal[1] + z * normal[2]
        size = math.hypot(w, p)
        if size <= 1e-12:
            return Symmetrized(None, translation, 180.0, abs(tn))
        tw = (w / size, p * normal[0] / size, p * normal[1] / size, p * normal[2] / size)
        twist = _matrix(tw)
        # q = swing·twist: the swing's real part is the 4D dot of q and the twist
        dot = abs(w * tw[0] + x * tw[1] + y * tw[2] + z * tw[3])
        swing = math.degrees(2.0 * math.acos(min(1.0, dot)))
    slid = tuple(translation[i] - tn * normal[i] for i in range(3))
    return Symmetrized(twist, slid, swing, abs(tn))  # type: ignore[arg-type]


def normal_in_frame(rig: Rig, bone: BoneId, world_normal: Vec3) -> Vec3:
    """The plane normal in the bone's rest frame: `R_bᵀ·n` (unit when `n` is)."""
    rb, _ = rest_frame(rig.bone(bone))
    return _apply(_transpose(rb), world_normal)


# -- the rest edit (§4.3) ----------------------------------------------------------------------------------------------


def carried(control: JawControl, before, after) -> JawControl:
    """§4.3: `control` after its bone's rest frame went from `before` to `after` (`Bone`s), kept in world space:
    `C' = R'ᵀ·R·C·Rᵀ·R'`, `t₁' = R'ᵀ·R·t₁`, the curve unchanged. The same rest frame keeps the control as it is."""
    r, _ = rest_frame(before)
    r2, _ = rest_frame(after)
    if r == r2 or control.open_rotation is None:
        return control
    turn = _matmul(_transpose(r2), r)  # R'ᵀ·R
    rotation = _matmul(_matmul(turn, control.open_rotation), _transpose(turn))
    translation = _apply(turn, control.open_translation) if control.has_slide else _ZERO
    return replace(control, open_rotation=rotation, open_translation=translation)


def world_open(control: JawControl, bone) -> tuple[Mat3, Vec3]:
    """The open pose in world terms: `(R·C·Rᵀ, R·t₁)` (`bone` a `Bone`) - what §4.3 keeps across a rest edit."""
    r, _ = rest_frame(bone)
    c = control.open_rotation or _I3
    return _matmul(_matmul(r, c), _transpose(r)), _apply(r, control.open_translation)


# -- capture (§4.5) ----------------------------------------------------------------------------------------------------


def angle_degrees(m: Mat3) -> float:
    return math.degrees(axis_angle(m)[1])


@dataclass(frozen=True)
class CapturePlan:
    """§4.5: what a capture takes. `refusal` set = nothing happens. `control` = the control with its new open pose;
    `symmetry` = the symmetrization applied (None = none: no symmetry plane, or the jaw off it)."""

    refusal: Optional[str] = None
    control: Optional[JawControl] = None
    symmetry: Optional[Symmetrized] = None


def plan_capture(rig: Optional[Rig], bone: BoneId, pose: Mapping, values: JawValues,
                 normal: Optional[Vec3] = None) -> CapturePlan:
    """§4.5 „Offen übernehmen“ as a plan (pure). Needs the bone's control, its value at 0, the bone's user channel a
    rotation (not the identity, at most `MAX_CAPTURE_DEGREES`) with scale 1, a slide allowed. `normal`: the symmetry
    plane's normal in the bone's rest frame when the jaw lies on the plane (§6) - then the pose is symmetrized within
    the tolerance and refused above it."""
    control = None if rig is None or not rig.has_bone(bone) else rig.jaw_control(bone)
    if control is None:
        return CapturePlan(TEXT_NO_CONTROL)
    if values.get(bone) != 0:
        return CapturePlan(TEXT_VALUE_NOT_ZERO)
    channel = pose.get(bone)
    if channel is None or channel.is_identity:
        return CapturePlan(TEXT_AT_REST)
    if channel.scale != 1.0:
        return CapturePlan(TEXT_NO_SCALE)
    if is_near_identity(channel.rotation):
        return CapturePlan(TEXT_ROTATE)
    if angle_degrees(channel.rotation) > MAX_CAPTURE_DEGREES:
        return CapturePlan(f"ein Kiefer öffnet höchstens {MAX_CAPTURE_DEGREES:g}°")
    rotation, translation, symmetry = channel.rotation, channel.translation, None
    if normal is not None:
        symmetry = symmetrize(rotation, translation, normal)
        limit = SYMMETRY_SLIDE_FRACTION * rig.bone(bone).length
        if symmetry.rotation is None or symmetry.swing_degrees > SYMMETRY_SWING_DEGREES or symmetry.side_slide > limit:
            return CapturePlan(TEXT_ASYMMETRIC)
        rotation, translation = symmetry.rotation, symmetry.translation
        if is_near_identity(rotation):
            return CapturePlan(TEXT_ROTATE)
    try:
        new = replace(control, open_rotation=rotation, open_translation=translation)
    except ValueError as exc:
        return CapturePlan(str(exc))
    return CapturePlan(None, new, symmetry)


# -- what the panel reads ----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class JawInfo:
    """One control for the panel: the bone, its „Öffnen“ value, the captured opening angle and slide (None / 0 = not
    captured; the slide also as a fraction of the bone length), the stored curve and the one shown (a live preview),
    whether the bone's user channel is not the identity (AD-043 condition B: „Handdrehung aktiv“) and whether it lies
    off the symmetry plane while symmetry is on (a warning)."""

    bone: BoneId
    name: str
    value: int
    open_degrees: Optional[float]
    slide: float
    slide_ratio: float
    curve: float
    shown_curve: float
    manual: bool
    off_plane: bool

    @property
    def captured(self) -> bool:
        return self.open_degrees is not None


@dataclass(frozen=True)
class JawState:
    """`Application.jaw_state()`: one `JawInfo` per control (bone order) and whether the jaw poses the rig now (§5)."""

    controls: tuple[JawInfo, ...]
    posed: bool

    @property
    def manual(self) -> tuple[BoneId, ...]:
        return tuple(c.bone for c in self.controls if c.manual)


def jaw_state(rig: Optional[Rig], values: JawValues, pose: Mapping, preview: Optional[tuple] = None,
              off_plane: Iterable[BoneId] = ()) -> JawState:
    if rig is None:
        return JawState((), False)
    off = set(off_plane)
    infos = []
    for control in rig.jaw_controls:
        bone = rig.bone(control.bone)
        slide = _length(control.open_translation)
        channel = pose.get(control.bone)
        shown = preview[1] if preview is not None and preview[0] == control.bone else control.curve
        infos.append(JawInfo(
            control.bone, bone.name, values.get(control.bone),
            None if control.open_rotation is None else angle_degrees(control.open_rotation),
            slide, slide / bone.length, control.curve, shown,
            channel is not None and not channel.is_identity, control.bone in off,
        ))
    return JawState(tuple(infos), bool(jaw_channels(rig, values, preview)))


__all__ = [
    "MAX_CAPTURE_DEGREES", "MAX_PERCENT", "MIN_PERCENT", "ZERO", "CapturePlan", "JawInfo", "JawState", "JawValues",
    "Symmetrized", "angle_degrees", "carried", "compose", "jaw_channel", "jaw_channels", "jaw_state",
    "normal_in_frame", "plan_capture", "shown_pose", "slide_fraction", "symmetrize", "world_open",
]
