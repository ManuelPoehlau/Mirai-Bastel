# AD-039 — LookDev P3: key shadow map, eye shadow, dual lobe, thickness, environment cube, region materials, maps

**Status:** **ACCEPTED (2026-11-22, Manu):** „AD-039 freigegeben, Reihenfolge S1–S7 und Q-P3-0, Q-P3-3, Q-P3-5,
Q-P3-8, Q-P3-9 wie vorgeschlagen.“ LD-D8 and the paint channel (Q-P3-1, Q-P3-2) stay open until before S6 / S7;
Q-P3-4, Q-P3-6 and Q-P3-7 belong to S2, S3 and S5 and are judged there. Proposed 2026-11-22 (Architecture Gate). The
number AD-039 follows AD-038; AD-034 was never assigned (no file, no reference, no commit in the history). New class,
file and panel names stay `PROVISIONAL` until built. **S1 built 2026-11-22** (§16): the reference-PC run (E16, the
shadow's drag cost) and Manu's practical test (§16.5) are open. **S2 built 2026-11-22** (§17: the eyes in the key's
shadow, „Augen-Schatten“; eye shadow off = S1 by pin and pixels): its reference-PC row and practical test (§17.4–§17.5)
are open. **S3 built 2026-11-23** (§18: dual-lobe specular on the lights, „Doppel-Glanz“; dual lobe off = S1 / S2 by
pins; the §6 energy claim corrected, §18.2): its reference-PC row and practical test (§18.4–§18.5) are open. **S4 built
2026-11-23** (§19: the key's light through thin parts, „Durchleuchtung“; thickness off = S3 by pins; the scale in world
units, the unit question open, §19.2 S4-1): its reference-PC row and practical test (§19.4–§19.5) are open. **S7 built
2026-11-24, ahead of S5 / S6** (§20; Manu on Q-P3-2: „Map-Pfade“, and „S7 jetzt vorziehen“): roughness, normal and
translucency maps as image paths on the material (`core.LookMaps`, `LookMaterial.maps`, format **v16**; S6 takes v17);
no map = S4 by pins; its reference-PC row and practical test (§20.4–§20.5) are open. **S5 built 2026-11-24** (§21: the
studio's environment cube, „Umgebungs-Cube“: the analytic studio prefiltered on the GPU, read back and uploaded - the
reference PC's FBO-cube defect - on unit 8; cube off = S7 by pins; with the dual lobe two lookups; the eye stays
analytic): its reference-PC rows and practical test (§21.4–§21.5) are open. **S6 built 2026-11-24** (§22; Manu on
LD-D8 (Q-P3-1): „A, Regionen wie vorgeschlagen”): region materials - a LookDev material per face region on the object
(`core.RegionLook`, `SceneObject.look_regions`, ≤ 4, the later entry wins, by region name; format **v17**), drawn by
per-triangle material slots on unit 12, the SubD surface through `face_parent`; regions off = S5 by pins; its
reference-PC row and practical test (§22.4–§22.5) are open. With S6 every P3 slice is built. **S8 „Weiches Licht“
built 2026-11-24** (§23; Manu: „Verfahren B bauen, als neuer P3-Effekt vor LD-3“, after the
[diffuse area-light assessment](../research/LOOKDEV_DIFFUSE_AREA_LIGHT_TERMINATOR_ASSESSMENT_2026-11-24.md)): each
light's size as a finite emitter in the diffuse term (sin σ = size × sin 40°, `PROVISIONAL`), default off; effect off =
every earlier pin; its practical test and the probe row (§23.4–§23.5) are open. **S9 „Weicher Schatten“ built
2026-11-24** (§24; Manu: „du kannst auch zu Gunsten besserer Qualität unter 30 Fps in Kauf nehmen“, after the
[PCSS assessment](../research/LOOKDEV_PCSS_KEY_SHADOW_ASSESSMENT_2026-11-24.md) and two reference-PC runs): the key's
penumbra from the receiver-to-blocker distance (PCSS, the map at full resolution), default off; effect off = every
earlier pin; costs +1.4 to +6 ms at 1024 × 768 on the reference PC (a deliberate budget exception for quality); its
practical test and the production probe row (§24.4–§24.5) are open. **§26 „Weiches Licht“ on the eye built
2026-12-01** (A1; Manu: Q-EYE-2 „The S8 diffuse area-light model should affect both skin and eye diffuse lighting“,
Q-EYE-1 eye wrap independent, Q-EYE-3 cornea / film unchanged): the eye's diffuse terms take the lights' sizes as the
skin's do (the skin's `LD_AREA_SRC`), the iris's key table is the mean over the key's disc; effect off = every eye pin;
the controlled comparison (§26.5) and three remaining differences (§26.6); **practical test passed** (Manu, 2026-12-14 (chat, entered by the agent): „A1 –
visuelle Abnahme: bestanden“, §26.8); Q-A1-2 decided (own eye wrap, start 0.0, not built yet); the reference-PC row
open. **§27 built 2026-12-01** (Manu: „crescent fix in new session“; §26.6 point 3): the iris's key is looked up
where the refracted key enters the cornea, so the eyeball's own shrunk shadow (§25) no longer darkens the crescent under
a side key; a lid or plate still shadows the iris; only the LD_SHADOW + IRIS sources changed (two pins re-pinned);
practical test §27.6: „scheint zu passen“ (Manu, 2026-12-14 (chat, entered by the agent)); its reference-PC row (§27.5) open.
**Why now:** Manu, 2026-11-21: „LookDev P3 vor LD-3 vorziehen“
([proposal §0.1](../design/LOOKDEV_P2_ARCHITECTURE_UX_PROPOSAL_2026-11-19.md), [AD-038](AD-038-LOOKDEV-ROOM-M1.md)
§13.6). P3 needs its own AD before any `src/` change and fixes the order of the P3 items.
**Basis:** the proposal §0.1, §4.4, §6, §8, §9, §12, §13, §15 and its
[technical appendix](../design/LOOKDEV_P2_TECHNICAL_APPENDIX_2026-11-19.md) §B–§E; AD-038 (all of it, incl. LD-1 §17
and LD-2 §18); the LD-0 reference-PC run
([RESULTS_LOOKDEV_REFERENCE_PC_2026-11-19](../../experiments/drag_cost/RESULTS_LOOKDEV_REFERENCE_PC_2026-11-19.md)); the
LD-1 room run ([RESULTS_LOOKDEV_ROOM_REFERENCE_PC_2026-11-20](../../experiments/drag_cost/RESULTS_LOOKDEV_ROOM_REFERENCE_PC_2026-11-20.md)).
**State inspected:** branch `ccr-bc1a150b-hs0xcj` = `a32a9cf` (LD-2) merged with `c7c5104` (Manu's re-order, from
`claude/festive-feynman-xu6zfg`, fast-forward); `src/` tree `09aa719a72`. Every code statement below was checked at that
state (§1).
**Extends:** AD-038 (the room, the LookDev pass, the eye `LOOKDEV` variant, the linear pipeline, LD-2's `SceneObject.look`
v15), AD-033 / AD-035 (the eye pass and its source discipline), AD-REGIONS-01 (face regions), AD-026 §7 / AD-035
(scene-relative image paths), AD-037 (paint as the albedo source). **Core / format:** none in S1–S5; S6 and S7 each add
one optional Core value and a format version by content (§9, §10; CORE_V1_FREEZE §7).

Evidence tags as in AD-038 §1: **[V]** verified in code at the state above (file:line), **[M-C]** measured in the
container (a function check only), **[M-RPC]** measured on the reference PC, **[P]** decided by this AD if accepted,
**[E]** estimate, **[O]** open for Manu.

---

## Kurzfassung (Deutsch)

- **Was dieses AD festlegt:** die Architektur für alle P3-Teile, als sieben Scheiben in einer Reihenfolge, jede mit
  Dateien, Schnittstellen, Shader-Regeln, GL-Zustand, Budget, Tests und einer Messung auf dem Referenz-PC.
- **Für alle Scheiben gleich (§2):**
  - Jeder Effekt hat eine **feste Einstellung**, ein **eigenes Ein/Aus** im Panel (Block „Effekte“) und seine
    **Feature-Prüfung**, nach Feature, nie nach GPU-Name. Fehlt ein Feature, ist der Effekt aus, und eine Statuszeile
    sagt warum.
  - **Effekt aus = der Shader von vorher, Zeichen für Zeichen.** Dafür gibt es einen neuen Pin über die Haut-Shader und
    die bestehenden Augen-Pins.
  - Der Modelling Room verliert nichts. Ohne LookDev wird nichts davon angelegt oder kompiliert. R-1 und die
    Augen-Pins bleiben. Es gibt keine Tasten.
- **Reihenfolge (mein Vorschlag, §3):**
  1. **S1 Schattenkarte** vom Key, für Haut und Zähne. Sie wird nur bei Pose-, Geometrie- oder Key-Änderung neu
     gerechnet. Der Schlüssel dafür sind die Revisionszähler, die der GPU-Picker schon benutzt.
  2. **S2 Lid-Schatten aus der Geometrie fürs Auge:** Das Auge liest dieselbe Karte. Die Lider des Kopfes werfen den
     Schatten des Keys auf den Augapfel.
  3. **S3 Dual-Lobe-Glanz** auf der Haut.
  4. **S4 Durchscheinen mit Dicke aus der Form:** Die Dicke kommt aus derselben Schattenkarte, ohne Malen.
     - Das korrigiert den Vorschlag: Diese Dicke hängt **nicht** an der Mal-Kanal-Entscheidung (§1.2 C3).
  5. **S5 Cube-Umgebung** mit GPU-Vorfilter. Inhalt ist das analytische Studio der Vorlage, also weiter ohne
     HDRI-Dateien (D-L4). **Gebaut 2026-11-24** (§21).
  6. **S6 Region-Materialien**, nach LD-D8. **Gebaut 2026-11-24** (dein „A, Regionen wie vorgeschlagen“, §22).
  7. **S7 Maps** für Rauheit, Normalen und Durchscheinen, nach der Mal-Kanal-Entscheidung. **Gebaut 2026-11-24, vor S5
     und S6 vorgezogen** (dein „Map-Pfade“ und „S7 jetzt vorziehen“, §20).
  8. **S8 „Weiches Licht“** (Nachtrag nach der Bewertung zum diffusen Flächenlicht): die „Weichheit“ jedes Lichts macht
     auch den diffusen Übergang ins Dunkle weich. **Gebaut 2026-11-24** (dein „Verfahren B bauen, … vor LD-3“, §23);
     Standard aus bis zu deinem Praxistest.
  - Gegenüber deinem Vorschlag kommen S2 und S4 dazu und stehen früh, weil sie nur S1 brauchen. Der Cube rückt hinter
    sie, weil er mit dem Studio als Inhalt sichtbar wenig ändert (§8).
- **Core und Format:** keine Änderung in S1 bis S5.
  - S6 bringt `SceneObject.look_regions` (gebaut als Format v17).
  - S7 bringt `LookMaterial.maps` (die nächste Version; gebaut als v16, S6 wird damit v17).
  - Beide werden nur geschrieben, wenn sie belegt sind.
- **Sonde P3-0 jetzt fertig:** `probe_lookdev.py --p3` misst:
  - den Tiefen-Durchgang allein (512² bis 2048², mit und ohne Augen als Werfer);
  - die Schatten-Abfrage nach Größe und PCF-Taps;
  - die Dicke, den Dual-Lobe und den Cube gegen das analytische Studio;
  - alles zusammen.
  - Im Container läuft sie als Funktionstest (alle FBOs vollständig, keine GL-Fehler, die Ecken-Korrektur des Cubes
    wirkt). Deine Zahlen legen die festen Einstellungen fest (§11).
- **Deine offenen Fragen mit meinem Vorschlag (§13):**
  - **LD-D8:** Regionen des Kopfes, Material je Region am Objekt.
  - **Mal-Kanal:** zuerst importierte Maps als Pfad am Material; gemalte Kanäle später als eigene Paint-Phase.
  - **Schattenkarte:** 1024², 9 Abfragen (3×3 bilinear verglichen), Weichheit aus „Weichheit“ des Keys.
  - **Cube-Inhalt:** das Studio der Vorlage. HDRI nur auf dein Wort.
  - Dazu fünf weitere Fragen.
- **Dein Praxistest von M1 und LD-2 steht noch aus.** Er blockiert dieses AD nicht. Er kann aber die Reihenfolge der
  Scheiben verschieben (§12).

---

## 0. Scope, guardrails, not in scope

### 0.1 In scope [P]

The P3 items of proposal §13 (P3) and §0.1, as slices S1–S7 (§3): the key shadow map; the eye in that shadow (the
"lid shadow from geometry"); dual-lobe specular; backscatter with thickness; the environment cube with a GPU prefilter;
region materials; roughness, normal and translucency maps.

### 0.2 Guardrails (proposal §0.1, AD-038 §9 / §13.6; binding for every slice) [P]

| # | Guardrail | How it is held |
|---|---|---|
| G1 | **P3 ships without LD-3.** Each effect has **one fixed setting**, measured on the reference PC against LD-D10 (≥ 30 fps, framed Gollum head, 1024×768, still or slow poses) | §2.5 budget table; §11 one measurement per slice |
| G2 | Each effect has **its own on/off** in the panel: the manual lever until LD-3 | §2.1 `LookdevEffects`, the panel block „Effekte“ |
| G3 | Each effect brings **the feature check it needs**, by feature, never by GPU name; a missing feature turns the effect off with a status line; LD-3 later takes these checks over, it does not rebuild them | §2.2 `lookdev_features` |
| G4 | **The Modelling Room loses nothing** (LD-D10, E1, E16) | with `shading == "worklight"` no P3 resource, program or state exists (§2.4); E16 re-run per slice (§11) |
| G5 | **The eye pins stay**; the Worklight eye sources are character-identical | §2.3; `PINNED_WORKLIGHT_SOURCES_SHA256` is a hard gate in every slice |
| G6 | **R-1** stays; P3 adds nothing that a room transition writes | the effect switches are view state of the room (§2.1); `tests/test_room_rule.py` unchanged and green |
| G7 | **No keys** (D-L9) | panel controls only |
| G8 | LD-0 (c) and (d) are met on the reference PC: render-to-RGBA16F cube faces, a depth texture with compare mode, PCF (AD-038 §16.1) | the risk left is cost and look, not capability |

### 0.3 Not in scope

- **Painting in a pose or on a morph** — its own AD outside LookDev (P-8 / P-9, proposal §6.2). Nothing here
  depends on it, and nothing here blocks it.
- **LD-3** (the quality manager, Auto / Hoch / Mittel / Entwurf, timing hysteresis). It follows P3 and adapts M1's and
  P3's knobs together (proposal §12.3).
- **P4 / P5:** skin diffusion tiers, MSAA or an HDR target, the render bridge, a render export.
- HDRI files as environment content (D-L4; Q-P3-4).
- Shadows from fill or rim; screen-space effects (SSAO, SSS blur: proposal §9.2 "never in P2–P3").

---

## 1. Code check (what the proposal and AD-038 said, what the code says)

### 1.1 Verified [V] — the facts P3 builds on

| # | Statement | Where |
|---|---|---|
| V1 | The LookDev frame: background first, the edit mesh's drawn surface and every entry with a `LookDraw` through `LookdevPass.draw`, eyes through `EyePass.draw(…, lighting=frame)`; a False return falls back to the Worklight draw | `viewport/viewport.py:1234–1257` |
| V2 | `render()` with a capture request draws the meshes **twice** in one frame (capture, then the normal frame) | `viewport.py:1130–1157` |
| V3 | The frame dict is cached by (studio state, camera basis with "Licht folgt Kamera") | `viewport.py:489–503` |
| V4 | Skin programs are cached by `(ALBEDO_MAP, ENV_SPEC)`; an entry with `alpha < 1` (a Ghost) is not drawn by the pass | `viewport/lookdev_pass.py:79–92`, `:104` |
| V5 | Skin units: UVs 3, albedo 4; the comment reserves 6 for "the P3 shadow map"; unit 0 stays pyglet's | `viewport/lookdev_shaders.py:38–40` |
| V6 | `LD_COMMON_SRC` is included by **both** passes; it holds `ld_diffuse`, `ld_specular` (key / fill / rim in one loop), `ld_studio`, `sh9`, `lookdev_output` | `lookdev_shaders.py:77–157`; appended to the eye's library only with `lookdev` (`viewport/eye_shaders.py:1097–1100`) |
| V7 | The skin body: GGX from the three lights, the studio as environment specular under `ENV_SPEC`, a view-rim backscatter proxy from the key (`(1 − n·v)³ · max(−n·l, 0)`) | `lookdev_shaders.py:209–214` |
| V8 | The skin program's VS is the textured Worklight VS (`u_model` applied, normal by `mat3(u_model)`: uniform scale) | `viewport/gl_render_store.py:358–376`, `lookdev_shaders.py:220–228` |
| V9 | The eye `_without` resolves `#ifdef` blocks of the **body** only; the libraries are concatenated by Python | `eye_shaders.py:1092–1103` |
| V10 | Eye pins: `PINNED_SOURCES_SHA256` (`tests/test_gl_eye_pass.py:1099`), `PINNED_WORKLIGHT_SOURCES_SHA256` over 1,030 sources (`:1137`, test `:1161–1163`), `PINNED_LOOKDEV_SOURCES_SHA256` over 1,024 LOOKDEV sources (`:1491–1495`) | as named |
| V11 | Eye units 1 iris, 2 noise, 3 key table, 4 sclera map; the eye pass already uses **sampler objects** (`glGenSamplers`) | `viewport/eye_pass.py:36–43`, `:296` |
| V12 | An FBO pass inside `on_draw` that saves and restores draw / read framebuffer, viewport, program, VAO and the caps it touches: the phase 4 key table | `eye_pass.py:305–374` |
| V13 | The eye's parametric lid shadow (`u_lid_shadow`, `lid_shadow_weight` in the eye's rest frame) exists only under `LOOK`, in the iris and the sclera branch | `eye_shaders.py:366–369`, `:839–840`, `:913–914` |
| V14 | `RenderMesh.layout_revision` / `content_revision`: +1 on a rebuild, a topology patch, a geometry sync (incl. the posed / morphed / SubD surfaces' table moves) and a Hide / Isolate change; **not** on a region tint or a material change | `viewport/render_mesh.py:356–359`, `:410`, `:542`, `:1178`, `:1266`, `:1273`; tints `:544–561` |
| V15 | The GPU picker caches its FBO render by `(id(rm), content_revision, layout_revision, camera, model, size, occlusion)` and restores the viewport after its FBO pass | `viewport/gpu_picker.py:175`, `:198–250` |
| V16 | The bounds are `RenderMesh.derived.bounds_min` / `bounds_max` (`DerivedView`, lazy over `PackedGeometry.bounds`; corrected at S1, 2026-11-22: there is no `RenderMesh.bounds_min`) and `model_matrix` | `render_mesh.py:253–263` (`DerivedView`), `:398–402` (`derived`), `packed_geometry.py:301`; `render_mesh.py:322`, `:841` |
| V17 | Region tints reach the drawn surface by face: `Viewport.set_face_tints` (the **edit mesh only**), the SubD surface through `face_parent` (`surface_face_tints`) | `viewport.py:898–903`, `:845–869`; `mirai/subdivision/preview.py:235–246` |
| V18 | `LookMaterial` is frozen data; `from_dict` takes **exactly** the field names. `EyeLook.iris` is the precedent for an optional sub-object (absent = neutral, older files unchanged) | `core/scene.py:506–555`; `:276–290` |
| V19 | Format by content: v15 only when an object has a look; a `"look"` below v15 refuses the file | `core/serialization.py:159–161`, `:273–279` |
| V20 | `view.lookdev` is read key by key (`raw[name]`); a missing key raises `KeyError`, and that skips the whole section | `mirai/view_state.py:290–343`, `:154–157` |
| V21 | Studio presets carry their content (dome + ≤ 4 softboxes) as `Studio`, hashable, the SH9 cache key; the key light sits on the Portrait softbox (45°, 30°) | `mirai/lookdev_presets.py:23–58`, `viewport/lookdev_optics.py:73–98`, `:163–173` |
| V22 | `Gollum_Head_05`: the painted head's regions are ZBrush polygroups `Group 2` (68 faces), `Group 4` (96), `Group 8` (96); no region is named for the mouth; the teeth and the older head are hidden | `scenes/Gollum_Head_05.mirai.json` (read 2026-11-22) |
| V23 | Detach carries morph targets, weights, UVs and groups into the new object | AD-031 §1 (line 42 there) |

### 1.2 Corrections to the proposal (the AD follows the code)

| # | The proposal | The code / the evidence | Consequence here |
|---|---|---|---|
| C1 | §8.3: render-to-RGBA16F cube faces and `textureGrad` "untested on the 9800 GTX" | LD-0 (c) met: 42 attachments complete, chain 12.1 ms (64 samples), level 0 within 6e-4, `textureLod` exact (AD-038 §16.1) [M-RPC] | S5 uses `textureLod` only; `textureGrad` is not needed |
| C2 | §9.2: a shadow map "needs depth textures, untested" | LD-0 (d) met: depth FBO complete, PCF darkens the expected pixels [M-RPC] | S1's risk is cost and look |
| C3 | §9.2 / §0.1: "translucency / thickness map for backscatter — authoring needed"; backscatter with thickness waits for the paint channel decision | The key's depth map already holds, per texel, the depth where the key light enters the mesh. The fragment's light-space depth minus that is the distance the light travels inside: the established "translucent shadow map" thickness. A second sampler object without compare mode reads the raw depth of the same texture (GL 3.3 core; sampler objects are used already, V11). P3-0 container: it compiles and draws [M-C] | **S4 needs only S1**, no authoring and no paint decision. The thickness **map** stays in S7 and refines it |
| C4 | §4.4: region materials need per-face GPU data "which this proposal does not expose (§9.3)" | There is no §9.3; the reference is §10.3. The region tint path already brings per-face values to the drawn surface, SubD included (V17), but **only for the edit mesh** | S6 reuses the tint path's hand-over and SubD provenance, adds the same for entries, and exposes **one** per-triangle buffer, not the face rows (§8) |
| C5 | §4.4: Gollum has "teeth (4 objects)" as per-object material targets | The four tooth objects are hidden in the file (AD-038 C10); the head's regions are unnamed polygroups (V22) | S6's practical test needs a named mouth region; the teeth are shown for S1's test |
| C6 | §0.1 / AD-038 §16.1: "the unoptimised shadow stand-in adds 9–11.5 ms" | That stand-in rendered the 2048² depth pass **every frame** with the **eyes as casters** (14,976 eye triangles beside 5,469 / 22,153 skin triangles; `probe_lookdev.py` LD-0 `DepthTarget.render`) and 16 fetches. Its split between pass and lookup was never measured | P3-0 (§10.1) measures the pass alone and the lookup alone, skin-only casters. S1's eyes receive and do not cast (§4) |
| C7 | §8.3: a cube "can never be prefiltered on a preset switch" (CPU 40 s) | The GPU prefilter takes 12 ms for 128² (64 samples) [M-RPC]; the lab's CPU corner equalization has a GPU form: a corner texel takes the cube corner's direction, so the three texels meeting there are equal by construction. P3-0 container: corner spread 0.000 at every level with it, up to 1.4 without [M-C] | S5 prefilters on the preset switch, in the frame, with no disk cache (option 1 of §8.3) |
| C8 | §0.1: "the part of LD-3's capability detection that P3 uses (cube FBO completeness, a depth texture with compare mode)" | S4 also needs sampler objects (core 3.3); S7 needs a free unit count (32 fragment units on the reference PC, appendix B1) | §2.2 lists every P3 feature check |
| C9 | (S1 code check, 2026-11-22) §2.4: unit 5 is "the Worklight's face corners", 6 / 7 free for the shadow map and its raw depth | The Worklight draw also binds the VertexList's position / normal buffers as buffer textures on **6 and 7** (O2, `gl_render_store.py` `_POSITIONS_UNIT` / `_NORMALS_UNIT`) and unbinds all of its face-data units after its draw (`_unbind_face_data`, `:872–880`) | No clash at a skin draw: the shadow map binds 6 only around the skin draw and unbinds it; T1-5 checks units 0–7 (2D, buffer, sampler) after a frame with Worklight-free entries and an eye |
| C10 | (S1 code check) §2.1: `set_lookdev_effect` "refused like the studio setters while an interaction owns the input" | The studio setters (`set_lookdev_studio`, `set_lookdev_light`, `set_lookdev_studio_preset`) refuse nothing while an interaction runs; the panel only gets the mouse over itself (`input_gate`) | `set_lookdev_effect` follows the code: like the studio setters, no refusal |

---

## 2. The shared frame for every slice

### 2.1 Effect switches: `LookdevEffects` [P]

- `viewport/lookdev_optics.py` gains `LookdevEffects`: a frozen dataclass of booleans (`shadow`, `eye_shadow`, `dual_lobe`,
  `thickness`, `cube`, `regions`, `maps`). Each field joins with its slice, default **on** once its slice is built.
  `LookdevState.effects` holds it, so the frame dict's cache key (V3) covers it.
- **Dependencies** are resolved in one function, `effective(effects, features)`, with the result shown in the panel:
  - `eye_shadow` and `thickness` need `shadow`;
  - an effect whose feature is missing is off (§2.2).
- **Application:** `set_lookdev_effect(name, on)`. It is view state like the studio: no Undo, refused like the studio
  setters while an interaction owns the input. A switch that needs a program not compiled yet takes the I-10 path
  (AD-038 §17.2): one frame with the status line "LookDev: Shader werden vorbereitet …", then the compile.
- **Panel:** a block „Effekte“ below the studio, one checkbox per built effect. A greyed checkbox carries the reason as
  a tooltip ("braucht Schatten", "Tiefentextur fehlt"). The block replaces nothing that exists.
- **Persistence:** `view.lookdev.effects` (a dict of name → bool).
  - It is read with `raw.get("effects")`: a file from LD-2 has no such key and must keep its studio. Today a missing key
    skips the whole section (V20).
  - An unknown effect name is ignored, and a bad value skips only the `effects` key.
  - An older build drops the key on save (the proposal §5.1 limitation, pinned by the existing test pattern).

### 2.2 Feature checks: `viewport/lookdev_features.py` [P]

- `features(context) -> FeatureReport`, computed once per GL context, the first time an effect needs it (never with
  `shading == "worklight"`). It checks by function, never by `GL_RENDERER`:

| Feature | Check | Needed by |
|---|---|---|
| `depth_texture` | a DEPTH_COMPONENT24 texture with `GL_COMPARE_REF_TO_TEXTURE` attached to an FBO: `glCheckFramebufferStatus == COMPLETE`, `glGetError` 0 | S1, S2, S4 |
| `sampler_objects` | `glGenSamplers` succeeds and `glGetError` stays 0 | S4 |
| `cube_rgba16f` | an RGBA16F cube, every face of every level as an FBO attachment, complete | S5 |
| `texture_units` | `GL_MAX_TEXTURE_IMAGE_UNITS` ≥ the highest unit the variant binds + 1 (§2.4) | S6, S7 |

- A failed check turns that effect off and shows the status line once, for example "LookDev: Schatten aus –
  Tiefentextur nicht verfügbar". It does not retry in the session. The report is a plain value, so LD-3 can read it.
- A test forces each failure through a stub and asserts: effect off, status line, the frame drawn as without the effect.

### 2.3 Shader source discipline [P]

1. **One define per effect** (`SHADOW`, `LD_SHADOW` in the eye, `DUAL_LOBE`, `THICKNESS`, `CUBE_ENV`, `REGIONS`,
   `ROUGHNESS_MAP`, `NORMAL_MAP`, `TRANSLUCENCY_MAP`). **With the effect off, the source is the one before,
   character for character.**
   - Library text that only an effect needs is a separate Python string, appended only when the effect is on
     (`LD_SHADOW_SRC`, `LD_SKIN_SRC`, …). It is never an `#ifdef` inside a library string.
   - Body text is an `#ifdef` block, resolved by `_without` (V9) in **both** bodies: `skin_sources` applies it to
     `SKIN_BODY` as `shell_sources` does to the eye body, so an effect that is off leaves no text behind. The skin's
     new pin (point 3) is taken over `skin_sources` output and holds this.
   - `#if X == n` on a possibly undefined name is never used: GLSL makes an undefined name in `#if` an error. Use one
     define per case (the P3-0 stand-in does so: `DUAL_LOBE_ENV`).
2. **`LD_COMMON_SRC` does not change in P3.** It is in every eye LOOKDEV source (V6), so changing it would move
   `PINNED_LOOKDEV_SOURCES_SHA256`. A skin-only variant of a common function, such as the dual-lobe `ld_specular`, is
   a new function in `LD_SKIN_SRC`. An eye term scaled by the shadow is written in the eye's `LD_SHADOW` body block,
   from the same functions (§5).
3. **Pins:**
   - `PINNED_WORKLIGHT_SOURCES_SHA256`: **unchanged in every slice. This is a hard gate.**
   - `PINNED_LOOKDEV_SOURCES_SHA256` (E4): unchanged. The new eye keyword `ld_shadow` defaults to off, and the pin's
     source space stays the 1,024 sources it was taken over.
   - **New in S1's first commit, before `lookdev_shaders.py` changes:** `PINNED_SKIN_SOURCES_SHA256` over the 4 M1 skin
     variants (`skin_sources` for `ALBEDO_MAP × ENV_SPEC`, attribute locations 0 / 1). This is the C6 / I-0 pattern of
     AD-038: the pin is taken from the old code.
   - **New per eye slice:** a pin over the eye's `LOOKDEV + LD_SHADOW` sources (S2).
4. **Program keys:**
   - The skin cache key becomes the tuple of its defines in a fixed order. A P3 frame draws one or two skin variants,
     because all objects share the effects. With S6 / S7 the key depends on the object (whether it has regions or
     maps).
   - The eye key grows from 9 to 10 values. `ld_shadow` is inserted **before** `sclera`, which stays last, because the
     unchangeable eye tests read `key[-1]` (AD-038 I-1). **As built (S2-1, §17.2):** only an LD_SHADOW program's key
     has the 10th value; every other program keeps the 9-value key (an unchangeable test asserts `len(k) == 9`).
5. **Compile:** `Viewport.prepare_lookdev` (`viewport.py:522` at S2; the AD had `:475`) compiles the variants the effects and the drawn objects
   need, behind the status line, as in M1 (AD-038 §9).
6. **NumPy twins:** every new GLSL function gets a twin in `lookdev_optics.py`, with GPU parity in
   `tests/test_gl_lookdev_parity.py` (the E5 pattern): the PCF weight, the thickness transmission, the dual lobe, the
   cube LOD mapping, the region slot pick, the derivative tangent frame.

### 2.4 GL state and resources [P]

- **Units:**

| Unit | Skin pass | Eye pass (LOOKDEV) |
|---|---|---|
| 0 | never (pyglet / imgui, I-5) | never |
| 1–2 | — | iris, noise (V11) |
| 3 | triangle UVs (V5) | key table |
| 4 | albedo (V5) | sclera map |
| 5 | — (the Worklight's face corners; kept free, see below) | — |
| 6 | key shadow map, compare sampler (S1) | key shadow map (S2) |
| 7 | key shadow map, raw depth through a sampler object (S4) | — |
| 8 | environment cube (S5) | — |
| 9–11 | roughness, normal, translucency maps (S7) | — |
| 12 | triangle material slots (S6) | — |

  Every pass unbinds what it bound, including sampler objects (`glBindSampler(unit, 0)`), and leaves unit 0 active.
  **No unit carries two texture targets at a draw.** P3-0 run 2 [M-RPC]: the stand-in's cube on unit 5, where the
  stand-in UV binding (`_flush_face_data`) had bound the face corners as a buffer texture, failed every draw with
  `GL_OUT_OF_MEMORY` while 270 MiB were free. Run 3 (cube on 8) failed the same way, so the
  clash was **not** the cause. The cause of the cube rows' failure is open (run 4, `--p3-cube-check`, §11.1). The rule
  stays: the production `bind_triangle_uvs` binds unit 3 only, and the cube stays on 8.

- **Off-screen passes:** the shadow depth pass and the cube prefilter render through their own FBO **inside**
  `_render_lookdev`. They save and restore what `EyePass.iris_table` saves (V12): draw / read framebuffer, viewport,
  program, VAO, and depth / blend / cull / scissor / polygon offset. No FBO stays bound across `on_draw` steps (I-4).
  The frame itself stays the RGBA8 default framebuffer: no float target, no MSAA (P4).
- **Capture (V2):** the shadow map and the cube are cached, so the capture's second mesh draw costs no second depth
  pass or prefilter.
- **`GL_TEXTURE_CUBE_MAP_SEAMLESS`** is global state. It is enabled around the skin draw that samples the cube and
  restored to what it was. Today nothing in `src/` enables it [V: no occurrence in `src/`].
- **Ownership:** the shadow map and the cube belong to `LookdevPass`. They are created on the first LookDev frame with
  the effect on and deleted in `release()`. Nothing is allocated, compiled or computed for `shading == "worklight"`
  (G4).
- **Read only:** the depth pass draws the stores' VertexLists with its own program and writes no store buffer (I-10).
  Hidden faces are degenerate triangles, so they neither cast nor receive (I-8).

### 2.5 Performance budget [P] (LD-D10; the numbers are targets, the reference PC decides)

Baseline [M-RPC]: the LD-1 room frame `Viewport.render()`, framed 1024×768, is 2.42 / 3.28 ms GPU (cage / SubD 1),
wall 11.6 / 12.6 ms (AD-038 §17.4).

| Slice | Per-frame GPU target, framed 1024×768 | Event cost (not per frame) |
|---|---|---|
| S1 shadow lookup | ≤ +2 ms (P3-0 run 2: +1.1 / +1.8 ms) | depth pass ≤ 3 ms at SubD 1 (a pose, morph or key change) |
| S2 eye shadow | ≤ +0.5 ms | — |
| S3 dual lobe | ≤ +0.5 ms | — |
| S4 thickness | ≤ +0.5 ms | — |
| S5 cube | ≤ +0.3 ms (P3-0 run 5: −0.4 / −0.6 ms, cheaper than the analytic studio) | prefilter 12 ms + CPU copy 17–24 ms on a preset switch [M-RPC] |
| S6 regions | ≤ +0.3 ms | slot upload on a region or topology change |
| S7 maps | ≤ +0.4 ms per map | — |

- **All P3 effects on:** ≤ 9.5 ms GPU for the framed head at 1024×768 (≤ 29 % of 33.3 ms). The wall frame must stay
  ≤ 33.3 ms in a still pose.
- **During a slow pose or morph drag,** S1 re-renders the map every frame. The frame then holds ≥ 30 fps when the
  depth pass meets its target [E]. LD-D10 judges deformation qualitatively.
- **Levers, in this order,** if a slice misses its target on the reference PC. They are render-only and are LD-3's
  knobs later: a smaller shadow map → fewer PCF fetches → the effect's on/off. The order is applied, not decided anew
  per slice.

### 2.6 What is document data, what is view state [P]

| Kind | P3 items | Where |
|---|---|---|
| View state (no Undo, `view.lookdev`) | effect switches | `view.lookdev.effects` (§2.1) |
| Fixed engineering values (code constants, `PROVISIONAL`) | shadow size / PCF / bias, dual-lobe values, thickness scale, cube size / samples | `lookdev_shaders.py` / `lookdev_optics.py`; LD-3's knobs later |
| Document data (Core, Undo, format by content) | region materials (S6), map paths (S7) | §9, §10 |

---

## 3. The order of the slices [P] (proposal §0.1 asked for it; Manu's proposal: shadow, dual lobe, cube, regions, maps)

| # | Slice | Depends on | Why this place |
|---|---|---|---|
| **S1** | Key shadow map on skin and teeth | the AD; P3-0 on the reference PC (size / PCF) | the named M1 weakness (proposal §9.2, §15 "flat look"), the base of S2 and S4 |
| **S2** | The eye in the key shadow ("lid shadow from geometry") | S1 | the face reads by the eyes under the brow and lids; same map, one eye define |
| **S3** | Dual-lobe specular | — | cheap, no authoring (proposal §0.1 item 2) |
| **S4** | Backscatter with thickness from the key's depth | S1 | no authoring (C3); Gollum's ears and nostrils against a back key |
| **S5** | Environment cube, GPU prefilter, studio content | — | proven (C1, C7); with D-L4 content it mostly corrects rough reflections and prepares arbitrary environments, so its visible gain is smaller now (§7) |
| **S6** | Region materials | **LD-D8** (Q-P3-1) | needs a Core field and Manu's choice |
| **S7** | Roughness, normal, translucency maps | **the paint channel decision** (Q-P3-2) | needs authoring and a Core field |

- **Re-ordered 2026-11-24 (Manu: „S7 jetzt vorziehen“, with Q-P3-2 „Map-Pfade“):** S7 is built before S5 and S6. It
  depends on neither; only the format number moves (S7 = v16, S6 = v17). S5 and S6 keep their order after it.
- **Deviation from Manu's proposed order:** S2 and S4 are added, and both come right after S1 because they reuse its
  map. The cube moves behind them.
- S3 and S5 have no dependency. They can swap with any neighbour if the practical test (§12 point 3) says so.

---

## 4. S1 — the key shadow map

**What [P]:** one 2D depth map from the key light, orthographic, over the bounding sphere of the casters. A PCF lookup
in the skin pass scales the key's diffuse and specular. The fill and rim stay unshadowed. Skin objects and teeth cast
and receive. The eyes neither cast nor receive in S1; they receive in S2.

**Fixed setting (candidate, decided by P3-0 §11.1) [P]:**
- 1024² DEPTH_COMPONENT24, `GL_LINEAR` and compare mode;
- 3 × 3 = 9 fetches, each a hardware 2 × 2 bilinear compare;
- the fetch spacing is scaled by the key's `size` ("Weichheit"): a soft key draws a softer edge. This is PCF with a
  light-size radius, without a blocker search;
- bias: slope-scaled polygon offset in the depth pass (2, 4 as LD-0), plus a normal offset of about one texel in the
  lookup;
- outside the map counts as lit (`CLAMP_TO_BORDER`, border depth 1.0).
- 1024² over a head about 30 cm across gives texels of about 0.3 mm [E], fine enough for the lid's shadow on the
  eyeball (S2).

**When it is re-rendered (the user's requirement: only on a pose, geometry or key change) [P]:**
- The cache key is built each LookDev frame. It costs O(casters) tuple work and no GL call. It holds:
  - for each caster `(id(rm), rm.layout_revision, rm.content_revision, tuple(model))` (V14, V16; the GPU picker's key,
    V15);
  - the key direction in the world;
  - the frustum.
- **A pose step, a morph weight, a SubD surface re-evaluation, a topology edit, Hide / Isolate, a placement change,**
  a studio rotation, the key's azimuth / elevation, or "Licht folgt Kamera" with a camera move each change the key and
  re-render the map.
- **A camera orbit** with the world-fixed studio (LD-D5), a material change, a region tint, the exposure, or a key
  intensity / colour change do **not** re-render it.
- **Frustum:** the union of the casters' world bounds (V16) grown by 15 %. It is recomputed only when the caster set or
  a `layout_revision` changes, not on every pose step, so the shadow does not swim during a drag. A pose that leaves the
  grown sphere clips at the border (lit), which is a named limitation.

**Files and interfaces [P]:**

| Layer | New | Changed |
|---|---|---|
| Viewport | `viewport/lookdev_shadow.py` (`KeyShadow`: texture + FBO, depth program with its own minimal VS (position at the store's location, `u_model`, `u_ld_shadow_vp`) and an empty FS, `key()`, `update(casters, key_dir)`, `bind(unit)`, `release()`); `viewport/lookdev_features.py` | `lookdev_shaders.py` (`LD_SHADOW_SRC`: `u_ld_shadow`, `u_ld_shadow_vp`, `u_ld_shadow_radius`, `ld_key_visibility(p, n)`; `SKIN_BODY` block `#ifdef SHADOW` scaling the key's terms); `lookdev_pass.py` (program key, unit 6, the uniforms); `viewport.py` `_render_lookdev` (shadow update before the background); `lookdev_optics.py` (`LookdevEffects`, `shadow_frustum` twin) |
| App | — | `controllers/lookdev_room.py` (the effects in the studio state), `application.py` (`set_lookdev_effect`), `mirai/view_state.py` (`effects`, read optionally), `lookdev_presets.py` (effects default) |
| GUI | — | `gui/lookdev_model.py`, `gui/lookdev_panel.py` (block „Effekte“) |
| Not touched | | `src/core/`, `serialization.py`, the Worklight programs, `GLRenderStore.draw()`, `eye_shaders.py`, `main.py`, `config/keymap.json` |

- **The key's terms in the skin body:** `ld_diffuse` / `ld_specular` stay as they are (§2.3 point 2). The `SHADOW`
  block subtracts `(1 − vis) ×` the key's own diffuse and specular term, computed with the same `ld_wrap` /
  `direct_specular` calls.
  - This equals scaling the key inside the loop.
  - A parity test against a NumPy twin pins it.
- **Teeth (C5):** they are hidden in `Gollum_Head_05`. S1's practical test shows them, so the lips' shadow on the teeth
  can be judged.

**Tests [P]:** GL tests in `tests/test_gl_lookdev_shadow.py` (new); headless tests in
`tests/test_lookdev_optics.py` (added).

| # | Test | Criterion |
|---|---|---|
| T1-1 | A box over a plane, key from above: the plane under the box is dark, the rest lit | pixel counts in / outside the expected footprint |
| T1-2 | A lit sphere: no self-shadow on its lit half (acne) | ≤ 0.1 % of the lit pixels darkened |
| T1-3 | Re-render only on change: counter `KeyShadow.renders`; a camera orbit and an exposure change → +0; a morph weight, a pose step, a key azimuth, a rotation → +1 each; a capture frame → +0 | counts |
| T1-4 | Effects off = M1: frame pixels identical to the frame before S1; `PINNED_SKIN_SOURCES_SHA256` holds | identical |
| T1-5 | GL state as found after the frame, incl. framebuffer bindings, viewport, units 0–7, sampler bindings | the `snapshot_gl_state` pattern (E14) |
| T1-6 | Feature failure (stub): `depth_texture` false → effect off, status line, M1 frame | as T1-4 |
| T1-7 | `view.lookdev.effects` round trip; an LD-2 file without `effects` keeps its studio; a bad value skips only `effects` | E18 pattern |
| T1-8 | `shadow_frustum` twin: every caster vertex inside the box; stable under a pose step that stays inside the margin | NumPy |

**Gates:** E1, the eye pins incl. the Worklight pin, E15 (picking), `tests/test_room_rule.py`,
`tests/test_gui_imgui_window.py`, `tests/test_gl_lookdev_pass.py`; E16 on the reference PC.

**Measurement:** P3-0 before (§11.1). After the build, `probe_lookdev_room.py` gains:
- `--effects` (a list or `none`);
- rows `lookdev` (effects off), `lookdev +shadow`, and `lookdev +shadow drag` (a morph weight step on the head every
  frame, so the map re-renders);
- `KeyShadow.renders` per row.

---

## 5. S2 — the eye in the key shadow (the lid shadow from geometry)

**What [P]:** the eye's LOOKDEV variant reads S1's map at the shell's world position (`v_world_pos`, the eye VS
already writes it, `eye_shaders.py` `SHELL_VERTEX_SRC`). The key's visibility scales every key term of the eye:
- the key in `lit()` (B1) and in `iris_lit()`, including the phase 4 key table's term (B2);
- the key's GGX highlight (B6);
- the soft key reflection on the cornea and the film (B5).

The head's lids, brow and nose cast this shadow onto the eyeball. Ambient, fill and rim and the studio reflections
stay unshadowed.

- **Define:** `LD_SHADOW`, body blocks nested inside the existing `#ifdef LOOKDEV` blocks, resolved by `_without`
  (V9). (As built, §17.2 S2-2: three sites without a LOOKDEV block take a standalone `#ifdef LD_SHADOW` block.) The library piece `LD_SHADOW_SRC` (shared with S1, the same text) is appended only when it is on. A global
  `float ld_key_vis` is set once at the start of `main()`.
- **Approximation, named:** the iris is seen through the cornea a few mm behind the shell. The lookup at the shell point
  shifts the shadow's edge on the iris by up to that distance [E]. The probe and the practical test judge whether it
  shows.
- **The parametric lid shadow stays** (V13): `EyeLook.lid_shadow` (the ambient darkening under the lid, in the rest
  frame). With the key shadow on, the key part is no longer faked. Whether the artist then lowers `lid_shadow` is a
  practical-test question (Q-P3-6). This AD changes no eye value.
- **Eyes as casters: no** [P, `PROVISIONAL`]. The eye shell in its own map self-shadows at the corneal bulge and costs
  14,976 triangles in the depth pass (C6). The lids are the head mesh. **Revised 2026-12-01 (§25): the eyes cast,
  drawn shrunk about their centre, so they do not self-shadow.**
- **Files:**
  - `eye_shaders.py`: the `ld_shadow=False` keyword, last among the new ones, and the body blocks;
  - `eye_pass.py`: the key 9 → 10 (before `sclera`), unit 6, the shadow uniforms from the frame dict (as built:
    from `KeyShadow.uniforms()`, §17.2 S2-3);
  - `viewport.py`: the eye draw gets the `KeyShadow`.
  - The Worklight path is not touched.
- **Tests** (`tests/test_gl_eye_pass.py`, which **only adds** tests; existing tests and pins untouched):

| # | Test | Criterion |
|---|---|---|
| T2-1 | A blocker plane between key and eye darkens the sclera's key light; without the blocker the eye equals the S1 frame | pixel delta |
| T2-2 | `PINNED_WORKLIGHT_SOURCES_SHA256` and `PINNED_LOOKDEV_SOURCES_SHA256` unchanged; a new pin over the `LOOKDEV + LD_SHADOW` sources | digests |
| T2-3 | Eye shadow off (or `shadow` off) = the eye of the S1 frame, pixel for pixel; E7 (grey card) unchanged with effects off | identical; ≤ 2/255 |
| T2-4 | The draw leaves the GL state clean (the existing "draws and leaves the GL state clean" pattern, LOOKDEV + LD_SHADOW) | state |

- **Measurement:** room probe row `lookdev +shadow +eyes`; target ≤ +0.5 ms (§2.5).

---

## 6. S3 — dual-lobe specular (skin)

**What [P]:** the skin's GGX highlight from the three lights becomes two lobes, at roughness × 0.75 and × 1.3, mixed
0.85 / 0.15. These values are `PROVISIONAL` and follow the common real-time skin default [E]. Each light's size still
widens each lobe (`ld_lobe`). The environment specular follows the P3-0 decision:
- **one** studio evaluation at the base roughness, if `dual env` costs more than its visible gain;
- otherwise **two** evaluations, cheap with S5's cube (`cube dual env`).

- **No Core change.** The values are fixed constants (G1). Per-material dual-lobe values would be `LookMaterial` fields
  later (a version by content), after a practical test asks for them (Q-P3-7).
- **Source (§2.3 point 2):** `LD_SKIN_SRC` gets `ld_specular_dual`, the dual twin of `ld_specular`. `LD_COMMON_SRC`
  and therefore the eye are untouched. The `SKIN_BODY` block `#ifdef DUAL_LOBE` calls it instead.
- **All organic presets** get it while the effect is on, the teeth and the mouth included. A wet preset's low roughness
  keeps a sharp first lobe.
- **Tests:**
  - NumPy twin and GPU parity of `ld_specular_dual`;
  - energy: the mix of the two normalised lobes integrates to the single lobe's albedo within 2 % for r ∈ [0.2, 0.8]
    (headless);
  - effect off = the S1 frame (pixels, skin pin);
  - GL state.
- **Measurement:** room probe row `lookdev +dual`; P3-0 rows `dual direct` / `dual env` decide the environment variant.
- **Built 2026-11-23 (§18).** The energy test above does not hold for these values above r ≈ 0.4: the mix reflects up to
  a third more than the single lobe at r = 0.8, while staying ≤ 1. The test was replaced, and the numbers are recorded
  (§18.2, S3-1).

---

## 7. S4 — backscatter with thickness from the key's depth (correction C3)

**What [P]:** light from the key that passes through thin parts, such as ears and nostril wings against a back or side
key.

- The skin pass reads S1's map a second time, through a sampler object **without** compare mode on unit 7, at the same
  light-space point.
- `thickness = max(z_fragment − z_map, 0) × depth_range` gives the distance in world units (cm) that the key light
  travels inside the mesh before it reaches this fragment.
- **Transmission:** `exp(−thickness / scale) × max(−n·l_key, 0)`, times `backscatter`, `backscatter_color` and the
  albedo (the material's existing values, V7). The scale is 0.6 cm (`PROVISIONAL`, tuned on Gollum's ears).
- With the effect on, this term **replaces** M1's view-rim proxy. With it off, the proxy is today's.
- **Needs S1** (`thickness` implies `shadow`, §2.1). It uses one extra fetch and no extra pass. Feature:
  `sampler_objects` (§2.2).
- **Limits, named:**
  - The thickness is along the key only, from the map's nearest surface. A fold in front of a thin part reads thick.
  - Outside the map (border) it reads as no light passing.
  - S7's thickness map later multiplies this, for regions the geometry cannot express.
- **Files:** `lookdev_shaders.py` (`THICKNESS` block), `lookdev_shadow.py` (`bind_raw`, the sampler object),
  `lookdev_optics.py` (twin).
- **Tests:**
  - A thin slab and a thick block lit from behind: the slab transmits, the block does not; the numbers match the twin.
  - Effect off = the S3 frame.
  - Sampler binding restored (unit 7 has sampler 0 after the pass).
- **Measurement:** room probe row `lookdev +thick`; P3-0 row `thick 1k x9`.
- **Built 2026-11-23 (§19).** The scale is 0.05 world units, not 0.6: `Gollum_Head_05` is not at 1 unit = 1 cm (§19.2,
  S4-1, open for Manu). The probe row is `lookdev +shadow +thick`.

---

## 8. S5 — the environment cube with a GPU prefilter

**What [P]:**
- **Content:** the studio preset's analytic content (dome + softboxes, `Studio`, V21) rendered into a 128² RGBA16F
  cube in the studio frame. D-L4 holds: "reproduzierbar, keine HDRI-Dateien".
- **Prefilter on the GPU:**
  - GGX importance sampling, 64 samples;
  - level L at roughness L / (levels − 1), down to 2² (the lab's chain, appendix B3);
  - the corner fix of C7 (equal corner texels by construction).
- **When:** on a change of the studio's **content** only, which is the cache key SH9 already uses (`Studio` is hashable,
  V21).
  - Rotation and intensity stay uniforms (`u_ld_env_rot`, `u_ld_env_intensity`).
  - About 12 ms on the reference PC, once per preset switch, inside the frame, with no status line [M-RPC LD-0 (c)].
- **Who reads it:**
  - The skin's environment specular reads it (`CUBE_ENV`), with `textureLod` at the effective roughness, instead of
    evaluating `ld_studio` per pixel.
  - SH9 stays the diffuse environment (proposal §8.1).
  - **The eye stays on the analytic studio in P3.** The cornea's near-mirror reflection needs the softbox's sharp
    edge, which level 0 of a 128² cube softens [E], and the eye pins stay where they are.
  - Skin and eye stay coherent because the cube's content **is** the analytic studio. A test holds level 0 against
    `ld_studio` within 1e-3 relative, as LD-0 (c) measured 6e-4.
- **What it gives now, honestly:**
  - the correct split-sum at medium to high roughness (the analytic lobe is a fit, within 16 % RMS up to r 0.8,
    proposal §8.1);
  - a cheaper environment specular per pixel (the lab's T-D ≈ 2 × T-C, appendix B6);
  - the base for arbitrary environments.
  - It does **not** change what the studio looks like. Its large visible step comes with other content (Q-P3-4).
- **Files:** `viewport/lookdev_cube.py` (new: `EnvCube`, the texture, the FBO, the prefilter program, `update(studio)`,
  `bind(unit)`, `release()`); `lookdev_shaders.py` (prefilter sources, `CUBE_ENV` block); `lookdev_pass.py`;
  `lookdev_features.py` (`cube_rgba16f`).
- **GL:** the FBO pass as in §2.4. `GL_TEXTURE_CUBE_MAP_SEAMLESS` is on only around the skin draw.
- **Tests:**
  - level 0 vs `lookdev_optics.ld_studio`;
  - the corner spread = 0 at every level;
  - the rough levels vs a NumPy GGX prefilter of a few texels (≤ 2 %);
  - `textureLod` read-back (the LD-0 (c) pattern);
  - re-prefilter only on a content change (counter: rotation / intensity +0, preset +1);
  - effect off = the S4 frame;
  - GL state, the seamless flag restored.
- **Measurement:** room probe row `lookdev +cube`, the prefilter's wall time on a preset switch; P3-0 row `cube env`
  and the chain time.
- **Built 2026-11-24 (§21).** As §11.1 run 4 / 5 changed it: the prefilter renders into a scratch cube, the chain is
  read back and uploaded into the cube the skin samples (since §28, 2026-12-05: into a 2D target per face and level,
  no cube is a render target any more), and a preset switch waits one frame behind the status line
  „LookDev: Umgebung wird vorbereitet …“. With the dual lobe the reflection takes two lookups (run 5). Level 0 holds
  within one RGBA16F step, not 1e-3 (§21.2 S5-2).

---

## 9. S6 — region materials (after LD-D8)

**Built 2026-11-24** (§22). LD-D8 decided by Manu, 2026-11-24: „A, Regionen wie vorgeschlagen“. The format number is v17
(S7 took v16, §3); the build's deviations are in §22.2.

**Recommended LD-D8 answer [P → O]:** **face regions** (AD-REGIONS-01): a LookDev material per region, on the object.
It is not a separate mouth object.

- **Why regions:**
  - The mouth interior and the wet lip line are part of the head mesh, which is posed, morphed and subdivided.
    Regions are mesh-owned, survive topology edits (inheritance) and go through Undo with the mesh.
  - The SubD surface already carries region values by provenance (V17).
- **Why not a separate object:** Detach carries morphs and weights (V23), so it works today with no code. But the cut
  becomes an open boundary, and **SubD rounds the lip line differently** at a boundary than across it. It is the
  no-code fallback, not the design.

**Design [P]:**

- **Core** (CORE_V1_FREEZE §7: requirement, not solvable with the public API, the smallest extension):
  - `core.RegionLook(region: str, look: LookMaterial)` (frozen);
  - `SceneObject.look_regions: tuple[RegionLook, ...] = ()`. It holds at most 4 entries, and region names are unique
    within it.
  - **Format v16 by content:** `"look_regions"` is written only when non-empty. A v15 scene stays the same text. An
    older build refuses v16, so materials are never silently lost (the v15 rule).
  - A CORE_V1_FREEZE §7.1 entry.
- **Meaning:**
  - The object's `look` (or Neutral) is the base. Each listed region's faces draw that region's material.
  - **Overlap** (AD-REGIONS-01 allows it): the **later** entry wins. The panel shows the list in that order, with "nach
    oben / unten".
  - Keyed by the region's **name**. A rename of a region carries its entry in the same Undo step. A region that no
    longer exists is ignored, and the panel shows "Region fehlt".
- **Undo:** `ObjectLookCommand` grows to cover `look_regions`, one step per change (LD-2's preview / commit, AD-038
  §18.2). The value travels with Duplicate, mirror, Detach and `replace_scene` like `look`.
- **Viewport — the one new GPU interface:**
  - `RenderMesh.set_triangle_material_slots({FaceId: slot})` fills a per-triangle buffer `triangle_material` (R32F
    buffer texture), allocated only on request. This is the AD-038 §4.1 UV-request pattern, so with no regions nothing
    is allocated.
  - `GLRenderStore.bind_triangle_materials(unit)` binds it.
  - Face rows, face corners and the triangle → face map stay private (AD-038 §4.2).
- **Hand-over (C4):**
  - `Viewport.set_face_material_slots(key, slots)` per drawn key, the edit mesh **and** entries;
  - the SubD surface through `face_parent`, generalising `surface_face_tints` to `surface_face_values`
    (`preview.py:235–246`);
  - the posed and morphed surfaces share the FaceIds (AD-038 C11).
- **Shader:** `REGIONS`; `u_region_look[4]` uniform arrays of the `LookDraw` values. The slot comes from a `texelFetch`
  by `gl_PrimitiveID`. Each region may have its own albedo source, colour or the shared map: the same UVs, so one
  sampler.
- **Panel:** in the material block, "Bereich: Ganzes Objekt / <region names>". Regions come from `mesh.face_regions`.
  No new key.
- **Tests:**
  - Core: the contract, v16 by content, round trip, refusal below 16, the same text without regions;
  - app: Undo / Redo, rename carries, a missing region is ignored, Duplicate / mirror / Detach;
  - GL: a two-region plane shows two materials, on the cage and the SubD surface; overlap order;
  - effect off = one material per object;
  - E1 and the Worklight region tint unchanged.
- **Measurement:** room probe row `lookdev +regions` with a named mouth region on the head (the probe names one
  polygroup).

---

## 10. S7 — maps: roughness, normal, translucency (after the paint channel decision)

**Decided 2026-11-24 (Manu, Q-P3-2): „Map-Pfade“** - the recommendation below; built in §20.

**Recommended answer to the paint channel decision (proposal §6.1) [P → O]:** **map paths first.** Each map is an
imported image path on `LookMaterial` (ZBrush or external painting), scene-relative and copied into `<scene>_textures/`
on Save As (the AD-026 §7 / AD-035 rule). **Painted channels** (a paint stack per channel in the Paint Room) come later
as their own AD-037 phase, not in P3.

- **Why:**
  - It is the smallest Core change, and it follows a precedent that exists (the sclera map).
  - It matches the ZBrush workflow (normal map export).
  - A painted roughness channel needs a channel-aware Paint Room (which channel a stroke paints, grey vs colour,
    the composite per channel). That is a separate product question.

**Design [P]:**

- **Core:**
  - `core.LookMaps(roughness: str | None, normal: str | None, translucency: str | None, normal_strength: float = 1.0,
    normal_green_down: bool = False)` (frozen);
  - `LookMaterial.maps: LookMaps | None = None`, an optional sub-object (the `EyeLook.iris` precedent, V18): absent =
    none, older looks unchanged.
  - **The next format version by content** (v17 if S6 shipped first, else v16).
- **Shader:**
  - `ROUGHNESS_MAP` multiplies the material roughness (a linear grey value), before the specular AA.
  - `NORMAL_MAP`: tangent space from the screen derivatives of world position and UV, so there is **no per-vertex
    tangent buffer** and no deformation-time CPU cost (proposal §9.2). OpenGL green-up by default, the flag for
    DirectX maps.
    - Limitation: a 2 × 2 pixel quad across a UV seam gets a wrong frame on the seam's pixels [E].
  - `TRANSLUCENCY_MAP` multiplies S4's transmission. Without S4 it scales M1's proxy.
  - Units 9–11, mipmapped, through the shared texture cache (`GLRenderStore.texture(path)`, AD-038 §4.3).
- **Panel:** under "Mehr" in the material block: "Rauheit-Map / Normal-Map / Durchscheinen-Map: Laden … / Entfernen".
  Each is one Undo step, like the sclera map in the Eye Lab.
- **Tests:**
  - Core contract and format;
  - load / replace / remove with Undo;
  - Save As copies;
  - a flat normal map = no change (pixels);
  - a tilted constant normal map turns the highlight (twin);
  - the seam limitation documented by a test image;
  - GL state.
- **Measurement:** room probe row `lookdev +maps` with three 2048² test maps (generated by the probe, not committed).

---

## 11. Measurements on the reference PC (one per slice)

### 11.1 P3-0 — before S1 (written and container-tested in this session)

`experiments/drag_cost/probe_lookdev.py --p3`. It is an extension of the LD-0 probe: the same stand-in skin program,
plus the P3 defines. The default run without `--p3` is LD-0's, unchanged (container check §11.3).

| Section | What it measures | What it decides |
|---|---|---|
| (p3a) depth pass alone | GPU ms at 512² / 1024² / 2048², casters skin only and skin + eyes, cage and SubD 1 | S1's map size and the drag cost (the ≤ 3 ms target); whether eyes may cast (C6) |
| (p3b) cube | the 128² chain with and without the corner fix; corner spread per level | S5's prefilter cost and the corner fix |
| (p3c) `shadow 1k x4 / x9 / x16`, `shadow 2k x9 / x16` | the lookup of a still pose (the map rendered once), vs `ld frame` | S1's PCF fetches and size: **the fixed setting** |
| `drag 1k x9` | the map re-rendered every frame (a slow pose or morph drag) | whether a drag keeps ≥ 30 fps |
| `thick 1k x9` | the thickness fetch on top of the shadow | S4's cost |
| `dual direct`, `dual env` | the second lobe on the lights; also on the environment | S3's environment variant |
| `cube env`, `cube dual env` | the environment specular from the cube instead of `ld_studio` | S5's per-pixel cost (expected cheaper) |
| `p3 all` | 1k × 9 + thickness + dual direct + cube env, and the LD-D10 share | the total P3 budget (§2.5) |

**Command on the reference PC** (NVIDIA "Maximale Leistung bevorzugen", repository root, `.venv312`):

```
python experiments\drag_cost\probe_lookdev.py --p3 | Tee-Object -FilePath lookdev_p3_0.txt
```

- It runs 1024×768 and then 1920×1080, each in its own process, about 3–5 minutes [E].
- The results go into `experiments/drag_cost/RESULTS_LOOKDEV_P3_REFERENCE_PC_<date>.md`.
- The agent fills the AD's table from the text Manu hands over.

**Reference PC, run 1 (Manu, 2026-11-22) [M-RPC]:**
[`RESULTS_LOOKDEV_P3_REFERENCE_PC_2026-11-22.md`](../../experiments/drag_cost/RESULTS_LOOKDEV_P3_REFERENCE_PC_2026-11-22.md).
- **Aborted after (p3a):** `GL_OUT_OF_MEMORY` at the first frame rows, in both processes. The failing row is unknown,
  because the probe printed sections only at their end. The probe now prints each line at once, shows the free VRAM
  (`GL_NVX_gpu_memory_info`), drops a failing row and continues, and creates only the maps the chosen rows need.
- **(p3a) the depth pass alone is about 1 ms** (0.7–1.2 ms p50) at 512² to 2048², with or without the eyes, cage and
  SubD 1. This is far under S1's 3 ms target. LD-0's 9–11.5 ms were not the pass (C6).
- **Run 2 (Manu, 2026-11-22) [M-RPC]:** complete except the cube rows (`cube env`, `cube dual env`, `p3 all`): they
  failed with `GL_OUT_OF_MEMORY` at every draw while 270 MiB VRAM were free. The cause is a stand-in unit clash (§2.4),
  not memory; the probe's cube moved to unit 8. GPU ms over `ld frame`, framed 1024×768 unless named:

| Row | cage | SubD 1 | close, SubD 1 |
|---|---:|---:|---:|
| depth pass alone, 1024², skin (absolute) | 0.51 | 0.49 | — |
| `shadow 1k x4` | +0.76 | +1.04 | +1.76 |
| `shadow 1k x9` | +1.11 | +1.78 | +2.76 |
| `shadow 1k x16` | +1.17 | +1.94 | +3.08 |
| `shadow 2k x9` | +1.09 | +1.81 | +2.78 |
| `drag 1k x9` (map every frame) | +7.35 | +9.86 | +10.75 |
| `thick 1k x9` | +0.50 | +0.85 | +1.35 |
| `dual direct` | +0.21 | +0.06 | +0.16 |
| `dual env` | +0.91 | +1.35 | +2.52 |

  What it decides:
  - **S1's fixed setting: 1024², 3 × 3 fetches (Q-P3-3 as proposed).** The lookup does not depend on the map size
    (1k = 2k), so 2048² only costs memory (16 MiB instead of 4). The framed head with the shadow takes 2.8 / 4.0 ms
    GPU, 8 / 12 % of 33.3 ms. S1's lookup target in §2.5 becomes ≤ +2 ms (SubD 1 measured +1.78 ms).
  - **The drag is the open cost.** Re-rendering the map every frame costs 7–10 ms more than the lookup, although the
    pass alone takes 0.5 ms [H: the driver waits when the depth texture is written and then sampled in the same frame].
    The frame stays at 9–12 ms GPU and 24–26 ms wall, under 33.3 ms, but tight. S1 measures it in production
    (`lookdev +shadow drag`) and, if it holds, tries in this order: render the map first in the frame with a flush
    before the background; then two maps used alternately (ping-pong).
  - **S3: the second lobe on the lights only** (+0.06–0.29 ms). On the analytic studio a second lobe costs +0.9–4 ms,
    so the environment keeps one lobe until S5's cube is measured (`cube dual env`).
  - **S4 is cheap:** `thick 1k x9` costs less than the shadow row alone (+0.50 against +1.11), a compiler difference
    between the two variants [H]. S4's production row decides.
  - **Run 3 (cube rows only, cube on unit 8):** failed again with 277–311 MiB free. The unit hypothesis is withdrawn.
    The GPU prefilter works (12.1 ms); sampling the cube in the skin stand-in fails. **S5 stays blocked on this until
    run 4** (`--p3 --p3-cube-check --size 1024 768`) shows which part fails. If the cube cannot be sampled in the skin
    pass on this card, S5 falls back to the analytic studio and moves behind S6 / S7, and the rest of P3 is unaffected.
  - **Run 4 (`--p3-cube-check`):** a cube **rendered** through an FBO samples once and then fails every later draw; a
    cube **uploaded** from the CPU always works (RGBA16F with mips, level 0 only, RGBA8). Seamless filtering, `textureLod`,
    the program, the albedo map and the eyes are not the cause [H: a driver defect with FBO-rendered float cubes on this
    card]. **S5's design changes accordingly [P]:** prefilter on the GPU (12 ms), then read the chain back and upload
    it into the sampled cube once per studio content change (container ≈ 2 ms for 128²; the reference PC measures it).
    This is a workaround for an observed defect, so it is gated: S5 keeps a test that a rendered-then-copied cube
    samples over many frames.
  - **Run 5 — P3-0 complete.** Case M (rendered, then read back and uploaded) draws 5 of 5 frames; case L (rendered
    only) fails in its first. The copy costs 17–24 ms wall once per studio content change, after the 12 ms prefilter.
    Together that is a one-frame hitch on a preset switch; S5 shows the status line of §2.1 for it. On the copy:
    - `cube env` is **cheaper** than the analytic studio: −0.4 / −0.6 ms framed (cage / SubD 1), −1.3 / −1.5 ms
      close at 1024×768, −2.6 ms close at 1920×1080. S5's target in §2.5 holds with a margin.
    - `cube dual env` (two lobes on the cube) still costs less than one analytic lobe. S3 uses the second lobe on the
      environment too once S5 is in; before S5 the lights only (run 2).
    - **`p3 all`** (shadow 1k × 9 + thickness + dual lobe + cube) is **1.69 / 2.29 ms GPU framed at 1024×768, 5 / 7 % of
      33.3 ms**: about what the room costs today without any P3 effect. The total budget of §2.5 (≤ 9.5 ms) holds with a
      wide margin. The open cost is the shadow drag (run 2).
    - Order: the cube's saving pays for S1–S4's cost. The order of §3 stays, because the budget is not tight. If S1's
      production drag cost is a problem, S5 can come right after S1.

### 11.2 After each slice

`probe_lookdev_room.py` gains `--effects <list>` (S1) and one row per built effect: `lookdev` (all off), `lookdev
+<effect>`, `lookdev all P3`, plus `lookdev +shadow drag` (S1). The same three-command run as AD-038 §17.4 then covers
the slice and E16:

```
python experiments\drag_cost\probe_lookdev_room.py | Tee-Object -FilePath lookdev_room_s<N>.txt
python experiments\drag_cost\probe_lookdev.py --no-extras | Tee-Object -FilePath lookdev_ld0_after_s<N>.txt
python experiments\drag_cost\probe_d3_acceptance.py | Tee-Object -FilePath d3_after_s<N>.txt
```

A slice that misses its target (§2.5) takes the levers in their order. It does not ship a slower default.

### 11.3 Container (function check, 2026-11-22) [M-C]

[`RESULTS_LOOKDEV_P3_CONTAINER_2026-11-22.md`](../../experiments/drag_cost/RESULTS_LOOKDEV_P3_CONTAINER_2026-11-22.md)
(llvmpipe; GPU timer values are not meaningful):
- every P3 variant compiles and draws; `glGetError` 0;
- the depth FBOs (512² / 1024² / 2048²) are complete; the raw-depth sampler object reads the compare texture;
- skin-only casters darken 4,979 / 53,307 px (cage framed / close), against LD-0's 5,189 / 58,170 with the eyes as
  casters;
- the cube's corner spread is 0.000 at every level with the fix (up to 1.4 without);
- the LD-0 mode is unchanged.
- `experiments/drag_cost/tests` (headless): 100 passed, the three new P3-0 tests included.

---

## 12. Stop points (Haltepunkte)

1. **This AD** (Manu accepts it, with or without changes to §13). Nothing in `src/` before that.
2. **P3-0 on the reference PC** before S1's fixed setting is committed. S1 can be **built** while the run is pending:
   the constants are one place. But it ships only with the measured setting.
3. **Manu's practical test of M1 + LD-2** is pending (AD-038 §17.5, §18.6).
   - It does not block this AD, nor S1 to S5, which are independent of the material values.
   - **It can shift the priority of the slices**, for example: a flat skin raises S3 / S4; a "the head reads well"
     lowers S5; a mouth that reads wrong raises S6.
   - The agent re-reads its verdicts before each slice and re-orders §3 in the same commit when they say so.
4. **After S1 (+S2):** a practical test (shadow look, softness, the eyes under the lids, the teeth), a reference-PC
   run, and the M1 / LD-2 verdicts if they exist by then.
5. **LD-D8** before S6, **the paint channel decision** before S7. Each needs Manu's word and the CORE_V1_FREEZE §7 entry
   in the slice's commit. *S7: given 2026-11-24 („Map-Pfade“), the entry is in S7's commit (§20). S6: given
   2026-11-24 (LD-D8 „A, Regionen wie vorgeschlagen“), the entry is in S6's commit (§22).*
6. **Keys:** none (D-L9).
7. **LD-3** after P3: one AD or AD section with the full knob set (cube size, shadow size, PCF fetches) and the feature
   report of §2.2.

---

## 13. Open questions for Manu, with proposals

| # | Question | Proposal |
|---|---|---|
| **Q-P3-0** | Accept the slice order S1 → S7 (§3), with S2 and S4 added after the shadow map? | yes; the practical test may re-order (§12 point 3) |
| **Q-P3-1 (LD-D8)** | Region materials: face regions with a material per region on the object, or a separate mouth object? | **face regions** (§9): `SceneObject.look_regions`, ≤ 4 per object, later entry wins on overlap, keyed by name; format v16. The separate object stays a no-code fallback. **Decided 2026-11-24 (Manu): „A, Regionen wie vorgeschlagen”; built §22 (format v17)** |
| **Q-P3-2 (paint channel)** | Roughness / normal / translucency: a map path on the material, or a second paint stack per channel? | **map paths first** (§10), `LookMaterial.maps`, imported images; painted channels later as their own AD-037 phase. **Decided 2026-11-24 (Manu): „Map-Pfade“; built §20** |
| **Q-P3-3** | Shadow map size and PCF | **1024², 3 × 3 bilinear-compare fetches, softness from the key's „Weichheit“**; P3-0 confirms or moves it (§11.1). 2048² and 4 × 4 become LD-3 knobs |
| **Q-P3-4** | What is in the cube of the studio presets? | **the preset's own analytic studio** (D-L4: reproducible, no HDRI files). If you want real environments, the next step is an `.hdr` (Radiance) import of your own files as a separate small item. That needs your word, because it lifts D-L4 |
| **Q-P3-5** | Eyes cast shadows? | **no** (they receive in S2). **Revised 2026-12-01 (Manu): „A freigegeben, Augäpfel sollen Schatten werfen, also physikalisch korrekt.“** - they cast beside a casting skin, shrunk (§25) |
| **Q-P3-6** | With the key shadow on the eye, keep the parametric lid shadow (`EyeLook.lid_shadow`) as it is? | keep it; judge in S2's practical test whether to lower it per eye in panel „Auge“ (no code change) |
| **Q-P3-7** | Dual-lobe values fixed (× 0.75 / × 1.3, mix 0.85) or per material? | **fixed in P3**; per-material fields only if the practical test asks |
| **Q-P3-8** | Effect switches saved in the scene (`view.lookdev.effects`)? | **yes**, as view state, like the studio |
| **Q-P3-9** | Shadows from fill and rim? | **no** in P3 (one key map); a second map would double S1's cost |

---

## 14. Tests and gates (summary)

| Gate (every slice) | Protects |
|---|---|
| `PINNED_WORKLIGHT_SOURCES_SHA256`, `PINNED_SOURCES_SHA256`, `PINNED_LOOKDEV_SOURCES_SHA256` unchanged | the eye sources (G5) |
| `PINNED_SKIN_SOURCES_SHA256` (new in S1, taken before the change) | the M1 skin with every P3 effect off |
| `tests/test_gl_face_data_layout.py`, `test_gl_shading.py`, `test_gl_texture.py` (E1) | Worklight pixels |
| `tests/test_gl_gpu_picking.py`, `test_gl_morph_picking.py` (E15) | picking ignores LookDev |
| `tests/test_room_rule.py` (E9), `test_lookdev_room.py`, `test_lookdev_persistence.py`, `test_view_state.py` | R-1, the room, LD-2's persistence |
| `tests/test_gl_lookdev_pass.py`, `test_gl_lookdev_parity.py`, `test_gl_eye_pass.py`, `test_gui_imgui_window.py`, `test_gui_lookdev_window.py` | the pass, the twins, the eye, the panel in the real window |
| `experiments/lookdev_eye_lab/tests` | the frozen oracle (the eye's Worklight) |
| E16 on the reference PC | the Modelling Room |

Per slice: its own tests in §4–§10. GL tests run each file in its own process under xvfb (CLAUDE.md "Testing"); the
final runs per AGENTS.md §8a. `src/core` slices (S6, S7) also run `tests/` fully.

---

## 15. Deviations from the proposal (with reasons)

| # | Proposal | This AD | Why |
|---|---|---|---|
| P1 | Order shadow, dual lobe, cube, regions, maps | S1 shadow, **S2 eye shadow**, S3 dual lobe, **S4 thickness**, S5 cube, S6 regions, S7 maps | S2 and S4 reuse S1's map at low cost; the cube's visible gain with D-L4 content is small (§8) |
| P2 | Backscatter with thickness after the paint channel decision | geometric thickness in S4; the map in S7 | C3 |
| P3 | Lid shadows from geometry as a separate item | the eye reads S1's key map (S2) | one map, one define; the lids are already in the head mesh |
| P4 | GPU prefilter or a machine cache | GPU prefilter only, with the corner fix | C1, C7: 12 ms, no cache needed |
| P5 | Region materials "need per-face data" (face data access decided later) | one per-triangle slot buffer via the tint path's hand-over | C4: no face-row exposure |
| P6 | (not stated) | a skin source pin before S1; `LD_COMMON_SRC` frozen in P3 | effects off = M1, character for character; the eye pins stay |

---

## 16. Implementation note — S1 built (2026-11-22)

**Kurzfassung (Deutsch):** Die Schattenkarte vom Key ist gebaut (Haut und Zähne werfen und empfangen, Augen weder noch).
Sie wird nur bei Pose-, Form- oder Key-Änderung neu gerechnet. Panel-Block „Effekte“ mit „Schatten“; die Einstellung
wird mit der Szene gespeichert. Schatten aus ist M1, Zeichen für Zeichen (neuer Haut-Pin) und Pixel für Pixel (alter
gegen neuen Code am Gollum-Kopf geprüft). Die Kosten des Ziehens misst erst dein PC; die zwei Gegenmittel aus P3-0
(Flush, zwei Karten) sind gebaut und abschaltbar, die Sonde misst alle drei Varianten in einem Lauf.

### 16.1 What is built

| Layer | Built |
|---|---|
| Pin | `PINNED_SKIN_SOURCES_SHA256` over the 4 M1 skin variants (12 sources), taken in its own commit before `lookdev_shaders.py` changed (`ae19de5`); `tests/test_lookdev_shaders.py` |
| Effects | `lookdev_optics.LookdevEffects(shadow=True)`, `LookdevState.effects` (the frame cache key covers it), `effective` / `effect_reasons` (dependencies, missing features; the panel's reasons); `Application.set_lookdev_effect(name, on)`, `lookdev_effect_reasons()`; a studio preset switch keeps the effects |
| Features | `viewport/lookdev_features.py`: `FeatureReport(depth_texture)`, `probe()` once per context (held by `LookdevPass.features`), `CHECKS` (a test stubs one); a missing feature turns the effect off and queues one status line „LookDev: Schatten aus – Tiefentextur nicht verfügbar“, shown by the app (`_lookdev_feature_status`), not retried |
| Shaders | `LD_SHADOW_SRC` (`u_ld_shadow`, `u_ld_shadow_vp`, `u_ld_shadow_radius`, `u_ld_shadow_offset`, `ld_key_visibility(p, n)`), appended only with `SHADOW`; the `SKIN_BODY` block `#ifdef SHADOW` subtracts (1 − vis) × the key's own `ld_wrap` / `direct_specular` term; `skin_sources(..., shadow=False)` resolves the block with `eye_shaders._without` when off; `SHADOW_DEPTH_*` (the depth pass's own minimal program). `LD_COMMON_SRC` unchanged |
| Map | `viewport/lookdev_shadow.py` `KeyShadow`: 1024² DEPTH_COMPONENT24, `GL_LINEAR` + compare `LEQUAL`, `CLAMP_TO_BORDER` (border 1.0), polygon offset (2, 4); the cache key per frame (per caster `(id, layout_revision, content_revision, model)`, key direction, frustum); the frustum (`lookdev_optics.shadow_frustum`, +15 %) only on a caster-set / layout / placement change; full GL save / restore; `renders`; options `flush` and `maps=2` (§16.4) |
| Pass | `LookdevPass`: program key `(ALBEDO_MAP, ENV_SPEC, SHADOW)`, owns `KeyShadow` (`key_shadow()`, deleted in `release()`), binds the map on unit 6 for the draw and unbinds it |
| Viewport | `_render_lookdev`: the casters (the edit surface and every entry with a `LookDraw`, Ghosts and eyes excluded) and `KeyShadow.update` before the background; `set_lookdev_effects` / `lookdev_effects(wanted)` / `lookdev_features` / `take_lookdev_notices`; `_lookdev_programs` / `prepare_lookdev` compile the variants of the wanted effects |
| App | the I-10 path for a switch that compiles (the frame before stays in LookDev for those frames, `_apply_lookdev` leaves it; then `prepare_lookdev` and the switch); `view.lookdev.effects` (written always, read with `raw.get`, unknown names ignored, a bad value keeps the current effects and never skips the studio) |
| GUI | panel block „Effekte“ under „Studio“: one checkbox per built effect, greyed with its reason as tooltip (`lookdev_model.EffectRow`) |
| Probe | `probe_lookdev_room.py --effects <list>|none`; rows `lookdev` (effects off), `lookdev +shadow`, `lookdev +shadow drag` (+ `flush`, `pingpong`), `KeyShadow.renders` per row; the drag steps a probe morph target on the edit object each frame (in memory only) |

Not touched: `src/core/`, `serialization.py`, the Worklight programs, `GLRenderStore.draw()`, `eye_shaders.py`,
`eye_pass.py`, `main.py`, `config/keymap.json` (no keys). R-1 unchanged (`tests/test_room_rule.py`).

### 16.2 Where the build differs from §2 / §4, and why

| # | AD | Built | Why |
|---|---|---|---|
| S1-1 | §4 uniforms `u_ld_shadow`, `u_ld_shadow_vp`, `u_ld_shadow_radius` | plus `u_ld_shadow_offset` (the normal offset in world units = 1.5 texels of the effective map) and `u_ld_shadow_scale` (the rendered part of the map, §16.6); `ld_key_visibility(p, n, l)` is split into `ld_shadow_coord` and `ld_shadow_pcf` (the parity test reads the latter) | the offset needs the map's texel size in the world, which depends on the frustum and the softness |
| S1-2 | §4 "the fetch spacing is scaled by the key's `size`" | **revised 2026-11-22 (§16.6):** the fetches stay one texel apart; the key's size sets the map's **effective resolution** (`shadow_resolution`: 1024 / (1 + 5 × size), at least 96 texels; Portrait 0.10 → 683, 0.26 → 445, Soft Studio 0.35 → 372, 1.0 → 171), rendered into that corner of the 1024² map | spreading 9 fetches up to 9 texels apart dipped under curved skin and drew stepped copies of the edge (Manu's practical test) |
| S1-3 | §4 bias "polygon offset (2, 4) plus a normal offset of about one texel" | plus a constant compare bias of 0.0005 of the map's depth (2 r) and a **receiver-plane bias** per fetch (the depth slope from the screen derivatives of the map point, clamped at 10); the normal offset (1.5 texels of the effective map) is the normal **projected off the key** (sideways only); the key's **wrap excess** looks the map up at the point lifted 4 offsets out along the normal (a second 3 × 3 lookup) | T1-2 (no acne, also with a soft key at a grazing 20°); the lifted wrap lookup keeps a convex surface's wrap past the terminator while a crease's cast shadow stays dark (§16.6, §16.7) |
| S1-4 | §4 frustum "recomputed only when the caster set or a layout_revision changes" | also on a placement change (a caster's model matrix) | a moved object must stay inside its map; a placement is not a pose step, so a drag does not swim |
| S1-5 | §2.1 "refused like the studio setters while an interaction owns the input" | no refusal (C10) | the studio setters refuse nothing in the code |
| S1-6 | (not stated) | pyglet 2.1 has no setter for `sampler2DShadow`: `lookdev_shadow.register_shadow_sampler_uniform` reuses the `sampler2D` entry | the `_register_sampler_buffer_uniform` pattern |
| S1-7 | §2.1 "a switch that needs a program not compiled yet takes the I-10 path: one frame with the status line" | while it prepares, the room keeps drawing the **previous** LookDev state (not the Worklight, as on entering); other studio changes made meanwhile wait for the compile | a switch inside the room must not flash the Worklight |
| S1-8 | §11.1 "if it holds, try the flush, then two maps" | both built as `KeyShadow` options, off by default; the room probe measures plain / flush / ping-pong in one run | the container cannot measure the reference PC's driver; Manu's run decides, then the default is set in one place |

### 16.3 Tests (container, llvmpipe, 2026-11-22)

New tests:

| # | Test | Where |
|---|---|---|
| T1-1 | a box over a plane: the footprint (CPU ray cast through the key) is dark (> 99 % of its pixels darker by > 40/255, black with no fill / environment), the rest of the plane unchanged (> 99.9 % within 1/255), the box's lit top without acne | `tests/test_gl_lookdev_shadow.py` |
| T1-2 | a lit sphere, key at 60° and 20°, hard and soft (size 0 / 0.3 / 1.0): ≤ 0.1 % of the pixels with n·l > 0.1 darkened; the penumbra widens with the size while a dark core stays; §16.7: a cast shadow under a 15° key with a wide wrap is black (99th percentile ≤ 2/255; fails on `af4fe14` with 17), the wrap past a sphere's terminator is kept (median ≥ 95 %) | same |
| T1-3 | `KeyShadow.renders`: viewport level (camera orbit, exposure / key intensity / colour / size, a capture frame +0; key azimuth, rotation, a caster vertex +1 each; the frustum unchanged by a geometry step) and in the app on the head (a morph weight, a jaw pose step, the key azimuth, the rotation +1 each, once; orbit, exposure, key intensity / size, capture +0; the frustum unchanged by morph and pose; „Licht folgt Kamera“ + orbit +1) | same |
| T1-4 | `PINNED_SKIN_SOURCES_SHA256` holds with the shadow off; no `KeyShadow`, no probe; the frame equals one drawn with a program from the M1 call; with nothing between key and surface the shadow changes no pixel. One-off: old (`ae19de5`) vs new code on Gollum, pixel-identical (§16.4) | `tests/test_lookdev_shaders.py`, `tests/test_gl_lookdev_shadow.py` |
| T1-5 | a frame that renders the map (with an eye, scissor on, a foreign polygon offset) leaves draw / read framebuffer, viewport, program, VAO, caps, depth mask / function, polygon offset, units 0–7 (2D, buffer, sampler) as found | `tests/test_gl_lookdev_shadow.py` |
| T1-6 | `depth_texture` stubbed false: the frame equals the M1 frame, no map, the status line once, not retried; in the app the status line appears and the panel row is greyed „Tiefentextur fehlt“ | same |
| T1-7 | `view.lookdev.effects` round trip; an LD-2 file without `effects` keeps its studio and the current effects; 5 bad values keep the effects and never skip the studio; an unknown name is ignored | `tests/test_lookdev_persistence.py` |
| T1-8 | `shadow_frustum`: every caster vertex (model matrices, teeth) inside the map for 26 key directions; a jaw-like pose inside the margin stays inside; the light side is depth 0 | `tests/test_lookdev_optics.py` |
| parity | `ld_shadow_pcf` (GPU, a random 64² map, the full map and half of it rendered, 4,096 points with random receiver slopes incl. border and depth range) vs `pcf_visibility` (max ≤ 0.02, mean ≤ 0.003; the twin clamps the reference to [0, 1] as a fixed-point depth texture does); the `SHADOW` block vs `ld_key_shadowed` in full shadow and full light (≤ 2.5/255) | `tests/test_gl_lookdev_shadow.py`, twins headless in `tests/test_lookdev_optics.py` |
| app / panel | `set_lookdev_effect` (view state, no Undo, a preset keeps the effects, unknown name refused); a switch that compiles keeps the previous LookDev frame; the panel block | `tests/test_lookdev_room.py`, `tests/test_gui_lookdev_model.py` |
| probe | `probe_lookdev_room.py --effects` arguments | `experiments/drag_cost/tests/test_probe_lookdev_room.py` |

Runs (GL files each in their own process under xvfb):

| Command | Result |
|---|---|
| `xvfb-run -a python -m pytest tests/test_gl_lookdev_shadow.py -q` | 12 passed; 16 after §16.6; 18 after §16.7 |
| `xvfb-run -a python -m pytest tests/test_gl_eye_pass.py -q` | 126 passed (all three eye pins incl. the Worklight pin unchanged) |
| `xvfb-run -a python -m pytest tests/test_gl_face_data_layout.py` / `test_gl_shading.py` / `test_gl_texture.py` (E1) | 16 / 19 / 10 passed |
| `xvfb-run -a python -m pytest tests/test_gl_gpu_picking.py` / `test_gl_morph_picking.py` (E15) | 37 / 16 passed |
| `xvfb-run -a python -m pytest tests/test_gl_lookdev_pass.py` / `test_gl_lookdev_parity.py` | 13 / 7 passed (with the shadow on by default) |
| `xvfb-run -a python -m pytest tests/test_gui_imgui_window.py` / `test_gui_lookdev_window.py` | 18 / 1 passed (the panel with „Effekte“ in the real window) |
| `xvfb-run -a python -m pytest tests -q` | 7,920 passed, 8 skipped, 1 failed: `test_scene_menu_local_tmp.py::test_probe_menu_wiring` - **pre-existing**, fails identically at `ae19de5` (before S1; AD-038 §17.3) |
| `xvfb-run -a python -m pytest experiments/morph_lab/tests -q` | 49 passed |
| `xvfb-run -a python -m pytest experiments/drag_cost/tests -q` | 103 passed |
| `xvfb-run -a python -m pytest experiments/lookdev_eye_lab/tests -q` | 206 passed (the frozen oracle) |

Not run: `experiments/knife_oracle/tests` (no Knife or topology code touched).

### 16.4 Measurement

Container (llvmpipe, a function check only; its GPU ms are a CPU rasteriser's and say nothing about the reference PC):
`python experiments/drag_cost/probe_lookdev_room.py --draws 3` ran all rows with `glGetError` 0; `KeyShadow.renders`
is 0 in the still rows (`lookdev`, `lookdev +shadow`) and one per frame in the three drag rows (8 of 8). One-off
check: the Gollum head (cage and SubD 1, Portrait, framed, eyes in) rendered with the code before S1 (`ae19de5`) and
with S1 and the shadow off is **pixel-identical**; with the shadow on 1,065 / 443 px change (the nose, the ear).

**Reference PC (E16 and S1, open):** NVIDIA "Maximale Leistung bevorzugen", repository root, `.venv312`:

```
python experiments\drag_cost\probe_lookdev_room.py | Tee-Object -FilePath lookdev_room_s1.txt
python experiments\drag_cost\probe_lookdev.py --no-extras | Tee-Object -FilePath lookdev_ld0_after_s1.txt
python experiments\drag_cost\probe_d3_acceptance.py | Tee-Object -FilePath d3_after_s1.txt
```

What the run decides:
- `lookdev +shadow` against `lookdev`: S1's lookup target ≤ +2 ms (§2.5; P3-0: +1.1 / +1.8 ms).
- `lookdev +shadow drag` against `lookdev +shadow`: the open drag cost of P3-0 (+7–10 ms in the stand-in although the
  pass took 0.5 ms). If the production drag shows it too, `drag flush` and `drag pingpong` say which remedy helps; the
  better one becomes `KeyShadow`'s default (one line), in the order flush → ping-pong. If neither helps, the drag still
  holds ≥ 30 fps when the row stays under 33.3 ms wall; otherwise the levers of §2.5 apply.
- `modelling` / `modelling after`, `probe_lookdev.py --no-extras` and `probe_d3_acceptance.py`: E16, within noise of
  the last runs (the Modelling Room loses nothing).

### 16.5 Practical test S1 (`scenes/Gollum_Head_05.mirai.json`, about 15 minutes)

Open LookDev (SPACE row „LookDev öffnen“), view „¾“.
1. **Schatten an / aus:** in „Effekte“ „Schatten“ aus- und einschalten. Erwartet: unter Nase, Brauen, Ohr und Kinn liegt
   mit „Schatten“ der Schatten des Key; aus = genau das Bild von vorher. Wirkt der Schatten zu hart, zu weich, zu
   dunkel, schwimmt oder flackert er?
2. **Weichheit:** „Mehr“ einschalten, dann im Block „Licht“ in der Zeile **Key** „Weichheit“ von 0 bis 1 (nicht die
   „Weichheit“ im Material). Erwartet (nach §16.6): die Schattenkante wird gleichmäßig weicher, ohne Flecken und ohne
   gestufte Kanten; feine Schatten (Lidfalten) verblassen bei sehr weichem Key. Der Glanz wird breiter.
3. **Die vier Studio-Vorlagen:** Neutral Inspection, Portrait, Soft Studio, Dramatic. Erwartet: der Schatten folgt dem
   Key jeder Vorlage, „Schatten“ bleibt beim Wechsel wie eingestellt. Passt er in jeder Vorlage, besonders in Dramatic
   (Key von der Seite)?
4. **Pose und Morph ziehen:** einen Morph-Regler langsam ziehen und eine Pose (Kiefer) drehen. Erwartet: der Schatten
   geht mit, ohne zu springen; das Ziehen bleibt flüssig. Wie fühlt es sich an gegenüber Schatten aus?
5. **Zähne einblenden:** „tooth“, „tooth01“, „Zahn_1“, „Zahn_2“ im Outliner einblenden, Mund öffnen (Morph / Pose).
   Erwartet: Lippen werfen Schatten auf die Zähne, die Zähne auf die Mundhöhle; die Augen werfen keinen Schatten und
   liegen noch nicht im Schatten der Lider (das ist S2).
6. **Bild speichern** mit Schatten: das PNG zeigt den Schatten wie der Viewport.

Assumptions to correct in one sentence: the key's „Weichheit“ also softens the shadow (S1-2); the shadow is on by
default; teeth are hidden in the file and shown only for this test.

### 16.6 Revision after Manu's first look (2026-11-22): „Weichheit wirkt noch sehr unsauber“

Manu's screenshot (Dramatic, Creature Skin, the key's „Weichheit“ 0.26): blotchy dark patches across cheek, temple and
the nasolabial fold. Reproduced in the container on `Gollum_Head_05` (cage and SubD 1). Two causes, both in the S1
lookup, not in the driver:

1. **The spread fetches.** S1-2 spread the 3 × 3 fetches up to (1 + 8 × size) texels apart. On curved skin a fetch that
   far from the centre compares the receiver's depth against the surface itself several texels away: self-shadow
   blotches. Beyond 2 texels the fetches' 2 × 2 footprints also leave gaps, so the edge shows as three stepped copies.
2. **The terminator.** The organic presets' wrap diffuse lights past n·l = 0, where the map holds the mesh's own
   facets; on the cage that cuts the wrapped light along triangle edges.

Fixed with the established techniques, without more fetches:
- **Softness = effective resolution:** the fetches stay one texel apart (a contiguous bilinear-compare ramp), and a soft
  key renders the map into a smaller corner of the 1024² texture (`lookdev_optics.shadow_resolution`); the rest of the
  texture is cleared to 1.0 (lit). The penumbra widens smoothly; small shadows fade at high softness as under a large
  light. A softness change that changes the resolution re-renders the map once (`KeyShadow.key`).
- **Receiver-plane depth bias** (Isidoro, GDC 2006): each fetch compares the depth of the receiver's own plane at that
  fetch, the slope taken from the screen derivatives of the map point.
- **Terminator fade:** the map's answer is weighted by smoothstep(0, 0.3, n·l), so near the terminator the shading
  model's falloff decides, not the facets. Tried and rejected: a normal offset growing toward grazing light (×4 and ×10
  of 1.5 texels) – it leaked light in streaks into real cast shadows (the nasolabial fold).

(The terminator fade described here was replaced in §16.7.) Result (container, Dramatic, Creature Skin, framed): SubD 1 clean at 0 / 0.26 / 1.0 (hard, soft, very soft); on the
cage a few thin lines remain along the coarse facets at the neck and the inner eye corner – the cage's own polygons,
which SubD smooths. Pixel cost: unchanged 9 fetches plus two screen derivatives; a soft key's depth pass is cheaper
(fewer texels). Tests: T1-2 with soft keys, a penumbra test, the parity with slopes and a half-rendered map (§16.3).

### 16.7 Revision 2 (2026-11-22): „in der Nase und um die Mundwinkel entstehen sehr helle Ränder um die Schatten herum“

Manu's screenshot: Dramatic, Creature Skin, key „Weichheit“ 0.03, the face from the front. Reproduced; a CPU ray cast
against the drawn SubD surface sorted the cause out (`probe`-style script in the session, not committed):
- The rims are **not** a bias leak: with every bias at 0 they stay, and no pixel gets brighter than without the shadow.
- The rim pixels lie in real cast shadows (175 of 175 occluded, the occluder a median 17 texels ≈ 7 mm away: the far
  wall of the nostril, the lip at the mouth corner), mostly at n·l < 0.3.
- §16.6's terminator fade lifted the map's answer there for the key's **whole** term - its Lambert part, its wrap and
  its highlight (strong at grazing light through Fresnel). Creature Skin's wide wrap made the rim bright.

Fix: the fade is gone. The key's Lambert part and highlight take the map's answer as it is. Only the **wrap's excess**
past Lambert (the light the organic presets carry past the terminator) looks the map up at a point lifted
`SHADOW_WRAP_LIFT` = 4 normal offsets (≈ 6 texels) out along the normal: on a convex surface that point leaves the
surface's own shadow just past the terminator (the cage-facet problem §16.6 solved with the fade), in a crease it stays
in the far wall's shadow. The normal offset is also projected off the key (sideways only), so a surface facing the key
right behind an occluder's edge is not moved toward the light. Cost: a second 3 × 3 lookup (18 compare fetches per
pixel; P3-0 measured 9 → 16 fetches at +0.06–0.3 ms on the reference PC) - the room probe's `lookdev +shadow` row
measures it. Result: nostrils and mouth corners without rims; the nose now also shadows the cheek's wrap (the fade had
cancelled that cast shadow); the cage at softness 0.26 as clean as with the fade, the neck calmer.

Tests: `test_a_cast_shadow_at_a_grazing_key_keeps_the_wrap_and_the_highlight_dark` (fails on `af4fe14`),
`test_the_wrap_past_a_convex_terminator_is_not_cut`, the twins (`shadow_coords(..., key_dir, lift)`,
`ld_key_shadowed(..., wrap_visibility)`).

---

## 17. Implementation note — S2 built (2026-11-22)

**Kurzfassung (Deutsch):** Die Augen liegen jetzt im Schatten des Key: Lider, Brauen und Nase des Kopfes werfen ihn auf
den Augapfel, aus derselben Schattenkarte wie S1 (die Augen werfen weiter keinen). Der Schatten skaliert jedes
Key-Licht des Auges – Lambert der Sklera und Iris (samt Key-Tabelle), GGX-Glanz, Key-Spiegelung auf Hornhaut und Film,
Punkt und weich; Umgebung, Fill, Rim und Studio-Spiegelung bleiben. Neuer Schalter „Augen-Schatten“ im Block „Effekte“
(Standard an, braucht „Schatten“), mit der Szene gespeichert; eine S1-Datei behält ihre Einstellungen. Augen-Schatten
oder Schatten aus = das S1-Auge, Zeichen für Zeichen (Pins) und Pixel für Pixel (alter gegen neuen Code am Gollum-Kopf,
12 Bilder). `EyeLook.lid_shadow` bleibt (Q-P3-6, dein Praxistest). Die Kosten misst erst dein PC (Zeile
`lookdev +shadow +eyes`).

### 17.1 What is built

| Layer | Built |
|---|---|
| Effects | `LookdevEffects.eye_shadow` (default on), `EFFECT_NEEDS = {"eye_shadow": "shadow"}` (the panel's reason „braucht Schatten“), `EFFECT_LABEL` „Augen-Schatten“; `view.lookdev.effects` reads it optionally (S1's reader already replaces only the names present: an S1 file without `eye_shadow` keeps the current eye shadow) |
| Shaders | `eye_shaders.shell_sources(..., lookdev=False, ld_shadow=False)`: `ld_shadow` the last keyword, forced off without `lookdev`; define `LD_SHADOW`; `lookdev_shaders.LD_SHADOW_SRC` (the skin's string, unchanged) appended after `LD_COMMON_SRC` only with it; the body blocks resolved by `_without(body, "LD_SHADOW")` before `LOOKDEV`. `LD_COMMON_SRC` unchanged |
| Body blocks (9) | the global `float ld_key_vis` (in the LOOKDEV uniform block); `ld_key_vis = ld_key_visibility(v_world_pos, to_world(normalize(p)), u_ld_light_dir[0])` once in `main()` right after the shell point `p` (uniform control flow, before any branch); B1 `lit()` minus (1 − vis) × the key's Lambert term; `ld_specular_vis` (the three GGX lobes, the key's times vis) at both B6 sites; B2 `iris_lit` `u_key_color * (ld_key_vis * k)` (the key table's term); B5 `cornea_reflection`'s key and `key_reflection`'s point and soft (area) key times vis |
| Pass | `EyePass.program_key(..., ld_shadow=False)` / `program(...)` / `draw(..., shadow=None)`: a rendered `KeyShadow` with `lighting` draws the LOOKDEV + LD_SHADOW program, its `uniforms()` set, the map bound on `SHADOW_UNIT` = 6 (`lookdev_shaders.SHADOW_UNIT`) for the draw; after it `glBindSampler(6, 0)` and the texture unbound; `register_shadow_sampler_uniform()` before the first such compile |
| Viewport | `_casts_key_shadow` (a LookDraw, not a Ghost: S1's caster rule, now one place); `_render_lookdev` hands the `KeyShadow` to the eye draw when `shadow` and `eye_shadow` are in force **and** something casts; `_lookdev_programs` adds the same flag to every eye variant, so `prepare_lookdev` compiles the LD_SHADOW eye program behind the status line (I-10) and `lookdev_prepare_needed` sees a switch. The Worklight path is untouched |
| Twins | `lookdev_optics.eye_key_dimmed(values, vis)` (the blocks as a frame dict: the eye with visibility vis = the eye without the blocks under a key of vis × its colour); `eye_sclera_shadowed` (the plain sclera: `lit` + GGX with the key scaled) |
| GUI | `lookdev_model.EFFECT_LABELS` / `EFFECT_HINTS`: the row „Augen-Schatten“ (greyed „braucht Schatten“ with the shadow off) |
| Probe | `probe_lookdev_room.py`: `EFFECT_ROWS`; the row `lookdev +shadow` now has the eye shadow **off** (skin and teeth only, as S1 measured it) and `lookdev +shadow +eyes` switches both on (S2's cost = the difference) |

Not touched: `src/core/`, `serialization.py`, `LD_COMMON_SRC`, `LD_SHADOW_SRC`, the Worklight eye sources and the eye's
Worklight draw, `GLRenderStore.draw()`, `KeyShadow`, `main.py`, `config/keymap.json` (no keys), `EyeLook` and every eye
value (Q-P3-6). R-1 unchanged.

**Code check (§5's references, before the build):** `SHELL_VERTEX_SRC` writes `v_world_pos` [V]; V9 (`_without` on the
body only, `eye_shaders.py:1099–1102` at `c1b7732`), V10 (the three pins at `test_gl_eye_pass.py:1099`, `:1137`, `:1491`),
V11 (eye units 1–4, `eye_pass.py:37–43`; the sampler objects at `:295`, not `:296`), V12 (`iris_table`, `:305–374`), V13
(`lid_shadow_weight` at `eye_shaders.py:366–369`, `:840`, `:914`) held; the three eye pins were green before the first
change. §2.3 point 5's `viewport.py:475` for `prepare_lookdev` was stale (`:513` at `c1b7732`, `:522` now) - corrected
there.

### 17.2 Where the build differs from §2 / §5, and why

| # | AD | Built | Why |
|---|---|---|---|
| S2-1 | §2.3 point 4 / §5: "the eye key grows from 9 to 10 values" | an **LD_SHADOW** program's key has 10 values (`True` at index 8, `sclera` stays `key[-1]`, `lookdev` stays `key[7]`); every other program keeps the 9-value key of before | the unchangeable `test_lookdev_programs_draw_and_leave_the_gl_state_clean` asserts `len(k) == 9` for its LOOKDEV programs (an eye with no caster); "effect off = before" now holds for the key as for the sources |
| S2-2 | §5 "body blocks nested inside the existing `#ifdef LOOKDEV` blocks" | six blocks are nested so; three are standalone `#ifdef LD_SHADOW` blocks (the `ld_key_vis` lookup in `main()`, `cornea_reflection`'s key, `key_reflection`'s point key) | those sites have no LOOKDEV block, and a new one would leave `#ifdef LOOKDEV … #endif` text behind with `ld_shadow` off (the LOOKDEV pin). `LD_SHADOW` implies `LOOKDEV` (`shell_sources` forces it), so the standalone blocks are equivalent |
| S2-3 | §5 "the shadow uniforms from the frame dict" | from `KeyShadow.uniforms()`, as the skin pass takes them | the frame dict holds the studio; the map's matrix, scale and offset belong to the map (S1) |
| S2-4 | §5 "the lookup at the shell's world position with its normal" | the normal is the eyeball sphere's radial direction `to_world(normalize(p))`, also on the cornea | the shell VS writes no normal (and is pinned); the normal only steers the sideways offset (1.5 texels), the eyes do not cast, so there is no self-shadow to bias against |
| S2-5 | (not stated) | no caster in the frame (an eye alone) → the eye draws the LOOKDEV program without LD_SHADOW | the map would be empty; the fetches would cost for nothing |

**The approximation, named (§5):** the iris and the limbal tissue seen through the cornea take the visibility of the
shell point in front of them; they lie a few mm behind it, so a lid shadow's edge on the iris can sit up to that
distance off. The practical test judges whether it shows. *(Since §27 the iris's key with its table is looked up where it
enters the cornea; the limbal tissue and the iris without a table keep this approximation.)*

### 17.3 Tests (container, llvmpipe, 2026-11-22)

New tests (`tests/test_gl_eye_pass.py` only adds; no existing test or pin changed):

| # | Test |
|---|---|
| T2-1 + parity | `test_a_blocker_between_key_and_eye_darkens_every_key_term` (plain eye; a look with wet film, soft key and the iris key table; a look with the point key): a plate between key and eye → the eye equals the eye under a key of intensity 0 (`eye_key_dimmed(…, 0)`; max 0/255 in the run, bound 2), the key's light gone (99th percentile of the drop > 40/255); a plate whose edge crosses the eye leaves every pixel between the two (±2) with both ends present; without a blocker (a floor casts, not on the eye) the eye equals the eye-shadow-off frame **pixel for pixel**, and that frame drew no 10-value program |
| twin | `test_the_twin_lights_the_plain_sclera_in_full_light_and_full_shadow`: `eye_sclera_shadowed` (CPU sphere normals, the frame dict) against the GPU on the sclera's pixels at visibility 1 and 0 (99th percentile ≤ 3/255, mean < 1) |
| T2-2 | `test_ld_shadow_sources_are_pinned_and_the_old_ones_unchanged`: the Worklight pin (1,030) and the LOOKDEV pin (1,024, also with `ld_shadow=False`) unchanged; new `PINNED_LD_SHADOW_SOURCES_SHA256` over the 1,024 LOOKDEV + LD_SHADOW sources; `LD_SHADOW_SRC` appended once after `LD_COMMON_SRC`; `ld_shadow` without `lookdev` = the Worklight source; the lookup once, before the cornea branch |
| T2-3 | `test_eye_shadow_or_shadow_off_is_the_s1_eye`: with a blocker, `eye_shadow` off and `shadow` off each draw the eye of the S1 frame (no map handed to the eye, 9-value keys only); E7 (grey card, `test_gl_lookdev_pass.py`) unchanged |
| T2-4 | `test_ld_shadow_programs_draw_and_leave_the_gl_state_clean` (plain, soft look): a still frame and one that re-renders the map leave units 0–7 (2D, buffer, **sampler**), framebuffers, program, caps, depth function as found; `glGetError` 0 |
| I-10 | `test_prepare_lookdev_compiles_the_eye_variant_the_effects_need`: `prepare_lookdev` compiles the LD_SHADOW eye program before the frame, the frame compiles nothing; eye shadow off → the 9-value program is prepared; no caster → no shadow program |
| headless | `test_lookdev_optics.py` (the dependency, the reasons), `test_lookdev_persistence.py` (`test_an_s1_file_without_eye_shadow_keeps_its_settings`; the round trip writes both names), `test_lookdev_room.py` (the switch is view state, no Undo, „braucht Schatten“), `test_gui_lookdev_model.py` (the row, greyed with its reason), `experiments/drag_cost/tests/test_probe_lookdev_room.py` (the row `lookdev +shadow +eyes`) |

**Gollum, old against new (one-off, not committed):** `Gollum_Head_05`, cage and SubD 1, Portrait and Dramatic, the
framed ¾ view, the face from the front and a close-up of each eye (1024 × 768, wire and points off): the S1 code
(`c1b7732`) and the S2 code with `eye_shadow` off are **pixel-identical** in all 12 frames. With the eye shadow on,
554–20,753 px change per frame, every one darker (no pixel brighter by more than 2/255).

**The picture, checked with a CPU ray test** (as §16.7; script in the session, not committed): for the eyes' pixels
facing the key (n·l > 0.15) a ray toward the key against the drawn SubD 1 head (19,692 triangles):
- **No light leaks:** of the pixels the GPU leaves lit, 99.5–99.7 % are unoccluded on the CPU.
- **The lid's shadow is geometric:** of the pixels the GPU darkens, 9–38 % are occluded on the CPU; of the rest,
  83–100 % are blocked within 3 texels sideways (Portrait texel 2.9 × 10⁻³ world units = 3 % of the eye's radius at the
  effective 683², Dramatic 2.2 × 10⁻³ at 890²): the penumbra of the 3 × 3 fetches plus the normal offset.
- **What it looks like:** with Portrait (key 45° / 30°) and Dramatic (70° / 20°) the lids cast a **narrow** band on the
  eyeball - a contact shadow along the upper lid, widening toward the outer corner, and the lower lid's rim; the CPU
  agrees that only about 1 % of the key-facing eyeball is occluded at these key heights. A higher key widens it.
- **Named:** in Portrait from the front, the lower inner sclera of one eye darkens faintly beyond the geometric
  penumbra (≤ 8/255, mostly ≤ 3/255; up to 6 % of the darkened samples lie > 6 texels from an occluder), with a faint
  texel staircase only visible amplified × 8. No acne on the cornea: the cornea's pixels change only at the lid margin,
  the highlight is unchanged where the key is unoccluded. Flicker needs the drag and the reference PC: the lookup is in
  world space and the map re-renders only on a change (S1), so an orbit cannot move it.

Runs (GL files each in their own process under xvfb):

| Command | Result |
|---|---|
| `xvfb-run -a python -m pytest tests/test_gl_eye_pass.py -q` | 135 passed (126 before + 9 new; all pins incl. the Worklight pin unchanged) |
| `… tests/test_gl_lookdev_shadow.py` / `test_gl_lookdev_pass.py` / `test_gl_lookdev_parity.py` | 18 / 13 / 7 passed |
| `… tests/test_gl_face_data_layout.py` / `test_gl_shading.py` / `test_gl_texture.py` (E1) | 16 / 19 / 10 passed |
| `… tests/test_gl_gpu_picking.py` / `test_gl_morph_picking.py` (E15) | 37 / 16 passed |
| `… tests/test_gui_imgui_window.py` / `test_gui_lookdev_window.py` | 18 / 1 passed |
| `xvfb-run -a python -m pytest tests -q` | 7,938 passed, 8 skipped, 1 failed: `test_scene_menu_local_tmp.py::test_probe_menu_wiring` - **pre-existing** (fails identically before S1, §16.3) |
| `xvfb-run -a python -m pytest experiments/morph_lab/tests -q` | 49 passed |
| `xvfb-run -a python -m pytest experiments/drag_cost/tests -q` | 104 passed |
| `xvfb-run -a python -m pytest experiments/lookdev_eye_lab/tests -q` | 206 passed (the frozen oracle) |

Not run: `experiments/knife_oracle/tests` (no Knife or topology code touched).

### 17.4 Measurement

Container (llvmpipe, a function check only): `python experiments/drag_cost/probe_lookdev_room.py --draws 3` ran every
row (`lookdev`, `lookdev +shadow`, `lookdev +shadow +eyes`, the three drag rows) with `glGetError` 0; `KeyShadow.renders`
0 in the still rows, 8 of 8 in the drag rows; the cage entry compiled 2 programs behind the status line (the skin and
the LD_SHADOW eye). Its ms are a CPU rasteriser's (one still row read 24 ms at SubD 1 in this run, the next 0.9 ms) and
say nothing about the reference PC.

**Reference PC (E16, S1's open drag decision and S2):** NVIDIA "Maximale Leistung bevorzugen", repository root,
`.venv312`:

```
python experiments\drag_cost\probe_lookdev_room.py | Tee-Object -FilePath lookdev_room_s2.txt
python experiments\drag_cost\probe_lookdev.py --no-extras | Tee-Object -FilePath lookdev_ld0_after_s2.txt
python experiments\drag_cost\probe_d3_acceptance.py | Tee-Object -FilePath d3_after_s2.txt
```

What the run decides:
- `lookdev +shadow +eyes` against `lookdev +shadow`: S2's target ≤ +0.5 ms (§2.5). Missed → the levers of §2.5.
- Everything S1's run decides (§16.4): `lookdev +shadow` against `lookdev` (≤ +2 ms; the row is skin and teeth only,
  as S1 built it), the drag rows (plain / flush / ping-pong, the default in `KeyShadow`), E16 (`modelling` /
  `modelling after`, `probe_lookdev.py --no-extras`, `probe_d3_acceptance.py` within noise of the last runs).
- If S1's run is done already, only the first command is new for S2; the other two confirm E16 after S2.

### 17.5 Practical test S2 (`scenes/Gollum_Head_05.mirai.json`, about 15 minutes; together with S1's §16.5)

Open LookDev, SubD 1, view „¾“ and front; zoom close to one eye for points 1–4.
1. **Lid-Schatten in Portrait und Dramatic:** Erwartet: Oberlid (und am äußeren Winkel breiter) und der Rand des
   Unterlids legen einen schmalen Schatten auf den Augapfel; die Iris unter dem Lidrand wird mit dunkel. Bei diesen
   Key-Höhen (30° / 20°) ist der Schatten schmal – das ist die Geometrie (CPU-Strahltest, §17.3). Liest er sich als
   Kontaktschatten oder als Rand / Linie? Zu hart, zu weich, zu dunkel?
2. **Blickrichtung ändern** (Panel „Auge“, das Blick-Feld: links / rechts / oben / unten): Erwartet: der Schatten bleibt am Lid, er
   wandert nicht mit der Iris; die Iris taucht beim Blick nach oben in den Lidschatten. Sieht die Iris-Kante im Schatten
   versetzt aus (die benannte Näherung: der Schatten wird an der Hornhaut-Oberfläche gelesen, die Iris liegt dahinter)?
3. **Key drehen:** in „Licht“ den Key in Höhe (z. B. 30° → 60°) und Richtung drehen. Erwartet: höherer Key → breiterer
   Oberlid-Schatten; Brauen und Nase werfen ihn auf das ferne Auge, wenn der Key von der Seite kommt. Springt oder
   flackert er beim Drehen, besonders auf der Hornhaut?
4. **„Weichheit“ des Key** (0 → 1, „Mehr“, Zeile **Key**): Erwartet: die Kante auf dem Auge wird mit der auf der Haut
   gleich weich; bei sehr weichem Key verblasst der schmale Lidschatten fast ganz (wie feine Falten in S1).
5. **„Augen-Schatten“ an / aus** (Block „Effekte“): aus = genau das Auge von vorher; „Schatten“ aus → „Augen-Schatten“
   wird grau („braucht Schatten“). Wird der Augen-Schatten nach dem Speichern und Laden so wiederhergestellt?
6. **`EyeLook.lid_shadow` (Q-P3-6):** im Panel „Auge“ die Lid-Abdunklung vergleichen (aktueller Wert, dann 0). Wirkt sie
   mit dem echten Lidschatten jetzt zu stark (doppelt dunkel unter dem Lid)? Wenn ja: welcher Wert fühlt sich richtig an?
   Eine Code-Änderung folgt nur auf dein Wort.
7. **Front, Portrait, nah am Auge zur Nase hin:** eine sehr schwache Abdunklung der unteren inneren Sklera über den
   geometrischen Halbschatten hinaus (≤ 8/255, §17.3). Siehst du sie, und stört sie?

Assumptions to correct in one sentence: the eye shadow is on by default; it needs the skin shadow; the eyes still cast
no shadow (Q-P3-5); `EyeLook.lid_shadow` is unchanged.

---

## 18. Implementation note — S3 built (2026-11-23)

**Kurzfassung (Deutsch):** Der Glanz der Haut aus den drei Lichtern (Key, Fill, Rim) besteht jetzt aus zwei Anteilen:
85 % bei Rauheit × 0,75 (eine schärfere Spitze) und 15 % bei × 1,3 (ein weicher Saum), mit deinen freigegebenen Werten
(Q-P3-7, fest). Die Studio-Spiegelung bleibt einfach, bis der Cube kommt (P3-0 Lauf 2: ein zweiter Anteil auf dem
analytischen Studio kostet +0,9 bis +4 ms). Neuer Schalter „Doppel-Glanz“ im Block „Effekte“ (Standard an, braucht
nichts), mit der Szene gespeichert; eine S2-Datei behält ihre Einstellungen. Doppel-Glanz aus = S1/S2, Zeichen für
Zeichen (Pins). Die Augen bleiben unverändert. **Abweichung:** Die AD versprach „gleiche Energie wie ein Lobe, ±2 %“.
Das stimmt mit diesen Werten nur bis Rauheit 0,4; darüber reflektiert der Doppel-Glanz mehr (bei Creature Skin 0,5 etwa
+3 bis +6 %, bei Neutral 0,6 etwa +8 bis +10 %), weil der schärfere Hauptanteil weniger durch Selbstabschattung verliert.
Er erzeugt keine Energie (≤ 1). Am Gollum-Kopf werden die Glanzlichter dadurch sichtbar heller (bis +24 bis +36/255 im
Spitzenwert). Dein Praxistest entscheidet, ob das so bleibt (§18.5).

### 18.1 What is built

| Layer | Built |
|---|---|
| Effects | `LookdevEffects.dual_lobe` (default on, the third field), no `EFFECT_FEATURE` and no `EFFECT_NEEDS` entry (it needs neither a feature nor another effect), `EFFECT_LABEL` „Doppel-Glanz“; `view.lookdev.effects` reads it optionally (S1's reader: an S2 file without `dual_lobe` keeps the current switch) |
| Shaders | `lookdev_shaders.DUAL_LOBE_SCALES = (0.75, 1.3)`, `DUAL_LOBE_MIX = 0.85` (`PROVISIONAL`, Q-P3-7 fixed); `LD_DUAL_LOBE_SRC` (`ld_direct_dual`: `mix(broad, sharp, 0.85)`, each lobe `direct_specular` at `ld_lobe(roughness × scale, size)`; `ld_specular_dual`: the three lights), appended after `LD_COMMON_SRC` only with the effect; `SKIN_EFFECTS = ("SHADOW", "DUAL_LOBE")`; `skin_sources(..., shadow=False, dual_lobe=False)` resolves every effect that is off with `_without` |
| Body blocks (2) | `#ifdef DUAL_LOBE … #else … #endif` around the `colour` line (`ld_specular_dual` / `ld_specular`) and, nested inside the `SHADOW` block, around the key's subtracted term (`ld_direct_dual` / `direct_specular`), so the key's shadow takes away exactly the highlight it drew. The `#else` parts are the S1 text, character for character. `ENV_SPEC` is untouched: the studio's reflection keeps one lobe |
| Pass | `LookdevPass.program(albedo_map, env_spec, shadow=False, dual_lobe=False)`: the key is 4 values `(ALBEDO_MAP, ENV_SPEC, SHADOW, DUAL_LOBE)` (§2.3 point 4's fixed order); `draw(..., shadow=None, dual_lobe=False)` |
| Viewport | `_lookdev_programs` adds `effects.dual_lobe` to every skin variant (so `prepare_lookdev` compiles it behind the status line and `lookdev_prepare_needed` sees a switch); `_render_lookdev` hands it to every skin draw. Eyes and Worklight untouched |
| Twins | `lookdev_optics.ld_direct_dual`, `ld_specular_dual`; `ld_key_shadowed(..., dual=False)` for the `SHADOW` block with `DUAL_LOBE` |
| GUI | `lookdev_model.EFFECT_LABELS` / `EFFECT_HINTS`: the row „Doppel-Glanz“ |
| Probe | `probe_lookdev_room.py`: `EFFECT_ROWS["dual_lobe"] = ("lookdev +dual", ("dual_lobe",))`, the dual lobe alone against `lookdev` (every effect off) |

Not touched: `src/core/`, `serialization.py`, `LD_COMMON_SRC` (the eye's LOOKDEV pin), `LD_SHADOW_SRC`, `eye_shaders.py`,
`eye_pass.py`, `KeyShadow`, `main.py`, `config/keymap.json` (no keys), `LookMaterial` (no per-material values, Q-P3-7).

### 18.2 Where the build differs from §2 / §6, and why

| # | AD | Built | Why |
|---|---|---|---|
| S3-1 | §6 test "the mix of the two normalised lobes integrates to the single lobe's albedo within 2 % for r ∈ [0.2, 0.8]" | `test_the_dual_lobe_keeps_energy`: each lobe's NDF is normalised (∫ D cos θ dω = 1 within 2 %); the mix's directional albedo (F0 = 1) is ≤ 1 and ≥ the single lobe's (− 0.01); within 5 % of it for r ≤ 0.4 | the claim is false for the accepted values. Measured (F0 = 1, light size 0, the single lobe's albedo → the mix's): see the table below. Single-scatter GGX loses energy to Smith masking as the roughness grows; the mix's main lobe is sharper (× 0.75), so it loses less. The mix stays energy-conserving; against the single lobe it is brighter |
| S3-2 | §6 "`LD_SKIN_SRC` gets `ld_specular_dual`" | a separate string `LD_DUAL_LOBE_SRC`, appended only with the effect | there is no `LD_SKIN_SRC`; the code's pattern is one library string per effect (`LD_SHADOW_SRC`, §2.3 point 2), and an appended string keeps every effect-off source pinned |
| S3-3 | §6 (not stated) | the `SHADOW` block subtracts the key's **dual** highlight when both are on | otherwise the key's shadow would leave the difference between the two highlights behind in the shadow (light where the key is blocked) |
| S3-4 | §14 / E7 (grey card skin = sclera, `test_gl_lookdev_pass.py`) | E7 runs with every P3 effect off (it set none before and so ran with the defaults, the shadow on) | E7 checks that both passes share the M1 BRDF; the dual lobe is the skin's own (the eye keeps one lobe), so with it on the two differ on purpose |

The energy, measured (`_directional_albedo`, 600 × 600 directions; cos θ_v = 1 / 0.7 / 0.35):

| r | single → dual, cos θ_v = 1 | 0.7 | 0.35 |
|---|---|---|---|
| 0.2 | 0.999 → 0.999 (+0.1 %) | +0.1 % | −0.6 % |
| 0.4 | 0.968 → 0.977 (+1.0 %) | +1.8 % | +4.6 % |
| 0.5 | 0.916 → 0.944 (+3.1 %) | +4.9 % | +5.9 % |
| 0.6 | 0.825 → 0.892 (+8.2 %) | +10.0 % | +6.3 % |
| 0.8 | 0.555 → 0.747 (+34.5 %) | +26.1 % | +11.5 % |

The presets: Wet Skin 0.25, Zähne and Mundinneres 0.3 (≤ 2 %), Creature Skin 0.5, Organisch 0.55, Neutral 0.6. A light's
size widens both lobes (`ld_lobe`), which moves a soft key's effective roughness up the table. If the practical test
finds the highlights too strong, the options are: lower `DUAL_LOBE_MIX`'s sharp share, or normalise the mix to the single
lobe's albedo (a fitted factor per roughness, a code constant). Either is a one-place change and Manu's call.

### 18.3 Tests (container, llvmpipe, 2026-11-23)

| # | Test |
|---|---|
| sources | `test_lookdev_shaders.py`: `test_the_dual_lobe_off_keeps_m1_and_s1_sources` (the M1 pin unchanged; new `PINNED_S1_SKIN_SOURCES_SHA256` over the 4 S1 variants, taken from `f8c771f` before the change: `shadow=True` and `shadow=True, dual_lobe=False` both equal it); `test_the_dual_lobe_variant_calls_the_dual_twins_for_the_lights_and_the_shadowed_key` (define and library once, the library after `LD_COMMON_SRC`, the key's shadowed term dual, the studio one lobe, nothing dual left with the effect off) |
| twins | `test_lookdev_optics.py`: `test_ld_specular_dual_is_the_mix_of_two_widened_lobes` (the mix per light, the sum, `ld_key_shadowed(..., dual=True)` at visibility 1 and 0); `test_the_dual_lobe_keeps_energy` (S3-1, r = 0.2 / 0.4 / 0.6 / 0.8) |
| GPU parity | `test_gl_lookdev_parity.py::test_dual_lobe`: `ld_direct_dual` (random light sizes) and `ld_specular_dual` against the twins, 2,048 inputs, within 10⁻³ relative |
| block | `test_gl_lookdev_shadow.py::test_the_shadow_block_matches_ld_key_shadowed[True]`: the plane in full shadow and in the light equals `lookdev_output(ld_key_shadowed(..., dual=True))` (≤ 2.5/255); `[False]` is S1's test with the dual lobe off |
| off = S1 | `test_the_dual_lobe_off_draws_s1_and_on_changes_the_highlight`: with the shadow on and the dual lobe off, the program built by S1's call (`skin_sources(…, shadow)`) draws the same pixels; on a glossy sphere the dual lobe changes > 50 px |
| GL state | the defaults now include the dual lobe, so S1's `test_a_frame_that_renders_the_map_leaves_the_gl_state_as_found` and S2's state tests run with it on |
| headless | `test_lookdev_persistence.py` (`test_an_s2_file_without_dual_lobe_keeps_its_settings`; the round trip writes three names), `test_lookdev_room.py` (view state, no Undo, no reason), `test_gui_lookdev_model.py` (the row, available with the shadow off), `experiments/drag_cost/tests/test_probe_lookdev_room.py` (`lookdev +dual`) |

**Gollum (one-off, not committed):** `Gollum_Head_05`, 1024 × 768, the framed ¾ view and the face, cage and SubD 1,
shadow and eye shadow on; dual lobe on against off:

| Preset, material | changed > 2/255 (framed / face) | brighter / darker (face, SubD 1) | max (face, cage / SubD 1) |
|---|---|---|---|
| Portrait, Neutral (0.6) | 435–579 / 3,037–3,417 px | 3,024 / 13 | +25 / +26, −5 / −3 |
| Portrait, Creature Skin (0.5) | 322–430 / 1,856–1,987 px | 1,849 / 0 | +21 / +23, −3 / −3 |
| Dramatic, Creature Skin | 1,378–1,566 / 11,227–11,472 px | 10,012 / 187 | +36 / +34, −5 / −5 |

The change sits in the highlights (bridge of the nose, cheekbones, brow, lips); the eyes are unchanged. The few darker
pixels are the broader lobe's lower peak where a highlight was already at its edge. Not done this time: an S2-code
against S3-code (dual off) pixel comparison on the head, as §17.3 did; the source pins (M1, S1) and the GL test cover it.

Runs (GL files each in their own process under xvfb):

| Command | Result |
|---|---|
| `xvfb-run -a python -m pytest tests/test_lookdev_shaders.py tests/test_lookdev_optics.py -q` | 29 passed |
| `… tests/test_gl_lookdev_shadow.py` / `test_gl_lookdev_pass.py` / `test_gl_lookdev_parity.py` | 20 / 13 / 8 passed |
| `… tests/test_gl_eye_pass.py` | 135 passed (unchanged; the eye pins green) |
| `xvfb-run -a python -m pytest tests -k "lookdev or look or view_state or main_wiring" -q` | 408 passed |
| `xvfb-run -a python -m pytest experiments/drag_cost/tests -q` | 105 passed |

### 18.4 Measurement

Container (llvmpipe, a function check only): `probe_lookdev_room.py --effects dual_lobe --draws 5 --surfaces cage`
ran `lookdev` and `lookdev +dual` with `glGetError` 0; the entry compiled 2 programs behind the status line. Its ms say
nothing about the reference PC.

**Reference PC (S3, together with S1's and S2's open run):** NVIDIA "Maximale Leistung bevorzugen", repository root,
`.venv312`:

```
python experiments\drag_cost\probe_lookdev_room.py | Tee-Object -FilePath lookdev_room_s3.txt
```

It measures every built row in one run (`lookdev`, `lookdev +shadow`, `lookdev +shadow +eyes`, `lookdev +dual`, the
drag rows). What it decides for S3: `lookdev +dual` against `lookdev` ≤ +0.5 ms (§2.5; P3-0 run 2's stand-in measured
+0.06 to +0.29 ms). E16 and S1's / S2's decisions as §17.4 (the other two commands there).

### 18.5 Practical test S3 (`scenes/Gollum_Head_05.mirai.json`, about 10 minutes; with S1 / S2's if still open)

Open LookDev, SubD 1, view „¾“, then the face from the front.
1. **„Doppel-Glanz“ an / aus** (Block „Effekte“), mit Portrait und Material Creature Skin, dann Neutral: Erwartet: an =
   die Glanzlichter auf Nasenrücken, Wangenknochen, Stirn und Lippen haben einen helleren, schärferen Kern und einen
   weichen Saum; aus = genau das Bild von vorher. Wirkt die Haut lebendiger oder eher feucht / speckig?
2. **Dramatic:** derselbe Vergleich; hier ändert sich am meisten. Sind die Glanzlichter zu hell? Wenn ja, sag, ob die
   Spitze schwächer (weniger scharfer Anteil) oder der Glanz insgesamt gedämpft werden soll (§18.2: auf die Helligkeit
   eines Lobes normiert).
3. **„Weichheit“ des Key** (0 → 1): Erwartet: beide Anteile werden weicher, der Kern bleibt etwas schärfer als ohne
   Doppel-Glanz.
4. **Zähne, Mundinneres, Wet Skin:** Erwartet: kaum Unterschied (niedrige Rauheit), der Glanz bleibt scharf.
5. **Speichern und Laden:** der Schalter kommt so zurück, wie er war.

Assumptions to correct in one sentence: the dual lobe is on by default; it needs nothing; the studio's reflection keeps
one lobe until S5; the values are fixed (not per material).

---

## 19. Implementation note — S4 built (2026-11-23)

**Kurzfassung (Deutsch):** Der Key scheint jetzt durch dünne Stellen: Die Haut liest die Schattenkarte des Key ein
zweites Mal als rohe Tiefe und weiß damit, wie weit das Licht im Mesh bis zu diesem Punkt gelaufen ist. Der Anteil, der
durchkommt, ist `exp(−Dicke / 0,05)`, mal Backscatter, Backscatter-Farbe, Albedo und Key-Farbe des Materials, nur auf
der vom Key abgewandten Seite. Ein dünnes Ohr oder ein Nasenflügel vor einem Key von hinten leuchtet, der dicke Kopf
nicht. Der Rand-Schimmer aus M1 (der Ersatz ohne Dicke) fällt dafür weg, wie die AD es vorsah; auf der Schattenseite
des Kopfes wird es dadurch etwas weniger rosa. Neuer Schalter „Durchleuchtung“ (Standard an, braucht „Schatten“ und
Sampler-Objekte). Durchleuchtung aus = S3, Zeichen für Zeichen. **Einheit:** Die AD rechnete mit „0,6 cm“ und 1
Einheit = 1 cm (AD-033). `Gollum_Head_05` ist aber 1,2 Einheiten breit (ein Kopf von etwa 15 cm). Der Wert ist deshalb
in Welteinheiten gesetzt: 0,05, also 0,6 cm bei dieser Kopfgröße. Eine Szene im 1-cm-Maßstab bräuchte etwa 0,6.
Offene Frage an dich (§19.2, S4-1).

### 19.1 What is built

| Layer | Built |
|---|---|
| Effects | `LookdevEffects.thickness` (default on, the fourth field); `EFFECT_FEATURE["thickness"] = "sampler_objects"`, `EFFECT_NEEDS["thickness"] = "shadow"` (reasons „Sampler-Objekte fehlen“ / „braucht Schatten“); `EFFECT_LABEL` „Durchleuchtung“; `view.lookdev.effects` reads it optionally (an S3 file keeps its settings) |
| Features | `lookdev_features.FeatureReport.sampler_objects`, `_sampler_objects()` (`glGenSamplers` gives a name, a parameter set, deleted, `glGetError` 0); status line „LookDev: Durchleuchtung aus – Sampler-Objekte nicht verfügbar“ |
| Shaders | `lookdev_shaders.SHADOW_RAW_UNIT = 7`, `THICKNESS_SCALE = 0.05` (`PROVISIONAL`, world units); `LD_THICKNESS_SRC` (`u_ld_shadow_depth`, `u_ld_shadow_range`; `ld_key_thickness(p, n, l)`: at `ld_shadow_coord`'s map point, `max(z − stored, 0) × range`, −1 outside the map; `ld_key_transmission`: `exp(−t / scale)`, 0 outside), appended after `LD_SHADOW_SRC` only with the effect; `SKIN_EFFECTS = (SHADOW, DUAL_LOBE, THICKNESS)`; `skin_sources(..., thickness=False)` refuses `thickness` without `shadow` |
| Body block (1) | `#ifdef THICKNESS … #else … #endif` around the backscatter's `back`: `ld_key_transmission(v_world_pos, n, l_key) × max(−n·l_key, 0)` in place of M1's `(1 − n·v)³ × max(−n·l_key, 0)`; the `#else` part is M1's line |
| Map | `KeyShadow.bind_raw(unit)` / `unbind_raw(unit)`: the current map on unit 7 through a sampler object (GL_LINEAR, CLAMP_TO_EDGE, compare mode NONE; created on first use, deleted in `release()`); `uniforms()` adds `u_ld_shadow_depth = 7` and `u_ld_shadow_range = 2 × the frustum radius` (the map's depth [0, 1] spans the orthographic box's 2 r) |
| Pass | program key 5 values `(ALBEDO_MAP, ENV_SPEC, SHADOW, DUAL_LOBE, THICKNESS)`, `THICKNESS` only with `SHADOW`; `draw(..., thickness=False)` binds the raw map on unit 7 with the shadow on 6 and unbinds texture and sampler after the draw; a frame whose map is not ready draws without both |
| Viewport | `_lookdev_programs` adds `effects.thickness` to the skin key (so `prepare_lookdev` compiles it behind the status line); `_render_lookdev` hands it to every skin draw. Eyes untouched |
| Twins | `lookdev_optics.bilinear_depth` (a raw GL_LINEAR / CLAMP_TO_EDGE fetch), `key_transmission(depth, sp, range, scale)`, `ld_backscatter(albedo, n, v, values, backscatter, colour, transmission=None)` (the proxy without `transmission`) |
| GUI | `lookdev_model`: the row „Durchleuchtung“ with its hint |
| Probe | `probe_lookdev_room.py`: `EFFECT_ROWS["thickness"] = ("lookdev +shadow +thick", ("shadow", "thickness"))` against `lookdev +shadow` |

Not touched: `src/core/`, `serialization.py`, `LD_COMMON_SRC`, `LD_SHADOW_SRC`, the depth pass and its program,
`eye_shaders.py`, `eye_pass.py`, `main.py`, `config/keymap.json`, `LookMaterial` (the backscatter values are the
materials' own, V7).

### 19.2 Where the build differs from §2 / §7, and why

| # | AD | Built | Why |
|---|---|---|---|
| S4-1 | §7 "the scale is 0.6 cm" | `THICKNESS_SCALE = 0.05` world units | the AD assumed 1 unit = 1 cm (AD-033 Q-E6). `Gollum_Head_05` does not follow it: its head's bounding radius is 0.60 units (1.2 across; the eyes ≈ 0.1 radius, §17.3), about 12 cm per unit for a ~15 cm head. 0.05 is 0.6 cm at that head's size. **[O] for Manu:** which unit should LookDev assume - the scene as it is (this value), or the 1 cm convention (then 0.6, and Gollum should be scaled up)? A per-material value would be a `LookMaterial` field (a format version) and is not built |
| S4-2 | §7 "a sampler object without compare mode" | GL_LINEAR, CLAMP_TO_EDGE | the P3-0 stand-in used GL_NEAREST; a linear raw fetch gives a smooth thickness across the map's texels at the same cost (one fetch). CLAMP_TO_EDGE because outside the map is masked in the shader (the texture's own border depth 1.0 would read as "no path" = full light) |
| S4-3 | §7 "outside the map it reads as no light passing" | built so (`inside` mask) | as the AD; named here because the border's depth alone would give the opposite |
| S4-4 | (not stated) | the GL test's boxes are built from six separate quads (`_flat_box`) | `_box` shares its 8 corners, so its vertex normals bend toward the corners and the face-on transmission read 0.45 instead of 0.67: a test-geometry effect, not the shader (found while building, §19.3) |

**What changes in the picture (Gollum, key from behind at 160° / 15°, Creature Skin, SubD 1):** with the thickness on,
21,000–34,000 px change by more than 2/255 (scale 0.02 / 0.05 / 0.1), between +24 and −26/255. The plus is the
light through thin parts (ears, the neck's open rim); the minus is M1's view-rim proxy that no longer glows on the thick
head's shadowed side. With Creature Skin's backscatter 0.15 the ears' gain is subtle; Mundinneres has 0.3, Neutral
and Organisch have none (the effect does nothing there).

**Limits, named (§7):** the thickness is along the key only, from the map's nearest surface - a fold in front of a thin
part reads thick, and an ear behind the head (relative to the key) gets the head's thickness plus the air between.
Outside the map no light passes.

### 19.3 Tests (container, llvmpipe, 2026-11-23)

| # | Test |
|---|---|
| sources | `test_lookdev_shaders.py`: `test_the_thickness_off_keeps_the_m1_s1_and_s3_sources` (new `PINNED_S3_SKIN_SOURCES_SHA256` over the 4 `shadow + dual_lobe` variants, taken from `eadb291` before the change; M1 and S1 pins unchanged); `test_the_thickness_variant_replaces_the_rim_proxy_and_needs_the_shadow` (define and library once, after `LD_SHADOW_SRC`; refused without the shadow; nothing left with it off) |
| twins | `test_lookdev_optics.py`: `test_bilinear_depth_reads_texel_centres_and_blends_between_them`, `test_key_transmission_falls_with_the_path_inside_the_mesh` (exp(−t/s), in front = 1, outside = 0, the rendered part), `test_ld_backscatter_proxy_and_transmission`; the dependency and feature reasons in `test_effects_default_on_and_dependencies_and_features` |
| GPU parity | `test_gl_lookdev_shadow.py::test_ld_key_transmission_matches_key_transmission[1.0 / 0.5]`: a smooth 64² map as the compare texture, read raw on unit 7 through `KeyShadow`'s sampler object (the production binding), 4,096 points against the twin (max ≤ 0.03, mean ≤ 0.003; values strictly between 0 and 1 prove the compare mode is off; outside = 0) |
| T4-1 | `test_the_thickness_lets_a_thin_slab_through_and_not_a_thick_block`: the key straight behind a 0.02 slab and a 0.8 block - the slab's face equals `lookdev_output(ld_backscatter(…, exp(−0.02 / scale)))`, the block's 0 (≤ 2.5/255); with the thickness off both show the proxy (0 face-on) |
| T4-2 | `test_the_thickness_off_draws_s3_and_binds_nothing_on_unit_7`: the program built by S3's call draws the same pixels; the key in front changes nothing; unit 7 has neither texture nor sampler after the frame |
| T4-3 | `test_without_sampler_objects_the_thickness_is_off_with_a_status_line`: the stub - the frame equals the thickness-off frame, the shadow stays, the status line once |
| GL state | S1's `test_a_frame_that_renders_the_map_leaves_the_gl_state_as_found` now runs with the thickness on (its state snapshot covers units 0–7 with the sampler binding) |
| headless | persistence (`test_an_s3_file_without_thickness_keeps_its_settings`; the round trip writes four names), room (reasons), panel model (the row, greyed „braucht Schatten“), `test_probe_lookdev_room.py` (`lookdev +shadow +thick`) |

Runs (GL files each in their own process under xvfb):

| Command | Result |
|---|---|
| `xvfb-run -a python -m pytest tests/test_gl_lookdev_shadow.py -q` | 25 passed |
| `… tests/test_gl_lookdev_pass.py` / `test_gl_lookdev_parity.py` / `test_gl_eye_pass.py` | 13 / 8 / 135 passed |
| `xvfb-run -a python -m pytest tests -k "lookdev or look or view_state or main_wiring" -q` | 419 passed |
| `xvfb-run -a python -m pytest tests -q` (at `e2b2ba4`, S3 + S4) | 7,960 passed, 8 skipped, 1 failed: `test_scene_menu_local_tmp.py::test_probe_menu_wiring` - **pre-existing** (fails identically before S1, §16.3) |

### 19.4 Measurement

Container (llvmpipe, a function check only): `probe_lookdev_room.py --effects shadow,thickness --draws 3 --surfaces
cage` ran `lookdev`, `lookdev +shadow`, `lookdev +shadow +thick` and the drag rows with `glGetError` 0.

**Reference PC (S4, with S1–S3's open run):** the same single command as §18.4 (`probe_lookdev_room.py`, every built row).
What it decides for S4: `lookdev +shadow +thick` against `lookdev +shadow` ≤ +0.5 ms (§2.5; P3-0's `thick 1k x9`
measured +0.50 against +1.11 for the shadow alone).

### 19.5 Practical test S4 (`scenes/Gollum_Head_05.mirai.json`, about 10 minutes)

Open LookDev, SubD 1, material **Creature Skin** (or **Mundinneres** for a stronger effect), view „¾“ and from the side.
1. **Key von hinten:** in „Licht“ den Key auf Richtung ~160° und Höhe ~15° drehen. Erwartet: die Ohren (und der
   Halsrand) leuchten warm durch, der Kopf selbst nicht. Zu stark, zu schwach, falsche Stelle?
2. **„Durchleuchtung“ an / aus:** aus = das Bild von vorher. Erwartet: an verschwindet der schwache rosa Rand-Schimmer
   auf der Schattenseite des Kopfes (der Ersatz aus M1); fehlt er dir?
3. **Nasenflügel:** Key seitlich-hinten (z. B. 120°, 0°), Blick auf die Nase von vorn: leuchten die Nasenflügel durch?
4. **Key drehen und „Weichheit“:** flackert oder springt das Durchscheinen? (Die Karte wird nur bei einer Änderung neu
   gerechnet.)
5. **Die Einheit (S4-1):** wirkt die Dicke, durch die Licht kommt, für Gollums Kopfgröße plausibel?

Assumptions to correct in one sentence: the thickness is on by default; it needs the shadow; it only changes materials
with a backscatter; the value is in this scene's world units (0.05).

### 19.6 Fix (2026-11-24): no light through an opening

**Kurzfassung (Deutsch):** Dein roter Fleck auf dem Wangenknochen (Screenshot 2026-11-24, Dramatic, Key 70° / 20°,
Durchscheinen 0,32) kam von einem Loch: Hinter dem Auge hattest du Polygone gelöscht, und die Augäpfel werfen keinen
Schatten (Q-P3-5). Das Licht des Key fiel durch die Augenhöhle in den hohlen Kopf und traf die Wange von innen. Die
Schattenkarte sah dort die Wange selbst als nächste Fläche, also Dicke 0, also volles Durchscheinen – eine harte, flache
Fläche. „Border close“ schließt das Loch; der Fix macht dasselbe Bild auch ohne geschlossenes Loch: Wo vor dem Punkt
kein Gewebe liegt, kommt kein Licht durch. Der rosa Rand am offenen Halsende (§19.2) war derselbe Fehler und ist mit
weg. Die Durchscheinen-Map aus S7 und alle anderen Effekte sind unverändert.

**Cause [V]:** `ld_key_thickness` measures from the map's nearest surface toward the key. A surface facing away from
the key always has tissue in front of it on a closed mesh. When the key reaches it through an opening - the socket
behind a non-casting eyeball with its back polygons deleted (Manu's newer scene; `border close` made the patch go
away), the mouth, the neck's open rim - the surface is itself the nearest one: thickness 0, transmission 1. In the
container scene (an older file, socket closed) a CPU ray test from every face facing away from the key (`n·l < −0.2`,
3,000 points) found 6 rays that leave the head without crossing it; Manu's file confirmed the opening.

**What changed:**
- `ld_key_transmission(p)` = `exp(−t / THICKNESS_SCALE) × smoothstep(0, THICKNESS_EDGE, t)` with
  `THICKNESS_EDGE = 0.1 × THICKNESS_SCALE` (0.005 world units, `PROVISIONAL`): no tissue in front, no light; full
  transmission from 0.005 on (Gollum's ears and nostril wings are thicker).
- The lookup reads `p`'s own map point, **without** the shadow's normal offset: the sideways offset moves the lookup
  across the surface's slope (by `offset × |n − l(n·l)|² / |n·l|`, 0.006–0.02 world units on Gollum) and so read a
  thickness on exactly those surfaces that have none. `ld_key_thickness(p)` / `ld_key_transmission(p)` lose their
  `n`, `l` arguments; the `THICKNESS` block has one line again (S7's `#ifdef NORMAL_MAP` split there only chose the
  normal for that offset).
- Twin `lookdev_optics.key_transmission` with the same smoothstep.

**Named:** a single-sided sheet (an ear modelled as one surface) has no thickness either, so it is no longer lit
through. The thin warm band right behind a convex terminator (thickness < 0.005) fades out.

**Tests:** `test_lookdev_optics.py::test_no_tissue_in_front_lets_no_light_through` (0 at the surface and in front of
it, the smoothstep rising to `exp(−edge / scale)`); `test_gl_lookdev_shadow.py::test_a_surface_reached_through_an_opening_is_not_lit_through`
(a block open on the key's side next to the closed 0.02 slab: the open block's front face ≤ 2/255, the slab > 60 mean;
**with the smoothstep taken out of the shader the open block reads 156/255** - the patch, reproduced); the slab /
block test (T4-1) and the GPU parity unchanged in meaning. Pins: `PINNED_S4_`, `PINNED_S7_` and
`PINNED_S5_SKIN_SOURCES_SHA256` re-taken (their sources contain `LD_THICKNESS_SRC`); M1, S1, S3 and the four eye pins
unchanged. Runs: `test_gl_lookdev_shadow.py` 26, `_pass` 13, `_parity` 8, `_cube` 13, `_maps` 9, `_regions` 9 passed;
`pytest tests -k "lookdev or look or view_state or main_wiring"` 548 passed.

**Practical test (2 minutes):** your newer scene with the hole behind the eye **open again** (undo `border close`),
Dramatic, key 70° / 20°: the patch on the cheekbone is gone; the ears still glow with the key from behind (§19.5 point 1).

### 19.7 Fix 2 (2026-11-24): no glowing outline at an opening's edge

**Kurzfassung (Deutsch):** Nach §19.6 war der Fleck dunkel, aber sein Rand leuchtete als dünne rote Linie (dein zweiter
Screenshot, auch am Unterkiefer). Grund: Am Rand des Lochs mischt das bilineare Lesen der Tiefe die eigene Tiefe der
Wange mit der des Augenhöhlen-Rands und ergibt dort eine kleine Dicke, also Durchscheinen. Jetzt entscheiden die vier
Texel um den Punkt: Ist die Fläche an einem von ihnen selbst die nächste zum Key, kommt nichts durch. Die Stärke des
Durchscheinens (`exp(−Dicke / 0,05)`) bleibt bilinear und glatt.

**What changed:** `ld_key_thickness(p)` returns `vec2`: x the thickness through the bilinear depth of the 4 texels
(four `texelFetch`es, mixed in the shader - the same value the GL_LINEAR fetch gave), y the thickness past the
**farthest** of the 4 (the least tissue any of them holds). `ld_key_transmission` = `exp(−x / scale) ×
smoothstep(0, THICKNESS_EDGE, y)`. Twins: `lookdev_optics.farthest_depth`, `key_transmission`. Cost: 4 fetches instead
of 1 [E: within S4's +0.5 ms; the reference-PC row `lookdev +shadow +thick` measures it].

**Tests:** `test_gl_lookdev_shadow.py::test_no_bright_outline_where_an_opening_s_edge_falls` (a block with a window
in its back face, the key behind at 180° / 176° / 183°: no pixel of its front face above 2/255 - **23/255 at the
window's edge with §19.6 alone**, the outline reproduced; the closed slab beside it still transmits);
`test_lookdev_optics.py::test_the_edge_of_an_opening_lets_no_light_through` (the bilinear read just before the
surface's texel is thin, the transmission 0). Pins S4 / S7 / S5 re-taken again; M1, S1, S3 and the eye pins unchanged.
Runs: `test_gl_lookdev_shadow.py` 27, `_cube` 13, `_maps` 9, `_regions` 9, `_pass` 13, `_parity` 8 passed;
`test_lookdev_optics.py` 36, `test_lookdev_shaders.py` 15 passed.

**Named:** the dark area round an opening grows by up to one map texel (about 0.003 world units on Gollum at full
resolution, more with a soft key's lower effective resolution).

### 19.8 Fix 3 (2026-11-24): no red wash and no jagged black on the shadow side; the scale 0.02

**Kurzfassung (Deutsch):** Dein Vergleich (Loch offen / geschlossen, Dramatic, Key 70° / 24°, Weichheit 0,
Durchscheinen 0,58, Käfig) zeigte auf der Schattenseite rote Flächen mit gezackten schwarzen Rändern, in beiden
Fassungen. Im Container nachgestellt; mit Durchleuchtung aus sind sie weg, mit Weichheit 0 bleiben sie, also kommen
sie von der Durchleuchtung. Zwei Ursachen:
1. **Die Skala war zu groß.** Der Key läuft von der Schattenseite der Wange nur 0,02–0,1 Einheiten durch den vorderen
   Gesichtsgrat (Nase / Wange), bei Gollums Größe 2–12 mm. Mit 0,05 kam davon 15–70 % durch: eine rote Fläche. Jetzt
   **0,02** (etwa 2,4 mm bei dieser Kopfgröße): die Schattenseite bleibt dunkel, die Ohren leuchten mit dem Key von
   hinten weiter (verglichen bei 0,05 / 0,03 / 0,02).
2. **Die Kanten des Käfigs.** Er ist facettiert, die Schattierung nutzt geglättete Normalen. Eine Facette, die
   geometrisch zum Key zeigt, ist zu Recht selbst die nächste Fläche – die Loch-Regel aus §19.6 machte sie trotzdem
   schwarz. Jetzt gilt die Loch-Regel nur auf Facetten, die auch geometrisch vom Key weg zeigen (die Facetten-Normale
   aus den Bildschirm-Ableitungen der Weltposition).

**Evidence [M-C]:** Gollum (container scene), cage, Manu's studio values with fill and rim off: the red regions on the
shadow side are gone with the thickness off and stay with wrap 0. A red pixel on the far cheek (p = (−0.196, 0.41,
0.269)) read a thickness of 0.059 from the map: the key's ray through the face's front ridge; others 0.018–0.098.

**What changed:**
- `THICKNESS_SCALE` 0.05 → **0.02** (`THICKNESS_EDGE` = 0.1 × scale follows: 0.002).
- `ld_key_transmission(p, face_l)`: the tissue factor is `max(smoothstep(0, EDGE, least), smoothstep(−THICKNESS_FACE,
  0, face_l))`, `THICKNESS_FACE = 0.1`; `face_l` = the facet's geometric normal · l, the normal from
  `cross(dFdx(v_world_pos), dFdy(v_world_pos))` (uniform control flow, turned toward the camera, the smooth normal if
  degenerate). Twin `key_transmission(..., face_l=-1.0)`.

**Tests:** `test_lookdev_optics.py::test_a_facet_turned_toward_the_key_is_its_own_nearest_surface_rightly`; the §19.6 /
§19.7 tests unchanged in meaning (their faces face away from the key: the open block, the window block still ≤ 2/255);
the edge-of-an-opening twin test's point moved to 99 % (at the new scale 97 % no longer reads thin). Pins S4 / S7 / S5
re-taken; M1, S1, S3 and the eye pins unchanged. Runs: `test_gl_lookdev_shadow.py` 27, `_cube` 13, `_maps` 9,
`_regions` 9, `_pass` 13, `_parity` 8 passed; `pytest tests -k "lookdev or look or view_state or main_wiring"` 551 passed.

**Named:** with a soft key (lower effective map resolution) and on the cage, the edge between thin and thick tissue
still follows the map's texels; `Weichheit` softens it. The unit question (§19.2, S4-1) stands: 0.02 is again in this
scene's world units.

---

## 20. Implementation note — S7 built (2026-11-24)

**Decision:** Manu, 2026-11-24, on Q-P3-2: „Map-Pfade“ (the recommendation of §10), and on the order: „S7 jetzt
vorziehen“ (before S5 / S6; S7 takes v16, S6 v17). This is the paint channel decision and the go for the Core field
(§12 point 5); the CORE_V1_FREEZE §7.1 entry is in this commit.

**Kurzfassung (Deutsch):** Ein LookDev-Material kann jetzt drei Bild-Maps tragen, als Pfad am Material (ZBrush oder
extern gemalt), in den UVs des Objekts: **Rauheit** (grau, mal der Rauheit des Materials; weiß = unverändert),
**Normal** (Tangentenraum, OpenGL „Grün oben“; „Grün unten (DirectX)“ und „Normal-Stärke“ 0–2 im Panel) und
**Durchscheinen** (grau, mal dem Durchscheinen: mit „Durchleuchtung“ die Dicke aus S4, ohne sie M1s Rand-Schimmer).
Laden / Entfernen im Panel unter „Mehr“ im Block Material, je ein Undo-Schritt; eine Vorlage behält die Maps,
„Zurücksetzen“ entfernt sie mit dem Material. Beim Speichern werden die Bilder nach `<Szene>_textures/` kopiert und
relativ gespeichert (Szenenformat **v16**, nur mit Maps; sonst bleibt die Datei wie vorher). Neuer Effekt-Schalter
„Maps“ (Standard an). Ohne Map = S4, Zeichen für Zeichen. Die Normal-Map braucht keinen Tangenten-Puffer: der Rahmen
kommt aus den Bildschirm-Ableitungen von Position und UV, je Dreieck. Bilder: PNG, JPEG, BMP bis 4096².

### 20.1 What is built

| Layer | Built |
|---|---|
| Core | `core.LookMaps(roughness, normal, translucency, normal_strength=1.0, normal_green_down=False)` (frozen; each map a non-empty path or None, at least one; strength in [0, 2]); `LookMaterial.maps: LookMaps \| None = None` (absent in the dict = none, the `EyeLook.iris` pattern); `LOOK_MAP_FIELDS`, `LOOK_NORMAL_STRENGTH_MAX`; `serialization.LOOK_MAPS_FORMAT_VERSION = 16` by content, reads 2–16, a `"maps"` key below 16 refuses the file; CORE_V1_FREEZE §7.1 entry |
| App | `mirai/look_maps.py` (the size policy from the file header: PNG / JPEG / BMP up to `MAX_SIZE` 4096, a hint above 2048; `drawable`, `status_text`); `lookdev_material.with_map`, `keep_maps`, `MAP_VALUES` through `with_values` (never „angepasst“); `Application.set_lookdev_map(kind, path)` (one Undo step on the material targets, refused with the reason; a target without a look gets Neutral with the map; a target without UVs keeps it, the status line says it is not drawn); `set_lookdev_material` keeps the maps; `set_lookdev_material_values(normal_strength=…, normal_green_down=…)`; load resolves the paths against the scene, save copies them into `<stem>_textures/` (`_copy_look_maps`, the AD-035 S-10 rule: content name, never overwrites, never deletes, a missing image keeps its path) and writes them scene-relative; `LookdevRoom.look_draw` hands the drawable maps on an object with UVs |
| Effects / features | `LookdevEffects.maps` (default on, the fifth field), `EFFECT_FEATURE["maps"] = "texture_units"`; `FeatureReport.texture_units` (`GL_MAX_TEXTURE_IMAGE_UNITS` ≥ 12), status line „LookDev: Maps aus – zu wenige Textureinheiten“; the check runs only when a drawn LookDraw has a map (`Viewport._lookdev_maps`) |
| Shaders | `MAP_UNITS` 9 / 10 / 11, `SKIN_MAPS`, `NORMAL_MAP_ZERO = 128/255`; defines `ROUGHNESS_MAP`, `NORMAL_MAP`, `TRANSLUCENCY_MAP`, and `LD_MAP_UV` with any of them; `LD_NORMAL_MAP_SRC` (`ld_normal_tangent`, `ld_cotangent_frame`, `ld_normal_mapped`) appended only with the normal map; `skin_sources(..., roughness_map, normal_map, translucency_map)` |
| Body blocks | `LD_MAP_UV`: the triangle UVs (declared under `#ifndef ALBEDO_MAP` when the albedo has not) read in uniform control flow, `map_on` 0 on a triangle without UVs; `NORMAL_MAP`: `n_geo = n`, then `n` tilted (only where `map_on`); `ROUGHNESS_MAP`: `alpha = u_roughness × map` before the specular AA; `TRANSLUCENCY_MAP`: `back ×= map`; inside `SHADOW` and `THICKNESS`, a nested `NORMAL_MAP` block gives the key map's lookups `n_geo` (the `#else` lines are S4's; since §19.6, 2026-11-24, only in `SHADOW`: the thickness lookup takes no normal) |
| Pass | `LookDraw` gains `roughness_map`, `normal_map`, `translucency_map`, `normal_strength`, `normal_green_down`, `map_paths()`, `needs_uvs`, `map_uniforms()`; `LookdevPass.program_key` = S4's 5 values, plus the three map flags only when a map is drawn; `draw(..., maps=False)` binds the triangle UVs even without an albedo map, each loadable map through `GLRenderStore.texture` (mipmapped, repeating) on its unit, unbinds them after the draw |
| Viewport | the UV request follows `LookDraw.needs_uvs`; `_lookdev_programs` adds the map flags for a mesh with UVs (so `prepare_lookdev` compiles them behind the status line); `_render_lookdev` hands `effects.maps` to every skin draw. Eyes untouched |
| Twins | `lookdev_optics.normal_map_tangent`, `cotangent_frame`, `ld_normal_mapped`, `map_roughness` |
| GUI | `lookdev_model`: the effect row „Maps“, `MapRow`s, `load_map`; `lookdev_panel.draw_maps` under „Mehr“ in the material block: per map its file (or why it is not drawn), „Laden …“ (the file browser), „Entfernen“; for the normal map „Normal-Stärke“ (held = preview, release = one step) and „Grün unten (DirectX)“ |
| Probe | `probe_lookdev_room.py`: `EFFECT_ROWS["maps"] = ("lookdev +maps", ("maps",))` against `lookdev`, with three generated 2048² maps (`probe_map_images`; a temporary folder, set in memory) |

Not touched: `LD_COMMON_SRC`, `LD_SHADOW_SRC`, `LD_THICKNESS_SRC`, the depth pass, `eye_shaders.py`, `eye_pass.py`,
`main.py`, `config/keymap.json`, `Mesh`, `ObjectMaterial`, the presets' values.

### 20.2 Where the build differs from §2 / §10, and why

| # | AD | Built | Why |
|---|---|---|---|
| S7-1 | §10 "a 2 × 2 pixel quad across a UV seam gets a wrong frame on the seam's pixels [E]" | no seam error; the frame is constant per triangle | a fragment quad never spans two triangles (GL rasterises quads per primitive, helper pixels extrapolate), so the derivatives of position and UV are the triangle's own. The limit is the other way round: the tangent is per triangle (orthogonalised against the smooth normal), so on a coarse mesh with a strong map a faint facet line can show along a triangle edge where the UV's direction turns. The seam test image is replaced by the GPU parity of the frame and the half-UV plane (§20.3) |
| S7-2 | §2.3 one define per effect | plus `LD_MAP_UV` | the three maps share one UV read; a fourth define keeps "an effect off leaves no text" true for each map |
| S7-3 | §2.3 point 4 the key "depends on the object (whether it has maps)" | 5 values without a map, 8 with one | the S2-1 pattern: every key and test before S7 stays as it was |
| S7-4 | (not stated) | with a normal map the shadow's and the thickness's lookups use the geometric normal | the mapped normal's detail would move the shadow's normal offset and receiver-plane slope per texel (blotches, §16.6); lighting (n·l, the highlight, the backscatter's n·l) uses the mapped normal |
| S7-5 | (not stated) | 128 / 255 is a map's zero (`texel × 255 / 128 − 1`) | 8-bit has no exact 0.5: a flat map (128, 128, 255) must not tilt (`a flat normal map = no change`). Maps that treat 127 as zero tilt by 0.8 % |
| S7-6 | §10 "Panel: … under „Mehr“" | under „Mehr“ in the material block, with the normal map's two values | as the AD; the strength and the DirectX flag are only shown with a normal map |
| S7-7 | (not stated) | PNG / JPEG / BMP up to 4096², a hint above 2048 (`PROVISIONAL`) | the sclera map's header reader (no decoder); ZBrush exports BMP / PNG. 16-bit and TIFF / TGA are refused with the reason. 4096² with mips is 85 MiB per map on a 512 MiB card - the hint says so |
| S7-8 | (not stated) | a preset keeps the maps; „Zurücksetzen“ removes them with the look | a preset carries no maps (like an eye preset keeps its images); reset = no LookDev material at all |
| S7-9 | (not stated) | the texture-unit check runs only when a drawn material has a map | S1's gate "every effect off: nothing probed" (`test_the_shadow_off_draws_m1_and_creates_nothing`) must hold with the maps switch on and no map |
| S7-10 | §2.3 point 5 (compile behind the status line) | a map assigned while the room is open compiles its variant in the next frame (≈ 50 ms on llvmpipe, no status line) | the same as an albedo-source switch today: `prepare_lookdev` covers the room's entry and the effect switches, not material edits. The variant is cached for the session; a scene opened with maps compiles them on entry |

### 20.3 Tests (container, llvmpipe, 2026-11-24)

| # | Test |
|---|---|
| Core | `tests/test_look_maps_format.py` (12): value rules, defaults, exact keys, `"maps": null` refused, v16 round trip on the JSON text, without maps the v15 text again, "maps" below 16 and 17 refused, invalid groups refuse the file, several objects; the five "first unknown version" assertions now say 17 |
| App | `tests/test_look_maps.py` (11): load / replace / remove with Undo / Redo, refusals with the reason, a preset keeps the maps and reset drops them, the normal values preview and commit (not „angepasst“), `with_map` / `with_values` rules, the LookDraw carries only drawable maps and only with UVs, the panel rows, save copies (one copy for one image, relative, the material points at the copy, nothing deleted), load resolves, saved again = no second copy, without maps v15 again, a missing map keeps its path, Duplicate carries them |
| sources | `test_lookdev_shaders.py`: new `PINNED_S4_SKIN_SOURCES_SHA256` (the 4 `shadow + dual_lobe + thickness` variants, taken from `50c69cd` before the change) holds with no map; M1 / S1 / S3 pins unchanged; each map's define and only its text, the UV declared once per albedo case, `n_geo` in the key lookups only with the normal map |
| twins | `test_lookdev_optics.py`: the flat map does not tilt, strength and green, the cotangent frame follows the UV (mirrored UV flips it, degenerate keeps `n`), the roughness map; the `maps` effect and its feature |
| GL | `tests/test_gl_lookdev_maps.py` (9): a flat normal map and white grey maps change no pixel (≤ 1/255), the effect off = no maps; a tilted constant normal map lights the plane as the twin (≤ 2/255), DirectX flips it, strength 0.5 between, 0 = none; a grey roughness map = the material's roughness × 128/255; the translucency map scales the backscatter; a face without UVs reads no map (half-UV plane), no UVs = 5-value keys; units 3 and 9–11 unbound after the frame; `texture_units` stubbed false = the no-map frame with the status line; the check passes on llvmpipe; GPU parity of `ld_cotangent_frame` / `ld_normal_tangent` against the twin over 1,024 random frames (max < 2e-4) |
| headless | effect lists in persistence / room / panel tests gain `maps`; `test_probe_lookdev_room.py` (`lookdev +maps`, the probe's images) |

Runs (GL files each in their own process under xvfb):

| Command | Result |
|---|---|
| `xvfb-run -a python -m pytest tests/test_gl_lookdev_maps.py -q` | 9 passed |
| `… tests/test_gl_lookdev_shadow.py` / `test_gl_lookdev_pass.py` / `test_gl_lookdev_parity.py` / `test_gl_eye_pass.py` | 25 / 13 / 8 / 135 passed |
| `… test_gl_face_data_layout.py` / `test_gl_shading.py` / `test_gl_texture.py` (E1) / `test_gl_gpu_picking.py` / `test_gl_morph_picking.py` (E15) | 16 / 19 / 10 / 37 / 16 passed |
| `… test_gui_imgui_window.py` / `test_gui_lookdev_window.py` (new: the map rows under „Mehr“) | 18 / 2 passed |
| `python -m pytest experiments/lookdev_eye_lab/tests` / `experiments/drag_cost/tests` | 206 / 107 passed |
| `xvfb-run -a python -m pytest tests -q` (a Core slice, §14) | see the follow-up note below |

**Sight check (container):** `Gollum_Head_05`, SubD 1, Creature Skin, the probe's 1024² bump normal map: 18,968 px
change, the bumps follow the UVs smoothly over the whole head, no black (NaN) pixel.

### 20.4 Measurement

Container (llvmpipe, a function check only): `probe_lookdev_room.py --effects maps --draws 3 --surfaces cage` set the
three 2048² probe maps on the head, ran `lookdev` and `lookdev +maps`, `glGetError` 0.

**Reference PC (S7, with S1–S4's open run):** the same single command as §18.4 (`probe_lookdev_room.py`, every built
row). What it decides for S7: `lookdev +maps` against `lookdev` ≤ +1.2 ms for the three maps (§2.5: ≤ +0.4 ms per
map); above it, the levers of §2.5 (a smaller map is the artist's; the effect's on/off).

### 20.5 Practical test S7 (`scenes/Gollum_Head_05.mirai.json`, about 15 minutes)

You need a normal map of Gollum's head in its UVs (ZBrush: *Normal Map* from the subdivided sculpt to the lowest level,
"Tangent", "Flip G" off, export as PNG / BMP), optionally a roughness or cavity map (grey).
Open LookDev, select the head, material **Creature Skin**, view „¾“, SubD 1.
1. **Normal-Map laden:** Material → „Mehr“ → Normal-Map „Laden …“. Erwartet: Poren / Falten aus ZBrush erscheinen im
   Licht, die Silhouette bleibt (es ist nur Shading). Sieht es eingedrückt statt erhaben aus → „Grün unten (DirectX)“.
2. **„Normal-Stärke“** 0 / 1 / 2: 0 = ohne Map, 1 = wie exportiert. Passt 1?
3. **Key drehen:** wandern die Details mit dem Licht, ohne Flecken im Schatten (der Schatten nimmt die Geometrie, nicht
   die Map)? Siehst du feine Kanten entlang der Dreiecke (S7-1)?
4. **Rauheit-Map** (falls vorhanden): dunkle Stellen glänzen schärfer, weiße bleiben beim Material-Wert.
5. **Speichern unter …** in einen neuen Ordner, neu laden: die Maps sind da und liegen in `<Szene>_textures/`.
6. **Effekt „Maps“ aus / an:** aus = das Bild ohne Maps.

Assumptions to correct in one sentence: maps are images in the object's UVs, not painted in Mirai (painted channels
are a later AD-037 phase); OpenGL green-up by default; a preset keeps the maps; at most 4096², PNG / JPEG / BMP.

---

**Addendum 2026-12-06 ([AD-037](AD-037-TEXTURE-PAINT.md) §15, painted channels):** the maps can also be painted in the
Paint Room. A painted roughness / translucency channel replaces the loaded map as a live texture (`LookDraw` map
fields take a path or a `LiveTexture`) and is read with `u_<kind>_map_scale` = 255 / 128 (128 = the material; a loaded
map keeps 1, its white = the material, unchanged). Two painted-only kinds: **specular** (`SPECULAR_MAP`, unit 13, F0 ×
the factor, at most level 1's 0.08) and **relief** (`RELIEF_MAP`, unit 14, a height whose UV gradient tilts the normal
after the normal map, in the same screen-derivative frame; the key's lookups keep the geometric normal,
`LD_GEO_NORMAL`). The „Maps“ effect switches them like the loaded maps. Program key 12 values, 14 only with a painted
specular / relief map. No map = the sources before; the S7 / S5 pins with maps re-taken (the scale uniform).

## 21. Implementation note — S5 built (2026-11-24)

**Kurzfassung (Deutsch):** Die Spiegelung des Studios auf der Haut kommt jetzt aus einem vorgefilterten Umgebungs-Cube
statt aus der analytischen Näherung pro Pixel. Der Inhalt des Cubes **ist** das analytische Studio der Vorlage (keine
HDRI-Dateien, D-L4; Q-P3-4 wie vorgeschlagen): Level 0 ist das scharfe Studio, die rauen Level sind daraus mit GGX
gefiltert (64 Proben, Ecken-Korrektur). Er wird nur neu berechnet, wenn sich der **Inhalt** des Studios ändert (eine
Vorlage); Drehen, Intensität, Belichtung und die Lichter kosten nichts. Wegen des Treiberfehlers deiner Karte (§11.1
Lauf 4/5) wird der Cube auf der GPU gefiltert, zurückgelesen und neu hochgeladen; die Haut liest nur die Kopie. Ein
Vorlagenwechsel zeigt dafür einen Frame lang „LookDev: Umgebung wird vorbereitet …“. Mit „Doppel-Glanz“ liest die
Spiegelung jetzt auch zwei Anteile (P3-0 Lauf 5: billiger als ein analytischer). Die Augen bleiben beim analytischen
Studio. Neuer Schalter „Umgebungs-Cube“ (Standard an, braucht ein Cube-Ziel). Cube aus = S7, Zeichen für Zeichen.
**Sichtbar ändert sich wenig** (wie §8 sagt): am Gollum-Kopf nur einzelne Pixel an der Silhouette (≤ 7/255); auf einer
glänzenden Kugel im Mittel < 1/255, höchstens 20/255 bei Dramatic und Rauheit 0,25. Der Gewinn ist die richtige
Filterung bei mittlerer bis hoher Rauheit, weniger GPU-Zeit pro Pixel und die Grundlage für andere Umgebungen.

### 21.1 What is built

| Layer | Built |
|---|---|
| Effects / features | `LookdevEffects.cube` (default on; the fifth field, before `maps`, in the AD's slice order - persistence is by name); `EFFECT_FEATURE["cube"] = "cube_rgba16f"`, `EFFECT_LABEL` „Umgebungs-Cube“; `lookdev_features._cube_rgba16f` (the production size and levels, every face of every level attached in turn: complete, `glGetError` 0), status line „LookDev: Umgebungs-Cube aus – Cube-Ziel nicht verfügbar“ |
| Shaders | `CUBE_UNIT = 8`, `CUBE_SIZE = 128`, `CUBE_LEVELS = 7` (128² … 2²), `CUBE_SAMPLES = 64` (`PROVISIONAL`); `LD_CUBE_SRC` (`u_ld_env_cube`, `ld_env_cube(r, roughness)`: `u_ld_env_intensity × textureLod(cube, u_ld_env_rot × r, clamp(roughness) × 6)`), appended last only with the effect; `CUBE_PREFILTER_SRC` + `cube_prefilter_sources()` (the full-screen triangle; `LD_BRDF_SRC + LD_COMMON_SRC`, so the content is `ld_studio` itself; level 0 one sample, the rest GGX importance sampling, Hammersley, N = V = R, N·L-weighted; the corner fix); `skin_sources(..., cube_env)` refuses it without `env_spec` |
| Body block (1) | inside `ENV_SPEC`: `#ifdef CUBE_ENV` - `ld_env_cube` at `rough`, with a nested `DUAL_LOBE` the mix of two lookups at `rough × 1.3` / `× 0.75` (0.15 / 0.85, the lights' values) - `#else` the analytic line, character for character |
| Cube | `viewport/lookdev_cube.py`: `EnvCube.update(studio)` (prefilter only when `holds(studio)` is false: the `Studio` content, the SH9 key; renders every face of every level into a scratch RGBA16F cube through its own FBO, reads the chain back with `glGetTexImage` and uploads it into a fresh cube, deletes the scratch cube and the FBO (superseded by §28: a 2D RGBA16F target and `glReadPixels`); saves / restores FBOs, viewport, program, VAO, caps, depth mask, the active unit and unit 8's cube); `prefilters`, `last_ms`, `bind` / `unbind`, `read_back(level)` (test hook), `release()` |
| Pass | `LookdevPass.env_cube()` (created on first use, released in `release()`); `program_key(..., cube_env)`: 9 values with the cube (S4's 5, the three map flags, `CUBE_ENV`), else 5 or 8 as before; `draw(..., cube=None)` binds the cube on unit 8 and enables `GL_TEXTURE_CUBE_MAP_SEAMLESS` only around the draw (restored to what it was) |
| Viewport | `set_lookdev_effects(effects, studio=None)`: the studio content the next frame's cube shows; `_lookdev_programs` adds the cube flag; `lookdev_prepare_needed` is also true when a cube program is drawn and the cube does not hold the wanted content (`lookdev_cube_needed`), `prepare_lookdev` prefilters it; `_render_lookdev` brings the cube up to date before the background when a skin LookDraw is drawn and hands it to every skin draw. Eyes untouched |
| App | `_set_lookdev_studio_state` (every studio change: a preset, a setter, a loaded `view.lookdev`): with the room open and a prefilter due it takes the I-10 path - the frame before stays, status „LookDev: Umgebung wird vorbereitet …“, then `_prepare_lookdev_step` prefilters and switches („… (Umgebung in x s vorbereitet)“); rotation, intensity, exposure and the lights never wait |
| Twins | `lookdev_optics.cube_face_direction`, `cube_texel_directions` (with the corner fix), `radical_inverse`, `cube_level_roughness`, `cube_lod`, `prefilter_ggx` |
| GUI | `lookdev_model`: the effect row „Umgebungs-Cube“ with its hint; the „Doppel-Glanz“ hint says the reflection takes two lobes with the cube |
| Probe | `probe_lookdev_room.py`: `EFFECT_ROWS["cube"] = ("lookdev +cube", ("cube",))` against `lookdev`; `cube_rows`: per studio preset the build's wall ms (`EnvCube.last_ms`) and the frame after the preparation |

Not touched: `src/core/`, `serialization.py`, `LD_COMMON_SRC` (the eye's LOOKDEV pin), the other P3 library strings,
`eye_shaders.py`, `eye_pass.py`, `KeyShadow`, `main.py`, `config/keymap.json` (no keys), SH9 (the diffuse environment).

### 21.2 Where the build differs from §2 / §8, and why

| # | AD | Built | Why |
|---|---|---|---|
| S5-1 | §8 "prefilter … inside the frame, with no status line" | GPU prefilter, then read back and upload; a preset switch behind the status line of §2.1 | §11.1 run 4 / 5 (the reference PC's defect with sampling an FBO-rendered float cube; the copy costs 17–24 ms there). Applied on every card: checks are by function, never by GPU name (§2.2); `test_the_copied_cube_samples_over_many_frames` is the gate |
| S5-2 | §8 test "level 0 vs `ld_studio` within 1e-3 relative" | within one RGBA16F step (2⁻¹⁰) + 2e-4 | 1e-3 is the format's own limit: a half float's step is 9.8e-4 relative just above a power of two, and Mesa rounds the store toward zero. llvmpipe: 1.14e-3 at values just above 1.0 (≈ 1.15 steps), everywhere else below 1e-3; LD-0 (c) on the reference PC 6e-4 |
| S5-3 | §6 / §11.1 run 5 "S3 uses the second lobe on the environment too once S5 is in" | built: with `DUAL_LOBE` and `CUBE_ENV` two lookups; the analytic studio keeps one lobe | as run 5 decided (`cube dual env` cheaper than one analytic lobe) |
| S5-4 | §2.3 point 4 (the key's defines in a fixed order) | 9 values only with the cube (`key + maps + (True,)`), 5 / 8 as before without it | the S2-1 / S7-3 pattern: every key and test before S5 stays as it was |
| S5-5 | §8 "When: on a change of the studio's content" | also only when a skin LookDraw is drawn | an eyes-only or Reference-only frame needs no cube; the gate "every effect off: nothing created" holds |
| S5-6 | §8 "`update(studio)` … about 12 ms … inside the frame" | the frame builds it only if the room did not (a viewport without the app, a test); the app prefilters in `prepare_lookdev` | the I-10 path of §2.1 is the app's; the frame keeps a correct fallback |

**What changes in the picture** (container, llvmpipe): a glossy sphere (`GLOSSY`-like, F0 0.08) per preset and roughness
0.25 / 0.45 / 0.7 against the analytic studio - mean 0.4–0.8/255 over the lit pixels, p99 1–8/255, max 2–20/255 (the
largest at Dramatic, r 0.25: the softbox's edge, sharper in the cube's level 1 than in the analytic fit's widened
edge). `Gollum_Head_05`, SubD 1, Creature Skin, all other effects on, framed ¾ at 1024 × 768: Portrait 6 px > 2/255
(max 3), Dramatic 7 px (max 7), Soft Studio 0 px - all at the silhouette, where the Fresnel term lifts the reflection.
The eyes are unchanged.

### 21.3 Tests (container, llvmpipe, 2026-11-24)

| # | Test |
|---|---|
| sources | `test_lookdev_shaders.py`: new `PINNED_S7_SKIN_SOURCES_SHA256` (the 4 variants with every effect before S5 and all three maps, taken from `eb4c817` before the change); `test_the_cube_off_keeps_the_m1_to_s7_sources` (every pin with `cube_env=False`); `test_the_cube_variant_reads_the_cube_instead_of_the_analytic_studio` (define and library once, the library last, `ld_env_cube` in its block, twice with the dual lobe, refused without `ENV_SPEC`, nothing left with it off, `LD_COMMON_SRC` without a cube); `test_the_prefilter_program_is_the_studio_library_and_the_prefilter` |
| twins | `test_lookdev_optics.py`: the GL cube table and the corner fix (the three faces of a corner share its direction), `radical_inverse` / `cube_lod`, `prefilter_ggx` (one sample = the studio, a constant studio stays constant, a rough level is smoother); the `cube` effect, its feature and reason |
| GL (`tests/test_gl_lookdev_cube.py`, 13) | level 0 vs `ld_studio` (S5-2); the corner spread 0 at all 7 levels; levels 1–6 vs `prefilter_ggx` at 24 texels each (≤ 2 %; measured ≤ 9.6e-4); `ld_env_cube` at texel centres and the level's roughness = the texel × intensity with the studio turned 33° (the `textureLod` read-back); prefiltered only on a content change (rotation, intensity, exposure, a light, the camera +0, a preset +1, back +1, the capture's second draw +0); 30 frames of the copied cube identical, no GL error; cube off = the program of S7's call, pixel for pixel, nothing on unit 8, on stays close; the dual lobe reads it twice (9-value key, the picture changes); seamless and unit 8 as found (off and on before the frame); `prepare_lookdev` prefilters the wanted studio and the frame before keeps the old content; `cube_rgba16f` stubbed false = the cube-off frame, no cube, the status line once; the check passes on llvmpipe; in the app a preset switch waits one frame with „LookDev: Umgebung wird vorbereitet …“, then prefilters once, rotation / a light do not wait, the effect off compiles behind the status line and a preset switch then waits for nothing |
| updated | the effect lists in persistence / room / panel / probe tests gain `cube`; tests that compare against a program or twin before S5 (`test_gl_lookdev_shadow.py`: `OFF`, the S1 / S3 / S4 comparisons; `test_gl_lookdev_maps.py`: `MAPS_ONLY`) switch the cube off, as S3-4 did for E7. **Pre-existing, fixed here:** `test_lookdev_room.py::test_set_lookdev_effect_is_view_state_and_a_preset_keeps_the_effects` failed since S7 (its reasons dict lacked `maps`) |

Runs (GL files each in their own process under xvfb):

| Command | Result |
|---|---|
| `xvfb-run -a python -m pytest tests/test_gl_lookdev_cube.py -q` | 13 passed |
| `… tests/test_gl_lookdev_shadow.py` / `test_gl_lookdev_pass.py` / `test_gl_lookdev_parity.py` / `test_gl_lookdev_maps.py` | 25 / 13 / 8 / 9 passed |
| `… tests/test_gl_eye_pass.py` | 135 passed (unchanged; the eye pins green) |
| `python -m pytest tests/test_lookdev_shaders.py tests/test_lookdev_optics.py tests/test_lookdev_persistence.py tests/test_lookdev_room.py tests/test_gui_lookdev_model.py experiments/drag_cost/tests/test_probe_lookdev_room.py -q` | all passed |
| `… test_gl_face_data_layout.py` / `test_gl_shading.py` / `test_gl_texture.py` (E1) / `test_gl_gpu_picking.py` / `test_gl_morph_picking.py` (E15) | 16 / 19 / 10 / 41 / 16 passed |
| `… test_gui_imgui_window.py` / `test_gui_lookdev_window.py` | 18 / 2 passed (the maps window test now accepts the 9-value key with the cube) |
| `xvfb-run -a python -m pytest tests -k "lookdev or look or view_state or main_wiring" -q` | 492 passed |
| `python -m pytest experiments/drag_cost/tests` / `xvfb-run -a … experiments/lookdev_eye_lab/tests` | 107 / 206 passed |

Not run: the full `tests/` (S5 touches no `src/core/`, §14).

### 21.4 Measurement

Container (llvmpipe, a function check only): `probe_lookdev_room.py --effects cube --draws 3 --surfaces cage` ran
`lookdev`, `lookdev +cube` and the four `cube prefilter` rows (each `prefilters +1`, the build 49–65 ms wall on
llvmpipe) with `glGetError` 0.

**Reference PC (S5, with S1–S4's and S7's open run):** the same single command as §18.4 (`probe_lookdev_room.py`, every
built row). What it decides for S5:
- `lookdev +cube` against `lookdev` ≤ +0.3 ms (§2.5; P3-0 run 5 measured −0.4 / −0.6 ms, cheaper);
- `cube prefilter` ≤ about 40 ms wall per preset switch (run 5: 12 ms prefilter + 17–24 ms copy) - one frame's hitch
  behind the status line. Above it, the lever is the cube's size (a constant; LD-3's knob later).

### 21.5 Practical test S5 (`scenes/Gollum_Head_05.mirai.json`, about 5 minutes)

Open LookDev, SubD 1, material **Creature Skin**, then **Wet Skin**, view „¾“.
1. **„Umgebungs-Cube“ an / aus** (Block „Effekte“): Erwartet: kaum ein Unterschied, höchstens an der Silhouette und in
   den Glanzlichtern der Studio-Lichtflächen. Fällt dir etwas auf, das schlechter wirkt?
2. **Vorlage wechseln** (Portrait → Dramatic → Soft Studio): Erwartet: ein Frame mit „LookDev: Umgebung wird vorbereitet
   …“, dann das neue Studio; kein spürbares Stocken über diesen einen Frame hinaus.
3. **Studio drehen, Intensität, Lichter:** Erwartet: flüssig, keine Statuszeile (der Cube wird nicht neu gerechnet).
4. **Wet Skin, „Doppel-Glanz“ an / aus:** die Spiegelung der Lichtflächen hat mit Doppel-Glanz einen weicheren Saum.

Assumptions to correct in one sentence: the cube is on by default; its content is the preset's analytic studio (no
HDRI, Q-P3-4: an `.hdr` import of your own files is a separate item on your word); the eyes keep the analytic studio;
the size is fixed (128², LD-3's knob later).

---

## 22. Implementation note — S6 built (2026-11-24)

**Decision:** Manu, 2026-11-24, on LD-D8 (Q-P3-1): „A, Regionen wie vorgeschlagen“ - face regions at the object
(`core.RegionLook`, `SceneObject.look_regions`, ≤ 4 entries, the later one wins on overlap, by region name, a rename
carries the entry, a missing region is ignored). This is the go for the Core field (§12 point 5); the CORE_V1_FREEZE
§7.1 entry is in this commit.

**Kurzfassung (Deutsch):** Ein Objekt kann jetzt für bis zu **vier Regionen** (Polygroups) eigene LookDev-Materialien
tragen, z. B. Mundinneres oder eine feuchte Lippenlinie - am selben Kopf, der gepost, gemorpht und unterteilt wird. Im
Panel wählst du im Block Material unter **„Bereich“** „Ganzes Objekt“ oder eine Region; Vorlage, Werte und
„Zurücksetzen“ wirken dann auf die Region (je ein Undo-Schritt). Eine Region ohne eigenes Material zeigt das des
Objekts; Vorlage oder ein Wert legen ihr Material an (es startet mit dem, was sie gerade zeigt). Überlappen sich
Regionen, gewinnt die **untere** in der Liste („nach oben / nach unten“). Die Maps bleiben die des ganzen Objekts (eine
UV-Belegung), sie wirken auch auf die Regionen. Umbenennen einer Region (Ctrl+Alt+N) nimmt ihr Material im selben
Undo-Schritt mit; eine gelöschte Region behält ihren Eintrag („Region fehlt“) und wird nicht gezeichnet. Neuer
Effekt-Schalter **„Region-Materialien“** (Standard an); aus = ein Material je Objekt, Zeichen für Zeichen wie S5.
Szenenformat **v17**, nur mit Region-Materialien (sonst bleibt die Datei wie vorher). Auf der SubD-Fläche folgen die
Regionen den Käfig-Faces (`face_parent`).

### 22.1 What is built

| Layer | Built |
|---|---|
| Core | `core.RegionLook(region, look)` (frozen; a non-empty region name and a `LookMaterial`; exact dict keys); `LOOK_REGIONS_MAX = 4`; `SceneObject.look_regions: tuple[RegionLook, ...] = ()` as a property whose setter refuses anything but a tuple of `RegionLook`, more than four or a repeated name; `serialization.LOOK_REGIONS_FORMAT_VERSION = 17` by content (`"look_regions"`, a non-empty list; absent = none), reads 2–17, `"look_regions"` below 17 or an empty list refuses the file; CORE_V1_FREEZE §7.1 entry |
| App | `lookdev_material.region_material` (no maps), `with_region` (set in place / add last / remove; a fifth refused with „höchstens 4 Region-Materialien je Objekt“), `moved_region`, `renamed_region`; `LookdevRoom.area` (the „Bereich“, view state, a scene load sets it back), `committed_area`, `area_material`, `drawn_regions` (the held preview of a region in its place), `look_draw` with the drawn regions and their faces; `Application.lookdev_area`, `lookdev_area_choices` (the targets' regions in mesh order, then entries whose region is gone), `set_lookdev_area`, `move_lookdev_region`; `set_lookdev_material`, `set_lookdev_material_values`, `preview_lookdev_material_values` and `reset_lookdev_material` act on the area (one Undo step: `ObjectLookCommand(..., field="look_regions")`, `ObjectsController.commit_looks(..., field=)`); the region rename (`REGION_NAME`) carries the edit object's entry as the mesh transaction's companion (one step); Duplicate, mirror copy, Detach, the scene import and the morph target's view copy `look_regions` with `look`; the highlight signature holds `look_regions` and, for an object with entries, its mesh's `face_regions` (a region edited in the room is redrawn) |
| Effects / features | `LookdevEffects.regions` (default on; before `maps`, the AD's slice order - persistence is by name); `EFFECT_FEATURE["regions"] = "texture_units"`, label „Region-Materialien“; `texture_units` now checks `GL_MAX_TEXTURE_IMAGE_UNITS` ≥ 13 (unit 12) and runs only when a drawn LookDraw has a map or a region; status line „LookDev: Maps und Region-Materialien aus – zu wenige Textureinheiten“ |
| Shaders | `REGION_UNIT = 12`, `REGION_SLOTS = 5` (the object's material and four regions); define `REGIONS` (last in the define order): `u_triangle_material` (an R32F buffer), the slot arrays `u_slot_base_color`, `u_slot_albedo`, `u_slot_roughness`, `u_slot_fresnel`, `u_slot_wrap`, `u_slot_backscatter`, `u_slot_backscatter_color`; the material values become globals named like the uniforms of the variant without regions (`#else` keeps those uniform lines), filled at the start of `main` from the triangle's slot (`texelFetch(u_triangle_material, gl_PrimitiveID)`, a slot outside 0–4 = slot 0); the albedo map reads only where the slot says so (`ld_slot_albedo`); no library string, `LD_COMMON_SRC` untouched |
| Buffers | `RenderMesh.set_triangle_material_slots({FaceId: slot})` → `triangle_materials` (one float per triangle slot), allocated on the first non-empty map, freed on an empty one, rewritten only for changed faces, carried through full rebuilds and topology patches like the UVs; `GLRenderStore.declare_triangle_materials` / `bind_triangle_materials(unit)` - a pass buffer stored like face data but never uploaded or bound by the Worklight draw (`_pass_buffers`) |
| Pass | `LookDraw.regions` (LookDraws of the region materials, their maps ignored) and `region_faces` (the FaceIds per slot); `albedo_source(regions)`, `slot_uniforms()`; `LookdevPass.program_key(..., regions)`: 10 values with regions (the 8 of S7 + the cube flag + `REGIONS`), every key without them as before; `draw(..., regions=False)` binds the slots on unit 12 and unbinds them after the draw |
| Viewport | `_sync_material_slots(rm, look, on)` per drawn skin RenderMesh before the background: the slots by FaceId (`lookdev_optics.face_material_slots`, the later region wins) on the object's mesh and the ID-identical posed / morphed surfaces, through the provider's `surface_face_values` (`face_parent`) on a SubD surface; cached per RenderMesh (`WeakKeyDictionary`) by the regions, the mesh and the provider's `hidden_key`, so the SubD mapping runs only on a change; effect off or no regions: freed; `set_object_entry` / `set_edit_look` free the slots of a key whose LookDraw has no regions (closing the room frees everything); `_lookdev_programs` adds the regions flag; `_lookdev_cube_studio` reads the cube flag of 9- and 10-value keys |
| SubD | `SubdSurfaceProvider.surface_face_values` (generalised from `surface_face_tints`, which now calls it), `SurfaceChain.surface_face_values` |
| Twins | `lookdev_optics.face_material_slots` (the slot each face draws) and `region_slot` (the shader's pick and clamp) |
| GUI | `lookdev_model`: `AreaRow`, `MaterialRow.area` / `areas`, `area_label`, the effect row „Region-Materialien“; `lookdev_panel.draw_area`: the combo „Bereich“ (Ganzes Objekt / regions with „eigenes Material“ / „Region fehlt“), „nach oben“ / „nach unten“ for a region with its own material; the map rows only in „Ganzes Objekt“; „Zurücksetzen“'s tooltip per area |
| Probe | `probe_lookdev_room.py`: `EFFECT_ROWS["regions"] = ("lookdev +regions", ("regions",))` against `lookdev`; `probe_region` names the edit object's first polygroup „Mouth“ and gives it „Mundinneres“ (in memory, one Undo step) |

Not touched: `Mesh` and its `face_regions`, `LookMaterial`, `LookMaps`, `LD_COMMON_SRC` and every P3 library string,
`eye_shaders.py`, `eye_pass.py`, `KeyShadow`, `EnvCube`, `main.py`, `config/keymap.json` (no keys), the Worklight region
tint (E1), the presets' values.

### 22.2 Where the build differs from §2 / §9, and why

| # | AD | Built | Why |
|---|---|---|---|
| S6-1 | §9 "Format v16 by content" | v17 | S7 took v16 (§3, re-order 2026-11-24) |
| S6-2 | §9 hand-over `Viewport.set_face_material_slots(key, slots)` | the LookDraw carries the regions and their faces (`regions`, `region_faces`); the viewport derives each drawn RenderMesh's slots | one channel with the look: the slots can never belong to another material than the one drawn; the faces are the region's own frozensets, so comparing a LookDraw stays an identity check while nothing changed |
| S6-3 | §9 "`u_region_look[4]` uniform arrays of the `LookDraw` values" | slot arrays of 5 (slot 0 = the object's material), the body's values as globals of the uniforms' names | the body reads the same names in both variants, so regions off leaves the S5 text (the `#else` keeps the uniform lines) and no body line changes but the albedo test |
| S6-4 | §9 "each region may have its own albedo source, colour or the shared map" | built as said; **maps** stay the object's: a region's material carries no maps (`region_material`), the object's roughness / normal / translucency maps act on every slot with the slot's values | one UV layout, one set of map units; the panel shows the map rows only in „Ganzes Objekt“. A region's own maps would need more units - on Manu's word |
| S6-5 | §2.2 `texture_units` for S6 and S7 | one check, ≥ 13, for both; the status line names both | unit 12 is the highest the skin binds; GL 3.3 guarantees 16 |
| S6-6 | §2.3 point 4 (the key depends on the object) | 10 values only with regions (`key + maps + (cube, True)`) | the S2-1 / S7-3 / S5-4 pattern: every key and test before S6 stays as it was |
| S6-7 | (not stated) | the F0 array is `u_slot_fresnel` | pyglet cuts an array uniform's trailing digit (`u_slot_f0[0]` became `u_slot_f`, F0 stayed 0: 2–4/255 off); a test now asserts no slot array name ends in a digit |
| S6-8 | §9 "Panel: Bereich" | a new region entry starts from what the region shows (the object's material without maps) and goes last; a preset in a region keeps no maps | the first edit must not jump; last = it wins on overlap, as the AD's order rule |
| S6-9 | §9 "Region fehlt" | a deleted region keeps its entry (shown as missing, not drawn); „Zurücksetzen“ in its area removes it; „Zurücksetzen“ in „Ganzes Objekt“ keeps the region entries | the AD's "a region that no longer exists is ignored"; an Undo of the delete brings it back drawn |
| S6-10 | §9 "a rename of a region carries its entry in the same Undo step" | built for the region commands (`Ctrl+Alt+N`, the edit object's mesh); the panel's „Bereich“ follows the rename | the only rename path in the app; after an Undo of the rename the „Bereich“ keeps the new name (shown as „Region fehlt“) until another is picked; the entry itself is back under the old name |
| S6-11 | (not stated) | a slot outside 0–4 draws the object's material | a stale value can never index past the arrays (twin `region_slot`) |

### 22.3 Tests (container, llvmpipe, 2026-11-24)

| # | Test |
|---|---|
| Core | `tests/test_look_regions_format.py` (29): value rules, ≤ 4 and unique names, the order kept, a refused value changes nothing, exact dict keys, a region's look may carry maps (data), without regions the v16 / v15 text and version, v17 round trip on the JSON text, several objects, "look_regions" below 17 and 18 refused, nine invalid groups refuse the file; the six "first unknown version" assertions now say 18 |
| App | `tests/test_look_regions.py` (12): the area is view state and offers the regions; a preset / values / preview / reset in a region are one step on its entry (Undo / Redo), the object's material stays; new entries go last, four is the limit (refused with the reason, nothing changes), the order moves as one step; the LookDraw carries the drawn regions in order and skips a missing one, the panel says „Region fehlt“; the viewport gets the regions only while the room draws; a rename carries the entry in the same Undo step (Undo / Redo), without an entry it is a mesh step only; the `lookdev_material` helpers; Duplicate, mirror copy and Detach carry the entries; save / load (v17, without regions v15), the area is not saved |
| sources | `test_lookdev_shaders.py`: new `PINNED_S5_SKIN_SOURCES_SHA256` (the 4 variants with every effect before S6, all three maps and the cube where it can be, taken from `dc4fe82` before the change); `test_the_regions_off_keep_the_m1_to_s5_sources` (every pin with `regions=False`); `test_the_regions_variant_picks_the_material_per_triangle` (the define once, the slot read before anything else, the globals, the albedo test, no text with it off, no slot array name ending in a digit) |
| twins | `test_lookdev_optics.py`: `face_material_slots` (later wins, limited to the drawn faces), `region_slot` (rounding, the clamp); the `regions` effect, its feature and reason |
| GL | `tests/test_gl_lookdev_regions.py` (9): two overlapping regions draw three materials on the **cage** and the **SubD 1** surface (each lit pixel one of the three references within 1/255, the quarter areas, the later region wins the overlap, swapped order swaps it), a region with the object's own material = the object's frame pixel for pixel; effect off = the one-material frame pixel for pixel, slots freed, no 10-value program; a stale slot 7 = the object's material; each slot's albedo source (the object textured with a coloured region, and the other way round); units 3 and 12 unbound, unit 0 active; `texture_units` stubbed false = the one-material frame with the status line, nothing probed before a region is drawn; the Worklight keeps no slot buffer (cage and SubD surface); `prepare_lookdev` compiles the regions program |
| updated | the effect lists in persistence / room / panel / probe tests gain `regions`; `test_lookdev_optics.py` and `test_gl_lookdev_maps.py` the new status line; tests that mean "every effect off" or a state before S6 (`test_gl_lookdev_shadow.py` `OFF`, `test_gl_lookdev_cube.py` `CUBE_ONLY`, `test_gl_lookdev_maps.py` `MAPS_ONLY`) say `regions=False`; `experiments/drag_cost/tests/test_probe_lookdev_room.py` (`lookdev +regions`, `probe_region`) |

Runs (GL files each in their own process under xvfb):

| Command | Result |
|---|---|
| `xvfb-run -a python -m pytest tests/test_gl_lookdev_regions.py -q` | 9 passed |
| `… tests/test_gl_lookdev_shadow.py` / `test_gl_lookdev_pass.py` / `test_gl_lookdev_parity.py` / `test_gl_lookdev_maps.py` / `test_gl_lookdev_cube.py` | 25 / 13 / 8 / 9 / 13 passed |
| `… tests/test_gl_eye_pass.py` | 135 passed (unchanged; the eye pins green) |
| `… test_gl_face_data_layout.py` / `test_gl_shading.py` / `test_gl_texture.py` (E1) / `test_gl_region_tint.py` (the Worklight region tint) / `test_gl_gpu_picking.py` / `test_gl_morph_picking.py` (E15) | 16 / 19 / 10 / 3 / 41 / 16 passed |
| `… test_gui_imgui_window.py` / `test_gui_lookdev_window.py` | 18 / 2 passed |
| `xvfb-run -a python -m pytest experiments/lookdev_eye_lab/tests experiments/drag_cost/tests -q` | 314 passed (206 + 108) |
| `xvfb-run -a python -m pytest tests -q` (a Core slice, §14) | 8112 passed, 8 skipped, 3 failed - all pre-existing, failing the same on `dc4fe82` without S6: `test_scene_menu_local_tmp.py::test_probe_menu_wiring` (known) and `test_interaction_scenarios.py::test_box_paint_and_lasso_select_and_esc_cancels_a_box` with its `test_interaction_structure.py::test_iv_can_run_is_pure[...]` twin (Paint box select: 6 vertices instead of 5) |

**Sight check (container):** `Gollum_Head_05`, framed ¾, Creature Skin on the head, effects as default. The head's
`Group 4` and `Group 8` (the lip area) given „Zähne“ as region materials: 12,745 px change on the cage and 10,518 on
SubD 1 (max 42/255), the region's edge follows the control faces on the SubD surface, no black pixel. `Group 2` (68
faces, the probe's „Mouth“) lies inside the closed mouth: 0 px change in this view.

### 22.4 Measurement

Container (llvmpipe, a function check only): `probe_lookdev_room.py --effects regions --draws 3 --surfaces cage` named
`Group 2` „Mouth“ (68 faces) with „Mundinneres“, ran `lookdev` and `lookdev +regions`, `glGetError` 0.

**Reference PC (S6, with S1–S5's and S7's open run):** the same single command as §18.4 (`probe_lookdev_room.py`, every
built row). What it decides for S6: `lookdev +regions` against `lookdev` ≤ +0.3 ms (§2.5). The slot upload is an event
cost (a region or topology change), not per frame. Above it, the lever is the effect's on/off.

### 22.5 Practical test S6 (`scenes/Gollum_Head_05.mirai.json`, about 10 minutes)

The head has only unnamed polygroups (`Group 2` / `Group 4` / `Group 8`, V22). A region for the mouth:
- **Mund-Region anlegen:** Face-Modus (`3`), die Faces des Mundinneren wählen, **Ctrl+G** (neue Gruppe „Group N“).
  Optional **Ctrl+Alt+N** gibt ihr einen Namen aus der Liste (Brow, Upper Lip, Lower Lip, Eyelids, Jaw; nochmal = der
  nächste). Eine vorhandene Gruppe geht auch: **Shift+G** wechselt die aktive Gruppe, **Alt+G** wählt ihre Faces.

Then open LookDev, select the head, material **Creature Skin**, SubD 1, view „¾“.
1. **Bereich wählen:** Material → „Bereich“ → deine Mund-Region. Erwartet: die Werte zeigen zuerst das Material des
   Objekts. Vorlage **Mundinneres** wählen: nur die Region ändert sich (der Mund geöffnet oder von unten ansehen).
2. **Werte:** Rauheit / Glanz / Farbe in der Region - je ein Undo-Schritt, das Objekt bleibt.
3. **Zweite Region** (z. B. die Lippenlinie, **Wet Skin**), überlappend mit der ersten: „nach oben / nach unten“ ändert,
   welche gewinnt (die untere).
4. **Umbenennen** (Ctrl+Alt+N im Face-Modus): das Material bleibt an der Region; Ctrl+Z nimmt beides zurück.
5. **Effekt „Region-Materialien“ aus / an:** aus = ein Material für den ganzen Kopf.
6. **Speichern, neu laden:** die Region-Materialien sind da („Bereich“ startet wieder bei „Ganzes Objekt“).
7. **Grenze bei SubD:** folgt die Grenze den Käfig-Faces sauber, oder stört die harte Kante an der Lippe?

Assumptions to correct in one sentence: a region's material has no maps of its own (the object's maps act on it);
the later region wins on overlap; at most four per object; the „Bereich“ is not saved; a deleted region keeps its
material until you reset it (shown as „Region fehlt“); the region edge is hard (one material per face, no blend).

---

## 23. Implementation note — S8 „Weiches Licht“ built (2026-11-24)

**Decision:** Manu, 2026-11-24: Verfahren B bauen, als neuer P3-Effekt vor LD-3, wie in der Bewertung §9 vorgeschlagen
([LOOKDEV_DIFFUSE_AREA_LIGHT_TERMINATOR_ASSESSMENT_2026-11-24](../research/LOOKDEV_DIFFUSE_AREA_LIGHT_TERMINATOR_ASSESSMENT_2026-11-24.md),
prototype `experiments/lookdev_diffuse_area/`, reference-PC run
[RESULTS_REFERENCE_PC_2026-11-24](../../experiments/lookdev_diffuse_area/RESULTS_REFERENCE_PC_2026-11-24.md)). S8 is
a slice after the seven of §3, not part of the original AD: the assessment found a missing piece of the light model
(the diffuse term treated every studio light as a point light; `StudioLight.size` reached only the highlight and the
shadow map), and Manu placed its fix in P3, before LD-3, so LD-3 designs its knobs with the size's meaning settled.

**Kurzfassung (Deutsch):** Neuer Effekt-Schalter **„Weiches Licht“** im Block „Effekte“ (Standard **aus**, bis zu
deinem Praxistest). An: Die „Weichheit“ jedes Lichts (Key, Fill, Rim) macht jetzt auch den **diffusen Übergang ins
Dunkle** weicher, wie unter einer Softbox, nicht nur Glanz und Schattenkante. Die Weichheit wird dafür als Winkelradius
der Lichtquelle gelesen: sin σ = Weichheit × sin 40° (bei 1 also 40°, bei 0.25 etwa 9°; `PROVISIONAL`). Auf der
Lichtseite ändert sich nichts, nur ein Band um den Terminator wird heller und läuft weich aus; bei Weichheit 0 ist das
Bild wie vorher. Glanz, Schatten, Presets, gespeicherte Lichtwerte und das Szenenformat bleiben unverändert. Das Auge
bleibt wie es ist. Kosten: reine Rechenarbeit, keine Textur, keine Uniform; auf dem Referenz-PC gemessen 0.13–0.45 ms
bei 1024 × 768 (Prototyp, §23.4).

### 23.1 What is built

| Layer | Built |
|---|---|
| Shaders | `lookdev_shaders.AREA_SIN_MAX = sin 40°` (`PROVISIONAL`), `AREA_SIN_MIN = 1e-4`; new skin library string `LD_AREA_SRC`, appended right after `LD_COMMON_SRC` only with the define `AREA_DIFFUSE` (last in the define order): `ld_area_wrap(ndl, w, size)` - the sphere light's irradiance as the C1 horizon spline: x = n·l + w, s = max(size × `LD_AREA_SIN_MAX`, 1e-4), (max(x + s, 0))² / 4s below x = s and x above it (`mix` / `step`, no branch), then / (1 + w) - and `ld_diffuse_area(n, wrap)`, `ld_diffuse` with it, each light with its own `u_ld_light_size[i]`. `SKIN_BODY`: one `#ifdef AREA_DIFFUSE` block in each `DUAL_LOBE` branch (`ld_diffuse_area(n, u_wrap)` for `ld_diffuse(n, u_wrap)`) and one in each `SHADOW` statement (the key's wrap term `ld_area_wrap(ndl, u_wrap, u_ld_light_size[0])` for `ld_wrap(ndl, u_wrap)`, under `vis_wrap` as the wrap - the assessment's rule „lifted“, §6.2); `skin_sources(..., area_diffuse=False)`. No new uniform, no texture unit; `LD_COMMON_SRC` (the eye's pin) and `SKIN_EFFECTS` unchanged |
| Twins | `lookdev_optics.ld_area_wrap`, `ld_diffuse_area`, `ld_key_shadowed(..., area=True)` |
| Effects | `LookdevEffects.area_diffuse` (default **off**, last field; persistence by name, `view.lookdev.effects` read defensively as the others - a file without it keeps the current value); label „Weiches Licht“ (`EFFECT_LABEL`, `lookdev_model.EFFECT_LABELS`), hint „„Weichheit“ des Lichts macht auch den Übergang ins Dunkle weicher“; no feature, no dependency |
| Pass / viewport | `LookdevPass.program_key(..., area_diffuse)`: 11 values with it (the 10 of S6 with the cube and regions flags spelled out + `AREA_DIFFUSE`), every key without it as before; `program(...)` / `draw(..., area_diffuse=False)`; `Viewport._lookdev_programs` and `_render_lookdev` pass `effects.area_diffuse` (the cube check reads index 8 as before) |
| GUI | the effect row „Weiches Licht“ (generic: `lookdev_model._effects`, `lookdev_panel`) |
| Probe | `probe_lookdev_room.py`: `EFFECT_ROWS["area_diffuse"] = ("lookdev +area", ("area_diffuse",))` against `lookdev` |
| Experiment | `run_compare.py --production`: production with the effect on / off against B / A (the image check below) |

Not touched: `LD_COMMON_SRC` and the eye shaders (`lit()` keeps `ld_diffuse`), the presets and `StudioLight` values,
the scene format, `ld_lobe` (the highlight's mapping of the size), `shadow_resolution` (the map's), `SHADOW_WRAP_LIFT`
and the §16.7 lookup, the Worklight, LD-3, `config/keymap.json` (no keys).

### 23.2 Where the build differs from the assessment §9, and why

| # | Assessment §9 | Built | Why |
|---|---|---|---|
| S8-1 | `const float LD_AREA_SIN_MAX = 0.6427876;` | the Python value's `repr` (`AREA_SIN_MAX`), and `LD_AREA_SIN_MIN` for the 1e-4 | one source for shader and twin (the S1 / S3 pattern of `{CONSTANT!r}`) |
| S8-2 | §2.1 "a field joins with its slice, default on once the slice is built" | default **off** | Manu's decision (the assessment §9: off until his practical test; Q-S8-1 below) |
| S8-3 | the `SHADOW` block: `ld_wrap(ndl, u_wrap)` → `ld_area_wrap(...)` | the `#ifdef` splits the statement's one line (in both `DUAL_LOBE` statements), so with the effect off the statements are S7's text | a whole duplicated statement would be four copies to keep in step; a directive inside an expression is plain GLSL |
| S8-4 | program key "bekommt das Flag" | 11 values only with the effect on | the S2-1 / S7-3 / S5-4 / S6-6 pattern: every key and test before S8 stays as it was |

The open finding of the assessment §6.3 (the lifted lookup grows with the key's size; from size 0.25 the nostril's
inner wall glows with Creature Skin, effect on or off) is **not** changed here; it stays its own P3 correction proposal.
The GL tests below met it as well (§23.3, „lifted strip“).

### 23.3 Tests (container, llvmpipe, 2026-11-24)

| # | Test |
|---|---|
| sources | `test_lookdev_shaders.py`: `test_the_soft_light_off_keeps_every_earlier_pin` (M1, S1, S3, S4, S7, S5 pins with `area_diffuse=False`; on changes the digest); `test_the_soft_light_variant_calls_the_area_term_for_the_lights_and_the_shadowed_key` (32 combinations of albedo / env / shadow / dual / regions: the define and `LD_AREA_SRC` once, right after `LD_COMMON_SRC`; `ld_diffuse_area` in each `DUAL_LOBE` branch, `ld_area_wrap(ndl, u_wrap, u_ld_light_size[0])` under `vis_wrap` in each `SHADOW` statement; no uniform, no sampler; off = no text; `LD_COMMON_SRC` untouched) |
| twins | `test_lookdev_optics.py`: the mapping (sin 40°, the GLSL constant); point light = `ld_wrap` (within s / 4); the lit side x ≥ s bit-equal to `ld_wrap`; never below the wrap and C1; wider with the size at wrap 0 and 0.3; within 2 % of the dense cap reference (16,384 directions, the prototype's `area_reference`, sizes 0.25 / 0.5 / 1, wrap 0 / 0.3); `ld_diffuse_area` = SH9 + the three lights with their sizes; `ld_key_shadowed(..., area=True)` lit / full shadow / surface in shadow with the lifted point lit (the band stays), with and without the dual lobe; the effect's default, no feature, no dependency |
| GPU parity | `test_gl_lookdev_parity.py::test_area_wrap_and_diffuse_area`: `ld_area_wrap` (2,048 random n·l, sizes 0–1, wraps 0–0.5; < 2e-6; size 0 = `ld_wrap` < 3e-5) and `ld_diffuse_area` (three lights at sizes 0.5 / 0.25 / 1; < 5e-6) against the twins |
| real pass | `test_gl_lookdev_shadow.py`: `test_the_soft_light_without_the_shadow_matches_ld_diffuse_area` (`AREA_DIFFUSE` without `SHADOW`, with and without `DUAL_LOBE`: a plane under a 10° key of size 1 equals the twin within 2.5/255, the same frame without the effect equals the point-light twin, green and blue > 3/255 brighter in the band); `test_the_shadow_block_with_the_soft_light_matches_ld_key_shadowed` (`SHADOW` + `AREA_DIFFUSE`, with and without `DUAL_LOBE`: the plane in the light and in a low box's shadow equals `ld_key_shadowed(..., area=True)` within 2.5/255, the wrap / band term with the lifted point's analytic visibility; in the light green and blue > 2/255 brighter than the point light) |
| shadow gates | `test_a_cast_shadow_at_a_grazing_key_keeps_the_wrap_and_the_highlight_dark` and `test_the_wrap_past_a_convex_terminator_is_not_cut` additionally with `area_diffuse` and key size 0.5 (the grazing one also at size 1 with a band of 0.08 for the 171-texel map's penumbra): the cast shadow stays black (p99 ≤ 2/255), the band past a convex terminator is not cut (median kept > 0.95) |
| updated | the effect lists in `test_lookdev_optics.py`, `test_lookdev_room.py`, `test_gui_lookdev_model.py`, `test_lookdev_persistence.py` (+ `test_the_soft_light_survives_save_and_load_and_an_older_file_keeps_it_off`), `experiments/drag_cost/tests/test_probe_lookdev_room.py` (+ `lookdev +area`) |

**Lifted strip (pre-existing, assessment §6.3):** the parity scene needed key size 1 at 10° to put the plane deep in the
band. At the map's 171 texels the lifted lookup (4 × 1.5 texels up) leaves a low box's cast shadow a few centimetres
behind the box and reads into it over a lit strip next to it - with the effect off exactly as on. The test gives the
twin the lifted point's analytic visibility and judges the strips around both edges neither way.

Runs (GL files each in their own process under xvfb):

| Command | Result |
|---|---|
| `python -m pytest tests/test_lookdev_shaders.py tests/test_lookdev_optics.py tests/test_gui_lookdev_model.py tests/test_lookdev_persistence.py -q` | 122 passed |
| `xvfb-run -a python -m pytest tests/test_lookdev_room.py tests/test_lookdev_session.py tests/test_view_state.py tests/test_gui_lookdev_window.py -q` | 28 passed |
| `xvfb-run -a python -m pytest tests/test_gl_lookdev_shadow.py -q` | 34 passed |
| `… tests/test_gl_lookdev_parity.py` / `test_gl_lookdev_pass.py` / `test_gl_lookdev_cube.py` / `test_gl_lookdev_maps.py` / `test_gl_lookdev_regions.py` | 9 / 13 / 13 / 9 / 9 passed |
| `… tests/test_gl_eye_pass.py` | 135 passed (unchanged; the eye pins green) |
| `xvfb-run -a python -m pytest experiments/lookdev_diffuse_area/tests experiments/drag_cost/tests/test_probe_lookdev_room.py -q` | 45 + 8 passed |

**Image check (container):** `run_compare.py --scene gollum --variants A,B --ref 4 --production` (Gollum_Head_05,
SubD 1, views „face“ and „framed“, Neutral and Creature Skin, key sizes 0 / 0.25 / 0.5 / 1, the study light of the
assessment): production with „Weiches Licht“ **on** against the prototype's B and **off** against A, diffuse-only and
beauty - all 64 comparisons (2 views × 2 materials × 4 sizes × 4 pairs) **0 in linear float and 0/255**: production
is the prototype's B, and with the effect off it is A (today). By eye (Creature Skin, „face“): from size 0.5 the
shadow side brightens strongly, at size 1 the face reads almost evenly lit - the look B showed in the assessment, the
reason for Q-S8-2 below. (The `--ref 4` REF of this run is too coarse for the quality metrics; those stand in the
assessment §4 / §6 with 32 directions.)

### 23.4 Measurement

**Reference PC, from the prototype (Manu, 2026-11-24, `bench.py`, the shader B is now production's text):** B's own GPU
cost `(Bx16 − Ax16) / 16`: 0.129 / 0.370 / 0.198 / 0.448 ms at 1024 × 768 (cage framed / cage face / SubD 1 framed /
SubD 1 face), 0.215–0.776 ms at 1920 × 1080; the whole LookDev frame with B at most 24.8 ms (SubD 1 face, 1080p), under
33.3 ms. Within §2.5 at 1024 × 768 (≤ +0.5 ms per effect).

**Container (llvmpipe, a function check only):** `probe_lookdev_room.py --effects area_diffuse --draws 3 --surfaces
cage` compiled the `+area` program behind the status line, measured `lookdev` and `lookdev +area`, `glGetError` 0.

**Reference PC (S8, with the open rows of S1–S7):** the same single command as §18.4 (`probe_lookdev_room.py`, every
built row) now also measures `lookdev +area` against `lookdev`; target ≤ +0.3 ms (assessment §9), budget ≤ +0.5 ms.

### 23.5 Practical test S8 (`scenes/Gollum_Head_05.mirai.json`, about 10 minutes; assessment §9)

Open LookDev, studio **Dramatic**, the head's material **Creature Skin**, SubD 1, view „Gesicht“ / „¾“.
1. **Key-Weichheit 0 / 0.25 / 0.5 / 1**, je mit **„Weiches Licht“ aus / an** (Block „Effekte“). Erwartet: bei 0 kein
   Unterschied; ab 0.25 läuft der Übergang ins Dunkle breiter und gleichmäßiger, die Lichtseite bleibt gleich.
2. **Wange und Schläfe:** wirkt der Terminator jetzt wie unter einer Softbox?
3. **Nasenloch und Mundwinkel:** hellt es dort auf, wo es dunkel bleiben soll? (Bei großer Weichheit wird der
   Nasenschatten auf der Schattenseite etwas weicher - erwartet, §6.2 der Bewertung. Das Glühen der Nasenloch-Innenwand
   ab 0.25 gibt es auch mit „Weiches Licht“ aus - der getrennte Befund §6.3.)
4. **Gesamthelligkeit:** wird der Kopf merklich heller? (Erwartet nur im Band: eine Kugel im Mittel +0.9 % bei 0.25,
   +3.4 % bei 0.5, +13.8 % bei 1.)

**Open questions for Manu [O]:**
- **Q-S8-1:** „Weiches Licht“ als Standard **an**?
- **Q-S8-2:** σ(1) = **40°** behalten oder kleiner (z. B. **30°**, `AREA_SIN_MAX`)?
- (unchanged, separate) the §6.3 correction proposal for the lifted lookup; the eye (`lit`, the cornea softbox) on the
  same meaning; renaming the material's „Weichheit“.

### 23.6 Practical test, first finding (Manu, 2026-11-24): „der Übergang von Nase zur Wange links wirkt bei weichem Licht seltsam/unrealistisch“

Setting from Manu's screenshot: Dramatic (rotation 5°), key 2.2 at 70° / 9°, 4800 K, size 0.45; fill and rim off;
Creature Skin (adjusted: roughness 0.5, gloss 0.35, wrap 0.5); every effect on. Reproduced in the container (SubD 1,
the head seen from its shadow side) with the experiment's reference: 32 hard keys over the emitter's cap (σ = 16.8°),
averaged - each casts its own hard shadow, so the average has the true penumbrae.

**Cause [M-C]:** not the band itself but the balance the assessment §6.1 named. With the effect on, the terminator
softens with σ (the wrap 0.5 and the band light the cheek far past it), while the nose's **cast shadow** keeps the
map's penumbra: about 3 texels of the effective map (315 texels at size 0.45, ≈ 4 mm on the head), the same at every
distance from the nose. The true penumbra at the nose's 2–4 cm to the cheek is ≈ 2 × d × tan σ ≈ 1–2.5 cm: the
reference shows the nose shadow on the cheek as a broad, soft dimming, production a hard dark wedge in a softly lit
cheek. The 9° key grazes the cheek, so the coarse map's texels also project as stair steps along the wedge's edge
(visible with the effect off too, less contrasted). With the effect off the wedge sits in an already dark, red-fringed
terminator and reads less.

**Not a fix in S8's terms:** a wider fixed kernel would also blur the contact shadows (nostril, lips) and bring back
§16.6 / §16.7's leaks. The matching remedy is a distance-dependent penumbra for the key (a blocker search, PCSS: the
penumbra from the receiver-to-blocker depth and σ, the map at full resolution so the steps go too) - the separate
shadow proposal the assessment §6.1 deferred. Its cost on the reference PC (the skin pass is fetch-bound: +16-32
fetches) is the material uncertainty. Open for Manu: Q-S8-3 (PCSS as the next step, prototype + reference-PC bench
first?).

### 23.7 Q-S8-3: the PCSS prototype (2026-11-24) — assessment, stop before the build

Manu, 2026-11-24 („LookDev P3: Halbschatten des Key abhängig vom Abstand (PCSS) …“): prototype in the experiment, `src/`
unchanged, then stop with a recommendation and a reference-PC command. Done:
[LOOKDEV_PCSS_KEY_SHADOW_ASSESSMENT_2026-11-24](../research/LOOKDEV_PCSS_KEY_SHADOW_ASSESSMENT_2026-11-24.md),
prototype [`experiments/lookdev_pcss/`](../../experiments/lookdev_pcss/README.md).

**Result [M-C]:** the recommended lookup „K16c“ is closer to the 32-key area reference than production in all 24 image
sets with size > 0 (mean error 1.89 vs 2.87 / 255; Manu's view at 0.45, Creature Skin adjusted: nose → cheek 7.1 vs 17.2).
It works as follows:
- a blocker search of 16 raw-depth fetches, denser near the centre, with a cone test;
- a PCF of 16 fetches whose radius is the penumbra (z − blocker) · tan σ, compared against the blockers' level instead
  of the per-triangle receiver plane beyond a few texels;
- the map at full resolution;
- the lifted lookup + 0.23 R s³, which also answers the assessment §6.3 within the effect.

What does not work, and why, is recorded in the assessment §3:
- the textbook receiver-plane PCSS (facets, black triangles at 9° key elevation);
- a fixed-length lift;
- a grid pattern;
- the effective resolution.

The eye keeps the old lookup: on the eye pixels the full-resolution map moves the error by ≤ 0.12/255.

**Open:**
- the reference-PC run (`experiments/lookdev_pcss/bench.py`, assessment §8);
- Manu's go;
- Q-PCSS-1 … 4: the proposal is its own effect „Weicher Schatten“ (`SOFT_SHADOW`), default off, needing „Schatten“;
  off = every pin bit-equal.

Not changed here: `src/`, `tests/`, the presets, the scene format.

**Reference PC (Manu, 2026-11-24, `dd9505fba0`) [M-RPC]:** the budget is missed by 3–12×. K16c costs +1.38 to +6.10 ms
at 1024 × 768 (mean +3.16; the close-up "face" is the dear case) and a mean +5.13 ms at 1920 × 1080. The cost does
not follow the fetch count:
- 8 / 16 / 24 search fetches, 16 / 32 PCF fetches and a 3 × 3 grid all cost a mean +3.2 to +3.5 ms;
- the early out costs more than it saves (without it: a mean +2.3 ms);
- the full-resolution map alone costs +0.04 ms.

Rows: [RESULTS_REFERENCE_PC_2026-11-24](../../experiments/lookdev_pcss/RESULTS_REFERENCE_PC_2026-11-24.md).

**K16c is not built as is.** Next is the cost diagnosis `bench.py --set diag` (assessment §8.3: shader size vs.
texture unit, search vs. PCF, unrolling, texture cache, a lean form with the same image). Then Manu picks the way,
Q-PCSS-5:
- (a) the cheapest K form as an opt-in effect with a deliberate budget exception;
- (b) a prefiltered prototype with event-time cost (min-depth pyramid + filtered moment map);
- (c) none.

**Cost diagnosis (Manu, 2026-11-24, `9e6d51109a`) [M-RPC]:** with PCSS the skin pass is ALU-bound, not fetch-bound:
- replacing every fetch by ~5 ALU ops costs more (`nofetch` mean +4.87 vs +3.26 ms);
- the two PCFs carry most of it (+3.92 ms; the search alone +1.57 ms);
- neither the texture cache nor unrolling is the cause.

The cheapest form is still +2.6 to +3.3 ms in the close-up "face" at 1024 × 768. The threshold for way (a) is not met.
The assessment §8.4 recommends way (b), a prefiltered prototype with event-time cost, in a fresh session. Manu decides
(Q-PCSS-5).


## 24. Implementation note — S9 „Weicher Schatten“ built (2026-11-24)

**Decision:** Manu, 2026-11-24, after the cost diagnosis of §23.7 (the cheapest PCSS form +2.6 to +3.3 ms in the
close-up, the threshold for way (a) missed): „du kannst auch zu Gunsten besserer Qualität unter 30 Fps in Kauf nehmen“.
So way (a) with the best measured image, as the effect the assessment planned (§10 there). Basis:
[LOOKDEV_PCSS_KEY_SHADOW_ASSESSMENT_2026-11-24](../research/LOOKDEV_PCSS_KEY_SHADOW_ASSESSMENT_2026-11-24.md),
prototype [`experiments/lookdev_pcss/`](../../experiments/lookdev_pcss/README.md), reference-PC runs
[RESULTS_REFERENCE_PC_2026-11-24](../../experiments/lookdev_pcss/RESULTS_REFERENCE_PC_2026-11-24.md). It answers Manu's
§23.6 finding: the nose's cast shadow on the cheek becomes the broad, soft dimming of a real area light; contact shadows
stay sharp; the coarse map's steps at a grazing key go (full resolution).

**Kurzfassung (Deutsch):** Neuer Effekt-Schalter **„Weicher Schatten“** im Block „Effekte“ (Standard **aus**, bis zu
deinem Praxistest; braucht „Schatten“). An: Der Schlagschatten des Key wird mit dem Abstand zum Werfer weicher, so wie
unter einer echten Softbox: Der Nasenschatten auf der Wange läuft breit und weich aus, Kontaktschatten (Nasenloch,
Lippen, Mundwinkel) bleiben scharf. Die Schattenkarte bleibt dafür in voller Auflösung (keine Treppen mehr bei flachem
Key). Die „Weichheit“ des Key wirkt dabei als Winkelradius der Lichtquelle, genau wie bei „Weiches Licht“ (sin σ =
Weichheit × sin 40°); beide zusammen ergeben das stimmigste Bild. Kosten auf dem Referenz-PC: +1.4 bis +6 ms bei
1024 × 768 (in der Nahansicht am meisten) - bewusst über dem Budget, nach deiner Vorgabe Qualität vor 30 fps.
Presets, gespeicherte Lichtwerte und das Szenenformat bleiben unverändert; das Auge behält seinen Schatten-Lookup.

### 24.1 What is built

| Layer | Built |
|---|---|
| Shaders | `lookdev_shaders`: constants `SOFT_SHADOW_*` (`PROVISIONAL`, tuned against the 32-key reference) and the tap patterns `SOFT_SHADOW_SEARCH_TAPS` / `SOFT_SHADOW_PCF_TAPS` (16 each, Vogel spirals; the search's radius linear in i: denser near the centre); new skin library string `LD_SOFT_SHADOW_SRC` with define `SOFT_SHADOW` (last in the define order), appended after the shadow's and the thickness's libraries; `LD_SOFT_SHADOW_DEPTH_SRC` declares the raw depth's sampler when `THICKNESS` is off (with it on, `LD_THICKNESS_SRC` declares it: no `#ifdef` in a library string, the S4 pins untouched). Functions: `ld_soft_tan_sigma`, `ld_soft_far`, `ld_soft_blockers`, `ld_soft_pcf`, `ld_soft_visibility(sp, spl, slope, slope_l)` (the testable core) and `ld_key_shadow_soft(p, n, l)`. `SKIN_BODY`: in the `SHADOW` block, in both `NORMAL_MAP` branches, an `#ifdef SOFT_SHADOW` around the two lookups (`vis`, `vis_wrap` from `ld_key_shadow_soft`); `skin_sources(..., soft_shadow=False)`, raises without `shadow` |
| The lookup | one blocker search at the map point: 16 raw-depth fetches within 0.15 x 2R x tan σ (≥ 2 texels, ≤ 48 texels); within 1.5 texels of the point a fetch is a blocker above the receiver plane (as `ld_shadow_pcf`), from 3.75 texels a blocker more than max(2, cot σ) x \|o\| above the receiver - the light's own cone (blended between); none = lit (the early out). Then 16 bilinear-compare fetches each at the point (`vis`) and at the lifted point (`vis_wrap`) in a disc of radius (z − mean blocker depth) x tan σ (≥ 1 texel, ≤ 48 texels), beyond the near zone compared against half the blockers' height above the receiver instead of the receiver plane (a per-triangle plane extrapolated over tens of texels at a grazing key shadows the surface's own facets, the assessment §3). The PCF counts in full from 4 blockers or from one in the near zone (a contact blocker under a large key). The lifted point: `SHADOW_WRAP_LIFT` offsets + 0.23 x R x s³ |
| Map | `Viewport._render_lookdev`: with the effect `KeyShadow.update(..., key_size=0)` - the full 1024² map whatever the key's size (the cache key holds the resolution: switching the effect re-renders it once); the eye's LD_SHADOW lookup reads the same full map (§24.2 S9-4) |
| Pass | `LookdevPass.program_key(..., soft_shadow)`: 12 values only with the effect and the shadow on; `program(...)` / `draw(..., soft_shadow=False)`; the draw binds the raw depth (S4's sampler object on unit 7) for `thickness or soft_shadow` and unbinds it after |
| Twins | `lookdev_optics.soft_shadow_visibility` (the core, with `bilinear_depth` / `compare_bilinear`), `soft_shadow_lift` |
| Effects | `LookdevEffects.soft_shadow` (default **off**, last field; persistence by name - a file without it keeps the current value); `EFFECT_NEEDS["soft_shadow"] = "shadow"`, `EFFECT_FEATURE["soft_shadow"] = "sampler_objects"`; label „Weicher Schatten“, hint „Schlagschatten des Key werden mit dem Abstand zum Werfer weicher (am besten zusammen mit „Weiches Licht“; braucht Schatten; kostet Bildrate)“ |
| GUI | the effect row „Weicher Schatten“ (generic: `lookdev_model`, `lookdev_panel`) |
| Probe | `probe_lookdev_room.py`: `EFFECT_ROWS["soft_shadow"] = ("lookdev +shadow +soft", ("shadow", "soft_shadow"))` against `lookdev +shadow` |
| Experiment | `compare.py --production`: production with the effect against the experiment's form `K16c-phys-fn` |

Not touched: `LD_COMMON_SRC`, `LD_SHADOW_SRC`, `LD_THICKNESS_SRC` and the eye shaders (every eye pin); the presets and
`StudioLight` values; the scene format; `shadow_resolution` and the lookup with the effect off (§16.6 / §16.7 as built,
the assessment §6.3 finding stays there); „Weiches Licht“ (S8) itself; the Worklight; LD-3; `config/keymap.json`.

### 24.2 Where the build differs from the assessment, and why

| # | Assessment | Built | Why |
|---|---|---|---|
| S9-1 | §4 „K16c“: the search's cone test a fixed 2 x \|o\| | max(2, cot σ) x \|o\| - the light's own cone | the production gate T1-2 („a lit sphere does not shadow its lit half“) found the fixed cone darkening a lit sphere at n.l < 0.45 (4.5 % of its lit pixels at size 0.45): a blocker at \|o\| hides part of the disc only when it lies higher than \|o\| cot σ. Alone it was a little worse against the reference (mean 1.94 vs 1.89 / 255) |
| S9-2 | the PCF fades in over the first 4 blockers | … or at once from one blocker in the near zone | the twin showed a contact blocker under a size-1 key darkening only 25 %: the search's 48-texel radius leaves one fetch where so near a blocker is visible. With S9-1 and S9-2 the image is the best measured: mean 1.83 vs K16c's 1.89 and production's 2.87 / 255 (32-key reference, 24 sets); the right mouth corner - K16c's one weak region - p99 brighter than the reference 52 → 12 at 0.45 (production 10) |
| S9-3 | §10: the defines | `SOFT_SHADOW` after `AREA_DIFFUSE`; key 12 values | the S2-1 / S8-4 pattern: every earlier key and test stays |
| S9-4 | §7: the eye keeps its lookup | as planned: with the effect the eye reads the full-resolution map with its 3 x 3 lookup | on the eye pixels the full map moves the error against the reference by ≤ 0.12/255 (the assessment §7); the eye pins are unchanged |
| S9-5 | §8: budget ≤ +0.5 ms | +1.4 to +6.1 ms at 1024 × 768 (the cost of K16c; S9-1 / S9-2 add one accumulator and a max per pixel) | Manu's decision above; the effect is off by default |

### 24.3 Tests (container, llvmpipe, 2026-11-24)

| # | Test |
|---|---|
| sources | `test_lookdev_shaders.py`: `test_the_soft_shadow_off_keeps_every_earlier_pin` (M1, S1, S3, S4, S7, S5 pins and the S6 / S8 variants with `soft_shadow=False`); `test_the_soft_shadow_variant_replaces_the_two_key_lookups_and_reads_the_raw_depth_once` (64 combinations: define and library once, after shadow and thickness; the raw depth declared exactly once; the calls in each `SHADOW` statement, `n_geo` under `NORMAL_MAP`; off leaves no text; needs the shadow; `LD_COMMON_SRC` / `LD_SHADOW_SRC` untouched) |
| twins | `test_lookdev_optics.py`: the lift (size 0 = `SHADOW_WRAP_LIFT`, + 0.23 R s³); the taps; no blocker = lit, also on a tilted plane; the penumbra grows with the blocker distance and the size, its inner edge at (z − blocker) tan σ within 4 texels, size 0 ≤ 4 texels at any distance; a contact blocker keeps a ≤ 6-texel edge at size 1; the effect's default, needs and feature |
| GPU parity | `test_gl_lookdev_shadow.py::test_ld_soft_visibility_matches_soft_shadow_visibility` (sizes 0 / 0.45 / 1; a 128² map with discs and a low ridge, 4,096 points with random slopes and lifted points, the production bindings on units 6 / 7): mean error ≤ 0.005, p99 ≤ 0.06, > 0.15 at ≤ 0.3 % (the steps of the comparisons) |
| real pass | `test_the_soft_shadow_widens_with_the_distance_to_the_blocker` (a plate 0.1 / 0.9 above the plane, size 0.45: the soft penumbra grows 12x - 88 → 1069 pixels - today's 3.3x with the visible shadow; near the plane as sharp as today); the gates with the effect: T1-2 acne (sizes 0 / 0.45 / 1), the grazing cast shadow at sizes 0 and 0.03 (black core, the true penumbra 4.6 tan σ left out), the convex terminator up to size 1 (median kept ≥ 0.85; the 16-key reference keeps 0.94 there, today 1.0), T1-5 the GL state with the effect and the thickness off (unit 7 bound and unbound) |
| updated | the effect lists in `test_lookdev_optics.py`, `test_lookdev_room.py`, `test_gui_lookdev_model.py`, `test_lookdev_persistence.py` (+ `test_the_soft_shadow_survives_save_and_load_and_an_older_file_keeps_it_off`), `experiments/drag_cost/tests/test_probe_lookdev_room.py` (+ the row) |

Runs (GL files each in their own process under xvfb):

| Command | Result |
|---|---|
| `python -m pytest tests/test_lookdev_shaders.py tests/test_lookdev_optics.py tests/test_gui_lookdev_model.py tests/test_lookdev_persistence.py -q` | 132 passed |
| `xvfb-run -a python -m pytest tests/test_lookdev_room.py tests/test_lookdev_session.py tests/test_view_state.py tests/test_gui_lookdev_window.py -q` | 28 passed |
| `xvfb-run -a python -m pytest tests/test_gl_lookdev_shadow.py -q` | 47 passed |
| `… tests/test_gl_lookdev_parity.py` / `test_gl_lookdev_pass.py` / `test_gl_lookdev_cube.py` / `test_gl_lookdev_maps.py` / `test_gl_lookdev_regions.py` | 9 / 13 / 13 / 9 / 9 passed |
| `… tests/test_gl_eye_pass.py` | 135 passed (the eye pins unchanged) |
| `xvfb-run -a python -m pytest experiments/lookdev_pcss/tests experiments/lookdev_diffuse_area/tests experiments/drag_cost/tests/test_probe_lookdev_room.py -q` | 80 passed |

**Image check (container):** `compare.py --production --variants P,K16c,K16c-phys-fn` (Gollum SubD 1 in Manu's view,
„face“, „framed“; the shapes; Neutral and Creature Skin*; sizes 0 / 0.25 / 0.45 / 1; „Weiches Licht“ on): production
with the effect equals the experiment's form in all 32 sets - 0/255, linear ≤ 4.5e-7 (`s * s * s` for `pow`). Against
the 32-key reference, mean over the 24 sets with size > 0: production today 2.87, K16c 1.89, built 1.83 / 255; Manu's
view at 0.45 with Creature Skin*: 7.26 → 3.94.

### 24.4 Measurement

**Reference PC, from the prototype (Manu, 2026-11-24):** K16c +1.38 to +6.10 ms at 1024 × 768 (mean +3.16), mean
+5.13 ms at 1920 × 1080; the whole frame with it at most 30.6 ms (cage, close-up, 1080p). The built form adds one
accumulator and a `max` per pixel: the same order [E].

**Container (llvmpipe, a function check only):** `probe_lookdev_room.py --effects soft_shadow --draws 3 --surfaces
cage` compiled the program behind the status line, measured `lookdev` and `lookdev +shadow +soft`, `glGetError` 0.

**Reference PC (S9, open):** the production row, with every built row, in one run (NVIDIA „Maximale Leistung
bevorzugen“, repository root, `.venv312`):

```
python experiments\drag_cost\probe_lookdev_room.py | Tee-Object -FilePath lookdev_room_s9.txt
```

`lookdev +shadow +soft` against `lookdev +shadow` is the effect's cost; expected as K16c above.
(2026-11-25: folded into AD-040's LD-3a run, the same script with the LD-3a rows: AD-040 §14.4, `lookdev_room_ld3a.txt`.)
**Result (2026-11-25, AD-040 §14.6):** `lookdev +shadow +soft` − `lookdev +shadow` = −0.01 ms (cage and SubD 1,
framed): S9 is within noise on the reference PC; every other P3 row ≤ +0.7 ms alone (maps +1.41 on SubD 1).

### 24.5 Practical test S9 (`scenes/Gollum_Head_05.mirai.json`, about 10 minutes)

Open LookDev, studio **Dramatic**, the head's material **Creature Skin**, SubD 1.
1. **Dein Befund (§23.6):** Drehung 5°, Key 2.2 bei 70° / 9°, 4800 K, Weichheit 0.45, Fill und Rim aus, Creature Skin
   angepasst (Rauheit 0.5, Glanz 0.35, Weichheit 0.5, Durchscheinen 0), „Weiches Licht“ an, Kamera auf der
   Schattenseite. **„Weicher Schatten“ aus / an** (Block „Effekte“). Erwartet: an wird der harte Keil von der Nase zur
   Wange eine breite, weiche Abdunklung; die Treppen an seinem Rand sind weg.
2. **Key-Weichheit 0 / 0.25 / 0.45 / 1**, je mit „Weicher Schatten“ an: bei 0 wie vorher (harter Schatten); mit
   wachsender Weichheit werden Schatten weit entfernter Werfer weicher, Kontaktschatten nicht.
3. **Nasenloch, Mundwinkel, Lippen, Augenhöhlen:** keine hellen Ränder, kein Licht im Nasenloch (es glüht eher weniger
   als ohne den Effekt).
4. **Zusammen mit / ohne „Weiches Licht“:** am stimmigsten zusammen (erwartet; die Bewertung §5.6).
5. **Bildrate** in der Nahansicht: spürbar langsamer (+1.4 bis +6 ms auf deinem PC).

**Open questions for Manu [O]:**
- **Q-S9-1:** „Weicher Schatten“ als Standard **an** - allein oder zusammen mit „Weiches Licht“ (Q-S8-1)?
- **Q-S9-2:** eigener Schalter behalten, oder in „Weiches Licht“ aufgehen lassen (die Bewertung Q-PCSS-1)?
- (unchanged) Q-S8-2: σ(1) = 40° or 30° - it now sets the shadow's penumbra too.

## 25. Q-P3-5 revised — the eyeballs cast the key's shadow (2026-12-01)

**Kurzfassung (Deutsch):** Der orange, zackige Fleck auf dem Wangenknochen neben dem linken Auge
(`Gollum_Head_08`, Dramatic, Key 54° / 20°, Weichheit 0,16, Creature Skin mit Wrap 0,43, „Weicher Schatten“ an) kam
wieder vom Licht durch die Augenhöhle: Der Kopf hat am Auge nur den Lidrand als Öffnung, dahinter ist er hohl, und die
Augäpfel warfen keinen Schatten (Q-P3-5). Die Schattenkarte sah dort nur die eigene Wangenwand ein paar Millimeter vor
dem Punkt; die Blockersuche des weichen Schattens verwirft so nahe Flächen als „eigene Oberfläche“, fand keinen Blocker
und meldete „voll beleuchtet“ – auch für den Wrap, der auf der vom Key abgewandten Fläche orange leuchtete. Jetzt
werfen die Augäpfel Schatten (deine Entscheidung A). Sie gehen leicht geschrumpft (90 %) in die Schattenkarte, damit das
Auge sich nicht selbst verschattet; die Augenhöhle ist für den Key trotzdem zu.

**Cause [V]** (CPU ray test on the cage and the scene rendered headless in the room, both in the container):
- The head (`Gollum_backup_noscale1 ZBrush`) has three boundary loops: the neck and one lid rim per eye (29 vertices,
  no socket behind it). The patch faces away from the key (n·l −0.64 … 0); its ray toward the key passes through the
  eyeball in 287 of 291 samples, and the farthest occluder is 0.05–0.09 away (0.22–0.25 elsewhere on the shadow side).
- `ld_soft_visibility`'s blocker search compares far taps against the light's cone (max(2, cot σ) × |o|, about 9.7 at
  size 0.16); the near wall stays under it → no blocker → `vec2(1.0)`: `vis_wrap` 1, the wrap's excess in full.
- Counter-checks on the same frame: wrap 0 → gone; „Weicher Schatten“ off → gone; eyes casting → gone. A fallback in
  the shader (no blocker → the hard lifted lookup for `vis_wrap`) left a jagged dark rest and was not taken.

**What changed:**
- `Viewport._render_lookdev`: beside at least one casting skin the eye entries (not Ghosts) cast too:
  `KeyShadow.update(..., eyes=...)`. An eye alone casts nothing (S2-5 unchanged: no caster, the S1 eye program).
- `KeyShadow` draws them with their model scaled about the eye's origin by `EYE_CASTER_SCALE = 0.9` (`PROVISIONAL`).
  The full shell in the map self-shadowed the eye's own terminator band in facet stripes (S2 test scene, n·l < 0.1, up
  to 39/255) - the C6 concern. Shrunk, a point of the ball with n·l > −0.44 sees past it: the eye is pixel for pixel
  the eye of before; the socket stays closed but for a ring of 10 % of the radius at the lid.
- The cache key and the frustum carry the scaled model; no shader source, no pin changes.

**Effect on Gollum_Head_08:** the patch is gone; the eyes are unchanged; the lids' inner skin at the eye corners is a
little darker (the ball shadows it, as it should). The eyes add 2 × 3,392 triangles to the depth pass, which renders
only on a change (S1).

**Tests:** `test_gl_eye_pass.py::test_the_eyeball_casts_the_keys_shadow_shrunk[hard / soft]` (the floor under the eye
dark where the key's ray passes within 0.8 of the radius, lit in the ring 0.95–1.0 - fails with the scale 1.0 and with
no eye casting); the existing S2 tests unchanged, among them `test_a_blocker_between_key_and_eye_darkens_every_key_term`
(no blocker: the eye pixel for pixel the eye-shadow-off frame; it failed with the unshrunk shell).

**Modelling note (Manu's question, 2026-12-01):** a closed eye socket behind the lid rim (a pocket that wraps the
eyeball's back) is still recommended: it makes the head a closed volume for every depth-based effect (shadow, soft
shadow, thickness), not only where the eyeball happens to cover the opening, and it is what the lids slide on.

**Practical test (2 minutes):** `Gollum_Head_08`, LookDev, as saved: the patch beside the left eye is gone with
„Weicher Schatten“ on and off; the eyes look as before; key azimuth 0 … 90°: no new dark crescents on the eyeballs.


## 26. S8 on the eye — one diffuse light model for skin and eye (A1, 2026-12-01)

**Decisions (Manu, 2026-12-01, after the eye / face lighting audit):** „A1 — Eye/Face Lighting Parity … as a new
section in AD-039 (§26)“; **Q-EYE-2:** „Yes. The S8 diffuse area-light model should affect both skin and eye diffuse
lighting. The light source is shared; its diffuse lighting model should not arbitrarily differ between the two.“
**Q-EYE-1:** „Do not automatically copy the skin wrap value to the eyes. Keep eye wrap as an independent material
property. First, use the suggested controlled comparison …“ (§26.5). **Q-EYE-3:** „Leave [the cornea and tear film's]
existing eye-look controls unchanged in A1.“ And: „Do not interpret lighting consistency as forcing every eye component
to use identical shading parameters to the skin.“ This revises §23.1's „Not touched: … the eye shaders (`lit()` keeps
`ld_diffuse`)“ and answers §23.5's open point „the eye (`lit`, …) on the same meaning“ for the diffuse term.

**Kurzfassung (Deutsch):** „Weiches Licht“ gilt jetzt auch für das Auge. Sklera, Limbusgewebe und Iris nehmen die
Lichter (Key, Fill, Rim) mit ihrer Weichheit als ausgedehnte Lichtquellen, mit derselben Formel wie die Haut, aber mit
dem Wrap des Auges (0, unverändert). Bei der Iris wirkt die Weichheit vor allem auf den Schatten des Limbus im Auge
(die Kante, an der der Key nicht mehr durch die Hornhaut auf die Iris kommt): Die Key-Tabelle der Iris ist dafür der
Mittelwert über 16 Richtungen der Lichtscheibe. Hornhaut-Reflex, Tränenfilm und der Glanz der Sklera bleiben, wie sie
sind. Ohne „Weiches Licht“ ist jedes Auge Zeichen für Zeichen das von vorher (alle Pins unverändert). Neue
Programmvarianten werden vor dem Bild kompiliert. Der Vergleich am Gollum (§26.5) zeigt: Der größere Teil des
sichtbaren Unterschieds zwischen Gesicht und Auge ist der Wrap der Haut, nicht das weiche Licht; und zwei Befunde
gehören nicht zu A1 (§26.6).

### 26.1 What the audit found [V] (state `111b7f9`)

| Eye component | Diffuse light before §26 | Light size used? |
|---|---|---|
| sclera, limbal tissue, the iris without its key table (`lit`) | `ld_diffuse(n, vec3(0.0))`, the key's Lambert part under `ld_key_vis` | no |
| iris (`iris_lit`) | the key through the Worklight names (`u_key_dir` / `u_key_color`, `wrap_light`), the refracted key from the table (`u_key_local`), fill by `u_fill_*`, rim Lambert | no |
| sclera GGX highlight (`ld_specular(_vis)`) | — | yes (`ld_lobe`) |
| cornea / film key reflection | — | the eye look's own soft highlight only |

The skin's terminator under „Weiches Licht“ is `ld_area_wrap(n·l, u_wrap, size)`; the eye's diffuse term ignored the
size entirely, and `LD_AREA_SRC` was appended to the skin program only. Sharing `LD_COMMON_SRC` did not share the
light model.

### 26.2 What is built

| Layer | Built |
|---|---|
| Eye shader | `eye_shaders.shell_sources(..., area_diffuse=False)`: with `lookdev` and `area_diffuse` the define `AREA_DIFFUSE` and the skin's `lookdev_shaders.LD_AREA_SRC`, appended right after `LD_COMMON_SRC` (before `LD_SHADOW_SRC`, the skin's order). `lit`: `ld_diffuse_area(n, vec3(0.0))`; with `LD_SHADOW` the key's **whole** term `ld_area_wrap(n·l, 0, size₀)` under `ld_key_vis` (rule „surface“, §26.3). `iris_lit`: the direct key `ld_area_wrap(n·l, u_key_wrap, size₀)`, fill and rim with their own sizes; the refracted key reads the table as before (`wrap_light` toward its direction). Every block is an `#ifdef AREA_DIFFUSE` whose `#else` is the text of before; `_without` resolves it when off. No new uniform in the shell program |
| Iris key table | `eye_shaders.iris_table_sources(area=False)`; `area=True` bakes `IRIS_TABLE_AREA_FRAGMENT_BODY` (`#define IRIS_AREA_SAMPLES 16`, uniform `u_key_cap[16]`): per texel the mean over the key's disc - the direction weighted by transmission × factor and renormalised, the factor's mean, T = mean(T × factor) / mean(factor), so `iris_lit`'s `t.z × t.w` is the disc's mean. `eye_pass.iris_area_uniforms(key_local, size)` (GL-free): the disc as `eye_optics.cap_directions` (Vogel spiral, sin σ = size × `AREA_SIN_MAX`, the skin's mapping); none at size 0 (the plain bake). The table's cache key holds the disc; the second bake program comes from `EyePass.table_program(area=True)` |
| Twins | `lookdev_optics.eye_sclera_shadowed(..., area=False)`; `eye_optics.cap_directions`, `IRIS_AREA_SAMPLES` (`PROVISIONAL`), `iris_light_table_area` |
| Pass / viewport | `EyePass.program_key(..., area_diffuse)`: the marker `"AREA_DIFFUSE"` inserted before `sclera` (after the shadow's `True`) only with the effect - every key before as it was (S2-1 pattern; a string, so a 10-value key stays unambiguous); `program(...)` / `draw(..., area_diffuse=False)`. `Viewport._render_lookdev` passes `effects.area_diffuse` to the eye pass; `_lookdev_programs` lists the eye variants as 7-tuples (`+ area_diffuse`) over every reachable configuration, so `prepare_lookdev` / `lookdev_prepare_needed` compile the AREA eye programs - and, for an eye with an iris, the disc-mean bake - before the frame (I-10, no compile pause) |
| GUI | none: the existing „Weiches Licht“ switch now drives skin and eye (Q-EYE-2) |
| Experiment | `experiments/lookdev_diffuse_area/eye_parity_compare.py` (§26.5) |

Not touched: `LD_COMMON_SRC`, `LD_AREA_SRC`, `LD_SHADOW_SRC`, the skin's sources (every skin pin), the eye's
reflections (`cornea_reflection`, `key_reflection`, `film_reflection`, `ld_specular(_vis)`, `blinn_phong` - the test
compares their text), the eye look and its controls (Q-EYE-3), the eye's wrap (0, AD-038 I-6; Q-EYE-1), refraction,
anatomy, the Worklight and the Eye Lab (no `lookdev` → the define is never set), the scene format, `config/keymap.json`.

### 26.3 Where the build differs from the audit's proposal, and why

| # | Proposal | Built | Why |
|---|---|---|---|
| A1-1 | the refracted key in `iris_lit` with `ld_area_wrap(·, size / N_EFFECTIVE)` [H] | the table averaged over the key's disc instead; the refracted term stays `wrap_light` | measured [M-C] against the mean of 256 point keys over the disc (2,000-4,000 iris points, key 10-80° off the eye's axis, sizes 0.25-1): the band on the refracted direction changes nothing - the refracted key lies well above the iris's surface - while the central table misses the reference on 3-14 % of the points at sizes 0.25-0.5 and 35-39 % at size 1 (error > 0.05). The miss is the limbus's shadow inside the eye: where the key's path through the cornea ends. The 16-direction mean: 0-2 % at 0.25-0.5, 1.4-5.5 % at size 1 (one Lambert normalisation; the first run multiplied it twice). Gate: `test_eye_iris.py::test_the_disc_mean_table_lights_the_iris_as_the_dense_mean_over_the_disc` |
| A1-2 | one new define | plus a bake variant of the iris table | the table is the iris's key; without it the iris's visible hard edge stays |
| A1-3 | program key "longer only with the effect" | the marker is a string | `True` would make an AREA key and an LD_SHADOW key of the same length indistinguishable |

**Rule „surface“ for the eye's band (as proposed):** the eyeball casts shrunk to 0.9 (§25), so a ball point with
n·l > −0.44 sees past it; the band reaches n·l = −s (s = size × sin 40°) and passes −0.44 only above size 0.68, where
the band's light is ≤ 1.6 % of the key. The lifted lookup would cost a second 3 × 3 PCF and break the S2 invariant
(every key term scales with the key's colour, `eye_key_dimmed`); with the surface rule it holds with the band
(`test_the_eyes_sclera_twin_with_the_soft_light`, T26-4).

### 26.4 Tests (container, llvmpipe, 2026-12-01)

| # | Test |
|---|---|
| T26-1 sources / pins | `test_gl_eye_pass.py::test_the_soft_light_off_keeps_every_eye_pin_and_on_appends_the_skins_area_string`: Worklight (1,030 sources, incl. the plain table bake), LOOKDEV and LD_SHADOW pins unchanged with `area_diffuse=False`; `area_diffuse` without `lookdev` = the Worklight source; new pins `PINNED_AREA_SOURCES_SHA256` / `PINNED_LD_SHADOW_AREA_SOURCES_SHA256` (1,024 each); `LD_AREA_SRC` once, right after `LD_COMMON_SRC`, before `LD_SHADOW_SRC`; `lit` calls `ld_diffuse_area`; the same `uniform` lines; the five reflection functions character-identical; the area bake defines `IRIS_AREA_SAMPLES` and reads `u_key_cap`. Before the new pins: all 2,048 earlier shell sources compared character for character, 0 differing |
| T26-2 sclera, three keys × two sizes | `test_the_soft_light_lights_the_sclera_as_the_twin_and_softens_only_its_terminator[frontal / diagonal / lateral × 0.5 / 1.0]`: the GPU sclera = `eye_sclera_shadowed(..., area=True)` (p99 ≤ 3/255, mean < 1); against the frame without the effect the lit side (n·l ≥ s) is unchanged (≤ 1/255), nothing darker, and with the terminator in view > 30 % of the band's pixels > 3/255 brighter |
| T26-3 point key | `test_a_point_key_with_the_soft_light_is_the_eye_of_before`: every light at size 0 - the whole eye (look, iris, film) with the effect = without it within 1/255; the plain table bake |
| T26-4 shadow | `test_the_soft_lights_band_lies_under_the_keys_shadow_on_the_eye[0.5 / 1.0]`: under a plate the eye = the eye under a key of intensity 0 (≤ 2/255; the band goes with the key); without a blocker the sclera with the eye shadow = without it (p99.5 ≤ 1/255 for n·l > −0.40; p99 ≤ 3/255 over the whole sclera - the residual cut past −0.44) |
| T26-5 iris table | `test_the_iris_table_under_the_soft_light_is_the_mean_over_the_keys_disc[0.0 / 0.5]`: the baked table = `iris_light_table_area` over `iris_area_uniforms` (> 99 % of texels; half floats), = the plain table at size 0 (no area program created); baked once (a still frame does not rebake), GL state as found; the iris differs from the frame without the effect at 0.5, not at 0 |
| T26-6 precompile | `test_prepare_lookdev_compiles_the_soft_light_eye_and_a_frame_compiles_nothing`: with the effect `prepare_lookdev` compiles the eye's AREA program and the iris's disc-mean bake, the frame compiles nothing; switching the effect off compiles the program of before (one more) |
| twins | `test_lookdev_optics.py::test_the_eyes_sclera_twin_with_the_soft_light` (lit = `ld_diffuse_area` at wrap 0 + the GGX; full shadow = `eye_key_dimmed(values, 0)`; size 0 = the twin of before; off unchanged; never darker); `test_eye_iris.py`: `cap_directions` (on the cap, uniform: the mean cosine (1 + cos σ) / 2 exactly, centred), the disc-mean table of one direction = the plain table, the 16-direction table against 128 point keys (≥ 95 % of the points within 0.05; key 35-80°, sizes 0.5 / 1) |

Runs (GL files each in their own process under xvfb) — see §26.7.

### 26.5 The controlled comparison (Q-EYE-1) [M-C]

**Analytic (the twin `ld_area_wrap`, 10-90 % width of the diffuse transition):**

| Key size | Skin wrap 0.43 (Gollum_Head_08) | Eye before §26 | Eye with §26 | Gap left = the wrap alone |
|---|---|---|---|---|
| 0 | 43.7° | 23.9° | 23.9° | 19.8° |
| 0.16 | 43.7° | 23.9° | 24.4° | 19.3° |
| 0.45 | 47.0° | 23.9° | 29.5° | 17.5° (was 23.2°) |
| 1 | 59.7° | 23.9° | 42.5° | 17.2° (was 35.9°) |

(With Creature Skin's preset wrap 0.3: 11.6-13.7° left.) At the sizes Manu uses (0.16-0.45) the soft light is the
smaller part of the gap; the wrap is the larger one at every size.

**Rendered** (`eye_parity_compare.py`, Gollum_Head_08, Dramatic, shadow + eye shadow + dual lobe, key size 0.45, the
face view 720 × 540; mean linear luminance change against „S8 off“):

| Key | State | Skin | Eyes |
|---|---|---|---|
| diagonal (45° / 20°) | S8 skin only (before §26) | +0.0006 | 0 |
| | S8 + eye (§26) | +0.0008 | +0.0027 |
| | S8 + eye, skin wrap 0 | −0.0401 | +0.0027 |
| side (90° / 12°) | S8 skin only | +0.0052 | 0 |
| | S8 + eye (§26) | +0.0055 | +0.0116 |
| | S8 + eye, skin wrap 0 | −0.0651 | +0.0116 |
| | S8 + eye, „Weicher Schatten“ on | +0.0039 | −0.0246 |

By eye on the sheets: §26 brightens the eye's band past the terminator slightly (side key most), the face around it is
unchanged; skin wrap 0 changes the whole face far more than §26 changes the eye. **Result for Q-EYE-1 [O]:** the
wrap carries most of the difference; whether the eye should have its own small wrap stays Manu's decision as an eye
material value (not the skin's).

### 26.6 Remaining differences between skin and eye (found here, not changed by A1)

1. **The skin's wrap** (above): a material property, Q-EYE-1.
2. **The eye's received key shadow at a grazing key with „Weicher Schatten“ off [M-C]:** under the side key the nose's
   shadow on the left eyeball shows large stair steps (rows 1-5 of the side sheet), the skin beside it does not. It is
   the S1 map at its effective resolution (315 texels at size 0.45) read by the eye's 3 × 3 PCF at a grazing angle;
   the skin hides the same texels under its lifted wrap lookup. With „Weicher Schatten“ on (the map at full
   resolution) the steps are gone and face and eyes read as one lit head (row 6). No change here; for the practical
   test S9 on.
3. **The eye's own shadow on the iris's crescent (since §25) [M-C]:** with an iris look and a strongly lateral key
   (110°, camera at 20°) the eye-shadow lookup darkens 12.7 % of the iris pixels by up to 25/255 - exactly the crescent
   opposite the key, which the refracted key should light. Cause: the iris uses the visibility of its shell point
   (§5's named approximation), and since §25 the shrunk eyeball shadows shell points that face away from the key
   (n·l < −0.44). Same with „Weiches Licht“ off. A fix (e.g. the iris's lookup excluding the own eyeball, or at the
   cornea's entry point) is a separate S2 / §25 correction, not part of A1. **Fixed by §27 (2026-12-01).**
4. **Cornea and film highlights** keep their own controls (Q-EYE-3): the key highlight on the cornea does not grow
   with the studio key's size; the eye look's „Weichheit“ of the highlight decides.

### 26.7 Runs

| Command | Result |
|---|---|
| `xvfb-run -a python -m pytest tests/test_gl_eye_pass.py -q` | 150 passed (137 before + 13 new) |
| `xvfb-run -a python -m pytest tests/test_gl_lookdev_shadow.py` / `_parity` / `_pass` / `_quality` / `_stored` / `_accum` / `_cube` / `_maps` / `_regions` (each alone) | 47 / 9 / 13 / 20 / 18 / 15 / 13 / 9 / 9 passed |
| `python -m pytest tests/test_lookdev_shaders.py tests/test_lookdev_optics.py tests/test_eye_iris.py tests/test_gui_lookdev_model.py tests/test_lookdev_persistence.py tests/test_lookdev_quality.py -q` | 216 passed |
| `xvfb-run -a python -m pytest tests/test_lookdev_room.py tests/test_lookdev_session.py tests/test_view_state.py tests/test_gui_lookdev_window.py tests/test_application_eye.py -q` | 40 passed |
| `xvfb-run -a python -m pytest experiments/lookdev_diffuse_area/tests experiments/drag_cost/tests/test_probe_lookdev_room.py experiments/lookdev_progressive/tests -q` | 95 passed |
| `xvfb-run -a python -m pytest -q` (the default trees, `pytest.ini`) | 8,763 passed, 8 skipped (environment skips of the combined run; the GL files above each alone, all green) |

**Cost [E]:** the shell's change is arithmetic on the eye's pixels only (no fetch, no uniform). The soft-light iris
table bakes 16 × the paths of the plain one (64² texels × 16 directions × 3 paths with the crescent), only when the
key, the eye or a value changes - during a light drag every frame. Reference-PC row open: `probe_lookdev_room.py`'s
`lookdev +area` with eyes shown, and a key drag with an iris look (target: within §2.5's +0.5 ms).

### 26.8 Practical test A1 (`scenes/Gollum_Head_08.mirai.json`, about 15 minutes)

LookDev, studio **Dramatic**, Creature Skin as saved, „Schatten“, „Augen-Schatten“, „Doppel-Glanz“ an.

1. **Key diagonal (≈ 45° / 20°) und seitlich (≈ 90° / 10°), Weichheit 0.16 / 0.45 / 1**, jeweils „Weiches Licht“
   aus / an. Erwartet: an → der Übergang ins Dunkle auf dem Augapfel wird mit der Weichheit breiter, wie auf der Haut
   daneben; auf der Lichtseite des Auges ändert sich nichts.
2. **Iris bei seitlichem Key:** die Kante, an der der Limbus die Iris abschattet, wird mit der Weichheit weicher; die
   Sichel gegenüber dem Key bleibt.
3. **Hornhaut-Reflex und Tränenfilm:** unverändert gegenüber „Weiches Licht“ aus (Größe, Lage, Helligkeit).
4. **„Weicher Schatten“ an** (seitlicher Key): keine Treppenstufen im Nasenschatten auf dem Auge; Gesicht und Augen
   wirken wie ein beleuchteter Kopf (§26.6 Punkt 2).
5. **Wrap-Vergleich (Q-EYE-1):** Creature Skin einmal mit Wrap 0.43, einmal mit 0 (Material, „Wrap“). Wirkt das Auge
   mit Wrap 0 stimmiger zum Gesicht? Das entscheidet, ob das Auge einen eigenen Wrap-Wert bekommen soll.
6. **Seitlicher Key, Iris-Look:** ist die Sichel gegenüber dem Key mit „Augen-Schatten“ an sichtbar dunkler als aus?
   (§26.6 Punkt 3, ein getrennter Befund; behoben durch §27, Praxistest §27.6.)
7. **Umschalten** von „Weiches Licht“: höchstens ein Bild mit der Statuszeile, kein Ruckeln danach.

**Open questions for Manu [O]:**
- **Q-A1-1:** A1 visuell angenommen? (Danach erst AD-040 Stufe 3, §15.12.) **Entschieden (Manu, 2026-12-14 (chat, entered by the agent)): „A1 –
  visuelle Abnahme: bestanden.“** Damit ist die A1-Bedingung von AD-040 §15.12.2 Punkt 8 erfüllt; Stufe 3 wartet
  weiter auf E-5 mit Augen (§15.12.4). Die Messzeile auf dem Referenz-PC (§26.7) ist weiter offen.
- **Q-A1-2 (= Q-EYE-1):** nach Punkt 5 - eigener Wrap für das Auge (ein Augen-Materialwert), oder Wrap 0 lassen?
  **Entschieden (Manu, 2026-12-14 (chat, entered by the agent)): „Eye Wrap: eigene, unabhängige Einstellung. Startwert bleibt 0.0, später am
  Gollum-Modell abstimmen.“** Nicht gebaut: heute hat das Auge den festen Wrap 0; ein eigener Augen-Wrap-Wert ist ein
  späterer kleiner Schritt (Startwert 0.0 = das heutige Bild).
- **Q-A1-3:** §26.6 Punkt 3 (die Sichel im Eigenschatten) als eigene S2/§25-Korrektur vor Stufe 3?


## 27. The iris's key looked up where it enters the cornea (§26.6 point 3, 2026-12-01)

**Decision (Manu, 2026-12-01):** „crescent fix in new session“ - §26.6 point 3 as its own correction slice, before
AD-040 Stage 3 (which stays unbuilt, AD-040 §15.12).

**Kurzfassung (Deutsch):** Bei seitlichem Key (≈ 90–110°) und Iris-Look wurde mit „Augen-Schatten“ die Sichel auf der
Iris dunkel - genau die Seite gegenüber dem Key, die das durch die Hornhaut gebrochene Licht hell machen soll. Grund:
Die Iris fragte die Schattenkarte an „ihrem“ Hornhautpunkt vor ihr (in Blickrichtung). Über der Sichel zeigt dieser
Punkt vom Key weg und liegt seit §25 im Schatten des eigenen (geschrumpften) Augapfels. Jetzt fragt die Iris dort, wo
ihr Key-Licht tatsächlich in die Hornhaut eintritt: vom Irispunkt aus entlang der gebrochenen Richtung (aus der
Key-Tabelle der Iris) bis zur Hornhautoberfläche. Dieser Punkt zeigt zum Key, der eigene Augapfel verschattet ihn nie;
Lider, Nase oder eine Platte davor verschatten ihn weiter. Ergebnis: ohne Hindernis ist Iris und Limbus mit
„Augen-Schatten“ an pixelgleich zu aus (gemessen 0/255), die Sichel bleibt. Sichtbare Nebenwirkung, physikalisch
richtig: der Lid-Schatten auf der Iris liegt bei hohem Key etwas tiefer und ist kräftiger als vorher (die Iris liegt
ein paar Millimeter hinter der Hornhaut, ihr Licht tritt weiter oben ein). Sklera, Reflexe, Haut: unverändert.

### 27.1 Cause [V] [M-C]

- `eye_shaders.py` `main()`: one `ld_key_vis = ld_key_visibility(v_world_pos, to_world(normalize(p)), ...)` per
  fragment at the shell point with the eyeball's normal, used by every key term, `iris_lit` included (§5's named
  approximation, §17.2).
- Since §25 the eyeballs cast, shrunk to `EYE_CASTER_SCALE = 0.9`: a shell point with n·l < −0.44 is shadowed by its
  own eyeball. Under a side key the cornea's shell points over the crescent face away from the key → vis ≈ 0 →
  `iris_lit` multiplied the refracted key (`u_key_color * (ld_key_vis * k)`) by ~0.
- Reproduced (T27-1 below, before the fix; `_s2_eye("soft")`, key 110° / 10°, size 0.1, camera yaw 20°, no blocker):
  13.9 % of the iris pixels > 4/255 darker with the eye shadow than without (max 36), the limbus 28 % (max 8); with
  „Weiches Licht“ (size 0.5) 15.8 % (max 45) / 34 % (max 12). At 90° ≤ 5/255 (none > 4).

### 27.2 What changed

| Where | Change |
|---|---|
| `SHELL_FRAGMENT_BODY` (`#ifdef LD_SHADOW` inside `#ifdef IRIS`) | `float ld_iris_vis` and `ld_iris_key_visibility(hit)`: the table's refracted direction `d` at the iris point (eye-local, toward the key, as `iris_lit` reads it), `hit + s·d` to the cornea's anterior sphere (from inside: the far root, `sphere_entry`), `ld_key_visibility` there with the cornea's normal `normalize(e − ant)` |
| `main()` | `ld_iris_vis = ld_key_vis` after the shell lookup (the iris seen through the sclera's band keeps it); in the cornea branch after `trace_cornea` and before the first per-pixel branch: `if (u_iris_key > 0.0) ld_iris_vis = ld_iris_key_visibility(...)` - the iris hit, or with `LIMBUS_LEVEL >= 3` for a limbus pixel the iris behind the tissue (`deep_hit`) |
| `iris_lit` (both `LD_SHADOW` arms, plain and `AREA_DIFFUSE`) | `u_key_color * (ld_iris_vis * k)` instead of `ld_key_vis`: the direct and the refracted part of the iris's key, as before one factor |
| Pins | `PINNED_LD_SHADOW_SOURCES_SHA256` and `PINNED_LD_SHADOW_AREA_SOURCES_SHA256` re-pinned with a comment (old values named). Compared character for character against `186acbf` over all 4,096 `shell_sources` argument combinations: only the 256 with IRIS (look + iris) **and** LD_SHADOW (lookdev + ld_shadow) differ; Worklight, LOOKDEV, AREA pins, the iris-table bakes and the parity sources unchanged |

**Derivatives:** `ld_key_visibility` takes screen derivatives of its map point (the receiver-plane slope). The call
sits in the cornea branch, which is decided per triangle (`gl_PrimitiveID`); GL forms a 2 × 2 quad from fragments of
one primitive (helper invocations included), so the branch is quad-uniform - the same rule the branch's existing
implicit-derivative `texture()` calls rely on. The `u_iris_key` gate is a uniform. Inside the branch the call comes
before any per-pixel branch (`kind`, pupil, deep). Verified, not assumed: T27-4 checks the placement in the source, and
T27-3 renders a plate edge across the iris under the lateral key with no speckle (0 isolated pixels).

**Not changed:** `EYE_CASTER_SCALE`, §25's casting, the skin shaders, `LD_SHADOW_SRC`, the eye look values, the
sclera, the limbal tissue's own `lit` (it lies on the cornea's surface, where the shell point is its point), the
cornea / film reflections and the sclera's GGX (on the shell point, where they are), the program keys, `prepare_lookdev`.

### 27.3 Decisions and deviations

| # | Brief / option | Built | Why |
|---|---|---|---|
| C27-1 | (a) the cornea's entry point, or (b) the own eyeball excluded from the iris's lookup | (a) | (b) needs a second map (or an id channel) per frame; (a) is one more 3 × 3 lookup on the iris's pixels and is also the physically right point for lids and nose: the light to the iris crosses the cornea there |
| C27-2 | the entry point on the cornea's real two surfaces | the anterior sphere along the table's `d` | V2's refraction is one surface (`N_EFFECTIVE`); the path inside is straight, so the anterior sphere along `d` is V2's entry; for V3 a fraction of a mm off - far below a map texel at the eye's size |
| C27-3 | the iris without a table (no `IRIS`, or `u_iris_key <= 0`): decide | unchanged (shell point) | without the table the iris's key is the direct Lambert on the cone's normal, not a path through the cornea, so there is no entry point to look up. Measured (the plain eye, key 70-130°): only 80-90° show a residual, ≤ 1 % of the iris pixels, max 13/255, limbus max 7/255; 0 at 70° and from 100° on. A further lookup on every eye with the shadow is not worth that (remaining difference, §27.5) |
| C27-4 | the iris seen through the sclera's translucent band (`sclera_through`) | keeps the shell point's answer | its lookup would have to run on every sclera pixel (the band's test is per pixel, a call inside it is not quad-uniform); the band's share of the colour is small and its far side is in the eyeball's shadow anyway |
| C27-5 | NumPy twin | none added | the twin of the S2 scaling (`lookdev_optics.eye_key_dimmed`: every key term times the visibility) is unchanged; which point is looked up has no twin (the map is GPU-only) - the gates are the GL tests below |

### 27.4 Tests (container, llvmpipe, 2026-12-01; `tests/test_gl_eye_pass.py`, only added - every earlier test unchanged)

| # | Test |
|---|---|
| T27-1 | `test_the_eyes_own_shadow_leaves_the_iris_crescent_lit[90 / 110 × area off / on]`: no blocker, the floor casting, key 90° / 110°, elevation 10°: iris and limbus with the eye shadow = without it (≤ 2/255; measured 0 in all four), the crescent (the iris's far half from the key) > 3/255 brighter than the near half in both frames. Failed before the fix at 110° (above) |
| T27-2 | `test_a_lid_over_the_cornea_still_shadows_the_iris[area off / on]`: a plate over the cornea's upper half (the lid's overhang), the S2 key (30° / 65°): > 30 % of the upper iris > 8/255 darker, < 5 % of the lower; with the eye shadow off the lid leaves the iris unchanged (S1) |
| T27-3 | `test_a_plate_edge_under_a_lateral_key_crosses_the_iris_cleanly[90 / 110]`: a plate edge through the eye's front across the key: every iris pixel between the lit and the dark frame (±2), > 5 % near each (measured 47-49 % each), no isolated pixel in the key's share (measured 0) |
| T27-4 | `test_only_the_iris_shadow_variants_change_and_the_lookup_sits_before_any_per_pixel_branch`: without IRIS no `ld_iris`; with it the call once per `LIMBUS_LEVEL` arm, after the trace, before `if (kind == KIND_LIMBUS)`, gated by `u_iris_key`; `iris_lit` reads only `ld_iris_vis` |
| unchanged, green | `test_a_blocker_between_key_and_eye_darkens_every_key_term[plain / soft / point]` (full plate = key 0 for every term, the iris included; the half plate's edge crosses the eye), `test_the_eyeball_casts_the_keys_shadow_shrunk`, `test_eye_shadow_or_shadow_off_is_the_s1_eye`, the §26 tests (T26-4: full shadow with the band), the GL-state and precompile tests (`test_ld_shadow_programs_draw_and_leave_the_gl_state_clean`, `test_prepare_lookdev_compiles_...`) |

**Gollum_Head_08 (scratch probe; the face 720 × 540, Dramatic, shadow + dual lobe, key size 0.2; share of the
29,316 eye pixels > 4/255 darker with „Augen-Schatten“ than without):**

| Key | before (`186acbf`) | after | By eye |
|---|---|---|---|
| 110° / 10° | 20.3 % (S8 on: 25.6 %) | 18.6 % (22.9 %) | the right eye's crescent, gone before, is back; the nose's shadow on the left eye as before |
| 90° / 12° | 34.7 % (37.5 %) | 36.8 % (39.8 %) | the left iris's key enters through the nasal cornea, which lies in the nose's shadow: that iris is a little darker |
| 30° / 60° (high) | 16.0 % (17.4 %) | 32.6 % (33.4 %) | the upper lid's shadow on the iris reaches further down and is stronger - the iris lies a few mm behind the cornea, its light enters higher up, closer to the lid (the parallax §17.2 named) |

`experiments/lookdev_diffuse_area/eye_parity_compare.py` (all its states have the eye shadow on), before / after:
the sheets differ on the irises only (2,359-8,890 pixels per row, the difference image shows no skin or sclera pixel;
the nose-shadowed left iris under the side key, the right eye's upper iris with S9); the eyes' mean luminance change against „S8 off“ +0.0027 → +0.0028
(diagonal), +0.0116 → +0.0111 (side).

### 27.5 Runs and cost

| Command | Result |
|---|---|
| `xvfb-run -a python -m pytest tests/test_gl_eye_pass.py -q` | 159 passed (150 before + 9 new) |
| `tests/test_gl_lookdev_shadow.py` / `_stored` / `_quality` / `_accum` / `_cube` / `_pass` / `_parity` / `_maps` / `_regions` (each alone, xvfb) | 47 / 18 / 20 / 15 / 13 / 13 / 9 / 9 / 9 passed |
| `xvfb-run -a python -m pytest tests/test_lookdev_{optics,shaders,quality,room,session,persistence}.py tests/test_eye_{iris,object,sclera,gaze,lab}.py tests/test_application_eye.py tests/test_gui_eye_model.py tests/test_gui_lookdev_model.py -q` | 360 passed |
| `xvfb-run -a python -m pytest tests/test_lookdev_room.py tests/test_lookdev_session.py tests/test_view_state.py tests/test_gui_lookdev_window.py tests/test_application_eye.py -q` | 40 passed |
| `xvfb-run -a python -m pytest experiments/lookdev_diffuse_area/tests experiments/drag_cost/tests/test_probe_lookdev_room.py experiments/lookdev_progressive/tests -q` | 95 passed |
| `xvfb-run -a python -m pytest -q` (the default trees) | 8,772 passed, 8 skipped (the GL files above each alone, all green) |

**Cost [E]:** on an eye with an iris look and the eye shadow on, every pixel of the corneal cap (iris, pupil, limbus)
pays one more `ld_key_visibility` - 9 bilinear-compare fetches, one table fetch and the derivatives; the sclera and every
other variant nothing. That doubles the shadow's fetches on the cap's pixels, a small part of the eye's pixels. A
reference-PC row is open (S2's `lookdev +shadow +eyes` with an iris look; target: within §2.5's +0.5 ms).

**Remaining difference:** the iris without a key table (C27-3: 80-90° keys, ≤ 1 % of the iris pixels, ≤ 13/255) and
the iris through the sclera's band (C27-4) keep the shell point's answer.

### 27.6 Practical test (`scenes/Gollum_Head_08.mirai.json`, iris look as saved, about 5 minutes)

LookDev, **Dramatic**, „Schatten“ an.

1. **Key seitlich 90–110°, Elevation ≈ 10°**, „Augen-Schatten“ aus / an (auch mit „Weiches Licht“). Erwartet: die
   Sichel auf der Iris gegenüber dem Key bleibt mit „Augen-Schatten“ an so hell wie aus; der Nasenschatten auf dem
   Auge bleibt.
2. **Key hoch (≈ 30° / 60°)**, „Augen-Schatten“ aus / an. Erwartet: das Oberlid legt weiter einen Schatten auf die
   obere Iris - jetzt etwas tiefer und kräftiger als vorher (die Iris liegt hinter der Hornhaut). Wirkt das richtig,
   oder zu stark?

**Open question [O]:** **Q-27-1:** Lid-Schatten auf der Iris bei hohem Key so (Punkt 2) angenommen? **Manu,
2026-12-14 (chat, entered by the agent): „§27 – Crescent-Fix: scheint zu passen.“** The reference-PC row (§27.5) stays
open.

---

## 28. Fix — no cube is a render target any more (2026-12-05)

**Report (Manu, 2026-12-05) [M-RPC]:** on the reference PC (GeForce 9800 GTX+, 512 MiB, legacy driver) two crashes in
the room:
1. `Gollum_Head_09_angry_test`, LookDev entered with „Neutral Inspection“ (status „3 Shader in 0.1 s vorbereitet“),
   then the NVIDIA dialog „An application has requested more GPU memory than is available … Error code: 6“;
2. the default head scene, LookDev entered, studio switched to „Soft Studio“: `GLException (0x1282)`
   (`GL_INVALID_OPERATION`) raised by `restore_gl_state` in `gui/imgui_layer.py` - the first errchecked pyglet call
   after imgui's C++ backend, so the error was left behind before it, not made by that call.

**Container findings [V] [M-C]:**
- the room's GL allocations, counted call by call in the real `main.py` with the panels on the reported scene, steps and
  camera: 39 MB textures (63 MB with „Maximal“), constant over 30 s, the largest single allocation 16 MB - no leak, no
  oversized request. Memory is not the cause.
- the same steps on llvmpipe (`MESA_DEBUG=1`, `glGetError` after imgui's new frame and render) leave no GL error: the
  defect is the card's.
- common to both reports: the cube prefilter (entry: the first build; preset switch: a rebuild). Until now it rendered
  into a *scratch cube* through an FBO and copied it - the copy fixed the sampling (§11.1 run 5, case M: 5 frames,
  one build), but a cube was still a render target; the driver defect of run 4 / 5 is exactly „after an FBO-rendered
  cube, later draws fail“. A rebuild and the panel's draws were never part of that check.

**Change:** `EnvCube.update` renders every face of every level into one 2D RGBA16F target (128², its own FBO), reads it
back with `glReadPixels` (RGBA float) and uploads it into the fresh cube the skin samples; the feature check
`cube_rgba16f` checks the same (a 2D RGBA16F target complete, a cube allocated) and attaches no cube either. 2D RGBA16F
render targets work on the reference PC (AD-040 §15.1 E-3: the accumulator, 600 frames, 0 errors). The cube's texels
are unchanged: old vs new read-back, all four presets at 64 and 256 samples, max difference 0.0 [M-C]. Cost: the same
draws; one 2D target instead of a scratch cube with mips.

**Tests:** `tests/test_gl_lookdev_cube.py::test_no_cube_is_ever_a_render_target` (prefilter, rebuild and feature check
attach only `GL_TEXTURE_2D`, no GL error); the 13 cube tests and the other LookDev GL tests unchanged and green.

**Practical test (Manu, reference PC, about 5 minutes) [O]:**
1. Open the default head scene, open LookDev, switch the studio through all four presets twice. Expected: no crash, no
   traceback; each switch shows „LookDev: Umgebung wird vorbereitet …“ for a frame.
2. Open `scenes/Gollum_Head_09_angry_test.mirai.json` as in report 1 (Auge_Rechts, eye preview, ›Kamera 4‹ and back),
   open LookDev, leave it open a minute. Expected: no NVIDIA dialog.
3. If either still fails: the traceback or dialog text, and which step.

**Q-28-1 answered [O] (Manu, 2026-12-05):** „es hat beide Abstürze behoben“ - both crashes are gone on the reference PC.

### 28 addendum — imgui's native render isolated, its GL error no longer fatal (2026-12-07)

**Report (Manu, 2026-12-07) [M-RPC]:** the default head scene crashes again on the first studio switch after LookDev's
entry (`RuntimeError: GL error 0x0502 at checkpoint: after imgui's own GL render`); `Gollum_Head_09_angry_test`
survives three switches. The diagnostic checkpoints (commits f40e624, ebc4dad) put the error *inside*
`opengl3_render_draw_data`: the checkpoint right before it was clean, no sampler object was bound. The cube-name and
scratch-target fixes of the same day (15648cd, 7f8f575) did not change it.

**Container findings [V] [M-C]:** the reported steps (default head, room entry, all four presets twice, the panels on)
on llvmpipe with every texture / VAO / buffer / FBO / sampler `glGen*` / `glDelete*` traced: no delete of a name that is
not live, no GL error; at imgui's entry the bound program, VAO, array buffer and unit 0's 2D texture are live objects.
Not reproducible here - the defect needs the reference PC's driver.

**What imgui does unchecked:** it `glGet`s the program, unit 0's 2D texture and sampler, the VAO and the array buffer
at entry and re-binds them at its end. A name that is no longer an object by then (deleted while still bound elsewhere
in the object space, a program flagged for deletion) fails that re-bind with GL_INVALID_OPERATION in native code; the
next pyglet-checked call then raised and ended the app.

**Change (`gui/imgui_layer.py`):** `isolate_gl_bindings()` hands the backend unit 0 with no texture and no sampler, no
program, VAO, array or pixel-unpack buffer; `restore_isolated_bindings()` re-binds each saved name only if it is still a
live object (`glIs*`, the check imgui itself does for the program, its #6220) - a stale one stays 0; `restore_gl_state`
does the same for program / VAO / array buffer. Any GL error flag left pending before or after imgui's render is
cleared and printed **once** as a `[gl] …` line (codes, stale bindings, what imgui was handed, imgui's textures with
`glIsTexture`) - the app goes on. The checkpoints, the sampler scan and the cube rebuild's `[diag]` print are removed.

**Tests:** `tests/test_gui_imgui_window.py::test_layer_survives_a_gl_error_left_pending_and_reports_it_once`,
`::test_isolated_bindings_restore_only_live_names`; the GL-state tests of the layer and the LookDev window green.

**Practical test (Manu, reference PC) [O]:** the default head scene, LookDev, all four presets twice; then Gollum the
same. Expected: no crash. If a `[gl] …` line appears in the console, send it: it names whether the error came from a
stale binding (then fixed by this change) or from imgui's own texture / draw (then the next step is there).

**Practical test answered [O] (Manu, 2026-12-07):** „kein Crash mehr“ - default head, all four presets twice, no crash.
The one report line named the cause: `[gl] stale bindings not restored: array_buffer=45` (bindings before the panels
`texture_2d 8, program 0, vao 5, array_buffer 45`; imgui's atlas, texture 6, live) - the `GL_ARRAY_BUFFER` binding at
the frame's end named a buffer that no longer existed, and imgui's unchecked re-bind of it was the GL_INVALID_OPERATION.
No GL error was left by imgui's own render. Open (not blocking): which buffer is deleted while still bound on that driver
(likely a pyglet vertex list / buffer freed after the frame's last draw bound it); the guard covers it either way.

## 29. The eye in the skin's light: its own wrap, fill / rim / environment behind the lids (2027-01-02)

**Report (Manu, 2027-01-02) [O]:** „das augen shading passt noch nicht so richtig zum skin shading/beleuchtung.
überprüfe das mal“. **Decision (card, same day) [O]:** „Lidschatten und weicher Übergang“, with the wrap's start value at
0.2 (replaces the start 0.0 of Q-A1-2; the own setting decided there is built here).

### 29.1 Cause [V] [M-C] (two Gollum heads, saved studio and presets, main 3559e54)

1. Only the key was kept off the eye by the lids. Fill and rim lit it through them (locally up to 116 / 255 on the eye,
   Dramatic - so AD-040 §15.17 O-3's „≤ 2.3 / 255“ does not hold for the eye itself), and the environment was drawn at
   full strength where the sclera at the lid rim sees about half of it (mean openness within 4 px of the rim 0.62 on
   `Gollum_Head_08`, 0.49 on `Gollum_Head_09`).
2. The eye's diffuse light ended hard (wrap 0) beside a head skin of wrap 0.43 with a warm tint.
3. Not a cause: working frame against idle image on the eye (mean difference ≤ 3 / 255).
4. Found beside it, **not changed**: the cornea's and the film's key highlight carries `KEY_IRRADIANCE` 3.0 (about pi),
   the skin's and the plain sclera's highlight a factor 1. Aligning them changes the skin gloss Manu accepted.

### 29.2 What is built

- `EyeLook.wrap: float | None` (0..1; `None` = the room's start value `EYE_WRAP_START` 0.2), Eye Lab slider
  „Schattenübergang weich (LookDev)“, undoable. Scene format **26** only when it is set; refused below. It acts on the
  sclera, in the working frame and the idle image; the iris keeps its own key terms; the Worklight is unchanged.
- In a sample of „Maximal“ (and 64 / 128): fill and rim by the existing atlas (AD-040 §15.17), the diffuse environment
  by `EyeEnvMaps` - four depth maps of 512² per sample (one atlas, unit 9, about 4 MiB) fitted to the eyeballs, from
  `eye_env_directions`; 16 samples = 64 directions over the hemisphere around the gaze, cosine-weighted per pixel.
  The eyeballs themselves cast shrunk as for the key (§25).
- Eye shader defines `EYE_LIT` (wrap and / or occlusion) and `EYE_OCC`; without them every source is the one before (all
  pins unchanged). Programs and maps are prepared on entry.

### 29.3 Choices made here (`PROVISIONAL`)

| # | Choice | Why |
|---|---|---|
| E29-1 | the wrap's tint is fixed (1.0, 0.65, 0.5), the skin's family | one slider; a colour control belongs to the eye-material step |
| E29-2 | the occlusion belongs to „Augen-Schatten“; off = unoccluded; `MIRAI_LD_NO_OCCLUSION=1` switches it off too | no further switch |
| E29-3 | it rides on the jittered key: dropped by the idle ceiling, the lids shade only the key again (O-6); since AD-040 §15.19 that needs a sample above 1.6 s | as the skin's |
| E29-4 | the environment's **reflection** is not occluded (the look's „Lid-Band“ remains its control) | one visibility per pixel is no answer for a mirror direction; the lid rim is therefore slightly brighter than in the image Manu chose from |
| E29-5 | eyes facing apart share the hemisphere of the first eye's gaze | one atlas for all eyes |
| E29-6 | the look's `lid_shadow` still multiplies on top | it is 0 in both heads; set by hand before, it now darkens twice in the idle image |

### 29.4 Checks (container, llvmpipe)

- Against a brute-force reference, wrap 0, the eye's pixels (mean signed / 99 % of the differences, / 255): Head_08 own
  studio 0.2 / 3.2, Head_08 Soft Studio 1.3 / 6.5, Head_09 own studio 1.9 / 22, Head_09 Dramatic 0.1 / 3.3. The
  reference also occluded the reflection (E29-4), the likely main part of the rest.
- Head_08, own studio, occlusion off and wrap 0: pixel-identical to before.
- `tests/test_gl_eye_light.py` (new), `tests/test_eye_object.py` (format 26). Changed tests: the twin tests of the
  sclera set wrap 0 (the twin has none), program-key tests ignore the wrap marker, „first unknown version“ is 27.

### 29.5 Cost and practical test [O]

**Not measured on the reference PC.** Each sample adds four small depth passes of the casters. About 2 minutes, NVIDIA
„Maximale Leistung bevorzugen“:

```
python experiments\lookdev_progressive\probe.py --rows s2 | Tee-Object -FilePath lookdev_eye_s2.txt
```

Praxistest (`scenes/Gollum_Head_08.mirai.json`, dann `Gollum_Head_09_angry_test`, etwa 10 Minuten; LookDev, Augen
sichtbar, „Augen-Schatten“ an, „In Ruhe verfeinern“ an, Ruhe-Qualität Maximal):
1. **Ruhebild:** Kamera loslassen und „Fertig“ abwarten. Das Augenweiß wird unter dem Oberlid und in den Augenwinkeln
   dunkler und sitzt in der Höhle, statt zu leuchten. Beim Bewegen ist es wie bisher heller: stört der Wechsel?
2. **Preset Dramatic:** Fill und Rim scheinen in Ruhe nicht mehr durch die Lider.
3. **Eye Lab → „Schattenübergang weich (LookDev)“:** 0 = harte Kante wie bisher, Start 0.20. Welcher Wert passt zur Haut?
   Strg+Z nimmt ihn zurück, Speichern und Laden behält ihn.
4. **Statuszeile:** Steht dort „ohne Wandernder Key“, ist der Lidschatten von Fill, Rim und Umgebung aus. Dann bitte die
   Zahl in Klammern melden.
