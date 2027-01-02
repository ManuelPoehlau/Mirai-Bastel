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

AD-039 §29: `EyeEnvMaps` is the eyes' counterpart for the environment - a Stage-3 sample's `EYE_ENV_VIEWS` directions of
the hemisphere the eyes look into, one hard map each, fitted to the eyeballs (every caster, only the eyes' width and
height), read by the eye pass alone (`EYE_OCC`). Memory: 2048 x 512 ≈ 4 MiB.
"""

from __future__ import annotations

import numpy as np

from . import lookdev_optics as lo
from .lookdev_shaders import EYE_ENV_UNIT, EYE_ENV_VIEWS, OCC_RAW_UNIT, OCC_UNIT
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


#: AD-039 §29 (`PROVISIONAL`): texels per side of one environment map; it covers the eyeballs only.
EYE_ENV_SIZE = 512


class EyeEnvMaps(KeyShadow):
    columns = EYE_ENV_VIEWS

    def __init__(self, size: int = EYE_ENV_SIZE) -> None:
        super().__init__(size)
        self._vps = [list(_IDENTITY_4)] * EYE_ENV_VIEWS
        self._dirs = ((0.0, 0.0, 1.0),) * EYE_ENV_VIEWS
        self._axis = (0.0, 0.0, 1.0)
        self._eye_radius = 1.0

    def update_environment(self, casters, eyes, index: int, count: int) -> bool:
        """Render the atlas for sample `index` of `count` (`lookdev_optics.eye_env_directions` around the eyes' mean
        gaze). Re-renders only on a change of casters, eyes or directions. True = it rendered."""
        eye_boxes = [(rm.derived.bounds_min, rm.derived.bounds_max, _model_key(rm, 1.0)) for rm in eyes]
        drawable = self._drawable(casters, eyes)
        if not eye_boxes or not drawable:
            return False
        axis = np.sum([_unit(model[8:11]) for _lo, _hi, model in eye_boxes], axis=0)
        # eyes looking apart (two heads back to back): the first one's gaze
        axis = _unit(axis) if np.linalg.norm(axis) > 0.1 else _unit(eye_boxes[0][2][8:11])
        sphere = self.frustum(drawable)
        key = (tuple((id(rm), rm.layout_revision, rm.content_revision, _model_key(rm, s)) for rm, s in drawable),
               tuple(axis), sphere, index, count)
        if key == self._key and self._targets:
            return False
        if not self._ensure():
            return False
        centre, radius = sphere
        eye_centre, self._eye_radius = lo.shadow_frustum(eye_boxes)
        dirs = lo.eye_env_directions(axis, index, count, EYE_ENV_VIEWS)
        self._vps = [_fitted(lo.shadow_view_projection(d, centre, radius), eye_centre, radius / self._eye_radius)
                     for d in dirs]
        self._dirs = tuple(tuple(float(c) for c in d) for d in dirs)
        self._axis = tuple(float(c) for c in axis)
        self._resolution = self.size
        self._render(drawable, self._targets[0][1], [(i * self.size, vp) for i, vp in enumerate(self._vps)])
        self._key = key
        return True

    def update(self, *args, **kwargs) -> bool:  # the key map's update has no meaning here
        raise TypeError("EyeEnvMaps: use update_environment")

    def uniforms(self) -> dict:
        """`LD_EYE_ENV_SRC`'s uniforms (the sampler on `EYE_ENV_UNIT`)."""
        return {"u_ld_eye_env": EYE_ENV_UNIT, "u_ld_eye_env_vp": [tuple(vp) for vp in self._vps],
                "u_ld_eye_env_dir": list(self._dirs), "u_ld_eye_env_axis": self._axis, "u_ld_eye_env_on": 1.0,
                "u_ld_eye_env_offset": lo.SHADOW_NORMAL_OFFSET_TEXELS * 2.0 * self._eye_radius / self.size}

    def bind(self, unit: int = EYE_ENV_UNIT) -> None:
        super().bind(unit)

    @staticmethod
    def unbind(unit: int = EYE_ENV_UNIT) -> None:
        KeyShadow.unbind(unit)


def _unit(v) -> np.ndarray:
    v = np.asarray(v, dtype=np.float64)
    return v / max(float(np.linalg.norm(v)), 1e-12)


def _fitted(view_projection, centre, zoom: float) -> list[float]:
    """`view_projection` (column-major, orthographic) with its width and height zoomed onto `centre`; the depth range
    stays, so a caster anywhere in front of the eyes still covers them."""
    m = np.asarray(view_projection, dtype=np.float64).reshape(4, 4).T
    at = m @ np.append(np.asarray(centre, dtype=np.float64), 1.0)
    m[:2, 3] -= at[:2]
    m[:2] *= zoom
    return [float(v) for v in m.T.reshape(-1)]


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
