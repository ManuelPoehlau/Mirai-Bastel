# Hair & Grooming — Feasibility and Architecture Research (2026-12-06)

**Status:** Research / recommendation. No production code changed. First-pass record; later findings go into dated
addenda, the original is not rewritten (AGENTS §6). All architecture below is `PROVISIONAL` until the P0 GPU probe
and the PoC have produced measurements and an Artist verdict.

**Audit baseline:** `d9cdd0a` ("docs(paint): AD-037 §15.6 - the test runs of Phase 5", 2026-12-06). The session
started at this commit with a clean working tree and it did not change during the audit (reflog). Every `[V]`
reference below was checked at `d9cdd0a`.
*Erratum to the draft plan:* the draft named `c3b0662` as audited commit. That was wrong: `c3b0662` ("gollum scene
file", 2026-12-05) is the last commit touching `scenes/`, an ancestor of `d9cdd0a`. Between the two, the scene files
used here are identical; the cited files `src/mirai/application.py`, `src/core/serialization.py`, `src/core/scene.py`,
`src/mirai/skinning.py`, `src/viewport/viewport.py`, `src/viewport/lookdev_accum.py` and
`src/viewport/lookdev_shaders.py` differ (line numbers shift, e.g. `SurfaceChain(...)` is `application.py:628` at
`c3b0662` and `:708` at `d9cdd0a`; the highest scene format is 19 there and 21 here). All other cited files are
identical in both commits.

**Question:** How should Mirai get a lightweight, artist-friendly Hair & Grooming system for Gollum (scalp hair and
eyebrows), with Grooming Preview, LookDev and Final quality from one groom, on the reference PC (Core 2 Quad Q9550,
GeForce 9800 GTX/GTX+, OpenGL 3.3, Windows 10)?

**Depends on:** [`REFERENCE_HARDWARE.md`](../architecture/REFERENCE_HARDWARE.md),
[`CORE_V1_FREEZE.md`](../architecture/CORE_V1_FREEZE.md), AD-018, AD-023, AD-025, AD-028, AD-038, AD-039, AD-040,
[`MODELING_ON_DEFORMED_SURFACES.md`](../design/MODELING_ON_DEFORMED_SURFACES.md),
[`LOOKDEV_P0_CODEBASE_AUDIT_2026-11-13.md`](LOOKDEV_P0_CODEBASE_AUDIT_2026-11-13.md),
[`deformation/ARCHITECTURE_PERFORMANCE_AUDIT_2026-11-10.md`](deformation/ARCHITECTURE_PERFORMANCE_AUDIT_2026-11-10.md).

**Labels:**
- **[V]** verified in code or data at `d9cdd0a` (file:line, or read from a scene file).
- **[D]** stated in a repository document, not re-verified here.
- **[E]** estimate derived from code or arithmetic, not measured.
- **[H]** hypothesis; needs a prototype or a measurement.
- **[R]** recommendation of this report.
- **[A]** open decision for Manu (Artist).

No benchmark results exist for hair. Every number about hair cost in this report is [E] or [H].

---

## Zusammenfassung (Deutsch)

- Mirai hat noch keinerlei Haar-, Kurven- oder Strähnen-Code. Fast alles, was ein Groom-System braucht, ist aber
  schon da: die Deformationskette Morph → Skin → SubD, stabile IDs mit Änderungsjournal, Strahl-Treffer mit
  Baryzentren, ein Pinsel-/Strich-Framework mit Undo pro Strich, die LookDev-Lichter mit Schattenkarte und die
  Akkumulation für Standbilder.
- Empfehlung: **Leitkurven (Guides) als Daten, interpolierte Strähnen, gezeichnet als kamerazugewandte Bänder
  (Ribbons).** Röhren sind zu teuer, Haarkarten passen nicht zu Gollums dünnen, einzelnen Strähnen.
- Wurzeln hängen an **den Dreiecken, die Mirai tatsächlich zeichnet**, ausgedrückt als dünn besetzte Gewichte über
  die Käfig-Vertices. Das folgt Morph, Skin und SubD gleichermaßen. Exakt ist das nur, solange sich die
  Triangulierung der Wurzel-Face nicht ändert; dafür ist eine Prüfung vorgesehen [H].
- Augenbrauen: zwei Strategien bleiben offen (Wurzel-Rahmen vs. eingebettet). Die Entscheidung fällt erst mit
  sauberen Brauen-Morphs auf dem Kopf (Objekt 9). Manu räumt die Szene auf und legt neue Brauen-Morphs an
  (2026-12-06); Vorschlag dafür in §6.6.
- Unsicherheiten, die nur eine GPU-Messung klärt: Durchsatz dünner, geblendeter Bänder auf der 9800 GTX,
  Flimmern, Transparenz-Verfahren. Deshalb zuerst **P0: GPU-Machbarkeitsprobe auf dem Referenz-PC**, dann der
  **minimale Grooming-PoC**.
- Offene Entscheidungen für Manu: §11.

---

## 1. Current architecture and relevant source files

### 1.1 Rendering

- [V] The window is created without a `pyglet.gl.Config` (`src/main.py:427`). [D] pyglet's default template then
  asks for GL 3.3 core, double buffer, depth 24, no multisampling, no sRGB framebuffer
  (`LOOKDEV_P0_CODEBASE_AUDIT_2026-11-13.md:125-130`).
- [D] Reference PC (`REFERENCE_HARDWARE.md`): `GL_VERSION` 3.3.0 core, GLSL 3.30 via the NVIDIA Cg compiler,
  `GL_MAX_SAMPLES` 16, 512 MiB VRAM (about 395 MiB free at start), no `GL_ARB_texture_buffer_object_rgb32`.
  §4 of that document: anything needing more than GL 3.3 must be reported as a conflict, not built in silently.
  GPU timings are only comparable with "Maximum performance" power management (same frame ≈ 11 ms vs ≈ 43 ms).
- [V] All shaders are inline Python strings beginning `#version 330 core`.
- [V] One pyglet VertexList per `RenderMesh`; partial uploads by `_patch_attribute`
  (`src/viewport/gl_render_store.py:940`), merge gap `_UPLOAD_GAP = 32` (`src/viewport/render_mesh.py:177`).
- [V] Buffer textures: the VertexList's own position/normal buffers bound as `GL_R32F` buffer textures, three texels
  per vertex (`gl_render_store.py:81, 192, 856-878`). One pass-through geometry shader for the textured path
  (`TEXTURED_GEOMETRY_SRC`, `gl_render_store.py:378`).
- [V] Lines are 1 px `GL_LINES`; `src/mirai/subdivision/gl_lines.py:8-12` records that the reference driver's core
  profile has no reliable wider lines.
- [V] Worklight shading: wrapped Lambert + Blinn-Phong, no shadows. LookDev (AD-038/039/040): GGX, SH9 studio,
  key/fill/rim, linear pipeline with tone curve; `KeyShadow` (`src/viewport/lookdev_shadow.py:74`), 1024²
  (`SHADOW_SIZE`), 2048² at "Maximal" (`SHADOW_SIZE_MAX`, `src/viewport/lookdev_quality.py:56-57`).
- [V] Transparency: plain alpha blending; opaque entries first, then ghosts in attach order
  (`Viewport._entry_draw_order`, `src/viewport/viewport.py:1049`). No sorting, no OIT, no alpha-to-coverage.
- [V] Anti-aliasing: no MSAA. Still-frame refinement accumulates `REFINE_SAMPLES = 8` camera-jittered samples
  (`lookdev_quality.py:81`; jitter from `halton` :300 and `jitter_projection` :322) into one `GL_RGBA16F` target
  (`src/viewport/lookdev_accum.py:161`, blending via `glBlendFuncSeparate` :112).
  *(Correction to the draft: there is no function `halton_offsets`; the name appears only in the module docstring,
  `lookdev_quality.py:16`.)*
- [V] Image export: `Application.save_lookdev_image` (`src/mirai/application.py:2924`) saves at window resolution,
  LookDev room only.
- [V] Quality management exists only for LookDev: tiers, activity states and `AUTO_TARGET_MS = 12.0`
  (`lookdev_quality.py:36-67`), driven by `Application._quality_step` (`application.py:2529`).
- [V] Extra passes are lazy per-pass modules on `Viewport` (`eye_pass`, `lookdev_pass`, `backdrop_pass`);
  `src/viewport` must not import `src/mirai`.

### 1.2 OpenGL 3.3: used, available, unavailable

The draft listed several features as "not found". Not used is not the same as unavailable:

| Feature | In GL core since | Used in Mirai [V] | Status for hair |
|---|---|---|---|
| Buffer textures (TBO) | 3.1 | yes (R32F views, face data) | **available**, proven on the RPC [D] |
| Geometry shader | 3.2 | yes (pass-through only) | **available**; amplifying GS performance on G92 unknown [H] |
| Instanced rendering (`glDrawArraysInstanced`, `glVertexAttribDivisor`) | 3.1 / 3.3 | no | **available option** |
| Uniform buffer objects | 3.1 | no | **available option** |
| Transform feedback | 3.0 | no | **available option** (e.g. GPU-side strand deformation cached once per frame) |
| Multiple render targets (`glDrawBuffers`) | 2.0 | no | available |
| `glBlendFuncSeparate` (RGB vs alpha) | 1.4 | yes | available |
| `glEnablei`/`glDisablei(GL_BLEND, i)` (blend on/off per target) | 3.0 | no | available |
| Float render targets (RGBA16F) with blending | 3.0 | yes, one target | available; MRT float blending on the RPC unverified [H] |
| Per-target blend *functions* (`glBlendFunci`) | **4.0** | — | **unavailable** |
| Tessellation shaders | **4.0** | — | **unavailable** |
| Compute shaders, SSBOs | **4.3** | — | **unavailable**, outside the baseline |
| MSAA / alpha-to-coverage | 3.0 (FBO) / 1.3 | no | available in GL; never tested on the 9800 GTX [D] |

Actual limits and speed of every "available option" on the 9800 GTX need measurement.

### 1.3 Geometry and deformation

- [V] `core.Mesh` (`src/core/mesh.py:499`): dicts keyed by stable, never-reused IDs; n-gon faces; pure Python.
  Change journal `begin_change` :2404, `end_change` :2412, `rollback_change` :2469, `Mesh.watch()` :2564;
  `MeshDeltaCommand` (`src/core/operations/topology.py:64`).
- [V] Deformation chain: `SurfaceChain((morph, skin, subdivision))` (`application.py:708`,
  `src/mirai/surface_chain.py`). Each stage's input is the previous stage's `surface_mesh`.
  - Morph: `p = b + Σ wᵢ dᵢ` over VECTOR point layers (`src/mirai/morph_mix.py`).
  - Skin: CPU linear blend skinning, `SkinSurface` (`src/mirai/skinning.py:297`), `point_affine` :201; no DQS.
  - SubD: Catmull-Clark as stencils over the cage (`src/mirai/subdivision/catmull_clark.py`, `SubdLevel` :191 with
    `stencils`, `face_parent` :207, `face_key`/`vert_key` :218-219); preview cap `MAX_DERIVED_FACES = 25_000`
    (`subdivision/preview.py:75`); no limit-surface evaluation.
  - Morph and skin outputs are `SurfacePositions` over the base's IDs (`src/mirai/surface_positions.py:298`) with
    their own `SurfaceWatch` (:213).
- [V] The base mesh always holds rest positions; pose and morph weights are view state. `_query_cage`
  (`application.py:7750`) returns the shown cage.

### 1.4 How the renderer triangulates (important for attachment)

- [V] `triangulate_face` (`src/viewport/derived.py:110`) is "the one place where render, overlay, normals and
  picking get their triangles" (`triangulate_mesh_face` :182). Rule:
  - Triangles: unchanged.
  - Faces convex in their projection along the dominant Newell axis (`_polygon_plane_axes` :92): **the fan from
    `boundary[0]`** — independent of positions.
  - Faces concave in that projection: ear clipping, which depends on positions.
- [V] `RenderMesh` re-triangulates every face around moved vertices (`_retriangulate`, `render_mesh.py:351, 944,
  1090-1108, 1333`). So a deformation can switch a face from fan to ear clipping, or change the ear-clipping result.
- [V] SubD child quads are built as `(corner, edge point, face centre, previous edge point)`
  (`catmull_clark.py:382`); the fan diagonal of a convex child quad therefore runs corner → face centre.

### 1.5 Attachment primitives

- [V] Ray → face barycentric hit: `face_hit` (`src/mirai/viewport/picking.py:300`), `pick_face` :262;
  `PaintSurface.hit` (`src/mirai/paint/surface.py:221`, NumPy Möller-Trumbore, AABB clusters `_Clusters` :336).
- [V] Mean-value coordinates for n-gons: `polygon_weights` (`src/core/corner_uvs.py:97`).
- [V] Surface-slide anchors `(triangle, barycentric)` (`src/mirai/surface_slide/reference.py:15`).
- [V] **No production closest-point query.** It exists only in the experiment
  `experiments/surface_slide/refsurf.py` (`closest_on_triangles` :149, `closest_point` :370); the production port
  explicitly did not take it (`surface_slide/reference.py:17-18`). No BVH. No per-vertex tangents.

### 1.6 Interaction, history, persistence

- [V] Brush framework: `BrushStroke(GestureSession)` (`src/mirai/controllers/brush_mode.py:228`), one
  `MeshDeltaCommand` per stroke, Esc = rollback, `FRAME_BUDGET_S = 0.008` (:99). Paint strokes with surface
  arc-length spacing and frame budgets (`src/mirai/paint/dynamics.py`). `InteractionSlot`
  (`src/mirai/interaction/session.py:224`). History: `Command` / `HistoryStack` (`src/core/history.py:28, 42`).
- [V] Persistence: JSON `.mirai.json`; highest format version `PAINT_CHANNEL_FORMAT_VERSION = 21`
  (`src/core/serialization.py:214`). New document data follows the CORE_V1_FREEZE §7.1 precedent: frozen value
  type, format bump written only when the data is present.
- [V] Face regions are exclusive (a face belongs to one group); "Brow" is a preset name
  (`src/mirai/regions.py:18, 31`).

### 1.7 Gollum scene data (read from `scenes/Gollum_Head_09_angry_test.mirai.json`, format 19) [V]

| Object | Name | Points / faces | Transform | Point layers |
|---|---|---|---|---|
| 9 (edit object) | `Gollum_backup_noscale1 ZBrush` | 3,001 / 3,008 | scale 0.59475, translation (0, 0.301, −0.073) | `Skin`, `Target 1`–`Target 5` |
| 2 (hidden) | `Gollum` | 2,278 / 2,234 | identity | `Skin`, `Brows_Up`, `Smile`, `Angry`, `Brows_Pinch` |

- The two objects occupy the same head volume in world space (object 9 world x ±0.48, y −0.21…0.91; object 2
  x ±0.49, y −0.30…0.90): the same head in two different topologies.
- Named brow targets exist only on object 2. Object 9's targets are unnamed; `Target 3` (401 moved points, strong
  ones at local y 0.41–0.64, front) lies in the brow/forehead band, but its meaning is unknown and it is **not**
  assumed to equal `Brows_Up`.
- There is no mesh-to-mesh transfer of targets (AD-028 §15: "transfer between meshes (Phase 7)").
- Object 9's topology is still changing between scenes (2,492 faces in `Gollum_Head_05` [D], 2,964 in
  `Gollum_Head_09_rigging_02`, 3,008 here).
- Object 9 non-quads: 108 triangles (spread up to the scalp), 16 pentagons (two near the brows at local
  (±0.14, 0.48, 0.62)), 2 hexagons, 2 29-gons at the eye sockets.

**Manu, 2026-12-06:** the scene will be cleaned up: hidden object 2 and the quick test morph targets will be
deleted; the brow-area topology of object 9 will be reworked and clean brow targets created (§6.6). Until then,
the eyebrow deformation strategy cannot be validated.

### 1.8 Measured performance anchors [D, reference PC]

- Drag bar p95 ≤ 8 ms (AD-020). LookDev GPU budget ≤ 12 ms (AD-040). LookDev room on the framed head 2.4 / 3.3 ms
  GPU (cage / SubD 1). Key shadow 1k: +1.1 / +1.8 ms.
- D3 pose frame at 87.5k is still over budget (≈ 51 / 85 ms p50 after AD-032 stage 2).
- Interpreter ceiling ≈ 550–600 moved vertices per 16.7 ms
  (`ARCHITECTURE_PERFORMANCE_AUDIT_2026-11-10.md`). NumPy work on the RPC ≈ 3× the container.

No hair, curve or strand code exists anywhere in the repository [V].

---

## 2. Existing functionality to reuse

| Need | Reuse | Gap |
|---|---|---|
| Deformed surface | `SurfaceChain` stage outputs, `SurfacePositions`, `SurfaceWatch`, SubD stencils | hair is a read-only consumer; no stage change |
| Root binding | `triangulate_face`, `face_hit`, `SubdLevel.stencils` / `face_parent` | sparse root-weight evaluator (new, NumPy) |
| Bind-time closest point (embedded CVs, rebinding) | `experiments/surface_slide/refsurf.py` | **promotion from experiments = halt point [A]** |
| Invalidation | `Mesh.watch()`, `SurfaceWatch`, dirty / inputs-key pattern | — |
| Strokes | `BrushStroke`, dab spacing, frame budget, soft-selection curves, `PaintSurface.hit`, symmetry | groom brush maths (new) |
| Undo | `HistoryStack` + one command per stroke (Paint precedent) | groom stroke command |
| Regions | face selection, face regions | a groom region needs its own face set (regions are exclusive) |
| Upload | `_patch_attribute`-style merged sub-uploads, TBO pattern | hair VBO / pass |
| Shadows | `KeyShadow` + PCF | hair as caster and receiver |
| Stills | Halton jitter, RGBA16F accumulator, stored frame, `save_lookdev_image` | more samples, offscreen resolution |
| Quality tiers | `lookdev_quality`, `gpu_timer` | hair parameters per tier |

---

## 3. Comparison of hair representations

| | A Guides + interpolated strands | B Ribbons | C Tubes | D Cards |
|---|---|---|---|---|
| Role | data model (authoring) | render primitive | render primitive | render primitive |
| Fit for Gollum | very good: few guides, sparse wispy strands | good: thin camera-facing strips shaded from the tangent | gain only in extreme close-ups | poor: cards read as clumps, Gollum's hair is individual strands |
| Memory [E], 10k strands × 16 points | guides negligible; strand points 1.9 MB (float32) | ≈ 3.8–7.7 MB with duplicated vertices, ≈ 1.9 MB if expanded in the vertex shader from a TBO | 6 sides: tens of MB with normals and indices (too much for ≈ 395 MiB free) | < 1 MB |
| Update cost | interpolation O(strands × points × guides per strand), NumPy, incremental per guide | upload strand points only | 6–8× upload and vertex work | rebuild cards |
| GL 3.3 | n/a | yes: VS expansion via `gl_VertexID` + TBO, duplicated vertices with side sign, or instancing | yes | yes |
| Interactive grooming | yes | yes | too heavy | no |
| Final quality | n/a | high, if thin-strand coverage is handled (§7.2) | highest geometric | low |

[R] **A as data, B as render primitive**; guides shown as 1 px `GL_LINES`. C not planned. D only as an optional
distant LOD later.

---

## 4. Recommended technical architecture [R, PROVISIONAL]

Layering follows existing rules: Core = rest document data; `src/mirai` = evaluation and tools; `src/viewport` =
read-only pass.

- **Core (P2, CORE_V1_FREEZE §7.1 change with contract tests):** `src/core/groom.py`, frozen value types:
  - `Groom { regions }`
  - `GroomRegion { name, faces (FaceIds), params (density, seed, root/tip width, points per strand, clump …), guides }`
  - `Guide { root: canonical binding (§6.2), points in the root's rest frame, deform_mode }`
  - field `SceneObject.groom`, written with a new format version (the next free number at implementation time).
  - Strands are not stored; they are regenerated deterministically from region, density and seed.
- **`src/mirai/groom/`:** binding (canonical binding, per-level resolution, rebinding from the journal), root
  weights (sparse weights over cage vertices), scatter (area-weighted blue-noise roots, ordered so a lower density is
  a prefix of a higher one — no popping between quality levels), interpolation (k nearest guides on the rest surface,
  inverse-distance weights, cached; inverse map guide → strands for incremental updates), deform, brushes, store with
  undo, and `controllers/groom_room.py` (room, `PROVISIONAL` bindings).
- **`src/viewport/hair_pass.py` + `hair_shaders.py`:** a lazy pass like `eye_pass`; input is plain arrays, no
  `mirai` import; drawn after opaque meshes and before overlays.
- **`src/gui/groom_model.py` + `groom_panel.py`:** pure model + ImGui panel, registered by hand in `ImguiLayer`.

---

## 5. Grooming interaction proposal [R, PROVISIONAL]

- **Groom Room**, opened from the SPACE row / a chip like Paint and Weight; it closes the other rooms.
- **Regions:** Scalp and Brows as independent regions, each a face set picked with the existing face selection.
- **Brushes** on the `BrushStroke` infrastructure (one undo per stroke, Esc rollback, 8 ms frame budget, symmetry):
  - Plant / Remove guide (click on the surface).
  - Comb: screen delta projected into the tangent plane, falloff by root distance, follow-the-leader length
    preservation.
  - Length: grow / cut.
  - Smooth: along-curve smoothing.
  - Lift / Puff: rotate toward the normal.
  - Clump and Density: region parameters first, painted later.
- **Collision with the scalp:** the PoC keeps points above the root's tangent plane plus an offset. Real surface
  push-out needs the closest-point query (halt point).
- **Responsiveness:** a dab changes only the touched guides → dirty guide set → affected strands via the inverse
  map → recompute those strands in NumPy → merged sub-upload. No full regeneration per dab.
- **Keys:** nothing is added to `config/keymap.json`. A `PROVISIONAL` `groom` context only; Manu decides keys.

---

## 6. Deformation and attachment strategy

### 6.1 What "attached" means here

Two different targets must not be confused:

1. **The displayed polygonal surface:** the triangles Mirai actually draws, at the current SubD level, after morph
   and skin.
2. **The mathematical Catmull-Clark limit surface.** Mirai never draws it (no limit evaluation, §1.3).

The goal is (1): roots must not float above or sink into what the artist sees. (2) is out of scope; it would need
limit stencils (Stam-style evaluation) and would still differ from the drawn triangles at every finite level.

### 6.2 Root binding on the drawn triangles [R, parts H]

**Per-level resolved binding (what the evaluator uses):**
- A root is `(derived face f, triangle index t, barycentrics (b₀, b₁, b₂))`, where triangle `t` is taken from
  **the same rule the renderer uses**: `triangulate_face` on face `f` of the drawn mesh (fan from `boundary[0]` for
  convex faces).
- Bilinear interpolation inside a quad is **not** used: on a non-planar quad it does not lie on the two drawn
  triangles.
- With SubD on, the drawn mesh is the derived level-L mesh. Each of its vertices is a stencil over the cage:
  `P_derived[c] = Σ_j S_cj · P_cage[j]` (`SubdLevel.stencils`, composed across levels). So the root is
  `root = Σ_c b_c · P_derived[c] = Σ_j (Σ_c b_c S_cj) · P_cage[j] = Σ_j w_j · P_cage[j]`:
  **sparse weights `w` over cage vertices**, computed once per binding and level.
- Per frame: `root = W · P_cage_deformed`, with `P_cage_deformed` the morph/skin stage output. SubD itself runs on
  that deformed cage (§1.3), so the same linear relation holds under morph, skin and SubD.

**When this is exact, and when it is not:**
- Exact to floating-point summation order **while face `f` keeps the same triangulation**. For convex faces the fan
  is independent of positions, so ordinary deformation keeps it.
- Not guaranteed when a deformation makes the face concave in its dominant-axis projection: the renderer then
  switches to ear clipping (§1.4) and the root's triangle is no longer drawn.
- [H] Guard: each frame, check convexity of the faces that carry roots (vectorised; only root faces). A flagged root
  is re-resolved by projecting its point into the new triangulation in the face's projection plane. How often this
  triggers on Gollum must be measured.
- [H] It must be verified that the derived `core.Mesh` built by the SubD preview keeps the face boundary order of
  `catmull_clark.py:382`; otherwise the fan diagonal must be read from the derived mesh itself.
- [H] Exactness at the drawn surface also assumes the viewport draws exactly the positions the hair evaluator reads
  (same stage output, same frame). This is a sync-order requirement for the hair pass.

### 6.3 Switching SubD levels [R, H]

- **Canonical binding (stored):** `(cage face F, sub-quad index k, (s, t))` in Catmull-Clark parameter space. Level 1
  splits an n-gon into n quads; each further level splits a quad 2×2.
- **Resolution at level L:** descend via `face_parent` and the child order to the level-L face containing `(s, t)`,
  map `(s, t)` piecewise-linearly onto that face's fan triangles → `(f, t, b)` → cage weights (§6.2).
- **Behaviour on a level switch:** the root moves to the same parametric location on the new level's drawn
  triangles. In world space it shifts slightly (towards the limit surface as L grows), but it stays on what is drawn.
  Guides move with it rigidly in the root frame.
- **Level 0 quads:** the quad's 2×2 sub-quads map onto its own fan triangles the same way.
- **Level 0 n-gons (n ≠ 4)** have no drawn sub-quads: a separate rule is needed [H] — e.g. map via mean-value
  coordinates (`polygon_weights`) onto the current triangulation. Object 9 has two pentagons near the brows (§1.7).
  [R] The reworked brow topology should be all quads.

### 6.4 Root frame

[H] Normal from the drawn triangle, or from interpolated vertex normals (the rendered smooth normals are computed in
the viewport and are not linear in positions). Tangent from the rest surface (UV-u or a fixed edge), carried by the
triangle's deformation. Head object transform via the model matrix.

### 6.5 Eyebrows: two strategies, no decision yet

Both are kept as alternatives until clean brow targets exist on object 9 (§1.7, §6.6).

| | Root-frame | Embedded |
|---|---|---|
| Binding | root only; all guide points in the root's local frame | every guide point bound to its own surface point at rest (closest point) + offset along the normal |
| Under brow raise (skin stretches) | hairs move and rotate with the root; length constant; neighbouring hairs can splay apart as roots separate | hairs stretch with the skin; flow follows the skin like a wire deformer |
| Under frown / pinch (skin compresses, folds) | hairs keep shape; tips can enter skin where the brow bulges | hairs compress and bunch with the skin; can fold or interpenetrate inside folds |
| Length | preserved | not preserved (stretches with skin) |
| Sliding / separation risk | tips can lift off flat-lying brows | low: every point sticks to the surface |
| Needs | nothing new | closest point at bind time (promotion of `refsurf`, halt point) |

- **Hybrid [H]:** embedded root and direction, then renormalise to rest length along the deformed curve. This keeps
  the skin-following flow and preserves length.
- Scalp hair uses root-frame mode in any case (embedded binding of points far from the skin is ill-defined).
- [A] Whether brow hairs may stretch with the skin.

### 6.6 Brow targets to create on object 9 (answer to Manu, 2026-12-06) [R]

The targets should test the three things hair attachment can get wrong: **stretch**, **compression/folding** and
**sliding** of skin. Suggested set, left and right separately (asymmetric tests; both at 100 % gives the symmetric
case), FACS action units in brackets:

1. **Brow Inner Up L / R** (AU1): inner brow up; stretches the skin above the nose bridge vertically.
2. **Brow Outer Up L / R** (AU2): outer brow up; large translation plus stretch towards the temple.
3. **Brow Down L / R** (AU4, lowering part): whole brow down; compresses the upper lid / brow skin, tests tips
   touching the lid.
4. **Brow Pinch L / R** (AU4, corrugator part): inner brows pulled towards the centre and down, vertical folds
   between them; tests sliding and bunching.
5. **Optional — Forehead Raise** (whole frontalis): only if the hairline sits low enough to be affected.

Recommendations for making them:
- Finish the brow topology **before** sculpting the targets, and before any grooming (bindings follow later topology
  edits, but every edit costs a rebind).
- Keep the brow area **all quads** (§6.3); edge loops following the brow direction help.
- Sculpt realistic amounts; an exaggerated test is possible at weights up to 200 % (`morph_mix`).
- Combination test: Inner Up + Pinch (worried brow, AU1+4) moves skin in conflicting directions and is the hardest
  case.

### 6.7 Topology edits, posing, limits

- [R] Roots carry their cage face and corner IDs; the journal (`Mesh.watch`) flags dead faces → rebind those roots
  by closest point on the rest surface (needs the halt-point promotion). Sculpt moves follow automatically.
- [R] Groom at rest / neutral, like other edits refused while posed (AD-028 §7.1); preview in pose and expression.
  [A] whether grooming in a pose is wanted.
- LBS and linear morph artefacts transfer to roots unchanged.
- World-space or vertex-index attachment is rejected: it slides under morphs and ignores the cage-to-SubD gap.
- No hair dynamics in scope.

---

## 7. Rendering and quality-level strategy [R, PROVISIONAL]

### 7.1 Three levels from the same groom

| | Grooming Preview | LookDev | Final |
|---|---|---|---|
| Strands | guides + a density prefix (e.g. 10–25 %) | larger prefix, interactive tier | 100 % (optional density multiplier) |
| Primitive | 1 px `GL_LINES` | camera-facing ribbons | ribbons, more points per strand |
| Shading | Worklight-like, from tangent | Kajiya-Kay / two-lobe approximation with LookDev lights + SH9 | same, tuned |
| Shadows | none | baseline: §7.4 | baseline + higher map resolution; optional research items §7.4 |
| Transparency | opaque | §7.3, chosen by P0 | §7.3, accumulation-based options |
| Anti-aliasing | none | coverage handling §7.2 + Refine accumulation | many jittered samples, offscreen resolution |

### 7.2 Thin strands without flicker [H — needs the GPU prototype]

- Problem: a strand thinner than a pixel is hit or missed by pixel centres from frame to frame; it flickers,
  breaks up or changes apparent thickness. More strands or more resolution alone do not fix this.
- Candidate: clamp the projected ribbon width to at least ~1 px and scale its opacity by
  `true_width_px / drawn_width_px` (coverage-preserving width). Combined with jittered accumulation for stills.
- This makes every strand translucent, which is what makes §7.3 necessary. Whether it is stable and affordable on
  the 9800 GTX is the main question of P0.

### 7.3 Transparency on GL 3.3 [all H — needs the GPU prototype]

- **Weighted Blended OIT (McGuire & Bavoil 2013)** in its canonical form uses two targets with **different blend
  functions** (accumulation `ONE, ONE`; revealage `ZERO, ONE_MINUS_SRC_COLOR`). Per-target blend functions
  (`glBlendFunci`) are GL 4.0, **not** GL 3.3 core. Options:
  - (a) **Two passes:** accumulation pass, then revealage pass. Doubles hair geometry cost.
  - (b) **One pass, both targets additive:** store revealage as `Σ −log(1 − α)` and exponentiate in the composite.
    Needs blended float MRT on the 9800 GTX, which is unverified. That one RGBA16F accumulator blends on this card
    [D] does **not** prove that a two-target float blend is practical.
  - WBOIT is approximate by design (depth weights); quality with dense, similar-colour hair must be judged visually.
- **CPU sorting:** sorting whole strands by average depth is an approximation; it fails where strands cross or curve
  through each other. Segment-level back-to-front sorting is more accurate but sorts strands × points keys per frame
  (cost [H]).
- **Stochastic alpha test per accumulated sample:** each Refine sample discards fragments with a random threshold
  against coverage; the accumulator averages them. Order-independent, fits the existing Halton accumulator, opaque
  depth writes per sample. Noisy interactively; candidate for Final.
- **Opaque core + blended fringe:** opaque where coverage is high, blended only at thin strands; reduces the sorted
  set.
- MSAA / alpha-to-coverage: available in GL 3.3 but never tested on the 9800 GTX; not relied on.

### 7.4 Shadows

- **Baseline [R]:** integrate with the existing `KeyShadow`: hair casts into it (strands drawn into the depth map)
  and receives it; plus a cheap root-to-tip attenuation term for self-shadowing. Thin strands in a 1024² map alias;
  how bad this looks is part of P0 [H].
- **Optional research items, not baseline requirements:** opacity shadow maps, deep opacity maps (Yuksel & Keyser
  2008; GL 3.3 compatible with additive RGBA16F slices, unmeasured), PCSS for hair.

### 7.5 Renderer extensions needed

Hair pass and shaders; hair as `KeyShadow` caster; offscreen target at arbitrary resolution and a configurable
sample count beyond `REFINE_SAMPLES = 8` (ties into the LookDev render-export work, P5 there); hair parameters in
the `lookdev_quality` tiers.

---

## 8. Performance risks and benchmark plan

### 8.1 Risks [H]

1. Python/NumPy cost of interpolation and deformation on the Q9550.
2. Per-frame upload of strand points over PCIe.
3. 9800 GTX throughput for many thin, blended ribbons (the biggest unknown).
4. VRAM (≈ 395 MiB free).
5. Posed playback is already over the D3 budget; hair adds to it.
6. GPU power-state trap (compare only at "Maximum performance").

### 8.2 P0 GPU feasibility probe (before the PoC)

`experiments/drag_cost/probe_hair_*.py` in the existing probe style; container runs [C] and reference-PC runs.
Synthetic strands on the real head (object 9), no groom tools:
- Strands 1k / 5k / 10k / 25k / 50k; points per strand 8 / 16 / 32.
- Primitive variants: 1 px lines, VS-expanded ribbons (TBO), duplicated-vertex ribbons, instanced ribbons.
- Coverage-preserving width on / off.
- Transparency variants of §7.3 that the card supports.
- Hair into `KeyShadow` on / off.
- Metrics: hair GPU ms (`gpu_timer`), upload bytes and ms, VRAM, flicker measure (per-pixel variance under
  sub-pixel camera jitter against a 64-sample reference).

### 8.3 PoC benchmark

- Head object 9 at SubD 0 / 1 / 2; scalp and brow regions; guides 50 / 150 / 300.
- Scenarios: scripted comb stroke (60 dabs), length stroke, orbit, morph slider sweeps on the targets object 9 has,
  jaw and lid pose, SubD level switch, LookDev Refine, Final still at 1024×768 and 2×.
- Metrics: dab p50 / p95; strands regenerated per dab; full regeneration ms; deformation ms per frame; upload; hair
  GPU ms; frame p50 / p95; Final still wall time; **root drift** = distance from each root to the drawn triangle it
  is bound to, under morph, skin, SubD and level switches, plus the count of roots re-resolved by the convexity guard.

### 8.4 Proposed targets [R — targets, not results]

- Groom dab p95 ≤ 8 ms (the AD-020 bar).
- Groom-mode frame ≤ 16.7 ms p95 at 300 guides + preview density.
- LookDev hair + head within the AD-040 12 ms GPU budget at the interactive tier.
- Root drift ≤ float tolerance relative to head size, for roots not flagged by the guard.

---

## 9. Phased roadmap [R]

- **P0:** Manu's decisions (§11) and the GPU feasibility probe (§8.2) on the reference PC. A material uncertainty, so
  an experiment is justified (AGENTS §7a).
- **P1 — PoC** (production code in `src/mirai/groom` + `src/viewport/hair_pass.py`): §10.
- **P2:** persistence (Core value type, format bump, contract tests), undo polish, embedded / hybrid eyebrow mode
  once the closest-point promotion is decided, guide mirroring, rebinding on topology edits.
- **P3:** LookDev quality: shading, `KeyShadow` integration, the transparency method chosen in P0, tier integration.
- **P4:** Final: offscreen resolution, more accumulation samples, export (with LookDev's render export).
- **Later / optional:** clump and frizz modifiers, painted density, card LOD, GPU-side deformation (TBO / transform
  feedback), the optional shadow research of §7.4. **Not planned:** dynamics, node graphs, expression systems.

---

## 10. Minimal proof of concept

**Scope:**
- Object 9 head; Groom Room; two regions: a small scalp patch and a brow region (symmetric or L/R [A]).
- Plant ~20–40 guides; Comb, Length and Smooth brushes.
- Interpolation to ~500–5,000 strands with a density slider.
- Roots bound per §6.2–6.3 (cage weights), so they follow morph, skin and SubD.
- Brows in root-frame mode first; embedded / hybrid after the closest-point decision.
- Grooming Preview (lines) ↔ LookDev (ribbons with the P0-chosen coverage and transparency method, Refine
  accumulation) on the same groom data.
- Groom held in memory (unsaved) unless Manu decides otherwise [A].

**Acceptance, PoC (deformers that exist on object 9 at that time):**
- Root drift under the morph targets object 9 actually has, jaw (`Kiefer`) and lid poses, SubD 0 / 1 / 2 and level
  switches (§8.3).
- Dab p95 measured against the 8 ms bar.
- Artist test: KEEP / ITERATE / REJECT.

**Later eyebrow validation (separate):**
- With the new brow targets on object 9 (§6.6): drift, visual sliding / separation, and the comparison of
  root-frame, embedded and hybrid modes under each target and the AU1+4 combination.
- Before those targets exist, no claim of eyebrow attachment under `Brows_Up` / `Brows_Pinch` is made. If the new
  targets exist when the PoC is built, this validation can run inside the PoC.

---

## 11. Reference systems and open decisions

### 11.1 Concepts to adopt

- **Blender Curves / hair:** curves with points and per-curve attributes, surface binding, deterministic child
  interpolation from guides, the brush set (comb, cut, grow, smooth, puff, density).
- **Maya XGen (Interactive Groom):** guides, region masks, clump as a modifier, density control.
- **Ornatrix / Yeti-style separation** of authored guides and generated strands (strand cache).

### 11.2 Concepts to skip (too heavy for Mirai)

Node graphs / geometry nodes, XGen expressions and archive primitives, simulation, generic modifier stacks.

### 11.3 Open decisions for Manu [A]

1. Brow targets on object 9 (§6.6) — in progress per Manu 2026-12-06.
2. Intended look and density: sparse wispy vs. denser.
3. Grooming only at rest, or also in a pose.
4. Brow hairs: stretch with the skin, or keep their length.
5. PoC persistence: in memory only, or saved from the start.
6. Groom Room vs. integration into Brush Mode.
7. Symmetric brows by default.
8. Promotion of the `refsurf` closest-point query from `experiments/` (halt point).
9. Final-render resolution and time budget.
10. Key bindings.

---

## 12. Next step

P0 GPU feasibility probe, then the PoC, in a **fresh session** (new implementation context). Suggested model:
Opus, high effort.
