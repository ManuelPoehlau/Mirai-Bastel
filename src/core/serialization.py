"""Serialisierung: Scene-Hülle statt reinem Mesh-Dateiformat.

Bezug: V1_SPEC.md §12, AD-021 §5.3.

Architekturvertrag: das Format hat von Anfang an benannte Plätze für
morph_targets/rig/animation, auch wenn diese in V1 immer `null` sind.
Künftige Subsysteme erweitern das Format um einen benannten Platz.
Keine Versions-Migrations-Engine, kein Plugin-Serialisierungsframework
(§12) - absichtlich nicht Teil dieser Datei.

Version 2 (AD-021 M0) ist die erste und einzige Migration: die Geometrie
liegt nicht mehr unter `"mesh"`, sondern pro Objekt unter
`"objects"[i]["mesh"]` (unverändertes `Mesh.export_state()`-Format inkl.
`"symmetry"`). Version 1 wird weiter gelesen - als ein normales Objekt mit
Identitäts-Transform, das Edit-Objekt ist; geschrieben wird nur Version 2.
Das ist ein einzelner Lese-Zweig, keine Migrations-Engine.

Version 3 (Spiegelpaare, OBJECT_MIRROR_SYMMETRY_PROPOSAL §5.1, CORE_V1_FREEZE §7.1) ist
additiv: ein benannter Platz `"mirror_pairs"` (`a`/`b` = ObjectIds der Datei, `normal`,
`offset`) neben den reservierten Plätzen. Version 2 liest sich als Version 3 ohne Paare;
geschrieben wird nur Version 3. Ein Paar auf ein fehlendes Objekt macht die Datei ungültig.

Version 4 (Material pro Objekt, AD-024 §3, CORE_V1_FREEZE §7.1) ist additiv wie Version 3:
jedes Objekt trägt `"material"` (`null` = Standard-Look der App, sonst `base_color`, `specular`,
`glossiness`). Versionen 2 und 3 lesen sich als Version 4 ohne Material; geschrieben wird nur
Version 4. Ein ungültiges Material macht die Datei ungültig.

Version 5 (Punkt-Layer, AD-025 §4.2, CORE_V1_FREEZE §7.1 2026-10-27) ändert die Hülle nicht: die
Layer reisen in `Mesh.export_state()` (`"point_layers"`, `"layer_id_counter"`). Version 5 wird nur
geschrieben, wenn ein Mesh Punkt-Layer hat - sonst weiter 4 -, damit ein älterer Build eine Datei
mit Morph-Zielen ablehnt, statt die Ziele beim nächsten Speichern still zu verlieren. Gelesen
werden 2-5.

Version 6 (UVs und Textur, AD-026, CORE_V1_FREEZE §7.1 2026-10-29) ist additiv: die Face-Ecken-UVs
reisen in `Mesh.export_state()` (`"face_uvs"`), ein Objekt mit Textur trägt `"texture"` (ihr Pfad; ohne
den Schlüssel: keine). Wie Version 5 nur geschrieben, wenn ein Mesh UVs oder ein Objekt eine Textur hat (sonst
4 bzw. 5), damit ein älterer Build die Datei ablehnt, statt UVs und Textur beim Speichern still zu
verlieren. Gelesen werden 2-6.

Texturpfade relativ zur Szenendatei (Eye LookDev Phase 5, Manu 2026-11-16, AD-026 §7; keine neue Versionsnummer,
dieses Modul schreibt und liest `"texture"` weiter unverändert): ein relativer Pfad bedeutet "relativ zum Ordner der
Szenendatei", mit `/` getrennt. `src/mirai` (`mirai.texture_files`) schreibt eine Textur, die im Ordner der Szene oder
darunter liegt, so; jede andere absolut wie bisher, und löst beim Lesen relative Pfade gegen den Szenenordner auf (im
Speicher ist ein Texturpfad absolut). Ein älterer Build liest einen relativen Pfad gegen sein Arbeitsverzeichnis, findet
die Textur dann in der Regel nicht und zeigt das Objekt ohne sie; den Text des Pfads behält er und schreibt ihn beim
Speichern unverändert zurück (kein Datenverlust).

Version 7 (Rig und Gewichte, AD-028 §3.6, CORE_V1_FREEZE §7.1 2026-11-02) ist additiv: `"rig"` ist
`null` oder `{"bone_id_counter", "bones": [{"id", "name", "parent", "head", "tail", "roll"}, ...]}`
(geprüft über `core.rig.Rig`; ein ungültiges Rig macht die Datei ungültig), ein Gewichts-Layer reist
in `Mesh.export_state()` mit `"kind": "weights"`. Nur geschrieben, wenn die Scene ein Rig oder ein
Mesh einen Gewichts-Layer hat (sonst 4 / 5 / 6 wie bisher), damit ein älterer Build die Datei
ablehnt, statt Rig oder Gewichte beim Speichern still zu verlieren. Gelesen werden 2-7.

Version 8 (Gruppen und Ausblenden, Outliner 2026-11-07, CORE_V1_FREEZE §7.1) ist additiv: ein Objekt trägt
`"hidden": true` (fehlt = sichtbar) und `"parent": <ObjectId der Datei>` (fehlt = oberste Ebene); eine Gruppe ist ein
Objekt mit `"state": "group"` und leerem Mesh. Nur geschrieben, wenn ein Objekt eine Gruppe ist, ausgeblendet ist oder
ein Elternteil hat (sonst 4-7 wie bisher), damit ein älterer Build die Datei ablehnt, statt die Gruppen beim Speichern
still zu verlieren. Gelesen werden 2-8; ein ungültiger Verweis (fehlende/Nicht-Gruppe, Kreis, Edit-Objekt Gruppe oder
ausgeblendet) macht die Datei ungültig.

Version 8 trägt auch die Sichtbarkeit der Knochen (Outliner 2026-11-07): ein Knochen mit `"hidden": true` (fehlt =
sichtbar). Ein Rig mit ausgeblendetem Knochen wird als Version 8 geschrieben (sonst 7), damit ein älterer Build die
Datei ablehnt, statt die Ausblendung beim Speichern still zu verlieren.

Version 9 (Augen, AD-033 §4.2, CORE_V1_FREEZE §7.1 2026-11-15) ist additiv: ein Auge trägt `"eye": {...}` (die Werte
von `core.scene.EyeSpec`; fehlt = kein Auge). Nur geschrieben, wenn ein Objekt ein Auge ist (sonst 4-8 wie bisher), damit
ein älterer Build die Datei ablehnt, statt die Augen beim Speichern still zu verlieren. Gelesen werden 2-9; ein ungültiges
Auge macht die Datei ungültig.

Version 10 (Augen-Look, Eye LookDev Phase 3, Manu I-5 2026-11-16 "Core Change erlaubt", CORE_V1_FREEZE §7.1) ist
additiv: ein Auge trägt optional `"eye": {..., "look": {...}}` (die Werte von `core.scene.EyeLook`; fehlt = neutral).
Nur geschrieben, wenn ein Auge einen Look hat (sonst 4-9 wie bisher), damit ein älterer Build die Datei ablehnt, statt
den Look beim Speichern still zu verlieren. Gelesen werden 2-10; ein ungültiger Look macht die Datei ungültig.

Version 11 (Iris-Look, Eye LookDev Phase 4, Manu 2026-11-16 "1 go (v11)", CORE_V1_FREEZE §7.1) ist additiv: ein Look
trägt optional `"look": {..., "iris": {...}}` (die Werte von `core.scene.EyeIris`; fehlt = neutral, so lesen sich
v10-Dateien unverändert). Nur geschrieben, wenn ein Look Iris-Werte hat (sonst 4-10 wie bisher), damit ein älterer Build
die Datei ablehnt, statt die Iris-Werte beim Speichern still zu verlieren. Gelesen werden 2-11.

Version 12 (Lederhaut-Farbbild, AD-035 M1, Manu 2026-11-17 S-2, CORE_V1_FREEZE §7.1) ist additiv: ein Auge trägt optional
`"eye": {..., "sclera_texture": "<Pfad>"}` (`core.scene.EyeSpec.sclera_texture`; fehlt = kein Bild, so lesen sich
v9-v11-Dateien unverändert). Nur geschrieben, wenn ein Auge ein Lederhaut-Bild hat (sonst 4-11 wie bisher), damit ein
älterer Build die Datei ablehnt, statt das Bild beim Speichern still zu verlieren. Gelesen werden 2-12. Was der Pfad
bedeutet (relativ zur Szene, `<Szene>_textures/`), entscheidet `src/mirai` (`mirai.texture_files`).

Version 13 (Knochen-Verbindung, AD-036 §9, CORE_V1_FREEZE §7.1 2026-11-18) ist additiv: ein Objekt, das als starres
Teil einem Knochen folgt, trägt `"bone": <BoneId der Datei>` (fehlt = folgt keinem). Nur geschrieben, wenn ein Objekt
verbunden ist (sonst 4-12 wie bisher, eine Datei ohne Verbindung bleibt Byte für Byte gleich), damit ein älterer Build die
Datei ablehnt, statt die Verbindungen beim Speichern still zu verlieren. Gelesen werden 2-13. Ungültig (die Datei wird
abgelehnt): ein `"bone"` in einer Datei unter 13, ein Wert, der keine nicht negative ganze Zahl ist, eine Verbindung ohne
Rig und eine ID ab dem `bone_id_counter` des Rigs (ein Knochen, den es nie gab). Eine ID darunter, die das Rig nicht mehr
hat, lädt als tote Verbindung (das Objekt folgt nichts, AD-036 §4.1).

Version 14 (Bemalung, AD-037 §3, Manu 2026-11-18 P-3 "Go", CORE_V1_FREEZE §7.1) ist additiv: ein bemaltes Objekt trägt
`"paint": {"width", "height", "layers": [{"name", "image", "opacity", "visible", "blend"}, ...]}` (die Werte von
`core.scene.PaintStack`; fehlt = keine Bemalung). Nur geschrieben, wenn ein Objekt bemalt ist (sonst 4-13 wie bisher,
eine Datei ohne Bemalung bleibt Byte für Byte gleich), damit ein älterer Build die Datei ablehnt, statt die Ebenen beim
Speichern still zu verlieren. Gelesen werden 2-14. Ungültig (die Datei wird abgelehnt): ein `"paint"` in einer Datei unter
14 und jeder ungültige Stapel. Was ein Ebenen-Bildpfad bedeutet (relativ zur Szene, `<Szene>_textures/`), entscheidet
`src/mirai` (`mirai.paint.files`).

Version 21 (Mal-Kanäle, AD-037 §15, Manu 2026-12-06) ist additiv: eine Ebene eines anderen Kanals als Farbe trägt
`"channel"` (einer aus `core.scene.PAINT_CHANNELS`; fehlt = Farbe). Nur geschrieben, wenn eine Ebene einen anderen Kanal
hat (sonst bleibt die Datei Zeichen für Zeichen gleich). Ungültig: ein `"channel"` in einer Datei unter 21 und
`"channel": "color"` (die Farbe steht nie in der Datei).

Version 15 (LookDev-Material, AD-038 §18 LD-2, Manu 2026-11-21 „LookDev LD-2 umsetzen“, CORE_V1_FREEZE §7.1) ist
additiv: ein Objekt mit LookDev-Material trägt `"look": {"preset", "base_color", "albedo_source", "roughness",
"specular", "wrap", "wrap_tint", "backscatter", "backscatter_color", "adjusted"}` (die Werte von
`core.scene.LookMaterial`; fehlt = keines, der Raum zeichnet Neutral). Nur geschrieben, wenn ein Objekt eines hat (sonst
4-14 wie bisher, eine Datei ohne LookDev-Material bleibt Byte für Byte gleich), damit ein älterer Build die Datei
ablehnt, statt die Materialien beim Speichern still zu verlieren. Gelesen werden 2-15. Ungültig (die Datei wird
abgelehnt): ein `"look"` in einer Datei unter 15 und jedes ungültige Material.

Version 16 (LookDev-Maps, AD-039 §10 S7, Manu 2026-11-24 „Map-Pfade“ auf Q-P3-2, CORE_V1_FREEZE §7.1) ist additiv: ein
LookDev-Material mit Maps trägt `"maps": {["roughness"], ["normal"], ["translucency"], "normal_strength",
"normal_green_down"}` (die Werte von `core.scene.LookMaps`; nur die gesetzten Maps, mindestens eine; fehlt = keine). Nur
geschrieben, wenn ein Material Maps hat (sonst 4-15 wie bisher, Byte für Byte gleich), damit ein älterer Build die Datei
ablehnt, statt die Maps still zu verlieren. Gelesen werden 2-16. Ungültig (die Datei wird abgelehnt): ein `"maps"` in
einer Datei unter 16 und jede ungültige Map-Gruppe. Was ein Map-Pfad bedeutet (relativ zur Szene, `<Szene>_textures/`),
entscheidet `src/mirai` (`mirai.texture_files`).

Version 17 (Region-Materialien, AD-039 §9 S6, Manu 2026-11-24 LD-D8 „A, Regionen wie vorgeschlagen“, CORE_V1_FREEZE §7.1)
ist additiv: ein Objekt mit Region-Materialien trägt `"look_regions": [{"region", "look"}, ...]` (die Werte von
`core.scene.RegionLook`, höchstens `LOOK_REGIONS_MAX`, Namen eindeutig, die Reihenfolge ist die Bedeutung: bei
Überlappung gewinnt der spätere Eintrag; fehlt = keine, eine leere Liste wird nie geschrieben). Nur geschrieben, wenn ein
Objekt Region-Materialien hat (sonst 4-16 wie bisher, Byte für Byte gleich), damit ein älterer Build die Datei ablehnt,
statt die Region-Materialien still zu verlieren. Gelesen werden 2-17. Ungültig (die Datei wird abgelehnt): ein
`"look_regions"` in einer Datei unter 17, eine leere Liste und jeder ungültige Eintrag. Ob die Region im Mesh existiert,
entscheidet `src/mirai` (eine fehlende wird nicht gezeichnet, der Eintrag bleibt).

Version 18 (Lid-Regler, AD-043 §3.5, Manu 2026-12-03 L7 „ja“, CORE_V1_FREEZE §7.1) ist additiv: ein Rig mit Lid-Reglern
trägt `"rig": {..., "lid_controls": [{"eye", ["upper"], ["lower"], ["upper_closed"], ["lower_closed"]}, ...]}` (die Werte
von `core.rig.LidControl`, aufsteigend nach `eye`; ein fehlender Schlüssel ist None, eine geschlossene Drehung ist eine
3x3-Matrix in Zeilen; eine leere Liste wird nie geschrieben). Nur geschrieben, wenn das Rig einen Lid-Regler hat (sonst
4-17 wie bisher, ein Rig ohne Lid-Regler bleibt Byte für Byte gleich), damit ein älterer Build die Datei ablehnt, statt
die Regler still zu verlieren. Gelesen werden 2-18. Ungültig (die Datei wird abgelehnt): ein `"lid_controls"` in einer
Datei unter 18 (ein älterer Leser würde den Schlüssel sonst still überlesen), eine leere Liste und jeder ungültige
Regler (ein unbekannter Knochen, zwei Regler für ein Auge, ein Lidknochen in zwei Reglern oder als Auge eines anderen,
eine geschlossene Drehung ohne ihren Knochen, keine echte Drehung, die Einheitsmatrix, 180°).

Version 19 (Kiefer-Regler, AD-044 §3.5, Manu 2026-12-03 J2 „wie empfohlen“ und 2026-12-04 „Slice 1 in neuer Session
bauen“, CORE_V1_FREEZE §7.1) ist additiv: ein Rig mit Kiefer-Reglern trägt `"rig": {..., "jaw_controls": [{"bone",
["open_rotation"], ["open_translation"], "curve"}, ...]}` (die Werte von `core.rig.JawControl`, aufsteigend nach `bone`;
eine fehlende Drehung ist None, ein fehlendes Gleiten null - ein Gleiten von null wird nie geschrieben -, die Drehung
eine 3x3-Matrix in Zeilen; eine leere Liste wird nie geschrieben). Nur geschrieben, wenn das Rig einen Kiefer-Regler hat
(sonst 4-18 wie bisher, ein Rig ohne Kiefer-Regler bleibt Byte für Byte gleich), damit ein älterer Build die Datei
ablehnt, statt die Regler still zu verlieren. Gelesen werden 2-19. Ungültig (die Datei wird abgelehnt): ein
`"jaw_controls"` in einer Datei unter 19, eine leere Liste und jeder ungültige Regler (ein unbekannter Knochen, zwei
Regler für einen Knochen, ein Augen- oder Lidknochen eines Lid-Reglers, ein Gleiten ohne Drehung oder als Nullvektor
geschrieben, keine echte Drehung, die Einheitsmatrix, 180°, ein Verlauf außerhalb von [0, 1]).

Version 20 (Animation, AD-046 §5, Manu 2026-12-05 „E1–E5 wie empfohlen“ und „Jaw Open in neuer Session bauen“,
CORE_V1_FREEZE §7.1) füllt den reservierten Platz: eine Scene mit Animation trägt `"animation": {"fps", "start", "end",
"loop", "tracks": [{"kind", "ref", ["object"], ["dead_object"], "keys": [[frame, value, interp], ...]}, ...]}` (die Werte
von `core.animation.Animation`; `object` ist eine ObjectId der Datei, `dead_object` steht nur als true). Nur geschrieben,
wenn die Scene eine Animation hat - auch eine ohne Tracks - (sonst 4-19 wie bisher und `"animation": null`, Byte für Byte
gleich), damit ein älterer Build die Datei ablehnt, statt die Keys still zu verlieren. Gelesen werden 2-20. Ungültig (die
Datei wird abgelehnt): ein nicht-null `"animation"` in einer Datei unter 20 und jede ungültige Animation (§4 der AD). Eine
unbekannte `kind` ist gültig und bleibt erhalten (ein toter Track, D7). Die Zahl 20: E1, wer zuerst gebaut wird; AD-045
Slice 2 (Morph-Driver) bekommt die 22 (die 21 gingen an die Mal-Kanäle).

Version 22 (Morph-Driver, AD-045 §4.3 / §14, Manu 2026-12-07 „Slice 2 bauen“ auf das Review §14.5, CORE_V1_FREEZE
§7.1) ist additiv: ein Morph-Target, das einer Quelle folgt, trägt im Layer-Eintrag von `"point_layers"` (nach
`"new_point"`) `"driver": {"kind", "bone", "a", "b"}` (die Werte von `core.mesh.MorphDriver`; alle vier Schlüssel immer
geschrieben; ohne Driver fehlt der Schlüssel). Nur geschrieben, wenn ein Layer einen Driver hat (sonst 4-21 wie bisher,
Byte für Byte gleich), damit ein älterer Build die Datei ablehnt, statt die Verknüpfung still zu verlieren. Gelesen werden
2-22. Ungültig (die Datei wird abgelehnt): ein `"driver"` in einer Datei unter 22, ein `null`, eine unbekannte Quelle,
fehlende oder fremde Schlüssel, eine Knochen-ID, die keine nicht negative ganze Zahl ist, `a` / `b` außerhalb von
`0 <= a < b <= 1` und ein Driver an einem Gewichts-Layer. Ob das Rig den Knochen hat, prüft die Datei nicht: ein Driver
auf einen fehlenden Knochen lädt (eine tote Quelle, AD-045 §4.3).

Version 23 (Blick-Korrekturen und Lid-Folge, AD-048 §6 / §19, Manu 2026-12-13 „OK, wie 1-9 wie empfohlen“ und „Slice 1 in
neuer Session bauen“, CORE_V1_FREEZE §7.1) ist additiv: ein Driver darf eine der vier Blick-Quellen nennen
(`core.mesh.GAZE_DRIVER_KINDS`: `"gaze_temporal"`, `"gaze_nasal"`, `"gaze_up"`, `"gaze_down"`; `bone` = der
Augenknochen; Seite über 45°, hoch / runter über 35°, je auf 0...1 begrenzt - die Bedeutung der Arten), und ein
Lid-Regler trägt `"upper_follow"` / `"lower_follow"`: `[hoch, runter]` (die Werte von `core.rig.LidControl`, je in
[0, 1]; nur geschrieben, wenn nicht null). Nur geschrieben, wenn ein Driver eine Blick-Quelle hat oder ein Lid-Regler
dem Blick folgt (sonst 4-22 wie bisher, Byte für Byte gleich), damit ein älterer Build die Datei ablehnt, statt die
Verknüpfung oder die Folge still zu verlieren. Gelesen werden 2-23. Ungültig (die Datei wird abgelehnt): eine
Blick-Quelle in einer Datei unter 23, ein `"upper_follow"` / `"lower_follow"` in einer Datei unter 23, eine Folge ohne
ihren Lidknochen, als `[0, 0]` oder `null` geschrieben, nicht genau zwei Zahlen oder außerhalb von [0, 1].

Version 24 (Animations-Ebenen, AD-053 §5.4 / §13 Slice 3, Manu 2026-12-26 „P1-P12 wie empfohlen“ - P-6 gibt den Kern
frei - und 2026-12-28 „slice 3 angehen“, CORE_V1_FREEZE §7.1) ist additiv: eine Animation mit Ebenen trägt nach
`"tracks"` `"layers": [{"id", "name", "mode", "weight", "muted", "outside", "tracks", "samples", "channel_weights",
"source"}, ...]` und `"next_layer_id"` (die Werte von `core.animation.AnimationLayer` / `SampledTrack`; ein abgetasteter
Wert steht als ganze Zahl, wenn er ganz ist). Beide Schlüssel stehen nur zusammen und nur, wenn je eine Ebenen-ID vergeben
wurde (`next_layer_id` > 1, auch wenn alle Ebenen wieder gelöscht sind: eine ID wird nie wieder vergeben); sonst 4-23
wie bisher, eine Animation ohne Ebenen bleibt Zeichen für Zeichen gleich. Damit lehnt ein älterer Build die Datei ab,
statt die Aufnahme und die Hand-Ebenen beim Speichern still zu verlieren. Gelesen werden 2-24. Ungültig (die Datei wird
abgelehnt): ein `"layers"` / `"next_layer_id"` in einer Datei unter 24, nur einer der beiden Schlüssel, ein
`"next_layer_id"` unter 2 und jede ungültige Ebene (Keys und Werte zugleich, eine doppelte oder nicht vergebene ID, ein
Kanal doppelt in einer Ebene, ein Gewicht außerhalb von [0, 1], ein `"source"` über 4 KiB).

Version 25 (Kombinations-Korrekturen, AD-053 §5.5 / §13 Slice 4, Manu 2026-12-26 „P1-P12 wie empfohlen“ - P-8 gibt Kern
und Format frei - und 2026-12-30 „Würde jetzt mit Slice 2 starten“, CORE_V1_FREEZE §7.1) ist additiv: ein Driver darf
einem anderen Morph-Target desselben Meshes folgen (`{"kind": "morph", "layer": id, "a", "b"}` statt `"bone"`; `null` =
eine Quelle, die es nicht mehr gibt) und trägt mit einer zweiten Quelle `"second"` (dieselben vier Schlüssel) und
`"combine"` (`"product"` oder `"lowest"`), immer beide zusammen. Nur geschrieben, wenn ein Driver davon etwas nutzt; sonst
4-24 wie bisher, jeder andere Driver Zeichen für Zeichen gleich. Damit lehnt ein älterer Build die Datei ab, statt die
Kombination still zu verlieren. Gelesen werden 2-25. Ungültig (die Datei wird abgelehnt): eine Morph-Quelle, ein
`"second"` oder ein `"combine"` in einer Datei unter 25, nur einer der beiden Schlüssel, eine unbekannte Verknüpfung, eine
Kette (die Quelle folgt selbst etwas, auch sich selbst), ein Gewichts-Layer als Quelle und eine nie vergebene Layer-ID.
Eine Quelle, die gelöscht wurde, lädt (eine tote Quelle, AD-045 §4.3).

Selection und History werden bewusst NICHT mitgespeichert - beides ist
transienter UI-/Session-Zustand, kein persistenter Scene-Inhalt. Das
Edit-Objekt dagegen ist Scene-Zustand und wird gespeichert (AD-021 §2).
"""

from __future__ import annotations

import json

from .animation import Animation
from .ids import BoneId, ObjectId
from .mesh import GAZE_DRIVER_KINDS, MORPH_DRIVER_KIND, LayerKind, Mesh
from .rig import NO_FOLLOW, Rig
from .scene import (EyeSpec, LookMaterial, MirrorPair, RegionLook, ObjectMaterial, ObjectState, ObjectTransform, PaintStack, Scene,
                    SceneObject)

FORMAT_VERSION = 4
#: Written instead of FORMAT_VERSION when any mesh has point layers (AD-025 §4.2).
LAYERS_FORMAT_VERSION = 5
#: Written when any mesh has face-corner UVs or any object a texture (AD-026).
UV_FORMAT_VERSION = 6
#: Written when the scene has a rig or any mesh a weights layer (AD-028 §3.6).
RIG_FORMAT_VERSION = 7
#: Written when any object is a group, hidden or in a group, or any bone is hidden (Outliner, 2026-11-07).
GROUP_FORMAT_VERSION = 8
#: Written when any object is an eye (AD-033 §4.2).
EYE_FORMAT_VERSION = 9
#: Written when any eye has a look (`EyeSpec.look`, Eye LookDev phase 3).
EYE_LOOK_FORMAT_VERSION = 10
#: Written when any eye's look has iris values (`EyeLook.iris`, Eye LookDev phase 4).
EYE_IRIS_FORMAT_VERSION = 11
#: Written when any eye has a sclera colour map (`EyeSpec.sclera_texture`, AD-035 M1).
EYE_SCLERA_FORMAT_VERSION = 12
#: Written when any object follows a bone (`SceneObject.bone`, AD-036 §9).
BONE_LINK_FORMAT_VERSION = 13
#: Written when any object has paint (`SceneObject.paint`, AD-037 §3).
PAINT_FORMAT_VERSION = 14
#: Written when any object has a LookDev material (`SceneObject.look`, AD-038 §18).
LOOK_FORMAT_VERSION = 15
#: Written when any LookDev material has maps (`LookMaterial.maps`, AD-039 §10 S7).
LOOK_MAPS_FORMAT_VERSION = 16
#: Written when any object has region materials (`SceneObject.look_regions`, AD-039 §9 S6).
LOOK_REGIONS_FORMAT_VERSION = 17
#: Written when the rig has lid controls (`Rig.lid_controls`, AD-043 §3.5).
LID_CONTROL_FORMAT_VERSION = 18
#: Written when the rig has jaw controls (`Rig.jaw_controls`, AD-044 §3.5).
JAW_CONTROL_FORMAT_VERSION = 19
#: Written when the scene has animation data (`Scene.animation`, AD-046 §5.2; E1: built before AD-045 slice 2).
ANIMATION_FORMAT_VERSION = 20
#: Written when any paint layer belongs to a material channel other than colour (`PaintLayer.channel`, AD-037 §15).
PAINT_CHANNEL_FORMAT_VERSION = 21
#: Written when a morph target follows a source (`PointLayerInfo.driver`, AD-045 §14).
DRIVER_FORMAT_VERSION = 22
#: Written when a driver has a gaze kind or a lid control follows the gaze (AD-048 §6; name PROVISIONAL).
GAZE_FORMAT_VERSION = 23
#: Written when the animation has layers (`Animation.layers` / `next_layer_id`, AD-053 §5.4; name PROVISIONAL).
ANIMATION_LAYER_FORMAT_VERSION = 24
#: Written when a driver has a second source or follows another morph target (AD-053 §5.5; name PROVISIONAL).
DRIVER_COMBINATION_FORMAT_VERSION = 25
#: Written when an eye's look has its own wrap (`EyeLook.wrap`, AD-039 §29; name PROVISIONAL).
EYE_WRAP_FORMAT_VERSION = 26


def scene_to_dict(scene: Scene) -> dict:
    objects = scene.objects.values()
    layered = any(obj.mesh.has_point_layers() for obj in objects)
    textured = any(obj.mesh.has_face_uvs() or obj.texture is not None for obj in objects)
    rigged = scene.rig is not None or any(_has_weights(obj.mesh) for obj in objects)
    grouped = any(
        obj.state is ObjectState.GROUP or obj.hidden or obj.parent is not None for obj in scene.objects.values()
    ) or (scene.rig is not None and bool(scene.rig.hidden_ids()))
    looks = [obj.eye.look for obj in objects if obj.eye is not None and obj.eye.look is not None]
    if any(look.wrap is not None for look in looks):
        version = EYE_WRAP_FORMAT_VERSION
    elif any(_has_combination_driver(obj.mesh) for obj in objects):
        version = DRIVER_COMBINATION_FORMAT_VERSION
    elif scene.animation is not None and scene.animation.has_layers:
        version = ANIMATION_LAYER_FORMAT_VERSION
    elif any(_has_gaze_driver(obj.mesh) for obj in objects) or _has_lid_follow(scene.rig):
        version = GAZE_FORMAT_VERSION
    elif any(_has_driver(obj.mesh) for obj in objects):
        version = DRIVER_FORMAT_VERSION
    elif any(obj.paint is not None and obj.paint.channels not in ((), ("color",)) for obj in objects):
        version = PAINT_CHANNEL_FORMAT_VERSION
    elif scene.animation is not None:
        version = ANIMATION_FORMAT_VERSION
    elif scene.rig is not None and scene.rig.jaw_controls:
        version = JAW_CONTROL_FORMAT_VERSION
    elif scene.rig is not None and scene.rig.lid_controls:
        version = LID_CONTROL_FORMAT_VERSION
    elif any(obj.look_regions for obj in objects):
        version = LOOK_REGIONS_FORMAT_VERSION
    elif any(obj.look is not None and obj.look.maps is not None for obj in objects):
        version = LOOK_MAPS_FORMAT_VERSION
    elif any(obj.look is not None for obj in objects):
        version = LOOK_FORMAT_VERSION
    elif any(obj.paint is not None for obj in objects):
        version = PAINT_FORMAT_VERSION
    elif any(obj.bone is not None for obj in objects):
        version = BONE_LINK_FORMAT_VERSION
    elif any(obj.eye is not None and obj.eye.sclera_texture is not None for obj in objects):
        version = EYE_SCLERA_FORMAT_VERSION
    elif any(look.iris is not None for look in looks):
        version = EYE_IRIS_FORMAT_VERSION
    elif looks:
        version = EYE_LOOK_FORMAT_VERSION
    elif any(obj.eye is not None for obj in objects):
        version = EYE_FORMAT_VERSION
    elif grouped:
        version = GROUP_FORMAT_VERSION
    elif rigged:
        version = RIG_FORMAT_VERSION
    elif textured:
        version = UV_FORMAT_VERSION
    else:
        version = LAYERS_FORMAT_VERSION if layered else FORMAT_VERSION
    return {
        "version": version,
        "object_id_counter": scene.object_id_counter,
        "edit_object": int(scene.edit_object_id),
        "objects": [_object_to_dict(obj) for obj in scene.objects.values()],
        "mirror_pairs": [_pair_to_dict(pair) for pair in scene.mirror_pairs],
        # Reservierte, aktuell leere Plätze für künftige Subsysteme (§12):
        "morph_targets": scene.morph_targets,
        "rig": None if scene.rig is None else scene.rig.to_dict(),
        "animation": None if scene.animation is None else scene.animation.to_dict(),
    }


def _has_weights(mesh: Mesh) -> bool:
    return any(mesh.point_layer_info(lid).kind is LayerKind.WEIGHTS for lid in mesh.point_layer_ids())


def _drivers(mesh: Mesh) -> list:
    infos = (mesh.point_layer_info(lid) for lid in mesh.point_layer_ids())
    return [info.driver for info in infos if info.driver is not None]


def _has_driver(mesh: Mesh) -> bool:
    return bool(_drivers(mesh))


def _has_gaze_driver(mesh: Mesh) -> bool:
    return any(source.kind in GAZE_DRIVER_KINDS for driver in _drivers(mesh) for source in driver.sources)


def _has_combination_driver(mesh: Mesh) -> bool:
    return any(driver.second is not None or driver.kind == MORPH_DRIVER_KIND for driver in _drivers(mesh))


def _has_lid_follow(rig: Rig | None) -> bool:
    return rig is not None and any(NO_FOLLOW != c.upper_follow or NO_FOLLOW != c.lower_follow
                                    for c in rig.lid_controls)


def _check_drivers_allowed(data: dict, version: int) -> None:
    """AD-045 §14.1.3: a `"driver"` in a layer entry of a file below 22 refuses the file (an older reader
    would otherwise drop the link silently, as it does for the rig controls); AD-048 §19.5 R3: so does a driver with a
    gaze kind in a file below 23, and AD-053 §5.5: one with a morph source or a second source in a file below 25."""
    if version >= DRIVER_COMBINATION_FORMAT_VERSION:
        return
    if version >= 2:
        states = [(raw.get("id"), raw.get("mesh")) for raw in data.get("objects") or () if isinstance(raw, dict)]
    else:
        states = [(None, data.get("mesh"))]
    for oid, state in states:
        # a malformed shape is the mesh parser's to refuse; this gate only looks for the key
        layers = state.get("point_layers") if isinstance(state, dict) else None
        for entry in layers if isinstance(layers, list) else ():
            if not isinstance(entry, dict) or "driver" not in entry:
                continue
            if version < DRIVER_FORMAT_VERSION:
                raise ValueError(f"Objekt {oid!r}: \"driver\" erst ab Version {DRIVER_FORMAT_VERSION}, Datei {version}")
            driver = entry["driver"]
            kind = driver.get("kind") if isinstance(driver, dict) else None
            if isinstance(driver, dict) and (kind == MORPH_DRIVER_KIND or "second" in driver or "combine" in driver):
                raise ValueError(f"Objekt {oid!r}: Kombinations-Driver erst ab Version "
                                 f"{DRIVER_COMBINATION_FORMAT_VERSION}, Datei {version}")
            if version < GAZE_FORMAT_VERSION and isinstance(kind, str) and kind in GAZE_DRIVER_KINDS:
                raise ValueError(f"Objekt {oid!r}: Blick-Quelle {kind!r} erst ab Version {GAZE_FORMAT_VERSION}, "
                                 f"Datei {version}")


def scene_from_dict(data: dict) -> Scene:
    version = data.get("version")
    if version in (2, 3, FORMAT_VERSION, LAYERS_FORMAT_VERSION, UV_FORMAT_VERSION, RIG_FORMAT_VERSION, GROUP_FORMAT_VERSION,
                   EYE_FORMAT_VERSION, EYE_LOOK_FORMAT_VERSION, EYE_IRIS_FORMAT_VERSION, EYE_SCLERA_FORMAT_VERSION,
                   BONE_LINK_FORMAT_VERSION, PAINT_FORMAT_VERSION, LOOK_FORMAT_VERSION, LOOK_MAPS_FORMAT_VERSION,
                   LOOK_REGIONS_FORMAT_VERSION, LID_CONTROL_FORMAT_VERSION, JAW_CONTROL_FORMAT_VERSION,
                   ANIMATION_FORMAT_VERSION, PAINT_CHANNEL_FORMAT_VERSION, DRIVER_FORMAT_VERSION, GAZE_FORMAT_VERSION,
                   ANIMATION_LAYER_FORMAT_VERSION, DRIVER_COMBINATION_FORMAT_VERSION, EYE_WRAP_FORMAT_VERSION):
        _check_drivers_allowed(data, version)
        scene = Scene.from_objects(
            (_object_from_dict(raw, version) for raw in data["objects"]),
            edit_object_id=ObjectId(data["edit_object"]),
            object_id_counter=int(data["object_id_counter"]),
            mirror_pairs=(
                [_pair_from_dict(raw) for raw in data.get("mirror_pairs") or ()]
                if version >= 3
                else ()
            ),
        )
    elif version == 1:
        _check_drivers_allowed(data, version)
        scene = Scene()
        scene.mesh = Mesh.from_state(data["mesh"])
    else:
        raise ValueError(f"Unbekannte/nicht unterstützte Scene-Version: {version!r}")
    scene.morph_targets = data.get("morph_targets")
    raw_rig = data.get("rig")
    if isinstance(raw_rig, dict) and "lid_controls" in raw_rig and version < LID_CONTROL_FORMAT_VERSION:
        raise ValueError(f"rig: \"lid_controls\" erst ab Version {LID_CONTROL_FORMAT_VERSION}, Datei {version}")
    if isinstance(raw_rig, dict) and "jaw_controls" in raw_rig and version < JAW_CONTROL_FORMAT_VERSION:
        raise ValueError(f"rig: \"jaw_controls\" erst ab Version {JAW_CONTROL_FORMAT_VERSION}, Datei {version}")
    if isinstance(raw_rig, dict) and version < GAZE_FORMAT_VERSION:
        listed = raw_rig.get("lid_controls")
        for raw_control in listed if isinstance(listed, list) else ():
            # a malformed control is `LidControl.from_dict`'s to refuse; this gate only looks for the keys
            if isinstance(raw_control, dict) and ("upper_follow" in raw_control or "lower_follow" in raw_control):
                raise ValueError(f"rig: Lid-Folge erst ab Version {GAZE_FORMAT_VERSION}, Datei {version}")
    scene.rig = None if raw_rig is None else Rig.from_dict(raw_rig)
    _check_links(scene)
    raw_animation = data.get("animation")
    if raw_animation is not None and version < ANIMATION_FORMAT_VERSION:
        raise ValueError(f"\"animation\" erst ab Version {ANIMATION_FORMAT_VERSION}, Datei {version}")
    if (isinstance(raw_animation, dict) and ("layers" in raw_animation or "next_layer_id" in raw_animation)
            and version < ANIMATION_LAYER_FORMAT_VERSION):
        raise ValueError(f"animation: Ebenen erst ab Version {ANIMATION_LAYER_FORMAT_VERSION}, Datei {version}")
    # Malformed keys make the file invalid, like a malformed rig: the keys are the document (AD-046 §4.4).
    scene.animation = None if raw_animation is None else Animation.from_dict(raw_animation)
    return scene


def _check_links(scene: Scene) -> None:
    """AD-036 §9.1: a link needs a rig and an id below its counter; an id below it that the rig lacks stays (dead)."""
    rig = scene.rig
    for obj in scene.objects.values():
        if obj.bone is None:
            continue
        if rig is None:
            raise ValueError(f"Objekt {int(obj.id)} folgt Knochen {int(obj.bone)}, die Scene hat kein Rig")
        if int(obj.bone) >= rig.bone_id_counter:
            raise ValueError(
                f"Objekt {int(obj.id)} folgt Knochen {int(obj.bone)}, der nicht unter bone_id_counter"
                f" {rig.bone_id_counter} liegt"
            )


def _object_to_dict(obj: SceneObject) -> dict:
    out = {
        "id": int(obj.id),
        "name": obj.name,
        "state": obj.state.value,
        "transform": {
            "translation": list(obj.transform.translation),
            "rotation": [list(row) for row in obj.transform.rotation],
            "scale": obj.transform.scale,
        },
        "pivot": list(obj.pivot),
        "material": _material_to_dict(obj.material),
        "mesh": obj.mesh.export_state(),
    }
    if obj.texture is not None:
        out["texture"] = obj.texture  # AD-026 (version 6); absent = none, so 4/5 files stay as they were
    if obj.hidden:
        out["hidden"] = True  # version 8
    if obj.parent is not None:
        out["parent"] = int(obj.parent)  # version 8
    if obj.eye is not None:
        out["eye"] = obj.eye.to_dict()  # version 9 (AD-033), "look" 10, "look.iris" 11, "sclera_texture" 12
    if obj.bone is not None:
        out["bone"] = int(obj.bone)  # version 13 (AD-036)
    if obj.paint is not None:
        out["paint"] = obj.paint.to_dict()  # version 14 (AD-037)
    if obj.look is not None:
        out["look"] = obj.look.to_dict()  # version 15 (AD-038 §18), "look.maps" 16 (AD-039 §10)
    if obj.look_regions:
        out["look_regions"] = [entry.to_dict() for entry in obj.look_regions]  # version 17 (AD-039 §9)
    return out


def _look_regions_from(raw: dict, version: int) -> tuple[RegionLook, ...]:
    if "look_regions" not in raw:
        return ()
    value = raw["look_regions"]
    if version < LOOK_REGIONS_FORMAT_VERSION:
        raise ValueError(f"Objekt {raw.get('id')!r}: \"look_regions\" erst ab Version {LOOK_REGIONS_FORMAT_VERSION}, "
                         f"Datei {version}")
    if not isinstance(value, list) or not value:
        raise ValueError(f"Objekt {raw.get('id')!r}: \"look_regions\" ist eine nicht leere Liste, nicht {value!r}")
    return tuple(RegionLook.from_dict(entry) for entry in value)


def _look_from(raw: dict, version: int) -> LookMaterial | None:
    value = raw.get("look")
    if value is None:
        return None
    if version < LOOK_FORMAT_VERSION:
        raise ValueError(f"Objekt {raw.get('id')!r}: \"look\" erst ab Version {LOOK_FORMAT_VERSION}, Datei {version}")
    if isinstance(value, dict) and "maps" in value and version < LOOK_MAPS_FORMAT_VERSION:
        raise ValueError(
            f"Objekt {raw.get('id')!r}: \"look.maps\" erst ab Version {LOOK_MAPS_FORMAT_VERSION}, Datei {version}")
    return LookMaterial.from_dict(value)


def _paint_from(raw: dict, version: int) -> PaintStack | None:
    value = raw.get("paint")
    if value is None:
        return None
    if version < PAINT_FORMAT_VERSION:
        raise ValueError(f"Objekt {raw.get('id')!r}: \"paint\" erst ab Version {PAINT_FORMAT_VERSION}, Datei {version}")
    stack = PaintStack.from_dict(value)
    if version < PAINT_CHANNEL_FORMAT_VERSION and stack.channels not in ((), ("color",)):
        raise ValueError(f"Objekt {raw.get('id')!r}: Mal-Kanäle erst ab Version {PAINT_CHANNEL_FORMAT_VERSION},"
                         f" Datei {version}")
    return stack


def _bone_from(raw: dict, version: int) -> BoneId | None:
    value = raw.get("bone")
    if value is None:
        return None
    if version < BONE_LINK_FORMAT_VERSION:
        raise ValueError(f"Objekt {raw.get('id')!r}: \"bone\" erst ab Version {BONE_LINK_FORMAT_VERSION}, Datei {version}")
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"Objekt {raw.get('id')!r}: \"bone\" ist eine nicht negative ganze Zahl, nicht {value!r}")
    return BoneId(value)


def _eye_from(raw: dict, version: int) -> EyeSpec | None:
    value = raw.get("eye")
    if value is None:
        return None
    look = value.get("look") if isinstance(value, dict) else None
    if isinstance(look, dict) and "wrap" in look and version < EYE_WRAP_FORMAT_VERSION:
        raise ValueError(f"Objekt {raw.get('id')!r}: \"eye.look.wrap\" erst ab Version {EYE_WRAP_FORMAT_VERSION}, "
                         f"Datei {version}")
    return EyeSpec.from_dict(value)


def _object_from_dict(raw: dict, version: int) -> SceneObject:
    transform = raw["transform"]
    return SceneObject(
        ObjectId(raw["id"]),
        Mesh.from_state(raw["mesh"]),
        name=raw["name"],
        transform=ObjectTransform(
            translation=transform["translation"],
            rotation=transform["rotation"],
            scale=transform["scale"],
        ),
        pivot=raw["pivot"],
        state=ObjectState(raw["state"]),
        material=_material_from_dict(raw.get("material")),
        texture=raw.get("texture"),
        hidden=bool(raw.get("hidden", False)),
        parent=None if raw.get("parent") is None else ObjectId(raw["parent"]),
        eye=_eye_from(raw, version),
        bone=_bone_from(raw, version),
        paint=_paint_from(raw, version),
        look=_look_from(raw, version),
        look_regions=_look_regions_from(raw, version),
    )


def _material_to_dict(material: ObjectMaterial | None) -> dict | None:
    if material is None:
        return None
    return {
        "base_color": list(material.base_color),
        "specular": material.specular,
        "glossiness": material.glossiness,
    }


def _material_from_dict(raw: dict | None) -> ObjectMaterial | None:
    if raw is None:
        return None
    return ObjectMaterial(raw["base_color"], specular=raw["specular"], glossiness=raw["glossiness"])


def _pair_to_dict(pair: MirrorPair) -> dict:
    return {"a": int(pair.a), "b": int(pair.b), "normal": list(pair.normal), "offset": pair.offset}


def _pair_from_dict(raw: dict) -> MirrorPair:
    return MirrorPair(ObjectId(raw["a"]), ObjectId(raw["b"]), normal=raw["normal"], offset=raw["offset"])


def scene_to_json(scene: Scene, *, indent: int | None = 2) -> str:
    return json.dumps(scene_to_dict(scene), indent=indent)


def scene_from_json(text: str) -> Scene:
    return scene_from_dict(json.loads(text))
