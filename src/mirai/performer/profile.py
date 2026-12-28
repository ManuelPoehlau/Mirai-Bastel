"""The performer profile `mirai-performer/1` (AD-053 §5.2, §6.1): the performer set measured once from a range-of-motion
(ROM) take - never sculpted - and its file, which lives outside the scene in the git-ignored ``performers/`` folder.

`Draft` is what the artist chooses in the performer room (neutral range, one frame per expression, left/right split);
`build` turns a draft and the ROM take into a `PerformerProfile`:

1. neutral = the mean of the aligned frames of the neutral range (`prep.calibrate`), `noise` = their per-point rms
   after jaw removal;
2. per expression: the picked frame aligned, jaw removed, minus the neutral, times the expression's soft region mask
   (so a smile cannot leak into the brows, Lewis 2014 §7.1; a lower-face expression also fades out above the lower lids
   and a brow expression below them, because the canonical cheek region reaches the temples and the nose region the
   upper lip);
3. a left/right pair performed once ("split", the default) is cut by a smooth weight across the midline (`SPLIT_WIDTH_CM`);
   unsplit, each side has its own frame and still only its side's weight.

The **content hash** covers `neutral`, `shapes` and `masks` only (DEVCHAT-001 SO-4.5): `meta` holds dates, so a plain
re-save is the same profile. Unknown `meta` keys are kept on rewrite (the facemap sidecar's rule).
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import zipfile
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..face_retarget import canonical
from ..face_retarget import regions as rgn
from . import prep
from .solver import carry_basis
from .vocabulary import INDEX, MOVEMENTS, NAMES, VOCABULARY_ID, BY_KEY, side_of

SCHEMA = "mirai-performer/1"
#: how the shapes are cut from the picks; 2 (2026-12-27): both lips in one mask, the pick's lid margins filled from
#: the skin around them; 3 (2026-12-27): the pick averaged over the frames its pose holds; 4 (2026-12-27): each pick's
#: „Mitbewegung“ outside its mask (`carry_of`); 5 (2026-12-27): head aligned without the forehead points
#: (`prep.ANCHORS`). A file of an older build still loads (same schema) but its shapes are
#: the old cut: the room rebuilds them when the profile's ROM take is adopted.
BUILD = 5
HOLD_FRAMES = 3  # PROVISIONAL: a pick averages up to 3 neighbours each side while the pose holds (AD-053 §6.1)
SCHEMA_FAMILY = "mirai-performer/"
EXTENSION = ".performer.npz"
#: AD-053 §5.2 (`PROVISIONAL`): the profiles' folder at the repository root, git-ignored (Manu's rule)
PERFORMER_DIR = Path(__file__).resolve().parents[3] / "performers"
SPLIT_WIDTH_CM = 1.0  # PROVISIONAL (AD-053 §6.1 step 3)
MASK_SOFT_STEPS = 3  # PROVISIONAL: the mask ramps out over three edge rings, the region itself stays 1
CUT_RAMP_CM = 1.0  # PROVISIONAL: the fade at the lower lids' height (see `mask`)
_UPPER = {"brow", "forehead", "lid_upper", "eye_surround"}
_BROWS = {"brow", "forehead"}
_LOWER = {"lip_upper", "lip_lower", "mouth_corner", "chin"}
_LIPS = {"lip_upper", "lip_lower"}
_LOWER_LIDS = (145, 374)
SUGGESTED, ARTIST = "suggested", "artist"
FACE = prep.FACE


class ProfileError(ValueError):
    """A profile file Mirai does not accept, or a draft that cannot be built; the message is the status line."""


# -- the draft (the room's editable state, room-local history) ------------------------------------------------------------


@dataclass(frozen=True)
class Draft:
    neutral: tuple[int, int] | None = None  # source frame numbers (inclusive) of the ROM take
    picks: tuple[tuple[str, int, str], ...] = ()  # (name, source frame, origin) sorted by name
    unsplit: tuple[str, ...] = ()  # movement keys of pairs performed one side at a time

    def pick(self, name: str) -> tuple[int, str] | None:
        for n, f, o in self.picks:
            if n == name:
                return f, o
        return None

    def split(self, key: str) -> bool:
        return key not in self.unsplit

    def with_pick(self, key: str, frame: int | None, origin: str = ARTIST, side: str | None = None) -> "Draft":
        """Pick `frame` for movement `key` (both names of a split pair; one name with `side` "L" / "R" when unsplit);
        None removes the pick."""
        m = BY_KEY[key]
        if m.paired and not self.split(key):
            names = (m.names[0],) if side == "L" else (m.names[1],) if side == "R" else m.names
        else:
            names = m.names
        picks = {n: (f, o) for n, f, o in self.picks}
        for n in names:
            if frame is None:
                picks.pop(n, None)
            else:
                picks[n] = (int(frame), origin)
        return Draft(self.neutral, tuple(sorted((n, f, o) for n, (f, o) in picks.items())), self.unsplit)

    def with_split(self, key: str, on: bool) -> "Draft":
        m = BY_KEY[key]
        if not m.paired or self.split(key) == bool(on):
            return self
        unsplit = set(self.unsplit)
        picks = {n: (f, o) for n, f, o in self.picks}
        if on:
            unsplit.discard(key)
            left = picks.get(m.names[0]) or picks.get(m.names[1])  # one frame for both: the left one first
            for n in m.names:
                if left is None:
                    picks.pop(n, None)
                else:
                    picks[n] = left
        else:
            unsplit.add(key)
        return Draft(self.neutral, tuple(sorted((n, f, o) for n, (f, o) in picks.items())), tuple(sorted(unsplit)))

    def with_neutral(self, lo: int, hi: int) -> "Draft":
        a, b = int(lo), int(hi)
        return Draft((min(a, b), max(a, b)), self.picks, self.unsplit)


def draft_from_lists(neutral, picks, unsplit) -> Draft:
    """A draft as a scene file keeps it (JSON lists). `ValueError` / `TypeError` on a broken one; a name or movement
    this vocabulary lacks is skipped."""
    rng = None
    if neutral is not None:
        lo, hi = neutral
        rng = (min(int(lo), int(hi)), max(int(lo), int(hi)))
    known = [(str(n), int(f), ARTIST if o == ARTIST else SUGGESTED) for n, f, o in picks or () if n in NAMES]
    return Draft(rng, tuple(sorted(known)), tuple(sorted(str(k) for k in unsplit or () if k in BY_KEY)))


# -- masks ------------------------------------------------------------------------------------------------------------------


@lru_cache(maxsize=1)
def _vertex_families() -> tuple[np.ndarray, list, list]:
    _C, T = canonical.load()
    labels = rgn.load_table()
    fam = [rgn.family(n) for n in rgn.NAMES]
    adj = [set() for _ in range(FACE)]
    for a, b, c in T:
        adj[a] |= {b, c}
        adj[b] |= {a, c}
        adj[c] |= {a, b}
    return labels, [np.array(sorted(s), dtype=np.int64) for s in adj], fam


def side_weight(x: np.ndarray, side: str, width: float = SPLIT_WIDTH_CM) -> np.ndarray:
    """The smooth left/right cut across the midline x = 0 (subject's left = +x); the two sides sum to 1."""
    s = np.clip((np.asarray(x, dtype=np.float64) + 0.5 * width) / width, 0.0, 1.0)
    left = s * s * (3.0 - 2.0 * s)
    return left if side == "L" else 1.0 - left


@lru_cache(maxsize=None)
def mask(name: str) -> np.ndarray:
    """(468,) the soft region mask of expression `name`: 1 on the vertices of its region families, ramping to 0 over
    `MASK_SOFT_STEPS` edge rings outside them, times the side weight for a paired name. Read-only."""
    labels, adj, fam = _vertex_families()
    C, T = canonical.load()
    families = set(BY_KEY[_movement_key(name)].families)
    if families & _LIPS:
        # the two lips are one unit: a mask over one lip only cuts the other lip's motion out of the pick and opens a
        # mouth that was closed (the sneer covered the upper lip 1.00, the lower 0.04: Manu's Praxistest 2026-12-27)
        families |= _LIPS
    tri_in = np.array([fam[int(c)] in families for c in labels])
    m = np.zeros(FACE)
    m[np.unique(T[tri_in].ravel())] = 1.0
    for _ in range(MASK_SOFT_STEPS):
        mean = np.array([m[a].mean() if len(a) else 0.0 for a in adj])
        m = np.maximum(m, mean)
    # the canonical cheek region reaches the temples and the nose region the upper lip: an expression of the lower
    # face fades out above the lower lids, one of the brows below them (one spanning both, the sneer, is left alone)
    y0 = float(C[list(_LOWER_LIDS), 1].mean())
    if not families & _UPPER:
        s = np.clip((y0 + CUT_RAMP_CM - C[:, 1]) / CUT_RAMP_CM, 0.0, 1.0)
        m = m * (s * s * (3.0 - 2.0 * s))
    elif families & _BROWS and not families & _LOWER:
        s = np.clip((C[:, 1] - (y0 - CUT_RAMP_CM)) / CUT_RAMP_CM, 0.0, 1.0)
        m = m * (s * s * (3.0 - 2.0 * s))
    side = side_of(name)
    if side is not None:
        m = m * side_weight(C[:, 0], side)
    m.flags.writeable = False
    return m


def movement_mask(key: str) -> np.ndarray:
    """(468,) the mask of a whole movement, both sides of a pair together (their side weights sum to 1)."""
    return sum(mask(n) for n in BY_KEY[key].names)


def carry_of(held: np.ndarray, whole: np.ndarray, neutral: np.ndarray) -> np.ndarray:
    """(468, 3) the „Mitbewegung“ of a pick outside its movement's mask `whole`: the whole-face motion (`carry_basis`:
    shift, turn, scale, depth tilt) that best fits the pick there, kept outside the mask only. MediaPipe moves the parts
    of the face an expression does not touch as if the head moved - Manu 2026-12-27: „wenn die untere Lippe runter
    gezogen wird, erkennt Mediapipe das teilweise auch als leichtes Heruntersenken des Kopf, dadurch ergeben sich dann
    perspektivische Ungenauigkeiten, zB im Stirn Brauenbereich“. That part repeats in every frame of the expression,
    so the expression brings it along; a mask alone cut it away and left forehead and brows red, or read them as a
    brow expression. Only whole-face motions are kept, so a real brow move during a mouth pick is not."""
    out = 1.0 - np.clip(whole, 0.0, 1.0)
    w = out.copy()
    w[prep.lid_margin_points()] = 0.0
    B = carry_basis(neutral).reshape(-1, FACE * 3)
    sw = np.repeat(w, 3)
    theta = np.linalg.solve((B * sw) @ B.T + 1e-9 * np.eye(len(B)), (B * sw) @ np.asarray(held).reshape(-1))
    return (theta @ B).reshape(FACE, 3) * out[:, None]


@lru_cache(maxsize=1)
def _margin_stencil() -> tuple[np.ndarray, list]:
    _labels, adj, _fam = _vertex_families()
    margin = prep.lid_margin_points()
    return margin, [adj[int(i)] for i in margin]


def fill_lid_margins(d: np.ndarray, steps: int = 30) -> np.ndarray:
    """(468, 3) the displacement `d` with the lid margins replaced by the smooth fill from the skin around them. The
    solve gives the margins no weight (lids have their own path), so whatever a pick frame's lids did - a blink - would
    otherwise ride along in the shape and blink in every rebuilt frame that uses it."""
    out = np.array(d, dtype=np.float64)
    margin, nbrs = _margin_stencil()
    out[margin] = 0.0
    for _ in range(steps):
        out[margin] = np.array([out[n].mean(0) for n in nbrs])
    return out


def _movement_key(name: str) -> str:
    from .vocabulary import MOVEMENT_OF

    return MOVEMENT_OF[name].key


# -- the profile ------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class PerformerProfile:
    meta: dict
    neutral: np.ndarray  # (468, 3) float32
    shapes: np.ndarray  # (33, 468, 3) float32, relative to neutral, jaw removed, masked; zeros = not picked
    masks: np.ndarray  # (33, 468) float32
    noise: np.ndarray  # (468,) float32
    path: Path | None = field(default=None, compare=False)
    #: (33, 468, 3) float32 or None (older build): each pick's „Mitbewegung“ outside its mask (`carry_of`)
    carry: np.ndarray | None = field(default=None, compare=False)

    def solve_shapes(self, carry: bool = True) -> np.ndarray:
        """The shapes the solve fits with: the masked shapes, with their „Mitbewegung“ when `carry`."""
        if not carry or self.carry is None:
            return self.shapes
        return (self.shapes + self.carry).astype(np.float32)

    @property
    def depth_k(self) -> float:
        return float(self.meta.get("calibration", {}).get("depth_k", 1.0))

    @property
    def outdated(self) -> bool:
        """Built by an older cut (`BUILD`): the picks are still right, the shapes need rebuilding from the ROM take."""
        return int(self.meta.get("build", 1)) < BUILD

    @property
    def display_name(self) -> str:
        return str(self.meta.get("display_name") or "")

    def picked(self) -> tuple[str, ...]:
        exprs = self.meta.get("expressions", {})
        return tuple(n for n in NAMES if isinstance(exprs.get(n), dict) and exprs[n].get("frame") is not None)

    def draft(self) -> Draft:
        """The draft this profile was built from (its ROM picks)."""
        exprs = self.meta.get("expressions", {})
        picks = []
        unsplit = set()
        for n in NAMES:
            e = exprs.get(n)
            if not isinstance(e, dict):
                continue
            if e.get("frame") is not None:
                picks.append((n, int(e["frame"]), str(e.get("origin") or ARTIST)))
            if e.get("split") is False:
                unsplit.add(_movement_key(n))
        rng = self.meta.get("neutral_range")
        neutral = (int(rng[0]), int(rng[1])) if isinstance(rng, (list, tuple)) and len(rng) == 2 else None
        return Draft(neutral, tuple(sorted(picks)), tuple(sorted(unsplit)))

    @property
    def content_sha256(self) -> str:
        return content_sha256(self.neutral, self.shapes, self.masks)


def content_sha256(neutral, shapes, masks) -> str:
    h = hashlib.sha256()
    for a in (neutral, shapes, masks):
        h.update(np.ascontiguousarray(a, dtype="<f4").tobytes())
    return h.hexdigest()


def file_sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _today() -> str:
    return _dt.date.today().isoformat()


def _rows_for(asset, lo: int, hi: int) -> np.ndarray:
    frames = np.asarray(asset.frame)
    return np.nonzero(np.asarray(asset.face, dtype=bool) & (frames >= lo) & (frames <= hi))[0]


def row_of(asset, frame_no: int) -> int | None:
    rows = np.nonzero(np.asarray(asset.frame) == int(frame_no))[0]
    if not len(rows) or not asset.face[int(rows[0])]:
        return None
    return int(rows[0])


def _held(asset, pts, r: int, k: float, N: np.ndarray, noise: np.ndarray) -> tuple[np.ndarray, int]:
    """((468, 3), n): the pick's displacement from the neutral, the mean of the pick frame and its neighbours (up to
    `HOLD_FRAMES` each side, stopping at the first one whose pose differs beyond the noise in any region), and how
    many frames went in. One frame alone bakes that frame's tracking noise into the shape, and a rebuilt face sums a
    dozen shapes: on a synthetic take with 0.3 mm noise per coordinate the sum gave 1.2 mm rms everywhere (2026-12-27)."""
    from . import gap

    def disp(i: int) -> np.ndarray:
        return prep.frame(pts[i], asset.matrix[i], asset.resolution, k, N).residual - N

    centre = disp(r)
    # two independent noisy frames differ by √2 × the noise; a held pose stays within 2.5 × that in every region
    limit = 2.5 * np.sqrt(2.0) * gap.region_noise(noise)
    acc, n = centre.copy(), 1
    for step in (-1, 1):
        for off in range(1, HOLD_FRAMES + 1):
            i = r + step * off
            if i < 0 or i >= asset.frames or not asset.face[i]:
                break
            d = disp(i)
            if np.any(gap.region_errors(d, centre) > limit):
                break
            acc += d
            n += 1
    return acc / n, n


class BuildCache:
    """What `build` measured on one ROM take, kept between builds: the room rebuilds the profile on every pick, and a
    3-second neutral range plus seven frames per pick are a few hundred prepared frames (≈ 0.3-0.6 s in the container,
    2026-12-27). Valid for one take (`key`) and one neutral range."""

    def __init__(self) -> None:
        self.key = None
        self.calibration = None  # (k, neutral, noise)
        self.held: dict[int, tuple[np.ndarray, int]] = {}

    def use(self, key) -> None:
        if key != self.key:
            self.key, self.calibration, self.held = key, None, {}


def build(draft: Draft, asset, points: np.ndarray | None = None, rom_sha256: str = "", base_meta: dict | None = None,
          display_name: str = "", settings: dict | None = None, cache: BuildCache | None = None) -> PerformerProfile:
    """The profile of `draft` on the ROM take `asset` (`media.face_mesh.FaceMeshAsset`; `points` = its landmarks, e.g.
    filtered, default the asset's; `cache` only with the asset's own landmarks). Raises `ProfileError` /
    `prep.PrepError` with the reason."""
    prep.check_take(asset)
    if draft.neutral is None:
        raise ProfileError("Darsteller: erst den neutralen Bereich setzen („Neutral von / bis“)")
    pts = asset.points if points is None else points
    rows = _rows_for(asset, *draft.neutral)
    if not len(rows):
        raise ProfileError("Darsteller: im neutralen Bereich ist kein Bild mit Gesicht")
    if cache is None or points is not None:
        cache = BuildCache()
    cache.use((str(asset.path), int(asset.frames), rom_sha256, tuple(draft.neutral)))
    if cache.calibration is None:
        k, N = prep.calibrate(pts, asset.matrix, asset.resolution, rows)
        cache.calibration = (k, N, prep.noise(pts, asset.matrix, asset.resolution, k, N, rows))
    k, N, noise = cache.calibration
    shapes = np.zeros((len(NAMES), FACE, 3))
    carry = np.zeros((len(NAMES), FACE, 3))
    masks = np.zeros((len(NAMES), FACE))
    exprs: dict = {}
    for m in MOVEMENTS:
        for name in m.names:
            i = INDEX[name]
            masks[i] = mask(name)
            entry = {"frame": None, "origin": None}
            if m.paired:
                entry["split"] = draft.split(m.key)
            p = draft.pick(name)
            if p is not None:
                frame_no, origin = p
                r = row_of(asset, frame_no)
                if r is None:
                    raise ProfileError(f"Darsteller: Bild {frame_no} ({m.label}) hat kein Gesicht")
                if r not in cache.held:
                    held, count = _held(asset, pts, r, k, N, noise)
                    cache.held[r] = (fill_lid_margins(held), count)
                held, count = cache.held[r]
                shapes[i] = held * masks[i][:, None]
                carry[i] = carry_of(held, movement_mask(m.key), N)
                side = side_of(name)
                if side is not None:  # the pair was picked together: each side brings its half
                    carry[i] *= side_weight(canonical.load()[0][:FACE, 0], side)[:, None]
                entry.update(frame=int(frame_no), origin=origin, frames_averaged=int(count))
            exprs[name] = entry
    meta = dict(base_meta or {})
    created = meta.get("created") or _today()
    meta.update(
        schema=SCHEMA, vocabulary=VOCABULARY_ID, build=BUILD, display_name=display_name or meta.get("display_name") or "",
        created=created, changed=_today(),
        rom_take={"file": asset.path.name, "sha256": rom_sha256 or meta.get("rom_take", {}).get("sha256", "")},
        neutral_range=[int(draft.neutral[0]), int(draft.neutral[1])],
        expressions=exprs,
        calibration={"depth_k": k, "vfov_deg": 63.0, "neutral_frames": int(len(rows))},
    )
    if settings is not None:
        meta["solve"] = dict(settings)
    return PerformerProfile(meta, N.astype(np.float32), shapes.astype(np.float32), masks.astype(np.float32),
                            noise.astype(np.float32), carry=carry.astype(np.float32))


# -- the file ---------------------------------------------------------------------------------------------------------------


def safe_file_name(display_name: str) -> str:
    """A file name Windows accepts, from the free display name (letters, digits, - and _; at most 60 characters)."""
    stem = re.sub(r"[^0-9A-Za-zÄÖÜäöüß_-]+", "_", display_name.strip()).strip("._")[:60]
    return (stem or "Darsteller") + EXTENSION


def save(profile: PerformerProfile, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    meta = dict(profile.meta)
    meta["content_sha256"] = profile.content_sha256
    tmp = path.with_name(path.name + ".tmp.npz")
    np.savez(tmp, meta_json=np.frombuffer(json.dumps(meta, indent=1, ensure_ascii=False).encode("utf-8"), np.uint8),
             neutral=np.asarray(profile.neutral, np.float32), shapes=np.asarray(profile.shapes, np.float32),
             masks=np.asarray(profile.masks, np.float32), noise=np.asarray(profile.noise, np.float32),
             **({} if profile.carry is None else {"carry": np.asarray(profile.carry, np.float32)}))
    os.replace(tmp, path)
    return path


def load(path) -> PerformerProfile:
    path = Path(path)
    name = path.name
    try:
        with np.load(path, allow_pickle=False) as z:
            arrays = {k: z[k] for k in z.files}
    except FileNotFoundError:
        raise ProfileError(f"Darsteller: ›{name}‹ nicht gefunden") from None
    except (OSError, ValueError, EOFError, zipfile.BadZipFile) as exc:
        raise ProfileError(f"Darsteller: ›{name}‹ lässt sich nicht lesen ({type(exc).__name__})") from None
    missing = [k for k in ("meta_json", "neutral", "shapes", "masks", "noise") if k not in arrays]
    if missing:
        raise ProfileError(f"Darsteller: ›{name}‹ ist kein Darsteller-Profil (es fehlt {', '.join(missing)})")
    try:
        meta = json.loads(bytes(np.asarray(arrays["meta_json"], dtype=np.uint8)).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError):
        raise ProfileError(f"Darsteller: ›{name}‹: Kopfdaten unlesbar") from None
    schema = str(meta.get("schema", "")) if isinstance(meta, dict) else ""
    if not schema.startswith(SCHEMA_FAMILY):
        raise ProfileError(f"Darsteller: ›{name}‹ ist kein Darsteller-Profil (Schema {schema or '?'})")
    if schema != SCHEMA:
        raise ProfileError(f"Darsteller: ›{name}‹ hat die Version {schema[len(SCHEMA_FAMILY):]}, Mirai kennt 1")
    if meta.get("vocabulary") != VOCABULARY_ID:
        raise ProfileError(f"Darsteller: ›{name}‹ nutzt das Vokabular {meta.get('vocabulary')!r}")
    neutral, shapes = np.asarray(arrays["neutral"]), np.asarray(arrays["shapes"])
    masks, noise = np.asarray(arrays["masks"]), np.asarray(arrays["noise"])
    if (neutral.shape != (FACE, 3) or shapes.shape != (len(NAMES), FACE, 3) or masks.shape != (len(NAMES), FACE)
            or noise.shape != (FACE,)):
        raise ProfileError(f"Darsteller: ›{name}‹: Daten beschädigt (Form)")
    if not all(np.all(np.isfinite(a)) for a in (neutral, shapes, masks, noise)):
        raise ProfileError(f"Darsteller: ›{name}‹: Daten beschädigt (ungültige Werte)")
    carry = arrays.get("carry")
    if carry is not None and (carry.shape != shapes.shape or not np.all(np.isfinite(carry))):
        raise ProfileError(f"Darsteller: ›{name}‹: Daten beschädigt (Mitbewegung)")
    meta.pop("content_sha256", None)  # derived; written again on save
    return PerformerProfile(meta, neutral.astype(np.float32), shapes.astype(np.float32), masks.astype(np.float32),
                            noise.astype(np.float32), path, None if carry is None else carry.astype(np.float32))


def list_profiles(folder: Path | None = None) -> list[Path]:
    folder = PERFORMER_DIR if folder is None else Path(folder)
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.name.endswith(EXTENSION) and p.is_file())
