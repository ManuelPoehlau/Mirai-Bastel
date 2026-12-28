"""The capture layer's document changes as pure functions (AD-053 §5.4, §10): import, re-solve, re-take, a second take,
and converting an expression channel when its Gollum target is bound. Each result is pushed by the caller as **one**
`AnimationCommand`.

- **Import** (no capture layer for this take yet): a new replace layer „Aufnahme“ with the take's samples
  (`outside = "none"`, so a second take elsewhere leaves this one's frames alone, SO-1.2) and an empty additive hand
  layer above it (`AnimationController.with_hand_layer`). A scene without animation gets one at the import fps; the
  range grows to the take's last frame, never shrinks.
- **Re-solve** (the same take, P-7): the capture layer's samples and source are replaced in place - its id, name,
  weight, mute and channel weights stay, the hand layer stays valid.
- **Re-take** (another take): the same replacement; the old hand layer stays and is now „aus früherer Aufnahme“ (its
  source names the old take), a new hand layer is added on top (SO-1.3).
- **Binding** (SO-1.5): an `expression (name,)` sample on the head becomes `morph (layer_id,)`; its channel weight
  moves with it; the source's `expressions` learns the name. A layer that already has that morph channel keeps the
  expression channel as it is (two expressions on one target).
"""

from __future__ import annotations

from dataclasses import replace

from core.animation import Animation, Channel, SampledTrack

from ..animation import channels as kinds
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
    animation = animation.with_layer(replace(layer, samples=plan.samples, source=source.to_text()))
    return _covering(animation, source.start + plan.frames - 1)


def convert_expressions(animation: Animation | None, head, bound: dict) -> Animation | None:
    """Every capture layer's `expression (name,)` samples on `head` whose name `bound` names (name -> LayerId) become
    morph samples on that target (module docstring)."""
    if animation is None or head is None or not bound:
        return animation
    for layer, src in csrc.capture_layers(animation):
        samples = list(layer.samples)
        weights = list(layer.channel_weights)
        expressions = dict(src.expressions)
        changed = False
        present = {s.channel for s in samples}
        for i, sample in enumerate(samples):
            channel = sample.channel
            if channel.kind != kinds.EXPRESSION or channel.object != head or not channel.ref:
                continue
            name = channel.ref[0]
            layer_id = bound.get(name)
            if layer_id is None:
                continue
            morph = kinds.morph_channel(head, layer_id)
            if morph in present:
                continue
            samples[i] = SampledTrack(morph, sample.start, sample.values)
            present.add(morph)
            weights = [(morph if c == channel else c, w) for c, w in weights]
            expressions[int(layer_id)] = name
            changed = True
        if changed:
            source = replace(src, expressions=expressions).to_text()
            animation = animation.with_layer(replace(layer, samples=tuple(samples), channel_weights=tuple(weights),
                                                     source=source))
    return animation


def unbound_names(animation: Animation | None) -> tuple[str, ...]:
    """The expressions every capture layer still holds without a Gollum target (sorted, once)."""
    names = set()
    for layer, _src in csrc.capture_layers(animation):
        for sample in layer.samples:
            c: Channel = sample.channel
            if c.kind == kinds.EXPRESSION and c.ref and isinstance(c.ref[0], str):
                names.add(c.ref[0])
    return tuple(sorted(names))
