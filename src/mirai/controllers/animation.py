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
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Optional

from core.animation import DEFAULT_INTERP, Animation, Channel, Key

from ..animation import channels as kinds
from ..animation import curves

#: `key_state` values (D2's three visible states plus D7's dead track).
KEYED, ANIMATED, MODIFIED, DEAD, NONE = "keyed", "animated", "modified", "dead", "none"

TEXT_MORPH_VIEW = "Abspielen: nicht, während ein Morph-Ziel bearbeitet wird"
#: kinds whose values pose the rig (the skin stage shows them): they decide the skin stage's C1 hold (§14.1: the gaze
#: only while it drives eye bones, `GazeKind.posing`). Morph weights hold the morph stage instead (`hold_morph`): a
#: 0 ↔ non-zero weight rebuilt the mix surface (§15).
POSING_KINDS = (kinds.JAW_OPEN, kinds.LID, kinds.GAZE)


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
        animation = self.animation
        return None if animation is None else animation.track(channel)

    def key_frames(self, channel: Channel) -> tuple[int, ...]:
        track = self.track(channel)
        return () if track is None else tuple(key.frame for key in track.keys)

    def key_state(self, channel: Channel) -> str:
        """`keyed` (a key at this frame, the control shows its value) · `animated` (a track, no key here, the control
        shows the curve) · `modified` (the control differs from the curve here) · `dead` (a track that is not evaluated,
        D7) · `none` (no track)."""
        track = self.track(channel)
        if track is None:
            return NONE
        if not kinds.is_live(channel, self.targets):
            return DEAD
        kind = kinds.kind_of(channel)
        current = kind.read(channel, self.targets)
        if not kind.same(current, kind.normalize(curves.evaluate(track.keys, self.frame))):
            return MODIFIED
        return KEYED if track.key_at(self.frame) is not None else ANIMATED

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
        """`(channel, label, live, key frames)` per track in the panel's order (insertion order, §3.1); a dead track is
        labelled by its kind and reference (D7: marked, never dropped)."""
        animation = self.animation
        if animation is None:
            return ()
        rows = []
        for track in animation.tracks:
            channel = track.channel
            rows.append((channel, kinds.label(channel, self.targets), kinds.is_live(channel, self.targets),
                         tuple(key.frame for key in track.keys)))
        return tuple(rows)

    def live_morph_objects(self) -> frozenset:
        """The objects with a live morph track (their mix is held while the timeline drives the frame)."""
        animation = self.animation
        if animation is None:
            return frozenset()
        return frozenset(track.channel.object for track in animation.tracks
                         if track.channel.kind == kinds.MORPH and kinds.is_live(track.channel, self.targets))

    def live_posing(self) -> bool:
        animation = self.animation
        targets = self.targets
        return animation is not None and any(
            track.channel.kind in POSING_KINDS and kinds.is_live(track.channel, targets)
            and kinds.kind_of(track.channel).posing(track.channel, targets)
            for track in animation.tracks)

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
        if animation is None or not animation.tracks:
            return
        targets = self.targets
        grouped: dict[str, list] = {}
        for track in animation.tracks:
            if (only is None or track.channel in only) and kinds.is_live(track.channel, targets):
                grouped.setdefault(track.channel.kind, []).append(
                    (track.channel, curves.evaluate(track.keys, self.frame)))
        if not grouped:
            return
        self.evaluating = True
        try:
            for name in kinds.ORDER:  # one call per kind: the gaze's two axes together, one pose / mix update
                items = grouped.get(name)
                if items:
                    kinds.KINDS[name].apply_all(items, targets)
        finally:
            self.evaluating = False

    def manual_edit(self, channel: Channel) -> None:
        """A control value is about to be set from outside the evaluator (the panel, the API): an animated control
        pauses playback (D2)."""
        if self.evaluating or not self.playing or self.track(channel) is None:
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
        """Keys several channels at the current frame as **one** History entry (the gaze pad's yaw and pitch, §14.2)."""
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
        parts = []
        for channel in channels:
            kind = kinds.kind_of(channel)
            track = after.track(channel)
            existing = None if track is None else track.key_at(self.frame)
            key = Key(self.frame, float(kind.read(channel, targets)),
                      DEFAULT_INTERP if existing is None else existing.interp)
            after = after.with_key(channel, key)
            parts.append(f"{kind.label(channel, targets)} = {key.value:g}")
        names = ", ".join(kinds.kind_of(channel).label(channel, targets) for channel in channels)
        if after == before:
            self.services.status(f"{label}: {names} bei Bild {self.frame} unverändert")
            return False
        self._push(after, f"Key {names} Bild {self.frame}", channels)
        self.services.status(f"{label}: {', '.join(parts)} bei Bild {self.frame}")
        return True

    def delete_key(self, channel: Channel) -> bool:
        """Removes the key at the current frame; the track's last key removes the track and leaves the current value
        as a plain manual value (D2)."""
        return self.delete_keys((channel,))

    def delete_keys(self, channels) -> bool:
        """Removes the keys at the current frame of every channel that has one, as one History entry."""
        label = "Key löschen"
        if self._refused(label):
            return False
        animation = self.animation
        hits = [channel for channel in channels
                if animation is not None and animation.track(channel) is not None
                and animation.track(channel).key_at(self.frame) is not None]
        if not hits:
            self.services.status(f"{label}: kein Key bei Bild {self.frame}")
            return False
        after = animation
        for channel in hits:
            after = after.without_key(channel, self.frame)
        names = ", ".join(kinds.label(channel, self.targets) for channel in hits)
        self._push(after, f"Key löschen {names} Bild {self.frame}", hits)
        self.services.status(f"{label}: {names} bei Bild {self.frame}")
        return True

    def delete_track(self, channel: Channel) -> bool:
        """Removes a whole track (also a dead one, D7: only on request); the current value stays."""
        label = "Spur löschen"
        if self._refused(label):
            return False
        animation = self.animation
        if animation is None or animation.track(channel) is None:
            self.services.status(f"{label}: keine Spur")
            return False
        self._push(animation.without_track(channel), f"{label} {channel.kind}", (channel,))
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
        self.release_hold()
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
