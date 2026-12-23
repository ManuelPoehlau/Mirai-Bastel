"""Pure tests for the spike's own maths and export (no MediaPipe, no camera):
pytest experiments/face_tracking_mediapipe/tests -q"""

import math
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import export  # noqa: E402
import gaze  # noqa: E402


def synthetic_face(side_l=0.0, side_r=0.0, height=0.0, open_=0.3, roll_deg=0.0, scale=1.0, shift=(0.0, 0.0)):
    """478 points in pixels: two eyes 60 px wide on a horizontal line (image y down), iris offsets given as
    fractions of the eye width, '+ side' = toward that eye's temple, '+ height' = up. Then rotated/scaled/shifted."""
    px = np.zeros((gaze.NUM_LANDMARKS_WITH_IRIS, 2))
    w = 60.0
    # viewer-left eye "L": temple on the image left; viewer-right "R": temple on the image right.
    centres = {"L": np.array([200.0, 200.0]), "R": np.array([320.0, 200.0])}
    temple_dir = {"L": np.array([-1.0, 0.0]), "R": np.array([1.0, 0.0])}
    sides = {"L": side_l, "R": side_r}
    for e, ix in gaze.EYES.items():
        c, t = centres[e], temple_dir[e]
        px[ix["outer"]] = c + t * w / 2
        px[ix["inner"]] = c - t * w / 2
        px[ix["upper"]] = c + np.array([0, -open_ * w / 2])
        px[ix["lower"]] = c + np.array([0, open_ * w / 2])
        iris = c + t * sides[e] * w + np.array([0, -height * w])
        px[ix["iris"]] = iris
        r = 6.0
        for k, d in zip(ix["ring"], ([r, 0], [0, -r], [-r, 0], [0, r])):
            px[k] = iris + np.array(d)
    a = math.radians(roll_deg)
    rot = np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])  # counter-clockwise on screen
    centre = np.array([260.0, 200.0])
    return (px - centre) @ rot.T * scale + centre + np.array(shift)


def raws(px):
    return {e: gaze.eye_raw(px, e) for e in gaze.EYES}


def test_raw_values_measure_offsets_in_eye_widths():
    r = raws(synthetic_face(side_l=0.1, side_r=-0.05, height=0.04, open_=0.3))
    assert r["L"].side == pytest.approx(0.1, abs=1e-9)
    assert r["R"].side == pytest.approx(-0.05, abs=1e-9)
    assert r["L"].height == pytest.approx(0.04, abs=1e-9)
    assert r["R"].openness == pytest.approx(0.3, abs=1e-9)
    assert r["L"].width_px == pytest.approx(60.0)


@pytest.mark.parametrize("roll,scale,shift", [(15, 1, (0, 0)), (-20, 0.5, (40, -7)), (5, 0.25, (0, 0))])
def test_raw_values_do_not_depend_on_roll_scale_or_position(roll, scale, shift):
    ref = raws(synthetic_face(0.08, -0.03, 0.05, 0.25))
    got = raws(synthetic_face(0.08, -0.03, 0.05, 0.25, roll, scale, shift))
    for e in gaze.EYES:
        for k in ("side", "height", "openness"):
            assert getattr(got[e], k) == pytest.approx(getattr(ref[e], k), abs=1e-9)


def test_looking_to_viewers_right_gives_positive_gaze_x():
    # Viewer's right: the viewer-right eye "R" goes toward its temple, the viewer-left eye "L" toward the nose.
    n = gaze.normalize(raws(synthetic_face(side_l=-0.1, side_r=0.1)), gaze.Calibration.default())
    assert n["gaze_x"] > 0.3
    assert n["R"]["side"] > 0 > n["L"]["side"]


def test_convergence_is_not_a_horizontal_gaze():
    n = gaze.normalize(raws(synthetic_face(side_l=-0.08, side_r=-0.08)), gaze.Calibration.default())
    assert n["gaze_x"] == pytest.approx(0.0, abs=1e-9)
    assert n["L"]["side"] < 0 and n["R"]["side"] < 0


def test_calibration_maps_neutral_to_zero_and_extremes_to_one():
    c = gaze.Calibration.default()
    for e in gaze.EYES:
        c.neutral[e] = {"side": 0.05, "height": 0.08, "openness": 0.3}
        c.side_pos[e], c.side_neg[e], c.height_pos[e], c.height_neg[e] = 0.2, 0.15, 0.1, 0.05
    n = gaze.normalize(raws(synthetic_face(0.05, 0.05, 0.08, 0.3)), c)
    assert n["gaze_x"] == pytest.approx(0) and n["gaze_y"] == pytest.approx(0)
    assert n["L"]["closure"] == pytest.approx(0)
    n = gaze.normalize(raws(synthetic_face(0.25, -0.10, 0.03, 0.15)), c)
    assert n["L"]["side"] == pytest.approx(1.0) and n["R"]["side"] == pytest.approx(-1.0)
    assert n["gaze_y"] == pytest.approx(-1.0)
    assert n["L"]["closure"] == pytest.approx(0.5)


def test_blendshape_gaze_side_mapping():
    bs = {"eyeLookOutLeft": 0.6, "eyeLookInRight": 0.6}  # ARKit: subject looks to their own left
    g = gaze.blendshape_gaze(bs, "subject")
    assert g["gaze_x"] > 0  # subject's left = viewer's right
    assert g["R"]["side"] > 0 and g["L"]["side"] < 0
    g2 = gaze.blendshape_gaze(bs, "viewer")
    assert g2["gaze_x"] < 0


def rot_y(deg):
    a = math.radians(deg)
    return np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])


def rot_x(deg):
    a = math.radians(deg)
    return np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])


def rot_z(deg):
    a = math.radians(deg)
    return np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])


@pytest.mark.parametrize("yaw,pitch,roll", [(0, 0, 0), (20, 0, 0), (0, -15, 0), (0, 0, 10), (25, 10, -8)])
def test_head_angles_round_trip(yaw, pitch, roll):
    # Build: roll about the face's own forward axis, then pitch up (+ = face up), then yaw toward +x (viewer right).
    r = rot_y(yaw) @ rot_x(-pitch) @ rot_z(roll)
    m = np.eye(4)
    m[:3, :3] = r * 1.1
    m[:3, 3] = (1, 2, -50)
    h = gaze.head_angles(m)
    assert h["yaw"] == pytest.approx(yaw, abs=1e-6)
    assert h["pitch"] == pytest.approx(pitch, abs=1e-6)
    assert h["roll"] == pytest.approx(roll, abs=1e-6)
    assert h["tz"] == -50 and h["scale"] == pytest.approx(1.1)


def test_export_round_trip(tmp_path):
    px = synthetic_face(0.1, -0.1, 0.02, 0.3)
    norm01 = np.column_stack([px[:, 0] / 640, px[:, 1] / 480])
    m = np.eye(4)
    m[:3, :3] = rot_y(10)
    v = gaze.frame_values(norm01, 640, 480, {"eyeBlinkLeft": 0.9, "jawOpen": 0.4}, m)
    base = str(tmp_path / "t")
    w = export.TrackWriter(base, export.standard_meta("test", 640, 480, "face_landmarker.task", "default",
                                                      "subject", "video"))
    w.write(export.row_from_values(0.0, 0, v, 12.5, "subject"))
    w.write(export.row_from_values(33.3, 1, None, 11.0, "subject"))
    w.close()
    meta, rows = export.read_track(base + ".csv")
    assert meta["schema"] == export.SCHEMA and meta["frames"] == 2 and meta["frames_with_face"] == 1
    assert rows[0]["face"] == 1 and rows[0]["head_yaw"] == pytest.approx(10, abs=1e-3)
    assert rows[0]["R_blink"] == pytest.approx(0.9)  # subject's left eye = viewer-right "R"
    assert rows[0]["jaw_open"] == pytest.approx(0.4)
    assert rows[0]["gaze_x"] == pytest.approx(v["norm"]["gaze_x"], abs=1e-4)
    assert rows[1]["face"] == 0 and rows[1]["gaze_x"] is None
    # the full ARKit blendshape set, raw and subject-relative (unlike L_/R_blink above): only the two given scores
    # are set, every other of the 52 is empty (None), and the no-face row leaves all of them empty too.
    assert rows[0]["eyeBlinkLeft"] == pytest.approx(0.9) and rows[0]["jawOpen"] == pytest.approx(0.4)
    assert rows[0]["browInnerUp"] is None and rows[1]["eyeBlinkLeft"] is None


def test_blendshape_columns_are_additive_and_unique():
    assert len(export.ARKIT_BLENDSHAPES) == 52 and len(set(export.ARKIT_BLENDSHAPES)) == 52
    assert set(export.ARKIT_BLENDSHAPES) <= set(export.COLUMNS)
    assert not (set(export.ARKIT_BLENDSHAPES) & (set(export.COLUMNS) - set(export.ARKIT_BLENDSHAPES)))
    # a row built with no blendshapes at all (blendshapes=False at capture) still has every column, empty
    v = gaze.frame_values(synthetic_face(0.0, 0.0, 0.02, 0.3), 640, 480, blendshapes=None)
    row = export.row_from_values(0.0, 0, v, 1.0, "subject")
    assert all(row[name] == "" for name in export.ARKIT_BLENDSHAPES)


def test_mouth_values_ratios_and_scale():
    import numpy as np
    lm = np.full((478, 3), 0.5)
    lm[gaze.EYE_OUTER_L] = (0.40, 0.40, 0.0)
    lm[gaze.EYE_OUTER_R] = (0.60, 0.40, 0.0)
    lm[gaze.NOSE_BRIDGE] = (0.50, 0.40, 0.0)
    lm[gaze.CHIN] = (0.50, 0.70, 0.0)
    lm[gaze.LIP_TOP] = (0.50, 0.58, 0.0)
    lm[gaze.LIP_BOTTOM] = (0.50, 0.62, 0.0)
    a = gaze.mouth_values(lm, 1000, 1000)
    assert abs(a["jaw"] - 1.5) < 1e-9 and abs(a["lips"] - 0.2) < 1e-9
    b = gaze.mouth_values(lm, 640, 640)                   # resolution independent
    assert abs(b["jaw"] - a["jaw"]) < 1e-9
    assert gaze.mouth_values(lm[:, :2], 1000, 1000) is None
    row = export.row_from_values(0.0, 0, gaze.frame_values(lm, 1000, 1000), 1.0, "subject")
    assert row["jaw_lm"] == "1.50000" and row["lips_lm"] == "0.20000"
