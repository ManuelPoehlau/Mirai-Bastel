"""LookDev GLSL text (AD-038 §5.2, E5b): the skin program's BRDF and colour encode are the eye's, character for
character, and the shared library defines none of them (C7). Headless."""

from __future__ import annotations

import re

import pytest

import tests._bootstrap  # noqa: F401

from viewport import eye_shaders as es
from viewport import lookdev_shaders as ls


def _defined_functions(src: str) -> set[str]:
    return set(re.findall(r"^\w+ (\w+)\([^;{]*\) \{", src, flags=re.M))


def test_brdf_functions_are_substrings_of_the_eye_library():
    for name in ls.BRDF_FUNCTIONS:
        definition = ls.function_src(name, ls.LD_BRDF_SRC)
        assert definition in es.EYE_LIB_SRC, name
        assert definition.startswith(("vec3 ", "float ")) and definition.endswith("\n}\n")
    for name in ls.BRDF_CONSTANTS:
        assert ls.constant_src(name, ls.LD_BRDF_SRC) == ls.constant_src(name, es.EYE_LIB_SRC)
    assert _defined_functions(ls.LD_BRDF_SRC) == set(ls.BRDF_FUNCTIONS)


def test_the_common_library_redefines_nothing_of_the_eye():
    common = _defined_functions(ls.LD_COMMON_SRC)
    assert common == {"srgb_decode", "sh9", "ld_studio", "ld_env_diffuse", "ld_env_specular", "ld_wrap", "ld_diffuse",
                      "ld_lobe", "ld_specular", "ld_tone", "lookdev_output"}
    assert not common & _defined_functions(es.EYE_LIB_SRC)
    for name in ls.BRDF_CONSTANTS:
        assert f"const float {name} " not in ls.LD_COMMON_SRC
    uniforms = re.findall(r"^uniform \w+ (\w+)", ls.LD_COMMON_SRC, flags=re.M)
    assert uniforms and all(u.startswith("u_ld_") for u in uniforms)  # disjoint from the Worklight names


def test_skin_sources_are_the_worklight_vertex_and_geometry_stages():
    from viewport.gl_render_store import TEXTURED_GEOMETRY_SRC, TEXTURED_VERTEX_SRC

    locations = {"position": 0, "normal": 1}
    for albedo_map in (False, True):
        for env_spec in (False, True):
            (vs, k0), (gs, k1), (fs, k2) = ls.skin_sources(locations, albedo_map, env_spec)
            assert (k0, k1, k2) == ("vertex", "geometry", "fragment")
            assert vs == TEXTURED_VERTEX_SRC.format(**locations) and gs == TEXTURED_GEOMETRY_SRC
            assert fs.startswith("#version 330 core\n")
            assert ("#define ALBEDO_MAP 1\n" in fs) == albedo_map and ("#define ENV_SPEC 1\n" in fs) == env_spec
            assert fs.count("vec3 srgb_encode(") == 1 and fs.count("vec3 lookdev_output(") == 1


#: AD-039 §2.3 point 3 (the C6 / I-0 pattern of AD-038): the 4 M1 skin variants (`skin_sources` for `ALBEDO_MAP` x
#: `ENV_SPEC`, attribute locations 0 / 1; vertex, geometry and fragment source each, 12 sources in that order, kind and
#: text hashed character for character). Taken from the code before S1 changed `lookdev_shaders.py` (`9e7dbea`). With
#: every P3 effect off, `skin_sources` must give exactly these sources.
PINNED_SKIN_SOURCES_SHA256 = "a71bd9740763a4c20d5a4703153acb317a477ceacb4f43b7439eed66007f4c38"


def _pinned_lobe(src: str) -> str:
    """AD-040 §15.15: the skin's `ld_lobe` (the disc's widening) put back to the pinned LD-2 text (alpha + size), so
    every pin below still proves the rest of each source unchanged, character for character; the new lobe text itself
    is checked in `test_the_skin_lobe_is_the_discs_and_the_eye_keeps_alpha_plus_size`."""
    assert src.count(ls.LD_LOBE_ALPHA_SIZE_SRC) == 0 or ls.LD_LOBE_DISC_SRC not in src
    return src.replace(ls.LD_LOBE_DISC_SRC, ls.LD_LOBE_ALPHA_SIZE_SRC)


def skin_sources_digest(**effects) -> tuple[int, str]:
    import hashlib
    import itertools

    digest, count = hashlib.sha256(), 0
    for albedo_map, env_spec in itertools.product((False, True), (False, True)):
        for src, kind in ls.skin_sources({"position": 0, "normal": 1}, albedo_map, env_spec, **effects):
            digest.update(kind.encode() + b"\0" + _pinned_lobe(src).encode() + b"\0")
            count += 1
    return count, digest.hexdigest()


def test_the_m1_skin_sources_are_pinned():
    """AD-039 §2.3 / §14: every P3 effect off = the M1 skin program, character for character."""
    assert skin_sources_digest() == (12, PINNED_SKIN_SOURCES_SHA256)


#: AD-039 §6 / §18 (S3): the 4 S1 skin variants (`shadow=True`), taken from the code before S3 changed
#: `lookdev_shaders.py` (`f8c771f`). With the dual lobe off, the shadow's programs stay exactly S1's.
PINNED_S1_SKIN_SOURCES_SHA256 = "54cc6cc64403e4ad5f5ef3981afb4f251e34db0ffdbaac92d66b7a7ba1d12313"


def test_the_dual_lobe_off_keeps_m1_and_s1_sources():
    """AD-039 §6: `dual_lobe=False` = the M1 sources and, with the shadow, S1's, character for character."""
    assert skin_sources_digest(dual_lobe=False) == (12, PINNED_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True) == (12, PINNED_S1_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, dual_lobe=False) == (12, PINNED_S1_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(dual_lobe=True)[1] != PINNED_SKIN_SOURCES_SHA256


def test_the_dual_lobe_variant_calls_the_dual_twins_for_the_lights_and_the_shadowed_key():
    """AD-039 §6: `DUAL_LOBE` defined once, its library appended once after the common library (it uses `ld_lobe`),
    every light highlight - the `SHADOW` block's key term included - through `ld_direct_dual`; the studio's reflection
    keeps one lobe (P3-0 run 2) and `LD_COMMON_SRC` (the eye's) is unchanged."""
    locations = {"position": 0, "normal": 1}
    for shadow in (False, True):
        fs = ls.skin_sources(locations, True, True, shadow, True)[2][0]
        assert fs.count("#define DUAL_LOBE 1\n") == 1 and fs.count(ls.LD_DUAL_LOBE_SRC) == 1
        assert fs.index(ls.LD_COMMON_SKIN_SRC) < fs.index(ls.LD_DUAL_LOBE_SRC)
        assert ("#define SHADOW 1\n" in fs) == shadow
        body = fs[fs.index("void main()"):]
        assert "ld_specular_dual(n, v, rough, u_f0)" in body
        assert "ld_env_specular(reflect(-v, n), rough)" in body  # one lobe on the studio
        assert ("ld_direct_dual(n, v, u_ld_light_dir[0], rough, u_ld_light_size[0], u_f0)" in body) == shadow
    assert "ld_specular_dual" not in ls.LD_COMMON_SRC and "DUAL" not in ls.LD_COMMON_SRC
    assert ls.SKIN_EFFECTS[:2] == ("SHADOW", "DUAL_LOBE")
    # without DUAL_LOBE no call to the dual twins is left
    for shadow in (False, True):
        fs = ls.skin_sources(locations, True, True, shadow, False)[2][0]
        assert "ld_specular_dual" not in fs and "ld_direct_dual" not in fs and "DUAL_LOBE" not in fs


#: AD-039 §7 / §19 (S4): the 4 S3 skin variants with the shadow (`shadow=True, dual_lobe=True`), taken from the code before
#: S4 changed `lookdev_shaders.py` (`eadb291`). With the thickness off, the frame's programs stay exactly S3's.
PINNED_S3_SKIN_SOURCES_SHA256 = "23271b8cb690c9c3eb992ff57b74d0746c54ef6dd175856320e3de7f12105188"


def test_the_thickness_off_keeps_the_m1_s1_and_s3_sources():
    """AD-039 §7: `thickness=False` = the sources before, character for character."""
    assert skin_sources_digest(thickness=False) == (12, PINNED_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, thickness=False) == (12, PINNED_S1_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, dual_lobe=True) == (12, PINNED_S3_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, dual_lobe=True, thickness=False) == (12, PINNED_S3_SKIN_SOURCES_SHA256)


def test_the_thickness_variant_replaces_the_rim_proxy_and_needs_the_shadow():
    """AD-039 §7: `THICKNESS` defined once, its library once after `LD_SHADOW_SRC` (it uses `ld_shadow_coord` and the
    map's scale); the backscatter's view-rim proxy replaced by the transmission; refused without the shadow."""
    import pytest

    locations = {"position": 0, "normal": 1}
    for dual in (False, True):
        fs = ls.skin_sources(locations, True, True, True, dual, True)[2][0]
        assert fs.count("#define THICKNESS 1\n") == 1 and fs.count(ls.LD_THICKNESS_SRC) == 1
        assert fs.index(ls.LD_SHADOW_SRC) < fs.index(ls.LD_THICKNESS_SRC)
        body = fs[fs.index("void main()"):]
        assert "ld_key_transmission(v_world_pos, dot(n_face, u_ld_light_dir[0]))" in body
        assert "(1.0 - nv) * (1.0 - nv) * (1.0 - nv)" in body  # the #else part (resolved by the preprocessor)
    assert ls.SKIN_EFFECTS == ("SHADOW", "DUAL_LOBE", "THICKNESS")
    assert ls.SHADOW_RAW_UNIT == 7 and ls.SHADOW_UNIT == 6
    fs = ls.skin_sources(locations, True, True, True, True, False)[2][0]
    assert "THICKNESS" not in fs and "ld_key_transmission" not in fs and "u_ld_shadow_depth" not in fs
    with pytest.raises(ValueError):
        ls.skin_sources(locations, True, True, False, True, True)


#: AD-039 §10 / §20 (S7): the 4 S4 skin variants with every effect before S7 on (`shadow`, `dual_lobe`, `thickness`),
#: taken from the code before S7 changed `lookdev_shaders.py` (`50c69cd`). With no map, the frame's programs stay
#: exactly S4's.
#: Re-taken 2026-11-24 with AD-039 §19.6 - §19.8 (the thickness: no light without tissue in front, decided on the 4
#: texels and only on a facet facing away; the lookup without the normal offset; the scale 0.02) - `LD_THICKNESS_SRC` and the `THICKNESS` block changed; every pin without the thickness is unchanged.
PINNED_S4_SKIN_SOURCES_SHA256 = "d75e1200570bd00775665080432c4f66e524cc03c965c2ce4bba3c1576aa629e"


def test_no_map_keeps_the_m1_to_s4_sources():
    """AD-039 §10: every map off = the sources before S7, character for character."""
    off = dict(roughness_map=False, normal_map=False, translucency_map=False)
    assert skin_sources_digest(**off) == (12, PINNED_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, **off) == (12, PINNED_S1_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, dual_lobe=True, **off) == (12, PINNED_S3_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, dual_lobe=True, thickness=True) == (12, PINNED_S4_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, dual_lobe=True, thickness=True, **off) == (12,
                                                                                      PINNED_S4_SKIN_SOURCES_SHA256)


#: AD-039 §8 / §21 (S5): the 4 S7 skin variants with every effect before S5 on and all three maps (`shadow`,
#: `dual_lobe`, `thickness`, `roughness_map`, `normal_map`, `translucency_map`), taken from the code before S5 changed
#: `lookdev_shaders.py` (`eb4c817`). With the cube off, the frame's programs stay exactly S7's.
#: Re-taken 2026-11-24 with AD-039 §19.6 - §19.8 (the thickness: no light without tissue in front, decided on the 4
#: texels and only on a facet facing away; the lookup without the normal offset; the scale 0.02) - `LD_THICKNESS_SRC` and the `THICKNESS` block changed; every pin without the thickness is unchanged.
#: Re-taken 2026-12-06 with AD-037 §15 (painted channels): the map blocks read `u_<kind>_map_scale` (1 a loaded map,
#: 255 / 128 a painted channel) and `n_geo` is declared in its own `LD_GEO_NORMAL` block (set with a normal or relief
#: map); every pin without maps is unchanged.
PINNED_S7_SKIN_SOURCES_SHA256 = "ef6c5304e7c66340c228e876692b68bcda47ce97726b55d2023b35c36575ad4f"


def test_the_cube_off_keeps_the_m1_to_s7_sources():
    """AD-039 §8: `cube_env` off = the sources before S5, character for character (every earlier pin)."""
    maps = dict(roughness_map=True, normal_map=True, translucency_map=True)
    assert skin_sources_digest(cube_env=False) == (12, PINNED_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, cube_env=False) == (12, PINNED_S1_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, dual_lobe=True, cube_env=False) == (12, PINNED_S3_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, dual_lobe=True, thickness=True, cube_env=False) == (
        12, PINNED_S4_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, dual_lobe=True, thickness=True, **maps) == (12,
                                                                                       PINNED_S7_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, dual_lobe=True, thickness=True, cube_env=False, **maps) == (
        12, PINNED_S7_SKIN_SOURCES_SHA256)


def test_the_cube_variant_reads_the_cube_instead_of_the_analytic_studio():
    """AD-039 §8: `CUBE_ENV` once, `LD_CUBE_SRC` once and last; the reflection from `ld_env_cube` (twice with the dual
    lobe, at roughness x 0.75 and x 1.3) in its block, `ld_env_specular` in the `#else` the preprocessor drops; refused without `ENV_SPEC`; with it off no text
    is left. The eye's library is untouched (`LD_COMMON_SRC` has no cube)."""
    import itertools

    import pytest

    locations = {"position": 0, "normal": 1}
    assert ls.CUBE_UNIT == 8 and (ls.CUBE_SIZE, ls.CUBE_LEVELS, ls.CUBE_SAMPLES) == (128, 7, 64)
    assert ls.CUBE_SIZE >> (ls.CUBE_LEVELS - 1) == 2  # mips down to 2² (the lab's chain)
    assert ls.CUBE_UNIT not in (0, ls.UV_UNIT, ls.ALBEDO_UNIT, ls.SHADOW_UNIT, ls.SHADOW_RAW_UNIT,
                                *ls.MAP_UNITS.values())
    for albedo, shadow, dual in itertools.product((False, True), repeat=3):
        fs = ls.skin_sources(locations, albedo, True, shadow, dual, shadow, cube_env=True)[2][0]
        body = fs[fs.index("void main()"):]
        assert fs.count("#define CUBE_ENV 1\n") == 1 and fs.count(ls.LD_CUBE_SRC) == 1
        assert fs[fs.index(ls.LD_CUBE_SRC) + len(ls.LD_CUBE_SRC):].startswith("\nin vec3 v_normal;")  # the last library
        cube_block = body[body.index("#ifdef CUBE_ENV"):body.index("#else", body.index("colour += env *"))]
        assert "ld_env_specular(" not in cube_block
        assert "colour += env * env_brdf_approx(u_f0, rough, nv);" in cube_block
        assert body.count("ld_env_cube(") == (3 if dual else 1)  # the dual block's two and its #else's one
        assert ("rough * LD_DUAL_SCALES.y" in body) == dual
        off = ls.skin_sources(locations, albedo, True, shadow, dual, shadow)[2][0]
        assert "CUBE_ENV" not in off and "ld_env_cube" not in off and ls.LD_CUBE_SRC not in off
    with pytest.raises(ValueError):
        ls.skin_sources(locations, False, False, cube_env=True)
    assert "samplerCube" not in ls.LD_COMMON_SRC and "CUBE" not in ls.LD_COMMON_SRC


def test_the_prefilter_program_is_the_studio_library_and_the_prefilter():
    (vs, k0), (fs, k1) = ls.cube_prefilter_sources()
    assert (k0, k1) == ("vertex", "fragment") and vs == ls.FULLSCREEN_VERTEX_SRC
    assert fs == "#version 330 core\n" + ls.LD_BRDF_SRC + ls.LD_COMMON_SRC + ls.CUBE_PREFILTER_SRC
    assert "ld_studio(n, 0.0)" in fs and "ld_studio(l, r_s)" in fs  # the content is the analytic studio
    # AD-049 E5: each sample reads it with its footprint's lobe; the factor is the twin's
    from viewport import lookdev_optics as lo

    assert ls.CUBE_FILTER_K == lo.CUBE_FILTER_K and repr(ls.CUBE_FILTER_K) in fs


def test_each_map_has_its_define_and_only_its_text():
    """AD-039 §10: one define per map, `LD_MAP_UV` with any of them, the normal map's library only with it; the
    triangle UVs declared once with or without the albedo map; with the normal map the key map's lookups take the
    geometric normal `n_geo`."""
    import itertools

    locations = {"position": 0, "normal": 1}
    assert ls.SKIN_MAPS == ("ROUGHNESS_MAP", "NORMAL_MAP", "TRANSLUCENCY_MAP")
    assert ls.MAP_UNITS == {"roughness": 9, "normal": 10, "translucency": 11, "specular": 13, "relief": 14}
    assert set(ls.MAP_UNITS.values()).isdisjoint({0, ls.UV_UNIT, ls.ALBEDO_UNIT, 5, ls.SHADOW_UNIT,
                                                  ls.SHADOW_RAW_UNIT, 8, 12})
    assert max(ls.MAP_UNITS.values()) <= 15  # GL 3.3 guarantees 16 fragment texture units
    for albedo, rough, normal, trans in itertools.product((False, True), repeat=4):
        if not (rough or normal or trans):
            continue
        fs = ls.skin_sources(locations, albedo, True, True, True, True, rough, normal, trans)[2][0]
        assert fs.count("#define LD_MAP_UV 1\n") == 1
        for name, on in (("ROUGHNESS_MAP", rough), ("NORMAL_MAP", normal), ("TRANSLUCENCY_MAP", trans)):
            assert (f"#define {name} 1\n" in fs) == on
            assert (f"#ifdef {name}" in fs) == on  # an off map's blocks are resolved away
        assert fs.count(ls.LD_NORMAL_MAP_SRC) == (1 if normal else 0)
        assert fs.count("uniform samplerBuffer u_triangle_uvs;") == 2  # once per #ifdef / #ifndef ALBEDO_MAP
        body = fs[fs.index("void main()"):]
        assert ("ld_key_visibility(v_world_pos, n_geo, u_ld_light_dir[0])" in body) == normal
        assert body.count("ld_key_transmission(v_world_pos, ") == 1  # the lookup needs no normal (AD-039 §19.6)
        assert ("texture(u_roughness_map, map_uv)" in body) == rough
        assert ("texture(u_translucency_map, map_uv)" in body) == trans
    assert "NORMAL_MAP" not in ls.LD_COMMON_SRC and "map_uv" not in ls.LD_COMMON_SRC


def test_the_painted_specular_and_relief_maps_have_their_defines_and_only_their_text():
    """AD-037 §15: `SPECULAR_MAP` scales F0 (every later `u_f0` reads the scaled value), `RELIEF_MAP` tilts the normal by
    the painted height's UV gradient through the cotangent frame (its library with the relief alone) and makes the key
    map's lookups take `n_geo`; off = no text. `LD_MAP_UV` with either."""
    import itertools

    locations = {"position": 0, "normal": 1}
    assert ls.SKIN_PAINTED_MAPS == ("SPECULAR_MAP", "RELIEF_MAP")
    for albedo, spec, relief, normal in itertools.product((False, True), repeat=4):
        fs = ls.skin_sources(locations, albedo, True, True, True, True, False, normal, False,
                             specular_map=spec, relief_map=relief)[2][0]
        assert (fs.count("#define LD_MAP_UV 1\n") == 1) == (spec or relief or normal)
        for name, on in (("SPECULAR_MAP", spec), ("RELIEF_MAP", relief), ("LD_GEO_NORMAL", normal or relief)):
            assert (f"#define {name} 1\n" in fs) == on
            assert (f"#ifdef {name}" in fs) == on
        assert fs.count(ls.LD_NORMAL_MAP_SRC) == (1 if normal or relief else 0)
        body = fs[fs.index("void main()"):]
        assert ("ld_key_visibility(v_world_pos, n_geo, u_ld_light_dir[0])" in body) == (normal or relief)
        assert ("#define u_f0 ld_f0_mapped" in body) == spec
        assert ("texture(u_relief_map, map_uv" in body) == relief
        if spec:  # the scaled F0 comes before its first use
            assert body.index("#define u_f0 ld_f0_mapped") < body.index("ld_specular")


#: AD-039 §9 / §22 (S6): the 4 S5 skin variants with every effect before S6 on, all three maps and the cube wherever it
#: can be (`cube_env = env_spec`; `shadow`, `dual_lobe`, `thickness`, the three maps), taken from the code before S6
#: changed `lookdev_shaders.py` (`dc4fe82`). With the region materials off, the frame's programs stay exactly S5's.
#: Re-taken 2026-11-24 with AD-039 §19.6 - §19.8 (the thickness: no light without tissue in front, decided on the 4
#: texels and only on a facet facing away; the lookup without the normal offset; the scale 0.02) - `LD_THICKNESS_SRC` and the `THICKNESS` block changed; every pin without the thickness is unchanged.
#: Re-taken 2026-12-06 with AD-037 §15 (painted channels): the map blocks read `u_<kind>_map_scale` (1 a loaded map,
#: 255 / 128 a painted channel) and `n_geo` is declared in its own `LD_GEO_NORMAL` block (set with a normal or relief
#: map); every pin without maps is unchanged.
PINNED_S5_SKIN_SOURCES_SHA256 = "630a21cc3ecc822ddeb1682f7e6213a4da8bc9181c93e84c3a7431d8a09b6c24"


def s5_skin_sources_digest(**effects) -> tuple[int, str]:
    """As `skin_sources_digest`, with the cube on in the two `ENV_SPEC` variants (it needs `ENV_SPEC`)."""
    import hashlib
    import itertools

    digest, count = hashlib.sha256(), 0
    for albedo_map, env_spec in itertools.product((False, True), (False, True)):
        for src, kind in ls.skin_sources({"position": 0, "normal": 1}, albedo_map, env_spec, cube_env=env_spec,
                                         **effects):
            digest.update(kind.encode() + b"\0" + _pinned_lobe(src).encode() + b"\0")
            count += 1
    return count, digest.hexdigest()


def test_the_regions_off_keep_the_m1_to_s5_sources():
    """AD-039 §9: `regions` off = the sources before S6, character for character (every earlier pin)."""
    maps = dict(roughness_map=True, normal_map=True, translucency_map=True)
    every = dict(shadow=True, dual_lobe=True, thickness=True, **maps)
    assert skin_sources_digest(regions=False) == (12, PINNED_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, regions=False) == (12, PINNED_S1_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, dual_lobe=True, regions=False) == (12, PINNED_S3_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, dual_lobe=True, thickness=True, regions=False) == (
        12, PINNED_S4_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(regions=False, **every) == (12, PINNED_S7_SKIN_SOURCES_SHA256)
    assert s5_skin_sources_digest(**every) == (12, PINNED_S5_SKIN_SOURCES_SHA256)
    assert s5_skin_sources_digest(regions=False, **every) == (12, PINNED_S5_SKIN_SOURCES_SHA256)
    assert s5_skin_sources_digest(regions=True, **every)[1] != PINNED_S5_SKIN_SOURCES_SHA256


def test_the_regions_variant_picks_the_material_per_triangle():
    """AD-039 §9: `REGIONS` once; the slot from `u_triangle_material` by `gl_PrimitiveID` at the start of `main`, the
    material values as globals named like the uniforms they replace (so the body reads them alike), the albedo map only
    where the slot says so; unit 12, five slots. Off: no text left. The eye's library is untouched."""
    import itertools

    locations = {"position": 0, "normal": 1}
    assert ls.REGION_UNIT == 12 and ls.REGION_SLOTS == 5
    assert ls.REGION_UNIT not in (0, ls.UV_UNIT, ls.ALBEDO_UNIT, 5, ls.SHADOW_UNIT, ls.SHADOW_RAW_UNIT, ls.CUBE_UNIT,
                                  *ls.MAP_UNITS.values())
    names = ("u_base_color", "u_roughness", "u_f0", "u_wrap", "u_backscatter", "u_backscatter_color")
    for albedo, env, shadow, maps in itertools.product((False, True), repeat=4):
        fs = ls.skin_sources(locations, albedo, env, shadow, shadow, shadow, maps, maps, maps, env, regions=True)[2][0]
        assert fs.count("#define REGIONS 1\n") == 1 and fs.count("uniform samplerBuffer u_triangle_material;") == 1
        head, body = fs[:fs.index("void main()")], fs[fs.index("void main()"):]
        regions = head[head.index("#ifdef REGIONS"):head.index("#endif", head.index("#ifdef REGIONS"))]
        for name in names:
            assert f"uniform {'float' if name in ('u_roughness', 'u_f0', 'u_backscatter') else 'vec3'} {name};" in \
                regions[regions.index("#else"):]  # the variant without regions keeps its uniforms
            assert f"\n{'float' if name in ('u_roughness', 'u_f0', 'u_backscatter') else 'vec3'} {name};" in \
                regions[:regions.index("#else")]  # with regions a global of the same name
            array = "u_slot_fresnel" if name == "u_f0" else f"u_slot_{name[2:]}"
            assert f"{name} = {array}[slot];" in body
        assert body.index("texelFetch(u_triangle_material, gl_PrimitiveID)") < body.index("vec3 n = normalize(")
        assert "slot = slot < 0 || slot >= LD_SLOTS ? 0 : slot;" in body
        assert "if (a.x > -1.0e29 && ld_slot_albedo > 0.5) {" in body
        off = ls.skin_sources(locations, albedo, env, shadow, shadow, shadow, maps, maps, maps, env)[2][0]
        assert "REGIONS" not in off and "u_slot_" not in off and "u_triangle_material" not in off
        assert "ld_slot_albedo" not in off
    assert "REGIONS" not in ls.LD_COMMON_SRC and "u_slot_" not in ls.LD_COMMON_SRC
    from viewport.lookdev_pass import LookDraw

    # pyglet cuts an array uniform's trailing digit (`u_slot_f0[0]` -> `u_slot_f`): no slot array may end in one
    assert not any(name[-1].isdigit() for name in LookDraw((0.5, 0.5, 0.5)).slot_uniforms())


def test_the_soft_light_off_keeps_every_earlier_pin():
    """AD-039 §23 (S8): `area_diffuse=False` = the sources before S8, character for character (every earlier pin)."""
    maps = dict(roughness_map=True, normal_map=True, translucency_map=True)
    every = dict(shadow=True, dual_lobe=True, thickness=True, **maps)
    assert skin_sources_digest(area_diffuse=False) == (12, PINNED_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, area_diffuse=False) == (12, PINNED_S1_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, dual_lobe=True, area_diffuse=False) == (12, PINNED_S3_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, dual_lobe=True, thickness=True, area_diffuse=False) == (
        12, PINNED_S4_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(area_diffuse=False, **every) == (12, PINNED_S7_SKIN_SOURCES_SHA256)
    assert s5_skin_sources_digest(area_diffuse=False, **every) == (12, PINNED_S5_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(area_diffuse=True)[1] != PINNED_SKIN_SOURCES_SHA256


def test_the_soft_light_variant_calls_the_area_term_for_the_lights_and_the_shadowed_key():
    """AD-039 §23: `AREA_DIFFUSE` once, `LD_AREA_SRC` once right after the common library (it uses `ld_env_diffuse` and
    the lights' uniforms); the body's diffuse through `ld_diffuse_area` in both `DUAL_LOBE` branches and the `SHADOW`
    block's key wrap through `ld_area_wrap` with the key's size, under `vis_wrap`; no new uniform, no texture unit.
    Off: no text left. The eye's library is untouched."""
    import itertools

    locations = {"position": 0, "normal": 1}
    for albedo, env, shadow, dual, regions in itertools.product((False, True), repeat=5):
        fs = ls.skin_sources(locations, albedo, env, shadow, dual, shadow, regions=regions, area_diffuse=True)[2][0]
        assert fs.count("#define AREA_DIFFUSE 1\n") == 1 and fs.count(ls.LD_AREA_SRC) == 1
        assert fs.index(ls.LD_COMMON_SKIN_SRC) + len(ls.LD_COMMON_SKIN_SRC) == fs.index(ls.LD_AREA_SRC)
        body = fs[fs.index("void main()"):]
        area = body.split("#ifdef AREA_DIFFUSE")[1:]
        assert len(area) == (2 if dual else 1) + ((2 if dual else 1) if shadow else 0)
        assert all("ld_diffuse_area(n, u_wrap)" in a.split("#else")[0] for a in area[:2 if dual else 1])
        wraps = "(1.0 - vis_wrap) * (ld_area_wrap(ndl, u_wrap, u_ld_light_size[0]) - lambert))"
        assert body.count(wraps) == ((2 if dual else 1) if shadow else 0)
        assert not set(re_uniforms(ls.LD_AREA_SRC)) and "sampler" not in ls.LD_AREA_SRC
        off = ls.skin_sources(locations, albedo, env, shadow, dual, shadow, regions=regions)[2][0]
        assert "AREA_DIFFUSE" not in off and "ld_area_wrap" not in off and "ld_diffuse_area" not in off
    assert "ld_area" not in ls.LD_COMMON_SRC and "AREA" not in ls.LD_COMMON_SRC
    assert _defined_functions(ls.LD_AREA_SRC) == {"ld_area_wrap", "ld_diffuse_area"}
    assert ls.SKIN_EFFECTS == ("SHADOW", "DUAL_LOBE", "THICKNESS")


def test_the_soft_shadow_off_keeps_every_earlier_pin():
    """AD-039 §24 (S9): `soft_shadow=False` = the sources before S9, character for character (every earlier pin, the
    soft light's variants too)."""
    import itertools

    maps = dict(roughness_map=True, normal_map=True, translucency_map=True)
    every = dict(shadow=True, dual_lobe=True, thickness=True, **maps)
    assert skin_sources_digest(soft_shadow=False) == (12, PINNED_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, soft_shadow=False) == (12, PINNED_S1_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, dual_lobe=True, soft_shadow=False) == (12, PINNED_S3_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, dual_lobe=True, thickness=True, soft_shadow=False) == (
        12, PINNED_S4_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(soft_shadow=False, **every) == (12, PINNED_S7_SKIN_SOURCES_SHA256)
    assert s5_skin_sources_digest(soft_shadow=False, **every) == (12, PINNED_S5_SKIN_SOURCES_SHA256)
    for area, regions in itertools.product((False, True), repeat=2):
        assert skin_sources_digest(area_diffuse=area, regions=regions, **every) == skin_sources_digest(
            area_diffuse=area, regions=regions, soft_shadow=False, **every)
    assert skin_sources_digest(shadow=True, soft_shadow=True)[1] != PINNED_S1_SKIN_SOURCES_SHA256


def test_the_soft_shadow_variant_replaces_the_two_key_lookups_and_reads_the_raw_depth_once():
    """AD-039 §24: `SOFT_SHADOW` once (last), `LD_SOFT_SHADOW_SRC` once after the shadow's and the thickness's libraries;
    the raw depth's sampler declared exactly once (by `LD_SOFT_SHADOW_DEPTH_SRC`, or by `LD_THICKNESS_SRC` when the
    thickness is on); in each `SHADOW` statement `vis` / `vis_wrap` from `ld_key_shadow_soft` (with the geometric normal
    under `NORMAL_MAP`) instead of the two plain lookups. It needs the shadow. Off: no text left; the eye's libraries
    (`LD_COMMON_SRC`, `LD_SHADOW_SRC`) are untouched."""
    import itertools

    locations = {"position": 0, "normal": 1}
    for albedo, env, dual, thick, nmap, area in itertools.product((False, True), repeat=6):
        fs = ls.skin_sources(locations, albedo, env, True, dual, thick, normal_map=nmap, area_diffuse=area,
                             soft_shadow=True)[2][0]
        assert fs.count("#define SOFT_SHADOW 1\n") == 1 and fs.count(ls.LD_SOFT_SHADOW_SRC) == 1
        assert fs.index("#define SOFT_SHADOW 1") > max(fs.index("#define SHADOW 1"), fs.find("#define AREA_DIFFUSE 1"))
        assert fs.index(ls.LD_SHADOW_SRC) < fs.index(ls.LD_SOFT_SHADOW_SRC)
        if thick:
            assert fs.index(ls.LD_THICKNESS_SRC) < fs.index(ls.LD_SOFT_SHADOW_SRC)
        assert fs.count("uniform sampler2D u_ld_shadow_depth;") == 1
        assert fs.index("uniform sampler2D u_ld_shadow_depth;") < fs.index(ls.LD_SOFT_SHADOW_SRC)
        body = fs[fs.index("void main()"):]
        calls = body.count("vec2 vis_soft = ld_key_shadow_soft(v_world_pos, ")
        assert calls == (2 if nmap else 1)  # the NORMAL_MAP block keeps both normals' statements
        assert ("ld_key_shadow_soft(v_world_pos, n_geo, u_ld_light_dir[0])" in body) == nmap
        assert "float vis = ld_key_visibility(" in body  # in the #else part, resolved by the preprocessor
        off = ls.skin_sources(locations, albedo, env, True, dual, thick, normal_map=nmap, area_diffuse=area)[2][0]
        assert "SOFT_SHADOW" not in off and "ld_key_shadow_soft" not in off and "ld_soft_" not in off
    with pytest.raises(ValueError):
        ls.skin_sources(locations, False, True, shadow=False, soft_shadow=True)
    assert not any(t in src for t in ("ld_soft", "SOFT_SHADOW", "LD_SOFT") for src in (ls.LD_COMMON_SRC, ls.LD_SHADOW_SRC))
    assert _defined_functions(ls.LD_SOFT_SHADOW_SRC) == {"ld_soft_tan_sigma", "ld_soft_far", "ld_soft_blockers",
                                                          "ld_soft_pcf", "ld_soft_visibility", "ld_key_shadow_soft"}
    assert not set(re_uniforms(ls.LD_SOFT_SHADOW_SRC))
    assert re_uniforms(ls.LD_SOFT_SHADOW_DEPTH_SRC) == ["u_ld_shadow_depth"]
    assert len(ls.SOFT_SHADOW_SEARCH_TAPS) == len(ls.SOFT_SHADOW_PCF_TAPS) == ls.SOFT_SHADOW_TAPS


def re_uniforms(src: str) -> list[str]:
    return re.findall(r"^uniform \w+ (\w+)", src, flags=re.M)


def test_flat_off_keeps_every_pin_and_the_flat_variant_reads_the_face_normals():
    """Flat (the display mode in the room): `flat=False` = the sources before it; the `FLAT` variant takes the
    polygon's Newell normal from the face data (no triangulation diagonal) before the normal's derivatives."""
    from viewport.lookdev_pass import LookdevPass

    assert skin_sources_digest(flat=False) == (12, PINNED_SKIN_SOURCES_SHA256)
    assert skin_sources_digest(shadow=True, flat=False) == (12, PINNED_S1_SKIN_SOURCES_SHA256)
    fragment = ls.skin_sources({"position": 0, "normal": 1}, False, True, flat=True)[2][0]
    assert "#define FLAT 1" in fragment
    assert fragment.index("texelFetch(u_ld_face_normals") < fragment.index("vec3 dndx = dFdx(n);")
    plain = ls.skin_sources({"position": 0, "normal": 1}, False, True)[2][0]
    assert "u_ld_face_normals" not in plain
    # the key: unchanged without flat, one more value after the full key with it (key[8] stays the cube)
    assert LookdevPass.program_key(False, True) == LookdevPass.program_key(False, True, flat=False)
    key = LookdevPass.program_key(False, True, cube_env=True, flat=True)
    assert len(key) == 15 and key[8] and key[-1]


def test_the_skin_lobe_is_the_discs_and_the_eye_keeps_alpha_plus_size():
    """AD-040 §15.15: every skin fragment source holds the disc's `ld_lobe` once and never LD-2's; the shared library
    (`LD_COMMON_SRC`, the eye's) keeps alpha + size (the eye pins in `test_gl_eye_pass.py` hold)."""
    import itertools

    assert ls.LD_LOBE_ALPHA_SIZE_SRC in ls.LD_COMMON_SRC and ls.LD_LOBE_DISC_SRC not in ls.LD_COMMON_SRC
    assert ls.LD_COMMON_SKIN_SRC == ls.LD_COMMON_SRC.replace(ls.LD_LOBE_ALPHA_SIZE_SRC, ls.LD_LOBE_DISC_SRC)
    for albedo, env, shadow, dual in itertools.product((False, True), repeat=4):
        fs = ls.skin_sources({"position": 0, "normal": 1}, albedo, env, shadow, dual)[2][0]
        assert fs.count(ls.LD_LOBE_DISC_SRC) == 1 and ls.LD_LOBE_ALPHA_SIZE_SRC not in fs
