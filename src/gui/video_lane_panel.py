"""Die Videoleiste über der Zeitleiste (AD-047 §15, AD-030): liest `video_lane_model.lane_state` und ruft nur die
vorhandenen Video-Wege von `Application` (Scrub, Loslassen, ±1, Play). Hält keinen Zustand. Keine Taste.

Video  < Play >  Bild 123 / 599 · 4,10 s  [Spur Von…Bis: Striche, Abspielkopf, Marke am Rand außerhalb]  78 – 244

Die Spur ist ein `invisible_button` mit Zeichnung auf der Fenster-Zeichenliste (wie das Blick-Pad, `eye_panel`):
drücken hält an und springt zum Bild unter dem Zeiger, ziehen = gebündelte genaue Sprünge, loslassen = genau das Bild
unter dem Zeiger (AD-047 §7, `VideoReference.scrub` / `end_scrub`).
"""

from __future__ import annotations

from . import video_lane_model as vm


class VideoLanePanel:
    def __init__(self, imgui, app, layer) -> None:
        """`layer` (`ImguiLayer`): `_remember` (Rechtecke für Tests) und `last_note`."""
        self.imgui, self.app, self.layer = imgui, app, layer

    def draw(self) -> None:
        imgui, app = self.imgui, self.app
        st = vm.lane_state(app)
        if st is None:
            return
        imgui.text_colored(imgui.ImVec4(*vm.MUTED), vm.LABEL)
        imgui.same_line()
        self._transport(st)
        imgui.same_line()
        video = app.likeness.video
        reserve = imgui.calc_text_size(vm.frame_line_template(st.last, video.duration)).x if st.stepped else 0.0
        x = imgui.get_cursor_pos_x()
        imgui.text(st.frame_line)
        self.layer._remember("vl_frame", 0)
        if not st.stepped:
            imgui.same_line()
            imgui.text_disabled(vm.NO_RATE)
            return
        spacing = imgui.get_style().item_spacing.x
        imgui.same_line(x + max(reserve, imgui.get_item_rect_size().x) + 2.0 * spacing)
        label_w = imgui.calc_text_size(vm.RANGE_ALL).x
        width = max(60.0, imgui.get_content_region_avail().x - label_w - 2.0 * spacing)
        self._track(st, width)
        imgui.same_line(0.0, 2.0 * spacing)
        if st.ranged:
            imgui.text(st.range_label)
        else:
            imgui.text_disabled(st.range_label)
        self.layer._remember("vl_range", 0)
        if imgui.is_item_hovered():
            imgui.set_tooltip(vm.RANGE_HINT)

    def _transport(self, st: vm.VideoLaneState) -> None:
        imgui, app = self.imgui, self.app
        for kind, label, tip, action, repeat in (
            ("vl_prev", vm.PREV, vm.PREV_HINT, lambda: app.step_likeness_video(-1), True),
            ("vl_play", f"{'Pause' if st.playing else 'Play'}##vl_play", vm.PLAY_HINT,
             app.toggle_likeness_video_play, False),
            ("vl_next", vm.NEXT, vm.NEXT_HINT, lambda: app.step_likeness_video(1), True),
        ):
            if kind != "vl_prev":
                imgui.same_line()
            if repeat:
                imgui.push_item_flag(imgui.ItemFlags_.button_repeat, True)  # halten = wiederholen
            pressed = imgui.button(label, imgui.ImVec2(48.0 if kind == "vl_play" else 0.0, 0.0))
            if repeat:
                imgui.pop_item_flag()
            self.layer._remember(kind, 0)
            if imgui.is_item_hovered():
                imgui.set_tooltip(tip)
            if pressed:
                action()
                self.layer.last_note = app.status_message

    def _track(self, st: vm.VideoLaneState, width: float) -> None:
        imgui, app = self.imgui, self.app
        height = imgui.get_frame_height()
        imgui.invisible_button("##vl_track", imgui.ImVec2(width, height))
        self.layer._remember("vl_track", 0)
        a, b = imgui.get_item_rect_min(), imgui.get_item_rect_max()
        x0, w = a.x, b.x - a.x
        mouse_x = imgui.get_io().mouse_pos.x
        frame = st.frame
        if imgui.is_item_active():
            target = vm.frame_at_x(mouse_x, x0, w, st.lo, st.hi)
            app.scrub_likeness_video(target)  # coalesced exact seeks; the same target again is free
            frame = target
        if imgui.is_item_deactivated():
            target = vm.frame_at_x(mouse_x, x0, w, st.lo, st.hi)
            app.end_likeness_video_scrub(target)
            frame = target
        cells = self._gap_cells(st)
        if imgui.is_item_hovered() or imgui.is_item_active():
            hover = vm.frame_at_x(mouse_x, x0, w, st.lo, st.hi)
            tip = f"Bild {hover}" if imgui.is_item_active() else f"Bild {hover}\n{vm.TRACK_HINT}"
            if cells is not None:
                from .performer_model import strip_tooltip

                tip += "\n" + strip_tooltip(cells[hover - st.lo])
            imgui.set_tooltip(tip)
        self._paint(st, frame, a, b)
        if cells is not None:
            self._paint_gaps(st, cells, a, b)

    def _gap_cells(self, st: vm.VideoLaneState):
        """AD-053 §5.7: the strip „Lücke“ (worst region per frame) while the performer room shows gaps."""
        room = getattr(self.app, "performer", None)
        if room is None or not room.open or not room.gaps_on:
            return None
        video = self.app.likeness.video
        return room.strip_cells(st.lo, st.hi, video.fps or 0.0)

    def _paint_gaps(self, st: vm.VideoLaneState, cells, a, b) -> None:
        from .performer_model import BIN_RGBA, STRIP_NONE_RGBA

        imgui = self.imgui
        dl = imgui.get_window_draw_list()
        x0, w = a.x, b.x - a.x
        cell = vm.cell_width(w, st.lo, st.hi)
        top, bottom = a.y + 1.0, a.y + 1.0 + vm.GAP_STRIP_PX
        cols = {k: imgui.get_color_u32(imgui.ImVec4(*rgba)) for k, rgba in BIN_RGBA.items()}
        none = imgui.get_color_u32(imgui.ImVec4(*STRIP_NONE_RGBA))
        run_start, run_col = 0, None
        for i, c in enumerate(list(cells) + [False]):  # runs of one colour as one rectangle each
            col = None if c is False else (none if c is None else cols[c[0]])
            if col != run_col or c is False:
                if run_col is not None and i > run_start:
                    dl.add_rect_filled(imgui.ImVec2(x0 + run_start * cell, top), imgui.ImVec2(x0 + i * cell, bottom),
                                       run_col)
                run_start, run_col = i, col

    def _paint(self, st: vm.VideoLaneState, frame: int, a, b) -> None:
        imgui = self.imgui
        dl = imgui.get_window_draw_list()
        col = lambda rgba: imgui.get_color_u32(imgui.ImVec4(*rgba))  # noqa: E731
        x0, w = a.x, b.x - a.x
        dl.add_rect_filled(a, b, col(vm.TRACK_BG), 3.0)
        dl.add_rect(a, b, col(vm.TRACK_BORDER), 3.0)
        minor, major = col(vm.TICK), col(vm.TICK_MAJOR)
        for f, is_major in vm.ticks(st.lo, st.hi, w):
            x = vm.x_of_frame(f, x0, w, st.lo, st.hi)
            top = a.y + (b.y - a.y) * (0.35 if is_major else 0.62)
            dl.add_line(imgui.ImVec2(x, top), imgui.ImVec2(x, b.y - 1.0), major if is_major else minor, 1.0)
        side = vm.off_range(frame, st.lo, st.hi)
        if side == 0:
            x = vm.x_of_frame(frame, x0, w, st.lo, st.hi)
            dl.add_line(imgui.ImVec2(x, a.y + 1.0), imgui.ImVec2(x, b.y - 1.0), col(vm.PLAYHEAD), 2.0)
            return
        # außerhalb von Von–Bis: kein Abspielkopf, ein Dreieck am Rand und die Bildnummer daneben (nichts springt)
        accent = col(vm.OFF_RANGE)
        cy, r = (a.y + b.y) / 2.0, (b.y - a.y) * 0.32
        text = str(frame)
        tw = imgui.calc_text_size(text).x
        ty = cy - imgui.get_text_line_height() / 2.0
        if side < 0:
            tip = a.x + 3.0
            dl.add_triangle_filled(imgui.ImVec2(tip, cy), imgui.ImVec2(tip + r * 1.4, cy - r),
                                   imgui.ImVec2(tip + r * 1.4, cy + r), accent)
            dl.add_text(imgui.ImVec2(tip + r * 1.4 + 3.0, ty), accent, text)
        else:
            tip = b.x - 3.0
            dl.add_triangle_filled(imgui.ImVec2(tip, cy), imgui.ImVec2(tip - r * 1.4, cy + r),
                                   imgui.ImVec2(tip - r * 1.4, cy - r), accent)
            dl.add_text(imgui.ImVec2(tip - r * 1.4 - 3.0 - tw, ty), accent, text)
