"""Die Playblast-Leiste (AD-046 §17): steht allein an der Stelle der Zeitleiste, solange ein Playblast aufnimmt oder läuft.

Aufnahme:  Playblast  [Fortschritt n / N, noch ca. s]  [Abbrechen]
Ansicht:   |< < Play > >|  Bild n  [Regler]  FPS  [x] Loop   [x] SubD  [ ] Fein  [Neu aufnehmen]  [Schließen]

Keine eigene Taste (D9); Esc schließt über die Sitzung des Controllers. Texte `PROVISIONAL`, nur Latin-1.
"""

from __future__ import annotations

SUBD_TIP = "Mit SubD aufnehmen, auch wenn es gerade aus ist (Stufe wie eingestellt); gilt für die nächste Aufnahme"
FINE_TIP = ("Jedes Bild so aufnehmen, wie LookDev es in Ruhe zeigt (alle Verfeinerungen); dauert deutlich länger, "
            "gilt für die nächste Aufnahme")
#: Platz rechts vom Regler für Loop, SubD, Fein und die Knöpfe
RIGHT_WIDTH = 440.0


def progress_text(done: int, total: int, left: float | None) -> str:
    text = f"Bild {done} / {total}"
    return text if left is None else f"{text}, noch ca. {max(1, round(left))} s"


class PlayblastPanel:
    def __init__(self, imgui, app, layer) -> None:
        self.imgui, self.app, self.layer = imgui, app, layer

    def draw(self) -> None:
        if self.app.playblast.recording:
            self._recording()
        else:
            self._showing()

    def _button(self, key: str, label: str, tip: str = "") -> bool:
        imgui = self.imgui
        pressed = imgui.button(f"{label}##{key}")
        self.layer._remember(key, 0)
        if tip and imgui.is_item_hovered():
            imgui.set_tooltip(tip)
        return pressed

    def _check(self, key: str, label: str, value: bool, tip: str) -> bool:
        imgui = self.imgui
        _, value = imgui.checkbox(f"{label}##{key}", value)
        self.layer._remember(key, 0)
        if imgui.is_item_hovered():
            imgui.set_tooltip(tip)
        return value

    def _recording(self) -> None:
        imgui, pb = self.imgui, self.app.playblast
        done, total, left = pb.progress()
        imgui.text("Playblast")
        imgui.same_line()
        width = max(120.0, imgui.get_content_region_avail().x - 110.0)
        imgui.progress_bar(done / max(1, total), imgui.ImVec2(width, 0.0), progress_text(done, total, left))
        imgui.same_line()
        if self._button("pb_cancel", "Abbrechen", "Aufnahme verwerfen (Esc)"):
            pb.close()

    def _showing(self) -> None:
        imgui, pb = self.imgui, self.app.playblast
        film = pb.film
        for key, label, tip, action in (
            ("pb_first", "|<", "Zum ersten Bild", lambda: pb.show(0)),
            ("pb_prev", "<", "Ein Bild zurück", lambda: pb.show(film.index - 1)),
            ("pb_play", "Pause" if film.playing else "Play", "Abspielen / Pause in Echtzeit", pb.toggle_play),
            ("pb_next", ">", "Ein Bild vor", lambda: pb.show(film.index + 1)),
            ("pb_last", ">|", "Zum letzten Bild", lambda: pb.show(film.last)),
        ):
            if self._button(key, label, tip):
                action()
            imgui.same_line()
        imgui.set_next_item_width(max(100.0, imgui.get_content_region_avail().x - RIGHT_WIDTH))
        changed, frame = imgui.slider_int("##pb_scrub", film.frame, film.start, film.start + film.last, "Bild %d",
                                          imgui.SliderFlags_.always_clamp)
        self.layer._remember("pb_scrub", 0)
        if changed:
            pb.show(frame - film.start)
        imgui.same_line()
        imgui.text(f"{film.fps:g} FPS")
        imgui.same_line()
        film.loop = self._check("pb_loop", "Loop", film.loop, "Der Playblast wiederholt sich")
        imgui.same_line()
        pb.subd = self._check("pb_subd", "SubD", pb.subd, SUBD_TIP)
        if pb.lookdev:
            imgui.same_line()
            pb.fine = self._check("pb_fine", "Fein", pb.fine, FINE_TIP)
        imgui.same_line()
        again = self._button("pb_again", "Neu aufnehmen", "Dieselbe Ansicht noch einmal aufnehmen")
        imgui.same_line()
        if self._button("pb_close", "Schließen", "Zurück zur Szene (Esc)"):
            pb.close()
        elif again:
            pb.start()
