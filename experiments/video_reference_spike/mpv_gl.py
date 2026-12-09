"""A minimal ctypes binding of the documented libmpv C API (client.h, render.h, render_gl.h) and one video source that
renders into an application-owned OpenGL texture through an FBO.

Spike code (experiments/video_reference_spike, 2026-12-09), not production. No Python wrapper package: only the C API
as documented in mpv's `include/mpv/*.h`, loaded through ctypes from `libmpv-2.dll` (Windows) / `libmpv.so.2` (Linux).

Threading model (the simplest one render.h allows, as mpv-examples/libmpv/sdl does): everything runs on the GL / UI
thread - commands, the event pump and `mpv_render_context_render()`. Rules kept:
- commands that move playback are sent with `mpv_command_async` (never a blocking command while the core may wait for
  the renderer);
- properties arrive through `mpv_observe_property` + `mpv_wait_event(h, 0)` (non-blocking);
- the update callback (called on an mpv thread) only sets a flag; it never calls mpv or GL;
- `MPV_RENDER_PARAM_BLOCK_FOR_TARGET_TIME` = 0 and `video-timing-offset=0`: the render call never sleeps;
- the render call happens only when `mpv_render_context_update()` reports `MPV_RENDER_UPDATE_FRAME`.
The GL state mpv touches is saved and restored around the render call (`_GLState`).
"""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import sys
import threading
import time
from dataclasses import dataclass, field

# -- client.h -----------------------------------------------------------------------------------------------------

MPV_FORMAT_NONE, MPV_FORMAT_STRING, MPV_FORMAT_FLAG, MPV_FORMAT_INT64, MPV_FORMAT_DOUBLE = 0, 1, 3, 4, 5

EV_NONE, EV_SHUTDOWN, EV_LOG, EV_COMMAND_REPLY = 0, 1, 2, 5
EV_START_FILE, EV_END_FILE, EV_FILE_LOADED = 6, 7, 8
EV_VIDEO_RECONFIG, EV_SEEK, EV_PLAYBACK_RESTART, EV_PROPERTY_CHANGE = 17, 20, 21, 22

# -- render.h / render_gl.h ---------------------------------------------------------------------------------------

P_INVALID, P_API_TYPE, P_GL_INIT, P_GL_FBO, P_FLIP_Y = 0, 1, 2, 3, 4
P_ADVANCED_CONTROL, P_BLOCK_FOR_TARGET_TIME, P_RENDERER = 10, 12, 23
RENDER_UPDATE_FRAME = 1


class mpv_event(ctypes.Structure):
    _fields_ = [("event_id", ctypes.c_int), ("error", ctypes.c_int), ("reply_userdata", ctypes.c_uint64),
                ("data", ctypes.c_void_p)]


class mpv_event_property(ctypes.Structure):
    _fields_ = [("name", ctypes.c_char_p), ("format", ctypes.c_int), ("data", ctypes.c_void_p)]


class mpv_event_log_message(ctypes.Structure):
    _fields_ = [("prefix", ctypes.c_char_p), ("level", ctypes.c_char_p), ("text", ctypes.c_char_p),
                ("log_level", ctypes.c_int)]


class mpv_event_end_file(ctypes.Structure):
    _fields_ = [("reason", ctypes.c_int), ("error", ctypes.c_int)]


class mpv_render_param(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("data", ctypes.c_void_p)]


GET_PROC = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p)
UPDATE_CB = ctypes.CFUNCTYPE(None, ctypes.c_void_p)


class mpv_opengl_init_params(ctypes.Structure):
    _fields_ = [("get_proc_address", GET_PROC), ("get_proc_address_ctx", ctypes.c_void_p)]


class mpv_opengl_fbo(ctypes.Structure):
    _fields_ = [("fbo", ctypes.c_int), ("w", ctypes.c_int), ("h", ctypes.c_int), ("internal_format", ctypes.c_int)]


def _candidates() -> list[str]:
    env = os.environ.get("MIRAI_LIBMPV")
    names = [env] if env else []
    here = os.path.dirname(os.path.abspath(__file__))
    if sys.platform == "win32":
        for folder in (os.path.join(here, "libmpv"), here):
            names += [os.path.join(folder, "libmpv-2.dll"), os.path.join(folder, "mpv-2.dll")]
        names += ["libmpv-2.dll", "mpv-2.dll"]
    else:
        names += [os.path.join(here, "libmpv", "libmpv.so.2"), "libmpv.so.2", "libmpv.so.1",
                  ctypes.util.find_library("mpv") or ""]
    return [n for n in names if n]


def load_libmpv():
    """The libmpv shared library (`MIRAI_LIBMPV` = an explicit path). Raises OSError with every path tried."""
    errors = []
    for name in _candidates():
        try:
            if sys.platform == "win32" and os.path.isabs(name):
                os.add_dll_directory(os.path.dirname(name))
            lib = ctypes.CDLL(name)
            lib._mirai_path = name
            break
        except OSError as exc:
            errors.append(f"{name}: {exc}")
    else:
        raise OSError("libmpv not found; tried:\n  " + "\n  ".join(errors))
    sig = {
        "mpv_client_api_version": (ctypes.c_ulong, []),
        "mpv_error_string": (ctypes.c_char_p, [ctypes.c_int]),
        "mpv_create": (ctypes.c_void_p, []),
        "mpv_initialize": (ctypes.c_int, [ctypes.c_void_p]),
        "mpv_terminate_destroy": (None, [ctypes.c_void_p]),
        "mpv_set_option_string": (ctypes.c_int, [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]),
        "mpv_set_property_string": (ctypes.c_int, [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]),
        "mpv_get_property_string": (ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_char_p]),
        "mpv_free": (None, [ctypes.c_void_p]),
        "mpv_command": (ctypes.c_int, [ctypes.c_void_p, ctypes.POINTER(ctypes.c_char_p)]),
        "mpv_command_async": (ctypes.c_int, [ctypes.c_void_p, ctypes.c_uint64, ctypes.POINTER(ctypes.c_char_p)]),
        "mpv_observe_property": (ctypes.c_int, [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_char_p, ctypes.c_int]),
        "mpv_request_log_messages": (ctypes.c_int, [ctypes.c_void_p, ctypes.c_char_p]),
        "mpv_wait_event": (ctypes.POINTER(mpv_event), [ctypes.c_void_p, ctypes.c_double]),
        "mpv_render_context_create": (ctypes.c_int, [ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p,
                                                     ctypes.POINTER(mpv_render_param)]),
        "mpv_render_context_set_update_callback": (None, [ctypes.c_void_p, UPDATE_CB, ctypes.c_void_p]),
        "mpv_render_context_update": (ctypes.c_uint64, [ctypes.c_void_p]),
        "mpv_render_context_render": (ctypes.c_int, [ctypes.c_void_p, ctypes.POINTER(mpv_render_param)]),
        "mpv_render_context_report_swap": (None, [ctypes.c_void_p]),
        "mpv_render_context_free": (None, [ctypes.c_void_p]),
    }
    for fn, (res, args) in sig.items():
        f = getattr(lib, fn)
        f.restype, f.argtypes = res, args
    return lib


def api_version(lib) -> tuple[int, int]:
    v = lib.mpv_client_api_version()
    return (v >> 16, v & 0xFFFF)


# -- the GL function loader mpv needs -----------------------------------------------------------------------------

def make_get_proc_address():
    """`get_proc_address` for the context that is current (pyglet's WGL / GLX / EGL context)."""
    if sys.platform == "win32":
        opengl32 = ctypes.WinDLL("opengl32")
        wgl = opengl32.wglGetProcAddress
        wgl.restype, wgl.argtypes = ctypes.c_void_p, [ctypes.c_char_p]
        kernel32 = ctypes.WinDLL("kernel32")
        gpa = kernel32.GetProcAddress
        gpa.restype, gpa.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_char_p]

        def lookup(_ctx, name):
            addr = wgl(name)
            if addr in (None, 0, 1, 2, 3) or addr == ctypes.c_void_p(-1).value:
                addr = gpa(opengl32._handle, name)  # GL 1.1 entry points live in opengl32.dll itself
            return addr or 0
    else:
        import pyglet

        if pyglet.options.get("headless"):
            egl = ctypes.CDLL(ctypes.util.find_library("EGL") or "libEGL.so.1")
            fn = egl.eglGetProcAddress
        else:
            libgl = ctypes.CDLL(ctypes.util.find_library("GL") or "libGL.so.1")
            fn = libgl.glXGetProcAddressARB
        fn.restype, fn.argtypes = ctypes.c_void_p, [ctypes.c_char_p]

        def lookup(_ctx, name):
            return fn(name) or 0
    return GET_PROC(lookup)


# -- GL state around mpv's render call ----------------------------------------------------------------------------

class _GLState:
    """Saves what mpv's renderer may change and restores it (render_gl.h: mpv expects and leaves "reasonable" default
    state; Mirai's frame must not see a difference). `snapshot()` is also used by the isolation check."""

    UNITS = 4

    @staticmethod
    def snapshot() -> dict:
        from pyglet import gl

        def geti(name, n=1):
            buf = (gl.GLint * n)()
            gl.glGetIntegerv(name, buf)
            return buf[0] if n == 1 else tuple(buf)

        s = {
            "draw_fbo": geti(gl.GL_DRAW_FRAMEBUFFER_BINDING), "read_fbo": geti(gl.GL_READ_FRAMEBUFFER_BINDING),
            "viewport": geti(gl.GL_VIEWPORT, 4), "scissor_box": geti(gl.GL_SCISSOR_BOX, 4),
            "program": geti(gl.GL_CURRENT_PROGRAM), "vao": geti(gl.GL_VERTEX_ARRAY_BINDING),
            "array_buffer": geti(gl.GL_ARRAY_BUFFER_BINDING), "unpack_buffer": geti(gl.GL_PIXEL_UNPACK_BUFFER_BINDING),
            "pack_buffer": geti(gl.GL_PIXEL_PACK_BUFFER_BINDING),
            "unpack_alignment": geti(gl.GL_UNPACK_ALIGNMENT), "unpack_row_length": geti(gl.GL_UNPACK_ROW_LENGTH),
            "pack_alignment": geti(gl.GL_PACK_ALIGNMENT),
            "active_texture": geti(gl.GL_ACTIVE_TEXTURE),
            "blend_factors": (geti(gl.GL_BLEND_SRC_RGB), geti(gl.GL_BLEND_DST_RGB), geti(gl.GL_BLEND_SRC_ALPHA),
                              geti(gl.GL_BLEND_DST_ALPHA)),
            "blend_eq": (geti(gl.GL_BLEND_EQUATION_RGB), geti(gl.GL_BLEND_EQUATION_ALPHA)),
            "color_mask": geti(gl.GL_COLOR_WRITEMASK, 4), "depth_mask": geti(gl.GL_DEPTH_WRITEMASK),
            "draw_buffer": geti(gl.GL_DRAW_BUFFER),
        }
        for cap in ("GL_BLEND", "GL_DEPTH_TEST", "GL_CULL_FACE", "GL_SCISSOR_TEST", "GL_STENCIL_TEST",
                    "GL_FRAMEBUFFER_SRGB", "GL_DITHER"):
            s[cap] = bool(gl.glIsEnabled(getattr(gl, cap)))
        active = s["active_texture"]
        for u in range(_GLState.UNITS):
            gl.glActiveTexture(gl.GL_TEXTURE0 + u)
            s[f"tex2d_{u}"] = geti(gl.GL_TEXTURE_BINDING_2D)
            s[f"sampler_{u}"] = geti(gl.GL_SAMPLER_BINDING)
        gl.glActiveTexture(active)
        return s

    @staticmethod
    def restore(s: dict) -> None:
        from pyglet import gl

        gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, s["draw_fbo"])
        gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, s["read_fbo"])
        gl.glViewport(*s["viewport"])
        gl.glScissor(*s["scissor_box"])
        gl.glUseProgram(s["program"])
        gl.glBindVertexArray(s["vao"])
        gl.glBindBuffer(gl.GL_ARRAY_BUFFER, s["array_buffer"])
        gl.glBindBuffer(gl.GL_PIXEL_UNPACK_BUFFER, s["unpack_buffer"])
        gl.glBindBuffer(gl.GL_PIXEL_PACK_BUFFER, s["pack_buffer"])
        gl.glPixelStorei(gl.GL_UNPACK_ALIGNMENT, s["unpack_alignment"])
        gl.glPixelStorei(gl.GL_UNPACK_ROW_LENGTH, s["unpack_row_length"])
        gl.glPixelStorei(gl.GL_PACK_ALIGNMENT, s["pack_alignment"])
        gl.glBlendFuncSeparate(*s["blend_factors"])
        gl.glBlendEquationSeparate(*s["blend_eq"])
        gl.glColorMask(*s["color_mask"])
        gl.glDepthMask(s["depth_mask"])
        for cap in ("GL_BLEND", "GL_DEPTH_TEST", "GL_CULL_FACE", "GL_SCISSOR_TEST", "GL_STENCIL_TEST",
                    "GL_FRAMEBUFFER_SRGB", "GL_DITHER"):
            (gl.glEnable if s[cap] else gl.glDisable)(getattr(gl, cap))
        for u in range(_GLState.UNITS):
            gl.glActiveTexture(gl.GL_TEXTURE0 + u)
            gl.glBindTexture(gl.GL_TEXTURE_2D, s[f"tex2d_{u}"])
            gl.glBindSampler(u, s[f"sampler_{u}"])
        gl.glActiveTexture(s["active_texture"])


# -- the video source ---------------------------------------------------------------------------------------------

@dataclass
class RenderStats:
    renders: int = 0
    render_wall_ms: list = field(default_factory=list)  # wall time of mpv_render_context_render (incl. upload)
    render_gpu_ms: list = field(default_factory=list)  # GL_TIME_ELAPSED of the same call (when timed)
    restore_wall_ms: list = field(default_factory=list)


class VideoSource:
    """One video, rendered by libmpv into a texture this object owns (RGBA8, `texture` / `size`).

    The texture is GL-oriented (row 0 = the image's bottom; `flip_y=1`, verified by `bench_video.py --check` with the
    frame codes), so a sampler with v = 1 at the top shows it upright - the same convention `BackdropPass._upload`
    produces for a photo.
    """

    def __init__(self, *, hwdec: str = "no", renderer: str = "gpu", max_size: tuple[int, int] | None = None,
                 log_level: str = "warn", extra: dict | None = None, time_gpu: bool = False) -> None:
        from pyglet import gl

        self.lib = lib = load_libmpv()
        self.api = api_version(lib)
        self.max_size = max_size
        self.time_gpu = time_gpu
        self.stats = RenderStats()
        self.log: list[str] = []
        self.props: dict[str, object] = {}
        self.replies: dict[int, int] = {}  # reply id -> mpv error code (0 = ok) of async commands
        self.events: list[tuple[float, int]] = []  # (perf_counter, event id) of seek / restart / reconfig
        self.loaded = False
        self.ended = False
        self.renderer = renderer
        self._frame_pending = threading.Event()
        self._update_count = 0
        self._next_reply = 1
        self.fbo = 0
        self.texture = 0
        self.size = (0, 0)
        t0 = time.perf_counter()
        h = lib.mpv_create()
        if not h:
            raise RuntimeError("mpv_create failed")
        self.handle = h
        opts = {
            "vo": "libmpv", "hwdec": hwdec, "audio": "no", "aid": "no", "sid": "no", "osc": "no",
            "input-default-bindings": "no", "input-vo-keyboard": "no", "keep-open": "yes", "pause": "yes",
            "video-timing-offset": "0", "hr-seek": "yes", "hr-seek-framedrop": "no", "idle": "yes",
            "terminal": "no", "config": "no", "load-scripts": "no", "ytdl": "no", "load-stats-overlay": "no",
            "demuxer-max-back-bytes": "50MiB",  # cache behind the play head: a back step re-reads from RAM, not disk
        }
        if renderer == "gpu":
            opts["profile"] = "fast"  # cheapest scaler set: bilinear / no dithering - a reference image, not cinema
        opts.update(extra or {})
        for k, v in opts.items():
            err = lib.mpv_set_option_string(h, k.encode(), str(v).encode())
            if err < 0 and k not in ("load-stats-overlay", "osc", "input-vo-keyboard", "ytdl", "load-scripts"):
                raise RuntimeError(f"mpv option {k}={v}: {lib.mpv_error_string(err).decode()}")
        lib.mpv_request_log_messages(h, log_level.encode())
        self._check(lib.mpv_initialize(h), "mpv_initialize")
        for i, (name, fmt) in enumerate((("time-pos", MPV_FORMAT_DOUBLE), ("duration", MPV_FORMAT_DOUBLE),
                                         ("pause", MPV_FORMAT_FLAG), ("container-fps", MPV_FORMAT_DOUBLE),
                                         ("estimated-frame-number", MPV_FORMAT_INT64),
                                         ("estimated-frame-count", MPV_FORMAT_INT64),
                                         ("frame-drop-count", MPV_FORMAT_INT64),
                                         ("decoder-frame-drop-count", MPV_FORMAT_INT64),
                                         ("hwdec-current", MPV_FORMAT_STRING), ("video-codec", MPV_FORMAT_STRING),
                                         ("dwidth", MPV_FORMAT_INT64), ("dheight", MPV_FORMAT_INT64),
                                         ("seeking", MPV_FORMAT_FLAG), ("eof-reached", MPV_FORMAT_FLAG))):
            lib.mpv_observe_property(h, 1000 + i, name.encode(), fmt)

        # the render context, on this thread, with pyglet's context current
        self._get_proc = make_get_proc_address()
        init = mpv_opengl_init_params(self._get_proc, None)
        api_type = ctypes.c_char_p(b"opengl")
        block = ctypes.c_int(0)
        advanced = ctypes.c_int(0)
        params = [mpv_render_param(P_API_TYPE, ctypes.cast(api_type, ctypes.c_void_p)),
                  mpv_render_param(P_GL_INIT, ctypes.cast(ctypes.pointer(init), ctypes.c_void_p)),
                  mpv_render_param(P_ADVANCED_CONTROL, ctypes.cast(ctypes.pointer(advanced), ctypes.c_void_p))]
        self._renderer_name = ctypes.c_char_p(renderer.encode())
        if self.api >= (2, 7):  # MPV_RENDER_PARAM_RENDERER exists from client API 2.7 on (older: always "gpu")
            params.append(mpv_render_param(P_RENDERER, ctypes.cast(self._renderer_name, ctypes.c_void_p)))
        params.append(mpv_render_param(P_INVALID, None))
        arr = (mpv_render_param * len(params))(*params)
        ctx = ctypes.c_void_p()
        saved = _GLState.snapshot()
        self._check(lib.mpv_render_context_create(ctypes.byref(ctx), h, arr), "mpv_render_context_create")
        _GLState.restore(saved)
        self.ctx = ctx
        self._update_cb = UPDATE_CB(self._on_update)  # kept alive: mpv calls it from its own thread
        lib.mpv_render_context_set_update_callback(ctx, self._update_cb, None)
        self._fbo_param = mpv_opengl_fbo(0, 0, 0, gl.GL_RGBA8)
        self._flip = ctypes.c_int(1)
        self._block = block
        self._render_params = (mpv_render_param * 4)(
            mpv_render_param(P_GL_FBO, ctypes.cast(ctypes.pointer(self._fbo_param), ctypes.c_void_p)),
            mpv_render_param(P_FLIP_Y, ctypes.cast(ctypes.pointer(self._flip), ctypes.c_void_p)),
            mpv_render_param(P_BLOCK_FOR_TARGET_TIME, ctypes.cast(ctypes.pointer(self._block), ctypes.c_void_p)),
            mpv_render_param(P_INVALID, None))
        if time_gpu:
            # GL_TIMESTAMP pairs, not GL_TIME_ELAPSED: mpv's renderer runs its own TIME_ELAPSED queries inside the
            # call, and those cannot nest (GL_INVALID_OPERATION, observed 2026-12-09)
            q = (gl.GLuint * 2)()
            gl.glGenQueries(2, q)
            self._query = (q[0], q[1])
        self.init_ms = (time.perf_counter() - t0) * 1e3

    # -- plumbing --------------------------------------------------------------------------------------------------

    def _check(self, err: int, what: str) -> None:
        if err < 0:
            raise RuntimeError(f"{what}: {self.lib.mpv_error_string(err).decode()}")

    def _on_update(self, _ctx) -> None:  # mpv thread: no mpv, no GL, only the flag
        self._update_count += 1
        self._frame_pending.set()

    def _args(self, *args: str):
        arr = (ctypes.c_char_p * (len(args) + 1))(*[a.encode() for a in args], None)
        return arr

    def command(self, *args: str) -> int:
        """Asynchronous command (never blocks on the core). Returns its reply id."""
        rid = self._next_reply
        self._next_reply += 1
        self._check(self.lib.mpv_command_async(self.handle, rid, self._args(*args)), " ".join(args))
        return rid

    def set_option(self, name: str, value: str) -> None:
        self._check(self.lib.mpv_set_property_string(self.handle, name.encode(), value.encode()), name)

    def get_string(self, name: str) -> str | None:
        p = self.lib.mpv_get_property_string(self.handle, name.encode())
        if not p:
            return None
        s = ctypes.string_at(p).decode(errors="replace")
        self.lib.mpv_free(p)
        return s

    # -- the public surface ----------------------------------------------------------------------------------------

    def load(self, path: str) -> None:
        self.loaded = False
        self.ended = False
        self.command("loadfile", str(path), "replace")

    def pump(self) -> list[int]:
        """Reads every queued event (non-blocking). Returns the event ids seen."""
        seen = []
        while True:
            ev = self.lib.mpv_wait_event(self.handle, 0.0).contents
            eid = ev.event_id
            if eid == EV_NONE:
                return seen
            seen.append(eid)
            if eid == EV_PROPERTY_CHANGE:
                p = ctypes.cast(ev.data, ctypes.POINTER(mpv_event_property)).contents
                name = p.name.decode()
                if p.format == MPV_FORMAT_NONE or not p.data:
                    self.props[name] = None
                elif p.format == MPV_FORMAT_DOUBLE:
                    self.props[name] = ctypes.cast(p.data, ctypes.POINTER(ctypes.c_double)).contents.value
                elif p.format == MPV_FORMAT_INT64:
                    self.props[name] = ctypes.cast(p.data, ctypes.POINTER(ctypes.c_int64)).contents.value
                elif p.format == MPV_FORMAT_FLAG:
                    self.props[name] = bool(ctypes.cast(p.data, ctypes.POINTER(ctypes.c_int)).contents.value)
                elif p.format == MPV_FORMAT_STRING:
                    raw = ctypes.cast(p.data, ctypes.POINTER(ctypes.c_char_p)).contents.value
                    self.props[name] = raw.decode(errors="replace") if raw else None
            elif eid == EV_COMMAND_REPLY:
                self.replies[ev.reply_userdata] = ev.error
            elif eid == EV_LOG:
                m = ctypes.cast(ev.data, ctypes.POINTER(mpv_event_log_message)).contents
                self.log.append(f"[{m.prefix.decode()}] {m.level.decode()}: {m.text.decode(errors='replace').rstrip()}")
            elif eid == EV_FILE_LOADED:
                self.loaded = True
            elif eid == EV_END_FILE:
                self.ended = True
            elif eid in (EV_SEEK, EV_PLAYBACK_RESTART, EV_VIDEO_RECONFIG):
                self.events.append((time.perf_counter(), eid))
            elif eid == EV_SHUTDOWN:
                return seen

    def _ensure_target(self) -> None:
        from pyglet import gl

        w, h = self.props.get("dwidth") or 0, self.props.get("dheight") or 0
        if not w or not h:
            return
        if self.max_size is not None:  # a working size cap: mpv scales into it on the GPU
            s = min(1.0, self.max_size[0] / w, self.max_size[1] / h)
            w, h = max(2, round(w * s)), max(2, round(h * s))
        if (w, h) == self.size and self.texture:
            return
        self._drop_target()
        tex, fbo = gl.GLuint(), gl.GLuint()
        prev_tex = gl.GLint()
        gl.glGetIntegerv(gl.GL_TEXTURE_BINDING_2D, ctypes.byref(prev_tex))
        gl.glGenTextures(1, ctypes.byref(tex))
        gl.glBindTexture(gl.GL_TEXTURE_2D, tex.value)
        gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA8, w, h, 0, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, None)
        for pname, val in ((gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR), (gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR),
                           (gl.GL_TEXTURE_WRAP_S, gl.GL_CLAMP_TO_EDGE), (gl.GL_TEXTURE_WRAP_T, gl.GL_CLAMP_TO_EDGE)):
            gl.glTexParameteri(gl.GL_TEXTURE_2D, pname, val)
        gl.glBindTexture(gl.GL_TEXTURE_2D, prev_tex.value)
        prev_fbo = gl.GLint()
        gl.glGetIntegerv(gl.GL_FRAMEBUFFER_BINDING, ctypes.byref(prev_fbo))
        gl.glGenFramebuffers(1, ctypes.byref(fbo))
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, fbo.value)
        gl.glFramebufferTexture2D(gl.GL_FRAMEBUFFER, gl.GL_COLOR_ATTACHMENT0, gl.GL_TEXTURE_2D, tex.value, 0)
        status = gl.glCheckFramebufferStatus(gl.GL_FRAMEBUFFER)
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, prev_fbo.value)
        if status != gl.GL_FRAMEBUFFER_COMPLETE:
            raise RuntimeError(f"video FBO incomplete: 0x{status:x}")
        self.texture, self.fbo, self.size = tex.value, fbo.value, (w, h)
        self._fbo_param.fbo, self._fbo_param.w, self._fbo_param.h = fbo.value, w, h
        self.reallocations = getattr(self, "reallocations", 0) + 1

    def _drop_target(self) -> None:
        from pyglet import gl

        if self.fbo:
            gl.glDeleteFramebuffers(1, ctypes.byref(gl.GLuint(self.fbo)))
        if self.texture:
            gl.glDeleteTextures(1, ctypes.byref(gl.GLuint(self.texture)))
        self.fbo = self.texture = 0
        self.size = (0, 0)

    @property
    def frame_pending(self) -> bool:
        return self._frame_pending.is_set()

    def render_if_needed(self) -> bool:
        """On the GL thread, once per app tick: renders the next video frame into the texture when mpv has one.
        True = the texture changed."""
        if not self._frame_pending.is_set():
            return False
        self._frame_pending.clear()
        flags = self.lib.mpv_render_context_update(self.ctx)
        if not flags & RENDER_UPDATE_FRAME:
            return False
        self._ensure_target()
        if not self.fbo:
            return False
        from pyglet import gl

        saved = _GLState.snapshot()
        t0 = time.perf_counter()
        if self.time_gpu:
            gl.glQueryCounter(self._query[0], gl.GL_TIMESTAMP)
        err = self.lib.mpv_render_context_render(self.ctx, self._render_params)
        if self.time_gpu:
            gl.glQueryCounter(self._query[1], gl.GL_TIMESTAMP)
        t1 = time.perf_counter()
        _GLState.restore(saved)
        t2 = time.perf_counter()
        self._check(err, "mpv_render_context_render")
        self.lib.mpv_render_context_report_swap(self.ctx)
        self.stats.renders += 1
        self.stats.render_wall_ms.append((t1 - t0) * 1e3)
        self.stats.restore_wall_ms.append((t2 - t1) * 1e3)
        if self.time_gpu:
            a, b = ctypes.c_uint64(), ctypes.c_uint64()
            gl.glGetQueryObjectui64v(self._query[0], gl.GL_QUERY_RESULT, ctypes.byref(a))  # waits: measurement only
            gl.glGetQueryObjectui64v(self._query[1], gl.GL_QUERY_RESULT, ctypes.byref(b))
            self.stats.render_gpu_ms.append((b.value - a.value) / 1e6)
        return True

    def release(self) -> float:
        """Frees the render context (GL context current, before the core), the core, then the texture. Returns ms."""
        t0 = time.perf_counter()
        if getattr(self, "ctx", None):
            saved = _GLState.snapshot()
            self.lib.mpv_render_context_free(self.ctx)  # render.h: before mpv_terminate_destroy
            _GLState.restore(saved)
            self.ctx = None
        if getattr(self, "handle", None):
            self.lib.mpv_terminate_destroy(self.handle)
            self.handle = None
        self._drop_target()
        if self.time_gpu and getattr(self, "_query", None):
            from pyglet import gl

            gl.glDeleteQueries(2, (gl.GLuint * 2)(*self._query))
            self._query = None
        return (time.perf_counter() - t0) * 1e3


def libmpv_info() -> str:
    lib = load_libmpv()
    major, minor = api_version(lib)
    h = lib.mpv_create()
    lib.mpv_initialize(h)
    p = lib.mpv_get_property_string(h, b"mpv-version")
    ver = ctypes.string_at(p).decode() if p else "?"
    if p:
        lib.mpv_free(p)
    p = lib.mpv_get_property_string(h, b"ffmpeg-version")
    ff = ctypes.string_at(p).decode() if p else "?"
    if p:
        lib.mpv_free(p)
    p = lib.mpv_get_property_string(h, b"mpv-configuration")
    conf = ctypes.string_at(p).decode() if p else ""
    if p:
        lib.mpv_free(p)
    lib.mpv_terminate_destroy(h)
    # mpv's meson default is gpl=true; only a build configured with -Dgpl=false is LGPLv2.1+
    lic = "LGPL build (-Dgpl=false)" if "gpl=false" in conf else "GPL build (mpv default; no -Dgpl=false in its configuration)"
    return f"{ver} (client API {major}.{minor}, FFmpeg {ff}) from {lib._mirai_path}; {lic}"


def pe_imports(path: str) -> tuple[str, list[str]]:
    """(machine, imported DLL names) of a PE file, read from its import directory (no Windows API needed)."""
    import struct

    data = open(path, "rb").read()
    if data[:2] != b"MZ":
        raise ValueError("not a PE file (no MZ header)")
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe:pe + 4] != b"PE\0\0":
        raise ValueError("not a PE file (no PE signature)")
    machine, nsec = struct.unpack_from("<HH", data, pe + 4)
    opt_size = struct.unpack_from("<H", data, pe + 20)[0]
    opt = pe + 24
    magic = struct.unpack_from("<H", data, opt)[0]
    dirs = opt + (112 if magic == 0x20B else 96)
    imp_rva = struct.unpack_from("<I", data, dirs + 8)[0]
    delay_rva = struct.unpack_from("<I", data, dirs + 13 * 8)[0]
    sections = []
    for i in range(nsec):
        off = opt + opt_size + 40 * i
        vsize, va, rsize, raw = struct.unpack_from("<IIII", data, off + 8)
        sections.append((va, max(vsize, rsize), raw))

    def at(rva):
        for va, size, raw in sections:
            if va <= rva < va + size:
                return rva - va + raw
        raise ValueError(f"rva {rva:#x} outside the sections")

    def cstr(rva):
        o = at(rva)
        return data[o:data.index(b"\0", o)].decode("ascii", "replace")

    names = []
    if imp_rva:
        o = at(imp_rva)
        while True:
            name_rva = struct.unpack_from("<I", data, o + 12)[0]
            if not name_rva:
                break
            names.append(cstr(name_rva))
            o += 20
    if delay_rva:
        o = at(delay_rva)
        while True:
            name_rva = struct.unpack_from("<I", data, o + 4)[0]
            if not name_rva:
                break
            names.append(cstr(name_rva) + " (delay-load)")
            o += 32
    kind = {0x8664: "x64", 0x14C: "x86 (32-bit!)", 0xAA64: "ARM64"}.get(machine, hex(machine))
    return kind, names


def diagnose() -> None:
    """Why does the DLL not load? Prints where it was looked for, its CPU type and every imported DLL that Windows
    cannot find."""
    print(f"Python {sys.version.split()[0]} ({'64' if sys.maxsize > 2**32 else '32'}-bit), {sys.platform}")
    for name in _candidates():
        if not os.path.isabs(name):
            continue
        if not os.path.exists(name):
            print(f"  missing: {name}")
            continue
        print(f"  found:   {name} ({os.path.getsize(name) / 1e6:.1f} MB)")
        try:
            kind, imports = pe_imports(name)
        except (OSError, ValueError) as exc:
            print(f"    cannot read it: {exc}")
            continue
        print(f"    machine {kind}; imports {len(imports)} DLLs")
        if sys.platform != "win32":
            print("    " + ", ".join(imports))
            continue
        folder = os.path.dirname(name)
        for imp in imports:
            dll = imp.split(" ")[0]
            local = os.path.join(folder, dll)
            try:
                if os.path.exists(local):
                    ctypes.WinDLL(local)
                    state = "ok (next to the DLL)"
                else:
                    ctypes.WinDLL(dll)
                    state = "ok"
            except OSError as exc:
                state = f"NOT FOUND <-- {exc.__class__.__name__}: {exc}"
            if not state.startswith("ok") or "-v" in sys.argv:
                print(f"      {imp:<40} {state}")
        try:
            ctypes.CDLL(name)
            print("    the DLL itself loads now")
        except OSError as exc:
            print(f"    loading it still fails: {exc}")


if __name__ == "__main__":  # step 0 on a new machine: does the DLL load and run on this CPU?
    if "--diagnose" in sys.argv:
        diagnose()
    else:
        try:
            print(libmpv_info())
        except OSError as exc:
            print(exc)
            print("\n--- diagnose ---")
            diagnose()
