"""The expression vocabulary `arkit-33/1` (AD-053 §5.1): the 33 ARKit names the solve uses, the 16-name core set, the
22 movements of the range-of-motion take (11 left/right pairs, 11 unsided) and the regions each movement may move.

Names are ARKit's, **subject-relative** (``...Left`` = the performer's own left = +x of MediaPipe's canonical face, the
region table's ``_L``). The 18 ARKit names that go to existing controls (``eyeBlink*``, ``eyeLook*``, ``jaw*``,
``eyeSquint*``, ``eyeWide*``) are not here. Labels, region families and the core set are `PROVISIONAL`.
"""

from __future__ import annotations

from dataclasses import dataclass

VOCABULARY_ID = "arkit-33/1"


@dataclass(frozen=True)
class Movement:
    """One row of the ROM take: an unsided expression, or a left/right pair performed once (split by default)."""

    key: str  # the pair's stem (``mouthSmile``) or the unsided name
    label: str  # German, as Manu performs it (the AD-053 §14.1 list); Latin-1 only (the panel font)
    names: tuple[str, ...]  # (Left, Right) for a pair, (name,) unsided
    families: tuple[str, ...]  # region families (`face_retarget.regions.family`) the expression may move

    @property
    def paired(self) -> bool:
        return len(self.names) == 2


_BROW = ("brow", "forehead", "eye_surround", "lid_upper", "nose")
_MOUTH = ("lip_upper", "lip_lower", "mouth_corner", "chin", "cheek", "jaw", "nostril")
_LIPS = ("lip_upper", "lip_lower", "mouth_corner", "chin")


def _pair(stem: str, label: str, families) -> Movement:
    return Movement(stem, label, (stem + "Left", stem + "Right"), tuple(families))


def _one(name: str, label: str, families) -> Movement:
    return Movement(name, label, (name,), tuple(families))


#: in the order of the AD-053 §14.1 list (the order Manu performs them)
MOVEMENTS: tuple[Movement, ...] = (
    _pair("browDown", "Brauen runterziehen", _BROW),
    _one("browInnerUp", "Innere Brauen hoch", _BROW),
    _pair("browOuterUp", "Äußere Brauen hoch", _BROW),
    _one("cheekPuff", "Backen aufblasen", _MOUTH),
    _pair("cheekSquint", "Wangen hoch (Lächeln mit den Augen)", ("cheek", "eye_surround", "lid_lower", "nostril")),
    _one("mouthClose", "Lippen schließen bei offenem Kiefer", _LIPS),
    _pair("mouthDimple", "Grübchen", _MOUTH),
    _pair("mouthFrown", "Mundwinkel runter", _MOUTH),
    _one("mouthFunnel", "\"Uuu\" (Trichter)", _MOUTH),
    _one("mouthLeft", "Mund nach links", _MOUTH),
    _one("mouthRight", "Mund nach rechts", _MOUTH),
    _pair("mouthLowerDown", "Unterlippe runterziehen", _MOUTH),
    _pair("mouthPress", "Lippen pressen", _MOUTH),
    _one("mouthPucker", "Kussmund", _MOUTH),
    _one("mouthRollLower", "Unterlippe einrollen", _LIPS),
    _one("mouthRollUpper", "Oberlippe einrollen", _LIPS),
    _one("mouthShrugLower", "Unterlippe hochschieben", _LIPS),
    _one("mouthShrugUpper", "Oberlippe hochschieben", _LIPS),
    _pair("mouthSmile", "Lächeln", _MOUTH),
    _pair("mouthStretch", "Mund breit ziehen", _MOUTH),
    _pair("mouthUpperUp", "Oberlippe hochziehen", _MOUTH + ("nose",)),
    _pair("noseSneer", "Nase rümpfen", ("nose", "nostril", "cheek", "lip_upper", "eye_surround", "lid_lower", "brow")),
)

NAMES: tuple[str, ...] = tuple(sorted(n for m in MOVEMENTS for n in m.names))
INDEX = {name: i for i, name in enumerate(NAMES)}
MOVEMENT_OF = {name: m for m in MOVEMENTS for name in m.names}
BY_KEY = {m.key: m for m in MOVEMENTS}

#: AD-053 §5.1 core set (`PROVISIONAL`), for the slice-1 switch „16 / 33“
CORE_16: tuple[str, ...] = tuple(sorted((
    "browDownLeft", "browDownRight", "browInnerUp", "browOuterUpLeft", "browOuterUpRight", "cheekPuff",
    "mouthSmileLeft", "mouthSmileRight", "mouthFrownLeft", "mouthFrownRight", "mouthPucker", "mouthFunnel",
    "mouthStretchLeft", "mouthStretchRight", "noseSneerLeft", "noseSneerRight")))
SETS = {16: CORE_16, 33: NAMES}
CORE_MOVEMENTS = tuple(m for m in MOVEMENTS if all(n in CORE_16 for n in m.names))

assert len(NAMES) == 33 and len(set(NAMES)) == 33
assert len(CORE_16) == 16 and set(CORE_16) <= set(NAMES)
assert len(MOVEMENTS) == 22 and sum(m.paired for m in MOVEMENTS) == 11


def german(name: str) -> str:
    """The expression as Manu reads it: the movement's label without its bracket, plus the side („Lächeln links“)."""
    m = MOVEMENT_OF[name]
    label = m.label.split(" (")[0] if name != "mouthFunnel" else "Trichter (Uuu)"
    side = side_of(name)
    return label if side is None else f"{label} {'links' if side == 'L' else 'rechts'}"


def side_of(name: str) -> str | None:
    """"L" / "R" (subject-relative) for a paired name, None for an unsided one."""
    m = MOVEMENT_OF[name]
    if not m.paired:
        return None
    return "L" if name == m.names[0] else "R"
