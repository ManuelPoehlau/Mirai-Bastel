"""LikenessSession (AD-042 §4.2): the session's likeness cameras and the camera view - pure state.

No GL, no `Application` import (the `LookdevRoom` pattern) and **no interaction session**: the camera view changes
no gesture (LC-D1, like LookDev). Since the Application split, step 4 (2026-12-09): `controllers.likeness_room.
LikenessRoom` runs the cameras and their setters on this session; `Application` keeps `look_through`,
`leave_camera_view` and the other moves of the viewport camera itself (AD-027 §3.4).

- `cameras`, `active` (the camera the SPACE row looks through: the last one created or looked through);
- `view`: while looking through, the camera's index and the saved free view;
- the session view values `overscan`, `photo_opacity`, `photo_shown`, `passepartout`, and (M2, AD-042 §18.2)
  `compare` (the photo behind the model, in front of it, or the wipe) with the wipe line's place `wipe`, and (M4a,
  §19.6) the outline over the photo: `outline`, `outline_style`, `outline_colour`, `outline_width`, `outline_threshold`;
- (M5a, §20) the photo marks' names `mark_names` (the marks themselves are each camera's), `marks_shown`,
  `mark_labels`, and the tool's next name `mark_current` (not saved);
- (M5b, §21) the model points `model_points` (name -> `likeness_points.ModelPoint`, scene-wide: one point per name
  serves every camera), `arrows_shown`, `arrow_scale`, and the tool's click target `mark_target` (not saved);
- `flip_held`: „Umschalten“ - while held the photo is shown alone at full strength (never saved);
- `pending_photo`: the two-step load (the status line is drawn before a long decode, AD-042 §8.1);
- (AD-047 §6) the session's one video reference `video` (`media.video_reference.VideoReference`),
  the camera it belongs to `video_camera`, its two-step load `pending_video`, and the serial of its current frame
  `video_serial`; the caller releases the video before `reset` and before removing its camera; (AD-047 §15) the
  video's navigation range `video_range` for the video lane (`(lo, hi)`, None = the whole video; reset on release);
  (AD-047 §16) `video_wanted`: the video a scene file names, until it is open at its frame - or for good when it is
  missing, so the next save keeps it;
- a serial counter for photos (and video frames).

The cameras belong to the scene (Q-LC-3): a scene replacement empties the session (`reset`), a file brings its own.

`mm_text`, `sensor_short` and `finite`: the lens status text and the finite-number check, shared by `Application`
(the camera view's own status text) and `LikenessRoom` (every other lens, clip and EXIF status text).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from pathlib import Path

from ..likeness import FreeView, LikenessCamera
from ..likeness_marks import MarkName, default_names
from ..likeness_points import ARROW_SCALES, PHOTO, ModelPoint
from ..viewport.lens import OVERSCAN_DEFAULT

NAME_LIMIT = 40
PASSEPARTOUT_DEFAULT = 0.5
#: AD-042 §18.2: where the photo is compared - behind the model (M1), in front of it, or a wipe (photo left of the line)
BEHIND, FRONT, WIPE = "behind", "front", "wipe"
COMPARE_MODES = (BEHIND, FRONT, WIPE)
WIPE_DEFAULT = 0.5  # the wipe line across the gate, 0 = its left edge, 1 = its right edge
#: AD-042 §19.6 (M4a): the outline over the photo - its styles (`viewport.outline.STYLES`), colours, widths, threshold
OUTLINE_STYLES = ("outer", "inner", "mask")
OUTLINE_COLOURS = {"cyan": (0.0, 1.0, 1.0), "magenta": (1.0, 0.0, 1.0), "yellow": (1.0, 1.0, 0.0)}
OUTLINE_WIDTHS = (1, 2)
OUTLINE_THRESHOLD_DEFAULT = 0.02
OUTLINE_THRESHOLD_RANGE = (0.002, 0.2)

_SENSOR_SHORT = {"equiv35": "KB", "full_frame": "Vollformat", "aps_c": "APS-C", "custom": "eigener Sensor"}


def mm_text(value: float) -> str:
    """85 -> "85", 25.734 -> "25,7" (German decimal comma). Shared by `Application` (the camera view's status text)
    and `LikenessRoom` (every other lens status text)."""
    return f"{value:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def sensor_short(lens) -> str:
    return _SENSOR_SHORT.get(lens.sensor, lens.sensor)


def finite(value) -> float:
    if isinstance(value, bool):
        raise ValueError(f"not a number: {value!r}")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"not finite: {value!r}")
    return value


@dataclass
class CameraView:
    index: int
    saved: FreeView


@dataclass(frozen=True)
class WantedVideo:
    """AD-047 §16: a scene file's video - its camera's index, the frame shown and Von/Bis (None = the whole video)."""

    camera: int
    path: Path
    frame: int = 0
    range: tuple[int, int] | None = None


class LikenessSession:
    def __init__(self) -> None:
        self.cameras: list[LikenessCamera] = []
        self.active: int | None = None
        self.view: CameraView | None = None
        self.overscan = OVERSCAN_DEFAULT
        self.photo_opacity = 1.0
        self.photo_shown = True
        self.passepartout = PASSEPARTOUT_DEFAULT
        self.compare = BEHIND
        self.wipe = WIPE_DEFAULT
        self.flip_held = False
        self.outline = False
        self.outline_style = OUTLINE_STYLES[0]
        self.outline_colour = "cyan"
        self.outline_width = OUTLINE_WIDTHS[0]
        self.outline_threshold = OUTLINE_THRESHOLD_DEFAULT
        self.mark_names: list[MarkName] = default_names()
        self.marks_shown = True
        self.mark_labels = True
        self.mark_current: str | None = self.mark_names[0].name
        self.model_points: dict[str, ModelPoint] = {}  # AD-042 §21.3
        self.arrows_shown = True
        self.arrow_scale = ARROW_SCALES[0]
        self.mark_target = PHOTO
        self.pending_photo: tuple[int, Path] | None = None
        self.pending_frames = 0  # ticks left before the pending photo decodes
        self.video = None  # AD-047 §6: the VideoReference (session only), None = none
        self.video_camera: int | None = None
        self.pending_video: tuple[int, Path] | None = None
        self.pending_video_frames = 0
        self.video_serial = 0
        self.video_range: tuple[int, int] | None = None  # AD-047 §15: the lane's Von–Bis (navigation only), None = all
        self.video_wanted: WantedVideo | None = None  # AD-047 §16
        self._serial = 0

    def reset(self) -> None:
        """A scene replacement (Q-LC-3: the cameras belong to the scene): no camera, the view values at their defaults;
        the serial counter keeps counting (a viewport never sees a serial twice). The caller left the camera view."""
        serial = self._serial
        self.__init__()
        self._serial = serial

    @property
    def viewing(self) -> LikenessCamera | None:
        """The camera looked through, None = the free view."""
        return None if self.view is None else self.cameras[self.view.index]

    def video_on(self, index: int | None) -> bool:
        """AD-047 §6: camera `index` has the session's video (loaded or loading) - it replaces that camera's photo."""
        return index is not None and ((self.video is not None and self.video_camera == index)
                                      or (self.pending_video is not None and self.pending_video[0] == index))

    def picture_size(self, index: int) -> tuple[int, int] | None:
        """The size of what camera `index`'s backdrop shows - its video's once known, else its photo's (None without
        either): the frame aspect follows it (`lens.frame_aspect`)."""
        if self.video is not None and self.video_camera == index and all(self.video.size):
            return tuple(self.video.size)
        photo = self.cameras[index].photo
        return None if photo is None else photo.size

    @property
    def active_camera(self) -> LikenessCamera | None:
        return None if self.active is None else self.cameras[self.active]

    @property
    def marks_index(self) -> int | None:
        """AD-042 §20.4: the camera whose marks the panel lists - the one looked through, else the active one."""
        return self.view.index if self.view is not None else self.active

    def next_serial(self) -> int:
        self._serial += 1
        return self._serial

    def next_name(self) -> str:
        """„Kamera n“ with the lowest unused n."""
        used = {cam.name for cam in self.cameras}
        n = 1
        while f"Kamera {n}" in used:
            n += 1
        return f"Kamera {n}"

    def add(self, camera: LikenessCamera) -> int:
        self.cameras.append(camera)
        self.active = len(self.cameras) - 1
        return self.active

    def remove(self, index: int) -> LikenessCamera:
        """Drop a camera (the caller has left its camera view); the indices after it shift down."""
        camera = self.cameras.pop(index)
        if self.view is not None and self.view.index > index:
            self.view.index -= 1
        if self.pending_photo is not None:
            pending = self.pending_photo[0]
            self.pending_photo = None if pending == index else (
                (pending - 1, self.pending_photo[1]) if pending > index else self.pending_photo)
        if self.pending_video is not None:
            pending = self.pending_video[0]
            self.pending_video = None if pending == index else (
                (pending - 1, self.pending_video[1]) if pending > index else self.pending_video)
        wanted = self.video_wanted
        if wanted is not None and wanted.camera >= index:
            self.video_wanted = None if wanted.camera == index else replace(wanted, camera=wanted.camera - 1)
        if self.video_camera is not None and self.video_camera > index:
            self.video_camera -= 1
        if self.active is not None:
            if self.active == index:
                self.active = (min(index, len(self.cameras) - 1)) if self.cameras else None
            elif self.active > index:
                self.active -= 1
        return camera
