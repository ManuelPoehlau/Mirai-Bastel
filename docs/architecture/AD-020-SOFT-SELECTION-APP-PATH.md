# AD-020 — Soft Selection on the Production App Path (S2 host, Core seam, controls)

**Status:** **DECIDED** (2026-10-10; Artist decisions and engineering decisions in the Decision record below,
review findings F1–F13 answered in §13). The capability and its keys are `PROVISIONAL`; S2a is built (WP-SOFT-01 S2a), S2b is built (2026-10-11: bands in the window + soft drag probe), the S2c practical test ran on the
reference PC (**verdict 2026-10-11, see "S2c verdict" below**) and S2d is built (2026-10-11: curve set, custom curve, geodesic
default, radius up to 200 %, band switch); the S2d practical test is **KEEP** (Artist, 2026-10-11, see "S2d verdict" below).
**Promotion decision (Manu, 2026-10-11, see "Promotion decision" below): Soft Selection becomes a fixed capability; the
Core seam moves with symmetric soft selection (Way 2), not now.** Keys and band look stay `PROVISIONAL`.
**Core seam moved (2026-10-14, AD-SYM-04 slice SS1, [AD-SYM-05](AD-SYM-05-WEIGHTED-TRANSFORMS-IN-CORE.md)):** the weighting now
runs in the Core loop (`params["influence"]`); the Q2-D ops are thin subclasses of the Core ops (M-b); the F3 tripwires
flipped as listed in AD-SYM-05 §5.3; `scale_formula`/`"power"` left `src`. Non-symmetric Soft is bit-identical to Q2-D.
**Hover preview and display modes (2026-10-22, see "Hover preview and display modes" below):** the influence preview now follows the hovered component when nothing is selected, and has a second, exclusive display mode (face shading) next to the vertex bands; `PROVISIONAL`, Artist test open.
**Live radius (2026-10-22, see "Live radius during a running gesture" below):** the wheel changes the radius of a running Soft Move/Rotate/Scale; the gesture is re-evaluated from its start geometry. Narrows the §4.3 per-gesture rule for the radius only; `PROVISIONAL`, Artist test open (ATELIER B12).
**Smooth / Relax (2026-10-24, see "Soft Smooth / Relax" below):** with Soft on, the held S / Alt+S smooths the whole influence field, each point's step scaled by its weight; same field, display and live wheel as W/E/R. `PROVISIONAL`.
**Inflate / Pinch (2026-11-15, see "Soft Inflate / Pinch" below):** two deformations in the Smooth family (hold Shift+I / Shift+P): along the press normals, and towards the selection - radial, or across / along the Loop / Ring families of the flow; same field, symmetry, display and live wheel. `PROVISIONAL`, keys and Loop / Ring meaning open for Manu.
**Smooth / Relax stroke (2026-11-23, see "Smooth / Relax stroke" below):** while S / Alt+S is held, LMB and drag dabs Smooth / Relax at the surface under the cursor with the Soft radius; one History entry per stroke. `PROVISIONAL`, Artist test open (ATELIER B17).
**Inflate / Pinch stroke (2026-11-29, see "Inflate / Pinch stroke" under the Smooth / Relax stroke):** the same stroke for Shift+I / Shift+P (Ctrl = Deflate / Spread, also mid-stroke); the Pinch stroke pulls towards the *line of the stroke*, no topology. `PROVISIONAL`, Artist test open (ATELIER B16 / B17).
**Loop / Ring flow (2026-10-22, see "Loop / Ring flow" below):** a topology-oriented anisotropic geodesic field - the reach along the seeds' edge loops vs. across their edge rings is adjustable (Ctrl+Shift+wheel), sticky and live in a running gesture like the radius; neutral = the isotropic field bit for bit. `PROVISIONAL`, Artist test open (ATELIER B15).
**Finer radius steps and display look (2026-10-22, see "Finer radius steps and display look" below):** about 10-15 % per wheel notch; the influence display has three looks (`mono` default, `tint`, `color`) on Ctrl+Shift+O; `PROVISIONAL`, Artist test open (ATELIER B12).
**Soft + symmetry runs (2026-10-14, AD-SYM-04 slice SS2, [note](AD-SYM-04-SYMMETRY-IN-PRODUCTION-APP.md#implementation-note-2026-10-14-slice-ss2)):** §8 items 1 and 2 (the `Application` refusal and the op backstop) are superseded; what still refuses is listed there.
**Mode (M5):** Discovery, decision preparation (the original text of §1–§12); S2a is a `PROVISIONAL` production of the
capability for a Discovery test and claims no new insight.
**Work package:** WP-SOFT-01 gate between S1 (headless experiment, done) and S2 (first Artist test in the
Production window).
**Read at:** `main` @ `f65d223`. The handoff's baseline is `eaf43a3`; the delta was checked and contradicts
neither FINDINGS nor the handoff (§0.2).
**Basis (binding, only linked):** [`experiments/soft_selection/FINDINGS.md`](../archive/experiments_2026-10/soft_selection/FINDINGS.md)
(cited as **FINDINGS**, observation IDs N/R/M/C/S/B/L as there),
[`README.md`](../archive/experiments_2026-10/soft_selection/README.md), `influence.py`, `weighted_ops.py` of the same experiment;
[CORE_V1_FREEZE](CORE_V1_FREEZE.md), [AD-014](AD-014_Core-Change-Basis-Parameter-for-ScaleOperation.md),
[AD-013](AD-013-CAPABILITY-PROMOTION-UX-OWNERSHIP.md) incl. Addendum H2 and the G-2 amendment,
[AD-016](AD-016-TRANSFORM-OWNS-QWE-SINGLE-CURRENT-TOOL.md), [AD-018](AD-018-PRODUCTION-DRAW-BINDING.md) §7,
[AD-019](AD-019-POINTER-CLICK-VS-DRAG-BINDINGS.md), [AD-SYM-02](AD-SYM-02-SYMMETRIC-OPERATION-HISTORY-CONTRACT.md)
(contact surface only), [V1_CORE](V1_CORE.md) §6, [V1_SPEC](../V1_SPEC.md) §2–§3,
[REFERENCE_HARDWARE](REFERENCE_HARDWARE.md).

**Question:** How does Soft Selection reach the Production app path (`src/main.py`) for a first Artist
comparison test (S2), and what does that cost in governance, Core and code?

**Evidence tags.** **[Code]** read in the repo at `f65d223` (file:line). **[FINDINGS]** an S1 observation.
**[Probe]** a scratch probe run for this AD in the container (not committed, §0.4, Appendix A/B).
*(Assumption)* not confirmed by Manu. *(Reading)* an interpretation, not a measurement. Everything in §2–§10
is a proposal and says what it rests on.

---

## Decision record (2026-10-10)

Where a section below still reads "proposed", this record and §13 win. Artist decisions and engineering
decisions are kept apart on purpose.

**Artist decisions (Manu, 2026-10-10)** — recorded from the S2a handoff:

| # | Decision | Words / basis |
|---|---|---|
| A1 | Host: in the app (`src/main.py`), `PROVISIONAL`, **off by default** (Q1-A). This is the explicit AD-013 decision (see §13 F5): Soft Selection may run in `src/main.py` for S2, off by default, with `PROVISIONAL` keys and look, as an unvalidated capability; no promotion. | Q1-A of this AD |
| A2 | **O** = Soft on/off, although O was the old display key (moved to D in WP-06 B5a). | "O passt erstmal" |
| A3 | **Shift + mouse wheel up/down** = radius one step larger / smaller. Replaces the Up/Down proposal of §6. | Manu, 2026-10-10 |
| A4 | **Shift+O** = curve, **Ctrl+O** = metric. Both stay `PROVISIONAL`. | "muss ich testen" |

**Engineering decisions (set in the S2a handoff, not Artist decisions):**

| # | Decision |
|---|---|
| E1 | Core seam Q2-D: the soft ops live in `src/mirai` on the Core's protected hooks, no Core change. *Assumption: recommended by this AD and by the review; Manu has not explicitly confirmed it.* |
| E2 | Stale IDs in the influence map are filtered before `super()._on_begin` (S1 L10 kept; review F10). |
| E3 | One sticky immutable `SoftSettings` in `Application` (enabled, radius step, **world radius**, metric, curve) with the axis-constraint semantics: a gesture armed but not begun takes the new value, a running one keeps its own (F2/F13). The world radius is computed when soft is switched on, when the step changes and on scene load; tool and later preview read the same value (F9). |
| E4 | Radius steps, `PROVISIONAL` test setting, percent of the mesh bounding radius: 2, 5, 10, 15, 20, 30, 40, 50; start 15; clamped, no wrap; one wheel notch = one step. *(2026-10-11, S2d E5: the list now continues 75, 100, 150, 200; see "S2c verdict".)* |
| E5 | Shift+wheel: `src/main.py` already tracks Shift; the wheel input carries `{"shift"}` when Shift is held. Bindings `Input("wheel","UP",{"shift"})` → `SoftRadiusUp`, DOWN → `SoftRadiusDown`; the plain wheel stays Zoom. Shift+wheel never zooms, also with soft off (only the stored step changes; the binding carries the meaning, AD-013 I2). If Shift is held and `scroll_y == 0` but `scroll_x != 0` (drivers that map Shift+wheel to a horizontal scroll), `scroll_x` is used; the sign is to be confirmed in Manu's test and recorded. |
| E6 | Five commands: `SoftToggle`, `SoftRadiusUp`, `SoftRadiusDown`, `SoftCurveCycle`, `SoftMetricCycle` *(2026-10-11, S2d: three more, see "S2c verdict")*. Defaults O / Shift+wheel / Shift+O / Ctrl+O. No scale-formula switch; Scale uses the linear `1 + w(F−1)` (S1 E6 assumption, unchanged). |
| E7 | Soft + Symmetry refusal is authoritative at `begin()` through the existing visible refusal path; the arm-time check is early feedback only. Soft ops keep the `params["symmetry"]` `ValueError` backstop. |
| E8 | Status line on every soft key with the full state, e.g. `Soft: on · 15 % (0.51) · euclidean · smooth` (`PROVISIONAL` until a HUD exists). *(2026-10-11, S2d E8: now `Soft: on · 15 % (0.51) · geodesic · custom p=1.5 · bands on`.)* |
| E9 | The soft commands join the Lab's `NON_OPERATION` through a dated change of the AD-013 G-2 table. |

~~Start values for metric (`euclidean`) and curve (`smooth`) are the S1 working values, needed so the test can start;
they are **not** defaults. Defaults for metric, curve, radius unit and steps stay Artist questions for S2c.~~
*Superseded 2026-10-11 by the S2c verdict below: geodesic is the default metric, Smooth the default curve; the radius
steps are KEEP ("passt erstmal"), the unit was not questioned and stays percent of the bounding radius.*

---

## S2c verdict (Manu, 2026-10-11) and S2d decisions

The S2c practical test ran on the reference PC (Core 2 Quad Q9550, GeForce 9800 GTX, Python 3.14.2) after the `soft_w`
probe numbers held the 8 ms bar (probe numbers: [`experiments/drag_cost/README.md`](../../experiments/drag_cost/README.md),
[`REFERENCE_HARDWARE.md`](REFERENCE_HARDWARE.md) §2). Artist verdicts and engineering decisions are kept apart as above.
Mode of the S2d slice (M5): production of `PROVISIONAL` changes decided by this verdict; it claims no new insight.

**Artist verdict (Manu, 2026-10-11, S2c practical test on the reference PC)** — as handed over, quotes unchanged:

| # | Topic | Verdict | Words / basis |
|---|---|---|---|
| 1 | Basic feel (soft Move, head) | **KEEP** | "ja" |
| 2 | Curve | **ITERATE** | "wir brauchen mehrere: Smooth: Standard bell curve (closest to default Soft Selection), Sphere / Root / Sharp / Linear: Different geometric falloff profiles, custom (Idee: ctrl+mausrad ändern Kurve von spitz <> rund), später, wenn GUI dazukommt evtl noch einen kleinen curve shape editor, aber noch nicht jetzt." Default curve: Smooth. |
| 3 | Metric | **geodesic is the default** | "geodesic würde ich als Standard nehmen" |
| 4 | Radius | steps **KEEP**; the maximum is too small | "passt erstmal"; live radius change while dragging stays an idea for later. Observation: "der Radius bis max 50% ist zu klein" |
| 5 | Bands | look **KEEP**; **needs an option to switch the bands off** | "passt soweit erstmal" |
| 6 | Soft Rotate/Scale | **KEEP** | "fühlt sich richtig an" |
| 7 | Keys and performance | **KEEP** | "Passt auch, man_with_shoes läuft sehr flüssig." Tests with higher-res meshes follow. |

Reference-PC probe numbers behind row 7 (2026-10-11, `probe_drag_gl.py`): all `move` rows p95 ≤ 8 ms; worst soft row
(body, radius 15 %, euclidean) p95 7.73 ms; plain W body 112 V p50 5.29 / p95 5.77 ms; commit frame body ~30 ms,
head ~11–15 ms; selection click body ~13 ms p50 (picking-dominated, preview 0.35–1.9 ms); single maxima up to ~280 ms
outside p95. Details in the drag_cost README.

**Engineering decisions of S2d (set in the S2d handoff — planning assumptions Manu may correct):**

| # | Decision |
|---|---|
| E1 | Curve set on `t = 1 − d/r` in [0, 1]: `smooth` 3t²−2t³ (existing), `sphere` √(2t − t²), `root` √t, `sharp` t², `linear` t, `custom` t^p. Names follow the common DCC falloff set; the formulas are defined here, not claimed to copy any product. All curves: f(0) = 0, f(1) = 1, monotone non-decreasing. |
| E2 | Custom shape `p` on a fixed `PROVISIONAL` step list 0.25, 0.33, 0.5, 0.67, 1, 1.5, 2, 3, 4 (start 1). Ctrl+wheel up = rounder (smaller p), down = sharper; clamped. Any Ctrl+wheel switches the curve to `custom`. *(Assumption: Manu wants this now, not with the GUI; the direction is read from "spitz <> rund" and is to be confirmed in the test.)* |
| E3 | Shift+O cycles smooth → sphere → root → sharp → linear → custom → smooth; `custom` keeps its last `p`. |
| E4 | Defaults: metric `geodesic`, curve `smooth` (verdict rows 2 and 3). Soft stays off by default. |
| E5 | Radius steps (% of the mesh bounding radius): 2, 5, 10, 15, 20, 30, 40, 50, 75, 100, 150, 200; start 15; clamped, no wrap. *(2026-10-22: finer, 32 steps, see "Finer radius steps and display look".)* |
| E6 | `src/main.py` tracks Ctrl like Shift; the wheel input carries `{"ctrl"}`; the bindings give it the meaning (`SoftCurveShapeRounder` / `SoftCurveShapeSharper`). Ctrl+wheel never zooms, also with soft off (then only the stored shape changes). Same horizontal-scroll fallback as Shift (sign unconfirmed). Ctrl+Shift+wheel is unbound and does nothing. |
| E7 | Band switch: **Alt+O** (`SoftBandsToggle`), sticky, default on. Bands off = no band points at all (preview and gesture) and no influence work for display; the operation still computes its own influence. A switch during a running gesture takes effect when the gesture ends (the gesture owns the display). *(Proposal; Manu may change the key. Alt+O is free in GLOBAL, KNIFE, TOPOLOGY and the Symmetry Lab; Alt+A and Alt+LMB are other Alt inputs.)* |
| E8 | Status line: `Soft: on · 15 % (0.51) · geodesic · custom p=1.5 · bands on` (`p=` only while the curve is `custom`). |
| E9 | The three new commands (`SoftCurveShapeRounder`, `SoftCurveShapeSharper`, `SoftBandsToggle`) join the Lab's `NON_OPERATION`: dated AD-013 G-2 line (2026-10-11). Same classification as the five of 2026-10-10 (state for the next gesture, no interaction, no mesh). |

**Keys after S2d** (all `PROVISIONAL`, engineering keys, not Artist Input Truth): O on/off · Shift+wheel radius step ·
Shift+O curve · Ctrl+O metric · **Ctrl+wheel custom-curve shape** · **Alt+O bands on/off**. Eight commands, eight distinct inputs.

**Status of the FINDINGS §5 items this verdict answers:** §5.3 defaults — metric **geodesic**, curve **Smooth**
(scale formula unchanged: `1 + w(F−1)` linear; the verdict did not question Soft Rotate/Scale, row 6); §5.4 radius —
the **steps are KEEP**, the maximum was too small (now 200 %), the **unit** was not questioned (percent of the bounding
radius stays the one unit on offer); live radius while dragging stays open (idea, `docs/future_ideas/TRANSFORM.md`).
Still open: the sign of a horizontal Shift/Ctrl+wheel; a curve shape editor (with the GUI, `docs/future_ideas/UI_UX.md`);
tests with higher-resolution meshes; the promotion decision (Core seam A vs D, §13 F4 — the trigger "S2c KEEP" is met for
the basic feel, the decision is not part of S2d).


### S2d verdict (Manu, 2026-10-11)

**Artist verdict (S2d practical test, ATELIER B2f steps 1–5: curve cycle smooth/sphere/root/sharp/linear/custom,
Ctrl+wheel up = rounder / down = sharper without zoom, radius steps up to 200 %, Alt+O switches the bands off and on):**
**KEEP** — "S2d getestet: KEEP" (quote unchanged).

Engineering assumptions of S2d thereby **confirmed by the Artist test (2026-10-11)**; the original text above is unchanged:
E2 (custom curve via Ctrl+wheel now, direction up = rounder / down = sharper), E5 (radius steps up to 200 %),
E6 (Ctrl+wheel direction, no zoom) and E7 (Alt+O bands switch). Everything stays `PROVISIONAL` (capability and keys);
no promotion is decided here. Still open: the sign of a horizontal Shift/Ctrl+wheel, live radius while dragging
(future idea), a curve shape editor (future idea, with the GUI), tests with higher-resolution meshes, the promotion decision.

---

## Promotion decision (Manu, 2026-10-11)

Recorded from the WP-SOFT-01 promotion handoff. This is the explicit Artist decision AD-013 requires for a capability
promotion (§13 F5 had limited A1 to "may run for S2, no promotion"). The original text above is unchanged.

**Artist statements (verbatim):**
- "Soft Selection wird eine feste Fähigkeit" — capability promotion (AD-013 I7: a capability, not UX).
- Core seam: **Way 2** — the weighting moves into the Core **together with symmetric soft selection**, as one Core change,
  with the consumer that needs the shared per-vertex loop (§8.3, §13 F4); **not now**. Until then Q2-D stays as built.

**Form (AD-013):** AD-013 ("Capability Promotion Does Not Promote Binding") asks for no special form beyond the explicit
decision; this record follows it: only the capability is promoted, binding and UX are not (next block). No difference to report.

**Engineering assumptions — Manu has not explicitly confirmed these:**
- The keys (O, Shift/Ctrl+wheel, Shift+O, Ctrl+O, Alt+O) and the band look stay `PROVISIONAL`; there are no Artist Input
  Truth entries yet (AD-013: promotion does not promote bindings).
- Soft stays off at start.

**Consequences:** E1 (Q2-D, no Core change) holds until the symmetric-soft work package; the F3 tripwires stay until then.
*(Reached 2026-10-14: SS1 moved the weighting into the Core, see the status line.)*
No code, test or key changes come with this record.

---

## Hover preview and display modes (2026-10-22, `PROVISIONAL`)

Artist intent (Manu, 2026-10-22, from the Soft Selection UX brief): the influence region should be visible
**before** committing to a selection or a transform; a face-shading look (adapted from the Mehlsack Lab,
`experiments/mehlsack_lab/lab_preview.py`) next to the vertex bands; the display can be hidden without switching Soft
off; bands and shading never compete. This supersedes the §5 "no preview from the hover target" scope for the
hover (the cost reason stays as a watch item below); the F14 rejection of a tinted face for the *selection* is
untouched - this is the influence display, and whether it is liked is an Artist question (below).

**Preview target** (`Application._soft_seeds`, one rule, the one `_transform_arm` uses for the gesture):
1. while W/E/R is armed or running: the armed target (the display belongs to the gesture);
2. else the vertices of the **explicit selection** in the active mode - the hovered component is then only the
   ordinary highlight and never changes the preview, the selection or the history;
3. else the vertices of the **hovered component** in the active mode (vertex, edge or face);
4. else nothing.

**State rules.** The preview is recomputed by the existing triggers (selection, mode, settings, scene load,
Undo/Redo, topology / mesh change, gesture end) and, new, when the **identity** of the hovered component changes while
there is no explicit selection (`_set_hovered` -> `_soft_hover_changed`). A pointer move over the same component, a hover
change while a selection exists, and a hover change during an armed/running gesture compute nothing. During a running
gesture the display is the op's own weights (fixed at `begin()`); a hover change, a mode switch or a visibility toggle
mid-gesture take effect when it ends. Orbit/pan clear the hover, so with no selection the preview disappears during
a camera drag and is computed again when a component is hovered. The weights are `compute_influence` /
`symmetric_influence` with the same arguments as the transform (preview == op weights, F9); under a symmetry definition
both modes show the symmetric field.

**Display modes** (`SoftSettings.view_mode`, view state only: never in the scene file or the history, sticky like
the other Soft settings, default **bands**):
- *bands* - the S2b vertex bands, unchanged (four equal bands over `0 < w < 1`, seeds keep the selection look);
- *faces* - face shading: every face with an influenced vertex is fan-triangulated like `RenderMesh` and each corner
  gets a colour from its weight (hue = the band colours, strong red .. weak blue; alpha 0.12 .. 0.45, so the surface,
  wire and selection stay readable), interpolated by GL (`soft_selection/shading.py`, `gl_shading.py`
  `GLSoftShadingOverlay`, wired by `soft_shading_overlay_type`). Mehlsack's signed weights are not carried over.
Exactly one is shown: `Application._soft_show` routes the same weights to the active mode and clears the other.
`bands_visible` (**Alt+O**, `SoftBandsToggle`, unchanged key and purpose) now hides whichever mode is active; Soft itself,
the weights, the transform, selection and history are untouched. Status line: `... · bands on` / `faces off`.

**Draw order.** The shading overlay declares `DRAW_UNDER_HIGHLIGHTS`: `Viewport.render` draws such extra overlays right
after the mesh, below the wire, the face / edge highlights and the points, so selection and hover stay on top (the only
`src/viewport` change, a generic hook; the Viewport knows nothing about Soft). The bands stay above the highlights as before.

**Cost.** Hover recompute equals a selection recompute (one influence field per hovered component), with no work per
pixel of pointer motion. The shading overlay scans the faces once per weights change or `MeshWatch` face change and
only re-reads positions on a drag. No benchmark was run for this slice (decision: measure only if it feels slow in the
Artist test). Known repeat: a hover-armed W/E/R recomputes once at arm although the hover preview already holds the
same field.

**Keys (`PROVISIONAL`, engineering choice, not Artist Input Truth, rebindable via `keymap.json`):**
`Alt+Shift+O` = `SoftViewModeCycle` (bands <-> faces); Alt+Shift+O was unbound (Alt+Shift+A and Alt+Shift+drag are other
inputs). `SoftViewModeCycle` is state/display only and joined the Symmetry Lab's `NON_OPERATION` (AD-013 G-2 line, 2026-10-22).

**Verified by tests** (`tests/test_soft_hover_preview.py`, `test_gl_soft_shading.py`, `test_viewport_extra_overlays.py`,
adjusted `test_application_soft_bands*.py`): target rules, selection precedence, no recompute per move, settings
triggers, exclusivity, hide / show, gesture stability and resume after commit / cancel / Undo, symmetric field,
scene load, topology change + Undo, draw order, real-GL selected-fill-above-shading. **Not Artist-validated:** look
(colours, alpha), whether hover preview feels right (flicker while orbiting, speed on dense meshes), the key.

**Verdict (Manu, 2026-10-22, recorded from chat):** "Keep, Farben/Alpha, Bindings etc. kann man später noch anpassen.
Performance am 20k Gollum ist noch etwas träge. Das ist aber ein Thema für eine andere Session." -> hover preview and
both display modes are **KEEP**; colours, alpha and the keys stay `PROVISIONAL` and adjustable. Open, for a separate
session: the preview feels somewhat sluggish on the 20k gollum (not measured; candidates are the per-hover-change influence
field and the redundant recompute at hover-arm named under "Cost").

## Live radius during a running gesture (2026-10-22, `PROVISIONAL`)

Artist intent (Manu, 2026-10-22, task brief; the idea kept in `docs/future_ideas/TRANSFORM.md` since the S2c verdict):
change the influence radius while a Move/Rotate/Scale is already running, without cancelling or restarting it; the
deformation and the influence display follow at once.

**Input** (resolved by the running interaction state, `Application._soft_live_tool`: a *begun* mesh Move/Rotate/Scale
whose tool runs a Soft op - W/E/R hold, Tweak and gizmo drag alike, since all drive the same tools):
- during it, the **plain wheel** (`ZOOM`) and **Shift+wheel** (`SoftRadiusUp/Down`) step the radius of that gesture by one
  `RADIUS_STEPS_PERCENT` step; the plain wheel is consumed and never zooms. Clamped at both ends, no wrap; at an end
  nothing is recomputed and the status line is posted anyway;
- **Ctrl+wheel** keeps its meaning (custom-curve shape of the sticky settings, for the next gesture); Shift+O / Ctrl+O /
  O / Alt+O / Alt+Shift+O keep theirs too (state for the next gesture, or display at gesture end);
- outside a begun Soft gesture (nothing armed, W/E/R armed but not begun, a plain transform, object mode, Extrude, Slide,
  Knife) the plain wheel zooms and Shift+wheel is the sticky step, unchanged.

**Semantics.** The Core ops fix their weights at `begin()` and apply `update()` incrementally (`core/operations/transform.py`),
so the running op is not reweighted in place. `MoveTool.reweight` / `TransformTool.reweight` instead:
1. `cancel()` the running op - the exact start positions, no History (the Core contract);
2. begin a new op of the same kind through the same `begin()` path (`compute_influence` / `symmetric_influence` with the
   gesture's metric, curve and curve power, the new world radius), on that start geometry, with the same seeds and the
   **same pivot** (passed explicitly); constraint, axis, basis, dial and trackball state live in the tool and are kept;
3. replay the gesture's accumulated intent as **one** step: Move the summed world delta, Rotate the applied angle about
   the fixed axis (trackball: the applied quaternion as one axis/angle), Scale the applied factor with the same mask/basis.
Every call starts from the start geometry, so radius steps never accumulate (up/down/up gives the same bits); the result
equals a gesture begun at that radius and given the same intent up to rounding (the per-step sums are replayed as one sum).
For the trackball with falloff vertices the replay is the path-independent form (`w` times the total rotation); seeds
(`w = 1`) land on the same rotation. The following pointer motion continues from the replayed state; the Rotate dial's grip
and the Move anchor (a seed) are unaffected. Symmetric Soft re-runs `symmetric_influence` (pair minimum, categories,
falloff seam) on the start geometry, so pair consistency and the seam rules hold as at `begin()`.

**Percent reference.** `Application` fixes the bounding radius the steps refer to at `begin()`:
`world_radius · 100 / radius_percent` of the gesture's settings, i.e. the reference the start radius was computed from.
The deforming mesh never redefines a step, and returning to the start step returns the start radius (up to rounding).
After the gesture the sticky settings keep the new step; the next Shift+wheel outside a gesture recomputes from the
current mesh as before (§4.3).

**History and display.** A radius step is part of the gesture: the cancelled op leaves no entry; the commit is one
`VertexTransformCommand` from the start geometry to the final one (exact Undo/Redo); Esc restores the start geometry.
Selection and hover are untouched. `on_vertices_moved` gets the old ∪ new influenced set (vertices that drop out return
to their start). The display shows the new op's weights in the gesture's own display mode (bands, faces, or nothing when
hidden); a display switch made mid-gesture still applies at gesture end. **§4.3 clarification:** "read once per gesture
at `begin()`" still holds for every setting except the radius (and, since "Loop / Ring flow", the flow balance),
which a running Soft gesture takes live; the sticky `radius_step` / `flow_step` follow the gesture's step.

**Cost.** One influence computation per wheel notch (the same call as at `begin()`; symmetric Soft also derives the
correspondence again, as at `begin()`), one cancel and one replay step - no work per pointer motion beyond today's. No
cache, no benchmark (decision: measure only if it feels slow in the Artist test). **Core unchanged.**

**Verified by tests** (`tests/test_soft_live_radius.py`; three older tests narrowed to the settings that stay per
gesture): plain wheel and Shift+wheel in Move/Rotate/Scale, weights == production influence on the start geometry, result
== gesture begun at that radius (drag fallback and dial) incl. continuing the drag, up/down without drift, pivot/axis/
factor kept, fixed percent reference, clamping, one History entry with exact Undo/Redo, Cancel, selection/hover,
old ∪ new viewport report, bands/faces/hidden display and the mid-gesture mode switch, zoom outside (no gesture, armed,
plain transform), Shift+wheel outside, Ctrl+wheel mid-gesture, gizmo drag, trackball replay, symmetric field and mirror/
seam consistency (head, X). **Not Artist-validated:** feel, wheel direction, and whether the plain wheel should be the
radius during a gesture (practical test ATELIER B12).

## Finer radius steps and display look (2026-10-22, `PROVISIONAL`)

Artist notes (Manu, 2026-10-22, after the live-radius slice): "die Abstufung beim Scroll müsste vielleicht präziser
sein, also kleinere Sprünge. Farben / Alpha beim Einflussbereich möglichst dezent / monochromer machen (mal testen),
sollte nicht zu aufdringlich sein beim Formen." *Reading (assumption, correct in one sentence if wrong):* both concern
the moment of shaping, so they apply to every wheel step (live and sticky) and to both display modes.

**Radius steps.** `RADIUS_STEPS_PERCENT` = 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 17, 20, 23, 26, 30, 35, 40, 45,
50, 57, 65, 75, 85, 100, 115, 130, 150, 175, 200 (32 steps, was 12). From 10 % up one notch changes the radius by
10-15 % (at most 20 %), was up to 50 %; below 10 % whole percents. Start 15 %, ends 2 % / 200 %, clamped, no wrap,
whole numbers (status line unchanged) - all unchanged, and every earlier step is still in the list. Trade-off: the
whole range now takes 31 notches (was 11). Applies to the live radius and to Shift+wheel alike, and to the Mehlsack
Lab, which reads the same list.

**Display look** (`SoftSettings.look`, view state like `view_mode`: sticky, never in the scene file or the history):
- `mono` (**default**) - one neutral white, translucent: band points 5 px, alpha 0.80 .. 0.26 from the strongest band to
  the weakest; face shading lightens towards white with alpha 0.03 .. 0.20;
- `tint` - the same, in one muted coral (0.95, 0.55, 0.40): band alpha 0.85 .. 0.25, shading alpha 0.04 .. 0.24;
- `color` - the S2b / hover-preview look (red .. blue, opaque points, shading alpha 0.12 .. 0.45); its points went
  6 -> 5 px on 2026-10-22 so they stay below the selected point, which shrank to 6 px (`WP-06_INTAKE_LOG.md`, "Quieter
  selection and hover highlight"); `mono` / `tint` use the same 5 px.
Neither quiet look uses the selection / hover yellow. **Ctrl+Shift+O** (`SoftLookCycle`, `PROVISIONAL` engineering key,
was unbound, rebindable; joins the Symmetry Lab's `NON_OPERATION` like `SoftViewModeCycle`) cycles mono -> tint ->
color. Unlike the mode switch it applies at once, also during a gesture: it only recolours, the weights and what is shown
stay. Status line: `... · bands on · mono`. The values live with the sinks (`gl_bands.BAND_LOOKS`,
`shading.SHADING_LOOKS`); the sinks default to `color` when the host pushes no look (`set_look`).

**Verified by tests** (`tests/test_soft_display_look.py`, real GL in `test_gl_soft_bands.py`: the mono bands render
neutral and fade with the band; tests that counted notches now pin percents). **Not Artist-validated:** which look,
the exact alpha, the step density, the key.

## Soft Smooth / Relax (2026-10-24, `PROVISIONAL`)

Manu 2026-10-24: "Smooth und Relax müssen in Kombination mit Soft Selection funktionieren." Built as WP Toolbox Gaps C2
follow-up ([plan](../WP_TOOLBOX_GAPS_PLAN.md) C2).

- **Field:** at the press of S / Alt+S the selection (else the hovered element) is the seed set; the influence is
  computed by the same function and arguments as a Soft W/E/R at `begin()` (`compute_influence`, under a definition
  `symmetric_influence` with its refusals, `Application._smooth_soft_weights`). Every vertex with a weight > 0
  smooths, its Laplace / Relax step scaled by its weight (`smooth_positions(..., weights=)`); border vertices stay
  fixed in the falloff too.
- **Display:** the bands / face shading show the gesture's own weights from the press on (like E4), the preview
  resumes at the end.
- **Live radius and flow:** the wheel (and Ctrl+Shift+wheel) step the held gesture's radius / flow balance, armed or
  dragging, never zoom. Re-evaluation from the press geometry: the moved points are written back, field and plan are
  computed again there, the current strength is replayed. One History entry at release, Esc restores exactly.
- Soft off: unchanged (selection only).
- Tests: `tests/test_application_smooth.py` (falloff, weight ratio, bands, live radius armed and dragging, Esc, symmetry).

## Soft Inflate / Pinch (2026-11-15, `PROVISIONAL`)

Task brief (Manu, 2026-11-15): localized volume and pinch adjustments in the polygon workflow, on the Soft Selection
radius / falloff / symmetry / Undo, Pinch with Radial, Loop and Ring directions, no separate sculpting system. Built in
the Smooth / Relax family; the module docstring of `src/mirai/topology/inflate_pinch.py` is the detailed contract.

- **One system.** The press plans on the selection (else the hovered element) exactly as Smooth / Relax does: the Soft
  field from `GestureController.smooth_soft_weights` (the W/E/R function and arguments, symmetric field under a
  definition, Loop / Ring flow balance included), Mask Geometry, the symmetry refusals (exact axis plane, every seed
  paired). The gesture is `DeformGesture`, a `SmoothGesture` with a signed amount: journal from the first motion, one
  `MeshDeltaCommand` at the release, Esc = rollback, the bands / faces show the gesture's weights, the wheel (and the
  held key's own Shift+wheel) steps the radius / flow live with re-plan from the press geometry. No new brush, no
  second field, no Core change; positions only (`layer_declarations`: position-only, layers bit-identical, tested).
- **Per motion.** The plan stores one displacement per vertex in the press geometry; a frame is `start + amount *
  offset` (written mirrors set to the exact mirror of their driver, seam points projected onto the plane). Linear in
  the amount: no drift, a drag back to 0 is the press state bit for bit, a motion costs one pass over the moving points.
- **Inflate.** Offset = weight x the area-weighted vertex normal (press geometry); amount in world units per pixel at
  the seeds' depth (as Inset / Bevel). Right = out, left = in. The falloff curve is the displacement profile, so the
  influence boundary is as smooth as the curve (C1 for `smooth`); nothing outside the field moves.
- **Pinch.** Amount = share of the way to the target, clamped to [-1, 0.9] (`PINCH_MAX`: 1 would collapse full-weight
  points onto it); right = together, left = apart; 300 px per unit. Direction is a sticky setting, Alt+P cycles it,
  read at the press:
  - **Radial** - towards the influence centre (the seeds' centroid; under symmetry the symmetric W/E/R default
    pivot, mirrored for the other side), projected onto each point's tangent plane (no dent on a curved surface).
  - **Loop** - across the edge loops onto the selected line: each point moves along its local **ring** edge
    direction onto the line through its nearest seed in the local loop direction (oblique decomposition, clamped to
    the distance), so a skewed grid is followed along its real edges. A crease / lip / eyelid line gets tighter.
  - **Ring** - along the edge loops towards the selection: the same with the families swapped; the loops bunch up.
  - Loop / Ring are the families of the Soft **flow** (section below), which already define Mirai's loop / ring
    meaning relative to the selection: the selected edges of an edge loop are Loop, those of an edge ring are Ring,
    and a region extends along Loop. The labels cover the influenced region (`flow.flow_families_within`, a small
    extension: the same propagation over an explicit vertex region instead of a radius, so a euclidean field is
    covered too). The nearest seed is the geodesic one over the region's edges.
  - Refusals (status line, nothing changes): Loop / Ring with Soft off (the selection is the line; nothing else would
    move), and seeds without a direction (one vertex, one quad, scattered points - the flow rule); never a silent
    fallback to Radial. Points with no labelled edge (all-triangle / n-gon patches, behind a pole where two label
    fronts meet) keep their place in Loop / Ring.
- **Keys (`PROVISIONAL` engineering keys in `bindings.py`, not in `config/keymap.json`):** hold **Shift+I** = Inflate,
  hold **Shift+P** = Pinch, **Alt+P** = next Pinch direction. All three were free in the code defaults and in
  `keymap.json`; I and P keep Loop Insert / Inset and the Working Pivot. Shift as the hold modifier keeps Shift+wheel
  (= radius) under the hand.
- **Verified by tests** (`tests/test_inflate_pinch.py`, `tests/test_application_inflate_pinch.py`, pins in
  `test_layer_gate.py`, `test_keymap_config.py`): sphere (radial growth, falloff = displacement, tangential pinch stays
  on the sphere), cylinder (Inflate only across the axis; Loop / Ring along / around the tube for a ring and a column
  seed), regular and skewed planes (Radial / Loop / Ring move along different axes; Loop follows sheared edges), an
  edge-ring selection, irregular topology (jitter, triangles, a 6-gon: finite, local, unlabelled points stay), head
  basemesh and the Gollum cage (lips, cheek, nose, eye: pairs bitwise mirrored, seam on the plane, no new
  unpaired / ambiguous points, topology unchanged, mesh invariants), the three directions measurably different on the
  Gollum lips; in the app: bindings, one History entry, Undo / Redo exact, drag back to zero / tap / Esc record
  nothing, gates (held W, mode `4`, nothing selected), the direction cycle, live radius == a gesture begun at that
  radius, symmetric gestures on both paired assets, layers bit-identical. **Not Artist-validated:** the feel, the step
  sizes, the keys, whether Loop / Ring match the intent on a face.

## Smooth / Relax stroke (2026-11-23, `PROVISIONAL`)

Manu, 2026-11-23: "stroke/brush-artiges Verhalten war geplant" - O-1 of the
[Brush research](../research/BRUSH_SYSTEM_FEASIBILITY_AND_ARCHITECTURE_RESEARCH_2026-11-18.md) is **yes**, O-2..O-8 as
proposed there (§10). Built as a mode of the held S / Alt+S gesture, not as a brush system or a sculpt mode; the
contract is the docstring of `src/mirai/topology/smooth_stroke.py` and of `SmoothGesture` (`controllers/gestures.py`).

- **Input (O-2) - superseded 2026-11-29 ([Brush Mode](#brush-mode-m1-2026-11-29-provisional)):** the LMB stroke on S /
  Alt+S (and on Shift+I / Shift+P, next section) is **removed** from the keys outside the mode (2026-11-29; the stroke is the
  Brush Mode's, which since 2026-11-30 is again an LMB drag). The dials stay (hold S / Alt+S / Shift+I / Shift+P and drag = the strength). What stood here: LMB (Relax: also
  Alt+LMB) on the surface and drag = a stroke, a click = one dab, the key let go mid-stroke ran on to the LMB release
  (Manu 2026-11-23). No `config/keymap.json` entry before Manu's "Taste passt".
- **Dab:** the points of the hit face on the drawn surface are the seeds; their Soft field (one function with W/E/R,
  `soft_weights`) with the **sticky Soft settings, also while Soft is off** (O-3: brush radius = Soft radius - in the Brush
  Mode the radius is the brush's own since 2026-11-29, curve / metric / flow stay the Soft ones); `plan_smooth` from the *current* state at `DAB_AMOUNT` = 0.5 steps (O-4, fixed); spacing a
  quarter of the radius on screen, at most 24 dabs per pointer event. Mask holds points; the selection does not limit a
  stroke (O-6). A ring at the cursor (and its mirror), shared geometry with the Paint Room (`circle_segments`).
- **History / Esc:** one journal per stroke = one History entry ("Smooth stroke" / "Relax stroke"); several strokes per
  hold = several entries; Esc rolls the running stroke back exactly (the earlier ones stay); Undo / Redo are refused
  while the key is still held after a stroke. An LMB press after the dial began drops the dial's writes (agent rule:
  the press says "stroke"); after a stroke the motion is no dial and the release no tap.
- **Symmetry (O-7):** one `SymmetryPairing` per press (correspondence + `SymmetryIndex`), valid for every stroke of the
  hold - the topology is fixed and the plan writes each partner as its driver's mirror. A dab whose seed has no partner
  is skipped and named once in the status line.
- **Morph (O-5):** with a target dialled in (> 0 %) the stroke is refused ("set it to 0 % (N) or edit the target (Tab)");
  the editing view (Tab) works like every position tool. Pose: refused as every position edit (the key does not arm).
- **Not in this step:** strength settings, pressure, lazy mouse. (Inflate / Pinch strokes: next section.)
- **Phase 1 (field cost, same commit):** the geodesic field reads neighbours from the indexed `Mesh.vertex_edges` instead
  of building a whole-mesh neighbour map per call (bit for bit the same distances, a test against the old algorithm);
  Smooth / Relax / Inflate / Pinch build one pairing per press instead of two to three. Container figures in
  [`RESULTS_SOFT_FIELD_CONTAINER_2026-11-23.md`](../../experiments/drag_cost/RESULTS_SOFT_FIELD_CONTAINER_2026-11-23.md):
  field 9-11 ms -> 0.02-2 ms (20k), 43-51 ms -> 0.07-11 ms (87.5k); one dab 0.4 ms (20k) / 1.1 ms (87.5k) at 5 %.
- **Tests:** `tests/test_application_smooth_stroke.py` (along the way, off the way bit for bit, one entry, Undo / Redo
  exact, click, Esc, key up mid-stroke, Alt+S without orbit, dial dropped, mask, morph refusal, symmetric pairs, no
  stroke for Inflate), `test_smooth.py` (handed-in index, accumulating dab), `test_soft_selection_influence.py` (field ==
  whole-mesh reference). **Not Artist-validated:** the strength, the spacing, the ring, the keys.

### Inflate / Pinch stroke (2026-11-29, `PROVISIONAL`)

(The LMB trigger of this section - Shift+I / Shift+P held + LMB - moved to the Brush Mode the same day; the dab maths,
`StrokeDirection`, the morph-mix rule and the cost below are unchanged and are what the Brush Mode's I / P brushes run.)

Research §9 phase 3; Manu 2026-11-23 (O-2..O-8 as proposed, O-4: Ctrl turns Inflate around, also mid-stroke) and 2026-11-29
("Ctrl auch bei Pinch"; Pinch should follow the *stroke*, ZBrush as the behavioural reference, no Edge Loop / Ring). One
gesture: `DeformGesture` opens `SmoothGesture`'s stroke part (`grabs`), nothing is copied. The press carries Shift (and
Ctrl); labels "Inflate stroke" / "Pinch stroke"; History, Esc, key-up, dial drop, mask, symmetry pairing, Morph policy and
the ring are those of the Smooth stroke above. Ctrl is read at every dab (`services.modifiers`), so it turns the
rest of the stroke around.

- **Inflate dab** (`smooth_stroke.inflate_dab`): the field of the hit face's points, `plan_inflate` from the current
  state, `+-INFLATE_DAB_FRACTION` (0.02, `PROVISIONAL`) x the brush radius along the vertex normals. Ctrl = negative.
- **Pinch dab = towards the line of the stroke** (`inflate_pinch.plan_pinch_line`, `smooth_stroke.pinch_dab`). Each vertex
  measures in its own tangent plane (its vertex normal): the line direction is the stroke direction projected there,
  the pull is its offset from the hit minus the share along the line. So the move is tangential to the surface and
  perpendicular to the local stroke direction, **nothing slides along the stroke** (no clumps at the dabs - the radial
  dab pulled towards each stamp centre, which only cancels along a dense straight path) and `t` / `-t` give the same
  plan: reversing a stroke gives the same line. Amount = share of the way to the line, `PINCH_DAB_AMOUNT` 0.05
  (`PROVISIONAL`, <= `PINCH_MAX`), Ctrl = negative = push apart. The sticky Pinch direction (Alt+P: radial / Loop /
  Ring) belongs to the held gesture without LMB; the stroke is always the line (no topology traversal, no refusal).
- **Surface-aware stroke direction** (`smooth_stroke.StrokeDirection`): the step between two dab hits, projected onto the
  new hit's tangent plane; the running direction is first *transported* to that plane (Rodrigues rotation about
  `n_old x n_new`: a turn of the surface is not taken for a turn of the stroke) and then blended with the step by arc
  length, `1 - exp(-distance / (TANGENT_SMOOTHING 0.5 x radius))`. It depends on the path and the dab positions, not on how
  many pointer events delivered them (dabs sit at a quarter radius along the path); a curve with a radius near the
  brush radius lags (about 19 degrees on a circle of 0.37 for a 0.3 brush; tested). Never a world-space average.
  No direction yet at the first hit: that dab waits for the second one and then both dab along the first step; a click
  (or less than one spacing of travel) is **one radial dab** towards the point.
- **Morph mix:** unchanged policy (2026-11-25): hit and direction come from the drawn surface, the writes go to the base
  points of the hit face (same IDs); the hit point is moved into base space by the face's mean base-minus-drawn
  displacement (0 without a mix), so the line lies where the cursor was on the base, tested with a y-shifted target.
  The layer values stay (POSITION_ONLY, tested).
- **Cost** ([`RESULTS_INFLATE_PINCH_STROKE_CONTAINER_2026-11-29.md`](../../experiments/drag_cost/RESULTS_INFLATE_PINCH_STROKE_CONTAINER_2026-11-29.md)):
  at 5 % a dab is 0.3 ms (20k) / 0.9-1.1 ms (87.5k) p95, the same as a Smooth dab; the direction costs 2.5 us. Bars met.
- **Tests:** `tests/test_application_deform_stroke.py` - Inflate along the way / off it bit for bit / Undo-Redo exact /
  click / Esc / key up / mask / dial; Ctrl and Ctrl mid-stroke; Pinch: no slide along the stroke (exactly 0), pull to
  the line, forward = backward and 7 vs 200 pointer events within 10 %, repeated passes converge without crossing,
  Spread, click = radial; shown mix; symmetry pairs exact (head_basemesh); pure: `StrokeDirection` on spheres (tangent to
  the surface, unit, near the circle, independent of the sample count, the other way = the other sense), a 90 degree
  surface turn, `plan_pinch_line` on a sphere. A whole stroke in one or two pointer events is cut by the 24-dabs-per-event
  limit (as for Smooth). **Not Artist-validated:** the strengths, the smoothing length, the Ctrl sign, whether the
  line is what ZBrush's Pinch feels like.

### Brush Mode M1 (2026-11-29, `PROVISIONAL`)

[Assessment and Manu's decisions](../research/BRUSH_MODE_UX_AND_ARCHITECTURE_ASSESSMENT_2026-11-29.md); the contract is the
docstring of `src/mirai/controllers/brush_mode.py`. **Input rule changed 2026-11-30 (Manu: "den Sculpting-Modus machen wir
doch mit der Maustaste"; "Shift ist Smooth"):** the first build (2026-11-29, brush key held + mouse motion, no button) is
replaced - **LMB drag = the stroke** of the active brush, **P / I / S / R only choose the brush**, **Shift at the press = Smooth**
for that stroke. The old LMB trigger on S / Shift+I / Shift+P outside the mode stays removed (the dials stay).

- **Mode:** `Alt+B` (code default in the new binding context `brush`, **not** in `config/keymap.json`), the SPACE row "Brush
  Mode öffnen" and the panel chip "Brush". `Esc` with the button up leaves it. Opens only in 1/2/3 with no other interaction;
  ends with the edit object or the scene. **Finding:** the Morph Lab owns `Alt+B` (`LAB_KEYS`) and refuses to start when a
  global binding holds it - so the toggle lives in the `brush` context and `Application._resolve_key` takes it only where the
  global, SubD and morph contexts bind nothing (the SubD / Morph pattern); in the Lab the Lab's key wins.
- **Session:** `BrushModeSession` (owner "brush", exclusive like the Knife) resolves the `brush` context first: bare `P` Pinch,
  `I` Inflate, `S` Smooth, `R` Relax (also `Ctrl+P` / `Ctrl+I`) choose the active brush; no Ctrl+S, Save stays; V (SubD) and N
  (morph weight) stay reachable. Its allow-list (`BRUSH_ALLOWS`) answers `can_run`: camera, Undo / Redo and the symmetry cycle
  between strokes, display, the Soft keys, mask, SubD and the morph weight hold; transforms, topology and the mode switches are
  refused silently. The stroke is checked with the brush's classic command (Smooth / Relax / Inflate / Pinch) against the host
  gate, the layer gate, object mode and the pose policy (`Application._stroke_refusal`).
- **Stroke** (`BrushStroke`, a `GestureSession` the session holds): the LMB press (Ctrl and Shift allowed) arms it (journal,
  selection snapshot; **no plan or selection needed**), the drag dabs once the pointer travelled about one spacing (the first
  dab sits where the press was; a **click does nothing**: no dab, no entry), then every `SPACING` x the radius on screen. Ctrl,
  read per dab, turns Inflate / Pinch around (Deflate / Spread); Shift is read at the press (Smooth, with Smooth's own radius
  and strength; the ring shows it while Shift is held). The symmetry pairing is built per stroke **at the first dab** (container:
  118 ms on gollum_20k, 807 ms on 87.5k -
  [`RESULTS_BRUSH_MODE_PAIRING_CONTAINER_2026-11-29.md`](../../experiments/drag_cost/RESULTS_BRUSH_MODE_PAIRING_CONTAINER_2026-11-29.md);
  reuse across strokes is the lever if it is felt). The cursor wrap stays off (the stroke is not in the slot). Alt held
  mid-drag does not navigate (`pointer_drag` hands the drag to the session first).
- **Interruptions:** the pointer leaving the window (`Leave`) breaks the line; a camera change resets the last dab; losing the
  focus commits what is drawn (`Application.focus_lost`, `on_deactivate`); brush keys are ignored while the button is down;
  **Esc** during a stroke rolls it back exactly and latches the drag until the button is released, idle it leaves the mode. A
  drag that began in the viewport stays with the viewport over a panel; a press on a panel starts no stroke.
- **Cost structure (2026-11-30, after Manu's "Performance noch schlecht"):** profiled in the real window (xvfb, GPU picker) and
  headless. What cost the time was not the dab maths but the picks: each dab moved the surface, so the next pick re-rendered the
  GPU ID buffer (26 ms per dab on 87.5k in software GL), and a stroke event picked 2-3 times plus once per dab. Now
  (`BrushStroke.move`): **all hits of an event are picked first**, from the surface as it stood before the event's dabs (one ID
  render per event; the ring shares the pick of the pointer position), then the dabs run (CPU picker, 49 events: 132 -> 83 picks,
  1.49 -> 1.04 s). **With a coalescing window (`coalesce_hover`, set by `src/main.py`) the stroke steps once per frame** (`pump` from
  `update_viewport`, `FRAME_BUDGET_S` = 8 ms, at least one dab per frame; the stroke trails the pointer under load, release
  flushes the rest): the mouse event itself is 0.1 ms. What stays is the dab (8 ms at 10 % on 20k / 20 ms on 87.5k, ~60 ms at 26 %
  on 87.5k: the field and `plan_smooth` in Python - the known limit of the cost results); the lever after this is vectorising
  the dab or a larger spacing (M2 spacing row). The bounding radius is computed when the mode opens, not in the first stroke.
- **Other buttons inert** in the mode (RMB, MMB, Alt-less chords other than Ctrl / Shift+LMB, with drag and release); Alt+LMB
  orbit, Alt+Shift+LMB pan and the plain wheel (zoom) stay.
- **Settings** (`BrushModeSettings`, frozen, session only): per brush a **radius** step (the Soft table, percent of the bounding
  radius, default 10 %) and a **strength** step (`STRENGTH_STEPS_PERCENT`, 100 % = the constants of `smooth_stroke`; the scale
  gets finetuned). `Shift+wheel` / `Alt+wheel` edit the active brush's radius / strength in the mode; outside it Shift+wheel is
  still the Soft radius. The active brush (a key, or the panel legend) is the one edited and stroked. No file yet.
- **Display:** the ring on the drawn surface under the cursor, always on (outer = the radius on `tool_preview`, inner = where
  the influence is half on `tool_active`, dim mirror ring under symmetry; dashed while Ctrl turns Inflate / Pinch around); the HUD
  names "Brush Mode · <brush> · radius · strength"; the Soft bands and the selection hover are hidden. **Not in M1:** a tint per
  brush (the overlay layers have fixed colours), spacing / smoothing rows, the settings file, new brushes.
- **Panel** (`gui/brush_model.py` headless + `brush_panel.py`): legend, Radius, Strength, Falloff (the sticky Soft curve), hints,
  "Modus beenden"; drawn only while the mode is on.
- **Tests:** `tests/test_brush_mode.py` (context, keys against every layer, allow-list, settings, strength / radius, wrap,
  interruptions, ring, HUD, Shift = Smooth), `test_application_smooth_stroke.py` / `test_application_deform_stroke.py` (the former
  LMB tests, now on the mode's LMB drag; lifecycle: one entry, click, Esc rollback + latch, Undo between strokes, Ctrl, Alt),
  `test_gui_brush_mode_window.py` (real window, xvfb). **Not Artist-validated:** every key, the feel, spacing, the default radius
  / strength steps, the ring.

## Loop / Ring flow (2026-10-22, `PROVISIONAL`)

Task brief (Manu, 2026-10-22): an influence that spreads farther along the edge-loop flow or farther across successive
edge rings, adjustable independently, for character shaping along the real edge flow - not a screen or world-axis
ellipse. Implemented in `soft_selection/flow.py`; the rules below are its contract (module docstring = detail).

**Feasibility.** `edge_loop` / `edge_ring` follow one line from one edge; a field needs a direction at every edge of the
region. The ring rule supplies it: opposite edges of a quad are parallel (same ring), adjacent ones cross. That
2-colours the edges of a quad region into two *families*; walking along a family-A edge moves in the A-direction of
the flow. No world or screen direction is used anywhere, so the field is invariant under rotating or bending the mesh
(tested). No Core change: everything is a query over `Mesh` (`vertex_edges`, `edge_faces`, `face_edges`).

**Which family is Loop.** The tools see vertex seeds (vertex / edge / face selection and the hover are resolved to
vertices, unchanged). A *seed region* is a connected component of the seeds through the edges between two seeds; its
edges are 2-coloured through the quads touching it and the family holding **more of the region's own edges is Loop** -
the direction the region extends along the flow. So: an edge -> along it; a vertex path / edge loop -> along it; a
strip of n >= 2 faces -> along the strip; an edge-ring selection of n >= 3 edges -> along the ring (across its edges);
a 3x2 face block -> along its long side. **No direction** (the region adds no labels): one vertex, scattered vertices,
one quad face, two parallel edges, a square block (ties), edges in no quad. Several regions orient themselves
independently. If no region has a direction the result **is** the isotropic geodesic field (tested bit for bit) - the
deterministic fallback; the status line then says `(no loop/ring direction here: round)` after a flow step.

**Propagation and terminations.** The oriented regions' labels spread over the quads of the influence region in order
of isotropic geodesic distance (ties by face id), first label wins. They never cross a non-quad (as `edge_ring`); edges
in no labelled quad (triangle / n-gon regions, behind such a face) are **neutral** and cost their plain length; the
boundary simply ends the region. Where two fronts with different colourings meet - around an odd-valence pole, a cube
corner, between two differently oriented regions - the quad whose labels disagree spreads nothing; that is the only
place the direction field has a seam, and it lies where the fronts meet, i.e. away from the seeds. Measured on
`head_basemesh` (30 random edge seeds, 30 % radius): 99.4 % of the region's edges get a label.

**Metric.** Dijkstra as `geodesic` with the edge length scaled by family: balance `ratio = loop reach / ring reach`;
the weaker family costs `max(ratio, 1/ratio)` x its length, the dominant family and neutral edges cost their length.
Hence the **radius stays the farthest reach** (dominant direction and neutral regions reach it, the other
`radius / k`), the field is never wider than the isotropic one, weights are never larger, seeds keep 1.0 and every
curve acts on `1 - d/r` unchanged. A literal ellipse is not the model: the existing geodesic metric is already an
edge-path metric (diamonds on a grid); flow stretches those along the flow. `euclidean` has no edge flow and ignores
the balance (status `(geodesic only)`). Symmetric Soft only swaps the distance function: the mirrored seeds orient
their own region, the pair minimum keeps one weight per pair, categories and seam rules are untouched (tested on the
head, X).

**Settings and input (`PROVISIONAL` engineering choice for the practical test, not Artist Input Truth).**
`SoftSettings.flow_step` indexes `FLOW_STEPS` = ring 4:1, 3:1, 2:1, 3:2, **1:1** (default, neutral), loop 3:2, 2:1, 3:1,
4:1 (`(loop, ring)` reach proportions). Overall radius and balance are separate settings. **Ctrl+Shift+wheel** up = one
step towards Loop, down = towards Ring (`SoftFlowLoop` / `SoftFlowRing`), clamped, no wrap, never zooms. Audit: it was
the only unbound wheel chord the window reports (plain = zoom / live radius, Shift = radius, Ctrl = curve shape; Alt
is not reported with the wheel and orbits during a transform; Ctrl+Shift+O = look). Known interplay: in a running
Rotate, holding Ctrl/Shift also switches snap / precision (as for Shift+wheel / Ctrl+wheel today); a wheel notch
does not move the pointer, so it only matters while dragging with the chord held. Status line: `· flow 1:1 ·`,
`· flow loop 2:1 ·`, `· flow ring 3:2 ·`. The Symmetry Lab lists both commands in `NON_OPERATION`.

**Live in a gesture.** Outside a begun Soft gesture the step is sticky (next gesture, preview recomputed). During
one it takes the live-radius path unchanged (`_soft_reweight_live` -> `tool.reweight`): cancel, begin again on the
start geometry with the same seeds and pivot, replay the accumulated intent as one step - no accumulation, one
History entry, exact Undo/Redo/Cancel, display = the op's weights in the gesture's mode (nothing while hidden). The
live radius keeps the balance and vice versa.

**Cost.** Neutral: unchanged (never enters `flow.py`). With a balance: one isotropic + one weighted Dijkstra, both
lazy over the region (no whole-mesh adjacency pass). Container, gollum_20k, one edge seed: 15 % radius 3.8 ms (the
isotropic `geodesic` call 18 ms, almost all its whole-mesh neighbour pass), 50 % 33 ms vs 22 ms. Not measured on the
reference PC. Side finding for the open gollum preview sluggishness (B11): `_geodesic_distances` builds the
neighbour map of the whole mesh per call; the lazy form in `flow.py` would make it proportional to the region.

**Verified by tests** (`tests/test_soft_flow.py`, `tests/test_soft_flow_live.py`; status / binding pins adjusted in
`test_soft_selection_settings.py`, `test_soft_selection_input.py`, `test_application_soft_selection.py`): neutral
bit-identical, the factor along / across on a grid, all curves, rotated / standing grid, cylinder wrap along the
surface, every seed kind above, all-triangle mesh, boundary, non-quad cut, cube corners, head poles (determinism,
never wider), two regions, symmetric pairs; in the app: sticky step, clamping, status hint, preview == op == display,
live reweight == gesture begun at that balance, no drift, pivot / intent, live radius keeps the balance, History /
Undo / Redo / Cancel, bands / faces / hidden, plain transform, symmetric live gesture. **Not Artist-validated:** whether
the seed rules match intent (e.g. the edge-ring and single-face cases), the step list, the key, the feel on a head.

---

## Kurzfassung für Manu (Deutsch)

> **Nachtrag 2026-11-15 (Inflate / Pinch, `PROVISIONAL`):** Zwei neue Haltewerkzeuge wie S (Smooth), mit Soft Selection,
> Symmetrie, Maske und Undo wie gewohnt: **Shift+I halten + Maus rechts/links** = aufblasen / eindellen entlang der
> Normalen; **Shift+P halten** = zusammenziehen (rechts) / auseinanderdrücken (links). **Alt+P** wechselt die Pinch-Richtung:
> *radial* (zur Mitte der Auswahl), *loop* (quer über die Loops auf die gewählte Linie, z. B. Lippen- oder Lidkante
> schärfen) und *ring* (entlang der Loops zur Auswahl hin). Loop/Ring brauchen Soft an und eine Auswahl mit Richtung
> (Kante, Kantenzug, Face-Streifen) – sonst eine klare Ablehnung in der Statuszeile. Mausrad = Radius live. Die Tasten sind
> Vorschläge (nicht in `keymap.json`). Offene Fragen an dich: siehe Abschnitt „Soft Inflate / Pinch“.

> **Nachtrag 2026-10-22 (Loop / Ring, `PROVISIONAL`):** Die Wirkungszone kann jetzt entlang des Edge-Flusses gestreckt
> werden: `Strg+Shift+Mausrad` hoch = weiter entlang der Loops, runter = weiter quer über die Ringe (Stufen bis 4:1, Mitte 1:1 =
> wie bisher). Die Richtung kommt aus der Topologie der Auswahl (eine Kante, ein Kantenzug, ein Face-Streifen …); ein
> einzelner Punkt, ein einzelnes Face oder ein quadratischer Block hat keine Richtung und bleibt rund. Geht auch während W/E/R.
> Praxistest: `docs/ATELIER.md` (B15).
>
> **Nachtrag 2026-10-22 (Hover-Vorschau und Anzeige-Modi, `PROVISIONAL`):** Bei eingeschaltetem Soft zeigt die Vorschau schon
> beim **Hovern** (ohne Auswahl) die Wirkungszone des Elements unter der Maus (im aktiven Vertex-/Edge-/Face-Modus). Gibt es
> eine Auswahl, zeigt sie die Zone der Auswahl; Hover ändert sie nie. Zwei Anzeige-Modi, immer nur einer: **Bänder** (Punkte, wie
> bisher, Standard) oder **Flächen-Schattierung** (zarte, durchscheinende Farbe auf den Flächen, rot = stark .. blau = schwach).
> `Alt+Shift+O` wechselt den Modus (vorläufig, umbindbar); `Alt+O` blendet die Anzeige des aktiven Modus aus/ein, Soft bleibt an.
> Offener Praxistest steht in `docs/ATELIER.md` (B11).
>
> **Nachtrag 2026-10-11 (Promotion):** „Soft Selection wird eine feste Fähigkeit.“ Die Gewichtung wandert erst **zusammen mit
> der symmetrischen Soft Selection** in den Core (Weg 2, eine Core-Änderung); bis dahin bleibt alles wie gebaut. Tasten und
> Bänder-Look bleiben `PROVISIONAL`, Soft bleibt beim Start aus (diese beiden Punkte sind Engineering-Annahmen, von dir nicht bestätigt).
>
> **Nachtrag 2026-10-11 (dein S2c-Verdikt, Abschnitt „S2c verdict“ oben):** Basisgefühl, Rotate/Scale, Tasten und Radius-Stufen
> bleiben; **geodesic** ist jetzt Standard, **Smooth** die Standardkurve; es gibt mehrere Kurven (Smooth, Sphere, Root, Sharp,
> Linear, Custom — `Shift+O` schaltet durch, `Ctrl`+Mausrad formt die Custom-Kurve von rund bis spitz); der Radius geht bis 200 %;
> `Alt+O` schaltet die Farbpunkte (Bänder) an/aus. Die Tastenliste weiter unten ist der Stand vom 2026-10-10.
>
> **Nachtrag 2026-10-10:** entschieden (siehe „Decision record“). Radius: **Shift + Mausrad** statt Pfeiltasten;
> die Messung in Abschnitt „Eine Messung vor deinem Praxistest“ ist durch die Review (§13 F1) überholt: das
> Problem sitzt in `GLRenderStore.update` und wird in WP-VIEW-PATCH-01 behandelt, nicht in Soft Selection.

**Worum es geht.** Soft Selection soll für einen ersten Test (S2) ins echte Programm (`src/main.py`), nicht in
den Playground (deine Entscheidung vom 2026-10-08). Diese AD bereitet vier Entscheidungen vor; sie baut nichts.

**Empfehlung in einem Satz je Frage:**

1. **Wo läuft der Test?** Im normalen Programm, als `PROVISIONAL`-Fähigkeit, **standardmäßig aus**, mit einer
   Taste einschaltbar. Kein zweites Lab (das bräuchte einen neuen Eingriff in die Lab-Regeln von AD-013 und
   bringt nichts, was das Programm nicht schon kann).
2. **Muss der eingefrorene Core geändert werden?** **Nein, nicht für S2.** Die weichen Move/Rotate/Scale
   leben in `src/mirai` und nutzen nur die öffentlichen bzw. dokumentierten Erweiterungspunkte des Core.
   Eine Probe zeigt: das rechnet **bitgleich** wie das S1-Experiment und bei Radius 0 bitgleich wie der Core.
   Ob die Gewichtung später doch in den Core wandert, wird **nach deinem S2-Verdikt** in einer eigenen AD
   entschieden — vorher wäre es ein Core-Eingriff für etwas, das du noch nicht gesehen hast.
3. **Was siehst du?** Punkte in wenigen Farbbändern um die Auswahl (je wärmer, desto stärker geht der Vertex
   mit), dazu eine Statuszeile. Kein Einfärben der Fläche — das hattest du für die Auswahl schon abgelehnt
   („sieht aus wie Vertex Paint"); ob es für Soft Selection anders wäre, ist eine Frage an dich im Test.
4. **Tasten (`PROVISIONAL`, so entschieden):** **O** = Soft an/aus · **Shift + Mausrad hoch/runter** = Radius eine Stufe
   größer/kleiner · **Shift+O** = Kurve (smooth ↔ linear) · **Ctrl+O** = Metrik (euclidean ↔ geodesic).
   Alle sind heute frei — im Programm, im Knife, im Symmetry Lab und in der Artist Input Truth. Sie wirken
   wie X/Y/Z: jederzeit umschaltbar, gelten ab der nächsten Geste. W/E/R halten bleibt wie es ist.

**Symmetrie:** Soft + Symmetrie wird **sichtbar abgelehnt** (W/E/R mit Soft an und Symmetrie an → Statuszeile,
nichts passiert). Im Symmetry Lab ändert sich sonst nur eine Kleinigkeit: die O-Tasten zählen dort als
„keine Operation" wie X/Y/Z, damit man Soft unter Symmetrie auch wieder ausschalten kann.

**Eine Messung vor deinem Praxistest.** Beim Ziehen bewegen sich mit Soft viel mehr Vertices (bis 112 am
Körper bei 30 %). Im Container kostet eine ganze Mausbewegung (Schritt + Viewport) dann bis ~2,5 ms
(Kanten aus) bzw. ~2,9 ms (Kanten an), fast alles im Viewport; auf deinem PC ist das grob 3–5× mehr, also
möglicherweise über der 8-ms-Schwelle (geschätzt, nicht gemessen). Deshalb: vor dem Praxistest ein Befehl
auf deinem PC, der genau das misst (wie die Probe im Symmetry Lab).

**Was du entscheidest (nach der Review):**
- Host: im Programm, aus per Default (A) — ja / anders?
- Core für S2 nicht anfassen (D) — ja / anders?
- Tastenvorschlag O, Pfeile, Shift+O, Ctrl+O — ok / andere Tasten?
- **Nicht jetzt:** Metrik, Kurve, Radius-Einheit und -Stufen, Scale-Formel — die entscheidest du im S2-Test,
  dafür ist er da.

---

## 0. Baseline, delta and scope

### 0.1 Test counts

Container (Linux, Python 3.13.16, `pytest` 9.1.1, `pyglet` 2.1.16, Xvfb + `libegl1`), at `f65d223`:

| Suite | Command | Result |
|---|---|---|
| Production | `xvfb-run -a pytest tests` | **2320 passed, 6 skipped** |
| Symmetry Lab | `xvfb-run -a pytest experiments/symmetry_lab/tests` | **466 passed, 4 skipped** |
| Soft Selection S1 | `pytest experiments/soft_selection/tests` | **96 passed** |

Without `libegl1` the Production suite reports 2232 passed, 41 skipped: the 35 extra skips are environment
skips (`Library "EGL" not found`) that the repo-root `conftest.py` turns into skips (CLAUDE.md § Testing). The numbers
above are with EGL installed; the remaining skips are the documented "no variant" cases of
`test_symmetric_removal.py` and its Lab counterpart.

The handoff's baseline (`eaf43a3`: 2028 passed, 6 skipped / 433 passed, 4 skipped / 96 passed) **does not
hold at `f65d223`**, and is not expected to: the commits since `eaf43a3` added the Production Extrude
(WP-06 B9), the symmetric Knife (AD-SYM-03 slices 6a–6c) and the symmetric Extrude (slice 7) with their tests
(`tests/test_application_extrude.py`, `test_extrude_tool_production.py`, `test_symmetric_knife*.py`,
`test_symmetric_extrude.py`, `test_knife_kept_calls.py`, `test_symmetric_split.py`, …; `git diff --stat
eaf43a3..f65d223`). `tests/test_extrude_tool.py` moved to `tests/_archive/` (`07d541c`), so the handoff's
`--ignore` is now a no-op; `pytest.ini` excludes `_archive`. **Re-run at `eaf43a3` itself** (a `git archive`
export, same container): `pytest tests --ignore=tests/test_extrude_tool.py` → **2028 passed, 6 skipped**;
`pytest experiments/symmetry_lab/tests` → **433 passed, 4 skipped** — the handoff's numbers, reproduced.

### 0.2 Delta `eaf43a3` → `f65d223`, checked for the handoff's stop condition

- **Core unchanged.** `git diff eaf43a3..f65d223 -- src/core` is empty; so is `git diff 02a08c3..f65d223 --
  src/core src/mirai/interaction/tools` (`02a08c3` = the S1 baseline). FINDINGS §4.1 (E10 table) and every
  Core observation in FINDINGS still describe the current code.
- **Transform tools unchanged** (`src/mirai/interaction/tools/`, same diff).
- **`Application`'s Move/Rotate/Scale path unchanged in behaviour.** The only changes in `key_press`,
  `key_release`, `_transform_arm`, `_transform_step` and `_cancel` are additive `EXTRUDE` branches placed
  before the unchanged Move/Rotate/Scale branches; `_transform_end` only also resets the Extrude state
  (function-by-function AST diff of `src/mirai/application.py` at both commits). Extrude joined the hold-key family:
  `_TRANSFORM_COMMANDS` (`application.py:110-115`), `interaction_owner` = `"transform"` while T is held
  (`:1403-1414`), constraint keys ignored during Extrude (`:1450-1454`).
- **New binding `T` → Extrude** (`bindings.py:129`). Relevant for Q5 only.
- **Viewport:** new Knife symmetry tool layers (`overlay.py:74-96`, draw order `viewport.py:83-96`);
  `add_overlay` and `on_vertices_moved` unchanged.

No contradiction with FINDINGS or the handoff. The recommendation was therefore written.

### 0.3 Taken as given (not reopened)

- **Artist (Manu, 2026-10-08):** Soft Selection in parallel with Symmetry, independent of it for now;
  validation in the Production viewport, not the Playground; no Symmetry integration design.
- **E1** Soft Selection is not a selection mode; influence never enters `Selection`; one gesture = one History
  step; AD-016 hold-key W/E/R.
- **E2** S1 semantics are the baseline candidate (FINDINGS §4): weighted Move/Rotate, Scale absolute for
  `w < 1`, pivot from the primary selection, influence transient at `begin()`.
- **E3** Soft + Symmetry on the app path: refused visibly (fail-closed). This AD names the contact points
  (§8) and nothing more.
- *(Assumption, handoff, not confirmed by Manu)* S2 is an Artist comparison test, so metric, curve and a few
  radius steps must be switchable in the window.

### 0.4 Scratch probes (container, not committed)

The handoff allows no file but this AD, one index line and the FINDINGS pointers. Two probes were run in the
session scratchpad instead and are reproduced in shape in Appendix A and B:

- **P-D** — Q2 alternative D (soft ops on the documented extension points of `VertexTransformOperation`)
  against the S1 ops and the Core ops. Result in §3.2.
- **P-V** — the viewport share of a soft drag, approximated by a plain W drag of exactly the influenced
  vertex set through `Application` + `Viewport` (TraceStore). Result in §7.2.

---

## 1. Existing facts the questions rest on

**The transform path (W/E/R).**

- F1 [Code] Arm: the target is fixed at the key press — the resolved selection, else the hovered element's
  vertices (`application.py:1507-1543`, `resolve_selection_vertices` at `:1518`). Begin at the first motion:
  `_transform_space = self._axis_constraint` is read once (`:1581`) and the tool gets
  `{"scene", "camera", "vertex_ids": set(self._transform_target), "space"}` (`:1584-1590`). Every step then
  calls `on_vertices_moved(self._active_transform_vertex_ids())` (`:1603`), which reads `MoveTool.moves` or
  `TransformTool.vertex_ids` (`:1606-1612`); `_cancel` notifies the same set (`:1759-1762`).
- F2 [Code] Sticky state precedent: `_axis_constraint` survives commit, cancel and re-arm and is read at every
  `begin()` (`application.py:418-422`); a constraint key during a running gesture changes only the state, the
  new value applies from the next gesture (`_constrain`, `:1548-1556`).
- F3 [Code] A tool start refusal is already a visible path: `SeamConstraintError` from `begin` ends the
  transform with a status line, no history, unchanged mesh (`application.py:1591-1598`).
- F4 [Code] Tools are re-instantiated on every activation (`tool = tool_class()`,
  `tool_manager.py:74-76`), so no state survives in a tool between gestures.
- F5 [Code] `TransformTool._on_begin` hands the Core op a `_VertexSelectionView(vertex_ids)` and
  `params = {"pivot": ...}` (+ `"symmetry"` when a definition is set) (`tools/transform.py:348-379`);
  `MoveTool` likewise (`tools/move.py:190-221`). The Move anchor for the screen→world mapping is
  `min(vertex_ids)` of the *selected* set, taken before partners are added (`tools/move.py:125`).
- F6 [Code] **Rotation axis is constant per gesture on the app path:** `RotateTool` fixes `self._axis` in
  `begin` (`tools/rotate.py:101-116`) and passes it unchanged on every update (`:133`). **Scale basis is
  constant per gesture:** `ScaleTool` fixes `_tangent_basis` in `begin` (`tools/scale.py:119`) and passes it,
  or `None`, on every update (`tools/scale.py:175`, `:179`). So FINDINGS L4 (path dependence under a changing
  axis) and L5 (one basis per gesture) never arise from the Production tools.

**The Core seam.**

- F7 [Code] `VertexTransformOperation._on_update` is one per-vertex loop for Move/Rotate/Scale: it calls
  `_transform_position(pos, vertex_id=vid, **kwargs)` and then applies the placeholder blend
  `pos + w·(new − pos)` only if `self._weights[vid] != 1.0` (`transform.py:261-270`). `_on_begin` sets every
  weight to `1.0` (`:227`), and nothing in the Core sets them otherwise. FINDINGS §3.4/B1: the blend is not
  path independent.
- F8 [Code] Documented extension points: `Operation` subclasses implement the four `_on_*` hooks
  (`operation.py:82-85`, `:128-145`); `VertexTransformOperation` subclasses implement only
  `_transform_position()` (`transform.py:214-218`, `:289-295`); `MoveOperation` itself extends `_on_begin`
  with a super-call (`core/operations/move.py:91-101`). Public: the `pivot` and `vertex_ids` properties
  (`transform.py:252-259`), `rotate_around_axis` (`:98-118`), `VertexTransformCommand` (`:187-208`, exported
  in `core.__all__`). `ScaleOperation._apply` is private (`:418-435`).
- F9 [Code] The update contract is incremental; an operation that needs absolute evaluation "muss das
  explizit und sichtbar abweichend dokumentieren" (`operation.py:15-25`).
- F10 [Code] No `src/mirai` module reads or writes a Core private member, and none subclasses a Core
  `Operation` (grep over `src/mirai` for `_weights`, `_start_positions`, `_transform_position`, `._apply(`,
  `class …(…Operation)`). `src/mirai` does import module-public names from `core.operations.transform`
  (`SeamConstraintError` `application.py:44`, `rotation_keeps_plane` `tools/rotate.py:38`,
  `scale_keeps_plane` in `tools/scale.py`, `pivot_on_plane` `tools/selection_helpers.py:12`).
- F11 [Code] CORE_V1_FREEZE §4 lists "Soft Selection / Influence-System" among the systems not pulled into
  Core V1; §7 is the rule for exceptions. V1_CORE §6 asks for a replaceable falloff strategy; FINDINGS
  `influence.py` provides it as two registries.

**The viewport.**

- F12 [Code] `Viewport.add_overlay(o)`: `o.sync(mesh, selection)` runs in `sync()` whenever selection/hover,
  vertex positions or topology were reported, or when `o.dirty` is set; `o.draw(camera_uniforms)` runs after
  the tool lines and before the point overlay (`viewport.py:52-59`, `:162-166`, `:244-257`, `:319-320`).
  `GLPointOverlay` takes its layers and styles as class attributes so a host can subclass it
  (`gl_point_overlay.py:125-134`); points ignore depth (`:211`). The Symmetry Lab uses exactly this
  (WP-SYM-LAB-03 H1).
- F13 [Code] `set_tool_overlay(points, segments)` replaces **all** tool layers at once (`viewport.py:170-183`);
  the Knife is its writer.
- F14 [Code] The per-vertex face tint is gone (AD-018 §7 E18, Artist **REJECT** 2026-09-26: "reads like
  vertex paint"); the `highlight_flags` attribute stays in the `RenderMesh` layout (`render_mesh.py:74`) but
  the fragment shader no longer reads it (`gl_render_store.py:63-93`), so Manu's driver optimises it out
  (hotfix, `gl_render_store.py:213-219`). Its removal is a recorded follow-up (AD-018 §7).
- F15 [Code] `RenderMesh._sync_geometry` per frame with moved vertices: 1-ring face and vertex normals,
  `recompute_bounds` over **all** vertices, partial uploads per moved vertex (`render_mesh.py:277-314`,
  `derived.py:305-307`). With edges shown, `edge_segments(mesh)` is rebuilt in full per dirty frame
  (`viewport.py:275-281`, AD-018 §7 extension B5a).

**Input.**

- F16 [Code] Occupied inputs (`build_default_bindings`, `bindings.py:107-182`): GLOBAL 1/2/3, Ctrl+Z, Ctrl+Y,
  Esc, W/E/R, T, X/Y/Z, Shift+X/Y/Z, Alt+A, C, Delete, Backspace, Ctrl+Backspace, D, Shift+D; mouse LMB
  (plain/Shift/Ctrl/Alt click), Alt+LMB drag, Alt+Shift+LMB drag, wheel up/down = Zoom. KNIFE context: Enter,
  E, RMB click, Ctrl+Shift+Z; plus plain V, hard-coded (not a binding) while a symmetric Knife session runs
  (`KNIFE_MIRROR_VARIANT_KEY`, `application.py:250`, `:1022-1024`; AD-SYM-03 slice 6c, `PROVISIONAL`; *since
  2026-10-28 a knife-context binding, `KnifeMirrorVariant`, AD-013 addendum 2026-10-28 K-1*).
  TOPOLOGY context: K, L, R. Symmetry Lab context: Shift+S, M, Shift+B
  (`experiments/symmetry_lab/lab_bindings.py:46-62`), with a start-up assert that they resolve to `None` in
  GLOBAL and KNIFE (AD-013 H2-R1). Artist Input Truth reserves, beyond these, F (frame), S (split),
  Shift+C, Shift+L, Shift+R, I, G, H (`tools/Input_Mapping_Tool/artist_input_truth.json`); it has **no**
  Soft Selection entry. Q is unbound by Artist decision (AD-013 addendum 2026-09-26, `:391`).
- F17 [Code] The window adapter translates only A–Z, 0–9, Tab, Esc, Space, arrows, Enter, Backspace, Delete
  (`pyglet_input.py:54-69`); `on_mouse_scroll` carries no modifiers (`main.py:207-211`,
  `pyglet_input.py:142-153`).

**The Symmetry Lab (runs the app path).**

- F18 [Code] Under BLOCK (the Lab default) the gate is fail-closed: every command outside `NON_OPERATION`
  and the declarations is refused visibly (`lab_app.py:125`, `:132-170`, `:293-…`; AD-013 G-2 amendment,
  which lists `NON_OPERATION` "exactly", `:933`). The Lab's fail-closed tests parametrise over every
  constant in `mirai.interaction.commands` (`test_app_lab_fail_closed.py:82-85`, `:184-218`), so a new
  command constant is covered automatically.

---

## 2. Q1 — Host for S2

### 2.1 Alternatives

| | Alternative | What `src/main.py` shows | Effect on the Symmetry Lab | Governance cost |
|---|---|---|---|---|
| **A** | **In the app as a `PROVISIONAL` capability, off by default, one toggle key** (WP-06 / AD-013 pattern) | Nothing new at start. O → status line, band points around the selection; W/E/R then move the falloff region. Soft off = today's code path | The Lab inherits the keys and the capability (same `Application`). Soft + symmetry is refused by `Application` at arm (§8). One Lab-side change: the soft setting commands join `NON_OPERATION` (they start no interaction and change no mesh, like X/Y/Z), else O is refused under BLOCK and soft cannot be switched off while symmetry is on. The Lab's fail-closed tests derive their expectations from `NON_OPERATION` and the command constants, so they need no edit (F18; read, not run) | No Core change (with Q2-D). AD-013: the Artist decision of 2026-10-08 is the explicit decision that puts an unvalidated capability on the Production path; capability, keys and look stay `PROVISIONAL` (I7, I8). A dated note in AD-013's G-2 amendment for the `NON_OPERATION` addition. No new gate writer (H2-R6 untouched). S2 docs: this AD, `src/main.py` docstring, ROADMAP §7 intake |
| B | **A second app-path Lab** (`experiments/soft_selection/…`, like the Symmetry Lab) | Unchanged | Unchanged | W/E/R must use soft ops, but nothing in `Application` lets a host influence how a transform begins. H2-R4 forbids the Lab `dispatch_command`, underscore members, `ToolManager` and transform arming; H2's core rule is "`Application` calls no experiment code" (`AD-013:500`). So B needs a new `Application` hook (a data hook "influence for the next gesture", or an operation factory) plus a new AD-013 addendum and review (H2-R6: a second host needs its own review). The weighted ops would still have to live in `src` (Application cannot construct experiment classes), and a host-computed influence cannot follow the hover target `Application` resolves at arm (F1) |
| C1 | App capability (as A), but **no default bindings**; enabled by a start option of `src/main.py` (or a `keymap.json` user layer) | Unchanged unless started with the option | Unchanged (no keys bound there) | As A, minus the `NON_OPERATION` note; plus a second start mode of a deliberately thin entry point (`main.py:72-80`) and a hidden capability the Artist must start specially |
| C2 | Playground | — | — | Excluded by the Artist decision of 2026-10-08 (validation in the Production viewport) |

### 2.2 Rejected alternatives

- **B is not used because** it needs a new `Application` hook and a new AD-013 H2 review to reach the same
  W/E/R gesture A uses directly, and it still puts the weighted ops into `src`.
- **C1 is not used because** "off by default" already keeps the default app unchanged; a start option adds a
  second way to run `src/main.py` for no further protection, and the Symmetry Lab's only cost under A is one
  constant.
- **C2 is not used because** the Artist decided validation in the Production viewport.
- **B′ (review F8) is not used because** it adds a second Lab, an AD-013 addendum and an H2-R6-style review to reach
  the same gesture. B′ = A's `src` code, no default bindings, settings written by a second app-path Lab through one
  read-only data field that the tool reads at `begin()`; unlike B it follows the hover target.

### 2.3 What A means for "experiment first" (AD-013 § Default Lifecycle)

Soft Selection is a new, unvalidated capability, so AD-013's default would be the Playground or an experiment.
S1 *was* the experiment (headless); the Artist decided on 2026-10-08 that S2 validates in the Production
viewport. That is the explicit decision AD-013 asks for. It promotes nothing: the capability stays
`PROVISIONAL` in `src/mirai`, the keys are an engineering proposal (not Artist Input Truth, I8), and promotion
(capability and UX separately, I7) is a later decision after the S2 verdict (§12).

---

## 3. Q2 — Core seam

### 3.1 Alternatives

- **A — Targeted Core change (AD-014 style).** `VertexTransformOperation` takes `params["influence"]`;
  the placeholder blend (F7) is replaced by weighted parameters per subclass (`w·Δ`, `w·θ`, Scale absolute
  for `w < 1` with the factor accumulated since `begin()`).
- **B — A small public Core hook** that weighted ops outside the Core use (e.g. a documented per-vertex
  step hook plus public access to the start snapshot and the accumulated update state).
- **C — The S1 ops as they are, moved to `src/mirai`** (subclasses of `MoveOperation`/`RotateOperation`/
  `ScaleOperation` using the Core privates of FINDINGS §4.1).
- **D — new: soft ops in `src/mirai` on the documented extension points only.** Subclasses of
  `VertexTransformOperation` (module-public, F10) that implement `_transform_position(pos, vertex_id, …)`,
  extend `_on_begin` with a super-call (read and validate `params["influence"]`, keep an own weight map and
  an own start snapshot), and — Scale only — extend `_on_update` with a super-call (accumulate the total
  factor, enforce one basis). Rotate uses the public `rotate_around_axis(pos, self.pivot, axis, w·θ)`;
  Move uses the same tuple sum as `MoveOperation` (`core/operations/move.py:110`); Scale copies the arithmetic
  of the private `ScaleOperation._apply` (`transform.py:418-435`). Snapshot, commit, cancel and the History
  command remain the Core's (`VertexTransformCommand`). The base never blends, because its own `_weights`
  stay `1.0` (F7).

### 3.2 Probe P-D [Probe]

Head mesh, seed = one vertex plus its one-ring (5 seeds), pivot = seed centroid, radius 0 and 1.0, both
metrics, 60 updates per gesture (random deltas; random angles about a fixed oblique axis; random per-axis
factors in a tilted orthonormal basis):

| Check | Result |
|---|---|
| D vs S1 ops (`weighted_ops.py`), positions after 60 updates and the History command's start/end maps, all 12 cases (3 ops × 2 metrics × 2 radii) | **bitwise identical** |
| D vs Core `MoveOperation`/`RotateOperation`/`ScaleOperation` at radius 0, same explicit pivot | **bitwise identical** (3 ops × 2 metrics) |
| D path independence, 1 step vs 60 steps (radius 1.0, euclidean, smooth) | Rotate 4.9e-15, Scale 3.1e-15 (float rounding, as FINDINGS L1) |
| Core private members referenced by the D classes (`_weights`, `_start_positions`, `_vertex_ids`, `_pivot`, `_mesh`, `_apply`) | **none** |

### 3.3 Assessment

| | Freeze impact | Core privates used from `src` | L3 radius-0 bit identity | L6 identity gestures | L5 basis | L4 axis | Cost for S2 | Promotion path |
|---|---|---|---|---|---|---|---|---|
| A | CORE_V1_FREEZE §7.1 exception in the loop every Move/Rotate/Scale gesture runs through, symmetric ones included (F7); needs the AD-014 argument "`w == 1` path byte-identical"; the absolute Scale evaluation is a visible deviation from the incremental contract (F9) | none | holds if the `w == 1` path keeps today's arithmetic (as S1 showed) | unchanged unless `_on_commit` changes for all transforms | the Core interface must state "one basis per gesture" when weights are given (today a new basis per update is accepted, FINDINGS L5) | unchanged | **high**: a Core change, its review and Core contract tests before the Artist has seen the semantics (scale formula, curve) — which S2 exists to decide | is the promotion |
| B | §7.1 exception (smaller than A) | the hook must expose start snapshot and accumulated update state — the soft API designed inside the Core | holds | unchanged | stated in the hook's docs | unchanged | medium-high | the hook is designed before its semantics are known and then again at promotion |
| C | none | **nine rows** (FINDINGS §4.1): `_on_begin` with a substitute context, wholesale `_on_update` override that bypasses the seam check, `_weights`, `_mesh`, `_vertex_ids`, `_pivot`, `_start_positions`, `_transform_position`, `_apply` — the first private-member coupling in `src/mirai` (F10) | holds (FINDINGS L3) | inherits the Core | soft Scale enforces it; the app path never changes it (F6) | the app path never changes it (F6) | lowest (move S1) | FINDINGS §4.1: E10 must be resolved before any promotion — C carries it into `src` unresolved |
| **D** | **none** | **none**; documented hooks (F8), public `pivot`, `rotate_around_axis`, `VertexTransformCommand`; one copied formula (Scale), pinned by a radius-0 identity test against `ScaleOperation` | **holds** (P-D, bitwise) | inherits the Core's `_on_commit` (same as plain transforms) | soft Scale enforces it; the app path never changes it (F6) | the app path never changes it (F6) | low (same class names, params and update kwargs as S1; the S1 suite ports with one helper change: `soft_context` hands the op a view of the influenced set, as most S1 tests already do, `test_weighted_ops.py:61-63`) | open, separate AD after the S2 verdict: keep D in `src/mirai`, or fold the weighting into the Core (A) |

What D still depends on, stated so it is not hidden:
- the base keeps `_weights` at `1.0` (F7). If the Core ever fills them (that is A), D must go in the same
  change — which is exactly the promotion decision;
- the base loop passes `vertex_id=` to `_transform_position` — a documented Core contract since AD-SYM-02
  (CORE_V1_FREEZE §7.1, entry 2026-09-24);
- the copy of `ScaleOperation._apply`; the radius-0 test fails loudly if the Core formula changes
  (AD-014 changed it once).

### 3.4 Rejected alternatives

- **A is not used for S2 because** it changes the frozen loop every Move/Rotate/Scale gesture runs through
  for a capability the Artist has not yet seen; CORE_V1_FREEZE §1/§7 asks for a concrete requirement, and the
  S2 verdict is what turns "soft selection exists" into one. It stays the leading candidate for promotion.
- **B is not used because** it is a Core change too, and its shape depends on exactly the semantics S2 is
  meant to settle (absolute Scale, basis contract), so it would be designed twice.
- **C is not used because** it makes `src/mirai` the first Production code coupled to Core private members
  (the nine rows of FINDINGS §4.1) and to a seam-check bypass, which FINDINGS says must be resolved before
  promotion; D resolves it at about the same cost with bitwise-equal results.

### 3.5 FINDINGS §5 items touched here

- §5.5 (identity gestures): D behaves as the Core (History entry for a visually empty Rotate/Scale, L6). S2
  keeps that; the question stays open for promotion.
- §5.6 (basis contract): on the app path one basis per gesture is already the case (F6); D enforces it in
  the soft Scale. A Core interface statement is only needed under A.
- §5.7 (changing axis): no Production tool changes the axis mid-gesture (F6). Whether the contract should
  *say* "constant axis" is a question for A only.
- §5.10 (radius-0 identity with the tool's pivot): S2 keeps L3 as an op-level test with the pivot handed to
  both ops explicitly (as S1 and P-D do). On the app path the plain tools use the Core's default pivot
  (centroid in set iteration order), the soft tools the seed centroid (E7); a last-bit difference there is
  invisible and is not an S2 requirement.

---

## 4. Q3 — Influence channel and state

### 4.1 Who computes the influence

**Proposal: the tool, in `begin()`.** `Application` adds the sticky soft settings to the begin payload
(`"soft": settings` or `None`, next to `"space"`, F1). `TransformTool._on_begin` / `MoveTool._on_begin`,
when `soft` is set:
1. take the seeds = `vertex_ids` (= `_transform_target`: the selection, else the hovered element — the same
   vertices the plain tool would move, S1 E3);
2. compute `compute_influence(mesh, seeds, radius, metric, curve)` from the current (= start) positions (E2);
3. for Rotate/Scale pass `pivot = primary_pivot(seeds)` (E7);
4. build the context with `_VertexSelectionView(influence keys)` and `params = {"influence": …, "pivot": …}`
   and create the soft op (Q2-D);
5. report the influenced set as the affected set (`moves` / `vertex_ids`), so `on_vertices_moved` and
   `_cancel` cover every moved vertex (F1). The Move anchor stays a seed (`min(seeds)`, F5), so the
   screen→world mapping is the plain Move's.

Not used: **`Application` computes the influence and passes it in** — it would put falloff knowledge into the
orchestrator, and the tool has to branch for the soft op anyway. **The operation computes it** — the influence
system is outside the Core by CORE_V1_FREEZE §4 and V1_CORE §6 (replaceable strategy), and under D the op
lives in `src/mirai` but should stay a pure "weights in, positions out" unit, as S1 tested it.

### 4.2 Channel

**`params["influence"]`** (`{VertexId: w}`, `0 < w ≤ 1`), like `pivot` and `symmetry` (AD-SYM-02 §2.2: the
generic `params` channel, no new field on `OperationContext`). The op refuses a missing map, weights outside
`(0, 1]`, a vertex set that differs from the map's keys, and `params["symmetry"]` (§8), all at `begin()` before
anything moves (S1 L10, extended by the key-set check that D needs).

- **A typed field on `OperationContext` is not used because** it is a Core change (`operation.py:56-73`) with
  no benefit over the existing channel.
- **Influence in `Selection` is not used because** E1 forbids it.

### 4.3 Where the settings live

**`Application`, as one small sticky value** (working name `SoftSettings`: enabled, radius step, metric,
curve; frozen, replaced as a whole), with the semantics of the axis constraint (F2): survives commit, cancel,
re-arm and Undo; read once per gesture at `begin()`; a change during a running gesture changes the state and
posts a status line, and applies from the next gesture. *(Engineering proposal; whether a mode switch should
reset it is left to the Artist.)* *(2026-10-22: except the radius, which a running Soft gesture takes live — see
"Live radius during a running gesture".)*

- **Tools are not used because** they are re-instantiated per activation (F4).
- **`DisplayState` is not used because** it is view state; soft settings change what a gesture does.
- **The Viewport is not used because** it is passive (Core → Viewport only).

**Radius unit for the test.** S2 needs some unit to run. Proposal: the S1 probe's unit, a fraction of the
mesh's bounding radius (`probe_cost.py:142-148`), with a short step list such as the probe's 5 / 15 / 30 %,
because reference-PC numbers exist for exactly those (FINDINGS §2.2). This is a **test setting, not the
default of FINDINGS §5.4**, which stays an Artist question the S2 test is meant to inform. Note:
`mesh_center_and_radius` scans every vertex with `math.dist` (`mesh_geometry.py:44-46`), so it should run
once per mesh state (e.g. on toggle and after topology changes), not per move; its cost on the reference PC is
unmeasured (*(Reading)*: by FINDINGS R6, ~928 × 3.2 µs ≈ 3 ms on the body mesh).

### 4.4 Is "transient at `begin()`" (E2) enough once the viewport shows weights? (FINDINGS §5.2)

**Yes, for S2.** The preview (§5) is a second, display-only evaluation of the same pure function; it is never
fed into the op. Before a gesture nothing moves between the preview and `begin()` (positions change only
through gestures, Undo/Redo, topology commands and a host's `apply_mesh_change`, each of which notifies the
Viewport and so triggers a recompute), so both agree; an S2
test can pin `preview == influence at begin`. During a gesture the overlay shows the op's weights (fixed since
`begin()`) at the live positions and never recomputes.

---

## 5. Q4 — Minimal visualization

### 5.1 Alternatives

| | Alternative | `src/viewport` change | Assessment |
|---|---|---|---|
| **a** | **Banded point layers**: a `GLPointOverlay` subclass with a few band layers (e.g. four bands over `0 < w < 1`, warm → cold), attached with `Viewport.add_overlay` (F12) | **none** | The H1 precedent (Symmetry Lab markers). Data is headless: weights → band → `mesh.vertex_position`; positions follow the drag because `on_vertices_moved` already makes `sync` call the overlay. Seeds keep the existing selection look. Cost per move: one `set_points` per band over ≤ 112 points (*(Reading)*, measured by the S2 probe, §7) |
| b | New tool layers through `set_tool_overlay` | `overlay.py` / `gl_point_overlay.py` layer additions | `set_tool_overlay` replaces every tool layer at once and the Knife writes it (F13): two writers would clear each other's layers; tool layers also mean "during a modal session", while the soft preview shows when idle |
| c | Per-vertex colour attribute on the mesh (re-use `highlight_flags` or a new attribute + a fragment-shader mix) | `RenderMesh` layout, `GLRenderStore` shader, a new Viewport setter | This is the face tint the Artist rejected for the selection (F14), on a pipeline whose removal is already planned; the driver currently drops the attribute. Highest cost and against the direction of an Artist verdict |
| d | Edge lines coloured by band (`FlatColorLayers` subclass) | none | Visible only while edges are shown; an edge between two bands has no single colour |

**Preview scope** *(engineering proposal)*: from the selection only, recomputed when the selection, the mode,
the settings or the mesh change; no preview from the hover target (hover changes are the most frequent event,
and on the reference PC a hover change on the body mesh already costs ~9.5 ms in the Symmetry Lab measurement,
WP-SYM-LAB-03 plan A3). For a hover-armed gesture the bands appear with the first motion.
*(2026-10-22: superseded for the hover target - see "Hover preview and display modes"; the selection still wins.)*

**Wiring:** the overlay class lives with the soft code in `src/mirai`; `Application.init_scene` gets one more
pass-through type parameter (`soft_overlay_type=None`, the E17 pattern of `point_overlay_type`,
`application.py:493-555`), and `src/main.py` passes the GL class in `GL_TYPES` (`main.py:118-124`). The
Viewport stays unaware of soft selection.

### 5.2 Rejected alternatives

- **b is not used because** the tool layers have one writer (the Knife) and are replaced as a whole.
- **c is not used because** of its cost: a `src/viewport` layout and shader change on a pipeline that is slated
  for removal, whose attribute the driver currently drops (F14). The Artist's REJECT of the selection tint does
  not cover influence; whether a tint would read differently there is a question for Manu in S2c.
- *(Added with review F11, for S2b)* Two alternatives were missed: face bands via `GLTriangleOverlay` /
  `FlatColorLayers` (depth-tested like the B5b face highlight, no `RenderMesh` change; ambiguous where a face spans
  bands), and, for hover-armed gestures, showing the bands once at arm (≤ 2.2 ms on the reference PC by FINDINGS
  R10) instead of per hover change.
- **d is not used because** it depends on the edge display mode and is ambiguous between bands.

Band count, colours and point size are `PROVISIONAL` look values for the S2 handoff. Points ignore depth
(F12), so influenced vertices on the far side stay visible through the mesh, as selected points do today —
one thing to watch in S2c at large radii.

*Note 2026-10-14 (AD-SYM-04 slice SS3, D-5, [note](AD-SYM-04-SYMMETRY-IN-PRODUCTION-APP.md#implementation-note-2026-10-14-slice-ss3)):*
under a symmetry definition the bands show the symmetric field, both sides, with the same triggers and the same
"preview == the op's weights at `begin()`" rule; a selection symmetric Soft refuses shows none. The look is unchanged
(`PROVISIONAL`). Cost per §7: the preview reuses the app's symmetry report (keyed by the geometry); the reference-PC run of
the symmetric `soft_w_sym` rows is open.

*Note 2026-11-03 (GUI Phase A3, W1a - Decision Manu 2026-11-03; [AD-028 addendum](AD-028-SKELETON-AND-SKINNING.md#addendum-2026-11-03-the-weight-view-gui-phase-a3-w1a)):*
the display has a second owner besides the preview and a running op. The ownership rule is now: **a running op owns
the display; else, while the weight view is on, the face shading shows the current bone's share and the preview shows
nothing; else the preview.** Still one routing point (`_soft_show`) and two sinks with only one non-empty; the weight view
sits inside `_soft_preview_refresh`, so an op's end hands back to it. With the view off, when and how the preview is
computed is unchanged. The face-shading sink places its triangles on the shown deformed cage (pose, else morph mix)
when there is one (`set_cage_source`); the bands' points sit on the shown cage too since 2026-11-17 ([MODELING_ON_DEFORMED_SURFACES §16](../design/MODELING_ON_DEFORMED_SURFACES.md#16-decided-slice-picking-on-the-posed-surface-for-setting-weights-manu-2026-11-17): `follows_cage`); the field is still computed on the rest mesh.

---

## 6. Q5 — Minimal S2 controls

### 6.1 Keys (`PROVISIONAL`, decided 2026-10-10; engineering keys, not Artist Input Truth)

| Function | Input → command | Conflict check (F16, F17) |
|---|---|---|
| Soft Selection on / off | **O** → `SoftToggle` | Free in GLOBAL, KNIFE, TOPOLOGY, Symmetry Lab; no Artist Truth entry uses O. In the adapter map. **History (review F7):** O was the default display key until WP-06 B5a moved it to D ("D statt O"); Manu chose O for Soft knowing that ("O passt erstmal"). Two Production tests pinned O unbound; they now say "O is not a display key" and keep their display-key assertions. |
| Radius one step larger / smaller | **Shift + wheel up / down** → `SoftRadiusUp` / `SoftRadiusDown` | Replaces the earlier Up/Down proposal. `Input("wheel","UP",{"shift"})`; the window reports "Shift held" with the wheel event (`wheel_input` in `src/main.py`). One notch = one step, clamped at both ends, no wrap. Never zooms, also with soft off. Direction (up = larger) and the horizontal-scroll fallback are to be confirmed in Manu's test. |
| Curve smooth ↔ linear | **Shift+O** → `SoftCurveCycle` | Free everywhere. "muss ich testen" → `PROVISIONAL`. |
| Metric euclidean ↔ geodesic | **Ctrl+O** → `SoftMetricCycle` | Free everywhere. Ctrl+O is the common "Open" convention; Artist Truth keeps `application.load` deliberately unbound (rule 4), so there is no conflict today (review F12; Alt+O would be the alternative). "muss ich testen" → `PROVISIONAL`. |

*(2026-10-11, S2d: three more commands and inputs — Ctrl+wheel up/down = `SoftCurveShapeRounder` / `SoftCurveShapeSharper`, Alt+O = `SoftBandsToggle`; Shift+O now cycles six curves. See "S2c verdict". Alt+O is the key §6.1 named as the alternative to Ctrl+O; with Ctrl+O kept for the metric, it is now the bands switch.)*

Five commands for five inputs (F12): a binding carries the meaning, so a `keymap.json` rebind never has to know a
direction (AD-013 I2). Behaviour: sticky like X/Y/Z (F2); allowed while W/E/R/T is held (state only: it applies to
the next gesture, **or to the current one if it is armed and has not begun** — F13); inside a Knife session the keys
go to the Knife context first and do nothing, and so does Shift+wheel. Holding a key does not repeat: one step per press.
Each press posts one status line with the full state (E8). Five command constants in `mirai.interaction.commands`,
five defaults in `build_default_bindings()`, re-bindable through `keymap.json` (I4/I5).

Symmetry Lab check: none of the proposed inputs is Shift+S, M or Shift+B, so the Lab's start-up assert and
T-R1a (GLOBAL/KNIFE equal `build_default_bindings()` after Lab start-up) hold unchanged.

### 6.2 Rejected alternatives

- **B (Maya's soft-select key) is not used because** Shift+B is the Symmetry Lab's E5 key; exact modifier
  matching keeps them apart, but one letter would carry two unrelated meanings in the Lab.
- **Up/Down are not used because** the Artist chose Shift+wheel (2026-10-10). (The wheel needed modifier tracking
  in the window — `on_mouse_scroll` carries none (F17) — which `main.py` already has for the Knife's Shift,
  `main.py:146-156`; the plain wheel stays Zoom.)
- **`[`/`]` and `+`/`-` are not used because** the adapter does not translate them (F17), so S2 would change
  `pyglet_input`, and their position depends on the keyboard layout.
- **Digits 4–9 are not used because** they sit next to 1/2/3, which switch the mode and clear the selection
  (`application.py:608-621`), and V1_SPEC §2 reserves 4 for Object mode.
- **Hold-key + drag for the radius (Maya-style) is not used because** it is a new gesture; AD-013 A3 is open
  beyond Transform.
- **Q is not used because** the Artist unbound it deliberately (AD-013 addendum 2026-09-26).
- **V is not used because** it is the symmetric Knife's hard-coded mirror-variant key inside a session (F16);
  outside a session it would be free, but one letter would again carry two meanings.

---

## 7. Q6 — Viewport cost of a soft drag on the reference PC (FINDINGS N5)

### 7.1 What is known

- Operation share per update on the reference PC ≤ 0.67 ms; influence once per gesture ≤ 2.2 ms
  (FINDINGS R1, R10, §2.2).
- Symmetry Lab, reference PC, a symmetric W drag with **12** moved vertices: transform step + Lab overlays
  p95 0.40 / 0.86 ms, the app's own remaining `viewport.sync` p95 1.04 / 1.44 ms (head / body;
  WP-SYM-LAB-03 plan A3). That bar (p95 ≤ 8 ms per move) excluded the app's own sync.

### 7.2 Probe P-V [Probe] — container, **not the reference PC**

A plain W drag of exactly the influenced vertex set (same seeds as the S1 probe: front-most vertex + one-ring;
the influenced counts match FINDINGS §2 exactly), 200 moves through `Application.pointer_motion`, then
`viewport.sync()` per move (TraceStore: CPU side only, no upload, no draw). The weighted op is not in it (its
share is FINDINGS §2), and neither is a band overlay. Whole move (step + sync), ms:

| Asset | radius | metric | moved | p95, edges hidden | p95, edges shown |
|---|---|---|---|---|---|
| head (326 V) | 5 % | euclidean / geodesic | 9 / 9 | 0.42 / 0.35 | 0.65 / 1.01 |
| head | 15 % | euclidean / geodesic | 36 / 30 | 0.73 / 0.70 | 1.46 / 1.28 |
| head | 30 % | euclidean / geodesic | 68 / 61 | 1.17 / 1.02 | 1.74 / 1.91 |
| body (928 V) | 5 % | euclidean / geodesic | 18 / 10 | 0.79 / 0.97 | 1.36 / 1.33 |
| body | 15 % | euclidean / geodesic | 76 / 28 | 2.06 / 0.98 | 2.14 / 2.94 |
| body | 30 % | euclidean / geodesic | 112 / 107 | 1.57 / 2.53 | 2.84 / 2.30 |

Run-to-run spread in the container is up to ~2× per cell (FINDINGS N3); orders of magnitude are what counts.
A `cProfile` run (body, 30 %, euclidean) puts almost all of the per-move time into `viewport.sync`:
`RenderMesh._sync_geometry` (1-ring face/vertex normals, the per-vertex partial updates and the O(V)
`recompute_bounds`, F15) and, with edges shown, an equal share for the full `edge_segments` rebuild; the
transform step is ≈ 10 %.

*(Reading, not measured)*: with the 3–5× container → reference-PC factor seen for the update columns
(FINDINGS R1) and ≈ 5× in WP-SYM-LAB-03 A3, the worst rows land around **8–15 ms** per move on the reference
PC — at or above the 8 ms bar, mostly in **existing** per-move viewport work that any W drag of ~100 vertices
pays today. Soft Selection makes large moved sets the normal case.

### 7.3 Proposed measurement (S2, reusing the Symmetry Lab probe approach)

A headless probe in `experiments/soft_selection/` (reads `src` only, like `probe_cost.py`), built like
`experiments/symmetry_lab/probe_drag_cost.py`: `Application` + `init_scene` (TraceStore) + the soft band
overlay attached as in the window; everything through the public entry points (`pointer_*` clicks for the
selection, `key_press` for O / radius / metric / curve and W/E/R, `pointer_motion` × N, `key_release`),
`viewport.sync()` after every move. Output to paste into the chat, per asset × radius step × metric × W/E/R:

- **per move** p50 / p95 / max: whole move, transform step, `viewport.sync` (incl. the band overlay);
- **once per gesture:** the first move (`begin` incl. influence) and the commit frame;
- **preview:** a selection change and a settings change with soft on (influence + bands);
- edges hidden and shown.

**Bar** *(engineering proposal)*: whole move (step + sync) p95 ≤ 8 ms on the reference PC — stricter than
A3, because soft enlarges the app's own share. Gesture start, commit frame and preview are reported, not
gated. **Gate:** Manu runs it on the reference PC before the practical test (S2b → S2c, §10). If the bar is
missed, the fix is a viewport question (e.g. bounds or edge segments per move), decided separately, not a
reason to change the soft semantics.

Not measured, as in A3: GPU upload and draw. If S2c feels slow although the probe passes, a window-side frame
timer is the follow-up.

- **Measuring only in the window is not used because** the reference PC is reachable only through Manu, and a
  headless one-command probe gives comparable numbers across machines (the A3 precedent).

---

## 8. E3 — Soft + Symmetry contact points (named, not designed)

*Superseded 2026-10-14 (AD-SYM-04 slice SS2):* items 1 and 2 are gone — symmetric Soft runs; `Application` refuses only what
`soft_selection.symmetric` refuses at `begin()` (a seed without partner; seeds on both sides or only on the seam, `PROVISIONAL` —
these two lifted the same day by Manu's answer, AD-SYM-04 SS2 addendum).
Item 3 is designed (AD-SYM-05), item 4 unchanged. The text below is kept as written.

1. **`Application`, at `begin()` (authoritative; review F2).** Soft on while `mesh.symmetry_definition is not None`
   → refused visibly where the settings are read, at the first motion: status line, `_transform_end`, no history,
   mesh unchanged (the path of `SeamConstraintError`, `application.py:1591-1598`), in MARK and BLOCK alike. This
   covers W armed → O → motion. **At arm** the same check gives early feedback at the key press (status line,
   nothing armed). `src/main.py` never sets a definition (T-G3b), so Production never reaches it; the Symmetry Lab does.
   *Note 2026-10-14 (AD-SYM-04 slice A1): the app now sets definitions with its own Shift+S command, so Production
   reaches this refusal too; the rule itself is unchanged (pinned for the app in `tests/test_application_symmetry_cycle.py`).*
2. **The soft op (backstop).** `params["symmetry"]` present → `ValueError` at `begin()` before anything
   moves, as S1 E9; the soft ops declare no symmetry support (`supports_symmetry` stays `False`, the
   `Operation` default, `operation.py:88`). Under Q2-D they do not inherit the seam machinery of
   `_PivotTransformOperation` (`transform.py:298-366`), so nothing is bypassed.
3. **The shared Core loop.** Symmetry (`vertex_id` → category in `_transform_position`) and the soft
   placeholder (`_weights`) meet in the same per-vertex loop (F7; AD-SYM-02 §1 "genau eine Stelle"). Under
   Q2-D soft does not use the placeholder, so the two do not touch in S2. Under Q2-A they would share the loop,
   and the combination would have to be refused or designed there.
4. **The Symmetry Lab gate.** The soft setting commands join `NON_OPERATION` (§2.1). Not adding them would
   refuse O under BLOCK (fail-closed, F18), so soft could not be switched off while symmetry is on.

Mirrored influence, seam vertices with `w < 1` and every other part of a symmetric soft gesture
(FINDINGS §5.8) are out of scope.

---

## 9. Recommendation

| Q | Recommendation | Main reasons |
|---|---|---|
| Q1 | **A** — in the app, `PROVISIONAL`, off by default, O toggles | The Artist decided validation in the Production viewport; no new `Application` hook, no AD-013 H2 review, no Core change; soft off is today's code path; the Symmetry Lab needs one constant |
| Q2 | **D for S2** — soft ops in `src/mirai` on the documented extension points; **no Core change**. A (Core) vs. keeping D is decided in its own AD after the S2 verdict | Bitwise equal to S1 and, at radius 0, to the Core (P-D); no private Core member in `src` (resolves FINDINGS E10 instead of carrying it); the frozen loop stays untouched until the Artist has judged the semantics |
| Q3 | Tool computes the influence at `begin()` from the seeds; `params["influence"]`; sticky `SoftSettings` in `Application` (axis-constraint semantics) | Mirrors existing patterns (`space`, `pivot`, `symmetry`, `_axis_constraint`); E1 and E2 hold unchanged |
| Q4 | **a** — banded points via `add_overlay`, preview from the selection, op weights during the gesture | No `src/viewport` change, the H1 precedent, no return of the rejected tint |
| Q5 | O, Up/Down, Shift+O, Ctrl+O (+ optional Ctrl+Shift+O) | All free in every context incl. the Lab and the Artist Truth; in the adapter map; one letter for everything soft |
| Q6 | The app-path probe of §7.3, run on the reference PC before the practical test | P-V suggests the bar may be missed at 30 % on the body mesh, mostly in existing viewport work |

---

## 10. Sketch of the S2 slice cut (not a handoff)

- **S2a — capability on the app path, headless.** `src/mirai/soft_selection/` (influence from S1 incl. the
  `math.sqrt` form; the three soft ops per Q2-D); tool wiring (§4.1); `SoftSettings` in `Application`, the four
  commands and bindings, status lines, the arm-time refusal (§8.1); Symmetry Lab `NON_OPERATION` + dated
  AD-013 note. Tests: the S1 op suite ported (incl. radius-0 bitwise identity with an explicit pivot, path
  independence, lifecycle, Selection untouched); app tests: soft off ≡ today, one History entry per gesture,
  exact cancel, `on_vertices_moved` covers the influenced set, the Move anchor is a seed, keys sticky and
  applying from the next gesture, E3 refusal visible and side-effect free. The S1 experiment stays as the
  record; its suite stays green.
- **S2b — window + measurement.** Band overlay and preview (§5), the `soft_overlay_type` pass-through,
  `src/main.py` passes the GL class; the probe of §7.3; Manu runs it on the reference PC. **Gate** before S2c.
  *(2026-10-11, built, `PROVISIONAL`, no new insight claimed.)* As §5 Q4-a: headless `SoftBands`
  (`src/mirai/soft_selection/bands.py`, four equal bands over `0 < w < 1`, seeds excluded) + `GLSoftBandOverlay`
  (`gl_bands.py`, a `GLPointOverlay` subclass attached with `add_overlay`); `Application` pushes the weights and sets
  `dirty`, once per triggering event (selection, mode, soft settings, scene load, Undo/Redo, topology / mesh change,
  gesture end), never from hover or per move; during a gesture the overlay shows the op's own weights (fixed at
  `begin()`) at the live positions; a hover-armed gesture computes its bands once at arm (F11); soft off / empty
  selection / symmetry definition show nothing. No `src/viewport` or `src/core` change. The probe
  (`experiments/drag_cost/probe_drag_gl.py`, scenario `soft_w`) reports the §7.3 rows on the GL backend; container
  numbers in its README, all rows under the 8 ms bar there; the reference PC decides. Colours and point size are
  `PROVISIONAL` look values (S2c).
- **S2c — Artist practical test (Manu).** Head and body: soft on/off, the radius steps, euclidean vs geodesic
  (finger/lip effect M1/M2, grid diamond M4), smooth vs linear, W/E/R with constraints; the look of the bands;
  optionally the scale formula. Verdicts per item; the defaults (metric, curve, radius unit and steps, scale
  formula) are decided by Manu there.
- **Docs per slice:** `src/main.py` docstring, FINDINGS/README pointers, this AD's status. (ROADMAP §7 intake entries were dropped 2026-10-14: log frozen in `WP-06_INTAKE_LOG.md`, AGENTS.md §4b.)

After the verdict (not part of S2): the promotion AD (Q2-A vs keeping D, plus the fate of the Core's
`_weights` placeholder), Artist Input Truth entries for the keys if they are kept.

---

## 11. FINDINGS §5 — where each question is addressed

| §5 item | Here | State after this AD |
|---|---|---|
| 1 Core seam | §3 | proposed for S2 (D); promotion seam open |
| 2 Influence channel | §4.1, §4.2, §4.4 | proposed |
| 3 Defaults (metric, curve, scale formula) | §6 (the switches) | metric **geodesic**, curve **Smooth** (verdict 2026-10-11); scale formula unchanged |
| 4 Radius (unit, setting, scope) | §4.3, §6 | setting and scope proposed; steps KEEP, max raised to 200 % (verdict 2026-10-11); unit not questioned (percent of the bounding radius) |
| 5 Identity gestures | §3.5 | unchanged for S2; open for promotion |
| 6 Basis contract | §1 F6, §3.5 | answered for the app path; Core wording only under A |
| 7 Changing rotation axis | §1 F6, §3.5 | answered for the app path (no tool does it) |
| 8 Symmetry combination | §8 | refused; contact points named |
| 9 Cost on the reference PC | §7 | measurement specified; `math.dist` in `src` is a separate follow-up (§12) |
| 10 Radius-0 identity with the tool's pivot | §3.5 | op-level test kept; app-path identity not required for S2 |

---

## 12. Not decided here / follow-ups

- ~~Defaults for metric, curve, scale formula, radius unit and steps — Artist questions for S2c.~~ Answered by the S2c verdict (2026-10-11), see "S2c verdict"; the radius *unit* was not questioned.
- ~~The promotion seam (Q2-A vs D) and the Core's `_weights` placeholder — own AD after the S2 verdict; owner, trigger,
  criteria and default: §13 F4.~~ *Updated 2026-10-11 ("Promotion decision"): the capability is promoted; the Core seam
  (weighting into the Core, Way 2) moves **together with symmetric soft selection**. Owner: the symmetric-soft work
  package. The F3 tripwires stay until then; Q2-D stays as built.*
- Symmetric soft selection (FINDINGS §5.8) — now also the vehicle for the Core move (see above).
- ~~Changing the radius during a running gesture (would need a re-evaluation from the start snapshot) — an idea Manu keeps for later (S2c verdict, `docs/future_ideas/TRANSFORM.md`).~~ Built 2026-10-22 ("Live radius during a running gesture").
- A curve shape editor with the GUI (verdict row 2; `docs/future_ideas/UI_UX.md`); soft-selection tests on higher-resolution meshes.
- Tweak and other consumers V1_CORE §6 names.
- **Separate follow-up (not part of S2):** a `math.dist` audit in `src` (FINDINGS §5.9, R6). New data point
  from this AD: `mesh_center_and_radius` (`mesh_geometry.py:44-46`) calls it once per vertex.
- Whether points through the mesh (depth off) stay readable at large radii — observe in S2c.
- *2026-10-12:* signed (negative) weights explored in [`experiments/mehlsack_lab`](../../experiments/mehlsack_lab/README.md) (Discovery, not part of the capability; `src` unchanged).
- *2026-10-13:* Mehlsack Lab Slice 1: signed weights **KEEP in the lab** (Manu's verdict; Discovery, no promotion). Slice 2a tries a per-vertex surface tint for the *influence* lab-locally (lab overlay, no `RenderMesh`/shader change) — relates to §5.1 c and F14, which rejected the tint for the *selection*; whether it reads differently for influence is the lab's open question.

---

## 13. Review

Independent review: [`docs/archive/soft_selection/reviews/AD-020_REVIEW_CLAUDE_001.md`](../archive/soft_selection/reviews/AD-020_REVIEW_CLAUDE_001.md)
(archived, not edited). Verdict: ACCEPT WITH CHANGES, two blockers. One resolution per finding (S2a, 2026-10-10):

| # | Resolution |
|---|---|
| **F1** (BLOCKER) cost proxy misses `GLRenderStore.update`'s O(moved × V) patch | **Handled by WP-VIEW-PATCH-01** (parallel, `src/viewport`; not touched here). It is a pre-existing Production defect independent of Soft Selection. Consequences taken into this AD: the 8–15 ms reading of §7.2 and the matching German sentence are superseded (the review measured p50 30.7 ms body/30 % with the GL store against 2.1 ms with `TraceStore`); the S2b probe must drive the window's GL backend and report `GLRenderStore.update` separately; the viewport patch is a precondition of S2c. |
| **F2** (BLOCKER) refusal bypass: W → O → motion | **Resolved (E7).** `Application._transform_step` refuses Soft + symmetry just before `begin_current_interaction` (status line, `_transform_end`, no history, mesh unchanged), in MARK and BLOCK; the arm-time check stays as early feedback (§8.1). The soft ops keep the `ValueError` backstop for any other host. Tests: `tests/test_application_soft_symmetry.py` (incl. the tool-level backstop), `experiments/symmetry_lab/tests/test_app_lab_soft_selection.py` (W/E/R armed → O → motion, MARK and BLOCK; O → W; O allowed under BLOCK). |
| **F3** "documented extension points" overstates D | **Resolved.** D is *protected-hook subclassing (template method) of an unexported Core base class* (`VertexTransformOperation`): no private state, no private helper, but a de-facto contract on the hooks. The eleven dependencies and how each is pinned (all in `tests/test_soft_selection_ops.py` unless noted): (1) base keeps `_weights` inert → "base never blends" closed-form tripwire for all three ops; (2) base loop passes `vertex_id=` and the update kwargs → the whole ported suite; (3) copy of `ScaleOperation._apply` → radius-0 bitwise identity (also with a basis); (4) copy of Move's tuple sum → radius-0 identity; (5) base `_on_begin` reads target/selection.vertices/pivot only → lifecycle + stale-ID tests; (6) base `_on_update` iterates exactly the view → influence-covers-entry test; (7) `_on_commit` and `description` → description tripwire; (8) `supports_symmetry` False → symmetry-refusal test; (9) `pivot` property → pivot tripwire; (10) own attribute names carry the `_soft_` prefix → AST scan for Core privates; (11) importability of `VertexTransformOperation` from `core.operations.transform` → every import in the suite. Dated docs-only line in `CORE_V1_FREEZE.md` §7.1: no Core change, but `src/mirai/soft_selection` consumes these hooks. §7's "public APIs" wording read as "without a Core change" (CORE_V1_FREEZE §1). |
| **F4** promotion AD has no owner, trigger, criteria | **Resolved** (taken from the review, §12): *Owner:* the WP-SOFT-01 slice after S2c. *Trigger:* S2c KEEP, or a second consumer named by V1_CORE §6 (Tweak), or symmetric soft (FINDINGS §5.8). *Criteria:* symmetric soft needs the shared Core loop (§8.3) → argues for Q2-A; a second consumer → A or a public hook; otherwise keep D. *Default if undecided:* D stays `PROVISIONAL` and the capability stays off by default. The tripwires of F3 keep the dead `_weights` placeholder from being revived unnoticed meanwhile. |
| **F5** §2.3 overstated the 2026-10-08 statement | **Resolved.** The 2026-10-08 statement exists in the repo only as this AD's second-hand quote. Manu's answer to Q1 (A1, 2026-10-10) is the explicit AD-013 decision; it covers exactly: Soft Selection may run in `src/main.py` for S2, off by default, with `PROVISIONAL` keys and look, as an unvalidated capability; **no promotion** (capability and UX are promoted separately, I7, after the S2c verdict). Logged in ROADMAP §7 intake. |
| **F6** `NON_OPERATION`: change the table, give the right reason | **Resolved (E9).** AD-013's G-2 table has a new group "soft settings" (the five commands, gate path `key_press`; the wheel path is gated the same way), dated 2026-10-10 and decided with this AD. Reason: classification — state for the next gesture like the constraints, no interaction, no mesh. No Limit of G is lifted and no writer added, so no second H2 review. Without the entry O would be refused under BLOCK ("Befehl nicht koordiniert"), escapable via Shift+B/Shift+S — a nuisance, not a trap. Interaction with F2 taken: membership opens the bypass under BLOCK unless the refusal is at `begin()`, which it is. |
| **F7** O was vacated on purpose; two tests pin it unbound | **Resolved.** History named in §6.1; Manu chose O knowing it (A2). `tests/test_input_binding.py` and `tests/test_display_modes.py` were rewritten to "O is not a display key" (their D/Shift+D assertions kept; the O assertion kept as "not a display command" plus the new binding). |
| **F8** Q1-B rejected against an influence hook only | **Resolved.** Row **B′** added to the record: A's `src` code, no default bindings, settings written by a second app-path Lab through one data field (follows the hover target). Not used because it adds a second Lab, an AD-013 addendum and an H2-R6-style review to reach the same gesture; A's off-by-default keys do the same job more cheaply, and the Artist asked for the Production viewport. A stays. |
| **F9** one source for the world radius; overlay update contract | **Resolved (E3).** `SoftSettings` holds the radius in world units, computed on switch-on, on a step change and on scene load, and read unchanged by the tool (`tests/test_application_soft_selection.py`: tool influence == `compute_influence(settings.world_radius…)` bit for bit). For S2b: `Application` pushes the weights (selection preview, or the op's weights at `begin()`) into the overlay and sets `dirty`; the overlay never computes influence; test "preview weights == op weights at `begin()`". |
| **F10** D changes S1's stale-ID contract | **Resolved (E2).** Stale IDs are filtered (map and view) before the key-set check and before `super()._on_begin`: L10 kept. The S1 op suite ported with all 59 tests (56 + the 3 stale-ID ones), plus the D-specific additions of F3. |
| **F11** Q4 (NIT) | **Taken into S2b**: a headless band object (weights → bands → positions, testable without GL) with the `GLPointOverlay` subclass as its sink through `soft_overlay_type`; §5.2 c reworded to the cost reason; face bands and bands-at-arm recorded as alternatives (§5.2). |
| **F12** Q5 details (NIT) | **Resolved.** Five commands (§6.1); Ctrl+O vs "Open" recorded, Alt+O named as the alternative (unverified); "one step per press"; the stronger reason against V (a GLOBAL V binding would break the symmetric Knife's variant key, `_knife_key` reads V only when `command is None`). |
| **F13** smaller corrections (NIT) | **Resolved.** `"power"` Scale checked bitwise against S1 (ported suite); Move's tuple sum named as a second trivial copy (F3 row 4); `MoveTool` hands the op no `pivot` (Move is pivot-independent), only the influence — and `"symmetry"` when a definition is set; "armed but not begun takes the new value" corrected in §4.3/§6.1; environment note: use `python -m pytest`, and `libegl1` for the full counts (without it 35 environment skips); S2 can answer the *steps* of FINDINGS §5.4 only, not the *unit* (one unit is offered). |

## Appendix A — Probe P-D (shape)

Scratch script, container, run against `f65d223`; it imported the S1 modules for the comparison. Shape of the
classes it tested (helper names abbreviated):

```python
from core.operations.transform import VertexTransformOperation, rotate_around_axis

class _DSoft(VertexTransformOperation):
    _requires_pivot = False
    def _on_begin(self, context):
        params = context.params
        if "symmetry" in params: raise ValueError(...)                       # E9 / §8.2
        if self._requires_pivot and params.get("pivot") is None: raise ValueError(...)
        influence = {vid: float(w) for vid, w in params["influence"].items()}
        if set(influence) != set(context.selection.vertices): raise ValueError(...)
        super()._on_begin(context)                                           # Core snapshot, pivot
        self._influence = influence
        self._start = {vid: context.target.vertex_position(vid) for vid in influence}

class DMove(_DSoft):
    def _transform_position(self, pos, delta, vertex_id=None, **_):
        w = self._influence[vertex_id]
        if w != 1.0: delta = (w * delta[0], w * delta[1], w * delta[2])
        return (pos[0] + delta[0], pos[1] + delta[1], pos[2] + delta[2])     # = core/operations/move.py:110

class DRotate(_DSoft):
    _requires_pivot = True
    def _transform_position(self, pos, axis, angle, vertex_id=None, **_):
        w = self._influence[vertex_id]
        return rotate_around_axis(pos, self.pivot, axis, angle if w == 1.0 else w * angle)

class DScale(_DSoft):
    _requires_pivot = True
    def _on_begin(self, context):
        super()._on_begin(context); self._total = (1.0, 1.0, 1.0); self._basis_set = False
    def _on_update(self, factor, basis=None, **kw):
        # one basis per gesture (L5); accumulate the total factor; then the Core loop
        ...; super()._on_update(factor=factor, basis=basis, **kw)
    def _transform_position(self, pos, factor, basis=None, vertex_id=None, **_):
        w = self._influence[vertex_id]
        if w == 1.0: return scale_apply(self.pivot, pos, triple(factor), basis)   # copy of ScaleOperation._apply
        g = tuple(1.0 + w * (t - 1.0) for t in self._total)                       # linear formula (S1 default arg)
        return scale_apply(self.pivot, self._start[vertex_id], g, basis)          # absolute for w < 1
```

## Appendix B — Probe P-V (procedure)

Scratch script, container (Linux, Python 3.13.16), against `f65d223`. Per asset × radius (5/15/30 % of the
bounding radius from `mesh_center_and_radius`) × metric: a fresh `Application`, `init_scene("obj", …)` with the
default `TraceStore`, `frame_scene()`, `set_viewport_size(1280, 800)`, optionally
`viewport.set_display(True, True, False)` (edges shown); seeds as `probe_cost.pick_seeds`; the influence map
from S1 `compute_influence`; `selection` set to exactly the influenced vertex set in vertex mode;
`key_press(W)`; 200 × `pointer_motion(640, 400, ±3, ±1)` (direction reversed half way), each followed by
`viewport.sync()`; `key_release(W)`. Statistics over moves 2–200 (the first move contains `begin`): median,
nearest-rank p95, max. Profile: `cProfile` over 200 such moves, body mesh, 30 %, euclidean.
