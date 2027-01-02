"""The Face Mapping panel (AD-051 §5; layout `PROVISIONAL`): the build badge and stage with „Neu anpassen“ / „Abbrechen“,
the preview (Neutral / Compressed / Stretched, take frame numbers, Vorher/Nachher, „Kiefer-Korrektur mitzeigen“), the
correspondence list (colour by state, ⚠ reason, „Vorschlag weicht ab“) with the selected entry's buttons (ein / aus,
entfernen, Gruppe bestätigen, Vorschlag übernehmen), „Neu vorschlagen“ and „Raum schließen“. AD-052: the mode switch
„Zuordnungen“ / „Regionen“; in „Regionen“ the region list (colour, name - a click makes it the brush's region -,
strength 0–150 %, lock, „Korrekturen zurücksetzen“), „Seiten gekoppelt“, the display (Regionen / Wirkung / Aus), the
brush's region and size, the value under the cursor.

Drawn while `app.face_map_open`; the logic is `gui.face_map_model` (headless). Every button is one
`Application.face_map_action` call.
"""

from __future__ import annotations

from mirai.controllers import face_map_room as fr

from . import face_map_model as fmm
from . import face_refresh

_PLAIN = (0.88, 0.9, 0.94, 1.0)
_WARN = (1.0, 0.62, 0.35, 1.0)
_DIM = (0.6, 0.62, 0.68, 1.0)
_WIDTH = 230.0
_TARGET_WIDTH = 132.0  # the character rows' target list: „Behalten“ and „Neu holen“ fit beside it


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
        # on top: below it stand the 33 rows of the character set
        if imgui.button("Raum schließen##fm_close"):
            app.close_face_map()
            self._note()
        self.layer._remember("fm_close", 0)
        self._build(st)
        imgui.separator()
        self._mode(st)
        imgui.separator()
        self._preview(st)
        imgui.separator()
        if st.regions is not None and st.regions.mode == fr.MODE_REGIONS:
            self._regions(st.regions)
        else:
            self._list(st)
        imgui.separator()
        self._character(st)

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
        self._wrap(fmm.NEUTRAL_HINT, _DIM)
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

    # -- Phase 2: regions (AD-052 §6) ----------------------------------------------------------------------------

    def _mode(self, st: fmm.FaceMapPanelState) -> None:
        imgui, app = self.imgui, self.app
        rp = st.regions
        if rp is None or not st.has_mapping:
            return
        for key, label in fmm.MODE_ROWS:
            if imgui.radio_button(f"{label}##fm_mode_{key}", rp.mode == key):
                app.face_map_action("mode", key)
                self._note()
            self.layer._remember(f"fm_mode_{key}", 0)
            imgui.same_line()
        imgui.new_line()

    def _regions(self, rp: fmm.RegionPanel) -> None:
        imgui, app = self.imgui, self.app
        imgui.text_disabled("Zuordnungs-Regionen (nicht Polygruppen)")
        if rp.refusal:
            self._wrap(rp.refusal)
        for key, label in fmm.DISPLAY_ROWS:
            if imgui.radio_button(f"{label}##fm_disp_{key}", rp.display == key):
                app.face_map_action("region_display", key)
            imgui.same_line()
        imgui.new_line()
        changed, on = imgui.checkbox("Seiten gekoppelt##fm_link", rp.link)
        if changed:
            app.face_map_action("link", on)
            self._note()
        if imgui.is_item_hovered():
            imgui.set_tooltip("Ein: R und L gemeinsam. Beim Einschalten übernimmt L die Werte von R.")
        self.layer._remember("fm_link", 0)
        imgui.text(f"Pinsel: {self._label_of(rp.active)} · {rp.brush_percent:g} % (Shift+Rad)")
        if rp.hover:
            imgui.text_disabled(rp.hover)
        height = min(len(rp.rows), 14) * (imgui.get_frame_height_with_spacing()) + 6.0
        imgui.begin_child("##fm_regions", imgui.ImVec2(_WIDTH + 60.0, height))
        for row in rp.rows:
            imgui.color_button(f"##fm_rc_{row.name}", imgui.ImVec4(*row.rgb, 1.0), 0, imgui.ImVec2(12.0, 12.0))
            imgui.same_line()
            if imgui.selectable(f"{row.label}##fm_rs_{row.name}", row.active, 0, imgui.ImVec2(96.0, 0.0))[0]:
                app.face_map_action("active_region", row.name)
            self.layer._remember(f"fm_rs_{row.name}", 0)
            imgui.same_line()
            imgui.set_next_item_width(80.0)
            changed, value = imgui.slider_float(f"##fm_rg_{row.name}", 100.0 * row.gain, 0.0, 150.0, "%.0f %%")
            if changed:
                app.face_map_action("gain", row.name, value / 100.0, True)
            if imgui.is_item_deactivated_after_edit():
                app.face_map_action("gain_commit")
                self._note()
            self.layer._remember(f"fm_rg_{row.name}", 0)
            imgui.same_line()
            changed, locked = imgui.checkbox(f"##fm_rl_{row.name}", row.locked)
            if changed:
                app.face_map_action("lock", row.name, locked)
                self._note()
            if imgui.is_item_hovered():
                imgui.set_tooltip("Sperren: bewegt sich gar nicht")
            self.layer._remember(f"fm_rl_{row.name}", 0)
            if row.corrections:
                imgui.same_line()
                if imgui.small_button(f"x {row.corrections}##fm_rr_{row.name}"):
                    app.face_map_action("reset_regions", row.name)
                    self._note()
                if imgui.is_item_hovered():
                    imgui.set_tooltip("Korrekturen dieser Region zurücksetzen")
        imgui.end_child()
        if imgui.selectable(f"keine (Pinsel löscht die Region)##fm_rs_none", rp.active == "none")[0]:
            app.face_map_action("active_region", "none")
        if rp.corrections:
            if imgui.button(f"Alle Korrekturen zurücksetzen ({rp.corrections})##fm_reset_all"):
                app.face_map_action("reset_regions")
                self._note()
        if rp.mismatch:
            imgui.text_disabled(f"{rp.mismatch} Dreiecke: Lippe/Lid der Quelle auf der Gegenseite")
        if rp.unknown:
            self._wrap(f"Unbekannte Regionen behalten (nicht gerechnet): {', '.join(rp.unknown)}")

    # -- the character set (AD-053 §13 slice 2) ------------------------------------------------------------------

    def _character(self, st: fmm.FaceMapPanelState) -> None:
        imgui, app, layer = self.imgui, self.app, self.layer
        imgui.set_next_item_open(True, imgui.Cond_.once)  # step 3 is done here (face system review, package 2)
        opened = imgui.collapsing_header("Charakter-Satz (Gollum)##fm_char")
        layer._remember("fm_char", 0)
        if not opened:
            return
        cst = st.character
        if cst is None:
            return
        where = " (aus Darsteller)" if cst.live else ""
        imgui.text(f"Darsteller-Profil: {cst.profile_name or '(keins geladen)'}{where}")
        if cst.profile_error:
            self._wrap(cst.profile_error)
        if cst.profiles:
            imgui.set_next_item_width(_WIDTH)
            if imgui.begin_combo("##fm_char_profile", "Profil laden …"):
                for label, path in cst.profiles:
                    if imgui.selectable(label, False)[0]:
                        app.face_map_action("character_profile", path)
                        self._note()
                imgui.end_combo()
            layer._remember("fm_char_profile", 0)
        imgui.begin_disabled(not cst.can_preview)
        if imgui.button("Vorschläge für alle Ausdrücke##fm_char_propose"):
            app.face_map_action("character_propose")
            self._note()
        imgui.end_disabled()
        layer._remember("fm_char_propose", 0)
        if imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
            imgui.set_tooltip("Vorschläge für jeden im Profil gewählten Ausdruck - behaltene und bearbeitete Ziele"
                              " bleiben unberührt")
        face_refresh.draw(imgui, app, layer, "face_map")
        if cst.topology_pending:
            imgui.text_colored(imgui.ImVec4(*_WARN), f"{len(cst.topology_pending)} nur Topologie geändert")
            imgui.same_line()
            if imgui.small_button("Bestätigen##fm_char_topo"):
                app.face_map_action("character_topology_confirm")
                self._note()
            layer._remember("fm_char_topo", 0)
        changed, on = imgui.checkbox("Vorschau auf Gollum##fm_char_preview", cst.preview)
        layer._remember("fm_char_preview", 0)
        if imgui.is_item_hovered():
            imgui.set_tooltip("Die geladene Aufnahme auf Gollum ansehen, ohne sie zu importieren: die zugewiesenen"
                              " Ziele, Kiefer, Lider und Blick (keine Keys, nichts gespeichert)")
        if changed:
            app.face_map_action("character_preview", on)
            self._note()
        for row in cst.rows:
            self._character_row(st, row)

    def _character_row(self, st: fmm.FaceMapPanelState, row: fmm.CharacterRow) -> None:
        """Two lines, so every button fits the panel: the expression and its state; its target, „Behalten“ and „Neu
        holen“."""
        imgui, app, layer = self.imgui, self.app, self.layer
        cst = st.character
        imgui.push_id(f"fm_char_{row.expression}")
        imgui.text_colored(imgui.ImVec4(*row.badge_rgba), row.label)
        layer._remember("fm_char_name", row.expression)
        if imgui.is_item_hovered():
            imgui.set_tooltip(row.tip)
        imgui.same_line()
        imgui.text_disabled(row.word)
        if imgui.is_item_hovered():
            imgui.set_tooltip(row.tip)
        imgui.indent(12.0)
        imgui.set_next_item_width(_TARGET_WIDTH)
        if imgui.begin_combo("##bind", row.layer_name or "kein Ziel"):
            if row.has_entry and imgui.selectable("Verbindung lösen", False)[0]:
                app.face_map_action("character_unbind", row.expression)
                self._note()
            if row.has_entry and cst.targets:
                imgui.separator()
            for lid, name in cst.targets:
                if imgui.selectable(f"{name}##{lid}", name == row.layer_name)[0] and name != row.layer_name:
                    app.face_map_action("character_bind", row.expression, lid)
                    self._note()
            imgui.end_combo()
        layer._remember("fm_char_bind", row.expression)
        if imgui.is_item_hovered():
            imgui.set_tooltip("Welches Morph-Ziel dieser Ausdruck bewegt: ein eigenes wählen oder die Verbindung lösen")
        if row.can_reconnect:
            imgui.same_line()
            if imgui.small_button("Wieder verbinden"):
                app.face_map_action("character_reconnect", row.expression)
                self._note()
            layer._remember("fm_char_reconnect", row.expression)
        if row.can_keep and not row.can_reconnect:
            imgui.same_line()
            if imgui.small_button("Behalten"):
                app.face_map_action("character_keep", row.expression)
                self._note()
            layer._remember("fm_char_keep", row.expression)
            if imgui.is_item_hovered():
                imgui.set_tooltip("Schützt dieses Ziel: Vorschläge überschreiben es nicht mehr")
        if row.picked and not row.can_reconnect:
            imgui.same_line()
            if imgui.small_button(row.fetch_label):
                app.face_map_action("character_apply", row.expression)
                self._note()
            layer._remember("fm_char_apply", row.expression)
            if imgui.is_item_hovered():
                imgui.set_tooltip(row.fetch_tip)
        imgui.unindent(12.0)
        imgui.pop_id()

    @staticmethod
    def _label_of(name: str) -> str:
        from mirai import face_mapping as fm

        return fm.region_label(name)
