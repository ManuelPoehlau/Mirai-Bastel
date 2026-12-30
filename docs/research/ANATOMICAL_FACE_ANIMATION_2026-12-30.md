# Anatomische Gesichtsanimation für Mirai

**Datum:** 2026-12-30
**Status:** Untersuchung mit Empfehlung, **keine Entscheidung, kein Code geändert**. Offen sind E-1 bis E-7 (Abschnitt E),
für den Start zählt nur E-1.
**Nachtrag 2026-12-30:** Manu hat E-1 und E-2 freigegeben, nur für den ersten Slice. Er ist gebaut, siehe
[§17](#17-umsetzungsstand-slice-1-stauchung-und-dehnung). Der Text der Untersuchung ist
unverändert.
**Zweiter Nachtrag 2026-12-30:** E-3 ist entschieden (Manu: „Würde jetzt mit Slice 2 starten“) und Slice 2 gebaut, siehe
[§18](#18-umsetzungsstand-slice-2-kombinationskorrekturen). E-4 bis E-7 und die Slices 3 bis 5 sind weiter offen.
**Auftrag:** Manu, 2026-12-30: Wie kann Mirai von Morph-Targets zu einer anatomisch geführten, auf andere Charaktere
übertragbaren Gesichtsanimation kommen, ohne neu anzufangen?
**Basis:** `main` @ `4d4e3f9` (2026-12-29).
**Messungen:** im Container, mit Metas Multiface-Testaufnahme (eine Person, CC BY-NC 4.0) an `Gollum_Head_09`. Die Aufnahme
und die daraus entstandenen Bilder liegen wegen der Lizenz nicht im Git, die Messskripte waren Wegwerf-Code.

**Empfehlung: Morph-Targets bleiben die Grundlage. Dazu kommt keine zweite Anatomie, sondern das, was heute fehlt: eine Ansicht für Stauchung und Dehnung, und Regeln dafür, was passiert, wenn mehrere Bewegungen zusammenkommen.**

- **„Die Ursache übertragen, nicht die fertige Form“ macht Mirai im Kern schon.** Übertragen werden Bewegungsstärken wie „Kiefer 60 %, Lächeln 40 %“. Wie Gollum dabei aussieht, bestimmen seine eigenen Targets.
- **Die Lücke liegt in den Kombinationen.** Einzelne Ausdrücke sitzen auf Gollum recht sauber. Als „Wut“ einfach addiert sind 10 % der Kanten um mehr als 30 % gestaucht, bei jeder gemessenen Einzelform unter 1 %.
- **Der Muskeltest aus dem Hammerkopf-Video funktioniert auch bei uns.** Auf sieben von neun Linien staucht und dehnt sich Gollum wie der Mensch. Mundwinkel und Wange bei offenem Kiefer fallen durch, weil Gollums Wange dem Kiefer nicht folgt.
- **Ein Muskelsystem mit 178 Kurven lohnt sich für Mirai nicht.** Wētā brauchte dafür tausende Scans und ein trainiertes Modell. Der übertragbare Kern ist die Idee, Dehnung zu messen und Korrekturen daran zu hängen.
- **Für Hammerkopf und Co. gibt es eine zweite Lücke.** Der Charakter-Satz hängt an der Gesichtszuordnung, und die setzt ein menschenähnliches Gesicht voraus.

**Von dir brauche ich zuerst eine Entscheidung (E-1):** Soll Slice 1 die Ansicht für Stauchung und Dehnung werden, mit gleichen Muskellinien auf beiden Gesichtern und Gollums offenem Mund als Prüfstein? Sie ändert kein Dateiformat und nichts an deinen Szenen.

## A. Was Mirai heute kann

Die Kette von der Kamera bis zur fertigen Form ist gebaut. Sie kennt aber kein Zusammenspiel zwischen den Bewegungen.

```mermaid
flowchart TD
  A["<b>1 Kamera, außerhalb von Mirai</b><br/>MediaPipe: 478 Punkte je Bild, dazu Lidschluss, Blick und die 52 Messwerte"]
  B["<b>2 Deutung an deinem eigenen Gesicht</b><br/>Punkte glätten, dann ausrechnen, wie stark jeder deiner 33 Ausdrücke im Bild steckt"]
  H["<b>Von Hand</b><br/>Regler, Blickfeld, Keys auf der Zeitleiste, geht ganz ohne Aufnahme"]
  C["<b>3 Animationsebenen</b><br/>Die Aufnahme ersetzt die Basis, die Hand-Ebene kommt obendrauf.<br/>Stärke und Stumm je Region: Brauen, Lider, Blick, Wangen, Nase, Mund, Kiefer"]
  D["<b>4 Regler des Charakters</b><br/>Kiefer, Lider, Blick und bis zu 64 Morph-Targets von −100 bis 200 %<br/>Ein Target kann genau einem Regler folgen, etwa der Kieferöffnung"]
  E["<b>5 Formen mischen: hier sitzt die Lücke</b><br/>Alle Targets werden einfach addiert. Mirai weiß nicht, dass zwei davon dieselbe Haut bewegen.<br/>Keine Korrektur für Kombinationen, keine Grenze, kein gegenseitiges Mitziehen"]
  F["<b>6 Fertige Form</b><br/>Kiefer, Lider und Augen drehen, danach glättet SubD"]
  A --> B --> C
  H --> C
  C --> D --> E --> F
  style E stroke:#2a6fdb,stroke-width:3px
```

*Datenfluss heute: Aufnahme und Handarbeit laufen zusammen, die Formen werden aber nur addiert.*

**Eine Annahme im Auftrag stimmt nicht mehr:** Die 52 MediaPipe-Werte steuern in Mirai nichts. AD-053 hat das bewusst verworfen (§3.1). Mirai rechnet die Stärken aus der Geometrie, gemessen an deinen eigenen Ausdrücken aus der Bewegungsaufnahme. Die 52 Werte sind nur noch eine zuschaltbare Hilfe.

### Deine sieben Fragen zum Datenfluss

| Frage | Antwort | Wo im Code |
| --- | --- | --- |
| Wo kommt die Aufnahme herein? | Als Dateien, die MediaPipe außerhalb von Mirai schreibt. Handarbeit geht direkt auf Regler und Keys. | `media/face_mesh.py`, `capture/track_csv.py` |
| Wie wird sie gedeutet? | Je Bild ein Ausgleich mit Grenzen von 0 bis 120 % über 468 Punkte. Lider und Blick laufen getrennt davon. | `performer/solver.py`, `performer/prep.py` |
| Wie werden Morphs und Regler angesprochen? | Als Spuren für Kiefer, Lider, Blick und einzelne Targets. Ausdrücke ohne Ziel bleiben gespeichert, wirken aber nicht. | `capture/importer.py` |
| Wo greifen Korrekturen für den Charakter? | In seinen Targets, in Targets, die einem Regler folgen, und in Stärke je Region. | `core/mesh.py` (`MorphDriver`), `character_propose.py` |
| Wie werden Bewegungen kombiniert? | Nur addiert, danach drehen Kiefer, Lider und Augen. | `morph_mix.py` |
| Wo wird geglättet? | An den gemessenen Punkten, vor der Deutung. Der Blick hat eine eigene Glättung, die Lider haben keine. | `performer/one_euro.py` |
| Wo passt eine anatomische Schicht hin? | Zwischen Schritt 4 und 5: nach den Animationsebenen, vor dem Mischen. | neu |

Pfade ohne Zusatz liegen unter `src/mirai/`.

### Gebaut, geplant, nicht vorhanden

| Baustein | Stand |
| --- | --- |
| Darsteller-Raum, Umrechnung, Lücken-Ansicht (AD-053 Slice 1) | gebaut |
| Charakter-Satz für Gollum mit Schutz deiner Targets (Slice 2) | gebaut |
| Animationsebenen, Import, Video-Sync, Blick hoch und runter (Slice 3) | gebaut |
| Korrektur für zwei gleichzeitige Bewegungen (Slice 4) | geplant, kein Code |
| Rest-Ebene für das, was die Ausdrücke nicht erklären (Slice 5) | geplant, kein Code |
| Ansicht für Stauchung und Dehnung, Grenzen, Mitziehen, Atmen | nicht vorhanden und nicht geplant |
| Kopfdrehung, Kiefer seitlich und vor, Zunge | als Lücke benannt (AD-053 §17) |

**Gebaut heißt nicht von dir abgenommen.** Zu den Praxistests §14.1 bis §14.3b steht kein abschließendes Urteil im Repo. Festgehalten sind nur Einzelurteile: Glätten ist „viel besser“, und „16 reichen also nicht“.

## Was ich an Gollum nachgemessen habe

Einzelne Ausdrücke verformen Gollum gutmütig. Erst die Summe mehrerer Ausdrücke quetscht und zieht die Haut stark.

| Pose | Kanten stark gestaucht | Kanten stark gedehnt |
| --- | --- | --- |
| Kiefer 100 % | 0,7 % | 5,5 % |
| Lächeln 100 % | 0,6 % | 3,0 % |
| Nase rümpfen + Brauen runter | 6,8 % | 3,7 % |
| „Wut“ als einfache Summe (dazu Oberlippe hoch, Kiefer 75 %) | 10,1 % | 11,1 % |

„Stark“ heißt: um mehr als 30 % kürzer oder länger als in der Ruheform. Auffällig sind zwei Stellen:

- **Mundwinkel und Wange bei offenem Kiefer.** Dort dehnt sich die Haut schon beim Kiefer allein am stärksten. Diese Stelle wäre der erste Prüfstein für Slice 1.
- **Zwischen Brauen, Lidern und Nase bei „Wut“.** Nase rümpfen und Brauen runter schieben dieselbe Haut zusammen. Allein sind 0,8 und 0,3 % der Kanten stark gestaucht, gemeinsam 6,8 %.

Zum Vergleich die echte Person aus der Testaufnahme: In keinem Bild sind mehr als 5,7 % ihrer Kanten so stark gestaucht, meist gar keine. Das Netz ist dort gröber und ohne Lider, der Vergleich zeigt also nur die Richtung.

### Der Muskeltest aus dem Hammerkopf-Video, an Gollum nachgestellt

**Auf sieben von neun Linien arbeitet bei Gollum schon derselbe Muskel wie beim Menschen. Die Ausnahmen sind Mundwinkel und Wange bei offenem Kiefer.**

Die Regel im Video lautet: Wechselt dieselbe Linie an derselben Stelle die Farbe, hat derselbe Muskel gearbeitet. Ich habe sie über alle 1.689 Bilder der Testaufnahme gerechnet.

| Linie | Gleichlauf Mensch und Gollum (1 = perfekt) |
| --- | --- |
| Mundring oben und unten | 0,95 und 0,93 |
| Nasenrümpfer | 0,87 |
| Kinn | 0,86 |
| Zornesfalte | 0,85 |
| Lächelmuskel | 0,71 |
| Stirn | 0,66 |
| Wange, Jochbein bis Kieferkante | **0,30** |
| Mundwinkel bis Unterkiefer | **0,08** |

Bei weit offenem Mund bleibt die Linie vom Mundwinkel zum Unterkiefer beim Menschen fast gleich lang (−2 %). Bei Gollum dehnt sie sich um 31 %. An der Wange sind es 1 % gegen 20 %. Der Grund liegt in den Gewichten: Gollums Kieferkante folgt dem Kiefer voll, seine Wange gar nicht. Die Dehnung landet auf dem schmalen Streifen dazwischen. Beim Menschen geht die Wange 14 % des Kinnwegs mit, beim Hammerkopf 24 %.

Zwei Einschränkungen: MediaPipe sieht die Kieferkante schlechter als Mund und Augen, der Unterschied ist also vermutlich kleiner als gemessen. Und Gollum bewegt sich auf den übrigen Linien schwächer als der Mensch, meist mit 40 bis 90 % der Dehnung.

### Was das Video im Detail zeigt

**Die Muskeln sind dort die Leitidee. Getragen wird das Ergebnis von einem großen Rig mit 190 bewegten Reglern und 107 angetriebenen Hautformen.**

| Im Video | Mirai heute | Folgerung |
| --- | --- | --- |
| 107 angetriebene Hautformen korrigieren die Haut. Dazu 551 Kurven und gut 66.000 Keys für eine Einstellung. | Bis zu 64 Targets, jedes folgt höchstens einem Regler | Bestätigt Slice 2 |
| Der Kiefer kommt zuerst: Drehpunkt 6,5 cm nach hinten. Dann folgt das Fleisch abgestuft, unter dem Kinn 80 %, Hals 36 %, Wange 24 %. | Gollums Wange folgt dem Kiefer allein gar nicht | Slice 1 beginnt mit den Kiefer-Gewichten |
| Sieben Muskelkurven zeigen, welcher Muskel wann und wie stark zieht. | 33 Ausdrücke, keine gruppierte Anzeige | Gruppenkurven als Anzeige, Slice 3 |
| Der Brauenabstand läuft als Kurve mit. So fiel auf, dass die Braue nach dem Schrei zu früh losließ. | Lücken-Streifen im Darsteller-Raum | Länge jeder Linie über die Zeit, Slice 1 |
| Vor den Muskeln wird bestimmt, was Knochen, fester Wulst, formstabil oder weich ist. | Nicht vorhanden | Festigkeit je Region, Slice 3 |
| Eigener Bereich: Mundwinkel 3,4 auf 2,0 cm, Nasenflügel 57 auf 15 %, Lidspalt 1,02 auf 0,12 cm | Stärke nur je Region, Lidschutz nur beim Vorschlag | Obergrenze je Bewegung, Slice 3 |
| Kopf und Körper kommen aus der Vorlage, Atem und Nachschwingen werden erarbeitet. | Kopfdrehung und Atem fehlen | Kopfdrehung vorziehen (Paket 5) |
| Wo Haut gestaucht wird, werden die Falten im Render tiefer. | Nicht vorhanden | Später, im LookDev |

Der nützlichste Gedanke steht am Schluss des Videos. **Aus der Vorlage** kommen Rhythmus, Reihenfolge der Muskeln, Kopf und Körper. **Für die Figur erarbeitet** werden Stärke, was seine Form behalten muss, Atem und Nachschwingen. Genau diese Grenze sollte in Mirai zwischen Aufnahme und Charakter liegen.

Offen bleibt, wie die Kurven der Vorlage gemessen wurden und wie viel Handarbeit in den Keys steckt. Es ist Arbeit an Einstellungen, kein wiederverwendbares Werkzeug.

### Was die Aufnahme selbst zeigt

- **Echte Mimik ist fast immer eine Kombination.** In der Bewegungsaufnahme sind im Mittel 5 Ausdrücke gleichzeitig aktiv, in der Spitze 13. Beim Sprechen sind es 3, in der Spitze 7.
- **Widersprüchliche Signale sind selten.** Lächeln und Mundwinkel runter treten in 2 bis 4 % der Bilder zugleich auf. Am häufigsten ist es bei Mund links und rechts (10 %) und bei Brauen runter und innen hoch (7 bis 10 %). Beim Sprechen kommt es fast nicht vor.
- **Zwei Namen können dieselbe Form bekommen.** Der automatische Vorschlag nahm für mouthShrugUpper und mouthShrugLower denselben Moment (Bild 869 und 868), für mouthStretch und mouthFrown ebenso. Wie sich die Stärke dann auf beide Namen verteilt, ist Zufall. Mirai warnt heute nicht davor.
- **Bei halb offenem Kiefer passt die einfache Summe am schlechtesten.** In der jeweils schlechtesten Region des unteren Gesichts liegt der unerklärte Anteil bei 5 bis 10° Öffnung bei 60 %, sonst bei 25 bis 44 %.
- **Dehnung wandert schon heute mit.** Wo die Haut des Darstellers sich dehnt, dehnt sie sich nach der Übertragung auch bei Gollum, nur schwächer (Korrelation 0,5 bis 0,7, Stärke etwa ein bis drei Viertel).

⚠️ Die Zahlen stammen von **einer** Person aus einer freien Testaufnahme (Meta Multiface) und von `Gollum_Head_09`. Diese Datei enthält keine von dir geformten Targets, gemessen sind also Mirais Vorschläge ohne deine Korrekturen. Die Einzelausdrücke hat ein Skript ausgesucht. Für dein Gesicht und Head_14 können sie anders ausfallen.

## Was die Vorbilder wirklich zeigen

Alle Vorbilder trennen Ursache und Aussehen. Keines beweist, dass Mirai dafür ein Muskelsystem braucht.

| Vorbild | Was belegt ist | Was es für Mirai heißt |
| --- | --- | --- |
| [Raitt und Minter, 2000](http://www.theminters.com/misc/articles/derived-surfaces/derived-surfaces.pdf) | Kantenringe folgen den Muskeln. Einen Ring zu verschieben wirkt, als bewege man den Muskel darunter. | Der Text handelt von Topologie, nicht von Gesichts-Rigs. Er stützt Slides und Formen von Hand, kein eigenes Muskelsystem. |
| Gollum, 2002 ([AWN](https://www.awn.com/animationworld/two-towers-face-face-gollum), [Game Developer](https://gamedeveloper.com/marketing/postcard-from-gdc-2004-building-gollum), [Lewis 2005](https://www.scribblethink.org/Work/BLENDSHAPEI3D.pdf)) | 64 Regler. Dazu je nach Quelle gut 800 bis 946 Formen, die meisten davon Korrekturen für Kombinationen. | Morph-Targets reichen für höchste Qualität. Der Preis sind hunderte Kombinationskorrekturen, und genau die willst du vermeiden. |
| [Animatomy, Wētā](https://www.wetafx.co.nz/assets/Uploads/PDFs/animatomy.pdf) | 178 Muskelkurven messen Dehnung. Kiefer und Augen laufen getrennt. Der Fehler ist rund 30 bis 50 % kleiner als bei einem System mit 200 Formen. | Trainiert mit rund 7.000 Scans eines Schauspielers, die Kurven stammen aus einer Simulation. Die Übertragung setzt menschenähnliche Anatomie voraus und braucht je Charakter etwa 10 bis 20 geformte Beispiele. |
| [Bickel u. a., 2008](https://cg.cs.tu-dortmund.de/publications/2008-faces.pdf) | Die Dehnung an 243 kurzen Linien steuert Korrekturen aus 4 bis 6 Beispielposen, ohne neuronales Netz. Das lief mit rund 30 Bildern je Sekunde auf einer GeForce 8800 GTX, also der Generation deiner 9800 GTX. | Die realistische kleine Fassung von Option C. |
| Jinanavin, „One Creature, Two Kinds of Rage“ | Ein Künstler überträgt mit Claude in Blender die Wut eines Mannes auf einen Hammerkopf. Dieselben Kantenringe sind auf beiden Gesichtern markiert und zeigen Stauchung und Dehnung. Danach bekam jedes Teil eine eigene Obergrenze, zuletzt kam der Atem. | Der Vergleich gleicher Linien ist die beste Idee für Slice 1. Belegt sind zwei Einstellungen an einer Figur, von einem Künstler geführt. Auch hier tragen 107 angetriebene Hautformen das Ergebnis. |

Zwei Punkte aus Animatomy werden leicht übersehen. Örtlich begrenzte Korrekturen sind dort schwierig. Und Animatoren blocken lieber mit fertigen Posen als mit Kurven.

Spannungsansichten sind im Handwerk üblich, etwa bei [Blender Studio](https://studio.blender.org/blog/procedural-wrinkles/). Dort gilt auch die Warnung: Falten, die automatisch an der Spannung hängen, machen Verformungsfehler erst recht sichtbar.

## B. Die drei Wege im Vergleich

A trägt am weitesten, wenn zwei kleine Teile aus B dazukommen. C lohnt sich nur in der kleinen Fassung von 2008, und erst wenn Kombinationen zu viele werden.

| Kriterium | A: Morph-Targets plus Bedeutungsschicht | B: Eigene anatomische Schicht | C: Muskel- und Dehnungskurven |
| --- | --- | --- | --- |
| Verformung | Einzeln gut, in Summen heute schwach. Mit Kombinationskorrekturen nachweislich filmreif (Gollum). | Besser, wenn Regionen Bewegungen begrenzen und mitziehen. Die Qualität hängt an den Regeln. | Am besten belegt, aber nur mit sehr vielen Scans eines Gesichts. |
| Andere Charaktere | Gut: gleiche Namen, eigene Formen. | Mittel: jede Figur braucht eigene Regionen und Richtungen. | Gering: menschenähnlich vorausgesetzt. |
| Kontrolle für dich | Hoch: Du formst, was du siehst. | Mittel: Regeln wirken indirekt, sie müssen sichtbar bleiben. | Gering: örtliche Korrekturen sind schwierig. |
| Aufwand | Klein, vieles ist gebaut oder geplant. | Mittel bis groß. | Sehr groß, Forschungsprojekt. |
| Laufzeit auf deinem PC | Tragbar, 30 Targets kosten geschätzt 4 bis 8 ms je Bild. | Tragbar, wenn Regeln nur Stärken ändern. | Kleine Fassung tragbar. Simulation und Netz nicht. |
| Passt zu Mirai | Ja, ohne Umbau. | Nur ohne zweite Wahrheit neben den Targets. | Kaum, neue Daten und Werkzeuge. |
| Ausbaufähig | Ja, bis zu einigen Dutzend Kombinationen. Grenze heute: 64 Targets. | Ja. | Ja, aber teuer. |

### Womit eine anatomische Schicht beschrieben würde

**Morph-Targets sind schon eine anatomische Karte.** Jedes Target sagt für jeden Punkt, wie weit und in welche Richtung er sich bewegt. Eine zweite Karte daneben müsstest du doppelt pflegen.

| Darstellung | Urteil |
| --- | --- |
| Gesichtsregionen | Nehmen. Mirai hat 21 davon in der Gesichtszuordnung, korrigierbar von dir. |
| Punktgruppen oder Gewichte | Nur als Maske, wo eine Region nicht reicht. |
| Kantenringe | Als markierte Linien zum Vergleichen sehr nützlich, wie im Video. Nicht als Steuerdaten: Sie sind bei jeder Figur anders und haben keine bleibende Kennung. |
| Richtungsfelder auf der Fläche | Nein, das steckt schon in den Targets. |
| Kurven auf der Haut | Zum Vergleichen schon in Slice 1. Als Antrieb für Korrekturen erst später, falls nötig. |

### Gelernt oder berechnet

Alles Empfohlene ist berechnet und wiederholbar. Trainierte Modelle scheiden aus: Es gibt keine tausend Scans von dir, und für Gollum kann es keine geben. Teure Rechnungen dürfen einmalig beim Vorbereiten laufen, etwa ein Korrekturvorschlag. Beim Abspielen werden nur Stärken angepasst und Formen addiert.

## C. Empfohlene Architektur

Die Kette bleibt, wie sie ist. An vier Stellen kommt etwas Kleines dazu, und jede Information hat genau einen Ort.

```mermaid
flowchart TD
  A["<b>1 Eingang</b><br/>Aufnahme aus der Kamera, Keys und Regler von Hand<br/>Liegt in: Aufnahme-Datei und Zeitleiste"]
  B["<b>2 Bedeutung</b><br/>Gemeinsame Namen: Kiefer, Lächeln, Nase rümpfen<br/>Liegt in: deinem Darsteller-Profil"]
  C["<b>3 Regler des Charakters</b><br/>Kiefer, Lider, Blick und Stärken, nach den Ebenen<br/>Liegt in: Szene"]
  D["<b>4 Verformung des Charakters</b><br/>Seine eigenen Targets, von dir geformt oder behalten<br/>Liegt in: Mesh der Figur"]
  E["<b>5 Fertige Form</b><br/>Mischen, Kiefer, Lider und Augen drehen, SubD<br/>Liegt nirgends, wird immer neu berechnet"]
  N1["<b>Neu: Hinweis bei gleichen Bildern</b><br/>„Diese zwei Ausdrücke zeigen fast dieselbe Form“"]
  N2["<b>Neu: Regeln fürs Zusammenspiel</b><br/>Mitziehen und weiche Grenzen, je Charakter, abschaltbar"]
  N3["<b>Neu: Kombinationskorrekturen</b><br/>Wirken nur, wenn zwei Bewegungen zusammenkommen"]
  N4["<b>Neu: Stauchung und Dehnung sehen</b><br/>Eine Ansicht. Sie zeigt nur und verändert nichts"]
  A --> B --> C --> D --> E
  B --- N1
  C --- N2
  D --- N3
  E --- N4
  N4 -. "Du siehst, wo es klemmt, und formst nach" .-> N3
  classDef neu stroke:#2a6fdb,stroke-width:3px
  class N1,N2,N3,N4 neu
```

*Empfohlene Architektur: Fünf Zuständigkeiten bleiben, vier kleine Ergänzungen kommen dazu (blau umrandet).*

**Kombinationskorrekturen** sind der wichtigste Teil. Eine Form wie „Lächeln bei offenem Kiefer“ wirkt nur, wenn beide Bewegungen da sind. AD-053 hat sie als Slice 4 schon entworfen.

**Regeln fürs Zusammenspiel** ändern Stärken, nie Punkte. Drei Arten genügen am Anfang:

- **Mitziehen:** Nase rümpfen nimmt bei dieser Figur 20 % Brauen runter mit.
- **Weiche Grenze:** Mehrere Bewegungen in derselben Region schaukeln sich nicht beliebig hoch. Bei Übertreibung lässt sich die Grenze abschalten.
- **Obergrenze je Bewegung:** Das Lächeln dieser Figur endet zum Beispiel bei 70 %. Im Hammerkopf-Video behob genau das eine verbogene Nase und Lider, die vom Auge abstanden.

**Die Ansicht** zeigt, wo Haut sich staucht oder dehnt. Sie ist Messgerät und Wegweiser, kein Teil der Verformung. Grenzen für echte Hautdehnung würde ich nicht beim Abspielen erzwingen. Das wäre eine Simulation, und sie würde deine Formen heimlich verändern.

**Festigkeit je Region** ist die eine anatomische Angabe, die ich nach dem Video ergänzen würde. Sie gehört zu Feld 4. Targets wissen nicht, wo Knochen liegt. Vier Stufen reichen: Knochen, fester Wulst, behält seine Form, weich. Mirai dämpft damit seine Vorschläge und warnt in der Ansicht, wenn sich Festes verformt. Beim Abspielen verschiebt sie keine Punkte.

### Was bewusst nicht im Bild steht

- **Kiefer, Lider und Blick bleiben eigene Regler.** Animatomy trennt Kiefer und Augen ebenfalls von den Kurven. Das Zusammenspiel liest sie nur als Auslöser.
- **Glätten bleibt bei der Aufnahme.** Hinter den Regeln würde es auch deine Keys verwaschen.
- **Atmen und Nachschwingen** passen später auf eine eigene Animationsebene. Im Hammerkopf-Video kam der Atem ebenfalls zuletzt und betraf auch Brust und Hals.

## Andere Charaktere, MediaPipe und Bedienung

### Andere Charaktere

Gemeinsam sind nur die Namen der Bewegungen und ihre Stärken. Aussehen, Grenzen und Zusammenspiel gehören jeder Figur selbst.

| Figur | Geht heute | Fehlt |
| --- | --- | --- |
| Mensch | Zuordnung und Vorschläge sollten funktionieren. Im Repo ist dazu kein Test mit einem zweiten Kopf festgehalten. | Ein Test mit einem zweiten Kopf |
| Gollum | Alles aus Slice 1 bis 3 | Kombinationskorrekturen |
| Hammerkopf mit großen Augen | Targets formen und von Hand animieren | Aufnahme empfangen, auch nicht von Hand zugeordnet |

**Warum der Hammerkopf scheitert:** Der Charakter-Satz ist Teil der Gesichtszuordnung. Die verlangt genau zwei Augen, einen Kieferregler und ein Gesicht, das sich auf das Menschengesicht legen lässt. Wer das nicht hat, bekommt gar keinen Charakter-Satz. Außerdem gilt sie je Szene nur für einen Kopf.

Die Lösung ist überschaubar: Der Satz wird eigenständig. Du ordnest dann von Hand zu, etwa „Nase rümpfen“ zu „Hammerstirn falten“. Automatische Vorschläge gibt es weiter nur für menschenähnliche Gesichter. Eine Bewegung sollte außerdem mehrere Targets ansprechen können, heute ist es genau eines.

### MediaPipe

MediaPipe bleibt ein Messgerät. Das ist heute schon so und sollte so bleiben.

- **Rauschen** wird an den gemessenen Punkten geglättet, getrennt von der Deutung.
- **Widersprüche** löst die Umrechnung zum größten Teil, weil sie alle Ausdrücke gemeinsam ausgleicht. Eine zusätzliche Konfliktlogik brauchen wir nach den Messungen nicht.
- **Mehrere Signale für eine Bewegung** gehören in das Zusammenspiel je Figur, nicht in die Aufnahme. Sonst würde Gollums Anatomie die Messung deines Gesichts verfälschen.
- **Handanimation** läuft durch dieselben Regler und braucht nie eine Aufnahme.

### Bedienung ohne neue Panels

| Du willst | Wo | Stand |
| --- | --- | --- |
| Regionen ansehen und ändern | Gesichtszuordnung | vorhanden |
| Richtung und Stärke einer Bewegung ändern | Target formen, Regler bis 200 % | vorhanden |
| Aufnahme und Handarbeit mischen | Animationsebenen | vorhanden |
| Übertreiben oder abschalten | Stärke und Stumm je Region | vorhanden |
| Stauchung und Dehnung sehen | Schalter in der Ansicht, wie bei der Gewichtsfarbe | neu, Slice 1 |
| Kombination korrigieren | Morph-Bereich: „folgt Kiefer **und** Lächeln“ | neu, Slice 2 |
| Mitziehen und Grenzen | Zeilen beim Charakter-Satz, einzeln abschaltbar | neu, Slice 4 |

Die Ansicht ist auch als Werkzeug beim Formen sinnvoll, nicht nur zur Kontrolle. Du siehst beim Ziehen sofort, wo Haut zusammengeschoben oder überdehnt wird. Verlorenes Volumen zeigt sie nicht, dafür bleibt dein Auge zuständig.

## D. Fahrplan

Jeder Slice bringt dir etwas Benutzbares und hat eine Stelle, an der wir aufhören dürfen.

| Slice | Inhalt | Dein Test | Weiter oder stopp | Format |
| --- | --- | --- | --- | --- |
| 1. Dehnung sehen (Machbarkeit) | Farbansicht für Stauchung und Dehnung. Dazu Muskelringe um Augen und Mund und einige Strahlen, auf dem Darstellergesicht und auf Gollum in derselben Farbskala. Die Länge jeder Linie läuft als Kurve über die Zeit mit, Vorlage gegen Gollum. | Kiefer-Gewichte an der Wange weicher malen, dann die Mundwinkel nachformen, bis die Linien auf Gollum zur Vorlage passen. Beides geht mit vorhandenen Werkzeugen. | Weiter, wenn die Ansicht Stellen zeigt, die du ohne sie übersehen hättest. Sonst bleibt sie ein kleiner Schalter. | bleibt |
| 2. Kombinationskorrekturen | AD-053 Slice 4: Ein Target folgt zwei Bewegungen zugleich. | „Wut“ und Lächeln bei offenem Kiefer reparieren. | Weiter, wenn etwa 10 Kombinationen für überzeugende Wut reichen. | 25 |
| 3. Zweite Figur | Charakter-Satz löst sich von der Gesichtszuordnung. Zuordnung von Hand, eine Bewegung auf mehrere Targets, Obergrenze je Bewegung und Festigkeit je Region. Ringe und Strahlen zeichnest du bei dieser Figur selbst. Wenige Gruppenkurven zeigen Vorlage gegen Figur. | Dieselbe Aufnahme auf Gollum und auf einer Kreatur. | Weiter, wenn beide nach sich selbst aussehen und nicht nach demselben Gesicht. | offen (E-5) |
| 4. Zusammenspiel | Mitziehen und weiche Grenzen, zuerst nur für die Sitzung, ohne zu speichern. | Aufnahme mit und ohne Regeln vergleichen, an beiden Figuren. | Stopp, wenn Slice 2 schon genügt. Erst nach deinem Ja wird gespeichert. | erst danach |
| 5. Spannungslinien | Wenige Linien auf der Haut steuern Korrekturen aus 4 bis 6 Beispielposen. | Vergleich mit den Korrekturen aus Slice 2. | Nur bauen, wenn eine Figur die 64 Targets sprengt oder du dich in Kombinationen verlierst. | offen |

Der Hinweis auf fast gleiche Ausdrücke ist klein und kann mit Slice 1 mitlaufen. Die Rest-Ebene (AD-053 Slice 5) bleibt unabhängig davon und kann warten.

**Verhältnis zur Durchsicht des Gesichtssystems vom 29.12.:** Slice 2 hier ist dort Paket 4. Die Pakete 2 (Bedienung ordnen) und 3 (genauere Übertragung) bleiben gültig und lassen sich dazwischenschieben. Paket 5 (Kopfdrehung) würde ich nach dem Video vorziehen, weil der Kopf dort viel vom Leben trägt.

**Warum die zweite Figur vor den Regeln kommt:** Ob das System zu mehreren Charakteren passt, ist das größere Risiko. Regeln, die nur an Gollum entstanden sind, wären wahrscheinlich Gollum-Regeln.

**Deine offenen Praxistests** sind für Slice 1 keine Voraussetzung. Vor Slice 2 sollten §14.2 bis §14.3b aber durch sein, denn Slice 2 baut direkt darauf auf.

### Slice 1 genauer

- **Umfang:** Farbe auf dem Netz aus dem Vergleich zwischen Ruheform und aktueller Pose, mit einem Regler für die Empfindlichkeit. Genutzt wird die Farbanzeige, die es für Gewichte schon gibt. Die Muskellinien kommen über die Gesichtszuordnung automatisch auf Gollum.
- **Nicht enthalten:** neues Rig, neue Targets-Automatik, Speicherung, Änderungen am Core.
- **Kosten:** Die Rechnung brauchte für Gollum im Container 0,35 ms je Bild. Auf deinem PC erwarte ich das Zwei- bis Vierfache, gemessen ist das noch nicht.
- **Fertig, wenn:** Farben stimmen an einer künstlich gedehnten Testfläche, das Abspielen bleibt flüssig, und du hast die Mundwinkel-Stelle beurteilt.

## E. Offene Entscheidungen

Für den Start zählt nur E-1. E-2 legt die Richtung fest, alles Weitere wird erst vor dem jeweiligen Slice fällig.

| Nr. | Frage | Möglichkeiten und Folgen | Empfehlung | Wann |
| --- | --- | --- | --- | --- |
| E-1 | Womit anfangen? | **Ansicht zuerst:** klein, kein Risiko, hilft bei allem danach. **Kombinationskorrekturen zuerst:** schneller sichtbare Wirkung, aber du formst ohne Messgerät und änderst das Dateiformat vor den offenen Praxistests. | Ansicht zuerst | jetzt |
| E-2 | Bleiben Morph-Targets die Grundlage? | **Ja:** Deine Targets sind die Anatomie, Regeln ergänzen sie. **Eigene anatomische Schicht:** mehr Automatik, doppelte Pflege, großer Umbau. | Ja | jetzt oder mit E-1 |
| E-3 | Kombinationskorrekturen bauen? | Der Entwurf und Format 25 sind seit dem 26.12. angenommen. Es fehlt nur dein Startsignal. | Ja, nach deinen Praxistests | vor Slice 2 |
| E-4 | Welche zweite Figur? | **Eigener Kreaturenkopf:** ehrlichster Test, du musst ihn bauen. **Drache aus dem Repo:** sofort da, Mund und Lider sind ungeprüft. **Menschlicher Kopf:** einfach, beweist aber wenig. | Eigener Kreaturenkopf, grob genügt | vor Slice 3 |
| E-5 | Wo liegt der Charakter-Satz? | **Neben der Szene wie heute:** kein neues Format, kann verloren gehen. **In der Szene:** sicher, braucht ein neues Format und eine Core-Entscheidung. | In der Szene, mit Zweitmeinung | vor Slice 3 |
| E-6 | Wie wirken Grenzen? | **Weich mit Schalter:** Übertreibung bleibt möglich. **Hart:** sicher, nimmt dir aber Kontrolle. **Nur anzeigen:** Du entscheidest jedes Mal selbst. | Weich, am Anfang aus | vor Slice 4 |
| E-7 | Was heißt Blender 2.79b für dich konkret? | **Formen als OBJ:** geht heute, eine Datei je Form. **Shape Keys oder Animation:** müsste neu gebaut werden, im Repo ist 2.79b nirgends erwähnt. | Vorerst OBJ | wenn du es brauchst |

Dein Ja brauche ich bei allen sieben. Bei E-2, E-5 und E-6 empfehle ich zusätzlich eine Zweitmeinung, weil sie Architektur festlegen. Messart, Farben und Rechenweg der Ansicht entscheidet die Technik.

## F. Risiken und was wir lassen sollten

Das größte Risiko ist nicht die Technik, sondern zu viel davon.

- **Bauen vor Beurteilen.** Seit dem 26.12. sind drei Slices und zwei Nachbesserungen entstanden, zu keinem steht ein abschließendes Urteil im Repo. Jeder weitere Slice baut darauf auf.
- **Zwei Wahrheiten.** Eine Muskelschicht neben den Targets müsste bei jeder Änderung mitgepflegt werden. Beim ersten Widerspruch weiß niemand, was gilt.
- **Heimliche Automatik.** Regeln, die beim Abspielen Punkte verschieben, zerstören das Vertrauen in deine Formen. Deshalb ändern sie nur Stärken, sind sichtbar und einzeln abschaltbar.
- **Explodierende Kombinationen.** Gollum 2002 hatte am Ende rund 900 Formen. Gegenmittel sind wenige, gezielte Paare, die Ansicht als Wegweiser und die Grenze von 64.
- **Drei Bewegungen zugleich.** Slice 2 verbindet nur zwei. „Wut“ braucht vermutlich mehrere Paare, und ob das reicht, ist offen.
- **Regeln nach Lehrbuch.** Muskelwissen über Menschen gilt nicht für den Hammerkopf. Mirai schlägt vor, du legst fest.
- **Die Farben als Urteil missverstehen.** Kräftige Farbe heißt „hier passiert viel“, nicht „falsch“. Starke Dehnung am Mundwinkel ist oft richtig.

**Lassen sollten wir:** 178 Kurven, Muskel- oder Gewebesimulation beim Abspielen, trainierte Netze, Kantenringe als Steuerdaten und ein eigenes Anatomie-Panel.

## Belegt, gemessen, vermutet

| Aussage | Grundlage |
| --- | --- |
| Slice 1 bis 3 sind gebaut, 4 und 5 nicht. Formen werden nur addiert. | Im Code gelesen, `main` @ `4d4e3f9`. Die Projekttests habe ich nicht laufen lassen. |
| Summen stauchen die Haut stark, Einzelformen kaum. | Gemessen an Head_09 mit einer fremden Testaufnahme |
| Kombinationskorrekturen führen zu filmreifer Qualität. | Belegt durch Gollum 2002, dort in Handarbeit |
| Wenige Paare genügen für überzeugende Wut. | Vermutung, Slice 2 prüft sie |
| Mitziehen und weiche Grenzen verbessern das Ergebnis je Figur. | Vermutung, Slice 4 prüft sie |
| Die Ansicht läuft flüssig auf deinem PC. | Schätzung aus der Container-Messung |
| Dieselben Bewegungsnamen tragen auch nichtmenschliche Figuren. | Ein Einzelbeispiel von Hand (Jinanavin). Für Aufnahmen bleibt es eine Vermutung, Slice 3 prüft sie. |

### Quellen

- Mirai-Bastel: [AD-053](../architecture/AD-053-PERFORMANCE-CAPTURE-PERFORMER-CHARACTER-SETS.md), AD-045, AD-046, AD-048, AD-051, AD-052, [CHARACTER_SYSTEMS_RESEARCH](CHARACTER_SYSTEMS_RESEARCH.md)
- [Animatomy, Wētā FX](https://www.wetafx.co.nz/assets/Uploads/PDFs/animatomy.pdf) und [Interview dazu](https://beforesandafters.com/2023/06/16/going-deep-on-muscle-strains/)
- [Raitt und Minter: Digital Sculpture Techniques](http://www.theminters.com/misc/articles/derived-surfaces/derived-surfaces.pdf)
- Gollum: [Animation World Network](https://www.awn.com/animationworld/two-towers-face-face-gollum), [Game Developer](https://gamedeveloper.com/marketing/postcard-from-gdc-2004-building-gollum), [Lewis u. a. 2005](https://www.scribblethink.org/Work/BLENDSHAPEI3D.pdf)
- [Schleifer: Gollum and Me](https://www.awn.com/vfxworld/gollum-and-me-my-precious-experience), Animation World Network
- [Jinanavin: One creature, two kinds of rage](https://www.youtube.com/watch?v=2e2xZqdfK98), Video in Einzelbildern durchgesehen
- [Bickel u. a. 2008: Pose-Space Animation](https://cg.cs.tu-dortmund.de/publications/2008-faces.pdf)
- [Blender Studio: Procedural Wrinkles](https://studio.blender.org/blog/procedural-wrinkles/)
- [Disney Research 2022: Local Anatomically-Constrained Retargeting](https://studios.disneyresearch.com/2022/07/24/local-anatomically-constrained-facial-performance-retargeting), nur die Kurzfassung gelesen: Übertragung von Mensch zu Mensch
- Testaufnahme: [Multiface](https://github.com/facebookresearch/multiface), Meta Platforms (Wuu u. a. 2022), CC BY-NC 4.0

## §17 Umsetzungsstand Slice 1: Stauchung und Dehnung

**Stand 2026-12-30.** Gebaut auf `claude/project-thread-b6zluy` (Basis `main` @ `496df2b`). Freigabe durch Manu am selben
Tag: E-1 (Ansicht zuerst) und E-2 (Morph-Targets bleiben die Grundlage), „ONLY to the first implementation slice“.
**Erstes Urteil von Manu am selben Tag: „sehr hilfreich“ (Wortlaut in §17.9).** Die einzelnen Schritte aus §17.8 sind noch
offen. Ob und wie es weitergeht, entscheidet Manu.

### 17.1 Was gebaut wurde

Ein zugeklappter Abschnitt „Stauchung und Dehnung“ in Modelling, Skinning und Animation:

- **Farben zeigen:** färbt das gerade bearbeitete Objekt. Blau ist gestaucht, Hellgrau unverändert, Orange gedehnt.
  Dazu ein Regler „Volle Farbe ab“ (5 bis 100 %, Start 30 %), der Vergleich „Ruheform“ oder „Diese Form“, die Fläche
  über der Schwelle, das stärkste Hundertstel und der Wert unter dem Mauszeiger.
- **Gesichtslinien:** 14 Linien (Mundring oben und unten; Mundwinkel-Kiefer, Wange-Kiefer, Lächeln, Nasenfalte und Stirn
  je rechts und links; Brauen zusammen; Kinn) auf Gollum und auf dem Darstellergesicht daneben, in derselben Farbskala.
  Eine Tabelle nennt die Längenänderung beider Gesichter.
- **Verlauf:** Kurve der gewählten Linie über der Zeitleiste, Darsteller violett, Gollum grün. Klicken oder Ziehen setzt
  das Bild. „Verlauf messen“ rechnet Gollums Kurve einmal über die ganze Zeitleiste. Nach einer Änderung an Gewichten,
  Form oder Keys bleibt die alte Kurve gestrichelt als „vorher“ stehen.

Nichts davon ändert Geometrie, Morph-Gewichte, Rig, Undo-Verlauf oder Szenendatei. Es gibt keine automatische Korrektur,
kein neues Format und keine Änderung am Core. Beim Laden einer Szene ist alles aus.

### 17.2 Was wiederverwendet wurde

| Vorhanden | Wofür |
| --- | --- |
| Farbanzeige der Gewichte (`WeightHeat`, `gl_shading`) | Farben auf Netz und SubD-Fläche. `StrainHeat` ist eine Unterklasse. |
| `SurfacePositions` (die Fläche nach Morph, Kiefer, Lidern und Skelett) | die gemessene Form |
| Gesicht zuordnen (`derived.fit`) | Lage der Linien auf Gollum |
| Darsteller und Aufnahme-Ebene (AD-053) | Punkte und Zeitbezug des Darstellergesichts |
| Bereiche, Zeitleiste und Panel-Bausteine (AD-030 §16) | Bedienung |

Neu: `src/mirai/strain.py` (Messung), `strain_lines.py` (Linien), `controllers/strain.py` (Ablauf),
`src/viewport/gl_strain_lines.py` (Linien zeichnen), `src/gui/strain_model.py` und `strain_panel.py`.

Nebenbei behoben: Die Farbanzeige flackerte in Ruheform, weil sie mit der Haut darunter auf gleicher Tiefe lag. Das betraf
auch den Gewichte-Raum.

### 17.3 Wie gerechnet wird

Jedes Dreieck der Ruheform wird mit demselben Dreieck in der aktuellen Pose verglichen. Daraus folgen die stärkste und die
schwächste Längenänderung in der Fläche, egal in welche Richtung die Kanten laufen (die Hauptdehnungen des
Deformationsgradienten). Je Punkt gilt das flächengewichtete Mittel der angrenzenden Dreiecke. Gefärbt wird die stärkere
der beiden Änderungen: +100 % heißt doppelt so lang, −50 % halb so lang.

- Verschieben und Drehen ergibt 0, die Kamera spielt keine Rolle.
- Gleichmäßiges Vergrößern zählt als Dehnung, das ist gewollt.
- Entartete Dreiecke zählen nicht mit. Ein Punkt ganz ohne Wert wird dunkel gefärbt, nicht neutral.
- Passt die gemerkte Vergleichsform nicht mehr zum Netz, wird sie verworfen und wieder gegen die Ruheform verglichen.

Eine Gesichtslinie ist ein Zug aus Strecken zwischen festen Punkten auf der Haut. Ihr Wert ist Länge jetzt durch Länge in
Ruhe, für jedes Gesicht gegen die eigene Ruheform.

### 17.4 Gemessen und abgeleitet

| Aussage | Art |
| --- | --- |
| Längen- und Flächenänderung der Haut gegen die Ruheform | gemessen, geometrisch |
| Wo eine Linie auf Gollum liegt | abgeleitet aus der Gesichtszuordnung. Linien, deren Punkte zu weit weg oder auf der falschen Lippe landen, melden das und bekommen keinen Wert. |
| Welcher Muskel eine Änderung verursacht | **nicht gemessen.** Gleiche Dehnung heißt nicht gleicher Muskel, und die Namen der Linien beschreiben nur ihre Lage. |
| Ob eine kräftige Farbe ein Fehler ist | **nicht gemessen.** Das beurteilt Manu. |

### 17.5 Prüfstein Kiefer und Wange

`Gollum_Head_09`, Morph-Gewichte auf 0, volle Farbe ab 30 %. Anteile beziehen sich auf die ganze Kopfoberfläche:

| Pose | über 30 % gedehnt | über 30 % gestaucht | stärkstes Hundertstel |
| --- | --- | --- | --- |
| neutral | 0 % | 0 % | 0 / 0 |
| Kiefer 50 | 0,5 % | 0,0 % | +23 % / −21 % |
| Kiefer 100 | 4,0 % | 3,4 % | +58 % / −50 % |
| Kiefer 100 und „Target 1“ 100 | 5,9 % | 4,2 % | +60 % / −52 % |

![Oben Gollum ohne, unten mit Ansicht: neutral, Kiefer 50, Kiefer 100, Kiefer 100 mit Target 1](anatomical_face_assets_2026-12-30/kiefer_wange.jpg)

Bei offenem Kiefer liegt ein geschlossenes orangefarbenes Feld auf der Wange, vom Mundwinkel bis zur Kieferkante. Blau sitzt
unter dem Kiefer am Hals. Im normalen Bild darüber ist dieses Feld kaum zu erkennen.

Mit der Multiface-Testaufnahme (1689 Bilder, 564 davon gemessen) bestätigt der Weg durch die App die Untersuchung:

| Linie | Gleichlauf Darsteller und Gollum (Korrelation) | übliche Spanne (ohne die äußersten 2 % der Bilder je Seite) |
| --- | --- | --- |
| Mundring oben / unten | 0,95 / 0,93 | |
| Lächeln, Nasenfalte, Brauen, Stirn, Kinn | 0,63 bis 0,87 | |
| Wange-Kiefer rechts / links | 0,36 / 0,23 | Mensch −5 bis +6 %, Gollum −1 bis +26 % |
| Mundwinkel-Kiefer rechts / links | 0,10 / 0,08 | Mensch −9 bis +20 %, Gollum −3 bis +38 %, Spitze +50 % |

Beim Öffnen bleibt die Länge der Wange beim Darsteller fast gleich, bei Gollum wird sie deutlich gezogen. Wegen der Lizenz liegen die
Bilder dieser Aufnahme nicht im Git.

### 17.6 Leistung

Container mit Software-Grafik, `Gollum_Head_09`, Median. Zeichenzeiten sind dort nur untereinander vergleichbar.

| Zustand | Aktualisieren | Zeichnen |
| --- | --- | --- |
| Bildwechsel, alles aus | 9,9 ms | 65 ms |
| Bildwechsel, Farben | 11,6 ms | 65 ms |
| Bildwechsel, Farben und Linien | 13,0 ms | 77 ms |
| Bildwechsel, dazu Verlauf mit zwei Kurven | 11,3 ms | 67 ms |
| Stillstand, alles aus / alles an | 0,5 / 0,9 ms | 44 / 54 ms |

- Die Streuung zwischen zwei Läufen liegt bei etwa 2 ms beim Aktualisieren und 10 ms beim Zeichnen.
- Die Farbrechnung kostet 0,9 bis 1,1 ms je Bild. Die 0,35 ms der Untersuchung galten nur für die Dehnungsrechnung. Dieser
  Teil allein braucht jetzt 0,44 ms, dazu kommen Mitteln auf die Punkte und Einfärben.
- Die Ruheform wird einmal vorbereitet. Gerechnet wird nur, wenn sich Form, Vergleich oder Regler ändern.
- „Verlauf messen“ brauchte 8 bis 10 s für 564 Bilder, in kleinen Stücken, das Fenster bleibt bedienbar.
- **Referenz-PC (Q9550, GeForce 9800 GTX): nicht gemessen.** Der Abschnitt zeigt „Rechenzeit je Bild“, damit Manu den Wert
  dort ablesen kann.

### 17.7 Grenzen

- `Gollum_Head_14` liegt nicht im Repo und ist ungetestet.
- Die Linien brauchen die Gesichtszuordnung. Sie wird nicht gespeichert, deshalb muss „Gesicht zuordnen“ einmal je Sitzung
  geöffnet werden (11 bis 17 s im Container, 59 s auf dem Referenz-PC laut AD-051).
- Der Vergleich mit dem Darsteller braucht eine importierte Aufnahme (AD-053 Slice 3) und den geladenen Take.
- Linien lassen sich nicht frei zeichnen. Liegt eine falsch, wird die Zuordnung korrigiert.
- Bei SubD gehören die Farben zum Grundnetz und werden auf die glatte Fläche übertragen.
- Umgestülpte Dreiecke werden nicht eigens erkannt, gemessen werden nur Längen.
- Eine Linie misst Strecken zwischen Punkten, keine Falten dazwischen.
- Regler ohne Keys gehen in „Verlauf messen“ mit ihrem jetzigen Wert ein.
- „Diese Form“ gilt nur für die Sitzung und wird beim Wechsel des Objekts oder der Morph-Ansicht verworfen.
- Die Tönung der Gesichtsregionen scheint leicht durch die Farben. In „Alte Anordnung“ gibt es den Abschnitt nicht.
- Andere Figuren als Gollum sind für die Linien nicht vorgesehen. Die Farben laufen auf jedem Netz.

### Tests

Neu: `test_strain.py` (künstliche Stauchung, Dehnung, Ruhe, Drehung, entartete Dreiecke, Farbklassen, Wechsel der
Vergleichsform), `test_strain_lines.py`, `test_strain_app.py`, `test_gui_strain_model.py` und `test_gui_strain_window.py`
(echtes Fenster, Bedienung mit der Maus, Farben im Bild, kein Flackern, kein Undo-Schritt). Ganze Testreihe am 2026-12-30 im
Container: ein Fehler, `test_interaction_structure.py::test_i_application_init_sets_only_non_modal_fields`. Er besteht
ohne diese Änderung genauso (`_face_refresh`, `_face_map_own_controls`) und wurde nicht angefasst.

### 17.8 Praxistest für Manu (etwa 25 Minuten)

Arbeite mit einer **Kopie** deiner Szene, am besten von `Gollum_Head_14`.

1. **Farben (5 min).** Bereich Skinning, Abschnitt „Stauchung und Dehnung“ aufklappen, „Farben zeigen“ an. In Ruhe muss der
   Kopf hellgrau sein. Dann den Kiefer langsam bis 100 öffnen und am Schluss einen Ausdruck dazunehmen. Frage: Zeigen dir
   die Farben eine Stelle, die dir vorher nicht aufgefallen ist?
2. **Rechenzeit (1 min).** Unten im Abschnitt „Rechenzeit je Bild“ ablesen und mir die Zahl schreiben. Ruckelt der
   Kieferregler mit Farben mehr als ohne?
3. **Damit arbeiten (10 min).** Kiefer offen lassen, „Gewichte malen“ öffnen und die Kiefer-Gewichte an der Wange weicher
   auslaufen lassen. Die Farben bleiben dabei an und ändern sich mit jedem Strich. Willst du die Gewichte selbst sehen,
   schalte „Farben zeigen“ kurz aus. Frage: Wird das orange Feld gleichmäßiger, und sieht die Wange dann auch ohne Farben besser aus?
4. **Linien (5 min).** „Gesicht zuordnen“ einmal öffnen, warten, schließen. Dann „Gesichtslinien“ an. Liegen die Linien auf
   Gollum an sinnvollen Stellen? Mit einer importierten Aufnahme steht dein Gesicht daneben.
5. **Verlauf (4 min).** Zeile „Mundwinkel-Kiefer rechts“ anklicken, „Verlauf messen“, dann in der Kurve auf eine Spitze
   klicken. Frage: Findest du so schneller das Bild, an dem Gollum anders zieht als du?

**Die entscheidende Frage:** Hilft dir die Ansicht, Verformungsfehler zu finden und zu beheben, die du sonst schwer sehen
oder verstehen würdest? Wenn nein, bleibt sie ein kleiner Schalter, und wir bauen darauf nicht weiter.

### 17.9 Urteile

**Manu, 2026-12-30, erstes Urteil:** „Linien über die vergleichen sehr hilfreich. Dehnen und stauchen auch. Damit könnten
wir zB auch später Textur Maps steuern, zusätzlicher Mehrwert“

- **Nicht genannt und deshalb offen:** welche Schritte aus §17.8, welche Szene und welcher PC getestet wurden, die
  „Rechenzeit je Bild“ und ob damit schon ein Fehler gefunden und behoben wurde.
- **Idee für später, kein Bauauftrag:** Stauchung und Dehnung steuern Textur-Maps. Prozedurale Falten und
  LookDev-Änderungen gehörten ausdrücklich nicht zu Slice 1. Der Satz gibt keinen weiteren Slice frei, E-3 bis E-7 bleiben
  offen.

## §18 Umsetzungsstand Slice 2: Kombinationskorrekturen

**Gebaut 2026-12-30**, nach Manus Startsignal (E-3): „Ja, das kommt später. Würde jetzt mit Slice 2 starten“. „Das kommt
später“ ist hier als Antwort auf die Idee mit den Textur-Maps (§17.9) gelesen.

- **Was es ist:** Ein Korrektur-Ziel folgt zwei Bewegungen zugleich und wirkt nur, wenn beide da sind. Jede Quelle kann
  Kiefer, Lid, Blick oder ein anderes Morph-Ziel sein. Verrechnet wird als „Produkt“ oder „Kleinster Wert“.
- **Was es nicht ist:** Mirai formt keine Korrektur selbst, und es gibt keine Mitzieh-Regeln oder Grenzen (E-6, Slice 4).
- **Technik, Messwerte, Grenzen:** [AD-053 §22](../architecture/AD-053-PERFORMANCE-CAPTURE-PERFORMER-CHARACTER-SETS.md#22-slice-4-implementation-note-2026-12-30)
  (dort heißt dieser Slice 4).
- **Praxistest:** [AD-053 §14.4](../architecture/AD-053-PERFORMANCE-CAPTURE-PERFORMER-CHARACTER-SETS.md#144-slice-4-kann-ich-reparieren-was-nur-im-zusammenspiel-kaputtgeht-ca-25-minuten-2026-12-30),
  etwa 25 Minuten. Die Frage aus dem Fahrplan steht dort am Ende: Reichen etwa zehn Kombinationen für überzeugende Wut?
- **Reihenfolge an Mund und Wange:** Zuerst die Kiefer-Gewichte der Wange (§17.5), dann Korrekturen. Sonst verdeckt eine
  Korrektur einen Fehler der Gewichte.
