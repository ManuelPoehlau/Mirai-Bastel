"""Die Zeitleiste als Streifen über dem HUD (AD-046 §12.3, AD-030). Liest `timeline_model.timeline_state` und ruft
`Application`; hält nur Eingabepuffer der Zahlenfelder. Keine Taste (D9).

|< < Play > >|  Bild [n]  [Scrub-Regler Start…Ende mit Key-Marken]  FPS [24]  Start [1]  Ende [48]  [x] Loop  (tote Spuren)
"""

from __future__ import annotations

from . import timeline_model as tm


class TimelinePanel:
    def __init__(self, imgui, app, layer) -> None:
        """`layer` (`ImguiLayer`): `_remember` (Rechtecke für Tests) und `last_note`."""
        self.imgui, self.app, self.layer = imgui, app, layer
        self.buf: dict = {}  # Eingabepuffer FPS / Start / Ende, nur während der Eingabe

    def draw(self) -> None:
        imgui, app = self.imgui, self.app
        st = tm.timeline_state(app)
        self._transport(st)
        imgui.same_line()
        imgui.text("Bild")
        imgui.same_line()
        imgui.set_next_item_width(52.0)
        changed, value = imgui.input_int("##tl_frame", st.frame, 0, 0)
        self.layer._remember("tl_frame", 0)
        if imgui.is_item_hovered():
            imgui.set_tooltip("Aktuelles Bild (Ansicht, kein Undo-Schritt)")
        if changed and value != st.frame:
            app.set_animation_frame(value)
        imgui.same_line()
        self._scrub(st)
        imgui.same_line()
        imgui.begin_disabled(st.busy is not None)
        self._setting(st, "fps", "FPS", int(round(st.fps)), 40.0,
                      "Bilder pro Sekunde (Standard 24); ein Undo-Schritt beim Bestätigen")
        imgui.same_line()
        self._setting(st, "start", "Start", st.start, 48.0, "Erstes Bild der Zeitleiste; ein Undo-Schritt")
        imgui.same_line()
        self._setting(st, "end", "Ende", st.end, 48.0,
                      "Letztes Bild; Keys außerhalb bleiben erhalten und werden gehalten; ein Undo-Schritt")
        imgui.same_line()
        changed, loop = imgui.checkbox("Loop", st.loop)
        imgui.end_disabled()
        self.layer._remember("tl_loop", 0)
        if imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
            imgui.set_tooltip(st.busy or "Abspielen wiederholt sich (Standard aus); ein Undo-Schritt")
        if changed and st.busy is None:
            app.set_animation_settings(loop=loop)
            self.layer.last_note = app.status_message
        if st.dead:
            imgui.same_line()
            imgui.text_colored(imgui.ImVec4(*tm.DIAMONDS[tm.DEAD].color), f"tot: {len(st.dead)}")
            self.layer._remember("tl_dead", 0)
            if imgui.is_item_hovered():
                imgui.set_tooltip("Tote Spuren (ihr Regler fehlt; nicht ausgewertet, Keys erhalten):\n"
                                  + "\n".join(label for _, label in st.dead))

    def _transport(self, st: tm.TimelineState) -> None:
        imgui, app = self.imgui, self.app
        for kind, label, tip, action in (
            ("tl_first", "|<", "Zum Startbild", lambda: app.jump_animation(False)),
            ("tl_prev", "<", "Ein Bild zurück", lambda: app.step_animation(-1)),
            ("tl_play", tm.play_label(st.playing), "Abspielen / Pause (in Echtzeit; nicht, während ein Morph-Ziel "
                                                   "bearbeitet wird)", app.toggle_animation_play),
            ("tl_next", ">", "Ein Bild vor", lambda: app.step_animation(1)),
            ("tl_last", ">|", "Zum Endbild", lambda: app.jump_animation(True)),
        ):
            if kind != "tl_first":
                imgui.same_line()
            pressed = imgui.button(f"{label}##{kind}", imgui.ImVec2(44.0 if kind == "tl_play" else 0.0, 0.0))
            self.layer._remember(kind, 0)
            if imgui.is_item_hovered():
                imgui.set_tooltip(tip)
            if pressed:
                action()
                self.layer.last_note = app.status_message

    def _scrub(self, st: tm.TimelineState) -> None:
        imgui, app = self.imgui, self.app
        width = max(120.0, imgui.get_content_region_avail().x - 330.0)
        imgui.set_next_item_width(width)
        shown = min(max(st.frame, st.start), st.end)
        changed, value = imgui.slider_int("##tl_scrub", shown, st.start, st.end, "%d",
                                          imgui.SliderFlags_.always_clamp)
        self.layer._remember("tl_scrub", 0)
        if imgui.is_item_hovered():
            imgui.set_tooltip("Ziehen = Scrubben (Ansicht, kein Undo-Schritt); Marken = Keys")
        if changed and value != st.frame:
            app.set_animation_frame(value)
        if imgui.is_item_deactivated():
            app.end_animation_scrub(value)  # AD-053 §5.8: a synced video's exact seek on release
        a, b = imgui.get_item_rect_min(), imgui.get_item_rect_max()
        inset = imgui.get_style().grab_min_size * 0.5 + 2.0
        dl = imgui.get_window_draw_list()
        color = imgui.get_color_u32(imgui.ImVec4(*tm.DIAMONDS[tm.KEYED].color))
        for frame in st.ticks:
            t = tm.tick_fraction(frame, st.start, st.end)
            if t is None:
                continue
            x = a.x + inset + t * (b.x - a.x - 2.0 * inset)
            dl.add_line(imgui.ImVec2(x, b.y - 5.0), imgui.ImVec2(x, b.y), color, 2.0)

    def _setting(self, st: tm.TimelineState, name: str, label: str, value: int, width: float, tip: str) -> None:
        imgui, app = self.imgui, self.app
        imgui.text(label)
        imgui.same_line()
        imgui.set_next_item_width(width)
        changed, typed = imgui.input_int(f"##tl_{name}", self.buf.get(name, value), 0, 0)
        self.layer._remember(f"tl_{name}", 0)
        if imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
            imgui.set_tooltip(st.busy or tip)
        if changed:
            self.buf[name] = typed
        if imgui.is_item_deactivated_after_edit():
            final = self.buf.pop(name, typed)
            if final != value:
                app.set_animation_settings(**{name: final})
                self.layer.last_note = app.status_message
        elif not imgui.is_item_active():
            self.buf.pop(name, None)
