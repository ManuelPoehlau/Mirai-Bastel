"""Live results to a running Mirai on the same computer: one UDP packet per result to 127.0.0.1 (trial „Live-Vorschau“,
AD-053 §24). Nothing leaves the computer and nothing waits for Mirai: a packet nobody reads is gone.

The layout is read by `src/mirai/capture/live_link.py`; both files state it, `tests/test_mirai_link.py` holds them
together. Times are `time.perf_counter()` seconds, which Windows counts from one clock for all programs.
"""

from __future__ import annotations

import math
import socket
import struct
import time

import numpy as np

PORT = 47853
MAGIC = b"MLF1"
#: magic, number, face 0/1, width, height, frame time ms, picture arrived s, sent s
HEADER = struct.Struct("<4sIIIIddd")
#: then float32: these eye values, the 4x4 head matrix, 478 landmarks x 3 (all NaN without a face)
EYES = ("gaze_x", "gaze_y", "L_closure", "R_closure", "L_raw_open", "R_raw_open", "eye_width_px", "bs_gaze_y")
LANDMARKS = 478
FLOATS = len(EYES) + 16 + 3 * LANDMARKS
PREVIEW_S = 0.25  # the tracker's own picture while it sends


def pack(number: int, values, ts_ms: float, t_arrived: float, size, t_sent: float) -> bytes:
    """One result (`FacePipeline` values, None = no face) as a packet."""
    body = np.full(FLOATS, np.nan, dtype="<f4")
    face = values is not None and values.get("matrix") is not None
    if face:
        n, raw, gaze = values["norm"], values["raw"], values.get("bs_gaze")
        body[:len(EYES)] = (n["gaze_x"], n["gaze_y"], n["L"]["closure"], n["R"]["closure"], raw["L"].openness,
                            raw["R"].openness, 0.5 * (raw["L"].width_px + raw["R"].width_px),
                            math.nan if gaze is None else gaze["gaze_y"])
        body[len(EYES):len(EYES) + 16] = np.asarray(values["matrix"], dtype=np.float32).reshape(16)
        body[len(EYES) + 16:] = np.asarray(values["landmarks"], dtype=np.float32)[:LANDMARKS].reshape(-1)
    return HEADER.pack(MAGIC, number & 0xFFFFFFFF, int(face), int(size[0]), int(size[1]), float(ts_ms),
                       float(t_arrived), float(t_sent)) + body.tobytes()


class Sender:
    def __init__(self, port: int = PORT) -> None:
        self._to = ("127.0.0.1", int(port))
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._socket.setblocking(False)
        self.sent = self.failed = 0

    def send(self, values, ts_ms, t_arrived, size) -> None:
        """`FacePipeline.listener`; never raises (it may run on MediaPipe's thread)."""
        try:
            self._socket.sendto(pack(self.sent + self.failed, values, ts_ms, t_arrived, size, time.perf_counter()),
                                self._to)
            self.sent += 1
        except (OSError, ValueError):
            self.failed += 1

    def close(self) -> None:
        self._socket.close()
