# Second opinion — AD-053 "Performance capture: performer set ↔ character set" (PROPOSED)

> **Reviewer:** planning project "Mirai Bastel" (Claude), 2026-12-25
> **Subject:** `docs/architecture/AD-053-PERFORMANCE-CAPTURE-PERFORMER-CHARACTER-SETS.md` @ `9d5a5a24`
> (branch `claude/project-thread-1m0ely`; `3a01209c` changes only §15 wording)
> **Basis:** the questions as listed in §15. The separate request file did not reach the reviewer.
> **Method:** AD read in full, claims compared with the code; no test suite re-run. `[V]` = checked in code or with a
> small probe, `[R]` = recommendation. Archive verbatim (AGENTS.md §6); the disposition belongs in AD-053 §15.

## Verdict: ACCEPT WITH CHANGES

The foundation holds: two sets with shared names, weights solved on geometry, capture below hand work.
The changes concern what is expensive to correct once a file format or shared contract exists.

| # | Verdict | Blocks |
|---|---|---|
| SO-1 | **change** | slice 3 |
| SO-2 | **change** | slice 4 |
| SO-3 | **change** (position agreed, definition wrong) | slice 5 |
| SO-4 | **change** (no version bump: agreed) | slice 2 |
| SO-5 | **change** ("reused unchanged" does not hold in two places) | slice 1 (5a), slice 3 (5b) |

---

## SO-1 — Core layers and sampled tracks, format 24: CHANGE

**The four sub-questions**

- *Layer record in the Core:* **agree.** Undo swap, version gate and ObjectId remap already live there; a sidecar loses all three.
- *`source` as opaque text:* **agree**, as versioned JSON written by the app. Unreadable text means "origin unknown" and
  never stops evaluation. Record the fps used at import: `set_settings(fps=…)` can change it later, and the samples then
  no longer match the video.
- *`locked`:* **drop it.** Let a layer hold either `tracks` or `samples`, not both. Sampled then means read-only by
  construction, and "unlocked capture layer" cannot occur. Add a padlock when somebody needs one.
- *Rest value as the base:* **agree**; the current value would feed the previous frame back in. State the gaze case:
  evaluating a gaze channel sets mode „Ziel" [V `channels.py`, `GazeKind`], so its rest is 0°/0° in „Ziel", not „Ruhe".

**Required before format 24 is fixed**

1. **The keying formula ignores layer strength.** §5.4 stores `desired − value without this layer`, but evaluation adds
   `W·a`. With 20 below, 60 wanted and W = 0.5 the result is 40 [V probe]. Store `(desired − below) / W`; refuse keying
   when the layer is muted or W = 0.
2. **"Held outside" makes two takes in one scene impossible.** Take B from frame 100 also replaces take A at frame 2,
   because its first value is held backwards at full strength [V probe]. Give the layer an explicit rule outside its
   range (`hold` / `none`). It is one field now and a new format later.
3. **P-7 has no storage.** The hand layer is to be marked „aus früherer Aufnahme", but no field says which take its keys
   were made on. `[R]` The hand layer's `source` records that take's SHA-256. After a different take the layer is shown
   as old, and new keys go into a new hand layer, so old and new keys never mix.
4. **Layers need a stable id.** The active layer, the residual channel and the cache file must name a layer. §5.6 uses
   the layer *name* as a file name, which breaks on renaming, duplicates and characters Windows forbids.
5. **Weights of unbound expressions are lost.** Only names with a Gollum target have a `LayerId` to write to. A target
   added later needs a re-solve from take and profile, which are deliberately outside Git. `[R]` Keep them as samples on
   a non-live channel, e.g. kind `expression`, ref `(name,)`. The Core already keeps unknown kinds (D7) [V]. Binding a
   target later converts them in one step.

**Tests to name in the AD**

- `remapped` covers `samples` **and** `channel_weights`, including two deleted objects meeting on one dead channel.
- Code that reads only `animation.tracks` today: `evaluate` (returns early without base tracks), `live_posing`,
  `live_morph_objects`, `key_state`, `track_rows`, `manual_edit` [V `controllers/animation.py`]. Unchanged, a scene with
  only a capture layer plays nothing and never gets the C1 hold.

---

## SO-2 — Combination drivers, format 25: CHANGE

**Agree:** additive on the same record, one optional second source, product / lowest, no chains, derived overlay after
the layers, fail-closed format.

**Required**

1. **Attach would point the source at the wrong target.** `mesh_assembly.py:284` copies the driver with
   `replace(info, name=name)`. That is right for BoneIds (one scene rig) but not for LayerIds, which are per mesh. In a
   probe a source with id 1 got id 4 on attach, while id 1 there is a different target [V]. Remap `layer` / `layer2`
   after all layers are allocated.
2. **The refresh is missing.** `update_driven` runs after a pose change, a link change, History and load, **not** after a
   morph weight change [V: callers in `application.py`, `controllers/morph.py`]. Kind order is jaw → lid → morph, so
   "smile × jaw" would be computed with the previous frame's smile. Add one refresh at the end of `evaluate` and one
   after a manual weight change. Extend the C1 hold: `driven_objects` is held only while a posing track is live [V].
3. **"No chains" needs both directions.** Refuse a driven target as a source, and also refuse a driver on a target that
   is already a source. A deleted source target is a **dead source**, like a missing bone, not a refused delete.
4. **Shape of the record.** `bone` is mandatory today and `from_dict` accepts exactly four keys [V]; `morph` has no bone.
   `[R]` Instead of six more flat fields, use one nested optional value `second` (kind, bone *or* layer, a, b), with
   `combine` valid only when it exists. Impossible combinations then cannot be written.
5. **Define the source value:** `f = weight / 100`; negative counts as 0, above 100 % as 1.

**Wording:** §5.5 says the gap view shows "exactly" what the linear sum misses. A least-squares solve can spread part of
that miss over other weights. The gap is a hint; the artist's eye finds the corrective.

---

## SO-3 — Residual as the last morph-stage term: CHANGE

**Agree:** last term of the mix, in rest space, before skin; no separate stage; strength as an app kind without its own
format. Its `ref` should carry the layer id.

**Required**

1. **The definition does not measure what it promises.** §5.6 computes R from the *performer* residual, i.e. what
   **Manu's** set fails to explain. The text promises what **Gollum's** set does not carry. If an expression has no
   Gollum target, the performer set still explains it: residual ≈ 0, Gollum does not move, and the gap view stays green
   [V probe]. That contradicts §5.3 ("the gap view shows it").
   `[R]` `R(t) = transfer( x(t) − n − Σ w_k·d_k over **bound** names only )`.
   Do **not** compare with Gollum's sculpted shapes: R would then undo the artist's deliberate changes. The cache inputs
   become take, profile, mapping, topology and the list of bound names, not the target shapes.
2. **R must follow the capture layer.** Mute, layer strength and region weights have to scale R too. Otherwise a muted
   mouth keeps its residual motion. The region case needs a per-vertex mask; name where it comes from.
3. **`.npz` cannot be memory-mapped.** §12.2 budgets for it, but NumPy ignores `mmap_mode` for `.npz` and returns a
   normal array; `.npy` works [V probe, NumPy 2.5.3]. Use `.npy` plus a small JSON.
4. **Surface identity.** `MixSurface.update` and `mix_of` compare only weights [V]. With R, take, frame and strength
   belong to the comparison, or picking accepts a stale surface. Extend the reference `evaluate` as well, and state that
   `bake_mix` leaves R out.
5. **State the cost:** any topology edit makes the cache stale, so the residual is off until a rebuild (§12.2: about
   2.5–5 min per minute of take). Save As does not copy the cache; it is reported as missing.

---

## SO-4 — `character_set` in the facemap sidecar: CHANGE

**Agree:** right home, and **no version bump.** `profile()` writes unknown top-level keys back [V
`face_mapping_files.py`]. The one exception found is a new proposal on a `refused` profile (`raw = None`); that profile
belongs to another head, so this is acceptable.

**Required**

1. **Undo does not cover the block yet.** `FaceMappingCommand` swaps only `document.mapping` [V], and the block sits
   beside `intent`. Either it becomes part of that immutable value or it gets its own command. §5.3 treats this as solved.
2. **Hash protection alone fails in two everyday cases.**
   - A Loop Insert through the mouth adds interpolated offsets to every target there. All of them then count as "formed
     by you", and „Neu vorschlagen" skips them until each is accepted one by one.
   - A proposal Manu likes and leaves unchanged is **not** protected and is overwritten.
   `[R]` Keep the hash for detection and add an explicit „behalten" state. Show "only the topology changed since the
   proposal" separately, with one action for all of them. If the artist may also have edited such a target, say so.
3. **`layer_id` needs a check value.** Scene and sidecar are two files and can be restored separately; the same id can
   then mean another target. Store the target's name beside it, as `object_name` already does for the head. On a
   mismatch show "prüfen" and do not write.
4. **Binding an existing target is not described.** Gollum already has hand-made targets. Slice 2 needs "use this target
   for this expression" (state `artist`, no proposal hash).
5. **AD-051 §8 says the profile never contains performer data.** A hash is harmless, but amend the sentence. Hash the
   shapes, not the file: `meta` holds a change date, so a plain re-save would look like a new profile.

---

## SO-5 — AD-027 pattern reused unchanged: CHANGE

**Agree** for rooms, wiring through `Application`, and one command per finished action. Two places are not "unchanged":

1. **(slice 1) The performer profile is not scene data.** The facemap document is released together with the scene's
   History; the profile is independent of the scene (E-i). `PerformerCommand`s on the scene History would remain after
   the room closes, and Ctrl+Z would then change a profile nobody sees. `[R]` Use a room-local history that ends with the
   room, following the Knife's isolated history (AD-017).
2. **(slice 3) "The video is the master clock" is a contract change.** Today `AnimationController.tick` keeps its own time
   (AD-046 D8), and video and timeline are deliberately separate (AD-047 §15). List it as its own item: who supplies the
   time (forwarded, controllers do not import each other), and what happens on loop, at the end of the range, after
   "video removed", and when the rates differ.

New `AppServices` members each need their reason, as AD-027 requires.

---

## Outside the five questions

- **Privacy, for Manu to decide.** Shapes and takes stay outside Git, but the **weight curves of his performance** are
  saved in the scene, and scenes are tracked (`scenes/`). `.gitignore` calls the repository public. The residual cache
  would sit beside the scene and is not ignored; add a rule for `*.capture/` in any case.
- **Order `[R]`.** Gollum first moves in slice 3, i.e. after the format change. A session-only preview of a take on the
  bound targets in slice 2 (no keys, nothing saved) would show whether the result convinces before format 24 is built.
- **Slice 1** needs none of SO-1 … SO-4. With SO-5 item 1 settled and Manu's decisions made, it can start.
