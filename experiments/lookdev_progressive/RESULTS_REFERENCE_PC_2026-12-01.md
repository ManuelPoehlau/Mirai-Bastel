# Stage-0 probe on the reference PC (Manu, 2026-12-01)

Core 2 Quad Q9550, GeForce 9800 GTX (512 MiB), Windows 10, GL 3.3.0, Python 3.12.10, NVIDIA „Maximale Leistung
bevorzugen“. `Gollum_Head_05`, 1024×768. Three runs:
1. `probe.py` (all rows) at `3a6c6a67de`: E-1, E-2, E-4 complete; E-3 complete at 1024×768, aborted in its
   1920×1080 part (the `rgba16 blend` row: 1.8 s per add, below).
2. `probe.py --rows e1` at `fae72f2bce` (E-1 capped at 60 ticks/s, after run 1 showed vsync does not hold the loop).
3. `probe.py --rows e3 --e3-sizes 1920x1080` at `fae72f2bce` (a 60 s budget per row).

Source: both commits are merges of this branch into `main`; the measured `src/` tree (`a3a4d7e0f4`, working tree
modified) differs from the branch's `src/` (`512f8631e6`) only in `mirai/application.py` (1 line),
`mirai/controllers/brush_mode.py` and `mirai/controllers/services.py` - Brush Mode work, nothing on the LookDev path.
`glGetError` 0 at the end of every run.

Evaluation: [reassessment §14](../../docs/research/LOOKDEV_PROGRESSIVE_RENDERING_GPU_CPU_REASSESSMENT_2026-12-01.md).

## Summary

| Row | Result | Verdict |
|---|---|---|
| E-1 idle load (run 2, 60 Hz) | still LookDev frame: GPU busy 37.8 % framed / 85.6 % close, process CPU 56 % / 47 %; **stored frame: 1.3 % / 1.4 % GPU, 14 % / 13 % CPU**, and the close-up ticks at 58.8 instead of 46.8 /s | Stage 1 justified |
| E-2 copy / composite | copy colour 0.13–0.18 ms, depth 0.14–0.15 ms (blit 0.23–0.27), composite 0.20–0.22 ms GPU; saves 97–99 % of a still tick (6.6–22.6 ms GPU); colour and depth exact (0 units of 2^-24), wire 0/255 on 30–45 k px | GO |
| E-3 accumulator | `GL_RGBA16F`, blend and ping-pong, decode-only and inverse-tone: 0 GL errors in 600 frames at 1024×768 and 1920×1080, display ≤ 1/255; add 0.47–0.49 / 0.89–0.90 ms, composite 0.40 / 0.65 ms. `GL_RGBA16` ping-pong GO. **`GL_RGBA16` + blending: 1.8 s (1024) / 5.1 s (1080) per add, 8–13/255 off** | RGBA16F GO; RGBA16 + blend NO-GO |
| E-4 one sample | wall p50 17.7–30.3 ms in every view and form (single maxima to 58–73 ms); render GPU: camera jitter 4.7–15.8 ms, + jittered map 4.8–5.2 ms, whole key 7.5–18.1 ms (its depth pass 1.9–2.1 ms); overhead 8.1–8.5 ms on the run's `rgba16 blend` accumulator | GO (≤ 50 ms) |
| R-4 | the key frame grows by its depth pass only: bubble +0.03 … +0.12 ms | no idle bubble |
| L-8 | the room's own map rendered 0 times during and after the jittered samples | holds |

## Raw output (as supplied)

### Run 1 - all rows (E-3 1920×1080 aborted)

```
LookDev progressive Stage-0 probe (reassessment 2026-12-01 º10.1), 1024x768, rows e1,e2,e3,e4, 30 rounds after 5
Platform: Windows-10-10.0.19045-SP0
CPU: Intel(R) Core(TM)2 Quad CPU    Q9550  @ 2.83GHz (4 logical cores)
Python: 3.12.10 (CPython)
GL_VERSION: 3.3.0
GL_RENDERER: GeForce 9800 GTX/9800 GTX+/PCIe/SSE2
Source: commit 3a6c6a67de, working tree MODIFIED, src/ tree a3a4d7e0f4
Scene: Gollum_Head_05.mirai.json, edit object 'Gollum_backup_noscale1 ZBrush'; VRAM free 354 of 512 MiB

E-1 the real loop (subd1, 8 s per row after 1 s; window vsync True; no HUD / ImGui)
  E-1 modelling still          framed ticks/s 137.7  interval p50    6.4 p95    9.6 ms  GPU/frame    5.28 ms (1102/1102)  GPU busy  73.0 %  main work  43.3 %  process CPU  77.9 %   (room closed)
  E-1 modelling still          close  ticks/s  81.6  interval p50    8.3 p95   21.3 ms  GPU/frame    9.80 ms (653/653)  GPU busy  81.0 %  main work  28.6 %  process CPU  55.8 %   (room closed)
  entry: open_lookdev 21.6 ms; ticks until the first LookDev frame [0.3, 98.2] ms (the first holds the UV request); programs compiled 5 in 97 ms (behind the status line); first LookDev frame GPU 35.55 ms, wall 55.0 ms
  E-1 lookdev orbit            framed ticks/s  94.2  interval p50    9.8 p95   16.2 ms  GPU/frame    7.19 ms (754/754)  GPU busy  68.7 %  main work  55.1 %  process CPU  89.8 %   (interactive; 9 effects, S9 True, map 1024, cube 64)
  E-1 lookdev still            framed ticks/s 106.7  interval p50    9.1 p95   10.8 ms  GPU/frame    5.07 ms (854/854)  GPU busy  54.2 %  main work  58.4 %  process CPU  97.0 %   (converged; 9 effects, S9 True, map 1024, cube 64)
  E-1 lookdev still maximal    framed ticks/s 105.4  interval p50    9.1 p95   11.5 ms  GPU/frame    5.19 ms (843/843)  GPU busy  54.9 %  main work  60.3 %  process CPU  95.9 %   (converged; 9 effects, S9 True, map 2048, cube 256)
  E-1 lookdev still stored     framed ticks/s 487.9  interval p50    1.9 p95    2.6 ms  GPU/frame    0.22 ms (3903/3903)  GPU busy  10.9 %  main work  53.7 %  process CPU  94.1 %   (converged; 9 effects, S9 True, map 1024, cube 64; rendered 1, composited 4400)
  E-1 lookdev orbit            close  ticks/s  41.6  interval p50   16.8 p95   46.5 ms  GPU/frame   20.95 ms (333/333)  GPU busy  86.5 %  main work  24.2 %  process CPU  43.6 %   (interactive; 9 effects, S9 True, map 1024, cube 64)
  E-1 lookdev still            close  ticks/s  47.2  interval p50   14.6 p95   38.2 ms  GPU/frame   18.23 ms (379/379)  GPU busy  85.9 %  main work  25.5 %  process CPU  45.8 %   (converged; 9 effects, S9 True, map 1024, cube 64)
  E-1 lookdev still maximal    close  ticks/s  47.4  interval p50   13.8 p95   38.0 ms  GPU/frame   18.12 ms (379/379)  GPU busy  85.6 %  main work  24.9 %  process CPU  46.3 %   (converged; 9 effects, S9 True, map 2048, cube 256)
  E-1 lookdev still stored     close  ticks/s 480.0  interval p50    1.9 p95    2.6 ms  GPU/frame    0.25 ms (3840/3840)  GPU busy  11.8 %  main work  51.8 %  process CPU  92.4 %   (converged; 9 effects, S9 True, map 1024, cube 64; rendered 1, composited 4338)

[cage] the head draws 5469 triangles; entry: open_lookdev 2.1 ms; ticks until the first LookDev frame [0.2] ms (the first holds the UV request); programs compiled 0 in 0 ms (none needed); first LookDev frame GPU 21.17 ms, wall 50.7 ms
  E-2 cage  framed frame (meshes, today's still tick)  GPU    6.77 ms   wall   11.36 ms
  E-2 cage  framed copy colour                        GPU    0.16 ms   wall    0.57 ms
  E-2 cage  framed copy depth (copytex)               GPU    0.14 ms   wall    0.49 ms   GL errors in 0 frames   [GO copy <= 1 ms]
  E-2 cage  framed copy depth (blit)                  GPU    0.23 ms   wall    0.53 ms   GL errors in 0 frames
  E-2 cage  framed composite colour + depth           GPU    0.20 ms   wall    0.64 ms   [GO <= 1 ms]
  E-2 cage  framed a still tick, frame -> composite: GPU -6.57 ms (97 %), wall -10.72 ms
  E-2 cage  framed check copytex: colour max diff 0/255 (0 px), depth max diff 0.0 x 2^-24 (23 % of the frame covered), GL error 0x0000
  E-2 cage  framed check blit:    colour max diff 0/255 (0 px), depth max diff 0.0 x 2^-24 (23 % of the frame covered), GL error 0x0000
  E-2 cage  framed check wire:    wire drawn on 31823 px; stored path vs normal: max diff 0/255 on 0 px, GL error 0x0000
  E-4 cage  framed sample cam   render GPU    4.69 ms (max   4.79)  copy+add+composite GPU    8.37 ms  wall   18.22 ms (max   58.4)   [GO wall <= 50 ms]  (rgba16, interactive; 8 effects, S9 False, map 1024, cube 64)
  E-4 cage  framed sample key   render GPU    9.57 ms (max  11.29)  copy+add+composite GPU    8.43 ms  wall   18.92 ms (max   21.6)  depth pass GPU    4.84 ms (30 of 30 samples rendered the jittered map)   [GO wall <= 50 ms]
  E-4 cage  framed R-4: the key frame grows +4.88 ms GPU, its depth pass 4.84 ms -> bubble +0.03 ms
  E-4 cage  framed sample whole render GPU    7.46 ms (max   8.84)  copy+add+composite GPU    8.42 ms  wall   17.70 ms (max   21.6)  depth pass GPU    1.89 ms (the key's direction and size 0 per sample, through the light setter)   [GO wall <= 50 ms]
  E-4 cage  framed L-8: the room's own map rendered 0 times during the key samples, 0 when the room drew again
  E-2 cage  close  frame (meshes, today's still tick)  GPU   17.68 ms   wall   22.42 ms
  E-2 cage  close  copy colour                        GPU    0.13 ms   wall    0.54 ms
  E-2 cage  close  copy depth (copytex)               GPU    0.14 ms   wall    0.48 ms   GL errors in 0 frames   [GO copy <= 1 ms]
  E-2 cage  close  copy depth (blit)                  GPU    0.23 ms   wall    0.53 ms   GL errors in 0 frames
  E-2 cage  close  composite colour + depth           GPU    0.22 ms   wall    0.65 ms   [GO <= 1 ms]
  E-2 cage  close  a still tick, frame -> composite: GPU -17.46 ms (99 %), wall -21.77 ms
  E-2 cage  close  check copytex: colour max diff 0/255 (0 px), depth max diff 0.0 x 2^-24 (80 % of the frame covered), GL error 0x0000
  E-2 cage  close  check blit:    colour max diff 0/255 (0 px), depth max diff 0.0 x 2^-24 (80 % of the frame covered), GL error 0x0000
  E-2 cage  close  check wire:    wire drawn on 45237 px; stored path vs normal: max diff 0/255 on 0 px, GL error 0x0000
  E-4 cage  close  sample cam   render GPU   12.68 ms (max  12.86)  copy+add+composite GPU    8.50 ms  wall   26.42 ms (max   27.3)   [GO wall <= 50 ms]  (rgba16, interactive; 8 effects, S9 False, map 1024, cube 64)
  E-4 cage  close  sample key   render GPU   17.97 ms (max  19.11)  copy+add+composite GPU    8.18 ms  wall   27.20 ms (max   29.0)  depth pass GPU    5.17 ms (30 of 30 samples rendered the jittered map)   [GO wall <= 50 ms]
  E-4 cage  close  R-4: the key frame grows +5.28 ms GPU, its depth pass 5.17 ms -> bubble +0.12 ms
  E-4 cage  close  sample whole render GPU   14.83 ms (max  15.45)  copy+add+composite GPU    8.27 ms  wall   24.75 ms (max   28.2)  depth pass GPU    1.86 ms (the key's direction and size 0 per sample, through the light setter)   [GO wall <= 50 ms]
  E-4 cage  close  L-8: the room's own map rendered 0 times during the key samples, 0 when the room drew again

[subd1] the head draws 22153 triangles; entry: open_lookdev 1.4 ms; ticks until the first LookDev frame [0.2] ms (the first holds the UV request); programs compiled 0 in 0 ms (none needed); first LookDev frame GPU 35.50 ms, wall 38.8 ms
  E-2 subd1 framed frame (meshes, today's still tick)  GPU    9.84 ms   wall   14.55 ms
  E-2 subd1 framed copy colour                        GPU    0.17 ms   wall    0.56 ms
  E-2 subd1 framed copy depth (copytex)               GPU    0.14 ms   wall    0.48 ms   GL errors in 0 frames   [GO copy <= 1 ms]
  E-2 subd1 framed copy depth (blit)                  GPU    0.25 ms   wall    0.54 ms   GL errors in 0 frames
  E-2 subd1 framed composite colour + depth           GPU    0.20 ms   wall    0.64 ms   [GO <= 1 ms]
  E-2 subd1 framed a still tick, frame -> composite: GPU -9.64 ms (98 %), wall -13.91 ms
  E-2 subd1 framed check copytex: colour max diff 0/255 (0 px), depth max diff 0.0 x 2^-24 (23 % of the frame covered), GL error 0x0000
  E-2 subd1 framed check blit:    colour max diff 0/255 (0 px), depth max diff 0.0 x 2^-24 (23 % of the frame covered), GL error 0x0000
  E-2 subd1 framed check wire:    wire drawn on 29955 px; stored path vs normal: max diff 0/255 on 0 px, GL error 0x0000
  E-4 subd1 framed sample cam   render GPU    6.82 ms (max   6.95)  copy+add+composite GPU    8.52 ms  wall   20.64 ms (max   62.1)   [GO wall <= 50 ms]  (rgba16, interactive; 8 effects, S9 False, map 1024, cube 64)
  E-4 subd1 framed sample key   render GPU   11.71 ms (max  12.61)  copy+add+composite GPU    8.18 ms  wall   20.99 ms (max   22.2)  depth pass GPU    4.83 ms (30 of 30 samples rendered the jittered map)   [GO wall <= 50 ms]
  E-4 subd1 framed R-4: the key frame grows +4.88 ms GPU, its depth pass 4.83 ms -> bubble +0.06 ms
  E-4 subd1 framed sample whole render GPU    8.97 ms (max   9.52)  copy+add+composite GPU    8.13 ms  wall   18.91 ms (max   22.7)  depth pass GPU    2.03 ms (the key's direction and size 0 per sample, through the light setter)   [GO wall <= 50 ms]
  E-4 subd1 framed L-8: the room's own map rendered 0 times during the key samples, 0 when the room drew again
  E-2 subd1 close  frame (meshes, today's still tick)  GPU   22.83 ms   wall   28.58 ms
  E-2 subd1 close  copy colour                        GPU    0.18 ms   wall    0.69 ms
  E-2 subd1 close  copy depth (copytex)               GPU    0.15 ms   wall    0.60 ms   GL errors in 0 frames   [GO copy <= 1 ms]
  E-2 subd1 close  copy depth (blit)                  GPU    0.27 ms   wall    0.59 ms   GL errors in 0 frames
  E-2 subd1 close  composite colour + depth           GPU    0.22 ms   wall    0.70 ms   [GO <= 1 ms]
  E-2 subd1 close  a still tick, frame -> composite: GPU -22.62 ms (99 %), wall -27.88 ms
  E-2 subd1 close  check copytex: colour max diff 0/255 (0 px), depth max diff 0.0 x 2^-24 (80 % of the frame covered), GL error 0x0000
  E-2 subd1 close  check blit:    colour max diff 0/255 (0 px), depth max diff 0.0 x 2^-24 (80 % of the frame covered), GL error 0x0000
  E-2 subd1 close  check wire:    wire drawn on 39104 px; stored path vs normal: max diff 0/255 on 0 px, GL error 0x0000
  E-4 subd1 close  sample cam   render GPU   15.79 ms (max  16.07)  copy+add+composite GPU    8.22 ms  wall   29.29 ms (max   31.6)   [GO wall <= 50 ms]  (rgba16, interactive; 8 effects, S9 False, map 1024, cube 64)
  E-4 subd1 close  sample key   render GPU   20.87 ms (max  22.77)  copy+add+composite GPU    8.37 ms  wall   30.26 ms (max   72.6)  depth pass GPU    5.04 ms (30 of 30 samples rendered the jittered map)   [GO wall <= 50 ms]
  E-4 subd1 close  R-4: the key frame grows +5.08 ms GPU, its depth pass 5.04 ms -> bubble +0.05 ms
  E-4 subd1 close  sample whole render GPU   18.08 ms (max  18.64)  copy+add+composite GPU    8.38 ms  wall   28.38 ms (max   30.3)  depth pass GPU    2.05 ms (the key's direction and size 0 per sample, through the light setter)   [GO wall <= 50 ms]
  E-4 subd1 close  L-8: the room's own map rendered 0 times during the key samples, 0 when the room drew again

E-3 accumulator stability: 600 frames of add -> composite -> flip per row, a new mean every 64 frames, offscreen
  E-3 rgba16  blend    post 1024x768: GL errors in 0 of 600 frames; mean of 24: linear max rel err 4.17e-02, display max diff 8/255; add GPU 1822.20 ms, composite GPU    0.45 ms; VRAM free 285 of 512 MiB -> VRAM free 275 of 512 MiB   [NO-GO]
  E-3 rgba16  pingpong post 1024x768: GL errors in 0 of 600 frames; mean of 24: linear max rel err 2.76e-05, display max diff 1/255; add GPU    0.47 ms, composite GPU    0.40 ms; VRAM free 281 of 512 MiB -> VRAM free 269 of 512 MiB   [GO]
  E-3 rgba16f blend    post 1024x768: GL errors in 0 of 600 frames; mean of 24: linear max rel err 8.72e-04, display max diff 1/255; add GPU    0.48 ms, composite GPU    0.40 ms; VRAM free 281 of 512 MiB -> VRAM free 275 of 512 MiB   [GO]
  E-3 rgba16f pingpong post 1024x768: GL errors in 0 of 600 frames; mean of 24: linear max rel err 3.59e-03, display max diff 1/255; add GPU    0.47 ms, composite GPU    0.40 ms; VRAM free 281 of 512 MiB -> VRAM free 269 of 512 MiB   [GO]
  E-3 rgba16f blend    inv  1024x768: GL errors in 0 of 600 frames; mean of 24: linear max rel err 1.41e-03, display max diff 1/255; add GPU    0.49 ms, composite GPU    0.40 ms; VRAM free 281 of 512 MiB -> VRAM free 275 of 512 MiB   [GO]
  E-3 rgba16f pingpong inv  1024x768: GL errors in 0 of 600 frames; mean of 24: linear max rel err 4.05e-03, display max diff 1/255; add GPU    0.48 ms, composite GPU    0.41 ms; VRAM free 281 of 512 MiB -> VRAM free 269 of 512 MiB   [GO]
```

(Aborted by Manu during `rgba16 blend post 1920x1080`, after about 70 minutes in all.)

### Run 2 - E-1 at 60 ticks/s

```
LookDev progressive Stage-0 probe (reassessment 2026-12-01 º10.1), 1024x768, rows e1, 30 rounds after 5
Platform: Windows-10-10.0.19045-SP0
CPU: Intel(R) Core(TM)2 Quad CPU    Q9550  @ 2.83GHz (4 logical cores)
Python: 3.12.10 (CPython)
GL_VERSION: 3.3.0
GL_RENDERER: GeForce 9800 GTX/9800 GTX+/PCIe/SSE2
Source: commit fae72f2bce, working tree MODIFIED, src/ tree a3a4d7e0f4
Scene: Gollum_Head_05.mirai.json, edit object 'Gollum_backup_noscale1 ZBrush'; VRAM free 354 of 512 MiB

E-1 the real loop (subd1, 8 s per row after 1 s; at most 60 ticks/s as the app; window vsync True; no HUD / ImGui)
  E-1 modelling still          framed ticks/s  55.3  interval p50   17.0 p95   17.0 ms  GPU/frame    5.28 ms (442/443)  GPU busy  29.2 %  main work  39.4 %  process CPU  56.3 %   (room closed)
  E-1 modelling still          close  ticks/s  57.2  interval p50   17.0 p95   17.4 ms  GPU/frame    9.82 ms (458/458)  GPU busy  56.7 %  main work  24.6 %  process CPU  43.5 %   (room closed)
  entry: open_lookdev 13.2 ms; ticks until the first LookDev frame [0.2, 87.6] ms (the first holds the UV request); programs compiled 5 in 87 ms (behind the status line); first LookDev frame GPU 33.68 ms, wall 52.0 ms
  E-1 lookdev orbit            framed ticks/s  58.5  interval p50   17.0 p95   17.0 ms  GPU/frame    8.21 ms (469/469)  GPU busy  48.3 %  main work  34.0 %  process CPU  56.7 %   (interactive; 9 effects, S9 True, map 1024, cube 64)
  E-1 lookdev still            framed ticks/s  58.8  interval p50   17.0 p95   17.0 ms  GPU/frame    6.43 ms (471/471)  GPU busy  37.8 %  main work  32.3 %  process CPU  56.2 %   (converged; 9 effects, S9 True, map 1024, cube 64)
  E-1 lookdev still maximal    framed ticks/s  58.7  interval p50   17.0 p95   17.0 ms  GPU/frame    6.54 ms (470/470)  GPU busy  38.7 %  main work  33.1 %  process CPU  53.5 %   (converged; 9 effects, S9 True, map 2048, cube 256)
  E-1 lookdev still stored     framed ticks/s  58.8  interval p50   17.0 p95   17.0 ms  GPU/frame    0.22 ms (471/471)  GPU busy   1.3 %  main work   7.4 %  process CPU  14.4 %   (converged; 9 effects, S9 True, map 1024, cube 64; rendered 1, composited 529)
  E-1 lookdev orbit            close  ticks/s  42.0  interval p50   17.4 p95   41.2 ms  GPU/frame   20.91 ms (336/336)  GPU busy  87.0 %  main work  23.9 %  process CPU  48.2 %   (interactive; 9 effects, S9 True, map 1024, cube 64)
  E-1 lookdev still            close  ticks/s  46.8  interval p50   17.4 p95   29.6 ms  GPU/frame   18.30 ms (375/375)  GPU busy  85.6 %  main work  26.0 %  process CPU  46.6 %   (converged; 9 effects, S9 True, map 1024, cube 64)
  E-1 lookdev still maximal    close  ticks/s  47.2  interval p50   17.4 p95   29.0 ms  GPU/frame   18.17 ms (378/378)  GPU busy  85.6 %  main work  25.9 %  process CPU  43.5 %   (converged; 9 effects, S9 True, map 2048, cube 256)
  E-1 lookdev still stored     close  ticks/s  58.8  interval p50   17.0 p95   17.0 ms  GPU/frame    0.25 ms (471/471)  GPU busy   1.4 %  main work   7.6 %  process CPU  13.3 %   (converged; 9 effects, S9 True, map 1024, cube 64; rendered 1, composited 529)

glGetError at the end: 0x0000; VRAM free 277 of 512 MiB
```

### Run 3 - E-3 at 1920×1080, 60 s per row

```
LookDev progressive Stage-0 probe (reassessment 2026-12-01 º10.1), 1024x768, rows e3, 30 rounds after 5
Platform: Windows-10-10.0.19045-SP0
CPU: Intel(R) Core(TM)2 Quad CPU    Q9550  @ 2.83GHz (4 logical cores)
Python: 3.12.10 (CPython)
GL_VERSION: 3.3.0
GL_RENDERER: GeForce 9800 GTX/9800 GTX+/PCIe/SSE2
Source: commit fae72f2bce, working tree MODIFIED, src/ tree a3a4d7e0f4
Scene: Gollum_Head_05.mirai.json, edit object 'Gollum_backup_noscale1 ZBrush'; VRAM free 354 of 512 MiB

E-3 accumulator stability: 600 frames of add -> composite -> flip per row (at most 60 s per row), a new mean every 64 frames, offscreen
  E-3 rgba16  blend    post 1920x1080: GL errors in 0 of 13 frames - STOPPED after 77 s (budget 60 s): too slow; mean of 13: linear max rel err 7.69e-02, display max diff 13/255; add GPU 5093.89 ms, composite GPU    1.33 ms; VRAM free 338 of 512 MiB -> VRAM free 321 of 512 MiB   [NO-GO]
  E-3 rgba16  pingpong post 1920x1080: GL errors in 0 of 600 frames; mean of 24: linear max rel err 2.76e-05, display max diff 1/255; add GPU    0.89 ms, composite GPU    0.65 ms; VRAM free 337 of 512 MiB -> VRAM free 305 of 512 MiB   [GO]
  E-3 rgba16f blend    post 1920x1080: GL errors in 0 of 600 frames; mean of 24: linear max rel err 8.72e-04, display max diff 1/255; add GPU    0.90 ms, composite GPU    0.65 ms; VRAM free 337 of 512 MiB -> VRAM free 321 of 512 MiB   [GO]
  E-3 rgba16f pingpong post 1920x1080: GL errors in 0 of 600 frames; mean of 24: linear max rel err 3.59e-03, display max diff 1/255; add GPU    0.89 ms, composite GPU    0.65 ms; VRAM free 337 of 512 MiB -> VRAM free 305 of 512 MiB   [GO]
  E-3 rgba16f blend    inv  1920x1080: GL errors in 0 of 600 frames; mean of 24: linear max rel err 1.46e-03, display max diff 1/255; add GPU    0.90 ms, composite GPU    0.65 ms; VRAM free 337 of 512 MiB -> VRAM free 321 of 512 MiB   [GO]
  E-3 rgba16f pingpong inv  1920x1080: GL errors in 0 of 600 frames; mean of 24: linear max rel err 4.06e-03, display max diff 1/255; add GPU    0.90 ms, composite GPU    0.65 ms; VRAM free 337 of 512 MiB -> VRAM free 305 of 512 MiB   [GO]

glGetError at the end: 0x0000; VRAM free 361 of 512 MiB
```
