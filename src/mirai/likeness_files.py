"""Likeness cameras in the scene file (Manu 2026-11-27: Q-LC-3, LC-D2 „C jetzt, A später“, LC-D9 „Kopie in
<Szene>_photos/“; AD-042 §17.7).

The cameras ride in the view section (`view.likeness`, `mirai.view_state`): no Core field, no format version. A file
without the section has no cameras; every scene replacement empties the session first. An older build reads the file
and drops the section when it saves (the `view.lookdev` rule). No Undo (view state). Later (M3, LC-D2 A) they become
camera objects in the Core; this section is then read once more and converted.

Photos (LC-D9): on save the photo's source file is copied byte for byte into `<scene stem>_photos/` beside the scene
under its content name (`texture_files.copy_into`; never overwrites, never deletes) - a folder `.gitignore` excludes
(`scenes/**/*_photos/`), so photos of real people never reach the public repository. The file stores the copy
scene-relative plus the quarter turns („90° drehen“); the source is read again on load (and capped). A source that is
gone by the time of the save is written from memory as a PNG (the capped, turned pixels; 0 turns). A photo missing on
load keeps its path (`LikenessCamera.photo_missing`) and is written again on the next save.

M2 (AD-042 §18) adds keys, no format bump (an M1 reader ignores them, an M1 file reads with the defaults): per camera
`photo_fit` (rotation, offset, crop scale, mirror), per photo `oriented` (the EXIF orientation is applied before the
turns; absent = an M1 file, read unoriented so its turns stay right), and the session's `compare` and `wipe`. M4a
(§19.6) adds the outline's view values (absent or unknown = the defaults). M5a (§20.6) adds per camera `marks` (name,
u, v on the photo as shown) and the session's `mark_names` (name, anchor), `marks_shown`, `mark_labels` (absent = no
marks, the suggestion list, shown with names). Still no format bump: Manu 2026-12-09, audit E2 = A „wie die Kameras“.
M5b (§21.8) adds the session's `model_points` (name, object = its position in the file's `objects` list, corners =
[[vertex id, weight], ...], rest, tracked), `arrows_shown` and `arrow_scale` (absent = none, shown, ×1).

pyglet-free except through `paint.library.read_image_rgba` (pyglet only for a non-PNG file).
"""

from __future__ import annotations

import dataclasses
import math
from pathlib import Path
from typing import Any

import numpy as np

from . import exif, likeness_marks, likeness_points, texture_files
from .likeness import LikenessCamera, LikenessPhoto
from .controllers import likeness as likeness_ctl
from .controllers.likeness import BEHIND, COMPARE_MODES, WIPE_DEFAULT
from .viewport import lens as lens_math
from .viewport import photo_fit
from .viewport.photo_fit import PhotoFit

SECTION = "likeness"
FORMAT = 1
PHOTO_MAX_PX = 4096  # the photo's longer side after the cap (an integer box factor, AD-042 E4)
PHOTO_MIN_PX = 16
NAME_LIMIT = 40
CLIP_RANGE = (0.001, 100_000.0)
SENSOR_SIDE_MM = (1.0, 100.0)


def photo_dir(scene_path: str | Path) -> Path:
    """`<scene stem>_photos/` beside the scene file (git-ignored, LC-D9)."""
    scene = Path(scene_path)
    return scene.parent / f"{texture_files.scene_stem(scene)}_photos"


def read_photo(path: str | Path, turns: int, serial: int, orient: bool = True) -> LikenessPhoto:
    """Read, orient (EXIF, AD-042 §18.4), cap and turn a photo file. `orient=False` keeps the stored pixel order (a
    file saved by M1, whose quarter turns were set on the unoriented pixels). `OSError` / `ValueError` (and pyglet's
    decoder errors) when it cannot."""
    from .paint.library import read_image_rgba, reduce_rgba

    path = Path(path)
    rgba = read_image_rgba(path)
    if rgba.ndim != 3 or rgba.shape[2] != 4:
        raise ValueError("kein RGBA-Bild")
    info = exif.read_exif(path)
    if orient:
        rgba = exif.apply_orientation(rgba, info.orientation)
    source = (int(rgba.shape[1]), int(rgba.shape[0]))
    if min(source) < PHOTO_MIN_PX:
        raise ValueError(f"kleiner als {PHOTO_MIN_PX} px")
    rgba = np.ascontiguousarray(reduce_rgba(rgba, PHOTO_MAX_PX), dtype=np.uint8)
    turns %= 4
    if turns:
        rgba = np.ascontiguousarray(np.rot90(rgba, k=-turns))
        if turns % 2:
            source = (source[1], source[0])
    return LikenessPhoto(path=path, rgba=rgba, source_size=source, serial=serial, turns=turns, exif=info,
                         oriented=bool(orient))


# -- save --------------------------------------------------------------------------------------------------------

def prepare_save(session, scene_path: Path, object_order=()) -> tuple[dict, dict[int, Path]]:
    """The file section for `session` and {camera index: the photo's copy}. The copies are written here (before the
    scene file; `OSError` = the caller writes nothing). The caller points each photo at its copy after the file is
    written. `object_order`: the ObjectIds in the order the file lists the objects (a model point stores its object's
    position there, AD-042 §21.8); a point on an object not in it is not written."""
    directory = photo_dir(scene_path)
    scene_dir = Path(scene_path).parent
    copies: dict[int, Path] = {}
    cameras = []
    for index, cam in enumerate(session.cameras):
        photo = None
        if cam.photo is not None:
            source = cam.photo.path
            turns = cam.photo.turns
            if texture_files.inside(source, directory) and source.is_file():
                copy = source
            elif source.is_file():
                copy = texture_files.copy_into(source, directory)
            else:  # the source is gone: the pixels in memory (capped, already turned)
                from .iris_import import encode_png

                data = encode_png(cam.photo.rgba)
                copy = texture_files.store(data, directory, texture_files.hashed_name(source.stem, data, ".png"))
                turns = 0
            copies[index] = copy
            photo = {"file": texture_files.to_file(str(copy), scene_dir), "turns": turns,
                     "oriented": bool(cam.photo.oriented)}  # a PNG from memory has no EXIF: either is right
        elif cam.photo_missing is not None:
            missing, turns = cam.photo_missing
            photo = {"file": texture_files.to_file(missing, scene_dir), "turns": turns,
                     "oriented": bool(cam.photo_missing_oriented)}
        lens = cam.lens
        cameras.append({
            "name": cam.name,
            "target": list(cam.target), "distance": cam.distance, "yaw": cam.yaw, "pitch": cam.pitch,
            "lens": {"focal_mm": lens.focal_mm, "sensor": lens.sensor, "sensor_w_mm": lens.sensor_w_mm,
                     "sensor_h_mm": lens.sensor_h_mm, "fit": lens.fit},
            "clip_near": cam.clip_near, "clip_far": cam.clip_far, "fixed": bool(cam.fixed),
            "photo": photo, "photo_fit": dataclasses.asdict(cam.photo_fit),
            # AD-042 §20.6 (M5a)
            "marks": [{"name": name, "u": u, "v": v} for name, (u, v) in cam.marks.items()],
        })
    section = {"format": FORMAT, "cameras": cameras, "active": session.active, "overscan": session.overscan,
               "photo_opacity": session.photo_opacity, "photo_shown": bool(session.photo_shown),
               "compare": session.compare, "wipe": session.wipe,
               # AD-042 §19.6 (M4a)
               "outline": bool(session.outline), "outline_style": session.outline_style,
               "outline_colour": session.outline_colour, "outline_width": session.outline_width,
               "outline_threshold": session.outline_threshold,
               # AD-042 §20.6 (M5a)
               "mark_names": [{"name": n.name, "anchor": bool(n.anchor)} for n in session.mark_names],
               "marks_shown": bool(session.marks_shown), "mark_labels": bool(session.mark_labels),
               # AD-042 §21.8 (M5b)
               "model_points": _model_points_out(session.model_points, object_order),
               "arrows_shown": bool(session.arrows_shown), "arrow_scale": int(session.arrow_scale)}
    return section, copies


def _model_points_out(points: dict, object_order) -> list[dict]:
    position = {oid: i for i, oid in enumerate(object_order)}
    out = []
    for name, point in points.items():
        if point.object_id not in position:
            continue
        out.append({"name": name, "object": position[point.object_id],
                    "corners": [[int(vid), float(w)] for vid, w in point.corners],
                    "rest": [float(c) for c in point.rest], "tracked": bool(point.tracked)})
    return out


# -- load --------------------------------------------------------------------------------------------------------

def _number(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"not a number: {value!r}")
    return float(value)


def _lens(raw: dict) -> lens_math.Lens:
    sensor = raw["sensor"]
    if sensor not in lens_math.SENSOR_KEYS:
        raise ValueError(f"unknown sensor {sensor!r}")
    if raw["fit"] not in lens_math.FITS:
        raise ValueError(f"unknown fit {raw['fit']!r}")
    lo, hi = lens_math.FOCAL_RANGE_MM
    side = lambda v: max(SENSOR_SIDE_MM[0], min(SENSOR_SIDE_MM[1], _number(v)))  # noqa: E731
    return lens_math.Lens(focal_mm=max(lo, min(hi, _number(raw["focal_mm"]))), sensor=sensor,
                          sensor_w_mm=side(raw["sensor_w_mm"]), sensor_h_mm=side(raw["sensor_h_mm"]), fit=raw["fit"])


def _photo_fit(raw: Any) -> PhotoFit:
    """A camera's `photo_fit` (absent in M1 files: the identity), clamped to the ranges."""
    if raw is None:
        return PhotoFit()
    if not isinstance(raw, dict):
        raise ValueError("photo_fit must be an object")
    fit = PhotoFit(rotation_deg=_number(raw.get("rotation_deg", 0.0)), offset_x=_number(raw.get("offset_x", 0.0)),
                   offset_y=_number(raw.get("offset_y", 0.0)), cropped=bool(raw.get("cropped", False)),
                   scale=_number(raw.get("scale", 1.0)), mirror=bool(raw.get("mirror", False)))
    return photo_fit.clamped(fit)


def parse(raw: Any, scene_dir: Path) -> tuple[list[tuple[LikenessCamera, tuple[str, int, bool] | None]], dict]:
    """The section as [(camera without photo, (absolute photo path, turns, oriented) or None)] and the session values.
    Raises
    `ValueError` / `TypeError` / `KeyError` on a broken section (the caller then keeps no camera)."""
    if not isinstance(raw, dict) or not isinstance(raw.get("cameras"), list):
        raise ValueError("likeness section needs a camera list")
    out = []
    for item in raw["cameras"]:
        name = str(item["name"]).strip()[:NAME_LIMIT] or "Kamera"
        target = item["target"]
        if not isinstance(target, (list, tuple)) or len(target) != 3:
            raise ValueError("camera target needs three numbers")
        distance = _number(item["distance"])
        if distance <= 0.0:
            raise ValueError("camera distance must be > 0")
        near, far = _number(item["clip_near"]), _number(item["clip_far"])
        if not CLIP_RANGE[0] <= near < far <= CLIP_RANGE[1]:
            raise ValueError("camera clip out of range")
        cam = LikenessCamera(name=name, target=tuple(_number(c) for c in target), distance=distance,
                             yaw=_number(item["yaw"]), pitch=_number(item["pitch"]), lens=_lens(item["lens"]),
                             clip_near=near, clip_far=far, fixed=bool(item.get("fixed", False)),
                             photo_fit=_photo_fit(item.get("photo_fit")),
                             marks=_marks(item.get("marks")))
        photo = item.get("photo")
        wanted = None
        if photo is not None:
            turns = int(_number(photo.get("turns", 0))) % 4
            # M1 files have no flag: their turns were set on the unoriented pixels (AD-042 §18.4)
            wanted = (texture_files.resolve(str(photo["file"]), scene_dir), turns, bool(photo.get("oriented", False)))
        out.append((cam, wanted))
    lo, hi = lens_math.OVERSCAN_RANGE
    values = {
        "active": raw.get("active"),
        "overscan": max(lo, min(hi, _number(raw.get("overscan", lens_math.OVERSCAN_DEFAULT)))),
        "photo_opacity": max(0.0, min(1.0, _number(raw.get("photo_opacity", 1.0)))),
        "photo_shown": bool(raw.get("photo_shown", True)),
        "compare": raw.get("compare", BEHIND) if raw.get("compare", BEHIND) in COMPARE_MODES else BEHIND,
        "wipe": max(0.0, min(1.0, _number(raw.get("wipe", WIPE_DEFAULT)))),
        **_outline_values(raw),
        **_mark_values(raw, [cam for cam, _wanted in out]),
    }
    active = values["active"]
    if isinstance(active, bool) or not isinstance(active, int) or not 0 <= active < len(out):
        values["active"] = (len(out) - 1) if out else None
    return out, values


def _outline_values(raw: dict) -> dict:
    """AD-042 §19.6: the outline's view values; absent (a file before M4a) or unknown = the defaults."""
    ctl = likeness_ctl
    style = raw.get("outline_style")
    colour = raw.get("outline_colour")
    width = raw.get("outline_width")
    lo, hi = ctl.OUTLINE_THRESHOLD_RANGE
    return {
        "outline": bool(raw.get("outline", False)),
        "outline_style": style if style in ctl.OUTLINE_STYLES else ctl.OUTLINE_STYLES[0],
        "outline_colour": colour if colour in ctl.OUTLINE_COLOURS else "cyan",
        "outline_width": width if not isinstance(width, bool) and width in ctl.OUTLINE_WIDTHS else ctl.OUTLINE_WIDTHS[0],
        "outline_threshold": max(lo, min(hi, _number(raw.get("outline_threshold", ctl.OUTLINE_THRESHOLD_DEFAULT)))),
    }


def _marks(raw: Any) -> dict[str, tuple[float, float]]:
    """A camera's photo marks (AD-042 §20.6; absent before M5a = none). A broken entry is skipped, not the camera:
    one bad mark must not cost the cameras."""
    if raw is None:
        return {}
    if not isinstance(raw, list):
        raise ValueError("marks must be a list")
    marks: dict[str, tuple[float, float]] = {}
    for item in raw:
        try:
            name = likeness_marks.clean_name(item["name"])
            if not name or len(name) > likeness_marks.NAME_LIMIT:
                continue
            marks[name] = likeness_marks.valid_uv(_number(item["u"]), _number(item["v"]))
        except (KeyError, TypeError, ValueError):
            continue
    return marks


def _mark_values(raw: dict, cameras: list[LikenessCamera]) -> dict:
    """AD-042 §20.6: the names (absent = the suggestion list), a name a mark uses but the list lacks is appended (so
    no mark is ever nameless), and the two view flags."""
    names: list[likeness_marks.MarkName] = []
    listed = raw.get("mark_names")
    if isinstance(listed, list):
        for item in listed:
            try:
                name = likeness_marks.clean_name(item["name"])
            except (KeyError, TypeError):
                continue
            if likeness_marks.name_problem(name, names) is None:
                names.append(likeness_marks.MarkName(name, bool(item.get("anchor", False))))
    else:
        names = likeness_marks.default_names()
    known = {n.name for n in names}
    for cam in cameras:
        for name in cam.marks:
            if name not in known:
                names.append(likeness_marks.MarkName(name))
                known.add(name)
    points = _model_points_in(raw.get("model_points"))
    for name, *_rest in points:
        if name not in known:
            names.append(likeness_marks.MarkName(name))
            known.add(name)
    lo, hi = likeness_points.ARROW_SCALES
    try:
        scale = int(max(lo, min(hi, round(_number(raw.get("arrow_scale", lo))))))
    except ValueError:
        scale = lo
    return {"mark_names": names, "marks_shown": bool(raw.get("marks_shown", True)),
            "mark_labels": bool(raw.get("mark_labels", True)),
            "model_points": points, "arrows_shown": bool(raw.get("arrows_shown", True)), "arrow_scale": scale}


def _model_points_in(raw: Any) -> list[tuple[str, int, tuple, tuple, bool]]:
    """AD-042 §21.8: [(name, object index, ((vertex id, weight), ...), rest, tracked)]; absent (before M5b) = none.
    A broken entry is skipped; the caller maps the object index to the loaded object."""
    if not isinstance(raw, list):
        return []
    out, seen = [], set()
    for item in raw:
        try:
            name = likeness_marks.clean_name(item["name"])
            if not name or len(name) > likeness_marks.NAME_LIMIT or name in seen:
                continue
            index = item["object"]
            if isinstance(index, bool) or not isinstance(index, int) or index < 0:
                continue
            corners = []
            for vid, w in item["corners"]:
                if isinstance(vid, bool) or not isinstance(vid, int) or vid < 0:
                    raise ValueError("vertex id")
                corners.append((vid, _number(w)))
            if not 1 <= len(corners) <= 3:
                continue
            rest = tuple(_number(c) for c in item["rest"])
            if len(rest) != 3:
                continue
        except (KeyError, TypeError, ValueError):
            continue
        seen.add(name)
        out.append((name, index, tuple(corners), rest, bool(item.get("tracked", False))))
    return out


def pointed_at(photo: LikenessPhoto, copy: Path) -> LikenessPhoto:
    """The photo read from its copy from now on (the same pixels)."""
    return dataclasses.replace(photo, path=Path(copy))
