# Video reference spike (libmpv render API → own FBO → AD-042 backdrop)

Type B research spike, 2026-12-09. Question: can libmpv give a responsive, frame-accurate video reference behind
Mirai's viewport on the reference PC (Q9550 / 9800 GTX, GL 3.3) without hurting modelling? Isolated: nothing in
`src/` changed, no new dependency in `requirements*.txt`.

- Report, findings, container numbers, integration proposal: [`docs/research/VIDEO_REFERENCE_SPIKE_2026-12-09.md`](../../docs/research/VIDEO_REFERENCE_SPIKE_2026-12-09.md)
- Backdrop architecture it plugs into: [`docs/architecture/AD-042-LIKENESS-CAMERA-M1.md`](../../docs/architecture/AD-042-LIKENESS-CAMERA-M1.md), `src/viewport/backdrop.py`, `src/viewport/backdrop_pass.py`
- Reference PC: [`docs/architecture/REFERENCE_HARDWARE.md`](../../docs/architecture/REFERENCE_HARDWARE.md)
- Status: done; reference-PC run 2026-12-10 (below). **Promoted 2026-12-10** into `src/mirai/media/` by [AD-047](../../docs/architecture/AD-047-VIDEO-REFERENCE-BACKDROP.md); this folder stays the research tool (viewer, benchmarks, `prepare_reference.py`).

## Files

| File | What it is |
|---|---|
| `mpv_gl.py` | ctypes binding of the documented libmpv C API (client.h, render.h, render_gl.h) and `VideoSource`: mpv renders into a texture + FBO the app owns; all on the GL/UI thread, async commands, non-blocking render, GL state saved/restored. `python mpv_gl.py` = step 0: does the DLL load on this CPU |
| `framecode.py` | the machine-readable frame number burnt into every test frame (2 rows of cells, the second inverted; a bad read is `None`, never a wrong number) |
| `make_test_clips.py` | test footage with frame codes: 720p30 / 1080p30 / 1080p24 (+ `--uhd` 2160p30) × H.264 GOP 250 / GOP 12 / all-intra, MJPEG, FFV1, and a VFR clip; `clips/manifest.json` holds the encode parameters, sizes and the VFR timestamps |
| `bench_video.py` | per clip: load, `frame-step` / `frame-back-step`, ±1 by exact seek to the frame's time, random exact / keyframe seeks, pause-resume consistency, three timeline-drag strategies, real-time playback (tick, drops, CPU split main / mpv threads, RSS, VRAM by NVX) - every "correct" checked by reading the frame code back from the FBO |
| `bench_mirai.py` | scenarios A-J: the video as the production `BackdropPass`'s texture behind Gollum_Head_05 in the real `Application`/`Viewport` - paused, playing 720p / 1080p, stepping, scrubbing, while orbiting, during a stroke stand-in, closed (+ open/close cycles); also reads the window back to prove the video arrives upright through the backdrop pass |
| `viewer.py` | the interactive prototype: play/pause, ±1 frame, ±10, timeline drag (3 scrub modes, `M`), frame code (`C`), HUD with timings; drop a file onto the window |
| `prepare_reference.py` | makes the recommended working copy of real footage (CFR, ≤ 1080 lines, H.264 all-intra or short GOP, no audio) |
| `summarize.py` | Markdown tables from the JSON results (for a `RESULTS_*.md`) |
| `tests/test_framecode.py` | the frame code round-trips and never misreads a flipped, mirrored or blended code (`pytest experiments/video_reference_spike/tests`) |
| `spike_common.py` | statistics, RSS / VRAM / CPU meters, FBO frame-code read-back, the machine header |

`clips/`, `libmpv/` and `results_*.json` (fresh runs) are git-ignored; `results/` holds the committed container run.

## Reference-PC result (2026-12-10)

Measured on Manu's Q9550 / 9800 GTX, raw output in `results/reference_pc_2026-12-10_*.txt`, tables in the report §13.
For the viewer or any further run use `--vd-threads 2`: mpv's default (all cores) starved Mirai's main thread during
back steps and scrubs (frame p95 42 ms); two decoder threads keep it at 13–14 ms. `dxva2-copy` is slower than
software decoding on this GPU. JSON results are named `results[_mirai]_<host>_<date>_<hwdec>_t<threads>.json`.

## Reading the numbers

Container runs use llvmpipe (software GL) on a 4-core Xeon with AVX2: GPU, upload and frame times there are **not**
representative, decode times are optimistic. The container proves function and correctness (which frame is shown);
the reference PC decides speed. Every output starts with the machine, GL renderer, libmpv build and commit.

## Auf dem Referenz-PC ausführen (Manu)

Einmalig vorbereiten (PowerShell im Repo-Ordner, Branch `claude/video-reference-spike`):

1. **libmpv holen:** <https://sourceforge.net/projects/mpv-player-windows/files/libmpv/> → die neueste Datei
   `mpv-dev-x86_64-JJJJMMTT-git-….7z` (≈ 32 MB). **Nicht** die Datei mit `-v3` im Namen (die braucht AVX2, das der
   Q9550 nicht hat) und nicht `i686`/`aarch64`. Mit 7-Zip entpacken und **nur** `libmpv-2.dll` nach
   `experiments\video_reference_spike\libmpv\libmpv-2.dll` kopieren (Ordner anlegen; er ist git-ignoriert).
   **Dazu `vulkan-1.dll`:** `libmpv-2.dll` braucht beim Laden den Vulkan-Loader, den der Treiber der 9800 GTX nicht
   mitbringt (geprüft an der Import-Tabelle des Builds vom 2026-11-08). Auf <https://vulkan.lunarg.com/sdk/home> unter
   Windows den **Runtime-Zip** (`VulkanRT-X64-…-Components.zip`) laden, daraus `x64\vulkan-1.dll` in denselben Ordner
   `libmpv\` legen. Mirai benutzt Vulkan nicht; die Datei muss nur vorhanden sein.
2. **Prüfen, ob die DLL auf dem Q9550 läuft:**
   `python experiments\video_reference_spike\mpv_gl.py`
   → eine Zeile `mpv … (client API …)`. Schlägt das Laden fehl, zeigt das Skript selbst, welche DLL fehlt
   (`--diagnose`). Stürzt Python ohne Meldung ab oder kommt „illegal instruction“ /
   `0xc000001d`, läuft dieser Build nicht auf dem Q9550: Ausgabe/Fehler mitschicken, nicht weiter.
3. **ffmpeg holen** (nur für die Testvideos): <https://www.gyan.dev/ffmpeg/builds/> → `ffmpeg-release-essentials.zip`,
   entpacken, z. B. nach `C:\ffmpeg`. Dann:
   `python experiments\video_reference_spike\make_test_clips.py --ffmpeg C:\ffmpeg\bin\ffmpeg.exe`
   (dauert auf dem Q9550 geschätzt 10–20 min, ≈ 600 MB in `clips\`). Läuft ffmpeg nicht: Bescheid geben, dann gibt es
   die Clips als Download.
4. NVIDIA-Systemsteuerung: Energieverwaltung „Maximale Leistung bevorzugen“ (wie bei `probe_lookdev.py`).

Messen (jeweils die ganze Textausgabe zurückschicken):

```powershell
python experiments\video_reference_spike\bench_video.py > video_sw.txt
python experiments\video_reference_spike\bench_mirai.py > mirai_sw.txt
python experiments\video_reference_spike\bench_video.py --hwdec dxva2-copy --clips 1080p30_h264_gop12.mp4 1080p30_h264_intra.mp4 720p30_h264_intra.mp4 > video_dxva2.txt
python experiments\video_reference_spike\bench_mirai.py --hwdec dxva2-copy > mirai_dxva2.txt
python experiments\video_reference_spike\bench_mirai.py --vd-threads 2 > mirai_sw_2threads.txt
```

Jeder Lauf schreibt zusätzlich eine `results_*.json` in den Spike-Ordner; `python experiments\video_reference_spike\summarize.py <datei>.json`
macht daraus die Tabellen für die Ergebnisdatei. Die `.txt`- und `.json`-Dateien bitte mitschicken (oder committen).

`bench_video.py` braucht für alle Clips etwa 30–45 min; schneller: `--quick`. Optional `pip install psutil` für die
Last pro Kern (kein Projekt-Paket, nur für diese Messung).

Praxistest (10 min, danach ein Satz Urteil):

```powershell
python experiments\video_reference_spike\viewer.py experiments\video_reference_spike\clips\720p30_h264_intra.mp4
python experiments\video_reference_spike\prepare_reference.py C:\pfad\zu\deinem_gesicht.mp4
python experiments\video_reference_spike\viewer.py C:\pfad\zu\deinem_gesicht_ref_1080p30_g1.mp4
```

- Pfeil rechts/links halten: fühlt sich das Bild-für-Bild-Gehen direkt an? Gleich in beide Richtungen?
- Unten auf der Zeitleiste ziehen, mit `M` die drei Scrub-Arten vergleichen: welche ist angenehm?
- Das gleiche mit dem Original deines Handyvideos (ohne `prepare_reference.py`): merkst du einen Unterschied?
