# LookDev: true progressive refinement, GPU load and CPU assistance — reassessment

**Status:** ASSESSMENT (research, English with a German summary). No decision, no code change, no shader change.
**Stage 0 written 2026-12-01** (Manu: „Write the Stage-0 probe as proposed“): [`experiments/lookdev_progressive/`](../../experiments/lookdev_progressive/README.md);
E-5 measured in the container - **the whole jittered key beats S9 in 24 of 24 sets, the map-only key does not; §9.2 and
§9.3 are revised in §13**. **Reference PC run 2026-12-01 (§14): every Stage-0 threshold met** - a still LookDev frame
keeps the GPU 38–86 % busy, the stored frame brings it to 1.3–1.4 % (CPU 56 → 14 %); RGBA16F accumulates stably at
1080p; one sample costs ≤ 30 ms wall; no idle bubble (R-4). **Architecture: [AD-040 §15](../architecture/AD-040-LOOKDEV-LD3-QUALITY.md)
(ACCEPTED 2026-12-01);** Stage 1 next. Asked by Manu (brief of 2026-11-30, file date 2026-12-01 as requested): the LD-3a quality switch does not
make the image better over time, the reference PC's fan ramps up in LookDev, shadow quality is not yet satisfying —
what is the next step?
**State inspected:** `HEAD` @ `5ee7272`. The LookDev files (`lookdev_quality.py`, `gpu_timer.py`, `lookdev_shadow.py`,
`lookdev_shaders.py`) as at `2151c2e` (LD-3a); `viewport.py` as at `b0fba47` (AD-042 M2, the backdrop photo).
**Basis (not repeated here):**
- [AD-040](../architecture/AD-040-LOOKDEV-LD3-QUALITY.md) (LD-3, accepted; LD-3a built §14; the reference-PC run §14.6
  and its proposals R-1 … R-4);
- [LD-3 assessment](LOOKDEV_LD3_ADAPTIVE_PROGRESSIVE_ASSESSMENT_2026-11-25.md) (T1–T5, other applications, §5 design);
- [PCSS assessment](LOOKDEV_PCSS_KEY_SHADOW_ASSESSMENT_2026-11-24.md) (the 32-key reference, the S9 cost diagnosis);
- [AD-039](../architecture/AD-039-LOOKDEV-P3.md) §2.5, §11.1 (P3-0), §16.6–§16.7 (S1 revisions), §24 (S9);
- [REFERENCE_HARDWARE](../architecture/REFERENCE_HARDWARE.md) (PowerMizer clocks, NumPy limits).

**Evidence tags** (as AD-038 / AD-040): **[V]** verified in code at the state above (file:line), **[M-RPC]** measured on
the reference PC, **[M-C]** measured in the container (llvmpipe: images valid, times not), **[E]** estimate with its
derivation, **[H]** hypothesis, **[U]** unknown — no number is invented for it, **[P]** proposal of this document,
**[O]** open for Manu.

---

## Kurzfassung (Deutsch)

- **Warum das Bild in Ruhe nicht besser wird [V]:** LD-3a schaltet nach 0.3 s eine andere Konfiguration ein und ist
  nach **einem** Frame „fertig“ (`ActivityTracker` mit N = 1). Es gibt keinen Akkumulationspuffer und keinen Jitter
  (`samples = 1`, `jitter = False`). Ein deterministischer Rasterizer rechnet danach 60-mal pro Sekunde dasselbe Bild.
  Warten kann es nicht verbessern. Das ist das gebaute Design (verzögertes Einschalten, T5), kein Fehler.
- **Warum die GPU (und die CPU) im Stillstand weiterarbeiten [V]:** pyglet zeichnet jedes Fenster alle 1/60 s neu,
  vsync an. `_render_lookdev` läuft in **jedem** Zustand, auch in „Fertig“ (Converged): Haut, Augen, Schatten, Cube,
  komplett. Gemessen kostet ein LookDev-Frame mit allen Effekten 8–12 ms GPU (Kopf im Bild) und 21–27 ms GPU
  (Nahansicht), dazu rund 10–12 ms CPU für das Absenden [M-RPC]. Im Stillstand wird diese Last nie kleiner. Das passt
  zum Lüfter; ob GPU- oder CPU-Lüfter, ist nicht gemessen [U].
- **Wichtigster erster Schritt [P]: „Standbild-Cache“.** Das zuletzt gerechnete LookDev-Bild (Farbe **und** Tiefe)
  wird in einer Textur gehalten. Solange sich die Frame-Signatur nicht ändert, wird es nur noch eingeblendet statt neu
  gerechnet. Das senkt die Last in Ruhe auf fast null, ohne Shader-Änderung, ohne Float-Textur, und ist zugleich das
  Fundament für echte Verfeinerung.
- **Dann echte Verfeinerung [P]:** Mitteln leicht verschobener Bilder (Halton-Kamera-Jitter: Kantenglättung, die
  LookDev heute gar nicht hat), **in linearem Licht** (das Bild ist sRGB-kodiert; ohne Dekodieren würden Halbschatten
  und Kanten zu dunkel), mit **Ratenbegrenzung** (eine Probe alle 50–300 ms je nach gemessener Kosten, statt jeden
  Tick), und Stopp bei N Proben.
- **Schatten [P]:** In Ruhe der **wandernde Key** (eine harte Karte pro Probe aus einem Punkt der Lichtscheibe,
  gemittelt) statt S9 mit gedrehten Abfragen. Das konvergiert gegen genau die 32-Key-Referenz der PCSS-Bewertung,
  braucht keine Shader-Änderung und gibt den Augen denselben weichen Schatten. Beim Arbeiten bleibt S1.
- **Größte Schatten-Mängel [V/H]:** (1) bei weichem Key ohne S9 hat die Karte nur 315–372 effektive Texel
  (Soft Studio, 0.45) – daher Treppen und ein fester Halbschatten; (2) kein Kontakt-Härten ohne S9; (3) Fill, Rim und
  Umgebung werfen **keinen** Schatten, es gibt keine Verdeckung (AO) – Falten und Nasenlöcher bekommen Umgebungslicht
  [H: vermutlich ein großer sichtbarer Anteil]; (4) die teure Kombination aller Effekte (+6 bis +20 ms statt +2 ms
  einzeln) – nicht die Schattenabfrage selbst. Größere Karten oder mehr Abfragen helfen kaum (gemessen).
- **CPU-Hilfe:** **nicht** im ersten Entwurf. Die CPU ist im LookDev-Raum schon der Engpass beim Arbeiten (10–12 ms
  pro Frame). Rücklesen eines Bildes kostet auf diesem PC mit Sicherheit mehr als die GPU-Arbeit, die es ersetzen
  würde. Ein eigener CPU-Renderer (C) scheidet aus. Die sinnvolle CPU-Rolle ist die, die sie schon hat: Signatur,
  Planung, Budget. Später höchstens als Forschung: niederfrequente Vorberechnung (z. B. Verdeckung pro Vertex) in Ruhe.
- **Nicht bauen:** temporale Reprojektion, Entrauschen, CPU-Renderer, CPU-Akkumulation, Supersampling eines Frames,
  gedrehte Abfragen (`ACCUM_JITTER`) in der ersten Stufe, eine Änderung der pyglet-Schleife.
- **Kleinstes aussagekräftiges Experiment:** eine Sonde in `experiments/` (kein `src/`), ca. 5 Minuten auf dem
  Referenz-PC: Last in Ruhe heute vs. nur Einblenden; Kopie/Einblenden-Kosten; ob ein bildschirmgroßes RGBA16F- oder
  RGBA16-Ziel 600 Frames stabil bleibt; Kosten einer Probe mit Kamera-Jitter und mit wanderndem Key (Tiefen-Pass
  einzeln gemessen, R-4); dazu im Container das Bild des wandernden Keys (N = 8/16/32) gegen die Referenz.

---

## 0. Scope and method

- **Read:** the documents listed under *Basis*; the code of the LookDev frame path (`viewport.py`, `lookdev_pass.py`,
  `lookdev_shadow.py`, `lookdev_shaders.py`, `lookdev_optics.py`, `lookdev_quality.py`, `gpu_timer.py`), the app's
  per-tick step (`application.py` `_quality_step`), the main loop (`main.py`) and pyglet 2.1.19's window / event-loop
  defaults (installed in the container only to read its source).
- **Measured:** nothing new. Every time below is quoted from an existing reference-PC or container run, or derived from
  one with the derivation shown.
- **"Dev Mode":** the brief's „LookDev's Dev Mode“ has no counterpart in the code or docs; this document reads it as
  the LookDev room (`shading == "lookdev"`), with any effect set.
- **Not touched:** Worklight, the Modelling Room, Core, the scene format, public APIs, shaders, `config/keymap.json`.

---

## 1. The current architecture, verified

### 1.1 Status of each part

| Part | Status | Where |
|---|---|---|
| Effect switches S1–S9 (`LookdevEffects`, `effective`) | **built** | `lookdev_optics.py`; AD-039 §16–§24 |
| Key shadow map: 1024², `DEPTH_COMPONENT24`, ortho over the casters' bounding sphere, re-rendered only on a key change (`KeyShadow.key`) | **built** | `lookdev_shadow.py:170–250` |
| Softness as *effective resolution* `1024 / (1 + 5 · size)` texels, 3 × 3 bilinear-compare PCF one texel apart, receiver-plane bias, normal offset 1.5 texels, polygon offset (2, 4); a second "lifted" 3 × 3 for the wrap (18 compare fetches per pixel) | **built** | `lookdev_optics.py:442–515`, `lookdev_shaders.py:559–614`, `:445–492` |
| S9 soft shadow (blocker search 16 + 2 × 16 PCF on the raw depth, full-resolution map) | **built**, default off | `lookdev_shaders.py:682–768`; AD-039 §24 |
| Only the **key** casts; fill, rim and the environment (cube / SH) are unshadowed; no ambient occlusion on the skin | **built (by design)** | AD-039 §4 (`:355`, `:435`); grep: no occlusion term in `lookdev_shaders.py` |
| Environment cube: GPU prefilter, read back and uploaded (driver defect workaround), once per studio change | **built** | `lookdev_cube.py:13`, `:147`, `:214`; AD-039 §11.1 run 4–5 |
| LD-3a: `RenderConfig`, `resolve`, `ActivityTracker`, `AutoTier`, `IdleCeiling`, block „Qualität“, machine setting | **built** | `lookdev_quality.py`; AD-040 §14 |
| Frame signature `Viewport.lookdev_signature` + its completeness test (G-6) | **built** | `viewport.py:652–683` |
| `GpuTimer`: ring of 3 `GL_TIME_ELAPSED`, non-blocking, around `_render_lookdev` only | **built** | `gpu_timer.py`; `viewport.py:1484–1495` |
| `KeyShadow.update(..., defer)`: every / every_2nd / frozen while Interactive | **built** | `lookdev_shadow.py:224–250` |
| Maximal: second `KeyShadow(2048)`, `EnvCube(samples=256)` | **built** | `lookdev_pass.py:168–205` |
| R-1 (Auto 12 → 18 ms), R-2 (a real Mittel), R-3 (drop every_2nd), R-4 (time the depth pass, skip map frames in Auto) | **proposed, not built** (`AUTO_TARGET_MS = 12.0`, `_MITTEL_OFF = ("soft_shadow",)`, `SHADOW_UPDATES` still has `every_2nd`) | `lookdev_quality.py:43`, `:62–63`, `:76`; AD-040 §14.6 |
| LD-3b: accumulation, Halton camera jitter, `ACCUM_JITTER` rotated taps, crossfade, converged = composite only, `accum_rgba16f` feature, jittered key as candidate | **proposed (accepted architecture), not built**; gated on the §11.2 probe, which is **not written** | AD-040 §6, §11.2, §12.1 point 3 |
| PCSS prototypes K16c and variants, the 32-key reference renderer `compare.render_reference` | **experimental** | `experiments/lookdev_pcss/` |
| Prefiltered soft shadow (min-depth pyramid + moment map, Q-PCSS-5 b) | **proposed, never prototyped** | PCSS assessment §11 |
| Everything in §9 / §10 of this document | **proposed here** | — |

### 1.2 How a LookDev frame is produced today [V]

1. `pyglet.clock.schedule_interval(_tick, 1/60)` and `pyglet.app.run()` (default `interval=1/60`) redraw every window
   every 1/60 s (`main.py:836–837`; pyglet `app/base.py:115`). The window is created without an explicit `vsync`, and
   pyglet's default is `vsync=True` (`window/__init__.py:445`, `:581–584`; `pyglet.options['vsync']` is `None`).
   A driver-panel override of vsync on the reference PC is **[U]**.
2. `_tick` → `Application.update_viewport(dt)` → `_quality_step(dt)` (`application.py:2421–2448`): GPU times of earlier
   frames feed Auto (Interactive frames) or the idle ceiling; the signature is built; the tracker steps; `resolve` picks
   the `RenderConfig`; `set_lookdev_config(config, tag=(state, tier, refine))`.
3. `on_draw` (`main.py:714–741`): clear, `viewport.sync()`, `viewport.render()` → `_render_meshes()` → **always**
   `_render_lookdev` when `shading == "lookdev"` (`viewport.py:1484–1495`) — there is no branch on the activity
   state. Then the overlays (`_render_overlays`, depth-tested wire / highlight layers: `gl_line_overlay.py:239–258`),
   gizmo, HUD, triad, ImGui, menus.
4. `_render_lookdev` (`viewport.py:1553–1630`): `KeyShadow.update` (renders only on a key change), `EnvCube.update`,
   region slots, background, backdrop photo (`:1610`), then every skin / eye draw with the program for the effects in
   force ∩ the config's effects. The skin shader ends in `lookdev_output` = exposure → tone curve → **`srgb_encode`**
   (`lookdev_shaders.py:298`), into the RGBA8 default framebuffer.

### 1.3 A gap found on the way [V]

`_render_lookdev` draws the AD-042 backdrop photo (`viewport.py:1610`), but `lookdev_signature` (`:652–683`) does not
contain the backdrop (image, placement, opacity). The LD-3a completeness test (G-6) predates AD-042 (`b0fba47`).
- **Today:** harmless. The frame is redrawn every tick anyway; at worst a backdrop change does not count as
  "Interactive".
- **With any form of frame reuse or accumulation (§9):** a backdrop change would leave a stale image. The backdrop must
  join the signature, and G-6 must get its row, **before** a composite-only state exists.

---

## 2. Bottlenecks, from the existing measurements

All [M-RPC] at 1024×768 unless named; source AD-040 §14.6 (the LD-3a run, `Gollum_Head_05`, framed ¾ and close), with
AD-039 §11.1 (P3-0) and PCSS §8.2 / §8.4. "CPU" in the probe rows = the probe's wall of the draw + `glFinish`.

### 2.1 The numbers that matter

| Item | cage framed | SubD 1 framed | cage close | SubD 1 close |
|---|---:|---:|---:|---:|
| Worklight (modelling) GPU | 2.99 | 5.18 | — | — |
| LookDev, no effect, GPU | 2.42 | 3.28 | — | — |
| Entwurf (cube, regions, maps) GPU | 2.38 | 3.17 | 5.81 | 6.90 |
| **Hoch (all 9 effects) GPU** | **8.30** | **12.42** | **20.65** | **27.25** |
| Hoch wall (probe "CPU") | 20.57 | 22.50 | 31.63 | 39.27 |
| idle Hoch / Maximal GPU | 8.26 / 8.49 | 12.44 / 12.71 | — | — |
| drag, map every frame, GPU / wall | 21.35 / 22.43 | 27.67 / 29.11 | — | — |
| drag, map frozen, GPU / wall | 8.42 / 20.49 | 12.66 / 21.15 | — | — |

Further facts:
- **The CPU side of a LookDev frame is ≈ 10–12 ms** and no tier reaches it (wall ≈ GPU + 10–12 ms in every static row;
  LD-1 room: 11.6 / 12.6 ms with 2.4 / 3.3 ms GPU) [M-RPC].
- **The effects are superadditive** [M-RPC]: the six effects Entwurf leaves out cost +1.6 / +2.1 ms one by one but
  +5.9 / +9.3 ms together framed and +14.8 / +20.4 ms close. [H] register pressure / occupancy of the combined skin
  variant on G92 (the pass is ALU-bound: PCSS §8.4, `nofetch ≥ K16c`). Which effect tips it is **[U]** (R-2's
  leave-one-out rows were never run).
- **Shadow lookup cost does not depend on map size** (1k × 9 = 2k × 9: +1.11 / +1.09 ms) and barely on tap count
  (×9 → ×16: +0.06–0.3 ms) [M-RPC, P3-0 run 2].
- **The depth pass alone is 0.5–1.2 ms** (512²–2048²), yet re-rendering the map every frame reads +12.9 / +15.0 ms
  GPU but only +1.9 / +8.0 ms wall [M-RPC]. [H, AD-040 finding 6] `GL_TIME_ELAPSED` includes a GPU idle bubble after
  the depth pass's FBO switch. R-4 would confirm it; not yet run.
- **S9 costs nothing measurable at the framed view** in the room (−0.01 ms), but +1.4 to +6.1 ms in the PCSS bench
  (+2.6 to +3.3 ms close for the cheapest form) [M-RPC]. The two disagree; the room's framed rows hide it [H].
- **Maximal:** +0.2 ms per converged frame; its first refine frame 108.8 ms GPU (2048² map creation + 82.5 ms
  256-sample cube build), once [M-RPC].
- **VRAM free in the room: 173 MiB, 155 MiB after Maximal's 2048² map** [M-RPC, §14.6]. This is lower than the
  242–311 MiB of P3-0 that AD-040 §6.6 quoted for LD-3b's budget.
- **GPU clocks:** with Windows' default power mode, a CPU-bound frame lets PowerMizer clock down after ≈ 300 ms of
  idle GPU; the same frame then costs ≈ 43 instead of 11 ms [M-RPC, REFERENCE_HARDWARE]. Conversely, *any* steady
  stream of GPU frames keeps the card at 3D clocks.

### 2.2 What this means for load and heat

- **The load is continuous, independent of whether the image changes [V].** Every state, Converged included, redraws
  the full LookDev frame at the loop's rate.
- **GPU share of wall time, derived [E]:** at the probe's wall times the app cannot hold 60 Hz in LookDev with all
  effects (20.6–39.3 ms per draw, plus the app's tick, swap and ImGui, which the probe excludes). With vsync that
  quantises to about 30 or 20 fps. GPU busy share ≈ GPU ms / frame interval:
  - framed: 8.3 / 33.3 ≈ 25 % (cage), 12.4 / 33.3 ≈ 37 % (SubD 1);
  - close: 20.7 / 33.3 ≈ 62 % to 27.3 / 33.3 ≈ 82 % (or 27.3 / 50 ≈ 55 % at 20 fps);
  - for comparison, the Worklight at 60 Hz: 3.0 × 60 ≈ 18 %, 5.2 × 60 ≈ 31 %.
  - These are **upper bounds** if the timer includes idle bubbles. The real frame rate of the app in LookDev is
    **[U]** (never measured in the window, only in the probe).
- **Reading:** framed, the GPU share is not dramatically above the Worklight's; close-ups are. What is certain is that
  the GPU never gets a rest, so PowerMizer keeps 3D clocks, and that a CPU core spends ≈ 10–12 ms per frame on the
  submission of an unchanged image. Which fan Manu hears (GPU or CPU) is **[U]**; both components work continuously.
- **Consequence:** the thermal remedy is **not** to shave milliseconds off the frame (the measurements show no single
  cheap lever, §2.1). It is to **stop rendering an image that has not changed**.

---

## 3. Why LD-3a does not progressively improve the image

Five verified causes, each sufficient on its own:

1. **N = 1.** `ActivityTracker(wait, samples=1)` is constructed with the wait only (`application.py:2391`); Refine
   becomes Converged after one frame (`lookdev_quality.py:209–212`).
2. **No sample varies.** `RenderConfig.samples = 1`, `jitter = False` in every configuration `resolve` returns
   (`lookdev_quality.py:89–90`, `:142`, `:149`). Nothing in the frame depends on a sample index.
3. **No memory between frames.** There is no accumulation target. Each tick draws straight into the default
   framebuffer, which `on_draw` cleared (`main.py:718`). A deterministic rasterizer gives the identical image every
   tick.
4. **Refine and Converged draw the same configuration** (`resolve` ignores the difference, `:137–142`). The only visible
   change is the one switch at the end of Settling (S9 on; with Maximal, the 2048² map and the 256-sample cube).
5. **„In Ruhe verfeinern“ is off by default** (F-R2). With it off, every state draws the interactive tier: settling
   changes only the status line.

So LD-3a is exactly technique **T5 (delayed activation)** of the LD-3 assessment, as designed and accepted. Progressive
improvement needs **T2 (accumulation of varying samples)**, which is LD-3b and is not built. LD-3a also has a cost
property the brief points at: **Converged keeps paying the full frame** (§2.2), and Maximal adds +0.2 ms to it.

---

## 4. Critical assessment of the LD-3b proposal (AD-040 §6)

### 4.1 What holds up

- **The frame signature and the activity state are built and tested** (G-4, G-6). They are the hard correctness part of
  any accumulation, and they are change-driven rather than input-driven: a later animation clock, a ZBrush re-import
  or a slider all invalidate through one rule.
- **Camera jitter at one point** (`camera_uniforms`, read by both passes) with no shader change; picking never
  jittered.
- **Accumulate after the meshes, before the overlays**: gizmo, HUD, ImGui stay live and unjittered.
- **Converged = composite only**: the right end state, and the cure for §2.2.
- **Probe first** (`accum_rgba16f`), because of the measured float-FBO defect.
- **Explicit exclusion of reprojection and denoising** (AD-040 §0.3). This document confirms both (§5.3).

### 4.2 What is missing or wrong

| # | Issue | Evidence | Consequence |
|---|---|---|---|
| L-1 | **Averaging encoded values.** §6.1 copies the RGBA8 frame and mixes it into RGBA16F; the frame is tone-mapped and **sRGB-encoded** in the shader | `lookdev_shaders.py:298` | The mean of encoded values is darker than the encoded mean (sRGB is concave): a 50 % penumbra shows as 0.5 instead of ≈ 0.735 encoded, AA edges darken. The PCSS reference averaged in linear light. **Fix:** decode to linear on accumulate, encode on composite. A residual bias remains because the tone curve is applied per sample [E: small; measurable against REF] |
| L-2 | **Overlays need depth.** "Converged: step 3 alone" composites colour only | wire / highlight layers are depth-tested (`gl_line_overlay.py:239–258`); `set_lookdev_wire` shows the wire in the room | Without the mesh depth the wire and hover lines would draw through the head. **Fix:** keep the depth of an **unjittered** sample in a depth texture and write it back in the composite (`gl_FragDepth`). +3 MiB at 1024×768 |
| L-3 | **No load limit while refining.** One sample per tick until N; the 50 ms ceiling bounds latency, not load | AD-040 §6.4 | During Refine the GPU runs as fast as vsync allows (the brief's "1 fps can still keep the GPU busy"). **Fix:** a duty-cycle scheduler (§6) |
| L-4 | **`ACCUM_JITTER` (rotated S1 / S9 taps) costs shader changes and new pins** for little: with a jittered key the S1 lookup needs no rotation; with S9 each sample pays S9's ALU-bound cost and keeps its systematic error (1.83 / 255) | AD-040 §6.2, §6.5 (i); PCSS §8.4 | Drop it from the first accumulation stage; decide on the image comparison |
| L-5 | **Float target is the only plan**, with RGBA8 as fallback | AD-040 §6.6 | `GL_RGBA16` (16-bit **unorm**, not float) is a colour-renderable format GL 3.3 requires and sidesteps the observed float-FBO defect class. Running mean in [0, 1] linear: 1/65535 steps [E: ample for N ≤ 64]. Probe both |
| L-6 | **Memory budget used the P3-0 VRAM figure** (242–311 MiB free) | AD-040 §6.6 vs §14.6 | Real figure 155–173 MiB. Still enough (§9.5), but the margin is about half of what LD-3b assumed |
| L-7 | **The signature misses the backdrop** | §1.3 | Stale image in a composite-only state |
| L-8 | **Jittered key shares the interactive map instance** (implicit) | `KeyShadow.key` includes `key_dir` (`lookdev_shadow.py:219`) | Each jittered sample overwrites the cached central map; the first interactive frame after refining re-renders it (the +2–8 ms wall bubble). A separate instance (+4 MiB) keeps the interactive map valid |
| L-9 | **Fixed N per tier only** | AD-040 §2.2 | Fine as the convergence rule (deterministic, testable). But N should follow the shadow mode: camera-only AA converges in 8–16 samples, a jittered key needs ≈ 32 to match REF's 32 directions |
| L-10 | **Crossfade needs a third full-screen texture** (`last_interactive`) | AD-040 §6.1 | Acceptable (+3 MiB). The stored frame of §9.1 *is* that texture, so it costs nothing extra |

### 4.3 Verdict

The LD-3b skeleton is right: signature, accumulate-then-composite, camera jitter, converged = composite only, probe
first. It needs four corrections before it is built: linear accumulation (L-1), depth restore (L-2), a load scheduler
(L-3) and the backdrop in the signature (L-7). Two simplifications make it cheaper and lower-risk: no `ACCUM_JITTER`
in the first stage (L-4), a jittered key in its own instance as the idle shadow (L-8). And one reordering: the
composite-only path is valuable **without** accumulation, so it should come first (§9.1).

---

## 5. Progressive strategies compared

### 5.1 What to accumulate

| # | Strategy | Shader change | New GPU memory (1024×768) | Per-sample cost | Correctness risk | Gain |
|---|---|---|---|---|---|---|
| S-A | **Full frame**, camera jitter (+ jittered key in Refine) | none to existing programs (new accumulate / composite programs) | ≈ 13–17 MiB (§9.5) | one full frame (+ map pass with the jittered key) | low: every sample is a complete valid image of one signature | AA everywhere, correct soft key shadow, eye shadow too |
| S-B | Full frame + rotated PCF / S9 taps (`ACCUM_JITTER`) | new define, new pins | as S-A | full frame incl. S9's ALU | low | S9's noise gone, its bias stays |
| S-C | **Shadow only, screen space**: a visibility pass writes `vis` / `vis_wrap` into a buffer, accumulated; the skin pass reads it instead of doing PCF | new skin define + a visibility program; MRT or an extra geometry pass | + RG target(s), ≈ 3–6 MiB | visibility pass (geometry + 18–48 fetches) per sample; the skin pass once | medium: the buffer must match camera jitter per sample, or AA and shadow edges disagree | could cut the skin variant's register pressure [H] |
| S-D | Shadow in light space / texture space (UV lightmap) | new programs + UV-space raster | per object, size of the UV atlas | per sample per object | high: seams, overlapping UVs, SubD / topology changes | none beyond S-A for a still image |
| S-E | Separate accumulators per pass (skin / eye / shadow) | several | several targets + depth compositing | as S-A | high: depth compositing of separate passes | none beyond S-A |
| S-F | Prefiltered shadow maps (min-depth pyramid + moments) at map-update time | new defines, a filter pass, float targets | ≈ 8–16 MiB [E] | per-pixel cheaper than S9 [E] | medium: light bleeding (the §16.7 class); float-FBO defect | **not progressive**: a better *interactive* soft shadow |
| S-G | Supersample one still frame (render 2× per axis offscreen, downsample) | none | ≈ 24 MiB (colour + depth at 4×) | ≈ 4× a frame in one go: 33–110 ms [E from §2.1] | low | AA only; one heavy frame instead of spread-out work; breaks the 50 ms latency ceiling in close-ups |
| S-H | MSAA (offscreen multisampled target) | none | 4× colour + depth | geometry-edge AA only, every frame | low | interactive AA later (P4); no shadow or shader-aliasing gain |

**Recommendation [P]: S-A**, in two steps (camera jitter first, then the jittered key). Reasons:
- Accumulating the complete image is the only option that is **correct by construction**: every sample is a valid
  image of the same signature, so the mean is the image's integral over the jitter domain. Nothing can get out of step.
- The deterministic parts recomputed per sample (skin BRDF, cube, S8) are waste, but bounded: N samples ≈ N frames,
  spread over 1–5 s at a limited duty (§6). Shadow-only accumulation (S-C) would save part of each sample [U: how
  much depends on the superadditive cost, which is not attributed] at the price of a skin-shader change and a second
  geometry pass. It becomes interesting only if R-2's leave-one-out rows show the shadow lookups tip the combined
  variant; then S-C is a *cost* measure for interactive frames too.
- S-F is not an alternative to progression but to S9 *during interaction*. With S-A in Refine, the interactive frame
  can stay on S1, so S-F is needed only if Manu wants soft cast shadows while orbiting (§8.4).

### 5.2 Jitter sources

| Source | What it converges to | Cost per sample | Shader change |
|---|---|---|---|
| Camera sub-pixel offset, Halton(2, 3) | box-filtered AA of edges, highlights, normal-map aliasing | none extra | none (projection on the CPU) |
| **Key direction over the disc** (cone with sin σ = size · sin 40°, the S8 / REF mapping), hard map at full resolution (`key_size = 0`) | the 32-key area reference (PCSS §2), contact hardening by construction; eyes included | depth pass 0.5–1.2 ms + bubble (+1.9 / +8.0 ms wall) [M-RPC] | none: the map changes, not the lookup |
| Rotated PCF / S9 taps | S9 with 16 · N taps | none extra | yes (`ACCUM_JITTER`) |

**Note on the jittered key [V/H]:** REF moved the *whole* key (shading and shadow) to each direction, with S8 off. The
production variant would move only the **map**: the shading keeps the central direction and S8's analytic band, and
the lookup's normal offset is projected off the central `u_ld_light_dir[0]` (`lookdev_shaders.py:572–573`). Whether this
matches REF as closely, and whether per-sample hard maps from grazing directions bring back terminator self-shadowing
(the §16.6 / §16.7 class), is **[U]**. It is exactly what the container image comparison (§10, E-5) must answer before
any `src/` work.

### 5.3 Confirmed exclusions

- **Temporal reprojection (T3):** needs motion vectors of skinned, morphed, SubD-evaluated surfaces and history
  rejection; ghosting during the very interactions Mirai is about (pose, morph). The signature rule already gives "no
  ghosting by construction" by resetting on every change.
- **Denoising (T4):** nothing noisy to denoise: S-A converges deterministically in 16–32 samples. A learned denoiser
  (OIDN) is a large dependency; on a Q9550 at 1024×768 its run time is [U] but certainly not interactive [E].

### 5.4 Convergence and invalidation

- **Convergence criterion [P]:** a fixed N per mode (camera-only 16; with the jittered key 32). Deterministic,
  testable, no GPU→CPU readback. An adaptive (variance-based) stop needs a reduction or a readback per sample and
  saves at most a few samples; not worth it at these N.
- **Invalidation [V + P]:** the existing rule stays — any signature change resets n = 0 in the same tick, before
  drawing. Extended: the cache key of the stored image is `(signature, RenderConfig, sample index)`; a resize
  reallocates. Additions to the signature: the backdrop (§1.3). The completeness test G-6 grows a row per addition.
- **Morph, rig, mesh, material, light, camera** are already covered through `content_revision` / `layout_revision`,
  the model matrix, `LookDraw`, `LookdevState`, `camera_uniforms` [V, G-6].

---

## 6. GPU workload and scheduling

### 6.1 Principle

GPU load = (GPU time per rendered frame) × (rendered frames per second). LD-3a only ever touches the first factor.
The scheduler below controls the second, which is where the idle load is.

### 6.2 Proposed per-tick decision [P]

| State | What the tick renders | GPU per tick [E] |
|---|---|---|
| Interactive | a full frame (interactive config), stored | as today |
| Settling | the stored frame, composited — re-rendered once only if the config changed (the first Settling frame brings a frozen map up to date) | composite only |
| Refine, sample due | one jittered sample → accumulate → composite | one frame (+ map pass with the jittered key) |
| Refine, sample not due | composite of the current mean | composite only |
| Converged | composite of the final mean | composite only |

- **Sample due:** `now − last_sample ≥ interval`, with `interval = clamp(sample_ms / D, 1 tick, 300 ms)`. `sample_ms`
  is the p50 of the last measured samples (the existing `GpuTimer`, tag = state); `D` is a **duty budget**
  (`PROVISIONAL` 0.25 [P]). Examples [E]: a 12 ms sample → every 48 ms (≈ every 3rd tick); a 40 ms close-up sample with
  the jittered key → every 160 ms. N = 16 converges in ≈ 0.8–2.6 s, N = 32 in ≈ 1.5–5 s. The brief's "one step every
  100–300 ms" falls inside this range; the duty form adapts to the view instead of fixing the interval.
- **Visible refinement:** the composite of the running mean is shown every tick, so the image changes each time a sample
  lands; the crossfade (F-R4) applies over the first samples.
- **Immediate pause:** unchanged from LD-3a — a signature change or `held` returns to Interactive in the same tick
  [V, G-4]. The worst-case input latency is one in-flight sample (≤ the 50 ms ceiling); most refine ticks render no
  sample at all, so the typical latency is lower than in LD-3a.
- **Splitting one sample across several ticks** (scissored tiles into an offscreen target): only if a measured sample
  exceeds the 50 ms ceiling. It would repeat the CPU submission (≈ 10 ms) per tile and needs an offscreen render target
  for the passes. **Not proposed**; kept as a fallback for a measured need.
- **Composite cost [U]:** one full-screen draw of a 1024×768 texture plus a depth write. [E] well under 1 ms on G92;
  E-2 measures it. The app still swaps at 60 Hz with HUD and ImGui; their GPU cost is **[U]** (never measured).

### 6.3 Configurable budget and quality ceiling

- **Duty budget D:** an internal `PROVISIONAL` constant first. A panel control („Last in Ruhe: niedrig / normal“) only
  if Manu's practical test asks for it [O].
- **Quality ceiling:** N and the idle tier (Hoch / Maximal) already are the ceiling; refinement stops at N.
- **Refinement off by default (F-R2)** keeps meaning "no accumulation". The stored-frame reuse of §9.1 is not a
  quality feature and is proposed **always on**, because it changes no pixel [O: Manu confirms].

### 6.4 Auto, improved with the existing measurements

R-1 … R-4 (AD-040 §14.6) are sound and remain open; this document supports them, in this order:
1. **R-4 first** (one timer row around the depth pass): if the bubble is confirmed, Auto skips map-rendering frames,
   and the scheduler's `sample_ms` for the jittered key uses the wall-relevant cost rather than the inflated timer.
2. **R-1** (18 / 9 ms): with a CPU side of 10–12 ms, a 12 ms GPU target steps framed SubD 1 down without a frame-rate
   gain.
3. **R-3** (drop `every_2nd`): measured to add jitter without lowering the peak.
4. **R-2** (leave-one-out rows): needed for a real Mittel **and** to attribute the superadditive cost (which also
   decides whether S-C is worth a prototype).

One addition [P]: once stored frames exist, Auto is fed only by frames that were actually rendered in Interactive (as
today, by tag); composite ticks carry no timer tag.

### 6.5 Shadow-map update vs per-pixel evaluation

- **Already separated [V]:** the map renders only on a key change (`KeyShadow.key`); a camera orbit, material,
  exposure or light intensity change does not re-render it. The drag policy (`defer`) covers caster changes.
- **The per-pixel evaluation** (18 compare fetches, S9's 48) runs on every rendered frame. With §6.2 it runs only
  when the signature changes, so a still view pays it once.
- **Moving per-pixel work into the map update** (S-F prefiltering) only helps frames that are rendered anyway, i.e.
  interactive frames. It is a separate decision (§8.4).

---

## 7. CPU assistance

### 7.1 The CPU's situation [M-RPC / V]

- The LookDev frame's CPU side is ≈ 10–12 ms per frame (Python submission of the passes); the room is CPU-bound in
  interaction (AD-040 §14.6 finding 5).
- Interaction work (SubD evaluation, morph, pose, picking, hover, brush) is CPU work in Mirai and shares the same
  process and, through the GIL, mostly one core.
- Current NumPy does not run on the reference CPU (no AVX; REFERENCE_HARDWARE, 2026-10-20); `.venv312` pins an older
  one. A compiled extension or a new library is a dependency decision.
- **Measured transfer cost:** the cube's GPU→CPU→GPU copy of ≈ 2 MB [E: 128² × 6 faces × 7 levels, read back as RGBA float] takes
  17–24 ms wall [M-RPC, P3-0 run 5]. A screen-sized RGBA8 readback is ≈ 3 MiB, a float one 12 MiB.

### 7.2 Candidates

| Candidate | Benefit | CPU cost | Memory | Complexity | Interference risk | Verdict |
|---|---|---|---|---|---|---|
| Shadow-map rendering or filtering on the CPU | none: the GPU renders the map in 0.5–1.2 ms | readback ≈ 4 MiB depth or a CPU rasteriser of the casters [U, certainly ≫ 1 ms in Python] | +4–16 MiB host | high | high (GIL, every pose change) | **reject** |
| Prefiltered map (moments / min pyramid) computed on the CPU | only as a **workaround** if 2D float FBOs fail like the cube (the cube's readback pattern) | readback + filter + upload: [E ≥ 20–40 ms per map change, from the cube] | +8–16 MiB | medium | event cost on every pose step: **too slow for a drag** | **fallback only**, if S-F is ever chosen and E-3 shows the defect |
| Geometry preprocessing (normals, SubD, skinning) | it already runs on the CPU | — | — | — | already the interactive bottleneck | **no new role** |
| Accumulation / compositing on the CPU | none | a readback per sample (≥ 3 MiB, a pipeline stall) + NumPy blend of ≈ 2.4 M floats [U] + an upload | 2–3 × screen size host | low | high: each sample stalls GPU and CPU | **reject** |
| Denoising on the CPU | nothing to denoise (§5.3) | bilateral / learned filter at 1024×768: [U, E: 100 ms to seconds on a Q9550] | moderate | high (OIDN) | high | **reject** |
| Scheduling, signature, Halton sequence, budgets, convergence bookkeeping | the whole architecture of §9 | O(objects) per tick [V, LD-3a] | none | low | none | **keep** — this is the CPU's real job |
| Low-frequency precomputation in idle time (e.g. per-vertex occlusion of fill / environment, §8.3) | possibly large visible gain [H] | ray casts per vertex: [U, E: seconds in NumPy on 20k+ vertices] | per-vertex floats | high | medium: must run off the main thread and cancel on any change | **research later**; a GPU variant (many depth maps, per-vertex accumulation) is the more likely route |

### 7.3 The three architectures

| | A. GPU-only progressive | B. GPU + selective CPU help | C. Separate CPU renderer |
|---|---|---|---|
| Fits the reference PC | **yes**: GL 3.3 core, no new dependency | only where the CPU does what it already does | **no**: a Q9550 ray-traces a 1024×768 head in minutes [E], and competes with interaction for cores |
| Matches the GPU look | by construction (same shaders) | yes | no: a second shading implementation that must match `lookdev_shaders.py` pixel for pixel; the NumPy twins are per-sample test oracles, not a renderer |
| Load in idle | composite only | as A | CPU at 100 % for seconds to minutes |
| Complexity | small: 2 new programs, one module, a scheduler | A + threading, cancellation, transfer | a renderer project (BVH, sampling, threads) — against "no heavyweight framework" |
| Risk to responsiveness | low (rate-limited, pause in one tick) | medium (GIL, transfers) | high |

**Recommendation:** **A**, with the CPU in its present role (signature, scheduling, budgets). CPU assistance is **not**
part of the initial design. Revisit only for two named cases: the readback workaround if E-3 shows the float-FBO defect
at screen size *and* a float format is required (RGBA16 unorm should make it unnecessary), and the occlusion research
of §8.3.

---

## 8. Shadow quality

### 8.1 Which factor limits the image

| Factor | Finding | Evidence |
|---|---|---|
| **Effective resolution of a soft key (S1 without S9)** | softness is emulated by rendering fewer texels: `1024 / (1 + 5 · size)` → Dramatic 0.03: 890, Portrait 0.10: 683, Neutral Inspection 0.25: 455, Soft Studio 0.35: 372, Manu's 0.45: 315 texels across the whole caster sphere. A ≈ 3-texel penumbra independent of blocker distance, stair-steps at grazing keys, a wrap lift that grows with the texel (nostril glow, PCSS §6.3) | [V] `lookdev_optics.py:502–505`; PCSS §1, §3 (`K16c-eff` row), §9 |
| Map storage size | 2048² costs the same lookup and +16 MiB; it doubles the effective resolution of a soft key, but S1's penumbra stays distance-independent | [M-RPC] P3-0 run 2; Maximal +0.2 ms |
| PCF / PCSS sampling | 3 × 3 compare = fixed penumbra, no contact hardening. S9 gives both (MAE 1.83 vs 2.87 / 255 against REF) but is ALU-bound: +1.4 to +6.1 ms; fewer taps do not help | [M-C] PCSS §5, §12; [M-RPC] §8.2, §8.4 |
| Light representation | **only the key casts**; fill, rim and the environment (cube / SH) reach into nostrils, mouth corners, ear folds and under the chin unoccluded; no AO term exists | [V] AD-039 §4; grep. Its visible share: **[H]** large on the soft presets, where fill and environment carry much of the light; **[U]** in numbers |
| Bias and self-shadowing | receiver-plane bias, sideways normal offset, polygon offset, slope clamp, the lifted wrap lookup: the §16.6 / §16.7 artefacts (blotches, bright rims) are fixed; remaining: thin lines on the coarse cage at grazing keys | [V] `lookdev_shaders.py:559–614`; AD-039 §16.6–§16.7 |
| Interaction with the rest of the skin shader | the combined variant is superadditive (+5.9 / +20.4 ms for six effects that cost +1.6 / +2.1 ms alone); the key's specular is evaluated twice (once in `ld_specular[_dual]` for all lights, again in the `SHADOW` block to subtract it) | [M-RPC] AD-040 §14.6 finding 3; [V] `lookdev_shaders.py:436`, `:476–491`. Which effect tips the variant: **[U]** (R-2) |

### 8.2 Greatest visible gain per millisecond on the reference GPU [E unless marked]

1. **Jittered key in Refine** (S-A step 2): converges to REF itself — contact hardening, distance-dependent penumbra,
   no steps (full-resolution hard maps), the eyes included — at S1's per-pixel cost plus one depth pass per sample, and
   **zero** cost once converged. Interactive frames are unaffected. Image quality: [U] until E-5.
2. **Camera-jitter AA** (S-A step 1): LookDev has no anti-aliasing at all today [V]; shadow edges, silhouettes and lid
   lines alias. Zero cost once converged.
3. **Fill / environment occlusion** (§8.3): possibly the largest perceived gain on soft presets [H], but it needs a
   shader change and has no measured basis yet. Research, after 1–2.
4. **S1 at full resolution when refinement is on:** with the jittered key in Refine, the interactive S1 could keep its
   softness emulation (it is a moving image) — no change proposed.
5. **Not effective:** a bigger map alone; more PCF taps (measured flat); a cheaper S9 form (measured: no reliable win).

### 8.3 Fill and environment occlusion — a note, not a proposal

RENDERING_VISION (`:169–182`) already names contact shadows, SH / directional occlusion and their cost, and defers a
per-point occlusion cache. Two routes would fit Mirai's hardware if a measured need appears:
- **Accumulated occlusion in Refine:** per sample, a hard depth map from one direction of the fill / environment
  hemisphere, applied to the fill / environment term (a new define). It reuses S-A's machinery; cost per sample like
  the jittered key. Needs a skin-shader change → a prototype in the experiment process first, as the PCSS prototype did.
- **Per-vertex occlusion precomputed when the pose is still** (GPU: K depth maps, per-vertex accumulation; CPU only as
  a fallback, §7.2). Low-frequency, so per-vertex resolution may suffice [H]; invalidated by any pose / morph change.

Neither belongs in the first stages. A cheap image experiment (an experiment-only shader patch, compared against a
REF-style accumulation) should come first [P].

#### 8.3.1 Addendum (2026-12-02): the image experiment (Q-PR-6) [M-C]

Experiment [`experiments/lookdev_occlusion/`](../../experiments/lookdev_occlusion/README.md) (German README with the
boards and tables; nothing in `src/`). Trigger: Manu (2026-12-02), "large forms read over-lit: nostrils, eye sockets,
mouth corners, inner ear". Scene `Gollum_Head_08` as saved (SubD 1, every P3 effect on, eyes shown), studios „Manu“
(the saved Dramatic variant: key 2.2 at 54° / 20°, **fill and rim off**), Dramatic and Soft Studio; key size 0.16 / 0.45;
Creature Skin* wrap 0.43 / 0. Per-term linear images from production's shaders (frame-dict masks, term sum exact to
2·10⁻⁶); OCC_REF = today − Σ (1 − V) · term for fill, rim and environment only, V from 768 hard 2048² depth maps (512
sphere directions radiance-weighted, 64 per fill / rim disc). With empty maps OCC_REF equals today exactly (test).

- **The §8.1 hypothesis holds for the presets, not for Manu's own setting.** In Manu's studio the key carries 98–99 %
  of the light in nostril, eye socket and mouth corner; the reference darkens them by ≤ 3.8/255. Only the inner ear
  (unreached by the key, 100 % environment) drops by 5.6/255. In Dramatic the rim (17–22 %, inner ear 61 %) and fill
  (11–12 %) make the reference darken by 5–15/255; in Soft Studio the environment (38–42 %) and fill (≈ 20 %) make it
  darken by 4–13/255. The eye socket stays ≤ 2.3/255 everywhere.
- **In Manu's setting the lever is the key's lifted lookup** (AD-039 §16.7; with S9 its band lift). It carries 4.4 %
  (nostril) and 4.9 % (mouth corner) of the light, 11 % and 20 % in his view. It vanishes with wrap 0 (it only carries
  wrap light). Taking it out darkens his mouth corner by 18.5/255, though that bound brings back the §16.7 blotches. At
  key 0.45 the lift share in the nostril grows to 6.1 %: the AD-039 §23.2 nostril finding, reported here, not fixed.
  Wrap 0.43 brightens the whole head by ×1.13–1.19, evenly, not specifically in the cavities.
- **Candidates:** per-vertex visibility on the displayed SubD surface (per term, interpolated) matches OCC_REF in every
  region and setting (≤ 0.5/255, 94–114 % of its darkening). One scalar openness per vertex over- or under-darkens
  (−9.4/255 in Soft Studio's ear). Large-radius SSAO reaches only 13–62 % where the reference darkens by ≥ 3/255: no
  occluder behind the visible surface, and the rim comes from behind. It shows no halos to speak of (≤ 0.3 % of pixels
  more than 8/255 too dark).
- **Consequence [P]:** fill / environment occlusion is not the first answer to Manu's "over-lit" in his own setting;
  his boards decide between the key's lift (column 2) and occlusion (column 3). If occlusion is pursued (for lit presets),
  route (a) of the list above (per-vertex, per light, after a pose change) is the one that matches. Screen-space AO is
  out. Not costed; the reference PC measures only the chosen route. No AD change.

### 8.4 What can move into a preparation stage

- **Already there:** the map pass and the cube prefilter (event cost) [V].
- **Possible:** S9's blocker search and wide PCF → a min-depth pyramid and a moment map built after each map render
  (S-F / Q-PCSS-5 b). It cuts per-pixel ALU in *interactive* frames. Risks: light bleeding, the float-FBO defect (a
  2D render target is unmeasured at 1024² on this card), new pins.
- **Recommendation:** decide on S-F only after S-A is in. If the artist judges soft shadows in the still image (which
  is what LookDev is for), S-A's jittered key makes interactive S9 / S-F optional.

---

## 9. Recommended architecture for Mirai

### 9.1 Stored frame (composite-only when nothing changed) [P]

- After `_render_lookdev`, copy colour (RGBA8) and depth (DEPTH24) of the LookDev step into two textures
  (`glCopyTexSubImage2D` from the back buffer; no FBO stays bound, I-4).
- Key: `(signature, RenderConfig)`. On a tick whose key equals the stored one, `_render_lookdev` is replaced by one
  full-screen draw that writes the colour and `gl_FragDepth`. The overlays then draw on correct depth.
- The signature gains the backdrop (§1.3) **before** this goes live; G-6 grows its row.
- Effect: Settling, Converged (LD-3a) and any held-but-unchanged tick cost a composite instead of a full frame, on
  GPU **and** CPU. Pixel output unchanged (gate: composite == rendered frame, bit-identical).
- Owned by the LookDev pass; never created for the Worklight (Q4 / E16).

### 9.2 Accumulation (S-A) [P]

- An accumulation texture, **`GL_RGBA16` unorm or `RGBA16F`** (whichever E-3 shows stable; unorm preferred).
- Sample 0 is **unjittered**: it is the stored frame of §9.1 and supplies the overlay depth.
- Each sample k ≥ 1: Halton(2, 3) offset on the projection (CPU, `camera_uniforms`); render; copy; one full-screen pass
  `acc = mix(acc, srgb_decode(frame), 1 / (k + 1))` (blend with a constant alpha or a ping-pong, decided by E-3);
  composite `srgb_encode(mix(last_interactive, acc, w))` + stored depth.
- N: 16 camera-only (idle Hoch), 32 with the jittered key (idle Maximal) [P, `PROVISIONAL`].
- Converged: composite only, as §9.1.

### 9.3 Jittered key (Refine only) [P]

- A third `KeyShadow` instance at 1024² (+4 MiB), `key_size = 0` (full resolution, hard), its direction per sample
  from a Vogel / Halton set over the cone sin σ = size · sin 40° (the REF mapping).
- S9 off in these samples; S1's 3 × 3 smooths the per-sample edges, camera jitter smooths the layering.
- The interactive map instance stays cached (L-8). The eyes read the jittered map through the existing `eye_shadow`.

### 9.4 Scheduler [P]

`RefineScheduler` (pure, beside `ActivityTracker` in `lookdev_quality.py`): per tick `(state, now, sample_ms)` →
`render_sample: bool`, with the duty rule of §6.2, the 50 ms ceiling and the existing `IdleCeiling` drops (jittered
key first). Fed by the existing `GpuTimer` tags.

### 9.5 Memory [E]

| Item | 1024×768 | 1920×1080 |
|---|---:|---:|
| stored colour (RGBA8) = `last_interactive` | 3.0 MiB | 7.9 MiB |
| stored depth (DEPTH24, stored as 32 bit [E]) | 3.0 MiB | 7.9 MiB |
| frame copy for accumulation (RGBA8) | 3.0 MiB | 7.9 MiB |
| accumulation (RGBA16 or RGBA16F) | 6.0 MiB | 15.8 MiB |
| jittered-key map 1024² | 4.0 MiB | 4.0 MiB |
| **total** | **≈ 19 MiB** | **≈ 43 MiB** |

Free in the room: 155–173 MiB [M-RPC]. Maximal's 2048² map (+16 MiB) is no longer needed for shadow quality once the
jittered key exists; keeping it is Manu's choice [O].

### 9.6 Guardrails carried over

Q1–Q9 of AD-040 §0.2 unchanged: render-only, refinement off = today's pixels, no pin moves (new programs are new
sources with their own pin), the Worklight creates nothing, no keys, no automatic downgrade of a still image, no FBO
across `on_draw` steps.

---

## 10. Staged roadmap with validation criteria

| Stage | Content | Validation (measurable) |
|---|---|---|
| **0. Probe** (`experiments/`, no `src/`) | E-1 … E-5 below | the go / no-go thresholds listed with them |
| **1. Stored frame** | §9.1 + backdrop in the signature; R-4 / R-1 / R-3 if Manu decides them | composite == rendered frame bit-identical (llvmpipe, every effect set, with wire and hover); Converged: zero skin / eye / depth draws per tick (counters); G-6 incl. backdrop; E16 rows unchanged; reference PC: GPU per converged tick ≤ 1 ms and wall per tick down by ≈ the LookDev CPU share (≈ 10 ms); Manu: fan / temperature in a 2-minute still LookDev view (optional GPU-Z / HWMonitor log) |
| **2. Camera-jitter accumulation** | §9.2 with N = 16, scheduler §9.4, crossfade (F-R4), capture of the current composite (F-R5) | mean of N jittered renders == accumulation (tolerance, llvmpipe); linear-light check: a 50 % hard edge composites to sRGB ≈ 0.735, not 0.5; reset within one tick on every G-6 row; picking never jittered; refine-time GPU duty ≤ D (timer) on the reference PC; latency of an orbit step during Refine ≤ one sample; converge time at framed / close reported |
| **3. Jittered key** | §9.3 as Maximal's shadow (N = 32) | container: MAE against REF ≤ S9's 1.83 / 255 over the PCSS sets, regional leak metric `new+` not worse than S9 (`experiments/lookdev_pcss/compare.py`); per-sample wall ≤ 50 ms at SubD 1 close on the reference PC; eye shadow visibly soft; interactive map not re-rendered on return to Interactive (counter) |
| **4. Decide later, on data** | S-C (shadow-only accumulation, if R-2 attributes the cost to the shadow lookups); S-F (prefiltered interactive soft shadow, if Manu wants soft shadows while orbiting); §8.3 occlusion (after an image experiment) | each gets its own assessment and probe |

### 10.1 The probe (Stage 0) in detail

| Row | Measures | Go if |
|---|---|---|
| **E-1** | today: GPU ms and wall per tick in Converged (Hoch, Maximal), framed and close, over 10 s in the real window loop (not only `timed_frame`) — the app's real LookDev frame rate | — (baseline) |
| **E-2** | the same views with a probe-only composite-only mode: copy cost, composite cost (colour + depth write) | composite tick ≤ 1 ms GPU; copy ≤ 1 ms [P thresholds] |
| **E-3** | `RGBA16F` and `GL_RGBA16` 2D targets at 1024×768 and 1920×1080 (offscreen FBO: the window resize failed in §14.6), render → sample on 600 consecutive frames; `glGetError`, VRAM before / after | at least one format with zero errors in both sizes |
| **E-4** | per-sample cost: Hoch−S9 with camera jitter; with the jittered key — the depth pass under its own query (R-4) | per-sample wall ≤ 50 ms at SubD 1 close |
| **E-5** (container) | images: jittered key N = 8 / 16 / 32 (+ camera jitter) vs REF vs S9 vs S1, linear vs encoded averaging | MAE ≤ 1.83 / 255 at N = 32, no new leaks |

E-1 … E-4 fit in one reference-PC run of ≈ 5 minutes [E]; E-5 needs no reference PC.

---

## 11. Trade-offs and risks

| Risk | Where | Mitigation |
|---|---|---|
| An input missing from the signature freezes an old image | §9.1 onwards | backdrop added; G-6 table grows with every new input; a debug toggle that compares the stored frame with a fresh render (AD-040 assessment §5.8 rule 3) |
| Float / unorm render target defect on G92 at screen size | §9.2 | E-3 before any `src/` work; unorm 16 as the first choice |
| Jittered key self-shadows at the terminator or differs from REF because only the map moves | §9.3 | E-5 in the container decides; S9 stays as the fallback idle shadow |
| Depth copy from the default framebuffer unsupported or slow on this driver | §9.1 | E-2 measures it; fallback: render the stored frame into an offscreen FBO with a depth texture and blit colour (the passes render into whatever is bound; KeyShadow already restores bindings) |
| Vsync quantisation: a 40 ms sample tick drops the window to 20 fps for that tick | §6.2 | rate limiting makes such ticks rare; the ceiling drops the jittered key first |
| More GPU memory with 155 MiB free | §9.5 | ≈ 19 / 43 MiB; drop Maximal's 2048² map once the jittered key lands [O] |
| Two refinement looks (S9 interactive vs jittered key idle) differ visibly at the switch | §9.3 | crossfade (F-R4); E-5 shows the size of the jump |
| Settling no longer redraws: anything that animates *without* changing the signature stops | §9.1 | none exists in LookDev today [V: no clock in the frame]; a future animated input must enter the signature (AD-040 §3.3 rule) |

---

## 12. Final recommendation

- **Implement first:** the **stored frame** (§9.1: composite colour + depth when the signature and configuration are
  unchanged), together with the backdrop in the signature. It removes the continuous idle load that LD-3a still has,
  changes no pixel, needs no float target and no shader change, and is the foundation every later stage reuses. In the
  same slice, if Manu decides them: R-4, R-1, R-3.
- **Then:** camera-jitter accumulation in linear light with the duty-cycle scheduler (Stage 2), then the jittered key
  as the idle shadow (Stage 3).
- **Explicitly do not implement:**
  - temporal reprojection and denoising (confirmed, §5.3);
  - a CPU renderer (C), CPU accumulation or CPU shadow maps (§7);
  - supersampling a single still frame (S-G), tiles across ticks (§6.2) without a measured need;
  - `ACCUM_JITTER` rotated taps in the first accumulation stage (L-4);
  - accumulation in encoded (sRGB) values (L-1);
  - a change of pyglet's loop or render-on-demand for the whole window;
  - bigger maps or more taps as a shadow-quality fix (measured flat).
- **CPU assistance:** **deferred**. The CPU keeps its current job (signature, scheduler, budgets). Revisit only for the
  readback workaround (if E-3 fails) or the occlusion research (§8.3).
- **Smallest meaningful experiment:** Stage 0 — E-1 … E-4 in one probe on the reference PC (≈ 5 minutes) plus E-5 in the
  container. If E-2 holds, Stage 1 is justified on its own; if E-3 and E-5 hold, Stages 2–3 are.

### 12.1 Open questions for Manu [O]

| # | Question | Proposal |
|---|---|---|
| Q-PR-1 | Stored-frame reuse always on (it changes no pixel), independent of „In Ruhe verfeinern“? | yes |
| Q-PR-2 | The idle shadow: jittered key (Stage 3) instead of S9 in Refine, if E-5 confirms it? | yes; S9 remains the interactive soft shadow when switched on. **E-5 (§13): the whole key moving, not only the map** |
| Q-PR-3 | The duty budget D: an internal constant (0.25) or a panel control? | constant first; a control only after the practical test |
| Q-PR-4 | Keep Maximal's 2048² map once the jittered key exists? | drop it (memory, first-frame hitch); keep the 256-sample cube |
| Q-PR-5 | R-1 … R-4 (AD-040 §14.6) | decide them with Stage 1; **R-4 answered by E-4 (§14.4): no bubble - drop R-4** |
| Q-PR-6 | Fill / environment occlusion (§8.3): worth an image experiment after Stage 3? | yes, as research. **Run 2026-12-02 (§8.3.1):** in Manu's own setting the key (its lifted lookup) dominates the cavities, occlusion matters for the lit presets; per-vertex matches, SSAO does not. Manu's boards answered 2026-12-15: columns 3 and 4 (experiment README) |

---

## 13. Stage 0: the probe, and what E-5 changes (2026-12-01)

**Written:** [`experiments/lookdev_progressive/`](../../experiments/lookdev_progressive/README.md), nothing in `src/`.
`probe.py` = E-1 … E-4 for the reference PC (≈ 5 min; **open**), `images.py` = E-5 (container, **done**), 39 tests
(headless + xvfb). Two forms of the jittered key were measured, because the first quick sets showed the risk §5.2 named:
- **JK** - only the map moves (§9.3 as written): the shading keeps the central key and „Weiches Licht“'s band;
- **JKF** - the whole key moves: per sample its direction on the cap, size 0, intensity × 2 / (1 + cos σ) - the
  reference's own construction with fewer samples. In production these are the key's frame uniforms per sample, set on
  the CPU; no shader source changes, the eyes follow, and the environment cube does not depend on the key (verified:
  0 prefilters on a key move).

**E-5 [M-C]** (24 sets as the PCSS study - Gollum „manu“ / „face“ / „framed“ and the shapes, Neutral and Creature
Skin*, sizes 0.25 / 0.45 / 1, diffuse only, against REF = 32 directions; S9 reproduces the study's 1.83):

| mean error /255 | P (S1) | S9 | JK32 | JKF8 | JKF16 linear | JKF16-post | **JKF16-inv** | JKF16-enc |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| all 24 sets | 2.87 | 1.83 | 3.03 | 1.47 | 0.75 | 1.69 | **0.75** | 5.54 |
| key size 1 | 3.71 | 2.91 | 7.02 | 2.43 | 1.30 | 3.62 | **1.30** | 11.66 |
| > 8/255 darker than REF | 2.9 % | 2.6 % | 14.2 % | 2.3 % | 0.7 % | 4.4 % | 0.7 % | 24.8 % |

(`-post`: 8-bit frames sRGB-decoded and averaged, §9.2 as written; `-inv`: also the tone curve undone per frame;
`-enc`: encoded values averaged, L-1. Full tables and every image: the experiment's README and `out/`.)

![Manu's view, Creature Skin*, key size 0.45 (top) and 1 (bottom): P, S9, JK32, JKF16-inv, REF](lookdev_progressive_assets_2026-12-01/manu_creature_skin_jittered_key.png)

**What changes in §9 [P, revised]:**
1. **§9.3 → the whole key moves, not only its map.** JK converges to a too-dark image (it gets worse with more
   samples: 2.81 → 3.03): the central key's area band past the terminator is shadowed again by every oblique hard map
   (a double-counted horizon) [H, consistent with the numbers]. JKF16 is better than S9 in 24 of 24 sets, by a factor of
   ≈ 2.4 on average and at key size 1. Its dedicated map instance (L-8) stays as proposed.
2. **§9.2 → the accumulator undoes the tone curve.** Each 8-bit frame: sRGB decode → inverse Reinhard
   (`t / (1 − L(t))`) → mean; the composite applies the tone curve and the encode. From 8-bit frames this gives exactly
   the linear result (0.75 = 0.75); decode-only loses it (1.69, and 3.62 > S9 at size 1). The values exceed 1, so this
   needs **`GL_RGBA16F`** - E-3 now tests that form on the reference card; `GL_RGBA16` with decode-only is the fallback.
   L-1 is confirmed: encoded averaging is 7 × worse.
3. **N follows the key's size.** The mean error favours JKF16 everywhere, but at key size 1 the image shows faint steps
   in broad penumbrae (16 hard shadows on top of each other) that REF's 32 do not have. Proposal: 16 samples up to size
   ≈ 0.45, 32 above; the reference-PC cost per sample (E-4 `sample whole`) decides whether 32 is affordable.
4. **The highlight** (`images.py --spec`, 2026-12-01 [M-C]): with the specular on in every image and in REF, JKF16-inv
   0.79 vs S9 2.30 /255, better in 24 / 24 sets (decode-only 1.75, encoded 5.59; the map-only key still too dark,
   3.53). REF moves the whole key too, so it is the area light's physical highlight: today's widened lobe is the farther
   one. On Creature Skin* the key's highlight is weak and the images show no visible difference there; a clearly glossy
   material is not covered and stays for the Stage-3 practical test (AD-040 Q-LD3B-4).

![Creature Skin*, highlight on: „face“ 0.45 / 1, „manu“ 0.45 / 1 (rows); P, S9, JKF16-inv, REF (columns)](lookdev_progressive_assets_2026-12-01/highlight_creature_skin_spec.png)

**Found on the way:**
- **LD-3a's Auto silently changes image studies.** The machine setting defaults to Auto; in llvmpipe every 1024×768
  frame is slower than 12 ms, so the room drops to Mittel (S9 off) after ≈ 30 frames without an error. The first E-5 run
  was affected (S9 = P from the second set); `images.py` now pins Hoch and checks S9 per set. `lookdev_pcss/compare.py`
  and `lookdev_diffuse_area/run_compare.py` have the same exposure if they are run again after `2151c2e`.
- **The overlay depth (L-2) holds:** the composite writes the stored depth back within 2 units of 2^-24 (llvmpipe), and
  the wire overlay over the composited frame is pixel-identical to the normal frame (0/255 on 31 841 wire pixels).

**Open:** the reference-PC run of `probe.py` (E-1 idle load and the stored frame, E-2 copy / composite cost, E-3
RGBA16F stability incl. `inv`, E-4 per-sample cost incl. `sample whole` and R-4). Q-PR-2 becomes: **the whole jittered
key** as the idle shadow (instead of the map-only key), with the `inv` accumulator, if E-3 / E-4 hold.

## 14. Stage 0 on the reference PC (Manu, 2026-12-01) [M-RPC]

All rows and the raw output: [`RESULTS_REFERENCE_PC_2026-12-01.md`](../../experiments/lookdev_progressive/RESULTS_REFERENCE_PC_2026-12-01.md).
Three runs; the measured `src/` differs from this branch only in Brush Mode files. Two probe corrections came out of
the first run and are in the second and third: E-1 ticks at most 60 times per second like the app (vsync alone let the
loop run at up to 480 ticks/s), and an E-3 row stops after 60 s.

### 14.1 E-1: the idle load, and what the stored frame does

SubD 1, 60 ticks/s, no HUD / ImGui (GPU busy = GPU ms per frame × ticks / wall; process CPU = `process_time` / wall,
100 % = one core):

| still image | Worklight framed | Worklight close | LookDev framed | LookDev close | **stored frame framed** | **stored frame close** |
|---|---:|---:|---:|---:|---:|---:|
| ticks/s | 55.3 | 57.2 | 58.8 | 46.8 | **58.8** | **58.8** |
| GPU ms per frame | 5.28 | 9.82 | 6.43 | 18.30 | **0.22** | **0.25** |
| GPU busy | 29.2 % | 56.7 % | 37.8 % | 85.6 % | **1.3 %** | **1.4 %** |
| process CPU | 56 % | 44 % | 56 % | 47 % | **14 %** | **13 %** |

(Maximal in Ruhe: the same as Hoch within 1 %. Orbiting: 48 % / 87 % GPU at 58.5 / 42.0 ticks/s.)

- **The cause of the fan is confirmed.** A still LookDev image keeps the GPU 38 % (framed) to 86 % (close-up) busy and
  about half a CPU core working, indefinitely. §2.2's derived 25–37 % / 55–82 % were in the right range.
- **The stored frame removes it:** 1.3–1.4 % GPU and 13–14 % CPU in a still view - 29 × (framed) and 61 × (close)
  less GPU work, and below even the Worklight's still image. The close-up still view also becomes fluid (46.8 → 58.8
  ticks/s), because the overlays and panels no longer wait behind an 18 ms frame.
- **The Worklight has the same pattern** (29 % / 57 % GPU when nothing changes). It is outside this assessment (the brief
  excludes the modelling viewport); the stored frame would apply there too - a separate decision [O].

### 14.2 E-2: the stored frame's mechanics

- Copy colour 0.13–0.18 ms, copy depth 0.14–0.15 ms (`glCopyTexSubImage2D`; the blit 0.23–0.27 ms), composite colour +
  depth 0.20–0.22 ms GPU, each about 0.5–0.7 ms wall. A still tick saves 6.6–22.6 ms GPU (97–99 %).
- Exact on the 9800 GTX: colour 0/255, **depth 0 units of 2^-24** (llvmpipe: 2), the wire overlay over the composited
  frame pixel-identical (0/255 on 29 955–45 237 wire pixels). L-2 is solved by the depth write-back.
- **Stage 1 (§9.1): every threshold met.** `copytex` is the depth path.

### 14.3 E-3: the accumulator format

- **`GL_RGBA16F` is stable** for screen-sized 2D targets: 0 GL errors in 600 render → sample frames at 1024×768 and
  1920×1080, blend and ping-pong, decode-only and inverse-tone, display ≤ 1/255 from NumPy. The float-FBO defect of the
  cube (AD-039 §11.1) does not reach this case. Add 0.47–0.49 / 0.89–0.90 ms, composite 0.40 / 0.65 ms GPU (1024 /
  1080).
- **`GL_RGBA16` with blending is unusable on this card:** 1.8 s (1024) and 5.1 s (1080) per add, and 8–13/255 off - a
  software or reduced-precision path [H]. RGBA16 with ping-pong is fine (0.47 / 0.89 ms), but decode-only only.
- **Choice [P]: `GL_RGBA16F`, constant-alpha blending into one target, inverse-tone averaging** (E-5's 0.75 form): one
  target (6 / 16 MiB), and the blend was the more precise path in this run (relative error 1.4e-3 against ping-pong's
  4.1e-3). Accumulator overhead per sample ≈ copy 0.17 + add 0.48 + composite 0.40 ≈ **1.1 ms GPU at 1024×768**
  [derived from E-2 / E-3].

### 14.4 E-4: one refinement sample, R-4, L-8

| render GPU ms (p50) | cage framed | cage close | SubD 1 framed | SubD 1 close |
|---|---:|---:|---:|---:|
| camera jitter only (Mittel = Hoch − S9) | 4.69 | 12.68 | 6.82 | 15.79 |
| + jittered map (map only) | 9.57 | 17.97 | 11.71 | 20.87 |
| **whole key moved** (§13) | **7.46** | **14.83** | **8.97** | **18.08** |
| wall per sample, p50 (with the run's slow `rgba16` overhead of ≈ 8.3 ms) | 17.7–18.9 | 24.8–27.2 | 18.9–21.0 | 28.4–30.3 |

- **Every sample is under the 50 ms ceiling** (p50 ≤ 30.3 ms). Single samples reached 58–73 ms (3 of 12 rows) [U: not
  repeated; the ceiling's 5-frame p50 (L-4) absorbs a single one].
- The run's accumulator was the slow `GL_RGBA16` blend; with RGBA16F the overhead is ≈ 1.1 ms instead of ≈ 8.3 ms
  (§14.3), so a whole-key sample costs about **9–20 ms GPU, ≈ 11–21 ms wall** [E: the measured render + the E-3
  overhead]. With the duty budget D = 0.25 (§6.2) that is one sample every ≈ 35–80 ms: **16 samples in ≈ 0.6–1.3 s, 32
  in ≈ 1.1–2.6 s** [E].
- **R-4 answered: there is no idle bubble** (+0.03 … +0.12 ms beyond the depth pass in every row). AD-040 §14.6 finding
  6's hypothesis does not hold, and R-4's proposal (Auto skips frames that rendered the map) loses its basis; the
  drag's +13–15 ms GPU of §14.6 is then more likely the morph step's own per-frame work than the depth pass [H].
- The full-resolution depth pass costs ≈ 5 ms in the map-only form but ≈ 2 ms when the whole key moves - same map size,
  casters and instance type; the difference is **not explained** [U]. It does not affect the choice: the whole key is
  the chosen form and the cheaper one.
- **L-8 holds:** the room's own map rendered 0 times during and after the jittered samples.

### 14.5 Verdict and next step

| Stage | Verdict | Open |
|---|---|---|
| 1 stored frame (§9.1) | **GO** - E-1, E-2 | Manu's go for the `src/` change (an AD-040 addendum: LD-3b revised) |
| 2 accumulation (§9.2 as revised in §13) | **GO** - RGBA16F, blend, inverse tone (E-3, E-5) | the crossfade and the scheduler's D in the practical test |
| 3 whole jittered key (§9.3 as revised in §13) | **GO** on cost (E-4) and image (E-5) | the highlight's look (`images.py --spec`) and Manu's eye; N = 16 / 32 by key size |

- **CPU assistance stays out** (§7): nothing in these numbers asks for it; the stored frame frees most of the CPU the
  room used while still.
- **Proposed next step [P]:** an addendum to AD-040 („LD-3b revised“: stored frame first, then the RGBA16F inverse-tone
  accumulator with the whole jittered key and the duty scheduler; what LD-3a's Converged becomes), then Stage 1 alone
  as its own slice with the gates of §10.

## Grenzen dieser Bewertung

- Keine neue Messung. Die Lastanteile in §2.2 sind aus Probe-Zeilen abgeleitet, die die App-Schleife (Swap, HUD,
  ImGui) nicht enthalten; die echte Bildrate des LookDev-Raums im Fenster ist unbekannt.
- `GL_TIME_ELAPSED` enthält auf diesem PC vermutlich Leerlauf (AD-040 Befund 6); alle GPU-Zeiten sind damit eher
  Obergrenzen.
- Welcher Lüfter lauter wird (GPU oder CPU), ist nicht gemessen.
- Die Bildqualität des wandernden Keys im Production-Shader (nur die Karte bewegt sich) ist nicht gerendert; E-5
  entscheidet.
