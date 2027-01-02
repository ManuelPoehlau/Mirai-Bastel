"""A solved take becomes a capture layer's sampled tracks (AD-053 §5.4, §6.2, §6.3; P-10). Pure: arrays in, values out.

The worker (`performer.analysis.run`, the strip's own whole-take solve) gives one weight per active expression and the
jaw's opening angle for every take row with a face; this module puts them, and the gaze and lid values of the take's
CSV, on the animation's frame grid:

- **Time, not index** (§5.8): animation frame `start + i` ↔ take time `offset_s + i / fps` (seconds; the take's own
  real times, VFR safe). A value between two take rows is linear in time; rows without a face hold the last good
  value (the first good one before any). The take covers `floor((last − offset) · fps) + 1` frames.
- **Expressions** (§6.2): weight × 100, whole percent (D4: 1 % of a 1 cm target is 0.1 mm, below MediaPipe's noise).
  A name bound in the character set (§5.3) goes to `morph (layer_id,)` on the head; an unbound one to `expression
  (name,)` on the head (SO-1.5: kept, not live, converted when a target is bound).
- **Jaw** (§6.3): the angle of the existing jaw split as a fraction of each jaw control's captured „Offen“ angle
  (`face_retarget.jaw.gollum_fraction`: the same angle as the performer), 0…100 %.
- **Lids and gaze** (§6.3, P-10, the mappings of ``experiments/face_tracking_mediapipe/track_to_keys.py`` promoted):
  per eye, inside the performer's own range when the profile holds one (`lid_range`, §23.1: also wider than at rest), else
  `blink % = 100 · clamp((closure − open) / (closed − open))` from the landmark closure, the viewer's left eye
  on the eye bone with the left side token (Manu 2026-12-17), 0 % on a frame without a face; the gaze `yaw = gain ·
  gaze_x` and `pitch = gain_y · gaze_height(…)`, held while a lid is closed, the eye is narrower than
  `min_eye_px` or no face was found (widened by `hold_pad` frames), then a centred moving average over `gaze_smooth`
  frames, clamped to the pad. Constants as in the script (`PROVISIONAL`), except the gaze hold and the height.
- **Gaze height** (AD-053 §20.1): the landmark `gaze_y` moves with the lids (wide eyes read as looking down, half-closed
  ones as looking up), so `lid_leak` times the lid opening relative to the neutral one is added, and the take's own
  neutral frames (no expression, eyes open) are 0°. Rows where the iris landmarks jumped off the eye are held.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np

from core.animation import Channel, SampledTrack

from .. import head_controls, jaw_controls
from ..animation import channels as kinds
from ..face_retarget.jaw import gollum_fraction
from ..lid_controls import angle_degrees as lid_degrees
from ..lid_controls import name_side_sign
from ..performer.vocabulary import german
from . import lid_range


#: Closure up to which an eye counts as open when the neutral look is searched (`PROVISIONAL`).
OPEN_EYE = 0.30
#: Least disagreement of the two height measures that counts as a lost iris (`PROVISIONAL`).
IRIS_LOST = 0.5


@dataclass(frozen=True)
class Options:
    fps: float
    start: int
    offset_s: float = 0.0
    gaze: bool = True
    pitch: bool = True
    gain: float = 35.0
    gain_y: float = 25.0
    hold_closure: float = 0.75  # really shut: a look down lowers the lids to 0.3-0.7 (report §12.8)
    lid_leak: tuple = (0.65, 0.30)  # gaze_y units per 100 % of the neutral lid opening: wider, narrower than neutral
    min_eye_px: float = 10.0
    hold_pad: int = 2
    gaze_smooth: int = 3
    lid_open: float = 0.10
    lid_closed: float = 0.85
    pad_degrees: tuple = (45.0, 35.0)
    head_smooth: int = 5  # centred moving average over the head's angles, frames (`PROVISIONAL`)
    lids: dict | None = None  # the performer's own range per side (`lid_range`), None = `lid_open` / `lid_closed`


@dataclass(frozen=True)
class Plan:
    """What an import writes into its capture layer."""

    samples: tuple[SampledTrack, ...]
    frames: int
    bound: tuple[str, ...] = ()
    unbound: tuple[str, ...] = ()
    expressions: dict = field(default_factory=dict)  # int LayerId -> expression name
    notes: tuple[str, ...] = ()

    @property
    def end(self) -> int:
        return self.samples[0].end if self.samples else 0


def frame_times(last_s: float, fps: float, offset_s: float) -> np.ndarray:
    """The take times (s) of the animation frames `start`, `start + 1`, … the take covers (at least one)."""
    n = max(1, int(math.floor((last_s - offset_s) * fps + 1e-9)) + 1)
    return offset_s + np.arange(n) / float(fps)


def held(values: np.ndarray) -> np.ndarray:
    """NaN replaced by the last good value (the first good one before any); all NaN -> zeros."""
    v = np.asarray(values, dtype=np.float64).copy()
    good = np.isfinite(v)
    if not good.any():
        return np.zeros_like(v)
    idx = np.where(good, np.arange(len(v)), -1)
    np.maximum.accumulate(idx, out=idx)
    first = int(np.argmax(good))
    idx[idx < 0] = first
    return v[idx]


def resample(times_s: np.ndarray, values: np.ndarray, ts: np.ndarray) -> np.ndarray:
    """`values` per take row (NaN = no value) at the times `ts`: held over missing rows, linear in time between rows,
    held at the ends."""
    return np.interp(ts, times_s, held(values))


def _moving_average(v: np.ndarray, width: int) -> np.ndarray:
    if width <= 1 or len(v) == 0:
        return v
    h = width // 2
    c = np.concatenate([[0.0], np.cumsum(v)])
    i = np.arange(len(v))
    lo, hi = np.maximum(0, i - h), np.minimum(len(v), i + h + 1)
    return (c[hi] - c[lo]) / (hi - lo)


def _widen(bad: np.ndarray, pad: int) -> np.ndarray:
    if pad <= 0 or not bad.any():
        return bad
    out = bad.copy()
    for d in range(1, pad + 1):
        out[d:] |= bad[:-d]
        out[:-d] |= bad[d:]
    return out


def _hold_where(v: np.ndarray, bad: np.ndarray) -> np.ndarray:
    w = v.astype(np.float64).copy()
    w[bad] = np.nan
    return held(w) if (~bad).any() else v


def gaze_height(eyes, activity: np.ndarray | None, opts: Options) -> np.ndarray:
    """`gaze_y` per take row without the lids' share and with the take's neutral look at 0 (NaN = no value).
    `activity`: how much expression a row shows (NaN = unknown), None without expressions. The neutral rows are the
    calmest quarter of the rows with open eyes; a take without expression values uses all its rows with open eyes."""
    y = eyes.gaze_y.astype(np.float64)
    closure = np.fmax(eyes.closure["L"], eyes.closure["R"])
    usable = np.isfinite(y) & (np.nan_to_num(eyes.face, nan=0.0) >= 0.5)
    neutral = usable & (np.nan_to_num(closure, nan=0.0) <= OPEN_EYE)
    if activity is not None and (neutral & np.isfinite(activity)).any():
        known = neutral & np.isfinite(activity)
        neutral = known & (activity <= np.quantile(activity[known], 0.25))
    if not neutral.any():
        neutral = usable
    if not neutral.any():
        return np.full_like(y, np.nan)
    rest = float("nan")
    if eyes.openness is not None:
        gaps = eyes.openness[neutral]
        gaps = gaps[np.isfinite(gaps)]
        rest = float(np.median(gaps)) if len(gaps) else float("nan")
    if rest > 1e-6:
        relative = np.clip(eyes.openness / rest - 1.0, -1.0, 1.0)
    else:  # an older CSV: only the closing side is known
        relative = -closure
    relative = np.nan_to_num(relative, nan=0.0)
    wide, narrow = opts.lid_leak
    y = y + np.where(relative > 0.0, wide, narrow) * relative
    return y - float(np.median(y[neutral]))


def _iris_lost(eyes, usable: np.ndarray) -> np.ndarray:
    """Rows where the iris landmarks jumped off the eye: `gaze_y` and MediaPipe's own look score, which otherwise move
    together, suddenly disagree (measured: five frames of a -30° jump while the eyes looked straight ahead)."""
    lost = np.zeros(len(eyes.gaze_y), dtype=bool)
    if eyes.score_y is None:
        return lost
    apart = eyes.gaze_y - eyes.score_y
    known = usable & np.isfinite(apart)
    if known.any():
        off = np.abs(apart - np.median(apart[known]))
        limit = max(IRIS_LOST, 5.0 * 1.4826 * float(np.median(off[known])))
        lost[known] = off[known] > limit
    return lost


def head_angles(matrices: np.ndarray, face: np.ndarray) -> np.ndarray | None:
    """(n, 3) degrees: the head's yaw, pitch and roll per take row (`head_controls` signs) from MediaPipe's head pose,
    relative to the take's median pose, so a camera beside or below the face is no turn of its own. NaN without a
    face, None when no row has one."""
    m = np.asarray(matrices, dtype=np.float64)[:, :3, :3]
    good = np.asarray(face, dtype=bool) & np.isfinite(m).all(axis=(1, 2)) & (np.abs(m).sum(axis=(1, 2)) > 1e-6)
    if not good.any():
        return None
    rot = m[good] / np.linalg.norm(m[good], axis=1, keepdims=True)
    rest = np.array(head_controls.matrix(*np.median(rotation_angles(rot), axis=0)))
    out = np.full((len(m), 3), np.nan)
    out[good] = rotation_angles(rot @ rest.T)
    return out


def rotation_angles(rot: np.ndarray) -> np.ndarray:
    """yaw, pitch, roll in degrees of rotations `Ry(yaw)·Rx(-pitch)·Rz(roll)`."""
    return np.degrees(np.stack([np.arctan2(rot[:, 0, 2], rot[:, 2, 2]), np.arcsin(np.clip(rot[:, 1, 2], -1.0, 1.0)),
                                np.arctan2(rot[:, 1, 0], rot[:, 1, 1])], axis=1))


def _whole(values: np.ndarray) -> tuple:
    return tuple(float(x) for x in np.rint(values))


def plan(*, t_ms: np.ndarray, face: np.ndarray, rows: np.ndarray, weights: np.ndarray, jaw_deg: np.ndarray,
         names: tuple, eyes, rig, head, bound: dict, opts: Options, has_eyes: bool = True,
         last_s: float | None = None, head_turn: np.ndarray | None = None) -> Plan:
    """The sampled tracks of one take (module docstring). `rows` / `weights` / `jaw_deg`: the solve's rows with a face
    and their values; `eyes`: `track_csv.EyeColumns` or None; `head`: the head's ObjectId (None: no expression
    channels); `bound`: expression name -> LayerId of its Gollum target; `last_s`: the last take time to cover (the
    video lane's „Bis“; None = the take's end); `head_turn`: (n, 3) the head's yaw, pitch, roll (`head_angles`) or None."""
    times = np.asarray(t_ms, dtype=np.float64) / 1000.0
    n_rows = len(times)
    end_s = float(times[-1]) if last_s is None else min(float(times[-1]), float(last_s))
    ts = frame_times(max(end_s, opts.offset_s), opts.fps, opts.offset_s)
    start = int(opts.start)
    samples: list[SampledTrack] = []
    notes: list[str] = []
    expressions: dict = {}
    bound_names, unbound_names = [], []
    rows = np.asarray(rows, dtype=np.int64)

    def per_row(column: np.ndarray) -> np.ndarray:
        out = np.full(n_rows, np.nan)
        out[rows] = column
        return out

    # the head (§23.3)
    head_bone = None if head_turn is None else head_controls.head_bone(rig)
    if head_bone is not None and np.isfinite(head_turn).any():
        for k, axis in enumerate(head_controls.AXES):
            v = np.clip(_moving_average(resample(times, head_turn[:, k], ts), opts.head_smooth),
                        -head_controls.MAX_DEGREES, head_controls.MAX_DEGREES)
            samples.append(SampledTrack(kinds.head_channel(head_bone, axis), start,
                                        tuple(round(float(x), 2) for x in v)))
    elif head_turn is not None and rig is not None:
        notes.append("Kopf: kein Kopf-Knochen gefunden - keine Kopfdrehung")
    # the jaw (§6.3)
    jaws = [c for c in (rig.jaw_controls if rig is not None else ()) if c.open_rotation is not None]
    if rig is not None and rig.jaw_controls and not jaws:
        notes.append("Kiefer: noch keine Offen-Pose übernommen - keine Kiefer-Werte")
    if rows.size and jaws:
        angle = resample(times, per_row(np.asarray(jaw_deg, dtype=np.float64)), ts)
        for control in jaws:
            open_deg = jaw_controls.angle_degrees(control.open_rotation)
            pct = np.clip(100.0 * np.array([gollum_fraction(a, open_deg) for a in angle]), 0.0, 100.0)
            samples.append(SampledTrack(kinds.jaw_channel(control.bone), start, _whole(pct)))
    # the gaze (P-10); before the lids, which take off what they follow of it anyway
    gaze_samples: list[SampledTrack] = []
    pitch = None
    if opts.gaze and eyes is not None and eyes.has_gaze and has_eyes:
        no_face = ~(np.nan_to_num(eyes.face, nan=0.0) >= 0.5) | ~np.isfinite(eyes.gaze_x)
        closed = np.maximum(np.nan_to_num(eyes.closure["L"]), np.nan_to_num(eyes.closure["R"])) > opts.hold_closure
        small = np.isfinite(eyes.eye_width_px) & (eyes.eye_width_px < opts.min_eye_px)
        bad_src = no_face | closed | small
        yaw_max, pitch_max = opts.pad_degrees
        axes = [(eyes.gaze_x, bad_src, kinds.YAW, opts.gain, yaw_max)]
        if opts.pitch and np.isfinite(eyes.gaze_y).any():
            activity = None
            if rows.size and names:
                activity = per_row(np.abs(np.asarray(weights, dtype=np.float64)).sum(axis=1))
            height = gaze_height(eyes, activity, opts)
            bad_height = bad_src | _iris_lost(eyes, ~bad_src) | ~np.isfinite(height)
            axes.append((height, bad_height, kinds.PITCH, opts.gain_y, pitch_max))
        for column, bad_rows, axis, gain, limit in axes:
            bad = _widen(np.interp(ts, times, bad_rows.astype(np.float64)) > 0.0, opts.hold_pad)
            src = column.astype(np.float64).copy()
            src[bad_rows] = np.nan
            v = np.interp(ts, times, held(src))
            v = _hold_where(v, bad)
            v = _moving_average(v, opts.gaze_smooth)
            deg = np.clip(gain * v, -limit, limit)
            if axis == kinds.PITCH:
                pitch = deg
            gaze_samples.append(SampledTrack(Channel(kinds.GAZE, (axis,)), start, tuple(round(float(x), 3) for x in deg)))
    # the lids (P-10)
    face_on_grid = resample(times, np.asarray(face, dtype=np.float64), ts) > 0.5
    if eyes is not None and rig is not None:
        for control in rig.lid_controls:
            sign = name_side_sign(rig, control.eye)
            if sign == 0:
                notes.append(f"Lid-Regler an {rig.bone(control.eye).name!r}: kein Seiten-Token - ohne Lid-Werte")
                continue
            side = "L" if sign < 0 else "R"
            if not eyes.has_lid(side):
                continue
            if opts.lids is not None and eyes.raw_open is not None and np.isfinite(eyes.raw_open[side]).any():
                value = lid_range.closing(resample(times, eyes.raw_open[side], ts), opts.lids[side])
            else:
                closure = resample(times, eyes.closure[side], ts)
                value = np.clip((closure - opts.lid_open) / (opts.lid_closed - opts.lid_open), 0.0, 1.0)
            if pitch is not None and control.upper_closed is not None:
                value = lid_range.without_follow(value, pitch, control.upper_follow, lid_degrees(control.upper_closed))
            pct = 100.0 * np.clip(value, -1.0, 1.0)
            pct[~face_on_grid] = 0.0
            samples.append(SampledTrack(kinds.lid_channel((control.eye, "blink")), start, _whole(pct)))
    samples.extend(gaze_samples)
    # the expressions (§6.2)
    if rows.size and names and head is None:
        notes.append("Ausdrücke: ohne „Gesicht zuordnen“ kein Kopf - nur Kiefer, Lider und Blick")
    elif rows.size:
        W = np.asarray(weights, dtype=np.float64)
        shared: dict = {}  # LayerId of a bound target -> its place in `samples`
        for k, name in enumerate(names):
            pct = resample(times, per_row(W[:, k]), ts) * 100.0
            layer_id = bound.get(name)
            if layer_id is not None and int(layer_id) in shared:
                # two expressions on one target (one smile for left and right): the stronger value counts
                i = shared[int(layer_id)]
                samples[i] = replace(samples[i], values=_whole(np.maximum(samples[i].values, pct)))
                notes.append(f"„{german(name)}“ und „{german(expressions[int(layer_id)])}“ teilen sich ein Ziel: "
                             "der stärkere Wert zählt")
                bound_names.append(name)
                continue
            if layer_id is not None:
                channel = kinds.morph_channel(head, layer_id)
                expressions[int(layer_id)] = name
                shared[int(layer_id)] = len(samples)
                bound_names.append(name)
            else:
                channel = Channel(kinds.EXPRESSION, (name,), object=head)
                unbound_names.append(name)
            samples.append(SampledTrack(channel, start, _whole(pct)))
    return Plan(tuple(samples), len(ts), tuple(bound_names), tuple(unbound_names), expressions, tuple(notes))
