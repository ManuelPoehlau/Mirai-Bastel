"""Shared helpers of the video spike: measurement statistics, process / GPU memory, the frame-code reader on the video
FBO and the machine header. Imports nothing from `src/` and nothing from other experiments."""

from __future__ import annotations

import ctypes
import os
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import framecode  # noqa: E402


# -- statistics ---------------------------------------------------------------------------------------------------

def pct(values, q: float) -> float:
    """The q-quantile (0..1) by nearest rank; NaN for an empty list."""
    if not values:
        return float("nan")
    s = sorted(values)
    return s[min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))]


def summary(values) -> dict:
    if not values:
        return {"n": 0}
    return {"n": len(values), "p50": round(pct(values, 0.5), 2), "p95": round(pct(values, 0.95), 2),
            "max": round(max(values), 2), "min": round(min(values), 2), "mean": round(statistics.fmean(values), 2)}


def fmt(s: dict, unit: str = "ms") -> str:
    if not s or s.get("n", 0) == 0:
        return "n/a"
    return f"p50 {s['p50']:7.1f}  p95 {s['p95']:7.1f}  max {s['max']:7.1f} {unit} (n={s['n']})"


# -- process / GPU resources --------------------------------------------------------------------------------------

def rss_mb() -> float | None:
    """Resident memory of this process (MB)."""
    if sys.platform == "win32":
        class PMC(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
        pmc = PMC()
        pmc.cb = ctypes.sizeof(PMC)
        k32 = ctypes.WinDLL("kernel32")
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        psapi = ctypes.WinDLL("psapi")
        psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(PMC), ctypes.c_ulong]
        if psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
            return pmc.WorkingSetSize / 2**20
        return None
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024.0
    except OSError:
        pass
    return None


def vram_free_mb() -> float | None:
    """Free video memory by GL_NVX_gpu_memory_info (NVIDIA drivers, the 9800 GTX's 342.01 included); None elsewhere."""
    from pyglet import gl

    if not gl.gl_info.have_extension("GL_NVX_gpu_memory_info"):
        return None
    v = gl.GLint()
    try:
        gl.glGetIntegerv(0x9049, ctypes.byref(v))  # GPU_MEMORY_INFO_CURRENT_AVAILABLE_VIDMEM_NVX, kB
    except gl.GLException:
        return None
    return v.value / 1024.0


class CpuMeter:
    """Process CPU (all threads) and this thread's CPU over a span; the difference is libmpv's threads (demux,
    decode, core) plus pyglet/driver threads. Per-core load only with the optional `psutil`."""

    def __init__(self) -> None:
        try:
            import psutil  # optional, not a project dependency

            self._psutil = psutil
            psutil.cpu_percent(percpu=True)
        except ImportError:
            self._psutil = None
        self.t0 = time.perf_counter()
        self.p0 = time.process_time()
        self.th0 = time.thread_time()

    def stop(self) -> dict:
        wall = time.perf_counter() - self.t0
        proc = time.process_time() - self.p0
        main = time.thread_time() - self.th0
        out = {"wall_s": round(wall, 2), "process_cores": round(proc / wall, 2), "main_thread_cores": round(main / wall, 2),
               "other_threads_cores": round((proc - main) / wall, 2)}
        if self._psutil is not None:
            out["per_core_percent"] = self._psutil.cpu_percent(percpu=True)
        return out


# -- the frame code, read back from the video FBO (verification only: a small glReadPixels, never per frame in
# production) ---------------------------------------------------------------------------------------------------

def read_code(video) -> int | None:
    from pyglet import gl

    w, h = video.size
    if not video.fbo or not h:
        return None
    x, y, rw, rh = framecode.region(h)
    prev = gl.GLint()
    gl.glGetIntegerv(gl.GL_READ_FRAMEBUFFER_BINDING, ctypes.byref(prev))
    gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, video.fbo)
    buf = (ctypes.c_ubyte * (rw * rh * 4))()
    align = gl.GLint()
    gl.glGetIntegerv(gl.GL_PACK_ALIGNMENT, ctypes.byref(align))
    gl.glPixelStorei(gl.GL_PACK_ALIGNMENT, 1)
    gl.glReadPixels(x, h - y - rh, rw, rh, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, buf)  # GL-oriented texture: top = high y
    gl.glPixelStorei(gl.GL_PACK_ALIGNMENT, align.value)
    gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, prev.value)
    img = np.frombuffer(buf, np.uint8).reshape(rh, rw, 4)[::-1]
    return framecode.read(img, h)


def wait_frame(video, expect, timeout: float = 5.0, idle_sleep: float = 0.0005, on_tick=None):
    """Pumps and renders until the frame code equals `expect` (an int, or a callable(code) -> bool).
    Returns (latency ms or None on timeout, the codes shown on the way, the last code)."""
    ok = expect if callable(expect) else (lambda c: c == expect)
    t0 = time.perf_counter()
    shown: list[int | None] = []
    last = None
    while True:
        video.pump()
        if on_tick is not None:
            on_tick()
        if video.render_if_needed():
            last = read_code(video)
            shown.append(last)
            if ok(last):
                return (time.perf_counter() - t0) * 1e3, shown, last
        if time.perf_counter() - t0 > timeout:
            return None, shown, last
        time.sleep(idle_sleep)


def settle(video, quiet: float = 0.25, timeout: float = 3.0):
    """Renders until no new frame arrived for `quiet` seconds; returns the last code read (None if none)."""
    t0 = last_t = time.perf_counter()
    last = read_code(video) if video.fbo else None
    while time.perf_counter() - t0 < timeout:
        video.pump()
        if video.render_if_needed():
            last = read_code(video)
            last_t = time.perf_counter()
        elif time.perf_counter() - last_t > quiet:
            break
        time.sleep(0.001)
    return last


# -- the header ---------------------------------------------------------------------------------------------------

def cpu_name() -> str:
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                return winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
        except OSError:
            return platform.processor()
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor()


def git_state() -> str:
    try:
        head = subprocess.run(["git", "rev-parse", "--short=10", "HEAD"], cwd=REPO_ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no", "--", str(HERE)],
                               cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout.strip()
        return f"commit {head}, spike folder {'modified' if dirty else 'clean'}"
    except (OSError, subprocess.CalledProcessError):
        return "commit unknown"


def header(title: str) -> list[str]:
    from pyglet import gl

    import mpv_gl
    import pyglet

    renderer = gl.gl_info.get_renderer()
    lines = [title,
             f"Machine: {cpu_name()}, {os.cpu_count()} logical CPUs, {platform.platform()}",
             f"GL: {gl.gl_info.get_version_string()} / {renderer} / {gl.gl_info.get_vendor()}",
             f"Python {platform.python_version()}, pyglet {pyglet.version}, NumPy {np.__version__}",
             f"libmpv: {mpv_gl.libmpv_info()}",
             f"Source: {git_state()}"]
    if "llvmpipe" in renderer.lower() or "softpipe" in renderer.lower() or "swrast" in renderer.lower():
        lines.append("NOTE: software GL (llvmpipe): GPU and upload timings are NOT representative; "
                     "this run is a function check only - the reference PC decides.")
    vram = vram_free_mb()
    if vram is not None:
        lines.append(f"VRAM free at start: {vram:.0f} MB (NVX)")
    return lines
