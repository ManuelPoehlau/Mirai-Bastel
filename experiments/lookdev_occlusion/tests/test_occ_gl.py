"""GL checks of the occlusion study on Gollum_Head_08 as saved (xvfb; skipped without pyglet / a display through the
repo-root conftest): OCC_REF with zero occluders (every depth map empty) is today's render exactly; the per-term
images add up to today; the region masks hold pixels in Manu's view; the real maps do occlude (the inner ear); the
patch compiles without a GL error and `uninstall` restores production's functions."""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("pyglet")

import occ_gl as og  # noqa: E402
import occ_math as om  # noqa: E402
import run  # noqa: E402


def test_uninstall_restores_production():
    """Runs first (before the module fixture installs the patch)."""
    from viewport import eye_shaders, lookdev_optics, lookdev_pass, lookdev_shadow

    def current():
        return (lookdev_pass.skin_sources, eye_shaders.shell_sources, lookdev_optics.frame_uniforms,
                lookdev_shadow.KeyShadow.update)

    before = current()
    og.install()
    assert all(a is not b for a, b in zip(current(), before))
    og.uninstall()
    assert current() == before


@pytest.fixture(scope="module")
def room():
    og.install()
    window, app = og.build_app(run.SCENE, (512, 384))
    capture = og.Capture(window.get_framebuffer_size())
    og.prepare(window, app, capture)
    g = run.gbuffer(window, app, capture)
    yield window, app, capture, g
    capture.release()
    og.uninstall()
    window.close()


def _visibility(app, g, empty: bool, count: int = 24):
    p = g["pos"][g["ys"], g["xs"]]
    n = g["nrm"][g["ys"], g["xs"]]
    maps = og.DepthMaps(1024)
    dirs = om.fibonacci_sphere(count)
    contents = {"Dramatic": run.env_radiance(dirs, app.lookdev.studio)}
    try:
        acc = run.accumulate(maps, p, n, dirs, contents, {}, empty, lambda text: None)
    finally:
        maps.release()
    return om.ratio(acc["env:Dramatic"].num, acc["env:Dramatic"].den)


def test_zero_occluders_give_today_exactly(room):
    window, app, capture, g = room
    terms = run.term_images(window, app, capture)
    v_env = _visibility(app, g, empty=True)
    assert np.array_equal(v_env, np.ones_like(v_env))
    occ = om.compose(terms["full"], {t: terms[t] for t in om.OCCLUDED_TERMS},
                     {t: run.to_image(v_env if t == "env" else np.ones_like(v_env), g) for t in om.OCCLUDED_TERMS})
    assert np.array_equal(occ, terms["full"])


def test_terms_add_up_to_today(room):
    window, app, capture, g = room
    saved = app.lookdev.studio
    app.set_lookdev_studio_preset("Soft Studio")  # all three lights on and a bright environment
    try:
        og.settle(window, app, capture)
        terms = run.term_images(window, app, capture)
    finally:
        app._set_lookdev_studio_state(saved)
        og.settle(window, app, capture)
    v = g["valid"]
    total = terms["k1"] + terms["fill"] + terms["rim"] + terms["env"]
    assert np.abs(total - terms["full"])[v].max() < 1e-5 * max(1.0, terms["full"][v].max())
    for name in ("fill", "rim", "env"):
        assert terms[name][v].max() > 0.0, name
    assert np.allclose(terms["key"] + terms["back"], terms["k1"])


def test_region_masks_hold_pixels_in_manus_view(room):
    _window, _app, _capture, g = room
    masks = om.region_masks(g["pos"], g["valid"])
    for region in om.REGIONS:
        assert masks[region.name].sum() > 50, region.name


def test_real_maps_occlude_the_inner_ear(room):
    _window, app, _capture, g = room
    v_env = run.to_image(_visibility(app, g, empty=False), g)
    ear = om.region_masks(g["pos"], g["valid"])["inner_ear"]
    assert v_env[ear].mean() < 0.8
    assert v_env[g["valid"]].mean() > v_env[ear].mean()


def test_patch_compiles_without_gl_error(room):
    window, app, capture, _g = room
    for patch in (og.Patch(), og.Patch(nolift=True), og.Patch(back=0.0), og.Patch(gbuffer="mat")):
        og.render(window, app, capture, patch)
    og.use(app, og.Patch())
    assert og.gl_state_ok()
