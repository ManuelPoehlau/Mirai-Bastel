"""Stauchung und Dehnung (docs/research/ANATOMICAL_FACE_ANIMATION_2026-12-30.md §17): reine Logik ohne imgui und pyglet -
Texte, Zahlen, die Farbskala der Legende, Maße und Achsen der Verlaufskurve. Texte, Maße und Farben `PROVISIONAL`; die
Texte bleiben in Latin-1 (die Standardschrift von ImGui hat weder „“ noch – noch …).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

import numpy as np

from mirai import strain

from .timeline_model import LANE_GAP, MARGIN, Rect

ON_LABEL = "Farben zeigen"
ON_HINT = ("Vergleicht die gezeigte Form mit der Ruheform: blau = kürzer, grau = unverändert, orange = länger.\n"
           "Gemessen wird die Oberfläche (Längen), nicht Muskelkraft. Nur Anzeige: ändert und speichert nichts")
RANGE_LABEL = "Volle Farbe ab"
RANGE_HINT = "Kleiner = empfindlicher: schon wenig Stauchung oder Dehnung bekommt die volle Farbe"
CAPTURE_LABEL = "Diese Form"
CAPTURE_HINT = "Ab jetzt mit der Form vergleichen, die gerade zu sehen ist (zum Beispiel vor dem Malen von Gewichten)"
REST_LABEL = "Ruheform"
REST_HINT = "Wieder mit der unverformten Ruheform vergleichen"
LINES_LABEL = "Gesichtslinien"
LINES_HINT = ("Linien auf Gollum und daneben das Gesicht des Darstellers: wie viel länger oder kürzer jede Linie ist als in "
              "der eigenen Ruheform.\nGleiche Zahlen heißen nicht gleiche Muskeln")
ROW_HINT = "Klick = diese Linie hervorheben und ihren Verlauf zeigen"
COURSE_LABEL = "Verlauf messen"
COURSE_HINT = ("Geht einmal durch die Zeitleiste und misst Gollums Linien in jedem Bild. Regler ohne Keys zählen mit ihrem "
               "jetzigen Wert. Nach einer Änderung noch einmal messen: die alte Kurve bleibt gestrichelt stehen")
CANCEL_LABEL = "Abbrechen"
FORGET_LABEL = "Alte Kurve weg"
NOT_COMPARABLE = "passt nicht"
NOTHING = "-"
GRAPH_TITLE = "Verlauf"
GRAPH_EMPTY = "Noch kein Verlauf für Gollum: \"Verlauf messen\" im Abschnitt \"Stauchung und Dehnung\""

PERFORMER, CHARACTER = "Darsteller", "Gollum"
#: the two sides' colours (dark surface; colour-blind safe pair, neither is a colour of the strain scale)
PERFORMER_RGBA = (0x90 / 255, 0x85 / 255, 0xE9 / 255, 1.0)
CHARACTER_RGBA = (0x19 / 255, 0x9E / 255, 0x70 / 255, 1.0)
GRID_RGBA = (1.0, 1.0, 1.0, 0.10)
ZERO_RGBA = (1.0, 1.0, 1.0, 0.30)
NOW_RGBA = (1.0, 1.0, 1.0, 0.65)

GRAPH_HEIGHT = 104.0
NO_SERIES = (np.zeros(0, dtype=np.int64), np.zeros(0))


def percent(value: Optional[float]) -> str:
    """„+42 %“, „-7 %“, „0 %“; „-“ without a value."""
    if value is None or not math.isfinite(value):
        return NOTHING
    n = round(100.0 * value)
    return f"{n:+d} %" if n else "0 %"


def range_text(range_: float) -> str:
    return f"{round(100 * range_)} %"


def area_lines(summary, range_: float) -> tuple[str, ...]:
    """The surface in two lines (empty before the first measurement)."""
    if summary is None or not summary.measured:
        return ()
    share = lambda x: f"{100.0 * x:.1f}".replace(".", ",")  # noqa: E731
    return (f"Über {range_text(range_)}: gedehnt {share(summary.stretched)} %, "
            f"gestaucht {share(summary.compressed)} % der Fläche",
            f"Stärkstes Hundertstel: {percent(summary.top_stretch)} / {percent(summary.top_compression)}")


def cost_line(ms: float) -> str:
    """What one changed frame costs on this computer (the colours only, not the drawing)."""
    return f"Rechenzeit je Bild: {ms:.1f} ms".replace(".", ",")


def pointer_line(value: Optional[tuple[float, float]]) -> str:
    """The two principal values under the pointer: along the strongest stretch and across it."""
    if value is None:
        return "Unter dem Zeiger: -"
    return f"Unter dem Zeiger: {percent(value[0])}, quer dazu {percent(value[1])}"


def legend(range_: float, steps: int = 24) -> list[tuple[float, float, float]]:
    """The scale's colours from full compression to full stretch, `steps` cells."""
    return [strain.color(range_ * (2.0 * (i + 0.5) / steps - 1.0), range_) for i in range(steps)]


# -- the graph --------------------------------------------------------------------------------------------------------


def graph_rect(window_w: float, window_h: float, zone_inset: float) -> Rect:
    """The course's window: full width, right above what already stands at the bottom (`zone_inset`, the zones' inset
    without it)."""
    return (MARGIN, max(0.0, window_h - zone_inset - LANE_GAP - GRAPH_HEIGHT), max(0.0, window_w - 2 * MARGIN),
            GRAPH_HEIGHT)


def graph_inset(zone_inset: float, open_: bool) -> float:
    return zone_inset + (GRAPH_HEIGHT + LANE_GAP if open_ else 0.0)


def value_span(series) -> tuple[float, float]:
    """(lowest, highest) shown value: every curve and 0, at least ±10 %, rounded out to full tens."""
    known = [v[np.isfinite(v)] for v in map(np.asarray, series)]
    lo = min([0.0, *(float(v.min()) for v in known if len(v))])
    hi = max([0.0, *(float(v.max()) for v in known if len(v))])
    if hi - lo < 0.2:
        lo, hi = min(lo, -0.1), max(hi, 0.1)
    return math.floor(lo * 10 + 1e-6) / 10, math.ceil(hi * 10 - 1e-6) / 10


def polylines(frames, values, start: int, end: int, lo: float, hi: float, box: Rect, gap: int = 1) -> list[list]:
    """The curve as runs of (x, y) pixels in `box`; a missing value or more than `gap` frames without one ends a run
    (nothing is drawn across what was not measured). More points than pixels: per pixel column the first, lowest,
    highest and last one, so a short peak never disappears."""
    frames, values = np.asarray(frames, dtype=np.int64), np.asarray(values, dtype=np.float64)
    keep = (frames >= start) & (frames <= end)
    frames, values = frames[keep], values[keep]
    known = np.isfinite(values)
    if not known.any():
        return []
    # a run ends where a value is missing between two known ones or the frames lie too far apart
    index = np.flatnonzero(known)
    cuts = np.flatnonzero((np.diff(index) > 1) | (np.diff(frames[index]) > gap)) + 1
    x0, y0, w, h = box
    out = []
    for rows in np.split(index, cuts):
        x = x0 + w * (frames[rows] - start) / max(1, end - start)
        y = y0 + h * (1.0 - (values[rows] - lo) / (hi - lo))
        if len(rows) > 2.0 * w:
            columns = np.split(np.arange(len(rows)), np.flatnonzero(np.diff(x.astype(np.int64))) + 1)
            pick = np.unique([i for c in columns for i in (c[0], c[y[c].argmin()], c[y[c].argmax()], c[-1])])
            x, y = x[pick], y[pick]
        out.append(list(zip(x.tolist(), y.tolist())))
    return out


def dashes(run: list, on: float = 5.0, off: float = 4.0) -> list[tuple]:
    """A run as separate short strokes ((x, y), (x, y)) - the earlier course."""
    out, left, drawing = [], on, True
    for (ax, ay), (bx, by) in zip(run, run[1:]):
        length = math.hypot(bx - ax, by - ay)
        at = 0.0
        while length - at > 1e-6:
            step = min(left, length - at)
            if drawing:
                p, q = at / length, (at + step) / length
                out.append(((ax + p * (bx - ax), ay + p * (by - ay)), (ax + q * (bx - ax), ay + q * (by - ay))))
            at, left = at + step, left - step
            if left <= 1e-6:
                drawing = not drawing
                left = on if drawing else off
    return out


def frame_at(x: float, start: int, end: int, box_x: float, box_w: float) -> int:
    t = min(max((x - box_x) / max(1.0, box_w), 0.0), 1.0)
    return int(start + math.floor(t * (end - start) + 0.5))


def value_at(frames, values, frame: int, reach: int = 1) -> Optional[float]:
    """The curve's value at `frame`, else the nearest measured one within `reach` frames, else None."""
    if not len(frames):
        return None
    distance = np.where(np.isfinite(values), np.abs(np.asarray(frames) - frame), np.inf)
    i = int(distance.argmin())
    return float(values[i]) if distance[i] <= reach else None


@dataclass(frozen=True)
class GraphState:
    key: str
    label: str
    problem: Optional[str]
    start: int
    end: int
    frame: int
    performer: tuple  # (frames, values), arrays; the same objects until something changes (the panel caches on them)
    character: tuple
    before: tuple
    gap: int  # how far apart measured frames may lie and still be one line


def graph_state(app) -> GraphState:
    s, settings = app.strain, app.animation_settings()
    k = s.index_of(s.selected)
    row = s.rows()[k]
    none = NO_SERIES
    measured = none if row.problem else s.course.series(k)
    before = none if row.problem or s.before is None else s.before.series(k)
    return GraphState(row.key, row.label, row.problem, settings.start, settings.end, app.animation_frame,
                      s.performer_series(k), measured, before,
                      max(1, math.ceil((settings.end - settings.start + 1) / 600)))
