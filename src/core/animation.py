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
        if not isinstance(raw["ref"], list):
            raise ValueError(f"track.ref muss eine Liste sein: {raw['ref']!r}")
        if "object" in raw and raw["object"] is None:
            raise ValueError("track.object fehlt als Schlüssel, nicht als null")
        obj = None if "object" not in raw else ObjectId(_int(raw["object"], "track.object"))
        if "dead_object" in raw and raw["dead_object"] is not True:
            raise ValueError(f"track.dead_object steht nur als true: {raw['dead_object']!r}")
        channel = Channel(kind=raw["kind"], ref=tuple(raw["ref"]), object=obj, dead_object="dead_object" in raw)
        if not isinstance(raw["keys"], list):
            raise ValueError(f"track.keys muss eine Liste sein: {raw['keys']!r}")
        return cls(channel=channel, keys=tuple(Key.from_list(key) for key in raw["keys"]))


@dataclass(frozen=True)
class Animation:
    """The scene's animation (module docstring, AD-046 §3.1). Every update returns a new value."""

    fps: float = 24.0
    start: int = 1
    end: int = 48
    loop: bool = False
    tracks: tuple[Track, ...] = ()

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
        seen: set[Channel] = set()
        for track in tracks:
            if track.channel.dead_object:
                continue  # two deleted objects may meet on one dead channel after a load; both are kept (D7)
            if track.channel in seen:
                raise ValueError(f"animation: Kanal doppelt: {track.channel!r}")
            seen.add(track.channel)
        object.__setattr__(self, "tracks", tracks)

    # -- queries ----------------------------------------------------------------------------------------------------

    def track(self, channel: Channel) -> Track | None:
        for track in self.tracks:
            if track.channel == channel:
                return track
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

    def remapped(self, new_ids: Mapping[ObjectId, ObjectId]) -> "Animation":
        """Map every channel's `object` through a load's `{file id -> new id}` (§3.4, E3): an id not in the map
        becomes a dead-object channel (object None), never a guess; dead and object-free channels stay as they are."""
        tracks = []
        for track in self.tracks:
            channel = track.channel
            if channel.object is not None:
                new = new_ids.get(channel.object)
                channel = (replace(channel, object=None, dead_object=True) if new is None
                           else replace(channel, object=ObjectId(int(new))))
            tracks.append(track if channel == track.channel else Track(channel, track.keys))
        return replace(self, tracks=tuple(tracks))

    def _replace_track(self, old: Track, new: Track) -> "Animation":
        index = self.tracks.index(old)
        return replace(self, tracks=self.tracks[:index] + (new,) + self.tracks[index + 1:])

    # -- file -------------------------------------------------------------------------------------------------------

    def to_dict(self) -> dict:
        return {
            "fps": self.fps,
            "start": self.start,
            "end": self.end,
            "loop": self.loop,
            "tracks": [track.to_dict() for track in self.tracks],
        }

    @classmethod
    def from_dict(cls, raw: object) -> "Animation":
        raw = _exact_keys(raw, "animation", ("fps", "start", "end", "loop", "tracks"))
        if not isinstance(raw["tracks"], list):
            raise ValueError(f"animation.tracks muss eine Liste sein: {raw['tracks']!r}")
        return cls(fps=raw["fps"], start=raw["start"], end=raw["end"], loop=raw["loop"],
                   tracks=tuple(Track.from_dict(track) for track in raw["tracks"]))
