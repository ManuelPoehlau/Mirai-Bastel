# AD-040 — LookDev LD-3: quality manager with an activity state and idle refinement

**Status:** **ACCEPTED (2026-11-25, Manu):** „OK, ich gebe das Go und starte dann in einer neuen Session“. **LD-3a
built 2026-11-25** (§14: quality manager, block „Qualität“, machine setting; no shader change, every pin kept; Hoch
without refinement bit-identical to `1e5d751`); **reference-PC run done 2026-11-25 (§14.6):** E16 holds, S1–S9 each
≤ +0.7 ms, Maximal +0.2 ms; Mittel is not a real tier, Auto's 12 ms is too strict, `every_2nd` gains nothing -
proposals R-1 … R-4 (§14.6) and Manu's practical test (§14.5) are next; Q-LD3-1 … Q-LD3-3 open. LD-3b only after
§12.1 point 3. **§15 addendum ACCEPTED 2026-12-01 (Manu): „Q-LD3B-1 bis 3 wie vorgeschlagen, Nachtrag angenommen“ - LD-3b
revised** after the Stage-0 probe (§12.1 point 3 done): stored frame first, then an RGBA16F accumulator with the tone
curve undone, then the whole jittered key; replaces §6; R-4 dropped (no bubble). **Stage 1 (§15.2, the stored frame)
built 2026-12-01 (§15.10)**; reference-PC run done 2026-12-01 (still LookDev 1.4 / 1.5 % GPU busy, was 38 / 86 %;
§15.10.4), Manu: fan quiet when still. **Stage 2 (§15.3, the linear accumulator) built 2026-12-01 (§15.11)**;
reference-PC run done 2026-12-05 (§15.11.5: 8 samples in 0.4 / 0.75 s after the wait, framed / close; 10.4 /
24.4 ms GPU per sample; 60 Hz held, the longest tick 43 ms; converged 1.5–1.7 % GPU busy); the first refinement's
405 ms compile moved to the room's entry (§15.11.6); Manu's practical test (§15.9 point 3) open, then Stage 3. **Stage 3 gate (§15.12), 2026-12-14:** A1 visually
accepted (Manu, AD-039 §26.8 Q-A1-1); the eye-visible E-5 run (§15.12.4), Q-LD3B-6 = C and Q-LD3B-7 = size 0 decided.
**Stage 3 (§15.4, the whole jittered key) built 2026-12-14 (§15.13)** on Manu's „los“; reference-PC run done
2026-12-15 (§15.13.4: 16 samples in 1.6 / 2.2 s, 60 Hz held, converged 1.5 / 1.7 % GPU busy; a sample costs 19.2 / 29.1
ms, more than estimated); Manu's practical test (§15.13.4, folding in Stage 2's) open. **Skin highlight (§15.14),
2026-12-15:** after the skin-specular audit Manu approved B as the default and A64 / A128 as higher idle tiers; built
(§15.14: four highlight directions per sample, „Maximal 64“ / „Maximal 128“); reference-PC run and practical test
(§15.14.4) open. Q-LD3B-4 (the highlight, judged in that practical test) and Q-LD3B-5 (Worklight, outside LD-3) open.
**§15.16, 2026-12-17: the skin's highlight path of §15.14 / §15.15 superseded by [AD-049](AD-049-LOOKDEV-AREA-LIGHT-HIGHLIGHT-LTC.md)**
(the LTC disc integral in every frame and sample; B / `KEY_SPEC_SET` only behind a dev switch).
Proposed 2026-11-25 (Architecture Gate). The number AD-040 follows
AD-039. New class, file and panel names stay `PROVISIONAL` until built.
**Decisions taken into it** (Manu, 2026-11-25, verbatim): „F-R1 bis F-R4 wie vorgeschlagen, F-R5 Bild speichern
jederzeit möglich, schreib das AD“, on the questions of the
[assessment](../research/LOOKDEV_LD3_ADAPTIVE_PROGRESSIVE_ASSESSMENT_2026-11-25.md) §10.3:
- **F-R1:** LD-3 gets an activity state and two budgets, built as LD-3a, then LD-3b.
- **F-R2:** „In Ruhe verfeinern“ is off by default.
- **F-R3:** S9 runs only when idle, now. The jittered key is LD-3b's candidate.
- **F-R4:** a 0.3 s wait and a crossfade of about 0.2 s.
- **F-R5:** „Bild speichern“ works at any time and never waits (§7).
**Why now:** LD-3 follows P3 (Manu, 2026-11-21), and P3 is built through S9 (AD-039 §24). Manu, 2026-11-24, for S9:
„du kannst auch zu Gunsten besserer Qualität unter 30 Fps in Kauf nehmen“. Manu, 2026-11-25 (the assessment's brief):
30 fps stays the target for interactive work and need not limit an optional idle refinement.
**Basis:**
- [proposal §12.3 / §13 LD-3](../design/LOOKDEV_P2_ARCHITECTURE_UX_PROPOSAL_2026-11-19.md);
- [RENDERING_VISION §7](../design/RENDERING_VISION.md);
- [AD-038](AD-038-LOOKDEV-ROOM-M1.md) (the room, I-4, I-10, §18 capture);
- [AD-039](AD-039-LOOKDEV-P3.md) (§2 the shared frame, §2.5 budget, §11 measurements, §16–§24 the built slices);
- the assessment above (§2 code check, §3 other applications, §5 design);
- the reference-PC results in `experiments/drag_cost/` and `experiments/lookdev_pcss/`.
**State inspected:** `main` @ `553da3c` (`src/` as at `1e5d751`, S9). Every [V] statement below was checked there.
**Extends:** AD-038, AD-039. **Core / format / keys:** none. The quality settings are a machine setting outside the
scene (§8).

Evidence tags as in AD-038 §1: **[V]** verified in code, **[M-RPC]** measured on the reference PC, **[M-C]**
container, **[P]** decided by this AD if accepted, **[E]** estimate, **[O]** open for Manu.

---

## Kurzfassung (Deutsch)

- **Was LD-3 wird:** Ein Quality Manager mit drei Teilen.
  - **Aktivitätszustand:** Interaktiv → Beruhigen → Ruhe → Fertig.
  - **Zwei Budgets:**
    - Beim Arbeiten gilt das 30-fps-Ziel mit „Auto“.
    - In Ruhe gibt es kein Bildratenziel, nur eine Obergrenze pro Frame von 50 ms. Damit reagiert ein Klick sofort.
  - **Zwei Einstellungen:** „beim Arbeiten“ und „in Ruhe“. Beide sind nur Masken über deine Effekt-Schalter und die
    vorhandenen Regler. Regionen und Maps fasst der Manager nie an.
- **Woran Ruhe erkannt wird:** an einer **Frame-Signatur**, nicht an Mausereignissen.
  - Die Signatur ist ein Schlüssel aus allem, was das Bild bestimmt: Kamera, Mesh-Revisionen, Studio, Effekte,
    Materialien, Augen, Mal-Textur, Qualitätseinstellung.
  - Ändert sie sich, ist der Raum „interaktiv“. Bleibt sie 0.3 s gleich, beginnt die Ruhe.
  - So wirkt es für Maus, Slider, Morph, Pose, ZBrush-Import und später Animation gleich.
- **LD-3a (zuerst, ohne Shader-Änderung, alle Pins bleiben):**
  - der Zeitmesser (GPU-Zeit) und die Stufen Auto / Hoch / Mittel / Entwurf;
  - beim Ziehen eine Schattenkarte, die eingefroren oder seltener neu gerechnet wird (der Referenz-PC-Lauf entscheidet);
  - mit „In Ruhe verfeinern“: „Weicher Schatten“ nur in Ruhe, dazu die Schattenkarte 2048² und der Cube mit 256
    Samples („Maximal“);
  - alle Shader-Varianten werden beim Betreten vorkompiliert;
  - der Block „Qualität“ im Panel und eine Statuszeile;
  - die Einstellung wird pro Rechner gespeichert, nicht in der Szene.
- **LD-3b (danach, nur nach einer Sonde auf dem Referenz-PC und deinem Go):**
  - echte Verfeinerung durch Mitteln leicht verschobener Frames: Kantenglättung und rauschfreie weiche Schatten;
  - ein weicher Übergang von etwa 0.2 s;
  - ist das Bild fertig, wird nur noch das gespeicherte Bild gezeigt, ohne neue Rechnung.
  - Kandidat für den Schatten: der „wandernde Key“, also viele harte Keys über die Lichtscheibe gemittelt, genau wie die
    Referenz der PCSS-Bewertung.
- **„Bild speichern“ jederzeit (dein F-R5):**
  - Gespeichert wird sofort das, was der Raum gerade zeigt, ohne Warten.
  - Die Statuszeile sagt, in welchem Zustand: „verfeinert 64/64“, „Verfeinerung 24/64“ oder „interaktiv“.
- **Nicht betroffen:**
  - Worklight und Modelling Room (E16), alle Shader-Pins, R-1;
  - Core, Szenenformat, Picking, Morph, Rig, Modellieren;
  - `config/keymap.json` (keine Tasten).
- **Offen für dich (§12):**
  - Q-LD3-1: Schattenkarte beim Ziehen eingefroren oder jedes 2. Frame. Der Referenz-PC-Lauf liefert die Zahlen.
  - Q-LD3-2: die Auto-Schwelle von 12 ms GPU (`PROVISIONAL`, der Lauf kalibriert sie).
  - Q-LD3-3: ob „Maximal“ vor LD-3b schon wählbar sein soll (Vorschlag: ja, als verzögertes Einschalten).

---

## 0. Scope, guardrails, not in scope

### 0.1 In scope [P]

LD-3 of proposal §13, with the assessment's extension (F-R1):
- capability layer (P3's feature report, plus one timer check);
- GPU timing, Auto with hysteresis, and the tiers Auto / Hoch / Mittel / Entwurf;
- the activity state and the frame signature;
- the idle configuration with delayed activation (LD-3a);
- progressive accumulation (LD-3b);
- the panel block „Qualität“, the status line, and capture at any time;
- the machine setting.

### 0.2 Guardrails (binding for LD-3a and LD-3b) [P]

| # | Guardrail | How it is held |
|---|---|---|
| Q1 | **Render-only.** The manager never changes mesh or sculpt resolution, the SubD level, morph weights, pose or deformation accuracy, topology, picking, or artist-authored material values, regions or maps (proposal §12.3, RENDERING_VISION §7, appendix E20) | the configuration is a value of render fields only; a structural test (§10.1 G-5) |
| Q2 | **The effect switches stay the artist's "allowed" set** (AD-039 G2). A configuration can only turn an allowed effect off, or raise a resolution or sample count. It never turns on an effect that is switched off | `resolve(...) ⊆ effective(effects, features)` asserted per configuration |
| Q3 | **Refinement off = today.** With „In Ruhe verfeinern“ off and the tier at Hoch (every effect as switched, the P3 sizes), the frame is pixel-identical to `1e5d751`. With any setting, no shader source changes in LD-3a | the pixel gate and every pin (§10.1 G-1, G-2) |
| Q4 | **The Modelling Room loses nothing** (LD-D10, E16, AD-039 G4): with `shading == "worklight"` no timer, no signature, no configuration, no buffer exists | E16 rows unchanged; a test that the Worklight path creates none of them |
| Q5 | **Pins:** `PINNED_WORKLIGHT_SOURCES_SHA256`, `PINNED_LOOKDEV_SOURCES_SHA256`, `PINNED_SKIN_SOURCES_SHA256` and the eye LD_SHADOW pin are unchanged in LD-3a. LD-3b adds one define (`ACCUM_JITTER`) in the P3 discipline: off = the source before, character for character | AD-039 §2.3 rules, a new pin over the `ACCUM_JITTER` variants in LD-3b |
| Q6 | **R-1 stays**: nothing LD-3 holds is written by a room transition | the quality is machine state (§8), not room or document state |
| Q7 | **No keys** (D-L9) | panel controls only |
| Q8 | **No automatic downgrade of a still image.** Auto changes the tier only on interactive frames; the still image the artist judges never changes because of a timer | §4.3 |
| Q9 | **I-4:** no FBO stays bound across `on_draw` steps; every pass unbinds what it bound | the GL-state tests of AD-039, extended (§10.1 G-8) |

### 0.3 Not in scope

- **Temporal reprojection and denoising** (assessment §3.5). They are excluded, not postponed.
- **Resolution scaling during interaction.** The room is CPU-bound (assessment §2.4).
- **A move of the app loop to render-on-demand.** The 60 Hz redraw stays (§6.4).
- **Quality in the Worklight**, the Paint Room or the Eye Lab.
- P4 (an HDR target, MSAA, skin diffusion tiers) and P5. LD-3b's accumulation takes "a frame texture" as input, so P4
  can feed it a float target later (§6.1).

---

## 1. Code check: what LD-3 builds on [V]

| # | Fact | Where |
|---|---|---|
| V1 | The effect switches are a frozen value; `effective(effects, features)` resolves dependencies and missing features; `Viewport.lookdev_effects(wanted)` is what the frame and the compile use | `lookdev_optics.py:77`, `viewport.py:474–493` |
| V2 | The feature report is computed once per context, by function; "a plain value, so LD-3 can read it" | `lookdev_features.py:1–40` |
| V3 | The programs the next frame needs are enumerated in one place; `prepare_lookdev` compiles them (and the cube) behind „LookDev: Shader werden vorbereitet …“ (I-10) | `viewport.py:555–633`; `application.py:1396–1421` |
| V4 | `KeyShadow(size, maps, flush)` and `EnvCube(size, levels, samples)` take their size and sample count as constructor arguments and re-render only on a key change (`KeyShadow.key`: caster revisions, model, key direction, effective resolution) | `lookdev_shadow.py:61–124`, `lookdev_cube.py:48` |
| V5 | Both passes read the camera from `store.uniform_data("camera_uniforms")` | `lookdev_pass.py:271`; `eye_pass.py:500`, `:527` |
| V6 | The LookDev frame is drawn by `_render_lookdev` into the default framebuffer (RGBA8, no MSAA, no float target); overlays follow after `viewport.render()` in `on_draw` | `viewport.py:1381–1439`; `main.py:712–741`, `:420–426` |
| V7 | Capture: `request_capture(cb)` → one extra mesh render into the back buffer, `read_back_buffer`, clear, then the normal frame | `viewport.py:1288–1316` |
| V8 | The app redraws every window at pyglet's default 1/60 s; `_tick` calls `update_viewport(dt)` at the same rate | `main.py:817–835`; pyglet 2.1 `EventLoop.run` |
| V9 | Interaction signals: an exclusive `interaction.session`, a paint stroke, a held `_gesture`; a held material slider (`MaterialEdit.hold`) | `application.py:1185–1195`; `gui/lookdev_model.py:245–272` |
| V10 | No timer query in `src/` (the probes use `GL_TIME_ELAPSED`) | grep, and `experiments/drag_cost/probe_lookdev_room.py` |
| V11 | The live paint texture has no revision counter: `mark()` and the tile upload change it without a counter | `live_texture.py:23–49` |
| V12 | A per-user state directory exists: `~/.mirai_bastel`, used by the file browser for recent folders | `main.py:939`, `gui/menus.py:98–121` |

---

## 2. The model: allowed effects × tier × activity → render configuration [P]

### 2.1 `RenderConfig`

`viewport/lookdev_quality.py` (new, pure, no GL):

```python
@dataclass(frozen=True)
class RenderConfig:
    effects: LookdevEffects     # ⊆ effective(allowed, features) (Q2)
    shadow_size: int            # 1024 | 2048
    shadow_updates: str         # "every" | "every_2nd" | "frozen" - while Interactive only
    cube_samples: int           # 64 | 256
    samples: int                # 1 (LD-3a) | N (LD-3b accumulation)
    jitter: bool                # LD-3b: sub-pixel camera + rotated taps
```

- It holds render fields only (Q1).
- `resolve(tier, allowed, features, refine, state) -> RenderConfig` is the one function that maps everything to it.
- It is pure and table-tested.

### 2.2 The tiers [P] (`PROVISIONAL` until the LD-3a reference-PC run, §11)

| | Entwurf | Mittel | Hoch (= today's frame) | Maximal (idle only) |
|---|---|---|---|---|
| shadow, eye shadow, thickness, dual lobe | off | as allowed | as allowed | as allowed |
| shadow size | — | 1024 | 1024 | 2048 |
| cube | as allowed (cheaper than off, P3-0 run 5) | as allowed, 64 samples | as allowed, 64 | as allowed, 256 |
| S8 area diffuse | off | as allowed | as allowed | as allowed |
| S9 soft shadow | off | off | as allowed | as allowed |
| `shadow_updates` while Interactive | frozen | Q-LD3-1 | Q-LD3-1 | — |
| LD-3b: samples, jitter | 1 | 1 | 16, jitter | 64, jitter (+ jittered key if chosen, §6.5) |

- **The interactive tier** is Auto / Hoch / Mittel / Entwurf. **The idle tier** is Hoch / Maximal.
- **Auto starts at Hoch** on each room entry, which is today's frame, and steps down only on measured interactive
  frames (§4.3).
- **The idle-only rule** (F-R3): with „In Ruhe verfeinern“ **on**, the interactive configuration never contains S9, the
  2048² map, 256 cube samples or accumulation. They belong to Refine.
- With refinement **off**, the chosen tier is the one configuration in every state. „Hoch“ then includes S9 while
  working, as today's switch does.
- **Note on `shadow_updates`:** while Interactive the map is rendered every frame, every second frame, or not at all.
  „frozen“ keeps the last map: the shadow lags during a drag and is brought up to date in the first Settling frame.
  It applies only while the signature changes because of a *caster* change. A camera move does not re-render the map
  anyway (V4).

### 2.3 Configuration per state

| State | Configuration |
|---|---|
| Interactive, Settling | `resolve(interactive tier, …)` |
| Refine, Converged (refinement on) | `resolve(idle tier, …)` |
| any state, refinement off | `resolve(interactive tier, …)` |

---

## 3. The frame signature and the activity state [P]

### 3.1 `Viewport.lookdev_signature() -> tuple`

The signature is built **next to the draw, from the objects the draw reads** (assessment §5.8 rule 2). It is O(objects),
no GL, and has these parts:
- the camera's `camera_uniforms` (view + projection) and the framebuffer size;
- per drawn `RenderMesh` (edit surface, entries, references in the room): `id`, `layout_revision`,
  `content_revision`, the model matrix (as `KeyShadow.key`);
- `LookdevState` (studio, lights, effects; frozen) and the frame dict's cache key;
- per drawn object its `LookDraw` (frozen: material, region slots, map paths);
- per eye entry the values `EyePass.draw` reads (the eye draw value, its model matrix) and `eye_display`;
- the live paint texture's **revision**: new, `LiveTexture.revision += 1` on every upload (V11). It is the one counter
  LD-3a adds outside the LookDev files;
- the `RenderConfig` in force and the feature report.

The signature is never derived from a separate dirty-flag list: a flag forgotten there would freeze an old image.

### 3.2 `ActivityTracker` (pure, `lookdev_quality.py`)

```
          signature changed / held hint
   ┌──────────────────────────────────────────────┐
   ▼                                              │
Interactive ──quiet──► Settling ──t ≥ wait──► Refine(n) ──n = N──► Converged
   ▲                       │                     │                    │
   └───────────────────────┴─────── change ──────┴────────────────────┘
```

- **Input per tick:** `(signature, held, dt)`.
- **`held`:** true while an interaction session runs, a gesture or paint stroke is held, or `MaterialEdit.held()` (V9).
  A slow drag that leaves one tick unchanged must not count as quiet.
- **`wait`:** 0.3 s by default (F-R4), 0.1–2 s in the panel.
- **N:** 1 in LD-3a. Refine then draws the idle configuration and is Converged after one frame; Converged still draws
  every tick until LD-3b brings the stored image.
- **Ownership:** the tracker lives in the LookDev room (`Application`, beside `room.preparing`). It is advanced in
  `update_viewport(dt)` (V8) after the existing refreshes, so the signature sees this tick's mesh state. It does not
  exist with the room closed (Q4).

### 3.3 Animation and continuous deformation

- **While something changes:** playback, a running morph or pose drag, an animated gaze or a paint stroke changes the
  signature every tick. The room stays Interactive: no refinement and no accumulation, so no ghosting by construction.
- **When it stops:** the room settles and refines the held frame.
- **Future animation:** a later animation system needs nothing from LD-3, as long as its evaluated state reaches the
  `RenderMesh` revisions, which drawing needs anyway.

---

## 4. Auto and the timer [P]

### 4.1 `viewport/gpu_timer.py` (new, GL)

- **What it measures:** a ring of 3 `GL_TIME_ELAPSED` queries around `_render_lookdev` (the meshes, not the overlays,
  which no tier reaches).
- **Read-out:** never blocking: a result is read when `GL_QUERY_RESULT_AVAILABLE` says so, typically 1–2 frames late. A
  synchronous read would add the GPU frame to the CPU frame.
- **Feature check:** `timer_query`, a query begun and ended without a GL error, joins `FeatureReport`. Missing → Auto
  holds Mittel, with the status „Qualität: Auto aus – Zeitmessung nicht verfügbar“.
- **Ownership:** `LookdevPass` owns it and deletes it in `release()`. It is never created for the Worklight (Q4).

### 4.2 The budget

- **Interactive:** the LD-D10 target is ≤ 33.3 ms wall. The room's CPU side is 11.6–12.6 ms [M-RPC], and no tier
  reaches it.
- **Auto's GPU target:** ≤ **12 ms** GPU p50 [P, `PROVISIONAL`, Q-LD3-2]. The rest of the frame belongs to the CPU and
  vsync.
- **Refine:** no frame-rate target. A ceiling of **≤ 50 ms per refine frame** [P] exists so that an input waits at most
  one frame. If the idle configuration's measured frame exceeds it, Refine drops the most expensive idle knob in a fixed
  order: jittered key (LD-3b) → S9 → 2048² map. The status line names it.

### 4.3 Hysteresis

- **What feeds it:** only **Interactive** frames (Q8). Each frame's GPU time goes into a moving p50 over the last 30
  interactive frames of the current tier.
- **Down:** p50 > 12 ms → one tier down (Hoch → Mittel → Entwurf).
- **Up:** p50 < 6 ms over 60 interactive frames, and the next tier's last measured p50 < 12 ms (remembered per tier in
  the session) → one tier up.
- **Pace:** at most one change per 2 s. No change while Settling, Refine or Converged.
- **Compile:** a tier change is instant because every variant is precompiled (§5).
- **Status line:** „Interaktiv – Mittel (Auto: 14 ms > 12 ms)“.

---

## 5. Precompiling and resources [P]

- **Compile:** `Viewport._lookdev_programs()` (V3) is extended to the **union** of the programs of the configurations
  that can occur:
  - with Auto, every interactive tier;
  - with refinement on, the idle tier.
  - `prepare_lookdev` compiles them behind the existing status line on entry and when the allowed effects change
    (I-10). Cost [E]: up to about 2× today's entry compile (0.24–0.6 s per variant cold), once per process.
- **Resources by configuration** (V4):
  - **2048² map (Maximal):** a second `KeyShadow(2048)`, created when Maximal is first reached, deleted in `release()`;
    +16 MiB [E].
  - **256-sample cube:** a second `EnvCube(samples=256)` with the same size, prefiltered on the first Refine frame;
    ≈ 48 ms GPU + 17–24 ms CPU copy [E from P3-0 run 5], once per studio content change.
  - Both stay cached while the room is open.
- **No shader source change in LD-3a:** each configuration selects among existing defines (V1) and existing
  instances (V4). Q3 and Q5 hold structurally.

---

## 6. LD-3b: progressive accumulation [P] (built only after §11.2's probe and Manu's go)

### 6.1 The buffer, without redirecting the renderer

- **Unchanged:** the LookDev step still draws into the default framebuffer (V6).
- **After the meshes, before the overlays:**
  1. copy the frame into an RGBA8 texture (`glBlitFramebuffer` into a texture FBO);
  2. one full-screen pass: `acc = mix(acc, frame, 1/(n+1))` into an **RGBA16F** accumulation texture;
  3. one composite quad draws `shown = mix(last_interactive, acc, min(1, n / F))` back. F = 6–8 frames ≈ 0.2 s
     (F-R4).
- **`last_interactive`:** an RGBA8 copy of the last interactive frame, taken when Refine starts. `acc` holds only idle
  samples, so the converged image carries no bias from the interactive frame.
- **Converged:** step 3 alone. No skin, eye, shadow or cube work runs.
- **Interface:** `Accumulator.add(frame_texture)` / `composite()`. A later P4 float target feeds `add` directly (§0.3).

### 6.2 Jitter

- **Sub-pixel camera offset:** Halton(2,3) per sample, added to the projection on the CPU at the one place both passes
  read (V5), for the LookDev frame only. Picking reads its own state at pick time and is never jittered. No shader
  change.
- **Rotated taps:** a per-sample rotation for the S1 3×3 PCF and the S9 spirals. It is one uniform behind a new define
  `ACCUM_JITTER`, last in the define order (after `SOFT_SHADOW`), with the P3 discipline:
  - off = every earlier source;
  - its library text is a separate string;
  - a new pin over its variants.
  - The eye keeps its lookup; it gets AA through the camera jitter, and its pins stay.

### 6.3 Reset and stop

- **Reset:** a signature change resets n = 0 in the same tick, before drawing (§3.1). A resize also reallocates the
  textures.
- **Stop:** at n = N only the composite runs. The overlays keep drawing every tick (V6).

### 6.4 The loop

- **No change to `main.run`.** Refine renders one sample per tick, Converged one composite per tick.
- **vsync:** with vsync, a 20–30 ms refine frame drops the window to 30 or 20 fps for 1–3 s. The 50 ms ceiling bounds
  the input latency.
- **Not chosen:** render-on-demand (`interval=None`). It would touch every overlay, ImGui and hover.

### 6.5 The shadow in Refine: two candidates

- **(i) S9 with rotated spirals:** 16·N effective taps; the method's systematic error stays (mean 1.83 / 255 against the
  32-key reference).
- **(ii) Jittered key:**
  - each sample re-renders the map from a point on the key's disc and looks it up hard;
  - the mean converges to the 32-key reference itself;
  - no lookup change, and the eye benefits too;
  - ≈ 10–12 ms per sample [E, from the drag rows: the depth pass ≈ 1 ms plus the open stall].
- **Choice:** §11.2's image row compares both against the reference. The better image at a cost within the 50 ms
  ceiling becomes Maximal's shadow. One `RenderConfig` field (`shadow_mode`) is added then.

### 6.6 Features and memory

- **New feature `accum_rgba16f`:** an RGBA16F 2D texture at framebuffer size as an FBO attachment. It must be complete,
  then rendered and sampled in two successive frames without a GL error. The reference PC fails this pattern for an
  FBO-rendered float **cube** (AD-039 §11.1 runs 3–5); 64² 2D works in the eye pass.
- **Missing feature:** Maximal = LD-3a's Maximal, with the status line „Verfeinern aus – Akkumulation nicht verfügbar“.
- **Memory [E]:**

| | 1024×768 | 1920×1080 |
|---|---:|---:|
| accumulation RGBA16F | 6.0 MiB | 15.8 MiB |
| frame copy + `last_interactive` (RGBA8) | 6.0 MiB | 15.8 MiB |
| 2048² map (Maximal, LD-3a; beside the 1024² map) | +16 MiB | +16 MiB |

  Free during LookDev: 242–311 of 512 MiB [M-RPC].

---

## 7. „Bild speichern“ at any time (F-R5) [P]

- **No waiting.** The capture saves at once **what the room shows at that moment**: AD-038 §18's rule "what the room
  shows, at window resolution, without overlays", extended to the states.

| State | What is saved |
|---|---|
| Interactive / Settling | one render of the interactive configuration (today's capture) |
| Refine (LD-3a) / Converged (LD-3a) | one render of the idle configuration |
| Refine(n) (LD-3b) | the current composite: `acc` after n samples, crossfade included, read back |
| Converged (LD-3b) | the converged composite |

- **Status line:** „Bild gespeichert – verfeinert (64/64)“, „… – Verfeinerung 24/64“ or „… – interaktiv“.
- **No state change:** the capture does not reset the accumulation and does not change the signature (no render input
  changes).

---

## 8. Controls and storage [P]

### 8.1 Panel block „Qualität“

The block sits in the LookDev panel below „Effekte“ (`gui/lookdev_model.py`, `gui/lookdev_panel.py`). No keys.

| Control | Values | Default |
|---|---|---|
| Qualität (beim Arbeiten) | Auto / Hoch / Mittel / Entwurf | Auto |
| In Ruhe verfeinern | on / off | **off** (F-R2) |
| Ruhe-Qualität | Hoch / Maximal | Hoch |
| Wartezeit | 0.1–2 s | 0.3 s |

- **Status line:**
  - „Interaktiv – Mittel (Auto: 14 ms > 12 ms)“;
  - „Ruhe – Maximal“ (LD-3a);
  - „Verfeinern 24/64“ / „Fertig – 64 Samples, 1.6 s“ (LD-3b).
- **Effect rows:** they keep their checkbox (allowed). An effect the current configuration holds back says why in its
  tooltip („aktiv in: Hoch, Maximal“ / „in Ruhe“).
- **Setters:** they are Application methods like `set_lookdev_effect`: view state, no Undo, refused like the studio
  setters while an interaction owns the input.

### 8.2 Storage: a machine setting

- **File:** `~/.mirai_bastel/lookdev_quality.json`, the state directory the file browser already uses (V12).
- **Content:** `{"tier": "auto", "refine": false, "idle_tier": "hoch", "wait": 0.3}`.
- **Read and write:** read once at start, written on change, through a small pure module
  `mirai/lookdev_quality_settings.py` (load / save, a missing or bad file = the defaults, an unknown key ignored).
- **Wiring:** `main.py` passes the path; headless tests use a temp directory.
- **Not in `view.lookdev`, not in the scene, not in Undo.** Quality is a property of the PC (F7, assessment §8).

---

## 9. Files [P]

| Layer | LD-3a | LD-3b |
|---|---|---|
| `viewport/lookdev_quality.py` (new, pure) | `RenderConfig`, tiers, `resolve`, `ActivityTracker`, `AutoTier` | `samples`, `jitter`, `shadow_mode` used |
| `viewport/gpu_timer.py` (new) | the query ring | — |
| `viewport/lookdev_features.py` | `timer_query` | `accum_rgba16f` |
| `viewport/viewport.py` | `lookdev_signature()`, `set_lookdev_config()`, `_render_lookdev` reads the config (shadow instance / updates, cube instance, effects), the program union, the capture by state | the accumulator around the meshes, the jitter hook |
| `viewport/lookdev_pass.py` | owns the timer, the second `KeyShadow` / `EnvCube` | owns the accumulator |
| `viewport/lookdev_accum.py` (new) | — | `Accumulator`, the copy / blend / composite programs |
| `viewport/lookdev_shaders.py` | — | `ACCUM_JITTER` (+ pin) |
| `viewport/live_texture.py` | `revision` | — |
| `mirai/application.py` | the room's tracker, Auto, the per-tick step, setters, status | — |
| `mirai/lookdev_quality_settings.py` (new) | load / save | — |
| `gui/lookdev_model.py`, `gui/lookdev_panel.py` | the block „Qualität“ | progress in the status |
| `main.py` | the settings path | — |
| `experiments/drag_cost/probe_lookdev_room.py` | the rows of §11.1 | the rows of §11.2 |

---

## 10. Tests and gates

### 10.1 LD-3a (container: headless, and xvfb in own processes for GL files)

| # | Gate |
|---|---|
| G-1 | **Refinement off, Hoch = today:** the LookDev frame pixel-identical to `1e5d751` (Gollum cage and SubD 1, Portrait / Dramatic) |
| G-2 | every pin unchanged (Worklight, LookDev eye, skin, eye LD_SHADOW); `test_gl_eye_pass.py` green |
| G-3 | `resolve`: per tier × refine × allowed × features — the table of §2.2; the result ⊆ `effective(allowed, features)` (Q2); the idle-only rule |
| G-4 | `ActivityTracker` with a fake clock: every transition; `held` keeps Interactive; a change in Refine / Converged returns in the same tick; `wait` bounds |
| G-5 | Q1 structurally: `RenderConfig` fields are render fields only; no import of Core mesh / morph / pose / material modules in `lookdev_quality.py` |
| G-6 | **Signature completeness:** a table of every `_render_lookdev` input (camera, size, each mesh revision, model, studio, each effect, `LookDraw` fields, region slots, map paths, eye values, `eye_display`, paint revision, config, features) — each mutated, the signature changes; hover over a panel, the status line and the HUD do not change it |
| G-7 | `AutoTier`: down at p50 > 12 ms, up only with the next tier's remembered p50 < 12, ≤ 1 change / 2 s, nothing outside Interactive; the timer unavailable → Mittel + status |
| G-8 | GL state after a frame per configuration (both shadow instances, both cubes): no FBO bound, units 6–8 unbound, unit 0 active (I-4) |
| G-9 | `shadow_updates`: frozen → `KeyShadow.renders` 0 during a caster drag, +1 in the first Settling frame; every_2nd → every second frame |
| G-10 | precompile: entering with Auto + refinement compiles the union; a tier change afterwards compiles nothing (the program caches unchanged) |
| G-11 | capture in each state saves the configuration of §7; the accumulation and signature unchanged by it |
| G-12 | settings: round trip, missing / bad file = defaults, unknown key ignored; nothing in the scene file (`view.lookdev` unchanged) |
| G-13 | E16 / Q4: the Worklight path creates no timer, signature, tracker, config or second instance; the room probe's `modelling` rows unchanged |
| G-14 | `tests/test_room_rule.py` (R-1) unchanged and green |

### 10.2 LD-3b, additionally

- the accumulation of N jittered frames equals the mean of N separate renders (llvmpipe, a tolerance);
- Converged → zero skin / eye / depth draws per tick (counters);
- a camera nudge resets within one tick;
- the crossfade weights;
- `ACCUM_JITTER` off = every earlier source, and its variants pinned;
- picking is never jittered (a pick during Refine equals a pick in Interactive);
- `accum_rgba16f` failure forced through a stub → LD-3a's Maximal + status.

---

## 11. Reference-PC measurements

### 11.1 LD-3a (the S1–S9 run is still open, AD-039 §24.4; it is folded into this one)

NVIDIA „Maximale Leistung bevorzugen“, repository root, `.venv312`:

```
python experiments\drag_cost\probe_lookdev_room.py | Tee-Object -FilePath lookdev_room_ld3a.txt
```

| Rows | Decides |
|---|---|
| every built P3 row (S1–S9) | AD-039's open per-slice checks |
| `tier entwurf / mittel / hoch`, framed / close, 1024 / 1080 | Auto's 12 ms target and the tier table (Q-LD3-2) |
| `drag every / every_2nd / frozen` (+ flush / ping-pong) | Q-LD3-1 |
| `idle hoch / maximal` (S9, 2048², cube 256) | the 50 ms ceiling; the 2048² and 256-sample cost; VRAM (`GL_NVX_gpu_memory_info`) |
| `entry` with Auto + refinement | the precompile time |
| E16 `modelling` / `probe_d3_acceptance.py` | Q4 |

### 11.2 LD-3b probe (in `experiments/`, no `src/`, before LD-3b)

- `accum_rgba16f` stability: 600 frames render → sample at 1024×768 and 1920×1080, GL errors, VRAM;
- the copy + blend + composite cost; the converged per-tick cost;
- time to converge, N = 16 / 64;
- the image of (i) S9 rotated vs (ii) the jittered key vs the 32-key reference (`experiments/lookdev_pcss/compare.py`).

---

## 12. Stop points and open questions

### 12.1 Stop points (Haltepunkte)

1. **This AD:** Manu's go before any `src/` change.
2. **After LD-3a is built:** the reference-PC run (§11.1) and Manu's practical test (about 15 minutes on
   `scenes/Gollum_Head_05.mirai.json`):
   - Auto while orbiting a close-up;
   - a pose drag with each `shadow_updates`;
   - „In Ruhe verfeinern“ with Hoch and Maximal: S9 appears after 0.3 s;
   - „Bild speichern“ in each state.
3. **Before LD-3b:** the probe of §11.2, then Manu's go on its numbers and the shadow candidate.

### 12.2 Open questions for Manu [O], with proposals

| # | Question | Proposal |
|---|---|---|
| Q-LD3-1 | The key map while a caster is dragged: rendered every frame, every second frame, or frozen until settling? | decided on §11.1's drag rows: the cheapest of `every` / `every_2nd` that holds 30 fps for Mittel / Hoch; Entwurf frozen |
| Q-LD3-2 | Auto's GPU target | 12 ms p50 `PROVISIONAL`; §11.1 calibrates |
| Q-LD3-3 | Offer „Maximal“ before LD-3b (as delayed activation: 2048² + 256-sample cube + S9)? | yes; LD-3b adds accumulation to the same name |
| Q-S9-1 (AD-039) | S9 on by default? | becomes „which tiers allow it“: allowed by default once your S9 practical test passes; the tier then decides when |

---

## 13. Deviations from the proposal §12.3 (with reasons)

| # | Proposal §12.3 | This AD | Why |
|---|---|---|---|
| X1 | one Auto over all frames, moving p50 + hysteresis | Auto on interactive frames only; still images never downgraded | Q8: the room is for judging the look (assessment §5.3) |
| X2 | Auto = Full / Balanced / Draft | interactive tier Auto / Hoch / Mittel / Entwurf + idle tier Hoch / Maximal | F-R1: two budgets |
| X3 | knobs: studio specular on skin, rim / backscatter, specular AA, eye tier | the P3 effect masks, shadow size and updates, cube samples, accumulation | the measured costs (AD-039 §2.5, §11; assessment §2.4) |
| X4 | "Qualität: Auto / Hoch / Mittel / Entwurf" with a reason line | the same, plus „In Ruhe verfeinern“, „Ruhe-Qualität“, „Wartezeit“ | F-R1, F-R2, F-R4 |
| X5 | the capture: one render of what the room shows | by state, never waiting | F-R5 |
| X6 | (implicit) view state | a machine setting | F7: quality belongs to the PC |

---

## 14. Implementation note — LD-3a built (2026-11-25)

**Decision:** Manu, 2026-11-25: „LD-3a bauen nach docs/architecture/AD-040-LOOKDEV-LD3-QUALITY.md … Umfang: §2–§5,
§7–§9 für LD-3a, Gates §10.1, Probe-Zeilen §11.1. Keine Shader-Änderung, alle Pins bleiben. LD-3b ist nicht Teil
dieser Session.“ Built on `d744aa3` (`src/` as at `1e5d751`).

**Kurzfassung (Deutsch):**
- Im LookDev-Panel gibt es unter „Effekte“ den neuen Block **„Qualität“**: „Qualität (beim Arbeiten)“ Auto / Hoch /
  Mittel / Entwurf (Standard Auto), **„In Ruhe verfeinern“** (Standard aus), „Ruhe-Qualität“ Hoch / Maximal,
  „Wartezeit“ 0.1–2 s (Standard 0.3 s), darunter eine Statuszeile („Interaktiv – Hoch (Auto: 8 ms)“, „Ruhe – Maximal“).
  Unter „Mehr“ zusätzlich **„Schatten beim Ziehen“** (jedes Frame / jedes 2. Frame / eingefroren) für deinen
  Praxistest zu Q-LD3-1; Standard „jedes Frame“ = heute.
- Die Einstellung wird **pro Rechner** gespeichert (`~/.mirai_bastel/lookdev_quality.json`), nicht in der Szene und
  nicht im Undo.
- Der Raum erkennt Ruhe an der **Frame-Signatur** (Kamera, Mesh-Revisionen, Studio, Effekte, Materialien, Augen,
  Mal-Textur, Qualität). Bleibt sie 0.3 s gleich, gilt die Ruhe; jede Änderung ist im selben Tick wieder „interaktiv“.
- Mit „In Ruhe verfeinern“: „Weicher Schatten“ nur in Ruhe; „Maximal“ dazu Schattenkarte 2048² und der Cube mit 256
  Samples. Auto misst die GPU-Zeit (nie blockierend) und geht nur bei interaktiven Frames eine Stufe herunter.
- **Hoch ohne Verfeinern ist pixelgleich mit vorher** (geprüft gegen `1e5d751`), keine Shader-Änderung, alle Pins
  unverändert. Im Modelling Room entsteht nichts davon.
- „Bild speichern“ speichert sofort, was der Raum gerade zeigt, und nennt den Zustand („– interaktiv (Hoch)“,
  „– Ruhe (Maximal)“).

### 14.1 What is built

| Layer | Built |
|---|---|
| `viewport/lookdev_quality.py` (new, pure) | `RenderConfig` (effects, shadow_size, shadow_updates, cube_samples, samples = 1, jitter = False); `resolve(tier, allowed, features, refine, state, idle_tier, drops, drag_updates)` with the §2.2 table (Entwurf: shadow, eye shadow, thickness, dual lobe, S8, S9 off; Mittel: S9 off; Hoch: as allowed; Maximal: 2048² + 256 samples; refinement on: S9 idle-only; `shadow_updates` the tier's while Interactive, "every" otherwise); `reachable(...)` (the §5 union); `ActivityTracker` (§3.2, N = 1); `AutoTier` (§4.3); `IdleCeiling` (§4.2); `held_back(...)` (the effect tooltips, §8.1); `status_line(...)`; `intersect` / `subset` / `masked` |
| `viewport/gpu_timer.py` (new) | `GpuTimer`: a ring of 3 `GL_TIME_ELAPSED` queries, read only when `GL_QUERY_RESULT_AVAILABLE`; each result returned with the tag of the frame it measured; a frame that begins inside another timer query (a probe's) is skipped, never nested |
| `viewport/lookdev_features.py` | `FeatureReport.timer_query` + its check (a query begun / ended without a GL error) and the status line „Qualität: Auto aus – Zeitmessung nicht verfügbar“ |
| `viewport/lookdev_shadow.py` | `KeyShadow.update(..., defer)`: a change of the casters' content alone (same casters, key, frustum, resolution) may be postponed `defer` times in a row (0 / 1 / None = every / every_2nd / frozen); `deferred` counts them |
| `viewport/lookdev_pass.py` | `key_shadow(size)` / `env_cube(samples)`: Maximal's second `KeyShadow(2048)` and `EnvCube(samples=256)`, created when first drawn; `timer()`; all released in `release()` |
| `viewport/viewport.py` | `set_lookdev_config(config, reachable, tag)`, `set_lookdev_reachable`, `lookdev_config`, `lookdev_timing`; `_render_lookdev` draws `intersect(effects in force, config.effects)`, the config's map instance and defer, the config's cube instance (no config = the AD-039 frame, unchanged); `_lookdev_programs` over `_lookdev_masks()` (the union of the reachable configurations); `lookdev_signature(size, quality)` (§3.1); the timer around `_render_lookdev` (not around the overlays, not around a capture's extra render); `take_lookdev_gpu_times`, `lookdev_timer_available` |
| `viewport/live_texture.py` | `revision` (+1 on `mark`, `mark_all` and a deferred `finish`) |
| `mirai/lookdev_quality_settings.py` (new) | `QualitySettings` (tier, refine, idle_tier, wait, drag_updates), `load` / `save` / `from_dict` / `default_path`; a missing or bad file or value = the default, unknown keys ignored, atomic write |
| `mirai/application.py` | `set_lookdev_quality_path`, `lookdev_quality`, `set_lookdev_quality(**changes)` (machine setting, written at once; refused while an interaction runs; a new union compiles behind the status line, I-10); the room's tracker / Auto / ceiling (`_start_quality` on entry, `_stop_quality` on closing; their state lives on `controllers/lookdev_room.LookdevRoom` - `quality`, `activity`, `auto`, `ceiling`, … - so `Application` gains no field, AD-027 §3.1); `_quality_step(dt)` in `update_viewport` after `Viewport.sync` (feed Auto / the ceiling, the signature, the tracker, `resolve`, `set_lookdev_config`); `lookdev_activity`, `lookdev_quality_status`, `lookdev_effect_tiers`; the capture's status names the state (§7); every effect / studio push goes through `_push_lookdev_effects` (effects + reachable) |
| `gui/lookdev_model.py`, `gui/lookdev_panel.py` | `QualityRow`, the block „Qualität“ (§8.1) with its status line; `EffectRow.held_back` / `tooltip` („… – gerade zurückgehalten, in Ruhe (Maximal)“) |
| `main.py` | `app.set_lookdev_quality_path(default_path())` |
| `experiments/drag_cost/probe_lookdev_room.py` | the §11.1 rows: `tier entwurf / mittel / hoch` framed / close at 1024×768 and 1920×1080 (`--ld3a-sizes`; the hidden window is resized); `drag every / every_2nd / frozen` (+ flush / pingpong) with `KeyShadow.renders` / `deferred`; `idle hoch / maximal` with the first refine frame, the 256-sample cube build and VRAM; the entries with Auto + refinement (Maximal); `--ld3a none` skips them |

Not touched: every shader source and pin (`lookdev_shaders.py`, the eye shaders), Core, the scene format,
`view.lookdev`, picking, morph, rig, modelling, the Worklight path, `main.run` (the 60 Hz loop), `config/keymap.json`.

### 14.2 Where the build differs from the AD, and why

| # | AD | Built | Why |
|---|---|---|---|
| L1 | §3.1: the signature holds „the `RenderConfig` in force“ | it holds the room's quality key (the tier in force, refinement, idle tier, drag policy), not the configuration | the configuration is a function of the activity state; in the signature, every state change would change the signature and send the room back to Interactive (Settling ↔ Interactive forever). The ceiling's drops are left out for the same reason (they are derived from measurements) |
| L2 | §8.1: four controls | a fifth, „Schatten beim Ziehen“, under „Mehr“ (stored as `drag_updates` in the same file) | §12.1's practical test asks for „a pose drag with each `shadow_updates`“; Q-LD3-1 is open, so the policy needs a switch until the reference-PC run decides it. Default "every" = today. It goes (or becomes fixed) with Q-LD3-1's answer |
| L3 | §3.2: `held` = session, gesture, stroke, `MaterialEdit.held()` | the app sees the GUI's held material control as `room.preview` (non-empty while a slider holds a preview); also a held viewport button (`pointer.active`: a slow orbit) | `MaterialEdit` lives in the panel; the app has the same signal without a GUI dependency. A generic „any panel item active“ was rejected: pressing „Bild speichern“ would make the room Interactive and the capture would never show the idle image |
| L4 | §4.2: Refine drops a knob if „the measured frame“ exceeds 50 ms | the p50 of 5 idle frames (`IDLE_CEILING_FRAMES`); a drop stays until the refinement settings change or the room is entered again | the first refine frame holds one-time costs (the 2048² map's creation, the 256-sample prefilter: 245 ms GPU in the container); one frame would always drop. In LD-3a Converged keeps drawing, so the window fills in 5 ticks. Retrying after every settle would stutter each time |
| L5 | §3.1: „`LiveTexture.revision += 1` on every upload“ | on every `mark` / `mark_all` / deferred `finish` | the host's mark is the change; the upload follows in the next draw. Counting the mark also works headless and before the first draw |
| L6 | §4.3 status: „Interaktiv – Mittel (Auto: 14 ms > 12 ms)“ | below Hoch the reason names the tier above's remembered p50 (why Auto is not one tier higher); at Hoch the current p50 | the status explains the tier, not the current tier's own (lower) time |
| L7 | §4.1 feature check | `timer_query` is probed with the other P3 features, the first time the room asks for timing | the room times every LookDev frame (for Auto and the ceiling); the Worklight never probes (Q4) |
| L8 | §11.1 rows | the tier rows' second size by resizing the hidden window in one run (`--ld3a-sizes`) | one command covers 1024 and 1080 as §11.1's table asks |

Q-LD3-3 („Maximal“ before LD-3b) is built as the AD proposes (selectable now, as delayed activation); it stays Manu's to
confirm in the practical test.

### 14.3 Tests (container, llvmpipe, 2026-11-25)

| Gate | Test |
|---|---|
| G-1 | `test_gl_lookdev_quality.py::test_hoch_without_refinement_draws_the_ad039_frame_pixel_for_pixel` (head, posed and morphed; cage / SubD 1 × Portrait / Dramatic; every effect incl. S8 / S9; Interactive and Converged): the room's frame = `set_lookdev_config(None)`. **Across commits** (a scratch worktree at `1e5d751`, the same script in both trees): `Gollum_Head_05` cage / SubD 1 × Portrait / Dramatic × effects as default / all on, with and without overlays — **16 of 16 frames bit-identical** (384², `glGetError` 0) |
| G-2 | `test_lookdev_shaders.py` 19 passed; `test_gl_eye_pass.py` 135 passed; no file under `lookdev_shaders.py` / eye shaders changed |
| G-3 | `test_lookdev_quality.py`: Q2 over tiers × refine × states × idle tiers × drops × 5 feature reports × 12 allowed sets; the §2.2 table; refinement off = one configuration, Hoch = `effective(allowed)`; the idle-only rule; `shadow_updates` per state; the ceiling's order; `reachable`; `held_back` |
| G-4 | the tracker with a fake dt: every transition, a change returns in the same tick from Settling / Refine / Converged, `held` keeps Interactive, `wait` bounds 0.1 / 2 s |
| G-5 | `RenderConfig`'s fields; `lookdev_quality.py` imports only `statistics`, `collections`, `dataclasses`, `.lookdev_optics` (AST) |
| G-6 | `test_gl_lookdev_quality.py::test_every_input_of_the_frame_changes_the_signature_and_nothing_else_does` (camera, aspect, size, mesh content, layout, model, a studio value, a light, the drawn and the wanted effects, LookDraw base colour / roughness / map path / regions / region faces, the paint revision, eye model (gaze), eye value, eye display, quality key, feature report, the edit object shown; a frame, a capture and the overlays leave it); headless: status line, hover and wire leave it |
| G-7 | `AutoTier`: the 30-frame window, down > 12 ms, ≤ 1 change / 2 s, up only with the next tier's remembered p50 < 12 ms after 60 frames < 6 ms, frames of another tier ignored, no timer → Mittel + status (also in GL with the check forced off); the GL timer measures app frames and feeds Auto; inside a probe's query it skips without a GL error |
| G-8 | the GL state after frames of Hoch, Maximal (both 2048² map and 256-sample cube), Mittel frozen, Entwurf: as found, no FBO, units 6 / 7 and the cube on 8 unbound, unit 0 active; `release()` frees the second instances and the timer |
| G-9 | 8 drag frames: every 8 renders, every_2nd 4, frozen 0 — the lagging map renders once in the first Settling frame |
| G-10 | entering with Auto + refinement (Maximal) compiles the union (S9 and Entwurf variants); every tier switch and Auto's step afterwards compile nothing (program caches unchanged) |
| G-11 | the capture in Interactive (Mittel) and Converged (Maximal) equals the frame the room shows in that state, the images differ, the state and the signature unchanged; „Bild speichern“'s status ends „– Ruhe (Maximal)“ |
| G-12 | the settings round trip, bad / partial / unknown files, the default path; the app writes the file and nothing into the scene file, `view.lookdev` or Undo; a second app reads it |
| G-13 | headless and GL: no tracker, configuration, timing, LookDev pass or timer before entering and after closing; nothing timed in the Worklight |
| G-14 | `tests/test_room_rule.py` green |

Runs:

| Command | Result |
|---|---|
| `python -m pytest tests/test_lookdev_quality.py -q` | 37 passed |
| `python -m pytest tests/test_lookdev_room.py tests/test_gui_lookdev_model.py tests/test_lookdev_optics.py tests/test_live_texture.py tests/test_lookdev_session.py tests/test_lookdev_persistence.py tests/test_room_rule.py -q` | 145 passed |
| `xvfb-run -a python -m pytest tests/test_gl_lookdev_quality.py -q` | 20 passed |
| `xvfb-run -a python -m pytest tests/test_gl_lookdev_shadow.py -q` / `…pass` / `…cube` / `…regions` / `…maps` | 47 / 13 / 13 / 9 / 9 passed |
| `xvfb-run -a python -m pytest tests/test_gl_eye_pass.py -q`, `python -m pytest tests/test_lookdev_shaders.py -q` | 135 / 19 passed (every pin unchanged) |
| `python -m pytest experiments/drag_cost/tests/test_probe_lookdev_room.py -q` | 10 passed |
| `xvfb-run -a python -m pytest tests -q --ignore=tests/test_gl_eye_pass.py` | 8,098 passed, 8 skipped; 3 failed, of them 2 pre-existing and failing identically on `d744aa3` (`test_interaction_scenarios.py::test_box_paint_and_lasso_select_and_esc_cancels_a_box` „Paint: 6 vertices selected“ and its purity twin in `test_interaction_structure.py`; `test_scene_menu_local_tmp.py::test_probe_menu_wiring`) - not LD-3a; the third (`test_i_application_init_sets_only_non_modal_fields`) fixed by moving the quality state onto `LookdevRoom` |

### 14.4 Measurement

**Container (llvmpipe, a function check only, no valid times):** `probe_lookdev_room.py --draws 3 --surfaces cage`
ran every row - the S1–S9 rows, `tier …` framed / close at 1024×768 and 1920×1080, `drag every / every_2nd /
frozen` (KeyShadow.renders 8 / 4 / 1 with 0 / 4 / 7 deferred in 8 frames), `idle hoch / maximal` (Converged: S9, map
2048, cube 256), the entry with the union - `glGetError` 0.

**Reference PC (open, §11.1; it also closes AD-039 §24.4's S1–S9 run):** NVIDIA „Maximale Leistung bevorzugen“,
repository root, `.venv312`:

```
python experiments\drag_cost\probe_lookdev_room.py | Tee-Object -FilePath lookdev_room_ld3a.txt
```

It decides Q-LD3-1 (the `drag …` rows: the cheapest of every / every_2nd that holds 30 fps for Mittel / Hoch), Q-LD3-2
(the `tier …` rows calibrate the 12 ms target and the table), the 50 ms ceiling and the 2048² / 256-sample cost (`idle
…`, VRAM), the precompile time (`entry`) and E16 (`modelling`, `modelling after`).

### 14.5 Practical test LD-3a (`scenes/Gollum_Head_05.mirai.json`, about 15 minutes; §12.1 point 2)

LookDev öffnen, Studio Dramatic, SubD 1, „Weicher Schatten“ und „Weiches Licht“ an (Block „Effekte“).
1. **Unverändert:** Qualität Auto, „In Ruhe verfeinern“ aus — das Bild ist das von gestern (Hoch); die Statuszeile
   im Block „Qualität“ zeigt „Interaktiv – Hoch (Auto …)“ beim Drehen und „Ruhe – Hoch“ im Stillstand.
2. **Auto beim Orbit in der Nahansicht:** nah ans Gesicht, länger drehen. Erwartet: bleibt das Bild über 12 ms, geht
   Auto eine Stufe herunter (Statuszeile „Interaktiv – Mittel (Auto: … ms > 12 ms)“); im Stillstand ändert sich das
   Bild nie wegen der Zeitmessung.
3. **Stufen von Hand:** Hoch / Mittel / Entwurf beim Drehen — Mittel ohne Weichen Schatten, Entwurf ohne Schatten,
   Doppel-Glanz, Durchleuchtung und Weiches Licht. Tooltip eines zurückgehaltenen Effekts: „… gerade zurückgehalten,
   aktiv in: …“.
4. **Pose-Drag mit jedem „Schatten beim Ziehen“** (unter „Mehr“): jedes Frame / jedes 2. Frame / eingefroren, je einen
   Kiefer- oder Morph-Drag. Erwartet: eingefroren bleibt der Schatten während des Ziehens stehen und springt beim
   Loslassen nach; jedes 2. Frame ruckelt der Schatten leicht. Was fühlt sich für dich richtig an (Q-LD3-1)?
5. **„In Ruhe verfeinern“ an, Ruhe-Qualität Hoch, dann Maximal:** beim Drehen kein Weicher Schatten; 0.3 s nach dem
   Loslassen erscheint er (Statuszeile „Ruhe – Hoch“ / „Ruhe – Maximal“). Maximal: das erste Mal ein kurzer Hänger
   (2048²-Karte, 256-Sample-Cube), danach nicht mehr. Wartezeit 0.1 s und 2 s ausprobieren.
6. **„Bild speichern“ in jedem Zustand:** beim Drehen (die Meldung endet „– interaktiv (…)“) und in Ruhe („– Ruhe
   (Maximal)“); es wird nie gewartet, und das gespeicherte Bild ist das gezeigte.
7. **Maschinen-Einstellung:** App neu starten — die Qualität ist wie eingestellt; eine Szene speichern / laden ändert sie
   nicht; Undo berührt sie nicht.
8. **Modelling Room:** LookDev schließen — Worklight wie vorher.

**Open for Manu [O]:** Q-LD3-1 and Q-LD3-2 after the reference-PC run; Q-LD3-3 („Maximal“ before LD-3b, built
selectable) and the practical test's verdict; then §12.1 point 3 (the LD-3b probe, §11.2) before any LD-3b work.

### 14.6 Reference-PC run LD-3a (Manu, 2026-11-25; `lookdev_room_ld3a.txt`)

Core 2 Quad Q9550, GeForce 9800 GTX (512 MiB), Windows 10, GL 3.3, Python 3.12.10; source `54a4877` (working tree
modified on the PC, `src/` tree `d97191de8e`); `Gollum_Head_05`, framed ¾ view, 1024×768, 30 rounds after 5. „CPU“ in
the rows is the probe's wall time of the draw + `glFinish` (`probe_lookdev.timed_frame`), without the app's tick and
swap. `glGetError` 0 at the end.

**Kurzfassung (Deutsch):**
- **Gut:** Modelling Room unverändert (E16/Q4); jeder P3-Effekt einzeln ≤ +0.7 ms (S1–S9 erfüllt, AD-039 §24.4 damit
  zu); „Weicher Schatten“ (S9) kostet hier messbar nichts; Maximal in Ruhe kostet dauerhaft +0.2 ms, nur der erste
  Verfeinerungs-Frame hängt einmal (109 ms); Vorkompilieren beim ersten Betreten 0.54 s, danach 0 ms.
- **Problem 1 – „Mittel“ ist keine Stufe:** Mittel (= Hoch ohne S9) ist so teuer wie Hoch. Auto fiele deshalb von Hoch
  über ein nutzloses Mittel direkt auf Entwurf (ohne Schatten, Doppel-Glanz, Durchleuchtung, Weiches Licht).
- **Problem 2 – die Effekte zusammen kosten viel mehr als einzeln:** einzeln zusammen ≈ +1.6 ms, alle zusammen
  ≈ +6 ms (Nahansicht +15 ms). Welcher Effekt in der Kombination teuer ist, misst der Lauf nicht.
- **Problem 3 – 12 ms ist zu streng:** SubD 1 framed Hoch liegt bei 12.4 ms GPU, das Bild hält aber 30 fps.
- **Schatten beim Ziehen (Q-LD3-1):** „jedes 2. Frame“ bringt nichts – die schlechten Frames sind so teuer wie bei
  „jedes Frame“, nur abwechselnd (Ruckeln). Es bleibt die Wahl jedes Frame / eingefroren.
- **1920×1080:** übersprungen, das versteckte Fenster ließ sich unter Windows nicht vergrößern.

| Row (ms; GPU p50 / CPU p50 unless the row names other values) | cage framed | cage close | SubD 1 framed | SubD 1 close |
|---|---|---|---|---|
| modelling / modelling after (GPU) | 2.99 / 2.99 | — | 5.18 / 5.19 | — |
| lookdev (no effect) | 2.42 / 11.69 | — | 3.28 / 13.31 | — |
| tier Entwurf (3 effects) | 2.38 / 13.24 | 5.81 / 15.77 | 3.17 / 13.25 | 6.90 / 18.27 |
| tier Mittel (8 effects) | 8.52 / 19.40 | 21.09 / 32.21 | 13.87 / 25.24 | 28.25 / 40.68 |
| tier Hoch (9 effects) | 8.30 / 20.57 | 20.65 / 31.63 | 12.42 / 22.50 | 27.25 / 39.27 |
| drag every / every_2nd / frozen (Hoch, GPU p50) | 21.35 / 17.06 / 8.42 | — | 27.67 / 24.13 / 12.66 | — |
| … their max | 23.19 / 23.06 / 16.13 | — | 30.75 / 30.64 / 26.53 | — |
| … CPU p50 | 22.43 / 20.24 / 20.49 | — | 29.11 / 28.44 / 21.15 | — |
| idle Hoch / Maximal (GPU) | 8.26 / 8.49 | — | 12.44 / 12.71 | — |

**Findings:**

1. **E16 / Q4 hold [M-RPC]:** `modelling` = `modelling after` within 0.01 ms on both surfaces.
2. **S1–S9 (AD-039 §24.4) [M-RPC]:** each effect alone against `lookdev`: shadow +0.46 / +0.67, eye shadow +0.63 /
   +0.67, dual lobe +0.20 / +0.31, thickness +0.18 / +0.28, cube −0.69 / −1.12, regions +0.04 / +0.05, maps +0.71 /
   +1.41, area diffuse +0.10 / +0.16, soft shadow −0.01 / −0.01 (cage / SubD 1). S9 is within noise in every row
   (Hoch vs Mittel too); K16c's expected +1.4–6 ms is not seen at this view [H: hidden behind the pass's other cost].
   The cube prefilter per preset 39–45 ms wall (once per studio change).
3. **The effects are superadditive [M-RPC]:** Entwurf (cube, regions, maps) is additive (2.38 against 2.48 summed).
   The six it leaves out (shadow, eye shadow, thickness, dual lobe, S8, S9) sum to ≈ +1.6 / +2.1 ms alone but cost
   +5.9 / +9.3 ms together (framed) and +14.8 / +20.4 ms (close). [H] The skin variant with all of them loses
   occupancy on G92 (the pass is ALU-bound, PCSS diagnosis 2026-11-24); which effect tips it is not measured.
4. **Mittel is not a tier [M-RPC]:** it differs from Hoch only by S9, which costs nothing here; Mittel ≥ Hoch in all
   four views. With §4.3 Auto steps Hoch → Mittel → Entwurf, waits 2 s on the useless middle and cannot step up
   again (Mittel's remembered p50 > 12 ms). §2.2's tier table (PROVISIONAL) needs a Mittel that removes a measured
   share of finding 3.
5. **Auto's 12 ms is too strict for this PC [M-RPC]:** the probe's wall time ≈ GPU + 10–12 ms in every static row
   (the CPU side of the LookDev draw, which no tier touches; §4.2). 33.3 ms − 12 ms leaves ≈ 18–20 ms GPU. SubD 1
   framed Hoch (12.4 GPU, 22.5 wall) holds 30 fps but would be stepped down at 12 ms; the close views (20.7 / 27.3
   GPU, 31.6 / 39.3 wall) do not hold it and must step down.
6. **The drag shadow (Q-LD3-1) [M-RPC]:** flush and ping-pong change nothing (AD-039 §11.1's remedies, both measured
   in production now). `every_2nd`'s p50 lies between, its max equals `every`'s: the frames that render the map cost
   the same, so it trades no peak for an alternating frame time. `frozen` = the static frame. **Wall:** `every` costs
   +1.9 ms (cage) / +8.0 ms (SubD 1) over `frozen`, but **GPU** +12.9 / +15.0 ms. [H] `GL_TIME_ELAPSED` here includes
   GPU idle time: the depth pass's FBO switch makes the driver start the GPU early, and it then waits for the rest of
   the frame's Python submission (the pass alone took 0.5 ms in P3-0). Consequence for Auto: a drag with `every` reads
   ≈ 21 / 28 ms and steps down although the frame grew by 2 / 8 ms.
7. **Idle / Maximal [M-RPC]:** Maximal's converged frame +0.23 / +0.27 ms over Hoch; its first refine frame 108.8 ms
   GPU / 113 ms wall on the cage (the 2048² map's creation + the 256-sample cube's 82.5 ms build), 18 ms on SubD 1
   (already built); the 5-frame p50 ceiling (L4) does not drop anything. VRAM free 173 → 155 MiB (the 2048² map); no
   ceiling drop, the 50 ms ceiling stays.
8. **Entry [M-RPC]:** first entry 5 programs in 542 ms behind the status line, first LookDev frame 299 ms GPU; second
   entry 0 programs, 34 ms wall. Within §5's estimate.
9. **Probe gap:** `window.set_size` on the hidden window did not resize on Windows; the 1920×1080 tier rows are
   missing. The close rows (≈ 2.5× the framed fragment load) stand in for them.

**Proposals from this run [P, open for Manu]:**

| # | For | Proposal |
|---|---|---|
| R-1 | Q-LD3-2 | `AUTO_TARGET_MS` 12 → **18**, `AUTO_UP_MS` 6 → **9** (half the target, as before); framed cage / SubD 1 stay Hoch, close-ups step down |
| R-2 | §2.2 Mittel | defined from a **leave-one-out** probe row set (Hoch minus each of shadow, eye shadow, thickness, dual lobe, S8, S9; close, both surfaces) plus the 1080 rows through an offscreen FBO instead of a window resize; one more reference-PC run (≈ 5 min); then Mittel = Hoch minus the cheapest-to-lose effects that bring SubD 1 close under R-1's target |
| R-3 | Q-LD3-1 | drop `every_2nd`; Hoch `every` (the shadow follows; the wall frame grows 2 / 8 ms and holds framed), Mittel `frozen`, Entwurf has no shadow. The practical test §14.5 point 4 confirms by feel |
| R-4 | Auto's input (finding 6) | the same probe run times the depth pass alone (its own query) to confirm [H]; if confirmed, the app's timer skips the frames that rendered the key map (Auto measures the shading tier, not the bubble) |

**R-4 answered (2026-12-01, reference PC):** the Stage-0 probe of the
[progressive-rendering reassessment](../research/LOOKDEV_PROGRESSIVE_RENDERING_GPU_CPU_REASSESSMENT_2026-12-01.md) §14.4
timed the key's depth pass inside the frame with `GL_TIMESTAMP` marks: the frame grows by the pass and nothing more
(+0.03 … +0.12 ms) - **no idle bubble**. Finding 6's hypothesis does not hold, and R-4 (Auto skips map frames) is not
needed. The same run measured LD-3a's Converged state as the source of the idle GPU load (§14.1 there).

---

## 15. Addendum — LD-3b revised: stored frame, linear accumulator, whole jittered key (PROPOSED 2026-12-01)

**Status:** **ACCEPTED (2026-12-01, Manu): „Q-LD3B-1 bis 3 wie vorgeschlagen, Nachtrag angenommen“.** Written on
Manu's „Go, schreib den AD-Nachtrag und rechne --spec“ (2026-12-01). Stage 1 (§15.2) is the next slice; each stage
stops at §15.9. It replaces §6 (LD-3b) and amends §2.2,
§3.1, §7 and §11.2; LD-3a (§14) stays as built.
**Basis:** the [progressive-rendering reassessment](../research/LOOKDEV_PROGRESSIVE_RENDERING_GPU_CPU_REASSESSMENT_2026-12-01.md)
(§9, revised in §13; reference-PC evaluation §14) and its Stage-0 probe
[`experiments/lookdev_progressive/`](../../experiments/lookdev_progressive/README.md)
([reference-PC results](../../experiments/lookdev_progressive/RESULTS_REFERENCE_PC_2026-12-01.md)).
**State inspected:** `ca3fb3bf` (`src/` tree `512f8631e6`). [V] statements below were checked there.

### Kurzfassung (Deutsch)

- **Warum:** Ein ruhendes LookDev-Bild hält die GPU heute dauerhaft 38 % (Kopf im Bild) bis 86 % (Nahansicht)
  beschäftigt und etwa einen halben CPU-Kern; LD-3a rechnet auch im Zustand „Fertig“ jedes Frame neu
  [M-RPC, Bewertung §14.1]. Und LD-3a verfeinert nicht: Es schaltet nur später um.
- **Stufe 1 – Standbild:** Ändert sich die Frame-Signatur nicht, blendet der Raum das gespeicherte Bild ein (Farbe und
  Tiefe) statt neu zu rechnen. Gemessen: 1,3–1,4 % GPU, 13–14 % CPU, das Bild bit-gleich, der Wire pixelgleich. Keine
  Shader-Änderung, immer an (es ändert kein Pixel).
- **Stufe 2 – echte Verfeinerung** (nur mit „In Ruhe verfeinern“): Proben mit Kamera-Versatz (Kantenglättung) werden
  in einem RGBA16F-Puffer gemittelt, **mit rückgängig gemachter Tonkurve**. Mit einem Lastbudget: höchstens etwa ein
  Viertel der GPU-Zeit, stoppt nach N Proben.
- **Stufe 3 – weicher Schatten durch den wandernden Key** (Ruhe-Qualität „Maximal“): Pro Probe steht der ganze Key auf
  einem Punkt seiner Lichtscheibe (Größe 0, eigene harte Karte). Das ist die 32-Key-Referenz selbst. Gemessen besser als
  S9 in 24 von 24 Bildsätzen (Fehler 0,75 statt 1,83/255). Auch hier keine Shader-Änderung.
- **Nicht mehr geplant:** die gedrehten Abfragen (`ACCUM_JITTER`), der wandernde Key nur für die Karte (zu dunkel),
  R-4 (es gibt keine Leerlaufblase).
- **Gebaut wird stufenweise:** jede Stufe eine eigene Scheibe mit Tests, Referenz-PC-Lauf und deinem Praxistest.
- **Offen für dich (§15.8):** vor allem der Glanzpunkt mit wanderndem Key (die `--spec`-Bilder) und ob „Hoch“ in Ruhe
  nur glättet und „Maximal“ zusätzlich den wandernden Key bekommt.

### 15.1 What the measurements decided [M-RPC unless marked]

| Question (§6 / §11.2) | Answer | Source |
|---|---|---|
| idle cost of a still image | LD-3a's Converged redraws every tick: 6.4 / 18.3 ms GPU per frame (framed / close, SubD 1), 38 / 86 % GPU busy, 56 / 47 % process CPU | reassessment §14.1 |
| stored colour + depth | copy 0.13–0.18 ms each (`glCopyTexSubImage2D`), composite 0.20–0.22 ms; colour 0/255, depth 0 units of 2^-24, the wire pixel-identical | §14.2 |
| `accum_rgba16f` (the §6.6 risk) | stable: 0 GL errors in 600 render → sample frames at 1024×768 and 1920×1080; `GL_RGBA16` + blending unusable (1.8–5.1 s per add) | §14.3 |
| §6.5 (i) S9 rotated vs (ii) jittered key | neither as written: the map-only key converges too dark (3.03 vs S9 1.83 /255); **the whole key moved per sample: 0.75, better than S9 in 24 / 24 sets** [M-C] | reassessment §13 |
| accumulate encoded or linear (L-1) | encoded 5.54, decoded 1.69, **decoded + inverse tone 0.75** (= a linear capture) [M-C] | §13 |
| one sample's cost | whole key: render 7.5–18.1 ms GPU; with the RGBA16F overhead ≈ 1.1 ms: ≈ 9–20 ms [E]; every measured p50 ≤ 30.3 ms wall | §14.4 |
| R-4 | no idle bubble (+0.03 … +0.12 ms) | §14.4 |

### 15.2 Stage 1 — the stored frame [P]

**Behaviour:** while the frame signature (§3.1) and the `RenderConfig` are the ones the stored frame was taken under,
the LookDev step composites the stored colour and depth instead of drawing the meshes. Any change renders in the same
tick (the signature is built before the draw, §3.2). The overlays, gizmo, HUD and panels draw every tick as today.

- **Always on** (Q3 holds: it changes no pixel). It needs no setting.
- **Where:** `Viewport._render_meshes`, LookDev branch (`viewport.py:1486` ff.) [V]. The render path: `_render_lookdev`,
  then copy colour + depth from the read framebuffer. The composite path: one full-screen draw that writes colour and
  `gl_FragDepth` (depth test on, `GL_ALWAYS`, depth mask on), state restored (I-4).
- **The key:** the app hands the viewport the tick's signature with the configuration (`set_lookdev_config(config,
  reachable, tag, key=...)` [P]; `_quality_step` already builds both, `application.py:2443–2448` [V]). No key = never
  composite (every caller without the quality manager - probes, tests, the Worklight - draws as today).
- **Signature completeness (§3.1, gate G-6):** the AD-042 backdrop photo is drawn inside `_render_lookdev`
  (`viewport.py:1610`) but is **not** in the signature today [V]. It joins as `(image_serial, corners, opacity,
  placement, wipe)` of the `BEHIND` placement (`backdrop.py:23–32`; the image array itself is not hashed, its serial is).
  G-6 gets the rows; a new input of `_render_lookdev` without a signature row fails G-6 (the build rule of §3.1 stays).
- **Resources:** `viewport/lookdev_stored.py` [P, new]: an RGBA8 colour and a `DEPTH_COMPONENT24` texture at
  framebuffer size (3 + 3 MiB at 1024×768, 7.9 + 7.9 MiB at 1080p), reallocated on a resize; texture units 13 / 14
  (free: the passes use 1–12, `lookdev_shaders.py:91–102`, `eye_pass.py:38–44` [V]). Owned by `LookdevPass`, deleted
  in `release()`; never created for the Worklight (Q4).
- **Feature check:** `stored_frame` joins `FeatureReport` - copy a depth texture from the default framebuffer and
  composite it without a GL error. Missing → no stored frame (today's behaviour) and no status line change.
- **Timer and Auto:** a composited tick is not timed (the room's timer brackets `_render_lookdev` only). Auto feeds on
  Interactive frames, which always render; nothing changes for it.
- **Capture („Bild speichern“, §7):** unchanged in Stage 1 - one extra render of the configuration in force.

### 15.3 Stage 2 — the linear accumulator [P] (with „In Ruhe verfeinern“)

- **Target:** one `GL_RGBA16F` texture + FBO at framebuffer size (6 / 15.8 MiB), constant-alpha blending
  (`acc = mix(acc, sample, 1 / (n + 1))`), cleared on n = 0. `GL_RGBA16` is not used (§15.1).
- **Per sample:** draw the frame (jittered, §15.4); copy it into an RGBA8 texture; add it **sRGB-decoded and with the
  tone curve undone** (`t / (1 − L(t))`, L the luminance of `LD_LUMA`, capped at 0.996); the composite applies the
  tone curve and the encode, and writes the depth of sample 0. With the diagnostic tone curve „clamp“ the inverse is
  not defined above 1: decode-only there.
- **Sample 0** is unjittered: the stored frame of Stage 1. Its depth serves the overlays for the whole refinement.
- **Camera jitter:** Halton(2, 3) sub-pixel offsets on the projection. **It is set on the stores' `camera_uniforms` for
  the sample's draw only and restored right after:** the GPU picker (`gpu_picker.py:172`) and the signature
  (`viewport.py:663`) read those uniforms [V], so a jitter left there would move a pick by a sub-pixel and change the
  signature every sample. The overlays build their own uniforms from the camera (`overlay_camera_uniforms`,
  `viewport.py:923`) and never see it.
- **Scheduler** (`RefineScheduler`, pure, beside `ActivityTracker`): a sample is due when `now − last ≥ clamp(sample_ms
  / D, 1 tick, 300 ms)`; `sample_ms` = the p50 of the last measured samples (the room's `GpuTimer`, tag Refine), `D` =
  0.25 [P, `PROVISIONAL`]. Other Refine ticks composite the current mean. The 50 ms ceiling (§4.2) stays and drops the
  jittered key first.
- **N and stop:** camera jitter only N = 8; with the whole jittered key N = 16 up to key size 0.45 and 32 above [P,
  `PROVISIONAL`; the 16-sample steps at size 1 are visible, reassessment §13]. At n = N: Converged, composite only.
- **Crossfade (F-R4):** `shown = mix(last interactive frame, tone(acc), min(1, n / F))`, F ≈ 0.2 s worth of samples;
  the last interactive frame is the Stage-1 stored colour (no extra texture).
- **Memory at 1024×768:** stored colour + depth 6, frame copy 3, accumulator 6, the key's sample map 4 = **19 MiB**
  (1080p: 43 MiB) of 155–361 MiB measured free [M-RPC].

### 15.4 Stage 3 — the whole jittered key [P] (idle tier „Maximal“)

**Revised by §15.12 (2026-12-01, after the eye / face lighting audit):** the frame-dict override below does not reach
the eye's key aliases, the iris table and the eye's map as written; §15.12 sets the requirements, the gates and the
order (AD-039 §26 first, then Stage 3). Where they differ, §15.12 wins.

- **Per sample** the frame dict (`lookdev_frame()`) is copied with the key's entries replaced: `u_ld_light_dir[0]` =
  the sample's direction on the key's cap (sin σ = size · sin 40°, Vogel spiral as the reference,
  `lookdev_optics.key_cap_directions` [P, the twin of `area_math.cap_directions`]); `u_ld_light_size[0]` = 0;
  `u_ld_light_color[0]` × 2 / (1 + cos σ). Skin and eyes read the same dict, so both follow. No shader source changes;
  every pin stays.
- **The map:** a dedicated 1024² `KeyShadow` rendered from the sample's direction at full resolution (key size 0); the
  room's own map stays cached (L-8, measured). S9 is off in these samples; fill and rim keep their analytic area terms.
- **The environment cube does not depend on the key** (0 prefilters on a key move, [M-C]); the per-sample change is
  CPU-side uniforms and one depth pass (≈ 2 ms [M-RPC]).
- **The highlight:** with size 0 per sample the key's highlight becomes the mean of point highlights over the disc -
  the area light's own highlight, not today's widened lobe (`ld_lobe`). Manu judges it on the `--spec` images (§15.8).

### 15.5 Capture at any time (§7, amended)

| State | „Bild speichern“ saves |
|---|---|
| Interactive / Settling | one render of the configuration in force (today) |
| Refine(n) / Converged, no backdrop photo behind | the current composite (the mean of n samples, crossfade included), read back - no extra render |
| Refine / Converged with a backdrop photo behind | one render of the idle configuration without the photo (AD-042 §7.4: the capture leaves the photo out, and the accumulated samples contain it); the status line says „ohne Verfeinerung“ [P] |

### 15.6 What is dropped from §6 [P]

- `ACCUM_JITTER` (rotated S1 / S9 taps) and its pin: the whole key needs no lookup change.
- §6.5 (i) S9 rotated and (ii) the map-only jittered key: both measured worse than the whole key.
- The RGBA8 accumulation fallback: RGBA16F holds on the reference card; without it, refinement is off with the status
  line of §6.6.
- R-4 (§14.6): no bubble.
- Maximal's 2048² map (§2.2) once Stage 3 exists: the sample maps are full resolution already [O: Q-LD3B-3].

### 15.7 Gates [P] (container; GL files in their own xvfb processes)

| # | Gate |
|---|---|
| S1-1 | composite == rendered frame: colour bit-identical, depth within 2 units of 2^-24 (llvmpipe; 0 on the reference PC), with and without the wire and the hover overlays |
| S1-2 | Converged and Settling with an unchanged signature: zero skin / eye / depth draws per tick (counters) |
| S1-3 | G-6 extended: every input of `_render_lookdev` - the backdrop's serial, corners, opacity, placement, wipe included - changes the signature; the next tick renders |
| S1-4 | no key (no quality manager) → no stored frame is created or used; the Worklight path creates nothing (Q4, E16 rows unchanged) |
| S1-5 | resize → reallocated, rendered; the feature check forced off → today's frame |
| S1-6 | GL state after a composite tick as found (I-4); every pin unchanged |
| S2-1 | the accumulator's mean of N jittered frames == the NumPy mean in linear light with the inverse tone (tolerance as the probe's tests) |
| S2-2 | after a sample, the stores' `camera_uniforms` are the unjittered ones: a pick and the signature during Refine equal those of Interactive |
| S2-3 | the scheduler: duty, interval bounds, the ceiling's drop order; a change in Refine returns to Interactive in the same tick |
| S3-1 | (revised: §15.12.3) the frame dict override: only the key's direction / size / colour change; the eye pass receives the same; the room's map renders 0 times during refinement |
| S3-2 | the image: the experiment's E-5 metric against REF on a container set (≤ S9's error) |

### 15.8 Open questions for Manu [O], with proposals

| # | Question | Proposal |
|---|---|---|
| Q-LD3B-1 | Accept this addendum and build Stage 1 (the stored frame) as the next slice? | **decided (Manu, 2026-12-01): yes, as proposed** |
| Q-LD3B-2 | Idle tiers: „Hoch“ in Ruhe = smoothing only (camera jitter, N = 8); „Maximal“ = smoothing + the whole jittered key + the 256-sample cube? | **decided: yes, as proposed** |
| Q-LD3B-3 | Drop Maximal's 2048² map once Stage 3 exists? | **decided: yes, as proposed** (16 MiB, the first-frame hitch) |
| Q-LD3B-4 | The highlight with the whole jittered key (§15.4): acceptable as the area light's highlight? | **`--spec` run 2026-12-01 [M-C]:** with the highlight on, JKF16 0.79 vs S9 2.30 against REF (24 / 24 sets); on Creature Skin* the key's highlight is weak and shows no visible difference ([figure](../research/lookdev_progressive_assets_2026-12-01/highlight_creature_skin_spec.png)). A clearly glossy material is not covered - judge it in the Stage-3 practical test |
| Q-LD3B-5 | Stored frame also for the Worklight (29–57 % GPU when still, reassessment §14.1)? | a separate decision outside LD-3 |

### 15.9 Stop points

1. **This addendum:** Manu's acceptance before any `src/` change - **done 2026-12-01.**
2. **After Stage 1** (built 2026-12-01, §15.10; gates green in the container; reference-PC run done, fan quiet -
   §15.10.4; **passed**): the gates S1-*, `probe.py --rows e1` on the reference PC (the plain „lookdev still“ row must fall
   to the „stored“ row's ≈ 1.4 % GPU), Manu's practical test (fan, a still close-up, overlays, „Bild speichern“).
3. **After Stage 2 and after Stage 3:** their gates, a reference-PC run of the sample cost, Manu's practical test.
   Stage 2 built 2026-12-01 (§15.11; gates S2-* green in the container); `probe.py --rows s2` on the reference PC
   **done 2026-12-05** (§15.11.5, every expectation met but one first-use hitch, fixed in §15.11.6); Manu's practical
   test (§15.11.5) open. Stage 3 built 2026-12-14 (§15.13; gates S3-1 … S3-4 green in the container); `probe.py --rows
   s2` on the reference PC **done 2026-12-15** (§15.13.4: every expectation met but the sample's cost, +8.8 / +4.7 ms
   instead of ≈ 2 ms; within budget); Manu's practical test (§15.13.4, Stage 2's folded in) open.

### 15.10 Implementation note — Stage 1 built (2026-12-01)

**Decision:** Manu, 2026-12-01: „Baue AD-040 §15.2 (Stufe 1, gespeichertes Standbild) … Umfang nur Stufe 1: Signatur um
das Hintergrundfoto erweitern, StoredFrame in viewport/lookdev_stored.py, Key über set_lookdev_config, Feature-Check
stored_frame, Gates S1-1 bis S1-6. Keine Shader-Änderung an bestehenden Programmen, alle Pins bleiben.“ Built on
`ba253ed`.

**Kurzfassung (Deutsch):**
- Steht der LookDev-Raum still (Frame-Signatur und Konfiguration unverändert), blendet er jetzt das gespeicherte Bild
  ein (Farbe + Tiefe) statt Haut, Augen, Schattenkarte und Hintergrundfoto neu zu zeichnen. Wire, Hover, Gizmo, HUD
  und Panels zeichnen weiter jedes Frame darüber und sitzen exakt wie vorher.
- Immer an, keine Einstellung, kein neuer Shader an bestehenden Programmen (ein neues, eigenes Einblend-Programm),
  alle Pins unverändert. Fehlt die Fähigkeit (Feature-Check), zeichnet der Raum wie bisher – ohne Statuszeile.
- Die Signatur kennt jetzt das Hintergrundfoto hinter dem Kopf (Serie, Ecken, Deckkraft, Platzierung, Wischlinie) und
  die Worklight-Werte der Referenzen ohne LookDraw (Licht, Glanz, Flat, Regionsfarben).
- Für dich zum Testen (§15.9 Punkt 2): Lüfter / GPU-Last bei stillem Close-up, Overlays (Wire an/aus im Stillstand,
  Hover), „Bild speichern“, Hintergrundfoto hinter dem Kopf ändern.

#### 15.10.1 What is built

| Layer | Built |
|---|---|
| `viewport/lookdev_stored.py` (new, GL) | `StoredFrame`: RGBA8 + `DEPTH_COMPONENT24` textures at the viewport rectangle's size (reallocated on a new size), `store(key, rect)` (`glCopyTexSubImage2D` from the read framebuffer, the probe's "copytex"), `holds(key, rect)`, `composite()` (one full-screen triangle: `texelFetch` colour + `gl_FragDepth`, depth test `GL_ALWAYS`, depth mask on, blend / cull / scissor off, in the rectangle it was taken from), `invalidate()`, `release()`; counters `stores` / `composites` / `allocations`; units 13 / 14; every call restores what it changes (I-4). `check()`: the feature check |
| `viewport/lookdev_features.py` | `FeatureReport.stored_frame` + `_stored_frame` (a 4×4 colour + depth copy from the default framebuffer composited into a scratch RGBA8 + DEPTH24 framebuffer: complete, no GL error; the default framebuffer is not written); `SILENT`: a missing `stored_frame` adds no status line |
| `viewport/lookdev_pass.py` | `stored_frame()` (created on first use when the feature is present), `stored` deleted in `release()` |
| `viewport/viewport.py` | `set_lookdev_config(..., key=None)` (`_lookdev_key`; None drops the stored frame); `lookdev_signature` + `_backdrop_signature()` (the photo behind: `(image_serial, corners, opacity, placement, wipe)`, None without a photo behind) + the Worklight draw's values `(light_rig, surface_finish, flat, region_tint)`; `_lookdev_stored()` (None without a key, in a capture's extra render, headless, without the feature); `_stored_frame_key(drawn)`; `_render_meshes`' LookDev branch: composite when the stored frame holds the key and the viewport rectangle, else render (timed as before) and store |
| `viewport/eye_pass.py` | `draws` (a counter for S1-2; no shader change) |
| `mirai/application.py` | `_quality_step` hands its signature: `set_lookdev_config(config, tag=..., key=signature)` |

Not touched: every shader source and pin (`lookdev_shaders.py`, the eye shaders), Core, the scene format, the capture
(„Bild speichern“: still one extra render, §15.2), Auto and the timer code, the Worklight path, `main.py`,
`config/keymap.json`.

#### 15.10.2 Where the build differs from §15.2, and why

| # | §15.2 | Built | Why |
|---|---|---|---|
| S-1 | the key = the app's signature for the tick | the app's key switches the stored frame on and names `size` and `quality`; at the draw the viewport **rebuilds** the signature from them and compares that (`_stored_frame_key`) | pyglet 2.1 schedules the redraw (`app.run`'s `_redraw_windows`) apart from `main.run`'s `_tick`: input can arrive between the tick that built the key and the draw (`on_draw` calls `Viewport.sync` again). Compared with the tick's key, the first orbit frame would composite the old image under overlays drawn at the new camera. Cost: one more signature per drawn frame (O(objects), no GL; the probe's „stored“ row measured exactly this path) |
| S-2 | key = signature + `RenderConfig` | + the drawn stores' polygon offset | the offset is no render input of the signature (the wire and an edge highlight switch it; the room must stay still) but it moves the depth the overlays test against: a stored frame taken without it would let the wire z-fight. A change takes the frame again (one render), the room stays Converged |
| S-3 | the backdrop's rows | also the Worklight draw's values (`light_rig`, `surface_finish`, `flat`, `region_tint`) | objects without a LookDraw (References, LD-D15) are drawn by the Worklight path inside `_render_lookdev`; with LD-3a a missing row only delayed the idle state, with the stored frame it would freeze an old image |
| S-4 | the build rule of §3.1 | `test_every_input_of_the_lookdev_step_has_a_signature_row` (AST): every `self.` name `_render_lookdev` and its backdrop slot read is listed with the row (or the reason) that covers it; a new one fails until it is added | makes the rule a test instead of a reminder |
| S-5 | the feature check composites "without a GL error" | it composites into a scratch framebuffer | the check may run in the middle of a frame (the first time an effect asks for the report); writing back into the default framebuffer could move a 4×4 corner's depth by the llvmpipe round trip |

Consequences checked, no change needed:
- **The idle ceiling (§4.2, L4)** now sees one timed idle frame per settle (the Refine frame; Converged composites), so
  its p50 over 5 frames spans 5 settles. That is what it should judge now: an idle frame over 50 ms costs once per
  settle, no longer every tick.
- **Settling** composites the last Interactive frame (same configuration); a lagging map (`shadow_updates` frozen /
  every 2nd) still renders once in the first Settling frame, because the configuration changes there (G-9 unchanged).
- **Auto** feeds on Interactive frames; a held-but-unchanged Interactive tick (a slow drag) composites and is not timed.
- **The capture** renders its extra frame without the stored frame and leaves it as it is (G-11 unchanged).

#### 15.10.3 Tests (container, llvmpipe, 2026-12-01)

| Gate | Test (`tests/test_gl_lookdev_stored.py` unless named) |
|---|---|
| S1-1 | `test_the_composite_is_the_rendered_frame[none / wire / hover / wire+hover]` (the head in the room, Converged): colour **0/255**, depth **2.0 units** of 2^-24 (llvmpipe; ≤ 2 allowed); `test_the_overlays_meet_the_composited_depth_after_the_wire_switches`, `test_a_polygon_offset_change_takes_the_stored_frame_again` (S-2); `test_gl_lookdev_quality.py`'s G-1 (Converged composited = the AD-039 frame, bit-identical) |
| S1-2 | `test_a_still_frame_draws_no_skin_eye_or_depth` (skin with shadow + cube, an eye, the photo behind: 0 skin / eye / map / cube / photo draws, 1 composite per frame); `test_settling_and_converged_composite_in_the_room[refine-off / refine-maximal]` (Settling and Converged composite; Maximal's Refine renders once) |
| S1-3 | G-6 extended (`test_gl_lookdev_quality.py`): the photo behind, its serial, corners, opacity, wipe and placement each change the signature, the gate alone, the passepartout and a photo in front do not; the Worklight rig, finish, flat and region tint change it; `test_a_backdrop_change_renders_the_next_frame`; `test_a_change_after_the_tick_renders_the_draw` (S-1); `test_every_input_of_the_lookdev_step_has_a_signature_row` (S-4) |
| S1-4 | `test_without_a_key_no_stored_frame_is_created_or_used`; `test_the_worklight_and_a_closed_room_create_and_use_no_stored_frame` (G-13 unchanged) |
| S1-5 | `test_a_resize_reallocates_and_renders` (smaller, offset, back: stored again, reallocated on a new size, the composite in an offset rectangle = its render); `test_without_the_feature_the_room_draws_every_frame_without_a_status_line`; `test_the_feature_check_passes_and_leaves_the_framebuffer_and_state` |
| S1-6 | `test_a_composite_leaves_the_gl_state_as_found` (program, VAO, framebuffers, viewport, depth / blend / scissor, units 0–7 and 13 / 14); every pin: `test_lookdev_shaders.py`, `test_gl_eye_pass.py` |

Runs:

| Command | Result |
|---|---|
| `xvfb-run -a python -m pytest tests/test_gl_lookdev_stored.py -q` | 18 passed |
| `xvfb-run -a python -m pytest tests/test_gl_lookdev_quality.py -q` | 20 passed (G-6 extended; the timer-skip test now orbits first: a still frame composites and is not timed) |
| `xvfb-run -a python -m pytest tests/test_gl_lookdev_shadow.py -q` / `…pass` / `…cube` / `…regions` / `…maps` / `…parity`, `tests/test_gl_likeness_backdrop.py` | 47 / 13 / 13 / 9 / 9 / 9, 9 passed |
| `xvfb-run -a python -m pytest tests/test_gl_eye_pass.py -q`, `python -m pytest tests/test_lookdev_shaders.py -q` | 135 / 19 passed (every pin unchanged) |
| `python -m pytest tests/test_lookdev_quality.py tests/test_lookdev_room.py tests/test_gui_lookdev_model.py tests/test_lookdev_optics.py tests/test_live_texture.py tests/test_lookdev_session.py tests/test_lookdev_persistence.py tests/test_room_rule.py tests/test_lookdev_shaders.py -q` | 204 passed |
| `python -m pytest experiments/lookdev_progressive/tests experiments/drag_cost/tests/test_probe_lookdev_room.py -q`; with xvfb `experiments/lookdev_progressive/tests` | 38 passed, 11 skipped (GL without display); 39 passed |
| `xvfb-run -a python -m pytest tests -q --ignore=tests/test_gl_eye_pass.py` | 8,531 passed, 8 skipped; 3 failed - the 3 pre-existing failures of §14.3 (`test_box_paint_and_lasso_select_and_esc_cancels_a_box` and its purity twin, `test_probe_menu_wiring`), failing identically on `ba253ed` |

**Container probe (function check, no valid times):** `xvfb-run -a python experiments/lookdev_progressive/probe.py
--quick --rows e1,e2` - the plain „lookdev still“ row now composites (main work 8.1 % vs the „stored“ row's 8.6 %;
llvmpipe GPU/frame 0.90 vs 0.50 ms); E-2 checks colour 0/255, depth 2.0 units, the wire 0/255; `glGetError` 0.

#### 15.10.4 Reference-PC run and practical test (§15.9 point 2)

**Reference-PC run done (Manu, 2026-12-01; `lookdev_stage1.txt`, source `505e02a6a6`, Gollum_Head_05, SubD 1,
1024×768, GeForce 9800 GTX+, Q9550) [M-RPC]:**

| Row (8 s each) | framed: GPU/frame · GPU busy · process CPU | close: GPU/frame · GPU busy · process CPU |
|---|---|---|
| modelling still (room closed) | 5.28 ms · 31.0 % · 59.9 % | 9.82 ms · 56.6 % · 39.8 % |
| lookdev orbit (interactive) | 8.89 ms · 52.2 % · 52.8 % | 21.67 ms · 98.5 % · 54.1 % (45.6 ticks/s) |
| **lookdev still** (production, Converged) | **0.24 ms · 1.4 % · 11.5 %** | **0.26 ms · 1.5 % · 12.3 %** |
| lookdev still maximal | 0.24 ms · 1.4 % · 10.5 % | 0.26 ms · 1.5 % · 12.3 % |
| lookdev still stored (the probe's own) | 0.23 ms · 1.3 % · 9.2 % | 0.25 ms · 1.5 % · 11.7 % |

- **Stop-point criterion met:** the plain „lookdev still“ row fell to the „stored“ row - GPU busy from 38 / 86 %
  (§15.1, before Stage 1) to 1.4 / 1.5 %, process CPU from 56 / 47 % to 11.5 / 12.3 %; every row 58.8 ticks/s
  (p50 17.0 ms), `glGetError` 0. Maximal's idle image costs the same as Hoch's once stored.
- A still LookDev room now costs less than the still Worklight (31 / 57 % GPU busy; Q-LD3B-5 stays a separate
  decision).
- **Manu, 2026-12-01:** „Lüfter dreht jetzt nur noch bei Interaktionen hoch, im Stillstand ist es Ruhe jetzt.“ The
  practical-test points below beyond the fan were not reported separately; Manu chose to continue with Stage 2 in a
  fresh session.

Command (repeatable):

NVIDIA „Maximale Leistung bevorzugen“, repository root, `.venv312`:

```
python experiments\lookdev_progressive\probe.py --rows e1 | Tee-Object -FilePath lookdev_stage1.txt
```

Expected (met, above): the plain „lookdev still“ (framed and close) falls from 38 / 86 % GPU busy to about the „stored“
row's 1.3–1.4 %, process CPU from 56 / 47 % to about 13–14 %. Since Stage 1 the E-2 „frame“ row measures the production
composite too (the room's key is set by the probe's ticks); E-2 is not needed for this stop point.

Practical test (`scenes/Gollum_Head_05.mirai.json`, about 10 minutes): LookDev, Dramatic, SubD 1, „Weicher Schatten“ an.
1. **Stillstand nah am Gesicht:** Lüfter / GPU-Last (Task-Manager) gegen gestern; das Bild ist unverändert.
2. **Overlays:** im Stillstand Wire an / aus, über Kanten hovern, ein Objekt anklicken - alles sitzt wie vorher auf
   dem Kopf, kein Flackern, kein „gestricheltes“ Wire.
3. **Bewegen:** orbitieren, Kiefer- oder Morph-Drag, Material-Slider - jede Änderung sofort, kein altes Bild.
4. **Hintergrundfoto hinter dem Kopf** (Likeness): Deckkraft, Wischlinie, Foto wechseln - sofort sichtbar.
5. **„Bild speichern“** im Stillstand: das gespeicherte Bild ist das gezeigte.
6. **Fenster verkleinern / vergrößern** im Stillstand: kein verzerrtes oder schwarzes Bild.

### 15.11 Implementation note — Stage 2 built (2026-12-01)

**Decision:** Manu, 2026-12-01: „AD-040 Stufe 2“ (after Stage 1's stop point: „Lüfter dreht jetzt nur noch bei
Interaktionen hoch, im Stillstand ist es Ruhe jetzt. Würde dann Stufe 2 in einer frischen session angehen“). Scope:
§15.3 with the camera jitter alone; the whole jittered key (§15.4) is Stage 3. Built on `998f69f`.

**Kurzfassung (Deutsch):**
- Mit „In Ruhe verfeinern“ rechnet der Raum in Ruhe jetzt **8 Proben mit Kamera-Versatz** (Halton, Probe 0 ohne
  Versatz) und mittelt sie in einem RGBA16F-Puffer **im linearen Licht, mit rückgängig gemachter Tonkurve**. Das ist
  echte Kantenglättung; mit „Maximal“ kommen S9, die 2048²-Karte und der 256-Sample-Cube dazu (der wandernde Key folgt
  in Stufe 3).
- **Lastbudget:** eine Probe nur, wenn sie fällig ist - etwa ein Viertel der GPU-Zeit (gemessene Probenzeit / 0.25,
  mindestens ein Tick, höchstens 300 ms Abstand). Dazwischen wird der bisherige Mittelwert eingeblendet. Nach 8
  Proben: „Fertig“, nur noch Einblenden (wie Stufe 1).
- **Überblendung 0.2 s** (F-R4) vom zuletzt gezeigten Arbeitsbild zum Mittelwert. Overlays (Wire, Hover, Gizmo)
  sitzen auf der Tiefe der unverschobenen Probe 0. Hover über Kanten startet die Verfeinerung nicht neu (nur die Tiefe
  wird einmal neu genommen).
- **Statuszeile:** „Ruhe – Hoch · Verfeinern 3/8“, „Ruhe – Hoch · Fertig – 8 Samples, 0.6 s“; ohne die Fähigkeit:
  „… · Verfeinern aus – Akkumulation nicht verfügbar“ (dann wie bisher LD-3a).
- **„Bild speichern“** in Ruhe speichert das gezeigte gemittelte Bild ohne neue Rechnung („Ruhe (Hoch, verfeinert
  8/8)“ oder „Verfeinerung 3/8“); mit einem Hintergrundfoto hinter dem Kopf einmal neu gerechnet ohne Foto („ohne
  Verfeinerung“).
- Keine Änderung an bestehenden Shadern, alle Pins unverändert. „In Ruhe verfeinern“ aus = genau wie vorher.
- Für dich zum Testen (§15.11.5): Kanten im Stillstand (glatt nach ~0.5 s), Überblendung, Hover, Orbit mitten in der
  Verfeinerung, „Bild speichern“, Lüfter.

#### 15.11.1 What is built

| Layer | Built |
|---|---|
| `viewport/lookdev_quality.py` | `REFINE_SAMPLES` 8, `REFINE_DUTY` 0.25, `REFINE_MAX_INTERVAL_S` 0.3, `CROSSFADE_S` 0.2 (all `PROVISIONAL`); `resolve`: the idle configuration with refinement has `samples = 8, jitter = True` when `accumulation_available(features)` (`accum_rgba16f` and `stored_frame`), else LD-3a's (one sample); `ActivityTracker.step(..., done)`: n follows the viewport's accumulated samples; `RefineScheduler`; `sample_offset` (sample 0 unjittered, then Halton(2, 3) centred), `jitter_projection`, `crossfade`; `status_line(..., progress, accumulation)` |
| `viewport/lookdev_accum.py` (new, GL) | `Accumulator`: RGBA16F target + FBO and an RGBA8 frame copy at the viewport rectangle's size; `start(key, rect)`, `add(untone)` (copy, sRGB decode, tone undone, constant-alpha blend 1 / (n + 1); sample 0 written unblended), `composite(stored, fade, untone)` (tone + encode, `mix` from the stored colour by `fade`, `gl_FragDepth` from the stored depth), `read()`; `depth_key`; counters `adds` / `composites` / `allocations`; units 13 / 14 / 15; I-4 by `_AccState` (`lookdev_stored._SavedState` + unit 15 + blend function / colour). `check()`: the `accum_rgba16f` feature |
| `viewport/lookdev_stored.py` | `_SavedState.UNITS`; `store(..., colour=False)`: the depth alone (sample 0's) over a frame of the same rectangle |
| `viewport/lookdev_features.py` | `FeatureReport.accum_rgba16f` (silent: the block's status line names it, only with refinement on) |
| `viewport/lookdev_pass.py` | `accumulator()`, `accum` deleted in `release()` |
| `viewport/gl_render_store.py` | `swap_uniform(name, data)`: a draw-time replacement of a uniform's CPU content, no upload counted, no revision |
| `viewport/viewport.py` | `set_lookdev_config(..., sample, fade)`; `lookdev_samples()`; `_lookdev_accum()`, `_jittered(offset, rect)` (every drawn store's projection for one draw, restored), `_refine_step`, `_timed_lookdev`, `_take_depth`; `_capture_refined()` and `capture_refined` (§15.5) |
| `mirai/application.py`, `controllers/lookdev_room.py` | `_quality_step`: the Refine times feed the scheduler (and the ceiling), the tracker counts `lookdev_samples()`, the due flag and the crossfade go with the configuration; `refine_clock` / `refine_took`; `lookdev_quality_status` with the progress; `_capture_state_text` with the refinement |
| `experiments/lookdev_progressive/probe.py` | row `s2` (not in the default run): the production refinement per idle tier and view - time to Converged, samples, the room's GPU ms per sample, the tick while refining, the samples' GPU share, the converged room's GPU busy |

Not touched: every shader source and pin (the accumulator's two programs are new and separate, like Stage 1's
composite), Core, the scene format, `main.py`, `config/keymap.json`, the Worklight path, Auto.

#### 15.11.2 Where the build differs from §15.3, and why

| # | §15.3 | Built | Why |
|---|---|---|---|
| T-1 | crossfade `min(1, n / F)`, F ≈ 0.2 s worth of samples | by time: `crossfade(seconds since the first Refine tick)`, 0 → 1 over `CROSSFADE_S` 0.2 s | the scheduler spaces the samples by their cost (one per tick on a fast card, one per 300 ms on a slow one): a sample count is no fixed time, F-R4 names 0.2 s. The first Refine frame is still the working frame |
| T-2 | sample 0 = the stored frame of Stage 1 | sample 0 is rendered unjittered with the idle configuration (it differs from the working one when refinement is on: S9, Maximal); its **depth** replaces the stored frame's, the stored **colour** (the last frame shown) stays as the crossfade's start. A stored frame of another rectangle: both are taken | as §15.3 intends (no extra texture), made concrete: the working frame and the idle sample 0 are different images |
| T-3 | the tracker's n = refine frames | n = the samples in the viewport's mean (`lookdev_samples()`) from the second Refine tick on; the entering tick counts 0; Converged → Refine when the draw started the mean again | the draw is not the tick (S-1): the viewport decides at the draw whether its mean still holds the key |
| T-4 | — | the mean's key is the signature + configuration; the stores' polygon offsets (S-2) are the **depth's** key: a change (the wire, a hover's edge highlight) renders once unjittered for the depth and keeps the mean | otherwise every hover over an edge in Ruhe restarts eight samples, shown as a short return to the aliased frame |
| T-5 | jitter "set on the stores' `camera_uniforms` for the sample's draw only" | `GLRenderStore.swap_uniform` on every drawn store (edit mesh, surface, entries, entry surfaces), restored in a `finally` | as written; `swap_uniform` counts no upload and moves no revision, so the stats and the signature never see it. The background and the backdrop photo are screen-space and not jittered (the photo is in every sample unchanged) |
| T-6 | `sample_ms` = the p50 of measured samples | the room's timer brackets the sample's `_render_lookdev`, not the copy + add (≈ 1.1 ms [M-RPC, §15.1]) | the timer's place is unchanged (§4.1); the duty is about the render, which is what grows. The composite ticks between are not timed (as in Stage 1) |
| T-7 | the ceiling drops the jittered key first | the drop order is unchanged (S9 → 2048² map) | the jittered key is Stage 3. The ceiling now judges sample frames (p50 over 5 samples) |
| T-8 | `accum_rgba16f`: rendered and sampled in two successive frames | one call: complete, a sample written and blended, composited into a scratch framebuffer, no GL error | a feature check runs once inside a frame; the reference PC's E-3 ran 600 such frames with 0 errors (§15.1) |
| T-9 | — | `accumulation_available` needs `stored_frame` too | sample 0's depth and the crossfade's start live in the stored frame |
| T-10 | status „Verfeinern 24/64“ / „Fertig – 64 Samples, 1.6 s“; capture „verfeinert (64/64)“ | „Ruhe – Hoch · Verfeinern 3/8“ / „Ruhe – Hoch · Fertig – 8 Samples, 0.6 s“; capture „Ruhe (Hoch, verfeinert 8/8)“, „Ruhe (Hoch, Verfeinerung 3/8)“, „Ruhe (Hoch, ohne Verfeinerung)“ | the LD-3a strings kept their front part (the tier) |

Maximal in Stage 2 is LD-3a's Maximal (S9, 2048² map, 256-sample cube) plus the camera jitter, N = 8. Stage 3 brings
the whole jittered key, N = 16 / 32 and Q-LD3B-3 (no 2048² map).

Memory at 1024×768: the accumulator 6 MiB + its frame copy 3 MiB, beside Stage 1's 6 MiB (1080p: 15.8 + 7.9 + 15.8 MiB).

#### 15.11.3 Tests (container, llvmpipe, 2026-12-01)

| Gate | Test (`tests/test_gl_lookdev_accum.py` unless named) |
|---|---|
| S2-1 | `test_the_accumulator_holds_the_mean_in_linear_light[reinhard / clamp]` (8 random 8-bit frames incl. white and black: the RGBA16F mean = the NumPy mean decoded with the tone undone, within 5e-3 of the value as the probe's tests; the composite ≤ 1 level, fade 0 = the stored colour, fade 0.5 the mix, the depth the stored one); `test_the_converged_mean_is_the_mean_of_the_jittered_frames` (the G-6 scene, every effect and the eye: 8 samples, then composites only; the colour = the NumPy mean of the same 8 jittered frames ≤ 1 level, the depth = the unjittered frame's ≤ 2 units, the samples differ); `test_without_jitter_the_mean_is_the_frame` (the round trip ≤ 1 level) |
| S2-2 | `test_the_jitter_reaches_the_sample_draw_and_nothing_else` (during the draw the passes read the jittered projection, sample 0 the plain one; after it every store's `camera_uniforms` - what `gpu_picker.py:172` reads - and the signature are the ones before) |
| S2-3 | `test_lookdev_quality.py::test_the_scheduler_spaces_the_samples_by_their_measured_cost` (interval bounds, restart / reset, the duty ≈ 25 % over 600 ticks); `test_a_change_in_refine_draws_the_working_frame_in_the_same_tick`; `test_a_draw_whose_key_changed_since_the_tick_starts_the_mean_again` (and a resize reallocates); the ceiling's order: `test_lookdev_quality.py::test_the_ceiling_drops_s9_then_the_large_map` (unchanged) |
| own | `test_a_polygon_offset_change_keeps_the_mean_and_takes_the_depth_again` (T-4); `test_the_room_counts_the_samples_and_names_the_progress` (T-1, T-3); `test_the_capture_saves_the_mean_the_room_shows` and `test_with_a_photo_behind_the_capture_renders_without_refinement` (§15.5); `test_without_accumulation_refinement_is_the_ld3a_idle_frame_with_a_status`, `test_the_feature_check_passes_and_leaves_the_framebuffer_and_state` (§6.6); `test_a_refine_step_leaves_the_gl_state_as_found` (I-4: a composite step as found, a sample step as a rendered frame leaves it); `test_the_worklight_and_a_closed_room_create_no_accumulator` (Q4); pure: `test_only_the_idle_configuration_with_refinement_accumulates`, `test_the_tracker_counts_the_accumulated_samples`, `test_the_sample_offsets_and_the_jittered_projection`, `test_the_crossfade_and_the_progress_in_the_status_line` |

Changed by Stage 2 (the behaviour they pinned changed): `test_lookdev_quality.py::test_resolve_never_draws_an_effect_
that_is_not_allowed` (samples / jitter only in the idle configuration with refinement); `test_gl_lookdev_quality.py::
test_with_refinement_s9_appears_after_the_wait_and_leaves_on_a_change` (the first Refine frame is the working frame, the
crossfade; Converged after 8 samples), `…the_capture_saves_what_the_room_shows_in_each_state` and
`…save_lookdev_image_names_the_state` (the capture text names the refinement); `test_gl_lookdev_stored.py::
test_settling_and_converged_composite_in_the_room[refine-maximal]` (8 samples, the frames between composite).

Runs: see §15.11.4.

#### 15.11.4 Runs

| Command | Result |
|---|---|
| `xvfb-run -a python -m pytest tests/test_gl_lookdev_accum.py -q` | 15 passed |
| `xvfb-run -a python -m pytest tests/test_gl_lookdev_stored.py -q` / `…quality` | 18 / 20 passed |
| `xvfb-run -a python -m pytest tests/test_gl_lookdev_shadow.py -q` / `…pass` / `…cube` / `…regions` / `…maps` / `…parity`, `tests/test_gl_likeness_backdrop.py` | 47 / 13 / 13 / 9 / 9 / 9, 9 passed |
| `xvfb-run -a python -m pytest tests/test_gl_eye_pass.py -q`, `tests/test_lookdev_shaders.py` (in the set below) | 135 passed; every pin unchanged |
| `python -m pytest tests/test_lookdev_quality.py tests/test_lookdev_room.py tests/test_gui_lookdev_model.py tests/test_lookdev_optics.py tests/test_live_texture.py tests/test_lookdev_session.py tests/test_lookdev_persistence.py tests/test_room_rule.py tests/test_lookdev_shaders.py -q` | 211 passed (before the 7 new pure tests: 44 in `test_lookdev_quality.py` now) |
| `python -m pytest experiments/lookdev_progressive/tests experiments/drag_cost/tests/test_probe_lookdev_room.py -q`; with xvfb `experiments/lookdev_progressive/tests` | 38 passed, 11 skipped; 39 passed (+1 `s2` args test) |
| `xvfb-run -a python -m pytest tests -q --ignore=tests/test_gl_eye_pass.py` | 8,553 passed, 8 skipped, 1 failed - `test_gl_lookdev_stored.py::test_every_input_of_the_lookdev_step_has_a_signature_row`, an artefact: `viewport.py` was edited during the 16-minute run and the test's `inspect.getsource` read the new file against the old module's line numbers; the file alone on the committed state: 18 passed. The three failures of §14.3 are gone (fixed in `ae3c985`) |

**Container probe (function check, no valid times):** `xvfb-run -a python experiments/lookdev_progressive/probe.py
--quick --rows e1,e2,s2` - S-2 Hoch and Maximal converge with 8 samples („Fertig – 8 Samples“), E-2's checks colour
0/255, depth 2.0 units, wire 0/255, `glGetError` 0 at the end.

#### 15.11.5 Reference-PC run and practical test (§15.9 point 3)

**Reference-PC run done (Manu, 2026-12-05; `probe.py --rows s2`, source `356c6340d9` = Stage 2 as built, on `main`;
Gollum_Head_05, SubD 1, 1024×768, GeForce 9800 GTX+, Q9550, vsync on) [M-RPC]:**

| Row (8 s of cycles) | cycles (not converged) | step → Converged p50 | samples | GPU / sample p50 | tick while refining p50 · max | samples' GPU share | converged GPU busy |
|---|---|---|---|---|---|---|---|
| Hoch, framed | 12 (0) | 701 ms | 8 | 10.35 ms | 17.0 · **405.3** ms | 12.4 % | 1.5 % |
| Hoch, close | 8 (0) | 1054 ms | 8 | 24.42 ms | 17.0 · 42.0 ms | 19.1 % | 1.7 % |
| Maximal, framed | 12 (0) | 697 ms | 8 | 10.50 ms | 17.0 · 17.1 ms | 12.1 % | 1.6 % |
| Maximal, close | 8 (0) | 1054 ms | 8 | 24.32 ms | 17.0 · 42.8 ms | 18.8 % | 1.7 % |

`glGetError` 0; VRAM free 305 → 216 MiB over the run (the 2048² map, the 256-sample cube, the stored frame and the
accumulator of the whole session).

- **Every refinement converges with 8 samples.** The time from the camera step includes the 0.3 s wait: the refinement
  itself takes ≈ 0.4 s framed and ≈ 0.75 s close. The scheduler works as designed: 10.35 ms / 0.25 = 41 ms → a sample
  every 3rd tick (≈ 21 % of the GPU while refining), 24.4 ms / 0.25 = 98 ms → every 6th tick (≈ 24 %). The share in
  the table is over the whole cycle from the step (wait included), hence 12–19 %.
- **Input latency:** the tick stays at 17.0 ms (p50, 60 Hz) while refining; the longest close-up tick is 42–43 ms
  (one 24 ms sample plus the frame) - within the 50 ms ceiling (§4.2). Framed Maximal never exceeds one tick.
- **One outlier:** 405 ms once in the first row - the first refinement of the process compiled the accumulator's two
  programs on its first sample (they were compiled lazily). Fixed in §15.11.6: they compile on the room's entry.
- **Converged = Stage 1's still image:** 1.5–1.7 % GPU busy (Stage 1: 1.4 / 1.5 %). Hoch and Maximal cost the same
  per sample: the 2048² map and the 256-sample cube are rendered once and stay cached; S9 is in both idle tiers.
- **Status line:** „Ruhe – Hoch · Fertig – 8 Samples, 1.1 s“ in the first row while its refinements took ≈ 0.4 s: the
  time counts from the first Refine tick and keeps counting when the mean starts again inside Ruhe (Converged →
  Refine, T-3). Something restarted the last mean of that row once (not seen in the other rows; not determinable from
  the output). It changes no pixel; watch for it in the practical test (the status time much longer than the visible
  smoothing).

Command (repeatable):

NVIDIA „Maximale Leistung bevorzugen“, repository root, `.venv312`:

```
python experiments\lookdev_progressive\probe.py --rows s2 | Tee-Object -FilePath lookdev_stage2.txt
```

About 1 minute (8 s of cycles per idle tier and view, SubD 1). Expected (met, above, except the first-use hitch): „to Converged“ well under 1 s in the framed
view (8 samples at 25 % duty: 8 × sample ms / 0.25, at least 8 ticks), the tick while refining at most ≈ one sample
(≤ 50 ms), the samples' GPU share ≈ 25 %, the converged room's GPU busy ≈ 1.5 % as Stage 1.

Practical test (`scenes/Gollum_Head_05.mirai.json`, about 10 minutes): LookDev, Dramatic, SubD 1, „Weicher Schatten“ an,
„In Ruhe verfeinern“ an.
1. **Kanten im Stillstand:** Silhouette, Lidkanten, Zähne - nach etwa einer halben Sekunde glatt; die Statuszeile
   zeigt „Verfeinern n/8“, dann „Fertig – 8 Samples, … s“.
2. **Übergang:** vom Arbeitsbild zum verfeinerten Bild weich (0.2 s), kein Springen, kein Flackern.
3. **Overlays in Ruhe:** Wire an / aus, über Kanten hovern - Wire und Hover sitzen wie vorher, das Bild bleibt glatt.
4. **Bewegen mitten in der Verfeinerung:** orbitieren, Morph- oder Kiefer-Drag - sofort das Arbeitsbild, kein
   Nachziehen, kein Geisterbild.
5. **Ruhe-Qualität Maximal:** S9 und Kantenglättung zusammen; Lüfter / GPU-Last nach „Fertig“ wie nach Stufe 1.
6. **„Bild speichern“** in Ruhe: das gespeicherte Bild ist das gezeigte (Statuszeile „verfeinert 8/8“).

### 15.12 Addendum — Stage 3 after the eye audit: one sampled light for skin and eye (2026-12-01)

**Decisions (Manu, 2026-12-01):** „AD-040 Stage 3 — Do not implement yet. Stage 3 should follow only after A1 is
implemented and visually accepted. Before Stage 3 implementation, retain the proposed `key_sample_frame()` approach“,
with the requirements of §15.12.2; „The previous E-5 image comparison used `eyes=False` … Please correct this before
treating E-5 as evidence for Stage 3“ (§15.12.4); „Do not decide Q-LD3B-6 or Q-LD3B-7 yet. First collect actual
results with visible eyes, especially with glossy eye materials. Do not introduce extra eye-look changes just to make
the numerical comparison pass.“

**Kurzfassung (Deutsch):** Stufe 3 kommt erst nach AD-039 §26 (A1) und deinem Praxistest dazu. Der wandernde Key muss
für Haut **und** Auge dasselbe Licht sein: Das Auge liest den Key zusätzlich über eigene Namen (`u_key_dir`,
`u_key_color`, `u_ld_key_up/right`) und eine gebackene Iris-Tabelle - §15.4 hätte nur die gemeinsamen Namen ersetzt.
Und die Messung E-5, auf der §15.4 beruht, lief ohne Augen; sie wird mit sichtbaren Augen wiederholt, bevor sie als
Beleg gilt.

#### 15.12.1 What the audit found [V] (state `111b7f9`)

- The eye reads the key through the shared `u_ld_light_dir/color/size[0]` (`lit`, the sclera's GGX, `ld_key_vis`) **and**
  through aliases that `lookdev_optics.frame_uniforms` copies once per frame from the key (`lookdev_optics.py:927-940`):
  `u_key_dir`, `u_key_color` (the iris's key, the cornea's and the film's key reflection) and the key's area frame
  `u_ld_key_up` / `u_ld_key_right` (the film's soft highlight).
- The iris's key table is cached per eye; its cache key holds `u_key_local`, derived per draw from `u_key_dir`
  (`eye_pass.iris_uniforms`) - it follows a key only when `u_key_dir` does. Since AD-039 §26 the cache key also holds
  the key's disc (`u_key_cap`, from `u_ld_light_size[0]`).
- `Viewport.lookdev_frame()` returns the cached dict; its light entries are lists. A shallow copy with an item
  assignment writes into the cache.
- The eye pass receives the room's map as `eye_shadow` (`viewport.py` `_render_lookdev`); a sample map must reach it too.
- §15.4 as written would therefore move the skin's key, the sclera's diffuse and highlight and the eye's shadow lookup,
  but leave the iris's key, the cornea and the film on the central key, with the unscaled colour (2 / (1 + cos σ): +13 %
  at size 1) and the table of the central key.
- E-5 (`experiments/lookdev_progressive/images.py`) ran with `eyes=False` (its docstring: „eyes hidden“): no eye was
  ever in the evidence for §15.4 / Q-LD3B-4.

#### 15.12.2 Requirements for the build [P, accepted]

1. **One helper** `lookdev_optics.key_sample_frame(frame, direction, colour_scale, size)` returns a **new** dict with new
   lists; it never mutates `lookdev_frame()`'s dict or its nested lists.
2. Every key entry describes the same sampled light: `u_ld_light_dir[0]`, `u_ld_light_color[0]`, `u_ld_light_size[0]`,
   `u_key_dir`, `u_key_color` (the same scaled colour as `u_ld_light_color[0]`), `u_ld_key_up` / `u_ld_key_right`
   (`key_frame(direction)`). `frame_uniforms` builds its key entries through the same helper, so the two sets of names
   cannot diverge.
3. Fill, rim, the studio, SH9, exposure and tone stay exactly as in the frame.
4. Skin and eye pass receive the same sampled dict and the same per-sample map (the sample's `KeyShadow`, with the eye
   casters of AD-039 §25).
5. The iris's table corresponds to the current sample's direction (it follows `u_key_dir`; with the sample's size 0 it is
   the plain bake) - never the central key's.
6. After the refinement the interactive frame is the one of before: the cached dict unchanged, the next interactive
   frame's iris table the central key's again.
7. No eye-look value is changed to make a comparison pass (Q-LD3B-6 / 7 stay open until §15.12.4's results).
8. Order: AD-039 §26 (A1) built and visually accepted first; Stage 3 itself then needs no shader change (every pin
   stays); A1's pins are its own.

#### 15.12.3 Gates (replace S3-1, add S3-3 / S3-4) [P]

| # | Gate |
|---|---|
| S3-1 | `key_sample_frame`: exactly the seven key entries change, each equal to `frame_uniforms` of a studio whose key points along the sample (colour scaled); fill, rim, studio unchanged; the cached frame's dict and lists identical before and after a refinement; the room's map renders 0 times during refinement |
| S3-3 | **single-sample parity:** one Stage-3 sample equals the interactive render of the same studio with the key turned to the sample's direction, size 0 and the scaled intensity - skin and eyes, pixel for pixel (llvmpipe), for three sample positions (centre, rim of the disc, diagonal) |
| S3-4 | the iris table after each sample equals `eye_optics.iris_light_table` for the sample's direction (half floats), never the previous sample's; after the return to Interactive it is the central key's table (or §26's disc mean with „Weiches Licht“) |
| S3-2 | the E-5 metric with visible eyes (§15.12.4) against REF; skin ≤ S9's error |

#### 15.12.4 E-5 corrected: with the eyes (before Stage 3 counts as evidenced)

- `experiments/lookdev_progressive/images.py`: the eyes shown (`set_effects(app, eyes=True, ...)`, „Augen-Schatten“ on),
  the REF the 32 hard keys with **every** key entry moved per key (the §15.12.2 helper, so the REF itself is coherent).
- Two material sets: Creature Skin* (as before) and a **glossy eye set** (the eye look with its wet film and the
  cornea's own highlight as saved; a glossy sclera roughness of the existing look values) - no new eye-look values.
- Evaluated per region with masks: skin, sclera, iris, cornea (the reflection), tear-film highlights - each region's
  mean error and its p99 against REF, JKF16 / JKF32 against S9 and against the interactive frame.
- Q-LD3B-6 (the eye look's soft highlight per sample) and Q-LD3B-7 (a per-sample „cell size“ instead of 0 against
  glints on the glossy eye) are decided on these results, not before.

**Run (container, 2026-12-14) [M-C]:** `images.py` now runs this by default (`--no-eyes` keeps the earlier run); the
in-process eye patches and the region masks are `experiments/lookdev_progressive/eyes.py`. Gollum_Head_08, the eye look
as saved (wet film 0.34, sclera roughness 0.112, soft highlight 0.45), Creature Skin*, views manu / face / framed, key
sizes 0.25 / 0.45 / 1 (9 sets), highlight on, the key turned through the studio (every key entry, the eye's map and the
iris table follow one light; asserted per sample). Mean over the 9 sets, error against REF (luminance /255, mean):

| | skin | sclera | iris | cornea reflex | tear-film highlight |
|---|---:|---:|---:|---:|---:|
| P | 3.83 | 4.23 | 3.77 | 67.0 | 13.0 |
| S9 | 2.60 | 3.94 | 2.29 | 67.0 | 12.5 |
| JKF16 (-inv 0.74 skin) | 0.73 | 1.20 | 1.09 | 25.4 | 10.3 |
| JKF16 cell size (Q-LD3B-7) | 0.93 | 0.92 | 1.11 | 25.3 | 9.3 |
| JKF16, eye's soft highlight on the central key (Q-LD3B-6) | 0.73 | 1.17 | 0.71 | 66.6 | 12.5 |

- S3-2's skin condition holds: JKF16 below S9 on the skin in 9 / 9 sets.
- The eye look's soft highlight (I-8) does not read the key's size, so moved per sample (JKF16, REF) it becomes a larger
  patch and breaks into separate stamps at size 1 (in REF with 32 keys as well); P's 67/255 against REF is that change
  of look, not noise. Keeping it on the central key keeps the interactive highlight while skin and the rest of the eye
  follow the soft key.
- The cell size leaves the cornea's highlight unchanged (it does not read the size); it only smooths the size-dependent
  terms (sclera, tear film) and costs a little on the skin.
- Figures: `docs/research/lookdev_progressive_assets_2026-12-14/` (Q-LD3B-6_*, Q-LD3B-7_*). Details and the side finding
  (the stored frame of Stage 1 had hidden a broken map-only probe) in `experiments/lookdev_progressive/README.md`.
- **Q-LD3B-6 decided (Manu, 2026-12-14, on the panels): „C: Glanz bleibt in der Mitte“.** In every Stage-3 sample
  the eye look's soft highlight (`area_key` in `key_reflection`) keeps the central key's direction and frame
  (`u_key_dir`, `u_ld_key_up` / `u_ld_key_right` of the interactive frame), its radiance divided by the sample's intensity
  scale, so the refined highlight equals the interactive one; every other key entry moves with the sample as §15.12.2
  requires. This is the one exception to §15.12.2 item 2 (the experiment's form: `JKF16-mitte`, `eyes.py`).
- **Q-LD3B-7 decided (Manu, 2026-12-14): „Größe 0 lassen (wie geplant)“.** Each sample is a point key (size 0), as
  §15.4; no per-sample cell size. Stage 3's build itself still needs Manu's go.

#### 15.11.6 Follow-up — the accumulator compiles on the room's entry (2026-12-05)

- **Why:** §15.11.5's 405 ms tick: `Accumulator._program` compiled the add and composite programs on the first sample
  of the process, against AD-040 §5 / I-10 (every program the room can reach compiles on entry, behind „LookDev: Shader
  werden vorbereitet …“).
- **Built:** `Accumulator.compiled` / `prepare()`; `Viewport._lookdev_accum_unprepared()` (a reachable configuration
  has `samples > 1`, the context is not known to lack `accum_rgba16f` / `stored_frame`, the programs do not exist yet)
  joins `lookdev_prepare_needed`, and `prepare_lookdev` compiles them. Switching „In Ruhe verfeinern“ on in the room
  takes the same I-10 path. Refinement off compiles nothing for it.
- **Not changed:** the `accum_rgba16f` feature check still compiles its own throwaway pair when the room probes its
  features (once per context, at entry, behind the same status line).
- **Test:** `tests/test_gl_lookdev_accum.py::test_the_accumulator_compiles_on_entry_not_on_the_first_sample`
  (refinement off: no accumulator, nothing to prepare; on: the I-10 path compiles both; eight samples compile nothing).
  Runs (container, 2026-12-05): `test_gl_lookdev_accum.py` 16, `test_gl_lookdev_quality.py` 20,
  `test_gl_lookdev_stored.py` 18 passed (each in its own xvfb process); `test_lookdev_quality.py`,
  `test_lookdev_room.py`, `test_gui_lookdev_model.py` 68 passed.

### 15.13 Implementation note — Stage 3 built (2026-12-14)

**Decision:** Manu, 2026-12-14: „los“ (the go for the Stage-3 build after A1's acceptance and the eye-visible E-5,
§15.12.4, with Q-LD3B-6 = C and Q-LD3B-7 = size 0). Built on `main` @ `ae4bf0a` (E-5 and both decisions merged),
branch `claude/ad040-stage3`. Requirements §15.12.2, gates §15.12.3.

**Kurzfassung (Deutsch):**
- „In Ruhe verfeinern“ mit **Ruhe-Qualität Maximal** rechnet jetzt den **wandernden Key**: Pro Probe steht der ganze Key
  auf einem Punkt seiner Lichtscheibe (Größe 0, Helligkeit × 2 / (1 + cos σ)), mit eigener scharfer Schattenkarte aus
  dieser Richtung; Haut und Auge sehen dasselbe Licht. Dazu weiter der Kamera-Versatz (Kantenglättung). **16 Proben**
  bis Key-Größe 0.45, **32** darüber. Die Statuszeile zeigt „Ruhe – Maximal · Verfeinern 5/16“.
- Der weiche Schatten S9 ist in diesen Proben aus (die Proben sind der Halbschatten), die 2048²-Karte entfällt
  (Q-LD3B-3); der 256-Sample-Cube bleibt. **Hoch** in Ruhe bleibt wie Stufe 2 (S9 + 8 Proben Kamera-Versatz).
- **Augenglanz (Q-LD3B-6 = C):** der weiche Glanzpunkt des Augen-Looks bleibt in jeder Probe am zentralen Key, so wie
  im Arbeitsbild; Iris, Hornhaut, Sklera und Tränenfilm folgen dem wandernden Key.
- Die Lastgrenze (50 ms) wirft zuerst den wandernden Key ab (dann ist Maximal wieder wie Stufe 2), dann S9.
- Das Arbeitsbild (beim Bewegen) ist unverändert; „In Ruhe verfeinern“ aus = wie vorher.

#### 15.13.1 What is built

| Layer | Built |
|---|---|
| `viewport/lookdev_optics.py` | `KEY_ENTRIES`; `key_sample_frame(frame, direction, colour_scale, size)` - a new dict with new light lists, the seven key entries from one direction / colour / size (§15.12.2 items 1–3); `frame_uniforms` writes its key through it (bit for bit the values of before); `key_sample_scale(size)` = 2 / (1 + cos σ); `key_cap_directions(key, size, n)` - the Vogel spiral of the E-5 reference (`eye_optics.cap_directions`, sin σ = size × sin 40°) |
| `viewport/lookdev_quality.py` | `RenderConfig.key_samples`; `KEY_SAMPLES` 16, `KEY_SAMPLES_LARGE` 32, `KEY_SAMPLES_SIZE` 0.45 (`PROVISIONAL`); `resolve(..., key_size)`: Maximal in Ruhe with accumulation = the whole jittered key (N by size, camera jitter, S9 off, 1024 map, 256 cube); `IDLE_DROPS` = („key_samples“, „soft_shadow“, „shadow_size“): the first drop returns Maximal to Stage 2's form; the 2048² map only without accumulation (LD-3a's Maximal); `held_back` names S9 as „in Ruhe (Maximal) ersetzt durch den wandernden Key“ |
| `viewport/viewport.py` | `_refine_step`: sample k with `key_samples` draws `_key_sample(k, N)` (direction k of the disc around `lookdev_frame()`'s key, cached per key / size / N); `_render_lookdev(..., key_sample)`: one `key_sample_frame` dict for skin and eyes, the samples' map (`sample_shadow`, size 0 from that direction, eyes casting as §25), the eye's soft highlight on the frame's key; `_lookdev_programs` / `prepare_lookdev` / `lookdev_prepare_needed`: the SOFT_CENTRE eye variant, the iris's plain bake and the samples' map compile on the room's entry when Maximal is reachable (I-10, the §15.11.6 lesson) |
| `viewport/lookdev_pass.py`, `lookdev_shadow.py` | `LookdevPass.sample_shadow()` (a second 1024² `KeyShadow`, deleted in `release()`); `KeyShadow.prepare()` / `prepared` |
| `viewport/eye_shaders.py`, `eye_pass.py` | `shell_sources(..., soft_centre)`: `SOFT_CENTRE` (with LOOKDEV and LOOK) reads `u_soft_dir` / `u_soft_up` / `u_soft_right` in the soft highlight's `area_key` - the only change; without it every source is the one before, character for character (all eye pins unchanged). `EyePass.draw(..., soft_centre=(dir, up, right, radiance scale))`, program key marker `"SOFT_CENTRE"` |
| `mirai/controllers/lookdev_room.py` | `quality_step` / `push_effects` pass the key's size to `resolve` / `reachable` |
| `experiments/lookdev_progressive/probe.py` | row `s2`'s Maximal rows now measure Stage 3; the cycle cap 4 → 6 s (32 samples at a 300 ms interval) |

Not touched: Core, the scene format, `main.py`, `config/keymap.json`, the Worklight path, Auto, the skin shaders and
every pin, the accumulator and the stored frame, Hoch in Ruhe.

#### 15.13.2 Where the build differs from §15.4 / §15.12, and why

| # | AD | Built | Why |
|---|---|---|---|
| T3-1 | §15.12.2 item 8: Stage 3 „needs no shader change (every pin stays)“ | one eye define, `SOFT_CENTRE`, used only by sample draws; every pin unchanged | Q-LD3B-6 = C (decided after item 8 was written) needs the soft highlight on the central key while `u_key_dir` - which the iris's diffuse key and the cornea also read in the same shader - moves with the sample; no uniform-only override can separate them. The decision names the experiment's form (`JKF16-mitte`, a shader patch in `eyes.py`); built the same way behind a define, like every earlier eye variant |
| T3-2 | §15.12.2 item 2: every key entry describes the sampled light | all seven do; the eye's soft highlight alone reads the extra `u_soft_*` (the central key's `u_key_dir` / `u_ld_key_up` / `u_ld_key_right`) and `u_soft_radiance` × 1 / scale | the exception Q-LD3B-6 records (§15.12.4) |
| T3-3 | §15.4: N = 16 up to 0.45, 32 above; Q-LD3B-3 drops the 2048² map | as written; without accumulation Maximal keeps LD-3a's 2048² map and S9 | Q-LD3B-3's reason (the samples' maps are full resolution) holds only where samples exist |
| T3-4 | §15.3: the ceiling drops the jittered key first | `IDLE_DROPS` („key_samples“, „soft_shadow“, „shadow_size“); a drop that does not apply to the configuration changes nothing (the next window drops the next) | one fixed order for both cases (with and without accumulation) |
| T3-5 | §15.4: the map rendered from the sample's direction | `KeyShadow.update` per sample (its key changes every sample: one depth pass ≈ 2 ms [M-RPC §15.1]); the room's map keeps its key | as written; L-8 |
| T3-6 | — | the polygon-offset depth retake (T-4) renders the frame's key unjittered (the room's map, cached) | it needs only the depth; no sample map, no extra pass |

#### 15.13.3 Tests (container, llvmpipe, 2026-12-14)

| Gate | Test |
|---|---|
| S3-1 | `tests/test_lookdev_key_samples.py::test_a_sample_frame_is_the_frame_of_a_studio_with_the_key_turned[centre / rim / diagonal]` (exactly `KEY_ENTRIES` change, each = `frame_uniforms` of the turned studio; fill, rim, studio as the frame; the frame untouched), `::test_the_frame_writes_its_key_through_the_helper_bit_for_bit`; `tests/test_gl_lookdev_stage3.py::test_every_sample_draws_one_sampled_light_and_the_room_keeps_its_frame_and_map` (16 samples: skin and eye share one dict = `key_sample_frame` of sample k, the samples' map for both, the eye's soft highlight on the frame's key with 1 / scale; the cached dict and its lists the same objects and values; the room's map 0 renders, the samples' map 16) |
| S3-3 | `test_gl_lookdev_stage3.py::test_one_sample_is_the_interactive_frame_of_the_turned_key[centre / rim / diagonal]` - key size 1, the sample against the studio turned there (size 0, intensity × scale): skin and eyes **pixel-identical** (the eye's look without a soft highlight, which Q-LD3B-6 keeps central) |
| S3-4 | `::test_the_iris_table_follows_each_sample_and_returns_to_the_central_key` (each sample bakes once, the table = `iris_light_table` of the sample's direction within the half-float tolerance, never the previous one; the next interactive frame's table is the one of before, bit for bit - with „Weiches Licht“ the disc mean) |
| Q-LD3B-6 | `::test_the_soft_centre_variant_with_the_keys_own_frame_is_the_plain_program` (pixel-identical: the variant only re-routes); `test_lookdev_key_samples.py::test_the_soft_centre_variant_changes_only_the_soft_highlights_arguments` (the source diff) |
| S3-2 | `::test_the_refined_mean_is_closer_to_the_reference_than_s9[0.45 / 1.0]` - the G-6 scene with the E-5 glossy eye; REF = 64 samples of the whole key (Halton camera offsets 0..63), linear light with the inverse tone; mean luminance error on the skin (eye excluded) [M-C]: **size 0.45: refined (16) 0.51 vs S9 1.01 /255; size 1: refined (32) 0.68 vs S9 1.66 /255**. The E-5 run on Gollum (§15.12.4) is the eye-region evidence |
| I-10 | `::test_the_samples_programs_and_map_are_prepared_on_entry` (Maximal reachable: SOFT_CENTRE, the plain bake and the samples' map prepared; a refinement compiles and creates nothing; Hoch prepares none of them) |
| pure | `test_lookdev_quality.py`: `test_the_jittered_key_takes_more_samples_for_a_large_key`, `test_the_ceiling_drops_the_jittered_key_then_s9_then_the_large_map`, `test_the_disc_and_the_intensity_scale` (in `test_lookdev_key_samples.py`) |

Changed by Stage 3 (the behaviour they pinned changed): `test_lookdev_quality.py` - `test_resolve_never_draws_an_effect_
that_is_not_allowed`, `test_resolve_follows_the_tier_table`, `test_reachable_holds_every_tier_...`,
`test_held_back_says_where_an_effect_is_drawn`, `test_the_configuration_holds_render_fields_only_...` (the new field),
`test_auto_reason_and_status_lines`, `test_the_idle_ceiling_drops_one_knob_per_measured_window`,
`test_only_the_idle_configuration_with_refinement_accumulates`, `test_the_app_settles_refines_and_returns_on_a_change`;
`test_gl_lookdev_quality.py` - `test_with_refinement_the_idle_tier_appears_after_the_wait_...[hoch / maximal]` (was
`…s9_appears…`, Maximal only), the capture texts („verfeinert 16/16“), `test_the_worklight_creates_no_timer_...` (the
samples' map instead of the 2048² map); `test_gl_lookdev_stored.py::test_settling_and_converged_composite_in_the_room
[refine-maximal]` (16 samples).

Runs: see §15.13.5. **Container probe (function check, no valid times):** `xvfb-run -a python
experiments/lookdev_progressive/probe.py --quick --rows s2` - Hoch converges with 8 samples, Maximal with 16
(„Ruhe – Maximal · Fertig – 16 Samples“, S9 False, map 1024, cube 256), `glGetError` 0.

#### 15.13.4 Reference-PC run and practical test (§15.9 point 3)

Reference-PC run (about 1 minute): NVIDIA „Maximale Leistung bevorzugen“, repository root, `.venv312`:

```
python experiments\lookdev_progressive\probe.py --rows s2 | Tee-Object -FilePath lookdev_stage3.txt
```

Expected: the Hoch rows as §15.11.5; the Maximal rows with **16 samples**, a sample's GPU time about 2 ms above Hoch's
(the sample's depth pass [M-RPC §15.1]), the tick while refining at most one sample (≤ 50 ms; above it the ceiling drops
the jittered key and the status line says „ohne Wandernder Key“), to Converged about 16 × sample ms / 0.25 + the 0.3 s
wait, converged GPU busy ≈ 1.5 % as before.

**Reference-PC run done (Manu, 2026-12-15; `probe.py --rows s2`, source `f0d71d4` with a modified working tree, `src/`
tree `00c1834318` = Stage 3 as built (§15.13, the container probe's tree); Gollum_Head_05, SubD 1, 1024×768, GeForce
9800 GTX+, Q9550, vsync on) [M-RPC]:**

| Row (8 s of cycles) | cycles (not converged) | step → Converged p50 | samples | GPU / sample p50 | tick while refining p50 · max | samples' GPU share | converged GPU busy |
|---|---|---|---|---|---|---|---|
| Hoch, framed | 12 (0) | 698 ms | 8 | 10.37 ms | 17.0 · 47.8 ms | 13.4 % | 1.4 % |
| Hoch, close | 8 (0) | 1057 ms | 8 | 24.37 ms | 17.0 · 22.3 ms | 19.5 % | 1.7 % |
| Maximal, framed | 6 (0) | 1594 ms | 16 | 19.15 ms | 17.0 · 21.3 ms | 19.2 % | 1.5 % |
| Maximal, close | 4 (0) | 2226 ms | 16 | 29.05 ms | 17.0 · 36.3 ms | 21.0 % | 1.7 % |

Entry: 2 programs compiled in 6 ms behind the status line, first LookDev frame 33.7 ms GPU; `glGetError` 0; VRAM free
378 → 305 MiB over the run.

- **Met:** Hoch as §15.11.5 (10.4 / 24.4 ms per sample, the same times to Converged; §15.11.5's 405 ms first-use tick
  is gone, §15.11.6). Maximal converges with 16 samples in every cycle; the time to Converged is the estimate
  (framed 16 × 19.15 / 0.25 + 300 = 1526 ms, measured 1594; close 2159, measured 2226); 60 Hz held while refining, the
  longest tick 36 ms (≤ 50 ms: the ceiling never dropped the jittered key); the samples' share 19–21 % (duty 25 %);
  converged 1.5 / 1.7 % GPU busy as Stage 1 / 2. No compile during the refinement (the SOFT_CENTRE variant and the
  samples' map prepared on entry).
- **Not met: the sample's cost.** Expected ≈ 2 ms above Hoch's; measured **+8.8 ms framed** (19.15 vs 10.37) and
  +4.7 ms close (29.05 vs 24.37), although a Maximal sample drops S9. The run does not separate the parts (the room's
  timer brackets the whole sample: the depth pass from the new direction, the frame that samples the just-written map,
  the eyes' table re-bake). It costs time, not budget: Maximal takes ≈ 1.6 / 2.2 s to „Fertig“ instead of ≈ 0.9 / 1.9 s
  estimated. A split of the sample's GPU time (depth pass vs frame) would show where it goes, if Manu wants Maximal
  faster.

Practical test (`scenes/Gollum_Head_08.mirai.json`, about 15 minutes; it covers Stage 2's open test, §15.11.5, as
well): LookDev, Dramatic, SubD 1, „Weicher Schatten“ an, Augen sichtbar, „In Ruhe verfeinern“ an.
1. **Ruhe-Qualität Hoch** (Stufe 2): Kanten glatt nach etwa einer halben Sekunde, „Verfeinern n/8“, dann „Fertig – 8
   Samples“; Überblendung weich; Bewegen mitten in der Verfeinerung sofort zurück zum Arbeitsbild.
2. **Ruhe-Qualität Maximal** (Stufe 3): nach dem Stillstand „Verfeinern n/16“, dann „Fertig – 16 Samples, … s“.
   Schatten unter Nase, Lidern, Kinn: weicher, natürlicher Halbschatten statt des S9-Saums; keine Treppen, keine
   einzelnen Schattenkopien.
3. **„Weichheit“ des Key** im Studio-Panel auf 1.0: „…/32“; der Halbschatten breiter, ohne sichtbare Stufen. Zurück auf den
   Preset-Wert.
4. **Augen in Ruhe (Maximal):** der weiche Glanzpunkt sitzt und wirkt wie im Arbeitsbild (Q-LD3B-6); Iris, Lidschatten
   auf dem Auge und Tränenfilm werden weicher. Nichts flackert beim Übergang.
5. **Glänzendes Material** (Q-LD3B-4): ein Material mit klar sichtbarem Glanz (z. B. Rauheit herunter) - der Key-Glanz
   in Ruhe als weicher Flächenglanz statt eines Punkts; ist das als Glanz der Lichtscheibe in Ordnung?
6. **„Bild speichern“** in Ruhe: „Ruhe (Maximal, verfeinert 16/16)“, das Bild wie gezeigt.
7. **Lüfter / Last:** während der Verfeinerung hörbar wie Stufe 2, nach „Fertig“ wieder Ruhe.

#### 15.13.5 Runs

| Command | Result |
|---|---|
| `xvfb-run -a python -m pytest tests/test_gl_lookdev_stage3.py -q` | 9 passed |
| `python -m pytest tests/test_lookdev_key_samples.py tests/test_lookdev_quality.py -q` | 6 / 47 passed |
| every `tests/test_gl_*.py` in its own xvfb process (39 files, `test_gl_eye_pass.py` included: every eye pin unchanged) | 547 passed, 0 failed |
| `xvfb-run -a python -m pytest <the other 355 files of tests/>` in 3 parallel shards | 9,211 passed, 8 skipped, 0 failed |
| `xvfb-run -a python -m pytest experiments/lookdev_progressive/tests -q` | 47 passed |

### 15.14 Implementation note — Stage 3 skin highlight: B as default, A64 / A128 as higher idle tiers (2026-12-15)

**Decision:** Manu, 2026-12-15, after the skin-specular audit (`experiments/lookdev_skin_specular/README.md`, merged
as `f0d71d4`), verbatim: „Wir geben beide Varianten frei – B als effizienten Standard und A64/A128 als bewusst
zuschaltbare höhere Qualitätsstufen“. Built on `main` @ `f0d71d4` plus `686a88a` (the reference-PC record of
§15.13.4), branch `claude/skin-specular-b`. Q-LD3B-4 stays open: Manu judges the highlight in the practical test
below.

**Kurzfassung (Deutsch):**
- **Maximal** (Standard, B): Jede Probe des wandernden Keys rechnet den Key-Glanz der Haut jetzt aus **4 Richtungen**
  ihres Stücks der Lichtscheibe statt aus einem Punkt. Schatten, Diffus, Augen und Probenzahl (16 / 32) bleiben wie
  Stufe 3. Der Glanz auf glatter, glänzender Haut zerfällt nicht mehr in Einzelflecken; die Wartezeit bis „Fertig“
  steigt nur wenig (geschätzt +2–8 % pro Probe, nicht gemessen).
- **Maximal 64 / Maximal 128** (A, neu in „Ruhe-Qualität“): dasselbe mit 64 / 128 Proben bei jeder Key-Weichheit -
  noch glatter, Halbschatten und Glanz, aber entsprechend länger bis „Fertig“ (geschätzt etwa 5 / 10 s im Gesamtbild,
  7 / 15 s nah, auf deinem PC). Bewusst zuschaltbar, Standard bleibt Maximal.
- Das Arbeitsbild, Hoch, die Augen (Q-LD3B-6), Fill / Rim / Umgebung und alle Materialwerte sind unverändert.

#### 15.14.1 What is built

| Layer | Built |
|---|---|
| `viewport/lookdev_shaders.py` | `KEY_SPEC_DIRECTIONS = 4` (`PROVISIONAL`); `LD_KEY_SPEC_SRC`: `u_ld_key_spec_dirs[4]`, `ld_key_spec_set` (the key's highlight as the mean of `ld_direct_dual` - or the single lobe without DUAL_LOBE - over the four directions, the key's size as before) and `ld_specular_set` (fill and rim as `ld_specular`, the key's term given); skin variant `KEY_SPEC_SET`: the key's highlight computed once and used in the colour line and the shadow block's subtraction. `skin_sources(..., key_spec)`; without it every skin source is the one before, character for character (all pins unchanged) |
| `viewport/lookdev_optics.py` | `key_spec_sets(key, size, count)` - the Vogel set of count × 4 directions on the key's disc, split into count sets of 4 near each sample's direction (greedy by angle, then pairwise swaps); together exactly the fine set; `key_sample_frame(..., spec_dirs)` adds `u_ld_key_spec_dirs` |
| `viewport/lookdev_pass.py` | `program_key(..., key_spec)` (16 values: the full 15-value key plus the flag, so every other key stays), `program` / `draw(..., key_spec)` |
| `viewport/viewport.py` | `_key_sample` returns (direction, scale, set), the sets cached with the disc per key / size / count; `_render_lookdev` draws the skin with `KEY_SPEC_SET` when the sample carries a set; `_lookdev_programs` adds the variant to the programs compiled on the room's entry when the jittered key is reachable (I-10) |
| `viewport/lookdev_quality.py` | `IDLE_TIERS` + „maximal64“, „maximal128“ (labels „Maximal 64“, „Maximal 128“); `KEY_SAMPLES_TIER` {64, 128}; `key_sample_count(idle_tier, key_size)`; `resolve`: every idle tier other than Hoch is Maximal's configuration, only N differs; the ceiling drops the jittered key first, as for Maximal |
| `gui/lookdev_model.py` | `QUALITY_IDLE_CHOICES` / `QUALITY_TIER_LABELS` with the two tiers; the hint of „Ruhe-Qualität“ rewritten (it still described LD-3a's Maximal) |

The machine setting (`lookdev_quality_settings.py`) validates against `IDLE_TIERS` and needs no change; a settings
file with „maximal64“ is refused by an older build (falls back to the default, as for any invalid value).

#### 15.14.2 Choices made here (`PROVISIONAL`) and where the build differs from the audit

| # | Audit / decision | Built | Why |
|---|---|---|---|
| B-1 | B = M directions per sample; the audit measured „spread“ (every N-th of the fine set) and „local“ subsets | **M = 4, assigned local sets** (`key_spec_sets`) | spread sets lose 4–10 % energy at key size 1 (highlight decorrelated from the sample's shadow); purely local ones were less accurate at small keys. The assigned sets are the fine Vogel set split near each sample: on Gollum glossy (rough 0.35) key-spec RMSE **0.6 / 1.4 / 3.8 %** at key 0.25 / 0.45 / 1 against Stage 3's 2.5 / 7.9 / 14.1 % (mean of both views; irregular roughness 1.1 / 2.7 / 8.9 vs 4.8 / 14.8 / 23.4 %), energy 1.00 ± 0.005 - about A128's accuracy at 16 / 32 samples (run 4, experiment README) |
| B-2 | — | B is on in **every** jittered-key tier, Maximal 64 / 128 included | B costs little and makes 64 / 128 behave like 256 / 512 directions for the highlight; the decision names B the default and A the higher tiers, not A instead of B (assumption, stated for Manu) |
| B-3 | A64 / A128 = 64 / 128 samples | at **every** key size (Maximal keeps 16 / 32 by size) | a deliberate higher tier should not fall below Maximal's 32; 64 / 128 are the audit's measured counts |
| B-4 | — | the sets are the fine set split by angle in Python (≈ 80 ms for 128 samples, once per key / size / count, on the first sample) | deterministic, no texture; the cost is one frame's hitch when the key changes in Maximal 128 |
| B-5 | — | the RGBA16F mean over 128 samples | a NumPy model of the blend (fp16 store, fp32 blend) stays ≤ 0.4 / 255 after the tone curve; not measured on the 9800 GTX |

Not touched: Core, scene format, `main.py`, keymap, the eye shaders and pins (Q-LD3B-6's SOFT_CENTRE), the sampling of
the diffuse and the shadow, Fill / Rim / env, artist material values, Worklight, Modelling Room, the interactive frame.

#### 15.14.3 Tests (container, llvmpipe, 2026-12-15)

| What | Test |
|---|---|
| the sets | `tests/test_lookdev_key_samples.py::test_the_highlight_sets_are_the_fine_vogel_set_split_near_each_sample[5 cases]` (exactly the Vogel set of N × 4, each within two cell radii of its sample, deterministic), `::test_a_sample_frame_carries_its_highlight_set_only_when_given` |
| the variant as source | `::test_the_key_spec_set_variant_changes_only_the_key_highlight` (without the flag the source is the one before; with it every plain line stays); `tests/test_lookdev_shaders.py` (pins unchanged) |
| GL | `tests/test_gl_lookdev_stage3.py::test_the_highlight_set_changes_only_the_skins_key_highlight` (a set of the sample's own direction × 4 = the point sample within 1 / 255; a set at the mirror direction moves the highlight on a glossy box; eye pixels unchanged); S3-1 now expects the sample's set in the frame; I-10 expects the KEY_SPEC_SET program compiled on entry |
| tiers | `tests/test_lookdev_quality.py::test_the_higher_idle_tiers_take_64_and_128_key_samples`; `test_resolve_never_draws_an_effect_that_is_not_allowed` over the four idle tiers; `tests/test_gl_lookdev_quality.py::test_with_refinement_the_idle_tier_appears_after_the_wait_...[maximal64]` („Verfeinern 1/64“, „Fertig – 64 Samples“) |

#### 15.14.4 Reference-PC run and practical test

Reference-PC run (about 1 minute; Maximal's rows now include B): NVIDIA „Maximale Leistung bevorzugen“, repository
root, `.venv312`:

```
python experiments\lookdev_progressive\probe.py --rows s2 | Tee-Object -FilePath lookdev_stage3_b.txt
```

Expected: Maximal's GPU time per sample at most ≈ 1.5 ms above §15.13.4's (19.15 / 29.05 ms), the same 16 samples, the
tick ≤ 50 ms. Maximal 64 / 128 have no probe row; their time to „Fertig“ is about N × Maximal's sample wall time
(≈ 77 / 116 ms framed / close at the 25 % duty): ≈ 5 / 10 s framed, ≈ 7.5 / 15 s close.

Praxistest (`scenes/Gollum_Head_08.mirai.json`, etwa 15 Minuten): LookDev, Dramatic, SubD 1, Augen sichtbar,
„In Ruhe verfeinern“ an.
1. **Maximal, gespeichertes Material:** nach „Fertig – 16 Samples“ sieht die Haut aus wie vorher (der gespeicherte
   Glanz war schon fast glatt). Nichts flackert, die Augen wie bisher.
2. **Maximal, glänzende Haut:** Rauheit der Haut herunter (etwa 0.35), Key-„Weichheit“ 0.45: der Glanz auf Stirn,
   Wangen, Nasenrücken ist eine zusammenhängende, weiche Fläche - keine einzelnen Flecken mehr. Dann „Weichheit“ 1.0
   („…/32“): breiter, weiterhin ohne Fleckenmuster (ein leichtes Rauschen am Rand ist möglich).
3. **Maximal 64** und **Maximal 128** in „Ruhe-Qualität“: „Verfeinern n/64“ bzw. „n/128“, spürbar längere Zeit bis
   „Fertig“; Glanz und Halbschatten noch ruhiger. Bewegen mitten in der Verfeinerung springt sofort ins Arbeitsbild.
4. **Ist der Glanz jetzt als Glanz der Lichtscheibe in Ordnung (Q-LD3B-4)?** Und reicht Maximal als Standard, oder
   brauchst du 64 / 128 regelmäßig?
5. **„Bild speichern“** in Ruhe mit Maximal 128: „Ruhe (Maximal 128, verfeinert 128/128)“.
6. Zurück auf **Maximal**, Material-Rauheit zurück auf den gespeicherten Wert (nicht speichern).

#### 15.14.5 Runs

| Command | Result |
|---|---|
| `xvfb-run -a python -m pytest tests/test_gl_lookdev_stage3.py -q` | 10 passed |
| `python -m pytest tests/test_lookdev_key_samples.py tests/test_lookdev_quality.py tests/test_lookdev_shaders.py -q` | all passed (shader pins unchanged) |
| every `tests/test_gl_*.py` in its own xvfb process (39 files) | 550 passed, 0 failed |
| `xvfb-run -a python -m pytest <the other 355 files of tests/>` in 3 parallel shards | 9,219 passed, 8 skipped, 0 failed |
| `xvfb-run -a python -m pytest experiments/lookdev_progressive/tests -q` | 47 passed |
| `experiments/lookdev_skin_specular/compare_gl.py --variants Stufe3,B-M4-zugeordnet` | run 4 in the experiment README |

#### 15.14.6 Follow-up — the idle ceiling of the jittered-key tiers (2026-12-15)

**Observed (Manu, 2026-12-15, maximised window on the reference PC):** close up, refinement in Maximal / Maximal 64 /
128 stopped with „ohne Wandernder Key“, and the skin's highlight vanished - after the drop the idle frame is Stage 2's
form, whose highlight is the working frame's (`ld_lobe`, 14–50 % of the disc's energy, the side finding of the
skin-specular study). The window's 3D view is ≈ 1.6× the probe's 1024×768; §15.13.4 measured 29 ms per sample close up
there, so close up a sample passes 50 ms even without B. The note showed the first window after the drop (40 ms), not
the trigger.

**Decision:** Manu, 2026-12-15, on the card „Wie soll Maximal reagieren, wenn eine Probe über 50 ms braucht?“: „Grenze
100 ms bei Maximal“.

**Built:** `IDLE_CEILING_KEY_MS = 100`, `ceiling_ms(idle_tier)` (Hoch 50 ms, every jittered-key tier 100 ms); the room
sets the ceiling's limit from the idle tier each tick. `IdleCeiling.drop_p50`: the note names the p50 that dropped the
knob. Cost accepted: the first frame after a move during the refinement may take up to ≈ 0.1 s. Tests:
`test_lookdev_quality.py::test_the_jittered_key_tiers_have_a_100_ms_ceiling`,
`::test_the_idle_ceiling_drops_one_knob_per_measured_window` (the note keeps the drop's p50).

Practical test: as §15.14.4, maximised window, close up on the glossy skin - the status line stays without
„ohne Wandernder Key“, the highlight stays to „Fertig“; a move during the refinement returns to the working frame
without a noticeable hang. If the note still appears, its number now says by how much.

### 15.15 Working-frame skin highlight: the light's size widens the lobe like its disc (2026-12-15)

**Asked:** Manu, 2026-12-15: „beim Arbeitsbild ist momentan überhaupt kein Glanz erkennbar, oder so schwach, dass man
ihn nicht wahrnimmt, das sollte behoben werden“ (after §15.14.6; the side finding of the skin-specular study).

**Kurzfassung (Deutsch):** Die „Weichheit“ eines Lichts machte den Glanz im Arbeitsbild viel zu breit: Bei Weichheit
0.35 war die Glanzspitze nur etwa ein Zehntel so hell wie die der echten Lichtscheibe (Ruhe Maximal). Jetzt verbreitert
die Weichheit den Glanz so, wie die Lichtscheibe es tut: Glanz im Arbeitsbild sichtbar und nah am Ruhe-Bild. Gilt für
Key, Fill und Rim auf der Haut, in jeder Stufe; Augen unverändert.

**Cause [M-C, NumPy]:** `ld_lobe` (LD-2) widened each lobe as alpha' = alpha + size (size 0–1, not an angle). For size
0.35 that adds 0.35 to alpha: on roughness 0.17 / 0.35 / 0.65 the peak was **0.10 / 0.11 / 0.20** of the disc's and
the energy 0.52–0.73 (`experiments/lookdev_skin_specular/lobe_fit.py`, reference = the disc's mean over 512 point
lobes with Stage 3's intensity scale). When Stage 3's ceiling dropped the jittered key (§15.14.6) this was the
highlight left over.

**Built:** `lookdev_shaders.LD_LOBE_DISC_SRC`: alpha' = sqrt(alpha² + (k tan(σ/2))²), sin σ = size × sin 40° (the disc of
S8 and Stage 3), **k = 0.85** (`LOBE_DISC_K`, `PROVISIONAL`, best mean RMSE over a grid of k and of the power 1–4).
`LD_COMMON_SKIN_SRC` = `LD_COMMON_SRC` with that `ld_lobe`; the skin library uses it, the eye's programs and the cube
prefilter keep `LD_COMMON_SRC` (every eye source and pin unchanged). NumPy twins: `lookdev_optics.ld_lobe` is the skin's;
`ld_lobe_alpha_size` the eye's (`eye_sclera_shadowed`). Stage-3 samples (size 0) are unchanged; B (§15.14) unchanged.

| roughness (size 0.1 / 0.35 / 1.0) | RMSE % of the disc's peak | energy | peak ratio |
|---|---|---|---|
| 0.17 | 2.0 / 9.4 / 17.4 (LD-2: 7.3 / 20.1 / 28.6) | 1.00 / 0.99 / 0.95 | 1.34 / 1.46 / 0.84 (LD-2: 0.10–0.11) |
| 0.35 | 0.6 / 4.4 / 17.0 (LD-2: 9.4 / 18.1 / 35.3) | 1.00 / 0.97 / 0.91 | 1.07 / 1.31 / 1.16 |
| 0.65 | 0.2 / 1.5 / 9.4 (LD-2: 15.2 / 23.9 / 31.0) | 1.00 / 0.97 / 0.85 | 1.00 / 1.05 / 1.03 |

What is left is shape: a GGX lobe is peaked where the disc's highlight is flat-topped, so a glossy skin's working
highlight is somewhat brighter in its centre than the refined one. Image: Gollum_Head_08, roughness 0.17, key 0.35,
working frame before / after / Ruhe Maximal
([assets](../../experiments/lookdev_skin_specular/assets_2026-12-15/arbeitsbild_glanz_vorher_nachher.png)).

**Tests:** the skin pins hold with the lobe text put back (`tests/test_lookdev_shaders.py::_pinned_lobe`: everything but
`ld_lobe` unchanged, character for character), `::test_the_skin_lobe_is_the_discs_and_the_eye_keeps_alpha_plus_size`;
GPU parity `tests/test_gl_lookdev_parity.py` against the new twin; `tests/test_lookdev_optics.py` twins updated; every
eye test unchanged.

Practical test (Gollum_Head_08, LookDev, Dramatic, about 5 minutes): „In Ruhe verfeinern“ aus. Haut-Rauheit 0.17 und
gespeicherter Wert, Key-Weichheit 0.1 / 0.35 / 1.0: der Glanz ist **beim Bewegen** sichtbar, an derselben Stelle wie in
Ruhe Maximal und ungefähr so groß; bei kleiner Weichheit in der Mitte etwas heller als in Ruhe. Dann „In Ruhe
verfeinern“ an (Maximal): beim Übergang springt der Glanz nicht mehr von „unsichtbar“ auf „da“. Fill- und Rim-Glanz
sind ebenfalls etwas kräftiger als vorher - passt das?

Runs (container, llvmpipe): every `tests/test_gl_*.py` in its own xvfb process (39 files, the eye pins included) 550
passed; the other 355 files in 3 shards 9,221 passed, 8 skipped; `experiments/lookdev_progressive/tests` 47 passed.

### 15.16 Addendum — the skin highlight path superseded by AD-049 (2026-12-17)

Manu, 2026-12-17 (handoff A1): one smooth highlight in the light's shape, the same in the working frame and after
„Fertig“. [AD-049](AD-049-LOOKDEV-AREA-LIGHT-HIGHLIGHT-LTC.md) replaces the skin's highlight of key, fill and rim by an
LTC integral over each light's disc (`AREA_SPEC`), in the interactive frame and in every Stage-3 sample (a sample keeps
the frame's whole key in `u_ld_key_area_*`; its highlight is that integral × the sample's visibility). Consequences
here:

- **§15.14 (B):** `KEY_SPEC_SET`, `key_spec_sets` and `u_ld_key_spec_dirs` stay in the code only behind the dev switch
  `LookdevPass.area_spec = False` (`MIRAI_LD_POINT_SPEC=1`) for comparison images; by default no `KEY_SPEC_SET` program is
  compiled and no set computed. **Maximal 64 / 128 stay as idle tiers:** they now refine only the penumbra (the highlight
  is the same in every tier). Q-LD3B-4 is answered by AD-049's practical test (§10 there).
- **§15.15 (the widened working-frame lobe):** kept only below key size 0.05, where the LTC fades in from it
  (AD-049 §3.5); the eyes keep `ld_lobe_alpha_size` as before.
- The skin program key grows to 17 values with `AREA_SPEC` (the full 15, `KEY_SPEC_SET` False, True); the program union
  of §5 / I-10 lists the AREA_SPEC programs.


### 15.17 Fill and rim occluded in Stage-3 samples (2026-12-21)

**Decisions (Manu, verbatim):** 2026-12-15 on the occlusion boards (R-2 of the
[renderer audit](../research/RENDERER_STRATEGY_AUDIT_2026-12-13.md); quote in the
[experiment README](../../experiments/lookdev_occlusion/README.md#testpunkte-für-manu-etwa-10-minuten)): columns 3
(the reference) and 4 (per vertex): „Spalte 3 und 4 sind wahrscheinlich das, was am ehesten helfen würde?! Dort sieht
man zB, dass das Rimlight , das von hinten kommt, nicht durch den Kopf auf den Nasenflügel trifft. Auch wichtig für das
Mundinnere, denn aktuell beleuchten Rim und Fill zB noch das Mundinnere“;
2026-12-15 on the card „Wann soll die Verdeckung von Fill und Rim sichtbar sein?“: **„Nur in Ruhe“**; 2026-12-21: „los“.

**Kurzfassung (Deutsch):** In den Ruhe-Stufen mit wanderndem Key (Maximal, Maximal 64 / 128) bekommt jetzt auch jede
Probe eine Tiefenkarte von Fill und Rim, aus einer Richtung der jeweiligen Lichtscheibe. Fill und Rim werden damit nach
derselben Regel verdeckt wie der Key: Licht, das durch den Kopf käme (Rim von hinten auf den Nasenflügel, Fill und Rim
im Mund), fällt weg; nach „Fertig“ ist der Mittelwert die Verdeckung über die ganze Scheibe, also ein weicher Rand bei
weichem Licht. Das Arbeitsbild bleibt unverändert. In deiner gespeicherten Einstellung von Gollum_Head_08 sind Fill und
Rim aus – dort ändert sich nichts; sichtbar wird es bei Dramatic, Soft Studio und überall, wo du Fill oder Rim
einschaltest.

#### 15.17.1 What is built

| Where | What |
|---|---|
| `viewport/lookdev_occlusion.py` (new) | `FillRimMaps(KeyShadow)`: one 2048 × 1024 DEPTH_COMPONENT24 atlas (fill left, rim right, 1024² each, ≈ 8 MiB), the key map's depth pass, frustum, polygon offset and casters (skins + shrunk eyeballs); `update_lights(casters, (fill dir, rim dir), (fill lit, rim lit))` re-renders only on a change of casters / directions / lit lights; an unlit light gets no view |
| `viewport/lookdev_shadow.py` | `KeyShadow.columns` (texture width = size × columns) and `_render(..., views)` (one clear, the casters drawn once per (viewport x, view-projection)); the key's own maps unchanged (one view at x 0) |
| `viewport/lookdev_shaders.py` | `OCC_UNIT = 15`; `LD_OCCLUSION_SRC` (`ld_occ_visibility`: the key's lookups – normal offset sideways, the wrap's lift, 3 × 3 PCF with the receiver-plane bias – into either half; `ld_occ_light_spec`: a light's highlight as the program draws it, LTC / dual / point); the `OCCLUSION` body block after the key's `SHADOW` block subtracts for fill and rim `colour × (albedo × ((1 − V) lambert + (1 − V_lifted)(wrap − lambert)) + (1 − V) spec)`; `skin_sources(..., occlusion)` (needs `shadow`) |
| `viewport/lookdev_pass.py` | `occlusion` (default on; dev switch `MIRAI_LD_NO_OCCLUSION=1` for comparison images), `occlusion_maps()`, `program_key(..., occlusion)` → 18 values, `draw(..., occlusion=FillRimMaps)` binds the atlas on unit 15 and unbinds it; released with the pass |
| `viewport/viewport.py` | `_occ_sample(k, N)`: direction k of the fill's and the rim's disc (`key_cap_directions`, the key's Vogel spiral, cached per lights / sizes / N) and which are lit; `_refine_step` passes it with the key sample; `_render_lookdev` updates the atlas after the sample's key map and draws the skins' `OCCLUSION` variant; `_lookdev_programs` / `prepare_lookdev` / `lookdev_prepare_needed` compile the variant and create the atlas on the room's entry when a jittered-key tier is reachable (I-10) |
| `experiments/lookdev_occlusion/stage3_check.py` (new) | the image check below |
| `experiments/lookdev_progressive/probe.py` | `--rows s2` adds Maximal under Dramatic without / with the occlusion per view (`occlusion_rows`) |

#### 15.17.2 Choices made here (`PROVISIONAL`) and where the build differs from the proposal of 2026-12-15

| # | Proposal (chat, 2026-12-15) | Built | Why |
|---|---|---|---|
| O-1 | the wrap's excess past Lambert takes the point's „openness“ (the reference's rule), from one environment direction per sample: 2–3 extra depth passes | the wrap's excess takes the light's own map **at the lifted point** – the key's rule (AD-039 §16.7); **one** atlas pass per sample for both lights | the openness needs a sphere of directions: with 16 samples about 8 per hemisphere, hard maps → visible steps in the cavities, and a per-sample weight above 1 clips in the 8-bit sample. The lifted lookup closes Manu's two cases (a point inside the mouth or behind the head stays in the head's shadow when lifted). Cost: the lift lets a little wrap light through, as for the key (4–5 % of the key's light in nostril / mouth corner, experiment 2026-12-02) |
| O-2 | — (column 3 also occludes the environment) | the environment (SH9 + cube) is **not** occluded | Manu's card names fill and rim; the environment's occlusion is the HDRI step's (the same per-sample route with an environment direction set) |
| O-3 | — | the eyes keep fill and rim unoccluded (eye shader unchanged) | the eye socket changes ≤ 2.3 / 255 with full occlusion (experiment 2026-12-02); the eye pins stay. **Superseded 2027-01-02 (AD-039 §29):** on the eye itself it is up to 116 / 255; the samples now occlude fill, rim and environment there |
| O-4 | — | fill / rim direction k = the key's spiral index k on their own discs | deterministic, no texture; correlation with the key's direction has no visible pattern (different discs) |
| O-6 | — | the occlusion rides on the jittered key: when the idle ceiling drops the jittered key (§15.14.6), fill and rim are unoccluded again | no own knob in `IDLE_DROPS`; the container's probe run dropped the key (llvmpipe, 106 ms > 100 ms), so its occlusion rows carry no information |
| O-5 | — | no NumPy twin | the rule is the key's (`ld_key_shadowed`'s twin covers it); `tests/test_gl_lookdev_occlusion.py` checks it in GL against the key's shadow |

#### 15.17.3 Tests and image check (container, llvmpipe, 2026-12-21)

- `tests/test_gl_lookdev_occlusion.py` (5): an empty atlas = the sample without `OCCLUSION` (≤ 1 / 255); a fill at the
  key's direction loses exactly the pixels a key there shadows (IoU ≥ 0.98, eye taken out per O-3) and never brightens
  one; the atlas renders once per refinement for size-0 lights, 16 times for soft ones, never for unlit ones and never
  in the working frame; a soft fill's refined loss lies between none and the hard fill's; program key and sources.
- `tests/test_gl_lookdev_stage3.py::test_the_samples_programs_and_map_are_prepared_on_entry`: the atlas and the
  `OCCLUSION` program exist after the room's entry; a whole refinement compiles and creates nothing.
- Image check (`stage3_check.py`, Maximal 16 samples, 768 × 576; sheets in
  `/mnt/project-files/verdeckung_fill_rim_2026-12-21/` of the project, not checked in): **no pixel brighter in any
  image**; Gollum_Head_08 as saved (fill / rim off): unchanged; Dramatic face: 59 905 px darker by > 8 / 255 (max 128),
  the fill's cast shadow beside the nose and over the cheek, the rim gone from the far cheek and ear; Soft Studio: small
  (mean −0.6 / 255); Gollum_Head_09_angry_test (jaw open), face: the mouth's interior and tongue dark under Dramatic
  (max −145 / 255), slightly darker even in its saved studio (fill / rim on there).

Runs (container, llvmpipe): every `tests/test_gl_*.py` in its own xvfb process (41 files) 559 passed, 1 skipped (after
the §15.17.5 fix of `tests/_lookdev_keys.short` for 18-value keys; the first run had missed
`test_gl_lookdev_quality.py::test_entwurf_draws_no_shadow_and_a_tier_change_compiles_nothing`); the
other files in 3 shards 9,238 passed, 13 skipped, 1 failed - `test_face_mesh_reference.py::test_the_frozen_object_sculpts_and_saves`,
failing identically on `main` 41a3f06 (not this change); `experiments/lookdev_progressive/tests` and
`experiments/lookdev_occlusion/tests` 71 passed, 1 failed - `test_occ_gl.py::test_terms_add_up_to_today`, failing
identically on `main` (the experiment's term split predates AD-049).

Not measured: the cost on the reference PC (below). Estimate [E]: one depth pass of the casters per sample for both
lights (the key map's pass, 0.5–1.2 ms alone [M-RPC], but §15.13.4's sample cost more than its pass predicted) plus 18
more compare fetches per pixel; time to „Fertig“ ≈ +0.1 … +0.6 s; VRAM +8 MiB. Hard fill and rim (size 0) render the
atlas once per refinement.

#### 15.17.4 Reference-PC run and practical test

Run (about 2 minutes; NVIDIA „Maximale Leistung bevorzugen“, repository root, `.venv312`):

```
python experiments\lookdev_progressive\probe.py --rows s2 | Tee-Object -FilePath lookdev_occlusion_s2.txt
```

The new rows „S-2 occlusion Dramatic ohne / mit“ per view: expected the „mit“ row's sample GPU p50 a few ms above
„ohne“, the same 16 samples, tick ≤ 100 ms (§15.14.6), „atlas renders“ = 16 per cycle when Dramatic's fill / rim are
soft, 1 when hard.

Praxistest (etwa 15 Minuten; LookDev, „In Ruhe verfeinern“ an, Ruhe-Qualität Maximal):
1. **`scenes/Gollum_Head_08.mirai.json`, deine Einstellung:** nach „Fertig“ wie vorher (Fill und Rim sind dort aus).
2. **Preset Dramatic, Nahansicht:** beim Bewegen wie bisher; nach „Fertig“ fällt der Fill nicht mehr durch die Nase
   auf die abgewandte Wange, der Rim nicht mehr durch den Kopf auf Nasenflügel und Ohr. Fill- und Rim-„Weichheit“
   größer stellen: der Rand ihres Schattens wird weich.
3. **Gollum_Head_09_angry_test (Kiefer offen) oder Kiefer „Öffnen“ in deiner Szene, Dramatic und deine Einstellung mit
   Fill und Rim an:** nach „Fertig“ ist das Mundinnere (Zunge, Rachen, Innenseite der Zähne) nicht mehr von Fill und
   Rim beleuchtet. Ist das so, wie du es auf den Tafeln (Spalte 3 / 4) gemeint hast?
4. **Augen:** unverändert (sie bekommen Fill und Rim weiter unverdeckt – sag, wenn dir das auffällt). *Überholt seit 2027-01-02: AD-039 §29.*
5. **Vergleich ohne Verdeckung** (nur zum Vergleichen): App mit `set MIRAI_LD_NO_OCCLUSION=1` starten.

#### 15.17.5 Follow-up — the jittered-key ceiling at 200 ms (2026-12-21)

**Observed (Manu, 2026-12-21, maximised window, close up, Rim alone, mesh closed):** the mouth's interior still lit;
the status line read „Maximal 64 (ohne Wandernder Key: 159 ms …)“, with Maximal 112 ms - the ceiling (100 ms, §15.14.6)
had dropped the jittered key, and the occlusion with it (O-6): the image was the one from before §15.17. Whether the
atlas pass alone pushes the sample over 100 ms is not yet known (Manu's number without occlusion,
`MIRAI_LD_NO_OCCLUSION=1`, is open).

**Decision:** Manu, 2026-12-21: „ok, nehmen wir 200. Den Ruckler müssen wir in Kauf nehmen bei der alten Grafikkarte“.

**Built:** `IDLE_CEILING_KEY_MS = 200` (Maximal, Maximal 64 / 128; Hoch keeps 50 ms). Cost accepted: the first frame
after a move during a refinement may take up to ≈ 0.2 s; at 112 ms per sample Maximal reaches „Fertig“ in ≈ 7 s,
Maximal 64 in ≈ 29 s (25 % duty). Test: `tests/test_lookdev_quality.py::test_the_jittered_key_tiers_have_a_200_ms_ceiling`.

Practical test: as §15.17.4 step 3 in the same view - the status line without „ohne Wandernder Key“, after „Fertig“ the
mouth's interior dark under the rim alone.

### 15.18 Fill and rim through thin parts in Stage-3 samples (proposed and BUILT 2026-12-21, §15.18.1)

**Asked / decided (Manu, verbatim):** 2026-12-21, „Das Rimlight hat bisher keine Auswirkung auf "Durchscheinen" oder?“
– answered: no, the skin's backscatter (S4 `THICKNESS`, or M1's proxy) reads only the key's direction, colour and map
(`lookdev_shaders.py`, the `THICKNESS` block); „ja, bitte“ (plan it); on the card „Wann soll der Rim auf der Haut
durchscheinen?“: **„Nur in Ruhe“**. The build waits for Manu's „los“, and should follow his §15.17.5 test (does the
occlusion now hold close up?). Manu said „los“ 2026-12-21 (before that test); built the same day, §15.18.1.

**Kurzfassung (Deutsch):** In den Ruhe-Proben bekommen Fill und Rim dasselbe Durchscheinen wie der Key: wie dick die
Haut zwischen Licht und Punkt ist, liest jede Probe aus der Fill-/Rim-Tiefenkarte, die es seit §15.17 gibt. Material-
Werte (Durchscheinen, Farbe, Durchscheinen-Map) gelten für alle drei Lichter. Das Arbeitsbild bleibt wie heute; nach
„Fertig“ leuchten Ohren und Nasenflügel gegen einen Rim von hinten.

**M1:** exists – S4 thickness (AD-039 §7 / §19: raw depth of the key's map on unit 7 through a compare-off sampler
object, `ld_key_transmission` with the §19.6–§19.8 opening / edge / facing rules), the translucency map (§10), the
§15.17 atlas (fill / rim depth per sample, compare mode on unit 15). Tried and rejected: M1's view-rim proxy (replaced
by S4). Nothing has ever been built for fill / rim.

**Proposal [P]:**
1. A define `OCC_THICKNESS` (only with `OCCLUSION` and `THICKNESS`): the atlas bound a second time on **unit 16**
   through a compare-off sampler object (as `KeyShadow.bind_raw`); the reference PC reports 32 fragment units
   (`experiments/lookdev_gpu_probe/RESULTS_REFERENCE_PC_2026-11-13.md`), `lookdev_features._texture_units` raised to
   cover 16. (Correction of a remark in chat 2026-12-21: unit 15 is not the last free unit.)
2. `ld_occ_transmission(i, p, face_l)` = `ld_key_transmission`'s rules on half i of the atlas (the same scale, edge and
   facing constants); the backscatter term becomes Σ over key, fill, rim of `transmission_i × max(−n·l_i, 0) ×
   colour_i`, times the material's backscatter value / colour / map as today. Fill and rim keep their own colour; no
   new material value.
3. The key's part is unchanged (the working frame and Hoch bit for bit as before; the pins hold).
4. Cost [E]: 4 raw fetches per light per pixel in a sample (8 more), no extra pass (the atlas exists). Measured in the
   probe's `S-2 occlusion` rows.

**Not in scope:** the working frame (Manu: „Nur in Ruhe“); the eyes; the environment; a per-light translucency
strength.

**Tests:** a GL test with a thin slab between a rim from behind and the camera: the sample with `OCC_THICKNESS` adds
light only on the slab's far side and only where it is thin (the key's S4 tests as the pattern); no change with fill /
rim off; the image check (`stage3_check.py`) with a rim-only row on Gollum's ears.

**Test points for Manu (Deutsch):** Rim allein von hinten, Material mit Durchscheinen > 0: nach „Fertig“ leuchten
Ohrmuschel und Nasenflügel in der Rim-Farbe; beim Bewegen nicht (wie gewählt). Dicke Stellen (Hals, Hinterkopf)
bleiben dunkel.

#### 15.18.1 Build note (2026-12-21)

**Built [M]** on branch `claude/fill-rim-occlusion`:
- `lookdev_shaders.LD_OCC_THICKNESS_SRC` (`ld_occ_thickness(i, p)`, `ld_occ_transmission(i, p, face_l)`): S4's lookup
  (four raw texel fetches, bilinear + farthest) on half i of the atlas, clamped to that half, then the same
  `LD_THICKNESS_EDGE` / `LD_THICKNESS_FACE` / `LD_THICKNESS_SCALE` rule as `ld_key_transmission`. A point outside a
  half's frustum transmits nothing. The `OCC_THICKNESS` body block adds, after the key's backscatter,
  Σ fill / rim `colour × on × max(−n·l, 0) × transmission` × the translucency map × `u_backscatter` × its colour ×
  albedo. `skin_sources(..., occ_thickness=True)` raises without `occlusion` and `thickness`.
- `OCC_RAW_UNIT = 16`; `FillRimMaps.bind_raw` (the inherited compare-off sampler object) on it; `uniforms()` adds
  `u_ld_occ_depth` and `u_ld_occ_range` (2 R, as the key's map).
- `LookdevPass.program_key(..., occ_thickness)` appends True to the 18-value occlusion key (19 values), only with the
  thickness; `draw` and `Viewport._lookdev_programs` set it when the thickness is on and
  `lookdev_occlusion.raw_unit_available()`.

**Deviation [D] from item 1:** `lookdev_features._texture_units` is NOT raised to 17 units. It gates the whole P3 set
(a 16-unit GPU would lose every effect); instead `raw_unit_available()` (`GL_MAX_TEXTURE_IMAGE_UNITS` > 16, cached per
process) drops `OCC_THICKNESS` alone. The reference PC reports 32, so there it is on.

**Tests [M]** (`tests/test_gl_lookdev_occlusion.py`, now 7): the S4 slab / block scene with the rim straight behind and
the key at 0 - the slab's front face reaches mean 91 / 255 in a sample with `OCC_THICKNESS`, the 0.8 block stays ≤ 2,
occlusion off or the rim off leaves both ≤ 2; the 19-value key and the sources (pure). All 41 `test_gl_*` files green
in the container (llvmpipe).

**Image check [M]** (`experiments/lookdev_occlusion/stage3_check.py`, now three images per row: without occlusion /
occlusion only / + translucency; new studio „Nur Rim“). Manu's Gollum scenes save the head skin's „Durchscheinen“
(backscatter) at **0.0**: no light shines through it, the key included (key translucency on / off identical in a
probe). Manu, Dramatic and Soft Studio rows: the translucency changes ≤ 8 / 255 (only teeth and tongue materials have
backscatter > 0). „Nur Rim“ with the skin at 0.15 (Creature Skin's preset value): 998 / 2,418 / 5,852 pixels brighter
by > 2 / 255 (max 22 / 11 / 16) on Head_08 „manu“, Head_08 „face“, Head_09 „face“ - the ear's rim and the head's
silhouette; never darker anywhere; the occlusion alone still never brightens. Sheets in
`/mnt/project-files/durchscheinen_fill_rim_2026-12-21/`.

**Cost [E]:** 8 raw fetches more per pixel in a sample, no extra pass. Unmeasured on the reference PC (the probe's
`S-2 occlusion` rows include it).

**Praxistest (Deutsch):** Kopf-Material mit „Durchscheinen“ > 0 (z. B. 0,15–0,4; in Manus Szenen steht es auf 0,0),
nur Rim an, Rim von hinten auf das Ohr: nach „Fertig“ leuchten Ohrmuschel und Nasenflügel leicht in der
Durchscheinen-Farbe; beim Bewegen nicht. Hals und Hinterkopf bleiben dunkel.

### 15.19 A slow sample in bands instead of no jittered key (2027-01-02)

**Report (Manu, 2027-01-02, maximised window, close up) [O]:** „In Close-Ups wird ohne wandernder Key gerendert.“ The
status line read „Maximal 64 (ohne Wandernder Key: 243 ms …)“: the sample passed the 200 ms of §15.17.5, so the ceiling
dropped the jittered key, and with it the occlusion of fill, rim and environment on skin and eyes (O-6, AD-039 §29 E29-3).
How much of the 243 ms the eye's new maps (AD-039 §29) add is not measured.

**Cause:** the ceiling guards how long one block of GPU work holds the app (Manu accepted up to 200 ms), but it measured
a whole sample and answered by changing the image. The sample need not be one block.

**Built (`PROVISIONAL` values):**
- A jittered-key sample that took more than the ceiling (200 ms) is drawn in horizontal bands by scissor, one band per due
  tick: about `BAND_MS` = 100 ms each, at most `MAX_BANDS` = 8 (243 ms → 3 bands of about 80 ms). Each band is added
  to the mean with its sample's weight; the sample counts with its last band. The maps render once, with the first band.
- The pace per sample stays (§15.3, one sample per at most 300 ms), up to `BAND_DUTY` = 80 % of the GPU.
- While sample 0's bands arrive the last working frame stays (its depth is sample 0's). Without a stored frame of this very
  view sample 0 is one piece.
- The ceiling drops the jittered key only when eight bands would each exceed 200 ms (a sample above 1.6 s). Hoch, and
  Maximal after the drop, keep their limits. Without a GPU timer nothing changes.

**Known:** the first sample measured after entering a close-up is still one piece (its cost is not known before), so one or
two pauses of about its length remain, as before. Assumption [H]: the time is fragment work, which the scissor divides;
vertex work repeats per band.

**Tests (llvmpipe):** `tests/test_gl_lookdev_bands.py` - the mean in 3 bands equals the mean in whole samples bit for bit,
image and depth too, same number of map renders; the last frame stays during sample 0; an input in the middle starts again; a
room whose samples cost 243 / 900 ms keeps the jittered key (3 / 8 bands), 2000 ms drops it. `tests/test_lookdev_quality.py`.

**Practical test (Manu, reference PC) [O]:** dieselbe Nahansicht, Maximal 64: loslassen und warten. Erwartet: kein „ohne
Wandernder Key“ mehr, „Verfeinern n/64“ läuft durch bis „Fertig“. Sind waagerechte Streifen zu sehen, während es verfeinert?
