"""Production entry point — Stage B, Slices B1, B2, B2b, B3, B4, B5a, B5b, B6 + B7.

Handoffs: "WP-06 — Slice B1: Head mesh as default scene + camera framing",
"WP-06 — Slice B2: Navigation per Artist Truth + vertex selection,
Modifier variant" and "WP-06 — Slice B2b: Selected vertex as round point +
vertex hover" (2026-09-26), building on Stage A (AD-018 §5/§6, AD-010
Addendum 2026-09-25). Opens a standalone `pyglet` window that shows the
default scene through the real Production draw path:

    Application -> Viewport -> GLRenderStore -> RenderMesh.render(camera)

Scope (binding, see the handoffs):
- Default scene is the head basemesh (`examples/meshes/head_basemesh.obj`),
  loaded through `Application.init_scene("obj", obj_path=...)` and framed
  once via `Application.frame_scene()`. An optional single CLI argument
  overrides this: a path to an `.obj`, or the literal `cube`. A load
  failure prints one line to stderr and falls back to the cube.
- Navigation and vertex selection (B2) go through the bindings:
  pyglet event -> `mirai.pyglet_input` -> `Application.pointer_*` ->
  `BindingSet` + `PointerGestures` (click vs. drag, AD-019). Orbit =
  Alt+LMB drag, Pan = Alt+Shift+LMB drag, Zoom = wheel; LMB click =
  select (Shift add, Ctrl remove, Alt toggle). RMB/MMB are unbound.
  WP Ortho / Views (Manu V-1/V-2, 2026-10-28, `PROVISIONAL`): Shift pressed
  during the orbit snaps to the nearest standard view, orthographic (the
  held Shift reaches `Application.set_shift_held`, below); U toggles
  Ortho <-> Persp. No code here: camera and `Application` own it.
- Selected vertices are drawn as small round yellow points by
  `GLPointOverlay` on top of the mesh; the mesh itself is no longer tinted
  (Slice B2b, AD-018 §7 addendum). The vertex under the cursor shows a
  slightly larger, translucent pale-yellow hover point (`PROVISIONAL`):
  `on_mouse_motion`/`on_mouse_leave` -> `Application.pointer_motion`/
  `pointer_leave`.
- Keys (B3): `on_key_press`/`on_key_release` -> `mirai.pyglet_input` ->
  `Application.key_press`/`key_release` -> `BindingSet` (GLOBAL). Move
  (`PROMOTED`, AD-016 hold-key-hover): hold W and move the mouse (no button
  needed; `on_mouse_motion` passes `dx, dy` through) — the selection, or
  else the hovered vertex, follows live; releasing W commits, a tap without
  motion does nothing. Motion with a button held (`on_mouse_drag`) does not
  feed the Move — accepted gap, nothing is bound to a bare LMB drag. Esc =
  Cancel only, Ctrl+Z / Ctrl+Y = Undo / Redo. Rotate (E) and Scale (R)
  work the same way (B4). X/Y/Z toggle a sticky axis constraint and
  Shift+X/Y/Z a plane without that axis (Blender convention; Rotate turns
  about the plane's normal) — with or without W/E/R held; it persists
  across gestures and applies from the next gesture on (B4.1, same as the
  Playground). Display (B5a, `PROVISIONAL`): D cycles Shaded → Flat
  Shaded → Wireframe, Shift+D toggles the wire overlay; edges are drawn
  by `GLLineOverlay` after the mesh. Flat shades one normal per polygon and
  Smooth blends the normals bilinearly over each quad, so no triangulation
  diagonal shows (B5a.1, 2026-10-15). Worklight (Shading Lab promoted
  2026-10-15, keys `PROVISIONAL`): Key + Fill, start "Raitt 2:1" following the
  camera; Ctrl+D cycles Raitt 2:1 → Softbox → Warm/Kalt → Heute, Ctrl+Shift+D
  toggles camera / world. Component modes (B5b, `PROMOTED`):
  1 / 2 / 3 switch to Vertex / Edge / Face (clears selection and hover);
  click selection, hover and W/E/R then work on edges / faces. Selected
  faces are a yellow fill (`GLTriangleOverlay`), selected edges yellow
  lines, hover pale yellow (look `PROVISIONAL`). Contextual C (B6):
  Split / Edge Connect / Vertex Connect from the selection. Knife (B7,
  `PROVISIONAL` interaction): `C` with an empty selection starts a session
  — hover previews the prospective point, LMB click or press-slide-release
  (the pressed edge stays locked) cuts, a line runs from the start to the
  prospective point; Enter commits, Esc cancels, Ctrl+Z / Ctrl+Y /
  Ctrl+Shift+Z undo / redo the last cut. WP-KNIFE-01 UX2 (PROVISIONAL): E or
  a right-click lifts the pen (the next click starts a new cut, nothing is
  committed), a double-click closes the cut and lifts, Shift+click puts the
  point on the edge's midpoint. The press and drag handlers pass the cursor
  position through for this. WP-KNIFE-01 S4 (PROVISIONAL): a far click cuts
  across faces (only the visible part), and a click outside the mesh is a
  point in space that cuts too (it never commits; Enter does).
  WP-KNIFE-01 UX2b (PROVISIONAL): holding Shift already shows the midpoint in
  the Knife's hover preview — the key handlers track the held Shift keys
  (`shift_keys_after`) and report "any Shift held" to
  `Application.set_shift_held`; losing focus (`on_deactivate`) resets it.
  WP-SOFT-01 S2a (`PROVISIONAL`, Manu 2026-10-10, AD-020): Soft Selection, off by
  default. O switches it on/off (the status line shows the full state, e.g.
  `Soft: on · 15 % (0.51) · geodesic · smooth · bands on`); with it on, W/E/R move/rotate/scale
  the selection and a falloff region around it, one History entry per gesture. Shift +
  mouse wheel up/down = radius one step larger/smaller (2 % .. 200 %; this never zooms; the
  window reports "Shift held" with the wheel event — `wheel_input` — and a driver that maps
  Shift+wheel to a horizontal scroll is read from `scroll_x`, direction to be confirmed
  in the S2 test); Shift+O cycles the curve, Ctrl+O the metric. The settings are sticky
  (as X/Y/Z were until 2026-10-28) and apply from the next gesture on.
  WP-SOFT-01 S2d (`PROVISIONAL`, S2c verdict Manu 2026-10-11, AD-020): geodesic and Smooth
  are the defaults; Shift+O cycles smooth → sphere → root → sharp → linear → custom; Ctrl +
  mouse wheel shapes the `custom` curve (up = rounder, down = sharper, always selects
  `custom`, never zooms — the window tracks Ctrl like Shift, `ctrl_keys_after`, and
  `wheel_input` carries `{"ctrl"}`; Ctrl+Shift+wheel is the Loop / Ring balance since 2026-10-22, AD-020
  "Loop / Ring flow"); Alt+O switches the
  influence bands on/off (no band points at all while off; the status line shows it). With a symmetry definition
  (Shift+S, below) W/E/R act on both sides (AD-SYM-04 SS2) and the bands show both sides, the
  symmetric field (SS3); a selected vertex without a mirror partner shows no bands and is refused
  visibly at the first motion.
  Symmetry (AD-SYM-04 slice A1, Q-1 = E-1, key `PROVISIONAL`): Shift+S cycles the mesh's symmetry
  off → X → Y → Z → off (plane through the origin, seam = the edges at exactly 0 on that axis), one
  Undo step each; the status line says `Symmetrie X (valid)` / `Symmetrie X (partial, 54 ohne
  Partner)` / `Symmetrie aus`. With symmetry on, W/E/R, C (Split / Edge Connect / Vertex Connect /
  Knife), Delete / Dissolve and T mirror by themselves (`Application`; this file adds no symmetry
  code and installs no gate, AD-013 H2-R5 as amended 2026-10-14). Ignored while W/E/R/T is held
  or a Knife session runs. Display (AD-SYM-04 slice A2, Q-2 = S-2, look `PROVISIONAL`): with
  symmetry on, the plane is drawn as a light-blue outline through the origin (mesh bounds + 10 %),
  and the problem markers as points - seam vertices green, vertices without a mirror partner
  magenta, ambiguous ones white; no partner markers. The only symmetry import here is that GL
  sink, `GLSymmetryOverlay` in `GL_TYPES` (T-G3b as narrowed); `Application` owns what it shows
  (`mirai.symmetry_display`) and keeps the outline and markers from the drag start while W/E/R/T
  runs (the markers follow the moved vertices).
  Re-Symmetrize (AD-SYM-04 slice A3, key `PROVISIONAL`): with exactly one vertex selected, Alt+M opens
  a preview of mirroring that vertex's side onto the other (blue = moves, light green = seam vertex
  into the plane, light red = no partner, stays; the status line names direction and counts), Alt+M
  again executes it as one Undo step, Esc cancels. While it is open only the display keys and
  navigation work. A binding, not code here (bare M stays the Morph Lab bridge).
  WP-SOFT-01 S2b (`PROVISIONAL`, AD-020 §5): with Soft on and a selection, the influence
  region is shown as banded points around the selection (`GLSoftBandOverlay`, an extra
  overlay; four bands over 0 < w < 1, warm = strong .. cold = weak, seeds keep the
  selection look). It follows the selection, the mode, the settings, Undo/Redo and topology
  changes; during a gesture the points are the gesture's own weights at the live positions;
  afterwards the preview resumes. Soft off: no band points.
  Hover preview and display modes (`PROVISIONAL`, 2026-10-22, AD-020): with no selection the
  preview is the influence region of the hovered component (current Vertex/Edge/Face mode;
  recomputed when the hovered component changes, never per pointer move); with a selection it
  stays the selection's region and the hover is only the highlight. Alt+Shift+O switches the
  display between the vertex bands and face shading (`GLSoftShadingOverlay`, translucent
  corner colours under the wire and highlights); only one is shown. Alt+O hides/shows the
  active one - Soft stays on. View state only: not in scene files or History.
  WP Delete/Dissolve (PROVISIONAL): Delete removes the selection with a
  hole, Backspace dissolves it (Edge / Face: leftover 2-valent vertices
  removed; Vertex: the vertex dissolve), Ctrl+Backspace dissolves Edge /
  Face without that cleanup. WP Toolbox Gaps B1: Shift+C collapses each
  connected group of the V/E/F selection to one point at its centroid and
  selects the points in Vertex mode (`PROVISIONAL`). B selects whole open
  borders (face mode: the outline), Shift+B caps each closed border the
  selection touches with one face (`PROVISIONAL`). C2: hold S = Smooth,
  hold Alt+S = Relax (a tap = one step, drag right/left = stronger/weaker,
  release commits, Esc restores; with Soft on the whole field smooths, scaled
  by its weights, the wheel = live radius; `PROVISIONAL`). Status lines
  (`Application.status_message`) are printed to stdout — `PROVISIONAL`
  until a HUD exists.
- Scene loader (temporary, `PROVISIONAL`, `src/scene_menu.py`): `SPACE`
  opens a small context menu at the cursor listing the available scenes
  (`cube` + the registry assets from `examples/loaders/assets.py`); clicking
  a row loads it through `Application.load_scene` (selection/history/pick
  cache reset, camera re-framed), clicking elsewhere / `SPACE` / `Esc` closes
  it. While open the menu is modal. The key is an engineering proposal
  (`PROVISIONAL`), bound in the window context (`OpenSceneMenu`), and the menu
  only exists when `install_handlers(..., menu=...)` is given one, so a Lab's
  shared wiring is unchanged.
  AD-021 M1 (Q-10): Shift+click on a row adds it to the scene as a Reference
  instead (`Application.add_reference`, one Undo step, the camera stays, Q-9).
- Add Mesh (Track A1, `PROVISIONAL`, `src/scene_menu.py`): `Shift+A` opens a menu at the cursor with
  Plane (4x4 grid), Cube, Sphere (32x16), Cylinder (32); a click adds the primitive as a Normal
  object at the origin (`Application.add_primitive`, one Undo step): Object mode `4`, the new object
  is the selection (W/E/R place it, 1/2/3 edit it), the edit object stays. Window-level like SPACE
  (`install_handlers(..., add_menu=...)`, window context `OpenAddMenu`).
- Mirror pairs (2026-10-23, `PROVISIONAL`, OBJECT_MIRROR_SYMMETRY_PROPOSAL): `Shift+M` opens the "Mirror"
  menu (window level like Shift+A; bare M stays the Morph Lab bridge): Mirror copy / Pair selected across
  X/Y/Z = 0, Break pair, Re-sync pair - mode `4`, on the selected objects (`Application.mirror_copy`, ...).
  A paired object's partner follows W/E/R and the gizmo mirrored (`install_handlers(..., mirror_menu=...)`).
- Polygroups / saved regions (`PROVISIONAL`, AD-REGIONS-01, `src/mirai/regions.py`): Ctrl+G makes the selected faces a new group
  (`Group N`; never overwrites one, a face is in one group; faces left in no group become one more group), Shift+G / Shift+Alt+G pick the active group, Ctrl+Shift+G adds,
  Ctrl+Alt+G removes, Ctrl+Alt+N saves the group as a named set (Brow, Upper Lip, …), Alt+G selects it, Ctrl+Alt+H isolates,
  Ctrl+Alt+M masks (the whole group, hidden parts included), Ctrl+Alt+Backspace deletes it; stored in the Mesh (Undo, scene file); a face a topology edit creates joins a region when all its
  parents were in it. Every region has its own desaturated face colour (Ctrl+Alt+D shows / hides them). Shift+Ctrl+click (ZBrush-like) takes the
  groups under the cursor (a vertex / edge: every group it touches): nothing hidden isolates them, all that is visible inverts, else
  they are hidden as well; on empty space shows all. Ctrl+Alt+Shift+M switches Mask by Polygroup: W/E/R, Smooth / Relax only move the
  groups of the selection (or hover), the rest is masked for the gesture.
- Hide / Isolate (`PROVISIONAL`, `src/mirai/hidden.py`): Ctrl+H hides the selection, Ctrl+Shift+H isolates it, Alt+H shows
  all; in face mode exactly the selected faces (their neighbours stay whole), in vertex / edge mode the selected vertices
  and what touches them; hidden geometry is neither drawn nor picked nor moved, loops stop at it, and topology edits next
  to it are refused; Smooth / Relax keep the border of what is visible fixed. Alt+Shift+H (symmetry on) hides the mirror half
  under the cursor (again: the other half): symmetry stays on and the hidden half follows the edits as the mirror.
- Mask Geometry (`PROVISIONAL`, `src/mirai/mask.py`): Ctrl+M masks / unmasks the selection, Ctrl+Shift+M inverts,
  Alt+Shift+M clears; masked points are skipped by W/E/R and Smooth / Relax and drawn dark (`GLMaskOverlay` in `GL_TYPES`).
- Symmetry display (Shift+Ctrl+S, window level): shows / hides the symmetry plane and the seam / problem
  markers (`Application.toggle_symmetry_display`; display only, the definition stays).
- OBJ import / export (`PROVISIONAL`, `src/obj_files.py`): menu bar "Datei" (AD-030 §12) - "Importieren..." opens the
  file browser (`gui/file_browser.py`, the whole system) and adds the OBJ as a new editable object, "Exportieren..." asks for a name and writes the edit object
  (world space) to `obj/<name>.obj`. AD-026: UVs come and go with the file, an OBJ's texture (MTL `map_Kd` or a
  same-named image) becomes the object's texture and shows in the viewport; SPACE > "Textur anzeigen" switches all
  textures (the row exists while an object has one).
- ZBrush bridge (`PROVISIONAL`, AD-029 P1, `src/zbrush_bridge.py`): the "GoZ" panel (button next to "Outliner"):
  "An ZBrush senden" (the object as `.GoZ` to ZBrush), one button per return that arrived after GoZ in ZBrush
  ("ZBrush übernehmen: ..." / "ZBrush als neues Objekt: ..." / "ZBrush verwerfen: ...", D1: applied only on that
  button, one Undo step), and once "Mirai bei GoZ eintragen". No key. The bridge polls its inbox 4 times per second
  (`ZBrushBridge.tick`). Without `imgui-bundle` the old SPACE rows return.
- Scene files (`PROVISIONAL`, Manu 2026-10-15, `src/scene_files.py`): menu bar "Datei" (Manu 2026-11-07): "Neu" (an
  empty scene), "Öffnen" (the saved scenes in `scenes/`, newest first: all objects, the edit object, symmetry, view;
  selection/history reset, camera re-framed), "Speichern" (Ctrl+S; a new scene asks for a name first), "Speichern
  unter..." (name field -> `scenes/<name>.mirai.json`, an existing file is overwritten). Refused while W/E/R/T or a
  Knife session runs. Ctrl+S is window-level (`install_handlers(..., save=...)`, window context `SaveScene`).
- SPACE menu (AD-030 §12): with the panel layer it opens as an ImGui popup at the cursor: "Add +" (plane, cube,
  sphere, cylinder, Basehead, Baseman: new editable objects), "Textur anzeigen", and the example scenes (click
  loads, Shift+click adds as a Reference). Shift+A / Shift+M still open their own menus.
- Morph Lab bridge (`PROVISIONAL`, Manu 2026-10-17, `src/morph_bridge.py`): `M` sends the
  selected object (mode `4`: the one selected; otherwise the edit object) to the Morph Lab, which
  opens in its own window with base and target already built. Window-level like Ctrl+S
  (`install_handlers(..., morph=...)`, window context `SendToMorphLab`); refused while W/E/R/T or a Knife
  session runs. This file only calls the bridge and knows no experiment. A mesh with a morph
  target arrives in the Lab as its pair (rest shape + target); nothing comes back.
- Morph targets (AD-025 Phase 3, `PROVISIONAL` keys, `mirai.morph_targets`, context "morph"):
  Ctrl+N = new target of the edit object (= its current shape), Ctrl+Shift+N = next name,
  Alt+Shift+N = delete (one Undo step each, saved with the scene). Tab = edit the target beside
  the base (W/E/R, Tweak, Soft, Smooth/Relax shape it, one Undo step per gesture; topology only on
  the base) and back. Weight (view state, no Undo step, not saved): hold N + mouse left/right, tap N
  = 0 % <-> last, +/- = 10 %, Shift = 1 %, Alt = 100 % / 0 %. In `4`, Ctrl+A carries the targets.
- Objects (AD-021 M1, `PROVISIONAL` look and click): `4` = Object mode. A
  Reference is drawn in a muted blue (no selection overlays, never pickable in
  `1`/`2`/`3`, picking goes through it); in `4` a click selects (Shift/Ctrl/Alt
  add, remove, toggle) and the selected objects are drawn tinted yellow;
  Alt+R switches the selected objects Reference <-> Normal (one Undo step; the
  edited object stays Normal) - Q-12 revised 2026-10-16, a plain click no
  longer switches. T, C,
  Dissolve and Shift+S are refused in `4` (status line); Delete there deletes the selected
  objects (Track A2, `PROVISIONAL`: one Undo step, the edit object moves to a surviving Normal
  object, the last object / only References left is refused). AD-021 M2-0
  (`PROVISIONAL` key and alpha): Alt+D draws every Reference as a translucent
  Ghost / shaded again; References stay drawn in Wireframe. AD-021 M2-2: in
  `4`, hold W/E/R on the selected objects = move / rotate / scale them
  (object level, one Undo step; X/Y/Z are world axes, Scale always uniform;
  a Reference is locked and stays), Esc cancels exactly. AD-021 M2-3
  (`PROVISIONAL` keys): in `4`, Ctrl+A = Apply transform (bake the placement
  into the mesh), Alt+Shift+A = Clear transform (placement back to identity).
  AD-021 M2-4: in `4` select one Normal object, then 1/2/3 = edit that object;
  Undo/Redo switch back to the object a step was made on.
- Playground tools promoted 2026-10-15 (Manu; keys and look `PROVISIONAL`): LMB drag
  from empty space = Box Select (rubber band drawn here, `draw_selection_box`; with the Lasso key `Q` held a
  Lasso outline, `draw_selection_lasso`), from the mesh
  = Paint Select; no modifier replaces, Shift adds, Ctrl removes (2026-12-11, Manu); Esc discards. Box /
  Lasso select through the mesh (band blue); Alt held at the release limits them to what is visible (band
  yellow; Manu 2026-12-11, the reverse of WP Toolbox Gaps A2). Ctrl+LMB drag was the `Tweak` drag until
  2026-10-28 (Manu A3); Ctrl+LMB click still removes; "Tweak" now names the
  hold-key gesture (W/E/R held + mouse). Edge mode: Shift+L / Shift+R
  add the edge loop / ring, I inserts a loop through the ring, hold G slides the selected
  loop(s); under symmetry Loop Insert and Loop Slide mirror. All in `Application`.
  Vertex mode (2026-10-29, `PROVISIONAL`): hold G = Vertex Slide, each selected vertex along the edge
  the drag points to (`mirai.topology.vertex_slide`).
- Inset / Bevel (2026-10-29, `PROVISIONAL`, docs/WP_INSET_BEVEL_SLIDE.md): hold I in face mode = Inset of the
  selected faces, hold Ctrl+B = Bevel of the vertices / edges / faces' edges of the active mode; drag right =
  wider, release commits one Undo step, Esc restores; mirrored under symmetry. All in `Application`.
- Transform gizmo (2026-10-21, promoted from the Playground, AD-016 D3; look `PROVISIONAL`): with a point / edge / face
  selection a world-axis gizmo is drawn at its centroid (`draw_gizmo`), shaped for the current tool (the last W/E/R).
  LMB on a handle sets the constraint, LMB drag runs the tool along it, release commits, Esc cancels. All in
  `Application` (`gizmo_enabled` is set here only). 2026-10-28 (`PROVISIONAL`, practical test): constraints are
  one-shot (F7 = sticky for the session), the gizmo is smaller (F8 = size S/M/L for the session), a handle wins the
  hover over the mesh and shows its hover also while it is the active constraint.
  Also shown for a placed edit object (2026-10-23): at the selection's world position, world axes.
  Object level (2026-10-23, `PROVISIONAL`): in mode `4` the same gizmo sits at the centroid of the selected
  Normal objects' pivots (Reference: none) and drives the object gesture along the world axes.
  World / Normal (WP Toolbox Gaps C1, `PROVISIONAL`): K toggles the transform space; in Normal the gizmo and
  X/Y/Z use the selection's frame (Z = normal, X = up × normal or along selected edges; AD-012 2026-12-11),
  shown in the HUD row "Space" (`mirai.transform_space`).
- Working Pivot (2026-10-28, Manu U-1..U-4, AD-012 addendum; key `PROVISIONAL`): hold P + LMB click places it
  (inside the mesh under the cursor; Shift = on a vertex / edge; off the mesh = same depth), a tap on P switches it
  off / on; E / R and the gizmo then turn and scale around it (World axes), Move is unaffected. No undo step. Drawn
  as an orange cross + ring (`pivot_marker_items`, also during a gesture), HUD row "Pivot". All in `Application`.
- SubD preview (2026-10-23, `PROVISIONAL` keys, `mirai.subdivision`, promoted from the SubD Lab): V cycles
  off → smooth surface + cage → smooth surface + isolines, Ctrl+1/2/3 the level (start 2), Shift+V the cage's
  depth (hidden by the surface / always visible), Alt+V the opacity of the cage in the isoline view; in a SubD
  view Shift+D hides / shows the cage or isolines (highlights stay) instead of the wire overlay. A hovered /
  selected edge lights up on the cage and as its isoline chain on the surface. View state only; all tools keep
  editing the cage. Lives in
  `Application` (binding context `subd`); this file only adds its GL sink `GLSubdLineOverlay` to `GL_TYPES`.
- HUD (GUI Stage 1, 2026-10-23, `PROVISIONAL` look, `src/hud.py`): a read-only state display over the
  viewport replaces the console as the place to read the status; the console print stays as a fallback. `H`
  (Input Truth `application.toggle_hud`, binding context `window`, never resolved by `Application`) shows /
  hides it. GUI Phase A1 (2026-11-03, docs/design/GUI_STAGE1_HUD.md "Stufe 1b"): the HUD is a compact status
  strip - mode incl. Pose in one row, the tool or running gesture, only the settings that are not at their
  default, the current target / bone, a warning badge while the edit mesh is posed and bound, dimmed hints for
  commands `can_run` refuses; Display / View / Look / Region / Fixed in the "full" detail. F3 = strip bottom
  <-> top, F4 = compact <-> full, F5 / F6 = the orientation triad's corner / size (window commands, session
  variants, not saved, `PROVISIONAL`). The triad (`OrientationTriad`: world X/Y/Z turned by the camera, always
  drawn, not clickable) is a read-only overlay after the strip (the bone name tag was removed 2026-11-07: names are in
  the outliner). Window level like the menus: `install_handlers(..., hud=None, triad=None)` keeps the old
  wiring for the Labs.
- Panels (AD-030, Manu 2026-11-07, `PROVISIONAL` look, `src/gui/`): Dear ImGui (`imgui-bundle`, Python 3.10+) on the window's own GL
  context. First panel: the Outliner (objects with group indent, click selects like the viewport, eye hides / shows one
  object; toggled by its button, no key). The mouse goes to a panel only over it (or for a drag that began there), keys only
  to an active text field; all else reaches `Application` unchanged. Since 2026-12-03 (AD-030 §15, `PROVISIONAL`) the panels sit in two
  fixed zones (Outliner left, one "Properties" window right); `gui.hud_insets` keeps them clear of the HUD strip. `install_handlers(..., gui=None)` keeps the old wiring;
  without `imgui-bundle` the window starts without panels (`make_gui`).
- Input truth (AD-013 addendum 2026-10-28): every key resolves through `app.bindings`, the one
  BindingSet - code defaults (`mirai.interaction.bindings`, engineering, `PROVISIONAL`) under Manu's
  repo-tracked `config/keymap.json` (`KEYMAP_PATH`, `Application(keymap_path=...)`). The window keys
  (SPACE, Shift+A, Shift+M, M, Ctrl+S, Ctrl+Shift+S, H) are commands of the window context
  (`window_command`), no literals here. Only the modifier grammar during a gesture (Shift / Ctrl / Alt
  held, `FIXED_MODIFIER_RULES`) is read from the held keys; it is printed at start
  (`print_input_listing`) and shown in the HUD row "Fixed". An invalid keymap does not block the start:
  defaults, a loud console line, the status line and the HUD row "Keymap" say so.
- No imports from `playground/` (AD-010 Addendum).

This file is intentionally thin: construction and event translation only,
no business logic. WP-SYM-LAB-03 H6 (2026-10-03): the wiring is importable —
`create_window()`, `install_handlers(window, app, menu=None)` (all event
translation, headless-testable with a stand-in window) and `run(window, app)`
(frame tick + event loop); `main()` composes them with the scene set-up,
behaviour unchanged. Another host (the Symmetry Lab, `experiments/`) reuses
them instead of copying the handlers; `main.py` itself knows no experiment.
The optional `menu` (temporary scene loader, see the list above) is the only
addition and defaults to off, so that host keeps the old behaviour. All state
and execution live in `Application`/`Viewport`
(`src/mirai/application.py`, `src/viewport/viewport.py`), which stay
window-free.

Usage:
    python3 src/main.py                       # head basemesh (default)
    python3 src/main.py cube                   # cube
    python3 src/main.py subd_cube              # registry name (same entries as the SPACE menu)
    python3 src/main.py path/to/mesh.obj       # a different .obj
    python3 src/main.py scenes/x.mirai.json    # a saved scene file

The window's X button closes it (WP-06 B1, Artist decision A3, 2026-09-26)
— there is no quit hotkey.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable

_SRC = Path(__file__).resolve().parent
_ROOT = _SRC.parent
for _p in (str(_SRC), str(_ROOT), str(_ROOT / "examples")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pyglet  # noqa: E402

from mirai.application import Application  # noqa: E402
from mirai.cursor_wrap import CursorWrapper  # noqa: E402
from mirai.interaction import commands  # noqa: E402
from mirai.interaction.bindings import FIXED_MODIFIER_RULES, KEYMAP_PATH  # noqa: E402
from mirai.interaction.input import WINDOW_CONTEXT, Input  # noqa: E402
from mirai.pyglet_input import (  # noqa: E402
    key_from_pyglet,
    mouse_from_pyglet,
    shift_keys_after,
    wheel_from_pyglet,
)
from mirai.mask_display import GLMaskOverlay  # noqa: E402
from mirai.soft_selection import GLSoftBandOverlay, GLSoftShadingOverlay  # noqa: E402
from mirai.subdivision.gl_lines import GLSubdLineOverlay  # noqa: E402
from viewport.gl_gizmo_overlay import draw_gizmo  # noqa: E402
from viewport.gl_line_overlay import GLLineOverlay  # noqa: E402
from viewport.gl_reference_lines import GLReferenceLines  # noqa: E402
from viewport.gl_point_overlay import GLPointOverlay  # noqa: E402
from viewport.gl_render_store import GLRenderStore  # noqa: E402
from viewport.gl_symmetry_overlay import GLSymmetryOverlay  # noqa: E402
from viewport.gl_triangle_overlay import GLTriangleOverlay  # noqa: E402
from hud import Hud, OrientationTriad  # noqa: E402
from morph_bridge import send_to_morph_lab  # noqa: E402
from obj_files import ObjFiles  # noqa: E402
from scene_files import SceneFiles, is_scene_file  # noqa: E402
from zbrush_bridge import POLL_SECONDS, ZBrushBridge  # noqa: E402
from scene_menu import (  # noqa: E402
    SceneMenu,
    add_asset_object,
    add_mesh_entries,
    add_named_reference,
    add_primitive_named,
    load_named_scene,
    mirror_entries,
    run_mirror_entry,
    scene_entries,
)

_DEFAULT_HEAD_OBJ = _ROOT / "examples" / "meshes" / "head_basemesh.obj"

#: GL backends handed to `Application.init_scene` (headless callers omit them).
GL_TYPES = {
    "store_type": GLRenderStore,
    "point_overlay_type": GLPointOverlay,
    "line_overlay_type": GLLineOverlay,
    "face_overlay_type": GLTriangleOverlay,
    "soft_overlay_type": GLSoftBandOverlay,
    "soft_shading_overlay_type": GLSoftShadingOverlay,
    "symmetry_overlay_type": GLSymmetryOverlay,
    "subd_overlay_type": GLSubdLineOverlay,
    "mask_overlay_type": GLMaskOverlay,
    "face_mesh_overlay_type": GLReferenceLines,  # AD-050: the animated face-mesh reference
}


def ctrl_keys_after(held: frozenset[int], symbol: int, pressed: bool) -> frozenset[int] | None:
    """The Ctrl keys held after a key event (WP-SOFT-01 S2d), like `shift_keys_after`: the new
    set for `LCTRL`/`RCTRL` (press adds, release removes; key repeat and a release without a
    press change nothing), `None` for any other symbol. Left and right count separately, so a
    Ctrl still held is not read as released. Ctrl alone is no `Input` (no binding); the window
    only needs "any Ctrl held" for the wheel."""
    from pyglet.window import key as _key

    if symbol not in (_key.LCTRL, _key.RCTRL):
        return None
    return held | {symbol} if pressed else held - {symbol}


def alt_keys_after(held: frozenset[int], symbol: int, pressed: bool) -> frozenset[int] | None:
    """The Alt keys held after a key event, like `ctrl_keys_after` (2026-10-22: Alt during a transform
    orbits, `Application.set_alt_held`)."""
    from pyglet.window import key as _key

    if symbol not in (_key.LALT, _key.RALT):
        return None
    return held | {symbol} if pressed else held - {symbol}


def wheel_input(
    scroll_x: float, scroll_y: float, shift_held: bool, ctrl_held: bool = False, alt_held: bool = False
) -> Input | None:
    """The wheel event as an `Input` (WP-SOFT-01 S2a, AD-020 E5; S2d E6). pyglet's scroll
    event carries no modifiers, so the window passes whether a Shift / Ctrl key is held
    (`shift_keys` / `ctrl_keys` in `install_handlers`): the input then carries `{"shift"}`
    and/or `{"ctrl"}` and the bindings give it its meaning (Shift: Soft radius step, Ctrl:
    shape of the custom Soft curve) - a wheel with either never zooms. Some drivers report
    Shift+wheel as a horizontal scroll (`scroll_y == 0`, `scroll_x != 0`): with a modifier
    held that axis is read instead (the sign is not confirmed yet - Artist test)."""
    modifiers = frozenset(
        name for name, held in (("shift", shift_held), ("ctrl", ctrl_held), ("alt", alt_held)) if held
    )
    if modifiers and scroll_y == 0:
        scroll_y = scroll_x
    inp = wheel_from_pyglet(scroll_y)
    if inp is not None and modifiers:
        inp = Input("wheel", inp.value, modifiers)
    return inp


def create_window(caption: str = "Mirai — Stage B"):
    """The resizable 1024x768 window. Create it before `init_scene()`:
    GLRenderStore needs an active GL context for its first `allocate()` (its
    shader is compiled lazily "on first use", see `viewport.gl_render_store`
    module docstring) — pyglet only creates that context together with its
    first Window."""
    return pyglet.window.Window(width=1024, height=768, resizable=True, caption=caption)


def window_command(app: Application, inp: Input | None) -> str | None:
    """The window command `inp` resolves to in the window context (AD-013 addendum 2026-10-28: the
    BindingSet is the only input truth, so a `config/keymap.json` can move every one of these keys), else
    None. The GLOBAL fallback of `command_for` is filtered out: an app command is no window command."""
    if inp is None:
        return None
    command = app.bindings.command_for(inp, WINDOW_CONTEXT)
    return command if command in commands.WINDOW_COMMANDS else None


def print_input_listing(app: Application) -> None:
    """Start-up listing: what loading `config/keymap.json` did (loud when it is invalid) and the fixed
    modifier grammar during a gesture, which is not in the bindings and not rebindable."""
    report = app.keymap_load
    if report is not None:
        for line in report.messages():
            print(line, file=sys.stderr, flush=True)
        if report.status == "loaded":
            print(f"Keymap: {report.path} ({report.entries} Einträge von Manu)", flush=True)
    print("Feste Modifier-Regeln (nicht umbelegbar):", flush=True)
    for modifier, rule in FIXED_MODIFIER_RULES:
        print(f"  {modifier:<6} {rule}", flush=True)


def install_handlers(
    window,
    app: Application,
    menu: SceneMenu | None = None,
    save: Callable[[], object] | None = None,
    morph: Callable[[], object] | None = None,
    add_menu: SceneMenu | None = None,
    mirror_menu: SceneMenu | None = None,
    hud: Hud | None = None,
    triad: OrientationTriad | None = None,
    gui=None,
) -> None:
    """Translates the window's events to `app` (WP-SYM-LAB-03 H6). Needs only
    `window.event` (decorator), `window.width`/`height` and, when drawn,
    `window.clear()` — headless-testable with a stand-in window.

    `menu` (temporary, `PROVISIONAL`, `src/scene_menu.py`): the scene loader.
    `None` (default) keeps this wiring exactly as it was — the Symmetry Lab
    shares it and therefore gets no menu. While the menu is open it is
    modal: keys, mouse press/drag/release, motion and the wheel are swallowed
    instead of being forwarded to `app`.

    `save` (scene files, `PROVISIONAL`, `src/scene_files.py`): called on Ctrl+S
    instead of forwarding that key to `app`. `None` (default) keeps the wiring
    as it was. `Application.save_scene_file` refuses during a gesture itself.

    `morph` (bridge to the Morph Lab, `PROVISIONAL`, `src/morph_bridge.py`): called on M instead
    of forwarding that key to `app`. `None` (default) keeps the wiring as it was, so the labs
    that share it get no M (the Morph Lab's own M is its A/B key).

    `add_menu` (Track A1, `PROVISIONAL`, `src/scene_menu.py`): the "Add Mesh" menu, opened on Shift+A
    at the cursor like the scene menu (window level; no binding). Modal in the same way; `None`
    (default) keeps the wiring as it was.

    `mirror_menu` (mirror pairs, `PROVISIONAL`): the "Mirror" menu, opened on Shift+M at the cursor in
    the same way as `add_menu`; `None` (default) keeps the wiring as it was.

    `hud` (GUI Stage 1, `PROVISIONAL`, `src/hud.py`): the read-only state display, drawn last but
    under an open menu; `H` shows / hides it, F3 / F4 switch its position (bottom / top) and detail (compact /
    full) for the session. It only reads `app`. `None` (default) keeps the wiring as it was.

    `triad` (GUI Phase A1, `PROVISIONAL`, `src/hud.py`): the permanent XYZ orientation triad in a viewport
    corner, F5 / F6 switch its corner and size for the session. It only reads `app`; `None` (default) keeps the
    wiring as it was.

    `gui` (AD-030, `src/gui/imgui_layer.py`): the panel layer (Dear ImGui). Its input handlers sit on top of the
    handler stack and keep the mouse only over a panel (or a drag that began there) and the keys only for an active
    text field - everything else reaches the handlers below unchanged; it is drawn after the HUD, under an open menu,
    and does not react while a menu is open. `None` (default) keeps the wiring as it was."""

    # Temporary scene loader: last known cursor (None = centre of the window).
    cursor: tuple[float, float] | None = None

    def open_menu() -> SceneMenu | None:
        """The menu that is open right now (the scene loader or "Add Mesh"), else None."""
        for candidate in (menu, add_menu, mirror_menu):
            if candidate is not None and candidate.is_open:
                return candidate
        return None

    @window.event
    def on_resize(width: int, height: int):
        app.set_viewport_size(window.width, window.height)
        return pyglet.event.EVENT_HANDLED

    # WP-KNIFE-01 UX2b: the Shift keys held right now. Shift alone is no `Input`
    # (no binding); the Knife's hover only needs "any Shift held". Both keys
    # count, so releasing one while the other is held keeps it held.
    shift_keys: frozenset[int] = frozenset()

    def track_shift(symbol: int, pressed: bool) -> None:
        nonlocal shift_keys
        held = shift_keys_after(shift_keys, symbol, pressed)
        if held is not None:
            shift_keys = held
            app.set_shift_held(bool(held))

    # WP-SOFT-01 S2d: the Ctrl keys held right now, for the wheel (Ctrl+wheel = shape of the custom
    # Soft curve) and, since 2026-10-22, `Application.set_ctrl_held` (Ctrl = snap in a transform).
    ctrl_keys: frozenset[int] = frozenset()

    def track_ctrl(symbol: int, pressed: bool) -> None:
        nonlocal ctrl_keys
        held = ctrl_keys_after(ctrl_keys, symbol, pressed)
        if held is not None:
            ctrl_keys = held
            app.set_ctrl_held(bool(held))

    # 2026-10-22: the Alt keys held right now (`Application.set_alt_held`: Alt during a transform orbits).
    alt_keys: frozenset[int] = frozenset()

    def track_alt(symbol: int, pressed: bool) -> None:
        nonlocal alt_keys
        held = alt_keys_after(alt_keys, symbol, pressed)
        if held is not None:
            alt_keys = held
            app.set_alt_held(bool(held))

    # 2026-10-22: the pointer leaves the viewport on one side and comes back on the other during a transform.
    wrapper = CursorWrapper(window, app)

    def gui_popup() -> bool:
        """A menu or dialog of the panel layer is open (modal like the scene menu: it keeps every key)."""
        return gui is not None and gui.popup_open

    @window.event
    def on_key_press(symbol: int, modifiers: int):
        inp = key_from_pyglet(symbol, modifiers)
        if gui_popup():
            command = window_command(app, inp)
            if command is None and inp is not None:
                command = app.bindings.command_for(inp)
            if command in (commands.CANCEL, commands.OPEN_SCENE_MENU):
                gui.popup_key()
            return pyglet.event.EVENT_HANDLED
        if app.playblast.active:  # AD-046 §17: no menu, save or window variant over a playblast; its session takes the key
            if inp is not None:
                app.key_press(inp)
            return pyglet.event.EVENT_HANDLED
        shown = open_menu()
        if shown is not None:
            # Modal: the menu swallows every key; the scene menu key (SPACE) or Cancel (Esc) closes it.
            command = window_command(app, inp)
            if command is None and inp is not None:
                command = app.bindings.command_for(inp)
            shown.key(command)
            return pyglet.event.EVENT_HANDLED
        command = window_command(app, inp)
        menus = {
            commands.OPEN_SCENE_MENU: menu,
            commands.OPEN_ADD_MENU: add_menu,
            commands.OPEN_MIRROR_MENU: mirror_menu,
        }
        target = menus.get(command)
        if command == commands.OPEN_SCENE_MENU and gui is not None and gui.has_menus:
            target = gui  # the panel layer's own SPACE menu (Add +, textures, example scenes); same gesture guard
        if (
            target is not None
            # No menu in the middle of a running gesture (W/E/R/T, Knife); the Brush Mode's menu row closes the mode,
            # so SPACE works there between strokes.
            and (app.interaction_owner is None or (app.brush_mode_open and not app.brush_held))
            and not app.pointer.active
        ):
            fallback = (window.width / 2, window.height / 2)
            cx, cy = cursor if cursor is not None else fallback
            if target is gui:
                gui.open_space_menu(cx, cy)
            else:
                target.open(cx, cy, window.width, window.height)
            return pyglet.event.EVENT_HANDLED
        if command == commands.TOGGLE_SYMMETRY_DISPLAY:
            app.toggle_symmetry_display()
            return pyglet.event.EVENT_HANDLED
        if save is not None and command == commands.SAVE_SCENE:
            save()
            return pyglet.event.EVENT_HANDLED
        if morph is not None and command == commands.SEND_TO_MORPH_LAB:
            morph()
            return pyglet.event.EVENT_HANDLED
        if hud is not None and command == commands.TOGGLE_HUD:
            hud.toggle()
            return pyglet.event.EVENT_HANDLED
        # GUI Phase A1: the session variants of the practical test (window commands, not saved).
        if _variant_switch(command, hud, triad):
            return pyglet.event.EVENT_HANDLED
        track_shift(symbol, True)
        track_ctrl(symbol, True)
        track_alt(symbol, True)
        if inp is not None:
            app.key_press(inp)
        # Always handled: pyglet's default handler would close the window on
        # Esc, but Esc is Cancel only (B1 A3 — the X button closes).
        return pyglet.event.EVENT_HANDLED

    @window.event
    def on_key_release(symbol: int, modifiers: int):
        # A release only ever clears: tracked even under the modal menu, so a Ctrl let go
        # there cannot stay "held" and turn the plain wheel into a curve-shape step. Shift too:
        # Shift+A opens "Add Mesh" with Shift held, and its release arrives under the open menu.
        track_ctrl(symbol, False)
        track_alt(symbol, False)
        track_shift(symbol, False)
        if open_menu() is not None or gui_popup():
            return pyglet.event.EVENT_HANDLED
        inp = key_from_pyglet(symbol, modifiers)
        if inp is not None:
            app.key_release(inp)
        return pyglet.event.EVENT_HANDLED

    @window.event
    def on_deactivate():
        # A Shift/Ctrl released while another window has focus sends no release here.
        nonlocal shift_keys, ctrl_keys, alt_keys
        shift_keys = frozenset()
        ctrl_keys = frozenset()
        alt_keys = frozenset()
        app.set_shift_held(False)
        app.set_ctrl_held(False)
        app.set_alt_held(False)
        app.focus_lost()  # a held brush key's release never arrives: the stroke commits what it has drawn
        # The menu must not outlive the focus (it would stay modal).
        for candidate in (menu, add_menu, mirror_menu):
            if candidate is not None:
                candidate.close()

    @window.event
    def on_mouse_press(x: int, y: int, button: int, modifiers: int):
        inp = mouse_from_pyglet(button, modifiers)
        shown = open_menu()
        if shown is not None:
            # A hit loads the row (Shift: adds it as a Reference, AD-021 Q-10; in "Add Mesh" a
            # hit adds the primitive), a miss closes the menu — never forwarded.
            shown.press(x, y, add=inp is not None and "shift" in inp.modifiers)
            return pyglet.event.EVENT_HANDLED
        if inp is not None:
            app.pointer_press(inp, x, y)

    @window.event
    def on_mouse_drag(x: int, y: int, dx: int, dy: int, buttons: int, modifiers: int):
        if open_menu() is not None:
            return pyglet.event.EVENT_HANDLED
        step = wrapper.filter(x, y, dx, dy)
        if step is None:
            return
        app.pointer_drag(step[0], step[1], x, y)
        wrapper.after_event(x, y)

    @window.event
    def on_mouse_release(x: int, y: int, button: int, modifiers: int):
        if open_menu() is not None:
            return pyglet.event.EVENT_HANDLED
        inp = mouse_from_pyglet(button, modifiers)
        if inp is not None:
            app.pointer_release(inp.value, x, y)

    @window.event
    def on_mouse_motion(x: int, y: int, dx: int, dy: int):
        nonlocal cursor
        cursor = (x, y)
        shown = open_menu()
        if shown is not None:
            shown.motion(x, y)
            return pyglet.event.EVENT_HANDLED
        step = wrapper.filter(x, y, dx, dy)
        if step is None:
            return
        app.pointer_motion(x, y, step[0], step[1])
        wrapper.after_event(x, y)

    @window.event
    def on_mouse_leave(x: int, y: int):
        shown = open_menu()
        if shown is not None:
            shown.motion(-1.0, -1.0)
        app.pointer_leave()

    @window.event
    def on_mouse_scroll(x: int, y: int, scroll_x: float, scroll_y: float):
        if open_menu() is not None:
            return pyglet.event.EVENT_HANDLED
        inp = wheel_input(scroll_x, scroll_y, bool(shift_keys), bool(ctrl_keys), bool(alt_keys))
        if inp is not None:
            app.pointer_scroll(inp)

    @window.event
    def on_draw():
        from pyglet import gl

        gl.glClearColor(0.1, 0.1, 0.11, 1.0)
        window.clear()
        playblast = app.playblast.active  # AD-046 §17: the picture alone - no gizmo, marks or triad over it
        if app.playblast.showing:
            app.playblast.draw(window.width, window.height)
        else:
            app.viewport.sync()
            app.viewport.render()
        gizmo = [] if playblast else app.gizmo_items() + app.pivot_marker_items() + app.bone_items()
        if gizmo:
            draw_gizmo(gizmo, app.gizmo_camera_uniforms())
        box = app.selection_box
        if box is not None:
            draw_selection_box(box, through=app.selection_through)
        lasso = app.selection_lasso
        if lasso is not None:
            draw_selection_lasso(lasso, through=app.selection_through)
        face_map = None if playblast else app.face_map_draw_items()  # AD-051: anchors, the correspondence line and the inset
        if face_map is not None or _FACE_MAP_DRAW["batch"] is not None:
            draw_face_map(face_map)
        marks = [] if playblast else app.likeness_mark_items()  # AD-042 §20.5: the photo marks over the frame (camera view only)
        if marks or _MARKS_DRAW["marks"]:
            draw_likeness_marks(marks)
        inset_top = inset_bottom = 0
        if hud is not None:
            hud.update(app, window.width, window.height)
            hud.draw()
            inset_top, inset_bottom = hud.inset_top, hud.inset_bottom
        if triad is not None and not playblast:  # always: also during gestures, in pose mode and in snapped ortho views
            # AD-047 §15: in a bottom corner it sits above the timeline strip and the video lane (last frame's stack)
            lanes = int(getattr(gui, "lane_inset", 0.0)) if gui is not None else 0
            triad.draw(app.camera, window.width, window.height, inset_top, inset_bottom + lanes)
        if gui is not None:
            gui.hud_insets = (inset_top, inset_bottom)  # the zones keep clear of the strip (AD-030 §15)
            gui.draw()
        shown = open_menu()
        if shown is not None:
            shown.draw()

    @window.event
    def on_close():
        # AD-047 §8: the video's mpv render context and texture are freed while this window's GL context still exists;
        # pyglet's own `on_close` then closes the window
        app.release_likeness_video()

    if gui is not None:
        # Last: pyglet's `@window.event` handlers above share the top frame of the handler stack; pushing a frame now
        # puts the panel's input handlers above them without replacing any.
        gui.attach(blocked=lambda: open_menu() is not None)


def _variant_switch(command: str | None, hud: Hud | None, triad: OrientationTriad | None) -> bool:
    """GUI Phase A1: applies a variant window command (strip position / detail, triad corner / size) to the object
    that owns it. True = handled; False = not a variant command or its host part is missing (the key then goes on
    to `Application`, which has no such command). The change is its own feedback - this file posts no status
    (`tests/test_command_gate.py`: `src/main.py` never calls `set_status`)."""
    if hud is not None:
        if command == commands.HUD_POSITION_TOGGLE:
            hud.toggle_position()
            return True
        if command == commands.HUD_DETAIL_TOGGLE:
            hud.toggle_detail()
            return True
    if triad is not None:
        if command == commands.TRIAD_CORNER_TOGGLE:
            triad.toggle_corner()
            return True
        if command == commands.TRIAD_SIZE_TOGGLE:
            triad.toggle_size()
            return True
    return False


#: Rubber band / lasso colour (look `PROVISIONAL`): cool blue = select through the mesh (the default since
#: 2026-12-11); pale yellow while Alt is held = only what is visible (WP Toolbox Gaps A2, `Application.selection_through`).
BAND_RGB = (255, 236, 160)
BAND_THROUGH_RGB = (150, 205, 255)


def draw_selection_box(box: tuple[float, float, float, float], through: bool = False) -> None:
    """The Box Select rubber band (window pixels; look `PROVISIONAL`): a thin pale outline
    over the viewport, drawn like the menu (depth off, blending on); blue while it selects through."""
    from pyglet import gl, shapes

    x0, y0, x1, y1 = box
    rgb = BAND_THROUGH_RGB if through else BAND_RGB
    gl.glDisable(gl.GL_DEPTH_TEST)
    gl.glEnable(gl.GL_BLEND)
    gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
    shapes.Rectangle(x0, y0, x1 - x0, y1 - y0, color=(*rgb, 28)).draw()
    shapes.Box(x0, y0, x1 - x0, y1 - y0, thickness=1, color=(*rgb, 200)).draw()


_LASSO_DRAW: dict = {"points": None, "through": None, "batch": None, "shapes": None}


def draw_selection_lasso(points: list[tuple[float, float]], through: bool = False) -> None:
    """The Lasso Select outline (window pixels; look `PROVISIONAL`, same colours as the Box band): the path
    drawn so far plus a fainter closing line back to the first point; blue while it selects through. The
    line batch is rebuilt only when the outline grew or the colour changed, not every frame."""
    from pyglet import gl, graphics, shapes

    if len(points) < 2:
        return
    cache = _LASSO_DRAW
    if cache["points"] != points or cache["through"] != through:
        rgb = BAND_THROUGH_RGB if through else BAND_RGB
        batch = graphics.Batch()
        lines = [
            shapes.Line(a[0], a[1], b[0], b[1], thickness=1, color=(*rgb, 220), batch=batch)
            for a, b in zip(points, points[1:])
        ]
        lines.append(shapes.Line(points[-1][0], points[-1][1], points[0][0], points[0][1], thickness=1,
                                 color=(*rgb, 90), batch=batch))
        cache["points"], cache["through"], cache["batch"], cache["shapes"] = list(points), through, batch, lines
    gl.glDisable(gl.GL_DEPTH_TEST)
    gl.glEnable(gl.GL_BLEND)
    gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
    cache["batch"].draw()


#: AD-042 §20.5: the photo marks' look (`PROVISIONAL`): amber rings (a filled centre for an anchor name), white while
#: under the pointer or held; the name beside it with a dark shadow so it reads on any photo.
MARK_RGB = (255, 190, 60)
MARK_ACTIVE_RGB = (255, 255, 255)
MARK_RADIUS = 5.0
MARK_FONT_SIZE = 9
#: AD-042 §21.7: the model points (cyan squares like the outline's cyan = the model; magenta while `tracked`) and the
#: residual arrows (yellow, a two-stroke head, a dark shadow). `PROVISIONAL`.
POINT_RGB = (0, 230, 255)
POINT_TRACKED_RGB = (255, 60, 220)
POINT_HALF = 3.5
ARROW_RGB = (255, 225, 40)
ARROW_HEAD_PX = 9.0
ARROW_HEAD_DEG = 25.0

# marks: [(MarkDraw / PointDraw / ArrowDraw, its shapes)]
_MARKS_DRAW: dict = {"batch": None, "groups": None, "marks": []}


def _label_shapes(m, x: float, y: float, rgb, batch, groups) -> list:
    from pyglet import text

    return [text.Label(m.label, x=x + 1, y=y - 1, font_size=MARK_FONT_SIZE, color=(0, 0, 0, 200), batch=batch,
                       group=groups["back"]),
            text.Label(m.label, x=x, y=y, font_size=MARK_FONT_SIZE, color=(*rgb, 255), batch=batch,
                       group=groups["front"])]


def _mark_shapes(m, batch, groups) -> list:
    from pyglet import shapes

    back, front = groups["back"], groups["front"]
    active = m.state != "plain"
    rgb = MARK_ACTIVE_RGB if active else MARK_RGB
    r = MARK_RADIUS + (2.0 if active else 0.0)
    made = [
        shapes.Arc(m.x, m.y, r + 1.0, 24, thickness=3.0, color=(0, 0, 0, 150), batch=batch, group=back),
        shapes.Arc(m.x, m.y, r, 24, thickness=1.5, color=(*rgb, 255), batch=batch, group=front),
        shapes.Line(m.x - 2.0, m.y, m.x + 2.0, m.y, thickness=1.0, color=(*rgb, 255), batch=batch, group=front),
        shapes.Line(m.x, m.y - 2.0, m.x, m.y + 2.0, thickness=1.0, color=(*rgb, 255), batch=batch, group=front),
    ]
    if m.anchor:
        made.append(shapes.Circle(m.x, m.y, 1.6, color=(*rgb, 255), batch=batch, group=front))
    if m.label:
        made += _label_shapes(m, m.x + r + 4.0, m.y + 3.0, rgb, batch, groups)
    return made


def _point_shapes(p, batch, groups) -> list:
    """AD-042 §21.7: a model point - a small square with a dark rim."""
    from pyglet import shapes

    active = p.state != "plain"
    rgb = MARK_ACTIVE_RGB if active else POINT_TRACKED_RGB if p.tracked else POINT_RGB
    h = POINT_HALF + (1.0 if active else 0.0)
    made = [
        shapes.Rectangle(p.x - h - 1.0, p.y - h - 1.0, 2 * h + 2.0, 2 * h + 2.0, color=(0, 0, 0, 170), batch=batch,
                         group=groups["back"]),
        shapes.Rectangle(p.x - h, p.y - h, 2 * h, 2 * h, color=(*rgb, 255), batch=batch, group=groups["front"]),
    ]
    if p.label:
        made += _label_shapes(p, p.x + h + 4.0, p.y - 10.0, rgb, batch, groups)
    return made


def _arrow_segments(a) -> list[tuple[float, float, float, float]]:
    """The shaft from the model point to the arrow's end, then the head's two strokes back from the end."""
    import math

    dx, dy = a.x1 - a.x0, a.y1 - a.y0
    length = math.hypot(dx, dy)
    head = min(ARROW_HEAD_PX, 0.45 * length)
    ux, uy = (dx / length, dy / length) if length > 0.0 else (1.0, 0.0)
    out = [(a.x0, a.y0, a.x1, a.y1)]
    for sign in (1.0, -1.0):
        t = math.radians(ARROW_HEAD_DEG) * sign
        bx = -(ux * math.cos(t) - uy * math.sin(t))
        by = -(ux * math.sin(t) + uy * math.cos(t))
        out.append((a.x1, a.y1, a.x1 + head * bx, a.y1 + head * by))
    return out


def _arrow_shapes(a, batch, groups) -> list:
    """AD-042 §21.7: a residual arrow - three yellow strokes over three dark ones."""
    from pyglet import shapes

    made = []
    for group, thickness, color in ((groups["arrow_back"], 3.5, (0, 0, 0, 150)),
                                    (groups["arrow"], 1.5, (*ARROW_RGB, 255))):
        for x0, y0, x1, y1 in _arrow_segments(a):
            made.append(shapes.Line(x0, y0, x1, y1, thickness=thickness, color=color, batch=batch, group=group))
    return made


def _draw_look(m) -> tuple:
    """What decides an item's shapes beyond its place: a changed look rebuilds them, a changed place moves them."""
    from mirai.likeness_points import ArrowDraw, PointDraw

    if isinstance(m, ArrowDraw):
        return ("arrow",)
    if isinstance(m, PointDraw):
        return ("point", m.label, m.state, m.tracked)
    return ("mark", m.label, m.state, m.anchor)


def _set_line(line, x0: float, y0: float, x1: float, y1: float) -> None:
    """Both ends of a `pyglet.shapes.Line` with one translation and one vertex update (its public setters update once
    per coordinate: four times as much work for a stroke that moves 22 arrows every frame, AD-042 §21.11). Falls back
    to the public setters where pyglet lacks the private fields."""
    if hasattr(line, "_x2") and hasattr(line, "_update_translation") and hasattr(line, "_update_vertices"):
        line._x, line._y, line._x2, line._y2 = x0, y0, x1, y1
        line._update_translation()
        line._update_vertices()
    else:
        line.position = (x0, y0)
        line.x2, line.y2 = x1, y1


def _move_shapes(prev, m, parts) -> None:
    """`m` moved from `prev` with the same look: its shapes follow (no new text layout, §20.9)."""
    from pyglet import text

    if _draw_look(m)[0] == "arrow":
        segments = _arrow_segments(m)
        for i, part in enumerate(parts):
            _set_line(part, *segments[i % len(segments)])
        return
    dx, dy = m.x - prev.x, m.y - prev.y
    for part in parts:
        if isinstance(part, text.Label):
            part.position = (part.x + dx, part.y + dy, part.z)
        else:
            part.position = (part.x + dx, part.y + dy)


#: AD-051 (design §4.4, `PROVISIONAL`): anchor colours by state - auto cyan, artist orange, disabled grey, ⚠ yellow,
#: ? (re-snapped) magenta, confirmed green; the inset's landmarks without a correspondence dim grey
FACE_MAP_RGB = {"auto": (70, 210, 255), "artist": (255, 165, 60), "disabled": (140, 140, 148),
                "warn": (255, 230, 50), "tracked": (240, 110, 240), "confirmed": (190, 245, 110), "": (150, 150, 160)}
FACE_MAP_HALF = 4.0
_FACE_MAP_DRAW: dict = {"batch": None, "groups": None, "anchors": [], "dots": [], "frame": None, "line": None,
                        "label": None, "key": None}


def _face_map_reset() -> None:
    cache = _FACE_MAP_DRAW
    for parts in cache["anchors"]:
        for part in parts[1]:
            part.delete()
    for dot in cache["dots"]:
        dot.delete()
    for name in ("frame", "line", "label"):
        if cache[name] is not None:
            for part in (cache[name] if isinstance(cache[name], tuple) else (cache[name],)):
                part.delete()
    cache.update(batch=None, groups=None, anchors=[], dots=[], frame=None, line=None, label=None, key=None)


def _face_anchor_shapes(a, batch, groups) -> list:
    from pyglet import shapes

    rgb = FACE_MAP_RGB.get(a.look, FACE_MAP_RGB[""])
    h = FACE_MAP_HALF + (1.5 if a.selected else 0.0)
    rim = (255, 255, 255, 255) if a.selected else (0, 0, 0, 190)
    made = [shapes.Rectangle(a.x - h - 1.5, a.y - h - 1.5, 2 * h + 3.0, 2 * h + 3.0, color=rim, batch=batch,
                             group=groups["back"])]
    if a.hollow:  # A-5: in a preview the anchor is shown at its displayed place and takes no press
        made.append(shapes.Box(a.x - h, a.y - h, 2 * h, 2 * h, thickness=1.5, color=(*rgb, 255), batch=batch,
                               group=groups["front"]))
    else:
        made.append(shapes.Rectangle(a.x - h, a.y - h, 2 * h, 2 * h, color=(*rgb, 255), batch=batch,
                                     group=groups["front"]))
    return made


def draw_face_map(draw) -> None:
    """AD-051 §5: the Face Mapping room's anchors on the head (squares, colour by state), the selected / hovered
    correspondence's line from its inset landmark, and the inset (the canonical face's 468 landmarks in the main view's
    orientation) with its hover label. Window pixels; persistent shapes, moved or recoloured, never rebuilt per frame
    (the inset's dots are created once)."""
    from pyglet import gl, graphics, shapes, text

    cache = _FACE_MAP_DRAW
    if draw is None:
        _face_map_reset()
        return
    if cache["batch"] is None:
        cache["batch"] = graphics.Batch()
        cache["groups"] = {name: graphics.Group(order=i)
                           for i, name in enumerate(("inset_bg", "inset_dot", "inset_hi", "line", "back", "front",
                                                     "label"))}
    batch, groups = cache["batch"], cache["groups"]
    old = cache["anchors"]
    anchors = []
    for i, a in enumerate(draw.anchors):
        if i < len(old) and old[i][0] == a:
            anchors.append(old[i])
            continue
        if i < len(old):
            for part in old[i][1]:
                part.delete()
        anchors.append((a, _face_anchor_shapes(a, batch, groups)))
    for _a, parts in old[len(anchors):]:
        for part in parts:
            part.delete()
    cache["anchors"] = anchors
    inset = draw.inset
    if inset is not None:
        x, y, w, h = inset.box
        if cache["frame"] is None:
            cache["frame"] = (shapes.Rectangle(x, y, w, h, color=(18, 18, 22, 215), batch=batch, group=groups["inset_bg"]),
                              shapes.Box(x, y, w, h, thickness=1.0, color=(90, 90, 100, 255), batch=batch,
                                         group=groups["inset_bg"]))
        bg, border = cache["frame"]
        if (bg.x, bg.y, bg.width, bg.height) != (x, y, w, h):
            for part in (bg, border):
                part.x, part.y, part.width, part.height = x, y, w, h
        dots = cache["dots"]
        if not dots:
            for _k in range(len(inset.px)):
                dots.append(shapes.Rectangle(0, 0, 2.0, 2.0, color=(150, 150, 160, 255), batch=batch,
                                             group=groups["inset_dot"]))
        key = (inset.key, inset.looks, inset.selected, inset.hovered, inset.dot_rgb is not None)
        if key != cache["key"]:
            cache["key"] = key
            for k, dot in enumerate(dots):
                px, py = float(inset.px[k, 0]), float(inset.px[k, 1])
                look = inset.looks[k]
                regional = inset.dot_rgb is not None and not look  # AD-052: the regions on the inset
                size = 6.0 if k in (inset.selected, inset.hovered) else 4.0 if look or regional else 2.0
                visible = x <= px <= x + w and y <= py <= y + h
                dot.visible = visible
                dot.x, dot.y, dot.width, dot.height = px - size / 2, py - size / 2, size, size
                rgb = ((255, 255, 255) if k in (inset.selected, inset.hovered) else inset.dot_rgb[k] if regional
                       else FACE_MAP_RGB.get(look, FACE_MAP_RGB[""]))
                dot.color = (*rgb, 255)
        label = cache["label"]
        if inset.label:
            if label is None:
                label = cache["label"] = text.Label("", x=x + 6, y=y + h - 16, font_size=MARK_FONT_SIZE,
                                                    color=(255, 255, 255, 255), batch=batch, group=groups["label"])
            if label.text != inset.label:
                label.text = inset.label
            label.x, label.y = x + 6, y + h - 16
        elif label is not None:
            label.text = ""
    line = draw.line
    if line is not None:
        x0, y0, x1, y1, look = line
        rgb = FACE_MAP_RGB.get(look, FACE_MAP_RGB[""])
        if cache["line"] is None:
            cache["line"] = shapes.Line(x0, y0, x1, y1, thickness=1.5, color=(*rgb, 200), batch=batch,
                                        group=groups["line"])
        seg = cache["line"]
        seg.visible = True
        seg.x, seg.y, seg.x2, seg.y2 = x0, y0, x1, y1
        seg.color = (*rgb, 200)
    elif cache["line"] is not None:
        cache["line"].visible = False
    gl.glDisable(gl.GL_DEPTH_TEST)
    gl.glEnable(gl.GL_BLEND)
    gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
    batch.draw()


def draw_likeness_marks(items) -> None:
    """The photo marks (`likeness_marks.MarkDraw`: a ring with a cross and its name), the model points and the
    residual arrows (`likeness_points.PointDraw` / `ArrowDraw`, AD-042 §21.7), window pixels; drawn like the lasso
    (depth off, blending on). One batch, arrows under the points and marks; an item that only moved has its shapes
    moved, one whose look or name changed is rebuilt, the rest are kept - so a drag or a stroke creates nothing per
    frame."""
    from pyglet import gl, graphics

    cache = _MARKS_DRAW
    if cache["batch"] is None:
        cache["batch"] = graphics.Batch()
        cache["groups"] = {name: graphics.Group(order=i) for i, name in enumerate(("arrow_back", "arrow", "back", "front"))}
    batch, groups = cache["batch"], cache["groups"]
    old = cache["marks"]
    marks = []
    for i, m in enumerate(items):
        if i < len(old) and old[i][0] == m:
            marks.append(old[i])
            continue
        if i < len(old) and _draw_look(old[i][0]) == _draw_look(m):
            # moved only (a drag, a stroke): its shapes follow - a new label costs a text layout (ms on the reference PC)
            prev, parts = old[i]
            _move_shapes(prev, m, parts)
            marks.append((m, parts))
            continue
        if i < len(old):
            for part in old[i][1]:
                part.delete()
        kind = _draw_look(m)[0]
        build = _arrow_shapes if kind == "arrow" else _point_shapes if kind == "point" else _mark_shapes
        marks.append((m, build(m, batch, groups)))
    for _m, parts in old[len(marks):]:
        for part in parts:
            part.delete()
    cache["marks"] = marks
    if not marks:
        return
    gl.glDisable(gl.GL_DEPTH_TEST)
    gl.glEnable(gl.GL_BLEND)
    gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
    batch.draw()


def run(window, app: Application) -> None:
    """Frame tick + pyglet event loop; returns when the window closes."""
    status_seen = app.status_serial
    # WP-VIEW-PERF-01 Slice 2: mouse moves and wheel notches between two ticks pick the hover
    # once, in `_tick` (`Application.flush_hover`) - not once per event.
    app.coalesce_hover = True

    def _tick(dt: float) -> None:
        nonlocal status_seen
        # Keeps `viewport.sync()` running once per frame even without a
        # camera event (Stage B hook — no behavior change for this package).
        app.update_viewport(dt)
        # Console status (B3, E26): the fallback behind the HUD (`src/hud.py`, GUI Stage 1).
        if app.status_serial != status_seen:
            status_seen = app.status_serial
            print(app.status_message, flush=True)

    pyglet.clock.schedule_interval(_tick, 1 / 60.0)
    pyglet.app.run()


def make_gui(window, app: Application, services=None):
    """The panel layer (AD-030), or None when `imgui-bundle` is not installed: one stderr line, no panels, the rest of
    the window works as before. Import and context are lazy - nothing of imgui is touched until the first frame."""
    try:
        import imgui_bundle  # noqa: F401
    except ImportError:
        print("Panels aus: imgui-bundle fehlt (pip install -r requirements-dev.txt)", file=sys.stderr, flush=True)
        return None
    from gui.imgui_layer import ImguiLayer

    return ImguiLayer(window, app, services=services, areas=True)


def main() -> None:
    window = create_window()

    app = Application(keymap_path=KEYMAP_PATH)
    # AD-040 §8.2: the LookDev quality is a machine setting (`~/.mirai_bastel/lookdev_quality.json`), not the scene's
    from mirai.lookdev_quality_settings import default_path as lookdev_quality_path

    app.set_lookdev_quality_path(lookdev_quality_path())
    # AD-037 §14 (Manu 2026-11-25): the user's alphas and brush presets live in `~/.mirai_bastel/paint/`, never in scenes
    app.set_paint_user_dir(Path.home() / ".mirai_bastel" / "paint")
    print_input_listing(app)
    app.gizmo_enabled = True  # this window draws the gizmo (`draw_gizmo`); Labs on Application do not
    files = SceneFiles(app, gl_types=GL_TYPES)
    obj_files = ObjFiles(app)
    zbrush = ZBrushBridge(app, scene_path=lambda: files.current)

    entries = scene_entries()
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    if arg is not None and is_scene_file(arg):
        app.init_scene("cube", **GL_TYPES)
        if not files.load(arg):
            print(app.status_message, file=sys.stderr)
    elif arg == "cube":
        app.init_scene("cube", **GL_TYPES)
    elif arg is not None and arg in entries:
        # Registry name — the same entry list the SPACE menu shows.
        if not load_named_scene(app, arg, GL_TYPES):
            print(f"Failed to load scene '{arg}'", file=sys.stderr)
            app.init_scene("cube", **GL_TYPES)
    else:
        obj_path = Path(arg) if arg is not None else _DEFAULT_HEAD_OBJ
        try:
            app.init_scene("obj", obj_path=obj_path, **GL_TYPES)
        except Exception as exc:
            print(f"Failed to load '{obj_path}': {exc}", file=sys.stderr)
            app.init_scene("cube", **GL_TYPES)

    app.frame_scene()

    # Initial size/aspect so the first frame is not distorted (before any
    # resize or camera event has fired).
    app.set_viewport_size(window.width, window.height)

    # Temporary scene loader (PROVISIONAL): SPACE opens it at the cursor; the
    # scene-file rows come first and are re-read on every open.
    def load(name: str) -> bool:
        if zbrush.handles(name):
            return zbrush.activate(name)
        if obj_files.handles(name):
            return obj_files.activate(name)
        if files.handles(name):
            return files.activate(name)
        loaded = load_named_scene(app, name, GL_TYPES)
        if loaded:
            files.forget()
        return loaded

    def add(name: str) -> bool:
        if zbrush.handles(name):
            return zbrush.refuse_add(name)
        if obj_files.handles(name):
            return obj_files.refuse_add(name)
        if files.handles(name):
            return files.refuse_add(name)
        return add_named_reference(app, name)

    menu = SceneMenu(
        files.entries() + obj_files.entries() + zbrush.entries() + entries,
        load=load,
        add=add,
        refresh=lambda: files.entries() + obj_files.entries() + zbrush.entries() + scene_entries(),
    )
    add_menu = SceneMenu(
        add_mesh_entries(),
        load=lambda name: add_primitive_named(app, name),
        title="Add Mesh (Shift+A)",
    )
    mirror_menu = SceneMenu(
        mirror_entries(),
        load=lambda name: run_mirror_entry(app, name),
        title="Mirror (Shift+M) - mode 4, selected objects",
    )
    from gui.menus import Services

    services = Services(
        files=files,
        obj_files=obj_files,
        primitives=add_mesh_entries,
        add_primitive=lambda name: add_primitive_named(app, name),
        add_base=lambda name: add_asset_object(app, name),
        scenes=scene_entries,
        load_scene=lambda name: _load_example(name),
        add_reference=lambda name: add_named_reference(app, name),
        zbrush=zbrush,
        state_dir=Path.home() / ".mirai_bastel",  # Datei-Browser: zuletzt benutzte Ordner und Dateien
    )
    gui = make_gui(window, app, services)

    def _load_example(name: str) -> bool:
        loaded = load_named_scene(app, name, GL_TYPES)
        if loaded:
            files.forget()
        return loaded

    install_handlers(
        window,
        app,
        menu=menu,
        save=gui.save if gui is not None else files.save,
        morph=lambda: send_to_morph_lab(app),
        add_menu=add_menu,
        mirror_menu=mirror_menu,
        hud=Hud(app.bindings),
        triad=OrientationTriad(),
        gui=gui,
    )
    pyglet.clock.schedule_interval(lambda dt: zbrush.tick(), POLL_SECONDS)
    run(window, app)


if __name__ == "__main__":
    main()
