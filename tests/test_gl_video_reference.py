"""AD-047 end to end with the real libmpv (skipped without libmpv or ffmpeg): a generated CFR clip whose frame k is a
flat grey of level `_level(k)`; `MpvVideo` + `VideoReference` load it, show frame 0, land exactly on a seek target and
on ±1 (also from a pending target), release their GL objects; and the app path: „Video laden …“ → the backdrop draws
the video's frame inside the gate.

Own process, like every GL test: `xvfb-run -a python -m pytest tests/test_gl_video_reference.py -q`."""

from __future__ import annotations

import shutil
import subprocess
import time

import tests._bootstrap  # noqa: F401

import numpy as np
import pytest

pyglet = pytest.importorskip("pyglet", reason="pyglet not installed")

from mirai.media import libmpv  # noqa: E402

FRAMES, FPS, W, H = 30, 30, 64, 48

if not libmpv.availability(refresh=True)[0]:
    pytest.skip(f"no libmpv: {libmpv.availability()[1]}", allow_module_level=True)
if shutil.which("ffmpeg") is None:
    pytest.skip("no ffmpeg to make the test clip", allow_module_level=True)


def _level(k: int) -> int:
    return 24 + 7 * k


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    """H.264 all-intra, CFR 30 fps, near-lossless grey frames (the working-copy format, spike §11)."""
    path = tmp_path_factory.mktemp("video") / "grey.mp4"
    frames = np.concatenate([np.full((H, W, 3), _level(k), np.uint8) for k in range(FRAMES)])
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-qp", "0", "-g", "1", "-bf", "0",
           "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(cmd, input=frames.tobytes(), check=True)
    return path


@pytest.fixture(scope="module")
def gl_window():
    try:
        win = pyglet.window.Window(width=320, height=240, visible=False)
    except Exception as exc:  # pragma: no cover - environment-dependent
        pytest.skip(f"no GL context available: {exc}")
    yield win
    win.close()


def _read_texture(fbo: int) -> np.ndarray:
    from pyglet import gl

    prev = gl.GLint()
    gl.glGetIntegerv(gl.GL_READ_FRAMEBUFFER_BINDING, prev)
    gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, fbo)
    buf = (gl.GLubyte * 4)()
    gl.glReadPixels(W // 2, H // 2, 1, 1, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, buf)
    gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, prev.value)
    return np.array(buf[:3], int)


def _until(video, done, timeout: float = 10.0) -> None:
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        video.backend.pump()
        video.tick()
        if done():
            return
        time.sleep(0.002)
    raise AssertionError("timed out")


def _shows(video, k: int) -> bool:
    return abs(int(_read_texture(video.backend.fbo).mean()) - _level(k)) <= 3


def test_load_seek_step_and_release(gl_window, clip):
    from pyglet import gl

    from mirai.media.video_reference import VideoReference

    gl_window.switch_to()
    backend = libmpv.MpvVideo()
    video = VideoReference(backend, clip)
    backend.load(clip)
    _until(video, lambda: video.ready and video.loaded and video.frame_count is not None)
    assert video.size == (W, H) and video.texture_size == (W, H)
    assert (video.fps, video.frame_count) == (pytest.approx(FPS), FRAMES)
    assert _shows(video, 0), _read_texture(backend.fbo)
    for target in (10, 23, 4):
        assert video.seek_frame(target)
        _until(video, lambda: not video.pending and _shows(video, target))
        assert video.frame == target
    assert video.step(-1)
    _until(video, lambda: not video.pending)
    assert _shows(video, 3) and video.frame == 3
    assert video.step(1) and video.step(1) and video.step(1)  # held: counted from the pending target
    _until(video, lambda: not video.pending and _shows(video, 6))
    assert video.frame == 6
    texture, fbo = backend.texture, backend.fbo
    video.release()
    assert not gl.glIsTexture(texture) and not gl.glIsFramebuffer(fbo)
    assert gl.glGetError() == gl.GL_NO_ERROR


def test_the_app_draws_the_video_in_the_gate(gl_window, clip):
    from pyglet import gl

    from mirai.application import Application
    from viewport.gl_render_store import GLRenderStore
    from viewport.lookdev_pass import read_back_buffer

    gl_window.switch_to()
    app = Application()
    app.init_scene("cube", store_type=GLRenderStore)
    app.set_viewport_size(320, 240)
    app.frame_scene()
    assert app.new_likeness_camera() and app.look_through(0)
    app.viewport.show_faces = False  # only the backdrop
    assert app.load_likeness_video(0, clip), app.status_message
    end = time.perf_counter() + 10.0
    while not app.viewport.backdrop.texture and time.perf_counter() < end:
        app.update_viewport(0.0)
        time.sleep(0.002)
    assert app.viewport.backdrop.texture, app.status_message
    assert app.seek_likeness_video_frame(12)
    video = app.likeness.video
    end = time.perf_counter() + 10.0
    while (video.pending or not _shows(video, 12)) and time.perf_counter() < end:
        app.update_viewport(0.0)
        time.sleep(0.002)
    gl.glViewport(0, 0, 320, 240)
    gl.glClearColor(0.0, 0.0, 0.0, 1.0)
    gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
    app.viewport.render()
    gl.glFinish()
    rgba = read_back_buffer()
    centre = rgba[120, 160, :3].astype(int)
    assert abs(int(centre.mean()) - _level(12)) <= 3, centre
    assert app.remove_likeness_video()
    assert app.likeness.video is None and not app.viewport.backdrop.texture
    assert gl.glGetError() == gl.GL_NO_ERROR


def test_a_scene_file_brings_the_video_back_at_its_frame(gl_window, clip, tmp_path):
    """AD-047 §16: saved at frame 12 with a range, opened in a fresh app: the same frame's pixels, the same range."""
    from mirai.application import Application
    from viewport.gl_render_store import GLRenderStore

    gl_window.switch_to()

    def run(app, done):
        end = time.perf_counter() + 10.0
        while not done() and time.perf_counter() < end:
            app.update_viewport(0.0)
            time.sleep(0.002)
        assert done(), app.status_message

    def shows(app, frame):
        video = app.likeness.video
        return video is not None and video.ready and not video.pending and _shows(video, frame)

    app = Application()
    app.init_scene("cube", store_type=GLRenderStore)
    app.set_viewport_size(320, 240)
    assert app.new_likeness_camera() and app.look_through(0) and app.load_likeness_video(0, clip)
    run(app, lambda: shows(app, 0) and app.likeness_video_range() is not None)
    assert app.set_likeness_video_range(3, 20) and app.seek_likeness_video_frame(12)
    run(app, lambda: shows(app, 12))
    scene = tmp_path / "s.mirai.json"
    assert app.save_scene_file(scene), app.status_message
    app.release_likeness_video()

    new = Application()
    new.init_scene("cube", store_type=GLRenderStore)
    new.set_viewport_size(320, 240)
    new.load_scene("file", scene_path=scene, store_type=GLRenderStore)
    assert new.reference_problems == []
    run(new, lambda: shows(new, 12))
    assert new.likeness.video.frame == 12 and new.likeness_video_range() == (3, 20)
    assert new.viewport.backdrop.texture == new.likeness.video.texture
    new.release_likeness_video()
