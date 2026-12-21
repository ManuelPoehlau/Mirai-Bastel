# AD-052 — Face Mapping, Phase 2: regions, per-region strength, locks

**Status:** **BUILT** 2026-12-21 (Phase 2 up to §15, branch `claude/project-thread-y0jwhx`; §17 = status, deviations, measurements). Approved by Manu 2026-12-21 („Wie empfohlen“, B-1…B-4 as recommended). Open: Manu's Praxistest §14 and the reference-PC rows (§17.5).
**Mode (M5):** Type C architecture gate. After approval: one Production package up to the Definition of Done (§15).
**Baseline:** branch `claude/project-thread-me3zls` @ `18a12e9` (AD-051 Phase 1 + the panel-button fix). Phase 1 is
**not merged into `main`**; this AD builds on that branch, not on `main` (AD-051's header still names `main` @ `b96c3d5`
as its own baseline, which is correct for Phase 1 but not for this AD).
**Asked by:** Manu, 2026-12-21 („wir können mit Stufe 2 weitermachen“), after his Phase-1 check on Head_14: the panel
buttons work again, the quick tier and „Neu anpassen“ both react to anchor edits, the quick effect is subtle.
**References (binding):** [AD-051](AD-051-FACE-MAPPING-PHASE1.md) (the room, the value, the sidecar, the worker, §17
status) · [FACE_MAPPING_EDITOR_DESIGN.md](../research/FACE_MAPPING_EDITOR_DESIGN.md) rev. 2 §6 (regions, influence, the
measured post-scale) and §12 (roadmap) · [FACE_DEFORMATION_RETARGETING_MEDIAPIPE_TO_GOLLUM.md](../research/FACE_DEFORMATION_RETARGETING_MEDIAPIPE_TO_GOLLUM.md)
§11 (O-3) · [AD-041](AD-041-WEIGHT-PAINTING.md) (brush footprint, stroke, symmetry, heatmap) ·
[AD-REGIONS-01](AD-REGIONS-01-FACE-REGIONS-STORAGE.md) (polygroups; **not** used) · [AD-025](AD-025-TOPOLOGY-PROVENANCE-AND-POINT-LAYERS.md)
(IDs never reused) · `src/mirai/hidden.py` (a FaceId set outside `Mesh.face_regions` that follows topology edits) ·
[REFERENCE_HARDWARE](REFERENCE_HARDWARE.md).
**Tags:** [V] verified on the baseline · [M] measured in the cloud container (Linux, Python 3.13, NumPy 2.5, 4 cores) ·
[RP] measured on the reference PC · [H] estimate · **B-** Artist decision (this AD) · **E-** Engineering decision (set here).

---

## Kurzfassung für Manu (Deutsch)

**Worum es geht:** In Stufe 1 bestimmst du, *welcher* MediaPipe-Punkt *welchen* Punkt auf Gollum bewegt. Was fehlt,
ist **„wie stark“**: Wie viel von deiner Bewegung bekommen Gollums Brauen, Lider, Wangen, Lippen? Das ist die offene
Frage O-3 aus dem Spike. Dein Eindruck aus dem Test („schnell“ wirkt kaum) passt dazu: Ein verschobener Anker ändert
Gollum nur örtlich und wenig (gemessen höchstens 0,05–0,07 Augapfel-Radien). Für sichtbar mehr oder weniger Ausdruck
braucht es einen Stärke-Regler pro Gesichtsbereich.

**Was Stufe 2 bringt** (Vorschlag):

- **Regionen, automatisch vorgeschlagen:** Mirai teilt Gollums Gesicht in rund 19 Bereiche (Stirn, Braue R/L, Oberlid
  und Unterlid R/L, Augenumgebung R/L, Nase, Nasenflügel, Wange R/L, Oberlippe, Unterlippe, Mundwinkel R/L, Kinn,
  Kiefer). Der Vorschlag kommt aus MediaPipes Gesicht, das diese Bereiche kennt. Du musst nichts malen, um anzufangen.
- **Stärke pro Region**, 0 bis 150 %, links und rechts gekoppelt (abschaltbar). Die Wirkung siehst du **sofort** in der
  Vorschau, ohne „Neu anpassen“: gemessen kostet das unter einer Millisekunde.
- **Sperren:** Eine gesperrte Region bewegt sich gar nicht, und nichts sickert hinein. Der Übergang liegt außerhalb.
- **Grenzen korrigieren:** mit einem Pinsel wie im Weight Room, der Flächen der aktiven Region zuweist (Empfehlung,
  B-3). Deine Korrekturen bleiben bei „Neu anpassen“ erhalten, wie deine Anker.
- **Anzeige:** Regionen als Farben, oder die **tatsächliche Wirkung** als Wärmebild (die Glättung am Rand macht aus
  50 % in der Praxis etwa 60 %; das Wärmebild zeigt die echte Zahl). Deine ZBrush-Polygruppen bleiben unberührt.
- **Nebenbei behoben:** Die abgeleiteten Daten passen auf Head_14 nicht ins Speicherbudget (geschätzt 165–195 MB statt
  120 MB). Gemessen auf Head_09: mit einer anderen Rechenweise sinkt der Speicher von 102 MB auf etwa 28 MB, das
  Ergebnis bleibt gleich (Abweichung 10⁻¹³), und „schnell“ wird von 0,16 s auf 3 ms schneller. Das entscheide ich
  als Technik, nicht du.

**Nicht in Stufe 2:** Einfluss frei malen (Stufe 3), Lider über die Lid-Regler (O-4), Kiefer gleicher Winkel oder
gleiche Öffnung (O-5). Die Kieferöffnung selbst wird von den Regionen nicht verändert.

**Was du entscheiden musst** (§13), je mit Empfehlung:

| # | Frage | Empfehlung |
|---|---|---|
| **B-1** | Was kommt jetzt: Regionen mit Stärke und Sperren, oder gleich der freie Einfluss-Pinsel? | **Regionen jetzt**, Pinsel in Stufe 3. Regionen funktionieren ohne Malen, der Pinsel kommt später auf dieselbe Wirkungskarte. |
| **B-2** | Stärke 0–150 % (über 100 % = übertreiben), links/rechts standardmäßig gekoppelt? | **Ja.** |
| **B-3** | Grenzen korrigieren mit einem Flächen-Pinsel (wie Weight Room) oder mit Mirais normaler Flächenauswahl plus „Zur Region“? | **Pinsel.** Derselbe Pinsel dient in Stufe 3 für den Einfluss. |
| **B-4** | Eigene Punkte auf dem MediaPipe-Gesicht (zwischen den 468 Punkten) jetzt oder später? | **Später**, erst wenn du in der Praxis einen Punkt vermisst. Gemessen liegt der nächste der 468 Punkte höchstens ~0,4 cm entfernt. |

**Offen aus Stufe 1:** Der Praxistest AD-051 §14 ist erst teilweise gemacht (Knöpfe, beide Rechenstufen). Er blockiert
Stufe 2 nicht, weil Stufe 2 nur ergänzt. Ich schlage vor, die restlichen Punkte von §14 im Praxistest von Stufe 2
mitzuprüfen (§14 hier).

---

## 1. What exists, what was tried, what was rejected (M1)

- **Exists [V]:** the Phase-1 room (`controllers/face_map_room.py`), the immutable `FaceMapping` value with one
  `FaceMappingCommand` per action, the sidecar `<stem>.facemap.json` (`face_mapping_files.py`, unknown keys kept), the
  worker build, the H7 preview stage, a **global** `strength` (`retargeter.frame(…, strength)`, applied before the eye
  guard). `register.correspond` already returns `t_tri` (the source triangle per target triangle), which is what a
  region proposal needs. The Weight Room's brush (AD-041: footprint, stroke buffer, `CageRays`, symmetry, heatmap via
  `weight_heatmap` → `GLSoftShadingOverlay.set_heat`). `hidden.py` keeps a FaceId set outside `Mesh.face_regions` and
  carries it through topology edits by reading the change journal (`inherit`).
- **Tried and measured [M]:** influence after vs inside the solve (design §6.2: smoothed post-scale border jump p95 0.17
  vs in-solve 0.16, 0.04 ms vs 43 ms + re-factorisation); dense match restricted to lip/lid groups (design §6.1a: no
  measurable change, 0 triangle mismatches in the automatic correspondence on Head_09); the memory of the derived data
  (AD-051 §17.5: 103 MB on Head_09) and a low-rank (Woodbury) form of the anchored solve (§9 here, measured today).
- **Rejected:** regions in `Mesh.face_regions` (holds the ZBrush polygroups; one group per face, design §1.3); regional
  strength inside the solve as the default (1000× the cost for no visible gain, design §6.2); a hard (unsmoothed) mask
  (border jump 2–4× the interior, design §6.2); restricting the dense match now (no observed failure, §6 item 4); a
  sparse factorisation library (SciPy is not a runtime dependency, `requirements.txt` pins NumPy only).
- **Observed in Phase 1 (Manu, 2026-12-20/21):** the quick tier's effect is hard to see by eye; a before/after
  screenshot shows it does change. Not a bug (AD-051 memory note): the quick tier keeps the last full build's fit.
  Regional strength is the control that changes the *amount* of motion, which an anchor drag does not.

## 2. Decision proposed (one screen)

1. **Mapping regions** are a mapping-owned labelling of Gollum's faces, **proposed** from a fixed label table on
   MediaPipe's 852 canonical triangles through the existing correspondence, and **corrected** by the artist; only the
   corrections are intent (§4). **E-8** (scope **B-1**)
2. **Per-region strength and lock** are intent; they act on the rest-space residual **after** the transfer and
   **before** the eye guard, as one smoothed per-vertex influence field (§5). They never invalidate the derived data:
   no „Neu anpassen“ after a strength change. **E-9** (range and side coupling **B-2**)
3. **Boundary correction** with a face brush built on the Weight Room's footprint (§6). **E-10** (**B-3**)
4. **Memory fix:** the anchored solve becomes a low-rank update of the plain inverse (Woodbury); the second and third
   dense blocks and the dense `L_fc` go (§9). **E-11**
5. **Custom source points (C)** stay parsed-and-refused as in Phase 1 (**B-4**); a dense-match restriction is not built
   (§6 item 4).

## 3. Boundaries

```
 src/mirai/face_mapping.py           + RegionIntent (frozen): gains, locks, link_sides, overrides
                                     + REGION_TABLE (scheme, version): names, L/R partners, display colours
 src/mirai/face_retarget/regions.py  NEW, NumPy only: label_target(corr, T, face_of_tri, table) -> per-face label
                                     influence(V, T, face labels, gains, locks, steps) -> per-vertex field
 src/mirai/face_retarget/retargeter.py  frame(…, influence=None): X = V + strength·f·(X_dt − V) before the eye guard
 src/mirai/face_retarget/transfer.py    anchored solve as Woodbury on L_ff⁻¹ (§9)
 src/mirai/face_retarget/data/          + mediapipe_canonical_regions.npz (label per canonical triangle, vendored)
 src/mirai/controllers/face_map_room.py + „Regionen“ mode: region brush session, region overlay, gain / lock commands
 src/gui/face_map_panel.py              + Regionen section (list, sliders, lock, link, display switch)
```

Same rules as AD-051 §3: the algorithm sees arrays and the intent only; the editor computes no geometry; the profile
is the only thing that crosses a session; `Mesh.face_regions` is neither read nor written.

## 4. Data model (E-8)

```
FaceMapping (frozen)  + regions: RegionIntent
RegionIntent (frozen):
    table: "mediapipe-face-regions", table_version: 1
    gains:  {region_name: float}          # only entries ≠ 1.0; range B-2 (0.0 … 1.5)
    locks:  frozenset[region_name]
    link_sides: bool                      # default true (B-2): a change on "… R" sets "… L" in the same step
    overrides: tuple[RegionOverride, ...] # the artist's boundary corrections, sorted by FaceId
RegionOverride (frozen): face: FaceId, region: region_name | "none", rest_centroid: (x, y, z)
```

- **Proposal = derived, corrections = intent.** After every full build the room labels each target face from the
  correspondence (§4.1). The face's shown region is its override if there is one, else the proposal. A „Neu anpassen“
  that moves the correspondence moves the unedited boundaries with it and never an overridden face — the same rule as
  `origin = auto` vs `artist` for anchors (AD-051 §5, design §5.4), so no new Artist rule is introduced.
- **Strength and locks do not enter `inputs_sha256`** (they act after the transfer, §5); overrides do not either (they
  change no fit, no correspondence, no factorisation). A strength change therefore never shows „Neu anpassen nötig“.
- **Topology:** overrides follow topology edits through the edit's change journal like `hidden.inherit` (a child face
  takes its parent's override). A FaceId that is dead at load (e.g. after an external round trip) is re-attached to
  the live face nearest its `rest_centroid` and counted in the status („n Regionskorrekturen nachgeführt“); the
  design §7.3 rows apply unchanged to anchors.
- **Invariants (tested):** gains finite and in range; every name in `gains`, `locks`, `overrides` is in the table or
  `none`; with `link_sides` the L/R gains and locks are equal after every command; overrides unique per FaceId.
- **Profile:** `intent.regions` in `mirai-face-mapping/1` (a new key, no changed meaning; Phase-1 readers keep it
  verbatim through `unknown`, AD-051 §17.1). No schema bump.

### 4.1 The region proposal

1. **Source table (E-12):** each of MediaPipe's 852 canonical triangles gets one label, built once from MediaPipe's
   published landmark sets (lips, eyes, eyebrows, nose, oval) and the Phase-1 group lists (`face_retarget.groups`),
   checked in as a data asset with its source hash and checked by a test against the canonical topology (every
   triangle labelled, L/R mirror-consistent, lip and lid triangles agree with the Phase-1 groups). Labels
   (`PROVISIONAL`): `forehead`, `brow_R/L`, `lid_upper_R/L`, `lid_lower_R/L`, `eye_surround_R/L`, `nose`,
   `nostril_R/L`, `cheek_R/L`, `lip_upper`, `lip_lower`, `mouth_corner_R/L`, `chin`, `jaw_R/L`, `none` (outside the face).
2. **Target labels:** per target triangle the label of its correspondence triangle `t_tri`; per face the label with the
   largest area among its triangles; a face with zero coverage weight → `none` (it gets no residual anyway). Faces that
   are not `outer` (mouth bag, sockets) get `none` and take their influence from the neighbouring field (§5).
3. **Cost [H]:** one lookup per triangle after the correspondence; well under the 50 ms of AD-051's group check.

## 5. Influence field (E-9)

- **Per vertex:** the area-weighted mean of the gains of the vertex's labelled faces (unlabelled faces don't vote),
  then 5 smoothing steps over the edge graph (the measured setting, design §6.2, `PROVISIONAL`). A vertex with no
  labelled face takes its value from the smoothing only.
- **Locks:** vertices of locked faces are held at exactly 0 in every smoothing step, so the ramp lies **outside** the
  lock and nothing leaks in (design §6.2's „locked“).
- **Application:** `X = V + strength · f ⊙ (X_dt − V)`, then the eye guard (a scaled lid could otherwise cut the
  eyeball). The global `strength` stays and multiplies.
- **Jaw:** the field scales the residual only. The rigid jaw is still removed before the transfer and goes to the jaw
  control unchanged (AD-051 jaw invariant); a `chin` or `jaw_R/L` gain of 0 keeps the jaw opening and only removes the
  performer's extra chin motion. The jaw opening amount remains O-5, outside this AD.
- **Effective vs painted:** the smoothing widens the band (a painted 0.5 realises ~0.6 at the measured setting), so the
  display „Wirkung“ shows the field `f`, not the gains.
- **Neutral:** `X_dt = V` in Neutral, so the field changes nothing there (tested, ≤ 1e-9 r).

## 6. Interaction (E-10)

1. **Mode switch** in the room's panel: „Zuordnungen“ (Phase 1, unchanged) and „Regionen“. In „Regionen“ the anchors
   and the inset stay visible but take no press; the session's LMB becomes the region brush.
2. **Region brush (B-3):** the Weight Room's footprint and stroke on the shown surface (`CageRays`, radius with the
   Weight Room's resize gesture, head symmetry mirrors the stroke); a stroke assigns every face under the footprint to
   the **active region** (chosen in the list, or Ctrl+LMB on Gollum picks the region under the cursor). One History
   step per stroke. Esc during a stroke cancels it with no step. A stroke with region „keine“ marks faces `none`.
   Painting is allowed in every preview (labels are on faces, not on the posed shape); it is not restricted to
   Neutral as anchors are (A-5), because nothing moves when it is painted on a deformed face. `PROVISIONAL`.
3. **List:** one row per region: colour, name, gain slider, lock, „Korrekturen zurücksetzen“ (drops that region's
   overrides). With „Seiten gekoppelt“ on, R/L rows are shown as one row (`Braue`, `Wange`, …). One History step per
   finished slider drag, per lock toggle, per reset.
4. **Display:** „Regionen“ (flat colours on Gollum and on the inset's canonical face, a palette clearly different from
   the polygroup colours, the panel header says „Zuordnungs-Regionen (nicht Polygruppen)“), „Wirkung“ (the influence
   heatmap: grey 0, blue → red 0 → 1.5), „Aus“. Hover over Gollum shows the region name and its effective value.
5. **Preview:** strength, lock and brush changes recompute the shown preview frame live (one `frame()` call); no
   worker, no badge change.
6. **Undo:** every row of §6 items 2–3 is one `FaceMappingCommand`; „Neu anpassen“ and display changes are 0 steps
   (AD-051 §7 unchanged).
7. **Not built:** a dense-match restriction by region (design §6.1 job 1). Measured no benefit on Head_09 (0 triangle
   mismatches); instead the panel shows a diagnostic count of target triangles whose correspondence label disagrees
   with their lip/lid side (AD-051 §6 target groups). Built only if Head_14 shows mismatches there.

## 7. Undo / Redo

| Action | Steps |
|---|---|
| region brush stroke (press → release) | 1 |
| Esc during a stroke | 0 |
| gain slider drag (press → release), lock on/off, „Seiten gekoppelt“ on/off | 1 each |
| „Korrekturen zurücksetzen“ (one region / all) | 1 |
| mode switch, display switch, „Neu anpassen“ | 0 |

Turning „Seiten gekoppelt“ on when R and L differ sets L to R's values in the same step (`PROVISIONAL`; the panel says
so before the click).

## 8. Profile

`intent.regions` as §4; written with the sidecar exactly as in AD-051 §8; validation as design §7.3 plus: an unknown
region name → the entry is kept verbatim but ignored, status names it; `table_version` newer than the reader → regions
ignored (gain 1, no lock), kept verbatim on save.

## 9. Memory and the anchored solve (E-11)

**Finding (AD-051 §17.5):** one `Derived` holds 103 MB on Head_09 (1879 free rows): `L_ff⁻¹`, a copy of `L_ff`, the
anchored inverse (28 MB each) and `L_fc` stored dense (1879 × 1122, 17 MB). Head_14 estimate 165–195 MB [H] vs the
120 MB budget.

**Proposal:** the anchored system is `L_ff + μ·U Uᵀ` with `U` (free rows × k anchors) holding the barycentric weights
(k = 29 here). Woodbury: `(L_ff + μ U Uᵀ)⁻¹ = L_ff⁻¹ − Z K⁻¹ Zᵀ`, `Z = L_ff⁻¹ U`, `K = I/μ + Uᵀ Z`. Per frame:
`y = L_ff⁻¹ rhs; x = y − Z (K⁻¹ (Uᵀ y))`. `L_fc` has 302 non-zeros and is stored as index/value arrays. Keep only
`L_ff⁻¹`, `Z`, `K⁻¹`.

**Measured [M]** (`Head_09` object 9, container; probe kept out of the repo, the numbers are reproduced by the tests
below):

| | today | Woodbury |
|---|---|---|
| dense blocks held | 101.6 MB (4 blocks) | ~28 MB (`L_ff⁻¹`) + 0.4 MB (`Z`) |
| quick tier, solve part | 0.157 s (one dense inverse) | **0.003 s** |
| Stretched / Compressed residual vs today | — | max \|Δ\| **1.0·10⁻¹³ / 8.8·10⁻¹⁴ r** |
| per frame | one 1879² mat-vec | the same + a 1879 × 29 product (≪ 1 ms) |

Head_14 [H]: ~2400 free rows → `L_ff⁻¹` ≈ 46 MB, within 120 MB. The spike equivalence (≤ 1e-9 r) stays the gate. The
quick tier's *meaning* is unchanged (fit and correspondence kept); only its cost drops.

## 10. Performance budgets

| Operation | Budget | Basis |
|---|---|---|
| strength / lock change → preview updated | ≤ 0.3 s on the reference PC | [M] field 0.04 ms + one frame 35–39 ms container |
| brush stroke move (pick + footprint + overlay) | 60 Hz on Head_14 | [H] the Weight Room's work |
| region proposal after a full build | ≤ 50 ms | [H] one lookup per triangle |
| memory of the derived data | ≤ 120 MB on Head_14 | [M] ~28 MB on Head_09 (§9); [H] ~46 MB on Head_14 |
| quick tier after an anchor release | ≤ 1.5 s (unchanged) | [M] 0.17–0.20 s today, solve part −0.15 s with §9 |

## 11. Failure behaviour

| Situation | Behaviour |
|---|---|
| region table asset missing or hash differs | „Regionen“ mode refused with a status line; Phase-1 mode works |
| no full build yet (first open still computing) | „Regionen“ shows overrides only; proposal appears when the build lands |
| overridden FaceId dead at load | re-attached by `rest_centroid`, counted in the status (§4) |
| profile names an unknown region | kept verbatim, ignored, status names it (§8) |
| all regions locked | the residual is 0, the preview equals Neutral; no error |

## 12. Tests

- **Region table:** every canonical triangle labelled; L/R mirror-consistent; lip/lid labels agree with
  `face_retarget.groups`; asset hash checked.
- **Proposal on Head_09:** every `outer` face with coverage > 0 gets a label; the lip/lid labels of target faces agree
  with the Phase-1 target groups except within a corner band (count reported); deterministic.
- **Field:** all gains 1 → `f ≡ 1` and the residual equals Phase 1 bit for bit; Neutral identity ≤ 1e-9 r with any
  gains; a locked region has `f = 0` exactly on its vertices and no vertex outside the lock band changes; border jump
  p95 ≤ interior p95 at gain 0.5 (design §6.2 criterion); eye clearance 0 at 150 % on the lids (guard after the field).
- **Jaw:** with `chin = jaw = 0` the jaw fraction and the posed jaw bone are equal to `chin = jaw = 1`.
- **Woodbury (§9):** spike equivalence ≤ 1e-9 r on Compressed / Stretched; full vs quick with the same anchors equal to
  ≤ 1e-12 r; `Derived` arrays ≤ 35 MB on Head_09 (measured with `nbytes`).
- **Value and History:** brush stroke = 1 step, Esc = 0, slider drag = 1, lock = 1, reset = 1; link on/off keeps L = R;
  Undo / Redo identical; `inputs_sha256` unchanged by gains, locks and overrides; „Neu anpassen“ keeps every override.
- **Topology:** a knife cut through an overridden face → both children overridden (journal inheritance); a dead FaceId
  in a loaded profile → re-attached to the nearest live face.
- **Profile:** round trip; Phase-1 file without `regions` → gain 1, no lock; unknown region kept verbatim; newer
  `table_version` ignored and kept.
- **No scene write / polygroups:** `Mesh.face_regions` byte-equal before / after a region session; scene dict equal.
- **Manual on Manu's PC:** Praxistest §14, memory row of §10 (Task-Manager), the brush at 60 Hz on Head_14.

## 13. Decisions required from Manu

| # | Question | Recommendation |
|---|---|---|
| **B-1** (Priority) | Phase 2 = proposed regions + per-region strength + locks + boundary brush; the free influence brush stays Phase 3. Or the free influence brush now instead? | **Regions now.** They work with no painting at all, answer O-3 directly, and the Phase-3 brush later edits the same influence field. |
| **B-2** (Product truth) | Strength range 0–150 % (above 100 % exaggerates), L/R linked by default (switchable)? | **Yes.** |
| **B-3** (Product truth) | Correct boundaries with a face brush (Weight Room footprint) or with Mirai's normal face selection inside the room plus „Zur Region“? | **Brush.** One tool family with Phase 3; the room's session keeps the mouse, no hand-over to the selection system. |
| **B-4** (Priority) | Custom source points on MediaPipe's surface (concept C) now or later? | **Later**, when a Praxistest shows a missing source point. The nearest of the 468 landmarks is ≤ ~0.4 cm (≤ 0.17 r) away [M, design §5.0]. |

**Manu, 2026-12-21: „Wie empfohlen“** — B-1 regions now (brush Phase 3), B-2 0–150 % with L/R linked by default, B-3 brush, B-4 C later.

Not asked (engineering, `PROVISIONAL`): the label list and colours, smoothing steps, „override wins over proposal“
(the Phase-1 auto/artist rule), Woodbury (§9), the diagnostic instead of a dense restriction, painting allowed in every
preview, the link behaviour on switch-on.

## 14. Praxistest für Manu (Deutsch, ca. 30 Minuten, nach dem Bau)

1. Head_14 öffnen, „Gesicht zuordnen…“, Modus „Regionen“: Passt die vorgeschlagene Einteilung grob (Brauen, Lider,
   Lippen, Wangen)? Wo liegt eine Grenze deutlich falsch?
2. Stretched wählen. Brauen auf 0 %, dann 150 %: Siehst du den Unterschied sofort, ohne „Neu anpassen“?
3. Wangen auf 50 %: Gibt es eine sichtbare Kante am Rand der Wange? Ansicht „Wirkung“: Zeigt das Wärmebild, wo es
   wirkt?
4. Oberlid R sperren: Bewegt es sich gar nicht mehr? Sickert Bewegung hinein?
5. Mit gekoppelten Seiten Braue R ändern: geht L mit? Kopplung aus, nur R ändern.
6. Mit dem Pinsel eine falsche Grenze korrigieren. Strg+Z: ist der Strich weg? Dann „Neu anpassen“: Bleibt deine
   Korrektur?
7. Kinn auf 0 %: Öffnet der Kiefer trotzdem wie vorher?
8. Speichern, neu laden: Sind Stärken, Sperren und Korrekturen wieder da? Deine ZBrush-Polygruppen unverändert?
9. Task-Manager, während der Raum offen ist: Wie viel Speicher braucht Mirai mehr als vorher (Stufe 1: geschätzt
   165–195 MB, jetzt erwartet ~50 MB)?
10. **Rest aus AD-051 §14** (Stufe 1), soweit noch nicht gemacht: Punkte 2–7 und 9–12.

Urteil je Punkt: passt / passt nicht (mit einem Satz).

## 15. Scope, not in scope, Definition of Done

**In scope:** §2–§12, after B-1…B-4. **Not in scope:** the free influence brush (Phase 3), custom source points C
(with B-4 = later), the dense-match restriction (diagnostic only), region modes *rig* and *follow* (design §6.1; lids
via lid controls are O-4, Phase 4), the jaw opening mapping (O-5), takes as a scrubbable source, baking, any change to
`src/core`, `Mesh.face_regions`, the scene format, new key bindings.
**Definition of Done:** §12 green (targeted + `tests/` once), Manu's Praxistest §14 recorded, the §10 reference-PC rows
measured by his run, AD-051 §17 / this AD's status section and the `docs/ATELIER.md` line updated.

## 16. Stop points

Beyond the standard Haltepunkte: stop and report if the Woodbury form misses the spike equivalence (≤ 1e-9 r); if the
region table cannot be made L/R-consistent from MediaPipe's published sets without hand-picking more than ~10 % of the
triangles; if a gain field needs a change to the transfer itself (then the in-solve variant is its own decision).

## 17. Implementation status (Phase 2 built 2026-12-21)

Built on branch `claude/project-thread-y0jwhx` (on top of `claude/project-thread-mumg1q` @ `4be3d58`, which holds
Phase 1 + this AD). No PR (house rule). Everything below is engineering, `PROVISIONAL` where it is a choice; nothing is
Artist-validated yet.

### 17.1 What exists

- **Memory fix (§9, E-11), first:** `face_retarget/transfer.py` keeps only `L_ff⁻¹`; the anchored solve is
  `AnchoredSolve` (`Linv`, `U`, `Z`, `K⁻¹`; `y = L⁻¹ rhs − Z K⁻¹ Uᵀ (L⁻¹ rhs)`); `L_fc` is a `SparseBlock`
  (index/value arrays); the dense `L_ff` copy is gone. The quick tier shares `Linv` with the last full build.
- **Region table (§4.1):** `face_retarget/regions.py` builds a label per canonical triangle (21 regions: forehead,
  brow, upper / lower lid, eye surround, nose, nostril, cheek, upper / lower lip, mouth corner, chin, jaw; sided ones
  R/L). Seeds only from MediaPipe's published connection sets (lips, eyes, eyebrows, face oval, nose; Apache-2.0) and
  the Phase-1 named landmarks; grown over the canonical mesh by distance with a per-region reach (`REACH`), a second
  unlimited pass for pockets, the midline unsided, a triangle majority vote; the result is exactly mirror-symmetric.
  **Zero hand-picked triangles** (stop point §16 not hit). Vendored as `data/mediapipe_canonical_regions.npz` with a
  SHA-256 check (a missing or changed table refuses the „Regionen“ mode, Phase 1 keeps working); `data/NOTICE` updated.
- **Proposal and field (§4.1, §5):** `label_target` = area-weighted vote of each target face's triangles through
  `corr.t_tri`, only on outer-surface faces; `influence` = per-vertex area-weighted gains, neighbour fill, 5 smoothing
  steps, locked vertices held at 0; `retargeter.frame(…, influence, hold)` applies it after the transfer and before
  the eye guard; `eye_guard(…, hold)` keeps locked vertices at 0 after its own smoothing.
- **Value (§4, §8):** `face_mapping.RegionIntent` (gains ≠ 1 only, locks, `link_sides` default on, overrides with rest
  centroid, table + version; unknown names and a newer table version kept verbatim and ignored); profile key
  `intent.regions` (only written when not default; no schema bump); not part of `inputs_sha256`.
- **Room (§6, §7):** mode switch „Zuordnung / Regionen“; in „Regionen“ the LMB is the region brush (footprint = faces
  whose centroid lies inside the radius and that connect to the hit face; head symmetry mirrors the stroke to the
  partner region), Ctrl+LMB picks the region under the cursor, the Weight Room's radius gesture sizes it; display
  „Regionen / Wirkung / Aus“ through the Weight Room's shading sink (`GLSoftShadingOverlay.set_heat`); the inset
  colours each landmark by its region. Panel: region list (colour, name, strength slider 0–150 %, lock), „Seiten
  gekoppelt“, „keine“ (the brush clears), „Korrekturen zurücksetzen“, the mismatch count, unknown names.
  `controllers/face_map_regions.py` holds the heat, footprint and the two override-following paths.
- **Topology:** overrides follow every topology edit through `Application._hidden_inherit` (the journal hook all
  topology edits already run, `mirai.regions.candidate_parents`); a dead FaceId at open is re-attached to the live face
  nearest its rest centroid and counted in the status.

### 17.2 Deviations from this AD (all `PROVISIONAL`, engineering)

1. **Brush footprint on face centroids**, not the Weight Room's vertex footprint: a face is in when its centroid is
   within the radius and it is connected to the hit face. Same feel (sphere + „nur zusammenhängend“), one less mapping
   from vertices to faces.
2. **`REACH` values** (lid 0.3, brow 0.8, eye surround / nose / lips 1.0, nostril 0.6, mouth corner 0.8 of the
   canonical eye span) are tuned by eye on a rendering of the canonical mesh and the Head_09 proposal; Manu's §14
   item 1 decides whether a boundary is wrong — the brush corrects it either way.
3. **Lip test band:** Head_09's closed-lip contact line runs 0.15 r away from the lip middle; 6 `lip_upper` faces lie
   on the lower lip's side there. The test band is the corner area (0.5 r) **and** the contact line (0.15 r).
4. **Field cost** measured ~2 ms (cached face/vertex topology), not the 0.04 ms of the design probe (which had the
   topology precomputed differently); far inside the 0.3 s budget.
5. **Mismatch diagnostic** on Head_09: 40 target triangles whose lip/lid label disagrees with the Phase-1 target
   group (shown in the panel; no automatic action, §6 item 7).
6. A full build after a topology edit re-labels everything; until then the proposal of the other topology is dropped
   (all faces shown as „keine“ except the overrides) — found by the split test, fixed in the room.
7. **Panels beside the room (fix after Manu's Praxistest, 2026-12-21: „Im Face Mapping Raum sind andere Panels
   gesperrt“):** the lid sliders (Bone panel) now move while the room is open, like beside the Weight Room, not during
   an anchor drag or region stroke; closing the room puts them back to the values at opening (the room's view rule).
   The camera view („Kamera“ panel) can be entered and left in the room. The jaw slider stays locked with a reason (the
   preview sets the jaw per expression). Morph weights and the gaze were already free. Test
   `test_the_lid_sliders_and_the_camera_view_work_beside_the_room`.
8. **Proposer midline band (fix after Manu's Praxistest, 2026-12-21: „Rechnung fehlgeschlagen (ValueError: attempt
   to get argmax of an empty sequence)“ after he reshaped the lips in the default state):** the rule markers took the
   lip line and the profile only from vertices exactly on x = 0 (± 1e-4 of the head's diagonal); reshaped lips left
   none there. The rules now retry with a wider band (1e-3, 3e-3, 1e-2 of the diagonal); a symmetric head stays at the
   first band (spike equivalence green). A rule that still finds nothing names itself („Vorschlag: Regel … findet
   keinen Kandidaten“). Test `test_reshaped_lips_off_the_midline_still_get_a_proposal`.

### 17.3 Measured [M] (container, 4 cores, Head_09 3001 V / 3008 faces)

| Operation | Measured | Budget (§10, reference PC) |
|---|---|---|
| memory of the derived data | **30.4 MB** (was 103 MB; quick result shares `Linv`) | ≤ 120 MB on Head_14 [RP open] |
| quick tier, solve | 3.7 ms (was 0.157 s) | ≤ 1.5 s |
| Woodbury vs dense residual | 0.0 / ≤ 1e-12 r (tests); spike equivalence green | ≤ 1e-9 r |
| region proposal after a full build | 36–42 ms (incl. the mismatch count) | ≤ 50 ms |
| strength change → shown (field + preview frame + display) | 68–98 ms through `Application` (field ~2 ms, frame ~30 ms) | ≤ 0.3 s [RP open] |
| brush dab (pick + footprint + colours) | median 1.6 ms, p95 2.2 ms; press (footprint build) 17 ms | 60 Hz on Head_14 [RP open] |
| proposal coverage | 1416 of 3008 faces labelled (the rest lies outside MediaPipe's face or off the outer surface) | — |
| border jump (cheek 50 %) | p95 0.102 border vs 0.173 interior | border ≤ interior |

### 17.4 Tests (automated)

- **Maths** (`tests/test_face_regions.py`, 16): stored table = built table, mirror consistency, the published sets are
  mesh paths and mirror each other, lip/lid triangles agree with the Phase-1 groups, missing / changed table refused,
  Head_09 proposal covers the outer faces and is deterministic, lip/lid faces agree with the target groups outside the
  band (17.2-3), all gains 1 = bit-for-bit Phase 1, Neutral identity, a lock holds (≤ 1e-9 r) and the far field is
  unchanged, border vs interior, eye guard at 150 % lids, chin/jaw 0 keeps the jaw, derived ≤ 35 MB and the quick
  result shares `Linv`, full vs quick ≤ 1e-12 r, Woodbury = dense solve.
- **Value** (`tests/test_face_mapping.py`, +7 → 22): linked sides, validation, override sort/reset, round trip and the
  Phase-1 default, unknown names kept, newer table version kept, regions not in the inputs hash.
- **Room** (`tests/test_face_map_room.py`, +6 → 21): stroke = 1 step, Esc during a stroke = 0, no Undo mid-stroke,
  Undo / Redo identical, badge stays „vollständig“; slider drag = 1 step (live values shown at once), lock = 1 and the
  locked lids do not move, link off / on (L takes R), reset = 1, seven Undos give the default back; „Neu anpassen“ keeps
  every correction; a split face's two children keep the override, a dead id is re-attached; a region session writes
  no scene text and no polygroups, save → load keeps gains, locks and corrections; panel model and display switch.
- **Window** (`tests/test_gui_face_map_window.py`, +1 → 2): the mode radio, region rows, lock checkbox and region
  pick through the real ImGui path (xvfb).
- **Spike equivalence** (5) green after the Woodbury change. **Whole suite once** (`tests/` in file shards + the GL shard under xvfb, + `experiments/morph_lab/tests`): **9 953 passed, 10 skipped, 0 failed** (non-GL 9 350 + 9 skipped, GL 554 + 1 skipped, morph_lab 49).

### 17.5 Open for Manu (on his PC; not done here)

- the Praxistest §14 with Head_14 (including AD-051 §14 rest, item 10);
- the reference-PC rows: memory while the room is open (Task-Manager, §14 item 9; expected ~50 MB more than without
  the room), a strength change feels immediate, the brush keeps up on Head_14.

