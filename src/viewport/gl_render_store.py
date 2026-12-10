"""GLRenderStore — production drawable `ResourceStore` (AD-018 §5, Option B).

Ships the real draw path `VIEWPORT_V02_ARCHITECTURE.md` §4.2 specifies
(`RenderMesh.render(camera)` "issue draw call") and Gate 5 deferred as a
scoping choice (`docs/archive/early_work_packages/WP-04_GATE_5_COMPLETION.md`): one real, persistent,
indexed `ShaderProgram.vertex_list_indexed(...)` per `RenderMesh` instance,
built from `RenderMesh`'s declared "mesh" attribute group
(`positions`/`normals` + `indices`, see
`render_mesh.MESH_GROUP_ATTRIBUTES`), with `camera_uniforms`/
`material_uniforms` applied as program uniforms at draw time.

Mechanics (deferred VertexList construction, in-place attribute-slice
patching, uniforms never touching the VertexList) are adapted from the
proven reference `experiments/viewport_draw_binding_spike/spike_gl_store.py`
(H1 CONFIRMED) - not copied wholesale (Promotion Boundary, AGENTS.md §7).
The one structural difference: the spike inferred "the structural trio has
been freshly allocated" from call order; this store is told explicitly, via
`declare_group()`/`begin_rebuild()`/`end_rebuild()` (AD-018 §5), which
resources form the group and when one rebuild cycle starts/ends - no
call-order inference left. `declare_uniform()` replaces the spike's
name-based `VERTEX_ATTR_NAMES`/uniform distinction with an explicit one.

Requires an active GL context at first `allocate()` (same constraint as
`PygletStore`, see its module docstring in `resource_store.py`). The
`ShaderProgram` is compiled lazily on first use (class-level, shared across
instances - one GL context), so importing this module has no GL-context
ordering requirement.

Scope-Grenze (VIEWPORT_V02_ARCHITECTURE.md §1 Non-Goal "kein eigener GPU
Resource Manager", AD-018 §5 binding constraint "not a general GPU
resource manager"): this store only assembles ONE declared group ("mesh")
into ONE combined `VertexList`; it is not a registry for an arbitrary
number of drawable groups, and `draw()` draws exactly that one group. A
future need for more than one drawable per `RenderMesh` is out of scope
here (see AD-018 §5 "Deliberately not decided here").
"""

from __future__ import annotations

import ctypes
from array import array

from .light_rig import PRESET_HEUTE, PRESETS, resolve
from .material import read_packet
from .resource_store import ResourceStore

VERTEX_SRC = """
#version 330 core
in vec3 position;
in vec3 normal;

uniform mat4 u_view;
uniform mat4 u_proj;
uniform mat4 u_model;

out vec3 v_normal;
out vec3 v_world_pos;

void main() {
    vec4 world = u_model * vec4(position, 1.0);
    gl_Position = u_proj * u_view * world;
    // AD-021 M2-1: rotation + uniform scale only (Q-4), so mat3(u_model) is a valid normal
    // matrix up to length; the fragment shader normalizes.
    v_normal = mat3(u_model) * normal;
    v_world_pos = world.xyz;
}
"""

# WP-06 B2b (AD-018 §7 addendum, E18): the selection face tint is gone
# (Artist REJECT); selection is drawn by `GLPointOverlay`. The unread
# `highlight_flag` attribute and its per-hover upload went with the follow-up
# cleanup (2026-11-11, audit `ARCHITECTURE_PERFORMANCE_AUDIT_2026-11-10.md` §I.3).
#
# Normals (AD-018 addendum 2026-10-15, B5a.1): the fragment looks up its face
# row via `gl_PrimitiveID` (= triangle number in index-buffer order; pyglet
# draws one VertexList with one glDrawElements, so the count starts at 0).
# Face data since O2 (AD-018 addendum 2026-11-11): per face row one texel of
# `u_face_normals` (Newell normal, corner count) and two of `u_face_corners`
# (the vertex slots of the first four corners; region tint). The corners'
# positions and normals come from the VertexList's own `position` / `normal`
# buffers, bound as R32F buffer textures (`u_positions`, `u_normals`; GL 3.3 has
# no RGB32F buffer texture, so three texels per vertex), at the VertexList's
# first vertex `u_vertex_base`. The values are the same float32 the old
# per-face copies held, and the arithmetic below is unchanged, so the image is
# the same pixel for pixel (`tests/test_gl_face_data_layout.py`).
# - Flat: the face's Newell normal - one normal per polygon, no triangulation
#   diagonal (Artist REJECT of per-triangle flat, 2026-09-27).
# - Smooth on a quad: the four corner normals blended bilinearly at the
#   fragment's patch coordinates (u, v), found by intersecting the pixel's
#   view ray (ortho: the parallel ray along the view axis, `u_proj[3][3] == 1`)
#   with the quad's bilinear patch. The patch does not depend on the
#   triangulation diagonal, and its edges are the mesh's straight edges, so
#   neighbouring quads agree along a shared edge (one plane per quad would
#   not: tried, it leaves seams on bent quads). Where the ray misses the patch
#   the fragment is projected onto the quad's plane instead.
#   Linear interpolation per triangle kinks along the diagonal, which made the
#   triangles visible in Smooth too (Manu, 2026-10-15). Triangles and n-gons
#   keep the interpolated vertex normal.
# Without face data (`u_has_face_data` 0) the old paths remain: flat from the
# screen derivative of the world position (computed outside any branch -
# dFdx/dFdy are undefined in non-uniform control flow; back faces are culled,
# so the cross product faces the camera), smooth from `v_normal`.
#
# Light (`light_rig.resolve`, promoted from the Shading Lab 2026-10-15):
# ambient + key + fill with wrap; preset "Heute" reproduces the old
# `mix(base * 0.35, base, N·L)` exactly (with the matte finish). Keep in sync with
# `light_rig.shade()`.
# Specular (2026-10-23, `material.py`): neutral Blinn-Phong on the key (and, separately and off by
# default, the fill), added on top of the diffuse colour; strength and exponent come from the
# material packet. Same normal as the diffuse term and a non-local viewer (V = view axis), so Flat
# keeps one colour per polygon and Smooth gets the bilinear quad normal's highlight.
FRAGMENT_SRC = """
#version 330 core
in vec3 v_normal;
in vec3 v_world_pos;

uniform mat4 u_view;
uniform mat4 u_proj;
uniform mat4 u_model;
uniform vec3 u_base_color;
uniform int u_flat;
uniform int u_region_tint;
uniform float u_alpha;
uniform int u_has_face_data;
uniform samplerBuffer u_face_normals;
uniform samplerBuffer u_face_corners;
uniform samplerBuffer u_triangle_faces;
uniform samplerBuffer u_positions;
uniform samplerBuffer u_normals;
uniform int u_vertex_base;

uniform vec3 u_key_dir;
uniform vec3 u_key_color;
uniform float u_key_wrap;
uniform vec3 u_fill_dir;
uniform vec3 u_fill_color;
uniform float u_fill_wrap;
uniform float u_ambient;
uniform float u_specular;
uniform float u_spec_exponent;
uniform float u_fill_specular;

#ifdef TEXTURED
// AD-026: the textured program (`TEXTURED_*_SRC`) - barycentrics from the geometry shader, the
// triangle's corner UVs by `gl_PrimitiveID` (3 texels per triangle), the image on its own unit.
in vec3 g_bary;
uniform sampler2D u_texture;
uniform samplerBuffer u_triangle_uvs;
#endif

out vec4 out_color;

const vec3 LUMA = vec3(0.2126, 0.7152, 0.0722);

const int CORNER_TEXELS = 2;

float cross2(vec2 a, vec2 b) { return a.x * b.y - a.y * b.x; }

float bilinear_u(vec2 h, vec2 e, vec2 f, vec2 g, float v) {
    vec2 den = e + g * v;
    return abs(den.x) > abs(den.y) ? (h.x - f.x * v) / den.x : (h.y - f.y * v) / den.y;
}

bool inside(vec2 uv) {
    return uv.x > -0.05 && uv.x < 1.05 && uv.y > -0.05 && uv.y < 1.05;
}

// (u, v) with p = a + u (b - a) + v (d - a) + u v (a - b + c - d), after Quilez; (-1, -1) if none.
vec2 inv_bilinear(vec2 p, vec2 a, vec2 b, vec2 c, vec2 d) {
    vec2 e = b - a;
    vec2 f = d - a;
    vec2 g = a - b + c - d;
    vec2 h = p - a;
    float k2 = cross2(g, f);
    float k1 = cross2(e, f) + cross2(h, g);
    float k0 = cross2(h, e);
    if (abs(k2) <= 1e-4 * abs(k1)) {
        if (k1 == 0.0) return vec2(-1.0);
        float v = -k0 / k1;
        return vec2(bilinear_u(h, e, f, g, v), v);
    }
    float w = k1 * k1 - 4.0 * k0 * k2;
    if (w < 0.0) return vec2(-1.0);
    w = sqrt(w);
    float v = (-k1 - w) * (0.5 / k2);
    vec2 uv = vec2(bilinear_u(h, e, f, g, v), v);
    if (inside(uv)) return uv;
    v = (-k1 + w) * (0.5 / k2);
    return vec2(bilinear_u(h, e, f, g, v), v);
}

// One vec3 of the VertexList's buffer `values` (three R32F texels per vertex) at vertex slot `slot`.
vec3 vertex_value(samplerBuffer values, int slot) {
    int i = (u_vertex_base + slot) * 3;
    return vec3(texelFetch(values, i).r, texelFetch(values, i + 1).r, texelFetch(values, i + 2).r);
}

ivec4 corner_slots(int face) { return ivec4(texelFetch(u_face_corners, face * CORNER_TEXELS) + 0.5); }

vec3 face_corner(int slot) { return (u_model * vec4(vertex_value(u_positions, slot), 1.0)).xyz; }

// Ray / bilinear patch P(u, v) = mix(mix(q00, q10, u), mix(q01, q11, u), v), after Reshetov,
// "Cool Patches" (Ray Tracing Gems II, ch. 8). Nearest hit with (u, v) in the patch (small
// tolerance), else (-1, -1).
vec2 ray_patch(vec3 o, vec3 d, vec3 q00, vec3 q10, vec3 q11, vec3 q01) {
    vec3 e10 = q10 - q00;
    vec3 e11 = q11 - q10;
    vec3 e00 = q01 - q00;
    vec3 qn = cross(e10, q01 - q11);
    q00 -= o;
    q10 -= o;
    float a = dot(cross(q00, d), e00);
    float c = dot(qn, d);
    float b = dot(cross(q10, d), e11) - (a + c);
    float det = b * b - 4.0 * a * c;
    if (det < 0.0) return vec2(-1.0);
    det = sqrt(det);
    float u1;
    float u2;
    if (abs(c) < 1e-12 * max(abs(a), abs(b))) {
        if (b == 0.0) return vec2(-1.0);
        u1 = -a / b;
        u2 = -1.0;
    } else {
        u1 = 0.5 * (-b - (b < 0.0 ? -det : det));
        u2 = a / u1;
        u1 /= c;
    }
    float best_t = 3.4e38;
    vec2 best = vec2(-1.0);
    for (int i = 0; i < 2; ++i) {
        float u = i == 0 ? u1 : u2;
        if (u < -1e-3 || u > 1.0 + 1e-3) continue;
        vec3 pa = mix(q00, q10, u);
        vec3 pb = mix(e00, e11, u);
        vec3 n = cross(d, pb);
        float nn = dot(n, n);
        if (nn <= 0.0) continue;
        n = cross(n, pa);
        float t = dot(n, pb) / nn;
        float v = dot(n, d) / nn;
        if (t > 0.0 && t < best_t && v > -1e-3 && v < 1.0 + 1e-3) {
            best_t = t;
            best = vec2(u, v);
        }
    }
    return best;
}

// Fallback where the ray misses the patch (grazing views of strongly bent quads): the fragment
// projected onto the quad's plane, mapped back with the inverse bilinear map. The projection is
// affine, so it stays continuous across the quad's edges and its diagonal.
vec2 projected_uv(vec3 n, vec3 p0, vec3 p1, vec3 p2, vec3 p3) {
    vec3 ax = (p1 - p0) + (p2 - p3);
    ax -= n * dot(ax, n);
    if (dot(ax, ax) < 1e-20) return vec2(-1.0);
    ax = normalize(ax);
    vec3 ay = cross(n, ax);
    vec3 p = v_world_pos - p0;
    return inv_bilinear(
        vec2(dot(p, ax), dot(p, ay)), vec2(0.0),
        vec2(dot(p1 - p0, ax), dot(p1 - p0, ay)),
        vec2(dot(p2 - p0, ax), dot(p2 - p0, ay)),
        vec2(dot(p3 - p0, ax), dot(p3 - p0, ay)));
}

vec3 quad_normal(int face, vec3 face_n, vec3 fallback) {
    ivec4 s = corner_slots(face);
    vec3 p0 = face_corner(s.x);
    vec3 p1 = face_corner(s.y);
    vec3 p2 = face_corner(s.z);
    vec3 p3 = face_corner(s.w);
    vec3 eye = -transpose(mat3(u_view)) * u_view[3].xyz;
    vec3 ray_o = eye;
    vec3 ray_d = normalize(v_world_pos - eye);
    if (u_proj[3][3] == 1.0) {
        // Ortho (WP Ortho / Views): parallel rays along the view direction; the origin is the
        // fragment pushed back in front of the patch (any point on the ray serves the patch test).
        ray_d = normalize(transpose(mat3(u_view)) * vec3(0.0, 0.0, -1.0));
        ray_o = v_world_pos - ray_d * (length(p2 - p0) + length(p3 - p1) + 1.0);
    }
    vec2 uv = ray_patch(ray_o, ray_d, p0, p1, p2, p3);
    if (uv.x < 0.0 && uv.y < 0.0) {
        uv = projected_uv(normalize(mat3(u_model) * face_n), p0, p1, p2, p3);
        if (!inside(uv)) return fallback;
    }
    uv = clamp(uv, 0.0, 1.0);
    vec3 n0 = vertex_value(u_normals, s.x);
    vec3 n1 = vertex_value(u_normals, s.y);
    vec3 n2 = vertex_value(u_normals, s.z);
    vec3 n3 = vertex_value(u_normals, s.w);
    vec3 n = mix(mix(n0, n1, uv.x), mix(n3, n2, uv.x), uv.y);
    if (dot(n, n) < 1e-20) return fallback;
    return normalize(mat3(u_model) * n);
}

float wrap_light(float ndl, float w) { return max((ndl + w) / (1.0 + w), 0.0); }

// `material.specular_term`: no highlight on the side facing away from the light.
float blinn_phong(vec3 n, vec3 l, vec3 v, float e) {
    if (dot(n, l) <= 0.0) return 0.0;
    return pow(max(dot(n, normalize(l + v)), 0.0), e);
}

void main() {
    vec3 screen_flat_n = normalize(cross(dFdx(v_world_pos), dFdy(v_world_pos)));
    vec3 n = normalize(v_normal);
    vec3 albedo = u_base_color;
#ifdef TEXTURED
    {
        int t = gl_PrimitiveID * 3;
        vec2 a = texelFetch(u_triangle_uvs, t).xy;
        if (a.x > -1.0e29) {
            vec2 uv = a * g_bary.x + texelFetch(u_triangle_uvs, t + 1).xy * g_bary.y
                    + texelFetch(u_triangle_uvs, t + 2).xy * g_bary.z;
            albedo = texture(u_texture, uv).rgb;
        }
    }
#endif
    if (u_has_face_data != 0) {
        int face = int(texelFetch(u_triangle_faces, gl_PrimitiveID).r + 0.5);
        vec4 head = texelFetch(u_face_normals, face);
        if (u_region_tint != 0) {
            // Saved regions: the colour is the second corner texel's rgb; black = no region.
            vec3 tint = texelFetch(u_face_corners, face * CORNER_TEXELS + 1).rgb;
            if (dot(tint, tint) > 0.0) albedo = mix(albedo, tint, 0.85);
        }
        vec3 face_n = normalize(head.xyz);
        if (u_flat != 0) {
            n = normalize(mat3(u_model) * face_n);
        } else if (head.w == 4.0) {
            n = quad_normal(face, face_n, n);
        }
    } else if (u_flat != 0) {
        n = screen_flat_n;
    }
    vec3 light = vec3(u_ambient)
               + u_key_color  * wrap_light(dot(n, u_key_dir),  u_key_wrap)
               + u_fill_color * wrap_light(dot(n, u_fill_dir), u_fill_wrap);
    vec3 shaded = albedo * light;
    if (u_specular > 0.0 || u_fill_specular > 0.0) {
        // Non-local viewer (the fixed-function default): V = the camera's view axis, so a Flat
        // polygon stays one colour and the highlight depends on the normal only.
        vec3 v = normalize(transpose(mat3(u_view)) * vec3(0.0, 0.0, 1.0));
        float spec = u_specular * dot(u_key_color, LUMA) * blinn_phong(n, u_key_dir, v, u_spec_exponent)
                   + u_fill_specular * dot(u_fill_color, LUMA) * blinn_phong(n, u_fill_dir, v, u_spec_exponent);
        shaded += vec3(spec);
    }
    out_color = vec4(shaded, u_alpha);
}
"""

# AD-026: the textured variant. Its vertex shader takes the plain program's attribute locations
# (`{position}` / `{normal}` are filled in from `GLRenderStore.program()`, as the GPU picker does), so
# it draws the store's one VertexList; the geometry shader adds per-corner barycentrics and passes
# `gl_PrimitiveID` through, so the fragment shader (FRAGMENT_SRC with `TEXTURED`) reads the face data
# and the triangle UVs by the same triangle number as the plain program.
TEXTURED_VERTEX_SRC = """
#version 330 core
layout(location = {position}) in vec3 position;
layout(location = {normal}) in vec3 normal;

uniform mat4 u_view;
uniform mat4 u_proj;
uniform mat4 u_model;

out vec3 t_normal;
out vec3 t_world_pos;

void main() {{
    vec4 world = u_model * vec4(position, 1.0);
    gl_Position = u_proj * u_view * world;
    t_normal = mat3(u_model) * normal;
    t_world_pos = world.xyz;
}}
"""

TEXTURED_GEOMETRY_SRC = """
#version 330 core
layout(triangles) in;
layout(triangle_strip, max_vertices = 3) out;

in vec3 t_normal[];
in vec3 t_world_pos[];

out vec3 v_normal;
out vec3 v_world_pos;
out vec3 g_bary;

void main() {
    for (int i = 0; i < 3; ++i) {
        gl_Position = gl_in[i].gl_Position;
        v_normal = t_normal[i];
        v_world_pos = t_world_pos[i];
        g_bary = vec3(i == 0 ? 1.0 : 0.0, i == 1 ? 1.0 : 0.0, i == 2 ? 1.0 : 0.0);
        gl_PrimitiveID = gl_PrimitiveIDIn;
        EmitVertex();
    }
    EndPrimitive();
}
"""

TEXTURED_FRAGMENT_SRC = FRAGMENT_SRC.replace("#version 330 core\n", "#version 330 core\n#define TEXTURED 1\n", 1)

DEFAULT_BASE_COLOR = (0.72, 0.75, 0.82)
_IDENTITY_4 = (1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0)
#: Light of a store nobody configured (labs, tests): "Heute", i.e. the pre-2026-10-15 look.
DEFAULT_LIGHT_UNIFORMS = resolve(PRESETS[PRESET_HEUTE])
LIGHT_UNIFORM_NAMES = tuple(DEFAULT_LIGHT_UNIFORMS)
#: Texture units of the face data; unit 0 stays free for pyglet's own textures (text, HUD).
_FACE_NORMALS_UNIT = 1
_TRIANGLE_FACES_UNIT = 2
#: AD-026: the triangle UVs (buffer texture) and the image (2D texture) of the textured program.
_TRIANGLE_UVS_UNIT = 3
_TEXTURE_UNIT = 4
#: O2 (AD-018 addendum 2026-11-11): the corner slots, and the VertexList's position / normal buffers as textures.
_FACE_CORNERS_UNIT = 5
_POSITIONS_UNIT = 6
_NORMALS_UNIT = 7
#: VertexList attribute -> (texture unit, sampler uniform) of the vertex buffers the fragment shader reads.
_VERTEX_TEXTURES = {"position": (_POSITIONS_UNIT, "u_positions"), "normal": (_NORMALS_UNIT, "u_normals")}
#: Dirty face-data ranges closer than this (floats; 1024 = 4 KiB) are uploaded as one.
_FACE_MERGE_GAP = 1024


def _write_floats(values: array, offset: int, data) -> None:
    """`data` (a list of numbers, or a contiguous float32 buffer such as a NumPy view - O3, AD-032) into the float32
    copy `values` at `offset`, growing it as needed. A buffer is copied byte for byte (the same float32 values the
    list path would round to)."""
    count = len(data)
    end = offset + count
    if len(values) < end:
        values.extend(array("f", bytes(4 * (end - len(values)))))
    if isinstance(data, (list, tuple)):
        values[offset:end] = array("f", data)
    else:
        memoryview(values).cast("B")[4 * offset:4 * end] = memoryview(data).cast("B")


def _register_sampler_buffer_uniform() -> None:
    """pyglet (2.1) has no setter for `samplerBuffer` uniforms and raises KeyError while
    introspecting the program. A sampler uniform is an int texture unit like `sampler2D`, so the
    face-data samplers reuse that entry (no-op once pyglet knows the type itself)."""
    from pyglet import gl
    from pyglet.graphics import shader

    shader._uniform_setters.setdefault(
        gl.GL_SAMPLER_BUFFER, shader._uniform_setters[gl.GL_SAMPLER_2D]
    )


def _build_program():
    """Compiles the shared `ShaderProgram`. Requires an active GL context."""
    import pyglet
    from pyglet.graphics.shader import Shader, ShaderProgram

    _register_sampler_buffer_uniform()

    vertex_shader = Shader(VERTEX_SRC, "vertex")
    fragment_shader = Shader(FRAGMENT_SRC, "fragment")
    return ShaderProgram(vertex_shader, fragment_shader)


def _build_textured_program(plain):
    """The textured variant (AD-026), on the plain program's attribute locations."""
    from pyglet.graphics.shader import Shader, ShaderProgram

    _register_sampler_buffer_uniform()
    attributes = plain.attributes
    source = TEXTURED_VERTEX_SRC.format(
        position=attributes["position"]["location"], normal=attributes["normal"]["location"]
    )
    return ShaderProgram(
        Shader(source, "vertex"),
        Shader(TEXTURED_GEOMETRY_SRC, "geometry"),
        Shader(TEXTURED_FRAGMENT_SRC, "fragment"),
    )


def load_texture(path: str):
    """The image at `path` as a mipmapped, repeating, linearly filtered GL texture (AD-026), or None
    when it cannot be read. Requires an active GL context; the caller caches."""
    import pyglet
    from pyglet import gl

    try:
        image = pyglet.image.load(path)
    except Exception as exc:  # pyglet raises its own decoder errors and OSError
        print(f"Texture {path!r} could not be loaded: {exc}")
        return None
    texture = image.get_texture()
    gl.glBindTexture(texture.target, texture.id)
    # pyglet's `get_mipmapped_texture` calls glGenerateMipmap without binding the texture first
    # (GL_INVALID_OPERATION on Mesa, 2026-10-29): bind, then generate; without mipmaps if it fails.
    try:
        gl.glGenerateMipmap(texture.target)
        min_filter = gl.GL_LINEAR_MIPMAP_LINEAR
    except gl.GLException:
        min_filter = gl.GL_LINEAR
    gl.glTexParameteri(texture.target, gl.GL_TEXTURE_MIN_FILTER, min_filter)
    gl.glTexParameteri(texture.target, gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR)
    gl.glTexParameteri(texture.target, gl.GL_TEXTURE_WRAP_S, gl.GL_REPEAT)
    gl.glTexParameteri(texture.target, gl.GL_TEXTURE_WRAP_T, gl.GL_REPEAT)
    gl.glBindTexture(texture.target, 0)
    return texture


def _upload_live(live) -> None:
    """Brings a `LiveTexture`'s GL copy up to date (AD-037 Phase 1c): the whole image on its first draw, else the boxes
    marked since, then the mipmaps by its policy. Requires an active GL context."""
    import ctypes

    from pyglet import gl

    full, boxes, mips = live.take()
    if live.gl_name is None:
        name = gl.GLuint()
        gl.glGenTextures(1, ctypes.byref(name))
        live.gl_name = int(name.value)
        full = True
        mips = live.mipmaps != "none"
    gl.glBindTexture(gl.GL_TEXTURE_2D, live.gl_name)
    gl.glPixelStorei(gl.GL_UNPACK_ALIGNMENT, 4)
    data = live.rgba.ctypes.data_as(ctypes.POINTER(gl.GLubyte))
    if full:
        gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA8, live.width, live.height, 0, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE,
                        data)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MIN_FILTER,
                           gl.GL_LINEAR if live.mipmaps == "none" else gl.GL_LINEAR_MIPMAP_LINEAR)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_WRAP_S, gl.GL_REPEAT)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_WRAP_T, gl.GL_REPEAT)
        live.uploads += 1
        live.uploaded_bytes += live.rgba.nbytes
    elif boxes:
        gl.glPixelStorei(gl.GL_UNPACK_ROW_LENGTH, live.width)
        for x0, y0, x1, y1 in boxes:
            gl.glPixelStorei(gl.GL_UNPACK_SKIP_PIXELS, x0)
            gl.glPixelStorei(gl.GL_UNPACK_SKIP_ROWS, y0)
            gl.glTexSubImage2D(gl.GL_TEXTURE_2D, 0, x0, y0, x1 - x0, y1 - y0, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, data)
            live.uploads += 1
            live.uploaded_bytes += (x1 - x0) * (y1 - y0) * 4
        gl.glPixelStorei(gl.GL_UNPACK_ROW_LENGTH, 0)
        gl.glPixelStorei(gl.GL_UNPACK_SKIP_PIXELS, 0)
        gl.glPixelStorei(gl.GL_UNPACK_SKIP_ROWS, 0)
    if mips and live.mipmaps != "none":
        gl.glGenerateMipmap(gl.GL_TEXTURE_2D)
    gl.glBindTexture(gl.GL_TEXTURE_2D, 0)


class GLRenderStore(ResourceStore):
    """Real pyglet/OpenGL backend: one indexed VertexList + uniform passthrough
    + `draw()`, driven by `RenderMesh`'s declared layout (AD-018 §5) instead
    of inferred call order."""

    _program = None  # lazily compiled, shared across instances (one GL context)
    _textured_program = None  # AD-026, the same
    #: AD-026: (path, mtime, size) -> GL texture (None = could not be loaded), shared like the programs;
    #: an object and its SubD surface, or several objects, show one image with one upload. The file's
    #: stamp is part of the key, so a texture re-exported under the same name shows at the next draw.
    _textures: dict = {}

    def __init__(self, stats) -> None:
        super().__init__(stats)
        self._cpu: dict[str, list[float]] = {}
        self._groups: dict[str, tuple[dict[str, tuple[str, int]], str]] = {}
        self._uniforms: set[str] = set()
        self._vertex_lists: dict[str, object] = {}
        self._rebuild_active: set[str] = set()
        # WP-06 B5a (E36/E40): vom Viewport gesetzt, wirkt nur in `draw()`.
        self.flat = False
        self.polygon_offset = False
        # Region colours (saved regions): off for every store nobody switched on (labs, entries, tests).
        self.region_tint = False
        # AD-021 M2-0 (Ghost, §7.3 RD-1): < 1.0 = durchscheinend, ohne Depth-Write.
        self.alpha = 1.0
        # Licht (light_rig.resolve), vom Viewport pro Frame gesetzt; reiner Draw-Zustand.
        self._light_uniforms: dict = dict(DEFAULT_LIGHT_UNIFORMS)
        # Face-Daten (AD-018 Nachtrag 2026-10-15): Name -> (GL-Formatname, Textur-Einheit,
        # Uniform). CPU-Kopie als `array('f')` in `_face_cpu` (direkt hochladbar, ohne Umwandlung);
        # was sich seit dem letzten Draw geändert hat, steht in `_face_dirty` (Name -> Liste von
        # [lo, hi) in Floats, None = ganz neu hochladen).
        self._face_buffers: dict[str, tuple[str, int, str]] = {}
        self._face_cpu: dict[str, array] = {}
        self._face_dirty: dict[str, list[tuple[int, int]] | None] = {}
        self._face_gl: dict[str, tuple[int, int, int]] = {}  # Name -> (Buffer, Textur, Floats)
        # AD-026: face-data buffers that may be absent without switching the face data off (the
        # triangle UVs exist only while a texture shows), and the texture path to show.
        self._optional_face_buffers: set[str] = set()
        # AD-039 §9 (S6): buffers only another pass reads (name -> GL format), stored like face data but never
        # uploaded or bound by the Worklight draw: the triangles' LookDev material slots.
        self._pass_buffers: dict[str, str] = {}
        self._texture_path: str | None = None
        # O2: VertexList attribute -> (buffer texture, (buffer name, size) it was attached to).
        self._vertex_textures: dict[str, tuple[int, tuple[int, int] | None]] = {}

    @classmethod
    def program(cls):
        if cls._program is None:
            cls._program = _build_program()
        return cls._program

    @classmethod
    def textured_program(cls):
        if cls._textured_program is None:
            cls._textured_program = _build_textured_program(cls.program())
        return cls._textured_program

    @classmethod
    def texture(cls, path: str):
        import os

        try:
            stat = os.stat(path)
        except OSError:
            return None
        key = (path, stat.st_mtime_ns, stat.st_size)
        if key not in cls._textures:
            for old in [k for k in cls._textures if k[0] == path]:
                stale = cls._textures.pop(old)
                if stale is not None:
                    stale.delete()
            cls._textures[key] = load_texture(path)
        return cls._textures[key]

    # -- Layout-Deklaration (AD-018 §5) --------------------------------------

    def declare_group(
        self, group: str, attributes: dict[str, tuple[str, int]], index: str
    ) -> None:
        self._groups[group] = (dict(attributes), index)

    def declare_uniform(self, name: str) -> None:
        self._uniforms.add(name)

    def declare_face_data(self, normals: str, corners: str, triangle_map: str) -> None:
        self._face_buffers[normals] = ("GL_RGBA32F", _FACE_NORMALS_UNIT, "u_face_normals")
        self._face_buffers[corners] = ("GL_RGBA32F", _FACE_CORNERS_UNIT, "u_face_corners")
        self._face_buffers[triangle_map] = ("GL_R32F", _TRIANGLE_FACES_UNIT, "u_triangle_faces")

    def declare_triangle_uvs(self, name: str) -> None:
        """AD-026: `name` holds per triangle the (u, v) of its three corners, read by the textured
        program; it exists only while a texture shows."""
        self._face_buffers[name] = ("GL_RG32F", _TRIANGLE_UVS_UNIT, "u_triangle_uvs")
        self._optional_face_buffers.add(name)

    def declare_triangle_materials(self, name: str) -> None:
        """AD-039 §9 (S6): `name` holds per triangle its LookDev material slot (one float), read only by the LookDev
        pass (`bind_triangle_materials`); it exists only while a region material is drawn. Not part of the Worklight's
        face data: its draw neither uploads nor binds it."""
        self._pass_buffers[name] = "GL_R32F"

    def set_texture(self, path) -> None:
        """The texture to show (AD-026; None = none): a path (loaded at the first draw) or a `LiveTexture` (AD-037,
        uploaded at each draw that finds it changed). Pure draw state."""
        self._texture_path = path

    def begin_rebuild(self, group: str) -> None:
        self._rebuild_active.add(group)

    def end_rebuild(self, group: str) -> None:
        self._rebuild_active.discard(group)
        if group in self._groups:
            self._rebuild_vertex_list(group)

    # -- ResourceStore contract ----------------------------------------------

    def allocate(self, name: str, nbytes: int) -> None:
        if self.has(name) and self.resource(name).created:
            # Re-allocation of an existing resource is a recreation (new
            # identity), mirrors TraceStore/PygletStore.
            self.destroy(name)
        res = self._ensure(name)
        res.created = True
        if name in self._face_buffers or name in self._pass_buffers:
            self._face_cpu[name] = array("f")
            self._face_dirty[name] = None
        elif self._is_vertex_attribute(name):
            self._cpu[name] = array("f")  # O3: float32 like the GPU buffer, patched by memmove
        else:
            self._cpu[name] = []
        self.stats.count("gpu_resource_creations")
        self.stats.snapshot_resource(res)

    def update(self, name: str, offset: int, data: list, nbytes: int) -> None:
        res = self._ensure(name)
        res.updates += 1
        res.bytes_uploaded += nbytes
        self.stats.add_upload(nbytes)
        self.stats.snapshot_resource(res)
        if name in self._face_buffers or name in self._pass_buffers:
            self._update_face_data(name, offset, data)
            return
        if self._is_vertex_attribute(name):
            buf = self._cpu.get(name)
            if not isinstance(buf, array):
                buf = self._cpu[name] = array("f", buf or ())
            _write_floats(buf, offset, data)
        else:
            if not isinstance(data, list):
                data = data.tolist() if hasattr(data, "tolist") else list(data)
            buf = self._cpu.setdefault(name, [])
            needed = offset + len(data)
            if len(buf) < needed:
                buf.extend([0.0] * (needed - len(buf)))
            buf[offset:offset + len(data)] = data

        group = self._group_of(name)
        if group is None:
            return  # declared uniform (or undeclared name) - pure CPU storage
        if group in self._rebuild_active:
            return  # buffered only; end_rebuild() assembles the VertexList
        self._patch_attribute(group, name, buf, offset, len(data))

    def destroy(self, name: str) -> None:
        res = self._resources.pop(name, None)
        if res is not None:
            self._cpu.pop(name, None)
            self._face_cpu.pop(name, None)
            self.stats.count("gpu_resource_destroys")
        if name in self._face_buffers or name in self._pass_buffers:
            self._face_dirty[name] = None

    # -- face data (AD-018 addendum 2026-10-15) -------------------------------------

    def _update_face_data(self, name: str, offset: int, data: list) -> None:
        values = self._face_cpu.setdefault(name, array("f"))
        end = offset + len(data)
        _write_floats(values, offset, data)
        if name not in self._face_dirty:
            self._face_dirty[name] = []
        dirty = self._face_dirty[name]
        if dirty is not None:
            dirty.append((offset, end))

    @staticmethod
    def _merged_ranges(ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
        """Sorted, merged dirty ranges. Rows touched by one move lie scattered over the buffer,
        so one span from the first to the last would re-upload most of it on a dense mesh;
        ranges closer than `_FACE_MERGE_GAP` floats are joined to save calls."""
        merged: list[tuple[int, int]] = []
        for lo, hi in sorted(ranges):
            if merged and lo <= merged[-1][1] + _FACE_MERGE_GAP:
                merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
            else:
                merged.append((lo, hi))
        return merged

    def _flush_face_data(self) -> bool:
        """Uploads pending face data (glBufferData on a new size, else one glBufferSubData per
        merged changed range) and binds the textures. False = no face data to read."""
        from pyglet import gl

        ready = bool(self._face_buffers)
        for name, (fmt, unit, _uniform) in self._face_buffers.items():
            if not self._flush_face_buffer(name, fmt, unit) and name not in self._optional_face_buffers:
                ready = False
        gl.glActiveTexture(gl.GL_TEXTURE0)
        return ready

    def _flush_face_buffer(self, name: str, fmt: str, unit: int) -> bool:
        """One face-data buffer of `_flush_face_data`: uploaded if pending and bound to `unit` (left active). False =
        it holds no data (nothing bound)."""
        import ctypes

        from pyglet import gl

        data = self._face_cpu.get(name)
        if not data:
            return False
        buffer_id, texture_id, size = self._face_gl.get(name, (0, 0, 0))
        gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
        if not buffer_id:
            buffer, texture = gl.GLuint(), gl.GLuint()
            gl.glGenBuffers(1, ctypes.byref(buffer))
            gl.glGenTextures(1, ctypes.byref(texture))
            buffer_id, texture_id = buffer.value, texture.value
            gl.glBindBuffer(gl.GL_TEXTURE_BUFFER, buffer_id)
            gl.glBindTexture(gl.GL_TEXTURE_BUFFER, texture_id)
            gl.glTexBuffer(gl.GL_TEXTURE_BUFFER, getattr(gl, fmt), buffer_id)
            gl.glBindBuffer(gl.GL_TEXTURE_BUFFER, 0)
        dirty = self._face_dirty.pop(name, False)
        if size != len(data):
            dirty = None
        if dirty is not False:
            address = data.buffer_info()[0]
            gl.glBindBuffer(gl.GL_TEXTURE_BUFFER, buffer_id)
            if dirty is None:
                gl.glBufferData(gl.GL_TEXTURE_BUFFER, len(data) * 4, address, gl.GL_DYNAMIC_DRAW)
            else:
                for lo, hi in self._merged_ranges(dirty):
                    gl.glBufferSubData(gl.GL_TEXTURE_BUFFER, lo * 4, (hi - lo) * 4, address + lo * 4)
            gl.glBindBuffer(gl.GL_TEXTURE_BUFFER, 0)
        self._face_gl[name] = (buffer_id, texture_id, len(data))
        gl.glBindTexture(gl.GL_TEXTURE_BUFFER, texture_id)
        return True

    # -- AD-038 §4.2 / §4.3: the LookDev pass's two accesses (no other face data is exposed) --------------------------

    def _triangle_uv_name(self) -> str | None:
        for name in self._optional_face_buffers:
            if self._face_buffers[name][2] == "u_triangle_uvs":
                return name
        return None

    def bind_triangle_uvs(self, unit: int) -> bool:
        """Uploads the triangle UVs if pending (as the Worklight draw would) and binds their buffer texture to `unit`;
        unit 0 is active afterwards. False = this store has none (nothing bound). Face normals, corners and the
        triangle -> face rows stay private (AD-038 §4.2)."""
        from pyglet import gl

        name = self._triangle_uv_name()
        if name is None:
            return False
        fmt, _unit, _uniform = self._face_buffers[name]
        bound = self._flush_face_buffer(name, fmt, unit)
        gl.glActiveTexture(gl.GL_TEXTURE0)
        return bound

    def bind_face_normals(self, normals_unit: int, faces_unit: int) -> bool:
        """The LookDev pass's Flat (`FLAT`): uploads the face normals and the triangle -> face rows if pending (as the
        Worklight draw would) and binds their buffer textures to the two units; unit 0 is active afterwards. False =
        this store holds no face data (nothing bound). Corners and vertex textures stay private (AD-038 §4.2)."""
        from pyglet import gl

        wanted = {"u_face_normals": normals_unit, "u_triangle_faces": faces_unit}
        found = {uniform: (name, fmt) for name, (fmt, _unit, uniform) in self._face_buffers.items() if uniform in wanted}
        if len(found) != len(wanted):
            return False
        bound = [self._flush_face_buffer(name, fmt, wanted[uniform]) for uniform, (name, fmt) in found.items()]
        gl.glActiveTexture(gl.GL_TEXTURE0)
        if not all(bound):
            for unit in wanted.values():
                self.unbind_triangle_uvs(unit)
            return False
        return True

    def bind_triangle_materials(self, unit: int) -> bool:
        """AD-039 §9 (S6): uploads the triangles' material slots if pending and binds their buffer texture to `unit`;
        unit 0 is active afterwards. False = this store holds none (nothing bound)."""
        from pyglet import gl

        for name, fmt in self._pass_buffers.items():
            bound = self._flush_face_buffer(name, fmt, unit)
            gl.glActiveTexture(gl.GL_TEXTURE0)
            return bound
        return False

    @staticmethod
    def unbind_triangle_uvs(unit: int) -> None:
        from pyglet import gl

        gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
        gl.glBindTexture(gl.GL_TEXTURE_BUFFER, 0)
        gl.glActiveTexture(gl.GL_TEXTURE0)

    @classmethod
    def texture_binding(cls, source) -> tuple[int, int] | None:
        """GL `(target, name)` of a texture source the store can show (AD-038 §4.3): a path through the shared cache
        `texture()`, a `LiveTexture` uploaded first when it has pending boxes (once, whoever draws it first). None =
        no source or an unreadable image. The caller binds the unit."""
        from pyglet import gl

        if source is None:
            return None
        if isinstance(source, str):
            texture = cls.texture(source)
            return None if texture is None else (texture.target, texture.id)
        if source.gl_name is None or source.pending:
            _upload_live(source)
        return (gl.GL_TEXTURE_2D, source.gl_name)

    def _bind_vertex_textures(self, vlist) -> bool:
        """O2: binds the VertexList's own `position` and `normal` buffers as R32F buffer textures (units
        `_VERTEX_TEXTURES`), so the fragment shader reads a face's corners where the vertex stage reads them - one
        copy, patched by `_patch_attribute`, committed by pyglet before the draw. Re-attached when pyglet's buffer
        changes (another domain, a resize). False = an attribute is missing (optimized out): no face data."""
        import ctypes

        from pyglet import gl

        buffers = {attribute.name: buffer for buffer, attribute in vlist.domain.buffer_attributes}
        if any(name not in buffers for name in _VERTEX_TEXTURES):
            return False
        for name, (unit, _uniform) in _VERTEX_TEXTURES.items():
            buffer = buffers[name]
            texture_id, attached = self._vertex_textures.get(name, (0, None))
            if not texture_id:
                texture = gl.GLuint()
                gl.glGenTextures(1, ctypes.byref(texture))
                texture_id = texture.value
            gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
            gl.glBindTexture(gl.GL_TEXTURE_BUFFER, texture_id)
            key = (buffer.id, buffer.size)
            if attached != key:
                gl.glTexBuffer(gl.GL_TEXTURE_BUFFER, gl.GL_R32F, buffer.id)
            self._vertex_textures[name] = (texture_id, key)
        gl.glActiveTexture(gl.GL_TEXTURE0)
        return True

    def _set_face_samplers(self, program, textured: bool, vlist) -> None:
        """The sampler units of the face data and the vertex textures, and the VertexList's first vertex."""
        for name, (_fmt, unit, uniform) in self._face_buffers.items():
            if name not in self._optional_face_buffers or textured:
                program[uniform] = unit
        for unit, uniform in _VERTEX_TEXTURES.values():
            program[uniform] = unit
        program["u_vertex_base"] = int(vlist.start)

    def _unbind_face_data(self) -> None:
        from pyglet import gl

        units = [unit for _fmt, unit, _uniform in self._face_buffers.values()]
        units += [unit for unit, _uniform in _VERTEX_TEXTURES.values()]
        for unit in units:
            gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
            gl.glBindTexture(gl.GL_TEXTURE_BUFFER, 0)
        gl.glActiveTexture(gl.GL_TEXTURE0)

    def _textured(self) -> bool:
        """True when this draw shows a texture: a path, its triangle UVs and a loadable image."""
        if self._texture_path is None:
            return False
        names = [n for n in self._optional_face_buffers if self._face_buffers[n][2] == "u_triangle_uvs"]
        if not names or not self._face_cpu.get(names[0]):
            return False
        if not isinstance(self._texture_path, str):
            return True  # a LiveTexture always has pixels
        return self.texture(self._texture_path) is not None

    def _release_face_data(self) -> None:
        if self._face_gl or self._vertex_textures:
            import ctypes

            from pyglet import gl

            for buffer_id, texture_id, _size in self._face_gl.values():
                gl.glDeleteTextures(1, ctypes.byref(gl.GLuint(texture_id)))
                gl.glDeleteBuffers(1, ctypes.byref(gl.GLuint(buffer_id)))
            # The vertex textures only view pyglet's buffers (the VertexList owns them): delete the textures alone.
            for texture_id, _attached in self._vertex_textures.values():
                gl.glDeleteTextures(1, ctypes.byref(gl.GLuint(texture_id)))
        self._vertex_textures.clear()
        self._face_gl.clear()
        self._face_dirty = {name: None for name in (*self._face_buffers, *self._pass_buffers)}

    # -- vertex-group assembly ------------------------------------------------

    def _group_of(self, name: str) -> str | None:
        for group, (attributes, index) in self._groups.items():
            if name in attributes or name == index:
                return group
        return None

    def _is_vertex_attribute(self, name: str) -> bool:
        return any(name in attributes for attributes, _index in self._groups.values())

    def _patch_attribute(
        self, group: str, name: str, data: list[float], offset: int, count: int
    ) -> None:
        """Content-only patch into the existing, persistent VertexList - no
        reallocation (GPU Resource Persistence, VIEWPORT_V02_ARCHITECTURE.md §7).
        Called for every `update()` outside a `begin_rebuild()`/`end_rebuild()`
        bracket, i.e. exactly the partial-update paths in
        `RenderMesh._sync_geometry()`/`_sync_selection()`/`_patch_topology()`.

        Only the changed slice `[offset, offset + count)` is written (AD-018
        addendum 2026-10-10): the full-buffer copy this replaced cost
        O((moved + ring) x V) per drag move. `data` is the whole CPU copy; the
        slice is taken from it, so the GPU range equals `_cpu` exactly."""
        vlist = self._vertex_lists.get(group)
        if vlist is None:
            return
        attributes, index_name = self._groups[group]
        if name == index_name:
            # Index data patch (AD-023 V1, 2026-10-21): `RenderMesh` rewrites the triangle slots a
            # topology patch touched; pyglet stores indices offset by the VertexList's start.
            start = vlist.start
            vlist.domain.index_buffer.set_region(
                vlist.index_start + offset, count, [int(x) + start for x in data[offset:offset + count]]
            )
            return
        attr_name, _components = attributes[name]
        target = getattr(vlist, attr_name, None)
        if target is None:
            # The driver optimized this attribute out of the program (seen
            # with the unread `highlight_flag` before 2026-11-11, AD-018 §7);
            # pyglet then built the VertexList without it, so there is
            # nothing on the GPU to patch. CPU copy stays in `_cpu`.
            return
        if isinstance(data, array):
            # O3 (AD-032): the float32 CPU copy into pyglet's float32 backing store, one copy of the bytes - the same
            # values the element-wise slice assignment wrote. Reading `target` above still marks pyglet's region dirty.
            ctypes.memmove(ctypes.addressof(target) + 4 * offset, data.buffer_info()[0] + 4 * offset, 4 * count)
            return
        end = offset + count
        target[offset:end] = data[offset:end]

    def _rebuild_vertex_list(self, group: str) -> None:
        import pyglet

        attributes, index_name = self._groups[group]
        counts = [
            len(self._cpu[name]) // components
            for name, (_attr, components) in attributes.items()
            if self._cpu.get(name)
        ]
        if not counts:
            return
        n_verts = max(counts)

        kwargs = {}
        for name, (attr_name, components) in attributes.items():
            data = self._cpu.get(name) or []
            needed = n_verts * components
            if len(data) < needed:
                data = list(data) + [0.0] * (needed - len(data))
            kwargs[attr_name] = ("f", tuple(data[:needed]))

        indices_int = [int(v) for v in self._cpu.get(index_name) or []]

        program = self.program()
        old_vlist = self._vertex_lists.get(group)
        self._vertex_lists[group] = program.vertex_list_indexed(
            n_verts, pyglet.gl.GL_TRIANGLES, indices_int, **kwargs
        )
        if old_vlist is not None:
            old_vlist.delete()

    def release(self) -> None:
        """Deletes the VertexLists (AD-021 M1: a removed object entry, e.g. Undo of "Add
        object", frees its GPU geometry at once instead of at garbage collection)."""
        for vlist in self._vertex_lists.values():
            vlist.delete()
        self._vertex_lists.clear()
        self._release_face_data()

    # -- draw style (WP-06 B5a) -------------------------------------------------

    def set_draw_style(self, flat: bool, polygon_offset: bool, alpha: float = 1.0) -> None:
        """Flat Shading (E37) und Polygon-Offset der Faces (E40: nur wenn
        zusätzlich Edges gezeichnet werden). Reiner Draw-Zustand - keine
        Ressource, kein Rebuild. `alpha` < 1 (AD-021 M2-0, Ghost): geblendet, Depth-Test
        an, Depth-Write aus."""
        self.flat = bool(flat)
        self.polygon_offset = bool(polygon_offset)
        self.alpha = float(alpha)

    def set_region_tint(self, on: bool) -> None:
        """Show the saved regions' colours (the rows carry them, see `RenderMesh.set_face_tints`): a single draw
        uniform, no upload and no rebuild."""
        self.region_tint = bool(on)

    def set_light_uniforms(self, uniforms: dict) -> None:
        """Light for the next `draw()` (`light_rig.resolve()`): pure draw state, no resource,
        no upload."""
        missing = [name for name in LIGHT_UNIFORM_NAMES if name not in uniforms]
        if missing:
            raise KeyError(f"missing light uniforms: {missing}")
        self._light_uniforms = {name: uniforms[name] for name in LIGHT_UNIFORM_NAMES}

    def light_uniforms(self) -> dict:
        return dict(self._light_uniforms)

    # -- draw-time access -------------------------------------------------------

    def vertex_list(self, group: str = "mesh"):
        """The current combined VertexList for `group`, or None before its
        rebuild bracket has ever completed."""
        return self._vertex_lists.get(group)

    def uniform_data(self, name: str) -> list[float]:
        """CPU-side content of a declared uniform (`camera_uniforms`,
        `material_uniforms`, ...) - or of any undeclared, non-group name."""
        return list(self._cpu.get(name, []))

    def swap_uniform(self, name: str, data):
        """AD-040 §15.3: replace a declared uniform's CPU content for one draw and return what it held (None = nothing),
        to be put back with a second call right after. Not an update: no upload is counted, no revision moves - the
        refinement's camera jitter must not reach the picker, the signature or the stats."""
        old = self._cpu.get(name)
        if data is None:
            self._cpu.pop(name, None)
        else:
            self._cpu[name] = list(data)
        return old

    def _apply_camera_uniforms(self, program) -> None:
        data = self.uniform_data("camera_uniforms")
        if len(data) != 32:
            return
        program["u_view"] = tuple(data[0:16])
        program["u_proj"] = tuple(data[16:32])

    def _base_color(self) -> tuple[float, float, float]:
        return self.material()[0]

    def material(self):
        """(base colour, `material.SurfaceFinish`) of the bound material packet (`material.py`;
        no material = `DEFAULT_BASE_COLOR` with the default finish)."""
        return read_packet(self.uniform_data("material_uniforms"), DEFAULT_BASE_COLOR)

    def draw(self, group: str = "mesh") -> None:
        """Issues the real draw call for `group` (`RenderMesh.render(camera)`,
        VIEWPORT_V02_ARCHITECTURE.md §4.2). No-op if the group's VertexList
        has not been built yet (never true after a completed `RenderMesh`
        rebuild, since `build()` runs the full bracket synchronously)."""
        from pyglet import gl

        vlist = self._vertex_lists.get(group)
        if vlist is None:
            return

        textured = self._textured()
        program = self.textured_program() if textured else self.program()
        program.use()
        self._apply_camera_uniforms(program)
        for name, value in self._light_uniforms.items():
            program[name] = value
        color, finish = self.material()
        program["u_base_color"] = color
        program["u_specular"] = finish.specular
        program["u_spec_exponent"] = finish.exponent
        program["u_fill_specular"] = finish.fill_specular
        program["u_flat"] = 1 if self.flat else 0
        program["u_region_tint"] = 1 if self.region_tint else 0
        model = self.uniform_data("model_uniforms")
        program["u_model"] = tuple(model) if len(model) == 16 else _IDENTITY_4
        program["u_alpha"] = self.alpha
        has_face_data = self._flush_face_data() and self._bind_vertex_textures(vlist)
        program["u_has_face_data"] = 1 if has_face_data else 0
        self._set_face_samplers(program, textured, vlist)
        if textured:
            if isinstance(self._texture_path, str):
                texture = self.texture(self._texture_path)
                target, name = texture.target, texture.id
            else:  # AD-037: a LiveTexture - its changed boxes go up first (once, whoever draws it first)
                live = self._texture_path
                if live.gl_name is None or live.pending:
                    _upload_live(live)
                target, name = gl.GL_TEXTURE_2D, live.gl_name
            gl.glActiveTexture(gl.GL_TEXTURE0 + _TEXTURE_UNIT)
            gl.glBindTexture(target, name)
            gl.glActiveTexture(gl.GL_TEXTURE0)
            program["u_texture"] = _TEXTURE_UNIT
        ghost = self.alpha < 1.0

        gl.glEnable(gl.GL_DEPTH_TEST)
        gl.glEnable(gl.GL_CULL_FACE)
        gl.glCullFace(gl.GL_BACK)
        if self.polygon_offset:
            # Faces leicht nach hinten, damit das Linien-Overlay (GL_LEQUAL)
            # nicht mit ihnen z-fightet (Playground-Verhalten, E40).
            gl.glEnable(gl.GL_POLYGON_OFFSET_FILL)
            gl.glPolygonOffset(1.0, 1.0)
        if ghost:
            blend_was_enabled = gl.glIsEnabled(gl.GL_BLEND)
            gl.glEnable(gl.GL_BLEND)
            gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
            gl.glDepthMask(gl.GL_FALSE)
        vlist.draw(gl.GL_TRIANGLES)
        if ghost:
            gl.glDepthMask(gl.GL_TRUE)
            if not blend_was_enabled:
                gl.glDisable(gl.GL_BLEND)
        if self.polygon_offset:
            gl.glDisable(gl.GL_POLYGON_OFFSET_FILL)
        gl.glDisable(gl.GL_CULL_FACE)
        gl.glDisable(gl.GL_DEPTH_TEST)
        self._unbind_face_data()
        if textured:
            gl.glActiveTexture(gl.GL_TEXTURE0 + _TEXTURE_UNIT)
            gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
            gl.glActiveTexture(gl.GL_TEXTURE0)
