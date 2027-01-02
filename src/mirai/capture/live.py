"""One live result of the tracker as values of Gollum's controls (AD-053 §24, trial). Pure: packets in, channel values out.

The steps are the capture import's (`importer`, `performer.prep`, `performer.solver`, `lid_range`), so a live expression
arrives on the same target with the same strength as the same expression in an imported take. What differs, because a
live frame knows only the past (constants `PROVISIONAL`):

- **Smoothing** is a One-Euro filter in one direction. Offline it runs forward and backward and has no delay; here calm
  costs delay, so the artist chooses (`LEVELS`).
- **Neutral** (gaze straight ahead, head straight, lids at rest) is the median of `NEUTRAL_S` seconds after the start
  or after „Neutral neu“, instead of the take's median and calmest frames. The gaze is measured from there sideways
  too: live, the performer looks at the screen, not into the camera.
- **Lids**: the performer's own range (`lid_range`) is scaled to today's neutral opening (another camera height reads
  the same eye as more or less open).
- A frame without a face keeps the last values.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

import numpy as np

from .. import head_controls, jaw_controls
from ..animation import channels as kinds
from ..face_retarget.jaw import gollum_fraction
from ..lid_controls import angle_degrees as lid_degrees
from ..lid_controls import name_side_sign
from ..performer import prep
from ..performer.solver import Solver
from . import importer, lid_range
from .live_link import Packet

NEUTRAL_S = 1.0
NEUTRAL_LEAST = 8  # packets with a face
RESTART_S = 0.5  # a longer pause starts the filters fresh
OFF, LIGHT, STRONG = "aus", "leicht", "stark"
#: smoothing level -> (lowest cutoff Hz, cutoff per speed) of the landmarks (px), and of the angles and lids (degrees, %)
LEVELS = {OFF: None, LIGHT: ((3.0, 0.08), (3.0, 0.10)), STRONG: ((1.2, 0.05), (1.2, 0.06))}


class OneEuro:
    """`performer.one_euro` in one direction, one frame at a time, on (n, d) values; the speed is per row."""

    def __init__(self, min_cutoff: float, beta: float, d_cutoff: float = 1.0) -> None:
        self.min_cutoff, self.beta, self.d_cutoff = min_cutoff, beta, d_cutoff
        self._last = self._speed = None
        self._t = 0.0

    def __call__(self, x: np.ndarray, t_s: float) -> np.ndarray:
        dt = t_s - self._t
        self._t = t_s
        if self._last is None or dt <= 0.0 or dt > RESTART_S:
            self._last, self._speed = x.copy(), np.zeros(len(x))
            return x
        speed = np.linalg.norm(x - self._last, axis=1) / dt
        self._speed = self._speed + _share(self.d_cutoff, dt) * (speed - self._speed)
        a = _share(self.min_cutoff + self.beta * self._speed, dt)
        self._last = self._last + a[:, None] * (x - self._last)
        return self._last


def _share(cutoff, dt: float):
    return 1.0 / (1.0 + 1.0 / (2.0 * math.pi * cutoff * dt))


@dataclass(frozen=True)
class Character:
    """What the live values drive: the scene's controls and the expressions' targets."""

    rig: object
    head: object  # the head's ObjectId, None without „Gesicht zuordnen“
    bound: dict  # expression name -> LayerId
    has_eyes: bool
    head_ready: bool  # a turned head carries its whole skin


@dataclass(frozen=True)
class Neutral:
    gaze_x: float
    gaze_y: float
    apart: float  # `gaze_y` minus MediaPipe's own look score
    raw_open: dict  # "L" / "R"
    head: np.ndarray  # (3, 3)


class LiveSolve:
    """The running state of one live session: filters, neutral look, the last solve (warm start)."""

    def __init__(self, profile, names, settings, level: str = LIGHT) -> None:
        self.profile = profile
        self.solver = Solver(profile.neutral, profile.solve_shapes(settings.carry), names, settings)
        self.lids = lid_range.of_profile(profile)
        self.opts = importer.Options(fps=30.0, start=0)
        self.neutral: Neutral | None = None
        self.weights = np.zeros(self.solver.K)
        self._asked: list | None = []  # the packets of the running neutral second, None = not asked
        self._gaze = [0.0, 0.0]
        self._recent: deque = deque(maxlen=self.opts.hold_pad + 1)
        self._held = 0
        self.set_level(level)

    def set_level(self, level: str) -> None:
        self.level = level
        cut = LEVELS[level]
        self._points = None if cut is None else OneEuro(*cut[0])
        self._values = {} if cut is not None else None

    def ask_neutral(self) -> None:
        self._asked = []

    @property
    def asking(self) -> bool:
        return self._asked is not None

    def _smooth(self, key: str, values, t_s: float) -> list:
        x = np.asarray(values, dtype=np.float64)
        if self._values is None:
            return x.tolist()
        if key not in self._values:
            self._values[key] = OneEuro(*LEVELS[self.level][1])
        return self._values[key](x.reshape(1, -1), t_s)[0].tolist()

    def _collect(self, p: Packet) -> None:
        kept = self._asked
        kept.append(p)
        if len(kept) < NEUTRAL_LEAST or p.t_ms - kept[0].t_ms < 1000.0 * NEUTRAL_S:
            return
        self._asked = None
        e = {k: np.array([q.eyes[k] for q in kept]) for k in p.eyes}
        raw = {s: e[f"{s}_raw_open"] for s in lid_range.SIDES}
        # a blink during the second must not count as the eyes at rest
        both = np.fmin(raw["L"], raw["R"])
        seen = both >= 0.75 * np.nanmedian(both) if np.isfinite(both).any() else np.ones(len(kept), dtype=bool)
        median = lambda v: float(np.nanmedian(v[seen])) if np.isfinite(v[seen]).any() else math.nan  # noqa: E731
        m = np.stack([q.matrix[:3, :3] for q in kept])
        rot = m / np.linalg.norm(m, axis=1, keepdims=True)
        self.neutral = Neutral(median(e["gaze_x"]), median(e["gaze_y"]), median(e["gaze_y"] - e["bs_gaze_y"]),
                               {s: median(raw[s]) for s in raw},
                               np.array(head_controls.matrix(*np.median(importer.rotation_angles(rot), axis=0))))

    def _solve(self, p: Packet) -> float:
        """Updates `weights`; -> the jaw's opening angle."""
        points = p.points
        if self._points is not None:
            w, h = p.resolution
            scale = np.array([w, h, w], dtype=np.float64)
            points = self._points(points * scale, p.t_ms / 1000.0) / scale
        fr = prep.frame(points, p.matrix, p.resolution, self.profile.depth_k, self.profile.neutral)
        if self.solver.K:
            self.weights = self.solver.solve(fr.residual, start=self.weights)
        return fr.jaw_deg

    def _look(self, p: Packet, t_s: float) -> tuple:
        """(yaw, pitch) in degrees."""
        e, opts, rest = p.eyes, self.opts, self.neutral
        shut = max(_number(e["L_closure"]), _number(e["R_closure"])) > opts.hold_closure
        small = e["eye_width_px"] < opts.min_eye_px
        if rest is None or shut or small or not math.isfinite(e["gaze_x"]):
            if self._recent:  # the frames of the closing lid read as a look down: back to before, behind the lid
                self._gaze = self._recent[0]
                self._recent.clear()
            self._held = opts.hold_pad  # an opening eye still reads wrong
        elif self._held:
            self._held -= 1
        else:
            yaw_max, pitch_max = opts.pad_degrees
            yaw = opts.gain * (e["gaze_x"] - rest.gaze_x)
            pitch = self._gaze[1]
            apart = e["gaze_y"] - e["bs_gaze_y"] - rest.apart
            if math.isfinite(e["gaze_y"]) and not abs(apart) > importer.IRIS_LOST:
                open_ = 0.5 * (e["L_raw_open"] + e["R_raw_open"])
                usual = 0.5 * (rest.raw_open["L"] + rest.raw_open["R"])
                wider = _number(min(max(open_ / usual - 1.0, -1.0), 1.0)) if usual > 1e-6 else 0.0
                leak = opts.lid_leak[0 if wider > 0.0 else 1] * wider
                pitch = opts.gain_y * (e["gaze_y"] - rest.gaze_y + leak)
            self._gaze = self._smooth("gaze", (min(max(yaw, -yaw_max), yaw_max),
                                               min(max(pitch, -pitch_max), pitch_max)), t_s)
            self._recent.append(self._gaze)
        return tuple(self._gaze)

    def _lid(self, p: Packet, side: str) -> float:
        """The lid fraction: 0 at rest, 1 shut, negative = wider."""
        raw = p.eyes[f"{side}_raw_open"]
        today = None if self.neutral is None else self.neutral.raw_open[side]
        known = today is not None and math.isfinite(today) and today > 1e-3
        if self.lids is not None and math.isfinite(raw):
            neutral = self.lids[side][0]
            if known and lid_range.USUAL[0] <= today / neutral <= lid_range.USUAL[1]:
                raw *= neutral / today
            return float(lid_range.closing(np.array([raw]), self.lids[side])[0])
        closure = 1.0 - raw / today if known and math.isfinite(raw) else _number(p.eyes[f"{side}_closure"])
        opts = self.opts
        return min(max((closure - opts.lid_open) / (opts.lid_closed - opts.lid_open), 0.0), 1.0)

    def values(self, p: Packet, who: Character) -> dict:
        """{Channel: value} of one packet; {} without a face."""
        if not p.face:
            return {}
        t_s = p.t_ms / 1000.0
        if self._asked is not None:
            self._collect(p)
        out: dict = {}
        rig = who.rig
        jaw_deg = self._solve(p)
        if who.head_ready and self.neutral is not None:
            bone = head_controls.head_bone(rig)
            m = p.matrix[:3, :3]
            rot = (m / np.linalg.norm(m, axis=0, keepdims=True)) @ self.neutral.head.T
            angles = self._smooth("head", importer.rotation_angles(rot[None])[0], t_s)
            for axis, angle in zip(head_controls.AXES, angles):
                out[kinds.head_channel(bone, axis)] = angle
        for control in rig.jaw_controls if rig is not None else ():
            if control.open_rotation is not None:
                open_deg = jaw_controls.angle_degrees(control.open_rotation)
                out[kinds.jaw_channel(control.bone)] = min(max(100.0 * gollum_fraction(jaw_deg, open_deg), 0.0), 100.0)
        pitch = None
        if who.has_eyes:
            yaw, pitch = self._look(p, t_s)
            out.update(zip(kinds.gaze_channels(), (yaw, pitch)))
        sides = {}
        for control in rig.lid_controls if rig is not None else ():
            sign = name_side_sign(rig, control.eye)
            if sign != 0:
                sides[control] = "L" if sign < 0 else "R"
        if sides:
            closed = dict(zip(lid_range.SIDES, self._smooth(
                "lids", [100.0 * self._lid(p, side) for side in lid_range.SIDES], t_s)))
            for control, side in sides.items():
                value = closed[side] / 100.0
                if pitch is not None and control.upper_closed is not None:
                    value = float(lid_range.without_follow(np.array(value), np.array(pitch), control.upper_follow,
                                                           lid_degrees(control.upper_closed)))
                out[kinds.lid_channel((control.eye, "blink"))] = 100.0 * min(max(value, -1.0), 1.0)
        if who.head is not None:
            for name, w in zip(self.solver.names, self.weights):
                layer_id = who.bound.get(name)
                if layer_id is not None:
                    channel = kinds.morph_channel(who.head, layer_id)
                    out[channel] = max(out.get(channel, 0.0), 100.0 * float(w))
        return out


def _number(x: float) -> float:
    return x if math.isfinite(x) else 0.0
