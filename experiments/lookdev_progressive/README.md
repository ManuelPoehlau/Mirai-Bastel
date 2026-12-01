# LookDev: Stage-0-Sonde für progressive Verfeinerung (2026-11-30)

**Status:** Experiment, kein Production-Code. Es ist die Stufe 0 der
[Neubewertung](../../docs/research/LOOKDEV_PROGRESSIVE_RENDERING_GPU_CPU_REASSESSMENT_2026-12-01.md) (§10.1, Zeilen
E-1 bis E-5). **Kein Eingriff in `src/`, `tests/`, `config/` oder Szenen:** Standbild, Akkumulator, Kamera-Jitter und
wandernder Key existieren nur im eigenen Prozess.
**Container-Lauf erledigt (2026-12-01):** E-5 vollständig (24 Bildsätze): **der ganze wandernde Key (JKF16) schlägt
S9 in 24 von 24 Sätzen, die Karte allein (JK) nicht**; gemittelt werden muss mit rückgängig gemachter Tonkurve. E-1
bis E-4 als Funktionsprüfung. Ergebnis unten. **Referenz-PC gelaufen (2026-12-01):** alle Schwellen erreicht -
[`RESULTS_REFERENCE_PC_2026-12-01.md`](RESULTS_REFERENCE_PC_2026-12-01.md), Auswertung in der Bewertung §14.
**Stufe 1 in Production (2026-12-01, AD-040 §15.10):** das Standbild lebt jetzt in `src/viewport/lookdev_stored.py`;
der Raum setzt den Key in jedem Tick. Seitdem blendet schon die Zeile „lookdev still“ (und E-2 „frame“) das
Production-Standbild ein; „lookdev still stored“ legt nur noch das Experiment-Standbild darüber. Für §15.9 Punkt 2 reicht
`probe.py --rows e1`: „lookdev still“ muss auf den Wert von „stored“ fallen.
**Stufe 2 in Production (2026-12-01, AD-040 §15.11):** der Akkumulator lebt in `src/viewport/lookdev_accum.py`
(Jitter und Mittelwert aus diesem Experiment übernommen). Die neue Zeile `probe.py --rows s2` misst die gebaute
Verfeinerung (§15.9 Punkt 3); sie läuft nicht im Standardlauf mit. Bei „In Ruhe verfeinern“ zeigen die E-1-Zeilen
„lookdev still maximal“ jetzt die Production-Verfeinerung (eingeblendet, sobald fertig).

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
| `probe.py` | E-1 bis E-4 für den Referenz-PC (Zeilen und Messweise im Docstring); seit AD-040 §15.11 auch `--rows s2`: die gebaute Verfeinerung (Stufe 2) aus `src/` |
| `images.py` | E-5 im Container: P, S9, `JK<n>` (nur die Karte wandert), `JKF<n>` (der ganze Key wandert), jeweils linear gemittelt, `-post` (8 Bit, sRGB dekodiert gemittelt), `-inv` (8 Bit, zusätzlich die Tonkurve rückgängig: der empfohlene Akkumulator, braucht RGBA16F) und `-enc` (kodiert gemittelt: L-1), gegen REF; `--spec` mit Glanz. Baut auf `lookdev_pcss/compare.py` und `lookdev_diffuse_area/run_compare.py` auf; Bildnamen wie dort, also liest `lookdev_pcss/analyze.py` sie |
| `progressive_gl.py` | GL-Bausteine: `StoredFrame` (Farbe + Tiefe, `copytex` oder `blit`), `Accumulator` (RGBA16 / RGBA16F, `blend` / `pingpong`, `post` / `inv`, Mittel in linearem Licht), `Stamps` (`GL_TIMESTAMP`), `timed`; Prozess-Haken `CameraJitter` (Projektion) und `KeyJitter` (eigene 1024²-Karte) |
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

**E-5 (24 Bildsätze, 1024 × 768, diffus, gegen REF mit 32 Richtungen; Quelle `d834412` + Experiment, `src/`-Baum
`512f8631e6` = `HEAD:src`).** Mittlerer Fehler (Luminanz, 0–255):

| | P (S1) | S9 | JK32 nur Karte | JK32-inv | **JKF8** | **JKF16** | JKF16-post | **JKF16-inv** | JKF16-enc |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| alle 24 | 2.87 | 1.83 | 3.03 | 3.03 | **1.47** | **0.75** | 1.69 | **0.75** | 5.54 |
| Größe 0.25 | 1.79 | 0.87 | 0.58 | 0.59 | 0.67 | 0.31 | 0.42 | 0.32 | 1.45 |
| Größe 0.45 | 3.13 | 1.72 | 1.47 | 1.48 | 1.29 | 0.65 | 1.04 | 0.62 | 3.52 |
| Größe 1 | 3.71 | 2.91 | 7.02 | 7.02 | 2.43 | 1.30 | 3.62 | 1.30 | 11.66 |
| > 8/255 dunkler als REF | 2.9 % | 2.6 % | 14.2 % | 14.2 % | 2.3 % | 0.7 % | 4.4 % | 0.7 % | 24.8 % |
| neues Licht (`new+`) | 0 | 0.96 % | 0.01 % | 0.01 % | 0.61 % | 0.05 % | 0 | 0.05 % | 0 |

- **S9 = 1.83** wie in der PCSS-Bewertung: Die Studie reproduziert deren Zahlen.
- **Nur die Karte wandern lassen (JK) taugt nicht:** zu dunkel (14–17 % der Pixel), und mit mehr Proben schlechter
  (JK8 2.81 → JK32 3.03), also ein systematischer Fehler. Grund [H, durch die Zahlen gestützt]: Die Schattierung
  behält den zentralen Key mit dem Band von „Weiches Licht“ jenseits des Terminators, und jede harte Karte aus einer
  schrägeren Richtung verschattet dasselbe Band noch einmal (doppelt gezählter Horizont); dazu der kleine Lift der
  vollen Auflösung (PCSS-Bewertung `K16c-bl0`).
- **Den ganzen Key wandern lassen (JKF) trägt:** JKF16 0.75 (S9 1.83), in **24 von 24** Sätzen besser als S9,
  bei Größe 1 1.30 statt 2.91, kaum neues Licht. JKF8 ist mit 1.47 schon besser als S9.
- **Wie gemittelt wird, entscheidet mit:** `-inv` (Tonkurve pro Frame rückgängig, dann mitteln) gibt aus 8-Bit-Frames
  exakt das lineare Ergebnis (0.75); `-post` (nur sRGB dekodiert) verliert den Unterschied der Tonkurve (1.69);
  kodierte Werte mitteln (`-enc`, L-1) ist 7-mal schlechter (5.54).
- **Sichtbar, aber nicht im Mittelwert:** JKF16 zeigt bei großem Key (Größe 1) in breiten Halbschatten leichte Stufen
  (16 harte Schatten übereinander); REF mit 32 ist glatt. Für große Keys braucht es eher 32 Proben.

**Mit Glanz (`--spec`, 24 Sätze, 2026-12-01):** P 3.30, S9 2.30, JK32-inv 3.53, JKF8 1.50, **JKF16-inv 0.79**
(24 von 24 besser als S9), JKF16-post 1.75, JKF16-enc 5.59. Auf Creature Skin* ist der Glanz des Keys schwach und im
Bild kein Unterschied zu sehen; ein deutlich glänzendes Material ist nicht dabei. Bilder in `out_spec/`.

![Manus Ansicht, Creature Skin*, Größe 0.45 (oben) und 1 (unten): P, S9, JK32, JKF16-inv, REF](../../docs/research/lookdev_progressive_assets_2026-12-01/manu_creature_skin_jittered_key.png)

**E-1 bis E-4 (Funktionsprüfung, `--quick`; keine gültigen Zeiten):** alle 25 Zeilen laufen, `glGetError` 0.
- E-2: Das Einblenden gibt das Bild exakt zurück (Farbe 0/255), die Tiefe auf 2 Einheiten von 2^-24 (beide
  Kopierwege). Der Wire-Overlay über dem eingeblendeten Standbild ist pixelgleich mit dem normalen Frame (0/255 auf
  31 841 Wire-Pixeln).
- E-1: Im Standbild-Modus wurde 1-mal gerechnet und 538-mal eingeblendet (die Signatur blieb gleich).
- E-3: alle sechs Kombinationen ohne GL-Fehler, Anzeige ≤ 1/255 vom NumPy-Mittel (llvmpipe; der Treiberfehler ist
  eine Frage an die 9800 GTX).
- E-4: Die Karte des Raums wurde von den Proben mit wanderndem Key nie neu gerechnet (L-8).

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
