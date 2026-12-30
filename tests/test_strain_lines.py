"""Functional face lines (docs/research/ANATOMICAL_FACE_ANIMATION_2026-12-30.md §17): paths, traces per surface, the change
of length, and that a line that does not fit is never compared. Headless: `pytest tests/test_strain_lines.py -q`."""

import _bootstrap  # noqa: F401
import numpy as np
import pytest

from mirai import strain_lines as sl
from mirai.face_retarget import canonical


@pytest.fixture(scope="module")
def face():
    return canonical.load()


def reader(P, gone=()):
    return lambda v: None if set(np.asarray(v).tolist()) & set(gone) else np.asarray(P)[np.asarray(v)]


def lengths(P, idx):
    return np.linalg.norm(np.diff(np.asarray(P)[list(idx)], axis=0), axis=1).sum()


def test_every_path_runs_along_edges_of_the_canonical_face(face):
    _, T = face
    edges = {tuple(sorted(e)) for a, b, c in T.tolist() for e in ((a, b), (b, c), (c, a))}
    for line in sl.LINES:
        for a, b in zip(line.landmarks, line.landmarks[1:]):
            assert tuple(sorted((a, b))) in edges, (line.key, a, b)


def test_the_two_sides_mirror_each_other(face):
    C, _ = face
    for line in sl.LINES:
        if line.side != sl.RIGHT:
            continue
        other = sl.BY_KEY[line.key[:-1] + "L"]
        R, L = C[list(line.landmarks)], C[list(other.landmarks)]
        assert np.allclose(R * (-1, 1, 1), L, atol=0.15), line.key
        assert (R[:, 0] < 0.3).all()  # the performer's right is -x
    assert sl.DEFAULT_LINE in sl.BY_KEY and len(sl.BY_KEY) == len(sl.LINES)


def test_neutral_and_rigid_motion_read_zero_and_scale_reads_its_factor(face):
    C, _ = face
    s = sl.Sampler(sl.performer_traces(), reader(C))
    assert s.valid.all()
    for P, expected in ((C, 0.0), (C @ np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1.0]]).T + 5.0, 0.0), (1.2 * C, 0.2)):
        lines, segments = s.measure(s.points(P[s.vertices]))
        assert np.allclose(lines, expected, atol=1e-9) and np.allclose(segments, expected, atol=1e-9)


def test_a_line_reports_its_own_change(face):
    C, _ = face
    s = sl.Sampler(sl.performer_traces(), reader(C))
    P = C.copy()
    P[152] += (0, -1.0, 0)  # the chin's last point 1 cm down
    lines, segments = s.measure(s.points(P[s.vertices]))
    k = [t.line.key for t in s.traces].index("chin")
    idx = sl.BY_KEY["chin"].landmarks
    assert lines[k] == pytest.approx(lengths(P, idx) / lengths(C, idx) - 1.0) and lines[k] > 0.05
    assert np.allclose(np.delete(lines, k), 0.0)
    assert np.count_nonzero(np.abs(segments) > 1e-9) == 1


def test_a_character_with_its_own_topology(face):
    """The canonical face subdivided, twice as large, ids of its own: the same lines, the same relative change."""
    C, T = face
    mid = {}
    V = [tuple(p) for p in 2.0 * C]
    tris = []
    for a, b, c in T.tolist():
        m = []
        for e in ((a, b), (b, c), (c, a)):
            e = tuple(sorted(e))
            if e not in mid:
                mid[e] = len(V)
                V.append(tuple(0.5 * (np.array(V[e[0]]) + V[e[1]])))
            m.append(mid[e])
        tris += [(a, m[0], m[2]), (m[0], b, m[1]), (m[2], m[1], c), tuple(m)]
    V, tris = np.array(V), np.array(tris)
    order = np.random.default_rng(3).permutation(len(V))  # row order[i] of the surface is vertex i of the original
    W, back = V[order], np.argsort(order)
    ids = [1000 + i for i in range(len(V))]
    traces = sl.traces_from_fit(2.0 * C, W, back[tris], ids, unit=1.0)
    assert all(t.problem is None for t in traces) and min(t.vertices.min() for t in traces) >= 1000
    s = sl.Sampler(traces, lambda v: W[np.asarray(v) - 1000])
    lines, _ = s.measure(s.points((W * (1.0, 1.3, 1.0))[s.vertices - 1000]))
    human = sl.Sampler(sl.performer_traces(), reader(C))
    expected, _ = human.measure(human.points((C * (1.0, 1.3, 1.0))[human.vertices]))
    assert np.allclose(lines, expected, atol=1e-6)


def test_a_landmark_far_from_the_skin_makes_its_lines_not_comparable(face):
    C, T = face
    fitted = C.copy()
    fitted[116] += (0, 0, 3.0)
    traces = {t.line.key: t for t in sl.traces_from_fit(fitted, C, T, range(468), unit=1.0)}
    assert traces["cheek_jaw_R"].problem == traces["smile_R"].problem == sl.TEXT_FAR
    assert traces["cheek_jaw_L"].problem is None
    s = sl.Sampler(list(traces.values()), reader(C))
    lines, segments = s.measure(s.points(1.5 * C[s.vertices]))
    bad = np.array([t.problem is not None for t in s.traces])
    assert np.isnan(lines[bad]).all() and np.allclose(lines[~bad], 0.5)
    assert np.isnan(segments[bad[s.owner]]).all()


def test_a_lip_line_on_the_other_lip_is_refused(face, monkeypatch):
    from mirai.face_retarget import groups

    C, T = face
    monkeypatch.setattr(groups, "target_group", lambda p, contours: "lip_lower")
    traces = {t.line.key: t for t in sl.traces_from_fit(C, C, T, range(468), 1.0, contours={"lips": None})}
    assert traces["mouth_upper"].problem == sl.TEXT_LIP and traces["mouth_lower"].problem is None


def test_a_vertex_that_is_gone_and_a_line_without_length(face):
    C, _ = face
    s = sl.Sampler(sl.performer_traces(), reader(C, gone={152}))
    problems = {t.line.key: t.problem for t in s.traces}
    assert problems.pop("chin") == sl.TEXT_GONE and not any(problems.values())
    lines, _ = s.measure(s.points(C[s.vertices]))
    assert np.isnan(lines).sum() == 1
    flat = C.copy()
    flat[[55, 8, 285]] = C[8]
    s = sl.Sampler(sl.performer_traces(), reader(flat))
    assert {t.line.key for t in s.traces if t.problem == sl.TEXT_FLAT} == {"frown"}
    lines, _ = s.measure(s.points(C[s.vertices]))
    assert np.isnan(lines[[t.line.key for t in s.traces].index("frown")])


def test_nothing_left_of_the_mapping():
    C, _ = canonical.load()
    s = sl.Sampler(sl.performer_traces(), lambda v: None)
    lines, segments = s.measure(s.points(np.zeros((0, 3))))
    assert np.isnan(lines).all() and len(segments) == 0
