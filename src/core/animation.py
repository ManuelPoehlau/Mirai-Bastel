"""Animation data: keys on control values (AD-046 §3-§5, CORE_V1_FREEZE §7.1 2026-12-05).

Data only, like `Rig`: the Core holds an immutable, validated value so the history can swap a before / after value
(the app's `AnimationCommand`) and the file can be validated and version-gated. Evaluation, playback, the current frame
and what a channel kind means live in `src/mirai` (`mirai.animation`, AD-046 §7). Names `PROVISIONAL`.

- `Key` (frozen): `frame` (int, not bool; may lie outside `start…end`, E4: kept and held, never clipped), `value`
  (finite float; ints converted; never clamped here - the app's kinds clamp and round when applying, D4) and `interp`
  (`"linear"` or `"smooth"`, ruling the segment from this key to the next; the last key's is kept but unused).
- `Channel` (frozen): which control value a track drives - `kind` (a non-empty string the Core does not interpret;
  unknown kinds are kept, D7), `ref` (ints / non-empty strings, no bools, at most `MAX_REF_ITEMS`; BoneIds and LayerIds
  keep their values across a load, so they are plain ints) and `object` (the only typed reference, an `ObjectId` or
  None, because a load renumbers objects). `dead_object` marks a channel whose object was gone at load (E3, §3.4): its
  `object` is None and it never drives anything. Identity is the whole value.
- `Track` (frozen): a channel and at least one key, frames strictly increasing.
- `Animation` (frozen): `fps` (finite, `0 < fps <= MAX_FPS`), `start <= end` (ints), `loop` (bool, E2) and the tracks
  in insertion order. Channels are unique, except dead-object channels: two morph tracks of two different deleted
  objects can meet on one `(kind, ref, None)` after a load, and both are kept (D7: never drop silently).
  `Animation()` without tracks is valid and is kept when the last track goes, so fps and range survive.
- The Core never checks a channel against the rig or the objects (§3.4): a track of a deleted bone, target or object
  stays and the app marks it dead. `remapped` maps the `object` references through a load's `{file id -> new id}`;
  an id not in the map becomes a dead-object channel, never a guess.

Layers (AD-053 §5.4, format 24, CORE_V1_FREEZE §7.1 2026-12-28): `Animation.tracks` keeps its exact meaning as the
**base**; `Animation.layers` are evaluated in order above it (by the app, never here).
- `SampledTrack` (frozen): a channel, the animation frame of its first value (`start`) and one finite value per frame
  (ints converted, `-0.0` normalized, at most `MAX_SAMPLES`). A capture's weights, one per frame, are far smaller and
  faster to read this way than as keys (AD-053 §12.2).
- `AnimationLayer` (frozen): a stable `id` (never reused: `Animation.next_layer_id`; the app names layers and their
  files by it), a display `name`, `mode` (`"replace"` | `"add"`), `weight` and per-channel `channel_weights` (0…1,
  default 1, an entry of 1 is never stored), `muted`, `outside` (`"none"` | `"hold"`: what a sampled track does
  outside its frames) and either keyed `tracks` (a hand layer) or `samples` (a capture layer, read-only by
  construction: it takes no keys) - never both. `source` is the app's versioned JSON text (≤ `MAX_SOURCE_BYTES`),
  opaque to the Core like `kind`.
- Channels are unique per layer (in `tracks`, `samples` and `channel_weights` each), except dead-object channels, as in
  the base. `remapped` maps every `object` of the base, the layers' tracks, samples and channel weights by the same
  rule.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, replace

from .ids import ObjectId

#: Interpolations a build can evaluate (D3). An unknown one makes the value invalid (§3.2).
INTERPOLATIONS = ("linear", "smooth")
#: The default interpolation of a new key (`PROVISIONAL`, §3.2).
DEFAULT_INTERP = "smooth"
#: Upper bound of `Animation.fps` (`PROVISIONAL`, §3.1).
MAX_FPS = 240.0
#: Most items in `Channel.ref` (`PROVISIONAL`, §3.3).
MAX_REF_ITEMS = 4
#: Layer modes (AD-053 §5.4): a replace layer pulls the value below towards its own, an add layer adds to it.
LAYER_MODES = ("replace", "add")
#: What a sampled track does outside its frames (AD-053 §5.4, SO-1.2): no effect, or its first / last value held.
OUTSIDE_MODES = ("none", "hold")
#: Most values of one sampled track (`PROVISIONAL`: 2.5 h at 24 fps, AD-053 §5.4).
MAX_SAMPLES = 216_000
#: Longest `AnimationLayer.source` in UTF-8 bytes (AD-053 §5.4).
MAX_SOURCE_BYTES = 4096

_UNSET = object()


def _int(value: object, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{what} muss eine ganze Zahl sein: {value!r}")
    return int(value)


def _finite(value: object, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{what} muss eine Zahl sein: {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{what} muss endlich sein: {value!r}")
    return number


def _flag(value: object, what: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{what} muss true oder false sein: {value!r}")
    return value


def _exact_keys(raw: object, what: str, required: tuple[str, ...], optional: tuple[str, ...] = ()) -> dict:
    if not isinstance(raw, dict):
        raise ValueError(f"{what} muss ein Objekt sein: {raw!r}")
    unknown = sorted(set(raw) - set(required) - set(optional))
    missing = [key for key in required if key not in raw]
    if unknown or missing:
        raise ValueError(f"{what}: fehlende Schlüssel {missing} oder unbekannte {unknown}: {raw!r}")
    return raw


@dataclass(frozen=True)
class Key:
    """One key: the value at `frame`, and how the segment to the next key is interpolated (§3.2)."""

    frame: int
    value: float
    interp: str = DEFAULT_INTERP

    def __post_init__(self) -> None:
        object.__setattr__(self, "frame", _int(self.frame, "key.frame"))
        object.__setattr__(self, "value", _finite(self.value, "key.value"))
        if self.interp not in INTERPOLATIONS:
            raise ValueError(f"key.interp muss eins von {INTERPOLATIONS} sein: {self.interp!r}")

    def to_list(self) -> list:
        return [self.frame, self.value, self.interp]

    @classmethod
    def from_list(cls, raw: object) -> "Key":
        if not isinstance(raw, list) or len(raw) != 3:
            raise ValueError(f"key muss [frame, value, interp] sein: {raw!r}")
        frame, value, interp = raw
        if not isinstance(interp, str):
            raise ValueError(f"key.interp muss ein Text sein: {interp!r}")
        return cls(frame=frame, value=value, interp=interp)


@dataclass(frozen=True)
class Channel:
    """Which control value a track drives (§3.3). The Core does not interpret `kind` or `ref`."""

    kind: str
    ref: tuple[int | str, ...] = ()
    object: ObjectId | None = None
    dead_object: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.kind, str) or not self.kind:
            raise ValueError(f"channel.kind muss ein nicht leerer Text sein: {self.kind!r}")
        try:
            ref = tuple(self.ref)  # type: ignore[arg-type]
        except TypeError:
            raise ValueError(f"channel.ref muss eine Liste sein: {self.ref!r}") from None
        if len(ref) > MAX_REF_ITEMS:
            raise ValueError(f"channel.ref hat höchstens {MAX_REF_ITEMS} Einträge: {ref!r}")
        for item in ref:
            if isinstance(item, bool) or not isinstance(item, (int, str)) or item == "":
                raise ValueError(f"channel.ref enthält ganze Zahlen oder nicht leere Texte: {ref!r}")
        object.__setattr__(self, "ref", tuple(int(item) if isinstance(item, int) else item for item in ref))
        if self.object is not None and not isinstance(self.object, ObjectId):
            raise ValueError(f"channel.object muss eine ObjectId oder None sein: {self.object!r}")
        _flag(self.dead_object, "channel.dead_object")
        if self.dead_object and self.object is not None:
            raise ValueError("channel.dead_object nur ohne object")

    def to_dict(self) -> dict:
        raw: dict = {"kind": self.kind, "ref": list(self.ref)}
        if self.object is not None:
            raw["object"] = int(self.object)
        if self.dead_object:
            raw["dead_object"] = True
        return raw


@dataclass(frozen=True)
class Track:
    """A channel and its keys, strictly increasing by frame, at least one (§3.2)."""

    channel: Channel
    keys: tuple[Key, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.channel, Channel):
            raise ValueError(f"track.channel muss ein Channel sein: {self.channel!r}")
        keys = tuple(self.keys)
        if not keys:
            raise ValueError("track braucht mindestens einen Key")
        if not all(isinstance(key, Key) for key in keys):
            raise ValueError(f"track.keys müssen Keys sein: {keys!r}")
        if any(a.frame >= b.frame for a, b in zip(keys, keys[1:])):
            raise ValueError(f"track.keys müssen nach Bild streng steigen: {[key.frame for key in keys]}")
        object.__setattr__(self, "keys", keys)

    def key_at(self, frame: int) -> Key | None:
        for key in self.keys:
            if key.frame == frame:
                return key
        return None

    def to_dict(self) -> dict:
        raw = self.channel.to_dict()
        raw["keys"] = [key.to_list() for key in self.keys]
        return raw

    @classmethod
    def from_dict(cls, raw: object) -> "Track":
        raw = _exact_keys(raw, "track", ("kind", "ref", "keys"), ("object", "dead_object"))
        channel = _channel_from(raw, "track")
        if not isinstance(raw["keys"], list):
            raise ValueError(f"track.keys muss eine Liste sein: {raw['keys']!r}")
        return cls(channel=channel, keys=tuple(Key.from_list(key) for key in raw["keys"]))


def _channel_from(raw: dict, what: str) -> Channel:
    """The channel part of a track / sampled track / channel weight entry (keys already checked by `_exact_keys`)."""
    if not isinstance(raw["ref"], list):
        raise ValueError(f"{what}.ref muss eine Liste sein: {raw['ref']!r}")
    if "object" in raw and raw["object"] is None:
        raise ValueError(f"{what}.object fehlt als Schlüssel, nicht als null")
    obj = None if "object" not in raw else ObjectId(_int(raw["object"], f"{what}.object"))
    if "dead_object" in raw and raw["dead_object"] is not True:
        raise ValueError(f"{what}.dead_object steht nur als true: {raw['dead_object']!r}")
    return Channel(kind=raw["kind"], ref=tuple(raw["ref"]), object=obj, dead_object="dead_object" in raw)


def _remap_channel(channel: Channel, new_ids: Mapping[ObjectId, ObjectId]) -> Channel:
    """§3.4, E3: an `object` through a load's id map; an id not in it becomes a dead-object channel, never a guess."""
    if channel.object is None:
        return channel
    new = new_ids.get(channel.object)
    return (replace(channel, object=None, dead_object=True) if new is None
            else replace(channel, object=ObjectId(int(new))))


def _unique_channels(channels, what: str) -> None:
    """Channels unique, except dead-object channels: two deleted objects may meet on one dead channel after a load and
    both are kept (D7)."""
    seen: set[Channel] = set()
    for channel in channels:
        if channel.dead_object:
            continue
        if channel in seen:
            raise ValueError(f"{what}: Kanal doppelt: {channel!r}")
        seen.add(channel)


def _sample_value(value: object, what: str) -> float:
    number = _finite(value, what)
    return 0.0 if number == 0.0 else number  # -0.0 normalized: a value is compared, never its sign of zero


def _number_text(value: float) -> float | int:
    """A whole sampled value as an int in the file (whole percent is the common case, AD-053 §12.2): 42 instead of
    42.0; read back as the same float."""
    return int(value) if value.is_integer() and abs(value) < 2 ** 53 else value


@dataclass(frozen=True)
class SampledTrack:
    """A channel's value on every frame from `start` (AD-053 §5.4): `values[i]` belongs to frame `start + i`. How the
    app reads it between and outside its frames is the app's (linear in between; `AnimationLayer.outside`)."""

    channel: Channel
    start: int
    values: tuple[float, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.channel, Channel):
            raise ValueError(f"sample.channel muss ein Channel sein: {self.channel!r}")
        object.__setattr__(self, "start", _int(self.start, "sample.start"))
        try:
            values = tuple(self.values)  # type: ignore[arg-type]
        except TypeError:
            raise ValueError(f"sample.values muss eine Liste sein: {self.values!r}") from None
        if not values:
            raise ValueError("sample braucht mindestens einen Wert")
        if len(values) > MAX_SAMPLES:
            raise ValueError(f"sample: höchstens {MAX_SAMPLES} Werte, nicht {len(values)}")
        object.__setattr__(self, "values", tuple(_sample_value(v, "sample.value") for v in values))

    @property
    def end(self) -> int:
        """The frame of the last value."""
        return self.start + len(self.values) - 1

    def to_dict(self) -> dict:
        raw = self.channel.to_dict()
        raw["start"] = self.start
        raw["values"] = [_number_text(v) for v in self.values]
        return raw

    @classmethod
    def from_dict(cls, raw: object) -> "SampledTrack":
        raw = _exact_keys(raw, "sample", ("kind", "ref", "start", "values"), ("object", "dead_object"))
        channel = _channel_from(raw, "sample")
        if not isinstance(raw["values"], list):
            raise ValueError(f"sample.values muss eine Liste sein: {type(raw['values']).__name__}")
        return cls(channel=channel, start=raw["start"], values=tuple(raw["values"]))


def _weight(value: object, what: str) -> float:
    number = _finite(value, what)
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{what} muss in [0, 1] liegen: {value!r}")
    return 0.0 if number == 0.0 else number


@dataclass(frozen=True)
class AnimationLayer:
    """One layer above the base (module docstring, AD-053 §5.4). Every update returns a new value."""

    id: int
    name: str
    mode: str
    weight: float = 1.0
    muted: bool = False
    outside: str = "none"
    tracks: tuple[Track, ...] = ()
    samples: tuple[SampledTrack, ...] = ()
    channel_weights: tuple[tuple[Channel, float], ...] = ()
    source: str = ""

    def __post_init__(self) -> None:
        layer_id = _int(self.id, "layer.id")
        if layer_id < 1:
            raise ValueError(f"layer.id muss ab 1 zählen: {self.id!r}")
        object.__setattr__(self, "id", layer_id)
        if not isinstance(self.name, str):
            raise ValueError(f"layer.name muss ein Text sein: {self.name!r}")
        if self.mode not in LAYER_MODES:
            raise ValueError(f"layer.mode muss eins von {LAYER_MODES} sein: {self.mode!r}")
        object.__setattr__(self, "weight", _weight(self.weight, "layer.weight"))
        _flag(self.muted, "layer.muted")
        if self.outside not in OUTSIDE_MODES:
            raise ValueError(f"layer.outside muss eins von {OUTSIDE_MODES} sein: {self.outside!r}")
        tracks, samples = tuple(self.tracks), tuple(self.samples)
        if not all(isinstance(track, Track) for track in tracks):
            raise ValueError(f"layer.tracks müssen Tracks sein: {tracks!r}")
        if not all(isinstance(sample, SampledTrack) for sample in samples):
            raise ValueError(f"layer.samples müssen SampledTracks sein: {samples!r}")
        if tracks and samples:
            raise ValueError("eine Ebene hat Keys oder abgetastete Werte, nie beides")
        _unique_channels((track.channel for track in tracks), "layer.tracks")
        _unique_channels((sample.channel for sample in samples), "layer.samples")
        weights = []
        for item in tuple(self.channel_weights):
            if not isinstance(item, tuple) or len(item) != 2 or not isinstance(item[0], Channel):
                raise ValueError(f"layer.channel_weights: (Channel, Gewicht) erwartet: {item!r}")
            weights.append((item[0], _weight(item[1], "layer.channel_weight")))
        _unique_channels((channel for channel, _ in weights), "layer.channel_weights")
        if not isinstance(self.source, str):
            raise ValueError(f"layer.source muss ein Text sein: {self.source!r}")
        if len(self.source.encode("utf-8")) > MAX_SOURCE_BYTES:
            raise ValueError(f"layer.source: höchstens {MAX_SOURCE_BYTES} Bytes")
        object.__setattr__(self, "tracks", tracks)
        object.__setattr__(self, "samples", samples)
        object.__setattr__(self, "channel_weights", tuple(weights))

    # -- queries ----------------------------------------------------------------------------------------------------

    @property
    def sampled(self) -> bool:
        """A capture layer: it holds sampled values and takes no keys."""
        return bool(self.samples)

    def track(self, channel: Channel) -> Track | None:
        for track in self.tracks:
            if track.channel == channel:
                return track
        return None

    def sample(self, channel: Channel) -> SampledTrack | None:
        for sample in self.samples:
            if sample.channel == channel:
                return sample
        return None

    def channel_weight(self, channel: Channel) -> float:
        for other, weight in self.channel_weights:
            if other == channel:
                return weight
        return 1.0

    def channels(self) -> tuple[Channel, ...]:
        """The channels this layer drives (its tracks or its samples), in their order."""
        return tuple(t.channel for t in self.tracks) + tuple(s.channel for s in self.samples)

    # -- pure updates -----------------------------------------------------------------------------------------------

    def with_key(self, channel: Channel, key: Key) -> "AnimationLayer":
        """Insert `key`, or replace the key at its frame; creates the track (appended). A sampled layer refuses."""
        if self.samples:
            raise ValueError("eine Aufnahme-Ebene nimmt keine Keys")
        if channel.dead_object:
            raise ValueError("ein Kanal ohne Objekt nimmt keine Keys")
        if not isinstance(key, Key):
            raise ValueError(f"erwartet ein Key: {key!r}")
        track = self.track(channel)
        if track is None:
            return replace(self, tracks=self.tracks + (Track(channel, (key,)),))
        keys = tuple(sorted([k for k in track.keys if k.frame != key.frame] + [key], key=lambda k: k.frame))
        index = self.tracks.index(track)
        return replace(self, tracks=self.tracks[:index] + (Track(channel, keys),) + self.tracks[index + 1:])

    def without_key(self, channel: Channel, frame: int) -> "AnimationLayer":
        """Remove the key at `frame`; a track whose last key goes is removed entirely (D2)."""
        track = self.track(channel)
        if track is None or track.key_at(frame) is None:
            raise ValueError(f"kein Key bei Bild {frame!r} auf {channel!r}")
        index = self.tracks.index(track)
        keys = tuple(key for key in track.keys if key.frame != frame)
        middle = (Track(channel, keys),) if keys else ()
        return replace(self, tracks=self.tracks[:index] + middle + self.tracks[index + 1:])

    def with_channel_weight(self, channel: Channel, weight: float) -> "AnimationLayer":
        """A channel's weight (0…1); 1 removes the entry (the default is never stored)."""
        weight = _weight(weight, "layer.channel_weight")
        rest = tuple(item for item in self.channel_weights if item[0] != channel)
        if weight == 1.0:
            return replace(self, channel_weights=rest)
        index = next((i for i, item in enumerate(self.channel_weights) if item[0] == channel), None)
        if index is None:
            return replace(self, channel_weights=rest + ((channel, weight),))
        items = list(self.channel_weights)
        items[index] = (channel, weight)
        return replace(self, channel_weights=tuple(items))

    def remapped(self, new_ids: Mapping[ObjectId, ObjectId]) -> "AnimationLayer":
        """`Animation.remapped`'s rule for the layer's tracks, samples and channel weights."""
        tracks = tuple(Track(_remap_channel(t.channel, new_ids), t.keys) for t in self.tracks)
        samples = tuple(SampledTrack(_remap_channel(s.channel, new_ids), s.start, s.values) for s in self.samples)
        weights = tuple((_remap_channel(c, new_ids), w) for c, w in self.channel_weights)
        return replace(self, tracks=tracks, samples=samples, channel_weights=weights)

    # -- file -------------------------------------------------------------------------------------------------------

    def to_dict(self) -> dict:
        weights = []
        for channel, weight in self.channel_weights:
            raw = channel.to_dict()
            raw["weight"] = weight
            weights.append(raw)
        return {
            "id": self.id,
            "name": self.name,
            "mode": self.mode,
            "weight": self.weight,
            "muted": self.muted,
            "outside": self.outside,
            "tracks": [track.to_dict() for track in self.tracks],
            "samples": [sample.to_dict() for sample in self.samples],
            "channel_weights": weights,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, raw: object) -> "AnimationLayer":
        raw = _exact_keys(raw, "layer", ("id", "name", "mode", "weight", "muted", "outside", "tracks", "samples",
                                         "channel_weights", "source"))
        for name in ("tracks", "samples", "channel_weights"):
            if not isinstance(raw[name], list):
                raise ValueError(f"layer.{name} muss eine Liste sein: {raw[name]!r}")
        weights = []
        for entry in raw["channel_weights"]:
            entry = _exact_keys(entry, "layer.channel_weight", ("kind", "ref", "weight"), ("object", "dead_object"))
            weights.append((_channel_from(entry, "layer.channel_weight"), entry["weight"]))
        return cls(id=raw["id"], name=raw["name"], mode=raw["mode"], weight=raw["weight"], muted=raw["muted"],
                   outside=raw["outside"], tracks=tuple(Track.from_dict(t) for t in raw["tracks"]),
                   samples=tuple(SampledTrack.from_dict(s) for s in raw["samples"]),
                   channel_weights=tuple(weights), source=raw["source"])


@dataclass(frozen=True)
class Animation:
    """The scene's animation (module docstring, AD-046 §3.1). Every update returns a new value."""

    fps: float = 24.0
    start: int = 1
    end: int = 48
    loop: bool = False
    tracks: tuple[Track, ...] = ()
    layers: tuple[AnimationLayer, ...] = ()
    next_layer_id: int = 1

    def __post_init__(self) -> None:
        fps = _finite(self.fps, "animation.fps")
        if not 0.0 < fps <= MAX_FPS:
            raise ValueError(f"animation.fps muss in (0, {MAX_FPS:g}] liegen: {self.fps!r}")
        object.__setattr__(self, "fps", fps)
        start = _int(self.start, "animation.start")
        end = _int(self.end, "animation.end")
        if start > end:
            raise ValueError(f"animation.start {start} liegt nach end {end}")
        _flag(self.loop, "animation.loop")
        tracks = tuple(self.tracks)
        if not all(isinstance(track, Track) for track in tracks):
            raise ValueError(f"animation.tracks müssen Tracks sein: {tracks!r}")
        _unique_channels((track.channel for track in tracks), "animation")
        object.__setattr__(self, "tracks", tracks)
        next_id = _int(self.next_layer_id, "animation.next_layer_id")
        if next_id < 1:
            raise ValueError(f"animation.next_layer_id muss ab 1 zählen: {self.next_layer_id!r}")
        layers = tuple(self.layers)
        if not all(isinstance(layer, AnimationLayer) for layer in layers):
            raise ValueError(f"animation.layers müssen AnimationLayers sein: {layers!r}")
        ids = [layer.id for layer in layers]
        if len(set(ids)) != len(ids):
            raise ValueError(f"animation.layers: Ebenen-ID doppelt: {ids}")
        if any(layer_id >= next_id for layer_id in ids):
            raise ValueError(f"animation.layers: Ebenen-ID ab next_layer_id {next_id}: {ids}")
        object.__setattr__(self, "layers", layers)

    # -- queries ----------------------------------------------------------------------------------------------------

    def track(self, channel: Channel) -> Track | None:
        for track in self.tracks:
            if track.channel == channel:
                return track
        return None

    def layer(self, layer_id: int) -> AnimationLayer | None:
        for layer in self.layers:
            if layer.id == layer_id:
                return layer
        return None

    # -- pure updates -----------------------------------------------------------------------------------------------

    def with_key(self, channel: Channel, key: Key) -> "Animation":
        """Insert `key`, or replace the key at its frame; creates the track (appended) when needed."""
        if channel.dead_object:
            raise ValueError("ein Kanal ohne Objekt nimmt keine Keys")
        if not isinstance(key, Key):
            raise ValueError(f"erwartet ein Key: {key!r}")
        track = self.track(channel)
        if track is None:
            return replace(self, tracks=self.tracks + (Track(channel, (key,)),))
        keys = tuple(sorted([k for k in track.keys if k.frame != key.frame] + [key], key=lambda k: k.frame))
        return self._replace_track(track, Track(channel, keys))

    def without_key(self, channel: Channel, frame: int) -> "Animation":
        """Remove the key at `frame`; a track whose last key goes is removed entirely (D2)."""
        track = self.track(channel)
        if track is None or track.key_at(frame) is None:
            raise ValueError(f"kein Key bei Bild {frame!r} auf {channel!r}")
        keys = tuple(key for key in track.keys if key.frame != frame)
        if not keys:
            return self.without_track(channel)
        return self._replace_track(track, Track(channel, keys))

    def without_track(self, channel: Channel) -> "Animation":
        """Remove the (first) track of `channel`."""
        track = self.track(channel)
        if track is None:
            raise ValueError(f"kein Track auf {channel!r}")
        index = self.tracks.index(track)
        return replace(self, tracks=self.tracks[:index] + self.tracks[index + 1:])

    def with_settings(self, *, fps: object = _UNSET, start: object = _UNSET, end: object = _UNSET,
                      loop: object = _UNSET) -> "Animation":
        changes = {name: value for name, value in (("fps", fps), ("start", start), ("end", end), ("loop", loop))
                   if value is not _UNSET}
        return replace(self, **changes)

    def with_new_layer(self, name: str, mode: str, **fields) -> "Animation":
        """A new layer on top, with the next free id (`next_layer_id` before the call; ids are never reused)."""
        layer = AnimationLayer(id=self.next_layer_id, name=name, mode=mode, **fields)
        return replace(self, layers=self.layers + (layer,), next_layer_id=self.next_layer_id + 1)

    def with_layer(self, layer: AnimationLayer) -> "Animation":
        """Replace the layer of the same id in place (an id this animation has; a new one: `with_new_layer`)."""
        if not isinstance(layer, AnimationLayer):
            raise ValueError(f"erwartet eine AnimationLayer: {layer!r}")
        old = self.layer(layer.id)
        if old is None:
            raise ValueError(f"keine Ebene {layer.id!r}")
        index = self.layers.index(old)
        return replace(self, layers=self.layers[:index] + (layer,) + self.layers[index + 1:])

    def without_layer(self, layer_id: int) -> "Animation":
        """Remove a layer; its id stays used (`next_layer_id` unchanged)."""
        old = self.layer(layer_id)
        if old is None:
            raise ValueError(f"keine Ebene {layer_id!r}")
        index = self.layers.index(old)
        return replace(self, layers=self.layers[:index] + self.layers[index + 1:])

    def remapped(self, new_ids: Mapping[ObjectId, ObjectId]) -> "Animation":
        """Map every channel's `object` through a load's `{file id -> new id}` (§3.4, E3): an id not in the map
        becomes a dead-object channel (object None), never a guess; dead and object-free channels stay as they are.
        The layers' tracks, samples and channel weights follow the same rule (AD-053 §5.4)."""
        tracks = []
        for track in self.tracks:
            channel = _remap_channel(track.channel, new_ids)
            tracks.append(track if channel == track.channel else Track(channel, track.keys))
        return replace(self, tracks=tuple(tracks), layers=tuple(layer.remapped(new_ids) for layer in self.layers))

    def _replace_track(self, old: Track, new: Track) -> "Animation":
        index = self.tracks.index(old)
        return replace(self, tracks=self.tracks[:index] + (new,) + self.tracks[index + 1:])

    # -- file -------------------------------------------------------------------------------------------------------

    @property
    def has_layers(self) -> bool:
        """Layer data to write (format 24): a layer, or an id that was ever given out (never reused)."""
        return self.next_layer_id > 1

    def to_dict(self) -> dict:
        raw = {
            "fps": self.fps,
            "start": self.start,
            "end": self.end,
            "loop": self.loop,
            "tracks": [track.to_dict() for track in self.tracks],
        }
        if self.has_layers:  # else the AD-046 shape, character for character
            raw["layers"] = [layer.to_dict() for layer in self.layers]
            raw["next_layer_id"] = self.next_layer_id
        return raw

    @classmethod
    def from_dict(cls, raw: object) -> "Animation":
        raw = _exact_keys(raw, "animation", ("fps", "start", "end", "loop", "tracks"), ("layers", "next_layer_id"))
        if not isinstance(raw["tracks"], list):
            raise ValueError(f"animation.tracks muss eine Liste sein: {raw['tracks']!r}")
        if ("layers" in raw) != ("next_layer_id" in raw):
            raise ValueError("animation: \"layers\" und \"next_layer_id\" stehen nur zusammen")
        layers: tuple[AnimationLayer, ...] = ()
        next_id = 1
        if "layers" in raw:
            if not isinstance(raw["layers"], list):
                raise ValueError(f"animation.layers muss eine Liste sein: {raw['layers']!r}")
            layers = tuple(AnimationLayer.from_dict(layer) for layer in raw["layers"])
            next_id = _int(raw["next_layer_id"], "animation.next_layer_id")
            if next_id < 2:
                raise ValueError(f"animation.next_layer_id steht nur ab 2 in der Datei: {next_id}")
        return cls(fps=raw["fps"], start=raw["start"], end=raw["end"], loop=raw["loop"],
                   tracks=tuple(Track.from_dict(track) for track in raw["tracks"]), layers=layers,
                   next_layer_id=next_id)
