"""The stored LookDev frame (AD-040 §15.2, LD-3b Stage 1): the LookDev step's colour and depth, kept in textures, and a
composite that writes both back, so a still room draws one full-screen triangle instead of every mesh.

- **What is stored:** after the LookDev step (background, backdrop photo behind, meshes - never the overlays) the
  viewport rectangle of the read framebuffer is copied with `glCopyTexSubImage2D` into an RGBA8 and a
  `DEPTH_COMPONENT24` texture (the Stage-0 probe's "copytex", reassessment §14.2: 0.13-0.18 ms each on the reference PC).
- **The composite:** one full-screen triangle that `texelFetch`es both and writes the colour and `gl_FragDepth` (depth
  test on with `GL_ALWAYS`, depth mask on, blend / cull / scissor off), so the depth-tested overlays meet the head as
  after a render. Colour is bit-identical; depth is the stored value (0 units on the reference PC, ≤ 2 units of 2^-24
  on llvmpipe).
- **The key:** whatever the caller compares (the viewport stores `(frame signature, RenderConfig)`, AD-040 §15.2) plus
  the viewport rectangle; a new size reallocates both textures.
- **GL state (I-4):** every call saves what it changes and restores it - program, VAO, framebuffers, viewport, depth
  function / mask / test, blend / cull / scissor, the active unit and the bindings of the two units it uses (13 / 14:
  above every unit the LookDev and eye passes bind, `lookdev_shaders.py` 1-12, `eye_pass.py`).
- **Ownership:** `LookdevPass.stored_frame()` creates it when the room's quality manager first hands a key, and
  `LookdevPass.release()` deletes it; the Worklight never creates one (Q4).

`check()` is the `stored_frame` feature check (`lookdev_features`): copy colour and depth of a small rectangle of the
default framebuffer and composite them into a scratch framebuffer without a GL error.
"""

from __future__ import annotations

import ctypes

#: Texture units of the composite (free: the passes use 1-12).
COLOUR_UNIT, DEPTH_UNIT = 13, 14

STORED_FRAGMENT_SRC = """#version 330 core
uniform sampler2D u_colour;
uniform sampler2D u_depth;
uniform ivec2 u_origin;
out vec4 out_color;
void main() {
    ivec2 p = ivec2(gl_FragCoord.xy) - u_origin;
    out_color = texelFetch(u_colour, p, 0);
    gl_FragDepth = texelFetch(u_depth, p, 0).r;
}
"""

_CAPS = ("GL_DEPTH_TEST", "GL_BLEND", "GL_CULL_FACE", "GL_SCISSOR_TEST")


def viewport_rect() -> tuple[int, int, int, int]:
    """The current GL viewport `(x, y, width, height)`."""
    from pyglet import gl

    rect = (gl.GLint * 4)()
    gl.glGetIntegerv(gl.GL_VIEWPORT, rect)
    return tuple(int(v) for v in rect)


class _SavedState:
    """`with _SavedState(): ...` restores what the stored frame's calls change (I-4)."""

    UNITS = (COLOUR_UNIT, DEPTH_UNIT)

    def __enter__(self):
        from pyglet import gl

        def geti(name) -> int:
            value = gl.GLint()
            gl.glGetIntegerv(name, ctypes.byref(value))
            return value.value

        self.ints = {name: geti(getattr(gl, name)) for name in (
            "GL_CURRENT_PROGRAM", "GL_VERTEX_ARRAY_BINDING", "GL_DRAW_FRAMEBUFFER_BINDING",
            "GL_READ_FRAMEBUFFER_BINDING", "GL_DEPTH_FUNC", "GL_DEPTH_WRITEMASK", "GL_ACTIVE_TEXTURE")}
        self.viewport = viewport_rect()
        self.caps = {name: bool(gl.glIsEnabled(getattr(gl, name))) for name in _CAPS}
        self.units = {}
        for unit in self.UNITS:
            gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
            self.units[unit] = geti(gl.GL_TEXTURE_BINDING_2D)
        gl.glActiveTexture(self.ints["GL_ACTIVE_TEXTURE"])
        return self

    def __exit__(self, *exc) -> bool:
        from pyglet import gl

        i = self.ints
        for unit, texture in self.units.items():
            gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
            gl.glBindTexture(gl.GL_TEXTURE_2D, texture)
        gl.glActiveTexture(i["GL_ACTIVE_TEXTURE"])
        gl.glUseProgram(i["GL_CURRENT_PROGRAM"])
        gl.glBindVertexArray(i["GL_VERTEX_ARRAY_BINDING"])
        gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, i["GL_DRAW_FRAMEBUFFER_BINDING"])
        gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, i["GL_READ_FRAMEBUFFER_BINDING"])
        gl.glViewport(*self.viewport)
        gl.glDepthFunc(i["GL_DEPTH_FUNC"])
        gl.glDepthMask(i["GL_DEPTH_WRITEMASK"])
        for name, on in self.caps.items():
            (gl.glEnable if on else gl.glDisable)(getattr(gl, name))
        return False


def _texture(internal, width: int, height: int, fmt, kind) -> int:
    """A NEAREST / CLAMP_TO_EDGE 2D texture, made on `COLOUR_UNIT` (the caller restores the unit's binding)."""
    from pyglet import gl

    texture = gl.GLuint()
    gl.glGenTextures(1, ctypes.byref(texture))
    gl.glActiveTexture(gl.GL_TEXTURE0 + COLOUR_UNIT)
    gl.glBindTexture(gl.GL_TEXTURE_2D, texture.value)
    gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, internal, width, height, 0, fmt, kind, None)
    for name, value in ((gl.GL_TEXTURE_MIN_FILTER, gl.GL_NEAREST), (gl.GL_TEXTURE_MAG_FILTER, gl.GL_NEAREST),
                        (gl.GL_TEXTURE_WRAP_S, gl.GL_CLAMP_TO_EDGE), (gl.GL_TEXTURE_WRAP_T, gl.GL_CLAMP_TO_EDGE),
                        (gl.GL_TEXTURE_MAX_LEVEL, 0)):
        gl.glTexParameteri(gl.GL_TEXTURE_2D, name, value)
    return texture.value


def _delete_textures(*textures: int) -> None:
    from pyglet import gl

    for texture in textures:
        if texture:
            gl.glDeleteTextures(1, ctypes.byref(gl.GLuint(texture)))


class StoredFrame:
    """The LookDev step's colour + depth of one viewport rectangle and the key it was taken under."""

    def __init__(self) -> None:
        self.rect: tuple[int, int, int, int] | None = None
        self.key = None
        self.valid = False
        self.colour = 0
        self.depth = 0
        self._program = None
        self._vao = 0
        #: Test hooks / probe: copies taken, composites drawn, texture (re)allocations.
        self.stores = 0
        self.composites = 0
        self.allocations = 0

    @property
    def size(self) -> tuple[int, int] | None:
        return None if self.rect is None else self.rect[2:]

    def holds(self, key, rect) -> bool:
        """The stored frame was taken under `key` in the viewport rectangle `rect`."""
        return self.valid and self.rect == tuple(rect) and self.key == key

    def invalidate(self) -> None:
        self.valid, self.key = False, None

    def _allocate(self, width: int, height: int) -> None:
        from pyglet import gl

        _delete_textures(self.colour, self.depth)
        self.colour = _texture(gl.GL_RGBA8, width, height, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE)
        self.depth = _texture(gl.GL_DEPTH_COMPONENT24, width, height, gl.GL_DEPTH_COMPONENT, gl.GL_FLOAT)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_COMPARE_MODE, gl.GL_NONE)
        self.allocations += 1

    def store(self, key, rect=None, colour: bool = True) -> None:
        """Copy colour and depth of `rect` (default: the current viewport) of the read framebuffer; remember `key`.
        AD-040 §15.3: `colour=False` replaces the depth alone (a refinement's sample 0, its colour the crossfade's
        start) - only over a frame of the same rectangle, else both are copied."""
        from pyglet import gl

        rect = viewport_rect() if rect is None else tuple(int(v) for v in rect)
        x, y, width, height = rect
        if width <= 0 or height <= 0:
            self.invalidate()
            return
        if not (self.valid and self.rect == rect):
            colour = True
        with _SavedState():
            if self.rect is None or self.rect[2:] != rect[2:] or not self.colour:
                self._allocate(width, height)
            copies = ((COLOUR_UNIT, self.colour), (DEPTH_UNIT, self.depth)) if colour else ((DEPTH_UNIT, self.depth),)
            for unit, texture in copies:
                gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
                gl.glBindTexture(gl.GL_TEXTURE_2D, texture)
                gl.glCopyTexSubImage2D(gl.GL_TEXTURE_2D, 0, 0, 0, x, y, width, height)
        self.rect, self.key, self.valid = rect, key, True
        self.stores += 1

    def _bound_program(self):
        if self._program is None:
            from pyglet.graphics.shader import Shader, ShaderProgram

            from .lookdev_shaders import FULLSCREEN_VERTEX_SRC

            self._program = ShaderProgram(Shader(FULLSCREEN_VERTEX_SRC, "vertex"),
                                          Shader(STORED_FRAGMENT_SRC, "fragment"))
            self._program.use()
            self._program["u_colour"] = COLOUR_UNIT
            self._program["u_depth"] = DEPTH_UNIT
        else:
            self._program.use()
        return self._program

    def composite(self) -> None:
        """Write the stored colour and depth back into the draw framebuffer, in the rectangle they were taken from."""
        from pyglet import gl

        if not self.valid:
            return
        with _SavedState():
            gl.glViewport(*self.rect)
            for cap in (gl.GL_BLEND, gl.GL_CULL_FACE, gl.GL_SCISSOR_TEST):
                gl.glDisable(cap)
            gl.glEnable(gl.GL_DEPTH_TEST)  # depth writes need the test on
            gl.glDepthFunc(gl.GL_ALWAYS)
            gl.glDepthMask(gl.GL_TRUE)
            for unit, texture in ((COLOUR_UNIT, self.colour), (DEPTH_UNIT, self.depth)):
                gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
                gl.glBindTexture(gl.GL_TEXTURE_2D, texture)
            program = self._bound_program()
            program["u_origin"] = (self.rect[0], self.rect[1])
            if not self._vao:
                vao = gl.GLuint()
                gl.glGenVertexArrays(1, ctypes.byref(vao))
                self._vao = vao.value
            gl.glBindVertexArray(self._vao)
            gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)
        self.composites += 1

    def release(self) -> None:
        from pyglet import gl

        _delete_textures(self.colour, self.depth)
        if self._vao:
            gl.glDeleteVertexArrays(1, ctypes.byref(gl.GLuint(self._vao)))
        if self._program is not None:
            self._program.delete()
        self.colour = self.depth = self._vao = 0
        self._program = None
        self.rect = None
        self.invalidate()


def check() -> bool:
    """AD-040 §15.2, the `stored_frame` feature: a 4×4 colour + depth copy from the default framebuffer and its
    composite into a scratch framebuffer (RGBA8 + DEPTH24), without a GL error and with the scratch framebuffer complete.
    The default framebuffer's content is not written; everything made is deleted, the GL state restored."""
    from pyglet import gl

    while gl.glGetError() != gl.GL_NO_ERROR:  # an earlier error must not fail this check
        pass
    side = 4
    frame = StoredFrame()
    scratch, fbo = (0, 0), gl.GLuint()
    complete = False
    try:
        with _SavedState():
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
            frame.store("check", (0, 0, side, side))
            scratch = (_texture(gl.GL_RGBA8, side, side, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE),
                       _texture(gl.GL_DEPTH_COMPONENT24, side, side, gl.GL_DEPTH_COMPONENT, gl.GL_FLOAT))
            gl.glGenFramebuffers(1, ctypes.byref(fbo))
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, fbo.value)
            gl.glFramebufferTexture2D(gl.GL_FRAMEBUFFER, gl.GL_COLOR_ATTACHMENT0, gl.GL_TEXTURE_2D, scratch[0], 0)
            gl.glFramebufferTexture2D(gl.GL_FRAMEBUFFER, gl.GL_DEPTH_ATTACHMENT, gl.GL_TEXTURE_2D, scratch[1], 0)
            complete = gl.glCheckFramebufferStatus(gl.GL_FRAMEBUFFER) == gl.GL_FRAMEBUFFER_COMPLETE
            if complete:
                frame.composite()
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
            if fbo.value:
                gl.glDeleteFramebuffers(1, ctypes.byref(fbo))
            _delete_textures(*scratch)
    finally:
        frame.release()
    return complete and gl.glGetError() == gl.GL_NO_ERROR
