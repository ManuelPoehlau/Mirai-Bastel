"""The target as arrays (AD-051 §9.1 "snapshot in"): what the room copies out of the scene before a build, and the two
array helpers the spike's reader used - the triangulation (quads along the shorter diagonal, larger polygons
ear-clipped) and a UV sphere for the eyeball occluders. Nothing here reads a `Mesh` or a `Scene`: the room
(`controllers.face_map_room.snapshot`) fills `TargetArrays` from them on the main thread.

`triangulate` / `_ear_clip` / `sphere` promoted unchanged from `experiments/face_retargeting_spike/mirai_io.py` (the
spike's triangles are the oracle's; the app's render triangulation may split a quad the other way).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class TargetArrays:
    """The head at rest, object space, rows in VertexId order (`Mesh.all_vertex_ids()`): `vids` the VertexId of each
    row (ints), `V` (n, 3) positions, `faces` the polygons as row tuples, `T` / `tri_face` their triangles, `eyes`
    ((name, centre (3,), radius), ...) in the head's object space, `jaw_open_deg` the jaw control's captured open angle
    (None = no jaw control), `fids` the FaceIds of `faces`."""

    vids: tuple
    V: np.ndarray
    faces: tuple
    T: np.ndarray
    tri_face: np.ndarray
    eyes: tuple
    jaw_open_deg: float | None
    #: the FaceId (int) of each polygon in `faces` (empty when the caller had none: the spike's reader)
    fids: tuple = ()

    @property
    def face_areas(self) -> np.ndarray:
        """Per face the summed area of its triangles."""
        a = 0.5 * np.linalg.norm(np.cross(self.V[self.T[:, 1]] - self.V[self.T[:, 0]],
                                          self.V[self.T[:, 2]] - self.V[self.T[:, 0]]), axis=1)
        return np.bincount(self.tri_face, weights=a, minlength=len(self.faces))

    @property
    def eye_radius(self) -> float:
        return float(np.mean([e[2] for e in self.eyes]))

    def row_of(self) -> dict:
        return {int(v): i for i, v in enumerate(self.vids)}


def target_arrays(vids, V, faces, eyes, jaw_open_deg, fids=()) -> TargetArrays:
    V = np.array(V, dtype=np.float64).reshape(-1, 3)
    faces = tuple(tuple(int(i) for i in f) for f in faces)
    T, owner = triangulate(V, list(faces))
    eyes = tuple((str(n), np.array(c, dtype=np.float64), float(r)) for n, c, r in eyes)
    for a in (V, T, owner):
        a.flags.writeable = False
    return TargetArrays(tuple(int(v) for v in vids), V, faces, T, owner, eyes,
                        None if jaw_open_deg is None else float(jaw_open_deg), tuple(int(f) for f in fids))


def eye_sphere(local_points, scale: float, rotation, translation, pivot, to_head_object,
               head_scale: float = 1.0) -> tuple[np.ndarray, float]:
    """(centre, radius) of an eye object (a unit sphere scaled by its placement, AD-033) in the head's object space:
    the radius from the mesh's own extent (median distance of its points from its origin), the centre its object-space
    origin carried to world and through `to_head_object` (world (k, 3) -> head object space) - the spike's
    `mirai_io.eye_spheres` rule."""
    P = np.asarray(local_points, dtype=np.float64).reshape(-1, 3)
    r_local = float(np.median(np.linalg.norm(P, axis=1)))
    piv = np.asarray(pivot, dtype=np.float64)
    centre_w = float(scale) * (np.asarray(rotation, dtype=np.float64) @ (-piv)) + piv + np.asarray(translation, float)
    return to_head_object(centre_w[None])[0], r_local * float(scale) / float(head_scale)


# -- triangulation -----------------------------------------------------------------------------------------------------


def triangulate(V: np.ndarray, faces: list) -> tuple[np.ndarray, np.ndarray]:
    tris, owner = [], []
    for fi, f in enumerate(faces):
        k = len(f)
        if k == 3:
            tris.append(f)
            owner.append(fi)
        elif k == 4:
            a, b, c, d = f
            if np.sum((V[a] - V[c]) ** 2) <= np.sum((V[b] - V[d]) ** 2):
                tris += [(a, b, c), (a, c, d)]
            else:
                tris += [(a, b, d), (b, c, d)]
            owner += [fi, fi]
        else:
            for t in _ear_clip(V, f):
                tris.append(t)
                owner.append(fi)
    return np.asarray(tris, dtype=np.int64), np.asarray(owner, dtype=np.int64)


def _ear_clip(V: np.ndarray, f) -> list:
    P = V[list(f)]
    c = P.mean(0)
    # Newell normal -> 2-D frame
    nrm = np.zeros(3)
    for i in range(len(f)):
        a, b = P[i] - c, P[(i + 1) % len(f)] - c
        nrm += np.cross(a, b)
    nrm /= np.linalg.norm(nrm) + 1e-30
    u = np.cross(nrm, [1.0, 0, 0] if abs(nrm[0]) < 0.9 else [0, 1.0, 0])
    u /= np.linalg.norm(u)
    w = np.cross(nrm, u)
    Q = np.stack([(P - c) @ u, (P - c) @ w], 1)
    idx = list(range(len(f)))
    out = []
    guard = 0
    while len(idx) > 3 and guard < 10000:
        guard += 1
        clipped = False
        for k in range(len(idx)):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            a, b, cc = Q[i0], Q[i1], Q[i2]
            cross = (b[0] - a[0]) * (cc[1] - a[1]) - (b[1] - a[1]) * (cc[0] - a[0])
            if cross <= 1e-14:
                continue
            inside = False
            for j in idx:
                if j in (i0, i1, i2):
                    continue
                p = Q[j]
                d1 = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
                d2 = (cc[0] - b[0]) * (p[1] - b[1]) - (cc[1] - b[1]) * (p[0] - b[0])
                d3 = (a[0] - cc[0]) * (p[1] - cc[1]) - (a[1] - cc[1]) * (p[0] - cc[0])
                if d1 >= 0 and d2 >= 0 and d3 >= 0:
                    inside = True
                    break
            if inside:
                continue
            out.append((f[i0], f[i1], f[i2]))
            idx.pop(k)
            clipped = True
            break
        if not clipped:  # degenerate polygon: fan the rest
            break
    for k in range(1, len(idx) - 1):
        out.append((f[idx[0]], f[idx[k]], f[idx[k + 1]]))
    return out


def sphere(centre, radius, nu=24, nv=14) -> tuple[np.ndarray, np.ndarray]:
    """A UV sphere (for occlusion tests and pictures of the eyeballs)."""
    u = np.linspace(0, 2 * np.pi, nu, endpoint=False)
    v = np.linspace(0, np.pi, nv)
    P = np.array([[np.sin(b) * np.cos(a), np.cos(b), np.sin(b) * np.sin(a)] for b in v for a in u])
    T = []
    for i in range(nv - 1):
        for j in range(nu):
            a, b = i * nu + j, i * nu + (j + 1) % nu
            c, d = a + nu, b + nu
            T += [(a, c, b), (b, c, d)]
    return np.asarray(centre) + radius * P, np.asarray(T, dtype=np.int64)
