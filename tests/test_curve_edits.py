"""AD-053 §23.4 / AD-046 §18: bridge, smooth and clear a frame range - pure on samples and keys, in the evaluated value,
in the source text, across „Neu rechnen“, and as one Undo step each."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

import tests._bootstrap  # noqa: F401
from core import ObjectId
from core.animation import Animation, Channel, Key, SampledTrack, Track
from core.animation import MAX_SOURCE_BYTES as csrc_limit
from mirai.animation import layers as lay
from mirai.capture import compose, edits
from mirai.capture import source as csrc
from mirai.controllers import curve_edit as ce
from mirai.controllers.animation import StoredTrack

YAW, JAW = Channel("gaze", ("yaw",)), Channel("jaw.open", (1,))


def _source(**kw):
    return csrc.CaptureSource(**{"take_name": "t", "take_sha256": "a", "fps": 24.0, "start": 1, "frames": 9, **kw})


class _Control:
    """An animation controller's part that the tools use."""

    def __init__(self, animation):
        self.animation, self.said, self.pushed = animation, "", []
        self.services = SimpleNamespace(status=lambda text: setattr(self, "said", text))

    def commit(self, after, text):
        self.pushed.append(self.animation)
        self.animation = after
        return True

    def rows(self, layer_id=None):
        layers = [(l.id, l.name, l.samples or l.tracks) for l in self.animation.layers]
        return [StoredTrack(i, n, t, t.channel.kind, True) for i, n, ts in [*layers, (0, "Basis", self.animation.tracks)]
                for t in ts if layer_id in (None, i)]


@pytest.fixture()
def capture():
    samples = (SampledTrack(YAW, 1, (0, 1, 2, 30, -30, 5, 6, 7, 8)), SampledTrack(JAW, 1, (1,) * 4 + (9,) + (1,) * 4))
    animation = Animation(fps=24, start=1, end=9).with_new_layer("Aufnahme", "replace", samples=samples,
                                                                 source=_source().to_text())
    control = _Control(animation)
    return control, ce.CurveEdit(control)


def _shown(control, channel=YAW):
    return [lay.value_at(control.animation, channel, f, 0.0) for f in range(1, 10)]


def test_a_bridge_is_a_straight_line_and_the_recording_stays(capture):
    control, tool = capture
    row = control.rows()[0]
    assert tool.run([row], ce.CLEAR, 5, 4)  # dragged backwards
    assert _shown(control) == pytest.approx([0, 1, 2, 3, 4, 5, 6, 7, 8])
    assert control.animation.layers[0].samples == control.pushed[0].layers[0].samples and len(control.pushed) == 1
    assert _shown(control, JAW)[4] == 9  # the other curve
    row = control.rows()[0]
    assert tool.corrections(row) == ((4, 5, "bridge"),) and tool.values(row, [4, 4.5, 99]) == [3.0, 3.5, None]
    assert tool.run([row], ce.DISCARD)
    assert _shown(control)[3] == 30 and not tool.run(control.rows()[:1], ce.DISCARD)


def test_a_range_at_an_end_holds_and_the_whole_curve_is_not_a_range(capture):
    control, tool = capture
    assert tool.run(control.rows()[:1], ce.CLEAR, -20, 5)
    assert _shown(control)[:6] == [5] * 6
    assert not tool.run(control.rows()[:1], ce.CLEAR, -5, 50) and "nichts zu ändern" in control.said


def test_smoothing_has_no_step_at_its_ends_and_adds_up(capture):
    control, tool = capture
    before = _shown(control)
    assert tool.run(control.rows()[:1], ce.SMOOTH, 2, 8)
    once = _shown(control)
    assert (once[0], once[1], once[7], once[8]) == pytest.approx((before[0], before[1], before[7], before[8]))
    assert max(once) - min(once) < 0.5 * (max(before) - min(before))
    assert tool.run(control.rows()[:1], ce.SMOOTH, 2, 8)
    (entry,) = csrc.of(control.animation.layers[0]).edits
    assert entry[4] == pytest.approx(8 ** 0.5, abs=0.01)  # one wider entry, not two


def test_a_whole_layer_is_one_entry_and_one_curve_can_leave_it(capture):
    control, tool = capture
    assert tool.run(control.rows(1), ce.CLEAR, 4, 5)
    assert [e[0] for e in csrc.of(control.animation.layers[0]).edits] == ["*"]
    assert _shown(control, JAW) == [1] * 9 and _shown(control)[3] == 3
    assert tool.run(control.rows()[:1], ce.DISCARD)
    assert _shown(control)[3] == 30 and _shown(control, JAW) == [1] * 9
    assert not tool.corrections(control.rows()[0])
    assert tool.run(control.rows(1), ce.DISCARD) and csrc.of(control.animation.layers[0]).edits == ()


def test_the_source_keeps_them_and_only_the_same_take_does(capture):
    control, tool = capture
    tool.run(control.rows()[:1], ce.CLEAR, 4, 5)
    layer = control.animation.layers[0]
    src = csrc.of(layer)
    assert csrc.parse(src.to_text()) == src and src.edits
    plan = SimpleNamespace(samples=layer.samples, frames=9)
    again = compose.replace_capture(control.animation, layer.id, plan, _source(profile_sha256="neu"))
    assert csrc.of(again.layers[0]).edits == src.edits
    for other in ({"take_sha256": "b"}, {"start": 3}, {"fps": 30.0}):
        assert csrc.of(compose.replace_capture(control.animation, layer.id, plan, _source(**other)).layers[0]).edits == ()


def test_an_expression_takes_its_corrections_to_another_target():
    a, b = Channel("morph", (3,), object=ObjectId(1)), Channel("morph", (4,), object=ObjectId(1))
    assert edits.key_of(a, {3: "jawLeft"}) == edits.key_of(b, {4: "jawLeft"}) == "jawLeft"
    assert edits.key_of(Channel("expression", ("jawLeft",), object=ObjectId(1)), {}) == "jawLeft"
    assert edits.key_of(Channel("lid", (5, "blink")), {}) != edits.key_of(Channel("lid", (6, "blink")), {})


def test_too_many_entries_are_refused_with_a_way_out(capture):
    control, tool = capture
    row = control.rows()[0]
    layer = control.animation.layers[0]
    full, room = (), 0
    while room < csrc_limit - 20:
        full += (("gaze:yaw", "smooth", 100, 100 + len(full), 2.0),)
        room = len(_source(edits=full).to_text())
    control.animation = control.animation.with_layer(replace(layer, source=_source(edits=full).to_text()))
    assert not tool.run([row], ce.SMOOTH, 1, 9) and "verwerfen" in control.said
    assert csrc.of(control.animation.layers[0]).edits == full and not control.pushed


def test_keys_go_or_move_towards_their_neighbours():
    keys = tuple(Key(f, v) for f, v in ((1, 0), (5, 10), (9, 0), (13, 4)))
    control = _Control(Animation(fps=24, start=1, end=20, tracks=(Track(JAW, keys),)))
    tool = ce.CurveEdit(control)
    assert tool.run(control.rows(), ce.SMOOTH, 1, 13)
    assert [k.value for k in control.animation.tracks[0].keys] == [0, 5.0, pytest.approx(3.5), 4]
    assert tool.run(control.rows(), ce.CLEAR, 4, 10)
    assert [k.frame for k in control.animation.tracks[0].keys] == [1, 13]
    assert not tool.run(control.rows(), ce.CLEAR, 4, 10)
    assert tool.run(control.rows(), ce.CLEAR, 1, 20) and control.animation.tracks == ()
