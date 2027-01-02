"""Das Morph-Panel (AD-030 §13, Manu 2026-11-07): die Morph-Ziele des Edit-Objekts mit einem Regler pro Ziel.

Zwei Zeilen je Ziel, nach Gesichtsregion gruppiert, mit Suchfeld (AD-030 §17): Name (Klick = aktuell wie Shift+N; Doppelklick = Umbenennen im Textfeld des Layers), Regler -100..200 % (Ziehen =
Gewicht live, Strg+Klick = Zahl tippen, geklemmt), `S` = Solo, „Bearbeiten“ = Tab für dieses Ziel („Zurück“ in der Ansicht). Oben
„+ Neues Ziel“, „Aus OBJ ...“ (Datei-Browser; die Datei ist dieses Mesh verformt), „Alle 0 %“ und „In Basis backen“ (Mischung wird Ruheform, Regler auf 0; Manu 2026-11-16), darunter „Auswahl auf Basis“ (nur in
der Bearbeitungsansicht) und „Auswahl abspalten“ (Teil des aktuellen Ziels in ein neues Ziel; Manu 2026-12-03), unten „Löschen“ für das aktuelle Ziel. Ohne Ziele nur „+ Neues Ziel“. Jeder Knopf ruft
denselben `Application`-Weg wie die Taste, mit denselben Ablehnungen; das Panel hält keinen Dokumentzustand.
"""

from __future__ import annotations

from mirai.morph_targets import MAX_WEIGHT, MIN_WEIGHT

from . import key_diamond
from . import morph_model as mm
from . import timeline_model as tm
from .capture_model import latin1
from .file_browser_model import ALL_FILTER, OBJ_FILTER

_CURRENT = (1.0, 0.8, 0.43, 1.0)  # wie das Edit-Objekt im Outliner
_PLAIN = (0.88, 0.9, 0.94, 1.0)
_SLIDER_WIDTH = 130.0
_INDENT = 14.0  # die zweite Zeile eines Ziels: Diamant, Regler, Ausdruck
_SOURCE_WIDTH = 190.0  # a target's name must be readable in „Folgt:“ / „und:“
#: in der Reihenfolge von `morph_drivers.COMBINE_WORDS`
_COMBINE_HINTS = ("Beide Stärken malgenommen: 50 % und 50 % ergeben 25 % (setzt sanft ein)",
                  "Die schwächere der beiden zählt: 50 % und 50 % ergeben 50 % (setzt früher ein)")


class MorphPanel:
    def __init__(self, imgui, app, layer) -> None:
        """`layer` (`ImguiLayer`): sein Textfeld zum Umbenennen (`_name_cell`, ein aktives Feld für alle Panels) und
        `_remember` (Rechtecke für Tests)."""
        self.imgui, self.app, self.layer = imgui, app, layer
        self.search = ""

    def draw_weights(self) -> None:
        """Nur Regler, Diamanten und „Alle 0 %“ (Abschnitt „Morph-Gewichte“ der Bereiche, AD-030 §16)."""
        st = mm.state(self.app)
        if not st.has_targets:
            self.imgui.text_disabled("Keine Morph-Ziele (Strg+N)")
            return
        self._button("Alle 0 %", True, "zero", 0, None, self.app.zero_morph_weights)
        self._table(st)

    def draw_follow(self) -> None:
        """Ziel wählen und „Folgt:“ (Abschnitt „Korrekturen“ der Bereiche, AD-030 §16)."""
        imgui, app = self.imgui, self.app
        st = mm.state(app)
        current = st.current
        if current is None:
            imgui.text_disabled("Keine Morph-Ziele (Strg+N)")
            return
        if imgui.begin_combo("Ziel", current.name):
            for row in st.rows:
                if imgui.selectable(f"{row.name}##{row.lid}", row.current)[0]:
                    app.select_morph_target(row.lid)
            imgui.end_combo()
        self._follow(st, current)

    def draw(self, rows: bool = True, follow: bool = True) -> None:
        """Das ganze Panel; `rows` / `follow` lassen weg, was ein anderer Abschnitt der Bereiche zeigt (AD-030 §16)."""
        imgui, app = self.imgui, self.app
        st = mm.state(app)
        imgui.text_disabled(st.header)
        self._button("+ Neues Ziel", st.can_create, "new", 0, "nur an der Basis (Tab)" if st.view_open else None,
                     app.create_morph_target)
        imgui.same_line()
        self._button("Aus OBJ ...", st.can_import, "import", 0,
                     "nur an der Basis (Tab)" if st.view_open else
                     "Eine OBJ-Datei als neues Ziel: dasselbe Mesh verformt (gleiche Punkte, gleiche Reihenfolge; Strg+Z)",
                     self.browse_obj)
        if not st.has_targets:
            imgui.text_disabled("Keine Morph-Ziele (Strg+N)")
            return
        imgui.same_line()
        self._button("Alle 0 %", True, "zero", 0, None, app.zero_morph_weights)
        imgui.same_line()
        self._button("In Basis backen", st.can_bake, "bake", 0,
                     "nur an der Basis (Tab)" if st.view_open else
                     "Sichtbare Mischung wird die neue Ruheform, Regler auf 0 (Strg+Z holt beides zurück)",
                     app.bake_morph_mix)
        self._button("Auswahl auf Basis", st.can_reset, "reset", 0,
                     "Ziel daneben bearbeiten (Tab), Punkte wählen: sie gehen zurück in die Ruheform (Soft-Abfall; Maske schützt)"
                     if not st.view_open else
                     "Gewählte Punkte zurück in die Ruheform (Soft-Abfall; maskierte Punkte bleiben; Strg+Z)",
                     app.reset_morph_selection)
        imgui.same_line()
        self._button("Auswahl abspalten", st.can_split, "split", 0,
                     "Gewählte Punkte des aktuellen Ziels wandern in ein neues Ziel (Soft-Abfall; Maske schützt; Strg+Z)",
                     app.split_morph_selection)
        imgui.separator()
        if rows:
            self._table(st)
        imgui.separator()
        current = st.current
        if follow and current is not None:
            self._follow(st, current)
        if current is not None:
            self._button(f"Löschen {current.name!r}", st.can_lifecycle, "delete", 0,
                         "nur an der Basis (Tab)" if st.view_open else None,
                         lambda: app.delete_morph_target(current.lid))
            imgui.same_line()
        imgui.text_disabled(st.count_text)

    def _table(self, st: mm.MorphPanelState) -> None:
        """Die Ziele nach Gesichtsregion, ab `SEARCH_FROM` Zielen mit Suchfeld."""
        imgui = self.imgui
        if len(st.rows) >= mm.SEARCH_FROM:
            imgui.set_next_item_width(_SLIDER_WIDTH + 40.0)
            _changed, self.search = imgui.input_text_with_hint("##morph_search", "Suchen ...", self.search)
            self.layer._remember("morph_search", 0)
            if self.search:
                imgui.same_line()
                if imgui.small_button("x##morph_search"):
                    self.search = ""
        else:
            self.search = ""
        found = mm.groups(st.rows, self.search)
        if not found:
            imgui.text_disabled("Kein Ziel passt zur Suche")
        for key, title, rows in found:
            if len(found) == 1 and key == mm.OWN:  # nur eigene Ziele: keine Überschrift nötig
                opened = True
            else:
                imgui.set_next_item_open(True, imgui.Cond_.once)
                flags = imgui.TreeNodeFlags_.no_tree_push_on_open | imgui.TreeNodeFlags_.span_avail_width
                opened = imgui.tree_node_ex(f"{title} ({len(rows)})###region_{key}", flags)
                self.layer._remember("morph_region", key)
            if opened:
                for row in rows:
                    self._row(row, st)

    def _follow(self, st: mm.MorphPanelState, current: mm.MorphRow) -> None:
        """AD-045 §6: „Folgt:“ des aktuellen Ziels - „—“ oder eine Quelle (Kiefer Öffnen, Ober- / Unterlid, Blick, ein
        anderes Ziel). AD-053 §5.5: darunter „und:“ für eine zweite Quelle, dann die Regel und die Rechnung jetzt. Jede
        Wahl ist ein Undo-Schritt, nur an der Basis."""
        imgui = self.imgui
        if st.follow_refusal is not None:
            why = st.follow_refusal
        else:
            why = None if st.can_lifecycle else "nur an der Basis (Tab)"
        self._source_combo("Folgt:", "follow", st.follow_options, st.current_follow, current, why,
                           current.follows or "Das Gewicht folgt einem Lid, dem Kiefer, dem Blick oder einem anderen Ziel "
                           "(Korrektur-Target; Strg+Z)")
        if not st.second_options:
            return
        self._source_combo("und:", "second", st.second_options, st.current_second, current, why,
                           "Zweite Quelle: die Korrektur wirkt nur, wenn beide Bewegungen da sind (Strg+Z)")
        if not st.combine_options:
            return
        imgui.begin_disabled(why is not None)
        for i, (word, link) in enumerate(st.combine_options):
            if i:
                imgui.same_line()
            if imgui.radio_button(word, word == st.current_combine) and word != st.current_combine:
                self._link(link, current.lid)
            self.layer._remember("morph_combine", word)
            if imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
                imgui.set_tooltip(latin1(why or _COMBINE_HINTS[i]))
        imgui.end_disabled()
        if st.combination is not None:
            imgui.text_disabled(st.combination)
            if imgui.is_item_hovered():
                imgui.set_tooltip("Zum Formen beide Quellen auf 100 % stellen: die Ansicht (Tab) zeigt das Ziel immer voll")

    def _source_combo(self, text: str, kind: str, options, shown: str, current: mm.MorphRow, why, hint: str) -> None:
        imgui = self.imgui
        imgui.align_text_to_frame_padding()
        imgui.text(text)
        imgui.same_line(imgui.calc_text_size("Folgt:").x + 2 * imgui.get_style().item_spacing.x)
        imgui.set_next_item_width(_SOURCE_WIDTH)
        imgui.begin_disabled(why is not None)
        if imgui.begin_combo(f"##{kind}", latin1(shown), imgui.ComboFlags_.height_large):
            for i, (label, link) in enumerate(options):
                picked = imgui.selectable(f"{latin1(label)}##{i}", label == shown)[0]
                self.layer._remember(f"morph_{kind}_option", label)
                if picked and label != shown:
                    self._link(link, current.lid)
            imgui.end_combo()
        imgui.end_disabled()
        self.layer._remember(f"morph_{kind}", current.lid)
        if imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
            imgui.set_tooltip(latin1(why or hint))

    def _link(self, link, lid) -> None:
        self.app.set_morph_driver(link, lid)
        self.layer.last_note = self.app.status_message

    def browse_obj(self) -> None:
        """„Aus OBJ ...“: der Datei-Browser (`gui.file_browser`); die Wahl wird ein Ziel (ein Undo-Schritt)."""
        menus = getattr(self.layer, "menus", None)
        if menus is None:
            self.app.set_status("Datei-Browser: nicht verfügbar")
            return
        menus.browser.request("mesh", "Morph-Ziel aus OBJ", (OBJ_FILTER, ALL_FILTER), self._import_picked)

    def _import_picked(self, path) -> None:
        self.app.import_morph_target(path)
        self.layer.last_note = self.app.status_message

    def _row(self, row: mm.MorphRow, st: mm.MorphPanelState) -> None:
        imgui, app, layer = self.imgui, self.app, self.layer
        imgui.push_id(f"m{row.lid}")
        edit_label = "Zurück" if row.editing else "Bearbeiten"
        gap, pad = imgui.get_style().item_spacing.x, 2 * imgui.get_style().frame_padding.x
        buttons = imgui.calc_text_size("S").x + imgui.calc_text_size("Bearbeiten").x + 2 * pad + 2 * gap
        name_width = max(60.0, imgui.get_content_region_avail().x - buttons)
        color = imgui.ImVec4(*(_CURRENT if row.current else _PLAIN))
        label = ("> " if row.current else "  ") + latin1(row.name)
        if st.can_lifecycle:
            action = layer._name_cell(("m", row.lid), label, row.name, row.current, color, name_width)
        else:  # in der Ansicht kein Umbenennen (Basis only): nur Klick
            imgui.push_style_color(imgui.Col_.text, color)
            clicked, _ = imgui.selectable(label, row.current, imgui.SelectableFlags_.allow_overlap,
                                          imgui.ImVec2(name_width, 0))
            imgui.pop_style_color()
            action = "click" if clicked else None
        layer._remember("morph_name", row.lid)
        if action == "click":
            app.select_morph_target(row.lid)
        elif isinstance(action, tuple):
            app.rename_morph_target(action[1], row.lid)
        imgui.same_line()
        if row.solo:
            imgui.push_style_color(imgui.Col_.button, imgui.ImVec4(0.75, 0.55, 0.15, 1.0))
        if imgui.small_button("S"):
            app.solo_morph_target(row.lid)
        if row.solo:
            imgui.pop_style_color()
        layer._remember("morph_solo", row.lid)
        imgui.set_item_tooltip("Solo: nur dieses Ziel zeigen (nochmal: Gewichte wie vorher)")
        imgui.same_line()
        if row.editing:
            self._button(edit_label, True, "edit", row.lid, "zurück zur Basis (Tab)", app.leave_morph_target, small=True)
        else:
            def edit() -> None:
                app.select_morph_target(row.lid)
                app.edit_morph_target()

            if st.view_open:
                hint = "in der Ansicht wechselt ein Klick auf den Namen das Ziel"
            elif not st.can_edit:
                hint = "aus 1/2/3 (Punkte/Kanten/Flächen)"
            else:
                hint = "daneben bearbeiten (Tab)"
            self._button(edit_label, st.can_edit and not st.view_open, "edit", row.lid, hint, edit, small=True)
        imgui.indent(_INDENT)
        # AD-045 §6 (K4): ein gesteuertes Gewicht folgt nur - Diamant und Regler ausgegraut, der Tooltip nennt die Quelle
        imgui.begin_disabled(row.driven)
        if key_diamond.draw(imgui, "wkey", row.key_state):  # AD-046 §14.2: Gewicht der Basis keyen
            tm.channel_click(app, app.morph_channel(row.lid), imgui.get_io().key_shift)
            layer.last_note = app.status_message
        layer._remember("morph_key", row.lid)
        imgui.same_line()
        imgui.set_next_item_width(_SLIDER_WIDTH)
        changed, value = imgui.slider_int("##w", row.weight, MIN_WEIGHT, MAX_WEIGHT,
                                          "folgt %d %%" if row.driven else "%d %%", imgui.SliderFlags_.always_clamp)
        imgui.end_disabled()
        layer._remember("morph_weight", row.lid)
        if row.follows and imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
            imgui.set_tooltip(latin1(f"{row.follows} - der Regler folgt nur („Folgt: —“ löst)"))
        if row.driven:
            changed = False
        if changed and value != row.weight:
            app.set_morph_weight(value, row.lid, quiet=True)
        if not row.driven and imgui.is_item_deactivated_after_edit():
            app.set_morph_weight(app_weight(app, row.lid), row.lid)  # eine Statuszeile beim Loslassen
        if row.expression is not None:
            imgui.same_line()
            imgui.text_disabled(fit(imgui, row.expression, imgui.get_content_region_avail().x))
            imgui.set_item_tooltip(f"Ausdruck der Aufnahme: {row.expression}")
        imgui.unindent(_INDENT)
        imgui.pop_id()

    def _button(self, label: str, enabled: bool, kind: str, key, hint, action, small: bool = False) -> None:
        imgui = self.imgui
        imgui.begin_disabled(not enabled)
        pressed = imgui.small_button(label) if small else imgui.button(label)
        imgui.end_disabled()
        self.layer._remember(f"morph_{kind}", key)
        if hint and imgui.is_item_hovered(imgui.HoveredFlags_.allow_when_disabled):
            imgui.set_tooltip(hint)
        if pressed and enabled:
            action()
            self.layer.last_note = self.app.status_message


def fit(imgui, text: str, width: float) -> str:
    """`text`, mit „...“ gekürzt, wenn es breiter als `width` ist (sonst bekäme die Zone einen Querbalken)."""
    if imgui.calc_text_size(text).x <= width:
        return text
    while text and imgui.calc_text_size(text + "...").x > width:
        text = text[:-1]
    return text + "..." if text else ""


def app_weight(app, lid) -> int:
    return next((w for l, _, w, _ in app.morph_target_rows() if l == lid), 0)
