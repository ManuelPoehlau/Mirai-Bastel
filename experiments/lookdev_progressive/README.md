# LookDev: Stage-0-Sonde für progressive Verfeinerung (2026-11-30)

**Status:** Experiment, kein Production-Code. Es ist die Stufe 0 der
[Neubewertung](../../docs/research/LOOKDEV_PROGRESSIVE_RENDERING_GPU_CPU_REASSESSMENT_2026-12-01.md) (§10.1, Zeilen
E-1 bis E-5). **Kein Eingriff in `src/`, `tests/`, `config/` oder Szenen:** Standbild, Akkumulator, Kamera-Jitter und
wandernder Key existieren nur im eigenen Prozess.
**E-5 mit Augen (2026-12-14, AD-040 §15.12.4):** jetzt der Standardlauf von `images.py`; Ergebnis im Abschnitt
„Container-Ergebnis mit Augen“. Haut: der ganze wandernde Key schlägt S9 auch mit Augen (9 von 9 Sätzen); am Auge
verändert er den weichen Glanz des Augen-Looks sichtbar (Q-LD3B-6 / Q-LD3B-7 offen, Manus Urteil).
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
| `eyes.py` | E-5 mit Augen: Patches des Augen-Programms nur in diesem Prozess (lineare Ausgabe, Key-Reflexe aus für die Masken, weicher Glanz in der Mitte für `JKF16-mitte`), Regionsmasken (Haut, Sklera, Iris, Hornhaut-Reflex, Tränenfilm-Glanz) und ihre Kennzahlen |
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
xvfb-run -a python experiments/lookdev_progressive/images.py --out experiments/lookdev_progressive/out_eyes   # mit Augen, ~3 min
xvfb-run -a python experiments/lookdev_progressive/images.py --no-eyes     # der Lauf von 2026-11-30 (Augen aus)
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

## Container-Ergebnis mit Augen (2026-12-14, llvmpipe)

**Aufbau (AD-040 §15.12.4):** `scenes/Gollum_Head_08.mirai.json` (der Augen-Look wie gespeichert: Tränenfilm 0,34,
Sklera-Rauheit 0,112, weicher Glanz 0,45 - kein Augenwert geändert), Ansichten manu / face / framed, Haut
„Creature Skin*“, Augen an, „Augen-Schatten“ an, Glanz in jedem Bild, Key-Größen 0,25 / 0,45 / 1 = 9 Sätze,
1024 × 768. Der Key wird über das Studio gedreht, also folgen alle sieben Key-Einträge, die Karte des Auges und die
Iris-Tabelle demselben Licht (`check_frame` prüft es pro Probe; das ist die Bedingung, die §15.12.2s
`key_sample_frame` erfüllen muss). REF = 32 harte Keys. Quelle `e1335b7` + Experiment.

Neu: `JKF16-zelle` (Q-LD3B-7: jede Probe ein Key mit der Größe ihrer Zelle, Größe / √16, Karte in voller Auflösung)
und `JKF16-mitte` (Q-LD3B-6: der weiche Glanz des Augen-Looks bleibt in jeder Probe am zentralen Key, alles andere
wandert). Die Glanz-Regionen sind die Pixel, an denen die Key-Reflexe in P oder REF mehr als 8/255 beitragen.

Mittel über 9 Sätze, Fehler gegen REF (Luminanz 0–255, Mittel / p99):

| | Haut | Sklera | Iris | Hornhaut-Reflex¹ | Tränenfilm-Glanz | ganzes Objekt |
|---|---:|---:|---:|---:|---:|---:|
| P (interaktiv) | 3.83 / 29.6 | 4.23 / 38.1 | 3.77 / 38.7 | 67.0 / 151 | 13.0 / 46 | 3.95 |
| S9 | 2.60 / 19.0 | 3.94 / 31.1 | 2.29 / 20.2 | 67.0 / 151 | 12.5 / 37 | 2.77 |
| JKF8 | 1.46 / 10.4 | 2.22 / 11.2 | 1.72 / 15.1 | 34.8 / 118 | 9.7 / 35 | 1.59 |
| **JKF16** | **0.73 / 5.6** | 1.20 / 6.9 | 1.09 / 20.5 | 25.4 / 89 | 10.3 / 33 | **0.85** |
| JKF16-inv | 0.74 / 5.6 | 1.19 / 6.8 | 1.06 / 18.3 | 26.4 / 89 | 10.1 / 31 | 0.85 |
| JKF16-post | 1.25 / 8.2 | 4.06 / 21.2 | 1.62 / 6.6 | 52.5 / 106 | 16.2 / 38 | 1.49 |
| JKF16-zelle | 0.93 / 6.7 | 0.92 / 5.8 | 1.11 / 20.6 | 25.3 / 89 | 9.3 / 29 | 1.02 |
| JKF16-mitte | 0.73 / 5.6 | 1.17 / 6.6 | 0.71 / 3.3 | 66.6 / 150 | 12.5 / 35 | 0.91 |

¹ in 7 von 9 Sätzen vorhanden (in „framed“ bei 0,25 / 0,45 ist der Reflex unter 8/255).

- **Haut:** JKF16 schlägt S9 in **9 von 9** Sätzen (0.73 gegen 2.60; bei Größe 1 z. B. 2.29 gegen 5.60) - das
  Ergebnis von 2026-12-01 hält mit sichtbaren Augen. JKF16-inv = JKF16 (der RGBA16F-Akkumulator reicht).
- **Hornhaut-Reflex (Q-LD3B-6):** Der weiche Glanz des Augen-Looks (I-8) hängt nicht an der Key-Größe; interaktiv ist er
  ein kleiner Fleck. Wandert er mit jeder Probe über die Key-Scheibe (JKF16, REF), wird er zu einer größeren Fläche
  und zerfällt bei Größe 1 in einzelne Stempel - auch in REF mit 32 Keys. Darum ist P „falsch“ gegen REF (67/255):
  das ist ein anderer Look, kein Rauschen. `JKF16-mitte` behält den interaktiven Glanz (dieselben 67 gegen REF),
  der Rest des Auges und die Haut folgen dem weichen Key wie JKF16 (Iris sogar besser: 0.71 / p99 3.3 gegen 1.09 / 20.5,
  weil kein Glanzstempel in die Iris wandert). [Bilder](../../docs/research/lookdev_progressive_assets_2026-12-14/Q-LD3B-6_face.png),
  [manu](../../docs/research/lookdev_progressive_assets_2026-12-14/Q-LD3B-6_manu.png).
- **Zellgröße (Q-LD3B-7):** ändert am Hornhaut-Glanz nichts (25.3 gegen 25.4; im Bild gleich), weil dieser Glanz die
  Key-Größe nicht liest. Sie glättet nur die größenabhängigen Teile: Sklera 0.92 statt 1.20, Tränenfilm 9.3 statt
  10.3; die Haut wird dafür etwas schlechter (0.93 statt 0.73). [Bilder](../../docs/research/lookdev_progressive_assets_2026-12-14/Q-LD3B-7_face.png),
  [manu](../../docs/research/lookdev_progressive_assets_2026-12-14/Q-LD3B-7_manu.png).
- **Konvergenz am Auge:** bei Größe 1 sind 16 Proben für den wandernden Glanz zu wenig (Hornhaut 40–50 gegen REF,
  sichtbare Stempel); bei 0,25 / 0,45 liegt JKF16 bei 11–23.

**Nebenbefund (2026-12-14):** Seit Stufe 1 (§15.10) beantwortete das gespeicherte Standbild jede Aufnahme mit
unveränderter Signatur; der nur-Karte-Key (`JK`), die Patches und das Umschalten des Effekts davor sind nicht in der
Signatur. Im Schnelllauf war deshalb JK = P (und P ein älteres Bild). `JitteredCapture` verwirft jetzt vor jeder
Aufnahme Standbild und Akkumulator; `KeyJitter` nimmt das `eyes`-Argument von AD-039 §25 an (es war seitdem
kaputt, nur verdeckt). Ob der `--spec`-Lauf von 2026-12-01 schon betroffen war, ist nicht geprüft; ein erneuter
`--no-eyes`-Lauf würde es zeigen.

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
- **E-5 ohne Augen (`--no-eyes`) misst nur den diffusen Anteil** wie die PCSS-Studie (ohne Glanz); der Lauf mit
  Augen hat den Glanz immer an.
- **Zellgröße mit Karte in voller Auflösung:** `JKF16-zelle` ersetzt dafür `lookdev_optics.shadow_resolution` in diesem
  Prozess (Stufe 3s Probenkarte ist immer voll aufgelöst).
- **Nur ein Augen-Look:** alle gespeicherten Gollum-Augen haben den weichen Glanz 0,45; ein Auge mit dem harten
  Hornhaut-Glanz (Weichheit 0) ist nicht gemessen, weil kein gespeicherter Wert es so hat (§15.12.4: keine neuen
  Augenwerte).
