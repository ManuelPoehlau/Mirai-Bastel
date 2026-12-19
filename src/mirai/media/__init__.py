"""Media sources for the likeness camera's backdrop (AD-047): a video reference rendered by libmpv into a texture
Mirai owns.

- `video_reference` — `VideoReference`: the pure transport logic (frame numbers, ±1, coalesced scrubbing, play /
  pause, the frame serial) over a backend; tested headless against a fake backend.
- `libmpv` — the backend: a ctypes binding of libmpv's documented C API (client.h, render.h, render_gl.h) and
  `MpvVideo` (texture + FBO, all on the GL / UI thread). libmpv is **optional** (AD-047 §4): not a Python dependency;
  without the library `availability()` says why and the panel disables „Video laden …“.
- `face_mesh` — (AD-050) the animated MediaPipe face-mesh file `mirai-face-mesh/1`: validating reader, nearest-frame
  sampling by real time; pure NumPy, no MediaPipe.

Promoted from `experiments/video_reference_spike/` (2026-12-09/10) on Manu's „bauen“ (2026-12-10).
"""
