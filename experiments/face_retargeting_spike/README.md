# face_retargeting_spike — MediaPipe face deformation onto Gollum's own mesh (research, 2026-12-19)

Research code only (AGENTS.md: experiments are playground, not product). It answers one question with measurements and
pictures: how to move Gollum's *own* head mesh the way a MediaPipe face moves, keeping his anatomy, topology, rig and
editability. Report: [FACE_DEFORMATION_RETARGETING_MEDIAPIPE_TO_GOLLUM.md](../../docs/research/FACE_DEFORMATION_RETARGETING_MEDIAPIPE_TO_GOLLUM.md).

Boundaries kept: nothing in `src/` changes; scenes are only *read* (Mirai's own reader, `mirai_io.py`, as
`surface_slide/` does); the output scene is a **copy** under `out/` (writing into `scenes/` is refused); no new
dependency for Mirai (NumPy only; matplotlib only for the pictures, optional).

## Kurz für Manu (Deutsch)

Das Werkzeug nimmt zwei Gesichtsformen (z. B. *Compressed* und *Stretched*) plus möglichst eine **neutrale** Form und
schreibt daraus normale Morph-Targets auf **Gollums eigenes Netz** (gleiche 3001 Punkte, gleiche Topologie, kein neues
Objekt). Der Kiefer wird dabei **nicht** in den Morph gebacken: das Werkzeug misst den Öffnungswinkel und nennt den
Wert für Gollums Kiefer-Regler; der Morph enthält nur den Rest (Lippen, Wangen, Brauen, Lider).

Ohne Personendaten läuft es mit künstlichen Formen (Standard). Mit deiner Aufnahme, auf deinem PC (nichts davon kommt
ins Git, `out/` ist ausgeschlossen):

```
cd C:\...\Mirai-Bastel
python experiments\face_retargeting_spike\run_spike.py --facemesh experiments\face_tracking_mediapipe\recordings\DEINE_AUFNAHME.facemesh.npz --by-frame --neutral-row 12 --deformed-rows 42,118
```

`--by-frame`: die Zahlen sind die Bildnummern aus den Namen der eingefrorenen Objekte („Face Mesh Frame 042“); erst
Compressed, dann Stretched; `--neutral-row` = ein Bild mit entspanntem Gesicht (ohne: Mittelwert als Notlösung, siehe
Bericht §7). Alternativ direkt die eingefrorenen Objekte aus einer Szene:

```
python experiments\face_retargeting_spike\run_spike.py --frozen-scene scenes\DEINE_SZENE.mirai.json --neutral "Face Mesh Frame 012" --deformed "Face Mesh Frame 042,Face Mesh Frame 118"
```

(die `.facemesh.npz`-Variante ist genauer: sie rechnet die Perspektive heraus, eingefrorene Objekte nicht; Bericht §5.3).
Ergebnis in `experiments\face_retargeting_spike\out\`: die Szenenkopie `…_retarget_spike.mirai.json` (in Mirai öffnen,
Morph auf 100 %, Kiefer-Regler auf den Wert im Morph-Namen), Bilder in `out\figures\`, Messwerte in `metrics.json`.
Python: das von Mirai (NumPy); für die Bilder zusätzlich `pip install matplotlib`, sonst `--no-figures`.
Das MediaPipe-Modell muss in `experiments\face_tracking_mediapipe\models\face_landmarker.task` liegen (wie beim Tracker).

## Files

| File | What |
|---|---|
| `run_spike.py` | entry point: character setup, all studies, figures, scene copy, `metrics.json`, `profile.json` |
| `mirai_io.py` | read-only bridge to Mirai: scene, target mesh (object space), eyeballs, jaw rig affines (`skinning.point_affine`), companions, scene **copy** writer |
| `mediapipe_face.py` | landmark constants, canonical face from the `.task`, `frei` (orthographic) vs. `unproject` (perspective-correct), depth calibration, Procrustes on stable points, synthetic Compressed / Stretched, simulated capture, `.facemesh.npz` / frozen-object readers |
| `features.py` | Gollum's markers and contours found from his geometry (outer skin by z-buffer, lid margins at the eyeballs, mouth bag, lip line, midline profile, brows, cheeks) |
| `register.py` | marker + contour pairs, similarity → TPS → Laplacian-regularised closest-point fit of the MediaPipe surface onto Gollum's outer skin; correspondence + coverage weights |
| `transfer.py` | the methods: `rbf`, `dense`, `dt`, `dt_local`, `dt_anchored` (DT + soft marker constraints); `eye_guard` |
| `jaw.py` | jaw angle from the mandible landmarks (Kabsch), how much each landmark rode on the jaw in this frame (`participation`), removing it from the source, Gollum jaw fraction (`--jaw-max-deg`) |
| `metrics.py` | triangle quality / flips, self-intersections (new vs. rest), eye clearance, smoothness, edge strain, L/R symmetry, feature proportions |
| `render.py`, `figures.py` | matplotlib pictures (painter's algorithm; teeth culled against a z-buffer) |
| `mapping_probe.py` | measurements for the Face Mapping editor design ([FACE_MAPPING_EDITOR_DESIGN.md](../../docs/research/FACE_MAPPING_EDITOR_DESIGN.md)): marker edit → re-fit / quick-preview cost and reach, regional influence after vs. inside the solve; prints only, uses the spike read-only |
| `constraint_probe.py` | measurement for the design's revision 2 (§6.1a): lip / lid groups on source and Gollum, mismatches with automatic and deliberately wrong markers, the per-marker group check vs the fit residual, a group-restricted dense match; prints only |
| `worker_probe.py` | measurement for AD-051 §9.1: the full build (proposer, fit, correspondence, factorisation) in a worker thread while a 60 Hz main thread ticks; tick gaps per stage; prints only |
| `tests/test_spike.py` | 8 checks, run only when named: `python -m pytest experiments/face_retargeting_spike/tests -q` |
| `tests/test_promotion_equivalence.py` | the **equivalence oracle** for the promoted code in `src/mirai/face_retarget/` (AD-051 §12, A-1 2026-12-20): canonical arrays, proposer, fit, correspondence and the Compressed / Stretched residual (≤ 1e-9 r) and jaw fraction equal to this spike's; 5 checks, run with the line above. The spike files stay unchanged so they keep that role |

## Running (container / Linux)

```
python3 experiments/face_retargeting_spike/run_spike.py              # ~4 min with intersections and head-motion study
python3 experiments/face_retargeting_spike/run_spike.py --quick      # ~1 min
```

Needs `experiments/face_tracking_mediapipe/models/face_landmarker.task` (that folder's README; git-ignored). Options:
`--scene`, `--object` (default `Gollum_Head_09_angry_test`, object 9), `--vfov` (63, MediaPipe's assumed camera),
`--out`. Output (`out/`, git-ignored): never commit it when it was made from a person's recording.
