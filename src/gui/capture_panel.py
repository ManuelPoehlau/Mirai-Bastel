"""The panel „Aufnahme“ (AD-053 §13 slice 3): a section of the Animation area. Draws `capture_model.state` and calls
`Application.capture_action`. No document state, no key.

geladene Aufnahme, Darsteller-Profil, Gollum-Ziele | ab Bild [n] [Aufnahme importieren] (rechnet ... Abbrechen) |
[x] Synchron mit Video | Ebenen von oben: Name, Art, stumm, Stärke, Keys hier, Neu rechnen / Ersetzen, Löschen;
unter einer Aufnahme-Ebene ihre Regionen (stumm, Stärke) | Keys in der Basis | Ausdrücke noch ohne Gollum-Ziel
"""

from __future__ import annotations

from . import capture_model as cm
from . import face_refresh


class CapturePanel:
    def __init__(self, imgui, app, layer) -> None:
        self.imgui, self.app, self.layer = imgui, app, layer
        self.unfolded: set = set()  # „(layer id, region)“ whose strengths per expression are shown
        self.buf: dict = {}  # slider values while dragged, the start field while typed

    def _act(self, name: str, *args) -> bool:
        done = self.app.capture_action(name, *args)
        self.layer.last_note = self.app.status_message
        return done

    def _tip(self, text: str) -> None:
        if self.imgui.is_item_hovered(self.imgui.HoveredFlags_.allow_when_disabled):
            self.imgui.set_tooltip(text)

    def draw(self) -> None:
        st = cm.state(self.app)
        self._take(st)
        self._sync(st)
        self._layers(st)

    # -- the take and the import ---------------------------------------------------------------------------------------
    def _take(self, st: cm.CaptureState) -> None:
        imgui, layer = self.imgui, self.layer
        if st.take_name is None:
            imgui.text_wrapped(cm.HINT_TAKE)
        else:
            imgui.text(f"Geladen: {st.take_name}")
            if st.take_layer is not None:
                imgui.same_line()
                imgui.text_disabled(f'(Ebene "{st.take_layer}")')
        (imgui.text if st.profile_ok else imgui.text_disabled)(st.profile_text)
        imgui.text_disabled(st.binding_text)
        if st.range_text is not None:
            imgui.text_disabled(st.range_text)
        imgui.text("ab Bild")
        imgui.same_line()
        imgui.set_next_item_width(60.0)
        changed, typed = imgui.input_int("##capture_start", self.buf.get("start", st.start_frame), 0, 0)
        layer._remember("capture_start", 0)
        self._tip("Das Bild der Zeitleiste, auf dem die Aufnahme beginnt (für eine weitere Aufnahme dahinter)")
        if changed:
            self.buf["start"] = typed
        if imgui.is_item_deactivated_after_edit():
            self._act("start_frame", self.buf.pop("start", typed))
        elif not imgui.is_item_active():
            self.buf.pop("start", None)
        imgui.same_line()
        imgui.begin_disabled(not st.can_import)
        if imgui.button("Aufnahme importieren"):
            self._act("import")
        imgui.end_disabled()
        layer._remember("capture_import", 0)
        self._tip(st.import_tip)
        if st.busy:
            imgui.progress_bar(st.progress, imgui.ImVec2(160.0, 0.0), st.busy_text)
            imgui.same_line()
            if imgui.small_button("Abbrechen##capture"):
                self._act("cancel")
            layer._remember("capture_cancel", 0)

    def _sync(self, st: cm.CaptureState) -> None:
        imgui, layer = self.imgui, self.layer
        changed, on = imgui.checkbox("Synchron mit Video", st.sync_on)
        layer._remember("capture_sync", 0)
        self._tip("Video und Zeitleiste laufen zusammen, solange eine Aufnahme-Ebene zum geladenen Video gehört "
                  "(das Video spielt nur, während du durch seine Kamera schaust)")
        if changed:
            self._act("sync", on)
        imgui.same_line()
        imgui.text_disabled(st.sync_text)

    # -- the layers ----------------------------------------------------------------------------------------------------
    def _layers(self, st: cm.CaptureState) -> None:
        imgui, layer = self.imgui, self.layer
        if not st.layers:
            return
        imgui.separator_text("Ebenen (oben wirkt zuletzt)")
        face_refresh.draw(imgui, self.app, layer, "capture")
        for row in st.layers:
            imgui.push_id(f"capture_layer_{row.id}")
            self._layer_row(st, row)
            imgui.pop_id()
        if imgui.radio_button("Keys in der Basis", st.base_keys_here):
            self._act("key_layer", 0)
        layer._remember("capture_base_keys", 0)
        self._tip("Die Raute keyt in die Basis unter allen Ebenen (wie vor den Ebenen)")
        text = st.unbound_text
        if text is not None:
            imgui.text_wrapped(text)

    def _weight_slider(self, key: str, value: float, width: float, commit, highest: float = 100.0) -> None:
        imgui = self.imgui
        imgui.set_next_item_width(width)
        changed, typed = imgui.slider_float(f"##{key}", self.buf.get(key, value * 100.0), 0.0, highest, "%.0f %%")
        if changed:
            self.buf[key] = typed
        if imgui.is_item_deactivated_after_edit():
            commit(self.buf.pop(key, typed) / 100.0)  # one Undo step on release
        elif not imgui.is_item_active():
            self.buf.pop(key, None)

    def _gains(self, row: cm.LayerRow, region: cm.RegionRow) -> None:
        """„einzeln“: a strength per expression, also above 100 % (a control region has one)."""
        imgui, layer = self.imgui, self.layer
        key = (row.id, region.key)
        changed = sum(1 for _k, _l, gain in region.gains if gain != 1.0)
        imgui.same_line()
        text = "einzeln" + (f" {changed}" if changed else "") + (" -" if key in self.unfolded else " +")
        if imgui.small_button(f"{text}##gains_{region.key}"):
            self.unfolded ^= {key}
        layer._remember("capture_gains", f"{row.id}:{region.key}")
        self._tip("Stärke pro Ausdruck, 0 bis 200 %. Über 100 % wird die Bewegung stärker als aufgenommen; Lippen und "
                  "Wangen können dann unsauber werden")
        if key not in self.unfolded:
            return
        imgui.indent(16.0)
        for name, label, gain in region.gains:
            self._weight_slider(f"capture_g_{row.id}_{name}", gain, 110.0,
                                lambda g, name=name: self._act("gain", row.id, name, g), 200.0)
            layer._remember("capture_gain", f"{row.id}:{name}")
            imgui.same_line()
            imgui.text_wrapped(label)
        imgui.unindent(16.0)

    def _layer_row(self, st: cm.CaptureState, row: cm.LayerRow) -> None:
        imgui, layer = self.imgui, self.layer
        imgui.text(row.name)
        imgui.same_line()
        imgui.text_disabled(f"({row.role_text}" + (f", {row.take})" if row.take else ")"))
        self._tip(row.tip)
        if row.fps_note is not None:
            imgui.text_wrapped(row.fps_note)
        if row.stale is not None:
            imgui.text_colored(imgui.ImVec4(*face_refresh.RGBA), "veraltet")
            self._tip(row.stale)
        changed, muted = imgui.checkbox("stumm", row.muted)
        layer._remember("capture_layer_mute", row.id)
        if changed:
            self._act("layer_muted", row.id, muted)
        imgui.same_line()
        self._weight_slider(f"capture_w_{row.id}", row.weight, 110.0,
                            lambda w: self._act("layer_weight", row.id, w))
        layer._remember("capture_layer_weight", row.id)
        self._tip("Stärke der Ebene (ein Undo-Schritt beim Loslassen)")
        if row.can_key:
            if imgui.radio_button("Keys hier", row.keys_here):
                self._act("key_layer", row.id)
            layer._remember("capture_layer_keys", row.id)
            self._tip("Die Raute keyt in diese Ebene (der Wert stimmt bei jeder Stärke)")
            imgui.same_line()
        if row.role == cm.cap.CAPTURE:
            imgui.begin_disabled(not row.can_resolve or st.busy)
            if imgui.small_button("Neu rechnen"):
                self._act("resolve", row.id)
            imgui.end_disabled()
            layer._remember("capture_layer_resolve", row.id)
            self._tip("Dieselbe Aufnahme mit dem aktuellen Darsteller-Profil neu rechnen: deine Hand-Korrekturen bleiben"
                      if row.can_resolve else "Erst diese Aufnahme laden (Video und Face Mesh)")
            imgui.same_line()
            imgui.begin_disabled(row.loaded or st.take_name is None or st.busy or not st.profile_ok)
            if imgui.small_button("Ersetzen"):
                self._act("retake", row.id)
            imgui.end_disabled()
            layer._remember("capture_layer_retake", row.id)
            self._tip("Aufnahme ersetzen: die geladene, andere Aufnahme kommt in diese Ebene; die alte Hand-Ebene "
                      "bleibt als 'aus früherer Aufnahme', neue Korrekturen kommen in eine neue Hand-Ebene")
            imgui.same_line()
        if imgui.small_button("Löschen"):
            self._act("delete_layer", row.id)
        layer._remember("capture_layer_delete", row.id)
        self._tip("Die Ebene löschen (Strg+Z holt sie zurück)")
        for region in row.regions:
            imgui.indent(16.0)
            changed, muted = imgui.checkbox(f"{region.label} stumm", region.muted)
            layer._remember("capture_region_mute", f"{row.id}:{region.key}")
            if changed:
                self._act("region_muted", row.id, region.key, muted)
            self._tip("Aus: die Region bekommt ihre Stärke von vorher zurück")
            imgui.same_line()
            self._weight_slider(f"capture_r_{row.id}_{region.key}", region.weight, 100.0,
                                lambda w, key=region.key: self._act("region_weight", row.id, key, w))
            layer._remember("capture_region_weight", f"{row.id}:{region.key}")
            self._tip(f"Stärke der Region {region.label} in dieser Aufnahme (ein Undo-Schritt beim Loslassen)")
            self._gains(row, region)
            imgui.unindent(16.0)
        imgui.separator()
