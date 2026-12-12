"""LSCM (Levy 2002) on a BFS region of gollum_20k, NumPy only (CG on normal equations). Two modes:
free (2 pins) and boundary-pinned (all region-boundary vertices pinned to a planar projection, as 'local unwrap'
inside an existing island would pin them to their existing UVs)."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
import sys, time, numpy as np
from collections import deque
sys.path[:0] = [str(ROOT / "examples")]
from loaders.obj_loader import load_obj
d = load_obj(str(ROOT / "examples/meshes/gollum_20k.obj"))
P = np.asarray(d.vertices, float); F = d.faces
v2f = {}
for i, f in enumerate(F):
    for v in f: v2f.setdefault(v, []).append(i)
def region(seed, n):
    seen, q = {seed}, deque([seed])
    while q and len(seen) < n:
        f = q.popleft()
        for v in F[f]:
            for g in v2f[v]:
                if g not in seen: seen.add(g); q.append(g)
    return sorted(seen)[:n] if False else list(seen)
def lscm(faces, pin_mode):
    tris = [(f[0], f[k], f[k+1]) for fi in faces for f in [F[fi]] for k in range(1, len(f)-1)]
    verts = sorted({v for t in tris for v in t}); idx = {v: i for i, v in enumerate(verts)}; n = len(verts)
    T = np.array([[idx[a] for a in t] for t in tris]); X = P[verts]
    # local 2D frames per triangle
    p0, p1, p2 = X[T[:,0]], X[T[:,1]], X[T[:,2]]
    e1 = p1 - p0; e2 = p2 - p0; nrm = np.cross(e1, e2); A2 = np.linalg.norm(nrm, axis=1); ok = A2 > 1e-14
    ax = e1 / np.linalg.norm(e1, axis=1)[:, None]; ay = np.cross(nrm / np.where(ok, A2, 1)[:, None], ax)
    q = np.stack([np.zeros((len(T), 2)), np.stack([np.einsum('ij,ij->i', e1, ax), np.zeros(len(T))], 1),
                  np.stack([np.einsum('ij,ij->i', e2, ax), np.einsum('ij,ij->i', e2, ay)], 1)], 1)
    # W_j = (x_{j+2}-x_{j+1}) complex, rows: sum_j W_j * u_j  / sqrt(area)
    rows, cols, vals = [], [], []
    s = 1 / np.sqrt(np.where(ok, A2, 1))
    for j in range(3):
        a, b = q[:, (j+1) % 3], q[:, (j+2) % 3]; wr, wi = (b - a)[:, 0] * s, (b - a)[:, 1] * s
        r = np.arange(len(T)); c = T[:, j]
        # complex: (wr + i wi)(u + i v) -> real row: wr u - wi v ; imag row: wi u + wr v
        rows += [2*r, 2*r, 2*r+1, 2*r+1]; cols += [c, c+n, c, c+n]; vals += [wr, -wi, wi, wr]
    R = np.concatenate(rows); C = np.concatenate(cols); V = np.concatenate(vals)
    # boundary
    from collections import Counter
    ec = Counter(tuple(sorted(e)) for t in T.tolist() for e in ((t[0],t[1]),(t[1],t[2]),(t[2],t[0])))
    bnd = sorted({v for e, k in ec.items() if k == 1 for v in e})
    if pin_mode == "free":
        far = max(bnd, key=lambda v: np.linalg.norm(X[v]-X[bnd[0]])); pins = {bnd[0]: (0.0, 0.0), far: (1.0, 0.0)}
    else:  # planar projection of the boundary onto the region's best plane, standing for existing island UVs
        c0 = X.mean(0); _, _, vt = np.linalg.svd(X - c0); pins = {v: tuple((X[v]-c0) @ vt[:2].T) for v in bnd}
    fixed = np.zeros(2*n, bool); x = np.zeros(2*n)
    for v, (u, w) in pins.items(): fixed[v] = fixed[v+n] = True; x[v], x[v+n] = u, w
    free = ~fixed
    m = R.max() + 1
    def Av(z): return np.bincount(R, V * z[C], minlength=m)
    def ATv(y): return np.bincount(C, V * y[R], minlength=2*n)
    b = -ATv(Av(np.where(fixed, x, 0)))
    z = np.zeros(2*n); r_ = np.where(free, b, 0); p = r_.copy(); rs = r_ @ r_; it = 0
    while it < 4000 and rs > 1e-20 * max(1, b @ b):
        Ap = np.where(free, ATv(Av(p)), 0); al = rs / (p @ Ap); z += al * p; r_ -= al * Ap
        rn = r_ @ r_; p = r_ + rn / rs * p; rs = rn; it += 1
    uv = np.where(fixed, x, z)
    U = np.stack([uv[:n], uv[n:]], 1)
    # flipped triangles
    d1 = U[T[:,1]] - U[T[:,0]]; d2 = U[T[:,2]] - U[T[:,0]]; sa = d1[:,0]*d2[:,1]-d1[:,1]*d2[:,0]
    flips = min((sa < 0).sum(), (sa > 0).sum())
    # angle-preservation distortion: ratio of singular values per triangle
    return n, len(T), it, flips
for size in (300, 1500, 5000):
    faces = region(len(F)//2, size)
    for mode in ("free", "pinned"):
        t = time.perf_counter(); n, nt, it, flips = lscm(faces, mode); dt = time.perf_counter() - t
        print(f"region {size} faces ({nt} tris, {n} verts) {mode}: {dt*1000:.0f} ms, CG iters {it}, flipped tris {flips}")
