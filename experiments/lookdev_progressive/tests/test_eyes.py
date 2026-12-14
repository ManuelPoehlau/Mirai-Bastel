"""The E-5 eye run's helpers (AD-040 §15.12.4), headless: the eye program's in-process patches find their anchors in
today's sources, and the region masks / metrics."""

from __future__ import annotations

import numpy as np
import pytest

import eyes
import images


def _fragment(**kw) -> str:
    from viewport import eye_shaders

    locations = {"position": 0, "normal": 1}
    sources = eye_shaders.shell_sources(locations, "V3", 3, "studio", True, **kw)
    return next(src for src, kind in sources if kind == "fragment")


@pytest.mark.parametrize("ld_shadow", [False, True])
def test_the_lookdev_eye_fragment_is_patched_at_every_anchor(ld_shadow):
    src = _fragment(look=True, iris=True, lookdev=True, ld_shadow=ld_shadow, area_diffuse=True)
    out = eyes.patch_fragment(src)
    assert eyes.ANCHOR_OUTPUT not in out and eyes.LINEAR_OUTPUT in out
    assert "if (u_x_nokey > 0.5) return vec3(0.0);" in out
    assert eyes.ANCHOR_AREA_KEY not in out and eyes.SOFT_CENTRE_AREA_KEY in out
    assert ("ld_key_vis * (1.0 - u_x_nokey)" in out) == ld_shadow
    assert out.startswith("#version") and out.count("uniform float u_x_nokey;") == 1


def test_a_worklight_eye_fragment_is_left_alone():
    src = _fragment(look=True)
    assert eyes.patch_fragment(src) == src


def test_regions_split_eye_and_highlight():
    skin = np.array([[1, 0, 0, 0]], bool)
    cornea = np.array([[0, 1, 1, 0]], bool)
    sclera = np.array([[0, 0, 0, 1]], bool)
    full = np.array([[[50] * 3, [200] * 3, [60] * 3, [90] * 3]], np.uint8)
    nokey = np.array([[[50] * 3, [100] * 3, [58] * 3, [70] * 3]], np.uint8)
    hl = eyes.highlight_mask(full, nokey, cornea | sclera, 8.0)
    assert hl.tolist() == [[False, True, False, True]]
    regions = eyes.region_masks(skin, cornea, sclera, hl)
    assert {k: int(v.sum()) for k, v in regions.items()} == {
        "Haut": 1, "Sklera": 0, "Iris": 1, "Hornhaut-Reflex": 1, "Tränenfilm-Glanz": 1}
    m = eyes.region_metrics(full, nokey, regions)
    assert m["Hornhaut-Reflex"]["mae"] == pytest.approx(100.0) and m["Haut"]["mae"] == 0.0
    assert m["Sklera"]["n"] == 0 and np.isnan(m["Sklera"]["mae"])


def test_the_eye_box_takes_the_eye_with_the_highlight():
    eye = np.zeros((10, 30), bool)
    eye[2:6, 2:8] = True  # left eye, larger cornea
    eye[3:7, 20:24] = True  # right eye, the highlight
    cornea = eye.copy()
    highlight = np.zeros_like(eye)
    highlight[4, 21] = True
    box = images.eye_box(eye, cornea, highlight, pad=1)
    assert box == (2, 8, 19, 25)
    assert images.eye_box(eye, cornea, np.zeros_like(eye), pad=0) == (2, 6, 2, 8)
