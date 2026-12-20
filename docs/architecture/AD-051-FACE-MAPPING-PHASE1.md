# AD-051 — Face Mapping, Phase 1: artist-controlled MediaPipe → Gollum correspondence

**Status:** **PROPOSAL (2026-12-20), awaiting Manu's decision (§13).** Nothing is built. No engineering value below is
`PROVISIONAL`-approved; every look, text and threshold is `PROVISIONAL` until Manu's Praxistest.
**Mode (M5):** Type C architecture gate. After approval: one Production package up to the Definition of Done (§15).
**Baseline:** `main` @ `b96c3d5`.
**Asked by:** Manu, 2026-12-20 (follow-up „Refine Face Mapping Design and Prepare Phase-1 Architecture Decision“).
**References (binding):** [FACE_MAPPING_EDITOR_DESIGN.md](../research/FACE_MAPPING_EDITOR_DESIGN.md) rev. 2 (the
design and its measurements) · [FACE_DEFORMATION_RETARGETING_MEDIAPIPE_TO_GOLLUM.md](../research/FACE_DEFORMATION_RETARGETING_MEDIAPIPE_TO_GOLLUM.md)
(the hybrid and its measurements) · [AD-042 §20–§21](AD-042-LIKENESS-CAMERA-M1.md) (marks tool, `ModelPoint`) ·
[AD-041](AD-041-WEIGHT-PAINTING.md) §4 (room pattern) · [AD-027](AD-027-INTERACTION-LAYER-SESSION-SLOT.md) (session
slot) · [AD-025](AD-025-TOPOLOGY-PROVENANCE-AND-POINT-LAYERS.md) (IDs never reused, morph targets) ·
[AD-028](AD-028-SKELETON-AND-SKINNING.md) §5.1 (morph first, then skin) · [AD-044](AD-044-JAW-CONTROL.md) ·
[AD-045](AD-045-CORRECTIVES-SHAPED-IN-THE-POSE.md) (drivers) · [AD-050](AD-050-FACE-MESH-REFERENCE.md) (the
`.facemesh.npz` in the app) · [AD-REGIONS-01](AD-REGIONS-01-FACE-REGIONS-STORAGE.md) (not used, §6.4) ·
[REFERENCE_HARDWARE](REFERENCE_HARDWARE.md).
**Tags:** [V] verified at the baseline · [M] measured in the cloud container (Linux, Python 3.13, NumPy 2.5) ·
[RP] measured on the reference PC · [H] estimate · **A-** Artist decision · **E-** Engineering decision (set here).

---

## Kurzfassung für Manu (Deutsch)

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

**Was du entscheiden musst** (§13): ob die Rechnung dafür nach Mirai wandert, wo das Profil liegt, ob Strg+Z rein
soll (Empfehlung: ja) und wie streng die Lippen-/Lid-Prüfung ist. Für jede Frage gibt es eine Empfehlung.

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
FaceMapping (frozen):  scheme, groups_version, object_id, correspondences: tuple[Correspondence, ...], next_id,
                       global: (strength 0..1.5, jaw_mapping), unknown: dict (kept verbatim)
Correspondence (frozen): id, name, source: SourceRef, group, kind (point | contour_end),
                         target: TargetAnchor | None, origin (auto | artist), enabled, group_confirmed, rule
TargetAnchor (frozen):   corners ((VertexId, w) × 3), rest (x, y, z)        # = ModelPoint's data
```

Invariants (tested): ids unique and never reused within a profile (`next_id` only grows); weights finite, ≥ 0, sum 1;
names unique; L/R pairs by suffix (`likeness_marks.pair_of` rule); `origin = auto` entries only from the proposer;
`target is None` only for a "missing" proposal. The value is replaced, never mutated.

## 5. Interaction (E-1)

- **Open:** SPACE row / head object panel „Gesicht zuordnen…“ (no key until „Taste passt“). Refused while a morph target
  is edited (the `model_refusal` rule), without two eye objects, or without a jaw control (status line says which).
  On open: pose rest, the head's morph mix not shown, jaw and lids at rest; the previous display state is restored on
  close.
- **Session** (owner `"face_map"`, exclusive): plain LMB press near an anchor (`PICK_PX`) takes it; drag slides on the
  shown surface (`pick_face` + `face_hit`); release commits one History step; Esc during a drag restores the press
  value without a step; Esc idle closes the room. On the inset: a press picks the nearest projected landmark (for „+
  Zuordnung“). Alt+LMB orbit / pan and the wheel stay; Undo / Redo allowed except during a held drag; display, view,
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
   reason, excluded from fit and anchors until `group_confirmed` (one Undo step). Measured: both wrong-group markers
   tried were caught, no false alarm on the automatic ones, while their fit residual (0.011 / 0.027 r) gave no signal
   [M, design §6.1a].
4. **Jaw invariant:** the rigid jaw is always removed from the source and given to the jaw control; no setting
   disables it. A morph with a `jaw_open` driver on the head is listed with a preview toggle (with / without).
5. **Polygroups:** `Mesh.face_regions` is neither read nor written.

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

## 8. Profile and persistence (A-2)

Schema and validation: design §7.1–§7.3 (binding for this AD). Save writes the profile; load runs the §7.3 table; a
refusal leaves the scene unchanged. The profile never contains a take path, frame numbers, performer data or images.
Two placements:

- **Sidecar** `<scene>.facemap.json` next to the scene, written with „Szene speichern“ and on „Profil speichern“, read on
  scene load; bound by object id + fingerprints. Precedent: AD-050 §7 (sidecar bound by hash). No scene-format change.
- **Scene section** `view.face_mapping` (precedent AD-042 model points); one file, but a scene-format change and the
  profile is not separately reusable.

**Recommendation:** sidecar.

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

API: `Retargeter.build(target_arrays, intent, algorithm) -> Derived` (full: fit, correspond, factorise);
`Retargeter.quick(derived, intent) -> Derived'` (anchor-only); `Retargeter.frame(derived, neutral, shape) ->
(residual (n, 3) rest space, jaw_fraction)`. All inputs are arrays; `Derived.inputs_sha256` per design §7.2.

## 10. Performance budgets

| Operation | Budget | Basis |
|---|---|---|
| open the room (proposer + full build) | ≤ 70 s on the reference PC, with progress, interruptible; the last result stays shown | [RP] 61 s for the spike setup on Head_14 (load 2.3, markers 16.9, fit 30.5, correspond 9.5, factorise 2.4 s) |
| re-open with a valid cache | ≤ 3 s | [H] load + factorise (2.4 s [RP]) when fit and correspondence are cached |
| drag (pick + `face_hit` + redraw) | 60 Hz held on Head_14 | [H] same work as the AD-042 model points |
| quick preview after release | ≤ 1.5 s on the reference PC | [M] 0.21–0.28 s container; ×4 = [H] |
| full „Neu anpassen“ | ≤ 60 s on the reference PC | [M] ~10 s container (fit 6.6–7.1 + correspond 2.4–2.8 + factorise 0.4–0.6 s); ×4 = [H] 40–50 s |
| one preview expression | ≤ 0.3 s | [M] 32–47 ms container; ×4 = [H] |
| group check (all entries) | ≤ 50 ms | [H] a lookup per entry |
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
| save fails (disk) | status line, the value stays dirty |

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

## 13. Decisions required from Manu

| # | Question | Recommendation |
|---|---|---|
| **A-1** | Promote the hybrid retargeting maths from the spike into `src/mirai/face_retarget/` so the editor can run inside Mirai (M3 promotion)? | **Yes.** Without it the editor can't exist (a Lab may not rebuild picking), and the spike stays as the oracle. |
| **A-2** | Where does the mapping profile live? | **Sidecar** `<scene>.facemap.json`, saved with the scene; reusable, no scene-format change. |
| **A-3** | Undo / Redo for mapping edits (unlike the model points)? | **Yes**, one step per finished action (§7). |
| **A-4** | Wrong-group pair (e.g. upper-lip point on the lower lip): flag and exclude until confirmed, or refuse outright? | **Flag and exclude until confirmed** (Gollum's anatomy may justify an exception). |
| **A-5** | Anchors draggable only in Neutral? | **Yes** in Phase 1; dragging in a preview is technically safe but judged on a deformed face. |

Not asked here (engineering, set in this AD and marked `PROVISIONAL`): thresholds, colours, shapes, the asset form of
the canonical face, the quick/full tiers, module names.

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
   anpassen nötig“?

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
budgets by more than 2× (then the quick tier becomes the default and the full build moves to a background job, its
own decision).
