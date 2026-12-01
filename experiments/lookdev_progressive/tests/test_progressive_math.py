"""`progressive_math` (headless): the jitter sequence, the projection offset, sRGB, the two averaging modes, the key's cap
of directions (the same set as the PCSS reference) and the summaries."""

import math

import numpy as np
import pytest

import progressive_math as pm


def test_halton_is_the_radical_inverse():
    assert [pm.halton(i, 2) for i in range(5)] == [0.0, 0.5, 0.25, 0.75, 0.125]
    assert pm.halton(1, 3) == pytest.approx(1 / 3) and pm.halton(2, 3) == pytest.approx(2 / 3)
    assert pm.halton(4, 3) == pytest.approx(4 / 9)
    with pytest.raises(ValueError):
        pm.halton(-1, 2)


def test_offsets_start_unjittered_stay_inside_the_pixel_and_are_distinct():
    offsets = pm.halton_offsets(32)
    assert offsets[0] == (0.0, 0.0)
    assert all(-0.5 <= x < 0.5 and -0.5 <= y < 0.5 for x, y in offsets)
    assert len(set(offsets)) == 32
    mean = np.mean(np.asarray(offsets), axis=0)
    assert abs(mean[0]) < 0.05 and abs(mean[1]) < 0.05  # low discrepancy: centred on the pixel


@pytest.mark.parametrize("ortho", [False, True])
def test_jitter_moves_every_point_by_the_same_pixels(ortho):
    from mirai.viewport.camera import OrbitCamera as Camera

    cam = Camera()
    cam.ortho = ortho
    proj = cam.build_projection_matrix(4 / 3)
    width, height, dx, dy = 1024, 768, 0.25, -0.375
    moved = pm.jitter_projection(proj, dx, dy, width, height)
    P = np.asarray(proj).reshape(4, 4).T  # column-major -> row-major
    M = np.asarray(moved).reshape(4, 4).T
    for point in ((0.1, 0.2, -3.0, 1.0), (-1.0, 0.5, -8.0, 1.0), (0.0, 0.0, -1.5, 1.0)):
        a, b = P @ point, M @ point
        ndc_a, ndc_b = a[:2] / a[3], b[:2] / b[3]
        pixels = (ndc_b - ndc_a) * np.array([width, height]) / 2.0
        assert pixels == pytest.approx([dx, dy], abs=1e-9)
        assert b[2] / b[3] == pytest.approx(a[2] / a[3])  # depth unchanged


def test_zero_offset_is_the_identity():
    proj = [float(i) for i in range(16)]
    assert pm.jitter_projection(proj, 0.0, 0.0, 10, 10) == proj


def test_srgb_round_trip_and_production_parity():
    from viewport.lookdev_optics import srgb_encode

    c = np.linspace(0.0, 1.0, 1001)
    assert np.allclose(pm.srgb_encode(c), srgb_encode(c))
    assert np.allclose(pm.srgb_decode(pm.srgb_encode(c)), c, atol=1e-12)
    codes = np.arange(256) / 255.0
    assert np.array_equal(pm.to8(pm.srgb_encode(pm.srgb_decode(codes))), np.arange(256))


def test_a_half_covered_pixel_is_brighter_averaged_in_linear_light():
    """L-1: black and white averaged - linear light gives sRGB 0.735 (188), the encoded mean 0.5 (128)."""
    black = np.zeros((1, 1, 3), np.uint8)
    white = np.full((1, 1, 3), 255, np.uint8)
    assert pm.average_display([black, white], "post")[0, 0, 0] == 188
    assert pm.average_display([black, white], "enc")[0, 0, 0] == 128
    same = np.full((2, 2, 3), 77, np.uint8)
    for mode in pm.AVERAGING:
        assert np.array_equal(pm.average_display([same, same, same], mode), same)
    with pytest.raises(ValueError):
        pm.average_display([same], "linear")


def test_running_mean_is_the_plain_mean():
    rng = np.random.default_rng(1)
    samples = [rng.random((3, 4)) for _ in range(7)]
    assert np.allclose(pm.running_mean(samples), np.mean(samples, axis=0))


def test_the_cap_is_the_reference_set_in_the_world():
    """The jittered key's directions = `compare.render_reference`'s: the cap around the key in its own frame."""
    import area_math as am

    l0 = am.direction(70.0, 9.0)
    size = 0.45
    dirs = pm.world_cap_directions(l0, size, 32)
    sigma = math.asin(float(am.size_to_sin(size)))
    assert dirs.shape == (32, 3)
    assert np.allclose(np.linalg.norm(dirs, axis=1), 1.0)
    angles = np.arccos(np.clip(dirs @ l0, -1.0, 1.0))
    assert angles.max() <= sigma + 1e-9 and angles.min() < 0.25 * sigma
    right, up = am.frame_for(l0)
    local = am.cap_directions(float(am.size_to_sin(size)), 32)
    expected = local[:, :1] * right + local[:, 1:2] * up + local[:, 2:3] * l0
    assert np.allclose(dirs, expected)
    assert np.allclose(pm.world_cap_directions(l0, 0.0, 4), np.repeat(l0[None], 4, axis=0))


def test_the_cap_turns_with_the_studio():
    """A studio rotation about Y turns the key and its cap alike (the key's frame is built against world Y), so the
    world set equals the set of the rotated azimuths the reference puts the key on."""
    import area_math as am

    turn = math.radians(5.0)
    rot = np.array([[math.cos(turn), 0, math.sin(turn)], [0, 1, 0], [-math.sin(turn), 0, math.cos(turn)]])
    l0 = am.direction(70.0, 9.0)
    a = pm.world_cap_directions(rot @ l0, 0.45, 16)
    b = pm.world_cap_directions(l0, 0.45, 16) @ rot.T
    assert np.allclose(a, b)


def test_summaries_and_verdicts():
    assert pm.p50([3.0, 1.0, 2.0]) == 2.0
    assert pm.p95(list(range(1, 101))) == 95
    assert math.isnan(pm.p50([])) and math.isnan(pm.p95([]))
    assert pm.verdict(True) == "GO" and pm.verdict(False) == "NO-GO"
    assert pm.bubble_ms(21.0, 8.0, 1.0) == pytest.approx(12.0)


def test_tone_is_production_reinhard_and_untone_inverts_it():
    from viewport.lookdev_optics import tone

    rng = np.random.default_rng(5)
    c = rng.random((400, 3)) * 4.0
    assert np.allclose(pm.tone(c), tone(c, "reinhard"))
    held = c[pm.tone(c).max(axis=1) <= 1.0]  # what an encoded frame holds (sRGB encode clamps each channel at 1)
    assert len(held) > 100
    assert np.allclose(pm.untone(pm.tone(held)), held, rtol=1e-9)


def test_inverse_tone_averaging_gives_the_mean_of_the_light():
    """Two samples of light 0 and 2 (one pixel): "inv" shows tone(1), the mean of the light; "post" the mean of the
    tone-mapped values, which is darker (the curve is concave)."""
    black = np.zeros(3)
    bright = np.full(3, 2.0)
    samples = [pm.to8(pm.srgb_encode(pm.tone(x)))[None, None] for x in (black, bright)]
    want = pm.to8(pm.srgb_encode(pm.tone(np.ones(3))))
    assert abs(int(pm.average_display(samples, "inv")[0, 0, 0]) - int(want[0])) <= 2
    assert pm.average_display(samples, "post")[0, 0, 0] < pm.average_display(samples, "inv")[0, 0, 0]
