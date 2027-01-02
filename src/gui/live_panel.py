"""The section „Live-Vorschau“ of the Animation area (AD-053 §24, trial): draws `Application.live_face` and calls it. No
document state, no key.

[x] Live | was ankommt | [Neutral neu] | Glätten: aus leicht stark | Bilder pro Sekunde, Verzögerung | [Messbericht]
"""

from __future__ import annotations

from mirai.capture import live
from mirai.controllers import live_face as lf

from .capture_model import latin1

INTRO = 'Gollum folgt deinem Gesicht, ohne dass etwas gespeichert wird. Dazu start\\Live auf Gollum.bat starten.'
LEVEL_TIPS = {
    live.OFF: "Wie das Tracking es liefert: am schnellsten, zittert",
    live.LIGHT: "Ruhiger, kaum langsamer",
    live.STRONG: "Am ruhigsten, folgt merklich später",
}


def state_text(face) -> str:
    """What the live link does now."""
    if not face.on:
        return "aus"
    if face.silent:
        return "wartet auf den Tracker (Live auf Gollum.bat)"
    if not face.packet.face:
        return "kein Gesicht im Bild - Gollum hält die letzte Pose"
    if face.solve.asking:
        return "Neutral wird gemessen: ruhig auf den Bildschirm schauen"
    return "läuft"


def number_lines(face) -> tuple:
    """The two measured lines, () without results in the last seconds."""
    found = face.numbers() if face.on else None
    if found is None:
        return ()
    age, slow = found["age"]
    return (f"{found['fps']:.0f} Bilder pro Sekunde",
            f"Verzögerung etwa {(age + lf.CAMERA_MS) / 1000.0:.2f} s".replace(".", ",")
            + f" (Handy {lf.CAMERA_MS} + PC {age:.0f} ms, langsam {slow:.0f})")


def targets_text(app) -> str:
    head, bound = app.capture.host.bindings()
    if head is None:
        return "Ohne Gesicht zuordnen: nur Kiefer, Lider, Blick"
    text = f"{len(bound)} von 33 Ausdrücken haben ein Gollum-Ziel"
    return text if app.head_ready() else text + "; ohne Kopfdrehung (Abschnitt Kopf: Kopf vorbereiten)"


class LivePanel:
    def __init__(self, imgui, app, layer) -> None:
        self.imgui, self.app, self.layer = imgui, app, layer

    def _tip(self, text: str) -> None:
        if self.imgui.is_item_hovered(self.imgui.HoveredFlags_.allow_when_disabled):
            self.imgui.set_tooltip(text)

    def draw(self) -> None:
        imgui, layer, face = self.imgui, self.layer, self.app.live_face
        imgui.text_wrapped(INTRO)
        changed, on = imgui.checkbox("Live", face.on)
        layer._remember("live_on", 0)
        self._tip("Aus: Gollum steht wieder wie vorher. Abspielen, Speichern und Bearbeiten schalten Live auch aus")
        if changed:
            face.start() if on else face.stop()
            layer.last_note = self.app.status_message
        imgui.same_line()
        imgui.text_wrapped(state_text(face))
        imgui.text_disabled(latin1(targets_text(self.app)))
        imgui.begin_disabled(not face.on)
        if imgui.button("Neutral neu"):
            face.ask_neutral()
            layer.last_note = self.app.status_message
        imgui.end_disabled()
        layer._remember("live_neutral", 0)
        self._tip("Eine Sekunde ruhig und gerade auf den Bildschirm schauen: das ist dann Blick geradeaus, Kopf gerade "
                  "und Lider offen")
        imgui.text("Glätten")
        for level in live.LEVELS:
            imgui.same_line()
            if imgui.radio_button(level, face.level == level):
                face.set_level(level)
            layer._remember("live_level", level)
            self._tip(LEVEL_TIPS[level])
        for line in number_lines(face):
            imgui.text_wrapped(line)
        imgui.begin_disabled(face.numbers(None) is None)
        if imgui.button("Messbericht"):
            face.write_report()
            layer.last_note = self.app.status_message
        imgui.end_disabled()
        layer._remember("live_report", 0)
        self._tip("Schreibt Bildrate und Verzögerung seit dem Einschalten nach performers\\reports (keine Gesichtsdaten)")
