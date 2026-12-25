# AD-053 — Performance capture: performer set ↔ character set

**Status:** PROPOSED (2026-12-25). Nothing is built. Decisions P-1 … P-10 (§16) are open for Manu; the independent
second opinion SO-1 … SO-5 (§15) was requested on 2026-12-25 and has not been answered yet.
**Baseline:** `main` @ `f77a3148`. **Type:** C, Architecture Gate, docs only (M5: Discovery → Production after Manu).
**Scope of the decision:** the long-term path from a recorded facial performance (MediaPipe take) to hand-editable
Gollum animation: performer set, per-frame solve, character set, animation layers, combination correctives, gap view,
optional residual. Full-body capture, speech/phoneme systems and live puppeteering are out (§17).

Tags: `[V]` verified in code at the baseline · `[M]` measured (container, synthetic or Git data, never Manu's face) ·
`[L]` literature or vendor documentation, read · `[H]` hypothesis or estimate · `[R]` recommendation · `[O]` open for
Manu. Every agent choice is `PROVISIONAL` until Manu decides; names in `code` are working names.

---

## Kurzfassung für Manu (Deutsch)

**Worum es geht.** Du willst aus deinen Gesichtsaufnahmen Gollum-Animation bekommen, die du von Hand weiter bearbeiten
kannst: in der Form (die Morph-Ziele) und in der Bewegung (die Keys). Du hast am 2026-12-25 gesagt: die empfohlene
Langzeitlösung, auch wenn sie groß ist, keine Zwischenlösung. Dieses Dokument beschreibt diese Lösung und schneidet
sie in fünf Stücke. Gebaut ist noch nichts.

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
2. Gollum-Ziele aus deinen Ausdrücken vorschlagen lassen (über „Gesicht zuordnen“); was du umformst, ist geschützt.
3. Aufnahme in Mirai importieren: Aufnahme-Ebene + Hand-Ebene, Video läuft synchron. Hier ändert sich der Kern und das
   Dateiformat (Version 24).
4. Kombinations-Korrekturen (Dateiformat 25).
5. Lückenansicht auf Gollum und die optionale Rest-Ebene.

**Was ich von dir brauche:** die Entscheidungstabelle in §16 (zehn Punkte, je eine Frage, je eine Empfehlung). Vorher
holt das Planungsprojekt „Mirai Bastel“ eine unabhängige Zweitmeinung zu den Kern- und Formatänderungen ein (§15).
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
and a second performer is a second file. A capture layer stores the profile's SHA-256 in its `source` text (§5.4),
never the shapes, so a scene never carries face geometry.

Iris points (10) are dropped (gaze has its own path); 468 remain.

### 5.3 Character set: a block in the Face Mapping sidecar (`<scene>.facemap.json`, `mirai-face-mapping/1`)

Additive block `character_set` beside `intent` / `algorithm` / `derived` (SO-4):

```json
"character_set": {
  "vocabulary": "arkit-33/1",
  "entries": [
    {"expression": "mouthSmileLeft", "layer_id": 41, "state": "proposed",
     "proposal_sha256": "…", "performer_sha256": "…"}
  ]
}
```

- `layer_id`: the Gollum target (a morph point layer of the head the sidecar names by object index [V AD-051 §8]).
- `state`: `proposed` (Mirai made it, untouched) or `artist`. **Protection by content:** `proposal_sha256` is the hash
  of the target's offsets as proposed (VertexIds and offsets rounded to 1e-6 cm, sorted). When the target's current
  hash differs, the entry counts as `artist` — any edit, including a topology edit that adds interpolated vertices,
  protects it (conservative: artist wins) `[R]`. A re-run of the proposal ("Neu vorschlagen") writes only entries in
  state `proposed` with an unchanged hash; for a protected one it offers the new proposal as a separate, explicit
  action ("Vorschlag übernehmen", one Undo step) and never overwrites on its own (E-c).
- A proposal run is one `CompositeCommand` (the targets' `MeshDeltaCommand`s + one `FaceMappingCommand` for the
  block) [V both exist].
- A deleted target makes its entry dead (kept, shown as missing, like AD-046 D7 dead tracks) `[R]`.
- An expression without an entry has no effect on Gollum; the gap view shows it (§5.7).

### 5.4 Core: animation layers and sampled tracks (format 24, SO-1)

Additive to `core/animation.py` (`PROVISIONAL` names); `Animation.tracks` keeps its exact meaning as the **base**:

```python
@dataclass(frozen=True)
class SampledTrack:
    channel: Channel
    start: int                      # animation frame of values[0]
    values: tuple[float, ...]       # one finite value per frame; linear in between, held outside

@dataclass(frozen=True)
class AnimationLayer:
    name: str
    mode: str                       # "replace" | "add"
    weight: float = 1.0             # 0…1
    muted: bool = False
    locked: bool = False            # the app treats a locked layer as read-only (capture)
    tracks: tuple[Track, ...] = ()          # keyed (the hand layer)
    samples: tuple[SampledTrack, ...] = ()  # sampled (the capture layer)
    channel_weights: tuple[tuple[Channel, float], ...] = ()  # 0…1, default 1
    source: str = ""                # opaque to the Core, ≤ 4 KiB; the app writes take name + SHA-256, offset, profile SHA-256

Animation.layers: tuple[AnimationLayer, ...] = ()   # evaluated in order above the base
```

- **Validation (Core):** a channel at most once per layer (keyed or sampled, not both); finite values; weights in
  0…1; `mode` from a closed tuple; `values` length ≤ a cap (`PROVISIONAL` 216 000 = 2.5 h at 24 fps); ObjectId
  remap on load and dead-object rules exactly as for base tracks (AD-046 §3.4) [V the existing rules].
- **The Core stores, validates, remaps, version-gates.** It does not evaluate, interpret `source`, or enforce
  `locked` (as with `kind` today: "The Core does not interpret `kind` or `ref`" [V `core/animation.py:105`]).
- **Values stay in the kind's unit**: whole percent for jaw / lid / morph, degrees for gaze. The importer writes
  rounded percent (D4) — 1 % of a 1 cm target is 0.1 mm `[arithmetic]`, below MediaPipe's noise `[H]`.
- **Evaluation (app, §7):** per channel `v = base(t)` (the base track, or the kind's rest value when no base track
  exists, never the control's current value, which would feed the previous frame back in) `[R]`; then per layer in
  order, skipping muted ones: `replace: v += W·(s − v)`, `add: v += W·a`, with `W = weight · channel_weight`; the kind
  clamps and rounds once at the end.
- **Keying with a layer:** the diamond keys the **active layer** (the hand layer when a capture layer exists, else the
  base, as today). In an additive layer it stores the offset `desired − value without this layer` at that frame, so
  "set the mouth to 60 % here" works the same with or without capture `[R]`.
- **Re-take:** replaces the capture layer's `samples` and `source`, nothing else (one Undo step).

### 5.5 Core: combination drivers (format 25, SO-2)

Additive to `MorphDriver` (AD-045 R4 route "additive fields") `[R]`:

| Field | Meaning |
|---|---|
| `kind`, `bone`, `a`, `b` | unchanged: the first source |
| `kind2`, `bone2`, `a2`, `b2` | optional second source, same ramp semantics |
| `layer` / `layer2` | the source target when the kind is the new `morph` |
| `combine` | `"product"` (Maya Multiplication) or `"lowest"` (Maya Lowest weighting) `[L]`; switchable per target (P-8) |

- New source kind `morph`: another target's **non-driven** weight (manual or animated). A driven target is refused as a
  source (no chains, no cycles) — the Core validates it on the mesh it belongs to `[R]`.
- `DRIVER_KINDS` gains `morph` → format 25 by the AD-045 R4 rule (a new kind = new format, fail-closed) [V doc].
- Evaluation stays a derived overlay, read **after** animation and layers set the weights (§7) `[R]`.
- The solve never sees correctives: the performer set stays linear (Lewis §3.3 `[L]`); what the linear sum misses on
  the performer (e.g. smile × jaw open) is exactly what the gap view shows, and a combination corrective on Gollum is
  the artist's answer to it.

### 5.6 Residual (slice 5, SO-3)

- A per-frame Gollum-space displacement of what the character set does not carry, computed with the existing hybrid
  (`retargeter.frame`) from the performer residual, stored as a cache `<scene>.capture/<layer-name>.residual.npz`
  (float32, VertexId-keyed, plus the inputs' SHA-256s); 3775 V × 3 × 4 B × 1800 frames ≈ 82 MB per minute on Head_14
  `[arithmetic]` (Head_09: 65 MB, research §9.3).
- Applied as the **last term of the morph stage** (`p = b + Σ(w/100)·d + r·R(t)`), before skin — a surface-chain
  contract change, hence SO-3.
- Strength `r` (0…100 %) is an app channel kind `residual` (object, `()`), keyable like a morph weight. The Core does
  not interpret kinds [V `core/animation.py:105`], so this needs no format of its own; an older build keeps the track as
  not live `[V is_live]`.
- "Bake frame into a target": copies `R(t)` into a new target (one Undo step); the artist then shapes it, binds it as a
  combination corrective or leaves it as a one-off.
- A stale cache (inputs' hashes differ) is not applied and says so.

### 5.7 Gap view (derived, app only)

- **Performer side (slice 1):** per frame `e_i = ‖x_i − (n_i + Σ w_k d_ki)‖` per point; per region (the 21 canonical
  regions [V]) the rms, divided by the region's rms over the neutral range (`noise`, §5.2). Bins `PROVISIONAL`: < 2×
  green, 2–4× yellow, > 4× red — self-calibrating per take, no millimetre threshold to guess. Shown on the rebuilt face
  as `GLPointOverlay` colours [V], and as a strip "Lücke" (worst region per frame) under the video lane.
- **Gollum side (slice 5):** the same per-region magnitude of `R(t)` on Gollum's surface.
- Never saved; recomputed from profile + take (cheap, §12).

### 5.8 Video and timeline sync (slice 3, app, AD-047 addendum)

- The capture layer's `source` holds the take reference and an integer offset. When the take's video is loaded in the
  lane, **the video is the master clock while playing** (decoding cannot hold an exact rate; the timeline follows the
  frame shown); scrubbing the timeline seeks the video with the existing coalesced exact seeks [V AD-047 §7].
- Mapping by time, not by index: `t = (frame − start) / fps + offset / fps`; the importer resamples the take's real
  times [V AD-050 §3] onto the animation's frames. Animation frame N+1 ↔ video frame N holds only when the rates match
  [V AD-047 §15].
- Nothing about the video is saved beyond the reference string (AD-047 stays session-only).

---

## 6. The solve

### 6.1 Building the performer set (slice 1)

1. Neutral = mean of the aligned, jaw-removed frames in the marked neutral range; `noise` = their per-point rms.
2. For each expression: the picked frame (or a short window), aligned (`take.shapes`), jaw removed (`jaw.remove`),
   minus neutral, multiplied by the expression's soft region mask (vocabulary → regions table, `PROVISIONAL`), so a
   smile cannot leak into the brows (Lewis §7.1 crosstalk `[L]`).
3. L/R split for a symmetric performance: one take of "smile", split by a smooth weight across the canonical face's
   midline (`PROVISIONAL` width 1 cm); a one-sided performance can replace either side.
4. Suggestion: the frame where MediaPipe's own score of that name peaks inside the ROM take is offered as the default
   pick (origin `suggested`); Manu confirms or moves it (origin `artist`).

### 6.2 Per frame

Minimize over `w ∈ [lo, hi]^K`:

`Σ_i ρ_i ‖x_i(t) − n_i − Σ_k w_k d_ki‖² + λ‖w‖² + μ‖w − p(t)‖²`

- `x(t)`: the source after the offline One-Euro filter (on landmarks, E-b), alignment and jaw removal.
- `ρ_i`: 0 on lid-margin and iris points (lids have their own path), 1 elsewhere (`PROVISIONAL`).
- `lo = 0`, `hi = 1` or slightly relaxed (`1.2`, Lewis §7.5 `[L]`) — a slice-1 switch.
- `λ` small (`PROVISIONAL` 1e-3 relative to `trace(G)/K`); `μ = 0` by default, `p(t)` = MediaPipe's score for the
  same name (the prior variant).
- Solved with projected gradient (FISTA, NumPy only, no SciPy [V `requirements.txt`]) on the K × K Gram matrix
  `G = DᵀρD` built once per profile; per frame only `b(t) = Dᵀρ(x(t) − n)` (K × 1404 multiply-adds) and K × K
  iterations.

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

1. Per channel: base → capture (replace) → hand (add) → clamp / round (§5.4). Kind order as today: jaw → lid → morph →
   gaze [V `channels.py:36`].
2. Drivers: single and combination, from the control values and the non-driven morph weights (§5.5). A driven
   target's own tracks stay skipped [V `MorphKind.apply_all`].
3. Morph mix `b + Σ(w/100)·d` [V], then the residual term (§5.6, only with a valid cache and `r > 0`).
4. Skin, SubD [V `surface_chain.py`].

The C1 surface hold (AD-046) and `MixSurface.update` (only changed slots) [V] stay the performance guards; a capture
changes most weights every frame, which is the measured case in §12.2.

---

## 8. Ownership

| Where | What |
|---|---|
| `src/core/animation.py` | `AnimationLayer`, `SampledTrack`, `Animation.layers`, validation, remap, (de)serialization (format 24) |
| `src/core/mesh.py` | `MorphDriver` second source, `combine`, `morph` source kind (format 25) |
| `src/core/serialization.py` | the two version constants and cascade rows |
| `src/mirai/performer/` (new) | profile read / write, ROM shape builder, One-Euro, solver, gap maths (pure, headless-tested) |
| `src/mirai/capture/` (new) | importer (worker, reusing the `face_retarget/worker.py` pattern), layer evaluation helpers, re-take, video sync glue |
| `src/mirai/animation/` | layer-aware `evaluate`, active-layer keying; kinds unchanged except the new `residual` kind (slice 5) |
| `src/mirai/face_mapping*.py`, `controllers/face_map_room.py` | `character_set` block, batch proposal, protection |
| `src/mirai/morph_drivers.py`, `morph_mix.py` | combination evaluation; residual term (slice 5) |
| `src/viewport/` | nothing new: two `GLReferenceLines` (tracked / rebuilt), `GLPointOverlay` colours [V] |
| `src/gui/` | performer panel, layer rows in the timeline, gap strip; Animation work area (AD-030 §16) |
| Sidecars | `<scene>.facemap.json` `character_set` (SO-4); `<scene>.capture/*.residual.npz` (slice 5) |
| Personal, git-ignored | `performers/*.performer.npz`, takes and videos (Manu's rule) |
| `experiments/` | `track_to_keys.py` stays until P-10; archived after slice 3 with a date |

No key bindings in any slice (CLAUDE.md; Manu approves keys in practice).

---

## 9. File-format impact

- **24 (layers)** and **25 (combination drivers)** under the AD-046 E1 rule: whichever is built first takes the next
  free number [V AD-046 §5.3]; if another AD claims 24 first, these shift. Each is written only when its content
  exists (the writer cascade picks the lowest version that holds the content [V `serialization.py`]): a scene without
  layers and without combination drivers stays byte-identical to today's writer `[R, test]`.
- An older build refuses a 24/25 file (fail-closed) [V the cascade's load rule]; CORE_V1_FREEZE §7 steps apply to
  both (contract tests, precedent list, one AD each = this one).
- Sidecars: `mirai-face-mapping/1` gains an optional block; today's reader keeps unknown top-level keys [V `face_mapping_files.py:141`], so
  no version bump `[H — SO-4 to confirm]`.
- New file kinds: `mirai-performer/1` (personal) and the residual cache; neither is read by the scene loader.

---

## 10. Undo

| Action | Undo | Notes |
|---|---|---|
| Performer room: neutral range, expression pick, L/R split | `PerformerCommand` (immutable profile value swap, `FaceMappingCommand` pattern) while the room is open | The file is written on "Speichern"; leaving unsaved asks |
| Solve variants, gap view on/off | none (view state) | |
| Character-set proposal run | one `CompositeCommand` (target deltas + facemap block) | Protected targets untouched |
| "Vorschlag übernehmen" on a protected target | one `CompositeCommand` | Explicit, per target |
| Import / re-take / re-solve | one `AnimationCommand` | Replaces the capture layer's samples and source only |
| Layer weight, mute, channel or region weight | one `AnimationCommand` per release | Region = all its channels in one step |
| Key edits in the hand layer | one `AnimationCommand` each (as today) | |
| Combination driver edit | the existing driver command (`set_morph_driver` [V]) | |
| Residual strength key / bake a frame | `AnimationCommand` / `MeshDeltaCommand` | Cache build has no Undo (derived) |
| Playback, scrubbing, video sync | none (AD-046, AD-047) | |

---

## 11. Survival: topology edits, save / load, scenario test

- **Topology edits on the head** (Loop Insert, Knife …): targets are point layers and follow AD-025's rules [V AD-025];
  channels, layer bindings and drivers refer to `LayerId`s, which survive [V]; the content hash marks touched proposals
  as protected (§5.3).
- **Target deleted:** its tracks and samples become not live (AD-046 D7 pattern), its character-set entry dead; Undo
  restores both.
- **Head object deleted:** dead-object rules as for base tracks [V AD-046 §3.4].
- **Save / load:** layers and samples round-trip bit-exact; ObjectId remap identical to base tracks.
- **Performer profile changed or missing:** the capture layer keeps its weights; a re-solve is explicit; a missing
  profile only disables re-solve and the performer-side gap view.
- **Character target re-sculpted after import:** look changes, the capture's samples are untouched (the core test of
  E-a).
- **Scenario test (jaw-scenario pattern, `tests/test_jaw_control_scenario.py` [V]),** synthetic data only (a performer
  built from the canonical face, no personal data): load Head_09 → build performer set → import a synthetic take →
  hand key → Loop Insert on the head → Undo to the start / Redo to the end exact → save → load bit-exact → re-take
  (capture replaced, hand layer kept) → sculpt a bound target (samples unchanged) → delete a target and Undo;
  `face_regions` unchanged throughout; hand-run mutation checks (break the layer order, the replace formula, the remap)
  must fail the test.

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
| Residual cache (slice 5) | 82 MB / min on Head_14 [arithmetic] | memory-mapped; the build ≈ 2.5–5 min / min of take [research §9.1, H] |

Undo of a re-take holds the old capture layer only; the other layers are shared by reference (frozen tuples) `[H, a
slice-3 test measures it]`.

---

## 13. Slices

Every slice ends with a Praxistest on Head_14 (Manu's working scene, not in Git) and its own implementation note in
this AD. Model suggestions follow the project rules.

| Slice | Content | Core / format | DoD | Model |
|---|---|---|---|---|
| **1** | Performer room in the Animation area: load ROM take (video + `.facemesh.npz`), neutral range, one pick per expression (score-peak suggestion), L/R split, profile save to `performers/` (git-ignored); per-frame solve of any take; **side by side tracked vs rebuilt face** (two reference meshes), performer-side gap view + gap strip; switches 16 / 33, bounded / unbounded, filter off / on, prior off / on | none | headless tests of profile, solver (synthetic oracle), filter, gap maths; GL smoke for the two meshes; no personal data in tests; Praxistest §14.1 | Opus 5.5 high |
| **2** | Character set: batch proposal of Gollum targets from the performer shapes through Face Mapping (`retargeter.frame` per shape, jaw removed), `character_set` block, protection by hash, "Vorschlag übernehmen" | none (sidecar block, after SO-4) | proposal run = one Undo step; an edited target survives a re-run; Praxistest §14.2 | Sonnet 5 high |
| **3** | Core layers + sampled tracks (format 24); layer-aware evaluation and keying; importer in Mirai (worker) writing jaw / lid / gaze / morph through the capture layer; re-take; region mute; video sync; promotion of the `track_to_keys` mappings (P-10), archive of the script path | **yes, 24** (after SO-1) | scenario test §11; byte-identical files without layers; Praxistest §14.3 | Opus 5.5 xhigh |
| **4** | Combination correctives (second source, `morph` source kind, product / lowest) | **yes, 25** (after SO-2) | driver round-trip, no-chain refusal, mutation checks; Praxistest §14.4 | Opus 5.5 high |
| **5** | Gollum-side gap view; residual cache, strength channel, bake a frame into a target | surface-chain contract (after SO-3), no format | stale-cache refusal; memory on the reference PC; Praxistest §14.5 | Opus 5.5 high |

**Later, not in this AD:** merge / bake layers with key reduction (Seol 2011 `[L]`); running the MediaPipe analysis
from inside Mirai (AD-050 option 2); head / neck rotation (a bone-rotation kind); `jawForward/Left/Right`; tongue; Li 2010
fitting for a shorter ROM take.

**Why slice 1 is in the app and not a Lab (P-3):** a Lab would have to rebuild the video lane, the face-mesh reader and
overlay, the timeline and the work area — "Labs do not rebuild app capabilities" (project rule). Slice 1 touches no Core
and no format, and every part of it stays in the final pipeline.

---

## 14. Praxistests für Manu (Deutsch)

### 14.1 Slice 1: „Erkennt Mirai mein Gesicht aus meinen eigenen Ausdrücken wieder?“ (ca. 40 Minuten)

**Vorbereitung (einmal, ca. 10 Minuten).** Zwei kurze Aufnahmen mit deinem bisherigen Weg (Video aufnehmen,
`analyze_video.py` wie im README des Experiment-Ordners; es entstehen Video + `.facemesh.npz`). Beide bleiben bei dir
im Ordner `recordings/`, nichts davon geht ins Git.
1. **Bewegungs-Aufnahme (ca. 2 Minuten):** zuerst 3 Sekunden neutral (entspannt, Mund zu, Blick geradeaus). Dann jede
   Bewegung der Liste etwa 1 Sekunde halten, dazwischen kurz neutral: Brauen runterziehen · innere Brauen hoch ·
   äußere Brauen hoch · Backen aufblasen · Wangen hoch (Lächeln mit den Augen) · Lippen schließen bei offenem Kiefer ·
   Grübchen · Mundwinkel runter · „Uuu“ (Trichter) · Mund nach links · Mund nach rechts · Unterlippe runterziehen ·
   Lippen pressen · Kussmund · Unterlippe einrollen · Oberlippe einrollen · Unterlippe hochschieben · Oberlippe
   hochschieben · Lächeln · Mund breit ziehen · Oberlippe hochziehen · Nase rümpfen. Beidseitig ist in Ordnung; Mirai
   teilt in links und rechts. Die Liste steht im Panel zum Ablesen.
2. **Test-Aufnahme (30–60 Sekunden):** frei – ein paar Sätze, Grimassen, Gollum spielen.

**Im Programm.**
3. Mirai starten, Head_14 laden, Arbeitsbereich „Animation“, dort „Darsteller …“ öffnen.
4. Bewegungs-Aufnahme laden (Video und `.facemesh.npz`). Auf der Videoleiste den neutralen Anfang als „Neutral von /
   bis“ setzen.
5. Satz „16“ wählen. Für jeden Ausdruck schlägt Mirai ein Bild vor (wo MediaPipe ihn am stärksten sieht). Durchklicken,
   bei Bedarf mit `<` / `>` das richtige Bild wählen. Ein Strg+Z nimmt eine Wahl zurück.
6. „Profil speichern“ (landet in `performers/`, nicht im Git).
7. Zum Gegencheck die Bewegungs-Aufnahme selbst abspielen: links dein getracktes Gesicht, rechts das aus deinen
   Ausdrücken nachgebaute. Bei den gewählten Bildern sollten beide fast gleich aussehen.
8. Test-Aufnahme laden, abspielen. Nebeneinander vergleichen.
9. „Lücken“ einschalten: grün = erklärt, gelb = teilweise, rot = fehlt. Darunter der Streifen „Lücke“ zeigt, wo in der
   Zeit es fehlt.
10. Umschalten und vergleichen: „16 / 33“ (für 33 Schritt 5 für die übrigen Ausdrücke wiederholen), „Begrenzt“ an /
    aus, „Glätten“ an / aus, „MediaPipe-Hilfe“ an / aus.

**Was ich von dir wissen möchte (kurz genügt).**
- Erkennt Mirai dein Gesicht aus deinen eigenen Ausdrücken wieder? (ja / teilweise / nein)
- Welche Regionen bleiben oft gelb oder rot, und bei welcher Bewegung?
- Reichen 16, oder braucht es die 33?
- Welche Einstellung sieht am meisten nach dir aus („Begrenzt“, „Glätten“, „MediaPipe-Hilfe“)? Zittert etwas?
- Wie lang war die Bewegungs-Aufnahme für dich: ok oder zu lang?

### 14.2 Slice 2 (Umriss): Gollum-Ziele vorschlagen und schützen

Vorschläge für alle Ausdrücke machen lassen; ein Ziel (z. B. Lächeln links) von Hand nachformen; „Neu vorschlagen“ →
dein Ziel bleibt, die anderen werden neu; „Vorschlag übernehmen“ nur auf Wunsch.

### 14.3 Slice 3 (Umriss): Aufnahme importieren, Hand-Ebene, neue Aufnahme

Test-Aufnahme in Mirai importieren, Video läuft synchron mit der Zeitleiste. **Ein umgeformtes Gollum-Ziel ändert das
Aussehen, aber nicht das Timing** (die Kurve in der Zeitleiste bleibt gleich). An zwei Stellen von Hand korrigieren
(Hand-Ebene). Region „Mund“ stumm schalten und wieder an. Dieselbe Aufnahme neu rechnen → **deine Handkorrektur
bleibt**. Eine neue Aufnahme laden → Handkorrektur bleibt und wird als „aus früherer Aufnahme“ markiert.

### 14.4 Slice 4 (Umriss): Kombinations-Korrektur

„Lächeln bei offenem Kiefer“ in der Pose formen; sie wirkt nur, wenn beides da ist; „Produkt“ und „Kleinster Wert“
vergleichen.

### 14.5 Slice 5 (Umriss): Lücken auf Gollum, Rest-Ebene

Lückenansicht auf Gollum; Rest-Ebene 0 → 100 % auf einer Stelle mit Lücke; ein Bild als neues Ziel backen und formen.

---

## 15. Independent second opinion (record)

Requested on 2026-12-25 from the planning project "Mirai Bastel" (handoff stop point: every `src/core` change,
format change and shared-contract change). That project is not reachable from this one, so Manu carries the request
over by hand and brings the answer back. The request text is the project file
`ad053_2026-12-25/SECOND_OPINION_REQUEST_AD-053.md`. **Status: answer pending.** The first-pass answer is archived
unedited before any discussion (AGENTS.md §6), then summarized here with what changed.

| # | Question | Contract touched | Status |
|---|---|---|---|
| SO-1 | Core `Animation.layers` + `SampledTrack` (§5.4): is a layer record in the Core the right home, is `source` as opaque text acceptable, should `locked` be Core or app, is "rest value, not current value" as the base of an untracked channel right? | AD-046 animation data, format 24 | pending |
| SO-2 | `MorphDriver` second source, `combine`, `morph` source kind, no chains; drivers read after layers (§5.5, §7) | AD-045 / Core / format 25 | pending |
| SO-3 | Residual as the last morph-stage term before skin; strength as an app kind (§5.6) | Surface chain (AD-028 §5.1) | pending |
| SO-4 | `character_set` block in the facemap sidecar with hash protection (§5.3); no sidecar version bump | AD-051 sidecar contract | pending |
| SO-5 | AD-027 controller pattern reused unchanged (rooms, `AppServices`, commands) — named for completeness | AD-027 | pending |

---

## 16. Entscheidungen für Manu (Deutsch)

Eine Frage pro Punkt. „Wie empfohlen“ für alle oder einzeln genügt.

| Nr | Frage | Empfehlung | Was das für dich heißt |
|---|---|---|---|
| P-1 | Sollen zwei Ausdruck-Sätze (deiner gemessen, Gollums geformt) das Fundament sein? | Ja | Formen ändert das Aussehen in allen Aufnahmen, nie das Timing |
| P-2 | Sollen die Ausdrücke ARKits Namen tragen (33 Stück), mit einem Schalter 16 / 33 im ersten Test? | Ja | Du spielst einmal ca. 23 Bewegungen vor; dein Test entscheidet, ob 16 reichen |
| P-3 | Soll Slice 1 direkt in Mirai gebaut werden statt in einem Lab? | Ja, in Mirai | Kein Nachbau von Videoleiste und Zeitleiste; kein Kern- und Formatwechsel in Slice 1 |
| P-4 | Soll dein Darsteller-Profil eine eigene Datei in einem git-ignorierten Ordner sein? | Ja | Dein Gesicht ist nie in der Szene und nie im Git; das Profil passt auch zu anderen Figuren |
| P-5 | Sollen Gollum-Ziele über „Gesicht zuordnen“ vorgeschlagen werden, und ist ein von dir geformtes Ziel dann geschützt? | Ja, geschützt | Ein neuer Vorschlag überschreibt nie deine Arbeit; übernehmen nur auf Klick |
| P-6 | Darf der Kern Animations-Ebenen bekommen (Dateiformat 24), nach der Zweitmeinung? | Ja | Ältere Mirai-Versionen öffnen solche Szenen nicht mehr; Szenen ohne Ebenen bleiben gleich |
| P-7 | Soll eine neue Aufnahme deine Hand-Ebene behalten und sie als „aus früherer Aufnahme“ markieren? | Ja | Nichts geht verloren; du siehst, wo das Timing nicht mehr passt |
| P-8 | Sollen Kombinations-Korrekturen kommen (Dateiformat 25), mit „Produkt“ und „Kleinster Wert“ umschaltbar? | Ja | Z. B. „Lächeln bei offenem Kiefer“ wirkt nur, wenn beides da ist |
| P-9 | Soll die Rest-Ebene (was der Gollum-Satz nicht erklärt) erst ganz zuletzt kommen und optional bleiben? | Ja, zuletzt | Zuerst gute Regler; der Rest füllt nur Lücken |
| P-10 | Dürfen die Kiefer-, Lid- und Blick-Zuordnungen aus `track_to_keys.py` in Slice 3 nach Mirai übernommen werden? | Ja | Danach brauchst du kein Skript und keine Szenen-Kopien mehr |

Schon entschieden oder kein neuer Punkt: **O-5** (Kiefer: gleicher Winkel oder gleiche Mundöffnung) bleibt in der
Zuordnung von „Gesicht zuordnen“. **Kopfdrehung** und **seitlicher Kiefer** gehen bei dieser Lösung noch nicht auf
Gollum über; das kommt später und ist hier nur notiert.

---

## 17. Scope, not in scope, stop points, risks

**In scope:** this document (audit, options, recommendation, data model, ownership, format, Undo, survival,
performance, slices, Praxistests, second-opinion record, decision table) and cross-link lines.

**Not in scope:** any code, any key binding, changes to existing ADs beyond a cross-link line; full-body capture;
speech / phoneme systems; real-time live puppeteering; head / neck rotation, lateral jaw, tongue (named gaps).

**Stop points:**
- Before building any slice: Manu's decisions §16.
- Before slices 2–5: the second opinion for their contract (§15) recorded here.
- During a slice: the Development System §5 Haltepunkte; in particular a change to a decided behaviour of AD-045 /
  AD-046 / AD-047 / AD-051 beyond what this AD names.

**Risks `[H]`:**
- MediaPipe's noise on Manu's real face may exceed the synthetic 0.09 cm; then fine shapes (dimple, press) drown and
  the 16 set is the honest choice. Slice 1 measures it (gap view's neutral-noise unit).
- Real ROM shapes may be worse conditioned than the synthetic ones (two shapes that move the same points); bounds help
  (§12.1), region masks help more; the gap view and the "16 / 33" switch expose it.
- `mouthClose` and the jaw split interact; observed in slice 1.
- A new recording has different timing: hand keys stay valid only for a re-solve of the same take; across takes they
  are kept and flagged, not retimed (P-7).
- Proposals from the hybrid are a starting point; Gollum's anatomy (protruding mouth) needs the artist's sculpt
  (research §11.2). The design assumes that work happens; it does not avoid it.

---

## References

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
