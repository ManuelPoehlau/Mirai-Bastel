# Inflate / Pinch stroke dab - container, 2026-11-29

Probe: `python experiments/drag_cost/probe_soft_field.py` (default radii, `--repeats 9`), cloud container (Python 3.13.18,
NumPy as installed there - not the pinned reference-PC set). Container figures only; the reference-PC estimate is x3
(2026-11-10 audit). Working tree on `b0fba47e72` + the Inflate / Pinch stroke (this commit). Context:
[Brush research](../../docs/research/BRUSH_SYSTEM_FEASIBILITY_AND_ARCHITECTURE_RESEARCH_2026-11-18.md) §9 phase 3, built
as [AD-020 "Inflate / Pinch stroke"](../../docs/architecture/AD-020-SOFT-SELECTION-APP-PATH.md#smooth--relax-stroke-2026-11-23-provisional).

Rows: **dab** = `smooth_stroke.dab` (Smooth, unchanged: the regression row), **inflate dab** = `inflate_dab` (field around
the hit face's points, `plan_inflate` with the per-point area-weighted normals, positions at 0.02 x radius, writes into an
open journal), **pinch dab** = `pinch_dab` with a tangent (`plan_pinch_line`, positions at 0.05), no symmetry. The new
direction bookkeeping (`StrokeDirection.advance`, once per dab) costs **2.4-2.8 us** - it is not visible next to a dab.
The per-dab pick (§11) is not part of the probe.

| Mesh | Radius | Weighted V | Smooth dab p50 / p95 | Inflate dab p50 / p95 | Pinch dab p50 / p95 |
|---|---:|---:|---:|---:|---:|
| gollum_20k (21,875 V) | 3 % | 11 | 0.12 / 0.20 ms | 0.12 / 0.19 ms | 0.15 / 0.18 ms |
| | 5 % | 35 | 0.31 / 0.35 ms | 0.32 / 0.37 ms | 0.28 / 0.32 ms |
| | 10 % | 236 | 1.49 / 1.65 ms | 1.45 / 1.66 ms | 1.30 / 1.33 ms |
| | 15 % | 449 | 2.56 / 2.66 ms | 2.47 / 2.88 ms | 2.60 / 2.65 ms |
| | 25 % | 1,000 | 5.87 / 6.27 ms | 5.72 / 6.52 ms | 4.92 / 6.23 ms |
| gollum_87k (87,500 V) | 3 % | 39 | 0.33 / 0.44 ms | 0.33 / 0.39 ms | 0.36 / 0.37 ms |
| | 5 % | 136 | 0.99 / 1.11 ms | 0.84 / 1.09 ms | 0.88 / 0.91 ms |
| | 10 % | 967 | 5.96 / 6.38 ms | 5.35 / 6.57 ms | 4.84 / 4.96 ms |
| | 15 % | 1,819 | 11.16 / 18.02 ms | 13.62 / 20.94 ms | 17.02 / 20.91 ms |
| | 25 % | 4,037 | 29.41 / 36.94 ms | 31.87 / 34.82 ms | 22.42 / 25.19 ms |

**Bars** (research §7: p95 <= 16.7 ms at 5 % on gollum_20k, <= 33 ms on the 87.5k fixture, reference PC = container x3):
5 % on 20k: Inflate 0.37 / Pinch 0.32 ms p95 (x3 = about 1 ms); 5 % on 87.5k: 1.09 / 0.91 ms (x3 = about 3 ms). Both
**met with a wide margin**. The Inflate `_Normals` was the part the research feared (0.4-4.4 ms at 10 % on 87.5k); at
10 % the Inflate dab is 5.35 ms p50, i.e. no more than a Smooth dab (5.96 ms): it is not the dominating cost, the field
and the writes are. At 15 % and above on 87.5k a dab exceeds 16.7 ms p95 (x3 on the reference PC), as the Smooth dab
already did (11-23); the stroke's `MAX_DABS_PER_EVENT` caps a fast drag, a big radius on a heavy mesh is the known limit.
