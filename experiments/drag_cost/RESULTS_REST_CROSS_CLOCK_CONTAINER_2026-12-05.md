# C1 with the animation clock: `clock playback` — container (2026-12-05)

**What:** AD-046 §12.4's acceptance row for the C1 surface hold: `--only-rest-cross` of
[`probe_morph_gl.py`](probe_morph_gl.py), now with the SubD state, which surface rebuilt (`by`), and the new row
`clock playback` (the same 0 → 69 → 0 % triangle as jaw keys at frames 1 / 12 / 24, linear, loop, played through the
animation clock `update_viewport(1/24)` with the hold). The rows above it are unchanged and keep calling
`set_jaw_value` directly (no hold): they are the baseline of
[RESULTS_REST_CROSS_REFERENCE_PC_2026-12-05.md](RESULTS_REST_CROSS_REFERENCE_PC_2026-12-05.md).
**Machine:** **[C] container**, llvmpipe software GL — not the reference PC (`docs/architecture/REFERENCE_HARDWARE.md`
§4); only the reference PC decides the bars.
**Command:** `xvfb-run -a python experiments/drag_cost/probe_morph_gl.py --only-rest-cross --reps 5`
**Build:** branch `claude/amazing-wright-f5g7ii` after `2da687f` (stage B) with the stage-C probe change.

## Raw output

```text
Platform: Linux-6.18.44-fc-v1252-x86_64-with-glibc2.39
CPU: Intel(R) Xeon(R) Processor @ 2.30GHz (4 logical cores)
Python: 3.13.18 (CPython)
GL_VERSION: 4.5 (Core Profile) Mesa 25.2.8-0ubuntu0.24.04.5
GL_RENDERER: llvmpipe (LLVM 20.1.2, 256 bits)
Rest-cross probe (animation audit C1, 2026-12-05), 200 posed steps, 5 transitions / playback loops per row; bars 16.7 ms (step), 41.7 ms (24 fps) incl. draw
Gollum_Head_09_rigging_02.mirai   2962 V  jaw control: probe setup: 23 deg, slide 0.012 down / 0.03 forward
Gollum_Head_09_rigging_02.mirai SubD view off level 1; surface stages at rest none
Gollum_Head_09_rigging_02.mirai posed step     n  200  setter p50   0.38  | tick p50    2.33  p95    3.30  max    4.24  | draw p50   9.16  | total p50   11.90  p95   15.26  max   18.50  rebuilt   0  [ok 16.7 ms]
Gollum_Head_09_rigging_02.mirai rest->posed    n    5  setter p50   0.43  | tick p50   38.19  p95   42.60  max   42.60  | draw p50  11.14  | total p50   50.44  p95   54.21  max   54.21  rebuilt   5  [OVER 41.7 ms]  by edit:morph+skin x5
Gollum_Head_09_rigging_02.mirai posed->rest    n    5  setter p50   0.29  | tick p50    2.15  p95    3.03  max    3.03  | draw p50   8.99  | total p50   11.54  p95   12.69  max   12.69  rebuilt   0  [ok 41.7 ms]
Gollum_Head_09_rigging_02.mirai playback       n  120  setter p50   0.37  | tick p50    2.23  p95    3.12  max  235.79  | draw p50   8.56  | total p50   11.18  p95   14.56  max  244.75  rebuilt   5  [ok 41.7 ms]  by edit:morph+skin x5
Gollum_Head_09_rigging_02.mirai clock playback n  119  setter p50   0.00  | tick p50    2.58  p95    3.68  max    4.12  | draw p50   8.56  | total p50   11.21  p95   13.62  max   16.45  rebuilt   0  [ok 41.7 ms]  (first frame: tick 5.77 ms, rebuilt 0)
gollum_87k                  87500 V  jaw control: jaw-like rig, region 15 % (13125 points); probe setup: 23 deg, slide 0.012 down / 0.03 forward
gollum_87k                 SubD view off level 2; surface stages at rest none
gollum_87k                 posed step     n  200  setter p50   0.19  | tick p50   11.98  p95   16.60  max   19.44  | draw p50  23.04  | total p50   34.86  p95   50.49  max   58.31  rebuilt   0  [OVER 16.7 ms]
gollum_87k                 rest->posed    n    5  setter p50   0.22  | tick p50 1236.70  p95 1645.01  max 1645.01  | draw p50  23.00  | total p50 1259.91  p95 1667.82  max 1667.82  rebuilt   5  [OVER 41.7 ms]  by edit:skin x5
gollum_87k                 posed->rest    n    5  setter p50   0.16  | tick p50   29.09  p95   35.82  max   35.82  | draw p50  21.84  | total p50   54.01  p95   57.82  max   57.82  rebuilt   0  [OVER 41.7 ms]
gollum_87k                 playback       n  120  setter p50   0.17  | tick p50   10.87  p95   33.71  max 1397.24  | draw p50  21.00  | total p50   32.04  p95   55.52  max 1422.96  rebuilt   5  [OVER 41.7 ms]  by edit:skin x5
gollum_87k                 clock playback n  119  setter p50   0.00  | tick p50   11.56  p95   26.80  max  429.61  | draw p50  21.27  | total p50   32.93  p95   49.37  max  449.89  rebuilt   0  [OVER 41.7 ms]  (first frame: tick 86.34 ms, rebuilt 0)
```

## Findings

1. **[C] Acceptance met in the container: `clock playback` rebuilt 0** on both assets, across 5 loops with one 0 % crossing
   each, while the same triangle without the hold (`playback`) rebuilt 5 (one per crossing).
2. **[C] Head:** `clock playback` max **16.45 ms** against `playback` max 244.75 ms; p50 / p95 equal to a posed step
   (11.2 / 13.6 ms total).
3. **[C] 87.5k:** max **450 ms** against `playback` max 1,423 ms; p95 49 ms against 56 ms. A re-run of 4 clock loops on
   the same asset (a scratch script, not committed) showed only the first frame above 60 ms (88 ms: the first posed
   step builds the posed terms) and no other outlier, so the 430 ms tick is not tied to the 0 % crossing; it is not
   explained (a garbage collection is a candidate). The posed steps themselves (35 ms p50 / 50 ms p95 here) are over
   41.7 ms on this machine — the software rasteriser draws 21 ms.
4. **Finding 4 of the reference-PC run:** on the committed head the stages at rest are `none` (SubD off) and every
   rebuild is the edit surface under `morph+skin` (the scene has morph targets); on 87.5k under `skin` alone. Manu's head
   (3,001 V, SubD state unknown) may differ: the reference-PC run now prints both.

**Open:** the reference-PC run, `python experiments\drag_cost\probe_morph_gl.py --only-rest-cross --reps 10`.
