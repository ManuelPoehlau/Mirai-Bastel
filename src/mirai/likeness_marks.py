"""Photo marks (AD-042 §20, M5a = audit roadmap L3): named 2D points on a likeness camera's photo - pure, no GL.

A mark is stored as `(u, v)` on the photo **as shown**: 0..1, u to the right, v down from the image's top, after the EXIF
orientation and the quarter turns, before the fit (`photo_fit`). So the fit (rotation, offset, crop scale, mirror) and
the window move a mark with the photo for free (`photo_point_ndc`), and only „90° drehen“ rewrites it (`turn_uv`).

The marks belong to the photo, i.e. to its camera (`LikenessCamera.marks`, name -> (u, v)); the **names** belong to the
scene's likeness session (`LikenessSession.mark_names`): one list for every camera, so the same name on two photos is
the same feature of the person (audit §B.2: later the 3D anchor joins them by that name). A name has one flag,
`anchor` („stabil“: the points a later „Pose nachjustieren“ may use). Its L/R partner is not stored: a name ending in
„ L“ pairs with the same name ending in „ R“ (`pair_of`), so a custom pair works the same way. L / R = the person's own
left / right (on a frontal photo the person's left is on the image's right).

Saved in `view.likeness` (`likeness_files`); no Undo (Manu 2026-12-09, audit E2 = A „wie die Kameras“).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

NAME_LIMIT = 40
#: How near (window pixels) a press must be to a mark to take it instead of placing one (`PROVISIONAL`).
PICK_PX = 9.0

#: The suggestion list (audit §B.2 A): names only, no target values, every one deletable; (name, anchor). `PROVISIONAL`.
SUGGESTIONS: tuple[tuple[str, bool], ...] = (
    ("Augenwinkel innen R", True), ("Augenwinkel innen L", True),
    ("Augenwinkel außen R", True), ("Augenwinkel außen L", True),
    ("Pupille R", False), ("Pupille L", False),
    ("Brauen-Hochpunkt R", False), ("Brauen-Hochpunkt L", False),
    ("Nasenwurzel", True), ("Nasenspitze", False), ("Subnasale", False),
    ("Nasenflügel R", False), ("Nasenflügel L", False),
    ("Mundwinkel R", False), ("Mundwinkel L", False),
    ("Lippenmitte oben", False), ("Lippenmitte unten", False),
    ("Kinnspitze", False),
    ("Kieferwinkel R", False), ("Kieferwinkel L", False),
    ("Tragus R", True), ("Tragus L", True),
)

#: A mark's look on screen (`MarkDraw.state`).
PLAIN, HOVER, HELD = "plain", "hover", "held"


@dataclass(frozen=True)
class MarkName:
    name: str
    anchor: bool = False


@dataclass(frozen=True)
class MarkDraw:
    """One mark for the window (`src/main.py` draws it): pixels (origin bottom-left, y up), its label ("" = names
    off), its look (`PLAIN` / `HOVER` / `HELD`) and whether its name is an anchor."""

    x: float
    y: float
    label: str
    state: str = PLAIN
    anchor: bool = False


def default_names() -> list[MarkName]:
    return [MarkName(name, anchor) for name, anchor in SUGGESTIONS]


def clean_name(name) -> str:
    return " ".join(str(name or "").split())


def name_problem(name: str, names, exclude: str | None = None) -> str | None:
    """Why `name` (already cleaned) cannot be a new name, None = it can."""
    if not name:
        return "der Name ist leer"
    if len(name) > NAME_LIMIT:
        return f"höchstens {NAME_LIMIT} Zeichen"
    if any(n.name == name for n in names if n.name != exclude):
        return f"›{name}‹ gibt es schon"
    return None


def pair_of(name: str, names) -> str | None:
    """The L/R partner present in `names` (`„Mundwinkel L“` <-> `„Mundwinkel R“`), None without one."""
    for a, b in ((" L", " R"), (" R", " L")):
        if name.endswith(a):
            partner = name[: -len(a)] + b
            return partner if any(n.name == partner for n in names) else None
    return None


def turn_uv(u: float, v: float) -> tuple[float, float]:
    """A mark after one clockwise quarter turn of its photo („90° drehen“, `np.rot90(k=-1)`): the image's top-left
    corner goes to its top-right."""
    return 1.0 - v, u


def inside(u: float, v: float) -> bool:
    return 0.0 <= u <= 1.0 and 0.0 <= v <= 1.0


def valid_uv(u, v) -> tuple[float, float]:
    """(u, v) as floats in 0..1; `ValueError` otherwise (the file reader and the API setters)."""
    if isinstance(u, bool) or isinstance(v, bool):
        raise ValueError("u, v must be numbers")
    u, v = float(u), float(v)
    if not (math.isfinite(u) and math.isfinite(v) and inside(u, v)):
        raise ValueError(f"({u!r}, {v!r}) liegt nicht auf dem Foto")
    return u, v


def ndc_to_px(x: float, y: float, width: int, height: int) -> tuple[float, float]:
    return (x + 1.0) * 0.5 * width, (y + 1.0) * 0.5 * height


def px_to_ndc(x: float, y: float, width: int, height: int) -> tuple[float, float]:
    return 2.0 * x / width - 1.0, 2.0 * y / height - 1.0


def nearest(points: dict[str, tuple[float, float]], x: float, y: float, radius: float = PICK_PX) -> str | None:
    """The name whose screen point is nearest to (x, y) within `radius` pixels, None = none."""
    best, best_d = None, radius
    for name, (px, py) in points.items():
        d = math.hypot(px - x, py - y)
        if d <= best_d:
            best, best_d = name, d
    return best


def next_unset(names, marks, after: str | None) -> str | None:
    """The first name after `after` (in list order, wrapping) without a mark on this photo; None = all are set."""
    order = [n.name for n in names]
    if not order:
        return None
    start = order.index(after) + 1 if after in order else 0
    for i in range(len(order)):
        name = order[(start + i) % len(order)]
        if name not in marks:
            return name
    return None
