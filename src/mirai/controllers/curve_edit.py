"""Curve tools of the timeline's track list (AD-046 §18, AD-053 §23.4): bridge, clear, smooth a frame range of stored
tracks. One Undo step per call. A capture's samples stay as recorded (`mirai.capture.edits`); a keyed track's keys change.
Names and texts `PROVISIONAL`."""

from __future__ import annotations

from dataclasses import replace

from core.animation import SampledTrack, Track

from ..animation import curves
from ..animation import layers as lay
from ..capture import edits
from ..capture import source as csrc
from .animation import BASE

CLEAR, SMOOTH, DISCARD = "clear", "smooth", "discard"
LABELS = {CLEAR: "Bildbereich löschen", SMOOTH: "Glätten", DISCARD: "Bearbeitungen verwerfen"}
#: how far „Glätten“ moves a key towards the line between its neighbours
KEY_SMOOTH = 0.5
TEXT_FULL = "zu viele Bearbeitungen in dieser Ebene; erst einige verwerfen"


def smoothed_keys(keys: tuple, first: int, last: int) -> tuple:
    """`keys` with every value inside first…last moved towards its neighbours' line; the curve's two ends stay."""
    out = list(keys)
    for i in range(1, len(keys) - 1):
        left, key, right = keys[i - 1:i + 2]
        if not first <= key.frame <= last:
            continue
        t = (key.frame - left.frame) / (right.frame - left.frame)
        line = left.value + (right.value - left.value) * t
        out[i] = replace(key, value=key.value + KEY_SMOOTH * (line - key.value))
    return tuple(out)


class CurveEdit:
    def __init__(self, animation_controller) -> None:
        self.control = animation_controller

    def _layer(self, row):
        animation = self.control.animation
        return None if animation is None or row.layer_id == BASE else animation.layer(row.layer_id)

    def values(self, row, frames, recorded: bool = False) -> list:
        """The row's own curve at `frames` with strengths and corrections (not mixed with other
        layers; `recorded`: without the corrections); None = no value."""
        if not isinstance(row.track, SampledTrack):
            return [curves.evaluate(row.track.keys, f) for f in frames]
        layer = self._layer(row)
        if layer is None:
            return [None for _ in frames]
        sample = row.track if recorded else edits.edited(layer).get(row.track.channel, row.track)
        gain = lay.gains_of(layer).get(row.track.channel, 1.0)
        shown = (lay.sample_at(sample, f, layer.outside) for f in frames)
        return [None if v is None else v * gain for v in shown]

    def corrections(self, row) -> tuple:
        """The `(first, last, op)` of a capture curve's corrections."""
        layer = self._layer(row)
        src = None if layer is None or not layer.samples else csrc.of(layer)
        if not isinstance(src, csrc.CaptureSource):
            return ()
        key = edits.key_of(row.track.channel, src.expressions)
        return tuple((e[2], e[3], e[1]) for e in edits.own(src.edits, key))

    def run(self, rows, action: str, first: int = 0, last: int = 0) -> bool:
        """`CLEAR` / `SMOOTH` on first…last, `DISCARD` of all corrections, for every row in one Undo step."""
        control, status = self.control, self.control.services.status
        label = LABELS[action]
        before = control.animation
        if before is None:
            return False
        first, last = sorted((int(first), int(last)))
        after, hit = before, []
        captured: dict = {}  # layer id -> its rows: a whole layer is one entry in its source
        for row in rows:
            if isinstance(row.track, SampledTrack):
                captured.setdefault(row.layer_id, []).append(row)
                continue
            changed = self._keyed(after, row, action, first, last)
            if changed is not None and changed != after:
                after = changed
                hit.append(row)
        for held in captured.values():
            try:
                changed = self._captured(after, held, action, first, last)
            except ValueError:  # the Core limits the source text
                status(f"{label}: {TEXT_FULL}")
                return False
            if changed is not None and changed != after:
                after = changed
                hit.extend(held)
        if not hit:
            status(f"{label}: " + ("keine Bearbeitung" if action == DISCARD else
                                   f"in Bild {first} bis {last} nichts zu ändern"))
            return False
        what = f"{hit[0].label} ({hit[0].layer_name})" if len(hit) == 1 else f"{len(hit)} Spuren"
        text = f"{label}: {what}" + ("" if action == DISCARD else f", Bild {first} bis {last}")
        if not control.commit(after, text):
            return False
        status(f"{text} (Strg+Z nimmt es zurück)")
        return True

    def _captured(self, animation, rows, action, first, last):
        layer = animation.layer(rows[0].layer_id)
        src = None if layer is None else csrc.of(layer)
        rows = [row for row in rows if layer is not None and row.track in layer.samples]
        if not isinstance(src, csrc.CaptureSource) or not rows:
            return None
        keys = [edits.ALL] if len(rows) == len(layer.samples) else list(
            dict.fromkeys(edits.key_of(row.track.channel, src.expressions) for row in rows))
        start, end = min(row.track.start for row in rows), max(row.track.end for row in rows)
        a, b = max(first, start), min(last, end)
        if action != DISCARD and (a > b or (action == CLEAR and (a, b) == (start, end))):
            return None  # the whole curve: „Spur löschen“
        kept = src.edits
        for key in keys:
            if action == DISCARD:
                kept = edits.discarded(kept, key) if edits.own(kept, key) or key == edits.ALL else kept
            else:
                kept = edits.added(kept, key, edits.BRIDGE if action == CLEAR else edits.SMOOTH, a, b,
                                   edits.SMOOTH_FRAMES)
        return animation.with_layer(replace(layer, source=replace(src, edits=kept).to_text()))

    @staticmethod
    def _keyed(animation, row, action, first, last):
        layer = None if row.layer_id == BASE else animation.layer(row.layer_id)
        tracks = animation.tracks if row.layer_id == BASE else () if layer is None else layer.tracks
        if action == DISCARD or row.track not in tracks:
            return None
        keys = row.track.keys
        keys = tuple(k for k in keys if not first <= k.frame <= last) if action == CLEAR else (
            smoothed_keys(keys, first, last))
        new = [] if not keys else [Track(row.track.channel, keys)]
        i = tracks.index(row.track)
        tracks = tracks[:i] + tuple(new) + tracks[i + 1:]
        return replace(animation, tracks=tracks) if layer is None else animation.with_layer(replace(layer, tracks=tracks))
