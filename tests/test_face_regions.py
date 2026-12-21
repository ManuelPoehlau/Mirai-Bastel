"""AD-052 §12 (the maths, headless): the canonical region table, the proposal on Head_09, the influence field (all
gains 1 = Phase 1 bit for bit, Neutral identity, locks, the border criterion, the eye guard after the field), the jaw
invariant and the Woodbury memory fix (spike equivalence itself: `experiments/face_retargeting_spike/tests/
test_promotion_equivalence.py`; here full vs quick and the memory).

Builds Head_09's derived data once (~10 s)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401
from core.serialization import scene_from_dict
from mirai import face_mapping as fm
from mirai.controllers import face_map_room as fr
from mirai.face_retarget import canonical, groups as tg, regions as rgn, retargeter as rt, source as mf
from mirai.face_retarget import geometry as G
from mirai.face_retarget import transfer as tr

ROOT = Path(__file__).resolve().parents[1]
SCENE = ROOT / "scenes" / "Gollum_Head_09_angry_test.mirai.json"
HEAD = "Gollum_backup_noscale1 ZBrush"


# -- the canonical table (E-12) ----------------------------------------------------------------------------------------


def test_the_stored_table_is_the_built_one_and_labels_every_triangle():
    C, T = canonical.load()
    labels = rgn.load_table()
    assert labels.shape == (len(T),)
    assert np.array_equal(rgn.build_table(C, T), labels)  # rebuilt from the published sets: the asset is current
    assert labels.min() >= 0 and labels.max() < len(rgn.NAMES)
    assert set(labels.tolist()) == set(range(len(rgn.NAMES)))  # every region exists
    assert rgn.table_sha256(labels) == rgn.TABLE_SHA256


def test_the_table_is_mirror_consistent():
    C, T = canonical.load()
    labels = rgn.load_table()
    mirror = rgn.mirror_map(C)
    assert np.array_equal(mirror[mirror], np.arange(len(C)))  # MediaPipe's face is exactly symmetric
    key = {tuple(sorted(t)): i for i, t in enumerate(T.tolist())}
    unmatched = 0
    for i, t in enumerate(T):
        j = key.get(tuple(sorted(mirror[t].tolist())))
        if j is None:  # 12 midline-near triangles whose diagonal the tessellation flips: no mirror triangle
            unmatched += 1
            continue
        assert rgn.PARTNER[labels[i]] == labels[j], (i, rgn.NAMES[labels[i]], rgn.NAMES[labels[j]])
    assert unmatched <= 12


def test_the_published_sets_are_mesh_paths_and_mirror_images():
    C, T = canonical.load()
    edges = {tuple(e) for e in G.edges_of_tris(T).tolist()}
    mirror = rgn.mirror_map(C)
    lines = [rgn.LIPS_UPPER_OUTER, rgn.LIPS_LOWER_OUTER, rgn.LIPS_UPPER_INNER, rgn.LIPS_LOWER_INNER,
             *rgn.EYE_UPPER.values(), *rgn.EYE_LOWER.values(), *rgn.EYEBROW["R"], *rgn.EYEBROW["L"], rgn.NOSE[0],
             rgn.FACE_OVAL + (rgn.FACE_OVAL[0],)]
    for line in lines:
        for a, b in zip(line, line[1:]):
            assert (min(a, b), max(a, b)) in edges, (a, b)
    for side in ("UPPER", "LOWER"):
        sets = getattr(rgn, f"EYE_{side}")
        assert [int(mirror[v]) for v in sets["R"]] == list(sets["L"])
    assert [[int(mirror[v]) for v in line] for line in rgn.EYEBROW["R"]] == [list(x) for x in rgn.EYEBROW["L"]]


def test_lip_and_lid_triangles_agree_with_the_phase_1_groups():
    _C, T = canonical.load()
    labels = rgn.load_table()
    for group in ("lip_upper", "lip_lower", "lid_upper_R", "lid_lower_R", "lid_upper_L", "lid_lower_L"):
        opposite = fm.OPPOSITE[group]
        tris = [i for i, t in enumerate(T.tolist())
                if sum(fm.GROUPS.get(v) == group for v in t) >= 2 and not any(fm.GROUPS.get(v) == opposite for v in t)]
        assert tris, group
        assert all(rgn.NAMES[labels[i]] == group for i in tris), group


def test_a_missing_or_changed_table_is_refused(monkeypatch, tmp_path):
    bad = tmp_path / "regions.npz"
    np.savez(bad, labels=np.zeros(852, dtype=np.int8), names=np.array(rgn.NAMES))
    monkeypatch.setattr(rgn, "DATA", bad)
    rgn.load_table.cache_clear()
    try:
        with pytest.raises(rgn.RegionTableMissing):
            rgn.load_table()
        monkeypatch.setattr(rgn, "DATA", tmp_path / "missing.npz")
        rgn.load_table.cache_clear()
        with pytest.raises(rgn.RegionTableMissing):
            rgn.load_table()
    finally:
        monkeypatch.undo()
        rgn.load_table.cache_clear()
    assert rgn.load_table() is not None


# -- Head_09 -----------------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def head09():
    scene = scene_from_dict(json.loads(SCENE.read_text(encoding="utf-8")))
    head = next(o for o in scene.objects.values() if o.name == HEAD)
    target = fr.snapshot(scene, head)
    C, T = canonical.load()
    proposal = rt.propose(target)
    mapping = fm.from_proposal({k: target.vids[r] for k, r in proposal["rows"].items()},
                               {target.vids[r]: target.V[r] for r in proposal["rows"].values()})
    pairs = fr.pair_set(mapping, target.row_of())
    derived = rt.build(target, C, T, pairs, rt.Algorithm(), proposal=proposal)
    tri_area = 0.5 * np.linalg.norm(np.cross(target.V[target.T[:, 1]] - target.V[target.T[:, 0]],
                                             target.V[target.T[:, 2]] - target.V[target.T[:, 0]]), axis=1)
    outer_face = np.zeros(len(target.faces), dtype=bool)
    outer_face[target.tri_face[np.asarray(derived.outer)[target.T].all(1)]] = True
    codes = rgn.label_target(derived.corr.t_tri, derived.corr.t_weight, target.tri_face, tri_area,
                             len(target.faces), outer_face, rgn.load_table())
    return dict(target=target, C=C, T=T, proposal=proposal, pairs=pairs, derived=derived, codes=codes,
                tri_area=tri_area, outer_face=outer_face, r=target.eye_radius)


def _field(h, gains=None, locks=()):
    t = h["target"]
    g = np.ones(len(rgn.NAMES))
    for name, value in (gains or {}).items():
        g[rgn.CODE[name]] = value
    locked = np.array([n in locks for n in rgn.NAMES])
    f = rgn.influence(len(t.V), t.T, t.tri_face, t.face_areas, h["codes"], g, locked)
    hold = rgn.held_rows(t.T, t.tri_face, h["codes"], locked, len(t.V))
    return f, hold


def _stretched(h):
    return h["C"], mf.expression(h["C"], "stretched")


def test_the_proposal_labels_every_covered_outer_face_and_is_deterministic(head09):
    t, d, codes = head09["target"], head09["derived"], head09["codes"]
    covered = np.zeros(len(t.faces), dtype=bool)
    covered[t.tri_face[d.corr.t_weight > 0.0]] = True
    assert np.all(codes[covered & head09["outer_face"]] >= 0)
    assert np.all(codes[~head09["outer_face"]] == rgn.NONE_CODE)
    again = rgn.label_target(d.corr.t_tri, d.corr.t_weight, t.tri_face, head09["tri_area"], len(t.faces),
                             head09["outer_face"], rgn.load_table())
    assert np.array_equal(codes, again)


def _mid_line_distance(p, contours) -> float:
    """|y - the mid line between the upper and lower lip / lid polyline| at p's x (`groups._side`'s mid line), the
    nearest of the mouth and the two eyes."""
    out = np.inf
    for key in ("lips", "eye_R", "eye_L"):
        c = contours[key]
        a, b = c["upper"][np.argsort(c["upper"][:, 0])], c["lower"][np.argsort(c["lower"][:, 0])]
        mid = 0.5 * (np.interp(p[0], a[:, 0], a[:, 1]) + np.interp(p[0], b[:, 0], b[:, 1]))
        out = min(out, abs(p[1] - mid))
    return out


def test_lip_and_lid_faces_agree_with_the_target_groups_outside_the_corner_band(head09):
    """The lip / lid label of a target face is never the opposite of its own side (the Phase-1 target groups),
    except in the band where upper and lower meet by definition: near a mouth or eye corner (0.5 r) and along the
    contact line itself (0.15 r; Head_09's closed lips cross each other at rest, research doc §6.3)."""
    t, codes, r = head09["target"], head09["codes"], head09["r"]
    contours = rt.rg.split_contours(t.V, head09["proposal"]["contours"], {})
    corners = np.array([t.V[head09["proposal"]["rows"][k]] for k in fr.CORNER_RULES])
    cen = np.array([t.V[list(f)].mean(0) for f in t.faces])
    in_band, outside = 0, []
    for i in np.flatnonzero(codes >= 0):
        name = rgn.NAMES[codes[i]]
        if name not in fm.OPPOSITE:
            continue
        if tg.target_group(cen[i], contours) != fm.OPPOSITE[name]:
            continue
        if (np.min(np.linalg.norm(corners - cen[i], axis=1)) < 0.5 * r
                or _mid_line_distance(cen[i], contours) < 0.15 * r):
            in_band += 1
        else:
            outside.append((i, name))
    print(f"corner / contact band: {in_band} faces")
    assert not outside, outside


def test_all_gains_one_is_phase_1_bit_for_bit(head09):
    t, d = head09["target"], head09["derived"]
    f, hold = _field(head09)
    assert np.all(f == 1.0) and not hold.any()
    S0, S1 = _stretched(head09)
    plain = rt.frame(d, t, S0, S1)
    assert np.array_equal(rt.frame(d, t, S0, S1, influence=f, hold=hold).residual, plain.residual)
    assert np.array_equal(rt.frame(d, t, S0, S1, strength=0.7, influence=f).residual,
                          rt.frame(d, t, S0, S1, strength=0.7).residual)


def test_neutral_is_the_identity_with_any_gains(head09):
    t, d, C = head09["target"], head09["derived"], head09["C"]
    f, hold = _field(head09, {"brow_R": 1.5, "cheek_L": 0.0, "lip_upper": 0.3}, locks=("lid_upper_R",))
    X = rt.frame(d, t, C, C, influence=f, hold=hold).residual
    assert np.abs(X - t.V).max() / head09["r"] <= 1e-9


def test_a_lock_holds_its_vertices_and_leaves_the_far_field_alone(head09):
    t, d = head09["target"], head09["derived"]
    f0, _ = _field(head09, {"cheek_R": 0.5, "cheek_L": 0.5})
    f, hold = _field(head09, {"cheek_R": 0.5, "cheek_L": 0.5}, locks=("lid_upper_R",))
    assert hold.any() and np.all(f[hold] == 0.0)
    # outside the lock's ramp (smoothing steps + 1 rings) the field is the unlocked one
    E = G.edges_of_tris(t.T)
    near = hold.copy()
    for _ in range(rgn.SMOOTH_STEPS + 1):
        nxt = near.copy()
        nxt[E[near[E[:, 0]], 1]] = True
        nxt[E[near[E[:, 1]], 0]] = True
        near = nxt
    assert np.array_equal(f[~near], f0[~near])
    S0, S1 = _stretched(head09)
    X = rt.frame(d, t, S0, S1, influence=f, hold=hold).residual
    # the locked lid does not move, nothing leaks in (1e-9: the eye guard's own hard floor nudges rest vertices that
    # sit exactly on it by its relative 1e-9 margin, in Phase 1 too)
    assert np.abs(X[hold] - t.V[hold]).max() / head09["r"] <= 1e-9


def test_a_half_gain_makes_no_seam(head09):
    """design §6.2's criterion: at gain 0.5 on the cheeks the displacement jump across the region border (p95) is not
    larger than inside the regions."""
    t, d, codes = head09["target"], head09["derived"], head09["codes"]
    S0, S1 = _stretched(head09)
    f, hold = _field(head09, {"cheek_R": 0.5, "cheek_L": 0.5})
    X = rt.frame(d, t, S0, S1, influence=f, hold=hold).residual
    region = np.zeros(len(t.V), dtype=bool)
    faces, rows = rgn.face_vertex_pairs(t.T, t.tri_face)
    region[rows[np.isin(codes[faces], [rgn.CODE["cheek_R"], rgn.CODE["cheek_L"]])]] = True
    E = G.edges_of_tris(t.T)
    D = X - t.V
    jump = np.linalg.norm(D[E[:, 0]] - D[E[:, 1]], axis=1) / np.linalg.norm(t.V[E[:, 0]] - t.V[E[:, 1]], axis=1)
    cross = region[E[:, 0]] != region[E[:, 1]]
    moving = (np.linalg.norm(D[E[:, 0]], axis=1) > 1e-6) | (np.linalg.norm(D[E[:, 1]], axis=1) > 1e-6)
    border, interior = np.percentile(jump[cross & moving], 95), np.percentile(jump[~cross & moving], 95)
    print(f"border p95 {border:.3f} interior p95 {interior:.3f}")
    assert border <= interior
    realised = np.linalg.norm(D[region], axis=1).mean() / np.linalg.norm(
        rt.frame(d, t, S0, S1).residual[region] - t.V[region], axis=1).mean()
    assert 0.45 < realised < 0.8  # the smoothing widens the band (design §6.2: ~0.6)


def test_the_eye_guard_holds_at_150_percent_on_the_lids(head09):
    t, d = head09["target"], head09["derived"]
    S0, S1 = _stretched(head09)
    lids = {n: 1.5 for n in rgn.NAMES if n.startswith("lid_")}
    f, hold = _field(head09, lids)
    X = rt.frame(d, t, S0, S1, influence=f, hold=hold).residual
    for _name, c, rad in t.eyes:
        near = np.linalg.norm(t.V - c, axis=1) < 1.6 * rad
        floor = np.minimum(np.linalg.norm(t.V[near] - c, axis=1), rad)
        assert np.all(np.linalg.norm(X[near] - c, axis=1) >= floor * (1 - 1e-9))


def test_chin_and_jaw_at_zero_keep_the_jaw(head09):
    t, d = head09["target"], head09["derived"]
    S0, S1 = _stretched(head09)
    f, hold = _field(head09, {"chin": 0.0, "jaw_R": 0.0, "jaw_L": 0.0})
    a, b = rt.frame(d, t, S0, S1), rt.frame(d, t, S0, S1, influence=f, hold=hold)
    assert a.jaw_fraction == b.jaw_fraction and a.jaw_angle_deg == b.jaw_angle_deg
    assert a.jaw_fraction > 0.5


# -- Woodbury (E-11) ---------------------------------------------------------------------------------------------------


def _nbytes(obj, seen) -> int:
    if id(obj) in seen:
        return 0
    seen.add(id(obj))
    if isinstance(obj, np.ndarray):
        return obj.nbytes
    if isinstance(obj, dict):
        return sum(_nbytes(v, seen) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return sum(_nbytes(v, seen) for v in obj)
    if hasattr(obj, "__dict__"):
        return sum(_nbytes(v, seen) for v in vars(obj).values())
    return 0


def test_the_derived_data_fit_the_memory_budget(head09):
    d = head09["derived"]
    total = _nbytes(d, set())
    print(f"derived data {total / 1e6:.1f} MB")
    assert total <= 35e6
    solve = d.setup.anchored_solver(d.algorithm.anchor_mu)
    assert isinstance(solve, tr.AnchoredSolve) and solve.Linv is d.setup.solver()[2]  # shared, not copied
    assert isinstance(d.setup.solver()[3], tr.SparseBlock)


def test_full_and_quick_with_the_same_anchors_agree(head09):
    t, d = head09["target"], head09["derived"]
    q = rt.quick(d, head09["pairs"])
    S0, S1 = _stretched(head09)
    a, b = rt.frame(d, t, S0, S1).residual, rt.frame(q, t, S0, S1).residual
    assert np.abs(a - b).max() / head09["r"] <= 1e-12


def test_the_woodbury_solve_equals_the_dense_anchored_inverse(head09):
    d = head09["derived"]
    setup = d.setup
    free, _fixed, Linv, _Lfc, *_ = setup.solver()
    U = setup.anchor_basis()
    mu = d.algorithm.anchor_mu
    A = np.linalg.inv(Linv) + mu * U @ U.T
    rhs = np.random.default_rng(1).normal(size=(len(free), 3))
    assert np.abs(setup.anchored_solver(mu) @ rhs - np.linalg.solve(A, rhs)).max() <= 1e-8 * np.abs(rhs).max()
