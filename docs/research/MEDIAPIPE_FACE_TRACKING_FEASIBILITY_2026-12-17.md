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

**Was du tun musst:** Schritte 1–6 in der [Experiment-README](../../experiments/face_tracking_mediapipe/README.md)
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
