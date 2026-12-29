"""„Alles auffrischen“ (AD-053 §21.2): one button brings the Gollum targets and the capture curves up to date after another
frame was picked for an expression. The same steps by hand would be: open „Gesicht zuordnen“, „Neu holen“ per target,
close it, „Neu rechnen“ per capture layer. Texts `PROVISIONAL`.

`start` looks for what is out of date. Out-of-date proposals (`FaceMapRoom.refreshable`: never a kept, sculpted or
hand-bound target) need the open room and its finished build, so the button opens the room when it is closed and closes
it again afterwards; `frame` (once per tick) carries on when the build is done. Then every capture layer that no longer
fits is solved again (`CaptureController.resolve_all`). A room the artist opened stays open, and the capture layers
wait until it is closed (nothing writes the animation while it is open). Targets are one Undo step, each layer another.
"""

from __future__ import annotations

from typing import Callable

LABEL = "Alles auffrischen"


class FaceRefresh:
    def __init__(self, services, face_map, capture, open_room: Callable[[], bool], close_room: Callable) -> None:
        self.services = services
        self.face_map = face_map
        self.capture = capture
        self._open_room, self._close_room = open_room, close_room
        self.waiting = False  # the targets wait for the room's build
        self._opened = False  # the button opened the room (it closes it again)

    def counts(self) -> tuple:
        """(Gollum targets, capture layers) that are out of date and that the button brings up to date."""
        return len(self.face_map.refreshable()), len(self.capture.stale_layers())

    def start(self) -> bool:
        if self.waiting:
            return False
        targets, layers = self.counts()
        if not targets and not layers:
            self.services.status(f"{LABEL}: alles ist auf dem neuesten Stand")
            return False
        if not targets:
            self._solve()
            return True
        self._opened = not self.face_map.open
        if self._opened and not self._open_room():
            self._opened = False
            return False  # the refusal is the status line
        self.waiting = True
        if not self.face_map.ready and not self.face_map.worker.busy:
            self.face_map.request_build()  # open with „Neu anpassen nötig“
        self.services.status(f"{LABEL}: „Gesicht zuordnen“ rechnet, dann kommen {targets} neue Formen …")
        self.frame()
        return True

    def frame(self) -> None:
        """Once per tick, after the room's own tick."""
        if not self.waiting:
            return
        room = self.face_map
        if not room.open:  # closed meanwhile: the artist changed their mind
            self.waiting = self._opened = False
            return
        if not room.ready:
            if not room.worker.busy and room.last_error is not None:
                self._end()
                self.services.status(f"{LABEL}: „Gesicht zuordnen“ konnte nicht rechnen ({room.last_error})")
            return
        names = room.refreshable()
        done = bool(names) and room.propose_character_set(names)
        self._end()
        if done or not names:
            self._solve()

    def _end(self) -> None:
        self.waiting = False
        opened, self._opened = self._opened, False
        if opened:
            self._close_room(None)

    def _solve(self) -> None:
        note = self.services.status_message
        n = self.capture.resolve_all()
        if n and self.face_map.open:
            self.services.status(f"{note} · {n} Aufnahme{'n' if n != 1 else ''} rechnen neu, sobald „Gesicht "
                                 "zuordnen“ zu ist")

    def reset(self) -> None:
        """Another scene."""
        self.waiting = self._opened = False
