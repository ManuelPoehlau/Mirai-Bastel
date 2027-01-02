"""Which face region a capture channel belongs to (AD-053 §5.4 „Region stumm schalten oder abschwächen“, §10: a region
= all its channels in one Undo step). Names and grouping `PROVISIONAL`; Latin-1 labels (the panel font).

Expressions by their ARKit stem (`brow…` Brauen, `cheek…` Wangen, `nose…` Nase, `mouth…` Mund); the controls by kind
(jaw → Kiefer, lid → Lider, gaze → Blick, side and height apart because the height is measured less reliably). The jaw is
its own region beside the mouth, so „Mund stumm“ keeps the jaw opening and both can be muted together. A morph channel's
expression is read from the capture layer's source (`CaptureSource.expressions`), because a LayerId alone does not say which expression it carries.
"""

from __future__ import annotations

from ..animation import channels as kinds

REGIONS: tuple[tuple[str, str], ...] = (
    ("brauen", "Brauen"), ("lider", "Lider"), ("blick", "Blick seitlich"),
    ("blickhoehe", "Blick hoch/runter"), ("wangen", "Wangen"), ("nase", "Nase"),
    ("mund", "Mund"), ("kiefer", "Kiefer"), ("kopf", "Kopf"),
)
LABELS = dict(REGIONS)


def of_expression(name: str) -> str | None:
    for stem, region in (("brow", "brauen"), ("cheek", "wangen"), ("nose", "nase"), ("mouth", "mund")):
        if name.startswith(stem):
            return region
    return None


def of_channel(channel, expressions: dict) -> str | None:
    """The region of `channel` in a capture layer whose source names `expressions` (LayerId -> name)."""
    kind = channel.kind
    if kind == kinds.JAW_OPEN:
        return "kiefer"
    if kind == kinds.HEAD:
        return "kopf"
    if kind == kinds.LID:
        return "lider"
    if kind == kinds.GAZE:
        return "blickhoehe" if channel.ref == (kinds.PITCH,) else "blick"
    if kind == kinds.EXPRESSION and channel.ref and isinstance(channel.ref[0], str):
        return of_expression(channel.ref[0])
    if kind == kinds.MORPH and channel.ref:
        name = expressions.get(int(channel.ref[0])) if isinstance(channel.ref[0], int) else None
        return None if name is None else of_expression(name)
    return None


def gain_key(channel, expressions: dict) -> str | None:
    """What a strength of its own belongs to (§23.2): the expression's name, for a control its region."""
    if channel.kind == kinds.EXPRESSION and channel.ref and isinstance(channel.ref[0], str):
        return channel.ref[0]
    if channel.kind == kinds.MORPH and channel.ref:
        return expressions.get(int(channel.ref[0])) if isinstance(channel.ref[0], int) else None
    return of_channel(channel, expressions)


def channels_of(layer, expressions: dict, region: str) -> tuple:
    """The layer's channels in `region`."""
    return tuple(c for c in layer.channels() if of_channel(c, expressions) == region)


def weight_of(layer, expressions: dict, region: str) -> float | None:
    """The region's weight in the layer (its channels agree) - None without channels; the lowest when they differ."""
    chans = channels_of(layer, expressions, region)
    if not chans:
        return None
    return min(layer.channel_weight(c) for c in chans)
