"""Pure helpers of the occlusion study (2026-12-02; NumPy only, no GL): the direction sets, the visibility weights,
the accumulation and composition of OCC_REF, the region masks, the two cheap candidates' arithmetic (per-vertex
interpolation, screen-space AO) and the metrics.

**The reference's rule** (README „Wie OCC_REF entsteht“). Only fill, rim and the environment are occluded; the key and
the S4 backscatter keep production's own shadow map. Each occluded term T (a linear image of production's light from
that source alone) is multiplied by a visibility V in [0, 1]:

    OCC_REF = today - (1 - V_fill) T_fill - (1 - V_rim) T_rim - (1 - V_env) T_env

so with no occluder anywhere (every V = 1) OCC_REF is today's image exactly.
- **Environment:** V_env = sum_j a_j vis_j / sum_j a_j over the env directions j (a Fibonacci sphere), a_j = max(n.w_j,
  0) x the studio's luminance toward w_j (`ld_studio` at roughness `ENV_WEIGHT_ROUGHNESS`, a soft lobe so a narrow
  softbox is not missed between directions): the radiance-weighted cosine visibility - which directions are blocked
  matters, not only how many.
- **Fill / rim:** directions on the light's disc (sin sigma = size x sin 40°, the S8 mapping). The light a point takes
  from direction j is the wrapped cosine W_j = max((n.l_j + w) / (1 + w), 0); its Lambert part a_j = max(n.l_j, 0)
  arrives from above the surface and takes that direction's visibility; the wrap's excess b_j = W_j - a_j is light
  scattered in the skin from nearby lit points and takes the point's openness V_open (the cosine visibility over the
  whole hemisphere). V = (sum a_j vis_j + V_open sum b_j) / (sum a_j + sum b_j). A convex surface keeps its wrap band
  (V_open = 1 there); a nostril's wall facing away from the fill loses it. w = the wrap's luminance (`LUMA`).
- vis_j: a hard 2048² depth map from w_j / l_j (production's depth pass and casters, the eyeballs shrunk as the key's),
  one bilinear-compare fetch with production's normal offset (1.5 texels) plus a 2-texel lift.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

LUMA = np.array([0.2126, 0.7152, 0.0722])
S_MAX = math.sin(math.radians(40.0))  # AD-039 §23: sin sigma = size x sin 40°
ENV_WEIGHT_ROUGHNESS = 0.6
ENV_DIRECTIONS = 512
LIGHT_DIRECTIONS = 64


# -- directions --------------------------------------------------------------------------------------------------------

def fibonacci_sphere(count: int) -> np.ndarray:
    """(count, 3) unit directions spread evenly over the sphere (the Fibonacci lattice)."""
    i = np.arange(count) + 0.5
    z = 1.0 - 2.0 * i / count
    r = np.sqrt(np.maximum(0.0, 1.0 - z * z))
    phi = math.pi * (3.0 - math.sqrt(5.0)) * i
    return np.stack([r * np.cos(phi), r * np.sin(phi), z], axis=-1)


def frame_for(l) -> tuple[np.ndarray, np.ndarray]:
    """(right, up) around l (production's `key_frame` / `area_math.frame_for`)."""
    l = np.asarray(l, dtype=np.float64)
    ref = np.array([0.0, 1.0, 0.0]) if abs(l[1]) < 0.999 else np.array([1.0, 0.0, 0.0])
    right = np.cross(ref, l)
    right /= np.linalg.norm(right)
    return right, np.cross(l, right)


def disc_directions(direction, size: float, count: int = LIGHT_DIRECTIONS) -> np.ndarray:
    """(count, 3) world directions on the light's cap (half angle asin(size x sin 40°)) around `direction`: the Vogel
    spiral, uniform in solid angle (the set the PCSS / progressive references use, `area_math.cap_offsets`)."""
    l = np.asarray(direction, dtype=np.float64)
    l = l / np.linalg.norm(l)
    s = min(max(float(size), 0.0) * S_MAX, 1.0)
    cos_sigma = math.sqrt(max(1.0 - s * s, 0.0))
    i = np.arange(count) + 0.5
    u = i / count
    phi = i * math.pi * (3.0 - math.sqrt(5.0))
    cos_a = 1.0 - u * (1.0 - cos_sigma)
    sin_a = np.sqrt(np.maximum(1.0 - cos_a * cos_a, 0.0))
    right, up = frame_for(l)
    d = (np.cos(phi)[:, None] * right + np.sin(phi)[:, None] * up) * sin_a[:, None] + cos_a[:, None] * l
    return d / np.linalg.norm(d, axis=1, keepdims=True)


# -- weights and accumulation ------------------------------------------------------------------------------------------

def light_weights(normals, wrap, dirs) -> tuple[np.ndarray, np.ndarray]:
    """(sum_j a_j, sum_j b_j) per point (each (n,)) for the light's `dirs`: a = the Lambert part max(n.l, 0), b = the
    wrap's excess max((n.l + w) / (1 + w), 0) - a (`wrap` scalar per point)."""
    c = np.asarray(normals, dtype=np.float64) @ np.asarray(dirs, dtype=np.float64).T
    w = np.asarray(wrap, dtype=np.float64).reshape(-1, 1)
    a = np.maximum(c, 0.0)
    total = np.maximum((c + w) / (1.0 + w), 0.0)
    return a.sum(axis=1), np.maximum(total - a, 0.0).sum(axis=1)


@dataclass
class Accum:
    """Running sum_j a_j vis_j (`num`) and sum_j a_j (`den`) per point."""

    num: np.ndarray
    den: np.ndarray

    @classmethod
    def zeros(cls, n: int) -> "Accum":
        return cls(np.zeros(n), np.zeros(n))

    def add(self, weight, vis) -> None:
        self.num += weight * vis
        self.den += weight

    def value(self) -> np.ndarray:
        return ratio(self.num, self.den)


def ratio(num, den, empty: float = 1.0) -> np.ndarray:
    """num / den, `empty` where nothing was weighed (no light from there: the term is 0 anyway)."""
    num, den = np.asarray(num, dtype=np.float64), np.asarray(den, dtype=np.float64)
    out = np.full(np.broadcast(num, den).shape, float(empty))
    ok = den > 1e-12
    np.divide(num, den, out=out, where=ok)
    return np.clip(out, 0.0, 1.0)


def light_visibility(v_lambert, sum_a, v_open, sum_b) -> np.ndarray:
    """V of a fill / rim: (V_lambert sum a + V_open sum b) / (sum a + sum b) (module docstring); 1 without light."""
    return ratio(np.asarray(v_lambert) * sum_a + np.asarray(v_open) * sum_b, np.asarray(sum_a) + np.asarray(sum_b))


def env_weights(dirs, radiance_luminance) -> np.ndarray:
    """Nothing but the luminance per env direction, clipped to be non-negative (the per-point weight is
    max(n.w, 0) x this)."""
    return np.maximum(np.asarray(radiance_luminance, dtype=np.float64), 0.0)


# -- composition -------------------------------------------------------------------------------------------------------

OCCLUDED_TERMS = ("fill", "rim", "env")


def compose(today, terms: dict, vis: dict) -> np.ndarray:
    """today - sum_t (1 - V_t) T_t over the occluded terms (`terms` / `vis`: name -> (..., 3) image / (...) V)."""
    out = np.array(today, dtype=np.float64, copy=True)
    for name in OCCLUDED_TERMS:
        if name in terms and name in vis:
            out -= (1.0 - np.asarray(vis[name], dtype=np.float64))[..., None] * terms[name]
    return out


def luminance(img) -> np.ndarray:
    return np.asarray(img, dtype=np.float64)[..., :3] @ LUMA


def shares(terms: dict, total, mask) -> dict:
    """Each term's share of the total's linear luminance summed over `mask` (the terms add up to the total)."""
    t = float(luminance(total)[mask].sum())
    return {name: (float(luminance(img)[mask].sum()) / t if t > 0 else 0.0) for name, img in terms.items()}


# -- regions -----------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Region:
    """A region: the union of spheres (centre, radius) in world units, mirrored across x = 0 with `mirror`."""

    name: str
    label: str
    spheres: tuple
    mirror: bool = True

    def all_spheres(self) -> tuple:
        out = list(self.spheres)
        if self.mirror:
            out += [((-c[0], c[1], c[2]), r) for c, r in self.spheres]
        return tuple(out)

    def mask(self, positions, valid=None) -> np.ndarray:
        p = np.asarray(positions, dtype=np.float64)[..., :3]
        out = np.zeros(p.shape[:-1], dtype=bool)
        for c, r in self.all_spheres():
            out |= np.sum((p - np.asarray(c)) ** 2, axis=-1) <= r * r
        if valid is not None:
            out &= np.asarray(valid, dtype=bool)
        return out


#: Gollum_Head_08 (world units: the head is 1.0 wide, symmetric about x = 0), from the G-buffer at the views' pixels:
#: the nostril's opening, the eyeball's centre (the socket: eyeball, lids and the hollow around them), the mouth's
#: corner, the ear's concha.
REGIONS = (
    Region("nostril", "Nasenloch", (((-0.040, 0.357, 0.315), 0.032),)),
    Region("eye_socket", "Augenhöhle (Lid–Augapfel)", (((-0.169, 0.495, 0.217), 0.130),)),
    Region("mouth_corner", "Mundwinkel", (((-0.111, 0.200, 0.282), 0.036),)),
    Region("inner_ear", "inneres Ohr", (((-0.385, 0.455, -0.105), 0.070),)),
)


def region_masks(positions, valid, regions=REGIONS) -> dict:
    """name -> (h, w) mask of the valid pixels inside the region. A pixel belongs to the first region that holds it
    (the regions are disjoint by construction; `tests/test_occ_math.py` checks)."""
    taken = np.zeros(np.asarray(valid).shape, dtype=bool)
    out = {}
    for region in regions:
        m = region.mask(positions, valid) & ~taken
        taken |= m
        out[region.name] = m
    return out


# -- candidate a: per-vertex values on the evaluated surface ----------------------------------------------------------

def barycentric(p, a, b, c) -> tuple[np.ndarray, np.ndarray]:
    """(weights (n, 3), distance of p from the triangle's plane) for points `p` and triangles (a, b, c) (each (n, 3));
    weights of the projection into the plane (they may be slightly outside [0, 1] at a pixel's edge)."""
    e0, e1, ep = b - a, c - a, p - a
    d00 = np.sum(e0 * e0, -1)
    d01 = np.sum(e0 * e1, -1)
    d11 = np.sum(e1 * e1, -1)
    d20 = np.sum(ep * e0, -1)
    d21 = np.sum(ep * e1, -1)
    den = d00 * d11 - d01 * d01
    den = np.where(np.abs(den) < 1e-30, 1e-30, den)
    v = (d11 * d20 - d01 * d21) / den
    w = (d00 * d21 - d01 * d20) / den
    nrm = np.cross(e0, e1)
    dist = np.abs(np.sum(ep * nrm, -1)) / np.maximum(np.linalg.norm(nrm, axis=-1), 1e-30)
    return np.stack([1.0 - v - w, v, w], axis=-1), dist


def locate(points, prims, surfaces) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Which surface's triangle `prims[i]` holds `points[i]`: (surface index (n,), weights (n, 3), plane distance (n,))
    - per point the surface whose triangle of that index lies closest (the pixel's `gl_PrimitiveID` names the triangle
    within its draw, not the draw). `surfaces`: objects with `positions` and `triangles` (t, 3) (-1 = dead)."""
    n = len(points)
    best = np.full(n, np.inf)
    which = np.full(n, -1, dtype=np.int64)
    weights = np.zeros((n, 3))
    for k, s in enumerate(surfaces):
        ok = (prims >= 0) & (prims < len(s.triangles))
        idx = np.where(ok)[0]
        tri = s.triangles[prims[idx]]
        live = tri[:, 0] >= 0
        idx, tri = idx[live], tri[live]
        a, b, c = (s.positions[tri[:, j]] for j in range(3))
        wts, dist = barycentric(points[idx], a, b, c)
        outside = np.clip(-wts, 0.0, None).sum(-1)  # how far outside the triangle (0 inside)
        score = dist + outside * 1e-2
        better = score < best[idx]
        sel = idx[better]
        best[sel] = score[better]
        which[sel] = k
        weights[sel] = wts[better]
    return which, weights, best


def interpolate(values: list, which, weights, prims, surfaces) -> np.ndarray:
    """Per point the per-vertex `values[surface]` ((v,) or (v, k)) interpolated with the barycentric weights (clipped
    to the triangle)."""
    w = np.clip(weights, 0.0, None)
    w = w / np.maximum(w.sum(-1, keepdims=True), 1e-12)
    sample = values[0]
    out = np.zeros((len(which),) + np.asarray(sample).shape[1:])
    for k, s in enumerate(surfaces):
        sel = np.where(which == k)[0]
        if not len(sel):
            continue
        tri = s.triangles[prims[sel]]
        v = np.asarray(values[k])
        acc = 0.0
        for j in range(3):
            acc = acc + (w[sel, j].reshape((-1,) + (1,) * (v.ndim - 1))) * v[tri[:, j]]
        out[sel] = acc
    return out


# -- candidate b: screen-space AO --------------------------------------------------------------------------------------

def hemisphere_kernel(count: int, seed: int = 7) -> np.ndarray:
    """(count, 3) sample offsets in the unit hemisphere around +Z: cosine-distributed directions, lengths growing
    quadratically from 0.1 to 1 (more samples near the point, the usual SSAO kernel)."""
    rng = np.random.default_rng(seed)
    u1, u2 = rng.random(count), rng.random(count)
    r = np.sqrt(u1)
    phi = 2.0 * math.pi * u2
    d = np.stack([r * np.cos(phi), r * np.sin(phi), np.sqrt(np.maximum(1.0 - u1, 0.0))], axis=-1)
    scale = 0.1 + 0.9 * ((np.arange(count) + 1.0) / count) ** 2
    return d * scale[:, None]


def ssao(positions, normals, valid, view, proj, radius: float, samples: int = 32, bias: float = 0.002,
         blur: int = 4, seed: int = 7) -> np.ndarray:
    """Screen-space AO (the normal-oriented hemisphere form with a range check, 4 x 4 rotation tile and box blur):
    (h, w) visibility in [0, 1] (1 = open; 1 outside `valid`). `positions` / `normals` (h, w, 3) world, `view` /
    `proj` column-major 4x4 (the store's `camera_uniforms`). A sample `radius` world units from the point is
    occluded when the visible surface at its pixel lies in front of it by more than `bias`; its weight fades with
    radius / |depth difference| (the range check: a far-front surface does not occlude - and leaves a halo)."""
    h, w = valid.shape
    V = np.asarray(view, dtype=np.float64).reshape(4, 4).T
    P = np.asarray(proj, dtype=np.float64).reshape(4, 4).T
    pos = np.asarray(positions, dtype=np.float64)[..., :3]
    z_scene = np.where(valid, pos @ V[2, :3] + V[2, 3], -np.inf)  # view-space z (negative in front of the camera)
    ys, xs = np.where(valid)
    p = pos[ys, xs]
    n = np.asarray(normals, dtype=np.float64)[ys, xs, :3]
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    z_p = z_scene[ys, xs]
    rng = np.random.default_rng(seed)
    angles = rng.random(16) * 2.0 * math.pi
    a = angles[(ys % 4) * 4 + (xs % 4)]
    # a tangent frame per point, rotated by the tile's angle
    ref = np.where(np.abs(n[:, 1:2]) < 0.999, np.array([[0.0, 1.0, 0.0]]), np.array([[1.0, 0.0, 0.0]]))
    t0 = np.cross(ref, n)
    t0 /= np.linalg.norm(t0, axis=1, keepdims=True)
    b0 = np.cross(n, t0)
    t = np.cos(a)[:, None] * t0 + np.sin(a)[:, None] * b0
    b = np.cross(n, t)
    kernel = hemisphere_kernel(samples, seed)
    occlusion = np.zeros(len(p))
    VP = P @ V
    for k in kernel:
        s = p + radius * (k[0] * t + k[1] * b + k[2] * n)
        clip = s @ VP[:3, :3].T + VP[:3, 3]
        wclip = s @ VP[3, :3] + VP[3, 3]
        ndc = clip[:, :2] / wclip[:, None]
        px = np.clip(np.floor((ndc[:, 0] * 0.5 + 0.5) * w).astype(int), 0, w - 1)
        py = np.clip(np.floor((1.0 - (ndc[:, 1] * 0.5 + 0.5)) * h).astype(int), 0, h - 1)
        zs = s @ V[2, :3] + V[2, 3]
        zq = z_scene[py, px]
        occluded = zq >= zs + bias
        dz = np.abs(z_p - zq)
        x = np.clip(radius / np.maximum(dz, 1e-12), 0.0, 1.0)
        rng_w = x * x * (3.0 - 2.0 * x)
        occlusion += np.where(occluded & np.isfinite(zq), rng_w, 0.0)
    ao = np.ones((h, w))
    ao[ys, xs] = 1.0 - occlusion / len(kernel)
    if blur > 1:
        acc = np.zeros((h, w))
        cnt = np.zeros((h, w))
        vf = valid.astype(np.float64)
        aov = np.where(valid, ao, 0.0)
        r0 = -(blur // 2)
        for dy in range(r0, r0 + blur):
            for dx in range(r0, r0 + blur):
                acc += np.roll(np.roll(aov, dy, 0), dx, 1)
                cnt += np.roll(np.roll(vf, dy, 0), dx, 1)
        ao = np.where(valid, acc / np.maximum(cnt, 1.0), 1.0)
    return np.clip(ao, 0.0, 1.0)


# -- metrics -----------------------------------------------------------------------------------------------------------

THRESHOLD = 8.0


def region_metrics(img8, ref8, today8, mask) -> dict:
    """Against REF on `mask` (display values 0..255, luminance): `mae`, `bias` (signed mean, + = brighter than REF),
    `darker` / `brighter` (share > 8/255 off), and `reach`: how much of REF's darkening of today the image reproduces
    (mean(today - img) / mean(today - REF); 1 = all of it, 0 = none; None when REF hardly darkens, < 0.5/255)."""
    if not np.any(mask):
        return {"pixels": 0}
    d = (img8.astype(np.float64)[mask] - ref8.astype(np.float64)[mask]) @ LUMA
    drop_ref = float(np.mean((today8.astype(np.float64)[mask] - ref8.astype(np.float64)[mask]) @ LUMA))
    drop_img = float(np.mean((today8.astype(np.float64)[mask] - img8.astype(np.float64)[mask]) @ LUMA))
    return {"pixels": int(mask.sum()), "mae": float(np.mean(np.abs(d))), "bias": float(np.mean(d)),
            "darker": float(np.mean(d < -THRESHOLD)), "brighter": float(np.mean(d > THRESHOLD)),
            "reach": (drop_img / drop_ref) if drop_ref >= 0.5 else None, "drop_ref": drop_ref}
