"""The Face Mapping room's panel in the real pyglet window (xvfb) with the real `install_handlers` and the imgui layer:
regression for the 2026-12-20 Praxistest (AD-051 §17.6) — `face_map` was missing from `imgui_layer.PANEL_USABLE_OWNERS`,
so while the room's own interaction session owned the keys, `_over_panel` was always `False` for every point, and every
panel click (even „Raum schließen“, only reachable through Esc) fell through to `Application` instead of ImGui. Placing
and moving an anchor on the inset kept working, because that path is the session's own viewport handling (AD-051 §5),
not an ImGui panel click.

Needs pyglet, imgui-bundle and a display: `xvfb-run -a python -m pytest tests/test_gui_face_map_window.py -q` (own
process, like `test_gui_imgui_window.py`; skipped inside a combined run that already switched pyglet to headless).
"""

from __future__ import annotations

import time
from dataclasses import replace
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401

pytest.importorskip("imgui_bundle")
pyglet = pytest.importorskip("pyglet")

try:
    import main as production  # importiert pyglet.window
except Exception as exc:  # kein Display
    pytest.skip(f"kein GL/Display: {exc}", allow_module_level=True)

from mirai import face_mapping_files as fmf  # noqa: E402
from mirai.application import Application  # noqa: E402

from tests.test_gui_imgui_window import _center, _click, _frame, run  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCENE = ROOT / "scenes" / "Gollum_Head_09_angry_test.mirai.json"
HEAD_INDEX = 7  # the head's place in the file's object list (file id 9); same scene/index as test_face_map_room.py

pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum Head_09 scene is not in this checkout")


def _head(app):
    return list(app.scene.objects.values())[HEAD_INDEX]


@pytest.fixture(scope="module")
def built():
    """One full build, headless (as `test_face_map_room.built`): its mapping and cache, reused below so the window
    test opens the room from cache instead of waiting on a real build."""
    app = Application()
    app.init_scene("cube")
    app.set_viewport_size(1200, 800)
    app.load_scene("file", scene_path=str(SCENE))
    assert app.scene.edit_object is _head(app)
    assert app.face_map_refusal() is None, app.face_map_refusal()
    assert app.open_face_map()
    room = app.face_map
    t0 = time.perf_counter()
    while room.worker.busy or room._pending_propose or room._repropose is not None:
        assert time.perf_counter() - t0 < 120.0, "the build did not finish"
        time.sleep(0.02)
        app.update_viewport(1 / 60)
    out = {"mapping": room.mapping, "cache": dict(room.document.cache)}
    app.close_face_map()
    app.shutdown()
    return out


def test_panel_buttons_reach_the_room_through_the_real_gui_path_including_raum_schliessen(built):
    """Regression (Manu, 2026-12-20 Praxistest): every click in the Face Mapping panel, including „Raum schließen“,
    used to fall through to `Application` because `_over_panel` saw `interaction_owner == "face_map"` outside
    `PANEL_USABLE_OWNERS` and treated the whole room as a gesture in progress."""
    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    try:
        app.load_scene("file", scene_path=str(SCENE), **production.GL_TYPES)
        app.set_viewport_size(window.width, window.height)
        head = _head(app)
        mapping = replace(built["mapping"], object_id=head.id)
        app.face_map.set_document(fmf.FaceMapDocument(mapping, fmf.OK, cache=dict(built["cache"])))
        assert app.open_face_map(), app.status_message
        assert app.interaction_owner == "face_map"
        _frame(window, 3)
        assert layer.face_map is not None and "face_map" in layer._drawn  # the room's own tab is open and drawn
        assert ("fm_close", 0) in layer.item_rects
        px, py = _center(layer.item_rects[("fm_close", 0)])
        # the regression itself: before the fix this was False for every point inside the panel while the room was open
        assert layer._over_panel(px, window.height - py)
        _click(window, (px, py))
        _frame(window, 2)
        assert not app.face_map_open, app.status_message  # "Raum schließen" actually closed the room
    finally:
        layer.close()
        window.close()


def test_the_regions_part_of_the_panel_draws_and_its_clicks_reach_the_room(built):
    """AD-052: the mode switch „Regionen“, the region list and a lock checkbox through the real ImGui path (catches
    imgui-bundle call errors the headless panel model cannot)."""
    from mirai.controllers import face_map_room as fr

    try:
        window, app, layer = run.build(argv=["cube"])
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    try:
        app.load_scene("file", scene_path=str(SCENE), **production.GL_TYPES)
        app.set_viewport_size(window.width, window.height)
        head = _head(app)
        mapping = replace(built["mapping"], object_id=head.id)
        app.face_map.set_document(fmf.FaceMapDocument(mapping, fmf.OK, cache=dict(built["cache"])))
        assert app.open_face_map(), app.status_message
        _frame(window, 3)
        assert ("fm_mode_regions", 0) in layer.item_rects
        _click(window, _center(layer.item_rects[("fm_mode_regions", 0)]))
        _frame(window, 3)
        room = app.face_map
        assert room.mode == fr.MODE_REGIONS, app.status_message
        for key in ("fm_link", "fm_rs_brow_R", "fm_rl_brow_R", "fm_rg_brow_R"):
            assert (key, 0) in layer.item_rects, key
        steps = len(app.history)
        _click(window, _center(layer.item_rects[("fm_rl_brow_R", 0)]))
        _frame(window, 2)
        assert room.mapping.regions.locked("brow_R") and room.mapping.regions.locked("brow_L")
        assert len(app.history) == steps + 1
        _click(window, _center(layer.item_rects[("fm_rs_nose", 0)]))
        _frame(window, 2)
        assert room.active_region == "nose"
        assert app.face_map_open
    finally:
        layer.close()
        window.close()
