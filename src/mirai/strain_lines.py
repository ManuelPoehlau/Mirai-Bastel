"""Functional face lines (deformation diagnostics, slice 1 of docs/research/ANATOMICAL_FACE_ANIMATION_2026-12-30.md, §17
there): named traces over a face whose **length** is compared with the neutral form - the performer's and the
character's, each on its own surface. Pure; names, paths and limits `PROVISIONAL`.

**A line per surface.** `Line` only says what a line is (name, side, the landmarks it runs over on the MediaPipe
face). Where it lies on a surface is a `Trace`: for every point three vertices and their weights. The performer's
trace is the landmarks themselves; a character's comes from its Face Mapping (`traces_from_fit`: every landmark's
fitted place pinned to the nearest point of the outer skin). The two share no topology and no index, so another source
of traces (hand-placed, another creature) fits in without a change here.

**What is compared** is geometry: the change of length of a line against its own neutral, never the absolute length and
never a "muscle force". Equal numbers do not mean equal muscles.

**A line that does not fit is said to be so** (`Trace.problem`): a landmark that ended up far from the skin, lip points
on the other lip, a line without length, a vertex that no longer exists. It has no values and is never compared.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Mapping, Optional, Sequence

import numpy as np

RIGHT, LEFT, MIDDLE = "R", "L", "M"  # the face's own sides
SIDE_LABEL = {RIGHT: "rechts", LEFT: "links", MIDDLE: ""}


@dataclass(frozen=True)
class Line:
    key: str
    name: str  # what the artist reads (German)
    side: str
    landmarks: tuple[int, ...]
    lip: Optional[str] = None  # "lip_upper" / "lip_lower": the lip its points must lie on

    @property
    def label(self) -> str:
        side = SIDE_LABEL[self.side]
        return f"{self.name} {side}" if side else self.name


def _pair(key: str, name: str, right: tuple, left: tuple) -> tuple[Line, Line]:
    return Line(f"{key}_R", name, RIGHT, right), Line(f"{key}_L", name, LEFT, left)


#: The first set. Each path runs along edges of the canonical MediaPipe mesh (a test holds that).
LINES: tuple[Line, ...] = (
    Line("mouth_upper", "Mundring oben", MIDDLE, (61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291), "lip_upper"),
    Line("mouth_lower", "Mundring unten", MIDDLE, (61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291), "lip_lower"),
    *_pair("mouth_jaw", "Mundwinkel-Kiefer", (61, 43, 202, 210, 169, 150), (291, 273, 422, 430, 394, 379)),
    *_pair("cheek_jaw", "Wange-Kiefer", (116, 123, 147, 215, 172), (345, 352, 376, 435, 397)),
    *_pair("smile", "Lächeln (Wange)", (61, 185, 186, 216, 207, 187, 123, 116),
           (291, 409, 410, 436, 427, 411, 352, 345)),
    *_pair("sneer", "Nasenfalte", (193, 245, 128, 47, 126, 129, 98, 165, 39),
           (417, 465, 357, 277, 355, 358, 327, 391, 269)),
    Line("frown", "Brauen zusammen", MIDDLE, (55, 8, 285)),
    *_pair("forehead", "Stirn", (105, 104, 103), (334, 333, 332)),
    Line("chin", "Kinn", MIDDLE, (17, 18, 200, 199, 175, 152)),
)
BY_KEY = {line.key: line for line in LINES}
#: the line a fresh session shows first: the one the jaw problem was found on
DEFAULT_LINE = "mouth_jaw_R"

#: a landmark's distance from the skin, in eye radii, up to which its place is trusted
MAX_PIN_DISTANCE = 0.40
#: the share of a lip line's points (its corners aside) that may read as lying on the other lip
MAX_WRONG_LIP = 1.0 / 3.0

TEXT_FAR = "liegt nicht auf der Haut (Zuordnung prüfen)"
TEXT_LIP = "liegt auf der falschen Lippe (Zuordnung prüfen)"
TEXT_GONE = "Mesh geändert (Gesicht neu zuordnen)"
TEXT_FLAT = "hat in der Ruheform keine Länge"


@dataclass(frozen=True)
class Trace:
    """One line on one surface: `vertices` (k, 3) the vertices (ids or rows) and `weights` (k, 3) of its k points;
    `problem` why it must not be compared (None = it may)."""

    line: Line
    vertices: np.ndarray
    weights: np.ndarray
    problem: Optional[str] = None


def performer_traces() -> tuple[Trace, ...]:
    """The lines on the performer's 468 landmarks: every point is a landmark itself."""
    out = []
    for line in LINES:
        lm = np.asarray(line.landmarks, dtype=np.int64)
        out.append(Trace(line, np.stack([lm, lm, lm], 1), np.tile((1.0, 0.0, 0.0), (len(lm), 1))))
    return tuple(out)


def traces_from_fit(fitted: np.ndarray, points: np.ndarray, tris: np.ndarray, vertex_ids: Sequence, unit: float,
                    contours: Optional[Mapping] = None) -> tuple[Trace, ...]:
    """The lines on a character: `fitted` (468, 3) every landmark's place in its neutral form (Face Mapping's fit),
    `points` / `tris` its outer skin, `vertex_ids` the id of each row, `unit` the eye radius (the distance scale),
    `contours` the mapping's lip contours for the lip check."""
    from .face_retarget import geometry, groups

    wanted = sorted({lm for line in LINES for lm in line.landmarks})
    row = {lm: i for i, lm in enumerate(wanted)}
    tri, bary, place, dist = geometry.closest_on_triangles(np.asarray(fitted)[wanted], points, tris)
    ids = np.asarray([int(v) for v in vertex_ids], dtype=np.int64)
    out = []
    for line in LINES:
        rows = [row[lm] for lm in line.landmarks]
        problem = TEXT_FAR if float(dist[rows].max()) > MAX_PIN_DISTANCE * unit else None
        if problem is None and line.lip is not None and contours is not None:
            inner = [groups.target_group(place[r], contours) for r in rows[1:-1]]
            wrong = sum(g is not None and g.startswith("lip_") and g != line.lip for g in inner)
            if wrong > MAX_WRONG_LIP * len(inner):
                problem = TEXT_LIP
        out.append(Trace(line, ids[tris[tri[rows]]], bary[rows], problem))
    return tuple(out)


class Sampler:
    """The points and lengths of a set of traces on one surface, in one gather (called once per shown frame)."""

    def __init__(self, traces: Sequence[Trace], neutral) -> None:
        """`neutral(vertices)` -> (n, 3) positions of the neutral form for an array of vertices (None = one of them
        does not exist any more: that line has a problem)."""
        checked = []
        for t in traces:
            if t.problem is None and neutral(np.unique(t.vertices)) is None:
                t = replace(t, problem=TEXT_GONE)
            checked.append(t)
        good = [t for t in checked if t.problem != TEXT_GONE]
        self.vertices = np.unique(np.concatenate([t.vertices.reshape(-1) for t in good])) if good \
            else np.zeros(0, dtype=np.int64)
        slot = {int(v): i for i, v in enumerate(self.vertices)}
        idx, weights, self.spans = [], [], []
        at = 0
        for t in checked:
            if t.problem == TEXT_GONE:
                self.spans.append((at, at))
                continue
            idx.append(np.array([[slot[int(v)] for v in p] for p in t.vertices]))
            weights.append(t.weights)
            self.spans.append((at, at + len(t.vertices)))
            at += len(t.vertices)
        self._idx = np.concatenate(idx) if idx else np.zeros((0, 3), dtype=np.int64)
        self._w = (np.concatenate(weights) if weights else np.zeros((0, 3)))[:, :, None]
        #: the segments (point i to i + 1 inside a line) and the line each belongs to
        first = [i for a, b in self.spans for i in range(a, b - 1)]
        self.first = np.asarray(first, dtype=np.int64)
        self.owner = np.asarray([k for k, (a, b) in enumerate(self.spans) for _ in range(a, b - 1)], dtype=np.int64)
        P = self.points(neutral(self.vertices)) if len(self.vertices) else np.zeros((0, 3))
        self.neutral_segments = self._segments(P)
        self.neutral_lengths = np.bincount(self.owner, self.neutral_segments, len(checked)).astype(np.float64)
        self.traces = tuple(replace(t, problem=TEXT_FLAT) if t.problem is None and not self.neutral_lengths[k] > 1e-9
                            else t for k, t in enumerate(checked))
        self.valid = np.array([t.problem is None for t in self.traces])

    def points(self, positions: np.ndarray) -> np.ndarray:
        """(k, 3) the traces' points; `positions` (len(vertices), 3) of `vertices` in their order."""
        return (np.asarray(positions, dtype=np.float64)[self._idx] * self._w).sum(1)

    def _segments(self, points: np.ndarray) -> np.ndarray:
        d = points[self.first + 1] - points[self.first]
        return np.sqrt((d * d).sum(1))

    def measure(self, points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(per line, per segment) change of length against the neutral form, 0.2 = 20 % longer; NaN = not to be
        compared (a line with a problem, a segment without neutral length)."""
        seg = self._segments(points)
        whole = np.bincount(self.owner, seg, len(self.traces)).astype(np.float64)
        with np.errstate(divide="ignore", invalid="ignore"):
            lines = np.where(self.valid, whole / self.neutral_lengths - 1.0, np.nan)
            segments = np.where(self.valid[self.owner] & (self.neutral_segments > 1e-9),
                                seg / self.neutral_segments - 1.0, np.nan)
        return lines, segments
