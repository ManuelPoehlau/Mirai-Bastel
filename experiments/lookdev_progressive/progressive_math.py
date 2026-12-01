"""Pure helpers of the Stage-0 probe (reassessment 2026-12-01 §10.1; no GL, no app): the jitter sequences, the projection
offset, sRGB, the three ways of averaging samples, the cap of key directions and the go / no-go thresholds.

Everything here is NumPy or plain Python, tested headless (`tests/test_progressive_math.py`).
"""

from __future__ import annotations

import math
import statistics

import numpy as np

# -- go / no-go thresholds (reassessment §10.1; `PROVISIONAL` proposals, Manu decides on the numbers) -----------------

#: E-2: a composite tick (colour + depth write) and each copy, GPU ms at 1024x768.
COMPOSITE_MAX_MS = 1.0
COPY_MAX_MS = 1.0
#: E-4: the wall time of one refinement sample tick (the input-latency ceiling, AD-040 §4.2).
SAMPLE_WALL_MAX_MS = 50.0
#: E-3: frames of render -> sample per format and size (AD-040 §11.2).
E3_FRAMES = 600
#: E-5: S9's mean error against the 32-key reference (PCSS assessment §12), display values 0..255.
S9_MAE = 1.83


# -- jitter --------------------------------------------------------------------------------------------------------

def halton(index: int, base: int) -> float:
    """The radical inverse of `index` in `base` (index 0 = 0.0)."""
    if index < 0 or base < 2:
        raise ValueError("halton: index >= 0, base >= 2")
    f, r, i = 1.0, 0.0, int(index)
    while i > 0:
        f /= base
        r += f * (i % base)
        i //= base
    return r


def halton_offsets(count: int) -> list[tuple[float, float]]:
    """Sub-pixel offsets (pixels, each in [-0.5, 0.5)) for `count` samples. Sample 0 is unjittered: it supplies the
    depth the overlays draw against (reassessment §9.2); sample k >= 1 is Halton(2, 3) at index k, centred."""
    if count < 1:
        raise ValueError("halton_offsets: count >= 1")
    return [(0.0, 0.0)] + [(halton(k, 2) - 0.5, halton(k, 3) - 0.5) for k in range(1, count)]


def jitter_projection(proj, dx_px: float, dy_px: float, width: int, height: int) -> list[float]:
    """The column-major 4x4 `proj` (as `Camera.build_projection_matrix` returns it) moved by (dx, dy) pixels on the
    screen: clip.xy += 2 (dx / width, dy / height) * clip.w, so every vertex lands the same sub-pixel amount over,
    perspective or orthographic."""
    if len(proj) != 16 or width <= 0 or height <= 0:
        raise ValueError("jitter_projection: a 16-value matrix and a positive size")
    out = [float(v) for v in proj]
    jx, jy = 2.0 * dx_px / width, 2.0 * dy_px / height
    for c in range(4):
        w = out[c * 4 + 3]
        out[c * 4 + 0] += jx * w
        out[c * 4 + 1] += jy * w
    return out


# -- sRGB and averaging (reassessment L-1) ---------------------------------------------------------------------------

def srgb_encode(c) -> np.ndarray:
    """Production's encode (`lookdev_optics.srgb_encode`, the exact piecewise curve)."""
    c = np.clip(np.asarray(c, dtype=np.float64), 0.0, 1.0)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1.0 / 2.4) - 0.055)


def srgb_decode(c) -> np.ndarray:
    """The inverse of `srgb_encode` on [0, 1]."""
    c = np.clip(np.asarray(c, dtype=np.float64), 0.0, 1.0)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def to8(c) -> np.ndarray:
    """Display values in [0, 1] -> uint8, rounded."""
    return np.clip(np.round(np.asarray(c, dtype=np.float64) * 255.0), 0, 255).astype(np.uint8)


#: Production's luminance weights of the Reinhard curve (`lookdev_optics.LUMA`, `LD_LUMA`).
LUMA = np.array([0.2126, 0.7152, 0.0722])
#: The largest tone-mapped luminance `untone` inverts (8-bit white is not invertible: L / (1 + L) -> 1 at infinity).
UNTONE_MAX = 0.996


def tone(c) -> np.ndarray:
    """Production's luminance Reinhard (`lookdev_optics.tone`, "reinhard"): c / (1 + L(c))."""
    c = np.maximum(np.asarray(c, dtype=np.float64), 0.0)
    return c / (1.0 + c @ LUMA)[..., None]


def untone(t) -> np.ndarray:
    """The inverse of `tone`: t / (1 - L(t)), with L(t) capped at `UNTONE_MAX`. Values above 1 come out - an
    accumulator holding them needs a float format (RGBA16F), not 16-bit unorm."""
    t = np.clip(np.asarray(t, dtype=np.float64), 0.0, 1.0)
    lum = np.minimum(t @ LUMA, UNTONE_MAX)
    return t / (1.0 - lum)[..., None]


AVERAGING = ("post", "inv", "enc")


def average_display(samples8, mode: str) -> np.ndarray:
    """The mean of 8-bit display samples (each tone-mapped and encoded, as the LookDev frame is):
    - "post": decoded to linear, averaged, encoded again - the accumulator of the reassessment §9.2 (the tone curve
      stays applied per sample, so the mean is the mean of tone-mapped values);
    - "inv": decoded and the tone curve undone (`untone`), averaged, tone-mapped and encoded again - the mean of the
      light itself, as a linear capture gives it, from 8-bit frames (needs a float accumulator);
    - "enc": the encoded values averaged as they are - the error L-1 names (penumbrae and edges too dark)."""
    if mode not in AVERAGING:
        raise ValueError(f"average_display: mode one of {AVERAGING}")
    stack = np.stack([np.asarray(s, dtype=np.float64) / 255.0 for s in samples8])
    if mode == "enc":
        return to8(stack.mean(axis=0))
    if mode == "inv":
        return to8(srgb_encode(tone(untone(srgb_decode(stack)).mean(axis=0))))
    return to8(srgb_encode(srgb_decode(stack).mean(axis=0)))


def running_mean(samples) -> np.ndarray:
    """What an accumulator holds after adding `samples` in order with weight 1 / (k + 1): their plain mean (float64;
    the reference the GL accumulator is checked against)."""
    acc = None
    for k, s in enumerate(samples):
        s = np.asarray(s, dtype=np.float64)
        acc = s.copy() if acc is None else acc + (s - acc) / (k + 1)
    if acc is None:
        raise ValueError("running_mean: no samples")
    return acc


# -- the jittered key (reassessment §9.3) ----------------------------------------------------------------------------

def world_cap_directions(l0, size: float, count: int) -> np.ndarray:
    """(count, 3) unit directions toward the key, spread over its disc around the world direction `l0`: the cap with
    sin sigma = size x sin 40° and the Vogel spiral of the PCSS reference (`area_math.cap_directions`), in the key's
    frame (`area_math.frame_for`, production's `key_frame`) - the same set `compare.render_reference` puts the key on."""
    import area_math as am

    l0 = np.asarray(l0, dtype=np.float64)
    l0 = l0 / np.linalg.norm(l0)
    s = float(am.size_to_sin(size))
    if s < am.S_MIN:
        return np.repeat(l0[None, :], count, axis=0)
    right, up = am.frame_for(l0)
    local = am.cap_directions(s, count)
    world = local[:, :1] * right + local[:, 1:2] * up + local[:, 2:3] * l0
    return world / np.linalg.norm(world, axis=1, keepdims=True)


# -- summaries -----------------------------------------------------------------------------------------------------

def p50(values) -> float:
    return float(statistics.median(values)) if values else float("nan")


def p95(values) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    return float(ordered[min(len(ordered) - 1, int(math.ceil(0.95 * len(ordered))) - 1)])


def verdict(ok: bool) -> str:
    return "GO" if ok else "NO-GO"


def bubble_ms(frame_key_ms: float, frame_cam_ms: float, depth_pass_ms: float) -> float:
    """AD-040 §14.6 finding 6 / R-4: the GPU time the jittered key adds to a frame beyond its own depth pass - the
    idle bubble if the timer counts one (near 0 = no bubble)."""
    return frame_key_ms - frame_cam_ms - depth_pass_ms
