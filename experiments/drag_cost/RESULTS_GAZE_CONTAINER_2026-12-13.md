# Gaze probe (AD-048 §7.4) — container, 2026-12-13

**Container numbers, not the reference PC** (`docs/architecture/REFERENCE_HARDWARE.md` §4): Linux, 4 cores, Mesa llvmpipe
(software rasterisation — the `draw` column is llvmpipe's). The 16.7 ms / 41.7 ms bars are the reference PC's to decide.

Command (AD-048 slice 3 build, branch `claude/inspiring-hypatia-mmuamb`):

```text
xvfb-run -a python experiments/drag_cost/probe_morph_gl.py --only-gaze --steps 120 --reps 3
```

Rows: slice 2 (`gaze pad`, `gaze pad entry`, `gaze camera`, `clock gaze`, `gaze weight 87.5k`, `... no hold`) and
slice 3's `clock gaze follow` (the keyed gaze with the left upper lid following 0.5 up / 0.9 down, the pitch keyed
0 / -30 / 20°). Slice 2's note (§22.4) names this file; it was not in that commit, so this run (all rows) is it.

```text
Platform: Linux-6.18.44-fc-v1607-x86_64-with-glibc2.39
CPU: Intel(R) Xeon(R) Processor @ 2.10GHz (4 logical cores)
Python: 3.13.18 (CPython)
GL_VERSION: 4.5 (Core Profile) Mesa 25.2.8-0ubuntu0.24.04.5
GL_RENDERER: llvmpipe (LLVM 20.1.2, 256 bits)
Gaze probe (AD-048 §7.4), 120 steps per row, 3 clock loops; bars 16.7 ms (pad / camera step), 41.7 ms (24 fps) incl. draw; acceptance rebuilt 0
Gollum_Head_09_rigging_02.mirai   2962 V  two gaze correctives on 'Gollum_backup_noscale1 ZBrush'; posed by the pad: True
Gollum_Head_09_rigging_02.mirai gaze pad          n  120  setter p50   0.62  | tick p50    1.54  p95    2.07  max    2.40  | draw p50   8.81  | total p50   11.07  p95   12.44  max   14.68  rebuilt   0  [ok 16.7 ms]
Gollum_Head_09_rigging_02.mirai gaze pad entry    n  120  setter p50   0.62  | tick p50    1.24  p95    1.76  max    8.71  | draw p50   7.80  | total p50    9.72  p95   12.07  max   18.78  rebuilt   0  [ok 16.7 ms]
Gollum_Head_09_rigging_02.mirai gaze camera       n  120  setter p50   0.00  | tick p50    2.13  p95    3.01  max    3.71  | draw p50   8.99  | total p50   11.24  p95   13.33  max   17.93  rebuilt   0  [ok 16.7 ms]
Gollum_Head_09_rigging_02.mirai clock gaze        n   71  setter p50   0.00  | tick p50    4.11  p95    5.58  max    8.30  | draw p50   9.44  | total p50   13.71  p95   20.79  max   27.96  rebuilt   0  [ok 41.7 ms]
Gollum_Head_09_rigging_02.mirai clock gaze follow n   71  setter p50   0.00  | tick p50    4.00  p95    4.72  max    5.34  | draw p50   9.04  | total p50   13.10  p95   15.12  max   15.40  rebuilt   0  [ok 41.7 ms]
gollum_87k                  87500 V  stand-in gaze source on the probe jaw (no eyes); corrective on 15 %
gollum_87k                 gaze weight 87.5k n  120  setter p50   0.13  | tick p50    7.36  p95   26.96  max   53.02  | draw p50  22.15  | total p50   29.54  p95   50.49  max   77.01  rebuilt   0  [OVER 41.7 ms]
gollum_87k                 ... no hold       n   48  setter p50   0.16  | tick p50    0.15  p95 1098.06  max 1194.99  | draw p50  23.21  | total p50   30.24  p95 1123.78  max 1220.58  rebuilt   4  [OVER 41.7 ms]
```

**Reading:** every gaze row on the Gollum scene `rebuilt 0`; the lid follow adds no measurable tick cost to the clock
(`clock gaze follow` tick p50 4.00 ms vs `clock gaze` 4.11 ms — within noise; the follow is two Rodrigues rotations per
shown pose and the skin stage is lazy per draw). The 87.5k stand-in keeps `rebuilt 0` with the §7.3 hold and rebuilds at
every 0 % crossing without it (≈ 1.1 s each), as in slice 2.
