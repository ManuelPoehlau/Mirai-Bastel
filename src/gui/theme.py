"""Ruhiges Dear-ImGui-Theme (Manu 2026-12-16: „wirkt laut / unruhig / gedrängt“).

Drei Hebel, alle zentral hier und nicht in den Panels:
  1. Luft: mehr Abstand zwischen den Zeilen (vertikal). Horizontal bleibt es knapp, die Panels sind auf die
     Zonenbreiten 260 / 340 px (bei 1024 px: 244 / 319) gebaut; mehr Breite schiebt Schalter aus der Zone.
  2. Leise Flächen: Buttons, Reiter, Eingabefelder und Trenner bleiben dunkle, entsättigte Schiefertöne; nur der
     *aktive* Zustand (Auswahl, Slider-Griff, Haken) bekommt einen gedämpften Blauton.
  3. Weniger Kanten: keine Rahmen, Trenner und Scrollbalken nur als Hauch, stärker gerundete Ecken.

Die Panels lesen nur Farben/Abstände aus dem Style (`get_style()`), nichts hier ist Dokumentzustand.
"""

from __future__ import annotations


def _v(imgui, r: int, g: int, b: int, a: int = 255):
    return imgui.ImVec4(r / 255, g / 255, b / 255, a / 255)


# Palette (RGB 0-255, Alpha optional). Ein Schiefer-Blau, nur über Helligkeit abgestuft.
TEXT = (214, 219, 229)
TEXT_DISABLED = (120, 128, 144)
WINDOW_BG = (20, 23, 30, 222)  # an das HUD `_BG` angelehnt
CHILD_BG = (0, 0, 0, 0)
POPUP_BG = (24, 27, 35, 245)
FRAME = (31, 35, 45)  # Eingabefelder, Slider-Rinne, Checkbox
FRAME_HOVER = (40, 45, 58)
FRAME_ACTIVE = (48, 55, 70)
BUTTON = (44, 52, 68, 190)
BUTTON_HOVER = (58, 69, 90, 220)
BUTTON_ACTIVE = (70, 84, 110, 240)
HEADER = (52, 64, 86, 130)
HEADER_HOVER = (62, 77, 104, 170)
HEADER_ACTIVE = (72, 90, 122, 200)
ACCENT = (104, 132, 176)  # Slider-Griff, Haken: der einzige „Farbtupfer“
ACCENT_ACTIVE = (128, 156, 200)
SEPARATOR = (70, 78, 96, 70)
TAB = (32, 37, 48, 200)
TAB_HOVER = (58, 70, 94, 220)
TAB_ACTIVE = (50, 62, 86, 255)
TITLE = (22, 25, 33, 235)
TITLE_ACTIVE = (30, 34, 45, 245)
SCROLLBAR_GRAB = (64, 72, 90, 150)
SCROLLBAR_GRAB_HOVER = (84, 94, 116, 190)
# Überschriften der Zonen („Outliner“, „Properties“) und der gewählte Umschalter in der Chip-Reihe.
HEADING = (140, 162, 200)
CHIP_ON = (64, 88, 126, 230)

HEADING_RGBA = (HEADING[0] / 255, HEADING[1] / 255, HEADING[2] / 255, 1.0)
CHIP_ON_RGBA = tuple(x / 255 for x in CHIP_ON)


def apply(imgui) -> None:
    """Setzt Farben und Abstände auf den ruhigen Stil. Aufruf einmal nach `create_context()`."""
    imgui.style_colors_dark()
    st = imgui.get_style()

    st.window_padding = imgui.ImVec2(8.0, 10.0)
    st.frame_padding = imgui.ImVec2(5.0, 3.0)
    st.item_spacing = imgui.ImVec2(8.0, 6.0)
    st.item_inner_spacing = imgui.ImVec2(4.0, 4.0)
    st.cell_padding = imgui.ImVec2(6.0, 3.0)
    st.indent_spacing = 16.0
    st.scrollbar_size = 11.0
    st.grab_min_size = 12.0
    st.separator_text_padding = imgui.ImVec2(18.0, 3.0)
    st.separator_text_border_size = 1.0

    st.window_rounding = 6.0
    st.child_rounding = 4.0
    st.popup_rounding = 6.0
    st.frame_rounding = 4.0
    st.grab_rounding = 4.0
    st.scrollbar_rounding = 6.0
    st.tab_rounding = 4.0
    st.window_border_size = 0.0
    st.child_border_size = 0.0
    st.popup_border_size = 0.0
    st.frame_border_size = 0.0
    st.tab_border_size = 0.0

    c = imgui.Col_
    colors = {
        c.text: TEXT, c.text_disabled: TEXT_DISABLED,
        c.window_bg: WINDOW_BG, c.child_bg: CHILD_BG, c.popup_bg: POPUP_BG,
        c.border: SEPARATOR, c.border_shadow: (0, 0, 0, 0),
        c.frame_bg: FRAME, c.frame_bg_hovered: FRAME_HOVER, c.frame_bg_active: FRAME_ACTIVE,
        c.title_bg: TITLE, c.title_bg_active: TITLE_ACTIVE, c.title_bg_collapsed: TITLE,
        c.menu_bar_bg: TITLE,
        c.scrollbar_bg: (0, 0, 0, 0), c.scrollbar_grab: SCROLLBAR_GRAB,
        c.scrollbar_grab_hovered: SCROLLBAR_GRAB_HOVER, c.scrollbar_grab_active: ACCENT,
        c.check_mark: ACCENT_ACTIVE, c.slider_grab: ACCENT, c.slider_grab_active: ACCENT_ACTIVE,
        c.button: BUTTON, c.button_hovered: BUTTON_HOVER, c.button_active: BUTTON_ACTIVE,
        c.header: HEADER, c.header_hovered: HEADER_HOVER, c.header_active: HEADER_ACTIVE,
        c.separator: SEPARATOR, c.separator_hovered: ACCENT, c.separator_active: ACCENT_ACTIVE,
        c.resize_grip: (0, 0, 0, 0), c.resize_grip_hovered: HEADER_HOVER, c.resize_grip_active: HEADER_ACTIVE,
        c.tab: TAB, c.tab_hovered: TAB_HOVER, c.tab_selected: TAB_ACTIVE,
        c.text_selected_bg: (ACCENT[0], ACCENT[1], ACCENT[2], 90),
        c.nav_cursor: ACCENT,
    }
    for col, rgba in colors.items():
        st.set_color_(col, _v(imgui, *rgba))
