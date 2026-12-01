"""`progressive_gl` in a hidden pyglet window (needs a display: `xvfb-run -a`): the stored frame writes back the exact
colour and depth (both depth copies), the accumulator holds the linear mean of its frames in every format and mode, the
GL state is left as found, and timestamps / the timed helper work."""

import numpy as np
import pytest

import progressive_gl as pg
import progressive_math as pm

SIZE = (64, 48)
#: The depth written back through `gl_FragDepth` (a float) may land a few units of the 24-bit buffer off: llvmpipe
#: measured 2 (2026-11-30). The probe reports the real figure per driver (E-2 "check").
DEPTH_ULPS = 4

SCENE_VS = """#version 330 core
const vec2 P[3] = vec2[3](vec2(-0.9, -0.8), vec2(0.8, -0.6), vec2(0.1, 0.9));
const float Z[3] = float[3](-0.7, 0.2, 0.6);
out vec3 v_c;
void main() { v_c = vec3(float(gl_VertexID == 0), float(gl_VertexID == 1), float(gl_VertexID == 2));
              gl_Position = vec4(P[gl_VertexID], Z[gl_VertexID], 1.0); }
"""
SCENE_FS = """#version 330 core
in vec3 v_c;
out vec4 o;
void main() { o = vec4(v_c * 0.8 + 0.1, 1.0); }
"""


@pytest.fixture(scope="module")
def window():
    import pyglet

    win = pyglet.window.Window(width=SIZE[0], height=SIZE[1], visible=False)
    win.switch_to()
    yield win
    win.close()


def draw_scene():
    """A shaded triangle with varying depth over a grey clear."""
    from pyglet import gl
    from pyglet.graphics.shader import Shader, ShaderProgram

    prog = ShaderProgram(Shader(SCENE_VS, "vertex"), Shader(SCENE_FS, "fragment"))
    gl.glViewport(0, 0, *SIZE)
    gl.glClearColor(0.3, 0.3, 0.3, 1.0)
    gl.glClearDepth(1.0)
    gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
    gl.glEnable(gl.GL_DEPTH_TEST)
    gl.glDepthFunc(gl.GL_LESS)
    prog.use()
    pg._Quad.draw()  # the empty VAO: the vertex shader makes the triangle from gl_VertexID
    prog.stop()
    prog.delete()
    gl.glDisable(gl.GL_DEPTH_TEST)
    gl.glFinish()


def bindings():
    from pyglet import gl

    out = []
    for name in (gl.GL_CURRENT_PROGRAM, gl.GL_DRAW_FRAMEBUFFER_BINDING, gl.GL_READ_FRAMEBUFFER_BINDING,
                 gl.GL_ACTIVE_TEXTURE, gl.GL_DEPTH_FUNC, gl.GL_DEPTH_WRITEMASK):
        v = gl.GLint()
        gl.glGetIntegerv(name, v)
        out.append(v.value)
    out += [bool(gl.glIsEnabled(c)) for c in (gl.GL_DEPTH_TEST, gl.GL_BLEND)]
    return out


@pytest.mark.parametrize("mode", pg.StoredFrame.DEPTH_MODES)
def test_the_stored_frame_writes_back_the_same_colour_and_depth(window, mode):
    from pyglet import gl

    draw_scene()
    colour, depth = pg.read_rgba8(SIZE), pg.read_depth(SIZE)
    assert (depth < 1.0).mean() > 0.2 and len(np.unique(depth[depth < 1.0])) > 50  # a real depth ramp
    stored = pg.StoredFrame(SIZE, mode)
    assert stored.complete
    stored.store(key="k")
    assert stored.valid and stored.key == "k"
    gl.glClearColor(1.0, 0.0, 0.0, 1.0)
    gl.glClearDepth(0.25)
    gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
    gl.glClearDepth(1.0)
    before = bindings()
    stored.composite()
    gl.glFinish()
    assert bindings() == before
    assert np.array_equal(pg.read_rgba8(SIZE), colour)
    assert np.abs(pg.read_depth(SIZE) - depth).max() <= DEPTH_ULPS * 2.0 ** -24
    assert gl.glGetError() == 0
    stored.release()


def test_without_depth_the_composite_leaves_the_depth_buffer(window):
    from pyglet import gl

    draw_scene()
    stored = pg.StoredFrame(SIZE)
    stored.store()
    gl.glClearDepth(0.25)
    gl.glClear(gl.GL_DEPTH_BUFFER_BIT)
    gl.glClearDepth(1.0)
    stored.composite(depth=False)
    gl.glFinish()
    assert np.allclose(pg.read_depth(SIZE), 0.25, atol=1e-6)
    stored.release()


def frames(count, seed=3):
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(count):
        img = rng.integers(0, 256, (SIZE[1], SIZE[0], 4), dtype=np.uint8)
        img[..., 3] = 255
        out.append(img)
    return out


@pytest.mark.parametrize("fmt", pg.Accumulator.FORMATS)
@pytest.mark.parametrize("mode", pg.Accumulator.MODES)
def test_the_accumulator_holds_the_linear_mean(window, fmt, mode):
    from pyglet import gl

    images = frames(9)
    textures = [pg.upload_rgba8(img) for img in images]
    acc = pg.Accumulator(SIZE, fmt, mode)
    assert acc.complete
    for cycle in range(2):  # a reset starts a new mean
        acc.reset()
        for tex in textures[: 5 + cycle * 4]:
            acc.add(tex)
    expected = pm.running_mean([pm.srgb_decode(img[..., :3] / 255.0) for img in images])
    got = acc.read()
    tolerance = 2e-3 if fmt == "rgba16f" else 2e-4  # half floats: 11 bits of mantissa
    assert np.abs(got - expected).max() < tolerance
    target_tex, target_fbo, ok = pg.colour_target(SIZE)
    assert ok
    acc.composite(target_fbo=target_fbo)
    shown = pg.read_rgba8(SIZE, target_fbo)[..., :3].astype(int)
    assert np.abs(shown - pm.to8(pm.srgb_encode(expected)).astype(int)).max() <= 1
    assert np.array_equal(pm.average_display([i[..., :3] for i in images], "post").astype(int).clip(0, 255),
                          pm.to8(pm.srgb_encode(expected)))
    assert gl.glGetError() == 0
    pg.delete_target(target_tex, target_fbo)
    for tex in textures:
        pg._delete((tex,))
    acc.release()


@pytest.mark.parametrize("mode", pg.Accumulator.MODES)
def test_the_float_accumulator_holds_the_mean_of_the_light(window, mode):
    """averaging="inv": the tone curve undone per frame (values above 1 kept in RGBA16F), applied on the composite -
    the display equals `average_display(..., "inv")`."""
    from pyglet import gl

    images = frames(6, seed=9)
    images[0][:8, :8, :3] = 254  # near white: large values after undoing the tone curve
    textures = [pg.upload_rgba8(img) for img in images]
    acc = pg.Accumulator(SIZE, "rgba16f", mode, averaging="inv")
    for tex in textures:
        acc.add(tex)
    expected = pm.running_mean([pm.untone(pm.srgb_decode(img[..., :3] / 255.0)) for img in images])
    assert expected.max() > 1.0
    got = acc.read()
    assert np.abs(got - expected).max() <= 5e-3 * max(1.0, float(expected.max()))  # half floats, 6 blended adds
    target_tex, target_fbo, ok = pg.colour_target(SIZE)
    acc.composite(target_fbo=target_fbo)
    shown = pg.read_rgba8(SIZE, target_fbo)[..., :3].astype(int)
    want = pm.average_display([i[..., :3] for i in images], "inv").astype(int)
    assert np.abs(shown - want).max() <= 1
    assert gl.glGetError() == 0
    pg.delete_target(target_tex, target_fbo)
    pg._delete(textures)
    acc.release()


def test_the_accumulator_of_the_window_frame_and_its_depth(window):
    """The probe's path: copy the drawn frame, add it, composite the mean with the stored depth."""
    from pyglet import gl

    draw_scene()
    colour, depth = pg.read_rgba8(SIZE), pg.read_depth(SIZE)
    stored = pg.StoredFrame(SIZE)
    stored.store()
    acc = pg.Accumulator(SIZE)
    for _ in range(3):
        acc.copy_frame()
        acc.add()
    gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
    acc.composite(depth_texture=stored.depth)
    gl.glFinish()
    assert np.abs(pg.read_rgba8(SIZE).astype(int) - colour.astype(int)).max() <= 1
    assert np.abs(pg.read_depth(SIZE) - depth).max() <= DEPTH_ULPS * 2.0 ** -24
    acc.release()
    stored.release()


def test_timestamps_and_the_timed_helper(window):
    from pyglet import gl

    stamps = pg.Stamps()
    query = gl.GLuint()
    gl.glGenQueries(1, query)

    def work():
        stamps.mark("a")
        draw_scene()
        stamps.mark("b")

    gpu, wall = pg.timed(query.value, work)
    marks = stamps.take()
    assert set(marks) == {"a", "b"} and marks["b"] >= marks["a"]
    assert pg.Stamps.ms(marks, "a", "b") >= 0.0 and pg.Stamps.ms(marks, "a", "missing") is None
    assert gpu >= 0.0 and wall >= 0.0
    stamps.mark("c")  # the pool is reused after take()
    gl.glFinish()
    assert set(stamps.take()) == {"c"}
    stamps.release()
