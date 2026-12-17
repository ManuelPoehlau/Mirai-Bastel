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

## Anleitung für Manu (Windows 10, Python 3.12.10)

Alles in PowerShell, im Repo-Ordner. Mirais eigenes `.venv312` wird nicht angefasst.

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

**Optional:**

- Eigenes Video analysieren (offline, jedes Bild): `python analyze_video.py mein_video.mp4 --calib results\calibration_<zeit>.json`
- Handy-Aufnahme aus dem Darts-Programm analysieren: `python analyze_video.py <Pfad>\session.mkv --res 640x480 --calib results\calibration_<zeit>.json`.
  Jedes Bild bekommt seine echte Zeit aus der Datei (nicht Bildnummer/fps). Die letzte Ausgabezeile sagt, wie gleichmäßig die
  Bilder kamen (Median, gebündelte Bilder, Lücken) und wie weit die alte Rechnung daneben gelegen hätte.
- Aufnahme ohne MediaPipe abspielen (zwei Comic-Augen folgen den Daten): `python replay.py recordings\<datei>.csv`
- Unit-Tests: `pip install pytest`, dann `python -m pytest tests -q`

Aufräumen: Ordner `.venv-mp`, `models`, `results`, `recordings` löschen. Sonst bleibt nichts zurück.

## Files

| File | What it is |
|---|---|
| `smoke_test.py` | step 0: import, model load, one IMAGE-mode inference (test portrait or one webcam frame); proves the build runs on this CPU |
| `tracker.py` | the prototype: webcam, video or phone (`--phone`, `--phone-start`), VIDEO / LIVE_STREAM / IMAGE mode, overlay + value panel, resolution keys, neutral calibration, recording |
| `benchmark.py` | resolutions × modes × duration; capture / convert / inference / post / draw split, FPS (mean, 1-s min/max), latency, CPU, RSS, face rate, jitter, degradation (thirds, 30-s windows), `--soak`; JSON + Markdown |
| `eye_test.py` | guided protocol (20 steps), the same frames at 640×480 / 480×360 / 320×240; separability d', blink count, wink side check, head-sweep coupling; writes the per-person calibration; `--video` re-analyses a recorded protocol |
| `analyze_video.py` | offline video file → export, every frame, each frame's own container time (`--time grid` = frame number / fps), timing regularity in the meta file, reports speed relative to real time |
| `phone_source.py` | phone camera via the Darts capture service: pulls the newest frame from `\\.\pipe\ScrcpyDartTrainerFrames` (`FrameFeedServer.hpp`), `--probe` measures delivery without MediaPipe; `--start` starts the service if needed (MSYS2 DLL path) and sends CONFIGURE/START like the Darts AHK; `PhoneSource` is the `tracker.py --phone` source (capture-time timestamps, frame = seq, waits and reconnects instead of ending) |
| `replay.py` | plays an export without MediaPipe (proves recorded data stand alone) |
| `gaze.py` | this spike's maths: iris position in the eye frame, calibration, lid closure, blendshape gaze, head angles from the matrix (pure NumPy) |
| `export.py` | the proposed `mirai-face-track/0` CSV + `.meta.json` format, writer and reader |
| `pipeline.py` | one frame → timed values for all three MediaPipe running modes |
| `common.py`, `overlay.py` | model download (pinned, SHA-256 checked), camera, meters, statistics; drawing |
| `example/` | example export (90 frames of a synthetic clip of MediaPipe's test portrait: eyes do not move, uncalibrated – format example only) |
| `tests/test_gaze_export.py` | conventions, resolution/roll invariance, calibration, head-angle round trip, export round trip (no MediaPipe) |
| `tests/test_video_timing.py` | `analyze_video.py` frame times on a variable-rate MKV built like the Darts `session.mkv` (`tests/data/vfr_gaps.mkv`, 6 KB; needs OpenCV) |
| `tests/test_phone_source.py` | frame-pipe protocol (64-byte header, partial reads, padded stride, timeouts), skip/size counting, CONFIGURE line, tracker source (times, seq, timeouts, reconnect), session STOP only when it started one – against an in-process fake server |

`models/`, `results/`, `recordings/` are git-ignored. Tests: `pytest experiments/face_tracking_mediapipe/tests -q`
(only when this folder changed; NumPy, plus OpenCV for the video-timing test).
