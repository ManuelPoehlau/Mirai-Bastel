"""Lid controls, the app part (AD-043 §4-§6, slice 2): pure, headless. Names, texts, ranges and tolerances
`PROVISIONAL`.

The setup lives in the Core (`core.rig.LidControl`, `Rig.lid_controls`, slice 1); this module turns the slider values
into lid-bone channels and holds the pure pieces of the app commands (capture plan, mirror).

- **Values** (`LidValues`, view state - saved in `"view"."lids"`, no Undo per drag, §4.1 / §5.3): the scene-wide
  `Blinzeln` and per eye bone `(blink, upper, lower)`, whole percent in `[MIN_PERCENT, MAX_PERCENT]`. A slot is
  `BLINK` (the scene-wide one) or `(eye BoneId, "blink" | "upper" | "lower")`.
- **Fraction per lid** (L1 = M, §4.1): `f = clamp(Blinzeln + Blinzeln_s + Oberlid_s, -100, 100) / 100` (the lower lid
  with `Unterlid_s`); the sum in integers, divided once, so 100 % gives exactly 1.0.
- **Channel** (§4.2, `lid_rotation`): `f = 0` -> none; `f = 1` -> the stored closed rotation as it is (bit-exact);
  otherwise `R(a, f·θ)` (Rodrigues) about the closed rotation's axis `a` by `f` times its angle `θ`; `f < 0` turns the
  other way (wider open). A rotation only - the lid turns about its head (the eyeball's centre).
- **Composition** ("add", L3, §4.4, `compose`): `L_shown = L_slider ∘ L_user` - the user's channel first, then the
  slider turn in the rest frame. `shown_pose` applies it after the gaze replaced the eye bones' channels (the order of
  `ObjectController.shown_pose`).
- **Follow** (AD-048 part B, §9.2, `follow_channels`): per lid `(up, down)` of `LidControl.upper_follow` /
  `lower_follow`; while the gaze drives the eye bone, the lid turns about the eye's horizontal axis (`f × u` of the linked
  eye's rest frame, in the lid bone's rest frame) by `k·height·(1 − max(f, 0))` - `k` = up / down by the sign of the
  eye's height (AD-048 §3.2), `f` the lid's slider fraction: at `f = 1` no follow channel at all, so the closed pose is
  bit-exact („blink wins“). Composed under the slider: `L_shown = L_slider ∘ L_follow ∘ L_user`.
- **Mirror** (§6, `mirror_closed`): `C' = R_rᵀ·M·R_l·C·R_lᵀ·M·R_r`; when the right rest frame is the left one's mirror
  image with X flipped (`R_r = M·R_l·F` within `FRAME_TOLERANCE`) the result is `F·C·F` - four sign flips, bit-exact,
  so mirroring twice gives `C` back exactly.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Optional

from core import BoneId
from core.rig import LID_ROTATION_TOLERANCE, NO_FOLLOW, Bone, LidControl, Rig, rest_frame

from .bone_mirror import MirrorPlane, split_side
from .skinning import BonePose

Vec3 = tuple[float, float, float]
Mat3 = tuple[Vec3, Vec3, Vec3]

#: §4.1: a slider's range in whole percent (`PROVISIONAL`; −100 opens by the full closing angle).
MIN_PERCENT = -100
MAX_PERCENT = 100
#: The per-eye slider kinds, in the order `LidValues` stores them.
KINDS = ("blink", "upper", "lower")
#: The scene-wide `Blinzeln` slot.
BLINK = (None, "blink")
#: §4.5: the largest closing angle a capture takes (degrees, `PROVISIONAL`).
MAX_CAPTURE_DEGREES = 179.0
#: §3.4: a lid bone's head must lie within this fraction of the eye bone's length of the eye bone's head
#: (`PROVISIONAL`; the bone tool's snap places it exactly).
HEAD_TOLERANCE = 1e-6
#: §6: the right rest frame counts as the left one's mirror image (`F·C·F` applies) within this per entry.
FRAME_TOLERANCE = 1e-9

_I3: Mat3 = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
_ZERO: Vec3 = (0.0, 0.0, 0.0)

Slot = tuple  # BLINK or (BoneId, kind)
#: AD-048 §9.2: the two lids of a control, as `LidControl` names them
SIDES = ("upper", "lower")

# -- texts (German, `PROVISIONAL`) -------------------------------------------------------------------------------------

TEXT_SLIDERS_NOT_ZERO = "Lid-Regler dieses Auges erst auf 0"
TEXT_ROTATE_ONLY = "ein Lid schließt durch Drehen"
TEXT_HEAD_OFF = "ein Lidknochen dreht um die Augenmitte: Kopf auf den Kopf des Augenknochens setzen"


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


def _near(a: Mat3, b: Mat3, tolerance: float) -> bool:
    return all(abs(a[i][j] - b[i][j]) <= tolerance for i in range(3) for j in range(3))


def is_near_identity(m: Mat3) -> bool:
    """Every entry within the Core's tolerance of the identity's (`core.rig`: such a rotation is not a closed lid)."""
    return _near(m, _I3, LID_ROTATION_TOLERANCE)


# -- axis and angle, Rodrigues -----------------------------------------------------------------------------------------


def axis_angle(m: Mat3) -> tuple[Vec3, float]:
    """The unit axis and the angle in `[0, π]` (radians) of a rotation (rows, `R·x`). The angle from `atan2` of the
    skew and the trace parts; the axis from the skew part, or - near a half turn, where that part vanishes - from the
    symmetric part `(R + Rᵀ)/2 − cos θ·I = (1 − cos θ)·a·aᵀ`, its sign from the skew part."""
    sx = m[2][1] - m[1][2]
    sy = m[0][2] - m[2][0]
    sz = m[1][0] - m[0][1]
    s2 = math.sqrt(sx * sx + sy * sy + sz * sz)  # 2 sin θ
    c = (m[0][0] + m[1][1] + m[2][2] - 1.0) / 2.0
    angle = math.atan2(s2 / 2.0, c)
    if angle == 0.0:
        return (1.0, 0.0, 0.0), 0.0
    if c >= 0.0:
        return (sx / s2, sy / s2, sz / s2), angle
    one_c = 1.0 - c
    diag = [(m[i][i] - c) / one_c for i in range(3)]
    k = max(range(3), key=lambda i: diag[i])
    col = [((m[i][k] + m[k][i]) / 2.0 - (c if i == k else 0.0)) / one_c for i in range(3)]
    n = math.sqrt(sum(v * v for v in col))
    axis = [v / n for v in col]
    if axis[0] * sx + axis[1] * sy + axis[2] * sz < 0.0:
        axis = [-v for v in axis]
    return (axis[0], axis[1], axis[2]), angle


def rodrigues(axis: Vec3, angle: float) -> Mat3:
    """`R(a, angle) = cos·I + sin·[a]× + (1 − cos)·a·aᵀ` (rows; right-hand rule)."""
    x, y, z = axis
    c, s = math.cos(angle), math.sin(angle)
    t = 1.0 - c
    return (
        (c + t * x * x, t * x * y - s * z, t * x * z + s * y),
        (t * x * y + s * z, c + t * y * y, t * y * z - s * x),
        (t * x * z - s * y, t * y * z + s * x, c + t * z * z),
    )


def angle_degrees(m: Mat3) -> float:
    return math.degrees(axis_angle(m)[1])


_AXIS_CACHE: dict = {}


def _cached_axis_angle(closed: Mat3) -> tuple[Vec3, float]:
    """`axis_angle` once per closed rotation (§4.2: read once, cached per `C`; a matrix is a hashable tuple)."""
    hit = _AXIS_CACHE.get(closed)
    if hit is None:
        if len(_AXIS_CACHE) > 256:
            _AXIS_CACHE.clear()
        hit = _AXIS_CACHE[closed] = axis_angle(closed)
    return hit


def lid_rotation(closed: Mat3, f: float) -> Optional[Mat3]:
    """§4.2: the slider's rotation of a lid at fraction `f`: None at 0, `closed` itself at 1, else Rodrigues."""
    if f == 0.0:
        return None
    if f == 1.0:
        return closed
    axis, angle = _cached_axis_angle(closed)
    return rodrigues(axis, f * angle)


# -- values ------------------------------------------------------------------------------------------------------------


def clamp_percent(value: int) -> int:
    return max(MIN_PERCENT, min(MAX_PERCENT, int(value)))


def check_slot(slot) -> Slot:
    """`BLINK` or `(BoneId, kind)`, else `ValueError`."""
    if not isinstance(slot, tuple) or len(slot) != 2:
        raise ValueError(f"Lid-Regler: unbekannter Regler {slot!r}")
    eye, kind = slot
    if eye is None:
        if kind != "blink":
            raise ValueError(f"Lid-Regler: unbekannter Regler {slot!r}")
        return BLINK
    if isinstance(eye, bool) or not isinstance(eye, int) or kind not in KINDS:
        raise ValueError(f"Lid-Regler: unbekannter Regler {slot!r}")
    return (BoneId(int(eye)), kind)


@dataclass(frozen=True)
class LidValues:
    """The slider values (module docstring): `blink` the scene-wide one, `eyes` `(eye, blink, upper, lower)` rows in
    ascending eye order, only rows with a non-zero value. Immutable, so a History companion can hold one."""

    blink: int = 0
    eyes: tuple[tuple[BoneId, int, int, int], ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "blink", clamp_percent(self.blink))
        rows = []
        for eye, b, u, lo in self.eyes:
            row = (BoneId(int(eye)), clamp_percent(b), clamp_percent(u), clamp_percent(lo))
            if any(row[1:]):
                rows.append(row)
        rows.sort(key=lambda r: int(r[0]))
        if len({int(r[0]) for r in rows}) != len(rows):
            raise ValueError("LidValues: ein Auge zweimal")
        object.__setattr__(self, "eyes", tuple(rows))

    @property
    def is_zero(self) -> bool:
        return self.blink == 0 and not self.eyes

    def eye(self, eye: BoneId) -> tuple[int, int, int]:
        """`(blink, upper, lower)` of an eye bone (zeros when it has none)."""
        for row in self.eyes:
            if row[0] == eye:
                return row[1], row[2], row[3]
        return 0, 0, 0

    def get(self, slot: Slot) -> int:
        eye, kind = check_slot(slot)
        if eye is None:
            return self.blink
        return self.eye(eye)[KINDS.index(kind)]

    def with_value(self, slot: Slot, percent: int) -> "LidValues":
        eye, kind = check_slot(slot)
        percent = clamp_percent(percent)
        if eye is None:
            return replace(self, blink=percent)
        values = list(self.eye(eye))
        values[KINDS.index(kind)] = percent
        rows = [r for r in self.eyes if r[0] != eye] + [(eye, *values)]
        return LidValues(self.blink, tuple(rows))

    def only_eyes(self, eyes: Iterable[BoneId]) -> "LidValues":
        """These values without the rows of eye bones not in `eyes` (an eye whose control is gone)."""
        keep = set(eyes)
        return LidValues(self.blink, tuple(r for r in self.eyes if r[0] in keep))

    def sums(self, eye: BoneId) -> tuple[int, int]:
        """The integer sums of the upper and the lower lid of an eye, clamped to the range (§4.1)."""
        b, u, lo = self.eye(eye)
        return clamp_percent(self.blink + b + u), clamp_percent(self.blink + b + lo)

    def fractions(self, eye: BoneId) -> tuple[float, float]:
        """`(f_upper, f_lower)` of an eye (§4.1): the clamped sum divided once."""
        su, sl = self.sums(eye)
        return su / 100.0, sl / 100.0

    def to_dict(self) -> dict:
        """`{"blink": B, "eyes": [[eye, blink, upper, lower], ...]}` (§5.3)."""
        return {"blink": self.blink, "eyes": [[int(e), b, u, lo] for e, b, u, lo in self.eyes]}

    @classmethod
    def from_dict(cls, raw) -> "LidValues":
        """The saved form, strictly: a malformed entry raises (the view section is then skipped); values clamped."""
        if not isinstance(raw, dict):
            raise ValueError(f"lids: kein Objekt: {raw!r}")
        blink = _int(raw.get("blink", 0))
        rows = []
        for entry in raw.get("eyes", []):
            if not isinstance(entry, list) or len(entry) != 4:
                raise ValueError(f"lids: Eintrag {entry!r}")
            rows.append(tuple(_int(v) for v in entry))
        return cls(blink, tuple(rows))  # type: ignore[arg-type]


def _int(value) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"not an int: {value!r}")
    return value


ZERO = LidValues()


# -- channels and the shown pose ---------------------------------------------------------------------------------------


def lid_channels(rig: Optional[Rig], values: LidValues) -> dict:
    """§4.2: `{lid BoneId: slider rotation}` of every lid bone whose control resolves to a non-zero fraction and has a
    closed rotation. Empty = the lids add nothing (§5.1: not posed by the lids)."""
    out: dict = {}
    if rig is None or values.is_zero:
        return out
    for control in rig.lid_controls:
        f_upper, f_lower = values.fractions(control.eye)
        for bone, closed, f in ((control.upper, control.upper_closed, f_upper),
                                (control.lower, control.lower_closed, f_lower)):
            if bone is None or closed is None:
                continue
            rotation = lid_rotation(closed, f)
            if rotation is not None:
                out[bone] = rotation
    return out


def compose(slider: Mat3, user: Optional[BonePose]) -> BonePose:
    """L3 "add" (§4.4): `L_slider ∘ L_user` - `x -> S·(s·R·x + t) = s·(S·R)·x + S·t`. Without a user channel the
    slider's rotation as it is (so `f = 1` shows the stored matrix exactly)."""
    if user is None or user.is_identity:
        return BonePose(rotation=slider)
    return BonePose(rotation=_matmul(slider, user.rotation), translation=_apply(slider, user.translation),
                    scale=user.scale)


def shown_pose(pose: Mapping, channels: Mapping) -> Mapping:
    """The pose with the lid channels composed onto the lid bones (§4.4's last step); `pose` itself is not written
    and comes back as it is when there are no channels."""
    if not channels:
        return pose
    shown = dict(pose)
    for bone, slider in channels.items():
        shown[bone] = compose(slider, pose.get(bone))
    return shown


# -- AD-048 part B: the lids follow the gaze up / down (§9.2) --------------------------------------------------------


def follow_angle(follow: tuple[float, float], height_degrees: float, f: float) -> float:
    """§9.2: the follow turn of a lid in radians - `k·height` with `k = up` for a look up, `down` for a look down,
    scaled by `1 − max(f, 0)` (`f` the lid's slider fraction): exactly 0.0 at `f = 1` („blink wins“), the full turn for a
    wider-open lid (`f < 0`)."""
    up, down = follow
    k = up if height_degrees > 0.0 else down if height_degrees < 0.0 else 0.0
    return math.radians(k * height_degrees) * (1.0 - max(f, 0.0))


def _unit(v: Vec3) -> Vec3:
    n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    return (v[0] / n, v[1] / n, v[2] / n)


def follow_channels(rig: Optional[Rig], controls: Iterable[LidControl], values: LidValues, heights: Mapping,
                    axes: Mapping) -> dict:
    """§9.2: `{lid BoneId: follow rotation}` of every lid with a non-zero follow whose eye bone has a height
    (`heights`: eye BoneId -> degrees, the gaze's per-eye height, AD-048 §3.2 - only while the gaze drives that bone) and
    an axis (`axes`: eye BoneId -> the world rest axis `f × u` of the linked eye; a positive turn lifts it). The rotation
    is about that axis expressed in the lid bone's rest frame (`R_bᵀ·a`), a pure rotation about the lid bone's head as
    `lid_rotation`. Empty = no lid follows now (follow 0 is the shown pose of before, bit-exact)."""
    out: dict = {}
    if rig is None or not heights:
        return out
    for control in controls:
        height = heights.get(control.eye)
        axis = axes.get(control.eye)
        if height is None or axis is None:
            continue
        f_upper, f_lower = values.fractions(control.eye)
        for bone, follow, f in ((control.upper, control.upper_follow, f_upper),
                                (control.lower, control.lower_follow, f_lower)):
            if bone is None or follow == NO_FOLLOW:
                continue
            angle = follow_angle(follow, height, f)
            if angle == 0.0:
                continue
            frame, _ = rest_frame(rig.bone(bone))
            out[bone] = rodrigues(_unit(_apply(_transpose(frame), axis)), angle)
    return out


def follow_turn(rig: Rig, lid: BoneId, channel: Mat3, parent_skin) -> tuple:
    """AD-048 §11 (E9): the world turn `(M, d)` (`x -> M·x + d`) a lid's follow channel makes - its rest-frame rotation
    about the lid bone's head, carried by the lid bone's parent (`parent_skin` its world skin transform, None = rest):
    `P ∘ B ∘ F ∘ B⁻¹ ∘ P⁻¹`. The eye shading's lid frame is turned by it (only its rotation reaches the eye pass)."""
    frame, head = rest_frame(rig.bone(lid))
    world = _matmul(_matmul(frame, channel), _transpose(frame))
    centre = head
    if parent_skin is not None:
        m, d = parent_skin
        sigma = math.sqrt(m[0][0] * m[0][0] + m[1][0] * m[1][0] + m[2][0] * m[2][0])
        q = tuple(tuple(m[i][j] / sigma for j in range(3)) for i in range(3))
        world = _matmul(_matmul(q, world), _transpose(q))  # type: ignore[arg-type]
        mh = _apply(m, head)
        centre = (mh[0] + d[0], mh[1] + d[1], mh[2] + d[2])
    mc = _apply(world, centre)
    return world, (centre[0] - mc[0], centre[1] - mc[1], centre[2] - mc[2])


def with_follow(control: LidControl, side: str, follow: tuple[float, float]) -> LidControl:
    """The control with `side`'s („upper“ / „lower“) follow `(up, down)` replaced; raises what `LidControl` refuses."""
    if side not in SIDES:
        raise ValueError(f"Lid-Folge: unbekannte Seite {side!r}")
    pair = (float(follow[0]), float(follow[1]))
    return replace(control, **{f"{side}_follow": pair})


def follow_of(control: LidControl, side: str) -> tuple[float, float]:
    if side not in SIDES:
        raise ValueError(f"Lid-Folge: unbekannte Seite {side!r}")
    return control.upper_follow if side == "upper" else control.lower_follow


def previewed(controls: tuple, preview) -> tuple:
    """`controls` with a panel preview `(eye, side, (up, down))` applied (None = as they are; a preview of an eye
    without a control, or one the Core refuses, changes nothing)."""
    if preview is None:
        return controls
    eye, side, follow = preview
    out = []
    for control in controls:
        if control.eye == eye:
            try:
                control = with_follow(control, side, follow)
            except (ValueError, TypeError):
                pass
        out.append(control)
    return tuple(out)


# -- assignment and capture --------------------------------------------------------------------------------------------


def head_at_eye(rig: Rig, eye: BoneId, lid: BoneId) -> bool:
    """§3.4: the lid bone's head lies at the eye bone's head (within `HEAD_TOLERANCE` of its length)."""
    e, b = rig.bone(eye), rig.bone(lid)
    return math.dist(e.head, b.head) <= HEAD_TOLERANCE * e.length


def assigned(rig: Rig, eye: BoneId, upper: Optional[BoneId], lower: Optional[BoneId]) -> LidControl:
    """The control `eye` gets for these lid bones: a closed rotation and a follow (AD-048 §19.5 R4) stay where the same
    bone keeps the same side, otherwise they are dropped. Raises `ValueError` / `KeyError` for what the Core refuses
    (the caller shows the text)."""
    old = rig.lid_control(eye)
    keep_upper = old is not None and old.upper == upper and upper is not None
    keep_lower = old is not None and old.lower == lower and lower is not None
    return LidControl(eye, upper, lower,
                      old.upper_closed if keep_upper else None,
                      old.lower_closed if keep_lower else None,
                      old.upper_follow if keep_upper else NO_FOLLOW,
                      old.lower_follow if keep_lower else NO_FOLLOW)


@dataclass(frozen=True)
class CapturePlan:
    """§4.5: what a capture takes. `refusal` set = nothing happens. `control` = the control with its new closed
    rotations; `captured` = the lid bones whose user channel becomes the closed rotation (they go to rest); `at_rest`
    = assigned lid bones at rest (they keep no closed rotation)."""

    refusal: Optional[str] = None
    control: Optional[LidControl] = None
    captured: tuple[BoneId, ...] = ()
    at_rest: tuple[BoneId, ...] = ()


def plan_capture(rig: Optional[Rig], eye: BoneId, pose: Mapping, values: LidValues) -> CapturePlan:
    """§4.5 „Geschlossen übernehmen“ as a plan (pure). Needs the eye's control with a lid bone, the eye's three
    sliders and the scene-wide one at 0 (each, not only their sum: `Blinzeln <Seite>` = 100 must give `f = 1`
    afterwards), each assigned lid bone's user channel a pure rotation of at most `MAX_CAPTURE_DEGREES`, and at least
    one lid turned."""
    control = None if rig is None else rig.lid_control(eye)
    if control is None:
        return CapturePlan("kein Lid für dieses Auge eingerichtet")
    lids = control.lid_ids()
    if not lids:
        return CapturePlan("kein Lidknochen eingerichtet (Ober- oder Unterlid wählen)")
    if values.blink != 0 or any(values.eye(eye)):
        return CapturePlan(TEXT_SLIDERS_NOT_ZERO)
    closed: dict = {}
    captured, at_rest = [], []
    for bone in lids:
        channel = pose.get(bone)
        if channel is None or channel.is_identity:
            at_rest.append(bone)
            continue
        if channel.translation != _ZERO or channel.scale != 1.0:
            return CapturePlan(f"{rig.bone(bone).name!r}: {TEXT_ROTATE_ONLY}")
        if is_near_identity(channel.rotation):
            at_rest.append(bone)  # a turn the Core would read as the identity: that lid does not move
            continue
        if angle_degrees(channel.rotation) > MAX_CAPTURE_DEGREES:
            return CapturePlan(f"{rig.bone(bone).name!r}: ein Lid dreht höchstens {MAX_CAPTURE_DEGREES:g}°")
        closed[bone] = channel.rotation
        captured.append(bone)
    if not captured:
        return CapturePlan("die Lider sind in Ruhe – erst im Pose-Modus schließen (E), dann übernehmen")
    new = replace(control,
                  upper_closed=closed.get(control.upper) if control.upper is not None else None,
                  lower_closed=closed.get(control.lower) if control.lower is not None else None)
    return CapturePlan(None, new, tuple(captured), tuple(at_rest))


# -- mirror ------------------------------------------------------------------------------------------------------------

_F: Mat3 = ((-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def flip_x(c: Mat3) -> Mat3:
    """`F·C·F` with `F = diag(−1, 1, 1)`: the four entries that mix X with Y / Z change sign - exact."""
    return ((c[0][0], -c[0][1], -c[0][2]), (-c[1][0], c[1][1], c[1][2]), (-c[2][0], c[2][1], c[2][2]))


def reflection(plane: MirrorPlane) -> Mat3:
    """`M = I − 2·n·nᵀ` of the plane's unit normal."""
    n = plane.normal
    return tuple(  # type: ignore[return-value]
        tuple((1.0 if i == j else 0.0) - 2.0 * n[i] * n[j] for j in range(3)) for i in range(3)
    )


def mirror_closed(closed: Mat3, left: Bone, right: Bone, plane: MirrorPlane) -> Mat3:
    """§6: the closed rotation of `left` mirrored into `right`'s rest frame: `F·C·F` when `right`'s frame is the mirror
    image of `left`'s with X flipped (within `FRAME_TOLERANCE`), else `R_rᵀ·M·R_l·C·R_lᵀ·M·R_r`."""
    r_l, _ = rest_frame(left)
    r_r, _ = rest_frame(right)
    m = reflection(plane)
    if _near(r_r, _matmul(_matmul(m, r_l), _F), FRAME_TOLERANCE):
        return flip_x(closed)
    world = _matmul(_matmul(r_l, closed), _transpose(r_l))
    mirrored = _matmul(_matmul(m, world), m)
    return _matmul(_matmul(_transpose(r_r), mirrored), r_r)


def mirrored_control(rig: Rig, control: LidControl, partners: Mapping, plane: MirrorPlane) -> LidControl:
    """The partner control (§6): every bone replaced by its partner (`partners`: bone -> partner), each closed rotation
    mirrored, the follow values copied unchanged (AD-048 §4.3: scalars per lid). Raises what `LidControl` refuses."""
    def side(bone, closed):
        if bone is None:
            return None, None
        partner = partners[bone]
        if closed is None:
            return partner, None
        return partner, mirror_closed(closed, rig.bone(bone), rig.bone(partner), plane)

    upper, upper_closed = side(control.upper, control.upper_closed)
    lower, lower_closed = side(control.lower, control.lower_closed)
    return LidControl(partners[control.eye], upper, lower, upper_closed, lower_closed, control.upper_follow,
                      control.lower_follow)


# -- what the panel reads ----------------------------------------------------------------------------------------------


def side_label(rig: Rig, eye: BoneId) -> str:
    """§4.1: `L` / `R` from the eye bone's AD-041 side token; the bone's name without one."""
    name = rig.bone(eye).name
    split = split_side(name)
    return name if split is None else ("L", "R")[split.side]


def name_side_sign(rig: Rig, eye: BoneId) -> float:
    """AD-048 §4.2 (addendum 2026-12-17): the temporal sign the eye bone's AD-041 side token gives - -1 for the left token
    (`_Links` / `_L` / `_Left`: the viewer's left, seen from the front, so the temple is the eye's own left), +1 for the
    right one, 0 without a token."""
    split = split_side(rig.bone(eye).name)
    return 0.0 if split is None else (-1.0, 1.0)[split.side]


@dataclass(frozen=True)
class LidSide:
    """One lid of a control for the panel: its bone, the captured closing angle (None = not captured), the fraction
    now, whether its user channel is not the identity (review condition B: „Handdrehung aktiv“) and whether its head is
    off the eye bone's head (§3.4: named, not refused, after a rest edit)."""

    bone: BoneId
    name: str
    closed_degrees: Optional[float]
    fraction: float
    manual: bool
    head_off: bool
    #: AD-048 §9.2: how far this lid follows the gaze `(up, down)` (with the panel's preview)
    follow: tuple[float, float] = NO_FOLLOW


@dataclass(frozen=True)
class EyeLids:
    """One control for the panel: the eye bone, its side label, its three slider values and its lids."""

    eye: BoneId
    eye_name: str
    side: str
    blink: int
    upper_value: int
    lower_value: int
    upper: Optional[LidSide]
    lower: Optional[LidSide]

    @property
    def manual(self) -> tuple[BoneId, ...]:
        """The lid bones with a non-identity user channel (condition B)."""
        return tuple(s.bone for s in (self.upper, self.lower) if s is not None and s.manual)


@dataclass(frozen=True)
class LidState:
    """`Application.lid_state()`: the scene-wide `Blinzeln`, one `EyeLids` per control (eye order), and whether the
    lids pose the rig now (§5.1)."""

    blink: int
    eyes: tuple[EyeLids, ...]
    posed: bool

    @property
    def manual(self) -> tuple[BoneId, ...]:
        return tuple(b for e in self.eyes for b in e.manual)


def lid_state(rig: Optional[Rig], values: LidValues, pose: Mapping, controls: Optional[tuple] = None) -> LidState:
    """`controls`: the rig's lid controls as shown (a follow preview applied); None = the rig's."""
    if rig is None:
        return LidState(values.blink, (), False)
    eyes = []
    for control in rig.lid_controls if controls is None else controls:
        f_upper, f_lower = values.fractions(control.eye)

        def lid(bone, closed, f, follow):
            if bone is None:
                return None
            channel = pose.get(bone)
            return LidSide(bone, rig.bone(bone).name, None if closed is None else angle_degrees(closed), f,
                           channel is not None and not channel.is_identity, not head_at_eye(rig, control.eye, bone),
                           follow)

        b, u, lo = values.eye(control.eye)
        eyes.append(EyeLids(control.eye, rig.bone(control.eye).name, side_label(rig, control.eye), b, u, lo,
                            lid(control.upper, control.upper_closed, f_upper, control.upper_follow),
                            lid(control.lower, control.lower_closed, f_lower, control.lower_follow)))
    return LidState(values.blink, tuple(eyes), bool(lid_channels(rig, values)))


__all__ = [
    "BLINK", "KINDS", "MAX_PERCENT", "MIN_PERCENT", "SIDES", "ZERO", "CapturePlan", "EyeLids", "LidSide", "LidState",
    "LidValues", "angle_degrees", "assigned", "axis_angle", "check_slot", "compose", "flip_x", "follow_angle",
    "follow_channels", "follow_of", "follow_turn", "head_at_eye", "lid_channels", "lid_rotation", "lid_state",
    "mirror_closed", "mirrored_control", "plan_capture", "previewed", "reflection", "rodrigues", "shown_pose",
    "side_label", "with_follow",
]
