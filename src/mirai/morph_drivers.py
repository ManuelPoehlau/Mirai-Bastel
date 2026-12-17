"""A morph target follows a lid or the jaw (AD-045 §4, slice 3): the app part, pure and headless. Names and texts
`PROVISIONAL`.

The link is document data in the Core (`core.MorphDriver` on the target's `PointLayerInfo.driver`, slice 2); this
module gives it its meaning:

- **Source value** (§4.1, `source_fraction`): the jaw „Öffnen“ fraction of the `JawControl` on the driver's bone
  (`f ∈ [0, 1]`), or the upper / lower lid fraction of the `LidControl` on the driver's eye bone (`f ∈ [−1, 1]`, the
  clamped slider sums of AD-043 §4.1). Read from the **slider values**, not from the posed bones: the user's hand-posed
  channel on a jaw or lid bone does not drive a corrective (`PROVISIONAL`; the sliders are what the AD names).
- **Rule** (§4.2, `driven_weight`): `w = round(100 · clamp((f − a) / (b − a), 0, 1))` in whole percent; K5 stores
  `a = 0`, `b = 1`, so the weight is the source's percent, and a lid opened wider (negative) drives 0 %.
- **Dead source** (§4.3): the rig lacks the bone, the control is gone, or the lid side has no bone - the target is
  driven to 0 % and the panel names what is missing (`dead_reason`).
- **Gaze kinds** (AD-048 §3-§5, slice 2): the source is the angle the gaze gives **this** eye (`GazeAngles`, computed
  where the gaze drives the eye bones, `ObjectController._gaze_pose`): `gaze_temporal` / `gaze_nasal` = the side angle
  toward the temple / the nose over 45°, `gaze_up` / `gaze_down` = the height over 35° (the kinds' fixed meaning, not
  the pad's `PAD_DEGREES`), each clamped to 1. While the gaze drives no bone every angle is 0. Dead: no drawn eye follows
  the bone („kein Auge am Knochen“), or Schläfe / Nase of an eye with no known side (`GazeAngles.sides`: the geometry with
  two or more gaze eyes, else the eye bone's side token; „Seite unbekannt“).
- **Rest toggle** (§4.4): `6` sets the lid and jaw values to zero and parks a posing gaze (AD-048 E6), so every driven
  weight is 0 % by the rule - nothing extra here.

The driven weights are a derived overlay in `MorphSurfaceProvider.driven` (view state, never saved: the source values
and the link are); a driven target's own (manual) weight stays stored underneath and comes back when it is unlinked.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from core import GAZE_DRIVER_KINDS, BoneId, MorphDriver
from core.rig import Rig

from . import jaw_controls, lid_controls
from .morph_targets import morph_target_ids

JAW_OPEN = "jaw_open"
LID_UPPER = "lid_upper"
LID_LOWER = "lid_lower"
LID_KINDS = (LID_UPPER, LID_LOWER)

_LID_WORDS = {LID_UPPER: "Oberlid", LID_LOWER: "Unterlid"}
#: AD-048 §4.1 labels (German, PROVISIONAL), followed by the eye's side label.
GAZE_TEMPORAL, GAZE_NASAL, GAZE_UP, GAZE_DOWN = GAZE_DRIVER_KINDS
_GAZE_WORDS = {GAZE_TEMPORAL: "Blick Schläfe", GAZE_NASAL: "Blick Nase", GAZE_UP: "Blick hoch",
               GAZE_DOWN: "Blick runter"}
#: AD-048 §5 (E3): the angle that is 100 % - side 45°, up / down 35°. Part of the kinds' meaning (CORE_V1_FREEZE §7.1):
#: a change would be new kinds, so they do not follow the pad's `eye_gaze.PAD_DEGREES`.
GAZE_SIDE_FULL = 45.0
GAZE_HEIGHT_FULL = 35.0
_SIDE_KINDS = (GAZE_TEMPORAL, GAZE_NASAL)
TEXT_NO_EYE = "kein Auge am Knochen"
TEXT_NO_SIDE = "Seite unbekannt (Knochenname mit _Links / _Rechts)"


@dataclass(frozen=True)
class GazeAngles:
    """AD-048 §3.2: the gaze as a source - the eye bones a drawn eye follows (`bones`), the temporal sign (±1) of those
    whose side is known (`sides`, §4.2: the geometry with two or more gaze eyes, else the bone name's side token; absent =
    unknown, Schläfe / Nase dead), and per driven eye bone `(side°, height°)` of the turn the gaze gives it now (side +
    = temple, height + = up; absent = the gaze does not drive that bone: 0). `conflicts`: the bones whose name
    contradicts the geometry of two or more eyes (the geometry wins; the eye panel warns)."""

    bones: frozenset = frozenset()
    sides: dict = field(default_factory=dict)
    angles: dict = field(default_factory=dict)
    conflicts: frozenset = frozenset()

    def of(self, bone) -> tuple[float, float]:
        return self.angles.get(bone, (0.0, 0.0))


NO_GAZE = GazeAngles()


@dataclass(frozen=True)
class DriverInputs:
    """What a driven weight is computed from: the rig, the slider values and the gaze's per-eye angles (all
    immutable values)."""

    rig: Optional[Rig]
    lids: lid_controls.LidValues = lid_controls.ZERO
    jaw: jaw_controls.JawValues = jaw_controls.ZERO
    gaze: GazeAngles = NO_GAZE


@dataclass(frozen=True)
class Driven:
    """One driven target now: its weight (whole percent) and why its source is dead (None = live)."""

    weight: int
    dead: Optional[str] = None


def dead_reason(driver: MorphDriver, rig: Optional[Rig], gaze: GazeAngles = NO_GAZE) -> Optional[str]:
    """§4.3: why the source is dead (German, for the panel), None = live."""
    if rig is None or not rig.has_bone(driver.bone):
        return "Knochen fehlt"
    if driver.kind == JAW_OPEN:
        return None if rig.jaw_control(driver.bone) is not None else "Kiefer nicht eingerichtet"
    if driver.kind in GAZE_DRIVER_KINDS:
        if driver.bone not in gaze.bones:
            return TEXT_NO_EYE
        if driver.kind in _SIDE_KINDS and driver.bone not in gaze.sides:
            return TEXT_NO_SIDE
        return None
    control = rig.lid_control(driver.bone)
    if control is None:
        return "Lider nicht eingerichtet"
    side = control.upper if driver.kind == LID_UPPER else control.lower
    if side is None or not rig.has_bone(side):
        return f"{_LID_WORDS[driver.kind]} fehlt"
    return None


def source_fraction(driver: MorphDriver, inputs: DriverInputs) -> Optional[float]:
    """§4.1: the source's value now, None = a dead source."""
    if dead_reason(driver, inputs.rig, inputs.gaze) is not None:
        return None
    if driver.kind == JAW_OPEN:
        return inputs.jaw.fraction(driver.bone)
    if driver.kind in GAZE_DRIVER_KINDS:
        return min(gaze_degrees(driver, inputs.gaze) / gaze_full_scale(driver.kind), 1.0)
    upper, lower = inputs.lids.fractions(driver.bone)
    return upper if driver.kind == LID_UPPER else lower


def gaze_full_scale(kind: str) -> float:
    """AD-048 §5: the angle in degrees at which a gaze kind is 100 %."""
    return GAZE_SIDE_FULL if kind in _SIDE_KINDS else GAZE_HEIGHT_FULL


def gaze_degrees(driver: MorphDriver, gaze: GazeAngles) -> float:
    """AD-048 §4.1: the angle a gaze kind reads now, `>= 0` (its direction only; 0 while the gaze drives no bone)."""
    side, height = gaze.of(driver.bone)
    value = {GAZE_TEMPORAL: side, GAZE_NASAL: -side, GAZE_UP: height, GAZE_DOWN: -height}[driver.kind]
    return max(value, 0.0)


def gaze_angle_text(driver: MorphDriver, gaze: GazeAngles) -> str:
    """AD-048 §13: the angle a gaze kind reads now against its full scale, „38,5° von 45°“ (German decimal comma)."""
    degrees = f"{gaze_degrees(driver, gaze):.1f}".replace(".", ",")
    return f"{degrees}° von {gaze_full_scale(driver.kind):g}°"


def driven_weight(driver: MorphDriver, f: Optional[float]) -> int:
    """§4.2: the weight in whole percent for the source value `f` (0 for a dead source)."""
    if f is None:
        return 0
    t = min(max((f - driver.a) / (driver.b - driver.a), 0.0), 1.0)
    return int(round(100.0 * t))


def driven_targets(mesh, inputs: DriverInputs) -> dict:
    """`{LayerId: Driven}` of every target of `mesh` that follows a source (empty = none)."""
    out = {}
    for lid in morph_target_ids(mesh):
        driver = mesh.point_layer_info(lid).driver
        if driver is None:
            continue
        reason = dead_reason(driver, inputs.rig, inputs.gaze)
        out[lid] = Driven(driven_weight(driver, None if reason else source_fraction(driver, inputs)), reason)
    return out


def source_label(driver: MorphDriver, rig: Optional[Rig]) -> str:
    """The source in a few words (German): „Kiefer Öffnen“, „Oberlid L“; with the bone's name where the short form
    is not unique or the bone is gone."""
    if driver.kind == JAW_OPEN:
        if rig is None or not rig.has_bone(driver.bone):
            return f"Kiefer Öffnen (Knochen {int(driver.bone)})"
        if len(rig.jaw_controls) > 1:
            return f"Kiefer Öffnen ({rig.bone(driver.bone).name})"
        return "Kiefer Öffnen"
    word = _GAZE_WORDS[driver.kind] if driver.kind in GAZE_DRIVER_KINDS else _LID_WORDS[driver.kind]
    if rig is None or not rig.has_bone(driver.bone):
        return f"{word} (Knochen {int(driver.bone)})"
    return f"{word} {lid_controls.side_label(rig, driver.bone)}"


def source_options(rig: Optional[Rig], gaze: GazeAngles = NO_GAZE) -> list:
    """§6: the sources a target can follow now - `[(label, MorphDriver)]`: every jaw control, then per lid control
    the upper and the lower lid that have a bone, then per eye bone a drawn eye follows its gaze kinds (AD-048 §13:
    Schläfe / Nase only of an eye with a known side, hoch / runter always) (the „Folgt:“ combo; „—“ is the caller's)."""
    out: list = []
    if rig is None:
        return out
    for control in rig.jaw_controls:
        if rig.has_bone(control.bone):
            driver = MorphDriver(JAW_OPEN, BoneId(int(control.bone)))
            out.append((source_label(driver, rig), driver))
    for control in rig.lid_controls:
        if not rig.has_bone(control.eye):
            continue
        for kind, side in ((LID_UPPER, control.upper), (LID_LOWER, control.lower)):
            if side is not None and rig.has_bone(side):
                driver = MorphDriver(kind, BoneId(int(control.eye)))
                out.append((source_label(driver, rig), driver))
    for bone in sorted(gaze.bones, key=lambda b: (lid_controls.side_label(rig, b) if rig.has_bone(b) else "", int(b))):
        if not rig.has_bone(bone):
            continue
        for kind in GAZE_DRIVER_KINDS:
            if kind in _SIDE_KINDS and bone not in gaze.sides:
                continue
            driver = MorphDriver(kind, BoneId(int(bone)))
            out.append((source_label(driver, rig), driver))
    return out


def same_source(a: Optional[MorphDriver], b: Optional[MorphDriver]) -> bool:
    """Two links name the same source (kind and bone; `a` / `b` aside)."""
    if a is None or b is None:
        return a is b
    return a.kind == b.kind and a.bone == b.bone
