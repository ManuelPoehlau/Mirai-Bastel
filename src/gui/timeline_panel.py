"""Die Zeitleiste als Streifen über dem HUD (AD-046 §12.3, AD-030). Liest `timeline_model.timeline_state` und ruft
`Application`; hält nur Eingabepuffer der Zahlenfelder. Keine Taste (D9).

|< < Play > >|  Bild [n]  [Spuren]  [Playblast]  [Scrub-Regler Start…Ende mit Key-Marken]  FPS [24]  Start [1]  Ende [48]  [x] Loop  (tote Spuren)

„Spuren“ klappt darüber die Spurenliste auf (§16), je Ebene:  Name | [Leiste mit Key-Marken] | n Keys | Key löschen | Spur löschen
Ein Klick auf einen Namen zeigt über der Liste die Kurve (§18, `curve_panel`).
"""

from __future__ import annotations

from . import timeline_model as tm
from .curve_panel import CurvePanel


class TimelinePanel:
    def __init__(self, imgui, app, layer) -> None:
        """`layer` (`ImguiLayer`): `_remember` (Rechtecke für Tests) und `last_note`."""
        self.imgui, self.app, self.layer = imgui, app, layer
        self.tracks_open = False  # die Spurenliste (Ansicht, Standard zu)
        self.curve = CurvePanel(imgui, app, layer)
        self._groups: tuple = ()  # was sie in diesem Bild zeigt (`tracks_height` liest es, `draw_tracks` zeichnet es)
        self.playblast_setup = False  # statt des Streifens stehen die Playblast-Optionen (Ansicht)
        self.buf: dict = {}  # Eingabepuffer FPS / Start / Ende, nur während der Eingabe

    def draw(self) -> None:
        imgui, app = self.imgui, self.app
        st = tm.timeline_state(app)
        if self.playblast_setup and st.busy is None:
            self._playblast_options(st)
            return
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
        if imgui.button(f"{tm.TRACKS_BUTTON} {'[-]' if self.tracks_open else '[+]'}##tl_tracks"):
            self.tracks_open = not self.tracks_open
        self.layer._remember("tl_tracks", 0)
        if imgui.is_item_hovered():
            imgui.set_tooltip(tm.TRACKS_HINT)
        imgui.same_line()
        imgui.begin_disabled(st.busy is not None)
        if imgui.button("Playblast##tl_playblast"):
            self.playblast_setup = True
        imgui.end_disabled()
        self.layer._remember("tl_playblast", 0)
        if imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
            imgui.set_tooltip(st.busy or tm.PLAYBLAST_HINT)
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

    def _playblast_options(self, st: tm.TimelineState) -> None:
        """Die Optionen vor der Aufnahme, an der Stelle des Streifens (§17): die Szene bleibt dabei bedienbar, so lässt
        sich der Ausschnitt noch einstellen."""
        imgui = self.imgui
        imgui.text("Playblast")
        imgui.same_line()
        self._setting(st, "start", "Start", st.start, 48.0, "Erstes Bild (das der Zeitleiste); ein Undo-Schritt")
        imgui.same_line()
        self._setting(st, "end", "Ende", st.end, 48.0, "Letztes Bild (das der Zeitleiste); ein Undo-Schritt")
        imgui.same_line()
        choice = self.layer.playblast.options()
        if choice is not None:
            self.playblast_setup = False
        if choice:
            self.app.playblast.start()
            self.layer.last_note = self.app.status_message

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

    # -- die Spurenliste (AD-046 §16) ----------------------------------------------------------------------------------

    def tracks_height(self, window_h: float) -> float:
        """Die Höhe der Spurenliste in diesem Bild, 0 solange sie zu ist."""
        self._groups = tm.track_groups(self.app) if self.tracks_open else ()
        if not self.tracks_open:
            return 0.0
        return tm.tracks_height(self._groups, window_h, self.curve.find(self._groups) is not None)

    def _delete(self, lines, frame: int | None = None) -> None:
        self.app.delete_stored_tracks([line.stored for line in lines], frame)
        self.layer.last_note = self.app.status_message

    def draw_tracks(self) -> None:
        imgui, app, groups = self.imgui, self.app, self._groups
        st = tm.timeline_state(app)
        here = [line for group in groups for line in group.lines if line.here]
        imgui.text("Spuren")
        imgui.same_line()
        imgui.begin_disabled(st.busy is not None or not here)
        pressed = imgui.small_button(f"Alle Keys bei Bild {st.frame} löschen ({len(here)})##tl_keys_here")
        imgui.end_disabled()
        self.layer._remember("tl_keys_here", 0)
        self._tip(st, "In allen Spuren den Key beim aktuellen Bild löschen (ein Undo-Schritt)")
        if pressed:
            self._delete(here, st.frame)
        if not groups:
            imgui.text_disabled(tm.NO_TRACKS)
            return
        lo, hi = tm.lane_range(groups, st.start, st.end)
        self.curve.draw(st, groups, lo, hi)
        if imgui.begin_child("##tl_track_rows"):
            flags = imgui.TableFlags_.sizing_fixed_fit
            if imgui.begin_table("##tl_track_table", 5, flags):
                for name, stretch in (("name", 0), ("lane", 1), ("count", 0), ("key", 0), ("track", 0)):
                    imgui.table_setup_column(name, imgui.TableColumnFlags_.width_stretch if stretch
                                             else imgui.TableColumnFlags_.width_fixed)
                for group in groups:
                    self._group_row(st, group)
                    for index, line in enumerate(group.lines):
                        imgui.push_id(f"tl_track_{group.layer_id}_{index}")
                        self._track_row(st, group, line, (group.layer_id, index), lo, hi)
                        imgui.pop_id()
                imgui.end_table()
        imgui.end_child()

    def _tip(self, st: tm.TimelineState, text: str) -> None:
        if self.imgui.is_item_hovered(self.imgui.HoveredFlags_.allow_when_disabled):
            self.imgui.set_tooltip(st.busy or text)

    def _group_row(self, st: tm.TimelineState, group: tm.TrackGroup) -> None:
        imgui = self.imgui
        imgui.table_next_row()
        imgui.table_next_column()
        imgui.text_disabled(group.name)
        imgui.table_set_column_index(4)
        imgui.begin_disabled(st.busy is not None)
        pressed = imgui.small_button(f"Alle löschen##tl_group_{group.layer_id}")
        imgui.end_disabled()
        self.layer._remember("tl_group_delete", group.layer_id)
        self._tip(st, f"Alle {len(group.lines)} Spuren in \"{group.name}\" löschen (ein Undo-Schritt)")
        if pressed:
            self._delete(group.lines)

    def _track_row(self, st: tm.TimelineState, group: tm.TrackGroup, line: tm.TrackLine, key: tuple, lo: int,
                   hi: int) -> None:
        imgui, layer = self.imgui, self.layer
        imgui.table_next_row()
        imgui.table_next_column()
        dead = not (line.live or line.waiting)
        if dead:
            imgui.push_style_color(imgui.Col_.text, imgui.ImVec4(*tm.DIAMONDS[tm.DEAD].color))
        width = imgui.calc_text_size(line.label).x
        clicked, _on = imgui.selectable(f"{line.label}##name", self.curve.shows(group, line), 0, imgui.ImVec2(width, 0.0))
        if dead:
            imgui.pop_style_color()
        layer._remember("tl_track_name", key)
        if imgui.is_item_hovered():
            imgui.set_tooltip(tm.NAME_HINT)
        if clicked:
            self.curve.toggle(group, line)
        imgui.table_next_column()
        self._lane(st, line, key, lo, hi)
        imgui.table_next_column()
        imgui.text_disabled(line.count_text)
        imgui.table_next_column()
        if line.span is None:
            imgui.begin_disabled(st.busy is not None or not line.here)
            pressed = imgui.small_button("Key löschen")
            imgui.end_disabled()
            layer._remember("tl_track_key", key)
            self._tip(st, f"Den Key bei Bild {st.frame} löschen" if line.here else f"Kein Key bei Bild {st.frame}")
            if pressed:
                self._delete((line,), st.frame)
        imgui.table_next_column()
        imgui.begin_disabled(st.busy is not None)
        pressed = imgui.small_button("Spur löschen")
        imgui.end_disabled()
        layer._remember("tl_track_delete", key)
        self._tip(st, "Die ganze Spur löschen (Strg+Z holt sie zurück)")
        if pressed:
            self._delete((line,))

    def _lane(self, st: tm.TimelineState, line: tm.TrackLine, key: tuple, lo: int, hi: int) -> None:
        """Die Leiste einer Spur: eine Raute je Key, ein Balken für eine Aufnahme, ein Strich beim aktuellen Bild."""
        imgui, app = self.imgui, self.app
        width, height = max(80.0, imgui.get_content_region_avail().x), imgui.get_text_line_height()
        pressed = imgui.invisible_button("##lane", imgui.ImVec2(width, height))
        self.layer._remember("tl_track_lane", key)
        a, b = imgui.get_item_rect_min(), imgui.get_item_rect_max()
        inset = tm.MARK_REACH
        inner = width - 2.0 * inset
        cy, r = (a.y + b.y) * 0.5, height * 0.32

        def x_of(frame: float) -> float:
            return a.x + inset + inner * (min(max(frame, lo), hi) - lo) / max(1, hi - lo)

        def color(rgba) -> int:
            return imgui.get_color_u32(imgui.ImVec4(*rgba))

        hit = tm.mark_at(imgui.get_io().mouse_pos.x - a.x - inset, line.frames, lo, hi, inner)
        dl = imgui.get_window_draw_list()
        dl.add_rect_filled(a, b, color((1.0, 1.0, 1.0, 0.05)))
        if line.span is not None:
            dl.add_rect_filled(imgui.ImVec2(x_of(line.span[0]), cy - 2.0), imgui.ImVec2(x_of(line.span[1]), cy + 2.0),
                               color((0.45, 0.65, 0.9, 0.8)))
        now = x_of(st.frame)
        dl.add_line(imgui.ImVec2(now, a.y), imgui.ImVec2(now, b.y), color((1.0, 1.0, 1.0, 0.45)), 1.0)
        hovered = imgui.is_item_hovered()
        for frame in line.frames:
            x = x_of(frame)
            size = r + 1.5 if hovered and frame == hit else r
            state = tm.MODIFIED if hovered and frame == hit else tm.KEYED if line.live else tm.NONE
            dl.add_quad_filled(imgui.ImVec2(x, cy - size), imgui.ImVec2(x + size, cy), imgui.ImVec2(x, cy + size),
                               imgui.ImVec2(x - size, cy), color(tm.DIAMONDS[state].color))
        if hovered:
            if line.span is not None:
                imgui.set_tooltip(tm.SAMPLED_HINT)
            else:
                imgui.set_tooltip(tm.LANE_HINT if hit is None else f"Bild {hit}\n{tm.LANE_HINT}")
        if pressed and hit is not None:
            if imgui.get_io().key_shift:
                self._delete((line,), hit)
            else:
                app.set_animation_frame(hit)
