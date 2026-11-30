"""Helpers of the Brush Mode tests (Manu 2026-11-30: LMB drag = the stroke, P / I / S / R choose the brush): the mode, a brush key,
the LMB press / drag / release along a path."""

from __future__ import annotations

from mirai.interaction.input import Input
from mirai.soft_selection import RADIUS_STEPS_PERCENT


def key(value: str, *modifiers: str) -> Input:
    return Input("key", value, frozenset(modifiers))


P, I, S, R = key("p"), key("i"), key("s"), key("r")
CTRL_P, CTRL_I = key("p", "ctrl"), key("i", "ctrl")
ESC, ALT_B = key("ESCAPE"), key("b", "alt")
UNDO, REDO = key("z", "ctrl"), key("y", "ctrl")
BRUSH_OF = {"p": "pinch", "i": "inflate", "s": "smooth", "r": "relax"}


def open_mode(app) -> None:
    assert app.open_brush_mode(), app.status_message


def set_radius(app, brush: str, percent: int) -> None:
    app.set_brush_settings(brush, radius_step=RADIUS_STEPS_PERCENT.index(percent))


def lmb(app) -> Input:
    """The press the window would report: Shift / Ctrl held show up as modifiers (Shift = Smooth, Ctrl = turned)."""
    shift, ctrl, _ = app._services.modifiers
    return Input("mouse", "LEFT", frozenset(m for m, on in (("shift", shift), ("ctrl", ctrl)) if on))


def hold(app, input: Input, at) -> None:
    """Choose the brush of `input` (a key press), the pointer at `at`, the LMB down (armed: nothing is written before the
    pointer travelled). `input` may be None: the active brush stays."""
    if input is not None:
        assert app.key_press(input) is True, app.status_message
    app.pointer_motion(float(at[0]), float(at[1]))
    app.pointer_press(lmb(app), float(at[0]), float(at[1]))


def drive(app, points) -> None:
    """The pointer along `points` with the LMB down: one drag event per point after the first."""
    for (px, py), (qx, qy) in zip(points, points[1:]):
        app.pointer_drag(qx - px, qy - py, qx, qy)


def release(app, input: Input | None = None) -> None:
    x, y = app._cursor
    app.pointer_release("LEFT", x, y)


def stroke(app, input: Input, points) -> None:
    hold(app, input, points[0])
    drive(app, points)
    release(app)
