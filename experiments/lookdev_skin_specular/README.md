# LookDev: Hautglanz in Stufe 3 – Audit und Bildvergleich (2026-12-15)

**Status:** Experiment, kein Production-Code. Basis `main` @ `4c0e6b5` (AD-040 §15.13, Stufe 3 gebaut).
**Kein Eingriff in `src/`, Production-Shader, `tests/`, Pins, Szenenformat oder Szenen.** Alle Varianten sind ein
Shader-Patch, der nur im eigenen Prozess lebt (`spec_glsl.py`, jeder Anker wird geprüft). Q-LD3B-4 bleibt offen,
die Entscheidung liegt bei Manu.

## Kurzfassung (Deutsch)

- **Ursache:** Stufe 3 ersetzt die Lichtscheibe des Keys durch 16 (bis Größe 0.45) bzw. 32 feste Punktlichter. Jeder
  Punkt erzeugt seinen eigenen scharfen GGX-Glanz. Liegen die Punkte weiter auseinander als die Breite der Glanzkeule,
  sieht man sie einzeln: „gesprenkelt“. Das ist **zu wenig Abtastung für eine schmale Keule**, kein Energie-, Normierungs-
  oder Akkumulatorfehler: Die Glanz-Energie stimmt in allen Sätzen auf ±3 % mit der Referenz, und der 8-Bit-Akkumulator
  von Production ändert nichts messbar (`Stufe3-acc` = `Stufe3`).
- **Wann es sichtbar wird:** Mit dem gespeicherten Gollum-Material (Rauheit 0.65) ist Stufe 3 schon nah an der Referenz
  (0.6–2 % Glanzfehler). Bei glänzender Haut (Test-Rauheit 0.35) wächst der Fehler auf 8 % (Key 0.45) und 14–16 %
  (Key 1), mit unregelmäßiger Rauheit auf 15–34 %. Am stärksten auf großen, glatten Flächen, weil dort jeder Punkt eine
  saubere Kopie bleibt; auf unebener Haut zerfällt jeder Punkt in viele kleine Glanzstellen, das wirkt eher wie Hautstruktur.
- **Mehr Proben (A)** hilft wirklich (128 statt 16: 8 % → 1 %), kostet aber 4- bis 8-mal so lange bis „Fertig“.
- **Glanz getrennt vom Schatten abtasten (B)** – pro Probe bleibt alles wie heute (ein Schatten, ein Diffus-Licht), nur der
  Glanz des Keys wird im Shader an 4 oder 8 Punkten der Scheibe ausgewertet – bringt fast die Qualität von 64–128 Proben
  bei **gleicher Probenzahl**. Geschätzte Mehrkosten pro Probe auf der 9800 GTX: etwa 2–8 % (4 Punkte) bzw. 5–19 %
  (8 Punkte). Unregelmäßige Glanzstellen bleiben erhalten, weil weiter das echte GGX der Haut gerechnet wird.
- **Analytisch (C, „repräsentativer Punkt“)** ist billig, aber deutlich falsch (17–37 % Fehler, Energie bis +30 %).
- **Verbreitern pro Probe (D)** glättet die Flecken ohne Kosten, macht den Glanz aber weicher und dunkler als die
  Referenz; nur bei Key 1 auf glänzender Haut besser als heute. B+D (B plus leichte Verbreiterung jedes Glanzpunkts) hilft nur
  bei Key 1 (unregelmäßig 10.8 → 6.0 %), bei kleinen Keys ist es minimal schlechter.
- **Nebenbefund:** Der Glanz im Arbeitsbild (beim Bewegen, `ld_lobe`) hat nur 14–50 % der Energie des echten
  Scheibenglanzes und ist viel breiter. Beim Übergang zu „Fertig“ wird der Hautglanz deshalb heller und kompakter. Das ist
  keine Folge der Flecken, sondern eine eigene Frage (siehe unten).
- **Empfehlung:** B (Glanz getrennt, 4 Punkte pro Probe, Probenzahl bleibt 16/32). A nur, falls Manu längere Wartezeit
  akzeptiert. C und D nicht. Entscheidung: Manu.

## Diagnosis (English)

Code path (`main` @ `4c0e6b5`): `lookdev_shaders.py` – `ld_specular_dual` (light 0 through `ld_direct_dual`) and the
key's shadow block, which subtracts `(1 - vis) * ld_direct_dual(...)` for the same term. `ld_direct_dual` mixes two GGX
lobes (roughness × 0.75 and × 1.3, 0.85 / 0.15); each lobe goes through `ld_lobe(r, size) = sqrt(min(r² + size, 1))`,
i.e. alpha + size. In a Stage-3 sample `u_ld_light_size[0] = 0`, so each sample is a plain point-light GGX at the
sample's direction (`key_sample_frame`, `key_cap_directions`: production's fixed Vogel set; colour × 2 / (1 + cos σ)).

1. **Sample count vs. lobe width (the cause).** The sharp lobe's half width at half maximum is ≈ 0.64 α (α = (0.75 r)²)
   in half-vector angle; a step δ between neighbouring disc samples moves the mirror normal by δ / 2. With N samples on a
   disc of half angle σ (sin σ = size × sin 40°) the step is ≈ σ √(π / N). The ratio step / HWHM (`spec_math.spacing_ratio`):

   | roughness | key 0.25 (16) | key 0.45 (16) | key 1 (32) |
   |---|---:|---:|---:|
   | 0.65 (Gollum as saved) | 0.23 | 0.43 | 0.72 |
   | 0.35 (glossy test) | 0.81 | 1.47 | 2.47 |
   | 0.20 | 2.47 | 4.49 | 7.55 |

   Above ≈ 1 the samples' highlights separate. Halving the ratio needs 4 × the samples.
2. **Distribution.** The Vogel spiral is already a near-optimal stratification of a uniform disc; the point variants'
   error falls ~1/N (NumPy, `analysis.py`). The set is fixed (the same 16 points every time), so the residual is a stable
   pattern, not noise that more frames would average. No distribution of 16 whole-frame directions removes it.
   BRDF importance sampling is impossible per frame: one render has one key direction for every pixel; it only exists
   inside the shader – which is option B.
3. **BRDF.** The dual lobe behaves as designed; the 0.85 sharp lobe makes the spots. `MIN_DIRECT_ROUGHNESS` (0.03) is
   irrelevant at skin roughness. Specular AA (`SPEC_AA_K` × normal-derivative variance) widens lobes where the surface
   bends quickly: one reason irregular areas hide the pattern while broad smooth ones show it.
4. **Energy / normalisation.** Measured key-specular energy against REF over all skin pixels: Stage 3 0.99–1.03 in all 36
   sets. The 2 / (1 + cos σ) scale is correct for the highlight too (radiance × solid angle / N).
5. **Accumulation.** RGBA16F, each sample from the 8-bit tone-mapped frame, sRGB-decoded and un-toned (cap 0.996 →
   L ≤ 249). Simulated per sample: skin error identical to the float mean within 0.01 / 255. Not a factor.
6. **Roughness map.** It multiplies roughness before the specular AA. Lower values narrow the lobe and raise the ratio
   above; it can only hide the pattern by making skin rougher – the brief's point.
7. **Side finding – interactive vs. refined highlight.** `ld_lobe` adds the key's *size* (0..1) to α, while the disc's
   half angle is asin(0.64 size): at size 1 the interactive lobe is α + 1 (fully rough) against a 40° disc. Measured
   energy of the interactive highlight relative to the disc: 0.14–0.50 (manu view), 0.38–0.98 (face). The refined
   (Maximal) frame therefore shows a brighter, more compact skin highlight than the working frame at the same material.

## The experiment

| File | What |
|---|---|
| `spec_math.py`, `analysis.py` | NumPy with production's twins (`lookdev_optics.direct_specular`, `ld_direct_dual`): a patch of normals (broad smooth / bumpy + roughness noise), roughness 0.65 / 0.35 / 0.2, key sizes 0.25 / 0.45 / 1, REF 2048 points. Diagnosis table, convergence |
| `spec_glsl.py` | In-process patch of the skin fragment: the key's specular (both places) through `xs_key_spec`, the form picked by uniforms (one program for all variants); spec-only output; a test-only world-space roughness noise (0.55..1.45) |
| `compare_gl.py` | Through the real LookDev pass on `scenes/Gollum_Head_08.mirai.json` (read only): Stage 3 as production draws it (whole key per sample, size 0, own 1024² map, S9 off, eyes shown with the SOFT_CENTRE highlight, Q-LD3B-6), linear RGBA32F capture, production's tone twin. Built on `lookdev_progressive` (E-5) and its eye patches |
| `make_sheets.py` | Manu's sheets from the frames |

Setup: the studio as saved (Dramatic, key 60° / 36°, 2.2, 4800 K, fill and rim off), SubD 1, effects as saved except
S9. Materials (skin only, in process): `gespeichert` (roughness 0.65, specular 0.51 as saved), `glaenzend` (roughness
0.35), `unregelmaessig` (0.35 × noise). Key sizes 0.25 / 0.45 / 1. Views `manu` (shadow side, −35°), `framed`
(run 1), `face` (run 2). REF: 256 point directions (512 at size 1), each with its own render and map. Camera jitter off
everywhere (it only changes the edges).

Variants (N = production's 16 / 32):

| Name | What changes | Renders |
|---|---|---|
| `Stufe3` | production | N |
| `Stufe3-acc` | the same, averaged through production's 8-bit / untone path | N |
| `A64`, `A128` | production with 64 / 128 key samples | 64 / 128 |
| `B-M4`, `B-M8` | per render the key's specular is the mean of M directions (render k: the k-th interleaved subset of the N·M Vogel set), × that render's visibility; diffuse and shadow unchanged | N |
| `B-M4-lokal`, `B-M8-lokal` | as B, the M directions on the render's own cell (a cap of 1/N of the disc around its direction) | N |
| `B-M4+D`, `B-M4-lokal+D` | B with each direction's lobe widened in quadrature by its share (tan ρ of 1/(N·M)) | N |
| `D-Zelle` | each sample's lobe widened in quadrature by its cell, √(α² + tan² ρ_N) | N |
| `C-RP` | representative point on the whole disc (Karis 2013, α + 0.5 tan σ, (α/α')²) | N (no difference per render) |
| `Interaktiv` | the interactive frame's `ld_lobe` highlight around the central key | N |

Metrics (per set, against REF): `key-spec rmse` – the isolated key highlight × visibility, RMS error on the pixels where
REF's highlight exceeds 10 % of its peak, in % of the peak (99.7th percentile in run 1, 99.9th in run 2); `energy` – the
highlight's sum over all skin pixels / REF's; `skin mae` – the shaded skin, display luminance /255 (dominated by the 16 /
32 hard maps' shadow steps, which B, C and D do not change).

### Results [M-C, container, llvmpipe – images valid, no time is]

Key-specular RMS error in % of the peak, mean of the two views per row (run 1: manu + framed; run 2: manu + face):

| material, key size | Stufe3 | A64 | A128 | B-M4 | B-M8 | B-M4-lokal | B-M8-lokal | D-Zelle | C-RP | Interaktiv |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| gespeichert 0.25 | 0.6 | 0.2 | 0.1 | 0.2 | 0.2 | 0.5 | 0.9 | 0.9 | 9.6 | 26.5 |
| gespeichert 0.45 | 1.1 | 0.3 | 0.1 | 0.6 | 0.7 | 1.0 | 1.4 | 2.1 | 15.3 | 32.9 |
| gespeichert 1 | 1.9 | 1.0 | 0.5 | 3.6 | 3.4 | 1.7 | 1.9 | 3.5 | 28.5 | 33.0 |
| glänzend 0.25 | 2.5 | 0.7 | 0.4 | 0.8 | 0.7 | 2.3 | 2.8 | 5.5 | 21.6 | 44.5 |
| glänzend 0.45 | 8.0 | 1.4 | 0.8 | 1.9 | 1.9 | 4.6 | 4.7 | 9.3 | 26.1 | 48.2 |
| glänzend 1 | 16.0 | 9.5 | 4.0 | 7.1 | 5.5 | 6.3 | 5.0 | 10.5 | 37.4 | 45.7 |
| unregelmäßig 0.25 | 4.4 | 1.1 | 0.6 | 1.3 | 1.0 | 3.4 | 3.7 | 6.7 | 23.0 | 45.8 |
| unregelmäßig 0.45 | 15.8 | 3.8 | 1.9 | 4.1 | 2.6 | 6.3 | 5.6 | 10.5 | 27.8 | 48.1 |
| unregelmäßig 1 | 33.6 | 23.7 | 12.2 | 13.5 | 8.0 | 10.8 | 7.3 | 12.1 | 36.9 | 45.6 |

(B-*-lokal from run 2; all other columns from run 1. Stufe3 agrees between the runs within 2 points.)

Energy (highlight sum / REF): Stufe3, A, B-lokal 0.99–1.03 everywhere; B spread **0.90–0.96 at key 1** (the spread
subsets pair a render's visibility with directions far from it – highlight and shadow decorrelate where the head shadows
itself); D 0.92–1.03; C 0.72–1.32; Interaktiv 0.14–0.98.

B+D (run 3, `B-M4-lokal+D`, manu + face; `B-M4+D` in run 1): against `B-M4-lokal` it helps only at key 1 (glossy
6.3 → 5.2 %, irregular 10.8 → 6.0 %) and costs 0.1–0.6 points at key ≤ 0.45; energy 0.97–1.02.

NumPy (`analysis.py`, patch, REF 2048) agrees: e.g. glossy 0.35, key 1: Stufe3 10.8 %, A128 1.8 %, B-M8 1.0 %, D 9.7 %,
RP 23.7 %, interactive 47.6 %.

### Performance [estimates for the GeForce 9800 GTX; nothing here was measured on it]

Anchors measured on the reference PC [M-RPC]: one Stage-3 whole-key sample renders in 7.5–18.1 ms GPU (its depth pass
1.9–2.1 ms), wall 17.7–30.3 ms per sample (`lookdev_progressive/RESULTS_REFERENCE_PC_2026-12-01.md`, E-4); the area-
diffuse variant C16 (16 wrap evaluations per light, 4 calls per pixel) cost +2.1 ms (cage, framed) to +8.0 ms (SubD 1,
face) at 1024 × 768 (`lookdev_diffuse_area/RESULTS_REFERENCE_PC_2026-11-24.md`) – ≈ 0.03–0.13 ms per extra cheap
evaluation per pixel. One dual-lobe GGX evaluation is ≈ 3–4 such evaluations (two lobes, two square roots, Schlick).

| Option | Extra per sample (1024×768) | To „Fertig“ (16 / 32 samples today ≈ 0.8–1.5 / 1.3–2.6 s) | Memory, targets | Shader |
|---|---|---|---|---|
| A 64 | 0 | ≈ 4 × (≈ 2.2–4.9 s) | none | none |
| A 128 | 0 | ≈ 8 × (≈ 4–9.5 s), fan longer | none | none |
| B M = 4 | +3 GGX ≈ +0.3–1.5 ms (≈ +2–8 %) | +2–8 % | 4 × vec3 uniforms | one define for sample draws (like SOFT_CENTRE), compiled on entry (I-10) |
| B M = 8 | +7 GGX ≈ +0.7–3.5 ms (≈ +5–19 %) | +5–19 % | 8 × vec3 | same |
| C RP | ≈ +0.1 ms | ±0 | none | one define |
| D | ≈ 0 | ±0 | none | a uniform (or define) |

At 1920 × 1080 the per-pixel parts grow ≈ 1.7× (C16 measurement). Every option keeps a sample far below the 50 ms
refinement ceiling (worst sample wall 30.3 ms + ≤ 6 ms). B must evaluate the key's specular **once** and reuse it in the
shadow block (production evaluates `ld_direct_dual` for light 0 twice); naive patching like this experiment doubles B's
cost. The quality manager's order (`IDLE_DROPS`) and the interaction budget are untouched by B, C, D; A changes only N.

### Comparison

| | Look on broad smooth skin | Irregular gloss kept | Accuracy vs REF | Cost | Complexity |
|---|---|---|---|---|---|
| A (more samples) | coherent from 64 (key ≤ 0.45), 128 still faint pattern at key 1 on glossy skin | yes (true GGX) | best | 4–8 × the refinement time | trivial (constants) |
| B (specular decoupled, M points) | coherent; at key 1 on very glossy skin a faint ripple remains | yes (true GGX at every point) | ≈ A64 at 16 renders | +2–19 % per sample | small: one define, a uniform array, the key spec once |
| C (RP) | smooth, but a flat disc with a hard rim; too bright or too dark | yes | poor (17–37 %) | ≈ 0 | small, but tuning without ground truth |
| D (cell widening) | smooth, softer and dimmer than REF | partly (washes small glints) | worse than today at key ≤ 0.45 | 0 | trivial |
| Interactive lobe for refined frames („old“) | a broad glow, not a softbox | – | 26–48 % off, energy 14–50 % | 0 | – |

### Recommendation

**B, M = 4, local or spread subsets settled in the build** (spread: better at key ≤ 0.45; local: keeps the energy at
key 1 where spread loses 4–10 %), **sample count unchanged (16 / 32)**. If the faint ripple at key 1 on very glossy
skin matters, the free per-point widening (B+D) at key sizes above 0.45, or M = 8 there (≈ +5–19 % per sample), rather
than more whole samples. No C, no D, no return to `ld_lobe` for
refined frames. A stays the simple fallback if Manu prefers a longer wait over a shader variant.

Separately, for Manu (not part of the patchiness): should the working frame's highlight (`ld_lobe`) move closer to the
refined disc highlight, so the skin does not visibly brighten when „Fertig“ arrives? That is an Intent question; this
study changes nothing there.

### Run 4 - the build's assigned sets (2026-12-15, after Manu's decision)

Manu, 2026-12-15: „Wir geben beide Varianten frei – B als effizienten Standard und A64/A128 als bewusst zuschaltbare
höhere Qualitätsstufen“ - built as AD-040 §15.14. The build splits the Vogel set of N × 4 directions into N sets of 4
near each sample (`lookdev_optics.key_spec_sets`, „assigned“): every direction once, like spread subsets, but local,
like local ones. Variant `B-M4-zugeordnet` here (the experiment's in-process patch with the production sets), both
views, all three materials, against REF 256 / 512 [M-C, llvmpipe]
([metrics](assets_2026-12-15/metrics_run4_zugeordnet.json),
[zoom glossy](assets_2026-12-15/zugeordnet_zoom_manu_glaenzend.png),
[zoom irregular](assets_2026-12-15/zugeordnet_zoom_face_unregelmaessig.png)):

| Key-spec RMSE % of peak (mean of views) | key 0.25 | key 0.45 | key 1 |
|---|---|---|---|
| saved (0.65): Stufe3 → B-M4-zugeordnet | 0.7 → 0.2 | 1.1 → 0.4 | 2.0 → 0.9 |
| glossy (0.35) | 2.5 → 0.6 | 7.9 → 1.4 | 14.1 → 3.8 |
| irregular | 4.8 → 1.1 | 14.8 → 2.7 | 23.4 → 8.9 |

Energy 0.998–1.005 in every case (spread subsets: 0.90–0.96 at key 1). On glossy skin that is about A128's accuracy
(0.4 / 0.8 / 4.0 %) at 16 / 32 samples. Command: `xvfb-run -a python experiments/lookdev_skin_specular/compare_gl.py
--views manu,face --variants Stufe3,B-M4-zugeordnet --out <dir>` (about 25 min in the container).

## Commands (container)

```bash
python experiments/lookdev_skin_specular/analysis.py                       # NumPy, ~3 min
xvfb-run -a python experiments/lookdev_skin_specular/compare_gl.py --quick # function check, ~15 s
xvfb-run -a python experiments/lookdev_skin_specular/compare_gl.py --out experiments/lookdev_skin_specular/out_gl   # run 1, ~55 min
xvfb-run -a python experiments/lookdev_skin_specular/compare_gl.py --views manu,face \
    --variants Stufe3,A128,B-M4-lokal,B-M8-lokal,D-Zelle,C-RP,Interaktiv --out experiments/lookdev_skin_specular/out_gl3  # run 2, ~45 min
python experiments/lookdev_skin_specular/make_sheets.py OUT experiments/lookdev_skin_specular/out_gl3
```

Sheets for Manu: `experiments/lookdev_skin_specular/assets_2026-12-15/` – `vergleich_<view>_<material>.png` (rows key
0.25 / 0.45 / 1; each tile the broadest highlight, top shaded, bottom the key highlight alone, same spot in every column)
(the whole-head `kopf_*` sheets are in the project files only, 3–4 MB each); `metrics_run1..3.json`, `analysis_numpy.json`; `analysis_*_0.35.png` (NumPy patch: columns REF then the variants of `analysis.py`, rows key 0.25 / 0.45 / 1).

A reference-PC timing of B was not run; the numbers above are estimates.
