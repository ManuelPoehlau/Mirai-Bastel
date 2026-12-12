"""Probe: UV result of Extrude/Inset/Cap/Bridge/Bevel on the head basemesh (real kernels)."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
import sys, math
sys.path[:0] = [str(ROOT / "src"), str(ROOT), str(ROOT / "examples")]
from loaders.obj_loader import load_obj
from mirai.scene_factory import mesh_from_positions_and_faces
from mirai.paint import uv_health
from mirai.topology.inset import plan_inset, build_inset
from mirai.topology.border import apply_cap, border_edges
from mirai.topology.bridge import plan_bridge, bridge
from mirai.topology.bevel import plan_bevel, build_bevel
from core import SelectionMode

d = load_obj(str(ROOT / "examples/meshes/head_basemesh.obj"))
print([a for a in dir(d) if not a.startswith("_")])
def fresh():
    uvs = [tuple(tuple(d.texcoords[i]) for i in idx) if idx is not None else None for idx in d.face_texcoords]
    return mesh_from_positions_and_faces(d.vertices, d.faces, uvs)
def area(uvs):
    return 0.5*abs(sum(uvs[i][0]*uvs[(i+1)%len(uvs)][1]-uvs[(i+1)%len(uvs)][0]*uvs[i][1] for i in range(len(uvs))))
def report(name, m, new):
    h = uv_health.check(m)
    za = [f for f in new if m.face_uvs(f) is not None and area(m.face_uvs(f)) < 1e-9]
    un = [f for f in new if m.face_uvs(f) is None]
    print(f"{name}: new={len(new)} zero_area_new={len(za)} unmapped_new={len(un)} | {h.status_line() if hasattr(h,'status_line') else ''}")
    return h
m = fresh(); h0 = uv_health.check(m); print("baseline:", h0.status_line())
# pick an interior face with uvs, its neighbours (one island patch)
fids = sorted(m.all_face_ids())
f0 = fids[len(fids)//3]
patch = {f0} | {g for e in m.face_edges(f0) for g in m.edge_faces(e)}
# Inset
m = fresh(); b = build_inset(m, plan_inset(m, patch)); new = set(m.all_face_ids()) - set(fids)
report("inset(width 0)", m, new)
# Extrude: mimic ExtrudeTool.begin on mesh (same UV code); use Application path below instead
from mirai.application import Application
# Cap: delete patch, cap hole
m = fresh()
for f in patch: m.remove_face(f)
before = set(m.all_face_ids()); caps = apply_cap(m, SelectionMode.FACE, set()) if False else None
edges = border_edges(m)
from mirai.topology.border import border_loops
loops = border_loops(m, edges)
print("border loops after delete:", len(loops))
# find a seam: edge with differing corner uvs
def seam_edges(m):
    out=[]
    for e in m.all_edge_ids():
        fs = m.edge_faces(e)
        if len(fs)!=2: continue
        v0,v1 = m.edge_vertices(e)
        a,b = fs
        if any(m.corner_uv(a,v)!=m.corner_uv(b,v) for v in (v0,v1)): out.append(e)
    return out
m = fresh(); seams = seam_edges(m); print("seam edges:", len(seams))
# Cap a hole straddling a seam
e = seams[len(seams)//2]; hole = set(m.edge_faces(e))
for f in hole: m.remove_face(f)
loopedges = [x for x in border_edges(m) if any(v in m.face_vertices(0) for v in ()) ] 
caps = apply_cap(m, SelectionMode.EDGE, list(border_edges(m))[:1])
for c in caps:
    uv = m.face_uvs(c); print("cap over seam: corners", len(uv), "UV area", round(area(uv),6), "uvs", [tuple(round(x,3) for x in p) for p in uv])
report("cap-over-seam", m, set(caps))
# Bevel on an edge
m = fresh(); e = sorted(m.all_edge_ids(), key=int)[len(fids)//2]
try:
    b = build_bevel(m, plan_bevel(m, SelectionMode.EDGE, {e})); new = set(m.all_face_ids())-set(fids)
    report("bevel edge(width 0)", m, new)
except Exception as ex: print("bevel", ex)
m = fresh(); e = seams[3]
try:
    b = build_bevel(m, plan_bevel(m, SelectionMode.EDGE, {e})); new = set(m.all_face_ids())-set(fids)
    report("bevel seam edge", m, new)
    for f in new: print("  strip uvs", [tuple(round(x,3) for x in p) for p in m.face_uvs(f)] if m.face_uvs(f) else None)
except Exception as ex: print("bevel seam", ex)
m = fresh(); e = sorted(m.all_edge_ids(), key=int)[len(fids)//2]
b = build_bevel(m, plan_bevel(m, SelectionMode.EDGE, {e})); new = set(m.all_face_ids())-set(fids)
print("bevel non-seam new-face UV areas:", sorted(round(area(m.face_uvs(f)),8) for f in new))
print("median face UV area:", sorted(area(m.face_uvs(f)) for f in m.all_face_ids() if m.face_uvs(f))[200])
