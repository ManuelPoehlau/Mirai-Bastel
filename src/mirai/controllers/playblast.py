"""Playblast (AD-046 §17): the timeline's range drawn picture by picture as the window shows it (Viewport or LookDev, SubD
on), kept in memory and played back at the animation's frame rate. View state only: nothing is saved, no Undo step.

While it records or shows, one **exclusive session** holds the slot (owner "playblast"): it takes every key and pointer
event (Esc = cancel / close), so nothing can change the scene under a recording and no tool acts on a picture.

- **Recording:** `before_sync` sets the next frame, `after_sync` asks the viewport for that frame's capture, the next
  draw delivers it (`_take`). One picture per draw, however long it takes; no frame is skipped. The callback runs inside
  `Viewport.render()`, so it only stores: everything else happens on the next tick.
- **Restored afterwards** (finished, cancelled or failed): the frame, the SubD view, the backdrop, the overlays and the
  LookDev room's own quality.
- **LookDev quality:** the interactive tier Hoch for every picture (Auto would change the tier in the middle), or with
  `fine` the room's idle frame with all its samples (`LookdevRoom.offline`).

Imports no other controller (AD-027): the `Application` wires the host.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Optional

from ..interaction import commands
from ..interaction.session import PASS, SILENT, KeyPress, Outcome, Refusal, RunContext
from ..playblast import Film, choose_factor, max_frames, pack
from ..subdivision.preview import VIEW_CAGE

OWNER = "playblast"
FAST, FINE = "fast", "fine"


@dataclass
class PlayblastHost:
    """What the playblast needs from the app (AD-027)."""

    settings: Callable[[], object]  # the animation's settings (start, end, fps)
    has_animation: Callable[[], bool]
    frame: Callable[[], int]
    set_frame: Callable[[int, bool], object]  # (frame, force): evaluate that frame, the video untouched
    pause: Callable[[], object]  # the timeline and the reference video
    blocked: Callable[[], Optional[str]]  # why the timeline cannot be stepped now
    push_backdrop: Callable[[], None]  # the likeness camera's photo / gate back into the viewport


class PlayblastSession:
    owner = OWNER
    label = "Playblast"
    exclusive = True

    def __init__(self, controller: "PlayblastController") -> None:
        self._controller = controller

    def grabs(self, event) -> bool:
        return True

    def allows(self, command: str, ctx: RunContext) -> Optional[Refusal]:
        return SILENT

    def handle(self, event) -> Outcome:
        controller = self._controller
        if isinstance(event, KeyPress) and controller.services.bindings.command_for(event.input) == commands.CANCEL:
            controller.close()
        return True

    def cancel(self) -> bool:
        return self._controller.close()

    def commit(self) -> bool:
        return self._controller.close()


class PlayblastController:
    def __init__(self, services, host: PlayblastHost) -> None:
        self.services, self.host = services, host
        self.session: Optional[PlayblastSession] = None
        self.film: Optional[Film] = None
        self.recording = False
        #: the options of the next recording (session state)
        self.subd = True
        self.fine = False
        self.loop = True
        self.count = 0  # the pictures the running recording will have
        self._saved: Optional[dict] = None  # what a recording changed in the view
        self._wanted: Optional[int] = None  # the frame being drawn
        self._requested = False
        self._error: Optional[str] = None
        self._began = 0.0
        self._viewer = None

    # -- reading -------------------------------------------------------------------------------------------------------

    @property
    def active(self) -> bool:
        return self.session is not None

    @property
    def showing(self) -> bool:
        return self.active and not self.recording

    @property
    def lookdev(self) -> bool:
        viewport = self.services.viewport
        return self.services.lookdev.open and viewport is not None and viewport.shading == "lookdev"

    def progress(self) -> tuple[int, int, Optional[float]]:
        """(pictures done, pictures in all, seconds left or None before the first)."""
        done = len(self.film.pictures) if self.film is not None else 0
        left = (time.perf_counter() - self._began) / done * (self.count - done) if done else None
        return done, self.count, left

    def size_text(self) -> str:
        """What the next recording will be: the pictures, and a smaller size when the memory asks for it."""
        settings = self.host.settings()
        count = settings.end - settings.start + 1
        factor = choose_factor(*self.services.viewport_size, count)
        if factor is None:
            return f"{count} Bilder: zu viele"
        return f"{count} Bilder" + ("" if factor == 1 else f" (1/{factor} Größe)")

    def refusal(self) -> Optional[str]:
        services = self.services
        if services.viewport is None:
            return "Playblast: kein Viewport"
        if services.interaction.session is not None:
            return f"Playblast: erst {services.interaction.session.label or 'die laufende Interaktion'} beenden"
        if not self.host.has_animation():
            return "Playblast: die Szene hat keine Animation"
        blocked = self.host.blocked()
        if blocked is not None:
            return blocked
        if not services.viewport.show_faces:
            return "Playblast: die Flächen sind ausgeblendet (Drahtgitter)"
        if services.lookdev.open and services.lookdev.preparing:
            return "Playblast: LookDev bereitet noch seine Shader vor"
        return None

    # -- recording -----------------------------------------------------------------------------------------------------

    def start(self) -> bool:
        """Record the timeline's range (from the strip, or again from the shown playblast)."""
        if self.recording:
            return False
        if self.active:
            self.close(status=None)
        refusal = self.refusal()
        if refusal is not None:
            self.services.status(refusal)
            return False
        services, host = self.services, self.host
        host.pause()
        settings = host.settings()
        subd = services.subdivision
        self._saved = {"frame": host.frame(), "subd": subd.view}
        self.film = Film(settings.start, settings.fps)
        self.film.loop = self.loop
        self.count = settings.end - settings.start + 1
        self._wanted, self._requested, self._error = None, False, None
        self._began = time.perf_counter()
        self.recording = True
        self.session = PlayblastSession(self)
        services.interaction.start(self.session)
        if self.subd and not subd.enabled:
            subd.set_view(VIEW_CAGE)  # its lines are overlays: not in the pictures
        viewport = services.viewport
        viewport.set_backdrop(None)
        viewport.set_outline(None)
        viewport.meshes_only = True
        if self.lookdev:
            services.lookdev.offline = FINE if self.fine else FAST
        services.status(f"Playblast: {self.count} Bilder werden aufgenommen (Esc bricht ab)")
        return True

    def before_sync(self, dt: float) -> None:
        """Once per tick, where the timeline's clock runs."""
        if not self.active:
            return
        film = self.film
        if not self.recording:
            film.tick(dt)
            return
        if self._error is not None:
            self.close(status=self._error)
            return
        done = len(film.pictures)
        if done >= self.count:
            self._finish()
            return
        frame = film.start + done
        if frame != self._wanted:
            self._wanted, self._requested = frame, False
            self.host.set_frame(frame, True)
        elif self.host.frame() != frame:  # a seek of the reference video that was still under way moved the timeline
            self.host.set_frame(frame, True)

    def after_sync(self) -> None:
        """Once per tick after the surfaces, the viewport and the LookDev quality are up to date."""
        if not self.recording or self._requested or self._wanted is None:
            return
        room = self.services.lookdev
        if room.offline == FINE and not room.offline_ready:
            return  # its samples are still being drawn
        self._requested = True
        self.services.viewport.request_capture(self._take)

    def _take(self, rgba) -> None:
        """Inside `Viewport.render()`: store only."""
        film = self.film
        if not self.recording or film is None:
            return
        h, w = rgba.shape[:2]
        try:
            if not film.pictures:
                factor = choose_factor(w, h, self.count)
                if factor is None:
                    self._error = (f"Playblast: {self.count} Bilder sind zu viele für den Speicher (höchstens "
                                   f"{max_frames(w, h)}); Start und Ende enger setzen")
                    return
                film.factor = factor
            picture = pack(rgba, film.factor)
            if film.pictures and picture.shape != film.pictures[0].shape:
                self._error = "Playblast abgebrochen: die Fenstergröße hat sich geändert"
                return
            film.pictures.append(picture)
        except MemoryError:
            self._error = "Playblast abgebrochen: der Speicher reicht nicht; Start und Ende enger setzen"

    def _restore(self) -> None:
        saved, self._saved = self._saved, None
        self.recording = False
        self._wanted = None
        if saved is None:
            return
        services, viewport = self.services, self.services.viewport
        services.lookdev.offline = None
        if viewport is not None:
            viewport.meshes_only = False
            viewport.cancel_capture()
            viewport.set_lookdev_config(None)  # drops the stored frame: it holds the last picture, without the backdrop
        if services.subdivision.view != saved["subd"]:
            services.subdivision.set_view(saved["subd"])
        self.host.push_backdrop()
        self.host.set_frame(saved["frame"], True)

    def _finish(self) -> None:
        took = time.perf_counter() - self._began
        self._restore()
        film = self.film
        film.play()
        smaller = "" if film.factor == 1 else f", Auflösung 1/{film.factor} (Speicher)"
        self.services.status(f"Playblast: {len(film.pictures)} Bilder in {took:.0f} s{smaller} - Esc schließt")

    def close(self, status: Optional[str] = "") -> bool:
        """Cancel a recording or close the shown playblast; its memory is freed. `status` "" = the usual line."""
        if not self.active:
            return False
        cancelled = self.recording
        self._restore()
        self.services.interaction.end(self.session)
        self.session = self.film = None
        if self._viewer is not None:
            self._viewer.release()
            self._viewer = None
        if status is not None:
            self.services.status(status or ("Playblast abgebrochen" if cancelled else "Playblast geschlossen"))
        return True

    # -- showing -------------------------------------------------------------------------------------------------------

    def toggle_play(self) -> None:
        film = self.film
        if self.showing:
            film.pause() if film.playing else film.play()

    def show(self, index: int) -> None:
        if self.showing:
            self.film.show(index)

    def draw(self, width: int, height: int) -> None:
        """The current picture in the window, in place of the viewport's draw (GL current)."""
        if not self.showing:
            return
        if self._viewer is None:
            from viewport.picture_viewer import PictureViewer

            self._viewer = PictureViewer()
        self._viewer.draw(self.film.pictures[self.film.index], self.film.index, width, height)
