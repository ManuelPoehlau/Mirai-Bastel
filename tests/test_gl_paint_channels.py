"""AD-037 §15 (Phase 5): the painted channels in the real GL path - live maps (`LiveTexture`) on the skin, in the painted
scale (128 = the material's value): a neutral channel changes no pixel, a painted roughness / specular / translucency of
byte b equals the material at value x b / 128, the specular is capped at level 1's F0, the relief's UV gradient tilts the
normal as its twin, the GL state is as found (units 13 / 14 unbound).

Needs a real GL context, in its own process: `xvfb-run -a python -m pytest tests/test_gl_paint_channels.py -q`."""

from __future__ import annotations

import ctypes
import dataclasses

import tests._bootstrap  # noqa: F401

import numpy as np
import pytest

pyglet = pytest.importorskip("pyglet", reason="pyglet not installed")

from mirai.paint.channels import PAINTED_MAP_SCALE  # noqa: E402
from mirai.viewport.camera import OrbitCamera  # noqa: E402
from tests.test_gl_lookdev_maps import (MATTE, _centre, _draw, _matte_value, _plane, _release,  # noqa: E402,F401
                                        _state, _viewport, gl_window)
from viewport import lookdev_shaders as ls  # noqa: E402
from viewport.lookdev_pass import LookDraw  # noqa: E402
from viewport.live_texture import LiveTexture  # noqa: E402


def _live(value, size: int = 8) -> LiveTexture:
    rgba = np.zeros((size, size, 4), np.uint8)
    rgba[..., :3] = np.asarray(value, dtype=np.uint8)[..., None] if np.ndim(value) == 2 else value
    rgba[..., 3] = 255
    return LiveTexture(np.ascontiguousarray(rgba), mipmaps="frame")


def _painted(look: LookDraw, **maps) -> LookDraw:
    scales = {f"{kind[:-4]}_map_scale": PAINTED_MAP_SCALE for kind in maps if kind != "relief_map"}
    return dataclasses.replace(look, **maps, **scales)


def test_neutral_channels_change_no_pixel(gl_window):
    camera = OrbitCamera(target=(0.0, 0.0, 0.0), distance=3.5, yaw=0.4, pitch=0.7)
    glossy = LookDraw((0.6, 0.5, 0.4), roughness=0.4, specular=0.6, backscatter=0.5)
    viewport = _viewport(gl_window, _plane(), glossy, camera)
    state = _state(key_az=200.0, key_el=35.0)
    plain = _draw(gl_window, viewport, glossy, state)
    painted = _painted(glossy, roughness_map=_live(128), specular_map=_live(128), translucency_map=_live(128),
                       relief_map=_live(128))
    frame = _draw(gl_window, viewport, painted, state)
    assert any(len(key) == 17 and key[12:14] == (True, True) for key in viewport.lookdev_pass.programs)  # AD-049 key
    assert plain.max() > 40 and np.abs(frame - plain).max() <= 1
    _release(viewport)


def test_painted_roughness_and_specular_scale_the_materials_values(gl_window):
    camera = OrbitCamera(target=(0.0, 0.0, 0.0), distance=3.5, yaw=0.0, pitch=0.6)
    glossy = LookDraw((0.4, 0.4, 0.4), roughness=0.6, specular=0.5)
    viewport = _viewport(gl_window, _plane(), glossy, camera)
    state = _state(key_az=180.0, key_el=35.0)  # a highlight on the plane
    half_rough = _draw(gl_window, viewport, _painted(glossy, roughness_map=_live(64)), state)
    same = _draw(gl_window, viewport, dataclasses.replace(glossy, roughness=0.3), state)
    assert np.abs(half_rough - same).max() <= 1
    double_rough = _draw(gl_window, viewport, _painted(glossy, roughness_map=_live(192)), state)
    assert np.abs(double_rough - _draw(gl_window, viewport, dataclasses.replace(glossy, roughness=0.9), state)).max() <= 1
    more_spec = _draw(gl_window, viewport, _painted(glossy, specular_map=_live(192)), state)
    assert np.abs(more_spec - _draw(gl_window, viewport, dataclasses.replace(glossy, specular=0.75), state)).max() <= 1
    capped = _draw(gl_window, viewport, _painted(dataclasses.replace(glossy, specular=0.8), specular_map=_live(255)),
                   state)
    assert np.abs(capped - _draw(gl_window, viewport, dataclasses.replace(glossy, specular=1.0), state)).max() <= 1
    plain = _draw(gl_window, viewport, glossy, state)
    assert np.abs(more_spec - plain).max() > 5
    _release(viewport)


def test_painted_translucency_scales_the_backscatter(gl_window):
    backlit = LookDraw((0.7, 0.6, 0.5), roughness=1.0, specular=0.0, backscatter=0.5)
    viewport = _viewport(gl_window, _plane(), backlit, OrbitCamera(target=(0.0, 0.0, 0.0), distance=3.5, yaw=0.0,
                                                                   pitch=0.5))
    state = _state(key_az=0.0, key_el=-40.0)
    double = _draw(gl_window, viewport, _painted(backlit, translucency_map=_live(255)), state)
    scaled = _draw(gl_window, viewport, dataclasses.replace(backlit, backscatter=0.5 * 255 / 128), state)
    assert np.abs(double - scaled).max() <= 1
    _release(viewport)


def test_the_relief_gradient_tilts_the_normal_as_its_twin(gl_window, monkeypatch):
    monkeypatch.setattr(ls, "RELIEF_DEPTH_UV", 1.0)  # a measurable tilt over the whole plane (the product's is fine)
    size = 64
    ramp = np.repeat((64 + 2 * np.arange(size))[:, None], size, axis=1)  # rows = v: the height rises toward +v = +Z
    relief = _live(ramp, size)
    viewport = _viewport(gl_window, _plane(), MATTE)
    state = _state(key_az=0.0, key_el=45.0)  # the key toward +Z
    plain = _centre(_draw(gl_window, viewport, MATTE, state))
    tilted = _centre(_draw(gl_window, viewport, dataclasses.replace(MATTE, relief_map=relief), state))
    grad = (2.0 / 255.0) * size * (255.0 / 127.0)  # the shader's: texel value per UV, as a height in [-1, 1]
    normal = np.array([0.0, 1.0, 0.0]) + np.array([0.0, 0.0, 1.0]) * (-grad * 1.0)
    expected = _matte_value(state, normal)[0]
    assert abs(tilted[0] - expected) <= 2 and tilted[0] < plain[0] - 8
    flat = _centre(_draw(gl_window, viewport, dataclasses.replace(MATTE, relief_map=_live(200)), state))
    assert np.abs(flat - plain).max() <= 1  # a constant height has no gradient
    _release(viewport)


def test_a_painted_frame_leaves_units_13_and_14_unbound(gl_window):
    from pyglet import gl

    look = _painted(MATTE, specular_map=_live(100), relief_map=_live(140))
    viewport = _viewport(gl_window, _plane(), look)
    _draw(gl_window, viewport, look, _state())
    for unit in (ls.MAP_UNITS["specular"], ls.MAP_UNITS["relief"]):
        gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
        bound = gl.GLint()
        gl.glGetIntegerv(gl.GL_TEXTURE_BINDING_2D, ctypes.byref(bound))
        assert bound.value == 0
    gl.glActiveTexture(gl.GL_TEXTURE0)
    assert gl.glGetError() == gl.GL_NO_ERROR
    _release(viewport)


@pytest.mark.parametrize("normal_map, regions", [(False, False), (True, True)])
def test_the_painted_maps_compile_beside_every_other_effect(gl_window, normal_map, regions):
    """Every skin variant a room can ask for with the painted specular / relief maps links (with and without the
    normal map's `LD_GEO_NORMAL` path; the region slots assign `u_f0` before the specular map scales it)."""
    from viewport.lookdev_pass import LookdevPass

    gl_window.switch_to()
    lookdev = LookdevPass()
    for albedo_map in (False, True):
        program = lookdev.program(albedo_map, True, shadow=True, dual_lobe=True, thickness=True, roughness_map=True,
                                  normal_map=normal_map, translucency_map=True, cube_env=True, regions=regions,
                                  area_diffuse=True, soft_shadow=True, specular_map=True, relief_map=True)
        assert program is not None
    for program in lookdev.programs.values():
        program.delete()
