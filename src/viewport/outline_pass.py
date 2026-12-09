"""GL side of the outline (AD-042 §19.4, M4a): a copy of the viewport's depth and one full-screen triangle that draws
the model's outline, its inner contours or a flat mask from it.

- **Copy:** the viewport rectangle of the read framebuffer's depth → one `DEPTH_COMPONENT24` texture
  (`glCopyTexSubImage2D`, the `lookdev_stored` copy), reallocated on a size change. At the overlay slot the depth buffer
  holds what the overlays are depth-tested against (Worklight meshes; LookDev's rendered, stored or refined depth).
- **Draw:** an empty VAO and `gl_VertexID` (the `backdrop_pass` pattern); per pixel `texelFetch` of the depth and its
  neighbours within `width`; the view depth from the projection terms (m22, m23, m32, m33). The line lies on the near
  side of an edge (the model's outermost pixels; the occluder of a depth jump). Other pixels `discard`.
- **Unit 15:** above the LookDev and eye passes (1-12) and the stored frame (13 / 14).
- **GL state:** every draw saves and restores what it sets (`backdrop_pass._SavedState` on unit 15).
- **Fallback:** the first copy in a context checks `glGetError()` (a multisampled default framebuffer cannot be
  copied), and every copy catches pyglet's `GLException`; an error turns the pass off and leaves one notice.
"""

from __future__ import annotations

import ctypes

from .backdrop_pass import _SavedState
from .outline import INNER, MASK

DEPTH_UNIT = 15
NOTICE = "Umriss: diese Grafikkarte kann die Tiefe nicht kopieren (Kantenglättung im Treiber aus?)"

VERTEX_SRC = """#version 330 core
void main() {
    vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2) * 2.0 - 1.0;  // one triangle over the viewport
    gl_Position = vec4(p, 0.0, 1.0);
}
"""

FRAGMENT_SRC = """#version 330 core
uniform sampler2D u_depth;
uniform ivec2 u_origin;
uniform ivec2 u_size;
uniform int u_style;        // 0 = outer, 1 = inner, 2 = mask
uniform int u_width;        // the neighbourhood's radius in px
uniform float u_threshold;  // inner: a jump larger than threshold * view depth
uniform vec4 u_proj;        // m22, m23, m32, m33 of the projection (column-major indices 10, 11, 14, 15)
uniform vec4 u_color;
out vec4 out_color;

float view_depth(float d) {
    float z = d * 2.0 - 1.0;
    return abs((u_proj.z - z * u_proj.w) / (z * u_proj.y - u_proj.x));
}

void main() {
    ivec2 p = ivec2(gl_FragCoord.xy) - u_origin;
    float d = texelFetch(u_depth, p, 0).r;
    if (d >= 1.0) {
        discard;  // background: the clear value
    }
    if (u_style == 2) {
        out_color = u_color;
        return;
    }
    float z = view_depth(d);
    bool edge = false;
    for (int dy = -u_width; dy <= u_width && !edge; ++dy) {
        for (int dx = -u_width; dx <= u_width; ++dx) {
            ivec2 q = p + ivec2(dx, dy);
            if ((dx == 0 && dy == 0) || any(lessThan(q, ivec2(0))) || any(greaterThanEqual(q, u_size))) {
                continue;  // the viewport's border is no edge
            }
            float n = texelFetch(u_depth, q, 0).r;
            if (n >= 1.0 || (u_style == 1 && view_depth(n) - z > u_threshold * z)) {
                edge = true;
                break;
            }
        }
    }
    if (!edge) {
        discard;
    }
    out_color = u_color;
}
"""

_STYLE_CODES = {INNER: 1, MASK: 2}


class OutlinePass:
    def __init__(self) -> None:
        self._program = None
        self._vao = 0
        self._texture = 0
        self._size: tuple[int, int] | None = None
        self._checked = False
        self.failed = False  # the depth copy failed in this context: nothing is drawn
        self.notices: list[str] = []
        self.copies = 0  # test / probe hooks
        self.draws = 0

    def _ensure(self) -> None:
        if self._program is not None:
            return
        from pyglet import gl
        from pyglet.graphics.shader import Shader, ShaderProgram

        self._program = ShaderProgram(Shader(VERTEX_SRC, "vertex"), Shader(FRAGMENT_SRC, "fragment"))
        vao = gl.GLuint()
        gl.glGenVertexArrays(1, ctypes.byref(vao))
        self._vao = vao.value

    def _allocate(self, width: int, height: int) -> None:
        """The depth texture, bound on `DEPTH_UNIT` (the caller's saved state restores that binding)."""
        from pyglet import gl

        self._drop_texture()
        texture = gl.GLuint()
        gl.glGenTextures(1, ctypes.byref(texture))
        gl.glBindTexture(gl.GL_TEXTURE_2D, texture.value)
        gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_DEPTH_COMPONENT24, width, height, 0, gl.GL_DEPTH_COMPONENT,
                        gl.GL_FLOAT, None)
        for name, value in ((gl.GL_TEXTURE_MIN_FILTER, gl.GL_NEAREST), (gl.GL_TEXTURE_MAG_FILTER, gl.GL_NEAREST),
                            (gl.GL_TEXTURE_WRAP_S, gl.GL_CLAMP_TO_EDGE), (gl.GL_TEXTURE_WRAP_T, gl.GL_CLAMP_TO_EDGE),
                            (gl.GL_TEXTURE_MAX_LEVEL, 0), (gl.GL_TEXTURE_COMPARE_MODE, gl.GL_NONE)):
            gl.glTexParameteri(gl.GL_TEXTURE_2D, name, value)
        self._texture = texture.value
        self._size = (width, height)

    def _drop_texture(self) -> None:
        if self._texture:
            from pyglet import gl

            gl.glDeleteTextures(1, ctypes.byref(gl.GLuint(self._texture)))
        self._texture = 0
        self._size = None

    def draw(self, outline, projection) -> bool:
        """Copy the current viewport's depth and draw `outline` over it; `projection` is the camera's column-major
        projection matrix (16 values). False = nothing drawn (the pass failed in this context, or an empty viewport)."""
        if self.failed:
            return False
        from pyglet import gl

        from .lookdev_stored import viewport_rect

        x, y, width, height = viewport_rect()
        if width <= 0 or height <= 0:
            return False
        self._ensure()
        with _SavedState(texture=True, unit=DEPTH_UNIT):
            gl.glActiveTexture(gl.GL_TEXTURE0 + DEPTH_UNIT)
            gl.glBindSampler(DEPTH_UNIT, 0)
            if not self._checked:  # an earlier error must not fail the check (`lookdev_stored.check` does the same)
                while gl.glGetError() != gl.GL_NO_ERROR:
                    pass
            if self._size != (width, height) or not self._texture:
                self._allocate(width, height)
            else:
                gl.glBindTexture(gl.GL_TEXTURE_2D, self._texture)
            try:  # pyglet's `debug_gl` (on by default) raises on the error; without it `glGetError` reports it
                gl.glCopyTexSubImage2D(gl.GL_TEXTURE_2D, 0, 0, 0, x, y, width, height)
                copied = True
            except gl.GLException:
                copied = False
            self.copies += 1
            if not self._checked or not copied:
                self._checked = True
                if not copied or gl.glGetError() != gl.GL_NO_ERROR:
                    self.failed = True
                    self.notices.append(NOTICE)
                    return False
            gl.glDisable(gl.GL_DEPTH_TEST)
            gl.glDepthMask(gl.GL_FALSE)
            gl.glDisable(gl.GL_CULL_FACE)
            gl.glPolygonMode(gl.GL_FRONT_AND_BACK, gl.GL_FILL)
            gl.glEnable(gl.GL_BLEND)
            gl.glBlendFuncSeparate(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA, gl.GL_ZERO, gl.GL_ONE)
            program = self._program
            program.use()
            program["u_depth"] = DEPTH_UNIT
            program["u_origin"] = (x, y)
            program["u_size"] = (width, height)
            program["u_style"] = _STYLE_CODES.get(outline.style, 0)
            program["u_width"] = int(outline.width)
            program["u_threshold"] = float(outline.threshold)
            program["u_proj"] = tuple(float(projection[i]) for i in (10, 11, 14, 15))
            alpha = float(outline.mask_alpha) if outline.style == MASK else 1.0
            program["u_color"] = (*(float(c) for c in outline.colour), alpha)
            gl.glBindVertexArray(self._vao)
            gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)
        self.draws += 1
        return True

    def release(self) -> None:
        self._drop_texture()
        if self._program is not None:
            from pyglet import gl

            self._program.delete()
            self._program = None
            gl.glDeleteVertexArrays(1, ctypes.byref(gl.GLuint(self._vao)))
            self._vao = 0
