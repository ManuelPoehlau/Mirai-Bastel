# LookDev: Stage-0-Sonde für progressive Verfeinerung (2026-11-30)

**Status:** Experiment, kein Production-Code. Es ist die Stufe 0 der
[Neubewertung](../../docs/research/LOOKDEV_PROGRESSIVE_RENDERING_GPU_CPU_REASSESSMENT_2026-12-01.md) (§10.1, Zeilen
E-1 bis E-5). **Kein Eingriff in `src/`, `tests/`, `config/` oder Szenen:** Standbild, Akkumulator, Kamera-Jitter und
wandernder Key existieren nur im eigenen Prozess.
**Container-Lauf erledigt (2026-11-30):** E-5 vollständig (24 Bildsätze), E-1 bis E-4 als Funktionsprüfung; Ergebnis
unten. **Referenz-PC offen:** `probe.py` (E-1 bis E-4, etwa 5 Minuten).

## Was jede Zeile entscheidet

| Zeile | Frage | Weiter, wenn |
|---|---|---|
| **E-1** echte Schleife | Was kostet ein ruhendes LookDev-Bild heute pro Sekunde (GPU-Anteil, Hauptthread, Prozess-CPU), und wie viel davon spart das gespeicherte Standbild? | Ausgangswert; „lookdev still stored“ deutlich unter „lookdev still“ |
| **E-2** Kopie und Einblenden | Kosten der Kopie von Farbe und Tiefe und des Einblendens; gibt das Einblenden das Bild exakt zurück, und sitzt der Wire-Overlay darauf richtig? | Einblenden ≤ 1 ms GPU, jede Kopie ≤ 1 ms GPU; Farbe 0/255; Wire 0/255 |
| **E-3** Akkumulator | Bleibt ein bildschirmgroßes `GL_RGBA16`- oder `GL_RGBA16F`-Ziel 600 Frames lang stabil (der bekannte Treiberfehler bei FBO-gerenderten Float-Cubes)? | mindestens ein Format ohne GL-Fehler in beiden Größen, Anzeige ≤ 1/255 vom NumPy-Mittel |
| **E-4** eine Verfeinerungs-Probe | Was kostet eine Probe mit Kamera-Jitter, mit wanderndem Key (nur die Karte) und mit ganzem wanderndem Key? Gibt es die GPU-Leerlaufblase nach dem Tiefen-Pass (R-4)? Bleibt die Karte des Raums gecacht (L-8)? | Wand-Zeit pro Probe ≤ 50 ms (SubD 1, Nahansicht) |
| **E-5** Bild (Container) | Kommt der wandernde Key der 32-Key-Referenz näher als S9? Welche Form (nur Karte / ganzer Key), und wie groß ist der Fehler beim Mitteln kodierter Werte (L-1)? | die beste `-post`-Form ≤ S9 (und ≤ 1.83/255), nicht mehr neues Licht als S9 |

## Dateien

| Datei | Was |
|---|---|
| `probe.py` | E-1 bis E-4 für den Referenz-PC (Zeilen und Messweise im Docstring) |
| `images.py` | E-5 im Container: P, S9, `JK<n>` (nur die Karte wandert), `JKF<n>` (der ganze Key wandert), jeweils linear gemittelt, `-post` (8 Bit, dekodiert gemittelt: der geplante Akkumulator) und `-enc` (kodiert gemittelt: L-1), gegen REF. Baut auf `lookdev_pcss/compare.py` und `lookdev_diffuse_area/run_compare.py` auf; Bildnamen wie dort, also liest `lookdev_pcss/analyze.py` sie |
| `progressive_gl.py` | GL-Bausteine: `StoredFrame` (Farbe + Tiefe, `copytex` oder `blit`), `Accumulator` (RGBA16 / RGBA16F, `blend` / `pingpong`, Mittel in linearem Licht), `Stamps` (`GL_TIMESTAMP`), `timed`; Prozess-Haken `CameraJitter` (Projektion) und `KeyJitter` (eigene 1024²-Karte) |
| `progressive_math.py` | reine Helfer: Halton, Projektionsversatz, sRGB, Mittelungsarten, Kappe der Key-Richtungen (dieselbe wie REF), Schwellen |
| `tests/` | kopflos (Mathematik, Kommandozeilen) und GL unter xvfb (Standbild bitgleich, Akkumulator = NumPy-Mittel in allen vier Formen, GL-Zustand unverändert) |
| `out/` | gitignored: Bilder, Sheets, `metrics.json`, `log.txt` von `images.py` |

## Befehle (Container)

```bash
python -m pytest experiments/lookdev_progressive/tests -q
xvfb-run -a python -m pytest experiments/lookdev_progressive/tests -q
```

```bash
xvfb-run -a python experiments/lookdev_progressive/probe.py --quick
```

```bash
xvfb-run -a python experiments/lookdev_progressive/images.py
python experiments/lookdev_pcss/analyze.py experiments/lookdev_progressive/out
```

`--quick` ist nur eine Funktionsprüfung (llvmpipe-Zeiten sind keine GPU-Zeiten). `images.py --camera-jitter` gibt
jedem gemittelten Bild zusätzlich die Halton-Kamera-Versätze (REF eingeschlossen).

## Befehle (Referenz-PC, PowerShell, Repo-Wurzel, `.venv312`)

Vorher: NVIDIA-Systemsteuerung → „3D-Einstellungen verwalten“ → Globale Einstellungen → Energieverwaltungsmodus
„Maximale Leistung bevorzugen“ (REFERENCE_HARDWARE §2). Für E-1 öffnet sich ein Fenster für etwa 2 Minuten: nicht
verdecken, nicht minimieren.

```powershell
git pull
$py = (Resolve-Path .\.venv312\Scripts\python.exe).Path; git rev-parse --short=10 HEAD; git status --short
```

```powershell
& $py experiments\lookdev_progressive\probe.py | Tee-Object -FilePath lookdev_progressive_stage0.txt
```

Bitte die ganze Ausgabe zurückgeben. Einzelne Zeilen gehen mit `--rows e1` (oder `e2,e4`, `e3`).

**Optional (Lüfter / Temperatur):** GPU-Z → „Sensors“ → „Log to file“ während E-1 an. Die Zeilen „lookdev still“
und „lookdev still stored“ laufen je 8 s nacheinander; der Log zeigt, ob Last, Takt und Temperatur beim Standbild
sinken. Das ist kein Muss; E-1 misst die GPU- und CPU-Anteile selbst.

## Container-Ergebnis (2026-11-30, llvmpipe)

*(wird nach dem E-5-Lauf eingetragen)*

## Grenzen

- **Auto (LD-3a) verfälscht Bildvergleiche in llvmpipe.** Die Maschinen-Einstellung steht ab Werk auf „Auto“; Auto
  misst die GPU-Zeit interaktiver Frames und stuft bei > 12 ms herunter. In llvmpipe ist jeder 1024×768-Frame
  langsamer, also fällt der Raum nach etwa 30 Frames auf „Mittel“ (ohne S9) - still, ohne Fehler. Gefunden im ersten
  E-5-Lauf (2026-11-30: S9 = P ab dem zweiten Bildsatz); `images.py` setzt deshalb fest „Hoch“ und prüft vor jedem
  Satz, dass S9 gezeichnet wurde. **Dasselbe betrifft `lookdev_pcss/compare.py` und `lookdev_diffuse_area/run_compare.py`,
  wenn sie nach LD-3a (`2151c2e`) erneut laufen** - ihre gespeicherten Ergebnisse stammen von davor und gelten.

- **E-1 zeichnet weder HUD noch ImGui.** Die App zeichnet beides zusätzlich; deren Kosten misst keine Sonde.
- **Die GPU-Zeiten enthalten vermutlich Leerlauf** (AD-040 §14.6 Befund 6). E-4 misst ihn als „bubble“; E-1s
  „GPU busy“ ist deshalb eine Obergrenze.
- **Die eigene Abfrage um `Viewport.render` lässt den Timer des Raums aussetzen** (Abfragen verschachteln nicht). Auto
  bewegt sich in E-1 also nicht; jede Stufe ist fest gesetzt.
- **1920 × 1080 nur in E-3** (offscreen). Das versteckte Fenster ließ sich unter Windows nicht vergrößern (AD-040
  §14.6 Befund 9).
- **E-5 misst nur den diffusen Anteil** wie die PCSS-Studie (ohne Glanz). Der Glanz des ganzen wandernden Keys (`JKF`)
  wäre ein Flächenlicht-Glanz, nicht der heutige; das zeigt erst ein Bild mit Glanz.
