"""GLStrainLines - coloured lines of a readable width on and beside the head (deformation diagnostics, slice 1 of
docs/research/ANATOMICAL_FACE_ANIMATION_2026-12-30.md, §17 there). Widths `PROVISIONAL`.

A host overlay (`Viewport.add_overlay`). The reference driver draws only 1-px `GL_LINES`, so each segment is a quad the
vertex shader widens on the screen (constant width at any zoom, the same from every side), first a dark one as its
outline, then the coloured one. The points lie on the skin and a straight segment dips into it, so the depth test uses
the segment pulled a little towards the eye; what the head really covers stays covered. The points are in the edit
object's space (the camera uniforms of `draw`). No GL context needed until `draw`.
"""

from __future__ import annotations

import ctypes

import numpy as np

WIDTH_PX, SELECTED_WIDTH_PX, OUTLINE_PX = 3.0, 6.0, 1.5
OUTLINE_RGB = (0.05, 0.05, 0.07)
#: the share of the distance to the eye the depth test pulls a segment forward
PULL = 0.012

_VERTEX_SRC = """
#version 330 core
in vec3 position;
in vec3 other;
in vec2 corner;   // x: which side, y: half width in pixels
in vec3 colors;

uniform mat4 u_view;
uniform mat4 u_proj;
uniform vec2 u_viewport;
uniform float u_extra;
uniform float u_pull;
uniform vec4 u_flat;  // a > 0: this colour instead of the segment's

out vec3 v_color;

void main() {
    vec4 eye = u_view * vec4(position, 1.0);
    vec4 a = u_proj * eye;
    vec4 b = u_proj * u_view * vec4(other, 1.0);
    vec2 pa = a.xy / a.w * u_viewport, pb = b.xy / b.w * u_viewport;
    vec2 along = pb - pa;
    float len = length(along);
    along = len > 1e-4 ? along / len : vec2(1.0, 0.0);
    float half_width = corner.y + u_extra;
    vec2 offset = (vec2(-along.y, along.x) * corner.x - 0.5 * along) * half_width;
    vec4 pulled = u_proj * vec4(eye.xyz * (1.0 - u_pull), 1.0);
    gl_Position = vec4(a.xy + offset * 2.0 / u_viewport * a.w, pulled.z / pulled.w * a.w, a.w);
    v_color = u_flat.a > 0.0 ? u_flat.rgb : colors;
}
"""

_FRAGMENT_SRC = """
#version 330 core
in vec3 v_color;
out vec4 out_color;

void main() {
    out_color = vec4(v_color, 1.0);
}
"""

#: per corner of a quad: which end it sits at (0 / 1) and the side; the side flips with the end, so both ends' "left"
#: is the same edge of the ribbon
_CORNERS = ((0, 1.0), (0, -1.0), (1, 1.0), (0, 1.0), (1, 1.0), (1, -1.0))
_DTYPE = np.dtype([("position", "3f4"), ("other", "3f4"), ("corner", "2f4"), ("colors", "3f4")])


def ribbon(segments: np.ndarray, rgb: np.ndarray, wide: np.ndarray) -> np.ndarray:
    """The vertex rows (6 per segment) of `segments` (n, 2, 3) in `rgb` (n, 3), the `wide` (n,) ones thicker."""
    n = len(segments)
    out = np.zeros((n, 6), dtype=_DTYPE)
    half = 0.5 * np.where(np.asarray(wide, dtype=bool), SELECTED_WIDTH_PX, WIDTH_PX)
    for c, (end, side) in enumerate(_CORNERS):
        out["position"][:, c] = segments[:, end]
        out["other"][:, c] = segments[:, 1 - end]
        out["corner"][:, c, 0] = side
        out["corner"][:, c, 1] = half
        out["colors"][:, c] = rgb
    return out.reshape(-1)


class GLStrainLines:
    DRAW_UNDER_HIGHLIGHTS = False
    _program = None

    def __init__(self) -> None:
        self.visible = True
        self.dirty = False  # nothing to sync from the edit mesh
        self.data = np.zeros(0, dtype=_DTYPE)
        self._stale = False
        self._gl = None  # (vao, buffer)
        self._capacity = 0
        #: diagnostics / tests
        self.uploads = 0

    def set_lines(self, segments, rgb, wide) -> None:
        self.data = ribbon(np.asarray(segments, dtype=np.float32).reshape(-1, 2, 3), rgb, wide)
        self._stale = True

    def sync(self, mesh, selection) -> None:  # the overlay contract; the host sets the lines
        self.dirty = False

    @classmethod
    def program(cls):
        if cls._program is None:
            from pyglet.graphics.shader import Shader, ShaderProgram

            cls._program = ShaderProgram(Shader(_VERTEX_SRC, "vertex"), Shader(_FRAGMENT_SRC, "fragment"))
        return cls._program

    def _upload(self, program) -> None:
        from pyglet import gl

        if self._gl is None:
            buffer, vao = gl.GLuint(), gl.GLuint()
            gl.glGenBuffers(1, ctypes.byref(buffer))
            gl.glGenVertexArrays(1, ctypes.byref(vao))
            self._gl = (vao.value, buffer.value)
            gl.glBindVertexArray(vao.value)
            gl.glBindBuffer(gl.GL_ARRAY_BUFFER, buffer.value)
            for name in _DTYPE.names:
                location = gl.glGetAttribLocation(program.id, name.encode())
                kind, offset = _DTYPE.fields[name][:2]
                gl.glEnableVertexAttribArray(location)
                gl.glVertexAttribPointer(location, kind.shape[0], gl.GL_FLOAT, gl.GL_FALSE, _DTYPE.itemsize,
                                         ctypes.c_void_p(offset))
        if not self._stale:
            return
        gl.glBindBuffer(gl.GL_ARRAY_BUFFER, self._gl[1])
        if len(self.data) > self._capacity:
            gl.glBufferData(gl.GL_ARRAY_BUFFER, self.data.nbytes, self.data.ctypes.data, gl.GL_DYNAMIC_DRAW)
            self._capacity = len(self.data)
        elif len(self.data):
            gl.glBufferSubData(gl.GL_ARRAY_BUFFER, 0, self.data.nbytes, self.data.ctypes.data)
        gl.glBindBuffer(gl.GL_ARRAY_BUFFER, 0)
        self._stale = False
        self.uploads += 1

    def draw(self, camera_uniforms) -> None:
        if not self.visible or not len(self.data) or len(camera_uniforms) != 32:
            return
        from pyglet import gl

        program = self.program()
        was = gl.GLint()
        gl.glGetIntegerv(gl.GL_VERTEX_ARRAY_BINDING, ctypes.byref(was))
        view = (gl.GLint * 4)()
        gl.glGetIntegerv(gl.GL_VIEWPORT, view)
        self._upload(program)
        program.use()
        program["u_view"] = tuple(camera_uniforms[0:16])
        program["u_proj"] = tuple(camera_uniforms[16:32])
        program["u_viewport"] = (float(max(1, view[2])), float(max(1, view[3])))
        gl.glBindVertexArray(self._gl[0])
        gl.glEnable(gl.GL_DEPTH_TEST)
        gl.glDepthFunc(gl.GL_LEQUAL)
        blend_was_enabled = gl.glIsEnabled(gl.GL_BLEND)
        gl.glDisable(gl.GL_BLEND)
        gl.glDepthMask(gl.GL_FALSE)  # every outline first, then every colour on top; nothing later is hidden by them
        program["u_pull"] = PULL
        for extra, flat in ((OUTLINE_PX, (*OUTLINE_RGB, 1.0)), (0.0, (0.0, 0.0, 0.0, 0.0))):
            program["u_extra"], program["u_flat"] = extra, flat
            gl.glDrawArrays(gl.GL_TRIANGLES, 0, len(self.data))
        gl.glDepthMask(gl.GL_TRUE)
        gl.glBindVertexArray(was.value)
        if blend_was_enabled:
            gl.glEnable(gl.GL_BLEND)
        gl.glDepthFunc(gl.GL_LESS)
        gl.glDisable(gl.GL_DEPTH_TEST)
        program.stop()

    def release(self) -> None:
        if self._gl is None:
            return
        from pyglet import gl

        vao, buffer = self._gl
        gl.glDeleteBuffers(1, ctypes.byref(gl.GLuint(buffer)))
        gl.glDeleteVertexArrays(1, ctypes.byref(gl.GLuint(vao)))
        self._gl, self._capacity, self._stale = None, 0, True
