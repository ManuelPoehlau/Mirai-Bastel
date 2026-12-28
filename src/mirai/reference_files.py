"""The working references in the scene file (Manu 2026-12-27: „ich muss immer alles neu aufbauen nach einem App
Neustart. Video laden, Face Dateien ect. Muss sich in der Datei speichern können“; AD-047 §16).

`view.references` names what was loaded beside the scene, never its content: the video (file, camera, frame, Von/Bis,
whether its camera was looked through), the face mesh (file, shown, presentation) and the performer room (ROM take,
profile, picks, options, open). An optional part of the view section: no Core field, no format version, no Undo; an
older build drops it when it saves. `Application` gathers and restores the parts.

**Linked, not copied** (unlike the likeness photos): a take's video is large, and videos, meshes and profiles show a real
person while scenes are committed to a public repository. A file inside the repository folder (or beside the scene) is
stored relative to the scene, any other one absolute. A file that is gone is one line in the load status; its entry is
kept and written again on the next save, so a disconnected drive costs nothing.

Pure: paths only, no GL, no `Application`.
"""

from __future__ import annotations

import os
from pathlib import Path, PurePath
from typing import Any

from . import texture_files

SECTION = "references"
FORMAT = 1
REPO_ROOT = Path(__file__).resolve().parents[2]


def _within(path: str, folder: str) -> bool:
    try:
        return os.path.commonpath([os.path.normcase(path), os.path.normcase(folder)]) == os.path.normcase(folder)
    except ValueError:  # another drive
        return False


def path_out(path: str | Path, scene_dir: str | Path) -> str:
    """The string the scene file stores for an in-memory path (module docstring)."""
    path = str(path)
    if texture_files.is_absolute(path) and not os.path.isabs(path):
        return path  # a Windows path on another system: never rewritten here
    full, base, root = os.path.abspath(path), os.path.abspath(scene_dir), str(REPO_ROOT)
    if _within(full, base) or (_within(full, root) and _within(base, root)):
        return PurePath(os.path.relpath(full, base)).as_posix()
    return full


def path_in(raw: Any, scene_dir: str | Path) -> Path:
    """The absolute path of a stored string. `ValueError` for anything else."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(f"not a file name: {raw!r}")
    return Path(texture_files.resolve(raw, scene_dir))


def whole_number(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"not a whole number: {value!r}")
    return value
