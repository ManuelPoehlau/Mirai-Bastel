"""Layer-aware evaluation (AD-053 §5.4, §7): a channel's value at a frame from the base track and the layers above it.

Per channel: `v = base(t)` - the base track, or the kind's **rest value** when there is none (never the control's
current value, which would feed the previous frame back in; for the gaze 0° / 0° in mode „Ziel“, SO-1). Then per
layer in order, skipping muted layers and a sampled track outside its frames under `outside = "none"`:
`replace: v += W·(s − v)`, `add: v += W·a`, with `W = weight · channel_weight`. The kind clamps and rounds once, when it
applies the value (D4).

Keying a layer (SO-1.1): an additive layer stores `a = (desired − below) / W`, `below` being the base and the lower
layers at that frame, so the evaluated value is the desired one at any weight; a keyed replace layer stores
`below + (desired − below) / W`. Refused while the layer is muted or `W = 0`.

A sampled track holds one value per frame; between two frames (a fractional frame) it is linear. Pure: no
`Application`, no controls; the caller passes each channel kind's rest value.
"""

from __future__ import annotations

import math

from core.animation import Animation, AnimationLayer, Channel, SampledTrack

from . import curves

REPLACE, ADD = "replace", "add"


class _Index:
    """Per animation value: channel -> track / sample per layer, so a frame's evaluation does not scan tuples."""

    def __init__(self, animation: Animation) -> None:
        self.base = {t.channel: t for t in animation.tracks if not t.channel.dead_object}
        self.layers = []
        for layer in animation.layers:
            held = {t.channel: t for t in layer.tracks}
            held.update(_edited(layer))
            weights = dict(layer.channel_weights)
            self.layers.append((layer, held, weights, gains_of(layer)))


def _edited(layer: AnimationLayer) -> dict:
    """{channel: samples} with the artist's corrections (AD-053 §23.4)."""
    if not layer.samples:
        return {}
    from ..capture import edits

    return edits.edited(layer)


def gains_of(layer: AnimationLayer) -> dict:
    """{channel: factor} of a capture layer's strengths per expression (AD-053 §23.2), {} without any. The Core limits
    weights to 0...1, so more than 100 % is the app's own: it scales the samples, which stay as recorded."""
    if not layer.samples:
        return {}
    from ..capture import regions
    from ..capture import source as csrc

    src = csrc.of(layer)
    if not isinstance(src, csrc.CaptureSource) or not src.gains:
        return {}
    keyed = ((s.channel, src.gains.get(regions.gain_key(s.channel, src.expressions))) for s in layer.samples)
    return {channel: gain for channel, gain in keyed if gain is not None}


_last: list = [None, None]  # (animation, its index): a playing scene evaluates the same value every frame


def _index(animation: Animation) -> _Index:
    if _last[0] is not animation:
        _last[0], _last[1] = animation, _Index(animation)
    return _last[1]


def channels(animation: Animation | None) -> tuple[Channel, ...]:
    """Every channel the animation drives anywhere - the base tracks, then each layer's tracks and samples - once, in
    that order (dead-object channels may repeat, as in the Core)."""
    if animation is None:
        return ()
    out: list[Channel] = []
    seen: set[Channel] = set()
    for channel in [t.channel for t in animation.tracks] + [c for layer in animation.layers for c in layer.channels()]:
        if channel.dead_object:
            out.append(channel)
            continue
        if channel not in seen:
            seen.add(channel)
            out.append(channel)
    return tuple(out)


def has_data(animation: Animation | None, channel: Channel) -> bool:
    """The channel has a base track or a layer track / samples (whether or not a layer is muted)."""
    if animation is None:
        return False
    if animation.track(channel) is not None:
        return True
    return any(layer.track(channel) is not None or layer.sample(channel) is not None for layer in animation.layers)


def sample_at(sample: SampledTrack, frame: float, outside: str) -> float | None:
    """The sampled value at `frame` (linear between two frames); outside its frames None (`"none"`) or the first /
    last value (`"hold"`)."""
    values = sample.values
    i = frame - sample.start
    last = len(values) - 1
    if i < 0 or i > last:
        if outside != "hold":
            return None
        return values[0] if i < 0 else values[last]
    lo = int(math.floor(i))
    if lo == i or lo >= last:
        return values[lo]
    t = i - lo
    return values[lo] + (values[lo + 1] - values[lo]) * t


def layer_value(layer: AnimationLayer, channel: Channel, frame: float) -> float | None:
    """What `layer` holds for `channel` at `frame` (its keys' curve, its samples), None = no effect there."""
    track = layer.track(channel)
    if track is not None:
        return curves.evaluate(track.keys, frame)
    sample = _edited(layer).get(channel)
    if sample is not None:
        value = sample_at(sample, frame, layer.outside)
        return None if value is None else value * gains_of(layer).get(channel, 1.0)
    return None


def layer_weight(layer: AnimationLayer, channel: Channel) -> float:
    """`W = weight · channel_weight`; 0 while muted."""
    return 0.0 if layer.muted else layer.weight * layer.channel_weight(channel)


def value_at(animation: Animation, channel: Channel, frame: float, rest: float, below: int | None = None) -> float:
    """The channel's value at `frame` (module docstring); `below`: only the base and the layers under that layer id
    (what a key in that layer is measured against)."""
    index = _index(animation)
    track = index.base.get(channel)
    v = curves.evaluate(track.keys, frame) if track is not None else float(rest)
    for layer, held, weights, gains in index.layers:
        if below is not None and layer.id == below:
            break
        if layer.muted:
            continue
        item = held.get(channel)
        if item is None:
            continue
        w = layer.weight * weights.get(channel, 1.0)
        if w == 0.0:
            continue
        if isinstance(item, SampledTrack):
            s = sample_at(item, frame, layer.outside)
            if s is None:
                continue
            if gains:
                s *= gains.get(channel, 1.0)
        else:
            s = curves.evaluate(item.keys, frame)
        v = v + w * (s - v) if layer.mode == REPLACE else v + w * s
    return v


def key_value(layer: AnimationLayer, channel: Channel, desired: float, below: float) -> float:
    """What a key in `layer` stores so the layer gives `desired` over `below` (module docstring). `ValueError` while the
    layer is muted or its weight for the channel is 0."""
    w = layer_weight(layer, channel)
    if w <= 0.0:
        raise ValueError("Ebene stumm oder Stärke 0")
    if layer.mode == REPLACE:
        return below + (desired - below) / w
    return (desired - below) / w


def key_refusal(layer: AnimationLayer, channel: Channel) -> str | None:
    """Why `layer` cannot take a key on `channel` now (None = it can)."""
    if layer.samples:
        return f"„{layer.name}“ ist eine Aufnahme-Ebene (nur lesen)"
    if layer.muted:
        return f"„{layer.name}“ ist stumm geschaltet"
    if layer_weight(layer, channel) == 0.0:
        return f"„{layer.name}“ hat hier die Stärke 0"
    return None
