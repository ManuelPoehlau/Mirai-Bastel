# Face deformation retargeting: MediaPipe → Gollum (research, 2026-12-19)

**Status:** research and feasibility spike (Type B). No decision, no Artist verdict, nothing in `src/` changed.
**Updated 2026-12-20:** jaw split reworked after Manu's first run on his own take (§6.3, §7.5); numbers re-measured.
**Asked by:** Manu, 2026-12-19 (project thread "Gesichtsdeformation von MediaPipe auf Gollum übertragen").
**Baseline:** `main` @ `ebad9e2` (2026-12-19). **Prototype:** [`experiments/face_retargeting_spike/`](../../experiments/face_retargeting_spike/README.md).
**Pictures:** [`face_retargeting_assets_2026-12-19/`](face_retargeting_assets_2026-12-19/) (synthetic input only).
**Tags:** **[V]** verified in code, scene files or tests at the baseline · **[M]** measured by the spike in the cloud
container (Linux, Python 3.13, NumPy 2.5; not the reference PC) · **[L]** literature (linked) · **[H]** hypothesis or
estimate · **[R]** recommendation · **[O]** open decision for Manu.
**Personal data:** none in Git. Manu's recording and his two frozen objects are not in the repository; every result
below comes from MediaPipe's canonical face with a documented synthetic expression (§7.2). `out/` is git-ignored.

---

## Kurzfassung für Manu (Deutsch)

**Antwort auf die Kernfrage:** Ja, das geht – auf Gollums **eigenem** Netz (3001 Punkte, gleiche Topologie, keine
neuen Objekte), und das Ergebnis ist ein **ganz normales Morph-Target**, das du weiter formen kannst. Die
verlässlichste Grundlage ist aber **weder reiner Deformation Transfer noch reine Landmarken-Felder**, sondern ein
**Hybrid**, den der Spike gebaut und gemessen hat:

1. **Einmal pro Figur** wird MediaPipes Durchschnittsgesicht auf Gollum gelegt (29 Marker + Lid- und Lippenkanten,
   automatisch gefunden, korrigierbar). Das gilt dann für **jede** Person, weil MediaPipe immer dieselben 468 Punkte
   liefert.
2. Der **Kiefer** wird **nicht** in den Morph gebacken: der Spike misst den Öffnungswinkel und gibt ihn an Gollums
   vorhandenen Kiefer-Regler weiter (AD-044). Sonst klappt der Kiefer doppelt (Bild 8).
3. Der **Rest** (Brauen, Lider, Wangen, Lippen) wird per Deformation Transfer übertragen – das bewahrt Gollums
   Proportionen – plus **weiche Marker-Anker**, weil reiner Deformation Transfer große Gleitbewegungen verschluckt:
   die Brauen kamen ohne Anker nur zu ~20–30 % an, mit Anker zu ~70–80 % (gemessen, §3.4).
4. Die **Augäpfel** sind Gollums eigene; die Lider werden nur daran gehindert, in den Augapfel zu tauchen.
   Zähne, Zunge und Mundinnenraum bleiben unangetastet; die Unterzähne folgen dem Kiefer wie heute.

**Erster Lauf mit deiner Aufnahme (20.12.):** die Unterlippe zog bei Stretched fast bis zur Kinnspitze. Ursache und
Behebung in §6.3/§7.5 (Bild 11): der Kieferanteil wird jetzt je Punkt aus der Aufnahme gemessen und ganz an Gollums
Kiefer-Regler gegeben; eine Öffnung über Gollums Bereich hinaus geht verloren statt die Lippe zu ziehen.

**Was du siehst** (Bild 6): Compressed zieht Brauen runter und zusammen, kneift die Lider, schiebt Lippen und Wangen
vor; Stretched hebt Brauen und Oberlider, öffnet den Mund über Gollums Kiefer (86 %). Das ist ein **synthetischer**
Ausdruck auf MediaPipes Standardgesicht, **nicht deine Aufnahme** – die liegt nicht im Git. Ob es nach Gollum
*aussieht*, kannst nur du beurteilen.

**Zwei Messbefunde, die die Richtung bestimmen:**
- Die Aufnahme muss **perspektivisch** zurückgerechnet werden (mit MediaPipes Kopfmatrix), nicht wie „Frei“
  orthografisch: sonst ist der Fehler in der *Verformung* 0,3–0,5 cm – so groß wie ein ganzer Compressed-Ausdruck.
  Perspektivisch: 0,005 cm ohne Rauschen, ~0,12 cm mit 0,5 px Rauschen (§5.3).
- Ein **neutrales Bild** von dir ist nötig. Ohne (Mittelwert aus Compressed und Stretched) öffnet der Kiefer nur
  53 % statt 86 %, und das Gesicht weicht im Mittel 0,09 Augapfel-Radien ab (§7.4). Ein paar Sekunden entspanntes
  Gesicht am Anfang der Aufnahme reichen.

**Für ganze Animationen** (nicht nur einzelne Morphs) wäre der Weg ein **Punkt-Cache** (Gollums Positionen pro Bild,
offline gerechnet, ~65 MB pro Minute bei 30 fps), abgespielt von einem eigenen, schlanken Abspielteil – **nicht**
über die Regler-Animation (AD-046). Das ist nur beschrieben, nicht gebaut (§10.2).

**Was du entscheiden müsstest** (§11.3): ob der Spike mit deiner echten Aufnahme laufen soll (dafür brauche ich die
Bildnummern von Compressed, Stretched und einem neutralen Moment – oder du lässt ihn selbst laufen, README), welche
Gollum-Szene maßgeblich ist (im Git ist es `Gollum_Head_09_angry_test`, Objekt 9; deine Arbeitsszene `Gollum_Head_14`
liegt nicht im Git), und wie stark Gollum Brauen und Mund „übernehmen“ soll (gleich viel wie der Mensch, oder
gedämpft/verstärkt nach seiner Anatomie).

---

## 1. Summary and verdict

**Verdict [R]:** use a **hybrid** as Mirai's foundation for face retargeting:

| Layer | What it does | Why not alone |
|---|---|---|
| one-time **correspondence** (markers + lid/lip contours → TPS → regularised closest-point fit, on MediaPipe's *canonical* face) | maps MediaPipe's 468-point surface onto Gollum's outer skin, with coverage weights | — (needed by every method) |
| **jaw separation** (rigid mandible motion measured on the source, removed, handed to Gollum's jaw control AD-044) | the articulation goes through Gollum's own rig; teeth and tongue follow it (AD-036) | DT alone barely opens the mouth (anchored lower face); dense/RBF shear the chin and leave the lower teeth behind |
| **Deformation Transfer in the local surface frame** (Sumner & Popović 2004, gradients rotated into the fit's frame) | carries *shape change* proportionally to Gollum's anatomy, smooth, few flips | under-transfers large sliding motions (brows over the skull) when the region border is held fixed: brow lift 18–28 % of the dense reference [M] |
| **soft marker anchors** (μ = 4 at the 29 marker vertices) | restores the sliding motions (brows 68–80 %, eye aperture 83–105 %, mouth width 89–93 % of the dense reference) | anchors alone (RBF) give blobby, unanatomical fields (pointed chin, Fig. 4) |
| **eye guard** (radial, rest-space) | lids slide over Gollum's own eyeballs instead of entering them | — (a constraint, not a transfer) |

Output for static expressions: an ordinary morph target (VECTOR point layer, AD-025) in rest space plus a suggested
jaw slider value. Output for performances (future): an offline vertex cache played back by a separate geometry
playback path (§10.2). Classical DT alone is **not** sufficient; landmark fields alone are **not** sufficient; this is
a measured statement on synthetic data, not an Artist verdict.

**What is demonstrated [M]:** loading the MediaPipe asset (canonical face from `face_landmarker.task`, `.facemesh.npz`,
frozen objects), loading Gollum through Mirai's own reader, neutral alignment, correspondence, transfer of the two
static deformations, writing them as morph targets into a *copy* of the scene that Mirai's reader loads back.
**What is not demonstrated:** Manu's own Compressed → Stretched (not in Git, §7.1); how it *looks* to an artist; the
reference PC; a full performance.

## 2. Verified audit

### 2.1 What exists [V]

- **AD-050** ([doc](../architecture/AD-050-FACE-MESH-REFERENCE.md)): `mirai-face-mesh/1` = one `.facemesh.npz`
  (`meta_json`, `t_ms`, `frame`, `face`, `points` (N, 478, 3) normalized, `matrix` (N, 4, 4) facial transformation,
  `triangles` (852), iris loops/centres); writer `experiments/face_tracking_mediapipe/face_mesh_export.py`, reader
  `src/mirai/media/face_mesh.py`. Presentations "Im Bild" (on the likeness camera's rays, perspective), "Frei"
  (orthographic, eye span 8.89 cm), "Frontal" (matrix rotation removed). "Bild einfrieren" makes an object with
  468 vertices in landmark order and the 852 triangles, named `Face Mesh Frame NNN` (`application.py:1778`).
- **MediaPipe experiment** (`experiments/face_tracking_mediapipe/`): `analyze_video.py`, `track_to_keys.py`
  (`--jaw blendshape|chin|lips|off`), `gaze.py`, `make_sample_face_mesh.py` (canonical face from the model's
  `geometry_pipeline_metadata_landmarks.binarypb`, pinhole `FOCAL_PX = 600`), example
  `example/synthetic_face_mesh.facemesh.npz`.
- **Mirai deformation stack:** morph targets = VECTOR point layers keyed by VertexId (AD-025; `morph_targets.py`,
  mix `b + Σ w·d`, weights −100…200 %, `morph_mix.py`); skin = WEIGHTS layer "Skin", LBS morph-first-then-skin
  (AD-028 §5.1); per-vertex affine `skinning.point_affine` (used by AD-045 to pull pose-space corrections back);
  jaw control AD-044 (`jaw_controls.jaw_channel`, slider 0…100 %); lid controls AD-043; eyes/teeth on the rig
  AD-036; morph drivers AD-045; gaze correctives AD-048; animation of control values only, channels `jaw.open`,
  `lid`, `gaze`, `morph` (AD-046, `animation/channels.py`).
- **MODELING_ON_DEFORMED_SURFACES** §15/§16: picking on the morph mix and on the posed surface; a transferred
  morph is an ordinary target and is edited like one (AD-025 §15 editing view).

### 2.2 The authoritative Gollum target [V]

Read with Mirai's own `core.serialization.scene_from_dict` (spike `mirai_io.load_scene`, `--list-objects`).

| Scene (Git) | Version | Head object | V / F | Morph targets | Skin rows | Rig controls |
|---|---|---|---|---|---|---|
| `Gollum_Head_09_angry_test` | 19 (newest) | **9 "Gollum_backup_noscale1 ZBrush"**, visible | **3001 / 3008** (2880 quads, 108 tris, 16 pentagons, 2 hexagons, 2 × 29-gon eye-socket caps); 22 boundary edges (neck) | Target 1 (3001 rows), 2 (1933), 3 (401), 4 (16), 5 (455) | 1197 | jaw control on `Kiefer`, 2 lid controls |
| `Gollum_Head_09_rigging_02` | 17 | 9, same name | 2962 / 2964 | Targets 1–4 | 1135 | none |
| `Gollum_Head_09_*` | — | 2 "Gollum", **hidden** | 2278 / 2234 (older topology) | Brows_Up, Smile, Angry, Brows_Pinch | 2276 | — |
| `Gollum_Head_01_Morphs` | 8 | 2 "Gollum" | 1670 | Eyes_Blink, Nose_Flare, Jaw_Open, Smile | yes | — |

**Target used:** `Gollum_Head_09_angry_test`, object 9 — the newest scene in Git, the visible head, skinned, and the
only one whose rig carries the jaw and lid controls. Not chosen by resolution or selection. Object transform
t = (0, 0.3012, −0.0729), scale 0.59475, symmetry plane x = 0. It contains a **mouth bag** (a closed interior behind
the lips) and socket caps; the closed lips already **cross each other at rest** (128 edge–triangle crossings in the
face region [M]) — every intersection count below is read against that.
**Companions [V]:** eyes `Auge_Links` (id 5, bone 5) / `Auge_Rechts` (id 8, bone 6), unit-sphere meshes of
3330 points, radius in head object space r = **0.1600** (all spike distances are in **r** = eyeball radius);
`UpperTeeth ZBrush.001` (id 10, 5176 V, no bone), `LowerTeeth ZBrush` (id 11, 4395 V, bone 1 `Kiefer`), `Tongue
ZBrush` (id 12, 136 V, bone 1, visible here, hidden in rigging_02). Jaw: bone `Kiefer`, open rotation 14.894° about
+x, open translation (0, −0.0173, 0.0306), curve 1.0.
**Not verifiable here:** Manu's current working scene `scenes\Gollum_Head_14.mirai.json` is on his PC only
(project memory) — it may be newer than Head_09 ([O] O-1).

## 3. Algorithm comparison

All five on the same correspondence, the same source (synthetic Compressed / Stretched captured through a simulated
MediaPipe camera with head motion, z gain 0.78 and 0.5 px noise, then recovered, §5) and the same target.

### 3.1 The candidates

- **A — classical Deformation Transfer** [L] ([Sumner & Popović 2004](https://www.cs.toronto.edu/~jacobson/seminar/sumner-and-popovic-2004.pdf),
  [DOI](https://doi.org/10.1145/1015706.1015736)): per source triangle the deformation gradient Q = Ṽ V⁻¹ (fourth
  vertex v₄ = v₁ + n/√|n|), carried to the target triangles through the correspondence; target positions by one
  Poisson least-squares solve. Topologies need not match (none of their pairs did); their face→head example used
  **42 markers**, the face mask mapped only the front of the head and the remaining triangles were held to identity —
  the same situation as MediaPipe (face mask) → Gollum (whole head). Stated limits: gross similarity needed, the
  reference poses must match, unique only up to translation. Spike: `dt` (gradients in the target's object frame)
  and `dt_local` (each Q rotated into the target's surface frame, Q' = R Q Rᵀ, R = polar rotation of the fit).
- **B — landmark fields** [L]: thin-plate splines (Bookstein), RBF, MLS; Expression Cloning
  ([Noh & Neumann 2001](https://history.siggraph.org/learning/expression-cloning-by-noh-and-neumann/)) carries motion
  vectors with local scaling. Spike: `rbf` = TPS of the 29 marker displacements.
- **C — non-rigid registration + dense copy** [L] (NRICP,
  [Amberg et al. 2007](https://shapemodelling.cs.unibas.ch/gravis-literature/publications/2007/CVPR07_Amberg.pdf)):
  every Gollum vertex takes the barycentric displacement of its corresponding MediaPipe point, scaled by the global
  similarity. Spike: `dense` (its registration is the same as everyone's).
- **D — hybrid** (§1): jaw separated + `dt_local` + soft marker anchors + eye guard. Spike: `hybrid`;
  `hybrid_no_anchors` for the ablation.

### 3.2 Measured results [M]

`flips` = triangles whose normal turned over (face region); `aspect p99` = 99th percentile of the triangle shape
worsening; `smooth` = roughness of the displacement field (lower = smoother); eye = vertices that entered an
eyeball; *vs dense* = transferred feature change divided by the dense method's (dense = "full absolute amount at
MediaPipe's scale"; ratios measured on Gollum's own proportions).

| Stretched | max disp | flips | aspect p99 | smooth | eye | brow lift vs dense | eye aperture vs dense | mouth width vs dense |
|---|---|---|---|---|---|---|---|---|
| A' RBF | 1.40 r | 25 | 2.14 | 0.125 | 4 | — | — | — |
| C dense | 1.40 r | 93 | 4.64 | 0.254 | 3 | 1 | 1 | 1 |
| A DT | 0.38 r | 1 | 1.97 | 0.105 | 0 | — | — | — |
| A' DT local | 0.42 r | 1 | 1.83 | 0.095 | 0 | 0.18 / 0.20 | 0.65 / 0.32 | 0.30 |
| D hybrid, no anchors | 1.20 r | 36 (rig alone: 34) | 2.29 | 0.078 | 0 | 0.26 / 0.27 | 1.00 / 0.81 | 0.65 |
| **D hybrid** | 1.21 r | 30 (rig alone: 34) | 2.29 | **0.082** | **0** | **0.68 / 0.70** | **1.05 / 0.98** | **0.93** |

| Compressed (jaw −2.8° → 0 %) | max disp | flips | aspect p99 | smooth | eye | brow lowering vs dense | eye aperture vs dense | mouth width vs dense |
|---|---|---|---|---|---|---|---|---|
| A' RBF | 0.30 r | 2 | 1.36 | 0.068 | 40 | — | — | — |
| C dense | 0.33 r | 13 | 2.03 | 0.203 | 40 | 1 | 1 | 1 |
| A DT | 0.29 r | 0 | 1.43 | 0.116 | 41 | — | — | — |
| A' DT local | 0.28 r | 2 | 1.36 | 0.111 | 41 | 0.80 / −0.14 | 0.73 / 1.04 | 0.48 |
| **D hybrid** | 0.28 r | 2 | 1.49 | 0.106 | **0** | **0.79 / 0.80** | **0.83 / 1.01** | **0.89** |

(Pairs are R / L. Identity source → target max |Δ| 1.6·10⁻¹³ r for every method.)

Reading [M]:
- **Gollum's own jaw rig folds 34 triangles at 86 % and 44 at 100 %** (9 on the outer skin), with no transfer at
  all. The hybrid has 30, fewer than the rig alone; its rest-space residual has none. The rig's folds are in the
  mouth bag / mouth corners — a skinning matter, not a transfer one.
- **Dense** is the only method that carries the full amount, but with 93 flips, the roughest field and a shear band
  under the chin where the MediaPipe mesh ends (Fig. 4, Fig. 8). **RBF** pulls a point, not a surface: a pointed chin
  and smeared cheeks (Fig. 4/5).
- **DT** (A, A') is the smoothest and keeps Gollum's anatomy, but loses most of the brow lift and opens the mouth
  only 23 % of the dense amount: the lower face is anchored to the fixed neck. Holding the jaw in the rig (D)
  fixes the mouth; the anchors fix the brows and mouth width.
- New self-intersections (beyond the 128 at rest): stretched hybrid 11 (the mouth opens, the lips separate), dense
  261; compressed hybrid 112, dense 72 — the compressed counts are dominated by the lips pressing forward on lips
  that already cross at rest; the metric is unreliable there, look at Fig. 10.

### 3.3 Cost and robustness

| | Quality | Complexity | Robustness | Run time per shape [M] |
|---|---|---|---|---|
| A DT | anatomical, smooth; damps sliding motion; jaw hardly opens | medium (gradients, one factorised solve) | good; sensitive to correspondence only through the coverage border | 7–8 ms |
| B RBF / TPS | blobby, ignores the surface | low | depends entirely on 29 points | 4 ms |
| C dense | full amount, but MediaPipe's shape errors and its border show on Gollum | low (after registration) | flips, shear at the coverage border | 0.4 ms |
| D hybrid | best combination measured | medium-high (adds jaw estimate, anchors, guard) | the only one with 0 eye penetration and the rig doing the jaw | ~40 ms incl. Mirai's skinning of the jaw |

### 3.4 Why the anchors [M][H]

DT is translation-free: a region that *slides* (the brows and forehead over the skull) has little strain, so where
Gollum's covered region ends and the scalp is held fixed the slide is absorbed by stretching the forehead [H; the
measured symptom is the 18–28 % brow lift]. Sumner & Popović hold uncovered triangles to identity too, so this is
inherent to the classical method with a partial face mask. Sweeping the anchor weight μ (hybrid, stretched):
μ = 2 → brows 0.53, μ = 4 → 0.68, μ = 8 → 0.80 of the dense amount, at flips 44 / 45 / 45 and new intersections
7 / 16 / 20 (measured with the first jaw split; the brow values do not depend on it). μ = 4 is the spike's
PROVISIONAL default. Moving the fixed border further back (letting the scalp follow)
is the other lever; not tried.

## 4. Correspondence and calibration workflow (the character mapping profile)

### 4.1 Markers [V][M]

29 markers + 4 contours, found automatically from Gollum's geometry (`features.gollum_markers`, ~3 s), each paired
with a MediaPipe landmark (`features.MARKER_MAP`): eye inner/outer corners, upper/lower lid apex (R/L), nasion,
nose tip, subnasale, alae (R/L), upper lip outer, stomion upper/lower, lower lip outer, mouth corners (R/L), chin
front, menton, brows inner/mid/outer (R/L), cheeks (R/L). Contours: both lid margins (upper/lower halves, from the
rim of the eye opening next to the eyeball) and the lip line (where the outer skin meets the mouth bag), matched by
arc length. Fig. 1. The literature example used 42 markers [L]; here 29 points plus ~90 contour pairs carry the fit,
and the dense closest-point term does the rest.

**Distribution rule [R]:** markers where the two faces' proportions differ most and where motion is largest — the
lid margins and lip line as **contours** (a point there is not enough: the lid of a large eye moves along an arc),
corners of eyes and mouth, the brows at proportional positions along the eye width (Gollum's brows sit on a ridge
above a protruding upper lid; a position rule by MediaPipe's ratios worked, a "highest point" rule did not), the
midline profile (nasion, nose tip, subnasale, lips, chin). Ears, scalp, neck: no markers, no coverage.

### 4.2 Registration [M]

Similarity (Umeyama on the markers) → TPS (regularised) → Laplacian-regularised closest-point fit of the MediaPipe
surface onto Gollum's *outer* skin (z-buffer visibility with the eyeballs as occluders; 2184 of 3001 vertices) with
stiffness 30 → 0.5. Marker rms: 0.470 r (similarity) → 0.019 r (TPS) → 0.004 r; surface distance median 0.033 r;
439 / 468 points used. Coverage: 1752 of Gollum's vertices get a weight (1201 full), falling off over 0.25–0.9 r
and in a 1.2 r band inside MediaPipe's face outline (Fig. 2). Setup on the container: load 0.9 s, markers 3.0 s,
fit 7.5 s, correspondence 2.9 s, factorisation 0.24 s.

**Key property [V]:** the correspondence is built once on MediaPipe's **canonical** face, which has the same
topology as every recorded frame. It is a property of the **character**, not of the performer: a new performer
needs only a neutral frame (§5.1), not a new fit.

### 4.3 Profile and one-time setup [R]

The spike writes `out/profile.json` (`mirai-face-retarget-profile/0`, PROVISIONAL): scene, object, markers by
**VertexId** with their MediaPipe index, contour polylines, parameters (coverage, stiffness, anchor weight, jaw
mapping), the jaw rig reference, and the per-vertex correspondence (triangle, barycentrics, weight). Keyed by
VertexId so it survives edits that keep the ids (AD-025). Setup workflow for an artist (future tool, nothing built
in Mirai):

1. open Gollum neutral (all morphs 0, rig at rest) → 2. start "Face mapping" for the head object → 3. the markers
and contours appear where the automatic rules put them → 4. drag any marker on the surface (snap to vertex),
re-trace a contour → 5. "Fit": the MediaPipe wire appears on Gollum with the coverage colours (Fig. 2) → 6. paint or
slide the coverage border, choose region gains (§11.3 O-3) → 7. test with the canonical face's built-in synthetic
expressions → 8. save the profile with the scene's ids. Reuse: any recording, any performer.

## 5. Neutral, coordinate systems and head motion

### 5.1 Neutral [M][R]

The performer's neutral is the reference for *deformation*; the canonical face is the reference for
*correspondence*. Recommended: **average 15–30 frames** of a relaxed face at the start of the take (noise falls with
√n; 0.5 px noise alone gives ~0.09 r on Gollum [M], §5.4). A single frame works; without any neutral see §7.4.

### 5.2 Spaces [V]

MediaPipe normalized landmarks: x, y in image fractions, z "depth scaled like x relative to the center of the head"
([Face Landmarker docs](https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker)); the facial
transformation matrix maps the canonical face (cm) into a perspective camera at the origin, estimated by Procrustes
([MediaPipe 3D Face Transform](https://developers.googleblog.com/en/mediapipe-3d-face-transform/)). The landmark
model's z is relative, not metric (blog; AD-050 measured slopes 0.7–0.84). The vertical field of view the matrix
assumes is 63° according to a community answer pointing at `face_geometry_from_landmarks_graph.cc`
([issue 5945](https://github.com/google-ai-edge/mediapipe/issues/5945)) — **not verified in source here**; the spike
takes it as `--vfov 63`. Gollum: head object space (+y up, +z face front, x = 0 mirror plane); MediaPipe canonical:
cm, x toward the subject's left, y up, z toward the viewer.

### 5.3 Perspective, not "Frei" [M]

Recovering the 3D shape orthographically (as AD-050 "Frei" does: pixels × span) leaves the perspective
magnification in the shape — the near nose larger than the far cheeks — and it changes whenever the head turns or
moves. The spike's `unproject` puts each landmark on its camera ray at the matrix-placed centroid depth plus its
relative depth, with the depth scale k calibrated on the neutral (iterated; z origin removed by using z about its
mean). Error of the recovered **deformation** (expression − neutral) against ground truth, synthetic poses differing
by up to 15° yaw and 5 cm distance between neutral and expression:

| Recovery | noise | k (ideal 1.282) | Compressed rms / max | Stretched rms / max |
|---|---|---|---|---|
| Frei (orthographic) + depth scale + Procrustes | 0 | 1.124 | 0.323 / 0.791 cm | 0.439 / 1.029 cm |
| **perspective + calibrated k + Procrustes** | 0 | 1.275 | **0.005 / 0.013 cm** | **0.005 / 0.012 cm** |
| Frei | 0.5 px | 1.128 | 0.340 / 0.905 cm | 0.491 / 1.225 cm |
| **perspective** | 0.5 px | 1.283 | **0.119 / 0.348 cm** | **0.123 / 0.294 cm** |

The synthetic Compressed moves at most 0.66 cm: with Frei the error is as large as the expression. **[R]** Use the
`.facemesh.npz` with matrices (perspective) as the source, not frozen "Frei" objects. Frozen "Im Bild" objects are
perspective through the likeness camera but carry k = 1 (no depth calibration) [V: `controllers/face_mesh.py`
`_place`]; the spike calibrates them like any shape (`--frozen-scene`).

### 5.4 Head motion: Procrustes on stable points vs the matrix [M]

A neutral face filmed in nine head poses (yaw up to 30°, pitch ±12°, distance 38–55 cm) must give no deformation:

| Head removal | source rms (no noise) | Gollum max (no noise) |
|---|---|---|
| **perspective + Procrustes on 17 stable points** (nose bridge, eye corners, temples, forehead; weighted) | **0.004–0.011 cm** | **0.001–0.007 r** |
| Frei + Procrustes | 0.23–0.69 cm | — |
| matrix rotation only (AD-050 "Frontal") with the *exact* matrix | 0.19–0.60 cm | — |

With 0.5 px noise: 0.09 cm source rms, 0.087 r on Gollum (the noise floor). The matrix-only route is worse even with
the exact synthetic matrix (it keeps the orthographic error); a real matrix is an estimate on top. **[R]** Procrustes
on stable points after perspective recovery. **Risk [H]:** the "stable" points are not perfectly stable in a real
face (the brow region moves the upper forehead points a little; weights 0.2 there) — check on Manu's take.

### 5.5 Proportions and asymmetry [M][O]

DT carries *relative* shape change, so Gollum's longer nose, bigger eyes and protruding mouth keep their proportions
(Fig. 6); dense and anchors carry *absolute* displacement scaled by face size (similarity scale 0.0668 head units per
cm). The anchor weight is therefore also a proportion dial ([O] O-3). Asymmetry: the source's left/right differences
come through. On the symmetric synthetic expressions the L/R error of the hybrid is 0.011 r mean / 0.059 r max
(Stretched) and 0.064 / 0.46 r (Compressed); for Compressed every method, dense included, shows the same 0.40–0.52 r
maximum, so it comes from the captured source (pose and noise differ per frame) or the mirror-partner matching, not
from the transfer — not investigated further. No symmetrisation is applied: a real performer's asymmetry is part of
the performance [R].

## 6. Eyes, mouth and jaw

### 6.1 Eyes [V][M][R]

Gollum keeps his own eyeballs, gaze (AD-048) and lid rig (AD-043). MediaPipe's iris points are not used as an
eyeball. The transfer moves the lids; without a guard the compressed squint pushed 17 / 24 lid vertices into the
eyeballs (DT local), 40 for dense. `transfer.eye_guard` (rest space, radial, blended into neighbours) brings that to
**0 / 0** at 100 %. It holds for any gaze because the eyeballs only rotate about their centres. **Limit [M]:** a morph
target is linear, so at 150 % the compressed lids enter again (10–11 vertices per eye) — Mirai's mix cannot apply a
guard at other weights. **Open [O] O-4:** lid opening/closing is an articulation like the jaw; the clean long-term
route is the same as for the jaw — measure the aperture, drive Gollum's lid controls, transfer only the residual. Not
built (the lid control's mapping is less direct than one angle).

### 6.2 Mouth [V]

Topology untouched; no teeth, tongue or mouth bag invented. The mouth bag and socket caps are inner surfaces: low
stiffness (0.02) so they follow the lips instead of holding them. Upper teeth stay; lower teeth and tongue follow
bone 1 via the existing rig (AD-036) — the spike's pictures pose them with Mirai's own skin transforms. Lip contact:
the rest pose already has crossing lips (§2.2), so pressed lips cannot be judged by numbers.

### 6.3 Jaw: one coherent strategy [M][R]

- **Articulation** (the mandible's rigid rotation) → Gollum's jaw control. The angle is estimated by Kabsch on ten
  chin/jaw-line landmarks: 14.05° measured for a 14.0° synthetic jaw on clean data, 12.9° after capture with noise.
  Mapping **same angle**: fraction = angle / 14.894°, clamped to the slider's 0…100 % (Compressed: −2.8° → 0 %;
  Stretched: 12.9° → 86 %). `--jaw-max-deg A` instead maps the performer's angle A to 100 % ("same visible
  opening", [O] O-5).
- **The whole rigid jaw motion is taken out of the source**, and how much each landmark rode on the jaw is
  **measured per frame** (`jaw.participation`): its displacement projected onto the jaw's rigid motion at that
  point, clamped 0…1. Removing that part can never make a displacement longer, so a point that did not follow the
  jaw is not thrown the other way. What remains (lip shape, corners, cheeks) goes through DT + anchors **in rest
  space**, and Mirai applies it the normal way, morph first then skin (AD-028 §5.1). An opening beyond Gollum's
  range is **lost**, not pushed into the morph; to get it, widen Gollum's jaw open pose or use `--jaw-max-deg`.
- **Why (2026-12-20, Manu's take, §7.5):** the first version (a) weighted the jaw by *height* (1 below the inner
  lower lip): the inner lower lip, 0.55 cm under the upper one, got only 0.36, and (b) left the part of a large
  opening beyond Gollum's 100 % in the morph. Both put jaw rotation into the morph; with the chin held by the neck,
  the lower lip was dragged down to the chin. Reproduced synthetically with a 25° jaw (Fig. 11): lower lip to menton
  0.36 r (rest 1.20 r), inner lower lip 0.13 r (rest 1.46 r). Two fixed maps were tried and rejected: weights *by
  topology* (harmonic, lower lip line = 1) and *Gollum's own jaw skin weights* at the landmarks — both disagree with
  the face somewhere (here at the corners) and throw those points by Δw × the jaw's arc (lip sheets, 95 / 140 flips,
  256 / 294 new intersections). Measured per frame: 1.13 / 1.43 r (lip stays on the jaw), 49 flips (rig alone at
  100 %: 44), 8 new intersections, residual max 0.28 r instead of 1.62 r. At 14° the same.
- **Double application** (a displacement that already contains the jaw, with the rig on top): menton drops 0.85 r
  extra [M] (Fig. 8). The jaw-separated source prevents it; disabling the rig instead would lose the teeth/tongue
  link and the artist's jaw control — not recommended.
- **Open [H]:** Manu's Head_14 has a `Jaw_Open` morph that follows the jaw slider (AD-045 driver). The transferred
  residual already carries the performer's soft tissue around the open mouth; that corrective adds Gollum's own on
  top. Whether that doubles visibly is for Manu's eye (switch the driver off to compare).

## 7. First experiment: Compressed → Stretched

### 7.1 What exists [V]

Manu's take and the two objects he froze from it are **not in Git** (searched: no `Face Mesh Frame` objects, no
personal `.facemesh.npz`). The task's own rule forbids committing them. So the spike runs on a synthetic stand-in and
is ready for the real input (README: `--facemesh … --by-frame --neutral-row N --deformed-rows C,S` or
`--frozen-scene … --neutral … --deformed …`).

### 7.2 The synthetic stand-in [V]

`mediapipe_face.expression`: on MediaPipe's canonical face (cm), symmetric. **Stretched:** jaw 14° about a TMJ-like
axis with a widening lateral band, brows and forehead up, upper lids up, lower lids down, mouth corners in and down,
cheeks down (max 3.55 cm). **Compressed:** brows down and together, squint, nose wrinkled, upper lip raised, lips
forward and narrowed, cheeks raised, chin up (max 0.63 cm). It exercises every region; it is not a muscle model and
not Manu's face. Captured through a simulated MediaPipe (perspective, head pose different per frame, z gain 0.78,
0.5 px noise), then recovered (§5.3) — so the numbers include realistic capture error.

### 7.3 Result on Gollum [M]

Fig. 6 (main result), Fig. 10 (eye and mouth close-ups), Fig. 7 (−100 … 200 %). Written into a scene **copy** as
VECTOR point layers on object 9, read back by Mirai's reader:
`MP Compressed (Kiefer 0 %)`, `MP Stretched (Kiefer 86 %)`, `MP Compressed-Stretched (Kiefer 100 % bei 100 %)`
(one bipolar morph), `MP Stretched dense (Vergleich, ohne Kiefer)`. To see the Stretched result: morph 100 % and the
jaw slider at the value in the name. Exaggeration (linear morph, as Mirai plays it): stable from −100 % to 150 % for
Compressed apart from the lids (§6.1); for Stretched 150–200 % adds the jaw's own folds (46 / 49 flips, rig at 100 %:
44), and at 200 % the brow region folds visibly above the lids (Fig. 7). The copy (synthetic, 8.7 MB) is in the
project files, not in Git.

### 7.4 Without a neutral [M]

Midpoint of Compressed and Stretched as a stand-in neutral, against the true neutral: mean 0.07 / 0.09 r over the
face, max 0.55 / 0.52 r, and the jaw opens 53 % instead of 86 % (the midpoint is half-open). One bipolar morph
C → S: at +50 % it is 0.56 r from the true Stretched. **[R]** Capture a neutral: a few seconds of relaxed face at the
start of the take, eyes open, mouth closed, looking at the camera. Nothing else extra is needed for this experiment.

### 7.5 First run on Manu's take (2026-12-19/20) [V][M]

Manu ran the spike himself on the reference PC (`.venv312`, NumPy 2.2.6, no matplotlib → no pictures) with his
current scene and take; nothing of it is in Git. From his log: `scenes\Gollum_Head_14.mirai.json`, head object 18
`Gollum_Kopf`, **3775 points**, morphs Target 1–3 and `Jaw_Open` (follows the jaw), eye radius r = 0.1284; source
`session.facemesh.npz` (720p, focal 587 px at 63°), neutral frame 92, Compressed 373, Stretched 337; depth calibration
k = 0.998; fit marker rms 0.0047 r, surface median 0.039 r, 445 / 468 points. Jaw: Compressed −1.2° → 0 %,
**Stretched 25.0° → 100 %** (Gollum's range is smaller). Setup on the reference PC: load 2.3 s, markers 16.9 s, fit
30.5 s, correspondence 9.5 s, factorisation 2.4 s (≈ 61 s).
**Manu's verdict** (2026-12-20, screenshot of `MP Stretched` 100 % with the jaw at 100 %): „der Mund wirkt sehr
seltsam. Die untere Lippe zieht sich bei Stretch fast bis zur Kinnspitze herunter.“ Cause and fix: §6.3, Fig. 11.
Re-run with the fix: open.

## 8. Visual evidence

All from synthetic input; Gollum's real mesh, eyes and teeth (lower teeth posed by the jaw bone); orthographic,
painter's algorithm, flat shading with wireframe; heatmaps in units of r.

1. [Markers and contours on Gollum and on the canonical face](face_retargeting_assets_2026-12-19/fig01_markers.jpg)
2. [MediaPipe surface fitted onto Gollum; coverage weights](face_retargeting_assets_2026-12-19/fig02_fit_coverage.jpg)
3. [Source neutral / Compressed / Stretched (front, side) with displacement](face_retargeting_assets_2026-12-19/fig03_source.jpg)
4. [Stretched: five methods, front / ¾ / side + heatmap](face_retargeting_assets_2026-12-19/fig04_methods_stretched.jpg)
5. [Compressed: five methods](face_retargeting_assets_2026-12-19/fig05_methods_compressed.jpg)
6. [**Gollum Compressed / neutral / Stretched (hybrid)**](face_retargeting_assets_2026-12-19/fig06_gollum_compressed_neutral_stretched.jpg)
7. [Exaggeration −100 … 200 %: Stretched](face_retargeting_assets_2026-12-19/fig07_exaggeration_stretched.jpg), [Compressed](face_retargeting_assets_2026-12-19/fig07_exaggeration_compressed.jpg)
8. [Jaw: dense without rig / dense + rig (double) / hybrid](face_retargeting_assets_2026-12-19/fig08_jaw_double.jpg)
9. [Without a neutral](face_retargeting_assets_2026-12-19/fig09_no_neutral.jpg)
10. [Close-ups: eye and mouth](face_retargeting_assets_2026-12-19/fig10_closeups.jpg)
11. [Jaw 25° against Gollum's 14.9°: first jaw split / Gollum's skin weights / measured per frame](face_retargeting_assets_2026-12-19/fig11_jaw_25deg.jpg)

What the pictures show that the numbers do not: RBF's pointed chin; dense's shear sheet under the lower lip and the
lower teeth left behind; DT's mouth that hardly opens; the hybrid's coherent jaw. What they cannot show: whether the
result reads as Gollum's expression — that is Manu's judgement.

## 9. Performance

### 9.1 Measured on the container [M] and once on the reference PC

| Step | Container (Head_09, 3001 points) | Reference PC (estimate [H] ×2–4: REFERENCE_HARDWARE.md says ×1.6–2.8 for GL frames; the one measured row here came out ×4 on a 26 % larger mesh) |
|---|---|---|
| one-time setup (load, markers, fit, correspondence, factorisation) | ~15 s | **measured: ≈ 61 s** (Head_14, 3775 points, §7.5) |
| DT local per shape (one dense matrix product) | 5.6–8.5 ms | 15–35 ms |
| hybrid per shape (jaw estimate, Mirai jaw affines, DT, guard) | ~40 ms | 80–160 ms |
| first anchored solve (second dense inverse) | ~0.25 s once | ~1–2 s once |
| a 1-minute take at 30 fps, offline (1800 frames, hybrid) | ~70 s | 2.5–5 min |

Memory: the free block has 1879 rows → each dense inverse 1879² × 8 B = 28 MB (two: plain and anchored). Fine on
8 GB.

### 9.2 Dependencies [V][H]

NumPy only (`linalg.inv`, `svd`, `einsum`) — the pinned NumPy 2.2.6 on the reference PC suffices [H: not run there];
matplotlib only for pictures, optional (`--no-figures`). **No new production dependency.** A much denser head
(100k vertices, AD target) would make dense inverses impossible; there a sparse factorisation (SciPy) is the natural
choice **inside the isolated tool** only.

### 9.3 Playback on the old PC [H]

A vertex cache is 36 KB per frame for 3001 points (float32), 65 MB per minute at 30 fps (38 MB for the 1752 covered
points as offsets). Per frame playback = read offsets + add + Mirai's existing skinning + one VBO upload of 36 KB —
smaller than what posing Gollum already costs. Offline compute, not live: MediaPipe inference alone measured ~44 ms
per frame (feasibility report §12.7), and the hybrid adds 80–160 ms on the reference PC [H].

## 10. Implementation architecture (proposal, nothing built)

### 10.1 Path A — static expressions → morph targets [R]

The tool stays outside `src/` (an experiment or later an offline tool). It writes ordinary VECTOR point layers
(AD-025) in rest space — Compressed, Stretched, Smile, Frown, Brow raise, Eye squint — plus a suggested jaw value and,
optionally, the lid aperture. They are sculptable like any target (AD-025 §15, MODELING_ON_DEFORMED_SURFACES §15)
and drivable like any morph (AD-045, AD-046 `morph` channel). Bringing this into the app (a menu "Import face shape as
morph target") is a promotion decision for Manu (AGENTS.md §7) and would need an AD; not proposed now.

### 10.2 Path B — whole performance → vertex cache [R][H]

**Not** AD-046 control values: a retargeted performance is per-vertex geometry, not a handful of slider values;
squeezing it into morph weights would need a blendshape basis Gollum does not have (that is the example-based rigging
route, [Li, Weise & Pauly 2010](https://infoscience.epfl.ch/record/149375), a later option). Proposal: a separate
**geometry playback** track: an offline cache of rest-space offsets per frame (only covered vertices) + the jaw/lid
control curves as normal AD-046 channels; at playback the cache is added before skinning like a morph whose offsets
change per frame. Keeps the rig, the teeth link and the artist's controls live; can be baked into a morph at any
frame. Needs its own AD (time base AD-047, storage outside the scene file, memory budget). Future; not implemented.

## 11. Risks, limitations and open decisions

### 11.1 Limitations [M][H]

- Synthetic expression on the canonical face; real faces move differently (skin sliding, lip roll, cheek bulge)
  [H]. MediaPipe's 468 points are sparse at the lips and lids; fine lip roll and lid crease are not in the source.
- MediaPipe's face mask ends at the forehead and jaw line; coverage there is a design choice (fixed border), with the
  brow consequence of §3.4.
- The markers' automatic rules are tuned on this one head; a different character needs checking.
- Gollum's jaw rig itself folds 34–44 triangles in the mouth; the transfer cannot fix skin weights.
- Linear morphs cannot keep the eye guard or the jaw split at other weights (§6.1, §7.3).
- Stable-point Procrustes assumes the upper face skeleton dominates those points [H].
- The 63° field of view is a community statement, not read in MediaPipe's source.

### 11.2 Risks

- Dense correspondence on very different anatomy (Gollum's mouth protrudes far more than a human's): flips at the
  coverage border (dense) — the hybrid stays clean in the measurements, but the real take may be larger.
- Promotion pressure: a working spike is not a product; path A in the app and path B need decisions and ADs.

### 11.3 Offene Entscheidungen für Manu (Deutsch)

**Intent (Manu, 2026-12-21):** „Motion Capture soll mit den vorhandenen Mitteln brauchbare Daten liefern, von Hand
nachbearbeitbar in der Form (Morph-Targets) und in der Animation (Keys)." Das grenzt für jetzt den Weg ein: Keys auf
Morph-Gewichten (AD-046 `morph`-Kanal, hand-editierbar über die Targets selbst und über die Zeitleiste) statt eines
fertigen Punkt-Caches ohne Regler (Pfad B, §10.2, weiter nur beschrieben). Praxistest dazu, zusammen mit der
bestehenden Gesichtssteuerung: §13.

- **O-1 Maßgebliche Szene:** Im Git ist `Gollum_Head_09_angry_test`, Objekt 9 (3001 Punkte) die neueste. Deine
  Arbeitsszene `Gollum_Head_14` liegt nur bei dir. Soll der Spike auf Head_14 laufen? (Er kann es: `--scene …
  --object N`, `--list-objects` zeigt die Nummern.)
- **O-2 Deine Aufnahme:** Darf der Spike deine Aufnahme benutzen – lokal bei dir, ohne Git? Dafür: die
  `.facemesh.npz` und die Bildnummern von Compressed, Stretched und einem neutralen Moment (oder eine neue kurze
  Aufnahme mit neutralem Anfang).
- **O-3 Wie viel übernimmt Gollum?** Gleich viel Bewegung wie der Mensch (Marker-Anker stark), nach Gollums
  Proportionen gedämpft (Anker schwach), oder pro Region einstellbar (Brauen, Lider, Mund).
- **O-4 Lider:** Lidöffnung künftig über Gollums Lid-Regler (wie der Kiefer) oder im Morph?
- **O-5 Kiefer:** gleicher Winkel wie beim Menschen (jetzt) oder gleiche sichtbare Mundöffnung?
- **O-6 Später:** ganze Aufnahmen als Punkt-Cache (§10.2) – ja/nein, und wann.

**Langzeitweg (2026-12-25):** [AD-053](../architecture/AD-053-PERFORMANCE-CAPTURE-PERFORMER-CHARACTER-SETS.md) beschreibt den ganzen Weg von der Aufnahme zur hand-editierbaren Gollum-Animation; seine Entscheidungen P-1 … P-12 (AD-053 §16) hast du am 2026-12-26 getroffen: „P1-P12 wie empfohlen“.

## 12. Staged roadmap

1. **Now (this spike):** method established and measured on synthetic data; ready for the real take.
2. **Next (one session):** run on Manu's take (O-2) and his current scene (O-1); Manu judges Fig. 6 with his own
   Compressed / Stretched; tune O-3/O-5 with switchable variants (anchor weight, region gains) in one test session.
3. **Then:** lid aperture → lid controls (O-4), the same split as the jaw; more expressions (Smile, Frown, Brow raise,
   Eye squint) as morph targets from short takes.
4. **Promotion decision (Manu):** a Mirai command to import a face shape as a morph target (path A); AD first.
5. **Later:** path B, offline vertex cache + geometry playback (own AD).

Long-term architecture (2026-12-25, PROPOSED): [AD-053](../architecture/AD-053-PERFORMANCE-CAPTURE-PERFORMER-CHARACTER-SETS.md) — performer set + per-frame solve, character set via Face Mapping, animation layers, combination correctives; path B becomes its optional last layer (AD-053 §5.6).

## 13. Praxistest: Gesichtssteuerung und Mocap-Morphs zusammen (2026-12-23)

Kombinierter Praxistest (Manu, 2026-12-23: „teste beides zusammen"), eine Sitzung: die bestehende Gesichtssteuerung
als Ganzes (Kiefer, Lider, Blick, Korrekturen, Zeitleiste, Arbeitsbereiche) und ein erster Blick auf
Motion-Capture-Morph-Keys (§11.3 Intent). Keine neuen Entscheidungen hier – jeder Schritt verlinkt den Praxistest,
der ihn schon beschreibt, statt ihn zu wiederholen.

**Gebaut für den Morph-Teil** (`experiments/face_tracking_mediapipe/`, nichts in `src/`, kein Mirai-Dateiformat-
Wechsel): `export.py` schreibt jetzt zusätzlich den vollen MediaPipe-Blendshape-Satz (`ARKIT_BLENDSHAPES`, 52
Rohwerte – Brauen, Mundwinkel, Wangen, Nase, nicht nur Kiefer/Lider wie bisher) als eigene Spalten der Track-CSV;
die bestehenden Spalten und ihr Schema-Name (`mirai-face-track/0`) bleiben unverändert, eine ältere CSV lädt weiter
(die neuen Spalten sind dann einfach leer). **Wichtig: subject-bezogen, nicht betrachter-bezogen** – `browInnerUp`
& Co. folgen ARKits eigener Seiten-Konvention (auf die gefilmte Person selbst), anders als die vorhandenen
`L_*`/`R_*`-Spalten dieser CSV (auf den Betrachter). `track_to_keys.py --morph-map <Datei>` keyt damit vorhandene
Morph-Ziele aus einer beliebigen Spalte der Track-CSV (volles Blendshape-Set oder die bisherigen abgeleiteten/
Landmarken-Spalten), über eine kleine, editierbare JSON-Mapping-Datei (Vorlage
[`morph_map.example.json`](../../experiments/face_tracking_mediapipe/morph_map.example.json) – kopieren, Zielnamen
aus deinem Morph-Panel eintragen, Gewicht % = offset + gain · Spaltenwert); `--morph-variants` schreibt drei
Szenen-Kopien nebeneinander (`_off` ohne Morph-Keys, `_on` mit dem Mapping, `_x1.5` mit dessen Gain × 1,5) – Kiefer,
Lider und Blick in allen drei gleich. Tests: `experiments/face_tracking_mediapipe/tests/` (grün, inkl. der neuen
Spalten). **Für eine schon vorhandene Aufnahme brauchst du keine neue Aufnahme-Sitzung:** `analyze_video.py` /
`tracker.py` rechnen bei jedem Lauf aus der Rohaufnahme (Video- bzw. Kameradatei) neu – dieselbe Datei mit der
aktuellen Version neu auswerten reicht und liefert die neuen Spalten; nur wenn du nur die alte CSV behalten und die
Rohaufnahme selbst gelöscht hast, bräuchtest du eine neue Aufnahme.

**Einrichten (Head_14, dein PC):** Kiefer, mindestens ein Lid und ein Morph-Ziel eingerichtet wie in den einzelnen
Praxistests unten; eine Aufnahme (`tracker.py` / `analyze_video.py`) liegt als `.csv` vor. Dann (Mirais eigenes
Python): `python experiments/face_tracking_mediapipe/track_to_keys.py scenes\Gollum_Head_14.mirai.json
<deine_aufnahme>.csv --morph-map meine_mapping.json --morph-variants`.

1. **Arbeitsbereich „Animation“** (AD-030 §16,
   [Praxistest](../architecture/AD-030-GUI-FRAMEWORK.md#praxistest-deutsch-ca-25-minuten)): Kiefer, Lider (Blinzeln,
   beide/einzeln), Blick-Pad, ein paar Keys setzen, abspielen – wie in den Praxistests zu
   [AD-043](../architecture/AD-043-LID-CONTROLS.md#praxistest-für-manu-nach-dem-bau-deutsch-ca-20-minuten),
   [AD-044](../architecture/AD-044-JAW-CONTROL.md#praxistest-für-manu-nach-dem-bau-deutsch-ca-20-minuten) und
   [AD-046 §15](../architecture/AD-046-ANIMATION-CORE-DATA.md#praxistest-für-manu-lider-blick-und-morph-animieren-deutsch-ca-15-minuten)
   beschrieben. **Frage:** Findest du im Arbeitsbereich „Animation“ alles davon an einem Platz?
2. **Umschauen** mit mitlaufenden Lidern und Blick-Korrekturen an/aus (AD-048, Scheibe 2
   [§22.7](../architecture/AD-048-GAZE-CORRECTIVES.md#227-praxistest-für-manu--scheibe-2-deutsch-ca-15-minuten) und
   Scheibe 3 [§24.7](../architecture/AD-048-GAZE-CORRECTIVES.md#247-praxistest-für-manu--scheibe-3-deutsch-ca-10-minuten)).
   **Frage:** Wirkt der Blick mit den Korrekturen glaubwürdiger als ohne, oder siehst du keinen Unterschied?
3. **Anheften:** Kiefer, Lider, Blick und Morph-Gewichte anheften, zu **Skinning** → „Gewichte malen“ wechseln, Mund
   öffnen und weitermalen (AD-030 §16, Schritt 3 des Praxistests oben). **Frage:** Reicht dir das Anheften zum
   Weiterarbeiten, oder wechselst du trotzdem zu oft hin und her?
   **Ergebnis (Manu, 2026-12-23): teilweise bestanden.** Neuordnung deutlich besser, Zeitleiste beim Gewichtemalen
   offen: [AD-030 §16](../architecture/AD-030-GUI-FRAMEWORK.md#ergebnis-praxistest-schritt-3-manu-2026-12-23-teilweise-bestanden).
4. **Eine Aufnahme abspielen**, Varianten `_off` / `_on` / `_x1.5` nacheinander (gleiche Szene, nur die Morph-Datei
   wechseln; AD-047 §15 zu Video und Animation getrennt abspielen). Dein Mapping kann jetzt auf Kiefer/Lider ebenso
   wie auf Brauen, Mund, Wangen und Nase zielen (volles Blendshape-Set, siehe oben). Beurteile je Gesichtsregion
   (Augen, Brauen, Mund): brauchbar? **Frage:** Welche Variante passt am besten – und ist bei `_on` nur der Gain
   daneben, oder bräuchte eine Region ein eigenes Morph-Ziel, das es in deiner Szene noch nicht gibt?
5. **Von Hand nachbessern:** einen Key ändern, ein Ziel in der Pose umformen (Tab, AD-045
   [§13.5](../architecture/AD-045-CORRECTIVES-SHAPED-IN-THE-POSE.md#135-try-it-deutsch-für-manu) /
   [§16.6](../architecture/AD-045-CORRECTIVES-SHAPED-IN-THE-POSE.md#166-praxistest-für-manu-deutsch-ca-15-minuten)).
   **Frage:** Hält die Korrektur beim Abspielen, oder springt sie beim nächsten Key wieder zurück?

**Nicht in diesem Test:** Face Mapping als Quelle für Ziel-Formen, eine Korrekturebene über aufgezeichneten Keys,
Capture-Import in der App, Cache-Abspielen (Pfad B, §10.2). Siehe §11.3 Intent für die Abgrenzung.

## References

- Sumner, R. W., Popović, J. (2004). Deformation Transfer for Triangle Meshes. SIGGRAPH.
  [PDF](https://www.cs.toronto.edu/~jacobson/seminar/sumner-and-popovic-2004.pdf), [DOI 10.1145/1015706.1015736](https://doi.org/10.1145/1015706.1015736)
- Amberg, B., Romdhani, S., Vetter, T. (2007). Optimal Step Nonrigid ICP Algorithms for Surface Registration. CVPR.
  [PDF](https://shapemodelling.cs.unibas.ch/gravis-literature/publications/2007/CVPR07_Amberg.pdf)
- Noh, J., Neumann, U. (2001). Expression Cloning. SIGGRAPH. [SIGGRAPH history](https://history.siggraph.org/learning/expression-cloning-by-noh-and-neumann/)
- Botsch, M., Sorkine, O. (2008). On Linear Variational Surface Deformation Methods. IEEE TVCG. [PDF](https://cg.cs.tu-dortmund.de/publications/2008-survey.pdf)
- Li, H., Weise, T., Pauly, M. (2010). Example-based Facial Rigging. SIGGRAPH. [EPFL](https://infoscience.epfl.ch/record/149375)
- MediaPipe Face Landmarker guide: [developers.google.com](https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker)
- MediaPipe 3D Face Transform (blog): [developers.googleblog.com](https://developers.googleblog.com/en/mediapipe-3d-face-transform/)
- MediaPipe issue 5945 (camera intrinsics of the transformation matrix): [github.com](https://github.com/google-ai-edge/mediapipe/issues/5945)
