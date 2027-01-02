"""AD-040 §15.19 (Manu 2027-01-02, „In Close-Ups wird ohne wandernder Key gerendert“): a jittered-key sample too long for
one piece is drawn in horizontal bands, one per due tick, instead of losing the jittered key.

- the mean of a refinement in bands is the mean of one in whole samples, bit for bit; the maps render once per sample;
- while sample 0's bands arrive the last frame stays; a depth under the mean that is sample 0's in both cases;
- an input in the middle of a sample starts again cleanly; the GL state (scissor) is left as found;
- the room: a sample of 243 ms keeps the jittered key and goes to three bands, one far beyond the bands drops it.

Needs a real GL context, in its own process: `xvfb-run -a python -m pytest tests/test_gl_lookdev_bands.py -q`."""

from __future__ import annotations

import dataclasses

import tests._bootstrap  # noqa: F401

import numpy as np
import pytest

pyglet = pytest.importorskip("pyglet", reason="pyglet not installed")

from tests.test_gl_eye_light import _eye_scene  # noqa: E402
from tests.test_gl_lookdev_accum import _meshes  # noqa: E402
from tests.test_gl_lookdev_quality import ALL, _open, _settle, _tick  # noqa: E402
from tests.test_gl_lookdev_shadow import SIZE, gl_window, head_app  # noqa: E402,F401
from tests.test_gl_lookdev_stage3 import STAGE3, WORKING  # noqa: E402
from tests.test_gl_lookdev_stored import DEPTH_UNITS, QUALITY, _release  # noqa: E402
from viewport import lookdev_quality as lq  # noqa: E402


def _step(gl_window, viewport, bands: int) -> tuple:
    viewport.sync()
    viewport.set_lookdev_config(STAGE3, key=viewport.lookdev_signature((SIZE, SIZE), QUALITY), sample=True,
                                bands=bands)
    return _meshes(gl_window, viewport)


def _working_frame(gl_window, viewport) -> np.ndarray:
    """An interactive frame under the refinement's own signature, as the room draws it (its quality key is the same)."""
    viewport.sync()
    viewport.set_lookdev_config(WORKING, key=viewport.lookdev_signature((SIZE, SIZE), QUALITY))
    return _meshes(gl_window, viewport)


def test_a_refinement_in_bands_is_the_refinement_in_whole_samples(gl_window):
    from gui.imgui_layer import snapshot_gl_state

    means, shown, renders = {}, {}, {}
    for bands in (1, 3):
        viewport = _eye_scene(gl_window, wrap=None, key=0.6, fill=0.8, env=1.0)
        try:
            _working_frame(gl_window, viewport)
            state = snapshot_gl_state()
            for _ in range(lq.KEY_SAMPLES * bands):
                shown[bands] = _step(gl_window, viewport, bands)
            accum = viewport.lookdev_pass.accum
            assert accum.n == accum.adds == lq.KEY_SAMPLES and accum.band == (0, 1)
            assert snapshot_gl_state() == state
            means[bands] = accum.read()
            renders[bands] = (viewport.lookdev_pass.sample_map.renders, viewport.lookdev_pass.eye_env.renders)
        finally:
            _release(viewport)
    assert np.array_equal(means[1], means[3])
    assert all(np.array_equal(a, b) for a, b in zip(shown[1], shown[3]))  # the image and the depth under it
    assert renders[1] == renders[3]


def test_the_last_frame_stays_until_sample_0_is_whole_and_an_input_starts_again(gl_window):
    viewport = _eye_scene(gl_window, key=0.6, fill=0.8, env=1.0)
    try:
        working = _working_frame(gl_window, viewport)
        accum = None
        for band in (1, 2):
            frame = _step(gl_window, viewport, 3)
            accum = viewport.lookdev_pass.accum
            assert accum.n == 0 and accum.band == (band, 3)
            assert np.array_equal(frame[0], working[0])
            assert np.abs(frame[1] - working[1]).max() <= DEPTH_UNITS * 2.0 ** -24  # the depth round trip
        _step(gl_window, viewport, 3)
        assert accum.n == 1
        _step(gl_window, viewport, 3)
        assert accum.band == (1, 3)
        # an input in the middle of sample 1: a working frame of the new light, then sample 0 from its first band
        state = viewport.lookdev_state
        turned = dataclasses.replace(state, rotation=state.rotation + 30.0)
        viewport.set_shading("lookdev", turned)
        fresh = _working_frame(gl_window, viewport)
        assert not np.array_equal(fresh[0], working[0])
        frame = _step(gl_window, viewport, 3)
        assert accum.n == 0 and accum.band == (1, 3) and np.array_equal(frame[0], fresh[0])
        # no working frame of this light (the stored one is another's): sample 0 in one piece
        viewport.set_shading("lookdev", state)
        _step(gl_window, viewport, 3)
        assert accum.n == 1 and accum.band == (0, 1)
    finally:
        _release(viewport)


def _slow_gpu(app, sample_ms: float) -> list:
    """The room's GPU times replaced: every sample costs `sample_ms`, a band its share. Returns the tags seen."""
    viewport, seen = app.viewport, []
    take = viewport.take_lookdev_gpu_times

    def times():
        out = [(tag, sample_ms / (tag[4] if len(tag) > 3 else 1)) for tag, _ms in take() if isinstance(tag, tuple)]
        seen.extend(tag for tag, _ms in out)
        return out

    viewport.take_lookdev_gpu_times = times
    return seen


@pytest.mark.parametrize("sample_ms, kept, bands", [(243.0, True, 3), (900.0, True, 8), (2000.0, False, 1)])
def test_the_room_splits_a_slow_sample_instead_of_dropping_the_jittered_key(gl_window, head_app, sample_ms, kept, bands):
    app = head_app
    _open(gl_window, app, effects=ALL, tier="hoch", refine=True, idle_tier="maximal")
    if app.viewport.lookdev_timer_available() is False:
        pytest.skip("no GPU timer in this context")
    seen = _slow_gpu(app, sample_ms)
    for _ in range(400):
        _tick(gl_window, app, 0.1)
        if app.lookdev_activity == lq.CONVERGED and (kept or app.lookdev.ceiling.drops):
            break
    room = app.lookdev
    assert app.lookdev_activity == lq.CONVERGED
    assert ("key_samples" not in room.ceiling.drops) == kept, room.quality_status()
    assert ("ohne Wandernder Key" in room.quality_status()) == (not kept)
    if kept:
        assert app.viewport.lookdev_config.key_samples and room.scheduler.bands == bands
        assert {tag[4] for tag in seen if len(tag) > 3} == {bands}
