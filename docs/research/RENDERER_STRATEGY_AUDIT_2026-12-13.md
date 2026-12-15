# Mirai Rendering — Renderer Audit and Future Architecture Strategy

**Status:** AUDIT / RESEARCH. No code change, no decision. Every Intent / Priority / Promotion question is
listed in §11 as open for Manu.
**Corrected 2026-12-13 (Manu's review, „Consistency Correction & Roadmap Reconciliation“):** the status of AD-040
Stage 3 is reconciled with AD-040 §15.12 and AD-039 §26–§27 (Stage 3 is a conditionally accepted *design* whose
*implementation* Manu deferred on 2026-12-01; its gates are open). Affected: M1, §1, §3.1, §5, §6.0, §9, §10, §11.3,
§12. Findings, measurements and option comparisons are unchanged.
**Date:** 2026-12-13
**State inspected:** `main` @ `f96e6ef` (PR #83 merged). Working tree clean, nothing modified. Re-checked at `44b2795`
(AD-048 slices 1–2): no change under `src/viewport/`, the LookDev modules or `src/core/scene.py`'s look types.
**Asked by:** Manu, 2026-12-13 (brief "Mirai Rendering — Renderer Audit & Future Architecture Strategy").
**Binding references read:** `AGENTS.md`, `MIRAI_BASTEL_DEVELOPMENT_SYSTEM.md`, `docs/architecture/REFERENCE_HARDWARE.md`,
`docs/design/RENDERING_VISION.md` (PROPOSAL), `docs/research/RENDERING_TECHNOLOGY_RESEARCH.md`,
`docs/design/LOOKDEV_P2_ARCHITECTURE_UX_PROPOSAL_2026-11-19.md`, AD-024, AD-033, AD-038, AD-039, AD-040, AD-046,
`docs/research/LOOKDEV_PROGRESSIVE_RENDERING_GPU_CPU_REASSESSMENT_2026-12-01.md`, `experiments/lookdev_occlusion/README.md`,
and the code under `src/viewport/`, `src/mirai/lookdev_*.py`, `src/mirai/controllers/lookdev_room.py`, `src/core/scene.py`.

**Evidence tags** (the repo's own, AD-038 §1 / reassessment): **[V]** verified in code at `f96e6ef` (file:line),
**[M-RPC]** measured on the reference PC (quoted from a results file, not re-measured), **[M-C]** measured in the
container (images valid, times not), **[S]** external source (linked), **[E]** estimate with its derivation, **[H]**
hypothesis, **[U]** unknown — no number invented, **[P]** proposal of this document, **[O]** open for Manu.

---

## M1 — what exists, what was tried, what was rejected (read before everything else)

- **Exists:** a three-level renderer is already partly in place. Level A = the **Worklight** (modelling,
  `gl_render_store.py`); Level B = the **LookDev room** (AD-038/039/040: 3 studio lights, analytic studio + SH9, cube
  reflections, key shadow map with PCF/PCSS, dual-lobe GGX, wrap + key-thickness transmission, roughness/normal/
  translucency/specular/relief maps, region materials, eye shell with analytic cornea refraction); and the first piece of
  a Level-C path, the **progressive accumulator** (AD-040 Stage 1 + 2: stored frame, RGBA16F linear mean of 8
  camera-jittered samples). Stage 3 (the whole jittered key) is a **conditionally accepted design whose implementation
  Manu explicitly deferred** (AD-040 §15.12, 2026-12-01: „Do not implement yet“, only after AD-039 §26 A1 is built
  and visually accepted, and with E-5 repeated with visible eyes); see §10, Step A/B.
- **Already decided direction (PROPOSAL, not ADR):** `RENDERING_VISION.md` §9 P4/P5 and `RENDERING_TECHNOLOGY_RESEARCH.md`
  §6: final images through an **external** renderer first (Cycles as benchmark, appleseed as candidate), a custom offline
  renderer only "with evidence". The LookDev proposal §13 cuts the same as stage P5.
- **Tried and rejected for LookDev:** CPU renderer / CPU accumulation / readback (reassessment §7, ruled out on this
  CPU); screen-space AO for the cavity problem (occlusion experiment 2026-12-02: reaches only 13–62 % of the reference
  darkening); bigger shadow maps or more PCF taps (measured flat).
- **This audit therefore does not re-open those directions.** It verifies them against the code, fills the gaps the
  brief names (Options A/B/C, scene interface, Gollum), and adds one option the existing documents do not name: using
  the accumulator already built as a **GL-accumulated final render** (§6, Option D).
- **Stage 3 in detail [V, docs at `d6b96d7`]:** (1) *Design and requirements* — AD-040 §15.4 as revised by §15.12:
  one `key_sample_frame()` helper that moves **all seven** key entries (`u_ld_light_dir/color/size[0]`, `u_key_dir`,
  `u_key_color`, `u_ld_key_up/right`) for skin **and** eye, a per-sample map for both passes, the iris table per sample,
  no eye-look change to pass a comparison (§15.12.2, accepted); gates S3-1 … S3-4 (§15.12.3). (2) *Implementation* —
  **deferred** by Manu (2026-12-01). (3) *Outstanding prerequisites* — A1 (AD-039 §26) is **built** (2026-12-01) but its
  visual acceptance **Q-A1-1** is open (§26.8), as are its reference-PC rows (§26.7) and the §27 crescent fix's practical
  test (§27.6, Q-27-1) and reference-PC row (§27.5); the corrected E-5 with visible eyes (§15.12.4) has not been run, so
  Q-LD3B-6 / Q-LD3B-7 stay open. The earlier E-5 ran with `eyes=False` and is **not** sufficient evidence for Stage 3.

**Contradictions found (one sentence each):**
1. `LookMaps` in Core holds three map paths (`roughness`, `normal`, `translucency`, `src/core/scene.py:545–547`) while the
   skin shader has five map units incl. `specular` and `relief` (`lookdev_shaders.py:96`); the latter two come from
   painted channels (AD-037 Phase 5), not from `LookMaps` — consistent in code, but no single document lists all five
   material inputs.
2. The "Blender 2.79b interchange pipeline" in the brief has **no counterpart in the repository**: the only exports are
   OBJ of the edit object (`src/obj_files.py`), GoZ to ZBrush (`src/interop/goz/`) and the Morph-Lab scene file. The
   2.79b requirement is therefore unverified here [U].
3. The repository has **no license file** (`ls` at root): any GPL question (Blender add-on, libmpv) cannot be settled
   from the repo [U].

---

## 1. Executive Summary

### English

- **Mirai already has a capable, carefully measured real-time renderer** for its hardware. The LookDev room is a
  hand-built, parity-tested GLSL 3.30 forward renderer with three directional studio lights, one shadow-casting key,
  an analytic studio environment, physically based specular (GGX, Schlick, split-sum approximation), a wrap/transmission
  skin model and a dedicated analytic eye. It also already has the seed of progressive rendering (AD-040 Stage 2).
- **The dark-cavity problem (nostrils, mouth, eye sockets) is not a rasterization limit.** The repo's own image
  experiment (2026-12-02) shows: in Manu's saved setting 98–99 % of the cavity light comes from the key, and the visible
  over-lighting comes from the key's *lifted wrap lookup* (an implementation choice, AD-039 §16.7) plus the absence of
  any occlusion for fill/rim/environment (a missing feature). Both are solvable in OpenGL 3.3. Per-vertex visibility
  matched a 768-map reference to ≤ 0.5/255; SSAO did not.
- **True rasterization limits for character work** are few: multi-bounce indirect light inside the mouth, true
  subsurface diffusion through geometry, and refraction/caustics through arbitrary geometry. Everything else on the
  brief's list is missing or partial *implementation*, not a hardware wall.
- **The single biggest reusable asset is the accumulator.** A "final" mode that renders offscreen at a chosen size and
  accumulates hundreds of samples — each sample with a jittered camera, one random hard shadow map for
  fill/rim/environment and, once AD-040 Stage 3 has passed its own gates, a jittered key position on its disc —
  converges toward the same reference the
  occlusion experiment computed. It needs no new API, no new dependency, runs on the reference PC, and reuses the very
  shaders the Artist judges in LookDev, so LookDev and Final never disagree in material response.
- **External path tracing (Cycles) is the right second step, not the first.** It is the only realistic route to true GI
  and random-walk SSS, but on the reference PC it is version-constrained: Blender ≥ 4.2 needs SSE4.2 (the Q9550 has
  SSE4.1) and Blender ≥ 4.0 needs OpenGL 4.3 for its UI [S]. Mirai's eye is an analytic shader without iris geometry,
  and wrap/backscatter have no Principled equivalent, so the export is a *translation*, not a copy — a feature-support
  report is required.
- **An embedded CPU path tracer is not recommended** (Python cannot reach usable ray rates; a native one adds a compiled
  dependency and a second material implementation to a pure-Python project, on a 2008 CPU). **A Vulkan/RT backend is
  premature** while the reference PC is the only PC.
- **Recommendation (corrected):** keep and extend the OpenGL 3.3 LookDev renderer. First close the open validation
  gates as separate items (Stage-2 practical test; A1's visual acceptance Q-A1-1 and its reference-PC rows; the
  eye-visible E-5 of AD-040 §15.12.4). Stage 3 returns for **implementation approval** only after A1 is accepted and
  that comparison is evaluated; this document does not authorise it. The "Final Still" on the existing accumulator
  (offscreen size, sample count, 16-bit/EXR output, per-sample occlusion for fill/rim/env, minimal `RenderSnapshot`) is
  separate future architecture work; only its key-disc ingredient depends on Stage 3. Cycles stays an optional, later
  external backend, tested on the reference PC with a Blender version that actually runs there.

### Kurzfassung (Deutsch)

- **Mirai hat schon einen guten, sauber vermessenen Echtzeit-Renderer.** LookDev ist ein eigener OpenGL-3.3-Renderer
  mit drei Studiolichtern, einem schattenwerfenden Key, Studio-Umgebung, physikalisch begründetem Glanz, einem
  Hautmodell (Wrap + Durchleuchtung) und einem eigenen Augen-Shader. Der Anfang einer schrittweisen Verfeinerung
  (Stufe 2, 8 Samples) ist gebaut.
- **Die zu hellen Nasenlöcher, Mundwinkel und Augenhöhlen sind keine Grenze der Rasterisierung.** Das Bildexperiment
  vom 2026-12-02 zeigt: In deiner Einstellung kommt das Licht dort fast nur vom Key; zu hell macht es die „angehobene
  Abfrage“ des Wrap-Lichts (eine Entscheidung in unserem Shader) und dass Fill, Rim und Umgebung keine Verdeckung haben
  (fehlt nur). Beides geht mit OpenGL 3.3. Deine Antwort auf die Bildtafeln steht noch aus.
- **Echte Grenzen der Rasterisierung** sind wenige: mehrfach gestreutes Licht im Mund, echte Lichtstreuung unter der
  Haut, Brechung durch beliebige Geometrie.
- **Größter Hebel: der vorhandene Akkumulator.** Ein „Finales Standbild“ rendert in wählbarer Größe und mittelt viele
  Samples (Kamera leicht verschoben, Verdeckung für Fill/Rim/Umgebung, später auch die Key-Position auf der
  Lichtscheibe – das ist AD-040 Stufe 3 und hat eigene offene Bedingungen).
  Das läuft auf deinem PC, braucht nichts Neues und nutzt dieselben Shader wie LookDev: was du in LookDev einstellst,
  sieht im Endbild gleich aus, nur sauberer.
- **Cycles (Blender) als zweiter Schritt, optional und extern:** einziger realistischer Weg zu echtem Path Tracing, aber
  neuere Blender-Versionen starten auf deinem PC nicht (4.0+ braucht OpenGL 4.3, 4.2+ einen neueren Prozessor). Das
  Auge und das Wrap-Licht müssen übersetzt werden; Unterschiede werden angezeigt, nicht versteckt.
- **Nicht empfohlen:** ein eigener CPU-Path-Tracer und ein Vulkan-/Raytracing-Backend, solange dein PC der einzige ist.
- **Stufe 3 (wandernder Key) ist nicht freigegeben (korrigiert):** Das Konzept und seine Anforderungen sind
  angenommen (AD-040 §15.12), den Bau hast du am 2026-12-01 ausdrücklich zurückgestellt. Erst wenn A1 (Weiches Licht
  auf dem Auge, AD-039 §26) von dir visuell angenommen ist und der Vergleich E-5 **mit sichtbaren Augen** ausgewertet
  ist, kommt Stufe 3 wieder zur Freigabe. A1 ist gebaut; dein Praxistest (Q-A1-1) und die Messzeilen auf deinem PC
  stehen noch aus.
- **Empfehlung:** zuerst die offenen Prüfungen abschließen (Praxistest Stufe 2, A1-Abnahme, E-5 mit Augen), jede für
  sich. Das „Finale Standbild“ und ein späterer Cycles-Export sind davon getrennte Zukunftsarbeit.

---

## 2. Current Rendering Architecture [V]

### 2.1 Frame path

1. `main.py` creates one pyglet window, 1024×768, **no multisample config** (`src/main.py:429`); the loop redraws every
   1/60 s with vsync (reassessment §1.2).
2. `Viewport.render()` (`src/viewport/viewport.py:1667`) → `_render_meshes()` (`:1713`) → either the Worklight draw of
   `GLRenderStore` or, when `shading == "lookdev"`, `_render_lookdev()` (`:1836`), then overlays (wire, points, gizmo,
   outline, HUD, ImGui).
3. **Geometry:** one `RenderMesh` per object (`render_mesh.py`), packed by `packed_geometry.py`, uploaded into pyglet
   `VertexList`s owned by `GLRenderStore` (`gl_render_store.py`, AD-018). Per-face data (normals, corners, triangle →
   face, UVs) live in **buffer textures** read with `texelFetch` and `gl_PrimitiveID` (AD-018 addendum 2026-10-15/
   2026-11-11). A geometry stage provides barycentrics for the wire. One draw per object (and per region slot in
   LookDev); SubD preview is computed on the CPU (`mirai/subdivision/preview.py`) and drawn as a normal mesh.
4. **Shaders:** all `#version 330 core`, generated from Python strings with `#define` variants. Every LookDev/eye
   function has a **NumPy twin** and a GL parity test (`tests/test_gl_lookdev_parity.py`, `test_gl_eye_pass.py`);
   with all effects off the skin source is pinned by SHA-256 (`PINNED_SKIN_SOURCES_SHA256`). This is unusually strong
   engineering hygiene and the main reason extensions are cheap to verify.
5. **Output:** the skin shader ends in `lookdev_output` = exposure → Reinhard-on-luminance (or clamp) → sRGB encode into
   the **RGBA8 default framebuffer** (`lookdev_shaders.py:298–306`). No HDR target in the interactive path.

### 2.2 Separation of the three levels

| Level (brief) | In code | Owner | Shading model |
|---|---|---|---|
| A Modelling | Worklight | `gl_render_store.FRAGMENT_SRC`, `light_rig.py`, `material.py` (AD-024) | ambient + key + fill with wrap, Blinn–Phong; `ObjectMaterial` (colour, specular, glossiness) |
| B LookDev | LookDev room | `lookdev_pass.py`, `lookdev_shaders.py`, `lookdev_optics.py`, `lookdev_shadow.py`, `lookdev_cube.py`, `eye_pass.py`/`eye_shaders.py`, `controllers/lookdev_room.py` | linear pipeline, `LookMaterial` (Core, scene format ≥ v15) |
| C Final | **not present**. Closest: "Bild speichern" (`lookdev_room.py:950`) = PNG of the window **at window resolution**, documented as "a screenshot … not a render export (P5)"; plus AD-040's accumulator (`lookdev_accum.py`, `lookdev_stored.py`) | — | — |

The Worklight and LookDev materials are deliberately independent ("nothing is mapped between them",
`src/core/scene.py:589`). The LookDev studio (`LookdevState`, `lookdev_optics.py:283`) is **view state** saved under
`view.lookdev` (`src/mirai/view_state.py:84`), not Core document data.

### 2.3 Render targets in use [V]

Default framebuffer (RGBA8 + depth); key shadow map 1024² `DEPTH_COMPONENT24` (2048² in Maximal)
(`lookdev_shadow.py:8, 33`); environment cube RGBA16F, GPU-prefiltered then read back and re-uploaded because of a
driver defect (`lookdev_cube.py`; AD-039 §28: "no cube is a render target" after reference-PC crashes); GPU picking ID
buffer (AD-022); stored frame colour + depth (Stage 1); RGBA16F accumulator + RGBA8 frame copy (Stage 2,
`lookdev_accum.py`: 6 + 3 MiB at 1024×768, 15.8 + 7.9 MiB at 1080p); outline depth copy (AD-042 M4a).
**No post-processing chain** beyond the accumulator composite and the outline pass.

---

## 3. Verified Feature Inventory

Legend: **Built** = in `src/`, tested; **Partial** = an approximation or a restricted form; **Missing** = nothing in
`src/`; **Planned** = in an accepted AD or proposal, not built.

### 3.1 Lighting and shadows

| Item | State | Evidence |
|---|---|---|
| Number of lights, LookDev | **3** directional (key, fill, rim), each with intensity, direction, Kelvin, size | `const int LD_LIGHTS = 3` (`lookdev_shaders.py:233`); `StudioLight` (`lookdev_optics.py:266`) |
| Environment light | analytic studio: dome gradient + up to **4** soft rectangles (`MAX_STUDIO = 4`, `:85`); diffuse via **SH9** (CPU-convolved), specular via prefiltered cube (S5) | `sh9`, `ld_studio`, `LD_CUBE_SRC` |
| Light types | **directional only**. No point, spot, or true area light; "size" widens the GGX lobe (`ld_lobe`) and, with S8, softens the diffuse terminator (sphere-light horizon spline) | `ld_lobe`, `ld_area_wrap` |
| Attenuation | **none** (directional lights; no inverse-square) | shader |
| Worklight lights | key + fill + ambient, no shadow | `light_rig.py`, `gl_render_store.py:132–141` |
| Shadow casters | **only the key**; fill, rim, environment are **unshadowed** | `SHADOW` block subtracts only light 0 (`lookdev_shaders.py:511–561`); AD-039 §4 |
| Shadow technique | one ortho map over the casters' bounding sphere, re-rendered only on a key change; 3×3 bilinear-compare PCF one texel apart, receiver-plane bias, normal offset, polygon offset; softness emulated by rendering fewer texels (`1024/(1+5·size)`); a second "lifted" lookup for the wrap band | `LD_SHADOW_SRC`; reassessment §1.1 |
| Soft shadow (S9) | PCSS: 16-tap blocker search + 2×16 PCF on full-res map; default only in idle tiers | `LD_SOFT_SHADOW_SRC`; AD-040 F-R3 |
| Geometric correctness | hard map is geometrically correct for the key direction; **softness is an approximation** (distance-independent penumbra in S1; PCSS in S9 is the standard approximation); eyeballs cast (AD-039 §25) | — |
| Multiple shadowing lights | **not supported**; the uniform layout and the subtract-the-key design assume one shadowed light | — |
| Jittered key (area-light shadow by accumulation) | **Design conditionally accepted, implementation deferred** (AD-040 §15.4 as revised by §15.12; gates S3-1 … S3-4 and the eye-visible E-5 open) | not in `lookdev_shadow.py` / `lookdev_optics.py` (no `key_sample_frame`) |

### 3.2 Materials and surface

| Feature | State | Evidence |
|---|---|---|
| Diffuse | Lambert + per-channel **wrap** (`wrap × wrap_tint`) | `ld_wrap`, `LookMaterial.wrap/wrap_tint` |
| Specular | GGX + Smith + Schlick, F0 = 0.08 × level (= Principled 3.x convention), spec AA from normal variance; optional dual lobe (S3) | `direct_specular`, `LD_DUAL_LOBE_SRC`, `lookdev_material.f0` |
| Roughness | perceptual (α = r²); map multiplies it | `ROUGHNESS_MAP` |
| Metallic | **Missing** (dielectric only; F0 scalar, no metal tint) | no field in `LookMaterial` |
| Normal maps | Built: tangent space via screen derivatives (no tangent buffer), OpenGL/DirectX green | `LD_NORMAL_MAP_SRC` |
| Specular / relief maps | Built from painted channels (AD-037 Phase 5) | units 13, 14 |
| Texture inputs / masks | albedo (texture or paint composite), up to 4 region materials per object by face region | `LOOK_REGIONS_MAX = 4` (`scene.py:639`), `REGIONS` |
| Transparency | **Missing in LookDev** (`GL_BLEND` disabled, `lookdev_pass.py:399`); the Worklight has only a uniform object alpha (`u_alpha`) | — |
| Refraction | **only the eye**: per-pixel analytic ray through a spherical cornea to an analytic iris/pupil plane (V2/V3) | `eye_shaders.py` header |
| SSS | **Partial**: wrap with per-channel tint (diffusion look) + **key thickness transmission** from the shadow map's depth (S4, ears/nostril wings) + translucency map. No screen-space or texture-space diffusion | `LD_THICKNESS_SRC` |
| Eye-specific | Built and extensive: cornea GGX + studio reflection, wet sclera film, irregularity, lid shadow/band, iris light via cornea (crescent, **can be exaggerated: `crescent` up to 2**), iris relief, pupil edge, sclera colour map | `EyeLook`, `EyeIris` (`scene.py:182–263`), AD-033/035 |
| Skin shading | "Creature Skin" preset = wrap + tint + backscatter + dual lobe + maps; values `PROVISIONAL` | `lookdev_material.py` presets |
| Anti-aliasing | **none interactive** (no MSAA); Stage 2 accumulates 8 Halton-jittered samples at rest | `main.py:429`; `lookdev_quality.halton_offsets` |
| HDR / colour | linear lighting, sRGB in/out, Reinhard on luminance; HDR only inside the accumulator (RGBA16F); output always 8-bit PNG | `lookdev_output`, `_write_image` |

### 3.3 AO, GI, IBL

| Item | State |
|---|---|
| Ambient occlusion | **Missing** in `src/`. Experiment only (`experiments/lookdev_occlusion/`): per-vertex visibility per light = good match; SSAO = poor match |
| Contact shadows | only what the key map + PCSS give; none for fill/rim/env |
| Indirect lighting / GI | **Missing**; SH9 of the studio is environment light, not bounce |
| Image-based lighting | **Partial**: from the *analytic* studio (SH9 diffuse + prefiltered cube specular). No HDRI loading |
| Environment reflections | Built (cube, S5); the eye uses the analytic studio directly |

---

## 4. Current Technical and Visual Limitations

### 4.1 Cavities (nostrils, mouth, eye sockets) — classified

| Observation | Cause | Class |
|---|---|---|
| Cavities read over-lit in Manu's saved setting (key-dominated) | the key's **lifted wrap lookup** lets wrap light past the shadow test (4.4 % nostril / 4.9 % mouth corner of the light; 11–20 % in Manu's view); wrap 0.43 brightens ×1.13–1.19 overall [M-C, occlusion exp.] | **Implementation** (a deliberate trade against §16.7 blotches) |
| Over-lit in lit presets (Dramatic, Soft Studio) | fill/rim/env have **no occlusion**: reference darkens nostril 5–12/255, mouth corner 4–15/255, inner ear 13–15/255 [M-C] | **Missing feature**, solvable in GL 3.3 |
| Eye socket | ≤ 2.3/255 from occlusion in every setting [M-C] → not an occlusion problem | implementation / art (lid terms) |
| Mouth interior (teeth, tongue, back of throat) | key shadow only; no occlusion; no bounce. A real mouth interior is lit mostly by multiply bounced light | occlusion: **missing feature**; bounce: **true rasterization limit** (approximable, see §5) |

**Conclusion [V/M-C]:** the brief's earlier concern is mostly an implementation matter. The one genuinely
rasterization-bound part is multi-bounce light inside a deep cavity, which matters least for Gollum's look because it is
dim by nature.

### 4.2 Other limitations

| Limitation | Class |
|---|---|
| One shadowed light only | implementation (multiple maps fit GL 3.3; costs VRAM + per-pixel ALU) |
| Distance-independent penumbra in S1, stair-steps on soft keys | approximation choice; S9 and the jittered key fix it |
| No anti-aliasing while working | missing feature (MSAA on this card is supported up to 16× [M-RPC], cost unmeasured in LookDev) |
| 8-bit output, window resolution only | missing feature |
| No transparency (hair cards, eyelashes, wet tear line, glasses) | missing feature; order-independent transparency is hard in GL 3.3 but alpha-tested cards + sorted blending are standard |
| No metallic | missing (low priority for characters) |
| No true SSS diffusion | partly rasterization-bound (screen-space diffusion possible; random-walk not) |
| No refraction for arbitrary geometry | **rasterization-bound** (eye is solved analytically) |
| Superadditive cost of the combined effect variant (+5.9 to +20.4 ms vs +1.6/+2.1 ms alone) [M-RPC] | implementation; root cause **[U]** (AD-040's R-2 leave-one-out never run) |
| CPU submission ≈ 10–12 ms per LookDev frame [M-RPC] | Python-side draw submission; the main CPU cost |
| Driver fragility: float/cube render targets crashed on the reference PC (AD-039 §28) | platform risk for any new target format |

### 4.3 Performance profile (all quoted, nothing new measured)

| Item | Value | Source |
|---|---|---|
| Worklight draw, Gollum 21.9k V | 0.56 ms GPU; orbit 1.2 ms | REFERENCE_HARDWARE [M-RPC] |
| Worklight, Gollum_Head_05 framed (cage / SubD 1) | 2.99 / 5.18 ms GPU | reassessment §2.1 |
| LookDev "Hoch", framed / close (SubD 1) | 12.4 / 27.3 ms GPU, wall 22.5 / 39.3 ms | idem |
| LookDev CPU side | ≈ 10–12 ms per frame | idem |
| Stage-2 sample | 10.4 ms framed / 24.4 ms close GPU; 8 samples in 0.4 / 0.75 s | AD-040 §15.11.5 |
| Converged still image | 1.5–1.7 % GPU busy | idem |
| VRAM free in the room | 173 → 155 MiB (Maximal); 305 → 216 MiB over a Stage-2 run | reassessment §2.1; AD-040 §15.11.5 |
| GPU clock trap | idle GPU drops clocks: same frame 11 vs 43 ms | REFERENCE_HARDWARE |
| Topology rebuild (not rendering) | ≈ 1.26 s on gollum_20k, 88 % Python | REFERENCE_HARDWARE |

**Reading:** the Worklight is GPU-cheap and CPU-bound on interaction; LookDev close-ups are **GPU-bound (ALU)**; LookDev
framed is **CPU-bound on submission**. VRAM (512 MiB, ~150–300 MiB free) is the hard ceiling for any new target.

---

## 5. Rasterization Improvement Opportunities

Columns: visual benefit for character work · complexity · performance · GL 3.3 · fit for the reference PC · level
(A Modelling / B LookDev / C Final). Costs are **[E]** unless quoted.

| Technique | Benefit | Complexity | Performance | GL 3.3 | Ref PC | Level |
|---|---|---|---|---|---|---|
| **Jittered key (area-light shadow by accumulation)** — AD-040 Stage 3 (implementation deferred, gates §15.12) | High: contact hardening, correct penumbra, no stairs, eyes included — the eye part is **not yet evidenced** (E-5 ran without eyes) | Low–medium (design accepted; the eye coherence of §15.12.2 adds the alias entries and the per-sample iris table; one depth pass per sample) | one depth pass (0.5–1.2 ms [M-RPC]) + S1 per sample; 0 when converged | yes | yes | B (rest), C |
| **Occlusion for fill/rim/env, accumulated per sample** (one random hard map per sample from the fill/rim disc or env hemisphere) | High in lit presets; the reference itself | Medium: new define in the skin shader, prototype in `experiments/` first | one depth pass + 1 lookup per sample | yes | yes | C (and B at rest) |
| **Occlusion per vertex on the displayed surface** (route (a), recomputed after a pose/morph change) | High in lit presets; matched reference ≤ 0.5/255 [M-C] | Medium: GPU depth maps + per-vertex gather; invalidation on any deformation | event cost [U]; zero per frame | yes | yes, if the bake stays off the drag path | B |
| Revisit the **lifted wrap lookup** (Manu's boards, column 2 vs 3) | High in Manu's own setting (mouth corner −18.5/255) | Low–medium; risk: §16.7 blotches return | none | yes | yes | B, C |
| Screen-space AO | Low for this problem (13–62 % of reference) | Medium | +1–3 ms [E] | yes | marginal | **not recommended** (measured) |
| Multiple shadow-casting lights (fill + rim maps) | Medium; mostly covered by accumulated occlusion in C | Medium (uniforms, 2–3 maps, VRAM 4–16 MiB each) | +1–2 ms per light [E from S1 rows] | yes | tight on VRAM | B optional |
| Camera-jitter AA | Medium–high (LookDev has no AA) | Built (Stage 2) | 0 when converged | yes | yes | B, C |
| MSAA 4× in LookDev | Medium for interactive edges | Low–medium (window config; capture path) | **[U]** on G92 at 1080p | yes | untested | B optional |
| Screen-space reflections | Low for a head (few reflective neighbours; eyes reflect the studio) | Medium | +2–4 ms [E] | yes | poor | **not recommended** |
| HDRI environment (load an equirect EXR/HDR into the existing cube + SH9 path) | Medium–high for realism and for matching an external renderer | Low–medium (cube path exists; readback workaround already there) | event cost only | yes | yes (RGBA16F cube measured) | B, C |
| Better material model: metallic, coat, sheen | Low for Gollum | Low each | small | yes | yes | B later |
| **Screen-space / texture-space SSS diffusion** (separable blur on irradiance, Jimenez-style) | Medium: softens pores and terminator beyond wrap | Medium–high: needs an HDR irradiance target + depth-aware blur | +2–5 ms [E] at 1080p | yes | VRAM + float-target risk (§4.2) | C first, B maybe |
| Transparency: alpha-tested cards, then sorted blending | Needed for brows/lashes/hair later | Medium | proportional to cards | yes | yes | B, C |
| Refraction beyond the eye | Low for characters | High | — | partial | — | **not planned** |
| Approximate GI (one bounce): skin-colour bounce via SH of the head's own radiance, or per-vertex bent normals | Low–medium (warm bounce in the mouth and under the chin) | Medium | event cost | yes | yes | C later |

**Priorities for character work [P]:** (1) jittered key, **when its AD-040 §15.12 gates are met and Manu approves
the build**, (2) occlusion for fill/rim/env decided by Manu's boards,
(3) HDR output at chosen size, (4) HDRI environment, (5) screen-space SSS diffusion only if the still image demands it,
(6) transparency when hair/lashes start.

---

## 6. Final Renderer Options and Comparison

### 6.0 Option D (added by this audit) — GL-accumulated Final Still

**Idea [P]:** the same LookDev shaders, rendered **offscreen** into an FBO at a chosen size (tiles when it does not fit),
averaged over N samples in the existing RGBA16F accumulator. Each sample randomizes: camera sub-pixel (built), the key's
position on its disc (Stage 3), and **one** direction from fill/rim/environment for a hard occlusion map (the method
`OCC_REF` already used in `experiments/lookdev_occlusion/`). Optionally depth of field by jittering the lens of the
likeness camera (AD-042 already stores focal length and sensor). Output 16-bit PNG or EXR plus the 8-bit preview.

- **Dependency on Stage 3 (corrected):** only the key-disc jitter is Stage 3. It reuses `key_sample_frame()` and
  inherits Stage 3's requirements and gates (§15.12.2–§15.12.4) unchanged; it is not built ahead of them. Offscreen
  rendering, output size, tiling, HDR output, camera jitter, the `RenderSnapshot` and the occlusion samples do not
  depend on Stage 3; until Stage 3 passes, a Final Still uses the key as LookDev does at rest (S9). By analogy with
  §15.12.1 [H]: any per-sample change of fill/rim/env visibility must reach the eye pass as well as the skin.
- **Converges to:** exact area-light shadows for the key (with Stage 3), correct visibility for fill/rim/env, AA, DOF.
  **Does not give:** bounce light, true SSS diffusion, arbitrary refraction.
- **Cost [E]:** at 1024×768, framed, ≈ 10.4 ms + 2 depth passes (≈ 1–2.4 ms) ≈ 12–13 ms per sample → 512 samples
  ≈ 6–7 s; close-up (24.4 ms) ≈ 13–14 s. 1920×1080 roughly ×2.6 pixels → 15–40 s. Derived from AD-040 §15.11.5 and the
  depth-pass rows; **not measured**.
- **Memory [E]:** 1080p target 15.8 + 7.9 MiB (measured layout); 4K ≈ 4× → ≈ 95 MiB, too close to the 155–216 MiB free
  → tile above ~2K.
- **Risks:** float FBO behaviour of the driver at new sizes (only 1080p is measured stable); GPU clock drop between
  samples (keep the GPU busy during a final render); an offscreen FBO path for the skin/eye passes that today draw into
  the default framebuffer.

### 6.1 Option A — External rendering (Cycles via Blender, others)

Facts [S]:
- **Blender 4.2+ requires SSE4.2** on Windows/Linux ([4.2 release notes](https://wiki.blender.org/release_notes/4.2/));
  the Q9550 (Penryn) has SSE4.1 (REFERENCE_HARDWARE §2, and NumPy's x86-64-v2 failure there) → **does not run**.
- **Blender 4.0+ requires OpenGL 4.3 on Windows** for its UI ([PR 112575](https://projects.blender.org/blender/blender/pulls/112575));
  whether `blender -b` (background, no window) starts without a GL 4.3 context on this card is **[U]**.
- Blender 3.6 LTS (GL 3.3 era) is the newest line that *may* run fully on the reference PC **[H, to test]**; it has
  Principled BSDF with Christensen–Burley and Random-Walk SSS and OpenImageDenoise. OIDN needs SSE4.1 at minimum
  ([OIDN README](https://raw.githubusercontent.com/RenderKit/oidn/master/README.md), Apache 2.0) → plausible on the Q9550.
- Blender 2.79b: Principled BSDF and Christensen–Burley SSS exist; Random-Walk SSS came in 2.80 and OIDN in 2.81 [H,
  from release history; not re-checked here].
- The 9800 GTX has no Cycles GPU support (CUDA compute 1.1) → **CPU only** on the reference PC [H, consistent with
  Cycles' long-standing sm_30 floor].
- **appleseed:** latest release 2.1.0-beta, 2019 ([releases](https://github.com/appleseedhq/appleseed/releases)) — MIT but
  effectively dormant → not recommended as the first backend despite the earlier research doc.

Integration sketch [P]: Mirai writes an immutable **render package** (evaluated meshes per object as PLY/OBJ with UVs and
normals, textures copied, a JSON with materials, lights, environment, camera, frame range); a small bpy script, run as
`blender -b -P mirai_import.py -- package.json`, builds the scene and renders. Mirai never links Blender; it launches a
process, exactly like `morph_bridge.py` launches the Morph Lab.

Translation table (where it is not 1:1):

| Mirai | Cycles | Fidelity |
|---|---|---|
| base_color, roughness (α = r²), specular level (F0 = 0.08 × level) | Principled Base Color, Roughness, Specular (3.x convention, 0.5 = 4 %) | **exact by design** |
| normal / roughness maps | Normal Map node (tangent space; Blender computes tangents itself), image → roughness | close (tangent frame differs: derivatives vs MikkTSpace) |
| wrap + wrap_tint | no equivalent; approximate with SSS weight + radius from tint | **approximate** |
| backscatter + key thickness | Translucent / SSS | **approximate** |
| region materials (≤ 4 per object, by face region) | material slots by face | exact |
| key/fill/rim (directional, size) | Sun lamps with angle | close |
| analytic studio (dome + softboxes) | bake `ld_studio` to an equirect EXR (the cube path already evaluates it) or emissive planes | close |
| Reinhard-on-luminance, exposure | Blender "Standard" + exposure, or render linear EXR and tone-map in Mirai | exact only if Mirai tone-maps |
| **eye shell** (analytic cornea ray, analytic iris, EyeLook/EyeIris terms) | needs real geometry: cornea dome with glass/IOR 1.376, iris disc with texture, sclera | **re-implementation**; the art-directed terms (crescent ×2, lid band, wet film irregularity) have no direct counterpart |
| SubD preview | export the displayed (evaluated) surface, not a modifier | exact (snapshot) |
| animation (AD-046 keys on control values) | one package per frame of evaluated meshes, or Alembic later | per-frame export is simple and heavy |

Licensing: running Blender as a separate process is unproblematic; a **bpy script distributed with Mirai** is commonly
treated as GPL-bound by the Blender Foundation [H — needs a legal check]; the repo has no license file (M1 note 3).

### 6.2 Option B — Embedded CPU path tracer

- **Python:** Mirai is pure Python + NumPy 2.2.6 (pinned for the Q9550). A NumPy-vectorized BVH traversal reaches at
  best ~10⁵–10⁶ rays/s on this CPU [E]; a 1 MP image × 256 spp × ~4 rays ≈ 10⁹ rays → **hours per still**. `math.hypot`
  already costs 75× the container here (REFERENCE_HARDWARE). Not viable.
- **Native (C++/Embree-class BVH, 4 threads):** order of 10⁷ rays/s on a Q9550 [E, unmeasured] → minutes per still, plus
  OIDN. But it introduces a compiled dependency and build toolchain the project does not have, a **second
  implementation of every material and the eye**, and its own maintenance — exactly what RENDERING_VISION §10 and P5
  rule out "without evidence". Numba was never tested on the Q9550 [U].
- **Verdict:** not recommended now. Revisit only if Option A proves unusable *and* Option D's missing bounce/SSS is the
  limiting factor in Manu's judgement.

### 6.3 Option C — Separate modern GPU backend (Vulkan / RT)

- The reference PC has no Vulkan driver (libmpv needed a stand-in `vulkan-1.dll`, project memory) and no RT hardware.
  A second backend would be untestable on the only PC Manu has (REFERENCE_HARDWARE §1, D-L5), and pyglet's GL context
  is the app's foundation.
- When a modern PC exists, the cheapest gains are **inside GL**: larger/more shadow maps, MSAA, more samples per second
  for Option D, and Cycles on GPU for Option A. A Vulkan/RT backend should be considered only after those, as an
  optional accelerator of Option D's sample loop, never a requirement.

### 6.4 Comparison table

| Criterion | D: GL accumulation | A: Cycles external | B: embedded CPU PT | C: Vulkan/RT backend |
|---|---|---|---|---|
| Runs on reference PC | **yes** (all parts measured except offscreen sizes) | only an old Blender (3.6 [H], 2.79b); CPU only | native: yes, slowly; Python: no | **no** |
| Visual ceiling | area shadows, occlusion, AA, DOF; no bounce, no true SSS | **full GI, random-walk SSS, refraction** | full PT (if fully built) | full PT, real-time-ish |
| Consistency with LookDev | **identical shaders** | translation, feature report needed; eye re-implemented | second implementation | second implementation |
| Integration complexity | low–medium | medium (package + bpy script + eye geometry) | high | very high |
| New dependencies | none | Blender install (external, optional) | native lib + toolchain | Vulkan SDK, bindings |
| Animation frames | yes (same loop per frame) | yes (per-frame packages) | yes | yes |
| Licensing | none | GPL question for the bpy script [O] | depends on libs (Embree/OIDN Apache 2.0) | — |
| Maintenance | low (extends AD-040) | medium (Blender API drift; pin a version) | high | high |
| Time per still on ref PC | seconds–tens of s [E] | minutes–tens of minutes [U] | minutes (native) [E] | n/a |

---

## 7. Scene and Material Architecture Assessment

**Can one scene feed several backends today? [V] Mostly yes, without a framework.**

| Data | Where it lives | Backend-neutral? |
|---|---|---|
| Evaluated geometry (pose, morphs, SubD as displayed) | the `RenderMesh` path from the surface providers (AD-046 keeps playback retention) | yes — the snapshot must read the *displayed* surface, as RENDERING_VISION §2 requires |
| Materials | `LookMaterial` + `LookMaps` + `RegionLook` in Core; painted channels per AD-037 | yes — compact semantic parameters, sRGB colour, perceptual roughness, F0 convention = Principled's |
| Eyes | `EyeLook` / `EyeIris` in Core; geometry = analytic shell | **no** — values are tied to the analytic shader; an external backend needs generated geometry |
| Lights + environment | `LookdevState` (view state, `view.lookdev`) | yes as data; but it is view state, not Core: a final render job must snapshot it explicitly |
| Camera | viewport camera; likeness cameras with focal length/sensor in `view.likeness` (AD-042) | yes — physically described already |
| Quality settings | machine setting (AD-040 §8) | renderer-specific by nature |

**What is needed — and what is not [P]:**
- **Needed:** one function that builds an immutable **render snapshot** (plain data: meshes as arrays, materials, maps
  as paths, lights, environment, camera, size, frame) from the app state. Option D consumes it inside the process;
  Option A serialises it to a package. This is RENDERING_VISION §6's "Final Render Job" boundary, nothing larger.
- **Needed:** a **feature-support report** per backend ("wrap → approximated as SSS", "eye crescent ×1.6 → not
  supported in Cycles"), shown to the Artist, as RENDERING_VISION §6 already demands.
- **Renderer-specific extras:** keep them as optional fields beside the shared ones (the `maps` / `iris` pattern: absent
  = neutral). No per-renderer material graphs.
- **Not needed now:** a general scene-graph abstraction, a node-based material system, USD/MaterialX (fine as later
  export formats, not as internal model), moving lights into Core. The current data already separates intent from
  implementation; only the snapshot is missing.

---

## 8. Gollum-Specific Rendering Requirements

| Requirement | Today | Best route | Level |
|---|---|---|---|
| Realistic skin appearance | wrap + tint + dual lobe + maps (Creature Skin, PROVISIONAL) | keep; add SSS diffusion only if the Final Still shows a need; Cycles random-walk as the reference image | B / C |
| Subsurface scattering | approximated (wrap, key transmission) | D: same approximation, cleaner; A: true SSS | C |
| Fine detail, roughness variation | normal, roughness, specular, relief maps + paint channels | built; benefits most from AA (Stage 2) and HDR output | B |
| Deep shadows in nostrils/mouth | over-lit: lifted wrap + no fill/env occlusion | Manu's boards decide; accumulated occlusion in D; per-vertex in B | B / C |
| Eye reflections + refraction | analytic cornea, studio reflection, wet film | built; D renders it unchanged; A needs eye geometry | B |
| Sclera and iris | sclera colour map, iris image + relief + crescent | built | B |
| Soft skin/eye transition | eye shadows from lids (S2), lid band, "Weiches Licht" on the eye (§26) | built; jittered key improves the lid shadow on the eyeball | B / C |
| Multiple lights | 3 directional, 1 shadowed | D gives all three correct visibility by accumulation | C |
| Indirect light | none | approximate bounce later; true only in A | C |
| Teeth and mouth interior | teeth are drawn with a LookDev material and take part in the key shadow (S1 practical test lists „Zähne“, ATELIER L3; exact caster set not re-verified [H]); no occlusion | occlusion first; bounce only in A | B / C |
| Hair, eyebrows (future) | nothing | alpha-tested cards + accumulation; strands only in A | later |

**Art direction vs physics.** Mirai's eye already proves the pattern the brief asks for: physically motivated terms with
**amounts** that can be pushed past physical (`EyeIris.crescent` up to 2 = exaggerated focusing; `lid_band`, `wet_sclera`,
`highlight_softness` as artist dials). Option D keeps these exactly, because it reuses the shader. Option A cannot
reproduce them without per-term hacks (light linking, extra emissive layers). **Consequence [P]:** the art-directed look
belongs to Mirai's own renderer; an external path tracer serves as a *physical reference* and for shots where GI/SSS
matter more than the dials — not as the place where the look is defined.

---

## 9. Recommended Architecture [P]

```
Core / evaluated scene ──► RenderSnapshot (immutable, plain data)
                              │
         ┌────────────────────┼─────────────────────────┐
         ▼                    ▼                         ▼
  LookDev (interactive)   Final Still (Option D)     Export package (Option A, optional)
  existing passes         same passes, offscreen,    files + JSON → blender -b (pinned
  + Stage 2/3 at rest     N samples, HDR out         version that runs on the PC)
```

- One material model (`LookMaterial` + maps + regions + eye looks), one light model (`LookdevState`), one camera model.
- Final Still is **a mode of the LookDev pass**, not a new renderer: an offscreen target, a sample budget, two extra
  jitter sources (key disc — Stage 3, design accepted, implementation deferred behind its gates; occlusion direction —
  new define), an HDR writer.
- The snapshot is built only when a Final job starts; interactive LookDev keeps reading the live scene (no change to
  the Worklight, to picking or to the modelling path).
- The external export reads the same snapshot and writes a feature-support report.

---

## 10. Phased Development Roadmap [P]

**Corrected 2026-12-13:** Step A and Step B come from AD-039 / AD-040 and are reproduced here, not re-decided. They
are gates, not implementation authorisation. Phases 1–4 below are this audit's proposals and run beside them.

### Step A — Finish outstanding validation (separate gates, no order among them beyond the ADs')

| Gate | Source | State at `d6b96d7` | What it gates (per the ADs) |
|---|---|---|---|
| A-1 Manu's practical test of AD-040 **Stage 2** | AD-040 §15.9 point 3, §15.11.5 | ref-PC run done 2026-12-05; practical test **open** | Stage 2's own stop point; AD-040's status line puts it before Stage 3 („practical test … open, then Stage 3“) |
| A-2 **A1 visual acceptance** (Q-A1-1) | AD-039 §26.8; AD-040 §15.12.2 point 8 | A1 **built** 2026-12-01; practical test **open** | **explicit Stage-3 prerequisite** („built and visually accepted first“) |
| A-3 A1 reference-PC rows (`lookdev +area` with eyes; key drag with an iris look) | AD-039 §26.7 | **open** | A1's own budget check (§2.5's +0.5 ms); not named as a Stage-3 condition |
| A-4 §27 crescent fix: practical test (Q-27-1) and ref-PC row | AD-039 §27.5–§27.6 | built 2026-12-01; **open** | §27's own acceptance; built „before AD-040 Stage 3“ by Manu's decision |
| A-5 **E-5 with visible eyes** | AD-040 §15.12.4 | **not run** | Stage 3 counts as evidenced only after it; Q-LD3B-6 / Q-LD3B-7 are decided on its results |

A-5's required set-up, as AD-040 §15.12.4 fixes it: eyes shown and „Augen-Schatten“ on; Creature Skin*; a glossy eye
set built only from **existing saved look values** (wet film, the cornea's own highlight, a glossy sclera roughness of
the existing values) — no new eye-look values to improve the numbers; per-region masks and errors (mean and p99) for
skin, sclera, iris, cornea reflection and tear-film highlights; JKF16 / JKF32 against S9 and the interactive frame;
the REF = 32 hard keys with **every** key entry moved per key (the coherent reference). The earlier `eyes=False` run
is not evidence for Stage 3.

**R-2 is not a Stage-3 prerequisite [V]:** neither AD-039 nor AD-040 ties Stage 3 to the occlusion boards
(reassessment Q-PR-6). R-2 only steers the cavity fix (Phase 1b).

### Step B — Stage 3 decision gate

When A-2 is accepted and A-5's results are evaluated, Stage 3 comes back to Manu for **implementation approval**, built
to §15.12.2 and gated by S3-1 … S3-4. This document neither approves nor schedules it.

### Phase 1 — Improve the existing renderer (in LookDev)

Steps: (1a) *moved to Step B* — AD-040 Stage 3 is not part of this phase's authorised work; (1b) Manu's verdict on the
occlusion boards, then the chosen fix (lift revision and/or per-vertex occlusion for fill/rim/env, prototype in
`experiments/` first); (1c) HDRI environment into the existing cube/SH9 path (optional).

| | |
|---|---|
| Visual gain | darker, believable cavities in lit presets; a richer environment (1c). (Soft key shadows incl. eyes come with Stage 3, Step B.) |
| Complexity | medium (1b), low–medium (1c) |
| Dependencies | occlusion boards verdict (R-2); not Stage 3 |
| Performance risk | 1b per-vertex: bake time after pose change [U] |
| Impact | LookDev only; Worklight, picking, modelling untouched |
| Acceptance | ref-PC probe rows like Stage 2 (sample cost, converged GPU busy ≈ 1.5 %); pixel comparison against the 32-key / OCC_REF references; Manu's practical test |

### Phase 2 — Renderer-independent scene interface (minimal)

Step: one `RenderSnapshot` builder (plain data) + a feature-support list. No framework.

| | |
|---|---|
| Visual gain | none directly; enables 3 and A |
| Complexity | low–medium |
| Dependencies | Phase 1 not required; AD-046 surface retention for animation frames |
| Performance risk | snapshot of an 87.5k mesh + maps: copy cost once per job [U] |
| Impact | read-only on the app state |
| Acceptance | snapshot round-trip test: LookDev frame from snapshot == live frame (pixel parity, existing GL test style) |

### Phase 3 — Final rendering workflow: Option D first

Step: "Finales Standbild": size, samples, output (PNG 16-bit / EXR), offscreen + tiles, accumulated occlusion, optional
DOF from the likeness camera; later the same per animation frame.

| | |
|---|---|
| Visual gain | noise-free AA, area shadows, occlusion for all lights, chosen resolution, HDR file |
| Complexity | medium (offscreen variants of skin/eye passes; tiling; writer) |
| Dependencies | 1b (occlusion define), Phase 2. The key-disc jitter only after Stage 3 has passed Step B (§6.0); without it the key renders as LookDev's idle tier |
| Performance risk | float FBO at new sizes on this driver; VRAM above ~2K; GPU clock drops |
| Impact | none on interaction (runs only on request; UI shows progress, cancel) |
| Acceptance | ref-PC: 1024×768 and 1920×1080 at N = 256 without GL error, time recorded; image vs OCC_REF / 32-key reference within agreed tolerance; Manu judges a Gollum still |

**Then, optional: Option A (Cycles).** Spike first: does Blender 3.6 LTS (and/or 2.79b) run `-b` on the reference PC;
render one exported Gollum head; compare against the Final Still; time it. Only a passed spike leads to an AD.

### Phase 4 — Future hardware

On a new PC: more samples/s and larger targets for D, Cycles GPU for A, MSAA and more shadowed lights in LookDev.
Vulkan/RT only as an optional accelerator, after a measured need, with D as the always-available fallback.
Acceptance: every feature passes the reference-PC capability check or degrades visibly (AD-040's feature checks).

---

## 11. Risks, Open Questions and Decisions Requiring Artist Approval

### 11.1 Risks

- **Driver:** float and cube render targets have crashed on the reference PC before (AD-039 §28). Every new target
  format/size needs a feature check and a ref-PC run.
- **VRAM:** 512 MiB total, ~150–300 MiB free in the room; 4K finals need tiling.
- **Superadditive shader cost** of the full effect variant is unexplained (AD-040 §14.6's R-2 never run; not this document's R-2); adding defines can tip it.
- **Blender versions:** the only Blenders that run on the Q9550 are old; a pipeline built on 3.6/2.79b will need a
  migration when the PC changes.
- **Eye in external renderers:** the analytic eye has no geometry; an export may look clearly worse than LookDev.
- **Scope creep:** Option D can grow into "a renderer". Keep it to accumulation of the existing passes.

### 11.2 Unknowns (no numbers invented)

Real sample cost at 1080p+ offscreen; per-vertex occlusion bake time on 87.5k; whether `blender -b` 4.0/4.1 runs without
GL 4.3; Blender 3.6 on the Q9550; Cycles CPU time for one Gollum head there; the cause of the superadditive cost;
the 2.79b pipeline Manu means; the project's license.

### 11.3 Offene Entscheidungen für Manu (Deutsch)

| # | Frage | Empfehlung |
|---|---|---|
| **R-1** (Intent) | Wie soll ein „finales Bild“ in Mirai entstehen: **in Mirai selbst** (gleiche Shader wie LookDev, viele Samples) oder **extern in Blender/Cycles** (echtes Path Tracing, aber übersetzte Materialien und Augen)? | Zuerst in Mirai (Option D), Cycles später als optionale Zusatz-Route. |
| **R-2** (Product Truth) | Bildtafeln der Verdeckung (Experiment 2026-12-02): Welche Spalte trifft „nicht zu beleuchtet“ für Nasenloch, Mundwinkel, Ohr? | Deine Antwort steuert nur Phase 1b (die Lösung für die Hohlräume); ohne sie wird nichts an der Abfrage geändert. **Keine Bedingung für Stufe 3** – AD-039/AD-040 verknüpfen beides nicht. **Beantwortet (Manu, 2026-12-15): Spalten 3 und 4** (Referenz und pro Vertex), Wortlaut im [Experiment-README](../../experiments/lookdev_occlusion/README.md#testpunkte-für-manu-etwa-10-minuten). |
| **R-3** (Priority) | Wann soll AD-040 Stufe 3 (wandernder Key) zur Bau-Freigabe zurückkommen? | **Korrigiert:** nicht jetzt. Nach deinen eigenen Bedingungen (AD-040 §15.12) erst, wenn A1 von dir visuell angenommen ist (Q-A1-1, AD-039 §26.8) und der Vergleich E-5 mit sichtbaren Augen ausgewertet ist (§15.12.4). Dann entscheidest du über den Bau; das Finale Standbild braucht Stufe 3 nur für die verschobene Key-Position. |
| **R-4** (Intent) | Wie wichtig ist echtes indirektes Licht und echte Hautstreuung für dich — reicht ein sauberes Bild mit unserem Hautmodell, oder brauchst du den Path-Tracer-Look? | Erst am fertigen Standbild urteilen. |
| **R-5** (Product Truth) | „Blender 2.79b für den Austausch“: Wofür genau nutzt du 2.79b heute (Import, Rendern, Rigging)? Im Repo ist dazu nichts festgehalten. | Kurz beschreiben; dann ist klar, ob der Cycles-Weg über 2.79b oder ein neueres Blender führen soll. |
| **R-6** (Intent) | Das Auge ist bewusst übertreibbar (Sichel bis ×2). Soll der künstlerische Look immer in Mirai entstehen und ein externer Renderer nur als physikalische Referenz dienen? | Ja (§8). |
| **R-7** (Promotion / Recht) | Lizenz: Das Repository hat keine Lizenzdatei. Ein mitgeliefertes Blender-Skript könnte unter die GPL fallen (wie die libmpv-Frage). | Vor einem Cycles-Export klären. |

**Schon offen in den ADs (nicht neu, hier nur gesammelt):** Praxistest AD-040 Stufe 2 (§15.11.5) · Q-A1-1 A1 visuell
angenommen? · Q-A1-2 eigener Wrap fürs Auge? · Q-A1-3 (durch §27 gebaut; Abnahme über Q-27-1) · Q-27-1
Lid-Schatten auf der Iris bei hohem Key · Messzeilen A1 (§26.7) und §27 (§27.5) auf deinem PC · E-5 mit Augen
(§15.12.4), danach Q-LD3B-6 / Q-LD3B-7.

---

## 12. Conclusion — what Mirai should do next, and why

1. **Step A — next:** close the open validation gates, each on its own: Manu's Stage-2 practical test; A1's visual
   acceptance (Q-A1-1) and its reference-PC rows; the §27 test (Q-27-1); the eye-visible E-5 of AD-040 §15.12.4.
   Independently, Manu's choice on the occlusion boards (R-2) steers the cavity fix.
2. **Step B:** only after A1 is accepted and the eye-visible E-5 is evaluated does **AD-040 Stage 3** come back for
   Manu's implementation approval. This audit does not authorise it.
3. **Step C — separate future work:** a short Architecture Gate for a **"Final Still" on the existing accumulator**
   (Option D): minimal `RenderSnapshot`, offscreen rendering, configurable output size, progressive accumulation,
   accumulated fill/rim/environment occlusion and HDR output. Its key-disc jitter waits for Stage 3's gates; the rest
   does not.
4. **Step D — later, optional:** a **spike** — not an integration — for Cycles via `blender -b` on the reference PC
   with a Blender version that actually runs there.

**Why:** the visible problems Manu named are implementation gaps solvable in OpenGL 3.3; the progressive machinery to
solve them is already built and measured; and Mirai's art-directed eye and skin only stay consistent if the final image
comes from the same shaders. External path tracing remains valuable as a physical reference and for GI-heavy shots,
but on today's only PC it is version-constrained, CPU-only and a translation — so it should follow, not lead.

---

### Sources (external)

- Blender 4.2 LTS release notes (SSE4.2 requirement): https://wiki.blender.org/release_notes/4.2/
- Blender PR 112575 (Windows minimum OpenGL 4.3 from 4.0): https://projects.blender.org/blender/blender/pulls/112575
- Intel Open Image Denoise README (SSE4.1 minimum, Apache 2.0): https://raw.githubusercontent.com/RenderKit/oidn/master/README.md
- appleseed releases (latest 2.1.0-beta): https://github.com/appleseedhq/appleseed/releases
