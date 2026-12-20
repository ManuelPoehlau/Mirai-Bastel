# Face Mapping editor: artist-controlled MediaPipe → Gollum mapping (research and UX design, 2026-12-20)

**Status:** research, audit and design (Type B/C input). No decision, no Artist verdict. Nothing in `src/`, no scene,
no rig, no morph architecture and no spike code path changed. Two read-only measurement scripts were added
([`mapping_probe.py`](../../experiments/face_retargeting_spike/mapping_probe.py),
[`constraint_probe.py`](../../experiments/face_retargeting_spike/constraint_probe.py)).
**Revision 2 (2026-12-20):** refined after Manu's follow-up; see the change log below. The Phase-1 proposal is
[AD-051](../architecture/AD-051-FACE-MAPPING-PHASE1.md) (PROPOSAL).
**Asked by:** Manu, 2026-12-20 (project thread „Face-Mapping-Editor für Künstlerkontrolle entwerfen“).
**Baseline:** revision 1 on `main` @ `1a557a5`; revision 2 on `main` @ `b96c3d5` (= revision 1, no change since).
**Builds on:** [FACE_DEFORMATION_RETARGETING_MEDIAPIPE_TO_GOLLUM.md](FACE_DEFORMATION_RETARGETING_MEDIAPIPE_TO_GOLLUM.md)
(the spike and its measurements; not repeated here), [AD-050](../architecture/AD-050-FACE-MESH-REFERENCE.md),
[AD-042 §21](../architecture/AD-042-LIKENESS-CAMERA-M1.md) (model points), [AD-041](../architecture/AD-041-WEIGHT-PAINTING.md)
(weight brush), [AD-REGIONS-01](../architecture/AD-REGIONS-01-FACE-REGIONS-STORAGE.md), [AD-025](../architecture/AD-025-TOPOLOGY-PROVENANCE-AND-POINT-LAYERS.md).
**Tags:** **[V]** verified in code or scene files at the baseline · **[M]** measured in the cloud container (Linux,
Python 3.13, NumPy 2.5; not the reference PC) · **[L]** literature · **[H]** hypothesis or estimate ·
**[R]** recommendation · **[O]** open decision for Manu.
**Personal data:** none. Every number comes from MediaPipe's canonical face and the spike's synthetic expressions on
`Gollum_Head_09_angry_test` object 9. Manu's take and `Gollum_Head_14` are not in Git and were not used.

---

## Kurzfassung für Manu (Deutsch)

**Der Kern:** Heute entscheidet der Spike alles selbst. Du kannst nur Szene, Objekt, Bildnummern und den Kieferwinkel
angeben. Die 29 Marker, die Lid- und Lippenkanten, die Reichweite der Übertragung und die Stärke sind fest im Code.
Ist ein Marker falsch, hilft nur Code ändern. `profile.json` wird geschrieben, aber nie wieder gelesen.

**Vorschlag:** ein Raum **„Gesicht zuordnen“** in Mirai, gebaut wie der Weight Room. Gollum steht im Viewport,
daneben klein MediaPipes Standardgesicht. Die Marker liegen als Punkte auf Gollum, Linien zeigen, welcher
MediaPipe-Punkt wohin gehört. Du ziehst einen Marker über die Haut, schaltest ihn ab oder setzt einen eigenen. Die
Vorschau zeigt Neutral, Compressed und Stretched auf Gollum, vorher und nachher. Mirai speichert deine Entscheidungen
in einem **Zuordnungsprofil**. Eine neue Aufnahme braucht nur ein neutrales Bild, keine neue Zuordnung.

**Deine vier Fragen, kurz beantwortet:**

1. **Kleinste Menge an Reglern, die den Spike wirklich brauchbar macht:** Marker verschieben, abschalten und eigene
   hinzufügen. Dazu „Neu vorschlagen“, das deine Marker nie überschreibt, eine Vorschau mit Vorher/Nachher, eine
   Gesamtstärke und speichern/laden. Regionen und Malen gehören noch nicht dazu.
2. **Geht das mit Mirais vorhandenem Viewport?** Ja. Mirai hat genau dieses Werkzeug schon einmal: die
   **Modellpunkte** der Ähnlichkeitskamera (AD-042 §21). Das sind benannte Punkte auf der Oberfläche, gespeichert als
   Dreieck und Gewichte. Sie folgen Morph und Pose, lassen sich über die Haut ziehen, Esc legt zurück, und nach einer
   Topologieänderung springen sie nach („?“). Gebraucht wird ein neues Werkzeug nach diesem Muster, nicht neues
   Picking.
3. **Regionen und Einfluss malen gleich am Anfang?** Nein, als zweite Stufe. Gemessen: Eine Regionsstärke lässt
   sich **nach** der Übertragung mit einer weichen Maske anwenden. Das ist fast so sauber wie im Löser und rund
   tausendmal schneller (0,04 ms statt 43 ms). Darum muss der erste Schritt dafür nichts vorbereiten. Regionen kann
   Mirai später sogar selbst vorschlagen, weil MediaPipe seine Lippen, Lider und Brauen kennt.
4. **Wie bleibt deine Arbeit erhalten, wenn der Algorithmus besser wird?** Das Profil trennt **deine
   Entscheidungen** (Marker, abgeschaltete Punkte, Regionen, Stärken) von dem, was die Rechnung **daraus ableitet**
   (die dichte Zuordnung, Zwischenergebnisse). Das Abgeleitete trägt einen Fingerabdruck seiner Eingaben und seiner
   Algorithmus-Version und wird einfach neu gerechnet. Deine Entscheidungen bleiben unverändert.

**Gemessen** (Container, nicht dein PC): Ein Marker um ~0,2–0,3 Augapfel-Radien verschoben ändert Gollum höchstens
0,05–0,07 r. Ein vollständiges Neuanpassen kostet hier ~10 s, auf deinem PC geschätzt ~40–50 s (der Spike-Aufbau
brauchte dort 61 s). Eine **Schnellvorschau** ohne Neuanpassen kostet hier 0,2–0,3 s, bei dir geschätzt ~1 s, und
liegt höchstens 0,06 r neben dem vollen Ergebnis. Also: Beim Loslassen eines Markers sofort die Schnellvorschau, und
„Neu anpassen“ als eigener Knopf.

**Was du entscheiden müsstest** (Revision 2, gesammelt in [AD-051 „Decisions required from Manu“](../architecture/AD-051-FACE-MAPPING-PHASE1.md#13-decisions-required-from-manu)):
ob die Rechnung nach Mirai übernommen wird, wo das Profil liegt und wie streng die Lippen-/Lid-Prüfung sein soll.
Strg+Z empfehle ich jetzt für Stufe 1 (dein Vorschlag, technisch sauber machbar). Offen bleiben O-1 und O-3 aus dem
Spike-Bericht.

### Revision 2 auf einen Blick (Deutsch)

- **Drei Begriffe statt „eigener Marker“:** (A) ein vorhandener MediaPipe-Punkt, (B) der Ankerpunkt auf Gollum, den du
  setzt oder ziehst, (C) ein eigener Punkt auf dem MediaPipe-Gesicht selbst. A und B gehören in Stufe 1. C kommt
  später, das Profil kann ihn aber schon ab Stufe 1 aufnehmen, ohne neues Format (§5.0).
- **Anatomische Gruppen schon in Stufe 1, aber nur als Prüfung:** Oberlippe, Unterlippe, Mundwinkel und Ober- und
  Unterlid je Auge. Gemessen: Ein Oberlippen-Marker auf der Unterlippe hat einen Anpassungsfehler von nur 0,011 r
  und fällt damit sonst nicht auf. Die Gruppenprüfung erkennt ihn sicher (§6.1a). Das dichte Zuordnen
  einzuschränken hat in den Messungen nichts verbessert. Darum gibt es in Stufe 1 die Prüfung und noch keinen
  Regionseditor. Gollums Polygruppen bleiben unberührt.
- **Anker hängen an der neutralen Form:** Gespeichert wird nur Dreieck plus Gewichte. Die Vorschau, die Pose und der
  Kiefer verschieben nur das Bild, nie die gespeicherten Daten. Gesetzt und gezogen wird in Stufe 1 nur in „Neutral“
  (§5.5).
- **Strg+Z ist machbar,** mit Mirais vorhandenem Muster (wie Rig und Animation: ein unveränderlicher Wert vorher und
  nachher). Ein Schritt pro fertigem Ziehen, Esc bricht ohne Schritt ab (§4.5).

### Change log

| Rev. | Date | What changed |
|---|---|---|
| 1 | 2026-12-20 | first version (`b96c3d5`) |
| 2 | 2026-12-20 | §5.0 source/target terminology (A existing landmark, B target anchor, C custom source point) and a profile form that holds C without a redesign; §5.5 stored vs evaluated vs displayed vs derived anchor data, neutral authoring; §6.1a minimal anatomical correspondence groups for Phase 1, measured with `constraint_probe.py`; §4.4/§4.5 UI states refined and Undo/Redo designed on the existing History pattern; §7 fingerprints split into explicit responsibilities with a validation table; §11.3 / §12 / final recommendation updated; Phase-1 AD proposal [AD-051](../architecture/AD-051-FACE-MAPPING-PHASE1.md) |
| 2.1 | 2026-12-20 | AD-051 preflight: profile references the head by its position in the scene file's object list (runtime ObjectIds are re-assigned on load), confirmation bound to the exact pair, background build measured; schema in §7.1 adjusted. Details in AD-051 §0 |

---

## 1. Audit of the current prototype

### 1.1 The pipeline as built [V]

```
 MediaPipe canonical face (468 pts, from face_landmarker.task)          Gollum head (scene, object 9)
            │                                                                   │
            │                              features.gollum_markers (rules, ~3 s / ~17 s ref PC)
            │                                   29 point markers (vertex rows) + 3 contours (lids, lips)
            │                                   + "outer skin" mask (9-view z-buffer, eyeballs occlude)
            ▼                                                                   │
  register.marker_pairs  ◄──────────────── features.MARKER_MAP (fixed table: name -> landmark) ─┘
            │  29 points + ~90 contour pairs (arc-length matched)
            ▼
  register.fit:  similarity (Umeyama) → TPS → Laplacian-regularised closest-point fit onto the outer skin
            │      (stiffness 30→0.5, marker weight 50; ~7 s, ~30 s ref PC)
            ▼
  register.correspond: every Gollum vertex/triangle → closest point on the fitted source (tri + bary)
            │      coverage weight = distance falloff (0.25–0.9 r) × oval band (1.2 r)   (~3 s, ~9.5 s ref PC)
            ▼
  transfer.TransferSetup: Poisson system, rows with weight 0 fixed, two dense inverses (plain + anchored μ=4)
            │
  per expression:  jaw.estimate (Kabsch, chin landmarks) → jaw.participation (per frame) → jaw.remove
            │      → dt_anchored (local-frame DT + soft marker anchors) → eye_guard → rest-space residual
            ▼
  write_scene_copy: residual as VECTOR morph targets + jaw slider value in the name; profile.json (write-only)
```

The correspondence is built once on the **canonical** face (`Character(scene, object, C)` in `run_spike.main`), so it
is a property of the character, not of the performer [V]. The performer's neutral enters only as the reference for
the deformation (`hybrid(N, S1)`).

### 1.2 What is automatic and what the artist controls today [V]

| Decision | Who decides today | Where | Artist-controllable? |
|---|---|---|---|
| Target scene, head object | artist | `--scene`, `--object` | yes (CLI) |
| Neutral / expression frames | artist | `--neutral-row`, `--deformed-rows`, `--by-frame` | yes (CLI) |
| Jaw mapping (same angle vs. same opening) | default + artist | `--jaw-max-deg` | yes (CLI, one number) |
| Camera FOV for un-projection | default | `--vfov 63` | yes (CLI), not an artistic choice |
| Which landmarks are markers, and their names | code | `features.MARKER_MAP` (29 entries) | **no** |
| Where each marker sits on Gollum | rules | `features.gollum_markers` (slices, extremes, ratios tuned on this head) | **no** |
| Lid and lip contours | rules | rim of the outer-skin mask near the eyeballs / mouth bag | **no** |
| Outer skin (what may be matched) | rules | `features.outer_skin` (9 views, tolerance 0.004) | **no** |
| Fit stiffness schedule, marker weight | constants | `register.fit(alphas=…, marker_weight=50)` | **no** |
| Coverage (how far the transfer reaches) | constants | `register.correspond(near=0.25, far=0.9, oval_band=1.2)` | **no** |
| How strongly markers pull (proportion dial) | constant | `transfer.ANCHOR_MU = 4.0` | **no** |
| Stiffness of mouth bag / socket | constant | `TransferSetup.inner_stiffness = 0.02` | **no** |
| Which source points are "jaw" | rule | `jaw.mandible_landmarks` + per-frame `participation` | **no** |
| Eye protection | rule | `transfer.eye_guard(reach=1.6, smooth_steps=3)` | **no** |
| Regional strength (brows vs cheeks) | — | does not exist | **no** (O-3 open) |
| Saving / reusing the mapping | — | `profile.json` is written (`Character.profile`), **never read** (grep: no reader) | **no** |

**Net:** the artist controls the *inputs*; every mapping decision is automatic and invisible except through the
figures. A wrong marker can only be fixed by editing `features.py`.

### 1.3 What Mirai already has for an editor [V]

| Need | Existing system | File / AD | Fit |
|---|---|---|---|
| Point on the surface that follows sculpt, morph, pose | `ModelPoint` = (object, 3 VertexIds + barycentric weights, rest), `evaluate`, `resnap`, `tracked` flag | `mirai/likeness_points.py`, AD-042 §21 | **direct reuse** of the data type and maths |
| Click / drag a named point on the surface | „Merkpunkte setzen“ tool: interaction-slot session, press near point = take, else place, drag slides on the surface, Esc reverts, release advances to the next name | `controllers/likeness_marks_tool.py`, `LikenessRoom.place_model_point_at` / `model_hit` | **pattern reuse** (it runs in the likeness camera view only) |
| Surface hit with barycentrics | `services.pick_face` (GPU id buffer, else CPU) + `face_hit` | `mirai/viewport/picking.py:300`, AD-022 | direct |
| Brush on the shown (posed / morphed) cage | footprint, "connected only", stroke buffer, Add / Subtract / Replace / Smooth, `CageRays`, `StrokeQueue`, symmetry, frozen-at-press surface, one History step per stroke | `mirai/weight_paint.py`, `controllers/weight_room.py`, AD-041 | footprint, stroke, rays, room: reuse; the write rule is bone-share specific (`set_bone_weight`), a scalar mask needs only `soft_target` |
| Per-vertex colour map | Weight heatmap → `GLSoftShadingOverlay.set_heat`, incremental row upload | `mirai/weight_heatmap.py` | direct (new value source) |
| Points / lines over the model | `GLPointOverlay`, `GLLineOverlay`, `gl_reference_lines` (AD-050 face wire) | `src/viewport/` | direct |
| Named face sets with topology inheritance | `Mesh.face_regions` (`FaceRegion`), `regions.inherit`, colours `region_color` | `core/mesh.py`, `mirai/regions.py`, AD-REGIONS-01 | value type and rules: reuse; **the slot itself is taken** (below) |
| Protection from editing | `VertexMask` (session only, not saved, no Undo) | `mirai/mask.py` | concept only |
| Morph output, drivers | VECTOR point layers, mix −100…200 %, AD-045 drivers (`jaw_open`, lids, gaze) | AD-025, AD-045 | the retarget output stays an ordinary target |
| Jaw / lids as articulation | `JawControl` (AD-044), `LidControl` (AD-043) | `mirai/jaw_controls.py`, `lid_controls.py` | direct |
| MediaPipe source in the viewport | `FaceMeshReference` (image / free / frontal), „Bild einfrieren“ = mesh object in landmark order | `controllers/face_mesh.py`, AD-050 | direct (source display) |
| Undo | one linear `HistoryStack` per scene (`core/history.py`, Command = `undo`/`redo`/`description`; the app's `TranslatingHistory`, fresh on scene replacement, `application.py:3163`); mesh steps via the change journal → `MeshDeltaCommand`; **non-mesh values** as before/after commands of an immutable value (`RigCommand`, `AnimationCommand`: `scene.rig` / `scene.animation`), pushed together with `services.record_selection_history(…, mesh_step=False)`; view-section data (cameras, marks, model points) deliberately **without** Undo | `core/history.py`, `controllers/skeleton.py:191`, `controllers/animation.py:46`, AD-042 E2 | the value-command pattern fits the mapping (§4.5) |
| Room = window configuration with one exclusive session | Paint Room, Weight Room, LookDev, Likeness, Eye Lab (`controllers/*_room.py`) | AD-027 split, SOURCE_ARCHITECTURE §2 | **the frame for the editor** |
| Immutable source + artist correction layer bound by hash | AD-050 §7 Phase-3 proposal (`.facemesh-edit.npz`, `geometry_sha256`) | AD-050 §7 | the same principle for the profile |

**Finding [V]:** object 9 already carries five ZBrush polygroups in `face_regions` (`Group 4/8/10/11/12`, 124–522
faces), and the app writes polygroup semantics (a face is in one group, `regions.grouped`). Anatomical mapping
regions in the same slot would collide with the modelling groups. Reuse the value type and the inheritance rule, not
the slot (§6.1).

---

## 2. Current limitations and their actual causes

| # | Symptom | Actual cause | Where |
|---|---|---|---|
| L1 | A wrong marker can't be corrected | markers are the output of geometric rules, not data; no override path | `features.gollum_markers` |
| L2 | The rules may fail on another head (Head_14: 3775 V, different scene) | the rules use Gollum-specific ratios (brows at −0.18 / 0.82 / 1.31 of the eye width, cheek window 0.55–1.1 r below the lid, …) tuned on Head_09 | `features.py` |
| L3 | No landmark can be added or disabled | `MARKER_MAP` is a fixed dict; `marker_pairs` uses every entry | `features.py`, `register.py` |
| L4 | Unwanted motion across anatomical borders is only prevented indirectly | correspondence is a global closest-point query over all 852 source triangles; only the 3 contours and the fit keep lips and lids apart. No region constraint exists [V]; whether a cross-match occurs on Manu's take is not measured [H] | `register.correspond` |
| L5 | Brows, cheeks and mouth can't get different strengths | one global anchor weight μ and one coverage rule; no regional gain | `transfer.ANCHOR_MU`, `register.correspond` |
| L6 | Each try costs a full run and a manual load of the scene copy | the tool is a batch script; setup ~61 s on the reference PC (§7.5 of the spike report), output is a scene *copy* | `run_spike.main` |
| L7 | Nothing is reusable across runs | `profile.json` has no reader; markers are stored as vertex ids but never consumed | `Character.profile` |
| L8 | Markers snap to vertices | markers are vertex rows; on the front of Head_09 the triangle edges are 0.25 r in the median (10–90 %: 0.08–0.54 r) [M] | `features.py` |
| L9 | A profile could be applied to the wrong head silently | no topology fingerprint in the profile, no validation | `Character.profile` |
| L10 | Lid opening is only clamped, never articulated | lids are handled by a geometric guard, not by Gollum's lid controls (O-4) | `transfer.eye_guard` |
| L11 | Possible double soft tissue at the open mouth on Head_14 | its `Jaw_Open` morph follows the jaw (AD-045 driver) on top of the transferred residual; unmeasured | spike report §6.3 |

What is **not** a limitation: the jaw split (measured per frame since `1a557a5`, rig does the articulation), the
perspective un-projection, and neutral preservation (identity → max 1.6·10⁻¹³ r) [M, spike report].

---

## 3. Recommended artist workflow [R]

Global head motion and local expression are separated **before** the mapping sees anything: the source is
un-projected with MediaPipe's matrix and aligned by Procrustes on stable points (spike `recover`, `align_to`), so the
editor only ever shows **expression in canonical frontal space**. The artist never aligns heads by hand.

```
 once per character (Gollum)                                  once per take / performer
 ───────────────────────────────────────────────              ─────────────────────────────────────
 1 open Gollum at rest (morphs 0, rig at rest)                 A load the take's .facemesh.npz
 2 „Gesicht zuordnen“ on the head object                       B mark a neutral range (15–30 frames)
 3 Mirai proposes markers + contours (auto, ~17 s ref PC)      C Mirai checks it: depth k, pose spread,
 4 artist checks the list: ✔ ok / ⚠ unreliable / ✖ missing       residual vs. canonical (no artist work
 5 artist drags, replaces, disables, adds markers                if within bounds)
   → instant anchor preview on release (~1 s ref PC)           D preview expressions / frames with the
 6 „Neu anpassen“ (full fit, ~40–50 s ref PC)                     character's profile
 7 (phase 2) check regions, set gains, lock areas              E bake morph targets (path A) or a cache
 8 preview Compressed / Stretched / synthetic set                 (path B, later)
 9 save profile
```

The automatic system stays useful: steps 3 and 6 do the heavy work, steps 4–5 touch only what is wrong. A typical
correction is a handful of markers, never hundreds of points: the dense correspondence (≈1750 covered vertices) is
always derived.

---

## 4. Viewport interaction and UI layout [R]

### 4.1 Where it lives

A **room** like the Weight Room: a configuration of the same window with one exclusive session in the interaction
slot (AD-027), opened from the SPACE row or the object's panel; no key until „Taste passt“. Display state it changes
is saved and restored on close (Weight Room pattern). Orbit / pan / zoom, view keys, symmetry and SubD keys stay.

```
┌───────────────────────────────────────────────────────────────┬──────────────────────────────┐
│ viewport                                                      │ Gesicht zuordnen             │
│                                                               │ ──────────────────────────── │
│   ┌──────────┐                                                │ Vorschau  [Neutral ▾] 100 %  │
│   │ source   │  ·  ·                                          │ ( ) vorher  (•) nachher  [A/B]│
│   │ inset    │ ·      ·    Gollum (shown surface)             │ Stärke gesamt  ───●── 100 %  │
│   │ canonical│   ○───────────●  selected marker + its line    │ Kiefer: gleicher Winkel ▾    │
│   │ face     │  ·  ●   ●  ·                                   │ ──────────────────────────── │
│   └──────────┘     ●  ●  ●     ● auto   ◆ artist  ✖ off       │ Marker (29 + eigene)         │
│                  ⚠●     ●      ⚠ unreliable  ? tracked        │ ✔ Nasenspitze        auto    │
│                     ● ● ●                                     │ ◆ Mundwinkel R       artist  │
│                                                               │ ⚠ Braue Mitte L      0.21 r  │
│  status: „Mundwinkel R: auf Oberfläche gezogen – Schnell-     │ ✖ Wange L            aus     │
│           vorschau aktuell, Neuanpassen ausstehend“           │ [Neu vorschlagen] [Neu anpassen]│
│                                                               │ [+ eigener Punkt] [Speichern]│
└───────────────────────────────────────────────────────────────┴──────────────────────────────┘
```

### 4.2 Source display

Two options were weighed:

- **Overlay** (the fitted MediaPipe wire drawn on Gollum, spike Fig. 2): shows coverage and the dense fit at once,
  but the source landmark and the target marker coincide after the fit, so "which human point is this?" is not
  answered.
- **Inset** (the canonical face drawn small beside Gollum, in the same view orientation, with the selected landmark
  highlighted and one line to its Gollum marker): answers exactly that question and costs one extra point/line set.

**[R]** inset as the default, overlay as a toggle („MediaPipe-Netz zeigen“). Lines: **only for the selected and the
hovered marker** by default, all lines as a toggle (29 + contour lines across the view are unreadable). The inset is
a viewport overlay (`GLLineOverlay` / `gl_reference_lines` with AD-050's frontal presentation), never a scene object.

### 4.3 Marker interaction (AD-042 §21 pattern)

| Gesture | Effect |
|---|---|
| LMB press near a marker (`PICK_PX`) | take it (nearest) |
| drag | slides over the **shown** surface (`pick_face` + `face_hit` per step), line follows |
| release | stores the anchor, origin = artist; quick preview recomputes (§10) |
| Esc while dragging | puts it back; Esc idle leaves the room |
| click a list entry | selects, frames it (optional) |
| „aus“ toggle | disables the correspondence (it no longer enters fit or anchors) |
| „Neu vorschlagen“ on one / all | re-runs the rule; **never overwrites origin = artist** unless the artist confirms per marker |
| „+ Zuordnung“ (concept A + B, §5.0) | click any of the 468 landmarks on the inset (the nearest projected point), then click on Gollum |
| symmetry on | a drag on `…_R` moves `…_L` mirrored (pair by name, the `likeness_marks.pair_of` rule) |

Contours (lid margins, lip line) stay automatic in the first version: their ends are the corner markers, so moving a
corner re-traces the contour between the new corners along the rim. Editing contour vertices is phase 4.

### 4.4 Feedback states (revision 2)

Three things are drawn and must never look alike: **source points** (on the inset), **target anchors** (on Gollum) and
the **correspondence** (the line between them). Shape says what it is, colour says its state.

| Element | Shape | Where |
|---|---|---|
| MediaPipe landmark (A) | small round dot | inset only |
| custom source point (C, later phase) | small round dot with a ring | inset only |
| target anchor (B) | square | Gollum only |
| correspondence | thin line inset → Gollum, **selected and hovered only** by default; „alle Linien“ toggle | across |

| State of a correspondence | Look on the anchor and its list row (`PROVISIONAL`) | Rule |
|---|---|---|
| automatic proposal | grey-blue square, row „auto“ | made by a rule, untouched |
| artist (moved, placed or confirmed) | white square with a dark rim, row „gesetzt“ | any artist action on it |
| disabled | hollow grey square, row struck through | `enabled = false`; still saved |
| unreliable ⚠ | amber square | group check fails (§6.1a), or fit residual > 0.05 r, or L/R mismatch > 0.15 r, or off the outer skin |
| missing ✖ | row only | a rule found no candidate |
| tracked ? | magenta „?“ | re-snapped after a topology change (§7.2) |

| Result state (status line + a badge in the panel) | Meaning |
|---|---|
| „Vorschau: schnell“ (amber badge) | the shown result uses the quick anchor-only update; a full fit is pending |
| „Vorschau: vollständig“ (green badge) | the derived data match the current intent (input hash equal) |
| „Neu anpassen nötig“ (red badge) | a change the quick tier can't show (target geometry changed, group of an entry changed, a correspondence added) |

Thresholds are engineering values (the fit's marker rms is 0.004 r and the surface median 0.033 r [M, spike]). The
measurement in §6.1a shows why the fit residual alone is not enough: a marker on the wrong lip stays at 0.011 r.

### 4.5 Undo / Redo (revision 2) [V][R]

Mirai's History is one linear stack per scene; a non-mesh change is an immutable value with a before/after command
(`RigCommand`, `AnimationCommand`), pushed with `record_selection_history(…, mesh_step=False)` so the selection mirror
stays in step [V]. The mapping fits this exactly: the room holds one immutable `FaceMapping` value (the profile's
`intent` block) and every artist action replaces it with a new value and pushes one `FaceMappingCommand(before,
after)`. No second history system.

| Action | History |
|---|---|
| drag an anchor | nothing while dragging; **one step on release** (before = value at the press) |
| Esc during a drag | anchor back to the press value; **no step** |
| place a new anchor / add a correspondence | one step |
| disable / enable / remove | one step each |
| replace an automatic proposal by an artist position | the drag's step (origin auto → artist is part of the value) |
| „Neu vorschlagen“ (all or one) | one step; artist-origin entries are not touched (§5.4) |
| „Neu anpassen“ (full fit) | **no step**: it changes derived data only; Undo of an intent step makes the derived data stale, shown by the badge |
| quick preview, expression choice, A/B | no step (view state) |

Undo / Redo run while the room is open and no drag is held (a held drag refuses them, as the Weight Room does
during a stroke); after Undo the room re-reads the value and refreshes the quick preview (`after_history` hook, as
`AnimationController.after_history`). A mapping step undone outside the room simply restores the value the room will
show next time (the same as an animation step undone outside the timeline). The History is replaced with the scene, so
the mapping value must be released with the scene too (AD-050's lifecycle rule for the face mesh). The morph
editing view's `TranslatingHistory.translate` would see the push: the room is refused while a morph target is edited
(the `LikenessRoom.model_refusal` rule).

### 4.6 Preview

**Authoring happens in Neutral (revision 2, §5.5).** The room opens with the head at rest (pose rest, the head's
morph mix not shown, jaw and lids at rest; the display state is saved and restored on close, the Weight Room rule).
While a preview expression is shown the anchors are drawn where they ride on the previewed surface, hollow, and do not
take presses; a press on one switches back to Neutral with a status line (`PROVISIONAL`; the alternative — dragging on
the deformed preview — is safe for the data, because a hit stores triangle + barycentric only, but it makes the
artist judge a position on a stretched face; not recommended for Phase 1).

The preview shows Gollum's **shown** surface with the retargeted residual as a temporary morph (not a scene layer
until baked) and the jaw slider at the measured value. Selector: Neutral (must be identical to rest: a check, not a
look), Compressed, Stretched, the canonical face's synthetic set, or a frame of a loaded take (phase 3). A/B toggles
before/after; front / side / ¾ are the normal view keys; region visibility and the influence heatmap are toggles in
phase 2.

---

## 5. Landmark and surface correspondence design

### 5.0 Three concepts (revision 2) [R]

„Custom marker“ was ambiguous. Three different things:

| | Concept | Lives on | Artist action | Evaluated per frame as |
|---|---|---|---|---|
| **A** | an **existing MediaPipe landmark** (one of 468) chosen as the source of a correspondence | the source | pick it on the inset | `S[i]` |
| **B** | a **target anchor**: where that source lands on Gollum | Gollum's base cage | place / drag on the surface | not per frame: a fixed attachment (3 VertexIds + barycentric, `ModelPoint` principle) |
| **C** | a **custom source point**: a point on MediaPipe's canonical surface between landmarks | a source triangle (3 landmark indices + barycentric) | click on the inset's surface | `Σ wₖ·S[iₖ]` over the animated source triangle |

A **correspondence** is always one source (A or C) plus one target anchor (B). A and C differ only in how the source
point is evaluated; B is the same for both.

**Is C needed now? [M]** The canonical face's edges are 0.80 cm in the median (10–90 %: 0.33–1.74 cm), i.e. 0.33 r
on Gollum's scale (similarity 0.0668 head units / cm). A wanted source position is therefore at most about half an
edge (~0.4 cm, ~0.17 r) from the nearest of the 468 landmarks. With A + B the artist can already pick that nearest
landmark and put its anchor exactly where he wants on Gollum. C adds sub-landmark precision on the *source* side,
which matters where MediaPipe's points are sparse (lip roll, lid crease, spike §11.1) and where the motion differs
strongly between neighbouring landmarks. **[R]** A and B in Phase 1, C deferred; the profile holds C from the start
(the `source` field below is a tagged union), so adding C needs no format redesign. The algorithm change for C is
small: `marker_pairs` and the anchor term evaluate `Σ wₖ·S[iₖ]` instead of `S[i]`.

### 5.1 What is stored [R]

The **source side is never moved** by the artist: a correspondence names its source in a named scheme
(`mediapipe-face-mesh-468`, the canonical model identified by the hash of `face_landmarker.task`'s geometry
metadata). The artist decides **which source** (A, later C) and **where it lands on Gollum** (B).

```
Correspondence:
  id          7                        # stable within the profile (Undo, list selection, contours)
  name        "Mundwinkel R"           # display name; L/R pair by suffix
  source      {kind: landmark, index: 78}                     # A
            | {kind: surface, corners: [[78, .6], [95, .3], [88, .1]]}   # C (later): source triangle + barycentric
  group       "mouth_corner_R"         # semantic correspondence group (§6.1a); from the source, never from Gollum
  kind        point | contour_end      # contours are derived between their ends
  target      {corners: [[vid, w] ×3], rest: [x, y, z]}         # B, see 5.2 and 5.5
  origin      auto | artist
  enabled     true
  rule        "mouth_corner"           # which proposal rule made it (for „Neu vorschlagen“); null for artist-added
```

### 5.2 Target representation: triangle + barycentric [R]

| Option | Precision | Survives sculpt / morph / pose | Survives topology edits | SubD | Verdict |
|---|---|---|---|---|---|
| vertex reference | vertex spacing (median edge 0.25 r on Head_09 [M]) | yes | yes while the vertex lives | cage only | too coarse, what the spike does (L8) |
| **triangle (3 VertexIds) + barycentric + rest position** | continuous | yes (Σ w·p on the shown stage) | split / knife / loop keep the 3 ids; delete / collapse / weld → `resnap` + `tracked` | evaluated on the cage, drawn on the shown surface | **recommended**; it *is* `likeness_points.ModelPoint` |
| FaceId + (u, v) | continuous | yes | dies with the face (n-gons split often) | — | weaker than 3 vertex ids |
| geodesic offset from a landmark vertex | continuous | partly | fragile | — | no |

Why the cage, not the SubD surface: the retarget output is a VECTOR morph on cage vertices (AD-025), and the solver
works on the cage. SubD only changes the drawing; an anchor drawn on a SubD view can be projected through
`face_parent` later (not needed in phase 1).

### 5.3 How a marker edit enters the algorithm [V][M]

A marker is used twice (`register.fit` and `transfer.dt(anchors=…)`), which gives two update tiers:

- **Quick (anchor-only):** keep the correspondence, move the marker's anchor row. Needs one new dense inverse of the
  anchored system (0.2–0.3 s [M]); a barycentric anchor needs a small extension (the anchor term on 3 rows with the
  barycentric weights instead of 1 row), still one inverse.
- **Full („Neu anpassen“):** re-fit, re-correspond, re-factorise (~10 s [M], ~40–50 s ref PC [H]).

Measured with `mapping_probe.py` (Stretched, hybrid; a marker moved to the outer vertex nearest a drag target 0.3 r
away) [M]:

| Marker | moved | cold re-fit | warm re-fit | correspond | factorise | quick total | change on Gollum, full | change, quick | quick vs full |
|---|---|---|---|---|---|---|---|---|---|
| mouth_R | 0.24 r | 7.1 s | 1.3 s | 2.8 s | 0.55 s | **0.28 s** | max 0.052 r, 45 rows > 0.02 r, reach 1.1 r | 0.044 r, 13 rows, 0.30 r | **0.064 r** |
| brow_mid_R | 0.19 r | 7.1 s | 1.3 s | 2.4 s | 0.40 s | **0.22 s** | 0.070 r, 45 rows, 1.0 r | 0.071 r, 21 rows, 0.62 r | **0.049 r** |
| lid_up_R | 0.34 r | 6.6 s | 1.3 s | 2.4 s | 0.39 s | **0.21 s** | 0.066 r, 32 rows, 1.5 r | 0.047 r, 13 rows, 0.34 r | **0.061 r** |

Reading: a marker correction is **local** (≤ 1.5 r reach) and the quick tier gets most of it (within 0.05–0.06 r of the
full result). A warm re-fit is 5× cheaper than cold but lands 0.10–0.16 r away from the cold fit (it keeps the old fit's
shape as the stiffness reference), so it is **not** a substitute for „Neu anpassen“; not recommended without more work.

### 5.4 Proposal rules and reliability [R]

`features.gollum_markers` becomes the **proposer**: it returns candidates and a confidence per marker (rule found a
unique extreme, distance to the next candidate, L/R agreement). The editor shows them; nothing else changes in the
rules. The fit residual per marker (after the full fit) is the second signal. Both feed §4.4.

**„Neu vorschlagen“ (revision 2):** runs the rules again and rewrites only entries with `origin = auto`; an entry with
`origin = artist` is never moved, and a disabled entry stays disabled. When the new rule result for an artist entry
differs by more than 0.1 r, the row shows „Vorschlag weicht ab“ with a one-click „Vorschlag übernehmen“ (its own Undo
step). Artist-added correspondences have no rule and are never touched.

### 5.5 Stored, evaluated, displayed, derived (revision 2) [V][R]

The artist's anchor must mean "this point of Gollum's **neutral** face". Four things are kept apart:

| Layer | What | Changes when | Never changes when |
|---|---|---|---|
| **stored intent** | `corners` (3 VertexIds + barycentric) and `rest` (Σ w·p on the base cage, kept to re-snap) | the artist places, drags, re-proposes; a topology review re-snaps; `rest` follows a base-cage edit (refreshed as `LikenessRoom.model_points_step` does, so a re-snap starts from the last good place) | a preview, a pose, the jaw / lid rig, morph sliders, SubD, a full re-fit |
| **evaluated rest position** | Σ w·p over the **base mesh** positions | the base cage itself is edited (sculpt, Move) | preview, pose, morph mix |
| **displayed position** | Σ w·p over the **shown** stage (`query_mesh`: morph mix, posed skin, the preview stage) | every frame the display changes | — (drawing only, never written back) |
| **derived** | fit, dense correspondence, factorisations, quick-preview solver | its input hash changes (§7.2) | — |

Rules: a hit on the shown surface stores only `corners` (the hit triangle's ids and weights); `rest` is computed from
the base mesh, not from the shown surface (`LikenessRoom.place_model_point` already does this [V]). No code path
writes `corners` or `rest` from a displayed position. Authoring is done in Neutral (§4.6); a re-fit consumes the
evaluated rest positions only.

---

## 6. Region and influence editing design

### 6.1 Regions [R]

**Propose regions from the source, not by hand.** MediaPipe's topology is the same for every face, and its anatomical
sets (lips inner/outer, eyes, brows, oval) are fixed index sets [L: MediaPipe face mesh connections]; the spike already
derives the oval, eye and lip loops from the topology [V: `mediapipe_face.boundary_loops`]. Label the 852 canonical
triangles **once** (forehead, brow R/L, upper/lower lid R/L, eye surround R/L, nose, nostrils, cheek R/L, upper lip,
lower lip, corners R/L, chin, jaw) and give every Gollum face the label of the source triangle its centroid maps to
(`correspond` already returns `t_tri`). The artist corrects boundaries with Mirai's normal face selection (click, box,
lasso, paint select) and „Zur Region“.

Storage options:

| Option | For | Against |
|---|---|---|
| `Mesh.face_regions` (polygroups) | Undo, inheritance, file for free | slot holds ZBrush polygroups on object 9; app enforces one group per face; mapping regions would erase them |
| a second, mapping-owned set of `FaceRegion` values (FaceIds) in the profile, inheritance via `regions.inherit` on load | no clash, reuses value type and rule | Undo through the mapping value's commands (§4.5) |
| per-vertex labels | simple | borders between vertices undefined; faces are what the artist selects |

**[R]** the second option. Regions do three jobs, each switchable:

1. **Correspondence constraint:** a Gollum vertex in region X may only match source triangles labelled X (or a
   neighbour label within a seam band). This is the structural fix for L4: upper lip cannot map to lower lip, lid
   cannot map to cheek.
2. **Gain** per region (0–150 %, `PROVISIONAL` range).
3. **Handling mode** per region: *transfer* (DT + anchors), *rig* (jaw/chin, lids later: articulation through the
   controls, residual only), *locked* (no motion), *follow* (no own motion, smooth fill, e.g. scalp edge).

### 6.1a Minimal correspondence groups for Phase 1 (revision 2) [M][R]

Influence ("how strongly") and correspondence constraints ("what may match what") are different things. The second one
is needed early; the first one can wait.

**Measured** with [`constraint_probe.py`](../../experiments/face_retargeting_spike/constraint_probe.py) (input:
MediaPipe canonical face, Head_09 object 9, the synthetic Stretched; container, Python 3.13, NumPy 2.5). Groups: upper /
lower lip, upper / lower lid per eye; source triangles labelled by the side of their centroid against MediaPipe's inner
lip loop / lid loop, Gollum vertices against his own lip line / lid margin (the spike's contours). 400 source
triangles and 756 Gollum vertices fall into a group.

| Case | dense vertex mismatches | triangle mismatches (what DT reads) | marker's group check | fit residual at the marker | Stretched change vs auto, plain / dense match restricted to compatible groups |
|---|---|---|---|---|---|
| automatic markers | 5 (all 0.27–0.77 r from a mouth / eye corner) | 0 | — | — | — |
| `stomion_up` (landmark 13, upper lip) dragged onto the lower lip | 7 | 3 | **upper → lower: caught** | 0.011 r | 0.054 / 0.054 r |
| `lid_up_R` (159) dragged onto the lower lid | 5 | 0 | **upper → lower: caught** | 0.027 r | 0.073 / 0.073 r |
| `mouth_R` dragged 0.3 r up | 5 | 1 | corner (no group) | 0.003 r | 0.087 / 0.088 r |

Reading:
- The automatic correspondence is already group-consistent where DT reads it (0 triangle mismatches); the 5 vertex
  mismatches sit at the corners, where "upper" and "lower" meet by definition.
- A **wrong marker** is the real danger, and the fit residual **does not reveal it** (0.011 / 0.027 r, below any useful
  threshold: the marker weight forces the fit onto it). The group check catches both cases with no false alarm on the
  automatic markers.
- Restricting the **dense** match to compatible groups changed nothing measurable (the error sits in the marker's own
  anchor, and the contours dominate the fit). So a dense restriction is not the Phase-1 fix; it stays a Phase-2 option
  with a seam band at the corners.
- On the synthetic Stretched the visible effect of a wrong marker is small (≤ 0.09 r) because the jaw rig opens the
  mouth; on a real take with lip motion it can be larger [H]. The check is cheap and binary, so it is worth having
  from the start.

**[R] Phase 1:** a fixed table of **semantic groups** per source scheme, assigned by the source (never by the artist):
`lip_upper`, `lip_lower`, `mouth_corner_R/L` (compatible with both lips), `lid_upper_R/L`, `lid_lower_R/L`,
`eye_corner_in/out_R/L` (compatible with both lids), `none` (brows, nose, cheeks, chin, …). The corners are explicit
entries, not a majority vote: by majority the inner mouth corner 78 came out "lower" [M]. Gollum's side is found
automatically from his lip line and lid margins (the spike's contours) and stored as **derived** data. Each
correspondence is validated on place, drag, re-propose and load: an anchor in the opposite group is shown ⚠ with the
reason („Oberlippen-Punkt liegt auf der Unterlippe“) and is **excluded from the fit until confirmed** (a confirm is an
Undo step; Manu may want a hard refusal instead, AD-051 decision). No region editor, no painting.

**Jaw (Phase 1):** not a group but an invariant: the whole rigid jaw is always removed from the source and given to
the jaw control (`jaw.remove`, spike §6.3), and no correspondence or setting can switch that off. When the head has a
morph driven by `jaw_open` (Head_14's `Jaw_Open`), the room shows it and offers the preview with and without it.

**Polygroups:** nothing of this touches `Mesh.face_regions`. The target-side groups are vertex labels in the derived
block; the Phase-2 regions are a separate, mapping-owned face set (§6.1).

### 6.2 Influence: where the mask acts [M][R]

Two ways to apply a regional strength were measured (`mapping_probe.py`, cheeks = 170 outer vertices within 0.9 r of
the cheek markers, Stretched residual) [M]:

| Gain | Method | realised gain | border jump p95 | interior p95 | flips | cost |
|---|---|---|---|---|---|---|
| 0.5 | post-scale, hard mask | 0.50 | **0.51** | 0.26 | 0 | 0.04 ms |
| 0.5 | post-scale, mask smoothed (5 steps) | 0.60 | 0.17 | 0.26 | 0 | 0.04 ms |
| 0.5 | in the solve (gradients blended to identity) | 0.66 | 0.16 | 0.25 | 0 | 43 ms + 0.2 s re-factorise |
| 0 | post-scale, hard mask | 0.00 | **0.96** | 0.26 | 2 | 0.04 ms |
| 0 | post-scale, smoothed | 0.19 | 0.24 | 0.26 | 0 | 0.04 ms |
| 0 | in the solve | 0.04 | 0.13 | 0.25 | 0 | 41 ms + 0.36 s (fixed rows change) |

Reading: a hard post-scale makes a visible seam (border jump 2–4× the interior); a **smoothed** post-scale is almost
as smooth as the in-solve version at a thousandth of the cost and is **independent of the algorithm** (it acts on the
rest-space residual whatever produced it). The in-solve version protects better at 0 (0.04 vs 0.19 leak) because the
Poisson solve redistributes the motion instead of fading it.

**[R]** influence = per-vertex scalar applied to the residual **after** the transfer and **before** the eye guard
(a scaled lid can otherwise cut into the eyeball along the chord). **Locked** = exact 0 inside, falloff only
**outside** the lock (so nothing leaks in); the in-solve variant stays an algorithm option for locked regions later.
The realised gain at 0.5 is 0.6 because the smoothing widens the band: the UI must show the **effective** mask
(heatmap), not the painted one.

### 6.3 Brush (phase 3) [R]

Reuse the Weight Room's footprint, stroke buffer, ray sampling, symmetry and heatmap (AD-041); Add / Subtract /
Replace / Smooth become `soft_target(old, goal, S)` on one scalar per vertex (no bone remainder rule). One History
entry per stroke through the mapping value's commands (§4.5; storage D-4). Heatmap colours: grey = 0 (protected), blue → red = 0 → 1, a
hatch or outline for *locked* and for *rig*-handled regions (jaw), so "this area moves through the jaw control, not
the morph" is visible.

### 6.4 Eyes, lids, mouth, jaw [R]

- **Jaw:** region *chin/jaw* is *rig* by default. The jaw split already removes the whole rigid jaw (spike §6.3), so
  no region setting can put the jaw into the morph twice. The editor shows the measured jaw value and the mapping
  (`--jaw-max-deg` as a field). A `Jaw_Open` driven corrective on the head (Head_14) is listed with a switch „mit
  Kiefer-Korrektur vergleichen“ (L11).
- **Lids:** *transfer* + eye guard now; *rig* via lid controls when O-4 is decided. Upper and lower lid are separate
  regions so the gain can differ.
- **Mouth bag, sockets:** not regions; they keep the low inner stiffness (0.02) and follow the lips.

---

## 7. Mapping profile structure [R] (revised in revision 2)

Principle: three blocks with different owners. **`intent`** is the artist's work and is never rewritten by an
algorithm. **`algorithm`** names the method and its parameters. **`derived`** is everything computed from the two plus
the target geometry; it carries the hash of exactly those inputs and is dropped and recomputed when they change.

### 7.1 Schema

```jsonc
{
  "schema": "mirai-face-mapping/1",                       // evolves the spike's mirai-face-retarget-profile/0
  "source": {
    "scheme": "mediapipe-face-mesh-468",
    "canonical_sha256": "…",                               // geometry metadata inside face_landmarker.task
    "groups_version": 1,                                   // the fixed semantic group table of this scheme (§6.1a)
    "requirements": { "neutral_frames_min": 15, "matrix": true }   // what a take must provide; no take data
  },
  "target": {
    "object_index": 17, "object_name": "Gollum_Kopf",       // position in the scene file's object list (AD-051 §8.1); runtime ObjectIds are never stored
    "topology_sha256": "…",                                // §7.2: sorted VertexIds + every face's vertex-id cycle
    "rest_sha256": "…",                                    // §7.2: rest positions of the cage, quantised to 1e-6
    "rig_sha256": "…",                                     // jaw open pose, lid controls, eye centres/radii used
    "eye_objects": ["Auge_Links", "Auge_Rechts"]
  },
  "intent": {                                              // ← the artist's work; Undo steps change only this
    "next_id": 31,
    "correspondences": [
      { "id": 7, "name": "Mundwinkel R",
        "source": { "kind": "landmark", "index": 78 },     // A; later C: {"kind": "surface", "corners": [[i, w] ×3]}
        "group": "mouth_corner_R",
        "kind": "point",
        "target": { "corners": [[1201, 0.62], [1202, 0.21], [1310, 0.17]], "rest": [-0.31, 0.12, 0.44] },
        "origin": "artist", "enabled": true, "confirmation": null, "rule": "mouth_corner" } ],   // confirmation = the exact pair it was given for (AD-051 §6.1)
    "global": { "strength": 1.0, "jaw_mapping": { "mode": "same_angle" } }
    // phase 2: "regions" (mapping-owned face sets), phase 3: "influence" (sparse per VertexId)
  },
  "algorithm": { "name": "hybrid", "version": 1,
                 "params": { "anchor_mu": 4.0, "coverage_near_r": 0.25, "coverage_far_r": 0.9,
                             "oval_band_r": 1.2, "inner_stiffness": 0.02 } },
  "derived": {                                             // ← may be dropped at any time
    "inputs_sha256": "…",                                  // hash(intent minus names, algorithm, target.*_sha256)
    "target_groups": "…",                                  // Gollum-side group labels (§6.1a)
    "fit": "…", "correspondence": "…"                      // optional cache
  }
}
```

Unknown keys are kept on save (a newer phase's blocks survive an older reader). A key whose meaning would change gets a
new name, never a new meaning. No take path, no frame, no performer neutral, no image is ever stored.

### 7.2 Fingerprints and their responsibilities

| Fingerprint | Covers | Answers |
|---|---|---|
| `topology_sha256` | the set of live VertexIds and each face's vertex-id cycle | "do the stored anchors still name real triangles?" |
| `rest_sha256` | rest positions of the base cage | "is the shape the derived data were fitted to still the same?" |
| `rig_sha256` | jaw open pose and curve, lid controls, eye centres and radii | "do the jaw split and the eye guard still see the same rig?" |
| `inputs_sha256` (in `derived`) | intent (without display names) + algorithm + the three above | "may this cache be reused?" |

### 7.3 Validation on load and on every return to the room

| Case | Anchors (intent) | Derived | Artist is told |
|---|---|---|---|
| everything equal | used as stored | reused | nothing |
| other object, or `object_name` differs and no matching topology | not applied | not used | refusal: „Profil gehört zu einem anderen Kopf“ |
| topology changed, an anchor's 3 VertexIds alive | kept (barycentric unchanged; `rest` re-evaluated); if the three no longer share a face (a split ran between them, the point may lift off a little, AD-042 §21) it is marked ? | **dropped** | „Topologie geändert – Zuordnung prüfen“ |
| topology changed, an anchor's ids dead | `resnap` from the stored `rest` to the nearest base-surface point, marked tracked ? (needs confirm) | **dropped** | count of tracked anchors; above 20 % of the enabled ones (`PROVISIONAL`) the profile opens read-only until „Alle prüfen“ |
| topology equal, rest geometry changed (sculpt, Move) | kept (same triangle, same barycentric); `rest` re-evaluated | **dropped** | „Form geändert – Neu anpassen nötig“ (red badge) |
| rig changed only | kept | jaw/eye parts of derived **dropped** | „Rig geändert – Neu anpassen nötig“ |
| algorithm version newer than the cache | kept | **dropped** | nothing beyond the badge |
| source canonical hash differs | kept | **dropped** | „Anderes MediaPipe-Modell – Neu anpassen nötig“ |

Never: reuse a derived cache whose `inputs_sha256` differs; move an anchor whose ids are alive; apply anything
silently to another object. A re-snapped anchor keeps `origin` but is not `confirmed` until the artist touches or
confirms it (the AD-042 „Nachgeführte bestätigen“ rule).

### 7.4 Reuse and upgrades

The profile is per character and reusable for every take and performer: a take brings its own neutral range. A new
algorithm version reads `intent` unchanged, finds `inputs_sha256` different and recomputes. Region modes, gains and
influence (later phases) act on the rest-space residual (§6.2), so they mean the same for any transfer method.

**Where it lives** is a Phase-1 decision (AD-051): a sidecar next to the scene or a section of the scene file. This
research task introduces neither.

---

## 8. Retargeting architecture recommendation

### 8.1 Comparison on the practical questions [M][L][H]

| Method | Keeps Gollum's anatomy | Artist can understand / correct | Different topologies | Respects borders | Fits morph targets | Stable over a sequence |
|---|---|---|---|---|---|---|
| Dense copy of offsets | no: human amounts, 93 flips [M] | yes, but errors are everywhere | via correspondence | no (shear at coverage edge [M]) | yes | linear in the source; noise passes 1:1 |
| RBF / TPS on landmarks | no: point pulls, pointed chin [M] | very (markers = handles) | yes, needs only markers | no (fields cross lips) | yes | linear; unstable if markers move a lot |
| MLS (moving least squares) | similar to RBF, more local [L] | yes | yes | no without masks | yes | — not measured |
| Deformation Transfer, local frame | **yes** (relative change) [M] | medium (gradients are abstract) | via correspondence | partly (coverage border fixed) | yes | linear in the source frame |
| Non-rigid registration per frame | depends | low | yes | partly | yes | heavy, jitter-prone [H] |
| **Hybrid** (DT + soft anchors + jaw rig + eye guard) | **yes**, brows 68–80 % of dense [M] | markers are the handles; regions/gains add the rest | yes | with region constraint (§6.1) | **yes** | linear except the jaw split (Kabsch per frame) |

### 8.2 Recommendation [R]

Keep the **hybrid** as the algorithm and put the editor in front of it with a stable contract:

```
         artist intent (profile)                    take (per performer)
   correspondences · regions · influence      neutral range · frames · matrices
                    │                                    │
                    ▼                                    ▼
   ┌─────────────── algorithm (versioned, replaceable) ───────────────┐
   │ 1 fit + correspondence (uses intent.correspondences, regions)    │
   │ 2 per frame: jaw (and later lid) articulation → control values   │
   │ 3 per frame: residual transfer (DT + anchors, region-constrained)│
   └───────────────────────────────┬──────────────────────────────────┘
                                   ▼
             4 influence × residual (algorithm-independent)  → 5 eye guard
                                   ▼
          rest-space residual (VECTOR morph or cache)  +  jaw / lid control values
```

What changes in the algorithm for the editor: markers become inputs (barycentric anchors, enable flags, extra
landmarks), the correspondence accepts the region constraint, and the influence is applied after the transfer.
Nothing else. Sequence stability: DT is linear in the frame for a fixed neutral, so temporal noise is the source's
noise; filter the **source** (e.g. a One-Euro filter on landmarks, offline) rather than the mapping [H].
Output stays an ordinary morph target (path A) or the offline cache (path B, needs its own AD; spike §10.2).

---

## 9. Integration points with existing Mirai systems

| Editor part | Reuse | New code (estimate) |
|---|---|---|
| Room frame, exclusive session, allows / refusals | Weight Room / Likeness room pattern (AD-027, `controllers/*_room.py`) | `controllers/face_map_room.py` + session |
| Marker place / drag / Esc | `likeness_points.ModelPoint`, `evaluate`, `resnap`; `pick_face`, `face_hit`; the marks tool's press/drag/release logic | a tool modelled on `likeness_marks_tool.py` (camera-view rule removed) |
| Marker / line / inset drawing | `GLPointOverlay`, `GLLineOverlay`, `gl_reference_lines` | item lists only |
| Source face | AD-050 canonical / frontal presentation, `media.face_mesh` | canonical loader (today in the spike) |
| Region display and assignment | face selection tools, `region_color`, `regions.inherit` | mapping-owned region set (§6.1) |
| Influence heatmap and brush | `weight_heatmap` → `GLSoftShadingOverlay.set_heat`; `weight_paint` footprint / stroke / `CageRays` | scalar write rule (`soft_target`) |
| Preview | morph mix as a temporary target, jaw slider value, A/B | preview target slot |
| Retarget computation | spike `register`, `transfer`, `jaw`, `features` (NumPy only) | **promotion** into `src/mirai/face_retarget/` (AD, Manu) |
| Persistence | view-section (AD-042) or sidecar (AD-050 §7) | profile reader/writer |
| Undo | History value commands (`RigCommand` / `AnimationCommand` pattern, §4.5) | `FaceMappingCommand` |
| Panel | AD-030 ImGui panel; a panel reads state and calls `Application` | one panel |

Not needed: a separate editor, a node system, new picking, new GL features, SciPy.

---

## 10. Performance considerations

| Step | Container [M] | Reference PC | Tier |
|---|---|---|---|
| markers / contours proposal | 3.2–4.3 s | 16.9 s measured (Head_14) | on open, once |
| full fit | 6.6–7.5 s | 30.5 s measured | „Neu anpassen“ |
| correspondence | 2.4–3.3 s | 9.5 s measured | „Neu anpassen“ |
| factorisation (plain + anchored) | 0.27 + 0.2–0.3 s | 2.4 s measured (plain) | „Neu anpassen“ |
| quick preview after a marker release | 0.21–0.28 s | ~1 s [H, ×4 as measured for the setup] | on release |
| hybrid per expression | 32–47 ms | ~0.15 s [H] | on preview change |
| influence (smoothed post-scale) | 0.04 ms | < 1 ms [H] | live while painting |
| marker drag (pick + `face_hit` + draw) | — | as the likeness model points [H] | live |

- Interactive: drawing, picking, dragging, influence and switching expressions. Offline-ish: „Neu anpassen“ in one
  worker thread, the last result visible, progress and cancel; measured: a 60 Hz main thread keeps p95 ≤ 26 ms per tick
  during the build (AD-051 §9.1, `worker_probe.py`) [M].
- Memory: two dense inverses of the free block; 1879 rows on Head_09 = 28 MB each; Head_14 is ~26 % larger
  (~45 MB each [H]). Fine on 8 GB. A much denser head needs a sparse factorisation (spike §9.2).
- GPU: points, lines and one heatmap; all within the existing GL 3.3 overlays. No new GPU feature.
- NumPy only; the pinned 2.2.6 on the reference PC ran the spike (spike §7.5).

---

## 11. Risks and unresolved decisions

### 11.1 Risks

- **Promotion:** the editor needs Mirai's picking and viewport (a Lab may not rebuild them, AGENTS.md §7), so the
  retarget maths must move into `src/`. That is a promotion of experiment code (M3) and needs an AD.
- The proposal rules are tuned on one head; on Head_14 more markers may come out ⚠ or ✖ (L2). The editor makes that
  visible instead of silent, which is the point.
- Regions add a second set of face groups beside the modelling polygroups; the UI must not confuse them.
- The quick preview is an approximation (≤ 0.06 r here); the artist must see when „Neu anpassen“ is pending.
- Barycentric anchors need a small change to the anchored solve (3 weighted rows instead of 1).
- All numbers are synthetic and from Head_09; Manu's real expressions may move more (spike §11.2).

### 11.2 Validation plan (task §8)

| Criterion | How it is checked | Who |
|---|---|---|
| Neutral preservation | identity source → max Δ (today 1.6·10⁻¹³ r); with influence and quick preview the same | test |
| Landmark accuracy | marker residual after the full fit (today rms 0.004 r) and the ⚠ rule | test + editor |
| Lids / eye surround | eye clearance 0 at 100 % (guard); lid look | test + Manu |
| Lips, mouth corners | flips and new intersections vs rest (rest has 128 crossings); look | test + Manu |
| Jaw without double | menton drop vs rig alone (spike §6.3); Jaw_Open comparison on Head_14 | test + Manu |
| Cheeks, forehead | feature change vs dense (brows 68–80 %); gains | test + Manu |
| Smooth region transitions | border jump p95 ≤ interior p95 (§6.2) | test |
| Stability over frames | per-frame residual on a take with a fixed profile; jitter vs source noise | test (needs a take) |
| Gollum's topology and proportions | same VertexIds, morph on the head object only, proportion ratios | test |

### 11.3 Offene Entscheidungen für Manu (Deutsch, Revision 2)

Für Stufe 1 gesammelt mit Empfehlung in [AD-051 §13](../architecture/AD-051-FACE-MAPPING-PHASE1.md#13-decisions-required-from-manu):
Übernahme der Rechnung nach `src/` (A-1, früher D-1), Ort des Profils (A-2, früher D-2), Strg+Z (A-3, früher D-3,
Empfehlung: ja, wie bei Rig und Animation), Strenge der Lippen-/Lid-Prüfung (A-4), Ziehen nur in „Neutral“ (A-5). Später: **D-4** Einfluss-Werte (Stufe 3), eigene
Quellpunkte C (Stufe 2). Weiter offen aus dem Spike: **O-1** welche Szene, **O-3** wie viel Bewegung Gollum
übernimmt, **O-4** Lider über die Lid-Regler, **O-5** Kiefer gleicher Winkel oder gleiche Öffnung.

---

## 12. Phased implementation roadmap (revision 2)

| Phase | Content | Mirai change | Decision needed |
|---|---|---|---|
| 0 (spike, optional) | the spike reads a profile (`--profile`): enabled flags, barycentric anchors, extra landmarks, group check, fingerprints | none (experiment) | — |
| **1 smallest coherent editor** ([AD-051](../architecture/AD-051-FACE-MAPPING-PHASE1.md)) | room „Gesicht zuordnen“ in Neutral; A + B correspondences: select, drag, disable / enable, add (landmark on the inset → anchor on Gollum), remove, „Neu vorschlagen“ (artist wins); semantic group check (lips, corners, lids) with ⚠ and exclusion until confirmed; jaw invariant; inset + selected line; quick preview on release, „Neu anpassen“, badges; Neutral / Compressed / Stretched with A/B; Undo / Redo per action; profile save / load with the §7.3 validation | `src/mirai/face_retarget/` (promoted hybrid) + room + tool + panel + preview stage | AD-051 §13 |
| 2 regions + C | regions proposed from MediaPipe labels; boundary correction with face selection; modes (transfer / rig / locked / follow) and per-region gain; dense match restricted with a corner seam band; custom source points (C) | profile regions | O-3 |
| 3 influence brush | scalar influence painting (Weight Room brush), effective-mask heatmap, locks with outward falloff | brush write rule | D-4 |
| 4 refinement | contour editing; lids via lid controls (O-4); takes as preview source; bake a set of expressions | lid split | O-4 |
| 5 performances | offline cache playback (spike §10.2) | own AD | O-6 |

### Final assessment (revision 2) [R]

1. **Is the Phase-1 scope enough for genuine control?** Yes, once it includes what revision 2 adds: the artist chooses
   *which* source landmark drives *which* point of Gollum (A + B, any of the 468), can switch any pair off, his work is
   never overwritten by a re-proposal, every step is undoable, and an anatomically wrong pair is flagged instead of
   silently fitted. Strength per region (O-3) is the one control it still lacks; that is Phase 2.
2. **Essential anatomical constraints from the start:** upper vs lower lip with explicit mouth corners, upper vs lower
   lid per eye with explicit eye corners, checked per correspondence; and the jaw invariant (the rigid jaw always goes
   to the rig). Measured: the group check catches a wrong-lip or wrong-lid marker that the fit residual hides. A
   dense-match restriction is not needed in Phase 1.
3. **Custom source points (C):** deferred to Phase 2. The nearest of the 468 landmarks is at most ~0.4 cm (~0.17 r)
   away, and A + B already let the artist place its target freely. The profile's `source` union holds C from day one.
4. **Undo / Redo:** feasible without bending the architecture: one immutable mapping value, one before/after command
   per action (the `RigCommand` / `AnimationCommand` pattern), pushed with the selection mirror, refused only during a
   held drag. Esc cancels a drag without a step; a full re-fit is not a step.
5. **Smallest coherent first implementation:** [AD-051](../architecture/AD-051-FACE-MAPPING-PHASE1.md) — the room,
   the correspondence list with A + B, the group check, the quick / full preview tiers, Undo, and a validated profile;
   the hybrid maths promoted unchanged into `src/mirai/face_retarget/` with the three small extensions it needs
   (barycentric anchors, enable flags, group check).

## References

- Spike report and code: [FACE_DEFORMATION_RETARGETING_MEDIAPIPE_TO_GOLLUM.md](FACE_DEFORMATION_RETARGETING_MEDIAPIPE_TO_GOLLUM.md),
  [`experiments/face_retargeting_spike/`](../../experiments/face_retargeting_spike/README.md); probe
  [`mapping_probe.py`](../../experiments/face_retargeting_spike/mapping_probe.py) (`python
  experiments/face_retargeting_spike/mapping_probe.py`, ~1 min, prints only).
- Sumner & Popović, *Deformation Transfer for Triangle Meshes*, SIGGRAPH 2004.
- Amberg, Romdhani & Vetter, *Optimal Step Nonrigid ICP Algorithms for Surface Registration*, CVPR 2007.
- Schaefer, McPhail & Warren, *Image Deformation Using Moving Least Squares*, SIGGRAPH 2006.
- MediaPipe Face Landmarker (canonical face model, face mesh connection sets):
  https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker
