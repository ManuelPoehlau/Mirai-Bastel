# AD-048 — Correctives per gaze angle: a morph target follows where an eye looks, and the lids follow the gaze up / down

**Status:** **PROPOSED (2026-12-12)** — docs only; nothing built. Written from Manu's question (chat, 2026-12-12): „Wenn
man einen seitlichen Blick animiert, wie bekommen wir es hin, dass sich die Augenlider und das Fleisch drumherum korrekt
deformieren?“ and his order for this AD („ja, formulier den Auftrag für die neue Session vor“). **Decided (Manu, 2026-12-13): E1–E9 as
recommended** — „OK, wie 1-9 wie empfohlen“ (§18). **Slice 1 (Core) ordered (Manu 2026-12-13: „Slice 1 in neuer Session bauen“)** — handoff §19, review of record §19.5
(agreed with §19 in every point); **slice 1 (Core) built 2026-12-13** (§20: four gaze kinds, `LidControl` follow,
format 23). **Slice 2 (app, part A) ordered (Manu 2026-12-13: „Slice 2 in neuer Session starten“) and built 2026-12-13**
— review §21 (agreed with the AD in every point), implementation note §22 (per-eye angles, the four kinds, the E6 gate
and `6`, the hold, the panels). **Slice 3 (app, part B) ordered (Manu 2026-12-13: „Slice 3 in neuer Session starten“)
and built 2026-12-13** — review §23 (agreed with the AD in every point), implementation note §24 (the lid follow, „blink
wins“, the lid frame, the „folgt hoch / runter“ sliders). All three slices built. Next: Manu's Praxistest §22.7 + §24.7.
**Baseline:** `main` @ `e4b5404` (= the working branch `claude/inspiring-hypatia-mmuamb`, clean tree). **Tags:**
**[V]** read in code at the baseline (file:line) · **[C]** measured in the container (Linux, Python 3.13, NumPy 2.5; the
probe in §3.3 is a scratch script, not committed) · **[D]** a number recorded in a decided document (named) · **[H]**
hypothesis or general knowledge, not verified. `PROVISIONAL` marks every agent choice the Artist has not verified
(names, texts, panel rows, constants).
**Size:** L — a `src/core` change (four driver kinds, two `LidControl` fields, format 23), and a decided product rule is
amended for one case (AD-036 E2, §8).
**Builds on:** [AD-045](AD-045-CORRECTIVES-SHAPED-IN-THE-POSE.md) (shape a target in the pose; a target follows a source —
`core.MorphDriver`, format 22) · [AD-043](AD-043-LID-CONTROLS.md) §4.4 / §8.2 / §9 (lid bones, the `shown_pose` order, the
named gaze follow and gaze correctives) · [AD-036](AD-036-EYES-TEETH-AND-LIDS-ON-THE-RIG.md) §5 / §6 (gaze as a pose
source, E2, the lid frame) · [AD-046](AD-046-ANIMATION-CORE-DATA.md) §3.3 / §7 / §15 (the `gaze` kind, ORDER, the C1
hold) · [AD-028](AD-028-SKELETON-AND-SKINNING.md) §5.1 / §7.1 (morph first, skin second; „posed“) ·
[CORE_V1_FREEZE](CORE_V1_FREEZE.md) §7.

## Kurzfassung für Manu (Deutsch)

**Worum es geht:** Schaut ein Auge zur Seite, drehen die Lider kaum mit. Was sich ändert, ist die Form: die Hornhaut
wölbt das Lid an einer anderen Stelle, der höchste Punkt des Oberlid-Bogens wandert in Blickrichtung (beim Unterlid
schwächer), am Augenwinkel staucht sich die Haut auf der Blickseite und dehnt sich auf der Gegenseite — und zur Schläfe
sieht das anders aus als zur Nase **[H, Allgemeinwissen]**. Beim Blick hoch / runter dagegen **wandern** die Lider ein
gutes Stück mit.

**Heute:** Deine Lider sitzen auf eigenen Lid-Knochen (AD-043), nicht auf dem Augenknochen. Darum klappen sie beim
Seitenblick nicht wie ein Visier mit (gut), reagieren aber auch sonst gar nicht auf den Blick. Ein Morph-Target kann schon
dem Kiefer oder einem Lid folgen (AD-045) — dem Blick noch nicht.

**Vorschlag — zwei Teile, beide aus derselben Quelle:**

1. **Blick-Korrekturen (Teil A):** Ein Target kann dem Blick **eines Auges** folgen, getrennt nach Richtung: „Blick
   Schläfe“, „Blick Nase“, „Blick hoch“, „Blick runter“ (je Auge). 100 % = Blick ganz zur Seite (45°) bzw. ganz hoch /
   runter (35°) — die Ränder des Blick-Pads. Gemessen wird der Winkel, um den **dieses Auge** sich wirklich dreht (mit
   Schielen auf nahe Ziele), nicht der Pad-Wert: bei Fokus 25 steht jedes Auge schon beim „geradeaus“ des Pads 7,5° zur
   Nase gedreht. Formen wie in AD-045: Blick aufs Pad setzen, Tab, in der Pose formen.
2. **Lider folgen dem Blick hoch / runter (Teil B):** pro Lid zwei Werte „folgt hoch“ / „folgt runter“ (0–100 %); das Lid
   dreht sich um diesen Anteil des Auf-/Ab-Winkels mit. Beim Blinzeln gewinnt das Blinzeln (geschlossen bleibt genau
   geschlossen).

Schräge Blicke: zunächst Seite + Höhe zusammen (zwei Targets gleichzeitig). Eigene Formen für die Ecken später.

**Was sich für dich ändert:** Solange etwas dem Blick folgt und der Blick auf **„Ziel“** steht (Pad oder Animation),
zählt der Blick als Pose — am Kopf ist Verschieben dann gesperrt wie bei offenem Kiefer, `6` schaltet auch den Blick in
Ruhe und zurück. Mit Blick „Kamera“ / „Maus“ bleibt alles wie heute: nur die Augäpfel drehen, du kannst modellieren.

**Deine Entscheidungen** (je eine Zeile; Tabelle §18):

- **E1 Quelle:** der Winkel jedes Auges, so wie der Augenknochen ihn zeigt (empfohlen), oder die Pad-Winkel für alle?
- **E2 Arten:** vier je Auge — Schläfe / Nase / hoch / runter — benannt vom Auge aus (empfohlen), oder links / rechts?
- **E3 100 %:** Seite 45°, hoch / runter 35° (empfohlen), oder einheitlich 50°?
- **E4 Core:** vier neue Quellen und die Lid-Folge-Werte, Dateiformat 23 (go / nein)?
- **E5 Reihenfolge:** Blick → Lid-Folge → Lid-Regler → Kiefer → gesteuerte Gewichte → Morph → Skinning (empfohlen)?
- **E6 Blick als Pose:** nur in „Ziel“ und nur wenn etwas dem Blick folgt (empfohlen), oder in jedem Blick-Modus?
- **E7 Lid-Folge:** im selben AD, eigene Scheibe nach den Korrekturen (empfohlen), oder ein eigenes AD?
- **E8 Schräg:** Seite + Höhe addieren, Kombinationsformen später (empfohlen)?
- **E9 Lid-Schattierung im Augen-Pass:** bei Korrekturen so lassen, bei der Lid-Folge den Lid-Rahmen mitdrehen
  (empfohlen)?

## 0. Inputs and what this AD does with them

| Input | Here |
|---|---|
| Manu 2026-12-12: lids and the flesh around them must deform correctly in an animated side look | §2 (what should happen), part A (§3–§8), part B (§9) |
| AD-043 §8.2: „Correctives per gaze angle … its own AD“; „Lids follow the gaze up/down … `follow_up`, `follow_down`; a later additive `LidControl` field“ | this AD is that one: part A = correctives, part B = follow (E7) |
| AD-045 §4.1: „Further sources (gaze angle for the cornea bulge …) use the same record later“; §14.5 R4: a new kind is an additive entry with its own format number | §6: four kinds in `DRIVER_KINDS`, format 23 |
| AD-045 §16.2 (`PROVISIONAL`): „The source is the slider value, not the posed bone“ | §3: the gaze control's value per eye — the angle the gaze gives the eye bone, not a read-back of the posed skeleton (E1) |
| AD-036 §5.3 E2 („ja“): the gaze moves the lids only in a pose; at rest only the eyeballs turn, modelling stays possible | §8: kept for „Kamera“ / „Maus“; amended for a „Ziel“ gaze that something follows (E6) |
| AD-036 §6: sideways the eye-bone weights swing the lid like a visor — „Wrong“; remedy „correctives: morph targets dialled by the eye angle“ | part A |

## 1. Facts (verified at `e4b5404`)

| # | Fact | Where |
|---|---|---|
| F-1 | `DRIVER_KINDS = ("jaw_open", "lid_upper", "lid_lower")`, a closed tuple; `MorphDriver(kind, bone, a, b)` frozen, `0 <= a < b <= 1`, every refusal a `MeshError`; an unknown kind refuses the file | `src/core/mesh.py:116`, `:130-168` [V] |
| F-2 | Format 22 (`DRIVER_FORMAT_VERSION`) is written only when a layer has a driver; the gate „driver below 22 refuses the file“ lives in the serializer (`_check_drivers_allowed`); reads 2–22 | `src/core/serialization.py:226`, `:238`, `:293-310`, `:313-318` [V] |
| F-3 | The driven weight is computed from **slider values** (`DriverInputs(rig, lids, jaw)`), `w = round(100·clamp((f−a)/(b−a), 0, 1))`; a dead source drives 0 % | `src/mirai/morph_drivers.py:42-100` [V] |
| F-4 | `update_driven` runs on every shown-pose change (`Application._on_pose_shown`, before the open view follows), after Undo / Redo, a link change and a load; it refreshes the mix only when a shown weight changed | `src/mirai/application.py:1203-1209`, `src/mirai/controllers/morph.py:245-266` [V] |
| F-5 | `shown_pose` order: user pose → the gaze replaces the eye bones' channels → lid sliders compose onto the lid bones → jaw composes onto the jaw bones | `src/mirai/controllers/objects.py:423-433` [V] |
| F-6 | The gaze drives the eye bones only **in a pose**: `mode == "rest" or not (lids_posed or is_posed(rig, pose))` → the user pose unchanged; `lids_posed` is „a lid or jaw channel exists“. Otherwise each eye bone gets `gaze_channel` = the shortest turn of the head-carried eye to the target, clamped to 50° | `objects.py:435-457`, `src/mirai/bone_links.py:160-180` [V] |
| F-7 | At rest the gaze turns the eye **objects** (`aimed_transform`, the same `swing`, the same 50° clamp), not bones | `src/mirai/eye_gaze.py:114-140`, `objects.py:1528-1555` [V] |
| F-8 | Gaze modes `rest` / `camera` / `mouse` / `target`; `MAX_GAZE_DEGREES = 50`, `PAD_DEGREES = (45, 35)`; the pad's angles are taken **from the eyes' mid point** (`pad_angles`), yaw positive = the frame's `right` „as seen from the front“ | `eye_gaze.py:27-35`, `:143-183` [V] |
| F-9 | `camera` / `mouse`: the target moves every frame; `sync_gaze` re-derives the shown pose only while the gaze drives bones, else it only redraws (no `update_driven`) | `objects.py:1590-1597` [V] |
| F-10 | Animation applies keyed control values per frame in `ORDER = (jaw.open, lid, morph, gaze)`, one call per kind; `POSING_KINDS = (jaw, lid, gaze)`; gaze keys hold scene-wide pad angles (`("yaw",)`, `("pitch",)`) and set mode „Ziel“ | `src/mirai/animation/channels.py:36`, `src/mirai/controllers/animation.py:40`, `:240-256`; AD-046 §15 [V] |
| F-11 | The skin stage's `set_pose` only marks the stage dirty (evaluated once per draw) | `src/mirai/skinning.py:635-638` [V] |
| F-12 | Base editing with a morph weight above 0 % is allowed at rest (picking on the mix, writes at rest); only a **pose** locks position / topology edits (S5) | `src/mirai/morph_targets.py` module doc; AD-028 §7.1 [V] |
| F-13 | The eye pass's lid shadow and lid band read **constant** margin heights `EyeLook.lid_upper` / `lid_lower` (eye radii, default 0.37 / −0.47) as a straight edge in the lid frame (the head-carried rest placement); nothing in `src/mirai` changes them with a lid slider or the gaze | `src/core/scene.py:255-277`, `src/mirai/eye_object.py:67-68`, `src/viewport/eye_optics.py:611-649`, `src/viewport/eye_pass.py:72-73` [V] |
| F-14 | `LidControl(eye, upper, lower, upper_closed, lower_closed)`, strict keys | `src/core/rig.py:188-213` [V] |
| F-15 | L/R bone pairs are derived from names + mirror geometry (AD-041); „in the Gollum scenes `Auge_Links` sits at −X“; the eyes look down +Z, so `Auge_Links` is the eye on the **viewer's** left | `src/mirai/bone_mirror.py:1-12`; §3.3 probe [V/C] |
| F-16 | `Gollum_Head_09_rigging_02`: two eyes linked to eye bones (`Auge_Links` → 5, `Auge_Rechts` → 6), radius 0.0952, centres 0.305 apart (1.60 radii from the mid point each), each eye's rest forward 3.8° outward; no lid or jaw control stored in the file (tests set them up) | §3.3 probe [C] |

## 2. What should happen (anatomy, not verified)

All **[H]** (general knowledge, Manu's eye decides):

- **Side look:** the lids barely rotate sideways. The cornea bulge moves under the upper lid, so the peak of the lid arc
  moves toward the gaze (the lower lid less). At the corners the skin bunches on the gaze side and stretches on the other.
  Temporal and nasal sides differ (the nasal corner is tied to the nose, the temporal one is free).
- **Up / down:** the upper lid follows the eye nearly fully on a down look and partly on an up look; the lower lid follows a
  down look partly; brow and cheek flesh go with it. This is a **rotation about the eye centre** — what the lid bones of
  AD-043 already do — plus shape.
- **Diagonal:** roughly side + height; the corners need their own shape for a convincing result.

Consequence for the design: the side look is **shape** (morph correctives, part A); up / down is mostly **travel** (lid
bones, part B) plus shape (part A's up / down kinds).

## 3. The source value (Q1, E1)

### 3.1 Options

| | **P — per eye, the angle the gaze gives the eye bone (recommended)** | S — the scene-wide pad angles |
|---|---|---|
| Value | the swing of **this** eye from its rest forward to the target, in its head-carried frame, split into side and height (§3.2); exactly the turn `gaze_channel` gives its bone (F-6) | yaw / pitch of the target seen from the eyes' mid point (F-8) |
| Vergence | included: both eyes converge on a near target | missing: both eyes get the same value |
| Rest stance (3.8° outward) | included: 0 = the eye as sculpted | missing |
| Modes | the same in `target`, `camera`, `mouse`, animation | only `target` has stored pad angles; the others need `pad_angles` of the moving target |
| L / R asymmetry of a side look | yes (the nasal eye turns more) | no |

### 3.2 Recommendation: P, computed from the gaze control (not read back from the skeleton)

- **Definition:** for an eye with its eye bone `e`, while the gaze drives `e` (F-6, and §8's extension): `G_e` = the swing
  `bone_links.gaze_channel` uses (head-carried eye, target, 50° clamp). The aim `d = G_e·f` (with `f` the head-carried rest
  forward), and in the head-carried rest frame (`f`, `u` the rest up, `t` the **temporal** horizontal direction — §4.2):
  `side = atan2(d·t, d·f)` (positive = temporal, negative = nasal), `height = asin(d·u)` — the pad's own decomposition
  (`pad_angles`), per eye. While the gaze does not drive `e` (mode „Ruhe“, or not posed): `side = height = 0`.
- **Why not the posed bone:** a hand-turned eye bone (gaze „Ruhe“, E in pose mode) does not drive a corrective — the same
  rule as AD-045 §16.2 for the jaw and the lids. The source is the **control** (here: the gaze), evaluated per eye; it
  equals the angle the eye bone shows after `shown_pose` because both come from the same `swing` (AD-036 §5.2, [H,
  algebra; tested in slice 2]). That resolves the contradiction: AD-045 reads control values, and the gaze's control value
  for a lid region **is** a per-eye angle.
- **Where:** a pure function in `mirai.eye_gaze` (e.g. `eye_angles(carried_eye, target, temporal)`), called in
  `ObjectController._gaze_pose` for each driven bone; the result (`{eye BoneId: (side°, height°)}`) goes into
  `DriverInputs` as a third input beside `lids` / `jaw`.

### 3.3 Measured [C] (probe on `Gollum_Head_09_rigging_02`, per-eye angles relative to each eye's rest forward)

| Focus (eye radii) | Pad yaw 0° | Pad yaw 30° (toward +X) | Pad yaw 45° |
|---|---|---|---|
| 3 | 31.9° nasal / 31.9° nasal | `Auge_Links` 50.0° nasal (clamped) / `Auge_Rechts` 6.0° nasal | 50.0° nasal / 10.0° temporal |
| 10 | 12.9 / 12.9 nasal | 41.1 nasal / 17.6 temporal | 50.0 nasal / 33.9 temporal |
| 25 (default) | 7.5 / 7.5 nasal | 36.9 nasal / 22.9 temporal | 50.0 nasal / 38.5 temporal |
| 300 | 4.1 / 4.1 nasal | 34.1 nasal / 25.9 temporal | 49.0 nasal / 41.0 temporal |

- The pad's value differs from either eye by the rest stance (3.8°) plus vergence (0.3° at 300 radii, 3.7° at 25, 28° at
  3). S would drive both eyes' correctives with one wrong number; P gives each eye its own.
- Cost: both eyes' angles in pure Python ≈ 15 µs per evaluation [C].
- Consequence: at the default focus a „Blick Nase“ corrective stands at ≈ 17 % with the pad at 0° (7.5° / 45°). That is
  the real convergence; if it shows, `a` („ab“, AD-045 K5) gives a dead zone (§5).

## 4. Source kinds, names and mirroring (Q2, E2)

### 4.1 One signed value or separate kinds

Separate kinds, each `≥ 0`: a side look to the temple and one to the nose are **different shapes** (§2), so a target
follows one direction; a signed kind would need `a` / `b` below 0 (a Core rule change, F-1) and still one target per
direction. Recommended kinds (`PROVISIONAL` names):

| Kind | Value (0…1 before `a` / `b`) | Label (German) |
|---|---|---|
| `gaze_temporal` | `max(side, 0) / 45°` | „Blick Schläfe L“ |
| `gaze_nasal` | `max(−side, 0) / 45°` | „Blick Nase L“ |
| `gaze_up` | `max(height, 0) / 35°` | „Blick hoch L“ |
| `gaze_down` | `max(−height, 0) / 35°` | „Blick runter L“ |

`bone` = the **eye bone** (as the lid kinds, AD-045 §14.5 R2), the side label from `lid_controls.side_label`. Clamped to
1 above the full scale (§5).

### 4.2 Relative to the eye, not to the world

- **Temporal / nasal** (recommended): the anatomy differs by side of the face, not by world direction (§2); and the
  scene's „Links“ is the viewer's left (F-15) — a world „links“ would be ambiguous. Up / down is the head-carried up.
- **Which way is temporal:** away from the eyes' mid point along the head-carried frame's horizontal axis (`gaze_frame`,
  F-8; `PROVISIONAL`). **Single eye (§25, 2026-12-17):** with fewer than two gaze eyes the side comes from the eye bone's
  name token instead; no token = dead source („Seite unbekannt“). (The first rule here was „single eye = dead, zweites
  Auge fehlt“; superseded.)
- **World naming (rejected):** „Blick links / rechts“ would make a mirrored corrective swap kind **and** bone, and its
  name would depend on which way the head faces.

### 4.3 Mirroring

Eye-relative kinds are mirror-invariant: a „Blick Schläfe L“ target mirrored to the right eye is a „Blick Schläfe R“
target — only `bone` changes, to the eye bone's AD-041 partner (`bone_mirror.pair_info(...).partner`). The Core keeps
copying the value unchanged (AD-045 §14.5 R3); a „Target L → R“ command (offsets mirrored, driver bone → partner) is app
behaviour and not in this AD's scope (§16). The lid follow values of part B are scalars per lid and mirror unchanged with
AD-043's „Rechts aus Links“.

## 5. Mapping: which angle is 100 % (Q3, E3)

| | **Side 45°, up / down 35° (recommended)** | Uniform 50° (the clamp) |
|---|---|---|
| Meaning | the pad's edges: „ganz zur Seite“ / „ganz hoch“ = 100 % | the furthest any eye can turn |
| Up / down reachable | 100 % at the pad's edge | only 70 % from the pad (35° / 50°) |
| Side at the pad's edge (focus 25, §3.3) | nasal eye 100 % (50° clamped from 111 %), temporal eye 86 % | nasal 100 %, temporal 77 % |

- **Stored as the kind's meaning**, not as a value: the constants (45°, 35°) belong to the kinds' definition (named in the
  CORE_V1_FREEZE entry). They do **not** follow `PAD_DEGREES` (`PROVISIONAL`) — a later pad change must not rescale every
  saved corrective. Changing them would be new kinds.
- **`a` / `b` fit unchanged:** every gaze kind is `≥ 0`, so `0 <= a < b <= 1` (F-1) covers every sub-range of 0…45° /
  0…35°. „ab“ (a dead zone against the convergence of §3.3) and „bis“ (100 % earlier, e.g. the temporal eye's 86 %) stay
  the later panel addition of AD-045 K5 — stored now, no format step.
- **Alternative: a stored full-scale angle per driver** — a new `MorphDriver` field for one use; rejected (YAGNI; `b`
  already reaches 100 % earlier).

## 6. Core change (Q4, E4; CORE_V1_FREEZE §7)

1. **Requirement:** a target follows an eye's gaze direction, saved with the scene (Manu 2026-12-12; AD-043 §8.2).
2. **Public API not enough:** `DRIVER_KINDS` is closed (F-1); an app-side kind would refuse the file on load.
3. **Documented:** here.
4. **Smallest extension:**
   - `DRIVER_KINDS` += `("gaze_temporal", "gaze_nasal", "gaze_up", "gaze_down")`; `MorphDriver` unchanged otherwise
     (`bone` = the eye bone, opaque to the mesh; a dead source loads).
   - With part B (E7): `LidControl` gains `upper_follow` and `lower_follow`, each a pair `(up, down)` of floats in
     `[0, 1]` (`PROVISIONAL` range), default `(0.0, 0.0)` = no follow; written only when non-zero, so every existing
     control writes the same text.
   - **Format 23** (`GAZE_FORMAT_VERSION`, `PROVISIONAL` name) written only when some driver has a gaze kind or some lid
     control follows the gaze; else 22 or lower as today. Reads 2–23. A gaze kind in a file below 23, or a follow value
     in a file below 23, refuses the file (the R6 pattern: the gate in the serializer, the shape in the Core). Files ≤ 22
     load unchanged. **Number rule:** whichever AD needing a version is built first takes 23 (the AD-045 / AD-046
     precedent); the UV audit's phases (2026-12-12) may need one.
5. **Tests:** `test_morph_driver.py` (the new kinds, a gaze kind in a v22 file refused, v23 round trip, 2–23 read and 24
   refused), `test_lid_control_format.py` (follow values: validation, round trip, refused below 23, default text
   unchanged); the eleven pins of „23 is the first unknown version“ move to 24 (`test_rig.py`, `test_eye_sclera.py`,
   `test_bone_link_format.py`, `test_paint_format.py`, `test_look_format.py`, `test_look_maps_format.py`,
   `test_look_regions_format.py`, `test_lid_control_format.py`, `test_jaw_control_format.py`, `test_animation_format.py`,
   `test_morph_driver.py`; `test_goz_format.py` to check).
6. **Then** the change, with a CORE_V1_FREEZE §7.1 entry and the „Revidiert“ line.

Not touched: `PointLayerInfo`, the journal records, `Rig` otherwise, `JawControl`, every existing signature.

## 7. Evaluation order and cost (Q5, E5)

### 7.1 Order

```text
controls (user pose, gaze, lid sliders, jaw)                        view state / animation
  → shown_pose: user → gaze (eye bones; per-eye angles §3.2)
               → lid follow (part B, onto lid bones)
               → lid sliders → jaw                                    F-5, AD-043 §8.2
  → on_pose_shown: update_driven (lid, jaw, per-eye gaze angles)      F-4
  → surface: morph stage (driven weights) → skin stage (shown pose) → SubD     AD-028 §5.1
```

- **Fits today's pipeline:** the driven weights depend only on control values and the gaze geometry (the head-carried
  eye placements come from the **user** pose's parent transforms, F-6), never on the morph or skin result — no cycle.
  Morph first, skin second keeps a corrective riding the head and the lid bones (AD-028 §5.1).
- **Lid follow before the lid sliders:** `L_shown = L_slider ∘ L_follow ∘ L_user` (AD-043 §8.2), so a blink at 100 %
  ends exactly at the captured closed pose (§9.2).
- **Animation order (jaw → lids → morph → gaze, F-10):** it is the order in which keyed **control values** are set per
  frame, not a surface order. The driven overlay is recomputed on every shown-pose change and a morph track on a driven
  target is skipped (AD-045 §16.1), so applying the gaze last is correct: the frame's driven weights are a function of the
  frame's final control values [H; slice 2 tests it like AD-046 §15: stepping = random scrubbing = a fresh app, bit-exact].
- **Gap found (F-9):** in `camera` / `mouse` the per-frame gaze update calls `update_driven` only while the gaze drives
  bones. With E6 („Ziel“ only) camera / mouse gazes drive gaze correctives only in a pose that exists anyway — there
  `sync_gaze` already re-derives the pose → `update_driven` runs. Slice 2 tests this path explicitly.

### 7.2 Cost per frame

| Step | Cost | Tag |
|---|---|---|
| Per-eye angles (two eyes) | ≈ 15 µs | [C] |
| `update_driven` | one dict pass over objects × targets (AD-045 §16.4) | [V] |
| Mix refresh | only when a whole-percent weight changes; a keyed weight changing every frame: `clock morph` tick p50 0.30 ms on 87.5k, 0.34 ms on the head | [C] `RESULTS_REST_CROSS_KINDS_CONTAINER_2026-12-05` |
| Skin | lazy, once per draw (F-11); gaze-only poses move no head point in Manu's method (eye bones carry no head weight, AD-043 §9); part B adds the lid bones: `clock blink` tick p50 2.7 ms vs 2.1 ms (jaw alone) on the head | [V] / [C] |
| Shown-pose passes per frame | up to three (jaw, lids, gaze set separately) — each cheap; batch into one only if the probe shows it | [H] |

### 7.3 Holding the surface (C1)

A gaze corrective crossing 0 % rebuilds the mix surface on a dense mesh unless held (87.5k ≈ 1.3 s per crossing without
the hold [C], AD-046 §15). Playback: AD-045 slice 3 already holds the morph stage of objects with a live driven target
while a posing track (gaze is one, F-10) holds the skin stage — it extends to gaze kinds by the liveness check.
Interactive (pad drag, a camera gaze in a pose): **new** — hold the morph stage of every object with a live gaze-driven
target while the gaze drives bones (like `keep_edit_surface`). Slice 2's DoD measures it (§14).

### 7.4 Measurement (slice 2 / 3, `experiments/drag_cost/probe_morph_gl.py`, `PROVISIONAL` row names)

- `gaze pad` (Gollum scene, two gaze correctives on the head, pad swept ±45° through 0 at 60 Hz), `gaze camera` (a camera
  orbit with a gaze in a pose), `clock gaze` (a keyed gaze 1 / 12 / 24 with the jaw and Blinzeln): bars 16.7 ms (step),
  41.7 ms (24 fps), `rebuilt 0`.
- **87.5k:** the fixture has no eyes and no rig, so the row drives the same weight path with a stand-in source (a
  driven weight crossing 0 % every few frames): `gaze weight 87.5k`, `rebuilt 0`. The reference PC decides.

## 8. Gaze as a pose, and shaping in the pose (Q6, E6)

### 8.1 Why it matters

AD-045 part A shows the editing view **in the pose** only „while the rig is posed and the base bound“ (AD-045 §3.1). With
the gaze alone the rig is not posed (F-6), so the gaze drives no bone and — by §3.2 — no corrective. Manu's case (animate a
side look with nothing else posed) needs the gaze to count.

### 8.2 Options

| | **Z — a „Ziel“ gaze counts as a pose when something follows the gaze (recommended)** | A — every gaze mode counts when something follows | R — correctives follow without a pose |
|---|---|---|---|
| Rule | posed also when gaze mode = `target` **and** the scene has a gaze follower (a live gaze driver or a non-zero lid follow); added to the gate of F-6 | posed when gaze ≠ `rest` and a follower exists | the per-eye angle is computed at rest too; no lock (morph weights do not lock, F-12) |
| Animation, pad | correctives, follow, posed view — all work | all work | correctives work; part B cannot (bones at rest would be a pose); a lid follow would contradict E2 |
| Modelling with the eyes on the camera (E2's product truth: AD-036 §11) | unchanged: `camera` / `mouse` stay at rest | locked while followers exist | lids deform while orbiting — against E2's wording („der Blick bewegt die Lider nur in einer Pose“) |
| Cost of a moving target | none at rest | per frame in camera / mouse | per frame in camera / mouse, with 0 % crossings |
| One rule for A and B | yes | yes | no |

Z: a scene without gaze followers behaves exactly as today (E2 untouched). With followers, the deliberate gaze („Ziel“ —
the pad, or any gaze animation, which sets „Ziel“, F-10) is a pose like an open jaw: the S5 refusal names `6`, and **`6`
takes the gaze along** (`Ziel` → `Ruhe`, back to the same target — AD-043 §5.2's rest toggle extended, `PROVISIONAL`).
Every downstream consumer reads „posed“ through the shown pose (the gaze then puts channels on the eye bones), so the
change is one condition in `_gaze_pose`'s gate plus the definition in AD-028 §7.1.

### 8.3 Shaping a gaze corrective (AD-045 part A, unchanged mechanics)

Workflow: new target → „Folgt: Blick Schläfe L“ → pad to the temple side (now posed by Z) → Tab → the view in the pose
(the other targets as dialled, the target at 100 %, AD-045 K3) with the eyeballs beside it drawn as the originals (posed
twins, AD-045 §3.5) → shape → Tab. In Manu's method the eye bones carry no head weight, so the head's `M_v` is the
identity except where part B turns the lid bones; the inverse write is exact either way (AD-045 §2). The panel shows the
source's value (§13) so the artist shapes where the source is at 100 %, or knows it is at 86 %.

**Pose changes while the view is open:** a pad drag re-derives the view (AD-045 §3.3). A camera gaze while shaping would
re-derive every frame — Z does not make camera gazes a pose on their own, so this only happens in a pose from another
source; named as a risk (§15).

## 9. Part B — the lids follow the gaze up / down (Q7, E7)

### 9.1 Same AD, own slice

Same AD because it shares the source (the per-eye height of §3.2), the gate (§8, E6) and the format step (§6); separate
slice because it changes the lid bones' pose (a different code path, `lid_controls`) and is judged separately in the
Praxistest. Recommended build order: correctives first (Manu's side-look question), follow second.

### 9.2 Rule (`PROVISIONAL`)

- Per lid of a `LidControl`: `follow = (up, down)` in `[0, 1]` (§6).
- **Channel:** a rotation about the eye's head-carried horizontal axis through the eye centre (= the lid bone's head,
  AD-043 §3.4) by `k · height`, with `k = up` for `height > 0`, `down` for `height < 0` — expressed in the lid bone's rest
  frame like `lid_rotation` (AD-043 §4.2).
- **Blink wins:** the follow angle is scaled by `1 − max(f, 0)` with `f` that lid's slider fraction; at `f = 1` the
  shown lid is exactly the captured closed pose (`L_slider ∘ L_follow ∘ L_user` with `L_follow = I`), so lids never cross
  in a blink during a down look. A wider-open lid (`f < 0`) follows fully.
- **„Posed“:** a non-zero follow channel is a pose (as a lid fraction is, AD-043 §5.1) — by §8 it exists only while the
  gaze drives the eye bones, so no new lock beyond E6.
- Starting values are Manu's (defaults 0; an orientation, [H]: upper lid down ≈ 0.8–1.0, up ≈ 0.5; lower lid down
  ≈ 0.3–0.5, up ≈ 0.2).

## 10. Oblique gazes (Q8, E8)

Side and height act together: a look up-left drives „Blick Schläfe“ and „Blick hoch“ at their own values, and the morph
mix adds them (morph first). The decomposition is the pad's (§3.2), clamped by the 50° swing, so the diagonal at the pad's
corner (45° / 35°) gives less than 100 % on each axis. **Named, not designed:** combination correctives (a target driven
by the product of two sources, or by a 2-D angle region), and in-betweens (a rise-and-fall instead of a ramp) — both are
the „later `drivers` list“ of AD-045 §14.5 R4; nothing here blocks them.

## 11. The lid shading in the eye pass (Q9, E9)

- **Today [V]:** the eye pass shades a lid shadow and a lid band from **constant** margin heights in the lid frame (F-13)
  — a straight edge that does not move when a lid slider closes the lid. A blink is already not congruent with the
  shading.
- **Part A (correctives):** a gaze corrective changes the margin locally (arc peak, a bulge) by a fraction of a millimetre
  **[H]**; the straight edge cannot follow a local shape. Recommended: accept (the same class as today's blink, smaller);
  LookDev's key shadow (AD-039 §5, S2 „Augen-Schatten“) is computed from the head's real lids and follows every corrective
  automatically [V: `eye_pass.py:520-526`].
- **Part B (follow):** the lid travels by `k · height` — several millimetres at a 30° down look **[H]**. Recommended: turn
  the lid frame (`EyeDraw.rest_matrix`, AD-036 §5.2) by the **upper** lid's follow angle, which keeps the shadow edge on the
  upper margin exactly (both are rotations about the eye centre; AD-036 §6 foresaw this: „a later lid-follow fraction can
  turn [the frame] part-way“). The lower margin then moves with the upper lid's angle (an approximation; it carries no
  shadow).
- **Later, named:** margin heights from the lid geometry itself (lid fraction, follow and correctives) — its own decision.

## 12. Effect on decided documents (in the build slices' commits)

| Document | Change |
|---|---|
| AD-036 §5.3 (E2) | amended: a „Ziel“ gaze with gaze followers counts as a pose (§8); camera / mouse unchanged |
| AD-028 §7.1 | „posed“ also: a „Ziel“ gaze while something follows the gaze |
| AD-043 §5.2 | `6` takes the gaze along (Ziel ↔ Ruhe) |
| AD-043 §8.2 | „built as AD-048“ (part A / part B) |
| AD-045 §4.1 | the gaze kinds |
| AD-036 §5.2 | the lid frame turned by the upper lid's follow angle (part B) |
| CORE_V1_FREEZE §7.1 | gaze kinds, `LidControl` follow, format 23 |

## 13. Interaction and panel (`PROVISIONAL`)

- No new key. Morph panel „Folgt:“ gains per eye „Blick Schläfe / Nase / hoch / runter L / R“; a driven row shows the
  value („folgt 86 %“), the tooltip the angle („Blick Schläfe L: 38,5° von 45°“).
- Eye panel (gaze pad): a hint line „2 Korrekturen folgen dem Blick“ and, while a gaze follower exists, „Ziel = Pose (6 =
  Ruhe)“.
- Bone panel „Lider“ (part B): per lid two sliders „folgt hoch“ / „folgt runter“ (0–100 %, one Undo step per release, as
  rig data).
- Status texts: the S5 refusal in a gaze pose names „Blick in Ruhe: 6“.

## 14. Slices and Definition of Done

| Slice | Content | Done when |
|---|---|---|
| 1 (Core) | §6: four gaze kinds, `LidControl.upper_follow` / `lower_follow`, format 23, CORE_V1_FREEZE entry | contract tests (kinds, ranges, round trip, gate below 23, unchanged text without gaze data, 2–23 read / 24 refused, a dead eye bone loads); the eleven pins moved; `tests/` fully (a `src/core` change); review of record as AD-045 §14.5 unless Manu waives it |
| 2 (app, part A) | §3.2 per-eye angles, §4 kinds (labels, dead reasons, options), §7 order and the hold, §8 Z and `6`, §13 morph / eye panel | `tests/test_gaze_correctives.py` (Gollum scene, eyes linked, headless): per-eye angle = the eye bone's shown angle (≤ 1e-12), at rest 0; the four kinds per eye incl. temporal / nasal per side; vergence (focus 3 vs 300 differ); Ruhe → 0 %; camera / mouse at rest → nothing posed, modelling allowed (E2); Ziel + follower → posed, S5 refuses, `6` parks and restores; a keyed gaze plays and scrubs bit-exact with the driven weights; scenario: link → pad → Tab → shape → Tab → pad 0 shows the rest shape bit-exact, the pad edge the shaped pose; save / reload; mutation checks (pad angles instead of per-eye; world sign instead of temporal; the Ziel gate removed); probe rows §7.4 with `rebuilt 0` |
| 3 (app, part B) | §9 follow, §11 lid frame, the „Lider“ sliders | `tests/test_lid_follow.py`: follow 0 = bit-exact today; down look turns the lid by `k·height` about the eye centre; blink at 100 % equals the closed pose during a down look (no crossing); follow fades with `f`; the lid frame turns with the upper follow; Undo per release; save / reload; probe row `clock gaze` with follow; mutation check (fade removed) |

Each slice ends with its implementation note here, the index row, ATELIER, and a German Praxistest.

## 15. Risks and guards

| Risk | Guard |
|---|---|
| A linear corrective looks right only at 100 % of its source (AD-045 §8) | `a` / `b` stored; in-betweens later on the same record (§10) |
| Default convergence shows a nasal corrective at ≈ 17 % straight ahead (§3.3) | it is real; „ab“ later (K5); the panel shows the value |
| Z locks modelling while the pad gaze is on | only with followers; `6` parks the gaze; the refusal names it |
| A camera gaze inside another pose re-derives an open editing view every frame | shape with the pad (§8.3); if it bothers, freeze the gaze target while the view is open (one check) |
| 0 % crossings rebuild on dense meshes | §7.3 hold; probe rows with `rebuilt 0` |
| Temporal side undefined with one eye | the bone name's side token decides (§25); without one: dead source „Seite unbekannt“ |
| Diagonal double-counting at the corners | expected; combination shapes named (§10) |
| Lid shading not congruent with correctives | §11: small; LookDev shadow geometric; part B turns the frame |

## 16. Not in scope

Combination / in-between correctives; „ab / bis“ in the panel (AD-045 K5); a „Target L → R“ mirror command; gaze
sources from a hand-posed eye bone; the brow / cheek as bones; per-eye rest divergence while aiming (AD-036 §5.6); DQ
skinning; any keymap entry; margin heights of the eye pass from geometry (§11).

## 17. Cost

Slice 1: as AD-045 slice 2 (a tuple, two fields, one gate, the pins). Slice 2: `eye_gaze` (one function), `_gaze_pose`
(angles + gate), `morph_drivers` (kinds), the morph hold, two panel lines, one scenario test, probe rows. Slice 3:
`lid_controls` (one channel), `ObjectController.lid_transform` (the frame), the „Lider“ sliders, one test. No new
subsystem.

## 18. Entscheidungen (Deutsch)

Manu 2026-12-13: „OK, wie 1-9 wie empfohlen“ — every row below is decided as its recommendation.

| # | Frage | Empfehlung (entschieden 2026-12-13) |
|---|---|---|
| E1 | Quelle: Winkel **jedes Auges** (wie der Blick den Augenknochen dreht, mit Schielen, 0 = Auge wie modelliert) oder die Pad-Winkel für beide? Ein von Hand gedrehter Augenknochen zählt nicht | pro Auge (§3) |
| E2 | Arten: vier je Auge — Schläfe / Nase / hoch / runter, vom Auge aus benannt; Spiegeln tauscht nur den Augenknochen | ja (§4) |
| E3 | 100 % = Seite 45°, hoch / runter 35° (Pad-Ränder), fest; „ab / bis“ bleibt später | ja (§5) |
| E4 | Core: vier Quellen, Lid-Folge-Werte am Lid-Setup, Dateiformat 23 (nur geschrieben, wenn genutzt) | go (§6) |
| E5 | Reihenfolge: Blick → Lid-Folge → Lid-Regler → Kiefer → gesteuerte Gewichte → Morph → Skinning; Animation bleibt wie sie ist | ja (§7) |
| E6 | Blick als Pose: nur bei „Ziel“ (Pad, Animation) und nur, wenn etwas dem Blick folgt; „Kamera“ / „Maus“ wie heute; `6` schaltet auch den Blick in Ruhe | ja (§8) |
| E7 | Lid-Folge hoch / runter im selben AD, eigene Scheibe nach den Korrekturen | ja (§9) |
| E8 | Schräg: Seite + Höhe addieren; Kombinationsformen später | ja (§10) |
| E9 | Lid-Schattierung: bei Korrekturen so lassen, bei der Lid-Folge den Lid-Rahmen mit dem Oberlid drehen | ja (§11) |

**Next step:** slice 1 (Core) in a fresh session (§19), with the review of record first (§14 row 1; Manu has not waived
it).

## 19. Handoff — slice 1 (Core), after the decisions of 2026-12-13

Decided: E1–E9 as recommended (Manu 2026-12-13: „OK, wie 1-9 wie empfohlen“). **Ordered** (Manu 2026-12-13: „Slice 1 in
neuer Session bauen“). Size L (a `src/core` change,
CORE_V1_FREEZE §7). Baseline: the commit that records the decisions. **Read first:** §4, §5, §6, §9.2 here; AD-045 §14.5
and §15 (the precedent: `MorphDriver`, format 22, the serializer gate R6); CORE_V1_FREEZE §7 / §7.1 (the AD-043 / AD-045
entries); `src/core/mesh.py:116-200` (`DRIVER_KINDS`, `MorphDriver`, `PointLayerInfo`), `src/core/rig.py:188-260`
(`LidControl`, its `_KEYS`, `to_dict` / `from_dict`), `src/core/serialization.py:190-330` (the version cascade, the
`"driver"` gate, the read list).

### 19.1 Scope (data only — no evaluation, no panel, no app behaviour)

1. `DRIVER_KINDS` += `("gaze_temporal", "gaze_nasal", "gaze_up", "gaze_down")` (E2; names `PROVISIONAL`). `bone` = the
   eye bone; the mesh does not check the rig (a dead source loads). The meaning (side `/ 45°`, height `/ 35°`, temporal =
   away from the eyes' mid point) is the app's, but it is named in the CORE_V1_FREEZE entry as the kinds' file meaning
   (E3: a change would be new kinds).
2. `LidControl.upper_follow`, `lower_follow`: `(up, down)` floats, each finite and in `[0, 1]`, `-0.0` normalized, default
   `(0.0, 0.0)`; a follow on a side without a lid bone is refused (as `*_closed`); the file form writes the key only when
   non-zero, so every existing control's text is unchanged. Rig updates stay `dataclasses.replace` (AD-043 condition A).
3. **Format 23** (`GAZE_FORMAT_VERSION`, `PROVISIONAL` name — unless another AD has taken 23 first, then the next free
   number): written at the top of the cascade only when some driver has a gaze kind or some lid control has a non-zero
   follow; reads 2–23. Refused (the file is invalid, input untouched): a gaze kind in a layer entry of a file below 23,
   a follow key in a lid control of a file below 23, every malformed value.
4. CORE_V1_FREEZE §7.1 entry and the „Revidiert“ line; this AD's implementation note §20; the index row; ATELIER R5.

### 19.2 To settle in the review of record (before building)

- **One version for both, or two:** recommended one (23) — both are AD-048's data, decided together (E4).
- **The follow's shape:** a pair per lid (recommended, mirrors `upper` / `lower`) or four flat floats; the key names in
  the file (`"upper_follow": [up, down]`).
- **The kind gate's place:** the serializer checks the kind against the file version (a v22 file with `gaze_up` is
  refused, not loaded by a newer build) — the R6 pattern; confirm the mesh's `MorphDriver` stays version-free.
- **Mirror:** the Core copies both unchanged (AD-045 §14.5 R3, §4.3 here); AD-043's „Rechts aus Links“ copies the
  follow values with the closed rotation (app, slice 3) — confirm that nothing in the Core must flip.

### 19.3 Definition of Done

- Contract tests (`tests/test_morph_driver.py` extended, `tests/test_lid_control_format.py` extended or a new
  `tests/test_gaze_format.py`): the new kinds (construction, equality, file form); follow values (range, NaN / inf,
  `-0.0`, a follow without its lid bone refused, default text unchanged); v23 round trip on the JSON text; files without
  gaze data written exactly as before (the Gollum rigging scene byte-identical); 2–23 read, 24 refused; a gaze kind / a
  follow below 23 refused with the input untouched; a dead eye bone loads; Undo / Redo of a gaze link exact (the existing
  `layer_meta` record) and of a follow change (the rig command's Undo).
- The pins of „23 is the first unknown version“ moved to 24 (§6 item 5 lists the files).
- Targeted tests, then `tests/` fully (a `src/core` change, AGENTS.md §8a); skipped reported as skipped.

### 19.4 Not in slice 1

Per-eye angles, the gaze gate (E6), `6` parking the gaze, the hold, the panels (slice 2); the follow channel, the lid
frame, the „Lider“ sliders (slice 3); any key.

### 19.5 Review of record — slice 1 (2026-12-13, before building)

Verified at `8b8dbcd` [V] (`main` at `f96e6ef` holds the same code; no file in `src/` or `tests/` names a format 23, the
UV audit's phases have not taken a number). Each point of §19.2 with a finding and a recommendation; R5–R6 are what the
reading surfaced beyond §19.2. **Every recommendation agrees with §19** — so built directly (ordered).

**R1 — One version for both.** `scene_to_dict` (`serialization.py:236-273`) picks one number from a cascade, highest
first; the driver gate (`_check_drivers_allowed`) and the rig gates (`"lid_controls"` / `"jaw_controls"`, `:338-341`) are
each a check against one constant. Two numbers would need two new cascade rows for data decided together (E4) and give
nothing a reader could use: a build that knows one half and not the other does not exist. **Recommendation: one, 23
(`GAZE_FORMAT_VERSION`)**, written when a driver has a gaze kind **or** a lid control a non-zero follow.

**R2 — The follow's shape.** `LidControl` names its sides as pairs of fields (`upper` / `upper_closed`, `lower` /
`lower_closed`, `rig.py:188-260`); a pair `(up, down)` per side keeps that rhythm and keeps the side's data in one field,
so `without_side` clears one more field, not two. Four flat floats would double every side-indexed lookup. As the new
fields are last with a default, every positional `LidControl(eye, upper, lower, upper_closed, lower_closed)` stays valid
(`lid_controls.py:329`, `:427`). **Recommendation: a pair, `upper_follow` / `lower_follow`, file keys `"upper_follow":
[up, down]` / `"lower_follow": [up, down]` after the closed rotations**, written only when non-zero (so `(0.0, 0.0)` and
the key's absence are one spelling — a written `[0, 0]` is refused, as a written null is today and as `JawControl`
refuses a written zero slide).

**R3 — The kind gate's place.** `MorphDriver` and `_parse_point_layers` carry no version (`mesh.py:131-170`); the only
version knowledge is the serializer's. The existing gate looks for the `"driver"` key only; it must now also look **into**
it: a layer entry whose `"driver"` is a dict with a gaze `"kind"` in a file below 23 refuses the file; a malformed
`"driver"` stays the mesh's to refuse. The follow keys are gated the same way, beside the `"lid_controls"` gate, on the
raw rig before `Rig.from_dict`. **Recommendation: confirm — the mesh's `MorphDriver` stays version-free** (a gaze kind
in a mesh state without a file version, e.g. the journal's snapshots, is valid).

**R4 — Mirror.** The Core has no mirror for either value: `Rig` has no bone pairing and copies `lid_controls` as values;
the object mirror copies `PointLayerInfo` unchanged (AD-045 §14.5 R3). The gaze kinds are eye-relative (§4.3) and the
follow values are scalars per lid, so a mirrored copy needs no flip of the value at all — only the bone changes, which is
the app's (a later „Target L → R“; AD-043's „Rechts aus Links“). **Recommendation: confirm — nothing in the Core
flips.** Two app functions build a `LidControl` positionally and would drop a follow (slice 3's work, named so it is not
missed): `lid_controls.assigned` (a re-assigned lid bone keeps its closed rotation only when the same bone keeps the same
side — the follow should take the same rule) and `lid_controls.mirrored_control` („Rechts aus Links“ should copy the
follow values unchanged, §4.3). Until slice 3 nothing in the app writes a follow; a follow reaches the app only through
a written file.

**R5 — The app reads a gaze kind as a lower lid (to guard in slice 1).** `mirai.morph_drivers` dispatches „jaw, else
lid“: `dead_reason` / `source_fraction` take any non-jaw kind for a lid kind (`morph_drivers.py:62-80` — a gaze target
would be driven by the **lower lid's** fraction), and `source_label` looks the kind up in `_LID_WORDS` (a `KeyError` in
the morph panel). A v23 file with a gaze link — written by a test, by hand, or by slice 2's build and opened again — would
then mis-drive or break the panel. §19.1 item 1 says „a dead source loads“: **recommendation — in this slice, the guard
only, no evaluation:** a gaze kind is a dead source with the reason „Blick wird noch nicht ausgewertet“ (weight 0), and
`source_label` names it („Blick Schläfe L“, §4.1). Precedent: AD-045 §14.5 R5 (a one-line app fix in the Core slice so
the Core's promise holds). Slice 2 replaces the reason with the per-eye evaluation.

**R6 — `without_side` must clear the follow.** `LidControl.without_side` (`rig.py:222`) clears a side's bone and closed
rotation when its bone is deleted (`Rig.without_bone`); with the new rule „a follow on a side without a lid bone is
refused“ it would raise on a control with a follow — so it clears that side's follow as well (a bone delete stays one rig
value, its Undo restores all three).

**Decision needed:** none — R1–R4 are §19.2 as recommended in §19.1, R5 and R6 keep §19.1's promises.

## 20. Implementation note — slice 1 (Core), built 2026-12-13

Ordered by Manu 2026-12-13 („Slice 1 in neuer Session bauen“), built after the review of record §19.5 (no deviation from
§19, so no stop). Baseline `8b8dbcd`. CORE_V1_FREEZE §7.1 entry 2026-12-13.

### 20.1 What was built

- **`core.mesh.GAZE_DRIVER_KINDS`** `("gaze_temporal", "gaze_nasal", "gaze_up", "gaze_down")`, appended to
  `DRIVER_KINDS` (exported from `core`). `MorphDriver` unchanged otherwise and version-free; `bone` = the eye bone.
- **`LidControl.upper_follow` / `lower_follow`** (`core.rig`): `(up, down)`, each finite in [0, 1], floats, `-0.0`
  normalized, default `NO_FOLLOW = (0.0, 0.0)`; the last fields (positional calls unchanged); a non-zero follow needs its
  lid bone; `without_side` clears it with the bone and the closed rotation (R6). File form: `"upper_follow": [up, down]`
  / `"lower_follow"` after the closed rotations, only when non-zero; a written `[0, 0]` / `null` is refused (one
  spelling of „no follow“).
- **Format 23** (`GAZE_FORMAT_VERSION`, name `PROVISIONAL`): written at the top of the cascade only when a driver has a
  gaze kind or a lid control a follow; reads 2–23. Gates in the serializer (R3): a gaze kind inside a `"driver"` below
  23 (version 1 included) and a follow key in a lid control below 23 refuse the file before anything is parsed; the
  shape is the mesh's / `LidControl`'s to refuse.
- **App guard** (R5, `mirai.morph_drivers`): a gaze kind is a dead source, „Blick wird noch nicht ausgewertet“, weight
  0 %; `source_label` names it „Blick Schläfe L“ / „Blick Nase L“ / „Blick hoch L“ / „Blick runter L“ (§4.1). No other
  app code changed: no panel row offers a gaze source yet (`source_options` lists jaw and lids only), nothing writes a
  follow.

### 20.2 Tests

`tests/test_gaze_format.py` (new, 98 cases; the list is in the CORE_V1_FREEZE entry). The eleven pins of „23 is the first
unknown version“ moved to 24 (§6 item 5; `test_goz_format.py` holds none); `test_morph_driver.py`'s kinds assertion
checks the first three. Targeted: 638 passed (the format files, the drivers, `test_goz_format.py`). Full `tests/`: §20.4.

### 20.3 Open for the next slices (named by the review, not built)

- **Slice 2:** replace the dead-source guard by the per-eye evaluation (§3, §4.2), the „Folgt:“ options, the gaze gate (E6).
- **Slice 3:** `lid_controls.assigned` and `lid_controls.mirrored_control` build a `LidControl` positionally and drop a
  follow today — re-assigning the same bone to the same side should keep it, „Rechts aus Links“ should copy it unchanged
  (§19.5 R4). Until slice 3 a follow exists only in a written file.

### 20.4 Full run

`xvfb-run -a python -m pytest tests -q -rs` with pyglet installed: **9693 passed, 9 skipped, 66 subtests passed**
(35 min). The 9 skips are by design or environment: 8 parametrized „no variant“ cases (`test_symmetric_removal.py`,
`test_application_symmetric_tools.py` — Vertex Dissolve has no such variant) and `test_gl_video_reference.py` (no libmpv
in the container, AD-047 §4). A first run without pyglet in the container (8898 passed, 69 skipped — the pyglet tests)
was repeated after `pip install -r requirements-dev.txt`; `tests/test_gl_*.py` alone: 537 passed, 1 skipped (libmpv).

## 21. Review before building — slice 2 (app, part A), 2026-12-13

Ordered by Manu 2026-12-13 („Slice 2 in neuer Session starten“). Verified at `9030fbf` [V]; each point a finding and a
recommendation. **Every recommendation agrees with §3, §4, §5, §7, §8, §13 and §14 row 2 — so built directly.**

**R1 — Where the per-eye angle is computed.** `ObjectController._gaze_pose` (`objects.py:435-457`) is the one place
that knows, per driven eye bone, the head-carried eye (`user.get(parent)`, the user pose's parent transform), the target
and the frame; `bone_links.gaze_channel` (`bone_links.py:160-180`) builds the carried eye as
`Placed(obj, follow(transform, pivot, parent_skin))` and turns it by `eye_gaze.swing(rest_forward, direction, 50°)`.
**Recommendation (§3.2 as written):** a pure `eye_gaze.eye_angles(carried_eye, target, temporal_sign)` with the same
`swing`, called in `_gaze_pose` for each driven bone with the same carried eye and target; the temporal sign per eye is
`sign((c_e − C)·right)` of the frame `_gaze_pose` already computes (`gaze_frame(user)`), the basis per eye is its own
head-carried `f`, `u` and `t = ±(u × f)`. The result (`{eye BoneId: (side°, height°)}`) is kept beside `gaze_driven`
(empty while the gaze drives no bone: every angle 0).

**R2 — The source in `DriverInputs`.** `DriverInputs(rig, lids, jaw)` (`morph_drivers.py:45-51`), filled by the app
wiring (`application.py:721`). **Recommendation:** a third field `gaze` (a frozen value: the eye bones a drawn eye is
linked to, whether there are two gaze eyes, the angles of R1); `source_fraction` = `max(±side, 0) / 45°` or
`max(±height, 0) / 35°` clamped to 1 (§4.1, §5; the constants in `morph_drivers`, not `PAD_DEGREES`). Dead reasons
(§4.2, §15): „Knochen fehlt“ (as today), „kein Auge am Knochen“ (no drawn eye follows that bone — the gaze cannot turn
it; the same class as AD-045's „Lider nicht eingerichtet“), „zweites Auge fehlt“ (Schläfe / Nase with fewer than two gaze
eyes). The placeholder „Blick wird noch nicht ausgewertet“ (§20.1) goes. „Folgt:“ lists per linked eye bone „Blick
Schläfe / Nase / hoch / runter L / R“ after the lids, Schläfe / Nase only with two eyes (as the lid options list only a
lid side that has a bone).

**R3 — The gate E6 and S5.** Today nothing counts the gaze as a pose: `SkeletonController.posed()`
(`skeleton.py:880-883`) = user pose or lid / jaw channels, and every lock reads it — S5 (`posed_text`), the placement
refusal, the HUD, `Application.posed`; the skin stage and the morph view's pose context (`MorphController.pose_context`)
read the **shown** pose, which has the eye channels as soon as `_gaze_pose` drives the bones. **Recommendation:** one
predicate `ObjectController.gaze_poses()` — mode „target“ with a point, and a live gaze follower in the scene (a target
with a gaze kind whose source is not dead) — added to `_gaze_pose`'s gate and to `SkeletonController.posed()` (wired
like `pose_filter`). Nothing else changes: every consumer then reads „posed“ as §8.2 Z says. In slice 2 a „follower“ is a
gaze-driven target only; the lid follow joins the same predicate in slice 3 (its channel does not exist yet — counting it
now would lock modelling with nothing visible). **Staleness:** the predicate changes without a shown-pose step when a
link is set, undone or loaded or an eye is linked; `update_driven` therefore re-derives the shown pose first whenever the
predicate differs from the one the shown pose was built with (one extra pass, then consistent).

**R4 — `6` parks the gaze.** `toggle_rest` (`skeleton.py:1338-1366`) moves pose, lid and jaw values to rest together and
back. **Recommendation (§8.2, AD-043 §5.2):** while `gaze_poses()`, the gaze also goes to „Ruhe“ (the point kept) and
comes back to the same point with the pose, only if the mode is still „Ruhe“ then; view state, no Undo step, like the lid
values. Without a follower `6` leaves the gaze alone (a scene without followers behaves as today). The S5 refusal and
`6`'s status name it („Blick in Ruhe: 6“, §13). No key changes.

**R5 — Order (E5).** `shown_pose` = user → gaze (eye bones; R1's angles computed here) → lid sliders → jaw
(`objects.py:423-433`); `_on_pose_shown` → `update_driven` → `follow_pose` → `sync_views` (`application.py:1203-1209`);
the surface chain morph → skin → SubD. Animation keeps `ORDER = (jaw, lid, morph, gaze)`; each apply re-derives the
shown pose, so the frame's driven weights are a function of its final control values. **Confirm — no reordering;**
slice 2's test checks stepping = scrubbing bit-exact.

**R6 — Holding the surface (C1).** Playback: `AnimationController._apply_hold` already holds the morph stage of
`driven_objects()` (live driven targets) while a posing track runs, and a gaze track is posing with any rig
(`GazeKind.posing`) — gaze kinds join by the liveness check, nothing to add. Interactive (pad drag, a camera gaze in a
pose): **new, as §7.3** — the morph provider gets a second hold set `gaze_held` (separate from the animation's `held`,
so neither releases the other), set by `update_driven` to the objects with a live gaze-driven target while the gaze
drives bones, empty otherwise (`6`, „Ruhe“, camera / mouse without a pose).

**R7 — Camera / mouse (F-9).** In a pose from another source `sync_gaze` calls `refresh_pose` → `update_driven`; at rest
no bone is driven, the angles are 0. **Confirm (§7.1's gap is closed by E6);** tested.

**R8 — Panel texts.** The gaze mode „target“ is labelled „Fester Punkt“ in the eye panel (`eye_model.GAZE_LABELS`), not
„Ziel“. **Recommendation:** the hint uses the visible label: „Fester Punkt = Pose (6 = Ruhe)“ (a `PROVISIONAL` text, not
a decision). Morph tooltip „‚…‘ folgt Blick Schläfe L (86 %, 38,5° von 45°)“; the pose label of an open view names
„Blick“ while the gaze drives the eye bones.

**Decision needed:** none.

## 22. Implementation note — slice 2 (app, part A), built 2026-12-13

Ordered by Manu 2026-12-13 („Slice 2 in neuer Session starten“), built after §21 (no deviation, so no stop). Baseline
`9030fbf`. No Core change, no format change (23), no key, `config/keymap.json` untouched; no lid follow (slice 3).

### 22.1 What was built

| Part | Where | What |
|---|---|---|
| Per-eye angle (§3.2) | `eye_gaze.eye_angles`, `eye_gaze.temporal_sign` (pure); called in `ObjectController._gaze_pose` | for each driven eye bone the same head-carried eye, target and clamped `swing` as `bone_links.gaze_channel`; side in the eye's own head-carried frame (+ = temple: away from the eyes' mid point), height (+ = up); kept as `gaze_angles` beside `gaze_driven`, empty while the gaze drives no bone |
| Source (§4, §5) | `morph_drivers.GazeAngles`, `DriverInputs.gaze`, `source_fraction`, `gaze_degrees`, `gaze_full_scale`, `GAZE_SIDE_FULL = 45`, `GAZE_HEIGHT_FULL = 35` | `max(±side, 0) / 45°`, `max(±height, 0) / 35°`, clamped to 1; the placeholder „Blick wird noch nicht ausgewertet“ is gone |
| Dead sources | `morph_drivers.dead_reason(driver, rig, gaze)` | „Knochen fehlt“, „kein Auge am Knochen“ (no drawn eye follows the bone), „zweites Auge fehlt“ (Schläfe / Nase with fewer than two gaze eyes) |
| „Folgt:“ options (§13) | `source_options(rig, gaze)`, `Application.morph_driver_options` | after the lids, per linked eye bone (L before R) „Blick Schläfe / Nase / hoch / runter“; Schläfe / Nase only with two eyes |
| E6 gate (§8.2 Z) | `ObjectController.gaze_poses` / `gaze_followers` / `gaze_source`; `SkeletonController.gaze_posed` (wired) | mode „target“ with a point **and** a live gaze follower → `_gaze_pose` drives the eye bones and `SkeletonController.posed()` is true, so S5, the placement refusal, the HUD and `Application.posed` lock as in any pose; camera / mouse never on their own |
| Stale gate (§21 R3) | `MorphController.update_driven` (`gaze_gate_stale`, `reshow_pose`) | a link change, Undo / Redo or a load that flips the gate re-derives the shown pose first |
| `6` (§8.2, AD-043 §5.2) | `SkeletonController.toggle_rest` (`last_gaze`) | a posing gaze goes to „Ruhe“ (point kept) with pose, lids and jaw, and comes back to the same point — only if still „Ruhe“; status „Rest pose, Blick in Ruhe“ |
| S5 text (§13) | `SkeletonController.posed_text` | „Loop Insert: the mesh is posed (6 = rest pose) - Blick in Ruhe: 6“ while the gaze poses |
| Hold (§7.3) | `MorphSurfaceProvider.gaze_held` / `set_gaze_hold`, set in `update_driven` | the objects with a live gaze-driven target keep their mix at 0 % while the gaze drives the eye bones; separate from the animation's `held`; playback needs nothing new (gaze kinds join `driven_objects` by liveness) |
| Pose label | `SkeletonController.pose_label` | „Blick“ while the gaze poses (the open view's texts: „… in der Pose (Blick)“) |
| Morph panel (§13) | `MorphController.follows_text` | the tooltip „‚…‘ folgt Blick Schläfe L (86 %, 38,5° von 45°)“; slider „folgt 86 %“ (as AD-045) |
| Eye panel (§13) | `gui/eye_model.py` (`gaze_followers`, `gaze_posed`, `followers_text`, `pose_text`), `gui/eye_panel.py` | under the pad: „1 Korrektur folgt dem Blick“ and „Fester Punkt = Pose (6 = Ruhe)“ (orange while the gaze poses; grey otherwise) |
| Probe (§7.4) | `experiments/drag_cost/probe_morph_gl.py --only-gaze` | rows `gaze pad`, `gaze pad entry`, `gaze camera`, `clock gaze`, `gaze weight 87.5k`, `... no hold` |

### 22.2 Decisions taken in the build (`PROVISIONAL`, Manu may overturn in the Praxistest)

- **The hint names the visible mode label** „Fester Punkt“ (the eye panel's name for `target`), not „Ziel“ (§21 R8).
- **A follower in slice 2 is a live gaze-driven target**; the lid follow joins the same predicate in slice 3 (§21 R3).
- **„Folgt:“ offers Schläfe / Nase only with two gaze eyes** (*superseded by §25: only for an eye with a known side*) (a dead option is not offered, as for lids without a bone).

### 22.3 Tests

- `tests/test_gaze_correctives.py` (21, Gollum rigging scene, headless): per-eye angle = the angle the eye bone shows
  (an independent oracle from the drawn eyes, ≤ 1e-12°) at five pad points, 0 at „Ruhe“, §3.3's 36.9° nasal / 22.9°
  temporal; the four kinds per eye with temple / nose per side, mirrored; 45° / 35° and the clamp; vergence (focus 3 vs
  300 = §3.3's 31.9° / 4.1°); „Ruhe“ → 0 %; camera / mouse never pose, S5 silent; a camera orbit inside a lid pose drives
  temple and nose per frame (F-9); E6: pad + link = pose, S5 text, `6` parks and restores the same point, a mode chosen
  while parked wins, `6` without a follower leaves the gaze; Undo / Redo of the link flips the pose (stale gate); dead
  sources and the options; a keyed gaze stepped = random scrubbing = a fresh app (weights, mix, angles bit-exact);
  playing it builds no surface `RenderMesh`; a pad sweep through 0 % builds none (head as edit object and as entry);
  the scenario (link → far temple 100 % → Tab, the view in the pose „(Blick)“ → W stroke → Tab: 100 % = the shaped
  view ≤ 1e-12; pad 0 → 0 %, the rest picture except the 89 points weighted to the left eye bone, the whole picture
  = the definition, `6` = the rest picture bit for bit; pad edge 86 % = the definition); save → reload with a keyed gaze
  (same weights and picture); the panel models. **Mutation checks:** pad angles instead of per-eye angles and a world
  sign instead of temple / nose fail the oracle; without the E6 gate the pad drives 0 % and nothing locks; without the
  hold the entry sweep rebuilds.
- `tests/test_gui_morph_follow_window.py` (+1, `xvfb-run`): „Blick Schläfe L“ in the combo links the target; the eye
  panel draws the gaze lines.
- Changed pins: `test_morph_follows.py` (the „Folgt:“ list now ends with the eight gaze options of the scene's two
  eyes), `test_gaze_format.py` (the app guard reads „kein Auge am Knochen“ without gaze inputs).

### 22.4 Measurement (§7.4) — container, not the reference PC

`xvfb-run -a python experiments/drag_cost/probe_morph_gl.py --only-gaze --steps 120 --reps 3` (llvmpipe, 4 cores; the
draw is software rasterisation): see `experiments/drag_cost/RESULTS_GAZE_CONTAINER_2026-12-13.md`. **Every gaze row
`rebuilt 0`**; without the hold the 87.5k stand-in rebuilds at every crossing (≈ 1.1–1.7 s each). The 16.7 ms / 41.7 ms
bars are the reference PC's to decide (the container's step + draw is dominated by llvmpipe's draw). The file holds the
slice-3 session's run of all rows; slice 2's own run on an idle container gave the same `rebuilt` counts (ticks p50: pad
2.2 ms, camera 3.2 ms, clock 5.6 ms on the Gollum scene, 87.5k stand-in 10.5 ms). **Open for the reference PC:** the
same command; the rows decide the bars.

**Full run** (`xvfb-run -a python -m pytest tests -q`, on slice 2 before slice 3 landed): **9715 passed, 9 skipped, 0 failed** (50 min).
Skips: 2 by design (`test_application_symmetric_tools.py:927`, „vertex Dissolve has no no-cleanup variant“), 1 libmpv
missing (`test_gl_video_reference.py`, AD-047 §4); the other 6 are not itemised (the combined run had no `-rs`) — the GL
tests in their own process (`xvfb-run -a python -m pytest tests/test_gl_*.py tests/test_video*.py tests/test_goz*.py -q
-rs`): 662 passed, 1 skipped (libmpv), so the combined run's remaining skips are the GL tests that skip once another
module switched pyglet to headless (CLAUDE.md). The cleanup of `follows_text` after the run started (same output) was
re-checked with the targeted suites (131 passed).

### 22.5 Findings (no decision changed)

- **The scene weights 89 head points to `Bone_Auge_Links`** (up to 0.27; `Bone_Auge_Rechts` none). AD-043 §9 assumes eye
  bones carry no head weight. In every gaze pose those points ride the turned eye bone (already true in a lid / jaw pose
  today); with E6 the pad alone now shows it — also straight ahead, since the eyes converge 7.5° at focus 25. The
  Praxistest asks Manu whether they are meant (step 3).
- **§10's „less than 100 % on each axis at the pad's corner“ holds for the side only:** at (−45°, 35°) the left eye's
  temple reads 83 %, its height 100 % (35° fit inside the 50° swing).
- **The hold is redundant for a bound edit object** (`keep_edit_surface` already keeps its mix while the skin stage
  reads it); it is what keeps an *entry* object's mix (tested both ways).

### 22.6 Next

Manu's Praxistest (below, steps 1–8 and 10). Then slice 3 (part B: lid follow, the lid frame, the „Lider“ sliders;
§14 row 3, §20.3 for `lid_controls.assigned` / `mirrored_control`).

### 22.7 Praxistest für Manu — Scheibe 2 (Deutsch, ca. 15 Minuten)

Aus dem Plan unten die Schritte 1–8 und 10 (Schritt 9 ist Scheibe 3). `python src/main.py`,
`scenes/Gollum_Head_09_rigging_02.mirai.json` laden (vorher eine Kopie speichern). Die Augen sind in dieser Szene schon
mit ihren Augenknochen verbunden. Im Augen-Panel heißt der Blick-Modus „Ziel“ **„Fester Punkt“** — das Pad stellt ihn ein.

1. **Ohne Folger wie heute:** Augen-Panel → Blick „Kamera“, um den Kopf kreisen → nur die Augäpfel drehen; `1`, ein paar
   Punkte am Kopf verschieben → geht.
2. **Target anlegen:** Morph-Panel → „+ Neues Ziel“, umbenennen in „Blick Schläfe L“; darunter „Folgt:“ → „Blick Schläfe
   L“. Der Regler wird grau. Im Augen-Panel unter dem Pad steht „1 Korrektur folgt dem Blick“ und grau „Fester Punkt =
   Pose (6 = Ruhe)“.
3. **Pad zur Schläfe:** im Blick-Pad ganz nach links ziehen (das linke Auge sitzt in dieser Szene links im Bild und
   schaut dann zur Schläfe). Der Regler zeigt „folgt 86 %“, der Tooltip „… 38,5° von 45°“; die Pad-Zeile wird orange.
   `W` am Kopf in `1` → abgelehnt mit „… Blick in Ruhe: 6“. **Bitte prüfen:** In dieser Szene hängen 89 Kopf-Punkte am
   linken Augenknochen (Gewicht bis 0,27; rechts keine). Sobald der Blick eine Pose ist, wandern sie mit dem Auge mit —
   auch bei „geradeaus“, weil die Augen bei Fokus 25 leicht schielen. Sind diese Gewichte gewollt?
4. **Formen:** Tab → die Ansicht daneben zeigt den Kopf mit dem Auge zur Schläfe (Status: „… in der Pose (Blick)“).
   Lid-Bogen über der Hornhaut, Haut am Augenwinkel formen. Tab zurück. Für genau 100 % beim Formen: im Pad über den Rand
   hinaus ziehen geht nicht — die 86 % am Rand sind der echte Winkel dieses Auges (§3.3).
5. **Pad bewegen:** langsam zur Mitte und nach rechts → die Korrektur geht weg, ab etwa der Mitte 0 %. Eye Lab → „Blick:
   Fokus-Abstand“ klein (3) → die Augen schielen stark; mit einem zweiten Target „Blick Nase L“ sieht man es schon bei
   „geradeaus“ wirken.
6. **Höhe:** ein weiteres Target „Blick runter L“, „Folgt: Blick runter L“, Pad nach unten, formen. Schräg nach
   unten-außen → beide wirken zusammen. Sieht die Ecke brauchbar aus?
7. **`6`:** Ruhe → Blick auf „Eigene Drehung“, Korrekturen weg, Verschieben geht wieder; `6` → Blick genau wieder auf
   demselben Punkt, Korrekturen wieder da.
8. **Animieren:** Zeitleiste: Blick bei Bild 1 geradeaus, bei 24 nach links (Schläfe) keyen (Raute links vom Pad),
   abspielen → die Korrektur läuft mit, flüssig?
9. **Speichern, neu laden** → „Folgt“ steht noch; Bild 24 anfahren → gleiches Bild wie vor dem Speichern. (Die
   Blick-Einstellung selbst wird nicht gespeichert; ohne Keys steht der Blick nach dem Laden in Ruhe.)
10. **Antwort:** „Blick-Korrekturen passen“ oder was stört — besonders: stimmt Schläfe / Nase je Auge; reichen 45° / 35°
    als 100 %; stört die Sperre bei „Fester Punkt“; sollen die 89 Punkte am linken Augenknochen bleiben?


## 23. Review before building — slice 3 (app, part B), 2026-12-13

Ordered by Manu 2026-12-13 („Slice 3 in neuer Session starten“). Verified at `9caf79a` [V]; each point a finding and a
recommendation. Manu's Praxistest of slice 2 (§22.7) is still open — nothing of §22.2 is treated as final here.
**Every recommendation agrees with §7.1, §9.2, §11, §13, §14 row 3 and §19.5 R4 — so built directly.**

**R1 — Where the follow channel sits in `shown_pose`.** `ObjectController.shown_pose` (`objects.py:429-439`) is user →
`_gaze_pose` (eye bones, and since slice 2 `gaze_angles` per driven eye bone) → `lid_controls.shown_pose(…, sliders)` →
jaw. The follow needs the per-eye height, which exists only after `_gaze_pose`, and must sit under the slider.
**Recommendation (§7.1, AD-043 §8.2):** a pure `lid_controls.follow_channels(rig, controls, values, heights, axes)`
called in `shown_pose` right after `_gaze_pose`, composed with the same `compose` as the sliders:
`lid_controls.shown_pose(lid_controls.shown_pose(gazed, follow), sliders)` = `L_slider ∘ L_follow ∘ L_user` per lid bone.
No follow → `{}` → `shown_pose` hands the pose back unchanged (follow 0 = bit-exact today, §14 row 3).

**R2 — „Blink wins“ exactly.** Per lid `angle = k·height·(1 − max(f, 0))` with `f` that lid's slider fraction
(`LidValues.fractions`, the clamped integer sum divided once, so 100 % is exactly 1.0). At `f = 1` the factor is exactly
0, the lid gets **no** follow channel (as `lid_rotation` gives none at `f = 0`), and `compose(closed, user)` is the
slider's own result — the captured closed pose bit for bit, whatever the gaze. Both lids at `f = 1` are at their closed
rotations, so they cannot cross. `f < 0` (wider open) follows fully. **Confirm (§9.2).** Named: `f` is the slider
fraction even when the lid has no closed rotation (the rule as written; such a lid does not move with the blink, so its
follow fades without a visible blink).

**R3 — Which height per eye.** Slice 2 keeps `gaze_angles = {eye BoneId: (side°, height°)}` from `eye_gaze.eye_angles`
(the same clamped `swing` as `gaze_channel`; equal to the angle the eye bone shows within 1e-12°, `test_gaze_correctives`).
**Recommendation (§3.2, §9.2):** the follow reads `height` of the control's eye bone from there; an eye bone the gaze
does not drive (no entry — „Ruhe“, not posed, no linked eye) gets no follow. `k = up` for `height > 0`, `down` for
`height < 0`.

**R4 — Axis and pivot.** §9.2: about the eye's head-carried horizontal axis through the eye centre „(= the lid bone's
head, AD-043 §3.4)“, expressed in the lid bone's rest frame like `lid_rotation`. **Recommendation:** the axis
`a = f × u` of the linked eye's own rest frame (the frame `eye_angles` measures `height` in; positive angle turns `f`
toward `u`, so a positive height lifts the lid), turned into the lid bone's rest frame (`R_bᵀ·a`); the channel a pure
rotation `R(R_bᵀ·a, angle)` — about the lid bone's head, the pivot the blink uses, so blink and follow share one point.
Carried by the lid bone's parent, it equals the head-carried axis when the lid bones hang on the eye bone's parent
(Manu's method; in `Gollum_Head_09_rigging_02` all six eye / lid bones are children of bone 0). **Finding (no decision
changes):** in that scene the lid and eye bones' heads coincide exactly, but the eye **objects'** centres sit 0.0156
units (0.16 eye radii) nasal of them (x ±0.152 vs ±0.168) — the lids turn about the bone head as they do for the blink;
named for the Praxistest.

**R5 — The lid frame of the eye shading (E9).** The eye pass reads only the rotation from the drawn frame to the lid
frame (`eye_pass.rest_rotation` = `inverse(rest)·model`, 3×3; AD-036 F-7), and `ObjectController.lid_transform` gives the
head-carried placement (`objects.py:408-413`). **Recommendation (§11):** `lid_transform` turns that placement by the
upper lid's follow **as composed** (after the fade of R2) carried into the world by the lid bone's parent — the same turn
the upper lid's margin makes, so the straight shadow edge stays on it; the lower margin moves with it (§11's
approximation). No upper follow → the placement as today (bit-exact). The slider turn stays out of the frame (F-13, as
today).

**R6 — The gate (E6) and the follower count.** `gaze_followers()` counts live gaze-driven targets (§21 R3: „the lid
follow joins in slice 3“). **Recommendation:** a lid with a non-zero follow whose control's eye bone a drawn eye follows
is a follower too — so the pad alone poses, S5 locks and `6` parks the gaze (§9.2 „no new lock beyond E6“), and
camera / mouse never on their own. The eye panel's hint names both („1 Korrektur, 1 Lid folgen dem Blick“,
`PROVISIONAL`). In a pose from another source a camera / mouse gaze drives the follow per frame, as it drives the
correctives (F-9, `sync_gaze` → `refresh_pose`).

**R7 — Sliders and Undo.** **Recommendation (§13):** under „Lider“ → „Einrichten“, per assigned lid two sliders
„folgt hoch“ / „folgt runter“ (0–100 %, default 0; rig data beside the captured angles, not view-state sliders). Drag =
preview (view state `lid_follow_preview`, like the jaw's „Gleit-Verlauf“ preview, AD-044), release = one `RigCommand`
(`set_lid_follow`), a release without a change = no step. The preview is read by the follow channel, the lid frame and
the follower count, so the pose and the gate follow the drag live; a rig change ends it.

**R8 — `assigned` / `mirrored_control` (§19.5 R4, §20.3).** Both build `LidControl` positionally and drop the follow.
**Recommendation:** `assigned` keeps a side's follow by the closed rotation's rule (same bone, same side); otherwise the
side's follow is dropped. `mirrored_control` copies both follows unchanged (§4.3: scalars per lid, mirror-invariant).

**R9 — Order, cost, hold.** The follow is rig data, not animated, and moves only lid bones (the skin stage, lazy per draw,
F-11); no morph driver reads it (the lid kinds read the slider fraction, AD-045 §16.2). **Confirm — no new hold, no
reordering;** the probe row `clock gaze follow` (§7.4) measures it.

**R10 — Save / load.** The data and format 23 exist since slice 1 (written only with a non-zero follow). **Confirm —
nothing to add;** tested through the app.

**Decision needed:** none.

## 24. Implementation note — slice 3 (app, part B), built 2026-12-13

Ordered by Manu 2026-12-13 („Slice 3 in neuer Session starten“), built after §23 (no deviation, so no stop). Baseline
`9caf79a`. No Core change (the data since slice 1), no format change (23), no key, `config/keymap.json` untouched.

### 24.1 What was built

| Part | Where | What |
|---|---|---|
| Follow channel (§9.2, §23 R1–R4) | `lid_controls.follow_angle`, `follow_channels`; `eye_gaze.lift_axis`; `ObjectController._follow_channels` in `shown_pose` | per lid with a non-zero follow whose eye bone the gaze drives: `R(R_bᵀ·(f × u), k·height·(1 − max(f, 0)))`, a pure rotation about the lid bone's head; composed between the gaze and the sliders (`L_slider ∘ L_follow ∘ L_user`); kept as `lid_follow` |
| Blink wins (§23 R2) | `follow_angle` | the factor is exactly 0 at `f = 1`: no channel, the slider's closed pose bit for bit |
| Lid frame (§11, E9, §23 R5) | `lid_controls.follow_turn`, `ObjectController.lid_transform` | the head-carried placement turned by the upper lid's follow as composed (`P ∘ B ∘ F ∘ B⁻¹ ∘ P⁻¹`); unchanged without an upper follow |
| Gate (E6, §23 R6) | `ObjectController.gaze_lid_followers`, `gaze_poses` | a following lid of a gazing eye is a follower: „Fester Punkt“ poses, S5 locks, `6` parks; camera / mouse never on their own |
| Sliders, Undo (§13, §23 R7) | `SkeletonController.set_lid_follow` / `preview_lid_follow` / `lid_follow_controls` (`lid_follow_preview`); `Application.set_lid_follow` / `preview_lid_follow` / `gaze_lid_followers`; `lid_controls.with_follow`, `follow_of`, `previewed`, `LidSide.follow` | the preview is read by the channel, the frame and the gate; the release is one `RigCommand` („Lid follow Oberlid L“); the stored value again is no step; a rig change ends the preview |
| Panel (§13) | `gui/bone_model.py` (`LidEyeRow.upper_follow` / `lower_follow`, `FOLLOW_SLIDERS`, `follow_percent`, `preview_lid_follow`, `commit_lid_follow`), `gui/bone_panel.py` (`_lid_follow_slider`) | „Lider“ → „Einrichten“, per assigned lid „Oberlid folgt hoch / runter“, „Unterlid folgt hoch / runter“ (0–100 %, default 0) |
| Eye panel | `gui/eye_model.py` (`gaze_lid_followers`, `followers_text`) | „1 Korrektur, 2 Lider folgen dem Blick“; the rule line also with lids only |
| Assign / mirror (§19.5 R4) | `lid_controls.assigned`, `mirrored_control` | the follow stays with the same bone on the same side; „Rechts aus Links“ copies it unchanged |
| Probe (§7.4) | `experiments/drag_cost/probe_morph_gl.py --only-gaze` | row `clock gaze follow` |

### 24.2 Decisions taken in the build (`PROVISIONAL`, Manu may overturn in the Praxistest)

- **The follow sliders sit under „Einrichten“** beside the captured angles (rig data, saved, Undo per release), not
  among the view-state sliders at the top of „Lider“.
- **Pivot = the lid bone's head** (as the blink; §9.2's „eye centre = the lid bone's head“). In the Gollum scene the eye
  objects' centres are 0.16 eye radii nasal of the eye / lid bones' heads (§23 R4) — the Praxistest asks whether the
  lid's travel looks right on the eyeball.
- **Eye panel text** „… Lider folgen dem Blick“ counts lids (upper and lower each), not controls.

### 24.3 Tests

- `tests/test_lid_follow.py` (21, Gollum rigging scene, headless): follow 0 = the shown pose and the lid frame of
  before, bit-exact (against the same pose with the follow step removed), and no gate; a look up / down (four pad
  points) turns each lid about its head (= the eye bone's head) by `k·|height|` (≤ 1e-9°) with the height from the drawn
  eye (slice 2's independent oracle), the axis across the eye's rest forward and up, the rest forward lifted by exactly
  `k·height`; the order `L_slider ∘ L_follow ∘ L_user` bit-exact with a hand turn and a slider; Blinzeln 100 % = both
  captured closed rotations exactly at three gaze heights, the lid bones' skin transforms equal between a down and an
  up look (no crossing), the frame back at the head-carried placement; the fade at Blinzeln 0 / 25 / 50 / 75 / 90 / 100
  / −50 %; the lid frame's turn = the upper lid's follow in the world (≤ 1e-12), a lower follow alone leaves it;
  the gate (`2 Lider folgen dem Blick`, camera / mouse no pose, S5 text, `6` parks and restores, a camera orbit in a
  lid pose drives the follow per frame); the panel model: previews without a step and with the gate live, one step per
  release with the status line, the same value no step, Undo / Redo (the stale gate re-derives the pose), a preview
  ended without a release; refusals (no control, no lower lid bone, out of range, unknown side); `assigned` keeps /
  drops, „Rechts aus Links“ copies and the right lid follows the right eye; save → reload (file version 23, the same
  controls, values and shown pose bit-exact). **Mutation check:** without the fade the blink test fails.
- `tests/test_gui_bone_panel_window.py` (+1, `xvfb-run`): dragging „Oberlid folgt runter“ previews without a History
  step (the gaze poses during the drag) and the release commits one step.

### 24.4 Measurement (§7.4) — container, not the reference PC

`experiments/drag_cost/RESULTS_GAZE_CONTAINER_2026-12-13.md` (all gaze rows, this build): `clock gaze follow` tick p50
4.00 ms / total p95 15.1 ms vs `clock gaze` 4.11 / 20.8 ms, **`rebuilt 0`** — the follow costs nothing measurable. The
bars (16.7 / 41.7 ms) remain the reference PC's to decide; a reference-PC run of `--only-gaze` is open.

### 24.5 Full run

`xvfb-run -a python -m pytest tests -q -rs` with pyglet installed (at `8aea3b4`): **9736 passed, 1 failed, 9 skipped, 66
subtests passed** (40 min). The failure was `test_layer_gate.py::test_every_mutating_method_and_menu_method_is_classified`
— the new `Application.set_lid_follow` was not in `layer_declarations.METHOD_CLASSES`; fixed in `b895e45` (both new
methods `non-mesh`), `tests/test_layer_gate.py` then 34 passed. The 9 skips are by design or environment, as in §20.4:
8 parametrized „no variant“ cases (`test_symmetric_removal.py`, `test_application_symmetric_tools.py`) and
`test_gl_video_reference.py` (no libmpv in the container, AD-047 §4).

### 24.6 Next

Manu's Praxistest of slices 2 and 3 (§22.7 and §24.7). AD-048 is then fully built; what Manu overturns there (the
`PROVISIONAL` items of §22.2 / §24.2, the 89 head points on the left eye bone, the pivot) is its own small follow-up.

### 24.7 Praxistest für Manu — Scheibe 3 (Deutsch, ca. 10 Minuten)

Am besten zusammen mit §22.7 (Scheibe 2). `python src/main.py`, `scenes/Gollum_Head_09_rigging_02.mirai.json` laden
(vorher eine Kopie speichern). Die Lider dieser Szene müssen eingerichtet und „geschlossen“ übernommen sein
(AD-043-Praxistest: Bone-Panel → „Lider“ → „Einrichten“, Ober- / Unterlid wählen, im Pose-Modus `E` schließen,
„Geschlossen übernehmen“, danach „Lider auf 0“).

1. **Ohne Folge wie heute:** Augen-Panel → Pad nach unten ziehen → ohne Blick-Korrektur und ohne Folge ändert sich am
   Kopf nichts, Verschieben geht.
2. **Folge einstellen:** Bone-Panel → „Lider“ → „Einrichten“ → unter dem linken Auge „Oberlid folgt runter“ auf 90 %
   ziehen. Während des Ziehens wandert das Oberlid schon mit (das Pad steht noch unten); beim Loslassen ein Undo-Schritt
   (Strg+Z nimmt ihn zurück, Strg+Y bringt ihn wieder). Im Augen-Panel steht „1 Lid folgt dem Blick“, die Pad-Zeile
   „Fester Punkt = Pose (6 = Ruhe)“ wird orange; `W` am Kopf → abgelehnt mit „… Blick in Ruhe: 6“.
3. **Pad hoch / runter:** langsam nach oben und unten → das Oberlid folgt runter stark, hoch gar nicht (0 %). „Oberlid
   folgt hoch“ auf 50 %, „Unterlid folgt runter“ auf 40 % → beim Blick nach oben hebt sich das Oberlid halb mit, beim
   Blick nach unten geht das Unterlid etwas mit. **Bitte prüfen:** Läuft das Lid dabei sauber über den Augapfel? (Es
   dreht um den Kopf des Lidknochens; die Augäpfel sitzen in dieser Szene etwa 0,16 Augenradien — rund 2 mm — zur Nase versetzt davon.)
4. **Blinzeln gewinnt:** Pad ganz nach unten, „Blinzeln“ auf 100 % → das Auge ist genau zu, die Lider kreuzen sich
   nicht; Blinzeln langsam zurück → die Folge kommt gleichmäßig wieder.
5. **Schatten:** LookDev aus, Augen sichtbar → der Lid-Schatten auf dem Augapfel sitzt bei Blick nach unten an der
   Oberlidkante (der untere Rand geht mit dem Oberlid mit — eine Näherung).
6. **Rechts aus Links:** „Rechts aus Links“ → die rechten Lider folgen genauso (die Werte werden kopiert). Links
   „Unterlid“ auf „(keins)“ → dessen Folge geht mit weg, die des Oberlids bleibt; Strg+Z → beides wieder da.
7. **`6`:** Ruhe → Blick und Lider in Ruhe, Verschieben geht; `6` → alles wieder da.
8. **Speichern, neu laden** → die Folge-Werte stehen noch; Pad wieder nach unten → gleiches Bild.
9. **Antwort:** „Lid-Folge passt“ oder was stört — besonders: Startwerte (z. B. Oberlid runter 80–100 %, hoch 50 %;
   Unterlid runter 30–50 %, hoch 20 %); sitzen die Regler unter „Einrichten“ richtig; stimmt der Drehpunkt; sitzt der
   Schatten.

## Praxistest-Plan für Manu nach dem Bau (Deutsch, ca. 15 Minuten)

`python src/main.py`, `scenes/Gollum_Head_09_rigging_02.mirai.json` laden (vorher eine Kopie speichern). Augen mit ihren
Augenknochen verbunden, Lider eingerichtet und „geschlossen“ übernommen (AD-043-Praxistest).

1. **Ohne Folger wie heute:** Blick „Kamera“, um den Kopf kreisen → nur die Augäpfel drehen, Verschieben am Kopf geht.
2. **Target anlegen:** Morph-Panel → „+ Neues Ziel“ → „Blick Schläfe L“; „Folgt:“ → „Blick Schläfe L“. Der Regler wird
   grau.
3. **Pad zur Schläfe:** im Blick-Pad das linke Auge ganz zur Schläfe (Pad-Rand). Der Regler zeigt „folgt …%“, das Pad
   „Ziel = Pose (6 = Ruhe)“. `W` am Kopf → abgelehnt mit „6“.
4. **Formen:** Tab → die Ansicht daneben zeigt den Kopf mit dem Auge zur Schläfe. Lid-Bogen über der Hornhaut, Haut am
   Augenwinkel formen. Tab zurück.
5. **Pad bewegen:** langsam zur Mitte und zur Nase → die Korrektur geht weg, ab der Mitte 0 % (bis auf das Schielen).
   Fokus klein stellen → das Auge dreht stärker zur Nase.
6. **Nase und Höhe:** ein zweites Target „Blick runter L“, „Folgt: Blick runter L“, Pad nach unten, formen. Schräg nach
   unten-außen → beide wirken zusammen. Sieht die Ecke brauchbar aus?
7. **`6`:** Ruhe → Blick in Ruhe, Korrekturen weg, Verschieben geht; `6` → Blick und Korrekturen wieder da.
8. **Animieren:** Blick bei Bild 1 geradeaus, bei 24 zur Schläfe keyen, abspielen → die Korrektur läuft mit, flüssig?
9. **Lid-Folge (Scheibe 3):** „Lider“ → Oberlid „folgt runter“ 90 %, Pad nach unten → das Oberlid wandert mit; dabei
   Blinzeln 100 % → das Auge ist genau zu, die Lider kreuzen sich nicht. Schatten am Augapfel sitzt an der Lidkante?
10. **Speichern, neu laden** → gleiches Bild, „Folgt“ und die Folge-Werte stehen noch.
11. **Antwort:** „Blick-Korrekturen passen“ oder was stört — besonders: stimmt Schläfe / Nase je Auge; reichen 45° / 35°
    als 100 %; stört die Sperre bei „Ziel“?

## 25. Addendum 2026-12-17 — Schläfe / Nase with a single eye

**Why.** Manu works with a single eye (also at the origin) and wanted the lateral correctives there too. The audit
(`AUDIT_SINGLE_EYE_LATERAL_GAZE_2026-12-17`, project files) found two gates: `GazeAngles.paired` (source dead /
not offered) **and** `eye_gaze.temporal_sign` = 0 for an eye at the mid point (side angle always 0). Both are replaced.

**Decisions.**
- *Artist (Manu, 2026-12-17, decision card):* `Links` / `L` / `Left` in an eye bone's name means **seen from the front,
  left** (the viewer's left, as `Bone_Auge_Links` at -X in the Gollum scenes); `Rechts` / `R` / `Right` the other way.
  The token is the AD-041 side token (`bone_mirror.split_side`), the rule that already gives the „L / R“ label.
- *Engineering (set in the build, `PROVISIONAL`):* per eye bone the temporal sign is, in this order:
  1. **two or more drawn gaze eyes** and this one off their mid point → the geometry, `eye_gaze.temporal_sign`, exactly
     as before (the two-eye semantics are unchanged, bit for bit);
  2. otherwise the **bone name**: a left token → the temple is the eye's own `-(up × forward)` side (head-carried rest
     frame), a right token → `+(up × forward)` (`lid_controls.name_side_sign`, `eye_gaze.eye_side`). This works at the
     origin and under any head pose, and also when a second eye is only hidden;
  3. neither → no side: Schläfe / Nase are dead („Seite unbekannt (Knochenname mit _Links / _Rechts)“) and not offered
     in „Folgt:“; hoch / runter are unaffected.
- **Mismatch warning:** with two or more eyes a name that contradicts the geometry (an imported Blender rig where `.L`
  is the character's left, or a swapped name) is named in the eye panel („Seite im Namen passt nicht zur Lage: … - die
  Lage gilt“); the geometry wins, so nothing flips until the second eye is hidden or removed.
- The per-eye angle stays the angle of the actual eye bone's turn (`eye_angles`, unchanged maths); only its `temporal`
  sign has a new source. No `src/core` change, no file format change, no new kind.

**Code.** `GazeAngles(bones, sides, angles, conflicts)` replaces `paired` (`sides`: bone → ±1 for the bones with a known
side); `dead_reason` / `source_options` / `gaze_followers` test `driver.bone in gaze.sides`; `ObjectController._eye_sides`
resolves the sides for `_gaze_pose` and `gaze_source`; `Application.gaze_side_conflicts` → `EyePanelState.side_warning`.
Also fixes: hiding one eye of a pair no longer kills the other's Schläfe / Nase.

**Tests.** `test_eye_gaze.py::test_a_lone_eye_at_the_origin_…` (pure, an eye at the origin, both names, equals the pair's
angle); `test_gaze_correctives.py`: a single eye reads the same side angle / weights as in the pair (both sides), the
token convention, a swapped name only warns, no token = dead, mutation „name ignored → no side“.

### 25.1 Praxistest für Manu — einzelnes Auge (Deutsch, ca. 10 Minuten)

1. Szene mit **einem** Auge (am Ursprung ist egal), Auge mit einem Augenknochen verbinden, dessen Name auf `_Links`
   oder `_Rechts` endet (z. B. `Bone_Auge_Links`). Morph-Target „Blick Schläfe“ anlegen; „Folgt:“ zeigt jetzt
   „Blick Schläfe“ / „Blick Nase“ (vorher: nicht in der Liste).
2. Blick-Pad nach **links** (von vorn gesehen): beim Auge `…_Links` geht „Schläfe“ an, „Nase“ bleibt 0. Pad nach rechts:
   umgekehrt. Beim Auge `…_Rechts` ist es genau andersherum.
3. Knochen so umbenennen, dass er **keine** Seite mehr hat (`Bone_Auge_Mitte`): Schläfe / Nase werden tot („Seite
   unbekannt …“), „Blick hoch / runter“ funktionieren weiter.
4. Gollum-Szene mit zwei Augen: alles wie vorher. Ein Auge im Outliner ausblenden → Schläfe / Nase des anderen bleiben
   lebendig (vorher tot). Zwei Augen mit vertauschten Namen → das Augen-Panel warnt orange, die Lage gilt.
5. **Antwort:** „Einzelauge passt“ oder was stört — besonders: stimmt Schläfe / Nase beim einzelnen Auge in beide
   Richtungen.
