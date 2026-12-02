"""The GL side of the occlusion study (2026-12-02): everything that touches the app, patched *inside this process only*.
Nothing in `src/` changes; the scene file is only read.

- **Shader patch** (`Patch`, `install`): the skin fragment (`viewport.lookdev_pass.skin_sources`) and the eye's LOOKDEV
  shell fragment (`viewport.eye_shaders.shell_sources`) get
  - `linear`: `lookdev_output` writes exposure x colour (no tone curve, no encode) into the RGBA32F capture - every
    image is tone-mapped in NumPy with production's twin, and per-term images add up;
  - G-buffer modes (`gbuffer`): "pos" = world position, "nrm" = shading normal (skin: `n` after the normal map and the
    front-face flip; eye: the eyeball's normal, the one its key lookup uses), "mat" = the skin's wrap (rgb) and
    `gl_PrimitiveID`; alpha 1 = skin, 2 = eye;
  - `nolift`: the key's wrap excess takes the plain lookup (`vis_wrap = vis`) instead of the lifted one (AD-039 §16.7,
    with S9 `vis_soft.y`): the image „ohne Key-Anhebung“;
  - `back`: the S4 backscatter's factor (0 = off; the term is split by difference).
  Every edit asserts its anchor (a production change fails loudly instead of comparing the wrong shader).
- **Term masks** (`set_mask`): `lookdev_optics.frame_uniforms` (the one frame dict both passes read) is wrapped and
  scales the key / fill / rim colours (also the eye's `u_key_color` / `u_fill_color`) and the environment intensity
  (SH9 diffuse and the cube / analytic reflection together). No recompile per term.
- **Capture** (`Capture.render`): `Viewport._render_meshes` with `_capturing` set - the meshes only (no overlays, no
  likeness gate), no stored frame, no refinement - into an RGBA32F + depth FBO.
- **Depth maps** (`DepthMaps`): a private `KeyShadow` (2048², production's depth pass, polygon offset and casters: the
  skins and the shrunk eyeballs the pass used in the last frame) rendered for any direction and read back as a NumPy
  array; `visibility(points, normals, direction)` is a hard lookup (one bilinear-compare fetch, the normal offset of
  1.5 texels sideways plus `lift` texels outward).
"""

from __future__ import annotations

import ctypes
import re
from dataclasses import dataclass, replace

import numpy as np

ANCHOR_OUTPUT = "vec3 lookdev_output(vec3 c) { return srgb_encode(ld_tone(max(c, 0.0) * u_ld_exposure)); }"
LINEAR_OUTPUT = "vec3 lookdev_output(vec3 c) { return max(c, 0.0) * u_ld_exposure; }"
ANCHOR_FINAL = "out_color = vec4(lookdev_output(colour), 1.0);"
ANCHOR_BACK = "colour += u_backscatter * back * "
VIS_WRAP = re.compile(r"float vis_wrap = [^;]*;")
GBUFFER_SKIN = {"pos": "out_color = vec4(v_world_pos, 1.0);", "nrm": "out_color = vec4(n, 1.0);",
                "mat": "out_color = vec4(u_wrap, float(gl_PrimitiveID));"}
GBUFFER_EYE = {"pos": "out_color = vec4(v_world_pos, 2.0);", "nrm": "out_color = vec4(to_world(normalize(p)), 2.0);",
               "mat": "out_color = vec4(0.0, 0.0, 0.0, float(gl_PrimitiveID));"}


@dataclass(frozen=True)
class Patch:
    gbuffer: str | None = None
    nolift: bool = False
    back: float = 1.0


CURRENT = Patch()
#: (key, fill, rim, environment) factors on the frame dict
MASK = (1.0, 1.0, 1.0, 1.0)


def _replace(text: str, old: str, new: str, count: int | None = None) -> str:
    found = text.count(old)
    if found == 0 or (count is not None and found != count):
        raise AssertionError(f"anchor found {found}x (want {count or '>= 1'}): {old[:70]!r}")
    return text.replace(old, new)


def patch_skin(fragment: str, p: Patch) -> str:
    out = _replace(fragment, ANCHOR_OUTPUT, LINEAR_OUTPUT, 1)
    out = _replace(out, ANCHOR_BACK, f"colour += {float(p.back)!r} * u_backscatter * back * ", 1)
    if p.nolift:
        if "#define SHADOW 1" in out:
            found = len(VIS_WRAP.findall(out))
            if found == 0:
                raise AssertionError("anchor 'float vis_wrap = ...;' not found")
            out = VIS_WRAP.sub("float vis_wrap = vis;", out)
    if p.gbuffer is not None:
        out = _replace(out, ANCHOR_FINAL, GBUFFER_SKIN[p.gbuffer], 1)
    return out


def patch_eye(fragment: str, p: Patch) -> str:
    if ANCHOR_OUTPUT not in fragment:  # not the LOOKDEV variant (the Worklight eye): untouched
        return fragment
    out = _replace(fragment, ANCHOR_OUTPUT, LINEAR_OUTPUT, 1)
    if p.gbuffer is not None:
        out = _replace(out, ANCHOR_FINAL, GBUFFER_EYE[p.gbuffer], 1)
    return out


_ORIGINAL: dict = {}


def install() -> None:
    """From now on the skin and the LookDev eye programs compile `CURRENT`'s patch, the frame dict carries `MASK`, the
    LookDev pass's key map records its casters (`last_casters`). `use(app, patch)` switches the patch."""
    from viewport import eye_shaders, lookdev_optics, lookdev_pass, lookdev_shadow

    if _ORIGINAL:
        return
    _ORIGINAL["skin"] = lookdev_pass.skin_sources
    _ORIGINAL["eye"] = eye_shaders.shell_sources
    _ORIGINAL["frame"] = lookdev_optics.frame_uniforms
    _ORIGINAL["update"] = lookdev_shadow.KeyShadow.update

    def skin(locations, *key, **kw):
        return [(patch_skin(src, CURRENT) if kind == "fragment" else src, kind)
                for src, kind in _ORIGINAL["skin"](locations, *key, **kw)]

    def eye(locations, *args, **kw):
        return [(patch_eye(src, CURRENT) if kind == "fragment" else src, kind)
                for src, kind in _ORIGINAL["eye"](locations, *args, **kw)]

    def frame(state, camera=None):
        values = _ORIGINAL["frame"](state, camera)
        k, f, r, e = MASK
        colours = [tuple(c * m for c in col) for col, m in zip(values["u_ld_light_color"], (k, f, r))]
        values = dict(values, u_ld_light_color=colours, u_ld_env_intensity=values["u_ld_env_intensity"] * e,
                      u_key_color=tuple(c * k for c in values["u_key_color"]),
                      u_fill_color=tuple(c * f for c in values["u_fill_color"]))
        return values

    def update(self, casters, key_dir, key_size=0.0, defer=0, eyes=()):
        if not getattr(self, "_occ_private", False):
            LAST_CASTERS[:] = [list(casters), list(eyes)]
        return _ORIGINAL["update"](self, casters, key_dir, key_size, defer, eyes=eyes)

    lookdev_pass.skin_sources = skin
    eye_shaders.shell_sources = eye
    lookdev_optics.frame_uniforms = frame
    lookdev_shadow.KeyShadow.update = update


LAST_CASTERS: list = [[], []]


def uninstall() -> None:
    from viewport import eye_shaders, lookdev_optics, lookdev_pass, lookdev_shadow

    if not _ORIGINAL:
        return
    lookdev_pass.skin_sources = _ORIGINAL.pop("skin")
    eye_shaders.shell_sources = _ORIGINAL.pop("eye")
    lookdev_optics.frame_uniforms = _ORIGINAL.pop("frame")
    lookdev_shadow.KeyShadow.update = _ORIGINAL.pop("update")


def reset_programs(app) -> None:
    """Drop the cached skin and eye programs (the next frame compiles the installed patch)."""
    vp = app.viewport
    for programs in (vp.lookdev_pass.programs, vp.eye_pass.programs):
        for program in programs.values():
            try:
                program.delete()
            except Exception:  # noqa: BLE001 - a program already gone
                pass
        programs.clear()


def use(app, patch: Patch) -> None:
    global CURRENT
    if patch != CURRENT:
        CURRENT = patch
        reset_programs(app)


def set_mask(key: float = 1.0, fill: float = 1.0, rim: float = 1.0, env: float = 1.0) -> None:
    global MASK
    MASK = (float(key), float(fill), float(rim), float(env))


# -- the app -----------------------------------------------------------------------------------------------------------

def build_app(scene_path, size=(1024, 768)):
    """The app as `main.py` builds it, the scene loaded with its view state (`load_scene`: camera, studio, effects,
    SubD), the SubD cage lines off (this process only)."""
    import pyglet

    import main as src_main
    from mirai.application import Application
    from mirai.subdivision.gl_lines import GLSubdLineOverlay

    window = pyglet.window.Window(width=size[0], height=size[1], visible=False)
    GLSubdLineOverlay.draw = lambda self, camera_uniforms, layers=None: None
    app = Application()
    app.set_viewport_size(*size)
    app.load_scene("file", scene_path=str(scene_path), **src_main.GL_TYPES)
    app.set_viewport_size(*size)
    app.update_viewport(0.0)
    return window, app


class Capture:
    """An RGBA32F + depth FBO: `render(window, app)` -> (rgba (h, w, 4) float64, object mask (h, w)), row 0 = top."""

    def __init__(self, size):
        from pyglet import gl

        self.size = tuple(size)
        w, h = self.size
        self.fbo, self.tex, self.depth = gl.GLuint(), gl.GLuint(), gl.GLuint()
        gl.glGenTextures(1, ctypes.byref(self.tex))
        gl.glBindTexture(gl.GL_TEXTURE_2D, self.tex)
        gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA32F, w, h, 0, gl.GL_RGBA, gl.GL_FLOAT, None)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MIN_FILTER, gl.GL_NEAREST)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MAG_FILTER, gl.GL_NEAREST)
        gl.glGenRenderbuffers(1, ctypes.byref(self.depth))
        gl.glBindRenderbuffer(gl.GL_RENDERBUFFER, self.depth)
        gl.glRenderbufferStorage(gl.GL_RENDERBUFFER, gl.GL_DEPTH24_STENCIL8, w, h)
        gl.glGenFramebuffers(1, ctypes.byref(self.fbo))
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, self.fbo)
        gl.glFramebufferTexture2D(gl.GL_FRAMEBUFFER, gl.GL_COLOR_ATTACHMENT0, gl.GL_TEXTURE_2D, self.tex, 0)
        gl.glFramebufferRenderbuffer(gl.GL_FRAMEBUFFER, gl.GL_DEPTH_STENCIL_ATTACHMENT, gl.GL_RENDERBUFFER, self.depth)
        assert gl.glCheckFramebufferStatus(gl.GL_FRAMEBUFFER) == gl.GL_FRAMEBUFFER_COMPLETE
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)

    def render(self, window, app):
        from pyglet import gl

        w, h = self.size
        window.switch_to()
        app.update_viewport(0.0)
        vp = app.viewport
        vp._lookdev_frame_cache = None  # the mask is not part of its key
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, self.fbo)
        gl.glViewport(0, 0, w, h)
        gl.glClearColor(0.0, 0.0, 0.0, 0.0)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT | gl.GL_STENCIL_BUFFER_BIT)
        vp._capturing = True  # meshes only: no stored frame, no refinement, no overlays
        try:
            vp._render_meshes()
        finally:
            vp._capturing = False
        gl.glFinish()
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, self.fbo)
        rgba = (gl.GLfloat * (w * h * 4))()
        depth = (gl.GLfloat * (w * h))()
        gl.glPixelStorei(gl.GL_PACK_ALIGNMENT, 1)
        gl.glReadPixels(0, 0, w, h, gl.GL_RGBA, gl.GL_FLOAT, rgba)
        gl.glReadPixels(0, 0, w, h, gl.GL_DEPTH_COMPONENT, gl.GL_FLOAT, depth)
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
        img = np.frombuffer(rgba, np.float32).reshape(h, w, 4)[::-1].astype(np.float64)
        mask = np.frombuffer(depth, np.float32).reshape(h, w)[::-1] < 1.0
        return img, mask

    def release(self) -> None:
        from pyglet import gl

        gl.glDeleteFramebuffers(1, ctypes.byref(self.fbo))
        gl.glDeleteRenderbuffers(1, ctypes.byref(self.depth))
        gl.glDeleteTextures(1, ctypes.byref(self.tex))


def settle(window, app, capture, frames: int = 60) -> None:
    for _ in range(frames):
        app.update_viewport(0.0)
        if not app.lookdev.preparing:
            capture.render(window, app)
            return
        capture.render(window, app)
    raise RuntimeError("LookDev kept preparing")


def prepare(window, app, capture) -> None:
    """The room as Manu saved it, with a fixed tier (Hoch, no idle refinement: Auto steps down in llvmpipe)."""
    app.open_lookdev()
    settle(window, app, capture)
    app.set_lookdev_quality(tier="hoch", refine=False)
    settle(window, app, capture)


def render(window, app, capture, patch: Patch | None = None, mask=(1.0, 1.0, 1.0, 1.0)):
    """One linear image (or G-buffer) under `patch` and the term `mask` (key, fill, rim, environment)."""
    if patch is not None:
        use(app, patch)
    set_mask(*mask)
    try:
        capture.render(window, app)  # compiles a new patch; the map is up to date
        return capture.render(window, app)
    finally:
        set_mask()


# -- the depth maps ----------------------------------------------------------------------------------------------------

class DepthMaps:
    """Hard depth maps from any direction over the casters of the pass's last frame (`LAST_CASTERS`)."""

    def __init__(self, size: int = 2048) -> None:
        from viewport.lookdev_shadow import KeyShadow

        self.shadow = KeyShadow(size=size)
        self.shadow._occ_private = True
        self.size = int(size)
        self.casters, self.eyes = list(LAST_CASTERS[0]), list(LAST_CASTERS[1])

    @property
    def radius(self) -> float:
        return float(self.shadow._sphere[1])

    @property
    def texel(self) -> float:
        return 2.0 * self.radius / self.size

    def render(self, direction, empty: bool = False) -> tuple[np.ndarray, list]:
        """(depth (size, size) row 0 = v 0, column-major view-projection) for the world `direction` toward the light.
        `empty`: a map without any caster in it (every texel at the far plane, 1.0) over the same frustum - the
        „zero occluders“ check."""
        from pyglet import gl

        from viewport import lookdev_optics as lo
        from viewport.lookdev_shaders import SHADOW_UNIT

        if empty:
            centre, radius = self.shadow.frustum(self.shadow._drawable(self.casters, self.eyes))
            vp = lo.shadow_view_projection(tuple(float(c) for c in direction), centre, radius)
            return np.ones((self.size, self.size), np.float32), vp
        self.shadow._key = None  # always render
        ok = self.shadow.update(self.casters, tuple(float(c) for c in direction), 0.0, 0, eyes=self.eyes)
        if not ok:
            raise RuntimeError("the depth map did not render")
        tex = self.shadow._targets[self.shadow._current][0]
        buf = (gl.GLfloat * (self.size * self.size))()
        active, bound = gl.GLint(), gl.GLint()
        gl.glGetIntegerv(gl.GL_ACTIVE_TEXTURE, ctypes.byref(active))
        gl.glActiveTexture(gl.GL_TEXTURE0 + SHADOW_UNIT)
        gl.glGetIntegerv(gl.GL_TEXTURE_BINDING_2D, ctypes.byref(bound))
        gl.glBindTexture(gl.GL_TEXTURE_2D, tex)
        gl.glPixelStorei(gl.GL_PACK_ALIGNMENT, 1)
        gl.glGetTexImage(gl.GL_TEXTURE_2D, 0, gl.GL_DEPTH_COMPONENT, gl.GL_FLOAT, buf)
        gl.glBindTexture(gl.GL_TEXTURE_2D, bound.value)
        gl.glActiveTexture(active.value)
        depth = np.frombuffer(buf, np.float32).reshape(self.size, self.size).copy()
        return depth, list(self.shadow._vp)

    def release(self) -> None:
        self.shadow.release()


def visibility(depth: np.ndarray, vp, points, normals, direction, texel: float, offset: float = 1.5,
               lift: float = 2.0, bias: float = 0.0005) -> np.ndarray:
    """Hard visibility (0..1, one bilinear-compare fetch) of `points` (n, 3) toward `direction` in the map `depth`:
    the point moved `offset` texels along its normal projected off the direction (production's normal offset) and
    `lift` texels along the normal itself; outside the map = lit."""
    from viewport.lookdev_optics import compare_bilinear

    d = np.asarray(direction, dtype=np.float64)
    n = np.asarray(normals, dtype=np.float64)
    side = n - d * np.sum(n * d, axis=-1, keepdims=True)
    p = np.asarray(points, dtype=np.float64) + (side * offset + n * lift) * texel
    m = np.asarray(vp, dtype=np.float64).reshape(4, 4).T
    sp = (p @ m[:3, :3].T + m[:3, 3]) * 0.5 + 0.5
    inside = np.all((sp >= 0.0) & (sp <= 1.0), axis=-1)
    vis = compare_bilinear(depth, sp[:, :2], np.clip(sp[:, 2] - bias, 0.0, 1.0))
    return np.where(inside, vis, 1.0)


# -- the evaluated surfaces (candidate a) ------------------------------------------------------------------------------

@dataclass
class Surface:
    """One drawn object's evaluated triangles in the world: `positions` (v, 3), `normals` (v, 3, area-weighted),
    `triangles` (t, 3) vertex rows per `gl_PrimitiveID` (-1 for a dead slot), `eye`."""

    name: str
    positions: np.ndarray
    normals: np.ndarray
    triangles: np.ndarray
    eye: bool = False


def surfaces(app) -> list[Surface]:
    """The drawn render meshes as the LookDev pass draws them: the edit object's displayed surface (the SubD level as
    shown), the entries (their surface where one is drawn) and the eyes (the eye pass draws the entry's mesh)."""
    from viewport.lookdev_shadow import _model

    vp = app.viewport
    out = []
    drawn = vp.render_mesh if vp.surface_render_mesh is None else vp.surface_render_mesh
    entries = [(app.scene.edit_object.name, drawn, False)]
    for key, rm in vp.object_entries.items():
        obj = app.scene.objects[key]
        if obj.hidden:
            continue
        rm = vp.entry_surface_render_meshes.get(key, rm)
        entries.append((obj.name, rm, obj.eye is not None))
    for name, rm, eye in entries:
        model = np.asarray(_model(rm), dtype=np.float64).reshape(4, 4).T
        tris = rm._triangle_indices
        vids = rm.mesh.all_vertex_ids()
        row = {v: i for i, v in enumerate(vids)}
        local = np.array([rm.mesh.vertex_position(v) for v in vids], dtype=np.float64)
        pos = local @ model[:3, :3].T + model[:3, 3]
        idx = np.array([[row[v] for v in t] if t is not None else [-1, -1, -1] for t in tris], dtype=np.int64)
        live = idx[:, 0] >= 0
        a, b, c = (pos[idx[live, k]] for k in range(3))
        fn = np.cross(b - a, c - a)
        nrm = np.zeros_like(pos)
        for k in range(3):
            np.add.at(nrm, idx[live, k], fn)
        nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-20)
        out.append(Surface(name, pos, nrm, idx, eye))
    return out


def gl_state_ok() -> bool:
    from pyglet import gl

    return gl.glGetError() == 0


__all__ = ["Patch", "install", "uninstall", "use", "set_mask", "build_app", "Capture", "prepare", "render",
           "DepthMaps", "visibility", "surfaces", "Surface", "replace"]
