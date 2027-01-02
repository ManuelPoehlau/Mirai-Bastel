"""NumPy twins of `lookdev_shaders` (AD-038 §6) and the LookDev frame dict - GL-free, the `eye_optics` <-> `eye_shaders`
pattern (parity: `tests/test_gl_lookdev_parity.py`, `tests/test_lookdev_optics.py`).

- `Studio`: the parametric analytic studio (dome + at most 4 soft rectangles), the eye's `td_env` with its constants as
  values. `EYE_STUDIO` is the eye's own; `ld_studio(d, r, EYE_STUDIO) == eye_optics.td_env(d, r)`.
- `sh9_project(studio)`: SH9 irradiance / pi over 4,096 Fibonacci directions - so a Lambert albedo times `sh9_eval(n)`
  is the diffuse light. Cached by the studio's *content* (`project_cached`); intensity and rotation are uniforms.
- `srgb_decode` / `srgb_encode`, the tone curves, `lookdev_output` (exposure -> tone -> encode).
- `ld_diffuse` / `ld_specular`: the three lights (key, fill, rim) as the shader evaluates them.
- `frame_uniforms(state, camera)`: one dict per frame for the skin pass and the eye's LOOKDEV variant, the pattern of
  `Viewport.light_uniforms()`. `state` is a `LookdevState` (the session studio, `mirai.lookdev_presets`).
- P3 (AD-039 §2.1): `LookdevEffects` (the effect switches, view state in `LookdevState.effects`), `effective` /
  `effect_reasons` (dependencies and missing features); S1 (§4): `shadow_frustum`, `shadow_view_projection`,
  `shadow_resolution`, `shadow_coords`, `pcf_visibility` and `ld_key_shadowed`, the twins of
  `lookdev_shaders.LD_SHADOW_SRC` and the `SHADOW` block; S3 (§6): `ld_direct_dual` / `ld_specular_dual`, the twins of
  `lookdev_shaders.LD_DUAL_LOBE_SRC` (`ld_key_shadowed(..., dual=True)` for the `SHADOW` block with `DUAL_LOBE`);
  S4 (§7): `bilinear_depth`, `key_transmission` and `ld_backscatter`, the twins of `lookdev_shaders.LD_THICKNESS_SRC`
  and the `THICKNESS` block; S7 (§10): `normal_map_tangent`, `cotangent_frame`, `ld_normal_mapped` and
  `map_roughness`, the twins of `lookdev_shaders.LD_NORMAL_MAP_SRC` and the `ROUGHNESS_MAP` block; S5 (§8):
  `cube_face_direction`, `cube_texel_directions`, `prefilter_ggx` and `cube_lod`, the twins of
  `lookdev_shaders.CUBE_PREFILTER_SRC` and `LD_CUBE_SRC`; S6 (§9): `face_material_slots` (the slot each face draws,
  later region wins) and `region_slot`, the twin of the `REGIONS` block's slot pick; S8 (§23): `ld_area_wrap` and
  `ld_diffuse_area`, the twins of `lookdev_shaders.LD_AREA_SRC` (`ld_key_shadowed(..., area=True)` for the `SHADOW`
  block with `AREA_DIFFUSE`; `eye_sclera_shadowed(..., area=True)` for the eye's, §26).

World frame as `light_rig` (Y up, the model faces +Z, azimuth from +Z toward +X). The studio's frame turns by
`rotation` degrees about Y; with "Licht folgt Kamera" it is the camera's (`right`, `up`, `-forward`), as
`light_rig.frame_for(SPACE_CAMERA)`. Lights and rectangles are given in that frame.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, fields
from pathlib import Path

import numpy as np

from . import eye_optics as eo
from .light_rig import kelvin_to_rgb
from .lookdev_shaders import (SOFT_SHADOW_BAND_LIFT, SOFT_SHADOW_CONE, SOFT_SHADOW_FADE, SOFT_SHADOW_LEVEL,
                              SOFT_SHADOW_MAX, SOFT_SHADOW_NEAR, SOFT_SHADOW_PCF_MIN, SOFT_SHADOW_PCF_TAPS,
                              SOFT_SHADOW_SEARCH, SOFT_SHADOW_SEARCH_MIN, SOFT_SHADOW_SEARCH_TAPS)
from .lookdev_shaders import LTC_FADE_SIZE
from .lookdev_shaders import (AREA_SIN_MAX, AREA_SIN_MIN, CUBE_LEVELS, CUBE_SAMPLES, DUAL_LOBE_MIX, DUAL_LOBE_SCALES, MAX_STUDIO, NORMAL_MAP_ZERO,
                              SHADOW_DEPTH_BIAS, SHADOW_WRAP_LIFT, THICKNESS_EDGE, THICKNESS_FACE, THICKNESS_SCALE,
                              TONE_CURVES)

LUMA = np.array([0.2126, 0.7152, 0.0722])
SH_DIRECTIONS = 4096
LIGHT_NAMES = ("key", "fill", "rim")


# -- colour ------------------------------------------------------------------------------------------------------------

def srgb_decode(c) -> np.ndarray:
    c = np.clip(np.asarray(c, dtype=np.float64), 0.0, 1.0)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def srgb_encode(c) -> np.ndarray:
    c = np.clip(np.asarray(c, dtype=np.float64), 0.0, 1.0)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1.0 / 2.4) - 0.055)


def tone(c, curve: str = "reinhard") -> np.ndarray:
    """The tone curve on linear rgb (..., 3): luminance Reinhard (hue-preserving; the M1 default) or a clamp."""
    c = np.asarray(c, dtype=np.float64)
    if curve == "clamp":
        return np.clip(c, 0.0, 1.0)
    return c / (1.0 + np.sum(c * LUMA, axis=-1, keepdims=True))


def lookdev_output(c, exposure: float = 1.0, curve: str = "reinhard") -> np.ndarray:
    """Linear rgb -> the display value: exposure (a factor, 2^EV), the tone curve, sRGB encode - once per pixel."""
    return srgb_encode(tone(np.maximum(np.asarray(c, dtype=np.float64), 0.0) * exposure, curve))


# -- P3 effect switches (AD-039 §2.1) -----------------------------------------------------------------------------------

@dataclass(frozen=True)
class LookdevEffects:
    """The P3 effects' on/off (view state, `view.lookdev.effects`, no Undo). A field joins with its slice, default on
    once the slice is built (AD-039 §2.1). `shadow` (S1): the key's shadow map on skin and teeth; `eye_shadow` (S2): the
    eyes receive it (the lids' shadow from the geometry), needs `shadow`; `dual_lobe` (S3): the skin's highlight from the
    three lights as two lobes; `thickness` (S4): the key's light through thin parts, from the key's map, needs `shadow`;
    `cube` (S5): the skin's studio reflection from the studio's prefiltered cube; `regions` (S6): the objects' region
    materials (off = one material per object); `maps` (S7): the materials' roughness, normal and translucency maps;
    `area_diffuse` (S8, „Weiches Licht“): the lights' diffuse term as finite emitters, each light's size softening its
    terminator - **off** by default until Manu's practical test (AD-039 §23); `soft_shadow` (S9, „Weicher Schatten“):
    the key's penumbra grows with the distance to the blocker and the key's size (PCSS, the map at full resolution),
    needs `shadow` - **off** by default until Manu's practical test (AD-039 §24). The fields stand in the AD's slice
    order (S5, S6 before S7; persistence is by name)."""

    shadow: bool = True
    eye_shadow: bool = True
    dual_lobe: bool = True
    thickness: bool = True
    cube: bool = True
    regions: bool = True
    maps: bool = True
    area_diffuse: bool = False
    soft_shadow: bool = False

    @classmethod
    def names(cls) -> tuple[str, ...]:
        return tuple(f.name for f in fields(cls))

    def as_dict(self) -> dict[str, bool]:
        return {name: bool(getattr(self, name)) for name in self.names()}


#: The feature each effect needs (`viewport.lookdev_features`), and the effect it depends on (AD-039 §2.1 / §2.2).
EFFECT_FEATURE = {"shadow": "depth_texture", "thickness": "sampler_objects", "cube": "cube_rgba16f",
                  "regions": "texture_units", "maps": "texture_units", "soft_shadow": "sampler_objects"}
EFFECT_NEEDS: dict[str, str] = {"eye_shadow": "shadow", "thickness": "shadow", "soft_shadow": "shadow"}
#: The panel's reasons for a greyed effect (German, the panel's language).
FEATURE_REASON = {"depth_texture": "Tiefentextur fehlt", "sampler_objects": "Sampler-Objekte fehlen",
                  "cube_rgba16f": "Cube-Ziel fehlt", "texture_units": "zu wenige Textureinheiten"}
EFFECT_LABEL = {"shadow": "Schatten", "eye_shadow": "Augen-Schatten", "dual_lobe": "Doppel-Glanz",
                "thickness": "Durchleuchtung", "cube": "Umgebungs-Cube", "regions": "Region-Materialien",
                "maps": "Maps", "area_diffuse": "Weiches Licht", "soft_shadow": "Weicher Schatten"}


def effect_reasons(effects: LookdevEffects, features=None) -> dict[str, str | None]:
    """Why each effect is not available (None = it is): a missing feature (`features` a `FeatureReport` or None before
    the check ran: nothing known missing yet), or the effect it needs being off ("braucht Schatten")."""
    out: dict[str, str | None] = {}
    for name in LookdevEffects.names():
        feature = EFFECT_FEATURE.get(name)
        reason = None
        if feature is not None and features is not None and not getattr(features, feature, True):
            reason = FEATURE_REASON.get(feature, feature)
        needed = EFFECT_NEEDS.get(name)
        if reason is None and needed is not None and (not getattr(effects, needed) or out.get(needed)):
            reason = f"braucht {EFFECT_LABEL.get(needed, needed)}"
        out[name] = reason
    return out


def effective(effects: LookdevEffects, features=None) -> LookdevEffects:
    """The effects a frame draws: switched on, their feature present, the effect they need effective too."""
    reasons = effect_reasons(effects, features)
    return LookdevEffects(**{name: bool(getattr(effects, name)) and reasons[name] is None
                             for name in LookdevEffects.names()})


# -- the parametric studio ---------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Softbox:
    """One studio rectangle: azimuth / elevation of its centre and half width / height (degrees, studio frame), its
    linear radiance."""

    azimuth: float
    elevation: float
    half_width: float
    half_height: float
    radiance: tuple[float, float, float]


@dataclass(frozen=True)
class Studio:
    """The studio's content: the dome (zenith, horizon, floor, linear) and its rectangles. Hashable: the SH9 cache key."""

    zenith: tuple[float, float, float]
    horizon: tuple[float, float, float]
    floor: tuple[float, float, float]
    softboxes: tuple[Softbox, ...] = ()
    horizon_width: float = eo.STUDIO_HORIZON_WIDTH
    edge_sigma: float = eo.STUDIO_EDGE_SIGMA

    def __post_init__(self) -> None:
        if len(self.softboxes) > MAX_STUDIO:
            raise ValueError(f"at most {MAX_STUDIO} studio rectangles")

    def frames(self) -> list[tuple[np.ndarray, np.ndarray, np.ndarray, tuple[float, float], tuple]]:
        """(centre, right, up, (half width, half height) in radians, radiance) per rectangle, as
        `eye_optics.studio_frames`."""
        out = []
        for box in self.softboxes:
            c = eo.local_direction(box.azimuth, box.elevation)
            right = np.cross(np.array([0.0, 1.0, 0.0]), c)
            right /= np.linalg.norm(right)
            out.append((c, right, np.cross(c, right), (math.radians(box.half_width), math.radians(box.half_height)),
                        tuple(box.radiance)))
        return out


#: The eye's studio (`eye_optics` constants) as a `Studio`.
EYE_STUDIO = Studio(tuple(eo.STUDIO_ZENITH), tuple(eo.STUDIO_HORIZON), tuple(eo.STUDIO_FLOOR),
                    tuple(Softbox(az, el, hw, hh, tuple(rad)) for az, el, hw, hh, rad in eo.STUDIO_LIGHTS))


def ld_studio(d, roughness: float, studio: Studio) -> np.ndarray:
    """Linear radiance (..., 3) of `studio` toward unit directions `d` (studio frame), as a lobe of `roughness` sees it
    (GLSL `ld_studio`)."""
    d = np.asarray(d, dtype=np.float64)
    lobe = eo.TD_SIGMA_SCALE * (roughness * roughness) ** eo.TD_SIGMA_POWER
    sigma = math.sqrt(studio.edge_sigma ** 2 + lobe ** 2)
    width = math.sqrt(studio.horizon_width ** 2 + lobe ** 2)
    y = d[..., 1]
    zenith, horizon, floor = (np.asarray(c, dtype=np.float64) for c in (studio.zenith, studio.horizon, studio.floor))
    sky = horizon + (zenith - horizon) * np.clip(y, 0, 1)[..., None]
    t = np.clip((y + width) / (2.0 * width), 0.0, 1.0)
    out = floor + (sky - floor) * (t * t * (3.0 - 2.0 * t))[..., None]
    for c, right, up, (hw, hh), radiance in studio.frames():
        dc = np.sum(d * c, axis=-1)
        x = np.arctan2(np.sum(d * right, axis=-1), dc + 1e-12)
        yy = np.arctan2(np.sum(d * up, axis=-1), dc + 1e-12)
        s = np.clip(dc / 0.25, 0.0, 1.0)
        w = eo._box(x, hw, sigma) * eo._box(yy, hh, sigma) * (s * s * (3.0 - 2.0 * s))
        out = out + w[..., None] * np.asarray(radiance, dtype=np.float64)
    return out


# -- SH9 ---------------------------------------------------------------------------------------------------------------

SH_BAND = np.array([math.pi] + [2.0 * math.pi / 3.0] * 3 + [math.pi / 4.0] * 5)


def sh9_basis(d) -> np.ndarray:
    """The 9 real SH basis functions at unit directions `d` (..., 3) -> (..., 9), in the order `sh9()` reads."""
    d = np.asarray(d, dtype=np.float64)
    x, y, z = d[..., 0], d[..., 1], d[..., 2]
    return np.stack([np.full_like(x, 0.282095), 0.488603 * y, 0.488603 * z, 0.488603 * x, 1.092548 * x * y,
                     1.092548 * y * z, 0.315392 * (3.0 * z * z - 1.0), 1.092548 * x * z,
                     0.546274 * (x * x - y * y)], axis=-1)


def fibonacci_directions(count: int) -> np.ndarray:
    i = np.arange(count) + 0.5
    z = 1.0 - 2.0 * i / count
    r = np.sqrt(np.maximum(0.0, 1.0 - z * z))
    phi = math.pi * (3.0 - math.sqrt(5.0)) * i
    return np.stack([r * np.cos(phi), r * np.sin(phi), z], axis=-1)


def sh9_project(studio: Studio, count: int = SH_DIRECTIONS) -> np.ndarray:
    """SH9 irradiance / pi of the studio (its sharp radiance, roughness 0): projected over `count` Fibonacci
    directions, convolved with the clamped cosine (pi, 2pi/3, pi/4), divided by pi. (9, 3)."""
    d = fibonacci_directions(count)
    coeffs = sh9_basis(d).T @ ld_studio(d, 0.0, studio) * (4.0 * math.pi / count)
    return coeffs * SH_BAND[:, None] / math.pi


def sh9_eval(sh, n) -> np.ndarray:
    """GLSL `sh9(n)`: (..., 3) at unit normals `n` (studio frame)."""
    return sh9_basis(n) @ np.asarray(sh, dtype=np.float64)


_SH_CACHE: dict = {}


def project_cached(studio: Studio) -> np.ndarray:
    """`sh9_project` once per studio content (a preset or an edit of the studio itself, AD-038 §6)."""
    sh = _SH_CACHE.get(studio)
    if sh is None:
        if len(_SH_CACHE) > 16:
            _SH_CACHE.clear()
        sh = _SH_CACHE[studio] = sh9_project(studio)
    return sh


# -- the lights --------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class StudioLight:
    """Key, fill or rim: on, intensity (relative), direction in the studio frame (degrees), colour (Kelvin) and size
    (added to the specular alpha: the highlight's softness)."""

    on: bool = True
    intensity: float = 1.0
    azimuth: float = 0.0
    elevation: float = 0.0
    kelvin: float = 6500.0
    size: float = 0.1

    def colour(self) -> tuple[float, float, float]:
        if not self.on:
            return (0.0, 0.0, 0.0)
        return tuple(float(c) * self.intensity for c in kelvin_to_rgb(self.kelvin))


@dataclass(frozen=True)
class LookdevState:
    """The session studio (AD-038 §6): preset name, rotation (degrees about the vertical), environment intensity,
    exposure (EV), tone curve, the three lights, "Licht folgt Kamera", the studio content, the background (display
    values as picked: solid = bottom == top) and the P3 effect switches (AD-039 §2.1)."""

    preset: str
    studio: Studio
    key: StudioLight
    fill: StudioLight
    rim: StudioLight
    rotation: float = 0.0
    env_intensity: float = 1.0
    exposure: float = 0.0
    tone_curve: str = "reinhard"
    follow_camera: bool = False
    background: tuple[tuple[float, float, float], tuple[float, float, float]] = ((0.1, 0.1, 0.11), (0.1, 0.1, 0.11))
    background_gradient: bool = False
    #: AD-039 §2.1: the P3 effect switches (part of the state, so the frame cache key covers them).
    effects: LookdevEffects = field(default_factory=LookdevEffects)

    def __post_init__(self) -> None:
        if self.tone_curve not in TONE_CURVES:
            raise ValueError(f"tone curve: {tuple(TONE_CURVES)}")

    def lights(self) -> tuple[StudioLight, StudioLight, StudioLight]:
        return (self.key, self.fill, self.rim)

    def background_colours(self) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
        """(bottom, top) as drawn: a solid background draws its bottom colour everywhere."""
        bottom, top = self.background
        return (tuple(bottom), tuple(top if self.background_gradient else bottom))


def studio_frame(state: LookdevState, camera=None) -> np.ndarray:
    """3x3, columns = the studio's X, Y, Z in world: the world (or the camera's frame with "Licht folgt Kamera" and a
    camera with `basis()`) turned by `rotation` about its Y."""
    if state.follow_camera and getattr(camera, "basis", None) is not None:
        forward, right, up = camera.basis()
        base = np.column_stack([np.asarray(right, float), np.asarray(up, float), -np.asarray(forward, float)])
    else:
        base = np.identity(3)
    a = math.radians(state.rotation)
    turn = np.array([[math.cos(a), 0.0, math.sin(a)], [0.0, 1.0, 0.0], [-math.sin(a), 0.0, math.cos(a)]])
    return base @ turn


def light_directions(state: LookdevState, camera=None) -> np.ndarray:
    """(3, 3): key, fill, rim toward the light, world, unit."""
    frame = studio_frame(state, camera)
    return np.stack([frame @ eo.local_direction(light.azimuth, light.elevation) for light in state.lights()])


def key_frame(key_dir) -> tuple[np.ndarray, np.ndarray]:
    """(up, right) of the key's own area frame (B5): right = world up x key, up = key x right."""
    k = np.asarray(key_dir, dtype=np.float64)
    ref = np.array([0.0, 1.0, 0.0]) if abs(k[1]) < 0.999 else np.array([1.0, 0.0, 0.0])
    right = np.cross(ref, k)
    right /= np.linalg.norm(right)
    return np.cross(k, right), right


def ld_wrap(ndl, w) -> np.ndarray:
    ndl = np.asarray(ndl, dtype=np.float64)[..., None]
    w = np.asarray(w, dtype=np.float64)
    return np.maximum((ndl + w) / (1.0 + w), 0.0)


def ld_area_wrap(ndl, w, size) -> np.ndarray:
    """GLSL `ld_area_wrap` (S8, AD-039 §23): a sphere light of sin sigma = size x `AREA_SIN_MAX` - the C1 horizon
    spline (x + s)² / 4s over the band |x| < s of the wrapped cosine x = n.l + w, x above it, then / (1 + w). Size 0 is
    `ld_wrap` (within s / 4 = 2.5e-5 at the floor `AREA_SIN_MIN`); where x >= s it is `ld_wrap` exactly."""
    ndl = np.asarray(ndl, dtype=np.float64)[..., None]
    w = np.asarray(w, dtype=np.float64)
    s = np.maximum(np.asarray(size, dtype=np.float64) * AREA_SIN_MAX, AREA_SIN_MIN)[..., None]
    x = ndl + w
    t = np.maximum(x + s, 0.0)
    return np.where(x >= s, x, t * t / (4.0 * s)) / (1.0 + w)


def ld_diffuse(n, wrap, values: dict) -> np.ndarray:
    """GLSL `ld_diffuse` from a frame dict: SH9 (rotated, scaled) + the three lights with a per-channel wrap."""
    n = np.asarray(n, dtype=np.float64)
    rot = np.asarray(values["u_ld_env_rot"], dtype=np.float64).reshape(3, 3).T  # column-major -> row-major
    out = values["u_ld_env_intensity"] * sh9_eval(values["u_ld_sh"], n @ rot.T)
    for d, c in zip(values["u_ld_light_dir"], values["u_ld_light_color"]):
        out = out + np.asarray(c) * ld_wrap(np.sum(n * np.asarray(d), -1), wrap)
    return out


def ld_diffuse_area(n, wrap, values: dict) -> np.ndarray:
    """GLSL `ld_diffuse_area` (S8): `ld_diffuse` with `ld_area_wrap`, each light with its own size."""
    n = np.asarray(n, dtype=np.float64)
    rot = np.asarray(values["u_ld_env_rot"], dtype=np.float64).reshape(3, 3).T  # column-major -> row-major
    out = values["u_ld_env_intensity"] * sh9_eval(values["u_ld_sh"], n @ rot.T)
    for d, c, size in zip(values["u_ld_light_dir"], values["u_ld_light_color"], values["u_ld_light_size"]):
        out = out + np.asarray(c) * ld_area_wrap(np.sum(n * np.asarray(d), -1), wrap, size)
    return out


def ggx_d(n_dot_h, alpha):
    a2 = alpha * alpha
    d = n_dot_h * n_dot_h * (a2 - 1.0) + 1.0
    return a2 / (math.pi * d * d)


def smith_vis(n_dot_l, n_dot_v, alpha):
    a2 = alpha * alpha
    gv = n_dot_l * np.sqrt(n_dot_v * n_dot_v * (1.0 - a2) + a2)
    gl = n_dot_v * np.sqrt(n_dot_l * n_dot_l * (1.0 - a2) + a2)
    return 0.5 / np.maximum(gv + gl, 1e-12)


def direct_specular(n, v, l, roughness, f0) -> np.ndarray:
    """GLSL `direct_specular` (`eye_shaders.EYE_LIB_SRC`): GGX D x Smith V x N.L x Schlick F."""
    n, v, l = (np.asarray(x, dtype=np.float64) for x in (n, v, l))
    h = eo.normalize(v + l)
    nl = np.sum(n * l, -1)
    nv = np.maximum(np.sum(n * v, -1), 1e-4)
    r = np.maximum(roughness, eo.MIN_DIRECT_ROUGHNESS)
    a = r * r
    out = (ggx_d(np.maximum(np.sum(n * h, -1), 0.0), a) * smith_vis(nl, nv, a) * nl
           * eo.schlick_scalar(f0, np.maximum(np.sum(v * h, -1), 0.0)))
    return np.where(nl <= 0.0, 0.0, out)


def ld_lobe(roughness, size):
    """GLSL `ld_lobe` of the skin (AD-040 §15.15, `lookdev_shaders.LD_LOBE_DISC_SRC`): the light's disc widens the lobe,
    alpha' = sqrt(alpha^2 + (k tan(sigma / 2))^2), sin sigma = size x `AREA_SIN_MAX`. The eye keeps `alpha + size`
    (`ld_lobe_alpha_size`)."""
    from .lookdev_shaders import AREA_SIN_MAX, LOBE_DISC_K

    s = np.clip(np.asarray(size, dtype=np.float64), 0.0, 1.0) * AREA_SIN_MAX
    t = LOBE_DISC_K * s / (1.0 + np.sqrt(1.0 - s * s))
    a = np.asarray(roughness, dtype=np.float64) ** 2
    return np.sqrt(np.minimum(np.sqrt(a * a + t * t), 1.0))


def ld_lobe_alpha_size(roughness, size):
    """The eye's `ld_lobe` (`lookdev_shaders.LD_COMMON_SRC`, LD-2): alpha + size."""
    return np.sqrt(np.minimum(np.asarray(roughness) ** 2 + size, 1.0))


def ld_specular(n, v, roughness, f0, values: dict, lobe=None) -> np.ndarray:
    """GLSL `ld_specular`: the three lights' GGX highlights, each lobe widened by the light's size."""
    out = 0.0
    for d, c, s in zip(values["u_ld_light_dir"], values["u_ld_light_color"], values["u_ld_light_size"]):
        out = out + np.asarray(c) * direct_specular(n, v, d, (ld_lobe if lobe is None else lobe)(roughness, s), f0)[..., None]
    return out


def ld_direct_dual(n, v, l, roughness, size, f0) -> np.ndarray:
    """GLSL `ld_direct_dual` (S3, AD-039 §6): one light's highlight as two GGX lobes - roughness x 0.75 and x 1.3, each
    widened by the light's size, mixed 0.85 / 0.15."""
    roughness = np.asarray(roughness, dtype=np.float64)
    sharp = direct_specular(n, v, l, ld_lobe(roughness * DUAL_LOBE_SCALES[0], size), f0)
    broad = direct_specular(n, v, l, ld_lobe(roughness * DUAL_LOBE_SCALES[1], size), f0)
    return DUAL_LOBE_MIX * sharp + (1.0 - DUAL_LOBE_MIX) * broad


def ld_specular_dual(n, v, roughness, f0, values: dict) -> np.ndarray:
    """GLSL `ld_specular_dual`: `ld_specular` with `ld_direct_dual` per light."""
    out = 0.0
    for d, c, s in zip(values["u_ld_light_dir"], values["u_ld_light_color"], values["u_ld_light_size"]):
        out = out + np.asarray(c) * ld_direct_dual(n, v, d, roughness, s, f0)[..., None]
    return out


# -- AD-049: the lights' highlight as LTC over the light's disc --------------------------------------------------------

LTC_PATH = Path(__file__).resolve().parent / "data" / "lookdev_ltc.npz"
_LTC = None


def ltc_table() -> dict:
    """The fitted table (`tools/lookdev_ltc_fit.py`): `matrix` (64, 64, 4) the forward M's (a, b, d, e) of
    [[a, 0, b], [0, 1, 0], [d, 0, e]], `amplitude` (64, 64, 2) = (A, B), `sphere` (64, 64); index [j, i], loaded once."""
    global _LTC
    if _LTC is None:
        with np.load(LTC_PATH) as data:
            _LTC = {name: np.asarray(data[name], dtype=np.float64) for name in ("matrix", "amplitude", "sphere")}
    return _LTC


def ltc_texture_data() -> np.ndarray:
    """The skin's LTC texture (128, 64, 4) float32, row 0 first (GL's v = 0): rows 0-63 the matrix (a, b, d, e), rows
    64-127 (A, B, 0, sphere) - `LD_LTC_SRC` reads the halves at v / 2 and 0.5 + v / 2."""
    t = ltc_table()
    second = np.concatenate([t["amplitude"], np.zeros(t["sphere"].shape + (1,)), t["sphere"][..., None]], -1)
    return np.concatenate([t["matrix"], second], 0).astype(np.float32)


def _ltc_bilinear(table, u, v) -> np.ndarray:
    """GL's bilinear fetch of a 64² table (index [j, i]) at u, v in [0, 1] mapped to the texel centres 0 ... 63."""
    side = table.shape[0]
    x = np.clip(np.asarray(u, dtype=np.float64), 0.0, 1.0) * (side - 1)
    y = np.clip(np.asarray(v, dtype=np.float64), 0.0, 1.0) * (side - 1)
    x0 = np.minimum(np.floor(x).astype(int), side - 2)
    y0 = np.minimum(np.floor(y).astype(int), side - 2)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    return ((table[y0, x0] * (1 - fx) + table[y0, x0 + 1] * fx) * (1 - fy)
            + (table[y0 + 1, x0] * (1 - fx) + table[y0 + 1, x0 + 1] * fx) * fy)


def ltc_lookup(roughness, nv) -> tuple[np.ndarray, np.ndarray]:
    """GLSL `ld_ltc_matrix` / `ld_ltc_amplitude`: (the matrix's (a, b, d, e), (A, B)) at the perceptual roughness
    (clamped to [`MIN_DIRECT_ROUGHNESS`, 1], as `direct_specular`) and n.v (u = r, v = sqrt(1 - n.v))."""
    r = np.clip(np.maximum(np.asarray(roughness, dtype=np.float64), eo.MIN_DIRECT_ROUGHNESS), 0.0, 1.0)
    t = np.sqrt(1.0 - np.clip(np.asarray(nv, dtype=np.float64), 0.0, 1.0))
    table = ltc_table()
    return _ltc_bilinear(table["matrix"], r, t), _ltc_bilinear(table["amplitude"], r, t)


def ltc_sphere(elevation, form) -> np.ndarray:
    """GLSL `ld_ltc_sphere`: the horizon-clipped sphere's integral over its form factor (u = elevation / 2 + 1 / 2,
    v = the form factor)."""
    u = np.asarray(elevation, dtype=np.float64) * 0.5 + 0.5
    return _ltc_bilinear(ltc_table()["sphere"][..., None], u, form)[..., 0]


def ltc_basis(w) -> tuple[np.ndarray, np.ndarray]:
    """GLSL `ld_ltc_basis`: two unit vectors completing unit `w` to an orthonormal frame (Duff et al. 2017)."""
    w = np.asarray(w, dtype=np.float64)
    s = np.where(w[..., 2] >= 0.0, 1.0, -1.0)
    a = -1.0 / (s + w[..., 2])
    b = w[..., 0] * w[..., 1] * a
    u1 = np.stack([1.0 + s * w[..., 0] ** 2 * a, s * b, -s * w[..., 0]], -1)
    u2 = np.stack([b, s + w[..., 1] ** 2 * a, -w[..., 1]], -1)
    return u1, u2


def ltc_frame(n, v) -> np.ndarray:
    """GLSL `ld_ltc_frame`: (..., 3, 3) rows t1, t2, n - the LTC's local frame (n = z, v in the xz plane); with v along
    n any frame around n."""
    n = np.asarray(n, dtype=np.float64)
    v = np.asarray(v, dtype=np.float64)
    t1 = v - n * np.sum(n * v, -1, keepdims=True)
    length = np.sum(t1 * t1, -1, keepdims=True)
    t1 = np.where(length > 1e-12, t1 / np.sqrt(np.maximum(length, 1e-300)), ltc_basis(n)[0])
    return np.stack([t1, np.cross(n, t1), n], -2)


def _m_apply(m, x, transpose: bool = False) -> np.ndarray:
    a, b, d, e = (m[..., i] for i in range(4))
    if transpose:
        return np.stack([a * x[..., 0] + d * x[..., 2], x[..., 1], b * x[..., 0] + e * x[..., 2]], -1)
    return np.stack([a * x[..., 0] + b * x[..., 2], x[..., 1], d * x[..., 0] + e * x[..., 2]], -1)


def ltc_disc_form(m, l, tau, newton: int | None = None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """GLSL `ld_ltc_disc_form` (AD-049 §3): the cone of directions toward the disc of half angle sigma around unit `l`
    (the LTC frame), mapped by the LTC's M^-1 - an elliptical cone. Returns (F / sin² sigma, F, the cone axis's z): F
    its form factor ((1 / pi) x the cosine-weighted solid angle, unclipped), the axis the clipped-sphere table's
    elevation. `tau` = tan² sigma. The cone is omega^T Q omega <= 0 with Q = M^T (I - l l^T / cos² sigma) M; in the frame
    (u1, u2, w), w = M^T l / |M^T l| (Q is positive definite on w's plane), its negative eigenvalue -mu solves the
    secular equation mu (1 + g^T (G + mu)^-1 G^-1 g) = det(M)² tau / det G - a cubic, started at its closed-form largest
    root (in mu or in y = t / mu, whichever is the better conditioned) and `newton` (default `LTC_NEWTON`) Newton steps,
    never below two lower bounds; then F = mu / sqrt((lambda1 +
    mu)(lambda2 + mu)) with the positive eigenvalues' product from det S (1 + |S^-1 g|²), S = G + mu."""
    from .lookdev_shaders import LTC_NEWTON

    newton = LTC_NEWTON if newton is None else int(newton)
    m = np.asarray(m, dtype=np.float64)
    l = np.asarray(l, dtype=np.float64)
    tau = np.asarray(tau, dtype=np.float64)
    det = m[..., 0] * m[..., 3] - m[..., 1] * m[..., 2]
    w = _m_apply(m, l, transpose=True)
    w = w / np.linalg.norm(w, axis=-1, keepdims=True)
    u1, u2 = ltc_basis(w)
    m1, m2, mw = _m_apply(m, u1), _m_apply(m, u2), _m_apply(m, w)
    g11, g12, g22 = np.sum(m1 * m1, -1), np.sum(m1 * m2, -1), np.sum(m2 * m2, -1)
    g1, g2 = np.sum(m1 * mw, -1), np.sum(m2 * mw, -1)
    det_g = g11 * g22 - g12 * g12
    trace_g = g11 + g22
    a1, a2 = g22 * g1 - g12 * g2, g11 * g2 - g12 * g1  # adj(G) g
    z1, z2 = a1 / det_g, a2 / det_g  # G^-1 g
    c = det * det / det_g
    t = c * tau
    sc = g1 * z1 + g2 * z2
    lower = np.maximum(t / (1.0 + z1 * z1 + z2 * z2), t - sc)
    # the cubic mu³ + c2 mu² + c1 mu + c0 (h(mu) x det(G + mu)): its largest root in closed form (three real roots)
    c2 = trace_g - t + sc
    c1 = det_g - t * trace_g + (a1 * a1 + a2 * a2) / det_g
    c0 = -t * det_g
    p = np.minimum(c1 - c2 * c2 / 3.0, -1e-30)
    q = 2.0 * c2 * c2 * c2 / 27.0 - c2 * c1 / 3.0 + c0
    r = np.sqrt(-p / 3.0)
    root = 2.0 * r * np.cos(np.arccos(np.clip(-q / (2.0 * r * r * r), -1.0, 1.0)) / 3.0) - c2 / 3.0
    # the same cubic in y = t / mu (bounded coefficients, y in (0, 1 + |z|²]): where mu lies close to another root on
    # the roots' scale (grazing, glossy) the form above cancels and y is the dominant root instead (AD-049 §3.3)
    ya = -c1 / det_g
    yb = -c2 * t / det_g
    yc = -t * t / det_g
    yp = np.minimum(yb - ya * ya / 3.0, -1e-30)
    yq = 2.0 * ya * ya * ya / 27.0 - ya * yb / 3.0 + yc
    yr = np.sqrt(-yp / 3.0)
    y = 2.0 * yr * np.cos(np.arccos(np.clip(-yq / (2.0 * yr * yr * yr), -1.0, 1.0)) / 3.0) - ya / 3.0
    reciprocal = (y > 0.0) & (yr * np.abs(root) < r * y)  # the smaller relative error: scale / root
    mu = np.maximum(lower, np.where(reciprocal, t / np.where(y > 0.0, y, 1.0), root))

    def solve(mu):
        det_s = det_g + mu * trace_g + mu * mu
        y = (((g22 + mu) * z1 - g12 * z2) / det_s, ((g11 + mu) * z2 - g12 * z1) / det_s)  # S^-1 G^-1 g
        yg = (((g22 + mu) * g1 - g12 * g2) / det_s, ((g11 + mu) * g2 - g12 * g1) / det_s)  # S^-1 g
        return det_s, y, yg

    for _ in range(newton):
        _det_s, y, yg = solve(mu)
        psi = g1 * y[0] + g2 * y[1]
        h = mu * (1.0 + psi) - t
        dh = 1.0 + psi - mu * (yg[0] * y[0] + yg[1] * y[1])
        mu = np.maximum(lower, mu - h / dh)
    det_s, y, yg = solve(mu)
    mu_tau = c / (1.0 + g1 * y[0] + g2 * y[1])  # mu / tau at the root, finite at tau = 0
    form_sin2 = mu_tau * (1.0 + tau) / np.sqrt(det_s * (1.0 + yg[0] * yg[0] + yg[1] * yg[1]))
    axis = w - yg[0][..., None] * u1 - yg[1][..., None] * u2
    axis_z = axis[..., 2] / np.linalg.norm(axis, axis=-1)
    return form_sin2, form_sin2 * tau / (1.0 + tau), axis_z


def ld_ltc_direct(n, v, l, roughness, size, f0) -> np.ndarray:
    """GLSL `ld_ltc_direct` (AD-049 E1): one light's highlight per unit of its colour - the GGX over the light's disc of
    angular radius sigma (sin sigma = size x `AREA_SIN_MAX`, the S8 / Stage-3 mapping, radiance colour / (pi sin²
    sigma)) as an LTC integral: A x Schlick(f0, v.h at the disc's centre) x clipped sphere(axis, F) x F / sin² sigma /
    pi. The Fresnel is the point light's at the disc's centre, not the table's lobe average f0 A + (1 - f0) B (AD-049
    §3.4: the average put up to 2 x the light on a grazing silhouette). Below `LTC_FADE_SIZE` it fades from the widened
    point lobe (`ld_lobe`; size 0 = `direct_specular`, the point light): the LTC's own fit error at a point light (up to
    31 % of the peak on a grazing pixel at roughness 0.6) would otherwise jump in at the first step above 0 (§3.5). A disc
    wholly below the horizon (n.l <= -sin sigma) gives 0, as the reference."""
    n, v, l = (np.asarray(x, dtype=np.float64) for x in (n, v, l))
    shape = np.broadcast_shapes(n.shape, v.shape, l.shape)
    n, v, l = (np.broadcast_to(x, shape) for x in (n, v, l))
    size = np.clip(np.asarray(size, dtype=np.float64), 0.0, 1.0)
    nv = np.maximum(np.sum(n * v, -1), 1e-4)
    m, amp = ltc_lookup(roughness, nv)
    frame = ltc_frame(n, v)
    l_loc = np.einsum("...ij,...j->...i", frame, l)
    s = size * AREA_SIN_MAX
    tau = s * s / (1.0 - s * s)
    form_sin2, form, axis_z = ltc_disc_form(m, l_loc, np.broadcast_to(tau, shape[:-1]))
    h = eo.normalize(v + l)
    fresnel = eo.schlick_scalar(f0, np.maximum(np.sum(v * h, -1), 0.0))
    value = amp[..., 0] * fresnel * ltc_sphere(axis_z, form) * form_sin2 / math.pi
    point = direct_specular(n, v, l, ld_lobe(roughness, size), f0)
    below = np.sum(n * l, -1) <= -s  # the whole disc below the horizon: nothing (and no work on the GPU)
    return np.where(below, 0.0, point + (value - point) * _smoothstep(0.0, LTC_FADE_SIZE, size))


def ld_ltc_dual(n, v, l, roughness, size, f0) -> np.ndarray:
    """GLSL `ld_ltc_dual`: `ld_ltc_direct` for the two lobes of S3 (roughness x 0.75 and x 1.3, mixed 0.85 / 0.15)."""
    roughness = np.asarray(roughness, dtype=np.float64)
    return (DUAL_LOBE_MIX * ld_ltc_direct(n, v, l, roughness * DUAL_LOBE_SCALES[0], size, f0)
            + (1.0 - DUAL_LOBE_MIX) * ld_ltc_direct(n, v, l, roughness * DUAL_LOBE_SCALES[1], size, f0))


def area_key(values: dict) -> tuple:
    """The key the LTC highlight integrates (AD-049 E2): (direction, colour, size) of the frame's whole key - the
    `u_ld_key_area_*` entries, which a Stage-3 sample does not change (falls back to the light arrays' element 0)."""
    if "u_ld_key_area_dir" in values:
        return values["u_ld_key_area_dir"], values["u_ld_key_area_color"], values["u_ld_key_area_size"]
    return values["u_ld_light_dir"][0], values["u_ld_light_color"][0], values["u_ld_light_size"][0]


def ld_specular_ltc(n, v, roughness, f0, values: dict, dual: bool = False) -> np.ndarray:
    """GLSL `ld_specular_area` (the `AREA_SPEC` variant) as the body adds it: its rgb (fill and rim) plus the key's
    colour x its w - the three lights' highlights as `ld_ltc_direct` (`dual`: `ld_ltc_dual`), the key's from
    `area_key`."""
    direct = ld_ltc_dual if dual else ld_ltc_direct
    lights = [area_key(values)] + list(zip(values["u_ld_light_dir"][1:], values["u_ld_light_color"][1:],
                                           values["u_ld_light_size"][1:]))
    out = 0.0
    for d, c, s in lights:
        out = out + np.asarray(c) * direct(n, v, d, roughness, s, f0)[..., None]
    return out


def disc_specular_reference(n, v, l, roughness, size, f0, count: int = 4096, dual: bool = False) -> np.ndarray:
    """The brute-force disc integral `ld_ltc_direct` approximates: `count` point highlights (`direct_specular`, or the
    dual lobe's) over the light's disc (`key_cap_directions`, the Vogel set uniform in solid angle), times
    `key_sample_scale` - the mean of Stage 3's samples with infinitely many."""
    n, v = np.asarray(n, dtype=np.float64), np.asarray(v, dtype=np.float64)
    dirs = key_cap_directions(l, size, count)
    total = 0.0
    for d in dirs:
        if dual:
            total = total + (DUAL_LOBE_MIX * direct_specular(n, v, d, np.asarray(roughness) * DUAL_LOBE_SCALES[0], f0)
                             + (1.0 - DUAL_LOBE_MIX)
                             * direct_specular(n, v, d, np.asarray(roughness) * DUAL_LOBE_SCALES[1], f0))
        else:
            total = total + direct_specular(n, v, d, roughness, f0)
    return total / count * key_sample_scale(size)


# -- S1: the key shadow map (AD-039 §4) --------------------------------------------------------------------------------

#: `PROVISIONAL` fixed setting (AD-039 §4, Q-P3-3; P3-0 run 2 on the reference PC): 1024² DEPTH_COMPONENT24, 3 x 3
#: bilinear-compare fetches. LD-3's knobs later.
SHADOW_SIZE = 1024
SHADOW_GRID = 3
#: The caster bounds grow by this (AD-039 §4 "Frustum"), so a pose inside the margin does not move the map.
SHADOW_MARGIN = 0.15
#: The key's size ("Weichheit", 0 .. 1) softens the edge through the map's effective resolution: the map renders into
#: SHADOW_SIZE / (1 + this x size) texels (at least SHADOW_MIN_RESOLUTION) and the 3 x 3 fetches stay one texel apart,
#: so the penumbra widens without gaps between the fetches (AD-039 §16.6; `PROVISIONAL`).
SHADOW_SOFTNESS = 5.0
SHADOW_MIN_RESOLUTION = 96
#: The normal offset of the lookup point, in texels of the effective map (world units = this x the texel's width).
SHADOW_NORMAL_OFFSET_TEXELS = 1.5
#: The depth pass's slope-scaled polygon offset (factor, units), as LD-0.
SHADOW_POLYGON_OFFSET = (2.0, 4.0)


def _box_corners(lo, hi) -> np.ndarray:
    lo, hi = np.asarray(lo, dtype=np.float64), np.asarray(hi, dtype=np.float64)
    return np.array([[(lo, hi)[i][0], (lo, hi)[j][1], (lo, hi)[k][2]] for i in (0, 1) for j in (0, 1) for k in (0, 1)])


def shadow_frustum(boxes, margin: float = SHADOW_MARGIN) -> tuple[tuple[float, float, float], float]:
    """(centre, radius) of the sphere the key's orthographic map covers: the union of the casters' world bounds, grown
    by `margin`. `boxes` = [(object min, object max, model 4x4 column-major or None)]; each box's 8 corners go through
    its model matrix. Recomputed only when the caster set or a layout changes (not per pose step), so a drag does not
    move the map."""
    corners = []
    for lo, hi, model in boxes:
        c = _box_corners(lo, hi)
        if model is not None and len(model) == 16:
            m = np.asarray(model, dtype=np.float64).reshape(4, 4).T  # column-major -> row-major
            c = c @ m[:3, :3].T + m[:3, 3]
        corners.append(c)
    if not corners:
        return (0.0, 0.0, 0.0), 1.0
    points = np.concatenate(corners)
    lo, hi = points.min(axis=0), points.max(axis=0)
    centre = (lo + hi) / 2.0
    radius = float(np.linalg.norm(hi - lo)) / 2.0 * (1.0 + margin)
    return tuple(float(v) for v in centre), max(radius, 1e-6)


def shadow_view_projection(key_dir, centre, radius: float) -> list[float]:
    """Column-major 4x4: the key's orthographic view-projection over the sphere (`centre`, `radius`): looking along
    -`key_dir` from `centre + radius * key_dir`, the box ±radius wide and 2 radius deep (depth 0 at the sphere's
    light side). The light frame is `key_frame` (the key's own area frame)."""
    k = np.asarray(key_dir, dtype=np.float64)
    k = k / np.linalg.norm(k)
    up, right = key_frame(k)
    eye = np.asarray(centre, dtype=np.float64) + k * radius
    view = np.identity(4)
    view[0, :3], view[1, :3], view[2, :3] = right, up, k  # the camera looks along -k
    view[:3, 3] = -view[:3, :3] @ eye
    near, far = 0.0, 2.0 * radius
    proj = np.identity(4)
    proj[0, 0] = proj[1, 1] = 1.0 / radius
    proj[2, 2] = -2.0 / (far - near)
    proj[2, 3] = -(far + near) / (far - near)
    return [float(v) for v in (proj @ view).T.reshape(-1)]


def shadow_resolution(size: float, map_size: int = SHADOW_SIZE) -> int:
    """The map's effective resolution for the key's size ("Weichheit"): the full map for a hard key, fewer texels (a
    wider bilinear-compare ramp) for a soft one."""
    return int(max(SHADOW_MIN_RESOLUTION, min(map_size, round(map_size / (1.0 + SHADOW_SOFTNESS * max(0.0, size))))))


def shadow_uniforms(view_projection, radius: float, key_size: float, map_size: int = SHADOW_SIZE) -> dict:
    """The `LD_SHADOW_SRC` uniforms (the sampler's unit is set by the pass)."""
    resolution = shadow_resolution(key_size, map_size)
    texel_world = 2.0 * radius / float(resolution)
    return {"u_ld_shadow_vp": tuple(float(v) for v in view_projection),
            "u_ld_shadow_radius": 1.0 / float(map_size),
            "u_ld_shadow_scale": resolution / float(map_size),
            "u_ld_shadow_offset": SHADOW_NORMAL_OFFSET_TEXELS * texel_world}


def shadow_coords(p, n, view_projection, offset: float, key_dir=None, lift: float = 0.0) -> np.ndarray:
    """GLSL `ld_shadow_coord` / `ld_shadow_coord_lifted` (..., 3): (u, v, depth) in [0, 1] of the world point offset
    along its normal projected off the key direction (`key_dir`; None = the plain normal), plus `lift` offsets along
    the normal itself."""
    n = np.asarray(n, dtype=np.float64)
    side = n
    if key_dir is not None:
        k = np.asarray(key_dir, dtype=np.float64)
        side = n - k * np.sum(n * k, axis=-1, keepdims=True)
    p = np.asarray(p, dtype=np.float64) + (side + n * lift) * offset
    m = np.asarray(view_projection, dtype=np.float64).reshape(4, 4).T
    clip = p @ m[:3, :3].T + m[:3, 3]
    return clip * 0.5 + 0.5  # orthographic: w = 1


def compare_bilinear(depth: np.ndarray, uv, ref) -> np.ndarray:
    """A `sampler2DShadow` fetch with GL_LINEAR, CLAMP_TO_BORDER (border depth 1.0) and LEQUAL: the four nearest
    texels compared (ref <= stored) and blended bilinearly. `depth` (h, w) row 0 = v 0."""
    uv = np.asarray(uv, dtype=np.float64)
    h, w = depth.shape
    x = uv[..., 0] * w - 0.5
    y = uv[..., 1] * h - 0.5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - x0, y - y0
    ref = np.asarray(ref, dtype=np.float64)

    def lit(ix, iy):
        inside = (ix >= 0) & (ix < w) & (iy >= 0) & (iy < h)
        stored = np.where(inside, depth[np.clip(iy, 0, h - 1), np.clip(ix, 0, w - 1)], 1.0)
        return (ref <= stored).astype(np.float64)

    return ((lit(x0, y0) * (1 - fx) + lit(x0 + 1, y0) * fx) * (1 - fy)
            + (lit(x0, y0 + 1) * (1 - fx) + lit(x0 + 1, y0 + 1) * fx) * fy)


def pcf_visibility(depth: np.ndarray, sp, scale: float = 1.0, slope=(0.0, 0.0)) -> np.ndarray:
    """GLSL `ld_shadow_pcf` from the map point `sp` (..., 3): 3 x 3 bilinear-compare fetches one storage texel apart
    over the rendered part `scale` of the map `depth` (storage, row 0 = v 0), each compared at the receiver plane's depth
    (`slope` = d depth / d uv); averaged; a point outside the map's box is lit."""
    sp = np.asarray(sp, dtype=np.float64)
    slope = np.asarray(slope, dtype=np.float64)
    step_uv = 1.0 / depth.shape[1] / scale
    total = 0.0
    for y in (-1, 0, 1):
        for x in (-1, 0, 1):
            o = np.array([x, y], dtype=np.float64) * step_uv
            # a fixed-point depth texture clamps the reference to [0, 1] before the compare (GL 3.3 §3.8.16)
            ref = np.clip(sp[..., 2] - SHADOW_DEPTH_BIAS + np.sum(slope * o, axis=-1), 0.0, 1.0)
            total = total + compare_bilinear(depth, (sp[..., :2] + o) * scale, ref)
    inside = np.all((sp >= 0.0) & (sp <= 1.0), axis=-1)
    return np.where(inside, total / 9.0, 1.0)


def ld_key_shadowed(albedo, n, v, wrap, roughness, f0, values: dict, visibility, wrap_visibility=None,
                    dual: bool = False, area: bool = False, ltc: bool = False) -> np.ndarray:
    """The skin's light with the `SHADOW` block (AD-039 §4 / §16.7): albedo x `ld_diffuse` + `ld_specular`, minus the
    key's own term in shadow - its Lambert part and highlight times (1 - visibility), the wrap's excess past Lambert
    times (1 - wrap_visibility), the map's answer at the point lifted out along the normal (`shadow_coords(...,
    lift=SHADOW_WRAP_LIFT)`; None = `visibility`). `dual` (S3): the highlights as two lobes (`DUAL_LOBE`). `area` (S8):
    the diffuse term as finite emitters (`AREA_DIFFUSE`); the key's band past its terminator joins the wrap's excess
    under `wrap_visibility` (AD-039 §23, rule „lifted“). `ltc` (AD-049, `AREA_SPEC`): the highlights as LTC integrals
    over the lights' discs (`ld_specular_ltc`); the key's whole highlight (`area_key`, a Stage-3 sample's frame key)
    times (1 - visibility)."""
    albedo = np.asarray(albedo, dtype=np.float64)
    n = np.asarray(n, dtype=np.float64)
    vis = np.asarray(visibility, dtype=np.float64)[..., None]
    vis_wrap = vis if wrap_visibility is None else np.asarray(wrap_visibility, dtype=np.float64)[..., None]
    if ltc:
        specular = ld_specular_ltc(n, v, roughness, f0, values, dual)
    else:
        specular = (ld_specular_dual if dual else ld_specular)(n, v, roughness, f0, values)
    colour = albedo * (ld_diffuse_area if area else ld_diffuse)(n, wrap, values) + specular
    d, c, s = values["u_ld_light_dir"][0], values["u_ld_light_color"][0], values["u_ld_light_size"][0]
    ndl = np.sum(n * np.asarray(d), -1)
    lambert = np.maximum(ndl, 0.0)[..., None]
    key_wrap = ld_area_wrap(ndl, wrap, s) if area else ld_wrap(ndl, wrap)
    key = np.asarray(c) * (albedo * ((1.0 - vis) * lambert + (1.0 - vis_wrap) * (key_wrap - lambert)))
    if ltc:
        kd, kc, ks = area_key(values)
        key_specular = (ld_ltc_dual if dual else ld_ltc_direct)(n, v, kd, roughness, ks, f0)
        return colour - key - np.asarray(kc) * ((1.0 - vis) * key_specular[..., None])
    key_specular = (ld_direct_dual(n, v, d, roughness, s, f0) if dual
                    else direct_specular(n, v, d, ld_lobe(roughness, s), f0))
    return colour - key - np.asarray(c) * ((1.0 - vis) * key_specular[..., None])


# -- S4: the key's light through thin parts (AD-039 §7) ---------------------------------------------------------------

def soft_shadow_lift(size: float, radius: float, offset: float) -> float:
    """The lifted lookup's lift in normal offsets with „Weicher Schatten“ (S9, AD-039 §24, `ld_key_shadow_soft`):
    `SHADOW_WRAP_LIFT` plus `SOFT_SHADOW_BAND_LIFT` x R x s³ world units (R the map's radius, s = size x
    `AREA_SIN_MAX`), over the normal offset `offset` (world units)."""
    s = float(size) * AREA_SIN_MAX
    return SHADOW_WRAP_LIFT + SOFT_SHADOW_BAND_LIFT * float(radius) * s * s * s / max(float(offset), 1e-9)


def _soft_far(o_len, texel):
    t = np.clip((o_len / texel - SOFT_SHADOW_NEAR) / (1.5 * SOFT_SHADOW_NEAR), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)  # GLSL smoothstep(NEAR, 2.5 NEAR, |o| in texels)


def soft_shadow_visibility(depth: np.ndarray, sp, spl, size, slope=(0.0, 0.0), slope_l=(0.0, 0.0),
                           scale: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    """GLSL `ld_soft_visibility` (S9 „Weicher Schatten“, AD-039 §24): (vis, vis_wrap) at the map points `sp` and `spl`
    (..., 3) with their receiver-plane slopes, for the key's `size`, over the map `depth` (storage, row 0 = v 0; its
    rendered part `scale`). A blocker search of `SOFT_SHADOW_SEARCH_TAPS` raw fetches (`bilinear_depth`) - within
    `SOFT_SHADOW_NEAR` texels against the receiver plane, farther out a blocker max(`SOFT_SHADOW_CONE`, cot sigma) x |o|
    above the receiver (the light's cone); none = lit - then a PCF of `SOFT_SHADOW_PCF_TAPS` compare fetches (`compare_bilinear`) of radius (z - mean
    blocker depth) x tan sigma at both points, farther out compared against `SOFT_SHADOW_LEVEL` x that depth above the
    receiver, faded in over the first `SOFT_SHADOW_FADE` blockers (a blocker in the near zone counts in full at once).
    Outside the map's box the PCF is lit."""
    sp = np.asarray(sp, dtype=np.float64)
    spl = np.asarray(spl, dtype=np.float64)
    slope = np.broadcast_to(np.asarray(slope, dtype=np.float64), sp[..., :2].shape)
    slope_l = np.broadcast_to(np.asarray(slope_l, dtype=np.float64), spl[..., :2].shape)
    radius_uv = 1.0 / depth.shape[1]  # u_ld_shadow_radius: one texel of the storage
    texel = radius_uv / scale
    s = np.asarray(size, dtype=np.float64) * AREA_SIN_MAX
    tan_sigma = s / np.sqrt(np.maximum(1.0 - s * s, 1e-6))
    rs = np.clip(SOFT_SHADOW_SEARCH * tan_sigma, SOFT_SHADOW_SEARCH_MIN * texel, SOFT_SHADOW_MAX * radius_uv)
    rs = np.broadcast_to(rs, sp.shape[:-1])
    cone = np.maximum(SOFT_SHADOW_CONE, 1.0 / np.maximum(tan_sigma, 1e-3))
    acc_d = np.zeros(sp.shape[:-1])
    acc_n = np.zeros(sp.shape[:-1])
    acc_near = np.zeros(sp.shape[:-1])
    for tx, ty in SOFT_SHADOW_SEARCH_TAPS:
        o = np.stack([tx * rs, ty * rs], -1)
        o_len = np.hypot(o[..., 0], o[..., 1])
        d = bilinear_depth(depth, (sp[..., :2] + o) * scale)
        far = _soft_far(o_len, texel)
        ref = sp[..., 2] - 2.0 * SHADOW_DEPTH_BIAS + (1.0 - far) * np.sum(slope * o, -1) - far * o_len * cone
        b = (d <= ref).astype(np.float64)
        acc_d = acc_d + d * b
        acc_n = acc_n + b
        acc_near = acc_near + b * (1.0 - far)
    found = acc_n > 0.5
    zb = np.where(found, acc_d / np.maximum(acc_n, 1.0), sp[..., 2])
    blocker = np.maximum(sp[..., 2] - zb, 0.0)
    r = np.clip(blocker * tan_sigma, SOFT_SHADOW_PCF_MIN * texel, SOFT_SHADOW_MAX * radius_uv)
    level = SOFT_SHADOW_LEVEL * blocker

    def pcf(point, slp):
        total = np.zeros(point.shape[:-1])
        for tx, ty in SOFT_SHADOW_PCF_TAPS:
            o = np.stack([tx * r, ty * r], -1)
            far = _soft_far(np.hypot(o[..., 0], o[..., 1]), texel)
            ref = point[..., 2] - SHADOW_DEPTH_BIAS + (1.0 - far) * np.sum(slp * o, -1) - far * level
            # a fixed-point depth texture clamps the reference to [0, 1] before the compare (GL 3.3 §3.8.16)
            total = total + compare_bilinear(depth, (point[..., :2] + o) * scale, np.clip(ref, 0.0, 1.0))
        inside = np.all((point >= 0.0) & (point <= 1.0), axis=-1)
        return np.where(inside, total / len(SOFT_SHADOW_PCF_TAPS), 1.0)

    w = np.minimum(acc_n / SOFT_SHADOW_FADE + acc_near, 1.0)
    vis = np.where(found, 1.0 - w * (1.0 - pcf(sp, slope)), 1.0)
    vis_wrap = np.where(found, 1.0 - w * (1.0 - pcf(spl, slope_l)), 1.0)
    return vis, vis_wrap


def bilinear_depth(depth: np.ndarray, uv) -> np.ndarray:
    """A raw `sampler2D` fetch of the depth map with GL_LINEAR and CLAMP_TO_EDGE (the S4 sampler object): the four
    nearest texels blended bilinearly. `depth` (h, w) row 0 = v 0."""
    uv = np.asarray(uv, dtype=np.float64)
    h, w = depth.shape
    x = uv[..., 0] * w - 0.5
    y = uv[..., 1] * h - 0.5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - x0, y - y0

    def at(ix, iy):
        return depth[np.clip(iy, 0, h - 1), np.clip(ix, 0, w - 1)]

    return ((at(x0, y0) * (1 - fx) + at(x0 + 1, y0) * fx) * (1 - fy)
            + (at(x0, y0 + 1) * (1 - fx) + at(x0 + 1, y0 + 1) * fx) * fy)


def farthest_depth(depth: np.ndarray, uv) -> np.ndarray:
    """The largest stored depth of the 4 texels a bilinear fetch at `uv` reads (CLAMP_TO_EDGE), as the shader's
    `texelFetch`es (AD-039 §19.7)."""
    uv = np.asarray(uv, dtype=np.float64)
    h, w = depth.shape
    x0 = np.floor(uv[..., 0] * w - 0.5).astype(int)
    y0 = np.floor(uv[..., 1] * h - 0.5).astype(int)
    out = None
    for dx in (0, 1):
        for dy in (0, 1):
            d = depth[np.clip(y0 + dy, 0, h - 1), np.clip(x0 + dx, 0, w - 1)]
            out = d if out is None else np.maximum(out, d)
    return out


def _smoothstep(edge0: float, edge1: float, x) -> np.ndarray:
    x = np.clip((np.asarray(x, dtype=np.float64) - edge0) / (edge1 - edge0), 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def key_transmission(depth: np.ndarray, sp, depth_range: float, scale: float = 1.0,
                     thickness_scale: float = THICKNESS_SCALE, face_l=-1.0) -> np.ndarray:
    """GLSL `ld_key_transmission` from the map point `sp` (..., 3): the thickness `max(z - stored, 0) x depth_range`
    (world units, the stored depth read raw over the rendered part `scale` of the map), `exp(-thickness / scale)` times
    the tissue factor `max(smoothstep(0, THICKNESS_EDGE, least), smoothstep(-THICKNESS_FACE, 0, face_l))` - `least`
    past the farthest of the 4 texels (no tissue in front at any of them: an opening, AD-039 §19.6 / §19.7), `face_l`
    the facet's geometric normal . l (a facet turned toward the key is rightly its own nearest surface, §19.8; the
    default -1: facing away); 0 outside the map's box."""
    sp = np.asarray(sp, dtype=np.float64)
    stored = bilinear_depth(depth, sp[..., :2] * scale)
    thickness = np.maximum(sp[..., 2] - stored, 0.0) * depth_range
    least = np.maximum(sp[..., 2] - farthest_depth(depth, sp[..., :2] * scale), 0.0) * depth_range
    inside = np.all((sp >= 0.0) & (sp <= 1.0), axis=-1)
    tissue = np.maximum(_smoothstep(0.0, THICKNESS_EDGE, least), _smoothstep(-THICKNESS_FACE, 0.0, face_l))
    return np.where(inside, np.exp(-thickness / thickness_scale) * tissue, 0.0)


def ld_backscatter(albedo, n, v, values: dict, backscatter: float, backscatter_color, transmission=None) -> np.ndarray:
    """The skin's backscatter term (linear rgb): M1's view-rim proxy `(1 - n.v)^3 x max(-n.l_key, 0)`, or with the
    `THICKNESS` block (`transmission` given) `transmission x max(-n.l_key, 0)`; times the backscatter, its colour
    (sRGB, decoded), the albedo (linear) and the key's colour."""
    n = np.asarray(n, dtype=np.float64)
    d, c = np.asarray(values["u_ld_light_dir"][0]), np.asarray(values["u_ld_light_color"][0])
    behind = np.maximum(-np.sum(n * d, -1), 0.0)
    if transmission is None:
        nv = np.maximum(np.sum(n * np.asarray(v, dtype=np.float64), -1), 1e-4)
        back = (1.0 - nv) ** 3 * behind
    else:
        back = np.asarray(transmission, dtype=np.float64) * behind
    return backscatter * back[..., None] * srgb_decode(backscatter_color) * np.asarray(albedo) * c


# -- S7: the material's maps (AD-039 §10) ------------------------------------------------------------------------------

def normal_map_tangent(texel, strength: float = 1.0, green_down: bool = False) -> np.ndarray:
    """A normal map's texel (..., 3) in [0, 1] -> the tangent-space normal, unnormalised: 128 / 255 is zero (a flat
    map's (128, 128, 255) does not tilt), the tilt times `strength`, green flipped for a DirectX map (`green_down`)."""
    t = np.asarray(texel, dtype=np.float64) / NORMAL_MAP_ZERO - 1.0
    green = -1.0 if green_down else 1.0
    return np.stack([t[..., 0] * strength, t[..., 1] * strength * green, np.maximum(t[..., 2], 0.0)], axis=-1)


def cotangent_frame(n, dp1, dp2, duv1, duv2) -> np.ndarray:
    """The frame (..., 3, 3) whose columns are tangent, bitangent and `n`, from the screen derivatives of position
    (`dp1`, `dp2`) and UV (`duv1`, `duv2`): tangent and bitangent scaled together by the larger one's length; a
    degenerate UV gives zero columns."""
    n, dp1, dp2 = (np.asarray(x, dtype=np.float64) for x in (n, dp1, dp2))
    duv1, duv2 = np.asarray(duv1, dtype=np.float64), np.asarray(duv2, dtype=np.float64)
    dp2perp = np.cross(dp2, n)
    dp1perp = np.cross(n, dp1)
    t = dp2perp * duv1[..., :1] + dp1perp * duv2[..., :1]
    b = dp2perp * duv1[..., 1:2] + dp1perp * duv2[..., 1:2]
    m = np.maximum(np.sum(t * t, axis=-1), np.sum(b * b, axis=-1))[..., None]
    scale = np.where(m > 1e-30, 1.0 / np.sqrt(np.maximum(m, 1e-300)), 0.0)
    return np.stack([t * scale, b * scale, n], axis=-1)


def ld_normal_mapped(n, dp1, dp2, duv1, duv2, texel, strength: float = 1.0, green_down: bool = False) -> np.ndarray:
    """The shading normal: `n` tilted by the map's texel in the cotangent frame (the `NORMAL_MAP` block)."""
    frame = cotangent_frame(n, dp1, dp2, duv1, duv2)
    m = np.einsum("...ij,...j->...i", frame, normal_map_tangent(texel, strength, green_down))
    length = np.linalg.norm(m, axis=-1, keepdims=True)
    return np.where(length * length > 1e-12, m / np.maximum(length, 1e-300), np.asarray(n, dtype=np.float64))


def map_roughness(roughness: float, grey) -> np.ndarray:
    """The `ROUGHNESS_MAP` block: the perceptual roughness times the map's grey value (alpha = its square)."""
    return float(roughness) * np.asarray(grey, dtype=np.float64)


# -- S6: region materials (AD-039 §9) ---------------------------------------------------------------------------------

def face_material_slots(region_faces, faces=None) -> dict:
    """`{FaceId: slot}` of a LookDraw's regions (`region_faces[i]` = the faces of slot i + 1; slot 0 = the object's
    material, not listed): on overlapping regions the later one wins (AD-039 §9). `faces` limits it to the faces a
    RenderMesh draws (None = every face named)."""
    out = {}
    for slot, members in enumerate(region_faces, start=1):
        for face in members:
            if faces is None or face in faces:
                out[face] = slot
    return out


def region_slot(texel, count: int) -> np.ndarray:
    """The shader's slot pick (`REGIONS` block): the triangle's stored slot rounded and clamped to [0, count] - a slot
    without a material (a free triangle slot, a stale value) draws the object's material (slot 0) instead of a
    neighbour's."""
    slot = np.floor(np.asarray(texel, dtype=np.float64) + 0.5).astype(np.int64)
    return np.where((slot < 0) | (slot > count), 0, slot)


# -- S5: the environment cube (AD-039 §8) ------------------------------------------------------------------------------

def cube_face_direction(face: int, s, t) -> np.ndarray:
    """GLSL `ld_cube_direction`: the GL cube-map direction (unnormalised, (..., 3)) of `face` (+X, -X, +Y, -Y, +Z, -Z)
    at (s, t) in [-1, 1]."""
    s, t = np.broadcast_arrays(np.asarray(s, dtype=np.float64), np.asarray(t, dtype=np.float64))
    one = np.ones_like(s)
    return np.stack(((one, -t, -s), (-one, -t, s), (s, one, t), (s, -one, -t), (s, -t, one), (-s, -t, -one))[face],
                    axis=-1)


def cube_texel_directions(face: int, side: int, corner_fix: bool = True) -> np.ndarray:
    """(side, side, 3) unit directions of a face's texel centres as the prefilter takes them (row = t, as
    `glGetTexImage` returns it); `corner_fix`: a corner texel takes the cube corner's direction (AD-039 C7)."""
    c = (np.arange(side) + 0.5) / side * 2.0 - 1.0
    s, t = np.meshgrid(c, c)
    if corner_fix:
        corner = np.zeros((side, side), dtype=bool)
        for i in (0, side - 1):
            for j in (0, side - 1):
                corner[i, j] = True
        s, t = np.where(corner, np.sign(s), s), np.where(corner, np.sign(t), t)
    return eo.normalize(cube_face_direction(face, s, t))


def radical_inverse(i) -> np.ndarray:
    """GLSL `ld_radical_inverse`: the van der Corput sequence (base 2) of the 32-bit integers `i`."""
    bits = np.asarray(i, dtype=np.uint64) & 0xFFFFFFFF
    bits = ((bits << 16) | (bits >> 16)) & 0xFFFFFFFF
    bits = ((bits & 0x55555555) << 1) | ((bits & 0xAAAAAAAA) >> 1)
    bits = ((bits & 0x33333333) << 2) | ((bits & 0xCCCCCCCC) >> 2)
    bits = ((bits & 0x0F0F0F0F) << 4) | ((bits & 0xF0F0F0F0) >> 4)
    bits = ((bits & 0x00FF00FF) << 8) | ((bits & 0xFF00FF00) >> 8)
    return bits.astype(np.float64) * 2.3283064365386963e-10


#: AD-049 E5: the prefilter's sample footprint factor (`cube_sample_roughness`), chosen against a 4096-sample reference
#: (`experiments/lookdev_area_spec/prefilter.py`).
CUBE_FILTER_K = 1.25


def cube_level_roughness(level: int) -> float:
    """The perceptual roughness the cube's `level` is prefiltered at: level / (levels - 1)."""
    return float(level) / float(CUBE_LEVELS - 1)


def cube_lod(roughness) -> np.ndarray:
    """GLSL `ld_env_cube`'s level: the roughness clamped to [0, 1] times (levels - 1)."""
    return np.clip(np.asarray(roughness, dtype=np.float64), 0.0, 1.0) * float(CUBE_LEVELS - 1)


def cube_sample_roughness(cos_h, alpha: float, samples: int, k: float | None = None) -> np.ndarray:
    """AD-049 E5 (filtered importance sampling): the roughness whose `ld_studio` lobe is as wide as one prefilter
    sample's share of the sphere - Omega_s = 1 / (N pdf) = 4 / (N D(n.h)) (N = V: pdf_l = D / 4), sigma = k x
    sqrt(Omega_s / 2 pi) (a Gaussian of the same solid angle), r = (sigma / TD_SIGMA_SCALE)^(1 / (2 TD_SIGMA_POWER)) -
    the inverse of `ld_studio`'s lobe. GLSL `ld_cube_sample_roughness`."""
    k = CUBE_FILTER_K if k is None else float(k)
    a2 = alpha * alpha
    c2 = np.asarray(cos_h, dtype=np.float64) ** 2
    d = a2 / (math.pi * (c2 * (a2 - 1.0) + 1.0) ** 2)
    sigma = k * np.sqrt(4.0 / (samples * d) / (2.0 * math.pi))
    return np.minimum((sigma / eo.TD_SIGMA_SCALE) ** (1.0 / (2.0 * eo.TD_SIGMA_POWER)), 1.0)


def prefilter_ggx(n, roughness: float, studio: Studio, samples: int = CUBE_SAMPLES, filtered: bool = True,
                  k: float | None = None) -> np.ndarray:
    """The prefilter's texel (GLSL `CUBE_PREFILTER_SRC`), linear rgb (..., 3) at unit directions `n` (studio frame):
    with `samples` <= 1 the sharp studio `ld_studio(n, 0)`; else the N.L-weighted mean over `samples` GGX importance
    samples (Hammersley) of alpha = max(roughness², 1e-3), N = V = R, each reading `ld_studio(l, r_s)` with the sample's
    own footprint `cube_sample_roughness` (AD-049 E5; `filtered` False: the sharp studio, the old prefilter whose
    softboxes showed as several copies)."""
    n = eo.normalize(np.asarray(n, dtype=np.float64))
    if samples <= 1:
        return ld_studio(n, 0.0, studio)
    up = np.where((np.abs(n[..., 1]) < 0.999)[..., None], np.array([0.0, 1.0, 0.0]), np.array([1.0, 0.0, 0.0]))
    tx = eo.normalize(np.cross(up, n))
    ty = np.cross(n, tx)
    a = max(roughness * roughness, 1e-3)
    total = np.zeros(n.shape, dtype=np.float64)
    weight = np.zeros(n.shape[:-1], dtype=np.float64)
    for i in range(samples):
        phi = 2.0 * math.pi * (i / samples)
        y = float(radical_inverse(i))
        cos_t = math.sqrt((1.0 - y) / (1.0 + (a * a - 1.0) * y))
        sin_t = math.sqrt(max(0.0, 1.0 - cos_t * cos_t))
        h = tx * (math.cos(phi) * sin_t) + ty * (math.sin(phi) * sin_t) + n * cos_t
        l = 2.0 * np.sum(n * h, axis=-1, keepdims=True) * h - n
        ndl = np.sum(n * l, axis=-1)
        lit = ndl > 0.0
        r_s = float(cube_sample_roughness(cos_t, a, samples, k)) if filtered else 0.0  # the same for every texel
        total = total + np.where(lit[..., None], ld_studio(l, r_s, studio) * ndl[..., None], 0.0)
        weight = weight + np.where(lit, ndl, 0.0)
    return total / np.maximum(weight, 1e-6)[..., None]


# -- S2: the eye in the key's shadow (AD-039 §5) -----------------------------------------------------------------------

def eye_key_dimmed(values: dict, visibility: float) -> dict:
    """The eye's `LD_SHADOW` blocks as a frame dict: the eye's LOOKDEV variant with the key's visibility `visibility`
    draws as the same variant without the blocks under a key of `visibility` x its colour - every key term (`lit`,
    `iris_lit` with its key table, the GGX highlight, the key's reflection on cornea and film, point and soft) scales
    with the key's colour, and nothing else does (ambient = SH9, fill, rim and the studio's reflection stay)."""
    out = dict(values)
    vis = float(visibility)
    out["u_key_color"] = tuple(vis * c for c in values["u_key_color"])
    colours = values["u_ld_light_color"]
    out["u_ld_light_color"] = [tuple(vis * c for c in colours[0])] + list(colours[1:])
    return out


def eye_sclera_shadowed(albedo, n, v, roughness, f0, values: dict, visibility, area: bool = False) -> np.ndarray:
    """The plain sclera's light in the eye's LOOKDEV variant with `LD_SHADOW` (no look: `lit` + the GGX highlight,
    AD-038 B1 / B6, Lambert: wrap 0, I-6): the key's diffuse and highlight times the key's visibility. AD-039 §26:
    `area` (S8 on the eye) - the diffuse term is `ld_diffuse_area` at wrap 0, the key's whole term (its band
    included) under the visibility."""
    albedo = srgb_decode(albedo)
    n = np.asarray(n, dtype=np.float64)
    vis = np.asarray(visibility, dtype=np.float64)[..., None]
    d, c, s = values["u_ld_light_dir"][0], values["u_ld_light_color"][0], values["u_ld_light_size"][0]
    ndl = np.sum(n * np.asarray(d), -1)
    if area:
        diffuse = ld_diffuse_area(n, 0.0, values) - (1.0 - vis) * np.asarray(c) * ld_area_wrap(ndl, 0.0, s)
    else:
        lambert = np.maximum(ndl, 0.0)[..., None]
        diffuse = ld_diffuse(n, 0.0, values) - (1.0 - vis) * np.asarray(c) * lambert
    # the eye's lobe stays LD-2's alpha + size (AD-040 §15.15 changed the skin's only)
    key = np.asarray(c) * direct_specular(n, v, d, ld_lobe_alpha_size(roughness, s), f0)[..., None]
    return albedo * diffuse + ld_specular(n, v, roughness, f0, values, ld_lobe_alpha_size) - (1.0 - vis) * key


# -- the frame dict ----------------------------------------------------------------------------------------------------

def _vec(v) -> tuple[float, ...]:
    return tuple(float(c) for c in v)


def studio_uniforms(studio: Studio) -> dict:
    """The parametric studio's uniforms (studio frame), padded to `MAX_STUDIO` rectangles."""
    frames = studio.frames()
    pad = MAX_STUDIO - len(frames)
    return {
        "u_ld_studio_n": len(frames),
        "u_ld_studio_centre": [_vec(f[0]) for f in frames] + [(0.0, 0.0, 1.0)] * pad,
        "u_ld_studio_right": [_vec(f[1]) for f in frames] + [(1.0, 0.0, 0.0)] * pad,
        "u_ld_studio_up": [_vec(f[2]) for f in frames] + [(0.0, 1.0, 0.0)] * pad,
        "u_ld_studio_half": [_vec(f[3]) for f in frames] + [(0.1, 0.1)] * pad,
        "u_ld_studio_radiance": [_vec(f[4]) for f in frames] + [(0.0, 0.0, 0.0)] * pad,
        "u_ld_zenith": _vec(studio.zenith), "u_ld_horizon": _vec(studio.horizon), "u_ld_floor": _vec(studio.floor),
        "u_ld_horizon_width": float(studio.horizon_width), "u_ld_edge_sigma": float(studio.edge_sigma),
    }


def frame_uniforms(state: LookdevState, camera=None) -> dict:
    """Everything both LookDev passes read in one frame (resolved once per frame). The 7 Worklight names
    (`u_key_*`, `u_fill_*`, `u_ambient`) carry the LookDev key and fill with ambient 0 for the eye's LOOKDEV variant
    (D2, C5): its iris key table follows the LookDev key; diffuse wrap 0 (the eye's lit is Lambert + SH9). The key's
    entries are written by `key_sample_frame` (AD-040 §15.12.2 item 2), so a refinement sample and the frame cannot
    describe the key with diverging names."""
    frame = studio_frame(state, camera)
    dirs = light_directions(state, camera)
    lights = state.lights()
    colours = [light.colour() for light in lights]
    values = {
        "u_ld_light_dir": [_vec(d) for d in dirs],
        "u_ld_light_color": [_vec(c) for c in colours],
        "u_ld_light_size": [float(light.size) for light in lights],
        "u_ld_sh": [_vec(row) for row in project_cached(state.studio)],
        "u_ld_env_rot": _vec(frame.reshape(-1)),  # column-major of frame^T (world -> studio) = row-major of frame
        "u_ld_env_intensity": float(state.env_intensity),
        "u_ld_exposure": float(2.0 ** state.exposure),
        "u_ld_tone": TONE_CURVES[state.tone_curve],
        "u_key_wrap": 0.0,
        "u_fill_dir": _vec(dirs[1]), "u_fill_color": _vec(colours[1]), "u_fill_wrap": 0.0,
        "u_ambient": 0.0,
    }
    values.update(studio_uniforms(state.studio))
    # AD-049 E2: the key the skin's LTC highlight integrates - the frame's whole key; a Stage-3 sample keeps these
    values["u_ld_key_area_dir"] = _vec(dirs[0])
    values["u_ld_key_area_color"] = _vec(colours[0])
    values["u_ld_key_area_size"] = float(lights[0].size)
    return key_sample_frame(values, dirs[0], 1.0, float(lights[0].size))


# -- AD-040 §15.4 / §15.12 (LD-3b Stage 3): the whole jittered key ------------------------------------------------------

#: The seven entries that describe the key (AD-040 §15.12.2 item 2): the shared light arrays' element 0, the eye's
#: aliases and the key's area frame.
KEY_ENTRIES = ("u_ld_light_dir[0]", "u_ld_light_color[0]", "u_ld_light_size[0]", "u_key_dir", "u_key_color",
               "u_ld_key_up", "u_ld_key_right")


def key_sample_frame(frame: dict, direction, colour_scale: float, size: float, spec_dirs=None) -> dict:
    """AD-040 §15.12.2: a **new** frame dict whose key is the light along `direction` (world, toward the light) of
    `size`, its colour `colour_scale` x the frame's key colour - every key entry (`KEY_ENTRIES`) set from the same three
    values, every other entry as in `frame`. Never mutates `frame` or its lists: the light arrays are new lists (their
    fill and rim elements the frame's own tuples). `direction` is taken as given (a unit vector: `light_directions`,
    `key_cap_directions`), so `frame_uniforms` writes the values it wrote before this helper existed, bit for bit.
    AD-040 §15.14: `spec_dirs` (the sample's row of `key_spec_sets`) adds `u_ld_key_spec_dirs`, the directions the
    skin's `KEY_SPEC_SET` variant averages the key's highlight over."""
    d = np.asarray(direction, dtype=np.float64)
    up, right = key_frame(d)
    colour = _vec(float(colour_scale) * c for c in frame["u_ld_light_color"][0])
    out = dict(frame)
    out["u_ld_light_dir"] = [_vec(d)] + list(frame["u_ld_light_dir"][1:])
    out["u_ld_light_color"] = [colour] + list(frame["u_ld_light_color"][1:])
    out["u_ld_light_size"] = [float(size)] + list(frame["u_ld_light_size"][1:])
    out["u_key_dir"] = _vec(d)
    out["u_key_color"] = colour
    out["u_ld_key_up"] = _vec(up)
    out["u_ld_key_right"] = _vec(right)
    if spec_dirs is not None:
        out["u_ld_key_spec_dirs"] = [_vec(x) for x in np.asarray(spec_dirs, dtype=np.float64)]
    return out


def key_sample_scale(size: float) -> float:
    """AD-040 §15.4: the intensity factor 2 / (1 + cos sigma) of a point sample of the key's disc (sin sigma = size x
    `AREA_SIN_MAX`, the S8 mapping) - the disc's mean cosine is the centre's x (1 + cos sigma) / 2, so the samples' mean
    keeps the lit side's Lambert level (`area_math.area_samples`)."""
    from .lookdev_shaders import AREA_SIN_MAX

    s = min(max(float(size), 0.0), 1.0) * AREA_SIN_MAX
    return 2.0 / (1.0 + math.sqrt(1.0 - s * s))


def key_spec_sets(key_dir, size: float, count: int, per_sample: int | None = None) -> np.ndarray:
    """AD-040 §15.14: (count, per_sample, 3), per_sample by default `KEY_SPEC_DIRECTIONS` - for each of the `count`
    Stage-3 samples (`key_cap_directions(key_dir, size, count)`) the directions its key highlight is the mean of.
    Together they are exactly the Vogel set of count x per_sample directions (so the samples' mean highlight converges
    like that many whole samples), and each sample gets ones near its own direction (balanced, per_sample each: greedy
    by angle, then pairwise swaps), so a sample's highlight stays where its shadow map's light is - spread subsets
    decorrelate highlight and shadow (-4 ... -10 % energy at key size 1 in `experiments/lookdev_skin_specular`).
    Deterministic; computed once per key / size / count (the viewport caches it; about 80 ms for 128 samples)."""
    from .lookdev_shaders import KEY_SPEC_DIRECTIONS

    count = int(count)
    per_sample = KEY_SPEC_DIRECTIONS if per_sample is None else int(per_sample)
    centres = key_cap_directions(key_dir, size, count)
    fine = key_cap_directions(key_dir, size, count * per_sample)
    if per_sample <= 1:
        return centres[:, None, :].copy()
    cost = 1.0 - fine @ centres.T  # (count * per_sample, count): 1 - cos of the angle
    # greedy: the closest pairs first, per_sample per sample
    owner = np.full(len(fine), -1, dtype=np.int64)
    filled = np.zeros(count, dtype=np.int64)
    for flat in np.argsort(cost, axis=None, kind="stable"):
        i, k = divmod(int(flat), count)
        if owner[i] < 0 and filled[k] < per_sample:
            owner[i] = k
            filled[k] += 1
    # then pairwise swaps while one lowers the total cost (the greedy's last points land far away)
    near = np.argsort(cost, axis=1, kind="stable")[:, :6]
    for _ in range(50):
        improved = False
        for i in np.argsort(-cost[np.arange(len(fine)), owner], kind="stable"):
            a = owner[i]
            best, swap = 1e-12, None
            for b in near[i]:
                if b == a:
                    continue
                members = np.flatnonzero(owner == b)
                gain = cost[i, a] + cost[members, b] - cost[i, b] - cost[members, a]
                j = int(np.argmax(gain))
                if gain[j] > best:
                    best, swap = float(gain[j]), int(members[j])
            if swap is not None:
                owner[i], owner[swap] = owner[swap], a
                improved = True
        if not improved:
            break
    out = np.empty((count, per_sample, 3), dtype=np.float64)
    for k in range(count):
        out[k] = fine[np.flatnonzero(owner == k)]
    return out


def eye_env_directions(axis, index: int, count: int, views: int) -> np.ndarray:
    """AD-039 §29: (views, 3) world directions of Stage-3 sample `index` of `count` toward the environment - every
    `count`-th point of one golden-angle spiral of count x views points, uniform over the hemisphere around `axis`; so
    each sample spans all heights and the samples together are the whole spiral."""
    a = np.asarray(axis, dtype=np.float64)
    a = a / np.linalg.norm(a)
    up, right = key_frame(a)
    i = int(index) % int(count) + int(count) * np.arange(int(views))
    z = 1.0 - (i + 0.5) / float(count * views)
    phi = i * math.pi * (3.0 - math.sqrt(5.0))
    r = np.sqrt(1.0 - z * z)
    return (r * np.cos(phi))[:, None] * right + (r * np.sin(phi))[:, None] * up + z[:, None] * a


def key_cap_directions(key_dir, size: float, count: int) -> np.ndarray:
    """AD-040 §15.4: (count, 3) world directions on the key's disc (half angle asin(size x `AREA_SIN_MAX`)) - the Vogel
    spiral of the E-5 reference (`eye_optics.cap_directions`, the twin of `area_math.cap_directions`); size 0 = the key
    itself `count` times."""
    from .lookdev_shaders import AREA_SIN_MAX

    s = min(max(float(size), 0.0), 1.0) * AREA_SIN_MAX
    return eo.cap_directions(np.asarray(key_dir, dtype=np.float64), s, int(count))

