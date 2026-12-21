"""AD-040 §15.17: fill and rim occluded in Stage-3 samples (R-2, Manu 2026-12-15: columns 3 and 4, „Nur in Ruhe“).

- nothing in the way (an empty atlas): a sample with `OCCLUSION` is the sample without it, pixel for pixel;
- the fill's occlusion is the key's shadow by the key's rule: a fill at the key's direction darkens the same pixels a
  key there shadows (the G-6 box on the ground), and never brightens a pixel;
- the atlas renders once per refinement for hard lights (size 0) and once per sample for a soft one; a light that is off
  renders nothing and no `OCCLUSION` draw happens; the working frame never occludes;
- the program key and the sources (pure).

Needs a real GL context, in its own process: `xvfb-run -a python -m pytest tests/test_gl_lookdev_occlusion.py -q`."""

from __future__ import annotations

import dataclasses

import tests._bootstrap  # noqa: F401

import numpy as np
import pytest

pyglet = pytest.importorskip("pyglet", reason="pyglet not installed")

from tests.test_gl_lookdev_shadow import _state, gl_window  # noqa: E402,F401
from tests.test_gl_lookdev_quality import ALL  # noqa: E402
from tests.test_gl_lookdev_stored import _read, _release, _scene  # noqa: E402
from tests.test_gl_lookdev_accum import RECT, _meshes  # noqa: E402
from tests.test_gl_lookdev_stage3 import QUALITY, SIZE, STAGE3, WORKING, _refine  # noqa: E402
from viewport import lookdev_optics as lo  # noqa: E402
from viewport import lookdev_quality as lq  # noqa: E402
from viewport import lookdev_occlusion  # noqa: E402
from viewport.lookdev_pass import LookdevPass  # noqa: E402
from viewport.lookdev_shaders import skin_sources  # noqa: E402

#: The direction every test lights from (studio azimuth / elevation, degrees): the box throws its shadow on the ground.
LIGHT = (200.0, 60.0)
NO_SHADOW = lq.RenderConfig(dataclasses.replace(ALL, soft_shadow=False, shadow=False, thickness=False), 1024, "every",
                            64, lq.KEY_SAMPLES, True, True)


def _lights(viewport, key: float, fill: float, rim: float = 0.0, size: float = 0.0) -> None:
    """The scene lit by key / fill / rim of these intensities, all three from `LIGHT` (rim from the opposite side),
    environment off (the lights alone)."""
    az, el = LIGHT
    viewport.set_shading("lookdev", _state(az, el, size, effects=ALL, studio=lo.EYE_STUDIO, env_intensity=0.0,
                                           key=lo.StudioLight(True, key, az, el, 6500.0, size),
                                           fill=lo.StudioLight(fill > 0.0, fill, az, el, 6500.0, size),
                                           rim=lo.StudioLight(rim > 0.0, rim, az + 180.0, el, 6500.0, size)))


def _sample(gl_window, viewport, config=STAGE3, index: int = 0) -> np.ndarray:
    """Sample `index` of a refinement drawn alone (`_render_lookdev` with its key and occlusion sample), read back."""
    from pyglet import gl

    gl_window.switch_to()
    gl.glViewport(*RECT)
    gl.glClearColor(0.0, 0.0, 0.0, 1.0)
    gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
    viewport.sync()
    viewport.set_lookdev_config(config)
    drawn = viewport.surface_render_mesh or viewport.render_mesh
    key_sample = viewport._key_sample(index, config.samples)
    viewport._render_lookdev(drawn, viewport.light_uniforms(), key_sample,
                             viewport._occ_sample(index, config.samples))
    return _read()[0]


def _with_occlusion(viewport, on: bool) -> None:
    viewport.lookdev_pass.occlusion = on


def test_an_empty_atlas_changes_nothing(gl_window):
    """Visibility 1 everywhere (the atlas cleared, no caster drawn): the OCCLUSION sample is the plain sample."""
    viewport = _scene(gl_window)
    try:
        _lights(viewport, 0.6, 0.8, 0.7)
        _with_occlusion(viewport, False)
        plain = _sample(gl_window, viewport)
        _with_occlusion(viewport, True)
        maps = viewport.lookdev_pass.occlusion_maps()
        render = maps._render
        maps._render = lambda casters, fbo, views=None: render(casters, fbo, [])  # clear only
        drawn = viewport.lookdev_pass.draws
        occluded = _sample(gl_window, viewport)
        assert maps.renders == 1 and viewport.lookdev_pass.draws > drawn
        assert any(len(k) in (18, 19) and k[17] for k in viewport.lookdev_pass.programs)
        assert np.abs(occluded - plain).max() <= 1
    finally:
        _release(viewport)


def test_the_fills_occlusion_is_the_keys_shadow_rule(gl_window):
    """A fill at the key's direction (size 0, the key dark) loses the pixels a key there shadows: the darkened masks
    agree and occlusion never brightens a pixel. The eye is taken out: the eye pass keeps fill and rim unoccluded
    (its socket changes ≤ 2.3 / 255 with occlusion, experiments/lookdev_occlusion), while the key shadows it."""
    viewport = _scene(gl_window)
    try:
        viewport.remove_object_entry("eye")
        _lights(viewport, 1.0, 0.0)
        key_lit = _sample(gl_window, viewport, NO_SHADOW)
        key_shadowed = _sample(gl_window, viewport)
        _lights(viewport, 0.0, 1.0)
        _with_occlusion(viewport, False)
        fill_lit = _sample(gl_window, viewport)
        _with_occlusion(viewport, True)
        fill_occluded = _sample(gl_window, viewport)
        key_mask = (key_lit - key_shadowed).max(axis=2) > 8
        fill_mask = (fill_lit - fill_occluded).max(axis=2) > 8
        assert fill_mask.sum() > 200, fill_mask.sum()
        iou = (key_mask & fill_mask).sum() / max((key_mask | fill_mask).sum(), 1)
        assert iou >= 0.98, iou
        assert (fill_occluded - fill_lit).max() <= 1
    finally:
        _release(viewport)


def test_the_atlas_renders_per_change_only(gl_window):
    """A refinement with hard fill and rim renders the atlas once; with soft ones once per sample; with fill and rim
    off never (no OCCLUSION draw). The working frame renders none."""
    viewport = _scene(gl_window)
    try:
        _lights(viewport, 1.0, 0.5, 0.5, size=0.0)
        viewport.sync()
        viewport.set_lookdev_config(WORKING, key=viewport.lookdev_signature((SIZE, SIZE), ("working",)))
        _meshes(gl_window, viewport)
        assert viewport.lookdev_pass.occ_maps is None
        for _ in range(lq.KEY_SAMPLES + 1):
            _refine(viewport)
            _meshes(gl_window, viewport)
        maps = viewport.lookdev_pass.occ_maps
        assert viewport.lookdev_pass.accum.n == lq.KEY_SAMPLES and maps.renders == 1
        _lights(viewport, 1.0, 0.5, 0.5, size=0.4)
        for _ in range(lq.KEY_SAMPLES + 1):
            _refine(viewport)
            _meshes(gl_window, viewport)
        assert viewport.lookdev_pass.accum.n == lq.KEY_SAMPLES and maps.renders == 1 + lq.KEY_SAMPLES
        _lights(viewport, 1.0, 0.0, 0.0, size=0.4)
        before = maps.renders
        for _ in range(lq.KEY_SAMPLES + 1):
            _refine(viewport)
            _meshes(gl_window, viewport)
        assert maps.renders == before
    finally:
        _release(viewport)


def test_the_samples_soft_fill_converges_between_hard_and_open(gl_window):
    """The refined mean with a soft fill (size 0.6) occludes less than a hard fill and more than none: the penumbra of
    the fill's disc."""
    viewport = _scene(gl_window)

    def refined(size: float, occlusion: bool) -> np.ndarray:
        _lights(viewport, 0.0, 1.0, size=size)
        _with_occlusion(viewport, occlusion)
        viewport._occ_sample_cache = None
        if viewport.lookdev_pass.accum is not None:  # the mean's key does not hold the dev switch: start again
            viewport.lookdev_pass.accum.key = None
        shown = None
        for _ in range(lq.KEY_SAMPLES + 1):
            _refine(viewport)
            shown = _meshes(gl_window, viewport)[0]
        assert viewport.lookdev_pass.accum.n == lq.KEY_SAMPLES
        return shown.astype(float)

    try:
        open_ = refined(0.6, False)
        soft = refined(0.6, True)
        hard_open = refined(0.0, False)
        hard = refined(0.0, True)
        mask = (hard_open - hard).max(axis=2) > 8
        assert mask.sum() > 200
        loss_hard = (hard_open - hard)[mask].mean()
        loss_soft = (open_ - soft)[mask].mean()
        assert 0.0 < loss_soft < loss_hard, (loss_soft, loss_hard)
    finally:
        _release(viewport)


# -- pure ----------------------------------------------------------------------------------------------------------

def test_the_program_key_and_sources():
    full = dict(albedo_map=False, env_spec=True, shadow=True, dual_lobe=True, area_spec=True)
    key = LookdevPass.program_key(**full, occlusion=True)
    assert len(key) == 18 and key[-3:] == (False, True, True)
    assert LookdevPass.program_key(**full) == LookdevPass.program_key(**full, occlusion=False)
    assert len(LookdevPass.program_key(**full)) == 17
    locations = {"position": 0, "normal": 1}
    on = skin_sources(locations, *key)[2][0]
    off = skin_sources(locations, *key[:-1])[2][0]
    assert "#define OCCLUSION 1" in on and "u_ld_occ" in on
    assert "OCCLUSION" not in off and "u_ld_occ" not in off
    with pytest.raises(ValueError):
        skin_sources(locations, False, True, False, occlusion=True)


# -- AD-040 §15.18: fill and rim through thin parts -----------------------------------------------------------------

def _backlit_rim(gl_window, rim: float):
    """The S4 scene (a thin slab and a thick block, seen face-on from +Z) with the key in front at zero intensity and
    the rim straight behind them: their visible faces get no direct light, only what shines through."""
    from tests.test_gl_lookdev_shadow import _backlit

    viewport = _backlit(gl_window, ALL)
    viewport.set_shading("lookdev", _state(0.0, 0.0, effects=ALL, env_intensity=0.0,
                                           key=lo.StudioLight(True, 0.0, 0.0, 0.0, 6500.0, 0.0),
                                           rim=lo.StudioLight(rim > 0.0, rim, 180.0, 0.0, 6500.0, 0.0)))
    return viewport


def test_the_rim_shines_through_a_thin_slab_and_not_a_thick_block(gl_window):
    """With OCC_THICKNESS (occlusion on, thickness on) the rim behind the slab lights its front face by the key's S4
    rule; the 0.8 block stays dark; occlusion off (or the rim off) leaves both dark: before §15.18 the rim never
    reached the backscatter."""
    from tests.test_gl_lookdev_shadow import BLOCK, SLAB, _front_pixels

    if not lookdev_occlusion.raw_unit_available():
        pytest.skip("no texture unit 16 in this context")
    viewport = _backlit_rim(gl_window, 1.0)
    try:
        _with_occlusion(viewport, False)
        off = _sample(gl_window, viewport)
        _with_occlusion(viewport, True)
        on = _sample(gl_window, viewport)
        assert any(len(k) == 19 and k[18] for k in viewport.lookdev_pass.programs)
        slab = _front_pixels(viewport, *SLAB)
        block = _front_pixels(viewport, *BLOCK)
        assert len(slab[0]) > 200 and len(block[0]) > 200
        assert off[slab].max() <= 2 and off[block].max() <= 2
        assert on[slab].mean() > 40, on[slab].mean()
        assert on[block].max() <= 2, on[block].max()
        viewport.set_shading("lookdev", _state(0.0, 0.0, effects=ALL, env_intensity=0.0,
                                               key=lo.StudioLight(True, 0.0, 0.0, 0.0, 6500.0, 0.0)))
        dark = _sample(gl_window, viewport)
        assert dark[slab].max() <= 2
    finally:
        _release(viewport)


def test_the_occ_thickness_key_and_sources():
    full = dict(albedo_map=False, env_spec=True, shadow=True, dual_lobe=True, area_spec=True)
    plain = LookdevPass.program_key(**full, thickness=True, occlusion=True)
    key = LookdevPass.program_key(**full, thickness=True, occlusion=True, occ_thickness=True)
    assert key[:-1] == plain and key[-1] is True and len(key) == 19
    assert LookdevPass.program_key(**full, thickness=False, occlusion=True, occ_thickness=True) == \
        LookdevPass.program_key(**full, thickness=False, occlusion=True)
    locations = {"position": 0, "normal": 1}
    on = skin_sources(locations, *key)[2][0]
    off = skin_sources(locations, *plain)[2][0]
    assert "#define OCC_THICKNESS 1" in on and "u_ld_occ_depth" in on
    assert "OCC_THICKNESS" not in off and "u_ld_occ_depth" not in off
