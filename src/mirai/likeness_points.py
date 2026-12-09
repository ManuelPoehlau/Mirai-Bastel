"""Model points (AD-042 §21, M5b = audit roadmap L4): the 3D partner of a photo mark - pure, NumPy, no GL.

A model point is the feature a photo mark names (§20), on the model's surface: three vertex IDs of one triangle and their
barycentric weights (`face_hit`'s origin, the Knife's interior point) plus an object-local rest position. Its place is
Σ w·p over the positions of the **shown** surface (morph mix, pose: same IDs as the base), so it follows sculpting, Move,
the morph sliders and the pose without code of its own. Projected through the same camera as the photo, the gap to the
photo mark of the same name is the residual the window draws as an arrow (`LikenessRoom.model_items`).

Topology (AD-025: IDs are never reused): Split / Knife / Loop / Extrude keep the three vertices, so the point stays
defined (it may lift a little off the surface when the new vertices between them move later, audit §B.2 B). Delete /
Collapse / Weld can remove one; then `resnap` puts the point on the nearest surface point of the base mesh from its rest
position, which `LikenessRoom.model_points_step` refreshes every tick (the position just before the edit), and marks it
`tracked` („nachgeführt“) until Manu places or drags it again.

Code name `ModelPoint`, panel „Modellpunkt“: „Anker“ already is the stable-point flag of a name (§20.3). No Undo, saved
in `view.likeness` (Manu 2026-12-09, audit E2 = A „wie die Kameras“).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from core import VertexId
from viewport.derived import triangulate_mesh_face

#: Reference distances for the residual in % (`reference`): the photo's pupils, else its outer eye corners, else the gate.
REFERENCE_PAIRS: tuple[tuple[str, str, str], ...] = (
    ("Pupille L", "Pupille R", "Pupillenabstand"),
    ("Augenwinkel außen L", "Augenwinkel außen R", "Abstand äußere Augenwinkel"),
)
GATE_LABEL = "Bildhöhe"
ARROW_SCALES = (1, 5)  # „Übertreibung ×1 … ×5“ (audit §B.4), integers; `PROVISIONAL`
#: The tool's click target (AD-042 §21.6).
PHOTO, MODEL = "photo", "model"
TARGETS = (PHOTO, MODEL)

Vec3 = tuple[float, float, float]


@dataclass
class ModelPoint:
    """A named point on an object's surface. `corners` = ((a, wa), (b, wb), (c, wc)) as `face_hit` gives it (one corner
    for a degenerate triangle); `rest` = Σ w·p on the base mesh, object-local, refreshed every tick; `tracked` = it was
    re-snapped after a corner vertex went and waits for Manu's look."""

    object_id: object
    corners: tuple[tuple[VertexId, float], ...]
    rest: Vec3
    tracked: bool = False


def evaluate(point: ModelPoint, mesh) -> Vec3 | None:
    """Σ w·p over `mesh` (a `Mesh` or a `SurfacePositions`), object-local; None when a corner is not in it."""
    x = y = z = 0.0
    try:
        for vid, w in point.corners:
            p = mesh.vertex_position(vid)
            x += w * p[0]
            y += w * p[1]
            z += w * p[2]
    except KeyError:
        return None
    return x, y, z


def alive(point: ModelPoint, mesh) -> bool:
    return all(mesh.is_valid_vertex(vid) for vid, _w in point.corners)


# -- the nearest surface point -------------------------------------------------------------------------------------

def closest_on_triangles(q, a, b, c) -> tuple[np.ndarray, np.ndarray]:
    """The closest point to `q` on each triangle (a[i], b[i], c[i]) (arrays (m, 3)) and its barycentric weights (m, 3):
    Ericson's region test (Real-Time Collision Detection §5.1.5), vectorized. A degenerate triangle answers its
    nearest corner."""
    q = np.asarray(q, dtype=np.float64)
    ab, ac = b - a, c - a
    ap, bp, cp = q - a, q - b, q - c
    dot = lambda u, v: np.einsum("ij,ij->i", u, v)  # noqa: E731
    d1, d2 = dot(ab, ap), dot(ac, ap)
    d3, d4 = dot(ab, bp), dot(ac, bp)
    d5, d6 = dot(ab, cp), dot(ac, cp)
    va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
    with np.errstate(divide="ignore", invalid="ignore"):
        denom = va + vb + vc
        v_in, w_in = vb / denom, vc / denom
        v_ab = d1 / (d1 - d3)
        w_ac = d2 / (d2 - d6)
        w_bc = (d4 - d3) / ((d4 - d3) + (d5 - d6))
        m = len(a)
        bary = np.empty((m, 3))
        bary[:, 0], bary[:, 1], bary[:, 2] = 1.0 - v_in - w_in, v_in, w_in  # interior
    regions = (  # later rows win: the reverse of Ericson's early returns
        ((va <= 0) & (d4 - d3 >= 0) & (d5 - d6 >= 0), np.stack([0.0 * w_bc, 1.0 - w_bc, w_bc], axis=1)),
        ((vb <= 0) & (d2 >= 0) & (d6 <= 0), np.stack([1.0 - w_ac, 0.0 * w_ac, w_ac], axis=1)),
        ((d6 >= 0) & (d5 <= d6), np.tile([0.0, 0.0, 1.0], (m, 1))),
        ((vc <= 0) & (d1 >= 0) & (d3 <= 0), np.stack([1.0 - v_ab, v_ab, 0.0 * v_ab], axis=1)),
        ((d3 >= 0) & (d4 <= d3), np.tile([0.0, 1.0, 0.0], (m, 1))),
        ((d1 <= 0) & (d2 <= 0), np.tile([1.0, 0.0, 0.0], (m, 1))),
    )
    for mask, weights in regions:
        bary[mask] = weights[mask]
    bad = ~np.isfinite(bary).all(axis=1)
    if bad.any():  # degenerate: the nearest corner
        corners = np.stack([a[bad], b[bad], c[bad]], axis=1)
        nearest = np.argmin(np.linalg.norm(corners - q, axis=2), axis=1)
        bary[bad] = np.eye(3)[nearest]
    points = bary[:, :1] * a + bary[:, 1:2] * b + bary[:, 2:] * c
    return points, bary


class SurfaceIndex:
    """The base mesh's faces for nearest-point queries, built once per re-snap batch: every face's bounding sphere from
    a position array (one Python pass over the faces' vertex lists), then only the faces that can hold the nearest point
    are triangulated (`triangulate_mesh_face`, the picking / render triangulation) and tested exactly."""

    def __init__(self, mesh) -> None:
        self.mesh = mesh
        ids = list(mesh.all_vertex_ids())
        slot = {vid: i for i, vid in enumerate(ids)}
        self.positions = np.array([mesh.vertex_position(v) for v in ids], dtype=np.float64).reshape(-1, 3)
        groups: dict[int, tuple[list, list]] = {}
        for fid in mesh.all_face_ids():
            boundary = mesh.face_vertices(fid)
            faces, rows = groups.setdefault(len(boundary), ([], []))
            faces.append(fid)
            rows.append([slot[v] for v in boundary])
        self.faces: list = []
        centres, radii = [], []
        for faces, rows in groups.values():
            corners = self.positions[np.asarray(rows, dtype=np.intp)]  # (k, n, 3)
            lo, hi = corners.min(axis=1), corners.max(axis=1)
            centre = 0.5 * (lo + hi)
            centres.append(centre)
            radii.append(np.linalg.norm(corners - centre[:, None, :], axis=2).max(axis=1))
            self.faces.extend(faces)
        self.centres = np.concatenate(centres) if centres else np.zeros((0, 3))
        self.radii = np.concatenate(radii) if radii else np.zeros(0)

    def closest(self, q) -> tuple[Vec3, tuple[tuple[VertexId, float], ...]] | None:
        """(position, corners) of the surface point nearest to `q`, None for a mesh without faces."""
        if not len(self.faces):
            return None
        q = np.asarray(q, dtype=np.float64)
        d = np.linalg.norm(self.centres - q, axis=1)
        bound = float(np.min(d + self.radii))  # every point of that face is within it
        candidates = np.nonzero(d - self.radii <= bound)[0]
        tris = []
        for i in candidates:
            tris.extend(triangulate_mesh_face(self.mesh, self.faces[i]))
        if not tris:
            return None
        pos = self.mesh.vertex_position
        a = np.array([pos(t[0]) for t in tris], dtype=np.float64)
        b = np.array([pos(t[1]) for t in tris], dtype=np.float64)
        c = np.array([pos(t[2]) for t in tris], dtype=np.float64)
        points, bary = closest_on_triangles(q, a, b, c)
        best = int(np.argmin(np.linalg.norm(points - q, axis=1)))
        corners = tuple((tris[best][k], float(bary[best, k])) for k in range(3))
        return tuple(float(x) for x in points[best]), corners


def resnap(point: ModelPoint, index: SurfaceIndex) -> ModelPoint | None:
    """`point` moved to the surface point nearest to its rest position, `tracked`; None for a mesh without faces."""
    hit = index.closest(point.rest)
    if hit is None:
        return None
    position, corners = hit
    return ModelPoint(point.object_id, corners, position, tracked=True)


# -- residuals -------------------------------------------------------------------------------------------------------

def reference(photo_px: dict[str, tuple[float, float]], gate_h_px: float) -> tuple[float, str]:
    """(pixels, label) the residual's % refers to: the pupils' distance on this photo, else the outer eye corners',
    else the gate height (audit §D L4: „in % des Foto-Augenabstands, sonst der Gate-Höhe“)."""
    for left, right, label in REFERENCE_PAIRS:
        if left in photo_px and right in photo_px:
            dist = math.dist(photo_px[left], photo_px[right])
            if dist > 1.0:
                return dist, label
    return max(1.0, float(gate_h_px)), GATE_LABEL


def residual_percent(model_px, photo_px, ref_px: float) -> float:
    return 100.0 * math.dist(model_px, photo_px) / ref_px


def arrow_end(model_px, photo_px, scale: float) -> tuple[float, float]:
    """Where the arrow from the model point ends: P + k·(M − P)."""
    return model_px[0] + scale * (photo_px[0] - model_px[0]), model_px[1] + scale * (photo_px[1] - model_px[1])


# -- what the window draws -------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class PointDraw:
    """One model point for the window (`src/main.py`): pixels (origin bottom-left), its label ("" = none), its look
    (`likeness_marks.PLAIN` / `HOVER` / `HELD`) and whether it is `tracked`."""

    x: float
    y: float
    label: str
    state: str = "plain"
    tracked: bool = False


@dataclass(frozen=True)
class ArrowDraw:
    """One residual arrow (window pixels): from the model point (x0, y0) towards the photo mark, ending at (x1, y1)
    (`arrow_end`, the exaggeration applied)."""

    x0: float
    y0: float
    x1: float
    y1: float
