"""The Face Mapping panel (AD-051 §5; layout `PROVISIONAL`): the build badge and stage with „Neu anpassen“ / „Abbrechen“,
the preview (Neutral / Compressed / Stretched, take frame numbers, Vorher/Nachher, „Kiefer-Korrektur mitzeigen“), the
correspondence list (colour by state, ⚠ reason, „Vorschlag weicht ab“) with the selected entry's buttons (ein / aus,
entfernen, Gruppe bestätigen, Vorschlag übernehmen), „Neu vorschlagen“ and „Raum schließen“.

Drawn while `app.face_map_open`; the logic is `gui.face_map_model` (headless). Every button is one
`Application.face_map_action` call.
"""

from __future__ import annotations

from mirai.controllers import face_map_room as fr

from . import face_map_model as fmm

_PLAIN = (0.88, 0.9, 0.94, 1.0)
_WARN = (1.0, 0.62, 0.35, 1.0)
_WIDTH = 230.0


class FaceMapPanel:
    def __init__(self, imgui, app, layer) -> None:
        self.imgui, self.app, self.layer = imgui, app, layer
        self.frame_buf: dict = {}

    def _note(self) -> None:
        self.layer.last_note = self.app.status_message

    def draw(self) -> None:
        imgui, app = self.imgui, self.app
        st = fmm.state(app)
        imgui.text(st.head)
        self._build(st)
        imgui.separator()
        self._preview(st)
        imgui.separator()
        self._list(st)
        imgui.separator()
        if imgui.button("Raum schließen##fm_close"):
            app.close_face_map()
            self._note()
        self.layer._remember("fm_close", 0)

    def _wrap(self, text: str, rgba=_WARN) -> None:
        imgui = self.imgui
        imgui.push_text_wrap_pos(imgui.get_font_size() * 22.0)
        imgui.text_colored(imgui.ImVec4(*rgba), text)
        imgui.pop_text_wrap_pos()

    def _build(self, st: fmm.FaceMapPanelState) -> None:
        imgui, app = self.imgui, self.app
        for reason in st.reasons:
            self._wrap(reason)
        if st.busy:
            imgui.text(f"rechnet: {st.stage or '…'}")
            imgui.same_line()
            if imgui.button("Abbrechen##fm_cancel"):
                app.face_map_action("cancel")
                self._note()
        elif st.badge:
            imgui.text_colored(imgui.ImVec4(*fmm.badge_rgba(st.badge)), st.badge)
        if not st.has_mapping:
            if imgui.button("Vorschlag erstellen##fm_propose"):
                app.face_map_action("propose")
                self._note()
            return
        imgui.same_line()
        if imgui.button("Neu anpassen##fm_rebuild"):
            app.face_map_action("rebuild")
            self._note()
        if imgui.is_item_hovered():
            imgui.set_tooltip("Die vollständige Rechnung im Hintergrund (Fit, Zuordnung, Faktorisierung)")
        if st.error:
            self._wrap(f"Fehler: {st.error}")
        timing = []
        if st.quick_s is not None:
            timing.append(f"schnell {st.quick_s:.2f} s")
        if st.build_s is not None:
            timing.append(f"vollständig {st.build_s:.1f} s")
        if timing:
            imgui.text_disabled(" · ".join(timing))

    def _preview(self, st: fmm.FaceMapPanelState) -> None:
        imgui, app = self.imgui, self.app
        imgui.text_disabled("Vorschau (Anker nur in Neutral)")
        for key, label in fmm.PREVIEW_ROWS:
            if key in (fr.COMPRESSED, fr.STRETCHED) and not st.has_take:
                continue
            if imgui.radio_button(f"{label}##fm_pv_{key}", st.preview == key):
                app.face_map_action("preview", key)
                self._note()
        if st.has_take:
            self._frames(st)
        changed, before = imgui.checkbox("Vorher (Ruhe) zeigen##fm_ab", st.compare)
        if changed:
            app.face_map_action("compare", before)
        if st.corrective_names:
            changed, on = imgui.checkbox("Kiefer-Korrektur mitzeigen##fm_corr", st.corrective)
            if changed:
                app.face_map_action("corrective", on)
            imgui.text_disabled(f"{', '.join(st.corrective_names)} folgt dem Kiefer")
        if st.preview != fr.NEUTRAL:
            imgui.text_disabled(f"Kiefer {st.jaw_percent} %")

    def _int(self, name: str, value: int) -> int | None:
        imgui = self.imgui
        imgui.set_next_item_width(70.0)
        changed, typed = imgui.input_int(f"##fm_{name}", self.frame_buf.get(name, value), 0, 0)
        self.frame_buf[name] = typed
        return typed if changed else None

    def _frames(self, st: fmm.FaceMapPanelState) -> None:
        imgui, app = self.imgui, self.app
        lo, hi = st.frames.get("neutral", (0, 0))
        imgui.text("Neutral von")
        imgui.same_line()
        a = self._int("n_lo", lo)
        imgui.same_line()
        imgui.text("bis")
        imgui.same_line()
        b = self._int("n_hi", hi)
        if a is not None or b is not None:
            app.face_map_action("frames", (a if a is not None else lo, b if b is not None else hi))
        for key, label in ((fr.COMPRESSED, "Compressed Bild"), (fr.STRETCHED, "Stretched Bild")):
            imgui.text(label)
            imgui.same_line()
            value = st.frames.get(key)
            typed = self._int(key, -1 if value is None else value)
            if typed is not None and typed >= 0:
                app.face_map_action("frames", None, *((typed, None) if key == fr.COMPRESSED else (None, typed)))

    def _list(self, st: fmm.FaceMapPanelState) -> None:
        imgui, app = self.imgui, self.app
        if not st.rows:
            return
        if st.read_only:
            self._wrap("Viele Anker nachgeführt (?) – bitte prüfen")
            if imgui.button("Alle prüfen##fm_check_all"):
                app.face_map_action("check_all")
                self._note()
        if st.source_pick:
            self._wrap(f"Neu: {st.source_pick} – jetzt die Stelle auf dem Kopf klicken", (0.45, 0.82, 1.0, 1.0))
        imgui.text_disabled("Zuordnungen (Punkt im kleinen Gesicht -> Stelle am Kopf)")
        height = min(len(st.rows), 12) * imgui.get_text_line_height_with_spacing() + 6.0
        imgui.begin_child("##fm_rows", imgui.ImVec2(_WIDTH + 40.0, height))
        for row in st.rows:
            imgui.push_style_color(imgui.Col_.text, imgui.ImVec4(*fmm.LOOK_RGBA.get(row.look, _PLAIN)))
            label = f"{row.name}  [{row.landmark}] {row.word}" + (" · weicht ab" if row.differs else "")
            clicked = imgui.selectable(f"{label}##fm_row{row.cid}", row.selected)[0]
            imgui.pop_style_color()
            if row.reason and imgui.is_item_hovered():
                imgui.set_tooltip(row.reason)
            if clicked:
                app.face_map_action("select", row.cid)
        imgui.end_child()
        selected = next((r for r in st.rows if r.selected), None)
        if selected is not None:
            if selected.reason and selected.look != fr.LOOK_WARN:
                self._wrap(selected.reason)
            if selected.look == fr.LOOK_WARN:
                self._wrap(f"(!) {selected.reason} – nicht mitgerechnet, bis bestätigt")
                if imgui.button("Gruppe bestätigen##fm_confirm"):
                    app.face_map_action("confirm", selected.cid)
                    self._note()
            if imgui.button(("Abschalten" if selected.enabled else "Einschalten") + "##fm_toggle"):
                app.face_map_action("disable" if selected.enabled else "enable", selected.cid)
                self._note()
            imgui.same_line()
            if imgui.button("Entfernen##fm_remove"):
                app.face_map_action("remove", selected.cid)
                self._note()
            if selected.has_rule:
                imgui.same_line()
                if imgui.button("Vorschlag übernehmen##fm_adopt"):
                    app.face_map_action("repropose", selected.cid)
                    self._note()
        if imgui.button("Neu vorschlagen##fm_repropose"):
            app.face_map_action("repropose", "all")
            self._note()
        if imgui.is_item_hovered():
            imgui.set_tooltip("Nur die automatischen Vorschläge – deine gesetzten Punkte bleiben")
