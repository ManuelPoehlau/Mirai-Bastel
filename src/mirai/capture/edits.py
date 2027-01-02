"""Corrections on a capture's curves (AD-053 §23.4): bridge or smooth a frame range of one curve.

The samples stay as recorded. A correction is one short entry in the layer's source (`CaptureSource.edits`) and is worked
in when the curve is read (`edited`), as the strengths are (§23.2). So „Neu rechnen“ of the same take keeps it and „Bearbeitungen
verwerfen“ needs no new calculation. It is named by the expression or control, not by the target: another Gollum target
for an expression takes its corrections along. Another take drops them (`compose.replace_capture`): its frames are
other pictures.

- **Bridge** („Überbrücken“): a straight line from the value before the range to the value after it; a range at one end
  of the take holds the other side's value.
- **Smooth** („Glätten“): a Gaussian of `amount` frames over the range. Where the curve goes on outside the range its
  two ends keep their values, so no step appears there.

Pure. Constants `PROVISIONAL`.
"""

from __future__ import annotations

from dataclasses import replace

from core.animation import SampledTrack

from ..animation import channels as kinds

BRIDGE, SMOOTH = "bridge", "smooth"
#: one curve goes back to the recording although a correction of every curve stays
RAW = "raw"
OPS = (BRIDGE, SMOOTH, RAW)
#: the key of a correction on every curve of the layer (one entry instead of fifty: the source text is limited)
ALL = "*"
#: „Glätten“: the Gaussian's width in frames, and the most a repeated smoothing can reach
SMOOTH_FRAMES, SMOOTH_MOST = 2.0, 60.0


def key_of(channel, expressions: dict) -> str:
    """The name a correction is kept under: the expression, else the control itself (one lid, one gaze direction)."""
    if channel.kind == kinds.EXPRESSION and channel.ref and isinstance(channel.ref[0], str):
        return channel.ref[0]
    if channel.kind == kinds.MORPH and channel.ref and isinstance(channel.ref[0], int):
        name = expressions.get(int(channel.ref[0]))
        if name is not None:
            return name
    return ":".join([channel.kind, *(str(part) for part in channel.ref)])


def own(edits, key: str) -> tuple:
    """The corrections that act on the curve `key`, in their order: its own and those of every curve (`ALL`), after the
    last `RAW`."""
    out: list = []
    for e in edits:
        if e[0] in (key, ALL):
            out = [] if e[1] == RAW else out + [e]
    return tuple(out)


def added(edits: tuple, key: str, op: str, first: int, last: int, amount: float = 0.0) -> tuple:
    """`edits` with one more on `key` (or `ALL`). Smoothing the same range again widens the last entry, a bridge drops
    what it covers."""
    if op not in (BRIDGE, SMOOTH) or last < first:
        raise ValueError(f"keine Bearbeitung: {op!r} {first}…{last}")
    edits = tuple(edits)
    if op == BRIDGE:
        edits = tuple(e for e in edits if e[1] == RAW or not (key in (e[0], ALL) and first <= e[2] and e[3] <= last))
        return edits + ((key, op, first, last, 0.0),)
    amount = min(max(float(amount), 0.0), SMOOTH_MOST)
    touching = [i for i, e in enumerate(edits) if key in (e[0], ALL) or e[0] == ALL]
    if touching and edits[touching[-1]][:4] == (key, op, first, last):
        i = touching[-1]
        wide = min((edits[i][4] ** 2 + amount ** 2) ** 0.5, SMOOTH_MOST)  # two Gaussians in a row are one wider one
        return edits[:i] + ((key, op, first, last, round(wide, 2)),) + edits[i + 1:]
    return edits + ((key, op, first, last, round(amount, 2)),)


def discarded(edits: tuple, key: str) -> tuple:
    """`edits` with nothing left on `key` (`ALL`: none at all)."""
    if key == ALL:
        return ()
    kept = tuple(e for e in edits if e[0] != key)
    return kept + ((key, RAW, 0, 0, 0.0),) if any(e[0] == ALL for e in kept) else kept


def apply(sample: SampledTrack, edits) -> SampledTrack:
    """`sample` with the corrections worked in, in their order (only those of this curve are passed)."""
    values = list(sample.values)
    for _key, op, first, last, amount in edits:
        a, b = max(first - sample.start, 0), min(last - sample.start, len(values) - 1)
        if a > b:
            continue
        if op == BRIDGE:
            _bridge(values, a, b)
        else:
            _smooth(values, a, b, amount)
    return replace(sample, values=tuple(values))


def _bridge(values: list, a: int, b: int) -> None:
    before = values[a - 1] if a > 0 else None
    after = values[b + 1] if b + 1 < len(values) else None
    if before is None and after is None:
        return
    before = after if before is None else before
    after = before if after is None else after
    for i in range(a, b + 1):
        values[i] = before + (after - before) * (i - a + 1) / (b - a + 2)


def _smooth(values: list, a: int, b: int, width: float) -> None:
    import numpy as np

    if width <= 0.0 or b - a < 2:
        return
    part = np.asarray(values[a:b + 1], dtype=float)
    reach = int(min(np.ceil(3.0 * width), 3.0 * SMOOTH_MOST))
    kernel = np.exp(-0.5 * (np.arange(-reach, reach + 1) / width) ** 2)
    out = np.convolve(np.pad(part, reach, mode="edge"), kernel / kernel.sum(), mode="valid")
    low = part[0] - out[0] if a > 0 else 0.0
    high = part[-1] - out[-1] if b + 1 < len(values) else 0.0
    out += np.linspace(low, high, len(out))
    values[a:b + 1] = out.tolist()


_cache: list = []  # [(layer, {channel: SampledTrack})], the newest last: read for every frame, a layer value never changes
_KEPT = 8


def edited(layer) -> dict:
    """{channel: its curve with the corrections} of a sampled layer; without any the samples themselves."""
    for known, out in _cache:
        if known is layer:
            return out
    from . import source as csrc

    src = csrc.of(layer) if layer.samples else None
    out = {s.channel: s for s in layer.samples}
    if isinstance(src, csrc.CaptureSource) and src.edits:
        for sample in layer.samples:
            mine = own(src.edits, key_of(sample.channel, src.expressions))
            if mine:
                out[sample.channel] = apply(sample, mine)
    _cache.append((layer, out))
    del _cache[:-_KEPT]
    return out
