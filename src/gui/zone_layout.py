"""Feste Zonen für die Panels (AD-030 §15, Manu 2026-12-01/03, `PROVISIONAL`): reine Logik ohne imgui und pyglet.

Links der Outliner allein, rechts ein Fenster „Properties“ mit allen anderen Panels; die Mitte bleibt der Viewport. Dieses
Modul kennt nur Geometrie und Zustand (welcher Eintrag liegt in welcher Zone, welcher ist sichtbar, welche Variante);
`ImguiLayer._build` zeichnet daraus. Nichts wird gespeichert (Ansichtszustand der Sitzung).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

Rect = tuple[float, float, float, float]  # x, y (oben links, imgui-Koordinaten), w, h

#: Zonenbreiten in Pixeln (Startwerte, `PROVISIONAL`); beide zusammen höchstens `MAX_FRACTION` der Fensterbreite.
LEFT_WIDTH = 260.0
RIGHT_WIDTH = 340.0
MAX_FRACTION = 0.55
MARGIN = 8.0
MIN_HEIGHT = 120.0

#: Varianten der rechten Zone (Sitzungszustand): T Reiter, S gestapelte Abschnitte, T+M Reiter mit angeheftetem Morph.
TABS, STACKED, TABS_MORPH = "tabs", "stacked", "tabs_morph"
VARIANTS = (TABS, STACKED, TABS_MORPH)
VARIANT_LABELS = {TABS: "T", STACKED: "S", TABS_MORPH: "T+M"}
PIN_MAX_FRACTION = 0.4  # der angeheftete Morph bekommt höchstens so viel der Zonenhöhe, der Rest scrollt in ihm

#: Reihenfolge in der rechten Zone: der geöffnete Raum zuerst (Räume schließen einander, AD-041; nur das Eye Lab darf im
#: LookDev offen sein, LD-D14 revidiert 2026-12-13), dann das Brush-Mode-Panel, dann die Werkzeug-Panels.
ROOM_KEYS = ("eye_lab", "paint", "weight", "face_map", "performer", "lookdev")
ORDER = ROOM_KEYS + ("brush", "morph", "bone", "eye", "likeness", "goz")
TITLES = {
    "eye_lab": "Eye Lab", "paint": "Paint Room", "weight": "Weight Room", "face_map": "Gesicht zuordnen",
    "performer": "Darsteller", "lookdev": "LookDev", "brush": "Brush Mode",
    "morph": "Morph", "bone": "Bone / Skin", "eye": "Auge", "likeness": "Kamera", "goz": "GoZ",
}
#: Mit eigenem Schließen-Knopf wie bisher (`begin(..., True)`): Räume und Brush Mode; die anderen schaltet der Knopf der Leiste.
CLOSABLE = frozenset(ROOM_KEYS + ("brush",))


def zone_of(key: str) -> str:
    """"left" nur für den Outliner, "right" für alles andere."""
    return "left" if key == "outliner" else "right"


def zone_widths(window_w: float, left_open: bool, right_open: bool) -> tuple[float, float]:
    """Breiten der offenen Zonen (0 = zu). Sind beide offen und zusammen breiter als `MAX_FRACTION` des Fensters,
    schrumpfen sie im selben Verhältnis; eine einzelne Zone wird nur auf `MAX_FRACTION` gekappt."""
    cap = MAX_FRACTION * max(window_w, 1.0)
    left = LEFT_WIDTH if left_open else 0.0
    right = RIGHT_WIDTH if right_open else 0.0
    total = left + right
    if total > cap:
        scale = cap / total
        left, right = left * scale, right * scale
    return left, right


def zone_rects(window_w: float, window_h: float, top: float, bottom_inset: float, left_open: bool,
               right_open: bool) -> tuple[Rect | None, Rect | None]:
    """Die Rechtecke der offenen Zonen: links am linken, rechts am rechten Rand, von `top` (unter der Leiste und der
    Knopfreihe) bis über den HUD-Streifen unten (`bottom_inset`). `None` = zu."""
    left_w, right_w = zone_widths(window_w, left_open, right_open)
    height = max(MIN_HEIGHT, window_h - bottom_inset - MARGIN - top)
    left = (MARGIN, top, left_w, height) if left_w > 0 else None
    right = (window_w - MARGIN - right_w, top, right_w, height) if right_w > 0 else None
    return left, right


@dataclass(frozen=True)
class Entry:
    key: str
    title: str
    closable: bool


def entries(open_keys: Iterable[str]) -> list[Entry]:
    """Die offenen Panels der rechten Zone in fester Reihenfolge (`ORDER`)."""
    wanted = set(open_keys)
    unknown = wanted - set(ORDER)
    if unknown:
        raise ValueError(f"kein Panel der rechten Zone: {sorted(unknown)}")
    return [Entry(k, TITLES[k], k in CLOSABLE) for k in ORDER if k in wanted]


@dataclass(frozen=True)
class View:
    """Was ein Frame der rechten Zone zeichnet: der angeheftete Eintrag (nur T+M), der Rest als Reiter bzw. Abschnitte, der
    gewählte Reiter und ob dieser Frame ihn setzen muss (ein Eintrag ist neu aufgegangen: Öffnen wählt ihn)."""

    pinned: Entry | None
    body: tuple[Entry, ...]
    selected: str | None
    force_selected: bool


class RightZone:
    """Sitzungszustand der rechten Zone: Variante, gewählter Reiter, eingeklappt. Hält keinen Dokumentzustand."""

    def __init__(self) -> None:
        self.variant = TABS
        self.open = True  # die Zone ist ausgeklappt (eingeklappt: nichts gezeichnet, Rechteck weg)
        self.selected: str | None = None
        self._known: frozenset[str] = frozenset()

    def set_variant(self, variant: str) -> None:
        if variant not in VARIANTS:
            raise ValueError(variant)
        self.variant = variant

    def select(self, key: str) -> None:
        self.selected = key

    def update(self, listed: list[Entry], keep: str | None = None) -> View:
        """Ein Frame: `listed` = offene Einträge. Ein neu geöffneter Eintrag wird gewählt (und klappt die Zone aus); `keep` hält
        einen Eintrag gewählt, solange etwas Modales in ihm offen ist (der Pinsel-Picker des Paint Room)."""
        keys = [e.key for e in listed]
        fresh = [k for k in keys if k not in self._known]
        self._known = frozenset(keys)
        if fresh:
            self.open = True
        pinned = next((e for e in listed if e.key == "morph"), None) if self.variant == TABS_MORPH else None
        body = tuple(e for e in listed if e is not pinned)
        body_keys = [e.key for e in body]
        force = False
        if keep in body_keys and self.selected != keep:
            self.selected, force = keep, True
        elif fresh and any(k in body_keys for k in fresh):
            self.selected, force = next(k for k in fresh if k in body_keys), True  # der vorderste neue (Räume zuerst)
        elif self.selected not in body_keys:
            self.selected = body_keys[0] if body_keys else None
            force = self.selected is not None
        return View(pinned, body, self.selected, force)
