"""AD-040 §15.4 / §15.12 (LD-3b Stage 3): the whole jittered key in the real GL path - the gates of §15.12.3.

- S3-1: during a refinement every sample's skin and eye draw read one new frame dict whose key entries are
  `key_sample_frame` of the sample (the eye's soft highlight on the frame's key, Q-LD3B-6), the eye's map is the
  samples' own; the cached frame and its lists are untouched; the room's map renders 0 times;
- S3-3: one sample equals the interactive render of the same studio with the key turned to the sample's direction, size
  0 and the scaled intensity - skin and eyes, pixel for pixel - at the disc's centre, its rim and a diagonal;
- S3-4: the iris table after each sample is `eye_optics.iris_light_table` of the sample's direction; after the return to
  Interactive it is the central key's table again;
- Q-LD3B-6: the SOFT_CENTRE variant with the key's own direction and frame draws the plain program's pixels;
- §15.14 (B, Manu 2026-12-15): a sample's skin highlight set of its own direction four times draws the point sample's
  pixels; its real set changes skin pixels only (the eyes keep theirs); the KEY_SPEC_SET program is compiled on entry;
- S3-2: the E-5 metric on a container scene - the refinement's mean against a 64-sample reference of the same light
  (linear light, the inverse tone): on the skin below S9's error (key sizes 0.45 and 1).

Needs a real GL context, in its own process: `xvfb-run -a python -m pytest tests/test_gl_lookdev_stage3.py -q`."""

from __future__ import annotations

import copy
import dataclasses
import math

import tests._bootstrap  # noqa: F401
from tests._lookdev_keys import area, short

import numpy as np
import pytest

pyglet = pytest.importorskip("pyglet", reason="pyglet not installed")

from tests.test_gl_lookdev_shadow import SIZE, _state, gl_window  # noqa: E402,F401
from tests.test_gl_lookdev_quality import ALL  # noqa: E402
from tests.test_gl_lookdev_stored import QUALITY, _read, _release, _scene  # noqa: E402
from tests.test_gl_lookdev_accum import RECT, _linear, _meshes, _shown  # noqa: E402
from mirai.eye_object import DEFAULT_EYE, DEFAULT_IRIS, DEFAULT_LOOK, cornea_triangles, shell_mesh  # noqa: E402
from viewport import eye_optics as eo  # noqa: E402
from viewport import lookdev_optics as lo  # noqa: E402
from viewport import lookdev_quality as lq  # noqa: E402
from viewport.eye_pass import EyeDraw, iris_uniforms  # noqa: E402
from viewport.lookdev_shaders import AREA_SIN_MAX  # noqa: E402

#: The E-5 glossy eye's look values (AD-040 §15.12.4: Gollum_Head_08's look as saved) with an active iris key.
GLOSSY = dataclasses.replace(DEFAULT_LOOK, wet_sclera=0.34, sclera_roughness=0.112, highlight_softness=0.45,
                             iris=dataclasses.replace(DEFAULT_IRIS, light=0.8, crescent=1.0, rim_shadow=0.6))
EYE_MODEL = [0.4, 0, 0, 0, 0, 0.4, 0, 0, 0, 0, 0.4, 0, 0.5, 0.3, 0.6, 1.0]
KEY = (200.0, 60.0)
STAGE3 = lq.RenderConfig(dataclasses.replace(ALL, soft_shadow=False), 1024, "every", 64, lq.KEY_SAMPLES, True, True)
WORKING = lq.RenderConfig(dataclasses.replace(ALL, soft_shadow=False), 1024, "every", 64)


def _stage3_scene(gl_window, size: float = 0.45, look=GLOSSY, key=KEY):
    """The G-6 scene (ground, a box with a LookDraw, an eye) with a glossy eye whose iris reads the key, the key of
    `size` (fill and rim off: the key alone)."""
    from viewport.material import DEFAULT_FINISH

    viewport = _scene(gl_window)
    spec = dataclasses.replace(DEFAULT_EYE, look=look)
    grey = (0.6, 0.6, 0.6)
    viewport.set_object_entry("eye", shell_mesh(spec), grey, model_matrix=EYE_MODEL, finish=DEFAULT_FINISH,
                              eye=EyeDraw(spec, None, grey, DEFAULT_FINISH, cornea_triangles()))
    viewport.set_shading("lookdev", _state(key[0], key[1], size, effects=ALL, studio=lo.EYE_STUDIO,
                                           env_intensity=1.0))
    return viewport


def _refine(viewport, config=STAGE3) -> None:
    viewport.sync()
    viewport.set_lookdev_config(config, key=viewport.lookdev_signature((SIZE, SIZE), QUALITY), sample=True)


def _working(gl_window, viewport) -> np.ndarray:
    """An interactive frame (the room's working configuration, keyed: the stored frame taken)."""
    viewport.sync()
    viewport.set_lookdev_config(WORKING, key=viewport.lookdev_signature((SIZE, SIZE), ("working",)))
    return _meshes(gl_window, viewport)[0]


def _plain(gl_window, viewport, config, key_sample=None, offset=(0.0, 0.0)) -> np.ndarray:
    """One `_render_lookdev` with `config` (no key: no stored frame), read back."""
    from pyglet import gl

    gl_window.switch_to()
    gl.glViewport(*RECT)
    gl.glClearColor(0.0, 0.0, 0.0, 1.0)
    gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
    viewport.sync()
    viewport.set_lookdev_config(config)
    drawn = viewport.surface_render_mesh or viewport.render_mesh
    with viewport._jittered(offset, RECT):
        viewport._render_lookdev(drawn, viewport.light_uniforms(), key_sample)
    return _read()[0]


def _table(viewport) -> np.ndarray:
    from pyglet import gl

    (_key, texture, _fbo), = viewport.eye_pass._tables.values()
    size = eo.IRIS_TABLE_SIZE
    out = np.zeros((size, size, 4), dtype=np.float32)
    gl.glBindTexture(gl.GL_TEXTURE_2D, texture)
    gl.glGetTexImage(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA, gl.GL_FLOAT, out.ctypes.data)
    gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
    return out


def _turned(state, az: float, el: float, scale: float):
    """The studio with its key at (az, el), size 0 and `scale` x its intensity (S3-3's interactive twin)."""
    key = dataclasses.replace(state.key, azimuth=az, elevation=el, size=0.0, intensity=state.key.intensity * scale)
    return dataclasses.replace(state, key=key)


# -- S3-1 ---------------------------------------------------------------------------------------------------------------

def test_every_sample_draws_one_sampled_light_and_the_room_keeps_its_frame_and_map(gl_window):
    """S3-1 in the GL path: each sample's skin and eye draws get the same new dict, `key_sample_frame` of sample k's
    direction on the disc (size 0, intensity x 2 / (1 + cos sigma)); the eye's soft highlight gets the frame's key
    (direction, area frame, radiance x 1 / scale) and the samples' map; the cached frame dict and its lists are the
    same objects with the same values after the refinement; the room's map renders 0 times, the samples' map once per
    sample."""
    viewport = _stage3_scene(gl_window)
    passes, eyes = viewport.lookdev_pass, viewport.eye_pass
    seen = []
    skin_draw, eye_draw = passes.draw, eyes.draw

    def skin_spy(render_mesh, look, frame, shadow=None, *args, **kwargs):
        seen.append(("skin", id(frame), frame, shadow, None))
        return skin_draw(render_mesh, look, frame, shadow, *args, **kwargs)

    def eye_spy(render_mesh, draw, light, display, lighting=None, shadow=None, area_diffuse=False, soft_centre=None,
                occlusion=None):
        seen.append(("eye", id(lighting), lighting, shadow, soft_centre))
        return eye_draw(render_mesh, draw, light, display, lighting, shadow, area_diffuse, soft_centre, occlusion)

    try:
        _working(gl_window, viewport)
        room_renders = passes.shadow.renders
        central = viewport.lookdev_frame()
        lists = {name: central[name] for name in ("u_ld_light_dir", "u_ld_light_color", "u_ld_light_size")}
        snapshot = copy.deepcopy(central)
        passes.draw, eyes.draw = skin_spy, eye_spy
        size = central["u_ld_light_size"][0]
        dirs = lo.key_cap_directions(central["u_ld_light_dir"][0], size, lq.KEY_SAMPLES)
        scale = lo.key_sample_scale(size)
        for k in range(lq.KEY_SAMPLES):
            seen.clear()
            _refine(viewport)
            _meshes(gl_window, viewport)
            kinds = {entry[0] for entry in seen}
            assert kinds == {"skin", "eye"}, k
            assert len({entry[1] for entry in seen}) == 1, k  # one dict for every draw of the sample
            frame = seen[0][2]
            assert frame is not central
            want = lo.key_sample_frame(central, dirs[k], scale, 0.0)  # AD-049: no highlight set (AREA_SPEC)
            assert frame == want, k
            assert all(entry[3] is passes.sample_map for entry in seen), k  # skin and eye: the samples' map
            (soft,) = {entry[4] for entry in seen if entry[0] == "eye"}
            assert soft == (central["u_key_dir"], central["u_ld_key_up"], central["u_ld_key_right"], 1.0 / scale)
        assert viewport.lookdev_pass.accum.n == lq.KEY_SAMPLES
        assert passes.shadow.renders == room_renders  # the room's map: 0 renders during the refinement
        assert passes.sample_map.renders == lq.KEY_SAMPLES
        assert viewport.lookdev_frame() is central and central == snapshot
        assert all(central[name] is value for name, value in lists.items())
    finally:
        passes.draw, eyes.draw = skin_draw, eye_draw
        _release(viewport)


# -- S3-3 ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("where", ["centre", "rim", "diagonal"])
def test_one_sample_is_the_interactive_frame_of_the_turned_key(gl_window, where):
    """S3-3: one Stage-3 sample (the key at a direction of its disc, size 0, intensity x scale, its own map) is the
    interactive render of the studio with the key turned there, size 0 and the scaled intensity - skin and eyes,
    pixel for pixel. The eye's look has no soft highlight here (Q-LD3B-6 keeps that one on the frame's key, see
    `test_the_soft_centre_variant_with_the_keys_own_frame_is_the_plain_program`); its iris reads the key."""
    look = dataclasses.replace(GLOSSY, highlight_softness=0.0)
    size = 1.0
    viewport = _stage3_scene(gl_window, size, look=look)
    # AD-049 E3: the dev switch - with AREA_SPEC the sample's skin highlight is the whole disc's, not the turned key's
    # (`test_with_the_ltc_highlight_a_sample_draws_the_frames_highlight`)
    viewport.lookdev_pass.area_spec = False
    try:
        state = viewport.lookdev_state
        sigma = math.degrees(math.asin(size * AREA_SIN_MAX))
        reach = 0.9 * sigma / math.cos(math.radians(KEY[1]))  # azimuth degrees for an arc of 0.9 sigma
        az, el = {"centre": KEY, "rim": (KEY[0] + reach, KEY[1]),
                  "diagonal": (KEY[0] + reach / math.sqrt(2.0), KEY[1] - 0.9 * sigma / math.sqrt(2.0))}[where]
        direction = lo.studio_frame(state) @ eo.local_direction(az, el)
        scale = lo.key_sample_scale(size)
        sample = _plain(gl_window, viewport, STAGE3, (direction, scale))
        assert viewport.lookdev_pass.sample_map.renders >= 1
        viewport.set_shading("lookdev", _turned(state, az, el, scale))
        interactive = _plain(gl_window, viewport, STAGE3)
        assert viewport.lookdev_frame()["u_key_dir"] == tuple(float(c) for c in direction)
        eye_px = _eye_mask(gl_window, viewport)
        assert eye_px.sum() > 50 and sample.sum() > 0
        assert np.array_equal(sample, interactive), (where, int(np.abs(sample - interactive).max()))
    finally:
        _release(viewport)


def _eye_mask(gl_window, viewport) -> np.ndarray:
    """The eye's pixels: the eye pass's `debug_kind` render against the normal one (its kinds' flat colours)."""
    passes = viewport.eye_pass
    config = viewport.lookdev_config
    normal = _plain(gl_window, viewport, config)
    passes.debug_kind = True
    try:
        debug = _plain(gl_window, viewport, config)
    finally:
        passes.debug_kind = False
    return np.any(debug != normal, axis=-1)


# -- S3-4 ---------------------------------------------------------------------------------------------------------------

def test_the_iris_table_follows_each_sample_and_returns_to_the_central_key(gl_window):
    """S3-4: after each sample the eye's table is `iris_light_table` of that sample's direction (half floats: the
    tolerance of `test_gl_eye_pass.py`), baked once per sample - never the previous sample's; after the return to
    Interactive the table is the one of before the refinement (the central key's, with „Weiches Licht“ its disc
    mean), bit for bit."""
    viewport = _stage3_scene(gl_window)
    try:
        _working(gl_window, viewport)
        eyes = viewport.eye_pass
        before = _table(viewport)
        (entry_before,) = eyes._tables.values()
        central = viewport.lookdev_frame()
        size = central["u_ld_light_size"][0]
        dirs = lo.key_cap_directions(central["u_ld_light_dir"][0], size, lq.KEY_SAMPLES)
        draw = viewport._eye_entries["eye"]
        model = list(viewport.object_entries["eye"].store.uniform_data("model_uniforms"))
        g = eo.EyeGeometry.from_values(draw.spec)
        previous = None
        for k in range(4):
            bakes = eyes.table_bakes
            _refine(viewport)
            _meshes(gl_window, viewport)
            assert eyes.table_bakes == bakes + 1, k
            values = iris_uniforms(draw, model, dirs[k], eo.IRIS_TABLE_SIZE)
            ref = eo.iris_light_table(np.asarray(values["u_key_local"]), values["u_rim_width"], values["u_crescent"],
                                      values["u_rim_shadow"], g)
            out = _table(viewport)
            close = (np.abs(out[..., :3] - ref[..., :3]).max(-1) < 2e-3) & (np.abs(out[..., 3] - ref[..., 3]) < 2e-2)
            assert close.mean() > 0.99, (k, close.mean())
            if previous is not None:
                assert not np.array_equal(out, previous), k
            previous = out
        _plain(gl_window, viewport, WORKING)  # the next rendered interactive frame (a change ends Refine)
        (entry_after,) = eyes._tables.values()
        assert entry_after[0] == entry_before[0]
        assert np.array_equal(_table(viewport), before)
    finally:
        _release(viewport)


# -- Q-LD3B-6 -----------------------------------------------------------------------------------------------------------

def test_the_soft_centre_variant_with_the_keys_own_frame_is_the_plain_program(gl_window):
    """Q-LD3B-6: a sample at the key's own direction with scale 1 (a point key: size 0) is the frame itself - drawn
    with the SOFT_CENTRE variant (the soft highlight reading `u_soft_*`, here the key's own values) it is the plain
    program's frame pixel for pixel: the variant only re-routes the soft highlight's direction, frame and radiance."""
    viewport = _stage3_scene(gl_window, size=0.0)
    try:
        central = viewport.lookdev_frame()
        plain = _plain(gl_window, viewport, STAGE3)
        sample = _plain(gl_window, viewport, STAGE3, (np.asarray(central["u_key_dir"]), 1.0))
        keys = list(viewport.eye_pass.programs)
        assert any("SOFT_CENTRE" in key for key in keys) and any("SOFT_CENTRE" not in key for key in keys)
        assert _eye_mask(gl_window, viewport).sum() > 50
        assert np.array_equal(sample, plain), int(np.abs(sample - plain).max())
    finally:
        _release(viewport)


# -- AD-040 §15.14 (B) -------------------------------------------------------------------------------------------------

def test_the_highlight_set_changes_only_the_skins_key_highlight(gl_window):
    """§15.14: a sample whose highlight set is its own direction four times (the KEY_SPEC_SET program) draws the point
    sample's pixels (within one step: the mean of four equal terms); a set at the box top's mirror direction (the
    camera's reflection about the top's normal) puts the key's highlight on the (glossy) top - and
    the eyes keep their pixels: the set reaches only the skin's key highlight, the sample's light stays where it was."""
    from viewport.lookdev_pass import LookDraw

    size = 1.0
    viewport = _stage3_scene(gl_window, size)
    viewport.lookdev_pass.area_spec = False  # AD-049 E3: the dev switch (the highlight sets are the point path's)
    try:
        glossy = LookDraw((0.5, 0.5, 0.5), roughness=0.35, specular=1.0)  # the scene's box is matte (GREY)
        viewport.set_object_entry("box", viewport.object_entries["box"].mesh, (0.5, 0.5, 0.5), look=glossy)
        central = viewport.lookdev_frame()
        key = np.asarray(central["u_ld_light_dir"][0])
        dirs = lo.key_cap_directions(key, size, lq.KEY_SAMPLES_LARGE)
        scale = lo.key_sample_scale(size)
        k = 5
        point = _plain(gl_window, viewport, STAGE3, (dirs[k], scale))
        same = _plain(gl_window, viewport, STAGE3, (dirs[k], scale, np.repeat(dirs[k][None], 4, axis=0)))
        assert any(len(p) == 16 and p[-1] for p in viewport.lookdev_pass.programs)  # the KEY_SPEC_SET variant drawn
        assert int(np.abs(same.astype(int) - point.astype(int)).max()) <= 1
        top = np.array([0.0, 1.2, 0.0])
        view = np.asarray(viewport.render_mesh.camera.eye()) - top
        view /= np.linalg.norm(view)
        mirror = 2.0 * view[1] * np.array([0.0, 1.0, 0.0]) - view
        lit = _plain(gl_window, viewport, STAGE3, (dirs[k], scale, np.repeat(mirror[None], 4, axis=0)))
        brighter = lit.astype(int).sum(-1) - point.astype(int).sum(-1)
        assert brighter.max() > 100 and (brighter > 10).sum() >= 10, (int(brighter.max()), int((brighter > 10).sum()))
        assert not np.any(lit != point, axis=-1)[_eye_mask(gl_window, viewport)].any()
    finally:
        _release(viewport)


# -- AD-049: the LTC highlight in a sample ------------------------------------------------------------------------------

def test_with_the_ltc_highlight_a_sample_draws_the_frames_highlight(gl_window):
    """AD-049 E2: with `AREA_SPEC` a Stage-3 sample's skin highlight is the whole disc's LTC integral of the frame's key
    (`u_ld_key_area_*`, which `key_sample_frame` keeps) times that sample's visibility - on a lit glossy black box
    (no diffuse) every sample draws the interactive frame's highlight, wherever its point key sits on the disc."""
    from viewport.lookdev_pass import LookDraw

    size = 1.0
    viewport = _stage3_scene(gl_window, size)
    try:
        assert viewport.lookdev_pass.area_spec
        box = viewport.object_entries["box"].mesh
        viewport.set_object_entry("box", box, (0.5, 0.5, 0.5), look=LookDraw((0.0, 0.0, 0.0), roughness=0.3,
                                                                           specular=1.0))
        interactive = _plain(gl_window, viewport, STAGE3).astype(int)
        viewport.set_object_entry("box", box, (0.5, 0.5, 0.5), look=LookDraw((0.0, 0.0, 0.0), roughness=0.3,
                                                                           specular=0.0))
        matte = _plain(gl_window, viewport, STAGE3).astype(int)
        viewport.set_object_entry("box", box, (0.5, 0.5, 0.5), look=LookDraw((0.0, 0.0, 0.0), roughness=0.3,
                                                                           specular=1.0))
        highlight = (interactive - matte).max(-1) > 20
        highlight &= ~_dilate(_eye_mask(gl_window, viewport), 3)
        assert highlight.sum() > 100, highlight.sum()
        central = viewport.lookdev_frame()
        dirs = lo.key_cap_directions(central["u_ld_light_dir"][0], size, lq.KEY_SAMPLES_LARGE)
        scale = lo.key_sample_scale(size)
        for k in (0, 17, 31):
            sample = _plain(gl_window, viewport, STAGE3, (dirs[k], scale)).astype(int)
            diff = np.abs(sample - interactive).max(-1)[highlight]
            assert np.mean(diff <= 1) > 0.97 and diff.max() <= 3, (k, float(np.mean(diff <= 1)), int(diff.max()))
        assert all(len(p) == 17 and p[-1] for p in viewport.lookdev_pass.programs)
    finally:
        _release(viewport)


# -- S3-2 ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("size", [0.45, 1.0])
def test_the_refined_mean_is_closer_to_the_reference_than_s9(gl_window, size):
    """S3-2 on a container scene (the E-5 metric, AD-040 §15.12.4): REF = the mean of 64 samples of the whole key (the
    same disc, Halton camera offsets 0..63), in linear light with the inverse tone; the room's refinement (N = 16 /
    32, read back after it converged) and S9 (the interactive frame with the soft shadow) against it - the mean
    absolute luminance error on the skin (every LookDraw pixel, the eye excluded) of the refinement is below S9's."""
    viewport = _stage3_scene(gl_window, size)
    try:
        config = lq.resolve("hoch", ALL, None, True, lq.REFINE, "maximal", key_size=size)
        assert config.key_samples and config.samples == (32 if size > lq.KEY_SAMPLES_SIZE else 16)
        s9 = _plain(gl_window, viewport, lq.RenderConfig(ALL, 1024, "every", 64))
        central = viewport.lookdev_frame()
        dirs = lo.key_cap_directions(central["u_ld_light_dir"][0], size, 64)
        scale = lo.key_sample_scale(size)
        ref = [_plain(gl_window, viewport, config, (dirs[k], scale), lq.sample_offset(k)) for k in range(64)]
        reference = _shown(_linear(ref))
        for _ in range(config.samples + 1):
            _refine(viewport, config)
            refined, _ = _meshes(gl_window, viewport)
        assert viewport.lookdev_pass.accum.n == config.samples
        viewport.set_lookdev_config(config)
        skin = (_plain(gl_window, viewport, config).sum(-1) > 0) & ~_dilate(_eye_mask(gl_window, viewport))
        assert skin.sum() > 1000
        luma = np.array([0.2126, 0.7152, 0.0722])

        def error(image):
            return float(np.abs((image.astype(float) - reference) @ luma)[skin].mean())

        e_refined, e_s9 = error(refined), error(s9)
        assert e_refined < e_s9, (size, e_refined, e_s9)
    finally:
        _release(viewport)


def _dilate(mask: np.ndarray, r: int = 2) -> np.ndarray:
    out = mask.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            out |= np.roll(np.roll(mask, dy, 0), dx, 1)
    return out


# -- AD-040 §5 / I-10: everything a sample draws compiles on the room's entry ------------------------------------------

def test_the_samples_programs_and_map_are_prepared_on_entry(gl_window):
    """AD-040 §5 (I-10, the §15.11.6 lesson): with Maximal reachable `prepare_lookdev` compiles the eye's SOFT_CENTRE
    variant, the iris's plain bake (a point sample) and the samples' map with its depth program; a whole refinement
    then compiles nothing and creates no map. Hoch alone prepares none of them."""
    viewport = _stage3_scene(gl_window)
    try:
        viewport.set_lookdev_reachable(lq.reachable("hoch", ALL, None, True, "hoch"))
        _prepare(viewport)
        assert viewport.lookdev_pass.sample_map is None and viewport.lookdev_pass.occ_maps is None
        assert not any("SOFT_CENTRE" in key for key in viewport.eye_pass.programs)
        viewport.set_lookdev_reachable(lq.reachable("hoch", ALL, None, True, "maximal"))
        assert viewport.lookdev_prepare_needed()
        _prepare(viewport)
        passes, eyes = viewport.lookdev_pass, viewport.eye_pass
        sample_map = passes.sample_map
        assert sample_map is not None and sample_map.prepared and sample_map.renders == 0
        assert any("SOFT_CENTRE" in key for key in eyes.programs) and eyes._table_program is not None
        occ_maps = passes.occ_maps
        assert occ_maps is not None and occ_maps.prepared and occ_maps.renders == 0  # AD-040 §15.17
        programs, depth_program = dict(eyes.programs), sample_map._program
        skin_programs = dict(passes.programs)
        for _ in range(lq.KEY_SAMPLES + 1):
            _refine(viewport)
            _meshes(gl_window, viewport)
        assert passes.accum.n == lq.KEY_SAMPLES
        assert eyes.programs == programs and passes.sample_map is sample_map and sample_map._program is depth_program
        assert passes.programs == skin_programs
        # AD-049: the samples draw the frame's AREA_SPEC program - no KEY_SPEC_SET variant is compiled; AD-040 §15.17:
        # beside it their OCCLUSION variant (18 values: KEY_SPEC_SET False, AREA_SPEC True, OCCLUSION True; §15.18: 19
        # with OCC_THICKNESS when the thickness is on)
        assert skin_programs and all((len(p) == 17 and p[-2:] == (False, True))
                                     or (len(p) in (18, 19) and p[15:18] == (False, True, True)) for p in skin_programs)
        assert any(len(p) in (18, 19) for p in skin_programs)
        assert passes.occ_maps is not None and passes.occ_maps.prepared and passes.occ_maps is occ_maps
    finally:
        _release(viewport)


def _prepare(viewport) -> None:
    """The room's preparing cycles (`LookdevRoom.prepare_step`: one more when the accumulator was deferred behind a cube
    rebuild, AD-039 §28 addendum)."""
    for _ in range(3):
        viewport.prepare_lookdev()
        if not viewport.lookdev_accum_deferred():
            break
    assert not viewport.lookdev_prepare_needed()
