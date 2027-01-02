# Startskripte (Windows)

Doppelklicken oder etwas daraufziehen. Jedes Skript nimmt direkt das richtige Python, ohne „Activate“ und ohne
venv-Umschalten. Die beiden venvs bleiben getrennt: Mirai läuft mit `.venv312` im Repo-Ordner, MediaPipe mit
`experiments\face_tracking_mediapipe\.venv-mp` (einmalig anlegen: README dort, Schritt 1). MediaPipe kommt so nie in
Mirais Umgebung.

| Skript | Was es tut | Python |
|---|---|---|
| `Mirai starten.bat` | startet Mirai (`src\main.py`) | `.venv312` |
| `Video analysieren.bat` | Video daraufziehen (Doppelklick = neueste Darts-`session.mkv`): macht die Arbeitskopie für Mirai (`<video>_ref.mp4`, 720 Zeilen, 30 Bilder/s) und analysiert genau diese (`recordings\<video>.csv` + `.facemesh.npz`). Am Ende stehen die Pfade zum Laden in Mirai da. | `.venv-mp` |
| `Keys schreiben.bat` | gespeicherte Szene daraufziehen: schreibt `<Szene>_tracked.mirai.json` aus `recordings\session.csv` | `.venv312` |
| `Live-Tracker Handy.bat` | Live-Tracker mit deinem Handy (Frontkamera hochkant), `Q` beendet | `.venv-mp` |
| `Live auf Gollum.bat` | wie der Live-Tracker, schickt aber jedes Ergebnis an das laufende Mirai (Animation, Abschnitt „Live-Vorschau“, Haken „Live“), `Q` beendet | `.venv-mp` |

Bequem: Rechtsklick auf ein Skript → „Senden an“ → „Desktop (Verknüpfung erstellen)“. In den Eigenschaften der
Verknüpfung kann man hinten am „Ziel“ weitere Schalter anhängen, z. B. beim Live-Tracker
`--calib results\calibration_<zeit>.json`, bei „Keys schreiben“ `--pitch`.

Die Arbeitskopie wird nur neu gemacht, wenn sie fehlt oder nicht zu genau diesem Video passt (kleine Datei `*_ref.mp4.source` daneben merkt sich Name, Größe und Zeit des Videos); ein `*_ref.mp4` wird direkt
analysiert. ffmpeg wird im PATH oder unter `C:\ffmpeg\bin\ffmpeg.exe` gesucht.

**Andere Pfade:** Liegt ein venv oder ffmpeg woanders, eine Datei `start\lokal.cmd` anlegen (nicht in git), z. B.:

```bat
set "MIRAI_PYTHON=D:\venvs\mirai\Scripts\python.exe"
set "MP_PYTHON=D:\venvs\mp\Scripts\python.exe"
set "FFMPEG=D:\tools\ffmpeg\bin\ffmpeg.exe"
```
