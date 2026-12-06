"""Der Key-Diamant (AD-046 §12.3 / §14.2): gezeichnet, nicht als Zeichen (die Standardschrift hat keine Rauten). Ein
Panel ruft `draw` dort, wo der Diamant sitzen soll, und bekommt den Klick zurück; was ein Klick tut, entscheidet das Panel
(`timeline_model.channel_click` / `gaze_click` / `key_click`). Aussehen und Tooltips: `timeline_model.diamond`."""

from __future__ import annotations

from . import timeline_model as tm


def draw(imgui, ident: str, state: str) -> bool:
    """Ein unsichtbarer Knopf in Zeilenhöhe mit dem Diamanten von `state`; True = in diesem Frame geklickt."""
    look = tm.diamond(state)
    size = imgui.get_frame_height()
    pressed = imgui.invisible_button(f"##{ident}", imgui.ImVec2(size, size))
    a, b = imgui.get_item_rect_min(), imgui.get_item_rect_max()
    cx, cy, r = (a.x + b.x) * 0.5, (a.y + b.y) * 0.5, size * 0.32
    points = (imgui.ImVec2(cx, cy - r), imgui.ImVec2(cx + r, cy), imgui.ImVec2(cx, cy + r), imgui.ImVec2(cx - r, cy))
    dl = imgui.get_window_draw_list()
    color = imgui.get_color_u32(imgui.ImVec4(*look.color))
    if look.filled:
        dl.add_quad_filled(*points, color)
    else:
        dl.add_quad(*points, color, 1.5)
    if imgui.is_item_hovered():
        imgui.set_tooltip(look.tooltip)
    return pressed
