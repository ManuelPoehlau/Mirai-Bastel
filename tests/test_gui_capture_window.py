"""AD-053 slice 3 in the real pyglet window (xvfb, GL 3.3 core, llvmpipe here): the section „Aufnahme“ of the
Animation area draws a scene's capture and hand layers with their region rows; its checkboxes and buttons reach the
app (region „Kiefer“ stumm = one Undo step, „Keys hier“ chooses the key layer, „Löschen“ removes a layer), the import
button stays disabled without a loaded take. The layers are set up directly (synthetic samples, no take).

`xvfb-run -a python -m pytest tests/test_gui_capture_window.py -q` (own process, like the other window tests)."""

from __future__ import annotations

import pytest

import tests._bootstrap  # noqa: F401

pytest.importorskip("imgui_bundle")
pyglet = pytest.importorskip("pyglet")

try:
    import main as production  # noqa: F401  (imports pyglet.window)
except Exception as exc:  # no display
    pytest.skip(f"kein GL/Display: {exc}", allow_module_level=True)

from pyglet import gl  # noqa: E402

from core.animation import Animation, SampledTrack  # noqa: E402
from core.ids import BoneId, ObjectId  # noqa: E402
from gui import area_model as am  # noqa: E402
from gui import capture_model as cm  # noqa: E402
from mirai.animation import channels as kinds  # noqa: E402
from mirai.capture import source as csrc  # noqa: E402
from tests.test_gui_imgui_window import _center, _click, _frame, _scroll_into_view, run  # noqa: E402


@pytest.fixture()
def env():
    try:
        window, app, layer = run.build(argv=["cube"], areas=True)
    except Exception as exc:
        pytest.skip(f"kein GL/Display: {exc}")
    run.render_frame(window)
    yield window, app, layer
    layer.close()
    window.close()


def _layers(app) -> None:
    """A capture layer (jaw + one unbound expression) and an empty hand layer, as an import leaves them."""
    jaw = kinds.jaw_channel(BoneId(1))
    expr = kinds.Channel(kinds.EXPRESSION, ("mouthSmileLeft",), object=ObjectId(1))
    src = csrc.CaptureSource(take_name="take.facemesh.npz", take_sha256="a" * 64, fps=24.0, start=1, frames=3)
    animation = Animation().with_new_layer("Aufnahme", "replace", samples=(
        SampledTrack(jaw, 1, (0.0, 50.0, 100.0)), SampledTrack(expr, 1, (10.0, 20.0, 30.0))), source=src.to_text())
    animation = animation.with_new_layer("Hand", "add", source=csrc.HandSource(1, "a" * 64).to_text())
    assert app._animation.commit(animation, "Testebenen")


def _press(window, layer, *item):
    rect = _scroll_into_view(window, layer, item)
    _click(window, _center(rect))
    _frame(window, 2)


def test_the_section_draws_the_layers_and_its_controls_reach_the_app(env):
    window, app, layer = env
    _click(window, _center(layer.item_rects[("area", am.ANIMATION)]))
    _frame(window, 2)
    layer.areas.unfold.add("capture")
    _layers(app)
    layer.item_rects.clear()
    _frame(window, 3)
    assert gl.glGetError() == gl.GL_NO_ERROR
    for item in (("capture_import", 0), ("capture_sync", 0), ("capture_layer_mute", 1), ("capture_layer_weight", 1),
                 ("capture_layer_keys", 2), ("capture_layer_resolve", 1), ("capture_layer_delete", 2),
                 ("capture_region_mute", "1:kiefer"), ("capture_region_mute", "1:mund"), ("capture_base_keys", 0)):
        assert item in layer.item_rects, item
    st = cm.state(app)
    assert not st.can_import and [row.role_text for row in st.layers] == ["Hand-Korrektur", "Aufnahme"]
    assert st.unbound == ("mouthSmileLeft",) and "Noch ohne Gollum-Ziel (1)" in st.unbound_text
    steps = len(app.history)
    _press(window, layer, "capture_region_mute", "1:kiefer")
    assert len(app.history) == steps + 1, layer.last_note
    capture = app.scene.animation.layer(1)
    assert capture.channel_weight(kinds.jaw_channel(BoneId(1))) == 0.0
    assert capture.channel_weight(kinds.Channel(kinds.EXPRESSION, ("mouthSmileLeft",), object=ObjectId(1))) == 1.0
    assert app.capture_action("region_weight", 1, "kiefer", 0.4)
    _press(window, layer, "capture_region_mute", "1:kiefer")
    _press(window, layer, "capture_region_mute", "1:kiefer")  # on and off again: the strength of before
    assert app.scene.animation.layer(1).channel_weight(kinds.jaw_channel(BoneId(1))) == 0.4, layer.last_note
    _press(window, layer, "capture_base_keys", 0)
    assert app.animation_key_layer is None and app.animation_active_layer == 0
    _press(window, layer, "capture_layer_keys", 2)
    assert app.animation_key_layer.id == 2
    _press(window, layer, "capture_layer_delete", 2)
    assert [lyr.name for lyr in app.scene.animation.layers] == ["Aufnahme"], layer.last_note
    _frame(window, 2)
    assert gl.glGetError() == gl.GL_NO_ERROR
