"""Makes a scrub-friendly working copy of reference footage (the workflow the spike recommends; spike code).

Usage (repo root; needs ffmpeg):
    python experiments/video_reference_spike/prepare_reference.py C:/ref/anna_phone.mp4
    python experiments/video_reference_spike/prepare_reference.py IN.mov --height 1080 --fps 25 --gop 1

What the copy is (defaults = the spike's recommendation, see docs/research/VIDEO_REFERENCE_SPIKE_2026-12-09.md §5):
- constant frame rate (`--fps`, default: the source's average rate) - phone footage is often VFR, and frame numbers,
  `-1` / `+1` by time and the timeline are only exact on CFR;
- at most `--height` lines (default 1080; 720 for long clips), the width by the aspect;
- H.264 (yuv420p, CRF 18) with a keyframe every `--gop` frames (default 1 = all-intra: every step and every seek
  decodes one frame; 12 = smaller files, a back step decodes up to 12 frames);
- no audio, `+faststart`.
Writes `<name>_ref_<height>p<fps>_g<gop>.mp4` next to the input (or `--out`) and prints the size and MB/min.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path


def rate(text: str | None) -> Fraction:
    """ffprobe writes ``0/0`` when it cannot tell a rate (a Matroska stream with no frame rate and no frames, as an
    empty or still-running Darts session.mkv gives, Manu 2026-12-26); that is "unknown" = 0, not a crash."""
    try:
        num, _, den = (text or "0/0").partition("/")
        return Fraction(int(num), int(den or 1)) if int(den or 1) else Fraction(0)
    except ValueError:
        return Fraction(0)


def probe(ffprobe: str, path: Path) -> dict:
    out = subprocess.run([ffprobe, "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                          "stream=width,height,avg_frame_rate,r_frame_rate,codec_name,nb_read_packets:format=duration",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    data = json.loads(out)
    streams = data.get("streams") or []
    if not streams:
        raise SystemExit(f"Im Video ist keine Bildspur zu finden: {path}")
    st = streams[0]
    return {"w": int(st.get("width", 0)), "h": int(st.get("height", 0)), "avg": rate(st.get("avg_frame_rate")),
            "r": rate(st.get("r_frame_rate")), "codec": st.get("codec_name", "?"),
            "duration": float(data.get("format", {}).get("duration", 0.0) or 0.0),
            "frames": int(st.get("nb_read_packets", 0) or 0)}


def source_rate(src: dict) -> tuple[float, bool]:
    """(measured frames per second, VFR?). The container's own average is unreliable (Matroska reports the nominal
    rate): frames / duration decides; an unknown nominal rate counts as VFR."""
    measured = src["frames"] / src["duration"] if src["duration"] else float(src["avg"])
    nominal = float(src["r"])
    return measured, (not nominal or abs(measured - nominal) > 0.01 * nominal)


def check_source(src: dict, path: Path) -> None:
    if src["frames"] <= 0 or not src["w"] or not src["h"]:
        raise SystemExit(f"Das Video enthält keine Bilder: {path}\n"
                         "Meist ist die Aufnahme leer, läuft noch oder wurde nicht sauber beendet.\n"
                         "Aufnahme beenden, Dateigröße prüfen (mehr als ein paar KB?) und dann erneut versuchen.")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("input", type=Path)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--fps", default=None, help="e.g. 25, 30, 30000/1001 (default: the source's average rate)")
    ap.add_argument("--gop", type=int, default=1)
    ap.add_argument("--crf", type=int, default=18)
    ap.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "ffmpeg")
    args = ap.parse_args(argv)
    ffprobe = shutil.which("ffprobe") or str(Path(args.ffmpeg).with_name("ffprobe" + Path(args.ffmpeg).suffix))
    src = probe(ffprobe, args.input)
    check_source(src, args.input)
    measured, vfr = source_rate(src)
    # the nominal rate: a VFR clip's gaps are filled by repeating the previous frame (ffmpeg `fps`), so every
    # frame number is a fixed time again; without a nominal rate the measured one (rounded) stands in
    fps = Fraction(args.fps) if args.fps else (src["r"] or Fraction(round(measured * 1000), 1000))
    if not fps:
        raise SystemExit(f"Die Bildrate des Videos ist unbekannt: {args.input}\nMit --fps 30 (o.ä.) angeben.")
    height = min(args.height, src["h"]) // 2 * 2
    out = args.out or args.input.with_name(f"{args.input.stem}_ref_{height}p{float(fps):g}_g{args.gop}.mp4")
    print(f"source: {src['w']}x{src['h']} {src['codec']}, avg {float(src['avg']):.3f} fps, "
          f"r {float(src['r']):.3f} fps, measured {measured:.3f} fps{' -> VFR: made CFR at the nominal rate' if vfr else ''}, {src['duration']:.1f} s")
    cmd = [args.ffmpeg, "-hide_banner", "-y", "-i", str(args.input), "-an", "-sn", "-dn",
           "-vf", f"fps={fps},scale=-2:{height}:flags=lanczos",
           "-c:v", "libx264", "-preset", "medium", "-crf", str(args.crf), "-g", str(args.gop),
           "-keyint_min", str(args.gop), "-sc_threshold", "0", "-bf", "0" if args.gop == 1 else "2",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
    print(" ".join(cmd))
    subprocess.run(cmd, check=True)
    size = out.stat().st_size
    mins = max(src["duration"], 1e-6) / 60.0
    print(f"wrote {out} - {size / 1e6:.1f} MB, {size / 1e6 / mins:.1f} MB/min, CFR {float(fps):.3f} fps, GOP {args.gop}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
