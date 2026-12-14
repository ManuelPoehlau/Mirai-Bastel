"""The probe's and the image study's command lines and their pure helpers (headless: neither imports pyglet at module
level)."""

import numpy as np
import pytest

import images
import probe
import progressive_math as pm


def test_probe_defaults_cover_every_row_at_the_reference_settings():
    args = probe.parse_args([])
    assert args.rows == ("e1", "e2", "e3", "e4")
    assert tuple(args.size) == (1024, 768) and args.draws == probe.DEFAULT_DRAWS
    assert args.surfaces == ("cage", "subd1") and args.views == ("framed", "close")
    assert args.loop_surface == "subd1" and args.loop_seconds == probe.LOOP_SECONDS
    assert args.e3_frames == pm.E3_FRAMES and args.e3_sizes == ((1024, 768), (1920, 1080))
    assert probe.E3_SAMPLES % 2 == 0  # the frames alternate A / B within a mean
    # after the first reference-PC run (2026-12-01): the app's 60 Hz clock, a time budget per E-3 row, and E-4 on the
    # float target (RGBA16 + blending ran in software there)
    assert args.loop_hz == 60.0 and args.e3_row_seconds == 60.0 and args.e4_format == "rgba16f"


def test_probe_s2_measures_src_on_its_own():
    """AD-040 §15.9 point 3: the production refinement row exists, but not in the default run (it measures `src/`)."""
    assert "s2" not in probe.parse_args([]).rows
    assert probe.parse_args(["--rows", "s2"]).rows == ("s2",)


def test_probe_quick_is_small_and_rows_can_be_chosen():
    args = probe.parse_args(["--quick", "--rows", "e2,e4"])
    assert args.rows == ("e2", "e4") and args.draws == 2 and args.surfaces == ("cage",)
    assert args.e3_sizes == ((256, 192),) and args.loop_surface == "cage"


@pytest.mark.parametrize("argv", [["--rows", "e9"], ["--surfaces", "subd2"], ["--views", "side"], ["--draws", "0"],
                                  ["--e3-sizes", "big"]])
def test_probe_rejects_bad_arguments(argv):
    with pytest.raises(SystemExit):
        probe.parse_args(argv)


def test_probe_synthetic_frames_are_deterministic_opposites():
    a, b = probe.synthetic((40, 30), 0), probe.synthetic((40, 30), 1)
    assert a.shape == (30, 40, 4) and a.dtype == np.uint8 and (a[..., 3] == 255).all()
    assert np.array_equal(a, probe.synthetic((40, 30), 0))
    assert abs(int(a[..., :3].astype(int).mean()) + int(b[..., :3].astype(int).mean()) - 255) < 6


def test_images_no_eyes_defaults_match_the_pcss_study():
    args = images.parse_args(["--no-eyes"])
    assert not args.eyes and args.map_only
    assert args.scenes == ("gollum", "shapes") and args.views is None
    assert args.sizes == (0.25, 0.45, 1.0) and args.counts == (8, 16, 32) and args.ref == 32
    assert args.materials == ("Neutral", "Creature Skin*") and not args.camera_jitter and not args.spec


def test_images_defaults_are_the_eye_run_of_ad040_15_12_4():
    args = images.parse_args([])
    assert args.eyes and args.spec and not args.map_only
    assert args.scenes == ("gollum",) and args.materials == ("Creature Skin*",)
    assert args.sizes == (0.25, 0.45, 1.0) and args.counts == (8, 16) and args.ref == 32


def test_images_eyes_refuse_the_shapes():
    with pytest.raises(SystemExit):
        images.parse_args(["--scene", "shapes"])


def test_images_quick_keeps_the_whole_key_below_the_reference():
    args = images.parse_args(["--quick"])
    assert max(args.counts) < args.ref


@pytest.mark.parametrize("argv", [["--scene", "moon"], ["--sizes", "0"], ["--counts", "0"], ["--ref", "0"]])
def test_images_rejects_bad_arguments(argv):
    with pytest.raises(SystemExit):
        images.parse_args(argv)


def test_new_plus_counts_only_light_p_did_not_add():
    ref = np.full((2, 2, 3), 100, np.uint8)
    p = ref.copy()
    p[0, 0] = 130  # P is already too bright here
    img = ref.copy()
    img[0, 0] = 140
    img[1, 1] = 140  # new light
    mask = np.ones((2, 2), bool)
    assert images.new_plus(img, ref, p, mask) == pytest.approx(0.25)
