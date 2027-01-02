# AD-053 — Performance capture: performer set ↔ character set

**Status:** ACCEPTED (2026-12-26, Manu: „P1-P12 wie empfohlen“; every row of §16 decided as its recommendation). **Slice 1
built 2026-12-26** (implementation note §18); its Praxistest §14.1 is open. **Slice 2 built 2026-12-28** (§19), Praxistest
§14.2 open. **Slice 3 built 2026-12-28** (§20: Core layers, format 24, import, video sync), Praxistest §14.3 open.
**Repairs to slices 1-3 built 2026-12-29** (§21: wrong frames, out-of-date targets, protected targets), Praxistest
§14.3b open. **Slice 4 built 2026-12-30** (§22: combination correctives, format 25), Praxistest §14.4 open.
**Transfer accuracy, head and curve tools built 2027-01-02** (§23), Praxistest §14.6 open; **live
preview as a trial 2027-01-02** (§24), Praxistest §14.7 open; slice 5 not built. Proposed 2026-12-25. Second opinion
[DEVCHAT-001](../archive/performance_capture/reviews/AD-053_REVIEW_DEVCHAT_001.md) (planning project "Mirai Bastel",
2026-12-25): ACCEPT WITH CHANGES; every required change is accepted and worked in (disposition §15).
**Baseline:** `main` @ `f77a3148`. **Type:** C, Architecture Gate, docs only (M5: Discovery → Production after Manu).
**Scope of the decision:** the long-term path from a recorded facial performance (MediaPipe take) to hand-editable
Gollum animation: performer set, per-frame solve, character set, animation layers, combination correctives, gap view,
optional residual. Full-body capture and speech/phoneme systems are out (§17); live puppeteering is a trial (§24).

Tags: `[V]` verified in code at the baseline · `[M]` measured (container, synthetic or Git data, never Manu's face) ·
`[L]` literature or vendor documentation, read · `[H]` hypothesis or estimate · `[R]` recommendation · `[O]` open for
Manu. Every agent choice is `PROVISIONAL` until Manu decides; names in `code` are working names.

---

## Kurzfassung für Manu (Deutsch)

**Worum es geht.** Du willst aus deinen Gesichtsaufnahmen Gollum-Animation bekommen, die du von Hand weiter bearbeiten
kannst: in der Form (die Morph-Ziele) und in der Bewegung (die Keys). Du hast am 2026-12-25 gesagt: die empfohlene
Langzeitlösung, auch wenn sie groß ist, keine Zwischenlösung. Dieses Dokument beschreibt diese Lösung und schneidet
sie in fünf Stücke.

**Die Idee in drei Sätzen.**
1. Es gibt zwei Sätze von Ausdrücken mit denselben Namen (z. B. „Lächeln links“, „Brauen innen hoch“): einen
   **Darsteller-Satz** – deine eigenen Ausdrücke, einmal aus einer kurzen Bewegungs-Aufnahme gemessen, nie von Hand
   geformt – und einen **Gollum-Satz** – Gollums Morph-Ziele, die du formst.
2. Für jedes Bild einer Aufnahme rechnet Mirai aus, **wie viel** von jedem deiner Ausdrücke gerade im Gesicht ist
   (z. B. 40 % Lächeln links, 10 % Brauen hoch). Diese Zahlen werden zu Keys auf Gollums gleichnamigen Zielen.
3. Formst du ein Gollum-Ziel um, ändert sich, **wie** Gollum in allen Aufnahmen aussieht – aber nie, **wann** und
   **wie stark** er es tut. Das Timing gehört der Aufnahme, das Aussehen gehört dir.

Kiefer, Lider und Blick laufen weiter über ihre vorhandenen Regler; die Rechnung oben deckt den Rest (Brauen, Wangen,
Nase, Mund).

**Was du von Hand machen kannst.** Die Aufnahme liegt als eigene, gesperrte Ebene in der Zeitleiste; darüber liegt
eine Hand-Ebene, in der du Keys setzt, die zur Aufnahme dazukommen. Eine neue Aufnahme ersetzt nur die
Aufnahme-Ebene, deine Hand-Ebene bleibt. Eine Region (z. B. Mund) kannst du stumm schalten oder abschwächen.
Kombinations-Korrekturen (z. B. „Lächeln bei offenem Kiefer“) kommen dazu. Eine **Lückenansicht** zeigt pro Bild und
Region, was dein Gollum-Satz nicht erklärt; ein optionaler Rest-Weg kann das Fehlende als letzte Ebene zumischen –
nur als Zugabe, nicht als Fundament.

**Warum so.** So machen es die großen Werkzeuge im Kern auch (Faceware, MetaHuman Animator, ARKit/Live Link Face,
die Fachliteratur): Gewichte pro Bild, auf einen Satz gleichnamiger Ziele übertragen, danach Ebenen zum Nacharbeiten.
Ein reiner Punkt-Cache (der Rest-Weg allein) hätte keine Regler, an denen du drehen kannst.

**Die fünf Stücke (jedes endet mit einem Praxistest auf Head_14).**
1. **Dein Gesicht aus deinen eigenen Ausdrücken nachbauen** – noch ohne Gollum. Prüffrage: „Erkennt Mirai mein
   Gesicht aus meinen eigenen Ausdrücken wieder?“ (nebeneinander, mit Lückenansicht). Keine Kern-Änderung.
2. Gollum-Ziele aus deinen Ausdrücken vorschlagen lassen (über „Gesicht zuordnen“); was du umformst oder behältst,
   ist geschützt. Hier siehst du schon eine Aufnahme auf Gollum (P-12, entschieden) – ohne Keys, ohne Speichern,
   bevor der Kern geändert wird.
3. Aufnahme in Mirai importieren: Aufnahme-Ebene + Hand-Ebene, Video läuft synchron. Hier ändert sich der Kern und das
   Dateiformat (Version 24).
4. Kombinations-Korrekturen (Dateiformat 25).
5. Lückenansicht auf Gollum und die optionale Rest-Ebene.

**Entschieden (2026-12-26):** „P1-P12 wie empfohlen“ – alle zwölf Punkte in §16 wie empfohlen.
**Gebaut:** Stück 1 bis 3 (2026-12-26 bis 2026-12-28) und Stück 4, die Kombinations-Korrekturen (2026-12-30, §22,
Praxistest §14.4). Stück 5 ist nicht gebaut.

**Was ich von dir brauchte:** die Entscheidungstabelle in §16 (zwölf Punkte, je eine Frage, je eine Empfehlung). Die
Zweitmeinung aus „Mirai Bastel“ ist da: Grundidee bestätigt, die Technik an mehreren Stellen genauer gemacht; alles
ist eingearbeitet (§15). Neu sind zwei Fragen an dich: ob die Gewichtskurven deiner Aufnahmen ins Git dürfen (P-11)
und ob Gollum schon vor der Kern-Änderung eine Vorschau bekommt (P-12).
**Deine Aufnahmen und dein Darsteller-Profil kommen nie ins Git** (deine Regel; eigener Ordner, git-ignoriert).

---

## 0. Inputs and what this AD does with them

### 0.1 Artist decisions (recorded)

- **Manu, 2026-12-21** (research report §11.3): „Motion Capture soll mit den vorhandenen Mitteln brauchbare Daten
  liefern, von Hand nachbearbeitbar in der Form (Morph-Targets) und in der Animation (Keys).“ Asked whether shape or
  animation, his answer the same day was „eine Mischung“. This AD reads it as: both handles must stay live at the same
  time — the targets (shape) and the keys (timing, amount) — and neither may be baked away.
- **Manu, 2026-12-25** (from the handoff, English paraphrase, not a quote): he wants the recommended long-term
  solution; a large build is fine; interim solutions are not wanted. This AD therefore extends nothing that only
  serves an interim path (the scene-copy output of `track_to_keys.py`, §1.2) and orders the slices so that every slice
  is a permanent part of the final pipeline, never a throwaway.

### 0.2 Engineering decisions (set in the project chat), checked against the code

| # | Decision (short) | Checked against the code at `f77a3148` | Consequence here |
|---|---|---|---|
| E-a | Performer set (from a range-of-motion take, never sculpted) and character set (Gollum's sculpted targets) with shared names; weights solved against the performer set, applied to the character set | Morph targets are point layers keyed by `LayerId`, weights per (object, layer) [V `core/mesh.py` `PointLayerInfo`, `mirai/animation/channels.py:60` `morph_channel`]; the mix is `p = b + Σ (w/100)·d` [V `morph_mix.py:5`], so a target edit changes the look in every frame and leaves the weights untouched [V by the formula] | Holds as stated. Needs the name ↔ `LayerId` binding (§5.3) |
| E-b | Jaw, lids, gaze through their controls; solve on geometry; MediaPipe scores at most a prior; temporal filtering on the source | `jaw.open` / `lid` / `gaze` kinds exist [V `channels.py:36` `ORDER`]; the per-frame jaw split exists [V `face_retarget/jaw.py` `estimate`, `participation`, `remove`, `gollum_fraction`]; the 52 scores are CSV columns [V `export.py` `ARKIT_BLENDSHAPES`]; **no One-Euro filter exists in code** [V grep: only in docs] | Holds. The filter is new code (slice 1) |
| E-c | Character targets proposed via Face Mapping; an artist-edited target is protected | Face Mapping has `origin` auto / artist and "artist wins" on its anchors [V `face_mapping.py:47`, `:291`]; it proposes one shape per call [V `retargeter.frame`]; it has no notion of a target set | Needs a `character_set` block in the sidecar (§5.3), a shared-contract change → SO-4 |
| E-d | Capture layer + additive hand layer per channel; a re-take replaces the capture layer only; mute / blend per channel or region | `Animation` has one flat track list, channels unique, no layers [V `core/animation.py:187`, uniqueness check in `__post_init__`]; AD-046 §11 excludes NLA and layers [V doc] | **Confirmed: needs `src/core` and a format version** (24 under the E1 rule, §9). Unconfirmed item answered |
| E-e | Combination correctives (a target driven by two sources) extending AD-045 | `MorphDriver` has one source (`kind`, `bone`, `a`, `b`); `DRIVER_KINDS` is a closed tuple [V `core/mesh.py:120`, `:134`]; AD-045 R4 names combinations as later additive fields or a `"drivers"` list [V doc] | **Confirmed: needs `src/core` and a format version** (25, §9). Unconfirmed item answered |
| E-f | Gap view per frame and region | 21-region table on the canonical face exists [V `face_retarget/regions.py`, `data/mediapipe_canonical_regions.npz`]; overlays with per-point colours exist [V `viewport/gl_point_overlay.py`, `gl_reference_lines.py`] | App-only, derived (§5.7) |
| E-g | Optional residual (path B cache, 0–100 %, bake a frame) as the last layer | Path B is described only [V research §10.2; no code] | Slice 5; surface-chain contract change → SO-3 |
| E-h | Whole flow inside Mirai; no scripts or scene copies | Video lane [V AD-047 §15], face-mesh reader [V `mirai/media/face_mesh.py`], timeline [V], Face Mapping room [V] exist; the only path from a take to keys today is the experiment script `track_to_keys.py`, which writes scene copies [V its docstring] | Slice 3 replaces the script path; P-10 decides the promotion of its mapping |
| E-i | Performer profile separate from the character | No performer concept exists; the Face Mapping intent is per head [V `face_mapping_files.py`] | Own file `mirai-performer/1` outside Git (§5.2) |

Unconfirmed items from the handoff, now: E-d and E-e need `src/core` and a format each (above). Useful set size: 16
or 33 names, switchable in slice 1, settled by Manu's eye (§5.1, P-2). Per-frame solve cost: measured in the container
on synthetic data, estimated for the reference PC with `[H]` (§12).

---

## 1. Audit (M1): what exists, what was tried, what was rejected

**Two lines (M1).** Exists: jaw / lid / gaze / morph keys (AD-046), single-source drivers (AD-045), Face Mapping with
artist-wins anchors and regions (AD-051/052), the video lane (AD-047), the face-mesh reference (AD-050), and an
experiment script that writes keys from a take into scene copies. Tried and rejected: pure deformation transfer and
dense/RBF for shapes (research §3), fixed maps by topology or skin weights for the jaw (research §6), a vertex cache as
the only output (research §10.2, kept as "later").

### 1.1 Where each part attaches

| Part | Exists at the baseline | Attach point |
|---|---|---|
| Take file | `.facemesh.npz` `mirai-face-mesh/1`: 478 landmarks per frame, real times, no-face rows, optional matrices [V AD-050 §3, `media/face_mesh.py`] | Read by the performer room and the importer; matrices required (perspective unproject, research §5) |
| Head-motion removal | `face_retarget/take.shapes()`: unproject + Procrustes on stable points [V] | Reused per frame |
| Jaw split | `jaw.estimate` / `participation` / `remove` / `gollum_fraction` [V] | Reused per frame; the fraction becomes `jaw.open` |
| Lids | `lid` kind −100…100 [V `channels.py:135`]; `track_to_keys.py` normalizes closure [V] | Aperture as a fraction of the performer's own range (§6.3) |
| Gaze | `gaze` kind, degrees, float [V `channels.py:201`]; `track_to_keys.py` maps iris to angles [V] | Reused mapping after promotion (P-10) |
| Morph weights | `morph` kind, whole percent −100…200, rounded [V `channels.py:254`, `:273`]; a target that follows a driver is skipped [V `apply_all`] | Capture writes here through layers (§5.4) |
| Evaluation | `AnimationController.evaluate`: one value per live track, kind order jaw → lid → morph → gaze [V `controllers/animation.py:240`] | Becomes layer-aware (§7) |
| Undo | `AnimationCommand` swaps the frozen `Animation` [V]; `FaceMappingCommand` value swap [V]; `CompositeCommand` bundles [V `scene_objects.py:539`] | Reused unchanged (SO-5) |
| Drivers | `MorphDriver` single source, derived overlay [V] | Extended (§5.5) |
| Mix / surface chain | morph → skin → SubD [V `surface_chain.py`, AD-028 §5.1]; `MixSurface.update` recomputes changed slots [V `morph_mix.py:172`] | Unchanged order; residual is a last morph-stage term (§5.6) |
| Regions | 21 regions on 852 canonical triangles [V `regions.py`] | Solve masks, gap view, region mute |
| Overlays | `GLReferenceLines` (any positions, flat colour), `GLPointOverlay` (per-layer colours) [V] | Side-by-side rebuild and gap colours |
| Video | session only, no Undo, frames 0-based; animation frames 1-based; **no sync between video and timeline** [V AD-047 §15, §15.1] | Sync added in slice 3 (§5.8) |
| Format | newest 23 (gaze); writer cascade picks the lowest version that holds the content; older builds refuse newer files [V `core/serialization.py:201`–`239`]; 24 unclaimed [V grep] | 24 layers, 25 combination drivers (§9) |

### 1.2 The experiment path (what slice 3 replaces)

`experiments/face_tracking_mediapipe/track_to_keys.py` reads the CSV `mirai-face-track/0` and writes jaw, lid, gaze and
(with `--morph-map`) morph keys into **a copy of the scene**, replacing existing tracks of those channels [V
docstring]. Its weakness for the goal is structural, not a bug: the keys land in the same tracks the artist edits, so a
re-run wipes hand work; MediaPipe's scores, not the geometry, drive the morphs; and the scene-copy route violates E-h.
Its jaw / lid / gaze mappings are the reusable part (P-10).

### 1.3 AD-050 §7 Phase 3 (source-side correction layer)

AD-050 §7 proposes editing the tracked face mesh itself as a correction layer (P3-1 … P3-5 open). With this AD,
corrections belong on the character targets (shape) and on the hand layer (timing). `[R]` park AD-050 Phase 3; a
cross-link line in AD-050 §7 says so.

---

## 2. How others do it

- **Lewis et al. 2014, "Practice and Theory of Blendshape Facial Models" (Eurographics STAR)** `[L]`: per-frame
  weights from tracked data are "a constrained linear problem … quadratic programming" (§5.2); retargeting through a
  "corresponding parameterization" means "the same number of targets, with the same semantic function", and "the
  weights are simply copied" (§5.3); a combination corrective `w1·w5` makes the model quadratic (§3.3); crosstalk
  between non-local targets is the classic failure (§7.1); bounds slightly relaxed beyond [0, 1] help (§7.5). This AD
  is the §5.3 scheme with a §5.2 solve.
- **Li, Weise, Pauly 2010, example-based facial rigging** `[L]`: build a person-specific blendshape set from a few
  training poses with the same controller semantics as a generic rig. Here: the performer set is measured directly
  from the ROM take instead; Li 2010 is the later option for fewer ROM poses (§3.1 option D).
- **Ribera, Zell, Lewis, Noh, Botsch 2017, ROM-based retargeting** `[L]`: actor ROM sequence + character
  blendshapes + sparse correspondences, solved as a manifold alignment; heavier, rejected for now (§3.1 option E).
- **Seol et al. 2011, artist-friendly retargeting** `[L]`: the weights should look like an animator's (sparse,
  editable), dense weight curves simplified. Named for the later "merge layers and reduce keys" step (§13, later).
- **Li et al. 2013, on-the-fly correctives** `[L]`: adaptive PCA correctives added to the blendshape model raise
  expressiveness. Same family as the residual layer (§5.6), here kept optional and last.
- **MetaHuman Animator** `[L]`: one Identity per performer (neutral required, teeth strongly recommended); a
  Performance asset solves a take and exports an Animation Sequence; Epic "recommends not changing the tracks in
  Sequencer" — hand work goes into additional layers. This AD has the same split: performer profile ↔ Identity,
  capture layer read-only, hand layer on top.
- **Faceware Retargeter** `[L]`: character setup done once and saved; poses chosen on extreme frames and grouped by
  region; AutoSolve and a shared pose database; it "generates keyframes on your rig" for any keyable attribute; then
  pruning, smoothing and a timing tool. This AD takes the per-region pose picking and the "keys on rig controls"
  output, and keeps the solve on geometry.
- **ARKit / Unreal Live Link Face** `[L]`: 52 named blend-shape coefficients from 0.0 (neutral) to 1.0, "use as many
  or as few as you like"; the character needs "a set of blend shapes that match" by name, `LiveLinkRemap` renames.
  This AD borrows the names (§5.1), not the scores as truth (E-b).
- **Maya animation layers** `[L]`: Additive layers sum onto the layers below, Override replaces them, each layer has
  a weight; mocap guidance: "edit only those specific points … leave the rest of the data untouched". **Maya
  combination targets** `[L]`: Multiplication, Lowest weighting, Smooth. This AD takes Additive + Override and
  Multiplication + Lowest.
- **Blender 4.4 slotted actions** `[L]`: currently "one Layer and one Strip per Action"; layered actions are planned;
  NLA still does the layering. Confirms that a flat key store (like AD-046 today) needs a layer step for this use.
- **Internal research** `CHARACTER_SYSTEMS_RESEARCH.md` O-06 `[L]` (ngSkinTools: "an intent layer over a final state
  is only consistent if nobody touches the final state directly") → the capture layer must be read-only; O-15
  (direct-manipulation blendshapes) → later, not here.

---

## 3. Options considered

### 3.1 Where the per-frame weights come from

| Option | Description | Verdict |
|---|---|---|
| A | MediaPipe's 52 scores, mapped by gain/offset (today's `--morph-map`) | Rejected as foundation `[R]`: the scores are a classifier output, not a measurement of Manu's face; no gap view possible. Kept as an optional prior (§6.2) |
| B | Path B per-frame vertex cache as the output | Rejected as foundation (research §10.2; Manu's 2026-12-21 intent): no handles. Kept as the last, optional layer (§5.6) |
| C | **Performer set from a ROM take + bounded least-squares solve per frame on geometry** | **Recommended** `[R]`: Lewis §5.2/§5.3 `[L]`; measured cheap and accurate on synthetic data (§12.1) |
| D | Li 2010 example-based: fit a full performer set from a few poses | Later option `[R]` if Manu finds the ROM take too long; same data model |
| E | Ribera 2017 ROM manifold alignment directly to the character | Rejected for now: no hand-editable intermediate (the performer set) and more maths than the reference PC needs |
| F | Learned / deep solve | Rejected: training data, GPU, reference PC (Q9550, no AVX) |

### 3.2 Where the capture lives

| Option | Description | Verdict |
|---|---|---|
| A | Dense keys in the existing base tracks | Rejected `[R]`: a re-take overwrites hand edits (E-d); 8.4 MB in memory and 86 ms load per 30 channels × 1 min as `Key` objects [M] |
| B | **Layers in the Core `Animation` + sampled tracks (format 24)** | **Recommended** `[R]`: version-gated, saved with the scene, one Undo swap, the hand layer's meaning tied to the capture under it; 0.52 MB in memory, 0.17 MB JSON [M] |
| C | A capture sidecar beside the scene | Rejected for the same reasons AD-046 rejected sidecars (§2 options B/C: lost on save-as, no Undo, two truths) |

### 3.3 How a name finds its Gollum target

| Option | Verdict |
|---|---|
| Layer-name convention ("mouthSmileLeft" as the target's name) | Rejected: renaming a target breaks takes silently; names are the artist's |
| A Core field on `PointLayerInfo` | Rejected: a format change for app knowledge; the binding is Face Mapping's business |
| **A `character_set` block in the Face Mapping sidecar** | **Recommended** `[R]`: lives with the mapping that proposes the targets; carries the protection state (§5.3); SO-4 |

### 3.4 Where the performer profile lives

| Option | Verdict |
|---|---|
| In the scene | Rejected: personal geometry in a file that may go to Git; not reusable across characters (E-i) |
| In the facemap sidecar | Rejected: the sidecar belongs to one head; E-i |
| **Own file `mirai-performer/1` in a git-ignored folder** | **Recommended** `[R]`, P-4 |

### 3.5 Combination correctives

AD-045 R4 left two routes: additive fields on the same `MorphDriver` record, or a `"drivers"` list. `[R]` additive
fields (one optional second source + a combine rule), because no case for three sources exists and a list would make
every reader handle N. §5.5.

---

## 4. Recommendation and pipeline

```
 ROM take (.facemesh.npz + video)          Performance take (.facemesh.npz + video)
        │                                          │
        ▼  performer room (slice 1)                ▼  importer, worker thread (slice 3; slice 1 shows it)
 neutral range + one frame per expression    source filter (One-Euro, offline, on landmarks)
        │                                          │
        ▼                                          ▼  take.shapes(): unproject + Procrustes (head motion out)
 PERFORMER SET  mirai-performer/1               │
 (468 pts, cm, jaw removed, region-masked,       ├─ jaw split ─────────────► jaw.open   (existing control)
  L/R split, relative to neutral)                ├─ lid aperture ──────────► lid        (existing control)
        │                                        ├─ iris ──────────────────► gaze       (existing control)
        └────────── G = DᵀρD ──────────────────► └─ bounded LS on the jaw-removed rest ─► w_k(t) per name
                                                                                     │
                                       character_set (facemap sidecar): name → LayerId on Gollum
                                                                                     ▼
  base tracks ─► CAPTURE layer (replace, read-only, weights per channel) ─► HAND layer (additive) ─► control values
                                                                                     ▼
                         drivers (single + combination, §5.5) ─► morph mix ─► [residual, §5.6] ─► skin ─► SubD
```

Gap view (§5.7): performer side = tracked − rebuilt per region (slice 1); Gollum side = what the character set does
not carry (slice 5).

---

## 5. Data model

### 5.1 The vocabulary

The names are ARKit's (as written by `export.py`, subject-relative L/R [V]), so the MediaPipe score of the same name
can serve as a prior and other tools' sets map by name `[L]`. From the 51 ARKit names in `ARKIT_BLENDSHAPES` (52 with
`_neutral`) [V], 18 go to existing controls and are **not** in the solve: `eyeBlink*` and `eyeLook*` (10) → lid and
gaze; `jaw*` (4) → jaw control (only `jawOpen` is driven today; `jawForward/Left/Right` are a known gap, §17);
`eyeSquint*`, `eyeWide*` (4) → lid controls. That leaves **33 expression names** [V by count]:

`browDownLeft`, `browDownRight`, `browInnerUp`, `browOuterUpLeft`, `browOuterUpRight`, `cheekPuff`,
`cheekSquintLeft`, `cheekSquintRight`, `mouthClose`, `mouthDimpleLeft`, `mouthDimpleRight`, `mouthFrownLeft`,
`mouthFrownRight`, `mouthFunnel`, `mouthLeft`, `mouthLowerDownLeft`, `mouthLowerDownRight`, `mouthPressLeft`,
`mouthPressRight`, `mouthPucker`, `mouthRight`, `mouthRollLower`, `mouthRollUpper`, `mouthShrugLower`,
`mouthShrugUpper`, `mouthSmileLeft`, `mouthSmileRight`, `mouthStretchLeft`, `mouthStretchRight`, `mouthUpperUpLeft`,
`mouthUpperUpRight`, `noseSneerLeft`, `noseSneerRight`.

**Core set of 16** (`PROVISIONAL`, for the slice-1 switch): `browDown L/R`, `browInnerUp`, `browOuterUp L/R`,
`cheekPuff`, `mouthSmile L/R`, `mouthFrown L/R`, `mouthPucker`, `mouthFunnel`, `mouthStretch L/R`, `noseSneer L/R`.
`mouthClose` is jaw-dependent by definition (lips together while the jaw is open) `[L ARKit]`; it stays in the 33 and
its behaviour is one of the slice-1 observations.

**Side convention.** ARKit and `face_retarget/source.py` are subject-relative; the CSV `L_*`/`R_*` columns are
viewer-relative; Mirai's bone token "Links" means the viewer's left [V, recorded in the project]. The vocabulary is
subject-relative throughout; the only translation point is the character-set binding (§5.3), which shows the Gollum
target's own name beside the expression name so a swapped side is visible once, at binding time.

### 5.2 Performer profile `mirai-performer/1` (app, file outside the scene, never in Git)

One `.performer.npz` per performer (`PROVISIONAL` folder: `performers/` at the repository root, added to
`.gitignore` in slice 1, the same rule as `recordings/` [V `experiments/face_tracking_mediapipe/.gitignore`]):

| Entry | Content |
|---|---|
| `meta` (JSON text) | schema `mirai-performer/1`, display name (local, free text), vocabulary id (`arkit-33/1`), created / changed dates, the ROM take's file name and SHA-256, the neutral frame range, per expression: picked frame(s), origin (`suggested` from the score peak / `artist` picked), L/R split on or off, solve settings (bounds, λ, prior weight, filter parameters) |
| `neutral` | float32 (468, 3), cm, aligned |
| `shapes` | float32 (33, 468, 3), cm, relative to neutral, jaw removed, region-masked |
| `masks` | float32 (33, 468), the soft region mask used |
| `noise` | float32 (468,), per-point rms over the neutral range (the gap view's unit, §5.7) |

Size ≈ 33 × 468 × 3 × 4 B ≈ 0.19 MB [arithmetic]. Unknown keys in `meta` are kept on rewrite (the facemap sidecar's
rule [V `face_mapping_files.py:141`]). The profile is reusable for any character whose character set uses the same vocabulary (E-i),
and a second performer is a second file. The profile's **content hash** is the SHA-256 of `neutral`, `shapes` and
`masks`, not of the file: `meta` holds a change date, so a plain re-save would look like a new profile (DEVCHAT-001
SO-4.5). A capture layer stores that hash in its `source` (§5.4), never the shapes, so a scene never carries face
geometry.

Iris points (10) are dropped (gaze has its own path); 468 remain.

### 5.3 Character set: a block in the Face Mapping sidecar (`<scene>.facemap.json`, `mirai-face-mapping/1`, SO-4)

Additive block `character_set` beside `intent` / `algorithm` / `derived`. It is **part of the immutable `FaceMapping`
value**, so the existing `FaceMappingCommand`, which swaps only `document.mapping` [V `controllers/face_map_room.py:138`],
covers it; no second command (DEVCHAT-001 SO-4.1).

```json
"character_set": {
  "vocabulary": "arkit-33/1",
  "entries": [
    {"expression": "mouthSmileLeft", "layer_id": 41, "layer_name": "Smile_L", "state": "proposed",
     "proposal_sha256": "…", "proposal_vertices_sha256": "…", "performer_sha256": "…",
     "performer_pick": {"rom_sha256": "…", "frame": 460, "neutral": [5, 60], "split": true, "build": 5}}
  ]
}
```

- `layer_id` names the Gollum target (a morph point layer of the head the sidecar names by object index [V AD-051
  §8.1]); `layer_name` is the check value, as `object_name` is for the head. Scene and sidecar are two files and can be
  restored separately: on a name mismatch the entry shows „umbenannt“ and nothing is written to that target (SO-4.3).
  A rename in the Morph panel takes the entry along (§21.3).
- **States** (SO-4.2, SO-4.4):
  - `proposed`: made by Mirai, untouched since. „Neu vorschlagen“ rewrites it.
  - `kept` („behalten“): the artist accepted a proposal unchanged; protected like `artist`.
  - `artist`: shaped by the artist, or an existing target bound by hand („dieses Ziel für diesen Ausdruck“, no
    proposal hash). Gollum's hand-made targets enter the set this way.
- **Detection by content:** `proposal_sha256` hashes the proposed offsets (VertexIds and offsets rounded to 1e-6 cm,
  sorted); `proposal_vertices_sha256` hashes the same over the proposal's own VertexIds only. Current hash equal →
  untouched. Otherwise, if the proposal's own vertices still hash equal and the target only gained vertices, the entry
  is **„nur Topologie geändert“** (a Loop Insert through the mouth interpolates new points into every target there [V
  AD-025]); these are listed separately with one action for all of them, and the panel says that an edit on the new
  points themselves cannot be told apart. Any other difference → protected as `artist`.
- **Re-run:** writes only `proposed` entries with an unchanged hash (and the „nur Topologie“ group after its one
  confirmation). A protected entry gets its new proposal as an explicit action („Neu holen“, one Undo step); never
  overwritten on its own (E-c). **Changed 2026-12-29 (§21.3):** the explicit action does not write over a protected
  target either; the new shape becomes a target of its own.
- A proposal run is one `CompositeCommand` (the targets' `MeshDeltaCommand`s + one `FaceMappingCommand`) [V both exist].
- A deleted target makes its entry dead (kept, shown as missing, like AD-046 D7 dead tracks).
- `performer_sha256` is the profile's content hash (§5.2). AD-051 §8 says the profile never contains performer data
  [V AD-051 §8]; a hash is not performer data, and that sentence is amended when slice 2 builds the block (SO-4.5;
  cross-link line in AD-051 now).
- An expression without an entry has no effect on Gollum; its weights are kept (§5.4, `expression` channels), and the
  Gollum-side gap view and the residual show it (§5.6, §5.7).

### 5.4 Core: animation layers and sampled tracks (format 24, SO-1)

Additive to `core/animation.py` (`PROVISIONAL` names); `Animation.tracks` keeps its exact meaning as the **base**:

```python
@dataclass(frozen=True)
class SampledTrack:
    channel: Channel
    start: int                      # animation frame of values[0]
    values: tuple[float, ...]       # one finite value per frame; linear in between

@dataclass(frozen=True)
class AnimationLayer:
    id: int                         # stable, unique, never reused (Animation.next_layer_id); the app names layers by it
    name: str                       # display only
    mode: str                       # "replace" | "add"
    weight: float = 1.0             # 0…1
    muted: bool = False
    outside: str = "none"           # outside a sampled track's frames: "none" (no effect) | "hold" (first / last value)
    tracks: tuple[Track, ...] = ()          # a keyed layer (hand) …
    samples: tuple[SampledTrack, ...] = ()  # … or a sampled layer (capture), never both
    channel_weights: tuple[tuple[Channel, float], ...] = ()  # 0…1, default 1
    source: str = ""                # versioned JSON written by the app, opaque to the Core, ≤ 4 KiB

Animation.layers: tuple[AnimationLayer, ...] = ()   # evaluated in order above the base
Animation.next_layer_id: int = 1
```

- **Validation (Core):** a layer holds keyed `tracks` or `samples`, not both — a sampled layer is read-only by
  construction, so no `locked` flag (DEVCHAT-001 SO-1); ids unique and below `next_layer_id`; a channel at most once
  per layer; finite values; weights in 0…1; `mode` and `outside` from closed tuples; `values` length ≤ a cap
  (`PROVISIONAL` 216 000 = 2.5 h at 24 fps); ObjectId remap and dead-object rules exactly as for base tracks (AD-046
  §3.4) for `tracks`, `samples` **and** `channel_weights`, including two deleted objects meeting on one dead channel
  (named test, SO-1).
- **The Core stores, validates, remaps, version-gates.** It does not evaluate or interpret `source` (as with `kind`
  today: "The Core does not interpret `kind` or `ref`" [V `core/animation.py:105`]).
- **`source` (app, JSON `mirai-capture-source/1`, `PROVISIONAL`):** role (capture / hand), take file name and SHA-256,
  video offset, **the fps used at import** (`set_settings(fps=…)` [V `controllers/animation.py:355`] can change the
  rate later; the samples then no longer match the video and the panel says so), profile content hash, vocabulary id;
  for a hand layer, the take SHA-256 its keys were made on. Unreadable text means „Herkunft unbekannt“ and never stops
  evaluation (SO-1).
- **Values stay in the kind's unit**: whole percent for jaw / lid / morph, degrees for gaze. The importer writes
  rounded percent (D4) — 1 % of a 1 cm target is 0.1 mm `[arithmetic]`, below MediaPipe's noise `[H]`.
- **Evaluation (app, §7):** per channel `v = base(t)` — the base track, or the kind's rest value when no base track
  exists, never the control's current value, which would feed the previous frame back in; for gaze the rest is 0° / 0°
  in mode „Ziel“, because evaluating a gaze channel sets „Ziel“ [V `GazeKind` docstring] (SO-1). Then per layer in
  order, skipping muted ones and frames outside a track under `outside = "none"`: `replace: v += W·(s − v)`,
  `add: v += W·a`, with `W = weight · channel_weight`; the kind clamps and rounds once at the end.
- **Keying with a layer:** the diamond keys the **active layer** (the hand layer when a capture layer exists, else the
  base, as today). In an additive layer the key stores `a = (desired − below) / W`, `below` being the value of the base
  and the lower layers at that frame; keying is refused while the layer is muted or `W = 0` (SO-1.1: the first
  version stored `desired − below`, which gives 40 instead of 60 for below 20 and W 0.5).
- **Two takes in one scene** (SO-1.2): with `outside = "none"` a capture layer acts only on its own frames, so take B
  from frame 100 leaves take A at frame 2 alone.
- **Re-solve and re-take (P-7, SO-1.3):** a re-solve of the same take replaces the capture layer's samples (and
  `source`); the hand layer stays valid. A **different** take replaces samples and `source` too; the existing hand
  layer stays, is shown as „aus früherer Aufnahme“ (its `source` names another take), and new keys go into a new hand
  layer, so keys made on two takes never mix in one layer. One Undo step each.
- **Unbound expressions** (SO-1.5): weights of names that have no Gollum target yet are kept as samples on kind
  `expression`, ref `(name,)`, object = the head. The app does not know that kind, so it is not live and is kept (D7)
  [V `channels.is_live`, `core/animation.py:105`]. Binding a target later converts that channel to `morph (layer_id,)`
  in one Undo step; no re-solve from take and profile, which live outside Git.
- **App code that reads only `animation.tracks` today** and must become layer-aware, named so slice 3 cannot miss one
  (unchanged, a scene with only a capture layer plays nothing and never gets the C1 hold) [V
  `controllers/animation.py`]: `evaluate` (returns early without base tracks, line 244), `live_posing`,
  `live_morph_objects`, `key_state`, `track_rows`, `manual_edit`.

### 5.5 Core: combination drivers (format 25, SO-2)

*Built 2026-12-30; what differs from this text is in §22.2.*

`MorphDriver` today: `kind`, `bone` (mandatory), `a`, `b`; `from_dict` accepts exactly these four keys [V
`core/mesh.py:134`]. Additive extension as **one nested optional value** instead of six flat fields, so impossible
combinations cannot be written (DEVCHAT-001 SO-2.4):

```python
@dataclass(frozen=True)
class DriverSource:               # the shape of today's first source, plus the morph kind
    kind: str                     # DRIVER_KINDS, now with "morph"
    bone: BoneId | None = None    # for jaw / lid / gaze kinds
    layer: LayerId | None = None  # for "morph": the source target on the same mesh
    a: float = 0.0
    b: float = 1.0

MorphDriver(kind, bone | layer, a, b, second: DriverSource | None = None, combine: str | None = None)
```

- `combine` ∈ {`"product"` (Maya Multiplication), `"lowest"` (Maya Lowest weighting)} `[L]`, valid only when
  `second` exists; switchable per target (P-8). A driver that uses none of the new parts is written with exactly
  today's four keys (byte-identical files).
- **Source value of `morph`:** `f = weight / 100`, negative counts as 0, above 100 % as 1; then the existing `a` / `b`
  ramp (SO-2.5).
- **No chains, both directions** (SO-2.3): a driven target is refused as a `morph` source, and a target that is a
  `morph` source is refused a driver. A deleted source target is a **dead source** (like a missing bone, AD-045 §4.3),
  not a refused delete.
- **Attach** (SO-2.1): `mesh_assembly.py` carries the driver with `replace(info, name=name)` [V line 284]. That is
  right for BoneIds (one scene rig) and wrong for LayerIds, which are per mesh; the reviewer's probe gave a source id 1
  the id 4 on attach, while id 1 there is another target. `layer` / `second.layer` are remapped after all layers of the
  result are allocated; a source outside the attached set becomes dead. Named test.
- **Refresh** (SO-2.2): `update_driven` runs after a pose change, a link change, History and load, **not** after a
  morph weight change [V callers `application.py:1248`, `:2353`, `:3441`, `controllers/morph.py:320`, `:1061`;
  `MorphController.set_weight` has none]. With kind order jaw → lid → morph, „smile × jaw“ would use the previous
  frame's smile. One refresh at the end of `AnimationController.evaluate` and one after a manual weight change. The C1
  hold keeps `driven_objects` only while a posing track is live [V `controllers/animation.py:416`]; it is extended to
  targets driven through a `morph` source while a morph track or a capture layer is live.
- `DRIVER_KINDS` gains `morph` → format 25 by the AD-045 R4 rule (a new kind = new format, fail-closed) [V doc].
- Evaluation stays a derived overlay, read **after** animation and layers set the weights (§7).
- The solve never sees correctives: the performer set stays linear (Lewis §3.3 `[L]`). The gap view is a **hint**
  where a combination corrective may help, not a measurement of it: a least-squares solve can spread part of a missing
  combination over other weights, so the artist's eye decides (SO-2, wording).

### 5.6 Residual (slice 5, SO-3)

- **Definition** (DEVCHAT-001 SO-3.1): `R(t) = transfer( x(t) − n − Σ_{k bound} w_k(t)·d_k )` — the performer's
  motion that the **bound** names do not carry, taken to Gollum by the existing hybrid (`retargeter.frame`, jaw
  removed). An expression without a Gollum target therefore lands in `R` and in the Gollum-side gap view instead of
  vanishing (the first version used the performer residual over all names, which stays ≈ 0 for an unbound expression).
  `R` is **not** compared with Gollum's sculpted targets: it would then undo the artist's deliberate changes. Cache
  inputs: take, profile content hash, the mapping, Gollum's topology and the list of bound names — not the target
  shapes.
- **Follows the capture layer** (SO-3.2): the layer's mute, weight and region weights scale `R`, so a muted mouth
  loses its residual motion too. Region weights need a per-vertex mask on Gollum: the Face Mapping regions of the head
  (AD-052, mapping-owned, artist overrides kept) `PROVISIONAL`; channel → region from the vocabulary table.
- **Storage** (SO-3.3, SO-1.4): `.npy` (float32 frames × V × 3, memory-mapped — NumPy ignores `mmap_mode` for `.npz`
  and returns a normal array [V probe, NumPy 2.5]) plus a small JSON (inputs' hashes, VertexId order, capture layer id)
  in `<scene>.capture/layer-<id>/`, named by the layer id, never its name (renames, duplicates, characters Windows
  forbids). ≈ 82 MB per minute on Head_14 `[arithmetic]` (Head_09: 65 MB, research §9.3).
- Applied as the **last term of the morph stage**, `p = b + Σ(w/100)·d + r·m·R(t)` (`m` = the capture layer's
  strength incl. the region mask), before skin — position agreed by the reviewer.
- **Strength `r`** (0…100 %): app channel kind `residual`, ref `(layer_id,)`, object = the head; keyable. The Core does
  not interpret kinds [V `core/animation.py:105`], so no format of its own; an older build keeps the track as not live
  [V `is_live`].
- **Surface identity** (SO-3.4): `MixSurface.update` and `mix_of` compare only weights [V `morph_mix.py:243`,
  `morph_targets.py:784`]; with `R` the take, frame and strength join the comparison, or picking accepts a stale
  surface. The reference `morph_mix.evaluate` [V line 82] gains the term; `bake_mix` [V `controllers/morph.py:670`]
  leaves `R` out (stated in its UI text).
- **Cost** (SO-3.5): any topology edit makes the cache stale, so the residual is off until a rebuild (≈ 2.5–5 min per
  minute of take on the reference PC, research §9.1 `[H]`); a stale cache is not applied and says so. Save As does not
  copy the cache; it is reported as missing.
- „Bild als Ziel backen“: copies `R(t)` into a new target (one Undo step); the artist then shapes it, binds it as a
  combination corrective or leaves it as a one-off.

### 5.7 Gap view (derived, app only)

- **Performer side (slice 1, revised 2026-12-27, §18.2):** per region (the 21 canonical regions [V], lid margins left
  out) the rms error `e` tracked ↔ rebuilt, the rms motion `m` from the neutral and the rms neutral noise `σ`
  (`noise`, §5.2); the gap is the unexplained share `sqrt(max(e² − (2σ)², 0)) / max(m, 1 mm)`. Bins `PROVISIONAL`:
  < 25 % green „erklärt“, 25–50 % yellow „teilweise“, ≥ 50 % red „fehlt“. (First built as `e / σ` with bins 2× / 4×:
  95 % red on Manu's take.) Shown on the rebuilt face as `GLPointOverlay` colours [V], and as a strip "Lücke" (worst
  region per frame) under the video lane.
- **Gollum side (slice 5):** the same per-region magnitude of `R(t)` on Gollum's surface.
- Never saved; recomputed from profile + take (cheap, §12).

### 5.8 Video and timeline sync (slice 3) — a contract change (SO-5.2)

„The video is the master clock“ changes two decided behaviours: `AnimationController.tick` keeps its own time (AD-046
D8) [V `controllers/animation.py:217`], and video and timeline are deliberately separate (AD-047 §15) [V doc]. It is
therefore its own item, an AD-047 addendum and an AD-046 D8 amendment when slice 3 builds it (DEVCHAT-001 SO-5.2).
`PROVISIONAL` answers:

- **Who supplies the time:** `Application` forwards the video's shown frame to the `AnimationController` each tick
  (controllers do not import each other, AD-027); any new `AppServices` member names its reason (AD-027).
- **When:** only while a capture layer's take matches the loaded video (SHA-256) and „Synchron“ is on; otherwise both
  run separately as today.
- **Mapping by time, not by index:** `t = (frame − start) / fps + offset / fps` with the fps recorded at import
  (§5.4); the importer resamples the take's real times [V AD-050 §3]. Animation frame N+1 ↔ video frame N holds only
  when the rates match [V AD-047 §15]. With different rates the shown animation frame is `round(t · fps)`: frames may
  repeat or skip, never drift.
- **Loop:** animation loop on → the video seeks to the range start; off → playback stops at the end of the range and
  the video pauses. Whichever ends first (range or video) stops both.
- **Video removed:** the timeline falls back to its own clock at the current frame, no jump.
- Scrubbing the timeline seeks the video with the existing coalesced exact seeks [V AD-047 §7]. Nothing about the
  video is saved beyond the take reference in `source` and the scene's working references (AD-047 §16).

---

## 6. The solve

### 6.1 Building the performer set (slice 1)

1. Neutral = mean of the aligned, jaw-removed frames in the marked neutral range; `noise` = their per-point rms.
2. For each expression: the picked frame averaged with up to 3 neighbours each side while the pose holds (within
   2.5 × √2 × the noise in every region; added 2026-12-27, §18.2), aligned (`take.shapes`), jaw removed (`jaw.remove`),
   minus neutral, multiplied by the expression's soft region mask (vocabulary → regions table, `PROVISIONAL`), so a
   smile cannot leak into the brows (Lewis §7.1 crosstalk `[L]`).
3. L/R split for a symmetric performance: one take of "smile", split by a smooth weight across the canonical face's
   midline (`PROVISIONAL` width 1 cm); a one-sided performance can replace either side.
4. Suggestion: the frame where MediaPipe's own score of that name peaks inside the ROM take is offered as the default
   pick (origin `suggested`); Manu confirms or moves it (origin `artist`). A score that never leaves the noise suggests
   nothing: three movements are looked up in the measured motion instead, else „nicht gefunden“ (2026-12-29, §21.1).

### 6.2 Per frame

Minimize over `w ∈ [lo, hi]^K`:

`Σ_i ρ_i ‖x_i(t) − n_i − Σ_k w_k d_ki‖² + β Σ_j ‖g_j(x(t) − n − Σ_k w_k d_k)‖² + λ‖w‖² + μ‖w − p(t)‖²`

(`g_j` = the upper-minus-lower vector of the j-th inner-lip pair, β = 25 `PROVISIONAL`: added 2026-12-27, §18.1.)

- `x(t)`: the source after the offline One-Euro filter (on landmarks, E-b), alignment and jaw removal.
- `ρ_i`: 0 on lid-margin and iris points (lids have their own path), 1 elsewhere (`PROVISIONAL`).
- `lo = 0`, `hi = 1` or slightly relaxed (`1.2`, Lewis §7.5 `[L]`) — a slice-1 switch.
- `λ` small (`PROVISIONAL` 1e-3 relative to `trace(G)/K`); `μ = 0` by default, `p(t)` = MediaPipe's score for the
  same name (the prior variant).
- Solved exactly by a primal active set (NumPy only, no SciPy [V `requirements.txt`]) on the K × K Gram matrix
  `G` built once per profile; per frame only `b(t)` (K × 1404 multiply-adds) and a few K × K solves, warm-started from
  the frame before. (Slice 1 first used projected gradient, FISTA with 150 iterations; replaced 2026-12-27, §18.1.)

### 6.3 Controls

- **Jaw:** angle from `jaw.estimate` / `participation` → `gollum_fraction(angle, open_deg)` [V] → `jaw.open` %. The
  O-5 choice (same angle vs same opening) is already part of the Face Mapping intent (research §11.3) and stays there.
- **Lids:** upper/lower aperture as a fraction of the performer's own range (closed and wide frames from the ROM
  take) → `lid` %; blink and squint both land here (the dropped `eyeSquint`/`eyeWide` names).
- **Gaze:** the iris mapping of `track_to_keys.py` (after P-10).
- **Head rotation:** removed by Procrustes and not carried anywhere yet — a named gap (§17), needs a bone-rotation
  kind.

---

## 7. Evaluation order (surface chain unchanged in order)

1. Per channel: base → layers in order (capture replace, hand add) → clamp / round (§5.4). Kind order as today: jaw →
   lid → morph → gaze [V `channels.py:36`].
2. Drivers: single and combination, from the control values and the non-driven morph weights (§5.5), refreshed once
   at the end of `evaluate` and after a manual weight change (SO-2.2). A driven target's own tracks stay skipped [V
   `MorphKind.apply_all`].
3. Morph mix `b + Σ(w/100)·d` [V], then the residual term (§5.6, only with a valid cache and `r > 0`).
4. Skin, SubD [V `surface_chain.py`].

The C1 surface hold (AD-046, extended in §5.5) and `MixSurface.update` (only changed slots) [V] stay the performance
guards; a capture changes most weights every frame, which is the measured case in §12.2.

---

## 8. Ownership

| Where | What |
|---|---|
| `src/core/animation.py` | `AnimationLayer`, `SampledTrack`, `Animation.layers`, `next_layer_id`, validation, remap, (de)serialization (format 24) |
| `src/core/mesh.py` | `DriverSource`, `MorphDriver.second` / `combine`, `morph` source kind, no-chain check (format 25) |
| `src/core/serialization.py` | the two version constants and cascade rows |
| `src/mirai/mesh_assembly.py` | Attach remaps `morph` sources (§5.5) |
| `src/mirai/performer/` (new) | profile read / write, content hash, ROM shape builder, One-Euro, solver, gap maths (pure, headless-tested) |
| `src/mirai/capture/` (new) | importer (worker, reusing the `face_retarget/worker.py` pattern), `source` JSON, layer evaluation helpers, re-take, video sync glue |
| `src/mirai/animation/` | layer-aware `evaluate` and the five other readers of `animation.tracks` (§5.4), active-layer keying; kinds unchanged except the new `residual` kind (slice 5) |
| `src/mirai/face_mapping*.py`, `controllers/face_map_room.py` | `character_set` inside the `FaceMapping` value, batch proposal, states, name check |
| `src/mirai/morph_drivers.py`, `morph_mix.py`, `morph_targets.py` | combination evaluation and refresh; residual term and surface identity (slice 5) |
| `src/viewport/` | nothing new: two `GLReferenceLines` (tracked / rebuilt), `GLPointOverlay` colours [V] |
| `src/gui/` | performer panel, layer rows in the timeline, gap strip; Animation work area (AD-030 §16) |
| Sidecars | `<scene>.facemap.json` `character_set` (SO-4); `<scene>.capture/layer-<id>/` residual `.npy` + JSON (slice 5) |
| Personal, git-ignored | `performers/*.performer.npz`, takes and videos (Manu's rule); `*.capture/` (rule added in slice 1 whatever P-11 says); scenes with a capture layer stay local like Head_14, tests use synthetic takes only (P-11, decided 2026-12-26) |
| `experiments/` | `track_to_keys.py` stays until P-10; archived after slice 3 with a date |

No key bindings in any slice (CLAUDE.md; Manu approves keys in practice).

---

## 9. File-format impact

- **24 (layers)** and **25 (combination drivers)** under the AD-046 E1 rule: whichever is built first takes the next
  free number [V AD-046 §5.3]; if another AD claims 24 first, these shift. Each is written only when its content
  exists (the writer cascade picks the lowest version that holds the content [V `serialization.py`]): a scene without
  layers and without combination drivers stays byte-identical to today's writer `[R, test]`.
- Fixed before 24 is built (DEVCHAT-001 SO-1): layer `id` and `next_layer_id`, `outside`, tracks-or-samples, no
  `locked`, `source` as versioned app JSON. Fixed before 25 (SO-2): the nested `second`, `layer` for `morph` sources.
- An older build refuses a 24/25 file (fail-closed) [V the cascade's load rule]; CORE_V1_FREEZE §7 steps apply to
  both (contract tests, precedent list, one AD each = this one).
- Sidecars: `mirai-face-mapping/1` gains an optional block; today's reader writes unknown top-level keys back [V
  `face_mapping_files.py:141`], so no version bump — agreed by the reviewer (SO-4), with one accepted exception: a new
  proposal on a `refused` profile (`raw = None`) drops them, and such a profile belongs to another head.
- New file kinds: `mirai-performer/1` (personal) and the residual cache; neither is read by the scene loader.

---

## 10. Undo

| Action | Undo | Notes |
|---|---|---|
| Performer room: neutral range, expression pick, L/R split | a **room-local history** that ends with the room (the Knife's isolated history, AD-017) | The profile is not scene data (E-i); on the scene History, Ctrl+Z would later change a profile nobody sees (SO-5.1). Saved on „Speichern“; leaving unsaved asks |
| Solve variants, gap view on/off | none (view state) | |
| Character-set proposal run | one `CompositeCommand` (target deltas + `FaceMappingCommand`; the block is in the value, §5.3) | Protected targets untouched |
| „Vorschlag übernehmen“, „behalten“, bind an existing target, „nur Topologie“ group | one `CompositeCommand` / `FaceMappingCommand` each | Explicit |
| Import / re-solve / re-take | one `AnimationCommand` | Replaces the capture layer's samples and `source`; a new take may add a hand layer (§5.4) |
| Binding a target converts its `expression` channel to `morph` | one `AnimationCommand` (bundled with the binding) | |
| Layer weight, mute, channel or region weight | one `AnimationCommand` per release | Region = all its channels in one step |
| Key edits in the hand layer | one `AnimationCommand` each (as today) | |
| Combination driver edit | the existing driver command (`set_morph_driver` [V `application.py:6988`]) | |
| Residual strength key / bake a frame | `AnimationCommand` / `MeshDeltaCommand` | Cache build has no Undo (derived) |
| Playback, scrubbing, video sync | none (AD-046, AD-047) | |

---

## 11. Survival: topology edits, save / load, scenario test

- **Topology edits on the head** (Loop Insert, Knife …): targets are point layers and follow AD-025's rules [V AD-025];
  channels, layer bindings and drivers refer to `LayerId`s, which survive [V]; proposals touched only by new vertices
  show as „nur Topologie geändert“, others as protected (§5.3); the residual cache goes stale (§5.6).
- **Target deleted:** its tracks and samples become not live (AD-046 D7 pattern), its character-set entry dead, a
  `morph` source on it dead (§5.5); Undo restores all.
- **Head object deleted:** dead-object rules as for base tracks [V AD-046 §3.4]. **Attach** of a head with
  combination drivers remaps `morph` sources (§5.5).
- **Save / load:** layers, samples and channel weights round-trip bit-exact; ObjectId remap identical to base tracks.
  **Scene and sidecar restored separately:** the `layer_name` check stops writes (§5.3). **Save As:** the residual
  cache is not copied and is reported as missing.
- **Two takes in one scene:** each capture layer acts on its own frames (`outside = "none"`).
- **Scene fps changed after import:** the recorded import fps exposes it (§5.4).
- **Performer profile changed or missing:** the capture layer keeps its weights; a re-solve is explicit; a missing
  profile only disables re-solve and the performer-side gap view.
- **Character target re-sculpted after import:** look changes, the capture's samples are untouched (the core test of
  E-a).
- **Scenario test (jaw-scenario pattern, `tests/test_jaw_control_scenario.py` [V]),** synthetic data only (a performer
  built from the canonical face, no personal data): load Head_09 → build performer set → import a synthetic take with
  one unbound name → hand key on a half-weight layer (formula of §5.4) → Loop Insert on the head → Undo to the start /
  Redo to the end exact → save → load bit-exact → re-solve (hand layer valid) → second take (old hand layer marked, new
  keys in a new layer) → bind the unbound name (channel converted) → sculpt a bound target (samples unchanged) → delete
  a target and Undo; `face_regions` unchanged throughout; hand-run mutation checks (break the layer order, the replace
  formula, the keying formula, the remap) must fail the test.

---

## 12. Performance budget (reference PC: Q9550, 9800 GTX, GL 3.3, 8 GB, no AVX)

Container: Linux, Python 3.13, NumPy 2.5 (the repo pins 2.2.6 [V]), 4-core Xeon 2.1 GHz. Reference-PC rows are
estimates at ×2–4 the container, the factor research §9.1 derived (40 ms → 80–160 ms per shape) `[H]`. Throwaway
benchmark scripts, not committed.

### 12.1 Solve (synthetic performer set on the canonical face, 1800 frames, noise 0.09 cm rms) [M]

| K | Gram cond. | Solver | Time for 1800 frames | weight error mean / p99 | correlated L/R pair (85 %) | jitter p95 |
|---|---|---|---|---|---|---|
| 20 | 2968 | ridge | 5.9 ms | 0.081 / 0.456 | 0.091 | 0.371 |
| 20 | | bounded (FISTA 150) | 29.5 ms | 0.019 / 0.138 | 0.018 | 0.089 |
| 30 | 1546 | ridge | 3.2 ms | 0.061 / 0.425 | 0.213 | 0.317 |
| 30 | | bounded | 49.1 ms | 0.021 / 0.142 | 0.034 | 0.091 |
| 40 | 3217 | ridge | 3.2 ms | 0.057 / 0.345 | 0.213 | 0.231 |
| 40 | | bounded | 69.6 ms | 0.019 / 0.125 | 0.036 | 0.087 |

Residual rms stays at the 0.089 cm noise floor for every solver. Bounds cut weight error ~3× and jitter ~3–4× at
negligible cost; the correlated pair (the realistic L/R case) is where ridge fails `[M]`. Per-frame source prep 0.49 ms,
jaw split 1.37 ms; a single-frame bounded solve 0.43–0.60 ms `[M]`. **Whether Manu's real ROM shapes are this well
conditioned is unknown `[H]`; slice 1 shows it.**

### 12.2 Budgets

| Item | Container | Reference PC |
|---|---|---|
| Import 1 min (prep + jaw + solve) | ≈ 3.4 s [M sum] | 7–14 s [H], worker thread |
| Performer set build (33 picks) | < 0.1 s [H from §12.1] | < 0.5 s [H] |
| Playback mix, all K weights change every frame, Head_09 (3001 V, 1800 covered) | K 20: p50 1.49 / p95 1.58 ms; K 30: 1.90 / 2.04 ms; K 40: 2.91 / 4.10 ms [M] | K 30: 4–8 ms [H] on top of the measured 24 ms p95 head playback (AD-046 §13.1); Head_14 (3775 V) scales `[H]` |
| Capture layer, 30 channels × 1 min, whole-percent samples | 0.52 MB memory, 0.17 MB JSON, parse 3.5 ms [M] | ≈ same memory; parse ×2–4 [H] |
| (rejected) same as `Key` objects | 8.4 MB, 1.36 MB JSON, `from_dict` 86 ms [M] | |
| Face Mapping proposals, 33 shapes | ≈ 1.3 s [H: 33 × 40 ms, research §9.1] | 3–5 s [H] (after the one-time ≈ 61 s setup that Face Mapping already caches) |
| Residual cache (slice 5) | 82 MB / min on Head_14 [arithmetic] | memory-mapped `.npy` (§5.6); the build ≈ 2.5–5 min / min of take [research §9.1, H] |

Undo of a re-take holds the old capture layer only; the other layers are shared by reference (frozen tuples) `[H, a
slice-3 test measures it]`.

---

## 13. Slices

Every slice ends with a Praxistest on Head_14 (Manu's working scene, not in Git) and its own implementation note in
this AD. Model suggestions follow the project rules. Each slice carries the DEVCHAT-001 changes of its contract (§15).

| Slice | Content | Core / format | DoD | Model |
|---|---|---|---|---|
| **1** | Performer room in the Animation area: load ROM take (video + `.facemesh.npz`), neutral range, one pick per expression (score-peak suggestion), L/R split, room-local history, profile save to `performers/` (git-ignored, with `*.capture/`); per-frame solve of any take; **side by side tracked vs rebuilt face** (two reference meshes), performer-side gap view + gap strip; switches 16 / 33, bounded / unbounded, filter off / on, prior off / on | none | headless tests of profile (content hash), solver (synthetic oracle), filter, gap maths, room history; GL smoke for the two meshes; no personal data in tests; Praxistest §14.1 | Opus 5.5 high |
| **2** | Character set: batch proposal of Gollum targets from the performer shapes through Face Mapping (`retargeter.frame` per shape, jaw removed), `character_set` in the `FaceMapping` value, states proposed / kept / artist, „nur Topologie“ group, name check, binding existing targets, „Vorschlag übernehmen“; **a session-only preview (P-12, decided)** — a take's solved weights play on the bound targets while its video runs (no keys, nothing saved; it stays later as the look before an import) | none (sidecar block) | proposal run = one Undo step; an edited and a kept target survive a re-run; a Loop Insert gives „nur Topologie“; Praxistest §14.2 | Sonnet 5 high |
| **3** | Core layers + sampled tracks (format 24, §5.4); layer-aware evaluation in all six readers, keying formula; importer in Mirai (worker) writing jaw / lid / gaze / morph / `expression` through the capture layer; re-solve / re-take with hand-layer rule; region mute; video sync as its own contract item (§5.8); promotion of the `track_to_keys` mappings (P-10), archive of the script path | **yes, 24** | scenario test §11; remap test incl. samples and channel weights; byte-identical files without layers; Praxistest §14.3 | Opus 5.5 xhigh |
| **4** | Combination correctives (`second`, `morph` source kind, product / lowest, no chains both ways, Attach remap, refresh, C1 hold) | **yes, 25** | driver round-trip, Attach test, refresh test, mutation checks; Praxistest §14.4 | Opus 5.5 high |
| **5** | Gollum-side gap view; residual of the bound names (§5.6), following the capture layer, `.npy` cache, surface identity, strength channel, bake a frame into a target | surface-chain term, no format | stale-cache refusal; Save As reports the cache missing; memory on the reference PC; Praxistest §14.5 | Opus 5.5 high |

**Later, not in this AD:** merge / bake layers with key reduction (Seol 2011 `[L]`); running the MediaPipe analysis
from inside Mirai (AD-050 option 2); head / neck rotation (a bone-rotation kind); `jawForward/Left/Right`; tongue; Li 2010
fitting for a shorter ROM take.

**Why slice 1 is in the app and not a Lab (P-3):** a Lab would have to rebuild the video lane, the face-mesh reader and
overlay, the timeline and the work area — "Labs do not rebuild app capabilities" (project rule). Slice 1 touches no Core
and no format, and every part of it stays in the final pipeline. The reviewer agrees that slice 1 needs none of
SO-1 … SO-4 and can start once SO-5.1 (room-local history, accepted above) and Manu's decisions are in place.

---

## 14. Praxistests für Manu (Deutsch)

### 14.1 Slice 1: „Erkennt Mirai mein Gesicht aus meinen eigenen Ausdrücken wieder?“ (ca. 40 Minuten)

**Vorbereitung (einmal, ca. 10 Minuten).** Zwei kurze Aufnahmen mit deinem bisherigen Weg (Video aufnehmen,
`analyze_video.py` wie im README des Experiment-Ordners; es entstehen Video + `.facemesh.npz`). Beide bleiben bei dir
im Ordner `recordings/`, nichts davon geht ins Git.
1. **Bewegungs-Aufnahme (ca. 2 Minuten), ohne Brille (§18.6):** zuerst 3 Sekunden neutral (entspannt, Mund zu, Blick
   geradeaus); diese ganzen 3 Sekunden (ca. 90 Bilder) später als Neutral wählen. Dann jede
   Bewegung der Liste etwa 1 Sekunde halten, dazwischen kurz neutral: Brauen runterziehen · innere Brauen hoch ·
   äußere Brauen hoch · Backen aufblasen · Wangen hoch (Lächeln mit den Augen) · Lippen schließen bei offenem Kiefer ·
   Grübchen · Mundwinkel runter · „Uuu“ (Trichter) · Mund nach links · Mund nach rechts · Unterlippe runterziehen ·
   Lippen pressen · Kussmund · Unterlippe einrollen · Oberlippe einrollen · Unterlippe hochschieben · Oberlippe
   hochschieben · Lächeln · Mund breit ziehen · Oberlippe hochziehen · Nase rümpfen. Beidseitig ist in Ordnung; Mirai
   teilt in links und rechts. Die Liste steht im Panel zum Ablesen.
2. **Test-Aufnahme (30–60 Sekunden):** frei – ein paar Sätze, Grimassen, Gollum spielen.

**Im Programm.**
3. Mirai starten, Head_14 laden, Arbeitsbereich „Animation“.
4. Unter „Kameras“ eine Kamera anlegen (falls noch keine da ist). Unter „Video und Face Mesh“ das Video der
   Bewegungs-Aufnahme laden („Video laden …“) und ihre `.facemesh.npz` („Face Mesh laden …“). Die `.csv` mit demselben
   Namen muss daneben liegen (sie bringt MediaPipes Vorschläge).
5. Abschnitt „Darsteller“ aufklappen → „Darsteller öffnen“ → „Als Bewegungs-Aufnahme übernehmen“. Ab jetzt wirkt
   Strg+Z nur auf deine Wahl im Darsteller-Abschnitt, nicht auf die Szene – bis du ihn schließt.
6. Neutral setzen: auf der Videoleiste zum Anfang der neutralen 3 Sekunden → „Von hier“, zum Ende → „Bis hier“
   (oder den Bereich der Videoleiste mit Von/Bis setzen und „Videoleiste“ drücken).
7. „Satz 33“ ist gewählt (seit 2026-12-27, §18.3). Bei jedem Ausdruck steht ein Bild, das MediaPipe vorschlägt (blau = Vorschlag). Auf den
   Namen klicken → das Video springt hin. Passt es: „Passt“ (wird orange = gewählt). Sonst mit `<` / `>` ein Bild
   weiter, oder im Video hinfahren und „Hier“. „L/R geteilt“ an lassen (du machst beide Seiten zugleich vor). Strg+Z
   nimmt eine Wahl zurück.
8. Unten bei „Profil“ einen Namen eingeben → „Profil speichern“ (landet in `performers/`, nicht im Git).
9. Zum Gegencheck die Bewegungs-Aufnahme abspielen (Kameraansicht verlassen, damit du beide Gesichter siehst): links
   dein getracktes Gesicht (orange), rechts das aus deinen Ausdrücken nachgebaute (violett). „Abstand“ schiebt die
   beiden auseinander. Bei den gewählten Bildern sollten beide fast gleich aussehen.
10. Test-Aufnahme laden (Video und Face Mesh wie in Schritt 4), abspielen, nebeneinander vergleichen. Dein Profil
    bleibt; zum Bilder-Wählen müsstest du die Bewegungs-Aufnahme wieder laden.
11. „Lücken“ einschalten: grün = erklärt, gelb = teilweise, rot = fehlt. Oben in der Videoleiste erscheint nach ein paar
    Sekunden der Streifen „Lücke“ (die schlechteste Region je Bild; mit der Maus darauf steht, welche Region).
12. Umschalten und vergleichen: „Satz 16 / Satz 33“ (für 33 Schritt 7 für die übrigen Ausdrücke – dafür die
    Bewegungs-Aufnahme wieder laden), „Begrenzt“ an / aus, „Glätten“ an / aus, „MediaPipe-Hilfe“ an / aus.
13. „Schließen“. Mit ungespeicherter Wahl fragt Mirai einmal nach („Verwerfen und schließen“).

**Was ich von dir wissen möchte (kurz genügt).**
- Erkennt Mirai dein Gesicht aus deinen eigenen Ausdrücken wieder? (ja / teilweise / nein)
- Welche Regionen bleiben oft gelb oder rot, und bei welcher Bewegung?
- Reichen 16, oder braucht es die 33?
- Welche Einstellung sieht am meisten nach dir aus („Begrenzt“, „Glätten“, „MediaPipe-Hilfe“)? Zittert etwas?
- Wie lang war die Bewegungs-Aufnahme für dich: ok oder zu lang?

### 14.2 Slice 2 (Umriss): Gollum-Ziele vorschlagen und schützen

Vorschläge für alle Ausdrücke machen lassen; ein Ziel (z. B. Lächeln links) von Hand nachformen, ein anderes
„behalten“, ein schon vorhandenes Gollum-Ziel einem Ausdruck zuweisen; einen Loop durch den Mund einfügen →
„nur Topologie geändert“ erscheint getrennt; „Neu vorschlagen“ → deine geformten und behaltenen Ziele bleiben;
„Vorschlag übernehmen“ nur auf Wunsch. Eine Aufnahme als Vorschau auf Gollum abspielen (P-12; keine Keys,
nichts gespeichert). Seit 2026-12-29 heißt der Knopf „Neu holen“ und lässt geschützte Ziele stehen (§14.3b).

### 14.3 Slice 3: „Wird meine Aufnahme eine Gollum-Animation, die ich von Hand korrigieren kann?“ (ca. 30 Minuten)

**Vorbereitung.** Head_14 mit dem Charakter-Satz aus Slice 2: ein paar Ausdrücke einem Gollum-Ziel zugeordnet, ein paar
noch ohne Ziel (die gehören zum Test). Dein Darsteller-Profil aus Slice 1. Zwei kurze Aufnahmen (je 20–60 Sekunden,
frei spielen), jede mit Video, `.facemesh.npz` und `.csv` („Video analysieren“). **Wichtig:** Darts nennt jede Aufnahme
`session.mkv`, und „Video analysieren“ überschreibt dann `session.facemesh.npz`. Lege jede Aufnahme mit ihren drei
Dateien in einen eigenen Ordner (z. B. `recordings\take1\`, `recordings\take2\`), bevor du die nächste aufnimmst.
Speichere erst eine Kopie von Head_14 (z. B. `Head_14_Aufnahme.mirai.json`). Eine Szene mit Aufnahme bleibt bei dir wie
Head_14, nichts davon kommt ins Git (P-11).

1. Mirai starten (`python src\main.py`), die Kopie laden, Arbeitsbereich „Animation“. Darsteller-Profil: im Abschnitt
   „Darsteller“ öffnen und dein Profil laden, oder es ist unter „Gesicht zuordnen“ schon geladen. Die Einstellungen des
   Darsteller-Abschnitts („Satz 33“, „Glätten“) gelten auch für den Import; „Glätten“ bitte an.
2. Unter „Video und Face Mesh“ Aufnahme 1 laden (Video und `.facemesh.npz` aus `take1`). Abschnitt „Aufnahme“
   aufklappen: oben stehen die geladene Aufnahme, das Profil und „Gollum-Ziele: N von 33 Ausdrücken zugeordnet“.
3. **„Aufnahme importieren“** → ein Balken zeigt das Rechnen („Abbrechen“ geht). Danach stehen zwei Ebenen da:
   „Hand“ (Hand-Korrektur) über „Aufnahme“, darunter die Regionen der Aufnahme. Ganz unten steht, welche Ausdrücke
   noch kein Gollum-Ziel haben. `Strg+Z` nimmt den ganzen Import zurück, `Strg+Y` bringt ihn wieder.
4. **Synchron:** durch die Kamera des Videos schauen, in der Zeitleiste Play. Video und Gollum laufen zusammen: Kiefer,
   Lider, Blick und die zugeordneten Ausdrücke. Auf der Zeitleiste scrubben → das Video folgt. Auf der Videoleiste ein
   Bild weiter → die Zeitleiste folgt. Am Ende: Loop an → beide fangen vorne an; Loop aus → beide halten. „Synchron mit
   Video“ aus → beide laufen wieder getrennt. Kameraansicht verlassen und Play → die Zeitleiste spielt allein (das Video
   spielt nur, während du durch seine Kamera schaust).
5. **Aussehen, nicht Timing:** zu einem Bild, auf dem du lächelst; den Wert des Lächeln-Reglers merken. Das zugeordnete
   Gollum-Ziel nachformen → Gollum sieht anders aus, der Regler zeigt bei diesem Bild denselben Wert.
6. **Hand-Korrektur:** ein Bild, auf dem der Mund zu weit offen ist (z. B. Bild 50). Erst ein paar Bilder davor und
   danach (z. B. 44 und 56) bei „Öffnen“ die Raute klicken, **ohne etwas zu ändern** (Anker: dort keine Korrektur). Dann
   bei Bild 50 „Öffnen“ auf den gewünschten Wert und Raute. Abspielen: nur um Bild 50 herum ist der Mund weniger offen.
   Die Keys landen in der Ebene „Hand“, die Aufnahme bleibt unberührt. (Ohne die Anker gilt eine einzelne Korrektur für
   die ganze Aufnahme – so arbeiten Korrektur-Ebenen.)
7. **Halbe Stärke:** Stärke der Ebene „Hand“ auf 50 %. Die erste Korrektur wirkt jetzt halb, das ist richtig so. Eine
   zweite Stelle genauso korrigieren (Anker, dann der Wert): nach der Raute zeigt der Regler **genau** deinen Wert,
   obwohl die Ebene nur halb wirkt.
8. **Region stumm:** unter „Aufnahme“ „Mund stumm“ an → der Mund folgt der Aufnahme nicht mehr (der Kiefer schon, er ist
   die eigene Region „Kiefer“); aus → wieder da. Jeder Klick ist ein Undo-Schritt.
9. **Neu rechnen:** im Darsteller-Abschnitt „Glätten“ umschalten, dann bei der Ebene „Aufnahme“ „Neu rechnen“ → die
   Kurven der Aufnahme ändern sich, deine Hand-Korrekturen bleiben auf ihren Bildern.
10. **Andere Aufnahme:** Aufnahme 2 laden (Video und Face Mesh aus `take2`). Bei der Ebene „Aufnahme“ „Ersetzen“ → die
    alte Hand-Ebene steht jetzt als „aus früherer Aufnahme“ da und nimmt keine Keys mehr; eine neue Ebene „Hand“ liegt
    oben, neue Raute-Keys landen dort.
11. **Ein Ausdruck bekommt sein Ziel:** unter „Gesicht zuordnen“ einem der freien Ausdrücke ein Gollum-Ziel geben
    („Vorschlag übernehmen“ oder ein vorhandenes Ziel zuweisen). Im Abschnitt „Aufnahme“ wird die Liste der Ausdrücke
    ohne Ziel kürzer, und Gollum spielt den Ausdruck jetzt mit, ohne neu zu rechnen. `Strg+Z` nimmt Zuordnung und
    Umwandlung zusammen zurück.
12. **Speichern und neu laden** → alle Ebenen, Stärken, stummen Regionen und Korrekturen sind da; Video und Face Mesh
    kommen mit der Szene zurück (AD-047 §16), und es läuft wieder synchron.

**Gut zu wissen.** Die Lider nutzen noch die festen Schwellen aus dem alten Skript, nicht deinen eigenen Bereich aus der
Bewegungs-Aufnahme (§6.3, §20). Der Blick folgt seit 2026-12-29 auch nach oben und unten (Praxistest §14.3a).
Die Kopfdrehung wird nicht übertragen (§17).

**Was ich von dir wissen möchte (kurz genügt).**
- Sieht der Import nach deiner Aufnahme aus (Timing, Mund, Blick, Lider)? Was springt oder zittert?
- Bleibt es synchron, auch beim Scrubben und am Ende (Loop an / aus)?
- Ist das Korrigieren über die Hand-Ebene verständlich (die Anker davor und danach)?
- Was fehlt im Abschnitt „Aufnahme“, was stört?

### 14.3a „Schauen die Augen hoch und runter wie in der Vorlage?“ (ca. 10 Minuten, 2026-12-29)

1. Branch holen, Mirai starten, deine Szene **mit** der Aufnahme laden (am besten eine Kopie), Arbeitsbereich „Animation“.
2. Video und `.facemesh.npz` der Aufnahme laden, falls sie nicht mit der Szene kommen. Bei der Ebene „Aufnahme“
   **„Neu rechnen“**. Deine Hand-Korrekturen bleiben. (Neue Aufnahme: „Aufnahme importieren“ wie bisher.)
3. Unter der Ebene stehen jetzt „Blick seitlich“ und **„Blick hoch/runter“** getrennt, jeweils mit „stumm“ und Stärke.
4. Synchron abspielen und drei Stellen ansehen: Blick nach oben, Blick nach unten, Augen aufgerissen oder
   zusammengekniffen bei geradem Blick. Beim Aufreißen und Kneifen soll der Blick stehen bleiben.
5. „Blick hoch/runter stumm“ an und aus: das ist der Vergleich mit vorher.

**Was ich wissen möchte:** Stimmt die Richtung? Ist die Bewegung zu stark oder zu schwach? Wo springt sie noch?
Geradeaus kommt aus den ruhigen Bildern der Aufnahme: ein paar Sekunden neutral in die Kamera schauen hilft. Für den
Blick nach unten hilft die Kamera auf Augenhöhe.

### 14.3b „Kann ich ein falsches Bild reparieren, ohne etwas zu verlieren?“ (ca. 15 Minuten, 2026-12-29)

1. Branch holen, Mirai starten, eine **Kopie** deiner Szene mit Aufnahme und Charakter-Satz laden, Arbeitsbereich
   „Animation“. Das Video und die `.facemesh.npz` deiner **Bewegungs-Aufnahme** laden, „Darsteller öffnen“.
2. Die Ausdrücke durchsehen. Rot mit Fragezeichen („Bild 123 ?“) heißt: Mirai ist unsicher, bitte ansehen. „nicht
   gefunden“ heißt: Mirai rät nicht mehr. **„Kandidat im Video zeigen“** springt reihum zu den Bildern, in denen sich
   die Stelle am stärksten bewegt.
3. Bei „Backen aufblasen“ das richtige Bild im Video suchen und **„Hier“** klicken. Darüber erscheint in Orange
   „Veraltet: …“ mit dem Knopf **„Alles auffrischen“**. Einmal klicken und warten: „Gesicht zuordnen“ geht dafür kurz
   von selbst auf und wieder zu, danach rechnet die Aufnahme neu. Auf deinem PC kann das eine Minute oder länger
   dauern, beim ersten Mal werden alle Ausdrücke neu geholt.
4. Gollum abspielen: Kommen die Backen jetzt? Deine Hand-Korrekturen müssen noch da sein. Danach im Darsteller „Profil
   speichern“, sonst gilt nach dem Schließen wieder das alte Bild.
5. „Gesicht zuordnen“ öffnen, „Charakter-Satz“ aufklappen. Jede Zeile hat jetzt den deutschen Namen, darunter ihr
   Morph-Ziel und die Knöpfe. Einem Ausdruck dein eigenes Morph-Ziel geben (Liste aufklappen) und dann **„Neu holen“**:
   dein Ziel muss unverändert bleiben, die neue Form kommt in ein eigenes Ziel. Strg+Z nimmt es zurück.
6. In derselben Liste „Verbindung lösen“ probieren. Das Morph-Ziel selbst bleibt.
7. „Vorschau auf Gollum“ mit einer geladenen Aufnahme: Kiefer, Lider und Blick bewegen sich jetzt mit.
8. Raum schließen, im Morph-Panel ein verbundenes Ziel umbenennen, die Aufnahme „Neu rechnen“: der Ausdruck bewegt sich
   weiter.
9. Unter der Aufnahme eine Region auf 40 % stellen, „stumm“ an und wieder aus: sie steht wieder auf 40 %.

**Was ich wissen möchte:** Findest du mit den Kandidaten schneller das richtige Bild? Ist „nicht gefunden“ bei deiner
Aufnahme berechtigt, oder hast du die Bewegung gemacht und Mirai sieht sie nicht? Reicht der eine Knopf? „Glätten“ ist
jetzt von Anfang an an: Fehlen dir kurze Spitzen (Blinzeln der Wangen, schnelle Lippen)? Dann „Glätten“ aus und „Neu
rechnen“.

### 14.4 Slice 4: „Kann ich reparieren, was nur im Zusammenspiel kaputtgeht?“ (ca. 25 Minuten, 2026-12-30)

**Vorher:** Branch `claude/project-thread-dkyhsw` holen, Mirai starten, eine **Kopie** deiner Szene laden (Head_14 oder
`Gollum_Head_09_angry_test`). Eine Szene mit einer Kombination hat Dateiformat 25, ältere Mirai-Stände öffnen sie nicht.

1. **Stelle finden (5 min).** Zwei Ziele nehmen, die einzeln gut aussehen und zusammen nicht, zum Beispiel Nase rümpfen
   und Brauen runter, oder in Head_09 „Target 2“ und „Target 5“. Beide auf 100 %. „Stauchung und Dehnung“ einschalten: Wo
   ist das Paar deutlich blauer oder oranger als jedes Ziel allein?
2. **Verknüpfen (3 min).** Bereich Modelling, „+ Neues Ziel“, Name zum Beispiel „Wut mit Zähnen“. Bereich **Rigging**, Abschnitt
   **„Korrekturen: Ziel folgt“**, oben das neue Ziel wählen. Bei **„Folgt:“** das erste Ziel wählen, danach erscheint
   **„und:“** für das zweite. Darunter steht die Rechnung, zum Beispiel „100 % × 100 % = 100 %“.
3. **Formen (7 min).** Zurück nach **Modelling**, Modus 1, 2 oder 3. Beide Ausgangs-Ziele auf 100 % lassen, bei deinem
   neuen Ziel „Bearbeiten“ (Tab) und die Stelle mit deinen normalen Werkzeugen reparieren. Zurück mit Tab.
4. **Prüfen (3 min).** Einen der beiden Regler auf 0 schieben: Die Korrektur muss ganz verschwinden. Beide wieder hoch:
   Sie kommt zurück. Dein neuer Regler ist grau, er folgt nur.
5. **Regel vergleichen (3 min).** Beide Regler auf 50 %. „Produkt“ gibt 25 % Korrektur, „Kleinster Wert“ gibt 50 %.
   Umschalten und hinsehen, welche Regel auf halbem Weg besser aussieht.
6. **Mit dem Kiefer (2 min, wenn du magst).** Statt eines Ziels „Kiefer Öffnen“ wählen, dazu ein Lächeln. An der Wange
   zieht heute schon der Kiefer zu wenig mit. Das ist ein Fehler der Gewichte, den eine Korrektur nur verdecken würde.
7. **Abspielen (2 min).** Eine Animation oder Aufnahme mit beiden Bewegungen laufen lassen, danach speichern, neu laden,
   noch einmal ansehen.

**Was ich wissen möchte:** Bleibt das Reparierte beim Abspielen glaubwürdig, oder springt etwas hinein? Welche Regel
nimmst du lieber? Läuft es auf deinem PC noch flüssig? Und die wichtigste Frage für den Fahrplan: Reichen ungefähr
**zehn** solche Korrekturen für eine überzeugende Wut, oder verlierst du dich in Kombinationen?

### 14.5 Slice 5 (Umriss): Lücken auf Gollum, Rest-Ebene

Lückenansicht auf Gollum; Rest-Ebene 0 → 100 % auf einer Stelle mit Lücke; ein Bild als neues Ziel backen und formen.

---

### 14.6 „Ist das Gesichtssystem jetzt geordnet, und sitzt die Übertragung besser?“ (ca. 35 Minuten, 2027-01-02)

**Vorher:** Branch `claude/project-thread-6ydolw` holen, Mirai starten, eine **Kopie** deiner Szene laden, dazu deine
Bewegungs-Aufnahme (ROM) und eine Sprech- oder Spielaufnahme.

1. **Ablauf (5 min).** Bereich **Animation**. Die Abschnitte 1 bis 5 stehen in der Reihenfolge der Arbeit, rechts steht
   jeweils „fertig“, „fehlt“ oder „veraltet“. Oben sagt „Als Nächstes“, was dran ist; **„Dorthin“** klappt es auf.
   Findest du ohne Nachdenken zum nächsten Schritt? Sind die Namen bei den Morph-Gewichten jetzt ganz lesbar?
2. **Eigener Lidbereich (5 min).** „Darsteller“ öffnen, deine ROM-Aufnahme laden und übernehmen, **Profil speichern**.
   Danach im Abschnitt „Aufnahme“ bei einer alten Ebene **„Neu rechnen“** (sie steht auf „veraltet“). Spiel Stellen mit
   Blinzeln und mit weit aufgerissenen Augen ab. Geht das Auge ganz zu? Reißt Gollum die Augen mit auf?
3. **Stärke pro Ausdruck (4 min).** Im Abschnitt „Aufnahme“ vor einer Region auf das kleine **„+“**. Einen Ausdruck auf
   150 % ziehen und abspielen. Ab wann werden Lippen oder Wangen unsauber?
4. **Kopf vorbereiten (4 min).** Abschnitt **„Kopf“** aufklappen, **„Kopf vorbereiten“**. Dann „Drehen“, „Nicken“ und
   „Neigen“ schieben, auch weit. Bleibt das Gesicht ganz? Wie sieht der Hals aus? Nachbessern kannst du unter Skinning.
5. **Kopfdrehung aus dem Video (5 min).** Die Aufnahme ist jetzt „veraltet“, noch einmal **„Neu rechnen“**. Mit dem Video
   daneben abspielen: Dreht Gollum zur selben Seite und im selben Moment?
6. **Kurven (8 min).** Zeitleiste, **„Spuren [+]“**, auf einen **Namen** klicken. Mit dem Mausrad vergrößern, in der
   Kurve einen Bereich ziehen. **„Bereich überbrücken“** bei einem Fehler, **„Glätten“** bei Zittern (nochmal drücken
   glättet stärker). Die graue Linie ist das Aufgenommene. „Bearbeitungen verwerfen“ stellt sie wieder her.
7. **Bleibt es erhalten? (4 min)** Nach einer Kurven-Bearbeitung „Neu rechnen“, dann speichern und neu laden.

| Punkt | Urteil |
|---|---|
| Ablauf mit fünf Schritten | |
| Blinzeln und weit offene Augen | |
| Stärke über 100 % | |
| Kopf und Hals beim Drehen | |
| Kopfdrehung wie im Video | |
| Kurve: überbrücken und glätten | |

**Was ich wissen möchte:** Welcher Schritt hält dich noch am meisten auf? Ist das Glätten zu schwach oder zu stark?

### 14.7 „Folgt Gollum deinem Gesicht live schnell genug?“ (ca. 15 Minuten, 2027-01-02, Versuch)

**Vorher:** Branch `claude/project-thread-awdr5k` holen, Mirai starten, die Szene mit deinen Gollum-Zielen laden
(„Gesicht zuordnen“ fertig) und im Abschnitt „Darsteller“ dein Profil laden. SubD aus, normale Ansicht (nicht LookDev).
Handy per USB dran wie beim Live-Tracker.

1. **Einschalten (3 min).** Bereich **Animation**, Abschnitt **„Live-Vorschau (Versuch)“**, Haken **„Live“**. Dann
   `start\Live auf Gollum.bat` doppelklicken und eine Sekunde ruhig und neutral auf den Bildschirm schauen.
2. **Ausprobieren (5 min).** Mund auf und zu, blinzeln, ein Auge, Blick in alle Richtungen, Lächeln, Brauen, Kopf drehen
   (nur mit „Kopf vorbereiten“). Stimmen Seite und Stärke? Schaut Gollum schief, **„Neutral neu“** drücken.
3. **Glätten (2 min).** „aus“, „leicht“ und „stark“ vergleichen: Was stört mehr, das Zittern oder das Nachziehen?
4. **Zahlen (2 min).** Etwa eine Minute laufen lassen, dann **„Messbericht“**. Er liegt in `performers\reports\` und enthält
   nur Zahlen, kein Gesicht.
5. **Ausschalten (1 min).** Haken raus. Steht Gollum wieder wie vorher? Der Tracker endet mit `Q`.

| Punkt | Urteil |
|---|---|
| Verzögerung: brauchbar zum Spielen? | |
| Bildrate | |
| Kiefer, Lider, Blick | |
| Ausdrücke | |
| Glätten: welche Stufe | |

**Was ich wissen möchte:** Würdest du das vor einer Aufnahme wirklich benutzen? Und schick mir den Messbericht.

## 15. Independent second opinion (record and disposition)

**Request:** 2026-12-25, to the planning project "Mirai Bastel" (handoff stop point: every `src/core` change, format
change and shared-contract change). That project is not reachable from this one, so Manu carried the request over by
hand; the separate request file did not reach the reviewer, who worked from this section's questions.
**Answer:** [DEVCHAT-001](../archive/performance_capture/reviews/AD-053_REVIEW_DEVCHAT_001.md) (2026-12-25, on
`9d5a5a24`), archived verbatim before any discussion (AGENTS.md §6). **Verdict: ACCEPT WITH CHANGES** — the
foundation holds (two sets with shared names, weights solved on geometry, capture below hand work); the changes concern
what is expensive to correct once a format or shared contract exists.

**Disposition (2026-12-25, agent):** every finding was checked against the code at the baseline and holds [V: the
line references in §5.4–§5.8]; every required change is **accepted** and worked into this AD. None is rejected.

| Review item | Disposition | Where |
|---|---|---|
| SO-1 four sub-questions: Core home, opaque `source` as versioned JSON (+ import fps), drop `locked` (tracks or samples), rest value as base (gaze 0°/0° in „Ziel“) | accepted | §5.4 |
| SO-1.1 keying formula ignores `W` | accepted: `(desired − below) / W`, refused when muted or `W = 0` | §5.4, scenario §11 |
| SO-1.2 „held outside“ breaks two takes | accepted: `outside` none / hold, default none | §5.4, §11 |
| SO-1.3 P-7 has no storage | accepted: hand layer `source` names its take; new take → new hand layer | §5.4, P-7 |
| SO-1.4 layers need a stable id | accepted: `id` + `next_layer_id`; cache folder by id | §5.4, §5.6 |
| SO-1.5 unbound weights lost | accepted: `expression` channels, converted on binding | §5.4, §10 |
| SO-1 tests (remap of samples / channel weights; six readers of `animation.tracks`) | accepted, named | §5.4, §13 |
| SO-2 agreements; 2.1 Attach remap; 2.2 refresh + C1 hold; 2.3 no chains both ways, dead source; 2.4 nested `second`; 2.5 source value; „exactly“ → hint | accepted | §5.5, §7 |
| SO-3 position agreed; 3.1 residual over bound names only, not against sculpted targets; 3.2 follows the capture layer, region mask; 3.3 `.npy` not `.npz`; 3.4 surface identity, `bake_mix`; 3.5 staleness and Save As | accepted | §5.6, §11, §12.2 |
| SO-4 home and no version bump agreed; 4.1 block inside the `FaceMapping` value; 4.2 „behalten“ + „nur Topologie“; 4.3 `layer_name` check; 4.4 binding existing targets; 4.5 AD-051 §8 sentence, content hash of shapes | accepted (AD-051 §8 amended in slice 2; cross-link line now) | §5.2, §5.3, §9 |
| SO-5 agreed for rooms / wiring / commands; 5.1 room-local performer history; 5.2 video master clock as its own contract item; `AppServices` reasons | accepted | §5.8, §10, §13 |
| Privacy: performance weight curves in tracked scenes; `*.capture/` ignore rule | ignore rule accepted for slice 1; the curves are Manu's call | §8, **P-11** |
| Order: session-only preview on Gollum in slice 2, before format 24 | proposed to Manu | §13, **P-12** |
| Slice 1 needs none of SO-1 … SO-4 | agreed | §13 |

A later change to these contracts beyond what this section records needs a new review.

---

## 16. Entscheidungen für Manu (Deutsch)

**Entschieden: Manu 2026-12-26: „P1-P12 wie empfohlen“** – jede Zeile unten gilt mit ihrer Empfehlung. P-11 und P-12 kamen aus
der Zweitmeinung dazu. Agent choices that no row covers stay `PROVISIONAL`.

| Nr | Frage | Empfehlung | Was das für dich heißt |
|---|---|---|---|
| P-1 | Sollen zwei Ausdruck-Sätze (deiner gemessen, Gollums geformt) das Fundament sein? | Ja | Formen ändert das Aussehen in allen Aufnahmen, nie das Timing |
| P-2 | Sollen die Ausdrücke ARKits Namen tragen (33 Stück), mit einem Schalter 16 / 33 im ersten Test? | Ja | Du spielst einmal ca. 23 Bewegungen vor; dein Test entscheidet, ob 16 reichen |
| P-3 | Soll Slice 1 direkt in Mirai gebaut werden statt in einem Lab? | Ja, in Mirai | Kein Nachbau von Videoleiste und Zeitleiste; kein Kern- und Formatwechsel in Slice 1 |
| P-4 | Soll dein Darsteller-Profil eine eigene Datei in einem git-ignorierten Ordner sein? | Ja | Dein Gesicht ist nie in der Szene und nie im Git; das Profil passt auch zu anderen Figuren |
| P-5 | Sollen Gollum-Ziele über „Gesicht zuordnen“ vorgeschlagen werden, und sind von dir geformte oder „behaltene“ Ziele dann geschützt? | Ja, geschützt | Ein neuer Vorschlag überschreibt nie deine Arbeit; übernehmen nur auf Klick |
| P-6 | Darf der Kern Animations-Ebenen bekommen (Dateiformat 24)? | Ja | Ältere Mirai-Versionen öffnen solche Szenen nicht mehr; Szenen ohne Ebenen bleiben gleich |
| P-7 | Soll eine andere Aufnahme deine Hand-Ebene behalten, sie als „aus früherer Aufnahme“ markieren und neue Korrekturen in eine neue Hand-Ebene legen? | Ja | Nichts geht verloren, alte und neue Korrekturen mischen sich nicht; dieselbe Aufnahme neu rechnen lässt alles gültig |
| P-8 | Sollen Kombinations-Korrekturen kommen (Dateiformat 25), mit „Produkt“ und „Kleinster Wert“ umschaltbar? | Ja | Z. B. „Lächeln bei offenem Kiefer“ wirkt nur, wenn beides da ist |
| P-9 | Soll die Rest-Ebene (was der Gollum-Satz nicht erklärt) erst ganz zuletzt kommen und optional bleiben? | Ja, zuletzt | Zuerst gute Regler; der Rest füllt nur Lücken |
| P-10 | Dürfen die Kiefer-, Lid- und Blick-Zuordnungen aus `track_to_keys.py` in Slice 3 nach Mirai übernommen werden? | Ja | Danach brauchst du kein Skript und keine Szenen-Kopien mehr |
| P-11 | Zählen die Gewichtskurven deiner Aufnahmen (wann du wie stark welchen Ausdruck machst, keine Gesichtsform) als persönliche Daten, die nicht ins Git dürfen? | Ja, wie persönlich behandeln | Szenen mit einer Aufnahme bleiben bei dir wie Head_14; im Git nur künstliche Test-Aufnahmen. Das Repository ist laut `.gitignore` öffentlich |
| P-12 | Soll Slice 2 schon eine Vorschau zeigen: eine Aufnahme spielt auf Gollum, ohne Keys und ohne Speichern? | Ja | Du siehst, ob Gollum mit deiner Aufnahme überzeugt, bevor der Kern geändert wird; die Vorschau bleibt später als Blick vor dem Import |

Schon entschieden oder kein neuer Punkt: **O-5** (Kiefer: gleicher Winkel oder gleiche Mundöffnung) bleibt in der
Zuordnung von „Gesicht zuordnen“. **Kopfdrehung** und **seitlicher Kiefer** gehen bei dieser Lösung noch nicht auf
Gollum über; das kommt später und ist hier nur notiert. Die Zweitmeinung hat keine deiner Fragen umgeworfen; sie hat
die Technik darunter an mehreren Stellen genauer gemacht (§15).

---

## 17. Scope, not in scope, stop points, risks

**In scope:** this document (audit, options, recommendation, data model, ownership, format, Undo, survival,
performance, slices, Praxistests, second-opinion record, decision table) and cross-link lines.

**Not in scope:** any code, any key binding, changes to existing ADs beyond a cross-link line; full-body capture;
speech / phoneme systems; real-time live puppeteering (since 2027-01-02 a trial, §24); head / neck rotation, lateral jaw, tongue (named gaps).

**Stop points:**
- Before building any slice: Manu's decisions §16 (given 2026-12-26: all as recommended).
- The second opinion is recorded (§15); its accepted changes are part of each slice's contract. A further change to
  these contracts needs a new review.
- During a slice: the Development System §5 Haltepunkte; in particular a change to a decided behaviour of AD-045 /
  AD-046 / AD-047 / AD-051 beyond what this AD names.

**Risks `[H]`:**
- MediaPipe's noise on Manu's real face may exceed the synthetic 0.09 cm; then fine shapes (dimple, press) drown and
  the 16 set is the honest choice. Slice 1 measures it (gap view's neutral-noise unit).
- Real ROM shapes may be worse conditioned than the synthetic ones (two shapes that move the same points); bounds help
  (§12.1), region masks help more; the gap view and the "16 / 33" switch expose it.
- `mouthClose` and the jaw split interact; observed in slice 1.
- A new recording has different timing: hand keys stay valid only for a re-solve of the same take; across takes they
  are kept and flagged, not retimed, and new keys go into a new hand layer (P-7).
- Privacy: the weight curves of Manu's performance are saved in the scene, and scenes are tracked in a public
  repository (`.gitignore`); P-11 (decided): treated as personal, scenes with a capture stay local. The residual cache is ignored by `*.capture/`.
- Proposals from the hybrid are a starting point; Gollum's anatomy (protruding mouth) needs the artist's sculpt
  (research §11.2). The design assumes that work happens; it does not avoid it.

---

## 18. Slice 1 implementation note (2026-12-26)

Built on `claude/project-thread-xwwfjp` (on top of the accepted AD, `e4ddea3`). No `src/core` change, no format change,
no scene data, no key binding. Praxistest §14.1 open; nothing below is Artist-validated.

**Where it lives** (as §8 planned): `src/mirai/performer/` (pure, headless) — `vocabulary` (`arkit-33/1`: the 33 names,
the core 16, the 22 ROM movements with German labels and region families), `one_euro` (offline forward + backward
One-Euro over the real frame times, in image pixels, restarted at a lost face or a gap > 1.5 median intervals;
`min_cutoff` 1 Hz, `beta` 0.05 /px, `d_cutoff` 1 Hz), `prep` (per frame: perspective un-projection with the ROM
neutral's depth calibration `k`, Procrustes onto the stored neutral, the existing jaw split against it), `profile`
(`Draft`, the soft masks, `build`, the content hash, `mirai-performer/1` read / write), `scores` (MediaPipe's ARKit
columns from the CSV beside the `.facemesh.npz`), `solver` (§6.2), `gap` (§5.7), `analysis` (the whole-take worker).
`src/mirai/controllers/performer_room.py` (the room), `Application` (`open_performer`, `close_performer`,
`performer_action`, the three overlays, the Ctrl+Z routing), `src/gui/performer_model.py` / `performer_panel.py` (the
section „Darsteller“ in the Animation area; also a closable room tab in the old arrangement), `src/viewport/gl_gap_points.py`,
the strip in `gui/video_lane_panel.py`. `.gitignore`: `/performers/`, `*.capture/`.

**Decisions taken while building (engineering, `PROVISIONAL` unless the Praxistest settles them):**
- **The scene file names the ROM take and the profile and keeps the picks** (since 2026-12-27, AD-047 §16).
- **Takes come from the session's face-mesh reference** (AD-050, „Video und Face Mesh“), shown at the video's time; the
  room loads no files of its own. „Als Bewegungs-Aufnahme übernehmen“ makes the loaded take the ROM take; it is kept
  while a test take is loaded, but frames can be picked only while it is loaded again (checked by path and frame
  count). The facial transformation matrices are required (refused with a status line otherwise).
- **Suggestions:** on adoption, every movement gets the frame where the sum of its names' MediaPipe scores peaks
  (origin `suggested`); „Passt“ / „Alle Vorschläge passen“ make them `artist` without moving them; `<` / `>` / „Hier“
  pick as `artist`. Without the CSV there are no suggestions and no prior.
- **Picks are per movement** (22 rows); a pair is split by default (one frame, `side_weight` across x = 0, 1 cm);
  „L/R geteilt“ off gives each side its own frame and still only its side's weight. `mouthLeft` / `mouthRight` are
  whole-mouth moves, not a side pair.
- **Masks:** 1 on the vertices of the movement's region families, ramped out over three edge rings; because the
  canonical region table's cheek reaches the temples and its nose the upper lip, a lower-face expression fades out
  above the lower lids and a brow expression below them (1 cm ramp); the sneer spans both and is not cut. Tested: a
  smile has 0 on the brows and the forehead, a brow-down 0 on the lips.
- **The profile is built from the unfiltered ROM frames** (one frame per pick, no window); „Glätten“ acts on the solved
  take only, so toggling it never changes the profile's content hash.
- **Solve:** `ρ` = 0 on the 32 lid-margin points; „Begrenzt“ = [0, 1.2] by FISTA (replaced by an exact solve 2026-12-27, §18.1) (150 iterations, warm start from the
  clipped exact solution), off = the exact ridge; λ = 1e-3 · trace(G)/K; „MediaPipe-Hilfe“ μ = 0.1 · trace(G)/K only on
  frames that have scores. The active names are the chosen set (16 / 33) ∩ the picked names; the rest are listed as
  „fehlen“.
- **Side by side:** the tracked face at x = −Abstand (viewer's left, the face-mesh reference's orange), the rebuilt one
  at +Abstand (violet), default 12 cm, slider 4-40 cm. The rebuilt face gets the frame's jaw displacement back (what
  the jaw split removed), so its mouth opens like the tracked one; the gap is measured on the jaw-removed frame, so
  both views show the same number.
- **Gap view:** region rms / region neutral rms, floored at 0.02 cm (a one-frame neutral range would otherwise divide
  by zero); points coloured by their region's bin on the rebuilt face; the strip „Lücke“ is a 5 px band at the top of
  the video lane's track (tooltip: region and ratio), filled by the worker over the whole take.
- **History:** the draft (neutral range, picks, split) has the room's own history; while the room is open Ctrl+Z / Ctrl+Y
  (and „Rückgängig“ / „Wiederholen“) step it and never the scene (an empty room history says so and does not fall
  through). Close with unsaved changes is refused once; „Verwerfen und schließen“ discards. Leaving the Animation
  area closes the room by the same rule (`ROOM_HOMES`).
- **Profile file:** `performers/<name>.performer.npz` (name sanitised for Windows); the profile's ROM take is recorded
  by file name and SHA-256; loading a profile and adopting its own ROM take again restores its picks unchanged.

**Tests** (synthetic only: MediaPipe's canonical face with analytic fields, posed and projected with the 63° pinhole,
`tests/performer_support.py`): `tests/test_performer.py` (14: vocabulary, masks and split, profile measured = the
synthetic field within 2 % when the field leaves the alignment points and the chin alone, draft rules, content hash and
file round trip incl. unknown keys, refusals, bounded / ridge solve recovers known weights through projection and head
motion, the 16 flag an unexplained rolled lip red, the prior only where scores exist, the jaw removed before the solve,
the filter: less jitter, no lag, no smear across a lost face, the CSV reader), `tests/test_performer_room.py` (15: the
room in `Application` — lifecycle, refusals, suggestions, neutral and picks from the video, Ctrl+Z / Ctrl+Y on the room
and not the scene, split, picks need the ROM loaded, the two faces equal at a picked frame, gap points and the worker's
strip, smoothing, save / load / refused close / discard, no scene object / History entry / animation, `.gitignore`,
Latin-1 panel texts, a scene load keeps the room and moves its overlays), `tests/test_gui_performer_window.py` (1: the real window, clicks in the section, the violet
wire drawn, no GL error). Updated: `test_interaction_structure.py` (two fields named), `test_gui_zone_layout.py`
(the new room tab).

**Measured** (container, 4-core Xeon 2.3 GHz, NumPy 2.5; synthetic 1-minute take, 1800 frames) `[M]`: one frame
shown (prep + solve + rebuild) p50 2.2 ms (K 16) / 2.3 ms (K 33), p95 2.8 ms; the whole-take strip 2.3 s (2.5 s with
the filter, filter alone 0.13 s), on its worker thread; building a 33-pick profile 17 ms. Reference PC `[H]` ×2-4:
5-9 ms per shown frame, 5-10 s for a one-minute strip.

**Not done in slice 1 (as planned):** no Gollum, no keys, no character set, no Core layers; the per-expression „short
window“ of §6.1 (one frame only); the residual and the Gollum-side gap view.

**Next:** Praxistest §14.1 by Manu; his answers settle 16 vs 33, the switches and the ROM length. Slice 2 (character
set, session preview on Gollum) belongs in a fresh session (Sonnet 5 high per §13) once the Praxistest is in.

### 18.1 Fixes after Manu's first Praxistest run (2026-12-27)

Manu (Praxistest with his own recording, 2026-12-27): „beim lila Gesicht springt der Mund oft ruckartig auf oder zu,
bzw. es gibt generell ruckartige Verformungen. Beim Nase rümpfen zB sprint dort auch der Mund auf, obwohl er beim
orangenen komplett geschlossen ist“. Causes found in the code and fixed (agent; not yet re-tested by Manu):

- **The sneer's mask cut the lips apart** `[V]`: its families include `lip_upper` but not `lip_lower`, so the mask was
  1.00 on the upper inner lip and 0.04 on the lower. A ROM sneer with closed lips (both lips lifted together) became a
  shape that lifts the upper lip only: a mouth 2.5 mm open in a synthetic reproduction. Now any mask touching a lip
  covers both lips (`profile.mask`); every mask is equal on the nine inner-lip pairs (tested).
- **Nothing kept the mouth's closure** `[V]`: the nine inner-lip pairs are 18 of 436 weighted points, so the solve could
  trade the mouth's opening for a better nose. New term β‖g‖² (§6.2) on the lip gaps; in the reproduction with the
  old mask it alone cut the error from 2.5 to 0.85 mm, with the new mask it is 0.
- **The bounded solve was not converged** `[M]`: 150 FISTA iterations at a condition number up to ~10⁴ left weights up
  to 0.1 off the optimum, differently per frame (synthetic correlated shapes; the geometry error was under 0.1 mm, so
  this is not what Manu saw, but slice 2 transfers the weights). Replaced by an exact active-set solve (`box_qp`, KKT
  satisfied to 1e-15 on 300 random ill-conditioned problems); strict convexity makes the weights continuous in the
  input. 1800 frames: 0.18 s (K 16) / 0.93 s (K 33), one frame 0.3 / 1.1 ms.
- **A pick's lid margins rode along** `[H]`: the solve gives the lid margins no weight, so a blink in a pick frame
  stayed in the shape and blinked in every frame using it. The margins of each pick are now the smooth fill from the
  skin around them (`profile.fill_lid_margins`).
- **Profiles of the first cut:** the file carries `build` (2 now); a profile without it still loads, says „ältere
  Rechnung“, and is rebuilt from its own picks as soon as its ROM take is adopted (or at once, if it is), then counts
  as unsaved. No schema change.

Tests: `test_performer.py` +5 (masks equal on the lip pairs; a closed-lip sneer stays closed — fails on the old mask;
the gap term keeps a closed mouth closed — fails with β = 0; the bounded solve meets KKT exactly; a smooth take gives
smooth weights), `test_performer_room.py` +1 (an old-cut profile is rebuilt and asks to be saved). The weights
recovery test now allows a few yellow cells (the perspective round trip is ≈0.05 cm non-linear on the synthetic
fields; none red).

### 18.2 The gap view's scale (2026-12-27)

Manu (same Praxistest, 2026-12-27): „ca 95% aller frames sind rot, obwohl die Bewegung ansich eigentlich gut
eingefangen wurde, Der Rest ist Gelb, wenn Media Pipe Hilfe an ist. Ist sie aus, scheinen ein paar Frames mehr auf
teilweise zu stehen und 2-3% , geschätzt, auch grün (erklärt). […] sehr oft ist fast das ganze Mesh rot, vor allem beim
lächeln“. Changes (agent; not yet re-tested by Manu):

- **The unit was wrong** `[M]`: the error was divided by the noise of sitting still (a few tenths of a millimetre), so
  every real-take error read as „4×“. On synthetic takes with 0.1-0.5 mm noise per coordinate the old scale gave
  ≥ 98 % non-green frames even when the take was made of the picked shapes only. The gap is now the unexplained share
  of the region's motion (§5.7): errors up to twice the neutral noise count as noise, a region that hardly moves is
  measured against 1 mm. Same synthetic takes, new scale: made of the 16 shapes → 63-90 % of the frames green, ≤ 2 %
  red; with 30 % unseen deformation added → mostly yellow/red; with an expression the 16 lack (rolled lower lip) →
  100 % red, worst in the lower lip. The panel line now says „größte Lücke: Wange links 30 % fehlt (1,2 mm)“.
- **Lid margins left out of the gap** (they have no weight in the solve and are filled in the shapes, §18.1): a blink
  no longer counts as a gap.
- **Picks average the held pose** `[M]`: one frame alone baked its tracking noise into the shape, and the rebuilt face
  sums a dozen shapes (synthetic, 0.3 mm noise: 1.2 mm rms everywhere). The profile records `frames_averaged` per
  expression (profile `build` 3, so a profile saved with build 2 is rebuilt like one of the first cut); a profile
  build with an unchanged neutral range reuses the prepared frames (`BuildCache`: a changed pick
  17 ms, a new neutral range of 90 frames ≈ 0.5 s in the container).
- „MediaPipe-Hilfe“ pulls the weights toward MediaPipe's scores, away from the best geometric fit, so it is expected to
  read worse on this scale (not changed).

Tests: `test_performer.py` +4 (a pick averages its hold; explained motion under 0.3 mm noise reads green in > 70 % of
the frames, red in < 5 %; motion the 16 lack reads red where it happens; the lid margins do not count). The synthetic
ROM take now holds the same geometry over the hold (its CSV scores still peak in the middle).

### 18.3 16 or 33 (Manu, 2026-12-27)

Manu (Praxistest): „Lippen pressen/einrollen scheint problematisch zu sein. Beim orangenen mesh sieht man es gut, beim
lila mesh werden die Lippen zwar schmaler aber das einrollen sieht man dort nicht“ - then, after switching: „bei Satz
33 sieht man das einrollen- 16 reichen also nicht“. `mouthPress*` and `mouthRoll*` are not in the core 16 (§5.1).
Consequence (agent): the room starts on „Satz 33“; the switch stays for comparison. This answers the §14.1 question
„Reichen 16?“ for the lips; the other §14.1 questions are still open.

### 18.4 „Lücken-Bericht“ (2026-12-27)

Manu (Praxistest): „vielleicht einen , skript o.Ä bauen, der rausschreibt, welche Bereiche wo und wann grüne, gelbe
oder rote Regionen erscheinen?! Schwierig für mich, da ein Muster zu erkennen“. Built (agent): a button „Lücken-Bericht“
under „Ansicht“ (shown while „Lücken“ is on) writes the finished strip of the loaded take as a UTF-8 text file to
`performers/reports/<take>_Luecken_<date>.txt` (git-ignored with `performers/`; numbers only, no geometry):
1. per region the share of green / yellow / red frames, sorted by red; 2. per expression, among the frames where its
weight is above 50 %, the share of red frames and the regions most often red; 3. the red stretches (≥ 0.2 s, joined
across ≤ 2-frame breaks, at most 60) with time, frame numbers, red regions and the expressions active then.
Code `src/mirai/performer/report.py`, `PerformerRoom.write_report`, `performer_action("report")`. Test:
`test_performer_room.py` (the report's three parts; the 16's missing rolled lip shows as a red stretch in the lower
lip).

### 18.5 „Kopf nachführen“ and the head-pose report (2026-12-27)

Manu's first „Lücken-Bericht“ (on the ROM take itself, neutral range frames 571-589): 98 % of the frames red; green
only around the neutral range; from 0:22 to the end red while „kaum Ausdruck“; worst regions lower lid R, forehead
(87 % red), brow L, lids, cheeks, nose; mouth, lips and chin mostly green. Reading (agent, `[H]`): the resting face
drifts away from the neutral range over the take in a way the head alignment (nasal bones and inner canthi) does not
remove - the forehead, the cheeks and the eye sockets are the deep, curved parts where an error of MediaPipe's
relative depth shows most. A synthetic depth drift of ±10-20 % reproduces the picture (85-92 % of the frames red,
forehead worst, the neutral half red).

- **„Kopf nachführen“** (Rechnung, default on): eight whole-face terms - three shifts, three turns about the neutral's
  centre, a uniform scale, a depth-only scale (`solver.pose_basis`, each 1 cm rms) - solved with the expressions in
  every frame, unbounded and eliminated by a Schur complement, so the box QP keeps its K × K size; the rebuilt face
  (side by side, gap) includes them, the weights do not. Synthetic: depth drift ±10 % → red 87 % → 43 %, the neutral
  half 85 % → 0 %; ±20 % → 94 % → 46 % / 92 % → 0 %; no drift: no change (weights within 0.02). 1800 frames K 33:
  1.3 s.
- **Report parts 4 and 5:** the red share per quarter of the take (drift over time) and by how far the head was turned
  or tilted against the take's median (< 3°, 3-8°, > 8°, from MediaPipe's matrices); each red stretch also says how far
  the head was turned and tilted. The next report says whether the remaining red follows the head or the time.

Tests: `test_performer.py` +2 (a drifting depth on a neutral face: red > 50 % without, < 5 % with the head terms, no
expression read into it; no head error: same weights), `test_performer_room.py` (report parts 4 and 5).

### 18.6 Glasses, and the lids out of the worst region (2026-12-27)

Manu asked „könnte es vielleicht auch mit der Brille zusammenhängen?“ and recorded a new ROM take without glasses
(1:08 min, neutral ≈ 3 s): **red frames 97 % → 56 %, green 2 % → 21 %** `[M, Manu's take]`. The glasses sit on the
head-alignment points (nasal bones, inner canthi, `source.STABLE`) and cover brows and lids. Consequence: the §14.1
ROM instructions now say „ohne Brille“ and to choose the whole 3-second neutral (his first neutral range had 19
frames). Wearing glasses while tracking is a known limit, not handled (no glasses model).

In that report the right upper lid was the most often red region (35 %). Opening and closing the lids is the lid
controls' job (§6.3), so the four lid regions are still coloured on the rebuilt face and listed in the report („Lid,
zählt nicht“), but no longer decide a frame's worst region (`gap.COUNTED`, `gap.worst`; the strip, the panel line and
the report's red share). Still red after that (agent, `[H]`, from the report): forehead and right brow during mouth
movements (MediaPipe's forehead points have no image features and move with the whole-face fit; the masks keep that
out of the mouth shapes by design), and frown / inner-brow-up together (performed as one sad face).

### 18.7 „Mitbewegung“ (2026-12-27)

Manu, Praxistest: „Perspektive scheint noch ein Problem zu sein. zB wenn die untere Lippe runter gezogen wird, erkennt
Mediapipe das teilweise auch als leichtes Heruntersenken des Kopf, dadurch ergeben sich dann perspektivische
Ungenauigkeiten, zB im Stirn Brauenbereich“. His 16:15 report agrees: lower lip down, cheek puff, stretch, press and
pucker are red at the forehead and brows `[M, Manu's take]`.

That motion is the tracker's, not the face's, and it repeats with the expression. The masks (§6.1) cut it out of the
picks, so in the take it was unexplained (red) or read as a brow expression. Now each pick also keeps its
**„Mitbewegung“** (`profile.carry_of`): outside its movement's mask (both sides of a pair together; lid margins left
out), the whole-face motion of `solver.carry_basis` that best fits the pick there - the 8 head terms (§18.5) plus two
tilts of depth alone (z += α·y, z += β·x: what an imagined nod or turn does to MediaPipe's relative depth). Only
whole-face motions are kept, so a real brow move during a mouth pick does not become part of the mouth expression; a
paired expression brings its side's half. The solve and the rebuilt face use shape + Mitbewegung
(`PerformerProfile.solve_shapes`); the masked shapes stay as they are for the character set (slice 2).

- Profile: optional array `carry` (same file schema `mirai-performer/1`, **build 4**; older files are rebuilt from
  their ROM take, §18.1). `content_sha256` is unchanged (carry is derived from the same picks).
- Room: checkbox **„Mitbewegung“** in „Rechnung“, default on (switchable variant for comparison, PROVISIONAL); the
  report header names it.
- Measured `[M, synthetic]` (tests `test_mitbewegung_*`): depth tilted with the lower lip (α = 0.1 per cm, in the ROM
  pick and in the take) - red frames 32 % → 3 %, forehead p90 unexplained share 62 % → 0 %, lower-lip weight error
  0.058 → 0.036; an upper-face-only swing of 4° (not a whole-face motion) 33 % → 6 % red, forehead p90 still 48 %.
  On a clean ROM the Mitbewegung stays below 0.2 mm rms. Whether Manu's forehead red is mostly of the whole-face kind
  is open (his take is not in Git): next report with „Mitbewegung“ on/off.

### 18.8 Raised brows tipped the head (2026-12-27)

Manu: „Der Kopf scheint immer noch leicht nach vorn zu kippen auch zB bei Brauen hoch“. Cause `[M, synthetic]`: the
head alignment used Face Mapping's anchors (`source.STABLE`), six of them on the forehead (10, 151, 9, 8, 162, 389,
together 22 % of the weight). Brows lift those points; the alignment followed them and tipped the whole face - 3 mm of
lift at the brows (none at the hairline) moved the chin 0.7 mm. The synthetic test fields never moved an anchor
(`performer_support.fields`, `quiet_anchors`), so the tests could not see it.

Fix (`prep._align`, performer only; Face Mapping keeps `source.STABLE`, `align_to` got an optional `anchors`
argument): align first without the forehead anchors, then again with them, each weighted by
e^-(d / 1 mm)² of its distance after the first pass (`FOREHEAD_SIGMA_CM`, PROVISIONAL). Still moves the chin 0.01 mm
in that case. Leaving the forehead out entirely was measured too: chin 0.00 mm, but the alignment loses its lever
above the eyes (8 red cells in the projection round-trip test instead of 0). In the ±6 % depth-drift test 3 of 40
frames stay red instead of 1 (the jaw split reads the drift as 1-2° of jaw); its bound moved from 5 % to 10 %.
Profile **build 5** (rebuilt from the ROM take, then „Profil speichern“).

### 18.9 „Glätten“ on its own (2026-12-28)

Manu: head tilt „sehr verbessert“; „Das zittern, vor allem im Mundbereich stört aktuell am meisten“. His reports had
„Glätten“ off (the default). Measured `[M, synthetic]`, MediaPipe-like noise 0.3 mm, Satz 33: mouth jitter (rms
second difference) of the tracked face 1.45 mm, of the rebuilt face 0.77 mm without and 0.15 mm with „Glätten“.
Then: „glätten dauert immer scheinbar ewig, da steht immer nur, "rechnet..."“. Cause `[V]`: the filter ran only
inside the strip's job (`analysis.run`), which starts only with „Lücken“ on, so with „Lücken“ off it never ran. Now
`analysis.FilterWorker` filters the shown take on its own thread as soon as „Glätten“ is on (0.2 s for 2 056 frames
here), the panel shows „(glättet ... N %)“, and the strip waits for the filtered landmarks instead of filtering a
second time. Whether „Glätten“ softens fast lip closures (p, b, m) too much is Manu's call (§14.1).

Manu's verdict on „Glätten“ (2026-12-28, after e504bf3): „viel besser.. lass uns slice 2 angehen“. Not asked or
answered: fast lip closures (p, b, m) with „Glätten“ on, and the remaining §14.1 questions. Slice 2 starts in its own
thread on this branch.

## 19. Slice 2 implementation note (2026-12-28)

Built on `claude/project-thread-xwwfjp`'s tip (d8e82b4, main 5723238 + the smoothing fix) in a fresh project thread.

**§5.3's block, as specified**, with one addition the AD's illustrative JSON leaves out: each entry also carries
`proposal_vertex_ids` (the VertexIds `proposal_vertices_sha256` was last computed over). Needed to tell "only gained
vertices" (a Loop Insert) from an edit once the target has grown - an implementation detail, not a new concept.
`mirai.face_mapping.CharacterSet` / `CharacterSetEntry` (states `proposed` / `kept` / `artist`); read and written
beside `intent` / `algorithm` / `derived` in `face_mapping_files` (not inside `intent_dict`, so it never enters
`inputs_sha256`, as specified).

**The batch proposal and the protection check** are pure functions in the new `mirai.character_propose`
(`propose`, `classify`, `layer_sha256` / `offsets_sha256`) - no mesh, scene or session, tested headless against a
real `retargeter.Derived` (Head_09) and a synthetic performer profile (`tests.performer_support`). `propose` feeds
`PerformerProfile.shapes` (masked, jaw-removed) to `retargeter.frame`, never `solve_shapes()`: that adds the
whole-face "Mitbewegung" correction the *solve* needs (§18.7) - a sculpted target must not carry a correction for
MediaPipe's own perspective artefacts (the slice-1 thread's review, carried over by the coordinator).

**Orchestration** lives in `FaceMapRoomController` (`controllers/face_map_room.py`): `propose_character_set` (the
batch run - new targets and untouched `proposed` ones are (re)written, `kept` / `artist` entries are never touched,
a `proposed` entry whose layer drifted without ever being protected is promoted to `artist` - never overwritten on
its own - and one awaiting its "nur Topologie geändert" confirmation is left for that action), `apply_character_proposal`
("Vorschlag übernehmen" - forces a fresh proposal onto a protected entry), `keep_character` ("behalten"),
`bind_existing_character` (an existing target by hand, `artist`, no proposal), `topology_only_names` /
`confirm_topology_only` (the group's one action: rebases the hashes and VertexIds on the target as it is now,
values untouched). The layer writes and the `FaceMappingCommand` are one `CompositeCommand` (`_apply_character_proposals`,
`Application._mesh_transaction`'s `companion`, as AD-053 §5.3 asks), so Undo removes a batch's new targets and
entries together.

**The session-only Gollum preview (P-12)** reuses the room's own preview *stage* (`face_map_preview`, the same one
Neutral/Compressed/Stretched already show) rather than morph-target weights: `character_preview_result` solves the
shown take's current frame against the performer profile (`performer.solver.Solver`, the same per-frame solve as
slice 1's own Gegencheck), then mixes the *already-sculpted* Gollum targets by their solved weight and hands the sum
to the preview overlay - no mesh write, no key, nothing saved, exactly P-12's wording. Driven once per tick
(`FaceMapRoomController.frame`, the room's existing tick hook) whenever the shown take's frame changes.

**GUI**: a "Charakter-Satz (Gollum)" section in the Face Mapping panel (`gui/face_map_model.py`,
`gui/face_map_panel.py`) - load a performer profile, "Vorschläge für alle Ausdrücke", per-expression row (badge,
state, "Behalten" / "Vorschlag übernehmen" / "Ziel zuweisen"), the "nur Topologie geändert" group's one confirmation,
the preview checkbox. `Application.face_map_action` gained the `character_*` actions.

**Tests** (headless; `tests/test_character_propose.py`, `tests/test_face_map_characters.py`, additions to
`tests/test_face_mapping.py`): the value's round trip and invariants; `propose` against the real Head_09
correspondence (deterministic, per-name); `classify`'s three outcomes (untouched / topology-only / edited) against
a synthetic point layer; the room's batch run through `Application` (one Undo step, protection, promotion, the
topology group, binding) and the preview's weighted mix. 141 tests pass (the existing slice-1 and Face Mapping
suites included); nothing in `src/core/` changed.

**Not done in this slice** (outside §13's scope): a Praxistest by Manu (§14.2's steps now all have a matching
action); the actual Lächeln-left-vs-right side convention is whatever the performer vocabulary and Face Mapping
already define (§5.1) - slice 2 adds no new side handling. Next: Manu's Praxistest §14.2, then slice 3 (Opus 5.5
xhigh, Core layers + sampled tracks).

### 19.1 Panel crawl after „alle übernehmen“ (2026-12-28)

Manu, straight after accepting the batch proposal for every expression: „jetzt haben wir ein großes
Performance-Problem wenn ich die Shape-Vorschläge für alle Ausdrücke annehme.“ Cause: `classify()` hashes a
target's *whole* stored value set (JSON + sha256) to tell UNTOUCHED / TOPOLOGY_ONLY / EDITED apart, and the panel's
per-frame draw (`gui.face_map_model.state` -> `character_panel` -> `FaceMapRoomController.character_rows()`) ran it
again for every entry on every GUI frame - and `topology_only_names()`, polled the same way, ran its own second
`classify()` pass over the same entries. With no entries yet (before accepting anything) this cost nothing to
notice; with up to 33 real targets it meant roughly 60-120 full layer hashes a second.

Fixed in `face_map_room.py`: `character_rows()` now caches its result behind `self._character_version`, an int
bumped only on an actual change (`_changed()`, `enter()`, `load_performer_profile()`) - never by a draw call;
`topology_only_names()` reads that cache instead of hashing again. `test_character_rows_caches_classify_until_something_actually_changes`
(`tests/test_face_map_characters.py`) pins it: repeated `character_rows()` / `topology_only_names()` calls spend no
further `classify()` calls until a real mutation (`keep_character` in the test) bumps the version.

---

## 20. Slice 3 implementation note (2026-12-28)

Built on branch `claude/project-thread-s2odz3` from `main` @ `c5b0981` (slice 2 + its panel fix), in a fresh project
thread after Manu's „slice 3 angehen“ (2026-12-28). No Artist verdict on slice 2's Praxistest §14.2 or on the panel fix
is recorded; slice 2 is therefore *not* treated as validated here.

**Core (format 24)** as §5.4 specifies, names kept; the freeze record is in
[CORE_V1_FREEZE §7.1](CORE_V1_FREEZE.md) („AD-053 slice 3, animation layers and sampled tracks, Core part“), with the
twelve „first unknown version“ pins moved 24 → 25. Files without layers stay byte for byte as before (contract tests
`tests/test_animation_layers_core.py`, 79).

**Evaluation and keying (app).** `mirai.animation.layers` is pure: `value_at` (base or rest, then each layer in order:
`replace v += W(s − v)`, `add v += W·a`, `W = weight · channel_weight`, muted and outside-`none` skipped; a per-animation
index caches which layers drive a channel), `key_value` (`add`: `a = (desired − below) / W`; `replace`:
`below + (desired − below) / W`), `key_refusal` (muted, `W = 0`, a sampled layer). The six readers §5.4 names
(`evaluate`, `live_posing`, `live_morph_objects`, `key_state`, `track_rows`, `manual_edit`) read through it. **The key
layer** is the one chosen in the panel („Keys hier“ / „Keys in der Basis“, view state, never saved), else the topmost
usable hand layer, else the base; a key on a channel a capture layer drives, with no usable hand layer, makes a new hand
layer in the same Undo step (`AnimationController.with_hand_layer`). Kind `expression` (`channels.EXPRESSION`) is
known to the app only as „not live“, so the timeline does not list those channels as dead.

**Import** (`mirai.capture`: `source` the `mirai-capture-source/1` JSON, `importer` the pure resample, `compose` the
layer edits, `regions`, `track_csv`, `sync`; `controllers/capture.py` `CaptureController` behind a `CaptureHost` of
callbacks, AD-027). The solve is the performer room's own whole-take job (`PerformerRoomController.analysis_job`: the
same set, options and filtered-take cache as the room's strip; `performer.analysis.Result` now also carries the jaw
angle), run on its own `AnalysisWorker` with progress and „Abbrechen“. Values: expressions × 100 whole percent (D4),
bound names on `morph (layer_id,)`, unbound on `expression (name,)`; jaw `gollum_fraction` of each jaw control's „Offen“
angle; **lids and gaze are the `track_to_keys.py` mappings promoted (P-10)** with the script's constants (lid open
0.10 / closed 0.85; gaze yaw 35 · `gaze_x`, held while closed, narrow or faceless, ± 2 frames, moving average 3, clamped
to 45° / 35°; pitch off by default) - §6.3's lid range from the performer's own ROM frames is **not** built yet (named
deviation, open). One `AnimationCommand` per import / re-solve / re-take; re-solve keeps the take's part, offset and
import fps (the samples stay on their frames); re-take needs another take (SHA-256) and puts the old hand layer to
„aus früherer Aufnahme“ with a new hand layer above. Binding a target converts its `expression` channel to `morph`
(`compose.convert_expressions`), bundled with the `FaceMappingCommand` in one `CompositeCommand`
(`FaceMapHost.capture_binding`, both binding paths of slice 2). Region mute / weight writes all channels of a region in
one step through `channel_weights` (`regions.REGIONS`: brows, lids, gaze, cheeks, nose, mouth, jaw). The script is
archived (header of `track_to_keys.py`, `experiments/README.md`).

**Video sync (§5.8)** is the AD-047 §17 addendum and the AD-046 D8 amendment; `CaptureController.sync_tick` runs after
the video's tick and calls `AnimationController.follow(frame)`.

**`PROVISIONAL` agent choices** (none confirmed by Manu): the take's identity is the face mesh's SHA-256, the video's
identity its name and size; the offset is stored in seconds; the video lane's „Von“ / „Bis“ import that part of the take
only; a scene without animation takes the take's whole fps; the jaw is its own region (muting „Mund“ keeps the jaw);
region un-mute = 100 % (until §21.3); the profile comes from the performer room, else from „Gesicht zuordnen“; „Synchron mit Video“
is on by default, session only; the first link never moves the timeline; an import is refused during an interaction; a
changed scene fps is named on the capture row (§5.4) and the samples are not resampled.

**Tests** (headless, synthetic only; Head_09 and a performer built from the canonical face): `test_animation_layers_core`
(79), `test_animation_layers_eval` (21), `test_capture_import` (25), `test_capture_room` (19, incl. sync with the fake
video backend), `test_gui_capture_window` (1, GL), and the **§11 scenario** `test_capture_scenario` (build the set →
import with an unbound name → a hand key on a half-weight layer over a base key → Loop Insert on the head → Undo to the
start / Redo to the end exact → save → load with renumbered ObjectIds → re-solve keeps the hand layer → second take →
bind the unbound name in one step → sculpt a bound target, samples unchanged → delete a target and Undo; `face_regions`
changes only by the Loop Insert). **Mutation checks, run by hand:** layer order reversed, `replace` as `W·s`, keying
without `/ W`, `remapped` ignoring layers — each fails the scenario; the files were restored afterwards. Found on the
way: `test_performer_room.py::test_smoothing_comes_from_the_worker…` (slice 1) failed 5 of 12 runs on `main` itself -
it asserted the filter worker's progress was still 0 right after starting it; the assertion now checks only that the
result is not taken before a tick.

**Open:** Manu's Praxistest §14.3; §6.3's lid range from the performer's ROM; slices 4 and 5.

---

### 20.1 The gaze height follows (2026-12-29)

Manu (2026-12-29): „je nachdem was die lider machen, gucken die augen mal hoch mal runter, und nicht passend zur
vorlage“; he then chose „Mit Lid-Korrektur einbauen“. §20 had left the pitch off, so the eyes stayed at one height while
the lids moved over them. Amends §20 (pitch off by default; hold at closure 0.35).

`importer.gaze_height`: `gaze_y + leak · (opening / neutral opening − 1)`, minus its median over the take's neutral rows
(eyes open, the calmest quarter by summed expression weight). `leak` 0.65 above the neutral opening, 0.30 below: the
landmarks read wide eyes as a look down and half-closed ones as a look up (feasibility report §12.8, finding 5). Both
gaze axes are now held only from closure 0.75 (a look down lowers the lids to 0.3-0.7). Rows where `gaze_y` and
MediaPipe's own `bs_gaze_y` suddenly part are held (the iris landmarks jumped off the eye). Side and height are separate
regions („Blick seitlich“ / „Blick hoch/runter“), so the strength is a live channel weight. An existing layer gets the
height with „Neu rechnen“. All constants, the pitch gain of 25°/unit and the names are `PROVISIONAL`.

Measured on one person (Multiface ROM, uncalibrated; frames labelled by eye by the agent, constants tuned on the same
frames, so optimistic): 29 straight looks spread 5.3° instead of 7.5° for the plain switched-on pitch, the worst one
12.5° instead of 34°; five looks up read +4…+25°, three looks down −6…−16°. A brow term did not hold on frames it was not
fitted on and was left out. **Not covered:** the side → height cross-talk (§12.8 finding 12), a take without a neutral
look into the camera, and glasses. Open: Manu's Praxistest §14.3a.

---

## 21. Repairs after the review of the whole face system (2026-12-29)

Manu (2026-12-29): „Das falsche Bild /Frame für CheekPuff war zB falsch gewählt, dadurch wurde jetzt auch ein falsche
morphtarget erstellt. Wie korrigiere ich das wieder“. He then asked for a review of the whole face system and ordered
its first package („ok, mit Paket 1 starten“): repair the wrong frame, remove the silent errors. No Core change, format
24 stays; sidecar and capture source each gained one optional field. No Artist verdict on slices 1-3 is recorded here.

### 21.1 Suggestions that are measured, or none (amends §6.1 step 4)

On the Multiface ROM MediaPipe's scores for `cheekPuff`, `cheekSquint` and `noseSneer` never pass 0.003; every other
movement passes 0.5 [M]. Their „peak“ was noise and Mirai offered it as a pick. Now a movement needs a score of 0.1; for
these three `performer.motion` measures the aligned face over the whole take (nose wings up, cheeks up, cheeks out along
their normal while the lips are closed, less what the mouth corners go down). Under the movement's minimum there is no
pick („nicht gefunden“). `PerformerRoom.doubt` judges suggested picks, old guesses included: `measured` or `unsure`
(red, „Bild N ?“); „Alle Vorschläge passen“ leaves the unsure ones open. „Kandidat im Video zeigen“ walks up to four peaks.

Measured (one person, the thresholds tuned on the same take, all `PROVISIONAL`): sneer and squint found at the right
frame; the take holds no real cheek puff (best 2.8 mm, minimum 3.5 mm) and says so. That a real one passes is tested only
with synthetic faces. The search takes about 0.25 s for 1700 frames in the container.

### 21.2 Out of date, and one button

A proposal keeps what it was measured from (`PerformerPick`: ROM take, frame, neutral range, split, cut), so
`character_propose.outdated` names the reason without the old profile file; an older sidecar entry has only the whole
profile's hash, so the first changed pick marks all of them once. A capture layer is out of date when its profile hash
differs or a bound target is not the one its curve drives (`CaptureController.stale_layers`).

„Alles auffrischen“ (`controllers.face_refresh`, the same row in Darsteller, Charakter-Satz and Aufnahme) opens the Face
Mapping room when needed, writes the out-of-date proposals (one Undo step), closes it again and solves the capture layers
again (one step each). A room the artist opened stays open and the layers wait until it is closed. „Neu rechnen“ now
also works while another take is loaded, when the take's file is where this session read it or beside a take it read
(checked by SHA-256). **One profile everywhere** (`FaceMapRoom.current_profile`): the performer room's, unsaved picks
included; a file loaded in „Gesicht zuordnen“ counts until that one changes.

### 21.3 Targets (amends §5.3)

- **Only a proposal nobody worked on is written over**, and then completely: before, offsets of the old shape stayed
  mixed in. For a kept, sculpted or hand-bound target „Neu holen“ (was „Vorschlag übernehmen“) makes a new target
  („cheekPuff (2)“) and binds that; the old one stays on the mesh, unbound.
- A rename in the Morph panel takes the binding along in its own Undo step (`MorphController.rename_companion`); before,
  the expression dropped out of the import without a word. Renamed by other means: „umbenannt“, „Wieder verbinden“.
- „Verbindung lösen“ is new. The capture's curve turns back into an `expression` channel; binding another target moves
  the curve, and the keys of its hand layer, to that target.
- Two expressions on one target: the stronger value counts, in the import and in the preview (it made the import fail).
- Morph targets only: „Skin“ (a weights layer) is neither offered nor accepted.
- A deleted target is proposed again by the batch.
- A region's „stumm“ remembers its strength (`CaptureSource.muted_regions`), also after saving and „Neu rechnen“; a
  channel that „Neu rechnen“ adds takes its region's strength.

### 21.4 Preview, defaults, panel

„Vorschau auf Gollum“ shows what the import would write: jaw, lids and gaze beside the targets, put back when it ends.
One frame at a time, so without „Glätten“, and the gaze's neutral look comes from all open-eye rows, not the calmest
ones (§20.1): a small constant offset against the import is possible. The target offsets are read once per change: 6 ms
per frame instead of 50 ms in the container [M], without drawing.

„Glätten“ is on from the start (Manu 2026-12-28: „viel besser“). On 9 s of speech it halves the frame-to-frame jitter of
the weights and leaves the median peak at 92 %, the worst at 63 % [M].

The character rows have two lines (German name and one word of state; target, „Behalten“, „Neu holen“), because the
buttons lay outside the 340 px panel. The character set moved to `controllers/face_map_characters.py`. Found on the way:
two methods named `release` in `FaceMapRoom` hid the one that drops the document, so a mapping and an open room survived
a scene change; fixed.

**Tests:** `test_performer_motion` (new), `test_face_map_characters`, `test_character_propose`, `test_capture_import`,
`test_capture_room`, `test_gui_face_map_window`, `test_gui_capture_window`; the chain wrong frame → „Hier“ → one button
→ new shapes and curves also ran in the real window with the Multiface take on Head_09. **Not tested:** Manu's own take,
Head_14, the reference PC.

**Open:** Manu's Praxistest §14.3b.

---

## 22. Slice 4 implementation note (2026-12-30)

Built on branch `claude/project-thread-dkyhsw` (from `main` @ `6a6f55e` plus the docs commit `090c079`) after Manu's start
signal „Würde jetzt mit Slice 2 starten“ (2026-12-30; slice 2 of the
[anatomy roadmap](../research/ANATOMICAL_FACE_ANIMATION_2026-12-30.md) = this slice, its E-3). P-8 releases the Core part.
No Artist verdict on §14.1–§14.3b is recorded; those slices are not treated as validated here.

### 22.1 What was built

- **Core (format 25)** as §5.5: `DriverSource`, `MorphDriver.second` / `combine` / `sources`, kind `morph`,
  `DRIVER_COMBINE_RULES`. The freeze record is in [CORE_V1_FREEZE §7.1](CORE_V1_FREEZE.md). The Core refuses chains in both
  directions and a target that follows itself; the app refuses them earlier with a German reason.
- **Evaluation** (`mirai.morph_drivers`): `source_fraction` per source, `combined_weight` for the rule. A dead source gives
  0 % and is named.
- **Refresh:** `MorphDisplay.before_refresh` → `MorphController._weights_changed`. The flag `_reads_weights` keeps scenes
  without a `morph` source at their old cost.
- **Panel** („Folgt:“, „und:“, „Produkt“ / „Kleinster Wert“, the calculation now): Rigging → „Korrekturen: Ziel folgt“, and
  the old single panel. Every choice is one Undo step.
- **Preview (P-12):** the Face Mapping preview shows combination correctives with the previewed weights
  (`previewed_weights`), still without storing anything.

### 22.2 Differences from §5.5

- **Refresh point.** Not one call at the end of `evaluate`, but before every refresh of the mix. That covers the slider,
  solo, „Alle 0 %“, the timeline, load and the bake's Undo with one hook. A played frame re-derives up to three times
  (jaw, targets, gaze); measured below.
- **The C1 hold** needed no code: a `morph` source is a target of the same object, which the hold already keeps while a
  morph track is live. Pinned by a test (no render mesh rebuilt during playback).
- **LayerId remap also in Detach and the object mirror**, not only Attach: the same error class (`copy_layers`).
- **Both sources may be targets**, so „nose wrinkle + brows down“ needs no jaw or lid.
- `a` / `b` stay 0 / 1 in the app (stored, no control), as in AD-045 K5.
- Found on the way: the panel font has no „‚ ‘ —“ and drew „?“; the follow combos now go through `latin1`.

### 22.3 Measured [M] (container, headless, Head_09, 3001 vertices, 48 frames with jaw and five targets keyed)

| Combination correctives | Re-deriving the driven weights (incl. the mix refresh) | Whole frame, median |
|---|---|---|
| 0 | 0.13 ms | 17.8 ms |
| 1 | 0.39 ms | 18.8 ms |
| 10 | 0.71 ms | 21.5 ms |
| 30 | 1.37 ms | 22.0 ms |

The first version rose faster than the number of correctives (7 to 14 ms at 30, under test load), because every source listed all targets
of the mesh; it now asks for the one target. The whole frame is the app's frame without GL drawing; most of it is the wireframe's edge
segments, as before this slice.

**Not measured:** the reference PC.

### 22.4 Tests

`test_driver_combination_format` (40: round trip, unchanged text without the new parts, every malformed link, chains,
Attach / Detach / mirror), `test_morph_combination` (11: both rules, every way a weight changes, shaped in the pose, timeline
with the frame's own weights, dead source, copies, panel model), one preview test in `test_face_map_characters`, one mouse
test in `test_gui_morph_follow_window` (real window). The „first unknown version“ pins moved 25 → 26. **Mutation checks, run
by hand, all caught:** no refresh after a weight change, LayerIds not remapped, wrong rule, chains allowed, version not
raised.
**Whole suite** (`tests/` in parts, GL in its own process, `experiments/morph_lab/tests`): one failure, known on `main`
before this slice (`test_interaction_structure::test_i_application_init_sets_only_non_modal_fields`, fields `_face_refresh`,
`_face_map_own_controls`). Two parts ran before the last two small changes (panel font, the target lookup); the affected
tests ran again afterwards.

### 22.5 Limits

- The corrective's shape is the artist's work; nothing is proposed or computed for it.
- Two sources at most, no in-betweens, no chains.
- The weight is linear in each source; „Produkt“ starts softly, „Kleinster Wert“ earlier, with a kink where the two cross.
- A corrective can hide a weighting fault (the mid cheek does not follow the jaw, research §17.5); weights come first.
- Correctives count against the 64 targets per object.
- **Not tested:** Head_14 (not in Git), Manu's own take, the reference PC.

**Open:** Manu's Praxistest §14.4.

## 23. Transfer accuracy, head, curve tools (built 2027-01-02)

Manu, 2027-01-02: „Ich würde Gesichtssystem: Bedienung ordnen, genauere Übertragung, Kopfdrehung, Kurvenwerkzeuge angehen“
(packages 2, 3, 5, 6 of the face-system review of 2026-12-29). The panel order is AD-030 §17, the curve view AD-046 §18. No
Core or file-format change; layer sources get optional entries that an older build ignores. Every constant, name and text
is `PROVISIONAL`. Praxistest §14.6.

### 23.1 The performer's own lid range

`capture/lid_range.py`. The range-of-motion take gives three openings per eye (rest, shut, wide); they go into the
profile's meta (`lids`, not part of its content hash). A frame's lid value is its place in that range, so the eyes shut
fully and **wide-open eyes give negative values** (before: cut off at 0). The lids' own follow of a look up or down is
taken out of the value, because the rig adds it again. Without a range (a profile saved before) the old rule applies; the
range is added when the ROM take is adopted again. Layers solved without it are „veraltet“.

Measured [M] on one person (Multiface ROM): wide eyes −25 to −76 %, before 0; frames with shut lids about as before
(left 245 to 265); no false wide eyes in the speech take.

### 23.2 Strength per expression

`CaptureSource.gains`: a factor of 0 to 200 % per expression (or control region), beside the region strength, which the
Core limits to 100 %. It scales the curve when it is read, the samples stay. „Neu rechnen“ keeps it. Above 100 % a target
leaves the shape it was sculpted for: lips and cheeks can become unclean.

### 23.3 The head

- **Control** (`head_controls.py`): turn, nod and tilt in degrees on one bone, found by itself (the jaw's parent, the lids'
  eyes' parent, else its name). Three channels (`head`), keyed like the jaw's. Composed first, so jaw, lids and eyes ride
  along. Section „Kopf“ in Animation.
- **From the take:** MediaPipe's head pose relative to the take's own middle, smoothed over 5 frames, as the region „Kopf“.
- **„Kopf vorbereiten“**: in the Gollum scenes the skull had no weights, only jaw and lids, so a turn tore the face
  (seen in the window). The button gives the head bone the share no other bone holds, faded out down the neck, and links
  loose parts inside the head (the upper teeth) to it; one Undo step. **Without it no head curves are written** and the
  status says why; afterwards captures without them are „veraltet“.
- The Face Mapping preview keeps the head still: its anchors are measured at rest.

Limits: one neck bone only, so the whole turn bends at one place; the neck's fade is a formula, not painted weights. The
head's position (leaning forward) is not taken over.

### 23.4 Corrections on a capture's curves

`capture/edits.py`, `controllers/curve_edit.py`. „Überbrücken“ (a straight line across the range) and „Glätten“ (a Gaussian
of 2 frames, wider with each press, no step at the range's ends) are short entries in the layer's source and are worked
in when the curve is read. So the recording stays, „Neu rechnen“ of the same take keeps them, „Bearbeitungen verwerfen“
is instant, and they follow an expression to another target. Another take drops them. One entry covers every curve of a
layer. The source text is limited to 4096 bytes by the Core: roughly 60 corrections per layer, then the button says so.
Smoothing flattens short blinks.

### 23.5 Tests

`test_capture_lid_range`, `test_application_head`, `test_curve_edits`, `test_gui_face_steps`, `test_gui_timeline_model`; in the
window `test_gui_areas_window`, `test_gui_timeline_window`. Container, software GL.

**Not tested:** Head_14 (not in Git), Manu's own takes, the reference PC. All tuning rests on one person.

**Not built, a separate idea:** turning a whole capture into a few editable keys.

## 24. Live preview, trial (built 2027-01-02)

Manu, 2027-01-02, asked whether live tracking shown directly on Gollum is realistic on the reference PC, and on the offer of
a small trial without saving: „Ja, lass uns das ausprobieren“. §17 had left live puppeteering out. This is a **trial to
replace estimates with numbers**, not an accepted feature; everything is `PROVISIONAL`. Praxistest §14.7. No Core, file-format
or key-binding change.

### 24.1 What was built

- **Sender**: `tracker.py --mirai` (`mirai_link.py`) sends each result as one UDP packet to 127.0.0.1 (port 47853): times, eye
  values, head matrix, 478 landmarks. Two processes stay two Python environments. `start/Live auf Gollum.bat` starts it with the
  phone in `live_stream` mode. While sending, the tracker draws its own picture only four times a second.
- **Receiver** (`capture/live_link.py`): once per tick the newest packet, older ones are dropped and counted. No queue, so a slow
  picture never builds up a delay.
- **Values** (`capture/live.py`): the import's own steps (prep, solver, lid range, gaze rules), so a live expression lands on the
  same target with the same strength as in a take. Different, because a live frame knows only the past: a One-Euro filter in one
  direction (three levels), and neutral = one second after the start or „Neutral neu“, looking at the screen.
- **Controller** (`controllers/live_face.py`): view state only through the animation controller (`show_live` / `end_live`); no
  History, no keys. Ends by itself on play, save, a new scene, the morph view or another interaction, and puts back the controls.
- **Panel** (`gui/live_panel.py`): section „Live-Vorschau (Versuch)“ with frame rate, delay and „Messbericht“.
- **Shared speedups**, which playback also gets: head, jaw and lids are one pose update per frame (`SkeletonController.one_pose`); a
  target that passes through 0 % keeps its offsets while the timeline or the live link drives it (`MixSurface.keep`);
  `jaw.participation` skips work its caller did not ask for.

### 24.2 Measured [M] (container, software GL, Multiface ROM, one person)

- Against the import of the same take (1689 frames): correlation jaw 0.999, lids 1.000, expressions 0.985, head above 0.99,
  0 to 33 ms behind. Gaze more than 5° off in 0.8 % (sideways) and 4.7 % (height) of the frames, mostly around blinks.
- The whole way (real tracker on a video, UDP, real window): tracking 20 ms, wait 19, solve 3, controls 7, picture on screen 131 ms
  after it reached the computer, 11 pictures per second. Drawing in software takes most of that.
- **These times say nothing about the reference PC.** There the tracker alone took about 43 ms per picture (2026-12-17), the phone
  adds about 156 ms. The report from §14.7 is the result of this trial.

### 24.3 Limits

Not run: the phone path with `--mirai`, the `.bat`, Windows, the reference PC. „MediaPipe-Hilfe“ and a capture layer's region or
expression strengths are not applied. The phone's own delay cannot be seen by Mirai and is added as a fixed number.

### 24.4 Tests

`test_capture_live`, `test_gui_live_window`, `experiments/face_tracking_mediapipe/tests/test_mirai_link.py` (both files state the same
packet).

## References

- Second opinion: [DEVCHAT-001](../archive/performance_capture/reviews/AD-053_REVIEW_DEVCHAT_001.md)
  (planning project "Mirai Bastel", 2026-12-25), archived verbatim.
- Repository: `AGENTS.md` §6, §7a, §8a, §4b; `CLAUDE.md`; `MIRAI_BASTEL_DEVELOPMENT_SYSTEM.md` §5, §7;
  `docs/architecture/CORE_V1_FREEZE.md` §7.
- ADs: AD-025 (point layers), AD-027 (controllers), AD-028 §5.1 (surface chain), AD-030 §16 (work areas), AD-043 /
  AD-044 (lid, jaw controls), AD-045 (drivers, R4), AD-046 (animation data, E1, D4, D7, §11), AD-047 (video, §7, §15),
  AD-048 (gaze), AD-050 (face mesh, §3, §7), AD-051 / AD-052 (Face Mapping, sidecar §8, regions).
- Research: `docs/research/FACE_DEFORMATION_RETARGETING_MEDIAPIPE_TO_GOLLUM.md` §8–§13 (§9.1 timings, §10.1 path A,
  §10.2 path B); `docs/research/FACE_MAPPING_EDITOR_DESIGN.md` §8.2; `CHARACTER_SYSTEMS_RESEARCH.md` O-06, O-15.
- Code: `src/core/animation.py`, `src/core/mesh.py` (`MorphDriver`, `DRIVER_KINDS`), `src/core/serialization.py`,
  `src/mirai/animation/channels.py`, `src/mirai/controllers/animation.py`, `src/mirai/morph_mix.py`,
  `src/mirai/morph_drivers.py`, `src/mirai/surface_chain.py`, `src/mirai/face_retarget/*`, `src/mirai/face_mapping.py`,
  `src/mirai/face_mapping_files.py`, `experiments/face_tracking_mediapipe/track_to_keys.py`, `export.py`.
- Literature and vendor docs `[L]`: J. P. Lewis, K. Anjyo, T. Rhee, M. Zhang, F. Pighin, Z. Deng, "Practice and Theory
  of Blendshape Facial Models", Eurographics 2014 STAR; H. Li, T. Weise, M. Pauly, "Example-Based Facial Rigging",
  SIGGRAPH 2010; R. B. i Ribera, E. Zell, J. P. Lewis, J. Noh, M. Botsch, "Facial Retargeting with Automatic Range of
  Motion Alignment", SIGGRAPH 2017; Y. Seol, J. Seo, P. H. Kim, J. P. Lewis, J. Noh, "Artist Friendly Facial Animation
  Retargeting", SIGGRAPH Asia 2011; H. Li, J. Yu, Y. Ye, C. Bregler, "Realtime Facial Animation with On-the-fly
  Correctives", SIGGRAPH 2013; Epic Games, MetaHuman Animator documentation (Identity, Performance); Faceware
  Retargeter documentation; Apple ARKit `ARFaceAnchor.BlendShapeLocation`; Epic Games, Live Link Face / LiveLinkRemap
  documentation; Autodesk Maya Help (animation layers, motion-capture editing, combination targets); Blender developer
  documentation (slotted / layered actions, 4.4).
