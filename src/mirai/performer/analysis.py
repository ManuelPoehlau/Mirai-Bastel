"""The whole-take analysis behind the strip „Lücke“ (AD-053 §5.7, §12.2): every frame of a take prepared, solved and
measured against the performer set, on one worker thread (snapshot in, snapshot out - the Face Mapping build's pattern,
`face_retarget.worker`). The frame shown in the viewport is computed on the main thread on its own (one frame is
cheap); this job only fills the strip, so nothing waits for it.

Cancellation: a `threading.Event` checked every `CHUNK` frames; a cancelled job returns nothing.
"""

from __future__ import annotations

import concurrent.futures
import threading
import time
from dataclasses import dataclass
from typing import Optional

import numpy as np

from . import gap, one_euro, prep
from .solver import Settings, Solver

CHUNK = 64


class Cancelled(Exception):
    pass


@dataclass(frozen=True)
class Job:
    key: tuple  # what the result belongs to (the room compares it before applying)
    points: np.ndarray  # (N, L, 3) the take's landmarks (raw)
    t_ms: np.ndarray
    face: np.ndarray
    matrices: np.ndarray
    resolution: tuple[int, int]
    median_dt_ms: float
    smooth: bool
    filtered: Optional[np.ndarray]  # already filtered landmarks (cached by the room), None = filter here if `smooth`
    depth_k: float
    neutral: np.ndarray
    shapes: np.ndarray
    noise: np.ndarray
    names: tuple[str, ...]
    settings: Settings
    prior: Optional[np.ndarray]  # (N, K) scores of the active names, None = no prior


@dataclass(frozen=True)
class Result:
    key: tuple
    rows: np.ndarray = None  # (F,) take rows with a face
    weights: np.ndarray = None  # (F, K)
    gaps: np.ndarray = None  # (F, 21) float32
    filtered: Optional[np.ndarray] = None  # the filtered landmarks when this job filtered them
    error: Optional[str] = None
    seconds: float = 0.0
    jaw_deg: np.ndarray = None  # (F,) the jaw's opening angle per row (the capture import's jaw, AD-053 §6.3)


def run(job: Job, cancel: threading.Event, progress=lambda f: None) -> Result:
    t0 = time.perf_counter()
    filtered = None
    pts = job.points
    if job.smooth:
        if job.filtered is not None:
            pts = job.filtered
        else:
            pts = filtered = one_euro.filter_take(job.points, job.t_ms, job.face, job.resolution, job.median_dt_ms)
    if cancel.is_set():
        raise Cancelled
    rows = np.nonzero(np.asarray(job.face, dtype=bool))[0]
    solver = Solver(job.neutral, job.shapes, job.names, job.settings)
    W = np.zeros((len(rows), solver.K))
    G = np.zeros((len(rows), len(gap.REGIONS)), dtype=np.float32)
    J = np.zeros(len(rows))
    for s in range(0, len(rows), CHUNK):
        if cancel.is_set():
            raise Cancelled
        chunk = rows[s:s + CHUNK]
        frames = [prep.frame(pts[r], job.matrices[r], job.resolution, job.depth_k, job.neutral) for r in chunk]
        X = np.stack([fr.residual for fr in frames])
        P = None if job.prior is None else job.prior[chunk]
        w, rebuilt = solver.fit(X, P)
        W[s:s + len(chunk)] = w
        G[s:s + len(chunk)] = gap.region_gaps(X, rebuilt, job.noise, job.neutral)
        J[s:s + len(chunk)] = [fr.jaw_deg for fr in frames]
        progress((s + len(chunk)) / max(len(rows), 1))
    return Result(job.key, rows, W, G, filtered, seconds=time.perf_counter() - t0, jaw_deg=J)


class AnalysisWorker:
    """At most one running job and one pending one; `poll` on the main thread hands back a finished result."""

    def __init__(self, name: str = "performer") -> None:
        self._name = name
        self._executor: Optional[concurrent.futures.ThreadPoolExecutor] = None
        self._future: Optional[concurrent.futures.Future] = None
        self._cancel: Optional[threading.Event] = None
        self._pending: Optional[Job] = None
        self.job: Optional[Job] = None
        self.progress = 0.0  # written by the worker thread

    @property
    def busy(self) -> bool:
        return self._future is not None

    def request(self, job: Job) -> None:
        if self._future is None:
            self._start(job)
        else:
            if self._cancel is not None:
                self._cancel.set()  # the running one is outdated
            self._pending = job

    def _start(self, job: Job) -> None:
        if self._executor is None:
            self._executor = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix=self._name)
        self._cancel, self.job, self.progress = threading.Event(), job, 0.0
        cancel = self._cancel

        def body() -> Optional[Result]:
            try:
                return run(job, cancel, lambda f: setattr(self, "progress", f))
            except Cancelled:
                return None
            except (np.linalg.LinAlgError, ValueError, IndexError) as exc:
                return Result(job.key, error=f"{type(exc).__name__}: {exc}")

        self._future = self._executor.submit(body)

    def poll(self) -> Optional[Result]:
        future = self._future
        if future is None or not future.done():
            return None
        self._future, self._cancel, self.job = None, None, None
        try:
            result = future.result()
        except Exception as exc:  # noqa: BLE001 - a bug in the maths must not kill the tick
            result = Result((), error=f"{type(exc).__name__}: {exc}")
        pending, self._pending = self._pending, None
        if pending is not None:
            self._start(pending)
        return result

    def cancel(self) -> None:
        self._pending = None
        if self._cancel is not None:
            self._cancel.set()

    def wait(self, timeout: float | None = None) -> None:
        if self._future is not None:
            concurrent.futures.wait([self._future], timeout=timeout)

    def shutdown(self) -> None:
        self.cancel()
        if self._executor is not None:
            self._executor.shutdown(wait=False, cancel_futures=True)
            self._executor = None
        self._future, self._cancel, self.job = None, None, None


class FilterWorker:
    """„Glätten“ on its own thread: the landmarks of one take filtered (`one_euro.filter_take`), whether or not the
    strip „Lücke“ is on. Before 2026-12-28 the filter ran only inside the strip's job, so with „Lücken“ off the panel
    said „rechnet ...“ for ever (Manu: „glätten dauert immer scheinbar ewig, da steht immer nur, "rechnet..."“)."""

    def __init__(self) -> None:
        self._executor: Optional[concurrent.futures.ThreadPoolExecutor] = None
        self._future: Optional[concurrent.futures.Future] = None
        self.key = None
        self.progress = 0.0  # written by the worker thread

    @property
    def busy(self) -> bool:
        return self._future is not None

    def request(self, key, points, t_ms, face, resolution, median_dt_ms) -> None:
        """Start filtering for `key` unless that key is already being filtered (one at a time; a different key waits
        until the running one is polled)."""
        if self._future is not None:
            return
        if self._executor is None:
            self._executor = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="performer-filter")
        self.key, self.progress = key, 0.0
        self._future = self._executor.submit(one_euro.filter_take, points, t_ms, face, resolution, median_dt_ms,
                                             progress=lambda f: setattr(self, "progress", f))

    def poll(self):
        """(key, filtered landmarks) once finished, else None; an error gives (key, None)."""
        future = self._future
        if future is None or not future.done():
            return None
        key, self._future, self.key = self.key, None, None
        try:
            return key, future.result()
        except Exception:  # noqa: BLE001 - a bad take must not kill the tick
            return key, None

    def wait(self, timeout: float | None = None) -> None:
        if self._future is not None:
            concurrent.futures.wait([self._future], timeout=timeout)

    def shutdown(self) -> None:
        if self._executor is not None:
            self._executor.shutdown(wait=False, cancel_futures=True)
            self._executor = None
        self._future, self.key = None, None
