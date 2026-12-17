# AD-049 — LookDev: the lights' highlight as an area-light integral (LTC) and a filtered cube prefilter

**Status:** **BUILT (2026-12-17, container)** — decided in the handoff of 2026-12-17 (Artist decisions A1 / A2 by Manu,
engineering decisions E1–E6; this AD records them and what the build found). Reference-PC run (§9) and practical test
(§10) open. **One stop point reached (§6): the LTC differs visibly from the brute-force reference at grazing angles** -
reported with images, not tuned.
**Baseline:** `main` @ `babd1be`. **Size:** L (skin shader path, a new GPU resource, the Stage-3 sample path, the cube
prefilter). **Supersedes:** AD-040 §15.14's highlight path (B, `KEY_SPEC_SET`) and §15.15's working-frame lobe for the
skin's highlight (addendum in AD-040 §15.16). **Tags:** [C] measured in the container (NumPy twins, llvmpipe) · [H]
hypothesis / general knowledge.

## Kurzfassung (Deutsch)

- **Glanz von Key, Fill und Rim auf der Haut** ist jetzt das Integral über die Lichtscheibe (Linearly Transformed
  Cosines, „LTC“): eine glatte Fläche in Form des Lichts, **im Arbeitsbild und nach „Fertig“ gleich** – keine Punkte mehr,
  kein Sprung beim Übergang. Ein kleines/hartes Licht bleibt der bisherige scharfe Punkt-Glanz (Größe 0 ist exakt wie
  vorher).
- **Umgebungsspiegelung:** Der Würfel liest beim Vorfiltern das Studio pro Probe passend weich (gefilterte
  Wichtigkeitsabtastung). Die Softboxen erscheinen einmal und weich statt als mehrere scharfe Kopien; gleiche Probenzahl.
- **Gefundene Grenze (bitte ansehen):** An streifenden Stellen (Silhouette, Übergang zur Key-Schattenseite) weicht die
  LTC sichtbar von der exakten Referenz ab – der Glanz läuft dort etwas weicher aus bzw. die Silhouette ist bei rauer
  Haut etwas heller (Bild `ltc_residual.png`). Nicht nachgeregelt: Deine Entscheidung im Praxistest.
- **Vergleich zum alten Weg** über einen Entwickler-Schalter (`MIRAI_LD_POINT_SPEC=1`), nicht in der Oberfläche.
- **Offen:** Messung auf deinem PC (läuft das Arbeitsbild so flüssig wie vorher?) – Befehle in §9.

## 1. Problem

AD-040 §15.14 computed the key's skin highlight in a Stage-3 sample from 4 directions of the sample's share of the disc
(B), A64 / A128 from more samples; the working frame used a widened point lobe (§15.15). On glossy skin with a soft key
the refined highlight still showed dots (128 point highlights of a narrow lobe), and the working frame's highlight was a
different shape from the refined one. Manu (A1, 2026-12-17): one smooth shape showing the light, the same in the working
frame and the finished image. A2: environment reflections „wirken öfters merkwürdig“ - the cube prefilter averaged the
**sharp** studio with 64 Hammersley points, so each softbox appeared as several sharp copies (images §7).

## 2. Decisions (handoff 2026-12-17) and how they were built

| # | Decision | Built |
|---|---|---|
| E1 | Key, fill and rim specular = GGX LTC over a disc facing the shading point; angular radius sin σ = size × `AREA_SIN_MAX`; size 0 = the point evaluation without a discontinuity; dual lobe = two LTC evaluations mixed as today | `LD_LTC_SRC` (`ld_specular_area`), skin define `AREA_SPEC`, every skin variant (single / dual lobe, with / without shadow, Stage-3 samples). Size 0 → `direct_specular` exactly; below size 0.05 a smoothstep fade from the widened lobe (§3.5) |
| E2 | Shadow = analytic unshadowed LTC × visibility; a jittered-key sample: LTC × that sample's visibility; the Heitz 2018 ratio estimator only if needed | the `SHADOW` block subtracts `u_ld_key_area_color × (1 − vis) × LTC`; a sample keeps the frame's whole key in `u_ld_key_area_*` (`frame_uniforms`, kept by `key_sample_frame`), so the samples' mean is LTC × mean visibility. Ratio estimator not added (not needed for the target: the mean visibility is what the refinement converges to) |
| E3 | `KEY_SPEC_SET` / `key_spec_sets` / B obsolete for the highlight; the old path only behind a dev switch; A64 / A128 stay as tiers | `LookdevPass.area_spec` (default True; `MIRAI_LD_POINT_SPEC=1` → False). With it on no `KEY_SPEC_SET` program is compiled and `key_spec_sets` (~80 ms) is not computed. A64 / A128 now refine only the penumbra (the highlight is already exact) |
| E4 | LTC table 64×64 GGX fit (matrix + magnitude / Fresnel) as float textures; licence check, else our own fit; texture-unit budget against GL 3.3 | own fit (§4): `tools/lookdev_ltc_fit.py` → `src/viewport/data/lookdev_ltc.npz`; one 64×128 RGBA32F texture on unit 5 (`LTC_UNIT`). Units in use by a skin draw: 1–4, 6–14 (+5) of 16: fits |
| E5 | Cube prefilter = filtered importance sampling, r_eff from Ω_s = 1 / (N pdf); accept against a high-sample reference; both the 64- and 256-sample cubes | `CUBE_PREFILTER_SRC` / `prefilter_ggx`: `cube_sample_roughness`, `CUBE_FILTER_K = 1.25` (§5) |
| E6 | Every new GLSL function has a NumPy twin + parity tests | `lookdev_optics`: `ltc_lookup`, `ltc_sphere`, `ltc_basis`, `ltc_frame`, `ltc_disc_form`, `ld_ltc_direct`, `ld_ltc_dual`, `ld_specular_ltc`, `ld_key_shadowed(..., ltc=True)`, `cube_sample_roughness`; GPU parity `tests/test_gl_lookdev_ltc.py` |

Assumption checked: the „size“ lights are directional discs in the code (`light_directions`: unit directions; size →
σ through `AREA_SIN_MAX`, the same disc as S8 and Stage 3) - adequate, no change.

## 3. The LTC disc integral

### 3.1 Form

Per light: highlight per unit colour = A × Schlick(f0, v·h at the disc's centre) × S(axis_z, F) × (F / sin²σ) / π, with
the light's radiance colour / (π sin²σ) (the Stage-3 convention: the mean over the disc × 2 / (1 + cos σ)). A = the table's
magnitude (GGX × Smith × N·L with F = 1), F = the form factor of the disc's cone mapped by M⁻¹, S = Heitz & Hill 2017's
horizon-clipped sphere table at the mapped cone's axis.

### 3.2 The disc through M⁻¹

A disc of half angle σ around l is the cone ωᵀ(I − l lᵀ / cos²σ)ω ≤ 0; through M⁻¹ it is an elliptical cone with quadric
Q = Mᵀ(I − l lᵀ / cos²σ)M. In the frame (u1, u2, w = Mᵀl / |Mᵀl|), Q restricted to w's plane is G (the Gram matrix of
M u1, M u2) and its coupling g_i = M u_i · M w; Q's negative eigenvalue −μ solves the secular equation
μ (1 + gᵀ(G + μ)⁻¹G⁻¹g) = det(M)² τ / det G (τ = tan²σ), a cubic. Then F = μ / sqrt(det S (1 + |S⁻¹g|²)), S = G + μ;
F / sin²σ is evaluated in a form finite at τ = 0; the cone's axis = normalize(w − yg1 u1 − yg2 u2), yg = S⁻¹g. Our own
derivation; verified against a brute-force integral of the LTC over the cone [C].

### 3.3 The root

The cubic's largest root in closed form (trigonometric), in μ or in y = t / μ (bounded coefficients) - whichever has the
smaller estimated relative error (where μ lies close to another root on the roots' scale, at grazing glossy cells, the
μ form cancels catastrophically and a GPU's `acos` makes it visible: 6 % axis error on llvmpipe before the y form) - then
2 Newton steps (`LTC_NEWTON`), never below the lower bounds max(t / (1 + |z|²), t − g·z). GPU vs float64 twin over 200k
random inputs: form factor ≤ 1.7e-4, axis ≤ 1.8e-3, one light's highlight ≤ 1.3e-4 (relative to max(value, 1)) [C].

### 3.4 Fresnel

The table's B (the Schlick term's lobe average) is stored but not used: f0 A + (1 − f0) B put up to 2× the light on a
grazing silhouette (the Fresnel averaged over the whole lobe, not at the light). Schlick at the disc centre's half vector
instead: RMSE ≤ 2.4 % of the peak.

### 3.5 Small discs

Size 0 is the point light (`direct_specular`, exact). The LTC's own fit error at a point light (up to 31 % of the peak on
a grazing pixel at roughness 0.6) would jump in at the first size above 0, so below `LTC_FADE_SIZE = 0.05` a smoothstep
fades from the widened lobe (`ld_lobe`, §15.15) to the LTC. Size 1e-4: 0.00 % difference to the point light [C].

### 3.6 Cost reductions

A light whose colour is 0 is skipped (uniform branch); a disc wholly below the horizon (n·l ≤ −sin σ) gives 0 (the
reference too). llvmpipe proxy, SubD 1, Hoch, every effect: the LTC frame +14 % framed / +27 % close against the point
path (before the two skips +52 % / +83 %) - a CPU rasterizer, not the reference PC's GPU (§9).

## 4. The table (E4)

The published LTC tables and fitting code could not be checked for a licence from this session (GitHub scope = this
repository), so the table is fitted here from the published method (Heitz, Dupuy, Hill, Neubelt 2016 §4) against **our**
BRDF (`direct_specular`: GGX, height-correlated Smith, roughness clamped to `MIN_DIRECT_ROUGHNESS`, α = r²):
`tools/lookdev_ltc_fit.py`, NumPy only, ~5 min on 4 cores. Per cell the paper's three-parameter fit around the average
direction, then a free four-parameter matrix [[a,0,b],[0,c,0],[d,0,1]] refined from it and from the previous θ's result
(the paper's form leaves 2–75× the L3 error at grazing angles; `--check` verifies 6 cells). Axes: u = roughness, v =
sqrt(1 − cos θ), θ ≤ 89°. Stored as the forward M / m22 = (a, b, d, e); texture rows 0–63 the matrix, rows 64–127
(A, B, 0, sphere). Data: `src/viewport/data/lookdev_ltc.npz` (~100 KB).

## 5. Cube prefilter (E5)

Each of the N GGX samples (N = V = R) reads `ld_studio(l, r_s)`: Ω_s = 4 / (N D(n·h)), σ = k sqrt(Ω_s / 2π), r_s the
inverse of `ld_studio`'s lobe (TD_SIGMA_SCALE (r²)^TD_SIGMA_POWER = σ), k = `CUBE_FILTER_K` = 1.25 (best of 0.5 / 0.75 /
1 / 1.25 / 1.5 over the four presets). No texel-size floor: the sharp level 0 and the bilinear lookup already cover a
texel. Against 4096 samples of the sharp studio (`experiments/lookdev_area_spec/prefilter.py`, levels 1–6, RMSE /
mean) [C]:

| preset | old 64 | new 64 | old 256 | new 256 |
|---|---|---|---|---|
| Soft Studio | 1.3–7.8 % | 0.7–2.7 % | 0.5–2.8 % | 0.3–1.0 % |
| Portrait | 5.0–18.0 % | 1.4–6.0 % | 1.3–9.1 % | 0.5–1.9 % |
| Dramatic | 19–109 % | 5.4–15.5 % | 5.1–46 % | 1.0–12.1 % |

Cost: one `pow` per sample, the same sample count; container build 67–96 ms (64) / 231–304 ms (256) on llvmpipe.

## 6. Accuracy and the stop point

`experiments/lookdev_area_spec/accuracy.py` (sphere head-on, key az 35° el 25°, f0 0.04, reference 4096 disc
directions), RMSE / max error in % of the reference's peak [C]:

| size | roughness 0.1 / 0.2 / 0.35 / 0.6 — LTC | widened lobe (old working frame) |
|---|---|---|
| 0.1 | 0.01 / 0.02 / 0.26 / 2.07 (max 0.5 / 0.9 / 9 / 32) | 0.9 / 0.3 / 0.1 / 0.04 (max 36 / 7 / 2 / 0.4) |
| 0.25 | 0.02 / 0.04 / 0.31 / 2.07 (max 0.9 / 1.2 / 8 / 31) | 2.9 / 1.5 / 0.6 / 0.2 (max 56 / 26 / 9 / 1) |
| 0.45 | 0.08 / 0.09 / 0.46 / 2.07 (max 2 / 2 / 9 / 29) | 6.0 / 4.0 / 1.8 / 0.8 (max 62 / 41 / 18 / 3) |
| 1.0 | 0.62 / 0.61 / 1.54 / 2.12 (max 15 / 12 / 20 / 20) | 15.6 / 13.6 / 9.2 / 5.3 (max 69 / 58 / 38 / 16) |

Energy 1.00–1.05 (old 0.88–1.01), peak 0.97–1.01 (old up to 1.37). Dual lobe alike (size 1 / roughness 0.1: the
4096-direction reference itself is dotty at roughness 0.075). The old B / A128 „Fertig“ (128 point highlights) is the
dotted image in `highlight_size_*.png`.

**Stop point (handoff: „LTC differs visibly from the reference at any tested size / roughness → report images, do not
tune“):** reached at grazing angles. At roughness 0.6 (small keys) and roughness 0.35 the LTC's highlight falls off more
softly toward the key's terminator and is brighter at a grazing silhouette (up to +30 % of the peak at n·v ≈ 0.06; 3.5 %
of the sphere's pixels differ by > 5 % of the peak, all at n·v ≤ 0.5); at size 1 / roughness 0.1–0.2 faint arcs
(≤ 10 % of the peak) appear in the dark region at n·v ≈ 0.05. Cause [H]: the LTC is clipped at its own transformed
horizon, not the surface's, and the fit is weakest at θ ≥ 75°. Not tuned. Where it is: `ltc_residual.png`. For
roughness ≥ 0.35 and small keys the old widened lobe is closer to the reference than the LTC (RMSE 0.04–0.8 % vs 2 %);
for glossy skin and soft keys the LTC is far closer (the case A1 is about). Options for Manu after the practical test
(not built): keep as is; use the widened lobe where it is better (a size / roughness blend - a second fade); a
horizon-aware clipping (the LTC's clipped integral × the disc's share above the true horizon).

## 7. Images (committed)

`experiments/lookdev_area_spec/images/` (NumPy twins; the GLSL matches them, §3.3): `highlight_size_{0.00,0.25,0.45,1.00}.png`
(vorher Arbeitsbild / vorher Fertig / neu (LTC) / Referenz 4096 / |neu − Ref| × 4, roughness 0.1 / 0.2 / 0.35 / 0.6),
`ltc_residual.png` (§6), `cube_portrait.png`, `cube_dramatic.png` (mirror sphere, roughness 1/3, 1/2, 2/3: vorher 64 /
neu 64 / neu 256 / Referenz 4096). Script: `compare_images.py`.

## 8. Alternatives and why not

- **Representative point (Karis 2013):** cheap, but 17–37 % error and up to +30 % energy on the disc
  (`experiments/lookdev_skin_specular`, C).
- **Widened lobe (§15.15) everywhere:** one shape for both frames, but wrong shape for soft keys on glossy skin (RMSE up
  to 16 %, energy 0.88). Kept only below size 0.05 (§3.5).
- **More samples / MIS (A64 / A128, B):** converges to the right image, but only after „Fertig“ and with dots before it on
  glossy skin; the working frame stays different. The tiers remain for the penumbra.
- **Heitz 2018 ratio estimator** (shadowed LTC = LTC × stochastic shadowed / unshadowed): not needed - with the jittered
  key the refinement converges to LTC × mean visibility already; the estimator would add per-sample work in every sample.

## 9. Reference-PC run (open)

PowerShell, repo root, `.venv312`, NVIDIA „Maximale Leistung bevorzugen“:

```powershell
git pull
$py = (Resolve-Path .\.venv312\Scripts\python.exe).Path; git rev-parse --short=10 HEAD; git status --short
& $py experiments\lookdev_area_spec\probe_reference_pc.py | Tee-Object -FilePath lookdev_area_spec_probe.txt
```

Rows (`--help`): `interactive hoch framed / close` (LTC and the point path; gate: framed as before, i.e. Auto keeps Hoch -
its target is 18 ms GPU, §14 R-1; reference: SubD 1 framed Hoch 12.4 ms, close 20.7 ms), `fertig <idle> key <size>`
(wall ms to „Fertig“), the cube build per preset at 64 / 256 samples. **Stop point:** framed Hoch above 18 ms GPU.

## 10. Praxistest für Manu (Deutsch, etwa 10 Minuten)

Gollum_Head_08, LookDev, Dramatic; Haut-Rauheit auf 0.2 (glänzend), danach zurück:

1. Glänzendes Material, Key sehr weich (1.0): Der Glanz ist eine glatte Fläche in Form des Lichts, keine Punkte – im
   Arbeitsbild und nach „Fertig“ gleich aussehend.
2. Key klein/hart (0.0–0.1): Der Glanz bleibt klein und scharf wie bisher.
3. Fill und Rim auf glänzender Haut: ebenso ohne Punkte.
4. Rauheit langsam verstellen: Der Glanz wird gleichmäßig breiter, keine Sprünge.
5. Umgebungsspiegelung bei mittlerem Glanz (Rauheit 0.35–0.5): Softboxen erscheinen einmal und weich, keine Doppel-/
   Mehrfachbilder.
6. Das Arbeitsbild läuft auf deinem PC so flüssig wie vorher.
7. **Grenzfall (§6):** Bei rauer Haut (0.6) an der Silhouette und am Übergang zur Schattenseite des Keys: Wirkt der Glanz
   dort zu hell oder zu weich? Vergleich mit dem alten Weg: App mit `MIRAI_LD_POINT_SPEC=1` starten.

| Punkt | Urteil |
|---|---|
| 1–7 | |

## 11. Files and tests

Code: `viewport/lookdev_shaders.py` (`LD_LTC_SRC`, `AREA_SPEC`, `LTC_*`, `CUBE_FILTER_K`), `viewport/lookdev_optics.py`
(twins, `u_ld_key_area_*` in `frame_uniforms`), `viewport/lookdev_pass.py` (`area_spec`, `ltc_texture()`, the 17-value
program key), `viewport/viewport.py` (`_lookdev_programs`, `_key_sample` without sets), `viewport/data/lookdev_ltc.npz`,
`tools/lookdev_ltc_fit.py`. Experiment: `experiments/lookdev_area_spec/` (accuracy, prefilter, images, reference-PC
probe). Tests: `tests/test_gl_lookdev_ltc.py` (GPU parity), `tests/test_gl_lookdev_stage3.py::
test_with_the_ltc_highlight_a_sample_draws_the_frames_highlight`, `tests/test_lookdev_optics.py::
test_the_filtered_prefilter_is_closer_to_the_reference_than_the_sharp_one`; tests that rebuild an earlier stage's sources
pixel for pixel run on the dev switch (`area_spec = False`); key-shape tests use `tests/_lookdev_keys.py`. With
`AREA_SPEC` off every skin source is the one before, character for character (pins unchanged).
