"""libmpv as the video reference's backend (AD-047 §3–§5): a ctypes binding of the documented C API (client.h,
render.h, render_gl.h) and `MpvVideo`, which lets libmpv render into a texture + FBO Mirai owns.

Trimmed from the spike's `experiments/video_reference_spike/mpv_gl.py` (2026-12-09; measured on the reference PC
2026-12-10, spike report §13): no timing code, no PE reader. Threading model, the simplest render.h allows (the
mpv-examples `sdl` pattern): everything on the GL / UI thread -
- commands that move playback go through `mpv_command_async` (never a blocking command while the core may wait for
  the renderer);
- properties arrive through `mpv_observe_property` + `mpv_wait_event(h, 0)` (non-blocking);
- the update callback (an mpv thread) only sets a flag; it never calls mpv or GL;
- `MPV_RENDER_PARAM_BLOCK_FOR_TARGET_TIME` = 0 and `video-timing-offset=0`: the render call never sleeps;
- the render call happens only when `mpv_render_context_update()` reports `MPV_RENDER_UPDATE_FRAME`;
- the GL state mpv may touch is saved and restored around every call that runs mpv's renderer (`_GLState`).

libmpv is optional: nothing here loads it at import. `availability()` tries once (cached) and gives the reason when it
is missing; `MpvVideo` needs a current GL context.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import math
import os
import sys
import threading
from pathlib import Path

#: the repository's folder for the optional DLL (git-ignored; AD-047 §4)
VENDOR_DIR = Path(__file__).resolve().parents[3] / "vendor" / "libmpv"
ENV_VAR = "MIRAI_LIBMPV"
MIN_API = (2, 0)

#: AD-047 §5, fixed by the reference-PC run (spike §13): software decoding with two decoder threads
OPTIONS = {
    "vo": "libmpv", "hwdec": "no", "vd-lavc-threads": "2", "audio": "no", "aid": "no", "sid": "no",
    "keep-open": "yes", "pause": "yes", "idle": "yes", "video-timing-offset": "0", "hr-seek": "yes",
    "hr-seek-framedrop": "no", "demuxer-max-back-bytes": "50MiB", "profile": "fast", "terminal": "no",
    "config": "no", "input-default-bindings": "no", "osc": "no", "load-scripts": "no", "ytdl": "no",
    "input-vo-keyboard": "no",
}
#: options an older or a minimal build may not know: ignored when refused
OPTIONAL_OPTIONS = frozenset({"osc", "load-scripts", "ytdl", "input-vo-keyboard", "profile"})

# -- client.h -----------------------------------------------------------------------------------------------------

MPV_FORMAT_NONE, MPV_FORMAT_STRING, MPV_FORMAT_FLAG, MPV_FORMAT_INT64, MPV_FORMAT_DOUBLE = 0, 1, 3, 4, 5
EV_NONE, EV_SHUTDOWN, EV_LOG, EV_COMMAND_REPLY = 0, 1, 2, 5
EV_START_FILE, EV_END_FILE, EV_FILE_LOADED = 6, 7, 8
EV_PLAYBACK_RESTART, EV_PROPERTY_CHANGE = 21, 22
END_FILE_REASON_ERROR = 4

# -- render.h / render_gl.h ---------------------------------------------------------------------------------------

P_INVALID, P_API_TYPE, P_GL_INIT, P_GL_FBO, P_FLIP_Y = 0, 1, 2, 3, 4
P_ADVANCED_CONTROL, P_BLOCK_FOR_TARGET_TIME, P_RENDERER = 10, 12, 23
RENDER_UPDATE_FRAME = 1

OBSERVED = (("time-pos", MPV_FORMAT_DOUBLE), ("duration", MPV_FORMAT_DOUBLE), ("pause", MPV_FORMAT_FLAG),
            ("container-fps", MPV_FORMAT_DOUBLE), ("dwidth", MPV_FORMAT_INT64), ("dheight", MPV_FORMAT_INT64),
            ("eof-reached", MPV_FORMAT_FLAG), ("video-codec", MPV_FORMAT_STRING))


class mpv_event(ctypes.Structure):
    _fields_ = [("event_id", ctypes.c_int), ("error", ctypes.c_int), ("reply_userdata", ctypes.c_uint64),
                ("data", ctypes.c_void_p)]


class mpv_event_property(ctypes.Structure):
    _fields_ = [("name", ctypes.c_char_p), ("format", ctypes.c_int), ("data", ctypes.c_void_p)]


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


_SIGNATURES = {
    "mpv_client_api_version": (ctypes.c_ulong, []),
    "mpv_error_string": (ctypes.c_char_p, [ctypes.c_int]),
    "mpv_create": (ctypes.c_void_p, []),
    "mpv_initialize": (ctypes.c_int, [ctypes.c_void_p]),
    "mpv_terminate_destroy": (None, [ctypes.c_void_p]),
    "mpv_set_option_string": (ctypes.c_int, [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]),
    "mpv_command_async": (ctypes.c_int, [ctypes.c_void_p, ctypes.c_uint64, ctypes.POINTER(ctypes.c_char_p)]),
    "mpv_observe_property": (ctypes.c_int, [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_char_p, ctypes.c_int]),
    "mpv_wait_event": (ctypes.POINTER(mpv_event), [ctypes.c_void_p, ctypes.c_double]),
    "mpv_render_context_create": (ctypes.c_int, [ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p,
                                                 ctypes.POINTER(mpv_render_param)]),
    "mpv_render_context_set_update_callback": (None, [ctypes.c_void_p, UPDATE_CB, ctypes.c_void_p]),
    "mpv_render_context_update": (ctypes.c_uint64, [ctypes.c_void_p]),
    "mpv_render_context_render": (ctypes.c_int, [ctypes.c_void_p, ctypes.POINTER(mpv_render_param)]),
    "mpv_render_context_report_swap": (None, [ctypes.c_void_p]),
    "mpv_render_context_free": (None, [ctypes.c_void_p]),
}


# -- finding the library ------------------------------------------------------------------------------------------

def candidates() -> list[str]:
    """Where libmpv is looked for, in order (AD-047 §4): `MIRAI_LIBMPV`, `vendor/libmpv/`, the system's names."""
    names = []
    env = os.environ.get(ENV_VAR)
    if env:
        names.append(env)
    if sys.platform == "win32":
        names += [str(VENDOR_DIR / "libmpv-2.dll"), str(VENDOR_DIR / "mpv-2.dll"), "libmpv-2.dll", "mpv-2.dll"]
    else:
        names += [str(VENDOR_DIR / "libmpv.so.2"), "libmpv.so.2", "libmpv.so.1", ctypes.util.find_library("mpv") or ""]
    return [n for n in names if n]


def load_library():
    """The libmpv shared library with its signatures set. Raises OSError naming every path tried."""
    errors = []
    for name in candidates():
        absolute = os.path.isabs(name)
        if absolute and not os.path.exists(name):
            errors.append(f"{name}: not there")
            continue
        try:
            if sys.platform == "win32" and absolute:
                os.add_dll_directory(os.path.dirname(name))  # vulkan-1.dll next to it (spike §9)
            lib = ctypes.CDLL(name)
        except OSError as exc:
            errors.append(f"{name}: {exc}")
            continue
        try:
            for fn, (res, args) in _SIGNATURES.items():
                f = getattr(lib, fn)
                f.restype, f.argtypes = res, args
        except AttributeError as exc:
            errors.append(f"{name}: not libmpv ({exc})")
            continue
        lib._mirai_path = name
        return lib
    raise OSError("libmpv not found; tried:\n  " + "\n  ".join(errors))


def api_version(lib) -> tuple[int, int]:
    v = lib.mpv_client_api_version()
    return (v >> 16, v & 0xFFFF)


_AVAILABILITY: tuple | None = None
_LIB = None


def availability(refresh: bool = False) -> tuple[bool, str]:
    """(True, the library's path) or (False, why not) - tried once and cached; creates no mpv core."""
    global _AVAILABILITY, _LIB
    if _AVAILABILITY is None or refresh:
        try:
            lib = load_library()
            if api_version(lib) < MIN_API:
                raise OSError(f"libmpv client API {api_version(lib)} < {MIN_API}")
            _LIB = lib
            _AVAILABILITY = (True, lib._mirai_path)
        except OSError as exc:
            first = str(exc).splitlines()[0]
            _AVAILABILITY = (False, f"libmpv fehlt ({first}): libmpv-2.dll und vulkan-1.dll nach "
                                    f"{VENDOR_DIR} legen (AD-047 §4)")
    return _AVAILABILITY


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


# -- GL state around mpv's renderer -------------------------------------------------------------------------------

_CAPS = ("GL_BLEND", "GL_DEPTH_TEST", "GL_CULL_FACE", "GL_SCISSOR_TEST", "GL_STENCIL_TEST", "GL_FRAMEBUFFER_SRGB",
         "GL_DITHER")


class _GLState:
    """Saves what mpv's renderer may change and restores it (render_gl.h: mpv expects and leaves "reasonable"
    defaults; Mirai's frame must not see a difference)."""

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
            "pack_alignment": geti(gl.GL_PACK_ALIGNMENT), "active_texture": geti(gl.GL_ACTIVE_TEXTURE),
            "blend_factors": (geti(gl.GL_BLEND_SRC_RGB), geti(gl.GL_BLEND_DST_RGB), geti(gl.GL_BLEND_SRC_ALPHA),
                              geti(gl.GL_BLEND_DST_ALPHA)),
            "blend_eq": (geti(gl.GL_BLEND_EQUATION_RGB), geti(gl.GL_BLEND_EQUATION_ALPHA)),
            "color_mask": geti(gl.GL_COLOR_WRITEMASK, 4), "depth_mask": geti(gl.GL_DEPTH_WRITEMASK),
        }
        for cap in _CAPS:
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
        for cap in _CAPS:
            (gl.glEnable if s[cap] else gl.glDisable)(getattr(gl, cap))
        for u in range(_GLState.UNITS):
            gl.glActiveTexture(gl.GL_TEXTURE0 + u)
            gl.glBindTexture(gl.GL_TEXTURE_2D, s[f"tex2d_{u}"])
            gl.glBindSampler(u, s[f"sampler_{u}"])
        gl.glActiveTexture(s["active_texture"])


# -- the backend --------------------------------------------------------------------------------------------------

class MpvVideo:
    """One video, rendered by libmpv into a texture this object owns (RGBA8, `texture` / `texture_size`), GL-oriented
    (`FLIP_Y`: row 0 = the picture's bottom, as `BackdropPass._upload` makes a photo).

    The backend `video_reference.VideoReference` drives: `load`, `seek`, `step`, `set_pause`, `pump`,
    `render_if_needed`, `release`; the values `time_pos`, `duration`, `fps`, `paused`, `eof`, `size`, `restarts`
    (playback restarts seen: a seek has shown its frame), `loaded` and `error`. Create and release it with the GL
    context current."""

    def __init__(self, lib=None) -> None:
        from pyglet import gl

        if lib is None:
            ok, why = availability()
            if not ok:
                raise RuntimeError(why)
            lib = _LIB
        self.lib = lib
        self.api = api_version(lib)
        self.props: dict[str, object] = {}
        self.restarts = 0
        self.loaded = False
        self.error: str | None = None
        self._frame_pending = threading.Event()
        self._next_reply = 1
        self.fbo = 0
        self.texture = 0
        self.texture_size = (0, 0)
        self.ctx = None
        self.handle = None
        h = lib.mpv_create()
        if not h:
            raise RuntimeError("mpv_create failed")
        self.handle = h
        try:
            for k, v in OPTIONS.items():
                err = lib.mpv_set_option_string(h, k.encode(), v.encode())
                if err < 0 and k not in OPTIONAL_OPTIONS:
                    raise RuntimeError(f"mpv option {k}={v}: {self._error_text(err)}")
            self._check(lib.mpv_initialize(h), "mpv_initialize")
            for i, (name, fmt) in enumerate(OBSERVED):
                lib.mpv_observe_property(h, 1000 + i, name.encode(), fmt)
            self._get_proc = make_get_proc_address()  # kept alive: mpv calls it during create
            init = mpv_opengl_init_params(self._get_proc, None)
            api_type = ctypes.c_char_p(b"opengl")
            advanced = ctypes.c_int(0)
            self._renderer = ctypes.c_char_p(b"gpu")
            params = [mpv_render_param(P_API_TYPE, ctypes.cast(api_type, ctypes.c_void_p)),
                      mpv_render_param(P_GL_INIT, ctypes.cast(ctypes.pointer(init), ctypes.c_void_p)),
                      mpv_render_param(P_ADVANCED_CONTROL, ctypes.cast(ctypes.pointer(advanced), ctypes.c_void_p))]
            if self.api >= (2, 7):  # MPV_RENDER_PARAM_RENDERER exists from client API 2.7 on (older: always "gpu")
                params.append(mpv_render_param(P_RENDERER, ctypes.cast(self._renderer, ctypes.c_void_p)))
            params.append(mpv_render_param(P_INVALID, None))
            arr = (mpv_render_param * len(params))(*params)
            ctx = ctypes.c_void_p()
            saved = _GLState.snapshot()
            try:
                self._check(lib.mpv_render_context_create(ctypes.byref(ctx), h, arr), "mpv_render_context_create")
            finally:
                _GLState.restore(saved)
            self.ctx = ctx
        except Exception:
            self.release()
            raise
        self._update_cb = UPDATE_CB(self._on_update)  # kept alive: mpv calls it from its own thread
        lib.mpv_render_context_set_update_callback(self.ctx, self._update_cb, None)
        self._fbo_param = mpv_opengl_fbo(0, 0, 0, gl.GL_RGBA8)
        self._flip = ctypes.c_int(1)
        self._block = ctypes.c_int(0)
        self._render_params = (mpv_render_param * 4)(
            mpv_render_param(P_GL_FBO, ctypes.cast(ctypes.pointer(self._fbo_param), ctypes.c_void_p)),
            mpv_render_param(P_FLIP_Y, ctypes.cast(ctypes.pointer(self._flip), ctypes.c_void_p)),
            mpv_render_param(P_BLOCK_FOR_TARGET_TIME, ctypes.cast(ctypes.pointer(self._block), ctypes.c_void_p)),
            mpv_render_param(P_INVALID, None))

    # -- plumbing --------------------------------------------------------------------------------------------------

    def _error_text(self, err: int) -> str:
        text = self.lib.mpv_error_string(err)
        return text.decode(errors="replace") if text else str(err)

    def _check(self, err: int, what: str) -> None:
        if err < 0:
            raise RuntimeError(f"{what}: {self._error_text(err)}")

    def _on_update(self, _ctx) -> None:  # mpv thread: no mpv, no GL, only the flag
        self._frame_pending.set()

    def command(self, *args: str) -> int:
        """An asynchronous command (never blocks on the core). Returns its reply id."""
        if self.handle is None:
            return 0
        rid = self._next_reply
        self._next_reply += 1
        arr = (ctypes.c_char_p * (len(args) + 1))(*[a.encode() for a in args], None)
        self._check(self.lib.mpv_command_async(self.handle, rid, arr), " ".join(args))
        return rid

    # -- what VideoReference drives ----------------------------------------------------------------------------------

    def load(self, path) -> None:
        self.loaded = False
        self.error = None
        self.command("loadfile", str(path), "replace")

    def seek(self, seconds: float) -> None:
        """An exact seek (`hr-seek`) to `seconds`, the time base mpv shows (`time-pos`)."""
        self.command("seek", f"{max(0.0, seconds):.6f}", "absolute+exact")

    def step(self, direction: int) -> None:
        """mpv's own frame step (the fallback without a frame rate, AD-047 §7)."""
        self.command("frame-step" if direction > 0 else "frame-back-step")

    def set_pause(self, paused: bool) -> None:
        self.command("set", "pause", "yes" if paused else "no")

    def _num(self, name: str) -> float | None:
        value = self.props.get(name)
        return float(value) if isinstance(value, (int, float)) and math.isfinite(value) else None

    @property
    def time_pos(self) -> float | None:
        return self._num("time-pos")

    @property
    def duration(self) -> float | None:
        return self._num("duration")

    @property
    def fps(self) -> float | None:
        fps = self._num("container-fps")
        return fps if fps is not None and fps > 0.0 else None

    @property
    def paused(self) -> bool:
        return self.props.get("pause") is not False

    @property
    def eof(self) -> bool:
        return bool(self.props.get("eof-reached"))

    @property
    def size(self) -> tuple[int, int]:
        """The video's display size (mpv's `dwidth` / `dheight`), (0, 0) before it is known."""
        w, h = self.props.get("dwidth") or 0, self.props.get("dheight") or 0
        return (int(w), int(h)) if w and h else (0, 0)

    def pump(self) -> None:
        """Reads every queued event (non-blocking)."""
        if self.handle is None:
            return
        while True:
            ev = self.lib.mpv_wait_event(self.handle, 0.0).contents
            eid = ev.event_id
            if eid == EV_NONE or eid == EV_SHUTDOWN:
                return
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
            elif eid == EV_PLAYBACK_RESTART:
                self.restarts += 1
            elif eid == EV_FILE_LOADED:
                self.loaded = True
            elif eid == EV_END_FILE:
                end = ctypes.cast(ev.data, ctypes.POINTER(mpv_event_end_file)).contents
                if end.reason == END_FILE_REASON_ERROR and not self.loaded:
                    self.error = self._error_text(end.error)
            elif eid == EV_COMMAND_REPLY and ev.error < 0 and not self.loaded and self.error is None:
                self.error = self._error_text(ev.error)

    def _ensure_target(self) -> None:
        from pyglet import gl

        w, h = self.size
        if not w or not h or ((w, h) == self.texture_size and self.texture):
            return
        self._drop_target()
        tex, fbo = gl.GLuint(), gl.GLuint()
        prev_tex, prev_fbo = gl.GLint(), gl.GLint()
        gl.glGetIntegerv(gl.GL_TEXTURE_BINDING_2D, ctypes.byref(prev_tex))
        gl.glGenTextures(1, ctypes.byref(tex))
        gl.glBindTexture(gl.GL_TEXTURE_2D, tex.value)
        gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA8, w, h, 0, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, None)
        for pname, val in ((gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR), (gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR),
                           (gl.GL_TEXTURE_WRAP_S, gl.GL_CLAMP_TO_EDGE), (gl.GL_TEXTURE_WRAP_T, gl.GL_CLAMP_TO_EDGE)):
            gl.glTexParameteri(gl.GL_TEXTURE_2D, pname, val)
        gl.glBindTexture(gl.GL_TEXTURE_2D, prev_tex.value)
        gl.glGetIntegerv(gl.GL_FRAMEBUFFER_BINDING, ctypes.byref(prev_fbo))
        gl.glGenFramebuffers(1, ctypes.byref(fbo))
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, fbo.value)
        gl.glFramebufferTexture2D(gl.GL_FRAMEBUFFER, gl.GL_COLOR_ATTACHMENT0, gl.GL_TEXTURE_2D, tex.value, 0)
        status = gl.glCheckFramebufferStatus(gl.GL_FRAMEBUFFER)
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, prev_fbo.value)
        self.texture, self.fbo, self.texture_size = tex.value, fbo.value, (w, h)
        if status != gl.GL_FRAMEBUFFER_COMPLETE:
            self._drop_target()
            raise RuntimeError(f"video FBO incomplete: 0x{status:x}")
        self._fbo_param.fbo, self._fbo_param.w, self._fbo_param.h = fbo.value, w, h

    def _drop_target(self) -> None:
        from pyglet import gl

        if self.fbo:
            gl.glDeleteFramebuffers(1, ctypes.byref(gl.GLuint(self.fbo)))
        if self.texture:
            gl.glDeleteTextures(1, ctypes.byref(gl.GLuint(self.texture)))
        self.fbo = self.texture = 0
        self.texture_size = (0, 0)

    def render_if_needed(self) -> bool:
        """On the GL thread, once per tick: the next video frame into the texture when mpv has one. True = the
        texture changed."""
        if self.ctx is None or not self._frame_pending.is_set():
            return False
        self._frame_pending.clear()
        flags = self.lib.mpv_render_context_update(self.ctx)
        if not flags & RENDER_UPDATE_FRAME:
            return False
        self._ensure_target()
        if not self.fbo:
            return False
        saved = _GLState.snapshot()
        try:
            err = self.lib.mpv_render_context_render(self.ctx, self._render_params)
        finally:
            _GLState.restore(saved)
        self._check(err, "mpv_render_context_render")
        self.lib.mpv_render_context_report_swap(self.ctx)
        return True

    def release(self) -> None:
        """Frees the render context (GL current, before the core: render.h), the core, then the texture."""
        if self.ctx is not None:
            saved = _GLState.snapshot()
            try:
                self.lib.mpv_render_context_free(self.ctx)
            finally:
                _GLState.restore(saved)
            self.ctx = None
        if self.handle is not None:
            self.lib.mpv_terminate_destroy(self.handle)
            self.handle = None
        self._drop_target()
