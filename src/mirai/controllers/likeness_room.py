"""LikenessRoom (AD-042): the session's likeness cameras - new/rename/delete, the lens, clip, fixed flag, the photo
(load, decode tick, turn, remove, fit) and the EXIF suggestion, the session view values (overscan, photo opacity,
compare mode, wipe, the outline of AD-042 §19), the dolly zoom, the photo marks of AD-042 §20 (their data and
setters; the tool that places them is `likeness_marks_tool`, a tool session the camera view may run) and the model points
with their residual arrows of AD-042 §21 (placed by the same tool with the click target „Modell“; re-snapped by the tick
when geometry under them is deleted), and (AD-047) the session's video reference: load, play / pause, ±1, timeline,
the lane's navigation range (§15), remove. Pure state and behaviour on `LikenessSession` (`controllers.likeness`), no GL and no interaction session (LC-D1,
like LookDev) - the same split as `LookdevRoom` and `EyeRoom`. The one exception is the video's backend: the room
creates (`video_step`), ticks (`video_tick`) and releases it, and `Application` calls those three from its tick / scene
paths with the GL context current; the backend owns its GL objects.

Entering, leaving and switching the camera view (`look_through`, `leave_camera_view`, `toggle_camera_view`), the
navigation hooks around it (`_camera_view_route`, `_leave_at_camera`, `_camera_view_follow`), re-applying the lens to
the viewport camera (`_apply_likeness_lens`) and pushing the backdrop (`_push_backdrop`) stay in `Application`: all
of them move the viewport camera itself, or read other rooms for the refusal, which AD-027 §3.4 keeps centralized
(`frame_lookdev` / `frame_eye` are the same kind of exception for their rooms). A room setter that changes the camera
looked through calls back through `AppServices.likeness_changed` / `push_likeness_backdrop` / `leave_likeness_view`
(like `EyeRoom.set_gaze`'s `manual_gaze_edit`); `Application` keeps the `LikenessSession` itself, read directly by the
camera-view code (SOURCE_ARCHITECTURE §2, Application split, step 4, 2026-12-09): `self._likeness_room.session`.

Renamed, the room-name prefix dropped as in `EyeRoom` (`set_eye_display` -> `set_display`): `new_likeness_camera` ->
`new_camera`, `set_active_likeness_camera` -> `set_active`, `rename_likeness_camera` -> `rename`,
`delete_likeness_camera` -> `delete`, `set_likeness_lens` -> `set_lens`, `set_likeness_clip` -> `set_clip`,
`set_likeness_fixed` -> `set_fixed`, `load_likeness_photo` -> `load_photo`, `_likeness_photo_step` -> `photo_step`,
`turn_likeness_photo` -> `turn_photo`, `remove_likeness_photo` -> `remove_photo`, `set_likeness_view` -> `set_view`,
`set_likeness_flip` -> `set_flip`, `set_likeness_photo_fit` -> `set_photo_fit`, `reset_likeness_photo_fit` ->
`reset_photo_fit`, `likeness_exif_suggestion` -> `exif_suggestion`, `adopt_likeness_exif` -> `adopt_exif`,
`dolly_zoom_likeness` -> `dolly_zoom`, `_load_likeness_section` -> `load_section`. `Application` keeps the thin
public `*_likeness*` entries.
"""

from __future__ import annotations

import dataclasses
import time
from pathlib import Path

from core import VertexId

from .. import likeness_marks as marks_math
from .. import likeness_points as points_math
from ..likeness_files import CLIP_RANGE, SENSOR_SIDE_MM
from ..viewport import lens as lens_math
from ..viewport import photo_fit as fit_math
from ..viewport.picking import face_hit
from .likeness import (
    COMPARE_MODES, NAME_LIMIT, OUTLINE_COLOURS, OUTLINE_STYLES, OUTLINE_THRESHOLD_RANGE, OUTLINE_WIDTHS, LikenessSession,
    WantedVideo, finite, mm_text, sensor_short,
)
from .services import AppServices

#: the photo decodes after the frames that show "Foto wird geladen …" (AD-042 §8.1)
PHOTO_FRAMES = 2
#: AD-047 §8: the video's backend is created after the frames that show "Video wird geladen …"
VIDEO_FRAMES = 2


def _default_backend():
    from ..media.libmpv import MpvVideo

    return MpvVideo()


def _default_availability() -> tuple[bool, str]:
    from ..media.libmpv import availability

    return availability()


class LikenessRoom:
    def __init__(self, services: AppServices) -> None:
        self.services = services
        self.session = LikenessSession()
        # AD-047 §3, §4: the video's backend (created with the GL context current, in the tick) and whether libmpv is
        # there; both replaceable (the tests inject a fake backend)
        self.video_backend = _default_backend
        self.video_availability = _default_availability
        self._video_known = True  # the loaded video's size and rate were announced (status line, the gate's aspect)

    def _index(self, index, what: str) -> int | None:
        cams = self.session.cameras
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(cams):
            self.services.status(f"{what}: keine Kamera {index!r}")
            return None
        return index

    def _shift(self) -> tuple[float, float, float]:
        """The morph editing view's camera translation (AD-042 §5.6), zero without one."""
        shift = self.services.morph_view_shift
        return (0.0, 0.0, 0.0) if shift is None else tuple(shift[1])

    # -- the cameras (new / active / rename / delete) -------------------------------------------------------------

    def new_camera(self) -> bool:
        """„Neu aus Ansicht“ (AD-042 §4.4): a camera where the view is now, with the focal length that gives today's
        FOV (looking through then changes nothing but the gate). Not entered; it becomes the active camera."""
        from ..likeness import LikenessCamera, default_clip

        session = self.session
        camera = self.services.camera
        shift = self._shift()
        lens = lens_math.Lens()
        a = lens_math.frame_aspect(lens, None)  # no photo yet: the sensor's 3 : 2
        width, height = self.services.viewport_size
        focal = lens_math.focal_from_fov(camera.fov_degrees, lens, a, width / height, session.overscan)
        lo, hi = lens_math.FOCAL_RANGE_MM
        lens = dataclasses.replace(lens, focal_mm=max(lo, min(hi, focal)))
        near, far = default_clip(camera.distance)
        name = session.next_name()
        session.add(LikenessCamera(
            name=name, target=tuple(camera.target[i] - shift[i] for i in range(3)), distance=camera.distance,
            yaw=camera.yaw, pitch=camera.pitch, lens=lens, clip_near=near, clip_far=far))
        suffix = " (perspektivisch)" if camera.ortho else ""
        self.services.status(f"{name} aus der Ansicht{suffix} · {mm_text(lens.focal_mm)} mm {sensor_short(lens)}")
        return True

    def set_active(self, index: int) -> bool:
        """The camera the panel's lens and photo rows edit and the SPACE row looks through."""
        if self._index(index, "Kamera") is None:
            return False
        self.session.active = index
        return True

    def rename(self, index: int, name: str) -> bool:
        if self._index(index, "Umbenennen") is None:
            return False
        name = (name or "").strip()
        if not name:
            self.services.status("Umbenennen: der Name ist leer")
            return False
        if len(name) > NAME_LIMIT:
            self.services.status(f"Umbenennen: höchstens {NAME_LIMIT} Zeichen")
            return False
        self.session.cameras[index].name = name
        self.services.status(f"Kamera heißt jetzt ›{name}‹")
        return True

    def delete(self, index: int) -> bool:
        """Delete a camera; its camera view is left first."""
        if self._index(index, "Löschen") is None:
            return False
        session = self.session
        if session.view is not None and session.view.index == index:
            self.services.leave_likeness_view()
        if session.video_on(index):  # AD-047 §6: the video goes with its camera
            self.release_video(status=False)
        cam = session.remove(index)
        self.services.status(f"›{cam.name}‹ gelöscht")
        return True

    # -- the lens, the clip and „Kamera fixieren“ -----------------------------------------------------------------

    def set_lens(self, index: int, **changes) -> bool:
        """`focal_mm`, `sensor` (a preset's width, height and fit), `sensor_w_mm`, `sensor_h_mm` (custom), `fit`;
        clamped to the ranges. True = changed."""
        if self._index(index, "Objektiv") is None:
            return False
        unknown = set(changes) - {"focal_mm", "sensor", "sensor_w_mm", "sensor_h_mm", "fit"}
        if unknown:
            raise TypeError(f"unknown lens fields {sorted(unknown)}")
        cam = self.session.cameras[index]
        lens = cam.lens
        try:
            if "sensor" in changes:
                lens = lens_math.with_sensor(lens, changes["sensor"])
            for side in ("sensor_w_mm", "sensor_h_mm"):
                if side in changes:
                    value = finite(changes[side])
                    lens = dataclasses.replace(lens, **{side: max(SENSOR_SIDE_MM[0], min(SENSOR_SIDE_MM[1], value))},
                                               sensor=lens_math.CUSTOM)
            if "fit" in changes:
                if changes["fit"] not in lens_math.FITS:
                    raise ValueError(f"unknown fit {changes['fit']!r}")
                lens = dataclasses.replace(lens, fit=changes["fit"])
            if "focal_mm" in changes:
                lo, hi = lens_math.FOCAL_RANGE_MM
                lens = dataclasses.replace(lens, focal_mm=max(lo, min(hi, finite(changes["focal_mm"]))))
        except ValueError as exc:
            self.services.status(f"Objektiv: {exc}")
            return False
        if lens == cam.lens:
            return False
        cam.lens = lens
        self.services.likeness_changed(index)
        return True

    def set_clip(self, index: int, near: float | None = None, far: float | None = None) -> bool:
        """The camera's clip (`0.001 <= near < far <= 100 000`), refused otherwise."""
        if self._index(index, "Clip") is None:
            return False
        cam = self.session.cameras[index]
        try:
            n = cam.clip_near if near is None else finite(near)
            f = cam.clip_far if far is None else finite(far)
        except ValueError as exc:
            self.services.status(f"Clip: {exc}")
            return False
        if not CLIP_RANGE[0] <= n < f <= CLIP_RANGE[1]:
            self.services.status(f"Clip: es gilt {CLIP_RANGE[0]:g} ≤ nah < fern ≤ {CLIP_RANGE[1]:g}")
            return False
        if (n, f) == (cam.clip_near, cam.clip_far):
            return False
        cam.clip_near, cam.clip_far = n, f
        self.services.likeness_changed(index)
        return True

    def set_fixed(self, index: int, on: bool) -> bool:
        """LC-D3 „Kamera fixieren“: navigation leaves into the free view, the camera stays."""
        if self._index(index, "Fixieren") is None:
            return False
        cam = self.session.cameras[index]
        on = bool(on)
        if cam.fixed == on:
            return False
        cam.fixed = on
        self.services.status(f"›{cam.name}‹ fixiert" if on else f"›{cam.name}‹ folgt der Navigation")
        return True

    # -- the photo (load, decode, turn, remove, fit) --------------------------------------------------------------

    def load_photo(self, index: int, path: str | Path) -> bool:
        """„Laden …“ (AD-042 §8.1): step one - the status line; the next tick reads and caps the file."""
        if self._index(index, "Foto") is None:
            return False
        session = self.session
        session.pending_photo = (index, Path(path))
        session.pending_frames = PHOTO_FRAMES
        self.services.status("Foto wird geladen …")
        return True

    def photo_step(self) -> None:
        """The photo's step two, once the status line was drawn: read, cap, set (nothing changes on an error).
        `Application.update_viewport` calls this once a frame while a photo is pending."""
        from .. import likeness_files

        session = self.session
        session.pending_frames -= 1
        if session.pending_frames > 0:
            return
        index, path = session.pending_photo
        session.pending_photo = None
        start = time.perf_counter()
        try:
            photo = likeness_files.read_photo(path, 0, session.next_serial())
        except Exception as exc:  # OSError, ValueError and pyglet's decoder errors: a status line, nothing changes
            self.services.status(f"Foto ›{path.name}‹: nicht lesbar ({exc})")
            return
        seconds = time.perf_counter() - start
        cam = session.cameras[index]
        before = cam.photo
        if before is None or Path(before.path).resolve() != Path(path).resolve():
            cam.photo_fit = fit_math.PhotoFit()  # AD-042 §18.3: a new photo fills the gate; the same file keeps its fit
        cam.photo, cam.photo_missing = photo, None
        source = photo.source_size
        w, h = cam.photo.size
        origin = "" if (w, h) == source else f" (aus {source[0]} × {source[1]})"
        self.services.likeness_changed(index)
        took = f"{seconds:.1f}".replace(".", ",")
        extra = ""
        if photo.exif.orientation != 1:
            extra += " · nach EXIF ausgerichtet"
        suggestion = self.exif_suggestion(index)
        if suggestion is not None:
            kind = "KB" if suggestion[1] else "echt"
            extra += f" · EXIF {mm_text(suggestion[0])} mm {kind} (Übernehmen im Panel)"
        if cam.marks and before is not None and Path(before.path).resolve() != Path(path).resolve():
            extra += f" · {len(cam.marks)} Merkpunkte vom vorigen Foto sind noch da"
        self.services.status(f"Foto ›{path.name}‹: {w} × {h}{origin}, {took} s{extra}")

    # -- the video reference (AD-047, no Undo; §16: the scene file names it) ---------------------------------------------

    def video_refusal(self) -> str | None:
        """Why „Video laden …“ cannot run now (None = it can): libmpv missing (AD-047 §4), the marks tool running."""
        ok, why = self.video_availability()
        if not ok:
            return f"Video: {why}"
        if self.services.interaction_owner == "likeness_marks":
            return "Video: erst „Fertig“ bei den Merkpunkten"
        return None

    def load_video(self, index: int, path: str | Path) -> bool:
        """„Video laden …“ (AD-047 §8): step one - the status line; the tick after it creates the backend (GL current)
        and opens the file. A video on another camera is released then (one per session)."""
        if self._index(index, "Video") is None:
            return False
        refusal = self.video_refusal()
        if refusal is not None:
            self.services.status(refusal)
            return False
        session = self.session
        session.pending_video = (index, Path(path))
        session.pending_video_frames = VIDEO_FRAMES
        session.video_wanted = None  # AD-047 §16: another video than the scene file's
        self.services.status("Video wird geladen …")
        return True

    def video_step(self) -> None:
        """The load's step two (`Application.update_viewport`, GL current): release the old video, create the
        backend, open the file. A failure is one status line; the camera keeps its photo."""
        from ..media.video_reference import VideoReference

        session = self.session
        session.pending_video_frames -= 1
        if session.pending_video_frames > 0:
            return
        index, path = session.pending_video
        session.pending_video = None
        if session.video is not None:
            self.release_video(status=False)
        try:
            backend = self.video_backend()
        except Exception as exc:  # the DLL loads but the core / render context does not: a status line
            self.services.status(f"Video: libmpv startet nicht ({exc})")
            self.services.likeness_changed(index)
            return
        video = VideoReference(backend, path)
        session.video, session.video_camera = video, index
        try:
            backend.load(path)
        except Exception as exc:
            self.release_video(status=False)
            self.services.status(f"Video ›{Path(path).name}‹ lässt sich nicht öffnen ({exc})")
            return
        self._video_known = False
        self.services.likeness_changed(index)  # the photo leaves the backdrop now

    def video_tick(self) -> bool:
        """Once per tick while a video exists (GL current): its events, the scrub, a new frame. True = a new frame
        that the camera view shows (the caller pushes the backdrop). A video not looked through pauses."""
        session = self.session
        video = session.video
        backend = video.backend
        backend.pump()
        if video.error is not None:
            name = video.path.name
            error = video.error
            self.release_video(status=False)
            self.services.status(f"Video ›{name}‹ lässt sich nicht öffnen ({error})")
            return False
        index = session.video_camera
        viewed = session.view is not None and session.view.index == index
        if video.playing and not viewed:
            video.pause()
        if not self._video_known and video.loaded and all(video.size):
            self._video_known = True
            if session.video_wanted is None:  # AD-047 §16: else quiet, the load status line may name missing files
                self.services.status(self.video_line(prefix=True))
            self.services.likeness_changed(index)  # the gate takes the video's aspect
        if self._video_known and session.video_wanted is not None and video.last_frame is not None:
            self._wanted_video_open()  # mpv may report the rate and the duration after the size
        changed = video.tick()
        if changed:
            session.video_serial = session.next_serial()
        return changed and viewed

    def video_line(self, prefix: bool = False) -> str:
        """„name · 1280 × 720 · 30 fps · 600 Bilder“."""
        video = self.session.video
        if video is None:
            return ""
        parts = [f"Video ›{video.path.name}‹" if prefix else video.path.name]
        w, h = video.size
        if w and h:
            parts.append(f"{w} × {h}")
        if video.fps is not None:
            parts.append(f"{mm_text(video.fps)} fps")
        if video.frame_count is not None:
            parts.append(f"{video.frame_count} Bilder")
        elif video.loaded:
            parts.append("ohne Bildrate: nur Zeit, ±1 über mpv")
        return " · ".join(parts)

    def _video(self, what: str):
        video = self.session.video
        if video is None or not video.loaded:
            self.services.status(f"{what}: kein Video geöffnet")
            return None
        return video

    def toggle_video_play(self) -> bool:
        """Play / Pause; playing only in the camera view of its camera (AD-047 §6)."""
        video = self._video("Video")
        if video is None:
            return False
        session = self.session
        if not video.playing and (session.view is None or session.view.index != session.video_camera):
            self.services.status("Video: erst durch seine Kamera schauen")
            return False
        return video.toggle()

    def pause_video(self) -> bool:
        video = self.session.video
        return video is not None and video.pause()

    def step_video(self, direction: int) -> bool:
        """±1 frame (an exact seek to the neighbour, AD-047 §7)."""
        video = self._video("Bild")
        return video is not None and video.step(direction)

    def seek_video_frame(self, frame: int) -> bool:
        video = self._video("Bild")
        return video is not None and video.seek_frame(frame)

    def scrub_video(self, frame: int) -> None:
        """The timeline is being dragged (coalesced exact seeks, AD-047 §7)."""
        video = self.session.video
        if video is not None:
            video.scrub(frame)

    def end_video_scrub(self, frame: int) -> bool:
        video = self.session.video
        return video is not None and video.end_scrub(frame)

    # -- AD-047 §15: the video lane's navigation range (session only, no Undo, playback ignores it) ------------------

    def video_range_effective(self) -> tuple[int, int] | None:
        """The range the lane maps across its track: `video_range`, else the whole video; None without a frame rate."""
        video = self.session.video
        last = None if video is None or not video.loaded else video.last_frame
        if last is None:
            return None
        return self.session.video_range or (0, last)

    def set_video_range(self, lo: int | None = None, hi: int | None = None) -> bool:
        """„Von“ / „Bis“: clamped to 0…last, at least two frames; the edited end wins (a „Von“ at or past „Bis“ moves
        „Bis“ to the last frame, a „Bis“ at or before „Von“ moves „Von“ to 0). 0…last is stored as None."""
        video = self._video("Bereich")
        if video is None:
            return False
        last = video.last_frame
        if last is None:
            self.services.status("Bereich: das Video hat keine Bildrate")
            return False
        if last < 1:
            self.services.status("Bereich: das Video hat nur ein Bild")
            return False
        cur_lo, cur_hi = self.video_range_effective()
        note = ""
        new_lo = cur_lo if lo is None else min(max(0, int(lo)), last - 1)
        new_hi = cur_hi if hi is None else min(max(1, int(hi)), last)
        if new_hi <= new_lo:
            if hi is not None and lo is None:
                new_lo, note = 0, " (Von auf 0, weil Bis davor lag)"
            else:
                new_hi, note = last, f" (Bis auf {last}, weil Von dahinter lag)"
        before = self.session.video_range
        self.session.video_range = None if (new_lo, new_hi) == (0, last) else (new_lo, new_hi)
        if self.session.video_range is None:
            self.services.status("Bereich: ganzes Video" + note)
        else:
            self.services.status(f"Bereich: Bild {new_lo} – {new_hi}{note}")
        return self.session.video_range != before

    def video_range_to_current(self, end: str) -> bool:
        """„Start = aktuelles Bild“ (`end="start"`) / „Ende = aktuelles Bild“ (`"end"`): the frame shown or on its way."""
        video = self._video("Bereich")
        if video is None:
            return False
        frame = video.frame
        if frame is None:
            self.services.status("Bereich: das Video hat keine Bildrate")
            return False
        return self.set_video_range(lo=frame) if end == "start" else self.set_video_range(hi=frame)

    def clear_video_range(self) -> bool:
        """„Ganzes Video“."""
        if self.session.video_range is None:
            return False
        self.session.video_range = None
        self.services.status("Bereich: ganzes Video")
        return True

    def remove_video(self) -> bool:
        """„Entfernen“: the video is released, its camera shows its photo again."""
        session = self.session
        session.video_wanted = None
        if session.video is None and session.pending_video is None:
            return False
        self.release_video()
        return True

    def release_video(self, status: bool = True) -> None:
        """Free the video (GL current: the render context first) and forget it; the camera's backdrop shows its photo
        again. Called on „Entfernen“, a new video, deleting its camera, a scene replacement and the window's close."""
        session = self.session
        video, index = session.video, session.video_camera
        pending = session.pending_video
        session.video = session.video_camera = session.pending_video = None
        session.video_range = None  # AD-047 §15: the range belongs to that one video
        if video is not None:
            video.release()
        if status and (video is not None or pending is not None):
            self.services.status("Video entfernt")
        index = index if index is not None else (None if pending is None else pending[0])
        if index is not None and 0 <= index < len(session.cameras):
            self.services.likeness_changed(index)
            self.services.push_likeness_backdrop()

    # -- AD-047 §16: the video in the scene file -----------------------------------------------------------------------

    def video_state(self) -> WantedVideo | None:
        """What a save names: the video still on its way (or missing), else the loaded one. None = no video."""
        session = self.session
        if session.video_wanted is not None:
            return session.video_wanted
        if session.video is not None:
            return WantedVideo(session.video_camera, session.video.path, session.video.frame or 0, session.video_range)
        if session.pending_video is not None:
            return WantedVideo(*session.pending_video)
        return None

    def restore_video(self, wanted: WantedVideo) -> str | None:
        """Load a scene file's video (the two steps of `load_video`; its frame and range once it is open). Returns why
        it cannot (None = on its way); it stays wanted then, so the next save keeps it."""
        if not wanted.path.is_file():
            problem = f"Video ›{wanted.path.name}‹ nicht gefunden"
        elif self.load_video(wanted.camera, wanted.path):
            problem = None
        else:
            problem = self.video_refusal() or "Video: keine Kamera"
        self.session.video_wanted = wanted
        return problem

    def _wanted_video_open(self) -> None:
        session = self.session
        wanted, session.video_wanted = session.video_wanted, None
        last = session.video.last_frame
        if wanted.range is not None and wanted.range[0] < wanted.range[1] <= last:  # else: a shorter video now
            session.video_range = wanted.range
        if wanted.frame:
            session.video.seek_frame(wanted.frame)

    def turn_photo(self, index: int) -> bool:
        """„90° drehen“: the photo turned clockwise (lossless, new serial); the frame aspect inverts and re-applies."""
        if self._index(index, "Foto drehen") is None:
            return False
        session = self.session
        cam = session.cameras[index]
        if cam.photo is None:
            self.services.status("Foto drehen: kein Foto geladen")
            return False
        import numpy as np

        photo = cam.photo
        cam.photo = dataclasses.replace(photo, rgba=np.ascontiguousarray(np.rot90(photo.rgba, k=-1)),
                                        serial=session.next_serial(), turns=(photo.turns + 1) % 4,
                                        source_size=(photo.source_size[1], photo.source_size[0]))
        # AD-042 §20.2: the marks turn with the pixels (they live on the photo as shown)
        cam.marks = {name: marks_math.turn_uv(*uv) for name, uv in cam.marks.items()}
        self.services.likeness_changed(index)
        return True

    def remove_photo(self, index: int) -> bool:
        if self._index(index, "Foto entfernen") is None:
            return False
        cam = self.session.cameras[index]
        if cam.photo is None and cam.photo_missing is None:
            return False
        cam.photo = cam.photo_missing = None
        self.services.likeness_changed(index)
        self.services.status("Foto entfernt")
        return True

    def set_photo_fit(self, index: int, **changes) -> bool:
        """The photo's fit in the gate (AD-042 §18.3): `rotation_deg` (LC-D4, counter-clockwise), `offset_x` /
        `offset_y` (gate heights, = lens shift), `cropped` and `scale` („beschnittenes Foto“), `mirror`; clamped. The
        lens and the pose are not touched: the model stays where it is in the gate. True = changed."""
        if self._index(index, "Foto einpassen") is None:
            return False
        names = {f.name for f in dataclasses.fields(fit_math.PhotoFit)}
        unknown = set(changes) - names
        if unknown:
            raise TypeError(f"unknown photo fit fields {sorted(unknown)}")
        cam = self.session.cameras[index]
        try:
            numbers = {k: finite(v) for k, v in changes.items() if k not in ("cropped", "mirror")}
            flags = {k: bool(v) for k, v in changes.items() if k in ("cropped", "mirror")}
            fit = fit_math.clamped(dataclasses.replace(cam.photo_fit, **numbers, **flags))
        except ValueError as exc:
            self.services.status(f"Foto einpassen: {exc}")
            return False
        if fit == cam.photo_fit:
            return False
        cam.photo_fit = fit
        self._fit_changed(index)
        return True

    def reset_photo_fit(self, index: int) -> bool:
        """„Zurücksetzen“: the photo fills the gate again, unturned, unshifted, unmirrored."""
        if self._index(index, "Foto einpassen") is None:
            return False
        cam = self.session.cameras[index]
        if cam.photo_fit == fit_math.PhotoFit():
            return False
        cam.photo_fit = fit_math.PhotoFit()
        self._fit_changed(index)
        self.services.status("Foto füllt den Rahmen wieder")
        return True

    def _fit_changed(self, index: int) -> None:
        if self.session.view is not None and self.session.view.index == index:
            self.services.push_likeness_backdrop()  # the corners only: no lens, no pose, no camera revision

    # -- the EXIF suggestion ---------------------------------------------------------------------------------------

    def exif_suggestion(self, index: int) -> tuple[float, bool] | None:
        """The photo's EXIF focal length as (mm, is 35 mm equivalent), None without one (AD-042 §18.4)."""
        cams = self.session.cameras
        if not 0 <= index < len(cams) or cams[index].photo is None:
            return None
        info = cams[index].photo.exif
        if info.focal_35mm is not None:
            return info.focal_35mm, True
        if info.focal_mm is not None:
            return info.focal_mm, False
        return None

    def adopt_exif(self, index: int) -> bool:
        """„Übernehmen“: the EXIF suggestion becomes the lens. A 35 mm equivalent value sets the sensor „Kleinbild-
        Äquivalent“ with its diagonal fit (LC-D5); a real focal length only sets the focal length (the sensor is
        Manu's choice: EXIF does not name it reliably)."""
        if self._index(index, "EXIF") is None:
            return False
        suggestion = self.exif_suggestion(index)
        if suggestion is None:
            self.services.status("EXIF: das Foto nennt keine Brennweite")
            return False
        mm, equiv = suggestion
        changes = {"sensor": "equiv35", "focal_mm": mm} if equiv else {"focal_mm": mm}
        changed = self.set_lens(index, **changes)
        lens = self.session.cameras[index].lens
        self.services.status(f"Objektiv aus EXIF: {mm_text(lens.focal_mm)} mm {sensor_short(lens)}"
                             + ("" if equiv else " (echte Brennweite: Sensor prüfen)"))
        return changed

    # -- the session view values and the dolly zoom ---------------------------------------------------------------

    def set_view(self, **changes) -> bool:
        """Session view values: `overscan` (1.0 … 1.5), `photo_opacity` (0 … 1), `photo_shown`, and (AD-042 §18.2)
        `compare` (`behind` / `front` / `wipe`) and `wipe` (the line across the gate, 0 … 1); clamped."""
        unknown = set(changes) - {"overscan", "photo_opacity", "photo_shown", "compare", "wipe"}
        if unknown:
            raise TypeError(f"unknown view fields {sorted(unknown)}")
        session = self.session
        before = (session.overscan, session.photo_opacity, session.photo_shown, session.compare, session.wipe)
        try:
            if "overscan" in changes:
                lo, hi = lens_math.OVERSCAN_RANGE
                overscan = max(lo, min(hi, finite(changes["overscan"])))
            if "photo_opacity" in changes:
                opacity = max(0.0, min(1.0, finite(changes["photo_opacity"])))
            if "wipe" in changes:
                wipe = max(0.0, min(1.0, finite(changes["wipe"])))
            if "compare" in changes and changes["compare"] not in COMPARE_MODES:
                raise ValueError(f"unknown compare mode {changes['compare']!r}")
        except ValueError as exc:
            self.services.status(f"Ansicht: {exc}")
            return False
        if "overscan" in changes:
            session.overscan = overscan
        if "photo_opacity" in changes:
            session.photo_opacity = opacity
        if "wipe" in changes:
            session.wipe = wipe
        if "compare" in changes:
            session.compare = changes["compare"]
        if "photo_shown" in changes:
            session.photo_shown = bool(changes["photo_shown"])
        if (session.overscan, session.photo_opacity, session.photo_shown, session.compare, session.wipe) == before:
            return False
        if session.view is not None:
            if session.overscan != before[0]:
                self.services.likeness_changed(session.view.index)
            else:
                self.services.push_likeness_backdrop()
        return True

    def set_outline(self, **changes) -> bool:
        """AD-042 §19.6: the outline over the photo - `on`, `style` (`outer` / `inner` / `mask`), `colour` (`cyan` /
        `magenta` / `yellow`), `width` (1 / 2 px), `threshold` (the inner contours' relative depth jump, clamped). A
        change pushes the backdrop while looking through. True = changed."""
        unknown = set(changes) - {"on", "style", "colour", "width", "threshold"}
        if unknown:
            raise TypeError(f"unknown outline fields {sorted(unknown)}")
        session = self.session
        try:
            if "style" in changes and changes["style"] not in OUTLINE_STYLES:
                raise ValueError(f"unbekannte Art {changes['style']!r}")
            if "colour" in changes and changes["colour"] not in OUTLINE_COLOURS:
                raise ValueError(f"unbekannte Farbe {changes['colour']!r}")
            if "width" in changes and (isinstance(changes["width"], bool) or changes["width"] not in OUTLINE_WIDTHS):
                raise ValueError(f"Linie {changes['width']!r} px gibt es nicht")
            if "threshold" in changes:
                lo, hi = OUTLINE_THRESHOLD_RANGE
                threshold = max(lo, min(hi, finite(changes["threshold"])))
        except ValueError as exc:
            self.services.status(f"Umriss: {exc}")
            return False
        before = self._outline_values()
        if "on" in changes:
            session.outline = bool(changes["on"])
        if "style" in changes:
            session.outline_style = changes["style"]
        if "colour" in changes:
            session.outline_colour = changes["colour"]
        if "width" in changes:
            session.outline_width = int(changes["width"])
        if "threshold" in changes:
            session.outline_threshold = threshold
        if self._outline_values() == before:
            return False
        if session.view is not None:
            self.services.push_likeness_backdrop()
        return True

    def _outline_values(self) -> tuple:
        s = self.session
        return (s.outline, s.outline_style, s.outline_colour, s.outline_width, s.outline_threshold)

    def outline_status(self) -> None:
        """AD-042 §19.4: a failed depth copy's status line, shown once."""
        viewport = self.services.viewport
        notices = viewport.take_outline_notices() if viewport is not None else []
        if notices:
            self.services.status(" · ".join(notices))

    def set_flip(self, held: bool) -> bool:
        """„Umschalten“ (AD-042 §18.2): while held the photo is shown alone, in front at full strength; released, the
        comparison is back. The panel sends the button's held state every frame; only a change does anything. Not
        saved; leaving the camera view releases it. True = changed."""
        session = self.session
        held = bool(held) and session.view is not None
        if session.flip_held == held:
            return False
        session.flip_held = held
        self.services.push_likeness_backdrop()
        return True

    def dolly_zoom(self, index: int, focal_mm: float) -> bool:
        """The dolly zoom (AD-042 §18.5, proposal §5.2 - the main likeness lever): the focal length and the distance
        change together (distance / focal stays), so the target plane keeps its size in the gate and only the
        perspective changes. The target and the view direction stay; the factor is limited so that both stay in
        their ranges (the ratio is kept exactly). True = changed."""
        if self._index(index, "Dolly-Zoom") is None:
            return False
        from ..viewport.camera import MAX_DISTANCE, MIN_DISTANCE

        cam = self.session.cameras[index]
        try:
            wanted = finite(focal_mm)
        except ValueError as exc:
            self.services.status(f"Dolly-Zoom: {exc}")
            return False
        f0, d0 = cam.lens.focal_mm, cam.distance
        lo, hi = lens_math.FOCAL_RANGE_MM
        k_lo = max(lo / f0, MIN_DISTANCE / d0)
        k_hi = min(hi / f0, MAX_DISTANCE / d0)
        k = max(k_lo, min(k_hi, wanted / f0)) if wanted > 0.0 else k_lo
        if k == 1.0:
            return False
        cam.lens = dataclasses.replace(cam.lens, focal_mm=f0 * k)
        cam.distance = d0 * k
        self.services.likeness_changed(index, distance=cam.distance)
        return True

    # -- the photo marks (AD-042 §20, M5a) ---------------------------------------------------------------------------

    def _mark_name(self, name, what: str) -> str | None:
        name = marks_math.clean_name(name)
        if not any(n.name == name for n in self.session.mark_names):
            self.services.status(f"{what}: kein Name ›{name}‹ in der Liste")
            return None
        return name

    def place_mark(self, index: int, name: str, u: float, v: float) -> bool:
        """Set (or move) the mark `name` on camera `index`'s photo to (u, v) - 0..1 on the photo as shown. Refused
        without a photo, for an unknown name or a point off the photo. No Undo (E2 = A). True = changed."""
        if self._index(index, "Merkpunkt") is None:
            return False
        cam = self.session.cameras[index]
        if cam.photo is None:
            self.services.status("Merkpunkt: kein Foto geladen")
            return False
        name = self._mark_name(name, "Merkpunkt")
        if name is None:
            return False
        try:
            uv = marks_math.valid_uv(finite(u), finite(v))
        except ValueError as exc:
            self.services.status(f"Merkpunkt: {exc}")
            return False
        if cam.marks.get(name) == uv:
            return False
        cam.marks[name] = uv
        return True

    def delete_mark(self, index: int, name: str) -> bool:
        """Remove the mark `name` from camera `index` (the name stays in the list). True = there was one."""
        if self._index(index, "Merkpunkt löschen") is None:
            return False
        cam = self.session.cameras[index]
        name = marks_math.clean_name(name)
        if cam.marks.pop(name, None) is None:
            return False
        self.services.status(f"Merkpunkt ›{name}‹ auf ›{cam.name}‹ gelöscht (ohne Rückgängig)")
        return True

    def clear_marks(self, index: int) -> bool:
        """„Alle auf diesem Foto löschen“: every mark of camera `index`. True = there were some."""
        if self._index(index, "Merkpunkte löschen") is None:
            return False
        cam = self.session.cameras[index]
        if not cam.marks:
            return False
        n = len(cam.marks)
        cam.marks = {}
        self.services.status(f"{n} Merkpunkte auf ›{cam.name}‹ gelöscht (ohne Rückgängig)")
        return True

    def add_mark_name(self, name: str, anchor: bool = False) -> bool:
        """A new name at the end of the list (and the tool's next name)."""
        session = self.session
        name = marks_math.clean_name(name)
        problem = marks_math.name_problem(name, session.mark_names)
        if problem is not None:
            self.services.status(f"Neuer Name: {problem}")
            return False
        session.mark_names.append(marks_math.MarkName(name, bool(anchor)))
        session.mark_current = name
        self.services.status(f"Name ›{name}‹ hinzugefügt")
        return True

    def rename_mark_name(self, old: str, new: str) -> bool:
        """Rename a name; its marks on every camera follow."""
        session = self.session
        old = self._mark_name(old, "Umbenennen")
        if old is None:
            return False
        new = marks_math.clean_name(new)
        if new == old:
            return False
        problem = marks_math.name_problem(new, session.mark_names, exclude=old)
        if problem is not None:
            self.services.status(f"Umbenennen: {problem}")
            return False
        session.mark_names = [dataclasses.replace(n, name=new) if n.name == old else n for n in session.mark_names]
        for cam in session.cameras:
            if old in cam.marks:
                cam.marks = {(new if k == old else k): uv for k, uv in cam.marks.items()}
        if session.mark_current == old:
            session.mark_current = new
        if old in session.model_points:  # AD-042 §21.9: the model point carries the name too
            session.model_points = {(new if k == old else k): p for k, p in session.model_points.items()}
        self.services.status(f"›{old}‹ heißt jetzt ›{new}‹")
        return True

    def delete_mark_name(self, name: str) -> bool:
        """Drop a name from the list - refused while a camera still has its mark (marks have no Undo)."""
        session = self.session
        name = self._mark_name(name, "Name löschen")
        if name is None:
            return False
        holders = [cam.name for cam in session.cameras if name in cam.marks]
        if holders:
            self.services.status(f"Name löschen: ›{name}‹ ist noch gesetzt auf {', '.join(holders)} - "
                                 "erst den Merkpunkt löschen")
            return False
        if name in session.model_points:  # AD-042 §21.9
            self.services.status(f"Name löschen: ›{name}‹ hat noch einen Modellpunkt - erst ihn löschen")
            return False
        order = [n.name for n in session.mark_names]
        i = order.index(name)
        session.mark_names = [n for n in session.mark_names if n.name != name]
        if session.mark_current == name:
            rest = [n.name for n in session.mark_names]
            session.mark_current = rest[min(i, len(rest) - 1)] if rest else None
        self.services.status(f"Name ›{name}‹ gelöscht")
        return True

    def set_mark_anchor(self, name: str, on: bool) -> bool:
        """The name's „Anker“ flag (a stable point for a later „Pose nachjustieren“). True = changed."""
        session = self.session
        name = self._mark_name(name, "Anker")
        if name is None:
            return False
        on = bool(on)
        changed = False
        names = []
        for n in session.mark_names:
            if n.name == name and n.anchor != on:
                n, changed = dataclasses.replace(n, anchor=on), True
            names.append(n)
        session.mark_names = names
        return changed

    def set_mark_current(self, name: str | None) -> bool:
        """The name the tool's next click places (the panel's selected row). True = changed."""
        session = self.session
        if name is not None:
            name = self._mark_name(name, "Merkpunkt")
            if name is None:
                return False
        if session.mark_current == name:
            return False
        session.mark_current = name
        return True

    def set_marks_view(self, **changes) -> bool:
        """`shown` (the marks over the photo in the camera view) and `labels` (their names beside them). True = changed."""
        unknown = set(changes) - {"shown", "labels"}
        if unknown:
            raise TypeError(f"unknown mark view fields {sorted(unknown)}")
        session = self.session
        before = (session.marks_shown, session.mark_labels)
        if "shown" in changes:
            session.marks_shown = bool(changes["shown"])
        if "labels" in changes:
            session.mark_labels = bool(changes["labels"])
        return (session.marks_shown, session.mark_labels) != before

    def photo_corners(self, index: int):
        """Camera `index`'s photo corners in NDC in the window now (the backdrop's, `Application._push_backdrop`);
        None without a photo."""
        cam = self.session.cameras[index]
        if cam.photo is None:
            return None
        width, height = self.services.viewport_size
        a_w = width / height
        a = lens_math.frame_aspect(cam.lens, cam.photo.size)
        gate = lens_math.gate_rect_ndc(a, a_w, self.session.overscan)
        return fit_math.photo_corners(gate, a_w, cam.photo_fit)

    def mark_points(self, index: int) -> dict[str, tuple[float, float]]:
        """Camera `index`'s marks in window pixels (origin bottom-left), {} without a photo."""
        corners = self.photo_corners(index)
        if corners is None:
            return {}
        width, height = self.services.viewport_size
        return {name: marks_math.ndc_to_px(*fit_math.photo_point_ndc(corners, u, v), width, height)
                for name, (u, v) in self.session.cameras[index].marks.items()}

    def uv_at(self, index: int, x: float, y: float) -> tuple[float, float] | None:
        """The photo point (u, v) under the window pixel (x, y) of camera `index` (may lie off the photo), None
        without a photo."""
        corners = self.photo_corners(index)
        if corners is None:
            return None
        width, height = self.services.viewport_size
        return fit_math.photo_uv_at(corners, *marks_math.px_to_ndc(x, y, width, height))

    def mark_items(self, hover: str | None = None, held: str | None = None) -> list:
        """What the window draws (`likeness_marks.MarkDraw`): the marks of the camera looked through, when shown and
        its photo is loaded; [] otherwise."""
        session = self.session
        view = session.view
        if view is None or not session.marks_shown or session.video_on(view.index):  # AD-047 §6: marks are the photo's
            return []
        anchors = {n.name for n in session.mark_names if n.anchor}
        items = []
        for name, (x, y) in self.mark_points(view.index).items():
            state = marks_math.HELD if name == held else marks_math.HOVER if name == hover else marks_math.PLAIN
            label = name if session.mark_labels or state != marks_math.PLAIN else ""
            items.append(marks_math.MarkDraw(x, y, label, state, name in anchors))
        return items

    # -- the model points (AD-042 §21, M5b) --------------------------------------------------------------------------

    def model_refusal(self) -> str | None:
        """Why no model point can be placed or drawn now (None = it can): the morph target's editing view shows a
        temporary copy beside the base (§5.6)."""
        if self.services.morph_view_shift is not None:
            return "Modellpunkte: nicht während ein Morph-Ziel bearbeitet wird"
        return None

    def model_hit(self, x: float, y: float):
        """`(position, corners)` of the edit object's drawn surface under the window pixel (x, y), None = no surface
        (`face_hit` on `pick_face`'s face, the Brush's way)."""
        services = self.services
        face = services.pick_face(x, y)
        if face is None:
            return None
        width, height = services.viewport_size
        return face_hit(services.edit_camera, services.query_mesh, face, x, y, width, height)

    def place_model_point(self, name: str, object_id, corners) -> bool:
        """Set (or move) the model point `name` on object `object_id`: `corners` = ((vertex, weight), ...) as `face_hit`
        gives it. Its rest is Σ w·p on the object's base mesh; a placed point is never `tracked`. No Undo."""
        session = self.session
        refusal = self.model_refusal()
        if refusal is not None:
            self.services.status(refusal)
            return False
        name = self._mark_name(name, "Modellpunkt")
        if name is None:
            return False
        obj = self.services.scene.objects.get(object_id)
        if obj is None:
            self.services.status(f"Modellpunkt: kein Objekt {object_id!r}")
            return False
        try:
            corners = tuple((vid, finite(w)) for vid, w in corners)
        except (TypeError, ValueError):
            self.services.status("Modellpunkt: ungültige Ecken")
            return False
        point = points_math.ModelPoint(object_id, corners, (0.0, 0.0, 0.0))
        rest = points_math.evaluate(point, obj.mesh) if corners else None
        if rest is None:
            self.services.status("Modellpunkt: diese Ecken gibt es im Objekt nicht")
            return False
        point.rest = rest
        before = session.model_points.get(name)
        if before is not None and (before.object_id, before.corners, before.tracked) == (object_id, corners, False):
            return False
        session.model_points[name] = point
        return True

    def place_model_point_at(self, name: str, x: float, y: float) -> bool:
        """The model point `name` on the edit object's surface under the window pixel (x, y); refused off the
        surface."""
        refusal = self.model_refusal()
        if refusal is not None:
            self.services.status(refusal)
            return False
        hit = self.model_hit(x, y)
        if hit is None:
            self.services.status("Modellpunkt: der Klick liegt nicht auf dem Modell")
            return False
        return self.place_model_point(name, self.services.scene.edit_object_id, hit[1])

    def delete_model_point(self, name: str) -> bool:
        """Remove the model point `name` (the name and its photo marks stay). True = there was one."""
        name = marks_math.clean_name(name)
        if self.session.model_points.pop(name, None) is None:
            return False
        self.services.status(f"Modellpunkt ›{name}‹ gelöscht")
        return True

    def clear_model_points(self) -> bool:
        """„Alle Modellpunkte löschen“. True = there were some."""
        session = self.session
        if not session.model_points:
            return False
        n = len(session.model_points)
        session.model_points = {}
        self.services.status(f"{n} Modellpunkte gelöscht")
        return True

    def confirm_model_points(self) -> bool:
        """„Nachgeführte bestätigen“: every `tracked` point is plain again. True = there were some."""
        tracked = [p for p in self.session.model_points.values() if p.tracked]
        for point in tracked:
            point.tracked = False
        if tracked:
            self.services.status(f"{len(tracked)} nachgeführte Modellpunkte bestätigt")
        return bool(tracked)

    def set_mark_target(self, target: str) -> bool:
        """The tool's click target, `photo` or `model` (§21.6). True = changed."""
        if target not in points_math.TARGETS:
            raise ValueError(f"unknown target {target!r}")
        if self.session.mark_target == target:
            return False
        self.session.mark_target = target
        return True

    def set_arrows(self, **changes) -> bool:
        """`shown` (the residual arrows) and `scale` (the exaggeration, 1 … 5). True = changed."""
        session = self.session
        unknown = set(changes) - {"shown", "scale"}
        if unknown:
            raise TypeError(f"unknown arrow fields {sorted(unknown)}")
        before = (session.arrows_shown, session.arrow_scale)
        if "shown" in changes:
            session.arrows_shown = bool(changes["shown"])
        if "scale" in changes:
            lo, hi = points_math.ARROW_SCALES
            session.arrow_scale = int(max(lo, min(hi, round(finite(changes["scale"])))))
        return (session.arrows_shown, session.arrow_scale) != before

    def model_points_step(self) -> None:
        """The tick (§21.5): every point whose corners are all alive gets its rest refreshed (Σ w·p on the base mesh, so
        it always holds the position from just before an edit); a point that lost a corner is re-snapped from that rest
        to the nearest surface point and `tracked`. A point whose object is gone is left as it is."""
        session = self.session
        scene = self.services.scene
        indexes: dict = {}
        moved = []
        for name, point in list(session.model_points.items()):
            obj = scene.objects.get(point.object_id)
            if obj is None:
                continue
            rest = points_math.evaluate(point, obj.mesh)
            if rest is not None:
                point.rest = rest
                continue
            index = indexes.get(point.object_id)
            if index is None:
                index = indexes[point.object_id] = points_math.SurfaceIndex(obj.mesh)
            snapped = points_math.resnap(point, index)
            if snapped is not None:
                session.model_points[name] = snapped
                moved.append(name)
        if moved:
            names = ", ".join(f"›{n}‹" for n in moved)
            self.services.status(f"Modellpunkt {names} nachgeführt (Geometrie gelöscht) - bitte prüfen")

    def model_point_px(self) -> dict[str, tuple[float, float]]:
        """The model points in window pixels through the camera looked through (origin bottom-left); {} in the free
        view and during the morph editing view. A point whose object is missing or hidden, or behind the camera, is
        left out."""
        session = self.session
        if session.view is None or not session.model_points or self.model_refusal() is not None:
            return {}
        width, height = self.services.viewport_size
        surfaces: dict = {}
        out = {}
        for name, point in session.model_points.items():
            oid = point.object_id
            if oid not in surfaces:
                surfaces[oid] = self.services.object_surface(oid)
            found = surfaces[oid]
            if found is None:
                continue
            surface, camera = found
            position = points_math.evaluate(point, surface)
            if position is None:
                continue
            px = camera.project_to_screen(position, width, height)
            if px is not None:
                out[name] = px
        return out

    def gate_height_px(self, index: int) -> float:
        """Camera `index`'s gate height in window pixels now."""
        cam = self.session.cameras[index]
        width, height = self.services.viewport_size
        a = lens_math.frame_aspect(cam.lens, None if cam.photo is None else cam.photo.size)
        _half_w, half_h = lens_math.gate_rect_ndc(a, width / height, self.session.overscan)
        return half_h * height

    def residuals(self) -> tuple[dict[str, float], str] | None:
        """({name: residual in %}, the reference's label) through the camera looked through, for every name with both a
        photo mark and a drawn model point; None in the free view."""
        view = self.session.view
        if view is None:
            return None
        photo = self.mark_points(view.index)
        model = self.model_point_px()
        ref, label = points_math.reference(photo, self.gate_height_px(view.index))
        return {name: points_math.residual_percent(model[name], photo[name], ref)
                for name in photo if name in model}, label

    def model_items(self, hover: str | None = None, held: str | None = None) -> list:
        """What the window draws for the model points (`likeness_points.ArrowDraw`, then `PointDraw`): the camera looked
        through only, when the marks are shown; an arrow where a name has both a photo mark and a drawn model point."""
        session = self.session
        view = session.view
        if view is None or not session.marks_shown or session.video_on(view.index):  # AD-047 §6
            return []
        model = self.model_point_px()
        if not model:
            return []
        photo = self.mark_points(view.index)
        items: list = []
        if session.arrows_shown:
            for name, p in model.items():
                m = photo.get(name)
                if m is None:
                    continue
                end = points_math.arrow_end(p, m, session.arrow_scale)
                if abs(end[0] - p[0]) + abs(end[1] - p[1]) >= 1.0:
                    items.append(points_math.ArrowDraw(p[0], p[1], end[0], end[1]))
        for name, (x, y) in model.items():
            point = session.model_points[name]
            state = marks_math.HELD if name == held else marks_math.HOVER if name == hover else marks_math.PLAIN
            shown = state != marks_math.PLAIN or point.tracked or (session.mark_labels and name not in photo)
            label = (f"{name} ?" if point.tracked else name) if shown else ""
            items.append(points_math.PointDraw(x, y, label, state, point.tracked))
        return items

    # -- loading a scene file (Q-LC-3) ------------------------------------------------------------------------------

    def load_section(self, raw) -> None:
        """Q-LC-3: the cameras of a loaded scene file (`view.likeness`), photos read and capped now. A broken
        section raises (view_state skips it: no camera); a photo that cannot be read leaves its camera without one
        (path kept, a status line)."""
        from .. import likeness_files

        session = self.session
        scene_path = self.services.scene_path
        scene_dir = Path(scene_path).parent if scene_path is not None else Path.cwd()
        cameras, values = likeness_files.parse(raw, scene_dir)
        missing = []
        for cam, wanted in cameras:
            if wanted is None:
                continue
            path, turns, oriented = wanted
            try:
                cam.photo = likeness_files.read_photo(path, turns, session.next_serial(), orient=oriented)
            except Exception:  # missing or unreadable: the camera stays, its photo path with it
                cam.photo_missing = (path, turns)
                cam.photo_missing_oriented = oriented
                missing.append(Path(path).name)
        session.cameras = [cam for cam, _wanted in cameras]
        session.active = values["active"]
        session.overscan = values["overscan"]
        session.photo_opacity = values["photo_opacity"]
        session.photo_shown = values["photo_shown"]
        session.compare = values["compare"]
        session.wipe = values["wipe"]
        for key in ("outline", "outline_style", "outline_colour", "outline_width", "outline_threshold"):
            setattr(session, key, values[key])
        session.mark_names = values["mark_names"]  # AD-042 §20.6
        session.marks_shown = values["marks_shown"]
        session.mark_labels = values["mark_labels"]
        session.mark_current = session.mark_names[0].name if session.mark_names else None
        # AD-042 §21.8: a model point's object is its position in the file's object list (the loaded scene's order,
        # `scene_objects.replace_scene`); corners the mesh lacks are re-snapped from the rest on the first tick
        order = list(self.services.scene.objects)
        session.model_points = {
            name: points_math.ModelPoint(order[index], tuple((VertexId(v), w) for v, w in corners), rest, tracked)
            for name, index, corners, rest, tracked in values["model_points"] if index < len(order)}
        session.arrows_shown = values["arrows_shown"]
        session.arrow_scale = values["arrow_scale"]
        if missing:
            self.services.status(f"Kamera-Fotos nicht gefunden (Pfad bleibt): {', '.join(missing)}")
