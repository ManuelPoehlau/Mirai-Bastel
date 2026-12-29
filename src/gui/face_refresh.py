"""„Alles auffrischen“ (AD-053 §21.2) as the three panels show it - Darsteller, Charakter-Satz, Aufnahme: one line that says
what no longer fits the performer profile and the one button that fixes it. Nothing is drawn while all is up to date.
Texts German, Latin-1 only; layout and texts `PROVISIONAL`."""

from __future__ import annotations

from dataclasses import dataclass

LABEL = "Alles auffrischen"
TIP = ("Holt die veralteten Gollum-Formen neu und rechnet danach die Aufnahmen neu, die nicht mehr passen.\n"
       "Behaltene, bearbeitete und von Hand gesetzte Ziele bleiben, wie sie sind. Strg+Z nimmt es zurück.")
RGBA = (1.0, 0.62, 0.35, 1.0)


@dataclass(frozen=True)
class RefreshState:
    targets: int
    layers: int
    running: bool
    room_open: bool
    waiting_layers: int

    @property
    def shown(self) -> bool:
        return bool(self.targets or self.layers or self.running or self.waiting_layers)

    @property
    def can_start(self) -> bool:
        return bool(self.targets or self.layers) and not self.running and not self.waiting_layers

    @property
    def text(self) -> str:
        if self.running:
            return "Gollum-Formen werden neu geholt ..."
        if self.waiting_layers and self.room_open:
            return "Aufnahme rechnet neu, sobald Gesicht zuordnen zu ist"
        parts = []
        if self.targets:
            parts.append(f"{self.targets} Gollum-Ziel{'e' if self.targets != 1 else ''}")
        if self.layers:
            parts.append(f"{self.layers} Aufnahme{'n' if self.layers != 1 else ''}")
        return "Veraltet: " + " und ".join(parts)


def state(app) -> RefreshState:
    targets, layers = app.face_refresh.counts()
    return RefreshState(targets, layers, app.face_refresh.waiting, app.face_map_open, app.capture.waiting)


def draw(imgui, app, layer, key: str) -> None:
    """`key` names the panel (the button's place in the tests)."""
    st = state(app)
    if not st.shown:
        return
    imgui.text_colored(imgui.ImVec4(*RGBA), st.text)
    imgui.begin_disabled(not st.can_start)
    if imgui.button(f"{LABEL}##{key}"):
        app.capture_action("refresh_faces")
        layer.last_note = app.status_message
    imgui.end_disabled()
    layer._remember("face_refresh", key)
    if imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
        imgui.set_tooltip(TIP)
