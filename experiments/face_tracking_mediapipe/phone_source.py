"""Phone camera as an image source: pulls the newest decoded frame from the Darts capture service.

The Darts program ``rbe_capture_service.exe`` (repo ManuelPoehlau/Video-Analysis-App) owns the phone connection
(adb + scrcpy camera + H.264 decode). Its ``FrameFeedServer`` hands out the newest frame on request over the named pipe
``\\\\.\\pipe\\ScrcpyDartTrainerFrames``: no queue, the camera never waits for us, and frames we miss show up as gaps
in ``seq``. Audit: docs/research/PHONE_CAMERA_MEDIAPIPE_SOURCE_AUDIT_2026-12-17.md (Phase 2). Windows only; stdlib +
NumPy, no new dependency. No MediaPipe here.

    python phone_source.py --probe 60                       # service already started (AHK F7 or --start)
    python phone_source.py --probe 60 --start --facing front --size 640x480
    python phone_source.py --probe 60 --sleep-ms 200        # pretend MediaPipe needs 200 ms: age must not grow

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


def start_command(facing: str, size: str, fps: int, orientation: int, buffer_s: float, serial: str = "") -> str:
    parts = ["CONFIGURE source=camera", f"cameraFacing={facing}", f"cameraSize={size}", f"cameraFps={fps}",
             f"captureOrientation={orientation}", f"bufferSeconds={buffer_s:g}", "record=0"]
    if serial:
        parts.append(f"deviceSerial={serial}")
    return " ".join(parts)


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
    if a.start:
        print(send_control(start_command(a.facing, a.size, a.fps, a.orientation, a.buffer, a.serial)))
        print(send_control("START"))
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
        if a.start:
            print(send_control("STOP"))
    out = dict(machine=common.machine_header(), args=vars(a), first_frame_png=first_png,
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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--probe", type=float, default=60.0, help="seconds to pull frames (no MediaPipe)")
    ap.add_argument("--start", action="store_true", help="send CONFIGURE + START first and STOP at the end")
    ap.add_argument("--facing", default="front", choices=["front", "back"])
    ap.add_argument("--size", default="640x480", help="camera size the phone supports (scrcpy --list-camera-sizes)")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--orientation", type=int, default=0, choices=[0, 90, 180, 270],
                    help="rotate on the phone (scrcpy capture_orientation)")
    ap.add_argument("--buffer", type=float, default=1.0, help="ring buffer seconds in the service (bufferSeconds)")
    ap.add_argument("--serial", default="", help="adb device id, if more than one device is connected")
    ap.add_argument("--timeout-ms", type=int, default=500)
    ap.add_argument("--sleep-ms", type=int, default=0, help="pretend processing time per frame")
    a = ap.parse_args(argv)
    if not sys.platform.startswith("win"):
        raise SystemExit("Die Bild-Pipe gibt es nur unter Windows (rbe_capture_service.exe).")
    return probe(a)


if __name__ == "__main__":
    sys.exit(main())
