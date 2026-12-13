"""The scene rig: bones with a rest frame in world space (AD-028 §3.1, CORE_V1_FREEZE §7.1 2026-11-02).

Data only, like `MirrorPair` / `ObjectMaterial`: the Core holds an immutable, validated value so the
history can keep a before / after value (a rig command) and the file can be validated; every
behaviour - the pose, the evaluation, the commands - lives in `src/mirai` (`mirai.skinning`). Names
`PROVISIONAL`.

- `Bone` (frozen): `id` (`BoneId`), `name` (non-empty, unique in the rig), `parent` (`BoneId` or None),
  `head` / `tail` (finite, `|tail - head| > 1e-9`), `roll` (radians, finite), `hidden` (outliner eye, 2026-11-07:
  not drawn / not picked; saved only when True, so a file without hidden bones is unchanged).
- `Rig` (frozen): `bones` in ascending `BoneId` order and `bone_id_counter`; validated on
  construction (ids below the counter and unique, parents exist, no cycle, names unique). Pure
  updates return a new value; a new bone takes the counter's id (never reused, AD-001).
- **Space:** rig space = world space (no rig transform yet; identity = today's behaviour).
- **Rest frame** (`rest_frame`, one deterministic rule, AD-028 §3.1): `y = unit(tail - head)`;
  `x0 = unit(X - (X·y)·y)` with `X` the world X axis, or the world Z axis when `|X·y| > 1 - 1e-6`;
  `x` = `x0` turned by `roll` about `y` (right-hand rule); `z = x × y`. `R = [x y z]` (columns),
  returned as rows like `ObjectTransform.rotation`; `h = head`.
- The bind pose is the bones' rest frames plus the bound meshes' rest shape (AD-028 §3.2): no bind
  matrix per object.
- `LidControl` (frozen, AD-043 §3.4, CORE_V1_FREEZE §7.1 2026-12-03): an eye bone's lid setup - the `upper` / `lower`
  lid bone (each optional) and its captured closed rotation (`upper_closed` / `lower_closed`, a 3x3 in the lid bone's
  rest frame, rows; only with its bone; orthonormal, det +1, not the identity, angle < 180°). `Rig.lid_controls`
  holds at most one per eye, ascending by `eye`; every bone it names exists, `eye` / `upper` / `lower` are distinct
  and a lid bone is in at most one control and never another control's eye. What a slider does with it lives in
  `src/mirai` (AD-043 §4). `without_bone` keeps the references valid: a control whose eye goes is dropped, a lid side
  whose bone goes is cleared (bone, closed rotation and follow), so a bone delete stays one rig value and Undo restores
  them. `upper_follow` / `lower_follow` (AD-048 §6 / §9.2, CORE_V1_FREEZE §7.1 2026-12-13): how far that lid follows the
  gaze up / down, a pair `(up, down)` of floats in [0, 1], default `(0.0, 0.0)` = no follow; non-zero only with its lid
  bone. What the follow does lives in `src/mirai` (AD-048 slice 3).
- `JawControl` (frozen, AD-044 §3.3, CORE_V1_FREEZE §7.1 2026-12-04): a jaw bone's setup - the `bone`, its captured
  open pose (`open_rotation`, a 3x3 in the bone's rest frame, rows, with the lid rule; `open_translation`, the slide
  in the same frame, non-zero only with a rotation) and the slide's response `curve` in [0, 1]. `Rig.jaw_controls`
  holds at most one per bone, ascending by `bone`; the bone exists and is never an eye or lid bone of a `LidControl`
  (lid and jaw channels never meet on one bone, AD-044 §4.4). `without_bone` drops the control of a deleted jaw bone.
  What the slider does with it lives in `src/mirai` (AD-044 §4).
- The closed lid rotation and the open jaw rotation share one validator (`_proper_turn`).
- Every pure update builds its result with `dataclasses.replace(self, ...)`, so a rig field it does not touch is
  carried structurally (AD-043 review condition A).
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, replace

from .ids import BoneId

Vec3 = tuple[float, float, float]
Mat3 = tuple[Vec3, Vec3, Vec3]

#: A bone shorter than this is degenerate (AD-028 §3.1).
MIN_BONE_LENGTH = 1e-9
#: |X·y| above this uses the world Z axis as the reference for the bone's X (AD-028 §3.1).
PARALLEL_LIMIT = 1.0 - 1e-6
#: Orthonormality tolerance of a captured rotation (closed lid, open jaw): the `ObjectTransform` check
#: (`core.scene.ROTATION_TOLERANCE`; not imported, `scene` imports this module). Also the identity test: every entry
#: within it of the identity's.
LID_ROTATION_TOLERANCE = 1e-9
#: A captured rotation needs `1 + trace > this` (trace = 1 + 2 cos θ): angle below 180° by about 3e-5 rad, so the
#: axis the slider turns about is unique (AD-043 §4.2, AD-044 §4.2). `PROVISIONAL`.
LID_HALF_TURN_TOLERANCE = 1e-9
#: The default of `JawControl.curve` (AD-044 §4.2: slope 0.5 at the start of the opening, 1.5 at the end).
#: `PROVISIONAL`.
JAW_CURVE_DEFAULT = 0.5


def _vec3(values: Iterable[float], what: str) -> Vec3:
    try:
        vec = tuple(float(v) for v in values)
    except (TypeError, ValueError):
        raise ValueError(f"{what} muss drei endliche Zahlen haben: {values!r}") from None
    if len(vec) != 3 or not all(math.isfinite(v) for v in vec):
        raise ValueError(f"{what} muss drei endliche Zahlen haben: {vec!r}")
    return vec  # type: ignore[return-value]


def _require_bone_id(value: object, what: str) -> BoneId:
    # IDs are ints: VertexId(0) == BoneId(0). A bone id is never derived from another id, hence the type.
    if not isinstance(value, BoneId):
        raise TypeError(f"{what}: erwartet eine BoneId, nicht {value!r}")
    if int(value) < 0:
        raise ValueError(f"{what}: BoneId negativ: {int(value)}")
    return value


@dataclass(frozen=True)
class Bone:
    id: BoneId
    name: str
    parent: BoneId | None
    head: Vec3
    tail: Vec3
    roll: float = 0.0
    hidden: bool = False

    def __post_init__(self) -> None:
        _require_bone_id(self.id, "Bone.id")
        if not isinstance(self.hidden, bool):
            raise TypeError(f"Bone.hidden ist ein bool: {self.hidden!r}")
        if self.parent is not None:
            _require_bone_id(self.parent, "Bone.parent")
            if self.parent == self.id:
                raise ValueError(f"Knochen {int(self.id)} ist sein eigener Elternknochen")
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("Ein Knochen braucht einen nicht leeren Namen")
        head = _vec3(self.head, "head")
        tail = _vec3(self.tail, "tail")
        if math.dist(head, tail) <= MIN_BONE_LENGTH:
            raise ValueError(f"Knochen {self.name!r} ist degeneriert (Kopf = Spitze)")
        if isinstance(self.roll, bool):
            raise TypeError("roll ist eine Zahl")
        roll = float(self.roll)
        if not math.isfinite(roll):
            raise ValueError(f"roll muss endlich sein: {self.roll!r}")
        object.__setattr__(self, "head", head)
        object.__setattr__(self, "tail", tail)
        object.__setattr__(self, "roll", roll)

    @property
    def length(self) -> float:
        return math.dist(self.head, self.tail)

    def to_dict(self) -> dict:
        raw = {
            "id": int(self.id),
            "name": self.name,
            "parent": None if self.parent is None else int(self.parent),
            "head": list(self.head),
            "tail": list(self.tail),
            "roll": self.roll,
        }
        if self.hidden:
            raw["hidden"] = True  # fehlt = sichtbar (wie `hidden` beim Objekt, Dateiversion 8)
        return raw

    @classmethod
    def from_dict(cls, raw: dict) -> "Bone":
        parent = raw["parent"]
        return cls(
            id=BoneId(_int(raw["id"], "id")),
            name=raw["name"],
            parent=None if parent is None else BoneId(_int(parent, "parent")),
            head=raw["head"],
            tail=raw["tail"],
            roll=raw["roll"],
            hidden=_flag(raw.get("hidden", False), "hidden"),
        )


def _flag(value: object, what: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{what} muss true oder false sein: {value!r}")
    return value


def _int(value: object, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{what} muss eine ganze Zahl sein: {value!r}")
    return int(value)


def _proper_turn(value: object, what: str) -> Mat3:
    """A captured rotation - a closed lid (AD-043 §3.4), an open jaw (AD-044 §3.3): 3x3 rows, orthonormal, det +1,
    not the identity, angle < 180°."""
    try:
        rows = tuple(value)  # type: ignore[arg-type]
    except TypeError:
        raise ValueError(f"{what} muss eine 3x3-Matrix sein: {value!r}") from None
    if len(rows) != 3:
        raise ValueError(f"{what} muss eine 3x3-Matrix sein: {value!r}")
    m = tuple(_vec3(row, f"{what}-Zeile") for row in rows)
    for i in range(3):
        for j in range(3):
            dot = sum(m[i][k] * m[j][k] for k in range(3))
            if abs(dot - (1.0 if i == j else 0.0)) > LID_ROTATION_TOLERANCE:
                raise ValueError(f"{what} ist nicht orthonormal: {m!r}")
    (a, b, c), (d, e, f), (g, h, i_) = m
    det = a * (e * i_ - f * h) - b * (d * i_ - f * g) + c * (d * h - e * g)
    if det <= 0.0:
        raise ValueError(f"{what} ist eine Spiegelung (det {det!r}), keine Rotation")
    if all(abs(m[i][j] - (1.0 if i == j else 0.0)) <= LID_ROTATION_TOLERANCE for i in range(3) for j in range(3)):
        raise ValueError(f"{what} ist die Einheitsmatrix: eine übernommene Stellung ist gedreht")
    if 1.0 + a + e + i_ <= LID_HALF_TURN_TOLERANCE:
        raise ValueError(f"{what} dreht um 180°: die Drehachse ist nicht eindeutig")
    return m  # type: ignore[return-value]


#: AD-048 §9.2: a lid's follow of the gaze, `(up, down)`, each in [0, 1] (range PROVISIONAL).
Follow = tuple[float, float]
NO_FOLLOW: Follow = (0.0, 0.0)


def _follow(value: object, what: str) -> Follow:
    """A pair of finite numbers in [0, 1] as floats, `-0.0` written as `0.0` (one spelling of „no follow“)."""
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise ValueError(f"{what} ist ein Paar (hoch, runter): {value!r}")
    out = []
    for v in value:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"{what}: erwartet Zahlen, nicht {value!r}")
        v = float(v)
        if not 0.0 <= v <= 1.0:  # NaN fails both comparisons
            raise ValueError(f"{what} liegt in [0, 1]: {value!r}")
        out.append(v + 0.0)
    return (out[0], out[1])


@dataclass(frozen=True)
class LidControl:
    """An eye bone's lid setup (module docstring, AD-043 §3.4). Validated on its own here; the references against the
    rig in `Rig`."""

    eye: BoneId
    upper: BoneId | None = None
    lower: BoneId | None = None
    upper_closed: Mat3 | None = None
    lower_closed: Mat3 | None = None
    upper_follow: Follow = NO_FOLLOW
    lower_follow: Follow = NO_FOLLOW

    _KEYS = ("eye", "upper", "lower", "upper_closed", "lower_closed", "upper_follow", "lower_follow")

    def __post_init__(self) -> None:
        _require_bone_id(self.eye, "LidControl.eye")
        for side in ("upper", "lower"):
            bone = getattr(self, side)
            closed = getattr(self, f"{side}_closed")
            if bone is not None:
                _require_bone_id(bone, f"LidControl.{side}")
            if closed is not None:
                if bone is None:
                    raise ValueError(f"LidControl.{side}_closed ohne {side}-Lidknochen")
                object.__setattr__(self, f"{side}_closed", _proper_turn(closed, f"LidControl.{side}_closed"))
            follow = _follow(getattr(self, f"{side}_follow"), f"LidControl.{side}_follow")
            if follow != NO_FOLLOW and bone is None:
                raise ValueError(f"LidControl.{side}_follow ohne {side}-Lidknochen")
            object.__setattr__(self, f"{side}_follow", follow)
        named = [b for b in (self.eye, self.upper, self.lower) if b is not None]
        if len(set(named)) != len(named):
            raise ValueError(f"LidControl: Auge, oberes und unteres Lid sind verschiedene Knochen: {self!r}")

    def bone_ids(self) -> tuple[BoneId, ...]:
        """The eye, then the assigned lid bones (upper before lower)."""
        return tuple(b for b in (self.eye, self.upper, self.lower) if b is not None)

    def lid_ids(self) -> tuple[BoneId, ...]:
        return tuple(b for b in (self.upper, self.lower) if b is not None)

    def without_side(self, bone_id: BoneId) -> "LidControl":
        """This control with the lid side whose bone is `bone_id` cleared (bone, closed rotation and follow)."""
        if self.upper == bone_id:
            return replace(self, upper=None, upper_closed=None, upper_follow=NO_FOLLOW)
        if self.lower == bone_id:
            return replace(self, lower=None, lower_closed=None, lower_follow=NO_FOLLOW)
        return self

    def to_dict(self) -> dict:
        """`{"eye", ["upper"], ["lower"], ["upper_closed"], ["lower_closed"], ["upper_follow"], ["lower_follow"]}`; an
        absent key is None (AD-043 §3.5), an absent follow `(0.0, 0.0)` (AD-048 §6: written only when non-zero, so a
        control without a follow is the same text as before format 23)."""
        raw: dict = {"eye": int(self.eye)}
        if self.upper is not None:
            raw["upper"] = int(self.upper)
        if self.lower is not None:
            raw["lower"] = int(self.lower)
        if self.upper_closed is not None:
            raw["upper_closed"] = [list(row) for row in self.upper_closed]
        if self.lower_closed is not None:
            raw["lower_closed"] = [list(row) for row in self.lower_closed]
        if self.upper_follow != NO_FOLLOW:
            raw["upper_follow"] = list(self.upper_follow)
        if self.lower_follow != NO_FOLLOW:
            raw["lower_follow"] = list(self.lower_follow)
        return raw

    @classmethod
    def from_dict(cls, raw: dict) -> "LidControl":
        if not isinstance(raw, dict):
            raise ValueError(f"lid_control muss ein Objekt sein: {raw!r}")
        unknown = sorted(set(raw) - set(cls._KEYS))
        if unknown or "eye" not in raw:
            raise ValueError(f"lid_control: fehlt 'eye' oder unbekannte Schlüssel {unknown}: {raw!r}")
        if any(raw[key] is None for key in raw):
            raise ValueError(f"lid_control: ein fehlender Wert fehlt als Schlüssel, nicht als null: {raw!r}")
        values: dict = {"eye": BoneId(_int(raw["eye"], "lid_control.eye"))}
        for side in ("upper", "lower"):
            if side in raw:
                values[side] = BoneId(_int(raw[side], f"lid_control.{side}"))
            if f"{side}_closed" in raw:
                values[f"{side}_closed"] = raw[f"{side}_closed"]
            if f"{side}_follow" in raw:
                follow = raw[f"{side}_follow"]
                if not isinstance(follow, list):
                    raise ValueError(f"lid_control.{side}_follow ist eine Liste [hoch, runter]: {follow!r}")
                follow = _follow(follow, f"lid_control.{side}_follow")
                if follow == NO_FOLLOW:
                    raise ValueError(f"lid_control: keine Folge fehlt als Schlüssel, nicht als [0, 0]: {raw!r}")
                values[f"{side}_follow"] = follow
        return cls(**values)


@dataclass(frozen=True)
class JawControl:
    """A jaw bone's setup (module docstring, AD-044 §3.3). Validated on its own here; the references against the rig
    in `Rig`."""

    bone: BoneId
    open_rotation: Mat3 | None = None
    open_translation: Vec3 = (0.0, 0.0, 0.0)
    curve: float = JAW_CURVE_DEFAULT

    _KEYS = ("bone", "open_rotation", "open_translation", "curve")

    def __post_init__(self) -> None:
        _require_bone_id(self.bone, "JawControl.bone")
        if self.open_rotation is not None:
            object.__setattr__(self, "open_rotation", _proper_turn(self.open_rotation, "JawControl.open_rotation"))
        translation = _vec3(self.open_translation, "JawControl.open_translation")
        if translation == (0.0, 0.0, 0.0):
            translation = (0.0, 0.0, 0.0)  # one spelling of "no slide": -0.0 is not written either (to_dict)
        elif self.open_rotation is None:
            raise ValueError(f"JawControl.open_translation ohne open_rotation: ein Kiefer gleitet nur beim Drehen: "
                             f"{translation!r}")
        object.__setattr__(self, "open_translation", translation)
        if isinstance(self.curve, bool) or not isinstance(self.curve, (int, float)):
            raise ValueError(f"JawControl.curve muss eine Zahl sein: {self.curve!r}")
        curve = float(self.curve)
        if not 0.0 <= curve <= 1.0:  # NaN fails both comparisons
            raise ValueError(f"JawControl.curve liegt in [0, 1]: {self.curve!r}")
        object.__setattr__(self, "curve", curve)

    @property
    def has_slide(self) -> bool:
        return self.open_translation != (0.0, 0.0, 0.0)

    def to_dict(self) -> dict:
        """`{"bone", ["open_rotation"], ["open_translation"], "curve"}`; an absent rotation is None, an absent
        translation zero (AD-044 §3.5)."""
        raw: dict = {"bone": int(self.bone)}
        if self.open_rotation is not None:
            raw["open_rotation"] = [list(row) for row in self.open_rotation]
        if self.has_slide:
            raw["open_translation"] = list(self.open_translation)
        raw["curve"] = self.curve
        return raw

    @classmethod
    def from_dict(cls, raw: dict) -> "JawControl":
        if not isinstance(raw, dict):
            raise ValueError(f"jaw_control muss ein Objekt sein: {raw!r}")
        unknown = sorted(set(raw) - set(cls._KEYS))
        if unknown or "bone" not in raw or "curve" not in raw:
            raise ValueError(f"jaw_control: fehlt 'bone' / 'curve' oder unbekannte Schlüssel {unknown}: {raw!r}")
        if any(raw[key] is None for key in raw):
            raise ValueError(f"jaw_control: ein fehlender Wert fehlt als Schlüssel, nicht als null: {raw!r}")
        values: dict = {"bone": BoneId(_int(raw["bone"], "jaw_control.bone")), "curve": raw["curve"]}
        if "open_rotation" in raw:
            values["open_rotation"] = raw["open_rotation"]
        if "open_translation" in raw:
            translation = _vec3(raw["open_translation"], "jaw_control.open_translation")
            if translation == (0.0, 0.0, 0.0):
                raise ValueError(f"jaw_control: ein Gleiten von null fehlt als Schlüssel: {raw!r}")
            values["open_translation"] = translation
        return cls(**values)


@dataclass(frozen=True)
class Rig:
    """The scene's bones (module docstring). `bones` is a tuple in ascending id order."""

    bones: tuple[Bone, ...] = ()
    bone_id_counter: int = 0
    lid_controls: tuple[LidControl, ...] = ()
    jaw_controls: tuple[JawControl, ...] = ()

    def __post_init__(self) -> None:
        bones = tuple(self.bones)
        counter = _int(self.bone_id_counter, "bone_id_counter")
        ids = set()
        names = set()
        for bone in bones:
            if not isinstance(bone, Bone):
                raise TypeError(f"Rig.bones: erwartet Bone, nicht {bone!r}")
            if bone.id in ids:
                raise ValueError(f"BoneId doppelt: {int(bone.id)}")
            if int(bone.id) >= counter:
                raise ValueError(f"BoneId {int(bone.id)} liegt nicht unter bone_id_counter {counter}")
            if bone.name in names:
                raise ValueError(f"Knochenname doppelt: {bone.name!r}")
            ids.add(bone.id)
            names.add(bone.name)
        if [int(b.id) for b in bones] != sorted(int(b.id) for b in bones):
            raise ValueError("Rig.bones muss nach BoneId aufsteigend geordnet sein")
        parents = {b.id: b.parent for b in bones}
        for bone in bones:
            if bone.parent is not None and bone.parent not in ids:
                raise ValueError(f"Knochen {bone.name!r}: unbekannter Elternknochen {int(bone.parent)}")
        for bone in bones:
            seen = {bone.id}
            p = bone.parent
            while p is not None:
                if p in seen:
                    raise ValueError(f"Zyklus in der Knochenhierarchie bei {bone.name!r}")
                seen.add(p)
                p = parents[p]
        controls = tuple(self.lid_controls)
        _check_lid_controls(controls, ids)
        jaws = tuple(self.jaw_controls)
        _check_jaw_controls(jaws, ids, controls)
        object.__setattr__(self, "bones", bones)
        object.__setattr__(self, "bone_id_counter", counter)
        object.__setattr__(self, "lid_controls", controls)
        object.__setattr__(self, "jaw_controls", jaws)

    # -- reading --------------------------------------------------------------------------------

    def bone(self, bone_id: BoneId) -> Bone:
        for bone in self.bones:
            if bone.id == bone_id:
                return bone
        raise KeyError(f"Unbekannter Knochen {bone_id!r}")

    def has_bone(self, bone_id: BoneId) -> bool:
        return any(bone.id == bone_id for bone in self.bones)

    def bone_ids(self) -> list[BoneId]:
        return [bone.id for bone in self.bones]

    def children(self, bone_id: BoneId) -> tuple[BoneId, ...]:
        return tuple(bone.id for bone in self.bones if bone.parent == bone_id)

    def ancestors(self, bone_id: BoneId) -> tuple[BoneId, ...]:
        """The parent chain of a bone, nearest first."""
        out = []
        p = self.bone(bone_id).parent
        while p is not None:
            out.append(p)
            p = self.bone(p).parent
        return tuple(out)

    def topological_order(self) -> tuple[BoneId, ...]:
        """Every bone after its parent; among siblings ascending id (deterministic)."""
        order: list[BoneId] = []
        placed: set = set()
        remaining = list(self.bones)
        while remaining:
            rest = []
            for bone in remaining:
                if bone.parent is None or bone.parent in placed:
                    order.append(bone.id)
                    placed.add(bone.id)
                else:
                    rest.append(bone)
            remaining = rest
        return tuple(order)

    @property
    def next_bone_id(self) -> BoneId:
        return BoneId(self.bone_id_counter)

    def lid_control(self, eye: BoneId) -> LidControl | None:
        """The lid control of the eye bone `eye`, or None."""
        for control in self.lid_controls:
            if control.eye == eye:
                return control
        return None

    def jaw_control(self, bone: BoneId) -> JawControl | None:
        """The jaw control of the bone `bone`, or None."""
        for control in self.jaw_controls:
            if control.bone == bone:
                return control
        return None

    # -- pure updates ---------------------------------------------------------------------------

    def with_new_bone(
        self, name: str, head: Iterable[float], tail: Iterable[float], *, parent: BoneId | None = None,
        roll: float = 0.0,
    ) -> tuple["Rig", BoneId]:
        """A new rig with one more bone under the next id (never reused), and that id."""
        bone = Bone(self.next_bone_id, name, parent, tuple(head), tuple(tail), roll)  # type: ignore[arg-type]
        return replace(self, bones=self.bones + (bone,), bone_id_counter=self.bone_id_counter + 1), bone.id

    def with_bone(self, bone: Bone) -> "Rig":
        """A new rig with `bone` replacing the bone of the same id (rename, re-parent, roll).
        A new id goes through `with_new_bone`: an absent id below the counter would be a reused one."""
        if not self.has_bone(bone.id):
            raise KeyError(f"Unbekannter Knochen {bone.id!r} (neue Knochen: with_new_bone)")
        return replace(self, bones=tuple(bone if b.id == bone.id else b for b in self.bones))

    def with_name(self, bone_id: BoneId, name: str) -> "Rig":
        b = self.bone(bone_id)
        return self.with_bone(replace(b, name=name))

    def with_hidden(self, bone_ids: Iterable[BoneId], hidden: bool) -> "Rig":
        """A new rig whose named bones have `hidden` (unknown ids: `KeyError`)."""
        ids = set(bone_ids)
        for bone_id in ids:
            self.bone(bone_id)
        return replace(self, bones=tuple(replace(b, hidden=hidden) if b.id in ids else b for b in self.bones))

    def hidden_ids(self) -> frozenset:
        return frozenset(b.id for b in self.bones if b.hidden)

    def without_bone(self, bone_id: BoneId) -> "Rig":
        """A new rig without the bone; its children are re-parented to its parent with their rest
        frames unchanged (AD-028 §3.4). The counter stays (the id is never reused). A lid control whose
        eye is the bone is dropped; a lid side whose bone it is is cleared (AD-043 §3.4); a jaw control whose bone it
        is is dropped (AD-044 §3.3)."""
        gone = self.bone(bone_id)
        bones = tuple(
            replace(b, parent=gone.parent) if b.parent == bone_id else b
            for b in self.bones
            if b.id != bone_id
        )
        controls = tuple(c.without_side(bone_id) for c in self.lid_controls if c.eye != bone_id)
        jaws = tuple(c for c in self.jaw_controls if c.bone != bone_id)
        return replace(self, bones=bones, lid_controls=controls, jaw_controls=jaws)

    def with_lid_control(self, control: LidControl) -> "Rig":
        """A new rig with `control` inserted, or replacing the control of the same eye (AD-043 §3.4)."""
        if not isinstance(control, LidControl):
            raise TypeError(f"erwartet LidControl, nicht {control!r}")
        others = [c for c in self.lid_controls if c.eye != control.eye]
        controls = sorted(others + [control], key=lambda c: int(c.eye))
        return replace(self, lid_controls=tuple(controls))

    def without_lid_control(self, eye: BoneId) -> "Rig":
        """A new rig without the lid control of the eye bone `eye` (none: `KeyError`)."""
        if self.lid_control(eye) is None:
            raise KeyError(f"Kein Lid-Regler für Knochen {eye!r}")
        return replace(self, lid_controls=tuple(c for c in self.lid_controls if c.eye != eye))

    def with_jaw_control(self, control: JawControl) -> "Rig":
        """A new rig with `control` inserted, or replacing the control of the same bone (AD-044 §3.3)."""
        if not isinstance(control, JawControl):
            raise TypeError(f"erwartet JawControl, nicht {control!r}")
        others = [c for c in self.jaw_controls if c.bone != control.bone]
        controls = sorted(others + [control], key=lambda c: int(c.bone))
        return replace(self, jaw_controls=tuple(controls))

    def without_jaw_control(self, bone: BoneId) -> "Rig":
        """A new rig without the jaw control of the bone `bone` (none: `KeyError`)."""
        if self.jaw_control(bone) is None:
            raise KeyError(f"Kein Kiefer-Regler für Knochen {bone!r}")
        return replace(self, jaw_controls=tuple(c for c in self.jaw_controls if c.bone != bone))

    # -- file -----------------------------------------------------------------------------------

    def to_dict(self) -> dict:
        """`{"bone_id_counter": n, "bones": [...]}`, bones in id order (AD-028 §3.6), plus
        `"lid_controls": [...]` in eye order only when there is one (AD-043 §3.5), then `"jaw_controls": [...]` in
        bone order only when there is one (AD-044 §3.5)."""
        raw: dict = {"bone_id_counter": self.bone_id_counter, "bones": [b.to_dict() for b in self.bones]}
        if self.lid_controls:
            raw["lid_controls"] = [c.to_dict() for c in self.lid_controls]
        if self.jaw_controls:
            raw["jaw_controls"] = [c.to_dict() for c in self.jaw_controls]
        return raw

    @classmethod
    def from_dict(cls, raw: dict) -> "Rig":
        """Validates through `Rig` / `Bone`; anything invalid raises ValueError (or TypeError)."""
        if not isinstance(raw, dict):
            raise ValueError(f"rig muss ein Objekt sein: {raw!r}")
        try:
            bones = tuple(Bone.from_dict(b) for b in raw["bones"])
            controls: tuple[LidControl, ...] = ()
            if "lid_controls" in raw:
                listed = raw["lid_controls"]
                if not isinstance(listed, list) or not listed:
                    raise ValueError(f"lid_controls ist eine nicht leere Liste (leer wird nie geschrieben): {listed!r}")
                controls = tuple(LidControl.from_dict(c) for c in listed)
            jaws: tuple[JawControl, ...] = ()
            if "jaw_controls" in raw:
                listed = raw["jaw_controls"]
                if not isinstance(listed, list) or not listed:
                    raise ValueError(f"jaw_controls ist eine nicht leere Liste (leer wird nie geschrieben): {listed!r}")
                jaws = tuple(JawControl.from_dict(c) for c in listed)
            return cls(bones, _int(raw["bone_id_counter"], "bone_id_counter"), controls, jaws)
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f"Ungültiges rig: {exc!r}") from None


def _check_lid_controls(controls: tuple, bone_ids: set) -> None:
    """AD-043 §3.4: references exist, ascending by eye (one per eye), a lid bone in at most one control and never
    another control's eye."""
    eyes: list[int] = []
    lids: set = set()
    for control in controls:
        if not isinstance(control, LidControl):
            raise TypeError(f"Rig.lid_controls: erwartet LidControl, nicht {control!r}")
        for bone_id in control.bone_ids():
            if bone_id not in bone_ids:
                raise ValueError(f"Lid-Regler von Knochen {int(control.eye)}: unbekannter Knochen {int(bone_id)}")
        if int(control.eye) in eyes:
            raise ValueError(f"Zwei Lid-Regler für Knochen {int(control.eye)}")
        if eyes and int(control.eye) < eyes[-1]:
            raise ValueError("Rig.lid_controls muss nach dem Augenknochen aufsteigend geordnet sein")
        eyes.append(int(control.eye))
        for lid in control.lid_ids():
            if lid in lids:
                raise ValueError(f"Lidknochen {int(lid)} gehört zu zwei Lid-Reglern")
            lids.add(lid)
    for lid in lids:
        if int(lid) in eyes:
            raise ValueError(f"Lidknochen {int(lid)} ist Augenknochen eines anderen Lid-Reglers")


def _check_jaw_controls(controls: tuple, bone_ids: set, lid_controls: tuple) -> None:
    """AD-044 §3.3: the bone exists, ascending by bone (one per bone), never an eye or lid bone of a lid control."""
    lid_bones = {b for control in lid_controls for b in control.bone_ids()}
    last = -1
    for control in controls:
        if not isinstance(control, JawControl):
            raise TypeError(f"Rig.jaw_controls: erwartet JawControl, nicht {control!r}")
        bone = int(control.bone)
        if control.bone not in bone_ids:
            raise ValueError(f"Kiefer-Regler: unbekannter Knochen {bone}")
        if bone == last:
            raise ValueError(f"Zwei Kiefer-Regler für Knochen {bone}")
        if bone < last:
            raise ValueError("Rig.jaw_controls muss nach dem Knochen aufsteigend geordnet sein")
        last = bone
        if control.bone in lid_bones:
            raise ValueError(f"Knochen {bone} ist Augen- oder Lidknochen eines Lid-Reglers und kann nicht der Kiefer sein")


def _unit(v: Vec3) -> Vec3:
    n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    return (v[0] / n, v[1] / n, v[2] / n)


def rest_frame(bone: Bone) -> tuple[Mat3, Vec3]:
    """The bone's rest frame `(R, h)` (module docstring): `R` orthonormal with det +1, as rows
    (`R·v` = row·v), its columns the bone's X, Y (head -> tail) and Z axes in world space; `h` the
    head. Rig space = world space, so the rig is not a parameter yet."""
    h = bone.head
    y = _unit((bone.tail[0] - h[0], bone.tail[1] - h[1], bone.tail[2] - h[2]))
    ref = (1.0, 0.0, 0.0) if abs(y[0]) <= PARALLEL_LIMIT else (0.0, 0.0, 1.0)
    d = ref[0] * y[0] + ref[1] * y[1] + ref[2] * y[2]
    x0 = _unit((ref[0] - d * y[0], ref[1] - d * y[1], ref[2] - d * y[2]))
    if bone.roll:
        c, s = math.cos(bone.roll), math.sin(bone.roll)
        # y × x0 (Rodrigues with k·x0 = 0)
        yx = (y[1] * x0[2] - y[2] * x0[1], y[2] * x0[0] - y[0] * x0[2], y[0] * x0[1] - y[1] * x0[0])
        x = (c * x0[0] + s * yx[0], c * x0[1] + s * yx[1], c * x0[2] + s * yx[2])
    else:
        x = x0
    z = (x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0])
    rows = ((x[0], y[0], z[0]), (x[1], y[1], z[1]), (x[2], y[2], z[2]))
    return rows, h
