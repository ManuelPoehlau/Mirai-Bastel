"""Deterministic test footage with a machine-readable frame number in every frame (`framecode.py`).

Usage (repo root; needs `ffmpeg` on PATH or --ffmpeg PATH):
    python experiments/video_reference_spike/make_test_clips.py                  # the standard set, 20 s each
    python experiments/video_reference_spike/make_test_clips.py --seconds 10 --uhd
    python experiments/video_reference_spike/make_test_clips.py --only 720p30

Per resolution / rate one lossless FFV1 master is rendered from NumPy, then every variant is encoded from it with the
same picture, so the variants differ only in the codec settings (the table `VARIANTS`). Output: `clips/` next to this
file (git-ignored) plus `clips/manifest.json` (encode parameters, frames, size, MB/min, the VFR clip's timestamps).

The picture: a slow colour gradient, a moving textured disc ("a face-sized object" with fine detail), a drifting
fine-line pattern and the frame number as code + 7-segment digits. Synthetic footage is harder to compress than a
filmed face in front of a plain wall in some regions and easier in others: file sizes are comparable between
variants, not with real footage. `prepare_reference.py` makes a working copy of real footage.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import framecode  # noqa: E402

# name -> (container, ffmpeg video args)
VARIANTS = {
    "h264_gop250": ("mp4", ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-g", "250", "-bf", "3",
                            "-pix_fmt", "yuv420p", "-movflags", "+faststart"]),
    "h264_gop12": ("mp4", ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-g", "12", "-keyint_min", "12",
                           "-sc_threshold", "0", "-bf", "2", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]),
    "h264_intra": ("mp4", ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-g", "1", "-bf", "0",
                           "-pix_fmt", "yuv420p", "-movflags", "+faststart"]),
    "mjpeg": ("mkv", ["-c:v", "mjpeg", "-q:v", "3", "-pix_fmt", "yuvj420p"]),
    "ffv1": ("mkv", ["-c:v", "ffv1", "-level", "3", "-g", "1", "-slices", "4", "-pix_fmt", "yuv420p"]),
}

# (label, width, height, fps, variants)
SETS = [
    ("720p30", 1280, 720, 30, ["h264_gop250", "h264_gop12", "h264_intra", "mjpeg", "ffv1"]),
    ("1080p30", 1920, 1080, 30, ["h264_gop250", "h264_gop12", "h264_intra", "mjpeg", "ffv1"]),
    ("1080p24", 1920, 1080, 24, ["h264_gop250", "h264_intra"]),
]
UHD_SET = ("2160p30", 3840, 2160, 30, ["h264_gop250"])
VFR_SET = ("720vfr", 1280, 720, 30, ["h264_gop12", "mjpeg"])

SEG = {  # 7-segment: a b c d e f g
    "0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg", "5": "acdfg", "6": "acdefg", "7": "abc",
    "8": "abcdefg", "9": "abcdfg"}


def digits(frame: np.ndarray, text: str, x: int, y: int, h: int) -> None:
    w, t = h // 2, max(2, h // 10)
    for ch in text:
        segs = SEG[ch]
        boxes = {"a": (x, y, w, t), "g": (x, y + h // 2 - t // 2, w, t), "d": (x, y + h - t, w, t),
                 "f": (x, y, t, h // 2), "b": (x + w - t, y, t, h // 2),
                 "e": (x, y + h // 2, t, h // 2), "c": (x + w - t, y + h // 2, t, h // 2)}
        for s in segs:
            bx, by, bw, bh = boxes[s]
            frame[by:by + bh, bx:bx + bw] = (255, 255, 0)
        x += w + t * 2


class Painter:
    def __init__(self, w: int, h: int) -> None:
        self.w, self.h = w, h
        y, x = np.mgrid[0:h, 0:w].astype(np.float32)
        self.x, self.y = x / w, y / h
        rng = np.random.default_rng(42)
        self.tex = (rng.random((h // 4 + 1, w // 4 + 1)) * 60).astype(np.float32)
        self.tex = np.kron(self.tex, np.ones((4, 4), np.float32))[:h, :w]

    def frame(self, n: int, t: float) -> np.ndarray:
        x, y = self.x, self.y
        out = np.empty((self.h, self.w, 3), np.float32)
        out[..., 0] = 90 + 60 * np.sin(2.0 * x + 0.4 * t)
        out[..., 1] = 80 + 50 * np.sin(3.0 * y - 0.3 * t)
        out[..., 2] = 100 + 40 * np.cos(2.5 * (x + y) + 0.2 * t)
        out += (12 * np.sin(140 * x + 9 * t))[..., None]  # fine lines drifting: inter-frame motion everywhere
        cx, cy, r = 0.5 + 0.25 * np.sin(0.7 * t), 0.55 + 0.12 * np.cos(0.5 * t), 0.22
        d = ((x - cx) * self.w / self.h) ** 2 + (y - cy) ** 2
        disc = d < r * r
        out[disc] = out[disc] * 0.4 + (np.array([200.0, 160.0, 140.0]) + self.tex[disc][:, None]) * 0.6
        img = np.clip(out, 0, 255).astype(np.uint8)
        framecode.stamp(img, n)
        dh = framecode.cell_size(self.h) * 2
        digits(img, f"{n:05d}", self.w - dh * 4, dh // 2, dh)
        return img


def ffmpeg_cmd(ffmpeg: str) -> list[str]:
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]


def render_master(ffmpeg: str, path: Path, w: int, h: int, fps: int, frames: int, vfr: bool) -> list[float] | None:
    painter = Painter(w, h)
    cmd = ffmpeg_cmd(ffmpeg) + ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-"]
    pts = None
    if vfr:
        # every 4th frame waits one extra half frame: real-world-like irregular spacing (phone footage)
        cmd += ["-vf", f"settb=1/90000,setpts='(N/{fps}+floor(N/4)/{2 * fps})/TB'", "-fps_mode", "passthrough",
                "-enc_time_base:v", "1:90000"]
        pts = [n / fps + (n // 4) / (2 * fps) for n in range(frames)]
    cmd += VARIANTS["ffv1"][1] + [str(path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for n in range(frames):
        t = pts[n] if pts else n / fps
        proc.stdin.write(painter.frame(n, t).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg failed for {path}")
    return pts


def encode(ffmpeg: str, master: Path, out: Path, args: list[str], vfr: bool) -> float:
    t0 = time.perf_counter()
    # VFR: keep every timestamp; a fine encoder / track time base, otherwise the 30 fps input rate rounds them back
    keep = ["-fps_mode", "passthrough", "-enc_time_base:v", "1:90000"] if vfr else []
    if vfr and out.suffix == ".mp4":
        keep += ["-video_track_timescale", "90000"]
    cmd = ffmpeg_cmd(ffmpeg) + ["-i", str(master)] + keep + args + [str(out)]
    subprocess.run(cmd, check=True)
    return time.perf_counter() - t0


def probe_pts(ffprobe: str, path: Path) -> list[float]:
    out = subprocess.run([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=pts_time",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True).stdout
    vals = [v.strip().strip(",") for v in out.split()]
    return [float(v) for v in vals if v and v != "N/A"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=HERE / "clips")
    ap.add_argument("--seconds", type=float, default=20.0)
    ap.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "ffmpeg")
    ap.add_argument("--uhd", action="store_true", help="also a 3840x2160 H.264 clip (working-copy question)")
    ap.add_argument("--no-vfr", action="store_true")
    ap.add_argument("--only", nargs="*", default=None, help="labels, e.g. 720p30 720vfr")
    ap.add_argument("--skip-existing", action="store_true", help="skip a set whose clips are all in the manifest")
    args = ap.parse_args(argv)
    ffprobe = str(Path(args.ffmpeg).with_name("ffprobe" + Path(args.ffmpeg).suffix)) \
        if Path(args.ffmpeg).parent != Path(".") else (shutil.which("ffprobe") or "ffprobe")
    args.out.mkdir(parents=True, exist_ok=True)
    sets = list(SETS) + ([UHD_SET] if args.uhd else []) + ([] if args.no_vfr else [VFR_SET])
    if args.only:
        sets = [s for s in sets if s[0] in args.only]
    manifest_path = args.out / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"clips": {}}
    ver = subprocess.run([args.ffmpeg, "-version"], capture_output=True, text=True).stdout.splitlines()[0]
    manifest["ffmpeg"] = ver
    for label, w, h, fps, variants in sets:
        if args.skip_existing and all(f"{label}_{v}.{VARIANTS[v][0]}" in manifest["clips"]
                                      and (args.out / f"{label}_{v}.{VARIANTS[v][0]}").exists() for v in variants):
            print(f"{label}: present, skipped")
            continue
        frames = int(round(args.seconds * fps))
        vfr = label.endswith("vfr")
        master = args.out / f"{label}_master_ffv1.mkv"
        t0 = time.perf_counter()
        pts = render_master(args.ffmpeg, master, w, h, fps, frames, vfr)
        print(f"{label}: master {frames} frames in {time.perf_counter() - t0:.1f} s")
        for v in variants:
            container, vargs = VARIANTS[v]
            out = args.out / f"{label}_{v}.{container}"
            if v == "ffv1" and not vfr:
                shutil.copyfile(master, out)
                secs = 0.0
            else:
                secs = encode(args.ffmpeg, master, out, vargs, vfr)
            size = out.stat().st_size
            entry = {"file": out.name, "label": label, "variant": v, "width": w, "height": h, "fps": fps,
                     "frames": frames, "seconds": args.seconds, "vfr": vfr, "bytes": size,
                     "mb_per_min": round(size / 1e6 / (args.seconds / 60.0), 1),
                     "encode_args": vargs, "encode_s": round(secs, 1)}
            if vfr:
                got = probe_pts(ffprobe, out)
                entry["pts"] = [round(p, 6) for p in got]  # the file's own timestamps are the truth
                entry["pts_intended"] = [round(p, 6) for p in pts]
                entry["pts_probe_matches"] = len(got) == len(pts) and all(abs(a - b) < 0.002 for a, b in zip(got, pts))
            manifest["clips"][out.name] = entry
            manifest_path.write_text(json.dumps(manifest, indent=1))
            print(f"  {out.name:<28} {size / 1e6:8.1f} MB  {entry['mb_per_min']:8.1f} MB/min")
        master.unlink(missing_ok=True)  # the ffv1 variant is a copy of it
    manifest_path.write_text(json.dumps(manifest, indent=1))
    print(f"manifest: {manifest_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
