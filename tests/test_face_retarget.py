"""AD-051 §12 (the maths, headless): the promoted `mirai.face_retarget` with its three extensions (barycentric anchors,
disabled entries, extra landmarks), the group table and check, the jaw invariant, the worker (arrays only, cancellation)
and the import boundary. The spike equivalence (the oracle) lives in
`experiments/face_retargeting_spike/tests/test_promotion_equivalence.py` (`tests/` never imports `experiments/`).

Builds Head_09's derived data once (~15 s)."""

from __future__ import annotations

import ast
import json
import threading
from dataclasses import fields, is_dataclass
from pathlib import Path

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401
from core.serialization import scene_from_dict
from mirai import face_mapping as fm
from mirai.controllers import face_map_room as fr
from mirai.face_retarget import canonical, groups, jaw, register, retargeter as rt, source as mf, worker as wk
from mirai.face_retarget.target import TargetArrays

ROOT = Path(__file__).resolve().parents[1]
SCENE = ROOT / "scenes" / "Gollum_Head_09_angry_test.mirai.json"
HEAD = "Gollum_backup_noscale1 ZBrush"


def _scene():
    return scene_from_dict(json.loads(SCENE.read_text(encoding="utf-8")))


@pytest.fixture(scope="module")
def head09():
    scene = _scene()
    head = next(o for o in scene.objects.values() if o.name == HEAD)
    target = fr.snapshot(scene, head)
    C, T = canonical.load()
    proposal = rt.propose(target)
    mapping = fm.from_proposal({k: target.vids[r] for k, r in proposal["rows"].items()},
                               {target.vids[r]: target.V[r] for r in proposal["rows"].values()})
    pairs = fr.pair_set(mapping, target.row_of())
    derived = rt.build(target, C, T, pairs, rt.Algorithm(), proposal=proposal)
    return dict(scene=scene, head=head, target=target, C=C, T=T, proposal=proposal, mapping=mapping, pairs=pairs,
                derived=derived, r=target.eye_radius)


def _stretched(C):
    return C, mf.expression(C, "stretched")


# -- the contract ----------------------------------------------------------------------------------------------------


def test_the_rule_markers_become_the_pairs_in_the_spike_order(head09):
    pairs, proposal, target = head09["pairs"], head09["proposal"], head09["target"]
    assert [p.landmark for p in pairs.points] == [lm for _r, lm, _n, _k in fm.MARKERS]
    assert [p.rows[0] for p in pairs.points] == [proposal["rows"][r] for r, *_ in fm.MARKERS]
    assert [name for name, *_ in pairs.corners] == list(fr.CORNER_RULES)
    assert head09["derived"].tier == "full" and len(target.eyes) == 2 and target.jaw_open_deg > 1.0


def test_neutral_is_the_identity_full_and_quick(head09):
    d, target, C, r = head09["derived"], head09["target"], head09["C"], head09["r"]
    assert np.abs(rt.frame(d, target, C, C).residual - target.V).max() / r <= 1e-9
    q = rt.quick(d, head09["pairs"])
    assert np.abs(rt.frame(q, target, C, C).residual - target.V).max() / r <= 1e-9


def test_a_barycentric_anchor_at_a_vertex_equals_the_vertex_anchor(head09):
    d, target, C = head09["derived"], head09["target"], head09["C"]
    pairs = head09["pairs"]
    p0 = pairs.points[0]
    a, b = target.T[0][1], target.T[0][2]
    bary = rt.Pair(p0.landmark, (p0.rows[0], int(a), int(b)), (1.0, 0.0, 0.0))
    assert np.array_equal(rt.anchor_position(target.V, bary.rows, bary.weights),
                          rt.anchor_position(target.V, p0.rows, p0.weights))
    swapped = rt.PairSet((bary,) + pairs.points[1:], pairs.corners)
    S0, S1 = _stretched(C)
    x0 = rt.frame(rt.quick(d, pairs), target, S0, S1).residual
    x1 = rt.frame(rt.quick(d, swapped), target, S0, S1).residual
    assert np.abs(x1 - x0).max() / head09["r"] <= 1e-9


def test_a_disabled_entry_equals_a_removed_one(head09):
    mapping, target = head09["mapping"], head09["target"]
    cheek = mapping.by_name("Wange R")
    off = fr.pair_set(mapping.with_entry(cheek.__class__(**{**cheek.__dict__, "enabled": False})), target.row_of())
    gone = fr.pair_set(mapping.removed(cheek.id), target.row_of())
    assert off == gone and len(off.points) == len(head09["pairs"].points) - 1


def test_an_extra_landmark_changes_only_its_neighbourhood(head09):
    d, target, C, r = head09["derived"], head09["target"], head09["C"], head09["r"]
    lm = 205  # a cheek landmark that is no rule marker
    assert lm not in fm.RULES.values()
    # anchored 0.4 r beside where the fit put it: the transfer has to bend the skin there
    row = int(np.argmin(np.linalg.norm(target.V - (d.fit.S_fit[lm] + [0.4 * r, 0.0, 0.0]), axis=1)))
    extra = rt.Pair(lm, (row,), (1.0,))
    more = rt.PairSet(head09["pairs"].points + (extra,), head09["pairs"].corners)
    S0, S1 = _stretched(C)
    x0 = rt.frame(rt.quick(d, head09["pairs"]), target, S0, S1).residual
    x1 = rt.frame(rt.quick(d, more), target, S0, S1).residual
    change = np.linalg.norm(x1 - x0, axis=1) / r
    moved = change > 0.02  # the design §5.3 measure: rows moved by more than 0.02 r
    assert moved.any()
    reach = np.linalg.norm(target.V[moved] - target.V[row], axis=1) / r
    assert reach.max() <= 2.0, reach.max()


# -- the groups (AD-051 §6) ---------------------------------------------------------------------------------------


def test_the_group_table_matches_the_canonical_loops():
    _C, T = canonical.load()
    loops = mf.boundary_loops(T)
    a, b = mf.contour_halves(loops["lips"], mf.MOUTH_IN["R"], mf.MOUTH_IN["L"])
    upper, lower = (a, b) if 13 in a else (b, a)
    assert {fm.group_of(lm) for lm in upper[1:-1]} == {"lip_upper"}
    assert {fm.group_of(lm) for lm in lower[1:-1]} == {"lip_lower"}
    for side in "RL":
        a, b = mf.contour_halves(loops[f"eye_{side}"], mf.EYE_IN[side], mf.EYE_OUT[side])
        up, lo = (a, b) if mf.LID_UP[side] in a else (b, a)
        assert {fm.group_of(lm) for lm in up[1:-1]} == {f"lid_upper_{side}"}
        assert {fm.group_of(lm) for lm in lo[1:-1]} == {f"lid_lower_{side}"}
        assert fm.group_of(mf.EYE_IN[side]) == f"eye_corner_in_{side}"
    assert fm.group_of(78) == "mouth_corner_R" and fm.group_of(308) == "mouth_corner_L"
    assert fm.violation("mouth_corner_R", "lip_lower") is None and fm.violation("lip_upper", "lip_lower")


def test_the_automatic_markers_pass_and_the_two_wrong_cases_are_caught(head09):
    target, proposal = head09["target"], head09["proposal"]
    V = target.V
    contours = register.split_contours(V, proposal["contours"], {})
    rows = proposal["rows"]
    for rule, lm, _name, _kind in fm.MARKERS:
        assert fm.violation(fm.group_of(lm), groups.target_group(V[rows[rule]], contours)) is None, rule
    # constraint_probe.py: stomion_up dragged onto the lower lip, lid_up_R onto the lower lid
    assert fm.violation(fm.group_of(13), groups.target_group(V[rows["lip_lo_out"]], contours))
    assert fm.violation(fm.group_of(159), groups.target_group(V[rows["lid_lo_R"]], contours))


# -- the jaw invariant (AD-051 §6 item 4) ----------------------------------------------------------------------------


def test_the_residual_carries_no_rigid_jaw(head09):
    """On Stretched the residual's chin region has no rigid rotation (Kabsch angle < 0.5°), while the source jaw opened
    ~14°: the jaw goes to the control only."""
    d, target, C = head09["derived"], head09["target"], head09["C"]
    S0, S1 = _stretched(C)
    res = rt.frame(d, target, S0, S1)
    assert res.jaw_angle_deg > 10.0 and 0.5 < res.jaw_fraction <= 1.0
    chin = np.linalg.norm(target.V - target.V[head09["proposal"]["rows"]["menton"]], axis=1) < 1.5 * head09["r"]
    A, B = target.V[chin], res.residual[chin]
    _s, R, _t = mf.similarity(A, B, scale=False)
    angle = np.degrees(np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1)))
    assert angle < 0.5, angle
    # AD-051 §12 "jaw invariant": residual + rig vs the rig alone at the menton. The rig's map is rigid at the chin, so
    # the difference is the residual's own offset there (`PROVISIONAL` tolerance 0.05 r)
    m = head09["proposal"]["rows"]["menton"]
    assert np.linalg.norm(res.residual[m] - target.V[m]) / head09["r"] <= 0.05
    assert jaw.gollum_fraction(res.jaw_angle_deg, target.jaw_open_deg) >= res.jaw_fraction - 1e-12


# -- the worker (AD-051 §9.1) -------------------------------------------------------------------------------------


_ALLOWED = (np.ndarray, tuple, list, dict, str, int, float, bool, type(None), np.generic)


def test_reshaped_lips_off_the_midline_still_get_a_proposal(head09):
    """Manu 2026-12-21: after reshaping the lips in the default state the build failed with numpy's "argmax of an
    empty sequence" - no lip vertex lay on x = 0 any more. The midline rules retry with a wider band; a symmetric head
    keeps the first band (the spike's), so its markers are unchanged."""
    from dataclasses import replace

    from mirai.face_retarget import proposer

    t = head09["target"]
    ext = float(np.linalg.norm(t.V.max(0) - t.V.min(0)))
    on_mid = np.abs(t.V[:, 0]) < 1e-4 * ext
    lips = np.zeros(len(t.V), dtype=bool)
    lips[[head09["proposal"]["rows"][k] for k in ("stomion_up", "stomion_lo", "lip_up_out", "lip_lo_out")]] = True
    lip_rows = np.flatnonzero(on_mid & (np.abs(t.V[:, 1] - t.V[lips, 1].mean()) < 1.5 * head09["r"]))
    V = t.V.copy()
    V[lip_rows, 0] += 2e-3 * ext * np.where(np.arange(len(lip_rows)) % 2, 1.0, -1.0)  # the middle column pushed aside
    with pytest.raises(proposer.NoCandidate, match="Regel"):
        proposer._rules(V, proposer.edges_of(list(t.faces)), head09["proposal"]["outer"], head09["proposal"]["rim"],
                        t.eyes, ext, 1e-4 * ext)  # the old single band: a named rule, not numpy's message
    proposal = rt.propose(replace(t, V=V))
    assert set(proposal["rows"]) == set(head09["proposal"]["rows"])
    moved = [k for k in proposal["rows"] if proposal["rows"][k] != head09["proposal"]["rows"][k]]
    assert len(moved) <= 8, moved  # the profile rules near the lips, nothing else


def _arrays_only(value, path="job") -> None:
    if is_dataclass(value):
        for f in fields(value):
            _arrays_only(getattr(value, f.name), f"{path}.{f.name}")
        return
    assert isinstance(value, _ALLOWED), f"{path} is a {type(value).__name__}"
    if isinstance(value, (tuple, list)):
        for i, v in enumerate(value):
            _arrays_only(v, f"{path}[{i}]")
    elif isinstance(value, dict):
        for k, v in value.items():
            _arrays_only(v, f"{path}[{k!r}]")


def test_the_build_input_holds_arrays_only(head09):
    job = wk.BuildInput(wk.BUILD, head09["target"], head09["C"], head09["T"], rt.Algorithm(), head09["pairs"],
                        head09["proposal"], "h")
    _arrays_only(job)
    assert isinstance(job.target, TargetArrays)


def test_a_build_cancelled_between_stages_returns_nothing(head09):
    job = wk.BuildInput(wk.BUILD, head09["target"], head09["C"], head09["T"], rt.Algorithm(), head09["pairs"],
                        head09["proposal"], "h")
    cancel = threading.Event()
    seen = []

    def stage(name):
        seen.append(name)
        if name == "fit":
            cancel.set()

    result = wk.run(job, cancel, stage)
    assert result.cancelled and result.value is None and seen == ["fit"]


def test_the_worker_runs_in_its_own_thread_and_keeps_one_pending(head09):
    worker = wk.BuildWorker()
    job = wk.BuildInput(wk.PROPOSE, head09["target"], head09["C"], head09["T"], rt.Algorithm())
    try:
        worker.request(job)
        worker.request(job)
        worker.request(job)  # the newest replaces the pending one
        assert worker.busy and worker.pending is job
        worker.wait(60)
        first = worker.poll()
        assert first is not None and first.value["rows"] == head09["proposal"]["rows"]
        assert first.thread.startswith("face-map") and first.thread != threading.current_thread().name
        assert worker.busy and worker.pending is None  # the pending job started
        worker.cancel()
        worker.wait(60)
        assert worker.poll().cancelled
    finally:
        worker.shutdown()


# -- the import boundary (AD-051 §3, §9.1) ----------------------------------------------------------------------------


def test_face_retarget_imports_nothing_of_the_app():
    folder = ROOT / "src" / "mirai" / "face_retarget"
    for path in folder.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [("." * node.level) + (node.module or "")]
            for name in names:
                assert not name.startswith((".."
                                            , "mirai", "core", "viewport", "gui", "experiments")), (path.name, name)
                assert "controllers" not in name, (path.name, name)
