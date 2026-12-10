# Video reference backdrop — libmpv feasibility and performance spike (2026-12-09)

> **Status:** research spike (Type B), experiments only. Baseline `main` @ `256b518`; branch
> `claude/video-reference-spike`. No change to `src/`, no new dependency, no AD. Container run 2026-12-09 and
> **reference-PC run 2026-12-10** (Manu; §13). Result: **Go** for the smallest integration in §8, with software
> decoding limited to two decoder threads and H.264 all-intra CFR working copies. Promotion is Manu's decision.
> **Promoted 2026-12-10** (Manu: „bauen“): [AD-047](../architecture/AD-047-VIDEO-REFERENCE-BACKDROP.md) — `src/mirai/media/`.

## Kurzfassung für Manu (Deutsch)

Gemessen auf deinem PC (Q9550 / 9800 GTX, 2026-12-10; §13), nicht geschätzt:

- **Es funktioniert.** libmpv (Build 2026-11-08, mpv 0.42) läuft auf dem Q9550, sobald `vulkan-1.dll` danebenliegt.
  Das Video landet direkt in einer Mirai-eigenen Textur und erscheint über die vorhandene Foto-Zeichnung aus AD-042
  aufrecht hinter dem Modell – ohne ANGLE, ohne NumPy-Umweg.
- **Bildgenau, ohne Ausnahme:** 15 Clips, jeder Schritt vor/zurück, jeder exakte Sprung, jedes Loslassen der
  Zeitleiste zeigte genau das richtige Bild (0 Fehler, geprüft an der eingebrannten Bildnummer). Der
  MJPEG-Rückwärtsfehler aus dem Container (mpv 0.37) tritt mit mpv 0.42 nicht mehr auf.
- **Wie direkt fühlt sich Bild für Bild an?** Mit H.264 All-Intra: **≈ 14 ms (720p) bzw. 25 ms (1080p)** pro Bild in
  beide Richtungen (p95 18 / 33 ms). Zeitleiste ziehen: 720p zeigt 60 Bilder/s, 1 Bild hinter der Maus; 1080p
  38 Bilder/s, 3–5 Bilder dahinter; nach dem Loslassen steht das exakte Bild nach 14–60 ms. Eine normale
  Download-Datei (GOP 250) braucht zurück **0,4 s (720p) bis 0,9 s (1080p)** pro Bild – darum die Arbeitskopie.
- **Mirai bleibt flüssig:** ein pausiertes Video kostet so viel wie ein Foto (+1 ms); abspielen, drehen und
  „sculpten“ zugleich bleibt unter 16,7 ms pro Bild (p95 ≈ 15,5 ms; ohne Video ≈ 10 ms). Die 9800 GTX zeichnet den
  Hintergrund in +0,14 ms; mpv braucht 1,3 ms (720p) bzw. 2,5 ms (1080p) pro neuem Videobild, 6 bzw. 12 MB
  Grafikspeicher. Ein Haken: Rückwärtsschritte und Scrubben belegten mit mpvs Standard (alle Kerne dekodieren) den
  Q9550 so, dass Mirai bis 42 ms ruckelte – **mit 2 Dekoder-Threads** (`--vd-threads 2`) bleibt es bei 13–14 ms.
- **Hardware-Dekodierung (`dxva2-copy`) lohnt nicht:** 4–8× langsamere Schritte, +50–70 MB Grafikspeicher, kaum
  CPU gespart. Software-Dekodierung ist die Wahl.
- **Empfohlenes Format:** H.264 All-Intra, feste Bildrate, 720p (1080p geht auch). `prepare_reference.py` macht die
  Kopie aus deinem Video. MJPEG wäre genauso schnell, aber 3× so groß.
- **Ist mpv die richtige Wahl?** Ja. Offen bleiben nur die Lizenzfrage vor einer Weitergabe von Mirai (GPL-Build)
  und dein Praxistest mit dem Viewer und deinem eigenen Gesichtsvideo.
- **Was die Produktion bräuchte:** ein Feld „fremde Textur“ an der Backdrop-Naht, ein kleines Video-Modul (die
  Spike-Bindung aufgeräumt, 2 Dekoder-Threads), im Kamera-Panel „Video laden“ mit Play / ±1 Bild / Zeitleiste; nur
  für die Sitzung, nichts in der Szene, kein Undo. Vorher eine AD (deine Freigabe).

## 1. What exists (M1)

- **AD-042** draws one still photo per camera through `viewport.backdrop.Backdrop` (gate, passepartout, an RGBA
  `image` with an `image_serial`, four NDC corners, opacity, placement `behind` / `front`, wipe) and
  `viewport.backdrop_pass.BackdropPass` (one program, `gl_VertexID` quad, one RGBA8 texture, uploaded **once per
  serial** in `_upload()`, which flips the rows to GL order; GL state saved / restored in `_SavedState`).
- `Viewport.render()` draws the image behind every mesh (`_draw_backdrop_image()`), or in front after the
  under-highlight overlays, then the outline, then gate and passepartout; LookDev draws it behind too and keys its
  stored frame on `_backdrop_signature()` (image serial, corners, opacity, placement, wipe; AD-040 §15.2).
- `Application._push_backdrop()` builds the `Backdrop` from the `LikenessSession` (the room owns the session since the
  AD-027 split); photo loading decodes on the tick (`pending_photo`) and uploads on the next frame.
- Nothing video-related existed; nothing was tried or rejected before. `_upload()` is the wrong per-frame path (it
  builds a NumPy array, flips it on the CPU and re-creates the texture), as the brief says.

## 2. What the spike built

`experiments/video_reference_spike/` ([README](../../experiments/video_reference_spike/README.md)): a ctypes binding
of the documented libmpv C API only (no wrapper package), `VideoSource` (texture + FBO owned by the app), test footage
with a burnt-in, self-checking frame code, two benchmarks (`bench_video.py`: accuracy / latency / playback per clip;
`bench_mirai.py`: scenarios A–J with the real `Application` and `Viewport`), the interactive `viewer.py`,
`prepare_reference.py` (working copy) and `summarize.py` (tables for a results file).

## 3. libmpv OpenGL render API — integration analysis

Sources: `include/mpv/render.h`, `render_gl.h`, `client.h` (mpv master, fetched 2026-12-09), `DOCS/man/input.rst`,
`options.rst`. (The brief's links point at `include/render*.h`; the headers now live in `include/mpv/`.)

| Question | Finding | How established |
|---|---|---|
| Render into a Mirai-owned FBO? | Yes. `MPV_RENDER_PARAM_OPENGL_FBO` takes any complete, colour-renderable FBO + size + internal format. The spike allocates an RGBA8 texture, attaches it, passes `{fbo, w, h, GL_RGBA8}` | built, container |
| CPU readback / full RGBA upload per frame? | No readback, no NumPy. **But** with software decoding mpv itself uploads the decoded YUV planes (1.5 B/px for 4:2:0: 1.4 MB at 720p, 3.1 MB at 1080p) inside the render call and converts YUV → RGB on the GPU. Avoiding *any* RAM → VRAM transfer needs direct hardware decoding, which on Windows needs ANGLE (below) | header + measured call timings |
| GL version / context | "OpenGL desktop 2.1 or later (preferably core profile compatible to 3.2)". Pyglet's 3.3 core context works; mpv gets its function pointers from a `get_proc_address` callback (WGL: `wglGetProcAddress`, falling back to `opengl32.dll` for GL 1.1 entry points — implemented) | header; built (GLX in container) |
| Orientation | With `MPV_RENDER_PARAM_FLIP_Y = 1` the texture is GL-oriented (row 0 = image bottom), i.e. the convention `BackdropPass._upload()` produces for a photo. Verified twice: frame code read from the FBO's top rows, and the window read back through the production `BackdropPass` (`bench_mirai.py`, "orientation … upright, ok") | measured, container |
| Synchronisation | The update callback (mpv thread) only sets a flag. On the GL thread, once per tick: `mpv_render_context_update()`; only if it reports `MPV_RENDER_UPDATE_FRAME` is `mpv_render_context_render()` called. The render is issued before `Viewport.render()` on the same context, so GL's in-order execution makes the backdrop sample the new frame — no fence needed with one context | built |
| GL state | mpv expects and leaves "reasonable defaults". The spike snapshots and restores 30 states around every call (FBO bindings, viewport, scissor, program, VAO, buffers, pixel-store, blend, masks, caps, 4 texture units + samplers). Note: mpv's renderer uses its own `GL_TIME_ELAPSED` queries, so a caller cannot wrap the render call in one (GL_INVALID_OPERATION, observed); the spike times it with `GL_TIMESTAMP` pairs | built; observed |
| Resources | Create: `mpv_create` → options → `mpv_initialize` → `mpv_render_context_create` (GL current). Free: `mpv_render_context_free` (GL current, before the core) → `mpv_terminate_destroy` → delete FBO + texture. Release measured 3–200 ms (200 ms when playing: the core joins its threads) | built, measured |
| Resolution change | On a new `dwidth` / `dheight` (property observer) the texture + FBO are re-allocated before the next render; the backdrop takes the new texture name each frame. `max_size` optionally caps the texture (mpv scales on the GPU) | built; not exercised with a mid-stream change |
| Renderer | Newer libmpv (client API ≥ 2.7) defaults the render API to `gpu-next` (libplacebo). The spike asks for `gpu` + `profile=fast` (bilinear, no dithering) — cheapest on GL 3.3; `--renderer gpu-next` to compare | header |

### 3.1 Threading (brief §3C)

- **Commands from the UI thread:** yes, but only `mpv_command_async` (the spike never calls a blocking command while
  the core may be waiting for the renderer). Properties arrive by `mpv_observe_property` + `mpv_wait_event(h, 0)`.
  This is the mpv-examples `sdl` pattern: render thread = UI thread.
- **Where the render call happens:** on the thread owning pyglet's context, in the app tick, only when a new frame is
  flagged. With `MPV_RENDER_PARAM_BLOCK_FOR_TARGET_TIME = 0` and `video-timing-offset=0` it never sleeps (A/V sync is
  irrelevant: no audio, `audio=no`).
- **Does it block until a frame is available?** No: without a flagged frame the spike does not call it at all.
  Measured wall time of the call in the container: p50 ≈ 1–2 ms, p95 ≤ 8 ms (llvmpipe — the upload cost on the
  9800 GTX must be measured).
- **Update callback → pyglet redraw:** the callback runs on an mpv thread; it sets a `threading.Event` only (a Python
  callback briefly takes the GIL — harmless at ≤ 60 calls/s). Mirai's tick already runs at a fixed rate, so polling
  the flag each tick suffices; no `pyglet.app` wake-up needed.
- **A dedicated render thread** would need a second, shared GL context (WGL share lists), a fence or `glFinish`
  between contexts, and render.h's stricter rules (no normal libmpv calls on that thread). Not needed unless the
  reference PC shows the render call itself above ~2 ms; not built (brief: start simple).
- **Can a stall reach Mirai's input?** Decoding, demuxing and seeking run on mpv's threads; the UI thread only pays the
  render call for a *new* frame and the event pump. The one blocking call left in the spike is
  `mpv_get_property_string` (used in measurements, not in the frame loop).

### 3.2 Windows (brief §3B)

- render_gl.h: hardware decoding through this API on Windows requires **ANGLE** ("although in theory GL/DX interop
  could be used"). Mirai's pyglet context is plain WGL, so **direct** hwdec (decoded surfaces staying in VRAM) is not
  available. Switching Mirai to ANGLE (GLES on D3D11) is out of question.
- **Software decoding works with the normal WGL context** (that is all the render API needs: a current GL ≥ 2.1
  context and `get_proc_address`). Verified in the container with GLX; the same code path runs on WGL — the
  reference-PC run confirms it.
- **Copy-back hardware decoding** (`hwdec=dxva2-copy` / `d3d11va-copy` / `auto-copy`) works with any GL context:
  the GPU decodes, frames come back to RAM, mpv uploads them like software frames. It saves CPU decode at the cost of a
  readback. The 9800 GTX (VP2) has a DXVA2 H.264 decoder; whether driver 342.01 on Windows 10 exposes it to mpv, and
  whether `d3d11va` works on that D3D10-class GPU, is **unknown** — `bench_*.py --hwdec dxva2-copy` answers it.
  Newer mpv also has a D3D11 render backend (`render_d3d11.h`), irrelevant for a GL viewport.

## 4. Test footage

`make_test_clips.py`: a NumPy picture (moving gradients, a drifting fine-line pattern, a moving textured disc, the
frame code + 7-segment digits) rendered once per resolution / rate into a lossless FFV1 master, every variant encoded
from it — the variants differ only in codec settings. 20 s each, CFR unless noted. ffmpeg 6.1.1 (container).

| Variant | ffmpeg video args |
|---|---|
| `h264_gop250` (normal download) | `libx264 -preset medium -crf 20 -g 250 -bf 3 -pix_fmt yuv420p -movflags +faststart` |
| `h264_gop12` (short GOP) | same, `-g 12 -keyint_min 12 -sc_threshold 0 -bf 2` |
| `h264_intra` (all-intra) | same, `-g 1 -bf 0` |
| `mjpeg` (in MKV) | `mjpeg -q:v 3 -pix_fmt yuvj420p` |
| `ffv1` (in MKV) | `ffv1 -level 3 -g 1 -slices 4 -pix_fmt yuv420p` |
| VFR clip `720vfr_*` | every 4th frame waits half a frame longer (`settb=1/90000,setpts=(N/30+floor(N/4)/60)/TB`, 90 kHz time base); the file's own timestamps (ffprobe) are the truth in the manifest |

Sizes (synthetic content; comparable between variants, not with filmed faces):

| Clip | MB / min |
|---|---|
| 1080p24_h264_gop250.mp4 | 16.4 |
| 1080p24_h264_intra.mp4 | 46.6 |
| 1080p30_ffv1.mkv | 396.3 |
| 1080p30_h264_gop12.mp4 | 19.9 |
| 1080p30_h264_gop250.mp4 | 18.0 |
| 1080p30_h264_intra.mp4 | 53.7 |
| 1080p30_mjpeg.mkv | 148.6 |
| 2160p30_h264_gop250.mp4 | 69.3 |
| 720p30_ffv1.mkv | 220.3 |
| 720p30_h264_gop12.mp4 | 9.2 |
| 720p30_h264_gop250.mp4 | 8.0 |
| 720p30_h264_intra.mp4 | 25.0 |
| 720p30_mjpeg.mkv | 80.3 |
| 720vfr_h264_gop12.mp4 | 10.3 |
| 720vfr_mjpeg.mkv | 80.3 |

## 5. Frame accuracy and scrubbing (brief §5) — container, llvmpipe

Every "correct" below means the frame code read back from the FBO equals the expected frame; a smeared or partial
frame cannot read as a wrong number (the code's second row is the inverse of the first). Latencies are raw (0.5 ms
poll); in the app a visible change waits for the next tick (≤ 16.7 ms more). Machine: 4-core Xeon 2.3 GHz with AVX2,
llvmpipe, mpv 0.37.0 / FFmpeg 6.1.1 (Ubuntu). **Decode-bound numbers here are optimistic for the Q9550; GPU / upload
numbers are meaningless.**

Raw output and JSON: [`experiments/video_reference_spike/results/`](../../experiments/video_reference_spike/results/). Columns: latencies in ms (p50 / p95 / max); "wrong" = steps or seeks that ended on another frame (or timed out); "+1 / -1 by pts" = an exact seek to the neighbouring frame's timestamp instead of `frame-step` / `frame-back-step`; `frame-step 1 seek` is not in mpv 0.37 (n/a here).

| Clip | MB/min* | first frame ms | +1 `frame-step` p50/p95/max | wrong | -1 `frame-back-step` p50/p95/max | wrong | +1 by pts | -1 by pts | wrong | exact seek p50/p95/max | wrong | keyframe seek: ms p50, off by (frames) p95 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1080p24_h264_gop250.mp4 | 16.4 | 256.2 | 55 / 58 / 58 | 0 | 363 / 410 / 443 | 0 | 224 / 271 / 281 | 372 / 426 / 432 | 0 | 193 / 358 / 366 | 0 | 76 ms, 247 |
| 1080p24_h264_intra.mp4 | 46.6 | 234.1 | 55 / 58 / 58 | 0 | 44 / 48 / 49 | 0 | 24 / 27 / 29 | 24 / 27 / 28 | 0 | 26 / 27 / 28 | 0 | 77 ms, 0 |
| 1080p30_ffv1.mkv | 396.3 | 242.8 | 47 / 50 / 50 | 0 | 114 / 134 / 140 | 0 | 40 / 48 / 49 | 38 / 44 / 46 | 0 | 40 / 43 / 45 | 0 | 87 ms, 0 |
| 1080p30_h264_gop12.mp4 | 19.9 | 232.3 | 47 / 52 / 148 | 0 | 54 / 65 / 66 | 0 | 34 / 44 / 45 | 36 / 46 / 52 | 0 | 36 / 43 / 53 | 0 | 78 ms, 11 |
| 1080p30_h264_gop250.mp4 | 18.0 | 239.5 | 49 / 52 / 55 | 0 | 377 / 443 / 444 | 0 | 223 / 264 / 277 | 396 / 507 / 507 | 0 | 214 / 426 / 437 | 0 | 77 ms, 242 |
| 1080p30_h264_intra.mp4 | 53.7 | 239.9 | 48 / 51 / 51 | 0 | 54 / 59 / 60 | 0 | 27 / 32 / 33 | 26 / 33 / 35 | 0 | 24 / 28 / 28 | 0 | 75 ms, 0 |
| 1080p30_mjpeg.mkv | 148.6 | 224.4 | 47 / 54 / 55 | 0 | 76 / 76 / 76 | **29** | 27 / 32 / 33 | 26 / 31 / 33 | 0 | 26 / 32 / 33 | 0 | 80 ms, 0 |
| 2160p30_h264_gop250.mp4 | 69.3 | 313.2 | 82 / 92 / 95 | 0 | 1339 / 1463 / 1493 | 0 | 751 / 840 / 848 | 1381 / 1541 / 1571 | 0 | 703 / 1411 / 1432 | 0 | 140 ms, 242 |
| 720p30_ffv1.mkv | 220.3 | 230.7 | 40 / 41 / 44 | 0 | 63 / 71 / 80 | 0 | 20 / 28 / 29 | 20 / 24 / 38 | 0 | 22 / 24 / 25 | 0 | 72 ms, 0 |
| 720p30_h264_gop12.mp4 | 9.2 | 223.5 | 41 / 42 / 44 | 0 | 30 / 38 / 39 | 0 | 19 / 22 / 24 | 18 / 22 / 22 | 0 | 18 / 22 / 31 | 0 | 65 ms, 11 |
| 720p30_h264_gop250.mp4 | 8.0 | 222.1 | 41 / 44 / 44 | 0 | 181 / 218 / 222 | 0 | 94 / 128 / 148 | 183 / 215 / 218 | 0 | 95 / 207 / 210 | 0 | 65 ms, 242 |
| 720p30_h264_intra.mp4 | 25.0 | 222.4 | 41 / 42 / 43 | 0 | 27 / 31 / 34 | 0 | 13 / 15 / 16 | 11 / 15 / 15 | 0 | 13 / 15 / 15 | 0 | 64 ms, 0 |
| 720p30_mjpeg.mkv | 80.3 | 219.0 | 41 / 44 / 44 | 0 | 31 / 31 / 31 | **29** | 14 / 17 / 18 | 14 / 16 / 18 | 0 | 14 / 18 / 18 | 0 | 65 ms, 0 |
| 720vfr_h264_gop12.mp4 | 10.3 | 220.5 | 41 / 59 / 61 | 0 | 28 / 35 / 45 | 0 | 18 / 22 / 25 | 20 / 24 / 26 | 0 | 20 / 26 / 27 | 0 | 65 ms, 11 |
| 720vfr_mjpeg.mkv | 80.3 | 214.1 | 41 / 59 / 71 | 0 | 32 / 32 / 32 | **29** | 15 / 17 / 17 | 16 / 18 / 18 | 0 | 15 / 18 / 19 | 0 | 66 ms, 0 |

\* from the manifest (not in the JSON of a `--file` run).

| Clip | resume: paused at / +1 / -1 | drag keyframes: shown/s, lag p50/p95 fr, release ms | drag exact | drag exact-coalesced |
|---|---|---|---|---|
| 1080p24_h264_gop250.mp4 | 84 / ok / ok | 46/s, 195/236, 452.0 ok | 6/s, 26/63, 576.2 ok | 6/s, 32/81, 538.0 ok |
| 1080p24_h264_intra.mp4 | 84 / ok / ok | 45/s, 2/4, 55.3 ok | 45/s, 2/3, 34.4 ok | 43/s, 2/2, 43.7 ok |
| 1080p30_ffv1.mkv | 90 / ok / ok | 27/s, 4/5, 69.9 ok | 25/s, 4/5, 65.1 ok | 27/s, 4/5, 72.3 ok |
| 1080p30_h264_gop12.mp4 | 90 / ok / ok | 45/s, 8/14, 46.4 ok | 31/s, 3/4, 66.5 ok | 30/s, 3/6, 62.7 ok |
| 1080p30_h264_gop250.mp4 | 90 / ok / ok | 38/s, 196/236, 442.5 ok | 6/s, 27/65, 562.8 ok | 5/s, 34/89, 615.5 ok |
| 1080p30_h264_intra.mp4 | 90 / ok / ok | 46/s, 2/4, 25.4 ok | 42/s, 3/4, 36.8 ok | 42/s, 1/3, 27.2 ok |
| 1080p30_mjpeg.mkv | 90 / ok / **wrong** | 78/s, 3/4, 37.9 ok | 74/s, 3/5, 45.3 ok | 80/s, 2/4, 26.6 ok |
| 2160p30_h264_gop250.mp4 | 90 / ok / ok | 12/s, 198/227, 1532.9 ok | 3/s, 39/67, 1724.5 ok | 3/s, 38/66, 1653.8 ok |
| 720p30_ffv1.mkv | 90 / ok / ok | 48/s, 2/3, 43.2 ok | 47/s, 2/4, 40.0 ok | 45/s, 2/3, 35.9 ok |
| 720p30_h264_gop12.mp4 | 90 / ok / ok | 60/s, 6/11, 13.7 ok | 58/s, 2/3, 28.0 ok | 56/s, 1/2, 23.5 ok |
| 720p30_h264_gop250.mp4 | 90 / ok / ok | 60/s, 196/235, 201.9 ok | 12/s, 19/24, 336.5 ok | 11/s, 28/37, 277.1 ok |
| 720p30_h264_intra.mp4 | 90 / ok / ok | 60/s, 0/1, 11.9 ok | 60/s, 0/1, 13.0 ok | 60/s, 0/1, 10.8 ok |
| 720p30_mjpeg.mkv | 90 / ok / **wrong** | 120/s, 1/2, 12.0 ok | 120/s, 1/2, 12.8 ok | 120/s, 1/2, 15.0 ok |
| 720vfr_h264_gop12.mp4 | 87 / ok / ok | 60/s, 7/11, 13.0 ok | 58/s, 2/3, 37.4 ok | 56/s, 1/2, 13.6 ok |
| 720vfr_mjpeg.mkv | 87 / ok / **wrong** | 120/s, 1/2, 8.5 ok | 120/s, 1/2, 12.1 ok | 120/s, 1/2, 11.7 ok |

| Clip | video fps drawn | drops vo/dec | seq. repeats/skipped | tick p50/p95/max ms | mpv render wall p50/p95/max | mpv render GPU p50/p95/max | CPU process / main / other (cores) | RSS +MB with video | after release |
|---|---|---|---|---|---|---|---|---|---|
| 1080p24_h264_gop250.mp4 | 24.2 | 0/0 | 0/0 | 2 / 15 / 26 | 1 / 2 / 5 | 9 / 12 / 14 | 1.36 / 0.07 / 1.3 | 105.9 | 105.2 |
| 1080p24_h264_intra.mp4 | 24.2 | 0/0 | 0/0 | 3 / 16 / 19 | 2 / 3 / 5 | 10 / 13 / 15 | 1.51 / 0.08 / 1.43 | 34.6 | 33.9 |
| 1080p30_ffv1.mkv | 30.1 | 0/0 | 0/0 | 13 / 19 / 23 | 2 / 6 / 9 | 12 / 16 / 19 | 2.06 / 0.09 / 1.98 | 11.5 | 11.0 |
| 1080p30_h264_gop12.mp4 | 30.1 | 0/0 | 0/0 | 13 / 17 / 23 | 2 / 4 / 7 | 11 / 13 / 17 | 1.77 / 0.09 / 1.68 | 12.2 | 11.5 |
| 1080p30_h264_gop250.mp4 | 30.1 | 0/0 | 0/0 | 14 / 19 / 29 | 2 / 3 / 6 | 11 / 15 / 20 | 1.93 / 0.11 / 1.82 | 8.9 | 8.2 |
| 1080p30_h264_intra.mp4 | 30.1 | 0/0 | 0/0 | 6 / 17 / 20 | 2 / 2 / 6 | 10 / 13 / 16 | 1.74 / 0.1 / 1.64 | 0.7 | 0.0 |
| 1080p30_mjpeg.mkv | 30.1 | 0/0 | 0/0 | 5 / 17 / 19 | 2 / 2 / 5 | 11 / 13 / 15 | 1.77 / 0.09 / 1.68 | 0.6 | 0.2 |
| 2160p30_h264_gop250.mp4 | 18.9 | 89/0 | 0/88 | 53 / 61 / 69 | 6 / 7 / 9 | 44 / 52 / 59 | 3.43 / 0.14 / 3.29 | 176.3 | 109.5 |
| 720p30_ffv1.mkv | 30.1 | 0/0 | 0/0 | 7 / 12 / 21 | 1 / 5 / 7 | 6 / 9 / 14 | 1.19 / 0.05 / 1.13 | -64.1 | -64.6 |
| 720p30_h264_gop12.mp4 | 30.2 | 0/0 | 0/0 | 7 / 11 / 15 | 1 / 3 / 5 | 6 / 7 / 10 | 1.02 / 0.06 / 0.96 | 4.8 | 4.2 |
| 720p30_h264_gop250.mp4 | 30.2 | 0/0 | 0/0 | 7 / 11 / 14 | 1 / 3 / 4 | 6 / 7 / 10 | 1.03 / 0.06 / 0.97 | 1.3 | 0.6 |
| 720p30_h264_intra.mp4 | 30.1 | 0/0 | 0/0 | 5 / 10 / 15 | 1 / 3 / 4 | 5 / 7 / 11 | 0.94 / 0.06 / 0.89 | 2.2 | 1.6 |
| 720p30_mjpeg.mkv | 30.0 | 0/0 | 0/0 | 7 / 10 / 13 | 1 / 2 / 3 | 5 / 7 / 8 | 0.98 / 0.06 / 0.91 | 0.5 | 0.0 |
| 720vfr_h264_gop12.mp4 | 26.9 | 0/0 | 0/0 | 2 / 10 / 13 | 1 / 3 / 6 | 6 / 7 / 8 | 0.95 / 0.06 / 0.89 | 0.7 | 0.0 |
| 720vfr_mjpeg.mkv | 26.8 | 0/0 | 0/0 | 2 / 10 / 18 | 1 / 2 / 9 | 5 / 7 / 14 | 0.95 / 0.06 / 0.89 | 0.7 | 0.2 |

VFR: 720vfr_h264_gop12.mp4: mpv `estimated-frame-number` wrong 0/6; 720vfr_mjpeg.mkv: mpv `estimated-frame-number` wrong 5/6

### 5.1 Findings

1. **Correctness.** Across 15 clips: 0 wrong frames for `frame-step` (30 per clip), exact seeks (20), ±1 by
   timestamp (60), the step after pause / resume, every drag release (45 releases), and no repeated or skipped code
   during real-time playback up to 1080p. **One failure:** `frame-back-step` on **MJPEG in MKV** (720p, 1080p and the
   VFR clip) shows the first previous frame and then stays there (29 of 30 wrong); an exact seek to the previous
   frame's time works on the same files. Specific to mpv 0.37: mpv 0.42 on the reference PC steps MJPEG back correctly
   (§13.1); MJPEG is not recommended anyway (point 7).
2. **The GOP sets the latency, not mpv or the GL path.** Back step at 1080p (p50 / p95 ms): all-intra 54 / 59,
   GOP 12 54 / 65, GOP 250 377 / 443, 2160p GOP 250 1339 / 1463. A back step (and any exact seek) decodes from the
   previous keyframe; that is the bottleneck the brief suspected.
3. **`frame-step` is paced by playback** (it plays one frame, then pauses): ≈ 41 ms at 720p30 and 47–55 ms at
   1080p, whatever the format. An **exact seek to the next frame's timestamp** is faster on short GOPs: all-intra
   13 / 15 ms (720p) and 27 / 32 ms (1080p) for +1, the same for −1. → production should step ±1 by exact seek on
   CFR footage (and it sidesteps point 1's MJPEG failure).
4. **Keyframe seeks** are fast (65–80 ms) but land up to a GOP away (p95 off by 242 frames at GOP 250, 11 at GOP 12,
   0 at all-intra): useless for frame work, and on all-intra identical to exact seeks.
5. **Timeline drag (1 s over 90 frames at 60 Hz).** All-intra: all three strategies follow the pointer within 0–4
   frames at 42–60 shown frames/s (720p: 60/s, lag 0–1), release to the exact frame in 11–44 ms. GOP 12: exact drags
   lag 1–6 frames at 30–58/s. GOP 250: exact drags show only 5–12 frames/s, 20–90 frames behind, release 280–615 ms;
   keyframe drags keep up in rate but show frames ~200 away. Coalescing (a new exact seek only after the previous one
   showed a frame) costs nothing on fast formats and bounds the queue on slow ones: the recommended model is
   **coalesced exact seeks while dragging, an exact seek on release, ±1 by exact seek**.
6. **VFR.** `frame-step` / `frame-back-step` were exact on the VFR H.264 clip (mpv follows the real timestamps); ±1
   by timestamp was exact only because the spike knew every timestamp (production would need an index). mpv's
   `estimated-frame-number` is time × container fps: wrong 5 of 6 in MKV (it reports the nominal 30 fps), right in MP4
   only because this test pattern is periodic and MP4 reports the average rate — real phone VFR is irregular. Frame
   numbers, a frame-accurate timeline and ±1 by time therefore need **CFR**; `prepare_reference.py` converts
   (user-facing recommendation).
7. **Formats.** H.264 all-intra: correct everywhere, fastest steps / seeks / drags, 25 MB/min at 720p and 54 MB/min at
   1080p (≈ 3× a download GOP, still small). GOP 12: ≈ 20 MB/min at 1080p, back steps ≈ 2× all-intra — a fair
   smaller choice. MJPEG: 80–150 MB/min, no speed gain over all-intra H.264, back step broken in MKV on mpv 0.37 — no. FFV1:
   220–400 MB/min and heavier to decode — no. **4K:** even the container's AVX2 Xeon dropped to 18.9 fps with 88
   skipped frames and 1.3 s back steps — use a ≤ 1080p working copy (brief's optional question: yes).
8. **Render call and threads.** `mpv_render_context_render` wall time p50 1–2 ms, p95 2–6 ms (1080p, llvmpipe — this
   includes llvmpipe doing mpv's YUV conversion on the CPU; the 9800 GTX must show its own number). The main thread
   used 0.05–0.1 cores during playback; the rest is mpv's demux / decode threads **plus llvmpipe's rasteriser threads**,
   so the container's "other threads" is not a decode-only figure.
9. **Load and release.** Open → first frame 214–256 ms (313 ms 4K). Release 3 ms when paused, ≈ 200 ms when playing
   (the core joins its threads): production should pause before releasing or release outside an interaction.

## 6. Performance with Mirai's viewport (brief §6) — container, llvmpipe

`bench_mirai.py`: Gollum_Head_05 framed ¾, 1024 × 768, the video in the production `BackdropPass` behind the model,
60 Hz pacing. On llvmpipe the backdrop's texture sampling itself is CPU work, so every video row carries the cost of a
full-screen textured quad in software (compare A2, a still photo): the deltas below are **not** what the 9800 GTX
will show. What the container does show: no wrong state, no leak of GL objects, the frame returns to A after closing.

| Row | frame p50/p95/max ms | Δ p95 vs A | viewport GPU p50/p95 ms | mpv render p50/p95/max ms (frames) | CPU process (other threads) |
|---|---|---|---|---|---|
| A no video | 6 / 8 / 11 | +0.0 | 0.0 / 1.3 | – | 0.88 (0.69) |
| A2 still photo behind | 9 / 12 / 36 | +4.0 | 0.1 / 3.9 | – | 1.44 (1.23) |
| B 720p paused | 8 / 10 / 39 | +1.5 | 0.0 / 2.6 | 0 / 0 / 0 (1) | 1.22 (1.0) |
| C 720p playing | 11 / 16 / 20 | +7.4 | 3.5 / 8.9 | 1 / 1 / 4 (89) | 1.85 (1.62) |
| D 1080p playing | 19 / 23 / 25 | +15.0 | 7.3 / 9.0 | 2 / 5 / 6 (101) | 2.43 (2.21) |
| E fwd step every 4th frame | 11 / 16 / 18 | +7.7 | 6.3 / 8.9 | 1 / 1 / 2 (90) | 1.78 (1.55) |
| F back step every 4th frame | 13 / 17 / 20 | +8.9 | 3.2 / 8.7 | 1 / 2 / 3 (45) | 2.53 (2.29) |
| G scrub (exact, coalesced) | 19 / 26 / 29 | +17.6 | 10.5 / 15.3 | 1 / 2 / 2 (109) | 2.84 (2.6) |
| H0 orbit, no video | 6 / 8 / 16 | -0.7 | 0.0 / 0.7 | – | 0.85 (0.65) |
| H 720p playing + orbit | 10 / 16 / 19 | +7.5 | 3.9 / 8.6 | 1 / 1 / 3 (89) | 1.76 (1.52) |
| I0 stroke, no video | 7 / 8 / 11 | +0.0 | 0.0 / 1.7 | – | 1.03 (0.82) |
| I 720p playing + stroke | 13 / 17 / 20 | +8.7 | 6.6 / 8.9 | 1 / 1 / 4 (92) | 1.93 (1.68) |
| J video closed | 7 / 8 / 9 | -0.2 | 0.0 / 1.3 | – | 0.91 (0.7) |

Memory: {"rss_A_mb": 322.98046875, "rss_with_720_paused_mb": 388.0703125, "rss_after_close_mb": 441.66015625, "rss_after_3_more_cycles_mb": [457.73046875, 457.73046875, 461.5], "vram_free_A_mb": 31.9326171875, "vram_free_with_video_mb": 31.9326171875, "vram_free_after_mb": 31.9326171875}
Orientation through BackdropPass: {'fbo_code': 0, 'window_code': 0}
Open 720p: 253.0 ms; release 720p 3.9 ms, 1080p 199.0 ms

Reading (container only): a paused video costs what a still photo costs (B +1.5 ms p95 vs A2 +4.0 — both are the
textured quad on llvmpipe); playing, stepping and scrubbing add 7–18 ms p95 because llvmpipe does both mpv's
conversion and the backdrop sampling on the same 4 cores; orbiting (H) and the stroke stand-in (I) add nothing on top
of playing (C); after closing the frame is back at A (J −0.2 ms). The video arrived upright through the production
`BackdropPass` (frame code read from the window). The mpv render call stayed ≤ 2 ms p95 at 720p and ≤ 5 ms at 1080p.

## 7. Memory and VRAM

- RSS (container, `bench_mirai.py`): A 323 MB; with the 720p clip paused 388 MB (+65: libraries, demuxer and decoder
  buffers); after the 720p and 1080p clips were closed 442 MB; three more open / play / close cycles: 458, 458,
  462 MB. The libraries stay mapped and glibc keeps freed arenas, so this is not proof of a leak, but **the growth
  must be checked on Windows** (the reference run prints the same rows).
- Demuxer: `demuxer-max-back-bytes=50MiB` keeps packets behind the play head in RAM, so a back step re-reads from RAM.
  The forward cache is mpv's default (local files: limited by readahead).
- VRAM (estimate, not measured: llvmpipe has no VRAM): the RGBA8 target (3.7 MB at 720p, 8.3 MB at 1080p) + mpv's
  plane textures (≈ 1.5 B/px) + intermediates of the `gpu` renderer — order 15–30 MB at 1080p, of 481 MB. The
  reference-PC run reads it through `GL_NVX_gpu_memory_info` (bench rows "VRAM").

## 8. Proposed integration (assessment only — nothing built in `src/`)

Smallest production step on top of AD-042, session-only:

1. **Backdrop seam (`src/viewport`, ≈ 10 lines):** `Backdrop` gets an optional external texture — e.g.
   `texture: int = 0` and `texture_size: tuple[int, int]` — validated like `image`; `BackdropPass.draw_image()` binds
   that texture name instead of uploading when it is set, and never deletes it. Gate, corners (fit math in
   `mirai.viewport.photo_fit`), opacity, placement, wipe, front/behind slots, outline, marks all stay as they are. The
   spike proved exactly this path with a private-field shortcut (`bench_mirai.attach_video`).
2. **A video source module** (outside `src/viewport`, e.g. `src/mirai/media/video_reference.py`): the spike's
   `mpv_gl.VideoSource`, trimmed (no measurement code), DLL optional — without `libmpv-2.dll` the „Video laden“ entry is
   disabled with one status line, like the panel GUI without `imgui-bundle`. No new Python package.
3. **The likeness room** owns at most one video per camera view for the session: load / play / pause / ±1 / seek; the
   Application tick calls `pump()` + `render_if_needed()` with the context current, and `_push_backdrop()` passes the
   texture name. Leaving the camera view pauses; deleting the camera, loading a scene or quitting releases (render
   context first). Nothing enters `view.likeness`, the scene file, Core or Undo.
4. **Stepping model** (from §5): ±1 by an exact seek to the neighbouring frame's timestamp on CFR footage (works on
   every format, including MJPEG where `frame-back-step` failed); `frame-step` for forward play-stepping where it is
   equally fast; timeline drag = exact seeks, coalesced (send the next one only after the previous one showed a
   frame), exact seek on release. Frame number = round(t · fps) only for CFR; refuse or warn on VFR (prepare a copy).
5. **UI:** in the camera panel, under the photo: „Video laden …“, a transport row (Play/Pause, ◀ ▶ one frame, frame
   number) and an ImGui timeline slider. Keys only via the BindingSet, `PROVISIONAL`.

Integration catches found while reading the code:

- **LookDev stored frame (AD-040 §15.2):** `_backdrop_signature()` includes the image serial; a playing video changes
  the backdrop every frame, so LookDev would re-render every frame while playing (no stored-frame savings, the
  progressive refinement would restart). Paused it is stable. Decision for the AD: accept while playing, or keep the
  backdrop out of the stored frame and composite it under.
- **Captures** draw the backdrop only on request (§7.4) — unchanged for a video.
- **Texture lifetime:** the pass must not delete an external texture (`drop_image()` today deletes its own).
- **Mipmaps:** the photo path builds mipmaps; the video texture has none (linear filtering). A heavily minified 1080p
  video in a small gate will alias slightly; `glGenerateMipmap` per new frame is possible (≈ cost of one pass) if
  needed.

## 9. Distribution and licensing

- **Which DLL:** `libmpv-2.dll` from the shinchiro builds on SourceForge (`mpv-player-windows/files/libmpv/`,
  `mpv-dev-x86_64-YYYYMMDD-git-<hash>.7z`, ≈ 32 MB packed; 2026-11-08 is the newest listed on 2026-12-09). The
  `x86_64-v3` packages need AVX2 (an mpv maintainer's answer in mpv issue #14339); the Q9550 has SSE4.1, no SSE4.2,
  no AVX, so only the plain `x86_64` package is a candidate. **Reference PC 2026-12-10 (Manu): the plain build
  2026-11-08 loads and initialises on the Q9550** (`mpv v0.42.0-5-g55d3feb45`, client API 2.6, FFmpeg N-128607, GPL
  build) once `vulkan-1.dll` sits next to it; decoding on that CPU is checked by the benchmark runs. NumPy needed the same care (pinned 2.2.6).
- **Additional DLLs:** FFmpeg and the rest are linked into `libmpv-2.dll` (121 MB unpacked), but its import table
  (build 2026-11-08, read with `mpv_gl.pe_imports`) needs **`vulkan-1.dll`**, the Vulkan loader, besides Windows'
  own DLLs. The 9800 GTX driver has no Vulkan, so the loader is missing there (Manu's first run 2026-12-10: "Could
  not find module … or one of its dependencies"). Remedy: the loader from LunarG's Vulkan Runtime zip next to the
  DLL; mpv never calls Vulkan through the GL render API. A shipped Mirai would carry both files.
- **Distribution with Mirai:** an optional file next to the app (e.g. `vendor/libmpv/`), not a Python dependency;
  the feature disables itself without it.
- **License:** mpv is GPLv2+ by default and LGPLv2.1+ only when built with `-Dgpl=false`; FFmpeg inside it is LGPL
  unless GPL parts (e.g. x264) are enabled. `mpv_gl.libmpv_info()` prints whether a build says `gpl=false`. For
  Manu's own use nothing follows; **shipping** Mirai with a GPL libmpv would put Mirai's distribution under GPL
  obligations (or require an LGPL build made with `-Dgpl=false`). The repository has no license file today; this is a
  decision for later, before any distribution.

## 10. Alternatives

| Option | For | Against |
|---|---|---|
| **libmpv render API (this spike)** | C decode on mpv's threads, YUV → RGB on the GPU, exact seeks / steps built in, any container / codec, small Python surface | a 30 MB DLL, GPL by default, Q9550 compatibility of current builds unverified, back step on long GOPs is slow (format, not mpv) |
| Image sequence through the photo path | zero new runtime (ffmpeg only to extract), frame-accurate by definition, reuses `_upload` | a 1080p JPEG decode + upload per step (pyglet/WIC) — likely 30–80 ms on the Q9550, no smooth playback, many files |
| PyAV (FFmpeg bindings) + own upload | full control (own frame cache around the play head: instant back steps) | a new Python dependency with native wheels (the same AVX question as NumPy), CPU YUV → RGB or own shader, own threading |
| Windows Media Foundation | system decoder, DXVA | Windows-only, COM from Python, no frame-accurate back stepping |

If libmpv fails on the Q9550 (no usable build) or the CPU cost is too high during sculpting, the smallest fallback is
the **image sequence** (prepared once by `ffmpeg -i in.mp4 -q:v 2 frames/%05d.jpg`, stepped through the existing
photo upload) — it gives up playback, not accuracy.

## 11. Go / No-Go

Thresholds were set before the reference run (`PROVISIONAL`); outcome on 2026-12-10 (§13):

| # | Threshold | Reference PC | |
|---|---|---|---|
| 1 | the non-v3 DLL loads on the Q9550 | loads with `vulkan-1.dll` beside it | met |
| 2 | recommended format: ±1 p95 ≤ 100 ms, release p95 ≤ 150 ms, 0 wrong, no drops | all-intra ±1 p95 18 / 33 ms (720p / 1080p), release 14–62 ms, 0 wrong in 15 clips, 0 drops | met |
| 3a | B (paused) within +1 ms p95 of A | +0.98 ms (a still photo: +0.79) | met |
| 3b | E / F (stepping) within +1 ms p95 of A | E +4.0, F **+32.0** (default threads); with 2 decoder threads E/F ≈ +4–5, frame p95 13–14 ms | not met as written; frame stays < 16.7 ms with 2 threads — the +1 ms bar was too strict for frames that receive a new video image |
| 3c | C / I (playing, playing + stroke) frame p95 < 33 ms | 15.5 / 15.5 ms (≤ 16.7) | met |
| 3d | mpv render p95 ≤ 2 ms | 720p 1.5–1.7 ms; 1080p 2.8–2.9 ms | 720p met, 1080p slightly over |
| 4 | memory back after closing | RSS +10 MB after the first close, then flat over 3 cycles; VRAM back to A | met |

**Go** for the smallest production integration in §8, with three settings the measurements fixed: software decoding
(`hwdec=no`), `vd-lavc-threads=2`, and H.264 all-intra CFR working copies (720p default, 1080p allowed). ±1 by an
exact seek to the neighbour's timestamp; coalesced exact seeks while dragging; exact seek on release.

## 12. Known limitations of the spike

- No reference-PC numbers; the container's GPU numbers are meaningless, its decode numbers optimistic.
- mpv 0.37 (Ubuntu) in the container; the Windows build is newer (client API ≥ 2.7, `gpu-next` default, `frame-step`
  with arguments). The spike selects `gpu` explicitly and probes `frame-step 1 seek` (unsupported on 0.37).
- Mid-stream resolution changes and `max_size` scaling are implemented but not exercised by a test clip.
- The mpv-side frame-drop counters are reported as mpv counts them; the frame-code sequence (repeats / skips) is the
  independent check.
- The Mirai scenarios use a stroke stand-in (vertex moves), not a real brush; orbit is a camera set per frame.
- `bench_video.py` latencies are raw polling latencies; an app adds up to one tick.

## 13. Reference PC run (2026-12-10, Manu)

Q9550 2.83 GHz (4 cores), GeForce 9800 GTX+ (GL 3.3.0, driver 342.01), Windows 10 19045, Python 3.12.10, pyglet
2.1.19, NumPy 2.2.6; libmpv `v0.42.0-5-g55d3feb45` (client API 2.6, FFmpeg N-128607, GPL build) from
`mpv-dev-x86_64-20261108-git-55d3feb45c.7z` + `vulkan-1.dll` (LunarG runtime); commit `5c91dfa`, spike folder clean.
Raw output: [`results/reference_pc_2026-12-10_*.txt`](../../experiments/video_reference_spike/results/).
Clips generated on that PC by `make_test_clips.py` (gyan.dev ffmpeg); sizes equal the container's.

### 13.1 Accuracy and latency, software decoding (`bench_video.py`)

**0 wrong frames in every row of all 15 clips** (fwd / back step, ±1 by pts, `frame-step 1 seek`, exact seeks,
pause-resume, 45 drag releases, playback sequences). mpv 0.42 fixed the MJPEG-in-MKV `frame-back-step` failure
seen with 0.37 (§5.1 point 1).

| Clip | ±1 by pts p50 / p95 ms | `frame-step` / `frame-back-step` p50 ms | drag exact-coalesced: shown/s, lag p95 fr, release ms | play: CPU cores, mpv render wall / GPU p50 ms |
|---|---|---|---|---|
| 720p h264 all-intra | 13 / 18 | 40 / 33 | 60/s, 1, 17 | 0.41, 1.2 / 1.8 |
| 720p h264 GOP 12 | 26–29 / 36 | 40 / 47 | 37/s, 4, 45 | 0.42, 1.4 / 2.1 |
| 720p h264 GOP 250 | 194 / 224 (+1), 365 / 391 (−1) | 40 / 359 | 7/s, 56, 479 | 0.45, 1.4 / 2.1 |
| 720p MJPEG | 13 / 14 | 40 / 54 | 60/s, 1, 11 | 0.22, 1.0 / 1.5 |
| 720p FFV1 | 31 / 42 | 40 / 107 | 22/s, 6, 68 | 0.85, 1.1 / 1.7 |
| 1080p h264 all-intra | 25 / 33 | 43 / 68 | 37/s, 3, 44 | 0.67, 2.3 / 3.4 |
| 1080p h264 GOP 12 | 57–60 / 76 | 43 / 104 | 18/s, 11, 95 | 0.75, 2.6 / 3.6 |
| 1080p h264 GOP 250 | 452 / 510 (+1), 859 / 925 (−1) | 43 / 847 | 3/s, 66, 1155 | 0.78, 2.6 / 3.6 |
| 1080p MJPEG | 23 / 24 | 43 / 117 | 48/s, 2, 36 | 0.61, 2.4 / 3.5 |
| 1080p FFV1 | 58–63 / 101 | 43 / 201 | 11/s, 14, 128 | 1.43, 2.3 / 3.3 |
| 1080p24 h264 all-intra | 25 / 27 | 51 / 60 | 37/s, 3, 29 | 0.53, 2.2 / 3.2 |
| 720p VFR h264 GOP 12 | 25–26 / 33 | 39 / 47 | 39/s, 5, 37 | 0.28, 1.1 / 1.6 |

- Playback: every clip at its full rate, 0 drops, no repeated or skipped frame code; the app tick p95 ≤ 10 ms.
- `frame-step` (play mode) costs about one frame duration plus ≈ 7 ms whatever the format; `frame-step 1 seek`
  (available in 0.42) is as slow as `frame-back-step`. The exact seek to the neighbour's timestamp is the fastest ±1
  on every short-GOP format — confirmed.
- VFR: mpv's `estimated-frame-number` wrong 5 / 6 in MKV, 0 / 6 in MP4 (periodic test pattern, §5.1 point 6).
- Memory: RSS +15–65 MB with a clip open (+89 MB for the very first clip), back to ±1 MB after release; VRAM
  +5.8 MB (720p) / +12.1 MB (1080p), freed on release (NVX). Load → first frame 233–275 ms; the very first clip of
  the run timed out at 15 s (`first frame None`, a cold start — DLL, shader compile or virus scan), then ran normally.

### 13.2 Hardware decoding by copy-back (`--hwdec dxva2-copy`)

DXVA2 decodes on the 9800 GTX (`hwdec-current dxva2-copy`), frames correct, but: ±1 by pts 57 / 60 ms (720p intra)
and 114 / 116 ms (1080p intra) — 4–5× software; back steps 180–550 ms; drags 4–12 frames/s; +54–71 MB VRAM; CPU
during playback 0.47 vs 0.67 cores at 1080p. **Not worth it**; software decoding stays.

### 13.3 With Mirai's viewport (`bench_mirai.py`, 720p / 1080p H.264 GOP 12, Gollum_Head_05, 1024 × 768)

| Row | default decoder threads: frame p50 / p95 ms (Δ p95 vs A) | `--vd-threads 2` | `dxva2-copy` |
|---|---|---|---|
| A no video | 7.1 / 10.2 | 6.4 / 9.1 | 6.1 / 8.9 |
| A2 still photo behind | 8.4 / 11.0 (+0.8) | 7.2 / 11.1 (+2.1) | 7.6 / 11.1 (+2.3) |
| B 720p paused | 7.1 / 11.2 (+1.0) | 7.8 / 11.2 (+2.1) | 7.6 / 11.3 (+2.5) |
| C 720p playing | 11.3 / 15.5 (+5.3) | 10.1 / 15.1 (+6.0) | 10.6 / 15.1 (+6.2) |
| D 1080p playing | 10.8 / 16.6 (+6.4) | 11.3 / 16.1 (+7.0) | 10.9 / 15.9 (+7.1) |
| E fwd step every 4th frame | 10.7 / 14.2 (+4.0) | 10.9 / 14.2 (+5.1) | 11.0 / 14.0 (+5.2) |
| F back step every 4th frame | 14.2 / **42.2 (+32.0)**, max 56 | 9.8 / 13.2 (+4.2) | 9.7 / 13.9 (+5.0) |
| G scrub (exact, coalesced) | 26.7 / **37.2 (+27.0)** | 10.7 / 13.9 (+4.8) | 10.3 / 13.9 (+5.1) |
| H 720p playing + orbit | 9.7 / 14.6 (+4.4) | 9.5 / 14.7 (+5.6) | 9.6 / 14.4 (+5.5) |
| I 720p playing + stroke | 10.3 / 15.5 (+5.3) | 11.5 / 15.8 (+6.7) | 10.6 / 15.7 (+6.8) |
| J video closed | 6.3 / 8.7 (−1.5) | 7.3 / 8.9 (−0.2) | 6.1 / 8.8 (0.0) |

- The viewport's GPU time with the video behind: 1.81 ms vs 1.67 ms without (+0.14 ms, the textured quad); mpv's
  render call 1.1–1.3 ms (720p) and 2.2–2.9 ms (1080p) wall per new video frame.
- **The bottleneck is CPU contention, not the GPU:** with mpv's default (decoder threads = cores + 1) a back step or
  a scrub seek decodes the GOP on all four cores and Mirai's main thread waits (F, G: up to 56 ms). Two decoder
  threads keep F and G at 13–14 ms p95 and cost playback nothing measurable (C +0.7 ms vs default, still < 16.7).
  All-intra footage needs one decode per step and would load the CPU less than this GOP-12 clip.
- Process CPU while playing 720p: 1.1–1.2 cores in total (0.45–0.6 outside the main thread); scrubbing with 2
  threads 2.5 cores — the remaining headroom on a 4-core Q9550 is what sculpting uses.
- Memory: RSS 245 → 271–288 MB with the video, 255–259 MB after closing, flat over three more cycles; VRAM back
  to A after closing (NVX). Release 13 ms paused, ≈ 200 ms while playing.
- Orientation through `BackdropPass` upright in all three runs. The `A` row's max of 300–390 ms is the first frames
  of the run (warm-up), not video-related.
