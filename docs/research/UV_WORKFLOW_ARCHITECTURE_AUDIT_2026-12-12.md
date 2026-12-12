# UV workflow — architecture audit and roadmap (2026-12-12)

**Status:** research and planning, **no decision, no production code change, no new dependency**. Discovery input for
Manu's decisions U-1 … U-6 (§12). Nothing here is Artist-validated.
**Request:** Manu, 2026-12-12 (project chat, "Mirai UV Mapping — Architecture Audit & Development Roadmap").
**Baseline:** `main` @ `ded84c30`. **Evidence labels:** **[V]** read in the code and/or pinned by a test run in this audit;
**[P]** measured by a probe in this audit (container: Linux, Python 3.13, Xeon 2.1 GHz × 4, NumPy 2.2.6; the probes are in
[`uv_workflow_assets_2026-12-12/`](uv_workflow_assets_2026-12-12/)); **[H]** hypothesis / estimate, not measured.
Reference-PC estimates use the ×3 CPU rule of [`REFERENCE_HARDWARE.md`](../architecture/REFERENCE_HARDWARE.md) §4 (AD-037
saw up to ×8–11 on cache-heavy array work), so every RPC number here is [H].
**Recommendation labels:** **IMPL** already implemented · **EXT** extension of existing code · **NEW** new functionality ·
**AD** needs an architecture decision · **PROTO** needs a technical prototype first.

## Kurzfassung für Manu (Deutsch)

- **Was es schon gibt (geprüft im Code, 116 UV-Tests grün):** UVs pro Flächen-Ecke im Core (AD-026), Undo/Redo exakt,
  OBJ- und Szenen-Ein-/Ausgabe, SubD trägt die UVs mit, UV-Prüfung, Malen in UV-Bildern mit Ebenen (AD-037) und ein
  **UV-Transfer**, der die Bemalung auf neue UVs umrechnet (heute für die ZBrush-Rückgabe).
- **Wichtigste Erkenntnis:** Die Bemalung liegt im UV-Bild. Solange die UVs der alten Flächen gleich bleiben, überlebt sie
  jede Topologie-Änderung von selbst. Und ein Neu-Abwickeln passiert immer auf dem *aktuellen* Mesh, also mit gleicher
  Topologie — genau das kann der vorhandene Transfer schon. Ein neuer „Transfer über Topologie-Änderungen hinweg“ ist für
  den Mirai-eigenen Ablauf **nicht nötig**; nur ein ZBrush-Remesh eines bemalten Objekts bräuchte ihn.
- **Bestätigte Probleme beim Modellieren (am Kopf-Mesh gemessen):** Extrude- und Inset-Wände haben keine UV-Fläche
  (Streifen); Inset staucht die Textur der inneren Fläche; Bridge-Flächen haben gar keine UVs; **Cap über eine UV-Naht**
  mischt zwei Inseln (8 Flächen überlappen); **neu gefunden: Bevel über eine UV-Naht** spannt einen Streifen quer über
  das halbe UV-Quadrat (17 Flächen überlappen).
- **Vorschlag:** erst sehen und Schaden stoppen (UV-Ansicht nur zum Anschauen + Cap/Bevel-Fix), dann **lokales Abwickeln**
  (Ohr/Wange neu, Rest bleibt; mit NumPy machbar, ohne neue Bibliothek), dann einfache UV-Bearbeitung, zuletzt volles
  Abwickeln/Packen. Das ist eine andere Reihenfolge als Deine Phasen 1–5 (§11).
- **xatlas:** läuft (Windows-Wheel für Python 3.12 vorhanden, MIT, nur NumPy), ist deterministisch, braucht für Gollum
  ~6 s im Container (Dein PC geschätzt ~20 s), macht 126 kleine Inseln (schlecht zum Malen) und zerreißt Vierecke an
  Inselgrenzen (1 098 Ecken bei Gollum). Empfehlung: **nicht jetzt**; nur falls Du volles Abwickeln in Mirai willst.
- **Deine Entscheidungen** (§12): U-1 wo volles Abwickeln passiert (ZBrush oder Mirai), U-2 ob Bemalung beim Verschieben
  von UVs mitwandert, U-3 ob neue Flächen automatisch UVs bekommen, U-4 Reihenfolge, U-5 xatlas, U-6 Ort der UV-Ansicht.

## 1. Scope and M1

**Exists:** face-corner UVs in the Core (AD-026), the UV check, the texel map, UV image paint with layers and channels and
the same-topology UV transfer (AD-037 §11.3), GoZ UV round trip with UV Master (WP_GOZ_P3 P3a).
**Tried / rejected:** UVs as a point layer or outside the Mesh (AD-026 §1, rejected); Bridge UV inference (AD-031 D8,
rejected: stretches across islands); vertex colour / Ptex paint (AD-037 P-1). **Deferred, history:** the paint audit
([2026-11-18](TEXTURE_PAINT_ROOM_ARCHITECTURE_AUDIT_2026-11-18.md) §5.3 / §9) said "no UV editor before the transfer",
named a read-only 2D UV view, "needs UVs" marking and a small planar re-projection as the minimal later needs, and
"**unwrapping itself stays in ZBrush (UV Master) until Manu asks otherwise**". Manu's 2026-12-12 request asks to plan
it; whether that changes the ZBrush rule is decision U-1, not assumed here.

## 2. Current implementation inventory [V]

| Area | Where | What it does |
|---|---|---|
| Storage | `src/core/mesh.py` `_face_uvs`, `has_face_uvs` / `face_uvs` / `corner_uv` / `set_face_uvs` / `_write_uvs` (l. 935–1012) | one `(u, v)` per boundary corner, per face; one write path, journaled |
| Inference | `src/core/mesh.py` `_infer_uvs` (l. 987), `add_face(..., uvs=None, infer_uvs=True)` (l. 1108) | a new face without UVs reads each corner from a neighbour face (edge-sharing first, else any, ascending ids); unresolved corners = mean |
| Arithmetic | `src/core/corner_uvs.py` | validation, lerp, mean, mean-value coordinates (Knife interior points) |
| Primitive rules | `src/core/mesh.py` split / connect / split_face / collapse / dissolve (`_plan_dissolve_uvs`, l. 2161) | AD-026 §3 table; seams kept |
| Journal | `MeshChange.face_uvs`, `MeshDelta.face_uvs` | exact Undo / Redo / rollback (AD-026 §4) |
| Topology tools | `src/mirai/topology/extrude.py` l. 249–278, `inset.py` l. 96–118, `bevel.py` l. 334–350, `bridge.py` l. 116–122, `border.py` `apply_cap` l. 180, `symmetric_ops.py` l. 414 (symmetric Cap) | §4 |
| Assembly | `src/mirai/mesh_assembly.py` l. 376 / 427 (Attach, Detach copy UVs as they are) | §4 |
| SubD | `src/mirai/subdivision/catmull_clark.py` `refine_face_uvs` (l. 479), `preview.py` l. 448 | face-varying **linear** UVs (OpenSubdiv `FVAR_LINEAR_ALL`) |
| OBJ in | `examples/loaders/obj_loader.py` (`vt`, `f v/vt`, `mtllib`, `find_texture`) | AD-026 §5 |
| OBJ out | `src/mirai/obj_export.py` `mesh_to_obj` | one `vt` per distinct value |
| Scene file | `src/core/serialization.py` (`"face_uvs"`, v6+) | |
| GoZ | `src/interop/goz/bridge.py` `plan_uvs` (l. 546), `Application.apply_goz_return` (`application.py` ~l. 6060–6135) | UV-only returns; paint + texture transfer in the same Undo step |
| Display | `src/viewport/render_mesh.py` (`triangle_uvs`), `gl_render_store.py` (textured program), `material.py`, `live_texture.py` | AD-026 §6, AD-037 §6 |
| UV check | `src/mirai/paint/uv_health.py` (`check`, islands, seams, overlap raster 1024², density p5/p50/p95), `uv_check_display.py`, `Application.toggle_uv_check` (l. 4837) | read-only, SPACE row "UV-Prüfung" |
| Texel map | `src/mirai/paint/texel_map.py` `TexelMap` (l. 235), journal patching | texel → (triangle, barycentrics) |
| UV transfer | `src/mirai/paint/uv_transfer.py` `plan` / `transfer` / `transfer_command` / `transfer_texture` | same topology, old UVs → new UVs, affine per triangle, bilinear, seam-padded, 4 threads |
| UI | `src/gui/zone_layout.py` (fixed zones: outliner left, Properties right, viewport centre), ImGui draw lists (`timeline_panel.py`, `video_lane_panel.py`, `eye_panel.py`), GL textures in ImGui (`eye_panel.py` l. 403, `brush_picker.py` l. 204) | reusable for a UV view (§7) |
| Commit boundary | `Application._mesh_transaction` (l. 6174), with `companion=` and the post-mutation hook `face_regions_api.inherit_into(mesh, change)` | the one place UV edits and UV generation plug into (§6) |

## 3. Verified existing functionality

Tests run in this audit (container, `pytest -q`): `test_core_face_uvs.py`, `test_obj_uvs.py`, `test_paint_uv_health.py`,
`test_paint_uv_transfer.py`, `test_border_cap.py`, `test_inset.py`, `test_bridge.py`, `test_bevel.py` — **116 passed**.
Not re-run (already pinned in AD-026 / AD-037 and unchanged areas): the GL texture tests, `test_texture_app.py`,
`test_goz_bridge.py`.

- Positions-only edits (transform, Tweak, Soft, Smooth, Relax, Slide, Morph, pose) never touch UVs. **IMPL**
- Split / Loop Insert / Knife / Connect / Collapse / Dissolve / Delete keep seams exactly (AD-026 §3; pinned). **IMPL**
- Undo / Redo / rollback of UVs exact, 25 random sequences (AD-026 §4). **IMPL**
- SubD carries UVs linearly; seams exact; texture slides slightly on curved cages (no "smooth UV"). **IMPL**
- UV check: unmapped, zero area, overlap, outside 0–1, islands, seams, density spread. **IMPL**
- Same-topology paint and texture transfer on new UVs, one Undo step, measured on the RPC 4.2 s for two 2048² layers on
  the Gollum head (AD-037 §11.3). **IMPL**
- Paint survives topology edits by construction: pixels live in UV space; the texel map patches from the journal. **IMPL**

## 4. Investigation D — UVs of the topology operations (verified)

Probe [`uv_ops_probe.py`](uv_workflow_assets_2026-12-12/uv_ops_probe.py) runs the real kernels on
`examples/meshes/head_basemesh.obj` (324 faces, 3 islands, 61 seam edges, UV check clean) at the build state (width 0;
the drag moves positions only, so UVs stay as built).

| Operation | UV rule in the code [V] | Probe result [P] | Verdict |
|---|---|---|---|
| **Extrude** (`extrude.py` 249–278) | cap = source face UVs; wall = source face's two edge corners repeated top and bottom | (code + AD-026 §3; UV check names them "without UV area") | **Confirmed:** walls have zero UV area → a stretched streak, unpaintable. Cap correct. |
| **Inset** (`inset.py` 96–118) | inner face keeps its face's full UVs; wall = line in UV | 15 new faces, **10 zero area** | **Confirmed:** walls zero area; the inner face keeps the whole UV polygon while it shrinks in 3D → texture **compressed** on it, the outer ring of the texture is lost visually (not destroyed: the pixels stay). |
| **Bevel** (`bevel.py` 334–350) | rebuilt faces: replacement corners take the replaced corner's UV; strips / corner patches **inferred** (`add_face` default) | edge off a seam: 7 new faces, 1 zero area, others near-degenerate. **Edge on a seam: one strip spans u 0.137 → 0.872; 17 faces overlap (1.1 % of texels), square use 64.3 → 66.0 %** | **New finding (bug):** the inference reads corners from both islands of the seam. Not documented in AD-026 §3. |
| **Bridge** (`bridge.py` 116–122) | `infer_uvs=False` → no UVs (AD-031 D8) | (pinned by `test_bridge.py`) | **Confirmed, by design:** unmapped faces, base colour, not paintable. |
| **Cap** (`border.py` 180, `_infer_uvs`) | per-corner inference | hole across a seam: the cap's corners come from two islands (u 0.20–0.41), **8 faces overlap**, islands 3 → 2 (the cap joins them) | **Confirmed** (documented limit AD-026 §3), worse than "reads one side": it mixes both. |
| Symmetric Cap (`symmetric_ops.py` 414) | inference per half | [V] code only | same rule as Cap; on a mirrored UV layout each half reads its side |
| Weld (`weld.py` 108) | `collapse_elements` over face-less helper edges → corners keep their values | [V] code only | keeps UVs; a weld across islands leaves a seam (correct) |
| Attach (`mesh_assembly.py` 376) | source UVs copied unchanged | [V] code only | two objects' 0–1 layouts land on top of each other (overlap); a painted pair is refused (P-13) |
| Knife / Split / Connect / Collapse / Dissolve / Delete / Mirror copy | AD-026 §3 | pinned (116 passed) | correct, seams exact |

**Undo:** every row above runs inside `_mesh_transaction`, so its UVs are restored exactly with the geometry [V]. A UV
generator added later must run inside the same recording (§6.3) to inherit that.

## 5. Missing functionality

No 2D UV view; no UV selection (corner / island); no UV edit tools (move / rotate / scale, split, stitch, align); no
projection (planar / cylindrical / spherical / box); no unwrap (local or full); no packing; no checker display; no
density overlay in 3D; no UV generation for Extrude / Inset / Bevel / Bridge / Cap walls; no transfer across a topology
change (only needed for a remeshed GoZ return, §9.3). Technical debt: since the GoZ fix (AD-037 §11.3) a delta with `face_uvs` is not
"layer-only" and the GoZ return reports a UV change as a topology change (`moved_of` → None: pick cache, SubD re-patch,
re-pick) — correct and fine for a click; a live UV drag needs a cheaper UV-only path (§10).

## 6. Recommended architecture

### 6.1 One data model — keep AD-026 (**IMPL**)

`Mesh._face_uvs` stays the only UV store. Everything below is derived from it or writes through `set_face_uvs`. No
second UV model, no vertex-domain UVs, no UV cache that could go stale. One map, 0–1, no UDIM (out of scope).

### 6.2 Derived structures (**EXT**)

- **UV vertex** = a corner group: corners `(face, vertex)` of one mesh vertex whose values agree and that are joined
  across edges without a seam. A mesh vertex on a seam has 2+ UV vertices. Islands and seams are already computed in
  `uv_health` (islands = faces joined across seam-free edges); extract that walk into a small shared module
  (`mirai/uv/topology.py`, **EXT**) rather than writing a second one.
- **Seams** stay derived (an edge whose two faces disagree at a corner). A *stored* "marked seam" edge attribute (for
  seam-driven unwrap) is **not** needed for Phases 1–3; if a seam-driven unwrap is chosen later, storing it is a Core
  change → **AD** (CORE_V1_FREEZE §7; candidate: an edge flag journaled like `symmetry_definition.seam_edges`).

### 6.3 Writes, Undo, topology (**EXT**)

- **Every UV edit is one `_mesh_transaction`** whose `mutate` calls `set_face_uvs` — journaled, exact Undo, same as the
  GoZ UV apply. On a painted object the `companion` is `uv_transfer.transfer_command` (exists) — decision U-2 says
  whether it is used.
- **UV selection is app view state** (`Application`-owned, like `_uv_check`): a frozenset of corners
  `(FaceId, VertexId)` plus a mode (`point` / `island`). Not Core, not in History (like the 3D selection mirror). After a
  topology change, corners of removed faces drop out; nothing else needs remapping because corner identity is
  `(face id, vertex id)` and ids are never reused (AD-001).
- **UV generation for new geometry** plugs in exactly where saved regions already do: after `mutate`, inside the same
  recording (`face_regions_api.inherit_into(mesh, change)` is the precedent). For drag tools (Extrude, Inset, Bevel) it
  runs at the commit, when positions are final; at width 0 the walls are degenerate anyway. One module,
  `mirai/uv/generate.py` (**NEW**), one rule set (§6.4). Faces the operation did not create are never written (rule 1
  and 5 of the brief).
- **No full-mesh updates:** UV changes are per face; `RenderMesh` already re-writes only the changed faces'
  `triangle_uvs`; the texel map patches per face below 25 % of the faces. A live UV drag must not journal per frame:
  preview the values (RenderMesh UV slots only), commit once — **PROTO** (measure the UV-only patch path vs the topology
  path on 21 875 faces).

### 6.4 Generation rule for new faces (**NEW**, `PROVISIONAL` until U-3)

1. Old faces keep their UVs (today's behaviour, kept).
2. A new face never takes corners from **two islands** (fixes Cap and Bevel). Minority-island corners are re-expressed
   by a least-squares affine fit 3D-plane → UV of the majority corners. Small, **EXT** of `_infer_uvs` callers — note
   `_infer_uvs` is in the frozen Core; the fix belongs in the callers (Cap, Bevel) or as an `add_face` option → decide
   in the milestone (AD-026 §3 table row changes either way, recorded there).
3. Walls (Extrude, Inset, Bevel strips, Bridge): **local unwrap with pinned boundary** (§6.5) of the new faces plus
   the ring of old faces they touch is *not* allowed (rule 1). Instead: solve the new faces alone, pinning their
   corners on old geometry to the old corner UVs; if the result folds, overlaps another island (raster test from
   `uv_health`) or stretches beyond a threshold, **make the new faces a new island** placed in free UV space at the
   island's texel density (§6.6).
4. Never re-unwrap anything that was not created or explicitly selected.

### 6.5 Projection and unwrap (**NEW** / **PROTO**)

- **Planar / cylindrical / spherical / box** on a face selection: closed-form NumPy, output a new island (box: one per
  axis group), scaled to the median density of the surrounding islands, placed in free space. **NEW**, small.
- **Unwrap selected (local):** LSCM (Lévy et al. 2002) with pins — Blender's model (pinned UVs stay, the rest is solved).
  Boundary handling: a region boundary corner is pinned to its existing UV where the region continues one island
  across that edge; corners on a seam stay free. Then the checks of §6.4 step 3 and the fallback to a new island.
  The transition is continuous where pinned (texture flows over the border) and a seam where not.
  **Feasibility [P]** ([`lscm_probe.py`](uv_workflow_assets_2026-12-12/lscm_probe.py), NumPy-only conjugate gradient,
  no SciPy): 300 / 1 500 / 5 000 faces of Gollum in 17 / 142 / 1 142 ms (free, 2 pins) and 10 / 80 / 754 ms
  (boundary pinned) → RPC ≈ 0.05 / 0.4 / 3.5 s [H]. An ear or cheek is 300–1 500 faces. **Quality is not yet shown:**
  the free solve left 1–23 flipped triangles (CG tolerance or genuine folds), and the crude pin set of the probe (a planar
  projection of a curved boundary) folded heavily. A real prototype must pin to real island UVs, add the flip / stretch
  checks and compare with ZBrush UV Master on the same region → **PROTO**.
- **Full unwrap:** decision U-1. If in Mirai: seam-driven LSCM per island (few islands, good for painting) or xatlas
  (automatic charts, many islands, §8).

### 6.6 Free-space placement and packing (**NEW**)

New islands must land in UV space that **no face owns and no paint uses** — otherwise new geometry shows (and a stroke
paints) paint that belongs elsewhere. Occupancy = the UV check's raster (1024²) dilated by the padding; placement =
first fit of the island's bounding box (rotated to its principal axis) scanning the free raster. Full repack (all
islands moved) is a separate, explicit command that always runs the paint transfer. xatlas `add_uv_mesh` can pack
existing charts (head: 158 ms [P]) but cannot lock islands, so it is only for the full repack.

## 7. UI / UX proposal

**Placement (U-6, `PROVISIONAL`):** a **UV window** that opens beside the viewport in the centre zone (the viewport
narrows, ~40 % for the UV window), opened from the SPACE menu ("UV-Ansicht") and the Paint Room panel; no key until
"Taste passt". Not a room: it can stay open while modelling and while painting (rooms close each other, a view should
not). Closed = nothing allocated, the viewport draw bit-identical (the AD-037 P-E rule).

**Rendering (EXT, PROTO):** the canvas is an FBO texture shown with `imgui.image` (the pattern of `eye_panel.py` /
`brush_picker.py`): GL 3.3 draws the UV edges from a line VBO, the checker or the object's composite (the existing
`LiveTexture`) as background, island fills in the UV check colours. Re-rendered only when UVs, selection, hover or the
2D camera change; idle cost ≈ one textured quad. Python `ImDrawList.add_line` per edge (44k edges on Gollum) per frame
would be too slow on the Q9550 [H] — that is why the FBO.

**Content:** UV edges (thin), seams (thick, coloured), island fills (faint), UV points as dots only in point mode, the
0–1 frame, checker / texture / paint background toggle, UV check colours (reuse `uv_check_tints`), density heat
(per-face texels per unit relative to the median). **Mesh vs UV vertices:** hovering a UV point highlights its
**partner points** (the same mesh vertex on the other side of a seam) in the UV window and the mesh vertex in 3D.

**Navigation:** wheel zoom about the cursor, middle-drag pan, "F" equivalent "fit" (SPACE row / button), the same
modifiers as the viewport where possible — bindings through the one `BindingSet`, provisional.

**Selection sync:** 3D → 2D: selected faces / vertices / edges highlight their corners. 2D → 3D: picking an island or
point selects the faces / vertices in 3D (face mode for islands). Corner selection that has no 3D equivalent (one side
of a seam) shows the 3D vertex half-highlighted. In 3D, a checker toggle shows a generated checker as the material
texture (`LiveTexture`, view state, no History).

**Flow, Gollum's ear:** the artist reshapes the ear with Extrude + Knife → status line "Ear: 24 new faces got their own
UV island (stretch ok)" (or the U-3 alternative) → opens the UV window, sees the new island in free space, the checker
on the ear in 3D → selects the ear region → "Unwrap selected" → preview: new layout + per-face transfer quality colours
→ Apply (one Undo step; paint moved if U-2) or Esc.

## 8. Dependency evaluation

| Option | Facts | For Mirai |
|---|---|---|
| **xatlas** (C++ jpcy/xatlas, Python binding `xatlas` 0.0.11, PyPI, 2025-07-04, MIT) | [V] `cp312-win_amd64` wheel exists (208 kB), runtime needs only NumPy (pybind11 arrays); `Requires-Python >= 3.8`. [P] head 150 ms, **Gollum 21 875 faces 5.7–6.0 s** (≈ 18–25 s RPC [H]), +19 MiB peak RSS, deterministic run to run (same hash), 126 charts at 65 % utilisation, options for padding / resolution / rotation. **The binding takes triangles only** (`add_mesh(positions, indices)`, no `faceVertexCount`, no face-ignore / lock): on Gollum **1 098 polygon corners** got two UVs because a quad's triangles landed in different charts → breaks Mirai's one-UV-per-corner rule unless repaired or rebuilt from C++. Q9550 has no SSE4.2 / POPCNT: the disassembly of the `.pyd` shows `pcmpestri` / `ptest` / `lzcnt` / `tzcnt` only inside a small block next to `cpuid` (the CRT's dispatched string routines) [V]; that it imports and runs there is **[H] until a reference-PC run** | Good for a fast automatic full unwrap of hard-surface parts; poor for a painted organic head (many seams). Integration needs either a fixed-up triangle → polygon step or an own build of the C++ API (polygon input, locked charts) → a native build on Windows, MSVC, CI wheels: too heavy for now |
| **libigl** (Python `libigl`) | [V] last stable with a `cp312-win_amd64` wheel: 2.5.1 (2024-03); newer only dev builds; 7.5 MB; pulls SciPy | LSCM / harmonic / ARAP ready-made; the SciPy pull is the risk below |
| **SciPy** (sparse solvers) | [V] 1.18.1 wheels exist (36.7 MB) | new large dependency; recent builds' CPU baseline on the Q9550 unverified (NumPy > 2.2.6 already fails there to import, requirements.txt) → avoid |
| **Own NumPy LSCM** (Lévy 2002; Blender's algorithm as reference only — GPL, no code copy) | [P] §6.5: fast enough for local regions without SciPy | **Recommended** for local unwrap; no dependency |
| UVAtlas (Microsoft, C++), Boundary First Flattening (C++) | no maintained Python binding found | out |
| Packing: own first-fit on the UV check raster; `rectpack` (pure Python) | — | own, small (§6.6) |

**Recommendation:** no new dependency in Phases 1–3. xatlas only if U-1 = "full unwrap in Mirai" **and** the reference
PC imports and runs the wheel **and** the polygon-corner problem has a tested repair. Documented here as the
feasibility assessment the brief asks for; no commitment.

## 9. Paint preservation strategy

### 9.1 What already survives (**IMPL**)

| Change | Paint today |
|---|---|
| Positions, morph, pose, SubD | glued (texel map reads any position table) |
| Topology edit, old faces' UVs unchanged | untouched pixels; new faces show whatever lies under their UVs (zero area = nothing; overlap = **someone else's paint**) |
| New UVs on the same topology (GoZ UV Master) | moved by `uv_transfer` in the same Undo step, ≤ 2/255 median error |

### 9.2 The key point for the Mirai-side workflow

UV edits, projections, local and full unwraps all happen on the **current** mesh: old UVs and new UVs belong to the
same topology at that moment. The existing `uv_transfer.plan(mesh, new_uvs, …)` takes any old / new UVs of one
topology (AD-037 §11.5 says so). So **every Mirai UV tool reuses the existing transfer** (**EXT**: call it as the
`companion`). What it cannot do, and what the workflow must show:

- a face whose **old** UVs are unmapped, zero area, overlapping or outside 0–1 has nothing reliable to carry → its new
  texels stay transparent (today's rule) → **warn**: "N faces have no paint to carry";
- strong magnification (new UV area ≫ old) → blur → **warn** per face (ratio of new/old UV area > 4, `PROVISIONAL`);
- new islands must be placed in free space (§6.6) so they never inherit foreign paint.

### 9.3 Across topology changes (**AD**, not needed now)

Only a GoZ return with **different topology** on a painted object (ZBrush remesh / DynaMesh) needs a transfer without
corner correspondence: bake from the old surface to the new one (closest point / short ray along the normal on a
spatial grid of the old triangles, NumPy). Today that return is handled by GoZ's own rules; build this only when Manu
needs it.

### 9.4 Safe workflow (**NEW**, on top of the transfer)

Preview (the new layout drawn in the UV window and as a checker in 3D; transfer-quality colours per face: green
carried, yellow blurred, red nothing to carry) → Apply (one Undo step: UVs + every layer + the base texture, as GoZ) or
Esc (nothing changed). Old UVs are kept by the journal (Undo) — no second UV set is needed. The base texture file is
never overwritten (P-4 holds; a moved texture is a new PNG). Refuse instead of guessing when more than a threshold of
painted texels would be lost.

## 10. Performance assessment

| Task | Evidence | RPC |
|---|---|---|
| UV window idle | one quad per frame [H] | negligible |
| UV window re-render (21 875 faces, 44k edges, one VBO) | not measured → **PROTO** | target ≤ 50 ms per change |
| Island pick / hover in 2D | reuse a UV raster (texel map / UV check raster, 0.25–0.3 s build [V] AD-037 §4) built once per UV change | build ≈ 1 s [H]; hover O(1) |
| UV drag preview (small island) | RenderMesh UV-slot patch per face [V]; topology path per frame would be too costly | **PROTO** |
| Commit of a UV edit | journal + texel map patch (< 25 % faces) [V]; above that rebuild 0.3–0.6 s container, 2 s RPC (AD-037 §7.1) | small edits < 0.5 s; big ones 2–4 s with paint (Manu accepted "ein paar Sekunden" for the GoZ case, AD-037 §11.3) |
| Local LSCM 300 / 1 500 / 5 000 faces | [P] 10–17 / 80–142 / 754–1 142 ms | ≈ 0.05 / 0.4 / 3.5 s [H] |
| Full unwrap xatlas, Gollum | [P] 5.7–6.0 s | ≈ 18–25 s [H] — a background-style command with a status line, not interactive |
| Paint transfer, two 2048² layers | [V] RPC 4.2 s (Manu, AD-037 §11.3) | known |

Everything is CPU / NumPy; the GPU only draws the UV window (GL 3.3, an FBO and lines — within the 9800 GTX's means).

## 11. Phased roadmap (revised order)

The brief's order (View → Editing → Modeling integration → Projection/Unwrap → Packing) puts editing tools before the
daily damage is stopped and before Mirai can make UVs at all. For a solo artist modelling an already-UV'd character the
**damage happens while modelling** and is invisible without a view, so:

| Phase | Content | Labels |
|---|---|---|
| **UV-0** (this audit) | inventory, verified bugs, decisions | done |
| **UV-1 See and stop the damage** | read-only UV window (§7: layout, islands, seams, checker / texture, UV check colours, density, zoom / pan / fit, 3D → 2D highlight, island click → 3D selection); Cap and Bevel never mix islands (§6.4 step 2) | EXT + NEW; PROTO for the FBO canvas cost |
| **UV-2 New geometry gets UVs** | `mirai/uv/generate.py`: planar per-region projection or pinned local solve for Extrude / Inset / Bevel / Bridge walls, free-space placement, status line; "Unwrap selected" (local LSCM) and planar / cylindrical / spherical / box on a selection, with preview + paint transfer | NEW + PROTO (LSCM quality); behaviour per U-3 |
| **UV-3 Edit** | point / island selection in 2D, move / rotate / scale, split (make island from selection), stitch (snap one side of a seam to the other), align / straighten; all one Undo step, paint per U-2 | NEW + EXT (transaction, transfer) + PROTO (drag preview) |
| **UV-4 Full unwrap and packing** | only if U-1 asks for it: full repack (own or xatlas `add_uv_mesh`), full unwrap (seam-driven LSCM or xatlas) | NEW, AD for a dependency / stored seams |

Texel density lives in UV-1 (display) and UV-2 (new islands at the surrounding density); "layout optimisation" is UV-4.

## 12. Risks and open decisions

**For Manu (Intent / Product Truth / Priority / Promotion)** — the chat asks one at a time, U-1 first:

| # | Question | Recommendation (agent) |
|---|---|---|
| U-1 | Full unwrap: stays in ZBrush (UV Master + GoZ, paint moves along — works today) or does Mirai get its own? | ZBrush stays; Mirai does local fixes (UV-1 … UV-3) |
| U-2 | Moving UVs on a painted object: paint moves along (transfer), or paint stays in the image (UVs slide under it, e.g. to fit an existing texture)? | moves along by default |
| U-3 | New faces (Extrude, Inset, Bevel, Bridge, Cap): UVs automatically on commit, or only when asked ("Unwrap selected")? | automatic, with a status line |
| U-4 | Order of §11 (UV-1 before editing) | as §11 |
| U-5 | xatlas as a dependency | not now (only after U-1 = Mirai and an RPC run) |
| U-6 | UV window beside the viewport (split) or floating | split, `PROVISIONAL`; feel in the Praxistest |

**Engineering (set here, `PROVISIONAL`):** corner selection as app view state; seams derived, not stored; NumPy LSCM;
FBO canvas; transfer reused as companion; generation hook inside `_mesh_transaction`.

**Risks:** (R1) LSCM quality on folded organic regions (lips, ear helix) — the probe already saw flips; needs the
prototype and a fallback to "new island". (R2) The Core's `_infer_uvs` is frozen; the Cap / Bevel fix must sit in the
callers or need a recorded Core change. (R3) Texel map rebuild after large UV edits costs 2 s on the RPC — fine for a
command, not for a drag. (R4) Mirrored-overlap UV layouts (both head halves on one island) look like "overlap" to the
UV check and to free-space placement — the check would need a "mirrored on purpose" notion if Manu uses such layouts.
(R5) xatlas on the Q9550 unverified. (R6) Scope creep towards a general UV editor — UV-3 stays at the listed tools.

## 13. First milestone — UV-1 (recommended)

**Goal:** Manu sees the UV layout of the active object beside the viewport and the modelling tools stop creating
cross-island UVs. No new dependency, no Core change unless the Cap / Bevel fix needs it (then recorded per
CORE_V1_FREEZE §7). Mode: Production after U-4 / U-6; Type A, Sonnet high (Opus for the FBO canvas if it stalls).

**Acceptance criteria:**

1. SPACE → "UV-Ansicht" opens / closes the UV window; only shown when the edit object has UVs; no new key.
2. Shows edges, seams (distinct colour), islands, the 0–1 frame, checker / object texture / paint composite as
   background, UV check colours; zoom about the cursor, pan, fit; on the Gollum head and on `head_basemesh`.
3. 3D selection highlights its corners in the UV window within one frame; clicking an island selects its faces in 3D;
   hovering a UV point highlights its seam partners and the 3D vertex.
4. Cost, container, Gollum head (21 875 faces): open ≤ 0.3 s; re-render after a UV or selection change ≤ 50 ms; idle
   frame cost ≤ 1 ms; viewport draw bit-identical with the window closed. Reference-PC line in the probe (`drag_cost`).
5. Cap over a seam and Bevel on a seam: no new face has corners from two islands; on the `head_basemesh` probe cases the
   UV check's overlap count after the operation equals the count before (today 8 and 17 overlapping faces → 0 new);
   island count unchanged by Cap. Pinned by tests next to `test_border_cap.py` / `test_bevel.py`; AD-026 §3 table updated.
6. Undo / Redo exact for every changed operation (existing journal tests extended); full `tests/` once at the end.
7. Praxistest (German, ≤ 20 min) for Manu: open the window on Gollum, model with Extrude / Inset / Bevel / Cap, judge
   whether the window helps and where it should sit (U-6).

## Appendix A — probe output [P] (container, 2026-12-12)

```text
baseline: UV check: 324 faces · 3 islands · 64.3 % of the square used · density spread x3.9 · clean
inset(width 0): new=15 zero_area_new=10 unmapped_new=0
cap-over-seam: corners from u 0.20–0.41; UV check: 323 faces · 2 islands · 8 overlapping (0.4 % of used texels)
bevel edge(width 0): new=7 zero_area_new=1
bevel seam edge: new=7; UV check: 66.0 % of the square used · 17 overlapping (1.1 % of used texels);
  strip uvs [(0.137, 0.334), (0.137, 0.334), (0.872, 0.341), (0.966, 0.352), (0.836, 0.386), (0.042, 0.344)]
xatlas 0.0.11: head_basemesh 648 tris 150 ms, 15 charts; gollum_20k 43 750 tris 5.7–6.0 s, 126 charts, util 0.65,
  deterministic, polygon corners with 2 UVs: 20 (head) / 1 098 (Gollum); peak RSS +19 MiB
LSCM NumPy CG: 300 / 1 500 / 5 000 faces: free 17 / 142 / 1 142 ms (flips 1 / 23 / 18), pinned 10 / 80 / 754 ms
```

Run: `python -I docs/research/uv_workflow_assets_2026-12-12/uv_ops_probe.py`, `lscm_probe.py`; the xatlas probes need a
separate virtual environment (`pip install numpy==2.2.6 xatlas==0.0.11`) — **not** the project's requirements.

## Appendix B — sources

- xatlas C++: <https://github.com/jpcy/xatlas>; Python binding: <https://github.com/mworchel/xatlas-python>,
  <https://pypi.org/project/xatlas/> (wheel list read from the PyPI simple API, 2026-12-12).
- libigl Python wheels, SciPy wheels: PyPI simple API, 2026-12-12.
- B. Lévy, S. Petitjean, N. Ray, J. Maillot, "Least Squares Conformal Maps for Automatic Texture Atlas Generation",
  SIGGRAPH 2002.
- Blender UV unwrap with pinned UVs (behaviour reference only; GPL, no code copied).
