"""The performer panel (AD-053 slice 1): the section „Darsteller“ of the Animation area. Draws `performer_model.state`
and calls `Application.performer_action` / `open_performer` / `close_performer`. No document state, no key.

Darsteller öffnen | Bewegungs-Aufnahme, Neutral von / bis | Satz 16 / 33, die Ausdrücke (Bild, < >, Hier,
Passt, L/R geteilt) | Rechnung (Begrenzt, Glätten, MediaPipe-Hilfe, Kopf nachführen) | Ansicht (Nebeneinander, Abstand, Lücken) |
das gezeigte Bild (Gewichte, größte Lücke) | Profil (Name, speichern, laden) | Rückgängig, Schließen
"""

from __future__ import annotations

from . import face_refresh
from . import performer_model as pm
from .morph_panel import fit

_SPLIT_WIDTH = 56.0  # „L/R“ at the end of a pair's row


class PerformerPanel:
    def __init__(self, imgui, app, layer) -> None:
        self.imgui, self.app, self.layer = imgui, app, layer
        self.name_buf: str | None = None
        self.only_open = False  # „Nur offene zeigen“ (view state of the panel)

    def _act(self, name: str, *args) -> bool:
        done = self.app.performer_action(name, *args)
        self.layer.last_note = self.app.status_message
        return done

    def _tip(self, text: str) -> None:
        if self.imgui.is_item_hovered(self.imgui.HoveredFlags_.allow_when_disabled):
            self.imgui.set_tooltip(text)

    def draw(self) -> None:
        imgui, app, layer = self.imgui, self.app, self.layer
        st = pm.state(app)
        if not st.open:
            if imgui.button(pm.OPEN):
                app.open_performer()
                layer.last_note = app.status_message
            layer._remember("performer_open", 0)
            self._tip("Darsteller-Satz aus deiner Bewegungs-Aufnahme bauen und Aufnahmen damit nachbauen "
                      "(noch ohne Gollum)")
            return
        self._take(st)
        self._expressions(st)
        self._solve(st)
        self._view(st)
        self._frame(st)
        self._profile(st)
        self._footer(st)

    # -- the ROM take and the neutral range -----------------------------------------------------------------------------
    def _take(self, st: pm.PanelState) -> None:
        imgui, layer = self.imgui, self.layer
        imgui.separator_text("Bewegungs-Aufnahme")
        if st.take_name is None:
            imgui.text_wrapped(pm.HINT_TAKE)
        if st.rom_name is None:
            imgui.text_disabled("noch keine")
        else:
            loaded = "geladen" if st.rom_loaded else "nicht geladen - zum Wählen wieder laden"
            imgui.text(f"{st.rom_name} ({loaded})")
            if not st.has_scores:
                imgui.text_disabled("ohne MediaPipe-Werte (CSV fehlt): Bilder von Hand wählen")
        imgui.begin_disabled(st.take_name is None)
        if imgui.button("Als Bewegungs-Aufnahme übernehmen"):
            self._act("adopt")
        imgui.end_disabled()
        layer._remember("performer_adopt", 0)
        self._tip("Das geladene Face Mesh (Video und Face Mesh) wird die Bewegungs-Aufnahme")
        imgui.text(f"Neutral: {pm.neutral_text(st.neutral)}")
        imgui.text_wrapped(pm.NEUTRAL_HINT)
        imgui.begin_disabled(not st.rom_loaded)
        for i, (label, args, kind, tip) in enumerate((
                ("Von hier", ("neutral", "start"), "performer_neutral_start", "Neutral von = das gezeigte Bild"),
                ("Bis hier", ("neutral", "end"), "performer_neutral_end", "Neutral bis = das gezeigte Bild"),
                ("Videoleiste", ("neutral_lane",), "performer_neutral_lane",
                 "Von / Bis der Videoleiste (Kamera > Video) als neutralen Bereich übernehmen"))):
            if i:
                imgui.same_line()
            if imgui.small_button(f"{label}##performer_neutral"):
                self._act(*args)
            layer._remember(kind, 0)
            self._tip(tip)
        imgui.end_disabled()

    # -- the expressions ------------------------------------------------------------------------------------------------
    def _expressions(self, st: pm.PanelState) -> None:
        imgui, layer = self.imgui, self.layer
        imgui.separator_text("Ausdrücke")
        for size in (16, 33):
            if size == 33:
                imgui.same_line()
            if imgui.radio_button(f"Satz {size}##performer_set", st.set_size == size):
                self._act("option", "set_size", size)
            layer._remember("performer_set", size)
        imgui.begin_disabled(not st.rom_loaded)
        if imgui.small_button("Alle Vorschläge passen"):
            self._act("confirm_all")
        imgui.end_disabled()
        layer._remember("performer_confirm_all", 0)
        face_refresh.draw(imgui, self.app, layer, "performer")
        imgui.text_disabled("Klick auf einen Ausdruck: sein Bild im Video")
        imgui.text_colored(imgui.ImVec4(*pm.SUGGESTED_RGBA), "blau: Vorschlag")
        imgui.same_line()
        imgui.text_colored(imgui.ImVec4(*pm.ARTIST_RGBA), "orange: gewählt")
        imgui.same_line()
        imgui.text_colored(imgui.ImVec4(*pm.WARN_RGBA), "rot: prüfen")
        in_set = [row for row in st.rows if row.in_set]
        still_open = [row for row in in_set if row.still_open]
        _changed, self.only_open = imgui.checkbox(f"Nur offene zeigen ({len(still_open)} von {len(in_set)})##performer",
                                                  self.only_open)
        layer._remember("performer_only_open", 0)
        self._tip("Zeigt nur, was noch fehlt, geprüft oder bestätigt werden muss")
        if self.only_open and not still_open:
            imgui.text_disabled("alles gewählt")
        for row in still_open if self.only_open else in_set:
            imgui.push_id(f"perf_{row.key}")
            width = imgui.get_content_region_avail().x - (_SPLIT_WIDTH if row.paired else 0.0)
            clicked = imgui.selectable(fit(imgui, row.label, width), row.selected, 0, imgui.ImVec2(width, 0.0))[0]
            layer._remember("performer_row", row.key)
            if clicked:
                self._act("select", row.key)
            if row.paired:
                imgui.same_line()
                changed, on = imgui.checkbox("L/R", row.split)
                layer._remember("performer_split", row.key)
                self._tip("L/R geteilt. An: einmal beidseitig vorgemacht, Mirai teilt in links und rechts.\n"
                          "Aus: jede Seite mit eigenem Bild")
                if changed:
                    self._act("split", row.key, on)
            for cell in row.cells:
                self._cell(st, row, cell)
            if row.candidates:
                self._candidates(st, row)
            imgui.pop_id()

    def _candidates(self, st: pm.PanelState, row: pm.MovementRow) -> None:
        """MediaPipe names no frame for this movement: the frames its measured motion offers, one after the other."""
        imgui = self.imgui
        imgui.indent()
        imgui.begin_disabled(not st.rom_loaded)
        if imgui.small_button(f"Kandidat im Video zeigen ({row.candidates})"):
            self._act("candidate", row.key)
        imgui.end_disabled()
        self.layer._remember("performer_candidate", row.key)
        self._tip("Springt reihum zu den Bildern, in denen sich diese Stelle am stärksten bewegt; 'Hier' nimmt das "
                  "gezeigte")
        imgui.unindent()

    def _cell(self, st: pm.PanelState, row: pm.MovementRow, cell: pm.PickCell) -> None:
        imgui, layer = self.imgui, self.layer
        side = () if cell.side is None else (cell.side,)
        sid = cell.side or "-"
        imgui.indent()
        if cell.side is not None:
            imgui.text("links" if cell.side == "L" else "rechts")
            imgui.same_line()
        imgui.text_colored(imgui.ImVec4(*cell.rgba), cell.text)
        self._tip(cell.tip)
        imgui.begin_disabled(not st.rom_loaded)
        for label, action, tip in (("<", ("step", row.key, -1, *side), "Ein Bild zurück"),
                                   (">", ("step", row.key, 1, *side), "Ein Bild vor"),
                                   ("Hier", ("pick_current", row.key, *side), "Das gezeigte Videobild wählen")):
            imgui.same_line()
            if imgui.small_button(f"{label}##{sid}"):
                self._act(*action)
            layer._remember(f"performer_{action[0]}", f"{row.key}{sid}")
            self._tip(tip)
        if cell.origin == "suggested":
            imgui.same_line()
            if imgui.small_button(f"Passt##{sid}"):
                self._act("confirm", row.key)
            layer._remember("performer_confirm", f"{row.key}{sid}")
        if cell.frame is not None:
            imgui.same_line()
            if imgui.small_button(f"x##{sid}"):
                self._act("clear_pick", row.key, *side)
            layer._remember("performer_clear", f"{row.key}{sid}")
            self._tip("Wahl entfernen (der Ausdruck fehlt dann im Satz)")
        imgui.end_disabled()
        imgui.unindent()

    # -- solve and view -------------------------------------------------------------------------------------------------
    def _check(self, label: str, value: bool, option: str, tip: str) -> None:
        imgui = self.imgui
        changed, on = imgui.checkbox(label, value)
        self.layer._remember("performer_option", option)
        self._tip(tip)
        if changed:
            self._act("option", option, on)

    def _solve(self, st: pm.PanelState) -> None:
        imgui = self.imgui
        opened = imgui.collapsing_header("Rechnung##performer_solve")
        self.layer._remember("performer_fold", "solve")
        if not opened:
            return
        self._check("Begrenzt", st.bounded, "bounded", "An: jedes Gewicht zwischen 0 und 120 %. Aus: unbegrenzt")
        imgui.same_line()
        self._check("Glätten", st.smooth, "smooth", "One-Euro-Filter auf den Punkten der ganzen Aufnahme "
                    "(vorwärts und rückwärts, ohne Verzögerung). An: weniger Zittern, sehr kurze Spitzen werden "
                    "etwas kleiner")
        if st.smooth and not st.smooth_ready:
            imgui.text_disabled(f"(glättet ... {int(100 * st.smooth_progress)} %)")
        imgui.same_line()
        self._check("MediaPipe-Hilfe", st.prior, "prior", "Zieht die Gewichte leicht zu MediaPipes eigenen Werten "
                    "(braucht die CSV neben der Aufnahme)")
        self._check("Kopf nachführen", st.pose, "pose", "Rechnet in jedem Bild kleine Verschiebungen, Drehungen und "
                    "Tiefenfehler des ganzen Kopfes heraus, damit sie nicht als Ausdruck oder Lücke zählen")
        imgui.same_line()
        self._check("Mitbewegung", st.carry, "carry", "Jeder Ausdruck bringt mit, wie MediaPipe beim Aufnehmen den "
                    "Rest des Gesichts mitbewegt hat (z. B. Stirn kippt, wenn die Unterlippe runtergeht)")

    def _view(self, st: pm.PanelState) -> None:
        imgui, layer = self.imgui, self.layer
        opened = imgui.collapsing_header("Ansicht##performer_view")
        layer._remember("performer_fold", "view")
        if not opened:
            return
        self._check("Nebeneinander", st.side_by_side, "side_by_side", "Links dein getracktes Gesicht (orange), "
                    "rechts das aus deinen Ausdrücken nachgebaute (violett)")
        imgui.same_line()
        self._check("Lücken", st.gaps_on, "gaps_on", "Wie viel der Bewegung einer Region der Nachbau nicht "
                    "erklärt: grün unter 25 %, gelb bis 50 %, rot darüber. Darunter der Streifen in der Videoleiste")
        imgui.set_next_item_width(160.0)
        changed, value = imgui.slider_float("Abstand##performer_offset", st.offset_cm, 4.0, 40.0, "%.0f cm")
        layer._remember("performer_offset", 0)
        if changed:
            self._act("option", "offset_cm", value)
        if st.strip_line:
            imgui.text_disabled(st.strip_line)
        if st.gaps_on:
            if imgui.button("Lücken-Bericht"):
                self._act("report")
            layer._remember("performer_report", 0)
            self._tip("Schreibt nach performers/reports/, welche Regionen wann und bei welchem Ausdruck grün, gelb "
                      "oder rot sind (Textdatei)")

    def _frame(self, st: pm.PanelState) -> None:
        imgui = self.imgui
        imgui.separator_text("Gezeigtes Bild")
        imgui.text_wrapped(st.frame_line)
        if st.weights:
            imgui.text_wrapped(", ".join(pm.weight_text(n, w) for n, w in st.weights))

    # -- the profile and the footer -------------------------------------------------------------------------------------
    def _profile(self, st: pm.PanelState) -> None:
        imgui, layer = self.imgui, self.layer
        imgui.separator_text("Profil")
        imgui.text(st.profile_line)
        if st.profile_error:
            imgui.text_disabled(st.profile_error)
        if self.name_buf is None:
            self.name_buf = st.display_name
        imgui.set_next_item_width(160.0)
        _changed, self.name_buf = imgui.input_text("Name##performer_name", self.name_buf)
        layer._remember("performer_name", 0)
        if imgui.button("Profil speichern"):
            self._act("save", self.name_buf)
        layer._remember("performer_save", 0)
        self._tip("Speichert in den Ordner performers/ (nicht im Git)")
        if st.profiles:
            imgui.set_next_item_width(160.0)
            if imgui.begin_combo("##performer_load", "Profil laden ..."):
                for label, path in st.profiles:
                    if imgui.selectable(label, False)[0]:
                        if self._act("load", path):
                            self.name_buf = None
                imgui.end_combo()
            layer._remember("performer_load", 0)

    def _footer(self, st: pm.PanelState) -> None:
        imgui, app, layer = self.imgui, self.app, self.layer
        imgui.separator()
        imgui.begin_disabled(not st.can_undo)
        if imgui.small_button("Rückgängig"):
            self._act("undo")
        imgui.end_disabled()
        layer._remember("performer_undo", 0)
        self._tip("Strg+Z wirkt, solange Darsteller offen ist, nur auf die Wahl hier")
        imgui.same_line()
        imgui.begin_disabled(not st.can_redo)
        if imgui.small_button("Wiederholen"):
            self._act("redo")
        imgui.end_disabled()
        layer._remember("performer_redo", 0)
        imgui.same_line()
        if imgui.small_button("Schließen##performer"):
            app.close_performer()
            layer.last_note = app.status_message
        layer._remember("performer_close", 0)
        if st.close_asked:
            imgui.text_disabled("Ungespeicherte Wahl:")
            imgui.same_line()
            if imgui.small_button("Verwerfen und schließen"):
                app.close_performer(force=True)
                layer.last_note = app.status_message
                self.name_buf = None
            layer._remember("performer_discard", 0)
