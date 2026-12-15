"""AD-040 §15.4 / §15.12 (LD-3b Stage 3), the pure part: the one helper that describes a refinement sample's key
(`lookdev_optics.key_sample_frame`), the key's disc (`key_cap_directions`) and its intensity scale, and the eye
program's SOFT_CENTRE variant (Q-LD3B-6) as source text.

- S3-1 (pure part): exactly the seven key entries change, each equal to `frame_uniforms` of a studio whose key points
  along the sample (intensity scaled, size as given); fill, rim, studio unchanged; the frame and its lists untouched;
  `frame_uniforms` writes its key through the same helper, bit for bit what it wrote before.
- Q-LD3B-6 as source: SOFT_CENTRE changes only the soft highlight's arguments; without it every source is the one
  before (the pins in `test_gl_eye_pass.py` hold).

GL gates (S3-1's map count and cached frame, S3-3, S3-4, S3-2) are in `test_gl_lookdev_stage3.py`."""

from __future__ import annotations

import copy
import dataclasses
import math

import tests._bootstrap  # noqa: F401

import numpy as np
import pytest

from viewport import eye_optics as eo
from viewport import eye_shaders as es
from viewport import lookdev_optics as lo
from viewport.lookdev_shaders import AREA_SIN_MAX

KEY_LISTS = ("u_ld_light_dir", "u_ld_light_color", "u_ld_light_size")
KEY_ALIASES = ("u_key_dir", "u_key_color", "u_ld_key_up", "u_ld_key_right")


def _state(az=35.0, el=40.0, intensity=1.3, size=0.45, **kw) -> lo.LookdevState:
    values = dict(preset="test", studio=lo.EYE_STUDIO, key=lo.StudioLight(True, intensity, az, el, 5200.0, size),
                  fill=lo.StudioLight(True, 0.4, -60.0, 10.0, 7000.0, 0.3), rim=lo.StudioLight(True, 0.7, 160.0, 25.0,
                                                                                               6500.0, 0.2),
                  rotation=20.0, exposure=0.5)
    values.update(kw)
    return lo.LookdevState(**values)


def _direction(state, az, el) -> np.ndarray:
    return lo.studio_frame(state) @ eo.local_direction(az, el)


@pytest.mark.parametrize("turn", [(0.0, 0.0), (12.0, -7.0), (-25.0, 15.0)], ids=["centre", "rim", "diagonal"])
def test_a_sample_frame_is_the_frame_of_a_studio_with_the_key_turned(turn):
    """S3-1: the sample's frame = `frame_uniforms` of the studio with the key at the sample's direction, size 0 and
    `scale` x the intensity, in exactly the seven key entries; everything else is the frame's own value."""
    state = _state()
    frame = lo.frame_uniforms(state)
    before = copy.deepcopy(frame)
    scale = lo.key_sample_scale(state.key.size)
    turned = dataclasses.replace(state, key=dataclasses.replace(state.key, azimuth=state.key.azimuth + turn[0],
                                                                elevation=state.key.elevation + turn[1],
                                                                intensity=state.key.intensity * scale, size=0.0))
    want = lo.frame_uniforms(turned)
    sample = lo.key_sample_frame(frame, _direction(state, turned.key.azimuth, turned.key.elevation), scale, 0.0)
    assert set(sample) == set(frame)
    changed = set()
    for name, value in sample.items():
        if name in KEY_LISTS:
            assert np.allclose(value[0], want[name][0], atol=1e-12), name
            assert value[1:] == frame[name][1:], name  # fill and rim untouched
            assert value is not frame[name]
            if value[0] != frame[name][0]:
                changed.add(f"{name}[0]")
        elif name in KEY_ALIASES:
            assert np.allclose(value, want[name], atol=1e-12), name
            if value != frame[name]:
                changed.add(name)
        else:
            assert value == frame[name], name
    expected = set(lo.KEY_ENTRIES) if turn != (0.0, 0.0) else \
        {"u_ld_light_color[0]", "u_ld_light_size[0]", "u_key_color"}
    assert changed == expected
    assert sample["u_key_color"] == sample["u_ld_light_color"][0]  # one light: the alias is the shared entry
    assert frame == before  # the frame and its lists untouched


def test_the_frame_writes_its_key_through_the_helper_bit_for_bit():
    """§15.12.2 item 2: `frame_uniforms`' key entries are the ones it wrote before the helper (the direction, its
    `key_frame`, the light's colour and size), bit for bit; scale 1 and the key's own direction change nothing."""
    state = _state()
    frame = lo.frame_uniforms(state)
    d = lo.light_directions(state)[0]
    up, right = lo.key_frame(d)
    assert frame["u_key_dir"] == tuple(float(c) for c in d) == frame["u_ld_light_dir"][0]
    assert frame["u_ld_key_up"] == tuple(float(c) for c in up)
    assert frame["u_ld_key_right"] == tuple(float(c) for c in right)
    assert frame["u_key_color"] == state.key.colour() == frame["u_ld_light_color"][0]
    assert frame["u_ld_light_size"][0] == state.key.size
    assert lo.key_sample_frame(frame, d, 1.0, state.key.size) == frame


def test_the_disc_and_the_intensity_scale():
    """§15.4: the Vogel spiral on the key's cap (sin sigma = size x sin 40°), unit directions inside the cap and about
    its centre; size 0 = the key itself; the scale 2 / (1 + cos sigma) (1 at size 0, about 1.13 at size 1)."""
    key = np.array([0.3, 0.6, 0.7]) / np.linalg.norm([0.3, 0.6, 0.7])
    for size, n in ((0.25, 16), (0.45, 16), (1.0, 32)):
        dirs = lo.key_cap_directions(key, size, n)
        assert dirs.shape == (n, 3)
        assert np.allclose(np.linalg.norm(dirs, axis=1), 1.0)
        cos_sigma = math.sqrt(1.0 - (size * AREA_SIN_MAX) ** 2)
        assert (dirs @ key >= cos_sigma - 1e-12).all()
        mean = dirs.mean(axis=0)
        assert np.degrees(np.arccos(np.clip(mean @ key / np.linalg.norm(mean), -1, 1))) < 0.15 * np.degrees(
            np.arcsin(size * AREA_SIN_MAX))
        assert len({tuple(np.round(d, 9)) for d in dirs}) == n
    assert np.allclose(lo.key_cap_directions(key, 0.0, 8), key)
    assert lo.key_sample_scale(0.0) == 1.0
    assert lo.key_sample_scale(1.0) == pytest.approx(2.0 / (1.0 + math.cos(math.radians(40.0))))


def test_the_soft_centre_variant_changes_only_the_soft_highlights_arguments():
    """Q-LD3B-6 (AD-040 §15.12.4): SOFT_CENTRE needs LOOKDEV and LOOK; it declares the three uniforms and replaces the
    key's direction and area frame in the soft highlight's `area_key` - and nothing else (the line diff: every line of
    the plain source stays, the added code lines are the three declarations and the soft `area_key` call(s), behind
    `#ifdef SOFT_CENTRE`); without it the source is the one before (the eye pins hold, `test_gl_eye_pass.py`)."""
    locations = {"position": 0, "normal": 1}
    for ld_shadow in (False, True):
        args = (locations, "V3", 0, "studio", False, False, True, True, False, True, ld_shadow, True)
        plain = es.shell_sources(*args)[1][0]
        centred = es.shell_sources(*args, soft_centre=True)[1][0]
        assert plain == es.shell_sources(*args, soft_centre=False)[1][0]
        assert centred.startswith("#version 330 core\n") and "#define SOFT_CENTRE 1\n" in centred
        assert [line for line in plain.splitlines() if line not in centred.splitlines()] == []
        added = [line.strip() for line in centred.splitlines() if line not in plain.splitlines()]
        code = [line for line in added if line and not line.startswith(("//", "#"))]
        soft = "area_key(reflect(-v, n), u_soft_dir, u_soft_up, u_soft_right, roughness);"
        calls = (["float w = ld_key_vis * " + soft] if ld_shadow else []) + ["float w = " + soft]  # `#ifdef LD_SHADOW`
        assert code == ["uniform vec3 u_soft_dir;", "uniform vec3 u_soft_up;", "uniform vec3 u_soft_right;"] + calls, \
            code
        assert "#define SOFT_CENTRE 1" in added and "#ifdef SOFT_CENTRE" in added
    # never without the room or without a look
    off = (locations, "V3", 0, "studio", False, False, False, False, False, True, False, False)
    assert es.shell_sources(*off, soft_centre=True) == es.shell_sources(*off)
    worklight = (locations, "V3", 0, "studio", False, False, True, True, False, False, False, False)
    assert es.shell_sources(*worklight, soft_centre=True) == es.shell_sources(*worklight)


# -- AD-040 §15.14: the skin highlight's direction sets (B, Manu 2026-12-15) ------------------------------------------

@pytest.mark.parametrize("size, count", [(0.25, 16), (0.45, 16), (1.0, 32), (0.45, 64), (1.0, 128)])
def test_the_highlight_sets_are_the_fine_vogel_set_split_near_each_sample(size, count):
    """§15.14: `key_spec_sets` gives every sample `KEY_SPEC_DIRECTIONS` directions; together exactly the Vogel set of
    count x 4 (no direction twice, none missing), each near its own sample (local: within two cells of the fine set's
    spacing), deterministic."""
    from viewport.lookdev_shaders import KEY_SPEC_DIRECTIONS

    key = np.array([0.3, 0.6, 0.7]) / np.linalg.norm([0.3, 0.6, 0.7])
    sets = lo.key_spec_sets(key, size, count)
    m = KEY_SPEC_DIRECTIONS
    assert m == 4 and sets.shape == (count, m, 3)
    fine = lo.key_cap_directions(key, size, count * m)
    got = sorted(tuple(np.round(d, 9)) for d in sets.reshape(-1, 3))
    assert got == sorted(tuple(np.round(d, 9)) for d in fine)
    centres = lo.key_cap_directions(key, size, count)
    half = math.asin(size * AREA_SIN_MAX)
    cell = half / math.sqrt(count)  # a sample's cell radius on the disc
    for k in range(count):
        angles = np.arccos(np.clip(sets[k] @ centres[k], -1.0, 1.0))
        assert angles.max() < 2.0 * cell, (k, np.degrees(angles.max()), np.degrees(cell))
    assert np.array_equal(sets, lo.key_spec_sets(key, size, count))
    assert np.allclose(lo.key_spec_sets(key, 0.0, 8), key)


def test_a_sample_frame_carries_its_highlight_set_only_when_given():
    """§15.14: `key_sample_frame(..., spec_dirs)` adds `u_ld_key_spec_dirs` (the set, as tuples) and changes nothing
    else; without it the frame is the one before (Stage 3's point key)."""
    state = _state()
    frame = lo.frame_uniforms(state)
    d = lo.light_directions(state)[0]
    sets = lo.key_spec_sets(d, 0.45, 16)
    plain = lo.key_sample_frame(frame, d, 1.1, 0.0)
    assert "u_ld_key_spec_dirs" not in plain
    withset = lo.key_sample_frame(frame, d, 1.1, 0.0, sets[3])
    assert withset.pop("u_ld_key_spec_dirs") == [tuple(float(c) for c in v) for v in sets[3]]
    assert withset == plain


def test_the_key_spec_set_variant_changes_only_the_key_highlight():
    """§15.14: KEY_SPEC_SET is a flag of the skin program (last in its key); without it every skin source is the one
    before (the pins in `test_lookdev_shaders.py` hold); with it the source declares the set and the key's highlight
    is `ld_key_spec_set`, the shadowed copy too."""
    from viewport import lookdev_shaders as ls

    locations = {"position": 0, "normal": 1}
    for kw in ({}, {"shadow": True}, {"shadow": True, "dual_lobe": True, "soft_shadow": True}):
        plain = ls.skin_sources(locations, True, True, **kw)
        assert plain == ls.skin_sources(locations, True, True, key_spec=False, **kw)
        assert "KEY_SPEC_SET" not in plain[2][1] + plain[2][0] and "u_ld_key_spec_dirs" not in plain[2][0]
        spec = ls.skin_sources(locations, True, True, key_spec=True, **kw)
        assert spec[:2] == plain[:2]
        fragment = spec[2][0]
        assert "#define KEY_SPEC_SET 1" in fragment
        assert "uniform vec3 u_ld_key_spec_dirs[LD_KEY_SPEC_N];" in fragment
        assert "float ld_key_spec = ld_key_spec_set(n, v, rough, u_f0);" in fragment
        # every line of the plain source stays
        assert [line for line in plain[2][0].splitlines() if line not in fragment.splitlines()] == []
        if kw.get("shadow"):
            assert "+ (1.0 - vis) * ld_key_spec);" in fragment
