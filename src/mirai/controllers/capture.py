"""The capture import and the video sync (AD-053 §5.4, §5.8, §6.2-§6.3, §10, §13 slice 3). Names `PROVISIONAL`.

- **Import / re-solve / re-take** run the performer room's whole-take solve (`performer.analysis.run`, the strip's own
  job: the curves match the strip) on a worker thread of their own; the result is turned into sampled tracks on the main
  thread (`capture.importer`), the document change is built pure (`capture.compose`) and pushed as **one**
  `AnimationCommand` through the animation controller (`host.commit`). „Aufnahme importieren“ adds a capture layer for
  the loaded take (refused when this take already is one: „Neu rechnen“ there) plus an empty hand layer; „Neu rechnen“
  replaces a capture layer's samples with the same take (its hand layer stays valid, P-7); „Aufnahme ersetzen“ puts
  the loaded (other) take into it - the old hand layer becomes „aus früherer Aufnahme“ and a new one is added. The
  video lane's Von / Bis, when set, is the part of the take that is imported.
- **The performer side:** the performer room's profile when it has one, else the profile loaded in „Gesicht
  zuordnen“; the names and options are the room's (Satz 16 / 33, Glätten, …). **The character side:** the Face
  Mapping's head and its bound targets (`host.bindings`, name-checked there); a name without a target becomes an
  `expression` channel and is converted when a target is bound (`binding_command`, bundled with the binding).
- **Region mute** (§5.4): a region's channels get one channel weight, one Undo step (`capture.regions`).
- **Video sync** (§5.8): while „Synchron“ is on and a capture layer's take is the loaded face mesh (SHA-256, cached per
  file) beside its video (name and size as recorded), the video is the clock: each tick the animation follows the
  video's frame (`sync_tick`, view state), timeline play / pause / scrub drive the video. The video plays only while
  looked through (AD-047 §6); not looked through, the timeline plays on its own clock as before. Loop on → the video
  seeks back to the range start; off → both stop at the range end. The video removed while it drove playback → the
  timeline goes on with its own clock from the current frame, no jump.

Imports no other controller (AD-027): the `Application` wires the host.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from ..capture import compose, importer, regions
from ..capture import source as csrc
from ..capture import sync, track_csv
from ..performer import analysis as an

IMPORT, RESOLVE, RETAKE = "import", "resolve", "retake"
LABELS = {IMPORT: "Aufnahme importieren", RESOLVE: "Neu rechnen", RETAKE: "Aufnahme ersetzen"}

#: `layer_rows()` roles
CAPTURE, HAND, EARLIER, UNKNOWN = "capture", "hand", "earlier", "unknown"


@dataclass(frozen=True)
class SolveSource:
    """What the performer side gives an import: the profile, its names in the solve's order, a job builder
    (`PerformerRoom.analysis_job`) and the set size (for the source text)."""

    profile: object
    names: tuple
    job: Callable  # (key, asset) -> performer.analysis.Job
    set_size: int
    smooth: bool


@dataclass
class CaptureHost:
    """The app's side (wired by `Application`)."""

    face_mesh: Callable[[], object]  # the session's `FaceMeshReference` or None
    video: Callable[[], object]  # the session's `VideoReference` or None
    video_range_seconds: Callable[[], Optional[tuple]]  # the lane's Von / Bis as times, None = whole
    solve_source: Callable[[], object]  # `SolveSource`, or a German refusal text
    bindings: Callable[[], tuple]  # (head ObjectId or None, {expression name: LayerId of its Gollum target})
    has_eyes: Callable[[], bool]  # the gaze has eyes to turn (else no gaze channels)
    rig: Callable[[], object]
    animation: Callable[[], object]  # the scene's `Animation` or None
    with_hand_layer: Callable  # (animation, capture layer) -> (animation, hand layer)
    commit: Callable[[object, str], bool]  # one `AnimationCommand`
    set_channel_weights: Callable[[int, dict, str], bool]
    follow: Callable[[int], None]  # the animation shows this frame (the video drives)
    frame: Callable[[], int]  # the animation's current frame
    play_video: Callable[[], bool]  # play the video (refused - status - when not looked through)
    resume_clock: Callable[[], None]  # the timeline plays on its own clock from the current frame
    blocked: Callable[[], Optional[str]]  # why playback cannot run now (a morph view open, D12), None = it can


@dataclass(frozen=True)
class _Pending:
    key: tuple
    mode: str
    layer_id: Optional[int]
    asset: object
    take_sha256: str
    start: int
    fps: float
    offset_s: float
    last_s: Optional[float]
    solve: SolveSource
    settings: dict


class CaptureController:
    def __init__(self, services, host: CaptureHost) -> None:
        self.services = services
        self.host = host
        self.worker = an.AnalysisWorker("capture")
        self._pending: Optional[_Pending] = None
        self._sha: dict = {}  # (path, size, mtime) -> SHA-256 of a face-mesh file
        self._bytes: dict = {}  # (path, mtime) -> size of a video file
        #: „Synchron“ (view state, session; `PROVISIONAL` default on)
        self.sync_on = True
        #: the video drives the timeline now (it plays and the sync is linked)
        self.driving = False
        self._seen: Optional[int] = None  # the video frame the timeline last showed or asked for
        #: „Aufnahme ab Bild“ of the next import (None = the timeline's start)
        self.start_frame: Optional[int] = None

    # -- identity --------------------------------------------------------------------------------------------------

    def take_sha256(self, asset) -> str:
        from ..performer import profile as pf

        path = Path(asset.path)
        try:
            st = path.stat()
            key = (str(path), st.st_size, st.st_mtime_ns)
        except OSError:
            key = (str(path), None, None)
        sha = self._sha.get(key)
        if sha is None:
            sha = self._sha[key] = pf.file_sha256(path)
        return sha

    def _video_identity(self, video) -> tuple[str, int]:
        if video is None:
            return "", 0
        path = Path(video.path)
        try:
            st = path.stat()
        except OSError:
            return path.name, 0
        key = (str(path), st.st_mtime_ns)
        if key not in self._bytes:
            self._bytes[key] = int(st.st_size)
        return path.name, self._bytes[key]

    def loaded_take(self):
        """The loaded face mesh's asset, None without one."""
        ref = self.host.face_mesh()
        return None if ref is None else ref.asset

    def capture_of_take(self, sha: str):
        """`(layer, source)` of the topmost capture layer holding take `sha`, None without one."""
        for layer, src in reversed(csrc.capture_layers(self.host.animation())):
            if src.take_sha256 == sha:
                return layer, src
        return None

    def capture_of_loaded_take(self):
        """`(layer, source)` of the capture layer holding the loaded face mesh, None without one. The file name is
        checked first, so a take no layer is named after is never hashed (the panel asks every frame)."""
        asset = self.loaded_take()
        if asset is None:
            return None
        if not any(src.take_name == asset.path.name for _l, src in csrc.capture_layers(self.host.animation())):
            return None
        return self.capture_of_take(self.take_sha256(asset))

    # -- import, re-solve, re-take ------------------------------------------------------------------------------------

    @property
    def busy(self) -> bool:
        return self._pending is not None

    @property
    def progress(self) -> float:
        return float(self.worker.progress) if self._pending is not None else 0.0

    @property
    def busy_mode(self) -> Optional[str]:
        return None if self._pending is None else self._pending.mode

    def import_take(self, start: Optional[int] = None) -> bool:
        return self._request(IMPORT, None, start)

    def resolve(self, layer_id: int) -> bool:
        return self._request(RESOLVE, int(layer_id), None)

    def retake(self, layer_id: int) -> bool:
        return self._request(RETAKE, int(layer_id), None)

    def cancel(self) -> bool:
        if self._pending is None:
            return False
        self._pending = None
        self.worker.cancel()
        self.services.status("Aufnahme: Rechnung abgebrochen")
        return True

    def _request(self, mode: str, layer_id: Optional[int], start: Optional[int]) -> bool:
        from ..performer import prep

        services, host = self.services, self.host
        label = LABELS[mode]
        owner = services.interaction_owner
        if owner is not None:  # its result could not be committed (the animation controller refuses then too)
            services.status(f"{label}: nicht während der {owner}-Interaktion")
            return False
        asset = self.loaded_take()
        if asset is None:
            services.status(f"{label}: erst unter „Video und Face Mesh“ ein Face Mesh laden")
            return False
        try:
            prep.check_take(asset)
        except prep.PrepError as exc:
            services.status(f"{label}: {str(exc).replace('Darsteller: ', '')}")
            return False
        take_sha = self.take_sha256(asset)
        animation = host.animation()
        lane = host.video_range_seconds()
        offset_s, last_s = (0.0, None) if lane is None else (float(lane[0]), float(lane[1]))
        if mode == IMPORT:
            same = self.capture_of_take(take_sha)
            if same is not None:
                services.status(f"{label}: ›{asset.path.name}‹ ist schon die Ebene „{same[0].name}“ - dort „Neu rechnen“")
                return False
            if start is None:
                start = self.start_frame if self.start_frame is not None else (
                    1 if animation is None else animation.start)
            start = int(start)
        else:
            layer = None if animation is None else animation.layer(layer_id)
            src = None if layer is None else csrc.of(layer)
            if not isinstance(src, csrc.CaptureSource):
                services.status(f"{label}: keine Aufnahme-Ebene {layer_id}")
                return False
            if mode == RESOLVE and src.take_sha256 != take_sha:
                if src.take_name == asset.path.name:  # Darts writes every recording as session.*: same name, new take
                    services.status(f"{label}: die geladene ›{asset.path.name}‹ ist eine andere Aufnahme als in "
                                    f"„{layer.name}“ (gleicher Name, anderer Inhalt) - „Aufnahme ersetzen“ nimmt sie")
                else:
                    services.status(f"{label}: erst die Aufnahme ›{src.take_name}‹ laden (geladen: ›{asset.path.name}‹)")
                return False
            if mode == RETAKE and src.take_sha256 == take_sha:
                services.status(f"{label}: ›{asset.path.name}‹ ist schon in „{layer.name}“ - „Neu rechnen“")
                return False
            start = src.start
            if mode == RESOLVE:  # the same part of the take as before
                offset_s = src.offset_s
                last_s = None if src.frames <= 0 else src.offset_s + (src.frames - 1) / src.fps + 1e-6
        solve = host.solve_source()
        if isinstance(solve, str):
            services.status(f"{label}: {solve}")
            return False
        fps = self._import_fps(animation, asset)
        if mode == RESOLVE:
            fps = src.fps  # the samples stay on their frames
        settings = {"set": int(solve.set_size), "smooth": bool(solve.smooth)}
        key = ("capture", mode, layer_id, str(asset.path), asset.frames, take_sha, solve.profile.content_sha256,
               solve.names, start, fps, offset_s, last_s, tuple(sorted(settings.items())))
        job = solve.job(key, asset)
        settings.update(job.settings.as_dict())
        self._pending = _Pending(key, mode, layer_id, asset, take_sha, start, fps, offset_s, last_s, solve, settings)
        self.worker.request(job)
        services.status(f"{label}: ›{asset.path.name}‹ wird gerechnet ({len(solve.names)} Ausdrücke) …")
        return True

    @staticmethod
    def _import_fps(animation, asset) -> float:
        """The scene's rate; a scene without animation takes the take's own (whole fps, `PROVISIONAL`): one sample per
        recorded frame."""
        if animation is not None:
            return float(animation.fps)
        dt = float(asset.median_dt_ms)
        return float(max(1, round(1000.0 / dt))) if dt > 0 else 24.0

    def frame(self) -> None:
        """Once per tick: a finished solve is applied here, on the main thread."""
        result = self.worker.poll()
        if result is None:
            return
        pending = self._pending
        if pending is None or result.key != pending.key:
            return  # cancelled or outdated
        self._pending = None
        label = LABELS[pending.mode]
        if result.error is not None:
            self.services.status(f"{label}: Rechnung fehlgeschlagen ({result.error})")
            return
        self._apply(pending, result)

    def _apply(self, pending: _Pending, result) -> bool:
        from ..performer.vocabulary import VOCABULARY_ID

        services, host = self.services, self.host
        label = LABELS[pending.mode]
        asset = pending.asset
        head, bound = host.bindings()
        opts = importer.Options(fps=pending.fps, start=pending.start, offset_s=pending.offset_s)
        eyes = track_csv.read(asset.path, asset.frame)
        plan = importer.plan(t_ms=asset.t_ms, face=asset.face, rows=result.rows, weights=result.weights,
                             jaw_deg=result.jaw_deg, names=pending.solve.names, eyes=eyes, rig=host.rig(), head=head,
                             bound=bound, opts=opts, has_eyes=host.has_eyes(), last_s=pending.last_s)
        if not plan.samples:
            services.status(f"{label}: nichts zu übernehmen" + (f" ({plan.notes[0]})" if plan.notes else ""))
            return False
        video_name, video_bytes = self._video_identity(host.video())
        profile = pending.solve.profile
        source = csrc.CaptureSource(
            take_name=asset.path.name, take_sha256=pending.take_sha256, fps=pending.fps, start=pending.start,
            frames=plan.frames, offset_s=pending.offset_s, profile_name=profile.display_name,
            profile_sha256=profile.content_sha256, vocabulary=VOCABULARY_ID, settings=pending.settings,
            video_name=video_name, video_bytes=video_bytes, expressions=plan.expressions)
        animation = host.animation()
        try:
            if pending.mode == IMPORT:
                after, layer_id = compose.new_capture(animation, plan, source)
                after, _hand = host.with_hand_layer(after, after.layer(layer_id))
            else:
                layer = None if animation is None else animation.layer(pending.layer_id)
                if layer is None or not isinstance(csrc.of(layer), csrc.CaptureSource):
                    services.status(f"{label}: die Ebene gibt es nicht mehr")
                    return False
                layer_id = layer.id
                after = compose.replace_capture(animation, layer_id, plan, source)
                if pending.mode == RETAKE:
                    after, _hand = host.with_hand_layer(after, after.layer(layer_id))
        except ValueError as exc:
            services.status(f"{label}: {exc}")
            return False
        name = after.layer(layer_id).name
        done = host.commit(after, f"{label}: ›{asset.path.name}‹ → „{name}“")
        if not done:
            return False
        last = pending.start + plan.frames - 1
        parts = [f"{label}: ›{asset.path.name}‹ → „{name}“, Bild {pending.start}–{last}"]
        if plan.unbound:
            parts.append(f"{len(plan.unbound)} Ausdrücke noch ohne Gollum-Ziel")
        parts.extend(plan.notes)
        services.status(" · ".join(parts) + " (Strg+Z nimmt es zurück)")
        return True

    # -- the character set (SO-1.5) ---------------------------------------------------------------------------------

    def binding_command(self, head, bound: dict):
        """A not yet applied `AnimationCommand` that converts the `expression` channels of the newly bound names
        (`bound`: name -> LayerId) on `head` to morph channels - for the binding's own Undo step; None = nothing to
        convert."""
        from .animation import AnimationCommand

        before = self.host.animation()
        after = compose.convert_expressions(before, head, bound)
        if after is None or after == before:
            return None
        return AnimationCommand(self.services.scene, before, after, "Ausdruck an Gollum-Ziel gebunden")

    def unbound_names(self) -> tuple:
        return compose.unbound_names(self.host.animation())

    # -- layers and regions (the panel) --------------------------------------------------------------------------------

    def layer_rows(self) -> tuple:
        """`(layer, role, source)` top to bottom; role `CAPTURE` / `HAND` / `EARLIER` / `UNKNOWN` (a keyed layer the
        app did not make, or a source it cannot read)."""
        animation = self.host.animation()
        if animation is None:
            return ()
        rows = []
        for layer in reversed(animation.layers):
            src = csrc.of(layer)
            if isinstance(src, csrc.CaptureSource):
                role = CAPTURE
            elif isinstance(src, csrc.HandSource):
                role = EARLIER if csrc.earlier_take(animation, layer) else HAND
            else:
                role = UNKNOWN
            rows.append((layer, role, src))
        return tuple(rows)

    def region_rows(self, layer_id: int) -> tuple:
        """`(region, label, weight)` of a capture layer's regions that have channels (weight 0…1)."""
        animation = self.host.animation()
        layer = None if animation is None else animation.layer(int(layer_id))
        src = None if layer is None else csrc.of(layer)
        if not isinstance(src, csrc.CaptureSource):
            return ()
        rows = []
        for region, label in regions.REGIONS:
            weight = regions.weight_of(layer, src.expressions, region)
            if weight is not None:
                rows.append((region, label, weight))
        return tuple(rows)

    def set_region_weight(self, layer_id: int, region: str, weight: float) -> bool:
        """Every channel of `region` in a capture layer at `weight` (0 = stumm), one Undo step (§10)."""
        animation = self.host.animation()
        layer = None if animation is None else animation.layer(int(layer_id))
        src = None if layer is None else csrc.of(layer)
        label = regions.LABELS.get(region, region)
        if not isinstance(src, csrc.CaptureSource):
            self.services.status(f"Region „{label}“: keine Aufnahme-Ebene")
            return False
        channels = regions.channels_of(layer, src.expressions, region)
        if not channels:
            self.services.status(f"Region „{label}“: keine Spur in „{layer.name}“")
            return False
        w = min(max(float(weight), 0.0), 1.0)
        what = "stumm" if w == 0.0 else f"{w:.0%}"
        return self.host.set_channel_weights(layer.id, {c: w for c in channels},
                                             f"Region „{label}“ in „{layer.name}“: {what}")

    # -- video sync (§5.8) ------------------------------------------------------------------------------------------

    def sync_link(self):
        """`(layer, source, video)` while the sync holds (module docstring), else None."""
        if not self.sync_on:
            return None
        host = self.host
        video = host.video()
        if video is None or not video.loaded or not video.fps:
            return None
        asset = self.loaded_take()
        animation = host.animation()
        if asset is None or not csrc.capture_layers(animation):
            return None
        captures = [(layer, src) for layer, src in csrc.capture_layers(animation) if src.take_name == asset.path.name]
        if not captures:
            return None  # the cheap check first: a file of another name never needs hashing
        sha = self.take_sha256(asset)
        name, size = self._video_identity(video)
        for layer, src in reversed(captures):
            if src.take_sha256 != sha:
                continue
            if src.video_name and (src.video_name != name or (src.video_bytes and size and src.video_bytes != size)):
                continue
            return layer, src, video
        return None

    def sync_refusal(self) -> Optional[str]:
        """Why the sync does not hold now (for the panel), None = it holds."""
        if not self.sync_on:
            return "aus"
        video = self.host.video()
        if video is None or not video.loaded:
            return "kein Video geladen"
        if not video.fps:
            return "das Video hat keine Bildrate"
        asset = self.loaded_take()
        if asset is None:
            return "kein Face Mesh geladen"
        if not csrc.capture_layers(self.host.animation()):
            return "noch keine Aufnahme-Ebene"
        if self.sync_link() is None:
            return "das geladene Face Mesh / Video gehört zu keiner Aufnahme-Ebene"
        return None

    def set_sync(self, on: bool) -> bool:
        on = bool(on)
        if on == self.sync_on:
            return False
        self.sync_on = on
        self._seen = None
        self.services.status("Video und Zeitleiste: " + ("synchron" if on else "getrennt"))
        return True

    def sync_tick(self) -> None:
        """Once per tick, after the video's own tick: the timeline follows the video's frame."""
        link = self.sync_link()
        if link is None:
            if self.driving:
                self.driving = False
                self.host.resume_clock()  # the video went while it played: the timeline goes on, no jump
            self._seen = None
            return
        _layer, src, video = link
        if video.playing:
            reason = self.host.blocked()
            if reason is not None:
                video.pause()  # D12: a morph view opened while playing
                self.driving = False
                self.services.status(reason)
                return
            self.driving = True
        elif self.driving:
            self.driving = False  # paused: by its lane, at its end, or not looked through
        vf = video.frame
        if vf is None or vf == self._seen:
            return
        first = self._seen is None
        self._seen = vf
        if first and not self.driving:
            return  # just linked (a video or take loaded, „Synchron“ on): the timeline stays where it is
        settings = self.host.animation()
        target = sync.frame_of_video(vf, src, video.fps)
        if self.driving and settings is not None and target > settings.end:
            if settings.loop:
                video.seek_frame(max(0, sync.video_frame(settings.start, src, video.fps)))
                self._seen = video.frame
                self.host.follow(settings.start)
            else:
                video.pause()
                self.driving = False
                self.host.follow(settings.end)
                self.services.status(f"Ende bei Bild {settings.end}")
            return
        self.host.follow(target)

    def timeline_moved(self, frame: int, exact: bool) -> None:
        """The timeline set `frame` (scrub: coalesced seeks; field, step, jump, release: exact): the video follows."""
        link = self.sync_link()
        if link is None:
            return
        _layer, src, video = link
        vf = max(0, sync.video_frame(frame, src, video.fps))
        if exact:
            video.seek_frame(vf)
        else:
            video.scrub(vf)
        self.driving = False
        self._seen = video.frame  # clamped to the video: the timeline may stand outside it

    def end_scrub(self, frame: int) -> None:
        link = self.sync_link()
        if link is None:
            return
        _layer, src, video = link
        video.end_scrub(max(0, sync.video_frame(frame, src, video.fps)))
        self._seen = video.frame

    def timeline_play(self) -> Optional[bool]:
        """The timeline's play while synced: the video plays from the animation's frame. None = not synced or the
        video cannot play here (the caller plays the timeline's own clock)."""
        link = self.sync_link()
        if link is None:
            return None
        _layer, src, video = link
        if video.playing:
            self.driving = True
            return True
        reason = self.host.blocked()
        if reason is not None:
            self.services.status(reason)
            return False
        settings = self.host.animation()
        frame = self.host.frame()
        if settings is not None and frame >= settings.end and not settings.loop:
            frame = settings.start
            self.host.follow(frame)
        vf = max(0, sync.video_frame(frame, src, video.fps))
        if video.frame != vf:
            video.seek_frame(vf)
        self._seen = video.frame
        if not self.host.play_video():
            return None
        self.driving = True
        return True

    def timeline_pause(self) -> bool:
        """The timeline's pause while the video drives: the video pauses."""
        if not self.driving:
            return False
        self.driving = False
        link = self.sync_link()
        if link is not None:
            link[2].pause()
        self.services.status(f"Pause bei Bild {self.host.frame()}")
        return True

    # -- scene ------------------------------------------------------------------------------------------------------

    def reset(self) -> None:
        """A new or loaded scene: no running import, nothing driving."""
        if self._pending is not None:
            self.worker.cancel()
        self._pending = None
        self.driving = False
        self._seen = None
        self.start_frame = None

    def shutdown(self) -> None:
        self._pending = None
        self.worker.shutdown()
