# AD-030 — GUI-Framework für Panels: Dear ImGui (imgui-bundle) auf pyglet

**Status:** DECIDED and IMPLEMENTED (Phase 1, Manu "Go" 2026-11-07): **Ja**, Dear ImGui (`imgui-bundle`) ist das Panel-Framework. Optik („schlicht, an die HUD
angepasst, ein-/ausklappbar“) und Aufwand für neue Panels passen; Python 3.12.10 erfüllt Bedingung §6.1. Phase 1 ist in `src/gui/` umgesetzt (§9); offen bleiben §6.5–§6.7
(Taste, HiDPI, Messung auf dem Referenz-PC); der Spike liegt in [`experiments/gui_framework_spike/`](../../experiments/gui_framework_spike/README.md)
(Branch `claude/gui-framework-spike`; Messskript dort geblieben). Auftrag: [GUI_FRAMEWORK_SPIKE_BRIEF](../design/GUI_FRAMEWORK_SPIKE_BRIEF.md).
**Builds on:** [AD-021](AD-021-OBJECT-COMPONENT-MODEL.md) §6.8 (Outliner-Daten und -Commands, unverändert), AD-013 Addendum
2026-10-28 (BindingSet = Eingabe-Wahrheit), [GUI_Bestandsaufnahme](../design/GUI_Bestandsaufnahme.md). Kein `src/core/`-Eingriff.

## Kurzfassung für Manu (Deutsch)

- **Ergebnis:** Dear ImGui trägt. Der Outliner läuft im echten Production-Fenster (Liste mit Gruppen-Einrückung, Klick
  wählt mit Shift/Ctrl/Alt wie im Viewport, Auge blendet über `HideObjects` aus). `src/` blieb unverändert.
- **Alle drei Muss-Kriterien bestanden:** Eingabe-Hoheit (Orbit, Pick, Lasso, W/E/R-Geste, Cursor-Wrap unverändert, 18 Tests),
  GL-Stabilität (keine Zustandslecks in beide Richtungen, gleicher Kontext), Installierbarkeit (Wheels Windows/Linux/macOS).
- **Kosten:** unter xvfb/llvmpipe nicht messbar über dem Rauschen (imgui selbst ca. 0,5 ms CPU je Frame), +26 MB Speicher,
  Start gleich. Die Messung auf deinem PC mit echter GPU steht aus (ein Befehl, §3.3).
- **Bedingungen (§6):** imgui-bundle braucht **Python ≥ 3.10**, das Projekt sagt „3.9+“; auf macOS nur Apple Silicon mit
  macOS 14+ (Intel-Mac nur bis imgui-bundle 1.92.5); ein Einzel-Einblenden-Command und ein öffentlicher
  „Objekt-Auswahl setzen“-Aufruf fehlen (kleine Core-/Application-Änderungen, nur mit deiner Freigabe); eine Taste für
  das Panel gibt es nicht ohne dich.
- **Deine Fragen (§5):** Screenshot [`screenshot_outliner.png`](../../experiments/gui_framework_spike/screenshot_outliner.png)
  im echten Fenster; Optik an die HUD angelehnt (gleiche Hintergrund-/Textfarben). Du entscheidest Optik, Schrift, HiDPI.

## 1. Was gebaut wurde (Spike)

`run.py` komponiert `src/main.py` (`create_window`, `install_handlers`, Szene) und hängt `ImguiLayer` an dasselbe Fenster;
`main.py` ist nicht angefasst. Das Panel liest `Scene`/`Selection` und schickt Commands, es hält nur Ansichtszustand
(eingeklappte Gruppen, Filtertext). Aufteilung nach Brief Punkt 7:

| Teil | Datei | Test |
|---|---|---|
| Zeilen, Einrückung, Klick-Tabelle, Auge-Plan | `outliner_model.py` (rein, ohne pyglet/imgui) | headless |
| Wer bekommt welches Ereignis | `input_gate.py` (rein) | headless |
| Zeichnen, Event-Weitergabe, GL-Sicherung | `imgui_layer.py` (imgui/pyglet lazy) | xvfb |

Rendering: der C++-OpenGL3-Renderer von imgui-bundle auf pyglets Kontext (`opengl3_init("#version 330")`); die Tasten-/Maus-
Weitergabe ist eigener Code (~80 Zeilen). Das mitgelieferte `python_backends/pyglet_backend` taugt nicht: es importiert
PyOpenGL (extra Abhängigkeit), hängt Handler ohne `EVENT_HANDLED`-Rückgabe an und stellt GL-Zustand nur teilweise her.

## 2. Eingabe-Hoheit (Muss 1): bestanden

Regel (`InputGate`): ImGui bekommt die Maus nur über dem Panel-Rechteck des letzten Frames, ein Drag gehört dem Besitzer des
Press (im Viewport begonnen: bleibt bei `Application`, auch über dem Panel; im Panel begonnen: erreicht `Application` nie),
Tasten nur bei aktivem Textfeld (`want_text_input`). Alles andere läuft unverändert durch `install_handlers` in das BindingSet.

| Testfall (Brief) | Ergebnis |
|---|---|
| Klick im Panel wählt kein Viewport-Objekt (`pointer_press/release` kommen nicht an) | ✓ |
| Klick/Drag außerhalb, Alt-Orbit über das Panel hinweg: unverändert bei `Application` | ✓ |
| Taste im Textfeld (`H`, `Ctrl+H`) löst keinen Command aus; Filtertext bekommt sie | ✓ |
| Release einer vor dem Textfeld gedrückten Taste (W) geht durch (kein „hängendes“ W) | ✓ |
| Hover-Pick unter dem Panel unterdrückt (`pointer_leave`), Scroll über dem Panel scrollt die Liste | ✓ |
| W/E/R-Geste folgt der Maus auch über dem Panel; Cursor-Wrap läuft im unveränderten Handler | ✓ (Geste hat Vorrang) |

Gefunden und behoben: ohne den Gesten-Vorrang schluckte das Panel die Bewegung bei gehaltenem W/E/R (Test
`test_move_gesture_follows_the_mouse_over_the_panel`). Tasten: der Layer belegt **keine**; das Umschalten geht über einen
Knopf. Nicht geprüft: IME/Dead Keys, Gamepad, Touch.

## 3. Messwerte

Umgebung: Cloud-Container, Linux, xvfb, Mesa llvmpipe (Software-GL, GL 4.5), Python 3.13, imgui-bundle 1.93.0, pyglet 2.1.19.
Die Absolutwerte gelten **nicht** für den Referenz-PC; aussagekräftig sind die Abstände.

### 3.1 GL (Muss 2): bestanden

Gleicher Kontext (pyglets), keine zweite Fensterbibliothek. `#version 330` läuft unter dem Production-Kontext (4.5 Core-fähig).

| Prüfung | Ergebnis |
|---|---|
| Layer → Production: GL-Zustand (Depth, Blend, Cull, Scissor, Blend-Func, Programm, VAO, Array-Buffer, aktive Textur, Viewport, Depth-Maske, Polygon-Modus) nach `draw()` | unverändert, auch ohne eigene Sicherung (imgui sichert selbst); der Layer sichert trotzdem zusätzlich (`guard_gl`) |
| Production → Layer: Zeichnen mit absichtlich verdrecktem Zustand (Depth an, Cull an, Linienmodus, Scissor 3×3, Depth-Maske aus, Blend aus) | Pixel identisch (0 Bytes Unterschied) |
| ohne GL / ohne Display | Imports lazy; die Panel-Logik-Tests laufen ohne imgui/pyglet; die Fenstertests werden übersprungen. `tests/test_object_outliner.py`, `tests/test_main_wiring.py` unverändert grün |
| `xvfb-run` | läuft |

Nicht geprüft: echte GPU-Treiber (NVIDIA/AMD/Intel, Windows), macOS-Core-Profile (Mesa-Test ≠ Treiber-Test).

### 3.2 Kosten (Kriterium 3), `gollum_20k.obj` + 4 Demo-Objekte, 120 Frames je Fall, Median / p95 ms

| Variante | Idle | Orbit | Start | maxRSS | imgui-CPU je Frame |
|---|---|---|---|---|---|
| ohne imgui | 18,2 / 20,5 | 17,8 / 21,2 | 1,10 s | 268 MB | – |
| imgui, Panel offen | 18,3 / 21,4 | 17,7 / 21,1 | 1,10 s | 294 MB | 0,48 / 0,63 |
| imgui, Panel zu (nur Knopf) | 17,2 / 19,5 | 17,3 / 20,7 | 0,99 s | 294 MB | 0,24 / 0,31 |

Der Unterschied liegt unter dem Rauschen der Software-GL. Zusatz: +26 MB Speicher, Import `imgui_bundle` im Start ohne messbaren
Unterschied. (Ein früherer Lauf zeigte +7 ms; Ursache war die ungleiche Szene — Demo-Objekte nur in der imgui-Variante —, nicht imgui.)

### 3.3 Auf dem Referenz-PC wiederholen
`python experiments/gui_framework_spike/bench.py gollum_20k.obj --variant plain|open|closed` (ohne xvfb), je ein Prozess.

### 3.4 Abhängigkeit (Muss 4): bestanden, mit Bedingungen

| Punkt | Befund |
|---|---|
| Wheels | Windows amd64/arm64, Linux x86_64/aarch64 (manylinux_2_28, musllinux), macOS arm64 (macOS 14+). `pip install` hier ohne Compiler (14,4 MB Wheel, 46 MB installiert) |
| **Python** | **≥ 3.10** (alle Releases ab 1.5.x). Das Projekt sagt „Python 3.9+“ → Mindestversion anheben (3.9 ist EOL) oder Nein |
| **macOS Intel** | nur bis 1.92.5 (`macosx_14_0_x86_64`); 1.92.9+/1.93.0 nur arm64 |
| Lizenz | MIT (imgui-bundle; Dear ImGui MIT). ImGui Test Engine hat eine eigene Lizenz, wird nicht gebraucht |
| Pflege | 31 Releases, letzter 2026-10-21 (1.93.0), davor 2026-08-14, 2026-05-13: aktiv |
| Pinning | genau `imgui-bundle==1.93.0` (neue Versionen ändern die API, 1.92 hat dynamische Fonts); bisher nur in `experiments/gui_framework_spike/requirements.txt`, nicht in `requirements-dev.txt` |

## 4. Befunde an Core / Application (nichts geändert, Brief: Outliner-Commands bleiben)

1. **Einzel-Einblenden fehlt.** `HideObjects` wirkt auf die Auswahl (Auge: erst genau dieses Objekt wählen, dann Command);
   zum Einblenden gibt es nur `ShowAllObjects`, und ein verstecktes Objekt verlässt die Auswahl. Der Spike zeigt dafür *alle*
   Objekte und sagt es in der Panelzeile. Für ein richtiges Auge braucht es einen `ShowObjects`-Command mit Objekt-Argument
   (oder `SetObjectHidden(id, bool)`): kleine Änderung in `ObjectController`, Freigabe nötig.
2. **Kein öffentliches „Objekt-Auswahl setzen“.** Das Panel schreibt `app.selection.objects` (wie die Tests; das Highlight
   zieht `update_viewport` pro Frame nach). Besser: `Application.select_objects(ids)` ohne Pick, mit Gesten-Schutz wie in
   `ObjectController.select_at`. Eine Hide-Aktion über das Auge ändert die Auswahl (Undo stellt `{Objekt}` wieder her).
3. **`install_handlers` hat keinen Overlay-Haken.** `@window.event on_draw` liegt im pyglet-Handler-Stack; der Layer holt ihn
   über das interne `window._event_stack` und umhüllt ihn. Für eine Übernahme gehört ein `overlays=`-Parameter nach `install_handlers`.
4. **pyglet-Falle für Tests:** außerhalb von `pyglet.app.run()` reiht `window.dispatch_event` in eine Queue; ohne
   `dispatch_pending_events()` läuft `on_draw` nie (`run.render_frame`).

## 5. Vergleich und Schätzungen (nicht gebaut)

| Option | Aufwand / Befund |
|---|---|
| **ImGui** | Spike steht: ~500 Zeilen Layer+Gate+Modell+Run (ohne Bench und Tests). Liste, Scroll, Baum, Textfeld, Rechtsklick-Popup sind fertig im Framework (Textfeld und Popup im Spike geprüft). Drag-and-Drop (`begin_drag_drop_source/target`) ist vorhanden, nicht gebaut. |
| Qt/PySide6 | nicht gebaut. Eigener Event-Loop neben pyglet oder pyglet in Qt einbetten: Fenster, Kontext, Eingabe und `Application`-Verdrahtung wären neu. Zusätzlich ~200 MB Abhängigkeit (Schätzung). Zu groß für den Nutzen. |
| Weiter selbst bauen | Schätzung (nicht gebaut), je Baustein auf `hud.py`/`scene_menu.py`: Scroll-Liste mit Clipping ~1–2 Tage, Texteingabe (Cursor, Auswahl, Clipboard, IME, Umlaute) ~3–5 Tage und bleibt lückenhaft, Drag-and-Drop mit Drop-Zielen ~2 Tage, Baum mit Ein-/Ausklappen ~1 Tag; jedes weitere Panel (Look, Regions, Rig) wiederholt das. |

## 6. Entscheidung (Empfehlung): Ja, mit Bedingungen

1. **Python ≥ 3.10** als Mindestversion (CLAUDE.md, `requirements`). Erfüllt: Manu nutzt 3.12.10; CLAUDE.md und Requirements werden bei der Übernahme (§7 Phase 1) angepasst.
2. **macOS:** Zielplattform ist Apple Silicon, macOS ≥ 14; Intel-Mac nur mit imgui-bundle ≤ 1.92.5. (Referenz-PC ist
   nach bisherigem Stand Windows; bitte bestätigen.)
3. **Pinning** exakt, Hochziehen nur mit Lauf von `tests` des Spikes/`bench.py`.
4. **Core/Application-Änderungen (§4.1, §4.2, §4.3)** vor der Übernahme, jeweils mit deiner Freigabe.
5. **Keine Taste ohne Manu:** Umschalten des Outliners bekommt eine Taste erst nach deiner Freigabe (`config/keymap.json`);
   bis dahin der Knopf.
6. **Artist-Abnahme** von Optik, Schrift (Latin-1/Umlaute ok, CJK nicht ohne Glyph-Bereich), Skalierung/HiDPI (`font_scale_dpi`
   gesetzt, auf echter HiDPI-Hardware ungeprüft) und Farben nach dem Screenshot.
   **Ruhiges Theme (Manu 2026-12-16, „laut / unruhig / gedrängt“):** Farben und Abstände stehen zentral in `src/gui/theme.py`
   (Panels setzen keine eigenen Stilwerte). Entsättigte Schiefertöne, Akzentblau nur für aktive Zustände, keine Rahmen,
   Trenner als Hauch, mehr Zeilenabstand (vertikal; horizontal bleibt es knapp, weil Panels auf 244/319 px Zonenbreite gebaut
   sind). Folge: Bone/Kamera sind in einem 768-px-Fenster länger und scrollen früher; die Fenstertests scrollen jetzt
   (`_scroll_into_view`). Zustand: Vorschlag, Artist-Abnahme steht aus.
7. **Messung** auf dem Referenz-PC (§3.3): → **Gemessen 2026-11-07** ([`experiments/drag_cost/RESULTS_SKIN_IMGUI_REFERENCE_PC_2026-11-07.md`](../../experiments/drag_cost/RESULTS_SKIN_IMGUI_REFERENCE_PC_2026-11-07.md)) — imgui CPU 0.78/0.37 ms (offen/zu); Orbit p95 ≤ 12 ms (plain 10 ms). Die hier gemessenen Zahlen kamen aus Software-GL.

## 7. Migrationsplan (nur einordnen, nichts umgesetzt)

| Phase | Inhalt | Bleibt / zieht um |
|---|---|---|
| 0 | Manu entscheidet (Bedingungen §6) | – |
| 1 | `src/gui/`: Layer, Gate, Outliner aus dem Spike (Modell bleibt rein); `install_handlers(..., overlays=...)`; `ShowObjects`, `select_objects`; Requirements | `hud.py`, `scene_menu.py` unverändert |
| 2 | Look-/Regions-/Rig-Panels auf demselben Layer; Namen per Textfeld statt `SET_NAMES`; Drag-Umsortieren, Rechtsklick (Duplizieren) | HUD-Streifen bleibt pyglet (read-only, keine Eingabe) |
| 3 | SPACE-Menü (Szene laden, Speichern, OBJ, ZBrush) → ImGui-Menü/Popup; Add-/Mirror-Menüs ebenso | `scene_menu`-Logik (`scene_entries`, `run_mirror_entry`) bleibt, nur das Zeichnen zieht um |
| – | **Bleibt selbstgebaut:** Rubber-Band/Lasso, Gizmo, Triad, Bone-Tag, Statuszeile (Viewport-Zeichnung, kein Panel); die HUD-Strip-Zeilen solange sie read-only sind |

## 8. Offene Punkte (nicht geprüft)

Windows/macOS-Lauf, echte GPU, HiDPI, Python 3.9 (nicht installierbar), IME, Drag-and-Drop, mehrere Fenster pro Prozess
(`ImguiLayer.close()` ist nötig, imgui-Backend ist prozessglobal).

## 9. Umsetzung Phase 1 (2026-11-07, Manu: „ich würde es direkt in src einbauen, du hast mein Go“)

Die drei Application-Änderungen aus §4 sind gemacht, ohne die Outliner-Commands (AD-021 §6.8) anzufassen:

| Änderung | Wo |
|---|---|
| `Application.set_objects_hidden(ids, hidden)` (Einzel-Aus-/Einblenden, ein Undo-Schritt, Edit-Objekt bleibt sichtbar, Gruppe = Mitglieder) | `ObjectController.set_hidden`, §4.1 erledigt |
| `Application.select_objects(ids)` (nur Modus `4`, nie unter W/E/R, Verstecktes/Unbekanntes bleibt draußen, kein History-Eintrag) | `ObjectController.select_objects`, §4.2 erledigt |
| `install_handlers(..., gui=layer)`: Eingabe oben auf dem Handler-Stack (am Ende, nach den `@window.event`), Zeichnen nach der HUD unter einem offenen Menü, im offenen Menü fängt das Panel nichts | `src/main.py`, §4.3 erledigt (kein `_event_stack`-Zugriff mehr) |

Das Auge arbeitet jetzt je Objekt (Aus und Ein) und in jedem Modus; Auswählen nur in Modus `4`. Die Tasten Ctrl+H / Alt+H usw. und
`config/keymap.json` sind unverändert; das Panel belegt keine Taste (Umschalten per Knopf).

Fehlt `imgui-bundle` (oder Python < 3.10), startet `src/main.py` ohne Panels und schreibt eine Zeile auf stderr.
Code: `src/gui/` (`outliner_model`, `input_gate`, `imgui_layer`), Tests `tests/test_gui_*.py` (die Fensterprüfung
`test_gui_imgui_window.py` unter `xvfb-run -a` in eigenem Prozess; in einer Sammel-Sitzung mit headless-Modulen wird sie übersprungen),
`tests/test_object_outliner.py` (Panel-Einstiege). Messskript: `experiments/gui_framework_spike/bench.py`.

## 10. Umbenennen und Knochen im Outliner (2026-11-07, Manu)

Manu: Umbenennen per Doppelklick auf den Namen; die Bones direkt mit in den Outliner, um sie ein- und auszublenden. Look und
Regions bleiben offen (Idee: Regions im Outliner unter dem jeweiligen Mesh auflisten; noch nicht entschieden, nichts gebaut).

| Was | Umsetzung |
|---|---|
| Doppelklick auf einen Namen (Objekt, Gruppe, Knochen) | Textfeld an Ort und Stelle, Text markiert; Enter oder Klick daneben übernimmt, Esc verwirft. Solange das Feld aktiv ist, bekommt es alle Tasten (Esc ist dann kein Cancel-Command, Enter kein Command); `InputGate` unverändert |
| `Application.rename_object(id, name)` | `ObjectController.rename`, ein Undo-Schritt (`ObjectNameCommand`); Ränder weg, 1-64 druckbare Zeichen; trägt ein anderes Objekt den Namen schon, kommt ein `.001`-Suffix (wie bei neuen Objekten; die ZBrush-Brücke setzt eindeutige Namen voraus) |
| `Application.rename_bone(id, name)` | `SkeletonController.rename_bone(name, bone=...)` (`RigCommand`, ein Undo-Schritt); Knochennamen müssen eindeutig sein (`Rig`), ein belegter Name wird abgelehnt, mit Statuszeile |
| Knochen im Outliner | eigene Kopfzeile „Skeleton (n)“ unter den Objekten (ein-/ausklappbar, Auge dort blendet alle ein/aus), darunter der Baum nach Elternknochen (Einrückung, Ein-/Ausklappen); Klick = aktueller Knochen (`Application.select_bone`, in jedem Modus) |
| Knochen ein-/ausblenden | `Application.set_bones_hidden(ids, hidden)`. **Zuerst Ansichtszustand, am selben Tag auf Manus Wunsch gespeichert (§11).** Ausgeblendet = nicht gezeichnet, nicht pickbar, von Next/Previous übersprungen |

Tests: `tests/test_object_outliner.py` (Umbenennen), `tests/test_gui_bones.py` (Knochen), `tests/test_gui_imgui_window.py`
(Doppelklick, Enter, Esc, Tasten im Feld, Knochen-Klick/Auge). `layer_declarations.METHOD_CLASSES`: `rename_bone` = „non-mesh“.

**Fix 2026-11-07 (Manu: „nach Enter lässt sich zeitweise kein anderer Name mehr ändern“):** Enter/Esc schließen das Feld
schon beim Drücken; ihr Release ging danach an `Application`, ImGui hielt die Taste für gedrückt und das nächste Feld schloss
sich sofort wieder. `InputGate.key_release` schickt das Release jetzt dorthin, wo der Press hinging (für ImGui wie schon für
die App). Tests: `test_gui_input_gate.py`, `test_gui_imgui_window.py::test_second_rename_after_enter_works_without_touching_the_viewport`.

## 11. Knochen-Sichtbarkeit in der Szenendatei, Namensschild entfernt (2026-11-07, Manu)

- **Gespeichert:** `Bone.hidden` (Core, [CORE_V1_FREEZE §7.1](CORE_V1_FREEZE.md) „Bone visibility“). Das Auge ist jetzt ein
  Undo-Schritt (`RigCommand`), die Szenendatei trägt `"hidden": true` am Knochen (Version 8, nur wenn ein Knochen
  ausgeblendet ist; ohne ausgeblendete Knochen bleibt die Datei bytegleich zu vorher). Ältere Dateien laden unverändert.
- **Namensschild entfernt:** der Knochenname am Kopf im Viewport (`BoneTag`, `Application.current_bone_tag`) ist weg; die
  Namen stehen im Outliner. Die HUD-Zeile „Rig“ (aktueller Knochen · Anzahl · Rest/Posed) bleibt.

## 12. Menüleiste, SPACE-Menü und GoZ-Panel (2026-11-07, Manu)

Entscheidung Manu: Dateiverwaltung in eine Leiste oben wie in jeder App; das SPACE-Menü bekommt oben „Add +“; GoZ ein
eigenes Panel, weil dort später Optionen hineinmüssen (was alles gesendet wird: nur Mesh, auch Morphs, ...).

- **Leiste „Datei“** (`gui/menus.py`): Neu (leere Szene: ein leeres Edit-Objekt, `Application.load_scene("empty")`), Öffnen...
  (Datei-Browser, s. u.), Zuletzt geöffnete Dateien (die letzten 10 Szenen und importierten Meshes), Speichern (Strg+S;
  bei neuer Szene wie „Speichern unter“), Speichern unter... (Namensfeld, gleichnamig = überschrieben, Hinweis im Dialog),
  Importieren... (Datei-Browser, OBJ), Exportieren... (Namensfeld). Dateinamen: `scene_files.clean_file_name` (Endung
  fällt weg, Rest außer `A-Za-z0-9_-` wird `_`).
- **Datei-Browser** (2026-11-18, Manu: „Öffnen über eine Art Exploreransicht ein Muss“; `gui/file_browser.py`, Zustand in
  `gui/file_browser_model.py`, headless getestet): ein modales ImGui-Fenster mit Zurück/Vor/Hoch, Pfadteilen als Knöpfen,
  Pfadfeld (ein getippter Pfad geht weiter), Suche im Ordner, Orten (Home, Desktop, Dokumente, Downloads, Bilder, `scenes/`,
  `obj/`) und Laufwerken, sortierbarer Liste (Name natürlich, Datum, Größe) und Dateityp-Filter. Es ersetzt die „letzten 10
  Dateien eines festen Ordners“ (`MAX_LISTED_FILES` lebt nur noch in `SceneFiles.files()`) und das Tippen von Pfaden:
  Datei > Öffnen... (Szenen), Datei > Importieren... (OBJ) und „Durchsuchen...“ neben dem Iris- und Lederhaut-Bildfeld im
  Eye Lab (Bilder). Es beginnt je Zweck (`scene`, `mesh`, `image`) im zuletzt benutzten Ordner; Ordner und
  „Zuletzt geöffnet“ stehen in `~/.mirai_bastel/` (`Services.state_dir`, Tests schreiben nichts dorthin). Das bleibt ein
  ImGui-Fenster, kein OS-Dateidialog (Entscheidung 2026-10-15 in `scene_files.py` gilt weiter).
- **SPACE** öffnet ein ImGui-Popup am Cursor: Add + (Grundkörper, Basehead, Baseman als neue, **bearbeitbare** Objekte über
  `import_obj`; das ist meine Annahme zu „Add“, Referenz gäbe es weiter per Shift+Klick bei den Beispielszenen), Textur
  an/aus, Beispielszenen. Shift+A (Add Mesh) und Shift+M (Mirror) sind unverändert (alte Menüs, keine Taste geändert).
  Ohne `imgui-bundle` bleibt das alte SPACE-Menü mit allen Zeilen.
- **Leiste „Mesh“** (AD-031 P2, O-13 „ja“, Manu 2026-11-10): Attach und „Attach – Look des Ziels übernehmen“; dieselben
  zwei Einträge im Rechtsklick-Menü einer ausgewählten Outliner-Zeile (nicht dem Edit-Objekt). Der O-5-Dialog „Attach – ohne
  Gewichte“ zeigt die Anzahl vor der Bestätigung. Ohne Taste; Einzelheiten [AD-031 §15.14](AD-031-ATTACH-DETACH-WELD-BRIDGE.md).
  AD-031 P3 (2026-11-10): dazu **Detach** und **Select Linked**; Select Linked wirkt unter dem Cursor und steht deshalb im
  SPACE-Menü, das sich beim Öffnen das Element unter dem Cursor merkt (über der Leiste gibt es keinen Hover, im Menü
  „Mesh“ nur ein inaktiver Hinweis). Ohne Taste; Einzelheiten [AD-031 §17](AD-031-ATTACH-DETACH-WELD-BRIDGE.md).
  AD-031 P4 (2026-11-10, „Weld-Fenster passt so“): dazu **Weld…** – ein modales Fenster mit dem Abstand als Zahlenfeld
  (Welt, vorläufiger Startwert), der Vorschau „n Gruppen, m Punkte“ und „Weld“ / „Abbrechen“. Ohne Taste; Einzelheiten
  [AD-031 §19](AD-031-ATTACH-DETACH-WELD-BRIDGE.md).
  AD-031 P5 (2026-11-10): dazu **Bridge** – direkt ausgeführt wie Detach, eine Ablehnung steht in der Statuszeile. Ohne
  Taste; Einzelheiten [AD-031 §21](AD-031-ATTACH-DETACH-WELD-BRIDGE.md).
- **GoZ-Panel** (`gui/goz_panel.py`, Knopf neben „Outliner“): Senden, offene Rückgaben, Eintragen. Die Brücke
  (`ZBrushBridge`) bleibt unverändert; Sende-Optionen kommen später.
- **Eingabe:** solange ein Popup oder Dialog des Layers offen ist, gehört ihm die ganze Maus (`popup_open`, ein Klick daneben
  schließt und erreicht den Viewport nie) und die Tasten sind modal (Esc oder SPACE schließen). Die Leiste ist ein weiteres
  Panel-Rechteck. Keine Taste neu belegt.
- **Bekannt:** liegt der HUD-Streifen oben (Variante `Strip top`), überdeckt die Leiste ihn; Standard ist unten.
  Die Zeilen `SceneFiles.entries` / `ObjFiles.entries` / `ZBrushBridge.entries` bleiben für das Fallback-Menü bestehen.


## 13. Morph-Panel (2026-11-07, Manu)

Manus Antworten (Planung 2026-11-07): Knopf „Morph“ neben Outliner/GoZ, Inhalt nur mit Zielen (sonst nur „+ Neues Ziel“);
**ein Regler pro Ziel**, Klick auf den Namen macht es aktuell; erste Version zusätzlich **Alle 0 %** und **Solo**. Nicht
dabei (später): Umsortieren per Ziehen, Filter. Löst Bestandsaufnahme L6 / L9 für Morph und Morph-Lab-Antwort J-4
(„Schieberegler“) in Production.

| Element | Verhalten |
| --- | --- |
| Fenster „Morph“ (`gui/morph_panel.py`, Logik `gui/morph_model.py`) | Standard offen, **seit §15 in der rechten Zone** (Manu 2026-12-03; war „links unter dem Outliner“); Kopf „Objekt · Basis“ bzw. „· Ziel 'X' daneben“ |
| Name | Klick = aktuelles Ziel (`Application.select_morph_target`, wie `Shift+N`; in der Ansicht zeigt sie das neue Ziel); Doppelklick = Textfeld (dasselbe wie im Outliner, `rename_morph_target(name, lid)`, 1-64 druckbare Zeichen, belegter Name abgelehnt, ein Undo-Schritt) |
| Regler 0-100 % | `set_morph_weight(w, lid, quiet=True)` je Frame (keine Statuszeile), eine Statuszeile beim Loslassen; Strg+Klick = Zahl tippen. Ansicht: kein Undo, nicht gespeichert (F-11) |
| `S` (Solo) | `solo_morph_target(lid)`: nur dieses Ziel (bei 0 % auf seinen A/B-Wert, sonst 100 %), alle anderen 0 %; nochmal = Gewichte wie vorher. Jede andere Gewichtsänderung, Löschen oder Szenenwechsel verwirft den Merker (`MorphController.solo_restore`) |
| Alle 0 % | `zero_morph_weights()`; der A/B-Merker bleibt (`N` antippen holt das aktuelle zurück) |
| Bearbeiten / Zurück | wählt das Ziel und ruft `edit_morph_target` (= `Tab`); aus Modus 4 ausgegraut; in der Ansicht heißt der Knopf der bearbeiteten Zeile „Zurück“ (`leave_morph_target`) |
| Neu / Löschen | `create_morph_target` / `delete_morph_target(lid)` (ein Undo-Schritt); in der Ansicht ausgegraut, Tooltip „nur an der Basis (Tab)“ |

Keine Taste neu belegt, `config/keymap.json` unverändert; alle Knöpfe gehen über dieselben `MorphController`-Wege wie die
Tasten (gleiche Ablehnungen). Neue/erweiterte `Application`-Methoden sind Ansicht oder schon deklarierte Morph-Lifecycle-
Methoden (`layer_declarations.METHOD_CLASSES` unverändert; Gate-Test grün). Tests: `tests/test_gui_morph_panel_model.py`
(headless), `tests/test_gui_imgui_window.py` (Neu, Name-Klick, Solo, Regler ziehen ohne History, Umbenennen, Ansicht).
Praxistest Manu offen.


## 14. Bone-/Skin-Panel und eine Ausnahme im Layer (2026-11-17, Manu)

Das Bone-/Skin-Panel (Knopf „Bone“, Standard zu; `gui/bone_panel.py`, Logik `gui/bone_model.py`) ist ein weiteres Panel auf demselben
Layer: es liest `Application`, ruft dieselben Wege wie die Tasten und das Kettenwerkzeug und hält keinen Dokumentzustand
(nur Eingabepuffer der Felder). Inhalt und Verhalten: [AD-028, Addendum 2026-11-17](AD-028-SKELETON-AND-SKINNING.md#addendum-2026-11-17-bone-tool-01-chain-click-pivot-snap-rest-edit-bonepanel).
Keine Taste, `config/keymap.json` unverändert.

**Ausnahme (Manu 2026-11-17, auf Nachfrage freigegeben):** §2 „eine Geste hat Vorrang“ (`ImguiLayer._gesture_running`: solange
irgendeine Session läuft, gehört `Application` die ganze Maus) macht das Panel während einer Bone-Kette unbedienbar - „Kette
beenden“ und das Einrasten-Häkchen wären genau dann tot. `PANEL_USABLE_OWNERS = {"bonechain"}` nimmt nur diese Session aus (sie
nimmt nur Viewport-Klicks, keine gehaltene Taste, kein Cursor-Wrap); ein im Panel begonnener Klick erreicht den Viewport und die
Kette weiter nie (`InputGate` unverändert), jede andere Interaktion behält den Vorrang. Test: `tests/test_gui_bone_panel_window.py`.


## 15. Feste Zonen statt schwebender Panels (2026-12-03, Manu; `PROVISIONAL`, Discovery M5, ein Praxistest von 20-40 Min.)

**Entscheidung Manu (2026-12-01):** feste Zonen zuerst, Panels sind nicht frei verschiebbar; Umsortieren und „wann welche Einstellungen sichtbar sind“
kommt danach (eigene Discovery). **2026-12-03:** das Morph-Panel gehört in die rechte Zone (ersetzt „links unter dem Outliner“ in §13). Beantwortet
Bestandsaufnahme E6 für den ersten Test: *fest am Rand*. Der Rest ist Engineering-Annahme und `PROVISIONAL`.

| Was | Umsetzung |
|---|---|
| Zonen | links **Outliner** allein (volle Zonenhöhe), rechts ein Fenster **„Properties“** mit allen übrigen Panels; die Mitte bleibt der Viewport. Eigener Layout-Code mit gewöhnlichen ImGui-Fenstern (`no_move`, `no_resize`, `no_collapse`, ohne Titelleiste), **kein ImGui-Docking**. Die Zonen überlagern den Viewport (kein Viewport-Inset: das ist eine Render-/Kamera-Änderung, nicht Teil dieses Schritts) |
| Breiten | Konstanten `LEFT_WIDTH = 260`, `RIGHT_WIDTH = 340` px (`gui/zone_layout.py`); beide zusammen höchstens 55 % der Fensterbreite (sonst im selben Verhältnis kleiner; bei 1024 px: 244 und 319). Inhalt scrollt in der Zone (senkrecht und, wenn ein Panel breiter ist, waagerecht). Oben beginnen sie unter der Menüleiste und der Knopfreihe, unten über dem HUD-Streifen (`ImguiLayer.hud_insets`, `install_handlers` setzt es je Frame) |
| Inhalt der rechten Zone | Raum (Eye Lab / Paint Room / Weight Room / LookDev, schließen einander in `Application`; ein geöffneter steht vorn und wird gewählt), Brush Mode, Morph, Bone/Skin, Auge, Kamera, GoZ. `draw()` jedes Panels unverändert; Räume und Brush Mode behalten ihren Schließen-Knopf (am Reiter bzw. Abschnittskopf, derselbe `Application.close_*`-Weg wie vorher) |
| Brush Mode und Räume | geprüft: der Modus ist eine Session (`owner "brush"`); Paint-, Weight-, LookDev-Raum verweigern, solange sie läuft, und er verweigert bei offenem LookDev/Eye Lab bzw. Paint/Weight (Session). Er teilt also faktisch den Raum-Platz; im Layer ist er ein eigener Eintrag, ohne Sonderlogik |
| Varianten (Sitzung, nicht gespeichert, Knöpfe **T / S / T+M** im Zonenkopf) | **T** Reiterleiste (ein Panel sichtbar); **S** gestapelte, einklappbare Abschnitte (alle offenen Panels untereinander, ein neu geöffneter wird in Sicht gerollt); **T+M** wie T, aber **Morph oben angeheftet** (höchstens 40 % der Zonenhöhe, scrollt in sich) und kein Reiter. Gleicher Inhalt in allen. Ein neu geöffnetes Panel (Knopf, Raum) wird gewählt bzw. aufgeklappt; Standard: T |
| Einklappen | jede Zone mit ihrem Knopf `[-]` im Kopf; die Knopfreihe bleibt der Öffner (`Outliner [+]`, neu `Properties [+]` nur solange rechts etwas offen ist); ein neu geöffnetes Panel klappt die rechte Zone aus. Keine neue Taste, `config/keymap.json` unverändert |
| Bleibt schwebend | Datei-Browser, Weld-/Attach-Dialoge, Pinsel-Picker-Karte und Paint-Import-Karte, SPACE-Popup, Menüleiste |
| Eingabe | `InputGate` und Gesten-Vorrang unverändert (`_gesture_running`, `PANEL_USABLE_OWNERS`). `panel_rects` = Menüleiste, Knopfreihe, die zwei Zonen (+ schwebende Karten); es gibt kein Rechteck je Panel mehr. Ein ausgeblendetes Panel (anderer Reiter) fängt nichts; ein offener Pinsel-Picker hält seinen Raum gewählt und sperrt die Maus nur, solange sein Panel gezeichnet wird |

**Nicht in diesem Schritt:** Docking oder gespeicherte Layouts, Umsortieren/Zusammenlegen von Panels, schlankere Panels, Outliner-Erweiterungen (Morph-Ziele, Regions),
Zustandskopf, Theme/Farben/Schrift, Raum-Zusammenspiel, Viewport-Inset (das XYZ-Dreibein unten links liegt jetzt unter dem Outliner), neue Tasten.

**Breite der Panels (gemessen, Standardzustand, Zone 319 px bei 1024 px Fensterbreite, `ImguiLayer.zone_overflow`):** Morph, Auge, Brush Mode passen;
Weight Room +12 px, LookDev +53 px, Bone/Skin +152 px (+166 mit Lider), Eye Lab +201 px, Kamera +355 px (vor allem eine nicht umbrochene Hinweiszeile) breiter als
die Zone - sie bleiben über die waagerechte Bildlaufleiste erreichbar, sind aber so nicht angenehm. Die Zone wurde nicht still verbreitert; Entscheidung
(Zonenbreite, Umbruch, Umsortieren) bei Manu nach dem Praxistest. Auge wurde nur im Standardzustand gemessen.

**Tests:** `tests/test_gui_zone_layout.py` (Geometrie, Auswahl, Varianten, headless), `tests/test_gui_zones_window.py` (Fenster unter `xvfb-run -a`:
Zonen und Rechtecke, T/S/T+M, Einklappen, Raum öffnet in die rechte Zone, Schließen-Knopf, Gate am Zonenrand). Die bestehenden Fenstertests sind auf die Zonen
umgestellt (Klick in der Mitte statt bei x=700, ein Panel wird nach dem ersten Frame geöffnet wie vom Nutzer). Nicht geprüft: echte GPU, HiDPI, Manus Arbeitsfenster.
Praxistest Manu offen; kein Artist-Urteil.


## 16. Arbeitsbereiche statt Knopfreihe (2026-12-22, Manu; `PROVISIONAL`, Discovery M5, ein Praxistest von 20-40 Min.)

**Entscheidung Manu (2026-12-22, Karte „Wie stark sollen die Arbeitsbereiche Mirai trennen?“):** „Nur sortieren“, nach seinem „Wir müssen das
Programm mal komplett sortieren. Nach Modelling, Rigging, Skinning, Animation, LookDev“ (2026-12-21). Ein Bereich ordnet Panels und Leisten; er
sperrt kein Werkzeug und ändert keine Taste. Das ist der in §15 angekündigte Schritt „Umsortieren“. Verworfen: Bereiche mit eigenen Werkzeugen und
Tasten; Aufräumen ganz ohne Bereiche. Zuordnung, Texte und alles Weitere unten sind Engineering-Annahmen.

| Was | Umsetzung |
|---|---|
| Code | `gui/area_model.py` (rein: Bereiche, Abschnitte, Anheften, Räume), `gui/area_panel.py` (zeichnet Teile der bestehenden Panels). `ImguiLayer(areas=...)`: `main.make_gui` an, sonst aus (§15) |
| Rückweg | Knopf „Alte Anordnung“ in der Bereichszeile, „Bereiche“ in der alten Knopfreihe; Sitzungszustand, nichts gespeichert |
| Inhalt | `area_model.SECTIONS`. Bone / Skin, Auge, Kamera und Morph sind nach Arbeit geteilt; „Kameras“ steht in jedem Bereich |
| Anheften | Kiefer, Lider, Blick, Morph-Gewichte: oben in jedem Bereich, höchstens die halbe Zone, nie doppelt |
| Zeitleiste | ein Schalter für alle Bereiche („Zeitleiste“), am Anfang offen (Manu 2026-12-25, siehe Ergebnis Praxistest) |
| Räume | Ein frisch geöffneter Raum (auch über SPACE oder `Alt+B`) holt seinen Bereich nach vorn. Beim Wechsel enden Räume und Werkzeuge, die die linke Maustaste oder die Kamera belegen und deren Panel verschwände (Paint, Weight, Brush, Gesicht zuordnen, Eye Lab, Knochen-Kette, Merkpunkte). LookDev-Licht bleibt an, die Zeile zeigt dann „LookDev-Licht aus“ |

**Nicht in diesem Schritt:** SPACE-Menü nach Bereichen, Modellierwerkzeuge als Liste, schmalere Panels, gespeicherter Bereich, Tasten.

### Praxistest (Deutsch, ca. 25 Minuten)

Start: `python src/main.py scenes\Gollum_Head_09_angry_test.mirai.json`

1. Klicke die fünf Bereiche oben durch. Findest du rechts, was du dort erwartest? Was fehlt, was ist im falschen Bereich?
2. **Animation:** Kiefer, Lider, Blick und Morph-Gewichte stehen untereinander, die Zeitleiste ist offen. Setze ein paar Keys.
3. Klicke bei „Kiefer“ auf **Anheften** und wechsle zu **Skinning** → „Gewichte malen“. Öffne den Mund und male weiter. Reicht das, oder wechselst
   du trotzdem zu oft?
4. Wechsle beim Malen in einen anderen Bereich: das Malen endet. Ist das richtig so?
5. **LookDev** → „LookDev öffnen“, dann zu **Modelling**. Das Licht bleibt an, bis du oben „LookDev-Licht aus“ klickst. Oder soll es mit dem Bereich
   an- und ausgehen?
6. Klicke **Alte Anordnung** und zurück auf **Bereiche**. Was willst du behalten?

### Ergebnis Praxistest, Schritt 3 (Manu, 2026-12-23): teilweise bestanden

**Bestanden, die Neuordnung (Manu):** Die Arbeitsbereiche sind insgesamt deutlich besser, der Wechsel zwischen Panels ist viel seltener nötig.

**Offen, Animation und Skinning zusammen (Manu):** Nur ein Bereich ist aktiv, die Zeitleiste ist nur in Animation erreichbar. Der Kiefer lässt sich
deshalb nicht über die Zeitleiste bewegen, während um Mund und Kiefer Gewichte gemalt werden. Anheften allein löst das nicht. Auftrag: erst
Einschätzung und Lösungswege, **nichts bauen**; Manu entscheidet danach.

**Stand vor der Entscheidung unten, Befund (Agent, 2026-12-23, Code und echtes Fenster mit Head_09, Container; nicht von Manu geprüft):** Die Fähigkeit gibt es, sie ist schlecht
auffindbar.

- „Zeit [+]“ in der Bereichszeile öffnet dieselbe Zeitleiste in jedem Bereich (`AreaState.timeline`, je Bereich gemerkt, am Anfang nur in
  Animation offen). Name, Startzustand und der Praxistest oben sagen das nicht.
- Der Streifen gehört keinem Bereich, das Bild gehört `controllers/animation.py`. Der Weight Room belegt nur die linke Maustaste im Viewport und
  erlaubt Scrubben und Abspielen (AD-041 §4 „Timeline“, Manu 2026-12-16).
- Ausprobiert in Skinning bei offenem Raum: scrubben (Kiefer folgt), malen in der Pose, malen beim Abspielen. Jeder Strich ist ein Undo-Schritt.
  Während eines Strichs steht die Zeit, danach läuft sie weiter.
- **Echte Grenzen im Weight Room:** Keys, Loop, FPS, Start und Ende sind gesperrt (Undo-Schritte neben einer laufenden Sitzung). Loop muss also
  vorher an sein. Ein von Hand gestellter animierter Kiefer springt beim nächsten Bildwechsel auf die Kurve zurück (AD-046 D2). Der Wechsel nach
  Animation beendet den Raum, beim Zurückkommen muss er neu geöffnet werden.

| Weg | Wirkung | Kosten |
|---|---|---|
| **A** Zeitleiste in Skinning von Anfang an offen, Knopf heißt „Zeitleiste“ (Empfehlung) | der Ablauf geht ohne Suchen, weiter je Bereich schaltbar | ca. 48 Pixel Höhe in Skinning; sehr klein |
| **B** ein gemeinsamer Zustand für alle Bereiche | einmal offen, überall offen | kostet die Höhe auch in Modelling und LookDev, bis man schließt; klein |
| **C** Zeitleiste anheftbar | wie die Gesichtsregler | zweiter Schalter für dasselbe |
| **D** zwei Bereiche gleichzeitig | Animation und Skinning nebeneinander | hebt die Trennung auf, doppelte Panels; groß |

Unabhängig davon, eigene spätere Frage: Loop und Keys im Weight Room erlauben (betrifft die Undo-Regel aus AD-041 §4).

**Entscheidung Manu (2026-12-25, Karte „Wo soll die Zeitleiste von Anfang an offen sein?“): B, „Ein Schalter für alle Bereiche“.** Gebaut am selben
Tag: `AreaState.timeline_open` ist ein Zustand für alle Bereiche, der Knopf heißt „Zeitleiste“. Dass sie beim Start offen ist, ist eine
Engineering-Annahme (`PROVISIONAL`). „Alte Anordnung“ behält ihren eigenen Schalter „Zeit“. Die Grenzen im Weight Room bestehen weiter.

**Nachtest (ca. 5 Minuten):** Skinning → „Gewichte malen“, Kiefer über die Zeitleiste öffnen, malen, abspielen. Dann „Zeitleiste [-]“ klicken und durch die
Bereiche gehen: sie bleibt zu. Stört dich, dass sie beim Start auch in Modelling offen ist? Fehlen dir Loop oder Keys beim Malen?

## 17. Gesichtsarbeit in fünf Schritten (2027-01-02, Manu: „Gesichtssystem: Bedienung ordnen“; `PROVISIONAL`)

Kein neuer Bereich und keine neue Taste; „Nur sortieren“ vom 2026-12-22 gilt weiter (Paket 2 der Prüfung vom 2026-12-29).

- **Reihenfolge in Animation:** 1 Video, 2 Darsteller, 3 Gesicht zuordnen, 4 Aufnahme, 5 Nacharbeiten und animieren (Kopf,
  Kiefer, Lider, Blick, Morph-Gewichte). `gui/area_model.py` hält Nummer und Gruppe je Abschnitt.
- **Zustand** rechts im Kopf jedes Schritts („fertig“, „fehlt“, „veraltet“, „rechnet“), oben „Als Nächstes“ mit „Dorthin“.
  `gui/face_steps.py` liest nur, was die App schon weiß.
- **„Live-Vorschau (Versuch)“** steht ohne Nummer nach der Aufnahme (AD-053 §24), zugeklappt.
- **Morph-Gewichte:** zweizeilig (deutscher Name und Ziel), nach Gesichtsregion gruppiert, Suchfeld ab neun Zielen.
- **Darsteller:** „nur offene“ Ausdrücke zeigen, Rechnung und Ansicht einklappbar. **Gesicht zuordnen:** „Raum schließen“ oben.
- Die Animations-Spalte bricht Text um und scrollt nicht mehr seitlich.
- Tests: `test_gui_face_steps`, `test_gui_areas_window`. Praxistest: AD-053 §14.6, Schritt 1.
