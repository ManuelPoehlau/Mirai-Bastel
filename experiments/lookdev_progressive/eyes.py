"""E-5 with visible eyes (AD-040 §15.12.4): the eye program's in-process patches and the region masks. Nothing in `src/`
changes; every patch lives in this process only and asserts its anchor, so a production change fails loudly.

Patches of the eye's shell fragment (`viewport.eye_shaders.shell_sources`, the name `EyePass` calls):
- **linear output** (always): `lookdev_output` writes exposure x colour, as `area_glsl`'s `linear` does for the skin, so
  the eye's pixels go through the same NumPy tone curve as the skin's (without it the eye would be tone-mapped twice);
- `u_x_nokey` (mask renders only): the key's reflections off - the cornea's / the film's key highlight
  (`key_reflection`) and the key's GGX term on the sclera (`ld_specular_vis`); the studio's reflections stay. The
  difference to the full render is where the key's highlight lies;
- `u_x_soft_centre` (variant `JKF<n>-mitte`, Q-LD3B-6): the eye look's soft highlight (`area_key`, I-8) keeps the
  central key's direction and frame in every sample, its radiance divided by the sample's intensity scale, while
  everything else moves with the sample. Without it (the default, §15.12.2) the soft highlight moves with the key.

The extra uniforms reach the program through `eye_pass.look_uniforms` (wrapped: every draw sets all of them, so a
value never lingers in a program from an earlier draw).

Regions (`regions`): the eye pass's `debug_kind` render (cornea branch: iris / pupil / limbus colours; sclera: yellow)
against the normal render separates skin from eye and cornea from sclera; the key's highlight (`highlight_mask`) splits
each into the highlight and the rest:
- `Haut` (skin), `Sklera` (without the highlight), `Iris` (the cornea's area without the highlight: iris, pupil, limbus
  seen through it), `Hornhaut-Reflex` (the key's highlight on the cornea), `Tränenfilm-Glanz` (the key's highlight on
  the wet sclera).
"""

from __future__ import annotations

import numpy as np

ANCHOR_OUTPUT = "vec3 lookdev_output(vec3 c) { return srgb_encode(ld_tone(max(c, 0.0) * u_ld_exposure)); }"
LINEAR_OUTPUT = "vec3 lookdev_output(vec3 c) { return max(c, 0.0) * u_ld_exposure; }"
ANCHOR_KEY_REFLECTION = "vec3 key_reflection(vec3 n, vec3 v, float roughness) {\n"
ANCHOR_SPECULAR_VIS = "(i == 0 ? ld_key_vis : 1.0)"
ANCHOR_AREA_KEY = "area_key(reflect(-v, n), u_key_dir, u_ld_key_up, u_ld_key_right, roughness)"
SOFT_CENTRE_AREA_KEY = ("area_key(reflect(-v, n), mix(u_key_dir, u_x_soft_dir, u_x_soft_centre), "
                        "mix(u_ld_key_up, u_x_soft_up, u_x_soft_centre), "
                        "mix(u_ld_key_right, u_x_soft_right, u_x_soft_centre), roughness)")
DECLARATIONS = ("uniform float u_x_nokey;\nuniform float u_x_soft_centre;\nuniform vec3 u_x_soft_dir;\n"
                "uniform vec3 u_x_soft_up;\nuniform vec3 u_x_soft_right;\n")

#: what the next eye draws use (`state["nokey"]`, `state["centre"]` = None or (dir, up, right, radiance scale))
state: dict = {"nokey": False, "centre": None}
_original: dict = {}


def _replace(text: str, old: str, new: str, count: int | None = None) -> str:
    found = text.count(old)
    if found == 0 or (count is not None and found != count):
        raise RuntimeError(f"eye patch anchor found {found} times (expected {count or '>= 1'}): {old[:70]!r}")
    return text.replace(old, new)


def patch_fragment(fragment: str) -> str:
    """The LOOKDEV shell fragment with the linear output and the experiment's uniforms; other fragments unchanged."""
    if ANCHOR_OUTPUT not in fragment:  # the Worklight variants: not drawn in the room
        return fragment
    first = fragment.index("\n") + 1
    if not fragment.startswith("#version"):
        raise RuntimeError("eye fragment does not start with #version")
    out = fragment[:first] + DECLARATIONS + fragment[first:]
    out = _replace(out, ANCHOR_OUTPUT, LINEAR_OUTPUT, 1)
    if ANCHOR_KEY_REFLECTION in out:  # LOOK: the eye has a look
        out = _replace(out, ANCHOR_KEY_REFLECTION, ANCHOR_KEY_REFLECTION + "    if (u_x_nokey > 0.5) return vec3(0.0);\n", 1)
        out = _replace(out, ANCHOR_AREA_KEY, SOFT_CENTRE_AREA_KEY)
    if ANCHOR_SPECULAR_VIS in out:
        out = _replace(out, ANCHOR_SPECULAR_VIS, "(i == 0 ? ld_key_vis * (1.0 - u_x_nokey) : 1.0)", 1)
    return out


def install(app) -> None:
    """Patch the eye's sources and `look_uniforms` in this process and drop the eye's cached programs."""
    from viewport import eye_pass, eye_shaders

    if _original:
        return
    _original["shell_sources"] = eye_shaders.shell_sources
    _original["look_uniforms"] = eye_pass.look_uniforms

    def shell_sources(*a, **kw):
        sources = _original["shell_sources"](*a, **kw)
        return [(patch_fragment(src) if kind == "fragment" else src, kind) for src, kind in sources]

    def look_uniforms(draw):
        values = _original["look_uniforms"](draw)
        centre = state["centre"]
        values["u_x_nokey"] = 1.0 if state["nokey"] else 0.0
        values["u_x_soft_centre"] = 0.0 if centre is None else 1.0
        d, up, right, scale = centre if centre is not None else ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0), 1.0)
        values.update({"u_x_soft_dir": tuple(d), "u_x_soft_up": tuple(up), "u_x_soft_right": tuple(right)})
        values["u_soft_radiance"] = values["u_soft_radiance"] * scale
        return values

    eye_shaders.shell_sources = shell_sources
    eye_pass.look_uniforms = look_uniforms
    reset_programs(app)


def uninstall(app=None) -> None:
    from viewport import eye_pass, eye_shaders

    if _original:
        eye_shaders.shell_sources = _original.pop("shell_sources")
        eye_pass.look_uniforms = _original.pop("look_uniforms")
    state.update(nokey=False, centre=None)
    if app is not None:
        reset_programs(app)


def reset_programs(app) -> None:
    programs = app.viewport.eye_pass.programs
    for program in programs.values():
        try:
            program.delete()
        except Exception:  # noqa: BLE001 - a program already gone
            pass
    programs.clear()


def invalidate_stored(app) -> None:
    """Drop the room's stored frame and accumulator (AD-040 §15.2): an in-process switch (a patch, `state`, the map-only
    key) is not in the frame's signature, so the room would show the frame of before."""
    passes = app.viewport._lookdev_pass
    for resource in (getattr(passes, "stored", None), getattr(passes, "accum", None)):
        if resource is not None and hasattr(resource, "invalidate"):
            resource.invalidate()


# -- regions -----------------------------------------------------------------------------------------------------------

REGIONS = ("Haut", "Sklera", "Iris", "Hornhaut-Reflex", "Tränenfilm-Glanz")
LUMA = np.array([0.2126, 0.7152, 0.0722])


def kinds(window, app, capture) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(skin, cornea area, sclera) pixel masks of the current view: the eye pass's `debug_kind` render against the
    normal one (the skin's pixels are bit-identical in both, an eye pixel carries its kind's flat colour)."""
    passes = app.viewport.eye_pass
    invalidate_stored(app)
    normal, mask = capture.render(window, app)
    passes.debug_kind = True
    try:
        invalidate_stored(app)
        capture.render(window, app)  # compiles
        invalidate_stored(app)
        debug, dmask = capture.render(window, app)
    finally:
        passes.debug_kind = False
        invalidate_stored(app)
    if not np.array_equal(mask, dmask):
        raise RuntimeError("the debug render covers other pixels than the normal one")
    eye = mask & np.any(debug != normal, axis=-1)
    yellow = eye & np.all(np.isclose(debug, (1.0, 1.0, 0.0)), axis=-1)
    if not eye.any():
        raise RuntimeError("no eye pixel in this view: are the eyes shown?")
    return mask & ~eye, eye & ~yellow, yellow


def highlight_mask(full8, nokey8, mask, threshold: float) -> np.ndarray:
    """Pixels where the key's reflections add more than `threshold` (display luminance 0..255)."""
    d = (full8.astype(np.float64) - nokey8.astype(np.float64)) @ LUMA
    return mask & (d > threshold)


def region_masks(skin, cornea, sclera, highlight) -> dict:
    return {"Haut": skin, "Sklera": sclera & ~highlight, "Iris": cornea & ~highlight,
            "Hornhaut-Reflex": cornea & highlight, "Tränenfilm-Glanz": sclera & highlight}


def region_metrics(img8, ref8, regions: dict) -> dict:
    """Per region: pixel count, mean absolute error, p99 of the absolute error, mean signed error (luminance, 0..255)."""
    d = (img8.astype(np.float64) - ref8.astype(np.float64)) @ LUMA
    out = {}
    for name, m in regions.items():
        v = d[m]
        out[name] = ({"n": int(m.sum()), "mae": float(np.mean(np.abs(v))), "p99": float(np.percentile(np.abs(v), 99)),
                      "mean": float(np.mean(v))} if v.size else {"n": 0, "mae": float("nan"), "p99": float("nan"),
                                                                 "mean": float("nan")})
    return out
