"""The performer-side gap view (AD-053 §5.7): per frame and region, how much of the tracked face the rebuilt face does
not explain - in units of that region's own neutral noise, so the colours calibrate themselves per take.

`e_i = ‖x_i − (n_i + Σ w_k d_ki)‖` per point (jaw-removed frame `x`); per region (the 21 canonical regions, a point
counted in the region most of its triangles carry) the rms of `e`, divided by the region's rms of the neutral noise
(`profile.noise`, floored at `NOISE_FLOOR_CM` so a one-frame neutral range does not divide by zero). Bins
`PROVISIONAL`: < 2× green, 2-4× yellow, > 4× red. Derived, never saved.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np

from ..face_retarget import canonical
from ..face_retarget import regions as rgn

GREEN, YELLOW, RED = 0, 1, 2
BIN_LABELS = ("erklärt", "teilweise", "fehlt")
YELLOW_AT, RED_AT = 2.0, 4.0
NOISE_FLOOR_CM = 0.02  # PROVISIONAL: about a fifth of MediaPipe's measured landmark noise
REGIONS = rgn.NAMES

#: German region names for the panel and the strip's tooltip (R/L = the performer's own right / left)
REGION_LABELS = {
    "forehead": "Stirn", "brow_R": "Braue rechts", "brow_L": "Braue links", "lid_upper_R": "Oberlid rechts",
    "lid_upper_L": "Oberlid links", "lid_lower_R": "Unterlid rechts", "lid_lower_L": "Unterlid links",
    "eye_surround_R": "Auge rechts", "eye_surround_L": "Auge links", "nose": "Nase", "nostril_R": "Nasenflügel rechts",
    "nostril_L": "Nasenflügel links", "cheek_R": "Wange rechts", "cheek_L": "Wange links", "lip_upper": "Oberlippe",
    "lip_lower": "Unterlippe", "mouth_corner_R": "Mundwinkel rechts", "mouth_corner_L": "Mundwinkel links",
    "chin": "Kinn", "jaw_R": "Kiefer rechts", "jaw_L": "Kiefer links",
}


@lru_cache(maxsize=1)
def point_regions() -> np.ndarray:
    """(468,) the region code of each canonical point. Read-only."""
    _C, T = canonical.load()
    codes = rgn.vertex_labels(T, rgn.load_table(), len(_C))
    codes.flags.writeable = False
    return codes


@lru_cache(maxsize=1)
def _onehot() -> np.ndarray:
    codes = point_regions()
    M = np.zeros((len(codes), len(REGIONS)))
    M[np.arange(len(codes)), codes] = 1.0
    return M


def region_noise(noise: np.ndarray) -> np.ndarray:
    """(21,) rms of the per-point neutral noise per region, floored."""
    M = _onehot()
    counts = np.maximum(M.sum(0), 1.0)
    rms = np.sqrt((np.asarray(noise, dtype=np.float64) ** 2) @ M / counts)
    return np.maximum(rms, NOISE_FLOOR_CM)


def region_gaps(residuals: np.ndarray, rebuilt: np.ndarray, noise: np.ndarray) -> np.ndarray:
    """(…, 21) the gap per region in noise units; `residuals`, `rebuilt` (…, 468, 3)."""
    d = np.asarray(residuals, dtype=np.float64) - np.asarray(rebuilt, dtype=np.float64)
    e2 = (d * d).sum(-1)  # (…, 468)
    M = _onehot()
    counts = np.maximum(M.sum(0), 1.0)
    return np.sqrt(e2 @ M / counts) / region_noise(noise)


def bins(gaps: np.ndarray) -> np.ndarray:
    g = np.asarray(gaps)
    return np.where(g < YELLOW_AT, GREEN, np.where(g < RED_AT, YELLOW, RED)).astype(np.int8)


def point_bins(gaps_one_frame: np.ndarray) -> np.ndarray:
    """(468,) the bin of each point's region in one frame (the colours on the rebuilt face)."""
    return bins(np.asarray(gaps_one_frame))[point_regions()]


def worst(gaps: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(…,) the worst region's code and its gap (the strip „Lücke“)."""
    g = np.asarray(gaps)
    code = g.argmax(-1)
    return code, np.take_along_axis(g, code[..., None], -1)[..., 0]
