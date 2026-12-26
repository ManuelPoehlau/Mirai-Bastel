"""GLGapPoints - the performer-side gap view's points (AD-053 §5.7): one round point per face landmark, coloured by
its region's gap (green explained, yellow partly, red missing), drawn on the rebuilt face.

A host overlay (`Viewport.add_overlay`), a `GLPointOverlay` with three layers of its own; its points are world
coordinates, so it draws with `uniforms_source` (the viewport's `world_camera_uniforms`) like `GLReferenceLines`.
Colours and sizes `PROVISIONAL`. No GL context needed until `draw`.
"""

from __future__ import annotations

from .gl_point_overlay import GLPointOverlay

GREEN_LAYER, YELLOW_LAYER, RED_LAYER = "gap_green", "gap_yellow", "gap_red"
GAP_LAYERS = (GREEN_LAYER, YELLOW_LAYER, RED_LAYER)


class GLGapPoints(GLPointOverlay):
    LAYERS = GAP_LAYERS
    LAYER_STYLES = {
        GREEN_LAYER: ((0.35, 0.85, 0.4, 0.85), 4.0),
        YELLOW_LAYER: ((1.0, 0.85, 0.2, 0.95), 5.0),
        RED_LAYER: ((1.0, 0.25, 0.2, 1.0), 6.0),
    }
    DRAW_UNDER_HIGHLIGHTS = False

    def __init__(self, uniforms_source=None) -> None:
        super().__init__()
        self.uniforms_source = uniforms_source
        self.visible = True
        self.dirty = False

    def set_bins(self, positions, bins) -> None:
        """`positions` (468, 3), `bins` (468,) 0 / 1 / 2."""
        for code, layer in enumerate(GAP_LAYERS):
            self.set_points(layer, [tuple(map(float, p)) for p, b in zip(positions, bins) if int(b) == code])

    def clear(self) -> None:
        for layer in GAP_LAYERS:
            self.set_points(layer, [])

    def sync(self, mesh, selection) -> None:  # the overlay contract; the points do not follow the edit mesh
        self.dirty = False

    def draw(self, camera_uniforms) -> None:
        if not self.visible:
            return
        uniforms = self.uniforms_source() if self.uniforms_source is not None else camera_uniforms
        super().draw(uniforms)

    def release(self) -> None:
        for vlist in self._vertex_lists.values():
            vlist.delete()
        self._vertex_lists.clear()
        self._stale = set(GAP_LAYERS)
