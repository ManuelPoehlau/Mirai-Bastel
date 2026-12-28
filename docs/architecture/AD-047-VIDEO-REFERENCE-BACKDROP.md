# AD-047 — Video reference behind the likeness camera: libmpv into the AD-042 backdrop, session-only

**Status:** **ACCEPTED and BUILT (2026-12-10)** — Manu 2026-12-10: „die Machbarkeitsstudie fiel sehr positiv aus und
Claude gibt das Go“, then „bauen“ to the offer „write the AD first (video as a second source for the photo backdrop,
session only, no Undo), then build“. The AD was written and built in one go: it hits no stop point (§11). Every
engineering value below is `PROVISIONAL` until Manu's Praxistest (§13). Implementation note §14. **Addendum §15
(2026-12-10, Manu „bauen wir das erstmal so“):** the video lane above the timeline and its navigation range; Praxistest §15.4.
**Addendum §17 (2026-12-28, AD-053 §5.8):** video and timeline in sync while a capture layer belongs to the loaded take.
**Mode (M5):** Architecture Gate (Type C) + promotion of spike code into `src/` (M3), ordered by Manu.
**Baseline:** `main` @ `64f5025` (the spike's tip; it already contains AD-042 M5b, `325fcf2`).
**References (binding):** [VIDEO_REFERENCE_SPIKE_2026-12-09](../research/VIDEO_REFERENCE_SPIKE_2026-12-09.md) §3, §5.1,
§8, §9, §11, §13 (reference-PC run) · [AD-042](AD-042-LIKENESS-CAMERA-M1.md) §7 (backdrop seam), §8.1 (two-step load),
§18.2 (compare modes), §18.3 (photo fit), §20 / §21 (marks, model points) · [AD-040](AD-040-LOOKDEV-LD3-QUALITY.md)
§15.2 (LookDev stored frame and `_backdrop_signature`) · [AD-027](AD-027-INTERACTION-LAYER-SESSION-SLOT.md) §3.4
(camera-touching code stays in `Application`) · [REFERENCE_HARDWARE](REFERENCE_HARDWARE.md).

## Kurzfassung für Manu (Deutsch)

- Im Panel „Kamera“ gibt es unter „Foto“ den neuen Abschnitt **„Video“**: **„Video laden …“** legt ein Video in den
  Hintergrund der aktiven Kamera – an die Stelle des Fotos, mit Rahmen, Deckkraft, „Hinter / Vor / Wischen“, „Nur Foto
  (halten)“, Drehen / Verschieben / Spiegeln und Umriss wie beim Foto. Das Foto bleibt erhalten und kommt zurück, wenn
  du das Video entfernst.
- **Seit §15 (2026-12-10):** `<` · Play/Pause · `>`, die Anzeige „Bild 123 / 599 · 4,10 s“ und die Spur zum Ziehen
  stehen in der **Videoleiste** über der Zeitleiste (volle Breite, erscheint von selbst, solange ein Video geladen ist).
  Im Panel bleiben Laden, Entfernen, die Info-Zeile und neu der **Bereich `Von`–`Bis`** der Spur (nur zum Navigieren,
  Abspielen läuft darüber hinaus).
- **Nur für diese Sitzung:** nichts davon kommt in die Szene, kein Rückgängig. Verlässt du die Kameraansicht, hält das
  Video an. Neue Szene, Kamera löschen, „Entfernen“ oder Mirai schließen geben es frei.
- **Merkpunkte und Pfeile** gehören zum Foto: solange ein Video zu sehen ist, sind sie ausgeblendet und „Setzen“ ist
  gesperrt.
- Am besten mit einer **Arbeitskopie** (H.264 All-Intra, feste Bildrate, 720p oder 1080p):
  `prepare_reference.py` macht sie aus deinem Handyvideo. Nur damit stimmen Bildnummern und ±1 exakt.
- **libmpv ist optional** (kein Python-Paket): ohne `vendor\libmpv\libmpv-2.dll` (+ `vulkan-1.dll`) ist „Video laden …“
  ausgegraut, mit dem Grund als Tooltip. Der Rest von Mirai merkt nichts.
- **Offen für dich (vor jeder Weitergabe von Mirai):** die Lizenzfrage. Der libmpv-Build ist GPL; für deine eigene Arbeit
  folgt daraus nichts (§10).

## 1. What exists (M1 of the Dev System)

- **AD-042 backdrop:** `viewport.backdrop.Backdrop` (gate, passepartout, an RGBA `image` + `image_serial`, four NDC
  corners, opacity, placement, wipe) drawn by `viewport.backdrop_pass.BackdropPass` (one RGBA8 texture uploaded once per
  serial, rows flipped to GL order). `Application._push_backdrop()` builds it from the `LikenessSession` the
  `LikenessRoom` owns. LookDev keys its stored frame on `Viewport._backdrop_signature()` (AD-040 §15.2).
- **The spike** (`experiments/video_reference_spike/`, 2026-12-09/10): a ctypes binding of libmpv's documented C API
  rendering into an app-owned texture + FBO on the GL thread; on the reference PC 0 wrong frames in 15 clips, ±1 by
  exact seek p95 18 ms (720p all-intra) / 33 ms (1080p), Mirai's frame p95 ≤ 16 ms while playing or stepping **with
  two decoder threads** (mpv's default starved the main thread: p95 42 ms), `dxva2-copy` slower than software.
  Recommendation §8/§11: Go for exactly this integration.
- **Tried and rejected:** hardware decoding (spike §13.2), keyframe seeks for scrubbing (land up to a GOP away, §5.1
  point 4), `frame-step` for ±1 (paced by playback, §5.1 point 3), a dedicated render thread (§3.1, not needed).
  Nothing about video existed in `src/` before.

## 2. The backdrop seam gains an external texture (`src/viewport/backdrop.py`, `backdrop_pass.py`)

```python
@dataclass(frozen=True)
class Backdrop:
    ...
    texture: int = 0                      # a GL texture name someone else owns (the video's), 0 = none
    texture_size: tuple[int, int] = (0, 0)

    @property
    def has_image(self) -> bool: ...      # an `image` or a `texture`
```

- `image` and `texture` are exclusive (`ValueError`); a texture needs a positive size and four corners, like an image.
  The texture must be GL-oriented (row 0 = the picture's bottom), the convention `_upload()` produces for a photo;
  libmpv gives it with `MPV_RENDER_PARAM_FLIP_Y = 1` (spike §3, verified through `BackdropPass` on both machines).
- `BackdropPass.draw_image()` binds the texture name and never uploads or deletes it; the photo path is unchanged.
  `Viewport.set_backdrop()` still drops the pass's own uploaded photo when the new backdrop carries no `image`.
- `image_serial` keeps its meaning „a new picture“: for a texture it is the video's frame serial, so
  `_backdrop_signature()` changes once per **new** video frame. Consequence (spike §8 catch): in LookDev a **playing**
  video re-renders the stored frame every video frame (no stored-frame saving, refinement restarts); a paused video is
  as stable as a photo. **Accepted** (`PROVISIONAL`): LookDev with a playing video is an edge case; keeping the
  backdrop out of the stored frame would need a second composite path. The probe measures it (§12).
- No mipmaps for the video (linear filtering; spike §8): a 1080p video in a small gate may alias slightly.

## 3. Modules

| File | What | GL |
|---|---|---|
| `src/mirai/media/libmpv.py` | the ctypes binding of libmpv's documented C API (client.h, render.h, render_gl.h) — the spike's `mpv_gl.py` trimmed (no measurement code, no PE reader): `find_library()` / `availability()`, `MpvVideo` (texture + FBO owned by Mirai, async commands, non-blocking event pump, the render call only on `MPV_RENDER_UPDATE_FRAME`, GL state saved and restored around every mpv call) | yes |
| `src/mirai/media/video_reference.py` | `VideoReference`: pure logic over a backend (frame numbers, ±1, coalesced scrubbing, play / pause, end of file, the frame serial); tested headless against a fake backend | no |
| `controllers/likeness_room.py` | the session's video: load (two steps, like the photo), play / pause / step / seek / scrub, remove; the refusals | no |
| `Application` | creates the backend in the tick (GL current), pumps and renders it each tick, pushes the backdrop, releases it | via the backend |
| `src/gui/likeness_model.py` / `likeness_panel.py` | the section „Video“ | no |

`src/viewport` stays free of `src/mirai` and of libmpv: it only ever sees a texture name (VIEWPORT_V02 §2).

## 4. libmpv is optional (no new Python dependency)

- Not in `requirements*.txt`. Search order: the environment variable `MIRAI_LIBMPV` (a path to the DLL), then
  `vendor/libmpv/` at the repository root (git-ignored; Windows: `libmpv-2.dll`, plus `vulkan-1.dll` next to it,
  spike §9), then the system's names (`libmpv-2.dll`; `libmpv.so.2`). Nothing under `experiments/` is searched.
- `availability()` only tries to load the library once (cached): no mpv core is created at start. Without it the
  panel's „Video laden …“ is disabled and its tooltip names the reason and the folder; every other feature runs as
  before. A DLL that loads but fails later (an old client API, a broken build) refuses the load with one status line.
- Required client API: ≥ 2.0 (libmpv 0.35+); `MPV_RENDER_PARAM_RENDERER` is passed only from API 2.7 on (spike §3).

## 5. libmpv settings (fixed by the reference-PC run)

`vo=libmpv`, **`hwdec=no`** (§13.2), **`vd-lavc-threads=2`** (§13.3: default threads → frame p95 42 ms), renderer
`gpu` with `profile=fast`, `audio=no`, `keep-open=yes`, `pause=yes` at load, `hr-seek=yes`,
`hr-seek-framedrop=no`, `video-timing-offset=0`, `demuxer-max-back-bytes=50MiB`, no config, no scripts, no OSC,
no input bindings. Render parameters: the Mirai FBO, `FLIP_Y=1`, `BLOCK_FOR_TARGET_TIME=0`.

## 6. Session model (all `PROVISIONAL`)

- **One video per session**, attached to the camera it was loaded for (the active one). Loading a video for another
  camera releases the first (one mpv core ≈ +15–65 MB RSS, spike §13.1).
- **It replaces that camera's photo in the backdrop** while loaded; the photo stays on the camera (and in the scene
  file) and returns on „Entfernen“. „Foto ein“ and „Deckkraft“, the compare modes, „Nur Foto (halten)“, the photo fit
  (roll, shift, crop scale, mirror) and the outline apply to the video as they do to the photo; „90° drehen“ does not
  (photo pixels only). The gate's aspect follows the **video's** size, as it follows a photo's (`frame_aspect`).
- **Marks and model points** (AD-042 §20/§21) are (u, v) on the photo: while the viewed camera shows a video they are
  not drawn, the arrows neither, and „Merkpunkte setzen“ is refused („Merkpunkte gelten dem Foto“). Marks per video
  frame would be time-dependent data — a later decision, not this AD.
- **Nothing is saved** (superseded 2026-12-27 by §16: the scene names the file): no field in `view.likeness`, no scene
  format change, no Core, no History. A scene replacement,
  deleting the camera, „Entfernen“, loading another video and closing the window release it.
- **Leaving the camera view pauses** it (no decode while nothing shows it); looking through again shows the same frame.
  A video attached to a camera other than the one looked through is not drawn and stays paused.

## 7. Transport

- **Frame number** = `round(t · fps)` with `fps` = mpv's `container-fps`; the last frame = `round(duration · fps) − 1`.
  Exact only for constant-frame-rate footage — hence the working copy (`prepare_reference.py`, spike §5.1 point 6).
  Without a frame rate the panel shows only the time, and ±1 falls back to `frame-step` / `frame-back-step`.
- **±1** = an exact seek to the neighbour's time, `seek <(n ± 1) / fps> absolute+exact` (spike §5.1 point 3: the
  fastest ±1, and correct for MJPEG too). A step while the previous one is still on its way counts from the pending
  target, so holding the button never loses frames. A step while playing pauses first. Clamped to 0 … last.
- **Timeline drag** = coalesced exact seeks: a new seek only after the previous one has shown its frame
  (`MPV_EVENT_PLAYBACK_RESTART`), or after 0.5 s; on release an exact seek to the frame under the pointer.
- **Play** at the last frame starts again at 0. At the end of the file mpv pauses on the last frame (`keep-open`).
- No keys (panel buttons only, like the dolly zoom): every binding waits for Manu's „Taste passt“ (AGENTS.md §7).

## 8. The tick and the lifetime (`Application`)

- „Video laden …“ → `LikenessRoom.load_video(index, path)` sets a pending load and the status line
  „Video wird geladen …“; the tick after the frame that showed it creates the backend **with the GL context current**
  (`mpv_render_context_create` needs it), hands it to the room and sends `loadfile`. A file mpv cannot open ends in
  `MPV_EVENT_END_FILE` with an error: status line „Video: … lässt sich nicht öffnen“, released.
- Each tick while a video exists: `pump()` the events (non-blocking), the room's scrub step, then
  `render_if_needed()`; a new frame pushes the backdrop again (new serial) only when the camera with the video is the
  one looked through. The render call happens before `Viewport.render()` on the same context (GL's in-order execution:
  no fence, spike §3).
- Release: `mpv_render_context_free` (GL current) → `mpv_terminate_destroy` → FBO and texture. `main.py` releases the
  video in the window's `on_close` while the context still exists. A release while playing pauses first (spike §5.1
  point 9: ≈ 200 ms when playing, 3–13 ms paused).

## 9. Captures and LookDev

A capture draws the backdrop only when it asks for it (AD-042 §7.4) — the video's texture like the photo's. LookDev: §2.

## 10. Licence (open for Manu, `[O]`)

The shinchiro Windows builds are GPL (mpv's default; spike §9). For Manu's own use nothing follows. **Before Mirai is
distributed** with libmpv, Manu decides: GPL for that distribution, an LGPL build (`-Dgpl=false`), or no bundled DLL.
The repository ships no DLL (`vendor/` is git-ignored).

## 11. Stop points checked

No Core change, no scene format, no Undo, no required dependency (libmpv optional, not in `requirements*.txt`), no
key, existing photo behaviour unchanged (the photo path of `BackdropPass` and `_push_backdrop` is the same code with
the same arguments; its tests are unchanged and run). Promotion of the spike's binding into `src/` is what Manu ordered
(„bauen“ on the Go). → No stop; built in the same session.

## 12. Tests and probe

- **Headless:** `tests/test_video_reference.py` — `VideoReference` against a fake backend (frame math, ±1 from a
  pending target, clamping, play at the end, coalesced scrub + release, frame-step fallback without fps, serial per
  frame, release); `tests/test_likeness_video.py` — the room and `Application` with an injected fake backend (two-step
  load, the backdrop carries the texture and the video's aspect, the photo returns on remove, marks hidden and the tool
  refused, leaving pauses, delete / scene reset / another load release, nothing in the saved `view.likeness`,
  `availability` refusal); `tests/test_gui_likeness_model.py` — the section's rows and enabled states.
- **GL (own process):** `tests/test_gl_likeness_backdrop.py` — an external texture is drawn through `BackdropPass`
  upright and never deleted by it; the photo path is untouched.
- **libmpv end to end (skipped without libmpv):** `tests/test_gl_video_reference.py` — a generated CFR clip (ffmpeg),
  real `MpvVideo`: load, the first frame in the texture, ±1 and an exact seek land on the right frame (a burnt-in
  colour code), release frees the GL objects.
- **Probe on the reference PC:** `experiments/drag_cost/probe_video_reference.py` (the `probe_likeness.py`
  conventions): free · camera view + photo · video paused · playing · back step every 4th frame · scrub · playing +
  stroke · LookDev + video paused / playing · free after; targets `PROVISIONAL`: paused within +1 ms of the photo row,
  every other row frame p95 < 16.7 ms.

## 13. Praxistest für Manu (Deutsch, ca. 15 Minuten)

*(Schritt 3 „Zeitleiste ziehen“ meint seit §15 die Spur der Videoleiste; das Panel hat keinen Schieberegler mehr.)*

Vorbereitung (einmal, PowerShell im Repo-Ordner, Branch `claude/video-reference-backdrop`):

1. Die beiden DLLs aus dem Spike-Ordner nach `vendor\libmpv\` kopieren:
   `mkdir vendor\libmpv; copy experiments\video_reference_spike\libmpv\*.dll vendor\libmpv\`
2. Eine Arbeitskopie deines Gesichtsvideos (falls noch nicht da):
   `python experiments\video_reference_spike\prepare_reference.py C:\pfad\dein_video.mp4 --height 720 --ffmpeg C:\ffmpeg\bin\ffmpeg.exe`
3. Messlauf (≈ 3 min, Ausgabe bitte mitschicken):
   `python experiments\drag_cost\probe_video_reference.py > probe_video.txt`
   (ohne `--video` nimmt er `experiments\video_reference_spike\clips\720p30_h264_intra.mp4`).

Ausprobieren (`python src\main.py`, eine Szene mit Kopf):

1. „Kamera [+]“ → „Neu aus Ansicht“ → „Durchschauen“. Unter „Video“: **„Video laden …“**, deine Arbeitskopie wählen.
   Das Video erscheint im Rahmen hinter dem Modell, der Rahmen hat das Seitenverhältnis des Videos.
2. **Play**, dann während es läuft den Kopf drehen und einen Pinselstrich machen: bleibt Mirai flüssig?
3. Pause, dann **`<` / `>`** einzeln und gedrückt halten; die **Zeitleiste** ziehen und loslassen. Fühlt sich das
   direkt genug an, um ein bestimmtes Bild (z. B. Mund halb offen) zu finden?
4. „Vor“ mit Deckkraft, „Wischen“, „Nur Foto (halten)“, Umriss: alles wie beim Foto?
5. Kameraansicht verlassen und wieder hinein: das Video hielt an und zeigt dasselbe Bild. „Entfernen“: dein Foto ist
   wieder da.

Dein Urteil bitte hier eintragen:

| Punkt | Urteil |
|---|---|
| Flüssig beim Abspielen + Sculpten | |
| ±1 und Zeitleiste direkt genug | |
| Bedienung im Panel (Ort, Knöpfe, Anzeige) | |
| Merkpunkte bei Video aus: so ok, oder Merkpunkte pro Videobild gewünscht? | |

## 14. Implementation note — built (2026-12-10)

Branch `claude/video-reference-backdrop` from `main` @ `64f5025`. Built as decided in §2–§9; no deviation.

- **Where:** `viewport/backdrop.py` (`texture`, `texture_size`, `has_image`), `viewport/backdrop_pass.py` (binds an
  external texture), `viewport/viewport.py` (`has_image` in the signature and the draw slot); `mirai/media/libmpv.py`,
  `mirai/media/video_reference.py`; `controllers/likeness.py` (`video`, `video_camera`, `pending_video`,
  `video_serial`, `video_on`, `picture_size`); `controllers/likeness_room.py` (`video_refusal`, `load_video`,
  `video_step`, `video_tick`, transport setters, `remove_video`, `release_video`; marks / model points hidden while
  `video_on`); `Application` (thin `*_likeness_video*` entries, `_likeness_aspects` and `_push_backdrop` take the video,
  the tick, release on scene replacement / shutdown, pause on leaving the view, the marks refusal); `main.py`
  (`on_close` releases); `gui/likeness_model.py` (`VideoRow`, `video_state`), `gui/likeness_panel.py` (section
  „Video“), `gui/file_browser_model.py` (`VIDEO_FILTER`); `.gitignore` (`vendor/`).
- **The room creates the backend** through `LikenessRoom.video_backend` (default: `MpvVideo`) and asks
  `video_availability` (default: `libmpv.availability`); tests inject `tests/_video_fake.FakeBackend`.
- **Tests (container, 2026-12-10, Python 3.13, libmpv 0.37 / client API 2.2 from Ubuntu, llvmpipe):**
  `test_video_reference.py` 8, `test_likeness_video.py` 8, `test_main_wiring.py` (+ `on_close`, + the release),
  `test_gl_likeness_backdrop.py` (+ the external texture: upright, never deleted, GL state restored),
  `test_gl_video_reference.py` 2 with the real libmpv (frame 0, exact seeks to 10 / 23 / 4, −1, three held +1 from a
  pending target, release frees texture + FBO; the app path draws frame 12 in the gate) — all pass. Full-suite result:
  §14.1.
- **Probe, container (function check only, llvmpipe):** every row ran; `video paused` −3.7 ms p95 vs the photo row,
  playing 29 video frames/s, the stepping / scrub / stroke rows 15–17 ms p95 (llvmpipe samples the backdrop on the
  CPU), `lookdev video playing` 45 ms p95 (the accepted per-frame LookDev re-render, §2, on llvmpipe), `free after`
  −0.1 ms vs `free`. The reference PC decides.

### 14.1 Full suite

Container 2026-12-10, four parallel file shards of `tests/` (without GL) + the GL tests in their own process +
`experiments/morph_lab/tests`: 8 963 passed, 8 skipped; GL 537 passed; Morph Lab 49 passed. Two failures, neither
from this change: `test_layer_gate::test_every_mutating_method_and_menu_method_is_classified` (`set_morph_driver`,
known on `main` since `c4fa07c`) and `test_gui_imgui_window::test_paint_room_panel_and_a_stroke_through_the_window_…`
(a time-budgeted paint stroke under the load of four parallel shards; passes when re-run alone). Knife oracle not
run (no trigger file touched).

## 15. Addendum — the video lane and its navigation range (2026-12-10)

**Decision (Manu, 2026-12-10):** build the lane as proposed in
`PROPOSAL_VIDEO_REFERENCE_TIMELINE_2026-12-10.md` (project file, planning thread): „ok, bauen wir das erstmal so. Nach
einem Praxistest merke ich, ob wir was ändern müssen.“ **Artist (Manu's brief, same day):** a full-width lane above the
animation timeline; range controls in the panel „Kamera“; the range is navigation only; playback unrestricted (it runs
past „Bis“); an off-range indicator, no clamping and no jump; session only; no Undo; no handles for now.
**Engineering (`PROVISIONAL`, confirmed by nobody yet):** two stacked ImGui windows; a custom cell track; the range in
`LikenessSession`; „the edited end wins“; minimum span 2 frames; **the lane shows by itself while a video is loaded (no
own switch)**; **`< Play >` and the slider move out of the panel into the lane** (one home per control); video frames
stay 0-based (§7) while animation frames start at 1. Builds on branch `claude/video-reference-backdrop` @ `b56045f`.

### 15.1 What changes (and what does not)

- **Transport untouched.** `media/*` (`VideoReference`, `MpvVideo`) is not changed: the lane calls the existing
  `Application` video entries (`scrub_…`, `end_…_scrub`, `step_…`, `toggle_…_play`). Playback, ±1 and exact seeks clamp
  to `0…last` only; Play from the last frame restarts at 0, not at „Von“.
- **State:** `LikenessSession.video_range: (lo, hi) | None` (None = the whole video). `LikenessRoom.release_video()`
  resets it, so „Entfernen“, another video, deleting the camera and a scene replacement start from the whole video.
  Never saved (`view.likeness` unchanged), no History, no key.
- **Setters** (`LikenessRoom`, thin `Application` wrappers in the AD-047 block): `set_video_range(lo, hi)` (clamped to
  `0…last`, span ≥ 2; a „Von“ at or past „Bis“ moves „Bis“ to `last`, a „Bis“ at or before „Von“ moves „Von“ to 0; one
  status line says so; `0…last` is stored as None), `video_range_to_current("start" | "end")` (the frame shown or on its
  way, i.e. `VideoReference.frame`), `clear_video_range()`, `video_range_effective()` (None without a frame rate).
- **Lane** (`gui/video_lane_model.py` pure, `gui/video_lane_panel.py`): label „Video“, `<` Play `>` (hold repeats),
  the frame line (its width reserved for the widest value, so the track does not jitter), the track, the range label.
  The track maps `lo…hi` across its width with one equal cell per frame, the frame at its cell's centre
  (`frame_at_x`, `x_of_frame`); positions beyond the ends clamp to `lo` / `hi`. Press pauses and scrubs, drag = coalesced
  exact seeks, release = an exact seek to the frame under the pointer (§7 unchanged). Hover tooltip „Bild n“. Ticks:
  the smallest step of 1/2/5/10/25/… that keeps ≥ 6 px, every 5th taller. Off range: no playhead; an orange triangle
  at that edge with the frame number beside it. Without a frame rate: transport and time only, no track.
- **Layout** (`timeline_model`, additive; `strip_rect` and `TimelinePanel` unchanged): `VIDEO_LANE_HEIGHT = 40`,
  `LANE_GAP = 2`, `video_lane_rect(w, h, hud_inset, strip_open)` (on the strip while it is open, else where the strip
  would sit), `zone_bottom_inset(inset, open_, video_open=False)`. `ImguiLayer.draw` adds the window „Videoleiste“ and
  its rect to `panel_rects`. +42 px only while a video is loaded; the viewport is not resized (overlay, as the strip).
- **Panel „Kamera“ › Video:** „Video laden …“, „Entfernen“, the info line; new rows `Von` [int] + „Start = aktuelles
  Bild“, `Bis` [int] + „Ende = aktuelles Bild“ (fields commit on Enter or leaving the field), „Ganzes Video“ (disabled
  without a range). Slider and `< Play >` are gone from the panel.
- **Triad (side fix, seen in the screenshot):** in a bottom corner the orientation triad was covered by the timeline
  strip (before this change) and by the lane. `ImguiLayer.lane_inset` (last frame's strip + lane height) is added to
  its bottom inset in `main.py`.
- **Font (finding):** the default ImGui font is Latin-1 only (measured: no „ “ – … › ‹ ≈). The lane's texts use plain
  ASCII quotes and „-“; the range label is `78 - 244`. Older panel texts with „…“ (e.g. „Video laden …“) show „?“:
  pre-existing, not touched here.

### 15.2 Measured (container, 2026-12-10, llvmpipe, xvfb)

- Lane body per frame (`VideoLanePanel.draw`, 80 frames): p50 0.18 ms, p95 0.24 ms
  (`test_gui_video_lane_window.py::test_the_lane_costs_little`, budget 1 ms).
- `probe_video_reference.py` gained the row `video playing + lane` (the lane's per-tick model work on top of playing);
  container function check: same as `video playing` within noise, 30 video frames/s. The reference PC decides.
- Track width: at 1200 px window width the track is ≈ 740 px (the reserved frame line is wider than the proposal's
  estimate): 600 frames ≈ 1.2 px/frame, the range 78–244 ≈ 4.4 px/frame.
- Gate occlusion (screenshots, 16:9 video at 1280 × 900, 9:16 video at 1200 × 1900, strip and lane open): the gate's
  bottom edge stays just above the lane in both. „Rand“ (overscan) is the existing remedy if it does not.

### 15.3 Tests

New: `tests/test_gui_video_lane_model.py` (mapping round trip and monotonicity for n = 2 / 167 / 600 / 3000 and
sub-pixel cells, ends, off-range, tick step, lane state with / without a frame rate),
`tests/test_gui_video_lane_window.py` (xvfb: the lane only with a loaded video, above the strip or the HUD, zones above
it, no overlap; press / drag / release and a click seek exactly and leave the animation frame alone; the strip's scrub
and Play leave the video alone; transport, off-range side, Play's refusal outside the camera view; the panel's range
rows commit, the slider is gone; the cost). Extended: `tests/test_likeness_video.py` (range validation, start / end from
a pending ±1 target, reset on every release path, not in the scene file, playback and ±1 past the range with no seek
back, Play from the end restarts at 0, a lane drag clamps to the range and the release is exact, panel rows),
`tests/test_gui_timeline_model.py` (lane geometry for all four open / closed combinations; `strip_rect` unchanged).
`tests/test_gui_timeline_window.py` passes **unchanged**. Full-suite result below (§15.5).

### 15.4 Praxistest für Manu (Deutsch, ca. 20 Minuten)

Vorbereitung wie §13 (DLLs in `vendor\libmpv\`, Arbeitskopie). Branch holen (PowerShell im Repo-Ordner):

```
git fetch origin
git checkout claude/video-reference-timeline
python src\main.py
```

Eine Szene mit Kopf laden, „Kamera [+]“ → „Neu aus Ansicht“ → „Durchschauen“ → unter „Video“: „Video laden …“.

1. **Erscheinen:** Die Videoleiste erscheint unten über der Zeitleiste, ohne dass du etwas einschaltest. Einmal mit
   „Zeit [-]“ (Zeitleiste offen) und einmal mit „Zeit [+]“ (zu) anschauen: sitzt sie jeweils richtig?
2. **Ganzes Video ziehen**, dann einen Bereich setzen: im Panel „Kamera“ unter „Video“ bei `Von` z. B. 78 eintippen,
   Enter; dann mit `>` / Ziehen zu einem späteren Bild und „Ende = aktuelles Bild“ drücken. Rechts in der Leiste steht
   jetzt `78 - 244` (oder dein Bereich). **Triffst du jetzt ein bestimmtes Bild direkt** (Maus darüber: „Bild n“)?
3. **Über das Ende hinaus:** Play, und laufen lassen, bis es über „Bis“ hinaus ist; dann Pause und `<` / `>`. Erwartet:
   am rechten Rand ein orangefarbenes Dreieck mit der Bildnummer, die Zahl links läuft weiter, nichts springt zurück.
   Ein Klick auf die Spur holt den Abspielkopf in den Bereich.
4. **Zwei Zeiten getrennt:** Animationszeitleiste Play, Ziehen, Keys wie vorher. Rührt sich das Video dabei nicht?
   Und umgekehrt: Videoleiste ziehen, Animation bleibt stehen?
5. **Hochkant-Handyvideo:** verdecken die Leisten Kinn oder Gesicht? Hilft der Regler „Rand“?
6. **Panel:** Fehlen dir `< Play >` und die Leiste im Panel „Kamera“, oder ist die Videoleiste der bessere Ort?

Dein Urteil bitte hier eintragen:

| Punkt | Urteil |
|---|---|
| Leiste erscheint von selbst (ohne eigenen Knopf) — ok? (`PROVISIONAL`) | |
| Bild direkt treffen mit Bereich | |
| Über „Bis“ hinaus: Marke am Rand, kein Sprung | |
| Video und Animation getrennt | |
| Hochkant-Video: Leisten im Weg? | |
| Play/Spur nur noch in der Leiste, nicht im Panel — ok? (`PROVISIONAL`) | |

### 15.5 Full suite

Container 2026-12-10, four parallel file shards of `tests/` (without GL, xvfb) + the GL tests in their own process +
`experiments/morph_lab/tests`: 8 988 passed, 8 skipped; GL 537 passed; Morph Lab 49 passed. Two failures, neither from
this change: `test_layer_gate::test_every_mutating_method_and_menu_method_is_classified` (`set_morph_driver`, known on
`main` since `c4fa07c`) and `test_gui_imgui_window::test_paint_channels_the_channel_view_and_lookdev_inside_the_room_…`
(under the load of four parallel shards; passes when re-run alone). Knife oracle not run (no trigger file touched).

## 16. The scene file brings the references back (2026-12-27)

**Decision (Manu, 2026-12-27):** „ich muss immer alles neu aufbauen nach einem App Neustart. Video Laden. Face Dateien
ect. Muss sich in der Datei speichern können“. This replaces „nothing is saved“ (§6, §15.1), AD-050 §5 and the
session-only takes of AD-053 §18; the content itself (video, mesh, profile) stays outside the scene.

**What is saved:** `view.references` (`mirai/reference_files.py`), an optional part of the view section (no Core field,
no format version, no Undo; an older build drops it when it saves):

| Part | Kept |
|---|---|
| `video` | file, camera index, frame, Von/Bis, whether its camera was looked through |
| `face_mesh` | file, shown, presentation |
| `performer` | ROM take (+ SHA-256), profile file, name, picks and neutral range (unsaved ones too), options, open |

**Engineering (`PROVISIONAL`):**
- **Linked, not copied** — videos are large, and they, the meshes and the profiles show a real person while scenes go to
  a public repository. Paths inside the repository or beside the scene are relative, others absolute.
- **A missing file** (or no libmpv) is named in the load status line; its entry is written again on the next save.
- **The scene opens looking through the video's camera** when it was saved that way (a video shows only there); the
  file's free view stays the free view (AD-042 §5.5).
- **Unsaved performer picks** come back unsaved. Loading a scene never replaces unsaved picks of the running room.

Tests: `tests/test_scene_references.py`.

### 16.1 Praxistest für Manu (Deutsch, ca. 5 Minuten)

1. Deine Gollum-Szene öffnen, Video und Face Mesh laden, Darsteller öffnen, Bewegungs-Aufnahme übernehmen, ein paar
   Bilder wählen, `Von`/`Bis` setzen. **Strg+S.**
2. Mirai ganz schließen, neu starten, dieselbe Szene über „Datei“ öffnen.
3. Steht alles wieder da: Video am selben Bild, Bereich, Face Mesh, Darsteller mit deiner Auswahl?
4. Soll die Szene gleich durch die Video-Kamera schauen, oder lieber in der freien Ansicht öffnen?

| Punkt | Urteil |
|---|---|
| Alles wieder da nach dem Neustart | |
| Öffnet gleich durch die Video-Kamera — ok? (`PROVISIONAL`) | |

---

## 17. Addendum — video and timeline in sync (AD-053 §5.8, 2026-12-28)

**Decision:** AD-053 §5.8 (accepted with AD-053, Manu 2026-12-26 „P1-P12 wie empfohlen“; built with slice 3 after
„slice 3 angehen“, 2026-12-28). It changes §15's „video and timeline are deliberately separate“ for one case only, and
amends AD-046 D8 (the timeline's own clock). Everything else in this AD is unchanged: `media/*` is not touched, the
video stays 0-based, nothing new is saved (the take reference lives in the capture layer's `source`, the working
references in §16), no Undo.

- **When:** „Synchron mit Video“ (panel „Aufnahme“, on by default, session only, `PROVISIONAL`) is on, a video with a
  frame rate is loaded, and a capture layer's `source` names the loaded face mesh (same file name, then the same
  SHA-256 of the `.facemesh.npz`) and the loaded video (name and size, `PROVISIONAL`). Otherwise both run separately
  as before; the panel names why (`CaptureController.sync_refusal`).
- **Who supplies the time:** `CaptureController.sync_tick`, called by `Application.update_viewport` after the video's
  own tick, maps the shown video frame to an animation frame and calls `AnimationController.follow(frame)` (no own
  clock, no play state, the C1 hold as for playback). Controllers do not import each other (AD-027): the capture
  controller reaches video and timeline through `CaptureHost` callbacks.
- **Mapping by time:** take time `t = (frame − start) / fps_import + offset_s`; video frame `floor(t · video_fps + ½)`,
  animation frame `start + round((t − offset_s) · fps_import)` (`mirai.capture.sync`). Rates may differ: frames
  repeat or skip, never drift.
- **Timeline → video:** the scrub slider seeks with the coalesced scrub of §7 and an exact seek on release
  (`Application.end_animation_scrub`); the frame field, ±1 and |< >| seek exactly. Timeline Play while synced plays
  the **video** from the animation's frame (only while looking through the video camera, §6; else the timeline plays
  its own clock); Pause pauses the video.
- **Video → timeline:** the lane's own Play, scrub and ±1 move the timeline. The first link (a video or take loaded,
  „Synchron“ switched on) never moves the timeline.
- **End of the range:** loop on → the video seeks to the range start; loop off → the video pauses and the timeline
  stands on the last frame. The video's own end pauses it, and the timeline stays where it is.
- **Video removed or another take loaded while playing:** the timeline resumes its own clock at the current frame, no
  jump. A morph view opened while the video drives pauses it (AD-046 D12: no playback while a morph editing view is open).

Tests: `tests/test_capture_room.py` (drive while synced, scrub and step seek, the paused lane moves the timeline, end
with loop on / off, sync off and video removed, not looking through, another take) with the fake backend; Praxistest
AD-053 §14.3 step 4.

