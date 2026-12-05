# C1 with the animation clock: `clock playback` — reference PC (2026-12-05)

**What:** AD-046 §12.4's acceptance row (`--only-rest-cross` of [`probe_morph_gl.py`](probe_morph_gl.py) with
`clock playback`, the SubD state and `by`). Container run of the same build:
[RESULTS_REST_CROSS_CLOCK_CONTAINER_2026-12-05.md](RESULTS_REST_CROSS_CLOCK_CONTAINER_2026-12-05.md); baseline without the
hold: [RESULTS_REST_CROSS_REFERENCE_PC_2026-12-05.md](RESULTS_REST_CROSS_REFERENCE_PC_2026-12-05.md).
**Machine:** **[RPC] the reference PC**: Core 2 Quad Q9550 @ 2.83 GHz, GeForce 9800 GTX (GL 3.3), Windows 10, Python
3.12.10. Run by Manu on 2026-12-05 and pasted into the chat, together with the Praxistest verdict „Jaw Open passt“.
**Command:** `python experiments\drag_cost\probe_morph_gl.py --only-rest-cross --reps 10`
**Build:** `1037099` (Manu's checkout not recorded; the output has the new rows, so at least that build).

## Raw output

```text
Platform: Windows-10-10.0.19045-SP0
CPU: Intel(R) Core(TM)2 Quad CPU    Q9550  @ 2.83GHz (4 logical cores)
Python: 3.12.10 (CPython)
GL_VERSION: 3.3.0
GL_RENDERER: GeForce 9800 GTX/9800 GTX+/PCIe/SSE2
Rest-cross probe (animation audit C1, 2026-12-05), 200 posed steps, 10 transitions / playback loops per row; bars 16.7 ms (step), 41.7 ms (24 fps) incl. draw
Gollum_Head_09_rigging_02.mirai   3001 V  jaw control: probe setup: 23 deg, slide 0.012 down / 0.03 forward
Gollum_Head_09_rigging_02.mirai SubD view off level 1; surface stages at rest morph
Gollum_Head_09_rigging_02.mirai posed step     n  200  setter p50   0.88  | tick p50    6.22  p95    7.04  max    8.07  | draw p50   8.49  | total p50   15.63  p95   20.27  max   23.74  rebuilt   0  [OVER 16.7 ms]
Gollum_Head_09_rigging_02.mirai rest->posed    n   10  setter p50   0.88  | tick p50  119.23  p95  125.70  max  125.70  | draw p50   9.24  | total p50  129.91  p95  135.96  max  135.96  rebuilt  10  [OVER 41.7 ms]  by edit:morph x10, edit:morph+skin x10
Gollum_Head_09_rigging_02.mirai posed->rest    n   10  setter p50   0.64  | tick p50  122.75  p95  405.55  max  405.55  | draw p50   9.71  | total p50  132.83  p95  415.97  max  415.97  rebuilt  10  [OVER 41.7 ms]
Gollum_Head_09_rigging_02.mirai playback       n  240  setter p50   0.87  | tick p50    6.27  p95  117.37  max  393.40  | draw p50   8.34  | total p50   15.65  p95  127.88  max  401.47  rebuilt  19  [OVER 41.7 ms]  by edit:morph x9, edit:morph+skin x10
Gollum_Head_09_rigging_02.mirai clock playback n  239  setter p50   0.00  | tick p50    7.16  p95   11.85  max   35.66  | draw p50   8.63  | total p50   16.03  p95   24.36  max   98.21  rebuilt   0  [ok 41.7 ms]  (first frame: tick 12.10 ms, rebuilt 0)
gollum_87k                  87500 V  jaw control: jaw-like rig, region 15 % (13125 points); probe setup: 23 deg, slide 0.012 down / 0.03 forward
gollum_87k                 SubD view off level 2; surface stages at rest none
gollum_87k                 posed step     n  200  setter p50   0.21  | tick p50   34.27  p95   39.49  max   93.77  | draw p50   5.18  | total p50   40.15  p95   46.29  max   99.01  rebuilt   0  [OVER 16.7 ms]
gollum_87k                 rest->posed    n   10  setter p50   0.20  | tick p50 4185.71  p95 4253.47  max 4253.47  | draw p50  17.14  | total p50 4203.86  p95 4271.01  max 4271.01  rebuilt  10  [OVER 41.7 ms]  by edit:skin x10
gollum_87k                 posed->rest    n   10  setter p50   0.13  | tick p50  133.98  p95  156.37  max  156.37  | draw p50   3.84  | total p50  137.70  p95  160.38  max  160.38  rebuilt   0  [OVER 41.7 ms]
gollum_87k                 playback       n  240  setter p50   0.21  | tick p50   31.57  p95  132.26  max 4210.10  | draw p50   5.32  | total p50   37.60  p95  135.83  max 4229.36  rebuilt  10  [OVER 41.7 ms]  by edit:skin x10
gollum_87k                 clock playback n  239  setter p50   0.00  | tick p50   30.60  p95   80.02  max 1040.54  | draw p50   5.05  | total p50   36.06  p95   86.71  max 1046.04  rebuilt   0  [OVER 41.7 ms]  (first frame: tick 219.43 ms, rebuilt 0)
```

## Findings

1. **[RPC] Acceptance met: `clock playback` rebuilt 0 on both assets.** The ≈ 4.2 s freeze per 0 % crossing on 87.5k is
   gone (playback max 4,229 ms → clock max 1,046 ms); on the head max 401 ms → 98 ms.
2. **[RPC] Head: inside the 24-fps budget.** `clock playback` 16.0 ms p50 / 24.4 ms p95 / 98 ms max, against the bar of
   41.7 ms [ok]. The rows without the hold hitch twice per loop (`rebuilt 19`).
3. **[RPC] Finding 4 explained.** Manu's head has a morph dialled in: the stages at rest are `morph`, posed `morph+skin`.
   Each crossing therefore switches the surface slot's provider in both directions (`by edit:morph x10, edit:morph+skin
   x10`), which is why posed → rest rebuilt on this machine and not in the container (committed scene, no morph at rest).
   The hold keeps `morph+skin` throughout.
4. **[RPC] 87.5k: the freeze is gone, a smaller cost at 0 % remains.** p50 30.6 ms ≈ a posed step (34.3 ms), but p95
   80 ms and one 1,040 ms tick. **[C] located:** a per-frame re-run in the container (scratch script, 3 loops) shows the
   two frames that enter and leave 0 % costing 26–41 ms against ≈ 10 ms for every other frame; nothing else stands out.
   **[H]** cause: `SkinSurfaceProvider.set_pose` drops identity channels, so at 0 % the set of posed bones changes ({jaw}
   → {} → {jaw}) and the skin's padded posed-term arrays are rebuilt twice per crossing (O3 stage 2: rebuilt „when …
   the set of posed keys change“). Same size as the 134 ms `posed->rest` tick on the reference PC. The 1,040 ms tick is
   not explained (one in 239; the container showed one such outlier too).
5. **[RPC] Steady posed playback on 87.5k is at the budget's edge** (posed step 40 ms p50 / 46 ms p95, 15 % region),
   unchanged by this work.

## Conclusion

C1 is solved for the rebuild (decision 11's question): no surface is rebuilt while the timeline drives the jaw.
**Proposal [H], not built:** while the hold is on, keep a held posing bone's channel in the skin pose as an explicit
identity entry, so the posed-key set does not change at 0 % — acceptance: on 87.5k `clock playback` p95 close to the
posed step and no 0 % frame above ~1.5× a posed step. Needs Manu's go (it touches the skin stage's pose input).
