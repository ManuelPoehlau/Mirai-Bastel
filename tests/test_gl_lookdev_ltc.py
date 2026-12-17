"""GPU parity of AD-049's LTC highlight (`lookdev_shaders.LD_LTC_SRC`) against its NumPy twins in `lookdev_optics`
(E6): the disc's form factor (`ld_ltc_disc_form` / `ltc_disc_form`), one light's highlight (`ld_ltc_direct`) and the
three lights' (`ld_specular_area` / `ld_specular_ltc`, single and dual lobe), one fragment per input into an RGBA32F
target with the real LTC table on unit 5 (`LookdevPass.ltc_texture`). The `AREA_SPEC` body blocks in the real pass:
`tests/test_gl_lookdev_stage3.py::test_with_the_ltc_highlight_a_sample_draws_the_frames_highlight` and the pass's GL
tests (every skin key is `AREA_SPEC` by default).

Needs a real GL context, in its own process: `xvfb-run -a python -m pytest tests/test_gl_lookdev_ltc.py -q`."""

from __future__ import annotations

import tests._bootstrap  # noqa: F401

import numpy as np
import pytest

pyglet = pytest.importorskip("pyglet", reason="pyglet not installed")

from tests.test_gl_lookdev_parity import _f32, _pack, _Parity, _state, _unit  # noqa: E402
from viewport import eye_shaders as es  # noqa: E402
from viewport import lookdev_optics as lo  # noqa: E402
from viewport import lookdev_shaders as ls  # noqa: E402

N = 2048
LTC_FUNCS = {"disc_form": 0, "direct": 1, "specular_area": 2}

LTC_BODY = """
uniform samplerBuffer u_inputs;
uniform int u_width;
uniform int u_count;
uniform int u_func;
layout(location = 0) out vec4 out_value;
void main() {
    int i = int(gl_FragCoord.y) * u_width + int(gl_FragCoord.x);
    if (i >= u_count) { out_value = vec4(0.0); return; }
    vec4 a = texelFetch(u_inputs, 3 * i);
    vec4 b = texelFetch(u_inputs, 3 * i + 1);
    vec4 c = texelFetch(u_inputs, 3 * i + 2);
    vec3 o = vec3(0.0);
    if (u_func == 0) o = ld_ltc_disc_form(a, b.xyz, b.w);
    else if (u_func == 1) {
        float nv = max(dot(a.xyz, b.xyz), 1e-4);
        o = vec3(ld_ltc_direct(a.xyz, b.xyz, ld_ltc_frame(a.xyz, b.xyz), ld_ltc_matrix(a.w, nv),
                               ld_ltc_amplitude(a.w, nv), c.xyz, a.w, c.w, b.w));
    } else if (u_func == 2) {
        vec4 s = ld_specular_area(a.xyz, b.xyz, max(dot(a.xyz, b.xyz), 1e-4), c.x, c.y);
        o = s.rgb + u_ld_key_area_color * s.w;
    }
    out_value = vec4(o, 1.0);
}
"""


class _LtcParity(_Parity):
    def __init__(self, dual: bool) -> None:
        super().__init__()
        from pyglet.graphics.shader import Shader, ShaderProgram

        from viewport.lookdev_pass import LookdevPass

        self.program.delete()
        fragment = ("#version 330 core\n" + ("#define DUAL_LOBE\n" if dual else "") + ls.LD_BRDF_SRC
                    + ls.LD_COMMON_SKIN_SRC + ls.LD_AREA_SRC + ls.LD_DUAL_LOBE_SRC + ls.LD_LTC_SRC + LTC_BODY)
        self.program = ShaderProgram(Shader(es.FULLSCREEN_VERTEX_SRC, "vertex"), Shader(fragment, "fragment"))
        self.passes = LookdevPass()

    def run(self, func: str, inputs: np.ndarray, values: dict) -> np.ndarray:
        gl = self.gl
        gl.glActiveTexture(gl.GL_TEXTURE0 + ls.LTC_UNIT)
        gl.glBindTexture(gl.GL_TEXTURE_2D, self.passes.ltc_texture())
        gl.glActiveTexture(gl.GL_TEXTURE0)
        import tests.test_gl_lookdev_parity as parity_module

        saved = parity_module.FUNCS
        parity_module.FUNCS = LTC_FUNCS
        try:
            return super().run(func, inputs, dict(values, u_ld_ltc=ls.LTC_UNIT))
        finally:
            parity_module.FUNCS = saved
            gl.glActiveTexture(gl.GL_TEXTURE0 + ls.LTC_UNIT)
            gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
            gl.glActiveTexture(gl.GL_TEXTURE0)

    def release(self) -> None:
        self.passes.release()
        super().release()


@pytest.fixture(scope="module")
def window():
    try:
        win = pyglet.window.Window(width=64, height=64, visible=False)
    except Exception as exc:  # pragma: no cover - environment-dependent
        pytest.skip(f"no GL context available: {exc}")
    yield win
    win.close()


@pytest.fixture(scope="module")
def single(window):
    p = _LtcParity(False)
    yield p
    p.release()


@pytest.fixture(scope="module")
def dual(window):
    p = _LtcParity(True)
    yield p
    p.release()


def _inputs(seed: int):
    """Random shading points over the whole range: n, v (n.v down to grazing), l (also below the horizon),
    roughness 0 - 1, f0 0.02 - 0.08 and sizes 0 - 1 (an eighth exactly 0, an eighth inside the fade)."""
    rng = np.random.default_rng(seed)
    n = _unit(N, seed + 1)
    v = lo.eo.normalize(n + rng.normal(scale=0.7, size=(N, 3)))
    v = np.where((np.sum(n * v, -1) < 0.02)[:, None], lo.eo.normalize(v + n * 0.5), v)
    l = lo.eo.normalize(n + rng.normal(scale=0.9, size=(N, 3)))
    rough, f0, size = rng.uniform(0.0, 1.0, N), rng.uniform(0.02, 0.08, N), rng.uniform(0.0, 1.0, N)
    size[: N // 8] = 0.0
    size[N // 8: N // 4] = rng.uniform(0.0, ls.LTC_FADE_SIZE, N // 8)
    return n, v, l, rough, f0, size


def test_the_disc_form_factor_matches_its_twin(single):
    """`ld_ltc_disc_form`: (F / sin² sigma, F, the axis's z) for table matrices at random n.v / roughness and random
    discs (tan² sigma up to the largest key's) - the cubic's root and two Newton steps in float32 against float64."""
    rng = np.random.default_rng(21)
    m, _amp = lo.ltc_lookup(rng.uniform(0.0, 1.0, N), rng.uniform(0.0, 1.0, N))
    l = lo.eo.normalize(_unit(N, 22) + np.array([0.0, 0.0, 0.8]))  # mostly above the horizon, some below
    s = rng.uniform(0.0, 1.0, N) * ls.AREA_SIN_MAX
    tau = s * s / (1.0 - s * s)
    got = single.run("disc_form", _pack(m, np.c_[l, tau]), lo.frame_uniforms(_state()))
    ref = np.stack(lo.ltc_disc_form(_f32(m), _f32(l), _f32(tau)), -1)
    assert np.all(np.isfinite(got))
    err = np.abs(got - ref) / np.maximum(np.abs(ref), 1.0)
    assert err.max() < 5e-3, (err.max(axis=0), np.argmax(err, axis=0))  # 1.8e-3 over 200k inputs (llvmpipe)


def test_one_lights_highlight_matches_its_twin(single):
    """`ld_ltc_direct` (with the point lobe below the fade) against `lookdev_optics.ld_ltc_direct`: the table's
    bilinear fetch, the clipped sphere and the Fresnel at the disc's centre - within 1 % of the larger of the value
    and 1 (a GPU's bilinear weights may be 8-bit fixed point)."""
    n, v, l, rough, f0, size = _inputs(31)
    got = single.run("direct", _pack(np.c_[n, rough], np.c_[v, f0], np.c_[l, size]), lo.frame_uniforms(_state()))[:, 0]
    ref = lo.ld_ltc_direct(_f32(n), _f32(v), _f32(l), _f32(rough), _f32(size), _f32(f0))
    assert np.all(np.isfinite(got)) and float(ref.max()) > 1.0
    err = np.abs(got - ref) / np.maximum(np.abs(ref), 1.0)
    assert np.percentile(err, 99) < 2e-3 and err.max() < 1e-2, (np.percentile(err, 99), err.max())
    # size 0 is the point light's `direct_specular` (no jump at the fade's start)
    point = lo.direct_specular(_f32(n), _f32(v), _f32(l), lo.ld_lobe(_f32(rough), 0.0), _f32(f0))
    zero = size == 0.0
    assert np.abs(got[zero] - point[zero]).max() < 1e-3 * max(1.0, float(point[zero].max()))


@pytest.mark.parametrize("lobes", ["single", "dual"])
def test_the_three_lights_highlights_match_their_twin(single, dual, lobes):
    """`ld_specular_area` (rgb + the key's colour x w, as the body adds them) with the frame's three lights at sizes
    0.45 / 0.25 / 1 against `ld_specular_ltc` - single and dual lobe."""
    p = single if lobes == "single" else dual
    values = lo.frame_uniforms(_state(key=lo.StudioLight(True, 1.6, 45.0, 30.0, 5600.0, 0.45),
                                      fill=lo.StudioLight(True, 0.7, -60.0, 5.0, 6500.0, 0.25),
                                      rim=lo.StudioLight(True, 1.4, -150.0, 25.0, 7500.0, 1.0)))
    n, v, _l, rough, f0, _size = _inputs(41)
    zero = np.zeros(N)
    got = p.run("specular_area", _pack(np.c_[n, zero], np.c_[v, zero], np.c_[rough, f0]), values)
    ref = lo.ld_specular_ltc(_f32(n), _f32(v), _f32(rough), _f32(f0), values, dual=lobes == "dual")
    assert np.all(np.isfinite(got)) and float(ref.max()) > 1.0
    err = np.abs(got - ref) / np.maximum(np.abs(ref), 1.0)
    assert np.percentile(err, 99) < 2e-3 and err.max() < 1e-2, (np.percentile(err, 99), err.max())
