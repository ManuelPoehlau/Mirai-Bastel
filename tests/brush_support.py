"""Helpers of the Brush Mode tests (Manu 2026-11-29: no mouse button during a stroke): the mode, a held brush key, the
pointer's absolute motion along a path. A stroke is key down at the path's start, motion along it, key up."""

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


def hold(app, input: Input, at) -> None:
    """The pointer at `at`, then the brush key down (armed: nothing is written before the pointer travelled)."""
    app.pointer_motion(float(at[0]), float(at[1]))
    assert app.key_press(input) is True, app.status_message


def drive(app, points) -> None:
    """The pointer along `points` (absolute positions, no button): one motion event per point after the first."""
    for (px, py), (qx, qy) in zip(points, points[1:]):
        app.pointer_motion(qx, qy, qx - px, qy - py)


def release(app, input: Input) -> None:
    app.key_release(Input("key", input.value))


def stroke(app, input: Input, points) -> None:
    hold(app, input, points[0])
    drive(app, points)
    release(app, input)
