# Audit: Darts-Android-Kamerapipeline als Live-Quelle für das MediaPipe-Experiment (2026-12-17)

Type B architecture/feasibility audit. Read-only: no code, branch or commit in either repository.

- Mirai-Bastel `main` @ `3c7157e8` (the MediaPipe spike `f902d0b` is merged; `experiments/face_tracking_mediapipe/`).
- Video-Analysis-App `main` @ `96583f1`.

**Measured** = read in the code at the commits above, or run in the cloud container (stated each time).
**Inferred** = reasoning or estimate, not measured; marked *(inferred)*. Nothing here was run on the Q9550.

---

## Kurzfassung (deutsch)

**Empfehlung:** Die Darts-Pipeline bleibt, wie sie ist. In `rbe_capture_service.exe` kommt ein kleiner zusätzlicher
Beobachter an der vorhandenen Stelle `rbe::IFrameObserver` der RingBufferEngine. Er merkt sich nur das jeweils
neueste Bild (ohne Kopie) und gibt es über eine **zweite, eigene Named Pipe** an Python heraus, **immer erst, wenn
Python danach fragt** („gib mir das neueste Bild"). Dadurch gibt es keine Warteschlange, Python bekommt immer das
aktuellste Bild, und die Kamera wartet nie auf MediaPipe. Die bestehende Steuer-Pipe (`CONFIGURE/START/STOP/STATUS`)
bleibt unverändert. In Mirai bekommt `tracker.py` eine dritte Quelle `--phone` neben Webcam und Video. Rechnung,
Kalibrierung und CSV-Format bleiben gleich.

**Wichtigste Befunde:**

1. **Der Anschlusspunkt existiert schon.** `RingBufferEngine` ruft für jedes Bild `IFrameObserver::onFrameAvailable`
   auf, und das Bild liegt dort bereits als eigene, unveränderliche Kopie (`shared_ptr`). Ein Beobachter kann es
   ohne weitere Kopie behalten. Quelle, Decoder, scrcpy, ADB: kein Eingriff nötig.
2. **Zeitstempel sind Ankunftszeiten am PC, keine Kamerazeiten.** Der Stream läuft mit `raw_stream=true`. Damit
   schickt scrcpy keine Zeit vom Handy mit. Live-Bilder bekommen die PC-Zeit nach dem Dekodieren, die Aufnahme
   `session.mkv` die PC-Zeit beim Eintreffen der Bytes (1 ms Raster). Kommen nach einem USB-Stocken mehrere Bilder
   auf einmal, liegen ihre Zeiten nur 1 ms auseinander. Echte Kamerazeiten gäbe es nur mit einer Änderung im
   Darts-Code (Phase 5, deine Entscheidung).
3. **Konkrete Unverträglichkeit gefunden (gemessen):** `analyze_video.py` rechnet die Zeit als
   `Bildnummer / fps`. `session.mkv` hat aber eine variable Bildrate. In einem nachgebauten 5,6-s-Clip mit zwei
   Aussetzern lag die errechnete Zeit am Ende **664 ms** daneben, und OpenCV meldete 169 statt 150 Bilder.
   Die echte Zeit pro Bild (`CAP_PROP_POS_MSEC`) stimmte dagegen exakt. Kleine Korrektur in `analyze_video.py`, das
   CSV-Format bleibt.
4. **Zweiter Zeitfehler (im Code gelesen):** Im Modus `live_stream` schreibt `tracker.py` beim Aufnehmen die Werte
   eines *älteren* Bildes mit der Zeit des *neuesten* Bildes in die CSV. Für die Handyquelle empfehle ich den Modus
   VIDEO mit „neuestes Bild holen". Der Fehler sollte trotzdem behoben werden.
5. **Speicher:** Der Darts-Ringpuffer ist fest auf 25 s × 30 fps = 750 Bilder eingestellt. Bei 1280×720 sind das
   rund **2,1 GB RAM**, bei 640×480 rund 0,7 GB (gerechnet). Der Referenz-PC hat 8 GB.
6. **Offen:** Ob `rbe_capture_service.exe` überhaupt auf dem Q9550-PC gebaut ist und läuft, steht nirgends im Repo.
   Das klärt Phase 0.

**Reihenfolge:** Zuerst Aufnahme + Nachauswertung (Phase 1). Das braucht nur die kleine Python-Korrektur, keinen
C++-Code, und liefert sofort jedes Bild mit der genauesten verfügbaren Zeit. Danach die Live-Vorschau (Phasen 2–4).

### Deine Entscheidungen (nur diese brauchen dich)

| # | Frage | Meine Empfehlung |
|---|---|---|
| E1 | Freigabe: Darf `rbe_capture_service.exe` im Darts-Repo eine zweite Pipe nur für Bilder bekommen (neue Datei `FrameFeedServer.hpp` + ca. 10 Zeilen in `capture_service.cpp`)? Das ist eine Änderung an deinem Darts-Produkt. | Ja. Quelle, Decoder, Aufnahme und AHK bleiben unberührt. |
| E2 | Wofür willst du das Handy zuerst: Live-Vorschau (A) oder Aufnahme und genaue Nachauswertung (B)? | Zuerst B (Phase 1), dann A. B braucht keinen C++-Code. |
| E3 | Wer startet die Handykamera für Mirai: das Darts-Programm (AHK, F7) oder der Mirai-Tracker selbst, mit denselben `CONFIGURE`/`START`-Befehlen? Beide gleichzeitig mit verschiedenen Einstellungen geht nicht. | Der Tracker startet sie mit `--phone-start`. Darts-Training und Gesichtsaufnahme laufen nie gleichzeitig. |
| E4 | Sollen Aufnahmen echte Handy-Kamerazeiten bekommen? Dafür müsste der Darts-Code den Stream mit Zeitkopf lesen (`send_frame_meta`). Das ist größer und betrifft auch die Darts-Aufnahme. | Erst nach Phase 0/1 entscheiden, wenn eine echte `session.mkv` zeigt, wie oft Bilder gebündelt ankommen. |

Alles andere (Pipe statt Shared Memory, VIDEO-Modus, Größen, Fehlerverhalten) ist technisch und unten begründet.

---

## 1. Current architecture (measured, from the code)

### 1.1 Video-Analysis-App: capture → decode → ring buffer

```
Android camera ──scrcpy server (raw_stream=true, video_source=camera)──► adb reverse ──► TCP socket
  AdbTransport::read()  (VideoCaptureSource/Capture/AdbTransport.cpp)          [capture thread]
    │  64 KiB chunks, arbitrary boundaries
    ├─► IStreamTap::onStreamData()  ── SessionRecorder (queue → writer thread → session.mkv, stream copy)
    └─► H264Decoder::feed()  av_parser_parse2 → avcodec (1 thread) → sws_scale → BGR24 (bgrFrame_, reused)
          └─► FrameView{data, width, height, strideBytes, ptsUs}  via IFrameSink::onFrame()   [same thread]
                └─► ScrcpyCaptureSink::onFrame()  (ringbuffer_engine/examples/ScrcpyCaptureSink.hpp)
                      copies into make_shared<vector<uint8_t>> (tight width*3), captureTime = steady_clock::now()
                      └─► rbe::RingBufferEngine::pushFrame()  seq = ++writeSeq, slot = shared_ptr<const Frame>
                            └─► notifyObservers() → IFrameObserver::onFrameAvailable(const Frame&)  [same thread]
  VideoViewer (main thread, 60 Hz) ◄── PlaybackController::currentFrame() ◄── frameAt(seq)
  Named pipe \\.\pipe\ScrcpyDartTrainerCapture (IPC thread): CONFIGURE / START / STOP / STATUS / CURRENT_SEQ / …
```

Exact interfaces and memory ownership:

| Boundary | Interface | Memory ownership | Thread |
|---|---|---|---|
| Transport → decoder/tap | raw bytes, `uint8_t buffer[64*1024]` on the stack of `ScrcpyStreamSource::runLoop` (`ScrcpyStreamSource.cpp:92`) | caller; tap must copy (`IStreamTap.h:14`) | capture |
| Decoder → sink | `FrameView` (`FrameView.h`), `IFrameSink::onFrame` (`IFrameSink.h:20`) | decoder's `bgrFrame_` (reused every frame); valid only during the call (`FrameView.h:5-8`) | capture |
| Sink adapter → engine | `rbe::IFrameSink::pushFrame(rbe::Frame)` (`rbe/IFrameSink.hpp`) | new `shared_ptr<const vector<uint8_t>>` per frame (`ScrcpyCaptureSink.hpp:28-30`) | capture |
| Engine → observers | `rbe::IFrameObserver::onFrameAvailable(const Frame&)` (`rbe/IFrameObserver.hpp`) | shared, immutable; an observer may keep a copy of the `Frame` (it holds the `shared_ptr`) at zero pixel-copy cost | capture, under `observerMutex_` (`RingBufferEngine.cpp:45-49`) |

Facts that matter for the integration:

- **Only one consumer path is wired today:** `capture_service.cpp` never calls `addObserver` (grep: `addObserver` is
  defined but has no caller in `examples/`). The observer slot is unused and free.
- **Timestamps.** `H264Decoder::processPacket` sets `ptsUs = system_clock::now()` after `sws_scale`
  (`H264Decoder.cpp:195-198`): wall clock, not monotonic, not used downstream. `ScrcpyCaptureSink` replaces it with
  `steady_clock::now()` (`ScrcpyCaptureSink.hpp:54-59`) → `FrameMeta::captureTime`. That is the only monotonic
  per-frame time on the live path. It is the arrival time **after** parsing + decoding + colour conversion. The H.264
  parser emits access unit *k* only once the start of *k+1* has arrived *(inferred from `av_parser_parse2`
  behaviour)*, so every live frame is about one frame interval late, plus decode time.
- **Recording timestamps.** `SessionRecorder` stamps each chunk with `steady_clock` on arrival
  (`SessionRecorder.cpp:208`), the writer stamps each access unit with the arrival time of the chunk that completed it,
  relative to the first AU, in **1 ms** (`stream_->time_base = 1/1000`, `:378`), and forces strict monotony by
  `+1 ms` (`:411-413`). No frame rate is declared ("VFR ist ausdruecklich ok", `:376-377`). Several AUs in one
  64 KiB chunk (a burst after a USB/adb stall) therefore get timestamps 1 ms apart *(inferred; frequency unknown,
  Phase 0 measures it)*.
- **No device timestamps anywhere:** `raw_stream=true` (`AdbTransport.cpp:189`) disables scrcpy's 12-byte frame
  header which carries the encoder PTS (scrcpy `doc/develop.md` v3.3.4, "Standalone server": `raw_stream` disables
  `send_frame_meta`; frame header = flags + `u62` PTS + `u32` size).
- **Pause stops everything downstream.** `PlaybackController::pause()` calls `setAcceptingFrames(false)`
  (`PlaybackController.cpp:34`); `pushFrame` then returns before a sequence number is assigned
  (`RingBufferEngine.cpp:212-214`), so observers get nothing either while the viewer is paused (Space / step keys).
- **Ring buffer RAM.** `capture_service.cpp:393-396`: 25 s × 30 fps = 750 slots, each a full BGR24 frame →
  1280×720: 750 × 2.76 MB ≈ **2.07 GB**; 640×480: ≈ 0.69 GB (computed). Defaults `cameraSize=1280x720`,
  `cameraFps=30`, `cameraFacing=back` (`:91-93`).
- **Per-frame cost on the capture thread** (code, cost *inferred*): single-threaded H.264 decode (no `thread_count`
  set, FFmpeg default 1), `sws_scale` with `SWS_FULL_CHR_H_INT | SWS_ACCURATE_RND` (the slow, accurate path,
  `H264Decoder.cpp:108`), a value-initialised 2.76 MB vector (`make_shared<vector>(n)` zero-fills before the memcpy)
  plus the copy, and the GDI viewer at 60 Hz on the main thread.
- **Control pipe is single-instance.** `CreateNamedPipeW(..., 1, ...)` (`capture_service.cpp:312-316`) and AHK opens
  it per command (`CaptureIpc.ahk:35-67`). A second permanent client (Python polling `STATUS`) would make AHK's
  calls fail with "pipe busy". So Python must not hold the control pipe; it may send one-shot commands like AHK does.
- **Session lifecycle.** Every `START` builds a new `ScrcpyStreamSource` + `ScrcpyCaptureSink` + optional new
  `SessionRecorder` (`capture_service.cpp:186-204`); the engine and viewer live for the process. `STOP` joins the
  capture thread and finalises the `.mkv` before answering (`:221-239`). `AdbTransport::cleanupStaleServer()` runs
  `pkill -f scrcpy-server.jar` on the device: **any second scrcpy session kills the first** — the concrete reason not
  to start another capture process.
- **Orientation.** `captureOrientation` (0/90/180/270) is passed as scrcpy `capture_orientation` (rotation on the
  phone, `AdbTransport.cpp:192-194`); `CONFIGURE captureOrientation=` exists. Whether the front camera image is
  mirrored by scrcpy is not visible in this code *(Phase 2 test)*.

### 1.2 Mirai-Bastel: MediaPipe experiment

- `tracker.Source` (`tracker.py:131-182`) has one method the loop uses: `read() -> (bgr ndarray or None, ts_ms,
  capture_ms)`. Webcam: `ts = perf_counter() - t0` at read return. Video: `ts = frame_idx * 1000 / fps`. The frame is
  resized to the processing size (`--res`, keys 1–4) with `INTER_AREA`.
- `FacePipeline.process(bgr, ts_ms)` (`pipeline.py:57-93`): forces strictly increasing integer ms (`ts <= last →
  last+1`, `:61-63`; MediaPipe requirement), `cvtColor` BGR→RGB, then VIDEO (`detect_for_video`, blocking) or
  LIVE_STREAM (`detect_async`; values returned are the newest finished result, possibly of an older frame;
  `result_ts` says which).
- **Existing timestamp defect (measured by reading):** `tracker.py:236-237` writes
  `row_from_values(ts - rec_t0, frame_no, values, ...)` with the *current* frame's `ts`, while in LIVE_STREAM mode
  `values` belong to `r["result_ts"]` (an earlier frame) and can repeat across rows. VIDEO mode is correct.
- `analyze_video.py:577` uses `ts = i * 1000.0 / fps` with `fps = CAP_PROP_FPS` (grid time).
- Export `mirai-face-track/0` (`export.py`): `t_ms` = "camera/video time, monotonic", `frame` = "frame index in the
  source"; meta is a free dict (`standard_meta(..., extra)`), so new provenance fields need no schema change.
- Isolation: own venv `.venv-mp`, pinned `requirements.txt`; nothing in `src/` imports it (AGENTS.md, line 208).

### 1.3 Measurement: OpenCV on a `SessionRecorder`-like MKV (container, Linux)

Built a 150-frame H.264 MKV the way `SessionRecorder` does (Annex-B AUs, extradata = SPS+PPS, `time_base 1/1000`, no
declared rate, irregular pts with gaps of 250 ms and 400 ms; muxed with PyAV), then read it with the experiment's
pinned **opencv-contrib 5.1.0.95** (headless wheel) and 4.10.0:

| Quantity | Value |
|---|---|
| `CAP_PROP_FPS` | 30.30 (guessed by FFmpeg; true mean 26.9) |
| `CAP_PROP_FRAME_COUNT` | 169 (true: 150 decoded) |
| `analyze_video.py` grid time vs true pts, max error | **664 ms** (at the end, 5.6 s clip) |
| `CAP_PROP_POS_MSEC` after `read()` vs true pts, max error | **0.000 ms** |

Windows OpenCV uses the same FFmpeg backend (`opencv_videoio_ffmpeg*.dll`) *(inferred; Phase 1 test confirms on a
real `session.mkv`)*.

## 2. Recommended integration

```
[unchanged]  Android ─ scrcpy ─ AdbTransport ─ H264Decoder ─ ScrcpyCaptureSink ─ RingBufferEngine ─┬─ VideoViewer
[unchanged]                         └─ SessionRecorder (record=1) ─► session.mkv ──────────────┐    │
[new, C++]                                                                                     │    └─ FrameFeedServer
                                                                                               │       (IFrameObserver)
             latest-frame slot: shared_ptr<const Frame> + seq; pipe thread answers "NEXT <seq>" │
             \\.\pipe\ScrcpyDartTrainerFrames (byte mode, 1 client)                             │
[new, Py]    phone_source.PhoneSource.read() ── same contract as tracker.Source.read()          │
[unchanged]  FacePipeline.process(bgr, ts_ms) ─ gaze.py ─ export.TrackWriter (mirai-face-track/0)
[Phase 1]    analyze_video.py session.mkv  ── t_ms from CAP_PROP_POS_MSEC ◄───────────────────────┘
```

Reused as is: `AdbTransport`, `ScrcpyStreamSource`, `H264Decoder`, `FrameView`, `IFrameSink`, `IVideoSource`,
`IStreamTap`, `CaptureSession`, `SessionRecorder`, `ScrcpyCaptureSink`, `RingBufferEngine` + `IFrameObserver`,
`PlaybackController`, `VideoViewer`, the control pipe and `CaptureIpc.ahk`; on the Mirai side `FacePipeline`,
`gaze.py`, calibration, `export.py`, `overlay.py`, the tracker loop.

**`FrameFeedServer` (one header, `ringbuffer_engine/examples/`, same pattern as `ScrcpyCaptureSink.hpp`):**

- `onFrameAvailable(const Frame& f)`: under a small mutex, `latest_ = f` (copies the `shared_ptr`, not pixels),
  `latestSeq_ = f.meta().sequence`, notify a condition variable. O(1), never blocks on the client: the capture thread
  never waits for MediaPipe.
- Pipe thread: `CreateNamedPipeW(L"\\\\.\\pipe\\ScrcpyDartTrainerFrames", PIPE_ACCESS_DUPLEX, PIPE_TYPE_BYTE |
  PIPE_READMODE_BYTE | PIPE_WAIT, 1, ...)`. Request line `NEXT <lastSeq> <timeoutMs>\n`. Reply: fixed header then
  pixels written straight from the frame's vector (no intermediate copy):

  | field | type | meaning |
  |---|---|---|
  | magic, version | u32, u16 | `"MFF0"`, 1 |
  | status | u16 | 0 frame, 1 timeout (no newer frame), 2 bad request |
  | seq | u64 | `FrameMeta::sequence` (gaps = frames the client did not take) |
  | capture_us | i64 | `FrameMeta::captureTime`, steady_clock µs |
  | sent_us | i64 | steady_clock µs when the reply is written (queue age = sent − capture, same clock) |
  | width, height, stride | u32 ×3 | stride = width×3 today |
  | format | u32 | `rbe::PixelFormat` (BGR24 = 0) |
  | bytes | u32 | payload size |

- Latest-frame policy by construction: there is no queue; holding at most two frames alive (the slot + the one being
  written) costs ≤ 2 × 2.76 MB at 720p.

**Python `PhoneSource`** (`experiments/face_tracking_mediapipe/phone_source.py`): opens the pipe with stdlib
`open(r"\\.\pipe\ScrcpyDartTrainerFrames", "r+b", buffering=0)`, sends `NEXT`, `readinto` a preallocated
`bytearray`, `np.frombuffer(...).reshape(h, w, 3)` (stride = w×3) → same `read()` contract as `tracker.Source`:
`ts = capture_us / 1000`, `frame = seq`. Optional `--phone-start` sends one-shot `CONFIGURE ... ` + `START` on the
existing control pipe, exactly like `CaptureIpc.ahk`. No new dependency.

**Running mode for live:** VIDEO mode + pull of the newest frame. Each call processes exactly the frame whose time is
written, the result never belongs to another frame, latency is bounded by one inference, and drops are visible as seq
gaps. LIVE_STREAM adds an internal MediaPipe queue on top of our own latest-frame policy and has the row-timestamp
defect (§1.2).

## 3. Transport decision

| Option | Complexity | Latency / copies | Memory | Robustness | Debugging | Verdict |
|---|---|---|---|---|---|---|
| **A. Pull named pipe at `IFrameObserver`** | ~150 lines C++ header, ~100 lines Python, stdlib only | 1 kernel copy each way; ≈1–2 ms for 2.76 MB *(inferred)*; at most one frame old | ≤ 2 frames | disconnect = broken pipe on both sides; no shared state to corrupt; resolution travels per frame | readable header, can dump to file, a 20-line probe tests it without MediaPipe | **chosen** |
| B. Shared memory (named file mapping) + seq lock / event | similar C++ plus a seqlock or triple buffer; Python `mmap(tagname=)` + ctypes for the event | zero-copy read possible, saves ≈1–2 ms/frame | 2–3 frames fixed | torn reads, stale producer detection, remapping on resolution change, orphaned mapping after crash | invisible state; harder | only if A's copy cost shows up in Phase 2 measurements |
| C. Push named pipe / TCP stream of every frame | simple writer, but needs its own drop policy against back-pressure | queue grows or writer blocks the capture path unless a drop thread is added | grows | blocking `WriteFile` would stall the capture thread | fine | rejected (reintroduces the queue we want to avoid) |
| D. Tee raw H.264 (`IStreamTap`) to Python and decode there | small C++, but Python needs PyAV or an ffmpeg subprocess | second decode of every frame on the Q9550 | – | must start at an IDR | – | rejected (double decode, new dependency) |
| E. New exe with its own `CaptureSession` | duplicates the service | – | – | `pkill` in `cleanupStaleServer` kills the other session | – | rejected (competes for the device) |
| F. Virtual webcam (OBS/DroidCam) | – | – | – | – | – | excluded by the brief |

Why A over B: the copy saved by shared memory is ~1–2 % of a frame's inference budget (40–100 ms estimated for the
Q9550 in the spike report), while B adds the only genuinely tricky code (synchronisation and lifetime across two
processes). TCP on 127.0.0.1 would be as simple as the pipe; the pipe matches the existing control channel and needs
no port or firewall question.

## 4. Performance on the Q9550 (8 GB RAM, 4 cores, SSE4.1) — all *inferred* until Phase 0/2

| Stage | Cost estimate | Lever |
|---|---|---|
| H.264 decode 1280×720@30, one thread | ~8–15 ms/frame | ask the phone for less: `cameraSize=640x480` (existing CONFIGURE) |
| `sws_scale` to BGR24 with accurate flags | ~5–10 ms/frame at 720p | same |
| ScrcpyCaptureSink zero-fill + copy | ~2–3 ms/frame at 720p | none needed |
| VideoViewer GDI at 60 Hz | a few % of one core | minimise the window |
| Pipe copy | ~1–2 ms per *pulled* frame | pulled ≤ inference rate |
| Python resize + BGR→RGB | ~2–4 ms | process at 640×480 or 480×360 |
| MediaPipe inference | 40–100 ms (spike estimate) | resolution barely matters (spike hypothesis) |

- **Throughput:** capture_service decodes every phone frame (~1 core at 720p30 *(inferred)*); MediaPipe runs at its
  own 10–25 fps and skips the rest. Expected skip ratio at 30 fps camera: 20–70 %.
- **Latency (live, glass to result):** phone encode + USB + one-frame parser lag (~33 ms) + decode (~15–25 ms) +
  pull wait (0–1 inference) + inference → roughly 120–250 ms *(inferred)*. The measurable part on the PC is
  `sent_us − capture_us` (server side) plus Python receive → result.
- **RAM:** ring buffer 2.07 GB at 720p / 0.69 GB at 640×480 + MediaPipe process ≈ 200–240 MB (container) + Mirai if
  it runs. 640×480 from the phone is the cheapest lever for every stage; it gives the ~28 px eye width the spike
  measured at 640×480 (container). For Mode B (accuracy) 1280×720 recording may still be wanted: Phase 0/1 decide.
- **Timestamps on the live path:** `capture_us` is post-decode arrival time: about one frame late and carrying USB
  burst jitter. MediaPipe gets `int(capture_us/1000)`; `pipeline.py` already bumps equal values by 1 ms; the CSV keeps
  the unbumped float time. Never resampled, never evenly spaced.
- **Clock domain:** `sent_us` and `capture_us` are both server steady_clock, so queue age needs no cross-process clock
  assumption.

## 5. Failure handling

| Event | Service (C++) | Python (`PhoneSource` / tracker) |
|---|---|---|
| Phone unplugged / adb drops | `ScrcpyStreamSource` reports `onSourceError` (printed); no new frames | `NEXT` returns `status=1` after `timeoutMs` (e.g. 500 ms); overlay "Telefon: kein Bild seit N s"; window stays; recording stays open, the gap is visible in `t_ms`; meta counts gaps and longest gap |
| `STOP` / new `START` | observer stays registered (engine lives for the process); seq keeps increasing across sessions | same as above, then frames resume automatically |
| Resolution change (new START with other `cameraSize`, other camera) | header carries new w/h/stride | reallocate buffer; processing size (`--res`) stays, so MediaPipe input is unchanged; an open recording is closed and a new one started, like keys 1–4 today (`tracker.py:324-329`) |
| Rotation | camera sensor orientation is fixed; turning the phone does not change the stream *(inferred)*; upright face via `captureOrientation` on the phone | if the face is sideways, restart with another `captureOrientation`; mirrored image → flip in Python and say so in meta (Phase 2 decides) |
| Viewer paused (Space/step) | `setAcceptingFrames(false)`: no seq, no observer call | treated as "kein Bild"; overlay hint "Darts-Viewer pausiert?" |
| Python slow | nothing queues; at most 2 frames held | seq gaps counted (`frames_skipped`) and shown |
| Python quits / crashes | `ReadFile`/`WriteFile` fails → close handle → wait for next client | – |
| Service quits | – | `open()`/read fails → retry every 1 s, message "Capture-Service nicht erreichbar" |
| Service shutdown | after `viewer.show()` returns: `session->stop()` (already there), then `engine.removeObserver(feed)`, then process exit (the feed thread is detached like `ipcThreadMain`; the feed object is heap-allocated and not destroyed, so a blocked `ConnectNamedPipe` cannot touch freed memory) | – |
| MediaPipe timestamp rule | – | VIDEO mode needs strictly increasing ms: steady-clock times rise across START/STOP and service restarts; `pipeline.py` bumps duplicates |

## 6. Implementation phases (each testable alone)

- **Phase 0 – facts, no code (Manu, ~15 min).** On the Q9550 PC: does `rbe_capture_service.exe` run there? Task
  Manager CPU % of the service with the front camera at 1280×720@30 and at 640×480@30 (camera sizes from
  `scrcpy --list-camera-sizes`). Record 60 s with `record=1` and run
  `ffprobe -v error -select_streams v:0 -show_entries packet=pts_time -of csv=p=0 session.mkv` → inter-frame deltas
  (how many < 5 ms = bursts, how many > 50 ms = gaps).
- **Phase 1 – Mode B, recorded analysis (Python only).** `analyze_video.py`: `t_ms = CAP_PROP_POS_MSEC` (minus the
  first frame's value), meta `time_source="container_pts"`, `frames` = frames actually read, warn when grid and pts
  disagree by > 1 frame. Unit test with a small synthetic VFR MKV (skipped without OpenCV).
- **Phase 2 – frame feed, no MediaPipe.** `FrameFeedServer.hpp` + hook in `capture_service.cpp`;
  `python phone_source.py --probe 60` prints fps pulled, seq gaps, queue age p50/p95, resolution, and saves the first
  frame as PNG (orientation/mirror check).
- **Phase 3 – tracker source.** `tracker.py --phone [--phone-start --facing front --size 640x480
  --orientation 90]`, VIDEO mode, overlay shows "verworfen" (seq gaps) and age; recording writes capture time and
  `frame = seq`; meta: source kind, camera config, `time_source="capture_service_steady_clock_post_decode"`,
  `frames_skipped`, gaps.
- **Phase 4 – LIVE_STREAM row fix.** Write a row only when a new result arrived, with `t_ms = result_ts`. Small and
  independent; also fixes the webcam path.
- **Phase 5 – optional, needs E4.** Device PTS via `send_frame_meta=true` (Darts: `AdbTransport` args, a 12-byte
  header parser before `H264Decoder::feed`, `FrameView.ptsUs` and `SessionRecorder` pts from the device). Larger; it
  touches the Darts product and the recording format.

## 7. Exact file impact

**Video-Analysis-App**

| File | Phase | Change |
|---|---|---|
| `ringbuffer_engine/examples/FrameFeedServer.hpp` | 2 | **new** (observer + pipe thread) |
| `ringbuffer_engine/examples/capture_service.cpp` | 2 | include, `new FrameFeedServer`, `engine.addObserver`, start thread, `removeObserver` after `session->stop()`, one line in the command help |
| `ringbuffer_engine/README.md` | 2 | short section "Frame-Feed-Pipe" |
| untouched | – | everything in `VideoCaptureSource/Capture/` (`AdbTransport.*`, `ScrcpyStreamSource.*`, `H264Decoder.*`, `FrameView.h`, `IFrameSink.h`, `IVideoSource.h`, `IStreamTap.h`, `CaptureSession.*`, `SessionRecorder.*`), `ringbuffer_engine/include/**`, `src/**`, `ScrcpyCaptureSink.hpp`, `CMakeLists.txt` (header-only in an existing target), `ScrcpyTrainer/**` incl. `Core/CaptureIpc.ahk` |
| Phase 5 only | 5 | `AdbTransport.cpp`, `ScrcpyStreamSource.cpp`, `H264Decoder.*`, `SessionRecorder.*` |

**Mirai-Bastel** (all inside `experiments/face_tracking_mediapipe/`)

| File | Phase | Change |
|---|---|---|
| `analyze_video.py` | 1 | pts time, meta fields |
| `tests/test_phone_source.py` | 1–3 | **new**: VFR timing (skip without cv2), header parse, seq-gap/age counting with a fake byte stream (no Windows) |
| `phone_source.py` | 2–3 | **new**: pipe client, `PhoneSource`, `--probe`, optional one-shot CONFIGURE/START |
| `tracker.py` | 3, 4 | `--phone*` args and source choice, overlay lines, meta extra; Phase 4 row fix |
| `README.md` | 1–3 | Windows steps for Manu |
| `docs/research/MEDIAPIPE_FACE_TRACKING_FEASIBILITY_2026-12-17.md` | end | short results section |
| untouched | – | `pipeline.py`, `gaze.py`, `export.py` (CSV schema `mirai-face-track/0` unchanged), `common.py`, `overlay.py`, `benchmark.py`, `eye_test.py`, `smoke_test.py`, `replay.py`, `requirements.txt`, all of `src/`, Mirai's `requirements*.txt` |

## 8. Acceptance tests (objective)

| Area | Test | Pass |
|---|---|---|
| Connection | `--phone-start` (or AHK F7), then `phone_source.py --probe 60` | first frame ≤ 15 s after START; 60 s without error |
| Frame delivery | probe counts frames pulled and seq range | pulled + skipped = seq range; no frame twice |
| Latest-frame policy | probe with an artificial 200 ms sleep per frame | queue age p95 < 1 frame interval + 5 ms (no growth over 60 s); service RAM flat |
| Latency | probe: `sent_us − capture_us` p50/p95; tracker: receive → result | reported; Phase 3 live criterion agreed after Phase 0 numbers |
| Stability | 10-min tracker run (`--phone`, VIDEO, 640×480) | no growth in service RAM/Python RSS beyond 5 %; fps in last third ≥ 90 % of first third |
| Disconnect | unplug USB 10 s, replug, START again | window stays, message shown, tracking resumes without restart; gap in CSV `t_ms` |
| Shutdown | close tracker; close viewer; kill tracker mid-read | service keeps running / exits cleanly; no hang > 2 s |
| Resolution change | STOP, CONFIGURE other `cameraSize`, START | new size shown; recording split into two files with correct `resolution` |
| Orientation / mirror | hold up a sheet with "LINKS" written on it, raise your own left hand | text readable (unmirrored) and upright in the probe PNG; L/R conventions as in `export.py` meta |
| Timestamps (live) | CSV of a 60-s recording | `t_ms` strictly increasing; no evenly spaced resampling (deltas show real jitter); `frame` = seq with gaps = skipped |
| Timestamps (recorded) | `analyze_video.py session.mkv` vs `ffprobe` packet pts | every `t_ms` equals the container pts within 0.5 ms; frame count equals ffprobe's packet count |
| MediaPipe output | eye-test movements (left/right/up/down, blink) in front of the phone vs webcam | same signs and order of magnitude as the webcam run of `eye_test.py`; blink count 3/3 |

## 9. Decisions

**Artist (Manu)** — see the German table at the top: E1 Darts-repo change approval, E2 order of modes, E3 who starts
the camera session, E4 device timestamps (Phase 5).

**Engineering (set here, revisable):** pull named pipe at `IFrameObserver` (not shared memory); VIDEO mode for the
phone; phone camera size as the main performance lever (number after Phase 0); no change to `FacePipeline`, `gaze.py`,
calibration or CSV columns; meta carries provenance (`time_source`, camera config, skips, gaps); `analyze_video.py`
uses container pts; Python never holds the control pipe.

**Open facts (not decisions):** does the Darts build run on the Q9550 PC; how often USB bursts occur in a real
`session.mkv`; whether scrcpy mirrors the front camera; whether `capture_orientation` rotates the camera stream on
Manu's phone.

## 10. Sources

- Video-Analysis-App @ `96583f1`: `VideoCaptureSource/Capture/{FrameView.h, IFrameSink.h, IVideoSource.h,
  IStreamTap.h, CaptureSession.*, ScrcpyStreamSource.*, H264Decoder.*, AdbTransport.*, SessionRecorder.*}`,
  `ringbuffer_engine/{include/rbe/*, src/RingBufferEngine.cpp, src/PlaybackController.cpp, examples/ScrcpyCaptureSink.hpp,
  examples/capture_service.cpp, CMakeLists.txt}`, `ScrcpyTrainer/Core/CaptureIpc.ahk`.
- Mirai-Bastel @ `3c7157e8`: `experiments/face_tracking_mediapipe/{tracker,pipeline,common,analyze_video,export}.py`,
  its `README.md` and `requirements.txt`, `docs/research/MEDIAPIPE_FACE_TRACKING_FEASIBILITY_2026-12-17.md`,
  `docs/architecture/REFERENCE_HARDWARE.md`, `experiments/video_reference_spike/prepare_reference.py`, `AGENTS.md`.
- scrcpy v3.3.4 `doc/develop.md` (frame header, standalone-server options).
- Container measurement 2026-12-17: synthetic VFR MKV, PyAV mux, OpenCV 4.10.0 and opencv-contrib-python-headless
  5.1.0.95 (Linux).

---

## 11. Entscheidungen (Manu, 2026-12-17)

Manu übernimmt die Empfehlungen zu E1–E4 („wir nehmen deine Empfehlungen", 2026-12-17):

- **E1:** Ja. `rbe_capture_service.exe` bekommt die zweite Pipe nur für Bilder (`FrameFeedServer.hpp` + Hook in
  `capture_service.cpp`). Ergänzung aus dem Thread: Der Ringpuffer wird für die Gesichtssitzung klein gestellt, nicht
  umgangen. Schalter `CONFIGURE bufferSeconds=<s>` über `RingBufferEngine::reconfigure()`. Für das Darts-Training
  bleiben 25 s die Voreinstellung.
- **E2:** Zuerst Modus B (Aufnahme + Nachauswertung, Phase 1), danach Live-Vorschau A (Phasen 2–4).
- **E3:** Der Mirai-Tracker startet die Handykamera selbst (`--phone-start`, einmalige `CONFIGURE`/`START` wie AHK).
  Darts-Training und Gesichtsaufnahme laufen nie gleichzeitig.
- **E4:** Echte Handy-Zeitstempel (`send_frame_meta`, Phase 5) werden erst nach Phase 0/1 entschieden, anhand einer
  echten `session.mkv`.

Fakt (Manu, 2026-12-17): Die Darts-App ist auf dem Q9550-PC gebaut, getestet und läuft.

## 12. Phase 0 results (Manu, Q9550, 2026-12-17) and E4

Measured by Manu on the reference PC (Task Manager, whole machine = 4 cores), `rbe_capture_service.exe` with the ring
buffer set to 1 s (`bufferSeconds`, built by Manu in the Darts repo), 60-s recording:

| Camera size | CPU | RAM |
|---|---|---|
| 640×480 | ≈ 30 % (≈ 1.2 cores) | ≈ 54 MB |
| 1280×720 | ≈ 40 % (≈ 1.6 cores) | ≈ 110 MB |

Higher than the §4 estimate (~1 core at 720p); the small difference between the sizes points to size-independent
costs (viewer, adb, recorder) *(inferred)*. RAM matches 1 s of buffer.

`session.mkv` packet times (`ffprobe`, 65.7 s, 1 966 frames, 29.9 fps mean): frame delta p50 33 ms, p5 25 ms,
p95 42 ms, p99 47 ms, max 85 ms; 7 frames arrived as bursts (< 5 ms apart) in two USB stalls (≈ 10 s and ≈ 64.5 s).
Frame number / 30 fps would be ≈ 200 ms off at the end.

**E4 (Manu, 2026-12-17, „ok"):** no device timestamps for now (Phase 5 not built); revisit if later recordings show
markedly more stalls. **Phase 1 started** the same day.
