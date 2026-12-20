"""The background build (AD-051 §9.1, E-7): one worker thread owned by the room, snapshot in, snapshot out.

- `BuildInput` is immutable and holds arrays only (the head as `target.TargetArrays`, the canonical face, the intent's
  `PairSet`, the `Algorithm`, an optional cached proposal and the input hash). The worker never sees a `Mesh`, a
  `Scene` or the room.
- `BuildWorker.request` starts a job on a `concurrent.futures.ThreadPoolExecutor(max_workers=1)` (stdlib, as
  `paint/uv_transfer`), or - while one runs - keeps it as the **one pending** job (a newer request replaces it).
- Cancellation: a `threading.Event` checked between the stages (proposer, each stiffness step of the fit, each chunk of
  the correspondence, each factorisation); a cancelled job returns nothing. One big NumPy call (a dense inverse,
  ~0.2-0.5 s) is not interruptible: that is the cancellation latency.
- `BuildWorker.poll` runs on the main thread (the room's `frame()` tick): it hands back a finished job's `JobResult`
  and starts the pending job. Applying it - only when its hash equals the current state's - is the caller's.
"""

from __future__ import annotations

import concurrent.futures
import threading
import time
from dataclasses import dataclass
from typing import Optional

import numpy as np

from . import retargeter as rt
from .register import Cancelled
from .target import TargetArrays

PROPOSE, BUILD = "propose", "build"


@dataclass(frozen=True)
class BuildInput:
    kind: str  # PROPOSE (rule markers only) or BUILD (proposer if needed, fit, correspondence, factorisations)
    target: TargetArrays
    canonical: np.ndarray
    topology: np.ndarray
    algorithm: rt.Algorithm
    pairs: Optional[rt.PairSet] = None
    proposal: Optional[dict] = None
    inputs_sha256: str = ""


@dataclass(frozen=True)
class JobResult:
    kind: str
    inputs_sha256: str
    value: object = None  # the proposal (dict) or the `Derived`
    error: Optional[str] = None
    cancelled: bool = False
    seconds: float = 0.0
    thread: str = ""  # the worker thread's name (the tests check that applying happens elsewhere)


def run(job: BuildInput, cancel: threading.Event, stage=lambda s: None) -> JobResult:
    """One job, synchronously (the worker thread's body; also usable directly in tests)."""
    t0 = time.perf_counter()
    name = threading.current_thread().name
    try:
        if job.kind == PROPOSE:
            stage("proposer")
            value = rt.propose(job.target, cancel.is_set)
        else:
            value = rt.build(job.target, job.canonical, job.topology, job.pairs, job.algorithm, job.proposal,
                             cancel.is_set, stage, job.inputs_sha256)
    except Cancelled:
        return JobResult(job.kind, job.inputs_sha256, cancelled=True, seconds=time.perf_counter() - t0, thread=name)
    except (np.linalg.LinAlgError, ValueError, IndexError, KeyError) as exc:  # singular system, too few pairs
        return JobResult(job.kind, job.inputs_sha256, error=f"{type(exc).__name__}: {exc}",
                         seconds=time.perf_counter() - t0, thread=name)
    return JobResult(job.kind, job.inputs_sha256, value, seconds=time.perf_counter() - t0, thread=name)


class BuildWorker:
    """At most one running job and one pending one (module docstring)."""

    def __init__(self) -> None:
        self._executor: Optional[concurrent.futures.ThreadPoolExecutor] = None
        self._future: Optional[concurrent.futures.Future] = None
        self._cancel: Optional[threading.Event] = None
        self._job: Optional[BuildInput] = None
        self._pending: Optional[BuildInput] = None
        #: the running job's stage (written by the worker thread, read by the panel)
        self.stage: Optional[str] = None
        self.started_at: Optional[float] = None

    @property
    def busy(self) -> bool:
        return self._future is not None

    @property
    def job(self) -> Optional[BuildInput]:
        return self._job

    @property
    def pending(self) -> Optional[BuildInput]:
        return self._pending

    def request(self, job: BuildInput) -> None:
        if self._future is None:
            self._start(job)
        else:
            self._pending = job

    def _start(self, job: BuildInput) -> None:
        if self._executor is None:
            self._executor = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="face-map")
        cancel = threading.Event()
        self._cancel, self._job = cancel, job
        self.stage, self.started_at = "start", time.perf_counter()

        def stage(name: str) -> None:
            self.stage = name

        self._future = self._executor.submit(run, job, cancel, stage)

    def poll(self) -> Optional[JobResult]:
        """A finished job's result (once), else None; starts the pending job after one finished."""
        future = self._future
        if future is None or not future.done():
            return None
        self._future, self._cancel, self._job, self.stage = None, None, None, None
        try:
            result = future.result()
        except Exception as exc:  # noqa: BLE001 - a bug in the maths must not kill the room's tick
            result = JobResult(BUILD, "", error=f"{type(exc).__name__}: {exc}")
        pending, self._pending = self._pending, None
        if pending is not None:
            self._start(pending)
        return result

    def cancel(self) -> bool:
        """Cancel the running job (it returns nothing) and drop the pending one. True = something was running."""
        self._pending = None
        if self._cancel is not None:
            self._cancel.set()
            return True
        return False

    def wait(self, timeout: float | None = None) -> None:
        """Block until the running job ended (tests; closing a scene does not wait)."""
        if self._future is not None:
            concurrent.futures.wait([self._future], timeout=timeout)

    def shutdown(self) -> None:
        self.cancel()
        if self._executor is not None:
            self._executor.shutdown(wait=False, cancel_futures=True)
            self._executor = None
        self._future, self._cancel, self._job, self.stage = None, None, None, None
