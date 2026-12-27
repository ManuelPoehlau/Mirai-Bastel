"""The performer-side gap view (AD-053 §5.7): per frame and region, how much of the tracked face's motion the rebuilt
face does not explain.

Per region (the 21 canonical regions, a point counted in the region most of its triangles carry; the lid margins left
out - the solve gives them no weight, lids have their own path) with `x` the jaw-removed frame, `n` the neutral and
`r = n + Σ w_k d_k` the rebuilt face: the rms error `e = rms‖x − r‖`, the rms motion `m = rms‖x − n‖` and the rms
neutral noise `σ` (`profile.noise`, floored at `NOISE_FLOOR_CM`). The gap is the unexplained share

    gap = sqrt(max(e² − (c σ)², 0)) / max(m, MOTION_FLOOR_CM),   c = NOISE_MARGIN

so 0 = all of the region's motion explained, 1 = none of it (or as much wrong motion as the region really made); noise
alone reads 0, and a region that hardly moves is measured against `MOTION_FLOOR_CM`, so motion the rebuilt face adds
where the tracked one stayed still still shows. Bins `PROVISIONAL`: < 25 % green „erklärt“, 25-50 % yellow
„teilweise“, ≥ 50 % red „fehlt“. Derived, never saved.

Slice 1 first divided `e` by `σ` alone (bins 2× / 4× the neutral noise): on Manu's own take 95 % of the frames were red
although the motion looked well caught (Praxistest 2026-12-27) - a sitting-still noise of a few tenths of a millimetre
is no yardstick for a face in motion.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np

from ..face_retarget import canonical
from ..face_retarget import regions as rgn

GREEN, YELLOW, RED = 0, 1, 2
BIN_LABELS = ("erklärt", "teilweise", "fehlt")
YELLOW_AT, RED_AT = 0.25, 0.5
NOISE_FLOOR_CM = 0.02  # PROVISIONAL: about a fifth of MediaPipe's measured landmark noise
MOTION_FLOOR_CM = 0.1  # PROVISIONAL: below 1 mm of motion a region counts as still
#: PROVISIONAL: both faces are measured - the tracked frame and the picks the rebuilt one is summed from - and the head
#: alignment adds its own jitter, so an error up to twice the neutral noise is still noise (synthetic takes with 0.1-0.5
#: mm noise per coordinate, 2026-12-27)
NOISE_MARGIN = 2.0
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
    """(468, 21) region membership; the lid margins in none."""
    from .prep import lid_margin_points

    codes = point_regions()
    M = np.zeros((len(codes), len(REGIONS)))
    M[np.arange(len(codes)), codes] = 1.0
    M[lid_margin_points()] = 0.0
    M.flags.writeable = False
    return M


def _region_rms(sq: np.ndarray) -> np.ndarray:
    M = _onehot()
    return np.sqrt(sq @ M / np.maximum(M.sum(0), 1.0))


def region_noise(noise: np.ndarray) -> np.ndarray:
    """(21,) rms of the per-point neutral noise per region, floored."""
    return np.maximum(_region_rms(np.asarray(noise, dtype=np.float64) ** 2), NOISE_FLOOR_CM)


def region_errors(residuals: np.ndarray, rebuilt: np.ndarray) -> np.ndarray:
    """(…, 21) the rms distance tracked ↔ rebuilt per region, cm."""
    d = np.asarray(residuals, dtype=np.float64) - np.asarray(rebuilt, dtype=np.float64)
    return _region_rms((d * d).sum(-1))


def region_gaps(residuals: np.ndarray, rebuilt: np.ndarray, noise: np.ndarray, neutral: np.ndarray) -> np.ndarray:
    """(…, 21) the unexplained share per region (module docstring); `residuals`, `rebuilt` (…, 468, 3)."""
    X = np.asarray(residuals, dtype=np.float64)
    m = X - np.asarray(neutral, dtype=np.float64)
    motion = _region_rms((m * m).sum(-1))
    e = region_errors(X, rebuilt)
    s = NOISE_MARGIN * region_noise(noise)
    return np.sqrt(np.maximum(e * e - s * s, 0.0)) / np.maximum(motion, MOTION_FLOOR_CM)


def bins(gaps: np.ndarray) -> np.ndarray:
    g = np.asarray(gaps)
    return np.where(g < YELLOW_AT, GREEN, np.where(g < RED_AT, YELLOW, RED)).astype(np.int8)


def point_bins(gaps_one_frame: np.ndarray) -> np.ndarray:
    """(468,) the bin of each point's region in one frame (the colours on the rebuilt face)."""
    return bins(np.asarray(gaps_one_frame))[point_regions()]


#: the four lid regions: opening and closing the lids is the lid controls' job (AD-053 §6.3), not the performer set's,
#: so they are coloured but do not decide a frame's worst region (Manu's ROM without glasses, 2026-12-27: the right
#: upper lid was the most often red region, 35 % of the frames)
LID_REGIONS = tuple(REGIONS.index(n) for n in ("lid_upper_R", "lid_upper_L", "lid_lower_R", "lid_lower_L"))
COUNTED = np.array([i not in LID_REGIONS for i in range(len(REGIONS))])


def worst(gaps: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(…,) the worst counted region's code and its gap (the strip „Lücke“; the lids left out)."""
    g = np.where(COUNTED, np.asarray(gaps, dtype=np.float64), -np.inf)
    code = g.argmax(-1)
    return code, np.take_along_axis(np.asarray(gaps), code[..., None], -1)[..., 0]
