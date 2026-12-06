"""AD-037 §15 (Phase 5): material channels in the Paint Room (Manu 2026-12-06: "Dasselbe + Durchscheinen", "Ebene gehört
einem Kanal", "LookDev-Licht im Raum").

Pinned: a grey channel's first stroke adds its first layer in the same Undo step (on an unpainted object it makes the
stack with that layer); the stroke paints the channel's value as grey and touches neither the colour layers nor the
colour composite; the channel composite starts from neutral 128 or a loaded map (halved into the painted scale); layer
steps stay inside a channel; Pick reads the channel; the LookDraw carries the painted channels as live maps with the
painted scale; the "Kanal" view shows the channel on the Worklight; LookDev opens inside the room and closes with it;
saving writes v21, a flat PNG per channel, and a reload paints the same pixels.
"""

from __future__ import annotations

import json

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401

from core import PaintLayer, PaintStack
from mirai.application import Application
from mirai.interaction import commands
from mirai.interaction.input import Input
from mirai.paint import channels
from mirai.paint import layers as layers_api
from mirai.paint.store import PaintError
from tests.test_paint_room import _app, _stroke
from viewport.live_texture import LiveTexture


@pytest.fixture()
def app():
    app = _app()
    app.set_paint_resolution(1024)
    return app


def _painted(rgba) -> np.ndarray:
    return rgba[..., 3] > 0


# -- values ------------------------------------------------------------------------------------------------------------


def test_values_and_bytes():
    assert channels.GREY_CHANNELS == ("roughness", "specular", "relief", "translucency")
    assert channels.value_to_byte("roughness", 1.0) == 128 and channels.value_to_byte("roughness", 0.0) == 0
    assert channels.value_to_byte("roughness", 2.0) == 255
    assert channels.value_to_byte("relief", 0.0) == 128 and channels.value_to_byte("relief", 1.0) == 255
    assert channels.value_to_byte("relief", -1.0) == 1
    for channel in channels.GREY_CHANNELS:
        for value in (0.25, 0.5, 1.0, 1.5):
            v = value if channel != "relief" else value - 1.0
            assert channels.byte_to_value(channel, channels.value_to_byte(channel, v)) == pytest.approx(v, abs=0.01)
    assert channels.PAINTED_MAP_SCALE * 128 / 255 == pytest.approx(1.0)


# -- strokes -----------------------------------------------------------------------------------------------------------


def test_a_grey_channels_first_stroke_makes_the_stack_with_its_layer_in_one_undo_step(app):
    obj = app.scene.edit_object
    app.open_paint_room()
    assert app.set_paint_channel("roughness") and app.paint_channel == "roughness"
    app.set_paint_value(0.5)
    history = len(app.history)
    _stroke(app)
    assert len(app.history) == history + 1
    assert [(layer.name, layer.channel) for layer in obj.paint.layers] == [("Rauheit 1", "roughness")]
    rgba = app.paint.pixels(obj, "Rauheit 1")
    painted = _painted(rgba)
    assert painted.any()
    full = rgba[..., 3] == 255
    assert full.any() and np.all(rgba[full][:, :3] == 64)  # x0.5 = byte 64, grey
    assert app.paint_active_layer == "Rauheit 1"
    app.dispatch_command(commands.UNDO)
    assert obj.paint is None
    app.dispatch_command(commands.REDO)
    assert obj.paint.layers[0].channel == "roughness"
    assert np.array_equal(app.paint.pixels(obj, "Rauheit 1"), rgba)


def test_a_channels_first_stroke_on_a_painted_object_adds_its_layer_and_leaves_the_colour(app):
    obj = app.scene.edit_object
    app.open_paint_room()
    _stroke(app)
    colour = app.paint.pixels(obj, "Ebene 1").copy()
    app.update_viewport(0.0)
    colour_texture = app.paint_display.texture(obj)
    shown = colour_texture.rgba.copy()
    app.set_paint_channel("relief")
    app.set_paint_value(1.0)
    history = len(app.history)
    _stroke(app)
    app.update_viewport(0.0)
    assert len(app.history) == history + 1
    assert [(layer.name, layer.channel) for layer in obj.paint.layers] == [("Ebene 1", "color"),
                                                                           ("Relief 1", "relief")]
    assert np.array_equal(app.paint.pixels(obj, "Ebene 1"), colour)
    assert np.array_equal(colour_texture.rgba, shown)  # the colour composite did not change
    relief = app.paint_display.texture(obj, "relief")
    assert relief is not colour_texture and relief.rgba[..., 0].max() == 255 and relief.rgba[..., 0].min() == 128
    app.dispatch_command(commands.UNDO)
    assert [layer.name for layer in obj.paint.layers] == ["Ebene 1"]
    assert np.array_equal(app.paint.pixels(obj, "Ebene 1"), colour)
    app.update_viewport(0.0)
    relief = app.paint_display.texture(obj, "relief")  # still prepared (the room is on the channel): the neutral base
    assert relief is not None and np.all(relief.rgba[..., :3] == 128)
    app.dispatch_command(commands.REDO)
    assert obj.paint.layers[-1].name == "Relief 1"


def test_esc_on_a_channels_first_stroke_takes_the_new_layer_back(app):
    obj = app.scene.edit_object
    app.open_paint_room()
    _stroke(app)
    stack = obj.paint
    app.set_paint_channel("specular")
    _stroke(app, release=False)
    assert obj.paint.channels == ("color", "specular")
    app.key_press(Input("key", "ESCAPE", frozenset()))
    assert obj.paint == stack


def test_a_loaded_roughness_map_is_the_channels_base_halved(app, tmp_path):
    from mirai.iris_import import encode_png

    obj = app.scene.edit_object
    image = np.zeros((8, 8, 4), dtype=np.uint8)
    image[..., :3] = 200
    image[..., 3] = 255
    path = tmp_path / "rough.png"
    path.write_bytes(encode_png(image, 1))
    assert app.set_lookdev_map("roughness", str(path)), app.status_message
    base = channels.read_base(obj, "roughness", 16, 16)
    assert base.shape == (16, 16, 4) and np.all(base[..., 0] == round(200 * 128 / 255))
    assert channels.read_base(obj, "specular", 16, 16) == (128 / 255,) * 3


# -- layers ------------------------------------------------------------------------------------------------------------


def test_layer_steps_stay_inside_a_channel(app):
    obj = app.scene.edit_object
    app.open_paint_room()
    _stroke(app)
    app.set_paint_channel("roughness")
    _stroke(app)
    assert app.add_paint_layer()  # "Rauheit 2" above "Rauheit 1"
    assert [layer.name for layer in obj.paint.layers] == ["Ebene 1", "Rauheit 1", "Rauheit 2"]
    assert obj.paint.layers[-1].channel == "roughness" and app.paint_active_layer == "Rauheit 2"
    app.set_paint_channel("color")
    assert app.add_paint_layer()  # a colour layer: above the colour's top, below the grey ones
    assert [(layer.name, layer.channel) for layer in obj.paint.layers] == [
        ("Ebene 1", "color"), ("Ebene 2", "color"), ("Rauheit 1", "roughness"), ("Rauheit 2", "roughness")]
    # moving and merging skip layers of other channels
    with pytest.raises(PaintError, match="top"):
        layers_api.move(obj, "Ebene 2", 1)
    step = layers_api.move(obj, "Rauheit 1", 1)
    step.redo()
    assert [layer.name for layer in obj.paint.layers][-2:] == ["Rauheit 2", "Rauheit 1"]
    with pytest.raises(PaintError, match="bottom"):
        layers_api.merge_down(app.paint, obj, "Rauheit 2")
    app.set_paint_channel("roughness")
    names = [row.name for row in __import__("gui.paint_model", fromlist=["state"]).state(app).layers]
    assert names == ["Rauheit 1", "Rauheit 2"]  # top first, only the channel's


def test_the_limits_count_per_channel_and_in_all(app):
    obj = app.scene.edit_object
    layers = tuple(PaintLayer(f"E{i}", None) for i in range(layers_api.MAX_LAYERS))
    obj.paint = PaintStack(16, 16, layers)
    with pytest.raises(PaintError, match="per channel"):
        layers_api.add(app.paint, obj, channel="color")
    step, name = layers_api.add(app.paint, obj, channel="relief")
    assert name == "Relief 1"
    obj.paint = PaintStack(16, 16, layers + tuple(PaintLayer(f"R{i}", None, channel="relief")
                                                   for i in range(layers_api.MAX_TOTAL_LAYERS - layers_api.MAX_LAYERS)))
    with pytest.raises(PaintError, match="all channels"):
        layers_api.add(app.paint, obj, channel="specular")


# -- Pick, views, LookDev --------------------------------------------------------------------------------------------


def test_pick_reads_the_channels_value(app):
    app.open_paint_room()
    app.set_paint_channel("translucency")
    app.set_paint_value(1.5)
    x, y = _stroke(app)
    app.set_paint_value(0.2)
    app.set_paint_brush(tool="pick")
    from tests.test_paint_room import LMB

    app.pointer_press(LMB, x + 20, y)
    app.pointer_release("LEFT", x + 20, y)
    assert app.paint_value == pytest.approx(1.5, abs=0.01) and app.paint_brush.tool == "paint"
    assert "Durchscheinen" in app.status_message


def test_the_look_draw_carries_the_painted_channels_as_live_maps(app):
    obj = app.scene.edit_object
    app.open_paint_room()
    room = app.lookdev
    assert room.look_draw(obj).map_paths() == {}  # nothing painted, nothing prepared
    app.set_paint_channel("specular")
    look = room.look_draw(obj)
    assert isinstance(look.specular_map, LiveTexture)  # prepared: the neutral base shows before the first stroke
    assert np.all(look.specular_map.rgba[..., 0] == 128)
    _stroke(app)
    app.set_paint_channel("relief")
    look = room.look_draw(obj)
    assert set(look.map_paths()) == {"specular", "relief"}
    assert look.specular_map_scale == pytest.approx(channels.PAINTED_MAP_SCALE)
    assert look.roughness_map is None and look.roughness_map_scale == 1.0
    app.close_paint_room()
    look = room.look_draw(obj)
    assert set(look.map_paths()) == {"specular"}  # the painted one stays; the prepared, unpainted relief went


def test_the_channel_view_shows_the_channel_on_the_worklight(app):
    obj = app.scene.edit_object
    app.open_paint_room()
    _stroke(app)
    app.set_paint_channel("roughness")
    assert app.set_paint_view("channel") and app.paint_view == "channel"
    shown = app._objects._shown_texture(obj, False)
    assert shown is app.paint_display.texture(obj, "roughness")
    app.set_paint_channel("color")
    assert app._objects._shown_texture(obj, False) is app.paint_display.texture(obj)
    app.set_paint_view("color")
    app.set_paint_channel("roughness")
    assert app._objects._shown_texture(obj, False) is app.paint_display.texture(obj)
    app.set_paint_view("channel")
    app.close_paint_room()
    assert app._objects._shown_texture(obj, False) is app.paint_display.texture(obj)  # the view ends with the room


def test_lookdev_opens_inside_the_room_and_closes_with_it(app):
    from mirai.viewport import DisplayMode

    app.display.set_mode(DisplayMode.FLAT_SHADED)
    app.open_paint_room()
    assert app.set_paint_view("lookdev"), app.status_message
    assert app.paint_room_open and app.lookdev_open and app.paint_view == "lookdev"
    assert app.interaction_owner == "paint"
    _stroke(app)  # the brush keeps painting in the LookDev light
    assert app.scene.edit_object.paint is not None
    assert app.set_paint_view("color") and not app.lookdev_open and app.paint_room_open
    assert app.display.mode is DisplayMode.SHADED  # the room's values again
    app.set_paint_view("lookdev")
    app.close_paint_room()
    assert not app.lookdev_open and not app.paint_room_open
    assert app.display.mode is DisplayMode.FLAT_SHADED


def test_the_panel_model_shows_the_channel(app):
    from gui import paint_model as pm

    app.open_paint_room()
    st = pm.state(app)
    assert st.channel == "color" and st.value is None and st.view == "color"
    app.set_paint_channel("relief")
    st = pm.state(app)
    assert st.value == pytest.approx(channels.DEFAULT_VALUES["relief"]) and st.value_range == (-1.0, 1.0)
    assert st.value_text.startswith("+") and "erhaben" in st.hint
    assert st.layers == () and "Relief 1" in st.no_layers
    assert [key for key, _ in pm.CHANNEL_ROWS] == list(channels.CHANNELS)


# -- files -------------------------------------------------------------------------------------------------------------


def test_saving_writes_v21_and_a_flat_png_per_channel_and_loads_the_same_pixels(app, tmp_path):
    app.open_paint_room()
    _stroke(app)
    app.set_paint_channel("roughness")
    _stroke(app)
    path = tmp_path / "chan.mirai.json"
    assert app.save_scene_file(path), app.status_message
    data = json.loads(path.read_text())
    assert data["version"] == 21
    layers = data["objects"][0]["paint"]["layers"]
    assert "channel" not in layers[0] and layers[1]["channel"] == "roughness"
    names = sorted(p.name for p in (tmp_path / "chan_textures").iterdir())
    assert any("_paint_flat_" in n for n in names) and any("_paint_roughness_flat_" in n for n in names)
    pixels = app.paint.pixels(app.scene.edit_object, "Rauheit 1").copy()
    loaded = Application()
    loaded.init_scene("file", scene_path=path)
    obj = loaded.scene.edit_object
    assert obj.paint.layers[1].channel == "roughness"
    assert np.array_equal(loaded.paint.pixels(obj, "Rauheit 1"), pixels)
    assert set(loaded.lookdev.look_draw(obj).map_paths()) == {"roughness"}
