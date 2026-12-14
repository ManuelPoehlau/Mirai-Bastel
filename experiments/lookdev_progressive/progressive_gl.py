"""GL building blocks and in-process hooks of the Stage-0 probe (reassessment 2026-12-01 §9, §10.1) - experiment-only,
nothing in `src/` changes.

- `StoredFrame` (§9.1): the LookDev step's colour (RGBA8) and depth (DEPTH24) copied into textures, and a composite that
  writes both back (`gl_FragDepth`), so the depth-tested overlays still meet the head. The depth is copied with
  `glCopyTexSubImage2D` ("copytex") or blitted into a depth FBO ("blit"); E-2 measures both.
- `Accumulator` (§9.2): a running mean in linear light - each RGBA8 frame sRGB-decoded, mixed in with weight
  1 / (n + 1), encoded on the composite - in `GL_RGBA16` (unorm) or `GL_RGBA16F`, by constant-alpha blending into one
  target ("blend") or through two targets ("pingpong"). `averaging="inv"` also undoes production's tone curve per
  frame and applies it on the composite (the mean of the light, E-5's `-inv`); its values exceed 1, so it needs
  `GL_RGBA16F`. E-3 measures the combinations.
- `Stamps`: `GL_TIMESTAMP` queries (`glQueryCounter`), so a frame and the depth pass inside it can both be timed (two
  `GL_TIME_ELAPSED` queries cannot nest) - R-4.
- `timed(query, fn)`: GPU ms (`GL_TIME_ELAPSED`) and wall ms (+ `glFinish`) of `fn`, without clearing.
- `CameraJitter`: the app's camera projection moved by a sub-pixel offset (`progressive_math.jitter_projection`) through
  an instance attribute on the camera - every pass reads it through `camera_uniforms` (AD-040 V5).
- `KeyJitter` (§9.3): a dedicated 1024² `KeyShadow`, routed in place of the room's map while installed, rendered from a
  given world direction at full resolution (key size 0); the room's own map stays cached (L-8).

GL state: every draw here saves what it changes and restores it (program, VAO, framebuffers, viewport, depth / blend
state, the two texture units it uses), so the app's next frame finds the state as it left it (AD-040 Q9).
"""

from __future__ import annotations

import ctypes
import time

import numpy as np

from progressive_math import UNTONE_MAX, jitter_projection

#: Texture units used here: above every unit the LookDev and eye passes bind (3-12).
UNIT_A, UNIT_B = 13, 14

SRGB_GLSL = """
const float UNTONE_MAX = """ + repr(UNTONE_MAX) + """;
vec3 srgb_decode(vec3 c) {
    c = clamp(c, 0.0, 1.0);
    return mix(pow((c + 0.055) / 1.055, vec3(2.4)), c / 12.92, vec3(lessThanEqual(c, vec3(0.04045))));
}
vec3 srgb_encode(vec3 c) {
    c = clamp(c, 0.0, 1.0);
    return mix(1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, 12.92 * c, vec3(lessThanEqual(c, vec3(0.0031308))));
}
// production's luminance Reinhard and its inverse (progressive_math.tone / untone)
const vec3 ACC_LUMA = vec3(0.2126, 0.7152, 0.0722);
vec3 acc_tone(vec3 c) { c = max(c, 0.0); return c / (1.0 + dot(c, ACC_LUMA)); }
vec3 acc_untone(vec3 t) { t = clamp(t, 0.0, 1.0); return t / (1.0 - min(dot(t, ACC_LUMA), UNTONE_MAX)); }
"""

STORED_FS = """#version 330 core
uniform sampler2D u_colour;
uniform sampler2D u_depth;
out vec4 out_color;
void main() {
    ivec2 p = ivec2(gl_FragCoord.xy);
    out_color = texelFetch(u_colour, p, 0);
#ifdef DEPTH
    gl_FragDepth = texelFetch(u_depth, p, 0).r;
#endif
}
"""

ADD_FS = """#version 330 core
uniform sampler2D u_frame;
uniform sampler2D u_prev;
uniform float u_weight;
out vec4 out_color;
""" + SRGB_GLSL + """
void main() {
    ivec2 p = ivec2(gl_FragCoord.xy);
    vec3 frame = srgb_decode(texelFetch(u_frame, p, 0).rgb);
#ifdef UNTONE
    frame = acc_untone(frame);
#endif
#ifdef PINGPONG
    out_color = vec4(mix(texelFetch(u_prev, p, 0).rgb, frame, u_weight), 1.0);
#else
    out_color = vec4(frame, 1.0);  // blended in with the constant alpha u_weight
#endif
}
"""

SHOW_FS = """#version 330 core
uniform sampler2D u_acc;
uniform sampler2D u_depth;
out vec4 out_color;
""" + SRGB_GLSL + """
void main() {
    ivec2 p = ivec2(gl_FragCoord.xy);
    vec3 c = texelFetch(u_acc, p, 0).rgb;
#ifdef UNTONE
    c = acc_tone(c);
#endif
    out_color = vec4(srgb_encode(c), 1.0);
#ifdef DEPTH
    gl_FragDepth = texelFetch(u_depth, p, 0).r;
#endif
}
"""


def _program(fragment: str, defines=()):
    from pyglet.graphics.shader import Shader, ShaderProgram
    from viewport.lookdev_shaders import FULLSCREEN_VERTEX_SRC

    head, rest = fragment.split("\n", 1)
    text = head + "\n" + "".join(f"#define {d} 1\n" for d in defines) + rest
    return ShaderProgram(Shader(FULLSCREEN_VERTEX_SRC, "vertex"), Shader(text, "fragment"))


def _texture(internal, width: int, height: int, fmt, kind, data=None, depth: bool = False) -> int:
    """A NEAREST / CLAMP_TO_EDGE 2D texture, created on `UNIT_A` (the caller's unit 0 binding is not touched)."""
    from pyglet import gl

    tex = gl.GLuint()
    with GLState():
        align = gl.GLint()
        gl.glGetIntegerv(gl.GL_UNPACK_ALIGNMENT, ctypes.byref(align))
        gl.glGenTextures(1, ctypes.byref(tex))
        _bind(UNIT_A, tex.value)
        gl.glPixelStorei(gl.GL_UNPACK_ALIGNMENT, 1)
        gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, internal, width, height, 0, fmt, kind, data)
        gl.glPixelStorei(gl.GL_UNPACK_ALIGNMENT, align.value)
        for name, value in ((gl.GL_TEXTURE_MIN_FILTER, gl.GL_NEAREST), (gl.GL_TEXTURE_MAG_FILTER, gl.GL_NEAREST),
                            (gl.GL_TEXTURE_WRAP_S, gl.GL_CLAMP_TO_EDGE), (gl.GL_TEXTURE_WRAP_T, gl.GL_CLAMP_TO_EDGE)):
            gl.glTexParameteri(gl.GL_TEXTURE_2D, name, value)
        if depth:
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_COMPARE_MODE, gl.GL_NONE)
    return tex.value


def _framebuffer(colour: int | None = None, depth: int | None = None) -> tuple[int, bool]:
    from pyglet import gl

    fbo = gl.GLuint()
    gl.glGenFramebuffers(1, ctypes.byref(fbo))
    gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, fbo.value)
    if colour is not None:
        gl.glFramebufferTexture2D(gl.GL_FRAMEBUFFER, gl.GL_COLOR_ATTACHMENT0, gl.GL_TEXTURE_2D, colour, 0)
    else:
        gl.glDrawBuffer(gl.GL_NONE)
        gl.glReadBuffer(gl.GL_NONE)
    if depth is not None:
        gl.glFramebufferTexture2D(gl.GL_FRAMEBUFFER, gl.GL_DEPTH_ATTACHMENT, gl.GL_TEXTURE_2D, depth, 0)
    complete = gl.glCheckFramebufferStatus(gl.GL_FRAMEBUFFER) == gl.GL_FRAMEBUFFER_COMPLETE
    return fbo.value, complete


def _delete(textures=(), fbos=()) -> None:
    from pyglet import gl

    for t in textures:
        if t:
            gl.glDeleteTextures(1, ctypes.byref(gl.GLuint(t)))
    for f in fbos:
        if f:
            gl.glDeleteFramebuffers(1, ctypes.byref(gl.GLuint(f)))


class GLState:
    """Saves what the draws here change and restores it on exit (`with GLState(): ...`)."""

    def __enter__(self):
        from pyglet import gl

        def geti(name, count=1):
            buf = (gl.GLint * count)()
            gl.glGetIntegerv(name, buf)
            return buf[0] if count == 1 else tuple(buf)

        self.ints = {n: geti(n) for n in (gl.GL_CURRENT_PROGRAM, gl.GL_VERTEX_ARRAY_BINDING,
                                           gl.GL_DRAW_FRAMEBUFFER_BINDING, gl.GL_READ_FRAMEBUFFER_BINDING,
                                           gl.GL_DEPTH_FUNC, gl.GL_DEPTH_WRITEMASK, gl.GL_ACTIVE_TEXTURE,
                                           gl.GL_BLEND_SRC_RGB, gl.GL_BLEND_DST_RGB, gl.GL_BLEND_SRC_ALPHA,
                                           gl.GL_BLEND_DST_ALPHA)}
        self.viewport = geti(gl.GL_VIEWPORT, 4)
        self.floats = {}
        for name in (gl.GL_COLOR_CLEAR_VALUE, gl.GL_BLEND_COLOR):
            buf = (gl.GLfloat * 4)()
            gl.glGetFloatv(name, buf)
            self.floats[name] = tuple(buf)
        self.pack = geti(gl.GL_PACK_ALIGNMENT)
        self.flags = {cap: bool(gl.glIsEnabled(cap)) for cap in (gl.GL_DEPTH_TEST, gl.GL_BLEND, gl.GL_CULL_FACE,
                                                                 gl.GL_SCISSOR_TEST)}
        self.units = {}
        for unit in (UNIT_A, UNIT_B):
            gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
            self.units[unit] = geti(gl.GL_TEXTURE_BINDING_2D)
        gl.glActiveTexture(self.ints[gl.GL_ACTIVE_TEXTURE])
        return self

    def __exit__(self, *exc):
        from pyglet import gl

        i = self.ints
        for unit, tex in self.units.items():
            gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
            gl.glBindTexture(gl.GL_TEXTURE_2D, tex)
        gl.glActiveTexture(i[gl.GL_ACTIVE_TEXTURE])
        gl.glUseProgram(i[gl.GL_CURRENT_PROGRAM])
        gl.glBindVertexArray(i[gl.GL_VERTEX_ARRAY_BINDING])
        gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, i[gl.GL_DRAW_FRAMEBUFFER_BINDING])
        gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, i[gl.GL_READ_FRAMEBUFFER_BINDING])
        gl.glViewport(*self.viewport)
        gl.glClearColor(*self.floats[gl.GL_COLOR_CLEAR_VALUE])
        gl.glBlendColor(*self.floats[gl.GL_BLEND_COLOR])
        gl.glPixelStorei(gl.GL_PACK_ALIGNMENT, self.pack)
        gl.glDepthFunc(i[gl.GL_DEPTH_FUNC])
        gl.glDepthMask(i[gl.GL_DEPTH_WRITEMASK])
        gl.glBlendFuncSeparate(i[gl.GL_BLEND_SRC_RGB], i[gl.GL_BLEND_DST_RGB], i[gl.GL_BLEND_SRC_ALPHA],
                               i[gl.GL_BLEND_DST_ALPHA])
        for cap, on in self.flags.items():
            (gl.glEnable if on else gl.glDisable)(cap)
        return False


class _Quad:
    """One empty VAO for the full-screen triangle (`FULLSCREEN_VERTEX_SRC` builds it from `gl_VertexID`)."""

    _vao = 0

    @classmethod
    def draw(cls) -> None:
        from pyglet import gl

        if not cls._vao:
            vao = gl.GLuint()
            gl.glGenVertexArrays(1, ctypes.byref(vao))
            cls._vao = vao.value
        gl.glBindVertexArray(cls._vao)
        gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)


def _bind(unit: int, texture: int) -> None:
    from pyglet import gl

    gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
    gl.glBindTexture(gl.GL_TEXTURE_2D, texture)


# -- the stored frame (reassessment §9.1) ----------------------------------------------------------------------------

class StoredFrame:
    """Colour + depth of the frame in the read framebuffer, kept in textures; `composite()` writes both back into the
    draw framebuffer. `key` is free for the caller (the probe stores the signature it was taken under)."""

    DEPTH_MODES = ("copytex", "blit")

    def __init__(self, size, depth_mode: str = "copytex") -> None:
        from pyglet import gl

        if depth_mode not in self.DEPTH_MODES:
            raise ValueError(f"StoredFrame: depth_mode one of {self.DEPTH_MODES}")
        self.size = (int(size[0]), int(size[1]))
        self.depth_mode = depth_mode
        self.key = None
        self.valid = False
        w, h = self.size
        self.colour = _texture(gl.GL_RGBA8, w, h, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE)
        self.depth = _texture(gl.GL_DEPTH_COMPONENT24, w, h, gl.GL_DEPTH_COMPONENT, gl.GL_FLOAT, depth=True)
        self._depth_fbo = 0
        self.complete = True
        if depth_mode == "blit":
            with GLState():
                self._depth_fbo, self.complete = _framebuffer(depth=self.depth)
        self._programs = {}

    def program(self, depth: bool):
        if depth not in self._programs:
            prog = _program(STORED_FS, ("DEPTH",) if depth else ())
            prog.use()
            prog["u_colour"] = UNIT_A
            if depth:
                prog["u_depth"] = UNIT_B
            prog.stop()
            self._programs[depth] = prog
        return self._programs[depth]

    def store_colour(self) -> None:
        from pyglet import gl

        with GLState():
            _bind(UNIT_A, self.colour)
            gl.glCopyTexSubImage2D(gl.GL_TEXTURE_2D, 0, 0, 0, 0, 0, *self.size)

    def store_depth(self) -> None:
        from pyglet import gl

        with GLState() as state:
            if self.depth_mode == "copytex":
                _bind(UNIT_B, self.depth)
                gl.glCopyTexSubImage2D(gl.GL_TEXTURE_2D, 0, 0, 0, 0, 0, *self.size)
            else:
                w, h = self.size
                gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, state.ints[gl.GL_READ_FRAMEBUFFER_BINDING])
                gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, self._depth_fbo)
                gl.glBlitFramebuffer(0, 0, w, h, 0, 0, w, h, gl.GL_DEPTH_BUFFER_BIT, gl.GL_NEAREST)

    def store(self, key=None) -> None:
        self.store_colour()
        self.store_depth()
        self.key, self.valid = key, True

    def composite(self, depth: bool = True) -> None:
        """Draw the stored colour (and depth) over the whole draw framebuffer."""
        from pyglet import gl

        with GLState():
            gl.glViewport(0, 0, *self.size)
            for cap in (gl.GL_BLEND, gl.GL_CULL_FACE, gl.GL_SCISSOR_TEST):
                gl.glDisable(cap)
            if depth:
                gl.glEnable(gl.GL_DEPTH_TEST)  # depth writes need the test on
                gl.glDepthFunc(gl.GL_ALWAYS)
                gl.glDepthMask(gl.GL_TRUE)
            else:
                gl.glDisable(gl.GL_DEPTH_TEST)
            _bind(UNIT_A, self.colour)
            _bind(UNIT_B, self.depth if depth else 0)
            prog = self.program(depth)
            prog.use()
            _Quad.draw()
            _bind(UNIT_A, 0)
            _bind(UNIT_B, 0)

    def release(self) -> None:
        _delete((self.colour, self.depth), (self._depth_fbo,))
        for prog in self._programs.values():
            prog.delete()
        self.colour = self.depth = self._depth_fbo = 0
        self._programs = {}
        self.valid = False


# -- the accumulator (reassessment §9.2) -----------------------------------------------------------------------------

class Accumulator:
    """A running mean of RGBA8 display frames, in linear light."""

    FORMATS = ("rgba16", "rgba16f")
    MODES = ("blend", "pingpong")
    AVERAGING = ("post", "inv")

    def __init__(self, size, fmt: str = "rgba16", mode: str = "blend", averaging: str = "post") -> None:
        from pyglet import gl

        if fmt not in self.FORMATS or mode not in self.MODES or averaging not in self.AVERAGING:
            raise ValueError(f"Accumulator: format one of {self.FORMATS}, mode one of {self.MODES}, averaging one "
                             f"of {self.AVERAGING}")
        self.size = (int(size[0]), int(size[1]))
        self.fmt, self.mode, self.averaging = fmt, mode, averaging
        tone = ("UNTONE",) if averaging == "inv" else ()
        self.n = 0
        w, h = self.size
        internal, kind = ((gl.GL_RGBA16, gl.GL_UNSIGNED_SHORT) if fmt == "rgba16" else (gl.GL_RGBA16F, gl.GL_FLOAT))
        count = 2 if mode == "pingpong" else 1
        self.targets: list[tuple[int, int]] = []
        self.complete = True
        with GLState():
            for _ in range(count):
                tex = _texture(internal, w, h, gl.GL_RGBA, kind)
                fbo, ok = _framebuffer(colour=tex)
                self.targets.append((tex, fbo))
                self.complete = self.complete and ok
        self.current = 0  # the target holding the mean
        self.frame = _texture(gl.GL_RGBA8, w, h, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE)
        self._add = _program(ADD_FS, (("PINGPONG",) if mode == "pingpong" else ()) + tone)
        self._tone = tone
        self._add.use()
        self._add["u_frame"] = UNIT_A
        if mode == "pingpong":
            self._add["u_prev"] = UNIT_B
        self._add.stop()
        self._show = {}

    def reset(self) -> None:
        self.n = 0

    def copy_frame(self) -> None:
        """The frame in the read framebuffer -> the RGBA8 frame texture."""
        from pyglet import gl

        with GLState():
            _bind(UNIT_A, self.frame)
            gl.glCopyTexSubImage2D(gl.GL_TEXTURE_2D, 0, 0, 0, 0, 0, *self.size)

    def add(self, frame: int | None = None) -> None:
        """Mix the RGBA8 texture `frame` (default: the copied frame) into the mean with weight 1 / (n + 1)."""
        from pyglet import gl

        weight = 1.0 / (self.n + 1)
        with GLState():
            gl.glViewport(0, 0, *self.size)
            if self.n == 0:  # a fresh float target may hold NaN, and NaN x 0 stays NaN under blend / mix
                gl.glClearColor(0.0, 0.0, 0.0, 0.0)
                for _tex, fbo in self.targets:
                    gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, fbo)
                    gl.glClear(gl.GL_COLOR_BUFFER_BIT)
            for cap in (gl.GL_DEPTH_TEST, gl.GL_CULL_FACE, gl.GL_SCISSOR_TEST):
                gl.glDisable(cap)
            _bind(UNIT_A, self.frame if frame is None else frame)
            self._add.use()
            if self.mode == "pingpong":
                source, target = self.current, 1 - self.current
                _bind(UNIT_B, self.targets[source][0])
                self._add["u_weight"] = weight
                gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, self.targets[target][1])
                gl.glDisable(gl.GL_BLEND)
                _Quad.draw()
                self.current = target
            else:
                gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, self.targets[0][1])
                gl.glEnable(gl.GL_BLEND)
                gl.glBlendColor(0.0, 0.0, 0.0, weight)
                gl.glBlendFunc(gl.GL_CONSTANT_ALPHA, gl.GL_ONE_MINUS_CONSTANT_ALPHA)
                _Quad.draw()
            _bind(UNIT_A, 0)
            _bind(UNIT_B, 0)
        self.n += 1

    def composite(self, depth_texture: int | None = None, target_fbo: int | None = None) -> None:
        """The mean, encoded, over the draw framebuffer (or `target_fbo`); with `depth_texture` its depth too."""
        from pyglet import gl

        depth = depth_texture is not None
        if depth not in self._show:
            prog = _program(SHOW_FS, (("DEPTH",) if depth else ()) + self._tone)
            prog.use()
            prog["u_acc"] = UNIT_A
            if depth:
                prog["u_depth"] = UNIT_B
            prog.stop()
            self._show[depth] = prog
        with GLState():
            if target_fbo is not None:
                gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, target_fbo)
            gl.glViewport(0, 0, *self.size)
            for cap in (gl.GL_BLEND, gl.GL_CULL_FACE, gl.GL_SCISSOR_TEST):
                gl.glDisable(cap)
            if depth:
                gl.glEnable(gl.GL_DEPTH_TEST)
                gl.glDepthFunc(gl.GL_ALWAYS)
                gl.glDepthMask(gl.GL_TRUE)
            else:
                gl.glDisable(gl.GL_DEPTH_TEST)
            _bind(UNIT_A, self.targets[self.current][0])
            _bind(UNIT_B, depth_texture if depth else 0)
            self._show[depth].use()
            _Quad.draw()
            _bind(UNIT_A, 0)
            _bind(UNIT_B, 0)

    def read(self) -> np.ndarray:
        """The mean as float64 (h, w, 3), linear, top row first."""
        from pyglet import gl

        w, h = self.size
        buf = (gl.GLfloat * (w * h * 4))()
        with GLState():
            gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, self.targets[self.current][1])
            gl.glPixelStorei(gl.GL_PACK_ALIGNMENT, 1)
            gl.glReadPixels(0, 0, w, h, gl.GL_RGBA, gl.GL_FLOAT, buf)
        return np.frombuffer(buf, np.float32).reshape(h, w, 4)[::-1, :, :3].astype(np.float64)

    def release(self) -> None:
        _delete([t for t, _f in self.targets] + [self.frame], [f for _t, f in self.targets])
        for prog in (self._add, *self._show.values()):
            prog.delete()
        self.targets, self.frame, self._show = [], 0, {}


def upload_rgba8(image: np.ndarray) -> int:
    """An (h, w, 4) uint8 image (top row first) as an RGBA8 texture."""
    from pyglet import gl

    h, w = image.shape[:2]
    data = np.ascontiguousarray(image[::-1])
    with GLState():
        tex = _texture(gl.GL_RGBA8, w, h, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE,
                       data.ctypes.data_as(ctypes.POINTER(gl.GLubyte)))
    return tex


def colour_target(size) -> tuple[int, int, bool]:
    """An RGBA8 texture + FBO of `size` (E-3's display target): (texture, fbo, complete)."""
    from pyglet import gl

    with GLState():
        tex = _texture(gl.GL_RGBA8, size[0], size[1], gl.GL_RGBA, gl.GL_UNSIGNED_BYTE)
        fbo, ok = _framebuffer(colour=tex)
    return tex, fbo, ok


def delete_target(texture: int, fbo: int) -> None:
    _delete((texture,), (fbo,))


def read_rgba8(size, fbo: int | None = None) -> np.ndarray:
    """(h, w, 4) uint8 of the read framebuffer (or `fbo`), top row first."""
    from pyglet import gl

    w, h = size
    buf = (gl.GLubyte * (w * h * 4))()
    with GLState():
        if fbo is not None:
            gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, fbo)
        gl.glPixelStorei(gl.GL_PACK_ALIGNMENT, 1)
        gl.glReadPixels(0, 0, w, h, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, buf)
    return np.frombuffer(buf, np.uint8).reshape(h, w, 4)[::-1].copy()


def read_depth(size) -> np.ndarray:
    """(h, w) float64 depth of the read framebuffer, top row first."""
    from pyglet import gl

    w, h = size
    buf = (gl.GLfloat * (w * h))()
    with GLState():
        gl.glPixelStorei(gl.GL_PACK_ALIGNMENT, 1)
        gl.glReadPixels(0, 0, w, h, gl.GL_DEPTH_COMPONENT, gl.GL_FLOAT, buf)
    return np.frombuffer(buf, np.float32).reshape(h, w)[::-1].astype(np.float64)


# -- timing ----------------------------------------------------------------------------------------------------------

def timed(query, fn) -> tuple[float, float]:
    """(GPU ms by `GL_TIME_ELAPSED`, wall ms of `fn` + `glFinish`) - no clear, unlike `probe_lookdev.timed_frame`."""
    from pyglet import gl

    gl.glFinish()
    start = time.perf_counter()
    gl.glBeginQuery(gl.GL_TIME_ELAPSED, query)
    try:
        fn()
    finally:
        gl.glEndQuery(gl.GL_TIME_ELAPSED)
    gl.glFinish()
    wall = (time.perf_counter() - start) * 1e3
    value = ctypes.c_uint64()
    gl.glGetQueryObjectui64v(query, gl.GL_QUERY_RESULT, ctypes.byref(value))
    return value.value / 1e6, wall


class Stamps:
    """`GL_TIMESTAMP` marks: `mark(name)` during a frame, `take()` after a `glFinish` -> {name: ns} (the last mark of
    each name), then the pool is free again. Timestamps do not nest like `GL_TIME_ELAPSED`, so a depth pass inside a
    frame can be marked while the frame is."""

    def __init__(self) -> None:
        self._pool: list[int] = []
        self._used: list[tuple[str, int]] = []

    def mark(self, name: str) -> None:
        from pyglet import gl

        if len(self._used) == len(self._pool):
            q = gl.GLuint()
            gl.glGenQueries(1, ctypes.byref(q))
            self._pool.append(q.value)
        query = self._pool[len(self._used)]
        gl.glQueryCounter(query, gl.GL_TIMESTAMP)
        self._used.append((name, query))

    def take(self) -> dict[str, int]:
        from pyglet import gl

        out = {}
        for name, query in self._used:
            value = ctypes.c_uint64()
            gl.glGetQueryObjectui64v(query, gl.GL_QUERY_RESULT, ctypes.byref(value))
            out[name] = value.value
        self._used = []
        return out

    @staticmethod
    def ms(stamps: dict, a: str, b: str) -> float | None:
        return (stamps[b] - stamps[a]) / 1e6 if a in stamps and b in stamps else None

    def release(self) -> None:
        from pyglet import gl

        for q in self._pool:
            gl.glDeleteQueries(1, ctypes.byref(gl.GLuint(q)))
        self._pool, self._used = [], []


# -- in-process hooks on the app ---------------------------------------------------------------------------------------

class CameraJitter:
    """A sub-pixel offset on the app camera's projection (an instance attribute over `build_projection_matrix`'s class
    method; `uninstall` removes it). Every mesh's `camera_uniforms` follow after `Viewport.on_camera_changed`."""

    def __init__(self, app) -> None:
        self.app = app
        self.camera = app.camera
        self.offset = (0.0, 0.0)
        self.installed = False

    def install(self) -> None:
        if self.app.viewport.render_mesh.camera is not self.camera:
            raise RuntimeError("CameraJitter: the viewport draws with another camera")
        original = type(self.camera).build_projection_matrix
        camera = self.camera

        def build(aspect):
            size = (self.app.viewport_width, self.app.viewport_height)
            return jitter_projection(original(camera, aspect), self.offset[0], self.offset[1], *size)

        camera.build_projection_matrix = build
        self.installed = True
        self.set((0.0, 0.0))

    def set(self, offset_px) -> None:
        self.offset = (float(offset_px[0]), float(offset_px[1]))
        self.app.viewport.on_camera_changed()

    def uninstall(self) -> None:
        if self.installed:
            del self.camera.__dict__["build_projection_matrix"]
            self.installed = False
            self.app.viewport.on_camera_changed()


class KeyJitter:
    """A dedicated 1024² key map rendered from `direction` (world, toward the light) at full resolution (key size 0),
    used by the room's frame in place of its own map while installed; the room's map instance is not touched, so it
    stays cached (reassessment L-8). With `stamps`, each depth pass is marked "map0" / "map1"."""

    def __init__(self, app, stamps: Stamps | None = None) -> None:
        self.app = app
        self.stamps = stamps
        self.direction = None
        self.shadow = None
        self._passes = None

    def central(self) -> np.ndarray:
        """The key's world direction the frame shades with (`u_ld_light_dir[0]`)."""
        return np.asarray(self.app.viewport.lookdev_frame()["u_ld_light_dir"][0], dtype=np.float64)

    def install(self) -> None:
        from viewport.lookdev_shadow import KeyShadow

        passes = self.app.viewport.lookdev_pass
        shadow = KeyShadow()
        update, render = shadow.update, shadow._render

        def jittered_update(casters, key_dir, key_size=0.0, defer=0, **kw):  # kw: AD-039 §25's `eyes`
            d = key_dir if self.direction is None else tuple(float(v) for v in self.direction)
            return update(casters, d, 0.0, 0, **kw)

        def marked_render(casters, fbo):
            if self.stamps is not None:
                self.stamps.mark("map0")
            render(casters, fbo)
            if self.stamps is not None:
                self.stamps.mark("map1")

        shadow.update = jittered_update
        shadow._render = marked_render
        passes.key_shadow = lambda size=None: shadow
        self.shadow, self._passes = shadow, passes

    def uninstall(self) -> None:
        if self._passes is not None:
            self._passes.__dict__.pop("key_shadow", None)
            self.shadow.release()
            self._passes = self.shadow = None
