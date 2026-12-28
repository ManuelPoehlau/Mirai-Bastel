# AD-050 — Animated MediaPipe face mesh as a session reference, and „Bild einfrieren“

**Status:** **BUILT (2026-12-19), Praxistest open (§11).** Ordered by Manu 2026-12-19 (task „MediaPipe Animated Face
Mesh – Reference, Freeze Frame & Future Editing Architecture“: Phase 1 + Phase 2 complete, Phase 3 only designed).
Every engineering value below is `PROVISIONAL` until Manu's Praxistest.
**Mode (M5):** Production package (Type C gate decided in this AD; no stop point hit, §10).
**Baseline:** `main` @ `c059b03`.
**References (binding):** [AD-047](AD-047-VIDEO-REFERENCE-BACKDROP.md) §6–§8, §15 (the video, its clock, its lane) ·
[AD-042](AD-042-LIKENESS-CAMERA-M1.md) §7 (backdrop seam), §18.3 (photo fit) · [AD-046](AD-046-ANIMATION-CORE-DATA.md)
(`Scene.animation` — not used here) · [AD-027](AD-027-INTERACTION-LAYER-SESSION-SLOT.md) §3.4 ·
[MEDIAPIPE_FACE_TRACKING_FEASIBILITY_2026-12-17](../research/MEDIAPIPE_FACE_TRACKING_FEASIBILITY_2026-12-17.md) ·
[REFERENCE_HARDWARE](REFERENCE_HARDWARE.md).

## Kurzfassung für Manu (Deutsch)

- `analyze_video.py` (und die Aufnahme `R` im Tracker) schreibt jetzt neben der CSV eine **`<name>.facemesh.npz`**:
  alle 478 Punkte jedes Bildes, mit den echten Bildzeiten, Bilder ohne Gesicht ausdrücklich markiert. Die CSV und
  `track_to_keys.py` bleiben genau wie vorher.
- In Mirai, Panel **„Kamera“ › „Face Mesh“**: **„Face Mesh laden ...“** zeigt das Netz als orangefarbenes 3D-Drahtgitter.
  Es läuft mit der **Zeit des Videos** (Play, Pause, Ziehen, ±1 in der Videoleiste) – keine zweite Zeitleiste.
- Drei Darstellungen: **„Im Bild“** (liegt in der Kameraansicht genau auf dem Video und ist von der Seite echtes 3D, in
  der Tiefe, in der dein Modell steht), **„Frei“** (am Ursprung, Augenabstand außen 8,9 cm), **„Frontal“** (wie Frei,
  aber die Kopfdrehung herausgerechnet). **„Zeigen“** blendet es aus.
- **„Bild einfrieren“** macht aus dem gezeigten Bild ein ganz normales Objekt („Face Mesh Frame 123“, 468 Punkte, die
  Dreiecke von MediaPipe): auswählen, sculpten, glätten, speichern wie jedes andere. Abspielen und „Entfernen“ fassen
  es nie an.
- Die Referenz selbst ist kein Objekt der Szene und nicht anklickbar. Seit 2026-12-27 merkt sich die Szene, welche
  Datei geladen war (AD-047 §16).
- **Wichtig:** MediaPipes Tiefe ist geschätzt, nicht gemessen. Das Netz ist eine plausible Gesichtsfläche, keine
  Vermessung deines Gesichts.

## 1. What exists (M1) and what was reused

- **Tracking:** `experiments/face_tracking_mediapipe/` — `pipeline.FacePipeline` (VIDEO / LIVE_STREAM), `gaze.frame_values`
  (derived values only), `export.py` (`mirai-face-track/0` CSV: gaze, lids, jaw, head angles — no geometry),
  `analyze_video.py` (container pts times, VFR kept), `tracker.py` (live recording), `track_to_keys.py` (CSV → keys).
- **Video:** AD-047 `VideoReference` over libmpv, one video per session on one likeness camera, transport in the video
  lane (§15). Its time (`VideoReference.time` = mpv's `time-pos` of the frame shown) is the only clock this AD uses.
- **Camera / backdrop:** the likeness camera (pose, lens, `photo_fit`) and `photo_fit.photo_corners` /
  `photo_point_ndc` — exactly how the video is placed in the gate.
- **Drawing:** the viewport's host-overlay contract (`Viewport.add_overlay`, duck-typed `sync` / `draw`) and the
  flat-colour GLSL 330 program of `gl_line_overlay` — no new shader, no new GL feature.
- **Objects:** `ObjectController.add_mesh_object` (Add Mesh / Import OBJ: one Undo step, mode 4, selected) and
  `scene_factory.mesh_from_positions_and_faces`. Saving is the normal scene file.
- **Not reused, on purpose:** `Scene.animation` (AD-046 channels are rig controls, not vertex streams; the task forbids
  it), the animation timeline (a second clock), scene objects of state Reference (they are pickable, saved, in the
  outliner — the live reference must not be).
- **Nothing like it existed before.** No earlier attempt to reject.

## 2. Architecture (one picture)

```
experiments/face_tracking_mediapipe            src/ (Mirai, no MediaPipe)
  pipeline values["landmarks"/"matrix"]
  face_mesh_export.FaceMeshWriter  ──►  <name>.facemesh.npz  ──►  media/face_mesh.load_face_mesh → FaceMeshAsset (immutable)
                                                                    controllers/face_mesh.FaceMeshReference (session)
  VideoReference.time (AD-047) ───────────────────────────────────►   update(t, CameraFrame) → positions (478×3, reused)
                                                                    viewport/gl_reference_lines.GLReferenceLines (host overlay)
                                       „Bild einfrieren“ ─► copy ─►  ObjectController.add_mesh_object → normal SceneObject
```

`Application` owns the reference (`_face_mesh`, `_face_mesh_overlay`), ticks it in `update_viewport` right after the
video's tick, and releases it on „Entfernen“, a scene replacement (like the video, AD-047 §6) and shutdown. The two
lifecycles are independent: the reference is session data; a frozen object is scene data.

## 3. File format `mirai-face-mesh/1`

**Choice:** one uncompressed NumPy `.npz` (zip of `.npy` arrays) per take, `<name>.facemesh.npz` beside the CSV.
Why: one file to pick (no sidecar to lose), NumPy on both sides already (Mirai's only runtime dependency; the
experiment venv), `np.load(allow_pickle=False)` is safe, arrays are typed and shaped, new arrays can be added without
breaking readers (Phase 3), and a 60 s take at 30 fps is ≈ 10 MB, read in milliseconds. A raw `.bin` + JSON sidecar
was the alternative: same content, two files, a hand-written header reader. Not chosen.

| Array | dtype, shape | Meaning |
|---|---|---|
| `meta_json` | uint8 bytes | UTF-8 JSON: `schema`, `source` (video file name), `resolution` [W, H] analysed, `video_native`, `video_fps`, `frames`, `frames_with_face`, `duration_ms`, `time_source`, `timing`, `topology.source`, `has_matrix`, `conventions`, `geometry_sha256`, `producer` |
| `t_ms` | float64 (N,) | each processed frame's own time from the first one (container pts / camera clock); VFR, gaps, bursts kept |
| `frame` | int64 (N,) | source frame index (phone: the service's seq) |
| `face` | uint8 (N,) | 1 = face tracked, 0 = none (its row is NaN; **never interpolated in the file**) |
| `points` | float32 (N, 478, 3) | MediaPipe normalized landmarks as returned |
| `matrix` | float32 (N, 4, 4) | optional: facial transformation matrix, NaN where none |
| `triangles` | int32 (852, 3) | MediaPipe's `FACE_LANDMARKS_TESSELATION` (2 556 connections = 852 closed triples), MediaPipe's winding |
| `iris_loops`, `iris_centres` | int32 (2, 4), (2,) | `FACE_LANDMARKS_RIGHT_IRIS` / `LEFT_IRIS` rings and centres 468 / 473; row 0 = viewer's left eye |

**Conventions** (also inside every file): points x right / y down in 0..1 of the analysed, unmirrored image; z =
relative depth in roughly the scale of x (`z·W` pixels), smaller = closer to the camera, origin near the head's
centre — **not metric**. Matrix: canonical metric face (cm) → MediaPipe's virtual camera (x right, y up, looking down
−z), column vectors. Tessellation winding: counter-clockwise from the front in a y-up frame. Verified in the
container with real MediaPipe on rendered images of MediaPipe's canonical face (§9): z sign and scale (slope 0.7–0.84,
r = 0.94), the matrix's axes (rotation within 10–15° of ground truth) and x/y.

**Validation (Mirai's reader):** schema family and exact version, required arrays, shapes, finite increasing times,
finite points in face frames, triangle indices in range and non-degenerate, iris indices, resolution, file size
(< 1 GB). Each refusal is one German status line (`FaceMeshError`). Unusable matrices are dropped (optional data).

**Backward compatibility:** `mirai-face-track/0` CSV unchanged (`export.COLUMNS` untouched; the landmarks travel in
the same `values` dict but `row_from_values` does not read them). `track_to_keys.py` untouched; its tests pass.
`--no-mesh` on both producers skips the geometry.

## 4. Presentation (`controllers/face_mesh.py`, `PROVISIONAL`)

World: 1 unit = 1 cm, Y up, the front looks down +Z (AD-033). MediaPipe pixels `p = (x·W, y·H, z·W)`.

- **„Im Bild“ (image):** every point on the ray of the likeness camera through its image position — the same gate,
  crop scale, shift, roll and mirror as the video backdrop (`photo_point_ndc` of the camera's `photo_fit`, computed in
  a window-independent gate frame) — at depth `D + Δz` where `D` = the camera's target distance (where the model
  stands) and `Δz` the point's relative depth at the same scale `s = D · |gate height per unit depth| / H`. Result: in
  the camera view the wire lies exactly on the video (tested to 1e-4 NDC, also with roll/shift/scale); from any other
  view it is real 3-D with the face's relief. Camera: the video's camera, else the active one. A mirrored picture
  mirrors the mesh (the freeze reverses the winding then).
- **„Frei“ (free):** `s · (p − c)` with y and z flipped to Y-up / +Z-front; `c` = the take's median face centre, `s` such
  that the take's median outer eye-corner span (landmarks 33–263, 3-D) is MediaPipe's canonical face's **8.89 cm** —
  an average adult, a deterministic and documented scale, *not* the person's size. The head's motion in the image
  stays.
- **„Frontal“:** free, then per frame the rotation of its facial transformation matrix (nearest proper rotation by SVD)
  taken out about the frame's centroid: the face always looks down +Z (only with matrices). Perspective of the real
  lens stays in the points (≈ 1 cm at the edges on the 45 cm synthetic take).
- Default on load: „Im Bild“ when there is a camera, else „Frei“. Look: warm orange `(1.0, 0.55, 0.12)`, the part
  behind the model at 28 % — no production colour. The wire = 1 322 tessellation edges + iris rings and spokes.
- Overlay and 3-D inspection coexist: it is one 3-D wire in world space; the camera view is just the view in which
  „Im Bild“ coincides with the video. No screen-space drawing anywhere.

## 5. Playback and lifecycle

- **One clock:** the mesh shows `asset.index_at(video.time)` — the **recorded frame nearest in time** (the video shows
  discrete frames; on a CFR working copy of the analysed file the nearest frame is the same frame). Without a video:
  time 0 (the take's first frame). Scrub, ±1, play and pause are AD-047's; while a ±1 seek is pending the mesh shows
  what the video shows. Original times, never `frame / fps`.
- **Missing faces:** a frame with `face = 0` hides the wire and disables the freeze with the reason; outside the take
  (more than half an interval before / after) likewise.
- **Interpolation:** implemented in the reader (`points_at(interpolate=True)`) and **off** in the app: it blends two
  recorded neighbours only when both have a face and their interval is ≤ 1.5 × the median (never across a missing face
  or a dropped stretch). Evaluated as not appropriate by default, because the video itself never shows in-between
  frames; it matters only if the mesh comes from a different frame rate than the video.
- **Lifecycle:** load (replaces an earlier reference; a refused file keeps the loaded one), „Entfernen“, scene
  replacement and shutdown release it (overlay removed from the viewport and its GL list freed). Since 2026-12-27 the scene file names
  it and brings it back (AD-047 §16); its data is never saved.
- **Belongs to the video:** `source` stem = video stem, or the video is a `prepare_reference.py` copy
  (`<stem>_ref_…`); otherwise it still follows the video's time and the info line says „anderes Video?“.

## 6. „Bild einfrieren“ (Phase 2)

`Application.freeze_face_mesh()`: the 468 face landmarks **as displayed** (current presentation) in landmark order
(vertex *i* = landmark *i*, which a later re-projection or Phase 3 can rely on) and MediaPipe's 852 triangles (winding
reversed for a mirrored picture) → `mesh_from_positions_and_faces` → `ObjectController.add_mesh_object` (mode 4, the
only selection, one Undo step, layer gate `new mesh`). Name `Face Mesh Frame <source frame, 3 digits>` (made unique).
The status line names the source file and time. The iris rings are **not** part of the object (MediaPipe gives no
iris surface, a loose disc would get in the way of sculpting the eye area); eye and mouth openings stay open (they
are holes in MediaPipe's tessellation). **Source info is not stored on the object:** that needs a new object field
in the scene format, which this task excludes — the name carries the frame, the status line the file and time.
Refused without a reference, outside the take, and on a frame without a face.

## 7. Future Phase 3 — editable mesh animation (proposal only, nothing built)

[AD-053 §1.3](AD-053-PERFORMANCE-CAPTURE-PERFORMER-CHARACTER-SETS.md#13-ad-050-7-phase-3-source-side-correction-layer) (2026-12-25, PROPOSED) recommends parking this phase: corrections go to the character targets and the hand layer.

Principle: the `.facemesh.npz` stays the immutable source; artist work is a **separate correction layer**.

- **File:** `<name>.facemesh-edit.npz` (schema `mirai-face-mesh-edit/1`) bound to the source by its
  `geometry_sha256` and landmark count. Content: correction **keys** — each a time (source frame index or ms), a sparse
  set of landmark ids and their deltas, stored in the **canonical frontal space** (free/frontal coordinates of §4, so a
  correction follows the head when it turns) — plus per-key a falloff in time (hold, linear, smooth over a range).
- **Evaluation:** `corrected(t) = place(source(t)) + R(t) · Σ_k w_k(t) · Δ_k` (R = the frame's head rotation;
  without matrices: free space). Missing-face frames stay missing. Removing a key = removing it from the layer.
- **Editing:** sculpt a *frozen proxy* of the current frame with the normal tools, then „Korrektur übernehmen“ stores
  `proxy − source` as a key (vertex *i* = landmark *i* makes the difference trivial); scrubbing re-evaluates. No live
  sculpting on the overlay, no generic deformation framework.
- **Unresolved (Manu):** P3-1 corrections per frame only, or ranges with falloff? P3-2 in which space (frontal vs.
  image)? P3-3 should a correction layer travel with a scene (scene-format change) or stay a sidecar file? P3-4 does
  playback of corrected geometry need key interpolation across missing-face frames? P3-5 how corrections relate to
  re-tracking the same video with a newer MediaPipe (new hash → rebind by frame index?).
- Nothing in this AD blocks it: the source is immutable and hash-identified, vertex order = landmark order, the
  placement is a pure function of (points, frame, presentation), the overlay already takes any positions.

## 8. Performance (reference PC: Q9550, 9800 GTX, GL 3.3)

Topology uploaded once (`vertex_list_indexed`, 2 676 indices); a new video frame writes 478 × 3 float32 into the same
vertex buffer with one `memmove` (tested: one vertex list for the session, one write per new frame, none while
paused). The placement is a few NumPy ops on 478 points, only when the shown frame, the presentation or the camera
changed. Unloaded or never loaded: no overlay, one `is None` check per tick. Hidden: the overlay returns at once. No
compute shader, no GL above 3.3, no new dependency. Frozen objects are plain meshes. Container (this machine, not
the Q9550): placement per new frame median 0.02 ms (free), 0.04 ms (image), 0.06 ms (frontal), p95 < 0.09 ms.
*Not measured on the reference PC yet* (§11).

## 9. Tests and checks (container 2026-12-19, Python 3.13, llvmpipe, xvfb)

- `tests/test_face_mesh_reference.py` (32): reader (counts, irregular times, NaN rows, topology once / manifold /
  oriented, iris, refusals for version, schema, header, missing array, NaN, time, triangle, degenerate, shape, empty,
  cut file, missing file, read-only asset), sampling (nearest by time, gap sides, outside, interpolation rules), free
  (cm, Y-up, +Z front, winding), frontal (rotation removed), image (on the video to 1e-4 NDC with and without a fit,
  depth at the target, mirror + freeze winding), the video clock (seek, pending step, play, pause, missing face), no
  upload without a change, lifecycle (replace, refused file, remove, scene load), isolation (no object, no vertex, no
  `Scene.animation`, nothing in the scene file), freeze (468 / 852, positions as displayed, same triangles, invariants,
  selection, one Undo step, unique name, independence from playback and removal, Smooth brush stroke on it, save and
  reload), the overlay's data path.
- `tests/test_gui_face_mesh_window.py` (2, real window + production GL types): the wire is drawn in its colour, one
  vertex list for the session and one position write per new frame, no GL error, gone after removal; the panel
  section's rows and its freeze / frontal / remove clicks.
- `experiments/face_tracking_mediapipe/tests/test_face_mesh_export.py` (8): writer round trip, NaN rows, times, matrices,
  `.part` removed, time order and landmark count checked, Mirai's reader accepts the writer's file, CSV row unchanged,
  the committed sample, MediaPipe's topology (when installed: ran with mediapipe 1.4.0).
- **End to end with real MediaPipe (container):** 90 rendered frames of MediaPipe's canonical face → `analyze_video.py`
  → `.facemesh.npz` (90/90 faces) → loaded in Mirai, frozen. Plus screenshots: „Frei“ in orbit, „Im Bild“ on the
  rendered face in the camera view, the same from the side.
- **Not validated:** Manu's own video, the reference PC, the feel of the three presentations and the colour.

## 10. Stop points checked

No Core change, no scene-format change (frozen objects are ordinary meshes; the reference is never saved), no
`Scene.animation`, no MediaPipe or new dependency in `src/` or `requirements*.txt`, no key binding, no retargeting, no
change to the Gollum scene or rig, no second transport. Additive outside the new modules: `Viewport.remove_overlay`,
`Application` entries + tick + release, one `GL_TYPES` entry, the panel section, one file-browser filter, the layer-gate
class of `freeze_face_mesh`. → No stop; built in one go as ordered.

## 11. Praxistest für Manu (Deutsch, ca. 25 Minuten)

Vorbereitung (PowerShell im Repo-Ordner, Branch holen):

```
git fetch origin
git checkout claude/project-thread-1iuq6x
cd experiments\face_tracking_mediapipe
.\.venv-mp\Scripts\Activate.ps1
python analyze_video.py C:\pfad\deine_arbeitskopie.mp4
deactivate
cd ..\..
python src\main.py
```

Einfacher (ab 2026-12-19, [`start\`](../../start/README.md)): das Video auf `start\Video analysieren.bat` ziehen. Das macht
die Arbeitskopie und analysiert genau diese, ohne venv-Umschalten; Mirai dann mit `start\Mirai starten.bat`.

Am besten die **Arbeitskopie** analysieren, die du auch in Mirai lädst (`prepare_reference.py`), dann stimmen die Bilder
genau. Es entsteht `recordings\<name>.facemesh.npz` neben der CSV. Ohne eigenes Video: die Beispieldatei
`experiments\face_tracking_mediapipe\example\synthetic_face_mesh.facemesh.npz` (synthetisch, kein Mensch).

1. **Laden:** Szene mit Kopf, „Kamera [+]“ → „Neu aus Ansicht“ → „Durchschauen“ → „Video laden ...“ (deine Arbeitskopie),
   dann unter „Face Mesh“: „Face Mesh laden ...“. Liegt das orange Netz auf deinem Gesicht im Video?
2. **Abspielen:** Play, Pause, `<` / `>`, die Spur ziehen. Läuft das Netz mit, ohne zu hängen? Bild ohne Gesicht: Netz weg?
3. **Räumlich:** Kameraansicht verlassen und um das Netz herum drehen. Ist die Tiefe brauchbar (Nase vorn, Augen
   zurück)? Dann „Frei“ und „Frontal“ ausprobieren.
4. **Einfrieren:** ein gutes Bild suchen (z. B. Mund halb offen), „Bild einfrieren“. Dann `1`, Brush Mode (Alt+B),
   glätten / sculpten, Soft Selection. Fühlt es sich wie ein normales Objekt an?
5. **Speichern / Entfernen:** Szene speichern, neu laden: das Objekt ist da. „Entfernen“ beim Face Mesh: das
   eingefrorene Objekt bleibt.

| Punkt | Urteil |
|---|---|
| Netz liegt im Bild auf dem Video | |
| Mitlaufen beim Abspielen / Ziehen (flüssig auf dem alten PC?) | |
| Tiefe von der Seite brauchbar? „Frei“ / „Frontal“ nützlich? | |
| Farbe / Sichtbarkeit (orange, hinten blass) | |
| Eingefrorenes Objekt als Modellier-Start brauchbar? | |
| Platz im Panel „Kamera“ richtig, oder eigener Ort? | |
