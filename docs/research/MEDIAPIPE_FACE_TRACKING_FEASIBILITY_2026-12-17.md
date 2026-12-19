# MediaPipe Face Landmarker auf dem Referenz-PC – Machbarkeit (2026-12-17)

**Status:** Type B research spike, Prototyp fertig. **Hardware-Messungen auf dem Q9550 stehen aus.** Keine Zahl in
diesem Dokument stammt vom Referenz-PC. Nichts ist Artist-validiert; Promotion, Priorität und Integration entscheidet
Manu.
**Code:** [`experiments/face_tracking_mediapipe/`](../../experiments/face_tracking_mediapipe/README.md) (Anleitung für
den Referenz-PC dort). **Baseline:** `main` @ `57b97d0`. Nichts in `src/` geändert, keine neue Mirai-Abhängigkeit.

## Kurzfassung (deutsch)

- **Läuft es überhaupt auf dem Q9550?** Wahrscheinlich ja unter Windows, aber unbewiesen. Die **Linux**-Version von
  MediaPipe 1.4.0 verlangt fest AVX, AES, SSE4.2 und POPCNT. Im Penryn-Emulator (Q9550-Befehlssatz) bricht sie mit
  einer eigenen Prüfmeldung ab. Die **Windows**-DLL enthält diese Prüfung nicht. Ihr Code ist fast ganz SSE2, AVX steckt
  nur in Rechenkernen, die zur Laufzeit je nach Prozessor gewählt werden. Wine läuft in der Cloud-Umgebung nicht, also
  entscheidet erst `smoke_test.py` auf deinem PC (5 Minuten).
- **Python 3.12.10 passt.** Das Wheel ist versionsunabhängig (`py3-none-win_amd64`). NumPy bleibt bei 2.2.6, alles
  kommt in ein eigenes venv, ca. 125 MB Download, ca. 600 MB installiert (unter Linux gemessen).
- **Was MediaPipe liefert:** 478 Punkte (468 Gesicht + 10 Iris), 52 Blendshapes (u. a. Blinzeln, Blickrichtung je
  Auge, Zusammenkneifen, Aufreißen, Kiefer) und eine 4×4-Kopfmatrix. **Nicht** geliefert: Blickwinkel, Vertrauenswert
  pro Bild, normierte Werte. Blick −1…+1, Lidschluss und Kopfwinkel rechnet der Prototyp selbst. Die Iris-Lage im Auge
  ist eine Bildposition, kein 3D-Blickwinkel.
- **Auflösung:** Im Container kostet die Inferenz bei 320×240 fast so viel wie bei 640×480 (das Netz arbeitet immer
  auf einem Gesichtsausschnitt fester Größe). Kleinere Auflösung spart also kaum Zeit, kostet aber Augen-Pixel
  (640×480: ca. 28 px Augenbreite, 320×240: ca. 14 px). Ob das auf dem Q9550 auch so ist, zeigt der Benchmark.
- **Schätzung, nicht gemessen:** Auf dem Q9550 rechne ich mit 40–100 ms pro Bild, also ungefähr 10–25 Bilder/s. Grund:
  Im Container laufen AVX2/AVX-512-Kerne, auf dem Q9550 nur SSE-Kerne.
- **Aufnahme und Wiedergabe ohne MediaPipe:** ja. CSV mit Zeitstempel plus JSON-Beschreibung; `replay.py` spielt sie
  ohne MediaPipe ab.
- **Vorläufige Empfehlung: B (Offline-Videoanalyse und Aufnahme), A nur wenn der Benchmark es trägt.** Endgültig erst
  nach deinem Lauf, nach den Kriterien in §9.

**Phase 4 (2026-12-17, Validierung): Werkzeuge fertig, Messung offen.** Auf dem Q9550 sind bisher nur gelaufen: MediaPipe
startet, das Handy liefert 30 Bilder/s, der Tracker schafft 16,5/s (Inferenz p50 43 ms bei 480×640). Benchmark und
Augen-Test liefen dort **noch nie**. Beide können jetzt das Handy; neu sind ein Blitz-Latenztest, Wiederholungen im
Augen-Test, ein springender Punkt (Reaktionszeit), und eine Offline-Nachauswertung jedes Bildes. Mirais Blick hat als
Animation **einen** gemeinsamen Pad-Blick (Gier/Nick) plus Fokus, keine zwei unabhängigen Augen-Kanäle; die Lider
dagegen gibt es je Auge. Vorschlag zur Zuordnung und die vorläufige Empfehlung (B, „live grob, Aufnahme genau“ als
Kandidat) in §12. Was du tun musst: zwei Sitzungen à ca. 30 Minuten (README, „Phase 4“), dann `results\` schicken.

**Was du tun musst (Spike-Stand):** Schritte 1–6 in der [Experiment-README](../../experiments/face_tracking_mediapipe/README.md)
(ca. 30 Minuten), dann `results\` schicken.

---

## 1. Question and boundaries

Can MediaPipe Face Landmarker (Tasks API) give stable face and eye data on the Q9550 / 9800 GTX / Windows 10 /
Python 3.12.10, CPU only, as an optional reference and eye-animation input that Mirai would later read as recorded
data (not run inside its viewport)? Boundaries per the brief: standalone, isolated venv, no PyTorch/TensorFlow, no
Mirai change. M1: nothing in the repo used face tracking before (`grep -ri mediapipe` → none); Mirai already has a
gaze model (AD-048: per-eye `(side°, height°)`, side + = temple; Eye-room gaze pad: yaw right / pitch up as seen
facing the eyes) and a frame-accurate video reference (AD-047). The spike's export uses those conventions.

## 2. Compatibility (checked first)

| Item | Finding | How checked |
|---|---|---|
| Windows wheel for Python 3.12 | yes: `mediapipe-1.4.0-py3-none-win_amd64.whl` (34.7 MB, 2026-12-11); every release since 0.10.32 ships one | PyPI JSON |
| Python binding | ctypes over a C library (`mediapipe/tasks/c/libmediapipe.dll`, 72 MB) → no CPython ABI tie | wheel contents |
| Linux build needs AVX | **yes, hard**: `libmediapipe.so` carries Google's "sigill-fail-fast" check for aes, avx, pclmul, popcnt, sse4.2 …; aborts at load under `qemu-x86_64 -cpu Penryn` with `This binary was compiled with aes enabled, but this feature is not available on this processor` | qemu 8.2 user mode; emulator validated: rejects AVX, POPCNT, PCMPISTRI, accepts SSE4.1 |
| Windows DLL needs AVX | **probably not** (unproven): no fail-fast strings; disassembly: 250k `movaps`, 199k `movups`, 115k `movdqa` (legacy SSE) vs 88k VEX instructions → compiled for an SSE2 baseline, VEX only in dispatched kernels (XNNPACK, cpuinfo present, 84 `cpuid`, 9 `xgetbv`). Non-Penryn instructions outside VEX: 32 `aesenc` (pattern of absl Randen, which detects AES at run time), 7 `pcmpistri` (SSE4.2) and 6 `shlx/shrx` (BMI2) clustered near the image end, where statically linked CRT routines with `__isa_available` dispatch usually sit; 0 `popcnt` | `objdump -d` instruction census |
| Running the Windows DLL here | not possible: Wine 9.0 aborts on any program in this container (`free(): invalid pointer`) | — |
| GPU | not used (CPU delegate forced). The 9800 GTX has GL 3.3 and no Vulkan/D3D12 compute that MediaPipe's GPU path targets; `dxcompiler.dll` in the wheel is not imported by `libmediapipe.dll` | import table |
| DLL dependencies | only Windows system DLLs and the UCRT (`api-ms-win-crt-*`), no VC++ redistributable | import table |
| NumPy | `numpy==2.2.6` (Mirai's pin, the last one that imports on the Q9550); mediapipe accepts any NumPy | metadata, Penryn emulator: imports and computes |
| OpenCV | `opencv-contrib-python` 5.1.0.95 (pulled in by mediapipe): baseline SSE/SSE2/SSE3, everything newer dispatched; ran `imread/cvtColor/resize` under the Penryn emulator (Linux build) | `cv2.getBuildInformation()` |
| Other deps | matplotlib (imported eagerly by mediapipe), pillow, contourpy, kiwisolver, fonttools, sounddevice, absl-py, flatbuffers: all have cp312/abi3/pure Windows wheels; Linux builds import under the Penryn emulator | PyPI, emulator |

Consequence: the only blocker that can still appear is in the Windows DLL itself (or a Windows-only build of a
dependency). `smoke_test.py` settles it in minutes. Fallback if 1.4.0 fails: older Windows wheels (0.10.32 … 1.3.0) –
not checked.

## 3. What MediaPipe provides vs what the spike computes

| Output | Provided by MediaPipe | Notes |
|---|---|---|
| 478 normalized landmarks (x, y in image fractions, z relative depth) | yes | 468 face mesh + 10 iris (468–472 subject's right eye, 473–477 left). z is not metric. `visibility`/`presence` are empty for faces |
| Eyelid landmarks | yes (mesh points on the lid contour, e.g. 159/145, 386/374) | |
| Iris centre and ring | yes | 2-D image position; diameter usable as a pixel-detail indicator |
| 52 blendshape scores 0–1 | yes | incl. `eyeBlinkLeft/Right`, `eyeLookUp/Down/In/Out Left/Right`, `eyeSquint*`, `eyeWide*`, `jawOpen` (ARKit names). Which eye "Left" means is **measured** by the wink step of `eye_test.py`, not assumed |
| Facial transformation matrix (4×4) | yes | canonical face → camera space (x image-right, y up, looking down −z, units ≈ cm) |
| Per-frame confidence | **no** | the Tasks API returns none; only "face found or not". The spike adds `gaze_valid` (eye ≥ 18 px wide, lids not closed) |
| Gaze direction / angles | **no** | computed (§5) |
| Head yaw/pitch/roll | no (only the matrix) | computed; signs checked on rotated/mirrored images (roll ±15° → +16.2/−14.0°) and by unit test |
| Lid closure 0–1 | no (only `eyeBlink` scores and lid points) | computed from the lid gap relative to the calibrated open eye |

Running modes (all three implemented in `pipeline.py`): **IMAGE** – every frame independent (face detector every
time; slowest, most jitter); **VIDEO** – synchronous, tracks between frames (detector only when tracking is lost),
needs increasing timestamps, never drops a frame itself; **LIVE_STREAM** – asynchronous with a result callback,
MediaPipe drops frames it cannot keep up with (the benchmark counts them and the latency submit → result).

## 4. Prototype

`tracker.py` (webcam/video, overlay, values, FPS/timings/CPU/RAM, resolution keys 1–4, start/stop, recording),
`benchmark.py`, `eye_test.py`, `analyze_video.py`, `replay.py`; details in the experiment README. All ran in the
container on a synthetic clip (no webcam here): the tracker window was rendered under Xvfb, the eye test and benchmark
completed and wrote their reports, 14 unit tests pass.

## 5. Gaze normalization (resolution-independent)

Per eye: the corner-to-corner line (inner ↔ outer corner landmark) is the x axis, its perpendicular toward the upper
lid is "up". The iris centre relative to the corner midpoint, divided by the eye width, gives raw `side` (+ temple)
and `height` (+ up); lid gap / eye width gives openness. Ratios inside one eye are independent of image size,
position and head roll (unit-tested exactly on synthetic landmarks; on real detections of the test portrait the raw
side changed by ≤ 0.02 eye widths between full size and a quarter of it).

Raw values are not centred (the corner landmarks are not symmetric about the iris: the test portrait reads +0.07 for
both eyes looking ahead) and the range of motion differs per person, so values become −1…+1 only with a calibration:
neutral from "look into the camera", ranges from the extreme looks (`eye_test.py` writes it; `C` in the tracker sets
the neutral only). Combined output: `gaze_x` (+ = toward the viewer's right, as Mirai's gaze pad), `gaze_y` (+ up),
per eye `L`/`R` = viewer's left/right (Manu's naming decision 2026-12-17). A second estimate comes from the
blendshapes (`eyeLookOut − eyeLookIn`, `eyeLookUp − eyeLookDown`), shown side by side.

This is eye-in-head rotation, which is what an eye rig needs; head rotation is a separate channel. Turning the head
while fixating the camera must move `gaze_x` against the head: the eye test fits that slope and its residual.

**Not** a calibrated angle: mapping ±1 to degrees needs either the calibration extremes paired with known target
angles or a 3-D eyeball model – not done here.

## 6. Container functional evidence (NOT reference-PC results)

Intel Xeon 2.1 GHz (AVX-512), Linux, Python 3.12.3, same package versions. Shown only to document that the code works
and to state hypotheses for the Q9550 run.

- `benchmark.py` on a synthetic 640×480 clip paced at 30 fps, VIDEO mode: inference 15.7 ms mean at 640×480,
  14.9 ms at 320×240; first inference ≈ 33 ms; model creation 0.06 s; import ≈ 0.6 s; RSS ≈ 200–240 MB; LIVE_STREAM
  delivered a result for 30 of 30 frames/s. **Hypothesis for the Q9550:** resolution barely changes inference cost
  there either.
- Static-eye negative control (portrait moved, rolled ±8°, zoomed ±15 %, eyes unchanged): frame-to-frame jitter of
  `gaze_x` 0.005, std 0.025 over 12 s (uncalibrated units); eye test d' ≈ 0 between "steps" as expected.
- Synthetic iris shift (iris pasted ±0.05…0.15 eye widths sideways inside the eye opening of the test portrait):
  measured raw side follows monotonically at 640×480, 480×360 and 320×240 (eye 27 / 20 / 14 px), but attenuated
  (slope ≈ 0.3). Vertical shifts were not picked up. Caveat: the portrait smiles with narrowed eyes, so the pasted
  iris is partly clipped by the lids; the test says little about real eye movement – `eye_test.py` with a real face is
  the measurement.

## 7. Export format proposal (`mirai-face-track/0`)

One CSV row per frame (`t_ms`, `frame`, `face`, `gaze_valid`, `gaze_x/y`, per eye `side/height/closure`, `blink`,
`squint`, `wide`, blendshape gaze, `jaw_open`, `head_yaw/pitch/roll`, translation, raw ratios, `eye_width_px`,
`iris_px`, `infer_ms`) plus `<name>.meta.json` (schema, source, resolution, model, mode, calibration, all sign
conventions, validity thresholds, frame count, duration). Video analysis uses each frame's container time (since
2026-12-17, [phone-camera audit](PHONE_CAMERA_MEDIAPIPE_SOURCE_AUDIT_2026-12-17.md) Phase 1); on a CFR file that equals
AD-047's frame grid, on a variable-rate phone recording it keeps the real timing (`--time grid` = old behaviour). Example: [`example/synthetic_motion_example.csv`](../../experiments/face_tracking_mediapipe/example/synthetic_motion_example.csv).
Reading needs only `csv` + `json` (`export.read_track`); a future Mirai reader would map `L_side/L_height` to AD-048's
per-eye angles via a gain and `closure`/`blink` to lid controls. That mapping is not designed here (no integration).

## 8. Legacy-hardware considerations

- Dependency size: ≈ 125 MB download, ≈ 613 MB `site-packages` (Linux; Windows to be seen). opencv-contrib and
  matplotlib come with mediapipe; installing without matplotlib breaks the Face Landmarker (tested).
- Startup: import + model creation ≈ 0.7 s in the container; the Q9550 measures it (`smoke_test.py`, benchmark).
- Independence from Mirai: separate process and venv; it shares only the CPU. Whether it can run beside Mirai without
  starving it is a separate test (CPU column of the benchmark is the first hint).
- Video-file analysis: practical – `analyze_video.py` processes every frame regardless of speed; on a slow PC it is
  simply slower than real time, without dropped frames.

## 9. Reference-PC run and decision criteria (outstanding)

Manu runs smoke test, tracker, benchmark (+ live_stream, + 10-min soak), eye test. Proposed reading (agent's
criteria, not decided):

- **C** if the smoke test crashes, or left↔right is not separable (d' < 2 for `gaze_x` at the best resolution).
- **A (live)** if VIDEO mode holds ≥ 15 FPS with process CPU ≤ 60 % at 480×360 or 640×480, no slowdown over 10 min,
  and left/right/up/down reach d' ≥ 3 with blink count 3/3.
- **B (offline/recording)** otherwise: it runs and separates directions, but too slow or too CPU-hungry for live use.

## 10. Answers to the brief's questions (state today)

| Question | Answer now | Settled by |
|---|---|---|
| Viable on the Q9550? | likely (Windows build has no AVX gate); unproven | `smoke_test.py` |
| Best resolution? | hypothesis 640×480: inference cost barely depends on resolution, eye detail does | benchmark + eye test (same frames at three sizes) |
| Realistic FPS? | estimate 10–25 (not measured) | benchmark |
| Eye tracking stable enough? | unknown for real eyes; horizontal likely better than vertical (vertical couples with the lids) | eye test |
| Record and replay independently? | yes (built, tested) | – |
| Main limitations | no confidence score, no gaze angle (calibration needed), webcam eye ≈ 14–28 px, vertical gaze weak, blendshape side naming unverified, Linux build unusable on this CPU, large dependency set | – |
| Integration worth pursuing? | only as recorded data (CSV → Mirai), not in the viewport – after the reference-PC run | Manu |

**Provisional recommendation: B**, upgraded to A if §9 holds.

## 11. Sources

- MediaPipe Face Landmarker guide (outputs, running modes, model):
  https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker and the Python guide
  https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker/python
- ARKit blendshape names: https://developer.apple.com/documentation/arkit/arfaceanchor/blendshapelocation
- PyPI metadata for mediapipe 1.4.0 and dependencies (2026-12-17); model
  `face_landmarker/float16/1/face_landmarker.task`, SHA-256 `64184e22…0bc9ff`.
- Own checks: wheel disassembly, qemu Penryn runs, container runs (§2, §6).

## 12. Phase 4 – validation and measurement (2026-12-17)

**Baseline:** `main` @ `a532c225` (phases 1–3 of the phone audit). Branch `claude/mediapipe-eye-validation`. Experiment
only; nothing in `src/`, no new dependency, export format unchanged.

### 12.1 Audit: done, outstanding, contradictions

| Item | State on the Q9550 | Evidence |
|---|---|---|
| MediaPipe runs (Windows DLL, no AVX) | **done** in effect: the tracker runs live | phone audit §12, README Phase 3 |
| Phone → PC frames | **done**: 29.3 of 29.4 fps pulled, age p95 < 1 ms, latest-frame works | phone audit Phase 2 |
| Live tracker with phone | **done**: 16.5 tracker fps, inference p50 43 ms at 480×640, phone 29.9 fps, 26 s recording, 7 blinks | README, Phase 3 (Manu's run) |
| `smoke_test.py` result file, webcam benchmark, webcam eye test | **never run** (README §2–5 still open) | no results in repo |
| Benchmark with phone, LIVE_STREAM vs VIDEO, soak | **not possible before**: benchmark had no phone source | code |
| Eye test with phone | **not possible before**: eye_test had no phone source; it forced 640×480 (a portrait phone frame would be squashed) | code |
| Camera latency (photons → PC) | never measured; not measurable in software without an optical trigger | — |

Contradiction (one sentence, per the project rule): the brief says Mirai has "per-eye side/height angles, independent
eye controls"; in the code the **animated** gaze is one pad target for both eyes (`gaze_channels()` = yaw, pitch in
degrees; `PAD_DEGREES = (45, 35)`; focus 3–300 eye radii, not a channel), and per-eye `(side°, height°)` exist only
as **derived** values (`morph_drivers.GazeAngles`, AD-048) that drive gaze correctives. Lids **are** per eye
(`lid_channel((eye, "blink"|"upper"|"lower"))`, −100…100 %, plus the scene-wide `BLINK`).

### 12.2 What was added (reusing the existing tests, no parallel system)

- `eye_test.py`: phone source (`--phone-start …`, same options as the tracker via `phone_source.add_phone_args`);
  a grabber thread records **every** source frame (phone: 30/s) with its capture time and seq while MediaPipe takes the
  newest; protocol v2 (30 steps, ≈ 3 min): main movements and winks twice, a 12-s **jumping dot** (full screen, 5 % ↔
  95 % of the width, irregular 1.0–1.6 s), a closing neutral step, a beep when recording starts; portrait-aware sizes
  (`common.oriented`); `--screen-cm/--distance-cm` → degrees per gaze unit; `--video` re-analyses the recording offline,
  every frame, at three sizes (live vs offline comparison on the same eye movements). Old recordings (plain time list)
  still re-analyse with the v1 step list.
- New eye-test metrics, each for landmarks **and** blendshapes: neutral jitter (median frame-to-frame change) and drift
  (start / middle / end); repeatability (2nd − 1st run in % of half the person's range); per-eye d' (each eye alone);
  per-eye side signs in left / right / nose looks (assignment + monocular vergence); wink cross-talk and the open eye's
  gaze shift; lid vs vertical (`fake_down_ratio` = how much of a real down look half-closed lids produce); gaze spikes
  around blinks vs quiet p95; gaze per degree of static head turn; response delay to the dot (includes the human
  saccade latency, ≈ 150–250 ms in the literature); validity rate.
- `benchmark.py`: phone source (PC-side size per run, aspect kept), drops (phone frames not taken), frame age, PC
  latency (age + processing), CPU and RAM of `rbe_capture_service.exe` (it decodes the phone video, so it is part of the
  cost), `--no-blendshapes`, `--label`.
- `phone_source.py --flash N`: the screen blinks black/white at irregular intervals, the phone looks at it; delay =
  first frame past half-way brightness, by arrival on the PC (includes monitor, camera exposure, encode, USB, decode).
- `tracker.py`: LIVE_STREAM recording writes one row per **new** result with that frame's own time and number (the
  audit's "Phase 4 row fix"; before, rows paired older values with the newest time). Fixed a crash on main: `R`
  (record) with a webcam or video raised `AttributeError: 'Source' object has no attribute 'skipped'`.
- Container evidence only (not Q9550): 39 unit tests pass; a synthetic 480×640 protocol (portrait with pasted iris
  shifts, injected 200 ms response, VFR gaps) re-analyses end to end, and the jumping-target delay comes out at
  221 ms p50 (= 200 ms + half a frame) – the metric works; live run under Xvfb with a paced fake camera records
  30.0 fps while processing 27 fps.

### 12.3 Reading the Q9550 results (agent's proposal, not decided)

| Question | Metric | Usable if (proposal) |
|---|---|---|
| Horizontal reliable? | d' left↔right per eye; repeat | d' ≥ 3 for **each** eye; repeat ≤ 15 % |
| Vertical distinguishable from lids? | `fake_down_ratio`, up↔down d' | ratio ≤ 0.3 and d' ≥ 2 |
| L/R assignment correct? | per-eye signs, wink verdict | all signs ok; wink verdict consistent with `left_means` |
| Monocular movement seen? | nose step: both eyes nasal; per-eye d' center↔nose | both signs nasal, d' ≥ 2 |
| Head rotation leak | static turn gaze per degree, sweep R² | consistent sign (eyes against head), residual ≤ quiet jitter × 3 |
| Neutral stable? | drift center → center_end, run 1 vs run 2 | ≤ 0.1 units in a run; between runs decides "calibrate per recording" |
| Blink stability | spike max vs quiet p95 | spikes only in frames flagged invalid (then a hold fixes them) |
| Live response | flash delay + PC latency p95 | ≤ 150 ms + ≤ 100 ms for live control (subjective limit, to confirm) |
| Live throughput | VIDEO fps, total CPU (tracker + service), soak thirds | ≥ 15 fps, total ≤ 70 %, no slowdown over 10 min |

Configuration levers the benchmark now measures (the 16.5 fps of the tracker include its panel drawing): window off,
VIDEO vs LIVE_STREAM (pipelining), PC-side size, blendshapes off (costs the second gaze estimate – only an option if
the eye test shows the landmarks are enough), phone at 15 fps (less decoding in the service). Hypothesis from the
container: size barely changes inference (fixed face crop), so 640×480 keeps the most eye pixels for ~the same cost.

### 12.4 Proposed mapping to Mirai's eye controls (not implemented)

| Export | Mirai | Mapping |
|---|---|---|
| `gaze_x`, `gaze_y` (both eyes, + viewer's right / up) | gaze pad yaw / pitch (degrees, + right as seen facing the eyes / up) | `yaw = G·gaze_x`, `pitch = G_v·gaze_y`, G from the eye test's degrees per unit (same sign convention; clamp to `PAD_DEGREES`) |
| `nasal` = −(L_side + R_side)/2 | focus (eye radii) | `focus = (IPD/2) / tan(G·nasal)` in eye radii (IPD ≈ 63 mm ≈ 5.2 radii of a 12 mm eye), clamped 3–300 – **focus is not an animation channel today**, so this is information only |
| `L_side`, `R_side`, `L_height`, `R_height` (+ temple / up) | AD-048 `GazeAngles` per eye bone (+ temple / up) | same convention and same L/R meaning (viewer's left, Manu 2026-12-17); no channel to drive – they are derived in Mirai |
| `L_closure`, `R_closure` (or `L_blink`, `R_blink`) | lid slot `(eye, "blink")` % per eye | `% = 100 · clamp((c − c0)/(c1 − c0))`, c0/c1 from the eye test (open / closed); which source (landmarks or blendshapes) after the wink and blink results |

- **Both eyes from one pad:** separate L/R gaze values add little for animation today (no per-eye channel); they help
  as robustness (average of two eyes, drop an eye that is invalid, e.g. a wink or a turned head) and carry vergence.
- **Smoothing:** expected to be needed; offline a zero-phase filter with a hold while the lids are closed (the iris is
  not visible then), live a low-lag adaptive filter (e.g. One-Euro). Strength only after the jitter numbers.
- **Calibration:** neutral + extremes per recording session as the working assumption (the camera position changes
  the neutral); the eye test's run-1 vs run-2 drift settles it.
- **Format:** the export keeps the raw ratios per eye plus the calibration in the meta file, so a recording can be
  re-calibrated later without re-tracking. Gap: no per-eye blendshape gaze columns (only combined `bs_gaze_x/y`) –
  add only if the eye test shows blendshapes beat landmarks per eye.

### 12.5 Live vs offline, timestamps

- Offline (Darts `session.mkv` → `analyze_video.py`, or `eye_test.py --video`) analyses **every** frame without time
  pressure (no drops), allows zero-phase smoothing and manual correction, and its `t_ms` are the file's own frame
  times (phase 1). That makes it the only route that can line up with AD-047: the live tracker records no video.
- VFR: phase 1 reads each frame's container time (`CAP_PROP_POS_MSEC`, tested on a VFR MKV built like Darts'). Caveat:
  Darts stamps frames on **arrival** (raw stream, no device PTS – E4); after a USB stall several frames arrive 1 ms
  apart (Q9550: 7 burst frames in 65.7 s), so their times are compressed, not wrong in order. `prepare_reference.py`
  makes the AD-047 copy CFR by repeating frames, keeping time positions, so a track lines up **by time** with the
  copy (frame = round(t · fps)), not by the original frame index. The start offset of the copy vs the MKV is not yet
  checked on a real clip (one ffprobe of both is enough).
- Export format: kept; no concrete problem found.

### 12.6 Provisional recommendation (to be replaced by the Q9550 numbers)

**B, with live as a rough preview** – the combination named in the brief: record (video + values), extract offline for
animation; the live tracker for checking the setup and rough control. Reasons today: live throughput on the Q9550 is
~16 fps with ~43 ms inference while the phone's decoding also costs CPU; offline needs no budget and gives every frame
time-aligned with AD-047. It becomes **A** if §12.3's live rows hold, **C** if horizontal d' per eye stays below 2 at
640×480 or L/R assignment fails.

### 12.7 Q9550 results, session 1 (Manu, 2026-12-17/18) – measured

Phone front camera portrait (480×640 or 720×1280), Darts service started by the tools, blendshapes on unless stated.
Darts preview window open in the main run, minimized from the "no window" run on (it costs the service ≈ 12 % CPU:
19 % → 6.5 %). CPU in % of the whole machine (4 cores); "total" = tracker process + capture service.

| Run | Results/s | Inference ms (mean) | PC latency p50 / p95 ms | Tracker CPU | Service CPU | Total | System | Eye width px |
|---|---|---|---|---|---|---|---|---|
| 640, VIDEO, window | 17.1 | 44.1 | 64 / 80 | 26 | 19 (preview open) | 45 | 66 | 21.6 |
| 480×360 (PC scaled), VIDEO | 16.1 | 44.0 | 63 / 79 | 24 | 19 | 44 | 57 | 16.2 |
| 320×240 (PC scaled), VIDEO | 16.1 | 43.9 | 61 / 78 | 20 | 19 | 39 | 51 | 10.8 |
| 640, LIVE_STREAM | 26.0 | (async) | 62 / 80 | 41 | 21 | 61 | 79 | 21.5 |
| 640, VIDEO, no window | 21.0 | 44.0 | 62 / 80 | 27 | 6.5 | 33 | 47 | 20.0 |
| 640, VIDEO, blendshapes off | 16.7 | 42.1 | 61 / 78 | 27 | 6.4 | 33 | 48 | 21.3 |
| 1280×720, VIDEO | 14.5 | 43.2 | 69 / 84 | 28 | 16 | 45 | 56 | 47.6 |
| 1280×720, LIVE_STREAM | 24.6 | (async) | 65 / 83 | 55 | 18 | 73 | 86 | 47.6 |
| 640, phone 15 fps, VIDEO | 15.0 (2 % drops) | 41.7 | 43 / 47 | 21 | 4.4 | 26 | 35 | 21.7 |
| **Soak 10 min**, 640, LIVE_STREAM | 28.1 | (async) | 58 / 75 | 42 | 6.7 | 49 | 60 | 22.2 |

- **Camera latency (flash test, 640 @ 30 fps):** screen → frame on the PC median 156 ms, p95 192 ms (23 of 24 toggles;
  includes monitor and half a frame interval). The service's capture clock and Python's `perf_counter` are the same
  clock (offset −1.5 ms, spread 0.45 ms). Live total ≈ 156 + 60 ≈ **220 ms** behind the face.
- **Size:** inference is fixed at ≈ 44 ms (fixed face crop); smaller images only lose eye pixels (below the 18 px
  validity at 480×360 and 320×240 with this camera distance). 1280×720 doubles the eye width at the same inference
  cost; it costs ≈ 9 ms of capture/convert per frame and ≈ 14 points CPU in LIVE_STREAM.
- **Mode:** LIVE_STREAM gives 26–28 results/s instead of 17 at the same PC latency (MediaPipe pipelines internally),
  for ≈ +15 points CPU. The tracker window costs ≈ 10 ms per frame in VIDEO (17 → 21 /s).
- **Blendshapes** cost 2 ms per frame: keep them.
- **Phone at 15 fps:** every frame processed, lowest CPU (26 % total), PC latency 43 ms; but a blink (≈ 100–150 ms)
  spans only 1–2 frames, and the camera latency at 15 fps was not measured.
- **Soak:** no slowdown over 10 min (every 30-s window 29.8–29.9 fps, results 28.1/s, inference submit cost flat),
  face found in 99.8 % of frames, 26 phone frames dropped of ≈ 17 950. Tracker RSS 140 → 164 MB (max) during the run –
  small; to watch in longer recordings, not a problem at this size.
- Live budget with the preview minimized: 640 LIVE_STREAM leaves ≈ 40 % of the machine; whether that is enough for
  Mirai at the same time is not measured.

### 12.8 Q9550 results, session 2 – eye test (Manu, 2026-12-18) – measured

**Protocol change first.** The timed protocol (2–3 s to get there, one beep) was not doable: the person cannot read
the next instruction while looking away, and the pace was too fast. `eye_test.py` is now self-paced (6c78470): each
step waits for the space bar, then 2–3 s to get there, one high tone = recording, two low tones = done; W redoes the
last step. Only running steps are recorded; their real times go to `times.json` version 3 (`plan`), which the
re-analysis uses. In the data the gaze is already settled in the first recorded frame of each step.

Two runs, phone front camera portrait, preview minimized. They differ in more than the size:

- **Run 1:** 1280×720 (portrait 720×1280), glasses on, 68 cm from a 52 cm wide screen.
- **Run 2:** 640×480 (480×640), glasses off, closer (58 cm), phone more centred above the screen.

- **Run 3:** as run 2, but the phone **lower** (about eye height instead of above the screen), ≈ 56 cm; live only.

Runs 1 and 2 were re-analysed offline at every recorded frame and at the smaller sizes, from the same frames.

| Run / size | Mode | Eye px | d' center→left | d' center→half left | d' up↔down | Yaw residual | Pitch residual | gaze_y drift (end) | Jump p50 ms |
|---|---|---|---|---|---|---|---|---|---|
| 1 / 720×1280 | live 15.6/s | 42.0 | 7.4 | 20.4 | 12.1 | 0.096 | 0.404 | −0.16 (center3) | 452 |
| 1 / 720×1280 | offline | 42.0 | 8.1 | 23.4 | 11.1 | 0.088 | 0.405 | −0.15 (center3) | 414 |
| 1 / 480×640 | offline | 27.4 | 9.5 | 23.5 | 16.9 | 0.126 | 0.272 | +0.32 | 404 |
| 1 / 360×480 | offline | 20.2 | 9.1 | 24.0 | 16.2 | 0.123 | 0.245 | +0.28 | 404 |
| 1 / 240×320 | offline | 13.1 | 9.6 | 12.4 | 10.6 | 0.117 | 0.211 | +0.15 | 414 |
| 2 / 480×640 | live 18.4/s | 25.3 | 19.0 | 34.6 | 13.6 | 0.038 | 0.075 | −0.18 | 365 |
| 2 / 480×640 | offline | 25.2 | 18.2 | 35.3 | 16.5 | 0.033 | 0.083 | −0.17 | 337 |
| 2 / 360×480 | offline | 18.8 | 21.2 | 38.5 | 18.6 | 0.031 | 0.085 | −0.17 | 337 |
| 2 / 240×320 | offline | 12.4 | 19.3 | 35.8 | 11.6 | 0.038 | 0.077 | −0.18 | 337 |
| 3 / 480×640, camera low | live 18.4/s | 25.3 | 16.5 | 21.9 | 31.4 | 0.033 | 0.190 (44.8° nod) | +0.12 | 354 |

Landmark gaze, calibrated units (±1 = the person's own extremes). Yaw/pitch residual = gaze std left after a linear fit
to head angle in the sweeps (eyes on the camera). Jump = target jump → gaze half-way, includes human reaction time.

**Findings**

1. **Image size matters little.** Within one recording, 480×640 → 240×320 barely changes separation or head
   residuals, and 1280×720 is not better than 640×480 (run 1). Even at 12–13 px eye width all directions separate
   with d' > 10. The 18 px validity gate (`gaze ok` = 0 % at 240×320) is therefore too strict for a frontal, still
   head; this corrects the §12.7 note that smaller sizes are useless. Margin under head turns, distance and poor
   light is not measured.
2. **Run 2 is clearly better than run 1, and not because of the size:** run 1 re-analysed at 480×640 still has
   3–4× the head residuals of run 2. Glasses, distance, camera position and practice all changed between the runs, so
   the cause is open (glasses suspected, not shown). A run with glasses at run 2's position would settle it.
3. **Live ≈ offline in accuracy** at the same size (d' within ≈ 10 %, same residuals). Offline adds every frame
   (30/s instead of 16–18/s): finer timing (jump p50 337 vs 365 ms), smoothing, no drops – not more accuracy.
4. **Horizontal: meets §12.3.** Each eye alone separates left↔right with d' 11–27; signs per eye correct in every
   run and size; repeat ≤ 15 % (run 1 "left" 13–15 %, borderline); half-left/half-right are clean steps.
5. **Vertical: does not meet §12.3 yet.**
   - Lids leak into landmark `gaze_y`: run 1 "wide" reads −0.74 (like looking down), half-closed +0.33. Blendshape
     `gaze_y` leaks less (wide −0.24), but a full up look only reaches +0.15.
   - Looking down closes the lids to 0.33 (run 1) and 0.70–0.86 (run 2, camera above the eyes), so the validity gate
     drops 64–100 % of the down frames.
   - Every blink throws `gaze_y` by 1.0–1.8 units (gaze_x stays ≤ 0.2): a hold during blinks is required.
   - Neutral `gaze_y` drifts 0.15–0.32 within a run (gaze_x ≤ 0.06). In run 2 head pitch moved from −3° to −7° at
     the same time, so part of it is head leak.
6. **Head turn with the eyes on the camera.** Yaw: −0.013 to −0.02 gaze units per degree (landmarks), −0.03
   (blendshapes), linear (R² 0.9–0.97 in run 2). *Correction (same day):* with ≈ 50–55 °/unit (finding 9) the landmark
   value is ≈ −0.9 to −1.0 ° of eye per ° of head – the eyes really turning against the head to stay on the camera.
   The landmark gaze is the eye in the head, which is what the gaze pad wants; it is not a leak to compensate.
   Blendshapes overshoot (≈ −1.7 °/°). Pitch: blendshapes linear (R² 0.95), landmarks not (R² 0.04–0.6).
7. **Lids and blinks:** 3 of 3 blinks counted in every run and size; wink side correct everywhere; blendshape
   `...Left` = the subject's left eye (confirmed).
8. **Not conclusive with this single test person:** convergence (nose step) and wink independence (the open eye
   closes by 40–70 % of the winking eye). Repeat with a second person before using vergence or independent winks.
9. **Degrees per unit** spread 45–69 °/unit across runs and methods: not a stable constant yet; the pad gain stays a
   manual setting for now.
10. **Calibration per session confirmed:** neutral side values match between runs (L 0.045/0.051, R 0.131/0.151), the
    extremes do not (different distance).

11. **Camera height (run 3 vs run 2): the lower camera fixes the down look.** Lid closure on a down look 0.29
    instead of 0.70, frames valid 100 % instead of 36 %, d' up↔down 31 instead of 14 (center→up 18 vs 7). Neutral
    `gaze_y` drift stays within ≈ 0.1. Not fixed: blink spikes (`gaze_y` 1.5), lids still leak (wide −0.73,
    half-closed +0.26), blendshape up look still only +0.08.
12. **Horizontal → vertical cross-talk (all runs):** a full left look reads `gaze_y` +0.5…+0.6, right −0.03…−0.4,
    half-left +0.8 in run 3, and the static head turns ±0.6. Because `gaze_y` is normalized by the small vertical
    range, a slight tilt between the eye's own axes and the eye-corner line (or the iris arc) shows up large. Proposed
    fix (not built): calibrate a linear cross term from the left/right steps (2×2 instead of per-axis scaling).

**Consequences for §12.4 / §12.6 (proposal, not decided):** horizontal gaze is usable live at 640×480 or even
480×360. Vertical gaze needs a blink hold (and a look at the pitch coupling) before it drives the pad, the camera at eye height
(run 3), and a cross-term calibration. Since live and offline agree in
accuracy, "A for horizontal, offline for the final take" is open as an option.

**Manu's own impression in the tracker (step 5, 2026-12-18, his words, German):** „Mein Eindruck ist besser, als das
manche Messungen vermuten lassen. Aufgerissene Augen wirken wie aufgerissen (auch das Blendshape). Blinzeln wirkt wie
blinzeln (wobei ich ja für ganz kurze Zeit natürlich nichts sehe, da passiert wohl der Sprung). Live ist schwieriger
als eigener Praxistest, da ich ja ständig vom Bildschirm weggucke und den Tracker dabei nicht sehen kann.“
Follow-up wish from the same note: scrub back through the last 2–3 s of tracking (ideally together with the Darts ring
buffer) to see what the tracker did while he looked away – feasibility open.

### 12.9 Praxistest 1 – tracked eyes as keys in Mirai (built 2026-12-18, Manu: „Machen wir so“)

No "Mirai light": Mirai already keys the gaze pad and the per-eye lids (AD-046 §15) and shows a video behind the camera
(AD-047), so a lab would rebuild app capabilities. `track_to_keys.py` (this folder, runs with Mirai's Python, no `src/`
change) writes the §12.4 mapping as Core `Animation` tracks into a copy of a saved scene: `gaze yaw` (`--pitch` adds
`pitch`), and `lid (eye, blink)` for each eye bone with a lid control and a side token ("L" = viewer's left, AD-048
addendum). The gaze is held while a lid is closed or the frame is invalid (±2 frames), then a 3-frame average; keys
linear, reduced to 0.3° / 2 % (`--every-frame` keeps all). Checked headless: the written scene loads through
`Application`, and `set_animation_frame` shows the expected yaw, the blink on both lids and a wink on one lid
(synthetic track on `Gollum_Head_09_rigging_02` with both lid controls assigned). Mirai plays video and animation
separately (AD-047 §15); a synced comparison would be a product change. Steps for Manu: README „Praxistest 1“.
`PROVISIONAL`: gains 35° / 20°, lid range 0.10–0.85 closure, start frame 1 = video frame 0.

**Manu's verdict on the first real run (2026-12-18, Gollum_Head_14, his words, German):** „Das wirkt schon gar nicht so
schlecht. Das Blinzeln wirkt teilweise noch recht flackernd oder ein Auge geht mal nur halb statt ganz. Hoch und runter
Blick fehlen natürlich noch. Die schnellen Blicksakkaden werden nicht immer sauber erfasst, aber das ist einfach auch
die Grenze bei den FPS, die wir zur Verfügung haben. […] Um die Lider herum ist alles noch sehr statisch, was allerdings
an der noch nicht fertigen Weight-Painting- und Morph-Deformation liegt.“ That run needed two fixes first: the
portrait video was squashed by `--res` (db9ae38) and the export's 18 px gate was replaced (e5c6472); gaze held in 16 %
of the frames (closed lids only), yaw −44…+37°.

### 12.10 Praxistest 2 – tracked jaw as keys in Mirai (built 2026-12-19, Manu: „OK, starten wir mit dem Kiefer“)

Order of the next regions (agent's proposal 2026-12-19, Manu chose to start with the jaw): Mirai keys only `jaw.open`,
`lid`, `gaze` and `morph` (`src/mirai/animation/channels.py`). The jaw needs no product change; the head (bone `Hals`)
has no animation kind (AD-046 option D rejected bone keys for slider-driven bones, a free head bone is a new case), and
brows / mouth shapes need sculpted morphs first. The head pose is already the reference frame of the gaze (§12.8).

Built (experiment only, no `src/` change):
- `gaze.mouth_values`: from the 3-D landmarks (z on the x scale), as ratios of the outer-eye-corner span (33-263):
  `jaw` = chin (152) to nose bridge (168), `lips` = inner lip gap (13-14). Exported as `jaw_lm`, `lips_lm` beside the
  existing `jaw_open` (MediaPipe blendshape) — an additive column change of `mirai-face-track/0`; older CSVs still read.
- `track_to_keys.py --jaw blendshape|chin|lips|off` (default `blendshape`): `jaw.open (bone,)` keys in whole percent on
  every jaw control of the rig; no face → hold; `--jaw-smooth` (default off); same key reduction as the lids. Mapping
  `PROVISIONAL`: blendshape 0.05 → 0 %, 0.60 → 100 %; chin / lips auto-range from the take (5th / 99th percentile),
  overridable with `--jaw-closed` / `--jaw-open`, values printed. A jaw control without a captured open pose gets
  keys and a warning.
- Tests: `test_jaw_keys` (three sources on a synthetic opening, the repo's Gollum rig with a jaw control added),
  `test_jaw_off_and_missing`, `test_mouth_values_ratios_and_scale`; folder suite 51 passed (mediapipe venv, Linux).

Container check on MediaPipe's test portrait [C], not evidence of quality: resolution-independent (half size: jaw 1.538
vs 1.524); image roll ±15° moves `jaw` by about −4 %, `lips` by +4 %; a crude warp that stretches the lower face
raises `lips` (0.165 → 0.227) and `jawOpen` (0.12 → 0.26) but not `jaw` (1.52 → 1.52) — the warp is no real jaw drop,
so the chin variant is untested until Manu's take. The portrait's closed-ish smile already reads `jawOpen` 0.12, so
the blendshape's 0 % point may need raising. Steps for Manu: README „Praxistest 2“.

### 12.11 The whole face mesh into Mirai (built 2026-12-19, Manu's task „MediaPipe Animated Face Mesh“)

Not a retargeting step: the complete 478-landmark geometry of every frame is exported (`face_mesh_export.py`,
`<name>.facemesh.npz`, schema `mirai-face-mesh/1`) and shown in Mirai as an animated 3-D reference that follows the
video's time, with „Bild einfrieren“ into a normal mesh object. Architecture, format, conventions, tests and the
Praxistest: [AD-050](../architecture/AD-050-FACE-MESH-REFERENCE.md). Finding on the way: real MediaPipe on rendered
images of its own canonical face confirms the z convention (smaller = closer, slope 0.7–0.84 against the projected
ground truth, r = 0.94) and the matrix axes (rotation error 10–15°) - AD-050 §3, §9.
