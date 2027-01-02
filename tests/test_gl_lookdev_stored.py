"""AD-040 §15.2 (LD-3b Stage 1): the stored frame in the real GL path - the gates S1-1 … S1-6 of §15.7.

- S1-1: the composite equals the rendered frame (colour bit-identical, depth within 2 units of 2^-24 on llvmpipe), with
  and without the wire and a hover highlight;
- S1-2: Settling and Converged with an unchanged signature draw no skin, eye, shadow-depth or backdrop;
- S1-3: the backdrop photo behind (serial, corners, opacity, placement, wipe) and the Worklight draw's values change the
  signature (G-6 rows in `test_gl_lookdev_quality.py`), the next frame renders; every `self.` input of
  `_render_lookdev` is covered by a signature row or the stored frame's key (the build rule of §3.1);
- S1-4: no key → no stored frame is created or used; the Worklight creates none;
- S1-5: a resize reallocates and renders; the feature check forced off draws today's frame, without a status line;
- S1-6: the GL state after a composite as found (I-4).

Needs a real GL context, in its own process: `xvfb-run -a python -m pytest tests/test_gl_lookdev_stored.py -q`."""

from __future__ import annotations

import ast
import dataclasses
import inspect

import tests._bootstrap  # noqa: F401

import numpy as np
import pytest

pyglet = pytest.importorskip("pyglet", reason="pyglet not installed")

from tests.test_gl_lookdev_shadow import (BOX, SIZE, _box, _full_state, _ground, _state, _viewport,  # noqa: E402,F401
                                          gl_window, head_app)
from tests.test_gl_lookdev_quality import ALL, _open, _settle, _tick  # noqa: E402
from mirai.viewport.camera import OrbitCamera  # noqa: E402
from viewport import lookdev_features  # noqa: E402
from viewport import lookdev_optics as lo  # noqa: E402
from viewport import lookdev_quality as lq  # noqa: E402
from viewport.backdrop import FRONT, Backdrop, gate_corners  # noqa: E402

QUALITY = ("hoch", False, "hoch", "every")
#: llvmpipe's depth round trip through `gl_FragDepth` (0 on the reference PC, reassessment §14.2).
DEPTH_UNITS = 2.0


def _read(rect=(0, 0, SIZE, SIZE)) -> tuple[np.ndarray, np.ndarray]:
    """Colour (RGB, row 0 = bottom) and depth (float) of `rect` of the current framebuffer."""
    from pyglet import gl

    gl.glFinish()
    x, y, w, h = rect
    colour = (gl.GLubyte * (w * h * 3))()
    depth = (gl.GLfloat * (w * h))()
    gl.glPixelStorei(gl.GL_PACK_ALIGNMENT, 1)
    gl.glReadPixels(x, y, w, h, gl.GL_RGB, gl.GL_UNSIGNED_BYTE, colour)
    gl.glReadPixels(x, y, w, h, gl.GL_DEPTH_COMPONENT, gl.GL_FLOAT, depth)
    assert gl.glGetError() == gl.GL_NO_ERROR
    return (np.frombuffer(bytes(colour), np.uint8).reshape(h, w, 3).astype(int),
            np.frombuffer(bytes(depth), np.float32).reshape(h, w).astype(np.float64))


def _render(gl_window, viewport, rect=(0, 0, SIZE, SIZE)) -> tuple[np.ndarray, np.ndarray]:
    """One frame as `main.py` draws it (clear, sync, render: meshes + overlays)."""
    from pyglet import gl

    gl_window.switch_to()
    gl.glViewport(*rect)
    gl.glClearColor(0.0, 0.0, 0.0, 1.0)
    gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
    viewport.sync()
    viewport.render()
    out = _read(rect)
    gl.glViewport(0, 0, SIZE, SIZE)
    return out


def _app_frame(gl_window, app, dt: float = 0.0):
    gl_window.switch_to()
    app.update_viewport(dt)
    return _render(gl_window, app.viewport)


def _counts(viewport) -> dict:
    """The draw counters of the LookDev step: skin objects, eyes, shadow-map renders, cube prefilters, backdrop draws,
    and the stored frame's copies / composites / allocations."""
    passes = viewport.lookdev_pass
    stored = passes.stored
    accum = passes.accum  # AD-040 §15.3: a refinement's mean is composited too
    return {"skin": passes.draws,
            "eyes": viewport.eye_pass.draws if viewport._eye_pass is not None else 0,
            "depth": sum(s.renders for s in (passes.shadow, passes.shadow_max) if s is not None),
            "cube": sum(c.prefilters for c in (passes.cube, passes.cube_max) if c is not None),
            "backdrop": getattr(viewport, "photo_draws", 0),
            "stores": stored.stores if stored is not None else 0,
            "composites": (stored.composites if stored is not None else 0) + (accum.composites if accum else 0),
            "samples": accum.adds if accum is not None else 0,
            "allocations": stored.allocations if stored is not None else 0}


def _diff(before: dict, after: dict) -> dict:
    return {k: after[k] - before[k] for k in after}


def _scene(gl_window):
    """The G-6 scene: ground, a box with a LookDraw and an eye entry, LookDev with every effect, the eye in "full"."""
    from mirai.eye_object import DEFAULT_EYE, cornea_triangles, shell_mesh
    from viewport.eye_pass import EyeDraw
    from viewport.material import DEFAULT_FINISH

    camera = OrbitCamera(target=(0.0, 0.2, 0.0), distance=5.5, yaw=0.3, pitch=0.75)
    viewport = _viewport(gl_window, {"ground": _ground(), "box": _box(*BOX)}, camera)
    grey = (0.6, 0.6, 0.6)
    eye_model = [0.4, 0, 0, 0, 0, 0.4, 0, 0, 0, 0, 0.4, 0, 0.5, 0.3, 0.6, 1.0]
    viewport.set_object_entry("eye", shell_mesh(DEFAULT_EYE), grey, model_matrix=eye_model, finish=DEFAULT_FINISH,
                              eye=EyeDraw(DEFAULT_EYE, None, grey, DEFAULT_FINISH, cornea_triangles()))
    viewport.set_eye_display(tier="full")
    viewport.set_shading("lookdev", _state(effects=ALL, studio=lo.EYE_STUDIO, env_intensity=1.0))
    draw_image = viewport.backdrop_pass.draw_image

    def counted(backdrop):  # the photo's draws (the pass's own counter also counts the gate, an overlay)
        viewport.photo_draws = getattr(viewport, "photo_draws", 0) + 1
        return draw_image(backdrop)

    viewport.backdrop_pass.draw_image = counted
    return viewport


def _keyed(viewport, config=lq.RenderConfig(ALL, 1024, "every", 64), size=(SIZE, SIZE)) -> None:
    """What the room's `quality_step` does each tick: the configuration with this tick's signature as the key."""
    viewport.sync()
    viewport.set_lookdev_config(config, key=viewport.lookdev_signature(size, QUALITY))


def _release(viewport) -> None:
    for entry in list(viewport.object_entries):
        viewport.remove_object_entry(entry)
    if viewport._lookdev_pass is not None:
        viewport._lookdev_pass.release()
    if viewport._eye_pass is not None:
        viewport._eye_pass.release()
    if viewport._backdrop_pass is not None:
        viewport._backdrop_pass.release()


def _photo(serial: int = 1, **changes) -> Backdrop:
    gate = (0.8, 0.6)
    image = np.zeros((8, 8, 4), np.uint8)
    image[..., 0] = 40 * serial % 256
    image[..., 1] = 200
    image[..., 3] = 255
    return dataclasses.replace(Backdrop(gate, image=image, image_serial=serial, corners=gate_corners(gate)), **changes)


# -- S1-1: the composite is the rendered frame -------------------------------------------------------------------------

@pytest.mark.parametrize("overlay", ["none", "wire", "hover", "wire+hover"])
def test_the_composite_is_the_rendered_frame(gl_window, head_app, overlay):
    """§15.7 S1-1 in the room: a Converged frame composited from the stored frame equals the same frame rendered -
    colour bit-identical, depth within `DEPTH_UNITS` - with the overlays drawn over it (the wire and a hover highlight
    switch the edit mesh's polygon offset: the stored frame is taken again, never composited with the other depth)."""
    app = head_app
    _open(gl_window, app, ALL, tier="hoch")
    viewport = app.viewport
    wire_was = app.display.wireframe_overlay
    try:
        app.set_lookdev_wire("wire" in overlay)
        if "hover" in overlay:
            viewport.selection.hovered = app.scene.mesh.all_edge_ids()[0]
            viewport.on_selection_changed()
            viewport.sync()
            assert viewport._edge_highlight  # the hover switches the edit mesh's polygon offset
        app.jaw(11.0)
        _app_frame(gl_window, app)
        for _ in range(40):
            _app_frame(gl_window, app, 0.1)
            if app.lookdev_activity == lq.CONVERGED:
                break
        assert app.lookdev_activity == lq.CONVERGED
        before = _counts(viewport)
        composited, composited_depth = _render(gl_window, viewport)
        delta = _diff(before, _counts(viewport))
        assert delta["composites"] == 1 and delta["stores"] == 0 and delta["skin"] == 0, delta
        viewport.lookdev_pass.stored.invalidate()
        before = _counts(viewport)
        rendered, rendered_depth = _render(gl_window, viewport)
        delta = _diff(before, _counts(viewport))
        assert delta["stores"] == 1 and delta["composites"] == 0 and delta["skin"] > 0, delta
        assert np.array_equal(composited, rendered), int(np.abs(composited - rendered).max())
        units = np.abs(composited_depth - rendered_depth).max() / 2.0 ** -24
        assert units <= DEPTH_UNITS, units
        assert (rendered_depth < 1.0).mean() > 0.05  # the head covers part of the frame
        if "wire" in overlay:
            assert viewport.wire_drawn()
    finally:
        viewport.selection.hovered = None
        viewport.on_selection_changed()
        app.set_lookdev_wire(wire_was)
        app.close_lookdev()


def test_the_overlays_meet_the_composited_depth_after_the_wire_switches(gl_window, head_app):
    """S1-1, the order the artist meets it: Converged without the wire, then the wire on (an overlay: the signature is
    unchanged, the room stays still). If the drawn store's polygon offset moves with it, the stored frame is taken again,
    else it is composited; either way the wire sits as on a rendered frame."""
    app = head_app
    _open(gl_window, app, ALL, tier="hoch")
    viewport = app.viewport
    wire_was = app.display.wireframe_overlay
    try:
        app.set_lookdev_wire(False)
        _settle(gl_window, app)
        _app_frame(gl_window, app, 0.1)
        drawn = viewport.surface_render_mesh or viewport.render_mesh
        offset = drawn.store.polygon_offset
        app.set_lookdev_wire(True)
        before = _counts(viewport)
        shown, _ = _app_frame(gl_window, app, 0.1)
        assert app.lookdev_activity == lq.CONVERGED
        moved = drawn.store.polygon_offset != offset
        delta = _diff(before, _counts(viewport))
        assert (delta["stores"], delta["composites"]) == ((1, 0) if moved else (0, 1)), delta
        composited, _ = _app_frame(gl_window, app, 0.1)
        viewport.lookdev_pass.stored.invalidate()
        rendered, _ = _render(gl_window, viewport)
        assert np.array_equal(shown, rendered) and np.array_equal(composited, rendered)
    finally:
        app.set_lookdev_wire(wire_was)
        app.close_lookdev()


def test_a_polygon_offset_change_takes_the_stored_frame_again(gl_window):
    """§15.2: the stores' polygon offset (the wire, an edge highlight) is no input of the signature but moves the depth
    the overlays test against - a change takes the stored frame again; the composite then carries the new depth."""
    viewport = _scene(gl_window)
    _keyed(viewport)
    _render(gl_window, viewport)
    _keyed(viewport)
    _, plain_depth = _render(gl_window, viewport)
    store = viewport.object_entries["box"].store
    store.set_draw_style(flat=False, polygon_offset=True)
    _keyed(viewport)
    signature = viewport._lookdev_key
    before = _counts(viewport)
    shifted, shifted_depth = _render(gl_window, viewport)
    assert _diff(before, _counts(viewport))["stores"] == 1
    _keyed(viewport)
    assert viewport._lookdev_key == signature  # the signature did not change: the room stays still
    before = _counts(viewport)
    again, again_depth = _render(gl_window, viewport)
    assert _diff(before, _counts(viewport))["composites"] == 1
    assert np.array_equal(again, shifted)
    assert np.abs(again_depth - shifted_depth).max() / 2.0 ** -24 <= DEPTH_UNITS
    assert not np.array_equal(shifted_depth, plain_depth)
    _release(viewport)


# -- S1-2: no draws while still ----------------------------------------------------------------------------------------

def test_a_still_frame_draws_no_skin_eye_or_depth(gl_window):
    """§15.7 S1-2 with every kind of draw in the frame (skin with the shadow and the cube, an eye, the backdrop photo):
    the first keyed frame renders and stores; every following frame with an unchanged signature composites - zero
    skin, eye, shadow-map, cube and backdrop draws."""
    viewport = _scene(gl_window)
    viewport.set_backdrop(_photo())
    _keyed(viewport)
    before = _counts(viewport) if viewport._lookdev_pass is not None else None
    first, _ = _render(gl_window, viewport)
    counts = _counts(viewport)
    assert counts["stores"] == 1 and counts["composites"] == 0
    assert counts["skin"] > 0 and counts["eyes"] > 0 and counts["backdrop"] > 0 and counts["depth"] > 0
    assert before is None or before["stores"] == 0
    for _ in range(4):
        _keyed(viewport)
        before = _counts(viewport)
        again, _ = _render(gl_window, viewport)
        assert _diff(before, _counts(viewport)) == {"skin": 0, "eyes": 0, "depth": 0, "cube": 0, "backdrop": 0,
                                                     "stores": 0, "composites": 1, "samples": 0,
                                                     "allocations": 0}
        assert np.array_equal(again, first)
    _release(viewport)


@pytest.mark.parametrize("refine", [False, True], ids=["refine-off", "refine-maximal"])
def test_settling_and_converged_composite_in_the_room(gl_window, head_app, monkeypatch, refine):
    """S1-2 through the app: after a change, Settling (the interactive configuration) and Converged composite; with
    „In Ruhe verfeinern“ (Maximal) Refine renders the refinement's `REFINE_SAMPLES` samples, at most one per frame,
    the frames between composite the mean so far (AD-040 §15.3), and Converged composites the mean."""
    app = head_app
    # whole samples: llvmpipe's first one takes ~0.3 s (shader JIT) and would put the next in bands (§15.19, its own test)
    monkeypatch.setattr(lq, "band_count", lambda sample_ms, limit_ms: 1)
    _open(gl_window, app, ALL, tier="hoch", refine=refine, idle_tier="maximal")
    viewport = app.viewport
    try:
        app.jaw(12.5)
        _app_frame(gl_window, app, 1 / 60)
        assert app.lookdev_activity == lq.INTERACTIVE
        rendered = {}
        for _ in range(40):
            before = _counts(viewport)
            _app_frame(gl_window, app, 0.1)
            delta = _diff(before, _counts(viewport))
            state = app.lookdev_activity
            rendered.setdefault(state, []).append(delta["skin"] > 0)
            if delta["skin"] == 0:
                assert delta["composites"] == 1 and delta["eyes"] == delta["depth"] == delta["cube"] == 0, delta
            if state == lq.CONVERGED and len(rendered[state]) >= 3:
                break
        assert rendered[lq.SETTLING] and not any(rendered[lq.SETTLING])
        assert not any(rendered[lq.CONVERGED])
        if refine:
            # the scheduler spaces the samples (the frames between composite the mean so far)
            n = viewport.lookdev_config.samples  # AD-040 §15.4: Maximal's whole jittered key, `KEY_SAMPLES`
            assert sum(rendered[lq.REFINE]) == n == lq.KEY_SAMPLES == viewport.lookdev_pass.accum.n
    finally:
        app.close_lookdev()


# -- S1-3: the signature's new rows; the next frame renders; the build rule ------------------------------------------

def test_a_backdrop_change_renders_the_next_frame(gl_window):
    """§15.7 S1-3: every value of the photo behind the meshes - serial, corners, opacity, placement, wipe - renders the
    next frame (and the stored frame is taken again); the gate alone and a change of a photo in front do not."""
    viewport = _scene(gl_window)
    viewport.set_backdrop(_photo())
    _keyed(viewport)
    _render(gl_window, viewport)
    photo = _photo()
    for name, changed in (("serial", _photo(2)), ("corners", _photo(2, corners=gate_corners((0.7, 0.5)))),
                          ("opacity", _photo(2, corners=gate_corners((0.7, 0.5)), opacity=0.5)),
                          ("wipe", _photo(2, corners=gate_corners((0.7, 0.5)), opacity=0.5, wipe=0.1)),
                          ("placement", _photo(2, corners=gate_corners((0.7, 0.5)), opacity=0.5, wipe=0.1,
                                               placement=FRONT))):
        _keyed(viewport)
        shown, _ = _render(gl_window, viewport)
        viewport.set_backdrop(changed)
        _keyed(viewport)
        before = _counts(viewport)
        after, _ = _render(gl_window, viewport)
        delta = _diff(before, _counts(viewport))
        assert delta["stores"] == 1 and delta["composites"] == 0 and delta["skin"] > 0, (name, delta)
        assert not np.array_equal(shown, after), name
        photo = changed
    # in front: an overlay - its opacity changes the frame, never the stored step
    viewport.set_backdrop(dataclasses.replace(photo, opacity=0.25))
    _keyed(viewport)
    before = _counts(viewport)
    _render(gl_window, viewport)
    assert _diff(before, _counts(viewport))["composites"] == 1
    viewport.set_backdrop(Backdrop((0.8, 0.6)))  # the gate alone: an overlay
    _keyed(viewport)
    _render(gl_window, viewport)  # the photo in front left the overlays: the meshes are unchanged
    before = _counts(viewport)
    _keyed(viewport)
    _render(gl_window, viewport)
    assert _diff(before, _counts(viewport))["composites"] == 1
    _release(viewport)


def test_a_change_after_the_tick_renders_the_draw(gl_window):
    """§15.2: the viewport rebuilds the signature at the draw, so input that arrives after the tick that built the
    room's key (pyglet schedules the redraw apart from `_tick`) never shows the stored frame under new overlays."""
    viewport = _scene(gl_window)
    _keyed(viewport)
    first, _ = _render(gl_window, viewport)
    _keyed(viewport)
    viewport.render_mesh.camera.orbit(0.2, 0.0)  # after the key: the draw must see it
    viewport.on_camera_changed(aspect=1.0)
    before = _counts(viewport)
    moved, _ = _render(gl_window, viewport)
    assert _diff(before, _counts(viewport))["stores"] == 1 and not np.array_equal(first, moved)
    before = _counts(viewport)
    _keyed(viewport)
    again, _ = _render(gl_window, viewport)
    assert _diff(before, _counts(viewport))["composites"] == 1 and np.array_equal(again, moved)
    _release(viewport)


#: Every `self.` name `_render_lookdev` (and the backdrop slot it calls) reads, and what keeps the stored frame honest
#: about it (AD-040 §3.1's build rule, §15.2): a new name fails this test until it has a signature row (and a G-6 row)
#: or a reason here.
RENDER_INPUTS = {
    "_casts_key_shadow": "per object: its LookDraw and display (objects rows)",
    "_draw_backdrop_image": "the backdrop row (`_backdrop_signature`)",
    "_edit_look": "objects row 'edit'",
    "_entry_draw_order": "the objects rows (their order)",
    "_entry_looks": "objects rows (LookDraw + paint revision)",
    "_eye_entries": "objects rows (EyeDraw)",
    "_lookdev_config": "the stored frame's key (`_stored_frame_key`)",
    "_sync_material_slots": "LookDraw regions / region faces and the mesh layout",
    "entry_surface_render_meshes": "objects rows (id, revisions, model)",
    "eye_display": "the eye display row",
    "flat": "the worklight row (light rig, finish, flat, region tint): Flat draws the `FLAT` skin variant",
    "eye_pass": "draws the EyeDraw with the eye display",
    "lookdev_effects": "the effects rows (studio + wanted) and the feature report",
    "lookdev_frame": "the studio state and the camera",
    "lookdev_pass": "env_spec and the feature report rows",
    "lookdev_state": "the studio state row",
    "object_entries": "objects rows",
    "render_mesh": "the camera row and the edit object's row",
    "show_faces": "the edit object shown row",
    "_backdrop": "the backdrop row",
    "_backdrop_gl": "the store type (fixed per viewport)",
    "_capture_backdrop": "a capture never stores or composites",
    "_capturing": "a capture never stores or composites",
    "backdrop_pass": "draws the backdrop row's photo",
}


def test_every_input_of_the_lookdev_step_has_a_signature_row():
    """§3.1's build rule (G-6 / S1-3): the `self.` names `_render_lookdev` and its backdrop slot read are the ones
    `RENDER_INPUTS` accounts for."""
    from viewport.viewport import Viewport

    names = set()
    for method in (Viewport._render_lookdev, Viewport._draw_backdrop_image):
        tree = ast.parse(inspect.getsource(method).strip().replace("\n    ", "\n"))
        names |= {n.attr for n in ast.walk(tree)
                  if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "self"}
    assert names - set(RENDER_INPUTS) == set(), "a new input of the LookDev step needs a signature row (AD-040 §3.1)"


# -- S1-4: no key, no stored frame -------------------------------------------------------------------------------------

def test_without_a_key_no_stored_frame_is_created_or_used(gl_window):
    """§15.7 S1-4: a viewport without the room's key (a probe, a test, `set_lookdev_config(None)` or a configuration
    without a key) renders every frame and creates no stored frame; dropping the key drops the stored frame."""
    viewport = _scene(gl_window)
    viewport.set_lookdev_config(lq.RenderConfig(ALL, 1024, "every", 64))
    _render(gl_window, viewport)
    _render(gl_window, viewport)
    passes = viewport.lookdev_pass
    assert passes.stored is None and passes.draws > 0
    viewport.set_lookdev_config(None)
    draws = passes.draws
    _render(gl_window, viewport)
    assert passes.stored is None and passes.draws > draws
    _keyed(viewport)
    _render(gl_window, viewport)
    stored = passes.stored
    assert stored is not None and stored.valid
    viewport.set_lookdev_config(None)
    assert not stored.valid
    draws = passes.draws
    _render(gl_window, viewport)
    assert stored.composites == 0 and passes.draws > draws
    _release(viewport)
    assert passes.stored is None


def test_the_worklight_and_a_closed_room_create_and_use_no_stored_frame(gl_window, head_app):
    """S1-4 / Q4 through the app: the Worklight before and after the room creates no LookDev pass or stored frame;
    closing the room drops the key and the stored frame."""
    app = head_app
    for _ in range(3):
        _app_frame(gl_window, app, 1 / 60)
    assert app.viewport._lookdev_pass is None
    _open(gl_window, app, ALL, tier="hoch")
    _settle(gl_window, app)
    stored = app.viewport.lookdev_pass.stored
    assert stored is not None and stored.valid and stored.composites > 0
    app.close_lookdev()
    _app_frame(gl_window, app, 1 / 60)
    assert app.viewport._lookdev_key is None and not stored.valid
    composites = stored.composites
    for _ in range(3):
        _app_frame(gl_window, app, 1 / 60)
    assert stored.composites == composites and app.viewport.shading == "worklight"


# -- S1-5: resize, the feature check off -------------------------------------------------------------------------------

def test_a_resize_reallocates_and_renders(gl_window):
    """§15.7 S1-5: a new viewport rectangle (size or origin) renders and is taken again; a new size reallocates both
    textures; the composite in an offset rectangle equals its render."""
    viewport = _scene(gl_window)
    _keyed(viewport)
    _render(gl_window, viewport)
    stored = viewport.lookdev_pass.stored
    assert stored.allocations == 1 and stored.size == (SIZE, SIZE)
    for rect, allocations in (((0, 0, SIZE - 32, SIZE - 16), 2), ((16, 8, SIZE - 32, SIZE - 16), 2),
                              ((0, 0, SIZE, SIZE), 3)):
        viewport.on_camera_changed(aspect=rect[2] / rect[3])
        _keyed(viewport, size=rect[2:])
        before = _counts(viewport)
        rendered, rendered_depth = _render(gl_window, viewport, rect)
        assert _diff(before, _counts(viewport))["stores"] == 1, rect
        assert stored.allocations == allocations and stored.rect == rect
        _keyed(viewport, size=rect[2:])
        before = _counts(viewport)
        composited, composited_depth = _render(gl_window, viewport, rect)
        assert _diff(before, _counts(viewport))["composites"] == 1, rect
        assert np.array_equal(composited, rendered), rect
        assert np.abs(composited_depth - rendered_depth).max() / 2.0 ** -24 <= DEPTH_UNITS
    _release(viewport)


def test_without_the_feature_the_room_draws_every_frame_without_a_status_line(gl_window, monkeypatch):
    """S1-5: the `stored_frame` check forced off - no stored frame, every keyed frame renders and is today's frame;
    no status line (it changes no pixel)."""
    with_feature = _scene(gl_window)
    _keyed(with_feature)
    _render(gl_window, with_feature)
    _keyed(with_feature)
    expected, expected_depth = _render(gl_window, with_feature)  # composited
    assert with_feature.lookdev_pass.stored.composites == 1
    _release(with_feature)

    monkeypatch.setitem(lookdev_features.CHECKS, "stored_frame", lambda: False)
    viewport = _scene(gl_window)
    for _ in range(3):
        _keyed(viewport)
        draws = viewport._lookdev_pass.draws if viewport._lookdev_pass is not None else 0
        got, got_depth = _render(gl_window, viewport)
        assert viewport.lookdev_pass.draws > draws
        assert np.array_equal(got, expected)
        assert np.abs(got_depth - expected_depth).max() / 2.0 ** -24 <= DEPTH_UNITS
    passes = viewport.lookdev_pass
    assert passes.stored is None and passes.features.stored_frame is False
    assert passes.features.status_lines() == ()
    assert viewport.take_lookdev_notices() == []
    _release(viewport)


def test_the_feature_check_passes_and_leaves_the_framebuffer_and_state(gl_window):
    """The check itself (`lookdev_stored.check`): true in this context, the default framebuffer's pixels and the GL
    state as found."""
    from pyglet import gl

    from viewport.lookdev_stored import check

    gl_window.switch_to()
    gl.glViewport(0, 0, SIZE, SIZE)
    gl.glClearColor(0.25, 0.5, 0.75, 1.0)
    gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
    colour, depth = _read()
    state = _full_state()
    assert check() is True
    assert _full_state() == state
    after_colour, after_depth = _read()
    assert np.array_equal(after_colour, colour) and np.array_equal(after_depth, depth)


# -- S1-6: the GL state ------------------------------------------------------------------------------------------------

def test_a_composite_leaves_the_gl_state_as_found(gl_window):
    """§15.7 S1-6 / I-4: a composited frame - program, VAO, framebuffers, viewport, depth and blend state, units 0-7
    and the composite's units 13 / 14 - as found (the state a rendered frame leaves, G-8)."""
    from pyglet import gl

    def units():
        out = {}
        active = gl.GLint()
        gl.glGetIntegerv(gl.GL_ACTIVE_TEXTURE, active)
        for unit in (13, 14):
            gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
            bound = gl.GLint()
            gl.glGetIntegerv(gl.GL_TEXTURE_BINDING_2D, bound)
            out[unit] = bound.value
        gl.glActiveTexture(active.value)
        return out

    viewport = _scene(gl_window)
    _keyed(viewport)
    _render(gl_window, viewport)
    for _ in range(2):
        _keyed(viewport)
        gl.glUseProgram(0)
        gl.glEnable(gl.GL_SCISSOR_TEST)
        gl.glEnable(gl.GL_BLEND)
        gl.glDepthFunc(gl.GL_LEQUAL)
        gl.glPolygonOffset(0.5, 0.25)
        before, before_units = _full_state(), units()
        composites = viewport.lookdev_pass.stored.composites
        viewport.sync()
        viewport._render_meshes()
        assert viewport.lookdev_pass.stored.composites == composites + 1
        assert _full_state() == before and units() == before_units
        assert gl.glGetError() == gl.GL_NO_ERROR
        gl.glDisable(gl.GL_SCISSOR_TEST)
        gl.glDisable(gl.GL_BLEND)
        gl.glDepthFunc(gl.GL_LESS)
        gl.glPolygonOffset(0.0, 0.0)
    _release(viewport)
