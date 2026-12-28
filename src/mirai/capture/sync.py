"""Video and timeline in step (AD-053 §5.8; AD-047 §17 addendum, AD-046 D8 amendment). Pure mapping, by time.

A capture layer's animation frame `start + i` shows the take at time `offset_s + i / fps` (`fps` = the rate recorded
at import, `CaptureSource.fps`: a later change of the scene's rate does not move the samples against the video). The
face mesh's time is the video's time (AD-050 §5), and video frames count from 0 at time 0 (AD-047 §15). With equal
rates and no offset, animation frame N + 1 is video frame N; with different rates a frame may repeat or skip, it never
drifts. Rounding is half up (not Python's half to even), so a frame on a boundary always goes the same way.
"""

from __future__ import annotations

import math


def take_time(frame: int, start: int, fps: float, offset_s: float) -> float:
    return (int(frame) - int(start)) / float(fps) + float(offset_s)


def animation_frame(t: float, start: int, fps: float, offset_s: float) -> int:
    return int(start) + math.floor((float(t) - float(offset_s)) * float(fps) + 0.5)


def video_frame(frame: int, source, video_fps: float) -> int:
    """The video frame animation frame `frame` shows (not clamped below 0 here: the caller clamps to the video)."""
    t = take_time(frame, source.start, source.fps, source.offset_s)
    return math.floor(t * float(video_fps) + 0.5 + 1e-9)


def frame_of_video(video_frame_: int, source, video_fps: float) -> int:
    """The animation frame of video frame `video_frame_` (not clamped to the range)."""
    return animation_frame(int(video_frame_) / float(video_fps), source.start, source.fps, source.offset_s)
