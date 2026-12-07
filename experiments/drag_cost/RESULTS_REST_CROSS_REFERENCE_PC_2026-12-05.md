# C1 baseline: jaw rest ↔ posed transitions — reference PC (2026-12-05)

**What:** the animation audit's C1 rows `--only-rest-cross` ([`probe_morph_gl.py`](probe_morph_gl.py)). The container
run of the same day is [RESULTS_REST_CROSS_CONTAINER_2026-12-05.md](RESULTS_REST_CROSS_CONTAINER_2026-12-05.md).
**Machine:** **[RPC] the reference PC**: Core 2 Quad Q9550 @ 2.83 GHz, GeForce 9800 GTX (GL 3.3), Windows 10, Python
3.12.10 (`.venv312`). Run by Manu on 2026-12-05 and pasted into the chat.
**Command:** `python experiments\drag_cost\probe_morph_gl.py --only-rest-cross --reps 10`
**Build:** the probe of `a731be4`. Manu's checkout was not recorded; the probe prints no commit.

## Raw output

```text
Platform: Windows-10-10.0.19045-SP0
CPU: Intel(R) Core(TM)2 Quad CPU    Q9550  @ 2.83GHz (4 logical cores)
Python: 3.12.10 (CPython)
GL_VERSION: 3.3.0
GL_RENDERER: GeForce 9800 GTX/9800 GTX+/PCIe/SSE2
Rest-cross probe (animation audit C1, 2026-12-05), 200 posed steps, 10 transitions / playback loops per row; bars 16.7 ms (step), 41.7 ms (24 fps) incl. draw
Gollum_Head_09_rigging_02.mirai   3001 V  jaw control: probe setup: 23 deg, slide 0.012 down / 0.03 forward
Gollum_Head_09_rigging_02.mirai posed step   n  200  setter p50   0.79  | tick p50    5.99  p95    6.52  max    7.18  | draw p50   8.35  | total p50   15.24  p95   17.59  max   20.09  rebuilt   0  [OVER 16.7 ms]
Gollum_Head_09_rigging_02.mirai rest->posed  n   10  setter p50   0.75  | tick p50  113.52  p95  114.66  max  114.66  | draw p50  11.43  | total p50  126.06  p95  127.20  max  127.20  rebuilt  10  [OVER 41.7 ms]
Gollum_Head_09_rigging_02.mirai posed->rest  n   10  setter p50   0.60  | tick p50  114.33  p95  359.61  max  359.61  | draw p50   9.28  | total p50  123.70  p95  371.83  max  371.83  rebuilt  10  [OVER 41.7 ms]
Gollum_Head_09_rigging_02.mirai playback     n  240  setter p50   0.79  | tick p50    6.04  p95  113.79  max  453.15  | draw p50   9.22  | total p50   16.06  p95  124.10  max  466.07  rebuilt  19  [OVER 41.7 ms]
gollum_87k                  87500 V  jaw control: jaw-like rig, region 15 % (13125 points); probe setup: 23 deg, slide 0.012 down / 0.03 forward
gollum_87k                 posed step   n  200  setter p50   0.18  | tick p50   32.23  p95   35.71  max   83.57  | draw p50   4.87  | total p50   37.17  p95   40.96  max   88.75  rebuilt   0  [OVER 16.7 ms]
gollum_87k                 rest->posed  n   10  setter p50   0.14  | tick p50 3911.44  p95 4130.08  max 4130.08  | draw p50  15.29  | total p50 3928.50  p95 4143.54  max 4143.54  rebuilt  10  [OVER 41.7 ms]
gollum_87k                 posed->rest  n   10  setter p50   0.11  | tick p50  119.38  p95  122.31  max  122.31  | draw p50   3.74  | total p50  123.03  p95  133.70  max  133.70  rebuilt   0  [OVER 41.7 ms]
gollum_87k                 playback     n  240  setter p50   0.18  | tick p50   29.26  p95  120.37  max 4088.68  | draw p50   4.95  | total p50   34.47  p95  123.62  max 4106.71  rebuilt  10  [OVER 41.7 ms]
```

## Findings

1. **[RPC] The rebuild is confirmed on the reference PC.** Every rest → posed step built new surface `RenderMesh` objects
   (`rebuilt 10` of 10, both assets). On the 87.5k mesh one crossing costs **≈ 3.9 s** (tick p50 3,911 ms, max 4,131 ms).
   A posed step costs 32 ms. AD-032 recorded ≈ 3.1 s for the first pose step on 2026-11-13, so the problem has not gone
   away (decision 11's question „whether it still applies to the current implementation“: it does).
2. **[RPC] Playback through 0 % is not usable on a dense mesh.** The 24-frame triangle **freezes for ≈ 4.1 s once per loop**
   on 87.5k (max 4,107 ms). Between crossings, frames run at 34 ms p50 and p95 is 124 ms; the p95 includes the 120 ms
   posed → rest steps.
3. **[RPC] On the Gollum head every crossing costs ≈ 115–125 ms, in both directions.** On this machine posed → rest also
   rebuilt (`rebuilt 10`, tick p50 114 ms, max 360 ms); the container rebuilt nothing on the way back. Playback
   therefore hitches twice per loop (`rebuilt 19` in 10 loops; p95 124 ms, max 466 ms). A posed step costs 15 ms p50 /
   17.6 ms p95, well within the 41.7 ms budget for 24 fps.
4. **[H] The head scene differs from the committed file.** Manu's edit object has 3,001 vertices; the committed
   `scenes/Gollum_Head_09_rigging_02.mirai.json` (`4d33701`) has 2,962 and SubD `off`. A later stage that reads the skin
   surface at rest as well (SubD on, or `keep_edit_surface`) would explain the rebuild on the way back to rest. Not
   verified: the probe does not print the scene's SubD state or the provider that rebuilt.
5. **[RPC] Steady posed playback, for reference:** 87.5k, one jaw region of 15 %: 37 ms p50 / 41 ms p95. That fits within
   41.7 ms (24 fps) with almost no headroom. Head: 15 ms p50.

## Conclusion for C1 (Manu's decision 11)

Decision 11: „Only introduce the additional surface-retention mechanism if the measurements justify it. Scope it to
animation playback and scrubbing.“ **The measurements justify it.** A freeze of about 4 s per 0 % crossing at 87.5k, and
two hitches of 115–125 ms per loop on the head, cannot be hidden by frame skipping, because they happen inside one frame.

**Proposal [H], to build with the Jaw Open stage, not separately:** while the timeline is playing or being scrubbed and a
posing track is active, the skin stage keeps its posed surfaces at rest instead of dropping them. At rest the kept
surface is then an identity skin, so a crossing costs about one posed step. When playback and scrubbing end, the
existing behaviour returns: the surfaces drop at rest, modelling works on the rest cage, and `posed()` stays unchanged
(decision 6). The acceptance check is this probe extended with a `playback` row driven through the animation clock:
`rebuilt 0` after the first frame, and max close to the posed step. Before building it, the probe should also print the
SubD state and which provider rebuilt (finding 4).
