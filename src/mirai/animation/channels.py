"""The channel kinds this build can evaluate (AD-046 §3.3 / §7; §12.2: one kind, `jaw.open`). Names `PROVISIONAL`.

A kind reads the current control value, applies an evaluated value through the control's existing setter (clamped and
rounded as the setter does, D4) and decides liveness. A channel whose kind is unknown (a newer build's track), whose
object was gone at load (`dead_object`) or whose control no longer exists is **dead** (D7): kept, skipped, marked.

Kinds reach the app only through a `targets` object (wired by the `Application`, so no controller imports another):
`rig` (the scene's `Rig` or None), `jaw_value(bone) -> int`, `set_jaw_value(bone, percent, quiet) -> bool`.
"""

from __future__ import annotations

from core import BoneId
from core.animation import Channel

from .. import jaw_controls

JAW_OPEN = "jaw.open"

#: Evaluation order of the kinds (§7: jaw → lids → morph → gaze); unknown kinds are never evaluated.
ORDER = (JAW_OPEN,)


def jaw_channel(bone) -> Channel:
    """The „Öffnen“ channel of the jaw control on `bone`: `jaw.open` `(bone_id,)`."""
    return Channel(JAW_OPEN, (int(bone),))


class JawOpenKind:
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


KINDS = {JAW_OPEN: JawOpenKind()}


def kind_of(channel: Channel):
    """The kind that evaluates `channel`, None for an unknown kind."""
    return KINDS.get(channel.kind)


def is_live(channel: Channel, targets) -> bool:
    """Evaluated now: a known kind, an object present (not `dead_object`) and the control exists (D7)."""
    kind = kind_of(channel)
    return kind is not None and not channel.dead_object and kind.live(channel, targets)


def order_key(channel: Channel) -> int:
    return ORDER.index(channel.kind) if channel.kind in ORDER else len(ORDER)
