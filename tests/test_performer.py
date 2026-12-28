"""AD-053 slice 1, headless and pure: the vocabulary, the soft masks and the left/right split, the performer profile
(build, content hash, file round trip, refusals), the source filter, the per-frame solve against a synthetic oracle
(bounded, ridge, prior), the gap maths and the score reader. Synthetic data only (MediaPipe's canonical face with
analytic fields, `tests.performer_support`); no person, no MediaPipe."""

from __future__ import annotations

import json
import math

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401

from mirai.face_retarget import canonical
from mirai.face_retarget import source as mf
from mirai.media.face_mesh import load_face_mesh
from mirai.performer import gap, one_euro, prep
from mirai.performer import profile as pf
from mirai.performer import solver as sv
from mirai.performer.solver import LIP_PAIRS
from mirai.performer import scores as sc
from mirai.performer import vocabulary as vc
from mirai.performer.solver import Settings, Solver
from tests import performer_support as ps


@pytest.fixture(scope="module")
def rom(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("rom")
    path, plan = ps.rom_take(tmp)
    asset = load_face_mesh(path)
    prof = pf.build(ps.picked_draft(plan), asset, rom_sha256=pf.file_sha256(path), display_name="Test")
    return tmp, path, plan, asset, prof


def _take_from(prof, weights, tmp, name="take", jaw=None, poses=None):
    faces = []
    for i, w in enumerate(weights):
        P = prof.neutral.astype(np.float64) + np.tensordot(w, prof.shapes.astype(np.float64), 1)
        if jaw is not None:
            P = ps.jaw_open(P, jaw[i])
        faces.append(P)
    return load_face_mesh(ps.write_take(tmp / f"{name}.facemesh.npz", faces, poses))


def _residuals(asset, prof, points=None):
    pts = asset.points if points is None else points
    return np.stack([prep.frame(pts[r], asset.matrix[r], asset.resolution, prof.depth_k, prof.neutral).residual
                     for r in range(asset.frames)])


# -- vocabulary -------------------------------------------------------------------------------------------------------


def test_the_vocabulary_is_33_arkit_names_without_the_control_names():
    assert len(vc.NAMES) == 33 and len(vc.CORE_16) == 16 and len(vc.MOVEMENTS) == 22
    for prefix in ("eyeBlink", "eyeLook", "jaw", "eyeSquint", "eyeWide"):
        assert not any(n.startswith(prefix) for n in vc.NAMES)
    assert {m.key for m in vc.CORE_MOVEMENTS} == {"browDown", "browInnerUp", "browOuterUp", "cheekPuff", "mouthSmile",
                                                  "mouthFrown", "mouthPucker", "mouthFunnel", "mouthStretch",
                                                  "noseSneer"}
    for m in vc.MOVEMENTS:
        assert all(ord(ch) < 256 for ch in m.label)  # the panel font is Latin-1
        if m.paired:
            assert m.names == (m.key + "Left", m.key + "Right")
    assert "mouthLeft" in vc.NAMES and not vc.MOVEMENT_OF["mouthLeft"].paired  # a whole-mouth move, not a side


def test_masks_keep_a_smile_out_of_the_brows_and_split_the_sides():
    C, _T = canonical.load()
    smile = pf.mask("mouthSmileLeft") + pf.mask("mouthSmileRight")
    brow = pf.mask("browDownLeft") + pf.mask("browDownRight")
    codes = gap.point_regions()
    brows = np.isin(codes, [gap.REGIONS.index("brow_R"), gap.REGIONS.index("brow_L"),
                            gap.REGIONS.index("forehead")])
    assert smile[brows].max() == 0.0
    assert brow[brows].min() > 0.99
    lips = np.isin(codes, [gap.REGIONS.index("lip_upper"), gap.REGIONS.index("lip_lower")])
    assert brow[lips].max() == 0.0
    # the two sides sum to the unsided mask, and each side is (almost) zero on the other side
    full = pf.mask("mouthSmileLeft") / np.maximum(pf.side_weight(C[:, 0], "L"), 1e-12)
    assert np.allclose(smile[C[:, 0] > 1], full[C[:, 0] > 1])
    assert pf.mask("mouthSmileLeft")[C[:, 0] < -0.5].max() == 0.0
    assert pf.mask("mouthSmileRight")[C[:, 0] > 0.5].max() == 0.0
    assert np.allclose(pf.side_weight(C[:, 0], "L") + pf.side_weight(C[:, 0], "R"), 1.0)


# -- the profile ------------------------------------------------------------------------------------------------------


def test_the_profile_measures_the_rom_shapes_relative_to_the_neutral(rom):
    _tmp, _path, plan, asset, prof = rom
    F = ps.fields()
    assert prof.picked() == vc.NAMES
    assert abs(prof.depth_k - 1.0) < 1e-3
    from mirai.face_retarget import source as mf

    C, _T = canonical.load()
    assert np.abs(mf.align_to(prof.neutral.astype(np.float64), C) - C).max() < 1e-3  # the canonical face back
    for m in vc.MOVEMENTS:
        performed = sum(F[vc.INDEX[n]] for n in m.names)  # both sides at once in the ROM take
        for n in m.names:
            expected = pf.fill_lid_margins(performed) * pf.mask(n)[:, None]  # the pick's own lids never ride along
            assert np.linalg.norm(prof.shapes[vc.INDEX[n]] - expected) < 0.02 * np.linalg.norm(expected), n
    assert prof.noise.max() < 1e-3  # a noise-free synthetic neutral


def test_unsplit_pairs_use_their_own_frames_and_unpicked_names_stay_zero(rom):
    _tmp, _path, plan, asset, _prof = rom
    d = pf.Draft().with_neutral(0, 9).with_split("mouthSmile", False)
    d = d.with_pick("mouthSmile", plan["mouthSmile"], side="L").with_pick("mouthSmile", plan["mouthFrown"], side="R")
    prof = pf.build(d, asset)
    assert prof.picked() == ("mouthSmileLeft", "mouthSmileRight")
    F = ps.fields()
    frown = F[vc.INDEX["mouthFrownLeft"]] + F[vc.INDEX["mouthFrownRight"]]
    assert np.abs(prof.shapes[vc.INDEX["mouthSmileRight"]] - frown * pf.mask("mouthSmileRight")[:, None]).max() < 2e-3
    assert not prof.shapes[vc.INDEX["browInnerUp"]].any()
    assert prof.meta["expressions"]["mouthSmileLeft"]["split"] is False
    back = prof.draft()
    assert back == d


def test_the_draft_split_and_picks_behave(rom):
    d = pf.Draft().with_pick("mouthSmile", 40, pf.SUGGESTED)
    assert d.pick("mouthSmileLeft") == d.pick("mouthSmileRight") == (40, pf.SUGGESTED)
    d2 = d.with_split("mouthSmile", False).with_pick("mouthSmile", 41, side="R")
    assert d2.pick("mouthSmileLeft") == (40, pf.SUGGESTED) and d2.pick("mouthSmileRight") == (41, pf.ARTIST)
    d3 = d2.with_split("mouthSmile", True)
    assert d3.pick("mouthSmileRight") == (40, pf.SUGGESTED)  # one frame for both again: the left one
    assert d3.with_pick("mouthSmile", None).pick("mouthSmileLeft") is None
    assert pf.Draft().with_neutral(9, 3).neutral == (3, 9)


def test_the_content_hash_ignores_meta_and_the_file_round_trips(rom, tmp_path):
    _tmp, _path, _plan, _asset, prof = rom
    path = pf.save(prof, tmp_path / pf.safe_file_name("Manu: Test / 1"))
    assert path.name == "Manu_Test_1.performer.npz"
    back = pf.load(path)
    assert back.content_sha256 == prof.content_sha256
    assert np.array_equal(back.shapes, prof.shapes) and np.array_equal(back.neutral, prof.neutral)
    assert back.meta["schema"] == pf.SCHEMA and back.meta["vocabulary"] == vc.VOCABULARY_ID
    # a re-save with another date and an unknown key keeps the hash and the key
    meta = dict(back.meta, changed="2030-01-01", future_key={"x": 1})
    again = pf.PerformerProfile(meta, back.neutral, back.shapes, back.masks, back.noise)
    assert again.content_sha256 == prof.content_sha256
    path2 = pf.save(again, tmp_path / "b.performer.npz")
    assert pf.load(path2).meta["future_key"] == {"x": 1}
    changed = pf.PerformerProfile(meta, back.neutral, back.shapes * 1.01, back.masks, back.noise)
    assert changed.content_sha256 != prof.content_sha256


def test_profile_files_mirai_does_not_trust_are_refused(rom, tmp_path):
    _tmp, _path, _plan, _asset, prof = rom
    good = pf.save(prof, tmp_path / "good.performer.npz")
    with np.load(good) as z:
        arrays = {k: z[k] for k in z.files}

    def write(name, **change):
        a = dict(arrays, **change)
        p = tmp_path / name
        np.savez(p, **a)
        return p

    meta = json.loads(bytes(arrays["meta_json"]).decode())
    cases = {
        "nicht gefunden": tmp_path / "missing.performer.npz",
        "Version 2": write("v2.npz", meta_json=np.frombuffer(json.dumps(dict(meta, schema="mirai-performer/2"))
                                                             .encode(), np.uint8)),
        "Vokabular": write("voc.npz", meta_json=np.frombuffer(json.dumps(dict(meta, vocabulary="x/1")).encode(),
                                                               np.uint8)),
        "Form": write("shape.npz", shapes=arrays["shapes"][:10]),
        "ungültige": write("nan.npz", noise=np.full(468, np.nan, np.float32)),
    }
    for words, path in cases.items():
        with pytest.raises(pf.ProfileError, match=words):
            pf.load(path)


def test_a_draft_without_neutral_or_a_take_without_matrices_is_refused(rom, tmp_path):
    _tmp, _path, plan, asset, _prof = rom
    with pytest.raises(pf.ProfileError, match="neutralen Bereich"):
        pf.build(pf.Draft().with_pick("mouthSmile", plan["mouthSmile"]), asset)
    C, _T = canonical.load()
    bare = load_face_mesh(ps.write_take(tmp_path / "bare.facemesh.npz", [C] * 4, with_matrix=False))
    with pytest.raises(prep.PrepError, match="Kopfmatrizen"):
        pf.build(pf.Draft().with_neutral(0, 3), bare)


# -- the solve ----------------------------------------------------------------------------------------------------------


def test_the_bounded_solve_recovers_known_weights_through_projection_and_head_motion(rom, tmp_path):
    _tmp, _path, _plan, _asset, prof = rom
    rng = np.random.default_rng(3)
    W = rng.uniform(0, 1, (40, 33)) * (rng.uniform(size=(40, 33)) < 0.3)
    poses = [(12 * math.sin(i / 7), 6 * math.cos(i / 9), 3.0) for i in range(40)]
    take = _take_from(prof, W, tmp_path, poses=poses)
    X = _residuals(take, prof)
    s = Solver(prof.neutral, prof.shapes, vc.NAMES, Settings())
    got = s.solve(X)
    assert got.shape == (40, 33)
    assert np.abs(got - W).mean() < 0.03
    assert got.min() >= 0.0 and got.max() <= 1.2
    g = gap.region_gaps(X, s.rebuild(got), prof.noise, prof.neutral)
    b = gap.bins(g)
    # explained: the perspective round trip is not exactly linear (≈0.05 cm on 0.4 cm fields), so a few cells may
    # reach yellow, none red
    assert b.max() < gap.RED and (b == gap.GREEN).mean() > 0.95
    ridge = Solver(prof.neutral, prof.shapes, vc.NAMES, Settings(bounded=False)).solve(X)
    assert np.abs(ridge - W).mean() < 0.05
    # one frame alone gives the same answer as the batch
    assert np.allclose(s.solve(X[5]), got[5], atol=1e-9)


def test_the_core_set_explains_core_motion_and_flags_what_it_lacks(rom, tmp_path):
    _tmp, _path, _plan, _asset, prof = rom
    W = np.zeros((2, 33))
    W[0, vc.INDEX["mouthSmileLeft"]] = W[0, vc.INDEX["mouthSmileRight"]] = 0.7
    W[1, vc.INDEX["mouthRollLower"]] = 1.0  # not in the 16
    X = _residuals(_take_from(prof, W, tmp_path, "core"), prof)
    s16 = Solver(prof.neutral, prof.shapes, vc.CORE_16, Settings())
    w = s16.solve(X)
    assert abs(w[0, list(vc.CORE_16).index("mouthSmileLeft")] - 0.7) < 0.03
    g = gap.region_gaps(X, s16.rebuild(w), prof.noise, prof.neutral)
    assert gap.bins(g[0]).max() == gap.GREEN
    lip = gap.REGIONS.index("lip_lower")
    assert g[1, lip] > gap.RED_AT  # the rolled lower lip is not explained by the 16: red there
    code, value = gap.worst(g[1])
    assert value == g[1].max() and gap.bins(value) == gap.RED


def test_the_prior_pulls_towards_the_scores_only_where_a_frame_has_them(rom, tmp_path):
    _tmp, _path, _plan, _asset, prof = rom
    W = np.zeros((2, 33))
    W[:, vc.INDEX["cheekPuff"]] = 0.5
    X = _residuals(_take_from(prof, W, tmp_path, "prior"), prof)
    P = np.full((2, 33), np.nan)
    P[0] = 0.0
    P[0, vc.INDEX["cheekPuff"]] = 1.0
    plain = Solver(prof.neutral, prof.shapes, vc.NAMES, Settings()).solve(X)
    helped = Solver(prof.neutral, prof.shapes, vc.NAMES, Settings(prior=True, prior_rel=1.0)).solve(X, P)
    i = vc.INDEX["cheekPuff"]
    assert helped[0, i] > plain[0, i] + 0.1
    assert np.allclose(helped[1], plain[1])  # no score in frame 1: no pull


def test_a_pure_jaw_opening_is_removed_before_the_solve(rom, tmp_path):
    _tmp, _path, _plan, _asset, prof = rom
    take = _take_from(prof, np.zeros((3, 33)), tmp_path, "jaw", jaw=[0.0, 8.0, 15.0])
    fr = [prep.frame(take.points[r], take.matrix[r], take.resolution, prof.depth_k, prof.neutral) for r in range(3)]
    assert fr[0].jaw_deg == pytest.approx(0.0, abs=0.2) and fr[2].jaw_deg > 8.0
    raw = np.abs(fr[2].aligned - prof.neutral).max()
    left = np.abs(fr[2].residual - prof.neutral).max()
    assert left < 0.5 * raw  # most of the rigid jaw motion goes to the jaw control, not into the expressions


# -- the filter ---------------------------------------------------------------------------------------------------------


def test_the_offline_filter_reduces_jitter_without_lag_and_never_crosses_a_lost_face():
    rng = np.random.default_rng(0)
    n = 120
    t = np.arange(n) * (1000.0 / 30.0)
    truth = np.zeros((n, 2, 3))
    truth[:, 0, 0] = 0.5 + 0.1 * np.sin(np.arange(n) / 10.0 + 0.5)
    truth[:, 1, 1] = 0.5
    noisy = truth + rng.normal(scale=0.002, size=truth.shape)
    face = np.ones(n, bool)
    face[60] = False
    noisy[60] = np.nan
    seen = []
    out = one_euro.filter_take(noisy.astype(np.float32), t, face, (640, 480), 33.333, progress=seen.append)
    assert seen[-1] == 1.0 and seen == sorted(seen)  # the panel's „glättet ... %“
    ok = face.copy()
    err_in = np.abs(noisy[ok] - truth[ok]).mean()
    err_out = np.abs(out[ok] - truth[ok]).mean()
    assert err_out < 0.7 * err_in
    assert np.isnan(out[60]).all()  # a frame without a face stays as it was
    # no lag: the filtered sine crosses its mean where the truth does (within one frame)
    x = out[:55, 0, 0] - 0.5
    crossing = np.nonzero(np.diff(np.sign(x)))[0]
    truth_x = truth[:55, 0, 0] - 0.5
    truth_crossing = np.nonzero(np.diff(np.sign(truth_x)))[0]
    assert len(crossing) and abs(int(crossing[0]) - int(truth_crossing[0])) <= 1


# -- scores ----------------------------------------------------------------------------------------------------------------


def test_scores_come_from_the_csv_beside_the_take_and_are_optional(rom, tmp_path):
    _tmp, path, plan, asset, _prof = rom
    s = sc.read_scores(path, asset.frame)
    assert s.shape == (asset.frames, 33)
    smile = s[:, vc.INDEX["mouthSmileLeft"]]
    assert int(np.nanargmax(smile)) == plan["mouthSmile"]
    C, _T = canonical.load()
    alone = ps.write_take(tmp_path / "alone.facemesh.npz", [C] * 3)
    assert sc.read_scores(alone, np.arange(3)) is None
    assert sc.csv_path_for(tmp_path / "x.facemesh.npz").name == "x.csv"


# -- Manu's Praxistest 2026-12-27: the mouth opened on a sneer, the rebuilt face jerked ----------------------------------


def test_every_mask_moves_both_lips_alike():
    up, lo = (list(v) for v in zip(*LIP_PAIRS))
    for n in vc.NAMES:
        m = pf.mask(n)
        assert np.abs(m[up] - m[lo]).max() < 1e-9, n


def test_a_sneer_with_closed_lips_stays_closed_in_the_rebuild(tmp_path):
    F = ps.fields()
    closed = ps.closed_sneer()
    F[vc.INDEX["noseSneerLeft"]] = F[vc.INDEX["noseSneerRight"]] = 0.5 * closed  # performed: both sides together
    path, plan = ps.rom_take(tmp_path, F=F)
    asset = load_face_mesh(path)
    prof = pf.build(ps.picked_draft(plan), asset)
    N = prof.neutral.astype(np.float64)
    sneer = prof.shapes[vc.INDEX["noseSneerLeft"]] + prof.shapes[vc.INDEX["noseSneerRight"]]
    assert np.abs(sneer[:, 1]).max() > 0.25  # the nose and both lips went up ...
    assert np.abs(ps.lip_gaps(N + sneer) - ps.lip_gaps(N)).max() < 0.02  # ... and the lips stayed closed
    face = N + sneer + 0.4 * prof.shapes[vc.INDEX["mouthSmileLeft"]]
    take = load_face_mesh(ps.write_take(tmp_path / "sneer.facemesh.npz", [face], [(8.0, -4.0, 2.0)]))
    X = _residuals(take, prof)[0]
    s = Solver(prof.neutral, prof.shapes, vc.CORE_16, Settings())  # „Satz 16“, Manu's default
    rebuilt = s.rebuild(s.solve(X))
    assert np.abs(ps.lip_gaps(rebuilt) - ps.lip_gaps(X)).max() < 0.03


def test_the_lip_gap_term_keeps_a_closed_mouth_closed():
    """Two shapes explain a nose motion: one opens the mouth, the other moves the nose only partly. Unweighted, the
    nine lip pairs lose against the nose; with the gap term the mouth stays as tracked."""
    C, _T = canonical.load()
    C = C[:468].astype(np.float64)
    nose = np.zeros((468, 3))
    near = np.linalg.norm(C[:, :2] - C[4, :2], axis=1) < 2.5
    nose[near, 1] = 0.3
    up = [u for u, _ in LIP_PAIRS]
    lo = [b for _, b in LIP_PAIRS]
    nose[up + lo] = 0.0
    opens = nose.copy()
    opens[up, 1] = 0.3  # the upper lip goes, the lower stays: the mouth opens 3 mm
    partial = 0.6 * nose
    shapes = np.zeros((33, 468, 3))
    names = ("mouthUpperUpLeft", "noseSneerLeft")
    shapes[vc.INDEX[names[0]]], shapes[vc.INDEX[names[1]]] = opens, partial
    x = C + nose  # the nose moves, the mouth stays closed
    for beta, closed in ((0.0, False), (sv.LIP_GAP_WEIGHT, True)):
        s = Solver(C, shapes, names, Settings(lip_gap=beta))
        gap_change = np.abs(ps.lip_gaps(s.rebuild(s.solve(x))) - ps.lip_gaps(C)).max()
        assert (gap_change < 0.05) == closed, (beta, gap_change)


def test_the_bounded_solve_is_exact():
    rng = np.random.default_rng(3)
    for t in range(200):
        K = int(rng.integers(1, 34))
        A = rng.normal(size=(K, K)) @ np.diag(np.exp(rng.normal(0, 2, K)))
        H = A @ A.T + 1e-3 * np.trace(A @ A.T) / K * np.eye(K)  # as conditioned as λ = 1e-3 lets it be
        c = rng.normal(size=K) * np.abs(np.diag(H))
        w = sv.box_qp(H, c, 0.0, 1.2, rng.uniform(0, 1.2, K) if t % 2 else None)
        assert w.min() >= 0.0 and w.max() <= 1.2
        g = H @ w - c  # the KKT conditions: zero gradient inside, pointing outward at a bound
        r = np.where(w <= 0.0, np.minimum(g, 0.0), np.where(w >= 1.2, np.maximum(g, 0.0), g))
        assert np.abs(r).max() <= 1e-9 * np.abs(c).max()


def test_a_smooth_take_gives_smooth_weights(rom, tmp_path):
    _tmp, _path, _plan, _asset, prof = rom
    rng = np.random.default_rng(5)
    a, b = (rng.uniform(0, 1, 33) * (rng.uniform(size=33) < 0.4) for _ in range(2))
    s_ = np.linspace(0.0, 1.0, 30)[:, None]
    W = (1 - s_) * a + s_ * b
    X = prof.neutral[None] + np.tensordot(W, prof.shapes.astype(np.float64), 1)
    got = Solver(prof.neutral, prof.shapes, vc.NAMES, Settings()).solve(X)
    step = np.abs(np.diff(W, axis=0)).max()
    assert np.abs(np.diff(got, axis=0)).max() < 3 * step  # no frame jumps more than the input moves


# -- Manu's Praxistest 2026-12-27: 95 % of the frames red although the motion looked well caught ------------------------


@pytest.fixture(scope="module")
def noisy_rom(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("noisy")
    path, plan = ps.rom_take(tmp, noise_cm=0.03, hold=9)  # 0.3 mm per coordinate, about MediaPipe's at rest
    prof = pf.build(ps.picked_draft(plan), load_face_mesh(path))
    return tmp, prof


def _noisy_take(prof, W, tmp, name, extra=None, seed=2):
    rng = np.random.default_rng(seed)
    F = ps.fields()
    faces = [prof.neutral + np.tensordot(w, F, 1) + rng.normal(0, 0.03, (468, 3)) for w in W]
    if extra is not None:
        faces = [f + e for f, e in zip(faces, extra)]
    return _residuals(load_face_mesh(ps.write_take(tmp / f"{name}.facemesh.npz", faces)), prof)


def _core_weights(T=60, seed=2):
    rng = np.random.default_rng(seed)
    core = np.isin(vc.NAMES, vc.CORE_16)
    t = np.arange(T)[:, None]
    return np.clip(0.6 + 0.6 * np.sin(t / rng.uniform(4, 15, 33) + rng.uniform(0, 6, 33)), 0, 1) * core * \
        (rng.uniform(size=33) < 0.6)


def test_a_pick_averages_the_frames_its_pose_holds(noisy_rom):
    _tmp, prof = noisy_rom
    assert prof.meta["build"] == pf.BUILD
    assert all(e["frames_averaged"] == 2 * pf.HOLD_FRAMES + 1 for e in prof.meta["expressions"].values()), \
        "a 9-frame hold gives the pick 3 neighbours each side"
    F = ps.fields()
    i = vc.INDEX["mouthSmileLeft"]
    expected = pf.fill_lid_margins(F[i] + F[vc.INDEX["mouthSmileRight"]]) * pf.mask("mouthSmileLeft")[:, None]
    err = np.sqrt((((prof.shapes[i] - expected) * (pf.mask("mouthSmileLeft") > 0.99)[:, None]) ** 2).sum(1).mean())
    assert err < 0.03  # one noisy frame alone: ≈ 0.05 cm rms


def test_explained_motion_under_tracking_noise_reads_green(noisy_rom):
    tmp, prof = noisy_rom
    X = _noisy_take(prof, _core_weights(), tmp, "explained")
    s = Solver(prof.neutral, prof.shapes, vc.CORE_16, Settings())
    b = gap.bins(gap.region_gaps(X, s.rebuild(s.solve(X)), prof.noise, prof.neutral)).max(1)
    assert (b == gap.GREEN).mean() > 0.7 and (b == gap.RED).mean() < 0.05


def test_motion_the_set_lacks_reads_red_where_it_happens(noisy_rom):
    tmp, prof = noisy_rom
    W = _core_weights()
    W[:, vc.INDEX["mouthRollLower"]] = 1.0  # not in the 16
    X = _noisy_take(prof, W, tmp, "lacking")
    s = Solver(prof.neutral, prof.shapes, vc.CORE_16, Settings())
    g = gap.region_gaps(X, s.rebuild(s.solve(X)), prof.noise, prof.neutral)
    assert (gap.bins(g).max(1) == gap.RED).all()
    assert np.median(g[:, gap.REGIONS.index("lip_lower")]) > gap.RED_AT * 0.8


def test_the_lid_margins_do_not_count(noisy_rom):
    _tmp, prof = noisy_rom
    N = prof.neutral.astype(np.float64)
    blink = N.copy()
    blink[prep.lid_margin_points(), 1] -= 0.8  # the lids closed: their own path, not the performer set's
    assert gap.region_gaps(blink, N, prof.noise, N).max() == 0.0


def test_kopf_nachfuehren_takes_a_drifting_depth_out_of_a_neutral_face(noisy_rom, tmp_path):
    """Manu's ROM take was red at the forehead, brows and lids wherever the face was neutral but away from the
    neutral range. A depth that drifts by ±6 % (MediaPipe's z is relative) gives that picture; the head terms take
    it out and read no expression into it (at ±15 % a third of the frames stays red: the linear terms reach so far)."""
    _tmp, prof = noisy_rom
    N = prof.neutral.astype(np.float64)
    c = N.mean(0)
    rng = np.random.default_rng(4)
    faces = []
    for i in range(40):
        P = N.copy()
        P[:, 2] = c[2] + (P[:, 2] - c[2]) * (1.0 + 0.06 * math.sin(i / 6.0))
        faces.append(P + rng.normal(0, 0.03, P.shape))
    poses = [(10 * math.sin(i / 15), 5 * math.cos(i / 11), 0.0) for i in range(40)]
    X = _residuals(load_face_mesh(ps.write_take(tmp_path / "drift.facemesh.npz", faces, poses)), prof)
    red = {}
    for pose in (False, True):
        s = Solver(prof.neutral, prof.shapes, vc.NAMES, Settings(pose=pose))
        w, rebuilt = s.fit(X)
        red[pose] = (gap.bins(gap.region_gaps(X, rebuilt, prof.noise, prof.neutral)).max(1) == gap.RED).mean()
        if pose:
            assert w.mean() < 0.03  # no expression read into it (single noise-fitted weights aside)
    # the frames still red are the jaw split reading the drift as 1-2° of jaw (chin, jaw): 1 of 40 with Face Mapping's
    # anchors, 3 of 40 since the forehead anchors count only where they fit (`prep._align`, 2026-12-27)
    assert red[False] > 0.5 and red[True] < 0.1


def test_the_head_terms_change_nothing_on_a_take_without_head_error(rom, tmp_path):
    _tmp, _path, _plan, _asset, prof = rom
    rng = np.random.default_rng(3)
    W = rng.uniform(0, 1, (20, 33)) * (rng.uniform(size=(20, 33)) < 0.3)
    X = _residuals(_take_from(prof, W, tmp_path, "nohead"), prof)
    on = Solver(prof.neutral, prof.shapes, vc.NAMES, Settings(pose=True)).solve(X)
    off = Solver(prof.neutral, prof.shapes, vc.NAMES, Settings(pose=False)).solve(X)
    assert np.abs(on - W).mean() < 0.03 and np.abs(on - off).mean() < 0.02


def test_the_lids_are_coloured_but_never_the_worst_region():
    g = np.zeros(len(gap.REGIONS))
    g[gap.REGIONS.index("lid_upper_R")] = 3.0  # a blink: the lid controls' job
    g[gap.REGIONS.index("cheek_L")] = 0.3
    code, value = gap.worst(g)
    assert gap.REGIONS[int(code)] == "cheek_L" and value == pytest.approx(0.3)
    assert gap.point_bins(g)[gap.point_regions() == gap.REGIONS.index("lid_upper_R")].max() == gap.RED


def _tilted_lower_lip(tmp, alpha=0.1):
    """A ROM take and a take where the tracker tilts the face's depth with the lower lip, as if the head nodded
    (Manu's Praxistest 2026-12-27: lower lip down reads as a slight head-down, the forehead and brows go red)."""
    C, _T = ps.canon()
    c = C.mean(0)

    def tilt(P, a):
        P = P.copy()
        P[:, 2] += alpha * a * (P[:, 1] - c[1])
        return P

    path, plan = ps.rom_take(tmp, noise_cm=0.03, hold=9,
                             warp=lambda key, P: tilt(P, 1.0) if key == "mouthLowerDown" else P)
    prof = pf.build(ps.picked_draft(plan), load_face_mesh(path))
    F = ps.fields()
    D = F[vc.INDEX["mouthLowerDownLeft"]] + F[vc.INDEX["mouthLowerDownRight"]]
    a = np.clip(np.sin(np.arange(60) / 8.0), 0, 1)
    rng = np.random.default_rng(2)
    faces = [tilt(C + w * D, w) + rng.normal(0, 0.03, C.shape) for w in a]
    return prof, _residuals(load_face_mesh(ps.write_take(tmp / "tilted.facemesh.npz", faces)), prof), a


def test_mitbewegung_brings_the_trackers_own_tilt_along_with_the_expression(tmp_path):
    prof, X, a = _tilted_lower_lip(tmp_path)
    lower = [vc.INDEX["mouthLowerDownLeft"], vc.INDEX["mouthLowerDownRight"]]
    forehead = gap.REGIONS.index("forehead")
    res = {}
    for carry in (False, True):
        s = Solver(prof.neutral, prof.solve_shapes(carry), vc.NAMES, Settings(carry=carry))
        w, rebuilt = s.fit(X)
        g = gap.region_gaps(X, rebuilt, prof.noise, prof.neutral)
        res[carry] = ((gap.bins(g).max(1) == gap.RED).mean(), np.percentile(g[:, forehead], 90),
                      np.abs(w[:, lower].mean(1) - a).mean())
    assert res[False][0] > 0.25 and res[False][1] > gap.RED_AT  # the forehead red, as Manu saw it
    assert res[True][0] < 0.08 and res[True][1] < gap.YELLOW_AT
    assert res[True][2] < 0.05  # and the lower lip is read at its own strength


def test_mitbewegung_stays_outside_the_mask_and_is_small_on_a_clean_rom(noisy_rom, tmp_path):
    _tmp, prof = noisy_rom
    assert prof.carry is not None
    i = vc.INDEX["mouthLowerDownLeft"]
    inside = pf.movement_mask("mouthLowerDown") > 0.99
    assert np.abs(prof.carry[i][inside]).max() < 1e-6
    rms = np.sqrt((prof.carry ** 2).sum(-1).mean(-1))
    assert rms.max() < 0.02  # tracking noise alone leaves a fraction of a millimetre
    tilted, _X, _a = _tilted_lower_lip(tmp_path)
    j = vc.INDEX["mouthLowerDownLeft"]
    assert np.sqrt((tilted.carry[j] ** 2).sum(-1).mean()) > 5 * rms.max()
    path = pf.save(tilted, tmp_path / "t.performer.npz")
    back = pf.load(path)
    assert np.allclose(back.carry, tilted.carry) and np.allclose(back.solve_shapes(False), tilted.shapes)


def test_raised_brows_do_not_tip_the_head(rom, tmp_path):
    """Manu 2026-12-27: „Der Kopf scheint immer noch leicht nach vorn zu kippen auch zB bei Brauen hoch“. Raised brows
    lift the forehead skin, and with it the forehead points among Face Mapping's anchors (`source.STABLE`); the
    performer's alignment counts them only where they stay put (`prep._align`), so nothing below the brows moves."""
    _tmp, _path, _plan, _asset, prof = rom
    pr = gap.point_regions()
    up = np.isin(pr, [gap.REGIONS.index(n) for n in ("forehead", "brow_L", "brow_R")])
    assert set(prep.FOREHEAD_ANCHORS) <= set(np.flatnonzero(up)) and not set(prep.ANCHORS) & set(np.flatnonzero(up))
    C, _T = ps.canon()
    P = C.copy()
    top, brows = C[10, 1], C[[105, 334], 1].mean()
    P[:, 1] += 0.3 * np.clip((top - C[:, 1]) / (top - brows), 0.0, 1.0) * up  # most at the brows, none at the hairline
    asset = load_face_mesh(ps.write_take(tmp_path / "brows.facemesh.npz", [P], [(8.0, -4.0, 2.0)]))
    X = _residuals(asset, prof)[0] - prof.neutral
    below = np.isin(pr, [gap.REGIONS.index(n) for n in ("chin", "lip_upper", "lip_lower", "nose")])
    assert np.abs(X[below]).max() < 0.01  # 0.1 mm; Face Mapping's anchors move the chin 0.7 mm
    assert np.abs((mf.align_to(P, C) - C)[152]).max() > 0.05  # the old anchors do tip it
