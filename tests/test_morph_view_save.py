"""C2 (animation audit 2026-12-05): saving while a morph target's editing view is open must write the same document as
with the view closed - the rig included. `MorphController.document_scene()` rebuilds the scene without the view object
through `Scene.from_objects`, which takes objects only; the scene-level values (`rig`, `morph_targets`, `animation`) must
come along. Headless, on `scenes/Gollum_Head_01.mirai.json` (a rigged head)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401
from tests.interaction_trace import HEIGHT, OVERLAYS, WIDTH, Driver

SCENE = Path(__file__).resolve().parents[1] / "scenes" / "Gollum_Head_01.mirai.json"
pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the rigged Gollum scene is not in this checkout")


def _load(path: Path):
    app = Driver("cube").app
    app.load_scene("file", scene_path=path, **OVERLAYS)
    app.set_viewport_size(WIDTH, HEIGHT)
    app.update_viewport(0)
    return app


@pytest.fixture
def app():
    app = _load(SCENE)
    assert app.scene.rig is not None and app.scene.rig.bones
    lid = app.create_morph_target()
    assert lid is not None
    assert app.set_morph_weight(40, lid)
    return app


def test_the_document_scene_of_an_open_view_keeps_the_scene_values(app):
    assert app.edit_morph_target() and app.morph_view_open
    scene = app._morph.document_scene()
    assert scene is not app.scene  # the rebuilt document, without the view object
    assert scene.rig is app.scene.rig
    assert scene.morph_targets is app.scene.morph_targets
    assert scene.animation is app.scene.animation


def test_saving_with_the_view_open_writes_the_rig_and_the_morph_data(app, tmp_path):
    closed, opened = tmp_path / "closed.mirai.json", tmp_path / "open.mirai.json"
    assert app.save_scene_file(closed)
    assert app.edit_morph_target() and app.morph_view_open
    assert app.save_scene_file(opened)
    a, b = json.loads(closed.read_text()), json.loads(opened.read_text())
    assert b["rig"] is not None
    assert b["rig"] == a["rig"]
    assert b["version"] == a["version"]
    assert b["objects"] == a["objects"]  # the base's morph layers included; the view object is not written
    assert b["view"]["morph"]["weights"] == a["view"]["morph"]["weights"] != []

    loaded = _load(opened)
    assert loaded.scene.rig == app.scene.rig
    assert not loaded.morph_view_open
