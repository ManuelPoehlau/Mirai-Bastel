"""The Brush Mode panel's logic (Brush Mode M1, Manu 2026-11-29; AD-030: pure logic headless, `brush_panel` only draws).

The panel reads the mode's state (`state(app)`) and calls `Application` (`set_brush_settings`, `set_brush_editing`,
`set_brush_curve`, `toggle_brush_mode`); it holds no document state. It is drawn only while the mode is on. Labels German,
like the other rooms; every layout choice `PROVISIONAL`. M1 shows the legend (P / I / S / R: a click makes that brush the one
being edited, the last key used becomes it too), Radius, Strength and the falloff curve; spacing, smoothing and the brush-
specific rows follow in later milestones.
"""

from __future__ import annotations

from dataclasses import dataclass

from mirai.controllers.brush_mode import BRUSHES, STRENGTH_STEPS_PERCENT
from mirai.soft_selection import CURVES as SOFT_CURVES
from mirai.soft_selection import RADIUS_STEPS_PERCENT

#: The panel's title, the SPACE menu rows and the chip.
TITLE = "Brush Mode"
MENU_OPEN = "Brush Mode öffnen (Alt+B)"
MENU_CLOSE = "Brush Mode schließen (Alt+B)"
CHIP = "Brush"
#: The curve names as the Soft keys cycle them (`Shift+O`).
CURVES = tuple(SOFT_CURVES)
HINTS = (
    "P / I / S / R wählen den Pinsel; LMB ziehen = Strich, Loslassen = ein Strg+Z",
    "Shift = Smooth · Strg: Inflate -> Deflate, Pinch -> Spread (pro Tupfer)",
    "Shift+Rad: Radius · Alt+Rad: Stärke · Esc / Alt+B: verlassen",
)


@dataclass(frozen=True)
class BrushRow:
    id: str
    key: str
    label: str
    editing: bool
    radius_percent: int
    strength_percent: int

    @property
    def text(self) -> str:
        return f"{self.key}  {self.label}"


@dataclass(frozen=True)
class BrushPanelState:
    open: bool
    held: bool
    rows: tuple  # BrushRow
    editing: str
    editing_label: str
    radius_step: int
    strength_step: int
    curve: str

    @property
    def radius_label(self) -> str:
        return radius_label(self.radius_step)

    @property
    def strength_label(self) -> str:
        return strength_label(self.strength_step)


def radius_label(step: int) -> str:
    return f"{RADIUS_STEPS_PERCENT[step]:g} %"


def strength_label(step: int) -> str:
    return f"{STRENGTH_STEPS_PERCENT[step]:g} %"


def state(app) -> BrushPanelState:
    editing = app.brush_editing
    rows = []
    for brush in BRUSHES:
        settings = app.brush_settings(brush.id)
        rows.append(BrushRow(brush.id, brush.key, brush.label, brush.id == editing, settings.radius_percent,
                             settings.strength_percent))
    current = app.brush_settings(editing)
    return BrushPanelState(
        open=app.brush_mode_open,
        held=app.brush_held,
        rows=tuple(rows),
        editing=editing,
        editing_label=next(b.label for b in BRUSHES if b.id == editing),
        radius_step=current.radius_step,
        strength_step=current.strength_step,
        curve=app.soft_settings.curve,
    )


def menu_label(app) -> str:
    """The SPACE menu row: open / close."""
    return MENU_CLOSE if app.brush_mode_open else MENU_OPEN


def toggle(app) -> bool:
    return app.toggle_brush_mode()


def set_editing(app, brush_id: str) -> bool:
    return app.set_brush_editing(brush_id)


def set_radius(app, step: int) -> bool:
    return app.set_brush_settings(app.brush_editing, radius_step=step)


def set_strength(app, step: int) -> bool:
    return app.set_brush_settings(app.brush_editing, strength_step=step)


def set_curve(app, curve: str) -> bool:
    return app.set_brush_curve(curve)


__all__ = ["CHIP", "CURVES", "HINTS", "MENU_CLOSE", "MENU_OPEN", "TITLE", "BrushPanelState", "BrushRow", "menu_label",
           "radius_label", "set_curve", "set_editing", "set_radius", "set_strength", "state", "strength_label", "toggle"]
