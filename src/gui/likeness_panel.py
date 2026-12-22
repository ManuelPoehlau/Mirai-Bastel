"""Das Panel „Kamera“ (AD-042 §8.2, M2 §18.6, M4a §19.7, M5a §20.4; AD-047; Layout `PROVISIONAL`): Likeness-Kameras,
Objektiv, Foto, Vergleich, Video, Prüfen (Umriss), Merkpunkte, Ansicht.

Rechte Spalte (wie „Bone“ und „Auge“), Knopf „Kamera [+]“ in der Leiste. Die Logik (Zeilen, Bereiche, Freigaben) steht
in `likeness_model`; das Panel zeichnet nur und ruft `Application` - es hält keinen Zustand außer dem Auf/Zu von „Mehr“
und Eingabepuffern.
Regler wirken sofort (kein Undo); die Kameras werden mit der Szene gespeichert (Q-LC-3, `view.likeness`).
"""

from __future__ import annotations

from mirai.viewport import lens as lens_math

from . import likeness_model as lm
from .file_browser_model import ALL_FILTER, FACE_MESH_FILTER, IMAGE_FILTER, VIDEO_FILTER

_CURRENT = (1.0, 0.8, 0.43, 1.0)  # wie das Edit-Objekt im Outliner
_PLAIN = (0.88, 0.9, 0.94, 1.0)
_MODEL = (0.0, 0.9, 1.0, 1.0)  # AD-042 §21.7: cyan = the model
_TRACKED = (1.0, 0.24, 0.86, 1.0)  # magenta = nachgeführt


class LikenessPanel:
    def __init__(self, imgui, app, layer) -> None:
        self.imgui, self.app, self.layer = imgui, app, layer
        self.more = False  # „Mehr“ auf/zu: reiner Panel-Zustand
        self.new_name = ""  # das Eingabefeld „Name hinzufügen“ (reiner Panel-Zustand)
        self.range_buf: dict = {}  # AD-047 §15: Eingabepuffer „Von“ / „Bis“, nur während der Eingabe

    def draw(self) -> None:
        imgui, app = self.imgui, self.app
        st = lm.state(app)
        self._cameras(st)
        if not st.has_camera:
            imgui.text_disabled(lm.HINT_SESSION)
            self._face_mesh(lm.face_mesh_state(app))  # AD-050: Frei / Frontal need no camera
            return
        self._lens(st)
        self._photo(st)
        self._video(lm.video_state(app))
        self._face_mesh(lm.face_mesh_state(app))
        self._check(st)
        self._marks(lm.marks_state(app))
        self._view(st)
        self.draw_more()
        imgui.text_disabled(lm.HINT_FOCAL)
        imgui.text_disabled(lm.HINT_SESSION)

    def draw_more(self) -> None:
        # eigene ID: im Stapel-Layout steht auch Look-Devs „Mehr“ im Fenster
        _, self.more = self.imgui.checkbox(f"{lm.MORE}##likeness_more", self.more)
        self.layer._remember("likeness_more", 0)

    def _cameras(self, st: lm.PanelState) -> None:
        imgui, app, layer = self.imgui, self.app, self.layer
        imgui.separator_text("Kameras")
        for row in st.rows:
            imgui.push_id(f"cam{row.index}")
            color = imgui.ImVec4(*(_CURRENT if row.active else _PLAIN))
            if imgui.small_button(row.look_label):
                lm.toggle_row(app, row.index)
            layer._remember("likeness_look", row.index)
            imgui.same_line()
            if imgui.small_button(lm.DELETE):
                app.delete_likeness_camera(row.index)
                imgui.pop_id()
                break
            imgui.same_line()
            label = f"{row.name}  ◉" if row.viewing else row.name
            outcome = layer._name_cell(("c", row.index), label, row.name, row.active, color)
            if outcome == "click":
                app.set_active_likeness_camera(row.index)
            elif isinstance(outcome, tuple):
                app.rename_likeness_camera(row.index, outcome[1])
            imgui.pop_id()
        if imgui.button(lm.NEW):
            app.new_likeness_camera()
        layer._remember("likeness_new", 0)

    def _lens(self, st: lm.PanelState) -> None:
        imgui, app = self.imgui, self.app
        lens, index = st.lens, app.likeness.active
        imgui.separator_text("Objektiv")
        lo, hi = lm.FOCAL_RANGE
        changed, value = imgui.slider_float("Brennweite (mm)", lens.focal_mm, lo, hi, "%.1f",
                                            imgui.SliderFlags_.logarithmic)
        if changed:
            app.set_likeness_lens(index, focal_mm=value)
        for i, mm in enumerate(lm.FOCAL_BUTTONS):
            if i:
                imgui.same_line()
            if imgui.small_button(str(mm)):
                app.set_likeness_lens(index, focal_mm=float(mm))
            self.layer._remember("likeness_focal", mm)
        # AD-042 §18.5: Halten + Maus = Wert - ziehen ändert Brennweite und Abstand zusammen (keine Taste bis „Taste passt“)
        changed, value = imgui.drag_float(lm.DOLLY, lens.focal_mm, 0.25, lo, hi, "%.1f")
        if changed:
            app.dolly_zoom_likeness(index, value)
        self.layer._remember("likeness_dolly", 0)
        if imgui.is_item_hovered():
            imgui.set_tooltip(lm.DOLLY_HINT)
        if imgui.begin_combo("Sensor", lens.sensor_label):
            for key in lens_math.SENSOR_KEYS:
                if imgui.selectable(lm.SENSOR_LABELS[key], key == lens.sensor)[0]:
                    app.set_likeness_lens(index, sensor=key)
            imgui.end_combo()
        if self.more:
            if imgui.begin_combo("Einpassen", lm.FIT_LABELS[lens.fit]):
                for fit in lens_math.FITS:
                    if imgui.selectable(lm.FIT_LABELS[fit], fit == lens.fit)[0]:
                        app.set_likeness_lens(index, fit=fit)
                imgui.end_combo()
            changed, w = imgui.input_float("Breite (mm)", lens.sensor_w_mm, 0.0, 0.0, "%.2f",
                                           imgui.InputTextFlags_.enter_returns_true)
            if changed:
                app.set_likeness_lens(index, sensor_w_mm=w)
            changed, h = imgui.input_float("Höhe (mm)", lens.sensor_h_mm, 0.0, 0.0, "%.2f",
                                           imgui.InputTextFlags_.enter_returns_true)
            if changed:
                app.set_likeness_lens(index, sensor_h_mm=h)
            changed, near = imgui.input_float("Clip nah", lens.clip_near, 0.0, 0.0, "%.3f",
                                              imgui.InputTextFlags_.enter_returns_true)
            if changed:
                app.set_likeness_clip(index, near=near)
            changed, far = imgui.input_float("Clip fern", lens.clip_far, 0.0, 0.0, "%.1f",
                                             imgui.InputTextFlags_.enter_returns_true)
            if changed:
                app.set_likeness_clip(index, far=far)
            changed, rand = imgui.slider_float("Rand", st.overscan, *lm.OVERSCAN_RANGE, "%.2f")
            if changed:
                app.set_likeness_view(overscan=rand)

    def _photo(self, st: lm.PanelState) -> None:
        imgui, app = self.imgui, self.app
        photo, index = st.photo, app.likeness.active
        imgui.separator_text("Foto")
        imgui.begin_disabled(photo.pending)
        if imgui.button(lm.LOAD):
            self.browse(index)
        imgui.end_disabled()
        imgui.same_line()
        changed, on = imgui.checkbox(lm.SHOW, st.photo_shown)
        if changed:
            app.set_likeness_view(photo_shown=on)
        changed, value = imgui.slider_float("Deckkraft", st.photo_opacity, 0.0, 1.0, "%.2f")
        if changed:
            app.set_likeness_view(photo_opacity=value)
        imgui.text_disabled(photo.line)
        if photo.exif_line:
            imgui.text_disabled(photo.exif_line)
            imgui.same_line()
            imgui.begin_disabled(not photo.exif_adoptable)
            if imgui.small_button(lm.ADOPT):
                app.adopt_likeness_exif(index)
            imgui.end_disabled()
            self.layer._remember("likeness_exif", 0)
        self._compare(st)
        if self.more and photo.loaded:
            if imgui.small_button(lm.TURN):
                app.turn_likeness_photo(index)
            imgui.same_line()
            if imgui.small_button(lm.REMOVE):
                app.remove_likeness_photo(index)
            self._fit(photo.fit, index)

    def _compare(self, st: lm.PanelState) -> None:
        """AD-042 §18.2: hinter / vor dem Modell / Wischen, die Wischlinie und „Nur Foto (halten)“."""
        imgui, app = self.imgui, self.app
        imgui.text(lm.COMPARE_TITLE)
        for mode, label in lm.COMPARE_LABELS.items():
            imgui.same_line()
            if imgui.radio_button(label, st.compare == mode):
                app.set_likeness_view(compare=mode)
            self.layer._remember("likeness_compare", mode)
        if st.compare == "wipe":
            changed, value = imgui.slider_float(lm.WIPE, st.wipe, 0.0, 1.0, "%.2f")
            if changed:
                app.set_likeness_view(wipe=value)
        imgui.begin_disabled(not (st.viewing and (st.photo.loaded or st.video)))
        imgui.button(lm.FLIP)
        held = imgui.is_item_active()
        imgui.end_disabled()
        self.layer._remember("likeness_flip", 0)
        if imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
            imgui.set_tooltip(lm.FLIP_HINT)
        if held != st.flip_held:
            app.set_likeness_flip(held)

    def _video(self, vs: lm.VideoRow) -> None:
        """AD-047: „Video laden …“, Entfernen, die Zeile; (§15) der Bereich der Videospur. < Play > und die Spur stehen in
        der Videoleiste über der Zeitleiste (`video_lane_panel`)."""
        imgui, app, layer = self.imgui, self.app, self.layer
        imgui.separator_text(lm.VIDEO_TITLE)
        imgui.begin_disabled(not vs.available or vs.pending)
        if imgui.button(lm.VIDEO_LOAD):
            self.browse_video(app.likeness.active)
        imgui.end_disabled()
        layer._remember("likeness_video_load", 0)
        if imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
            imgui.set_tooltip(vs.refusal or lm.VIDEO_LOAD_HINT)
        if vs.here:
            imgui.same_line()
            if imgui.small_button(lm.VIDEO_REMOVE):
                app.remove_likeness_video()
            layer._remember("likeness_video_remove", 0)
            if imgui.is_item_hovered():
                imgui.set_tooltip(lm.VIDEO_REMOVE_HINT)
        if vs.line:
            imgui.text_disabled(vs.line)
        if not vs.loaded:
            return
        if imgui.is_item_hovered():
            imgui.set_tooltip(lm.VIDEO_LANE_HINT)
        if not vs.stepped:
            return
        current = lm.VIDEO_CURRENT_HINT.format(frame=vs.frame)
        for name, label, value, tip, button, end in (
            ("from", lm.VIDEO_FROM, vs.lo, lm.VIDEO_FROM_HINT, lm.VIDEO_FROM_CURRENT, "start"),
            ("to", lm.VIDEO_TO, vs.hi, lm.VIDEO_TO_HINT, lm.VIDEO_TO_CURRENT, "end"),
        ):
            imgui.align_text_to_frame_padding()
            imgui.text(label)
            imgui.same_line(32.0)
            imgui.set_next_item_width(60.0)
            changed, typed = imgui.input_int(f"##video_{name}", self.range_buf.get(name, value), 0, 0)
            layer._remember(f"likeness_video_{name}", 0)
            if imgui.is_item_hovered():
                imgui.set_tooltip(tip)
            if changed:
                self.range_buf[name] = typed
            if imgui.is_item_deactivated_after_edit():
                final = self.range_buf.pop(name, typed)
                if final != value:
                    app.set_likeness_video_range(**({"lo": final} if name == "from" else {"hi": final}))
                    layer.last_note = app.status_message
            elif not imgui.is_item_active():
                self.range_buf.pop(name, None)
            imgui.same_line()
            if imgui.button(f"{button}##video_{name}_now"):
                app.likeness_video_range_to_current(end)
                layer.last_note = app.status_message
            layer._remember(f"likeness_video_{name}_now", 0)
            if imgui.is_item_hovered():
                imgui.set_tooltip(current)
        imgui.begin_disabled(not vs.ranged)
        if imgui.button(lm.VIDEO_ALL):
            app.clear_likeness_video_range()
            layer.last_note = app.status_message
        imgui.end_disabled()
        layer._remember("likeness_video_all", 0)
        if imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
            imgui.set_tooltip(lm.VIDEO_ALL_HINT)

    def _face_mesh(self, fs: lm.FaceMeshRow) -> None:
        """AD-050: „Face Mesh laden ...“, Entfernen, die Zeilen, Zeigen, die Darstellung, „Bild einfrieren“."""
        imgui, app, layer = self.imgui, self.app, self.layer
        imgui.separator_text(lm.FACE_TITLE)
        if imgui.button(lm.FACE_LOAD):
            self.browse_face_mesh()
        layer._remember("face_mesh_load", 0)
        if imgui.is_item_hovered():
            imgui.set_tooltip(lm.FACE_LOAD_HINT)
        if not fs.loaded:
            return
        imgui.same_line()
        if imgui.small_button(lm.FACE_REMOVE):
            app.remove_face_mesh()
        layer._remember("face_mesh_remove", 0)
        if imgui.is_item_hovered():
            imgui.set_tooltip(lm.FACE_REMOVE_HINT)
        imgui.text_disabled(fs.line)
        imgui.text_disabled(fs.frame_line)
        changed, shown = imgui.checkbox(lm.FACE_SHOW, fs.shown)
        layer._remember("face_mesh_show", 0)
        if changed:
            app.set_face_mesh_shown(shown)
        for key, label, enabled, tip in fs.modes:
            imgui.same_line()
            imgui.begin_disabled(not enabled)
            if imgui.radio_button(f"{label}##face_mesh_{key}", fs.presentation == key):
                app.set_face_mesh_presentation(key)
                layer.last_note = app.status_message
            imgui.end_disabled()
            layer._remember(f"face_mesh_{key}", 0)
            if imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
                imgui.set_tooltip(tip)
        imgui.begin_disabled(bool(fs.freeze_refusal))
        if imgui.button(lm.FACE_FREEZE):
            app.freeze_face_mesh()
            layer.last_note = app.status_message
        imgui.end_disabled()
        layer._remember("face_mesh_freeze", 0)
        if imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
            imgui.set_tooltip(fs.freeze_refusal or lm.FACE_FREEZE_HINT)

    def _check(self, st: lm.PanelState) -> None:
        """AD-042 §19.7: „Prüfen“ - der Umriss des Modells über dem Foto (Art, Farbe, Linie; die Schwelle unter „Mehr“)."""
        imgui, app, layer = self.imgui, self.app, self.layer
        imgui.separator_text(lm.CHECK_TITLE)
        changed, on = imgui.checkbox(lm.OUTLINE, st.outline)
        if changed:
            app.set_likeness_outline(on=on)
        layer._remember("likeness_outline", 0)
        if imgui.is_item_hovered():
            imgui.set_tooltip(lm.OUTLINE_HINT)
        if not st.viewing:
            imgui.same_line()
            imgui.text_disabled(lm.OUTLINE_VIEW_HINT)
        if not st.outline:
            return
        for title, labels, current, field, key in (
                (lm.OUTLINE_STYLE_TITLE, lm.OUTLINE_STYLE_LABELS, st.outline_style, "style", "likeness_outline_style"),
                (lm.OUTLINE_COLOUR_TITLE, lm.OUTLINE_COLOUR_LABELS, st.outline_colour, "colour",
                 "likeness_outline_colour"),
                (lm.OUTLINE_WIDTH_TITLE, lm.OUTLINE_WIDTH_LABELS, st.outline_width, "width", "likeness_outline_width")):
            imgui.text(title)
            for value, label in labels.items():
                imgui.same_line()
                if imgui.radio_button(f"{label}##{field}", current == value):
                    app.set_likeness_outline(**{field: value})
                layer._remember(key, value)
        if self.more and st.outline_style == "inner":
            changed, value = imgui.slider_float(lm.OUTLINE_THRESHOLD, st.outline_threshold,
                                                *lm.OUTLINE_THRESHOLD_RANGE, "%.3f", imgui.SliderFlags_.logarithmic)
            if changed:
                app.set_likeness_outline(threshold=value)
            if imgui.is_item_hovered():
                imgui.set_tooltip(lm.OUTLINE_THRESHOLD_HINT)

    def _marks(self, ms: lm.MarksState) -> None:
        """AD-042 §20.4: „Merkpunkte“ - startet zu; Setzen/Fertig, Zeigen, Namen, die Namensliste (Klick = wählen,
        Doppelklick = umbenennen, Anker, × löscht den Punkt auf diesem Foto); unter „Mehr“ Namen hinzufügen/löschen."""
        imgui, app, layer = self.imgui, self.app, self.layer
        if ms.running:
            imgui.set_next_item_open(True)
        opened = imgui.collapsing_header(lm.MARKS_TITLE)
        layer._remember("likeness_marks", 0)
        if not opened:
            return
        imgui.begin_disabled(not ms.can_start)
        if imgui.button(lm.MARKS_END if ms.running else lm.MARKS_START):
            lm.toggle_marks_tool(app)
        imgui.end_disabled()
        layer._remember("likeness_marks_tool", 0)
        if imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
            imgui.set_tooltip(lm.MARKS_HINT)
        if not ms.can_start:
            imgui.same_line()
            imgui.text_disabled(lm.MARKS_VIEW_HINT)
        imgui.text(lm.MARKS_TARGET_TITLE)  # AD-042 §21.6: the click target
        for value, label in lm.MARKS_TARGET_LABELS.items():
            imgui.same_line()
            if imgui.radio_button(f"{label}##marks_target", ms.target == value):
                app.set_likeness_mark_target(value)
            layer._remember("likeness_mark_target", value)
            if imgui.is_item_hovered():
                imgui.set_tooltip(lm.MARKS_TARGET_HINT)
        changed, on = imgui.checkbox(lm.MARKS_SHOW, ms.shown)
        if changed:
            app.set_likeness_marks_view(shown=on)
        layer._remember("likeness_marks_shown", 0)
        imgui.same_line()
        changed, on = imgui.checkbox(lm.MARKS_LABELS, ms.labels)
        if changed:
            app.set_likeness_marks_view(labels=on)
        layer._remember("likeness_marks_labels", 0)
        imgui.same_line()
        changed, on = imgui.checkbox(lm.MARKS_ARROWS, ms.arrows)  # AD-042 §21.7
        if changed:
            app.set_likeness_arrows(shown=on)
        layer._remember("likeness_arrows", 0)
        if imgui.is_item_hovered():
            imgui.set_tooltip(lm.MARKS_ARROWS_HINT)
        if ms.arrows and ms.model_line:
            imgui.set_next_item_width(120.0)
            changed, value = imgui.slider_int(lm.MARKS_ARROW_SCALE, ms.arrow_scale, 1, 5)
            if changed:
                app.set_likeness_arrows(scale=value)
            layer._remember("likeness_arrow_scale", 0)
            if imgui.is_item_hovered():
                imgui.set_tooltip(lm.MARKS_ARROW_SCALE_HINT)
        if ms.count_line:
            imgui.text_disabled(ms.count_line)
        if ms.model_line:
            imgui.text_disabled(ms.model_line)
        if ms.residual_line:
            imgui.text(ms.residual_line)
        elif ms.model_line and ms.index is not None and not app.camera_view_open:
            imgui.text_disabled(lm.MARKS_RESIDUAL_VIEW)
        for i, row in enumerate(ms.rows):
            imgui.push_id(f"mark{i}")
            if row.placed:  # ASCII: imgui's built-in font has no geometric shapes
                imgui.text("*")
            else:
                imgui.text_disabled("-")
            imgui.same_line()
            marker = lm.MARKS_MODEL_MARKERS[row.model]  # AD-042 §21.9: the model point
            if row.model == "none":
                imgui.text_disabled(marker)
            else:
                imgui.text_colored(imgui.ImVec4(*(_TRACKED if row.model == "tracked" else _MODEL)), marker)
            if imgui.is_item_hovered():
                imgui.set_tooltip(lm.MARKS_MODEL_HINT)
            imgui.same_line()
            changed, on = imgui.checkbox(f"##{lm.MARKS_ANCHOR}", row.anchor)
            if changed:
                app.set_likeness_mark_anchor(row.name, on)
            if imgui.is_item_hovered():
                imgui.set_tooltip(f"{lm.MARKS_ANCHOR}: {lm.MARKS_ANCHOR_HINT}")
            layer._remember("likeness_mark_anchor", row.name)
            imgui.same_line()
            if row.placed and ms.index is not None:
                if imgui.small_button(lm.MARKS_DELETE):
                    app.delete_likeness_mark(ms.index, row.name)
                if imgui.is_item_hovered():
                    imgui.set_tooltip(lm.MARKS_DELETE_HINT)
                layer._remember("likeness_mark_delete", row.name)
                imgui.same_line()
            color = imgui.ImVec4(*(_CURRENT if row.current else _PLAIN))
            outcome = layer._name_cell(("mark", row.name), row.name, row.name, row.current, color)
            layer._remember("likeness_mark", row.name)
            if outcome == "click":
                app.set_likeness_mark_current(row.name)
            elif isinstance(outcome, tuple):
                app.rename_likeness_mark_name(row.name, outcome[1])
            if row.residual is not None:
                imgui.same_line()
                imgui.text_disabled(lm.percent(row.residual))
            imgui.pop_id()
        if not self.more:
            return
        imgui.set_next_item_width(-120.0)
        entered, self.new_name = imgui.input_text("##newmark", self.new_name,
                                                  imgui.InputTextFlags_.enter_returns_true)
        imgui.same_line()
        if (imgui.small_button(lm.MARKS_ADD) or entered) and app.add_likeness_mark_name(self.new_name):
            self.new_name = ""
        imgui.begin_disabled(ms.current is None)
        if imgui.small_button(lm.MARKS_DELETE_NAME):
            app.delete_likeness_mark_name(ms.current)
        imgui.end_disabled()
        imgui.begin_disabled(ms.index is None or ms.placed == 0)
        if imgui.small_button(lm.MARKS_CLEAR):
            app.clear_likeness_marks(ms.index)
        imgui.end_disabled()
        current = next((r for r in ms.rows if r.name == ms.current), None)
        imgui.begin_disabled(current is None or current.model == "none")
        if imgui.small_button(lm.MARKS_DELETE_MODEL):
            app.delete_likeness_model_point(ms.current)
        imgui.end_disabled()
        imgui.begin_disabled(not ms.model_line)
        if imgui.small_button(lm.MARKS_CLEAR_MODEL):
            app.clear_likeness_model_points()
        imgui.end_disabled()
        imgui.begin_disabled(ms.tracked == 0)
        if imgui.small_button(lm.MARKS_CONFIRM):
            app.confirm_likeness_model_points()
        imgui.end_disabled()

    def _fit(self, fit, index: int) -> None:
        """AD-042 §18.3 (unter „Mehr“): das Foto im Rahmen drehen (LC-D4), verschieben, beschnitten skalieren, spiegeln."""
        imgui, app = self.imgui, self.app
        changed, value = imgui.drag_float(lm.ROTATE, fit.rotation_deg, 0.05, *lm.ROTATION_RANGE, "%.2f")
        if changed:
            app.set_likeness_photo_fit(index, rotation_deg=value)
        changed, value = imgui.drag_float(lm.SHIFT_X, fit.offset_x, 0.001, *lm.OFFSET_RANGE, "%.3f")
        if changed:
            app.set_likeness_photo_fit(index, offset_x=value)
        changed, value = imgui.drag_float(lm.SHIFT_Y, fit.offset_y, 0.001, *lm.OFFSET_RANGE, "%.3f")
        if changed:
            app.set_likeness_photo_fit(index, offset_y=value)
        changed, on = imgui.checkbox(lm.CROPPED, fit.cropped)
        if changed:
            app.set_likeness_photo_fit(index, cropped=on)
        imgui.same_line()
        changed, on = imgui.checkbox(lm.MIRROR, fit.mirror)
        if changed:
            app.set_likeness_photo_fit(index, mirror=on)
        imgui.begin_disabled(not fit.cropped)
        changed, value = imgui.drag_float(lm.SCALE, fit.scale, 0.002, *lm.SCALE_RANGE, "%.3f")
        if changed:
            app.set_likeness_photo_fit(index, scale=value)
        imgui.end_disabled()
        if imgui.small_button(lm.FIT_RESET):
            app.reset_likeness_photo_fit(index)

    def _view(self, st: lm.PanelState) -> None:
        imgui, app = self.imgui, self.app
        imgui.separator_text("Ansicht")
        changed, on = imgui.checkbox(lm.FIX, st.fixed)
        if changed:
            app.set_likeness_fixed(app.likeness.active, on)
        self.layer._remember("likeness_fix", 0)
        if imgui.is_item_hovered():
            imgui.set_tooltip(lm.FIX_HINT)
        imgui.text_disabled(f"Abstand {st.distance_line}")
        imgui.text_disabled(f"Bildwinkel {st.angles_line}")

    def browse(self, index: int) -> None:
        """„Laden …“: the file browser for the photo; the pick loads it in two steps (status line first)."""
        menus = getattr(self.layer, "menus", None)
        if menus is None:
            self.app.set_status("Datei-Browser: nicht verfügbar")
            return
        menus.browser.request("image", "Foto wählen", (IMAGE_FILTER, ALL_FILTER),
                              lambda path: self.app.load_likeness_photo(index, path))

    def browse_face_mesh(self) -> None:
        """„Face Mesh laden ...“ (AD-050): the file browser; the pick loads it at once (small file, no GL step)."""
        menus = getattr(self.layer, "menus", None)
        if menus is None:
            self.app.set_status("Datei-Browser: nicht verfügbar")
            return
        menus.browser.request("face_mesh", "Face Mesh wählen", (FACE_MESH_FILTER, ALL_FILTER),
                              lambda path: self.app.load_face_mesh(path))

    def browse_video(self, index: int) -> None:
        """„Video laden …“ (AD-047): the file browser; the pick loads it in two steps (status line first)."""
        menus = getattr(self.layer, "menus", None)
        if menus is None:
            self.app.set_status("Datei-Browser: nicht verfügbar")
            return
        menus.browser.request("video", "Video wählen", (VIDEO_FILTER, ALL_FILTER),
                              lambda path: self.app.load_likeness_video(index, path))
