# AD-045 — Correctives shaped in the pose: the target's editing view shows the pose, and a target can follow a lid or the jaw

**Status:** **PROPOSED (2026-12-04)** — docs only; nothing built. Written from Manu's request (chat, 2026-12-04):
„In Pose modellieren können. zB für Korrekturen per Morphtarget nach dem Lid schließen, oder bei geöffnetem Kiefer“.
**Decided (Manu, 2026-12-04):** K1–K5 as recommended — „K1–K5 wie empfohlen“ (§11). **Slice 1 (app, part A)
ordered (Manu 2026-12-04: „Slice 1 in neuer Session bauen“)** — per §3 and §7 row 1 in a fresh session; the handoff is
§12. Mode (M5): Production. **Slice 1 built (2026-12-04, §13)**. **Slice 2 (Core, part B) ordered (Manu 2026-12-04:
„slice 2 in neuer session“)** — handoff §14; review of record §14.5; **slice 2 built (2026-12-07, §15; Manu
2026-12-07: „Slice 2 bauen“ — S2-1…S2-4 as recommended)**; **slice 3 (app + panel) built (2026-12-07, §16; Manu
2026-12-07: „AD_046 Slice 3“, confirmed as AD-045 slice 3 on a decision card)** — open: Manu's Praxistest (§16.6).
**Note (2026-12-05):** [AD-046](AD-046-ANIMATION-CORE-DATA.md) (animation data, ACCEPTED 2026-12-05) also needs a new format
version; whichever of the two is built first takes 20 and the other 21 (AD-046 §5.3, E1 decided so: „E1–E5 wie empfohlen“).
**AD-046 was built first (2026-12-05): animation is format 20, so slice 2's drivers take 21** — every „format 20“ below
reads 21 (`DRIVER_FORMAT_VERSION = 21`, written when a layer has a driver; files ≤ 20 load without drivers).
**Note (2026-12-06):** the Paint Room's material channels ([AD-037](AD-037-TEXTURE-PAINT.md) §15) were built before
slice 2 and took **21** by the same rule („whichever is built first“), so the drivers take **22** — every „format 20“ /
„21“ below for the drivers reads 22 (`DRIVER_FORMAT_VERSION = 22`; files ≤ 21 load without drivers). Built so
(2026-12-07, §15).
**Baseline:** branch `claude/ecstatic-mendel-pkg3nq` @ `9d507df` (AD-044 slice 3). **Tags:** **[V]** read in code at
the baseline · **[C]** measured in the container (Linux, Python 3.13, NumPy 2.5; the probe in §2.2, outside the
repository) · **[H]** hypothesis.
**Size:** L (a decided product rule is changed — AD-028 §7.1 S5 for this one case — and slice 2 adds a Core field).

## Kurzfassung für Manu (Deutsch)

**Worum es geht:** Du schließt ein Lid (oder öffnest den Kiefer) mit dem Regler und willst die Form **in genau dieser
Pose** korrigieren: die Lidkante über dem Augapfel, den eingefallenen Mundwinkel. Die Korrektur soll in einem Morph-Target
landen, damit die Ruheform unberührt bleibt, und sie soll **nur dann** wirken, wenn das Lid zu / der Kiefer offen ist.

**Heute:** In der Pose ist Verschieben am Kopf gesperrt (`6` = Ruhe). Tab öffnet zwar die Target-Ansicht neben dem Kopf
— aber in **Ruhe**: du formst die Korrektur am geschlossenen Mund und siehst nur am Kopf daneben, was sie in der Pose
bewirkt. Und kein Target folgt einem Regler; du müsstest es von Hand mitziehen.

**Vorschlag — zwei Teile:**

1. **Target in der Pose formen (Teil A).** Ist die Pose an (Lid zu, Kiefer offen), zeigt Tab die Target-Ansicht
   **in der Pose**. Du arbeitest dort mit allen Werkzeugen, die heute auf der Ansicht gehen (W/E/R, Tweak, Soft, die
   Pinsel Smooth/Relax/Inflate/Pinch, Loop Slide). Mirai rechnet jede Bewegung exakt in die Ruhe-Verschiebung des
   Targets zurück — die Korrektur sitzt in der Pose genau da, wo du sie hingezogen hast. Gemessen am Gollum-Kopf
   (Kiefer 25° und 40°, Lider 35° und 70°): Abweichung ≈ 10⁻¹⁶, also null. Die Ruheform bleibt unangetastet;
   Topologie bleibt in der Pose gesperrt.
2. **Target folgt Lid oder Kiefer (Teil B).** Ein Target lässt sich an eine Quelle hängen: „Kiefer Öffnen“ oder
   „Oberlid / Unterlid links / rechts“ (der Schließ-Anteil). Dann ist sein Gewicht = der Wert der Quelle (z. B. Kiefer
   0 → 100 % ⇒ Target 0 → 100 %). Damit wird aus dem Target ein echtes Korrektur-Target: Lid zu ⇒ Korrektur an. Das
   wird mit der Szene gespeichert (neues Dateiformat 20).

**Deine Entscheidungen** (je eine Zeile genügt):

- **K1 — Zuerst bauen:** A und B zusammen (empfohlen: A allein ist schon nützlich, aber erst B macht daraus eine
  Korrektur, die von selbst kommt und geht), oder nur A?
- **K2 — Wo formst du?** **Daneben** wie heute (empfohlen: gleicher Mechanismus, du siehst links das Ergebnis mit
  allen Regler-Werten und rechts die Arbeitsform) oder **an Ort und Stelle** (der Kopf wird während des Formens
  ausgeblendet, die Ansicht liegt auf ihm)?
- **K3 — Was zeigt die Ansicht?** Das Target bei **100 %** in der aktuellen Pose, alle anderen Targets so, wie sie
  gerade stehen (empfohlen: genau das, was du am Ende siehst, wenn die Quelle voll ist).
- **K4 — Regler eines gesteuerten Targets:** Er **folgt nur** der Quelle und ist im Morph-Panel ausgegraut, mit
  „folgt Kiefer Öffnen“ (empfohlen), oder dein Regler-Wert wird **dazu addiert**?
- **K5 — Verlauf:** zunächst **linear** von 0 bis 100 % der Quelle (empfohlen), mit „ab“-Wert (z. B. erst ab 30 %
  Kiefer) als spätere Ergänzung — oder gleich mit „ab“ / „bis“?

## 0. Request and what this AD does with it

| Input | Here |
|---|---|
| Manu 2026-12-04: model in the pose, for corrections per morph target after closing the lid or with the jaw open | §3 (part A: shape a target in the pose), §4 (part B: a target follows a lid or the jaw) |
| AD-043 §8.2 / AD-044 §8.2: correctives driven by the lid / jaw value named as later sources; „Its data … is its own AD“; blocker: „a target cannot be shaped while seeing the pose“ | this AD is that one; §3 removes the blocker |
| MODELING_ON_DEFORMED_SURFACES §13 stage 4 („posed shaping: position edits and correctives in the pose (inverse deformation)“, R-3, R-4) | §3 is stage 4 for **morph targets only**; R-3 answered by construction (the edit goes into the open target, §3.2), R-4 by §2.2 and the refusal in §3.4 |
| AD-028 §7.1 S5 („position and topology edits refused while posed“) | unchanged for the base mesh; the editing view is already allowed in a pose (§7.1 „morph-layer commands and the editing view“) — §3 changes what that view shows |

## 1. Facts (verified at `9d507df`)

| # | Fact | Where |
|---|---|---|
| F-1 | The editing view (`TargetView`) is a transient scene object: an ID-identical copy of the base at `b + d`, beside the base, never saved, never in History. Every history push goes through `TranslatingHistory`: the view's journal names the touched points, their offsets `p − b` are written into the target layer as **one** `MeshDeltaCommand` on the base, the view is re-derived (`_rederive`) | `src/mirai/morph_targets.py:241-360` [V] |
| F-2 | Every position tool runs on the view unchanged (W/E/R, Tweak, Soft, Smooth, Relax, Loop Slide, Re-Symmetrize; the Brush Mode strokes go through the same gates); topology on the view is refused before it runs (`view_refusal`) with `translate` as the fail-closed backstop | `morph_targets.py:30-46`, `:293-324`; `layer_declarations.py` [V] |
| F-3 | While posed the editing view is already allowed (AD-028 §7.1) and shows `b + d` **at rest**, unbound (it has no layers); the base beside it shows the pose | `AD-028 §7.1`, `AD-036 §8 row 16`; `morph_targets.view_state` [V] |
| F-4 | LBS per point: `p' = c·p + Σ w_k·A_k·p`, `A_k` affine, `c = 1 − Σ w_k` of the posed keys; the input `p` is the morph mix (morph first, skin second). So `p' = M_v·p + t_v` with the 3×3 `M_v = c·I + Σ w_k·R_k` and `t_v = Σ w_k·c_k` — **linear in the morph offset** | `src/mirai/skinning.py:12-19`, `:195-220` [V] |
| F-5 | The shown pose is view state: the manual channel, then gaze, lid sliders, jaw „Öffnen“ (`shown_pose` order); lid fraction per lid `f ∈ [−1, 1]`, jaw `f ∈ [0, 1]` | `lid_controls.py:1-20`, `jaw_controls.py:207-245`, AD-044 §4.4 [V] |
| F-6 | Morph weights are view state per object and target (−100…200 %, saved in `"view"."morph"`); nothing drives a morph weight today (no driver anywhere in `src/`) | `morph_targets.py:12-14`, `view_state.py:137` [V] |
| F-7 | A target is a VECTOR point layer; `PointLayerInfo` holds `name`, `kind`, `new_point` only | `src/core/mesh.py:114-133` [V] |

## 2. The mathematics (why this part is easy, unlike posed topology)

### 2.1 The rule

With F-4, a point's posed position is `P = M_v·(b + Σ_i w_i·d_i) + t_v`. Moving the visible point by `Δ` while target
`T` is shown at weight `w_T` gives exactly one new offset:

    d_T' = d_T + M_v⁻¹·Δ / w_T

At `w_T = 1` (K3) the division disappears. No approximation: unlike Blender's crazyspace for arbitrary modifiers,
the deformation here is affine per point, so the inverse is exact. This is the „posed shaping“ case of
MODELING_ON_DEFORMED_SURFACES §5 (morph column × skeleton column): *(T)* and *(M)* do not arise — no point is created —
only the position attribution, which K3 fixes to the open target.

### 2.2 Measured [C]

Probe (scratch, not kept; re-runnable from this description): `scenes/Gollum_Head_09_rigging_02.mirai.json`, every
bound mesh, a pose by `BonePose` rotation about X; per posed point `M_v` from the flat transforms, a random
`Δ ∈ [−0.01, 0.01]³`, `d = M_v⁻¹Δ`, then `skinning.evaluate` of `b + d` against `evaluate(b) + Δ`.

| Pose | posed points | cond(M_v) p50 / max | round-trip max error |
|---|---|---|---|
| Kiefer 25° | 628 / 704 | 1.00–1.01 / 1.024 | 2.6·10⁻¹⁶ |
| Kiefer 40° | 628 / 704 | 1.00–1.02 / 1.064 | 2.0·10⁻¹⁶ |
| Upper lids 35° | 378 | 1.022 / 1.049 | 2.0·10⁻¹⁶ |
| Upper lids 70° | 378 | 1.087 / 1.221 | 2.3·10⁻¹⁶ |

The worst case by construction (two bones at 0.5 / 0.5, relative angle `a`): cond 1.41 at 90°, 3.9 at 150°, 11.5 at
170°, 115 at 179°, singular at 180°. Faces do not reach that (jaw ≤ 40°, lids ≤ 90°), so §3.4's refusal guards a case
the face rig does not produce [C/H].

## 3. Part A — the editing view in the pose

### 3.1 What the view shows

While the rig is posed (AD-028 §7.1's definition, incl. lids and jaw) and the base is bound, Tab opens the view at
`V = M_v·(b + Σ_{i≠T} w_i·d_i + d_T) + t_v` — the pose with every other target as dialled and `T` at 100 % (K3), in the
base's object space, placed beside the base as today (K2). At rest nothing changes (`V = b + d_T`, F-1). The view stays
an unbound object without layers (F-3), so it is not skinned a second time and every tool sees plain positions.

### 3.2 Writing back

`TargetView.translate` keeps its shape (one `MeshDeltaCommand` on the base, only touched points); per touched point the
new offset is `d_T + M_v⁻¹·(p_view − V_old)` instead of `p_view − b` (§2.1). `_rederive` writes `V` from the definition
(the drift guard: the view is always a pure function of base, targets, weights, rig, pose). Undo / Redo stay exact
because only the offset layer is in History; the view follows through `sync_from_base` as today.

### 3.3 Pose changes while the view is open

Pose, lid and jaw values are view state; a change re-derives the whole view (`retarget`'s path with the new `M_v`).
Recommended: **the pose stays changeable** while the view is open (dial the lid half-closed, check, correct again); the
next stroke uses the shown `M_v`. Changing the pose to rest turns the view into today's rest view. The status line
names the state: „Target ‚Lid zu L‘ in der Pose (Oberlid L 100 %)“.

### 3.4 Refusals (fail-closed)

- Topology on the view: refused as today (F-2).
- A point with `cond(M_v)` above a limit (`PROVISIONAL` 50) or `det ≤ 0`: the stroke is refused before it writes, with
  „Pose zu stark verdreht an diesem Punkt — weniger Pose oder in Ruhe formen“. §2.2: faces do not reach it.
- `w_T` other than 100 % (K3 rejected): the division by `w_T` — refused at 0 %.

### 3.5 What the base and the other objects show

The base beside the view shows the full result (the pose, the targets at their weights, a driven target at its source's
value, §4). The view twins (eyes, teeth beside the view, AD-033 §14) are drawn **posed** with the view (a linked tooth
follows the jaw; an eyeball does not move with the lid), so the lid is shaped against the eyeball and the lip against
the teeth. Today they are drawn at rest beside the view (AD-036 §8 row 16) — this changes for the posed view only.

## 4. Part B — a target follows a lid or the jaw

### 4.1 Sources

| Source | Value | Range used |
|---|---|---|
| Jaw „Öffnen“ of a `JawControl` (by jaw bone) | `f ∈ [0, 1]` | 0…1 |
| Upper / lower lid of a `LidControl` (by eye bone + side) | `f ∈ [−1, 1]` (negative = wider open) | 0…1 (closing); negative → 0 |

Further sources (gaze angle for the cornea bulge, AD-043 §8.2; lateral jaw, AD-044 §8.1) use the same record later.
**Amended 2026-12-13 (AD-048 slice 1):** one eye's gaze direction — `gaze_temporal` / `gaze_nasal` / `gaze_up` /
`gaze_down` by eye bone, `f ∈ [0, 1]` (side / 45°, height / 35°) — is in the Core since format 23
([AD-048](AD-048-GAZE-CORRECTIVES.md) §4 / §20); its evaluation is AD-048 slice 2 (until then a dead source).
*(2026-12-13, AD-048 slice 2, §22 there)* evaluated: the angle the gaze gives **that** eye (vergence and rest stance
included), 0 while the gaze drives no bone; dead without a drawn eye on the bone („kein Auge am Knochen“) or, for
Schläfe / Nase, without a known side („zweites Auge fehlt“ until 2026-12-17, now „Seite unbekannt“: AD-048 §25); „Folgt:“ lists them per linked eye bone.

**Amended 2026-12-30 (AD-053 slice 4):** a link may read another target of the same mesh (kind `morph`) and may have a second
source, combined as „Produkt“ or „Kleinster Wert“ (format 25,
[AD-053](AD-053-PERFORMANCE-CAPTURE-PERFORMER-CHARACTER-SETS.md) §5.5 / §22); no chains.

### 4.2 Rule

Driven weight `w_T = round(100 · clamp((f − a) / (b − a), 0, 1))` with `a = 0`, `b = 1` (K5: linear; `a` / `b` stored now
so a later „ab / bis“ is no format step). Evaluated after `shown_pose`, before the morph stage reads its weights; morph
first, skin second keeps the corrective riding the pose (AD-028 §5.1). K4: a driven target's slider shows the driven
value read-only.

### 4.3 Where it lives (technical; settled in slice 2's review)

The link is document data (it must survive save, undo and a renamed target), not view state. Recommended: an optional
`driver` field on the target's `PointLayerInfo` (`source` = kind + BoneId [+ side], `a`, `b`), additive, format 20 —
it is deleted, copied and mirrored with the target, and the WEIGHTS layer already keys mesh data by `BoneId`. A dead
source (bone deleted, control cleared) drives 0 % and the panel says so. Alternative: a table on `Rig`
(`ObjectId` + `LayerId` → source) — rejected as the default because it needs a remap on duplicate / attach. CORE_V1_FREEZE
§7 applies (one Undo step to link / unlink, the journal's `layer_meta` record).

### 4.4 Rest toggle

`6` (rest) takes the pose to rest and with it every driven target to 0 %; back to the pose they follow again — the
toggle shows the neutral face without correctives, as expected.

## 5. Effect on decided documents (in the build slices' commits)

| Document | Change |
|---|---|
| AD-028 §7.1 | the editing view in a pose shows the pose and maps back through `M_v⁻¹` (S5 for the base unchanged) |
| AD-025 §15 (H4) | the view's definition gains the posed case |
| AD-036 §8 row 16 | the twins beside a posed view are posed |
| AD-043 §8.2 / AD-044 §8.2 | „built as AD-045“ |
| MODELING_ON_DEFORMED_SURFACES §13 | stage 4 built for morph targets |
| CORE_V1_FREEZE | `PointLayerInfo.driver`, format 20 (slice 2) |

## 6. Interaction and panel (`PROVISIONAL`)

- No new key: Tab as today; the status line names „in der Pose“.
- Morph panel: per target a row „Folgt: —“ with a combo (Kiefer Öffnen · Oberlid L / R · Unterlid L / R) — one Undo
  step per change; a driven target's weight slider greyed with „folgt Kiefer Öffnen (72 %)“.
- Bone panel „Lider“ / „Kiefer“: a hint line „2 Korrektur-Targets folgen“ (read only).
- Workflow: Lid-Regler 100 % → Target neu („Lid zu L“) → „Folgt: Oberlid L“ → Tab → formen → Tab.

## 7. Slices and Definition of Done

| Slice | Content | Done when |
|---|---|---|
| 1 (app) | §3: the posed view, the inverse write, re-derive on pose change, refusal, posed twins | `tests/test_posed_target_view.py`: oracle `evaluate(b + d') == V_old + Δ` (≤ 1e-12) for W/E/R, Soft, Smooth, a brush stroke, on the Gollum rigging scene with jaw and lid poses and a second target dialled; Undo / Redo exact; at rest bit-identical to today (existing view tests unchanged); topology refused; the singular refusal; a mutation check (`p − b` instead of `M⁻¹`) fails the oracle; the drag-cost probe row for a stroke on the posed view |
| 2 (Core) | §4.3: `PointLayerInfo.driver`, format 20, load of 19 | contract tests, round-trip, journal record, CORE_V1_FREEZE entry; review of record unless Manu waives it |
| 3 (app + panel) | §4.1–§4.4, §6 | driven weights from jaw and lids, the rest toggle, dead source, the panel rows; a scenario test: lid 100 % → new target → follow → shape in the pose → lid 0 % shows the rest shape bit-exact, 100 % shows the shaped pose |

Slice 1 is useful on its own (K1 „nur A“).

## 8. Risks and guards

| Risk | Guard |
|---|---|
| The corrective looks right only at 100 % of the source (linear blend between) | expected for one corrective (industry practice: in-between targets later); K5's `a` / `b` and a later in-between list on the same record |
| A pose change while the view is open confuses | status line names the pose; recommendation §3.3 is reversible to „pose locked while the view is open“ by one check |
| Cost: re-deriving the whole view per pose step | the skin stage's array path (AD-032) already computes the same `M_v` columns; the view re-derive reuses it; measured in slice 1's probe row |
| SubD shown | the view shows the cage as today; the posed SubD preview reads the posed cage (unchanged) |

## 9. Not in scope

Topology in the pose (MODELING_ON_DEFORMED_SURFACES stage 3, its own decision R-2); position edits of the **base** in
the pose (S5 stays); combination correctives (two sources at once), in-between targets, gaze-angle sources, animation
keys; DQ skinning.
Combination correctives are proposed in [AD-053 §5.5](AD-053-PERFORMANCE-CAPTURE-PERFORMER-CHARACTER-SETS.md#55-core-combination-drivers-format-25-so-2) (accepted 2026-12-26, built 2026-12-30, §22 there).

## 10. Cost

Part A is mostly `morph_targets.TargetView` and `MorphController.edit_target` (+ the twins); part B is one Core field,
the driver evaluation before the morph stage, and the panel row. No new subsystem.

## 11. Decisions (Entscheidungen, Deutsch)

Manu 2026-12-04: „K1–K5 wie empfohlen“ — every row below is decided as its recommendation.

| # | Frage | Empfehlung (entschieden 2026-12-04) |
|---|---|---|
| K1 | A und B zusammen bauen, oder nur A? | beide, in drei Scheiben (§7) |
| K2 | Formen daneben oder an Ort und Stelle? | daneben (wie heute) |
| K3 | Ansicht: Target bei 100 %, andere Targets wie eingestellt? | ja |
| K4 | Regler eines gesteuerten Targets: folgt nur, oder addiert? | folgt nur (ausgegraut) |
| K5 | Verlauf linear 0–100 %, „ab / bis“ später? | ja |

**Next step:** ~~slice 1 in a fresh session~~ built 2026-12-04 (§13). ~~Slice 2 (Core field, format 20)~~ built
2026-12-07 (§15). ~~Slice 3 (the driven weight, the rest toggle, the panel row)~~ built 2026-12-07 (§16). Open: Manu's
Praxistest of part A (§13.5) and of slice 3 (§16.6).

## 12. Handoff — slice 1 (app, part A), ordered 2026-12-04

Build §3 with the decided K2 (beside, as today) and K3 (the target at 100 %, the other targets as dialled). Scope:

1. `morph_targets`: the view's definition gains the posed case — `V = M_v·(b + Σ_{i≠T} w_i·d_i + d_T) + t_v` for the
   base's posed points, `b + d_T` elsewhere and at rest (bit-identical to today). Reuse the skin stage's transforms
   (`skinning.skin_transforms` / `object_transforms` / the flat form, or the `SkinSurface` array path) — do not write a
   second LBS. `translate`: `d_T + M_v⁻¹·(p_view − V_old)` per touched posed point, `p − b` elsewhere; one
   `MeshDeltaCommand` as today.
2. `MorphController.edit_target` / the app: open the posed view while posed and bound; re-derive the whole view on every
   pose / lid / jaw / other-target weight change while it is open (§3.3: the pose stays changeable); the status line
   names „in der Pose“.
3. Refusal (§3.4): a stroke touching a point with `cond(M_v) > 50` or `det(M_v) ≤ 0` is refused before it writes.
4. Twins (§3.5): the eyes / teeth beside a posed view are drawn posed (a linked tooth follows the jaw).
5. Tests and DoD: §7 row 1 (oracle `evaluate(b + d') == V_old + Δ` ≤ 1e-12 for W/E/R, Soft, Smooth and a Brush Mode
   stroke, on `scenes/Gollum_Head_09_rigging_02.mirai.json` with a jaw and a lid pose and a second target dialled; Undo /
   Redo exact; rest view unchanged; topology refused; singular refusal; mutation check `p − b`); a probe row for a
   stroke on the posed view. Update the documents of §5 that slice 1 touches (AD-028 §7.1, AD-025 §15, AD-036 §8 row
   16, MODELING_ON_DEFORMED_SURFACES §13) in the same commit, and add the implementation note here as §13.

Not in slice 1: the driver (part B, slices 2–3), any Core change, any key.

## 13. Implementation note — slice 1 (part A), built 2026-12-04

Built on `claude/ecstatic-mendel-pkg3nq` @ `63334c7` as ordered in §12, K2 (beside) and K3 (the target at 100 %, the other
targets as dialled). No Core change, no key, no file change.

### 13.1 What was built

| Part | Where | What |
|---|---|---|
| Per-point skin map | `skinning.flat_transforms`, `skinning.point_affine` | the skin stage's own transforms in the hot-loop form; one point's LBS as `p -> M·p + t` (`M = c·I + Σ w_k·M_k`, `c` as in `skin_point`) |
| The posed view | `morph_targets.PoseContext`, `TargetView.context` | the context is (rig, shown pose, base placement, weights layer, the other targets' weights; label and flat transforms derived, not compared). Posed, the view's positions come from a **private `MixSurface` → `SkinSurface` pair** over the base (the viewport stages' array paths, patched from the base's journal) — bit-identical to `skinning.evaluate(base, morph_mix.evaluate(base, w with T = 100 %))`, i.e. to the base beside it with the target at 100 %. At rest (`context` None) the view is `b + d` exactly as before; the pair is closed |
| Writing back | `TargetView.translate` / `_posed_offsets` | per moved point `d_T + M_v⁻¹·(p − V_old)` (one batched `numpy.linalg.solve`), a point without a posed key `d_T + Δ`; still one `MeshDeltaCommand` on the base with only the target's values |
| Refusal (§3.4) | `POSED_COND_LIMIT = 50` (`PROVISIONAL`), `POSED_REFUSAL` | a moved point with `det(M_v) <= 0`, `cond(M_v) > 50` or a non-finite map refuses the whole stroke before anything is written (the view's command is undone, as for topology); the text stays the status (`TranslatingHistory.refusal`, `AppServices.commit_status` in the W/E/R, Smooth-hold and Brush Mode commits) |
| Following the pose (§3.3) | `MorphController.follow_pose` | on every shown-pose change (`Application._on_pose_shown`, before the linked objects redraw), at the end of every `MorphDisplay.refresh` (weight changes; the frame refresh retries) and after Undo / Redo (forced). A signature of the inputs keeps it cheap when nothing changed. `TargetView.set_context` **waits while the view's journal is not empty** (a gesture in progress: the stroke is written through the map it was drawn on, the view follows afterwards) |
| Texts | `SkeletonController.pose_label`, `MorphController.status_text` | Tab: „Editing morph target 'X' in der Pose (Kiefer Öffnen 70 %) beside the base …“; the HUD's morph row „… editing target in der Pose (…) (beside the base)“; a flip pose ↔ rest with the view open names it („in Ruhe“ / „in der Pose“) |
| Twins (§3.5) | `ObjectController._drawn_matrix(posed_twin)`, `posed_twin_keys`, `SkinSurfaceProvider.twin_keys` | beside a posed view each twin is its original **as drawn** (bone link, gaze, lid frame), shifted by the view's offset; a bound twin's entry gets its original's posed surface (the same table, a second key). Beside a view at rest: unchanged (AD-036 §5.5) |
| Symmetry display | `SymmetryController.display_deferred` | while a posed view is the edit object the symmetry report is deferred as during a transform (its positions follow every pose step; the report is the base's, same IDs) — without this a jaw step cost +12–20 ms [C] |

Reading of §12 point 1 („`b + d_T` elsewhere“): the formula is applied to **every** point of the posed view — a point
without a posed key has `M_v = I`, so it shows `b + Σ_{i≠T} wᵢ·dᵢ + d_T`. Showing `b + d_T` there would leave a seam
between posed and unposed points whenever another target is dialled.

### 13.2 Tests

`tests/test_posed_target_view.py` (12 tests, Gollum rigging scene, headless):

- the oracle `evaluate(b + d') == V_old + Δ` on every point of the view, max error ≤ 1e-12, after W, E, R, Soft (W with
  Soft on), Smooth (S hold) and a Brush Mode Inflate stroke, each in four poses (jaw 25° / 40°, upper lids 35° / 70°)
  with a second target at 40 %; each step one Undo entry on the base touching only the target; the rest shape untouched;
  the view equal (`==`) to the definition after every step; Undo of all six and Redo of all six exact (offsets and view);
- a mutation (`p − b` instead of `M_v⁻¹`) fails the oracle (error > 1e-3);
- the view follows a pose step, a second target's weight (and not its own weight, K3), goes back to `b + d` bit for bit at
  rest and posed again with the lids; the jaw control „Öffnen“ path and its label;
- a pose change during a W drag waits for the release; the stroke lands through the old map (≤ 1e-12); the next frame
  follows;
- topology refused on the posed view (the gate and the `translate` backstop);
- the singular case (half on a jaw turned 180°, `det M = 0`) refuses before it writes, the refusal stays the status;
- the twins: the linked lower teeth beside the view = their drawn matrix + the offset; a bound head's twin drawn from the
  same posed table; at rest the twin surface is gone.

Existing view tests unchanged and green (`test_morph_targets`, `test_morph_view_twins`, `test_morph_multi`, …).

### 13.3 Measured [C] (container, llvmpipe; the reference PC decides)

`experiments/drag_cost/probe_morph_gl.py --only-posed-view` (Gollum_Head_09_rigging_02, edit object 2962 V, jaw probe
setup of `--only-jaw`, the second target at 40 %, 5 strokes / 200 steps):

| Row | Result |
|---|---|
| W stroke of 36 points, release (offset write through the maps) | rest p50 7.6 ms · **posed p50 6.1 / p95 6.7 ms** |
| frame after the release | rest p50 19.1 ms (the symmetry report, as before) · posed p50 0.8 ms |
| „Öffnen“ step + frame, view closed | step p50 2.6 / p95 3.4 ms; draw p50 8.7 ms; total p95 14.3 ms |
| „Öffnen“ step + frame, **posed view open** | step p50 6.0 / p95 9.8 ms; draw p50 12.3 ms (two heads + twins on llvmpipe); total p95 26.8 ms — over 16.7 ms in the container, by the software draw; reference-PC run open |

Before the private stage pair and the deferred symmetry report the posed-view step was p50 18–20 ms.

### 13.4 Limits (as built)

- **Symmetry on the posed view pairs by the view's own positions** (as at rest): an asymmetric pose (one lid closed) or
  an asymmetric target mix leaves points without a partner, and Smooth / the brushes refuse with „no mirror partner
  (Shift+S)“; W/E/R mirror only what pairs. Shaping one lid: Shift+S off on the base first. Mirroring through the base's
  pairing and the per-point maps is not in this slice.
- The view's symmetry markers stay the ones computed when it opened (deferred, §13.1) until a topology or definition
  change or the pose goes to rest.
- One open view follows the pose; a second object's view is not a thing (unchanged).

### 13.5 Try it (Deutsch, für Manu)

`scenes/Gollum_Head_09_rigging_02.mirai.json` laden → Kiefer „Öffnen“ (oder ein Lid) hochziehen → ein Target wählen →
`1` → **Tab**: die Ansicht daneben zeigt die Pose (Statuszeile „in der Pose …“) → mit W/E/R, Soft, Smooth oder im
Brush Mode formen → Kiefer zu: die Korrektur sitzt im Target, die Ruheform ist unverändert. Zum Formen nur einer Seite
(ein Lid): vorher Shift+S auf „aus“. Rückmeldung bitte: sitzt die Korrektur dort, wo du sie hingezogen hast; stört der
Wechsel der Ansicht beim Regler-Ziehen; Zähne / Augen daneben richtig?

## 14. Handoff — slice 2 (Core, part B's data), ordered 2026-12-04

Ordered by Manu 2026-12-04: „slice 2 in neuer session“. Size L (a `src/core/` change, CORE_V1_FREEZE). Baseline: branch
`claude/upbeat-clarke-5u8z3l` @ `16953e3` (slice 1). Read first: §4 (part B), §7 row 2, CORE_V1_FREEZE §7 / §7.1 (the
AD-043 / AD-044 entries are the precedent: `LidControl` format 18, `JawControl` format 19), `src/core/mesh.py`
`PointLayerInfo` and `set_point_layer_info`, `src/core/serialization.py` (`*_FORMAT_VERSION`, `scene_to_dict`).

### 14.1 Scope

Only the **data** of „a target follows a source“ — no evaluation, no panel, no app behaviour (that is slice 3):

1. **`PointLayerInfo.driver`** — optional, default None (every existing layer and call unchanged). A frozen, validated
   value (name `PROVISIONAL`, e.g. `MorphDriver`) with:
   - `source`: the kind (`"jaw_open"` · `"lid_upper"` · `"lid_lower"`, §4.1) and the `BoneId` it names (the jaw bone of a
     `JawControl`; the eye bone of a `LidControl` for a lid source — the lid is the kind);
   - `a`, `b`: floats, the range of the source value mapped to 0…100 % (K5: stored now as `a = 0.0`, `b = 1.0`, so a
     later „ab / bis“ is no format step); validated finite, `0 <= a < b <= 1`.
   Allowed only on a VECTOR layer (a target); a WEIGHTS layer with a driver is a `MeshError`.
2. **The journal and Undo:** setting / clearing a driver is one `set_point_layer_info` change — it already records
   `layer_meta` (`Mesh.begin_change` / `MeshDeltaCommand`); verify that Undo / Redo restore the driver exactly and that
   `Mesh.watch()` names it (`layers_touched`). No new journal record unless the review shows one is needed.
3. **The file — format 20** (`DRIVER_FORMAT_VERSION = 20`, written only when some layer has a driver, else the version as
   today): the layer entry of `"point_layers"` gains an additive `"driver": {"kind", "bone", "a", "b"}`. Read 2–20;
   format ≤ 19 loads unchanged (no driver); a malformed driver or a driver in a file below 20 makes the file invalid
   (nothing loaded), as for the lid / jaw controls. A driver whose bone the rig does not have **loads** (a dead source,
   §4.3: it drives 0 % in slice 3) — the rig is not the mesh's to check.
4. **Copies keep it:** everything that copies a `PointLayerInfo` carries the driver (split target —
   `dataclasses.replace(info, …)` already does; Attach, Duplicate, object mirror, `export_state` / `load_state`,
   `Mesh.from_state`). The review settles (§14.2) whether a mirrored copy flips a lid source's side.
5. **CORE_V1_FREEZE:** a §7.1 entry (requirement, why the public API is not enough, smallest extension, tests) and the
   „Revidiert“ line, as for AD-044 slice 1.

### 14.2 To settle in the review of record (before building, unless Manu waives it — §7 row 2)

- **Where the link lives:** `PointLayerInfo.driver` (§4.3, recommended: it travels with the target through delete, copy,
  rename and Undo) or a table on `Rig` (rejected default: needs a remap on duplicate / attach). Confirm or overturn.
- **The lid source's key:** eye bone + kind (as `LidControl` keys its lids, recommended) or the lid bone itself.
- **Mirror:** does an object mirror (`Scene.mirror_pairs`) or a future „target L → R“ flip `"lid_upper"` of the left
  eye to the right eye? Recommended for slice 2: the Core copies the value as it is; flipping is app behaviour (slice 3
  or later), named in its own decision.
- **Blink / combined sources:** out of scope (§9); the record must not block a later list of sources or in-betweens.

### 14.3 Definition of Done

- Contract tests: construction and validation (kinds, a/b range, WEIGHTS refused), equality / hashing of the frozen value;
  `set_point_layer_info` with and without a driver as one Undo step, Redo exact, the watch's `layers_touched`;
  `export_state` / `load_state` / `from_state` round-trip bit-exact; topology operations keep the layer info unchanged
  (`tests/mesh_invariants.py` + a Loop Insert / Knife / Delete on a mesh with a driven target).
- Serialization: save → load bit-exact with drivers (format 20 written only then); a format-19 file loads unchanged and
  saves as 19 without drivers; malformed drivers and a driver below 20 rejected; a dead bone loads.
- Copies: split target, Attach, Duplicate and the object mirror carry the driver (tests at the app level).
- CORE_V1_FREEZE §7.1 entry; this AD's §15 implementation note; `docs/architecture/README.md` and `docs/ATELIER.md`.
- Targeted tests per AGENTS §8a plus `tests/` fully (a `src/core` change); report skipped as skipped.

### 14.4 Not in slice 2

The evaluation (driven weight before the morph stage, the rest toggle, the dead-source text), the morph panel's
„Folgt:“ row, the greyed slider and the Bone panel hint (all slice 3, §4.2–§4.4, §6); any key; any change to slice 1's
posed view.


### 14.5 Review of record — slice 2 (2026-12-07; decided: Manu 2026-12-07 „Slice 2 bauen“ — S2-1…S2-4 as recommended)

Verified at `84c3871` [V]; nothing in `src/` changed yet. Four points from §14.2, each with a finding and a
recommendation; R5–R6 are two points the reading surfaced that §14.2 did not name.

**R1 — Where the link lives: `PointLayerInfo.driver` (confirm §4.3).**
- The layer's metadata already travels everywhere the target goes: rename is `set_point_layer_info(lid,
  dataclasses.replace(info, name=…))` (`morph.py:381`), split is `add_point_layer(dataclasses.replace(info, name=…))`
  (`morph.py:681`), the object mirror copies the info as is (`object_mirror.py:120`), Duplicate refuses an object with
  targets (found while building, §15.1), delete removes the `(lid, info)` pair, and every one of these is in the journal as one `layer_meta` record
  (`Mesh._set_layer_meta`, `MeshChange.layer_meta`; `layers_touched` is true for a meta-only change, `mesh.py:411`). So
  link / unlink is one Undo step and Undo of a target delete brings the driver back — with **no new journal record**.
- A table on `Rig` (`ObjectId` + `LayerId` → source) would need a remap on Duplicate / Attach / mirror, a cleanup on
  target and object delete, and an Undo step that spans the mesh's history and the rig value at once. Rejected, as §4.3.
- `BoneId` lives in `core.ids` (not in `core.rig`), so `mesh.py` can name it without importing the rig: the mesh keeps
  treating bones as opaque ids (as the WEIGHTS keys), and the rig is not checked by the mesh (a dead bone loads, §14.1.3).
- **Recommendation: confirm.** The value is `MorphDriver(source: str, bone: BoneId, a: float = 0.0, b: float = 1.0)`,
  frozen, defined in `mesh.py` next to `PointLayerInfo` (name `PROVISIONAL`); `PointLayerInfo.driver: MorphDriver | None
  = None` as the last field (every positional call stays valid).

**R2 — Key of the lid source: eye bone + kind (confirm §14.1).**
- `Rig.lid_controls` holds one `LidControl` per eye, keyed by `eye`; `upper` / `lower` are optional and replaceable
  (`Rig.with_lid_control`, `rig.py:484`), and deleting a lid bone keeps the control (`without_side`, `rig.py:476`). The
  lid fraction the driver will read is a per-(eye, side) value (`lid_controls.py`, F-5).
- Keyed by the lid bone, re-assigning a lid bone in the panel would silently kill every corrective of that lid; keyed by
  eye + `"lid_upper"` / `"lid_lower"` the corrective follows whatever bone the control names for that side. The jaw key is
  the jaw bone (`JawControl.bone`, its only identity).
- **Recommendation: confirm** — `source ∈ {"jaw_open", "lid_upper", "lid_lower"}`, `bone` = jaw bone or eye bone.

**R3 — Mirror: the Core copies the value as it is.**
- The rig has no left/right bone pairing (`rig.py`: no mirror relation between bones; AD-028 §8.6 S8 refuses mirroring a
  weights layer for the same reason). The Core therefore cannot know which eye is the „other“ one.
- Consequence to name honestly: an object mirror of a head whose target follows „Oberlid L“ gives a copy whose target
  still follows the left eye. That copy has no weights layer (the mirror refuses one, `object_mirror.py:96`), so it is
  unbound and the driver only takes effect once it is bound — and then the panel (slice 3) shows the source by name.
- **Recommendation:** slice 2 copies the value unchanged everywhere; a flip (object mirror, or a later „Target L → R“)
  is app behaviour with its own decision once bones can be paired. Not a format question: the record stays the same.

**R4 — No block for later sources / combinations / in-betweens.**
- New source kinds (gaze angle, lateral jaw, §4.1): the kinds are a closed tuple in the Core (`DRIVER_SOURCES`, like
  `NEW_POINT_RULES` and `LayerKind`) so a typo is refused, not stored; a new kind is an additive entry with its own format
  number (a file with an unknown kind is invalid for an older reader — fail-closed, as for a new `LayerKind`).
- Combination correctives (two sources at once, §9) and in-betweens (a rise-and-fall instead of a ramp): both are later
  additive fields on the same record or a later `"drivers"` list beside `"driver"`; neither changes what a format-20
  `"driver"` means. `a` / `b` are stored now (K5), so „ab / bis“ needs no step.
- **Recommendation:** one optional `driver` now (YAGNI on lists); nothing in the shape blocks the extensions.

**R5 — Attach drops the driver today (to fix in slice 2).** `mesh_assembly.py:283` builds a fresh
`PointLayerInfo(name, LayerKind.VECTOR, info.new_point)` for each attached target, which would lose a driver. Slice 2
changes it to `dataclasses.replace(info, name=name)`, so §14.1.4's „Attach keeps it“ holds; the bones are the scene's
one rig (`Scene.rig`), so the id keeps its meaning across objects. (The OBJ morph import creates a new target and
rightly has no driver.)

**R6 — The file gate lives in the serializer, the shape in the mesh.** `_parse_point_layers` (`mesh.py:2682`) has no
version; the serializer already rejects version-gated keys before handing the state over (`"lid_controls"` /
`"jaw_controls"` below 18 / 19, `serialization.py:276-279`). The same pattern: `scene_to_dict` writes 20 only when some
layer has a driver; a `"driver"` in a layer entry of a file below 20 raises there; the mesh parses and validates the
entry (`MorphDriver` raises `MeshError` → the file is invalid). `export_state` writes `"driver"` only when it is set, so
every state without drivers stays byte-identical.

**Decision needed (Deutsch):**

| # | Frage | Empfehlung |
|---|---|---|
| S2-1 | Verknüpfung am Target (`PointLayerInfo.driver`) statt Tabelle am Rig? | ja, am Target |
| S2-2 | Lid-Quelle über Augenknochen + „oben / unten“ (wie die Lid-Regler), nicht über den Lidknochen? | ja |
| S2-3 | Spiegeln: Core kopiert unverändert, Seitenwechsel L↔R später als eigene App-Entscheidung? | ja |
| S2-4 | Jetzt genau ein Driver pro Target; Listen / Kombinationen / In-betweens später additiv? | ja |

## 15. Implementation note — slice 2 (Core, part B's data), built 2026-12-07

Ordered by Manu 2026-12-04 („slice 2 in neuer session“); built after the review of record §14.5 (Manu 2026-12-07:
„Slice 2 bauen“ — S2-1…S2-4 as recommended). Baseline `84c3871`. CORE_V1_FREEZE §7.1 entry 2026-12-07.

### 15.1 What was built

- **`core.mesh.MorphDriver`** (frozen; exported from `core` with `DRIVER_KINDS`): `kind` ∈ `("jaw_open", "lid_upper",
  "lid_lower")`, `bone` a non-negative `BoneId` (the jaw bone; the eye bone for a lid source, R2), `a` / `b` floats with
  `0 <= a < b <= 1` (default 0 / 1, K5), `to_dict` / `from_dict` strict (exactly `kind`, `bone`, `a`, `b`). Every
  refusal is a `MeshError`. The mesh never checks the rig: a bone the rig lacks is a dead source and loads (§4.3).
- **`PointLayerInfo.driver: MorphDriver | None = None`** (fourth field; a VECTOR layer only). Link / unlink is
  `set_point_layer_info` — the existing `layer_meta` journal record, one Undo step, `layers_touched` in a watch; no new
  journal record (R1). Rename (`dataclasses.replace`) and split keep it; delete + Undo brings it back.
- **State:** `export_state` writes `"driver"` after `"new_point"` only when set (a state without drivers is the same
  text); `load_state` / `from_state` refuse a malformed driver before writing anything.
- **File — format 22** (`DRIVER_FORMAT_VERSION`; 20 went to AD-046's animation and 21 to AD-037's paint channels, built
  first — header note): written only when some layer has a driver; reads 2–22; a `"driver"` in a file below 22 (version
  1 included) and every malformed driver refuse the file (R6: the gate in the serializer, the
  shape in the mesh).
- **Attach** (`mirai.mesh_assembly`): a source target's info is copied with `dataclasses.replace(info, name=…)` instead
  of being rebuilt, so the driver travels (R5). The object mirror copies the value unchanged (R3). **Duplicate** still
  refuses an object with point layers („a copy is not supported yet“) — there is no copy that could lose a driver.

### 15.2 Tests

- `tests/test_morph_driver.py` (53): the value rules and file form, equality / hashing, WEIGHTS refused; link / unlink /
  relink as one Undo step with Redo exact and the watch; rename and delete with Undo; a refused change changes nothing;
  the state round trip (key order, no key without a driver, a malformed state changes nothing); Split / Knife / Delete
  primitives and 150 random operations keep every layer info; v22 round trip on the JSON text, unchanged text without
  drivers and for `Gollum_Head_09_rigging_02`, 2–22 read and 23 refused, a driver below 22 (19, 20, 21 included) / in v1 refused with the
  input untouched, malformed drivers and a driver on the weights layer refused, a dead bone loads.
- `tests/test_morph_driver_copies.py` (6): rename, split (+ Undo), Attach (+ Undo / Redo), the object mirror, Duplicate's
  refusal, save / load through the app. Mutation check: the old Attach line (rebuilding the info) fails the Attach test.
- Ten existing pins of „22 is the first unknown version“ moved to 23 (and 22 is read), `test_animation_format.py`
  included (merged with `main` 2026-12-07, where 20 / 21 were taken).

### 15.3 Limits (as built)

- Nothing visible yet: no weight follows a driver, no panel row, no key (slice 3, §14.4).
- A mirrored copy follows the same eye as the original (R3); a side flip needs bone pairing and its own decision.
- A GoZ round trip's conflict fingerprint (`interop.goz.manifest.layers_fingerprint`) does not include the driver: a
  link changed while ZBrush holds the mesh is not reported as a conflict — harmless: `src/interop` never writes layer
  metadata (no `add_point_layer` / `set_point_layer_info` there [V]), so the link survives the return.

### 15.4 Try it (Deutsch, für Manu)

Noch nichts anzuklicken: Scheibe 2 ist nur das Datenmodell und das Dateiformat 22
(die 20 hat die Animation, die 21 die Mal-Kanäle). Eine Datei ohne Verknüpfung bleibt
Byte für Byte, wie sie war, und alle älteren Dateien laden wie bisher.

### 15.5 Next — slice 3 (app + panel)

§4.1–§4.4 and §6: evaluate the driven weight after `shown_pose`, before the morph stage reads weights (K4: the slider
follows only, greyed); the rest toggle drives every driven target to 0 %; a dead source drives 0 % and the panel says so;
the morph panel's „Folgt:“ combo (one Undo step via `set_point_layer_info`), the Bone panel hint; the scenario test of §7
row 3.

## 16. Implementation note — slice 3 (app + panel, part B's behaviour), built 2026-12-07

Ordered by Manu 2026-12-07 („AD_046 Slice 3“ — confirmed on a decision card as AD-045 slice 3: „Ja, AD-045 Slice 3
bauen“), as §15.5 / §7 row 3 describe. No Core change, no format change (22), no key, `config/keymap.json` untouched.

### 16.1 What was built

| Part | Where | What |
|---|---|---|
| Source value and rule (§4.1, §4.2) | `mirai/morph_drivers.py` (new, pure) | `source_fraction`: the jaw „Öffnen“ fraction of the `JawControl` on the driver's bone, or the upper / lower lid fraction of the `LidControl` on the eye bone (the clamped slider sums of AD-043 §4.1); `driven_weight = round(100 · clamp((f − a) / (b − a), 0, 1))`, so a lid opened wider drives 0 % |
| Dead source (§4.3) | `morph_drivers.dead_reason` | the rig lacks the bone („Knochen fehlt“), the control is gone („Kiefer / Lider nicht eingerichtet“) or the lid side has no bone („Oberlid fehlt“): driven to 0 %, the panel and the status say „tot: …“ |
| Driven overlay | `MorphSurfaceProvider.driven` / `driven_dead` / `set_driven`, `weight`, `object_weights`, `is_driven`, `manual_weight` | a derived overlay (never saved): a driven target's shown weight is the driven one; its stored (manual) weight stays underneath and comes back on unlink |
| Evaluation point | `MorphController.update_driven`, called from `Application._on_pose_shown` (before the open view follows, §3.3), after Undo / Redo, after a link change and after a load | „after `shown_pose`, before the morph stage reads its weights“ (§4.2); a refresh only when a shown weight changed |
| K4 | `MorphController.driven_refused` in `set_weight` (slider, N / +/- / A-B tap), `solo`, the N hold; `MorphKind.key_refusal` | „Morph weight: ‚Lid zu L‘ folgt Oberlid L (72 %) - Regler gesperrt („Folgt: —“ löst)“; the diamond refuses („… - die Quelle keyen“); „Alle 0 %“ leaves driven targets following and says how many |
| Rest toggle (§4.4) | nothing extra | `6` sets the lid and jaw values to zero, so the rule gives 0 % for every driven target; back to the pose they follow again |
| Link („Folgt:“, §6) | `MorphController.set_driver`, `Application.set_morph_driver` / `morph_driver` / `morph_driver_options` / `morph_follows_text` / `morph_driven` / `morph_followers` (`PROVISIONAL`) | one Undo step through `set_point_layer_info` (the `layer_meta` record, slice 2); on the base only, outside every interaction (like rename); a new source keeps the old link's `a` / `b` |
| Bake | `MorphController.bake_mix` | refused while a driven target is above 0 % („erst die Quelle auf 0 (6 = Ruhe)“) — its weight cannot go to 0 %, the correction would show twice |
| Animation (AD-046) | `MorphKind.apply_all`, `AnimationController._apply_hold` | a morph track on a driven target is skipped (the source drives it); the C1 hold holds the morph stage of every object with a live driven target while a posing track holds the skin stage, so a keyed jaw drives the corrective through 0 % without a surface rebuild |
| Morph panel (§6) | `gui/morph_model.py`, `gui/morph_panel.py` | a driven row: diamond and slider greyed, the slider reads „folgt 72 %“, its tooltip the full text; a „Folgt:“ combo (— · Kiefer Öffnen · Oberlid L / R · Unterlid L / R) **for the current target** above „Löschen“ |
| Bone panel (§6) | `gui/bone_model.py`, `gui/bone_panel.py` | „Lider“ / „Kiefer“: a read-only line „2 Korrektur-Targets folgen“ |

### 16.2 Decisions taken in the build (`PROVISIONAL`, Manu may overturn in the Praxistest)

- **The source is the slider value**, not the posed bone: a hand-posed channel (E in pose mode) on the jaw or a lid bone
  does not drive a corrective. §4.1 names the slider values; a bone-angle source would be a separate kind.
- **„Folgt:“ sits once, for the current target**, not as a row per target as §6 sketches: a combo per row would widen
  the table for every target. The driven rows still show their state (greyed slider, tooltip).
- **A track keyed before the link does nothing while linked** (kept, not deleted; unlinking makes it work again).

### 16.3 Tests

- `tests/test_morph_follows.py` (12, Gollum rigging scene, headless): §7 row 3's scenario (lids captured at 100 % → new
  target → „Folgt: Oberlid L“ → Tab → W in the pose → Tab: at 100 % the base shows the shaped view ≤ 1e-12, at 0 % the rest
  picture **bit for bit**, at 50 % the definition); the rule incl. upper / lower sums and a wider-open lid; K4 on slider,
  solo, N hold and diamond, unlink gives the manual weight back; one Undo step per link (Undo / Redo exact); refused on
  the view; the source list; `6` to 0 % and back for a lid and a jaw target; a cleared lid control → 0 % „tot“, Undo →
  live; save → reload keeps link, weight and picture; bake refused; a keyed jaw through 0 % while playing builds no new
  surface `RenderMesh`; the panel models.
- `tests/test_gui_morph_follow_window.py` (1, `xvfb-run`): the combo links and unlinks (one Undo step each), a click on
  the greyed slider changes nothing.
- Run green: the animation, lid, jaw, morph, skin, view-state and panel suites named in the commit (481 + 15 window tests).

### 16.4 Limits (as built)

- One corrective per source value range: linear 0–100 % (K5); in-between targets and combination correctives (two sources)
  are not in scope (§9).
- No probe row: the driven step adds one dict pass per pose step (objects × targets); the 0 % crossing during playback is
  covered by the C1 hold (test above). A manual slider drag through 0 % rebuilds the mix surface once, as a manual weight
  drag does today.
- A mirrored copy follows the same eye (slice 2, R3).

### 16.5 Next

Manu's Praxistest (§16.6). Later, by need: `a` / `b` in the panel („ab / bis“, K5), gaze-angle sources (AD-043 §8.2).

### 16.6 Praxistest für Manu (Deutsch, ca. 15 Minuten)

`python src/main.py`, `scenes/Gollum_Head_09_rigging_02.mirai.json` laden (vorher eine Kopie speichern). Ein Lid
eingerichtet und „geschlossen“ übernommen (AD-043-Praxistest), der Kiefer eingerichtet (Jaw-Open-Praxistest).

1. **Lid zu, neues Target:** Bone-Panel → „Lider“ → „Blinzeln L“ auf 100. Morph-Panel → „+ Neues Ziel“, umbenennen in
   „Lid zu L“.
2. **Folgt:** unter der Ziel-Tabelle „Folgt:“ → „Oberlid L“. Der Regler von „Lid zu L“ wird grau und zeigt „folgt 100 %“;
   der Tooltip sagt „‚Lid zu L‘ folgt Oberlid L (100 %)“. Unter „Lider“ steht „1 Korrektur-Target folgt“.
3. **In der Pose formen:** `1`, Shift+S auf „aus“, Tab → die Ansicht daneben zeigt das geschlossene Lid. Mit W / Smooth
   die Lidkante über dem Augapfel korrigieren. Tab zurück.
4. **Regler ziehen:** „Blinzeln L“ langsam von 100 auf 0 → die Korrektur geht mit, bei 0 ist der Kopf genau wie vorher.
   Ein Oberlid weiter auf (negativ) → die Korrektur bleibt bei 0.
5. **Gegenproben:** den grauen Regler anfassen → nichts passiert; `N` halten → abgelehnt mit „folgt Oberlid L“.
   Der Key-Diamant daneben ist grau. „In Basis backen“ ist grau, solange das Lid zu ist.
6. **`6`:** Ruhe → die Korrektur ist weg; nochmal `6` → Lid zu, Korrektur wieder da.
7. **Kiefer:** ein zweites Target „Mund offen“, „Folgt: Kiefer Öffnen“, Kiefer öffnen → es geht mit. Mit der Zeitleiste:
   Öffnen bei Bild 1 auf 0 und bei 24 auf 70 keyen, abspielen → die Korrektur läuft mit, flüssig?
8. **Undo:** `Strg+Z` nimmt „Folgt“ zurück (Regler wieder frei, alter Wert), `Strg+Y` setzt es wieder.
9. **Speichern und neu laden** mit halb geschlossenem Lid → gleiches Bild, „Folgt“ steht noch.
10. **Antwort:** „Korrektur folgt passt“ oder was stört — besonders: „Folgt:“ nur einmal für das aktuelle Ziel statt in
    jeder Zeile (§16.2)? Reicht die Quelle „Regler“, oder soll auch ein von Hand gedrehter Kiefer (Pose-Modus) die
    Korrektur mitnehmen?
