"""The Brush Mode panel (Brush Mode M1, Manu 2026-11-29; layout `PROVISIONAL`): the legend (P Pinch · I Inflate · S Smooth ·
R Relax; a click makes that brush the one being edited, the last key used becomes it too), Radius and Strength of that brush
(the wheel's steps, `Shift+Rad` / `Alt+Rad` in the viewport), the falloff curve and "Modus beenden". Drawn only while
`app.brush_mode_open` (like the Weight Room); the logic is `gui.brush_model` (headless). Every value goes through
`Application` (`set_brush_settings`, `set_brush_curve`): view state, not saved, no Undo step.
"""

from __future__ import annotations

from mirai.soft_selection import RADIUS_STEPS_PERCENT

from . import brush_model as bm
from .brush_model import STRENGTH_STEPS_PERCENT

_CURRENT = (1.0, 0.8, 0.43, 1.0)  # wie das Edit-Objekt im Outliner
_PLAIN = (0.88, 0.9, 0.94, 1.0)
_WIDTH = 170.0


class BrushPanel:
    def __init__(self, imgui, app, layer) -> None:
        self.imgui, self.app, self.layer = imgui, app, layer

    def draw(self) -> None:
        imgui, app = self.imgui, self.app
        st = bm.state(app)
        imgui.text_disabled("Pinsel (Taste halten, Klick = bearbeiten)")
        for row in st.rows:
            color = _CURRENT if row.editing else _PLAIN
            imgui.push_style_color(imgui.Col_.text, imgui.ImVec4(*color))
            clicked = imgui.selectable(f"{row.text}  {row.radius_percent:g} % · {row.strength_percent:g} %##brush_{row.id}",
                                       row.editing)[0]
            imgui.pop_style_color()
            self.layer._remember("brush_row", row.id)
            if clicked and not row.editing:
                bm.set_editing(app, row.id)
        imgui.separator()
        imgui.text_disabled(f"Einstellungen: {st.editing_label}")
        imgui.set_next_item_width(_WIDTH)
        changed, step = imgui.slider_int("Radius", st.radius_step, 0, len(RADIUS_STEPS_PERCENT) - 1, st.radius_label)
        self.layer._remember("brush_radius", 0)
        if changed:
            bm.set_radius(app, step)
        if imgui.is_item_hovered():
            imgui.set_tooltip("Prozent des Objektradius, eigener Wert je Pinsel; Shift+Rad im Viewport")
        imgui.set_next_item_width(_WIDTH)
        changed, step = imgui.slider_int("Stärke", st.strength_step, 0, len(STRENGTH_STEPS_PERCENT) - 1,
                                         st.strength_label)
        self.layer._remember("brush_strength", 0)
        if changed:
            bm.set_strength(app, step)
        if imgui.is_item_hovered():
            imgui.set_tooltip("100 % = der bisherige Tupfer; Alt+Rad im Viewport")
        imgui.set_next_item_width(_WIDTH)
        if imgui.begin_combo("Falloff", st.curve):
            for curve in bm.CURVES:
                if imgui.selectable(curve, curve == st.curve)[0]:
                    bm.set_curve(app, curve)
            imgui.end_combo()
        if imgui.is_item_hovered():
            imgui.set_tooltip("Die Kurve der Soft Selection (Shift+O), auch für die Pinsel")
        imgui.separator()
        imgui.push_text_wrap_pos(imgui.get_font_size() * 22.0)
        for hint in bm.HINTS:
            imgui.text_disabled(hint)
        imgui.pop_text_wrap_pos()
        imgui.separator()
        if imgui.button("Modus beenden"):
            app.close_brush_mode()
