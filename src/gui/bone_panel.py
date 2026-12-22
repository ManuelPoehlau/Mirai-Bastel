"""Das Bone- und Skin-Panel (Bone tool 01, 2026-11-17, AD-028 Nachtrag; Layout `PROVISIONAL`, Manu: „ein provisorisches Layout
reicht“; keine Taste: Knopf „Bone“ in der Leiste).

Oben das Kettenwerkzeug („Kette starten“ als Kind des aktuellen Knochens oder als neue Wurzel; läuft es, „Kette beenden“ =
Esc) und das Einrasten an Pivots und Knochenenden. Darunter der aktuelle Knochen: Auswahl (Liste, davor / danach), Name, Parent
(mit Zyklus-Sperre), Kopf und Spitze als Zahlen (Welt), Roll in Grad, Ausblenden, Löschen. Zahlen und Namen gelten beim
Verlassen des Felds (Enter oder Klick daneben): ein Undo-Schritt je Änderung; nur in der Ruhe-Pose (AD-028 §7). Unten das
Skinning: Gewichte aus der Gruppe mit Breite, Gewicht setzen mit Wert (Auswahl, mit Soft das Soft-Feld), Gewichtsansicht,
„Gewichte malen …“ (öffnet den Weight Room, AD-041).
Ganz unten der Abschnitt „Lider“ (AD-043 slice 3, `PROVISIONAL`, keine Taste): die sieben Regler und „Lider auf 0“, darunter
„Einrichten“ je Auge (Ober- / Unterlid wählen, „Geschlossen übernehmen“, je Lid „folgt hoch / runter“ (AD-048 slice 3:
Vorschau beim Ziehen, ein Undo-Schritt beim Loslassen), „Rechts aus Links“, „Lider entfernen“, „Handdrehung aktiv“ +
Zurücksetzen, Warnungen).
Jeder Knopf ruft denselben `Application`-Weg wie die Taste bzw. das Werkzeug, mit denselben Ablehnungen; das Panel hält
keinen Dokumentzustand (nur die Eingabepuffer der Felder und die Regler-Startwerte).
"""

from __future__ import annotations

from . import bone_model as bm
from . import key_diamond
from . import timeline_model as tm

_CURRENT = (1.0, 0.8, 0.43, 1.0)  # wie das Edit-Objekt im Outliner
_PLAIN = (0.88, 0.9, 0.94, 1.0)
_FIELD_WIDTH = 78.0
AXIS_HINTS = {
    "free": "Die Spitze folgt dem Cursor (Einrasten und Mesh wie bisher)",
    "x": "Spitze auf der X-Achse durch den Kopf; die Länge bestimmt der Cursor",
    "y": "Spitze auf der Y-Achse durch den Kopf; die Länge bestimmt der Cursor",
    "z": "Spitze auf der Z-Achse durch den Kopf; die Länge bestimmt der Cursor",
    "object": "Spitze auf der Achse des gewählten Objekts durch seinen Pivot (lokale +Z; bei Augen die Blickachse); "
              "ohne Auswahl das Objekt, an dessen Pivot der Kopf sitzt. Die Länge bestimmt der Cursor",
}
_AXES = ("x", "y", "z")


class BonePanel:
    def __init__(self, imgui, app, layer) -> None:
        """`layer` (`ImguiLayer`): `_remember` (Rechtecke für Tests) und `last_note`."""
        self.imgui, self.app, self.layer = imgui, app, layer
        self.buf: dict = {}  # Eingabepuffer der Zahlen- und Textfelder: (Knochen, Feld[, Achse]) -> Wert, nur während der Eingabe
        self.falloff: float | None = None  # Regler „Breite“ (%), None = die Soft-Radius-Stufe
        self.weight = 1.0  # Regler „Wert“
        self.follow_drag: dict = {}  # AD-048 „folgt hoch / runter“ während des Ziehens: (Auge, Seite, Index) -> Prozent
        self.curve_drag: dict = {}  # „Gleit-Verlauf“ während des Ziehens: Kiefer -> Prozent (die Vorschau; nur in der Ansicht)

    def draw(self) -> None:
        imgui, app = self.imgui, self.app
        st = bm.state(app)
        self._chain(st)
        imgui.separator()
        if not st.has_bones:
            imgui.text_disabled("Noch kein Knochen: „Kette starten“ und im Viewport klicken")
        else:
            self._bone(st)
        imgui.separator()
        self._skin(st)
        if st.lids is not None:
            imgui.separator()
            self._lids(st.lids)
        if st.jaw is not None:
            imgui.separator()
            self._jaw(st.jaw)

    # -- Kettenwerkzeug ---------------------------------------------------------------------------------------

    def _chain(self, st: bm.BonePanelState) -> None:
        imgui, app = self.imgui, self.app
        imgui.text_disabled("Bone-Kette (Klick = Kopf, dann je Klick eine Spitze; Esc beendet)")
        if st.chain_active:
            self._button("Kette beenden (Esc)", True, "chain_end", 0, None, app.end_bone_chain)
        else:
            blocker = st.chain_blocker
            under = f"Kind von {st.chain_parent_name!r}" if st.chain_parent_name is not None else "ohne Parent"
            self._button(f"Kette starten ({under})", blocker is None, "chain", 0, blocker,
                         lambda: app.start_bone_chain(False))
            if st.chain_parent_name is not None:
                imgui.same_line()
                self._button("Neue Wurzel", blocker is None, "chain_root", 0, blocker or "Kette ohne Parent starten",
                             lambda: app.start_bone_chain(True))
        imgui.text("Spitze:")
        for value, label in bm.AXIS_CHOICES:
            imgui.same_line()
            if imgui.radio_button(label + "##axis", st.chain_axis == value):
                bm.set_chain_axis(app, value)
            self.layer._remember("bone_axis", value)
            if imgui.is_item_hovered():
                imgui.set_tooltip(AXIS_HINTS[value])
        if st.chain_axis == "object":
            imgui.text_disabled(f"Objekt-Achse von: {st.axis_object!r}" if st.axis_object else
                                "Objekt-Achse: ein Objekt wählen (Modus 4, Outliner) oder am Pivot beginnen")
        changed, on = imgui.checkbox("Einrasten an Objekt-Pivot und Knochenenden", st.chain_snap)
        self.layer._remember("bone_snap", 0)
        if changed:
            app.bone_chain_snap = on
        if imgui.is_item_hovered():
            imgui.set_tooltip("Objekt-Pivot (Augapfelmitte, Zahn, ...) und Kopf / Spitze anderer Knochen; Shift = Punkt / Kante des Meshs")

    # -- aktueller Knochen --------------------------------------------------------------------------------------

    def _bone(self, st: bm.BonePanelState) -> None:
        imgui, app = self.imgui, self.app
        cur = st.current
        imgui.text_disabled(f"Aktueller Knochen · {st.count_text}")
        label = cur.name if cur is not None else "-"
        imgui.set_next_item_width(190.0)
        if imgui.begin_combo("##current", label):
            for row in st.rows:
                imgui.push_id(f"r{int(row.id)}")
                text = "  " * row.depth + row.name + ("  (aus)" if row.hidden else "")
                if imgui.selectable(text, row.current)[0]:
                    app.select_bone(row.id)
                imgui.pop_id()
            imgui.end_combo()
        self.layer._remember("bone_current", 0)
        imgui.same_line()
        if imgui.small_button("<"):
            bm.step_bone(app, -1)
        imgui.same_line()
        if imgui.small_button(">"):
            bm.step_bone(app, 1)
        if cur is None:
            return
        blocker = st.edit_blocker
        if blocker is not None:
            imgui.text_colored(imgui.ImVec4(1.0, 0.7, 0.3, 1.0), "Nur in der Ruhe-Pose editierbar")
            if imgui.is_item_hovered():
                imgui.set_tooltip(blocker)
        imgui.begin_disabled(blocker is not None)
        self._name(cur)
        self._parent(st, cur)
        self._vector("Kopf", "head", cur, cur.head, bm.set_head)
        self._vector("Spitze", "tail", cur, cur.tail, bm.set_tail)
        imgui.text_disabled(f"Länge {cur.length:.4f}")
        self._roll(cur)
        imgui.end_disabled()
        target = f" an {st.axis_object!r}" if st.axis_object else ""
        self._button(f"Ausrichten{target}", st.align_blocker is None, "align", 0,
                     st.align_blocker or "Richtung des Knochens = lokale +Z des gewählten Objekts (bei Augen die Blickachse); "
                     "Kopf, Länge und Roll bleiben (ein Undo-Schritt, nur in der Ruhe-Pose)",
                     lambda: bm.align_to_object_axis(app, cur.id))
        changed, hidden = imgui.checkbox("Ausgeblendet", cur.hidden)
        self.layer._remember("bone_hidden", 0)
        if changed:
            app.set_bones_hidden([cur.id], hidden)
            self.layer.last_note = app.status_message
        self._button(f"Knochen {cur.name!r} löschen", st.edit_blocker is None, "delete", 0,
                     blocker or "Gewichte gehen an den Parent; Strg+Z holt alles zurück",
                     lambda: app.delete_bone(cur.id))
        self._mirror(st, cur)
        self._links(st, cur)

    def _mirror(self, st: bm.BonePanelState, cur: bm.BoneDetail) -> None:
        """AD-041 §6 (`PROVISIONAL`): L/R-Paar-Status und „Knochen spiegeln“ (der Knochen und seine Kinder; Name braucht eine
        Seite, z. B. _Links); die Gewichte der Gegenseite kommen mit „Gewichte spiegeln (L → R)“ im Skinning-Abschnitt."""
        imgui, app = self.imgui, self.app
        if st.pair_text:
            imgui.push_text_wrap_pos(imgui.get_font_size() * 24.0)
            imgui.text_disabled(st.pair_text)
            imgui.pop_text_wrap_pos()
        self._button(f"Knochen spiegeln ({cur.name})", st.mirror_blocker is None, "mirror", 0,
                     st.mirror_blocker or "Der Knochen und seine Kinder werden an der Symmetrie-Ebene gespiegelt (Name _Links -> "
                     "_Rechts, Kopf, Spitze, Roll, Parent); ein vorhandener Partner wird aktualisiert; keine Gewichte; ein "
                     "Undo-Schritt, nur in der Ruhe-Pose",
                     lambda: bm.mirror_bones(app))

    def _links(self, st: bm.BonePanelState, cur: bm.BoneDetail) -> None:
        """AD-036 §4.4 (`PROVISIONAL`): starre Teile (Augen, Zähne) folgen einem Knochen; kein Gewicht, keine Taste."""
        imgui, app = self.imgui, self.app
        imgui.text_disabled("Starre Teile (Augen, Zähne): Objekte in Modus 4 wählen")
        blocker = st.link_blocker
        self._button(f"Auswahl folgt {cur.name!r}", blocker is None, "link", 0,
                     blocker or "Die gewählten Objekte folgen diesem Knochen in jeder Pose (in Ruhe bleibt alles, wo es ist); "
                     "ein Auge nur seinem Augenknochen (Kopf in der Augapfelmitte); Strg+Z nimmt es zurück",
                     lambda: app.link_selected_to_bone(cur.id))
        imgui.same_line()
        self._button("Lösen", blocker is None, "unlink", 0,
                     blocker or "Die gewählten Objekte folgen keinem Knochen mehr (nur in der Ruhe-Pose)",
                     app.unlink_selected)

    def _name(self, cur: bm.BoneDetail) -> None:
        imgui, app = self.imgui, self.app
        key = (int(cur.id), "name")
        imgui.set_next_item_width(190.0)
        changed, text = imgui.input_text("Name", self.buf.get(key, cur.name))
        self.layer._remember("bone_name", 0)
        if changed:
            self.buf[key] = text
        if imgui.is_item_deactivated_after_edit():
            app.rename_bone(cur.id, self.buf.pop(key, text))
            self.layer.last_note = app.status_message
        elif imgui.is_item_deactivated():
            self.buf.pop(key, None)  # Esc: verworfen

    def _parent(self, st: bm.BonePanelState, cur: bm.BoneDetail) -> None:
        imgui, app = self.imgui, self.app
        imgui.set_next_item_width(190.0)
        if imgui.begin_combo("Parent", cur.parent_name or "(keiner, Wurzel)"):
            for pid, name in st.parent_choices:
                imgui.push_id("none" if pid is None else f"p{int(pid)}")
                if imgui.selectable(name, pid == cur.parent)[0] and pid != cur.parent:
                    bm.set_parent(app, cur.id, pid)
                    self.layer.last_note = app.status_message
                imgui.pop_id()
            imgui.end_combo()
        self.layer._remember("bone_parent", 0)

    def _vector(self, label: str, field: str, cur: bm.BoneDetail, value: tuple, commit) -> None:
        """Drei Zahlenfelder; eine Komponente gilt beim Verlassen ihres Felds, die anderen bleiben exakt."""
        imgui, app = self.imgui, self.app
        edits: dict = {}
        imgui.text(f"{label:<7}")
        for i, axis in enumerate(_AXES):
            imgui.same_line()
            key = (int(cur.id), field, i)
            imgui.set_next_item_width(_FIELD_WIDTH)
            changed, number = imgui.input_float(f"##{field}{axis}", self.buf.get(key, value[i]), 0.0, 0.0, "%.4f")
            self.layer._remember(f"bone_{field}", i)
            if changed:
                self.buf[key] = number
            if imgui.is_item_deactivated_after_edit():
                edits[i] = self.buf.pop(key, number)
            elif imgui.is_item_deactivated():
                self.buf.pop(key, None)
        if edits:
            commit(app, cur.id, value, edits)
            self.layer.last_note = app.status_message

    def _roll(self, cur: bm.BoneDetail) -> None:
        imgui, app = self.imgui, self.app
        key = (int(cur.id), "roll")
        imgui.set_next_item_width(_FIELD_WIDTH)
        changed, degrees = imgui.input_float("Roll (Grad)", self.buf.get(key, cur.roll_degrees), 0.0, 0.0, "%.2f")
        self.layer._remember("bone_roll", 0)
        if changed:
            self.buf[key] = degrees
        if imgui.is_item_deactivated_after_edit():
            bm.set_roll_degrees(app, cur.id, cur.roll_degrees, self.buf.pop(key, degrees))
            self.layer.last_note = app.status_message
        elif imgui.is_item_deactivated():
            self.buf.pop(key, None)

    # -- Skinning -----------------------------------------------------------------------------------------------

    def _skin(self, st: bm.BonePanelState, room_button: bool = True) -> None:
        imgui, app = self.imgui, self.app
        imgui.text_disabled("Skinning (aktueller Knochen)")
        enabled = st.can_weights
        points = f"{st.selected_points} Punkt{'e' if st.selected_points != 1 else ''}" + (" (Soft)" if st.soft_on else "")
        imgui.text("Füllen aus Auswahl")
        imgui.set_next_item_width(130.0)
        start = st.falloff_percent if self.falloff is None else self.falloff
        changed, value = imgui.slider_float("Breite %", start, 0.0, 200.0, "%.0f %%")
        self.layer._remember("bone_falloff", 0)
        if changed:
            self.falloff = value
        imgui.same_line()
        self._button("Anwenden", enabled and st.selected_points > 0, "falloff", 0,
                     f"Gewichte des aktuellen Knochens aus der Auswahl ({points}; eine Gruppe ist nur eine Art zu wählen),"
                     " Falloff in % des Mesh-Radius (ein Undo-Schritt)",
                     lambda: app.fill_weights_value(start))
        imgui.set_next_item_width(130.0)
        changed, self.weight = imgui.slider_float("Wert", self.weight, 0.0, 1.0, "%.2f")
        self.layer._remember("bone_weight", 0)
        imgui.same_line()
        self._button(f"Auf Auswahl ({points})", enabled and st.selected_points > 0, "weight", 0,
                     "Gewicht des aktuellen Knochens auf der Auswahl (1/2/3), mit Soft auf dem Soft-Feld; ein Undo-Schritt",
                     lambda: app.set_weight_value(self.weight))
        hint = ("Der rechte Knochen des Paars wird das Spiegelbild des linken (Punkte an der Naht teilen sich den Wert); "
                "ein Undo-Schritt, Symmetrie muss an sein")
        self._button("Gewichte spiegeln (L → R)", st.weights_mirror_blocker is None, "weights_mirror", 0,
                     st.weights_mirror_blocker or hint, lambda: bm.mirror_weights(app, False))
        imgui.same_line()
        self._button("Alle Paare", st.weights_mirror_all_blocker is None, "weights_mirror_all", 0,
                     st.weights_mirror_all_blocker or hint + "; hier für jedes L/R-Paar des Rigs",
                     lambda: bm.mirror_weights(app, True))
        changed, on = imgui.checkbox("Gewichtsansicht", st.weight_view)
        self.layer._remember("bone_weightview", 0)
        if changed:
            bm.toggle_weight_view(app)
            self.layer.last_note = app.status_message
        if not room_button:  # AD-030 §16: der Bereich „Skinning“ hat dafür einen eigenen Abschnitt
            return
        # AD-041 W-1: der Weight Room (Pinsel, Heatmap) - keine Taste, dieser Knopf und die SPACE-Zeile
        label = "Weight Room schließen" if st.weight_room_open else "Gewichte malen …"
        blocker = st.weight_room_blocker
        self._button(label, blocker is None, "weight_room", 0,
                     blocker or "Gewichte mit dem Pinsel malen: Heatmap des aktuellen Knochens, ein Undo-Schritt je Strich",
                     lambda: bm.open_weight_room(app))

    # -- AD-043 slice 3: Lider (`PROVISIONAL`; keine Taste) ---------------------------------------------------------

    def _lids(self, ls: bm.LidPanelState) -> None:
        """Die Lid-Regler (Ansichtswerte: kein Undo pro Ziehen, mit der Szene gespeichert; Strg+Klick = Zahl) und darunter
        „Einrichten“ je Auge (jeder Knopf ein Undo-Schritt)."""
        imgui, app = self.imgui, self.app
        opened = imgui.collapsing_header("Lider")  # startet zu: das übrige Panel bleibt, wie es war
        self.layer._remember("bone_lids", 0)
        if not opened:
            return
        self.lid_values(ls)
        if imgui.tree_node_ex("Einrichten##lids", imgui.TreeNodeFlags_.default_open):
            self.lid_setup(ls)
            imgui.tree_pop()
        self.layer._remember("bone_lids_setup", 0)

    def lid_values(self, ls: bm.LidPanelState) -> None:
        """Die Regler ohne Kopf und Einrichtung (auch der Abschnitt „Lider“ der Bereiche, AD-030 §16)."""
        imgui, app = self.imgui, self.app
        if ls.posed:
            imgui.text_colored(imgui.ImVec4(1.0, 0.7, 0.3, 1.0), "Lider geschlossen = Pose (6 = Ruhe)")
            if imgui.is_item_hovered():
                imgui.set_tooltip("Verschieben und Topologie sind gesperrt wie in jeder Pose; 6 nimmt Pose und Lider "
                                  "zusammen weg und wieder her")
        if ls.followers:  # AD-045 §6: nur Anzeige
            imgui.text_disabled(ls.followers)
        imgui.begin_disabled(ls.value_busy is not None)
        for slider in ls.sliders:
            self._lid_slider(slider, ls.busy)
        imgui.end_disabled()
        self._button("Lider auf 0", ls.any_value and ls.value_busy is None, "lids_zero", 0,
                     ls.value_busy or "Alle Lid-Regler auf 0 (Ansichtswerte, kein Undo-Schritt)", lambda: bm.lids_to_zero(app))

    def lid_setup(self, ls: bm.LidPanelState) -> None:
        for row in ls.eyes:
            self.imgui.push_id(f"lid{int(row.eye)}")
            self._lid_eye(ls, row)
            self.imgui.pop_id()
        self._lid_new_eye(ls)

    def _lid_slider(self, slider: bm.LidSlider, busy: str | None) -> None:
        imgui, app = self.imgui, self.app
        eye, kind = slider.slot
        key = ("all" if eye is None else int(eye), kind)
        imgui.begin_disabled(busy is not None)  # a key is a History step: locked beside the Weight Room too
        pressed = key_diamond.draw(imgui, f"lidkey{key[0]}{kind}", slider.key_state)  # AD-046 §14.2
        imgui.end_disabled()
        if pressed:
            tm.channel_click(app, app.lid_channel(slider.slot), imgui.get_io().key_shift)
            self.layer.last_note = app.status_message
        self.layer._remember("bone_lid_key", key)
        imgui.same_line()
        imgui.set_next_item_width(160.0)
        changed, value = imgui.slider_int(f"{slider.label}##lid{key[0]}{kind}", slider.value, -100, 100, "%d %%",
                                          imgui.SliderFlags_.always_clamp)
        self.layer._remember("bone_lid_slider", key)
        if imgui.is_item_hovered():
            imgui.set_tooltip("Ziehen; Strg+Klick = Zahl eingeben. 100 % = die übernommene Stellung „geschlossen“, "
                              "negativ = weiter offen; Blinzeln + Seite + Lid addieren sich")
        if changed and value != slider.value:
            bm.set_lid(app, slider.slot, value, quiet=True)
        if imgui.is_item_deactivated_after_edit():
            bm.set_lid(app, slider.slot, app.lid_value(slider.slot))  # eine Statuszeile beim Loslassen
            self.layer.last_note = app.status_message

    def _lid_bone_combo(self, ls: bm.LidPanelState, row: bm.LidEyeRow, which: str) -> None:
        imgui, app = self.imgui, self.app
        current, name = (row.upper, row.upper_name) if which == "upper" else (row.lower, row.lower_name)
        imgui.set_next_item_width(190.0)
        label = "Oberlid" if which == "upper" else "Unterlid"
        if imgui.begin_combo(f"{label}##{which}", name or "(keins)"):
            for bid, bname in ((None, "(keins)"),) + tuple(c for c in ls.bone_choices if c[0] != row.eye):
                imgui.push_id("none" if bid is None else f"b{int(bid)}")
                picked = imgui.selectable(bname, bid == current)[0]
                self.layer._remember(f"bone_lid_{which}_choice", (int(row.eye), None if bid is None else int(bid)))
                if picked and bid != current:
                    bm.set_lid_bone(app, row, which, bid)
                    self.layer.last_note = app.status_message
                imgui.pop_id()
            imgui.end_combo()
        self.layer._remember(f"bone_lid_{which}", int(row.eye))

    def _lid_eye(self, ls: bm.LidPanelState, row: bm.LidEyeRow) -> None:
        imgui, app = self.imgui, self.app
        key = int(row.eye)
        imgui.text(f"Auge {row.side}: {row.eye_name}")
        self._lid_bone_combo(ls, row, "upper")
        self._lid_bone_combo(ls, row, "lower")
        self._button("Geschlossen übernehmen", row.capture_blocker is None, "lid_capture", key,
                     row.capture_blocker or "Die Handdrehung (E im Pose-Modus) beider Lidknochen wird die Stellung "
                     "„geschlossen“; das Bild bleibt, „Blinzeln“ des Auges steht danach auf 100 % (ein Undo-Schritt)",
                     lambda: app.capture_lid_closed(row.eye))
        imgui.same_line()
        imgui.text_disabled(row.captured_text)
        # AD-048 §13: je Lid „folgt hoch / runter“ (Einrichtung: Vorschau beim Ziehen, ein Undo-Schritt beim Loslassen)
        for side, bone, word in (("upper", row.upper, "Oberlid"), ("lower", row.lower, "Unterlid")):
            if bone is None:
                continue
            values = bm.follow_percent(row, side)
            for index, label in bm.FOLLOW_SLIDERS:
                self._lid_follow_slider(ls, row, side, index, f"{word} {label}", values[index])
        self._button(row.mirror_label, row.mirror_blocker is None, "lid_mirror", key,
                     row.mirror_blocker or "Die Einrichtung über die L/R-Knochenpaare auf die Gegenseite (einmalig; "
                     "danach eigenständig; ein Undo-Schritt)",
                     lambda: app.mirror_lid_control(row.eye))
        imgui.same_line()
        self._button("Lider entfernen", ls.busy is None, "lid_clear", key,
                     ls.busy or "Die Lid-Einrichtung dieses Auges entfernen (Knochen und Gewichte bleiben; ein Undo-Schritt)",
                     lambda: app.clear_lid_control(row.eye))
        for bone, name in row.manual:
            imgui.text_colored(imgui.ImVec4(1.0, 0.7, 0.3, 1.0), f"Handdrehung aktiv: {name}")
            if imgui.is_item_hovered():
                imgui.set_tooltip("Die Handdrehung (Pose) dieses Lidknochens kommt zu jedem Blinzeln dazu")
            imgui.same_line()
            self._button(f"Zurücksetzen##{int(bone)}", ls.busy is None, "lid_manual_reset", int(bone),
                         ls.busy or "Die Handdrehung dieses Lidknochens auf Ruhe (wie „Reset bone“)",
                         lambda bone=bone: app.reset_bone_pose(bone), small=True)
        if row.warnings:
            imgui.push_text_wrap_pos(imgui.get_font_size() * 24.0)
            for text in row.warnings:
                imgui.text_colored(imgui.ImVec4(1.0, 0.55, 0.35, 1.0), text)
            imgui.pop_text_wrap_pos()
        imgui.separator()

    def _lid_follow_slider(self, ls: bm.LidPanelState, row: bm.LidEyeRow, side: str, index: int, label: str,
                           value: int) -> None:
        imgui, app = self.imgui, self.app
        key = (int(row.eye), side, index)
        imgui.begin_disabled(ls.busy is not None)
        imgui.set_next_item_width(160.0)
        shown = self.follow_drag.get(key, value)
        changed, new = imgui.slider_int(f"{label}##follow{side}{index}", shown, 0, 100, "%d %%",
                                        imgui.SliderFlags_.always_clamp)
        imgui.end_disabled()
        self.layer._remember("bone_lid_follow", key)
        if imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
            imgui.set_tooltip(ls.busy or "Wie weit das Lid dem Blick hoch / runter folgt (Anteil des Augenwinkels). Wirkt, "
                              "solange der Blick die Augenknochen dreht (Fester Punkt, Animation oder in einer Pose); "
                              "Blinzeln gewinnt: bei 100 % ist das Lid genau zu. Vorschau beim Ziehen, ein Undo-Schritt "
                              "beim Loslassen")
        if changed and new != shown:
            self.follow_drag[key] = new
            bm.preview_lid_follow(app, row, side, index, new)
        if imgui.is_item_deactivated() and key in self.follow_drag:
            final = self.follow_drag.pop(key)
            bm.commit_lid_follow(app, row, side, index, final)
            self.layer.last_note = app.status_message

    def _lid_new_eye(self, ls: bm.LidPanelState) -> None:
        imgui, app = self.imgui, self.app
        imgui.set_next_item_width(190.0)
        imgui.begin_disabled(ls.busy is not None)
        if imgui.begin_combo("Augenknochen##lid_new", "Auge hinzufügen …"):
            for bid, bname in ls.eye_choices:
                imgui.push_id(f"e{int(bid)}")
                picked = imgui.selectable(bname, False)[0]
                self.layer._remember("bone_lid_new_eye_choice", int(bid))
                if picked:
                    bm.add_lid_eye(app, bid)
                    self.layer.last_note = app.status_message
                imgui.pop_id()
            imgui.end_combo()
        imgui.end_disabled()
        self.layer._remember("bone_lid_new_eye", 0)
        if imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
            imgui.set_tooltip(ls.busy or "Ein Augenknochen bekommt eine Lid-Einrichtung; Ober- und Unterlid danach wählen "
                              "(ihr Kopf muss auf dem Kopf des Augenknochens liegen)")

    # -- AD-044 slice 3: Kiefer (`PROVISIONAL`; keine Taste) --------------------------------------------------------

    def _jaw(self, js: bm.JawPanelState) -> None:
        """Je Kiefer der Regler „Öffnen“ (Ansichtswert: kein Undo pro Ziehen, mit der Szene gespeichert; Strg+Klick =
        Zahl), „Kiefer auf 0“ und darunter „Einrichten“ (jeder Knopf ein Undo-Schritt)."""
        imgui, app = self.imgui, self.app
        opened = imgui.collapsing_header("Kiefer")  # startet zu, wie „Lider“
        self.layer._remember("bone_jaw", 0)
        if not opened:
            return
        self.jaw_values(js)
        if imgui.tree_node_ex("Einrichten##jaw", imgui.TreeNodeFlags_.default_open):
            self.jaw_setup(js)
            imgui.tree_pop()
        self.layer._remember("bone_jaw_setup", 0)

    def jaw_values(self, js: bm.JawPanelState) -> None:
        """Der Regler ohne Kopf und Einrichtung (auch der Abschnitt „Kiefer“ der Bereiche, AD-030 §16)."""
        imgui, app = self.imgui, self.app
        if js.posed:
            imgui.text_colored(imgui.ImVec4(1.0, 0.7, 0.3, 1.0), "Kiefer offen = Pose (6 = Ruhe)")
            if imgui.is_item_hovered():
                imgui.set_tooltip("Verschieben und Topologie sind gesperrt wie in jeder Pose; 6 nimmt Pose, Lider und "
                                  "Kiefer zusammen weg und wieder her")
        if not js.jaws:
            imgui.text_disabled("Noch kein Kiefer: unter „Einrichten“ den Kieferknochen wählen")
        if js.followers:  # AD-045 §6: nur Anzeige
            imgui.text_disabled(js.followers)
        imgui.begin_disabled(js.value_busy is not None)
        for row in js.jaws:
            self._jaw_slider(row, len(js.jaws) > 1, js.busy)
        imgui.end_disabled()
        self._button("Kiefer auf 0", js.any_value and js.value_busy is None, "jaw_zero", 0,
                     js.value_busy or "„Öffnen“ auf 0 (Ansichtswert, kein Undo-Schritt)", lambda: bm.jaw_to_zero(app))

    def jaw_setup(self, js: bm.JawPanelState) -> None:
        for row in js.jaws:
            self.imgui.push_id(f"jaw{int(row.bone)}")
            self._jaw_setup(js, row)
            self.imgui.pop_id()
        self._jaw_new(js)

    def _jaw_slider(self, row: bm.JawRow, named: bool, busy: str | None) -> None:
        imgui, app = self.imgui, self.app
        key = int(row.bone)
        imgui.begin_disabled(busy is not None)  # a key is a History step: locked beside the Weight Room too
        self._jaw_key(row)
        imgui.end_disabled()
        imgui.same_line()
        imgui.set_next_item_width(160.0)
        label = f"Öffnen {row.name}" if named else "Öffnen"
        changed, value = imgui.slider_int(f"{label}##jaw{key}", row.value, 0, 100, "%d %%",
                                          imgui.SliderFlags_.always_clamp)
        self.layer._remember("bone_jaw_slider", key)
        if imgui.is_item_hovered():
            imgui.set_tooltip("Ziehen; Strg+Klick = Zahl eingeben. 100 % = die übernommene Stellung „offen“; Drehen und "
                              "Gleiten laufen gleichzeitig (Gleit-Verlauf)" if row.captured else
                              "Noch nicht übernommen: der Regler bewegt erst etwas nach „Offen übernehmen“")
        if changed and value != row.value:
            bm.set_jaw(app, row.bone, value, quiet=True)
        if imgui.is_item_deactivated_after_edit():
            bm.set_jaw(app, row.bone, app.jaw_value(row.bone))  # eine Statuszeile beim Loslassen
            self.layer.last_note = app.status_message

    def _jaw_key(self, row: bm.JawRow) -> None:
        """AD-046 §12.3: der Key-Diamant links von „Öffnen“ (◆ Key hier, ◇ animiert, orange = von Hand geändert, rot =
        tot); Klick = Key setzen, Shift+Klick = Key bei diesem Bild löschen (je ein Undo-Schritt)."""
        imgui, app = self.imgui, self.app
        key = int(row.bone)
        pressed = key_diamond.draw(imgui, f"jawkey{key}", row.key_state)
        self.layer._remember("bone_jaw_key", key)
        if pressed:
            tm.key_click(app, row.bone, imgui.get_io().key_shift)
            self.layer.last_note = app.status_message

    def _jaw_setup(self, js: bm.JawPanelState, row: bm.JawRow) -> None:
        imgui, app = self.imgui, self.app
        key = int(row.bone)
        imgui.text(f"Kiefer: {row.name}")
        self._button("Offen übernehmen", row.capture_blocker is None, "jaw_capture", key,
                     row.capture_blocker or "Die Handdrehung und das Gleiten (E / W im Pose-Modus) des Kiefers werden die "
                     "Stellung „offen“; das Bild bleibt, „Öffnen“ steht danach auf 100 % (ein Undo-Schritt)",
                     lambda: app.capture_jaw_open(row.bone))
        imgui.same_line()
        imgui.text_disabled(row.captured_text)
        # „Gleit-Verlauf“: beim Ziehen nur die Vorschau, beim Loslassen ein Undo-Schritt
        imgui.begin_disabled(js.busy is not None)
        imgui.set_next_item_width(160.0)
        shown = self.curve_drag.get(key, row.shown_curve)
        changed, value = imgui.slider_int("Gleit-Verlauf##jaw", shown, 0, 100, "%d", imgui.SliderFlags_.always_clamp)
        imgui.end_disabled()
        self.layer._remember("bone_jaw_curve", key)
        if imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
            imgui.set_tooltip(js.busy or "0 = der Kiefer gleitet gleichmäßig mit; 100 = anfangs fast nur Drehen, gegen Ende "
                              "mehr Gleiten; 100 % „Öffnen“ bleibt die übernommene Stellung. Vorschau beim Ziehen, "
                              "ein Undo-Schritt beim Loslassen")
        if changed and value != shown:
            self.curve_drag[key] = value
            bm.preview_jaw_curve(app, row.bone, value)
        if imgui.is_item_deactivated():
            final = self.curve_drag.pop(key, value)
            bm.commit_jaw_curve(app, row.bone, final)
            self.layer.last_note = app.status_message
        self._button("Entfernen", js.busy is None, "jaw_clear", key,
                     js.busy or "Die Kiefer-Einrichtung entfernen (Knochen und Gewichte bleiben; ein Undo-Schritt)",
                     lambda: app.clear_jaw_control(row.bone))
        if row.manual:
            imgui.text_colored(imgui.ImVec4(1.0, 0.7, 0.3, 1.0), f"Handdrehung aktiv: {row.name}")
            if imgui.is_item_hovered():
                imgui.set_tooltip("Die Handdrehung / das Gleiten (Pose) des Kiefers kommt zu „Öffnen“ dazu")
            imgui.same_line()
            self._button(f"Zurücksetzen##jaw{key}", js.busy is None, "jaw_manual_reset", key,
                         js.busy or "Die Handdrehung des Kiefers auf Ruhe (wie „Reset bone“)",
                         lambda: app.reset_bone_pose(row.bone), small=True)
        if row.warnings:
            imgui.push_text_wrap_pos(imgui.get_font_size() * 24.0)
            for text in row.warnings:
                imgui.text_colored(imgui.ImVec4(1.0, 0.55, 0.35, 1.0), text)
            imgui.pop_text_wrap_pos()
        imgui.separator()

    def _jaw_new(self, js: bm.JawPanelState) -> None:
        imgui, app = self.imgui, self.app
        imgui.set_next_item_width(190.0)
        imgui.begin_disabled(js.busy is not None)
        if imgui.begin_combo("Kieferknochen##jaw_new", "Kiefer wählen …"):
            for bid, bname in js.bone_choices:
                imgui.push_id(f"j{int(bid)}")
                picked = imgui.selectable(bname, False)[0]
                self.layer._remember("bone_jaw_new_choice", int(bid))
                if picked:
                    app.assign_jaw_bone(bid)
                    self.layer.last_note = app.status_message
                imgui.pop_id()
            imgui.end_combo()
        imgui.end_disabled()
        self.layer._remember("bone_jaw_new", 0)
        if imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
            imgui.set_tooltip(js.busy or "Ein Knochen wird der Kiefer (z. B. „Kiefer“); dann im Pose-Modus öffnen (E um X, "
                              "W nach vorn-unten) und „Offen übernehmen“")

    def _button(self, label: str, enabled: bool, kind: str, key, hint, action, small: bool = False) -> None:
        imgui = self.imgui
        imgui.begin_disabled(not enabled)
        pressed = imgui.small_button(label) if small else imgui.button(label)
        imgui.end_disabled()
        self.layer._remember(f"bone_{kind}", key)
        if hint and imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
            imgui.set_tooltip(hint)
        if pressed and enabled:
            action()
            self.layer.last_note = self.app.status_message
