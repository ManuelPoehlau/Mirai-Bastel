"""Benannte User-Commands für den Viewport-Praxistest.

Vertrag: INPUT_COMMAND_TOOL_CONTRACT.md — ein Command ist eine benannte
Benutzeraktion, KEIN Hotkey und KEIN physischer Input. Ein Hotkey/Mouse-
Binding ist nur eine von mehreren möglichen Möglichkeiten, ein Command
aufzurufen.

Diese Konstanten sind bewusst schlichte Strings (kein Framework). Sie
werden von `input_binding.BindingSet` und den Window-Klassen verwendet.
"""

from __future__ import annotations

# --- Selection Modes -----------------------------------------------------
SET_VERTEX_MODE = "SetVertexMode"
SET_EDGE_MODE = "SetEdgeMode"
SET_FACE_MODE = "SetFaceMode"
# AD-021 M1: Objekt-Modus (V1_SPEC §2, Taste `4`).
SET_OBJECT_MODE = "SetObjectMode"

# --- History --------------------------------------------------------------
UNDO = "Undo"
REDO = "Redo"

# --- Interaktion ----------------------------------------------------------
# SELECT* sind Klick-Commands (WP-06 B2, Selection-Modifier-Variante AP-03):
# SELECT ersetzt die Auswahl durch das getroffene Element (Klick ins Leere
# leert sie); ADD/REMOVE/TOGGLE ändern nur das getroffene Element, ein Klick
# ins Leere lässt die Auswahl unverändert.
SELECT = "Select"
SELECT_ADD = "SelectAdd"
SELECT_REMOVE = "SelectRemove"
SELECT_TOGGLE = "SelectToggle"
# SELECT_DRAG* sind Drag-Commands (2026-10-15, Box KEEP + Paint, Manu: "Startpunkt
# entscheidet"): der Press-Punkt entscheidet - im leeren Raum Box, auf dem Mesh Paint.
# SELECT_DRAG ersetzt die Auswahl, SELECT_DRAG_ADD fügt hinzu, SELECT_DRAG_REMOVE nimmt weg (2026-12-11, Manu:
# "Auswahl wegnehmen mit Strg und Drag" für Box, Lasso und Paint; Ctrl+Drag war bis 2026-10-28 Tweak).
SELECT_DRAG = "SelectDrag"
SELECT_DRAG_ADD = "SelectDragAdd"
SELECT_DRAG_REMOVE = "SelectDragRemove"
SELECT_DRAG_COMMANDS = frozenset({SELECT_DRAG, SELECT_DRAG_ADD, SELECT_DRAG_REMOVE})
# LASSO_ARM (2026-10-21, Manu: "Lasso kommt auch in die Production"; Taste `PROVISIONAL`): solange die
# Taste gehalten wird, wird aus dem LMB-Drag (SELECT_DRAG / SELECT_DRAG_ADD) ein Lasso-Polygon statt
# Box/Paint. Wie W/E/R eine Halte-Taste; Shift fügt hinzu, kein Modifier ersetzt.
LASSO_ARM = "LassoArm"
# PIVOT_PLACE (2026-10-28, Manu U-1 "hold to place"; key `PROVISIONAL`): while the key is held an LMB click places
# the Working Pivot (`mirai.pivot`); a tap without a click switches it off / on again.
PIVOT_PLACE = "PivotPlace"
# TWEAK (2026-10-15, Tweak Lab V2 "Silo" KEEP): ein LMB-Drag transformiert mit dem zuletzt
# gewählten W/E/R (Start: Move) die Auswahl, ohne Auswahl das Element unter dem Press-Punkt.
# 2026-10-28 (Manu A3): die Ctrl+LMB-Drag-Bindung ist entfernt, der Command bleibt bindbar (E4).
# Nutzerseitig heißt "Tweak" jetzt die Halte-Geste W/E/R + Maus (Manu A2).
TWEAK = "Tweak"
# MOVE ist das explizite modale Move-Command (WP-02): Es wird über die
# Mapping-Schicht auf das MoveTool geroutet — Bindings (z. B. M oder G)
# verändern das Tool nicht.
MOVE = "Move"
# ROTATE/SCALE sind die modalen Transform-Commands (WP-03): Routing über
# tool_for_command() auf RotateTool/ScaleTool, gleiche Lifecycle-Verträge.
ROTATE = "Rotate"
SCALE = "Scale"
# CONSTRAIN_* schalten einen sticky Achsen-/Ebenen-Constraint um (WP-06 B4,
# Modell seit B4.1 wie im Playground: Toggle, gilt für jede folgende Transform-
# Geste, auch ohne gehaltenes Tool). Die Ebenen-Commands benennen die Ebene;
# welche Taste sie auslöst (Blender: Shift+Achse schließt diese Achse aus),
# entscheidet allein die Bindung.
CONSTRAIN_AXIS_X = "ConstrainAxisX"
CONSTRAIN_AXIS_Y = "ConstrainAxisY"
CONSTRAIN_AXIS_Z = "ConstrainAxisZ"
CONSTRAIN_PLANE_XY = "ConstrainPlaneXY"
CONSTRAIN_PLANE_XZ = "ConstrainPlaneXZ"
CONSTRAIN_PLANE_YZ = "ConstrainPlaneYZ"
CLEAR_SELECTION = "ClearSelection"
CANCEL = "Cancel"

# --- Navigation (Viewport-only, keine Model-Operation) --------------------
ORBIT = "Orbit"
PAN = "Pan"
ZOOM = "Zoom"
# WP Ortho / Views (Manu V-2, 2026-10-28): Ortho <-> Persp at any time. View state (no History, not saved),
# allowed during gestures like the display keys. The snap to a standard view is Shift during an Alt+LMB orbit
# (V-1, fixed modifier grammar, `bindings.FIXED_MODIFIER_RULES`), not a command.
TOGGLE_ORTHO = "ToggleOrtho"

# --- Paint Room (AD-037 §8 Phase 2, `PROVISIONAL`): the brush opacity one step up / down (the `paint` context's wheel;
# the radius is the Soft radius wheel, read by the room's session).
PAINT_OPACITY_UP = "PaintOpacityUp"
PAINT_OPACITY_DOWN = "PaintOpacityDown"

# --- Display Modes / Viewport-Anzeige (Viewport-only) ---------------------
CYCLE_DISPLAY_MODE = "CycleDisplayMode"
TOGGLE_WIREFRAME_OVERLAY = "ToggleWireframeOverlay"
SET_SHADED = "SetShaded"
SET_FLAT_SHADED = "SetFlatShaded"
SET_WIREFRAME = "SetWireframe"
# Saved regions (Manu 2026-10-25): show / hide the regions' colours on the faces (view state, default on).
TOGGLE_REGION_TINT = "ToggleRegionTint"
# AD-021 M2-0 (§7.3 RD-2, `PROVISIONAL`): alle Referenzen schattiert <-> Ghost.
TOGGLE_REFERENCE_GHOST = "ToggleReferenceGhost"
# Worklight (Shading Lab promoted 2026-10-15; Tasten `PROVISIONAL`): Preset wechseln,
# Bezugsraum Kamera <-> Welt.
CYCLE_LIGHT_PRESET = "CycleLightPreset"
TOGGLE_LIGHT_SPACE = "ToggleLightSpace"
# Look-Zeilen (AD-024 §8, Tasten `PROVISIONAL`, vorläufig bis zur GUI): eine Zeile wählen (Licht-Werte
# aus dem Shading Lab) und ihren Wert in Stufen ändern; FINE = die kleine Stufe des Lab.
LOOK_ROW_PREV = "LookRowPrev"
LOOK_ROW_NEXT = "LookRowNext"
LOOK_VALUE_DEC = "LookValueDec"
LOOK_VALUE_INC = "LookValueInc"
LOOK_VALUE_DEC_FINE = "LookValueDecFine"
LOOK_VALUE_INC_FINE = "LookValueIncFine"
# Licht ziehen (Manu 2026-10-24, AD-024 Q-L2): Taste halten + Maus bewegen dreht das Key-Licht
# (dx Azimut, dy Höhe), loslassen beendet. Ansichts-Zustand, kein Undo-Schritt.
LIGHT_DRAG = "LightDrag"

# TOGGLE_HUD (GUI Stufe 1, 2026-10-23; Artist Input Truth `application.toggle_hud` = H): die
# Zustandsanzeige des Fensters zeigen/verbergen. Ein Fenster-Command (Kontext `WINDOW_CONTEXT`):
# der Entry-Point (`src/main.py`, `src/hud.py`) löst ihn über die Bindings auf und behandelt ihn
# selbst, `Application` kennt ihn nicht (sie besitzt keinen HUD-Zustand).
TOGGLE_HUD = "ToggleHud"
# Further window commands (AD-013 addendum 2026-10-28, context `WINDOW_CONTEXT`, keys `PROVISIONAL`): the
# window handles them itself, as TOGGLE_HUD, and only when its host passed the matching hook (menu, save,
# morph bridge); otherwise the key goes on to `Application`. Until 2026-10-28 these keys were literals in
# `src/main.py`, outside the BindingSet.
OPEN_SCENE_MENU = "OpenSceneMenu"
OPEN_ADD_MENU = "OpenAddMenu"
OPEN_MIRROR_MENU = "OpenMirrorMenu"
SAVE_SCENE = "SaveScene"
SEND_TO_MORPH_LAB = "SendToMorphLab"
TOGGLE_SYMMETRY_DISPLAY = "ToggleSymmetryDisplay"
# GUI Phase A1 (2026-11-03, window context, keys `PROVISIONAL`): session variants of the practical test, not saved -
# the status strip top <-> bottom and compact <-> full, the orientation triad's corner and size. H stays show / hide.
HUD_POSITION_TOGGLE = "HudPositionToggle"
HUD_DETAIL_TOGGLE = "HudDetailToggle"
TRIAD_CORNER_TOGGLE = "TriadCornerToggle"
TRIAD_SIZE_TOGGLE = "TriadSizeToggle"
WINDOW_COMMANDS = frozenset(
    {
        TOGGLE_HUD,
        HUD_POSITION_TOGGLE,
        HUD_DETAIL_TOGGLE,
        TRIAD_CORNER_TOGGLE,
        TRIAD_SIZE_TOGGLE,
        OPEN_SCENE_MENU,
        OPEN_ADD_MENU,
        OPEN_MIRROR_MENU,
        SAVE_SCENE,
        SEND_TO_MORPH_LAB,
        TOGGLE_SYMMETRY_DISPLAY,
    }
)

# --- Objekt-Platzierung (AD-021 M2-3, L-3; Namen und Tasten `PROVISIONAL`) ----
# Apply = Platzierung ins Mesh übernehmen (Max "Reset XForm"); Clear = Platzierung auf
# Identität, das Mesh bleibt, das Objekt springt. Nur in Modus `4`.
APPLY_TRANSFORM = "ApplyTransform"
CLEAR_TRANSFORM = "ClearTransform"
# Referenz an/aus für die in Modus `4` ausgewählten Objekte (Manu 2026-10-16: ein einfacher Klick,
# der umschaltet, ist verwirrend - Q-12 revidiert; Taste `PROVISIONAL`).
TOGGLE_REFERENCE = "ToggleReference"

# --- Objekt-Verwaltung (Outliner, Manu 2026-11-07; Namen `PROVISIONAL`, bewusst OHNE Standardtaste) ----
# Ausblenden/Einblenden, Duplizieren und Gruppen für die in Modus `4` ausgewählten Objekte. Die Tasten
# bestimmt Manu (Vorschlag in der Doku); bis dahin laufen sie über `dispatch_command`/API und das Outliner-Panel.
HIDE_OBJECTS = "HideObjects"
ISOLATE_OBJECTS = "IsolateObjects"
SHOW_ALL_OBJECTS = "ShowAllObjects"
DUPLICATE_OBJECTS = "DuplicateObjects"
GROUP_OBJECTS = "GroupObjects"
UNGROUP_OBJECTS = "UngroupObjects"
SELECT_OBJECT_GROUP = "SelectObjectGroup"
# Copy / Paste (Manu 2026-11-07: "4 > Objekt auswählen STRG+C STRG+V, der Klassiker"): Copy remembers the selected
# objects, Paste makes an independent copy of them (same as Duplicate, from the remembered objects).
COPY_OBJECTS = "CopyObjects"
PASTE_OBJECTS = "PasteObjects"
OBJECT_MANAGEMENT_COMMANDS = (
    HIDE_OBJECTS, ISOLATE_OBJECTS, SHOW_ALL_OBJECTS, DUPLICATE_OBJECTS, GROUP_OBJECTS, UNGROUP_OBJECTS,
    SELECT_OBJECT_GROUP, COPY_OBJECTS, PASTE_OBJECTS,
)

# --- Attach (AD-031 P2; names `PROVISIONAL`, deliberately WITHOUT a default key) ----
# Mode `4`: the selected objects become islands in the edit object's mesh and are removed, one Undo step. Reached
# through the "Mesh" menu, the outliner context menu (O-13) and `dispatch_command`. "Take destination look" is the
# explicit variant of D1; the O-5 override (unweighted points into a bound mesh) is `Application.attach_objects`'
# parameter, asked for by the GUI prompt, never a command of its own.
ATTACH = "Attach"
ATTACH_TAKE_LOOK = "AttachTakeLook"
ATTACH_COMMANDS = (ATTACH, ATTACH_TAKE_LOOK)

# --- Detach / Select Linked (AD-031 P3; names `PROVISIONAL`, deliberately WITHOUT a default key) ----
# Detach, mode `3`: the selected faces (with their mirror partners under a symmetry definition) become a new object
# at the same place, removed from the edit object - one Undo step. Select Linked, modes `1`/`2`/`3`: adds the
# face-connected part under the cursor (the hovered element) to the selection. Reached through the "Mesh" menu
# (Detach), the SPACE menu (Select Linked: the element under the cursor when SPACE was pressed) and
# `dispatch_command`; a key only once Manu binds one in `config/keymap.json`.
DETACH = "Detach"
SELECT_LINKED = "SelectLinked"

# --- Weld (AD-031 P4; name `PROVISIONAL`, deliberately WITHOUT a default key) ----
# Weld, mode `1`: the selected, unconnected points within a world-space distance fall into one point per group (the
# group's centroid, W1-W11) - one Undo step. Reached through "Mesh > Weld…" (a window with the distance as a number
# field and a preview) and `dispatch_command` (with the provisional default distance, AD-031 §4.1).
WELD = "Weld"

# --- Bridge (AD-031 P5; name `PROVISIONAL`, deliberately WITHOUT a default key) ----
# Bridge, mode `1` / `2`: quads between the two closed borders the selection touches (same number of points, O-11) -
# no new points, no UVs, no region; one Undo step. Reached through "Mesh > Bridge" and `dispatch_command`.
BRIDGE = "Bridge"

# CONNECT (WP-06 B6, AD-017 "Contextual C"): global, nicht Topology-Lab —
# 1 Edge selektiert → Split; 2+ Edges → Edge Connect (per-face); 2+ Vertices
# → Vertex Connect (per-face); leere Auswahl → Knife-Session (WP-06 B7).
# Siehe `mirai.topology.contextual_c` /
# `mirai.application.Application._connect_command`.
CONNECT = "Connect"
# KNIFE_COMMIT (WP-06 B7, Artist Input Truth `topology.knife_commit`): schließt
# eine laufende Knife-Session als genau einen History-Eintrag ab. Nur im
# KNIFE_CONTEXT gebunden (Enter). Abbrechen = CANCEL, Undo/Redo des letzten
# Schnitts = UNDO/REDO, während der Session auf die Session-History geroutet.
KNIFE_COMMIT = "KnifeCommit"
# KNIFE_LIFT (WP-KNIFE-01 UX2, Artist Input Truth `topology.knife_lift`, Manu
# 2026-10-02): Stift absetzen — beendet die aktuelle Kette der Knife-Session
# ohne Commit, der nächste Klick beginnt eine neue. Nur im KNIFE_CONTEXT
# gebunden (E und ein RMB-Klick, Blender 2.79 / 3.0+ "New Cut").
KNIFE_LIFT = "KnifeLift"
# KNIFE_MIRROR_VARIANT (AD-SYM-03, key `PROVISIONAL`): the mirror preview variant V-a -> V-b -> V-c of a
# symmetric Knife session; outside one it does nothing. Only bound in the KNIFE_CONTEXT (V). A literal in
# `Application._knife_key` until 2026-10-28 (AD-013 addendum, K-1).
KNIFE_MIRROR_VARIANT = "KnifeMirrorVariant"

# DELETE / DISSOLVE / DISSOLVE_NO_CLEANUP (WP Delete/Dissolve, docs/
# WP_DELETE_DISSOLVE_PLAN.md): global, wirken auf die Auswahl des aktiven
# Komponentenmodus. DELETE entfernt destruktiv (Loch). DISSOLVE entfernt
# bewahrend mit Cleanup (Edge/Face: übrig bleibende 2er-Vertices weg) und ist
# im Vertex-Modus die eine Vertex-Dissolve-Operation; DISSOLVE_NO_CLEANUP lässt
# die 2er-Vertices stehen und hat im Vertex-Modus keine Wirkung (keine
# Variante, §0.2.2). Welche Taste welche Variante trägt, entscheidet allein die
# Bindung. Siehe `mirai.topology.delete_dissolve` /
# `mirai.application.Application._removal_command`.
DELETE = "Delete"
DISSOLVE = "Dissolve"
DISSOLVE_NO_CLEANUP = "DissolveNoCleanup"

# SYMMETRY_CYCLE (AD-SYM-04 Slice A1, Q-1 = E-1, Manu 2026-10-14): global; schaltet die
# Symmetrie-Definition des Meshs aus → X → Y → Z → aus (E1-Ebene durch den Ursprung, E3-Seam,
# `mirai.symmetry_axis`), je ein Undo-Schritt. Ignoriert, solange W/E/R/T scharf ist oder eine
# Knife-Session läuft (wie `C`). Siehe `mirai.controllers.symmetry.SymmetryController.cycle`.
SYMMETRY_CYCLE = "SymmetryCycle"

# Mask Geometry (docs/future_ideas/MODELING.md, Priorität 1; `PROVISIONAL`): state commands like the
# constraints - they start no interaction, change no mesh and write no History. MASK_TOGGLE masks the
# selected vertices (unmasks them if all are already masked), MASK_INVERT inverts the mask,
# MASK_CLEAR removes it. A masked vertex is skipped by Move / Rotate / Scale / Smooth / Relax (`mirai.mask`).
MASK_TOGGLE = "MaskToggle"
MASK_INVERT = "MaskInvert"
MASK_CLEAR = "MaskClear"

# Hide / Isolate / Show all (docs/future_ideas/MODELING.md, Priorität 1; `PROVISIONAL`): state commands like
# the mask - no History, no mesh change, refused during a running gesture. HIDE_SELECTION hides the selected
# elements (and their mirror partners), ISOLATE_SELECTION hides everything else, SHOW_ALL shows everything.
HIDE_SELECTION = "HideSelection"
ISOLATE_SELECTION = "IsolateSelection"
SHOW_ALL = "ShowAll"
# HIDE_HALF (Manu 2026-12-10, Alt+Shift+H in keymap.json): with symmetry on, hide one mirror half (the
# side under the cursor, else the side facing the camera; again: the other side). Symmetry stays on: the visible half
# is edited, the hidden half follows as its mirror (`mirai.hidden`, `HiddenSet.blocking`).
HIDE_HALF = "HideHalf"

# Saved regions / polygroups (docs/future_ideas/MODELING.md, Priorität 1; AD-REGIONS-01; `PROVISIONAL`). Group first,
# name later (Manu 2026-10-25): NEW makes the faces of the selection (all corners selected) a new group `Group N` - it
# never overwrites another group, the faces leave their old group - and that group becomes the active one (UI state).
# REGION_NEXT / REGION_PREV cycle the active group through the existing ones. ADD / REMOVE change it, NAME saves it as a
# named set (cycles the free set names, then back to `Group N`; the app has no text input), SELECT / SELECT_ADD write
# the normal selection, ISOLATE / MASK reuse Hide and Mask on the whole group, DELETE removes it. The edits are one Undo
# step each (the regions live in the Mesh).
REGION_NEXT = "RegionNext"
REGION_PREV = "RegionPrev"
REGION_NEW = "RegionNew"
REGION_NAME = "RegionName"
REGION_ADD = "RegionAdd"
REGION_REMOVE = "RegionRemove"
REGION_SELECT = "RegionSelect"
REGION_SELECT_ADD = "RegionSelectAdd"
REGION_ISOLATE = "RegionIsolate"
REGION_MASK = "RegionMask"
REGION_DELETE = "RegionDelete"
# Mask by Polygroup (Manu 2026-10-25, ZBrush-like): a toggle. While on, every gesture (W/E/R, Smooth / Relax, the
# Soft preview) treats everything outside the groups of its selection (else the hovered element) as masked, for that
# gesture only; the artist's own mask is untouched.
GROUP_MASK_TOGGLE = "GroupMaskToggle"
# REGION_CLICK (Manu 2026-10-25, ZBrush-like): Shift+Ctrl+Klick on the groups under the cursor (a hovered vertex or
# edge takes every group it touches). Nothing hidden: isolates them; they are all that is visible: inverts the
# visibility (the rest visible, they hidden); something else hidden already: hides them as well. Empty space shows
# everything. A click-only gesture: Shift+Ctrl has no drag binding, so a drag never becomes the click.
REGION_CLICK = "RegionClick"

# RESYMMETRIZE (AD-SYM-04 Slice A3, §10 R-a; Manu 2026-10-14: „Re Symmtrizes kommt mit in die App"):
# global; mit genau einem ausgewählten Vertex öffnet es die Re-Symmetrize-Vorschau (Plan einmal
# gerechnet), ein zweiter Druck führt sie aus (ein Undo-Schritt), Esc schließt sie. Solange sie
# offen ist, gehört sie `Application` (`interaction_owner` "resymmetrize"). Siehe
# `mirai.resymmetrize` / `mirai.controllers.symmetry.SymmetryController.open`.
RESYMMETRIZE = "ReSymmetrize"

# SEAM_TO_PLANE (Manu 2026-11-03, Lösung B „Seam auf Ebene legen"): legt die ausgewählten Punkte (jeder Modus)
# exakt auf die Symmetrie-Ebene und ergänzt die Seam um die Edges an ihnen, die danach ganz auf der Ebene liegen;
# ein Undo-Schritt. Repariert eine bei Symmetrie aus verschobene Mittel-Naht, damit Re-Symmetrize wieder geht.
# Siehe `mirai.symmetry_axis.plan_seam_to_plane` / `SymmetryController.seam_to_plane`.
SEAM_TO_PLANE = "SeamToPlane"

# Practical-test session switches (2026-10-28, Manu A1/A4; keys `PROVISIONAL`, nothing is saved):
# CONSTRAINT_MODE_TOGGLE = axis constraints one-shot <-> sticky, GIZMO_SIZE_CYCLE = gizmo size S -> M -> L.
CONSTRAINT_MODE_TOGGLE = "ConstraintModeToggle"
GIZMO_SIZE_CYCLE = "GizmoSizeCycle"

# --- Topology Lab (Context "topology") ------------------------------------
SPLIT_EDGE = "SplitEdge"
# COLLAPSE (WP Toolbox Gaps B1, Manu 2026-10-23): global on Shift+C, no longer a Topology-Lab
# command. Each connected group of the V/E/F selection falls into one point at its centroid
# (`mirai.topology.collapse`, `mirai.application.Application._collapse_command`).
COLLAPSE = "Collapse"
EDGE_LOOP = "EdgeLoop"
EDGE_RING = "EdgeRing"
LOOP_INSERT = "LoopInsert"
LOOP_SLIDE = "LoopSlide"
# SURFACE_SLIDE (Surface Slide, audit 2026-11-14 §13.4): global hold key like G; the selected (else hovered) vertices
# slide across the drawn surface (`mirai.surface_slide`, `controllers.gestures.SurfaceSlideGesture`). Key J: Manu
# 2026-11-15 (E6).
SURFACE_SLIDE = "SurfaceSlide"
# EXTRUDE (WP-06 B9): global, hold-key-hover like Move/Rotate/Scale - routed via
# tool_for_command() to `mirai.topology.extrude.ExtrudeTool`; the Topology-Lab
# Alt+E binding is gone. Face mode only.
EXTRUDE = "Extrude"

# SMOOTH / RELAX (WP Toolbox Gaps C2, Manu 2026-10-23): global hold keys like G. A tap = one fixed step,
# hold + drag right/left = more/less strength live, release commits, Esc restores
# (`mirai.topology.smooth`, `Application._smooth_*`). Keys S / Alt+S are `PROVISIONAL`.
SMOOTH = "Smooth"
RELAX = "Relax"

# INFLATE / PINCH (2026-11-15, `PROVISIONAL`): global hold keys in the Smooth family. Hold + drag right/left = the
# signed amount live (inflate / deflate along the normals; pinch / spread towards the selection), release commits, Esc
# restores (`mirai.topology.inflate_pinch`, `controllers.gestures.DeformGesture`). PINCH_DIRECTION_CYCLE steps the
# sticky Pinch direction radial -> loop -> ring. Keys Shift+I / Shift+P / Alt+P are engineering keys, not in keymap.json.
INFLATE = "Inflate"
PINCH = "Pinch"
PINCH_DIRECTION_CYCLE = "PinchDirectionCycle"

# BRUSH MODE (2026-11-29, Manu: "Brush Mode", M1; `PROVISIONAL`): a session (`controllers.brush_mode`) in which LMB drag is the stroke
# of the active brush (Manu 2026-11-30; Shift = Smooth). BRUSH_MODE_TOGGLE (Alt+B) is resolved from the `brush` context also
# while the mode is off; the four brush commands (they only choose the brush) only while it is on (`BindingSet` context
# "brush", bare P / I / S / R and Ctrl+P / Ctrl+I).
BRUSH_MODE_TOGGLE = "BrushModeToggle"
BRUSH_PINCH = "BrushPinch"
BRUSH_INFLATE = "BrushInflate"
BRUSH_SMOOTH = "BrushSmooth"
BRUSH_RELAX = "BrushRelax"
#: Revert (Manu 2026-12-06, B of the isolating tools, `PROVISIONAL` key B): on a morph target's editing view the stroke takes the
#: points back to the base shape (ZBrush's Morph Brush); refused elsewhere.
BRUSH_REVERT = "BrushRevert"
BRUSH_COMMANDS = (BRUSH_PINCH, BRUSH_INFLATE, BRUSH_SMOOTH, BRUSH_RELAX, BRUSH_REVERT)

# INSET / BEVEL (2026-10-29, Manu "Inset (Polygons), Chamfer/Bevel (Edges, Vertices)", Grundfunktion;
# `PROVISIONAL`): global hold keys like T. Hold + drag right/left = width, release commits, Esc restores
# (`mirai.topology.inset` / `mirai.topology.bevel`, `Application._offset_*`). INSET has no default binding:
# `I` in face mode resolves to it (`I` in edge mode stays LOOP_INSERT). BEVEL works on the vertices, the
# edges or the faces' edges of the active mode.
INSET = "Inset"
BEVEL = "Bevel"

# TOGGLE_TRANSFORM_SPACE (WP Toolbox Gaps C1, the Playground's `K`, `PROVISIONAL`): global, World <->
# Normal for the axis constraints and the gizmo (`mirai.transform_space`); state like a constraint.
TOGGLE_TRANSFORM_SPACE = "ToggleTransformSpace"

# --- Selection steps (WP Toolbox Gaps A1, Manu 2026-10-23; `mirai.topology.selection_steps`) ---
# Global, like Shift+L / Shift+R: no History step (a selection change, like a click).
# SELECT_GROW / SELECT_SHRINK: active mode V/E/F. LOOP_GROW / LOOP_SHRINK (Shift+Up / Shift+Down,
# Manu): the open pieces of selected loop edges at both ends. LOOP_NEXT / LOOP_PREVIOUS
# (Shift+Right / Shift+Left, Manu): the parallel loop on that screen side. Loop steps: edge mode.
SELECT_GROW = "SelectGrow"
SELECT_SHRINK = "SelectShrink"
LOOP_GROW = "LoopGrow"
LOOP_SHRINK = "LoopShrink"
LOOP_NEXT = "LoopNext"
LOOP_PREVIOUS = "LoopPrevious"

# --- Border / Cap (Manu 2026-10-25; `mirai.topology.border`, keys `PROVISIONAL`) ---------------
# BORDER_SELECT (B): V/E = the whole open border(s) the selection touches (nothing selected = every
# border), F = the outline of the selected faces as edges; a selection change, no History step.
# CAP (Shift+B; Blender Fill, 3ds Max Cap): each closed border the selection touches gets one face; one Undo step,
# mirrored under symmetry (`symmetry_declarations.CAP_COORDINATORS`).
BORDER_SELECT = "BorderSelect"
CAP = "Cap"

# --- Soft Selection (WP-SOFT-01 S2a, AD-020; PROVISIONAL) --------------------------
# State commands like the constraints: they start no interaction and change no mesh;
# they set the sticky soft settings that the next gesture reads at begin(). Which input
# carries which command is the binding's business (the radius direction included).
SOFT_TOGGLE = "SoftToggle"
SOFT_RADIUS_UP = "SoftRadiusUp"
SOFT_RADIUS_DOWN = "SoftRadiusDown"
SOFT_CURVE_CYCLE = "SoftCurveCycle"
SOFT_METRIC_CYCLE = "SoftMetricCycle"
# S2d (S2c verdict, Manu 2026-10-11): Ctrl+wheel shapes the `custom` curve (rounder = smaller
# exponent, sharper = larger; selecting `custom` is part of it); the bands can be switched off.
SOFT_CURVE_SHAPE_ROUNDER = "SoftCurveShapeRounder"
SOFT_CURVE_SHAPE_SHARPER = "SoftCurveShapeSharper"
SOFT_BANDS_TOGGLE = "SoftBandsToggle"
#: 2026-10-22 (`PROVISIONAL`): vertex bands <-> face shading; display only, like SOFT_BANDS_TOGGLE.
SOFT_VIEW_MODE_CYCLE = "SoftViewModeCycle"
#: 2026-10-22 (`PROVISIONAL`): the look of the influence display (mono / tint / color); display only.
SOFT_LOOK_CYCLE = "SoftLookCycle"
#: 2026-10-22 (`PROVISIONAL`, AD-020 "Loop / Ring flow"): the Loop / Ring balance one step towards Loop / Ring;
#: sticky, and taken live by a running Soft gesture like the radius.
SOFT_FLOW_LOOP = "SoftFlowLoop"
SOFT_FLOW_RING = "SoftFlowRing"

# --- SubD preview (2026-10-23, `mirai.subdivision`; keys `PROVISIONAL`, context "subd") ------
#: View state only (no mesh change, no History): off -> smooth + cage -> smooth + isolines.
SUBD_CYCLE_VIEW = "SubdCycleView"
SUBD_LEVEL_1 = "SubdLevel1"
SUBD_LEVEL_2 = "SubdLevel2"
SUBD_LEVEL_3 = "SubdLevel3"
#: The cage hidden by the smooth surface <-> always visible.
SUBD_TOGGLE_CAGE_DEPTH = "SubdToggleCageDepth"
#: The opacity of the secondary line system (the cage in the isoline view), one step.
SUBD_CYCLE_SECONDARY = "SubdCycleSecondary"

# --- Articulation (EX-A / H02) -----------------------------------------------
ARTICULATION_RESTORE = "ArticulationRestore"
# --- Morph targets (AD-025 Phase 3, 2026-10-27; `mirai.morph_targets`, keys `PROVISIONAL`, context "morph") ---
#: New / rename / delete the edit mesh's target: one Undo step each (a layer-only step).
MORPH_NEW = "MorphNew"
MORPH_RENAME = "MorphRename"
MORPH_DELETE = "MorphDelete"
#: Base <-> the target's editing view beside it (H4); view state, no Undo step.
MORPH_EDIT_TOGGLE = "MorphEditToggle"
#: The weight (view state: no Undo step, not saved, F-11). MORPH_WEIGHT_DRAG is the hold key: mouse
#: motion sets the weight, a tap toggles 0 % <-> the last weight.
MORPH_WEIGHT_UP = "MorphWeightUp"
MORPH_WEIGHT_DOWN = "MorphWeightDown"
MORPH_WEIGHT_UP_FINE = "MorphWeightUpFine"
MORPH_WEIGHT_DOWN_FINE = "MorphWeightDownFine"
MORPH_WEIGHT_FULL = "MorphWeightFull"
MORPH_WEIGHT_ZERO = "MorphWeightZero"
MORPH_WEIGHT_DRAG = "MorphWeightDrag"
#: AD-025 Phase 4: the current target (the one Tab and the weight keys act on) -> the next / previous one.
MORPH_NEXT = "MorphNext"
MORPH_PREVIOUS = "MorphPrevious"

# --- Skeleton and skinning (AD-028 §8.3, 2026-11-03; names, keys and texts `PROVISIONAL`; `controllers.skeleton`) ---
#: Bone commands, one History entry each (a `RigCommand`; Delete also rewrites the weights). BONE_ADD: head = the
#: Working Pivot, tail = the centre of the component selection, parent = the current bone. RENAME cycles a name list.
BONE_ADD = "BoneAdd"
BONE_DELETE = "BoneDelete"
BONE_RENAME = "BoneRename"
#: The current bone (the one pose, Reset and the weight gestures act on): view state, no Undo step.
BONE_NEXT = "BoneNext"
BONE_PREVIOUS = "BonePrevious"
#: Pose mode (a mode read by `can_run`, not a `SelectionMode`): W/E/R pose the current bone, a click picks a bone;
#: 1/2/3/4 leave it. The pose is view state like the morph weight (AD-028 §6): no Undo, not saved.
POSE_MODE = "PoseMode"
#: Rest <-> the last pose (one key each way), and the current bone back to rest.
POSE_TOGGLE_REST = "PoseToggleRest"
POSE_RESET_BONE = "PoseResetBone"
#: Hold keys (mouse left / right): the current bone's weights from the active group with a falloff width, and the
#: current bone's weight on the selection (Soft: falling off outside it). Release = one Undo step, Esc = nothing.
WEIGHTS_FILL = "WeightsFill"
WEIGHT_SET = "WeightSet"
#: GUI Phase A3 (W1a, Manu 2026-11-03; name and key `PROVISIONAL`): the weight view - the current bone's share on the
#: edit mesh at rest, in the Soft face-shading sink; while on, the Soft preview shows nothing. View state (session
#: only, not saved, no Undo step); not a rig command (it changes no rig, pose or weights data).
WEIGHT_VIEW_TOGGLE = "WeightViewToggle"
#: The rig, pose and weight commands (`layer_declarations.RIG`: they handle the weights layer themselves).
RIG_COMMANDS = (
    BONE_ADD,
    BONE_DELETE,
    BONE_RENAME,
    BONE_NEXT,
    BONE_PREVIOUS,
    POSE_MODE,
    POSE_TOGGLE_REST,
    POSE_RESET_BONE,
    WEIGHTS_FILL,
    WEIGHT_SET,
)

# --- Hold commands (AD-013 addendum 2026-10-28) -------------------------------------------------------------
#: Commands armed by holding a key (AD-016 hold-key-hover and its family): `Application` ends them on the release
#: of that key's value, which only a `key` input has, so a keymap entry may bind them to `kind: "key"` only.
HOLD_COMMANDS = frozenset(
    {
        MOVE, ROTATE, SCALE, EXTRUDE, LOOP_SLIDE, SURFACE_SLIDE, SMOOTH, RELAX, INFLATE, PINCH, INSET, BEVEL, LASSO_ARM,
        LIGHT_DRAG,
        MORPH_WEIGHT_DRAG, PIVOT_PLACE, WEIGHTS_FILL, WEIGHT_SET, *BRUSH_COMMANDS,
    }
)

# --- View-state groups (AD-027 M3) ---------------------------------------------------------------------------
#: WP-06 B5a (E42): the display commands, all through the existing `DisplayState` transitions.
DISPLAY_COMMANDS = (
    CYCLE_DISPLAY_MODE,
    TOGGLE_WIREFRAME_OVERLAY,
    SET_SHADED,
    SET_FLAT_SHADED,
    SET_WIREFRAME,
    TOGGLE_REFERENCE_GHOST,
    CYCLE_LIGHT_PRESET,
    TOGGLE_LIGHT_SPACE,
    TOGGLE_REGION_TINT,
)
#: AD-024 §8 (`PROVISIONAL`): the Look rows - choose a row, step its value. Light rows are view state (no Undo
#: step), allowed at any time like the display keys.
LOOK_COMMANDS = (
    LOOK_ROW_PREV,
    LOOK_ROW_NEXT,
    LOOK_VALUE_DEC,
    LOOK_VALUE_INC,
    LOOK_VALUE_DEC_FINE,
    LOOK_VALUE_INC_FINE,
)

#: Command groups the interaction layer's `can_run` stages and session allow-lists name (AD-027 M6; the groups
#: moved here from `Application`, as the display / Look groups did at M3).
#: WP-06 B5b (E43): the component modes 1/2/3 and AD-021 M1's object mode `4`.
MODE_COMMANDS = (SET_VERTEX_MODE, SET_EDGE_MODE, SET_FACE_MODE, SET_OBJECT_MODE)
#: Mask Geometry (`mirai.mask`).
MASK_COMMANDS = (MASK_TOGGLE, MASK_INVERT, MASK_CLEAR)
#: Hide / Isolate (`mirai.hidden`).
HIDE_COMMANDS = (HIDE_SELECTION, ISOLATE_SELECTION, SHOW_ALL, HIDE_HALF)
#: Polygroups (AD-REGIONS-01); not `REGION_...`, which names the commands themselves.
POLYGROUP_COMMANDS = (
    REGION_NEXT,
    REGION_PREV,
    REGION_NEW,
    REGION_NAME,
    GROUP_MASK_TOGGLE,
    REGION_ADD,
    REGION_REMOVE,
    REGION_SELECT,
    REGION_SELECT_ADD,
    REGION_ISOLATE,
    REGION_MASK,
    REGION_DELETE,
)
#: WP Delete/Dissolve.
REMOVAL_COMMANDS = (DELETE, DISSOLVE, DISSOLVE_NO_CLEANUP)
#: 2026-10-15: the loop commands that run once on a key press (Shift+L, Shift+R, I).
LOOP_COMMANDS = (EDGE_LOOP, EDGE_RING, LOOP_INSERT)
#: WP Toolbox Gaps A1 (2026-10-23): the selection steps, once per press.
SELECTION_STEP_COMMANDS = (SELECT_GROW, SELECT_SHRINK, LOOP_GROW, LOOP_SHRINK, LOOP_NEXT, LOOP_PREVIOUS)
#: WP-06 B4 (E32): the axis / plane constraint keys.
CONSTRAINT_COMMANDS = (
    CONSTRAIN_AXIS_X,
    CONSTRAIN_AXIS_Y,
    CONSTRAIN_AXIS_Z,
    CONSTRAIN_PLANE_XY,
    CONSTRAIN_PLANE_XZ,
    CONSTRAIN_PLANE_YZ,
)
