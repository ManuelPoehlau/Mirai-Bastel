"""Where a layer came from (AD-053 §5.4): the app's versioned JSON in `AnimationLayer.source`, `mirai-capture-source/1`.

The Core stores the text and never reads it. This module writes and reads it; text it cannot read means „Herkunft
unbekannt“ and never stops evaluation (DEVCHAT-001 SO-1): `parse` returns None then.

- **Capture layer:** the take (file name and SHA-256 of its ``.facemesh.npz``), the animation frame of the take's time 0
  (`start`), the video offset in seconds, **the fps used at import** (the scene's rate can change later; the samples
  then no longer match the video, and the panel says so), the performer profile's content hash and name, the
  vocabulary, the solve settings, the video it was imported beside (name and size: a cheap identity, `PROVISIONAL`),
  which expression each morph channel carries (`expressions`, LayerId -> name: the region of a channel, AD-053 §5.4
  region mute) and the strength a muted region goes back to (`muted_regions`, optional), the strength
  per expression (`gains`, optional) and the corrections on its curves (`edits`, optional, `capture.edits`). No
  ObjectIds: the file renumbers objects on load and this text is not remapped.
- **Hand layer:** the capture layer it sits on (by layer id) and the take its keys were made on. A hand layer whose
  capture layer now holds another take is „aus früherer Aufnahme“ (P-7): kept, shown, no new keys.
"""

from __future__ import annotations

import functools
import json
from dataclasses import dataclass, field

SCHEMA = "mirai-capture-source/1"
CAPTURE, HAND = "capture", "hand"
MAX_GAIN = 2.0  # `PROVISIONAL`


@dataclass(frozen=True)
class CaptureSource:
    take_name: str
    take_sha256: str
    fps: float
    start: int
    frames: int = 0  # animation frames the take covers
    offset_s: float = 0.0
    profile_name: str = ""
    profile_sha256: str = ""
    vocabulary: str = ""
    settings: dict = field(default_factory=dict)
    video_name: str = ""
    video_bytes: int = 0
    expressions: dict = field(default_factory=dict)  # int LayerId -> expression name
    muted_regions: dict = field(default_factory=dict)  # region key -> its strength (0…1) before „stumm“
    gains: dict = field(default_factory=dict)  # `regions.gain_key` -> factor 0…`MAX_GAIN` on the samples (§23.2)
    edits: tuple = ()  # ((`edits.key_of`, op, first frame, last frame, amount), …) in their order (§23.4)

    role = CAPTURE

    def to_text(self) -> str:
        raw = {"schema": SCHEMA, "role": CAPTURE, "take": {"name": self.take_name, "sha256": self.take_sha256},
               "fps": self.fps, "start": self.start, "frames": self.frames, "offset_s": self.offset_s,
               "profile": {"name": self.profile_name, "sha256": self.profile_sha256}, "vocabulary": self.vocabulary,
               "settings": dict(self.settings), "video": {"name": self.video_name, "bytes": self.video_bytes},
               "expressions": {str(int(k)): v for k, v in sorted(self.expressions.items())}}
        if self.muted_regions:
            raw["muted_regions"] = {str(k): float(v) for k, v in sorted(self.muted_regions.items())}
        if self.gains:
            raw["gains"] = {str(k): round(float(v), 3) for k, v in sorted(self.gains.items())}
        if self.edits:
            raw["edits"] = [list(e) for e in self.edits]
        return json.dumps(raw, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


@dataclass(frozen=True)
class HandSource:
    capture_layer: int
    take_sha256: str
    take_name: str = ""

    role = HAND

    def to_text(self) -> str:
        raw = {"schema": SCHEMA, "role": HAND, "capture_layer": int(self.capture_layer),
               "take": {"name": self.take_name, "sha256": self.take_sha256}}
        return json.dumps(raw, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def parse(text: str):
    """The layer's source, None when the text is empty or unreadable („Herkunft unbekannt“). Cached by text: the
    panels' per-frame readers (`earlier_take`, the key layer) ask for it often. The result is shared: never mutate its
    dicts."""
    if not text:
        return None
    return _parse(text)


@functools.lru_cache(maxsize=128)
def _parse(text: str):
    try:
        raw = json.loads(text)
        if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
            return None
        take = raw.get("take") or {}
        if raw.get("role") == HAND:
            return HandSource(int(raw["capture_layer"]), str(take.get("sha256", "")), str(take.get("name", "")))
        if raw.get("role") != CAPTURE:
            return None
        profile, video = raw.get("profile") or {}, raw.get("video") or {}
        expressions = {int(k): str(v) for k, v in (raw.get("expressions") or {}).items()}
        settings = raw.get("settings") or {}
        muted = {str(k): min(max(float(v), 0.0), 1.0) for k, v in (raw.get("muted_regions") or {}).items()}
        gains = {str(k): min(max(float(v), 0.0), MAX_GAIN) for k, v in (raw.get("gains") or {}).items()}
        edits = tuple((str(k), str(op), int(a), int(b), float(amount)) for k, op, a, b, amount in raw.get("edits") or ()
                      if op in ("bridge", "smooth", "raw"))
        return CaptureSource(
            take_name=str(take.get("name", "")), take_sha256=str(take.get("sha256", "")), fps=float(raw["fps"]),
            start=int(raw["start"]), frames=int(raw.get("frames", 0)), offset_s=float(raw.get("offset_s", 0.0)),
            profile_name=str(profile.get("name", "")), profile_sha256=str(profile.get("sha256", "")),
            vocabulary=str(raw.get("vocabulary", "")), settings=dict(settings) if isinstance(settings, dict) else {},
            video_name=str(video.get("name", "")), video_bytes=int(video.get("bytes", 0)), expressions=expressions,
            muted_regions=muted, gains=gains, edits=edits)
    except (ValueError, TypeError, KeyError, AttributeError):
        return None


def of(layer):
    return parse(layer.source)


def capture_layers(animation) -> tuple:
    """`(layer, CaptureSource)` of every capture layer (a sampled layer whose source reads as a capture)."""
    if animation is None:
        return ()
    out = []
    for layer in animation.layers:
        src = of(layer)
        if isinstance(src, CaptureSource):
            out.append((layer, src))
    return tuple(out)


def earlier_take(animation, layer) -> bool:
    """A hand layer „aus früherer Aufnahme“ (P-7): its capture layer exists and now holds another take."""
    src = of(layer)
    if not isinstance(src, HandSource) or animation is None:
        return False
    capture = animation.layer(src.capture_layer)
    csrc = None if capture is None else of(capture)
    return isinstance(csrc, CaptureSource) and csrc.take_sha256 != src.take_sha256
