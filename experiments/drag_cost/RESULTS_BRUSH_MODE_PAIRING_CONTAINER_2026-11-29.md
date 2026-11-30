# Brush Mode - per-stroke symmetry pairing, container, 2026-11-29

Probe: `python experiments/drag_cost/probe_soft_field.py --assets examples/meshes/gollum_20k.obj experiments/drag_cost/fixtures/gollum_87k.obj --radii 5 10 --repeats 9`
(new row "stroke pairing"), cloud container (Python 3.13.18, NumPy 2.5.3 - not the pinned reference-PC set). Container
figures only; the reference-PC estimate is x3 (2026-11-10 audit). Working tree on `4ef0022` + the Brush Mode M1 slice.
Context: [Brush Mode assessment](../../docs/research/BRUSH_MODE_UX_AND_ARCHITECTURE_ASSESSMENT_2026-11-29.md) §6 risk 3 (open
point "measure the per-stroke pairing cost on a dense mesh").

`symmetry_pairing(mesh)` = `vertex_correspondence` + `SymmetryIndex`, a definition at x = 0 - what a Brush Mode stroke builds
**once, at its first dab** (a tap, or a stroke that never finds the surface, builds nothing):

| Mesh | Vertices | `symmetry_pairing` p50 / p95 | reference-PC estimate (x3) |
|---|---:|---:|---:|
| gollum_20k | 21,875 | 118 / 157 ms | about 350 ms |
| gollum_87k | 87,500 | 807 / 815 ms | about 2.4 s |

Reading: a stroke under symmetry pays this once, between the key down and the first dab, on top of the dab's own cost
(0.4-0.6 ms at 5 % on 20k, 1.3-1.5 ms on 87.5k: unchanged against `RESULTS_INFLATE_PINCH_STROKE_CONTAINER_2026-11-29.md`).
On the 20k mesh that is one visible hitch per stroke; on the 87.5k mesh it is too long to repeat for every stroke. It is the
same cost the old LMB strokes paid at the press (once per hold, not per stroke), so the per-stroke rule of the assessment
makes it more frequent. The lever, if Manu feels it: keep the pairing across strokes and drop it when the mesh's topology or
a non-symmetric edit changes it (`Mesh.watch()`); not built in M1 (the decision "pairing per stroke" stands until then).
