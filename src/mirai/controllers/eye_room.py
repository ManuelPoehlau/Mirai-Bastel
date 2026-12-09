"""EyeRoom (AD-033, AD-035, AD-036): the eye view state, look presets, gaze and the iris import - pure state and
behaviour, like `LookdevRoom` **without** an interaction session.

It owns:
- the eye view state (AD-033 §6, Q-E3: `preview`, `reflection`, `refraction`, `tier`; Eye LookDev phase 2 I-3:
  `eyes_shown`) and the Eye Lab's isolation (`eye_isolate`) - every one a `DisplayState` field (`services.display`),
  not saved, no Undo step;
- the look presets (`mirai.eye_presets`): the built-in ones, the saved ones, and "Iris zurücksetzen";
- the gaze (`mirai.eye_gaze`, AD-036): mode, focus and target, and the gaze pad's angles; an animated gaze pauses
  playback (AD-046 D2) through the forwarded `manual_gaze_edit` (the animation controller stays in `Application`,
  AD-027 §3.4);
- the iris import (Eye LookDev phase 5, Manu 2026-11-16).

The Eye Lab window itself (`eye_lab_open` / `open_eye_lab` / `close_eye_lab`) and `frame_eye` stay in `Application`,
like `frame_lookdev`: they move the camera (`Application.restore_camera_state`), which stays there (AD-027 §3.4,
"Navigation und Ansichten"). `Application.open_eye_lab` / `close_eye_lab` call this room's `set_isolate` / `set_display`
for the isolation and tier they save and restore.

Application split, step 3 (2026-12-09, SOURCE_ARCHITECTURE §2): `application.py`'s eye view setters, presets and gaze
moved here, behaviour unchanged; `Application` keeps the thin public `*_eye*` entries and the camera-bound Eye Lab.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path


#: Eye LookDev phase 5: imported iris images of a scene that has no file yet (gitignored; `save_scene_file` copies
#: them beside the scene). Like `config/eye_presets/`, relative to the repository root.
EYE_IMPORT_DIR = Path(__file__).resolve().parents[3] / "eye_import"


class EyeRoom:
    def __init__(self, services, objects) -> None:
        self.services = services
        self.objects = objects

    # -- the eye view state (AD-033 §6, Q-E3) -------------------------------------------------------------------

    def set_display(self, **changes) -> bool:
        """The eye view state (AD-033 §6, Q-E3): any of `preview` (bool), `reflection` ("studio" / "key"),
        `refraction` ("V2" / "V3"), `tier` ("fast" / "full", Eye LookDev phase 2). Not saved, no Undo step. An invalid
        value is refused with the reason; True = it changed."""
        from viewport.eye_pass import EyeDisplay

        display = self.services.display
        current = dict(preview=display.eye_preview, reflection=display.eye_reflection,
                       refraction=display.eye_refraction, tier=display.eye_tier)
        try:
            wanted = EyeDisplay(**{**current, **changes})
        except (TypeError, ValueError) as exc:
            self.services.status(f"Eye view: {exc}")
            return False
        if dataclasses.asdict(wanted) == current:
            return False
        display.eye_preview, display.eye_reflection = bool(wanted.preview), wanted.reflection
        display.eye_refraction, display.eye_tier = wanted.refraction, wanted.tier
        self.services.apply_display()
        self.services.status(f"Eye view: preview {'on' if wanted.preview else 'off'}, {wanted.reflection}, "
                             f"{wanted.refraction}, {wanted.tier}")
        return True

    def set_shown(self, shown: bool) -> bool:
        """Every eye drawn or not (Eye LookDev phase 2, Manu 2026-11-16 I-3: view state - not saved, no Undo step,
        unlike the outliner's per-object Hide). A not-shown eye has no render entry and no pick cache. True = it
        changed."""
        shown = bool(shown)
        display = self.services.display
        if display.eyes_shown == shown:
            return False
        display.eyes_shown = shown
        self.services.invalidate_picks()
        self.objects.sync_views()
        self.services.status(f"Eyes: {'shown' if shown else 'not shown (view only)'}")
        return True

    def set_isolate(self, on: bool) -> bool:
        """The Eye Lab's isolation (view state): only the eyes and the edit object (the head) are drawn and pickable.
        True = it changed."""
        on = bool(on)
        display = self.services.display
        if display.eye_isolate == on:
            return False
        display.eye_isolate = on
        self.services.invalidate_picks()
        self.objects.sync_views()
        self.services.status(f"Eye Lab: {'only the eyes and the edit object' if on else 'every object'} drawn")
        return True

    # -- eye look presets (Eye LookDev phase 2) ------------------------------------------------------------

    def presets(self) -> list:
        """The look presets (`mirai.eye_presets.EyePreset`): the built-in ones, then the saved ones by name."""
        from .. import eye_presets

        presets, problems = eye_presets.load_presets()
        for problem in problems:
            self.services.status(f"Eye preset: {problem}")
        return presets

    def apply_preset(self, name: str) -> bool:
        """The preset's values on every selected eye, one Undo step (the iris image and its fit stay). True = an eye
        changed."""
        preset = next((p for p in self.presets() if p.name == name), None)
        if preset is None:
            self.services.status(f"Eye preset: no preset {name!r}")
            return False
        from .. import eye_presets

        return self.objects.set_eye(f"Eye preset {name}", keep_relief_source=True,
                                    **eye_presets.set_eye_changes(preset))

    def reset_iris(self) -> bool:
        """"Iris zurücksetzen": the selected eyes without iris values (neutral, as before phase 4), one Undo step;
        each keeps its relief's height source (phase 5: it belongs to the iris image's import)."""
        from ..eye_object import IRIS_PREFIX

        return self.objects.set_eye("Reset iris", keep_relief_source=True, **{IRIS_PREFIX[:-1]: None})

    def save_preset(self, name: str) -> bool:
        """The first selected eye's look as a preset file (`mirai.eye_presets`); a saved preset of the same name is
        replaced, a built-in name is refused. No Undo step (a file, not the document). True = written."""
        from .. import eye_presets

        eyes = self.objects.eye_targets("Save eye preset")
        if eyes is None:
            return False
        try:
            path = eye_presets.save_preset(name, eyes[0].eye)
        except (OSError, ValueError) as exc:
            self.services.status(f"Save eye preset: {exc}")
            return False
        self.services.status(f"Saved eye preset {name.strip()!r}: {path}")
        return True

    # -- gaze (AD-036) -------------------------------------------------------------------------------------------

    def set_gaze(self, **changes) -> bool:
        """Where every eye looks (`mirai.eye_gaze`, view state: not saved, no Undo step): any of `mode` ("rest" /
        "camera" / "mouse" / "target"), `focus` (eye radii) and `target` (a world point). Switching to "target"
        without a point freezes the point the eyes look at now; a new focus in "target" keeps the direction. An
        invalid value is refused with the reason; True = it changed. An animated gaze pauses playback (AD-046 D2)."""
        from ..eye_gaze import GazeState, pad_angles, pad_target

        self.services.manual_gaze_edit()
        display = self.services.display
        current = display.eye_gaze
        wanted = {"mode": current.mode, "focus": current.focus, "target": current.target, **changes}
        frame = self.objects.gaze_frame()
        if (wanted["mode"] == "target" and "target" not in changes
                and (current.mode != "target" or current.target is None)):
            wanted["target"] = self.objects.gaze_drawn or (
                None if frame is None else pad_target(frame, 0.0, 0.0, wanted["focus"]))
        elif "focus" in changes and "target" not in changes and wanted["target"] is not None and frame is not None:
            angles = pad_angles(frame, wanted["target"])
            if angles is not None:
                try:
                    wanted["target"] = pad_target(frame, *angles, float(wanted["focus"]))
                except (TypeError, ValueError):
                    pass  # GazeState refuses the focus below
        try:
            gaze = GazeState(**wanted)
        except (TypeError, ValueError) as exc:
            self.services.status(f"Eye gaze: {exc}")
            return False
        if gaze == current:
            return False
        display.eye_gaze = gaze
        if gaze.mode != current.mode or gaze.focus != current.focus:
            self.services.status(f"Eye gaze: {gaze.mode}, focus {gaze.focus:.3g} eye radii")
        self.objects.gaze_changed()  # AD-036: in a pose the gaze drives the eye bones
        return True

    def set_gaze_angles(self, yaw: float, pitch: float) -> bool:
        """The gaze pad: every eye looks at the point `yaw` degrees right / `pitch` up (as seen facing the eyes) of
        their mean rest direction, `focus` eye radii away; mode "target". Refused without an eye in the scene."""
        from ..eye_gaze import pad_target

        frame = self.objects.gaze_frame()
        if frame is None:
            self.services.status("Eye gaze: no eye in the scene")
            return False
        return self.set_gaze(mode="target",
                             target=pad_target(frame, yaw, pitch, self.services.display.eye_gaze.focus))

    def gaze_angles(self) -> tuple[float, float] | None:
        """(yaw, pitch) in degrees of the point the eyes look at now, as the gaze pad shows it; None in mode "rest"
        or without eyes."""
        from ..eye_gaze import pad_angles

        target = self.objects.gaze_drawn
        frame = self.objects.gaze_frame()
        return None if target is None or frame is None else pad_angles(frame, target)

    # -- the iris import (Eye LookDev phase 5) -------------------------------------------------------------------

    def import_iris(self, source: str | Path, landmarks, kind: str = "photo", correct: bool = True,
                    keep_alpha: bool = False, hold_outer_color: bool = True) -> bool:
        """Eye LookDev phase 5 (Manu 2026-11-16): import an iris image for every selected eye (`mirai.iris_import`).
        `kind` "photo" (a frontal photo; `correct` bakes the exact inverse of the cornea's refraction for the first
        selected eye's anatomy) or "flat" (flat / unrefracted / painted); `landmarks` the pupil and iris circles in
        the source's pixels. The copy - the height in its alpha (`eye_optics.iris_height`, or the source's own alpha
        with `keep_alpha`) - is written under its content name into the scene's `<stem>_textures/`, or into
        `eye_import/` while the scene has no file (`Application.save_scene_file` copies it beside the scene). One
        Undo step: the texture, the fit and the relief's source "alpha". Nothing runs at draw time. True = imported."""
        from .. import iris_import, texture_files
        from ..eye_object import IRIS_PREFIX

        label = "Iris import"
        eyes = self.objects.eye_targets(label)
        if eyes is None:
            return False
        source = Path(source)
        try:
            rgba = iris_import.read_rgba(source)
            result = iris_import.build_copy(rgba, landmarks, kind, eyes[0].eye, correct=correct,
                                            keep_alpha=keep_alpha, hold_outer_color=hold_outer_color,
                                            refraction=self.services.display.eye_refraction)
            png = iris_import.encode_png(result.rgba)
            directory = (EYE_IMPORT_DIR if self.services.scene_path is None
                         else texture_files.scene_texture_dir(self.services.scene_path))
            path = texture_files.store(png, directory, texture_files.hashed_name(f"{source.stem}_iris", png, ".png"))
        except (OSError, ValueError) as exc:
            self.services.status(f"{label}: {source.name}: {exc}")
            return False
        changes = {"fit_pupil": result.fit_pupil, "fit_limbus": result.fit_limbus,
                   "hold_outer_color": result.hold_outer_color, IRIS_PREFIX + "relief_source": "alpha"}
        if not self.objects.apply_iris_image(eyes, str(path), changes, label):
            return False
        error = iris_import.frontal_error(result, landmarks, kind, eyes[0].eye, correct,
                                          self.services.display.eye_refraction)
        notes = [f"landmark error {100 * error:.1f} %"]
        if result.note:
            notes.append(result.note)
        self.services.status(f"{label}: {path.name} ({'; '.join(notes)})")
        return True
