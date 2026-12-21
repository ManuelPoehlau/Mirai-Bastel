"""Fill and rim occlusion in a Stage-3 sample (AD-040 §15.17, R-2 of the renderer audit; Manu 2026-12-15: columns 3 and
4 of the occlusion boards, „Nur in Ruhe“): one hard depth map per light, rendered from one direction of that light's
disc per sample, so the refinement's mean is the light's visibility over its disc - the `OCC_REF` rule of
`experiments/lookdev_occlusion` for fill and rim. Nothing here runs in the working frame.

- **One atlas:** both maps in one 2 x 1 depth texture (fill the left half, rim the right), `size`² each (1024², the
  key's): one texture unit (`lookdev_shaders.OCC_UNIT`, 15) where the skin pass has no other free unit. The same depth
  pass, frustum, polygon offset, casters and compare sampler as the key's map (`KeyShadow`, of which this is a
  subclass); outside a half is lit.
- **Re-rendered only on a change** (`key`): the casters (the GPU picker's key), the two directions and which lights
  are lit. A light whose colour is 0 (off) gets no view and reads visibility 1 (`u_ld_occ_on`). With fill and rim size
  0 every sample's directions are the same, so the atlas renders once per refinement.
- Owned by `LookdevPass` (`occlusion_maps()`, created on the room's entry when a jittered-key tier is reachable or on
  the first sample, deleted in its `release()`).

AD-040 §15.18: the same atlas is read as raw depth on `OCC_RAW_UNIT` (`bind_raw`, a compare-off sampler object, as
the key's S4) for fill and rim through thin parts (`OCC_THICKNESS`), where the context has that unit
(`raw_unit_available`).

Memory: 2048 x 1024 DEPTH_COMPONENT24 ≈ 8 MiB.
"""

from __future__ import annotations

from . import lookdev_optics as lo
from .lookdev_shaders import OCC_RAW_UNIT, OCC_UNIT
from .lookdev_shadow import KeyShadow

_IDENTITY_4 = (1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0)


class FillRimMaps(KeyShadow):
    columns = 2

    def __init__(self, size: int = lo.SHADOW_SIZE) -> None:
        super().__init__(size)
        self._vps = [list(_IDENTITY_4), list(_IDENTITY_4)]
        self._on = (0.0, 0.0)

    def occ_key(self, casters, directions, on) -> tuple:
        """What the atlas shows (`casters`: (RenderMesh, scale) pairs): the casters, the two directions (only those of
        lit lights count) and which lights are lit. O(casters), no GL."""
        sphere = self.frustum(casters)
        dirs = tuple(tuple(float(c) for c in d) if lit else None for d, lit in zip(directions, on))
        return (tuple((id(rm), rm.layout_revision, rm.content_revision, _model_key(rm, scale)) for rm, scale in casters),
                dirs, sphere)

    def update_lights(self, casters, directions, on, eyes=()) -> bool:
        """Render the atlas for fill direction `directions[0]` and rim direction `directions[1]`; `on`: (fill lit, rim
        lit) - an unlit light is not drawn. Re-renders only when `occ_key` changed. True = it rendered."""
        casters = self._drawable(casters, eyes)
        on = (bool(on[0]), bool(on[1]))
        key = self.occ_key(casters, directions, on)
        if key == self._key and self._targets:
            return False
        if not self._ensure():
            return False
        centre, radius = self._sphere
        views = []
        for i, (direction, lit) in enumerate(zip(directions, on)):
            if lit:
                self._vps[i] = lo.shadow_view_projection(direction, centre, radius)
                views.append((i * self.size, self._vps[i]))
        self._resolution = self.size
        self._render(casters, self._targets[0][1], views)
        self._on = tuple(1.0 if lit else 0.0 for lit in on)
        self._key = key
        return True

    def update(self, *args, **kwargs) -> bool:  # the key map's update has no meaning here
        raise TypeError("FillRimMaps: use update_lights")

    def uniforms(self) -> dict:
        """`LD_OCCLUSION_SRC`'s uniforms (the sampler on `OCC_UNIT`)."""
        return {"u_ld_occ": OCC_UNIT, "u_ld_occ_vp_fill": tuple(self._vps[0]), "u_ld_occ_vp_rim": tuple(self._vps[1]),
                "u_ld_occ_on": self._on, "u_ld_occ_texel": 1.0 / float(self.size),
                "u_ld_occ_offset": lo.SHADOW_NORMAL_OFFSET_TEXELS * 2.0 * self._sphere[1] / self.size,
                "u_ld_occ_depth": OCC_RAW_UNIT, "u_ld_occ_range": 2.0 * self._sphere[1]}  # §15.18: the raw depth

    def bind(self, unit: int = OCC_UNIT) -> None:
        super().bind(unit)

    @staticmethod
    def unbind(unit: int = OCC_UNIT) -> None:
        KeyShadow.unbind(unit)


_RAW_UNIT_OK = None


def raw_unit_available() -> bool:
    """AD-040 §15.18: the context has a fragment unit `OCC_RAW_UNIT` (`GL_MAX_TEXTURE_IMAGE_UNITS` > 16; the reference
    PC reports 32). Queried once; False without a GL context."""
    global _RAW_UNIT_OK
    if _RAW_UNIT_OK is None:
        try:
            import ctypes

            from pyglet import gl

            units = gl.GLint()
            gl.glGetIntegerv(gl.GL_MAX_TEXTURE_IMAGE_UNITS, ctypes.byref(units))
            _RAW_UNIT_OK = units.value > OCC_RAW_UNIT
        except Exception:  # no context (headless tests)
            return False
    return _RAW_UNIT_OK


def _model_key(rm, scale: float) -> tuple:
    from .lookdev_shadow import _model

    return _model(rm, scale)
