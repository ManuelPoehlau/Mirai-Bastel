# AD-043 — Lid controls: lid bones driven by sliders between rest and a captured "closed" pose

**Status:** **PROPOSED (2026-12-02)** — docs only; nothing built. Stops here for Manu's decisions (§13) and, because
the recommendation needs a `src/core` field and a format bump (§3.5), for the main project's second opinion (§14).
**Review 2026-12-02 (planning project, not the independent second opinion):** §14 points 1–5 agreed as recommended,
with conditions A–C for slices 1/2 and a Praxistest note (§14.1).
**Decided (Manu, 2026-12-03): L1–L8 „ja“** — every recommendation in §13, including L7 (the Core field, format 18).
**Build order (Manu, 2026-12-03: „Slice 1 in neuer Session bauen“):** slice 1 goes ahead without waiting for the
independent second opinion; the planning-project review (§14.1) with conditions A–C is the review of record for it.
**Slice 1 (Core) BUILT (2026-12-03)** — `LidControl`, `Rig.lid_controls`, the rig updates via `dataclasses.replace`
(condition A), scene format 18; implementation note §17. Slices 2 (app) and 3 (panel, acceptance) open.
**Slice 2 ordered (Manu, 2026-12-03: „Slice 2 in neuer Session bauen“)** — the app part per §12 (conditions C binding,
B prepared through `lid_state()`), in a fresh session.
**Slice 2 (app) BUILT (2026-12-03)** — `mirai.lid_controls`, the sliders as saved view state, posed / rest toggle,
the `shown_pose` order, the `Application` API with assign / clear / capture / mirror as one Undo step each (condition C
tested), `lid_state()` (condition B's state); implementation note §18. Slice 3 (panel, scenario, probe row, Praxistest)
open.
**Slice 3 ordered (Manu, 2026-12-03: „Slice 3 in neuer Session bauen“)** — the panel and the acceptance per §12, in a
fresh session.
**Slice 3 (panel, acceptance) BUILT (2026-12-03)** — the „Lider“ section in the Bone panel (incl. condition B's
„Handdrehung aktiv“ + reset and the warnings), `tests/test_lid_scenario.py` with the five mutation checks, the probe row
`--only-lids`; implementation note §19. All three slices built; open: Manu's Praxistest (below) and the reference-PC run
of the probe row (§7.3).
**Mode (M5):** Architecture Gate (Type C). One throw-away probe in the scratchpad (§7.1; not committed).
**Baseline:** `main` @ `4d33701` ("gollum scene file") = the working branch, clean tree. Every code fact below was read
there (file:line).
**Answers:** the handoff questions 1–6 (where the lid setup lives, slider → pose, posed vs editing, mirroring, cost,
animation); AD-036 §6 "Blink: morph targets or lid bones" (its table, `:385`) and its "axis-limited driver" row.
**References (binding):** [AD-028](AD-028-SKELETON-AND-SKINNING.md) (S1–S8; §5.1 LBS; §6 pose as view state; §7.1
posed; X-4 DQS; X-6) · [AD-036](AD-036-EYES-TEETH-AND-LIDS-ON-THE-RIG.md) §5 (gaze as a pose source — the precedent for
"a value drives a bone"), §6 (lids) · [AD-041](AD-041-WEIGHT-PAINTING.md) §6 / slice 4 (L/R pairs) ·
[AD-025](AD-025-TOPOLOGY-PROVENANCE-AND-POINT-LAYERS.md) §19 (saved sliders, no Undo per drag, the bake's companion) ·
[AD-027](AD-027-INTERACTION-LAYER-SESSION-SLOT.md) (controllers, stage-7 policies) · [AD-030](AD-030-GUI-FRAMEWORK.md)
(panels read state, call `Application`) · [CORE_V1_FREEZE](CORE_V1_FREEZE.md) §7.
**Tags:** **[V]** verified in code at `4d33701` (file:line) · **[C]** measured or counted in the container (Linux,
Python 3.13.18, NumPy 2.5.3 — not the pinned 2.2.6; software GL under `xvfb-run`) · **[D]** a number recorded in a
decided document (named) · **[H]** estimate or arithmetic. No number here is a reference-PC number. `PROVISIONAL`
marks every agent choice the Artist has not verified (names, texts, panel rows, ranges, tolerances).

## Kurzfassung für Manu (Deutsch)

**Worum es geht:** Am Gollum-Kopf sollen sich die Lider per Regler öffnen, schließen und blinzeln — mit deiner Methode
(2026-12-02): ein Lidknochen pro Lid, Kopf in der Augapfelmitte, Elternknochen „Hals“, die Lidpunkte nur auf ihrem
Lidknochen gewichtet, nie auf dem Augenknochen. Ein Regler dreht den Lidknochen zwischen Ruhe (0 %) und einer von dir
eingestellten Stellung „geschlossen“ (100 %). Entschieden 2026-12-03 (L1–L8 „ja“) und gebaut 2026-12-03 (drei
Scheiben, §17–§19); offen ist dein Praxistest (am Ende).

**Empfehlung in einem Satz:** Pro Auge eine **Lid-Einrichtung** im Rig (welcher Knochen ist Ober-, welcher Unterlid,
und ihre Stellung „geschlossen“), die du links einrichtest und nach rechts spiegelst; die Regler sind Ansichtswerte wie
die Morph-Regler (gespeichert, kein Undo pro Ziehen) und drehen den Lidknochen um seinen Kopf — also um die Augenmitte —
um den passenden Bruchteil des Schließwinkels.

**Was das konkret heißt:**

- **Einrichten (einmal, links):** im Bone-Panel, Abschnitt „Lider“: Augenknochen, Ober- und Unterlid-Knochen wählen.
  Dann im Pose-Modus beide Lidknochen von Hand (E) so drehen, wie das Auge geschlossen aussieht — Oberlid runter,
  Unterlid etwas hoch, bis sie sich treffen — und „Geschlossen übernehmen“. Das Bild bleibt dabei stehen: der Regler
  „Blinzeln L“ steht danach auf 100 %, deine Handdrehung ist in die Einrichtung gewandert. Ein `Strg+Z`.
- **Rechts:** „Rechts aus Links“ — die Einrichtung wird über die Knochenpaare aus AD-041 gespiegelt (Bone_…_Left ↔
  Bone_…_Right). Einmalig: danach kannst du rechts eigens nachstellen.
- **Regler:** Blinzeln (beide), Blinzeln L / R, Oberlid L / R, Unterlid L / R. Sie addieren sich (beide + Seite +
  einzelnes Lid), bei „geschlossen“ ist Schluss, negativ = weiter offen.
- **Halb / ganz blinzeln:** 50 % dreht jedes Lid um die Hälfte seines Schließwinkels, 100 % ist genau deine
  übernommene Stellung. Die Lidpunkte drehen sich um die Augenmitte — sie bleiben auf der Kugel und sinken nicht in den
  Augapfel (das tat die alte Mischung mit dem Augenknochen, AD-036 §6).
- **Regler ≠ 0 ist eine Pose:** Verschieben und Topologie am Kopf sind gesperrt wie bei jeder Pose; `6` (Ruhe) nimmt
  Pose **und** Lider zusammen weg und wieder her. Gewichte malen geht auch mit halb geschlossenem Auge.
- **Später, ohne Umbau:** Lider folgen dem Blick hoch/runter und Korrektur-Formen je Blickwinkel kommen als weitere
  Quellen auf **dieselben** Lidknochen dazu; eine Animation würde die Reglerwerte keyen, nicht die Knochen.

**Kosten (Container, nicht dein PC):** ein Blinzel-Schritt beider Augen ≈ 2 ms (p95 2,8 ms) bei heute 401 Lidpunkten;
erwartet auf deinem PC deutlich unter 16,7 ms — flüssig. Messen kann das nur dein PC (Messzeile nach dem Bau, §7.3).

**Datenformat:** die Lid-Einrichtung ist Dokument-Inhalt (Undo, Speichern, Knochen löschen / umbenennen / spiegeln) und
gehört ins Rig: ein neues Feld im Core, **Dateiformat 18**. Das braucht dein Go und die Zweitmeinung im Hauptprojekt.
Ältere Builds lehnen solche Dateien ab, statt die Einrichtung beim Speichern still zu verlieren.

**Beim Lesen der Szene gefunden (zur Kenntnis):** im Kopf „Gollum_backup_noscale1 ZBrush“ (2 962 Punkte) tragen
89 Punkte noch Gewicht auf `Bone_Auge_Links` (60 davon zusammen mit einem Lidknochen) — nach deiner Methode sollten sie
das nicht; rechts gibt es keine solchen Punkte. `Bone_Lower_Lid_Right` hat **keine** Punkte (links 23). Von den 189
Oberlid-Punkten je Seite haben nur 4 den vollen Wert; die übrigen haben einen Rest am Objekt (der bleibt in jeder Pose
stehen). Das blockiert nichts — die Regler drehen, was gewichtet ist —, aber das Blinzeln sieht erst gut aus, wenn die
Lidgewichte fertig sind.

**Deine Entscheidungen** (2026-12-03: alle „ja“, §13): L1 was „geschlossen“ heißt, L2 die Regler,
L3 Handdrehung + Regler, L4 Pose und Ruhe-Taste, L5 Speichern, L6 Spiegeln, L7 die Core-Änderung, L8 das Panel.

---

## 0. Inputs and what this AD does with them

| Input | Here |
|---|---|
| Artist (Manu, 2026-12-02): one lid bone per lid, head at the eyeball centre, parent `Hals`; lid points weighted to their lid bone only, never to the eye bone | the mechanism drives exactly these bones (§4); AD-036 §6's 0.3–0.5 eye-bone weights are superseded for this method (§9) |
| Artist: a slider sets a lid bone's rotation between rest (0) and an artist-captured closed pose (100) | §4.2 (angle scaling about the bone head), §4.5 (capture) |
| Artist: lid bones + sliders first; mirrored bones / weights first (done, AD-041 slice 4) | §6 uses the AD-041 pairs; nothing new for pairing |
| Artist: later, lids follow the gaze up/down; lid correctives per gaze angle; the mechanism must carry those (same lid bones, additional value sources); do not build them | §8.2: named, with where they enter; not designed |
| Assumed; **confirmed (L2, Manu 2026-12-03):** seven sliders, values add, clamp at closed, negative = wider | §4.1 |
| Assumed: a per-eye setup with a captured closed pose and a meeting share (upper 75 % / lower 25 %) | **L1 = M (Manu 2026-12-03):** the captured meeting pose, no meeting share; option S (§4.3) not built |
| Assumed; **confirmed (L5, Manu 2026-12-03):** slider positions saved like the morph sliders, no Undo per drag; a scene opens with the lids as saved | §5.3 (the Praxistest asks again whether opening posed bothers him, §14.1) |

## 1. Facts (verified at `4d33701`)

| # | Fact | Where |
|---|---|---|
| F-1 | Skin transforms are rest-relative, `S_root = B·L·B⁻¹`, `S_child = S_parent·(B·L·B⁻¹)`; a bone whose own and every ancestor's channel is identity gets **no** transform (bit-exact rest). `L` is a `BonePose`: a similarity (rotation, translation, uniform scale) in the bone's rest frame, i.e. a rotation turns about the bone's **head** | [V] `src/mirai/skinning.py:77-96`, `:142-158`; AD-028 §5.1 |
| F-2 | `is_posed(rig, pose)` = some bone of the rig has a non-identity channel; `SkeletonController.posed()` calls it on the user's `pose` | [V] `skinning.py:231-233`; `src/mirai/controllers/skeleton.py:793-794` |
| F-3 | The shown pose is the user's `pose` through `pose_filter` = `ObjectController.shown_pose`: at rest or with gaze `rest` the user's pose as it is; in a pose the gaze **replaces** the channels of the eye bones a drawn eye is linked to. `pose` / `last_pose` are never written by it | [V] `skeleton.py:750-754`, `:828-837`; `src/mirai/controllers/objects.py:408-433`; `application.py:638` |
| F-4 | The rest toggle swaps `pose` with `last_pose`; "Reset bone" clears the current bone's channel; a pose is view state (no History entry, not saved; a load starts at rest) | [V] `skeleton.py:1192-1217`, `:839-853`; AD-028 §6 |
| F-5 | Posed and bound: position and topology commands on the edit mesh are refused with the rest key in the text (`posed_text`), as a stage-7 policy | [V] `skeleton.py:758`, `:1962-1971`; AD-028 §7.1 |
| F-6 | The rig is an immutable `core.Rig` value (`bones`, `bone_id_counter`); every rig change is one `RigCommand` (before / after values) in History. `without_bone` re-parents the children; `with_new_bone` / `with_bone` / `with_name` / `with_hidden` / `without_bone` each build a new `Rig(bones, counter)` | [V] `src/core/rig.py:136-173`, `:218-261`; `skeleton.py:180-194`, `:904` |
| F-7 | `Rig.to_dict` = `{"bone_id_counter", "bones"}`; `Rig.from_dict` reads exactly these two keys and **ignores any other key** in `"rig"` | [V] `rig.py:265-279` |
| F-8 | The scene format is chosen by content, current maximum **17**; versions 2–17 read | [V] `src/core/serialization.py:143-209`, `:226-228` |
| F-9 | View state travels in the scene file's `"view"` section (`mirai.view_state`), no Core change, older builds ignore it; since 2026-11-16 it carries the morph sliders (int percent, −100…200); a malformed section is skipped | [V] `src/mirai/view_state.py:1-20`, `:78`, `:131-145`, `:294-322`; AD-025 §19 |
| F-10 | The morph bake is one History step whose companion (`MorphWeightsCommand`) restores the **sliders** (view state) on Undo — the precedent for a document step that also puts view values back | [V] AD-025 §19; `src/mirai/morph_targets.py:399` |
| F-11 | L/R pairs are derived, not stored: side token in the name (`Links`/`Rechts`, `L`/`R`, `Left`/`Right`) plus a geometric check against the edit mesh's world symmetry plane (`WORLD_YZ` without one); "Knochen spiegeln" sets the roll so that a mirrored bone's rest frame is the mirror image with the X axis flipped | [V] `src/mirai/bone_mirror.py:1-30`, `:128`, `:179-223` |
| F-12 | Bone delete moves the bone's weights to its parent in every bound mesh, re-links linked objects, and pushes all of it as **one** entry with the new rig | [V] `skeleton.py:989-1040` |
| F-13 | **Scene** `scenes/Gollum_Head_09_rigging_02.mirai.json`, format **17**: bones `Hals` (0, root), `Kiefer` (1), `Bone_Auge_Links` (5), `Bone_Auge_Rechts` (6), `Bone_Upper_Lid_Left` (7), `Bone_Lower_Lid_Left` (8), `Bone_Upper_Lid_Right` (9), `Bone_Lower_Lid_Right` (10), all eye and lid bones children of `Hals`; each lid bone's head **and** tail are bit-equal to its eye bone's (the eye bones' heads are the eyeballs' centres, AD-036 §5.1). Edit object `Gollum_backup_noscale1 ZBrush` (2,962 points, placement scale 0.59475, symmetry plane X): 1,135 stored weights; keys: `Hals` 614, `Kiefer` 704, `Bone_Upper_Lid_Left` 189, `Bone_Upper_Lid_Right` 189, `Bone_Lower_Lid_Left` 23, `Bone_Lower_Lid_Right` **0**, `Bone_Auge_Links` **89** (60 of them on a point that also has a lid key), `Bone_Auge_Rechts` 0. Upper lids: 4 points ≥ 0.99 per side, 173 / 187 with an object share | [C] read from the file |
| F-14 | In that scene the three left/right pairs are found as `PAIR` against `WORLD_YZ` (eye, upper lid, lower lid), and the right lid bones' rest frames are **exactly** the mirror images of the left ones with X flipped (`‖R_r − M·R_l·F‖ = 0.0`) | [C] scratch probe §7.1 |

## 2. Decision in one screen (the recommendation)

1. **Setup = document data in the rig:** `Rig.lid_controls` — per eye bone one `LidControl` (eye bone, upper / lower
   lid bone, each lid's captured closed rotation). An additive Core field, **format 18** written only when a scene has
   one (§3). Undo through the existing `RigCommand`; rename is free (ids); bone delete clears references in the same
   entry; "Knochen spiegeln" never touches it.
2. **"Closed" = the meeting pose** (L1): one capture per eye takes both lid bones' current manual rotations — the eye as
   the artist closes it. No meeting share, no overlap possible. (The assumed per-lid-closure-plus-share reading is
   option S, §4.3.)
3. **Slider → fraction → rotation:** per lid `f = clamp((Blink both + Blink side + Lid side) / 100, −1, 1)`; the lid
   channel is the captured rotation's axis with `f ×` its angle, about the bone head (= the eye centre). `f = 0` adds
   nothing (bit-exact rest), `f = 1` is the captured matrix exactly (§4.2).
4. **Composition** (L3): the slider rotation is applied **on top of** the user's manual channel of the same bone
   (`L_shown = L_slider ∘ L_user`), in `shown_pose`, after the gaze (which only touches eye bones, never lid bones).
5. **Posed** (L4): a non-zero lid fraction counts as posed everywhere `posed()` is read (refusals, the gaze's E2 gate);
   the rest toggle takes pose **and** lid values to rest and back together.
6. **Slider values** (L5) = view state in the `SkeletonController`, int percent, saved in `"view"."lids"`, no Undo per
   drag; a loaded scene shows them as saved.
7. **Mirroring** (L6): set up left, "Rechts aus Links" copies the control once through the AD-041 pairs; the closed
   rotation is mirrored exactly (`F·C·F` for mirror-image frames, §6).
8. **Panel** (L8, `PROVISIONAL`): a section „Lider“ in the Bone panel; reads state, calls `Application`. No keys.
9. **Cost:** ≈ 2 ms per blink step of both eyes in the container through the real GL chain [C]; the reference PC must
   measure it (§7.3).

## 3. Where the setup lives (Q1)

### 3.1 What the setup must survive

Undo / Redo (capture and assignment are artist decisions); save / load (bit-exact); bone **rename** (the setup must not
break); bone **delete** (the setup must stay valid and come back on Undo); **Knochen spiegeln** (creates or updates the
right lid bones; must not corrupt a setup); rest edits of a lid bone; Detach / Attach / scene replace (whatever carries
the rig must carry the setup); an older build opening the file.

### 3.2 Options

| # | Option | In one line |
|---|---|---|
| **A** | **Core field on the rig** — `Rig.lid_controls: tuple[LidControl, ...]` | the setup travels with the bones it names, in the same immutable value |
| B | Core, generic — `Rig.controls`: named controls, each a list of (bone, pose at 100 %) | the same plus a general "slider drives bones" structure (jaw open, brows) |
| C | App-level document data — a `mirai` store saved under a new top-level key, app-level History commands | no Core change; the app owns load / save / Undo / bone-delete coordination |
| D | On the bone — `Bone.closed: Mat3 \| None`, roles (upper / lower / which eye) derived from name tokens and head positions | no new rig structure; roles by convention |
| E | View state — the `"view"` section | like the sliders themselves |

### 3.3 What each means

| | A | B | C | D | E |
|---|---|---|---|---|---|
| Undo | `RigCommand`, unchanged | same | new app command; must be composed with every rig step that touches lid bones | `RigCommand` | **none** (view state) — a captured pose would be lost to Ctrl+Z |
| Save / load | in `"rig"`, validated, v18 | same | new top-level key; `core.serialization` round trips (tests, Detach / Attach helpers, scene replace) do not carry it — every such path must carry it by hand | in the bone, v18 | `"view"`, defensive read |
| Older build | refuses v18 (fail-closed) | same | **loads and silently drops it on save** (F-7's reasoning, AD-028 §3.6, AD-036 §9.2) | refuses v18 | drops it |
| Rename | ids: nothing to do | same | ids: nothing | **breaks** role detection when a name loses its token | ids |
| Delete | `without_bone` clears the refs inside the same value (§3.4) | same | the app must add a companion to the delete entry | the field goes with the bone; roles re-derived | stale ids skipped |
| Validation | Core: ids exist, roles distinct, rotations valid | same | app only | Core for the rotation; roles unchecked | app only |
| Core change | one record + one field + v18 | a larger record family + combination rules | none | one bone field + v18 | none |
| Fit with precedent | document data in the Core (AD-036 E4, AD-038/039 looks) | — | — | AD-036 rejected naming conventions as fragile | AD-028 / AD-036: view state is for values, not setups |

### 3.4 Recommendation: A

- **Why not B:** no second consumer exists today; a generic control needs references between controls (Blink shares
  the lid poses with Upper / Lower) and a combination rule — speculative Core structure, against CORE_V1_FREEZE §1
  ("Zukünftige Systeme werden nicht vorsorglich in den Core eingebaut"). A's evaluation (§4.2) is generic; if a jaw or
  brow slider arrives, B is the format step then, with two consumers to design against.
  *Addendum 2026-12-03:* the jaw slider arrived ([AD-044](AD-044-JAW-CONTROL.md) §3.2, PROPOSED; J2 „wie empfohlen“):
  B is deferred again — the jaw needs a translation scaled through a curve, which a linear "pose at 100 %" record cannot
  express; a third consumer re-opens B. *Built 2026-12-04* (AD-044 §17): `JawControl` / `Rig.jaw_controls`, format 19;
  the closed-lid validator is shared with the jaw's open rotation (`core.rig._proper_turn`, same behaviour), and a
  `Rig` refuses an eye or lid bone of a lid control as a jaw bone, whichever is added second.
- **Why not C:** it works, but it splits rig data from the rig: every path that rebuilds a scene must carry it, Undo of
  a bone delete needs a companion, and an older build loses it silently. The only gain — no Core change — is the reason
  this AD stops for a second opinion rather than a reason to accept silent loss.
- **Why not D / E:** see the table (fragile roles; no Undo).

**Data (`PROVISIONAL` names).** In `core/rig.py`:

```text
LidControl (frozen):
    eye:          BoneId                  # the eye bone this setup belongs to (side, mirroring, later gaze-follow)
    upper:        BoneId | None = None
    lower:        BoneId | None = None
    upper_closed: Mat3 | None = None      # the upper lid's closed rotation in its rest frame (only with `upper`)
    lower_closed: Mat3 | None = None
Rig.lid_controls: tuple[LidControl, ...] = ()   # ascending by `eye`
```

- **Validation (Core, fail-closed):** every referenced bone exists in the rig; at most one control per eye bone; within a
  control `eye`, `upper`, `lower` are distinct; a lid bone appears in at most one control and is never another
  control's eye; a closed rotation only with its bone; each closed rotation orthonormal with det +1 (the
  `ObjectTransform` check), not the identity, angle < 180° (the interpolation's axis is unique, §4.2).
- **Rig methods:** `with_lid_control(control)` (insert or replace by `eye`), `without_lid_control(eye)`. Every existing
  `with_*` keeps `lid_controls`: they build `Rig(bones, counter)` today (F-6); the build switches **every**
  `Rig.with_*` and `without_bone` to `dataclasses.replace(self, ...)`, so a later rig field is carried structurally
  instead of by hand (review condition A, §14.1); a contract test per method still pins the carry. **`without_bone(b)`**: a control whose `eye` is `b` is dropped; a control whose
  `upper` / `lower` is `b` loses that side (bone and closed rotation). The re-parenting rule is unchanged. So a bone
  delete stays one `RigCommand` and Undo brings the setup back with the bone.
- **Not touched:** `Bone`, `Mesh`, the weights kind, `BonePose`, every operation, `HistoryStack`, every existing
  signature. A rig without lid controls is byte-identical in the file.
- **The lid bone's geometry is not checked in the Core.** The app checks, when bones are assigned, that each lid bone's
  head lies at the eye bone's head (tolerance `PROVISIONAL`: 1e-6 of the eye bone's length; the bone tool's snap
  places it exactly, F-13) and refuses otherwise ("ein Lidknochen dreht um die Augenmitte: Kopf auf den Kopf des
  Augenknochens setzen"). A later rest edit that moves it away is named in the panel, not refused.

### 3.5 Format and process (CORE_V1_FREEZE §7)

1. **Requirement:** an artist-captured lid setup must survive Undo, save / load, rename and delete with the bones it
   names (Manu, 2026-12-02 — via this handoff).
2. **Public API?** No: a value saved with the scene and validated against the rig must be in the Core's model
   (`core.serialization` cannot import `src/mirai`; the `Rig` / `SceneObject.bone` precedent).
3. **Documented:** this AD.
4. **Smallest extension:** `core/rig.py` — `LidControl`, `Rig.lid_controls`, two methods, `without_bone`'s reference
   rule, the `with_*` carry. `core/serialization.py` — `"rig": {..., "lid_controls": [{"eye": 5, "upper": 7, "lower":
   8, "upper_closed": [[…],[…],[…]], "lower_closed": …}]}` written only when non-empty (absent keys = `None`);
   **version 18** when any rig has a control (else as today); versions 2–18 read; a `"lid_controls"` key in a file
   below 18 is invalid (the AD-036 §13.1 tightening — F-7 would otherwise drop it silently on read).
5. **Contract tests:** round trip (order-sensitive on the JSON text), version by content, older versions read, invalid
   values refused with the scene unchanged, every `with_*` carries, `without_bone` rules, no-control equivalence.
6. **Then implement** after Manu's go (L7) and the second opinion (§14); the §7.1 entry and the revision line in the
   same commit.

**Stop-point report (handoff):** the recommendation needs one additive `src/core` record and field and a format bump
(v18). Option C needs neither and is the fallback if the second opinion says no (§14, point 1).

## 4. How a slider becomes a pose (Q2)

### 4.1 Values (view state, `PROVISIONAL` names and ranges)

- **Sliders:** `Blinzeln` (both eyes), and per control `Blinzeln <Seite>`, `Oberlid <Seite>`, `Unterlid <Seite>` — the
  side from the eye bone's AD-041 side token (`L` / `R`; a bone without a token shows its name). With the Gollum rig:
  seven sliders.
- **Unit:** int percent like the morph sliders (bit-exact save / load, F-9). **Range** −100…100 per slider
  (`PROVISIONAL`; −100 opens by the full closing angle — likely more than anatomy allows; Manu sees and narrows it).
- **Fraction per lid** (L1 = M): `f_upper = clamp((Blinzeln + Blinzeln_s + Oberlid_s) / 100, −1, 1)`, `f_lower` the
  same with `Unterlid_s`. The sum is formed in integers, divided once.

### 4.2 The lid channel: angle scaling about the head

- The captured closed rotation `C` (a 3×3 in the bone's rest frame) is read once as axis `a` and angle `θ ∈ (0°, 180°)`
  (cached per `C`).
- `f = 0` → **no channel** (the lid adds nothing; with no user channel the bone has no entry and stays bit-exact at
  rest, F-1). `f = 1` → `C` **as stored** (bit-exact equal to the capture). Otherwise `R(a, f·θ)` (Rodrigues); `f < 0`
  turns the other way (wider open).
- A rotation only: the channel has no translation or scale, so it turns about the bone's head = the eyeball's centre.
  A lid point weighted 1.0 to its lid bone moves on a sphere about the centre — it does **not** sink (AD-036 §6's chord
  sink came from splitting a point between head and eye bone). Points split between the lid bone and `Hals` (the fold)
  blend linearly, as every skin point does.
- Probe [C]: `C` of 38.45°: `f = 0.5` gives 19.23°, `f = 1` reproduces `C` within 1.1e-16 through Rodrigues — the
  build uses the stored matrix at `f = 1`, so it is exact.

### 4.3 What "closed" means (L1)

| | **M — the meeting pose (recommended)** | S — each lid closes alone, plus a meeting share (the handoff's assumption) |
|---|---|---|
| Capture | one press per eye: both lid bones as the artist closes the eye (upper down, lower a little up, meeting) | one press per lid: the upper lid alone down to the lower lid's rest margin; the lower lid alone up to the upper's |
| Blink 100 % | exactly the captured pose | upper at `share ×` its closure, lower at `(1 − share) ×` — they meet only approximately (two angle scalings about different axes) |
| Upper lid 100 % | the upper lid at its meeting position | the eye closed by the upper lid alone |
| Overlap | impossible: each lid ≤ its meeting position | possible; needs a joint clamp `f_u + f_l ≤ 1` |
| Parameters | none extra | a share per eye (75 / 25) |
| Anatomy | the lower lid captured where it really goes | the lower lid's "closes alone" pose is far beyond anatomy and is only ever used at 25 % |

M is recommended: the closed eye is exactly what the artist sculpted, there is nothing to clamp jointly and nothing to
tune. S keeps a closing-by-one-lid look (a sleepy upper lid that shuts the eye on its own); if Manu wants that, S adds
`upper_share: float` to `LidControl` and the joint clamp (divide both fractions by their sum when both are positive and
it exceeds 1), nothing else changes.

### 4.4 Combination with the manual rotation and the gaze (L3)

| Source on a lid bone | Recommended rule | Alternatives |
|---|---|---|
| **Manual E-rotation** (the user's channel in pose mode) | **add:** `L_shown = L_slider ∘ L_user` (manual first, then the slider turn about the captured axis in the rest frame). `f = 0` shows the manual channel unchanged; no manual channel shows the slider channel unchanged | **override** (the gaze precedent, F-3): while `f ≠ 0` the manual channel is hidden — a manual tweak during a blink would be invisible, and moving the slider from 0 to 1 % would jump. **Refuse** manual rotation of a controlled lid bone — rejected: the capture needs it (§4.5) |
| **Gaze** | not a source of lid bones today; it keeps replacing the **eye** bones' channels (AD-036 §5.2). A control's lid bones are never eye bones (§3.4 validation), so the two never meet | — |
| Later: gaze follow, animation | enter the same composition (§8) | — |

`ObjectController.shown_pose` becomes a fixed order: the user's pose → the gaze replaces eye-bone channels → the lid
sources compose onto lid bones. The user's `pose` / `last_pose` are never written (as for the gaze).

### 4.5 Capture („Geschlossen übernehmen“)

- **Needs:** the eye's control with at least one lid bone; that eye's three sliders and „Blinzeln“ resulting in
  `f = 0` for its lids (else refused: „Lid-Regler dieses Auges erst auf 0“ — with "add", capturing while a slider is on
  would be ambiguous); each assigned lid bone's user channel a pure rotation (translation or scale refused: „ein Lid
  schließt durch Drehen“), at most 179° (`PROVISIONAL`).
- **Takes** each assigned lid bone's user rotation as its closed rotation. A lid bone at rest at capture keeps no closed
  rotation (that lid does not move on a blink; the status line says so). Capturing again replaces.
- **Keeps the picture:** in the same step the captured bones' user channels go to rest and `Blinzeln <Seite>` goes to
  100 % — the eye stays exactly as it was (f = 1 is the stored matrix, §4.2). **One Undo step:** the `RigCommand` plus a
  companion that restores the user channels and the slider (the morph bake's precedent, F-10). This amends AD-028 §6
  "Undo never touches the pose" for this one command (§9).
- **Undo / Redo semantics (bake semantics, review condition C):** the companion stores the capture-time values —
  `before` = the captured bones' user channels and that eye's lid values just before the capture, `after` = those
  channels at rest and `Blinzeln <Seite>` at 100 % (the other values as before). Undo puts `before` back, Redo puts
  `after` back, **whatever the sliders or channels show at that moment**: slider moves made after the capture (view
  state, no History) are overwritten by Undo, exactly as `MorphWeightsCommand` does after a bake. Test: capture → move
  the sliders → Undo shows the capture-time sliders and manual channels (the picture before the capture) → Redo shows
  the post-capture state (`Blinzeln <Seite>` = 100, channels at rest), bit-exact.
- Assign / clear bones and „Rechts aus Links“ are one Undo step each (`RigCommand`), at rest or in a pose, refused
  during an interaction.

## 5. Posed state and editing (Q3)

### 5.1 One definition

**Posed** = the user's pose has a non-identity channel **or** some control resolves to a non-zero fraction on an
existing lid bone with a closed rotation. Read through `SkeletonController.posed()` everywhere it is read today (F-2):
the stage-7 refusal of position and topology edits (F-5), the HUD, the gaze's E2 gate in `shown_pose`
(AD-036 §5.3: in a pose the gaze drives the eye bones — so with a blink at 50 % the gaze turns the eye bones, as with
the jaw open). A slider with nothing to drive (no closed pose yet) is not posed.
*Amended 2026-12-04 ([AD-044](AD-044-JAW-CONTROL.md) §5, slice 2):* "posed" also includes a jaw control with a captured
open pose and a non-zero „Öffnen“ value (`SkeletonController.jaw_channels`); the lid rule above is unchanged.

### 5.2 The rest toggle (L4)

`6` (rest ↔ pose) takes **both** to rest: the pose goes to `last_pose` and the lid values to `last_lid_values`
(`PROVISIONAL`), the sliders show 0; `6` again brings both back. A lid-only pose toggles too. This keeps the refusal's
promise ("the mesh is posed (6 = rest pose)"). "Reset bone" clears the user channel only. Dragging a slider from rest
starts a new pose (the old `last_*` is replaced the next time `6` goes to rest, as today).
*Amended 2026-12-04 (AD-044 §5, slice 2):* `6` takes the jaw's „Öffnen“ values along (`last_jaw_values`) — pose, lid
values and jaw values go to rest and come back together; a jaw-only pose toggles too. The lid values behave as above.
*Amended 2026-12-13 ([AD-048](AD-048-GAZE-CORRECTIVES.md) E6, slice 2):* while the gaze counts as a pose („Fester Punkt“
with a gaze follower), `6` also sets the gaze to „Ruhe“ (its point kept) and brings it back with the pose — only if the
gaze is still „Ruhe“ then (a mode chosen meanwhile wins). Without a gaze follower `6` leaves the gaze alone.

### 5.3 Saving the values (L5)

`mirai.view_state` writes `"view": {"lids": {"blink": B, "eyes": [[eye bone id, blink, upper, lower], …]}}` — only
non-zero entries; BoneIds survive a load (the rig is saved with its ids); an entry for an eye bone without a control is
left out; malformed = skipped like every view section. **A loaded scene shows the lids as saved**, so it can open
posed (the refusal text names `6`). That amends AD-028 §6 "a scene load starts at rest" for lid values only; the manual
pose stays unsaved. Alternative: load the saved values into `last_lid_values` — the scene opens at rest and `6` shows
the saved lids.

### 5.4 Editing at rest under the setup

Loop Insert across a lid, Knife, Collapse at rest: new points get interpolated weights (AD-028 §3.5), so they follow
the lid bone in the next blink. The setup is independent of topology (it names bones, not points). Weight painting
while blinking: allowed (AD-041 paints on the shown surface).

## 6. Mirroring (Q4)

- **„Rechts aus Links“** (`PROVISIONAL`): for a control, find the partners of its eye, upper and lower bone with
  `bone_mirror.pair_info` against the same plane as AD-041 (the edit mesh's world symmetry plane, else `WORLD_YZ`);
  any missing or misplaced partner refuses with AD-041's text. The partner control (eye = the partner eye bone) is
  created or replaced, one Undo step. One-shot: the right side is its own afterwards (recapture or nudge allowed).
- **The closed rotation:** with `M` the reflection and `R_l`, `R_r` the rest frames, the mirrored world turn
  `M·(R_l C R_lᵀ)·M` read in the right frame is `C' = R_rᵀ·M·R_l·C·R_lᵀ·M·R_r`. When the right frame is exactly the
  mirror image with X flipped (`R_r = M·R_l·F`, F = diag(−1, 1, 1) — true for the Gollum lid bones, F-14, and for every
  bone made by „Knochen spiegeln“), this is **`C' = F·C·F`**: four sign flips, bit-exact, and mirroring twice returns
  `C` exactly. The build uses `F·C·F` when the frames match exactly and the general formula otherwise. Probe [C]:
  general vs `F·C·F` differ by 4.4e-16 on a 38° closure with a 6° side twist.
- **Not chosen:** a live-derived right side (no storage, always the mirror). It forbids an asymmetric face, and breaks
  silently when a name or position stops pairing. Symmetric weights stay AD-041's job (mirrored writes, „Gewichte
  spiegeln (L → R)“).

## 7. Cost (Q5)

### 7.1 Measured in the container [C]

Scratch probe (not kept; re-runnable: the real `Application` with `src/main.py`'s GL types under `xvfb-run`, scene
`Gollum_Head_09_rigging_02`, the lid channels set through `SkeletonController.set_pose` — what the slider will do — and
`update_viewport`, `Viewport.render` excluded; 200 steps sweeping 2 % → 100 % → 2 %; p50 / p95):

| Step | Lid points moved | p50 / p95 |
|---|---|---|
| one lid (`Oberlid L`) | 189 | **1.74 / 2.14 ms** |
| `Blinzeln L` (upper + lower left) | 212 | **1.81 / 2.42 ms** |
| `Blinzeln` both eyes (four bones) | 401 (lower right has no points yet) | **2.05 / 2.75 ms** |
| slider values → four rotations (Rodrigues) | — | 0.10 / 0.14 ms |
| `skin_transforms` for four lid channels | — | 0.12 / 0.19 ms |

The lid work itself is ≈ 0.2 ms; the rest is the existing skin stage and viewport patch, which only touches points with
a key of a changed bone (AD-028 §5.2).

### 7.2 Expected [H]

A finished lid region of both eyes (AD-036 §8.1 counted 466–702 head points within 1.3–2.0 eye radii in front of the
eyes on the older test head) costs ≈ 2.5–3.5 ms in the container by the slope of §7.1. The reference PC ran the skin
patch at ≈ 2–2.5× the container per moved point (AD-028 §5.4 [D]) — **≈ 5–9 ms per blink step: fluid** (< 16.7 ms), if
that ratio holds. The draw is not included.

### 7.3 What Manu's PC must measure (slice 3)

A row `--only-lids` in `experiments/drag_cost/probe_morph_gl.py` (200 slider steps through `Application.set_lid_value`,
p50 / p95, the draw separately): `Oberlid L`, `Blinzeln L`, `Blinzeln` both — on `Gollum_Head_09_rigging_02` as saved.
Pass mark: ≤ 16.7 ms p95 including the draw.

## 8. Later sources and animation (Q6, named — not designed)

### 8.1 Animation

An animation system would key **the slider values** (named float channels: the scene-wide `Blinzeln` and per control
`(eye bone, blink | upper | lower)`), in `Scene.animation` (AD-028 X-6), and evaluate them through the same pure
function the panel uses. Keys on values, not on lid rotations: a recapture of "closed" updates every keyed blink. Bone
keys of the manual channel compose by the same "add" rule (§4.4). The panel would then show the current frame's values.

### 8.2 Gaze follow and correctives

- **Lids follow the gaze up/down:** an optional per-control fraction (e.g. `follow_up`, `follow_down`; a later additive
  `LidControl` field) turns the lid bones by that fraction of the eye bone's **shown** pitch (the gaze-derived channel
  of F-3) — composed before the slider: `L_shown = L_slider ∘ L_follow ∘ L_user`. Same lid bones, same entry point in
  `shown_pose`, which already computes the eye bones' channels first (§4.4's order).
- **Correctives per gaze angle** (the cornea bulge under the lid): morph targets on the head whose weights are driven
  by the eye bone's shown angle — a driver on morph weights read after `shown_pose`; morph first, skin second
  (AD-028 §5.1) keeps the bulge riding the lid. Its data (which target, which angle range) is its own AD; nothing here
  blocks it. **Lid-closing correctives built as [AD-045](AD-045-CORRECTIVES-SHAPED-IN-THE-POSE.md)** (slice 3, §16: a
  target follows the upper / lower lid's closing fraction); gaze-angle sources use the same record later.
- *(2026-12-12)* **Both points above are proposed as [AD-048](AD-048-GAZE-CORRECTIVES.md)** (PROPOSED): part A —
  a target follows one eye's gaze angle (four kinds per eye on the AD-045 record); part B — the lid follow as
  `LidControl.upper_follow` / `lower_follow` `(up, down)`, composed as above, faded by the lid's closing fraction.
  *(2026-12-13)* **Part A built as AD-048 slice 2** (four gaze kinds per eye, the angle per eye, §22 there); the data of
  part B is in the Core (slice 1), its channel is slice 3. *(2026-12-13)* **Part B built as AD-048 slice 3** (§24 there):
  the follow turns each lid about its head by `k·height` of its eye (the per-eye height of slice 2, not the eye bone's
  read-back pitch — the same number), composed as above, faded by `1 − max(f, 0)`; the „Lider“ panel's „Einrichten“
  has „folgt hoch / runter“ per lid (one Undo step per release); „Lider einrichten“ keeps a side's follow with its bone,
  „Rechts aus Links“ copies it.
- **DQ skinning** (AD-028 X-4) stays possible on the same weights; for points at 1.0 on a lid bone it changes nothing.

## 9. Effect on decided documents

| Document | Change |
|---|---|
| AD-036 §6 | its setup "lid points weighted 0.3–0.5 to the eye bone" is **superseded for Manu's method** (2026-12-02): lid points go to lid bones only; the eye bone carries the eyeball (its link) and no lid weight. The §6 table's "axis-limited driver" row becomes §8.2 here. The §5.2 composition is extended by §4.4's order |
| AD-028 §6 | lid values are view state **saved** in `"view"` (like the morph sliders since AD-025 §19); a loaded scene may open posed through them (L5); the capture's Undo restores the lid bones' user channels and a slider (§4.5) |
| AD-028 §7.1 | "posed" includes a non-zero lid fraction (§5.1); the rest toggle covers lid values (§5.2) |
| CORE_V1_FREEZE §7.1 | entry when slice 1 is built |
| ATELIER | a line in §2 / §3 when built |

## 10. Interaction and panel (`PROVISIONAL`; AD-027, AD-030)

- **State:** `SkeletonController.lid_values` and `last_lid_values` (view state beside `pose` / `last_pose`); the pure
  evaluation in a new `src/mirai/lid_controls.py` (fractions, channel, composition, mirror, capture plan).
- **`Application` API:** `set_lid_value(slot, percent, quiet=False)` (no History; refused during an interaction, like
  the morph slider), `assign_lid_bones(eye, upper, lower)`, `capture_lid_closed(eye)`, `mirror_lid_control(eye)`,
  `clear_lid_control(eye)`, `lid_state()` (what the panel reads).
- **Panel:** a section „Lider“ in the Bone panel (`gui/bone_panel.py`, model in `gui/bone_model.py`): the seven sliders
  (`Strg`+Klick = Zahl, clamped), a button „Lider auf 0“; under „Einrichten“ per eye: Augenknochen, Ober- / Unterlid
  (choose from the rig's bones), „Geschlossen übernehmen“, the captured angles („Oberlid 38°, Unterlid 9°“ or „noch
  nicht übernommen“), „Rechts aus Links“; per controlled lid bone whose user channel is not identity a row
  „Handdrehung aktiv“ with a reset (= „Reset bone“ for that bone) — under „add“ (§4.4) a manual turn silently offsets
  every blink, so the panel names it (review condition B); and warnings: a lid bone's head off the eye centre; lid points with weight on
  the eye bone (F-13; a count, not a fix). Layout owned by Mirai UX later. **No keys** (`config/keymap.json`
  untouched).
- **Policies (stage 7):** the slider is view state and runs in any mode, like the morph slider; the setup commands are
  rig commands (allowed in pose mode, refused during an interaction).

## 11. Scene findings (for Manu, no build order)

From F-13: 89 left-lid-area points still carry `Bone_Auge_Links` weight — they would turn with the gaze in a pose,
against the new method, and only on the left; `Bone_Lower_Lid_Right` has no points (the lower left has 23); most lid
points keep an object share (they lag in a head turn and only partly follow the lid). The sliders work on whatever is
weighted; the blink looks right once the lid weights are finished (AD-041: Subtract on `Bone_Auge_Links`, then
„Gewichte spiegeln (L → R)“).

## 12. Slices and Definition of Done (after the go)

| Slice | Content | Tests |
|---|---|---|
| 1 Core | `LidControl`, `Rig.lid_controls`, methods, `without_bone` rule, `with_*` / `without_bone` via `dataclasses.replace` (condition A), v18 (§3.4–§3.5); CORE_V1_FREEZE §7.1 | `tests/test_lid_control_format.py` (§3.5 point 5) |
| 2 App | `lid_controls.py`; values, posed, toggle, `shown_pose` order; `Application` API; capture / assign / clear / mirror with their Undo; `"view"."lids"`; `lid_state()` names lid bones with a non-identity user channel | unit tests per function; refusals; mirror bit-exactness (`F·C·F` twice = `C`); capture → sliders moved → Undo / Redo (condition C, §4.5) |
| 3 Panel + acceptance | the „Lider“ section incl. „Handdrehung aktiv“ + reset (condition B); scenario test; probe row §7.3; implementation note here; ATELIER; Praxistest | below |

**Scenario test** (`tests/test_lid_scenario.py`, the `test_jaw_scenario` / `test_rigid_parts_scenario` pattern, headless,
on `Gollum_Head_09_rigging_02`): load → assign the left control (refusal for a lid bone off the eye centre, then the
real bones) → pose both left lid bones in pose mode → capture (the picture unchanged, `Blinzeln L` = 100) → „Rechts aus
Links“ (the right closed rotation = `F·C·F`) → each slider alone at 50 / 100 / −30 % and the sums (clamp at 100) → the
shown surface equals `skinning.evaluate` with the expected channels → a Loop Insert across the upper lid refused while
blinking → `6` → Loop Insert → `6` → the new points follow the lid → Undo to the start and Redo to the end exact →
save → load bit-exact (rig with controls, view lid values, the shown surface) → bone delete of a lid bone and Undo.
Mutation checks (each run by hand, each must fail a step): `f = 1` not the stored matrix; override instead of add;
toggle leaving the lids; mirror without the sign flips; `without_bone` keeping a dead reference.

**DoD:** AGENTS.md §8a / §4b; targeted runs (`tests/test_lid_*.py`, the rig tests, `xvfb-run` for GL); implementation
note in this AD; ATELIER updated; Praxistest below.

## 13. Decisions for Manu (Entscheidungen, Deutsch)

Je eine Zeile; „ja“ = Empfehlung.

**Entschieden (Manu, 2026-12-03): L1–L8 „ja“** — jeweils die Empfehlung (erste Option jeder Zeile).

- **L1 Was „geschlossen“ heißt:** Du schließt das Auge einmal mit beiden Lidern so, wie sie sich treffen, und übernimmst
  das; „Blinzeln 100 %“ ist genau das. — *ja / wie angenommen: jedes Lid schließt allein, plus Treffpunkt 75 / 25*
- **L2 Regler:** Blinzeln (beide), Blinzeln L / R, Oberlid L / R, Unterlid L / R; addieren sich, Schluss bei
  geschlossen, −100 … 100 % (negativ = weiter offen). — *ja / anders (welche, welcher Bereich)*
- **L3 Handdrehung + Regler:** Drehst du einen Lidknochen im Pose-Modus von Hand, kommt der Regler obendrauf. —
  *ja / der Regler ersetzt die Handdrehung, solange er nicht 0 ist (wie beim Blick)*
- **L4 Pose:** Regler ≠ 0 zählt als Pose (Kopf verschieben / Topologie gesperrt); `6` nimmt Pose und Lider zusammen
  weg und wieder her. — *ja / die Lider sperren nichts (dann darf an Punkten modelliert werden, die sich gerade bewegen)*
- **L5 Speichern:** Reglerstände in der Ansicht der Szene wie die Morph-Regler, kein `Strg+Z` pro Ziehen; die Szene
  öffnet mit den Lidern, wie gespeichert. — *ja / öffnet in Ruhe, `6` holt die gespeicherten Lider*
- **L6 Spiegeln:** links einrichten, „Rechts aus Links“ einmalig; rechts danach eigenständig. — *ja / rechts immer
  automatisch das Spiegelbild*
- **L7 Core-Änderung:** die Lid-Einrichtung im Rig, Dateiformat 18. — *go / nein (dann App-Abschnitt ohne Core; ein
  älterer Build verliert die Einrichtung beim Speichern still)*
- **L8 Panel:** Abschnitt „Lider“ im Bone-Panel (vorläufig, Mirai UX gestaltet später). — *ja / eigenes Panel*

**Zur Kenntnis (keine Frage):** die Funde in §11 (Augenknochen-Gewichte links am Lid, rechtes Unterlid ohne Punkte).

## 14. Points for the second opinion (main project)

1. **Core or app** for the setup (A vs C, §3.3): is one more rig record worth a format bump, or is an app-level section
   with silent loss in older builds acceptable for this project?
2. **`without_bone` edits the controls** (Core behaviour on new data) vs. allowing dead references (the AD-036 link
   precedent loads ids below the counter as dead).
3. **"Add"** for manual + slider (§4.4) vs. the gaze's "override" precedent.
4. **Undo touching view state** in the capture (§4.5; the bake precedent) and a load opening posed (§5.3).
5. **The eye bone required** in every control (a cartoon rig with lids but no eye bones would need it optional).

### 14.1 Review by the planning project (2026-12-02)

Not the independent second opinion; that one is still open.

| Point | Verdict | Reason given |
|---|---|---|
| 1 A over C | agree | — |
| 2 `without_bone` cleans the controls | agree | the Rig's own validation forbids dangling references; the delete stays the same `RigCommand`, Undo restores the setup |
| 3 „add“ | agree | — |
| 4 Undo touching view state; load opening posed | agree | — |
| 5 eye bone required | agree | loosening it later is non-breaking |

**Conditions for slices 1 / 2 (binding for the build):**

- **A** — every `Rig.with_*` and `without_bone` builds its result with `dataclasses.replace(self, ...)`, so new fields
  carry structurally; the per-method contract test stays (§3.4, slice 1).
- **B** — the panel shows per controlled lid bone „Handdrehung aktiv“ (+ reset) when its user channel is not identity,
  since under „add“ it silently offsets every blink (§10, slice 3; the state comes from `lid_state()`, slice 2).
- **C** — a test: capture → move the sliders → Undo restores the capture-time sliders and channels (bake semantics),
  Redo re-applies; documented in §4.5 (slice 2).

**Praxistest note:** L5 „opens posed“ — ask Manu explicitly whether the locked-on-open state bothers him (fallback:
load the saved values into `last_lid_values`, §5.3); the question is in the Praxistest, step 8.

## 15. Risks and guards

| Risk | Guard |
|---|---|
| A rest edit of a lid bone (roll, tail direction) silently re-orients its captured closure (a channel lives in the rest frame) | the panel shows the captured angles and a drift warning; recapture is one press. Same behaviour as every pose channel (AD-028 §5.1) |
| The capture's "picture unchanged" relies on `f = 1` being exact | §4.2 uses the stored matrix; the scenario test compares surfaces bit-exactly |
| A scene opening posed surprises (L5) | the status and the HUD say posed; `6` is named in every refusal |
| Lid points with eye-bone weight move with the gaze in any pose | §11 finding; the panel's count (§10) |
| Older builds | v18 refused (fail-closed), §3.5 |

## 16. Not in scope

Gaze follow of the lids; lid correctives; DQ skinning; the eye preview's lid shadow following the lid (Lookdev, main
project); keymap entries; an animation system; automatic lid weights; the lower lid's sideways (nasal) travel beyond
what one rotation gives.

## 17. Implementation note — slice 1 (Core) built (2026-12-03)

Built as §3.4 / §3.5 say; the deviations and the choices the AD left open:

- **`src/core/rig.py`:** `LidControl` (frozen; validated on its own: types, `eye` / `upper` / `lower` distinct, a closed
  rotation only with its bone and a proper one) and `Rig.lid_controls` (third field, default `()`, so `Rig(bones,
  counter)` keeps working), validated against the rig in `Rig.__post_init__` (references exist, strictly ascending by eye
  - an unordered tuple is refused like unordered bones, not sorted -, a lid bone in one control only and never an eye).
  Readers `lid_control(eye) -> LidControl | None`, `LidControl.bone_ids()` / `lid_ids()`; `without_lid_control` of an
  absent eye raises `KeyError` (the `with_bone` precedent). A control whose two lid sides were deleted stays as an
  eye-only control (valid by §3.4; the app's clear removes it).
- **Rotation tolerances (`PROVISIONAL`):** orthonormal within `LID_ROTATION_TOLERANCE` = 1e-9 (the `ObjectTransform`
  value; not imported - `core.scene` imports `core.rig`), det > 0; "not the identity" = some entry differs from the
  identity's by more than 1e-9; "angle < 180°" = `1 + trace > LID_HALF_TURN_TOLERANCE` = 1e-9, i.e. at least ~3e-5 rad
  short of a half turn, so §4.2's axis is unique. The app's capture limit (179°, §4.5) is far inside.
- **Condition A:** every `with_*` and `without_bone` returns `dataclasses.replace(self, ...)`; no `Rig(...)` is built by
  hand any more in `src/` (checked by grep). The contract test lists `Rig`'s `with_*` / `without_*` methods by
  reflection and requires a carry case for each, so a new update method without one fails. Mutation run by hand: one
  method back to `Rig(bones, counter)` fails its carry case.
- **File:** the control dict is written as `eye, upper, lower, upper_closed, lower_closed` (absent = None); on read an
  unknown key, an explicit `null` and an empty `"lid_controls"` list are refused (one spelling, the `look_regions`
  precedent). The below-18 check lives in `core.serialization` (the version is not `Rig.from_dict`'s concern).
  `src/interop/goz/manifest.py` digests `rig.to_dict()`, so a control change counts as a rig change there (intended).
- **Tests:** `tests/test_lid_control_format.py` (71); the seven "18 is the first unknown" pins moved to 19. Targeted runs
  green: the lid, rig, bone, skinning, weight, link / paint / look / region format, gaze, jaw and rigid-parts tests.
  `Gollum_Head_09_rigging_02` loads, round-trips byte-identical at v17 and with controls on both eyes at v18.

## 18. Implementation note — slice 2 (app) built (2026-12-03)

Built as §4–§6 and §10 say; `src/core` untouched. Where the AD left a choice open:

- **`src/mirai/lid_controls.py`** (pure): `LidValues` (immutable; `blink` + rows `(eye, blink, upper, lower)` with a
  non-zero value, clamped to −100…100; a slot is `BLINK = (None, "blink")` or `(eye, "blink" | "upper" | "lower")`),
  `lid_rotation` (§4.2; axis / angle cached per matrix; near a half turn the axis comes from the symmetric part),
  `compose` / `shown_pose` ("add"), `plan_capture`, `assigned`, `mirror_closed` / `mirrored_control`, `lid_state`.
- **State** on `SkeletonController`: `lid_values` / `last_lid_values`; `lid_channels()` cached per (rig, values);
  `posed()` = §5.1. `ObjectController.shown_pose` = user pose → gaze (its gate now §5.1's "posed") → lid channels;
  wired through `ObjectController.lid_channels`. A lid value goes with its control (pruned like a pose channel, not
  back on Undo). From rest, `6` restores the last lid values only when there are some (a non-driving value stays).
- **Capture:** "f = 0" is read as **each** of `Blinzeln` and the eye's three sliders at 0 — a cancelling sum
  (`Blinzeln` 20, `Oberlid` −20) is refused too, since `Blinzeln <Seite>` = 100 would not give f = 1 afterwards and the
  picture would jump. Refused also when no assigned lid is turned („die Lider sind in Ruhe …“); a turn within the
  Core's identity tolerance counts as rest. One step = `CompositeCommand([LidCaptureCommand, RigCommand])`; the
  companion writes view state only, `after_history` shows it.
- **Assign:** an eye-only control is allowed (Core-valid; the panel may pick the lids one at a time); an unchanged
  assignment is refused without a History entry; a closed rotation stays only for the same bone on the same side.
  Every refusal the Core raises (a lid bone of another control, an eye as a lid) comes back as the status line.
- **Mirror:** the `F·C·F` branch applies when `R_r` equals `M·R_l·F` within `FRAME_TOLERANCE` = 1e-9 per entry
  (`PROVISIONAL`; mirrored rest frames agree only to rounding, so exact equality would never take it); an eye or lid
  bone on the plane is refused; a result identical to the existing partner control is refused („ist schon
  gespiegelt“). `F·C·F` turns a zero entry into −0.0; the file keeps it, so the round trip stays exact.
- **Sliders** (`set_lid_value`) are refused during an interaction (§10; the morph slider is not) and for an eye bone
  without a control. `"view"."lids"` = `LidValues.to_dict()`, always written; read strictly (a malformed section is
  skipped as a whole), rows of eyes without a control left out.
- **`Application`:** `set_lid_value`, `lid_value`, `lid_values`, `lid_state`, `assign_lid_bones`, `clear_lid_control`,
  `capture_lid_closed`, `lid_capture_blocker`, `mirror_lid_control`, `lid_mirror_blocker`. Texts German,
  `PROVISIONAL`. No keys, no panel. In the layer gate (`layer_declarations.METHOD_CLASSES`) all of them are
  `non-mesh` (rig and view state only).
- **Docs amended:** AD-028 §6 (lid values saved, the capture's Undo touches the pose) and §7.1 ("posed"); AD-036 §5.2
  (the extended order) and §6 (superseded for this method).
- **Tests:** `tests/test_lid_controls.py` (74, pure), `tests/test_application_lids.py` (16, on
  `Gollum_Head_09_rigging_02`: refusals, one step each, condition C capture → sliders moved → Undo / Redo bit-exact on
  the shown pose and `skinning.evaluate`, mirror `F·C·F` and twice = C, save / load opening posed). Mutations run by
  hand, each fails a test: f = 1 through Rodrigues (with a captured product of two turns), override instead of add,
  `6` leaving the lids, the mirror without the flips, the companion's Undo a no-op, the gaze gate without the lids.

## 19. Implementation note — slice 3 (panel, acceptance) built (2026-12-03)

Built as §10 / §12 say; `src/core` untouched. Where the AD left a choice open, and what the panel needed beyond slice 2:

- **Panel** (`src/gui/bone_panel.py` `_lids*`, model `src/gui/bone_model.py` `LidPanelState` / `lid_panel_state` and the
  actions `set_lid`, `lids_to_zero`, `add_lid_eye`, `set_lid_bone`): a collapsing section „Lider“ at the bottom of the
  Bone panel, **closed at start** (the rest of the panel stays as it was; ImGui keeps it open for the session once
  opened). Order: the sliders (`Blinzeln`, then `Blinzeln L / R`, `Oberlid L / R`, `Unterlid L / R` - the §4.1 order;
  −100…100 %, `always_clamp`, so Strg+Klick types a number that is clamped; dragging calls `set_lid_value(...,
  quiet=True)`, the release one status line), „Lider auf 0“ (every non-zero slider to 0, view state, no Undo step),
  then „Einrichten“: per control „Auge L: <Augenknochen>“, the combos Oberlid / Unterlid (every bone but the eye, plus
  „(keins)“; each choice one `assign_lid_bones`, its refusal in the status line), „Geschlossen übernehmen“ (greyed with
  `lid_capture_blocker` as tooltip) beside the captured angles („Oberlid 38°, Unterlid 9°“, „noch nicht übernommen“; a
  lid assigned but at rest at capture: „Unterlid nicht übernommen“), the mirror button (greyed with
  `lid_mirror_blocker`) and „Lider entfernen“; under it per lid bone with a non-identity user channel „Handdrehung aktiv:
  <Knochen>“ + „Zurücksetzen“ (condition B); then the warnings. At the end „Auge hinzufügen …“: a combo of the bones
  that are not yet an eye or a lid of a control (an eye-only control, the lids chosen after). Texts German,
  `PROVISIONAL`; no keys.
- **Mirror label** (`PROVISIONAL`): „Rechts aus Links“ on a left eye, „Links aus Rechts“ on a right one, „Auf die
  Gegenseite spiegeln“ for an eye bone without a side token — the same command (§6), named from where it is pressed.
- **Warnings:** a lid bone's head off the eye centre (`LidSide.head_off`, with `TEXT_HEAD_OFF`); points with weight on
  the eye bone, **per object** — `Gollum_Head_09_rigging_02` has two weighted heads: `Gollum` (117 points on
  `Bone_Auge_Links`) and `Gollum_backup_noscale1 ZBrush` (the edit object, 89 = F-13), one total of 206 would mislead.
- **`src/mirai` additions (the panel needed them):** `Application.reset_bone_pose(bone)` → `SkeletonController.
  reset_bone(bone)` ("Reset bone" for a named bone, the current bone unchanged; refused during an interaction) - the
  panel cannot use `POSE_RESET_BONE`, which resets the current bone, without changing the selection;
  `Application.lid_eye_weight_counts()` → `SkeletonController.eye_weight_counts()` (`{eye: ((object, points), …)}`,
  cached behind one `Mesh.watch()` per weighted mesh and re-read only when the controls' eyes, the meshes, or a mesh's
  layers / topology changed - the panel reads it every frame). Both `non-mesh` in the layer gate.
- **`src/gui/imgui_layer.py`:** the Bone window's height is capped at the space below its top (`set_next_window_size_
  constraints`), the rest scrolls with the mouse wheel. Measured in the 1024 × 768 test window [C]: the panel already
  reached y ≈ 763 without the section; with it open and two eyes set up ≈ 1,288, i.e. off-screen and unreachable with
  ImGui's own auto-fit (it clamps to the display, but the window starts at y = 60).
- **Scenario test** (`tests/test_lid_scenario.py`, headless, the `test_jaw_scenario` pattern): §12's steps, plus „a
  manual nudge during a blink adds“ (E on the upper lid while blinking: the drawn channel is slider ∘ manual, condition B
  names it, the reset restores the pure slider channel). The expected channels are computed in the test from §4.1 / §4.2
  (not through `lid_channels`), the right closed rotation against a plain `F·C·F` matrix product (not `flip_x`), the
  surface against `skinning.evaluate` with the edit object's placement (scale 0.59). Mutations run by hand, each fails
  its step: `f = 1` through Rodrigues → `capture_keeps_the_picture`; override instead of add → `a_manual_nudge_adds`;
  `6` leaving the lids → `loop_insert_across_the_upper_lid`; the mirror without the flips → `mirror_to_the_right`
  (first run: it passed while the test used `flip_x` as its own oracle - fixed); `without_bone` keeping the controls →
  `delete_a_lid_bone_and_undo`.
- **Panel tests:** `tests/test_gui_bone_panel_model.py` (+6, headless, on the Gollum scene: slider order and values,
  setup rows, blockers, condition B and its reset, the warnings per object and the cache) and
  `tests/test_gui_bone_panel_window.py` (+3 under `xvfb-run`: the section opened, combos for a new eye and its lids, the
  jaw refused, capture greyed then pressed, the manual reset, mirror, a slider click = view state, „Lider auf 0“,
  „Lider entfernen“, Strg+Klick 250 → 100).
- **Probe row** `--only-lids` (`experiments/drag_cost/probe_morph_gl.py`, §7.3): 200 slider steps (2 → 100 → 2 %) through
  `set_lid_value(..., quiet=True)` + the frame, draw separately. The scene as saved has no controls, so the probe sets
  one up through the same API (left: upper 38°, lower 9° about the bone's X, captured, mirrored); a scene with controls
  is measured as saved. Container [C] (llvmpipe software GL, not the reference PC):

  | Row | Points moved | Step p50 / p95 | Draw p50 / p95 | Step + draw p95 |
  |---|---|---|---|---|
  | `Oberlid L` | 189 | 1.39 / 1.95 ms | 7.08 / 9.57 ms | 11.28 ms |
  | `Blinzeln L` | 212 | 1.40 / 1.93 ms | 6.97 / 9.29 ms | 11.21 ms |
  | `Blinzeln` (both) | 401 | 1.59 / 2.22 ms | 6.94 / 9.78 ms | 12.27 ms |

  The step matches §7.1 (≈ 2 ms p95); the draw is a software rasteriser's. Only the reference PC decides the bar.

## Praxistest für Manu nach dem Bau (Deutsch, ca. 20 Minuten)

`python src/main.py`, Szene `scenes/Gollum_Head_09_rigging_02.mirai.json` laden, Knopf „Bone [+]“, ganz unten den
Abschnitt **„Lider“ aufklappen** (er startet zu; ist das Panel länger als das Fenster, scrollt es mit dem Mausrad).

1. **Links einrichten:** unter „Einrichten“ → „Auge hinzufügen …“ → `Bone_Auge_Links`; dann Oberlid
   `Bone_Upper_Lid_Left`, Unterlid `Bone_Lower_Lid_Left`. (Gegenprobe: `Kiefer` als Oberlid → abgelehnt, die
   Statuszeile sagt: sein Kopf liegt nicht in der Augenmitte.) Unter dem Auge stehen zwei Warnungen: Punkte mit
   Gewicht auf `Bone_Auge_Links` — in `Gollum` 117, im Edit-Objekt `Gollum_backup_noscale1 ZBrush` 89 (§11). Sind
   das beide deine Köpfe, oder ist einer ein alter Rest?
2. **„Geschlossen“ übernehmen:** „Geschlossen übernehmen“ ist grau (Tooltip: die Lider sind in Ruhe). Pose-Modus (`5`),
   `Bone_Upper_Lid_Left` als aktuellen Knochen wählen (Liste oben im Panel), mit `E` nach unten drehen, dann
   `Bone_Lower_Lid_Left` etwas nach oben, bis das Auge so geschlossen ist, wie du es willst. Unter dem Auge steht jetzt
   „Handdrehung aktiv“ für beide. „Geschlossen übernehmen“: nichts springt, „Blinzeln L“ steht auf 100 %, daneben die
   Winkel („Oberlid …°, Unterlid …°“), „Handdrehung aktiv“ ist weg. `Strg+Z`: deine Handdrehung ist wieder da; `Strg+Y`.
3. **Nach rechts spiegeln:** „Rechts aus Links“. „Blinzeln R“ auf 100 %: das rechte Auge schließt spiegelbildlich (das
   rechte Unterlid bewegt sich erst, wenn es Gewichte hat — §11).
4. **Jeden Regler ziehen:** Blinzeln (beide), Blinzeln L / R, Oberlid L / R, Unterlid L / R — einzeln und zusammen;
   über 100 % geht es nicht weiter; negativ öffnet weiter. `Strg`+Klick auf einen Regler: Zahl eintippen (über 100 wird
   100). „Lider auf 0“ stellt alle zurück.
5. **Halb und ganz blinzeln:** „Blinzeln“ auf 50 %, dann 100 %. Bleiben die Lider auf dem Augapfel? Treffen sie sich
   bei 100 % genau so wie in Schritt 2?
6. **Hand + Regler:** bei halb geschlossenem Auge im Pose-Modus das Oberlid mit `E` ein wenig drehen: die Drehung kommt
   zum Blinzeln dazu, „Handdrehung aktiv“ erscheint; „Zurücksetzen“ daneben nimmt nur sie weg.
7. **Pose und Ruhe:** bei halb geschlossenem Auge (Pose-Modus aus, `5`) einen Punkt am Kopf mit `W` verschieben:
   abgelehnt mit Hinweis auf `6`. `6`: Lider offen, Regler auf 0; `6` wieder: die Lider sind zurück.
8. **Loop Insert über ein Lid:** in Ruhe (`6`) einen Loop quer über das Oberlid; `6` zurück: die neuen Punkte gehen mit.
9. **Undo, Speichern / Laden:** `Strg+Z` / `Strg+Y` über Einrichten, Übernehmen, Spiegeln; Speichern, neu laden: die
   Einrichtung ist da, die Regler stehen wie gespeichert. **Frage an dich:** die Szene öffnet mit halb geschlossenen
   Lidern als Pose — Verschieben und Topologie sind gesperrt, bis du `6` drückst. Stört dich das? (Sonst: die Szene
   öffnet in Ruhe, und `6` holt die gespeicherten Lider.)
10. **Flüssig?** Den Regler „Blinzeln“ schnell hin und her ziehen. Fühlt es sich auf deinem PC flüssig an? Dazu der
    Messlauf `python experiments/drag_cost/probe_morph_gl.py --only-lids` (§7.3) und die Ausgabe in den Chat.
11. **Panel:** Ist der Abschnitt „Lider“ unten im Bone-Panel brauchbar, oder lieber ein eigenes Panel / weiter oben?
    (Layout vorläufig, Mirai UX gestaltet später.)

## Prüfung der Vorlage für Manu (Deutsch)

1. **Verständlich?** die Kurzfassung oben.
2. **Optionen:** §3.3 (wo die Einrichtung wohnt), §4.3 (was „geschlossen“ heißt), §4.4 (Hand + Regler).
3. **Nur deine Fragen:** L1–L8 (§13); alles andere ist als Standard festgelegt und `PROVISIONAL`.
4. **Nächster Schritt:** L1–L8 sind entschieden (2026-12-03, alle „ja“); alle drei Scheiben sind gebaut (§17–§19).
   Offen: dein Praxistest (oben) mit dem Messlauf auf deinem PC; die unabhängige Zweitmeinung (§14) wurde für den Bau
   nicht abgewartet (Manu 2026-12-03), die Prüfung des Planungsprojekts (§14.1) gilt.
