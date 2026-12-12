from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
import sys, time, numpy as np, xatlas
sys.path[:0] = [str(ROOT / "examples")]
from loaders.obj_loader import load_obj
d = load_obj(str(ROOT / "examples/meshes/head_basemesh.obj")) if len(sys.argv)>1 else load_obj(str(ROOT / "examples/meshes/gollum_20k.obj")); P = np.asarray(d.vertices, np.float32)
T = np.asarray([(f[0], f[k], f[k+1]) for f in d.faces for k in range(1, len(f)-1)], np.uint32)
for label, co_kw, po_kw in [("default", {}, {}), ("max_iterations=1", {"max_iterations": 1}, {}),
                            ("res 1024 pad 4", {}, {"resolution": 1024, "padding": 4}),
                            ("pack only existing UVs (add_uv_mesh)", None, {"resolution": 2048, "padding": 4})]:
    t = time.perf_counter(); a = xatlas.Atlas()
    if co_kw is None:
        uv = np.asarray([t_[:2] for t_ in d.texcoords], np.float32);
        UI = np.asarray([(t_[0], t_[k], t_[k+1]) for t_ in d.face_texcoords for k in range(1, len(t_)-1)], np.uint32)
        a.add_uv_mesh(uv, UI); co = xatlas.ChartOptions()
    else:
        a.add_mesh(P, T); co = xatlas.ChartOptions()
        for k, v in co_kw.items(): setattr(co, k, v)
    po = xatlas.PackOptions()
    for k, v in po_kw.items(): setattr(po, k, v)
    a.generate(co, po); print(f"{label}: {1000*(time.perf_counter()-t):.0f} ms charts {a.chart_count} util {a.utilization:.2f}")
import tracemalloc
