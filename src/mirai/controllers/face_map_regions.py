"""The Face Mapping room's region parts (AD-052 §4–§6; E-8…E-10): the display of the regions / their effect on the
head (`RegionHeat`, the Weight Room's shading sink), the region brush's footprint (`RegionFootprint`) and the two
ways an artist correction follows a topology edit (`inherit_overrides` through the edit's change journal,
`reattach_overrides` by rest centroid for an id that is dead at load). Texts, colours and sizes `PROVISIONAL`.

The proposal is derived (`face_retarget.regions.label_target` on the last full build's correspondence); only the
corrections are intent (`face_mapping.RegionIntent`). Nothing here writes a mesh, a layer or `Mesh.face_regions`.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Optional

import numpy as np

from .. import face_mapping as fm
from ..face_retarget import regions as rg
from ..soft_selection.shading import weight_colors

#: display choices (session state, never in the profile)
DISPLAY_REGIONS, DISPLAY_EFFECT, DISPLAY_OFF = "regions", "effect", "off"
DISPLAY_LABELS = {DISPLAY_REGIONS: "Regionen", DISPLAY_EFFECT: "Wirkung", DISPLAY_OFF: "Aus"}
#: the effect heatmap's top (AD-052 §6 item 4: grey 0, blue -> red 0 -> 1.5)
EFFECT_MAX = fm.GAIN_MAX
_NONE_RGBA = (*fm.REGION_RGB[fm.REGION_NONE], 1.0)


def region_rgba() -> np.ndarray:
    """(len(NAMES) + 1, 4) float32: the colour per code, the last row for ``none`` (code -1)."""
    rows = [(*fm.REGION_RGB[n], 1.0) for n in rg.NAMES] + [_NONE_RGBA]
    return np.asarray(rows, dtype=np.float32)


def effect_rgba(f: np.ndarray) -> np.ndarray:
    return weight_colors(np.clip(np.asarray(f, dtype=np.float64) / EFFECT_MAX, 0.0, 1.0))


class RegionHeat:
    """The heatmap the shading sink draws (`GLSoftShadingOverlay.set_heat`, the Weight Room's contract): rows are the
    corners of the head's render triangles (each face flat in „Regionen“, the per-vertex field in „Wirkung“).
    `set_colors` replaces the colours (the sink re-uploads them); the positions follow the shown cage."""

    def __init__(self) -> None:
        self.ids: list = []
        self.tris = np.zeros((0, 3), dtype=np.uint32)
        self.tri_face = np.zeros(0, dtype=np.int64)  # face index (TargetArrays order) of each render triangle
        self.corner_row = np.zeros(0, dtype=np.int64)  # target vertex row of each heat row
        self.colors = np.zeros((0, 4), dtype=np.float32)
        self.topology_revision = 0
        self.position_revision = 0
        self._rest: Optional[np.ndarray] = None
        self._color_rows: Optional[list] = None
        self._pending = False

    def build(self, mesh, target) -> None:
        """Rows and triangles from `mesh` (the head, rest) in `target`'s face order."""
        from core.ids import FaceId, VertexId
        from viewport.derived import triangulate_mesh_face

        row_of = target.row_of()
        corners, faces = [], []
        for i, fid in enumerate(target.fids):
            for tri in triangulate_mesh_face(mesh, FaceId(fid)):
                corners.extend(row_of[int(v)] for v in tri)
                faces.append(i)
        self.corner_row = np.asarray(corners, dtype=np.int64)
        self.ids = [VertexId(target.vids[r]) for r in corners]
        self.tris = np.arange(len(corners), dtype=np.uint32).reshape(-1, 3)
        self.tri_face = np.asarray(faces, dtype=np.int64)
        self._rest = np.asarray(target.V[self.corner_row], dtype=np.float32)
        self.colors = np.tile(np.asarray(_NONE_RGBA, dtype=np.float32), (len(corners), 1))
        self.topology_revision += 1
        self._color_rows = None
        self._pending = True

    def set_colors(self, face_codes: Optional[np.ndarray], field: Optional[np.ndarray], display: str) -> None:
        if not len(self.corner_row):
            return
        if display == DISPLAY_EFFECT and field is not None:
            colors = effect_rgba(field[self.corner_row])
        elif face_codes is not None:
            colors = region_rgba()[np.repeat(face_codes[self.tri_face], 3)]
        else:
            colors = np.tile(np.asarray(_NONE_RGBA, dtype=np.float32), (len(self.corner_row), 1))
        if colors.shape == self.colors.shape and np.array_equal(colors, self.colors):
            return
        self.colors = np.ascontiguousarray(colors, dtype=np.float32)
        self._color_rows = None
        self._pending = True

    # -- the sink's contract (`WeightHeat`'s) --------------------------------------------------------------------

    def pending(self) -> bool:
        return self._pending

    def refresh(self) -> bool:
        changed, self._pending = self._pending, False
        return changed

    def take_color_rows(self):
        rows, self._color_rows = self._color_rows, []
        return rows

    def positions(self, cage=None) -> np.ndarray:
        if cage is not None and hasattr(cage, "table_slots"):
            try:
                return np.asarray(cage.position_array()[cage.table_slots(self.ids)], dtype=np.float32)
            except KeyError:
                pass
        return self._rest if self._rest is not None else np.zeros((0, 3), dtype=np.float32)


# -- the brush footprint (E-10) --------------------------------------------------------------------------------------


class RegionFootprint:
    """Faces under a dab: the faces whose centroid lies within the radius of the dab's point and that are connected
    to the hit face through faces that do too (the Weight Room's sphere footprint with „nur zusammenhängend“, on faces
    instead of vertices). Built once per stroke on the shown surface `P` (target rows)."""

    def __init__(self, target, P: np.ndarray) -> None:
        faces, rows = rg.face_vertex_pairs(target.T, target.tri_face)
        n_faces = len(target.faces)
        acc = np.zeros((n_faces, 3))
        np.add.at(acc, faces, P[rows])
        self.centroids = acc / np.bincount(faces, minlength=n_faces)[:, None]
        by_vertex = defaultdict(list)
        for f, r in zip(faces.tolist(), rows.tolist()):
            by_vertex[r].append(f)
        self.neighbours = [set() for _ in range(n_faces)]
        for fs in by_vertex.values():
            for f in fs:
                self.neighbours[f].update(fs)

    def faces(self, point, radius: float, seed: Optional[int] = None) -> set:
        """The faces under a dab at `point`; `seed` the face the connection starts from (None: the face whose centroid
        is nearest the point)."""
        d2 = ((self.centroids - np.asarray(point, dtype=np.float64)) ** 2).sum(1)
        inside = set(np.flatnonzero(d2 < radius * radius).tolist())
        if seed is None:
            seed = int(np.argmin(d2))
        if seed not in inside:
            inside.add(seed)
        reached, stack = {seed}, [seed]
        while stack:
            f = stack.pop()
            for g in self.neighbours[f]:
                if g in inside and g not in reached:
                    reached.add(g)
                    stack.append(g)
        return reached


# -- following topology edits (AD-052 §4 "Topology") ------------------------------------------------------------------


def inherit_overrides(regions: fm.RegionIntent, mesh, change, centroid_of) -> Optional[fm.RegionIntent]:
    """After a topology edit (inside its active recording `change`): a face the edit created whose candidate parents
    (`mirai.regions.candidate_parents`, the journal alone) all carry the same correction takes it too, as `hidden.inherit`
    does for hidden faces. The parents' entries stay (a dead id is harmless and an Undo brings it back). None = nothing
    changes. `centroid_of(face)` -> the new face's rest centroid."""
    from ..regions import candidate_parents

    overrides = regions.override_of()
    if not overrides:
        return None
    parents = candidate_parents(mesh, change)
    assigned = {}
    for child, ps in parents.items():
        names = {overrides.get(int(p)) for p in ps}
        if len(names) == 1 and None not in names and int(child) not in overrides:
            assigned[int(child)] = (names.pop(), centroid_of(child))
    return regions.with_overrides(assigned) if assigned else None


def reattach_overrides(regions: fm.RegionIntent, live: dict, centroids: np.ndarray, fids: tuple
                       ) -> tuple[fm.RegionIntent, int]:
    """Corrections whose FaceId is dead now (`live`: FaceId -> face index) move to the live face nearest their rest
    centroid, unless that face has its own correction (then the dead one is dropped). Returns (value, moved count)."""
    dead = [o for o in regions.overrides if o.face not in live]
    if not dead or not len(fids):
        return regions, 0
    taken = {o.face for o in regions.overrides if o.face in live}
    assigned, moved = {}, 0
    for o in dead:
        i = int(np.argmin(((centroids - np.asarray(o.rest_centroid)) ** 2).sum(1)))
        face = int(fids[i])
        if face in taken or face in assigned:
            continue
        assigned[face] = (o.region, tuple(float(x) for x in centroids[i]))
        moved += 1
    out = regions.without_overrides(faces={o.face for o in dead}).with_overrides(assigned)
    return out, moved
