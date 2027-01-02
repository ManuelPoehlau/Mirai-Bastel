"""The animation controller (AD-046 §7 / §12.2): the current frame, playback and the key edits. Names `PROVISIONAL`.

- **Document vs view.** The keys are the Core's `Scene.animation` (AD-046 §3); every key edit, track delete and
  settings change is one History entry (`AnimationCommand`, a frozen-value swap like `RigCommand`). The current frame,
  play / pause, scrubbing and the values the evaluator writes are view state and never reach History (§6).
- **Evaluation** is direct and deterministic (`mirai.animation.curves`): only on a frame change, after a key edit and
  after Undo / Redo; idle, the tick costs one bool check. Live tracks are applied in kind order (jaw → lids → morph →
  gaze) through the controls' own setters; dead tracks (unknown kind, missing object or control) are skipped (D7).
- **D2.** No auto-key: a manual slider change sets the current value only, the next frame change re-evaluates; the
  diamond keys explicitly. A manual change of an animated control while playing pauses playback (`manual_edit`).
- **D8.** Real-time playback with frame skipping: frame = the frame play started at + floor(elapsed · fps); at the end
  it stops (or wraps with `loop`, E2).
- **D12.** Playback is refused while a morph target's editing view is open, and pauses if one opens.
- **Beside the Weight Room** (Manu 2026-12-16): the timeline scrubs and plays while the room is open - the jaw and the
  lids move, so the painted deformation can be checked (`SkeletonController._busy_reason`). During a stroke time stands
  (its surface is frozen at the press) and goes on after the release.
- **C1 surface retention** (decision 11, RESULTS_REST_CROSS_REFERENCE_PC_2026-12-05): while the timeline drives the
  frame (play, scrub, step, jump) and a live posing track exists, the skin stage keeps its posed surfaces at rest
  (`hold_surfaces(True)`), so a 0 % crossing costs a posed step, not a rebuild. The same for keyed morph weights
  (§14.1, measured §15): the morph stage keeps the mix of every object with a live morph track at 0 % (`hold_morph`).
  Released (`PROVISIONAL` rule) by the first modelling step, when no live posing or morph track remains, and by a new
  scene.
- **Layers** (AD-053 §5.4, §7, slice 3): `Animation.tracks` is the base; the layers above it are evaluated per channel
  (`mirai.animation.layers`) - every reader below is layer-aware (`evaluate`, `live_posing`, `live_morph_objects`,
  `key_state`, `track_rows`, `manual_edit`), so a scene with only a capture layer plays and gets the C1 hold. The
  diamond keys the **key layer** (`key_layer`): the layer chosen in the panel (view state, `set_active_layer`), else
  the topmost hand layer that is not „aus früherer Aufnahme“, else the base; with a capture layer but no usable hand
  layer, the first key makes a new hand layer in the same Undo step (P-7). In an additive layer a key stores
  `(desired − below) / W`; keying is refused while the layer is muted or its weight is 0 (SO-1.1). Layer weight, mute,
  channel / region weights and deleting a layer are one `AnimationCommand` each.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Optional

from core.animation import DEFAULT_INTERP, Animation, AnimationLayer, Channel, Key, SampledTrack, Track

from ..animation import channels as kinds
from ..animation import layers as lay
from ..capture import source as csrc

#: `key_state` values (D2's three visible states plus D7's dead track).
KEYED, ANIMATED, MODIFIED, DEAD, NONE = "keyed", "animated", "modified", "dead", "none"
#: `set_active_layer(BASE)`: the diamond keys the base even when layers exist
BASE = 0
BASE_NAME = "Basis"
#: the name of a hand layer the app makes (`PROVISIONAL`)
HAND_NAME = "Hand"

TEXT_MORPH_VIEW = "Abspielen: nicht, während ein Morph-Ziel bearbeitet wird"
#: kinds whose values pose the rig (the skin stage shows them): they decide the skin stage's C1 hold (§14.1: the gaze
#: only while it drives eye bones, `GazeKind.posing`). Morph weights hold the morph stage instead (`hold_morph`): a
#: 0 ↔ non-zero weight rebuilt the mix surface (§15).
POSING_KINDS = (kinds.HEAD, kinds.JAW_OPEN, kinds.LID, kinds.GAZE)


@dataclass(frozen=True)
class StoredTrack:
    """One stored track for the track list (AD-046 §16). `layer_id` is `BASE` for the base. `track` (an immutable
    value) names what a delete removes: two dead tracks can share a channel, and a list drawn before another edit must
    not hit a different track."""

    layer_id: int
    layer_name: str
    track: Track | SampledTrack
    label: str
    live: bool

    @property
    def frames(self) -> tuple[int, ...]:
        """The key frames; empty for a sampled (capture) track, which has values but no keys."""
        return () if isinstance(self.track, SampledTrack) else tuple(key.frame for key in self.track.keys)


class AnimationCommand:
    """A change of `Scene.animation` as one History entry: before / after (both immutable values or None)."""

    def __init__(self, scene, before: Optional[Animation], after: Optional[Animation], description: str) -> None:
        self.scene = scene
        self.before = before
        self.after = after
        self.description = description

    def undo(self) -> None:
        self.scene.animation = self.before

    def redo(self) -> None:
        self.scene.animation = self.after


class AnimationController:
    """Module docstring. `targets` is the kinds' window onto the app (`mirai.animation.channels`) plus
    `morph_view_open() -> bool`; wired by the `Application`, so this controller imports no other."""

    def __init__(self, services, targets) -> None:
        self.services = services
        self.targets = targets
        self.frame: int = Animation().start
        self.playing: bool = False
        #: True while the evaluator applies values (a set from inside is not a manual edit, D2)
        self.evaluating: bool = False
        #: the C1 surface hold (module docstring); wired to the skin stage by the app
        self.hold_surfaces: Callable[[bool], None] = lambda on: None
        #: the C1 hold of the morph stage (§14.1, measured §15): the objects whose mix stays shown at 0 %
        self.hold_morph: Callable[[frozenset], None] = lambda objects: None
        #: AD-045 §4 (slice 3): the objects with a target that follows a live lid / jaw source - held with the skin
        #: stage, since a keyed jaw or lid drives their weight through 0 % too (wired to the morph provider)
        self.driven_objects: Callable[[], frozenset] = frozenset
        self.held: bool = False
        #: the layer the panel chose for keys (view state, never History): a layer id, `BASE`, or None = the rule in
        #: the module docstring
        self.active_layer_id: Optional[int] = None
        #: AD-053 §24 (trial): the controls a live performer moves now -> the value each had before; None = not live
        self.live_before: Optional[dict] = None
        self._origin = self.frame
        self._elapsed = 0.0

    # -- reading -------------------------------------------------------------------------------------------------------

    @property
    def animation(self) -> Optional[Animation]:
        return self.services.scene.animation

    def settings(self) -> Animation:
        """The scene's animation, or the defaults when it has none (fps, range and loop are read from it)."""
        animation = self.animation
        return Animation() if animation is None else animation

    def track(self, channel: Channel):
        """The base track of `channel` (None = none)."""
        animation = self.animation
        return None if animation is None else animation.track(channel)

    def _rest(self, channel: Channel) -> float:
        kind = kinds.kind_of(channel)
        return 0.0 if kind is None else float(kind.rest)

    def value(self, channel: Channel, frame=None) -> float:
        """The channel's evaluated value (base and layers, before the kind's clamp and rounding) at `frame` (default the
        current one)."""
        animation = self.animation
        frame = self.frame if frame is None else frame
        if animation is None:
            return self._rest(channel)
        return lay.value_at(animation, channel, frame, self._rest(channel))

    def key_layer(self) -> Optional[AnimationLayer]:
        """The layer the diamond keys now; None = the base (module docstring)."""
        animation = self.animation
        if animation is None or not animation.layers or self.active_layer_id == BASE:
            return None
        if self.active_layer_id is not None:
            chosen = animation.layer(self.active_layer_id)
            if chosen is not None and self.layer_usable(chosen):
                return chosen
        for layer in reversed(animation.layers):
            if self.layer_usable(layer):
                return layer
        return None

    def layer_usable(self, layer: AnimationLayer) -> bool:
        """A layer that can take keys: keyed (not a capture), not „aus früherer Aufnahme“ (P-7)."""
        return not layer.samples and not csrc.earlier_take(self.animation, layer)

    def _key_track(self, channel: Channel):
        layer = self.key_layer()
        if layer is not None:
            return layer.track(channel)
        return self.track(channel)

    def key_frames(self, channel: Channel) -> tuple[int, ...]:
        """The frames of the keys the diamond edits (the key layer's, else the base's)."""
        track = self._key_track(channel)
        return () if track is None else tuple(key.frame for key in track.keys)

    def animated(self, channel: Channel) -> bool:
        """The channel has a base track or layer data (AD-053 §5.4)."""
        return lay.has_data(self.animation, channel)

    def key_state(self, channel: Channel) -> str:
        """`keyed` (a key of the key layer at this frame, the control shows its value) · `animated` (data, no key here,
        the control shows the evaluated value) · `modified` (the control differs from it here) · `dead` (data that is
        not evaluated, D7) · `none` (no data)."""
        if not self.animated(channel):
            return NONE
        if not kinds.is_live(channel, self.targets):
            return DEAD
        kind = kinds.kind_of(channel)
        current = kind.read(channel, self.targets)
        if not kind.same(current, kind.normalize(self.value(channel))):
            return MODIFIED
        track = self._key_track(channel)
        return KEYED if track is not None and track.key_at(self.frame) is not None else ANIMATED

    def joint_key_state(self, channels) -> str:
        """One diamond for several channels (the gaze pad's yaw and pitch, §14.2): the „weaker“ state wins
        (modified > animated > keyed); none only when no channel has a track; dead when every track is dead."""
        states = [self.key_state(channel) for channel in channels]
        for state in (MODIFIED, ANIMATED):
            if state in states:
                return state
        present = [state for state in states if state != NONE]
        if not present:
            return NONE
        if KEYED in present:
            return ANIMATED if NONE in states else KEYED
        return DEAD

    def track_rows(self) -> tuple:
        """`(channel, label, live, key frames)` per animated channel in the panel's order (base tracks in insertion
        order, §3.1, then the layers' channels); the key frames are the key layer's (else the base's). A dead channel is
        labelled by its kind and reference (D7: marked, never dropped)."""
        animation = self.animation
        if animation is None:
            return ()
        rows = []
        for channel in lay.channels(animation):
            if channel.dead_object:
                frames = ()
            else:
                track = self._key_track(channel)
                frames = () if track is None else tuple(key.frame for key in track.keys)
            rows.append((channel, kinds.label(channel, self.targets), kinds.is_live(channel, self.targets), frames))
        return tuple(rows)

    def stored_tracks(self) -> tuple[StoredTrack, ...]:
        """Every stored track, the topmost layer first and the base last (as the panel „Aufnahme“ lists the layers);
        unlike `track_rows` a channel appears once per layer that holds it."""
        animation = self.animation
        if animation is None:
            return ()
        targets = self.targets
        held = [(layer.id, layer.name, layer.tracks or layer.samples) for layer in reversed(animation.layers)]
        held.append((BASE, BASE_NAME, animation.tracks))
        return tuple(StoredTrack(layer_id, name, track, kinds.label(track.channel, targets),
                                 kinds.is_live(track.channel, targets))
                     for layer_id, name, tracks in held for track in tracks)

    def live_morph_objects(self) -> frozenset:
        """The objects with a live morph channel (their mix is held while the timeline drives the frame)."""
        return frozenset(channel.object for channel in self._moving_channels()
                         if channel.kind == kinds.MORPH and kinds.is_live(channel, self.targets))

    def live_posing(self) -> bool:
        targets = self.targets
        return any(channel.kind in POSING_KINDS and kinds.is_live(channel, targets)
                   and kinds.kind_of(channel).posing(channel, targets)
                   for channel in self._moving_channels())

    def _moving_channels(self) -> tuple:
        """The animated channels and those a live performer moves (what the C1 hold asks for)."""
        return lay.channels(self.animation) + tuple(self.live_before or ())

    # -- frame and playback (view state, never History) ----------------------------------------------------------------

    def _clamp(self, frame: int) -> int:
        settings = self.settings()
        return min(max(int(frame), settings.start), settings.end)

    def set_frame(self, frame, *, timeline: bool = True, force: bool = False) -> bool:
        """The current frame (clamped to start…end, `PROVISIONAL`); re-evaluates when it changes (or `force`).
        `timeline`: the timeline drives the frame (scrub, field, step, jump) - playback pauses, the C1 hold applies."""
        if isinstance(frame, bool) or not isinstance(frame, (int, float)) or not math.isfinite(frame):
            self.services.status(f"Bild: keine Zahl {frame!r}")
            return False
        if timeline:
            self.playing = False
            self._hold_if_posing()
        frame = self._clamp(frame)
        changed = frame != self.frame
        self.frame = frame
        if changed or force:
            self.evaluate()
        return True

    def follow(self, frame: int) -> None:
        """The video drives the frame (AD-053 §5.8, the D8 amendment): its own clock is off, the C1 hold applies as
        while scrubbing; time stands during a Weight Room stroke (as in `tick`)."""
        if self.services.weight_stroking:
            return
        self.playing = False
        self._hold_if_posing()
        frame = self._clamp(frame)
        if frame != self.frame:
            self.frame = frame
            self.evaluate()

    def step(self, delta: int) -> bool:
        return self.set_frame(self.frame + int(delta))

    def jump(self, to_end: bool) -> bool:
        settings = self.settings()
        return self.set_frame(settings.end if to_end else settings.start)

    def play(self) -> bool:
        services = self.services
        if self.targets.morph_view_open():
            services.status(TEXT_MORPH_VIEW)
            return False
        if self.playing:
            return True
        settings = self.settings()
        if self.frame >= settings.end and not settings.loop:
            self.frame = settings.start  # at the end: play from the start
            self.evaluate()
        self._origin, self._elapsed = self.frame, 0.0
        self.playing = True
        self._hold_if_posing()
        services.status(f"Abspielen ab Bild {self.frame} ({settings.fps:g} FPS)")
        return True

    def pause(self, status: Optional[str] = None) -> bool:
        if not self.playing:
            return False
        self.playing = False
        self.services.status(status or f"Pause bei Bild {self.frame}")
        return True

    def toggle_play(self) -> bool:
        return self.pause() if self.playing else self.play()

    def tick(self, delta_t: float) -> None:
        """Called once per app tick (`Application.update_viewport`); idle = one bool check."""
        if not self.playing:
            return
        if self.targets.morph_view_open():
            self.pause(TEXT_MORPH_VIEW)  # D12: a view opened while playing
            return
        if self.services.weight_stroking:
            return  # a Weight Room stroke's surface is frozen at its press: time stands until the release
        settings = self.settings()
        self._elapsed += max(0.0, float(delta_t))
        frame = self._origin + math.floor(self._elapsed * settings.fps + 1e-9)
        if frame > settings.end:
            if settings.loop:
                frame = settings.start + (frame - settings.start) % (settings.end - settings.start + 1)
            else:
                frame = settings.end
                self.playing = False
                self.services.status(f"Ende bei Bild {frame}")
        if frame != self.frame:
            self.frame = frame
            self.evaluate()

    def evaluate(self, only=None) -> None:
        """Applies every live track's value at the current frame (kind order; dead tracks skipped, D7). `only`: just
        these channels (a key edit re-shows its own curve and leaves the other controls' manual values alone, D2)."""
        animation = self.animation
        if animation is None or not (animation.tracks or animation.layers):
            return
        targets = self.targets
        grouped: dict[str, list] = {}
        for channel in lay.channels(animation):
            if (only is None or channel in only) and kinds.is_live(channel, targets):
                grouped.setdefault(channel.kind, []).append(
                    (channel, lay.value_at(animation, channel, self.frame, self._rest(channel))))
        self._apply(grouped)

    def _apply(self, grouped: dict) -> None:
        """Sets `{kind name: [(channel, value)]}`; never counts as a manual edit (D2)."""
        if not grouped:
            return
        targets = self.targets
        self.evaluating = True
        try:
            with targets.one_pose():  # head, jaw and lids: one pose update (the gaze after it reads the turned head)
                for name in (kinds.HEAD, kinds.JAW_OPEN, kinds.LID):
                    if name in grouped:
                        kinds.KINDS[name].apply_all(grouped[name], targets)
            for name in kinds.ORDER:  # one call per kind: the gaze's two axes together, one mix update
                if name in grouped and name not in (kinds.HEAD, kinds.JAW_OPEN, kinds.LID):
                    kinds.KINDS[name].apply_all(grouped[name], targets)
        finally:
            self.evaluating = False

    # -- a live performer (AD-053 §24, trial; view state, never History) -------------------------------------------------

    def show_live(self, values: dict) -> None:
        """The live values (`{channel: value}`) on the controls, over whatever the timeline shows. The value a control had
        before is kept the first time it is moved."""
        targets = self.targets
        if self.live_before is None:
            self.live_before = {}
            self.playing = False
        grouped: dict[str, list] = {}
        fresh = False
        for channel, value in values.items():
            if not kinds.is_live(channel, targets):
                continue
            if channel not in self.live_before:
                self.live_before[channel] = kinds.kind_of(channel).read(channel, targets)
                fresh = True
            grouped.setdefault(channel.kind, []).append((channel, value))
        if fresh or not self.held:
            self.held = True
            self._apply_hold()
        self._apply(grouped)

    def end_live(self, restore: bool = True) -> None:
        """The controls go back to what they showed before (the timeline's curves at the current frame win)."""
        before, self.live_before = self.live_before, None
        if before is None:
            return
        if restore:
            grouped: dict[str, list] = {}
            for channel, value in before.items():
                if value is not None and kinds.is_live(channel, self.targets):
                    grouped.setdefault(channel.kind, []).append((channel, value))
            self._apply(grouped)
            self.evaluate()
        if self.held:
            if self.live_posing() or self.live_morph_objects():
                self._apply_hold()
            else:
                self.release_hold()

    def manual_edit(self, channel: Channel) -> None:
        """A control value is about to be set from outside the evaluator (the panel, the API): an animated control
        pauses playback (D2)."""
        if self.evaluating or not self.playing or not self.animated(channel):
            return
        self.pause(f"Pause bei Bild {self.frame}: Regler von Hand geändert")

    # -- key edits (one History entry each) ----------------------------------------------------------------------------

    def _refused(self, label: str) -> bool:
        owner = self.services.interaction_owner
        if owner is not None:
            self.services.status(f"{label}: nicht während der {owner}-Interaktion")
            return True
        return False

    def key_channel(self, channel: Channel) -> bool:
        """The diamond: a key at the current frame with the control's current value (insert, or replace keeping that
        key's interpolation; a new key is „Smooth“)."""
        return self.key_channels((channel,))

    def key_channels(self, channels) -> bool:
        """Keys several channels at the current frame as **one** History entry (the gaze pad's yaw and pitch, §14.2),
        in the key layer (module docstring) - a new hand layer first when a capture layer has none."""
        label = "Key"
        if self._refused(label):
            return False
        targets = self.targets
        channels = tuple(channels)
        for channel in channels:
            if not kinds.is_live(channel, targets):
                self.services.status(f"{label}: dieser Regler kann hier nicht animiert werden")
                return False
            refusal = kinds.kind_of(channel).key_refusal(channel, targets)
            if refusal is not None:
                self.services.status(f"{label}: {refusal}")
                return False
        before = self.animation
        after = Animation() if before is None else before
        layer = self.key_layer()
        made = None
        if layer is None and self.active_layer_id != BASE and csrc.capture_layers(after):
            after, layer = self.with_hand_layer(after)
            made = layer.name
        if layer is not None:
            for channel in channels:
                refusal = lay.key_refusal(layer, channel)
                if refusal is not None:
                    self.services.status(f"{label}: {refusal}")
                    return False
        parts = []
        for channel in channels:
            kind = kinds.kind_of(channel)
            desired = float(kind.read(channel, targets))
            if layer is None:
                track = after.track(channel)
                existing = None if track is None else track.key_at(self.frame)
                after = after.with_key(channel, Key(self.frame, desired,
                                                    DEFAULT_INTERP if existing is None else existing.interp))
            else:
                below = lay.value_at(after, channel, self.frame, self._rest(channel), below=layer.id)
                track = layer.track(channel)
                existing = None if track is None else track.key_at(self.frame)
                stored = lay.key_value(layer, channel, desired, below)
                layer = layer.with_key(channel, Key(self.frame, stored,
                                                    DEFAULT_INTERP if existing is None else existing.interp))
                after = after.with_layer(layer)
            parts.append(f"{kind.label(channel, targets)} = {desired:g}")
        names = ", ".join(kinds.kind_of(channel).label(channel, targets) for channel in channels)
        if after == before:
            self.services.status(f"{label}: {names} bei Bild {self.frame} unverändert")
            return False
        where = "" if layer is None else f" in „{layer.name}“"
        self._push(after, f"Key {names} Bild {self.frame}{where}", channels)
        note = f" (neue Ebene „{made}“)" if made else ""
        self.services.status(f"{label}: {', '.join(parts)} bei Bild {self.frame}{where}{note}")
        return True

    def with_hand_layer(self, animation: Animation, capture=None) -> tuple[Animation, AnimationLayer]:
        """`animation` with a new (empty, additive) hand layer on top for `capture` (a capture layer; default the
        topmost one) - the P-7 rule: keys made on two takes never share a layer. Pure; the caller pushes."""
        if capture is None:
            listed = csrc.capture_layers(animation)
            capture = listed[-1][0] if listed else None
        cs = None if capture is None else csrc.of(capture)
        taken = {layer.name for layer in animation.layers}
        name, k = HAND_NAME, 2
        while name in taken:
            name, k = f"{HAND_NAME} {k}", k + 1
        source = "" if cs is None else csrc.HandSource(capture.id, cs.take_sha256, cs.take_name).to_text()
        layer_id = animation.next_layer_id
        animation = animation.with_new_layer(name, lay.ADD, source=source)
        self.active_layer_id = layer_id
        return animation, animation.layer(layer_id)

    def delete_key(self, channel: Channel) -> bool:
        """Removes the key at the current frame; the track's last key removes the track and leaves the current value
        as a plain manual value (D2)."""
        return self.delete_keys((channel,))

    def delete_keys(self, channels) -> bool:
        """Removes the keys at the current frame of every channel that has one in the key layer (else the base), as
        one History entry."""
        label = "Key löschen"
        if self._refused(label):
            return False
        animation = self.animation
        layer = self.key_layer()
        if layer is None:
            hits = [channel for channel in channels
                    if animation is not None and animation.track(channel) is not None
                    and animation.track(channel).key_at(self.frame) is not None]
        else:
            hits = [channel for channel in channels
                    if layer.track(channel) is not None and layer.track(channel).key_at(self.frame) is not None]
        if not hits:
            self.services.status(f"{label}: kein Key bei Bild {self.frame}")
            return False
        after = animation
        for channel in hits:
            if layer is None:
                after = after.without_key(channel, self.frame)
            else:
                layer = layer.without_key(channel, self.frame)
        if layer is not None:
            after = after.with_layer(layer)
        names = ", ".join(kinds.label(channel, self.targets) for channel in hits)
        self._push(after, f"Key löschen {names} Bild {self.frame}", hits)
        self.services.status(f"{label}: {names} bei Bild {self.frame}")
        return True

    def delete_track(self, channel: Channel) -> bool:
        """Removes a whole track (also a dead one, D7: only on request) - the base's, else the key layer's; the current
        value stays."""
        label = "Spur löschen"
        if self._refused(label):
            return False
        animation = self.animation
        if animation is not None and animation.track(channel) is not None:
            self._push(animation.without_track(channel), f"{label} {channel.kind}", (channel,))
            return True
        layer = self.key_layer()
        track = None if layer is None else layer.track(channel)
        if track is None:
            self.services.status(f"{label}: keine Spur")
            return False
        for key in track.keys:
            layer = layer.without_key(channel, key.frame)
        self._push(animation.with_layer(layer), f"{label} {channel.kind} in „{layer.name}“", (channel,))
        return True

    def delete_stored(self, rows, frame: Optional[int] = None) -> bool:
        """The track list's delete (AD-046 §16), one History entry for all `rows` (`StoredTrack`): the key at `frame`
        of each row that has one, or with `frame` None the whole tracks. Works on any layer, whichever the diamond keys.
        A capture layer that loses its last track goes with it: left empty it would count as a hand layer."""
        label = "Spur löschen" if frame is None else "Key löschen"
        if self._refused(label):
            return False
        before = self.animation
        if before is None:
            return False
        tracks = {BASE: list(before.tracks)}
        for layer in before.layers:
            tracks[layer.id] = list(layer.tracks or layer.samples)
        hits = []
        for row in rows:
            held = tracks.get(row.layer_id, [])
            if row.track not in held or (frame is not None and frame not in row.frames):
                continue
            index = held.index(row.track)
            keys = () if frame is None else tuple(key for key in row.track.keys if key.frame != frame)
            held[index:index + 1] = [Track(row.track.channel, keys)] if keys else []
            hits.append(row)
        if not hits:
            self.services.status(f"{label}: " + ("keine Spur" if frame is None else f"kein Key bei Bild {frame}"))
            return False
        after = replace(before, tracks=tuple(tracks[BASE]))
        for layer in before.layers:
            held = tuple(tracks[layer.id])
            if layer.samples and not held:
                after = after.without_layer(layer.id)
            elif held != (layer.tracks or layer.samples):
                after = after.with_layer(replace(layer, samples=held) if layer.samples else replace(layer, tracks=held))
        what = f"{hits[0].label} ({hits[0].layer_name})" if len(hits) == 1 else (
            f"{len(hits)} Spuren" if frame is None else f"{len(hits)} Keys")
        text = f"{label}: {what}" + ("" if frame is None else f" bei Bild {frame}")
        self._push(after, text, {row.track.channel for row in hits})
        self.services.status(f"{text} (Strg+Z holt {'sie' if len(hits) > 1 or frame is None else 'ihn'} zurück)")
        return True

    # -- layers (AD-053 §5.4; one History entry each) ------------------------------------------------------------------

    def set_active_layer(self, layer_id) -> bool:
        """Which layer the diamond keys (view state, no Undo): a keyed layer's id, `BASE`, or None (the rule)."""
        animation = self.animation
        if layer_id not in (None, BASE):
            layer = None if animation is None else animation.layer(int(layer_id))
            if layer is None:
                return False
            if not self.layer_usable(layer):
                self.services.status("Ebene: eine Aufnahme-Ebene oder eine aus früherer Aufnahme nimmt keine Keys")
                return False
            layer_id = int(layer_id)
        if self.active_layer_id == layer_id:
            return False
        self.active_layer_id = layer_id
        return True

    def _layer_edit(self, layer_id: int, label: str):
        if self._refused(label):
            return None
        animation = self.animation
        layer = None if animation is None else animation.layer(int(layer_id))
        if layer is None:
            self.services.status(f"{label}: keine Ebene {layer_id}")
        return layer

    def set_layer_weight(self, layer_id: int, weight: float) -> bool:
        """A layer's strength (0…1), one History entry (the panel commits on release)."""
        layer = self._layer_edit(layer_id, "Ebenen-Stärke")
        if layer is None:
            return False
        try:
            changed = replace(layer, weight=min(max(float(weight), 0.0), 1.0))
        except (TypeError, ValueError) as error:
            self.services.status(f"Ebenen-Stärke: {error}")
            return False
        if changed == layer:
            return False
        self._push(self.animation.with_layer(changed), f"Ebene „{layer.name}“: Stärke {changed.weight:.0%}")
        return True

    def set_layer_muted(self, layer_id: int, muted: bool) -> bool:
        layer = self._layer_edit(layer_id, "Ebene stumm")
        if layer is None or layer.muted == bool(muted):
            return False
        changed = replace(layer, muted=bool(muted))
        self._push(self.animation.with_layer(changed),
                   f"Ebene „{layer.name}“ {'stumm' if muted else 'wieder an'}")
        return True

    def delete_layer(self, layer_id: int) -> bool:
        layer = self._layer_edit(layer_id, "Ebene löschen")
        if layer is None:
            return False
        if self.active_layer_id == layer.id:
            self.active_layer_id = None
        self._push(self.animation.without_layer(layer.id), f"Ebene „{layer.name}“ gelöscht")
        self.services.status(f"Ebene „{layer.name}“ gelöscht (Strg+Z holt sie zurück)")
        return True

    def commit(self, after: Optional[Animation], description: str) -> bool:
        """Another part of the app (the capture import, a binding) replaces the document as one History entry; every
        curve is shown again. False = refused (an interaction runs) or nothing changed."""
        if self._refused(description):
            return False
        if after == self.animation:
            return False
        self._push(after, description)
        return True

    def set_settings(self, **changes) -> bool:
        """FPS, start, end and loop (E2): one History entry; refused (status) when the values are invalid."""
        label = "Zeitleiste"
        if self._refused(label):
            return False
        before = self.animation
        try:
            after = (Animation() if before is None else before).with_settings(**changes)
        except (ValueError, TypeError) as error:
            self.services.status(f"{label}: {error}")
            return False
        if after == (Animation() if before is None else before):
            return False  # nothing changed (also: defaults on a scene without animation stay None)
        self._push(after, f"{label}: Einstellungen", ())  # only a moved frame re-evaluates
        return True

    def _push(self, after: Optional[Animation], description: str, channels=None) -> None:
        """One History entry; then the edited `channels` show their curves (None: every track, e.g. a new range)."""
        services = self.services
        scene = services.scene
        before_selection = services.selection_snapshot()
        command = AnimationCommand(scene, scene.animation, after, description)
        scene.animation = after
        services.history.push(command)
        services.record_selection_history(before_selection, mesh_step=False)
        self._follow_document(channels)

    def after_history(self) -> None:
        """After Undo / Redo: the restored curves are shown at the current frame."""
        self._follow_document()

    def _follow_document(self, channels=None) -> None:
        frame = self._clamp(self.frame)
        if frame != self.frame:
            channels = None  # a new range moved the frame: every curve at the new frame
        self.frame = frame
        self.evaluate(None if channels is None else frozenset(channels))
        if self.held:
            if self.live_posing() or self.live_morph_objects():
                self._apply_hold()  # the tracks changed: what is held follows
            else:
                self.release_hold()

    # -- scene and the C1 hold -----------------------------------------------------------------------------------------

    def reset(self) -> None:
        """A new or loaded scene: stopped at its start frame, no hold; the curves are shown (a load's view section may
        set the saved frame afterwards, `view_state`)."""
        self.playing = False
        self.live_before = None
        self.release_hold()
        self.active_layer_id = None
        self.frame = self.settings().start
        self.evaluate()

    def _hold_if_posing(self) -> None:
        if not self.held and (self.live_posing() or self.live_morph_objects()):
            self.held = True
            self._apply_hold()

    def _apply_hold(self) -> None:
        posing = self.live_posing()
        self.hold_surfaces(posing)
        self.hold_morph(self.live_morph_objects() | (self.driven_objects() if posing else frozenset()))

    def release_hold(self) -> None:
        if self.held:
            self.held = False
            self.hold_surfaces(False)
            self.hold_morph(frozenset())

    def modelling_step(self) -> None:
        """A modelling step was recorded: the C1 hold ends (the rest cage is the plain one again)."""
        if self.held and not self.playing:
            self.release_hold()
