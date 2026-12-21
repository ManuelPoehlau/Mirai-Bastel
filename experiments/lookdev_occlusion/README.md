# LookDev: Verdeckung für Fill, Rim und Umgebung – Bildexperiment (2026-12-02)

**Status:** Experiment, kein Production-Code. Es beantwortet Q-PR-6 der
[Neubewertung](../../docs/research/LOOKDEV_PROGRESSIVE_RENDERING_GPU_CPU_REASSESSMENT_2026-12-01.md) (§8.1 Lichtdarstellung,
§8.3, Nachtrag §8.3.1). **Kein Eingriff in `src/`, `tests/`, `config/` oder die Szene:** Shader-Patch, Lichtmasken,
Tiefenkarten und Studio-/Materialwechsel existieren nur im eigenen Prozess. Container-Lauf (llvmpipe) am 2026-12-02
erledigt: Die Bilder gelten, Zeiten nicht.

**Anlass (Manu, 2026-12-02):** Große Formen wirken zu hell beleuchtet – Nasenlöcher, Augenhöhlen, Mundwinkel, inneres
Ohr. Feine Hohlraum-Details sind nicht das Ziel. **Vorgabe:** erst die Diagnose, dann die Technik; Verdeckung nur für
Fill, Rim und Umgebung (SH9 + Würfel), nie für den Key (der hat seine Schattenkarte).

## Kurz: was herauskam

1. **In deiner gespeicherten Einstellung kommt das Licht in Nasenloch, Augenhöhle und Mundwinkel zu 98–99 % vom Key**
   (Fill und Rim sind aus, die dunkle Dramatic-Umgebung trägt 1–2 %). Verdeckung von Fill und Umgebung ändert dort im
   Mittel höchstens 3.8/255; nur das **innere Ohr** (der Key erreicht es nicht, 100 % Umgebung) wird um 5.6/255
   dunkler. **Verdeckung allein beantwortet „zu beleuchtet“ in deiner Einstellung also nicht.**
2. **Der Hebel in deiner Einstellung ist der Key selbst:** Die angehobene Abfrage (AD-039 §16.7, mit S9 der
   Band-Lift) trägt im Nasenloch 4.4 % und im Mundwinkel 4.9 % des Lichts, in deiner Ansicht 11 % bzw. 20 %. Sie trägt
   nur das Wrap-Licht: Mit Wrap 0 fällt ihr Anteil auf 0.1 %. Ohne Anhebung wird der Mundwinkel in deiner Ansicht um
   18.5/255 dunkler, das ist fünfmal so viel wie die ganze Verdeckung. Wrap 0.43 selbst macht den Kopf überall etwa
   15 % heller, nicht besonders in den Hohlräumen.
3. **Bei den Presets zählt Verdeckung:** Bei **Dramatic** kommen 17–22 % vom Rim und 11–12 % vom Fill (im inneren Ohr
   61 % Rim). Die Referenz macht dort den Mundwinkel um 8–15/255, das Nasenloch um 5–12/255 und das Ohr um 15/255
   dunkler. Bei **Soft Studio** kommen 38–42 % aus der Umgebung und etwa 20 % vom Fill. Die Referenz macht dort das
   Nasenloch um 7–8/255, das Ohr um 13/255 und den Mundwinkel um 4/255 dunkler.
4. **Die Augenhöhle ist kaum betroffen:** Die Referenz macht sie in jeder Einstellung höchstens 2.3/255 dunkler.
5. **Günstige Kandidaten:** **(a) pro Vertex auf der angezeigten SubD-Fläche** (je Licht eigene Werte) trifft die
   Referenz in jeder Region und Einstellung (Fehler ≤ 0.5/255, 94–114 % der Abdunklung). **(b) Screen-Space-AO mit
   großem Radius** trifft nur 13–62 %, wo die Referenz deutlich abdunkelt (≥ 3/255; in der kaum betroffenen
   Augenhöhle bis 87 %): Sie sieht keine Verdecker hinter der sichtbaren Fläche, und der Rim kommt von
   hinten. Nennenswerte Halos misst sie nicht (≤ 0.3 % der Pixel mehr als 8/255 zu dunkel). Ein einziger Wert pro
   Vertex (a1, nur die „Offenheit“) liegt dazwischen; bei Soft Studio macht er Ohr und Augenhöhle zu dunkel (bis zu
   −9.4/255).
6. Die **Key-Größe 0.16 / 0.45** ändert an den Anteilen und an der Verdeckung fast nichts (die Verdeckung hängt nicht
   am Key). Bei 0.45 wächst nur der Anteil der Anhebung im Nasenloch (4.4 → 6.1 %): der Befund aus AD-039 §23.2
   (**gemeldet, nicht behoben**). **S4-Backscatter** ist 0, weil dein Creature Skin* Backscatter 0 hat.

## Testpunkte für Manu (etwa 10 Minuten)

Bildtafeln je Region, Spalten von links nach rechts:
**heute | ohne Key-Anhebung | mit Verdeckung (Referenz) | Kandidat a (pro Vertex) | Kandidat b (SSAO, großer Radius)**.
Zeilen: deine Einstellung, Dramatic, Soft Studio bei Key-Größe 0.16, dann dieselben drei bei 0.45; überall dein
Creature Skin* (Wrap 0.43). Die grüne Linie in der ersten Spalte ist die Region. Belichtung 0, Reinhard, wie im Raum.

**Frage: Welche Spalte trifft „nicht zu beleuchtet“?** Pro Region reicht eine Spalte, gern mit „in Zeile x“.
Wichtig für die Entscheidung: In deiner Zeile (oben) unterscheidet sich die Referenz kaum von heute; der Unterschied
liegt in der zweiten Spalte. Die zweite Spalte nimmt die Anhebung ganz weg. Am Terminator konvexer Stellen schneidet
sie deshalb auch das Wrap-Band ab (das Problem, für das es die Anhebung gibt, AD-039 §16.7, z. B. die dunklen Flecken
an der Wange). Sie zeigt, wie viel Licht die Anhebung höchstens bringt. Sie ist kein Vorschlag für den Shader.

**Urteil Manu (2026-12-15, Chat zu R-2 des [Renderer-Audits](../../docs/research/RENDERER_STRATEGY_AUDIT_2026-12-13.md#113-offene-entscheidungen-für-manu-deutsch)):**
„Spalte 3 und 4 sind wahrscheinlich das, was am ehesten helfen würde?! Dort sieht man zB, dass das Rimlight , das von
hinten kommt, nicht durch den Kopf auf den Nasenflügel trifft. Auch wichtig für das Mundinnere, denn aktuell beleuchten
Rim und Fill zB noch das Mundinnere“
Spalte 3 = „mit Verdeckung (Referenz)“, Spalte 4 = „Kandidat a (pro Vertex)“. *Hinweis (Agent, kein Urteil):* Das
Mundinnere ist keine Region dieser Tafeln (gemessen ist nur der Mundwinkel); Augenhöhle, inneres Ohr und die Umgebung
nennt das Urteil nicht.

**Entscheidung Manu (2026-12-15, Karte „Wann soll die Verdeckung von Fill und Rim sichtbar sein?“): „Nur in Ruhe“** –
die Verdeckung von Fill und Rim kommt in die Ruhe-Verfeinerung (Proben wie AD-040 Stufe 3), nicht ins Arbeitsbild.
Der Bau in `src/` wartet auf Manus ausdrückliches „los“. **Gebaut 2026-12-21** nach Manus „los“:
[AD-040 §15.17](../../docs/architecture/AD-040-LOOKDEV-LD3-QUALITY.md#1517-fill-and-rim-occluded-in-stage-3-samples-2026-12-21);
Bildcheck `stage3_check.py`. Durchscheinen von Fill und Rim (Ruhe): [AD-040 §15.18](../../docs/architecture/AD-040-LOOKDEV-LD3-QUALITY.md#15181-build-note-2026-12-21), gebaut 2026-12-21; der Bildcheck zeigt es jetzt als dritte Spalte und mit der Zeile „Nur Rim“.

**Nasenloch** (Nahansicht „face“)
![Nasenloch](../../docs/research/lookdev_occlusion_assets_2026-12-02/board_nostril.jpg)

**Mundwinkel** („face“)
![Mundwinkel](../../docs/research/lookdev_occlusion_assets_2026-12-02/board_mouth_corner.jpg)

**Augenhöhle mit Lid und Augapfel** („face“; die Region umfasst beide Augen, die Tafel zeigt deshalb das Gesicht)
![Augenhöhle](../../docs/research/lookdev_occlusion_assets_2026-12-02/board_eye_socket.jpg)

**Inneres Ohr** (deine Ansicht; in deiner Einstellung sehr dunkel, weil nur die Umgebung es erreicht)
![Inneres Ohr](../../docs/research/lookdev_occlusion_assets_2026-12-02/board_inner_ear.jpg)

Die Regionen in beiden Ansichten:
![Regionen, deine Ansicht](../../docs/research/lookdev_occlusion_assets_2026-12-02/regions_manu.jpg)
![Regionen, Nahansicht](../../docs/research/lookdev_occlusion_assets_2026-12-02/regions_face.jpg)

Dieselben Tafeln mit Wrap 0 liegen nach einem Lauf in `out/boards_wrap000/` (nicht eingecheckt).

## Anteile am Licht je Region (lineare Luminanz, beide Ansichten zusammen)

Key = Key mit Wrap, Anhebung, S8-Band und Schatten (S1/S9), ohne Backscatter; „davon Anhebung“ ist der Teil, den die
angehobene Abfrage zusätzlich durchlässt. Umgebung = SH9 (diffus) + Würfel (Spiegelung). Die Summe Key + Fill + Rim +
Umgebung + Backscatter ist das heutige Bild; geprüft auf 2·10⁻⁶ genau.

**Wrap 0.43 (dein Creature Skin*)**

| Studio, Key-Größe | Region | Key | davon Anhebung | Fill | Rim | Umgebung |
|---|---|---:|---:|---:|---:|---:|
| **deine Einstellung, 0.16** | Nasenloch | 98.6 % | 4.4 % | – | – | 1.4 % |
| | Augenhöhle | 99.3 % | 0.6 % | – | – | 0.7 % |
| | Mundwinkel | 98.3 % | 4.9 % | – | – | 1.7 % |
| | inneres Ohr | 0.0 % | 0.0 % | – | – | 100 % |
| deine Einstellung, 0.45 | Nasenloch | 98.7 % | 6.1 % | – | – | 1.3 % |
| | Mundwinkel | 98.4 % | 3.4 % | – | – | 1.6 % |
| Dramatic, 0.16 | Nasenloch | 69.3 % | 1.1 % | 12.3 % | 17.3 % | 1.1 % |
| | Augenhöhle | 77.3 % | 1.5 % | 11.0 % | 10.9 % | 0.8 % |
| | Mundwinkel | 65.0 % | 0.0 % | 11.4 % | 22.4 % | 1.3 % |
| | inneres Ohr | 0.0 % | 0.0 % | 36.1 % | 61.0 % | 2.9 % |
| Soft Studio, 0.16 | Nasenloch | 35.3 % | 2.5 % | 22.1 % | 0.7 % | 41.8 % |
| | Augenhöhle | 42.4 % | 0.1 % | 19.2 % | 0.4 % | 38.0 % |
| | Mundwinkel | 38.9 % | 0.3 % | 22.0 % | 1.2 % | 37.9 % |
| | inneres Ohr | 9.9 % | 0.4 % | 35.1 % | 2.0 % | 52.9 % |

**Wrap 0 gegenüber 0.43:** Die Anhebung verschwindet (≤ 0.7 %, sie trägt nur das Wrap-Licht). Die Anteile verschieben
sich wenig (Dramatic: Key im Nasenloch 69 → 78 %, Rim 17 → 7 %). Wrap 0.43 macht den Kopf in deiner Einstellung
×1.13–1.19 heller, bei Dramatic ×1.22–1.49, bei Soft Studio ×1.07–1.15, und zwar gleichmäßig, nicht besonders in den
Hohlräumen. Key-Größe 0.45 ändert die Anteile um höchstens 3.4 Punkte (Soft Studio, Ohr: Key 9.9 → 13.3 %). Backscatter (S4) ist in jeder Zeile 0.0 %.
Alle 12 Konfigurationen stehen nach einem Lauf in `out/tables.md`.

## Fehler gegen die Referenz (Luminanz 0–255, Wrap 0.43, Key 0.16)

„REF −“ = wie viel dunkler die Referenz im Mittel als heute ist. Jede Zelle: mittlerer Fehler / Vorzeichen-Mittel
(+ = heller als die Referenz) und in Klammern die **Reichweite**, also welcher Anteil der Abdunklung der Referenz
getroffen wird (100 % = alles). Ansicht: Nasenloch, Augenhöhle und Mundwinkel „face“, das Ohr „manu“.

| Studio | Region | REF − | heute | ohne Anhebung | a pro Vertex | a1 ein Wert | b SSAO 0.15 | b-mid 0.06 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| deine | Nasenloch | 1.5 | 1.5 / +1.5 (0 %) | 7.2 / −4.8 | 0.1 / −0.0 (103 %) | 0.9 / +0.9 (40 %) | 1.2 / +1.2 (15 %) | 1.3 (12 %) |
| deine | Mundwinkel | 1.6 | 1.6 / +1.6 (0 %) | 14.3 / −12.0 | 0.1 / −0.0 (101 %) | 0.8 / +0.8 (51 %) | 1.2 / +1.2 (23 %) | 1.2 (24 %) |
| deine | inneres Ohr | 5.6 | 5.6 / +5.6 (0 %) | 5.6 / +5.6 | 0.1 / −0.0 (101 %) | 2.2 / +2.2 (61 %) | 4.4 / +4.4 (23 %) | 5.0 (11 %) |
| Dramatic | Nasenloch | 5.0 | 5.0 / +5.0 (0 %) | 5.5 / +3.5 | 0.2 / −0.1 (103 %) | 3.3 / +0.7 (85 %) | 3.7 / +3.3 (33 %) | 3.9 (27 %) |
| Dramatic | Augenhöhle | 1.8 | 1.8 / +1.8 (0 %) | 2.5 / +0.3 | 0.1 / −0.1 (103 %) | 1.3 / +0.3 (80 %) | 1.4 / +1.1 (35 %) | 1.5 (24 %) |
| Dramatic | Mundwinkel | 8.3 | 8.3 / +8.3 (0 %) | 8.3 / +8.2 | 0.2 / +0.1 (98 %) | 5.2 / +4.5 (45 %) | 7.1 / +6.5 (22 %) | 6.9 (20 %) |
| Dramatic | inneres Ohr | 14.6 | 14.6 / +14.6 (0 %) | 14.6 / +14.6 | 0.3 / −0.3 (102 %) | 10.4 / −1.9 (113 %) | 10.2 / +8.9 (39 %) | 12.2 (18 %) |
| Soft Studio | Nasenloch | 7.2 | 7.2 / +7.2 (0 %) | 6.5 / +5.9 | 0.4 / −0.4 (105 %) | 2.9 / −0.7 (109 %) | 4.4 / +4.1 (44 %) | 4.7 (36 %) |
| Soft Studio | Augenhöhle | 1.5 | 1.5 / +1.5 (0 %) | 1.6 / +1.4 | 0.2 / −0.2 (112 %) | 1.7 / −1.5 (202 %) | 0.7 / +0.2 (87 %) | 0.9 (58 %) |
| Soft Studio | Mundwinkel | 3.9 | 3.9 / +3.9 (0 %) | 3.8 / +3.7 | 0.3 / +0.2 (96 %) | 1.4 / −0.5 (113 %) | 2.2 / +1.7 (58 %) | 2.0 (53 %) |
| Soft Studio | inneres Ohr | 12.9 | 12.9 / +12.9 (0 %) | 12.7 / +12.7 | 0.5 / −0.4 (103 %) | 9.4 / −9.4 (173 %) | 6.1 / +5.4 (58 %) | 9.7 (26 %) |

In deiner Ansicht ist die Abdunklung der Referenz in deiner Einstellung größer (Nasenloch 3.8, Mundwinkel 2.2), bei
Dramatic Nasenloch 11.8 und Mundwinkel 14.6. „ohne Anhebung“ bringt dort im Mundwinkel −18.5/255. **Halos:** Über den
ganzen Kopf ist b auf höchstens 0.3 % der Pixel mehr als 8/255 zu dunkel, a auf höchstens 0.3 %. Der Fehler von b ist
fehlende Abdunklung, kein Halo. Key-Größe 0.45 und Wrap 0 ändern die Rangfolge nicht.

## Wie OCC_REF entsteht

- **Zerlegung ohne Shader-Umbau:** Das Frame-Dict (`lookdev_optics.frame_uniforms`), das Haut und Auge lesen, wird im
  eigenen Prozess mit Masken skaliert (Key-, Fill- und Rim-Farbe, Umgebungsintensität). Pro Term entsteht ein
  lineares Bild aus dem echten Production-Shader (Effekte wie gespeichert: Schatten, S9, S8, Doppel-Glanz,
  Durchleuchtung, Würfel, Bereiche, Karten). Nur zwei Shader-Hebel sind gepatcht: Backscatter an/aus und „ohne
  Anhebung“ (`vis_wrap = vis`).
- **Sichtbarkeit:** harte 2048²-Tiefenkarten (Production-Tiefenpass und -Werfer, Augäpfel geschrumpft wie beim Key)
  aus **512 Richtungen über die ganze Kugel** für die Umgebung (pro Punkt etwa 256 in seiner Halbkugel) und **64
  Richtungen über die Scheibe** jedes Fill und Rim (sin σ = Größe × sin 40°, wie S8). Pro Richtung ein
  Bilinear-Vergleich mit Production-Normalenversatz und 2 Texeln Anhebung.
- **Gewichte:** Umgebung: Kosinus × Leuchtdichte des Studios in diese Richtung (wer verdeckt wird, zählt, nicht nur wie
  viele). Fill / Rim: Der Lambert-Teil nimmt die Sichtbarkeit der Richtung. Der Wrap-Überschuss ist Licht, das in der
  Haut aus der Nähe kommt; er nimmt die Offenheit des Punkts (Kosinus-Sichtbarkeit der ganzen Halbkugel). So behält
  eine konvexe Stelle ihr Wrap-Band, während die abgewandte Wand eines Nasenlochs es verliert.
- **Bild:** OCC_REF = heute − Σ (1 − V) · Term für Fill, Rim und Umgebung. Ohne Verdecker ist jedes V = 1, also
  OCC_REF = heute exakt (Test).
- **Kandidat a:** dieselben Summen an den Vertices der gezeichneten Flächen (Kopf als SubD 1: 10 681 Vertices; Augen,
  Zähne), über das Dreieck des Pixels interpoliert (`gl_PrimitiveID` + Baryzentrik, alle Pixel zugeordnet). Die
  Lambert/Wrap-Gewichte nimmt er aus dem Pixel selbst. **a1:** nur die Offenheit pro Vertex, auf alle drei Terme.
  **Kandidat b:** normalen-orientierte Halbkugel-SSAO aus G-Buffer-Position und -Normale (32 Proben, 4×4-Rotation,
  Bereichsprüfung, 4×4-Weichzeichner), Radius 0.15 (b) bzw. 0.06 (b-mid) Welteinheiten (der Kopf ist 1.0 breit); ein
  Wert auf alle drei Terme.
- **Regionen:** Kugeln in Weltkoordinaten (gespiegelt an x = 0), aus dem G-Buffer an den Bildpunkten gesetzt:
  Nasenloch (r 0.032), Augapfel-Mitte (r 0.13: Augapfel, Lider, Höhle), Mundwinkel (r 0.036), Concha (r 0.07). Sie
  gelten für `Gollum_Head_08` (`occ_math.REGIONS`). Das innere Ohr zählt nur in deiner Ansicht.

## Dateien

| Datei | Was |
|---|---|
| `run.py` | der ganze Lauf: G-Buffer, Tiefenkarten, Terme je Konfiguration, Kandidaten, Kennzahlen, Tafeln, `tables.md` |
| `occ_gl.py` | GL im eigenen Prozess: Shader-Patch (linear, G-Buffer, ohne Anhebung, Backscatter), Lichtmasken, Aufnahme ohne Overlays und Standbild, `DepthMaps` (private `KeyShadow` 2048²), Sichtbarkeit, die Flächen für a |
| `occ_math.py` | rein NumPy: Richtungen, Gewichte, Summen, Zusammensetzen, Regionen, Interpolation (a), SSAO (b), Kennzahlen |
| `tests/` | kopflos (Zusammensetzen, Fill/Rim-Regel, Richtungen, Regionen, Interpolation, SSAO) und GL unter xvfb (ohne Verdecker = heute exakt, Terme summieren sich, Regionen in deiner Ansicht, echte Karten verdecken das Ohr, kein GL-Fehler, Patch rückgängig) |
| `out/` | gitignored: `frames/`, Tafeln, `regions_*.png`, `tables.md`, `metrics.json`, `accum.npz`, `log.txt` |

## Befehle (Container)

```bash
python -m pytest experiments/lookdev_occlusion/tests -q                  # kopflos; GL-Tests ohne Display übersprungen
xvfb-run -a python -m pytest experiments/lookdev_occlusion/tests -q      # alle 25
xvfb-run -a python experiments/lookdev_occlusion/run.py                  # etwa 8 min (768 Karten: 221 s)
xvfb-run -a python experiments/lookdev_occlusion/run.py --quick          # 1 Konfiguration, etwa 1 min
xvfb-run -a python experiments/lookdev_occlusion/run.py --empty          # alle Karten leer: Referenz = heute
```

Quelle des Laufs: `145427b` + dieses Experiment. 1024 × 768, Stufe „Hoch“ fest (Auto stuft in llvmpipe herunter),
keine Verfeinerung in Ruhe.

## Grenzen

- **Eine Szene, zwei Ansichten.** Die Regionen sind für Gollum_Head_08 gesetzt. Die Anteile sind luminanzgewichtet, also
  zählen helle Pixel einer Region mehr.
- **Die Referenz ist eine Regel, kein Pfadverfolger:** Verdeckung multipliziert das unverdeckte Licht eines Terms (ein
  Sichtbarkeitsverhältnis, gewichtet). Licht, das zwischen Flächen hin und her geht, fehlt. Die Spiegelung der Umgebung
  bekommt dasselbe V wie ihr diffuser Teil. Der Wrap-Überschuss nimmt die Offenheit; das ist eine Entscheidung, keine
  Messung.
- **Der Würfel ist die Spiegelung, nicht diffus.** Der diffuse Teil der Umgebung ist nur SH9 [V `lookdev_shaders.py`
  `ld_env_diffuse`]. Beide sind „Umgebung“ und bekommen dieselbe Verdeckung.
- **„ohne Key-Anhebung“ ist eine Grenze, kein Vorschlag.** Ohne Anhebung kommen die Flecken aus AD-039 §16.7 am
  konvexen Terminator zurück.
- **Kosten nicht gemessen** (Container). Die Route a bräuchte pro Pose K Tiefenkarten (hier 768) und eine Summe pro
  Vertex, also eine Vorbereitungsstufe wie in der Neubewertung §8.3. Gemessen wird erst die gewählte Route auf dem
  Referenz-PC.
