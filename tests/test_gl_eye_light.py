"""AD-039 §29 (Manu 2027-01-02, „Lidschatten und weicher Übergang“): the eye's own wrap and, in a Stage-3 sample, fill,
rim and environment kept off the eye by what is in the way.

- the wrap opens the band past the terminator, warm, and never darkens; a set 0 draws the program of before;
- a plate over the eye darkens it under fill and environment, never brightens a pixel, and nothing in the way (the
  atlases cleared) changes nothing; the working frame never occludes;
- „Augen-Schatten“ off or the pass's occlusion off: no occluded eye program and no environment atlas;
- programs and atlases exist after the preparation, a refinement compiles nothing; the GL state is left as found;
- the sources (pure): the defines bring the new code, without them nothing of it is there; the directions.

Needs a real GL context, in its own process: `xvfb-run -a python -m pytest tests/test_gl_eye_light.py -q`."""

from __future__ import annotations

import dataclasses

import tests._bootstrap  # noqa: F401

import numpy as np
import pytest

pyglet = pytest.importorskip("pyglet", reason="pyglet not installed")

from mirai.eye_object import DEFAULT_EYE, DEFAULT_LOOK, cornea_triangles, shell_mesh  # noqa: E402
from tests.test_gl_lookdev_accum import _meshes  # noqa: E402
from tests.test_gl_lookdev_occlusion import _sample  # noqa: E402
from tests.test_gl_lookdev_quality import ALL  # noqa: E402
from tests.test_gl_lookdev_shadow import _box, _state, gl_window  # noqa: E402,F401
from tests.test_gl_lookdev_stage3 import EYE_MODEL, STAGE3, WORKING, _refine, _working  # noqa: E402
from tests.test_gl_lookdev_stored import _release, _scene  # noqa: E402
from viewport import eye_shaders as es  # noqa: E402
from viewport import lookdev_optics as lo  # noqa: E402
from viewport import lookdev_quality as lq  # noqa: E402
from viewport.eye_pass import EyeDraw  # noqa: E402
from viewport.lookdev_pass import LookDraw  # noqa: E402
from viewport.material import DEFAULT_FINISH  # noqa: E402

GREY = (0.6, 0.6, 0.6)
#: A slab just above the eye (centre 0.5 / 0.3 / 0.6, radius 0.4): a brow over the whole ball.
BROW = ((0.0, 0.75, 0.1), (1.0, 0.8, 1.1))


def _eye_scene(gl_window, wrap=0.0, key=0.0, fill=0.0, env=0.0, effects=ALL, brow=True):
    viewport = _scene(gl_window)
    spec = dataclasses.replace(DEFAULT_EYE, look=dataclasses.replace(DEFAULT_LOOK, wrap=wrap))
    viewport.set_object_entry("eye", shell_mesh(spec), GREY, model_matrix=EYE_MODEL, finish=DEFAULT_FINISH,
                              eye=EyeDraw(spec, None, GREY, DEFAULT_FINISH, cornea_triangles()))
    if brow:
        viewport.set_object_entry("brow", _box(*BROW), GREY, look=LookDraw(GREY, roughness=1.0, specular=0.0))
    viewport.set_shading("lookdev", _state(200.0, 60.0, 0.0, effects=effects, studio=lo.EYE_STUDIO, env_intensity=env,
                                           key=lo.StudioLight(key > 0.0, key, 110.0, 20.0, 6500.0, 0.0),
                                           fill=lo.StudioLight(fill > 0.0, fill, 10.0, 75.0, 6500.0, 0.0),
                                           rim=lo.StudioLight(False, 0.0, 0.0, 0.0, 6500.0, 0.0)))
    return viewport


def _spy(viewport) -> list:
    """The eye draws' `occlusion` argument, recorded."""
    seen, draw = [], viewport.eye_pass.draw

    def spy(*args, **kwargs):
        seen.append(kwargs.get("occlusion"))
        return draw(*args, **kwargs)

    viewport.eye_pass.draw = spy
    return seen


def _eye_mask(gl_window, viewport) -> np.ndarray:
    """The eye's pixels: those its draw changes against the scene without an eye."""
    lit = _sample(gl_window, viewport)
    entry = viewport.eye_pass.draw
    viewport.eye_pass.draw = lambda *a, **k: True
    try:
        without = _sample(gl_window, viewport)
    finally:
        viewport.eye_pass.draw = entry
    return np.abs(lit - without).max(axis=2) > 2


def test_the_wrap_opens_the_band_past_the_terminator_warm_and_never_darkens(gl_window):
    frames = {}
    for wrap in (0.0, None, 0.6):
        viewport = _eye_scene(gl_window, wrap=wrap, key=1.2, brow=False)
        try:
            frames[wrap] = _sample(gl_window, viewport).astype(int)
            assert any("EYE_WRAP" in k for k in viewport.eye_pass.programs) == (wrap != 0.0)
        finally:
            _release(viewport)
    start, wide = frames[None] - frames[0.0], frames[0.6] - frames[0.0]
    assert start.min() >= -1 and wide.min() >= -1
    assert (start.max(-1) > 3).sum() > 50 and wide.sum() > start.sum() > 0  # unset: the start value is at work
    band = wide.max(-1) > 8
    assert wide[..., 0][band].mean() > wide[..., 2][band].mean()  # the skin's warm tint


@pytest.mark.parametrize("light", [{"fill": 1.0}, {"env": 1.0}])
def test_what_is_in_the_way_darkens_the_eye_and_never_brightens_it(gl_window, light):
    viewport = _eye_scene(gl_window, **light)
    try:
        viewport.lookdev_pass.occlusion = False  # the mask from the open light: occluded, the eye may be black
        eye = _eye_mask(gl_window, viewport)
        viewport.lookdev_pass.occlusion = True
        occluded = _sample(gl_window, viewport).astype(int)
        assert any("EYE_OCC" in k for k in viewport.eye_pass.programs)
        viewport.lookdev_pass.occlusion = False
        open_ = _sample(gl_window, viewport).astype(int)
        loss = (open_ - occluded)[eye]
        assert eye.sum() > 200 and loss.min() >= -1
        assert (loss.max(-1) > 8).mean() > 0.2, (loss.max(-1) > 8).mean()
    finally:
        _release(viewport)


def test_empty_atlases_change_nothing(gl_window):
    viewport = _eye_scene(gl_window, wrap=0.3, key=0.5, fill=0.8, env=1.0)
    try:
        passes = viewport.lookdev_pass
        passes.occlusion = False
        plain = _sample(gl_window, viewport).astype(int)
        passes.occlusion = True
        for maps in (passes.occlusion_maps(), passes.eye_env_maps()):
            render = maps._render
            maps._render = lambda casters, fbo, views=None, render=render: render(casters, fbo, [])  # clear only
        assert np.abs(_sample(gl_window, viewport).astype(int) - plain).max() <= 1
        assert passes.eye_env.renders == 1
    finally:
        _release(viewport)


def test_only_a_sample_with_the_eye_shadow_occludes_the_eye(gl_window):
    viewport = _eye_scene(gl_window, fill=0.8, env=1.0)
    try:
        seen = _spy(viewport)
        _working(gl_window, viewport)
        assert seen and all(o is None for o in seen) and viewport.lookdev_pass.eye_env is None
        seen.clear()
        _refine(viewport)
        _meshes(gl_window, viewport)
        assert seen and all(o is not None and all(o) for o in seen)
    finally:
        _release(viewport)
    off = dataclasses.replace(ALL, eye_shadow=False)
    viewport = _eye_scene(gl_window, fill=0.8, env=1.0, effects=off)
    try:
        seen = _spy(viewport)
        _sample(gl_window, viewport)
        assert all(o is None for o in seen) and viewport.lookdev_pass.eye_env is None
        assert not any("EYE_OCC" in k for k in viewport.eye_pass.programs)
    finally:
        _release(viewport)


def test_the_preparation_covers_a_whole_refinement_and_the_gl_state_stays(gl_window):
    from gui.imgui_layer import snapshot_gl_state
    from pyglet import gl

    viewport = _eye_scene(gl_window, wrap=None, key=0.5, fill=0.8, env=1.0)
    try:
        viewport.sync()
        viewport.set_lookdev_config(WORKING, reachable=(WORKING, STAGE3))
        while viewport.lookdev_prepare_needed():
            viewport.prepare_lookdev()
        keys = set(viewport.eye_pass.programs)
        assert any("EYE_OCC" in k and "EYE_WRAP" in k for k in keys) and viewport.lookdev_pass.eye_env is not None
        targets = viewport.lookdev_pass.eye_env._targets
        _working(gl_window, viewport)
        gl.glUseProgram(0)
        before = snapshot_gl_state()
        for _ in range(lq.KEY_SAMPLES):
            _refine(viewport)
            _meshes(gl_window, viewport)
        assert set(viewport.eye_pass.programs) == keys  # compiled nothing
        assert viewport.lookdev_pass.eye_env._targets is targets
        assert viewport.lookdev_pass.eye_env.renders == lq.KEY_SAMPLES  # its own directions per sample
        assert snapshot_gl_state() == before and gl.glGetError() == gl.GL_NO_ERROR
    finally:
        _release(viewport)


# -- pure ----------------------------------------------------------------------------------------------------------

def test_the_sources_hold_the_new_code_only_with_the_defines():
    args = ({"position": 0, "normal": 1}, "V2", 3, "studio", False)
    full = dict(look=True, iris=True, lookdev=True, ld_shadow=True, area_diffuse=True)
    plain = es.shell_sources(*args, **full)
    assert not any("EYE_LIT" in s or "EYE_OCC" in s or "u_eye_wrap" in s for s, _kind in plain)
    wrapped = "".join(s for s, _kind in es.shell_sources(*args, **full, wrap=True))
    assert "#define EYE_LIT 1" in wrapped and "EYE_OCC" not in wrapped and "u_ld_eye_env" not in wrapped
    occluded = "".join(s for s, _kind in es.shell_sources(*args, **full, occlusion=True))
    assert "#define EYE_OCC 1" in occluded and "#define EYE_LIT 1" in occluded and "u_ld_eye_env" in occluded
    # without the key's shadow or the room there is nothing to occlude, without the room nothing to wrap
    assert es.shell_sources(*args, look=True, lookdev=True, occlusion=True) == es.shell_sources(*args, look=True,
                                                                                                lookdev=True)
    assert es.shell_sources(*args, look=True, wrap=True, occlusion=True) == es.shell_sources(*args, look=True)


def test_the_samples_directions_together_cover_the_hemisphere_evenly():
    axis = np.array([0.3, 0.2, 0.9])
    axis /= np.linalg.norm(axis)
    each = [lo.eye_env_directions(axis, k, 16, 4) for k in range(16)]
    dirs = np.concatenate(each)
    assert dirs.shape == (64, 3) and np.allclose(np.linalg.norm(dirs, axis=1), 1.0)
    heights = np.sort(dirs @ axis)
    assert np.allclose(np.diff(heights), 1.0 / 64) and heights[0] > 0.0  # uniform over the solid angle
    assert np.allclose(dirs.mean(axis=0), 0.5 * axis, atol=0.02)
    assert all(np.ptp(d @ axis) > 0.7 for d in each)  # every sample spans high and low
