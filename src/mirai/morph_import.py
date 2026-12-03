"""OBJ as a morph target (Manu 2026-12-03): the vertex positions of a sculpted OBJ become the offsets of a new target.

Pure arithmetic, no I/O (the file is parsed by `loaders.obj_loader`, `MorphController.import_target` calls both).

The file must be a deformed copy of the edit object's mesh: same vertex count, same order (what `obj_export` writes and
what a ZBrush / Blender round trip keeps), and - when the file has faces - the same faces. Its positions are read as
world space, like the export writes them (`object_space.to_world`), so an exported file imports with zero offsets.
Only vertices that moved by more than `EPSILON` get an offset: the OBJ text carries 9 significant digits, so a
vertex that did not move would otherwise land as noise in every point of the layer.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from core import Mesh, VertexId

Position = tuple[float, float, float]

#: Offsets shorter than this (scene units, 1 unit = 1 cm) are file rounding, not sculpting.
EPSILON = 1e-6


class MorphImportError(ValueError):
    """The file does not fit the mesh; the message is the status line."""


def _face_key(indices: Sequence[int]) -> tuple[int, ...]:
    return tuple(sorted(indices))


def check_topology(mesh: Mesh, vertices: Sequence[Position], faces: Sequence[Sequence[int]]) -> list[VertexId]:
    """The mesh's vertex ids in file order, or a `MorphImportError` saying how the file differs (vertex count, then
    faces; a file without faces is taken on the vertex count alone)."""
    ids = list(mesh.all_vertex_ids())
    if len(vertices) != len(ids):
        raise MorphImportError(
            f"the file has {len(vertices)} points, the mesh {len(ids)} - a target needs the same mesh (same point order)"
        )
    if faces:
        index = {v: i for i, v in enumerate(ids)}
        mine = sorted(_face_key([index[v] for v in mesh.face_vertices(f)]) for f in mesh.all_face_ids())
        if mine != sorted(_face_key(f) for f in faces):
            raise MorphImportError("the file has the points of this mesh but other faces - not the same mesh")
    return ids


def import_offsets(
    mesh: Mesh,
    vertices: Sequence[Position],
    faces: Sequence[Sequence[int]],
    to_object: Callable[[Position], Position] | None = None,
) -> dict[VertexId, Position]:
    """VertexId -> offset (file position in object space minus the rest position) for every vertex that moved by more
    than `EPSILON`; empty = the file equals the mesh. Raises `MorphImportError` when the file is not this mesh."""
    ids = check_topology(mesh, vertices, faces)
    out: dict[VertexId, Position] = {}
    for vid, p in zip(ids, vertices):
        q = p if to_object is None else to_object(p)
        b = mesh.vertex_position(vid)
        d = (q[0] - b[0], q[1] - b[1], q[2] - b[2])
        if d[0] * d[0] + d[1] * d[1] + d[2] * d[2] > EPSILON * EPSILON:
            out[vid] = d
    return out


def import_name(taken: set[str], stem: str) -> str:
    """The file's name as the target's name: trimmed to 64 characters, a free name (`name 2`, `name 3`, ...)."""
    base = " ".join(stem.replace("_", " ").split())[:56] or "Import"
    if base not in taken:
        return base
    n = 2
    while f"{base} {n}" in taken:
        n += 1
    return f"{base} {n}"
