"""Shared helpers: model file, landmarker creation, camera, meters, statistics, machine header.

Imports MediaPipe lazily (``import_mediapipe``) so that replay.py and the tests run without it.
"""

from __future__ import annotations

import hashlib
import os
import platform
import statistics
import sys
import time
import urllib.request
from typing import Callable, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(HERE, "models")
MODEL_PATH = os.path.join(MODEL_DIR, "face_landmarker.task")
# Pinned model: float16 version 1 (identical to ".../latest/" on 2026-12-17). 3 758 596 bytes.
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/"
             "face_landmarker.task")
MODEL_SHA256 = "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff"
RESULTS_DIR = os.path.join(HERE, "results")
RECORDINGS_DIR = os.path.join(HERE, "recordings")

RESOLUTIONS = {"640x480": (640, 480), "480x360": (480, 360), "320x240": (320, 240), "1280x720": (1280, 720)}


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_model(path: str = MODEL_PATH) -> str:
    """Download the pinned model once (3.6 MB) and check its hash."""
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        print(f"Lade Modell / downloading model: {MODEL_URL}")
        tmp = path + ".part"
        urllib.request.urlretrieve(MODEL_URL, tmp)
        os.replace(tmp, path)
    if os.path.abspath(path) == os.path.abspath(MODEL_PATH):
        digest = sha256(path)
        if digest != MODEL_SHA256:
            raise SystemExit(f"Model hash mismatch: {digest} (expected {MODEL_SHA256}). Delete {path} and retry.")
    return path


_MP = None


def import_mediapipe():
    """-> (mediapipe module, vision module, BaseOptions, import seconds)."""
    global _MP
    if _MP is None:
        t0 = time.perf_counter()
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision
        _MP = (mp, vision, BaseOptions, time.perf_counter() - t0)
    return _MP


def create_landmarker(mode: str = "video", model: Optional[str] = None, callback: Optional[Callable] = None,
                      num_faces: int = 1, blendshapes: bool = True):
    """mode: image | video | live_stream. CPU delegate always (the 9800 GTX is not usable for this, see report).
    ``blendshapes=False`` skips MediaPipe's blendshape network (benchmark.py --no-blendshapes measures its cost)."""
    mp, vision, BaseOptions, _ = import_mediapipe()
    running = {"image": vision.RunningMode.IMAGE, "video": vision.RunningMode.VIDEO,
               "live_stream": vision.RunningMode.LIVE_STREAM}[mode]
    opts = vision.FaceLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=model or ensure_model(), delegate=BaseOptions.Delegate.CPU),
        running_mode=running, num_faces=num_faces,
        output_face_blendshapes=blendshapes, output_facial_transformation_matrixes=True,
        result_callback=callback if mode == "live_stream" else None)
    return vision.FaceLandmarker.create_from_options(opts)


def to_mp_image(rgb):
    mp, _, _, _ = import_mediapipe()
    return mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)


def oriented(size, shape) -> tuple:
    """A (w, h) processing size turned to the frame's orientation: a portrait phone frame (480x640) asked for
    "480x360" becomes 360x480, never a squashed 480x360. ``shape`` = numpy frame shape (h, w, ...)."""
    w, h = size
    fh, fw = shape[0], shape[1]
    return (min(w, h), max(w, h)) if fh > fw else (max(w, h), min(w, h))


def open_camera(index: int, width: int, height: int, backend: str = "dshow"):
    """-> (cv2.VideoCapture, actual (w, h)). The camera may deliver a different size than asked; the caller then
    scales the frame (and reports both)."""
    import cv2
    api = {"dshow": cv2.CAP_DSHOW, "msmf": cv2.CAP_MSMF, "any": cv2.CAP_ANY}[backend]
    if not sys.platform.startswith("win"):
        api = cv2.CAP_ANY
    cap = cv2.VideoCapture(index, api)
    if not cap.isOpened():
        raise SystemExit(f"Kamera {index} laesst sich nicht oeffnen (backend {backend}). "
                         f"Andere Nummer mit --camera 1 oder --backend msmf versuchen.")
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    ok, frame = cap.read()
    if not ok:
        raise SystemExit("Kamera liefert kein Bild.")
    return cap, (frame.shape[1], frame.shape[0])


SERVICE_PROCESS = "rbe_capture_service.exe"  # the Darts capture service (phone decode): its CPU counts too


class Meters:
    """Process CPU (% of the whole machine, 100 = all cores busy; also per-core sum) and memory (RSS).
    ``other``: name of a second process to watch (the phone capture service) -> ``cpu_other`` / ``rss_other_mb``."""

    def __init__(self, other: Optional[str] = None):
        self.other_name = other
        self.other = None
        try:
            import psutil
            self.proc = psutil.Process()
            self.ncpu = psutil.cpu_count() or 1
            self.proc.cpu_percent(None)
            psutil.cpu_percent(None)
            self._psutil = psutil
        except ImportError:  # psutil is in requirements.txt; still work without it
            self.proc = None

    def _other(self):
        if self.other is not None and self.other.is_running():
            return self.other
        self.other = None
        for p in self._psutil.process_iter(["name"]):
            if (p.info.get("name") or "").lower() == self.other_name.lower():
                self.other = p
                p.cpu_percent(None)  # first call primes the counter
                return None
        return None

    def sample(self) -> dict:
        if self.proc is None:
            return dict(cpu_proc=None, cpu_sys=None, rss_mb=None)
        cpu = self.proc.cpu_percent(None)  # sum over cores, up to ncpu*100
        out = dict(cpu_proc=cpu / self.ncpu, cpu_proc_cores=cpu, cpu_sys=self._psutil.cpu_percent(None),
                   rss_mb=self.proc.memory_info().rss / 2 ** 20, threads=self.proc.num_threads())
        if self.other_name:
            out.update(cpu_other=None, rss_other_mb=None)
            try:
                o = self._other()
                if o is not None:
                    out.update(cpu_other=o.cpu_percent(None) / self.ncpu, rss_other_mb=o.memory_info().rss / 2 ** 20)
            except self._psutil.Error:
                self.other = None
        return out


def stats(values) -> dict:
    v = sorted(x for x in values if x is not None)
    if not v:
        return dict(n=0)

    def pct(p):
        k = (len(v) - 1) * p
        lo = int(k)
        hi = min(lo + 1, len(v) - 1)
        return v[lo] + (v[hi] - v[lo]) * (k - lo)

    return dict(n=len(v), mean=statistics.fmean(v), min=v[0], p50=pct(0.5), p95=pct(0.95), max=v[-1],
                std=statistics.pstdev(v) if len(v) > 1 else 0.0)


def machine_header() -> dict:
    info = dict(time=time.strftime("%Y-%m-%d %H:%M:%S"), python=sys.version.split()[0], platform=platform.platform(),
                processor=platform.processor(), machine=platform.machine(), cpu_count=os.cpu_count())
    try:
        import cv2
        import numpy
        info.update(numpy=numpy.__version__, opencv=cv2.__version__)
    except ImportError:
        pass
    try:
        from importlib.metadata import version
        info["mediapipe"] = version("mediapipe")
    except Exception:  # noqa: BLE001
        pass
    if sys.platform.startswith("win"):
        try:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            info["cpu_name"] = winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    elif os.path.exists("/proc/cpuinfo"):
        with open("/proc/cpuinfo", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.startswith("model name"):
                    info["cpu_name"] = line.split(":", 1)[1].strip()
                    break
    return info


def is_reference_pc(header: dict) -> bool:
    return "Q9550" in header.get("cpu_name", "")


class FrameGrabber:
    """Background thread that takes every frame a source delivers, at the source's own rate.

    ``read_fn()`` -> (frame or None, info dict); it may block (camera) or time out (phone pipe: None = no new frame).
    Each frame gets ``info["recv"]`` (perf_counter seconds) and goes to ``on_frame(frame, info)`` in this thread
    (eye_test.py records the protocol video there at full rate). The consumer (MediaPipe) only ever takes the newest
    frame with ``newest``; frames it never took are counted in ``unused``. The source is only touched by this thread."""

    def __init__(self, read_fn, on_frame=None):
        import threading
        self._read = read_fn
        self._on_frame = on_frame
        self._cond = threading.Condition()
        self._latest = None
        self.count = 0          # frames delivered by the source
        self.taken = 0          # frames the consumer took
        self.error = None
        self._stop = False
        self._thread = threading.Thread(target=self._run, name="FrameGrabber", daemon=True)

    def start(self) -> "FrameGrabber":
        self._thread.start()
        return self

    def _run(self):
        try:
            while not self._stop:
                frame, info = self._read()
                if frame is None:
                    if info.get("end"):
                        break
                    continue
                info["recv"] = time.perf_counter()
                if self._on_frame is not None:
                    self._on_frame(frame, info)
                with self._cond:
                    self.count += 1
                    self._latest = (frame, info, self.count)
                    self._cond.notify_all()
        except Exception as e:  # noqa: BLE001 - reported to the consumer, which ends cleanly
            self.error = e
        finally:
            with self._cond:
                self._stop = True
                self._cond.notify_all()

    @property
    def unused(self) -> int:
        return self.count - self.taken

    @property
    def running(self) -> bool:
        return not self._stop

    def newest(self, after: int, timeout: float = 0.5):
        """-> (frame, info, n) of the newest frame with number > after, or (None, None, after) on timeout/end."""
        with self._cond:
            if not self._cond.wait_for(lambda: self._stop or (self._latest and self._latest[2] > after), timeout):
                return None, None, after
            if not self._latest or self._latest[2] <= after:
                return None, None, after
            self.taken += 1
            return self._latest

    def stop(self):
        self._stop = True
        self._thread.join(timeout=3.0)
