"""face_mesh_export.py (AD-050 §3): one row per processed frame, missing faces as NaN rows, the real times, the topology
once, optional matrices, the .part stream removed; Mirai's own reader (src/mirai/media/face_mesh.py) accepts what the
writer writes; the pipeline's values carry the landmarks; the CSV export is unchanged. No MediaPipe, no camera."""

from __future__ import annotations

import os
import sys

import numpy as np
import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "src"))

import export  # noqa: E402
import face_mesh_export as fme  # noqa: E402

TOPO = dict(triangles=np.array([[0, 1, 2], [2, 1, 3]], dtype=np.int32),
            iris_loops=np.array([[469, 470, 471, 472], [474, 475, 476, 477]], dtype=np.int32),
            iris_centres=np.array([468, 473], dtype=np.int32), source="test topology")
SAMPLE = os.path.join(HERE, "example", "synthetic_face_mesh.facemesh.npz")


def _points(k: int) -> np.ndarray:
    rng = np.random.default_rng(k)
    p = rng.uniform(0.3, 0.7, size=(478, 3)).astype(np.float32)
    p[:, 2] -= 0.5
    return p


def _write(tmp_path, rows, **kw):
    w = fme.FaceMeshWriter(str(tmp_path / "take"), dict(source="take.mp4", resolution=[640, 480]), topology=TOPO, **kw)
    for row in rows:
        w.write(*row)
    return w, w.close()


def test_rows_times_missing_faces_and_topology_round_trip(tmp_path):
    rows = [(0.0, 0, _points(0), np.eye(4)), (33.4, 1, None), (66.7, 2, _points(2), np.eye(4) * 2),
            (150.0, 5, _points(5)), (151.0, 6, _points(6), np.eye(4))]  # a dropped stretch, a burst, no matrix once
    w, path = _write(tmp_path, rows)
    assert path.endswith(".facemesh.npz") and os.path.exists(path)
    assert not os.path.exists(str(tmp_path / "take.facemesh.part"))
    meta, arrays = fme.read_face_mesh(path)
    assert meta["schema"] == fme.SCHEMA and meta["frames"] == 5 and meta["frames_with_face"] == 4
    assert meta["duration_ms"] == 151.0 and meta["landmarks"] == 478 and meta["has_matrix"]
    assert meta["topology"] == dict(source="test topology", triangles=2) and meta["resolution"] == [640, 480]
    assert "not metric" in meta["conventions"]["points"].lower() or "Not metric" in meta["conventions"]["points"]
    assert arrays["t_ms"].tolist() == [0.0, 33.4, 66.7, 150.0, 151.0]  # never resampled
    assert arrays["frame"].tolist() == [0, 1, 2, 5, 6] and arrays["face"].tolist() == [1, 0, 1, 1, 1]
    assert np.isnan(arrays["points"][1]).all()
    assert np.array_equal(arrays["points"][2], _points(2)) and arrays["points"].dtype == np.float32
    assert np.isnan(arrays["matrix"][1]).all() and np.isnan(arrays["matrix"][3]).all()  # no face / no matrix
    assert np.array_equal(arrays["matrix"][2], np.eye(4) * 2)
    assert np.array_equal(arrays["triangles"], TOPO["triangles"])
    assert len(meta["geometry_sha256"]) == 64


def test_mirais_reader_accepts_the_writers_file(tmp_path):
    from mirai.media.face_mesh import load_face_mesh

    _, path = _write(tmp_path, [(0.0, 0, _points(0)), (33.3, 1, None), (66.6, 2, _points(2))])
    a = load_face_mesh(path)
    assert a.frames == 3 and a.frames_with_face == 2 and a.resolution == (640, 480) and a.matrix is None
    assert a.index_at(40.0) == 1 and a.points_at(40.0)[1] is None


def test_time_must_not_go_back_and_the_landmark_count_is_checked(tmp_path):
    w = fme.FaceMeshWriter(str(tmp_path / "t"), dict(resolution=[1, 1]), topology=TOPO)
    w.write(10.0, 0, _points(0))
    with pytest.raises(ValueError, match="back"):
        w.write(5.0, 1, _points(1))
    with pytest.raises(ValueError, match="478"):
        w.write(20.0, 1, np.zeros((468, 3)))
    w.write(10.0, 1, None)  # equal times (a burst) are allowed
    w.close()
    with pytest.raises(ValueError):
        w.write(30.0, 2, None)


def test_values_from_the_pipeline_and_landmark_objects(tmp_path):
    class P:
        def __init__(self, x, y, z):
            self.x, self.y, self.z = x, y, z

    lms = [P(*row) for row in _points(3).tolist()]
    arr = fme.landmarks_array(lms)
    assert arr.shape == (478, 3) and arr.dtype == np.float32 and np.allclose(arr, _points(3))
    w = fme.FaceMeshWriter(str(tmp_path / "v"), dict(resolution=[2, 2]), topology=TOPO)
    w.write_values(0.0, 0, dict(landmarks=arr, matrix=np.eye(4)))
    w.write_values(33.0, 1, None)
    w.write_values(66.0, 2, dict(other=1))  # a values dict without landmarks: no face row
    meta, arrays = fme.read_face_mesh(w.close())
    assert arrays["face"].tolist() == [1, 0, 0]


def test_an_empty_take_still_writes_a_file(tmp_path):
    w = fme.FaceMeshWriter(str(tmp_path / "e"), dict(resolution=[2, 2]), topology=TOPO)
    meta, arrays = fme.read_face_mesh(w.close())
    assert meta["frames"] == 0 and arrays["points"].shape == (0, 478, 3)


def test_the_committed_sample_is_synthetic_and_readable():
    meta, arrays = fme.read_face_mesh(SAMPLE)
    assert meta["schema"] == fme.SCHEMA and "synthetic" in meta["note"] and meta["frames"] == 60
    assert arrays["triangles"].shape == (852, 3) and "FACE_LANDMARKS_TESSELATION" in meta["topology"]["source"]
    assert os.path.getsize(SAMPLE) < 500_000


def test_the_csv_row_ignores_the_new_geometry_values():
    """The landmarks ride in the same values dict; the mirai-face-track/0 CSV row stays exactly as before."""
    row_none = export.row_from_values(0.0, 0, None, 1.0, "subject")
    assert list(row_none) == export.COLUMNS and export.SCHEMA == "mirai-face-track/0"
    assert "landmarks" not in export.COLUMNS and "matrix" not in export.COLUMNS


def test_the_mediapipe_topology_when_mediapipe_is_installed():
    pytest.importorskip("mediapipe")
    topo = fme.mediapipe_topology()
    tris = topo["triangles"]
    assert tris.shape == (852, 3) and tris.max() == 467
    assert topo["iris_loops"].tolist() == [[469, 470, 471, 472], [474, 475, 476, 477]]
