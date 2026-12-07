# AD-044 — Jaw control: one „Öffnen“ slider drives the jaw bone's rotation and its coupled slide

**Status:** **PROPOSED (2026-12-03)** — docs only; nothing built. Written after the jaw audit of 2026-12-03 (chat; its
measurements are §1 / §2 here). **Decided (Manu, 2026-12-03):** J2–J4 as recommended — „1. muss ich noch prüfen.. der
rest wie empfohlen von dir“, then „ok, go“ for this AD (§13). **J1 checked (Manu, 2026-12-04):** „Gelenk geprüft, müsste grob passen. Wird wahrscheinlicj noch öfters korrigiert werden müssen die Position. Zeigt sich dann beim testen“ —
the joint stays roughly where it is and will be corrected repeatedly while testing; therefore a rest edit of the jaw bone
keeps the captured open pose's world-space meaning (§4.3, added 2026-12-04).
**Slice 1 ordered (Manu, 2026-12-04: „Slice 1 in neuer Session bauen, ohne Zweitmeinung“)** — the Core part per §3.3–§3.5
and §12, in a fresh session; Manu waives the review of record (§14 stays as the list of points the build must answer in
its implementation note). **Slice 1 (Core) BUILT (2026-12-04)** — `JawControl`, `Rig.jaw_controls`, format 19; §17
(incl. the answers to §14). **Slice 2 (app) ordered (Manu 2026-12-04: „Slice 2 in neuer Session bauen“)** — per §4–§6,
§10 and §12 in a fresh session, including §17 point 4 (the pose gesture through the jaw channel). **Slice 2 (app) BUILT
(2026-12-04)** — `mirai.jaw_controls`, values / posed / `6` / shown-pose order, the `Application` API with Undo, the
world-space carry in `edit_bone`, `"view"."jaw"`, the pose gesture on an open jaw; §18. **Slice 3 (panel, acceptance)
ordered (Manu 2026-12-04: „Slice 3 in neuer Session bauen“)** — per §10, §11 and §12 (row 3, scenario test, mutation
checks) in a fresh session; the remainder list is at the end of §18. **Slice 3 (panel, acceptance) BUILT (2026-12-04)** —
the section „Kiefer“ in the Bone panel, the scenario test with `face_regions` and weights pinned, the mutation checks,
the probe row `--only-jaw`; §19 and the Praxistest „nach dem Bau“ below. All three slices are built.
**Mode (M5):** Architecture Gate (Type C). Two throw-away probes in the scratchpad (§1, not committed).
**Baseline:** `claude/upbeat-cerf-yabcds` @ `d0c10a2` (= `main` plus nothing), clean tree. Every code fact below was read
there (file:line).
**Answers:** Manu's jaw audit (2026-12-03): "the lower jaw behaves too much like a simple hinged door"; combine rotation
with an opening-dependent anterior / inferior slide behind one animator-facing control, rotation and slide overlapping
(not a rotation phase followed by a slide phase), symmetric for normal opening, no Modeling Regions involved.
**References (binding):** [AD-028](AD-028-SKELETON-AND-SKINNING.md) (§5.1 pose model and LBS, §6 pose as view state,
§7.1 posed, X-4 DQS, X-6) · [AD-043](AD-043-LID-CONTROLS.md) (the slider → bone-channel pattern this AD reuses: §3.4
Core record, §4.2 channel, §4.4 "add", §4.5 capture with bake semantics, §5 posed / rest toggle / saved values, review
conditions A–C) · [AD-036](AD-036-EYES-TEETH-AND-LIDS-ON-THE-RIG.md) §4–§5 (bone links, gaze order) ·
[AD-041](AD-041-WEIGHT-PAINTING.md) (weights are painted, not derived from regions) ·
[AD-REGIONS-01](AD-REGIONS-01-FACE-REGIONS-STORAGE.md) (regions stay untouched) · [CORE_V1_FREEZE](CORE_V1_FREEZE.md) §7.
**Tags:** **[V]** verified in code at `d0c10a2` (file:line) · **[C]** measured or counted in the container (Linux,
Python 3.13.18, NumPy 2.5.3 — not the pinned 2.2.6) — the chat audit's "[M]" · **[D]** a number recorded in a decided
document (named) · **[H]** estimate, arithmetic or proposal. No number here is a reference-PC number. `PROVISIONAL` marks
every agent choice the Artist has not verified (names, texts, panel rows, ranges, tolerances, the curve's default).

## Kurzfassung für Manu (Deutsch)

**Worum es geht:** Der Gollum-Kiefer öffnet heute wie eine Tür: Du drehst `Kiefer` mit `E` um einen festen Punkt. Ein
echter Unterkiefer dreht und gleitet dabei gleichzeitig nach vorn-unten (das Gelenk rutscht über den Gelenkhöcker), und
das Gleiten nimmt beim weiten Öffnen zu. Ein Regler „Öffnen“ soll beides zusammen machen.

**Was es schon gibt (gefunden im Audit):** Mirai kann das Gleiten bereits richtig rechnen — jeder Knochen hat neben der
Drehung eine Verschiebung (`W` im Pose-Modus), und die Rechnung dreht um den Knochenkopf und schiebt den Kopf danach
mit; der Drehpunkt wandert nicht ungewollt (§1, F-3). Es fehlt nur die **Kopplung**: ein Wert, der beides liefert. Und
die Lid-Regler (AD-043) sind genau so ein Mechanismus — „ein Regler treibt einen Knochen zwischen Ruhe und einer
übernommenen Stellung“. Der Kiefer bekommt denselben Weg.

**Empfehlung in einem Satz:** Eine **Kiefer-Einrichtung** im Rig (welcher Knochen ist der Kiefer, seine übernommene
Stellung „offen“ = Drehung + Gleiten, und ein Verlaufswert), und ein Regler „Öffnen“ 0–100 %, der den Kiefer um den
passenden Bruchteil dreht und ihn — über eine einstellbare Kurve — gleiten lässt.

**Was das konkret heißt:**

- **Einrichten (einmal):** Bone-Panel, Abschnitt „Kiefer“: Knochen `Kiefer` wählen. Dann im Pose-Modus den Kiefer so
  stellen, wie er ganz offen aussehen soll — `E` (Achse X) öffnen, `W` nach vorn-unten gleiten — und „Offen
  übernehmen“. Das Bild bleibt stehen, der Regler steht danach auf 100 %. Ein `Strg+Z`.
- **Regler „Öffnen“:** 50 % dreht um die Hälfte des Öffnungswinkels; das Gleiten folgt der Kurve „Gleit-Verlauf“: bei 0
  gleitet der Kiefer gleichmäßig mit, bei 100 dreht er anfangs fast nur und gleitet gegen Ende stärker. Drehen und
  Gleiten laufen immer **gleichzeitig**, nie nacheinander. 100 % ist exakt deine übernommene Stellung.
- **Symmetrie:** Liegt der Kiefer auf der Symmetrieebene, wird die übernommene Stellung symmetrisch gemacht (Drehung nur
  um die Querachse, kein seitliches Gleiten); ein deutlich schiefer Griff wird abgelehnt mit Hinweis.
- **Regler ≠ 0 ist eine Pose** wie bei den Lidern: Verschieben und Topologie am Kopf gesperrt, `6` nimmt alles zusammen
  weg und wieder her, die Reglerstellung wird mit der Szene gespeichert.
- **Gewichte, Gruppen, Regionen:** bleiben, wie sie sind. Die Einrichtung nennt nur einen Knochen; sie liest und
  schreibt keine Modeling Regions und keine Gewichte.
- **Später, ohne Umbau:** Seitwärts / Kauen (links-rechts) als weitere Werte auf **denselben** Knochen; Korrektur-Formen
  am Mundwinkel, die dem Regler folgen; Animation keyt den Reglerwert.

**Gelenk (J1, geprüft 2026-12-04):** „müsste grob passen“, wird beim Testen aber noch öfter korrigiert. Deshalb: Wenn du
den Kopf von `Kiefer` später versetzt (in Ruhe, im Bone-Panel), bleibt die übernommene Öffnung **in der Welt gleich** —
gleicher Öffnungswinkel um die Querachse, gleiche Gleitrichtung nach vorn-unten, nur um den neuen Gelenkpunkt. Kein
erneutes „Offen übernehmen“ nötig (§4.3).

**Datenformat:** die Kiefer-Einrichtung ist Dokument-Inhalt im Rig: ein neues Feld im Core, **Dateiformat 19**. Ältere
Builds lehnen solche Dateien ab, statt die Einrichtung still zu verlieren (wie bei den Lidern).

**Deine Entscheidungen** (2026-12-03, §13): J2 eigene Kiefer-Einrichtung statt allgemeiner Regler — ja; J3 ein einziger
Verlaufswert — ja; J4 Regler 0–100 %, nichts Negatives — ja; J1 Gelenk geprüft (2026-12-04): passt grob, wird beim
Testen nachkorrigiert.

---

## 0. Inputs and what this AD does with them

| Input | Here |
|---|---|
| Manu (2026-12-03): the jaw looks like a hinged door; probably a rotation about a fixed pivot | confirmed in code and measured (§1 F-2 / F-3, §2 P-1 / P-2) |
| Manu: rotation and translation overlap, their contribution changes over the range; not rotation-then-slide | §4.2: rotation linear in the value, the slide through a curve `g_k` that overlaps from the first percent |
| Manu: one animator-facing control; no manual rotation and translation per pose | §4: one slider per jaw; the open pose captured once (§4.5) |
| Manu: symmetric condyles for normal opening; L/R later, without complicating now | §6 symmetrization; §8.1 L/R as later sources on the same bone, no condyle bones |
| Manu: do not assume more bones; correctives only where needed | §7: no new bone; correctives named as a later driven source (§8.2) |
| Manu: Modeling Regions and rigging weights stay independent | §9: nothing here reads or writes regions or weights; a test pins `face_regions` unchanged (§12) |
| Manu: reuse validated architecture | the AD-043 pattern end to end (§3–§5); `_bone_world` already evaluates rotation + slide correctly (F-3) |

## 1. Facts (verified at `d0c10a2`)

| # | Fact | Where |
|---|---|---|
| F-1 | A bone is `head`, `tail`, `roll`, `parent`, `hidden`; nothing marks a jaw. Rest frame: `y = unit(tail − head)`, `x` from the world X axis (roll applied), `z = x × y` | [V] `src/core/rig.py:75-123`, `:462-480` |
| F-2 | The pose of a bone is a `BonePose` (rotation, translation, uniform scale) in its rest frame; E in pose mode rotates about the posed head (`R' = Fᵀ·Q·F·R`, `t` kept), W adds `t' = t + Fᵀ·d / s_p`. Both are separate gestures; nothing couples them | [V] `src/mirai/skinning.py:77-96`; `src/mirai/controllers/skeleton.py:266-377` (`_local_now` `:354`) |
| F-3 | `_bone_world`: `x' = R_b·R·R_bᵀ·(x − h) + h + R_b·t`. The rotation is about the **rest head** `h`; `t` is along the rest-frame axes and is **not** rotated by `R`; the head goes to `h + R_b·t`. So "rotate about the joint, the joint slides by `t`" is exactly what one `BonePose` already means — no pivot shift, no secondary swing | [V] `skinning.py:122-131` |
| F-4 | World transforms chain `S_child = S_parent·(B·L·B⁻¹)`; an identity channel with identity ancestors has no transform (bit-exact rest); the mesh side is conjugated by the object's placement | [V] `skinning.py:142-190`; AD-028 §5.1 |
| F-5 | The shown pose: the user's `pose` → the gaze replaces eye-bone channels → the lid sliders compose onto lid bones (`L_slider ∘ L_user`); the user's pose is never written | [V] `src/mirai/controllers/objects.py:410-441`; `src/mirai/lid_controls.py:276-311` |
| F-6 | `posed()` = the user's pose or a lid channel; the rest toggle takes pose and lid values to rest and back together; lid values are saved in `"view"."lids"` | [V] `skeleton.py:836-848`, `:1252-1275`; `src/mirai/view_state.py:82` |
| F-7 | The lid capture („Geschlossen übernehmen“) is one `RigCommand` plus a companion that restores the captured user channels and the slider (bake semantics, AD-043 review condition C) | [V] `lid_controls.py:346`; AD-043 §4.5 |
| F-8 | `Rig` carries `lid_controls`; every pure update uses `dataclasses.replace` (condition A); `without_bone` clears references in the same value | [V] `rig.py:250-262`, `:346-403` |
| F-9 | Scene format by content, current maximum **18** (`LID_CONTROL_FORMAT_VERSION`) | [V] `src/core/serialization.py:153-221` |
| F-10 | A linked object is drawn with `S_b ∘ T` (a full similarity, translation included) | [V] `src/mirai/bone_links.py:1-20` |
| F-11 | Weights: one WEIGHTS point layer, ≤ 4 keys per point (`WEIGHTS_WIDTH`), the object's implicit share, remainder to the parent; authored by fill / set / weight painting. A face group is only one way to *select* before a fill (AD-041 §3.4); regions live in `Mesh.face_regions`, weights in the layer | [V] `src/core/layer_storage.py:249`; `src/mirai/skin_weights.py:1-30`; `src/mirai/regions.py:1-20`; `tests/test_jaw_scenario.py:62-70` |
| F-12 | No constraints, IK or drivers; morph weights are set by hand (view state); a morph target is edited at rest, without the pose, so a corrective cannot be shaped in the pose | [V] `src/mirai/application.py:7073-7115`; [MODELING_ON_DEFORMED_SURFACES](../design/MODELING_ON_DEFORMED_SURFACES.md) `:169-170`, `:247` |
| F-13 | Panel numbers commit on release (`imgui.is_item_deactivated_after_edit`) | [V] `src/gui/bone_panel.py:182`, `:214`, `:230` |
| F-14 | **Scene** `scenes/Gollum_Head_09_rigging_02.mirai.json` (format 17): `Kiefer` (id 1), parent `Hals` (0, hidden root), both hidden; head (0, 0.2809, −0.0182) bit-equal to `Hals`'s tail, tail (0, 0.1159, 0.3321), length 0.387, ≈ 25° below horizontal, roll 0 (local X = world X). `LowerTeeth ZBrush` (11) is linked to `Kiefer`. Edit object `Gollum_backup_noscale1 ZBrush` (2,962 points, placement scale 0.59475) | [C] read from the file |

## 2. What makes it look like a door (measured, the audit)

Probe [C]: the scene loaded with `core.serialization.scene_from_dict`, the edit object evaluated with
`mirai.skinning.evaluate`, world coordinates; "chin" = the lowest point with jaw weight > 0.99.

| # | Finding |
|---|---|
| P-1 | Pure rotation swings the chin **back more than down** at larger openings: 10° → 0.048 down / 0.038 back; 20° → 0.089 / 0.084; 30° → 0.122 / 0.136 (≈ 48° behind vertical). An illustrative slide (0.045 forward / 0.015 down, not a proposed value) at 30° gives 0.136 / 0.091 (≈ 34°) [C] |
| P-2 | The channel is whatever E (and W) leave; in practice E only (the T-7 jaw scenario, AD-028) — a fixed instantaneous centre [V] |
| P-3 | The hinge sits 0.06–0.09 above the bite (upper teeth y 0.19–0.29, lower 0.12–0.22); the weighted jaw (≥ 0.5) ends posteriorly at z ≈ −0.025, the hinge's depth — the hinge is at the back-top corner of the weighted lower face. The side of the head reaches z −0.29 and y 0.67 [C]. The anatomical condyle is most likely higher and further back, in front of the ear [H]; the mesh gives no reliable ear-canal landmark → **J1, Manu** |
| P-4 | Weights: 704 points carry `Kiefer` (239 ≥ 0.9, 116 ≥ 0.999; 476 also `Hals`). Midline: chin and lower lip 0.98–1.0, upper lip 0, a clean seam at y ≈ 0.22. Mouth-corner band (x 0.08–0.16): median 0.48–0.53. Cheeks above the hinge (y 0.30–0.47; eyes at 0.495): up to 0.30 [C] |
| P-5 | Side effects of rotation: 33 jaw points behind the hinge move **up** (≤ 0.018 at 30°); 64–88 above it move **forward**; with the illustrative slide all 110 above-hinge points move forward (≤ 0.018) [C] — a weights matter (§7), not a reason against the slide |

## 3. Where the setup lives

### 3.1 What it must survive

The same list as AD-043 §3.1: Undo / Redo of the capture and assignment, save / load bit-exact, bone rename, bone
delete (and its Undo), "Knochen spiegeln", rest edits of the jaw bone, Detach / Attach / scene replace, an older build.

### 3.2 Options

| # | Option | Verdict |
|---|---|---|
| **A** | **A specific Core record** `JawControl` in `Rig.jaw_controls` (the `LidControl` shape) | **recommended (J2 = ja)** |
| B | Generic `Rig.controls` — AD-043 §3.4's option B, which named "a jaw slider" as its trigger | deferred again, with a reason (below) |
| C | App-level document data, a new top-level key | rejected for the reasons of AD-043 §3.3 (silent loss in older builds, companions for every bone delete) |
| D | On the bone (`Bone.open_pose`) | rejected: every bone would carry a jaw-only field; AD-036 rejected role-by-convention |
| E | View state only | rejected: the captured pose would have no Undo |
| F | A second bone for the slide (a parent "Gelenk" bone that translates, `Kiefer` rotating under it) | rejected: F-3 already gives the slide on the same bone with the right order; a second bone re-parents `Kiefer` (a rest edit), adds an outliner row, a mirror case and a second channel to drive — for the same math |
| G | Move the hinge down to a "virtual pivot" (rotation only) | not a solution: a fixed centre cannot change the rotation / slide ratio over the range (Manu's requirement). Useful only as a zero-code look in Stage 0 |

**Why A and not B now.** AD-043 deferred B until a second consumer existed. The jaw is that consumer, and it shows what
a generic record would have to carry: a lid channel is a pure rotation scaled linearly; a jaw channel is a rotation
scaled linearly **plus** a translation scaled through a curve. A generic "bone + pose at 100 %" record interpolated
linearly cannot express the jaw; one that can needs per-channel curves and a combination rule across controls — speculative
structure (CORE_V1_FREEZE §1). Two concrete records with one shared evaluation idea are cheaper; B stays the format step
for a third consumer (brows, cheeks) and would then absorb both. Recorded as an amendment to AD-043 §3.4 (§9).

### 3.3 The record (`PROVISIONAL` names)

```text
JawControl (frozen):
    bone:             BoneId                    # the jaw bone this setup drives
    open_rotation:    Mat3 | None = None        # captured open rotation in the bone's rest frame (rows)
    open_translation: Vec3 = (0.0, 0.0, 0.0)    # captured slide in the bone's rest frame; non-zero only with a rotation
    curve:            float = 0.5               # k in [0, 1]: the slide's response (§4.2); PROVISIONAL default
Rig.jaw_controls: tuple[JawControl, ...] = ()   # ascending by `bone`
```

- **Validation (Core, fail-closed):** the bone exists; at most one control per bone; the bone is not an eye or lid bone
  of any `LidControl` (so lid and jaw channels never meet on one bone, §4.4); `open_rotation` with the lid rule
  (orthonormal, det +1, not the identity, angle < 180°; the same check, shared); `open_translation` finite, and zero when
  `open_rotation` is None; `curve` finite in `[0, 1]`.
- **Rig methods:** `jaw_control(bone)`, `with_jaw_control(control)` (insert or replace by bone), `without_jaw_control(bone)`.
  `without_bone(b)` drops the control whose bone is `b`. Every other update carries the field structurally (`replace`,
  condition A of AD-043); a contract test per method pins the carry.
- **Not checked in the Core:** whether the bone lies on a symmetry plane, whether an eye links to it (the app, §4.5 /
  §6).
- **Why one record per bone and a tuple:** one rig per scene may span more than one character (AD-021 §4.9); the tuple
  costs nothing and matches `lid_controls`. The Gollum rig has one.

### 3.4 Not touched

`Bone`, `BonePose`, `Mesh`, the weights kind, `Mesh.face_regions`, every operation, `HistoryStack`, every existing
signature, `LidControl` and the lid evaluation. A rig without jaw controls writes the same text as today.

### 3.5 Format and process (CORE_V1_FREEZE §7)

1. **Requirement:** an artist-captured jaw setup (bone, open pose, curve) must survive Undo, save / load, rename and
   delete with the bone it names (Manu, 2026-12-03 — this AD).
2. **Public API?** No — the AD-043 §3.5 reasoning (a value saved with the scene and validated against the rig belongs in
   the Core's model).
3. **Documented:** this AD.
4. **Smallest extension:** `core/rig.py` — `JawControl`, `Rig.jaw_controls`, three methods, the `without_bone` rule,
   the cross-check against lid controls; the closed-rotation validator shared with `LidControl` (one function, unchanged
   behaviour). `core/serialization.py` — `"rig": {..., "jaw_controls": [{"bone": 1, "open_rotation": [[…],[…],[…]],
   "open_translation": [x, y, z], "curve": 0.5}]}` (absent `open_rotation` / `open_translation` = None / zero; a zero
   translation not written), written only when non-empty; **version 19** when any rig has a jaw control (above the lid
   check in the content cascade); versions 2–19 read; a `"jaw_controls"` key in a file below 19 is invalid.
5. **Contract tests:** round trip (order-sensitive on the JSON text), version by content, older versions read, invalid
   values refused with the scene unchanged, every rig update carries the field (the method list pinned), `without_bone`,
   no-control equivalence. The assertions that pin 19 as the first unknown version move to 20 (AD-043 §17 lists the
   seven files plus `test_lid_control_format.py`).
6. **Then implement** after Manu's build order (§13 stop point); the §7.1 entry and the revision line in the same commit.

## 4. How the slider becomes a pose

### 4.1 Value (view state)

- One slider per control, **„Öffnen“**, int percent **0…100** (J4 = ja: no negative values — no over-closing or clench
  beyond rest; can be widened later without a format change because values are view state). Bit-exact save / load like
  the lid and morph sliders.
- `f = value / 100`.

### 4.2 The jaw channel

Captured `C = open_rotation` (read once as axis `a`, angle `θ`, cached as in `lid_controls`) and `t₁ = open_translation`;
`k = curve`.

- `f = 0` → **no channel** (bit-exact rest when there is no user channel either, F-4).
- `f = 1` → `BonePose(rotation=C, translation=t₁)` **as stored** (bit-exact equal to the capture).
- otherwise → `BonePose(rotation=R(a, f·θ), translation=g_k(f)·t₁)` with

  `g_k(f) = f · ((1 − k) + k·f)`

  - `g_k(0) = 0`, `g_k(1) = 1` (special-cased at `f = 1` above, so no rounding), monotone on `[0, 1]` for every `k` in
    `[0, 1]` (`g' = (1 − k) + 2k·f ≥ 0`).
  - `k = 0`: the slide is proportional to the rotation. `k = 1`: `g = f²` — at the start almost pure rotation, the slide
    accelerating towards full opening. In between the slope at the start is `1 − k`, at the end `1 + k`.
  - The slide starts with the first percent whenever `k < 1` and is never a separate phase: **overlap by construction**
    (Manu's point 3). At `k = 1` the start is tangentially rotation-only but still not a phase switch.
  - One parameter (J3 = ja). The default 0.5 is `PROVISIONAL` (slope 0.5 at the start, 1.5 at the end).
- **Pivot and order (Manu's "transformation order and coordinate spaces"):** by F-3 the channel turns the jaw about its
  rest head and moves the head along `R_b·g_k(f)·t₁` — the rest-frame axes, not rotated with the jaw. So the effective
  pivot is the sliding joint itself; there is no hidden pivot shift and no swing of the slide with the opening. Children
  and links follow `S_b` (F-4, F-10): the lower teeth turn and slide with the jaw.
- Probe [C, lid precedent]: Rodrigues at a scaled angle reproduces `C` within 1.1e-16 at `f = 1` (AD-043 §4.2) — the
  build uses the stored values there anyway.

### 4.3 Coordinate space of the captured slide

`C` and `t₁` live in the bone's rest frame, like every pose channel. Left alone, a **rest edit** of the jaw bone would
re-orient them: the opening axis is safe for an on-plane jaw with roll 0 (its local X is the world X axis wherever head
and tail sit, `rig.py:462-480` [V]), but moving the head with the tail kept changes the bone's pitch, and the slide
direction would tilt by exactly that change.

**Rule (added 2026-12-04 after J1: the joint will be corrected repeatedly while testing):** a rest edit of a jaw
control's bone (`edit_bone`: head, tail, roll) carries the control **in world space**, in the same `RigCommand`:

`C' = R'ᵀ·R·C·Rᵀ·R'`, `t₁' = R'ᵀ·R·t₁` (`R`, `R'` the rest frames before / after; rows as in `core.rig`)

so the open pose turns by the same world rotation `R·C·Rᵀ` and slides by the same world vector `R·t₁` — only about the
new head. `curve` is unchanged. One Undo step restores bone and control together (one rig value). For an on-plane jaw
with roll 0 that moves only within the plane, `C'` equals `C` up to rounding and only `t₁` changes. Validation of
`C'` (it stays a rotation < 180°, not the identity) holds by construction (a conjugation keeps the angle). Symmetry
(§6) is a world-space property — a turn about the plane normal, a slide perpendicular to it — so a symmetric control
stays symmetric under any edit that keeps the bone on the plane.
This differs on purpose from the lids (AD-043 §15) and the remembered user pose (AD-028 addendum 2026-11-17), which keep
their local meaning: the jaw's joint is the thing being searched for, the open pose is not. The user's channel and
`last_pose` keep the AD-028 rule.

### 4.4 Combination with the manual channel, the gaze and the lids

- **Manual (user) channel on the jaw bone:** "add", the AD-043 L3 rule extended to translation —
  `L_shown = L_jaw ∘ L_user`: `x → R_j·(s·R_u·x + t_u) + t_j` = `BonePose(R_j·R_u, R_j·t_u + t_j, s)`. Without a user
  channel the jaw channel as it is (so `f = 1` shows the stored pose exactly). A function of its own in the jaw module:
  the lid `compose` is not touched (its slider has no translation; its output stays bit-identical).
- **Order in `shown_pose`:** user → gaze (eye bones) → lids (lid bones) → jaw (jaw bones). The Core validation keeps jaw
  bones disjoint from eye and lid bones (§3.3), and the app refuses a jaw bone an eye object links to (§4.5), so the
  order between the three driven sources never matters; it is fixed anyway for determinism.
- **Parent pose:** `Hals` posed by hand moves the jaw as today (F-4); the jaw channel is local.

### 4.5 Capture („Offen übernehmen“)

- **Needs:** a control on the bone; its slider at 0 (else „Kiefer-Regler erst auf 0“); the bone's user channel not the
  identity, with scale 1 (else „ein Kiefer öffnet durch Drehen und Gleiten, nicht durch Skalieren“) and a rotation that
  is not the identity (a pure slide is refused: „ein Kiefer öffnet durch Drehen“); angle ≤ 90° (`PROVISIONAL`).
- **Symmetry (§6)** is applied before anything is stored.
- **Takes** the user rotation as `open_rotation` and the user translation as `open_translation`; capturing again
  replaces both; `curve` stays.
- **Keeps the picture:** in the same step the user channel goes to rest and the slider to 100 % — the jaw stays where it
  was (exactly, or within the symmetrization of §6, which the status line names). **One Undo step:** the `RigCommand`
  plus the companion with **bake semantics** (AD-043 condition C): Undo puts back the capture-time user channel and slider
  value, Redo the post-capture ones, whatever they show at that moment.
- **Assign / clear / curve:** one `RigCommand` each, at rest or in a pose, refused during an interaction. Assigning
  refuses a bone that an eye object links to („ein Augenknochen kann nicht der Kiefer sein“) and an eye / lid bone (the
  Core's rule, as text). The curve slider in the panel shows a **live preview** while dragged (a view-only override of
  `k`, not saved) and commits one step on release (F-13); a drag without change commits nothing.
- **Independent of J1:** the capture takes what the artist posed, wherever the head sits. Moving the head later is a
  rest edit (§4.3).

## 5. Posed state, rest toggle, saving

- **Posed** (AD-043 §5.1 extended): the user's pose, a lid channel, **or** a jaw control with an open pose whose value is
  non-zero. Read through `SkeletonController.posed()` everywhere (refusals of position / topology edits, the HUD, the
  gaze's E2 gate — with the jaw open the gaze drives the eyes, as with an E-pose today).
- **Rest toggle `6`:** pose, lid values **and** jaw values go to rest together (`last_jaw_values`) and come back
  together. "Reset bone" clears the user channel only.
- **Saved:** `"view": {"jaw": {"bones": [[bone id, percent], …]}}` — non-zero entries only, entries for bones without a
  control left out, malformed = skipped like every view section; a loaded scene shows the jaw as saved (the AD-043 L5
  rule).
- **Editing at rest:** topology edits give new points interpolated weights (AD-028 §3.5); the setup names a bone, not
  points, so it is topology-independent.

## 6. Symmetry

- **When:** the edit object has a symmetry plane and the jaw bone lies on it (`bone_mirror.on_plane` with the
  controller's `mirror_plane()` / `mirror_tolerance()`, `skeleton.py:1870-1930`). Otherwise (no symmetry, an off-plane
  jaw, an asymmetric creature) nothing is changed.
- **What symmetric means:** with `n` the plane normal in the bone's rest frame (`R_bᵀ·n_world`), a symmetric channel turns
  about `±n` only and slides perpendicular to `n`.
- **At capture:** the rotation is replaced by its **twist about `n`** (swing–twist decomposition: the quaternion's vector
  part projected onto `n`, renormalized — exact for an input that already turns about `n`), the translation by
  `t − (t·n)·n`. The removed parts are the deviation: swing angle and `|t·n|`.
- **Tolerance (`PROVISIONAL`):** swing ≤ 1° and `|t·n|` ≤ 1 % of the bone length → symmetrize, the status line names the
  correction when it is above 1e-9 („Kiefer symmetrisch übernommen (0,3° / 0,002 korrigiert)“); above → refused
  („Kiefer seitlich gedreht oder verschoben: mit X öffnen, mit Y/Z gleiten“). An undefined twist (180° swing) is above
  the tolerance anyway.
- **Mirroring:** none — an on-plane jaw has no partner; "Knochen spiegeln" never touches `jaw_controls`.

## 7. Deformation: what skinning does, what needs weights, what needs correctives

| Region | Assessment |
|---|---|
| Chin | rigid with the jaw (weights ≈ 1, P-4); LBS is enough [C] |
| Lower lip | rigid with the jaw (≈ 1); enough for opening; lip roll / stickiness would be correctives (later) [C/H] |
| Upper / lower lip transition | clean seam (0 / ≈ 1, P-4): the lips part [C] |
| Mouth corners | **the corrective candidate**: the ≈ 0.5 split collapses under LBS (a chord between two transforms); the slide does not help. First a weight pass (AD-041); a corrective only if it still collapses [V/H] |
| Cheeks, lower face | **a weights matter first**: up to 0.30 jaw weight above the hinge drives the cheeks forward under rotation, more with the slide (P-5) — reduce by painting once J1 has placed the hinge [C/H] |
| In front of the ear | the slide can carry this area slightly forward-down, which reads as condyle motion; optional, by weights [H] |

No new bone is needed for any of these. DQS (AD-028 X-4) stays possible on the same weights and is not part of this AD.

## 8. Later sources (named — not designed)

### 8.1 Lateral excursion, chewing, asymmetric opening

A rigid mandible has six degrees of freedom, so left / right condyle *values* map onto the **same** jaw bone: a yaw
about the bone's vertical through its head plus a lateral slide (both sides forward = protrusion, one side forward =
excursion to the other side). They would be further values on `JawControl` (an additive field each, a later format step)
composed before the open channel: `L_shown = L_open ∘ L_lateral ∘ L_user`. Symmetrization (§6) applies to the open pose
only. No condyle bones.

### 8.2 Correctives driven by the value

Morph targets whose weights follow the jaw value (e.g. „Mundwinkel offen“) — a driver on morph weights read after
`shown_pose`, the entry AD-043 §8.2 names for lid correctives; morph first, skin second keeps them riding the jaw. Its
data (which target, which value range) is its own AD. **Blocker for authoring them comfortably:** a target cannot be
shaped while seeing the pose (F-12) — that is the inverse-deformation work of MODELING_ON_DEFORMED_SURFACES, out of
scope here. **Built as [AD-045](AD-045-CORRECTIVES-SHAPED-IN-THE-POSE.md)** (2026-12-04 … 12-07): shaping in the pose
(slice 1), the link `PointLayerInfo.driver` (slice 2), the driven weight from „Öffnen“ (slice 3, §16).

### 8.3 Animation

Keys on the slider value (AD-028 X-6, as AD-043 §8.1): a recapture of "open" updates every keyed opening.

## 9. Effect on decided documents

| Document | Change |
|---|---|
| AD-043 §3.4 | option B deferred again: the second consumer (the jaw) needs a curved translation channel the generic record would have to model; a third consumer re-opens B (§3.2 here) |
| AD-043 §5.1 / §5.2 | "posed" and the rest toggle include jaw values (§5 here); the lid rules are unchanged — written 2026-12-04 (slice 2) |
| AD-028 §6 / §7.1 | jaw values are view state **saved** in `"view"`; posed includes a non-zero jaw value; the capture's Undo restores the jaw bone's user channel and the slider — written 2026-12-04 (slice 2) |
| AD-REGIONS-01, AD-041 | unchanged: regions and weights are not read or written by this AD |
| CORE_V1_FREEZE §7.1 | entry when slice 1 is built (done 2026-12-04) |
| ATELIER | line R2 (Stage 0 now; the slices when built) |

## 10. Interaction and panel (`PROVISIONAL`; AD-027, AD-030)

- **State:** `SkeletonController.jaw_values` / `last_jaw_values` beside the lid values; the pure evaluation in a new
  `src/mirai/jaw_controls.py` (channel, `g_k`, compose, symmetrize, capture plan, `jaw_state`). It imports `axis_angle`
  / `rodrigues` from `lid_controls` (no copy).
- **`Application` API:** `set_jaw_value(bone, percent, quiet=False)` (no History; refused during an interaction),
  `assign_jaw_bone(bone)`, `clear_jaw_control(bone)`, `capture_jaw_open(bone)`, `set_jaw_curve(bone, k)` (one step),
  `preview_jaw_curve(bone, k | None)` (view-only), `jaw_state()` (what the panel reads). Every new method classified in
  the layer gate as non-mesh (the lesson of `d3f4772`).
- **Panel:** a section „Kiefer“ in the Bone panel (`gui/bone_panel.py`, model in `gui/bone_model.py`), below „Lider“:
  the slider „Öffnen“ (`Strg`+Klick = Zahl), „Kiefer auf 0“; under „Einrichten“: the bone (choice from the rig), „Offen
  übernehmen“, the captured values („Drehung 24°, Gleiten 0,033 = 8 % der Knochenlänge“ or „noch nicht übernommen“),
  „Gleit-Verlauf“ 0–100 (= `k`, live preview while dragging), „Entfernen“; „Handdrehung aktiv“ + reset when the jaw bone
  has a user channel (condition B of AD-043); warnings: the jaw bone off the symmetry plane while symmetry is on. **No
  keys** (`config/keymap.json` untouched).
- **Policies (stage 7):** the slider is view state and runs in any mode; the setup commands are rig commands (allowed in
  pose mode, refused during an interaction).

## 11. Cost

One more channel on one bone: a slider step costs what an E-drag step of the same jaw costs today — the same moved
points (704 on the Gollum head, F-14 / P-4, plus the linked teeth) through the same skin stage [V]. AD-028 §5.4 records
≈ 11 µs per moved point in the container [D] → ≈ 8 ms per step on this head [H]; the evaluation of the channel itself is
a few dozen flops. Slice 3 adds a probe row `--only-jaw` to `experiments/drag_cost/probe_morph_gl.py` (the `--only-lids`
pattern) for the reference PC.

## 12. Slices and Definition of Done (after the build order)

| Slice | Content | Tests |
|---|---|---|
| 1 Core | `JawControl`, `Rig.jaw_controls`, methods, `without_bone` rule, the lid cross-check, the shared rotation validator, v19 (§3.3–§3.5); CORE_V1_FREEZE §7.1 | `tests/test_jaw_control_format.py` (§3.5 point 5); the version pins 19 → 20 |
| 2 App | `jaw_controls.py`; values, posed, toggle, `shown_pose` order; `Application` API; assign / clear / capture / curve with their Undo; `edit_bone` carries a jaw control in world space (§4.3); symmetrize; `"view"."jaw"`; `jaw_state()` | unit tests per function: `f = 0` no channel, `f = 1` the stored pose bit-exact, `g_k` endpoints and monotonicity, **pivot invariance** (the posed head equals `h + R_b·g_k(f)·t₁` exactly for every `f`), compose with a user channel, **a rest edit of the jaw bone carries the control in world space** (§4.3: `R·C·Rᵀ` and
`R·t₁` unchanged within 1e-12 after a head move, one Undo step restores both), symmetrize exact on symmetric input and the refusal above tolerance, mirror-partner points of the shown surface exact mirror images; capture → slider moved → Undo / Redo (bake semantics) |
| 3 Panel + acceptance | the „Kiefer“ section incl. live curve preview and „Handdrehung aktiv“; scenario test; probe row; implementation note here; ATELIER; Praxistest | below |

**Scenario test** (`tests/test_jaw_control_scenario.py`, the `test_lid_scenario` pattern, headless, on
`Gollum_Head_09_rigging_02`): load → assign `Kiefer` (refusal for an eye / lid bone first) → pose E + W in pose mode →
capture (the picture unchanged, „Öffnen“ = 100) → 50 % and the curve at 0 / 0.5 / 1 (the head on `h + R_b·g_k(f)·t₁`) →
the shown surface equals `skinning.evaluate` with the expected channel → the lower teeth follow (`S_b ∘ T`) → a Loop Insert
refused while open → `6` → Loop Insert → `6` → new points follow → Undo to the start, Redo to the end exact → save →
load bit-exact (rig with the control, `"view"."jaw"`, the shown surface) → bone delete of `Kiefer` and Undo →
**`face_regions` of every mesh unchanged from start to end** and no weight written by any jaw command.
Mutation checks (each run by hand, each must fail a step): `f = 1` not the stored pose; the slide rotated with the jaw
(`R·t` instead of `t`); `g_k` replaced by `f`; override instead of add; the toggle leaving the jaw; `without_bone` keeping
a dead reference.

**Regression set (targeted, AGENTS.md §8a):** `test_jaw_scenario`, `test_lid_scenario`, `test_lid_controls`,
`test_lid_control_format`, `test_application_lids`, `test_skinning`, `test_rig`, `test_bone_edit`, `test_bone_mirror`,
`test_bone_link_format`, `test_rigid_parts_scenario`, `test_scene_serialization`, `test_attach`, `test_weight_paint`,
`test_regions`, `test_region_inheritance`, the GUI bone-panel tests; GL tests under `xvfb-run` in their own process.

**DoD:** the tests above; implementation note per slice in this AD; ATELIER updated; Praxistest below.

## 13. Decisions (Entscheidungen, Deutsch)

| # | Frage | Empfehlung | Entscheidung |
|---|---|---|---|
| J1 | Wo sitzt das Kiefergelenk am Gollum-Kopf? Heute knapp über den Zähnen und weit vorn (§2, P-3) | vor das Ohr, etwa auf Höhe des Gehörgangs, auf der Symmetrieebene | **geprüft, passt grob** — Manu 2026-12-04: „Gelenk geprüft, müsste grob passen. Wird wahrscheinlicj noch öfters korrigiert werden müssen die Position. Zeigt sich dann beim testen“. Folge: Ruhe-Änderungen des Kieferknochens behalten die Öffnung in der Welt (§4.3) |
| J2 | Eigene Kiefer-Einrichtung (A) oder allgemeine Regler (B, AD-043 §3.4)? | A, B zurückgestellt mit Begründung (§3.2) | **ja** — Manu 2026-12-03: „der rest wie empfohlen von dir“ |
| J3 | Ein einziger Verlaufswert `k` für das Gleiten? | ja, `g_k(f) = f·((1−k)+k·f)`, Vorgabe 0,5 `PROVISIONAL` | **ja** — dieselbe Antwort |
| J4 | Regler negativ (Zusammenbeißen über die Ruhe hinaus)? | nein, 0–100 % | **ja (0–100 %)** — vom Agenten als Standard genannt, Manu 2026-12-03: „ok, go“ |

Everything else (names, texts, tolerances, the 90° capture limit, the curve's default, the panel layout) is `PROVISIONAL`
and seen in the Praxistest.

## 14. Points for a review of record (Core change)

1. A second specific record instead of the generic B (§3.2) — is the reason (curved translation) sufficient?
2. The cross-check jaw bone ∉ eye / lid bones in the Core (§3.3) vs. in the app.
3. Symmetrization at capture vs. refusal only (§6).
4. "Add" with translation (`R_j·t_u + t_j`, §4.4): a manual slide on the jaw is turned by the open rotation.
5. Saved jaw values open a scene posed (§5, the AD-043 L5 rule).

## 15. Risks and guards

| Risk | Guard |
|---|---|
| A rest edit of the jaw (J1, repeated while testing) re-orients the captured pose | §4.3: the edit carries the control in world space in the same step; a test pins `R·C·Rᵀ` and `R·t₁` across a head move (1e-12) and the one-step Undo |
| Symmetrization changes the picture at capture | only within the tolerance, named in the status line (§6) |
| The cheek drift grows with the slide (P-5) | §7 names it a weights task; the Praxistest looks for it |
| Regions or weights touched by accident | the scenario test pins `face_regions` and the weights layer unchanged |
| Older builds | v19 refused (fail-closed), §3.5 |
| A scene opening posed surprises | the status / HUD say posed; `6` is named in every refusal |

## 16. Not in scope

Lateral excursion / chewing values (§8.1), correctives and their driver (§8.2), shaping targets in the pose, DQS, an
animation system, keymap entries, automatic jaw weights, moving the Gollum jaw bone (J1 is Manu's rest edit), a medically
accurate TMJ model (condyle path along the eminence as a curve — the linear rest-frame slide with `g_k` is the agreed
approximation).

## 17. Implementation note — slice 1 (Core) built (2026-12-04)

Built as §3.3 / §3.5 say, `src/core` and tests only (no `src/mirai`, no panel); Manu waived the review of record, so the
points of §14 are answered at the end of this note. The choices the AD left open:

- **`src/core/rig.py`:** `JawControl` (frozen: `bone`, `open_rotation: Mat3 | None`, `open_translation: Vec3 = (0, 0,
  0)`, `curve: float = JAW_CURVE_DEFAULT` = 0.5 `PROVISIONAL`), validated on its own: `bone` a non-negative `BoneId`; the
  rotation through the lid rule; the translation finite, non-zero only with a rotation („ein Kiefer gleitet nur beim
  Drehen“), a zero slide normalized to `(+0.0, +0.0, +0.0)` so "no slide" has one value (`-0.0` would otherwise survive
  in memory but not through the file, where a zero slide is not written); `curve` a real number (a bool, a string and
  None refused, an int taken as float) with `0 <= curve <= 1` (NaN fails the comparison). Reader `has_slide`.
  `Rig.jaw_controls` is the **fourth** field with default `()`, so `Rig(bones, counter)` and `Rig(bones, counter, lids)`
  keep working. Checked in `Rig.__post_init__` after the lid controls (`_check_jaw_controls`): the bone exists, strictly
  ascending by bone (an unordered tuple is refused, not sorted - the lid precedent), the bone is not in any lid
  control's `bone_ids()` (eye, upper, lower; an eye-only control's eye too). Because the check runs on every rig value,
  it holds whichever control is added second: `with_lid_control` naming a jaw bone as eye or lid is refused as well.
  Readers / updates `jaw_control(bone)`, `with_jaw_control(control)` (insert or replace by bone, `TypeError` for
  anything else), `without_jaw_control(bone)` (`KeyError` when absent), both via `dataclasses.replace`; `without_bone(b)`
  drops the control whose bone is `b` in the same value.
- **Shared rotation validator:** `_lid_rotation` became `_proper_turn` (used by `LidControl` and `JawControl`); the
  tolerances keep their names (`LID_ROTATION_TOLERANCE`, `LID_HALF_TURN_TOLERANCE`; `mirai.lid_controls` imports the
  first) and values. Accept / refuse is unchanged; only the identity refusal's text is generic now („eine übernommene
  Stellung ist gedreht“). A test feeds the same nine matrices to both records and requires the same verdict and value.
- **File:** a control is written `bone, [open_rotation], [open_translation], curve` - `curve` always (so it is required
  on read), a zero slide never; on read an unknown key, an explicit `null`, a written zero slide and an empty
  `"jaw_controls"` list are refused (one spelling each). `"jaw_controls"` follows `"lid_controls"` in the rig dict.
  `JAW_CONTROL_FORMAT_VERSION = 19` heads the content cascade (above lids); 2-19 read; the below-19 check lives in
  `core.serialization` beside the lid one. A rig without jaw controls writes the same text as before (pinned for a bare
  rig at v7, a lid-only rig at v18 and `Gollum_Head_09_rigging_02` byte-identical at v17). `src/interop/goz/manifest.py`
  digests `rig.to_dict()`, so a jaw change counts as a rig change there (intended, as for the lids).
- **`with_bone` stays data only:** the world-space carry of a rest edit (§4.3) belongs to the app's `edit_bone`, which
  writes bone and converted control as one rig value (slice 2). A test pins that the Core's `with_bone` leaves the
  stored values as they are, so slice 2 cannot rely on the Core doing it.
- **Tests:** `tests/test_jaw_control_format.py` (103). Version pins 19 → 20 in the seven files AD-043 §17 lists;
  `test_lid_control_format.py`: the same pin (2-19 read, 20 refused) and carry cases for `with_jaw_control` /
  `without_jaw_control` (its method list is pinned by reflection). Mutations run by hand, each fails a test:
  `without_bone` keeping the jaw control, the lid cross-check off, `with_name` building `Rig(...)` by hand (drops the
  field), the cascade with lids above jaws, the below-19 check off, a zero slide written, a slide without a rotation
  accepted. Targeted runs green: the jaw / lid format tests (176), and `test_rig`, `test_eye_sclera`,
  `test_bone_link_format`, `test_paint_format`, `test_look_format`, `test_look_maps_format`, `test_look_regions_format`,
  `test_lid_controls`, `test_application_lids`, `test_bone_edit`, `test_bone_mirror`, `test_scene_serialization`,
  `test_jaw_scenario`, `test_lid_scenario`, `test_skinning` (412 under `xvfb-run`, none skipped).

**The points of §14, answered by the build:**

1. **A second specific record (A) instead of the generic B — sufficient?** Yes. What the jaw needed beyond a lid side
   is exactly the two things a linear "pose at 100 %" record lacks: a translation and its curve. What the two records
   share was shared at function level without a common type - the rotation rule (`_proper_turn`), the
   "references exist, ascending, one per key" shape, the `replace`-carry and its reflected method list - at a cost of
   about 140 lines in `rig.py`. B stays the step for a third consumer (brows, cheeks); it would then absorb both records
   behind a format step, and the shared validator is the piece it would start from.
2. **Cross-check jaw bone ∉ eye / lid bones in the Core or the app?** In the Core, and the build shows why: as a
   `Rig` invariant it holds for every rig value - a loaded file, either order of assignment, an Undo / Redo of any rig
   command - so §4.4's "the order between the driven sources never matters" is guaranteed, not hoped for. It costs one
   set lookup per control. The check that is not about the rig - an eye **object** linked to the jaw bone
   (`SceneObject.bone`) - stays in the app (§4.5), because it spans scene objects.
3. **Symmetrization at capture vs. refusal only?** Not decided by slice 1: the Core stores any valid pose and checks no
   symmetry (§3.3), so either rule fits the same record and file. The recommendation stands (symmetrize within the
   tolerance, name the correction, refuse above) and is built in slice 2; switching to refusal-only later needs no
   format change.
4. **"Add" with translation (`R_j·t_u + t_j`).** The record is unaffected; but reading the pose gesture for this answer
   (`BoneGesture`, `src/mirai/controllers/skeleton.py:266-377`) shows a consequence slice 2 must handle: the gesture
   computes its frame and head from the **user** pose only (`skin_transforms(rig, skeleton.pose)`), so with the jaw slider
   above 0 a manual `W` on the jaw moves the shown jaw by `R_b·R_j·R_bᵀ·d` - turned against the mouse by the slider's share of the open
   angle (`f·θ`) - and starts from the user-posed head, not the shown one. `E` about the opening axis
   commutes with an on-plane opening and is not visibly affected. The main authoring path is unaffected (the capture
   needs the slider at 0). Recommendation for slice 2: keep "add" (it keeps `f = 1` the stored pose and a manual
   channel meaningful at every `f`), and let `BoneGesture` build its frame through the jaw channel for a jaw bone
   (`F·R_j` for the move, the shown head as the pivot), with a test that a `W` drag on an open jaw follows the mouse.
   The lid sliders have the rotation-only half of the same effect today (AD-043); not changed here.
5. **Saved jaw values open a scene posed (the L5 rule).** Unaffected by slice 1 (values are view state, slice 2). The
   lid sliders already follow the rule since AD-043 slice 2; nothing found in this build argues against extending it
   to the jaw.

## 18. Implementation note — slice 2 (app) built (2026-12-04)

Built as §4–§6, §10 and §12 say, in `src/mirai` and tests (no panel, no keys, `config/keymap.json` untouched). The
choices the AD left open:

- **`src/mirai/jaw_controls.py`** (pure, headless): `JawValues` (frozen; `(bone, percent)` rows ascending, non-zero
  only, clamped to 0…100, `to_dict` / strict `from_dict` = `{"bones": [[id, percent], …]}`), `slide_fraction` (`g_k`,
  `f = 1` returns exactly 1.0), `jaw_channel` (None at `f = 0` or without an open pose; `BonePose(C, t₁)` as stored at
  `f = 1`; else Rodrigues about `C`'s cached axis by `f·θ` and `g_k(f)·t₁` — `axis_angle` / `rodrigues` /
  `is_near_identity` imported from `lid_controls`), `jaw_channels(rig, values, preview)`, `compose` (`BonePose(R_j·R_u,
  R_j·t_u + t_j, s)`; the lid `compose` is untouched), `shown_pose`, `symmetrize` (twist about `n` by the quaternion's
  projected vector part; an input with `R·n = n = Rᵀ·n` and `t·n = 0` **exactly** comes back as the same objects — for
  the Gollum jaw `n` is `(1, 0, 0)` exactly in the rest frame, and the twist path then yields exact zeros in the X row
  and column too), `carried` (§4.3; an unchanged rest frame returns the control object itself), `world_open`,
  `plan_capture`, `jaw_state` (`JawInfo`: value, captured angle, slide and slide / bone length, stored and shown curve,
  „Handdrehung aktiv“, off the plane). Texts and tolerances as §4.5 / §6 (`PROVISIONAL`).
- **`SkeletonController`:** `jaw_values` / `last_jaw_values`, `jaw_preview` (`(bone, k)`, view only, cleared by any
  jaw rig step, a scene reset and when its control goes), `jaw_channels()` cached per (rig, values, preview). `posed()`
  adds the jaw; `6` takes pose, lid and jaw values together; `_prune` drops values (and a preview) of bones without a
  control — as for the lids, a value does not come back on Undo. Commands: `set_jaw_value`, `load_jaw_values`,
  `jaw_state`, `assign_jaw_bone` (refuses a bone an eye object links to before the Core's eye / lid rule; an existing
  control = „unverändert“, no step), `clear_jaw_control`, `set_jaw_curve` (a value equal to the stored one commits
  nothing), `preview_jaw_curve`, `jaw_capture_blocker`, `capture_jaw_open` (`RigCommand` + `JawCaptureCommand` in one
  `CompositeCommand`, bake semantics as `LidCaptureCommand`). Symmetry applies when the edit mesh has a symmetry
  definition and the jaw bone is `bone_mirror.on_plane` with `mirror_plane()` / `mirror_tolerance()`; the status line
  names a correction above 1e-9 („Kiefer symmetrisch übernommen (0,4° / 0,002 korrigiert)“).
- **Shown pose** (`ObjectController.shown_pose`): user → gaze → lids → jaw; the gaze's E2 gate counts an open jaw as a
  pose (as §5 says).
- **`edit_bone`** converts the jaw control with `carried(old, new)` inside the same rig value, so the one `RigCommand`
  restores bone and control together; `with_bone` in the Core stays data only (§17).
- **§17 point 4, the pose gesture:** for a bone with an active jaw channel `BoneGesture` takes its transforms from the
  shown pose (the shown head and parent) and its frame as `F·R_j`. Then a user delta `Fᵀ·d` shows as `d` (W follows the
  mouse) and a user turn `(F·R_j)ᵀ·Q·(F·R_j)` shows as `Q` about the shown joint (E). With the jaw at 0 nothing changes;
  lid bones keep the old behaviour (AD-043).
- **`Application`:** `set_jaw_value`, `jaw_value`, `jaw_values`, `jaw_state`, `assign_jaw_bone`, `clear_jaw_control`,
  `capture_jaw_open`, `jaw_capture_blocker`, `set_jaw_curve`, `preview_jaw_curve` — each in `layer_declarations` as
  non-mesh. `view_state` writes `"view"."jaw"` and reads it back (a bone without a control left out, a malformed
  section skipped).
- **Tests:** `tests/test_jaw_controls.py` (14: values, `g_k` endpoints / monotone / overlap, the channel at 0 / 1 /
  between, pivot invariance for `k` = 0 / 0.5 / 1 within 1e-15 and a visible difference to a turned slide, compose,
  the world-space carry for head / tail / roll edits within 1e-12, symmetrize exact on symmetric input and removing
  swing / side slide, the capture plan's refusals, the Core's eye / lid rule, `jaw_state`) and
  `tests/test_application_jaw.py` (17, on `Gollum_Head_09_rigging_02`: assign / clear / curve / capture as one step
  each with refusals, values as view state, posed and the locks, `6` with pose + lids + jaw, the shown pose's "add"
  after the lids, the shown head on `h + R_b·g_k(f)·t₁` for `k` = 0 / 0.5 / 1, capture keeps the picture bit-exact,
  symmetrization with **all 1,430 mirror pairs** of the edit mesh exact mirror images at 30 % and 100 %, capture →
  slider and hand moved → Undo / Redo bit-exact, the curve preview without a step, the head moved by `edit_bone` with
  `R·C·Rᵀ` / `R·t₁` kept within 1e-12 and one Undo restoring both, delete of `Kiefer` and Undo, save / load with
  `"view"."jaw"` and format 19, a `W` drag on the jaw at 70 % following `screen_delta_to_world` within 1e-12 and `E`
  keeping the shown joint). Mutations run by hand, each fails a test: the gesture frame without `R_j`; `f = 1` not the
  stored pose; the slide turned by the jaw (`R·t`); `g_k` replaced by `f`; override instead of add; `6` leaving the
  jaw; no world-space carry; no symmetrization; the companion's Undo a no-op; `_prune` keeping values; `posed()`
  ignoring the jaw; no eye-link refusal at assign.
- **Targeted regression run** (AGENTS.md §8a, under `xvfb-run`): 694 green, none skipped — the two new files and `test_jaw_control_format`, `test_jaw_scenario`, `test_lid_scenario`,
  `test_lid_controls`, `test_lid_control_format`, `test_application_lids`, `test_skinning`, `test_rig`, `test_bone_edit`,
  `test_bone_mirror`, `test_bone_link_format`, `test_rigid_parts_scenario`, `test_scene_serialization`, `test_attach`,
  `test_weight_paint`, `test_regions`, `test_region_inheritance`, `test_gui_bone_panel_model`, `test_gui_bones`,
  `test_layer_gate`, `test_view_state`, `test_application_rig`, `test_eye_gaze`, `test_bone_chain`.
  `test_gui_bone_panel_window` and `test_main_wiring` skip in this container (no `imgui_bundle` / `pyglet`): not run here.

**Open for slice 3:** the „Kiefer“ section in the Bone panel (§10, live curve preview through `preview_jaw_curve` /
`set_jaw_curve` on release), the scenario test `test_jaw_control_scenario.py` (incl. `face_regions` and weights pinned
unchanged), the probe row `--only-jaw`, ATELIER, Praxistest.

## 19. Implementation note — slice 3 (panel, acceptance) built (2026-12-04)

Built as §10 / §11 / §12 say; `src/core` and `src/mirai` untouched (the panel needed nothing beyond the slice-2 API and
`Application.reset_bone_pose` from AD-043 §19); `config/keymap.json` untouched, no keys. Where the AD left a choice open:

- **Panel** (`src/gui/bone_panel.py` `_jaw*`, model `src/gui/bone_model.py` `JawPanelState` / `JawRow` /
  `jaw_panel_state` and the actions `set_jaw`, `jaw_to_zero`, `preview_jaw_curve`, `commit_jaw_curve`): a collapsing
  section „Kiefer“ below „Lider“, **closed at start** like „Lider“. Order: „Kiefer offen = Pose (6 = Ruhe)“ while the
  jaw poses the rig; the slider „Öffnen“ per control (0…100 %, `always_clamp`, so Strg+Klick types a number that is
  clamped; dragging calls `set_jaw_value(..., quiet=True)`, the release one status line; with more than one control
  the label carries the bone name), „Kiefer auf 0“ (view state, no Undo step), then „Einrichten“: per control
  „Kiefer: <Knochen>“, „Offen übernehmen“ (greyed with `jaw_capture_blocker` as tooltip) beside the captured values
  („Drehung 23°, Gleiten 0,032 = 8 % der Knochenlänge“ or „noch nicht übernommen“), the slider „Gleit-Verlauf“ 0–100
  (= `k`·100; while dragged `preview_jaw_curve`, on release `set_jaw_curve` — one Undo step, the stored value again
  commits nothing and ends the preview), „Entfernen“, „Handdrehung aktiv: <Knochen>“ + „Zurücksetzen“ when the jaw
  bone's user channel is not the identity (condition B), and the warning off the symmetry plane. At the end the bone
  choice „Kiefer wählen …“: every bone that is not yet a jaw and not an eye / lid bone of a lid control; a bone an eye
  object links to is offered and refused by the app (its status line says why). Texts German, `PROVISIONAL`.
- **Several jaws:** the Core allows one control per bone and any number of them; the panel shows a block per control
  (the Gollum scene has one). Nothing else changes for two.
- **Off-plane warning** (`bone_model.TEXT_OFF_PLANE`): „Kiefer liegt nicht auf der Symmetrieebene – „Offen übernehmen“
  macht nichts symmetrisch; Kopf und Spitze in Ruhe auf die Ebene setzen“ — from `JawInfo.off_plane` (only while the
  edit mesh has a symmetry plane).
- **Scenario test** (`tests/test_jaw_control_scenario.py`, headless, the `test_lid_scenario` pattern): §12's steps on
  `Gollum_Head_09_rigging_02`. The refusals first (`Bone_Auge_Links`, which `Auge_Links` links to; then
  `Bone_Upper_Lid_Left` while a lid control uses it — the lid control undone again); the opening by hand through the
  driver: `5`, `X` + `E` held (12.6°), `Z` + `W` and `Y` + `W` (forward-down; the test asserts the slide's world X is
  exactly 0 and the chin goes down); capture bit-exact; 25 / 50 / 75 % with the curve at 0 / 0.5 / 1 (the shown head on
  `h + R_b·g_k(f)·t₁` within 1e-15, the surface `skinning.evaluate` with the channel computed in the test — not through
  `jaw_channel`); `LowerTeeth ZBrush` drawn as `S_b ∘ T` (1e-12) and moved; a manual `W` nudge while half open adds
  (`R_j·t_u + t_j`), condition B names it, its reset restores the pure slider channel; Loop Insert refused while open →
  `6` → Loop Insert in the jaw's points → `6` → the new points follow; Undo to the start / Redo to the end exact; save
  → load (rig, `"view"."jaw"`, shown surface bit-exact; the scene opens posed); delete of `Kiefer` takes the control in
  the same step, Undo brings everything back. **Regions and weights:** every jaw command runs through a guard that
  compares `face_regions` and the weights layer of **every mesh object** before and after it (21 calls); before the
  Loop Insert they equal the start; the Loop Insert is the only step that writes them (only in the edit object); after
  Undo to the start they equal the start, and at the end (after save / load, delete and Undo) they equal the start plus
  that one Loop Insert.
- **Mutation checks** (run by hand, each made the scenario fail in its step): `f = 1` through Rodrigues →
  `capture_keeps_the_picture`; the slide turned with the jaw (`R·t`) → `half_open_on_every_curve` (k = 0, 25 %); `g_k`
  replaced by `f` → `half_open_on_every_curve` (k = 0.5, 25 %); override instead of add → `a_manual_nudge_adds`; `6`
  leaving the jaw → `loop_insert_at_the_jaw`; `without_bone` keeping the control → `delete_the_jaw_bone_and_undo` (the
  Rig's own reference check raises there).
- **Panel tests:** `tests/test_gui_bone_panel_model.py` (+6, headless, on the Gollum scene: choices without lid bones
  and without the jaw, the setup row from „noch nicht übernommen“ through capture, the captured text, condition B and
  its reset, the slider as view state and „Kiefer auf 0“, the curve preview without a step and the release as one
  step, „Entfernen“, the off-plane warning after a head move off X = 0) and `tests/test_gui_bone_panel_window.py` (+3
  under `xvfb-run`: the section opened; the eye bone refused and `Kiefer` chosen in the combo; capture greyed then
  pressed; the manual reset keeping the current bone; a slider click = view state with one status line; „Kiefer auf 0“;
  „Entfernen“; a real mouse drag on „Gleit-Verlauf“ — previews only while dragging, one step on release with the last
  value; Strg+Klick 250 → 100).
- **Probe row** `--only-jaw` (`experiments/drag_cost/probe_morph_gl.py`, §11): 200 steps per row, the frame and the draw
  separately, the `--only-lids` pattern. Rows `Oeffnen` (sweep 2 → 100 → 2 % through `set_jaw_value(..., quiet=True)`)
  and `Gleit-Verlauf` (at 70 %, the curve 0 → 100 → 0 through `preview_jaw_curve`). The scene as saved has no jaw
  control, so the probe sets one up through the same API (23° about X, slide 0.012 down / 0.03 forward, captured).
  Container [C] (llvmpipe software GL, not the reference PC; the same run of `--only-lids` for comparison, this
  container is slower than the one of AD-043 §19):

  | Row | Points moved | Step p50 / p95 | Draw p50 / p95 | Step + draw p95 |
  |---|---|---|---|---|
  | `Oeffnen` | 704 | 3.33 / 4.36 ms | 11.82 / 13.81 ms | 17.92 ms |
  | `Gleit-Verlauf` | 704 | 3.47 / 4.17 ms | 12.19 / 14.20 ms | 18.07 ms |
  | `Blinzeln` (lids, same run) | 401 | 2.80 / 3.51 ms | 10.51 / 13.69 ms | 19.04 ms |

  704 moved points = F-14. The step is about half of §11's estimate (≈ 8 ms); the draw is a software rasteriser's, and
  the lid rows are over the bar in this container too. Only the reference PC decides.
- **Targeted regression run** (AGENTS.md §8a, under `xvfb-run`): 668 green, none skipped — the new
  `test_jaw_control_scenario` and the §12 set (`test_jaw_controls`, `test_application_jaw`, `test_jaw_control_format`,
  `test_jaw_scenario`, `test_lid_scenario`, `test_lid_controls`, `test_lid_control_format`, `test_application_lids`,
  `test_skinning`, `test_rig`, `test_bone_edit`, `test_bone_mirror`, `test_bone_link_format`,
  `test_rigid_parts_scenario`, `test_scene_serialization`, `test_attach`, `test_weight_paint`, `test_regions`,
  `test_region_inheritance`, `test_gui_bone_panel_model`, `test_gui_bones`, `test_layer_gate`, `test_view_state`,
  `test_application_rig`); in their own processes `test_gui_bone_panel_window` 11 and `test_main_wiring` 39 green
  (`imgui-bundle` / `pyglet` installed from `requirements-dev.txt` in this container).

## Praxistest „Stufe 0“ für Manu — Gelenk prüfen (Deutsch, ca. 15 Minuten, ohne neuen Code)

Szene `scenes/Gollum_Head_09_rigging_02.mirai.json` laden (vorher eine Kopie speichern).

1. **Kiefer sichtbar machen:** im Outliner `Hals` und `Kiefer` einblenden (beide sind ausgeblendet).
2. **Ruhe:** `6`, falls posiert — Kopf und Spitze lassen sich nur in Ruhe ändern.
3. **Gelenk ansehen:** von der Seite. Der Kopf von `Kiefer` liegt heute bei Y 0,281 / Z −0,018 — knapp über den Zähnen,
   deutlich vor dem Ohr. Wo würdest du das Kiefergelenk setzen? Anatomisch: knapp vor dem Ohr, etwa auf Höhe des
   Gehörgangs.
4. **Kopf versetzen:** im Bone-Panel `Kiefer` wählen, „Kopf“ Y und Z ändern (X bleibt 0). Gewichte bleiben, die
   Unterzähne bleiben in Ruhe exakt stehen. Ein `Strg+Z` nimmt es zurück.
5. **Nur Drehen:** `5`, `E`, `X`, öffnen. Wandert das Kinn eher nach hinten zum Hals als nach unten (die Tür)?
6. **Drehen + Gleiten von Hand:** zusätzlich `W` (von der Seite schauen, damit nichts seitlich wandert) leicht nach
   vorn-unten. Sieht das Öffnen natürlicher aus? Notier grob: Öffnungswinkel (die Statuszeile zeigt ihn) und wie weit du
   geschoben hast.
7. **Weiche Teile beobachten:** Mundwinkel (fallen sie zusammen?), Wangen (wandern sie mit nach vorn?), vor dem Ohr.
8. **Antwort für J1:** „Gelenk passt so“ oder „Gelenk nach …“ (mit den Zahlen aus Schritt 4). Wenn du den Kopf
   versetzt behalten willst: Szene speichern.

## Praxistest für Manu nach dem Bau (Deutsch, ca. 20 Minuten)

`python src/main.py`, Szene `scenes/Gollum_Head_09_rigging_02.mirai.json` laden (vorher eine Kopie speichern), Knopf
„Bone [+]“, ganz unten den Abschnitt **„Kiefer“ aufklappen** (er startet zu, unter „Lider“; ist das Panel länger als das
Fenster, scrollt es mit dem Mausrad).

1. **Kiefer wählen:** unter „Einrichten“ → „Kiefer wählen …“ → `Kiefer`. (Gegenprobe vorher: `Bone_Auge_Links` wählen
   → abgelehnt, die Statuszeile sagt „ein Augenknochen kann nicht der Kiefer sein“.) Es steht „Kiefer: Kiefer“ und
   „noch nicht übernommen“; „Offen übernehmen“ ist grau (Tooltip: der Kiefer ist in Ruhe).
2. **Offen stellen:** Pose-Modus (`5`), `Kiefer` als aktuellen Knochen wählen (Liste oben im Panel). Von der Seite
   schauen. `E`, `X`: öffnen. Dann `W` mit `Z` (nach vorn) und mit `Y` (nach unten) gleiten, bis der Kiefer ganz offen
   so aussieht, wie du willst. Unter dem Kiefer steht „Handdrehung aktiv“.
3. **„Offen übernehmen“:** nichts springt, „Öffnen“ steht auf 100 %, daneben „Drehung …°, Gleiten … = … % der
   Knochenlänge“, „Handdrehung aktiv“ ist weg. `Strg+Z`: deine Handstellung ist wieder da; `Strg+Y`. (Liegt der
   Kiefer nicht auf der Symmetrieebene, steht dort eine Warnung; ein schief gedrehter Griff wird beim Übernehmen
   abgelehnt.)
4. **Regler „Öffnen“ ziehen:** 0 → 100 % langsam. Drehen und Gleiten laufen gleichzeitig. Bleibt der Drehpunkt, wo er
   soll (vor dem Ohr)? Wirkt das Öffnen natürlicher als die Tür? `Strg`+Klick auf den Regler: Zahl eintippen (über 100
   wird 100). „Kiefer auf 0“ stellt ihn zurück.
5. **„Gleit-Verlauf“:** „Öffnen“ auf etwa 50 %, dann „Gleit-Verlauf“ ziehen: das Bild folgt live. Bei 0 gleitet der
   Kiefer gleichmäßig mit, bei 100 dreht er anfangs fast nur und gleitet erst gegen Ende. Loslassen = ein Undo-Schritt.
   Welcher Wert sieht für Gollum am besten aus? (Vorgabe 50.)
6. **Hand + Regler:** bei halb offenem Kiefer im Pose-Modus mit `W` ein wenig schieben: es kommt zum Regler dazu,
   „Handdrehung aktiv“ erscheint; „Zurücksetzen“ daneben nimmt nur sie weg.
7. **Zähne und weiche Teile:** die Unterzähne gehen mit. Mundwinkel, Wangen, vor dem Ohr — wo zieht es falsch? (Das
   sind Gewichte, §7; nichts davon ändert der Regler.)
8. **Gelenk versetzen (J1):** „Kiefer auf 0“, `6` falls noch posiert, im Bone-Panel `Kiefer` wählen und den „Kopf“ Y / Z
   ändern (X bleibt 0). Danach „Öffnen“ wieder auf 100 %: gleicher Öffnungswinkel, gleiche Gleitrichtung, nur um den
   neuen Gelenkpunkt — kein neues „Offen übernehmen“ nötig. Ein `Strg+Z` nimmt das Versetzen zurück.
9. **Pose und Ruhe:** bei halb offenem Kiefer (Pose-Modus aus, `5`) einen Punkt am Kopf mit `W` verschieben: abgelehnt
   mit Hinweis auf `6`. `6`: Kiefer zu, Regler auf 0; `6` wieder: der Kiefer ist zurück. In Ruhe ein Loop Insert am
   Kinn; `6` zurück: die neuen Punkte gehen mit.
10. **Speichern / Laden:** speichern, neu laden: die Einrichtung ist da, „Öffnen“ steht wie gespeichert (die Szene
    öffnet dann als Pose, wie bei den Lidern).
11. **Flüssig?** „Öffnen“ und „Gleit-Verlauf“ schnell hin und her ziehen. Dazu der Messlauf
    `python experiments/drag_cost/probe_morph_gl.py --only-jaw` und die Ausgabe in den Chat.
12. **Panel:** Ist der Abschnitt „Kiefer“ unter „Lider“ brauchbar? Texte verständlich? (Layout vorläufig, Mirai UX
    gestaltet später.)

Antwort grob: „passt“ oder was stört — und der Gleit-Verlauf, der dir gefällt.

## Prüfung der Vorlage für Manu (Deutsch)

1. **Verständlich?** die Kurzfassung oben.
2. **Optionen:** §3.2 (wo die Einrichtung wohnt, warum kein zweiter Knochen), §4.2 (die Kurve), §6 (Symmetrie).
3. **Nur deine Fragen:** J1–J4 beantwortet (J1 am 2026-12-04: Gelenk passt grob, wird beim Testen nachkorrigiert →
   §4.3: Versetzen des Gelenks behält die Öffnung).
4. **Nächster Schritt:** Scheibe 1 (Core, Format 19) ist gebaut (2026-12-04, §17). Scheibe 2 (App: Regler, Pose,
   Einrichten / Übernehmen mit Undo, Versetzen des Gelenks in der Welt) ist beauftragt (2026-12-04, „Slice 2 in neuer
   Session bauen“) und ist gebaut (2026-12-04, §18): Regler „Öffnen“ als Ansichtszustand, Pose / `6` / Speichern,
   Einrichten / Entfernen / Gleit-Verlauf / „Offen übernehmen“ mit Undo, Versetzen des Gelenks behält die Öffnung in der
   Welt, `W` am geöffneten Kiefer folgt jetzt der Maus. Scheibe 3 (Abschnitt „Kiefer“ im Bone-Panel, Szenario-Test,
   Messzeile) ist beauftragt (2026-12-04, „Slice 3 in neuer Session bauen“) und gebaut (2026-12-04, §19). Alle drei
   Scheiben sind gebaut; jetzt der Praxistest „nach dem Bau“ oben.
