# Eye LookDev, artistic enhancement: audit and creative concept (Gollum reference)

**Status:** Discovery, 2026-12-11, at `ded84c3` (branch `ccr-6b32f75a-65347u`). Research and planning only: **no code was
changed and no decision is made here**. English, with a German summary for Manu. The decisions are in §8.

**Question (Manu's brief, 2026-12-11):** Gollum's eyes in the films look realistic yet almost luminous, with a visual
presence beyond purely physical lighting. Which small artistic interventions, inside Mirai's existing eye system and
render architecture, would make the eyes feel more alive, expressive and faithful to the film reference, without making
them glow and without destroying the physical baseline?

**Tags** (as in the earlier eye assessments):
- [V] verified in the code at `ded84c3`;
- [C] computed or rendered in the container (llvmpipe, software GL: pictures are indicative, timings are not);
- [RPC] measured earlier on the reference PC (Q9550, 9800 GTX+, GL 3.3), quoted from the results files;
- [E] estimate;
- [H] hypothesis;
- [P] proposal;
- [O] open decision for Manu.

**Evidence produced for this report** (scratch scripts outside the repository; nothing in `src/` ran modified):
- the catchlight geometry of every studio preset on Gollum's cornea (§1.5, Appendix A);
- headless LookDev renders of `scenes/Gollum_Head_09_angry_test.mirai.json`: four presets, the saved look against the
  same look with the lid band at 0 (`eye_artistic_assets_2026-12-11/`).
- **Caveat:** the scene's imported iris image is not in the repository (phase 5, option B: Manu's photo stays local), so
  the renders show the **procedural iris**. The renders show where highlights appear, not how the real iris looks.

---

## Kurzfassung für Manu (Deutsch)

- **Der größte Befund ist kein fehlender Effekt, sondern ein fehlender Glanzpunkt.**
  - Im LookDev erzeugt nur das Key-Licht einen Glanzpunkt auf der Hornhaut. Fill und Rim spiegeln sich dort nie.
  - Die Studio-Rechtecke spiegeln sich, aber nur mit etwa 2–4 % (Fresnel) ihrer schwachen Helligkeit: kaum sichtbar.
  - Der Key-Glanzpunkt wird im gespeicherten Gollum-Look vom Lid-Band verdeckt (`lid_band` 1.0, Wimpern-Konstanten
    eines Menschen). Im LookDev kann ihn zusätzlich der Schatten von Braue oder Lid nehmen; in den Test-Renders war
    aber das Lid-Band die Ursache.
  - Ergebnis: in 3 von 4 Studio-Vorlagen hat Gollum **gar keinen** Glanzpunkt (gerechnet und gerendert, Abb. 1). Mit
    `lid_band` 0 hat er in allen vier einen.
  - Ein Auge ohne Glanzpunkt wirkt tot, egal wie gut Iris und Lederhaut sind. Das passt zum Eindruck „nicht lebendig“.
- **Erster Schritt ohne Code (Experiment E0):** den Glanzpunkt-Befund im Praxistest bestätigen:
  - `lid_band` senken bzw. die Lidkante (`lid_upper`) an die echte Lidlinie legen;
  - den Key tiefer stellen (≤ 25–30° Höhe);
  - Augen-Schatten an / aus vergleichen.
- **Rangfolge nach künstlerischem Wert** (§3):
  1. Glanzpunkte: alle drei Lichter spiegeln sich auf der Hornhaut (physikalisch korrekt, fehlt heute); optional ein
     „Augenlicht“ (künstlerisch, nur für die Augen, kamerabezogen);
  2. Iris-Leuchtkraft: eine Iris-Farbkorrektur (Helligkeit / Sättigung, physikalisch unbedenklich, weil Material) und
     ein dezentes „Iris-Licht“, das nur im Dunkeln ausgleicht;
  3. Tränensaum am Unterlid;
  4. Lidschatten und Lid-Band folgen den Lid-Reglern (Ausdruck);
  5. stärkere Umgebungsspiegelung;
  6. Iris-Detail aus der vorhandenen Höhe;
  7. Lederhaut zu den Augenwinkeln dunkler;
  8. Pupille als Animationskanal (Sméagol / Gollum).
- **Trennung physikalisch / künstlerisch** (§2):
  - Materialkorrekturen bleiben physikalisch, weil das Auge weiter richtig auf Licht reagiert.
  - Augen-Lichter sind echte, aber nur mit dem Auge verknüpfte Lichter.
  - Bildbearbeitung (Glow, lokaler Kontrast im Bild) wird abgelehnt.
  - Alle Akzente sind bei 0 neutral, also bit-identisch zum heutigen Auge, mit einem A/B-Schalter „Akzente zeigen“.
- **Kosten:** fast alles sind Uniforms oder wenige Rechenschritte in vorhandenen Zweigen, ohne neuen Pass und ohne neue
  Textur.
  - Geschätzt +0,2 bis +0,6 ms im Eye-Lab-Close-up auf der 9800 GTX.
  - Phase 3 + 4 stehen schon bei +3,8 ms vom ≈ 4-ms-Ziel (I-12); das 8-ms-Limit bleibt weit weg. Das ist deine
    Budget-Entscheidung.
- **UI:** im Eye Lab ein einziger neuer Abschnitt „Akzente“ mit 4–5 Reglern plus „Mehr“, ein A/B-Schalter, ein
  Positions-Pad für das Augenlicht (wie das Blick-Pad). Im LookDev höchstens eine Diagnosezeile pro Licht: „im Auge
  sichtbar / vom Lid verdeckt“.
- **Deine Entscheidungen:** §8 (EA-1 … EA-13). Am wichtigsten:
  - EA-2: wo das Augenlicht lebt (Auge oder Studio);
  - EA-4: Eye Lab im LookDev (LD-D14 neu);
  - EA-3: Core-Änderung für eine optionale Gruppe `EyeLook.accent`;
  - EA-6: ob ein nicht-physikalisches Iris-Licht überhaupt erlaubt ist.
- **Abgelehnt:** Glow / Bloom auf den Augen, Emission der Iris, Glanzpunkte ins Iris-Bild gemalt, Bild-Nachbearbeitung,
  ein zweites Augen-Render-System (§9).

---

## 1. The current EyeLab: capabilities and limitations (Task 1)

### 1.1 One eye system, three drawing contexts [V]

The eye is one scene object (`SceneObject.eye: core.EyeSpec`) drawn by one pass (`viewport.eye_pass.EyePass`) with one
shader library (`viewport.eye_shaders`, NumPy twins in `viewport.eye_optics`). The same values draw in three contexts:

| Context | Tier | Light | Studio reflected by the cornea | Colour |
|---|---|---|---|---|
| Modelling viewport | "fast" (`eye_pass.py:54`) | the Worklight's key, fill and ambient | analytic studio, **view-locked** constants (`eye_optics.py:413`) | display-referred, per-term Reinhard (`display_add`) |
| Eye Lab window (AD-033 §16) | "full": look and iris drawn | the same Worklight light | the same view-locked studio | display-referred |
| LookDev room (AD-038 §5) | "full" (forced, `lookdev_room.py:235`) | LookDev key / fill / rim + SH9, the key's shadow map (S2) | the LookDev studio (≤ 4 rectangles, world or camera frame), analytic per pixel (no cube for the eye) | linear, one `lookdev_output` (exposure, luminance Reinhard, sRGB) |

**Constraint that matters for this work:** the Eye Lab **cannot open while LookDev is open** (LD-D14,
`application.py:1130`). Every artistic eye value (`EyeLook`, `EyeIris`) is therefore tuned under the display-referred
Worklight light and judged later, in another room, under the LookDev light. For "cinematic" tuning, that round trip is
the biggest workflow limitation (§7 step 1, EA-4).

### 1.2 Artistic control that already exists [V]

| Group | Values (UI label) | Where | Nature |
|---|---|---|---|
| Anatomy | cornea radius, limbus radius, iris depth, iris concavity, pupil radius | `EyeSpec`, Eye Lab "Anatomie" (pupil also in the compact panel "Auge") | physical shape |
| Limbus | level L0–L3, band, strength, normal transition, falloff, overlap, asymmetry, colour source, limbal colour | `EyeSpec`, Eye Lab "Limbus" | physical, artist-tuned |
| Iris image | image, radial fit (`fit_pupil` / `fit_limbus`, the old `iris_custom.json` sidecar format), hold outer colour, import with de-refraction | `SceneObject.texture`, `EyeSpec`, `iris_import` | albedo source |
| Reflexe (phase 3) | wet sclera, irregularity (°, mm, seed), key highlight softness, lid shadow (amount, width), lid band, upper / lower lid line | `EyeLook`, Eye Lab "Reflexe" | wet film physical; lid shadow and lid band **parametric stand-ins** (I-10) |
| Iris (phase 4) | key through the cornea, crescent (≤ 2× = exaggeration allowed), rim shadow (amount, width), relief (amount, depth, source), soft pupil edge, dark pupil margin | `EyeIris`, Eye Lab "Iris" | physical model with one exaggeration knob (crescent) |
| Lederhaut | sclera colour map | `EyeSpec.sclera_texture` (AD-035) | albedo |
| View | refraction V2 / V3, reflection "Studio + Key" / "nur Key-Glanz", quality | `EyeDisplay` (view state) | technical |
| Rig | gaze (rest / camera / mouse / target, focus, keyable), lid controls (blink / upper / lower per eye), eye bones | AD-036, AD-043, AD-046 | animation |
| Head side | LookDev region materials (S6), paint channels roughness / specular / relief / translucency (AD-037 §15) | head object | can already make **wet, glossy lid margins** on the head |
| Presets | "Standard (L0)", "Reflexe (Startwerte)", "Iris (Startwerte)", the artist's saved ones | `config/eye_presets/` | bundles |

**Hidden constants that act like artistic controls but are not exposed** [V]:
- **`KEY_IRRADIANCE = 3.0`** (`eye_optics.py:415`, sent as `u_key_irradiance`, `eye_pass.py:118`). It multiplies the
  cornea's key highlight. LookDev's frame dict does not override it, so in the room the eye's key catchlight is **3× the
  skin's highlight of the same light**. This is an existing, undocumented artistic boost: AD-038 and AD-039 do not
  mention it.
- `CORNEA_ROUGHNESS 0.04`, `PUPIL_ALBEDO 0.012`, the lash geometry of the lid band (`UPPER_LASH = (0.6, 25°)`,
  `eye_optics.py:498`), the soft key's maximum size (`KEY_SOFT_HALF`, 20° × 14.4°), the Worklight studio
  (`STUDIO_LIGHTS`).

### 1.3 What is coupled to the scene lighting [V]

| Term | Coupled to | Notes |
|---|---|---|
| Iris diffuse | key (traced through the cornea into a 64² table, crescent, rim shadow), fill, rim, SH9; the key's shadow map where the key enters the cornea (AD-039 §27) | fully physical; only the key is refracted |
| Sclera, limbal tissue diffuse | key / fill / rim / SH9 (or Worklight light), key shadow | physical |
| Cornea key highlight | key direction and colour, key shadow (`ld_key_vis`), lid band | **×3** (above); its size comes from `highlight_softness`, **not from the LookDev key's "Größe"** (`key_reflection`, `eye_shaders.py:768`) |
| Cornea highlight of fill and rim | **none: they are never reflected by the cornea** | only the dry sclera's Blinn / GGX highlight sees all three lights (`eye_shaders.py:1028`) |
| Cornea / wet-film studio reflection | studio rectangles × env BRDF (F0 ≈ 0.025), × (1 − lid band) | Worklight: camera-locked constants; LookDev: the preset's rectangles |
| Lid shadow | **not coupled** | a rest-frame ramp below `lid_upper`, independent of the key's direction and of the lid controls |
| Lid band | **not coupled** to the lid controls | a straight lid edge plus a fixed human lash length in the rest frame; hides any reflected direction above the lash tip, **the key highlight included** (`film_reflection`, `eye_shaders.py:790`) |
| Exposure, tone curve | global, the whole frame | no eye-specific handling |

### 1.4 Seams where independent parameters already exist [V]

All of these are the natural extension points, so no new structure is needed:
- **The look uniforms** (`eye_pass.look_uniforms`, `iris_uniforms`): per-eye values, set every draw.
- **`key_reflection` / `film_reflection`**: one function computes every corneal highlight. One more term or a gain
  sits in one place.
- **`iris_lit`**: one function computes all iris light. A grade or a lift sits at its input (albedo) or its output.
- **The rest frame** (`u_rest`): parametric lid-relative terms (lid shadow, lid band) already live in it. A meniscus
  or a corner term would too.
- **The derived height in the iris texel's alpha** (`relief_texture`, `iris_height`): a high-passed copy of the iris
  pattern, already sampled. It is a free "local contrast" signal.
- **The `#ifdef` discipline**: every eye phase added its terms behind a define, neutral at amount 0, with the source
  identical character for character without it (pins in `test_gl_eye_pass.py`). New terms fit the same rule.

### 1.5 Limitations that stand between today's eye and a cinematic eye

**F-1 — Gollum has no catchlight in most setups** (the decisive finding) [C]. Inputs: the saved Gollum eye (cornea 0.841,
limbus 0.514, `lid_upper` 0.26, `lid_band` 1.0), a frontal camera, each LookDev preset. Appendix A has the full table.

| Preset | Key (az / el) | Key catchlight | Fill catchlight | Studio box reflection |
|---|---|---|---|---|
| Neutral Inspection (the scene's saved preset) | 15° / 50° | above the parametric lid line; lid band 1.00 → **hidden** | would sit open on the cornea, **not drawn** | in the lid band → hidden |
| Portrait | 45° / 30° | open on the cornea, but lid band 1.00 → **hidden** | open, **not drawn** | in the lid band → hidden |
| Soft Studio | 35° / 25° | lid band 0.26 → **visible** | open, **not drawn** | box 1 open, ≈ 0.024 linear (a faint veil) |
| Dramatic | 70° / 20° | lid band 1.00 → **hidden** | open, **not drawn** | off the cornea |

The headless renders confirm it (Fig. 1): as saved, only Soft Studio shows a catchlight. With the lid band at 0, all four
do. Three causes stack up:
1. Only the key is reflected (fill and rim are not).
2. The lid band uses a human lash length (0.6 eye radii at 25°), so it hides everything reflected above about 25–27°
   elevation. Gollum has almost no lashes.
3. In LookDev the key's shadow map (eye shadow, S2) can also remove it where the brow or the lid shadows the cornea,
   which is physically right. In these four renders it did not: with the band at 0 the key catchlight appears in every
   preset (Fig. 1, right). Here the band is the cause.

The parametric lid line (0.26) also sits lower than the mesh's lid in this pose: with the band at 0, Neutral
Inspection's key catchlight is visible where the parametric lid says "under the lid". The parametric lid values and the
geometry disagree.

![Fig. 1](eye_artistic_assets_2026-12-11/catchlight_presets_lidband.png)

*Fig. 1 [C]: `Gollum_Head_09_angry_test` in the LookDev room. Rows: the four studio presets. Left: the saved look. Right:
the same with only `lid_band` set to 0. Container render (llvmpipe, "Hoch", no refinement), procedural iris (the
scene's iris image is local to Manu's PC). The green dots are the symmetry overlay.*

![Fig. 2](eye_artistic_assets_2026-12-11/neutral_inspection_pair_saved.png)

*Fig. 2 [C]: the same scene as saved, both eyes, Neutral Inspection (the scene's saved preset). No catchlight in either
eye; the sclera reads bright and even (`lid_shadow` 0), so the eye sits "on" the face rather than in it. Same render
caveats as Fig. 1.*

**F-2 — The reflections are physically too dim for the light they stand for** [C]. The cornea reflects about 2.5 %
(F0 for IOR 1.376). In LookDev the studio rectangles that visually stand for the key or rim carry only **0.04–0.46×**
the radiance an emitter of that size needs to deliver the light's own irradiance (Appendix A, second table). Examples:
- Portrait: key box 0.18×, rim strip 0.06×;
- Neutral Inspection: 0.25×.

So the environment reflection on the cornea is a faint veil (≈ 0.02–0.04 linear against a lit iris of roughly 0.1–0.15
[E]). In a photograph of the same setup it would be clearly visible. Part of the "enhancement" is therefore a **physics
correction**, not an artistic deviation.

**F-3 — No eye-only light and no catchlight placement independent of the key.** No light linking, no specular-only
light. A catchlight appears only if the key happens to sit where the brow and lid let it through. In the Worklight Eye
Lab the view-locked studio box is a camera-relative catchlight by accident (always upper right), but it is not
adjustable.

**F-4 — No iris grade.** Iris brightness, saturation and contrast can change only by re-editing the image and
re-importing it. The albedo is the image (`iris_albedo = texture(...)`).

**F-5 — Nothing lights the iris independently of the scene.** In dark setups the iris is exactly as dark as physics
makes it. Fig. 1 also shows a flat, evenly lit iris with no visible crescent in any preset. The cause is not isolated
[H]: candidates are the procedural iris, the key's elevation, and the eye shadow at the upper lid (the dark band across
the upper iris in Dramatic). The physically modelled crescent is the most "luminous" real-eye cue Mirai already has;
when it does not read, the iris looks flat.

**F-6 — Lid shadow and lid band do not follow expression.** Blink, squint and wide-open lids (AD-043) turn the lid bones,
but `lid_upper` / `lid_lower` stay in the rest frame (`lid_controls.py` never touches the look) [V]. In LookDev the key's
shadow map follows the geometry; the parametric terms do not.

**F-7 — No tear meniscus or lid-margin wetness on the eye side.** Phase 2 deferred it to "the head's material work"
(§C.2). The head can already have wet margins through a region material or the paint roughness / specular channels, but
nothing joins the eye and the lid in a bright wet line.

**F-8 — The Eye Lab is not available inside LookDev** (LD-D14, §1.1).

**F-9 — The key light's size does not reach the eye's highlight.** The skin's highlight widens with the light's size
(`ld_lobe`); the eye's comes from `highlight_softness` [V]. This is both a decoupling (a chance for artistic control) and
an inconsistency.

**F-10 — Small hard highlights alias** (no MSAA; window-wide anti-aliasing is the open I-14). The saved irregularity (1.72° at 0.49 mm, near the slider's
strongest, finest end) breaks the key catchlight and the softbox reflections into mottled blobs in Fig. 1. That is an
artistic setting, not a bug, but a catchlight concept must survive it. LD-3b's jittered refinement smooths a still
frame.

**F-11 — Budget headroom is small** [RPC]:
- I-12: the new eye effects should add about 4 ms at most; 8 ms is the upper limit, and only if the whole Eye Lab
  close-up stays at or above 30 FPS.
- Phase 3 + 4 already add up to +3.8 ms in the worst measured view (`RESULTS_EYE_IRIS_REFERENCE_PC_2026-11-16.md`,
  run 2).
- The LookDev skin pass is ALU-bound on G92, and its effects are super-additive (AD-040 §14.6 finding 3).

Accents must therefore be uniform-driven arithmetic in existing branches: no new pass, no new texture.

### 1.6 What could be extended with minimal effort (summary)

| Extension | Seam | Effort |
|---|---|---|
| Fill and rim reflected by the cornea | `key_reflection`: loop over the three LookDev lights (Worklight: the fill) | small |
| Catchlight gain (expose ×3) | `u_key_irradiance` | trivial |
| Eye-only "Augenlicht" (specular, camera-relative, soft) | one more `area_key` call inside `film_reflection` / `cornea_reflection` | small |
| Iris grade | `iris_albedo` before `iris_lit` | trivial |
| Iris detail | `iris_texel.a` (the derived height) | trivial (bind the height copy also without relief) |
| Iris light / dark compensation | the output of `iris_lit` | small |
| Lid band / shadow follow the lid controls | `look_uniforms` (`u_lid`) from the lid fractions | small (CPU only) |
| Lash length for the lid band | `UPPER_LASH` becomes a value | small, but a Core field |
| Meniscus line | a normal tilt in a rest-frame band above `lid_lower`, folded into `n_film` | small–medium |
| Env reflection gain | `env_brdf_approx(...)` factor | trivial |

---

## 2. Physical vs. artistic: how to separate them (Task 3)

### 2.1 Three layers, and which belongs where [P]

1. **Material layer (stays physical in behaviour).** Iris grade, sclera value, wetness, roughness, IOR-like
   reflectance. These change *what the eye is*, not *how light behaves*. The eye still darkens in shadow, still shows
   the crescent opposite the key, still loses its highlight under the lid. **Accepted without reservation**; it is
   look development in the strict sense.
2. **Eye-only lighting layer (physically shaded, artistically placed).** An "Augenlicht" that only the eyes see (light
   linking, specular-only, or iris-only): a real, physically shaded light that is simply not part of the room. This is
   the classic cinematographer's eye light, and the CG equivalent of a linked catchlight card. It obeys Fresnel, the
   lid band and the lid shadow, so it sits *in* the wet film, not on it.
3. **Image layer (post: glow, local contrast, sharpening on the eye region).** **Rejected** (§9): it needs a pass and a
   mask, and it is exactly what makes eyes look painted-on or glowing.

**Rule of thumb:** physical *transport*, artistic *inputs*. Change albedos, add or place light sources, raise gains on
existing physical terms; never paint final pixels.

### 2.2 Keep or free each effect

| Effect | Recommendation |
|---|---|
| Refraction, iris depth, limbus geometry, crescent / caustic, rim shadow | **keep physical** (the crescent's existing ≤ 2× exaggeration is enough) |
| Fresnel of the cornea | **keep physical** for transmission; a reflection gain may exceed it (§3, P-7) |
| Key shadow on the eye (S2) | **keep physical** |
| Lid shadow and lid band | parametric today; **couple them to the geometry** (lid controls), not to artistic intent |
| Catchlight presence, position, size, intensity | **independently adjustable** (eye light, gain) |
| Iris brightness, saturation, detail | **independently adjustable** (material grade) |
| Iris illumination in the dark | **adjustable, but scene-referenced** (§2.3) |
| Reflection visibility | **adjustable gain**, default physical |

### 2.3 Responding to the scene without depending on it [P]

Each artistic light term gets one **coupling** behaviour. The three useful forms:

- **Relative (follows the scene):** `E_eye = amount × E_ref`, with `E_ref` the scene's key-lit reference (for example
  the key's luminance at the eye, times its shadow visibility). The accent scales with the scene: dimmer scene, dimmer
  accent. It never contradicts the lighting, but it disappears when the key is shadowed.
- **Floor (dark compensation):** `L_iris = max(L_phys, floor × L_ref)`, smoothed:
  `L_phys + max(0, floor·L_ref − L_phys)·s` with a soft knee. It acts only when physics falls below a floor and fades
  out in bright light. This is the right form for "artistic brightness compensation under dark lighting": the iris
  never glows in a lit shot, and in a cave shot it keeps a readable minimum.
- **Fixed (camera-relative eye light):** constant radiance in the camera frame, times Fresnel and lid band. This is the
  catchlight's natural form (in film the eye light sits near the lens), so catchlights stay consistent between shots
  and while orbiting.

`L_ref` should come from values the pass already has per eye (key colour, `ld_key_vis`, the SH9 at the eye's front
normal), not from screen-space data.

### 2.4 Guardrails against "glowing" and "painted-on" [P]

| # | Guardrail |
|---|---|
| R-1 | Every artistic **light** is multiplied by the albedo it lands on (iris pattern and colour stay visible: lit, not painted) |
| R-2 | Every artistic **reflection** goes through the cornea's Fresnel / env BRDF and **the lid band** (the lid occludes it as it would a real light) |
| R-3 | Iris light respects the lid shadow and the key shadow at least partially (an `occlusion share`, default 1 = full respect) |
| R-4 | **The pupil stays dark:** no iris light on the pupil (only reflections) |
| R-5 | A cap tied to the face: the iris's artistic light ≤ a fraction of the skin's key-lit value at the eye (default proposal 25–35 %, [O] EA-6) |
| R-6 | Everything in linear light before `lookdev_output`, through the same tone curve as the skin |
| R-7 | Both eyes identical by default (a camera-relative eye light gives this automatically); per-eye only via selection (how linked the eyes are is the open I-13) |
| R-8 | Every accent is neutral at 0 and bit-identical to today (source pins), with an A/B "Akzente zeigen" |

---

## 3. Creative proposals, ranked by artistic value (Tasks 2 and E)

Class: **A** = already supported (no code), **S** = small extension of existing functionality, **N** = new technical
capability. Cost: GPU in the Eye Lab close-up at 1920×1080 on the 9800 GTX [E], to be measured with
`probe_eye_preview.py` / `probe_lookdev_room.py` rows. "Value" is my LookDev judgement for Gollum's likeness and
liveliness; Manu's verdict replaces it (EA-5, §5).

| Rank | Proposal | Area | Value | Class | GPU [E] |
|---|---|---|---|---|---|
| 1 | **P-1 Catchlights that exist:** (a) lid band / lid line / key height recalibrated; (b) fill and rim reflected by the cornea; (c) catchlight gain and size exposed | B | very high | (a) A, (b) S, (c) S | (a) 0, (b) +0.1–0.4 ms, (c) 0 |
| 2 | **P-2 Augenlicht** (eye-only, camera-relative, soft, specular; optional iris share) | B / D | very high | S | +0.1–0.4 ms |
| 3 | **P-3 Iris grade** (brightness in EV, saturation; optional pupil / iris contrast) | A | high | S | < 0.05 ms |
| 4 | **P-4 Iris light with dark compensation** (floor form, §2.3) | A / D | high | S | ≈ 0.05–0.1 ms |
| 5 | **P-5 Tear meniscus line** along the lower lid (and the head's wet lid margin) | C | high | head: A; eye: S | ≈ 0–0.1 ms |
| 6 | **P-6 Lid band and lid shadow follow the lid controls**; lash length as a value | C / E | medium–high (expression) | S (CPU) | 0 |
| 7 | **P-7 Reflection visibility:** env reflection gain on the eye (or physically consistent studio rectangles) | B | medium–high | S / A (preset data) | 0 |
| 8 | **P-8 Iris detail** (local contrast from the derived height) | A | medium | S | ≈ 0 |
| 9 | **P-9 Sclera separation:** a slightly darker, warmer sclera toward the corners, lid bounce | C / E | medium | A (sclera map) / S | ≈ 0 |
| 10 | **P-10 Pupil as an acting channel** (keyable pupil size) | E | medium–high (acting), low (stills) | N (animation kind) | 0 |
| 11 | **P-11 Catchlight diagnostic** in the LookDev light rows ("im Auge sichtbar / vom Lid verdeckt") | E | medium (workflow) | S (CPU) | 0 |
| 12 | **P-12 A/B "Akzente zeigen"** and an accent mask view | E | medium (workflow) | S | 0 |

### 3.1 B — Catchlights and reflections

**P-1 Catchlights that exist (rank 1).** In my judgement this is the most important single factor for "alive": a
consistent, soft catchlight in the upper quadrant of both eyes. Three parts, in order of cost:

- **(a) Recalibrate, no code (A).** Lower `lid_band` from 1.0 and set `lid_upper` to the mesh's actual lid line in the
  test pose. Place the key at ≤ 25–30° elevation. Compare eye shadow on / off. Fig. 1 shows what the band alone does.
  These values are Manu's (EA-5).
- **(b) Fill and rim reflected by the cornea (S, physical).** Today only the key reaches `key_reflection`. Looping over
  the three LookDev lights (with the same softness model, each light's own colour and the key's shadow only for the key)
  makes the cornea show what the camera would see.
  - Neutral Inspection's fill (−40°, 10°) would then put an open catchlight at x −0.28, y +0.08 [C]: a physical
    catchlight in every preset that has a frontal fill.
  - Cost: two more `area_key` (or GGX) evaluations on cornea and wet-sclera pixels.
  - In the Worklight the fill exists too; the Worklight studio already holds a rim strip.
- **(c) Expose the gain and decouple size from intensity (S).** Make `KEY_IRRADIANCE` (×3) the default of a visible
  "Glanzpunkt-Stärke". Today `highlight_softness` changes size and peak together (energy kept), but artists usually want
  "a larger, equally bright window", so offer size and gain as two values.
  - Gollum relevance: the film's catchlights read as windows or softboxes, rarely as pin-points [H, to be checked
    against Manu's stills].

**P-2 Augenlicht (rank 2).** A specular-only light (optionally with an iris-only diffuse share) that exists only for the
eyes:
- placed **relative to the camera** by a small pad (o'clock position and distance from the lens axis);
- a softbox-shaped area through the existing `area_key`;
- shaded by Fresnel, the lid band and the film's irregularity (R-2).

Why it is the second step and not the first:
- If the room's lights already give catchlights (P-1), the eye light is only needed where physics cannot (deep brow,
  dark set, back-lit shots).
- It is the cinematographer's tool for those shots.

Gollum-specific: his brow is heavy and the eyes are large. A near-axis eye light dodges the brow occlusion (physically
consistent: a light near the lens reaches the cornea even when the key does not). With gaze mode "camera" it puts the
catchlight near the pupil, the "he looks at you" cue.

Options:
- **Iris share** (0 = specular only): the same light also lights the iris (Lambert on the cone or relief normal × the
  cornea transmission, no key table: near-axis light has little crescent, 1.3× at frontal incidence [C, phase 4]). It
  merges P-2 with P-4 for a single "eye light" concept.
- **Where it lives** is a key decision (EA-2):
  - on the eye (`EyeLook.accent`): it works in the Eye Lab and in LookDev and travels with presets;
  - or as a fourth LookDev light: lighting is per setup, but then it is invisible in the Worklight Eye Lab.

**P-7 Reflection visibility (rank 7).** Two routes:
- **physical (A, data only):** studio rectangles whose radiance matches the light they stand for (Appendix A: today
  0.04–0.46×). Brighter rectangles also raise the SH9 fill on the skin, so the presets would need retuning;
- **artistic (S):** an eye-only gain on the env reflection (`env_brdf_approx × gain`), default 1.

Gollum relevance: visible environment in the cornea adds depth and wetness. Risk: a milky cornea that lowers iris
contrast. The guardrail is that the gain raises only the reflection; transmission stays physical (a slight
non-conservation, standard in LookDev).

### 3.2 A — Artistic iris enhancement

**P-3 Iris grade (rank 3).** Brightness (EV, −1 … +1), saturation (0 … 2), optionally a pupil / iris contrast (darkens
the inner iris toward the pupil margin, building on the existing `pupil_margin`). Applied to `iris_albedo` before
`iris_lit`:
- it is a material change, so the iris still responds physically to every light (R-1 holds by construction);
- **It can be prototyped today with no code:** grade the iris image externally and re-import it (§5, E2).

Limits: albedo above about 0.8 reads plastic, and a grade cannot make a shadowed iris readable (P-4 does).

Related artistic insight: perceived luminance is relative. A sclera 10–15 % darker and warmer (P-9) makes the iris read
brighter **without** any added light [H, a classic painter's and lighter's device]. Try it before P-4.

**P-8 Iris detail (rank 8).** `albedo × (1 + k·(h − 0.5))`, with `h` the derived height already in the iris texel's alpha
(a high-pass of the iris pattern, `iris_height`). It is local contrast along the fibres at no fetch cost. Two catches:
- the height copy is bound only while `relief > 0` (`derived_relief`), so it must also be bound while `detail > 0`;
- with an imported image and "Alpha behalten" the alpha is the artist's own height.

It complements relief: relief needs light to show, detail shows in flat light.

**P-4 Iris light with dark compensation (rank 4).** The answer to "subtle illumination independent of direct lighting"
and "brightness compensation under dark lighting", in the floor form of §2.3:
- the iris gets at least `floor × L_ref` of light, fading out once the physical light exceeds it;
- multiplied by albedo, respecting the lid shadow and the key shadow by a share (R-3), never on the pupil (R-4), capped
  against the skin (R-5).

Done this way it reads as "the eye is lit", not "the eye glows". `L_ref` is derived from the scene (the key's colour and
the SH9 at the eye), so a darker shot keeps a proportionally darker floor (EA-6).

### 3.3 C — Wetness and corneal appearance

**P-5 Tear meniscus line (rank 5).** The bright, thin wet line where the eyeball meets the lower lid is one of the
strongest liveliness cues in close-ups:
- **Head side (A):** a wet lid-margin band on Gollum's head (LookDev region material, or the paint roughness /
  specular channel along the lid rims). Gollum's red, wet lid rims are a likeness feature of their own [H].
- **Eye side (S):** in a narrow rest-frame band just above `lid_lower`, tilt the film normal as a concave cylinder
  would. The existing film reflection then catches the key, the eye light or the studio as a thin streak. This is folded
  into the `n_film` that is already computed, so there is no second reflection evaluation.

It depends on P-6 (the lid line must follow the real lid), otherwise the streak floats.

**Already supported** and to be judged first: the wet sclera, irregularity, sclera roughness, the soft key highlight.

**Cornea / sclera separation** comes mostly from the physical limbus (L3 band, normal transition, limbal colour), which
exists. A second cue is the reflection's sharp-to-soft step at the limbus (the film's roughness blends from cornea to
sclera; the sclera roughness value sets it).

### 3.4 D — Cinematic eye illumination

D is covered by P-2 (the eye light, with an iris share) and P-4 (iris light, floor). Additional notes:
- **Localized without lighting the eyeball:** the iris share lights the iris only; the sclera gets the specular part
  only. The sclera stays where physics puts it, which keeps the eye "in the head".
- **Per eye or shared:** shared by default (R-7); per eye through selection, as every Eye Lab value works today.
- **Glow / bloom:** not appropriate (§9).

### 3.5 E — Additional ideas

- **P-6 Lid terms follow the lid controls (rank 6).** The lid controls already know each lid's closure fraction `f` and
  its closed rotation (AD-043 §4.2). Rotating the rest-frame lid line by `f·θ` gives `lid_upper` / `lid_lower` per
  frame: the shadow, the band (and the meniscus of P-5) follow blink, squint and wide-eyed Sméagol. This is CPU only.
  Also make the lash length a value, so Gollum's lash-less lid hides less sky.
- **P-9 Sclera separation and lid bounce.** A rest-frame darkening toward the nasal and temporal corners (the canthi are
  in shadow and occluded in real eyes) and a faint warm bounce from a red lid margin into the lower sclera. Try the
  sclera colour map first, since it already exists (A).
- **P-10 Pupil as an acting channel.** Pupil size is in `EyeSpec` but not keyable (the animation kinds are jaw, lid,
  gaze, morph). In the films, Gollum's and Sméagol's personas are widely described as differing in pupil size [H, not
  verified here]. This is high value for acting; it is animation work, outside the shading scope.
- **P-11 Catchlight diagnostic.** For each LookDev light, the panel line could say whether its reflection would fall
  on the cornea, under the lid, or into the lid band, from the same arithmetic as Appendix A (CPU, on a light change).
  It turns "why are his eyes dead?" into a visible answer and teaches key placement.
- **P-12 A/B and an accent mask.** "Akzente zeigen" (view state) toggles every accent without touching values; a debug
  view (like `DEBUG_KIND`) shows where accents act. Artistic judgement depends on instant comparison.
- **The catchlight as a gaze cue.** With a camera-relative eye light, the catchlight slides from the pupil toward the
  iris edge as the gaze leaves the camera. Viewers read gaze direction partly from this, so the eye light improves
  readability of where Gollum looks at no extra cost.
- **Relief sparkle.** If the eye light's iris share uses the relief normal (already computed), fibres facing the lens
  sparkle slightly in close-ups: "alive" detail from existing data.
- **A studio preset "Portrait + Augenlicht"** (data only): a key at ≤ 25° and, once P-2 exists, an eye light, so a new
  room shows catchlights by default.

---

## 4. Technical feasibility and performance (Task 4)

### 4.1 Budget [RPC]

- **I-12 (Manu, 2026-11-16):** 60 FPS target, 30 FPS minimum in the Eye Lab close-up; the new eye effects should add
  about 4 ms at most, 8 ms only if the whole view stays at or above 30 FPS. Phase 3 + 4 use up to **+3.8 ms** in the worst measured view. Whole frame in the Eye Lab view:
  6.35 / 6.54 ms GPU (1024×768 / 1920×1080).
- **LookDev:**
  - the pass is ALU-bound on G92 and the P3 effects are super-additive (close: +14.8 / +20.4 ms together, AD-040 §14.6
    finding 3);
  - the eye's share is small in a face view and large in an eye close-up;
  - eye shadow alone costs +0.63 / +0.67 ms (finding 2).

**Consequence:** the full accent set (P-1b, P-2, P-3, P-4, P-5, P-7, P-8) is estimated at **+0.2–0.6 ms** in the Eye Lab
close-up [E]. Phase 3 + 4 + accents would then sit slightly over the ≈ 4 ms target and far under the 8 ms limit. That
trade is Manu's (EA-8). With every accent at 0 the cost is 0: the program is the one before (§4.3).

### 4.2 Mechanism and cost per proposal [E]

| Proposal | Mechanism | New pass | New texture / unit | GPU | CPU |
|---|---|---|---|---|---|
| P-1a recalibration | values | – | – | 0 | 0 |
| P-1b fill / rim reflected | 2 × `area_key` (≈ 70 ALU each) or GGX (≈ 30) on cornea and wet-sclera pixels | – | – | +0.1–0.4 ms | – |
| P-1c gain, size | uniforms | – | – | 0 | – |
| P-2 eye light | 1 × `area_key` + Fresnel + band (reused) | – | – | +0.1–0.3 ms | a camera-frame direction per eye |
| P-2 iris share | Lambert × transmission × lid weight, in `iris_lit` | – | – | < 0.05 ms | – |
| P-3 iris grade | ≈ 10 ALU on the iris branch | – | – | < 0.05 ms | – |
| P-4 iris floor | `max` with a soft knee on the `iris_lit` output | – | – | < 0.05 ms | `L_ref` per eye |
| P-5 meniscus (eye) | a rest-frame band weight and a normal tilt in `n_film` | – | – | ≈ 0–0.1 ms | – |
| P-6 lid follow | `u_lid` from the lid fractions | – | – | 0 | negligible |
| P-7 env gain | one multiply | – | – | 0 | – |
| P-8 iris detail | 2 ALU on the existing texel's alpha | – | – (the height copy bound more often) | ≈ 0 | build once per image (exists) |
| P-9 sclera corners | rest-frame ramps | – | – | ≈ 0 | – |
| P-11 diagnostic | Appendix A arithmetic per light change | – | – | 0 | < 1 ms per change |
| Glow (rejected) | bright pass + blur + composite | **yes** | **yes** (FBOs) | +0.5–1.5 ms at 1080p | – |

**Branch notes for G92.** The cornea / sclera split is per triangle (`gl_PrimitiveID`), so new terms inside those
branches do not diverge within a quad. The meniscus band and the iris floor are smooth weights evaluated everywhere in
their branch (`smoothstep`, no `if`), which keeps warps coherent and derivatives defined (the existing rule: derivatives
before per-pixel branches).

### 4.3 Shader discipline (as every eye phase did) [P]

- One new define for all accents (`ACCENT`), not one per accent. Every new define doubles the variants: the pins already
  cover over a thousand sources, and a cold variant compiles in 0.24–0.6 s behind the status line (LD-0).
- An eye uses the `ACCENT` program only when an accent amount is above 0. Without the define the source is the one
  before, character for character. A new pin covers the `ACCENT` variants; every existing pin stays.
- Every new function gets a NumPy twin in `eye_optics` and a parity case (`PARITY_FUNCS`).
- **Tests to carry over:** all amounts at 0 are bit-identical (also forced into the new program); the Worklight and
  LookDev gates stay green; the E7 grey card is unchanged with the accents off.
- **Measurement:** new rows in `probe_eye_preview.py` (`accent full`) and `probe_lookdev_room.py` (eye close).

### 4.4 Quality levels [P]

- Accents draw in the "full" tier (Eye Lab, LookDev) like the look and iris. The modelling viewport stays the cheap
  "fast" eye (the standing rule of I-12).
- LookDev tiers: the accents are cheap ALU, so they stay on in Entwurf / Mittel / Hoch. Only `eye_shadow` changes per
  tier today, which affects the physical key catchlight. That is one more reason for P-1b and P-2: catchlights that do
  not vanish when Entwurf drops the shadow… or appear only then.
- LD-3b's jittered refinement anti-aliases a still frame. A catchlight should keep a soft edge (`area_key` with a
  minimum σ) so it does not shimmer while orbiting, where there is no MSAA (F-10).

### 4.5 Data placement [P] (decisions EA-2, EA-3)

| Values | Option | Pro | Contra |
|---|---|---|---|
| Iris grade, iris light, catchlight gain, env gain, meniscus, detail, eye light | **A:** an optional group `EyeLook.accent` (like `EyeLook.iris`, v11) | one place; works in the Eye Lab and LookDev; presets carry it; neutral when absent | a Core change and a scene format bump: a stop point like I-5 |
| The eye light's geometry | **B:** a fourth LookDev light "Augenlicht" (`LookdevState`, saved in `view.lookdev`) | lighting stays with lighting; no Core change | invisible in the Worklight Eye Lab; another light row |
| Lid line per frame | **C:** derived from the lid controls (no data) | no new data | needs the lid setup (AD-043) to be assigned |

**Recommendation:** A for everything listed, with the eye light camera-relative, plus C for the lid line. Reasons:
- a camera-relative eye light is not a light in the world anyway;
- it must work in the Eye Lab and in LookDev alike;
- Gollum's catchlight is a character trait rather than a shot decision.

B is the right home if Manu sees the eye light as shot lighting.

---

## 5. Visual experiments (Task 5)

### 5.1 Protocol [P]

- **Scene:** `scenes/Gollum_Head_09_angry_test.mirai.json`. It has two L3 eyes with look and iris values, the sclera
  map, the lid and jaw setups, and **likeness cameras with the film stills as backdrops** (AD-042, wipe compare; the
  photos are local to Manu's PC). The likeness wipe against the film still is the existing yardstick: use it for every
  comparison.
- **Views:**
  1. "Kamera 2" (frontal, perspective, with its still);
  2. a ¾ view (the probe's "framed");
  3. an eye close-up (the Eye Lab's frontal framing).

  Use the same three views in every experiment.
- **Light:** each experiment in Neutral Inspection, Portrait and one dark setup (Dramatic, or Portrait at −2 EV).
- **Capture:** "Bild speichern" in LookDev with "In Ruhe verfeinern" (8 jittered samples), so aliasing does not bias the
  judgement.
- **Judging:**
  - pairs shown in random order, the "physical" image unlabelled;
  - criteria: (1) alive vs. dead; (2) closer to the still; (3) reads lit, or reads glowing / painted; (4) the expression
    stays legible (neutral vs. angry morph); (5) the effect survives a slow orbit (no shimmer).
- **Boundary test for every accent:** raise it until it reads painted, then use about half that value. This finds the
  range a slider should offer.

### 5.2 Experiments

| # | Experiment | Possible today? | Compares |
|---|---|---|---|
| **E0** | **Catchlight presence** | **yes, no code** | `lid_band` 1.0 / 0.5 / 0 × key elevation 50° / 30° / 20° × eye shadow on / off; plus `lid_upper` set to the real lid line |
| E1 | Physical iris vs. graded iris | **yes, emulated:** grade the iris image externally (+0.3 / +0.6 EV, saturation 1.2), re-import | the original image vs. the graded copies; then the same with the sclera 10–15 % darker (P-9) |
| E2 | Normal vs. enhanced catchlight | partly: the Worklight Eye Lab's "Studio + Key" vs. "nur Key-Glanz" (a camera-locked studio box vs. none); in LookDev the Soft Studio preset with the studio rotated | after P-1b / P-2: fill reflected; eye light at 1–2 o'clock, small vs. medium, gain 1 / 2 |
| E3 | Normal vs. enhanced wetness | **yes:** `wet_sclera` 0 / 0.34 / 0.7; irregularity 0 / 0.5° / 1.72° at 0.5 / 1.5 mm; a wet lid-margin region on the head | after P-5: the meniscus streak on / off |
| E4 | Dark lighting with / without iris light | after P-4 (emulate: a weak fill near the camera, which also lights the skin) | the floor at 0 / 0.15 / 0.3 |
| E5 | Combined subtle | after P-1 … P-4 | all at the "half the boundary" values vs. the physical baseline vs. a deliberately "too much" version |

**E0 is the gate.** If recalibration plus a lower key already makes Gollum feel alive in the stills, P-1b and P-2 become
refinements rather than necessities. E1 tests P-3 before any code. Both need only a practical session (≈ 30 minutes).

---

## 6. Suggested UI organization within the existing EyeLab (deliverable 4) [P]

**Eye Lab window** (today, top to bottom: framing / isolation / quality / optics → Anatomie → Limbus → Reflexe → Iris →
Lederhaut → iris image and import → presets). One new section, nothing reordered:

```
▸ Akzente (künstlerisch, gespeichert)            [x] Akzente zeigen   (A/B, view state)
    Glanzpunkt          ──●────────  0.00        (eye light amount; 0 = physical only)
    Glanzpunkt-Position [pad ●]                  (o'clock and distance from the lens axis, like the gaze pad)
    Iris Helligkeit     ────●──────  +0.0 EV
    Iris Sättigung      ────●──────  1.00
    Iris-Licht im Dunkeln ●────────  0.00        (floor, §2.3)
    ▸ Mehr
        Glanzpunkt Größe / Härte, Glanz-Verstärkung (today ×3), Spiegelung Stärke,
        Iris Detail, Tränensaum unten, Augenwinkel dunkler, Iris-Licht folgt Lidschatten
    [Akzente zurücksetzen]
    hint: „Akzente verändern nur das Auge, nicht das Licht der Szene. Bei 0 ist das Auge physikalisch.“
```

- **Five primary controls**, the rest collapsed. Every amount is neutral at 0 (the project's rule), and the section
  header shows the A/B switch, because comparison is the artistic tool.
- **"Reflexe" gets two values that are physical completions, not accents:** "Fill und Rim spiegeln" (P-1b, on by
  default once Manu agrees) and the lash length (P-6).
- **Compact panel "Auge":** unchanged. Presets carry the accents.
- **LookDev panel, light rows:** one diagnostic line per light (P-11): "im Auge: sichtbar / unter dem Lid / im Lid-Band".
  If EA-4 opens the Eye Lab inside LookDev, the Eye Lab is the only place to edit eye values; otherwise an "Auge" block
  in the LookDev panel would duplicate the Eye Lab, which the "no duplication" rule argues against.

---

## 7. Recommended minimal implementation sequence (deliverable 5) [P]

Each step is one slice with its own go, tests, reference-PC rows and practical test, in the order of value and of how
much it teaches the next step.

| Step | Content | Size | Gate |
|---|---|---|---|
| 0 | **E0 + E1 practical test** (no code): catchlight recalibration, externally graded iris, darker sclera | – | Manu's verdict decides whether steps 2–4 are needed |
| 1 | **Eye Lab inside LookDev** (LD-D14 revised): the Eye Lab window without its camera / isolation / tier takeover while the room is open | S | EA-4 |
| 2 | **Catchlights:** fill and rim reflected (P-1b), gain and size exposed (P-1c), the catchlight diagnostic (P-11) | S | EA-9; probe rows |
| 3 | **Core group `EyeLook.accent`** + `ACCENT` define + A/B: iris grade (P-3), iris detail (P-8), env gain (P-7) | S–M (Core stop point) | EA-3 |
| 4 | **Augenlicht** (P-2) with its iris share and the iris floor (P-4) | S | EA-2, EA-6, EA-7 |
| 5 | **Lid terms follow the lid controls** (P-6) + lash length, then the meniscus (P-5) | S | EA-13 |
| 6 | Optional: sclera corners / lid bounce (P-9), the "Portrait + Augenlicht" preset | S | after E5 |

Step 2 changes the picture of every existing scene that has a fill in LookDev (physically correct, but visible). It needs
its own go, and the switch can start off.

---

## 8. Open artistic decisions for Manu (deliverable 6) [O]

| # | Decision | Options (recommendation first) |
|---|---|---|
| EA-1 | May the eye have a non-physical layer at all? | accents allowed, neutral at 0, off by default, A/B switch / physical only |
| EA-2 | Where does the eye light live? | on the eye (`EyeLook.accent`, camera-relative) / as a 4th LookDev light / both |
| EA-3 | Core change: an optional `EyeLook.accent` group, scene format bump (stop point like I-5) | go / no go |
| EA-4 | LD-D14 revisited: may the Eye Lab open inside LookDev (eye values under the room's light)? | yes, without its camera / tier takeover / no |
| EA-5 | After E0: Gollum's lid band (saved 1.0), lid line (0.26) and the presets' key height — your values | your verdict after E0 |
| EA-6 | Iris light: allowed? form (floor vs. additive)? cap relative to the skin (proposal 25–35 %)? | floor, capped / additive / none |
| EA-7 | Catchlight: one shared position for both eyes, camera-relative or fixed to the head; default o'clock and size | camera-relative, shared, ≈ 1–2 o'clock / other |
| EA-8 | Budget: may accents push the eye effects slightly past the ≈ 4 ms target (est. +0.2–0.6 ms), within the 8 ms limit? | yes / no / measure first |
| EA-9 | Fill and rim reflected by the cornea (physical, changes existing scenes); the hidden ×3 key gain exposed with default 3? | both yes, switch default off for existing scenes / other |
| EA-10 | Pupil size as a keyable channel (acting, Sméagol / Gollum) | a separate animation slice / later / no |
| EA-11 | Glow / bloom: reject, or postpone as a global lens effect for all highlights (never eye-specific)? | reject for the eye / postpone global |
| EA-12 | Which film stills and likeness cameras are the yardstick for E0–E5 (I-11 still open) | your choice; the stills stay local |
| EA-13 | Tear meniscus: on the eye (rest-frame band), on the head (region / paint), or a separate tear-line mesh? | head region + eye band / head only / mesh |

---

## 9. Ideas to reject or postpone (deliverable 7)

**Rejected** (each conflicts with the brief or the architecture):
- **Glow / bloom on the eyes**, or an eye-specific glow mask. It is the "glowing eyes" the brief rules out, and it needs
  a bright-pass, blur and composite pass (+0.5–1.5 ms at 1080p on G92 [E]) that also interacts with LD-3b's stored
  frame.
- **A constant emissive iris** (self-illumination independent of light): it reads as glowing and ignores shadow. It is
  replaced by the floor-form iris light (P-4), which obeys R-1 … R-5.
- **Catchlights or lighting painted into the iris image:** baked highlights do not move (phase 2 §C.3, the worst kind of
  damage).
- **Screen-space local contrast, sharpening or grading on the eye region:** an image-layer effect that needs a pass and
  a mask, and looks painted.
- **A second eye renderer or an accent pass:** it violates the one-system principle (phase 2 §B, AD-033). Every term
  belongs in the existing shell program.
- **Catchlight cards as geometry in front of the eye:** LookDev draws opaque without sorting, and the cornea already
  computes the reflection analytically.
- **SSR, ray-traced reflections, HDRI loading:** out of scope for GL 3.3 / G92 (phase 2 §C.4).
- **Different accents per eye by default:** asymmetry reads as a defect. Per-eye stays possible through selection.

**Postponed** (sensible later, not now):
- **An image-shaped catchlight** (a window texture instead of the box). It needs a texture unit and authoring; judge the
  box-shaped eye light first.
- **More than four analytic studio rectangles for the eye.** Each costs per pixel; P-2 covers the need.
- **A global lens bloom for every highlight**, if ever (EA-11).
- **Tear-film dynamics** (smoother film right after a blink, driven by the lid channel). It is charming, but animation
  work.
- **Iris parallax ray march** (phase 2 #12). The analytic refraction already gives depth.

---

## Appendix A — Catchlight geometry per preset (computed) [C]

Method:
- the saved Gollum eye from `Gollum_Head_09_angry_test` (cornea 0.841, limbus 0.514, lid 0.26 / −0.501, roughness
  0.04);
- the eye's rest frame = world, the camera on the eye axis (yaw 0°) and at the likeness cameras' −18°;
- for each light or studio rectangle: the cornea point whose normal halves camera and light, whether it lies inside the
  limbus and below the parametric lid line, and `eye_optics.lid_occlusion` (the lid band's weight) for the reflected
  direction.

Positions are in eye radii (1 = the sclera radius 12 mm at the reference eye). Script: scratch, not in the repository.
It uses only `eye_optics` and `mirai.lookdev_presets`.

| Preset | Source (az / el) | x | y | On the cornea | vs. lid line | Lid band | Drawn as a corneal highlight today |
|---|---|---|---|---|---|---|---|
| Neutral Inspection | key 15 / 50 | +0.08 | +0.36 | yes | above (hidden) | 1.00 | key: yes (×3) → masked |
| | fill −40 / 10 | −0.28 | +0.08 | yes | open | 0.00 | **no** |
| | box 0 / 55 | 0.00 | +0.39 | yes | above | 1.00 | studio, 0.020 linear → masked |
| Portrait | key 45 / 30 | +0.29 | +0.23 | yes | open | 1.00 | key: masked |
| | fill −60 / 5 | −0.42 | +0.04 | yes | open | 0.00 | **no** |
| | rim −150 / 25 | −0.58 | +0.54 | no | – | 1.00 | no |
| | box 45 / 30 | +0.29 | +0.23 | yes | open | 1.00 | studio, 0.030 → masked |
| Soft Studio | key 35 / 25 | +0.23 | +0.19 | yes | open | 0.26 | key: **visible** |
| | fill −55 / 10 | −0.38 | +0.08 | yes | open | 0.00 | **no** |
| | box −55 / 15 | −0.38 | +0.12 | yes | open | 0.00 | studio, 0.024 linear (faint) |
| Dramatic | key 70 / 20 | +0.46 | +0.18 | yes (edge) | open | 1.00 | key: masked |
| | fill −70 / 0 | −0.48 | 0.00 | yes (edge) | open | 0.00 | **no** |

At −18° camera yaw the pattern is the same (the fills of Portrait and Dramatic move onto the sclera).

**Studio rectangle radiance vs. the light it stands for** [C]: the radiance a rectangle of its solid angle Ω needs to
deliver the light's irradiance: `L = I·π / Ω`. The room's convention [V]: a light adds `albedo × colour × N·L`
(`ld_diffuse`), the studio adds `albedo × SH9`, and SH9 holds irradiance / π (`sh9_project`), so a rectangle facing
the normal adds about `albedo × L·Ω / π`. Ω is the gnomonic rectangle's `4·asin(sin a · sin b)` for half angles a, b.
"Preset radiance" is the rectangle's brightest channel; every preset has environment intensity 1.0.

| Preset | Rectangle | Ω (sr) | Preset radiance | Consistent radiance | Ratio |
|---|---|---|---|---|---|
| Neutral Inspection | 0 / 55 (key) | 1.10 | 0.80 | 3.14 | 0.25× |
| Portrait | 45 / 30 (key) | 0.75 | 1.20 | 6.67 | 0.18× |
| Portrait | −150 / 20 (rim) | 0.24 | 1.05 | 18.3 | 0.06× |
| Soft Studio | 35 / 25 (key) | 1.09 | 1.60 | 3.46 | 0.46× |
| Soft Studio | −55 / 15 (fill) | 0.85 | 0.95 | 2.21 | 0.43× |
| Dramatic | −140 / 15 (rim) | 0.17 | 1.60 | 36.0 | 0.04× |

## Appendix B — What was read

- **Code:**
  - `src/viewport/eye_shaders.py`, `eye_pass.py`, `eye_optics.py` (studio, look and iris constants);
  - `lookdev_shaders.py` (`LD_COMMON_SRC`), `lookdev_optics.py` (`Softbox`, `Studio`, `StudioLight`, `LookdevState`,
    `frame_uniforms`), `viewport.py` (`_render_lookdev`, the eye draw);
  - `src/core/scene.py` (`EyeSpec`, `EyeLook`, `EyeIris`);
  - `src/mirai/eye_object.py`, `eye_presets.py`, `lookdev_presets.py`, `controllers/eye_room.py`,
    `controllers/lookdev_room.py`, `lid_controls.py`, `animation/channels.py`, `application.py` (Eye Lab, LookDev);
  - `src/gui/eye_model.py`, `eye_panel.py`.
- **Docs:**
  - `docs/research/EYE_LOOKDEV_PHASE2_ASSESSMENT_2026-11-16.md` (with its addenda: phases 0–5, I-1 … I-14);
  - AD-033 (eye pass), AD-038 §5 (the eye's LOOKDEV variant, LD-D14), AD-039 §5 / §25 / §27 (eye shadow), AD-040 §11
    (reference-PC effect costs);
  - `experiments/drag_cost/RESULTS_EYE_IRIS_REFERENCE_PC_2026-11-16.md`;
  - `docs/design/RENDERING_VISION.md`, `docs/research/RENDERING_TECHNOLOGY_RESEARCH.md` §5.3.
- **Scenes:** every `scenes/*.mirai.json` with eyes (Gollum_Head_03 … 09, Eye_Iris_Import_Test).
- **Not used:** any claim about how Wētā actually shaded Gollum's eyes. None is verified here, and the brief asks for
  Mirai's means, not a reconstruction of a pipeline.
