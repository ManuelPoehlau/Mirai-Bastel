# Mirai-Bastel – Source Architecture

## Purpose

Dieses Dokument beschreibt die derzeit beabsichtigte Produktionsarchitektur
unter `src/`.

Es ist ein **Architekturvertrag**, keine vollständige Implementierungsplanung.
Die Struktur soll Verantwortlichkeiten und Abhängigkeiten festlegen, ohne
bereits Module zu erfinden, deren Bedarf noch nicht durch Experimente oder
echte Anforderungen belegt ist.

Grundprinzip:

> Erst Verantwortungsgrenzen festlegen, dann Produktionscode strukturieren.

Die abgeschlossenen V1-Experimente unter `experiments/` dienen als empirische
Referenz. Sie werden nicht automatisch in `src/` übernommen.

---

## 1. Aktueller Produktionsrahmen

Der Produktionscode liegt unter:

```text
src/
├── core/
├── interop/
├── mirai/
└── viewport/
```

`src/core` ist der etablierte Produktionspfad für die fachliche Domain.
`src/mirai` enthält die window-freie Application-, Interaction- und
Kamera-/Picking-Schicht. `src/viewport` enthält die unabhängige V0.2-
Renderdaten- und Viewport-Schicht.

`src/interop` (seit 2026-11-05, [AD-029](AD-029-ZBRUSH-GOZ-BRIDGE.md)) tauscht Daten mit anderen Programmen
(heute: ZBrush über GoZ). Es importiert nur `core` und die Standardbibliothek, kein pyglet, keine `Application`;
die Fenster-Anbindung ist `src/zbrush_bridge.py`, der einzige verändernde Schritt `Application.apply_goz_return`.

Diese drei Verzeichnisse sind die heute implementierten
Produktionsverantwortlichkeiten. Sie legen weder ein Production-Fenster,
einen Draw-Call noch spätere Modellierungs-, UI- oder Dokumentgrenzen fest.
Der Viewport-V1-Praxistest bleibt unter `experiments/`.

---

## 2. Verantwortungsbereiche

Die langfristige Anwendung wird zunächst konzeptionell in folgende Bereiche
geteilt:

```text
Application
├── UI
├── Tools
├── Viewport
└── Core
```

Diese Begriffe beschreiben zunächst **Verantwortlichkeiten**, nicht zwingend
die spätere exakte Ordnerstruktur.

### Core

Der Core beschreibt die 3D-Daten und die fachlichen Operationen darauf.

Dazu gehören derzeit unter anderem:

- Scene
- Mesh
- Vertex / Edge / Face
- Selection
- Operations
- History
- Undo / Redo
- Serialization

Später können hier weitere fachliche Systeme entstehen, z. B. Deformation,
Morphs, Rigging oder Animation, sobald deren tatsächliche Anforderungen
konkret genug sind.

Der Core darf keine Abhängigkeit von UI, Fenster-Systemen, Eingabegeräten,
OpenGL oder einer konkreten Viewport-/Render-Bibliothek benötigen.

### Viewport (`src/viewport` und `src/mirai/viewport`)

Der Viewport ist für die visuelle Darstellung und räumliche Interaktion mit
der Scene verantwortlich.

Die Production-Aufteilung ist bewusst zweigeteilt: `src/viewport` besitzt
Renderdaten, Dirty-State, Overlay und Resource-Stores; `src/mirai/viewport`
besitzt die wiederverwendbare Orbit-Kamera, Picking und Display-State. Die
Bindung erfolgt an der Application-Grenze, ohne dass `src/viewport` von
`src/mirai` importiert. Seine abgeleitete Geometrie (Normalen, Nachbarschaft,
CPU-Spiegel) rechnet `src/viewport` seit 2026-11-12 auf NumPy-Arrays
([AD-032](AD-032-PACKED-ARRAYS-NUMPY.md)); `src/core` importiert kein NumPy.

Derzeit implementierte Verantwortlichkeiten sind:

- Kamera
- Projektion
- Rendering
- Picking
- Viewport-bezogene Interaktion

Der Viewport benutzt den Core, um dessen aktuellen Zustand darzustellen und
Operationen anzustoßen. Der Core soll den Viewport nicht kennen.

### Tools (`src/mirai/interaction`)

Tools übersetzen Benutzeraktionen in fachliche Operationen.

Beispiel:

```text
Mausbewegung
    ↓
Move Tool
    ↓
World-Space-Delta
    ↓
MoveOperation
    ↓
Core
```

Ein Tool soll nicht selbst zur dauerhaften Quelle der Modelldaten werden.
Die fachlichen Änderungen bleiben im Core.

### UI

UI umfasst die Benutzeroberfläche außerhalb der eigentlichen 3D-Darstellung,
z. B. Panels, Menüs, Toolbars und Dialoge.

UI ist nicht gleich Viewport und nicht gleich Tool.

### Application (`src/mirai/application.py`) und Controller (`src/mirai/controllers/`)

Die Application-Schicht verbindet und orchestriert die großen Systeme. Seit AD-027
([Interaction Layer](AD-027-INTERACTION-LAYER-SESSION-SLOT.md), 2026-10-30) besteht sie aus drei Teilen:

- **Ein Platz für die laufende Interaktion** (`interaction/session.py`, `InteractionSlot`): höchstens eine
  *Session* (eine gehaltene Geste W/E/R/T/G/S/I/Ctrl+B, die Knife, die Re-Symmetrize-Vorschau, die Objekt-Geste),
  daneben die *Press-Session* eines LMB-Drucks (Box / Paint / Lasso, Gizmo-Griff, verschluckte Geste) und die
  gehaltenen *Hold Keys* (Pivot, Lasso, Licht, Morph-Gewicht) in fester Rangfolge. Die Vorrangregel steht nur in
  `InteractionSlot.route` (grab → hold claims → session → hold background → idle). Modale Zustände liegen nur dort.
- **Eine Frage „darf das jetzt laufen?“** (`Application.can_run(command, RunContext)`), dieselbe für Tasten,
  Klicks, Drags, das Rad, `dispatch_command` (der öffentliche, gegatete Einstieg für GUI und Skripte) und das HUD;
  sieben Stufen (exklusive Session, Host-Gate, Layer/Morph-Ansicht, Objektmodus, verborgene Geometrie, laufende
  Session, Modus-Policies).
- **Controller** (`src/mirai/controllers/`): Knife, Morph, Objekte, Symmetrie, Gesten, Pointer-Tools, Skelett. Ein
  Controller bekommt `AppServices` (`controllers/services.py`, feste Mitgliederliste), nie die `Application`, und
  importiert nichts aus `mirai.application`. Die einzigen Abhängigkeiten zwischen Controllern: die Objekt-Geste und
  die Knochen- und Gewichtsgesten sind Gesten-Arten (`objects` → `gestures`, `skeleton` → `gestures`, einseitig).
  Der Skelett-Controller (AD-028) hält Pose, aktuellen Knochen und Pose-Modus (Ansichtszustand) und stellt die drei
  Modus-Policies von `can_run` (Pose-Modus; gepostes, gebundenes Mesh; gesperrte Platzierung gebundener Objekte);
  die Knochen liegen als Wert auf `Scene.rig` (`core/rig.py`), die Gewichte als Punkt-Layer im Mesh, die Auswertung
  in `mirai/skinning.py` (Stufe morph → skin → SubD), die Schreibregel in `mirai/skin_weights.py`.

`Application` selbst behält Konstruktion und Verdrahtung, den Szenen-Lebenszyklus, die öffentlichen Einstiege
(Eingabe → Slot → `can_run` → Kommandotabelle), `can_run`, History und Auswahl-Spiegel, Hover und Picking,
Navigation und Ansichten, Display und Worklight, Soft-Einstellungen und -Vorschau, Mask / Hide / Regionen und die
Topologie-Commands (`C`, Delete / Dissolve, Collapse, Loops, Auswahlschritte). Die Kommandotabelle
(`Application._command_table`) ist statisch: ein Handler pro Command, zur Laufzeit registriert sich nichts.

**Application split (Manu 2026-12-08, „Ja, Schritt 1 jetzt“).** Nach AD-027 (4 073 Zeilen) ist `application.py` bis
2026-12-07 wieder auf 8 680 Zeilen gewachsen, weil neue Räume (LookDev, Paint Room, Likeness-Kamera, Augen) ihren
Zustand in eigene Module legten, ihre Steuerung aber in `Application`. Deshalb werden diese Bereiche schrittweise in
Controller verschoben, verhaltensgleich, je ein Schritt mit seinen Tests; `Application` behält dünne öffentliche
Einstiege (Panel, `main.py`, Tests bleiben unberührt). Mixins bleiben verworfen (AD-027 Alternative E).
Reihenfolge: (1) LookDev, (2) Paint Room / Pinsel / Weight Room, (3) Augen, (4) Likeness-Kamera, (5) Attach /
Detach / Weld / Bridge / GoZ.
**Regel für neue Räume und Bereiche:** ihre Steuerung (öffnen, schließen, Setter, Tick) liegt von Anfang an in ihrem
Controller; in `Application` kommt nur, was mehrere Räume betrifft (ein Raum zur Zeit, Ablehnungen) und je ein
dünner Einstieg.

- *Schritt 1 (2026-12-08, Branch `claude/split-app-lookdev`):* `controllers/lookdev_room.LookdevRoom` führt den Raum
  selbst: `enter` / `leave`, `prepare_step`, Studio-, Effekt- und Qualitäts-Setter, `quality_step(dt, held)`,
  Material- und „Bereich“-Änderungen, „Bild speichern“. Er bekommt den Objekt-Controller übergeben (wie der Weight
  Room das Skelett) und zwei neue `AppServices`-Mitglieder (`scene_path`, `apply_display`). In `Application` bleiben
  `lookdev_refusal`, `open_lookdev` (Raumwechsel), `_quality_held`, `frame_lookdev` (Navigation) und die öffentlichen
  `*_lookdev*`-Einstiege. Umbenennungen für Leser von AD-039/AD-040: `_apply_lookdev` → `apply_shading`,
  `_set_lookdev_studio_state` → `set_studio_state`, `_prepare_lookdev_step` → `prepare_step`, `_quality_step` →
  `quality_step`, `_push_lookdev_effects` → `push_effects`, `_start_quality` / `_stop_quality` /
  `_quality_tier` / `_quality_key` → ohne Unterstrich, `LOOKDEV_PREPARE_FRAMES` / `LOOKDEV_*_RANGES` →
  `LookdevRoom.PREPARE_FRAMES` / `STUDIO_RANGES` / `LIGHT_RANGES`. `application.py`: 8 680 → 7 997 Zeilen.
- *Schritt 2 (2026-12-09, Branch `claude/split-app-paint-weight-brush`):* `controllers/paint_room.PaintRoomController`,
  `controllers/weight_room.WeightRoomController` und `controllers/brush_mode.BrushModeController` bekommen je
  `enter` / `leave` (die Zustands-Sicherung/-Wiederherstellung und den Session-Start, wie `LookdevRoom`); die
  Paint Room bekommt zusätzlich ihre bisher in `Application` liegenden Setter: Presets (`reset_preset`,
  `save_preset[_as]`, `duplicate_preset`, `rename_preset`, `set_preset_category`, `delete_preset`, `set_favourite`,
  `set_keep_size`), Alphas (`import_alpha`, `rename_alpha`, `set_alpha_category`, `delete_alpha`), Ebenen
  (`add_layer`, `delete_layer`, `rename_layer`, `move_layer`, `merge_layer_down`, `clear_layer`), Kanal
  (`change_channel`, `apply_view`) und die Auflösung (`set_resolution`, jetzt mit der Status-/Sync-Folge). Die Paint
  Room bekommt dafür den Objekt-Controller übergeben (wie `LookdevRoom`). In `Application` bleiben die
  `*_refusal`-Methoden (sie lesen andere Controller, die Controller lesen sich nicht gegenseitig, AD-027 §3.4), das
  Schließen der je anderen Räume beim Öffnen (ein Raum zur Zeit) und `set_paint_view` (koordiniert Paint Room und
  LookDev) sowie die dünnen öffentlichen `*_paint*` / `*_brush*` / `*_weight*`-Einstiege. Drei neue
  `AppServices`-Mitglieder für die Weight Room (wie `scene_path` / `apply_display` bei Schritt 1): `weight_view`
  (lesend), `close_weight_view` / `reopen_weight_view` und `set_weight_heat` (das Shading-Overlay bleibt in
  `Application`, AD-027 §3.4). Umbenennungen: `Application.paint_room_status` → `PaintRoomController.status_text`.
  `application.py`: 7 997 → 7 798 Zeilen.
- *Schritt 3 (2026-12-09, Branch `claude/split-app-eyes`):* `controllers/eye_room.EyeRoom` (AD-033, AD-035, AD-036)
  bekommt die eye-eigene Steuerung, die kein Kamerazugriff ist: die Ansichts-Setter (`set_display`, `set_shown`,
  `set_isolate`, vormals `set_eye_display` / `set_eyes_shown` / `set_eye_isolate`), die Blick-Presets (`presets`,
  `apply_preset`, `save_preset`, `reset_iris`, vormals `eye_presets` / `apply_eye_preset` / `save_eye_preset` /
  `reset_eye_iris`), den Blick (`set_gaze`, `set_gaze_angles`, `gaze_angles`, vormals `set_eye_gaze` /
  `set_eye_gaze_angles` / `eye_gaze_angles`) und den Iris-Import (`import_iris`, vormals `import_eye_iris`). Anders
  als bei den bisherigen Räumen bleiben das Eye-Lab-Fenster selbst (`eye_lab_open`, `open_eye_lab`, `close_eye_lab`)
  und `frame_eye` in `Application`, wie `frame_lookdev`: beide bewegen die Kamera
  (`Application.restore_camera_state`), die bei der Navigation bleibt (§2 oben). `open_eye_lab` / `close_eye_lab`
  rufen dafür `EyeRoom.set_isolate` / `set_display` für die Isolation und die Stufe, die sie sichern und
  wiederherstellen. Ein neues `AppServices`-Mitglied: `manual_gaze_edit` (wie `set_weight_heat` bei Schritt 2) - ein
  animierter Blick pausiert die Wiedergabe wie ein Lid- oder Kiefer-Regler; die Animation bleibt in `Application`
  (AD-027 §3.4). `application.py`: 7 798 → 7 680 Zeilen.
- *Schritt 4 (2026-12-09, Branch `claude/split-app-likeness`):* `controllers/likeness_room.LikenessRoom` (AD-042)
  bekommt die Kameras selbst: neu/aktiv/umbenennen/löschen, Objektiv, Clip, „fixieren“, das Foto (laden, Decode-Tick,
  drehen, entfernen, einpassen), den EXIF-Vorschlag und die Session-Ansichtswerte (Overscan, Foto-Deckkraft,
  Vergleichs-Modus, Wipe-Linie) samt Dolly-Zoom. Wie bei Schritt 3 bleibt alles, was die Viewport-Kamera selbst bewegt,
  in `Application`: `look_through` / `leave_camera_view` / `toggle_camera_view` (Ein-/Austritt), die Navigations-Haken
  `_camera_view_route` / `_leave_at_camera` / `_camera_view_follow`, das Neu-Anwenden des Objektivs
  (`_apply_likeness_lens`) und das Zeichnen des Backdrops (`_push_backdrop`) - plus `likeness_refusal` (liest andere
  Räume, wie die übrigen `*_refusal`-Methoden). Anders als bei den LookDev-/Eye-Räumen bleibt die `LikenessSession`
  selbst nicht bei `Application`, sondern beim Room (`self._likeness_room.session`); die Kamera-Methoden, die weiter
  in `Application` liegen, lesen sie dort direkt. Ein Setter des Rooms, der die durchgeschaute Kamera ändert, ruft
  dafür über drei neue `AppServices`-Mitglieder zurück: `likeness_changed` (Objektiv/Clip/Foto neu anwenden, optional
  mit `distance` für den Dolly-Zoom), `push_likeness_backdrop` (Ansicht/Flip) und `leave_likeness_view` (Löschen der
  durchgeschauten Kamera). `mm_text`, `sensor_short` und `finite` (vormals `Application._mm_text` / `_sensor_short` /
  `_finite`) zogen nach `controllers/likeness.py`, das einzige Modul, das sowohl `Application` als auch der neue Room
  importieren dürfen. Umbenennungen (Raum-Präfix entfernt wie bei `EyeRoom`): `new_likeness_camera` → `new_camera`,
  `set_active_likeness_camera` → `set_active`, `rename_likeness_camera` → `rename`, `delete_likeness_camera` →
  `delete`, `set_likeness_lens` → `set_lens`, `set_likeness_clip` → `set_clip`, `set_likeness_fixed` → `set_fixed`,
  `load_likeness_photo` → `load_photo`, `_likeness_photo_step` → `photo_step`, `turn_likeness_photo` → `turn_photo`,
  `remove_likeness_photo` → `remove_photo`, `set_likeness_view` → `set_view`, `set_likeness_flip` → `set_flip`,
  `set_likeness_photo_fit` → `set_photo_fit`, `reset_likeness_photo_fit` → `reset_photo_fit`,
  `likeness_exif_suggestion` → `exif_suggestion`, `adopt_likeness_exif` → `adopt_exif`, `dolly_zoom_likeness` →
  `dolly_zoom`, `_load_likeness_section` → `load_section`. `application.py`: 7 680 → 7 388 Zeilen.
- *Neuer Raum nach dieser Regel (2026-12-20, AD-051 Phase 1):* `controllers/face_map_room.FaceMapRoom` („Gesicht
  zuordnen“) mit eigener Session (`FaceMapSession`, Owner `face_map`) und Host-Rückrufen (`FaceMapHost`) für alles, was
  die Ansicht anfasst (Ruhe-Ansicht sichern/zurück, Vorschau-Kiefer, A-6-Filter auf die getriebenen Morph-Gewichte);
  `Application` behält Refusal, Öffnen/Schließen und die Sidecar-Datei beim Laden/Speichern. Die Rechnung liegt in
  `src/mirai/face_retarget/` (nur NumPy, importiert nichts aus `controllers` / `viewport` / `gui`), der Wert in
  `mirai/face_mapping.py`, die Datei in `mirai/face_mapping_files.py`, die Vorschau als H7-Stufe zwischen Morph und Skin
  in `mirai/face_map_preview.py`.

Die Application-Schicht soll nicht zum Ersatz für Core, Viewport oder Tools
werden.

---

## 3. Abhängigkeitsrichtung

Die grundlegende Richtung lautet:

```text
UI ──────────┐
             │
Tools ───────┼──► Core
             │
Viewport ────┘
```

Die Application-Schicht orchestriert diese Systeme.

Wichtig:

```text
Core ──X──► Viewport
Core ──X──► UI
Core ──X──► konkrete Eingabe-/Fenster-/Render-Bibliotheken
```

Der Core bleibt damit unabhängig von der Darstellung.

---

## 4. Was aus den V1-Experimenten übernommen wird

### Core V1

Der abgeschlossene Core-V1-Milestone ist die aktuelle fachliche Referenz für
den Produktions-Core.

Seine validierten Konzepte dürfen in `src/core` weiterentwickelt werden.

### Viewport V1

Der abgeschlossene Viewport-V1-Test ist eine Referenz für die **Schnittstelle
zwischen Core und visueller Anwendung**.

Er beweist insbesondere, dass folgende Pipeline praktisch funktioniert:

```text
Scene
  ↓
Mesh
  ↓
Selection
  ↓
Operation
  ↓
Commit
  ↓
History
  ↓
Undo / Redo
  ↓
Viewport
```

Der V1-`app.py` ist jedoch ein Praxistest-Harness und kein unverändert zu
übernehmender Produktions-Viewport.

Insbesondere werden folgende Dinge nicht automatisch übernommen:

- monolithische Event-/Rendering-Logik aus `app.py`
- Demo-Szene
- experimenteller Einstiegspunkt
- V1-spezifische Testverkabelung

Einzelne bewährte Konzepte wie Kamera, Picking und Rendering dürfen später in
eine passendere Produktionsstruktur überführt werden.

---

## 5. Bewusst noch nicht festgelegt

Folgende Fragen bleiben offen, bis weitere Anforderungen oder Experimente
sie ausreichend klären:

- Production-Fenster, Entry-Point und konkrete Draw-Call-Integration
- konkrete Event-/Input-Architektur des Fensters (für `Application` beantwortet AD-027: Slot, `can_run`,
  Kommandotabelle; offen bleibt, welche Klicks ein künftiges Panel vor dem Slot nimmt, GUI_STAGE1_HUD §5 Q4)
- UI-Framework bzw. UI-Architektur
- Dokument-/Projektverwaltung auf Application-Ebene
- genaue Aufteilung zukünftiger Systeme wie Animation, Rigging, Morphs und
  Deformation

Insbesondere werden diese Bereiche **nicht vorsorglich als leere Top-Level-
Ordner angelegt**, nur weil sie irgendwann benötigt werden könnten.

---

---

## 6. Architekturprinzipien

### Kleine, echte Grenzen statt künstlicher Abstraktionen

Neue Abstraktionen werden eingeführt, wenn eine konkrete Verantwortung oder
mehrere reale Implementierungen sie rechtfertigen – nicht nur als Vorsorge.

### Experimente dürfen pragmatisch sein

Ein Experiment darf bewusst einfacher oder stärker gekoppelt sein, wenn das
den Praxistest beschleunigt.

Ein erfolgreicher Experiment-Code wird deshalb nicht automatisch zum
Produktionsdesign erklärt.

### Core bleibt unabhängig

Die fachliche Modell- und Operationslogik soll unabhängig von der konkreten
Darstellung und Bedienoberfläche bleiben.

### Architekturentscheidungen dokumentieren

Wenn eine offene Frage entschieden wird, soll die Entscheidung in der
Architekturdokumentation festgehalten werden, damit sie nicht ausschließlich
im Chat-Kontext existiert.

### Nicht vorschnell skalieren

Bekannte zukünftige Anforderungen werden bei der Architektur berücksichtigt,
aber zukünftige Systeme werden nicht vollständig vorimplementiert.

---

## Status

**Status: aktuelle Produktionsarchitektur, Stand nach Gate 3/5/6/7; Application-Schicht nach AD-027 (2026-10-30).**

Core V1 und Viewport V1 bleiben Referenzen. Die implementierten Grenzen unter
`src/` sind aktuell, während künftige Produktbereiche weiterhin erst aus
validierten Anforderungen abgeleitet werden.
