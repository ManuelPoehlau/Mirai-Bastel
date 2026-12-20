"""Spike checks (research code, run only when named):  python -m pytest experiments/face_retargeting_spike/tests -q

Synthetic data and Git assets only. The slow end-to-end check builds the Gollum character setup (~15 s)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import geometry as G  # noqa: E402
import jaw  # noqa: E402
import mediapipe_face as mf  # noqa: E402
import mirai_io as io  # noqa: E402
import transfer as tr  # noqa: E402

MODEL = HERE.parent / "face_tracking_mediapipe" / "models" / "face_landmarker.task"
needs_model = pytest.mark.skipif(not MODEL.exists(), reason="face_landmarker.task not downloaded (README)")


def _rot(yaw, pitch, roll):
    cy, sy, cp, sp, cr, sr = (f(math.radians(a)) for a in (yaw, pitch, roll) for f in (math.cos, math.sin))
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
    Rz = np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]])
    return Ry @ Rx @ Rz


def test_similarity_recovers_a_known_transform():
    rng = np.random.default_rng(0)
    A = rng.normal(size=(50, 3))
    R = _rot(20, -10, 5)
    B = 1.7 * A @ R.T + np.array([1.0, -2.0, 0.5])
    s, R2, t = mf.similarity(A, B)
    assert abs(s - 1.7) < 1e-9 and np.allclose(R2, R) and np.allclose(mf.apply((s, R2, t), A), B)


def test_rigid_motion_has_rotation_gradients():
    rng = np.random.default_rng(1)
    V = rng.normal(size=(30, 3))
    T = np.array([[i, i + 1, i + 2] for i in range(0, 27)])
    R = _rot(30, 10, -20)
    Q = G.deformation_gradients(V, V @ R.T + 3.0, T)
    assert np.allclose(Q, R[None], atol=1e-9)


@needs_model
def test_unproject_inverts_the_synthetic_capture():
    C = mf.canonical(MODEL)
    pts, M = mf.capture(C, yaw=15, pitch=-8, roll=5, distance=40.0, z_gain=0.78)
    P = mf.unproject(pts, (640, 480), M, 600.0, 1 / 0.78, C)
    assert np.sqrt(((mf.align_to(P, C, scale=False) - C) ** 2).sum(1).mean()) < 0.02  # cm (float32 points)
    k = mf.calibrate_depth(pts, (640, 480), M, 600.0, C, C)
    assert abs(k - 1 / 0.78) < 0.02


@needs_model
def test_jaw_angle_is_recovered():
    C = mf.canonical(MODEL)
    S = mf.expression(C, "stretched")
    angle, _, _ = jaw.estimate(C, S, jaw.mandible_landmarks(C, mf.topology()))
    assert abs(angle - 14.0) < 0.6


def test_eye_guard_pushes_lids_out_and_leaves_the_rest():
    c, r = np.zeros(3), 1.0
    V0 = np.array([[0, 0, 1.2], [0, 0, 0.9], [0, 0, 3.0]], dtype=float)  # outside, inside at rest, far away
    X = np.array([[0, 0, 0.8], [0, 0, 0.7], [0, 0, 0.1]], dtype=float)
    out = tr.eye_guard(V0, X, [("eye", c, r)])
    assert np.linalg.norm(out[0]) >= 1.0 - 1e-9  # was outside: stays outside
    assert np.linalg.norm(out[1]) >= 0.9 - 1e-9  # was inside (socket lining): no deeper
    assert np.allclose(out[2], X[2])  # beyond the eye's reach: untouched


def test_scene_copy_refuses_the_production_scenes_folder(tmp_path):
    info = io.load_scene(io.SCENES / "Gollum_Head_09_angry_test.mirai.json")
    tm = io.target_mesh(info, 9)
    with pytest.raises(ValueError):
        io.write_scene_copy(info, tm, {}, io.SCENES / "x.mirai.json")


@needs_model
def test_gollum_identity_and_scene_copy(tmp_path):
    """End to end on the Git scene: no deformation in -> no deformation out; the copy loads with Mirai's reader and
    carries the new morph target with the right offsets."""
    import run_spike as rs

    C = mf.canonical(MODEL)
    ch = rs.Character(rs.DEFAULT_SCENE, rs.DEFAULT_OBJECT, C, log=lambda *_: None)
    for m in ("rbf", "dense", "dt", "dt_local"):
        assert np.abs(ch.plain(m, C, C) - ch.tm.V).max() < 1e-9
    d = np.zeros_like(ch.tm.V)
    d[ch.mk["rows"]["nose_tip"]] = (0.0, 0.01, 0.0)
    out = io.write_scene_copy(ch.info, ch.tm, {"spike test": d}, tmp_path / "copy.mirai.json")
    info2 = io.load_scene(out)
    tm2 = io.target_mesh(info2, rs.DEFAULT_OBJECT)
    assert "spike test" in tm2.morphs
    assert np.allclose(tm2.morphs["spike test"], d)


@needs_model
def test_jaw_participation_never_amplifies():
    """Points that rode on the jaw lose their jaw motion; points that stayed are not thrown back (the bug that
    pulled Gollum's lower lip to the chin on Manu's take, research doc §6.3)."""
    C = mf.canonical(MODEL)
    T = mf.topology()
    S = mf.expression(C, "stretched", jaw_deg=25.0)
    angle, R, t = jaw.estimate(C, S, jaw.mandible_landmarks(C, T))
    w = jaw.participation(C, S, R, t, T)
    assert w[mf.LOWER_LIP_IN] > 0.9 and w[mf.CHIN_FRONT] > 0.9 and w[mf.UPPER_LIP_IN] < 0.05
    r = jaw.remove(S, R, t, w) - C
    d = S - C
    assert (np.linalg.norm(r, axis=1) <= np.linalg.norm(d, axis=1) + 1e-9).all()
