"""AD-042 M4a (§19) headless (TraceStore): the outline seam's validation, the session values and their clamping, the
push to the viewport (camera view only), the scene-file round trip (a file before M4a reads the defaults), the panel
model."""

from __future__ import annotations

import json

import pytest

import tests._bootstrap  # noqa: F401

from gui import likeness_model as lm
from mirai.application import Application
from mirai.controllers import likeness as likeness_ctl
from viewport import outline as O
from viewport.outline import Outline

WIDTH, HEIGHT = 800, 600


@pytest.fixture
def app() -> Application:
    app = Application()
    app.init_scene("cube")
    app.frame_scene()
    app.set_viewport_size(WIDTH, HEIGHT)
    return app


def test_the_seam_validates_its_values():
    assert Outline() == Outline(style="outer", colour=(0.0, 1.0, 1.0), width=1, threshold=0.02, mask_alpha=0.5)
    for bad in ({"style": "glow"}, {"colour": (1.0, 0.0)}, {"colour": (1.0, 2.0, 0.0)}, {"width": 3},
                {"width": True}, {"threshold": 0.0}, {"threshold": float("nan")}, {"mask_alpha": 1.5}):
        with pytest.raises(ValueError):
            Outline(**bad)
    # the controller's names are the seam's
    assert likeness_ctl.OUTLINE_STYLES == O.STYLES and likeness_ctl.OUTLINE_WIDTHS == O.WIDTHS


def test_the_outline_reaches_the_viewport_in_the_camera_view_only(app):
    assert app.viewport.outline is None
    assert app.set_likeness_outline(on=True)  # free view: stored, nothing drawn
    assert app.viewport.outline is None
    assert app.new_likeness_camera() and app.look_through(0)
    assert app.viewport.outline == Outline()
    assert app.set_likeness_outline(style="inner", colour="magenta", width=2, threshold=0.05)
    assert app.viewport.outline == Outline(style="inner", colour=(1.0, 0.0, 1.0), width=2, threshold=0.05)
    assert app.set_likeness_outline(style="mask")
    assert app.viewport.outline.style == "mask"
    assert not app.set_likeness_outline(style="mask")  # no change
    assert app.set_likeness_outline(on=False)
    assert app.viewport.outline is None
    assert app.set_likeness_outline(on=True)
    assert app.viewport.outline is not None
    assert app.leave_camera_view()
    assert app.viewport.outline is None and app.viewport.backdrop is None
    assert app.look_through(0) and app.viewport.outline is not None


def test_the_values_are_checked_and_clamped(app):
    session = app.likeness
    assert app.set_likeness_outline(threshold=5.0) and session.outline_threshold == 0.2
    assert app.set_likeness_outline(threshold=0.0) and session.outline_threshold == 0.002
    for bad in ({"style": "glow"}, {"colour": "red"}, {"width": 3}, {"width": True}, {"threshold": float("inf")}):
        assert not app.set_likeness_outline(**bad)
        assert "Umriss" in app.status_message
    assert (session.outline_style, session.outline_colour, session.outline_width) == ("outer", "cyan", 1)
    with pytest.raises(TypeError):
        app.set_likeness_outline(alpha=0.3)


def test_the_outline_round_trips_and_an_older_file_reads_the_defaults(app, tmp_path):
    assert app.new_likeness_camera()
    assert app.set_likeness_outline(on=True, style="inner", colour="yellow", width=2, threshold=0.04)
    scene = tmp_path / "scenes" / "head.mirai.json"
    assert app.save_scene_file(scene), app.status_message
    data = json.loads(scene.read_text(encoding="utf-8"))
    section = data["view"]["likeness"]
    assert section["format"] == 1
    assert {k: section[k] for k in section if k.startswith("outline")} == {
        "outline": True, "outline_style": "inner", "outline_colour": "yellow", "outline_width": 2,
        "outline_threshold": 0.04}
    app.init_scene("cube")
    assert not app.likeness.outline  # a scene replacement resets the view values
    app.load_scene("file", scene_path=scene)
    s = app.likeness
    assert (s.outline, s.outline_style, s.outline_colour, s.outline_width, s.outline_threshold) == (
        True, "inner", "yellow", 2, 0.04)
    for key in [k for k in section if k.startswith("outline")]:
        section.pop(key)
    old = tmp_path / "scenes" / "m2.mirai.json"
    old.write_text(json.dumps(data), encoding="utf-8")
    app.load_scene("file", scene_path=old)
    s = app.likeness
    assert (s.outline, s.outline_style, s.outline_colour, s.outline_width, s.outline_threshold) == (
        False, "outer", "cyan", 1, likeness_ctl.OUTLINE_THRESHOLD_DEFAULT)
    # unknown values read the defaults
    section.update(outline=True, outline_style="glow", outline_colour="red", outline_width=7, outline_threshold=9.0)
    old.write_text(json.dumps(data), encoding="utf-8")
    app.load_scene("file", scene_path=old)
    s = app.likeness
    assert (s.outline, s.outline_style, s.outline_colour, s.outline_width, s.outline_threshold) == (
        True, "outer", "cyan", 1, 0.2)


def test_the_panel_model_shows_the_outline_values(app):
    assert app.new_likeness_camera()
    st = lm.state(app)
    assert (st.outline, st.outline_style, st.outline_colour, st.outline_width) == (False, "outer", "cyan", 1)
    assert app.set_likeness_outline(on=True, style="mask", colour="magenta", width=2, threshold=0.1)
    st = lm.state(app)
    assert (st.outline, st.outline_style, st.outline_colour, st.outline_width, st.outline_threshold) == (
        True, "mask", "magenta", 2, 0.1)
    assert set(lm.OUTLINE_STYLE_LABELS) == set(likeness_ctl.OUTLINE_STYLES)
    assert set(lm.OUTLINE_COLOUR_LABELS) == set(likeness_ctl.OUTLINE_COLOURS)
    assert set(lm.OUTLINE_WIDTH_LABELS) == set(likeness_ctl.OUTLINE_WIDTHS)
