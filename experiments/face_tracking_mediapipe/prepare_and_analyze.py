"""One step for the launcher ``start/Video analysieren.bat``: a video becomes the working copy Mirai loads
(``prepare_reference.py``: CFR, 720 lines, 30 fps, all-intra) and that working copy is analysed (``analyze_video.py``,
CSV + ``.facemesh.npz``). Analysing the working copy itself keeps the face mesh on the same frames Mirai shows
(AD-050 §11).

    python prepare_and_analyze.py                    # newest session.mkv of the Darts tool
    python prepare_and_analyze.py C:/ref/clip.mp4    # any video (drag & drop onto the .bat)
    python prepare_and_analyze.py clip.mp4 --calib none --no-mesh   # further options go to analyze_video.py

Run with this experiment's venv (``.venv-mp``): ``prepare_reference.py`` is stdlib only and runs in-process.
Outputs: ``<video>_ref.mp4`` beside the video (made again unless its ``.source`` stamp names this exact video; a video that
already is a ``*_ref.mp4`` is analysed as it is) and ``recordings/<video name>.csv`` / ``.facemesh.npz``, named after
the original video, so ``track_to_keys.py``'s default ``recordings/session.csv`` still finds a Darts session.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from typing import Optional

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
PREPARE_DIR = os.path.join(REPO, "experiments", "video_reference_spike")
# where Manu's ffmpeg lives when it is not on PATH (experiments/video_reference_spike/README.md step 3)
FFMPEG_FALLBACK = r"C:\ffmpeg\bin\ffmpeg.exe"
REF_SUFFIX = "_ref"
REF_HEIGHT = 720
REF_FPS = "30"


def find_ffmpeg() -> Optional[str]:
    return os.environ.get("FFMPEG") or shutil.which("ffmpeg") or (
        FFMPEG_FALLBACK if os.path.isfile(FFMPEG_FALLBACK) else None)


def working_copy_path(video: str) -> str:
    stem, _ = os.path.splitext(video)
    return stem + REF_SUFFIX + ".mp4"


def is_working_copy(video: str) -> bool:
    stem, ext = os.path.splitext(os.path.basename(video))
    return ext.lower() == ".mp4" and stem.endswith(REF_SUFFIX)


def source_stamp(video: str) -> str:
    st = os.stat(video)
    return f"{os.path.basename(video)} {st.st_size} {st.st_mtime_ns}"


def stamp_path(copy: str) -> str:
    return copy + ".source"


def needs_copy(video: str, copy: str) -> bool:
    """The copy is reused only when its stamp names exactly this video (name, size, modification time). Comparing
    modification times alone failed: a newer session.mkv copied over an older one by hand keeps the recording's
    modification time on Windows, so the old copy looked current and the old video was analysed (Manu 2026-12-19)."""
    if not os.path.isfile(copy) or not os.path.isfile(stamp_path(copy)):
        return True
    with open(stamp_path(copy), encoding="utf-8") as f:
        return f.read().strip() != source_stamp(video)


def analysis_base(video: str) -> str:
    """recordings/<name of the original video>: ``clip_ref.mp4`` and ``clip.mp4`` give the same ``recordings/clip``."""
    stem = os.path.splitext(os.path.basename(video))[0]
    if is_working_copy(video):
        stem = stem[: -len(REF_SUFFIX)]
    return os.path.join(HERE, "recordings", stem)


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("video", nargs="?", default=None, help="video file (default: the newest Darts session.mkv)")
    ap.add_argument("--keep-size", action="store_true", help="no working copy: analyse the video itself")
    a, rest = ap.parse_known_args(argv)

    sys.path.insert(0, HERE)
    import analyze_video  # needs OpenCV: only in .venv-mp

    video = a.video or analyze_video.newest_session()
    if a.video is None and video is not None:
        print(f"== Neueste Darts-Session: {video}")
    if video is None:
        raise SystemExit(f"Kein Video angegeben und keine session.mkv in {analyze_video.SESSIONS_DIR}.\n"
                         "Video auf 'Video analysieren.bat' ziehen.")
    video = os.path.abspath(video)
    if not os.path.isfile(video):
        raise SystemExit(f"Video nicht gefunden: {video}")

    target = video
    if not a.keep_size and not is_working_copy(video):
        copy = working_copy_path(video)
        if needs_copy(video, copy):
            ffmpeg = find_ffmpeg()
            if ffmpeg is None:
                raise SystemExit("ffmpeg nicht gefunden (weder im PATH noch unter " + FFMPEG_FALLBACK + ").\n"
                                 "Entweder ffmpeg dorthin entpacken, oder in start\\lokal.cmd setzen:\n"
                                 "  set \"FFMPEG=C:\\pfad\\zu\\ffmpeg.exe\"")
            print(f"== 1/2 Arbeitskopie: {copy}")
            sys.path.insert(0, PREPARE_DIR)
            import prepare_reference
            prepare_reference.main([video, "--out", copy, "--height", str(REF_HEIGHT), "--fps", REF_FPS,
                                    "--ffmpeg", ffmpeg])
            with open(stamp_path(copy), "w", encoding="utf-8") as f:
                f.write(source_stamp(video))
        else:
            print(f"== 1/2 Arbeitskopie gibt es schon (passt zu diesem Video): {copy}")
        target = copy

    base = analysis_base(video)
    print(f"== 2/2 Analyse: {target}")
    rc = analyze_video.main([target, "--out", base] + rest)
    print()
    print("Fertig. In Mirai (Kamera-Panel):")
    print(f"  Video laden ...      {target}")
    if "--no-mesh" not in rest:
        print(f"  Face Mesh laden ...  {base}.facemesh.npz")
    print(f"  Spur fuer Keys:      {base}.csv")
    return rc or 0


if __name__ == "__main__":
    sys.exit(main())
