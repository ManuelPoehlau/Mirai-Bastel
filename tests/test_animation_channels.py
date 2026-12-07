"""AD-046 §14.3: the channel kinds against a stand-in targets object (headless, no app): read, apply only on a change,
clamp / round, live / dead, the gaze pair applied in one call, lids and morph weights of one frame in one call."""

from __future__ import annotations

import pytest

import tests._bootstrap  # noqa: F401
from types import SimpleNamespace

from core import BoneId, ObjectId
from core.animation import Channel
from mirai import lid_controls as lc
from mirai.animation import channels as kinds


class _Rig:
    def __init__(self, bones=(), lid_eyes=(), jaws=()):
        self._bones = set(bones)
        self.bones = tuple(bones)
        self.lid_controls = tuple(lid_eyes)
        self._jaws = set(jaws)

    def bone(self, bone):
        return SimpleNamespace(name="Bone_Auge_Links")

    def has_bone(self, bone):
        return bone in self._bones

    def lid_control(self, eye):
        return eye if eye in self.lid_controls else None

    def jaw_control(self, bone):
        return bone if bone in self._jaws else None


class _Targets:
    def __init__(self, rig=None):
        self.rig = rig
        self.lids = lc.ZERO
        self.lid_calls = []
        self.eyes = True
        self.gaze = None  # (yaw, pitch) or None = „Ruhe“
        self.gaze_calls = []
        self.objects = {}  # oid -> (name, {lid: name})
        self.weights = {}
        self.morph_calls = []

    def lid_value(self, slot):
        return self.lids.get(slot)

    def set_lid_values(self, values):
        self.lid_calls.append(dict(values))
        for slot, v in values.items():
            self.lids = self.lids.with_value(slot, v)
        return True

    def has_eyes(self):
        return self.eyes

    def gaze_angles(self):
        return self.gaze

    def set_gaze_angles(self, yaw, pitch):
        self.gaze_calls.append((yaw, pitch))
        self.gaze = (yaw, pitch)
        return True

    def morph_target_ids(self, oid):
        entry = self.objects.get(oid)
        return None if entry is None else list(entry[1])

    def morph_weight(self, oid, lid):
        return self.weights.get((oid, lid), 0)

    def set_morph_weights(self, changes):
        self.morph_calls.append(list(changes))
        for oid, lid, w in changes:
            self.weights[(oid, lid)] = w
        return True

    def object_name(self, oid):
        entry = self.objects.get(oid)
        return None if entry is None else entry[0]

    def morph_target_name(self, oid, lid):
        entry = self.objects.get(oid)
        return None if entry is None else entry[1].get(lid)

    def morph_follows(self, oid, lid):  # AD-045 §4: no target follows a source here
        return None


EYE = BoneId(4)


def test_order_is_jaw_lids_morph_gaze():
    assert kinds.ORDER == ("jaw.open", "lid", "morph", "gaze")
    assert [kinds.order_key(Channel(k, ("x",))) for k in ("jaw.open", "lid", "morph", "gaze", "tail")] == [0, 1, 2, 3, 4]


def test_lid_channels_live_dead_and_one_call_per_frame():
    blink, upper = kinds.lid_channel(lc.BLINK), kinds.lid_channel((EYE, "upper"))
    assert blink == Channel("lid", ("blink",)) and upper == Channel("lid", (4, "upper"))
    t = _Targets(_Rig(bones=(EYE,), lid_eyes=()))
    assert not kinds.is_live(blink, t) and not kinds.is_live(upper, t)  # no lid control yet
    t.rig = _Rig(bones=(EYE,), lid_eyes=(EYE,))
    assert kinds.is_live(blink, t) and kinds.is_live(upper, t)
    assert not kinds.is_live(Channel("lid", (5, "upper")), t)  # another eye without a control
    assert not kinds.is_live(Channel("lid", (4, "middle")), t)
    kind = kinds.KINDS["lid"]
    assert kind.normalize(140.0) == 100 and kind.normalize(-100.4) == -100 and kind.normalize(33.5) == 34
    assert kind.apply_all([(blink, 20.2), (upper, -250.0)], t)
    assert t.lid_calls == [{lc.BLINK: 20, (EYE, "upper"): -100}]
    assert not kind.apply_all([(blink, 19.6), (upper, -100.0)], t)  # unchanged: no call
    assert len(t.lid_calls) == 1
    assert kind.read(upper, t) == -100
    assert kinds.label(blink, t) == "Blinzeln"
    t.rig = _Rig(bones=(EYE,))
    assert kinds.label(upper, t) == "Oberlid L (Lid fehlt)"


def test_gaze_pair_is_applied_in_one_call_and_float():
    yaw, pitch = kinds.gaze_channels()
    t = _Targets(_Rig())
    assert kinds.is_live(yaw, t)
    t.eyes = False
    assert not kinds.is_live(yaw, t)
    t.eyes = True
    kind = kinds.KINDS["gaze"]
    assert kind.read(yaw, t) is None and kind.key_refusal(yaw, t)  # „Ruhe“: nothing to key
    assert kind.apply_all([(yaw, 12.25), (pitch, -3.5)], t)
    assert t.gaze_calls == [(12.25, -3.5)]  # one call, no rounding
    assert kind.key_refusal(pitch, t) is None and kind.read(pitch, t) == -3.5
    assert not kind.apply_all([(yaw, 12.25 + 1e-9), (pitch, -3.5)], t)  # within the tolerance: no call
    assert kind.apply_all([(pitch, 4.0)], t)  # an axis without a track keeps its angle
    assert t.gaze_calls[-1] == (12.25, 4.0)
    t.gaze = None
    assert kind.apply_all([(yaw, 5.0)], t) and t.gaze_calls[-1] == (5.0, 0.0)  # from „Ruhe“: the other axis 0
    assert not kinds.is_live(Channel("gaze", ("roll",)), t)


def test_morph_any_object_clamped_and_one_refresh():
    t = _Targets()
    head, tooth = ObjectId(7), ObjectId(9)
    t.objects = {head: ("Kopf", {3: "Smile", 5: "Frown"}), tooth: ("Zahn", {3: "Open"})}
    smile, frown, other = kinds.morph_channel(head, 3), kinds.morph_channel(head, 5), kinds.morph_channel(tooth, 3)
    assert smile == Channel("morph", (3,), object=head)
    assert all(kinds.is_live(c, t) for c in (smile, frown, other))
    assert not kinds.is_live(kinds.morph_channel(head, 4), t)  # no such target
    assert not kinds.is_live(kinds.morph_channel(ObjectId(8), 3), t)  # no such object
    assert not kinds.is_live(Channel("morph", (3,), object=None, dead_object=True), t)
    kind = kinds.KINDS["morph"]
    assert kind.apply_all([(smile, 250.0), (frown, -120.0), (other, 49.5)], t)
    assert t.morph_calls == [[(head, 3, 200), (head, 5, -100), (tooth, 3, 50)]]
    assert not kind.apply_all([(smile, 200.4)], t)
    assert kinds.label(smile, t) == "Morph ‚Smile‘ (Kopf)"
    del t.objects[head]
    assert kinds.label(smile, t) == "Morph Ziel 3 (Objekt fehlt)"
    assert kinds.label(Channel("morph", (3,), object=None, dead_object=True), t) == "Morph Ziel 3 (Objekt fehlt)"


def test_posing_kinds_decide_the_hold():
    t = _Targets(_Rig(bones=(EYE,), lid_eyes=(EYE,), jaws=(EYE,)))
    assert kinds.KINDS["jaw.open"].posing(kinds.jaw_channel(EYE), t)
    assert kinds.KINDS["lid"].posing(kinds.lid_channel(lc.BLINK), t)
    assert kinds.KINDS["gaze"].posing(kinds.gaze_channels()[0], t)
    assert not kinds.KINDS["gaze"].posing(kinds.gaze_channels()[0], _Targets(_Rig()))
    assert not kinds.KINDS["morph"].posing(kinds.morph_channel(ObjectId(1), 1), t)


@pytest.mark.parametrize("channel", [Channel("tail.wag", ("x",)), Channel("lid", ("wink",))])
def test_unknown_or_malformed_is_dead_with_a_label(channel):
    t = _Targets(_Rig(bones=(EYE,), lid_eyes=(EYE,)))
    assert not kinds.is_live(channel, t)
    assert kinds.label(channel, t)
