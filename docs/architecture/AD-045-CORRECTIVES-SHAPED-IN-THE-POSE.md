# AD-045 — Correctives shaped in the pose: the target's editing view shows the pose, and a target can follow a lid or the jaw

**Status:** **PROPOSED (2026-12-04)** — docs only; nothing built. Written from Manu's request (chat, 2026-12-04):
„In Pose modellieren können. zB für Korrekturen per Morphtarget nach dem Lid schließen, oder bei geöffnetem Kiefer“.
**Decided (Manu, 2026-12-04):** K1–K5 as recommended — „K1–K5 wie empfohlen“ (§11). **Slice 1 (app, part A)
ordered (Manu 2026-12-04: „Slice 1 in neuer Session bauen“)** — per §3 and §7 row 1 in a fresh session; the handoff is
§12. Mode (M5): Production.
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

**Next step:** slice 1 in a fresh session (Claude Opus, effort high) — ordered 2026-12-04, handoff §12.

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
