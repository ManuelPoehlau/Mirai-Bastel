"""Read-only bridge to Mirai scenes for the face-retargeting spike (and one writer for a *copy* of a scene).

The only module of the spike that imports from `src/`: the Core's serializer and query API, the jaw channel and the
skinning rule (to evaluate Gollum's own jaw exactly as the app does). It never touches a production scene file:
`write_scene_copy` refuses to overwrite a path inside `scenes/`.

Coordinates: everything here is the target object's **object space** (the mesh's rest positions, what a morph offset is
expressed in, AD-025 §4.2); `world()` applies the object's placement for pictures and eye spheres.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

SCENES = REPO / "scenes"


@dataclass
class TargetMesh:
    """One scene object as arrays: positions, polygons, triangles, its skin weights and placement."""

    name: str
    object_id: int
    vids: list  # VertexId per row
    V: np.ndarray  # (n, 3) object-space rest positions
    faces: list  # polygons as row-index tuples
    T: np.ndarray  # (m, 3) triangles (row indices)
    tri_face: np.ndarray  # (m,) polygon index of each triangle
    scale: float = 1.0
    rotation: np.ndarray = field(default_factory=lambda: np.eye(3))
    translation: np.ndarray = field(default_factory=lambda: np.zeros(3))
    pivot: np.ndarray = field(default_factory=lambda: np.zeros(3))
    skin: dict = field(default_factory=dict)  # row -> ((bone, w), ...)
    morphs: dict = field(default_factory=dict)  # name -> (n, 3) offsets (0 where absent)
    symmetry_plane: tuple | None = None

    def world(self, P: np.ndarray) -> np.ndarray:
        """Object space -> world (`T(p) = s·R·(p − pivot) + pivot + t`, AD-021 §4.3 as `skinning.object_transforms`)."""
        return self.scale * (P - self.pivot) @ self.rotation.T + self.pivot + self.translation

    def to_object(self, W: np.ndarray) -> np.ndarray:
        return (W - self.pivot - self.translation) @ self.rotation / self.scale + self.pivot


@dataclass
class SceneInfo:
    path: Path
    data: dict
    scene: object
    objects: list  # [(id, name, hidden, verts, faces, has_skin, n_targets, bone, is_eye)]


def load_scene(path) -> SceneInfo:
    from core.serialization import scene_from_dict

    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    scene = scene_from_dict(data)
    rows = []
    for oid, obj in scene.objects.items():
        m = obj.mesh
        kinds = [m.point_layer_info(lid).kind.name for lid in m.point_layer_ids()]
        rows.append((int(oid), obj.name, bool(getattr(obj, "hidden", False)), len(m.all_vertex_ids()),
                     len(m.all_face_ids()), "WEIGHTS" in kinds, kinds.count("VECTOR"),
                     None if obj.bone is None else int(obj.bone), getattr(obj, "eye", None) is not None))
    return SceneInfo(path, data, scene, rows)


def target_mesh(info: SceneInfo, object_id: int) -> TargetMesh:
    """Arrays of one object; polygons triangulated (quads along the shorter diagonal, larger ones ear-clipped)."""
    from core.mesh import LayerKind
    from core.ids import ObjectId

    obj = info.scene.objects[ObjectId(object_id)]
    mesh = obj.mesh
    vids = list(mesh.all_vertex_ids())
    index = {v: i for i, v in enumerate(vids)}
    V = np.array([mesh.vertex_position(v) for v in vids], dtype=np.float64)
    faces = [tuple(index[v] for v in mesh.face_vertices(f)) for f in mesh.all_face_ids()]
    T, owner = triangulate(V, faces)
    tm = TargetMesh(obj.name, object_id, vids, V, faces, T, owner, scale=float(obj.transform.scale),
                    rotation=np.array(obj.transform.rotation, dtype=np.float64),
                    translation=np.array(obj.transform.translation, dtype=np.float64),
                    pivot=np.array(obj.pivot, dtype=np.float64))
    for lid in mesh.point_layer_ids():
        info_l = mesh.point_layer_info(lid)
        if info_l.kind is LayerKind.WEIGHTS and not tm.skin:
            tm.skin = {index[v]: tuple(val) for v, val in mesh.layer_items(lid)}
        elif info_l.kind is LayerKind.VECTOR:
            D = np.zeros_like(V)
            for v, val in mesh.layer_items(lid):
                D[index[v]] = val
            tm.morphs[info_l.name] = D
    sd = mesh.symmetry_definition
    if sd is not None:
        tm.symmetry_plane = (np.array(sd.plane_point, dtype=float), np.array(sd.plane_normal, dtype=float))
    return tm


def eye_spheres(info: SceneInfo, target: TargetMesh) -> list:
    """[(name, centre, radius)] of every eye object, in the target's object space (the eyeball is a unit sphere scaled
    by the object's placement, AD-033; radius from the mesh's own extent)."""
    out = []
    for oid, obj in info.scene.objects.items():
        if getattr(obj, "eye", None) is None:
            continue
        m = obj.mesh
        P = np.array([m.vertex_position(v) for v in m.all_vertex_ids()])
        r_local = float(np.median(np.linalg.norm(P, axis=1)))
        piv = np.array(obj.pivot, dtype=float)  # the sphere's centre is its object-space origin
        centre_w = float(obj.transform.scale) * (np.array(obj.transform.rotation) @ (-piv)) + piv \
            + np.array(obj.transform.translation)
        c_obj = target.to_object(centre_w[None])[0]
        out.append((obj.name, c_obj, r_local * float(obj.transform.scale) / target.scale))
    return out


# -- the jaw through Mirai's own rule --------------------------------------------------------------------------------


def jaw_affines(info: SceneInfo, target: TargetMesh, fraction: float):
    """Per row the LBS map `p -> M·p + t` (object space) of the target with the first jaw control at `fraction`
    (0..1), exactly as the app evaluates it (`jaw_controls.jaw_channel` -> `skinning.flat_transforms` ->
    `skinning.point_affine`). Returns (M (n,3,3), t (n,3)); identity rows where the point has no posed key. None
    without a rig, a jaw control or a captured open pose."""
    from core.ids import ObjectId
    from mirai import jaw_controls, skinning

    rig = info.scene.rig
    if rig is None or not rig.jaw_controls:
        return None
    control = rig.jaw_controls[0]
    channel = jaw_controls.jaw_channel(control, float(fraction))
    n = len(target.vids)
    M = np.repeat(np.eye(3)[None], n, axis=0)
    t = np.zeros((n, 3))
    if channel is None:
        return M, t
    obj = info.scene.objects[ObjectId(target.object_id)]
    flat = skinning.flat_transforms(rig, {control.bone: channel}, skinning.placement_of(obj))
    for row, value in target.skin.items():
        a = skinning.point_affine(value, flat)
        if a is not None:
            M[row] = np.array(a[0])
            t[row] = np.array(a[1])
    return M, t


def jaw_info(info: SceneInfo) -> dict | None:
    rig = info.scene.rig
    if rig is None or not rig.jaw_controls:
        return None
    from mirai import jaw_controls

    c = rig.jaw_controls[0]
    bone = rig.bone(c.bone)
    return dict(bone=bone.name, bone_id=int(c.bone), head=bone.head, tail=bone.tail,
                open_degrees=jaw_controls.angle_degrees(c.open_rotation) if c.open_rotation else None,
                open_translation=c.open_translation, curve=c.curve)


# -- writing a copy with one more morph target -------------------------------------------------------------------------


def write_scene_copy(info: SceneInfo, target: TargetMesh, targets: dict, out_path) -> Path:
    """A copy of the scene file with extra VECTOR point layers (morph targets) on the target object.
    `targets`: name -> (n, 3) object-space offsets. Refuses to write into `scenes/` (production scenes stay as they
    are). The copy is re-read with Mirai's own reader before it counts as written."""
    from core.ids import ObjectId
    from core.mesh import LayerKind, PointLayerInfo
    from core.serialization import scene_from_dict, scene_to_dict

    out_path = Path(out_path).resolve()
    if SCENES.resolve() in out_path.parents:
        raise ValueError(f"refusing to write into the production scenes folder: {out_path}")
    scene = scene_from_dict(json.loads(info.path.read_text(encoding="utf-8")))  # a fresh copy, never `info.scene`
    mesh = scene.objects[ObjectId(target.object_id)].mesh
    vids = list(mesh.all_vertex_ids())
    assert vids == target.vids, "vertex order changed since loading"
    for name, D in targets.items():
        lid = mesh.add_point_layer(PointLayerInfo(name, LayerKind.VECTOR))
        for row, v in enumerate(vids):
            d = D[row]
            if float(np.abs(d).max()) > 1e-9:
                mesh.set_layer_value(lid, v, (float(d[0]), float(d[1]), float(d[2])))
    data = scene_to_dict(scene)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data), encoding="utf-8")
    scene_from_dict(json.loads(out_path.read_text(encoding="utf-8")))  # round trip through Mirai's reader
    return out_path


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


def companions(info: SceneInfo, target: TargetMesh, jaw_fraction: float = 0.0, names=None) -> list:
    """The visible objects around the head (eyes, teeth, tongue), in the target's object space, for pictures: each
    (name, P, T, kind). Objects that follow a bone (AD-036) are moved by that bone's world transform with the jaw at
    `jaw_fraction` (lower teeth, tongue). Hidden objects are left out."""
    from core.ids import ObjectId
    from mirai import jaw_controls, skinning

    rig = info.scene.rig
    world_tf = {}
    if rig is not None and rig.jaw_controls and jaw_fraction:
        control = rig.jaw_controls[0]
        ch = jaw_controls.jaw_channel(control, float(jaw_fraction))
        if ch is not None:
            world_tf = skinning.skin_transforms(rig, {control.bone: ch})
    out = []
    for oid, obj in info.scene.objects.items():
        if int(oid) == target.object_id or getattr(obj, "hidden", False):
            continue
        is_eye = getattr(obj, "eye", None) is not None
        if names is not None and obj.name not in names:
            continue
        tm = target_mesh(info, int(oid))
        W = tm.world(tm.V)
        if obj.bone is not None and obj.bone in world_tf:
            m, c = world_tf[obj.bone]
            W = W @ np.array(m).T + np.array(c)
        out.append((obj.name, target.to_object(W), tm.T, "eye" if is_eye else "teeth"))
    return out
