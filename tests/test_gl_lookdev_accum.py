"""AD-040 §15.3 (LD-3b Stage 2): the refinement's accumulator in the real GL path - the gates S2-1 … S2-3 of §15.7 and
the build's own checks.

- S2-1: the accumulator's mean of jittered frames is the NumPy mean in linear light with the tone curve undone (and
  decode-only with „clamp“); the composite applies the tone curve and the encode, crossfades from the stored frame's
  colour and writes its depth (sample 0's);
- S2-2: the jitter reaches the sample's draw and nothing else - the stores' `camera_uniforms` and the signature after a
  sample are the unjittered ones;
- S2-3 (GL part; the scheduler itself in `test_lookdev_quality.py`): a change during Refine draws the working frame in
  the same tick; a draw whose key changed since the tick starts the mean again;
- the capture during a refinement (§15.5), the feature check and its absence (§6.6), the GL state after a refine step
  (I-4).

Needs a real GL context, in its own process: `xvfb-run -a python -m pytest tests/test_gl_lookdev_accum.py -q`."""

from __future__ import annotations

import ctypes
import dataclasses

import tests._bootstrap  # noqa: F401

import numpy as np
import pytest

pyglet = pytest.importorskip("pyglet", reason="pyglet not installed")

from tests.test_gl_lookdev_shadow import SIZE, _full_state, _state, gl_window, head_app  # noqa: E402,F401
from tests.test_gl_lookdev_quality import ALL, _draw, _open, _settle, _tick  # noqa: E402
from tests.test_gl_lookdev_stored import QUALITY, _photo, _read, _release, _scene  # noqa: E402
from viewport import lookdev_features  # noqa: E402
from viewport import lookdev_optics as lo  # noqa: E402
from viewport import lookdev_quality as lq  # noqa: E402
from viewport.lookdev_accum import UNTONE_MAX, Accumulator, check  # noqa: E402
from viewport.lookdev_stored import StoredFrame  # noqa: E402

RECT = (0, 0, SIZE, SIZE)
IDLE = lq.RenderConfig(ALL, 1024, "every", 64, lq.REFINE_SAMPLES, True)


# -- NumPy twins (the probe's `progressive_math`, AD-040 §15.1 L-1) ----------------------------------------------------

def _decode(c):
    return lo.srgb_decode(c)


def _untone(t):
    t = np.clip(t, 0.0, 1.0)
    return t / (1.0 - np.minimum(t @ lo.LUMA, UNTONE_MAX))[..., None]


def _shown(mean, untone=True):
    """The composite's colour of a linear mean, 0..255 (float)."""
    return lo.srgb_encode(lo.tone(mean) if untone else mean) * 255.0


def _linear(frames8, untone=True) -> np.ndarray:
    """The mean the accumulator should hold: each 8-bit frame decoded (and its tone curve undone), averaged."""
    stack = [_decode(np.asarray(f, np.float64) / 255.0) for f in frames8]
    if untone:
        stack = [_untone(s) for s in stack]
    return np.mean(stack, axis=0)


# -- helpers -----------------------------------------------------------------------------------------------------------

def _put(gl_window, image: np.ndarray, depth: float = 0.5) -> None:
    """`image` ((h, w, 3) uint8, row 0 = bottom) into the default framebuffer, the depth buffer cleared to `depth`."""
    from pyglet import gl

    gl_window.switch_to()
    h, w = image.shape[:2]
    rgba = np.concatenate([image, np.full((h, w, 1), 255, np.uint8)], axis=2)
    data = np.ascontiguousarray(rgba)
    texture, fbo = gl.GLuint(), gl.GLuint()
    gl.glGenTextures(1, ctypes.byref(texture))
    gl.glActiveTexture(gl.GL_TEXTURE0)
    gl.glBindTexture(gl.GL_TEXTURE_2D, texture.value)
    gl.glPixelStorei(gl.GL_UNPACK_ALIGNMENT, 1)
    gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA8, w, h, 0, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE,
                    data.ctypes.data_as(ctypes.POINTER(gl.GLubyte)))
    gl.glGenFramebuffers(1, ctypes.byref(fbo))
    gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, fbo.value)
    gl.glFramebufferTexture2D(gl.GL_READ_FRAMEBUFFER, gl.GL_COLOR_ATTACHMENT0, gl.GL_TEXTURE_2D, texture.value, 0)
    gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, 0)
    gl.glViewport(0, 0, SIZE, SIZE)
    gl.glClearDepth(depth)
    gl.glClear(gl.GL_DEPTH_BUFFER_BIT)
    gl.glClearDepth(1.0)
    gl.glBlitFramebuffer(0, 0, w, h, 0, 0, w, h, gl.GL_COLOR_BUFFER_BIT, gl.GL_NEAREST)
    gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
    gl.glDeleteFramebuffers(1, ctypes.byref(fbo))
    gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
    gl.glDeleteTextures(1, ctypes.byref(texture))
    assert gl.glGetError() == gl.GL_NO_ERROR


def _images(count: int, seed: int = 7) -> list[np.ndarray]:
    rng = np.random.default_rng(seed)
    images = [rng.integers(0, 256, (SIZE, SIZE, 3), dtype=np.uint8) for _ in range(count)]
    images[0][:4] = 255  # white: the inverse's cap
    images[0][4:8] = 0
    return images


def _refine(viewport, config=IDLE, sample=True, fade=1.0) -> None:
    """What the room's `quality_step` hands each Refine tick: the idle configuration, the key, a sample due."""
    viewport.sync()
    viewport.set_lookdev_config(config, key=viewport.lookdev_signature((SIZE, SIZE), QUALITY), sample=sample,
                                fade=fade)


def _meshes(gl_window, viewport) -> tuple[np.ndarray, np.ndarray]:
    """The LookDev step alone (no overlays), read back."""
    from pyglet import gl

    gl_window.switch_to()
    gl.glViewport(*RECT)
    gl.glClearColor(0.0, 0.0, 0.0, 1.0)
    gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
    viewport.sync()
    viewport._render_meshes()
    return _read()


def _jittered_frames(gl_window, viewport, count: int) -> list[np.ndarray]:
    """The `count` samples of a refinement drawn one by one (jitter as the refine step sets it), read back."""
    from pyglet import gl

    frames = []
    drawn = viewport.surface_render_mesh or viewport.render_mesh
    for k in range(count):
        gl_window.switch_to()
        gl.glViewport(*RECT)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        viewport.sync()
        with viewport._jittered(lq.sample_offset(k), RECT):
            viewport._render_lookdev(drawn, viewport.light_uniforms())
        frames.append(_read()[0])
    return frames


# -- S2-1: the mean in linear light -------------------------------------------------------------------------------------

@pytest.mark.parametrize("untone", [True, False], ids=["reinhard", "clamp"])
def test_the_accumulator_holds_the_mean_in_linear_light(gl_window, untone):
    """§15.7 S2-1 on the accumulator alone: N 8-bit frames added - the RGBA16F mean is the NumPy mean of the decoded
    frames with the tone curve undone (decode-only with „clamp“), within half-float precision (5e-3 of the value, as
    the Stage-0 probe's tests); the composite shows its
    tone curve and encode (≤ 1 level), at fade 0 the stored frame's colour exactly, between them the mix; the depth is
    the stored frame's."""
    images = _images(lq.REFINE_SAMPLES)
    stored, accum = StoredFrame(), Accumulator()
    try:
        _put(gl_window, np.full((SIZE, SIZE, 3), 77, np.uint8), depth=0.25)
        stored.store("k", RECT)
        accum.start("k", RECT)
        for image in images:
            _put(gl_window, image, depth=0.75)
            accum.add(untone)
        assert accum.n == len(images) and accum.holds("k", RECT) and not accum.holds("other", RECT)
        mean = accum.read()[::-1]  # row 0 = bottom, as the images
        expected = _linear(images, untone)
        # half floats and blended adds: the probe's tolerance (5e-3 of the value, at least of 1)
        assert (np.abs(mean - expected) <= 5e-3 * np.maximum(1.0, expected)).all(), \
            float(np.abs(mean - expected).max())
        for fade, want in ((1.0, _shown(expected, untone)), (0.0, np.full((SIZE, SIZE, 3), 77.0)),
                           (0.5, 0.5 * 77.0 + 0.5 * _shown(expected, untone))):
            _put(gl_window, np.zeros((SIZE, SIZE, 3), np.uint8), depth=1.0)
            accum.composite(stored, fade, untone)
            colour, depth = _read()
            assert np.abs(colour - want).max() <= 1.0 + 1e-6, (fade, float(np.abs(colour - want).max()))
            assert np.allclose(depth, 0.25, atol=2.0 * 2.0 ** -24), fade
    finally:
        accum.release()
        stored.release()


def test_the_converged_mean_is_the_mean_of_the_jittered_frames(gl_window):
    """§15.7 S2-1 in the LookDev step: a refinement keyed like the room's (the G-6 scene, every effect, the eye) adds
    one jittered sample per due draw, `REFINE_SAMPLES` in all, then composites; the converged colour is the NumPy mean
    of the same samples drawn one by one (linear light, tone undone, ≤ 1 level), its depth is the unjittered frame's,
    and the jitter is real (the samples differ at the edges)."""
    viewport = _scene(gl_window)
    try:
        for k in range(lq.REFINE_SAMPLES + 2):
            _refine(viewport)
            _meshes(gl_window, viewport)
        accum = viewport.lookdev_pass.accum
        assert accum.n == lq.REFINE_SAMPLES and accum.adds == lq.REFINE_SAMPLES
        assert viewport.lookdev_samples() == lq.REFINE_SAMPLES
        composites = accum.composites
        _refine(viewport)
        converged, converged_depth = _meshes(gl_window, viewport)
        assert accum.composites == composites + 1 and accum.adds == lq.REFINE_SAMPLES  # no sample once converged
        frames = _jittered_frames(gl_window, viewport, lq.REFINE_SAMPLES)
        assert any(not np.array_equal(frames[0], f) for f in frames[1:])  # the samples moved
        expected = _shown(_linear(frames))
        assert np.abs(converged - expected).max() <= 1.0 + 1e-6, float(np.abs(converged - expected).max())
        viewport.set_lookdev_config(IDLE)  # no key: a plain, unjittered render
        _, plain_depth = _meshes(gl_window, viewport)
        assert np.abs(converged_depth - plain_depth).max() / 2.0 ** -24 <= 2.0
        assert not np.array_equal(converged, frames[0])  # smoothed edges
    finally:
        _release(viewport)


def test_without_jitter_the_mean_is_the_frame(gl_window):
    """The round trip alone (decode, untone, RGBA16F, tone, encode): `jitter=False` - N identical samples - composites
    the plain frame within one level."""
    viewport = _scene(gl_window)
    try:
        config = dataclasses.replace(IDLE, jitter=False)
        for _ in range(lq.REFINE_SAMPLES + 1):
            _refine(viewport, config)
            mean, _ = _meshes(gl_window, viewport)
        assert viewport.lookdev_pass.accum.n == lq.REFINE_SAMPLES
        viewport.set_lookdev_config(config)
        plain, _ = _meshes(gl_window, viewport)
        assert np.abs(mean - plain).max() <= 1, int(np.abs(mean - plain).max())
    finally:
        _release(viewport)


# -- S2-2: the jitter stays in the sample's draw ------------------------------------------------------------------------

def test_the_jitter_reaches_the_sample_draw_and_nothing_else(gl_window):
    """§15.7 S2-2: during a sample's draw every pass reads the jittered projection (sample 0 the unjittered one); after
    it the stores' `camera_uniforms` - what the GPU picker and the signature read - are the unjittered ones again, and
    the signature is the one before the draw."""
    viewport = _scene(gl_window)
    passes = viewport.lookdev_pass
    seen = []
    draw = passes.draw

    def spy(render_mesh, *args, **kwargs):
        seen.append(tuple(render_mesh.store.uniform_data("camera_uniforms")))
        return draw(render_mesh, *args, **kwargs)

    passes.draw = spy
    stores = [viewport.render_mesh.store, *(rm.store for rm in viewport.object_entries.values())]
    passes.feature_report()  # a signature row: probed before the first draw, as in the room
    try:
        for k in range(4):
            _refine(viewport)
            before = [tuple(s.uniform_data("camera_uniforms")) for s in stores]
            signature = viewport.lookdev_signature((SIZE, SIZE), QUALITY)
            seen.clear()
            _meshes(gl_window, viewport)
            assert seen, k
            box = before[stores.index(viewport.object_entries["box"].store)]
            if k == 0:
                assert all(s == box for s in seen if s[:16] == box[:16])  # sample 0: unjittered
            else:
                assert all(s[:16] == box[:16] and s[16:] != box[16:] for s in seen if s[:16] == box[:16])
            assert [tuple(s.uniform_data("camera_uniforms")) for s in stores] == before
            assert viewport.lookdev_signature((SIZE, SIZE), QUALITY) == signature
    finally:
        passes.draw = draw
        _release(viewport)


# -- S2-3 (GL part) -----------------------------------------------------------------------------------------------------

def test_a_change_in_refine_draws_the_working_frame_in_the_same_tick(gl_window, head_app):
    """§15.7 S2-3: two samples into a refinement, an orbit - that tick is Interactive and its frame is the working
    frame rendered (not the mean, not a crossfade); settling again starts a new mean (sample 0 of the new key)."""
    app = head_app
    _open(gl_window, app, ALL, tier="hoch", refine=True, idle_tier="hoch")
    app.jaw(12.0)
    _tick(gl_window, app)
    for _ in range(40):
        _tick(gl_window, app, 0.1)
        if app.viewport.lookdev_samples() == 2:
            break
    assert app.lookdev_activity == lq.REFINE and app.viewport.lookdev_samples() == 2
    app.camera.set_view(app.camera.yaw + 0.05, app.camera.pitch)
    app._camera_changed()
    frame = _tick(gl_window, app, 1 / 60)
    assert app.lookdev_activity == lq.INTERACTIVE and app.viewport.lookdev_config.samples == 1
    passes = app.viewport.lookdev_pass
    passes.stored.invalidate()
    working = _draw(gl_window, app)  # rendered again
    assert np.array_equal(frame, working)
    _settle(gl_window, app, lq.REFINE)
    _tick(gl_window, app, 0.1)
    assert passes.accum.n >= 1 and passes.accum.key[0] == app.viewport._stored_frame_key(
        app.viewport.surface_render_mesh or app.viewport.render_mesh)[0]


def test_a_draw_whose_key_changed_since_the_tick_starts_the_mean_again(gl_window):
    """S-1 for the mean: an input between the tick and the draw (the camera) - the draw renders sample 0 of the new view
    instead of compositing the old mean, also without a due sample; a resize reallocates."""
    viewport = _scene(gl_window)
    try:
        for _ in range(3):
            _refine(viewport)
            _meshes(gl_window, viewport)
        accum = viewport.lookdev_pass.accum
        assert accum.n == 3
        _refine(viewport, sample=False)
        camera = viewport.render_mesh.camera
        camera.set_view(camera.yaw + 0.1, camera.pitch)
        viewport.on_camera_changed()
        adds = accum.adds
        _meshes(gl_window, viewport)
        assert accum.adds == adds + 1 and accum.n == 1
        allocations = accum.allocations
        _refine(viewport)
        from pyglet import gl

        gl.glViewport(0, 0, SIZE // 2, SIZE // 2)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        viewport._render_meshes()
        gl.glViewport(*RECT)
        assert accum.allocations == allocations + 1 and accum.n == 1 and accum.size == (SIZE // 2, SIZE // 2)
    finally:
        _release(viewport)


def test_a_polygon_offset_change_keeps_the_mean_and_takes_the_depth_again(gl_window):
    """The wire or an edge highlight (a hover in Ruhe) switches a store's polygon offset: it moves the depth the overlays
    test against, not the colour - the converged mean stays (no sample is added, nothing restarts), one unjittered render
    takes the depth again, and the composite carries the new depth with the same colour."""
    viewport = _scene(gl_window)
    try:
        for _ in range(lq.REFINE_SAMPLES + 1):
            _refine(viewport)
            converged, plain_depth = _meshes(gl_window, viewport)
        accum, passes = viewport.lookdev_pass.accum, viewport.lookdev_pass
        adds = accum.adds
        viewport.object_entries["box"].store.set_draw_style(flat=False, polygon_offset=True)
        _refine(viewport)
        draws = passes.draws
        again, shifted_depth = _meshes(gl_window, viewport)
        assert accum.adds == adds and accum.n == lq.REFINE_SAMPLES and passes.draws > draws  # one render, no sample
        assert np.array_equal(again, converged)
        assert not np.array_equal(shifted_depth, plain_depth)
        draws = passes.draws
        _refine(viewport)
        still, still_depth = _meshes(gl_window, viewport)
        assert passes.draws == draws and np.array_equal(still, converged)  # composited again
        key, viewport._lookdev_key = viewport._lookdev_key, None
        _, rendered_depth = _meshes(gl_window, viewport)  # the same view rendered with the offset
        viewport._lookdev_key = key
        assert np.abs(still_depth - rendered_depth).max() / 2.0 ** -24 <= 2.0
    finally:
        _release(viewport)


def test_the_room_counts_the_samples_and_names_the_progress(gl_window, head_app):
    """The tracker follows the accumulated samples: Refine until `REFINE_SAMPLES` are in the mean, then Converged with
    „Fertig – 8 Samples, … s“; the crossfade runs from the first Refine tick over `CROSSFADE_S`."""
    app = head_app
    _open(gl_window, app, ALL, tier="hoch", refine=True, idle_tier="hoch")
    app.jaw(12.0)
    _tick(gl_window, app)
    states, fades = [], []
    for _ in range(60):
        _tick(gl_window, app, 0.05)
        states.append((app.lookdev_activity, app.viewport.lookdev_samples()))
        fades.append(app.viewport._lookdev_fade)
        if app.lookdev_activity == lq.CONVERGED:
            break
    refining = [n for state, n in states if state == lq.REFINE]
    assert refining and refining == sorted(refining) and max(refining) < lq.REFINE_SAMPLES + 1
    assert states[-1] == (lq.CONVERGED, lq.REFINE_SAMPLES)
    first = [s for s, _n in states].index(lq.REFINE)
    assert fades[first] == 0.0 and fades[-1] == 1.0
    assert fades[first + 1] == pytest.approx(0.05 / lq.CROSSFADE_S)
    assert app.lookdev_quality_status().startswith("Ruhe – Hoch · Fertig – 8 Samples, ")


# -- §15.5: the capture during a refinement -----------------------------------------------------------------------------

def test_the_capture_saves_the_mean_the_room_shows(gl_window, head_app):
    """§15.5: mid-refinement and converged the capture is the composite the room shows (crossfade included), read back
    without a render, named „Verfeinerung n/8“ / „verfeinert 8/8“; it changes neither the mean nor the state."""
    app = head_app
    _open(gl_window, app, ALL, tier="hoch", refine=True, idle_tier="hoch")
    app.jaw(12.0)
    _tick(gl_window, app)
    _settle(gl_window, app, lq.REFINE)
    _tick(gl_window, app, 0.05)
    viewport, passes = app.viewport, app.viewport.lookdev_pass
    for converged in (False, True):
        if converged:
            _settle(gl_window, app)
        app.update_viewport(0.0)
        shown = _draw(gl_window, app)  # takes a sample if one is due
        n, draws = passes.accum.n, passes.draws
        app.lookdev.quality_frame = (app.lookdev_activity, app.lookdev.quality_tier())
        got = []
        viewport.request_capture(got.append)
        _draw(gl_window, app)
        assert len(got) == 1 and passes.draws == draws  # neither the capture nor the frame after it rendered
        assert np.array_equal(got[0][::-1, :, :3].astype(int), shown)
        if converged:
            assert app.lookdev._capture_state_text() == "Ruhe (Hoch, verfeinert 8/8)"
        else:
            assert viewport.capture_refined == (n, lq.REFINE_SAMPLES) and 1 <= n < lq.REFINE_SAMPLES
            assert app.lookdev._capture_state_text() == f"Ruhe (Hoch, Verfeinerung {n}/8)"
        assert passes.accum.n >= n


def test_with_a_photo_behind_the_capture_renders_without_refinement(gl_window, head_app):
    """§15.5: a backdrop photo behind the head is in every sample, and „Bild speichern“ leaves it out (AD-042 §7.4) - the
    capture renders the idle configuration once, without the photo, and says „ohne Verfeinerung“."""
    app = head_app
    _open(gl_window, app, ALL, tier="hoch", refine=True, idle_tier="hoch")
    viewport = app.viewport
    viewport.set_backdrop(_photo())
    try:
        app.jaw(12.0)
        _tick(gl_window, app)
        _settle(gl_window, app)
        draws = viewport.lookdev_pass.draws
        app.lookdev.quality_frame = (app.lookdev_activity, app.lookdev.quality_tier())
        got = []
        viewport.request_capture(got.append)
        _draw(gl_window, app)
        assert len(got) == 1 and viewport.capture_refined is None
        assert viewport.lookdev_pass.draws > draws  # rendered
        assert app.lookdev._capture_state_text() == "Ruhe (Hoch, ohne Verfeinerung)"
    finally:
        viewport.set_backdrop(None)


# -- §6.6: the feature ---------------------------------------------------------------------------------------------------

def test_without_accumulation_refinement_is_the_ld3a_idle_frame_with_a_status(gl_window, head_app, monkeypatch):
    """§6.6: `accum_rgba16f` missing - the idle configuration has one sample, Refine renders once, Converged composites
    the stored frame (Stage 1), and the block's status line says „Verfeinern aus – Akkumulation nicht verfügbar“ (no
    status line on entry: it is silent in the feature report)."""
    monkeypatch.setitem(lookdev_features.CHECKS, "accum_rgba16f", lambda: False)
    app = head_app
    _open(gl_window, app, ALL, tier="hoch", refine=True, idle_tier="maximal")
    passes = app.viewport.lookdev_pass
    assert passes.features.accum_rgba16f is False and passes.features.status_lines() == ()
    app.jaw(12.0)
    _tick(gl_window, app)
    _settle(gl_window, app)
    assert app.viewport.lookdev_config.samples == 1 and passes.accum is None
    assert app.lookdev_quality_status() == "Ruhe – Maximal · Verfeinern aus – Akkumulation nicht verfügbar"


def test_the_feature_check_passes_and_leaves_the_framebuffer_and_state(gl_window):
    from pyglet import gl

    gl_window.switch_to()
    gl.glViewport(*RECT)
    gl.glClearColor(0.25, 0.5, 0.75, 1.0)
    gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
    colour, depth = _read()
    gl.glBlendColor(0.1, 0.2, 0.3, 0.4)
    gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
    state = _full_state()
    assert check() is True
    assert _full_state() == state
    after_colour, after_depth = _read()
    assert np.array_equal(after_colour, colour) and np.array_equal(after_depth, depth)
    gl.glBlendColor(0.0, 0.0, 0.0, 0.0)
    gl.glBlendFunc(gl.GL_ONE, gl.GL_ZERO)


# -- I-4 ----------------------------------------------------------------------------------------------------------------

def test_a_refine_step_leaves_the_gl_state_as_found(gl_window):
    """I-4 / G-8: a composite step leaves program, VAO, framebuffers, viewport, depth / blend state, blend function and
    colour, units 0-7 and the accumulator's units 13-15 as found; a sample step leaves exactly the state a rendered
    LookDev frame leaves from the same start (the refinement's own calls restore everything they change)."""
    from pyglet import gl

    def units():
        out = {}
        active = gl.GLint()
        gl.glGetIntegerv(gl.GL_ACTIVE_TEXTURE, active)
        for unit in (13, 14, 15):
            gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
            bound = gl.GLint()
            gl.glGetIntegerv(gl.GL_TEXTURE_BINDING_2D, bound)
            out[unit] = bound.value
        gl.glActiveTexture(active.value)
        colour = (gl.GLfloat * 4)()
        gl.glGetFloatv(gl.GL_BLEND_COLOR, colour)
        func = [gl.GLint() for _ in range(4)]
        for name, value in zip(("GL_BLEND_SRC_RGB", "GL_BLEND_DST_RGB", "GL_BLEND_SRC_ALPHA", "GL_BLEND_DST_ALPHA"),
                               func):
            gl.glGetIntegerv(getattr(gl, name), value)
        return out, tuple(colour), tuple(v.value for v in func)

    def start():
        gl.glUseProgram(0)
        gl.glEnable(gl.GL_SCISSOR_TEST)
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendColor(0.1, 0.2, 0.3, 0.4)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
        gl.glDepthFunc(gl.GL_LEQUAL)
        return _full_state(), units()

    def end():
        gl.glDisable(gl.GL_SCISSOR_TEST)
        gl.glDisable(gl.GL_BLEND)
        gl.glBlendColor(0.0, 0.0, 0.0, 0.0)
        gl.glBlendFunc(gl.GL_ONE, gl.GL_ZERO)
        gl.glDepthFunc(gl.GL_LESS)

    viewport = _scene(gl_window)
    try:
        for sample in (True, True, False):
            _refine(viewport, sample=sample)
            if sample:  # the state a rendered frame leaves from this start (no key for it: the mean stays)
                key, viewport._lookdev_key = viewport._lookdev_key, None
                start()
                viewport._render_meshes()
                expected = (_full_state(), units())
                end()
                viewport._lookdev_key = key
            before = start()
            viewport._render_meshes()
            assert (_full_state(), units()) == (expected if sample else before), sample
            assert gl.glGetError() == gl.GL_NO_ERROR
            end()
        accum = viewport.lookdev_pass.accum
        assert accum.n == accum.adds == 2 and accum.composites == 3  # sample 0, a jittered sample 1, a composite
    finally:
        _release(viewport)


def test_the_worklight_and_a_closed_room_create_no_accumulator(gl_window, head_app):
    """Q4: no accumulator before the room, and after it closes nothing is accumulated or composited."""
    app = head_app
    for _ in range(2):
        _tick(gl_window, app, 1 / 60)
    assert app.viewport._lookdev_pass is None
    _open(gl_window, app, ALL, tier="hoch", refine=True)
    app.jaw(12.0)
    _tick(gl_window, app)
    _settle(gl_window, app)
    accum = app.viewport.lookdev_pass.accum
    assert accum is not None
    app.close_lookdev()
    adds, composites = accum.adds, accum.composites
    for _ in range(3):
        _tick(gl_window, app, 1 / 60)
    assert (accum.adds, accum.composites) == (adds, composites)
    assert app.viewport.lookdev_samples() is None


def test_the_accumulator_compiles_on_entry_not_on_the_first_sample(gl_window, head_app, monkeypatch):
    """AD-040 §5 / I-10 (§15.11.5: the reference PC's first refinement waited 405 ms): with „In Ruhe verfeinern“ the
    room's entry compiles the accumulator's programs behind the status line; refinement off creates none, switching it
    on prepares them before the next frame; the first sample compiles nothing."""
    from viewport.lookdev_accum import Accumulator

    compiles = []
    program = Accumulator._program

    def counted(self, which):
        if (self._add if which == "add" else self._show) is None:
            compiles.append((self, which))  # the object, not id(): a freed check's id can be reused
        return program(self, which)

    monkeypatch.setattr(Accumulator, "_program", counted)
    app = head_app
    _open(gl_window, app, ALL, tier="hoch", refine=False)
    passes = app.viewport.lookdev_pass
    assert passes.accum is None and not app.viewport.lookdev_prepare_needed()
    assert app.set_lookdev_quality(refine=True)
    assert app.lookdev.preparing  # the I-10 path: compiled behind the status line
    for _ in range(4):
        _tick(gl_window, app)
    assert not app.lookdev.preparing and passes.accum is not None and passes.accum.compiled
    mine = lambda: sorted(w for o, w in compiles if o is passes.accum)  # noqa: E731 (not the feature check's)
    assert mine() == ["add", "show"] and passes.accum.adds == 0
    count = len(compiles)
    app.jaw(12.0)
    _tick(gl_window, app)
    _settle(gl_window, app)
    assert passes.accum.adds == lq.REFINE_SAMPLES and len(compiles) == count  # nothing compiled while refining
