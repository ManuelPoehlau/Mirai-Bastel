"""AD-042 M5a (§20) headless (TraceStore): the photo marks - the inverse of the photo fit, a mark on the same photo pixel
through rotation / shift / crop / mirror / „90° drehen“, the tool „Merkpunkte setzen“ in the interaction slot, the name
list, the draw items, the scene-file round trip (a file before M5a reads without marks) and the panel model."""

from __future__ import annotations

import json
import math

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401

from gui import likeness_model as lm
from mirai import likeness_marks as M
from mirai.application import Application
from mirai.controllers.likeness_marks_tool import PhotoMarksSession
from mirai.interaction.input import Input
from mirai.iris_import import encode_png
from mirai.viewport import photo_fit as F

WIDTH, HEIGHT = 800, 600
LMB = Input("mouse", "LEFT")
ESC = Input("key", "ESCAPE")


@pytest.fixture
def app() -> Application:
    app = Application()
    app.init_scene("cube")
    app.frame_scene()
    app.set_viewport_size(WIDTH, HEIGHT)
    return app


def _photo(tmp_path, w: int = 60, h: int = 40, name: str = "photo.png"):
    """Every pixel its own colour (x in red, y in green), so a mark's pixel can be read back."""
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[..., 0] = np.arange(w, dtype=np.uint8)[None, :]
    rgba[..., 1] = np.arange(h, dtype=np.uint8)[:, None]
    rgba[..., 3] = 255
    path = tmp_path / name
    path.write_bytes(encode_png(rgba))
    return path


def _with_photo(app, tmp_path, name: str = "photo.png", look: bool = True) -> int:
    assert app.new_likeness_camera()
    index = len(app.likeness.cameras) - 1
    assert app.load_likeness_photo(index, _photo(tmp_path, name=name))
    for _ in range(3):
        app.update_viewport(0.0)
    assert app.likeness.cameras[index].photo is not None, app.status_message
    if look:
        assert app.look_through(index)
    return index


def _pixel(photo, u: float, v: float) -> tuple[int, int]:
    """The photo pixel under (u, v) on the photo as shown: (red, green) = its source (x, y)."""
    h, w = photo.rgba.shape[:2]
    x, y = min(w - 1, int(u * w)), min(h - 1, int(v * h))
    return int(photo.rgba[y, x, 0]), int(photo.rgba[y, x, 1])


def _click(app, x: float, y: float) -> None:
    app.pointer_motion(x, y)
    app.pointer_press(LMB, x, y)
    app.pointer_release("LEFT", x, y)


def _px(app, index: int, name: str) -> tuple[float, float]:
    return app._likeness_room.mark_points(index)[name]


# -- the pure parts ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("fit", [
    F.PhotoFit(),
    F.PhotoFit(rotation_deg=17.5, offset_x=0.12, offset_y=-0.3),
    F.PhotoFit(rotation_deg=-160.0, cropped=True, scale=2.7, mirror=True),
    F.PhotoFit(offset_x=-0.8, cropped=True, scale=0.15),
])
def test_the_inverse_of_the_photo_fit_is_exact(fit):
    corners = F.photo_corners((0.71, 0.93), 1.6, fit)
    for u, v in ((0.0, 0.0), (1.0, 1.0), (0.25, 0.8), (0.5, 0.5), (-0.3, 1.4)):
        x, y = F.photo_point_ndc(corners, u, v)
        back = F.photo_uv_at(corners, x, y)
        assert math.dist(back, (u, v)) < 1e-9


def test_names_pairs_and_the_next_unset_name():
    names = M.default_names()
    assert len({n.name for n in names}) == len(names) == len(M.SUGGESTIONS)
    assert {n.name for n in names if n.anchor} == {
        "Augenwinkel innen R", "Augenwinkel innen L", "Augenwinkel außen R", "Augenwinkel außen L", "Nasenwurzel",
        "Tragus R", "Tragus L"}
    assert M.pair_of("Mundwinkel L", names) == "Mundwinkel R" and M.pair_of("Mundwinkel R", names) == "Mundwinkel L"
    assert M.pair_of("Nasenspitze", names) is None
    assert M.pair_of("Ohrläppchen L", names + [M.MarkName("Ohrläppchen R")]) == "Ohrläppchen R"
    assert M.next_unset(names, {}, None) == names[0].name
    assert M.next_unset(names, {names[1].name: (0.1, 0.1)}, names[0].name) == names[2].name
    assert M.next_unset(names, {}, names[-1].name) == names[0].name  # wraps
    assert M.next_unset(names, {n.name: (0.5, 0.5) for n in names}, None) is None
    assert M.name_problem("", names) and M.name_problem("x" * 41, names) and M.name_problem("Nasenspitze", names)
    assert M.name_problem("Nasenspitze", names, exclude="Nasenspitze") is None
    assert M.clean_name("  Ohr   oben ") == "Ohr oben"
    for bad in ((1.2, 0.5), (0.5, -0.01), (float("nan"), 0.5), (True, 0.5)):
        with pytest.raises(ValueError):
            M.valid_uv(*bad)


# -- a mark stays on its photo pixel -------------------------------------------------------------------------------


def test_a_mark_stays_on_its_pixel_through_the_fit_and_the_window(app, tmp_path):
    index = _with_photo(app, tmp_path)
    assert app.place_likeness_mark(index, "Nasenspitze", 0.3, 0.7)
    for fit in (dict(rotation_deg=23.0), dict(offset_x=0.2, offset_y=-0.1), dict(mirror=True),
                dict(cropped=True, scale=1.8)):
        assert app.set_likeness_photo_fit(index, **fit)
        x, y = _px(app, index, "Nasenspitze")
        corners = app._likeness_room.photo_corners(index)
        assert math.dist(F.photo_point_ndc(corners, 0.3, 0.7), M.px_to_ndc(x, y, WIDTH, HEIGHT)) < 1e-9
        # and the pixel under the drawn mark is the mark's pixel
        assert math.dist(app._likeness_room.uv_at(index, x, y), (0.3, 0.7)) < 1e-9
    app.set_viewport_size(1000, 500)
    x, y = _px(app, index, "Nasenspitze")
    assert math.dist(app._likeness_room.uv_at(index, x, y), (0.3, 0.7)) < 1e-9


def test_a_quarter_turn_turns_the_marks_with_the_pixels(app, tmp_path):
    index = _with_photo(app, tmp_path)
    cam = app.likeness.cameras[index]
    w, h = cam.photo.size  # pixel centres (a boundary would make the pixel lookup itself ambiguous)
    spots = {"Nasenspitze": (18.5 / w, 28.5 / h), "Kinnspitze": (54.5 / w, 2.5 / h), "Pupille L": (0.5 / w, 39.5 / h)}
    for name, uv in spots.items():
        assert app.place_likeness_mark(index, name, *uv)
    pixels = {name: _pixel(cam.photo, *uv) for name, uv in spots.items()}
    for turn in range(1, 5):
        assert app.turn_likeness_photo(index)
        for name in spots:
            assert _pixel(cam.photo, *cam.marks[name]) == pixels[name], (turn, name)
    for name, uv in spots.items():  # four turns: exactly back
        assert math.dist(cam.marks[name], uv) < 1e-12


# -- the tool -------------------------------------------------------------------------------------------------------


def test_the_tool_places_names_in_order_and_moves_on(app, tmp_path):
    index = _with_photo(app, tmp_path)
    names = [n.name for n in app.likeness.mark_names]
    assert app.start_likeness_marks() and isinstance(app.likeness_marks_tool, PhotoMarksSession)
    assert app.interaction.owner == "likeness_marks"
    _click(app, 400, 300)
    _click(app, 360, 320)
    marks = app.likeness.cameras[index].marks
    assert list(marks) == names[:2]
    assert app.likeness.mark_current == names[2] and "nächster" in app.status_message
    x, y = _px(app, index, names[0])
    assert math.dist((x, y), (400, 300)) < 1e-6
    # choosing a name that is already set and clicking elsewhere moves it
    assert app.set_likeness_mark_current(names[0])
    _click(app, 450, 250)
    assert math.dist(_px(app, index, names[0]), (450, 250)) < 1e-6 and len(marks) == 2


def test_a_press_on_a_mark_drags_it_and_esc_puts_it_back(app, tmp_path):
    index = _with_photo(app, tmp_path)
    assert app.start_likeness_marks()
    _click(app, 400, 300)
    name = app.likeness.mark_names[0].name
    before = app.likeness.cameras[index].marks[name]
    app.pointer_motion(404, 303)
    app.pointer_press(LMB, 404, 303)  # within PICK_PX: takes the mark instead of placing the next name
    app.pointer_drag(30, 0, 434, 303)
    items = app.likeness_mark_items()
    assert [i.state for i in items] == [M.HELD]
    app.key_press(ESC)
    assert app.likeness.cameras[index].marks[name] == before  # back
    app.pointer_release("LEFT", 434, 303)
    assert app.likeness.cameras[index].marks[name] == before and app.likeness_marks_tool is not None
    # a dragged mark that is released stays where it was let go
    app.pointer_press(LMB, 400, 300)
    app.pointer_drag(10, 10, 410, 290)
    app.pointer_release("LEFT", 410, 290)
    assert math.dist(_px(app, index, name), (410, 290)) < 1e-6 and "verschoben" in app.status_message
    # Esc on a new mark while held removes it
    nxt = app.likeness.mark_current
    app.pointer_press(LMB, 300, 350)
    assert nxt in app.likeness.cameras[index].marks
    app.key_press(ESC)
    app.pointer_release("LEFT", 300, 350)
    assert nxt not in app.likeness.cameras[index].marks and app.likeness.mark_current == nxt
    # Esc while nothing is held ends the tool
    app.key_press(ESC)
    assert app.likeness_marks_tool is None and app.interaction.session is None


def test_off_the_photo_and_without_a_name_nothing_is_placed(app, tmp_path):
    index = _with_photo(app, tmp_path)
    assert app.start_likeness_marks()
    _click(app, 3, 3)  # in the passepartout, off the photo
    assert app.likeness.cameras[index].marks == {} and "nicht auf dem Foto" in app.status_message
    assert app.set_likeness_mark_current(None)
    _click(app, 400, 300)
    assert app.likeness.cameras[index].marks == {} and "Namen" in app.status_message


def test_the_tool_needs_the_camera_view_and_a_photo_and_ends_with_it(app, tmp_path):
    assert not app.start_likeness_marks() and "Kameraansicht" in app.status_message
    assert app.new_likeness_camera() and app.look_through(0)
    assert not app.start_likeness_marks() and "Foto" in app.status_message
    index = _with_photo(app, tmp_path)
    assert app.start_likeness_marks()
    assert app.start_likeness_marks()  # already running: nothing changes
    assert app.look_through(0)  # switching cameras keeps it (the refusal lets it through)
    assert app.likeness_marks_tool is not None
    _click(app, 400, 300)
    assert app.likeness.cameras[0].marks == {} and "kein Foto" in app.status_message
    assert app.look_through(index)
    assert app.leave_camera_view()
    assert app.likeness_marks_tool is None and app.interaction.session is None
    # a fixed camera's navigation leaves the camera view: the tool ends with it
    assert app.look_through(index) and app.start_likeness_marks()
    assert app.set_likeness_fixed(index, True)
    app.pointer_press(Input("mouse", "LEFT", frozenset({"alt"})), 400, 300)  # Alt+LMB is not the tool's
    app.pointer_drag(25, 0, 425, 300)
    app.pointer_release("LEFT", 425, 300)
    assert not app.camera_view_open and app.likeness_marks_tool is None
    assert app.likeness.cameras[index].marks == {}


def test_the_tool_lets_navigation_through_and_refuses_other_tools(app, tmp_path):
    from mirai.interaction import commands
    from mirai.interaction.session import RunContext

    _with_photo(app, tmp_path)
    assert app.start_likeness_marks()
    tool = app.likeness_marks_tool
    ctx = RunContext("key")
    for command in (commands.ORBIT, commands.PAN, commands.ZOOM, commands.CANCEL, commands.UNDO):
        assert tool.allows(command, ctx) is None
    for command in (commands.EXTRUDE, commands.DELETE):
        assert tool.allows(command, ctx) is not None
    assert app.end_likeness_marks() and app.status_message == "Merkpunkte: fertig"
    assert not app.end_likeness_marks()


# -- names and the view values -------------------------------------------------------------------------------------


def test_the_name_list(app, tmp_path):
    index = _with_photo(app, tmp_path)
    other = _with_photo(app, tmp_path, name="b.png", look=False)
    assert app.add_likeness_mark_name("  Ohrläppchen   L ")
    assert app.likeness.mark_names[-1] == M.MarkName("Ohrläppchen L") and app.likeness.mark_current == "Ohrläppchen L"
    assert not app.add_likeness_mark_name("Ohrläppchen L") and "gibt es schon" in app.status_message
    assert not app.add_likeness_mark_name("")
    assert app.place_likeness_mark(index, "Ohrläppchen L", 0.1, 0.2)
    assert app.place_likeness_mark(other, "Ohrläppchen L", 0.3, 0.4)
    assert app.rename_likeness_mark_name("Ohrläppchen L", "Ohrläppchen links")
    assert app.likeness.cameras[index].marks == {"Ohrläppchen links": (0.1, 0.2)}
    assert app.likeness.cameras[other].marks == {"Ohrläppchen links": (0.3, 0.4)}
    assert app.likeness.mark_current == "Ohrläppchen links"
    assert not app.rename_likeness_mark_name("Ohrläppchen links", "Nasenspitze")
    assert not app.delete_likeness_mark_name("Ohrläppchen links") and "erst den Merkpunkt" in app.status_message
    assert app.delete_likeness_mark(index, "Ohrläppchen links") and app.delete_likeness_mark(other, "Ohrläppchen links")
    assert not app.delete_likeness_mark(other, "Ohrläppchen links")
    assert app.delete_likeness_mark_name("Ohrläppchen links")
    assert all(n.name != "Ohrläppchen links" for n in app.likeness.mark_names)
    assert app.set_likeness_mark_anchor("Nasenspitze", True) and not app.set_likeness_mark_anchor("Nasenspitze", True)
    assert not app.place_likeness_mark(index, "Gibt es nicht", 0.5, 0.5) and "kein Name" in app.status_message
    assert not app.place_likeness_mark(index, "Nasenspitze", 1.5, 0.5)
    assert app.place_likeness_mark(index, "Nasenspitze", 0.5, 0.5)
    assert app.place_likeness_mark(index, "Kinnspitze", 0.5, 0.9)
    assert app.clear_likeness_marks(index) and app.likeness.cameras[index].marks == {}
    assert not app.clear_likeness_marks(index)


def test_the_draw_items(app, tmp_path):
    index = _with_photo(app, tmp_path, look=False)
    assert app.place_likeness_mark(index, "Nasenwurzel", 0.5, 0.5)
    assert app.place_likeness_mark(index, "Nasenspitze", 0.5, 0.6)
    assert app.likeness_mark_items() == []  # free view
    assert app.look_through(index)
    items = {i.label: i for i in app.likeness_mark_items()}
    assert set(items) == {"Nasenwurzel", "Nasenspitze"}
    assert items["Nasenwurzel"].anchor and not items["Nasenspitze"].anchor
    assert math.dist((items["Nasenwurzel"].x, items["Nasenwurzel"].y), (WIDTH / 2, HEIGHT / 2)) < 1e-6
    assert items["Nasenspitze"].y < HEIGHT / 2  # v down on the photo = y down on screen
    assert app.set_likeness_marks_view(labels=False)
    assert {i.label for i in app.likeness_mark_items()} == {""}
    assert app.start_likeness_marks()
    app.pointer_motion(WIDTH / 2 + 2, HEIGHT / 2)
    app.flush_hover()
    hovered = [i for i in app.likeness_mark_items() if i.state == M.HOVER]
    assert [i.label for i in hovered] == ["Nasenwurzel"]  # a hovered mark names itself even with names off
    assert app.set_likeness_marks_view(shown=False) and app.likeness_mark_items() == []
    assert not app.set_likeness_marks_view(shown=False)
    with pytest.raises(TypeError):
        app.set_likeness_marks_view(colour="red")
    assert app.remove_likeness_photo(index)
    assert app.set_likeness_marks_view(shown=True) and app.likeness_mark_items() == []  # no photo: nothing to pin
    assert app.likeness.cameras[index].marks  # but the marks stay with the camera


def test_a_new_photo_keeps_the_marks_and_says_so(app, tmp_path):
    index = _with_photo(app, tmp_path)
    assert app.place_likeness_mark(index, "Nasenspitze", 0.5, 0.6)
    assert app.load_likeness_photo(index, _photo(tmp_path, name="other.png"))
    for _ in range(3):
        app.update_viewport(0.0)
    assert app.likeness.cameras[index].marks == {"Nasenspitze": (0.5, 0.6)}
    assert "1 Merkpunkte vom vorigen Foto" in app.status_message


# -- the scene file -------------------------------------------------------------------------------------------------


def test_the_marks_round_trip_through_the_scene_file(app, tmp_path):
    index = _with_photo(app, tmp_path)
    assert app.place_likeness_mark(index, "Nasenspitze", 0.25, 0.75)
    assert app.add_likeness_mark_name("Ohrläppchen L", anchor=True)
    assert app.place_likeness_mark(index, "Ohrläppchen L", 0.9, 0.1)
    assert app.set_likeness_mark_anchor("Nasenspitze", True)
    assert app.delete_likeness_mark_name("Kinnspitze")
    assert app.set_likeness_marks_view(labels=False)
    scene = tmp_path / "scenes" / "head.mirai.json"
    assert app.save_scene_file(scene), app.status_message
    section = json.loads(scene.read_text(encoding="utf-8"))["view"]["likeness"]
    assert section["format"] == 1
    assert section["cameras"][0]["marks"] == [{"name": "Nasenspitze", "u": 0.25, "v": 0.75},
                                              {"name": "Ohrläppchen L", "u": 0.9, "v": 0.1}]
    assert section["mark_labels"] is False and section["marks_shown"] is True
    names = [n.name for n in app.likeness.mark_names]

    fresh = Application()
    fresh.init_scene("cube")
    fresh.set_viewport_size(WIDTH, HEIGHT)
    fresh.load_scene("file", scene_path=scene)
    session = fresh.likeness
    assert session.cameras[0].marks == {"Nasenspitze": (0.25, 0.75), "Ohrläppchen L": (0.9, 0.1)}
    assert [n.name for n in session.mark_names] == names and "Kinnspitze" not in names
    assert {n.name for n in session.mark_names if n.anchor} >= {"Nasenspitze", "Ohrläppchen L"}
    assert (session.marks_shown, session.mark_labels) == (True, False)
    assert session.mark_current == names[0]


def test_an_older_file_reads_without_marks_and_broken_marks_are_skipped(app, tmp_path):
    index = _with_photo(app, tmp_path)
    assert app.place_likeness_mark(index, "Nasenspitze", 0.25, 0.75)
    scene = tmp_path / "scenes" / "head.mirai.json"
    assert app.save_scene_file(scene), app.status_message
    data = json.loads(scene.read_text(encoding="utf-8"))
    section = data["view"]["likeness"]
    for key in ("mark_names", "marks_shown", "mark_labels"):
        del section[key]
    del section["cameras"][0]["marks"]  # = a file written before M5a
    old = tmp_path / "scenes" / "old.mirai.json"
    old.write_text(json.dumps(data), encoding="utf-8")
    fresh = Application()
    fresh.init_scene("cube")
    fresh.load_scene("file", scene_path=old)
    assert fresh.likeness.cameras[0].marks == {}
    assert fresh.likeness.mark_names == M.default_names() and fresh.likeness.marks_shown

    section["cameras"][0]["marks"] = [{"name": "Nasenspitze", "u": 2.0, "v": 0.5}, {"u": 0.1, "v": 0.1},
                                      {"name": "Eigener Punkt", "u": 0.4, "v": 0.6}]
    section["mark_names"] = [{"name": "Nasenspitze"}, {"name": "Nasenspitze"}, {"nope": 1}]
    broken = tmp_path / "scenes" / "broken.mirai.json"
    broken.write_text(json.dumps(data), encoding="utf-8")
    fresh = Application()
    fresh.init_scene("cube")
    fresh.load_scene("file", scene_path=broken)
    assert len(fresh.likeness.cameras) == 1  # the camera survives its broken marks
    assert fresh.likeness.cameras[0].marks == {"Eigener Punkt": (0.4, 0.6)}
    assert [n.name for n in fresh.likeness.mark_names] == ["Nasenspitze", "Eigener Punkt"]


def test_a_new_scene_brings_the_suggestions_back(app, tmp_path):
    _with_photo(app, tmp_path)
    assert app.delete_likeness_mark_name("Kinnspitze")
    app.init_scene("cube")
    assert app.likeness.mark_names == M.default_names() and app.likeness.cameras == []


# -- the panel model ------------------------------------------------------------------------------------------------


def test_the_panel_model(app, tmp_path):
    ms = lm.marks_state(app)
    assert ms.index is None and ms.count_line == "" and not ms.can_start and not ms.running
    index = _with_photo(app, tmp_path)
    assert app.place_likeness_mark(index, "Mundwinkel L", 0.6, 0.8)
    ms = lm.marks_state(app)
    assert ms.can_start and ms.index == index
    row = next(r for r in ms.rows if r.name == "Mundwinkel L")
    assert row.placed and row.pair == "Mundwinkel R" and not row.anchor
    assert ms.rows[0].current and ms.count_line == f"1 von {len(ms.rows)} gesetzt auf ›Kamera 1‹"
    assert lm.toggle_marks_tool(app) and lm.marks_state(app).running
    assert lm.toggle_marks_tool(app) and not lm.marks_state(app).running
