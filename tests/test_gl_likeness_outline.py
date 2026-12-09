"""AD-042 M4a (§19) in the real GL path: the outline on a known edge (± 1 px), the inner contours and the mask on a
known depth picture, the frame byte-identical with the outline off, GL hygiene (G3 pattern, unit 15 included), the
capture without the outline, Worklight and LookDev, the fallback when the depth copy fails.

Needs a real GL context, in its own process: `xvfb-run -a python -m pytest tests/test_gl_likeness_outline.py -q`."""

from __future__ import annotations

import ctypes

import tests._bootstrap  # noqa: F401

import numpy as np
import pytest

pyglet = pytest.importorskip("pyglet", reason="pyglet not installed")

from gui.imgui_layer import snapshot_gl_state  # noqa: E402
from tests.test_gl_likeness_backdrop import (  # noqa: E402
    CLEAR, _app, _camera, _crop, _frame, _gate_px, _load, _texture_state, gl_window,  # noqa: F401 (fixture)
)
from viewport.outline import Outline  # noqa: E402

CYAN = np.array([0, 255, 255])
NEAR, FAR = 1.0, 100.0


def _perspective(near: float = NEAR, far: float = FAR) -> list[float]:
    m = [0.0] * 16
    m[0] = m[5] = 1.0
    m[10] = -(far + near) / (far - near)
    m[11] = -1.0
    m[14] = -(2.0 * far * near) / (far - near)
    return m


def _unit15_state() -> tuple:
    from pyglet import gl

    def geti(name):
        value = gl.GLint()
        gl.glGetIntegerv(name, value)
        return value.value

    active = geti(gl.GL_ACTIVE_TEXTURE)
    gl.glActiveTexture(gl.GL_TEXTURE15)
    state = (geti(gl.GL_TEXTURE_BINDING_2D), geti(gl.GL_SAMPLER_BINDING))
    gl.glActiveTexture(active)
    box = (gl.GLint * 4)()
    gl.glGetIntegerv(gl.GL_SCISSOR_BOX, box)
    return state + (active, tuple(box))


def _near_set(mask: np.ndarray, radius: int = 1) -> np.ndarray:
    """Every pixel within `radius` (square) of a True pixel."""
    out = np.zeros_like(mask)
    h, w = mask.shape
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] |= \
                mask[max(-dy, 0):h + min(-dy, 0), max(-dx, 0):w + min(-dx, 0)]
    return out


def _edge(model: np.ndarray) -> np.ndarray:
    """The model's outermost pixels: model pixels with a background pixel among their 8 neighbours."""
    return model & _near_set(~model)


# -- the pass on a known depth picture -------------------------------------------------------------------------------

SIDE = 128


def _depth_picture(gl_window, rects) -> None:
    """Clear colour (black) and depth (1.0), then each `(x, y, w, h, depth)` rectangle as a scissored depth clear."""
    from pyglet import gl

    gl_window.switch_to()
    gl.glViewport(0, 0, SIDE, SIDE)
    gl.glClearColor(0.0, 0.0, 0.0, 1.0)
    gl.glClearDepth(1.0)
    gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
    gl.glEnable(gl.GL_SCISSOR_TEST)
    for x, y, w, h, depth in rects:
        gl.glScissor(x, y, w, h)
        gl.glClearDepth(depth)
        gl.glClear(gl.GL_DEPTH_BUFFER_BIT)
    gl.glClearDepth(1.0)
    gl.glDisable(gl.GL_SCISSOR_TEST)


def _drawn(passes, outline) -> np.ndarray:
    """The pass over the depth picture; returns the pixels it coloured (bottom row first, GL order)."""
    from pyglet import gl

    gl.glClear(gl.GL_COLOR_BUFFER_BIT)  # the depth picture stays
    assert passes.draw(outline, _perspective())
    rgb = (gl.GLubyte * (SIDE * SIDE * 4))()
    gl.glReadPixels(0, 0, SIDE, SIDE, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, rgb)
    out = np.frombuffer(rgb, np.uint8).reshape(SIDE, SIDE, 4)
    assert gl.glGetError() == gl.GL_NO_ERROR
    return np.any(out[..., :3] > 0, axis=-1)


def _rect_mask(x, y, w, h) -> np.ndarray:
    mask = np.zeros((SIDE, SIDE), bool)
    mask[y:y + h, x:x + w] = True
    return mask


def test_outer_inner_and_mask_on_a_known_depth_picture(gl_window):
    from viewport.outline_pass import OutlinePass

    # a far block (depth 0.5) with a nearer block inside it (depth 0.3): view depths 1.98 and 1.42 at near 1, far 100
    far_block, near_block = (20, 30, 80, 60), (50, 45, 30, 30)
    _depth_picture(gl_window, [(*far_block, 0.5), (*near_block, 0.3)])
    passes = OutlinePass()
    model = _rect_mask(*far_block)
    outer = _drawn(passes, Outline(width=1))
    assert np.array_equal(outer, _edge(model))  # exactly the model's outermost ring
    two = _drawn(passes, Outline(width=2))
    assert np.array_equal(two, model & _near_set(~model, 2))
    inner = _drawn(passes, Outline(style="inner", threshold=0.2))
    near = _rect_mask(*near_block)
    assert np.array_equal(inner, _edge(model) | (near & _near_set(~near)))  # the occluder's side of the jump
    assert np.array_equal(_drawn(passes, Outline(style="inner", threshold=0.5)), outer)  # 39 % < 50 %: no jump
    mask = _drawn(passes, Outline(style="mask"))
    assert np.array_equal(mask, model)
    # the gate clips it: (0.5, 0.5) of a 128 px viewport = pixels 32 … 95
    clipped = _drawn_in_gate(passes, Outline(style="mask"), (0.5, 0.5))
    assert np.array_equal(clipped, model & _rect_mask(32, 32, 64, 64))
    passes.release()


def _drawn_in_gate(passes, outline, gate) -> np.ndarray:
    from pyglet import gl

    gl.glClear(gl.GL_COLOR_BUFFER_BIT)
    assert passes.draw(outline, _perspective(), gate=gate)
    rgb = (gl.GLubyte * (SIDE * SIDE * 4))()
    gl.glReadPixels(0, 0, SIDE, SIDE, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, rgb)
    return np.any(np.frombuffer(rgb, np.uint8).reshape(SIDE, SIDE, 4)[..., :3] > 0, axis=-1)


def test_a_failed_depth_copy_turns_the_pass_off_with_one_notice(gl_window, monkeypatch):
    from pyglet import gl

    from viewport import outline_pass as op

    _depth_picture(gl_window, [(10, 10, 50, 50, 0.5)])
    passes = op.OutlinePass()

    def broken(*_args):
        # GL_INVALID_ENUM (a multisampled read framebuffer gives GL_INVALID_OPERATION); pyglet's `debug_gl` raises it
        gl.glEnable(0xFFFF)

    monkeypatch.setattr(gl, "glCopyTexSubImage2D", broken)
    before = snapshot_gl_state(), _unit15_state()
    assert not passes.draw(Outline(), _perspective())
    assert passes.failed and passes.notices == [op.NOTICE]
    assert (snapshot_gl_state(), _unit15_state()) == before
    assert not passes.draw(Outline(), _perspective())  # off for the context, no second notice
    assert passes.notices == [op.NOTICE] and passes.copies == 1
    passes.release()


def test_the_pass_restores_the_gl_state_it_sets(gl_window):
    from pyglet import gl

    from viewport.outline_pass import OutlinePass

    _depth_picture(gl_window, [(10, 10, 50, 50, 0.5)])
    passes = OutlinePass()
    tex, sampler = gl.GLuint(), gl.GLuint()
    gl.glGenTextures(1, ctypes.byref(tex))
    gl.glGenSamplers(1, ctypes.byref(sampler))
    for mode in (gl.GL_FILL, gl.GL_LINE):
        gl.glActiveTexture(gl.GL_TEXTURE15)
        gl.glBindTexture(gl.GL_TEXTURE_2D, tex.value)
        gl.glBindSampler(15, sampler.value)
        gl.glActiveTexture(gl.GL_TEXTURE3)
        gl.glEnable(gl.GL_DEPTH_TEST)
        gl.glEnable(gl.GL_CULL_FACE)
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFuncSeparate(gl.GL_ONE, gl.GL_ZERO, gl.GL_ONE, gl.GL_ONE_MINUS_SRC_ALPHA)
        gl.glPolygonMode(gl.GL_FRONT_AND_BACK, mode)
        gl.glScissor(3, 4, 50, 60)
        before = snapshot_gl_state(), _texture_state(), _unit15_state()
        for style in ("outer", "inner", "mask"):
            assert passes.draw(Outline(style=style), _perspective())
            assert (snapshot_gl_state(), _texture_state(), _unit15_state()) == before
        assert gl.glGetError() == gl.GL_NO_ERROR
    gl.glPolygonMode(gl.GL_FRONT_AND_BACK, gl.GL_FILL)
    gl.glDisable(gl.GL_CULL_FACE)
    gl.glDisable(gl.GL_DEPTH_TEST)
    gl.glActiveTexture(gl.GL_TEXTURE15)
    gl.glBindSampler(15, 0)
    gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
    gl.glActiveTexture(gl.GL_TEXTURE0)
    gl.glDeleteTextures(1, ctypes.byref(tex))
    gl.glDeleteSamplers(1, ctypes.byref(sampler))
    passes.release()


# -- the app frame ---------------------------------------------------------------------------------------------------

def _front_cube(gl_window, w: int = 640, h: int = 480):
    app = _app(gl_window, w, h)
    app.camera.set_view(0.0, 0.0)  # Front: only the cube's front face is seen, its outline is a rectangle
    app.camera.target, app.camera.distance = (0.0, 0.0, 0.0), 9.0
    _camera(app)
    return app


def _inner_gate(app, margin: int = 3) -> tuple[int, int, int, int]:
    """The gate without its 1 px line."""
    x, y, w, h = _gate_px(app)
    return x + margin, y + margin, w - 2 * margin, h - 2 * margin


def _model(frame, rect) -> np.ndarray:
    clear = np.round(np.array(CLEAR) * 255).astype(int)
    return np.any(np.abs(_crop(frame, rect)[..., :3].astype(int) - clear) > 2, axis=-1)


def test_the_outline_lies_on_the_cube_edge(gl_window):
    app = _front_cube(gl_window)
    plain = _frame(gl_window, app)
    rect = _inner_gate(app)
    model = _model(plain, rect)
    assert model.sum() > 2000
    assert app.set_likeness_outline(on=True)
    lined = _frame(gl_window, app)
    changed = np.any(_crop(lined, rect) != _crop(plain, rect), axis=-1)
    expected = _edge(model)
    assert changed.sum() > 100
    assert not (changed & ~_near_set(expected)).any()  # every line pixel within 1 px of the edge
    assert not (expected & ~_near_set(changed)).any()  # and the whole edge is drawn
    assert np.all(_crop(lined, rect)[changed][:, :3] == CYAN)  # full strength


def test_the_outline_lies_over_a_front_photo(gl_window, tmp_path):
    app = _front_cube(gl_window)
    rect = _inner_gate(app)
    model = _model(_frame(gl_window, app), rect)
    _load(app, np.tile(np.array([200, 120, 80, 255], np.uint8), (48, 64, 1)), tmp_path)
    assert app.set_likeness_view(compare="front", photo_opacity=1.0)
    photo_only = _frame(gl_window, app)
    assert app.set_likeness_outline(on=True)
    lined = _frame(gl_window, app)
    changed = np.any(_crop(lined, rect) != _crop(photo_only, rect), axis=-1)
    assert not (changed & ~_near_set(_edge(model))).any() and changed.sum() > 100
    assert np.all(_crop(lined, rect)[changed][:, :3] == CYAN)


def test_off_is_byte_identical_and_the_capture_never_shows_it(gl_window, tmp_path):
    app = _front_cube(gl_window)
    _load(app, np.tile(np.array([200, 120, 80, 255], np.uint8), (48, 64, 1)), tmp_path)
    assert app.set_likeness_view(compare="front", photo_opacity=0.5)
    without = []
    never = _frame(gl_window, app, capture=without.append)
    assert app.set_likeness_outline(on=True, style="inner", width=2)
    shot = []
    shown = _frame(gl_window, app, capture=shot.append)
    assert not np.array_equal(shown, never)
    assert np.array_equal(shot[0], without[0])  # „Bild speichern“ never shows the outline
    assert app.set_likeness_outline(on=False)
    assert np.array_equal(_frame(gl_window, app), never)


def test_the_app_frame_state_and_lookdev(gl_window):
    """The whole frame ends in the same GL state with the outline as without it, in the Worklight and in LookDev; the
    outline pixels are the same in both (LookDev's stored / refined depth included)."""
    app = _front_cube(gl_window)
    lines = []
    for lookdev in (False, True):
        if lookdev:
            app.open_lookdev()
            for _ in range(app.lookdev.PREPARE_FRAMES + 1):
                _frame(gl_window, app)
            assert app.viewport.shading == "lookdev"
        plain = _frame(gl_window, app)
        state = snapshot_gl_state(), _texture_state(), _unit15_state()
        assert app.set_likeness_outline(on=True)
        for _ in range(3):  # LookDev: rendered, then stored / refined frames
            copies = app.viewport.outline_pass.copies
            lined = _frame(gl_window, app)
            assert (snapshot_gl_state(), _texture_state(), _unit15_state()) == state
        # the Worklight copies the depth every frame; LookDev reads its stored frame's depth (AD-042 §19.4)
        assert app.viewport.outline_pass.copies == copies + (0 if lookdev else 1)
        rect = _inner_gate(app)
        lines.append(np.all(_crop(lined, rect)[..., :3] == CYAN, axis=-1) & np.any(
            _crop(lined, rect) != _crop(plain, rect), axis=-1))
        assert app.set_likeness_outline(on=False)
    assert lines[0].sum() > 100
    assert np.array_equal(lines[0], lines[1])
    app.close_lookdev()
