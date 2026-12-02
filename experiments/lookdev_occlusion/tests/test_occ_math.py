"""Headless checks of the occlusion study's arithmetic: the composition (no occluder = today), the fill / rim rule,
the direction sets, the region masks, the per-vertex interpolation and the screen-space AO's open case."""

from __future__ import annotations

import math
from types import SimpleNamespace

import numpy as np
import pytest

import occ_math as om


def _terms(rng, shape=(5, 7)):
    return {t: rng.random(shape + (3,)) for t in om.OCCLUDED_TERMS}


# -- composition -------------------------------------------------------------------------------------------------------

def test_compose_without_occluders_is_today_exactly():
    rng = np.random.default_rng(1)
    terms = _terms(rng)
    today = sum(terms.values()) + rng.random((5, 7, 3))  # the key and the backscatter on top
    out = om.compose(today, terms, {t: np.ones((5, 7)) for t in om.OCCLUDED_TERMS})
    assert np.array_equal(out, today)


def test_compose_fully_occluded_removes_exactly_the_occluded_terms():
    rng = np.random.default_rng(2)
    terms = _terms(rng)
    key = rng.random((5, 7, 3))
    today = key + sum(terms.values())
    out = om.compose(today, terms, {t: np.zeros((5, 7)) for t in om.OCCLUDED_TERMS})
    assert np.allclose(out, key, atol=1e-12)


def test_compose_never_touches_the_key():
    rng = np.random.default_rng(3)
    terms = _terms(rng)
    terms["key"] = rng.random((5, 7, 3))
    today = sum(terms.values())
    vis = {t: np.zeros((5, 7)) for t in (*om.OCCLUDED_TERMS, "key")}
    out = om.compose(today, terms, vis)
    assert np.allclose(out, terms["key"], atol=1e-12)


def test_ratio_without_weight_is_open():
    assert np.array_equal(om.ratio(np.array([0.0, 1.0]), np.array([0.0, 2.0])), np.array([1.0, 0.5]))


def test_accum_value():
    acc = om.Accum.zeros(3)
    acc.add(np.array([1.0, 0.0, 2.0]), np.array([1.0, 0.0, 0.0]))
    acc.add(np.array([1.0, 0.0, 2.0]), np.array([0.0, 0.0, 1.0]))
    assert np.allclose(acc.value(), [0.5, 1.0, 0.5])


# -- the fill / rim rule -----------------------------------------------------------------------------------------------

def test_light_weights_split_lambert_and_wrap():
    dirs = np.array([[0.0, 0.0, 1.0]])
    n = np.array([[0.0, 0.0, 1.0], [1.0, 0.0, 0.0], [0.0, 0.0, -1.0]])
    sa, sb = om.light_weights(n, np.array([0.5, 0.5, 0.5]), dirs)
    assert np.allclose(sa, [1.0, 0.0, 0.0])
    assert np.allclose(sb, [0.0, 0.5 / 1.5, 0.0])  # facing: no excess; grazing: the wrap's (0 + w) / (1 + w)


def test_light_visibility_rule():
    sa, sb = np.array([2.0, 2.0, 0.0, 0.0, 1.0]), np.array([0.0, 0.0, 1.0, 0.0, 1.0])
    v = om.light_visibility(np.array([1.0, 0.0, 0.3, 0.3, 0.0]), sa, np.array([1.0, 1.0, 0.4, 0.4, 1.0]), sb)
    # unoccluded / blocked lit side / wrap only = openness / no light = 1 / half and half
    assert np.allclose(v, [1.0, 0.0, 0.4, 1.0, 0.5])


def test_convex_point_keeps_its_wrap_band():
    """A sphere's point past the fill's terminator: no Lambert part, the wrap's excess takes the openness (1 on a
    convex surface) - OCC_REF keeps the band, unlike the key's lifted lookup on its own facets."""
    dirs = om.disc_directions((0.0, 0.0, 1.0), 0.3, 64)
    n = np.array([[math.sin(math.radians(110.0)), 0.0, math.cos(math.radians(110.0))]])
    sa, sb = om.light_weights(n, np.array([0.43]), dirs)
    assert sb[0] > 0.0
    assert om.light_visibility(np.array([0.0]), sa, np.array([1.0]), sb)[0] == pytest.approx(1.0)


# -- directions --------------------------------------------------------------------------------------------------------

def test_disc_directions_on_the_cap():
    l = np.array([0.3, 0.5, 0.8])
    l /= np.linalg.norm(l)
    d = om.disc_directions(l, 0.45, 64)
    assert d.shape == (64, 3)
    assert np.allclose(np.linalg.norm(d, axis=1), 1.0)
    cos_sigma = math.sqrt(1.0 - (0.45 * om.S_MAX) ** 2)
    assert (d @ l).min() >= cos_sigma - 1e-9
    m = d.mean(axis=0)
    assert np.dot(m / np.linalg.norm(m), l) > 0.999


def test_disc_directions_size_zero_is_the_light():
    l = np.array([0.0, 0.0, 1.0])
    assert np.allclose(om.disc_directions(l, 0.0, 16), l)


def test_fibonacci_sphere_even():
    d = om.fibonacci_sphere(512)
    assert np.allclose(np.linalg.norm(d, axis=1), 1.0)
    assert abs(d.mean(axis=0)).max() < 0.01
    up = (d[:, 1] > 0).sum()
    assert 240 <= up <= 272  # each hemisphere about half of the directions


# -- regions -----------------------------------------------------------------------------------------------------------

def test_region_mask_holds_its_centre_and_its_mirror():
    for region in om.REGIONS:
        for (c, r) in region.all_spheres():
            p = np.array([c, np.add(c, (r * 0.99, 0.0, 0.0)), np.add(c, (r * 1.01, 0.0, 0.0))])
            assert region.mask(p).tolist() == [True, True, False], region.name
        c, _r = region.spheres[0]
        assert region.mask(np.array([[-c[0], c[1], c[2]]]))[0], region.name


def test_region_mask_respects_valid():
    region = om.REGIONS[0]
    c = np.array(region.spheres[0][0])
    pos = np.tile(c, (2, 3, 1))
    valid = np.array([[True, False, True], [False, False, True]])
    assert np.array_equal(region.mask(pos, valid), valid)


def test_regions_do_not_overlap():
    spheres = [(name, np.array(c), r) for region in om.REGIONS for name in [region.name]
               for c, r in region.all_spheres()]
    for i, (na, ca, ra) in enumerate(spheres):
        for nb, cb, rb in spheres[i + 1:]:
            if na != nb:
                assert np.linalg.norm(ca - cb) > ra + rb, (na, nb)


def test_region_masks_disjoint_and_complete():
    rng = np.random.default_rng(5)
    centres = [np.array(c) for region in om.REGIONS for c, _ in region.all_spheres()]
    pos = np.concatenate([c + rng.normal(scale=0.05, size=(400, 3)) for c in centres]).reshape(40, -1, 3)
    valid = rng.random(pos.shape[:2]) > 0.1
    masks = om.region_masks(pos, valid)
    stack = np.stack(list(masks.values()))
    assert stack.sum(axis=0).max() <= 1
    assert not np.any(stack & ~valid)
    for region in om.REGIONS:
        assert np.array_equal(masks[region.name], region.mask(pos, valid))
        assert masks[region.name].any()


# -- candidate a -------------------------------------------------------------------------------------------------------

def _plane_surface(z: float, offset: float):
    xs, ys = np.meshgrid(np.linspace(0, 1, 4), np.linspace(0, 1, 4))
    pos = np.stack([xs.ravel() + offset, ys.ravel(), np.full(16, z)], axis=1)
    tris = []
    for j in range(3):
        for i in range(3):
            a, b, c, d = j * 4 + i, j * 4 + i + 1, (j + 1) * 4 + i + 1, (j + 1) * 4 + i
            tris += [[a, b, c], [a, c, d]]
    return SimpleNamespace(positions=pos, triangles=np.array(tris + [[-1, -1, -1]]))


def test_locate_and_interpolate_a_linear_field():
    s0, s1 = _plane_surface(0.0, 0.0), _plane_surface(0.5, 0.0)
    rng = np.random.default_rng(6)
    prims = rng.integers(0, 18, 200)
    which_true = rng.integers(0, 2, 200)
    pts = []
    for p, w in zip(prims, which_true):
        s = (s0, s1)[w]
        bary = rng.dirichlet((1, 1, 1))
        pts.append(bary @ s.positions[s.triangles[p]])
    pts = np.array(pts)
    which, weights, dist = om.locate(pts, prims, [s0, s1])
    assert np.array_equal(which, which_true)
    assert dist.max() < 1e-9
    field = [s.positions @ np.array([2.0, -1.0, 3.0]) + 0.5 for s in (s0, s1)]
    got = om.interpolate(field, which, weights, prims, [s0, s1])
    assert np.allclose(got, pts @ np.array([2.0, -1.0, 3.0]) + 0.5)


# -- candidate b -------------------------------------------------------------------------------------------------------

def _camera(w: int, h: int):
    view = np.identity(4)
    view[2, 3] = -3.0  # the camera at z = +3 looking down -z
    f = 1.0 / math.tan(math.radians(20.0))
    near, far = 0.1, 10.0
    proj = np.zeros((4, 4))
    proj[0, 0], proj[1, 1] = f / (w / h), f
    proj[2, 2], proj[2, 3], proj[3, 2] = -(far + near) / (far - near), -2 * far * near / (far - near), -1.0
    return view.T.reshape(-1), proj.T.reshape(-1)


def _plane_gbuffer(w: int, h: int, view, proj):
    """A plane z = 0 filling the view, facing the camera."""
    V, P = (np.asarray(m).reshape(4, 4).T for m in (view, proj))
    ys, xs = np.mgrid[0:h, 0:w]
    ndc = np.stack([(xs + 0.5) / w * 2 - 1, 1 - (ys + 0.5) / h * 2], -1)
    inv = np.linalg.inv(P @ V)
    near = np.concatenate([ndc, -np.ones((h, w, 1)), np.ones((h, w, 1))], -1) @ inv.T
    far = np.concatenate([ndc, np.ones((h, w, 1)), np.ones((h, w, 1))], -1) @ inv.T
    near, far = near[..., :3] / near[..., 3:], far[..., :3] / far[..., 3:]
    t = -near[..., 2] / (far[..., 2] - near[..., 2])
    pos = near + t[..., None] * (far - near)
    nrm = np.zeros_like(pos)
    nrm[..., 2] = 1.0
    return pos, nrm


def test_ssao_open_plane_is_unoccluded():
    w, h = 48, 32
    view, proj = _camera(w, h)
    pos, nrm = _plane_gbuffer(w, h, view, proj)
    ao = om.ssao(pos, nrm, np.ones((h, w), bool), view, proj, radius=0.3, samples=16)
    assert ao.min() == pytest.approx(1.0)


def test_ssao_sees_a_wall_in_front():
    """The same plane with a slab hovering just above its left half: those pixels see the slab (the visible surface),
    the right half's points near the slab's edge are occluded by it (< 1), far right stays open."""
    w, h = 48, 32
    view, proj = _camera(w, h)
    pos, nrm = _plane_gbuffer(w, h, view, proj)
    slab = pos[..., 0] < 0.0
    pos2 = pos.copy()
    pos2[slab, 2] = 0.15
    ao = om.ssao(pos2, nrm, np.ones((h, w), bool), view, proj, radius=0.3, samples=32, blur=1)
    edge = (~slab) & (pos[..., 0] < 0.1)
    assert ao[edge].mean() < 0.95
    assert ao[pos[..., 0] > 0.6].min() == pytest.approx(1.0)


# -- metrics -----------------------------------------------------------------------------------------------------------

def test_region_metrics_reach():
    today = np.full((4, 4, 3), 100, np.uint8)
    ref = np.full((4, 4, 3), 90, np.uint8)
    half = np.full((4, 4, 3), 95, np.uint8)
    m = np.ones((4, 4), bool)
    assert om.region_metrics(ref, ref, today, m)["reach"] == pytest.approx(1.0)
    r = om.region_metrics(half, ref, today, m)
    assert r["reach"] == pytest.approx(0.5)
    assert r["bias"] == pytest.approx(5.0)
    assert om.region_metrics(today, today, today, m)["reach"] is None
