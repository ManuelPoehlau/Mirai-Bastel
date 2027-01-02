"""The LookDev refinement's accumulator (AD-040 §15.3, LD-3b Stage 2): a running mean of camera-jittered samples of the
LookDev step, in linear light, and the composite that shows it - crossfaded from the last frame the room showed - with
the depth of the unjittered sample 0, so the depth-tested overlays meet the head as after a render.

- **Per sample:** the viewport rectangle of the read framebuffer (the sample just drawn) is copied into an RGBA8 frame
  texture (`glCopyTexSubImage2D`) and added to one `GL_RGBA16F` target with constant-alpha blending (`acc = mix(acc,
  sample, 1 / (n + 1))`; sample 0 is written without blending: a fresh float target may hold NaN). Each sample is added
  sRGB-decoded and with the tone curve undone (`t / (1 - L(t))`, L = `LD_LUMA`, capped at `UNTONE_MAX`), so the mean is
  the mean of the light, as a linear capture gives it (reassessment §13: 0.75 vs 1.69 / 255 decode-only, 5.54
  encoded). With the diagnostic tone curve „clamp“ (`untone=False`) the inverse is not defined above 1: decode only.
- **The composite:** `shown = mix(from, encode(tone(acc)), fade)` and `gl_FragDepth` from `depth` - `from` and `depth`
  are the stored frame's textures (`lookdev_stored.StoredFrame`): its colour is the last frame the room showed, its
  depth is replaced by sample 0's (§15.3: no extra texture).
- **The key:** whatever the caller compares (the viewport: the stored frame's key) plus the viewport rectangle; a new
  size reallocates both textures, a new key starts the mean again.
- **GL state (I-4):** every call saves what it changes and restores it - program, VAO, framebuffers, viewport, depth
  function / mask / test, blend / cull / scissor, blend function and colour, the active unit and the bindings of the
  three units it uses (13 - 15, above every unit the LookDev and eye passes bind).
- **Ownership:** `LookdevPass.accumulator()` creates it when the room first refines with `accum_rgba16f`, and
  `LookdevPass.release()` deletes it; the Worklight never creates one (Q4).

Memory at 1024×768: the RGBA16F target 6 MiB, the frame copy 3 MiB (1080p: 15.8 + 7.9 MiB).

`check()` is the `accum_rgba16f` feature check (§6.6): a small RGBA16F target complete as an FBO, a sample added twice
(written, then blended) and composited into a scratch framebuffer, without a GL error.
"""

from __future__ import annotations

import ctypes

from .lookdev_stored import COLOUR_UNIT, DEPTH_UNIT, _delete_textures, _SavedState, _texture

#: The units of the composite: the mean, the stored frame's depth, the stored frame's colour (the crossfade's start).
ACC_UNIT, FROM_UNIT = COLOUR_UNIT, 15
#: The largest tone-mapped luminance the inverse undoes (8-bit white is not invertible: L / (1 + L) -> 1 at infinity).
UNTONE_MAX = 0.996

_SRGB_TONE_GLSL = """
const vec3 ACC_LUMA = vec3(0.2126, 0.7152, 0.0722);
const float UNTONE_MAX = """ + repr(UNTONE_MAX) + """;
vec3 acc_decode(vec3 c) {
    c = clamp(c, 0.0, 1.0);
    return mix(pow((c + 0.055) / 1.055, vec3(2.4)), c / 12.92, vec3(lessThanEqual(c, vec3(0.04045))));
}
vec3 acc_encode(vec3 c) {
    c = clamp(c, 0.0, 1.0);
    return mix(1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, 12.92 * c, vec3(lessThanEqual(c, vec3(0.0031308))));
}
vec3 acc_tone(vec3 c) { c = max(c, 0.0); return c / (1.0 + dot(c, ACC_LUMA)); }
vec3 acc_untone(vec3 t) { t = clamp(t, 0.0, 1.0); return t / (1.0 - min(dot(t, ACC_LUMA), UNTONE_MAX)); }
"""

ADD_FRAGMENT_SRC = """#version 330 core
uniform sampler2D u_frame;
uniform int u_untone;
out vec4 out_color;
""" + _SRGB_TONE_GLSL + """
void main() {
    vec3 c = acc_decode(texelFetch(u_frame, ivec2(gl_FragCoord.xy), 0).rgb);
    if (u_untone == 1) c = acc_untone(c);
    out_color = vec4(c, 1.0);  // blended in with the constant alpha 1 / (n + 1)
}
"""

SHOW_FRAGMENT_SRC = """#version 330 core
uniform sampler2D u_acc;
uniform sampler2D u_from;
uniform sampler2D u_depth;
uniform ivec2 u_origin;
uniform int u_untone;
uniform float u_fade;
out vec4 out_color;
""" + _SRGB_TONE_GLSL + """
void main() {
    ivec2 p = ivec2(gl_FragCoord.xy) - u_origin;
    vec3 c = texelFetch(u_acc, p, 0).rgb;
    if (u_untone == 1) c = acc_tone(c);
    vec3 shown = acc_encode(c);
    if (u_fade < 1.0) shown = mix(texelFetch(u_from, p, 0).rgb, shown, u_fade);
    out_color = vec4(shown, 1.0);
    gl_FragDepth = texelFetch(u_depth, p, 0).r;
}
"""

_UNITS = (ACC_UNIT, DEPTH_UNIT, FROM_UNIT)


class _AccState(_SavedState):
    """`_SavedState` with the third unit and the blend function / colour (the add blends)."""

    UNITS = _UNITS

    def __enter__(self):
        from pyglet import gl

        super().__enter__()
        names = ("GL_BLEND_SRC_RGB", "GL_BLEND_DST_RGB", "GL_BLEND_SRC_ALPHA", "GL_BLEND_DST_ALPHA")
        self.blend = []
        for name in names:
            value = gl.GLint()
            gl.glGetIntegerv(getattr(gl, name), ctypes.byref(value))
            self.blend.append(value.value)
        colour = (gl.GLfloat * 4)()
        gl.glGetFloatv(gl.GL_BLEND_COLOR, colour)
        self.blend_colour = tuple(colour)
        return self

    def __exit__(self, *exc) -> bool:
        from pyglet import gl

        gl.glBlendFuncSeparate(*self.blend)
        gl.glBlendColor(*self.blend_colour)
        return super().__exit__(*exc)


class Accumulator:
    """The mean of the refinement's samples of one viewport rectangle and the key it belongs to."""

    def __init__(self) -> None:
        self.rect: tuple[int, int, int, int] | None = None
        self.key = None
        #: What the depth under the mean was taken with (the viewport: the stores' polygon offsets) - it moves only the
        #: depth, so a change takes the depth again and keeps the mean.
        self.depth_key = None
        self.n = 0
        #: AD-040 §15.19: the sample being added in bands - (bands drawn, bands); (0, 1) between samples.
        self.band = (0, 1)
        self.target = 0
        self.frame = 0
        self._fbo = 0
        self._add = None
        self._show = None
        self._vao = 0
        #: Test hooks / probe: samples added, composites drawn, texture (re)allocations.
        self.adds = 0
        self.composites = 0
        self.allocations = 0

    @property
    def size(self) -> tuple[int, int] | None:
        return None if self.rect is None else self.rect[2:]

    def holds(self, key, rect) -> bool:
        """The mean holds at least one sample - or the first bands of one (§15.19) - taken under `key` in the viewport
        rectangle `rect`."""
        return (self.n > 0 or self.band[0] > 0) and self.rect == tuple(rect) and self.key == key

    def invalidate(self) -> None:
        self.n, self.key, self.depth_key, self.band = 0, None, None, (0, 1)

    def start(self, key, rect) -> None:
        """A new mean for `key` in `rect` (allocated for a new size); the next `add` is its sample 0."""
        rect = tuple(int(v) for v in rect)
        if self.rect is None or self.rect[2:] != rect[2:] or not self.target:
            with _AccState():
                self._allocate(*rect[2:])
        self.rect, self.key, self.n, self.depth_key, self.band = rect, key, 0, None, (0, 1)

    def _allocate(self, width: int, height: int) -> None:
        from pyglet import gl

        self._delete_targets()
        self.target = _texture(gl.GL_RGBA16F, width, height, gl.GL_RGBA, gl.GL_FLOAT)
        self.frame = _texture(gl.GL_RGBA8, width, height, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE)
        fbo = gl.GLuint()
        gl.glGenFramebuffers(1, ctypes.byref(fbo))
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, fbo.value)
        gl.glFramebufferTexture2D(gl.GL_FRAMEBUFFER, gl.GL_COLOR_ATTACHMENT0, gl.GL_TEXTURE_2D, self.target, 0)
        self._fbo = fbo.value
        self.allocations += 1

    def _delete_targets(self) -> None:
        from pyglet import gl

        _delete_textures(self.target, self.frame)
        if self._fbo:
            gl.glDeleteFramebuffers(1, ctypes.byref(gl.GLuint(self._fbo)))
        self.target = self.frame = self._fbo = 0

    def _quad(self) -> None:
        from pyglet import gl

        if not self._vao:
            vao = gl.GLuint()
            gl.glGenVertexArrays(1, ctypes.byref(vao))
            self._vao = vao.value
        gl.glBindVertexArray(self._vao)
        gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)

    def _program(self, which: str):
        from pyglet.graphics.shader import Shader, ShaderProgram

        from .lookdev_shaders import FULLSCREEN_VERTEX_SRC

        if which == "add":
            if self._add is None:
                self._add = ShaderProgram(Shader(FULLSCREEN_VERTEX_SRC, "vertex"), Shader(ADD_FRAGMENT_SRC, "fragment"))
                self._add.use()
                self._add["u_frame"] = ACC_UNIT
            self._add.use()
            return self._add
        if self._show is None:
            self._show = ShaderProgram(Shader(FULLSCREEN_VERTEX_SRC, "vertex"), Shader(SHOW_FRAGMENT_SRC, "fragment"))
            self._show.use()
            self._show["u_acc"] = ACC_UNIT
            self._show["u_depth"] = DEPTH_UNIT
            self._show["u_from"] = FROM_UNIT
        self._show.use()
        return self._show

    @property
    def compiled(self) -> bool:
        """Both programs exist (`prepare`)."""
        return self._add is not None and self._show is not None

    def prepare(self) -> bool:
        """Compile both programs now (AD-040 §5 / I-10: on the room's entry, behind the status line - not on the first
        sample: the reference PC's first refinement waited 405 ms for it, §15.11.5). True = something was compiled."""
        if self.compiled:
            return False
        with _AccState():
            self._program("add")
            self._program("show")
        return True

    def add(self, untone: bool = True, band: tuple[int, int] = (0, 1)) -> None:
        """Copy the rectangle of the read framebuffer (the sample just drawn) and mix it into the mean with weight
        1 / (n + 1); `untone` = undo the Reinhard tone curve (False with „clamp“). AD-040 §15.19: `band` = (i, bands)
        takes only that band's rows; the sample counts with its last band."""
        from pyglet import gl

        from .lookdev_quality import band_rows

        if self.rect is None or not self.target:
            raise RuntimeError("Accumulator.add: start() first")
        x, y, width, height = self.rect
        index, bands = band
        first, rows = band_rows(height, index, bands)
        with _AccState():
            gl.glActiveTexture(gl.GL_TEXTURE0 + ACC_UNIT)
            gl.glBindTexture(gl.GL_TEXTURE_2D, self.frame)
            gl.glCopyTexSubImage2D(gl.GL_TEXTURE_2D, 0, 0, first, x, y + first, width, rows)
            gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, self._fbo)
            gl.glViewport(0, 0, width, height)
            for cap in (gl.GL_DEPTH_TEST, gl.GL_CULL_FACE, gl.GL_SCISSOR_TEST):
                gl.glDisable(cap)
            if self.n == 0:  # written, not blended: a fresh float target may hold NaN, and NaN x 0 stays NaN
                gl.glDisable(gl.GL_BLEND)
            else:
                gl.glEnable(gl.GL_BLEND)
                gl.glBlendColor(0.0, 0.0, 0.0, 1.0 / (self.n + 1))
                gl.glBlendFunc(gl.GL_CONSTANT_ALPHA, gl.GL_ONE_MINUS_CONSTANT_ALPHA)
            program = self._program("add")
            program["u_untone"] = 1 if untone else 0
            if bands > 1:
                box = (gl.GLint * 4)()
                gl.glGetIntegerv(gl.GL_SCISSOR_BOX, box)
                gl.glEnable(gl.GL_SCISSOR_TEST)  # `_AccState` restores the switch, not the box
                gl.glScissor(0, first, width, rows)
                self._quad()
                gl.glScissor(*box)
            else:
                self._quad()
        if index + 1 < bands:
            self.band = (index + 1, bands)
            return
        self.band = (0, 1)
        self.n += 1
        self.adds += 1

    def composite(self, stored, fade: float = 1.0, untone: bool = True) -> None:
        """Write the mean (tone curve and encode applied), crossfaded from the stored frame's colour by `fade`, and the
        stored frame's depth into the draw framebuffer, in the rectangle the mean was taken from."""
        from pyglet import gl

        if self.n <= 0:
            return
        with _AccState():
            gl.glViewport(*self.rect)
            for cap in (gl.GL_BLEND, gl.GL_CULL_FACE, gl.GL_SCISSOR_TEST):
                gl.glDisable(cap)
            gl.glEnable(gl.GL_DEPTH_TEST)  # depth writes need the test on
            gl.glDepthFunc(gl.GL_ALWAYS)
            gl.glDepthMask(gl.GL_TRUE)
            for unit, texture in ((ACC_UNIT, self.target), (DEPTH_UNIT, stored.depth), (FROM_UNIT, stored.colour)):
                gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
                gl.glBindTexture(gl.GL_TEXTURE_2D, texture)
            program = self._program("show")
            program["u_origin"] = (self.rect[0], self.rect[1])
            program["u_untone"] = 1 if untone else 0
            program["u_fade"] = max(0.0, min(1.0, float(fade)))
            self._quad()
        self.composites += 1

    def read(self):
        """The mean as float32 (h, w, 3), linear (tone undone), top row first (tests)."""
        import numpy as np
        from pyglet import gl

        width, height = self.size
        buf = (gl.GLfloat * (width * height * 4))()
        with _AccState():
            gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, self._fbo)
            alignment = gl.GLint()
            gl.glGetIntegerv(gl.GL_PACK_ALIGNMENT, ctypes.byref(alignment))
            gl.glPixelStorei(gl.GL_PACK_ALIGNMENT, 1)
            gl.glReadPixels(0, 0, width, height, gl.GL_RGBA, gl.GL_FLOAT, buf)
            gl.glPixelStorei(gl.GL_PACK_ALIGNMENT, alignment.value)
        return np.frombuffer(buf, np.float32).reshape(height, width, 4)[::-1, :, :3].copy()

    def release(self) -> None:
        from pyglet import gl

        self._delete_targets()
        if self._vao:
            gl.glDeleteVertexArrays(1, ctypes.byref(gl.GLuint(self._vao)))
        for program in (self._add, self._show):
            if program is not None:
                program.delete()
        self._vao, self._add, self._show = 0, None, None
        self.rect = None
        self.invalidate()


def check() -> bool:
    """AD-040 §6.6, the `accum_rgba16f` feature: a 4×4 RGBA16F target complete as an FBO, a sample of the default
    framebuffer added twice (written, then blended) and composited into a scratch RGBA8 + DEPTH24 framebuffer, without
    a GL error. The default framebuffer's content is not written; everything made is deleted, the GL state restored."""
    from pyglet import gl

    from .lookdev_stored import StoredFrame

    while gl.glGetError() != gl.GL_NO_ERROR:  # an earlier error must not fail this check
        pass
    side = 4
    accum, stored = Accumulator(), StoredFrame()
    scratch, fbo = (0, 0), gl.GLuint()
    complete = False
    try:
        with _AccState():
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
            rect = (0, 0, side, side)
            accum.start("check", rect)
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, accum._fbo)
            complete = gl.glCheckFramebufferStatus(gl.GL_FRAMEBUFFER) == gl.GL_FRAMEBUFFER_COMPLETE
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
            if complete:
                stored.store("check", rect)
                accum.add()
                accum.add()
                scratch = (_texture(gl.GL_RGBA8, side, side, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE),
                           _texture(gl.GL_DEPTH_COMPONENT24, side, side, gl.GL_DEPTH_COMPONENT, gl.GL_FLOAT))
                gl.glGenFramebuffers(1, ctypes.byref(fbo))
                gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, fbo.value)
                gl.glFramebufferTexture2D(gl.GL_FRAMEBUFFER, gl.GL_COLOR_ATTACHMENT0, gl.GL_TEXTURE_2D, scratch[0], 0)
                gl.glFramebufferTexture2D(gl.GL_FRAMEBUFFER, gl.GL_DEPTH_ATTACHMENT, gl.GL_TEXTURE_2D, scratch[1], 0)
                complete = gl.glCheckFramebufferStatus(gl.GL_FRAMEBUFFER) == gl.GL_FRAMEBUFFER_COMPLETE
                if complete:
                    accum.composite(stored, 0.5)
                gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
            if fbo.value:
                gl.glDeleteFramebuffers(1, ctypes.byref(fbo))
            _delete_textures(*scratch)
    finally:
        accum.release()
        stored.release()
    return complete and gl.glGetError() == gl.GL_NO_ERROR

