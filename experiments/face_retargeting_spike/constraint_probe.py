"""Measurement for the Face Mapping design revision (FACE_MAPPING_EDITOR_DESIGN.md §6.1a, AD-051 proposal §6):
do anatomical correspondence groups catch invalid matches, and does restricting the match to compatible groups repair
them?

Input: MediaPipe's canonical face (from face_landmarker.task), Gollum_Head_09_angry_test object 9, the spike's
synthetic Stretched expression. No person. Environment: whatever runs it (numbers in the doc: cloud container,
Python 3.13, NumPy 2.5). Read-only use of the spike; prints only.

Groups (`PROVISIONAL`, the smallest set the design proposes): upper lip / lower lip, upper lid / lower lid per eye.
- Source: each canonical triangle near the mouth / an eye is upper or lower by the side of its centroid against the
  line through MediaPipe's inner lip loop / lid loop (frontal space).
- Target: each Gollum outer-skin vertex near the mouth / an eye is upper or lower by the side against Gollum's own lip
  line / lid margin (the spike's contours).
A mismatch = a target vertex of one group whose corresponding source point lies on a triangle of the opposite group.

Cases: the spike's automatic markers; three wrong markers (each re-fitted): stomion_up dragged onto the lower lip,
lid_up_R dragged onto the lower lid, mouth_R dragged 0.3 r up. For each: mismatches with the plain correspondence and
the change of the Stretched result when the match is restricted to compatible groups (closest point among allowed
triangles only).

    python experiments/face_retargeting_spike/constraint_probe.py        # ~1 min on the container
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
import register as rg  # noqa: E402
from features import MARKER_MAP  # noqa: E402
from mapping_probe import neighbour_on_surface, quiet, run_hybrid, setup_for  # noqa: E402
from run_spike import DEFAULT_OBJECT, DEFAULT_SCENE, Character, synthetic_states  # noqa: E402

NONE, UP, LO = 0, 1, 2


def _side(P, poly_a, poly_b, xs_lo, xs_hi):
    """+1 above / -1 below the mid line of two x-sorted polylines (frontal y), 0 outside [xs_lo, xs_hi]."""
    a = poly_a[np.argsort(poly_a[:, 0])]
    b = poly_b[np.argsort(poly_b[:, 0])]
    mid = 0.5 * (np.interp(P[:, 0], a[:, 0], a[:, 1]) + np.interp(P[:, 0], b[:, 0], b[:, 1]))
    inside = (P[:, 0] >= xs_lo) & (P[:, 0] <= xs_hi)
    return np.where(inside, np.sign(P[:, 1] - mid), 0)


def source_groups(C, T):
    """Per canonical triangle: group id (0 none; mouth 1/2, eye R 11/12, eye L 21/22)."""
    loops = mf.boundary_loops(T)
    cen = C[T].mean(1)
    g = np.zeros(len(T), int)
    specs = [("lips", mf.MOUTH_IN["R"], mf.MOUTH_IN["L"], 0, 2.0), ("eye_R", mf.EYE_IN["R"], mf.EYE_OUT["R"], 10, 1.2),
             ("eye_L", mf.EYE_IN["L"], mf.EYE_OUT["L"], 20, 1.2)]
    for name, s, e, base, reach in specs:
        a, b = mf.contour_halves(loops[name], s, e)
        loop = C[loops[name]]
        c = loop.mean(0)
        half_w = 0.5 * np.ptp(loop[:, 0])
        near = np.linalg.norm((cen - c)[:, :2], axis=1) < reach * half_w
        side = _side(cen, C[a], C[b], loop[:, 0].min(), loop[:, 0].max())
        g[near & (side > 0)] = base + UP
        g[near & (side < 0)] = base + LO
    return g


def target_groups(ch):
    V, r, mk = ch.tm.V, ch.r, ch.mk
    g = np.zeros(len(V), int)
    outer = mk["outer"]
    lips = mk["contours"]["lips"]
    xs = np.r_[lips["upper"][:, 0], lips["lower"][:, 0]]
    c = np.r_[lips["upper"], lips["lower"]].mean(0)
    near = outer & (np.linalg.norm((V - c)[:, :2], axis=1) < 0.5 * np.ptp(xs) * 2.0)
    side = _side(V, lips["upper"], lips["lower"], xs.min(), xs.max())
    g[near & (side > 0)] = UP
    g[near & (side < 0)] = LO
    for base, key in ((10, "eye_R"), (20, "eye_L")):
        e = mk["contours"][key]
        xs = np.r_[e["upper"][:, 0], e["lower"][:, 0]]
        near = outer & (np.linalg.norm(V - e["centre"], axis=1) < 1.6 * e["radius"])
        side = _side(V, e["upper"], e["lower"], xs.min(), xs.max())
        g[near & (side > 0)] = base + UP
        g[near & (side < 0)] = base + LO
    return g


def landmark_group(g_s, T_mp, landmark):
    """The group of a landmark = the most common group of its triangles (0 = ungrouped, e.g. a mouth corner)."""
    gs = g_s[(T_mp == landmark).any(1)]
    gs = gs[gs > 0]
    return int(np.bincount(gs).argmax()) if len(gs) else 0


def mismatches(g_t, g_s, corr):
    gs = g_s[corr.v_tri]
    bad = (g_t > 0) & (gs > 0) & (g_t // 10 == gs // 10) & (g_t != gs) & (corr.v_weight > 0)
    return bad


def restricted(corr, S_fit, T_mp, V, g_t, g_s, r):
    """The same correspondence, but every grouped target vertex matched only among triangles that are not of the
    opposite group (same group or ungrouped)."""
    vt, vb, vd = corr.v_tri.copy(), corr.v_bary.copy(), corr.v_dist.copy()
    for grp in np.unique(g_t[g_t > 0]):
        rows = np.where(g_t == grp)[0]
        allowed = np.where(~((g_s // 10 == grp // 10) & (g_s > 0) & (g_s != grp)))[0]
        ti, b, _, d = G.closest_on_triangles(V[rows], S_fit, T_mp[allowed])
        vt[rows], vb[rows], vd[rows] = allowed[ti], b, d
    # the transfer reads the triangle centroids' correspondence (DT), so restrict those too: a target triangle takes
    # the group all its grouped vertices agree on
    T = restricted.T
    gt_t = np.where((g_t[T] == g_t[T][:, :1]).all(1), g_t[T][:, 0], 0)
    tt, tb = corr.t_tri.copy(), corr.t_bary.copy()
    cen = V[T].mean(1)
    for grp in np.unique(gt_t[gt_t > 0]):
        rows = np.where(gt_t == grp)[0]
        allowed = np.where(~((g_s // 10 == grp // 10) & (g_s > 0) & (g_s != grp)))[0]
        ti, b, _, _ = G.closest_on_triangles(cen[rows], S_fit, T_mp[allowed])
        tt[rows], tb[rows] = allowed[ti], b
    return dataclasses.replace(corr, v_tri=vt, v_bary=vb, v_dist=vd, t_tri=tt, t_bary=tb)


def main() -> int:
    C = mf.canonical(None)
    ch = Character(str(DEFAULT_SCENE), DEFAULT_OBJECT, C, quiet)
    st = synthetic_states(C, quiet)["captured"]
    N, S = st["neutral"], st["stretched"]
    g_s = source_groups(C, ch.Tm)
    g_t = target_groups(ch)
    print(f"groups: source triangles {np.bincount(g_s % 10)[1:].tolist()} (upper/lower, all), "
          f"target vertices {int((g_t > 0).sum())}")
    _, _, X_ref, _ = ch.hybrid(N, S)
    V, r = ch.tm.V, ch.r
    cases = [("auto markers", None, None), ("stomion_up on the lower lip", "stomion_up", None),
             ("lid_up_R on the lower lid", "lid_up_R", None), ("mouth_R 0.3 r up", "mouth_R", (0, 1, 0.2))]
    for label, name, direction in cases:
        mk = dict(ch.mk, rows=dict(ch.mk["rows"]), points=dict(ch.mk["points"]))
        fit_S, corr = ch.fit.S_fit, ch.corr
        if name:
            if name == "stomion_up":
                row = mk["rows"]["lip_lo_out"]
            elif name == "lid_up_R":
                row = mk["rows"]["lid_lo_R"]
            else:
                row = neighbour_on_surface(V, mk["outer"], mk["rows"][name], direction, 0.3 * r)
            mk["rows"][name] = row
            mk["points"][name] = V[row].copy()
            f = rg.fit(ch.N, ch.Tm, V, ch.tm.T, mk["outer"], mk, r)
            fit_S = f.S_fit
            lm = MARKER_MAP[name]
            i = list(f.src_idx).index(lm)
            print(f"   marker check {name}: landmark {lm} group {landmark_group(g_s, ch.Tm, lm)}, target group "
                  f"{g_t[row]} (auto: {g_t[ch.mk['rows'][name]]}); fit residual at the marker "
                  f"{np.linalg.norm(fit_S[lm] - f.dst[i]) / r:.3f} r")
            corr = rg.correspond(fit_S, ch.Tm, V, ch.tm.T, r)
        bad = mismatches(g_t, g_s, corr)
        T = ch.tm.T
        gt_t = np.where((g_t[T] == g_t[T][:, :1]).all(1), g_t[T][:, 0], 0)
        gs_t = g_s[corr.t_tri]
        bad_t = (gt_t > 0) & (gs_t > 0) & (gt_t // 10 == gs_t // 10) & (gt_t != gs_t) & (corr.t_weight > 0)
        corners = np.array([V[mk["rows"][k]] for k in ("mouth_R", "mouth_L", "eye_in_R", "eye_out_R", "eye_in_L",
                                                     "eye_out_L")])
        near_c = (np.linalg.norm(V[bad][:, None] - corners[None], axis=2).min(1) / r) if bad.any() else np.zeros(0)
        print(f"   mismatched triangles {int(bad_t.sum())}; mismatched vertices' distance to the nearest corner "
              f"{np.round(np.sort(near_c), 2).tolist()} r")
        t0 = time.perf_counter()
        restricted.T = ch.tm.T
        corr_r = restricted(corr, fit_S, ch.Tm, V, g_t, g_s, r)
        t_r = time.perf_counter() - t0
        old = ch.fit
        ch.fit = dataclasses.replace(ch.fit, S_fit=fit_S)
        out = {}
        for tag, cc in (("plain", corr), ("restricted", corr_r)):
            st_ = setup_for(ch, cc, mk)
            _, _, X, _ = run_hybrid(ch, st_, N, S)
            d = np.linalg.norm(X - X_ref, axis=1) / r
            out[tag] = (float(d.max()), float(d[g_t > 0].mean()))
        ch.fit = old
        print(f"{label:30s} mismatched {int(bad.sum()):3d} (max coverage {corr.v_weight[bad].max() if bad.any() else 0:.2f})"
              f" | vs auto result: plain max {out['plain'][0]:.3f} r / mean in groups {out['plain'][1]:.3f} r,"
              f" restricted max {out['restricted'][0]:.3f} r / {out['restricted'][1]:.3f} r | restrict {t_r:.2f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
