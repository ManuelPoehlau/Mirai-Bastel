# C1 for lids and morph weights: `clock blink` and `clock morph` — container (2026-12-05)

**What:** AD-046 §14.1 / §14.3's measurements: `--only-rest-cross` of [`probe_morph_gl.py`](probe_morph_gl.py) with two
new row groups after `clock playback`:

- `clock blink` — the jaw triangle keys (1 / 12 / 24, linear, loop) plus a keyed `Blinzeln` 0 / 100 / 0 % (the Gollum
  scene's left lid, a probe closure of 27° about the upper lid's X, captured), through the animation clock with the C1
  hold (lids are a posing kind). Only for the scene: the 87.5k fixture has no lid bones.
- `clock morph` / `morph no hold` — a keyed morph weight alone (0 / 60 / 0 %, one new target on the edit object, the other
  tracks removed), with the morph stage's C1 hold (§15) and with the hold switched off. The question of §14.1: does a
  0 ↔ non-zero weight rebuild the morph stage's surface?

**Machine:** **[C] container**, llvmpipe software GL — not the reference PC (`docs/architecture/REFERENCE_HARDWARE.md`
§4); only the reference PC decides the bars.
**Command:** `xvfb-run -a python experiments/drag_cost/probe_morph_gl.py --only-rest-cross --reps 5`
**Build:** branch `claude/compassionate-einstein-w0772i`, the AD-046 §15 commit.

## Result

- **Morph weights rebuild without a hold — yes.** On 87.5k `morph no hold` builds the mix surface new at each entry into
  a non-zero weight (`rebuilt 4`, `by edit:morph`, ≈ 1.3 s each). With the hold `clock morph` builds nothing (`rebuilt
  0`, max 29.5 ms). So §14.1's condition holds and the morph stage got its hold (`MorphSurfaceProvider.held`).
- On the Gollum head both morph rows rebuild 0: the scene already has a morph weight dialled in, so the head's mix is
  always shown (the same cause as C1 finding 4) — the head alone would not have shown the need.
- `clock blink` (jaw + Blinzeln) rebuilds 0 on the head; tick p50 2.7 ms against 2.1 ms for the jaw alone.
- `clock playback` on 87.5k: one 427 ms tick again (§13.1 noted one unexplained 1,040 ms tick on the reference PC);
  unchanged by this slice, still open.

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
Gollum_Head_09_rigging_02.mirai posed step     n  200  setter p50   0.31  | tick p50    1.93  p95    3.03  max   12.67  | draw p50   8.14  | total p50   10.36  p95   15.71  max   63.55  rebuilt   0  [ok 16.7 ms]
Gollum_Head_09_rigging_02.mirai rest->posed    n    5  setter p50   0.30  | tick p50   26.67  p95   34.75  max   34.75  | draw p50   8.40  | total p50   35.35  p95   44.19  max   44.19  rebuilt   5  [OVER 41.7 ms]  by edit:morph+skin x5
Gollum_Head_09_rigging_02.mirai posed->rest    n    5  setter p50   0.26  | tick p50    1.83  p95    3.09  max    3.09  | draw p50   7.89  | total p50    9.95  p95   11.23  max   11.23  rebuilt   0  [ok 41.7 ms]
Gollum_Head_09_rigging_02.mirai playback       n  120  setter p50   0.27  | tick p50    1.75  p95    2.46  max  162.08  | draw p50   7.50  | total p50    9.55  p95   13.29  max  170.39  rebuilt   5  [ok 41.7 ms]  by edit:morph+skin x5
Gollum_Head_09_rigging_02.mirai clock playback n  119  setter p50   0.00  | tick p50    2.08  p95    3.30  max    5.61  | draw p50   7.44  | total p50    9.57  p95   13.54  max   14.26  rebuilt   0  [ok 41.7 ms]  (first frame: tick 4.47 ms, rebuilt 0)
Gollum_Head_09_rigging_02.mirai clock blink    n  119  setter p50   0.00  | tick p50    2.71  p95    4.21  max    5.64  | draw p50   8.64  | total p50   11.41  p95   15.30  max   17.18  rebuilt   0  [ok 41.7 ms]  (first frame: tick 5.24 ms, rebuilt 0)
Gollum_Head_09_rigging_02.mirai clock morph    n  119  setter p50   0.00  | tick p50    0.34  p95    0.43  max    0.60  | draw p50   7.92  | total p50    8.25  p95   10.82  max   11.50  rebuilt   0  [ok 41.7 ms]  (first frame: tick 0.57 ms, rebuilt 0)
Gollum_Head_09_rigging_02.mirai morph no hold  n  119  setter p50   0.00  | tick p50    0.32  p95    0.49  max    0.53  | draw p50   8.08  | total p50    8.43  p95   11.41  max   12.28  rebuilt   0  [ok 41.7 ms]  (first frame: tick 0.46 ms, rebuilt 0)
gollum_87k                  87500 V  jaw control: jaw-like rig, region 15 % (13125 points); probe setup: 23 deg, slide 0.012 down / 0.03 forward
gollum_87k                 SubD view off level 2; surface stages at rest none
gollum_87k                 posed step     n  200  setter p50   0.18  | tick p50   11.06  p95   15.51  max   17.82  | draw p50  21.26  | total p50   32.82  p95   46.51  max   48.08  rebuilt   0  [OVER 16.7 ms]
gollum_87k                 rest->posed    n    5  setter p50   0.22  | tick p50 1193.49  p95 1209.54  max 1209.54  | draw p50  24.33  | total p50 1217.38  p95 1234.07  max 1234.07  rebuilt   5  [OVER 41.7 ms]  by edit:skin x5
gollum_87k                 posed->rest    n    5  setter p50   0.13  | tick p50   27.08  p95   29.36  max   29.36  | draw p50  21.79  | total p50   48.61  p95   51.63  max   51.63  rebuilt   0  [OVER 41.7 ms]
gollum_87k                 playback       n  120  setter p50   0.19  | tick p50   11.78  p95   30.49  max 1391.74  | draw p50  22.07  | total p50   33.97  p95   66.61  max 1413.66  rebuilt   5  [OVER 41.7 ms]  by edit:skin x5
gollum_87k                 clock playback n  119  setter p50   0.00  | tick p50   11.46  p95   29.77  max  426.69  | draw p50  21.00  | total p50   33.50  p95   53.64  max  446.72  rebuilt   0  [OVER 41.7 ms]  (first frame: tick 81.14 ms, rebuilt 0)
gollum_87k                 clock blink    skipped: no Gollum lid bones
gollum_87k                 clock morph    n  119  setter p50   0.00  | tick p50    0.30  p95    0.45  max    0.72  | draw p50  20.26  | total p50   20.56  p95   26.99  max   29.50  rebuilt   0  [ok 41.7 ms]  (first frame: tick 0.89 ms, rebuilt 0)
gollum_87k                 morph no hold  n  119  setter p50   0.00  | tick p50    0.31  p95   35.47  max 1313.95  | draw p50  20.47  | total p50   20.80  p95   62.33  max 1342.94  rebuilt   4  [OVER 41.7 ms]  by edit:morph x4  (first frame: tick 1316.48 ms, rebuilt 1)
```
