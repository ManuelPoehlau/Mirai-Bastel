"""Measurements for the Face Mapping editor design (docs/research/FACE_MAPPING_EDITOR_DESIGN.md §M).

Read-only use of the spike (nothing in the spike's code path changes): it answers three design questions with numbers
on Gollum_Head_09_angry_test object 9 and the synthetic Compressed / Stretched (no person):

1. **Marker edit -> preview latency.** What does it cost to re-run the pipeline after an artist moves one marker:
   a cold re-fit (what the spike does), a warm re-fit started from the previous fit, or no re-fit at all (only the
   marker's anchor row changes)? How far does the change spread on Gollum?
2. **Regional influence.** Scaling a region's result afterwards (displacement x mask) against blending the region's
   deformation gradients towards identity inside the Poisson solve (the same mask): smoothness at the region border,
   realised gain, per-frame cost.
3. **Protected region.** A mask value of 0 fixes rows, so the factorisation must be redone: how long?

    python experiments/face_retargeting_spike/mapping_probe.py          # ~1-2 min on the container

Prints a table and writes nothing.
"""

from __future__ import annotations

import dataclasses
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import geometry as G  # noqa: E402
import mediapipe_face as mf  # noqa: E402
import metrics as mt  # noqa: E402
import register as rg  # noqa: E402
import transfer as tr  # noqa: E402
from features import MARKER_MAP  # noqa: E402
from run_spike import DEFAULT_OBJECT, DEFAULT_SCENE, Character, synthetic_states  # noqa: E402


def quiet(*_):
    pass


def refine(X, S0, T_mp, V, T, outer, idx, dst, r, alphas, iters=1, marker_weight=50.0):
    """The closest-point refinement of `register.fit`, started from X (warm start), same terms."""
    Tout = T[outer[T].all(1)]
    n_t = G.tri_normals(V, Tout)
    L = G.uniform_laplacian(len(S0), G.edges_of_tris(T_mp))
    loops = mf.boundary_loops(T_mp)
    oval = np.zeros(len(S0), bool)
    oval[loops["oval"]] = True
    ref_lap = L @ X  # keep the current shape's detail as the stiffness reference
    for alpha in alphas:
        for _ in range(iters):
            ti, _, cp, d = G.closest_on_triangles(X, V, Tout)
            nx = G.vertex_normals(X, T_mp)
            ok = (d < 0.6 * r) & ((nx * n_t[ti]).sum(1) > 0.3)
            w = np.where(ok, 1.0, 0.0) * np.where(oval, 0.3, 1.0)
            A = alpha * (L.T @ L) + np.diag(w)
            rhs = alpha * (L.T @ ref_lap) + w[:, None] * cp
            A[idx, idx] += marker_weight
            rhs[idx] += marker_weight * dst
            X = np.linalg.solve(A, rhs)
    return X


def setup_for(ch, corr, mk):
    pts = np.array([k == "point" for k in ch.fit.kind])
    rows = np.array([mk["rows"][n] for n in MARKER_MAP])
    return tr.TransferSetup(ch.tm.V, ch.tm.T, ch.fit.srt, ch.fit.S_sim, ch.fit.S_fit, ch.Tm, corr, mk["outer"],
                            ch.fit.src_idx[pts], rows)


def run_hybrid(ch, setup, N, S1):
    old = ch.setup
    ch.setup = setup
    try:
        return ch.hybrid(N, S1)
    finally:
        ch.setup = old


def neighbour_on_surface(V, outer, row, direction, dist):
    """The outer vertex nearest to V[row] + dist * direction (a stand-in for an artist's drag)."""
    goal = V[row] + dist * np.asarray(direction, float)
    cand = np.where(outer)[0]
    return int(cand[np.argmin(np.linalg.norm(V[cand] - goal, axis=1))])


def marker_edit_study(ch, N, S, X_base):
    V, r = ch.tm.V, ch.r
    rows_out = []
    for name, direction in (("mouth_R", (-1, 0.2, 0)), ("brow_mid_R", (0, 1, 0.2)), ("lid_up_R", (0, 1, 0.3))):
        mk = dict(ch.mk, rows=dict(ch.mk["rows"]), points=dict(ch.mk["points"]))
        new_row = neighbour_on_surface(V, ch.mk["outer"], mk["rows"][name], direction, 0.3 * r)
        moved = float(np.linalg.norm(V[new_row] - V[mk["rows"][name]]) / r)
        mk["rows"][name] = new_row
        mk["points"][name] = V[new_row].copy()
        out = dict(marker=name, moved_r=moved)
        # (a) cold re-fit, as the spike does it
        t0 = time.perf_counter()
        fit_c = rg.fit(ch.N, ch.Tm, V, ch.tm.T, mk["outer"], mk, r)
        out["refit_cold_s"] = time.perf_counter() - t0
        # (b) warm re-fit from the previous fit, the last two stiffness steps once each
        idx, dst, _ = rg.marker_pairs(ch.N, ch.Tm, mk)
        t0 = time.perf_counter()
        X_w = refine(ch.fit.S_fit, ch.N, ch.Tm, V, ch.tm.T, mk["outer"], idx, dst, r, alphas=(1.0, 0.5))
        out["refit_warm_s"] = time.perf_counter() - t0
        out["warm_vs_cold_max_r"] = float(np.linalg.norm(X_w - fit_c.S_fit, axis=1).max() / r)
        # correspondence + factorisation after a re-fit
        t0 = time.perf_counter()
        corr = rg.correspond(fit_c.S_fit, ch.Tm, V, ch.tm.T, r)
        out["correspond_s"] = time.perf_counter() - t0
        old_fit = ch.fit
        ch.fit = dataclasses.replace(ch.fit, S_fit=fit_c.S_fit)
        st = setup_for(ch, corr, mk)
        ch.fit = old_fit
        t0 = time.perf_counter()
        st.solver()
        st.anchored_solver(tr.ANCHOR_MU)
        out["factorise_s"] = time.perf_counter() - t0
        t0 = time.perf_counter()
        _, _, X_full, _ = run_hybrid(ch, st, N, S)
        out["frame_s"] = time.perf_counter() - t0
        # (c) no re-fit: only the anchor row moves (correspondence unchanged)
        st_a = setup_for(ch, ch.corr, mk)
        st_a.cache["solver"] = ch.setup.solver()
        t0 = time.perf_counter()
        st_a.anchored_solver(tr.ANCHOR_MU)
        _, _, X_anchor, _ = run_hybrid(ch, st_a, N, S)
        out["anchor_only_s"] = time.perf_counter() - t0
        # spread of the change on Gollum
        for label, X in (("full", X_full), ("anchor_only", X_anchor)):
            d = np.linalg.norm(X - X_base, axis=1) / r
            changed = d > 0.02
            dist = np.linalg.norm(V - V[new_row], axis=1) / r
            out[f"{label}_max_change_r"] = float(d.max())
            out[f"{label}_changed_rows"] = int(changed.sum())
            out[f"{label}_reach_r"] = float(dist[changed].max()) if changed.any() else 0.0
        out["anchor_only_vs_full_max_r"] = float(np.linalg.norm(X_anchor - X_full, axis=1).max() / r)
        rows_out.append(out)
    return rows_out


def region_mask(ch, names, radius_r):
    V = ch.tm.V
    m = np.zeros(len(V), bool)
    for n in names:
        m |= np.linalg.norm(V - V[ch.mk["rows"][n]], axis=1) < radius_r * ch.r
    return m & ch.mk["outer"]


def border_jump(V0, X, T, region):
    """Displacement difference per unit edge length on edges that cross the region border, against the face median."""
    E = G.edges_of_tris(T)
    D = X - V0
    jump = np.linalg.norm(D[E[:, 0]] - D[E[:, 1]], axis=1) / np.linalg.norm(V0[E[:, 0]] - V0[E[:, 1]], axis=1)
    cross = region[E[:, 0]] != region[E[:, 1]]
    moving = (np.linalg.norm(D[E[:, 0]], axis=1) > 1e-6) | (np.linalg.norm(D[E[:, 1]], axis=1) > 1e-6)
    return float(np.percentile(jump[cross & moving], 95)), float(np.percentile(jump[~cross & moving], 95))


def influence_study(ch, N, S, X_res_base, f):
    V, T, r = ch.tm.V, ch.tm.T, ch.r
    out = []
    region = region_mask(ch, ("cheek_R", "cheek_L"), 0.9)
    for gain in (0.5, 0.0):
        g_v = np.where(region, gain, 1.0)
        # A: scale the finished residual afterwards (hard mask)
        t0 = time.perf_counter()
        X_a = V + g_v[:, None] * (X_res_base - V)
        t_a = time.perf_counter() - t0
        # A': the same with the mask smoothed (5 uniform steps), what a brush falloff would give
        E = G.edges_of_tris(T)
        deg = np.bincount(E.ravel(), minlength=len(V)).astype(float)
        gs = g_v.copy()
        for _ in range(5):
            acc = np.zeros(len(V))
            np.add.at(acc, E[:, 0], gs[E[:, 1]])
            np.add.at(acc, E[:, 1], gs[E[:, 0]])
            gs = 0.5 * gs + 0.5 * acc / np.maximum(deg, 1)
        X_a2 = V + gs[:, None] * (X_res_base - V)
        # B: blend the region's gradients towards identity inside the solve (same hard mask, per triangle = mean)
        c = ch.corr
        g_t = g_v[T].mean(1)
        corr_b = dataclasses.replace(c, t_weight=c.t_weight * g_t, v_weight=c.v_weight * g_v)
        st = setup_for(ch, corr_b, ch.mk)
        t0 = time.perf_counter()
        fixed_changed = not np.array_equal(st.fixed(), ch.setup.fixed())
        if not fixed_changed:
            st.cache["solver"] = ch.setup.solver()
        st.solver()
        st.anchored_solver(tr.ANCHOR_MU)
        t_fact = time.perf_counter() - t0
        t0 = time.perf_counter()
        _, X_b, _, _ = run_hybrid(ch, st, N, S)
        t_b = time.perf_counter() - t0
        base_mag = np.linalg.norm(X_res_base - V, axis=1)[region].mean()
        for label, X, t in (("post-scale hard", X_a, t_a), ("post-scale smoothed", X_a2, t_a),
                            ("in-solve (gradients)", X_b, t_b)):
            q = mt.triangle_quality(V, X, T, ch.face_tris)
            bj, inner = border_jump(V, X, T, region)
            out.append(dict(gain=gain, method=label, realised_gain=float(np.linalg.norm(X - V, axis=1)[region].mean()
                                                                         / base_mag),
                            border_jump_p95=bj, interior_jump_p95=inner, smooth=mt.smoothness(V, X, T),
                            flips=q["flipped"], time_ms=1000 * t,
                            refactorise_s=t_fact if label.startswith("in-solve") else 0.0,
                            fixed_rows_changed=fixed_changed if label.startswith("in-solve") else False))
    return out, int(region.sum())


def main() -> int:
    C = mf.canonical(None)
    t0 = time.perf_counter()
    ch = Character(str(DEFAULT_SCENE), DEFAULT_OBJECT, C, quiet)
    print(f"setup {time.perf_counter() - t0:.1f} s ({', '.join(f'{k} {v:.2f}' for k, v in ch.timing.items())})")
    st = synthetic_states(C, quiet)["captured"]
    N, S = st["neutral"], st["stretched"]
    f, X_res, X_base, _ = ch.hybrid(N, S)
    print("\n1. marker edit (Stretched, hybrid)")
    for row in marker_edit_study(ch, N, S, X_base):
        print("  " + ", ".join(f"{k} {v:.3f}" if isinstance(v, float) else f"{k} {v}" for k, v in row.items()))
    print("\n2./3. regional influence (cheeks, Stretched residual)")
    rows, n = influence_study(ch, N, S, X_res, f)
    print(f"  region rows {n}")
    for row in rows:
        print("  " + ", ".join(f"{k} {v:.3f}" if isinstance(v, float) else f"{k} {v}" for k, v in row.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
