"""The capture layer's document changes as pure functions (AD-053 §5.4, §10): import, re-solve, re-take, a second take,
and converting an expression channel when its Gollum target is bound. Each result is pushed by the caller as **one**
`AnimationCommand`.

- **Import** (no capture layer for this take yet): a new replace layer „Aufnahme“ with the take's samples
  (`outside = "none"`, so a second take elsewhere leaves this one's frames alone, SO-1.2) and an empty additive hand
  layer above it (`AnimationController.with_hand_layer`). A scene without animation gets one at the import fps; the
  range grows to the take's last frame, never shrinks.
- **Re-solve** (the same take, P-7): the capture layer's samples and source are replaced in place - its id, name,
  weight, mute and channel weights stay, the hand layer stays valid. A channel the layer did not have before takes the
  strength of its region, so „Mund stumm“ still means the whole mouth.
- **Re-take** (another take): the same replacement; the old hand layer stays and is now „aus früherer Aufnahme“ (its
  source names the old take), a new hand layer is added on top (SO-1.3).
- **Binding** (SO-1.5): an `expression (name,)` sample on the head becomes `morph (layer_id,)`; its channel weight
  moves with it; the source's `expressions` learns the name. A layer that already has that morph channel keeps the
  expression channel as it is (two expressions on one target) until „Neu rechnen“ mixes the two (`importer.plan`).
- **Another target, or none** (§21.3): an expression that already drives a target moves its curve to the new one, and
  the hand layer made on this capture moves its keys along; without a target (``None``) the curve waits as an
  `expression (name,)` sample again and the keys stay where they are.
"""

from __future__ import annotations

from dataclasses import replace

from core.animation import Animation, Channel

from ..animation import channels as kinds
from . import regions
from . import source as csrc

CAPTURE_NAME = "Aufnahme"


def _free_name(animation: Animation, base: str) -> str:
    taken = {layer.name for layer in animation.layers}
    name, k = base, 2
    while name in taken:
        name, k = f"{base} {k}", k + 1
    return name


def _covering(animation: Animation, last: int) -> Animation:
    return animation if animation.end >= last else animation.with_settings(end=last)


def new_capture(animation: Animation | None, plan, source: csrc.CaptureSource) -> tuple[Animation, int]:
    """`animation` (None = none yet) with a new capture layer on top; -> (animation, the layer's id)."""
    last = source.start + plan.frames - 1
    if animation is None:
        animation = Animation(fps=source.fps, start=min(1, source.start), end=max(last, source.start))
    layer_id = animation.next_layer_id
    animation = animation.with_new_layer(_free_name(animation, CAPTURE_NAME), "replace", samples=plan.samples,
                                         source=source.to_text())
    return _covering(animation, last), layer_id


def replace_capture(animation: Animation, layer_id: int, plan, source: csrc.CaptureSource) -> Animation:
    """The capture layer's samples and source replaced in place (re-solve, re-take)."""
    layer = animation.layer(layer_id)
    if layer is None:
        raise ValueError(f"keine Ebene {layer_id}")
    old = csrc.of(layer)
    if isinstance(old, csrc.CaptureSource):
        source = replace(source, muted_regions=dict(old.muted_regions), gains=dict(old.gains))
        same = ((o.take_sha256, o.fps, o.start, o.offset_s) for o in (old, source))
        if next(same) == next(same):  # the same frames show the same pictures
            source = replace(source, edits=old.edits)
    after = replace(layer, samples=plan.samples, source=source.to_text())
    if isinstance(old, csrc.CaptureSource):
        before = set(layer.channels())
        for channel in after.channels():
            region = None if channel in before else regions.of_channel(channel, source.expressions)
            weight = None if region is None else regions.weight_of(layer, old.expressions, region)
            if weight is not None and weight != 1.0:
                after = after.with_channel_weight(channel, weight)
    return _covering(animation.with_layer(after), source.start + plan.frames - 1)


def convert_expressions(animation: Animation | None, head, bound: dict) -> Animation | None:
    """Every capture layer's curves on `head` follow the targets `bound` names (name -> LayerId, None = no target any
    more; module docstring): `expression (name,)` samples become morph samples, and a curve on an earlier target of the
    name moves to the new one."""
    if animation is None or head is None or not bound:
        return animation
    for layer, src in csrc.capture_layers(animation):
        expressions = dict(src.expressions)
        channels = {s.channel for s in layer.samples}
        moved: dict = {}  # channel -> channel
        for name, layer_id in bound.items():
            waiting = Channel(kinds.EXPRESSION, (name,), object=head)
            target = None if layer_id is None else kinds.morph_channel(head, layer_id)
            old_id = next((lid for lid, n in expressions.items() if n == name), None)
            old = None if old_id is None else kinds.morph_channel(head, _layer_id(old_id))
            if old is not None and old in channels:
                if old == target:
                    continue
                expressions.pop(old_id)
            elif waiting in channels:
                old = waiting
            else:
                continue
            if target is None or target in channels:
                target = waiting
            if target == old:
                continue
            moved[old] = target
            channels = (channels - {old}) | {target}
            if target != waiting:
                expressions[int(layer_id)] = name
        if not moved:
            continue
        animation = animation.with_layer(replace(
            layer, samples=tuple(replace(s, channel=moved.get(s.channel, s.channel)) for s in layer.samples),
            channel_weights=tuple((moved.get(c, c), w) for c, w in layer.channel_weights),
            source=replace(src, expressions=expressions).to_text()))
        keys = {a: b for a, b in moved.items() if a.kind == kinds.MORPH and b.kind == kinds.MORPH}
        for hand in animation.layers:
            hs = csrc.of(hand)
            if not keys or not isinstance(hs, csrc.HandSource) or hs.capture_layer != layer.id:
                continue
            taken = set(hand.channels())
            step = {a: b for a, b in keys.items() if a in taken and b not in taken}
            if step:
                animation = animation.with_layer(replace(
                    hand, tracks=tuple(replace(t, channel=step.get(t.channel, t.channel)) for t in hand.tracks),
                    channel_weights=tuple((step.get(c, c), w) for c, w in hand.channel_weights)))
    return animation


def _layer_id(value: int):
    from core.ids import LayerId

    return LayerId(int(value))


def unbound_names(animation: Animation | None) -> tuple[str, ...]:
    """The expressions every capture layer still holds without a Gollum target (sorted, once)."""
    names = set()
    for layer, _src in csrc.capture_layers(animation):
        for sample in layer.samples:
            c: Channel = sample.channel
            if c.kind == kinds.EXPRESSION and c.ref and isinstance(c.ref[0], str):
                names.add(c.ref[0])
    return tuple(sorted(names))
