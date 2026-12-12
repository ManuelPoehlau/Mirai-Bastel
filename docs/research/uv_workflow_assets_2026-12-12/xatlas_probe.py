from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
import sys, time, hashlib
import numpy as np, xatlas
sys.path[:0] = [str(ROOT / "examples")]
from loaders.obj_loader import load_obj
def tri(path):
    d = load_obj(path); P = np.asarray(d.vertices, np.float32)
    tris, owner = [], []
    for fi, f in enumerate(d.faces):
        for k in range(1, len(f)-1): tris.append((f[0], f[k], f[k+1])); owner.append(fi)
    return d, P, np.asarray(tris, np.uint32), np.asarray(owner)
for name in ("head_basemesh.obj", "gollum_20k.obj", "gollum.obj"):
    d, P, T, owner = tri(str(ROOT / "examples/meshes" / name))
    hashes = []
    for run in range(2):
        t = time.perf_counter(); a = xatlas.Atlas(); a.add_mesh(P, T)
        po = xatlas.PackOptions(); po.padding = 2; po.resolution = 2048
        a.generate(pack_options=po); dt = time.perf_counter() - t
        vmap, idx, uvs = a[0]
        hashes.append(hashlib.sha1(uvs.tobytes() + idx.tobytes()).hexdigest()[:10])
    # quads split across charts: corner of one polygon at one original vertex with two different UVs
    split = 0
    corner = {}
    for ti, (fi, tr) in enumerate(zip(owner, idx)):
        for nv in tr:
            key = (fi, int(vmap[nv])); uv = tuple(np.round(uvs[nv], 6))
            if key in corner and corner[key] != uv: split += 1
            corner.setdefault(key, uv)
    bad_faces = len({k[0] for k in corner}) 
    print(f"{name}: verts {len(P)} polys {len(d.faces)} tris {len(T)} | generate {dt*1000:.0f} ms | charts {a.chart_count} | util {a.utilization:.2f} | {a.width}x{a.height} | deterministic {hashes[0]==hashes[1]} | polygon corners with 2 UVs: {split}")
