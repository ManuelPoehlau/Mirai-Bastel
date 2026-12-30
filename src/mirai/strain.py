"""Stretch and compression of the shown surface against a reference form (deformation diagnostics, slice 1 of
docs/research/ANATOMICAL_FACE_ANIMATION_2026-12-30.md, §17 there; Manu approved 2026-12-30). Pure measuring plus the
heat the shading sink draws; nothing here writes a mesh, a weight, a pose or a scene value. Names, colours and
constants `PROVISIONAL`.

**Measure.** Per render triangle the deformation gradient from the reference to the shown form, in the triangle's own
plane; its two principal stretches (the singular values) are the length ratios along the two directions in which the
triangle is stretched most and least. `value = ratio - 1`: +0.30 = 30 % longer, -0.30 = 30 % shorter. A rotation or a
translation leaves both at 0, whatever the camera shows; a uniform scale does not (it is a real change of length).
Each vertex takes the mean of its triangles, weighted by the triangles' reference area.

Why not the mean of the edge strains: a crease beside a stretched mouth corner is longer in one direction and shorter
across it, and a mean over the edges cancels the two (measured on Head_09: over a hundred vertices really deformed by
more than 30 % looked neutral). Both principal values are therefore kept, and the colour shows the **stronger** one.

**No value.** A triangle without a usable reference (no area, a needle, a missing or non-finite reference point) or
with a non-finite current corner carries no weight; a vertex without any usable triangle has no value (NaN) and its
own dark colour, never the neutral one. A triangle turned inside out is not recognised: lengths do not know a side.

It is a geometric measure of the drawn surface. It says nothing about muscles, forces or tissue.
"""

from __future__ import annotations

import time
from typing import Optional

import numpy as np

from viewport.derived import triangulate_mesh_face

from .weight_heatmap import WeightHeat

#: the change of length at which the colour is full (0.30 = 30 %); the artist's range (`PROVISIONAL`)
DEFAULT_RANGE = 0.30
MIN_RANGE, MAX_RANGE = 0.05, 1.00
#: a reference triangle with less than this share of the median area has no usable shape
MIN_AREA_SHARE = 1e-6
#: ... nor one whose height is less than this share of its longest edge (a needle: tiny moves read as huge strain)
MIN_HEIGHT_SHARE = 1e-3

#: colour stops from full compression (-range) over neutral to full stretch (+range), sRGB
STOPS = np.array([-1.0, -0.5, 0.0, 0.5, 1.0])
STOP_RGB = np.array([(0x15, 0x53, 0xC8), (0x7F, 0xA8, 0xEA), (0xD9, 0xD6, 0xCF), (0xF5, 0xAB, 0x55),
                     (0xD9, 0x48, 0x0F)]) / 255.0
NO_VALUE_RGB = (0.13, 0.13, 0.15)
#: over the shaded surface: one opacity for every value, so a colour never mixes with the skin's own by its strength
ALPHA = 0.80


def colors(values: np.ndarray, range_: float = DEFAULT_RANGE) -> np.ndarray:
    """(n, 4) float32: blue = shorter, light grey = unchanged, orange = longer, linear up to ±`range_` and full beyond;
    NaN (no value) dark."""
    v = np.asarray(values, dtype=np.float64)
    known = np.isfinite(v)
    t = np.clip(np.where(known, v, 0.0) / float(range_), -1.0, 1.0)
    out = np.empty((len(v), 4), dtype=np.float32)
    for c in range(3):
        out[:, c] = np.interp(t, STOPS, STOP_RGB[:, c])
    out[~known, :3] = NO_VALUE_RGB
    out[:, 3] = ALPHA
    return out


def color(value: Optional[float], range_: float = DEFAULT_RANGE) -> tuple[float, float, float]:
    """One value's RGB (the panel, the graph and the lines use the surface's scale)."""
    r, g, b, _ = colors(np.array([np.nan if value is None else value]), range_)[0]
    return float(r), float(g), float(b)


def stronger(high: np.ndarray, low: np.ndarray) -> np.ndarray:
    """The value with the larger magnitude of the two principal ones (a tie counts as stretch)."""
    return np.where(high >= -low, high, low)


class Reference:
    """A reference form measured once (module docstring): `points` (n, 3) and the triangles as rows (m, 3)."""

    def __init__(self, points: np.ndarray, tris: np.ndarray) -> None:
        V = np.asarray(points, dtype=np.float64)
        T = np.asarray(tris, dtype=np.int64).reshape(-1, 3)
        self.count = len(V)
        p0, a, b = V[T[:, 0]], V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]
        with np.errstate(divide="ignore", invalid="ignore"):
            la = np.sqrt((a * a).sum(1))
            x = (a * b).sum(1) / la
            h = np.sqrt(np.maximum((b * b).sum(1) - x * x, 0.0))
            area = 0.5 * la * h
            longest = np.sqrt(np.maximum(np.maximum(la * la, (b * b).sum(1)), ((b - a) ** 2).sum(1)))
            finite = np.isfinite(area) & np.isfinite(p0).all(1)
            some = area[finite & (area > 0.0)]
            floor = MIN_AREA_SHARE * float(np.median(some)) if len(some) else 0.0
            ok = finite & (area > floor) & (2.0 * area > MIN_HEIGHT_SHARE * longest * longest)
        #: which of the given triangles are measured
        self.usable = ok
        T, la, x, h, area = T[ok], la[ok], x[ok], h[ok], area[ok]
        self._i0, self._i1, self._i2 = T[:, 0].copy(), T[:, 1].copy(), T[:, 2].copy()
        self._ila, self._ih = 1.0 / la, 1.0 / h
        self._k = x / (la * h)
        self._corner = T.ravel(order="F")
        self._area3 = np.tile(area, 3)
        #: the reference area each vertex stands for (a third of its triangles); 0 = no value there
        self.area = np.bincount(self._corner, self._area3, self.count) / 3.0
        with np.errstate(divide="ignore", invalid="ignore"):
            self._share = np.where(self.area[self._corner] > 0.0, self._area3 / (3.0 * self.area[self._corner]), 0.0)
        self._none = self.area <= 0.0

    def measure(self, points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(high, low) per vertex: the larger and the smaller principal change of length; NaN = no value."""
        P = np.asarray(points, dtype=np.float64).T
        if not np.isfinite(P).all():
            P = np.where(np.isfinite(P), P, np.nan)  # an infinite corner: no value, no warning
        p0 = P.take(self._i0, 1)
        a = P.take(self._i1, 1) - p0
        b = P.take(self._i2, 1) - p0
        f1 = a * self._ila
        f2 = b * self._ih - a * self._k
        c11 = np.einsum("ij,ij->j", f1, f1)
        c22 = np.einsum("ij,ij->j", f2, f2)
        c12 = np.einsum("ij,ij->j", f1, f2)
        mid, half = 0.5 * (c11 + c22), 0.5 * (c11 - c22)
        root = np.sqrt(half * half + c12 * c12)
        high = np.sqrt(mid + root) - 1.0
        low = np.sqrt(np.maximum(mid - root, 0.0)) - 1.0
        share, none = self._share, self._none
        bad = ~np.isfinite(high + low)
        if bad.any():  # a broken current corner: its triangles drop out, their vertices keep the other triangles
            weight = np.where(np.tile(bad, 3), 0.0, self._area3)
            total = np.bincount(self._corner, weight, self.count)
            none = total <= 0.0
            share = weight / np.where(none, 1.0, total)[self._corner]
            high, low = np.where(bad, 0.0, high), np.where(bad, 0.0, low)
        out_high = np.bincount(self._corner, np.tile(high, 3) * share, self.count).astype(np.float64)
        out_low = np.bincount(self._corner, np.tile(low, 3) * share, self.count).astype(np.float64)
        if none.any():
            out_high[none] = out_low[none] = np.nan
        return out_high, out_low


class Summary:
    """The surface in numbers, by area so a densely modelled spot does not count more: the shares stretched /
    compressed beyond the range, and the values 1 % of the surface exceeds (a single extreme corner says little)."""

    def __init__(self, high: np.ndarray, low: np.ndarray, area: np.ndarray, range_: float) -> None:
        ok = np.isfinite(high) & (area > 0.0)
        high, low, area = high[ok], low[ok], area[ok]
        total = float(area.sum())
        self.measured = total > 0.0
        self.stretched = float(area[high > range_].sum()) / total if self.measured else 0.0
        self.compressed = float(area[low < -range_].sum()) / total if self.measured else 0.0
        self.top_stretch = _quantile(high, area, 0.99) if self.measured else 0.0
        self.top_compression = _quantile(low, area, 0.01) if self.measured else 0.0


def _quantile(values: np.ndarray, weight: np.ndarray, q: float) -> float:
    order = np.argsort(values)
    cum = np.cumsum(weight[order])
    return float(values[order][min(int(np.searchsorted(cum, q * cum[-1])), len(order) - 1)])


class StrainHeat(WeightHeat):
    """The strain as the shading sink's heat (`GLSoftShadingOverlay.set_heat`, `WeightHeat`'s contract: rows = the
    mesh's vertices, the shown faces' render triangles). `positions(cage)` measures the form the sink is about to
    draw, so colour and surface always belong together and an idle frame costs nothing.

    The reference is the mesh's own form (the default), another mesh with the same IDs (`reference_mesh`: the base under an
    open morph target) or a captured form (`capture`). A vertex a captured form does not know has no value."""

    def __init__(self) -> None:
        super().__init__()
        self.range = DEFAULT_RANGE
        self.reference_mesh = None
        self.captured: Optional[dict] = None  # vertex id -> (x, y, z)
        self.high = np.zeros(0)
        self.low = np.zeros(0)
        self._all_tris = self.tris
        self._all_faces = self.tri_face
        self._reference: Optional[Reference] = None
        self._last: Optional[np.ndarray] = None  # the form last measured
        self._stale = False  # range or reference changed: colours follow at the next refresh
        #: bumped with every measurement or colour change (the panel's numbers are cached on it)
        self.revision = 0
        #: diagnostics (tests, probe)
        self.measures = 0
        self.last_ms = 0.0  # the last measurement with its colours (the panel shows it: the reference PC decides)
        self.reference_builds = 0
        self._summary: tuple = (None, None)

    # -- the target ------------------------------------------------------------------------------------------------

    def show(self, mesh, hidden_faces=frozenset(), reference_mesh=None) -> None:
        """The mesh shown, its hidden faces (not drawn, still measured) and the mesh that carries the undeformed form
        (None = `mesh` itself). Cheap when nothing changed (called once per frame)."""
        if reference_mesh is mesh:
            reference_mesh = None
        if frozenset(hidden_faces) != self.hidden:
            self._stale = True  # the sink asks `pending`, which looks at the mesh only
        super().show(mesh, None, None, hidden_faces)  # (another mesh closes the old one, its reference with it)
        if reference_mesh is not self.reference_mesh:
            self.reference_mesh = reference_mesh
            self._drop_reference()

    def close(self) -> None:
        super().close()
        self._reference = self._last = self.reference_mesh = None

    def set_range(self, value: float) -> bool:
        value = min(max(float(value), MIN_RANGE), MAX_RANGE)
        if value == self.range:
            return False
        self.range = value
        self._stale = True
        return True

    def capture(self, points: Optional[dict]) -> None:
        """Compare with `points` (vertex id -> position) from now on; None = the undeformed form again."""
        self.captured = points
        self._drop_reference()

    def _drop_reference(self) -> None:
        self._reference = None
        self._stale = True

    # -- the sink's contract ---------------------------------------------------------------------------------------

    def pending(self) -> bool:
        if self._stale:
            return True
        if self._watch is None:
            return False
        change = self._watch.peek()
        return bool(change.vertices or change.edges or change.faces)

    def refresh(self) -> bool:
        if self._watch is None:
            return False
        stale, self._stale = self._stale, False
        change = self._watch.take()
        if change.edges or change.faces or any(
                (v in self.index) != self.mesh.is_valid_vertex(v) for v in change.vertices):
            self._rebuild()
            return True
        if change.vertices:
            self._rest = None
            self.position_revision += 1
            if self.captured is None and self.reference_mesh is None:
                self._reference = None
        if stale and self._last is not None:
            self._measure(self._last)
        return stale or bool(change.vertices)

    def positions(self, cage=None) -> np.ndarray:
        P = super().positions(cage)
        self._measure(P)
        return P

    # -- the numbers -----------------------------------------------------------------------------------------------

    def values(self) -> np.ndarray:
        return stronger(self.high, self.low)

    def summary(self) -> Summary:
        """Over the shown faces' vertices; cached until the next measurement."""
        if self._summary[0] != self.revision:
            area = np.zeros(len(self.ids)) if self._reference is None else self._reference.area.copy()
            if len(self.tris) != len(self._all_tris):
                shown = np.zeros(len(area), dtype=bool)
                shown[self.tris.reshape(-1)] = True
                area[~shown] = 0.0
            self._summary = (self.revision, Summary(self.high, self.low, area, self.range))
        return self._summary[1]

    def at(self, vertices) -> Optional[tuple[float, float]]:
        """(high, low), the mean over `vertices` (a vertex, an edge's ends, a face's corners); None = no value."""
        rows = [self.index[v] for v in vertices if v in self.index]
        if not rows or len(self.high) != len(self.ids):
            return None
        high, low = self.high[rows], self.low[rows]
        ok = np.isfinite(high)
        return (float(high[ok].mean()), float(low[ok].mean())) if ok.any() else None

    # -- internals -------------------------------------------------------------------------------------------------

    def _rebuild(self) -> None:
        mesh = self.mesh
        self.ids = list(mesh.all_vertex_ids())
        self.index = index = {v: i for i, v in enumerate(self.ids)}
        self._rest = self._last = self._reference = None
        rows, faces = [], []
        for f in mesh.all_face_ids():
            for tri in triangulate_mesh_face(mesh, f):
                rows.extend(index[v] for v in tri)
                faces.append(int(f))
        self._all_tris = np.array(rows, dtype=np.uint32).reshape(-1, 3)
        self._all_faces = np.array(faces, dtype=np.int64)
        self._triangles()
        self.high = self.low = np.full(len(self.ids), np.nan)
        self.colors = colors(self.high, self.range)
        self._color_rows = None
        self.topology_revision += 1

    def _triangles(self) -> None:
        if not self.hidden:
            self.tris, self.tri_face = self._all_tris, self._all_faces
            return
        keep = ~np.isin(self._all_faces, [int(f) for f in self.hidden])
        self.tris, self.tri_face = self._all_tris[keep], self._all_faces[keep]
        self.revision += 1  # the numbers cover the shown part

    def _all_shares(self) -> None:  # `WeightHeat` asks for it on another bone or layer: neither exists here
        pass

    def _reference_points(self) -> np.ndarray:
        if self.captured is not None:
            missing = (np.nan,) * 3
            return np.array([self.captured.get(v, missing) for v in self.ids], dtype=np.float64).reshape(-1, 3)
        mesh = self.reference_mesh if self.reference_mesh is not None else self.mesh
        missing = (np.nan,) * 3
        read, valid = mesh.vertex_position, mesh.is_valid_vertex
        return np.array([read(v) if valid(v) else missing for v in self.ids], dtype=np.float64).reshape(-1, 3)

    def _measure(self, P: np.ndarray) -> None:
        t0 = time.perf_counter()
        self._last = P
        if self._reference is None:
            self._reference = Reference(self._reference_points(), self._all_tris)
            self.reference_builds += 1
        self.high, self.low = self._reference.measure(P)
        self.colors = colors(self.values(), self.range)
        self._color_rows = None
        self.measures += 1
        self.revision += 1
        self.last_ms = 1000.0 * (time.perf_counter() - t0)
