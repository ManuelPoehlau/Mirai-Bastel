"""Menüleiste (Datei), SPACE-Menü und Namensdialoge als ImGui (AD-030 §12, Manu 2026-11-07, `PROVISIONAL`).

Die Logik bleibt in den Modulen `SceneFiles`, `ObjFiles` und den Application-Methoden; hier steht nur die Anzeige.
`Services` bündelt, was `main.py` zuverlässig hat (Dateien, OBJ, Beispielszenen, Add-Mesh), damit dieses Modul weder
pyglet noch `examples/` kennt.

    Datei:  Neu | Öffnen... (Datei-Browser, ganzes System) | Zuletzt geöffnete Dateien > (die letzten 10 Szenen/Meshes) |
            Speichern (Strg+S) | Speichern unter... | Importieren... (Datei-Browser, OBJ) | Exportieren...
    Mesh:   Attach | Attach – Look des Ziels übernehmen (AD-031 P2, O-13) | Detach | (Select Linked: Hinweis) (P3) |
            Weld… (P4) | Bridge (P5; alle ohne Taste)
    SPACE:  Add + > (Grundkörper, Basehead, Baseman) | Select Linked | Textur an/aus | UV-Prüfung an/aus (AD-037, nur mit
            UVs) | Paint Room öffnen / schließen (AD-037 Phase 2, nur mit UVs, kein Auge) | Gewichte malen / Weight Room
            schließen (AD-041 W-1, kein Auge) | Szene laden (Shift+Klick: als Referenz)

Attach fragt nach, bevor ungewichtete Punkte in ein gebundenes Mesh kommen (O-5): der Dialog nennt die Anzahl, erst
„Trotzdem anhängen“ ruft `Application.attach_objects(accept_unweighted=True)`.

Select Linked wirkt auf das Element unter dem Cursor (AD-031 P3). Über der Menüleiste gibt es keinen Hover mehr (der
Zeiger über einem Panel ruft `pointer_leave`, und auf dem Weg dorthin überquert er anderes), deshalb steht es im
Mesh-Menü nur als Hinweis; das SPACE-Menü öffnet am Cursor und merkt sich beim Öffnen das Element darunter
(`Application.linked_seed`), sein Eintrag wählt dessen Teil aus.

„Mesh > Weld…“ (AD-031 P4, Manu 2026-11-10: „Weld-Fenster passt so“) öffnet ein kleines Fenster: der Abstand als
Zahlenfeld in Weltkoordinaten (D10: immer sichtbar und änderbar, mit dem vorläufigen Startwert 0,001 × Diagonale), darunter
die Vorschau aus `Application.weld_plan` („n Gruppen, m Punkte“ oder der Grund der Ablehnung) und „Weld“ / „Abbrechen“.
Die Vorschau wird nur neu gerechnet, wenn sich der Abstand ändert (das Fenster ist modal: Auswahl und Mesh bleiben).

„Speichern“ einer neuen Szene (noch keine Datei) fragt wie „Speichern unter“ nach dem Namen. Während ein Popup offen
ist, gehört dem Layer die ganze Maus (`popup_open`): ein Klick daneben schließt es, und er erreicht den Viewport nicht.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from mirai.attach import LABEL as ATTACH_LABEL, OVERRIDE_LABEL, TAKE_LOOK_LABEL
from mirai.detach import LABEL as DETACH_LABEL, LINKED_LABEL
from mirai.topology.bridge import LABEL as BRIDGE_LABEL
from mirai.topology.weld import LABEL as WELD_LABEL

from . import brush_model, face_map_model, likeness_model, lookdev_model, paint_model, weight_model
from .file_browser import FileBrowser
from .file_browser_model import ALL_FILTER, OBJ_FILTER, SCENE_FILTER, LastDirs, RecentFiles

#: Mesh-Menü (AD-031 P2): Anzeigename -> `take_destination_look` (D1-Variante); die Namen stehen in `mirai.attach`, weil
#: die Statuszeile sie nennt.
ATTACH_ENTRIES = ((ATTACH_LABEL, False), (TAKE_LOOK_LABEL, True))
ATTACH_PROMPT = "Attach – ohne Gewichte"
#: Mesh-Menü (AD-031 P3): Select Linked braucht den Cursor über dem Teil - dort nur der Hinweis, wo es wirkt.
LINKED_HINT = "SPACE-Menü am Teil"
#: Mesh-Menü (AD-031 P4): der Eintrag öffnet das Weld-Fenster (Titel = Popup-Id).
WELD_ENTRY = f"{WELD_LABEL}…"
WELD_TITLE = WELD_LABEL
#: SPACE-Menü (AD-037 Phase 1a): die UV-Prüfung des Edit-Objekts an/aus (nur mit UVs; noch ohne Taste).
UV_CHECK_ENTRY = "UV-Prüfung"


def weld_preview(plan) -> str:
    """Die Vorschau im Weld-Fenster aus einem `WeldPlan`: was es verschmelzen würde, oder warum nicht."""
    if plan.refusal is not None:
        return plan.refusal
    text = f"{len(plan.groups)} Gruppen, {plan.points} Punkte"
    if plan.bowties:  # W5 (Manu 2026-11-10, „Change W5“): erlaubt, aber sichtbar
        text += f", {len(plan.bowties)} nur an einem Punkt verbunden"
    return text


def attach_request(app, take_look: bool) -> int | None:
    """Ein Attach aus dem Menü: läuft (oder meldet seine Ablehnung in der Statuszeile) und gibt None zurück - außer
    wenn allein ungewichtete Punkte in ein gebundenes Mesh es aufhalten (O-5): dann ändert sich nichts und die Anzahl
    kommt zurück, damit der Dialog sie vor der Bestätigung zeigt."""
    plan = app.attach_plan(take_destination_look=take_look)
    if plan.override_only:
        return plan.unweighted
    app.attach_objects(take_destination_look=take_look)
    return None


#: Anzeigename -> Registry-Asset der beiden Basis-Körper im Add-Menü (`examples/loaders/assets.py`).
BASE_MESHES = (("Basehead", "head_basemesh"), ("Baseman", "man_with_shoes_basemesh"))


@dataclass
class Services:
    files: object  # SceneFiles
    obj_files: object  # ObjFiles
    primitives: Callable[[], tuple[str, ...]]
    add_primitive: Callable[[str], bool]
    add_base: Callable[[str], bool]  # Registry-Asset als neues, bearbeitbares Objekt
    scenes: Callable[[], tuple[str, ...]]  # `cube` + Registry-Assets
    load_scene: Callable[[str], bool]
    add_reference: Callable[[str], bool]
    zbrush: object | None = None  # ZBrushBridge
    #: Ordner für das Gedächtnis des Datei-Browsers (zuletzt benutzte Ordner, zuletzt geöffnete Dateien); None: nur
    #: für diese Sitzung (Tests schreiben so nichts in den Benutzerordner)
    state_dir: Path | None = None


class Menus:
    def __init__(self, imgui, app, services: Services) -> None:
        self.imgui, self.app, self.sv = imgui, app, services
        self.popup_open = False
        self._request: str | None = None
        self._space_at = (0.0, 0.0)
        self.name_buf = ""
        self._focus = False
        self._close = False
        #: O-5: (take_look, Anzahl) des Attach, das auf die Bestätigung wartet
        self.attach_pending: tuple[bool, int] | None = None
        #: AD-031 P3: das Element unter dem Cursor, als SPACE das Menü öffnete (None: keines) - für Select Linked
        self.linked_seed = None
        #: AD-031 P4: der Abstand im Weld-Fenster (Welt) und der Plan dazu (die Vorschau)
        self.weld_threshold = 0.0
        self.weld_plan = None
        self._recent: RecentFiles | None = None
        self._browser: FileBrowser | None = None

    def _state_file(self, name: str) -> Path | None:
        state = self.sv.state_dir
        return None if state is None else state / name

    @property
    def recent(self) -> RecentFiles:
        """Zuletzt geöffnete Dateien (Datei-Menü); erst beim ersten Zugriff gelesen."""
        if self._recent is None:
            self._recent = RecentFiles(self._state_file("recent_files.json"))
        return self._recent

    @property
    def browser(self) -> FileBrowser:
        if self._browser is None:
            self._browser = FileBrowser(
                self.imgui,
                LastDirs(self._state_file("browser_dirs.json")),
                extra_places=(("Szenen", self.sv.files.directory), ("OBJ-Meshes", self.sv.obj_files.directory)),
            )
        return self._browser

    def close_all(self) -> None:
        self._close = True

    # -- Anforderungen (von Tasten und Menüpunkten; geöffnet wird im nächsten Frame an der richtigen Stelle) ------
    def open_space(self, x: float, y: float) -> None:
        """`x`, `y` in imgui-Koordinaten (oben links). Merkt sich das Element unter dem Cursor (Select Linked), bevor
        der Zeiger das Menü erreicht und der Hover verschwindet."""
        self._space_at, self._request = (x, y), "space"
        self.linked_seed = self.app.linked_seed()

    def select_linked(self) -> bool:
        """SPACE > Select Linked: der Teil des gemerkten Elements; ohne eines meldet `Application` die Ablehnung."""
        seed, self.linked_seed = self.linked_seed, None
        return self.app.select_linked(seed)

    def detach(self) -> bool:
        """Mesh > Detach: läuft, oder die Ablehnung steht in der Statuszeile (wie Attach: der Eintrag bleibt aktiv, damit
        der Grund sichtbar wird)."""
        return self.app.detach_faces()

    def bridge(self) -> bool:
        """Mesh > Bridge (AD-031 P5): läuft, oder die Ablehnung steht in der Statuszeile (wie Detach bleibt der Eintrag
        aktiv, damit der Grund sichtbar wird)."""
        return self.app.bridge_borders()

    def open_weld(self) -> None:
        """Mesh > Weld…: das Fenster im nächsten Frame, mit dem vorläufigen Startwert (D10) und seiner Vorschau. Ohne
        Startwert (das Mesh hat keine Ausdehnung) steht 0 im Feld, und die Vorschau bittet um eine Eingabe."""
        default = self.app.weld_default_threshold()
        self.set_weld_threshold(0.0 if default is None else default)
        self._focus, self._request = True, "weld"

    def set_weld_threshold(self, value: float) -> None:
        """Der Abstand im Feld; rechnet die Vorschau neu (read-only)."""
        self.weld_threshold = float(value)
        self.weld_plan = self.app.weld_plan(self.weld_threshold)

    def weld(self) -> bool:
        """„Weld“ im Fenster: mit dem Abstand im Feld; die Statuszeile nennt das Ergebnis oder die Ablehnung."""
        self.weld_plan = None
        return self.app.weld_vertices(self.weld_threshold)

    def open_scene_browser(self) -> None:
        """Datei > Öffnen...: der Datei-Browser für Szenen; er beginnt im zuletzt benutzten Ordner, sonst in `scenes/`."""
        self.browser.request("scene", "Szene öffnen", (SCENE_FILTER, ALL_FILTER), self.open_scene,
                             self.sv.files.directory)

    def open_import_browser(self) -> None:
        """Datei > Importieren...: der Datei-Browser für OBJ-Meshes."""
        self.browser.request("mesh", "Mesh importieren (OBJ)", (OBJ_FILTER, ALL_FILTER), self.import_mesh,
                             self.sv.obj_files.directory)

    def open_scene(self, path) -> bool:
        """Eine Szenendatei laden (Browser oder „Zuletzt geöffnet“); nur eine geladene Datei kommt in die Liste."""
        loaded = self.sv.files.load(path)
        if loaded:
            self.recent.add("scene", path)
        return loaded

    def import_mesh(self, path) -> bool:
        imported = self.sv.obj_files.import_file(path)
        if imported:
            self.recent.add("mesh", path)
        return imported

    def open_recent(self, kind: str, path) -> bool:
        return self.open_scene(path) if kind == "scene" else self.import_mesh(path)

    def save_as(self, name: str):
        """„Speichern unter“ aus dem Namensdialog: die gespeicherte Szene ist gleich wieder erreichbar."""
        path = self.sv.files.save_as(name)
        if path is not None:
            self.recent.add("scene", path)
        return path

    def open_save_as(self) -> None:
        self.name_buf, self._focus, self._request = self.sv.files.suggested_name(), True, "save_as"

    def open_export(self) -> None:
        self.name_buf, self._focus, self._request = self.sv.obj_files.suggested_name(), True, "export"

    def attach(self, take_look: bool) -> None:
        """Mesh > Attach (und das Outliner-Kontextmenü): sofort, oder der O-5-Dialog im nächsten Frame."""
        count = attach_request(self.app, take_look)
        if count is not None:
            self.attach_pending, self._request = (take_look, count), "attach_unweighted"

    def save(self) -> None:
        """Strg+S / Datei > Speichern: in die aktuelle Datei, bei einer neuen Szene mit Namensdialog."""
        if self.sv.files.current is None:
            self.open_save_as()
        else:
            self.sv.files.save()

    # -- Leiste ------------------------------------------------------------------------------------------------
    def bar(self) -> tuple[float, float, float, float]:
        """Die Menüleiste am oberen Rand; gibt ihr Rechteck (x, y, w, h) zurück."""
        imgui, sv = self.imgui, self.sv
        rect = (0.0, 0.0, 0.0, 0.0)
        if imgui.begin_main_menu_bar():
            if imgui.begin_menu("Datei"):
                if imgui.menu_item("Neu", "", False)[0]:
                    sv.files.new()
                if imgui.menu_item("Öffnen...", "", False)[0]:
                    self.open_scene_browser()
                self._recent_menu()
                if imgui.menu_item("Speichern", "Strg+S", False)[0]:
                    self.save()
                if imgui.menu_item("Speichern unter...", "", False)[0]:
                    self.open_save_as()
                imgui.separator()
                if imgui.menu_item("Importieren...", "", False)[0]:
                    self.open_import_browser()
                if imgui.menu_item("Exportieren...", "", False)[0]:
                    self.open_export()
                imgui.end_menu()
            if imgui.begin_menu("Mesh"):
                for label, take_look in ATTACH_ENTRIES:
                    if imgui.menu_item(label, "", False)[0]:
                        self.attach(take_look)
                imgui.separator()
                if imgui.menu_item(DETACH_LABEL, "", False)[0]:
                    self.detach()
                imgui.menu_item(LINKED_LABEL, LINKED_HINT, False, False)
                imgui.separator()
                if imgui.menu_item(WELD_ENTRY, "", False)[0]:
                    self.open_weld()
                if imgui.menu_item(BRIDGE_LABEL, "", False)[0]:
                    self.bridge()
                imgui.end_menu()
            size = imgui.get_window_size()
            rect = (0.0, 0.0, size.x, size.y)
            imgui.end_main_menu_bar()
        return rect

    def _recent_menu(self) -> None:
        """Datei > Zuletzt geöffnete Dateien: die letzten 10 Szenen und importierten Meshes, neueste zuerst; der Tooltip
        nennt den ganzen Pfad (zwei Dateien gleichen Namens aus verschiedenen Ordnern)."""
        imgui = self.imgui
        if not imgui.begin_menu("Zuletzt geöffnete Dateien"):
            return
        items = self.recent.items()
        for i, (kind, path) in enumerate(items):
            tag = "Szene" if kind == "scene" else "Mesh"
            if imgui.menu_item(f"{_stem(path)}  ({tag})##recent{i}", "", False)[0]:
                self.open_recent(kind, path)
            if imgui.is_item_hovered():
                imgui.set_tooltip(str(path))
        if not items:
            imgui.text_disabled("(noch keine)")
        imgui.end_menu()

    # -- Popups (nach allen Fenstern aufrufen) -------------------------------------------------------------------
    def popups(self) -> None:
        imgui = self.imgui
        request, self._request = self._request, None
        if self._close:
            self._close = False
            imgui.internal.close_popup_to_level(0, True)
        if request == "space":
            imgui.open_popup("##space")
        elif request == "save_as":
            imgui.open_popup("Speichern unter")
        elif request == "export":
            imgui.open_popup("OBJ exportieren")
        elif request == "attach_unweighted":
            imgui.open_popup(ATTACH_PROMPT)
        elif request == "weld":
            imgui.open_popup(WELD_TITLE)
        self._space()
        self._attach_prompt()
        self._weld_window()
        if self._browser is not None:
            self._browser.draw()
        files = self.sv.files
        self._name_dialog("Speichern unter", files.path_for, self.save_as)
        obj = self.sv.obj_files
        self._name_dialog("OBJ exportieren", obj.path_for, obj.export)
        self.popup_open = imgui.is_popup_open(
            "", imgui.PopupFlags_.any_popup_id | imgui.PopupFlags_.any_popup_level
        )

    def _space(self) -> None:
        imgui, sv, app = self.imgui, self.sv, self.app
        imgui.set_next_window_pos(imgui.ImVec2(*self._space_at), imgui.Cond_.appearing)
        if not imgui.begin_popup("##space"):
            return
        if imgui.begin_menu("Add +"):
            for name in sv.primitives():
                if imgui.menu_item(name, "", False)[0]:
                    sv.add_primitive(name)
            imgui.separator()
            for label, asset in BASE_MESHES:
                if imgui.menu_item(label, "", False)[0]:
                    sv.add_base(asset)
            imgui.end_menu()
        if imgui.menu_item(LINKED_LABEL, "", False)[0]:
            self.select_linked()
        shows_texture = any(obj.texture is not None for obj in app.scene.objects.values())
        if shows_texture:
            on = app.display.show_texture
            if imgui.menu_item("Textur anzeigen", "", on)[0]:
                app.toggle_texture_display()
        if app.scene.mesh.has_face_uvs() or app.uv_check_on:  # AD-037 Phase 1a: read-only, no key yet
            if imgui.menu_item(UV_CHECK_ENTRY, "", app.uv_check_on)[0]:
                app.toggle_uv_check()
        room = paint_model.menu_label(app)  # AD-037 Phase 2: the Paint Room (no key until Manu's "Taste passt")
        if room is not None and imgui.menu_item(room, "", app.paint_room_open)[0]:
            paint_model.toggle(app)
        room = weight_model.menu_label(app)  # AD-041 W-1: the Weight Room (no key)
        if room is not None and imgui.menu_item(room, "", app.weight_room_open)[0]:
            weight_model.toggle(app)
        room = face_map_model.menu_label(app)  # AD-051: the Face Mapping room (no key until „Taste passt“)
        if room is not None and imgui.menu_item(room, "", app.face_map_open)[0]:
            face_map_model.toggle(app)
        if imgui.menu_item(brush_model.menu_label(app), "", app.brush_mode_open)[0]:  # Brush Mode M1 (key Alt+B)
            brush_model.toggle(app)
        # AD-038: the LookDev room (no key, D-L9)
        if imgui.menu_item(lookdev_model.menu_label(app), "", app.lookdev_open)[0]:
            lookdev_model.toggle(app)
        camera_row = likeness_model.menu_label(app)  # AD-042 §8.3: the camera view (no key)
        if camera_row is not None and imgui.menu_item(camera_row, "", app.camera_view_open)[0]:
            app.toggle_camera_view()
        imgui.separator()
        imgui.text_disabled("Szene laden (Shift+Klick: als Referenz)")
        for name in sv.scenes():
            if imgui.menu_item(name, "", False)[0]:
                (sv.add_reference if imgui.get_io().key_shift else sv.load_scene)(name)
        imgui.end_popup()

    def _attach_prompt(self) -> None:
        """O-5: die Anzahl der Punkte ohne Skin-Gewichte vor der Bestätigung; „Trotzdem anhängen“ hängt sie ungewichtet
        an (es werden keine Gewichte erzeugt), Esc oder Abbrechen ändert nichts."""
        imgui = self.imgui
        center = imgui.get_main_viewport().get_center()
        imgui.set_next_window_pos(center, imgui.Cond_.appearing, imgui.ImVec2(0.5, 0.5))
        opened = imgui.begin_popup_modal(
            ATTACH_PROMPT, None, imgui.WindowFlags_.always_auto_resize | imgui.WindowFlags_.no_saved_settings
        )
        if not (opened[0] if isinstance(opened, tuple) else opened):
            return
        pending = self.attach_pending
        if pending is None:
            imgui.close_current_popup()
            imgui.end_popup()
            return
        take_look, count = pending
        imgui.text(f"{count} Punkte haben keine Skin-Gewichte.")
        imgui.text_disabled("Sie folgen dem Rig nicht; es werden keine Gewichte erzeugt.")
        if imgui.button(OVERRIDE_LABEL):
            self.attach_pending = None
            self.app.attach_objects(take_destination_look=take_look, accept_unweighted=True)
            imgui.close_current_popup()
        imgui.same_line()
        if imgui.button("Abbrechen") or imgui.is_key_pressed(imgui.Key.escape, False):
            self.attach_pending = None
            imgui.close_current_popup()
        imgui.end_popup()

    def _weld_window(self) -> None:
        """AD-031 P4: der Abstand (Welt, D10) als Zahlenfeld, die Vorschau, „Weld“ (aktiv nur ohne Ablehnung) und
        „Abbrechen“ / Esc."""
        imgui = self.imgui
        center = imgui.get_main_viewport().get_center()
        imgui.set_next_window_pos(center, imgui.Cond_.appearing, imgui.ImVec2(0.5, 0.5))
        opened = imgui.begin_popup_modal(
            WELD_TITLE, None, imgui.WindowFlags_.always_auto_resize | imgui.WindowFlags_.no_saved_settings
        )
        if not (opened[0] if isinstance(opened, tuple) else opened):
            return
        if self.weld_plan is None:
            self.set_weld_threshold(self.weld_threshold)
        if self._focus:
            imgui.set_keyboard_focus_here()
            self._focus = False
        imgui.text("Abstand (Welt)")
        imgui.set_next_item_width(180)
        changed, value = imgui.input_double("##weld_threshold", self.weld_threshold, 0.0, 0.0, "%.6g")
        if changed:
            self.set_weld_threshold(value)
        plan = self.weld_plan
        text = weld_preview(plan)
        if plan.refusal is None:
            imgui.text(text)
        else:
            imgui.text_colored(imgui.ImVec4(1.0, 0.8, 0.43, 1.0), text)
        imgui.text_disabled("Startwert: 0,001 × Diagonale (vorläufig)")
        imgui.begin_disabled(plan.refusal is not None)
        if imgui.button(WELD_LABEL):
            self.weld()
            imgui.close_current_popup()
        imgui.end_disabled()
        imgui.same_line()
        if imgui.button("Abbrechen") or imgui.is_key_pressed(imgui.Key.escape, False):
            self.weld_plan = None
            imgui.close_current_popup()
        imgui.end_popup()

    def _name_dialog(self, title: str, path_for, commit) -> None:
        """Der Namensdialog (Speichern unter, OBJ exportieren): Enter oder OK übernimmt, Esc oder Abbrechen schließt."""
        imgui = self.imgui
        center = imgui.get_main_viewport().get_center()
        imgui.set_next_window_pos(center, imgui.Cond_.appearing, imgui.ImVec2(0.5, 0.5))
        opened = imgui.begin_popup_modal(
            title, None, imgui.WindowFlags_.always_auto_resize | imgui.WindowFlags_.no_saved_settings
        )
        if not (opened[0] if isinstance(opened, tuple) else opened):
            return
        if self._focus:
            imgui.set_keyboard_focus_here()
            self._focus = False
        imgui.text("Name")
        imgui.set_next_item_width(260)
        entered, self.name_buf = imgui.input_text(
            "##name", self.name_buf, imgui.InputTextFlags_.enter_returns_true | imgui.InputTextFlags_.auto_select_all
        )
        path = path_for(self.name_buf)
        if path is None:
            imgui.text_colored(imgui.ImVec4(1.0, 0.8, 0.43, 1.0), "Name fehlt")
        else:
            note = f"{path.name} (existiert, wird überschrieben)" if path.exists() else path.name
            imgui.text_disabled(note)
        if (imgui.button("OK") or entered) and path is not None:
            commit(self.name_buf)
            imgui.close_current_popup()
        imgui.same_line()
        if imgui.button("Abbrechen") or imgui.is_key_pressed(imgui.Key.escape, False):
            imgui.close_current_popup()
        imgui.end_popup()


def _stem(path) -> str:
    name = path.name
    return name[: -len(".mirai.json")] if name.endswith(".mirai.json") else path.stem
