"""The live tracker's results, received on this computer only (AD-053 §24, trial): UDP packets on 127.0.0.1, sent by
``experiments/face_tracking_mediapipe/tracker.py --mirai`` (`mirai_link.py` there states the same layout). Mirai takes the
newest packet of each tick and drops the older ones, so a slow picture never builds up a delay.
"""

from __future__ import annotations

import socket
import struct
from dataclasses import dataclass

import numpy as np

PORT = 47853
MAGIC = b"MLF1"
HEADER = struct.Struct("<4sIIIIddd")  # magic, number, face, width, height, frame time ms, arrived s, sent s
EYES = ("gaze_x", "gaze_y", "L_closure", "R_closure", "L_raw_open", "R_raw_open", "eye_width_px", "bs_gaze_y")
LANDMARKS = 478
FLOATS = len(EYES) + 16 + 3 * LANDMARKS
SIZE = HEADER.size + 4 * FLOATS
MOST_PER_TICK = 256


@dataclass(frozen=True)
class Packet:
    number: int
    face: bool
    resolution: tuple[int, int]
    t_ms: float  # the frame's own time (phone / video clock)
    arrived_s: float  # when the picture reached this computer (`time.perf_counter`, one clock for all programs)
    sent_s: float  # when the tracker was done with it
    eyes: dict  # `EYES` name -> value, NaN = none
    matrix: np.ndarray  # (4, 4)
    points: np.ndarray  # (478, 3) normalized landmarks


def unpack(data: bytes) -> Packet | None:
    """A packet's content, None for anything that is not one."""
    if len(data) != SIZE:
        return None
    magic, number, face, width, height, t_ms, arrived, sent = HEADER.unpack_from(data)
    if magic != MAGIC or not width or not height or not np.isfinite((t_ms, arrived, sent)).all():
        return None
    body = np.frombuffer(data, dtype="<f4", offset=HEADER.size).astype(np.float64)
    k = len(EYES)
    face = bool(face) and bool(np.isfinite(body[k:]).all())
    return Packet(number, face, (width, height), t_ms, arrived, sent, dict(zip(EYES, body[:k].tolist())),
                  body[k:k + 16].reshape(4, 4), body[k + 16:].reshape(LANDMARKS, 3))


class Receiver:
    """The open port. `OSError` from the constructor: another Mirai already listens."""

    def __init__(self, port: int = PORT) -> None:
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self._socket.setblocking(False)
            self._socket.bind(("127.0.0.1", int(port)))
        except OSError:
            self._socket.close()
            raise
        self.port = self._socket.getsockname()[1]

    def newest(self) -> Packet | None:
        """The newest packet that came since the last call, None without one."""
        found = None
        for _ in range(MOST_PER_TICK):
            try:
                data = self._socket.recv(65536)
            except (BlockingIOError, InterruptedError):
                break
            except OSError:
                continue  # a broken datagram (Windows reports it here): the next one may be fine
            found = data if len(data) == SIZE else found
        return None if found is None else unpack(found)

    def close(self) -> None:
        self._socket.close()
