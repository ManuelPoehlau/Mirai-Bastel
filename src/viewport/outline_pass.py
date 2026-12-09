"""GL side of the outline (AD-042 §19.4, M4a): a copy of the viewport's depth and one full-screen triangle that draws
the model's outline, its inner contours or a flat mask from it.

- **Copy:** the viewport rectangle of the read framebuffer's depth → one `DEPTH_COMPONENT24` texture
  (`glCopyTexSubImage2D`, the `lookdev_stored` copy), reallocated on a size change. At the overlay slot the depth buffer
  holds what the overlays are depth-tested against (Worklight meshes; LookDev's rendered, stored or refined depth).
- **LookDev:** when the room's stored frame holds this viewport's depth (AD-040 §15.2: composited, refined or just
  stored), the pass reads that texture instead of copying (the reference PC: +2.0 ms with a copy after the composite).
- **Draw:** an empty VAO and `gl_VertexID` (the `backdrop_pass` pattern), scissored to the gate (and to the viewport
  shrunk by the width);
  per pixel `texelFetch` of the depth and the farthest of its neighbours within `width` (unrolled constant offsets); the
  view depth from the projection terms (m22, m23, m32, m33). The line lies on the near side of an edge (the model's
  outermost pixels; the occluder of a depth jump). Other pixels `discard`.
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
uniform int u_style;        // 0 = outer, 1 = inner, 2 = mask
uniform int u_width;        // 1 or 2: the neighbourhood's radius in px
uniform float u_threshold;  // inner: a jump larger than threshold * view depth
uniform vec4 u_proj;        // m22, m23, m32, m33 of the projection (column-major indices 10, 11, 14, 15)
uniform vec4 u_color;
out vec4 out_color;

float view_depth(float d) {
    float z = d * 2.0 - 1.0;
    return abs((u_proj.z - z * u_proj.w) / (z * u_proj.y - u_proj.x));
}

// The farthest neighbour's depth (the view depth grows with it): one comparison decides both the silhouette (a
// background neighbour) and an inner jump. Unrolled constant offsets, no per-pixel branch: the 9800 GTX pays for a
// data-dependent loop. The scissor keeps every fetch inside the copy.
float farthest(ivec2 p) {
    float m = 0.0;
    m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(-1, -1)).r);
    m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(0, -1)).r);
    m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(1, -1)).r);
    m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(-1, 0)).r);
    m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(1, 0)).r);
    m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(-1, 1)).r);
    m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(0, 1)).r);
    m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(1, 1)).r);
    if (u_width == 2) {
        m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(-2, -2)).r);
        m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(-1, -2)).r);
        m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(0, -2)).r);
        m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(1, -2)).r);
        m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(2, -2)).r);
        m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(-2, -1)).r);
        m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(2, -1)).r);
        m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(-2, 0)).r);
        m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(2, 0)).r);
        m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(-2, 1)).r);
        m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(2, 1)).r);
        m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(-2, 2)).r);
        m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(-1, 2)).r);
        m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(0, 2)).r);
        m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(1, 2)).r);
        m = max(m, texelFetchOffset(u_depth, p, 0, ivec2(2, 2)).r);
    }
    return m;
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
    float n = farthest(p);
    float z = view_depth(d);
    if (!(n >= 1.0 || (u_style == 1 && view_depth(n) - z > u_threshold * z))) {
        discard;
    }
    out_color = u_color;
}
"""

_STYLE_CODES = {INNER: 1, MASK: 2}


def _scissor_box(rect, gate, width: int) -> tuple[int, int, int, int] | None:
    """The pixels the outline draws: the centred gate (or the whole viewport), inside the viewport shrunk by the line
    width, so every neighbour fetch stays inside the depth copy. None = empty."""
    x, y, w, h = rect
    x0, y0, x1, y1 = x, y, x + w, y + h
    if gate is not None:
        half_w, half_h = gate
        x0, x1 = max(x0, x + int((1.0 - half_w) * w / 2.0)), min(x1, x + w - int((1.0 - half_w) * w / 2.0))
        y0, y1 = max(y0, y + int((1.0 - half_h) * h / 2.0)), min(y1, y + h - int((1.0 - half_h) * h / 2.0))
    x0, y0 = max(x0, x + width), max(y0, y + width)
    x1, y1 = min(x1, x + w - width), min(y1, y + h - width)
    if x1 <= x0 or y1 <= y0:
        return None
    return x0, y0, x1 - x0, y1 - y0


class _SavedScissor:
    """The scissor test and box (the backdrop's `_SavedState` does not set them)."""

    def __enter__(self):
        from pyglet import gl

        self.enabled = bool(gl.glIsEnabled(gl.GL_SCISSOR_TEST))
        box = (gl.GLint * 4)()
        gl.glGetIntegerv(gl.GL_SCISSOR_BOX, box)
        self.box = tuple(box)
        return self

    def __exit__(self, *exc) -> None:
        from pyglet import gl

        gl.glScissor(*self.box)
        (gl.glEnable if self.enabled else gl.glDisable)(gl.GL_SCISSOR_TEST)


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

    def draw(self, outline, projection, gate=None, depth=None) -> bool:
        """Draw `outline` over the current viewport's depth; `projection` is the camera's column-major projection
        matrix (16 values). `gate` = the gate's NDC half sizes: only pixels inside it are drawn (outside it the
        passepartout darkens; ≈ a quarter of the pixels at the default overscan). `depth` = a depth texture that already
        holds this viewport's depth (LookDev's stored frame, AD-040 §15.2): read instead of a copy. False = nothing
        drawn (the pass failed in this context, or nothing to draw)."""
        if self.failed:
            return False
        from pyglet import gl

        from .lookdev_stored import viewport_rect

        x, y, width, height = viewport_rect()
        box = _scissor_box((x, y, width, height), gate, int(outline.width))
        if box is None:
            return False
        self._ensure()
        with _SavedState(texture=True, unit=DEPTH_UNIT), _SavedScissor():
            gl.glActiveTexture(gl.GL_TEXTURE0 + DEPTH_UNIT)
            gl.glBindSampler(DEPTH_UNIT, 0)
            if depth:
                gl.glBindTexture(gl.GL_TEXTURE_2D, depth)
            elif not self._copy(x, y, width, height):
                return False
            gl.glDisable(gl.GL_DEPTH_TEST)
            gl.glDepthMask(gl.GL_FALSE)
            gl.glDisable(gl.GL_CULL_FACE)
            gl.glPolygonMode(gl.GL_FRONT_AND_BACK, gl.GL_FILL)
            gl.glEnable(gl.GL_BLEND)
            gl.glBlendFuncSeparate(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA, gl.GL_ZERO, gl.GL_ONE)
            gl.glEnable(gl.GL_SCISSOR_TEST)
            gl.glScissor(*box)
            program = self._program
            program.use()
            program["u_depth"] = DEPTH_UNIT
            program["u_origin"] = (x, y)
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

    def _copy(self, x: int, y: int, width: int, height: int) -> bool:
        """The viewport's depth into the pass's texture (bound on the active unit). False = the copy failed: the pass is
        off for this context, with one notice."""
        from pyglet import gl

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
        return True

    def release(self) -> None:
        self._drop_texture()
        if self._program is not None:
            from pyglet import gl

            self._program.delete()
            self._program = None
            gl.glDeleteVertexArrays(1, ctypes.byref(gl.GLuint(self._vao)))
            self._vao = 0
