"""The channel kinds this build can evaluate (AD-046 §3.3 / §7 / §14.1). Names `PROVISIONAL`.

A kind reads the current control value, applies evaluated values through the control's existing setters (clamped and
rounded as the setters do, D4) and decides liveness. A channel whose kind is unknown (a newer build's track), whose
object was gone at load (`dead_object`) or whose control no longer exists is **dead** (D7): kept, skipped, marked.

Kinds reach the app only through a `targets` object (wired by the `Application`, so no controller imports another):

- `rig` (the scene's `Rig` or None); `jaw_value(bone) -> int`, `set_jaw_value(bone, percent, quiet) -> bool`;
- `head_bone()` (the head's BoneId or None), `head_value(axis) -> float`, `set_head_values({axis: degrees}) -> bool`;
- `lid_value(slot) -> int`, `set_lid_values({slot: percent}) -> bool` (all of one frame, one pose update);
- `has_eyes() -> bool`, `gaze_angles() -> (yaw, pitch) | None` (None in gaze mode „Ruhe“),
  `set_gaze_angles(yaw, pitch) -> bool` (mode „Ziel“);
- `morph_target_ids(object_id) -> list | None` (None: no such object), `morph_weight(object_id, layer_id) -> int`,
  `set_morph_weights([(object_id, layer_id, weight), ...]) -> bool` (one mix refresh), `object_name(object_id)`,
  `morph_target_name(object_id, layer_id)`.

`apply_all(items, targets)` gets every live track of the kind for one frame at once (`items` = `[(channel, value)]`), so a
kind can apply them in one call: the gaze's yaw and pitch go to the pad together (§14.1), lids and morph weights update
the pose / the mix once.
"""

from __future__ import annotations

from core import BoneId
from core.animation import Channel

from .. import head_controls, jaw_controls, lid_controls
from ..morph_targets import MAX_WEIGHT, MIN_WEIGHT

HEAD = "head"  # AD-053 §23.3: `(bone_id, "yaw" | "pitch" | "roll")`, degrees
JAW_OPEN = "jaw.open"
LID = "lid"
GAZE = "gaze"
MORPH = "morph"
#: AD-053 §5.4 (SO-1.5): a capture's weight of an expression that has no Gollum target yet - `(name,)`, object = the
#: head. No kind evaluates it (not live, kept, D7); binding a target converts the channel to `morph (layer_id,)`.
EXPRESSION = "expression"

#: Evaluation order of the kinds (§7: jaw → lids → morph → gaze; the head first, the gaze starts at its eyes); unknown kinds are never evaluated.
ORDER = (HEAD, JAW_OPEN, LID, MORPH, GAZE)

#: gaze angles within this many degrees count as the same (the pad's target → angles round trip is not bit-exact)
GAZE_TOLERANCE = 1e-6
YAW, PITCH = "yaw", "pitch"
_LID_WORDS = {"blink": "Blinzeln", "upper": "Oberlid", "lower": "Unterlid"}


def head_channel(bone, axis: str) -> Channel:
    """One of the head's three values on its bone: `head` `(bone_id, axis)`, degrees."""
    return Channel(HEAD, (int(bone), axis))


def jaw_channel(bone) -> Channel:
    """The „Öffnen“ channel of the jaw control on `bone`: `jaw.open` `(bone_id,)`."""
    return Channel(JAW_OPEN, (int(bone),))


def lid_channel(slot) -> Channel:
    """A lid slider's channel: `lid` `("blink",)` for the scene-wide `Blinzeln`, `(eye_bone_id, kind)` per eye."""
    eye, kind = lid_controls.check_slot(slot)
    return Channel(LID, ("blink",)) if eye is None else Channel(LID, (int(eye), kind))


def gaze_channels() -> tuple[Channel, Channel]:
    """The gaze pad's two channels: `gaze` `("yaw",)` and `("pitch",)`, degrees."""
    return Channel(GAZE, (YAW,)), Channel(GAZE, (PITCH,))


def morph_channel(object_id, layer_id) -> Channel:
    """A morph target's weight on an object: `morph` `(layer_id,)` with `object`."""
    return Channel(MORPH, (int(layer_id),), object=object_id)


class _Kind:
    """Shared defaults: integer values compared exactly, one setter call per track."""

    #: the value without any track (AD-053 §5.4: what a layer is laid over when no base track exists; never the
    #: control's current value)
    rest = 0

    def same(self, a, b) -> bool:
        return a == b

    def posing(self, channel: Channel, targets) -> bool:
        """Whether the kind's values pose the rig (the skin stage shows them): they decide the C1 surface hold."""
        return False

    def key_refusal(self, channel: Channel, targets) -> str | None:
        """Why the diamond cannot key this channel now (None = it can)."""
        return None

    def apply_all(self, items, targets) -> bool:
        changed = False
        for channel, value in items:
            changed = self.apply(channel, value, targets) or changed
        return changed

    def dead_label(self, channel: Channel, targets) -> str:
        ref = " ".join(str(item) for item in channel.ref)
        return f"{channel.kind} {ref}".strip()


class HeadKind(_Kind):
    """The head's turn, nod and tilt (AD-053 §23.3) in degrees, one decimal."""

    kind = HEAD
    rest = 0.0

    @staticmethod
    def axis(channel: Channel):
        ref = channel.ref
        if channel.object is None and len(ref) == 2 and isinstance(ref[0], int) and ref[1] in head_controls.AXES:
            return ref[1]
        return None

    def live(self, channel: Channel, targets) -> bool:
        return self.axis(channel) is not None and targets.head_bone() == channel.ref[0]

    def posing(self, channel: Channel, targets) -> bool:
        return True

    def normalize(self, value: float) -> float:
        return head_controls.clamp(value)

    def read(self, channel: Channel, targets) -> float:
        return targets.head_value(self.axis(channel))

    def apply(self, channel: Channel, value: float, targets) -> bool:
        return self.apply_all(((channel, value),), targets)

    def apply_all(self, items, targets) -> bool:
        """Every changed axis of this frame in one call (one pose update)."""
        values = {}
        for channel, value in items:
            axis, target = self.axis(channel), self.normalize(value)
            if targets.head_value(axis) != target:
                values[axis] = target
        return bool(values) and targets.set_head_values(values)

    def label(self, channel: Channel, targets) -> str:
        return f"Kopf {head_controls.LABELS.get(self.axis(channel), '?')}"

    def dead_label(self, channel: Channel, targets) -> str:
        return f"{self.label(channel, targets)} (Kopf-Knochen fehlt)"


class JawOpenKind(_Kind):
    """„Öffnen“ of a jaw control (AD-044 §4.1): whole percent in 0…100."""

    kind = JAW_OPEN

    @staticmethod
    def bone(channel: Channel):
        ref = channel.ref
        if len(ref) != 1 or not isinstance(ref[0], int) or ref[0] < 0 or channel.object is not None:
            return None
        return BoneId(ref[0])

    def live(self, channel: Channel, targets) -> bool:
        bone = self.bone(channel)
        rig = targets.rig
        return bone is not None and rig is not None and rig.has_bone(bone) and rig.jaw_control(bone) is not None

    def posing(self, channel: Channel, targets) -> bool:
        return True

    def normalize(self, value: float) -> int:
        """What the setter makes of `value` (clamp, then round, AD-044 §4.1)."""
        return int(round(min(max(value, jaw_controls.MIN_PERCENT), jaw_controls.MAX_PERCENT)))

    def read(self, channel: Channel, targets) -> int:
        return targets.jaw_value(self.bone(channel))

    def apply(self, channel: Channel, value: float, targets) -> bool:
        """Sets the evaluated value; only when it changes (the setter has no same-value return and re-shows the pose)."""
        target = self.normalize(value)
        bone = self.bone(channel)
        if targets.jaw_value(bone) == target:
            return False
        return targets.set_jaw_value(bone, target, quiet=True)

    def label(self, channel: Channel, targets) -> str:
        bone = self.bone(channel)
        rig = targets.rig
        name = rig.bone(bone).name if rig is not None and bone is not None and rig.has_bone(bone) else f"Knochen {bone}"
        return f"{name} Öffnen"

    def dead_label(self, channel: Channel, targets) -> str:
        return f"{self.label(channel, targets)} (Kiefer fehlt)"


class LidKind(_Kind):
    """A lid slider (AD-043 §4.1): `Blinzeln` scene-wide or per eye `Blinzeln` / `Oberlid` / `Unterlid`, −100…100."""

    kind = LID

    @staticmethod
    def slot(channel: Channel):
        """The `lid_controls` slot of the channel, None for a malformed reference."""
        ref = channel.ref
        if channel.object is not None:
            return None
        if ref == ("blink",):
            return lid_controls.BLINK
        if (len(ref) == 2 and isinstance(ref[0], int) and ref[0] >= 0 and ref[1] in lid_controls.KINDS):
            return (BoneId(ref[0]), ref[1])
        return None

    def live(self, channel: Channel, targets) -> bool:
        slot = self.slot(channel)
        rig = targets.rig
        if slot is None or rig is None:
            return False
        eye = slot[0]
        if eye is None:
            return bool(rig.lid_controls)
        return rig.has_bone(eye) and rig.lid_control(eye) is not None

    def posing(self, channel: Channel, targets) -> bool:
        return True

    def normalize(self, value: float) -> int:
        return int(round(min(max(value, lid_controls.MIN_PERCENT), lid_controls.MAX_PERCENT)))

    def read(self, channel: Channel, targets) -> int:
        return targets.lid_value(self.slot(channel))

    def apply(self, channel: Channel, value: float, targets) -> bool:
        return self.apply_all(((channel, value),), targets)

    def apply_all(self, items, targets) -> bool:
        """Every changed slider of this frame in one call (one pose update)."""
        values = {}
        for channel, value in items:
            slot, target = self.slot(channel), self.normalize(value)
            if targets.lid_value(slot) != target:
                values[slot] = target
        return bool(values) and targets.set_lid_values(values)

    def label(self, channel: Channel, targets) -> str:
        slot = self.slot(channel)
        if slot is None:
            return self.dead_label(channel, targets)
        eye, kind = slot
        word = _LID_WORDS[kind]
        if eye is None:
            return word
        rig = targets.rig
        side = lid_controls.side_label(rig, eye) if rig is not None and rig.has_bone(eye) else f"Auge {int(eye)}"
        return f"{word} {side}"

    def dead_label(self, channel: Channel, targets) -> str:
        if self.slot(channel) is None:
            return super().dead_label(channel, targets)
        return f"{self.label(channel, targets)} (Lid fehlt)"


class GazeKind(_Kind):
    """The gaze pad's yaw / pitch in degrees (AD-036 §5.6); float, no rounding (D4 is about percentages). Keys hold
    „Ziel“ angles: evaluating a live gaze track sets the gaze mode „Ziel“."""

    kind = GAZE
    rest = 0.0  # 0° / 0° in mode „Ziel“ (evaluating a gaze channel sets „Ziel“, SO-1)

    @staticmethod
    def axis(channel: Channel):
        ref = channel.ref
        if channel.object is None and len(ref) == 1 and ref[0] in (YAW, PITCH):
            return (YAW, PITCH).index(ref[0])
        return None

    def live(self, channel: Channel, targets) -> bool:
        return self.axis(channel) is not None and targets.has_eyes()

    def posing(self, channel: Channel, targets) -> bool:
        """In a pose the gaze drives the eye bones (AD-036 §5.2); `PROVISIONAL`: any rig with bones counts."""
        rig = targets.rig
        return rig is not None and bool(rig.bones)

    def same(self, a, b) -> bool:
        return a is not None and b is not None and abs(a - b) <= GAZE_TOLERANCE

    def normalize(self, value: float) -> float:
        return float(value)

    def read(self, channel: Channel, targets):
        angles = targets.gaze_angles()
        return None if angles is None else float(angles[self.axis(channel)])

    def key_refusal(self, channel: Channel, targets) -> str | None:
        return "Blick erst aufs Pad setzen" if targets.gaze_angles() is None else None

    def apply(self, channel: Channel, value: float, targets) -> bool:
        return self.apply_all(((channel, value),), targets)

    def apply_all(self, items, targets) -> bool:
        """Both axes in one call; an axis without a track keeps its current angle (0 from „Ruhe“)."""
        current = targets.gaze_angles()
        angles = [0.0, 0.0] if current is None else [float(current[0]), float(current[1])]
        wanted = list(angles)
        for channel, value in items:
            wanted[self.axis(channel)] = self.normalize(value)
        if current is not None and all(self.same(a, b) for a, b in zip(angles, wanted)):
            return False
        return targets.set_gaze_angles(wanted[0], wanted[1])

    def label(self, channel: Channel, targets) -> str:
        axis = self.axis(channel)
        return "Blick " + ("seitlich" if axis == 0 else "hoch" if axis == 1 else "?")


class MorphKind(_Kind):
    """A morph target's weight on any object (AD-025 §19), whole percent in −100…200."""

    kind = MORPH

    @staticmethod
    def layer(channel: Channel):
        ref = channel.ref
        if len(ref) != 1 or not isinstance(ref[0], int) or ref[0] < 0:
            return None
        return ref[0]

    def live(self, channel: Channel, targets) -> bool:
        lid = self.layer(channel)
        if lid is None or channel.object is None:
            return False
        ids = targets.morph_target_ids(channel.object)
        return ids is not None and lid in ids

    def normalize(self, value: float) -> int:
        return int(round(min(max(value, MIN_WEIGHT), MAX_WEIGHT)))

    def read(self, channel: Channel, targets) -> int:
        return targets.morph_weight(channel.object, self.layer(channel))

    def key_refusal(self, channel: Channel, targets) -> str | None:
        """AD-045 §4 (K4): a target that follows a lid or the jaw is keyed through its source."""
        follows = targets.morph_follows(channel.object, self.layer(channel))
        return None if follows is None else f"{follows} - die Quelle keyen"

    def apply(self, channel: Channel, value: float, targets) -> bool:
        return self.apply_all(((channel, value),), targets)

    def apply_all(self, items, targets) -> bool:
        """Every changed weight of this frame, then one mix refresh. A target that follows a source (AD-045 §4) is
        skipped: its source drives it (a track keyed before the link does nothing while it is linked)."""
        changes = []
        for channel, value in items:
            oid, lid, target = channel.object, self.layer(channel), self.normalize(value)
            if targets.morph_follows(oid, lid) is not None:
                continue
            if targets.morph_weight(oid, lid) != target:
                changes.append((oid, lid, target))
        return bool(changes) and targets.set_morph_weights(changes)

    def label(self, channel: Channel, targets) -> str:
        lid, oid = self.layer(channel), channel.object
        name = None if oid is None or lid is None else targets.morph_target_name(oid, lid)
        target = f"‚{name}‘" if name is not None else f"Ziel {lid}"
        owner = None if oid is None else targets.object_name(oid)
        return f"Morph {target}" + (f" ({owner})" if owner else "")

    def dead_label(self, channel: Channel, targets) -> str:
        lid, oid = self.layer(channel), channel.object
        if lid is None:
            return super().dead_label(channel, targets)
        if channel.dead_object or oid is None or targets.morph_target_ids(oid) is None:
            return f"Morph Ziel {lid} (Objekt fehlt)"
        return f"Morph Ziel {lid} ({targets.object_name(oid)}; Ziel fehlt)"


KINDS = {HEAD: HeadKind(), JAW_OPEN: JawOpenKind(), LID: LidKind(), GAZE: GazeKind(), MORPH: MorphKind()}


def kind_of(channel: Channel):
    """The kind that evaluates `channel`, None for an unknown kind."""
    return KINDS.get(channel.kind)


def is_live(channel: Channel, targets) -> bool:
    """Evaluated now: a known kind, an object present (not `dead_object`) and the control exists (D7)."""
    kind = kind_of(channel)
    return kind is not None and not channel.dead_object and kind.live(channel, targets)


def label(channel: Channel, targets) -> str:
    """The track's name for the panels: the kind's label while live, else a marked dead label (D7)."""
    kind = kind_of(channel)
    if kind is None:
        ref = " ".join(str(item) for item in channel.ref)
        if channel.kind == EXPRESSION:
            return f"Ausdruck {ref} (noch kein Gollum-Ziel)"
        return f"{channel.kind} {ref}".strip() + " (unbekannt)"
    if is_live(channel, targets):
        return kind.label(channel, targets)
    return kind.dead_label(channel, targets)


def order_key(channel: Channel) -> int:
    return ORDER.index(channel.kind) if channel.kind in ORDER else len(ORDER)
