"""LikenessRoom (AD-042): the session's likeness cameras - new/rename/delete, the lens, clip, fixed flag, the photo
(load, decode tick, turn, remove, fit) and the EXIF suggestion, the session view values (overscan, photo opacity,
compare mode, wipe, the outline of AD-042 §19) and the dolly zoom. Pure state and behaviour on `LikenessSession` (`controllers.likeness`), no
GL and no interaction session (LC-D1, like LookDev) - the same split as `LookdevRoom` and `EyeRoom`.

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

from ..likeness_files import CLIP_RANGE, SENSOR_SIDE_MM
from ..viewport import lens as lens_math
from ..viewport import photo_fit as fit_math
from .likeness import (
    COMPARE_MODES, NAME_LIMIT, OUTLINE_COLOURS, OUTLINE_STYLES, OUTLINE_THRESHOLD_RANGE, OUTLINE_WIDTHS, LikenessSession,
    finite, mm_text, sensor_short,
)
from .services import AppServices

#: the photo decodes after the frames that show "Foto wird geladen …" (AD-042 §8.1)
PHOTO_FRAMES = 2


class LikenessRoom:
    def __init__(self, services: AppServices) -> None:
        self.services = services
        self.session = LikenessSession()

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
        self.services.status(f"Foto ›{path.name}‹: {w} × {h}{origin}, {took} s{extra}")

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
        if missing:
            self.services.status(f"Kamera-Fotos nicht gefunden (Pfad bleibt): {', '.join(missing)}")
