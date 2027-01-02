"""The capture import and the video sync (AD-053 §5.4, §5.8, §6.2-§6.3, §10, §13 slice 3). Names `PROVISIONAL`.

- **Import / re-solve / re-take** run the performer room's whole-take solve (`performer.analysis.run`, the strip's own
  job: the curves match the strip) on a worker thread of their own; the result is turned into sampled tracks on the main
  thread (`capture.importer`), the document change is built pure (`capture.compose`) and pushed as **one**
  `AnimationCommand` through the animation controller (`host.commit`). „Aufnahme importieren“ adds a capture layer for
  the loaded take (refused when this take already is one: „Neu rechnen“ there) plus an empty hand layer; „Neu rechnen“
  replaces a capture layer's samples with the same take (its hand layer stays valid, P-7); „Aufnahme ersetzen“ puts
  the loaded (other) take into it - the old hand layer becomes „aus früherer Aufnahme“ and a new one is added. „Neu
  rechnen“ also finds a take that is not the loaded one (`_take_of`), and `resolve_all` runs it for every layer whose
  profile or targets changed since (`stale_layers`, §21.2). The video lane's Von / Bis, when set, is the part of the take that is imported.
- **The performer side:** the performer room's profile when it has one, else the profile loaded in „Gesicht
  zuordnen“; the names and options are the room's (Satz 16 / 33, Glätten, …). **The character side:** the Face
  Mapping's head and its bound targets (`host.bindings`, name-checked there); a name without a target becomes an
  `expression` channel and is converted when a target is bound (`binding_command`, bundled with the binding).
- **Region mute** (§5.4): a region's channels get one channel weight, one Undo step (`capture.regions`); „stumm“ off
  brings the strength back that it had (§21.3).
- **Video sync** (§5.8): while „Synchron“ is on and a capture layer's take is the loaded face mesh (SHA-256, cached per
  file) beside its video (name and size as recorded), the video is the clock: each tick the animation follows the
  video's frame (`sync_tick`, view state), timeline play / pause / scrub drive the video. The video plays only while
  looked through (AD-047 §6); not looked through, the timeline plays on its own clock as before. Loop on → the video
  seeks back to the range start; off → both stop at the range end. The video removed while it drove playback → the
  timeline goes on with its own clock from the current frame, no jump.

Imports no other controller (AD-027): the `Application` wires the host.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Optional

from .. import head_controls
from ..animation import channels as kinds
from ..capture import compose, importer, lid_range, regions
from ..capture import source as csrc
from ..capture import sync, track_csv
from ..performer import analysis as an
from ..performer.vocabulary import MOVEMENT_OF, NAMES, german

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
    follow: Callable[[int], None]  # the animation shows this frame (the video drives)
    frame: Callable[[], int]  # the animation's current frame
    play_video: Callable[[], bool]  # play the video (refused - status - when not looked through)
    resume_clock: Callable[[], None]  # the timeline plays on its own clock from the current frame
    blocked: Callable[[], Optional[str]]  # why playback cannot run now (a morph view open, D12), None = it can
    #: reads a ``.facemesh.npz`` („Neu rechnen“ of a take that is not the loaded one), None = not possible here
    load_take: Callable[[Path], object] = lambda path: None
    head_ready: Callable[[], bool] = lambda: False  # a turned head carries its whole skin (else no head curves)

#: the source's settings say that the head's turn was part of the calculation
HEAD_SETTING = "head"
TEXT_HEAD = "ohne Kopfdrehung: erst im Abschnitt „Kopf“ auf „Kopf vorbereiten“"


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


def _plain(lids) -> Optional[dict]:
    """A lid range as the source's JSON gives it back."""
    return None if lids is None else {side: list(values) for side, values in lids.items()}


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
        self._found: dict = {}  # take name -> a file of that name is there (`finds_take`, asked by the panel per frame)
        self._paths: list = []  # every take file this session has loaded, newest first (`_take_of`)
        self._queue: list[int] = []  # capture layers waiting for „Neu rechnen“ (`resolve_all`)
        self._stale_key: Optional[tuple] = None
        self._stale: dict = {}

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

    def note_take(self, path) -> None:
        """A face mesh was loaded from `path`: „Neu rechnen“ finds it there again while another take is loaded."""
        path = Path(path)
        self._paths = [path, *(p for p in self._paths if p != path)]
        self._found.clear()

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

    def _take_of(self, src):
        """The asset of a capture layer's take: the loaded face mesh, else its file - where this session last read it,
        or beside the loaded face mesh (the same content by SHA-256, never by name alone). None = not found."""
        asset = self.loaded_take()
        if asset is not None and asset.path.name == src.take_name and self.take_sha256(asset) == src.take_sha256:
            return asset
        for path in self._places(src.take_name):
            other = self.host.load_take(path)
            if other is not None and self.take_sha256(other) == src.take_sha256:
                return other
        return None

    def _places(self, name: str) -> list:
        """The files a take called `name` may be: where this session read it, then beside every take it read."""
        places = [p for p in self._paths if p.name == name] + [p.with_name(name) for p in self._paths]
        return [p for p in dict.fromkeys(places) if p.is_file()]

    def finds_take(self, src) -> bool:
        """„Neu rechnen“ can look for the layer's take (a file of its name is there; the content is checked then)."""
        if src.take_name not in self._found:
            self._found[src.take_name] = bool(self._places(src.take_name))
        return self._found[src.take_name]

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

    def resolve_all(self) -> int:
        """„Neu rechnen“ for every capture layer that is out of date (`stale_layers`), one after the other, each its own
        Undo step; also for a take that is not the loaded one, when its file is found. Returns how many wait."""
        self._queue = [lid for lid in self.stale_layers() if lid not in self._queue]
        self._next_in_queue()
        return len(self._queue) + (1 if self._pending is not None else 0)

    def _next_in_queue(self) -> None:
        while self._queue and self._pending is None and self.services.interaction_owner is None:
            layer_id = self._queue.pop(0)
            if layer_id in self.stale_layers():  # it may have waited for a room to close
                self._request(RESOLVE, layer_id, None)

    @property
    def waiting(self) -> int:
        """How many layers wait for their „Neu rechnen“ (`resolve_all`)."""
        return len(self._queue)

    def stale_layers(self) -> dict:
        """{capture layer id: why its curves no longer fit} (German): solved with another state of the performer
        profile, or an expression drives another Gollum target by now. Read by the panel every frame, so it is kept
        until the animation, the profile or the bindings change."""
        animation = self.host.animation()
        solve = self.host.solve_source()
        if animation is None or isinstance(solve, str):
            return {}
        head, bound = self.host.bindings()
        key = (animation, solve.profile, solve.names, head, tuple(sorted((n, int(x)) for n, x in bound.items())),
               self.host.head_ready())
        old = self._stale_key
        if old is not None and old[0] is key[0] and old[1] is key[1] and old[2:] == key[2:]:
            return dict(self._stale)
        out = {}
        profile_sha = solve.profile.content_sha256
        lids = _plain(lid_range.of_profile(solve.profile))
        for layer, src in csrc.capture_layers(animation):
            if src.profile_sha256 and src.profile_sha256 != profile_sha:
                out[layer.id] = "mit einem anderen Stand des Darsteller-Profils gerechnet"
                continue
            if lids is not None and src.settings.get(lid_range.META_KEY) != lids:
                out[layer.id] = "noch ohne deinen eigenen Lidbereich gerechnet"
                continue
            if key[-1] and not src.settings.get(HEAD_SETTING):
                out[layer.id] = "noch ohne die Kopfdrehung gerechnet"
                continue
            waiting = {s.channel.ref[0] for s in layer.samples if s.channel.kind == kinds.EXPRESSION and s.channel.ref}
            if any(n in waiting or int(bound[n]) not in src.expressions for n in solve.names if n in bound):
                out[layer.id] = "ein Ausdruck hat seitdem ein anderes Gollum-Ziel"
        self._stale_key, self._stale = key, out
        return dict(out)

    def cancel(self) -> bool:
        self._queue = []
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
        animation = host.animation()
        asset, src = self.loaded_take(), None
        if mode == RESOLVE:
            layer = None if animation is None else animation.layer(layer_id)
            src = None if layer is None else csrc.of(layer)
            if isinstance(src, csrc.CaptureSource):
                asset = self._take_of(src) or asset
            else:
                src = None
        if asset is None:
            what = "ein Face Mesh" if mode != RESOLVE or src is None else f"›{src.take_name}‹"
            services.status(f"{label}: erst unter „Video und Face Mesh“ {what} laden")
            return False
        try:
            prep.check_take(asset)
        except prep.PrepError as exc:
            services.status(f"{label}: {str(exc).replace('Darsteller: ', '')}")
            return False
        take_sha = self.take_sha256(asset)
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
        lids = _plain(lid_range.of_profile(solve.profile))
        if lids is not None:
            settings[lid_range.META_KEY] = lids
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
        """Once per tick: a finished solve is applied here, on the main thread; then the next waiting „Neu rechnen“."""
        self._poll()
        if self._queue:
            self._next_in_queue()

    def _poll(self) -> None:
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
        lids = lid_range.of_profile(pending.solve.profile)
        head_ready = host.head_ready()
        opts = importer.Options(fps=pending.fps, start=pending.start, offset_s=pending.offset_s, lids=lids)
        eyes = track_csv.read(asset.path, asset.frame)
        plan = importer.plan(t_ms=asset.t_ms, face=asset.face, rows=result.rows, weights=result.weights,
                             jaw_deg=result.jaw_deg, names=pending.solve.names, eyes=eyes, rig=host.rig(), head=head,
                             bound=bound, opts=opts, has_eyes=host.has_eyes(), last_s=pending.last_s,
                             head_turn=importer.head_angles(asset.matrix, asset.face) if head_ready else None)
        settings = dict(pending.settings)
        if head_ready:  # also for a take without a head pose: it has been asked for, so the layer is up to date
            settings[HEAD_SETTING] = True
        if not plan.samples:
            services.status(f"{label}: nichts zu übernehmen" + (f" ({plan.notes[0]})" if plan.notes else ""))
            return False
        video_name, video_bytes = self._video_identity(host.video())
        profile = pending.solve.profile
        source = csrc.CaptureSource(
            take_name=asset.path.name, take_sha256=pending.take_sha256, fps=pending.fps, start=pending.start,
            frames=plan.frames, offset_s=pending.offset_s, profile_name=profile.display_name,
            profile_sha256=profile.content_sha256, vocabulary=VOCABULARY_ID, settings=settings,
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
        if not head_ready and head_controls.head_bone(host.rig()) is not None:
            parts.append(TEXT_HEAD)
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
        now = regions.weight_of(layer, src.expressions, region)
        if w == now:
            return False
        muted = {k: v for k, v in src.muted_regions.items() if k != region}
        if w == 0.0 and now not in (0.0, 1.0):
            muted[region] = now  # what „stumm“ off goes back to
        changed = replace(layer, source=replace(src, muted_regions=muted).to_text())
        for c in channels:
            changed = changed.with_channel_weight(c, w)
        return self.host.commit(animation.with_layer(changed), f"Region „{label}“ in „{layer.name}“: {what}")

    def gain_rows(self, layer_id: int, region: str) -> tuple:
        """`(key, label, gain)` of every channel group of `region` with a strength of its own (§23.2): each expression;
        a control region has one."""
        animation = self.host.animation()
        layer = None if animation is None else animation.layer(int(layer_id))
        src = None if layer is None else csrc.of(layer)
        if not isinstance(src, csrc.CaptureSource):
            return ()
        keys = {regions.gain_key(c, src.expressions) for c in regions.channels_of(layer, src.expressions, region)}
        order = {m: i for i, m in enumerate(NAMES)}
        return tuple((k, regions.LABELS.get(k) or german(k), src.gains.get(k, 1.0))
                     for k in sorted(keys - {None}, key=lambda k: order.get(k, -1)))

    def set_gain(self, layer_id: int, key: str, gain: float) -> bool:
        """The strength of one expression in a capture layer (1 = as recorded, up to `csrc.MAX_GAIN`), one Undo step."""
        animation = self.host.animation()
        layer = None if animation is None else animation.layer(int(layer_id))
        src = None if layer is None else csrc.of(layer)
        if not isinstance(src, csrc.CaptureSource):
            return False
        g = round(min(max(float(gain), 0.0), csrc.MAX_GAIN), 3)
        if g == src.gains.get(key, 1.0):
            return False
        gains = {k: v for k, v in src.gains.items() if k != key}
        if g != 1.0:
            gains[key] = g
        label = regions.LABELS.get(key) or (german(key) if key in MOVEMENT_OF else key)
        changed = replace(layer, source=replace(src, gains=gains).to_text())
        return self.host.commit(animation.with_layer(changed), f"Stärke „{label}“ in „{layer.name}“: {g:.0%}")

    def set_region_muted(self, layer_id: int, region: str, on: bool) -> bool:
        """„stumm“ of a region: 0 %, and off again the strength it had before (kept in the layer's source, so also
        after saving), one Undo step each."""
        animation = self.host.animation()
        layer = None if animation is None else animation.layer(int(layer_id))
        src = None if layer is None else csrc.of(layer)
        before = src.muted_regions.get(region, 1.0) if isinstance(src, csrc.CaptureSource) else 1.0
        return self.set_region_weight(layer_id, region, 0.0 if on else before)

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
        self._queue = []
        self._stale_key, self._stale = None, {}
        self.driving = False
        self._seen = None
        self.start_frame = None

    def shutdown(self) -> None:
        self._pending = None
        self.worker.shutdown()
