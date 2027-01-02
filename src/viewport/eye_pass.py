"""The eye pass (AD-033 §5): draws an eye entry's VertexList with the eye program instead of the Worklight's
`GLRenderStore.draw()` - a foreign pass on the store's buffers, like `GpuPicker` (audit §4.2, option B). The Worklight
code is untouched; with no eye in the scene nothing here runs.

`EyeDraw` is what the viewport needs per eye (the app resolves it: `mirai.controllers.objects`); `EyeDisplay` the view
state (preview on / off, reflection, refraction, tier - not saved, no Undo, Q-E3). GL state: opaque, depth test + write,
no blending, back faces culled, the store's polygon offset (the wire overlay keeps drawing over it); restored after.

Eye LookDev phase 3: an eye whose `EyeSpec.look` has an amount above 0 is drawn with the `LOOK` program in the "full"
tier (`uses_look`); "fast" and every eye without a look draw with the program before phase 3, at its cost.

Eye LookDev phase 4: an eye whose look has iris values with an amount above 0 is drawn with the `IRIS` program as well
(`uses_iris`); every other eye with the program of phase 3. With the relief on and its height taken from the image's
brightness (or the procedural iris), the pass binds its own copy of the iris image whose alpha holds the derived height
(`relief_texture`, `eye_optics.iris_height`), built once per image file and fit. With the key through the cornea on, it
bakes the eye's key table first (`iris_table`, 64² RGBA16F: one evaluation of the path per texel instead of per pixel),
again only when the key in the eye's frame, the anatomy or a key value changes.

AD-035 M1 (Manu 2026-11-17): an eye whose `EyeDraw.sclera_texture` loads is drawn with the `SCLERA_MAP` program in both
tiers (S-3): the map comes from the shared `GLRenderStore.texture` cache (no second cache) and is bound to
`SCLERA_UNIT` with the pass's own sampler object (trilinear, CLAMP_TO_EDGE: the front disc reaches the image's edge, and
the shared texture's REPEAT would bleed the opposite edge in), so the cached texture object is never changed. A map that
does not load draws the base colour, with the program before AD-035.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import eye_optics as eo
from . import eye_shaders as es
from .lookdev_shaders import EYE_ENV_UNIT, OCC_UNIT
from .lookdev_shaders import SHADOW_UNIT as SKIN_SHADOW_UNIT
from .material import SurfaceFinish

#: The iris texture's unit (any unit the Worklight's face data does not use while the pass runs).
IRIS_UNIT = 1
#: The irregularity texture's unit (phase 3).
NOISE_UNIT = 2
#: The key's table (phase 4): its unit while the eye draws.
TABLE_UNIT = 3
#: AD-035: the sclera's colour map.
SCLERA_UNIT = 4
#: AD-035 S-8: a map larger than this on either side is not drawn (= `mirai.sclera_map.MAX_SIZE`, which refuses it
#: on assignment; this catches a file replaced on disk between two view syncs).
SCLERA_MAX_SIZE = 2048
#: P1b's pupil colour (sRGB, display-referred like every albedo here).
PUPIL_ALBEDO = (0.012, 0.012, 0.012)
REFLECTIONS = tuple(es.REFLECTIONS)
REFRACTIONS = tuple(es.VARIANT_IDS)
#: The quality tier (assessment 2026-11-16 §D change 3): "fast" in the modelling view, "full" while the Eye Lab window
#: is open. "fast" draws without the look (phase 3), so it draws and costs what it did before phase 3.
TIERS = ("fast", "full")
#: AD-038 §5: the sclera's GGX roughness in the LOOKDEV variant of an eye without a look (= `DEFAULT_LOOK`'s).
LOOKDEV_SCLERA_ROUGHNESS = 0.08
#: AD-039 §2.4 / §5: the key's shadow map while a LOOKDEV + LD_SHADOW eye draws (the skin's unit).
SHADOW_UNIT = SKIN_SHADOW_UNIT


@dataclass(frozen=True)
class EyeDraw:
    """One eye entry: its values (`core.EyeSpec`), its iris image (None = the procedural iris), the sclera colour (the
    object's resolved base colour, selection tint included - none in the Eye Lab, AD-035 S-4) and finish, and how many
    leading triangles of its shell are the corneal cap."""

    spec: object
    texture: str | None
    sclera_colour: tuple[float, float, float]
    finish: SurfaceFinish
    cornea_triangles: int
    #: Phase 3: the eye's own placement without the gaze (column-major 4x4; None = as drawn). The lid shadow and band
    #: stay with the head in this rest frame while the eye turns.
    rest_matrix: tuple | None = None
    #: Phase 3: which part of the irregularity texture this eye reads (the app passes the object's id).
    variation: int = 0
    #: AD-035: the sclera's colour map (a usable file, `mirai.sclera_map.drawable`; None = the base colour) and the
    #: selection tint drawn over it (rgb, share; share 0 = none).
    sclera_texture: str | None = None
    sclera_tint: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)


@dataclass(frozen=True)
class EyeDisplay:
    preview: bool = True
    reflection: str = "studio"  # Q-E4: the studio by default; "key" = the Worklight key highlight only
    refraction: str = "V2"  # P1b V2 is the baseline (Manu 2026-11-14); V3 selectable
    tier: str = "fast"

    def __post_init__(self) -> None:
        if self.reflection not in REFLECTIONS or self.refraction not in REFRACTIONS or self.tier not in TIERS:
            raise ValueError(f"EyeDisplay: reflection {REFLECTIONS}, refraction {REFRACTIONS}, tier {TIERS}")


def _inverse(model: list[float]) -> tuple[float, ...]:
    m = np.asarray(model, dtype=np.float64).reshape(4, 4).T  # column-major -> row-major
    return tuple(np.linalg.inv(m).T.ravel())


def eye_uniforms(draw: EyeDraw) -> dict:
    """The eye's geometry, limbus and fit uniforms (GL-free)."""
    spec = draw.spec
    g = eo.EyeGeometry.from_values(spec)
    angle = g.angle
    values = {
        "u_ant_centre_z": g.anterior_centre_z, "u_ant_radius": g.cornea_radius,
        "u_post_centre_z": g.posterior_centre_z, "u_post_radius": eo.POSTERIOR_RADIUS, "u_cap_z": g.limbus_z,
        "u_angle": angle, "u_iris_a": g.iris_a, "u_iris_b": g.iris_b, "u_iris_radius": g.iris_radius,
        "u_pupil_radius": g.pupil_radius, "u_limbus_radius": g.limbus_radius,
        "u_theta_ring": float(np.arcsin(g.limbus_radius)), "u_u0": eo.limbus_u0(g),
        "u_band": spec.band_mm * eo.MM, "u_strength": spec.strength, "u_normal_w": spec.normal_mm * eo.MM,
        "u_falloff": spec.falloff, "u_asym": eo.ASYM_MM * eo.MM if spec.asymmetry else 0.0,
        "u_overlap": spec.overlap_mm * eo.MM,
        "u_sclera_albedo": tuple(draw.sclera_colour), "u_limbus_albedo": tuple(spec.limbal_colour),
        "u_pupil_albedo": PUPIL_ALBEDO, "u_cornea_triangles": int(draw.cornea_triangles),
        "u_specular": draw.finish.specular, "u_spec_exponent": draw.finish.exponent,
        "u_fill_specular": draw.finish.fill_specular, "u_cornea_f0": eo.CORNEA_F0,
        "u_cornea_roughness": eo.CORNEA_ROUGHNESS, "u_key_irradiance": eo.KEY_IRRADIANCE,
    }
    knots = eo.fit_knots(spec, g)
    if knots is not None:
        values["u_fit_lab"], values["u_fit_img"] = knots
    return values


def uses_look(draw: EyeDraw, display: EyeDisplay) -> bool:
    """Phase 3: draw `draw` with its look (the "full" tier and a look with an amount above 0, phase 4: iris values
    included)."""
    look = getattr(draw.spec, "look", None)
    return display.tier == "full" and (eo.look_active(look) or eo.iris_active(look))


def uses_iris(draw: EyeDraw, display: EyeDisplay) -> bool:
    """Phase 4: draw `draw` with its iris values (the "full" tier and an iris amount above 0)."""
    return display.tier == "full" and eo.iris_active(getattr(draw.spec, "look", None))


def relief_shares(spec) -> tuple[float, float]:
    """Where the iris image's pupil edge and iris edge lie (shares of half its width): the fit's landmarks, else the
    planar mapping's (the procedural iris as well)."""
    if spec.fit_pupil is not None:
        return spec.fit_pupil, spec.fit_limbus
    g = eo.EyeGeometry.from_values(spec)
    return g.pupil_radius / g.iris_radius, g.limbus_radius / g.iris_radius


def derived_relief(draw: EyeDraw) -> bool:
    """Phase 4: the relief's height is derived from the image's brightness (`relief_source` "luminance", or the
    procedural iris, which has no alpha), so the pass binds its own texture; "alpha" reads the image as it is."""
    iris = draw.spec.look.iris
    return iris.relief > 0.0 and (iris.relief_source == "luminance" or not draw.texture)


def iris_uniforms(draw: EyeDraw, model, key_dir, texture_width: int) -> dict:
    """The iris's uniforms (GL-free; `eye_optics.iris_values`): the key in the eye's drawn local frame included."""
    iris = draw.spec.look.iris
    v = eo.iris_values(iris, eo.EyeGeometry.from_values(draw.spec), texture_width)
    inverse = np.asarray(_inverse(model), dtype=np.float64).reshape(4, 4).T[:3, :3]
    key = eo.normalize(inverse @ np.asarray(key_dir, dtype=np.float64))
    return {
        "u_key_local": tuple(float(c) for c in key), "u_iris_key": v["key"], "u_iris_light": iris.light,
        "u_crescent": iris.crescent, "u_rim_shadow": iris.rim_shadow, "u_rim_width": v["rim_width"],
        "u_relief_depth": v["relief_depth"], "u_relief_step": v["relief_step"], "u_pupil_edge": v["pupil_edge"],
        "u_pupil_margin": iris.pupil_margin, "u_margin_width": v["margin_width"],
    }


def iris_area_uniforms(key_local, key_size: float) -> dict:
    """AD-039 §26 (GL-free): the key's disc in the eye's local frame for the iris table under „Weiches Licht“ -
    `IRIS_AREA_SAMPLES` directions (`eye_optics.cap_directions`, sin sigma = size x `AREA_SIN_MAX` as the skin's
    `ld_area_wrap`); none for a point key (size 0: the table of before)."""
    from .lookdev_shaders import AREA_SIN_MAX

    if key_size <= 0.0:
        return {}
    cap = eo.cap_directions(key_local, float(key_size) * AREA_SIN_MAX, eo.IRIS_AREA_SAMPLES)
    return {"u_key_cap": tuple(tuple(float(c) for c in d) for d in cap)}


def rest_rotation(draw: EyeDraw, model) -> tuple[float, ...]:
    """The 3x3 rotation (column-major) from the eye's drawn local frame to its rest frame: inverse(rest) * model."""
    if draw.rest_matrix is None:
        return (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)
    rest = np.asarray(draw.rest_matrix, dtype=np.float64).reshape(4, 4).T
    drawn = np.asarray(model, dtype=np.float64).reshape(4, 4).T
    m = np.linalg.solve(rest[:3, :3], drawn[:3, :3])
    return tuple(float(v) for v in m.T.ravel())


def look_uniforms(draw: EyeDraw) -> dict:
    """The look's uniforms (GL-free; `eye_optics.look_values`); the rest frame is added by the draw."""
    look = draw.spec.look
    v = eo.look_values(look, draw.variation)
    return {
        "u_wet": look.wet_sclera, "u_sclera_roughness": look.sclera_roughness, "u_lid_shadow": look.lid_shadow,
        "u_lid_band": look.lid_band, "u_tilt": v["tilt"], "u_rough_s": v["rough_s"], "u_noise_scale": v["noise_scale"],
        "u_noise_offset": v["noise_offset"], "u_lid": v["lid"], "u_soft_half": v["soft_half"],
        "u_soft_radiance": v["soft_radiance"],
    }


class EyePass:
    """Programs (per variant), the procedural iris texture and the draw. Created by the viewport on the first eye."""

    def __init__(self) -> None:
        self.programs: dict = {}
        self._procedural: dict = {}
        self._ring_colours: dict = {}
        self._noise = None
        self._relief: dict = {}
        #: Phase 4: per eye (its variation) the key table: (cache key, texture, framebuffer).
        self._tables: dict = {}
        self._table_program = None
        self._table_area_program = None  # AD-039 §26: the disc-mean bake, created on the first soft-light iris
        self._table_vao = None
        #: Test hook / probe: how often a table was baked.
        self.table_bakes = 0
        #: Test hook / probe: how many eyes the last frames drew (AD-040 §15.7 S1-2).
        self.draws = 0
        #: Test hook: draw the ray classes (red iris, green pupil, blue limbal tissue, yellow sclera).
        self.debug_kind = False
        #: Test hook: in the "full" tier, draw an eye with any look (also one at amount 0) with the LOOK program - the
        #: check that every term is neutral at 0.
        self.force_look = False
        #: Test hook: the same for the iris values (phase 4): an eye whose look has iris values at amount 0 is drawn
        #: with the IRIS program.
        self.force_iris = False
        #: AD-035: the sclera map's sampler objects, {mip-mapped: sampler id} (created on the first map).
        self._samplers: dict = {}
        #: {GL texture id: (the texture object, mip-mapped)} - the loader's filter, read once per loaded map.
        self._sclera_filters: dict = {}

    def program_key(self, display: EyeDisplay, level: int, fit: bool, look: bool = False, iris: bool = False,
                    sclera: bool = False, lookdev: bool = False, ld_shadow: bool = False,
                    area_diffuse: bool = False, soft_centre: bool = False, wrap: bool = False,
                    occlusion: bool = False) -> tuple:
        """The program cache key. AD-038 §5.1: 9 values; `lookdev` sits before `sclera`, which stays the last.
        AD-039 §5: an `LD_SHADOW` program's key has 10, `True` inserted before `sclera`; without it the key is the one
        before S2 (as its sources are). AD-039 §26: an `AREA_DIFFUSE` program's key has the marker `"AREA_DIFFUSE"`
        inserted before `sclera` as well (after the shadow's `True`); without it the key is the one before. AD-040
        §15.12.4: a `SOFT_CENTRE` program (a Stage-3 sample's, with `lookdev` and `look`) has the marker
        `"SOFT_CENTRE"` after those; without it the key is the one before. AD-039 §29: the markers `"EYE_WRAP"` and
        `"EYE_OCC"` after those, likewise."""
        shadow = (True,) if ld_shadow and lookdev else ()
        area = ("AREA_DIFFUSE",) if area_diffuse and lookdev else ()
        centre = ("SOFT_CENTRE",) if soft_centre and lookdev and look else ()
        centre += ("EYE_WRAP",) if wrap and lookdev else ()
        centre += ("EYE_OCC",) if occlusion and ld_shadow and lookdev else ()
        return (display.refraction, int(level), display.reflection, bool(fit), self.debug_kind, bool(look),
                bool(iris and look), bool(lookdev)) + shadow + area + centre + (bool(sclera),)

    def program(self, display: EyeDisplay, level: int, fit: bool, look: bool = False, iris: bool = False,
                sclera: bool = False, lookdev: bool = False, ld_shadow: bool = False, area_diffuse: bool = False,
                soft_centre: bool = False, wrap: bool = False, occlusion: bool = False):
        from pyglet.graphics.shader import Shader, ShaderProgram

        from .gl_render_store import GLRenderStore

        iris = bool(iris and look)
        ld_shadow = bool(ld_shadow and lookdev)
        area_diffuse = bool(area_diffuse and lookdev)
        soft_centre = bool(soft_centre and lookdev and look)
        wrap = bool(wrap and lookdev)
        occlusion = bool(occlusion and ld_shadow)
        key = self.program_key(display, level, fit, look, iris, sclera, lookdev, ld_shadow, area_diffuse,
                               soft_centre, wrap, occlusion)
        program = self.programs.get(key)
        if program is None:
            if ld_shadow:
                from .lookdev_shadow import register_shadow_sampler_uniform

                register_shadow_sampler_uniform()
            attributes = GLRenderStore.program().attributes
            locations = {"position": attributes["position"]["location"], "normal": attributes["normal"]["location"]}
            sources = es.shell_sources(locations, display.refraction, level, display.reflection, fit, self.debug_kind,
                                       look, iris, sclera, lookdev, ld_shadow, area_diffuse, soft_centre, wrap,
                                       occlusion)
            program = ShaderProgram(*(Shader(src, kind) for src, kind in sources))
            self.programs[key] = program
        return program

    def procedural_texture(self, spec):
        """The procedural iris of this eye's anatomy (an eye without its own image), built once per anatomy."""
        from pyglet import gl, image

        g = eo.EyeGeometry.from_values(spec)
        key = (g.pupil_radius, g.limbus_radius, g.iris_root_z)
        texture = self._procedural.get(key)
        if texture is None:
            rgb = eo.procedural_iris(g, 512)
            data = (np.clip(rgb[::-1], 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)  # pyglet rows run bottom-up
            texture = image.ImageData(512, 512, "RGB", data.tobytes(), pitch=512 * 3).get_texture()
            gl.glBindTexture(texture.target, texture.id)
            gl.glGenerateMipmap(texture.target)
            gl.glTexParameteri(texture.target, gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR_MIPMAP_LINEAR)
            gl.glBindTexture(texture.target, 0)
            self._procedural[key] = texture
        return texture

    def noise_texture(self):
        """The irregularity texture (`eye_optics.film_noise`), built once: repeating, mip-mapped, so the irregularity
        fades with distance instead of shimmering (there is no MSAA)."""
        from pyglet import gl, image

        if self._noise is None:
            data = eo.film_noise()
            size = data.shape[0]
            texture = image.ImageData(size, size, "RGB", data.tobytes(), pitch=size * 3).get_texture()
            gl.glBindTexture(texture.target, texture.id)
            gl.glTexParameteri(texture.target, gl.GL_TEXTURE_WRAP_S, gl.GL_REPEAT)
            gl.glTexParameteri(texture.target, gl.GL_TEXTURE_WRAP_T, gl.GL_REPEAT)
            gl.glGenerateMipmap(texture.target)
            gl.glTexParameteri(texture.target, gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR_MIPMAP_LINEAR)
            gl.glTexParameteri(texture.target, gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR)
            gl.glBindTexture(texture.target, 0)
            self._noise = texture
        return self._noise

    def sclera_sampler(self, texture) -> int:
        """AD-035: the sampler for a sclera map - trilinear when the shared loader made mip levels (`load_texture` falls
        back to GL_LINEAR without them; a mip-mapped filter on such a texture would make it incomplete), linear
        magnification, CLAMP_TO_EDGE. A sampler object leaves the shared texture's own parameters alone."""
        import ctypes

        from pyglet import gl

        known = self._sclera_filters.get(texture.id)
        if known is None or known[0] is not texture:  # once per loaded texture object, not per frame
            current = gl.GLint()
            gl.glBindTexture(texture.target, texture.id)
            gl.glGetTexParameteriv(texture.target, gl.GL_TEXTURE_MIN_FILTER, ctypes.byref(current))
            gl.glBindTexture(texture.target, 0)
            known = self._sclera_filters[texture.id] = (texture, current.value == gl.GL_LINEAR_MIPMAP_LINEAR)
        mipmapped = known[1]
        sampler = self._samplers.get(mipmapped)
        if sampler is None:
            ident = gl.GLuint()
            gl.glGenSamplers(1, ctypes.byref(ident))
            sampler = ident.value
            gl.glSamplerParameteri(sampler, gl.GL_TEXTURE_MIN_FILTER,
                                   gl.GL_LINEAR_MIPMAP_LINEAR if mipmapped else gl.GL_LINEAR)
            gl.glSamplerParameteri(sampler, gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR)
            gl.glSamplerParameteri(sampler, gl.GL_TEXTURE_WRAP_S, gl.GL_CLAMP_TO_EDGE)
            gl.glSamplerParameteri(sampler, gl.GL_TEXTURE_WRAP_T, gl.GL_CLAMP_TO_EDGE)
            self._samplers[mipmapped] = sampler
        return sampler

    def table_program(self, area: bool = False):
        """The program that bakes the iris's key table (and the vertex array it draws with), compiled once; `area`
        (AD-039 §26) the disc-mean bake. `Viewport.prepare_lookdev` calls it before the first soft-light frame."""
        import ctypes

        from pyglet import gl
        from pyglet.graphics.shader import Shader, ShaderProgram

        if self._table_vao is None:
            vao = gl.GLuint()
            gl.glGenVertexArrays(1, ctypes.byref(vao))
            self._table_vao = vao.value
        name = "_table_area_program" if area else "_table_program"
        if getattr(self, name) is None:
            setattr(self, name, ShaderProgram(*(Shader(src, kind) for src, kind in es.iris_table_sources(area=area))))
        return getattr(self, name)

    def iris_table(self, draw: EyeDraw, values: dict):
        """Phase 4: the eye's key table (`eye_shaders.IRIS_LIGHT_SRC` / `eye_optics.iris_light_table`), baked into a
        64² RGBA16F texture when the key in the eye's frame, the anatomy or a key value changed since the last bake;
        the GL state is left as found (framebuffer, viewport, program, vertex array, scissor, depth, blend)."""
        import ctypes

        from pyglet import gl

        names = ("u_ant_centre_z", "u_ant_radius", "u_cap_z", "u_iris_a", "u_iris_b", "u_iris_radius",
                 "u_limbus_radius", "u_key_local", "u_crescent", "u_rim_shadow", "u_rim_width")
        # AD-039 §26: `u_key_cap` (the key's disc, eye-local) bakes the disc's mean with the area program
        area = values.get("u_key_cap")
        cache_key = tuple(values[n] for n in names) + (area,)
        entry = self._tables.get(draw.variation)
        if entry is not None and entry[0] == cache_key:
            return entry[1]
        size = eo.IRIS_TABLE_SIZE
        if entry is None:
            texture, fbo = gl.GLuint(), gl.GLuint()
            gl.glGenTextures(1, ctypes.byref(texture))
            gl.glActiveTexture(gl.GL_TEXTURE0 + TABLE_UNIT)
            gl.glBindTexture(gl.GL_TEXTURE_2D, texture)
            gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA16F, size, size, 0, gl.GL_RGBA, gl.GL_FLOAT, None)
            for name, value in (("GL_TEXTURE_MIN_FILTER", gl.GL_LINEAR), ("GL_TEXTURE_MAG_FILTER", gl.GL_LINEAR),
                                ("GL_TEXTURE_WRAP_S", gl.GL_CLAMP_TO_EDGE), ("GL_TEXTURE_WRAP_T", gl.GL_CLAMP_TO_EDGE)):
                gl.glTexParameteri(gl.GL_TEXTURE_2D, getattr(gl, name), value)
            gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
            gl.glActiveTexture(gl.GL_TEXTURE0)
            gl.glGenFramebuffers(1, ctypes.byref(fbo))
            entry = (None, texture.value, fbo.value)
        program = self.table_program(area is not None)

        def geti(name, count=1):
            buf = (gl.GLint * count)()
            gl.glGetIntegerv(name, buf)
            return buf[0] if count == 1 else tuple(buf)

        saved = {"draw_fbo": geti(gl.GL_DRAW_FRAMEBUFFER_BINDING), "read_fbo": geti(gl.GL_READ_FRAMEBUFFER_BINDING),
                 "viewport": geti(gl.GL_VIEWPORT, 4), "program": geti(gl.GL_CURRENT_PROGRAM),
                 "vao": geti(gl.GL_VERTEX_ARRAY_BINDING)}
        flags = {cap: bool(gl.glIsEnabled(cap)) for cap in (gl.GL_SCISSOR_TEST, gl.GL_DEPTH_TEST, gl.GL_BLEND,
                                                            gl.GL_CULL_FACE)}
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, entry[2])
        gl.glFramebufferTexture2D(gl.GL_FRAMEBUFFER, gl.GL_COLOR_ATTACHMENT0, gl.GL_TEXTURE_2D, entry[1], 0)
        complete = gl.glCheckFramebufferStatus(gl.GL_FRAMEBUFFER) == gl.GL_FRAMEBUFFER_COMPLETE
        if complete:
            for cap in flags:
                gl.glDisable(cap)
            gl.glViewport(0, 0, size, size)
            program.use()
            active = program.uniforms
            for name, value in values.items():
                if name in active:
                    program[name] = value
            program["u_table_size"] = size
            gl.glBindVertexArray(self._table_vao)
            gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)
            self.table_bakes += 1
        gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, saved["draw_fbo"])
        gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, saved["read_fbo"])
        gl.glViewport(*saved["viewport"])
        gl.glUseProgram(saved["program"])
        gl.glBindVertexArray(saved["vao"])
        for cap, on in flags.items():
            (gl.glEnable if on else gl.glDisable)(cap)
        self._tables[draw.variation] = (cache_key if complete else None, entry[1], entry[2])
        return entry[1] if complete else None

    def relief_texture(self, draw: EyeDraw):
        """Phase 4: the iris image (or the procedural iris) with the height derived from its brightness in alpha
        (`eye_optics.iris_height`), filtered like `load_texture`. Built once per image file (path + modification time)
        or anatomy, and per fit; None when the image cannot be read (the eye then draws without relief)."""
        from pyglet import gl, image

        spec = draw.spec
        shares = relief_shares(spec)
        g = eo.EyeGeometry.from_values(spec)
        if draw.texture:
            import os

            try:
                stamp = os.stat(draw.texture).st_mtime_ns
            except OSError:
                return None
            key = (draw.texture, stamp, shares)
        else:
            key = (None, (g.pupil_radius, g.limbus_radius, g.iris_root_z), shares)
        if key not in self._relief:
            for old in [k for k in self._relief if draw.texture and k[0] == draw.texture and k[1] != key[1]]:
                stale = self._relief.pop(old)
                if stale is not None:
                    stale.delete()
            texture = None
            try:
                if draw.texture:
                    data = image.load(draw.texture).get_image_data()
                    width, height = data.width, data.height
                    raw = np.frombuffer(data.get_data("RGBA", width * 4), dtype=np.uint8).reshape(height, width, 4)
                    rgba = raw.copy()
                else:
                    width = height = 512
                    rgb = eo.procedural_iris(g, 512)[::-1]  # pyglet rows run bottom-up
                    rgba = np.empty((512, 512, 4), dtype=np.uint8)
                    rgba[..., :3] = (np.clip(rgb, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
                heights = eo.iris_height(rgba[..., :3] / 255.0, *shares)
                rgba[..., 3] = np.clip(np.round(heights * 255.0), 0, 255).astype(np.uint8)
                texture = image.ImageData(width, height, "RGBA", rgba.tobytes(), pitch=width * 4).get_texture()
                gl.glBindTexture(texture.target, texture.id)
                gl.glGenerateMipmap(texture.target)
                gl.glTexParameteri(texture.target, gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR_MIPMAP_LINEAR)
                gl.glTexParameteri(texture.target, gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR)
                gl.glTexParameteri(texture.target, gl.GL_TEXTURE_WRAP_S, gl.GL_REPEAT)
                gl.glTexParameteri(texture.target, gl.GL_TEXTURE_WRAP_T, gl.GL_REPEAT)
                gl.glBindTexture(texture.target, 0)
            except Exception:  # noqa: BLE001 - an unreadable image draws without relief
                texture = None
            self._relief[key] = texture
        return self._relief[key]

    def limbal_colour(self, draw: EyeDraw) -> tuple[float, float, float]:
        """The limbal colour: the eye's own (`colour_source` "shader"), or the iris image's outer ring ("image"; the
        procedural iris without an image). Cached per image file (path + modification time) and ring edge; an image
        that cannot be read falls back to the eye's own colour."""
        spec = draw.spec
        if spec.colour_source != "image":
            return tuple(spec.limbal_colour)
        g = eo.EyeGeometry.from_values(spec)
        edge = spec.fit_limbus if spec.fit_pupil is not None else g.limbus_radius / g.iris_radius
        stamp = None
        if draw.texture:
            import os

            try:
                stamp = os.stat(draw.texture).st_mtime_ns
            except OSError:
                return tuple(spec.limbal_colour)
        key = (draw.texture, stamp, edge, None if draw.texture else (g.pupil_radius, g.limbus_radius, g.iris_root_z))
        if key not in self._ring_colours:
            colour = None
            try:
                if draw.texture:
                    from pyglet import image

                    data = image.load(draw.texture).get_image_data()
                    raw = np.frombuffer(data.get_data("RGB", data.width * 3), dtype=np.uint8)
                    rgb = raw.reshape(data.height, data.width, 3) / 255.0
                else:
                    rgb = eo.procedural_iris(g, 256)
                colour = eo.image_ring_colour(rgb, edge)
            except Exception:  # noqa: BLE001 - an unreadable image keeps the eye's own colour
                colour = None
            self._ring_colours[key] = colour
        colour = self._ring_colours[key]
        return tuple(spec.limbal_colour) if colour is None else colour

    def variant(self, draw: EyeDraw, display: EyeDisplay) -> tuple:
        """The program arguments `draw` uses: (limbus level, fit, look, iris, sclera map) - for pre-compiling."""
        from .gl_render_store import GLRenderStore

        look = uses_look(draw, display) or (self.force_look and display.tier == "full" and draw.spec.look is not None)
        iris = look and (uses_iris(draw, display) or (self.force_iris and draw.spec.look.iris is not None))
        sclera = GLRenderStore.texture(draw.sclera_texture) if draw.sclera_texture else None
        if sclera is not None and max(sclera.width, sclera.height) > SCLERA_MAX_SIZE:
            sclera = None
        fit = eo.fit_knots(draw.spec, eo.EyeGeometry.from_values(draw.spec)) is not None
        return (draw.spec.limbus_level, fit, look, iris, sclera is not None)

    def draw(self, render_mesh, draw: EyeDraw, light: dict, display: EyeDisplay, lighting: dict | None = None,
             shadow=None, area_diffuse: bool = False, soft_centre=None, occlusion=None) -> bool:
        """Draw one eye entry. False = nothing drawn (no VertexList / camera yet): the caller draws it as usual.
        AD-038 §5.1: `lighting` = a LookDev frame dict (`lookdev_optics.frame_uniforms`) draws the LOOKDEV variant with
        its values - the 7 Worklight names then carry the LookDev key and fill (D2); None is today's call.
        AD-039 §5: `shadow` = a rendered `KeyShadow` (with `lighting`) draws the LOOKDEV + LD_SHADOW variant: the
        head's lids, brow and nose shadow the eye's key; its map on `SHADOW_UNIT` for the draw, freed after it.
        AD-039 §26: `area_diffuse` (with `lighting`, S8 „Weiches Licht“) draws the AREA_DIFFUSE variant: the eye's
        diffuse light from the lights as finite emitters, as the skin's.
        AD-040 §15.12.4 (Q-LD3B-6): `soft_centre` = (direction, up, right, radiance scale) of the central key, with
        `lighting` a Stage-3 sample's frame: an eye with a look draws the SOFT_CENTRE variant - its soft highlight on
        that key, `u_soft_radiance` x the scale (1 / the sample's intensity scale); every other key term follows
        `lighting`.
        AD-039 §29: with `lighting` the eye's own wrap (`eye_optics.eye_wrap`) softens its terminator. `occlusion` (with
        `shadow`) = (the sample's `FillRimMaps` or None, its `EyeEnvMaps` or None) draws the EYE_OCC variant: fill, rim
        and environment reach the eye only past the lids (None: that part is unoccluded, its light is off)."""
        from pyglet import gl

        from .gl_render_store import GLRenderStore

        store = render_mesh.store
        vlist = store.vertex_list() if hasattr(store, "vertex_list") else None
        camera = store.uniform_data("camera_uniforms") if vlist is not None else []
        if vlist is None or len(camera) != 32:
            return False
        texture = GLRenderStore.texture(draw.texture) if draw.texture else None
        if texture is None:
            texture = self.procedural_texture(draw.spec)
        values = eye_uniforms(draw)
        values["u_limbus_albedo"] = self.limbal_colour(draw)
        look = uses_look(draw, display) or (self.force_look and display.tier == "full" and draw.spec.look is not None)
        iris = look and (uses_iris(draw, display) or (self.force_iris and draw.spec.look.iris is not None))
        if iris and derived_relief(draw):
            texture = self.relief_texture(draw) or texture
        sclera = GLRenderStore.texture(draw.sclera_texture) if draw.sclera_texture else None
        if sclera is not None and max(sclera.width, sclera.height) > SCLERA_MAX_SIZE:
            sclera = None  # the base colour, as for a missing file
        lookdev = lighting is not None
        shadow = shadow if lookdev and shadow is not None and shadow.ready else None
        centred = soft_centre is not None and lookdev and look
        wrap = eo.eye_wrap(draw.spec.look) if lookdev else (0.0, 0.0, 0.0)
        occlusion = occlusion if shadow is not None else None
        fill_rim, environment = occlusion if occlusion is not None else (None, None)
        program = self.program(display, draw.spec.limbus_level, "u_fit_lab" in values, look, iris, sclera is not None,
                               lookdev, shadow is not None, area_diffuse, centred, wrap[0] > 0.0,
                               occlusion is not None)
        model = store.uniform_data("model_uniforms")
        model = list(model) if len(model) == 16 else [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]
        if lookdev:
            light = lighting
            spec_look = draw.spec.look
            values["u_sclera_roughness"] = (spec_look.sclera_roughness if spec_look is not None
                                            else LOOKDEV_SCLERA_ROUGHNESS)
        values.update(light)
        values.update({"u_view": camera[0:16], "u_proj": camera[16:32], "u_model": model,
                       "u_model_inv": _inverse(model), "u_iris_texture": IRIS_UNIT})
        noise = None
        if look:
            noise = self.noise_texture()
            values.update(look_uniforms(draw))
            values.update({"u_rest": rest_rotation(draw, model), "u_noise_texture": NOISE_UNIT})
            if centred:
                direction, up, right, scale = soft_centre
                values.update({"u_soft_dir": tuple(direction), "u_soft_up": tuple(up), "u_soft_right": tuple(right)})
                values["u_soft_radiance"] = values["u_soft_radiance"] * float(scale)
        table = None
        if iris:
            values.update(iris_uniforms(draw, model, light["u_key_dir"], texture.width))
            if lookdev and area_diffuse:
                values.update(iris_area_uniforms(values["u_key_local"], light["u_ld_light_size"][0]))
            if values["u_iris_key"] > 0.0:
                table = self.iris_table(draw, values)
                if table is None:  # no float framebuffer: the Worklight's key, as without these values
                    values["u_iris_key"] = 0.0
            values["u_iris_table"] = TABLE_UNIT
        sampler = None
        if sclera is not None:
            sampler = self.sclera_sampler(sclera)
            values.update({"u_sclera_texture": SCLERA_UNIT, "u_sclera_tint": tuple(draw.sclera_tint)})
        if shadow is not None:
            values.update(shadow.uniforms())
            values["u_ld_shadow"] = SHADOW_UNIT
        values["u_eye_wrap"] = wrap
        if occlusion is not None:
            # a sampler keeps its own unit also without a map (two sampler types on one unit refuse the draw)
            values.update({"u_ld_occ": OCC_UNIT, "u_ld_occ_on": (0.0, 0.0), "u_ld_eye_env": EYE_ENV_UNIT,
                           "u_ld_eye_env_on": 0.0})
            for maps in (fill_rim, environment):
                if maps is not None:
                    values.update(maps.uniforms())
        program.use()
        active = program.uniforms  # pyglet builds this dict on every access: once per draw, not once per value
        for name, value in values.items():
            if name in active:
                program[name] = value
        gl.glActiveTexture(gl.GL_TEXTURE0 + IRIS_UNIT)
        gl.glBindTexture(texture.target, texture.id)
        if noise is not None:
            gl.glActiveTexture(gl.GL_TEXTURE0 + NOISE_UNIT)
            gl.glBindTexture(noise.target, noise.id)
        if table is not None:
            gl.glActiveTexture(gl.GL_TEXTURE0 + TABLE_UNIT)
            gl.glBindTexture(gl.GL_TEXTURE_2D, table)
        if sclera is not None:
            gl.glActiveTexture(gl.GL_TEXTURE0 + SCLERA_UNIT)
            gl.glBindTexture(sclera.target, sclera.id)
            gl.glBindSampler(SCLERA_UNIT, sampler)
        if shadow is not None:
            shadow.bind(SHADOW_UNIT)
        if fill_rim is not None:
            fill_rim.bind(OCC_UNIT)
        if environment is not None:
            environment.bind(EYE_ENV_UNIT)
        gl.glActiveTexture(gl.GL_TEXTURE0)
        gl.glEnable(gl.GL_DEPTH_TEST)
        gl.glDepthMask(gl.GL_TRUE)
        gl.glDisable(gl.GL_BLEND)
        gl.glEnable(gl.GL_CULL_FACE)
        gl.glCullFace(gl.GL_BACK)
        offset = bool(getattr(store, "polygon_offset", False))
        if offset:
            gl.glEnable(gl.GL_POLYGON_OFFSET_FILL)
            gl.glPolygonOffset(1.0, 1.0)
        vlist.draw(gl.GL_TRIANGLES)
        if offset:
            gl.glDisable(gl.GL_POLYGON_OFFSET_FILL)
        gl.glDisable(gl.GL_CULL_FACE)
        gl.glDisable(gl.GL_DEPTH_TEST)
        gl.glActiveTexture(gl.GL_TEXTURE0 + IRIS_UNIT)
        gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
        if noise is not None:
            gl.glActiveTexture(gl.GL_TEXTURE0 + NOISE_UNIT)
            gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
        if table is not None:
            gl.glActiveTexture(gl.GL_TEXTURE0 + TABLE_UNIT)
            gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
        if sclera is not None:
            gl.glBindSampler(SCLERA_UNIT, 0)
            gl.glActiveTexture(gl.GL_TEXTURE0 + SCLERA_UNIT)
            gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
        if shadow is not None:
            gl.glBindSampler(SHADOW_UNIT, 0)
            shadow.unbind(SHADOW_UNIT)
        if fill_rim is not None:
            fill_rim.unbind(OCC_UNIT)
        if environment is not None:
            environment.unbind(EYE_ENV_UNIT)
        gl.glActiveTexture(gl.GL_TEXTURE0)
        program.stop()
        self.draws += 1
        return True

    def release(self) -> None:
        for program in self.programs.values():
            program.delete()
        self.programs.clear()
        for texture in self._procedural.values():
            texture.delete()
        self._procedural.clear()
        if self._noise is not None:
            self._noise.delete()
            self._noise = None
        for texture in self._relief.values():
            if texture is not None:
                texture.delete()
        self._relief.clear()
        if self._samplers:
            import ctypes

            from pyglet import gl

            for sampler in self._samplers.values():
                gl.glDeleteSamplers(1, ctypes.byref(gl.GLuint(sampler)))
            self._samplers.clear()
        self._sclera_filters.clear()
        if self._tables or self._table_program is not None:
            import ctypes

            from pyglet import gl

            for _key, texture, fbo in self._tables.values():
                gl.glDeleteTextures(1, ctypes.byref(gl.GLuint(texture)))
                gl.glDeleteFramebuffers(1, ctypes.byref(gl.GLuint(fbo)))
            self._tables.clear()
            if self._table_program is not None:
                self._table_program.delete()
                gl.glDeleteVertexArrays(1, ctypes.byref(gl.GLuint(self._table_vao)))
                self._table_program, self._table_vao = None, None
