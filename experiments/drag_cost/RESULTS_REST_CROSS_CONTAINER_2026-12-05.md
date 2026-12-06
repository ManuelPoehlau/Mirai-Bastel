# C1 baseline: jaw rest ↔ posed transitions — container run (2026-12-05)

**What:** the animation audit's C1 (Manu, 2026-12-05): „Measure the actual current behavior for: Rest → posed. Posed →
rest. Repeated transitions during playback. Gollum's head and a denser test mesh.“ The rows are `--only-rest-cross` in
[`probe_morph_gl.py`](probe_morph_gl.py) (module docstring, `rest cross`).
**Build:** `src/` as at `6bc5444`; the probe as committed in `a731be4` (no `src/` change between them).
**Machine:** **[C] container**, not the reference PC: Xeon @ 2.30 GHz (4 logical cores), Python 3.13.18, Mesa llvmpipe
(software GL). Draw times are software rendering. The reference PC decides (REFERENCE_HARDWARE §4).
**Command:** `xvfb-run -a python experiments/drag_cost/probe_morph_gl.py --only-rest-cross --reps 10` (48 s in total).

## Raw output

```text
Rest-cross probe (animation audit C1, 2026-12-05), 200 posed steps, 10 transitions / playback loops per row; bars 16.7 ms (step), 41.7 ms (24 fps) incl. draw
Gollum_Head_09_rigging_02.mirai   2962 V  jaw control: probe setup: 23 deg, slide 0.012 down / 0.03 forward
Gollum_Head_09_rigging_02.mirai posed step   n  200  setter p50   0.29  | tick p50    1.86  p95    2.62  max    3.31  | draw p50   7.63  | total p50    9.80  p95   13.24  max   19.75  rebuilt   0  [ok 16.7 ms]
Gollum_Head_09_rigging_02.mirai rest->posed  n   10  setter p50   0.36  | tick p50   29.48  p95  158.06  max  158.06  | draw p50   8.83  | total p50   38.66  p95  167.75  max  167.75  rebuilt  10  [OVER 41.7 ms]
Gollum_Head_09_rigging_02.mirai posed->rest  n   10  setter p50   0.24  | tick p50    1.98  p95    3.29  max    3.29  | draw p50   8.15  | total p50   10.24  p95   15.38  max   15.38  rebuilt   0  [ok 41.7 ms]
Gollum_Head_09_rigging_02.mirai playback     n  240  setter p50   0.28  | tick p50    1.91  p95    2.90  max   36.84  | draw p50   7.61  | total p50    9.83  p95   14.95  max   47.21  rebuilt  10  [ok 41.7 ms]
gollum_87k                  87500 V  jaw control: jaw-like rig, region 15 % (13125 points); probe setup: 23 deg, slide 0.012 down / 0.03 forward
gollum_87k                 posed step   n  200  setter p50   0.17  | tick p50   11.01  p95   14.54  max   15.68  | draw p50  20.79  | total p50   31.79  p95   43.34  max   45.51  rebuilt   0  [OVER 16.7 ms]
gollum_87k                 rest->posed  n   10  setter p50   0.16  | tick p50 1042.38  p95 1107.96  max 1107.96  | draw p50  21.31  | total p50 1064.05  p95 1128.74  max 1128.74  rebuilt  10  [OVER 41.7 ms]
gollum_87k                 posed->rest  n   10  setter p50   0.11  | tick p50   24.28  p95   36.30  max   36.30  | draw p50   20.97  | total p50   45.46  p95   67.74  max   67.74  rebuilt   0  [OVER 41.7 ms]
gollum_87k                 playback     n  240  setter p50   0.16  | tick p50   10.49  p95   25.23  max 1156.54  | draw p50   20.51  | total p50   31.24  p95   49.38  max 1178.15  rebuilt  10  [OVER 41.7 ms]
```

The Gollum scene's edit object has 2,962 vertices (the head cage as saved); its jaw control is the probe's setup.

## Findings

1. **[M, C] The rest → posed rebuild still exists in the current build.** Every step from 0 % to a non-zero value built
   new surface `RenderMesh` objects (`rebuilt 10` in 10 transitions, both assets). Every step back to 0 % built none.
   This matches the code path the audit named (`SkinSurfaceProvider.shown()` / `sync`, `src/mirai/skinning.py:636-700`):
   at rest the surfaces are dropped, so the next posed frame builds them again.
2. **[M, C] Cost of one crossing.** 87.5k: **≈ 1.04 s tick p50** (1.06 s with the draw) against 11 ms for a posed step,
   about 95 times as much. Gollum head: ≈ 29 ms p50 (one outlier at 158 ms) against 1.9 ms, about 15 times as much.
3. **[M, C] Playback through 0 % (24-frame triangle, one crossing per loop).** On the head, the crossing frame (max
   47 ms total) is the only frame over 41.7 ms; p95 is 15 ms. On 87.5k, every loop contains a **≈ 1.2 s freeze**
   (max 1,178 ms); the other frames sit at 31 ms p50 / 49 ms p95.
4. **[M, C] Posed → rest is cheap:** on the head it costs the same as a posed step; on 87.5k it costs 24 ms tick p50,
   about twice a posed step.
5. **[H] Reference PC.** AD-032 recorded about 3.1 s for "new surface `RenderMesh`, first pose step" at 87.5k on the Q9550
   (2026-11-13), against roughly 1 s here. The container is usually the faster CPU. So a freeze of about 3 s per crossing on
   the reference PC is plausible. Only the reference-PC run can confirm it.

## What this means for C1 (no decision taken here)

- On a dense mesh, an animation whose keys pass through 0 % (a jaw that closes completely, a blink, any key at rest)
  would freeze once per crossing. Frame skipping cannot hide this, because the freeze happens inside one frame. **[H]** On
  the head-sized cage the crossing costs about one frame budget, so it is visible as a hitch but not a freeze.
- Per Manu's decision 11, a surface-retention mechanism waits for the reference-PC numbers. The container data **support
  one** at least for dense meshes. If it is built, its scope should be animation playback and scrubbing only. One shape
  [H]: while a timeline with posing tracks is active, `SkinSurfaceProvider.shown()` keeps the posed set even at rest, the
  same pattern as `keep_edit_surface`. At rest the kept surface is then an identity skin, costing about one posed step per
  crossing instead of a rebuild.

## For Manu: the reference-PC run (about 1–3 minutes)

```bat
python experiments\drag_cost\probe_morph_gl.py --only-rest-cross --reps 10
```

Please paste the whole output into the chat. The rows that decide are `rest->posed` and `playback` (max) on `gollum_87k`.
