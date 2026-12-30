"""Deformation diagnostics (slice 1 of docs/research/ANATOMICAL_FACE_ANIMATION_2026-12-30.md, §17 there): the stretch /
compression colours on the shown surface (`mirai.strain`) and the functional face lines, performer beside character
(`mirai.strain_lines`). View state only: nothing here writes a mesh, a weight, a pose or a key, nothing is saved and
nothing is an Undo step. Names, texts and constants `PROVISIONAL`.

- **Colours.** `heat_for(room_heat)` decides what the one shading sink draws: a room's own map (Face Mapping's regions)
  first, then the strain while it is on, then the Weight Room's heatmap - so the strain can stay on while weights are
  painted. The reference is the undeformed form; under an open morph target the base's; or a form captured by hand.
- **Lines.** The character's traces come from its Face Mapping's last build, which lives for the session only: without
  it `line_hint` says what to do. The performer's come from the loaded take and its profile, prepared once on a worker
  (`_track`): head motion out, smoothed like the import, compared with the profile's neutral.
- **Which frame of the take:** a capture layer made from the loaded take gives the time (`capture.sync.take_time`, the
  import's own rule). Without one the two sides share no time: the performer shows the video's frame, no curve.
- **Curves.** A frame the timeline shows is measured as it goes by; `measure_course` steps through all of them. A
  change of weights, form, rig or keys makes a whole measured course the "before" one (`before`) and starts a new one.

Imports no other controller (AD-027): the `Application` wires the host.
"""

from __future__ import annotations

import concurrent.futures
import math
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

import numpy as np

from .. import strain
from .. import strain_lines as sl
from ..weight_heatmap import WeightHeat

#: while the course is measured, one app tick steps frames for this long (then the window draws)
COURSE_BUDGET_S = 0.030
#: more frames than this are measured with a stride (a curve on a screen shows no more)
COURSE_MAX_FRAMES = 600
#: the performer's face stands beside the character: this many of its widths to the side
BESIDE_WIDTHS = 1.35

HINT_NO_MAPPING = "Gollums Linien: \"Gesicht zuordnen\" einmal öffnen und die Berechnung abwarten (gilt bis zum Beenden)"
HINT_OTHER_OBJECT = "Gollums Linien: den zugeordneten Kopf bearbeiten"
HINT_NO_TAKE = "Darsteller: keine Aufnahme geladen (Face Mesh laden)"
HINT_NO_PROFILE = "Darsteller: kein Profil geladen (Darsteller oder Gesicht zuordnen)"
HINT_NO_TIME = "Darsteller zeigt das Videobild; eine Kurve braucht die importierte Aufnahme"


@dataclass
class StrainHost:
    """What the diagnostics need from the app (AD-027)."""

    shown_cage: Callable[[], object]  # the deformed cage the window shows, None = the rest shape
    morph_view: Callable[[], object]  # the open target view (`base_mesh`, `base_obj`) or None
    mapped: Callable[[], object]  # (derived, target, object id) of the Face Mapping's last build, or None
    face_mesh: Callable[[], object]  # the session's `FaceMeshReference` or None
    profile: Callable[[], object]  # the performer profile in use, or None
    capture_of: Callable[[object], object]  # the `CaptureSource` made from that take, or None
    frame: Callable[[], int]
    settings: Callable[[], object]  # the animation's settings (start, end, fps)
    show_frame: Callable[[int], None]  # evaluate a frame up to the shown cage, the video untouched
    pause: Callable[[], object]
    blocked: Callable[[], Optional[str]]  # why the timeline cannot be stepped now
    push_heat: Callable[[], None]


@dataclass(frozen=True)
class Track:
    """A whole take on the performer's side: `points` (N, 468, 3) aligned to the neutral (NaN = no face), `lines` (N, L)
    and `segments` (N, S) the changes of length."""

    points: np.ndarray
    lines: np.ndarray
    segments: np.ndarray


def prepare_track(asset, profile, sampler: sl.Sampler, cancel=None) -> Optional[Track]:
    """Worker thread: the take smoothed, every frame aligned to the profile's neutral, the lines measured."""
    from ..performer import one_euro, prep

    face = np.asarray(asset.face, dtype=bool)
    pts = one_euro.filter_take(asset.points, asset.t_ms, face, asset.resolution, asset.median_dt_ms)
    n = len(pts)
    points = np.full((n, 468, 3), np.nan, dtype=np.float32)
    lines = np.full((n, len(sampler.traces)), np.nan, dtype=np.float32)
    segments = np.full((n, len(sampler.first)), np.nan, dtype=np.float32)
    for r in np.flatnonzero(face):
        if cancel is not None and cancel.is_set():
            return None
        P = prep.aligned(pts[r], asset.matrix[r], asset.resolution, profile.depth_k, profile.neutral)
        points[r] = P
        lines[r], segments[r] = sampler.measure(sampler.points(P[sampler.vertices]))
    return Track(points, lines, segments)


@dataclass
class Course:
    """The character's line changes per animation frame, as far as measured."""

    frames: dict = field(default_factory=dict)  # frame -> (L,) float32
    whole: bool = False  # `measure_course` went through all of it
    changes: int = 0
    _table: tuple = (None, None, None)

    def add(self, frame: int, values: np.ndarray) -> None:
        self.frames[frame] = values
        self.changes += 1

    def series(self, k: int) -> tuple[np.ndarray, np.ndarray]:
        """(frames ascending, line `k`'s values); the same arrays until the course grows."""
        if self._table[0] != self.changes:
            frames = sorted(self.frames)
            table = np.array([self.frames[f] for f in frames], dtype=np.float64).reshape(len(frames), len(sl.LINES))
            self._table = (self.changes, np.array(frames, dtype=np.int64), {i: c for i, c in enumerate(table.T)})
        return self._table[1], self._table[2].get(k, np.zeros(0))


@dataclass
class _Run:
    frames: list
    back: int  # the frame to return to
    at: int = 0


@dataclass(frozen=True)
class LineRow:
    key: str
    label: str
    performer: Optional[float]
    character: Optional[float]
    problem: Optional[str]


class StrainController:
    def __init__(self, services, host: StrainHost) -> None:
        self.services = services
        self.host = host
        self.on = False
        self.heat = strain.StrainHeat()
        self.room_heat = None  # what a room last gave the sink
        self.lines_on = False
        self.selected = sl.DEFAULT_LINE
        # the character's side
        self.sampler: Optional[sl.Sampler] = None
        self._traces_of = None  # the build the traces come from
        self._traces: tuple = ()
        self._mesh = None  # the mesh the sampler reads its neutral from
        self._watch = None
        self._ids: list = []
        self._neutral: Optional[np.ndarray] = None
        self.points: Optional[np.ndarray] = None  # (k, 3) the trace points as shown
        self.values: Optional[np.ndarray] = None  # (L,)
        self.segments: Optional[np.ndarray] = None
        # the performer's side
        self.human = sl.Sampler(sl.performer_traces(), lambda v: _canonical()[np.asarray(v)])
        self.track: Optional[Track] = None
        self._track_key = None
        self._job = None  # (key, future, cancel, sampler)
        self._executor: Optional[concurrent.futures.ThreadPoolExecutor] = None
        self.track_failed: Optional[str] = None
        self.row: Optional[int] = None  # the take's row shown now
        # the curves
        self.course, self.before = Course(), None
        self._state = None  # the document state the course belongs to
        self._last_frame: Optional[int] = None
        self._series: Optional[tuple] = None
        self._source_of: tuple = (None, None)
        self.run: Optional[_Run] = None
        #: bumped when the drawn lines changed (the overlay follows it)
        self.revision = 0

    # -- the surface colours -------------------------------------------------------------------------------------------

    def set_on(self, on: bool) -> bool:
        on = bool(on)
        if on == self.on:
            return False
        self.on = on
        if on:
            self._show_heat()
        self.host.push_heat()
        if not on:
            self.heat.close()
        self.services.status("Stauchung und Dehnung: an" if on else "Stauchung und Dehnung: aus")
        return True

    def set_range(self, value: float) -> bool:
        changed = self.heat.set_range(value)
        self.revision += changed
        return changed

    @property
    def range(self) -> float:
        return self.heat.range

    @property
    def captured(self) -> bool:
        return self.heat.captured is not None

    def capture_reference(self) -> bool:
        """The form shown now becomes what the colours compare with (the session, not saved)."""
        if not self.on:
            return False
        mesh = self.services.scene.mesh
        ids, P = self._shown_positions(list(mesh.all_vertex_ids()))
        self.heat.capture(dict(zip(ids, map(tuple, P.tolist()))))
        self.services.status("Vergleich: diese Form (bis \"Ruheform\")")
        return True

    def rest_reference(self) -> bool:
        if not self.captured:
            return False
        self.heat.capture(None)
        self.services.status("Vergleich: Ruheform")
        return True

    def heat_for(self, room_heat):
        """What the shading sink draws (module docstring)."""
        if room_heat is not None and not isinstance(room_heat, WeightHeat):
            return room_heat
        return self.heat if self.on else room_heat

    def _show_heat(self) -> None:
        view = self.host.morph_view()
        services = self.services
        self.heat.show(services.scene.mesh, services.hidden_faces(), None if view is None else view.base_mesh)

    # -- the tick ------------------------------------------------------------------------------------------------------

    def before_sync(self) -> None:
        """Before the viewport syncs: the heat's target of this frame (an object switch, Hide, a morph view)."""
        if self.on:
            if self.captured and self.heat.mesh is not None and self.heat.mesh is not self.services.scene.mesh:
                self.heat.capture(None)  # the captured form belongs to the object it was taken from
            self._show_heat()
            self.host.push_heat()

    def after_sync(self) -> None:
        """After the viewport synced: the lines of the form it shows now."""
        self._poll_track()
        if not self.lines_on:
            return
        self._step_course()
        self._follow_character()
        self._sample()
        self._follow_performer()

    # -- the lines -----------------------------------------------------------------------------------------------------

    def set_lines(self, on: bool) -> bool:
        on = bool(on)
        if on == self.lines_on:
            return False
        self.lines_on = on
        self.revision += 1
        if not on:
            self.cancel_course()
            self._release_character()
        self.services.status("Gesichtslinien: an" if on else "Gesichtslinien: aus")
        return True

    def select(self, key: str) -> bool:
        if key not in sl.BY_KEY or key == self.selected:
            return False
        self.selected = key
        self.revision += 1
        return True

    def index_of(self, key: str) -> int:
        return [line.key for line in sl.LINES].index(key)

    def line_hint(self) -> Optional[str]:
        """Why the character has no lines now, None = it has."""
        if self.sampler is not None:
            return None
        mapped = self.host.mapped()
        return HINT_NO_MAPPING if mapped is None else HINT_OTHER_OBJECT

    def performer_hint(self) -> Optional[str]:
        ref = self.host.face_mesh()
        if ref is None:
            return HINT_NO_TAKE
        if self.host.profile() is None:
            return HINT_NO_PROFILE
        if self.track_failed:
            return f"Darsteller: {self.track_failed}"
        if self.track is None:
            return "Darsteller: rechnet ..."
        return None if self._source(ref.asset) is not None else HINT_NO_TIME

    def rows(self) -> tuple[LineRow, ...]:
        out = []
        human = None if self.track is None or self.row is None else self.track.lines[self.row]
        for k, line in enumerate(sl.LINES):
            problem = None if self.sampler is None else self.sampler.traces[k].problem
            out.append(LineRow(line.key, line.label, _number(None if human is None else human[k]),
                               _number(None if self.values is None else self.values[k]), problem))
        return tuple(out)

    def _release_character(self) -> None:
        if self._watch is not None:
            self._watch.close()
        self._watch = self._mesh = self.sampler = self._neutral = None
        self.points = self.values = self.segments = None

    def _follow_character(self) -> None:
        """The character's traces: from the mapping's build, read on the edit object's undeformed form."""
        mapped, view, scene = self.host.mapped(), self.host.morph_view(), self.services.scene
        head = scene.edit_object_id if view is None else view.base_obj.id
        if mapped is None or mapped[2] != head:
            if self.sampler is not None or self._mesh is not None:
                self._release_character()
                self.revision += 1
            return
        derived, target, _ = mapped
        if derived is not self._traces_of:
            self._traces_of = derived
            outer = target.T[np.asarray(derived.outer)[target.T].all(1)]
            self._traces = sl.traces_from_fit(derived.fit.S_fit, target.V, outer, target.vids, target.eye_radius,
                                              derived.proposal["contours"])
            self._mesh = None
        mesh = scene.mesh if view is None else view.base_mesh
        change = None if self._watch is None or mesh is not self._mesh else self._watch.take()
        if change is None or change.vertices or change.edges or change.faces:
            if mesh is not self._mesh:
                if self._watch is not None:
                    self._watch.close()
                self._mesh, self._watch = mesh, mesh.watch()
            self._build_sampler(mesh)
            self._outdate()
        elif change.layers_touched:
            self._outdate()

    def _build_sampler(self, mesh) -> None:
        from core.ids import VertexId

        def neutral(vertices):
            ids = [VertexId(int(v)) for v in np.asarray(vertices)]
            if not all(map(mesh.is_valid_vertex, ids)):
                return None
            return np.array([mesh.vertex_position(v) for v in ids], dtype=np.float64).reshape(-1, 3)

        self.sampler = sl.Sampler(self._traces, neutral)
        self._ids = [VertexId(int(v)) for v in self.sampler.vertices]
        self._neutral = neutral(self.sampler.vertices)
        self.points = None

    def _shown_positions(self, ids) -> tuple[list, np.ndarray]:
        cage = self.host.shown_cage()
        if cage is not None:
            try:
                return ids, np.asarray(cage.position_array()[cage.table_slots(ids)], dtype=np.float64)
            except KeyError:
                pass  # behind the topology for this frame
        read = self.services.scene.mesh.vertex_position
        return ids, np.array([read(v) for v in ids], dtype=np.float64).reshape(-1, 3)

    def _sample(self) -> None:
        """The lines on the form shown now; a frame the timeline just reached goes into the course."""
        frame = self.host.frame()
        if self.sampler is None:
            self._last_frame = frame
            return
        if self.host.shown_cage() is None and self.host.morph_view() is None:
            P = self._neutral
        else:
            P = self._shown_positions(self._ids)[1]
        points = self.sampler.points(P)
        if self.points is None or not np.array_equal(points, self.points):
            self.points = points
            self.values, self.segments = self.sampler.measure(points)
            self.revision += 1
        state = self._document_state()
        if self._state is None or any(a is not b for a, b in zip(state, self._state)):
            if self._state is not None:
                self._outdate()
            self._state = state
        if frame != self._last_frame and self.host.blocked() is None:
            self.course.add(frame, np.asarray(self.values, dtype=np.float32))
        self._last_frame = frame

    def _document_state(self) -> tuple:
        scene = self.services.scene
        return scene.animation, scene.rig

    def _outdate(self) -> None:
        """What the course was measured on has changed: a whole one becomes the "before" one, the few frames of a scrub
        are dropped (an earlier "before" stays)."""
        if self.course.whole:
            self.before = self.course
        self.course = Course()

    def forget_before(self) -> None:
        self.before = None

    # -- the course ----------------------------------------------------------------------------------------------------

    @property
    def course_busy(self) -> bool:
        return self.run is not None

    @property
    def course_progress(self) -> float:
        return 0.0 if self.run is None else self.run.at / max(1, len(self.run.frames))

    def measure_course(self) -> bool:
        """Step through the timeline and measure every frame (the real pose, morphs and corrections); the shown frame
        comes back at the end. The video is not moved."""
        if self.run is not None:
            return False
        reason = self.host.blocked()
        if reason is None and self.sampler is None:
            reason = self.line_hint()
        if reason is not None:
            self.services.status(reason)
            return False
        self.host.pause()
        settings = self.host.settings()
        count = settings.end - settings.start + 1
        stride = max(1, math.ceil(count / COURSE_MAX_FRAMES))
        frames = list(range(settings.start, settings.end + 1, stride))
        if frames[-1] != settings.end:
            frames.append(settings.end)
        self.run = _Run(frames, self.host.frame())
        self.services.status(f"Verlauf messen: {len(frames)} Bilder")
        return True

    def cancel_course(self) -> bool:
        run, self.run = self.run, None
        if run is None:
            return False
        self.host.show_frame(run.back)
        self._last_frame = run.back
        return True

    def _step_course(self) -> None:
        run = self.run
        if run is None:
            return
        reason = self.host.blocked()
        if reason is not None or self.sampler is None:
            self.cancel_course()
            self.services.status(reason or "Verlauf messen abgebrochen")
            return
        t0 = time.perf_counter()
        while run.at < len(run.frames):
            frame = run.frames[run.at]
            self.host.show_frame(frame)
            self._last_frame = None
            self._sample()
            run.at += 1
            if time.perf_counter() - t0 > COURSE_BUDGET_S:
                return
        self.course.whole = True
        self.cancel_course()
        self.services.status(f"Verlauf gemessen ({len(run.frames)} Bilder)")

    # -- the performer -------------------------------------------------------------------------------------------------

    def _follow_performer(self) -> None:
        ref, profile = self.host.face_mesh(), self.host.profile()
        asset = None if ref is None else ref.asset
        key = None if asset is None or profile is None else (asset, profile)
        if not _same(key, self._track_key):
            self._cancel_track()
            self._track_key, self.track, self.track_failed, self.row = key, None, None, None
            self.revision += 1
            if key is not None:
                self._start_track(key)
        row = self._row_now(ref)
        if row != self.row:
            self.row = row
            self.revision += 1

    def _source(self, asset):
        """The capture layer's source for the loaded take (looked up again only when the take or the layers changed:
        the lookup reads the file's state)."""
        key = (asset, self.services.scene.animation)
        if not _same(key, self._source_of[0]):
            self._source_of = (key, self.host.capture_of(asset))
        return self._source_of[1]

    def _row_now(self, ref) -> Optional[int]:
        if self.track is None:
            return None
        source = self._source(ref.asset)
        row = ref.index if source is None else self._row_at(ref.asset, source, self.host.frame())
        return row if row is not None and np.isfinite(self.track.points[row, 0, 0]) else None

    @staticmethod
    def _row_at(asset, source, frame: int) -> Optional[int]:
        from ..capture import sync

        return asset.index_at(1000.0 * sync.take_time(frame, source.start, source.fps, source.offset_s))

    def performer_series(self, k: int) -> tuple[np.ndarray, np.ndarray]:
        """(frames, values) of line `k` over the timeline's range; empty without a shared time. The same arrays until
        the take, its place on the timeline or the range changes."""
        ref = self.host.face_mesh()
        source = None if ref is None or self.track is None else self._source(ref.asset)
        if source is None:
            return np.zeros(0, dtype=np.int64), np.zeros(0)
        settings = self.host.settings()
        what, span = (self.track, source), (settings.start, settings.end)
        if self._series is None or not _same(self._series[0], what) or self._series[1] != span:
            pairs = [(f, r) for f in range(span[0], span[1] + 1)
                     if (r := self._row_at(ref.asset, source, f)) is not None]
            table = np.array(pairs, dtype=np.int64).reshape(-1, 2)
            values = self.track.lines[table[:, 1]].astype(np.float64).T
            self._series = (what, span, table[:, 0], {i: row for i, row in enumerate(values)})
        return self._series[2], self._series[3][k]

    def _start_track(self, key) -> None:
        asset, profile = key
        if asset.matrix is None:
            self.track_failed = "die Aufnahme hat keine Kopfmatrizen"
            return
        if self._executor is None:
            self._executor = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="strain-lines")
        neutral = np.asarray(profile.neutral, dtype=np.float64)
        sampler = sl.Sampler(sl.performer_traces(), lambda v: neutral[np.asarray(v)])
        cancel = threading.Event()
        self._job = (key, self._executor.submit(prepare_track, asset, profile, sampler, cancel), cancel, sampler)

    def _cancel_track(self) -> None:
        if self._job is not None:
            self._job[2].set()
            self._job = None

    def _poll_track(self) -> None:
        if self._job is None or not self._job[1].done():
            return
        (key, future, _cancel, sampler), self._job = self._job, None
        if not _same(key, self._track_key):
            return
        try:
            self.track, self.human = future.result(), sampler
        except Exception as error:  # noqa: BLE001 - a bad take must not kill the tick
            self.track_failed = f"nicht lesbar ({type(error).__name__})"
        self.revision += 1

    def wait_track(self, timeout: Optional[float] = None) -> None:
        if self._job is not None:
            concurrent.futures.wait([self._job[1]], timeout=timeout)

    # -- what the overlay draws ----------------------------------------------------------------------------------------

    def drawn(self) -> tuple:
        """((segments, RGB, wide), wire points): `segments` (n, 2, 3) of both faces in the head's object space, `wire` the
        performer's 468 points beside the head or None."""
        starts, colours, wide = [], [], []
        wire = None
        k = self.index_of(self.selected)
        if self.sampler is not None and self.points is not None:
            self._add(starts, colours, wide, self.sampler, self.points, self.segments, k)
        place = self._placement()
        if place is not None and self.track is not None and self.row is not None:
            P = place(np.asarray(self.track.points[self.row], dtype=np.float64))
            wire = P.astype(np.float32)
            self._add(starts, colours, wide, self.human, self.human.points(P[self.human.vertices]),
                      self.track.segments[self.row], k)
        if not starts:
            return (np.zeros((0, 2, 3), np.float32), np.zeros((0, 3), np.float32), np.zeros(0, bool)), wire
        return (np.concatenate(starts), np.concatenate(colours), np.concatenate(wide)), wire

    def _add(self, starts, colours, wide, sampler, points, values, selected: int) -> None:
        starts.append(np.stack([points[sampler.first], points[sampler.first + 1]], 1).astype(np.float32))
        colours.append(strain.colors(values, self.range)[:, :3])
        wide.append(sampler.owner == selected)

    def _placement(self):
        """The performer's space -> beside the head, at its size (the mapping's own similarity)."""
        from ..face_retarget import source as mf

        mapped = self.host.mapped()
        if mapped is None or self.sampler is None:
            return None
        fit = mapped[0].fit
        shift = np.array([BESIDE_WIDTHS * float(np.ptp(fit.S_sim[:, 0])), 0.0, 0.0])
        return lambda P: mf.apply(fit.srt, P) + shift

    # -- lifecycle -----------------------------------------------------------------------------------------------------

    def reset(self) -> None:
        """A new scene: the switches stay, everything measured goes."""
        self.run = None
        self.heat.close()
        self.heat.captured = None
        self.room_heat = None
        self._release_character()
        self._traces_of, self._traces = None, ()
        self.course, self.before, self._state, self._last_frame = Course(), None, None, None
        self.revision += 1

    def shutdown(self) -> None:
        self._cancel_track()
        if self._executor is not None:
            self._executor.shutdown(wait=False, cancel_futures=True)
            self._executor = None
        self.heat.close()
        self._release_character()


def _canonical() -> np.ndarray:
    from ..face_retarget import canonical

    return canonical.load()[0]


def _number(value) -> Optional[float]:
    return None if value is None or not math.isfinite(value) else float(value)


def _same(a: Optional[tuple], b: Optional[tuple]) -> bool:
    if a is None or b is None:
        return a is b
    return len(a) == len(b) and all(x is y for x, y in zip(a, b))
