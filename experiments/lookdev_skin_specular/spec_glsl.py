"""The skin program's in-process patch of the skin-specular study: the key's specular term (light 0, in
`ld_specular_dual` and in the key's shadow block) goes through `xs_key_spec`, whose form a uniform picks per draw - so one
compiled program draws every variant, and the shadow / diffuse / fill / rim / environment code stays production's.
Nothing in `src/` changes; every anchor is asserted, so a production change fails loudly.

`u_xs_mode`:
- 0 `point`   production Stage 3: the sample's own direction (`u_ld_light_dir[0]`, size 0); with `u_xs_m` > 1 or
              `u_xs_widen` > 0 the same call over `u_xs_dirs[0..m)` with each lobe's alpha widened in quadrature by
              `u_xs_widen` (B split, D cell, B+D) - the colour is the sample's (x 2 / (1 + cos sigma)), as production;
- 1 `rp`      representative point on the whole disc (Karis 2013, alpha + c tan sigma, (alpha/alpha')^2), colour / scale;
- 2 `lobe`    the interactive frame's widened lobe (`ld_lobe`, alpha + size around the central key), colour / scale.
In every mode the key's specular is multiplied by the render's own visibility exactly as production does (the shadow
block subtracts (1 - vis) x the same term).

`u_xs_specout` 1: the pixel is the key's specular x visibility only (linear, before exposure) - the isolated highlight.
`u_xs_rnoise` 1: the roughness times a test-only irregular world-space noise (0.55..1.45, blotches at `u_xs_rfreq`).
"""

from __future__ import annotations

MAX_DIRS = 8

ANCHOR_SPEC_DUAL = "vec3 ld_specular_dual(vec3 n, vec3 v, float roughness, float f0) {"
ANCHOR_LOOP = "        c += u_ld_light_color[i] * ld_direct_dual(n, v, u_ld_light_dir[i], roughness, u_ld_light_size[i], f0);"
LOOP = ("        c += u_ld_light_color[i] * (i == 0 ? xs_key_spec(n, v, roughness, f0)"
        " : ld_direct_dual(n, v, u_ld_light_dir[i], roughness, u_ld_light_size[i], f0));")
ANCHOR_SHADOW_SPEC = "(1.0 - vis) * ld_direct_dual(n, v, u_ld_light_dir[0], rough, u_ld_light_size[0], u_f0)"
SHADOW_SPEC = "(1.0 - vis) * xs_key_spec(n, v, rough, u_f0)"
ANCHOR_LAMBERT = "        vec3 lambert = vec3(max(ndl, 0.0));\n"
ANCHOR_OUT = "    out_color = vec4(lookdev_output(colour), 1.0);\n"
ANCHOR_ALPHA_PLAIN = "    float alpha = u_roughness * u_roughness;\n"
ANCHOR_ALPHA_MAP = "    float alpha = u_roughness * mix(1.0, texture(u_roughness_map, map_uv).r * u_roughness_map_scale, map_on);"

DECLARATIONS = f"""uniform int u_xs_mode;
uniform int u_xs_m;
uniform vec3 u_xs_dirs[{MAX_DIRS}];
uniform float u_xs_widen;
uniform vec3 u_xs_centre;
uniform float u_xs_sin;
uniform float u_xs_size;
uniform float u_xs_inv_scale;
uniform float u_xs_rp_c;
uniform float u_xs_specout;
uniform float u_xs_rnoise;
uniform float u_xs_rfreq;
float xs_vis = 1.0;
"""

LIBRARY = """// -- experiment lookdev_skin_specular (in-process only)
float xs_lobe_q(vec3 n, vec3 v, vec3 l, float r, float f0) {
    // one lobe, its alpha widened in quadrature by u_xs_widen (0: production's direct_specular)
    float a = max(r, MIN_DIRECT_ROUGHNESS);
    a *= a;
    return direct_specular(n, v, l, sqrt(sqrt(a * a + u_xs_widen * u_xs_widen)), f0);
}
float xs_dual_q(vec3 n, vec3 v, vec3 l, float roughness, float f0) {
    return mix(xs_lobe_q(n, v, l, roughness * LD_DUAL_SCALES.y, f0), xs_lobe_q(n, v, l, roughness * LD_DUAL_SCALES.x, f0),
               LD_DUAL_MIX);
}
float xs_rp_lobe(vec3 n, vec3 v, vec3 l, float r, float f0) {
    float a = max(r, MIN_DIRECT_ROUGHNESS);
    a *= a;
    float cs = sqrt(max(1.0 - u_xs_sin * u_xs_sin, 1e-6));
    float a2 = min(a + u_xs_rp_c * u_xs_sin / cs, 1.0);
    return direct_specular(n, v, l, sqrt(a), f0) * (a / a2) * (a / a2);
}
float xs_key_spec(vec3 n, vec3 v, float roughness, float f0) {
    if (u_xs_mode == 1) {
        vec3 r = reflect(-v, n);
        float cs = sqrt(max(1.0 - u_xs_sin * u_xs_sin, 0.0));
        float ct = dot(r, u_xs_centre);
        vec3 t = r - ct * u_xs_centre;
        float tl = length(t);
        vec3 l = ct >= cs ? r : (tl > 1e-6 ? cs * u_xs_centre + u_xs_sin * t / tl : u_xs_centre);
        return u_xs_inv_scale * mix(xs_rp_lobe(n, v, l, roughness * LD_DUAL_SCALES.y, f0),
                                    xs_rp_lobe(n, v, l, roughness * LD_DUAL_SCALES.x, f0), LD_DUAL_MIX);
    }
    if (u_xs_mode == 2) return u_xs_inv_scale * ld_direct_dual(n, v, u_xs_centre, roughness, u_xs_size, f0);
    if (u_xs_m <= 1 && u_xs_widen <= 0.0)
        return ld_direct_dual(n, v, u_ld_light_dir[0], roughness, u_ld_light_size[0], f0);
    float s = 0.0;
    for (int j = 0; j < XS_MAX_DIRS; ++j) {
        if (j >= u_xs_m) break;
        s += xs_dual_q(n, v, u_xs_dirs[j], roughness, f0);
    }
    return s / float(max(u_xs_m, 1));
}
float xs_hash(vec3 p) { return fract(sin(dot(p, vec3(127.1, 311.7, 74.7))) * 43758.5453); }
float xs_vnoise(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(xs_hash(i), xs_hash(i + vec3(1, 0, 0)), f.x), mix(xs_hash(i + vec3(0, 1, 0)), xs_hash(i + vec3(1, 1, 0)), f.x), f.y),
               mix(mix(xs_hash(i + vec3(0, 0, 1)), xs_hash(i + vec3(1, 0, 1)), f.x), mix(xs_hash(i + vec3(0, 1, 1)), xs_hash(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}
float xs_rmod(vec3 wp) {
    if (u_xs_rnoise < 0.5) return 1.0;
    vec3 p = wp * u_xs_rfreq;
    float g = 0.55 * xs_vnoise(p) + 0.3 * xs_vnoise(p * 2.31 + 7.1) + 0.15 * xs_vnoise(p * 5.17 + 3.3);
    return mix(0.55, 1.45, smoothstep(0.2, 0.8, g));
}
"""


def _replace(text: str, old: str, new: str, count: int | None = None) -> str:
    found = text.count(old)
    if found == 0 or (count is not None and found != count):
        raise RuntimeError(f"skin patch anchor found {found} times (expected {count or '>= 1'}): {old[:70]!r}")
    return text.replace(old, new)


def patch_fragment(fragment: str) -> str:
    if ANCHOR_SPEC_DUAL not in fragment:  # not the DUAL_LOBE program: the study always draws the dual lobe
        raise RuntimeError("the skin program has no dual lobe: turn „Doppel-Glanz“ on")
    first = fragment.index("\n") + 1
    out = fragment[:first] + f"#define XS_MAX_DIRS {MAX_DIRS}\n" + DECLARATIONS + fragment[first:]
    out = _replace(out, ANCHOR_SPEC_DUAL, LIBRARY + ANCHOR_SPEC_DUAL, 1)
    out = _replace(out, ANCHOR_LOOP, LOOP, 1)
    if "#define SHADOW 1" in out:
        out = _replace(out, ANCHOR_SHADOW_SPEC, SHADOW_SPEC, 1)
        out = _replace(out, ANCHOR_LAMBERT, ANCHOR_LAMBERT + "        xs_vis = vis;\n", 1)
    plain, mapped = out.count(ANCHOR_ALPHA_PLAIN), out.count(ANCHOR_ALPHA_MAP)
    if plain + mapped != 1:
        raise RuntimeError(f"roughness anchors: plain {plain}, map {mapped} (expected one of them once)")
    if plain:
        out = out.replace(ANCHOR_ALPHA_PLAIN, "    float alpha = u_roughness * xs_rmod(v_world_pos);\n    alpha *= alpha;\n")
    else:
        out = out.replace(ANCHOR_ALPHA_MAP, ANCHOR_ALPHA_MAP.replace("u_roughness *", "u_roughness * xs_rmod(v_world_pos) *"))
    out = _replace(out, ANCHOR_OUT, "    if (u_xs_specout > 0.5) colour = u_ld_light_color[0] * xs_key_spec(n, v, rough, u_f0)"
                                    " * xs_vis;\n" + ANCHOR_OUT, 1)
    return out


#: the values the next skin draws use (merged into the frame dict of every `LookdevPass.draw`)
state: dict = {}
_original: dict = {}


def defaults() -> dict:
    return {"u_xs_mode": 0, "u_xs_m": 1, "u_xs_dirs": [(0.0, 0.0, 1.0)] * MAX_DIRS, "u_xs_widen": 0.0,
            "u_xs_centre": (0.0, 0.0, 1.0), "u_xs_sin": 0.0, "u_xs_size": 0.0, "u_xs_inv_scale": 1.0,
            "u_xs_rp_c": 0.5, "u_xs_specout": 0.0, "u_xs_rnoise": 0.0, "u_xs_rfreq": 9.0}


def install(app) -> None:
    """Chain onto the skin sources the pass compiles now (after `compare.use`) and onto `LookdevPass.draw`."""
    from viewport import lookdev_pass

    if _original:
        return
    state.clear()
    state.update(defaults())
    _original["skin_sources"] = lookdev_pass.skin_sources
    _original["draw"] = lookdev_pass.LookdevPass.draw

    def skin_sources(*a, **kw):
        sources = _original["skin_sources"](*a, **kw)
        return [(patch_fragment(src) if kind == "fragment" else src, kind) for src, kind in sources]

    def draw(self, render_mesh, look, frame, *a, **kw):
        values = dict(frame)
        values.update(state)
        values["u_xs_dirs"] = [tuple(float(c) for c in d) for d in state["u_xs_dirs"]]
        return _original["draw"](self, render_mesh, look, values, *a, **kw)

    lookdev_pass.skin_sources = skin_sources
    lookdev_pass.LookdevPass.draw = draw
    reset_programs(app)


def uninstall(app=None) -> None:
    from viewport import lookdev_pass

    if _original:
        lookdev_pass.skin_sources = _original.pop("skin_sources")
        lookdev_pass.LookdevPass.draw = _original.pop("draw")
    if app is not None:
        reset_programs(app)


def reset_programs(app) -> None:
    programs = app.viewport.lookdev_pass.programs
    for program in programs.values():
        try:
            program.delete()
        except Exception:  # noqa: BLE001
            pass
    programs.clear()
