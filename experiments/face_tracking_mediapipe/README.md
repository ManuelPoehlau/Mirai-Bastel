# MediaPipe Face Landmarker – Machbarkeit auf dem Referenz-PC (Spike 2026-12-17)

Type B research spike. Frage: Liefert Googles MediaPipe Face Landmarker auf dem Q9550 (nur CPU, SSE4.1, kein AVX)
stabile Gesichts- und Augendaten, als optionale Referenz- und Augen-Animationsquelle für Mirai? **Isoliert:** eigenes
venv, nichts in `src/`, keine neue Abhängigkeit in Mirais `requirements*.txt`, keine Mirai-Integration.

- Bericht mit Befunden und Empfehlung: [`docs/research/MEDIAPIPE_FACE_TRACKING_FEASIBILITY_2026-12-17.md`](../../docs/research/MEDIAPIPE_FACE_TRACKING_FEASIBILITY_2026-12-17.md)
- Referenz-PC: [`docs/architecture/REFERENCE_HARDWARE.md`](../../docs/architecture/REFERENCE_HARDWARE.md)
- Status: Prototyp fertig und im Container durchgelaufen. **Referenz-PC offen** (Starttest, Benchmark, Augen-Test).
- Handykamera als Quelle ([Audit](../../docs/research/PHONE_CAMERA_MEDIAPIPE_SOURCE_AUDIT_2026-12-17.md)): Phase 1
  (`analyze_video.py` mit echten Bildzeiten) gebaut; Phase 2 (`phone_source.py --probe`) auf dem Referenz-PC getestet
  (2026-12-17: 29,3 von 29,4 Bildern/s abgeholt, Alter p95 < 1 ms, nicht gespiegelt). Phase 3 (`tracker.py --phone`)
  auf dem Referenz-PC getestet (2026-12-17: Gesicht live erkannt, Handy 30 Bilder/s, Tracker 16,5/s bei 480×640,
  Zeitstempel streng steigend, Bild kommt nach USB-Abziehen von selbst zurück).
  Zeiten aus dem Container stehen nicht für den Q9550.
- **Phase 4 (Messung, Validierung):** Augen-Test und Benchmark können jetzt das Handy, dazu ein Blitz-Latenztest.
  Zwei Messsitzungen für den Referenz-PC stehen unten unter „Phase 4“. Bericht §12.

## Anleitung für Manu (Windows 10, Python 3.12.10)

Alles in PowerShell, im Repo-Ordner. Mirais eigenes `.venv312` wird nicht angefasst.

**Ohne venv-Umschalten (ab 2026-12-19):** Für den Alltag gibt es Startskripte in [`start\`](../../start/README.md)
(„Mirai starten“, „Video analysieren“, „Keys schreiben“, „Live-Tracker Handy“). Sie rufen das Python des richtigen
venvs direkt auf, ohne `Activate`. Die Befehle unten bleiben für Tests mit besonderen Schaltern.

**1. Eigenes venv anlegen und installieren (einmalig, ca. 125 MB Download)**

```powershell
cd experiments\face_tracking_mediapipe
py -3.12 -m venv .venv-mp
.\.venv-mp\Scripts\Activate.ps1
python --version          # muss 3.12.10 zeigen
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Falls `py -3.12` fehlt: statt `py -3.12` den vollen Pfad zur 3.12-`python.exe` nehmen (die aus PyCharm).
Falls PowerShell das Aktivieren verweigert: einmal `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

**2. Starttest (5 Minuten) – entscheidet, ob es überhaupt weitergeht**

```powershell
python smoke_test.py
```

- Endet mit `ERGEBNIS: MediaPipe laeuft auf dieser CPU.` → weiter mit 3.
- Fenster/Prozess bricht **ohne** Python-Fehlermeldung ab, oder „Illegal instruction“ → der Prozessor kann einen
  Befehl nicht, den dieser Build braucht. Dann bitte die letzte Ausgabe schicken; Schritt 3–5 entfallen.
- Danach noch einmal mit der Webcam: `python smoke_test.py --camera 0`

**3. Live-Tracker ansehen (5 Minuten)**

```powershell
python tracker.py
```

Links das Kamerabild mit Augenkontur (grün), Iris (gelb), Augenwinkel-Linie (orange). Rechts FPS, Zeiten, CPU,
Speicher, die Blickwerte (grün = aus den Landmarks berechnet, gelb = MediaPipes eigene Blendshapes) und der Kopf.
Tasten: `Leertaste` Tracking an/aus · `1` `2` `3` `4` = 640×480 / 480×360 / 320×240 / 1280×720 · `C` geradeaus in
die Kamera schauen und drücken = Nullpunkt · `R` Aufnahme an/aus · `M` Vorschau spiegeln · `D` alle Punkte · `Q` Ende.
Webcam nicht gefunden: `--camera 1`, oder `--backend msmf`.

**4. Benchmark (ca. 4 Minuten, still sitzen und in die Kamera schauen)**

```powershell
python benchmark.py
python benchmark.py --modes live_stream          # MediaPipes asynchroner Modus, ca. 4 Minuten
python benchmark.py --soak 600 --res 480x360     # 10 Minuten: wird es mit der Zeit langsamer?
```

**5. Augen-Test (ca. 2,5 Minuten) – der wichtigste Teil**

```powershell
python eye_test.py
```

Das Fenster sagt an, wohin du schauen sollst (links/rechts/oben/unten, halb, zur Nase, blinzeln, zwinkern, halb
schließen, Kopf drehen mit Blick auf die Kamera). Pro Schritt 2 s zum Hinschauen, dann 3 s Aufnahme (roter Punkt).
„Links“ heißt immer **deine eigene** linke Seite. Am Ende entsteht auch eine Kalibrierung für dich.
Der Test rechnet jedes Bild in drei Auflösungen. Zeigt die untere Zeile weniger als ca. 8 Bilder/s, den Test bitte
zusätzlich einmal mit `python eye_test.py --no-multi-res` laufen lassen (sonst fallen kurze Lidschläge durch).

**6. Zurückschicken:** den ganzen Ordner `experiments\face_tracking_mediapipe\results\` (kleine `.json`/`.md`-Dateien).
Die Videos in `recordings\` bleiben auf deinem PC (dein Gesicht); sie sind nur für eine spätere Nachauswertung.

**Handykamera über das Darts-Programm (Phase 2, ohne MediaPipe)**

Voraussetzung: `rbe_capture_service.exe` aus dem Darts-Repo (Branch `master`, ab PR #4) ist neu gebaut. Mit `--start`
startet der Probe den Dienst selbst, wenn er noch nicht läuft (wie das Darts-AHK: Pfade wie in `CaptureIpc.ahk`, MSYS2-DLLs
aus `C:\msys64\ucrt64\bin`). Läuft schon eine Sitzung aus dem AHK-Tool, gelten deren Einstellungen (Größe usw.).

```powershell
python phone_source.py --probe 60 --start --facing front --size 640x480
python phone_source.py --probe 60 --start --facing front --size 640x480 --sleep-ms 200
python phone_source.py --probe 60 --start --facing front --size 1280x720
```

- `--start` schickt dem Dienst `CONFIGURE` (Frontkamera, Größe, 30 fps, Ringpuffer 1 s) und `START`, am Ende `STOP`.
  Ohne `--start` nimmt der Probe die Session, die schon läuft (z.B. per F7 aus dem Darts-Programm).
- Ergebnis: `results\phone_probe_<zeit>.json` (Zahlen) und `.png` (erstes Bild). Auf dem Bild prüfen: Gesicht aufrecht?
  Ein Zettel mit „LINKS“ lesbar (nicht gespiegelt)? Liegt das Gesicht quer: mit `--orientation 90` (oder 270) wiederholen.
- Mit `--sleep-ms 200` tut der Probe so, als bräuchte MediaPipe 200 ms pro Bild. Dann muss „p95-Alter je Drittel“ in
  allen drei Dritteln gleich bleiben (keine Warteschlange), und „übersprungen“ steigt.
- Mehrere Geräte an adb: `--serial <id>` (aus `adb devices`).

**Face-Tracking live mit der Handykamera (Phase 3)**

```powershell
python tracker.py --phone-start --camera-id 1 --orientation 270 --size 640x480 --serial b88e1d73
#   ^ Manus Handy, Frontkamera hochkant (geprüft 2026-12-17: aufrecht, nicht gespiegelt)
python tracker.py --phone                                          # Sitzung läuft schon (AHK-Tool)
```

- Das Fenster ist dasselbe wie bei der Webcam. Zusatzzeile „Handy: Alter … verworfen … Warten …“: verworfen = Bilder,
  die MediaPipe nicht geschafft hat (das Handy wartet nie auf uns), Warten = Momente ohne neues Bild.
- Kommt kein Bild (Handy getrennt, Viewer pausiert), bleibt das Fenster offen und zeigt „WARTE AUF BILD“. Mit
  `--phone-start` startet der Tracker die Sitzung nach 5 s ohne Bild neu (alle 5 s, bis das Handy wieder da ist); ohne
  `--phone-start` die Sitzung im AHK-Tool neu starten. Q beendet; mit `--phone-start` wird die Sitzung gestoppt und ein selbst gestarteter Dienst beendet.
- Aufnahme (R): `t_ms` = Aufnahmezeit im Dienst (echte Abstände, Lücken sichtbar), `frame` = Bildnummer des Dienstes
  (Sprünge = verworfene Bilder). Die `.meta.json` nennt Quelle, Zeitbasis und `phone.frames_skipped`.
- Die Tasten 1–4 wirken hier nicht: die Größe kommt vom Handy (`--size`, oder im AHK-Tool). Hochformat (720×1280) wird
  nur kleiner angezeigt, MediaPipe bekommt das volle Bild.
- Kamera wie im AHK-Tool: `--camera-id <id>` (AHK-Liste: 1. Eintrag = 0, 2. = 2, 3. = 1) und `--orientation 90` für
  „Portrait“. Ist das Bild gespiegelt: `--flip` (spiegelt im Tracker, steht dann in der `.meta.json`). Der Darts-Viewer
  öffnet sich mit, er gehört zum Dienst.
- Abweichende Pfade: `--service-exe`, `--scrcpy-server`, `--scrcpy-version`, `--msys-bin`; mehrere Geräte: `--serial`.

## Phase 4 – Messsitzungen auf dem Referenz-PC (Handy)

Vorher: venv aktiv (`.\.venv-mp\Scripts\Activate.ps1`), im Ordner `experiments\face_tracking_mediapipe`, das
Darts-AHK-Tool **ohne** laufende Kamera-Sitzung (sonst gelten dessen Einstellungen). Handy wie beim Tracker-Test:
Frontkamera hochkant, etwa auf Augenhöhe direkt über/unter dem Bildschirm, ca. 50 cm vom Gesicht, Licht von vorn
(kein Fenster im Rücken). Jede Zeile ist ein Befehl; sie sind lang, bitte ganz kopieren.

**Sitzung 1 – Geschwindigkeit (ca. 35 Minuten, meist still in die Kamera schauen)**

1. Blitztest, 1 Minute: Handy so drehen oder halten, dass die Frontkamera **den Bildschirm** sieht. Der Bildschirm
   blinkt 30 s schwarz/weiß. Misst, wie lange ein Bild vom Bildschirm bis in den PC braucht.
   ```powershell
   python phone_source.py --flash 30 --start --camera-id 1 --orientation 270 --size 640x480 --serial b88e1d73
   ```
   Danach das Handy wieder in die normale Position.
2. Hauptlauf, ca. 7 Minuten: drei Größen × zwei Modi, je 1 Minute. Still sitzen, in die Kamera schauen, normal blinzeln.
   ```powershell
   python benchmark.py --phone-start --camera-id 1 --orientation 270 --size 640x480 --serial b88e1d73 --res 640x480,480x360,320x240 --modes video,live_stream
   ```
3. Ohne Fenster (was kostet das Anzeigen?), 1 Minute:
   ```powershell
   python benchmark.py --phone-start --camera-id 1 --orientation 270 --size 640x480 --serial b88e1d73 --res 640x480 --no-show
   ```
4. Ohne Blendshapes (was kosten MediaPipes eigene Augenwerte?), 1 Minute:
   ```powershell
   python benchmark.py --phone-start --camera-id 1 --orientation 270 --size 640x480 --serial b88e1d73 --res 640x480 --no-blendshapes
   ```
5. Stresstest 1280×720, 2 Minuten:
   ```powershell
   python benchmark.py --phone-start --camera-id 1 --orientation 270 --size 1280x720 --serial b88e1d73 --res 1280x720 --modes video,live_stream
   ```
6. Handy mit 15 statt 30 Bildern/s (entlastet den PC beim Entpacken), 1 Minute. Kommt kein Bild, diesen Schritt
   auslassen (das Handy kann die Rate dann nicht):
   ```powershell
   python benchmark.py --phone-start --camera-id 1 --orientation 270 --size 640x480 --fps 15 --serial b88e1d73 --res 640x480 --label "Handy 15 fps"
   ```
7. Dauertest, 10 Minuten (ruhig sitzen, darf auch mal wegschauen):
   ```powershell
   python benchmark.py --phone-start --camera-id 1 --orientation 270 --size 640x480 --serial b88e1d73 --soak 600 --res 640x480 --modes live_stream
   ```
   War in Schritt 2 „480x360 video“ um mehr als 3 FPS schneller als „640x480 video“, dann hier `--res 480x360`.

**Sitzung 2 – Augen (ca. 30 Minuten)**

1. Messen (Maßband, 2 Minuten): sichtbare **Breite des Bildschirms** in cm und **Abstand Augen–Bildschirm** in cm.
   Die Zahlen unten (`52`, `60`) durch deine ersetzen. Daraus rechnet der Test Grad pro Blickeinheit.
2. Augen-Test, ca. 5–8 Minuten, in deinem Tempo. Das Fenster zeigt die Anweisung und **wartet**, bis du sie gelesen
   hast. Dann **Leertaste**: du hast 2–3 s, die Bewegung zu machen, ein **hoher Ton** = Aufnahme läuft (3 s, Kopf-
   und Punkt-Schritte länger), **zwei tiefe Töne** = fertig, wieder auf den Bildschirm schauen. War ein Schritt
   daneben: **W** wiederholt ihn. „Links“ heißt immer deine eigene linke Seite. Beim weißen Punkt wird der Bildschirm
   schwarz: immer den Punkt ansehen, nur die Augen bewegen.
   Erster Lauf mit 1280×720 (die Nachauswertung rechnet daraus auch 640×480, 480×360 und 320×240 mit denselben
   Augenbewegungen):
   ```powershell
   python eye_test.py --phone-start --camera-id 1 --orientation 270 --size 1280x720 --serial b88e1d73 --screen-cm 52 --distance-cm 60
   ```
3. Kurz aufstehen, wieder hinsetzen, **zweiter Lauf mit 640×480** (zeigt, ob die Werte von Sitzung zu Sitzung gleich
   bleiben, und wie das Handy-eigene 640×480 abschneidet):
   ```powershell
   python eye_test.py --phone-start --camera-id 1 --orientation 270 --size 640x480 --serial b88e1d73 --screen-cm 52 --distance-cm 60
   ```
4. Nachauswertung jedes Bildes (offline, du musst nicht dabeisitzen; je Lauf ca. 10–15 Minuten). Am Ende von Schritt 2
   steht die fertige Zeile, etwa:
   ```powershell
   python eye_test.py --video recordings\eye_test_<zeit>.avi
   ```
   Für beide Aufnahmen (die 1280×720-Aufnahme braucht ca. 20 Minuten). Vergleicht live gegen offline und mehrere Auflösungen mit denselben Augenbewegungen.
5. Eigener Eindruck, 3–5 Minuten (optional, aber wertvoll): Tracker mit deiner Kalibrierung, frei umherschauen,
   blinzeln, zwinkern, Kopf drehen. **B** hält die letzten 3 s an (Rückblick): mit der Maus ziehen oder Pfeiltasten
   links/rechts durchgehen, B = wieder live; Tracking und Aufnahme laufen dabei weiter (`--review 5` = 5 s). Notiere in 2–3 Sätzen, was dir auffällt (folgen die Punkte? zittern sie? springt
   etwas beim Blinzeln?). Das ist dein Eindruck und wird im Bericht auch so genannt.
   ```powershell
   python tracker.py --phone-start --camera-id 1 --orientation 270 --size 640x480 --serial b88e1d73 --calib results\calibration_<zeit>.json
   ```

**Praxistest 1 – Augen in Mirai (offline, ca. 15 Minuten)**

1. Im Darts-Tool eine Aufnahme machen, Handy **auf Augenhöhe**, 20–30 s: umherschauen, blinzeln, zwinkern, Kopf
   drehen. Die Datei ist `session.mkv` im Sitzungsordner des Darts-Tools.
2. Die Aufnahme nach `C:\Users\Manuel\Projects\ScrcpyTrainer\Sessions` kopieren (oder dort im neuesten
   Sitzungsordner lassen) und die Werte herausziehen (venv `.venv-mp`, Ordner `experiments\face_tracking_mediapipe`).
   Ohne Angabe nimmt es die neueste `session.mkv` dort, 640×480 (hochkant) und deine neueste Kalibrierung:
   ```powershell
   python analyze_video.py
   ```
   Ergebnis: `recordings\session.csv` (+ `.meta.json`).
3. Keys in eine Kopie deiner Szene schreiben – mit **Mirais** Python (dem venv, mit dem du Mirai startest), im
   Repo-Ordner. Die Szene muss gespeichert sein und die Lider im Bone-Panel zugewiesen haben (sonst nur Blick-Keys):
   ```powershell
   python experiments\face_tracking_mediapipe\track_to_keys.py scenes\Gollum_Head_14.mirai.json
   ```
   Schreibt `Gollum_Head_14_tracked.mirai.json` daneben; das Original bleibt unverändert. Die erste Zeile sagt, in wie
   vielen Bildern der Blick gehalten wurde (Lid zu, kein Gesicht). Schalter: `--pitch` (auch
   oben/unten), `--gain 35` (Grad links/rechts pro Einheit), `--gain-y 20`, `--every-frame` (Key auf jedem Bild),
   `--lids blendshapes` (MediaPipes Blinzelwert statt der Punkte).
4. Arbeitskopie des Videos mit 30 Bildern/s: `python experiments\video_reference_spike\prepare_reference.py <Pfad>\session.mkv --height 720 --fps 30`
5. In Mirai: `_tracked`-Szene öffnen, Kamera-Panel → „Video laden …“ → die Arbeitskopie, abspielen. Video und Animation
   laufen in Mirai getrennt: Animationsbild N+1 = Videobild N.

**Zurückschicken:** den Ordner `results\` (`.json`/`.md`, klein) und deine Notiz aus Schritt 5. Die Videos in
`recordings\` bleiben auf deinem PC (dein Gesicht).

**Praxistest 2 – Kiefer in Mirai (offline, ca. 20 Minuten)**

Gleicher Ablauf wie Praxistest 1, jetzt schreibt `track_to_keys.py` zusätzlich den Kiefer-Regler „Öffnen“.
Voraussetzung: In deiner Szene ist im Bone-Panel, Abschnitt „Kiefer“, der Knochen `Kiefer` gewählt und „Offen
übernehmen“ gemacht, danach gespeichert. Sonst gibt es keine Kiefer-Keys, oder sie bewegen nichts. Das Werkzeug sagt
es dir dann.

1. Aufnahme wie in Praxistest 1, Handy auf Augenhöhe, 30–40 s. Der Mund muss am Anfang **einmal geschlossen** und
   irgendwann **einmal ganz weit offen** sein. Dazwischen: normal sprechen (z. B. bis zehn zählen), kauen, langsam
   öffnen und schließen, Mund zu bei gespannten Lippen, Kiefer offen bei geschlossenen Lippen (falls das geht),
   einmal den Kopf drehen und nicken, während der Mund offen ist.
2. Werte herausziehen, **mit dieser Version** (sie misst jetzt auch Kinn und Lippen): `python analyze_video.py`
3. Drei Varianten in drei Kopien schreiben (Mirais Python, im Repo-Ordner):
   ```powershell
   python experiments\face_tracking_mediapipe\track_to_keys.py scenes\Gollum_Head_14.mirai.json --out scenes\Gollum_Head_14_kiefer_mp.mirai.json
   python experiments\face_tracking_mediapipe\track_to_keys.py scenes\Gollum_Head_14.mirai.json --jaw chin --out scenes\Gollum_Head_14_kiefer_kinn.mirai.json
   python experiments\face_tracking_mediapipe\track_to_keys.py scenes\Gollum_Head_14.mirai.json --jaw lips --out scenes\Gollum_Head_14_kiefer_lippen.mirai.json
   ```
   - `mp` = MediaPipes eigener Wert „jawOpen“.
   - `kinn` = Abstand Kinn bis Nasenwurzel: der Kiefer selbst, egal was die Lippen machen.
   - `lippen` = Spalt zwischen den Lippen: bleibt bei geschlossenen Lippen auf 0, auch wenn der Kiefer offen ist.
   Jede Zeile sagt, welcher Wert als „zu“ und welcher als „offen“ genommen wurde. Bei `kinn` und `lippen` kommt das
   aus der Aufnahme selbst (der geschlossenste und der weiteste Moment). Wirkt alles zu schwach oder zu stark:
   `--jaw-closed <Zahl>` / `--jaw-open <Zahl>` mit Zahlen aus dieser Zeile. Bei `mp` sind es feste Werte (0,05 / 0,60).
   Zappelt der Kiefer: `--jaw-smooth 3`. Blick und Lider werden wie in Praxistest 1 mitgeschrieben.
4. In Mirai die drei Kopien nacheinander öffnen, das Video laden (wie Praxistest 1, Schritt 4–5) und vergleichen.

**Was mich interessiert:** Welche Variante passt am besten zum Video? Geht der Kiefer weit genug auf und ganz zu?
Zappelt er beim Sprechen? Was passiert beim Kopfdrehen und Nicken? Wie wirkt „Lippen zu, Kiefer offen“? Und ob der
Kiefer allein schon trägt oder ob sofort Mundformen (Lippen, Mundwinkel) fehlen.

**Optional:**

- Eigenes Video analysieren (offline, jedes Bild): `python analyze_video.py mein_video.mp4 --calib results\calibration_<zeit>.json`
- Handy-Aufnahme aus dem Darts-Programm analysieren: `python analyze_video.py <Pfad>\session.mkv --res 640x480 --calib results\calibration_<zeit>.json`.
  Jedes Bild bekommt seine echte Zeit aus der Datei (nicht Bildnummer/fps). Die letzte Ausgabezeile sagt, wie gleichmäßig die
  Bilder kamen (Median, gebündelte Bilder, Lücken) und wie weit die alte Rechnung daneben gelegen hätte.
- Aufnahme ohne MediaPipe abspielen (zwei Comic-Augen folgen den Daten): `python replay.py recordings\<datei>.csv`
- Unit-Tests: `pip install pytest`, dann `python -m pytest tests -q`

Aufräumen: Ordner `.venv-mp`, `models`, `results`, `recordings` löschen. Sonst bleibt nichts zurück.

## Face Mesh: das ganze 3D-Gesichtsnetz nach Mirai (AD-050)

`analyze_video.py` und die Aufnahme `R` im Tracker schreiben neben der CSV jetzt **`<name>.facemesh.npz`**: alle 478
Punkte jedes Bildes mit den echten Bildzeiten (Bilder ohne Gesicht ausdrücklich markiert, nichts aufgefüllt) und das
Dreiecksnetz von MediaPipe einmal. `--no-mesh` lässt es weg. CSV und `track_to_keys.py` bleiben unverändert.

In Mirai: Panel „Kamera“ › „Face Mesh“ › „Face Mesh laden ...“ – das Netz läuft mit der Zeit des geladenen Videos,
„Im Bild“ / „Frei“ / „Frontal“, „Bild einfrieren“ macht ein normales Objekt daraus. Am besten die Arbeitskopie
analysieren, die du auch in Mirai lädst. Praxistest und Details: [AD-050](../../docs/architecture/AD-050-FACE-MESH-REFERENCE.md) §11.
Ohne eigenes Video: `example\synthetic_face_mesh.facemesh.npz` (MediaPipes Durchschnittsgesicht, synthetisch bewegt;
neu erzeugen mit `python make_sample_face_mesh.py`). Die Tiefe ist MediaPipes Schätzung, keine Messung.

## Files

| File | What it is |
|---|---|
| `smoke_test.py` | step 0: import, model load, one IMAGE-mode inference (test portrait or one webcam frame); proves the build runs on this CPU |
| `tracker.py` | the prototype: webcam, video or phone (`--phone`, `--phone-start`), VIDEO / LIVE_STREAM / IMAGE mode, overlay + value panel, resolution keys, neutral calibration, recording, look-back of the last seconds (B, `--review`) |
| `benchmark.py` | resolutions × modes × duration; capture / convert / inference / post / draw split, FPS (mean, 1-s min/max), latency, CPU, RSS, face rate, jitter, degradation (thirds, 30-s windows), `--soak`; phone source (drops, frame age, capture-service CPU/RAM), `--no-blendshapes`; JSON + Markdown |
| `eye_test.py` | self-paced guided protocol (space bar per step, start/end tones, W redoes a step; 30 steps, main movements twice, jumping dot), webcam or phone (`--phone-start`); records every source frame; separability d' (also per eye), blink count, wink side check and cross-talk, neutral jitter/drift, repeatability, lid vs vertical gaze, blink spikes, head coupling, response delay, degrees per unit (`--screen-cm/--distance-cm`); writes the per-person calibration; `--video` re-analyses a recorded protocol, every frame, at three sizes |
| `analyze_video.py` | offline video file → export, every frame, each frame's own container time (`--time grid` = frame number / fps), timing regularity in the meta file, reports speed relative to real time |
| `phone_source.py` | phone camera via the Darts capture service (`--flash`: screen-to-PC latency with a blinking screen): pulls the newest frame from `\\.\pipe\ScrcpyDartTrainerFrames` (`FrameFeedServer.hpp`), `--probe` measures delivery without MediaPipe; `--start` starts the service if needed (MSYS2 DLL path) and sends CONFIGURE/START like the Darts AHK; `PhoneSource` is the `tracker.py --phone` source (capture-time timestamps, frame = seq, waits and reconnects instead of ending) |
| `track_to_keys.py` | **archived 2026-12-28** (AD-053 slice 3: the import in Mirai, section „Aufnahme“, replaces it; mappings in `src/mirai/capture/importer.py`) - Praxistest 1/2: a track CSV → gaze-pad, per-eye blink and jaw „Öffnen“ keys (`--jaw blendshape/chin/lips/off`) in a copy of a saved Mirai scene (Core `Animation`, AD-046; blink hold, key reduction); runs with Mirai's Python |
| `replay.py` | plays an export without MediaPipe (proves recorded data stand alone) |
| `gaze.py` | this spike's maths: iris position in the eye frame, calibration, lid closure, blendshape gaze, head angles from the matrix, jaw / lip opening from 3-D landmarks (pure NumPy) |
| `export.py` | the proposed `mirai-face-track/0` CSV + `.meta.json` format, writer and reader |
| `face_mesh_export.py` | AD-050: the `mirai-face-mesh/1` geometry export (`.facemesh.npz`: all 478 landmarks per frame, times, face flag, optional matrices, MediaPipe's tessellation once); streams to `.part`, packs on close |
| `make_sample_face_mesh.py` | writes the synthetic sample `example/synthetic_face_mesh.facemesh.npz` (MediaPipe's canonical face from the model bundle, animated and projected; 60 frames, 5 without a face, a dropped stretch, a burst) |
| `mirai_link.py` | `tracker.py --mirai`: each result as one UDP packet to a running Mirai on this computer (AD-053 §24, trial) |
| `pipeline.py` | one frame → timed values for all three MediaPipe running modes |
| `common.py`, `overlay.py` | model download (pinned, SHA-256 checked), camera, meters, statistics; drawing |
| `example/` | `synthetic_face_mesh.facemesh.npz` (AD-050 sample, synthetic) and an example export (90 frames of a synthetic clip of MediaPipe's test portrait: eyes do not move, uncalibrated – format example only) |
| `tests/test_face_mesh_export.py` | the geometry export: round trip, NaN rows, times, matrices, checks, Mirai's reader accepts it, CSV unchanged, the sample, MediaPipe's topology (when installed) |
| `tests/test_gaze_export.py` | conventions, resolution/roll invariance, calibration, head-angle round trip, export round trip (no MediaPipe) |
| `tests/test_video_timing.py` | `analyze_video.py` frame times on a variable-rate MKV built like the Darts `session.mkv` (`tests/data/vfr_gaps.mkv`, 6 KB; needs OpenCV) |
| `tests/test_validation.py` | Phase 4 tools: flash latency, frame grabber, portrait-aware sizes, phone drops in the benchmark, eye-test metrics (jumping-target delay, repeatability, per-eye signs, lid coupling, wink cross-talk, degrees per unit) on synthetic data |
| `tests/test_mirai_link.py` | the packet: `mirai_link.py` and Mirai's `capture/live_link.py` agree, newest only, nobody listening |
| `tests/test_phone_source.py` | frame-pipe protocol (64-byte header, partial reads, padded stride, timeouts), skip/size counting, CONFIGURE line, tracker source (times, seq, timeouts, reconnect), session STOP only when it started one – against an in-process fake server |

`models/`, `results/`, `recordings/` are git-ignored. Tests: `pytest experiments/face_tracking_mediapipe/tests -q`
(only when this folder changed; NumPy, plus OpenCV for the video-timing test).
