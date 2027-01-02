"""One frame in, timed values out - the part tracker, benchmark, eye test and video analysis share.

VIDEO mode: ``detect_for_video`` blocks until the result is there (inference time = call time, no frame is skipped by
MediaPipe). LIVE_STREAM mode: ``detect_async`` returns at once, the result arrives on MediaPipe's thread; MediaPipe
drops frames it cannot keep up with, so ``submitted - received`` = dropped frames and ``receive - submit`` = latency.
IMAGE mode treats every frame independently (no tracking between frames; slower, only for comparison).
"""

from __future__ import annotations

import threading
import time
from typing import Optional

import cv2
import numpy as np

import common
import face_mesh_export
import gaze


class FacePipeline:
    def __init__(self, mode: str = "video", calib: Optional[gaze.Calibration] = None, left_means: str = "subject",
                 model: Optional[str] = None, blendshapes: bool = True):
        self.mode = mode
        self.calib = calib or gaze.Calibration.default()
        self.left_means = left_means
        self._lock = threading.Lock()
        self._pending = {}  # live_stream: timestamp_ms -> submit perf_counter
        self._latest = None  # live_stream: (values or None, ts_ms, latency_ms, size)
        self.submitted = 0
        self.received = 0
        self._last_ts = -1
        #: called with every finished result, on the thread it arrives on (`mirai_link`):
        #: (values or None, frame time ms, perf_counter s when the frame was handed in, (width, height))
        self.listener = None
        t0 = time.perf_counter()
        self.landmarker = common.create_landmarker(mode, model, callback=self._on_result, blendshapes=blendshapes)
        self.create_s = time.perf_counter() - t0

    # -- live stream callback (MediaPipe thread) --
    def _on_result(self, result, image, ts_ms):
        now = time.perf_counter()
        with self._lock:
            t_sub, size = self._pending.pop(ts_ms, (now, (image.width, image.height)))
            for k in [k for k in self._pending if k < ts_ms]:
                self._pending.pop(k, None)  # older frames were dropped by MediaPipe
            self.received += 1
            values = self._values(result, *size)
            self._latest = (values, ts_ms, (now - t_sub) * 1000.0, size)
        if self.listener is not None:
            self.listener(values, ts_ms, t_sub, size)

    def _values(self, result, w, h):
        if not result.face_landmarks:
            return None
        mats = result.facial_transformation_matrixes
        values = gaze.frame_values(result.face_landmarks[0], w, h,
                                   result.face_blendshapes[0] if result.face_blendshapes else None,
                                   mats[0] if mats else None, self.calib, self.left_means)
        # AD-050 §3: the whole landmark geometry for the face-mesh export (face_mesh_export.py)
        values["landmarks"] = face_mesh_export.landmarks_array(result.face_landmarks[0])
        values["matrix"] = np.asarray(mats[0], dtype=np.float32) if mats else None
        return values

    def process(self, bgr: np.ndarray, ts_ms: int) -> dict:
        """-> dict(values, convert_ms, infer_ms, post_ms, latency_ms, result_ts). In live_stream mode ``values`` is
        the newest result that has arrived (may belong to an earlier frame: see result_ts)."""
        ts_ms = int(ts_ms)
        if ts_ms <= self._last_ts:  # MediaPipe needs strictly increasing timestamps
            ts_ms = self._last_ts + 1
        self._last_ts = ts_ms
        h, w = bgr.shape[:2]
        t0 = time.perf_counter()
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        img = common.to_mp_image(rgb)
        t1 = time.perf_counter()
        out = dict(convert_ms=(t1 - t0) * 1000.0, latency_ms=None, result_ts=ts_ms)
        if self.mode == "live_stream":
            with self._lock:
                self._pending[ts_ms] = (t0, (w, h))
            self.submitted += 1
            self.landmarker.detect_async(img, ts_ms)
            t2 = time.perf_counter()
            with self._lock:
                latest = self._latest
            out.update(infer_ms=(t2 - t1) * 1000.0, post_ms=0.0)  # infer_ms = submit cost only here
            if latest is None:
                out.update(values=None, result_ts=None)
            else:
                out.update(values=latest[0], result_ts=latest[1], latency_ms=latest[2])
            return out
        if self.mode == "video":
            res = self.landmarker.detect_for_video(img, ts_ms)
        else:
            res = self.landmarker.detect(img)
        t2 = time.perf_counter()
        values = self._values(res, w, h)
        t3 = time.perf_counter()
        out.update(values=values, infer_ms=(t2 - t1) * 1000.0, post_ms=(t3 - t2) * 1000.0,
                   latency_ms=(t3 - t0) * 1000.0)
        if self.listener is not None:
            self.listener(values, ts_ms, t0, (w, h))
        return out

    def close(self):
        self.landmarker.close()
