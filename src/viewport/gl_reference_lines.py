"""GLReferenceLines - an animated reference wire in world space (AD-050 §4): fixed topology, moving points.

A host overlay (`Viewport.add_overlay`, the duck-typed contract in `viewport.py`): it is not a scene object, so it is
never picked, selected, saved or edited. The topology (edge index pairs) is uploaded once into an index buffer; a new
frame writes only the point positions into the same vertex buffer (one `memmove` of `L·3` float32, no reallocation,
no Python lists). Drawn with the flat-colour program of `gl_line_overlay` (GLSL 330, `GL_LINES`, 1 px - the
reference driver has no reliable wider lines), in two passes like the SubD lines: the visible part depth-tested
(`GL_LEQUAL`) at full strength, the part behind the model (`GL_GREATER`) faint and without depth write, so the wire
reads in front of, inside and behind a sculpt.

Its points are world coordinates: `uniforms_source` (the viewport's `world_camera_uniforms`) gives the view and
projection without the edit object's model matrix. Data needs no GL context; GL objects are created on the first
`draw()` and freed by `release()`.
"""

from __future__ import annotations

import ctypes

import numpy as np

from .gl_line_overlay import EDGE_LINE_WIDTH, FlatColorLayers

#: warm orange: no production colour (selection yellow, model cyan, marks magenta) - `PROVISIONAL`
VISIBLE_RGBA = (1.0, 0.55, 0.12, 1.0)
HIDDEN_RGBA = (1.0, 0.55, 0.12, 0.28)


class GLReferenceLines:
    DRAW_UNDER_HIGHLIGHTS = False

    def __init__(self, uniforms_source=None) -> None:
        self.uniforms_source = uniforms_source
        self.visible = True
        self.dirty = False  # nothing to sync from the edit mesh
        self.visible_rgba = VISIBLE_RGBA
        self.hidden_rgba = HIDDEN_RGBA
        self._indices: np.ndarray | None = None  # (2E,) uint32
        self._positions: np.ndarray | None = None  # (L, 3) float32, the CPU copy
        self._vlist = None
        self._topology_stale = False
        self._positions_stale = False
        #: diagnostics / tests: vertex-list creations and position writes
        self.creations = 0
        self.position_writes = 0

    # -- data (no GL) -----------------------------------------------------------------------------------------------

    def set_topology(self, edges, point_count: int) -> None:
        edges = np.asarray(edges, dtype=np.uint32).reshape(-1, 2)
        if len(edges) and int(edges.max()) >= point_count:
            raise ValueError("edge index beyond the points")
        self._indices = np.ascontiguousarray(edges.reshape(-1))
        self._positions = np.zeros((int(point_count), 3), dtype=np.float32)
        self._topology_stale = True
        self._positions_stale = True

    def set_positions(self, points) -> None:
        """Copy `points` ((L, 3), the topology's count) into the CPU buffer; uploaded on the next draw."""
        if self._positions is None:
            raise ValueError("set_topology first")
        np.copyto(self._positions, points, casting="same_kind")
        self._positions_stale = True

    @property
    def edge_count(self) -> int:
        return 0 if self._indices is None else len(self._indices) // 2

    @property
    def positions(self) -> np.ndarray | None:
        return self._positions

    def sync(self, mesh, selection) -> None:  # the overlay contract; the wire does not follow the edit mesh
        self.dirty = False

    # -- GL -----------------------------------------------------------------------------------------------------------

    def _upload(self) -> None:
        from pyglet import gl

        if self._topology_stale or self._vlist is None:
            if self._vlist is not None:
                self._vlist.delete()
                self._vlist = None
            if self._indices is None or not len(self._indices):
                return
            program = FlatColorLayers.program()
            self._vlist = program.vertex_list_indexed(
                len(self._positions), gl.GL_LINES, [int(i) for i in self._indices],
                position=("f", self._positions.reshape(-1).tolist()))
            self._topology_stale = self._positions_stale = False
            self.creations += 1
            return
        if self._positions_stale:
            target = self._vlist.position  # reading it marks pyglet's region for upload
            ctypes.memmove(ctypes.addressof(target), self._positions.ctypes.data, self._positions.nbytes)
            self._positions_stale = False
            self.position_writes += 1

    def draw(self, camera_uniforms) -> None:
        if not self.visible or self._indices is None:
            return
        from pyglet import gl

        uniforms = self.uniforms_source() if self.uniforms_source is not None else camera_uniforms
        if len(uniforms) != 32:
            return
        self._upload()
        if self._vlist is None:
            return
        program = FlatColorLayers.program()
        program.use()
        program["u_view"] = tuple(uniforms[0:16])
        program["u_proj"] = tuple(uniforms[16:32])
        gl.glLineWidth(EDGE_LINE_WIDTH)
        blend_was_enabled = gl.glIsEnabled(gl.GL_BLEND)
        gl.glEnable(gl.GL_DEPTH_TEST)
        # behind the model: faint, no depth write
        gl.glDepthFunc(gl.GL_GREATER)
        gl.glDepthMask(gl.GL_FALSE)
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
        program["u_color"] = self.hidden_rgba
        self._vlist.draw(gl.GL_LINES)
        # visible part: full strength (no depth write either: the wire never occludes the model's own overlays)
        gl.glDepthFunc(gl.GL_LEQUAL)
        if self.visible_rgba[3] >= 1.0 and not blend_was_enabled:
            gl.glDisable(gl.GL_BLEND)
        program["u_color"] = self.visible_rgba
        self._vlist.draw(gl.GL_LINES)
        gl.glDepthMask(gl.GL_TRUE)
        if not blend_was_enabled:
            gl.glDisable(gl.GL_BLEND)
        gl.glDepthFunc(gl.GL_LESS)
        gl.glDisable(gl.GL_DEPTH_TEST)

    def release(self) -> None:
        if self._vlist is not None:
            self._vlist.delete()
            self._vlist = None
        self._topology_stale = True
