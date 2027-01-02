# AD-046 — Animation data in the Core: keys on control values in `Scene.animation`

**Status:** **ACCEPTED (2026-12-05)** — Manu: „E1–E5 wie empfohlen“ (§10). **Built 2026-12-05: the Core part (§8,
format 20) and the Jaw Open end-to-end (§12)** — implementation note [§13](#13-implementation-note--jaw-open-end-to-end-built-2026-12-05);
**Praxistest passed** (Manu 2026-12-05: „Jaw Open passt“); **reference PC measured** (2026-12-05, `clock playback` rebuilt 0 on
both assets, head 24 ms p95 — [results](../../experiments/drag_cost/RESULTS_REST_CROSS_CLOCK_REFERENCE_PC_2026-12-05.md));
open: a smaller cost at 0 % on 87.5k (p95 80 ms, §13.1). **Lids, gaze and morph ordered (Manu 2026-12-05: „Lider, Blick
und Morph in neuer Session bauen“)** — handoff [§14](#14-handoff--lids-gaze-and-morph-weights-ordered-2026-12-05). **Built 2026-12-05:
lids, gaze and morph weights as kinds** (no Core change, format stays 20) — implementation note
[§15](#15-implementation-note--lids-gaze-and-morph-weights-built-2026-12-05); open: Manu's Praxistest and the reference-PC
run of the new probe rows.
*Before:* nothing built; the Core part was to be built together with the Jaw Open end-to-end in a fresh session. **Jaw Open ordered (Manu 2026-12-05: „Jaw Open in
neuer Session bauen“)** — handoff §12, a fresh session. **C1 measured on the reference PC (2026-12-05):** a
jaw step through 0 % rebuilds the skin surfaces — ≈ 3.9 s per crossing at 87.5k, ≈ 115–125 ms on the Gollum head
([results](../../experiments/drag_cost/RESULTS_REST_CROSS_REFERENCE_PC_2026-12-05.md)); per Manu's decision 11 this
justifies surface retention scoped to playback and scrubbing (app side, §7; built with the Jaw Open stage).
*Before (2026-12-05):* PROPOSED, docs only, „No Core change until Manu has reviewed and approved this AD.“ It was written after the animation architecture audit of 2026-12-05 (chat), which Manu reviewed the same day:
„The audit is very useful and the overall architecture is approved in principle.“ Manu decided D1–D12 (§0) and asked for
this AD as step 2 of 4: „Prepare AD-046 for review. No Core implementation yet.“
**Mode (M5):** Architecture Gate (Type C). This is a Core change under [CORE_V1_FREEZE](CORE_V1_FREEZE.md) §7.
**Baseline:** branch `claude/amazing-wright-f5g7ii` @ `7bb9401` (= `main` @ `356c634` plus the C2 fix). Every code fact
below was read there (file:line).
**References (binding):** [AD-028](AD-028-SKELETON-AND-SKINNING.md) §6 and X-6 (the pose is view state; animation keys
will make control values document data on purpose) · [AD-043](AD-043-LID-CONTROLS.md) §8.1 and
[AD-044](AD-044-JAW-CONTROL.md) §8.3 (key **the slider values**, not bones, in `Scene.animation`) ·
[AD-036](AD-036-EYES-TEETH-AND-LIDS-ON-THE-RIG.md) §5.6 (a gaze keyed in `Scene.animation`) ·
[AD-025](AD-025-TOPOLOGY-PROVENANCE-AND-POINT-LAYERS.md) §19 (morph weights as saved view state) ·
[AD-045](AD-045-CORRECTIVES-SHAPED-IN-THE-POSE.md) §4.3 / §14 (slice 2, ordered, claims **format 20**: see §5.3) ·
[CORE_V1_FREEZE](CORE_V1_FREEZE.md) §7.
**Tags:** **[V]** verified in code at the baseline (file:line) · **[M]** measured (where: named) · **[D]** a number or
rule in a decided document (named) · **[H]** hypothesis or proposal · **[O]** needs Manu's decision. `PROVISIONAL` marks
names and defaults the Artist has not checked.

---

## Kurzfassung für Manu (Deutsch)

- **Was in den Core kommt:** ein kleiner, unveränderlicher Wert `Animation` (Bildrate, Start- und Endbild, Tracks). Ein
  Track ist **ein animierter Reglerwert**, zum Beispiel „Kiefer Öffnen“, mit seinen Keys (Bild, Wert, „Linear“ oder
  „Smooth“). Er liegt in `Scene.animation`, also in dem Platz, den das Format seit V1 dafür freihält und heute als `null`
  schreibt.
- **Was nicht in den Core kommt:** das Auswerten, das Abspielen, das aktuelle Bild, die Turntable und die Liste, welche
  Regler animierbar sind. Das alles bleibt in der App. Der Core speichert, prüft, macht Undo-fähig und benennt Objekte beim
  Laden neu. Mehr tut er nicht.
- **Dateiformat:** Die neue Version wird nur geschrieben, wenn es wirklich Keys gibt. Szenen ohne Animation bleiben Byte
  für Byte, wie sie sind. Ein älterer Build lehnt eine Datei mit Animation ab, statt sie beim Speichern still zu verlieren.
  **Achtung:** AD-045 Slice 2 (Morph-Driver, bestellt, noch nicht gebaut) hat die Nummer 20 schon vergeben. Wer zuerst
  gebaut wird, bekommt die 20, der andere die 21 (§5.3).
- **Tote Tracks bleiben** (D7): Gehört ein Track zu einem gelöschten Knochen, Ziel oder Objekt, bleibt er mit seinen Keys
  erhalten, wird nicht ausgewertet und in der Oberfläche markiert.
- **Undo:** Jede Key-Änderung ist genau ein Undo-Schritt. Bildwechsel, Abspielen und Scrubben sind nie Undo-Schritte.
- **Entschieden (§10, Manu 2026-12-05: „E1–E5 wie empfohlen“):** E1 Formatnummer (wer zuerst gebaut wird, bekommt die
  20), E2 `loop` in der Datei, E3 tote Objekt-Bezüge als „Objekt fehlt“, E4 Keys außerhalb des Bildbereichs bleiben,
  E5 Core-Bau freigegeben.

---

## 0. Inputs: Manu's decisions of 2026-12-05 and what this AD does with them

| # | Decision (Manu, 2026-12-05; quoted where short) | In this AD |
|---|---|---|
| D1 | „Animation belongs in `Scene.animation`, not in view state.“ v20 „only when actual animation data is present. Existing scenes without animation must remain unchanged.“ „Do not modify the Core until AD-046 has been reviewed and approved.“ | §3–§5; the build waits for E5 |
| D2 | No Auto-Key; a manual drag changes the current value only; the next frame change re-evaluates; the diamond explicitly creates or updates a key; playback pauses when the user starts editing an animated slider; removing the last track leaves the current value as a plain manual value; keyed, animated-not-keyed and manually modified must be visually distinct | App (§7); the Core only stores keys |
| D3 | Linear and „Smooth“ (zero-tangent cubic Hermite / smoothstep): „Please call the second mode "Smooth" rather than Bezier.“ | `Key.interp` ∈ {`linear`, `smooth`} (§3.2) |
| D4 | Integer percentages first; revisit after reference-PC measurements; no widening without a measured reason and a separate proposal | `Key.value` is a float in the file, so the format does not cap quality later; the app rounds as today (§3.2) |
| D5 | Turntable: the view-side counter-rotation is a candidate only; it shares the clock and stays a separate presentation feature | Not in the Core (§7) |
| D6 | Modelling at posed frames stays refused | App; no Core effect |
| D7 | „Keep dead tracks and mark them visibly.“ Skip them in evaluation; never delete silently | §3.4, §4.3 |
| D8 | Real-time playback with frame skipping; deterministic direct evaluation; **24 FPS** default, configurable; animation does not loop by default; the turntable loops | `fps` default 24, `loop` default false (§3.1, E2). **Amended 2026-12-28 ([AD-053 §5.8](AD-053-PERFORMANCE-CAPTURE-PERFORMER-CHARACTER-SETS.md#58-video-and-timeline-sync-slice-3--a-contract-change-so-52), slice 3, DEVCHAT-001 SO-5.2):** while a capture layer's take is the loaded face mesh and video and „Synchron mit Video“ is on, the video's shown frame drives the timeline ([AD-047 §17](AD-047-VIDEO-REFERENCE-BACKDROP.md#17-addendum--video-and-timeline-in-sync-ad-053-58-2026-12-28)); otherwise the own clock as before |
| D9 | No new key bindings | App |
| D10 | C2 fixed separately | Done in `7bb9401` (§1, F-8) |
| D11 | C1 measured before any surface hold | App / probe; no Core effect |
| D12 | Playback refused while a morph editing view is open | App |

The milestone that comes first is **Jaw Open → keys → scrub → play → save / reload**. The Core part of this AD is the
smallest piece that milestone needs. Gaze, lids, morph weights and the turntable need nothing more from the Core, except
that morph tracks use the `object` field (§3.3).

---

## 1. Facts (verified at the baseline)

| # | Fact | Evidence |
|---|---|---|
| F-1 | `Scene.animation` is a reserved, untyped slot, always `None` today | [V] `src/core/scene.py:9`, `:811` |
| F-2 | It is written verbatim as `"animation": scene.animation` and read back without any check or version gate | [V] `src/core/serialization.py:245`, `:282` |
| F-3 | The writer picks the **lowest version that holds the content**, as an if / elif cascade; the reader accepts a fixed version list and refuses everything else; a known key below its version is refused (`"jaw_controls" erst ab Version 19`) | [V] `serialization.py:196-236`, `:253-279` |
| F-4 | Loading a file gives **every object a new ObjectId**; `replace_scene` remaps parents and mirror pairs and carries `rig`, `morph_targets` and `animation` unchanged. BoneIds and LayerIds keep their values | [V] `src/mirai/scene_objects.py:125-167` |
| F-5 | A new scene clears the slot | [V] `scene_objects.py:113` |
| F-6 | Non-mesh Undo swaps two frozen values (`RigCommand`), pushed with a selection-history record and followed by `after_history` hooks | [V] `src/mirai/controllers/skeleton.py:190-203`, `:1050-1058`; `src/mirai/application.py:6107-6171`, `:6955-6979` |
| F-7 | The animatable values are view state with GUI-independent setters: jaw `set_jaw_value` (int % 0…100), lids `set_lid_value` (int % −100…100), morph `provider.set_weight` (int % −100…200, by ObjectId + LayerId), gaze `set_eye_gaze_angles` (degrees) | [V] `application.py:3454`, `:3393`, `:3181`; `src/mirai/morph_targets.py:673` |
| F-8 | `MorphController.document_scene()` rebuilt the scene through `Scene.from_objects`, which takes objects only, so a save with a target's editing view open wrote `"rig": null` (reproduced; fixed in `7bb9401`, `tests/test_morph_view_save.py`). The same path would have dropped `animation` | [M] container, 2026-12-05; [V] `src/mirai/controllers/morph.py:214-232` |
| F-9 | The only other `Scene.from_objects` call in the app exports one object to the morph bridge, which is not a document save | [V] `src/morph_bridge.py:75` |
| F-10 | `IdAllocator` never reuses an id within a session; only a load renumbers objects | [V] `src/core/scene.py:813-847` (`IdAllocator(ObjectId, start=object_id_counter)`), F-4 |
| F-11 | AD-045 slice 2 (ordered 2026-12-04, not built, no `DRIVER_FORMAT_VERSION` in `src/` or on `origin/main`) claims **format 20** for `PointLayerInfo.driver` | [V] AD-045 `:161`, `:196`, `:354`; `git grep` at the baseline |

---

## 2. Where the data lives: options

| Option | What | Verdict |
|---|---|---|
| A | **Core value in `Scene.animation`**: typed, validated, version-gated, Undo by value swap | **chosen** (D1) |
| B | The `"view"` section (app layer) | rejected: an older build **drops** unknown view sections silently when it saves (`view_state.py:19-21`), and authored keys need Undo |
| C | A plain dict in `Scene.animation`, typed only in the app | rejected: no validation at load, and no gate, so an older build would pass keys through without evaluating or checking them, which is the silent-loss risk the format policy exists to prevent (F-3) |
| D | Keys on bones (pose channels) | rejected by AD-043 §8.1 / AD-044 §8.3: keys go on values, so that a recapture of „offen“ updates every keyed opening |

---

## 3. The record (`core/animation.py`, `PROVISIONAL` names)

### 3.1 `Animation`

```text
Animation(fps: float = 24.0, start: int = 1, end: int = 48, loop: bool = False, tracks: tuple[Track, ...] = ())
```

- Frozen dataclass, hashable, equal by value, the same as `Rig`. A change makes a new value.
- `fps`: finite, `0 < fps <= 240` (`PROVISIONAL`). The default is 24 (D8).
- `start`, `end`: integers with `start <= end`. They define the timeline range (scrub bar, playback). Defaults `1…48` are
  `PROVISIONAL`.
- `loop`: whether animation playback loops. Default false (D8). Whether this belongs to the document or to the view is
  **E2**.
- `tracks`: each `Track.channel` appears at most once. They are stored in the order inserted (that order is the panel's
  order; evaluation order is the app's, §7).
- Methods, all returning new values: `with_key(channel, key)` (insert or replace at `key.frame`, creating the track if
  needed), `without_key(channel, frame)` (a track whose last key goes is removed entirely, so the current value stays a plain
  manual value, per D2), `without_track(channel)`, `with_settings(fps=…, start=…, end=…, loop=…)`, `track(channel) -> Track |
  None`, and `remapped(new_ids)` (§3.4).
- `Animation()` with no tracks is valid. The scene keeps it rather than going back to `None` when the last track goes, so fps
  and range set by the user survive. Writing it still requires the new version (§5.1).

### 3.2 `Track` and `Key`

```text
Track(channel: Channel, keys: tuple[Key, ...])     # keys strictly increasing by frame, at least one
Key(frame: int, value: float, interp: str = "smooth")
```

- `frame`: an integer, not a bool. Frames may lie outside `start…end` (E4): such keys are kept and held, never clipped.
- `value`: a finite float. The Core does not clamp. The ranges belong to the app's kinds (jaw 0…100, lids −100…100, morph
  −100…200, gaze degrees), which clamp and round when applying, exactly as their setters do today (D4). A float in the
  file means a later widening of the value types needs no format change.
- `interp`: `"linear"` or `"smooth"`. It applies to the segment **from this key to the next** (Blender's convention). The
  last key's value is ignored for interpolation but kept, so it is not lost when a later key is added. The default is
  `"smooth"` (`PROVISIONAL`).
- Unknown `interp` strings are invalid, because unlike kinds, an interpolation the build does not know cannot be evaluated
  sensibly.

### 3.3 `Channel`: which control value a track drives

```text
Channel(kind: str, ref: tuple[int | str, ...], object: ObjectId | None = None)
```

- `kind`: a non-empty string. The Core does **not** know what it means; the app's registry does. **Unknown kinds are kept**
  (written back as read), so that a newer build's track survives a load and save in this build as a dead track (D7).
  Planned kinds (app, `PROVISIONAL`): `jaw.open` `(bone_id,)` · `lid` `("blink",)` or `(eye_bone_id, "blink" | "upper" |
  "lower")` · `gaze` `("yaw",)` / `("pitch",)` · `morph` `(layer_id,)` with `object`.
- `ref`: a tuple of ints and non-empty strings, no bools, at most 4 items (`PROVISIONAL`). BoneIds and LayerIds are plain
  ints here: they keep their values across a load (F-4), so they need no remap.
- `object`: an `ObjectId` or `None`. It is the only typed reference, because ObjectIds are renumbered on load (F-4) and
  only the Core's `replace_scene` knows the mapping.
- Identity is the whole triple `(kind, ref, object)`.

### 3.4 Dead references and the ObjectId remap

- The Core never checks a channel against the rig or the objects. A track whose bone, target or object no longer exists
  is simply kept (D7). The app decides liveness when evaluating and when drawing (§7).
- **Within a session** a deleted object's id is never reused (F-10). A morph track whose object was deleted therefore stays
  unambiguous, and Undo of the delete brings the object back under the same id, making the track live again.
- **Across a load** (`replace_scene`): `animation.remapped(new_ids)` maps every `object` through the load's
  `{file id → new id}` map, next to the mirror-pair remap. An `object` **not in the map** (the object was deleted before
  the save) would otherwise point to an arbitrary new id. **Proposal (E3):** it becomes `None` on the channel, and the track
  is kept with a marker `dead_object=True`, so it stays visible as „Objekt fehlt“ with its keys and can never drive the
  wrong object. The file then writes `"object": null, "dead_object": true`.
- No pruning anywhere in the Core: not on bone delete (the rig's `without_bone`), not on target delete, not on Detach.

---

## 4. Validation (raises `ValueError`; a bad value never enters a scene)

1. `fps` finite with `0 < fps <= 240`; `start` and `end` ints (not bools) with `start <= end`; `loop` a bool.
2. Every track has at least one key; frames are ints and strictly increasing; values are finite floats (ints accepted and
   converted); `interp` ∈ {`linear`, `smooth`}.
3. Channels are unique; `kind` is a non-empty string; `ref` holds ints or non-empty strings (no bools, at most 4 items);
   `object` is an `ObjectId`, or `None`; `dead_object` only with `object is None`.
4. On load, a malformed `"animation"` makes the **file invalid** (the scene stays as it was), the same as a malformed
   `"rig"` today (F-3). It is not skipped like a view section, because the keys are the document.
5. The Core does not check ranges, kinds or references against the rig or the objects (§3.3, §3.4).

---

## 5. Serialization

### 5.1 Shape

```json
"animation": {
  "fps": 24, "start": 1, "end": 48, "loop": false,
  "tracks": [
    {"kind": "jaw.open", "ref": [7], "keys": [[1, 0, "smooth"], [12, 70, "smooth"], [24, 0, "linear"]]},
    {"kind": "morph", "ref": [3], "object": 2, "keys": [[1, 0, "linear"], [24, 100, "linear"]]}
  ]
}
```

- `object` is written only when not `None`, and `dead_object` only when true. Values are written as JSON numbers; a
  whole-number float is written as written by `json` (`70.0`), so a round trip is text-identical.
- `"animation": null` stays exactly as today for every scene without animation data.

### 5.2 Version

- A new constant (`ANIMATION_FORMAT_VERSION`) at the **top** of the content cascade: it is written when
  `scene.animation is not None`. A scene without animation keeps today's version and its JSON text **byte-identical** (D1).
- The reader accepts the new version. A non-null `"animation"` in a file **below** it is refused (`"animation" erst ab
  Version N`), following the `jaw_controls` gate. Files with `"animation": null` at any version load as today.
- An older build refuses a file with animation (unknown version) instead of losing the keys on save (F-3 policy).

### 5.3 The number (E1)

AD-045 slice 2 (ordered, not built) claims format 20 for morph drivers (F-11). Two builds cannot both write 20 for
different content. **Proposal (decided, E1; AD-046 was built first, 2026-12-05: animation = 20, AD-045 drivers = 21):**
whichever of the two is built first takes **20** and the other takes **21**; each is
placed in the cascade by its own content, and the reader accepts both once both exist. The ”first unknown version”
assertions (`tests/test_jaw_control_format.py:395-398` and the files AD-043 §17 lists) move up by one with each.

### 5.4 Load path

`scene_from_dict` builds the `Animation` (or `None`), `replace_scene` remaps it (§3.4), `reset_scene` clears it (F-5,
unchanged), `MorphController.document_scene` carries it (F-8, done). The view-side current frame is **not** here: it goes
in `"view"."animation"` (app, defensive, no format change), applied after the scene and the other view sections so that
the scene opens at the saved frame (§7).

---

## 6. Undo

- `AnimationCommand(scene, before: Animation | None, after: Animation | None, description)`: a frozen-value swap, the
  `RigCommand` pattern (F-6). It lives in the app (`src/mirai/`), like `RigCommand`, not in the Core.
- One step each: key insert, replace and delete; track delete; fps, range and loop changes. Pushed with
  `_record_selection_history(before, mesh_step=False)`. The app's `after_history` re-applies the current frame, so after an
  Undo the shown values match the restored curve.
- **Never** in History: frame changes, play, pause, scrubbing, the turntable, and the values the evaluator writes (they are
  view state, AD-028 X-6).
- A bone, target or object delete does not touch the animation (§3.4), so its Undo needs nothing from this AD.

---

## 7. Not in the Core (app; listed so the boundary is explicit)

`src/mirai/animation/` (pure): `evaluate(track, frame)` (binary search; hold before the first key and after the last;
linear; smooth = cubic Hermite with zero tangents, no overshoot) and the kind registry (read, apply through the existing
setter with clamp and round, liveness, label). `src/mirai/controllers/animation.py`: the current frame (view state),
play / pause, real-time frame skipping from the 60 Hz tick (`application.py:8291`), evaluation only on a frame change,
order jaw → lids → morph → gaze, the auto-pause when an animated slider is grabbed (D2), the refusal while a morph
editing view is open (D12). GUI: the timeline bar and the key diamonds (D2's three states plus a „tot“ marker for D7).
The turntable (D5). None of this changes the record above.

---

## 8. Format and process (CORE_V1_FREEZE §7)

1. **Requirement:** authored keys on control values must survive save / load (with ObjectId renumbering), Undo / Redo,
   bone / target / object deletes (as dead tracks), and an older build (refused, not lost). Manu, 2026-12-05 (D1, D7).
2. **Public API?** No. A typed, validated, version-gated document value belongs in the Core's model (§2 B / C).
3. **Documented:** this AD.
4. **Smallest extension:** a new `src/core/animation.py` (`Animation`, `Track`, `Key`, `Channel`, validation, `to_dict` /
   `from_dict`, `remapped`). `src/core/scene.py`: `Scene.animation` becomes a checked property, as `rig` did (AD-028), with
   `None` still the default. `src/core/serialization.py`: the version constant, the cascade line, the reader's version list,
   the gate. App, outside the Core: `replace_scene` calls `remapped`. Nothing else in `src/core/` changes.
5. **Contract tests** (`tests/test_animation_core.py`, `tests/test_animation_format.py`): validation per rule of §4, each
   refusal leaving the input unchanged; round trip text-identical; the version by content (no animation → unchanged
   version and identical text for every existing fixture); `Animation()` with no tracks written at the new version;
   older versions read; `"animation"` below its version refused; unknown kind kept through load and save; the ObjectId
   remap including the dead-object rule; `with_key` / `without_key` semantics (insert, replace, last key removes the
   track); `Scene.animation` type check. The "first unknown version" assertions move up (§5.3).
6. **Then implement**, after Manu's approval (E5), together with the CORE_V1_FREEZE entry and the revision line in the same
   commit.

---

## 9. Risks and guards

| Risk | Guard |
|---|---|
| A save path that rebuilds the scene drops the keys (the C2 class of bug) | F-8 fixed; the contract test saves with a morph editing view open and checks `"animation"` |
| ObjectId renumbering silently retargets a morph track | `remapped` in `replace_scene`; unknown ids become dead, never a guess (§3.4) |
| Format 20 claimed twice (AD-045) | §5.3, E1 |
| Strict load refuses a whole scene for one bad key | Intended (§4.4), the same as the rig; the app never writes invalid values because every edit goes through the validated methods |
| The record grows into an animation framework | Scope fixed by §3; new kinds are app adapters with no Core change; curves beyond linear / smooth are a later, separate AD (D3) |

---

## 10. Entscheidungen (Deutsch)

**Entschieden (Manu, 2026-12-05): „E1–E5 wie empfohlen“.** Also: E1 die Formatnummer bekommt, wer zuerst gebaut wird
(20, der andere 21); E2 `loop` in der Datei; E3 tote Objekt-Bezüge werden beim Laden zu „Objekt fehlt“ mit erhaltenen
Keys; E4 Keys außerhalb von Start…Ende bleiben und werden gehalten; E5 der Core-Bau ist freigegeben (neue Session,
zusammen mit dem Jaw-Open-Durchstich).

- **E1 Formatnummer:** Wer zuerst gebaut wird (Animation oder AD-045-Driver), bekommt die **20**, der andere die **21**.
  *Empfehlung: so.*
- **E2 `loop` in der Datei oder in der Ansicht:** *Empfehlung: in der Datei* (gehört zur Animation wie fps und Bereich; ein
  Undo-Schritt beim Umschalten). Alternative: als Ansichtszustand ohne Undo.
- **E3 Tote Objekt-Bezüge beim Laden:** Ein Morph-Track, dessen Objekt vor dem Speichern gelöscht wurde, verliert beim Laden
  den Objektbezug, bleibt aber als „Objekt fehlt“ mit seinen Keys sichtbar. *Empfehlung: so.* Alternative: den alten Bezug
  roh behalten (Gefahr: er trifft nach dem Laden ein falsches Objekt).
- **E4 Keys außerhalb von Start…Ende:** bleiben erhalten und werden gehalten, nie abgeschnitten. *Empfehlung: so.*
- **E5 Freigabe:** Core-Bau nach dieser AD (in einer neuen Session, zusammen mit dem Jaw-Open-Durchstich), sobald E1–E4
  beantwortet sind.

---

## 11. Not in scope

Evaluation, playback, the timeline UI, the turntable, kinds other than the four named, Bézier or other curves, key
selection or copy / paste, NLA, layers, drivers (AD-045 Part B), float value types (D4), keymap entries (D9).
Layers for performance capture: [AD-053 §5.4](AD-053-PERFORMANCE-CAPTURE-PERFORMER-CHARACTER-SETS.md#54-core-animation-layers-and-sampled-tracks-format-24-so-1) (accepted 2026-12-26, **built 2026-12-28**, format 24, CORE_V1_FREEZE §7.1); `Animation.tracks` keeps its meaning as the base.

---

## 12. Handoff — Jaw Open end-to-end, ordered 2026-12-05

Ordered by Manu 2026-12-05: „Jaw Open in neuer Session bauen“. Size L (a `src/core/` change, the file format, a new app
system, a panel). Baseline: branch `claude/amazing-wright-f5g7ii` @ this handoff commit. **Read first:** §0 (D1–D12),
§3–§8 and §10 here; the C1 results
[`RESULTS_REST_CROSS_REFERENCE_PC_2026-12-05.md`](../../experiments/drag_cost/RESULTS_REST_CROSS_REFERENCE_PC_2026-12-05.md);
[AD-044](AD-044-JAW-CONTROL.md) §4–§5 and §18 (jaw values, posed, `6`); [CORE_V1_FREEZE](CORE_V1_FREEZE.md) §7 / §7.1 (the
AD-044 slice 1 entry is the precedent). **Milestone (Manu):** set Jaw Open → keys → scrub → play → save / reload. Only the
`jaw.open` kind; lids, gaze, morph weights and the turntable come after this works reliably.

### 12.1 Stage A — Core (§8)

- `src/core/animation.py`: `Animation`, `Track`, `Key`, `Channel` per §3–§4 (frozen, validated; `with_key`,
  `without_key`, `without_track`, `with_settings`, `track`, `remapped`, `to_dict` / `from_dict`).
- `src/core/scene.py`: `Scene.animation` becomes a checked property (as `rig`). `src/core/serialization.py`: the version
  (**20** unless AD-045 slice 2 has landed first, then **21** — check `*_FORMAT_VERSION` and `git log` at build time, E1),
  top of the cascade when `scene.animation is not None`, the reader's version list, the gate „animation erst ab Version
  N“; a malformed `"animation"` makes the file invalid (§4).
- `src/mirai/scene_objects.py` `replace_scene`: `loaded.animation.remapped(new_ids)` (an object not in the map → `None`
  plus `dead_object`, E3). `MorphController.document_scene` already carries `animation` (`7bb9401`).
- Contract tests `tests/test_animation_core.py`, `tests/test_animation_format.py` (§8.5); every „first unknown version“
  assertion moves up by one (`grep -rn 'range(2, 20)\|"version"\] = 20' tests`). The CORE_V1_FREEZE §7.1 entry and the
  „Revidiert“ line in the same commit.

### 12.2 Stage B — app, headless

- `src/mirai/animation/curves.py`: `evaluate(track, frame)` — binary search, hold before the first and after the last
  key, linear, „Smooth“ (zero-tangent cubic Hermite, no overshoot); the left key's `interp` rules its segment.
- `src/mirai/animation/channels.py`: a registry with **one** kind, `jaw.open` `(bone_id,)`. Read
  `SkeletonController.jaw_values.get(bone)`; apply `set_jaw_value(bone, round(v), quiet=True)` **only when the value
  changes** (the setter has no same-value return, `controllers/skeleton.py:1664-1679`); live = the rig has a jaw control
  on that bone, else dead (D7: kept, skipped, marked).
- `src/mirai/controllers/animation.py` `AnimationController`: the current frame (view state, int), `playing`, the play
  clock; `set_frame`, `step(±1)`, `play` / `pause`, a tick called from `Application.update_viewport`
  (`application.py:8291`, before `sync_gaze`): frame = `start + floor(elapsed·fps)`, stopping at `end` unless `loop`
  (D8, E2). Evaluate **only on a frame change**, after a key edit and after Undo / Redo; when idle the tick costs one
  bool check.
- Key edits — `key_property(channel)` (insert or replace at the current frame with the current value; default interp
  „Smooth“), `delete_key(channel)`, `set_animation_settings(fps, start, end, loop)` — each one
  `AnimationCommand(scene, before, after)`: the `RigCommand` pattern (`skeleton.py:190-203`, `_push_rig` `:1050-1058`:
  push plus `_record_selection_history(..., mesh_step=False)`), and an `after_history` hook re-applying the current
  frame. Frame changes, play and scrubbing never reach History.
- `key_state(channel)`: `keyed` (a key at this frame, value equal) · `animated` (a track, no key here) · `modified`
  (value differs from the curve here) · `dead` · `none` — D2's three visible states plus D7.
- **D2 auto-pause:** a `set_jaw_value` not issued by the evaluator while playing pauses playback (a flag around the
  evaluator's own calls tells them apart).
- **D12:** `play` is refused while `Application.morph_view_open`, with a status line naming the reason.
- **D6:** unchanged — an animated open jaw is posed; modelling stays refused.
- **C1 surface retention (scoped, decision 11):** a hold flag on `SkinSurfaceProvider` beside `keep_edit_surface`
  (`skinning.py:616`): while held, `shown()` keeps the posed set at rest (an identity skin), so a 0 % crossing costs a
  posed step instead of a rebuild. Held while playing and while the timeline drives the frame (scrub, step, jump);
  released by the first modelling interaction or when no live posing track remains (the exact rule `PROVISIONAL`,
  settled with the probe). `posed()` stays unchanged. **First** extend `--only-rest-cross` to print the SubD state and
  which provider rebuilt (C1 finding 4: Manu's head also rebuilds on posed → rest).
- `"view"."animation"`: `{"frame": n}`, captured in `view_state.capture`, applied as the **last** section of
  `view_state.apply` (after `"jaw"`, `view_state.py:169-196`), then the evaluator applies that frame, so the scene opens
  exactly as saved.
- `Application` API, GUI-free (names `PROVISIONAL`): `animation_frame`, `set_animation_frame`, `step_animation`,
  `play_animation`, `pause_animation`, `animation_playing`, `key_property` / `delete_key` (or `key_jaw_open(bone)`),
  `animation_key_state`, `animation_settings`.

### 12.3 Stage C — panel (AD-030; no keymap entries, D9)

- `src/gui/timeline_model.py` (pure) and `src/gui/timeline_panel.py`: frame field, |◀ ◀ ▶/❚❚ ▶ ▶|, a scrub slider over
  start…end with the jaw's key ticks, FPS (default 24), start / end, a Loop toggle. Registered in `src/gui/imgui_layer.py`
  like the other panels (`:169-198`); its place from `src/gui/zone_layout.py` (`PROVISIONAL`; a strip above the HUD is the
  natural candidate).
- A diamond left of „Öffnen“ in `src/gui/bone_panel.py` `_jaw_slider` (`:437-453`): ◆ keyed · ◇ animated · a highlight
  for modified · a „tot“ marker; click = key (insert / replace); Shift+click or a context entry = delete the key
  (`PROVISIONAL`); German tooltips. Grabbing the slider while playing pauses (through the app, D2).

### 12.4 Tests (AGENTS.md §8a, targeted)

- The contract tests of 12.1. `tests/test_animation_curves.py`: endpoints exact, linear midpoint, Smooth symmetric,
  monotone, zero slope at the keys, hold before / after, a single key constant.
- `tests/test_application_animation.py` on `scenes/Gollum_Head_09_rigging_02.mirai.json` with the probe's jaw setup
  (`probe_morph_gl._probe_jaw_setup`): keys 0 % at frame 1 and 70 % at 24 → `set_animation_frame(f)` from a fresh app
  equals stepping 1 → f and random-order scrubbing (jaw value, shown pose, skinned positions bit-exact); play with a
  synthetic `dt` (frame skipping, no loop, the end holds); auto-pause on a manual drag; refusal with a morph view open;
  one History entry per key edit; Undo / Redo re-applies the frame; save → reload opens at the saved frame with an
  identical surface; after „Entfernen“ of the jaw control the track is kept and skipped (dead); a recapture of „offen“
  changes every keyed frame; crossing 0 % while playing builds no new `RenderMesh` after the first frame.
- `tests/test_gui_timeline_window.py` under `xvfb-run -a`.
- Probe: `--only-rest-cross` gains a `clock playback` row through the animation clock (acceptance: `rebuilt 0` after the
  first frame, max close to a posed step) → Manu's reference-PC run.

### 12.5 Done when

Manu's workflow works in the app: set „Öffnen“ → diamond → another frame → change → diamond → Play → save → reload.
Then: a §13 implementation note (built, measured [C]; open: the reference-PC row and Manu's Praxistest), the index row,
and a German Praxistest for Manu (about 15 minutes).

---

## 13. Implementation note — Jaw Open end-to-end built (2026-12-05)

Built as §12 orders, on `claude/amazing-wright-f5g7ii` (stage A `d331afa`, stage B `2da687f`, stage C and the probe in the
commit of this note). `config/keymap.json` untouched, no keys (D9). Where §12 left a choice open:

- **Stage A — Core** (`src/core/animation.py`, `Scene.animation` checked, `serialization` version **20**; the CORE_V1_FREEZE
  §7.1 entry). AD-045 slice 2 had not landed (no `DRIVER_FORMAT_VERSION`), so animation took 20 (E1); AD-045 carries a
  note that its drivers take 21. `dead_object` lives on `Channel` (it is part of the identity). **Uniqueness:** channels
  are unique except dead-object channels — two morph tracks of two different deleted objects with the same layer id meet
  on one `(kind, ref, None, dead)` after a load, and D7 forbids dropping either; `track()` / `without_track()` take the
  first. A dead channel takes no keys. `without_key` / `without_track` raise on a missing key / track (the app checks
  first). `with_settings` is keyword-only. The nine „first unknown version“ pins moved to 21.
- **Stage B — app** (`src/mirai/animation/curves.py`, `channels.py`; `src/mirai/controllers/animation.py`
  `AnimationController` / `AnimationCommand`; wiring and API in `Application`, names `PROVISIONAL`:
  `animation_frame`, `animation_playing`, `animation_settings`, `set_animation_frame`, `step_animation`,
  `jump_animation`, `play_animation`, `pause_animation`, `toggle_animation_play`, `set_animation_settings`,
  `key_property` / `delete_key` / `animation_key_state` / `animation_key_frames` (any channel), `key_jaw_open` /
  `delete_jaw_open_key` / `jaw_open_key_state`, `animation_tracks`, `delete_animation_track`). The kinds reach the app
  through a small `_AnimationTargets` forwarder (rig, jaw value, the skeleton's setter, morph view open), so the
  controller imports no other controller and `AppServices` gained no member.
  - **Frame:** clamped to start…end (`PROVISIONAL`); a timeline set (scrub, field, step, jump) pauses playback.
  - **Playback:** frame = the frame play started at + ⌊elapsed · fps + 1e-9⌋, stop at `end` (or wrap with `loop`);
    Play at the end restarts at `start`. The tick sits in `update_viewport` before `sync_gaze`.
  - **Key edit:** insert or replace at the current frame with the current integer value; a replaced key keeps its
    interpolation, a new one is „Smooth“; an unchanged key is no History entry. `set_settings` with values equal to the
    current ones (or the defaults while the scene has none) pushes nothing, so a scene without animation never gains an
    empty `Animation` by accident.
  - **Key state:** `modified` wins over `keyed` (a key here whose value the control no longer shows is „modified“).
  - **D2 auto-pause:** `Application.set_jaw_value` (the panel's and the API's path) calls `manual_edit(channel)` first; the
    evaluator calls the skeleton's setter directly with `evaluating` set, so its own sets never pause.
  - **Load:** `reset()` in `init_scene` (stopped, start frame, curves shown), then `"view"."animation"` = `{"frame": n}`
    applied last and evaluated there (a modified, unkeyed value is not restored — D2: a frame change re-evaluates).
  - **C1 surface hold:** `SkinSurfaceProvider.hold` / `set_hold`; while set, `shown()` treats the rig as posed. Taken when
    the timeline drives the frame or Play starts and a live posing track (`jaw.open`) exists; released (`PROVISIONAL`)
    by the first recorded modelling step (`_record_selection_history(mesh_step=True)` while not playing), when no live
    posing track remains (after a key / track delete, Undo, a removed control) and by a new scene. `posed()` and the D6
    refusals are unchanged: at a 0 % frame under the hold modelling is allowed and the hold ends with it.
- **Stage C — panel** (`src/gui/timeline_model.py` pure, `src/gui/timeline_panel.py`; `imgui_layer` chip „Zeit [+]“,
  closed at start): a strip over the full width directly above the HUD (`STRIP_HEIGHT` 40 px); while it is open the two
  zones end above it. Content: `|<` `<` Play/Pause `>` `>|`, „Bild“, the scrub slider over start…end with yellow key
  marks (live tracks only; keys outside the range get no mark, E4), FPS / Start / Ende (committed on Enter / leaving the
  field — one Undo step), Loop, and „tot: n“ with a tooltip listing dead tracks (D7). **The diamond** left of „Öffnen“
  (`bone_panel._jaw_key`, `JawRow.key_state`) is drawn with the draw list (the default font has no ◆): filled yellow =
  keyed, outlined yellow = animated, filled orange = modified, outlined red = dead, outlined grey = none; click = key,
  Shift+click = delete the key at this frame. A dead jaw track has no slider row (its control is gone), so its marker is
  the strip's „tot“.
- **Tests:** `test_animation_core` (44), `test_animation_format` (32), `test_animation_curves` (5),
  `test_application_animation` (16, on the Gollum head with the probe's jaw setup: §12.4's list; the C1 test counts
  0 new surface `RenderMesh` across 2.5 played loops with three 0 % crossings — **5** with the hold switched off, checked
  by hand), `test_gui_timeline_model` (4), `test_gui_timeline_window` (2, `xvfb-run`: Manu's workflow through the strip and
  the diamond, the zones above the strip). `test_interaction_structure` lists `_animation` as a non-modal field.
- **Probe** (`--only-rest-cross`): a second line per asset names the SubD state and the surface stages at rest; each row
  names which surface rebuilt (`by edit:<stages>` / `entry`, C1 finding 4); the new row **`clock playback`** plays the
  triangle as keys (1 / 12 / 24, linear, loop) through the animation clock with the hold. Container [C]
  ([results](../../experiments/drag_cost/RESULTS_REST_CROSS_CLOCK_CONTAINER_2026-12-05.md)): `clock playback` rebuilt 0
  on both assets. **Open:** the reference-PC run (`python experiments\drag_cost\probe_morph_gl.py --only-rest-cross
  --reps 10`) and Manu's Praxistest below.

## Praxistest für Manu: Jaw Open animieren (Deutsch, ca. 15 Minuten)

`python src/main.py`, `scenes/Gollum_Head_09_rigging_02.mirai.json` laden (vorher eine Kopie speichern). Der Kiefer muss
eingerichtet und „offen“ übernommen sein (AD-044-Praxistest; sonst zuerst dort Schritte 1–3).

1. **Zeitleiste öffnen:** oben der Knopf **„Zeit [+]“**. Unten über der Statuszeile erscheint ein Streifen: `|<  <  Play
   >  >|`, „Bild“, der Scrub-Regler, FPS 24, Start 1, Ende 48, Loop. Die Panels links und rechts enden darüber.
2. **Bone-Panel → „Kiefer“ aufklappen.** Links neben „Öffnen“ sitzt ein grauer Rahmen-Diamant (nicht animiert).
3. **Erster Key:** Bild 1, „Öffnen“ auf 0 %, **Diamant klicken** → gelb gefüllt. Im Scrub-Regler erscheint bei 1 eine
   gelbe Marke. `Strg+Z` nimmt den Key zurück, `Strg+Y` setzt ihn wieder.
4. **Zweiter Key:** Bild 24 (Regler ziehen oder „Bild“ eintippen), „Öffnen“ auf 70 % → der Diamant wird **orange** (von
   Hand geändert, noch kein Key). Diamant klicken → gelb gefüllt.
5. **Scrubben:** den Scrub-Regler hin und her ziehen. Der Kiefer öffnet und schließt weich („Smooth“); zwischen den Keys
   ist der Diamant ein gelber Rahmen (animiert). Ist das Scrubben flüssig, auch beim Durchgang durch 0 %?
6. **Abspielen:** `|<`, dann **Play**: 24 Bilder pro Sekunde, am Ende (Bild 48) bleibt es stehen. Loop anhaken und noch
   einmal Play: es läuft im Kreis. Läuft es flüssig, ohne Hänger beim Schließen auf 0 %?
7. **D2:** während es läuft, „Öffnen“ anfassen → das Abspielen pausiert, der Diamant wird orange. Ein Bild weiter
   springt der Wert zurück auf die Kurve.
8. **Key löschen:** auf einem Key-Bild **Shift+Klick** auf den Diamanten → der Key ist weg (ein Undo-Schritt).
9. **Speichern und neu laden:** auf Bild 12 stellen, speichern, die Datei neu laden → sie öffnet auf Bild 12 mit
   demselben Kiefer, die Keys sind da.
10. **Gegenprobe Morph:** ein Morph-Ziel bearbeiten (Tab) und Play drücken → abgelehnt, die Statuszeile sagt warum.
11. **Antwort:** „Jaw Open passt“ oder was stört (Diamant-Farben, Platz der Zeitleiste, Smooth als Standard, Bereich 1–48,
    Scrubben / Abspielen flüssig?). Und bitte den Messlauf: `python experiments\drag_cost\probe_morph_gl.py
    --only-rest-cross --reps 10` (die Ausgabe in den Chat; neu ist die Zeile `clock playback`).

### 13.1 Reference PC and Praxistest (2026-12-05)

Manu: „Jaw Open passt.“ — the milestone (set Öffnen → key → another frame → key → Play → save → reload) is accepted.
Reference PC ([results](../../experiments/drag_cost/RESULTS_REST_CROSS_CLOCK_REFERENCE_PC_2026-12-05.md)):
`clock playback` **rebuilt 0** on both assets. Head: 16.0 / 24.4 / 98 ms (p50 / p95 / max) against 41.7 ms — ok; without
the hold the same loop hitches twice (max 401 ms). Finding 4 of C1 is explained: Manu's head has a morph dialled in, so
each crossing switched the slot between `morph` and `morph+skin`; the hold keeps `morph+skin`. 87.5k: the ≈ 4.2 s freeze
is gone (max 4,229 → 1,046 ms), p50 equals a posed step, but **p95 80 ms**: the frames entering and leaving 0 % cost
≈ 3–4× a posed step (located in the container). **[H]** the skin pose drops identity channels, so the posed-key set
changes at 0 % and the posed-term arrays are rebuilt; **proposal, not built:** while held, keep the posing bone as an
explicit identity entry. One 1,040 ms tick (1 in 239) is unexplained. Next per AD-046 §0: lids, gaze, morph weights as
kinds (no Core change), and the turntable.

---

## 14. Handoff — lids, gaze and morph weights, ordered 2026-12-05

Ordered by Manu 2026-12-05: „Lider, Blick und Morph in neuer Session bauen“ (after „Jaw Open passt“). Size M–L: **no Core
change** (§3.3 already reserves the kinds; the format stays 20), three new app kinds, three diamonds in three panels.
Baseline: branch `claude/amazing-wright-f5g7ii` @ this handoff commit. **Read first:** §0 (D1–D12), §3.3 / §3.4, §7,
§13 and §13.1 here; [AD-043](AD-043-LID-CONTROLS.md) §4.1 / §8.1 (lid slots and values);
[AD-036](AD-036-EYES-TEETH-AND-LIDS-ON-THE-RIG.md) §5.6 (a gaze keyed in `Scene.animation`);
[AD-025](AD-025-TOPOLOGY-PROVENANCE-AND-POINT-LAYERS.md) §19 (morph weights as view state). The code to extend:
`src/mirai/animation/channels.py` (one kind today), `src/mirai/controllers/animation.py`, `_AnimationTargets` in
`src/mirai/application.py`. Not in scope: the 87.5k 0 % cost of §13.1 (a separate go), the turntable (D5), key
selection / copy, curves other than linear / Smooth, keymap entries (D9).

### 14.1 The three kinds (`PROVISIONAL` names; each a class beside `JawOpenKind`)

| Kind | `ref` / `object` | Read / apply (existing setters, clamp + round as they do) | Live (else dead, D7) |
|---|---|---|---|
| `lid` | `("blink",)` = the scene-wide `Blinzeln` (`lid_controls.BLINK`); `(eye_bone_id, "blink" \| "upper" \| "lower")` | `Application.lid_value(slot)` / the skeleton's `set_lid_value(slot, v, quiet=True)` (`skeleton.py:1395`), −100…100, int | `("blink",)`: the rig has any lid control; per eye: a `LidControl` on that eye bone |
| `gaze` | `("yaw",)`, `("pitch",)`, degrees | `eye_gaze_angles()` / `set_eye_gaze_angles(yaw, pitch)` (`application.py:3212`); apply both axes in **one** call after evaluating both tracks (a missing track keeps the current axis); float, no rounding (D4 is about percentages) | the scene has an eye (`gaze_frame()` not None) |
| `morph` | `(layer_id,)` with `object` (an ObjectId) | the morph provider's `weight(oid, lid)` / `set_weight(oid, v, lid)` (`morph_targets.py:660` / `:673`) through the morph controller, −100…200, int — **any object**, not only the edit object (`set_morph_weight` takes the document edit object only) | the object exists and `lid` is one of its `morph_target_ids`; `dead_object` never |

- **Order** (§7): jaw → lids → morph → gaze (`channels.ORDER`).
- **Gaze mode:** keys hold „Ziel“ angles. Keying while the gaze mode is „Ruhe“ is refused with a status line („Blick erst
  aufs Pad setzen“); evaluating a live gaze track sets mode „target“. Whether a gaze key should also store the focus
  distance: no (`PROVISIONAL`; the pad keeps it).
- **Targets forwarder:** extend `_AnimationTargets` (lid value / setter, gaze angles / setter / eye present, morph weight
  per object / setter / target ids) — no new `AppServices` member, no controller imports another.
- **D2 auto-pause:** every manual path of the three controls (`Application.set_lid_value`, `set_eye_gaze*`,
  `set_morph_weight` and the panels' paths) calls `manual_edit(channel)` first, as `set_jaw_value` does; the evaluator
  calls the controllers' setters directly.
- **C1 hold:** `POSING_KINDS` gains `lid` (lid bones are skinned) and `gaze` while it drives eye bones in a pose
  (AD-036 §5.2). Morph weights: **measure first** whether a 0 ↔ non-zero weight rebuilds the morph stage's surface
  (`--only-rest-cross` gains a `clock morph` row through a keyed weight); hold the morph stage only if it does.
- **Load / delete:** morph tracks name objects; `replace_scene` already remaps (§3.4, E3). A target or object deleted in
  the session leaves a dead track; Undo of the delete makes it live again (ids are never reused, F-10).
- **Morph view (D12):** playback is refused already; keying a morph weight with the editing view open keys the base's
  target (the document object), refusing nothing else.

### 14.2 Panel

- **Lids** (`bone_panel._lid_slider`, `bone_model.LidSlider`): a diamond left of each slider — `Blinzeln` and per eye
  `Blinzeln` / `Oberlid` / `Unterlid` — the same `_jaw_key` drawing (generalize it to take a channel and a key state).
- **Gaze** (`eye_panel.draw_gaze`): **one** diamond beside the pad that keys yaw and pitch together (both tracks in one
  `AnimationCommand`, one Undo step); its state is the „weaker“ of the two (modified > animated > keyed). Shift+click
  deletes both keys at this frame.
- **Morph** (`morph_panel`): a diamond left of each target's weight slider (the object = the document object).
- **Timeline:** unchanged; its marks already cover every live track. The „tot“ tooltip lists dead lid / morph tracks
  with their labels („Morph ‚Smile' (Objekt fehlt)“).
- App API (`PROVISIONAL`): `key_property(channel)` / `delete_key(channel)` / `animation_key_state(channel)` already
  exist; add channel helpers (`lid_channel(slot)`, `gaze_channels()`, `morph_channel(oid, lid)`) and `key_gaze()` /
  `delete_gaze_key()` for the two-track diamond.

### 14.3 Tests (AGENTS.md §8a, targeted)

- `tests/test_animation_channels.py` (headless, each kind against a stand-in targets object: read, apply only on a
  change, clamp / round, live / dead, the gaze pair applied in one call).
- `tests/test_application_animation.py` extended on `Gollum_Head_09_rigging_02` (lid controls: set up as
  `test_application_lids` does; eyes; one morph target created): key → scrub → play bit-exact per kind as for the jaw;
  D2 pause per control; gaze keying refused in mode „Ruhe“; a lid control removed / a morph target deleted / its object
  deleted → dead, Undo → live; save → reload incl. a morph track's object remap; all four kinds in one scene evaluate in
  order and stay deterministic under random scrubbing.
- `tests/test_gui_timeline_window.py` (or `test_gui_bone_panel_window.py` / an eye / morph window test) under
  `xvfb-run`: one diamond click per panel.
- Probe: `clock morph` (14.1) and the existing `clock playback` with a keyed `Blinzeln` beside the jaw.

### 14.4 Done when

In the app: Blinzeln, one eye's Oberlid, the gaze pad and one morph weight each keyed at two frames, played and
scrubbed together with the jaw, saved and reloaded. Then a §15 implementation note, the index row, ATELIER R4, and a
German Praxistest for Manu (about 15 minutes).

---

## 15. Implementation note — lids, gaze and morph weights built (2026-12-05)

Built as §14 orders, on `claude/compassionate-einstein-w0772i`. No Core change, format 20 unchanged, `config/keymap.json`
untouched (D9). Where §14 left a choice open, or the build found something:

- **Kinds** (`src/mirai/animation/channels.py`, beside `JawOpenKind`; `ORDER` = jaw → lids → morph → gaze): `LidKind`
  (`lid` `("blink",)` / `(eye, "blink" | "upper" | "lower")`, −100…100, int), `GazeKind` (`gaze` `("yaw",)` /
  `("pitch",)`, degrees, float, a 1e-6° tolerance for „same“ because the pad's target → angles round trip is not
  bit-exact), `MorphKind` (`morph` `(layer_id,)` with `object`, −100…200, int, any object). Each kind now has
  `apply_all(items)`: the evaluator hands it every live track of one frame, so **the gaze's yaw and pitch reach the pad in
  one `set_eye_gaze_angles` call** (an axis without a track keeps its angle, 0 from „Ruhe“), the lids change in one
  `SkeletonController.set_lid_values` (one pose update) and the weights in one mix refresh. Dead labels name what is
  missing („Oberlid L (Lid fehlt)“, „Morph Ziel 3 (Objekt fehlt)“); `channels.label` is the one place the panels read.
- **Targets forwarder** (`_AnimationTargets`): lid value / batch setter, `has_eyes`, `gaze_angles` (the stored target in
  mode „Ziel“, exact — not the last drawn point), `set_gaze_angles`, morph target ids / weight / batch setter / names per
  object. No `AppServices` member, no controller imports another.
- **A key edit re-shows only its own curve.** With several kinds, the jaw stage's „re-evaluate everything after a key“
  wiped other controls' manual (unkeyed) values — a D2 violation that one jaw could not show. Now a key / key delete /
  track delete evaluates only its channels; a settings change only when the frame moved; Undo / Redo still everything.
- **Gaze:** keying in mode „Ruhe“ is refused („Key: Blick erst aufs Pad setzen“); evaluating a live gaze track sets mode
  „Ziel“; the focus distance is not keyed (`PROVISIONAL`). One diamond left of the pad keys both axes
  (`key_channels`, one `AnimationCommand`, one Undo step); its state is the weaker of the two (`joint_key_state`);
  Shift+click deletes both keys at this frame (`delete_keys`, one step).
- **D2 auto-pause** on every manual path: `Application.set_lid_value`, `set_eye_gaze` (and so `set_eye_gaze_angles`, the
  pad), and the morph controller's `set_weight` / solo / „Alle 0 %“ through a `manual_weight` hook (also the N / +/-
  keys and the weight drag, which go through `set_weight`). The evaluator bypasses them or runs with `evaluating` set.
- **C1 hold:** `POSING_KINDS` = jaw, lid, gaze (`GazeKind.posing`: any rig with bones, `PROVISIONAL`). **Morph measured
  first** (`clock morph` / `morph no hold`, [container results](../../experiments/drag_cost/RESULTS_REST_CROSS_KINDS_CONTAINER_2026-12-05.md)):
  without a hold a keyed weight through 0 % rebuilds the mix surface (87.5k: `rebuilt 4`, ≈ 1.3 s each); so the morph
  stage got its own hold — `MorphSurfaceProvider.held` (the objects with a live morph track stay shown at 0 %, like
  `keep_edit_surface`), set by the controller's `hold_morph` with the same take / release rules as the skin hold. With it
  `clock morph` rebuilds 0 (max 29.5 ms on 87.5k). On the Gollum head both rows rebuild 0 because the scene already has
  a weight dialled in (C1 finding 4's cause).
- **Morph view (D12):** the morph panel's diamond keys the document object's (the base's) target; playback stays refused.
- **Panels:** `src/gui/key_diamond.py` (the drawing of `_jaw_key`, generalised); a diamond left of each lid slider
  (`LidSlider.key_state`), left of the gaze pad, and left of each morph weight (`MorphRow.key_state`). The timeline strip
  is unchanged: its marks cover every live track, its „tot“ tooltip lists the new dead labels.
- **App API** (`PROVISIONAL`): `lid_channel(slot)`, `gaze_channels()`, `morph_channel(lid, object_id=None)` (default the
  document object), `key_gaze` / `delete_gaze_key` / `gaze_key_state`; the generic `key_property` / `delete_key` /
  `animation_key_state` take the new channels.
- **Tests:** `test_animation_channels` (7, stand-in targets), `test_application_animation_kinds` (11, Gollum: every kind
  keyed at 1 / 24, stepping = random scrubbing = a fresh app bit-exact incl. the head's surface; apply order and the gaze
  in one call; a key edit leaves other manual values; D2 pause per control; gaze refused at rest; a removed lid control /
  deleted target / deleted object → dead, Undo → live; save → reload remaps the morph object and opens the same picture;
  a keyed weight through 0 % builds no new `RenderMesh`), `test_gui_animation_diamonds_window` (3, `xvfb-run`: one
  diamond click per panel). `test_application_animation`'s unknown-kind test now uses `tail.wag` (gaze is known).
- **AD-045 slice 3 (2026-12-07):** a morph track on a target that follows a lid or the jaw is skipped (the source drives
  it) and its diamond refuses („… - die Quelle keyen“); the C1 hold also holds the morph stage of objects with a live
  driven target while a posing track holds the skin stage (AD-045 §16.1).
- **Probe** (`--only-rest-cross`): `clock blink` (jaw + Blinzeln; head: rebuilt 0, tick p50 2.7 ms) and `clock morph` /
  `morph no hold`. **Open:** the reference-PC run and Manu's Praxistest below. Still open from §13.1: the 87.5k cost at
  0 % and the rare long tick (one 427 ms tick in the container's `clock playback` on 87.5k).

## Praxistest für Manu: Lider, Blick und Morph animieren (Deutsch, ca. 15 Minuten)

`python src/main.py`, `scenes/Gollum_Head_09_rigging_02.mirai.json` laden (vorher eine Kopie speichern). Kiefer wie im
Jaw-Open-Praxistest eingerichtet; ein Lid eingerichtet und „geschlossen“ übernommen (AD-043-Praxistest); ein Morph-Ziel
am Kopf (Morph-Panel „+ Neues Ziel“ oder ein vorhandenes).

1. **Zeitleiste öffnen** („Zeit [+]“), Bild 1. Alle Regler auf 0, Blick: im Auge-Panel einmal aufs Pad in die Mitte
   klicken (Modus „Ziel“).
2. **Diamanten finden:** Bone-Panel → „Lider“: links neben **Blinzeln**, **Oberlid L** usw. je ein grauer Diamant.
   Auge-Panel: ein Diamant **links neben dem Blick-Pad**. Morph-Panel: ein Diamant **links neben jedem Gewichtsregler**.
3. **Keys bei Bild 1:** Blinzeln, Oberlid L, Blick, das Morph-Gewicht und „Öffnen“ je per Diamant keyen → gelb gefüllt.
   Gegenprobe: Blick-Modus „Ruhe“ wählen und den Blick-Diamanten klicken → abgelehnt, die Statuszeile sagt „Blick erst
   aufs Pad setzen“. Danach wieder aufs Pad klicken.
4. **Keys bei Bild 24:** Blinzeln 60 %, Oberlid L −30 %, Blick nach rechts oben ziehen, Morph 80 %, Öffnen 70 % → die
   Diamanten werden **orange**; jeden klicken → gelb. Der Blick-Diamant ist **ein** Undo-Schritt für Seite und Höhe
   (`Strg+Z` nimmt beide zurück, `Strg+Y` setzt sie wieder).
5. **D2-Gegenprobe:** bei Bild 24 Blinzeln auf 10 % stellen (orange), dann nur den Morph-Diamanten klicken → Blinzeln
   bleibt bei 10 % (orange), bis du das Bild wechselst.
6. **Scrubben und Abspielen:** Scrub-Regler hin und her, dann `|<` und Play (Loop an). Lider, Blick, Morph und Kiefer
   laufen zusammen. Flüssig, auch wenn das Morph-Gewicht durch 0 % geht?
7. **D2 beim Abspielen:** während es läuft, einen Lid-Regler, das Blick-Pad oder ein Morph-Gewicht anfassen → Pause.
8. **Tote Spur:** Morph-Ziel löschen → in der Zeitleiste „tot: 1“, der Tooltip nennt „Morph Ziel … (Ziel fehlt)“;
   `Strg+Z` → wieder lebendig.
9. **Speichern und neu laden** auf Bild 12 → gleiches Bild, alle Keys da, Blick im Modus „Ziel“.
10. **Antwort:** „Lider, Blick und Morph passen“ oder was stört (Platz der Diamanten, ein Diamant für den Blick,
    Toleranz, Blick-Modus). Und bitte der Messlauf: `python experiments\drag_cost\probe_morph_gl.py --only-rest-cross
    --reps 10` (neu sind `clock blink`, `clock morph`, `morph no hold`).

## 16. Implementation note — the track list: deleting keys and whole tracks (built 2026-12-29)

Manu, 2026-12-29: „brauche die möglichkeit keyframes zu löschen bzw ganze spuren“. Before: one key per diamond with
Shift+click, only at the current frame; a whole track (`delete_track`) had no button, dead tracks could not be removed
from the UI at all. No Core or format change. Layout, texts and names `PROVISIONAL`; no key binding (D9).

- **UI:** „Spuren [+]“ in the timeline strip opens a list above it (above the video lane if there is one; the zones end
  above it, at most 35 % of the window, then it scrolls). Per layer, topmost first and the base last: name, a lane with
  one mark per key, the key count, „Key löschen“ (the key at the current frame), „Spur löschen“; per layer „Alle
  löschen“; in the header „Alle Keys bei Bild n löschen“. A click on a mark jumps to its frame, Shift+click deletes that
  key (as on the diamond). The lanes widen to keys outside start…end (E4), which the current frame cannot reach.
- **Every layer, not only the diamond's:** a row names its layer and its stored track value (`StoredTrack`), so a delete
  is independent of „Keys hier“ and a stale row hits nothing. Each button is one Undo step (`delete_stored`).
- **Capture curves** (AD-053): a sampled track has no keys but can be deleted whole; „Neu rechnen“ brings it back (a
  region's „stumm“ is the lasting way). A capture layer that loses its last curve is removed: empty it would count as a
  hand layer and take keys. The hand layers stay.
- D2 / D7 hold: the control keeps its current value when its last data goes; a dead track goes only by request.
- Tests: `test_capture_room` (every layer, one step, Undo, stale rows), `test_gui_timeline_model`,
  `test_gui_timeline_window` (`xvfb-run`: the clicks).

### Praxistest für Manu (Deutsch, ca. 5 Minuten)

1. Szene mit Animation laden, Zeitleiste offen, **„Spuren [+]“** klicken → die Liste erscheint über der Zeitleiste.
2. Auf eine gelbe Marke klicken → die Zeitleiste springt dorthin. **Shift+Klick** auf eine Marke → nur dieser Key ist weg.
3. „Alle Keys bei Bild n löschen“ → alle Spuren verlieren ihren Key bei diesem Bild. `Strg+Z` holt sie zusammen zurück.
4. „Spur löschen“ in einer Zeile, danach „Alle löschen“ bei einer Ebene; jeweils `Strg+Z`.
5. Antwort: „Löschen passt“ oder was stört (Platz, Höhe der Liste, fehlt ein Bereich von Bild bis Bild?).

## 17. Implementation note — the playblast (built 2026-12-31)

Manu, 2026-12-31: „Playblast für flüssige Animationsvorschau mit SubD an im Viewport und Lookdev“. Read as (agent's
assumption): the range is drawn once, picture by picture, and played back in real time inside Mirai; no video file was
asked for and none is written. No Core or format change, nothing saved, no Undo step. Layout, texts, names and defaults
`PROVISIONAL`; no key binding (D9).

- **UI:** „Playblast“ in the timeline strip opens the options in the strip's place: start, end, the number of pictures (and
  the smaller size a long range gets), „SubD“ (on: recorded with SubD even if the view has it off, at the level set),
  „Fein“ (off, only in LookDev), „Loop“ (on). The scene stays usable there, so the view can still be set. „Aufnehmen“
  records start…end of what the window shows (Viewport or LookDev), „Abbrechen“ goes back. While it records and plays, its
  bar stands alone: progress and „Abbrechen“, then transport, slider, the same options with „Neu aufnehmen“, „Schließen“.
  Esc cancels / closes. **Changed 2027-01-02** (Manu: „Es würde allerdings mehr Sinn machen, wenn man die vorher
  einstellen kann anstatt erst bei einer neuberechnung“): the button used to record at once.
- **One exclusive session** (`controllers/playblast.py`, owner "playblast") takes every key and pointer event: nothing
  changes the scene under a recording. Pose values set by the timeline pass (`SkeletonController._busy_reason`).
- **One picture per draw**, no frame skipped: the frame is set on the tick, captured by the next `Viewport.render()`
  (`meshes_only`: no wire, selection, gizmo or backdrop photo in the picture). Afterwards the frame, the SubD view, the
  backdrop and the room's quality are as before. Values changed by hand without a key are lost, as after any scrub (D2).
- **LookDev quality** (`LookdevRoom.offline`): the tier Hoch for every picture, since Auto could change the tier in the
  middle; „Fein“ = the room's idle frame with all its samples (AD-040 §15.3 / §15.4), without the idle ceiling's drops.
  Fill and rim are occluded only there (AD-040 §15.17, „Nur in Ruhe“), not in the normal playblast. **Fixed 2026-12-31**
  (Manu: „das rimlight bei verfeinertem Playbast flackert extrem“): when two ticks ran before one draw, the samples of
  the picture before counted as this one's, and the picture was captured without samples, so without the occlusion.
- **Memory:** uncompressed RGB in RAM (`mirai/playblast.py`, 1.5 GB at most), so playback is one texture upload per
  picture whatever the scene costs. A range that does not fit is stored at 1/2, 1/3 or 1/4 size, then refused. At
  1200 × 1920: about 217 pictures at full size, 868 at half.
- **Measured** in the container (software GL, `Gollum_Head_09_rigging_02`, 1024 × 768, per picture): live with SubD 90 ms
  in the Viewport and 141 ms in LookDev; recording 87 / 134 ms, „Fein“ 544 ms; playback 5 ms. Reference PC: open.
- Tests: `test_playblast` (every frame's surface, lids, gaze and weights equal the timeline's), `test_gui_playblast_window`
  (`xvfb-run`: a recorded picture equals a still of that frame).

### Praxistest für Manu (Deutsch, ca. 10 Minuten)

1. Szene mit Animation laden, Zeitleiste offen, Ansicht einstellen, SubD aus. **„Playblast“** in der Zeitleiste klicken →
   die Optionen erscheinen (Start, Ende, SubD, Loop). Einstellen, dann **„Aufnehmen“** → die Bilder werden der Reihe nach gezeichnet, unten läuft der Fortschritt mit Restzeit.
2. Danach läuft die Animation von selbst in einer Schleife, mit glatter SubD-Fläche und ohne Linien. **Läuft sie flüssig?**
3. In der Leiste: Pause, `<` und `>`, den Regler ziehen. **Esc** → die Szene ist wieder da, am selben Bild, SubD wieder aus.
4. LookDev öffnen und wieder „Playblast“, „Aufnehmen“ → dasselbe mit Licht und Haut.
5. „Playblast“ klicken, vor der Aufnahme **„Fein“** anhaken, „Aufnehmen“ → deutlich langsamer, dafür jedes Bild wie LookDev in Ruhe. Lohnt
   sich der Unterschied für dich?
6. Eine lange Aufnahme (mehr als 10 Sekunden) → meldet die Statuszeile eine kleinere Auflösung, ist das Bild noch scharf
   genug?

| Punkt | Urteil |
|---|---|
| Flüssig im Viewport | |
| Flüssig in LookDev | |
| Dauer der Aufnahme erträglich | |
| „Fein“ | |
| Leiste und Knopf | |

## 18. Implementation note — a track's curve and frame ranges (built 2027-01-02)

Manu, 2027-01-02: „Kurvenwerkzeuge angehen“. §16 could delete a key or a whole track, not a range, and showed no values.
No Core or format change, no key; layout, texts and constants `PROVISIONAL`.

- **View:** a click on a track's name opens its curve above the list (`gui/curve_panel.py`): the layer's own values, not
  mixed with other layers; keys as diamonds; for a corrected capture the recording in grey. Wheel zooms around the
  mouse, a click goes to the frame, dragging picks a range (also as numbers). Each pixel column draws its lowest and
  highest value, so a short blink in 2000 frames stays visible.
- **Tools** (`controllers/curve_edit.py`, one Undo step each), on this track or on every track of its layer:
  - keyed track: „Keys im Bereich löschen“; „Glätten“ moves each key in the range halfway to the line between its
    neighbours, the curve's first and last key stay;
  - capture: „Bereich überbrücken“, „Glätten“, „Bearbeitungen verwerfen“ (AD-053 §23.4).
- Not built: moving keys by dragging, tangents, copying a range.
- Tests: `test_curve_edits`, `test_gui_timeline_model`, `test_gui_timeline_window`. Praxistest: AD-053 §14.6, step 6.
