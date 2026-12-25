# AD-051 — Face Mapping, Phase 1: artist-controlled MediaPipe → Gollum correspondence

**Status:** **IMPLEMENTED — Phase 1 built 2026-12-20** on branch `claude/project-thread-me3zls` (no PR, house rule)
after Manu approved A-1…A-6 as recommended (2026-12-20: „APPROVED – Implement AD-051 Face Mapping Phase 1“). What was
built, measured and where it deviates: **§17**. **Open:** Manu's Praxistest §14 and the reference-PC rows of §10 (both on
his PC with Head_14; nothing here is Artist-validated). Every look, text and threshold stays `PROVISIONAL` until then.
**Mode (M5):** Type C architecture gate. After approval: one Production package up to the Definition of Done (§15).
**Baseline:** `main` @ `b96c3d5`.
**Asked by:** Manu, 2026-12-20 (follow-up „Refine Face Mapping Design and Prepare Phase-1 Architecture Decision“).
**Preflight (2026-12-20, Manu's „AD-051 – Final Preflight Clarification“):** §8 sidecar lifecycle with ObjectId
remapping, §9.1 background build, §5 inset, §6.1 semantic confirmation, §6.2 jaw preview, tests §12 — see §0.
**References (binding):** [FACE_MAPPING_EDITOR_DESIGN.md](../research/FACE_MAPPING_EDITOR_DESIGN.md) rev. 2 (the
design and its measurements) · [FACE_DEFORMATION_RETARGETING_MEDIAPIPE_TO_GOLLUM.md](../research/FACE_DEFORMATION_RETARGETING_MEDIAPIPE_TO_GOLLUM.md)
(the hybrid and its measurements) · [AD-042 §20–§21](AD-042-LIKENESS-CAMERA-M1.md) (marks tool, `ModelPoint`) ·
[AD-041](AD-041-WEIGHT-PAINTING.md) §4 (room pattern) · [AD-027](AD-027-INTERACTION-LAYER-SESSION-SLOT.md) (session
slot) · [AD-025](AD-025-TOPOLOGY-PROVENANCE-AND-POINT-LAYERS.md) (IDs never reused, morph targets) ·
[AD-028](AD-028-SKELETON-AND-SKINNING.md) §5.1 (morph first, then skin) · [AD-044](AD-044-JAW-CONTROL.md) ·
[AD-045](AD-045-CORRECTIVES-SHAPED-IN-THE-POSE.md) (drivers) · [AD-050](AD-050-FACE-MESH-REFERENCE.md) (the
`.facemesh.npz` in the app) · [AD-REGIONS-01](AD-REGIONS-01-FACE-REGIONS-STORAGE.md) (not used, §6.2) ·
[REFERENCE_HARDWARE](REFERENCE_HARDWARE.md).
**Tags:** [V] verified at the baseline · [M] measured in the cloud container (Linux, Python 3.13, NumPy 2.5) ·
[RP] measured on the reference PC · [H] estimate · **A-** Artist decision · **E-** Engineering decision (set here).

---

## Kurzfassung für Manu (Deutsch)

**Stand 20.12.: Stufe 1 ist gebaut** (§17), nach deiner Freigabe A-1 … A-6. Du findest den Raum im SPACE-Menü unter
„Gesicht zuordnen…“ (keine Taste). Im Container gemessen: erster Vorschlag plus Rechnung 15–20 s, Schnellvorschau
0,2 s, Wiederöffnen 0,04 s. Auf deinem PC ist noch nichts gemessen und nichts von dir geprüft: der Praxistest (§14)
und die Zeiten auf deinem PC (§17.6) sind offen.

**Was Stufe 1 kann:** Ein Raum **„Gesicht zuordnen“** für Gollums Kopf. Er öffnet in **Neutral**. Gollum steht im
Viewport, daneben klein MediaPipes Standardgesicht. Die Liste zeigt jede **Zuordnung**: welcher MediaPipe-Punkt
welchen Punkt auf Gollum bewegt. Du kannst

- einen Ankerpunkt auf Gollum über die Haut **ziehen** (ein Strg+Z pro fertigem Ziehen, Esc bricht ab),
- eine Zuordnung **abschalten** und wieder einschalten,
- eine **neue Zuordnung** anlegen: einen der 468 MediaPipe-Punkte im kleinen Gesicht anklicken, dann die Stelle auf
  Gollum,
- **„Neu vorschlagen“** drücken. Das ändert nur die automatischen Punkte, deine nie,
- **Neutral, Compressed und Stretched** ansehen, mit Vorher/Nachher. Beim Loslassen kommt eine schnelle Vorschau
  (bei dir ~1 s, geschätzt), mit **„Neu anpassen“** die vollständige Rechnung (~40–50 s, geschätzt),
- alles als **Zuordnungsprofil** speichern und wieder laden. Mirai prüft dabei, ob es noch zu Gollums Netz passt.

**Schutz von Anfang an:** Ein Oberlippen-Punkt auf der Unterlippe oder ein Oberlid-Punkt auf dem Unterlid wird
**gelb markiert** und nicht mitgerechnet, bis du ihn bestätigst. Gemessen: Ohne diese Prüfung fällt so ein Fehler
nicht auf. Der Kiefer geht immer über Gollums Kiefer-Regler, nie zusätzlich in den Morph. Deine ZBrush-Polygruppen
bleiben unberührt.

**Vorabprüfung (20.12.):** Das Profil liegt als `.facemap.json` neben der Szene und findet den Kopf über seine
Position in der Objektliste der Szene, nicht über die Objektnummer. Die wird beim Laden nämlich neu vergeben.
„Neu anpassen“ rechnet im Hintergrund. Gemessen bleibt die Ansicht dabei flüssig, und Abbrechen ist möglich. Eine
Bestätigung gilt nur für genau dieses Paar: Wird der Punkt verschoben, ist sie weg. Die Kiefer-Korrektur `Jaw_Open`
ist in der Vorschau standardmäßig an, abschaltbar.

**Was du entscheiden musst** (§13): ob die Rechnung dafür nach Mirai wandert, wo das Profil liegt, ob Strg+Z rein
soll (Empfehlung: ja), wie streng die Lippen-/Lid-Prüfung ist und ob die Kiefer-Korrektur in der Vorschau
standardmäßig an ist. Für jede Frage gibt es eine Empfehlung.

---

## 0. Preflight log (2026-12-20)

| Point | Finding at the baseline [V] | Clarified in |
|---|---|---|
| Sidecar and ObjectIds | `scene_objects.replace_scene` gives every loaded object a **new** ObjectId in the file's order; a stored ObjectId therefore never matches after a load. The existing precedent for references from outside the objects is the **position in the file's object list** (`view_state._capture_morph`, AD-042 §21.8 model points); `Scene.animation` is remapped with `replace_scene`'s internal `new_ids`. One `save_scene_file(path)` serves Save and Save As. AD-050 §7's sidecar is a proposal only: there is no sidecar subsystem. | §8 |
| Background work | no job framework in `src/`; `concurrent.futures.ThreadPoolExecutor` is used once (`paint/uv_transfer._parallel`), rooms already get a per-frame `frame()` tick from `Application.update_viewport` (Paint / Weight Room). Measured: the full build in one worker thread keeps a 60 Hz main thread at p95 17–26 ms per tick (§9.1). | §9.1 |
| Inset, confirmation, jaw | inset crowding measured (§5); the confirmation is now bound to the exact pair (§6.1); the `Jaw_Open` driver path (`morph_drivers`, slider-driven, view-state overlay) defines the preview toggle (§6.2) | §5, §6 |
| Tests | added for every point; Head_14 checks are **manual** (the scene is on Manu's PC only) | §12 |

---

## 1. What exists, what was tried, what was rejected (M1)

- **Exists [V]:** the hybrid retargeting spike (`experiments/face_retargeting_spike/`, measured, Manu ran it on Head_14
  2026-12-19/20); `ModelPoint` + marks tool (AD-042 §21: triangle + barycentric anchors, drag on the shown surface,
  resnap, tracked); the Weight Room's room pattern (AD-041); `pick_face` / `face_hit`; GL point / line overlays; the
  face mesh reference in the app (AD-050, reads `.facemesh.npz` with matrices); the History's value-command pattern
  (`RigCommand`, `AnimationCommand`); the H7 surface chain (morph → skin → SubD).
- **Tried and measured [M]:** marker edit → quick vs full update (design §5.3); influence after vs inside the solve
  (§6.2); anatomical group check vs dense restriction (§6.1a).
- **Rejected:** a separate editor or Lab (a Lab may not rebuild picking, AGENTS.md §7); mapping regions in
  `Mesh.face_regions` (holds the ZBrush polygroups, design §1.3); vertex-only anchors (too coarse, design §5.2); a warm
  re-fit as the full update (0.10–0.16 r off, design §5.3); restricting the dense match in Phase 1 (no measured
  benefit, design §6.1a); a second history system.

## 2. Decision proposed (one screen)

1. **A room „Gesicht zuordnen“** (the Weight Room pattern) with one exclusive session, authoring in **Neutral**, a
   quick and a full preview tier, and A + B correspondences (existing landmark → target anchor). **E-1**
2. **One immutable `FaceMapping` value** (the profile's intent) owned by the room's document; every artist action is
   one `FaceMappingCommand(before, after)` on the app's History. **E-2** (needs **A-3**)
3. **Semantic correspondence groups** fixed per source scheme (lips, mouth corners, lids, eye corners) and checked per
   correspondence; a violating pair is ⚠ and excluded until confirmed. **E-3** (strictness **A-4**)
4. **The hybrid maths promoted unchanged** into `src/mirai/face_retarget/` (NumPy only), with three extensions:
   barycentric target anchors, enable flags, the group check. **E-4** (needs **A-1**)
5. **Preview without touching the scene:** a temporary H7 stage (rest + residual), posed by the existing skin stage
   with a temporary jaw value. No layer written, no slider saved. **E-5**
6. **A profile `mirai-face-mapping/1`** with `intent` / `algorithm` / `derived` and the validation of design §7.3.
   Where it lives: **A-2**.

## 3. Boundaries

```
 src/mirai/face_mapping.py            pure, no GL, no NumPy-heavy code
   FaceMapping (frozen) ─ Correspondence ─ SourceRef (landmark | surface*) ─ TargetAnchor
   GROUPS (scheme table) · validate(mapping, mesh, rig) · fingerprints · to_dict / from_dict
            ▲  reads / writes                     │ intent only
            │                                     ▼
 src/mirai/controllers/face_map_room.py   ◄── services (pick_face, face_hit, query_mesh, history, status)
   FaceMapRoom: open / close (display state saved + restored), document, Undo pushes, preview orchestration
   FaceMapSession (slot, exclusive): press / drag / release / Esc on anchors, inset picks
   FaceMapPreviewStage (H7 stage between morph and skin): rest + residual, never writes the mesh
            │  calls with (intent, target arrays, source shapes)
            ▼
 src/mirai/face_retarget/              NumPy only; imports nothing from mirai.controllers / viewport / gui
   proposer (features) · register (fit, correspond) · transfer (DT + anchors, eye guard) · jaw · source
   (unproject, align, neutral averaging) · canonical (468 points + 852 triangles, vendored asset)
   Retargeter(target, intent, algorithm) -> derived ;  .quick(edit) ;  .frame(neutral, shape) -> (residual, jaw)
            ▲
 src/gui/ panel section  — reads the room's state, calls Application; holds no document state
```

Rules: the editor never computes geometry itself; the algorithm never sees the UI or the scene, only arrays and the
intent; the profile is the only thing that crosses a session. `*` `SourceRef.surface` (concept C) is parsed and kept
but refused by the Phase-1 algorithm with a clear message (design §5.0).

## 4. Data model (E-2)

```
FaceMapping (frozen):  scheme, groups_version, object_id (runtime ObjectId; never written to a file, §8),
                       correspondences: tuple[Correspondence, ...], next_id,
                       global: (strength 0..1.5, jaw_mapping), unknown: dict (kept verbatim)
Correspondence (frozen): id, name, source: SourceRef, group, kind (point | contour_end),
                         target: TargetAnchor | None, origin (auto | artist), enabled,
                         confirmation: PairKey | None, rule
PairKey (frozen):        (source, target.corners) at the moment of the confirmation   # §6.1
TargetAnchor (frozen):   corners ((VertexId, w) × 3), rest (x, y, z)        # = ModelPoint's data
```

Invariants (tested): ids unique and never reused within a profile (`next_id` only grows); weights finite, ≥ 0, sum 1;
names unique; L/R pairs by suffix (`likeness_marks.pair_of` rule); `origin = auto` entries only from the proposer;
`target is None` only for a "missing" proposal; `confirmation` is either None or equal to the entry's current
`(source, target.corners)` — every constructor that changes source or target drops it (§6.1). The value is replaced,
never mutated.

## 5. Interaction (E-1)

- **Open:** SPACE row / head object panel „Gesicht zuordnen…“ (no key until „Taste passt“). Refused while a morph target
  is edited (the `model_refusal` rule), without two eye objects, or without a jaw control (status line says which).
  On open: pose rest, the head's morph mix not shown, jaw and lids at rest; the previous display state is restored on
  close.
- **Session** (owner `"face_map"`, exclusive): plain LMB press near an anchor (`PICK_PX`) takes it; drag slides on the
  shown surface (`pick_face` + `face_hit`); release commits one History step; Esc during a drag restores the press
  value without a step; Esc idle closes the room.
- **Inset** (the canonical face, drawn in the main view's orientation, a fixed corner of the viewport, ~260 px tall
  `PROVISIONAL`): measured crowding of the 468 projected landmarks at 260 px: nearest neighbour median 6.2 px, half of
  them closer than 6 px; at 4× zoom the median is 25 px and 6 % are closer than 6 px [M]. So: wheel over the inset zooms
  it 1–6× about the cursor, MMB-drag over it pans, „F“ over it frames the selected landmark, double-click resets. A
  press picks the **nearest** projected landmark (deterministic, never "nothing" inside the face); hover shows a small
  label „78 · Mundwinkel innen R · mouth_corner_R“ (index · name where the scheme has one · group) and highlights the
  landmark's anchor on Gollum (and its line) when it has a correspondence. Selecting a list row or an anchor on Gollum
  highlights the landmark on the inset and scrolls it into view. Nothing else: no editing on the inset in Phase 1. Alt+LMB orbit / pan and the wheel stay; Undo / Redo allowed except during a held drag; display, view,
  SubD and symmetry keys allowed; everything else refused silently (the Weight Room's `allows`).
- **Symmetry:** with the head's symmetry on, a drag on `… R` moves its `… L` partner mirrored in the same step.
- **Preview:** selector Neutral / Compressed / Stretched (+ the synthetic set). Compressed / Stretched come from the
  loaded AD-050 face mesh (frame numbers, neutral as a frame range averaged, design §5.1 of the spike report); these
  numbers are **session state, not in the profile**. While a non-neutral preview is shown, anchors are drawn hollow at
  their displayed position and take no press; a press switches to Neutral (**A-5**).
- **Look:** design §4.4 (shapes: dot = source, square = anchor, line = correspondence; colours: auto / artist /
  disabled / ⚠ / ?; badges: schnell / vollständig / Neu anpassen nötig).

## 6. Correspondence groups and validation (E-3)

1. **Table** (per scheme, `groups_version 1`): `lip_upper`, `lip_lower`, `mouth_corner_R/L` (compatible with both
   lips), `lid_upper_R/L`, `lid_lower_R/L`, `eye_corner_in_R/L`, `eye_corner_out_R/L` (compatible with both lids of
   that eye), `none`. Landmark membership is an explicit list derived once from MediaPipe's inner lip and lid loops and
   checked in by a test against the canonical topology; corners are listed explicitly (by majority vote the inner mouth
   corner 78 came out "lower" [M]).
2. **Target side:** Gollum's upper / lower lip and lid areas from his lip line and lid margins (the proposer's
   contours), stored as derived.
3. **Check** on place, drag release, re-propose, Undo / Redo and load: an anchor in the opposite group → ⚠ with the
   reason, excluded from fit and anchors until confirmed (one Undo step, §6.1). Measured: both wrong-group markers
   tried were caught, no false alarm on the automatic ones, while their fit residual (0.011 / 0.027 r) gave no signal
   [M, design §6.1a].
4. **Jaw invariant:** the rigid jaw is always removed from the source and given to the jaw control; no setting
   disables it (details and the preview toggle §6.2).
5. **Polygroups:** `Mesh.face_regions` is neither read nor written.

### 6.1 Semantic confirmation is bound to the exact pair

A confirmation stores the `PairKey` = (source, target corners) it was given for. The entry counts as confirmed only
while that key equals the entry's current source and target **exactly**. Any change of the source landmark, a drag,
a re-place, „Vorschlag übernehmen“, a re-snap after a topology change, or a re-proposal of an automatic entry
produces a new entry value without the confirmation; if the new pair is still in the opposite group, it is ⚠ again
and needs a new explicit confirmation. A move that brings the anchor back into a compatible group needs none. Undo
restores the old value, confirmation included (it is part of the value). A confirmation of the left entry never
carries over to the mirrored right entry.

### 6.2 Jaw preview and the `Jaw_Open` corrective

What exists [V]: a morph target with an AD-045 `jaw_open` driver (Head_14's `Jaw_Open`) gets its weight from the
jaw **slider** value (`morph_drivers.driven_weight`, a view-state overlay in `MorphSurfaceProvider.driven`, re-derived
by `MorphController.update_driven`), never saved.

The three contributions in the preview, each applied once:

| Contribution | Where | Applied by |
|---|---|---|
| rigid jaw rotation / translation | jaw bone `Kiefer` | the skin stage, from the temporary jaw value of the preview (the measured fraction) |
| Gollum's own soft tissue for an open jaw | the `Jaw_Open` corrective | the morph stage, driven by that same slider value |
| the performer's remaining expression | the residual | the preview stage, in rest space before the skin |

The residual never contains the rigid jaw (it is removed from the source before the transfer, §6 item 4), so the
**rotation** can't be applied twice. What can overlap is soft tissue: the residual carries the performer's lips and
chin around the open mouth, the corrective adds Gollum's sculpted version. That is a look question, hence the toggle:

- **„Kiefer-Korrektur mitzeigen“, default ON:** the driven corrective works exactly as it will in a scene animation
  (the truthful preview).
- **OFF:** the room holds that driven weight at 0 % for the preview only (a temporary override of the derived
  overlay, restored on close, never saved, no History step). Shown only when the head has a target with a `jaw_open`
  driver; the row names it („Jaw_Open folgt dem Kiefer“).
- In Neutral the jaw is at 0, so the corrective is at 0 either way.

## 7. Undo / Redo (E-2, needs A-3)

| Action | Steps |
|---|---|
| drag (press → release) | 1, on release; nothing during the drag |
| Esc during a drag | 0 (press value restored) |
| place a new anchor, add a correspondence | 1 |
| disable, enable, remove | 1 each |
| move an automatic proposal (becomes artist) | 1 (the drag) |
| „Neu vorschlagen“ one / all | 1 (artist entries untouched) |
| „Vorschlag übernehmen“ on an artist entry, „Gruppe bestätigen“ | 1 each |
| „Neu anpassen“, quick preview, preview choice, A/B, „Speichern“ | 0 |

Mechanics: `FaceMappingCommand(document, before, after, description)` sets the document's value; pushed with
`services.history.push` + `services.record_selection_history(before_selection, mesh_step=False)` (the
`AnimationController._push` sequence [V]); the room's `after_history` re-validates and refreshes the quick preview.
The document is released with the scene (History is replaced then too, `application.py:3163` [V]). An undone mapping
step while the room is closed just changes the value the room shows next time. Without A-3 = yes, the fallback is the
AD-042 E2 behaviour (no Undo, Esc only).

## 8. Profile and persistence (A-2): sidecar lifecycle

Schema and validation: design §7.1–§7.3 (binding for this AD). The profile never contains a take path, frame numbers,
performer data or images. Recommended placement: a **sidecar** next to the scene file. There is no sidecar subsystem to
reuse (AD-050 §7 is a proposal), so Phase 1 builds the minimal one below, following what `save_scene_file` already does
for paint layers and likeness photos (files beside the scene, written in the same save).
[AD-053 §5.3](AD-053-PERFORMANCE-CAPTURE-PERFORMER-CHARACTER-SETS.md#53-character-set-a-block-in-the-face-mapping-sidecar-scenefacemapjson-mirai-face-mapping1-so-4) (2026-12-25, PROPOSED) adds a `character_set` block that stores a performer profile's content hash (no performer data); the sentence above is amended when it is built.

### 8.1 Identity of the target object

- **In the file:** `target.object_index` = the head's position in the scene file's `objects` list written by the
  **same** save, plus `target.object_name` and `target.topology_sha256` as checks. Precedent [V]: the morph sliders
  (`view_state._capture_morph`) and the likeness model points (AD-042 §21.8) reference objects the same way;
  `likeness_files.prepare_save(…, object_order=list(document.objects))` is the save-side call to copy.
- **At runtime:** `FaceMapping.object_id` is the session's ObjectId. After a load it is found as
  `list(scene.objects)[object_index]`: `replace_scene` adds the loaded objects in the file's order and removes the old
  ones, so that list is the file's order (the assumption `_apply_morph` relies on [V]).
- **Duplicate names** don't matter for the lookup (the index decides). The name is only a check: index → object with a
  different name *or* a different topology fingerprint → not applied (§8.3). No search by name, no guess.
- **Why not `replace_scene`'s `new_ids`:** it is internal and only `Scene.animation` uses it; the index needs no change
  to `scene_objects.py`. (If Manu prefers the id map, `replace_scene` would return it: a small change, not needed.)

### 8.2 Lifecycle

| Moment | What happens |
|---|---|
| **scene load** (`Application.load_scene`, after `replace_scene` and after `view_state.apply`, i.e. after the History is replaced) | read `<stem>.facemap.json` if present; parse; resolve the index → ObjectId; run the §7.3 checks that need no maths (object, topology, rest, rig fingerprints). Result: a `FaceMapDocument` with the value and a load state (`ok`, `review`, `refused`). No derived data are computed here; that happens when the room opens. |
| **room open** | uses the document; builds derived data in the background (§9.1) unless a valid cache is in memory |
| **edit** | the document's value changes through History commands (§7); the document is `dirty` |
| **Save** (`save_scene_file(path)`, Strg+S and Save As are the same function) | after the scene file is written (its tmp + `os.replace`), write `<stem>.facemap.json` the same way (tmp + replace) with `object_index` from `list(document.objects)`, the fingerprints of the saved mesh, and the intent. On Save As the sidecar goes next to the **new** path; the old sidecar is left as it is (Mirai deletes no file on save, the existing rule). `dirty` clears. |
| **scene replaced / new scene** | the document, its worker (§9.1) and its derived data are released, like the face mesh reference (AD-050 §5) |

### 8.3 Missing, invalid, outdated, orphaned

| Case | Behaviour |
|---|---|
| no sidecar | no mapping; the room offers „Vorschlag erstellen“ |
| unreadable / wrong schema / malformed | not applied; status „Zuordnung: Datei nicht lesbar“; the file is **kept as it is** and not overwritten by a later save unless the artist creates a new mapping (then the old file is first renamed to `<stem>.facemap.unreadable.json`, the only rename) |
| `object_index` out of range, or name / topology does not match and §7.3 gives no resolution | load state `refused`: the raw document is kept in memory **unchanged** and written back unchanged on save (the artist's work is never dropped by a load); the room offers „Zuordnung für dieses Objekt neu anlegen“ |
| topology changed with ids alive / dead, rest or rig changed | the §7.3 rows (review state, re-snap with ?, derived dropped, badges) |
| the head object deleted during the session | the room is refused; on save the document is written with its **last resolved** `object_index`, name and fingerprints unchanged, so reopening the old file still finds it; status „Zuordnung: Kopf fehlt – unverändert gespeichert“ |
| scene saved for the first time (no path yet) | the sidecar is written with that first save |

**Alternative (A-2):** a scene section `view.face_mapping` (the model points' placement): one file and the same index
rule, but a scene-format change and the profile is not a separate file. **Recommendation:** sidecar.

## 9. Algorithm contract and promotion (E-4, needs A-1)

Promoted from `experiments/face_retargeting_spike/` to `src/mirai/face_retarget/`, **behaviour unchanged**:
`geometry`, `register`, `transfer`, `jaw`, the proposer part of `features`, the source part of `mediapipe_face`
(`unproject`, `calibrate_depth`, `align_to`, `similarity`, `boundary_loops`). Not promoted: figures, metrics, studies,
synthetic capture (stays in the spike; the synthetic expressions are promoted as a preview source only). The
canonical face (468 points + 852 triangles) becomes a vendored data asset with its source hash and MediaPipe's
Apache-2.0 notice (**E-6**; today it is read from the git-ignored `face_landmarker.task`). The spike keeps working and
becomes the equivalence oracle (§12).

Extensions (the only behaviour changes, each tested):
1. barycentric target anchors in the fit's marker term and the anchored solve (3 weighted rows instead of 1);
2. `enabled = false` and group-violating entries leave both;
3. extra correspondences (any landmark) enter `marker_pairs` like the 29 markers.

API: `Retargeter.build(target_arrays, intent, algorithm, cancelled) -> Derived` (full: fit, correspond, factorise);
`Retargeter.quick(derived, intent) -> Derived'` (anchor-only); `Retargeter.frame(derived, neutral, shape) ->
(residual (n, 3) rest space, jaw_fraction)`. All inputs are arrays; `Derived.inputs_sha256` per design §7.2.

### 9.1 Background build (E-7)

- **What runs where.** The full build (proposer on open, fit, correspondence, factorisation) runs in **one worker
  thread** owned by the room: a `concurrent.futures.ThreadPoolExecutor(max_workers=1)` (stdlib, already used in
  `paint/uv_transfer`); no job framework. The quick preview (0.21–0.28 s container [M], ~1 s estimated on the
  reference PC) and one preview frame (32–47 ms [M]) stay **synchronous** on the main thread.
- **Snapshot in, snapshot out.** On start the room copies an immutable `BuildInput`: the base cage as arrays
  (positions in VertexId order, faces, the triangulation), the eye centres / radii, the jaw open pose and skin weights
  as arrays, the canonical face, the intent value, the algorithm block, and the input hash. The worker imports nothing
  from `mirai.controllers`, `viewport`, `gui`, `core.Mesh` or `Scene` (import-boundary test) and returns a `Derived`
  carrying the hash it was built from.
- **Cancellation.** A `threading.Event` checked between the stages (proposer, fit per stiffness step, correspondence per
  chunk, each factorisation); a cancelled build returns nothing. NumPy's single big calls (a dense inverse, ~0.2–0.5 s
  [M]) are not interruptible; that is the cancellation latency.
- **Apply on the main thread only.** The room's `frame()` tick (the Paint / Weight Room hook) polls the future; when it
  is done, the result is applied only if its input hash equals the hash of the **current** intent, algorithm and
  topology / rest / rig fingerprints. Otherwise it is dropped and, if the room is still open, a new build is started
  from the current state (at most one running, one pending: the latest).
- **Lifecycle.** Closing the room, replacing the scene, deleting the head or a topology change cancels the running
  build and drops the pending one. While a build runs the panel shows its stage and „Abbrechen“; the last valid result
  stays shown with the „Neu anpassen nötig“ badge.
- **Measured** ([`worker_probe.py`](../../experiments/face_retargeting_spike/worker_probe.py), container, 4 cores,
  Head_09): build alone 12.8–13.9 s, in the worker 12.7–14.9 s; a 60 Hz main-thread tick stayed at median 16.9 ms,
  p95 17.0–17.2 ms during fit, correspondence and factorisation, and p95 23.6–25.7 ms (max 32–34 ms) during the proposer
  (pure-Python z-buffer loops hold the GIL) [M]. The reference PC is not measured [H: similar gaps, bounded by Python's
  5 ms switch interval; a BLAS thread pool may compete with drawing — measured in the Praxistest].

## 10. Performance budgets

| Operation | Budget | Basis |
|---|---|---|
| open the room (proposer + full build, in the worker) | ≤ 70 s on the reference PC, with progress, cancellable; the UI keeps drawing; the last result stays shown | [RP] 61 s for the spike setup on Head_14 (load 2.3, markers 16.9, fit 30.5, correspond 9.5, factorise 2.4 s) |
| re-open with a valid cache | ≤ 3 s | [H] load + factorise (2.4 s [RP]) when fit and correspondence are cached |
| drag (pick + `face_hit` + redraw) | 60 Hz held on Head_14 | [H] same work as the AD-042 model points |
| quick preview after release | ≤ 1.5 s on the reference PC | [M] 0.21–0.28 s container; ×4 = [H] |
| full „Neu anpassen“ | ≤ 60 s on the reference PC | [M] ~10 s container (fit 6.6–7.1 + correspond 2.4–2.8 + factorise 0.4–0.6 s); ×4 = [H] 40–50 s |
| one preview expression | ≤ 0.3 s | [M] 32–47 ms container; ×4 = [H] |
| group check (all entries) | ≤ 50 ms | [H] a lookup per entry |
| main-thread tick while a build runs | p95 ≤ 35 ms on the reference PC | [M] p95 ≤ 25.7 ms container (§9.1) |
| memory of the derived data | ≤ 120 MB on Head_14 | [M] 28 MB per dense inverse on Head_09 (1879 free rows); [H] ~45 MB each on Head_14 |

"×4" is the one measured container → reference-PC ratio (spike setup); REFERENCE_HARDWARE.md gives ×1.6–2.8 for GL
frames. Every [H] row is measured on the reference PC in the Praxistest.

## 11. Failure behaviour

| Situation | Behaviour |
|---|---|
| no two eye objects / no jaw control / morph target being edited | room refused, status names the cause |
| canonical asset missing or hash differs | room refused („MediaPipe-Standardgesicht fehlt“) |
| no face mesh loaded | preview offers Neutral and the synthetic set only |
| profile for another object or topology beyond §7.3 | refusal, scene unchanged |
| a rule finds no candidate | entry „fehlt“, no anchor, fit runs without it |
| full build fails (singular system, too few pairs) | last good derived kept, red badge, status with the reason |
| click off the surface | refused with a status line (the model-point rule) |
| save fails (disk) | status line, the value stays dirty; the scene file and the sidecar are each written atomically (tmp + replace), a failed sidecar write leaves the old sidecar |
| a build result arrives for an older state | dropped (hash mismatch), a new build starts if the room is open |
| build cancelled (room closed, scene replaced) | nothing applied, no status except „abgebrochen“ when the artist pressed it |

## 12. Tests

- **Equivalence (oracle):** the promoted code reproduces the spike on Head_09 object 9 with the synthetic Stretched /
  Compressed: residual max |Δ| ≤ 1e-9 r, jaw fraction equal, before any extension is switched on.
- **Neutral:** identity source → max |Δ| ≤ 1e-9 r with the quick and the full path.
- **Extensions:** a barycentric anchor at a vertex (w = 1, 0, 0) equals the vertex anchor; a disabled entry gives the
  same result as removing it; an extra landmark changes only its neighbourhood (reach ≤ 2 r).
- **Groups:** the scheme table against MediaPipe's loops; the two wrong-group cases of `constraint_probe.py` are ⚠,
  the automatic markers are not.
- **Jaw invariant:** on Stretched the menton drop of residual + rig stays within 0.05 r (`PROVISIONAL` tolerance) of the rig alone; the double application the spike measured adds 0.85 r (spike §6.3).
- **History:** drag = 1 step, Esc = 0, add / disable / enable / remove = 1 each, re-propose keeps artist entries, Undo
  then Redo restores the identical value; Undo is refused during a held drag; selection mirror length equals History.
- **Rest independence:** switching preview, pose, jaw and morph sliders never changes the stored value (value
  equality before / after); `rest` is computed from the base mesh, not from `query_mesh`.
- **No scene write:** after a preview session the scene's meshes, layers and view values equal the ones before.
- **Validation table:** one test per row of design §7.3.
- **Profile:** round trip, unknown keys kept, concept C parsed and refused by the algorithm with a message.
- **Import boundary:** `mirai.face_retarget` imports no `mirai.controllers` / `viewport` / `gui` / `experiments`.
- **Sidecar and ObjectIds:** save a scene with a mapping, load it (new ObjectIds): the mapping resolves to the head by
  index, anchors equal; two objects with the same name: still the right one; reordered / missing object or changed
  topology at that index: not applied, raw document kept and written back unchanged; Save As writes the sidecar beside
  the new path and leaves the old one; no sidecar: no mapping; unreadable sidecar: kept, renamed only when a new
  mapping is created; head deleted then saved: last binding written unchanged.
- **Background build:** the worker gets only arrays (a test passes objects that raise on any attribute access other
  than the arrays); cancel between stages returns nothing; a result whose hash differs from the current state is
  rejected; closing the room / replacing the scene cancels; the result is applied in the `frame()` tick only (thread
  identity checked).
- **Confirmation:** confirm a wrong-group pair, then change the landmark / drag / re-place / re-snap / re-propose: the
  confirmation is gone and the entry is ⚠ again; Undo brings the confirmed value back; L confirmation does not carry
  to R.
- **Jaw invariant with and without the corrective (automated, Head_09):** a test scene built in memory from Head_09
  with a copy of a target given a `jaw_open` driver: with the toggle ON the driven weight equals the jaw percent, OFF
  it is 0 for the preview and the saved/restored weight is unchanged; in both cases the residual's rigid part over the
  chin landmarks (Kabsch angle of the residual alone) is < 0.5° and the jaw bone is posed exactly once.
- **Manual on Manu's PC (not verifiable in the cloud):** Head_14 (`Gollum_Kopf`, 3775 V, its real `Jaw_Open`) with his
  take: the same toggle check by eye and the §10 reference-PC rows. An opt-in automated variant runs only when
  `MIRAI_FACE_MAP_SCENE` points at that scene (skipped otherwise, reported as skipped, never as passed).

## 13. Decisions required from Manu

| # | Question | Recommendation |
|---|---|---|
| **A-1** | Promote the hybrid retargeting maths from the spike into `src/mirai/face_retarget/` so the editor can run inside Mirai (M3 promotion)? | **Yes.** Without it the editor can't exist (a Lab may not rebuild picking), and the spike stays as the oracle. |
| **A-2** | Where does the mapping profile live? | **Sidecar** `<scene>.facemap.json`, written by every scene save (also Save As, next to the new path), object by its position in the file's object list (§8); no scene-format change. |
| **A-3** | Undo / Redo for mapping edits (unlike the model points)? | **Yes**, one step per finished action (§7). |
| **A-4** | Wrong-group pair (e.g. upper-lip point on the lower lip): flag and exclude until confirmed, or refuse outright? | **Flag and exclude until confirmed** (Gollum's anatomy may justify an exception). |
| **A-5** | Anchors draggable only in Neutral? | **Yes** in Phase 1; dragging in a preview is technically safe but judged on a deformed face. |
| **A-6** | Jaw preview: show the head's `Jaw_Open` corrective by default? | **Yes (ON)**, as the animation will show it; OFF for comparison (§6.2). |

Not asked here (engineering, set in this AD and marked `PROVISIONAL`): thresholds, colours, shapes, the asset form of
the canonical face, the quick/full tiers, module names, the worker thread (§9.1), the index-based object reference
(§8.1), the inset size and zoom range.

## 14. Praxistest für Manu (Deutsch, ca. 30 Minuten, nach dem Bau)

1. Gollums Szene öffnen, Kopf wählen, „Gesicht zuordnen…“: Der Raum öffnet in Neutral, die Vorschläge erscheinen
   (Fortschritt sichtbar). **Wie lange dauert es?**
2. Liste durchgehen: Sind automatische, gesetzte, abgeschaltete und gelb markierte Zuordnungen auf einen Blick
   unterscheidbar? Zeigt die Linie, welcher MediaPipe-Punkt welchen Gollum-Punkt bewegt?
3. Einen Mundwinkel über die Haut ziehen. Loslassen: kommt die Schnellvorschau? Esc beim Ziehen: liegt er wieder am
   alten Platz? Strg+Z / Strg+Y: geht der Schritt zurück und vor?
4. Einen Oberlippen-Punkt absichtlich auf die Unterlippe ziehen: wird er gelb, mit einem verständlichen Grund?
   Bestätigen und wieder zurück.
5. Eine Zuordnung abschalten, dann eine neue anlegen (Punkt im kleinen Gesicht, dann auf Gollum).
6. „Neu vorschlagen“: Bleiben deine Punkte, wo du sie hingesetzt hast?
7. Compressed / Stretched aus deiner Aufnahme (Bildnummern) wählen, Vorher/Nachher umschalten, von vorn, seitlich, ¾.
   Ändern sich deine Punkte dabei? (Sie dürfen es nicht.)
8. „Neu anpassen“: Wie lange? Sieht es anders aus als die Schnellvorschau?
9. Speichern, Szene neu laden: Ist alles wieder da? Kopf leicht sculpten, Raum öffnen: Kommt „Form geändert – Neu
   anpassen nötig“? „Speichern unter“ in einen anderen Ordner: liegt die `.facemap.json` daneben?
10. Während „Neu anpassen“ läuft: Lässt sich die Ansicht flüssig drehen? „Abbrechen“ drücken.
11. Im kleinen Gesicht zoomen und einen Lippenpunkt treffen: Zeigt der Hinweis Nummer und Namen, leuchtet der passende
    Gollum-Punkt?
12. Stretched mit „Kiefer-Korrektur mitzeigen“ an und aus (nur Head_14): Wirkt der Mund doppelt verformt?

Urteil je Punkt: passt / passt nicht (mit einem Satz).

## 15. Scope, not in scope, Definition of Done

**In scope:** §2–§12. **Not in scope:** regions and per-region gain, influence painting, custom source points (C, only
parsed), contour editing, lid controls as articulation, takes as a scrubbable preview source, baking a set of morph
targets from the room (the existing spike path stays), vertex-cache playback, any change to `src/core`, the rig, the
morph architecture or the scene format (with A-2 = sidecar), new key bindings.
**Definition of Done:** §12 green (targeted + `tests/` once), the reference-PC rows of §10 measured by Manu's run, the
Praxistest §14 recorded by Manu, `docs/ATELIER.md` line updated.

## 16. Stop points

Stop and report if: the promoted code cannot reproduce the spike (§12 equivalence); a change to `src/core` appears
necessary; the preview needs a write to the scene or a morph-architecture change; the reference PC misses the §10
budgets by more than 2× (then the quick tier becomes the default, its own decision; the full build already runs in the
background worker, §9.1).

## 17. Implementation status (Phase 1 built 2026-12-20)

Built after Manu's approval of A-1…A-6 as recommended (2026-12-20). Branch `claude/project-thread-me3zls` (from the
preflight commit `543324c`); no PR (house rule). Nothing here is Artist-validated; every look, text, threshold and
placement is `PROVISIONAL` until the Praxistest §14.

### 17.1 What exists

| Part | Where | Notes |
|---|---|---|
| maths (A-1) | `src/mirai/face_retarget/` — `geometry`, `canonical` (+ `data/mediapipe_canonical_face.npz`, `data/NOTICE`, Apache-2.0), `source`, `proposer`, `register`, `transfer`, `jaw`, `groups`, `target`, `retargeter` (`propose` / `build` / `quick` / `frame`), `take`, `worker` | NumPy only; imports nothing from `controllers` / `viewport` / `gui` / `experiments` / `core.Mesh` (test). Extensions of §9: barycentric anchors, disabled and ⚠ entries leave both terms, extra landmarks |
| value + groups | `src/mirai/face_mapping.py` | immutable `FaceMapping` / `Correspondence` / `SourceRef` / `TargetAnchor`, `GROUPS`, `MARKERS`, exact-pair confirmation, fingerprints, `inputs_sha256` |
| sidecar (A-2) | `src/mirai/face_mapping_files.py` | `<stem>.facemap.json`, head by index in the file's object list, states new / ok / review / refused / unreadable, atomic writes, unknown keys kept, `derived` written empty (Phase 1 keeps derived data in memory) |
| preview stage | `src/mirai/face_map_preview.py` (`FaceMapPreviewProvider`) | H7 stage between morph and skin: input rows + residual offsets, never writes the mesh |
| room | `src/mirai/controllers/face_map_room.py` (`FaceMapRoom`, `FaceMapSession`, `FaceMappingCommand`, `FaceMapHost`) | one History step per finished action (A-3), exclusive session `face_map`, the worker poll in `frame()` |
| app wiring | `src/mirai/application.py` (section „the Face Mapping room“), `controllers/morph.py` (`driven_filter`, A-6 OFF) | open / close / refusal, view state saved and restored, sidecar on load / save (Save As = same function) |
| GUI | `src/gui/face_map_model.py`, `face_map_panel.py`, `imgui_layer.py`, `zone_layout.py`, `menus.py` (SPACE row „Gesicht zuordnen…“), `src/hud.py`, `src/main.py` (anchors, lines, inset drawn with pyglet shapes) | no key binding (no „Taste passt“ yet) |
| tests | `tests/test_face_retarget.py` (12), `tests/test_face_mapping.py` (15), `tests/test_face_map_room.py` (15 + 1 opt-in), `experiments/face_retargeting_spike/tests/test_promotion_equivalence.py` (5) | §17.4 |

### 17.2 Deviations from this AD (all `PROVISIONAL`, engineering)

1. **No „F“ over the inset** (§5): no new key bindings without „Taste passt“. Selecting a list row or an anchor scrolls
   the inset to its landmark instead; a double click in the inset resets its view.
2. **First open makes the proposal as one Undo step** („Face mapping: proposal“, status „Strg+Z nimmt ihn zurück“), so
   it is undoable like every other change; the full build follows in the worker.
3. **Re-snap on open is a load normalisation** (design §7.3): anchors whose corner vertices are gone are re-snapped and
   marked `tracked` (?) without a History step; the document is dirty. Above 20 % tracked the room is read-only until
   „Alle prüfen“ (one step).
4. **Contours are split at the current corner anchors** even when a corner entry is disabled (the contour is anatomy,
   not a correspondence).
5. **The preview jaw is set in whole percent** (the jaw control's unit); the residual uses the exact fraction
   (difference ≤ 0.5 % of the opening).
6. **An Undo back to the value of the last full build shows that full result again** (badge „vollständig“) instead of a
   quick re-solve of the same input.
7. **Proposer z-buffer vectorised** (`proposer.zbuffer`): the spike's per-triangle loop held the GIL for ~4 s and the
   window's tick fell to median 91 ms / p95 145 ms during the proposer. The vectorised version is bit-identical
   (z-buffer = per-pixel maximum; equivalence test green) and 3× faster; the spike file is unchanged.
8. **Quick-tier bug fixed in the promoted extension** (`transfer.with_anchors` kept a stale `anchor_terms` cache, so an
   anchor edit had no effect on the quick tier). Found by the extra-landmark test; the spike never re-anchors, so the
   oracle is unaffected.
9. **Jaw invariant test** (§12): Head_09's menton is a held row of the anchored solve, so the „double application“
   comparison of the spike is not observable there; the test checks the AD's criterion directly (residual menton offset
   ≤ 0.05 r and Kabsch angle of the residual over the chin landmarks < 0.5°), plus in the app that the jaw bone is
   posed once, by the jaw control.
10. **The equivalence test lives in the spike's test folder** (it imports the spike; runs only when named, AGENTS.md
    §8a).
11. **Status and list texts use „(!)“ and „->“**: the GUI font has no ⚠ / → glyphs.
12. **Inset placement:** bottom-left of the free viewport (right of the left zone, above the HUD strip).
13. **A-6 toggle** keeps its last state across close / re-open within a session (session state, never saved; the
    default at app start is ON).
14. **Panel buttons dead on the reference PC, fixed** (Manu's first Praxistest, 2026-12-20): `"face_map"` was missing
    from `gui.imgui_layer.PANEL_USABLE_OWNERS`, so while the room's own interaction session owned the keys,
    `_over_panel` was always `False` and every panel click — including „Raum schließen“, reachable only via Esc —
    fell through to `Application` instead of ImGui. Placing / moving an anchor on the inset kept working: that path
    is the session's own viewport handling (§5), not an ImGui panel click. Fixed by adding `"face_map"` to
    `PANEL_USABLE_OWNERS`, next to `"paint"` / `"weight"` / `"bonechain"`, which have the same panel-plus-viewport
    shape. Regression test: `tests/test_gui_face_map_window.py` (opens the room on `Gollum_Head_09`, clicks „Raum
    schließen“ through the real pyglet window and `install_handlers`, fails without the fix).

### 17.3 Measured [M] (container, 4 cores, software GL / llvmpipe, window 1280 × 800 with the GUI, Head_09 3001 V)

| Operation | Measured | Budget (§10, reference PC) |
|---|---|---|
| scene load | 2.1 s | — |
| open the room (the call) | 0.04–0.06 s; proposer + build run in the worker | — |
| first open: proposer + full build, wall | 14.6–19.8 s (build alone 11.0–13.6 s) | ≤ 70 s [RP open] |
| re-open with a valid cache | 0.04 s | ≤ 3 s |
| „Neu anpassen“ (full build) | 13.6 s | ≤ 60 s [RP open] |
| quick tier after a release | 0.17–0.20 s | ≤ 1.5 s [RP open] |
| one preview expression | 35–39 ms | ≤ 0.3 s |
| drag move (pick + `face_hit`) / anchor projection | 1.2 ms / 0.16 ms | 60 Hz [RP open] |
| window tick, room closed (baseline) | median 19.7, p95 24.8 ms | — |
| window tick during the proposer (after 17.2-7) | median 24.9, p95 32.2 ms | p95 ≤ 35 ms [RP open] |
| window tick during fit / correspondence / factorisation | p95 42.4 / 32.2 / 56.2 ms (median 26 / 28 / 48) | p95 ≤ 35 ms [RP open] |
| memory of the derived data | 103 MB on Head_09 (17.5); **30.4 MB after AD-052 §9** | ≤ 120 MB on Head_14 |

The window ticks here include software rasterisation on the same 4 cores the worker uses; the fit and factorisation
p95 are above the reference-PC budget in this container. Python's switch interval (tried 1 ms instead of 5 ms) made no
difference, so the cost is CPU sharing, not the GIL. Whether the reference PC (GPU drawing) holds p95 ≤ 35 ms is one of
Manu's rows (§17.6).

### 17.4 Tests (automated)

- **Spike equivalence** (`experiments/face_retargeting_spike/tests`, 13 = 8 spike + 5 equivalence): canonical arrays and
  proposer equal, fit / correspondence equal, Compressed / Stretched residual ≤ 1e-9 r and jaw fraction equal, Neutral
  identity on the full and the quick path — green after every change to the promoted code (last run after 17.2-7).
- **Maths** (`tests/test_face_retarget.py`, 12): pair order, Neutral identity, barycentric (1, 0, 0) = vertex, disabled
  = removed, extra landmark reach, group table against MediaPipe's loops, automatic markers pass and the two wrong cases
  of `constraint_probe.py` are caught, jaw invariant, `BuildInput` holds arrays only, cancel between stages returns
  nothing, worker thread + pending, import boundary.
- **Value and sidecar** (`tests/test_face_mapping.py`, 15): invariants, weights, partners, exact-pair confirmation
  (L does not carry to R), profile round trip with unknown keys, concept C parsed and refused, hash ignores names,
  sidecar path, round trip by index with duplicate names, validation rows (ok / review form / topology / rig /
  canonical, renamed head ok, other head refused), refused written back unchanged, unreadable kept then renamed, head
  deleted writes the last binding, Save As.
- **Room through `Application`** (`tests/test_face_map_room.py`, 15): one shared real build (applied on `MainThread`);
  open / close restores the view (jaw, lids, sliders) and the scene dict is byte-equal before / after a preview session;
  refusal; drag = 1 step, Esc = 0, Undo refused during the drag, Undo / Redo identical, the selection mirror keeps pace
  with History; disable / enable / remove / add / place / adopt / re-propose each one step, re-propose keeps artist
  entries, ten Undos give the first value back; the preview never changes the value and a press in a preview switches
  to Neutral (A-5); A-4 wrong group excluded until confirmed, a new anchor drops the confirmation, Undo restores it;
  save → load with new ObjectIds resolves the head by index despite a duplicate name, the file's view keeps the restored
  jaw, Save As leaves the old sidecar; no mapping → no sidecar; a stale build result is dropped and a build of the
  current value starts, close cancels; a stale result arriving after an edit is never shown; A-6 ON = driven weight
  equals the preview jaw percent, OFF = 0, close restores the saved jaw's weight; re-snapped anchors read-only until
  „Alle prüfen“; the panel model.
- **Whole suite once** (`tests/` + `experiments/morph_lab/tests`, 3 file shards + the GL shard under xvfb): 9 917
  passed, 10 skipped; 1 failure, `test_gui_zone_layout::test_every_panel_of_the_handoff_has_a_title_and_a_slot`, which
  lists the right-zone panels and needed the new `face_map` key (updated, file re-run green).
- **Opt-in, skipped here:** `test_a_local_scene_opens_proposes_and_builds` (Head_14, `MIRAI_FACE_MAP_SCENE`).
- **GUI in a real window** (xvfb, software GL): panel, anchors, lines and inset render (screenshots checked by the
  agent, not by Manu).

### 17.5 Memory

Measured [M] on Head_09 (1879 free rows): one full `Derived` holds **103 MB** of arrays, almost all in three dense
1879² matrices of the anchored solve (28 MB each: the solver, `Lff`, the anchored system) plus one 1879 × 1122 block
(17 MB). While a quick result and the last full result are both kept (§17.2-6), the quick one shares those matrices
except its own anchored system: +28 MB. **Head_14 estimate [H]:** the dense blocks grow with the square of the free rows;
at ~2400 free rows (3775 V) that is ~165–195 MB, **above the 120 MB budget of §10** (which assumed one dense inverse).
On the 8 GB reference PC this is not a blocker for Phase 1, but it is a finding: Manu's run measures it (task manager
while the room is open), and a sparse factorisation instead of the dense blocks would be the fix, its own decision.

**Fixed 2026-12-21 by AD-052 §9 (E-11):** the anchored solve is a Woodbury update of `L_ff⁻¹`; only `L_ff⁻¹`, `Z`
(free rows × anchors), `K⁻¹` and `L_fc` as index/value arrays are kept, and the quick result shares `L_ff⁻¹` with the
last full build. Measured [M] on Head_09: **30.4 MB** instead of 103 MB, quick solve 3.7 ms instead of 0.157 s, residual
unchanged (≤ 1e-12 r, spike equivalence green). Head_14 [H] ~50 MB, within the 120 MB budget. Details AD-052 §17.

### 17.6 Open for Manu (on his PC; not done here)

- **Reference-PC row recorded (2026-12-20):** first open (proposer + full build, wall) on Head_14 = **58.9 s**,
  within the ≤ 70 s budget of §10. Same Praxistest found the panel buttons dead (17.2-14, fixed and pushed); Manu
  could still place/move anchors on the inset (session path, unaffected).
- the Praxistest §14 with Head_14 (`Gollum_Kopf`, its real `Jaw_Open`; point 12 = A-6 by eye) — re-run now that the
  panel buttons work;
- the rest of the reference-PC rows of §10 / §17.3: „Neu anpassen“, the quick tier, whether turning the view stays
  smooth while it computes;
- optional automated run of the same on his scene:
  `set MIRAI_FACE_MAP_SCENE=scenes\Gollum_Head_14.mirai.json` then
  `python -m pytest tests\test_face_map_room.py -k local -s -q` (prints the times; the head is found by the name
  `Gollum_Kopf`, else `MIRAI_FACE_MAP_HEAD`).
