"""Der Abschnitt „Stauchung und Dehnung“ (Bereiche Modelling, Skinning, Animation) und das Fenster „Verlauf“ über der
Zeitleiste (docs/research/ANATOMICAL_FACE_ANIMATION_2026-12-30.md §17). Zeichnet `strain_model` und ruft
`Application.strain`; hält keinen Dokumentzustand. Keine Taste.

[x] Farben zeigen | Farbskala | Volle Farbe ab [Regler] | Vergleich: Ruheform  [Diese Form] | Zahlen der Fläche | Zeiger
[x] Gesichtslinien | was fehlt | Linie, Darsteller, Gollum (Klick wählt) | [Verlauf messen] [Alte Kurve weg]
"""

from __future__ import annotations

from mirai import strain

from . import strain_model as sm


class StrainPanel:
    def __init__(self, imgui, app, layer) -> None:
        self.imgui, self.app, self.layer = imgui, app, layer
        self._curves: tuple = (None, None, None, None)  # (key, value span, the curves as points, the earlier's dashes)

    def _tip(self, text: str) -> None:
        if self.imgui.is_item_hovered(self.imgui.HoveredFlags_.allow_when_disabled):
            self.imgui.set_tooltip(text)

    def _note(self) -> None:
        self.layer.last_note = self.app.status_message

    def _color(self, rgba) -> int:
        return self.imgui.get_color_u32(self.imgui.ImVec4(*rgba))

    # -- the section ---------------------------------------------------------------------------------------------------
    def draw(self) -> None:
        imgui, s = self.imgui, self.app.strain
        changed, on = imgui.checkbox(sm.ON_LABEL, s.on)
        self.layer._remember("strain_on", 0)
        self._tip(sm.ON_HINT)
        if changed:
            s.set_on(on)
            self._note()
        if s.on:
            self._colors(s)
        changed, lines = imgui.checkbox(sm.LINES_LABEL, s.lines_on)
        self.layer._remember("strain_lines", 0)
        self._tip(sm.LINES_HINT)
        if changed:
            s.set_lines(lines)
            self._note()
        if s.lines_on:
            self._lines(s)

    def _colors(self, s) -> None:
        imgui, layer = self.imgui, self.layer
        self._legend(s.range)
        imgui.text(sm.RANGE_LABEL)
        imgui.same_line()
        imgui.set_next_item_width(-1.0)
        changed, value = imgui.slider_float("##strain_range", 100.0 * s.range, 100.0 * strain.MIN_RANGE,
                                            100.0 * strain.MAX_RANGE, "%.0f %%", imgui.SliderFlags_.always_clamp)
        layer._remember("strain_range", 0)
        self._tip(sm.RANGE_HINT)
        if changed:
            s.set_range(value / 100.0)
        imgui.text(f"Vergleich: {'gemerkte Form' if s.captured else 'Ruheform'}")
        imgui.same_line()
        if imgui.small_button(sm.CAPTURE_LABEL):
            s.capture_reference()
            self._note()
        layer._remember("strain_capture", 0)
        self._tip(sm.CAPTURE_HINT)
        if s.captured:
            imgui.same_line()
            if imgui.small_button(sm.REST_LABEL):
                s.rest_reference()
                self._note()
            layer._remember("strain_rest", 0)
            self._tip(sm.REST_HINT)
        for line in sm.area_lines(s.heat.summary(), s.range):
            imgui.text_wrapped(line)
        imgui.text_wrapped(sm.pointer_line(self.app.strain_under_pointer()))
        imgui.text_disabled(sm.cost_line(s.heat.last_ms))
        imgui.separator()

    def _legend(self, range_: float) -> None:
        imgui = self.imgui
        width, height = imgui.get_content_region_avail().x, 10.0
        a = imgui.get_cursor_screen_pos()
        dl = imgui.get_window_draw_list()
        cells = sm.legend(range_)
        for i, rgb in enumerate(cells):
            dl.add_rect_filled(imgui.ImVec2(a.x + width * i / len(cells), a.y),
                               imgui.ImVec2(a.x + width * (i + 1) / len(cells), a.y + height), self._color((*rgb, 1.0)))
        imgui.dummy(imgui.ImVec2(width, height))
        self.layer._remember("strain_legend", 0)
        left, middle, right = f"-{sm.range_text(range_)} gestaucht", "0", f"gedehnt +{sm.range_text(range_)}"
        x = imgui.get_cursor_pos_x()
        imgui.text_disabled(left)
        imgui.same_line(x + 0.5 * (width - imgui.calc_text_size(middle).x))
        imgui.text_disabled(middle)
        imgui.same_line(x + width - imgui.calc_text_size(right).x)
        imgui.text_disabled(right)

    def _lines(self, s) -> None:
        imgui, layer = self.imgui, self.layer
        for hint in (s.line_hint(), s.performer_hint()):
            if hint:
                imgui.text_wrapped(hint)
        flags = imgui.TableFlags_.sizing_fixed_fit | imgui.TableFlags_.row_bg
        if imgui.begin_table("##strain_rows", 3, flags):
            imgui.table_setup_column("Linie", imgui.TableColumnFlags_.width_stretch)
            imgui.table_setup_column(sm.PERFORMER, imgui.TableColumnFlags_.width_fixed)
            imgui.table_setup_column(sm.CHARACTER, imgui.TableColumnFlags_.width_fixed)
            imgui.table_headers_row()
            for row in s.rows():
                imgui.table_next_row()
                imgui.table_next_column()
                pressed, _ = imgui.selectable(f"{row.label}##{row.key}", row.key == s.selected,
                                              imgui.SelectableFlags_.span_all_columns)
                layer._remember("strain_row", row.key)
                self._tip(sm.ROW_HINT if row.problem is None else f"{row.label}: {row.problem}")
                if pressed:
                    s.select(row.key)
                imgui.table_next_column()
                self._value(row.performer, s.range)
                imgui.table_next_column()
                if row.problem is not None:
                    imgui.text_disabled(sm.NOT_COMPARABLE)
                else:
                    self._value(row.character, s.range)
            imgui.end_table()
        if s.course_busy:
            imgui.progress_bar(s.course_progress, imgui.ImVec2(150.0, 0.0), f"{round(100 * s.course_progress)} %")
            imgui.same_line()
            if imgui.button(f"{sm.CANCEL_LABEL}##strain_course"):
                s.cancel_course()
            layer._remember("strain_course", 0)
            return
        imgui.begin_disabled(s.sampler is None)
        if imgui.button(sm.COURSE_LABEL):
            s.measure_course()
            self._note()
        imgui.end_disabled()
        layer._remember("strain_course", 0)
        self._tip(sm.COURSE_HINT)
        if s.before is not None:
            imgui.same_line()
            if imgui.button(sm.FORGET_LABEL):
                s.forget_before()
            layer._remember("strain_forget", 0)

    def _value(self, value, range_: float) -> None:
        """A small square in the scale's colour and the number in the text colour."""
        imgui = self.imgui
        size = imgui.get_text_line_height()
        a = imgui.get_cursor_screen_pos()
        if value is not None:
            imgui.get_window_draw_list().add_rect_filled(
                imgui.ImVec2(a.x, a.y + 0.25 * size), imgui.ImVec2(a.x + 0.55 * size, a.y + 0.8 * size),
                self._color((*strain.color(value, range_), 1.0)))
        imgui.dummy(imgui.ImVec2(0.55 * size, size))
        imgui.same_line(0.0, 5.0)
        imgui.text(sm.percent(value))

    # -- the graph -----------------------------------------------------------------------------------------------------
    def draw_graph(self) -> None:
        """One line's course on the timeline's own axis (under it lies the scrub slider with the same frames)."""
        imgui, app, layer = self.imgui, self.app, self.layer
        g = sm.graph_state(app)
        origin, size = imgui.get_window_pos(), imgui.get_window_size()
        scrub = layer.item_rects.get(("tl_scrub", 0))
        left, right = origin.x + 330.0, origin.x + size.x - 16.0
        if scrub is not None and scrub[2] > 80.0 and scrub[0] > origin.x + 200.0:
            inset = imgui.get_style().grab_min_size * 0.5 + 2.0
            left, right = scrub[0] + inset, scrub[0] + scrub[2] - inset
        top, bottom = origin.y + 10.0, origin.y + size.y - 10.0
        box = (left, top, max(20.0, right - left), bottom - top)
        lo, hi, curves, earlier_curve = self._points(g, box)
        y_of = lambda v: top + box[3] * (1.0 - (v - lo) / (hi - lo))  # noqa: E731

        mouse = imgui.get_io().mouse_pos
        over = imgui.is_window_hovered() and left <= mouse.x <= right and top - 6.0 <= mouse.y <= bottom + 6.0
        frame = sm.frame_at(mouse.x, g.start, g.end, left, box[2]) if over else g.frame
        human = sm.value_at(*g.performer, frame)
        gollum = sm.value_at(*g.character, frame, g.gap)
        if gollum is None and not over and not g.problem:
            gollum = app.strain.rows()[app.strain.index_of(g.key)].character  # what the window shows now
        earlier = sm.value_at(*g.before, frame, g.gap)

        imgui.text(g.label)
        layer._remember("strain_graph", 0)
        imgui.text_disabled(f"Länge gegen Ruheform, Bild {frame}")
        self._key(sm.PERFORMER_RGBA, f"{sm.PERFORMER} {sm.percent(human)}")
        self._key(sm.CHARACTER_RGBA, f"{sm.CHARACTER} " + (sm.NOT_COMPARABLE if g.problem else sm.percent(gollum))
                  + ("" if earlier is None else f"  (vorher {sm.percent(earlier)})"))

        dl = imgui.get_window_draw_list()
        axis = imgui.get_color_u32(imgui.Col_.text_disabled)
        for value in sorted({lo, 0.0, hi}):
            y = y_of(value)
            dl.add_line(imgui.ImVec2(left, y), imgui.ImVec2(left + box[2], y),
                        self._color(sm.ZERO_RGBA if value == 0.0 else sm.GRID_RGBA), 1.0)
            text = sm.percent(value)
            width = imgui.calc_text_size(text)
            dl.add_text(imgui.ImVec2(left - width.x - 6.0, y - 0.5 * width.y), axis, text)
        for p, q in earlier_curve:
            dl.add_line(p, q, self._color((*sm.CHARACTER_RGBA[:3], 0.75)), 1.5)
        for runs, rgba in zip(curves, (sm.PERFORMER_RGBA, sm.CHARACTER_RGBA)):
            for run in runs:
                if len(run) == 1:
                    dl.add_circle_filled(run[0], 2.0, self._color(rgba))
                else:
                    dl.add_polyline(run, self._color(rgba), flags=0, thickness=2.0)
        for f, rgba in ((g.frame, sm.NOW_RGBA), *(((frame, sm.ZERO_RGBA),) if over else ())):
            x = left + box[2] * (0.0 if g.end == g.start else (f - g.start) / (g.end - g.start))
            dl.add_line(imgui.ImVec2(x, top - 4.0), imgui.ImVec2(x, bottom + 4.0), self._color(rgba), 1.0)
        if not len(g.character[0]) and not len(g.before[0]) and app.strain.sampler is not None:
            dl.add_text(imgui.ImVec2(left + 8.0, top + 2.0), axis, sm.GRAPH_EMPTY)
        # a click goes to that frame, like the scrub slider under it
        imgui.set_cursor_screen_pos(imgui.ImVec2(left, top))
        imgui.invisible_button("##strain_graph", imgui.ImVec2(box[2], box[3]))
        layer._remember("strain_graph_area", 0)
        if imgui.is_item_active() and sm.frame_at(mouse.x, g.start, g.end, left, box[2]) != g.frame:
            app.set_animation_frame(sm.frame_at(mouse.x, g.start, g.end, left, box[2]))
        if imgui.is_item_deactivated():
            app.end_animation_scrub(app.animation_frame)

    def _points(self, g: sm.GraphState, box: tuple) -> tuple:
        """(lowest, highest value, the two curves' runs, the earlier curve's dashes) in window pixels, built once per
        change: a long take has thousands of frames and the window draws all the time."""
        arrays = (g.performer[1], g.character[1], g.before[1])
        key = (box, g.start, g.end, g.gap)
        old = self._curves[0]
        if old is None or old[0] != key or any(a is not b for a, b in zip(old[1], arrays)):
            vec = self.imgui.ImVec2
            lo, hi = sm.value_span(arrays)
            runs = [[[vec(*p) for p in run] for run in sm.polylines(*series, g.start, g.end, lo, hi, box, gap)]
                    for series, gap in ((g.performer, 1), (g.character, g.gap))]
            earlier = [(vec(*p), vec(*q)) for run in sm.polylines(*g.before, g.start, g.end, lo, hi, box, g.gap)
                       for p, q in sm.dashes(run)]
            self._curves = ((key, arrays), (lo, hi), runs, earlier)
        return (*self._curves[1], self._curves[2], self._curves[3])

    def _key(self, rgba, text: str) -> None:
        """A legend entry: a short stroke in the series' colour, the words in the text colour."""
        imgui = self.imgui
        a, h = imgui.get_cursor_screen_pos(), imgui.get_text_line_height()
        imgui.get_window_draw_list().add_line(imgui.ImVec2(a.x, a.y + 0.55 * h), imgui.ImVec2(a.x + 16.0, a.y + 0.55 * h),
                                              self._color(rgba), 2.0)
        imgui.dummy(imgui.ImVec2(16.0, h))
        imgui.same_line()
        imgui.text(text)
