"""Phone camera as an image source: pulls the newest decoded frame from the Darts capture service.

The Darts program ``rbe_capture_service.exe`` (repo ManuelPoehlau/Video-Analysis-App) owns the phone connection
(adb + scrcpy camera + H.264 decode). Its ``FrameFeedServer`` hands out the newest frame on request over the named pipe
``\\\\.\\pipe\\ScrcpyDartTrainerFrames``: no queue, the camera never waits for us, and frames we miss show up as gaps
in ``seq``. Audit: docs/research/PHONE_CAMERA_MEDIAPIPE_SOURCE_AUDIT_2026-12-17.md (Phase 2). Windows only; stdlib +
NumPy, no new dependency. No MediaPipe here.

    python phone_source.py --probe 60                       # service already started (AHK F7 or --start)
    python phone_source.py --probe 60 --start --facing front --size 640x480   # starts the service itself if needed
    python phone_source.py --probe 60 --sleep-ms 200        # pretend MediaPipe needs 200 ms: age must not grow
    python phone_source.py --flash 30 --start ...           # camera latency: screen blinks, phone looks at it

Writes ``results/phone_probe_<time>.json`` (numbers) and ``.png`` (first frame: is the face upright, is text readable
= not mirrored?).
"""

from __future__ import annotations

import argparse
import json
import os
import struct
import sys
import time
from dataclasses import dataclass
from typing import Optional

import numpy as np

FEED_PIPE = r"\\.\pipe\ScrcpyDartTrainerFrames"
CONTROL_PIPE = r"\\.\pipe\ScrcpyDartTrainerCapture"

# FrameFeedServer.hpp FeedHeader, 64 bytes little-endian:
# magic, version, status, seq, captureUs, sentUs, width, height, stride, format, bytes, 12 reserved bytes
HEADER = struct.Struct("<4sHHQqqIIIII12x")
assert HEADER.size == 64
MAGIC = b"MFF0"
STATUS_FRAME, STATUS_TIMEOUT, STATUS_BAD_REQUEST = 0, 1, 2
FORMAT_BGR24 = 0


@dataclass
class FeedFrame:
    seq: int
    capture_ms: float   # service steady clock (arrival after decode), ms
    age_ms: float       # sent - capture, both on the service clock: how old the frame was when it left the service
    image: np.ndarray   # BGR, (h, w, 3), owned by us


def pack_header(status, seq, capture_us=0, sent_us=0, width=0, height=0, stride=0, fmt=FORMAT_BGR24, nbytes=0) -> bytes:
    """The server's header (used by the tests' fake server; documents the layout)."""
    return HEADER.pack(MAGIC, 1, status, seq, capture_us, sent_us, width, height, stride, fmt, nbytes)


class FeedClient:
    """One connection to the frame pipe. ``stream`` is any unbuffered binary file object (the pipe, or a test fake)."""

    def __init__(self, stream):
        self.stream = stream
        self.last_seq = 0
        self._buf = bytearray()

    @classmethod
    def connect(cls, path: str = FEED_PIPE, wait_s: float = 0.0) -> "FeedClient":
        """Open the pipe; retry while it is missing or busy (service starting, or another client still attached)."""
        t_end = time.monotonic() + wait_s
        while True:
            try:
                return cls(open(path, "r+b", buffering=0))
            except OSError:
                if time.monotonic() >= t_end:
                    raise
                time.sleep(0.5)

    def _read_exact(self, n: int) -> memoryview:
        if len(self._buf) < n:
            self._buf = bytearray(n)
        view = memoryview(self._buf)[:n]
        got = 0
        while got < n:
            k = self.stream.readinto(view[got:])
            if not k:
                raise ConnectionError("Bild-Pipe geschlossen")
            got += k
        return view

    def next_frame(self, timeout_ms: int = 500) -> Optional[FeedFrame]:
        """Newest frame newer than the last one, or None if none arrived within timeout_ms."""
        self.stream.write(f"NEXT {self.last_seq} {int(timeout_ms)}\n".encode("ascii"))
        magic, version, status, seq, cap_us, sent_us, w, h, stride, fmt, nbytes = HEADER.unpack(
            self._read_exact(HEADER.size))
        if magic != MAGIC or version != 1:
            raise ConnectionError(f"unerwarteter Kopf {magic!r} v{version}")
        if status == STATUS_TIMEOUT:
            return None
        if status != STATUS_FRAME:
            raise ConnectionError(f"Dienst meldet Status {status}")
        if fmt != FORMAT_BGR24 or stride < w * 3 or nbytes < stride * h:
            raise ConnectionError(f"unerwartetes Bild: format {fmt}, {w}x{h}, stride {stride}, {nbytes} Bytes")
        data = self._read_exact(nbytes)
        rows = np.frombuffer(data, np.uint8, count=stride * h).reshape(h, stride)
        image = rows[:, :w * 3].reshape(h, w, 3).copy()  # own copy: the read buffer is reused
        self.last_seq = seq
        return FeedFrame(seq, cap_us / 1000.0, (sent_us - cap_us) / 1000.0, image)

    def close(self):
        try:
            self.stream.close()
        except OSError:
            pass


def send_control(command: str, path: str = CONTROL_PIPE, tries: int = 10) -> str:
    """One command on the service's control pipe, exactly like ScrcpyTrainer/Core/CaptureIpc.ahk (open, write a line,
    read the answer, close). The pipe has one instance: retry while AHK holds it."""
    for _ in range(tries):
        try:
            with open(path, "r+b", buffering=0) as fh:
                fh.write((command + "\n").encode("utf-8"))
                return fh.read(512).decode("utf-8", "replace").strip()
        except OSError:
            time.sleep(0.3)
    raise SystemExit(f"Steuer-Pipe {path} nicht erreichbar: laeuft rbe_capture_service.exe?")


def start_command(facing: str, size: str, fps: int, orientation: int, buffer_s: float, serial: str = "",
                  camera_id: str = "") -> str:
    """CONFIGURE line. camera_id wins over facing in the service (as in the AHK, which always sends cameraId)."""
    cam = f"cameraId={camera_id}" if camera_id != "" else f"cameraFacing={facing}"
    parts = ["CONFIGURE source=camera", cam, f"cameraSize={size}", f"cameraFps={fps}",
             f"captureOrientation={orientation}", f"bufferSeconds={buffer_s:g}", "record=0"]
    if serial:
        parts.append(f"deviceSerial={serial}")
    return " ".join(parts)


# Defaults as in ScrcpyTrainer/Core/CaptureIpc.ahk (CAPTURE_SERVER_EXE etc.) on Manu's PC; override per option.
SERVICE_EXE = r"C:\Users\Manuel\Projects\ringbuffer_engine\build\rbe_capture_service.exe"
SCRCPY_SERVER = r"C:\Users\Manuel\scrcpy\scrcpy-server"
SCRCPY_VERSION = "3.3.3"  # must match the scrcpy-server file exactly
MSYS_BIN = r"C:\msys64\ucrt64\bin"  # libgcc_s_seh-1.dll & co. for the MSYS2 build of the service
TIME_SOURCE = "capture_service_steady_clock_post_decode"


def service_ready(path: str = CONTROL_PIPE, wait_ms: int = 200) -> bool:
    """True if the control pipe exists, without connecting (a connection would use up the single pipe instance).
    Same test as CaptureIpcIsServerReady() in the AHK (WaitNamedPipe)."""
    if not sys.platform.startswith("win"):
        return False
    import ctypes
    return bool(ctypes.windll.kernel32.WaitNamedPipeW(path, int(wait_ms)))


def service_env(msys_bin: str = MSYS_BIN, base: Optional[dict] = None) -> dict:
    """Environment for the service process: MSYS2's runtime DLL folder in front of PATH."""
    env = dict(os.environ if base is None else base)
    path = env.get("PATH", "")
    if msys_bin and msys_bin.lower() not in [p.lower() for p in path.split(os.pathsep)]:
        env["PATH"] = msys_bin + (os.pathsep + path if path else "")
    return env


def launch_service(exe: str = SERVICE_EXE, server: str = SCRCPY_SERVER, version: str = SCRCPY_VERSION,
                   msys_bin: str = MSYS_BIN, wait_s: float = 15.0):
    """Start rbe_capture_service.exe like the AHK does (exe, scrcpy-server path, version) in its own console window,
    wait until its control pipe is there. -> the Popen object."""
    import subprocess
    for what, path in (("Dienst", exe), ("scrcpy-server", server)):
        if not os.path.isfile(path):
            raise SystemExit(f"{what} nicht gefunden: {path}")
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    proc = subprocess.Popen([exe, server, version], env=service_env(msys_bin), creationflags=flags,
                            cwd=os.path.dirname(exe))
    t_end = time.monotonic() + wait_s
    while time.monotonic() < t_end:
        if service_ready(wait_ms=200):
            return proc
        if proc.poll() is not None:
            raise SystemExit(f"Dienst hat sich sofort beendet (Code {proc.returncode}). Fehlt eine DLL? "
                             f"MSYS2-Ordner: {msys_bin}")
        time.sleep(0.3)
    proc.terminate()
    raise SystemExit("Dienst gestartet, aber die Steuer-Pipe kam nicht innerhalb von 15 s.")


class PhoneSession:
    """--phone-start: make sure the service runs (start it if needed), CONFIGURE + START; on close STOP what we
    started and end the service process if we launched it. If a session was already running (AHK viewer), its
    settings stay and we leave it alone."""

    def __init__(self, facing="front", size="640x480", fps=30, orientation=0, buffer_s=1.0, serial="",
                 exe=SERVICE_EXE, server=SCRCPY_SERVER, version=SCRCPY_VERSION, msys_bin=MSYS_BIN, control=None,
                 camera_id=""):
        self.config = start_command(facing, size, fps, orientation, buffer_s, serial, camera_id)
        self._control = control or send_control
        self.proc = None
        self.restarts = 0
        if control is None and not service_ready():
            print("Starte rbe_capture_service.exe ...")
            self.proc = launch_service(exe, server, version, msys_bin)
        self.configure_answer = self._control(self.config)
        self.start_answer = self._control("START")
        self.already_running = "ALREADY_RUNNING" in self.start_answer
        self.started = self.start_answer.startswith("OK") and not self.already_running
        if not self.start_answer.startswith("OK"):
            raise SystemExit(f"Dienst: {self.configure_answer} / {self.start_answer}")

    def revive(self) -> str:
        """Our session delivers nothing for a while (USB unplugged and back): STOP + START it again. The service does
        not restart a dead scrcpy session by itself. Only for a session we started; returns the service's answer."""
        if not self.started:
            return ""
        try:
            self._control("STOP")
            answer = self._control(self.config) + " / " + self._control("START")
        except SystemExit as e:
            return str(e)
        self.restarts += 1
        return answer

    def describe(self) -> dict:
        return dict(config=self.config, start_answer=self.start_answer, already_running=self.already_running,
                    service_launched=self.proc is not None, restarts=self.restarts)

    def close(self):
        if self.started:
            try:
                print(self._control("STOP"))
            except SystemExit as e:
                print(e)
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()


class PhoneSource:
    """Frame source for tracker.py, same read() contract as its webcam Source: -> (frame or None, ts ms, wait ms).

    ``ts`` is the service's capture time (steady clock right after decode) relative to the first frame: real frame
    spacing, jitter and gaps included, never a resampled grid. ``frame_id`` = the service's seq (gaps = frames we
    skipped because MediaPipe was busy). None with ``waiting`` True = no new frame this time (timeout, service
    stopped, viewer paused, phone unplugged): the caller keeps its window open and asks again; the pipe is
    reconnected by itself."""

    video = None

    def __init__(self, timeout_ms: int = 500, connect=None, flip: bool = False):
        self.timeout_ms = timeout_ms
        self.flip = flip  # mirror left-right here (the service has no flip): for a camera that delivers mirrored
        self._connect = connect or (lambda: FeedClient.connect(wait_s=0.0))
        self.client = None
        self.waiting = False
        self.wait_reason = ""
        self.size = None
        self.native = None
        self.frame_id = 0
        self.frames = 0
        self.skipped = 0
        self.timeouts = 0
        self.last_age_ms = 0.0
        self._t_origin = None
        self._last_seq = None
        self._cap_times = []
        self._last_frame_t = time.perf_counter()

    scaled_from = None

    @property
    def fps(self) -> float:
        """Frame rate the phone delivers (seq counts every frame, also the ones we skipped), over the last 60 we got."""
        c = self._cap_times
        if len(c) < 3 or c[-1][1] <= c[0][1] or c[-1][0] <= c[0][0]:
            return 0.0
        return (c[-1][0] - c[0][0]) * 1000.0 / (c[-1][1] - c[0][1])

    @property
    def since_frame_s(self) -> float:
        """Seconds since the last frame arrived (or since the source was made)."""
        return time.perf_counter() - self._last_frame_t

    def set_res(self, key: str):
        pass  # the phone's size is set on the phone side (--size with --phone-start, or the AHK tool)

    def _wait(self, reason: str):
        self.waiting = True
        self.wait_reason = reason
        self.timeouts += 1
        return None, 0, 0

    def read(self):
        t0 = time.perf_counter()
        try:
            if self.client is None:
                self.client = self._connect()
            f = self.client.next_frame(self.timeout_ms)
        except (OSError, ConnectionError) as e:
            if self.client is not None:
                self.client.close()
            self.client = None
            time.sleep(0.2)
            return self._wait(f"Bild-Pipe nicht erreichbar ({type(e).__name__}): laeuft der Dienst?")
        if f is None:
            return self._wait(f"kein Bild seit {self.timeout_ms} ms (Dienst gestoppt, Viewer pausiert, Handy getrennt?)")
        t1 = time.perf_counter()
        self.waiting = False
        if self._last_seq is not None and f.seq > self._last_seq:
            self.skipped += f.seq - self._last_seq - 1
        self._last_seq = f.seq
        if self._t_origin is None:
            self._t_origin = f.capture_ms
        if self._cap_times and f.seq <= self._cap_times[-1][0]:
            self._cap_times = []  # service restarted: seq begins again
        self._cap_times = (self._cap_times + [(f.seq, f.capture_ms)])[-60:]
        self._last_frame_t = t1
        self.frames += 1
        self.frame_id = f.seq
        self.last_age_ms = f.age_ms
        self.size = self.native = (f.image.shape[1], f.image.shape[0])
        image = f.image[:, ::-1].copy() if self.flip else f.image
        return image, f.capture_ms - self._t_origin, (t1 - t0) * 1000.0

    def release(self):
        if self.client is not None:
            self.client.close()
            self.client = None


def add_phone_args(ap):
    """The phone options shared by tracker.py, benchmark.py and eye_test.py (same names and defaults everywhere)."""
    ph = ap.add_argument_group("phone camera (Darts rbe_capture_service.exe, Windows)")
    ph.add_argument("--phone", action="store_true", help="read frames from the service's frame pipe")
    ph.add_argument("--phone-start", action="store_true",
                    help="start the service if needed and the camera session (CONFIGURE + START), STOP at the end")
    ph.add_argument("--facing", default="front", choices=["front", "back"])
    ph.add_argument("--camera-id", default="", help="camera id as in the AHK tool's camera list (wins over --facing)")
    ph.add_argument("--flip", action="store_true", help="mirror the phone image left-right before MediaPipe")
    ph.add_argument("--size", default="640x480", help="phone camera size (scrcpy --list-camera-sizes)")
    ph.add_argument("--fps", type=int, default=30)
    ph.add_argument("--orientation", type=int, default=0, choices=[0, 90, 180, 270])
    ph.add_argument("--buffer", type=float, default=1.0, help="service ring buffer seconds")
    ph.add_argument("--serial", default="", help="adb device id if more than one device is connected")
    ph.add_argument("--service-exe", default=SERVICE_EXE)
    ph.add_argument("--scrcpy-server", default=SCRCPY_SERVER)
    ph.add_argument("--scrcpy-version", default=SCRCPY_VERSION)
    ph.add_argument("--msys-bin", default=MSYS_BIN, help="folder with the service's MinGW DLLs")
    return ph


def open_phone(a, parser=None):
    """After add_phone_args: -> (PhoneSession or None, PhoneSource). --phone-start implies --phone."""
    if a.phone_start:
        a.phone = True
    if not sys.platform.startswith("win"):
        msg = "--phone gibt es nur unter Windows (rbe_capture_service.exe)"
        if parser:
            parser.error(msg)
        raise SystemExit(msg)
    session = None
    if a.phone_start:
        session = PhoneSession(a.facing, a.size, a.fps, a.orientation, a.buffer, a.serial, a.service_exe,
                               a.scrcpy_server, a.scrcpy_version, a.msys_bin, camera_id=a.camera_id)
        print(session.configure_answer, "/", session.start_answer)
        if session.already_running:
            print("Sitzung lief schon (AHK?): es gelten deren Einstellungen, --size usw. werden ignoriert.")
    return session, PhoneSource(flip=a.flip)


def phone_reader(src: "PhoneSource", session: Optional["PhoneSession"], revive_s: float = 5.0):
    """read_fn for common.FrameGrabber: frame + {seq, capture_ms (service clock, from the first frame), age_ms}.
    Restarts our own session after ``revive_s`` without frames (USB unplugged and back), like tracker.py."""
    last_revive = [0.0]

    def read():
        frame, ts, _ = src.read()
        if frame is None:
            if session and session.started and src.since_frame_s > revive_s and \
                    time.perf_counter() - last_revive[0] > revive_s:
                last_revive[0] = time.perf_counter()
                print("  Sitzung neu starten:", session.revive())
            return None, {}
        return frame, dict(seq=src.frame_id, capture_ms=ts, age_ms=src.last_age_ms)
    return read


class ProbeStats:
    """Counts for --probe; pure, so the tests can feed it."""

    def __init__(self):
        self.frames = 0
        self.skipped = 0
        self.timeouts = 0
        self.non_increasing = 0
        self.sizes = []
        self.ages = []
        self.receive_ms = []
        self.capture_ms = []
        self._last_seq = None

    def add(self, f: FeedFrame, receive_ms: float):
        if self._last_seq is not None:
            self.skipped += max(0, f.seq - self._last_seq - 1)
        if self.capture_ms and f.capture_ms <= self.capture_ms[-1]:
            self.non_increasing += 1
        size = (f.image.shape[1], f.image.shape[0])
        if not self.sizes or self.sizes[-1] != size:
            self.sizes.append(size)
        self._last_seq = f.seq
        self.frames += 1
        self.ages.append(f.age_ms)
        self.receive_ms.append(receive_ms)
        self.capture_ms.append(f.capture_ms)

    def summary(self, wall_s: float) -> dict:
        from common import stats  # local import keeps this module light for the tests
        deltas = [b - a for a, b in zip(self.capture_ms, self.capture_ms[1:])]
        thirds = [self.ages[i * len(self.ages) // 3:(i + 1) * len(self.ages) // 3] for i in range(3)]
        return dict(frames=self.frames, skipped=self.skipped, timeouts=self.timeouts,
                    pulled_fps=self.frames / wall_s if wall_s else 0.0,
                    service_fps=(self.frames + self.skipped) / wall_s if wall_s else 0.0,
                    sizes=[list(s) for s in self.sizes], capture_time_non_increasing=self.non_increasing,
                    age_ms=stats(self.ages), receive_ms=stats(self.receive_ms), capture_delta_ms=stats(deltas),
                    age_p95_by_third=[stats(t).get("p95") for t in thirds])


def probe(a) -> int:
    import cv2
    import common
    session = None
    if a.start:
        session = PhoneSession(a.facing, a.size, a.fps, a.orientation, a.buffer, a.serial, camera_id=a.camera_id)
        print(session.configure_answer)
        print(session.start_answer)
    client = FeedClient.connect(wait_s=15.0)
    st = ProbeStats()
    first_png = None
    stamp = time.strftime("%Y%m%d_%H%M%S")
    os.makedirs(common.RESULTS_DIR, exist_ok=True)
    t0 = time.perf_counter()
    last_print = t0
    try:
        while time.perf_counter() - t0 < a.probe:
            t_req = time.perf_counter()
            f = client.next_frame(a.timeout_ms)
            t_got = time.perf_counter()
            if f is None:
                st.timeouts += 1
                print(f"  kein Bild seit {a.timeout_ms} ms (Dienst gestoppt, Viewer pausiert, Handy getrennt?)")
                continue
            st.add(f, (t_got - t_req) * 1000.0)
            if first_png is None:
                first_png = os.path.join(common.RESULTS_DIR, f"phone_probe_{stamp}.png")
                cv2.imwrite(first_png, f.image)
            if t_got - last_print > 5.0:
                last_print = t_got
                print(f"  {st.frames} Bilder, {st.skipped} uebersprungen, Alter {f.age_ms:.1f} ms, "
                      f"{f.image.shape[1]}x{f.image.shape[0]}")
            if a.sleep_ms:
                time.sleep(a.sleep_ms / 1000.0)
    finally:
        client.close()
        if session:
            session.close()
    out = dict(machine=common.machine_header(), args=vars(a), first_frame_png=first_png,
               session=session.describe() if session else None,
               **st.summary(time.perf_counter() - t0))
    path = os.path.join(common.RESULTS_DIR, f"phone_probe_{stamp}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
    age = out["age_ms"]
    print(f"\n{out['frames']} Bilder geholt ({out['pulled_fps']:.1f}/s), {out['skipped']} uebersprungen "
          f"(Dienst {out['service_fps']:.1f}/s), {out['timeouts']} Timeouts, Groessen {out['sizes']}")
    if age.get("n"):
        print(f"Alter im Dienst p50 {age['p50']:.1f} ms, p95 {age['p95']:.1f} ms; "
              f"Uebertragung p50 {out['receive_ms']['p50']:.1f} ms; p95-Alter je Drittel {out['age_p95_by_third']}")
    print("Ergebnis:", path)
    return 0


def flash_delays(frames, toggles, min_step=4.0):
    """Camera latency from screen flashes. frames: [(recv_s, capture_ms, brightness)] in arrival order (recv on
    perf_counter, capture on the service clock); toggles: [(shown_s, level 0/1)] = when the screen turned black/white
    (after imshow + waitKey returned). Per toggle: brightness before (0.3 s up to the toggle) and after (0.5-0.8 s
    later); the delay is the first frame past the half-way level, by arrival time here. The service stamps a frame
    after decoding it, so its capture time cannot see further back than arrival here; only the offset between the
    two clocks is reported (its spread = how much the transport varies). Pure; tested."""
    import statistics
    offs = [c - r * 1000.0 for r, c, _ in frames if c is not None]
    delays, skipped = [], 0
    for i, (t, _level) in enumerate(toggles):
        t_next = toggles[i + 1][0] if i + 1 < len(toggles) else float("inf")
        before = [b for r, _, b in frames if t - 0.3 <= r < t]
        after = [b for r, _, b in frames if t + 0.5 <= r < min(t + 0.8, t_next)]
        if len(before) < 2 or len(after) < 2:
            skipped += 1
            continue
        b0, b1 = statistics.median(before), statistics.median(after)
        if abs(b1 - b0) < min_step:
            skipped += 1
            continue
        half = (b0 + b1) / 2.0
        hit = next((f for f in frames if t <= f[0] < t_next and (f[2] - half) * (b1 - b0) > 0), None)
        if hit is None:
            skipped += 1
            continue
        delays.append((hit[0] - t) * 1000.0)
    spread = (statistics.quantiles(offs, n=20)[-1] - statistics.median(offs)) if len(offs) > 20 else None
    return dict(delays_ms=delays, skipped=skipped, toggles=len(toggles),
                clock_offset_ms=statistics.median(offs) if offs else None, clock_offset_p95_spread_ms=spread)


def flash(a) -> int:
    """--flash: the screen blinks black/white, the phone looks at it; how long until the change arrives here?"""
    import random
    import threading
    import cv2
    import common
    session = None
    if a.start:
        session = PhoneSession(a.facing, a.size, a.fps, a.orientation, a.buffer, a.serial, camera_id=a.camera_id)
        print(session.configure_answer, "/", session.start_answer)
    client = FeedClient.connect(wait_s=15.0)
    frames = []  # (recv perf s, capture ms absolute on the service clock, brightness)
    stop = threading.Event()

    def pull():
        while not stop.is_set():
            f = client.next_frame(a.timeout_ms)
            if f is None:
                continue
            t = time.perf_counter()
            small = cv2.resize(f.image, (64, 48), interpolation=cv2.INTER_AREA)
            frames.append((t, f.capture_ms, float(small.mean())))

    th = threading.Thread(target=pull, daemon=True)
    th.start()
    win = "Blitz-Test"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(win, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    black = np.zeros((480, 640, 3), np.uint8)
    white = np.full((480, 640, 3), 255, np.uint8)
    toggles = []
    level = 0
    t0 = time.perf_counter()
    t_next = t0 + 2.0
    cv2.imshow(win, black)
    cv2.waitKey(1)
    try:
        while time.perf_counter() - t0 < a.flash + 2.0:
            if time.perf_counter() >= t_next:
                level = 1 - level
                cv2.imshow(win, white if level else black)
                cv2.waitKey(1)
                toggles.append((time.perf_counter(), level))
                t_next = time.perf_counter() + random.uniform(0.9, 1.5)  # not rhythmic: nothing to anticipate
            if (cv2.waitKey(5) & 0xFF) in (ord("q"), 27):
                break
    finally:
        stop.set()
        th.join(timeout=2.0)
        client.close()
        cv2.destroyAllWindows()
        if session:
            session.close()
    r = flash_delays(frames, toggles)
    out = dict(machine=common.machine_header(), args=vars(a), frames=len(frames),
               session=session.describe() if session else None, **r,
               delay_stats_ms=common.stats(r["delays_ms"]))
    os.makedirs(common.RESULTS_DIR, exist_ok=True)
    path = os.path.join(common.RESULTS_DIR, time.strftime("phone_flash_%Y%m%d_%H%M%S.json"))
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
    s = out["delay_stats_ms"]
    print(f"\n{len(r['delays_ms'])} von {r['toggles']} Wechseln gemessen ({r['skipped']} unklar), "
          f"{len(frames)} Bilder")
    if s.get("n"):
        print(f"Bildschirm -> Bild im PC: Median {s['p50']:.0f} ms, p95 {s['p95']:.0f} ms, "
              f"min {s['min']:.0f}, max {s['max']:.0f}")
    print("Ergebnis:", path)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--probe", type=float, default=60.0, help="seconds to pull frames (no MediaPipe)")
    ap.add_argument("--start", action="store_true",
                    help="start the service if needed, CONFIGURE + START first and STOP at the end")
    ap.add_argument("--facing", default="front", choices=["front", "back"])
    ap.add_argument("--camera-id", default="", help="camera id like the AHK's camera list (wins over --facing)")
    ap.add_argument("--size", default="640x480", help="camera size the phone supports (scrcpy --list-camera-sizes)")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--orientation", type=int, default=0, choices=[0, 90, 180, 270],
                    help="rotate on the phone (scrcpy capture_orientation)")
    ap.add_argument("--buffer", type=float, default=1.0, help="ring buffer seconds in the service (bufferSeconds)")
    ap.add_argument("--serial", default="", help="adb device id, if more than one device is connected")
    ap.add_argument("--timeout-ms", type=int, default=500)
    ap.add_argument("--sleep-ms", type=int, default=0, help="pretend processing time per frame")
    ap.add_argument("--flash", type=float, default=0.0,
                    help="latency test instead of --probe: the screen blinks black/white for this many seconds; "
                         "point the phone camera at the screen")
    a = ap.parse_args(argv)
    if not sys.platform.startswith("win"):
        raise SystemExit("Die Bild-Pipe gibt es nur unter Windows (rbe_capture_service.exe).")
    return flash(a) if a.flash else probe(a)


if __name__ == "__main__":
    sys.exit(main())
