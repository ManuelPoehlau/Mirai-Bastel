"""AD-051 §12 "Equivalence (oracle)": the promoted `src/mirai/face_retarget/` reproduces this spike on Head_09 object 9
with the synthetic Stretched / Compressed - residual max |Δ| ≤ 1e-9 r, jaw fraction equal - before any extension is
switched on (the 29 rule markers as vertex anchors), and the neutral identity holds with the quick and the full path.

Lives here, not in `tests/`: `tests/` never imports `experiments/` (the spike is the oracle, it stays unchanged). Run
only when named (~40 s): ``python -m pytest experiments/face_retargeting_spike/tests/test_promotion_equivalence.py -q``.
Without the git-ignored `face_landmarker.task` the spike runs on the vendored canonical arrays (checked equal to the
model's when it is present)."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

import features as ft  # noqa: E402
import mediapipe_face as mf  # noqa: E402
import run_spike as rs  # noqa: E402

from mirai.face_retarget import canonical, retargeter as rt, target as tg  # noqa: E402

MODEL = HERE.parent / "face_tracking_mediapipe" / "models" / "face_landmarker.task"
TOL_R = 1e-9


@pytest.fixture(scope="module")
def both():
    C2, T2 = canonical.load()
    if MODEL.exists():
        C = mf.canonical(MODEL)
        assert np.array_equal(C, C2), "the vendored canonical face differs from the model's"
    else:
        C = np.array(C2)
    assert np.array_equal(mf.topology(), T2)
    ch = rs.Character(rs.DEFAULT_SCENE, rs.DEFAULT_OBJECT, C, log=lambda *_: None)
    ta = tg.target_arrays(ch.tm.vids, ch.tm.V, ch.tm.faces, ch.eyes, ch.jaw_info["open_degrees"])
    prop = rt.propose(ta)
    pts = tuple(rt.Pair(lm, (prop["rows"][n],), (1.0,)) for n, lm in ft.MARKER_MAP.items())
    corners = tuple((n, (prop["rows"][n],), (1.0,)) for n in
                    ("eye_in_R", "eye_out_R", "eye_in_L", "eye_out_L", "mouth_R", "mouth_L"))
    pairs = rt.PairSet(pts, corners)
    d = rt.build(ta, C2, T2, pairs, rt.Algorithm(), proposal=prop)
    return ch, ta, prop, pairs, d, C2


def test_target_arrays_and_proposer_equal_the_spike(both):
    ch, ta, prop, _pairs, _d, _C = both
    assert np.array_equal(ta.T, ch.tm.T) and np.array_equal(ta.tri_face, ch.tm.tri_face)
    assert prop["rows"] == ch.mk["rows"]
    assert np.array_equal(prop["outer"], ch.mk["outer"])


def test_fit_and_correspondence_equal_the_spike(both):
    ch, _ta, _prop, _pairs, d, _C = both
    assert np.array_equal(d.fit.S_fit, ch.fit.S_fit)
    assert np.array_equal(d.corr.v_weight, ch.corr.v_weight) and np.array_equal(d.corr.t_bary, ch.corr.t_bary)


@pytest.mark.parametrize("name", ["compressed", "stretched"])
def test_synthetic_expressions_equal_the_spike(both, name):
    ch, ta, _prop, _pairs, d, C = both
    st = rs.synthetic_states(C, lambda *_: None)["captured"]
    f, Xres, _Xfin, _ang = ch.hybrid(st["neutral"], st[name])
    fr = rt.frame(d, ta, st["neutral"], st[name])
    assert np.abs(fr.residual - Xres).max() / ch.r <= TOL_R
    assert fr.jaw_fraction == f


def test_neutral_identity_full_and_quick(both):
    ch, ta, _prop, pairs, d, C = both
    full = rt.frame(d, ta, C, C)
    assert np.abs(full.residual - ta.V).max() / ch.r <= TOL_R
    q = rt.quick(d, pairs)
    quick = rt.frame(q, ta, C, C)
    assert np.abs(quick.residual - ta.V).max() / ch.r <= TOL_R
