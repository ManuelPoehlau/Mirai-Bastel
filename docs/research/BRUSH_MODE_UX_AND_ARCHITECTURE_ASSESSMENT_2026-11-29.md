# Brush Mode — UX and architecture assessment (2026-11-29)

Status: **assessment plus decisions, no code change.** English with a German summary. Code state: `b1b9a71`
(Inflate / Pinch stroke). Builds on [BRUSH_SYSTEM_FEASIBILITY_AND_ARCHITECTURE_RESEARCH_2026-11-18.md](BRUSH_SYSTEM_FEASIBILITY_AND_ARCHITECTURE_RESEARCH_2026-11-18.md).
Verified by reading code only; no tests or probes were run. Not read for this assessment: AGENTS.md §1–§8, the GUI
Bestandsaufnahme (read both before the implementation slice).

## Zusammenfassung (Deutsch)

Ein globaler **Brush Mode** (Alt+B) macht aus „Taste halten + Maus bewegen“ einen Stroke statt des Stärke-Reglers.
**Während eines Strokes ist keine Maustaste gedrückt** (Manu 2026-11-29, ergonomische Grundregel von Mirai): Brush-Taste
halten = Stroke, Mausbewegung = Strich, Taste loslassen = Commit (ein Undo-Schritt). Jeder Brush hat eigene Werte
(Radius, Stärke, Falloff, Spacing, Glättung). Erster Meilenstein: Modus + P/I/S/R-Strokes + Radius/Stärke pro Brush +
kleines Panel. Die alten LMB-Strokes auf S / Shift+I / Shift+P entfallen.

## 1. Inventory

| Tool | Code | Today | Kind |
|---|---|---|---|
| Smooth / Relax | `topology/smooth_stroke.py`, `SmoothGesture` | hold `S` / `Alt+S`; LMB-drag = stroke, plain drag = strength dial | continuous stroke |
| Inflate / Pinch | `topology/inflate_pinch.py`, `DeformGesture` | hold `Shift+I` / `Shift+P`; LMB-drag = stroke; `Ctrl` reverses per dab; `Alt+P` cycles dial direction | continuous stroke |
| Paint Room | `paint/brush.py`, `controllers/paint_room.py` | SPACE row; LMB paints | stroke on texels, own mode |
| Weight Room | `weight_paint.py`, `controllers/weight_room.py` | SPACE row / Bone panel | stroke on vertex weights, own mode |
| Soft Selection | `soft_selection/` | `O`; hover preview, weights W/E/R/S/J | hover-based influence |
| Morph weight, Light, Pivot, Lasso | `commands.py` | hold keys | not brushes |
| Mask | `mirai/mask.py` | `Ctrl+M`, selection-based | no paint brush |
| Grab, Sculpt/Draw, Flatten | none | – | – |

Brush Mode members: Smooth, Relax, Inflate, Pinch. Paint and Weight Room stay their own modes (other data, other
history/surface); they share only the widget block and the falloff formulas. Soft Selection stays hover-based and is the
model for the common settings. A future Grab is a different stroke type (anchored footprint) and is not designed here.

## 2. Findings in the code

- Brush radius = Soft radius (O-3); falloff = Soft curve/metric/flow (`_stroke_settings`). Strength, spacing and
  Pinch smoothing are constants in `smooth_stroke.py` (`DAB_AMOUNT` 0.5, `INFLATE_DAB_FRACTION` 0.02,
  `PINCH_DAB_AMOUNT` 0.05, `SPACING` 0.25, `TANGENT_SMOOTHING` 0.5). No pointer smoothing exists.
- There is no single Properties Panel: panels are per domain (`*_model.py` headless + `*_panel.py`), opened by chips
  (`imgui_layer.py:380`). Windows use `no_saved_settings`.
- Curves exist twice (`soft_selection/influence.CURVES`, `paint/brush.CURVE_ARRAYS`, pinned equal by a test); radius step
  tables differ (Soft 2–200 %, Paint 0.5–15 %).
- Persistence precedents: `~/.mirai_bastel/paint/` (presets), `lookdev_quality.json` (machine settings, AD-040 §8.2).
  No persistence of Soft settings found.
- Contexts: `BindingSet` has named contexts (`input.py:61-80`). `Application._resolve_key` resolves global, then SubD,
  then Morph; Knife is resolved first through the session grab. SubD (`V`) and Morph (`N`, `Tab`) keys are installed
  separately from `build_default_bindings()`.
- History is already one `MeshDeltaCommand` per stroke. The stroke internals (`_stroke_hit`, `_stroke_dab`,
  `_stroke_step`, `_show_ring`, `_stroke_end`) can be reused with a new trigger.

## 3. Interaction model (decided)

**Principle (Manu 2026-11-29): no mouse button during a stroke.** No LMB drag as default or fallback. Panel clicks are
normal.

- **Enter / leave:** `Alt+B` toggle (Manu 2026-11-29; `PROVISIONAL` code default, not in `config/keymap.json` until
  "Taste passt"), SPACE-menu row and a chip. `Esc` with no stroke running also leaves.
- **Keys in the `brush` context:** bare `P` Pinch, `I` Inflate, `S` Smooth, `R` Relax; `Ctrl+P`, `Ctrl+I` = same brush
  started inverted. No `Ctrl+S` binding in the mode (Save stays). `V` (SubD) and `N` (Morph weight) stay reachable.
- **Lifecycle:** key down arms (journal begin, selection snapshot, symmetry pairing built for this stroke); mouse
  motion places dabs along the path at screen spacing; key up commits one history entry. Tap without motion = nothing,
  no history entry (Manu). `Esc` rolls the stroke back and latches until the key is released. A second brush key while
  one is held is refused. Undo/Redo is refused while a key is held, allowed between strokes.
- **Ctrl:** read per dab; Inflate to Deflate, Pinch to Spread; no effect on Smooth / Relax.
- **Interruptions:** pointer over a panel or outside the window pauses and breaks the line; camera change resets the
  last dab; window focus loss commits what is drawn.
- **LMB / RMB in the viewport:** inert in the mode (Manu); camera chords stay.
- **Indicators:** HUD badge, ring always visible on hover (outer radius, inner ring at about 50 % influence, tint per
  brush, dashed when inverted, dim mirror ring); Soft bands and selection hover hidden. Needed because the same gesture
  is a dial outside the mode and a stroke inside it.
- **Allow-list in the mode:** camera, Undo/Redo, display, symmetry, Soft toggle, mask; transforms, topology and mode
  switches refused (pattern: `WEIGHT_ALLOWS`).

## 4. Panel and settings

Small collapsible panel, only while the mode is on, no permanent toolbar. Top line: legend `P Pinch · I Inflate · S
Smooth · R Relax` (click = brush being edited; the last key used also becomes it). Common block: Radius, Strength,
Falloff curve, Spacing, Smoothing. Brush-specific below: Pinch (follow stroke line / radial), Inflate (normal source),
Smooth (steps per dab). Quick adjust: `Shift+wheel` radius, `Alt+wheel` strength (Paint / Weight Room convention).

- **Per-brush values** (Manu: separate radius): one frozen dataclass per brush, `SoftSettings` style, held by a new
  `controllers/brush_mode.py` (do not grow `application.py` / `gestures.py`). Radius as a percent step of the
  bounding radius (use the Soft step table). Strength 100 % = today's constant; the scale is finetuned later (Manu).
- **Persistence:** session sticky; later `~/.mirai_bastel/brush_settings.json` (versioned, atomic write, clamped on
  read); never in the scene file; mode on/off not persisted.

## 5. Migration

`S`, `Shift+I`, `Shift+P` stay as dials outside the mode. **The LMB strokes on those keys are removed in the same slice**
as the button-free stroke (Manu 2026-11-29); their tests move from LMB events to key/motion events. The earlier
decision O-2 (key held + LMB) is superseded.

## 6. Risks

1. **Cursor wrap:** `cursor_wrap_active` is true whenever a gesture runs (`application.py:4901`); a positional stroke
   must opt out. The stroke needs absolute positions, not deltas.
2. Arming today builds a plan on the selection or hover; the stroke gesture must not need one (subclass
   `GestureSession`, not `SmoothGesture`).
3. Symmetry pairing is now built per stroke; cost not measured.
4. Spacing is screen-space with inline dabs (cap 24 per event); the Paint Room uses world arc length with a frame-budget
   queue. The Soft-field cost per dab was the earlier bottleneck; not re-measured.
5. Pointer smoothing is new work; leave out of M1.
6. `Alt` navigation during a gesture (`set_alt_held`) is the reason Relax moved to `R`.
7. Separate radius means Soft W/E/R and the brushes differ; the HUD must show which radius is edited.
8. Key auto-repeat after `Esc`; stuck key on focus loss; both need tests.
9. Free-key scan covers default, SubD and Morph bindings. `config/keymap.json` should be rechecked before the key lands.

## 7. First milestone (M1)

1. `BrushModeController` session; `brush` context (`P I S R`, `Ctrl+P`, `Ctrl+I`); `Alt+B`, SPACE row, chip.
2. Button-free stroke gesture: key down / motion / key up, wrap off, absolute positions, pairing per stroke, tap = nothing.
3. Per-brush Radius and Strength (session only); `Shift+wheel`, `Alt+wheel`.
4. Small panel, HUD badge, always-on ring.
5. Remove the LMB strokes of S / `Shift+I` / `Shift+P`; adapt their tests.
6. Tests: lifecycle (one history entry, Esc rollback and latch, Undo between strokes, Ctrl inversion), context
   resolution, settings model.

Out of M1: spacing and smoothing UI, the JSON file, new brushes, Paint / Weight unification.
Next step: a fresh session; Sonnet 5.5, high effort (size L: bindings, session, panel).

## Decisions (Manu, 2026-11-29)

Mode key `Alt+B`; separate per-brush radius; tap without motion does nothing; `R` = Relax; no Smooth inversion;
`Ctrl+P` / `Ctrl+I` chords bound in the mode; LMB strokes removed; viewport LMB inert; strength scale finetuned later.
