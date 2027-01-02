"""Die Kurve einer Spur über der Spurenliste (AD-046 §18, AD-053 §23.4): ansehen, Bildbereich wählen, löschen oder
überbrücken, glätten. Rechnet nichts selbst (`timeline_model`, `Application.edit_curves`); hält nur Ansichtszustand:
welche Spur, welcher Ausschnitt, welcher Bereich.
"""

from __future__ import annotations

from . import timeline_model as tm

_BLUE, _GREY, _RANGE = (0.45, 0.72, 1.0, 1.0), (0.75, 0.75, 0.75, 0.45), (0.45, 0.65, 0.9, 0.22)
_MARK = (1.0, 0.6, 0.25, 0.9)


class CurvePanel:
    def __init__(self, imgui, app, layer) -> None:
        self.imgui, self.app, self.layer = imgui, app, layer
        self.key: tuple | None = None  # (Ebene, Kanal) der gezeigten Spur
        self.view: tuple[int, int] | None = None  # None = alles
        self.range: tuple[int, int] | None = None
        self.whole_layer = False
        self._press: tuple | None = None  # (x, Bild) beim Drücken
        self._cache: tuple | None = None

    def shows(self, group, line) -> bool:
        return self.key == (group.layer_id, line.stored.track.channel)

    def toggle(self, group, line) -> None:
        key = (group.layer_id, line.stored.track.channel)
        self.key = None if self.key == key else key

    def find(self, groups):
        """`(Gruppe, Spur)` der gezeigten Kurve, None ohne (auch: sie ist inzwischen gelöscht)."""
        if self.key is None:
            return None
        return next(((g, line) for g in groups for line in g.lines if self.shows(g, line)), None)

    def draw(self, st: tm.TimelineState, groups, lo: int, hi: int) -> None:
        found = self.find(groups)
        if found is None:
            return
        group, line = found
        if line.span is not None:
            lo, hi = min(lo, line.span[0]), max(hi, line.span[1])
        self._buttons(st, group, line, lo, hi)
        self._graph(st, line, lo, hi)
        self.imgui.separator()

    # -- Knopfzeile ----------------------------------------------------------------------------------------------------

    def _button(self, kind: str, label: str, tip: str, off: str | None) -> bool:
        imgui = self.imgui
        imgui.begin_disabled(off is not None)
        pressed = imgui.small_button(f"{label}##{kind}")
        imgui.end_disabled()
        self.layer._remember(kind, 0)
        if imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
            imgui.set_tooltip(off or tip)
        imgui.same_line()
        return pressed

    def _buttons(self, st, group, line, lo: int, hi: int) -> None:
        imgui, app = self.imgui, self.app
        captured = line.span is not None
        imgui.text(line.label)
        imgui.same_line()
        _changed, self.whole_layer = imgui.checkbox("alle Spuren der Ebene", self.whole_layer)
        self.layer._remember("tl_curve_all", 0)
        if imgui.is_item_hovered():
            imgui.set_tooltip(f'Löschen, Glätten und Verwerfen gelten für alle {len(group.lines)} Spuren in "{group.name}"')
        imgui.same_line()
        a, b = self.range or (st.frame, st.frame)
        for name, label, value in (("from", "Bild", a), ("to", "bis", b)):
            imgui.text(label)
            imgui.same_line()
            imgui.set_next_item_width(52.0)
            changed, typed = imgui.input_int(f"##tl_curve_{name}", value, 0, 0)
            self.layer._remember(f"tl_curve_{name}", 0)
            if changed:
                self.range = (typed, b) if name == "from" else (a, typed)
            imgui.same_line()
        rows = [x.stored for x in group.lines] if self.whole_layer else [line.stored]
        none = None if self.range is not None else "erst einen Bildbereich wählen: in der Kurve ziehen"
        action = None
        if captured:
            if self._button("tl_curve_clear", "Bereich überbrücken",
                            "Die Werte im Bereich löschen und gerade verbinden, was davor und danach kommt", st.busy or none):
                action = "clear"
        elif self._button("tl_curve_clear", "Keys im Bereich löschen", "Alle Keys im Bereich löschen", st.busy or none):
            action = "clear"
        if self._button("tl_curve_smooth", "Glätten",
                        "Den Bereich glätten; nochmal drücken glättet stärker. Kurze Blinzler werden dabei flacher",
                        st.busy or none):
            action = "smooth"
        marks = app.curve_corrections(line.stored) if captured else ()
        if captured and self._button("tl_curve_discard", f"Bearbeitungen verwerfen ({len(marks)})",
                                     "Zurück zur Kurve, wie sie aufgenommen wurde",
                                     st.busy or (None if marks or self.whole_layer else "keine Bearbeitung")):
            action = "discard"
        if self._button("tl_curve_zoom", "Auf Bereich", "Nur den gewählten Bereich zeigen", none):
            first, last = sorted(self.range)
            air = max((last - first) // 4, tm.CURVE_LEAST // 2)
            self.view = (max(first - air, lo), min(last + air, hi))
        if self._button("tl_curve_fit", "Alles", "Die ganze Kurve zeigen und als Bereich wählen", None):
            self.view, self.range = None, (lo, hi)
        if self._button("tl_curve_close", "Schließen", "Kurve schließen", None):
            self.key = None
        imgui.new_line()
        if action is not None:
            app.edit_curves(rows, action, *(self.range or (0, 0)))
            self.layer.last_note = app.status_message

    # -- Kurvenfeld ----------------------------------------------------------------------------------------------------

    def _curves(self, line, view, width: float) -> tuple:
        """`(Gruppen von Bildern, Werte, aufgenommene Werte oder None, unten, oben)`; gemerkt, bis sich etwas ändert."""
        animation = self.app.scene.animation
        key = (self.key, view, int(width))
        old = self._cache
        if old is not None and old[0] is animation and old[1] == key:
            return old[2]
        groups = tm.curve_frames(view, width)
        frames = [f for g in groups for f in g]
        values = self.app.curve_values(line.stored, frames)
        edited = line.span is not None and bool(self.app.curve_corrections(line.stored))
        recorded = self.app.curve_values(line.stored, frames, recorded=True) if edited else None
        out = (groups, values, recorded, *tm.value_range(values + (recorded or [])))
        self._cache = (animation, key, out)
        return out

    def _graph(self, st, line, lo: int, hi: int) -> None:
        imgui = self.imgui
        width = max(120.0, imgui.get_content_region_avail().x)
        height = tm.CURVE_HEIGHT - 44.0
        imgui.invisible_button("##tl_curve", imgui.ImVec2(width, height))
        self.layer._remember("tl_curve", 0)
        hovered, active = imgui.is_item_hovered(), imgui.is_item_active()
        p, q = imgui.get_item_rect_min(), imgui.get_item_rect_max()
        io = imgui.get_io()
        view = self.view or (lo, max(hi, lo + 1))
        inset = tm.MARK_REACH
        inner = width - 2.0 * inset

        def frame_at(x: float) -> float:
            return view[0] + (x - p.x - inset) / inner * (view[1] - view[0])

        if hovered and io.mouse_wheel:
            shown = tm.zoomed(view, frame_at(io.mouse_pos.x), io.mouse_wheel, lo, hi)
            self.view = view = None if shown == (lo, hi) else shown
            view = view or (lo, max(hi, lo + 1))
        here = min(max(int(round(frame_at(io.mouse_pos.x))), view[0]), view[1])
        if imgui.is_item_activated():
            self._press = (io.mouse_pos.x, here)
        if self._press is not None:
            x0, first = self._press
            dragged = abs(io.mouse_pos.x - x0) >= tm.CURVE_DRAG
            if active and dragged:
                self.range = (min(first, here), max(first, here))
            elif not active:
                if not dragged:
                    self.app.set_animation_frame(first)
                self._press = None

        groups, values, recorded, low, high = self._curves(line, view, inner)

        def x_of(frame: float) -> float:
            return p.x + inset + inner * (frame - view[0]) / (view[1] - view[0])

        def y_of(value: float) -> float:
            return q.y - (q.y - p.y) * (value - low) / (high - low)

        def color(rgba) -> int:
            return imgui.get_color_u32(imgui.ImVec4(*rgba))

        dl = imgui.get_window_draw_list()
        dl.add_rect_filled(p, q, color((1.0, 1.0, 1.0, 0.05)))
        dl.push_clip_rect(p, q, True)
        if self.range is not None:
            a, b = sorted(self.range)
            dl.add_rect_filled(imgui.ImVec2(x_of(a) - 1.0, p.y), imgui.ImVec2(x_of(b) + 1.0, q.y), color(_RANGE))
        dl.add_line(imgui.ImVec2(p.x, y_of(0.0)), imgui.ImVec2(q.x, y_of(0.0)), color((1.0, 1.0, 1.0, 0.18)), 1.0)
        for a, b, _op in self.app.curve_corrections(line.stored) if line.span is not None else ():
            dl.add_rect_filled(imgui.ImVec2(x_of(a), q.y - 3.0), imgui.ImVec2(max(x_of(b), x_of(a) + 2.0), q.y),
                               color(_MARK))
        for shown, rgba, thick in ((recorded, _GREY, 1.0), (values, _BLUE, 1.6)):
            if shown is None:
                continue
            last, i = None, 0
            for g in groups:
                own = [(f, v) for f, v in zip(g, shown[i:i + len(g)]) if v is not None]
                i += len(g)
                if not own:
                    last = None
                    continue
                if len(own) > 2:  # the column's extremes, in their order
                    own = sorted({min(own, key=lambda fv: fv[1]), max(own, key=lambda fv: fv[1])})
                for f, v in own:
                    point = imgui.ImVec2(x_of(f), y_of(v))
                    if last is not None:
                        dl.add_line(last, point, color(rgba), thick)
                    last = point
        keyed = color(tm.DIAMONDS[tm.KEYED].color)
        for f in line.frames:
            if view[0] <= f <= view[1]:
                x, y = x_of(f), y_of(self.app.curve_values(line.stored, [f])[0])
                dl.add_quad_filled(imgui.ImVec2(x, y - 5), imgui.ImVec2(x + 5, y), imgui.ImVec2(x, y + 5),
                                   imgui.ImVec2(x - 5, y), keyed)
        dl.add_line(imgui.ImVec2(x_of(st.frame), p.y), imgui.ImVec2(x_of(st.frame), q.y), color((1, 1, 1, 0.6)), 1.0)
        dl.pop_clip_rect()
        dl.add_text(imgui.ImVec2(p.x + 4.0, p.y + 2.0), color((1, 1, 1, 0.5)), f"{high:.0f}")
        dl.add_text(imgui.ImVec2(p.x + 4.0, q.y - 18.0), color((1, 1, 1, 0.5)), f"{low:.0f}")
        if hovered and not active:
            value = self.app.curve_values(line.stored, [here])[0]
            imgui.set_tooltip(f"Bild {here}: " + ("kein Wert" if value is None else f"{value:.1f}") + f"\n{tm.CURVE_HINT}")
