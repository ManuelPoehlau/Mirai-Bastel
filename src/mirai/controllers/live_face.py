"""The live performer on Gollum (AD-053 §24, trial Manu 2027-01-02: „Ja, lass uns das ausprobieren“): the tracker's results
move the head's controls directly, to try expressions before a recording. Names and constants `PROVISIONAL`.

- **Nothing is stored.** The values go through the animation controller's own setters as view state (`show_live`): no key,
  no History entry. „Live“ off, a saved scene or an edit puts every control back to what it showed before.
- **Newest only.** Once per tick the newest packet (`capture.live_link`) is solved (`capture.live`) and shown; older ones
  are dropped and counted.
- It ends by itself when the timeline or the video plays, when a morph target's editing view opens and when another
  interaction takes the keys (the Weight Room may stay open, as beside the timeline).
- **Measured** per shown result: the tracker's time, the wait for Mirai's tick, the solve, setting the controls, and the
  age when the next tick begins, which is after the picture was drawn. The phone's own delay comes before all that and
  cannot be seen here. „Messbericht“ writes the numbers (no face geometry) to ``performers/reports/``.

Imports no other controller (AD-027): the `Application` wires the host.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import numpy as np

from ..capture import live, live_link

#: measured with this phone and PC (docs/research/MEDIAPIPE_FACE_TRACKING_FEASIBILITY_2026-12-17.md §12.7)
CAMERA_MS = 156
SILENT_S = 1.0  # no packet for this long: „keine Daten“
SHOWN_S = 2.0  # the window of the numbers in the panel
WHO_S = 0.5  # how often the rig, the targets and the profile are looked up again
KEPT = 20000  # results a report covers at most (about 15 minutes)
WEIGHT = "weight"
PARTS = (("tracker", "Tracking (Bild im PC bis Ergebnis)"), ("wait", "Warten auf Mirai"), ("solve", "Umrechnen auf Gollum"),
         ("apply", "Regler setzen"), ("age", "Bild im PC bis auf dem Bildschirm"))


@dataclass
class LiveHost:
    """The app's side (wired by `Application`)."""

    solve_source: Callable[[], object]  # `capture.SolveSource`, or a German refusal text
    solve_settings: Callable[[], object]
    bindings: Callable[[], tuple]  # (head ObjectId or None, {expression name: LayerId})
    rig: Callable[[], object]
    has_eyes: Callable[[], bool]
    head_ready: Callable[[], bool]
    show: Callable[[dict], None]
    end: Callable[[bool], None]
    playing: Callable[[], bool]  # the timeline or the video plays
    pause: Callable[[], object]
    blocked: Callable[[], Optional[str]]  # a morph view is open
    gaze: Callable[[], object]  # the gaze state (`eye_gaze.GazeState`)
    restore_gaze: Callable[[object], None]
    view: Callable[[], str]  # what the report says about the picture


class LiveFace:
    def __init__(self, services, host: LiveHost) -> None:
        self.services = services
        self.host = host
        self.port = live_link.PORT
        self.level = live.LIGHT
        self.receiver: Optional[live_link.Receiver] = None
        self.solve: Optional[live.LiveSolve] = None
        self.packet: Optional[live_link.Packet] = None  # the newest one
        self._gaze = None
        self._who: Optional[live.Character] = None
        self._who_at = 0.0
        self._source: tuple = ()
        self._came = 0.0  # when the newest packet came
        self._open: Optional[list] = None  # the shown result whose picture is not drawn yet
        self._rows: deque = deque(maxlen=KEPT)  # (shown at, tracker, wait, solve, apply, age) in s
        self._last_number: Optional[int] = None
        self.dropped = 0

    # -- on and off ------------------------------------------------------------------------------------------------------

    @property
    def on(self) -> bool:
        return self.receiver is not None

    def start(self) -> bool:
        status = self.services.status
        if self.on:
            return True
        reason = self._refusal()
        if reason is not None:
            status(f"Live: {reason}")
            return False
        source = self.host.solve_source()
        if isinstance(source, str):
            status(f"Live: {source}")
            return False
        try:
            self.receiver = live_link.Receiver(self.port)
        except OSError as exc:
            status(f"Live: der Anschluss {self.port} ist belegt - läuft Mirai zweimal? ({exc.strerror or exc})")
            return False
        self.host.pause()
        self._gaze = self.host.gaze()
        self.packet, self._open, self._last_number, self.dropped = None, None, None, 0
        self._rows.clear()
        self._look_up(source)
        status("Live an: „Live auf Gollum.bat“ starten, dann eine Sekunde neutral auf den Bildschirm schauen")
        return True

    def stop(self, reason: str = "", restore: bool = True) -> bool:
        if not self.on:
            return False
        self.receiver.close()
        self.receiver = self.solve = self._who = self._open = None
        self.host.end(restore)
        if restore and self._gaze is not None:
            self.host.restore_gaze(self._gaze)
        self._gaze = None
        self.services.status("Live aus" + (f": {reason}" if reason else "") + " - Gollum steht wieder wie vorher")
        return True

    def reset(self) -> None:
        """A new scene: nothing to put back."""
        self.stop("neue Szene", restore=False)

    def _refusal(self) -> Optional[str]:
        owner = self.services.interaction_owner
        if owner is not None and owner != WEIGHT:
            return f"nicht während der {owner}-Interaktion"
        return self.host.blocked()

    def ask_neutral(self) -> bool:
        if self.solve is None:
            return False
        self.solve.ask_neutral()
        self.services.status("Live: eine Sekunde neutral auf den Bildschirm schauen")
        return True

    def set_level(self, level: str) -> bool:
        if level not in live.LEVELS:
            raise ValueError(level)
        self.level = level
        if self.solve is not None:
            self.solve.set_level(level)
        return True

    # -- each tick -------------------------------------------------------------------------------------------------------

    def _look_up(self, source=None) -> None:
        """The profile, the targets and the rig as they are now."""
        host = self.host
        self._who_at = time.perf_counter()
        source = host.solve_source() if source is None else source
        if isinstance(source, str):
            return  # the profile was closed: the one in use stays
        settings = host.solve_settings()
        key = (source.profile.content_sha256, source.names, settings)
        if self.solve is None or key != self._source:
            old = self.solve
            self.solve = live.LiveSolve(source.profile, source.names, settings, self.level)
            if old is not None and old.neutral is not None:
                self.solve.neutral, self.solve._asked = old.neutral, None
            self._source = key
        head, bound = host.bindings()
        self._who = live.Character(host.rig(), head, dict(bound), host.has_eyes(), host.head_ready())

    def frame(self) -> None:
        """Once per tick; off = one check."""
        if self.receiver is None:
            return
        now = time.perf_counter()
        if self._open is not None:  # the last result's picture is drawn by now
            row, arrived = self._open
            self._rows.append((*row, now - arrived))
            self._open = None
        reason = "die Zeitleiste spielt" if self.host.playing() else self._refusal()
        if reason is not None:
            self.stop(reason)
            return
        if self.services.weight_stroking:
            return  # the stroke's surface is frozen at its press
        packet = self.receiver.newest()
        if packet is None:
            return
        self._came, self.packet = now, packet
        last, self._last_number = self._last_number, packet.number
        if last is not None and packet.number > last:
            self.dropped += packet.number - last - 1
        if now - self._who_at > WHO_S:
            self._look_up()
        values = self.solve.values(packet, self._who)
        solved = time.perf_counter()
        if not values:
            return
        self.host.show(values)
        done = time.perf_counter()
        self._open = ((now, packet.sent_s - packet.arrived_s, now - packet.sent_s, solved - now, done - solved),
                      packet.arrived_s)

    # -- what it did -----------------------------------------------------------------------------------------------------

    @property
    def silent(self) -> bool:
        return self.packet is None or time.perf_counter() - self._came > SILENT_S

    def numbers(self, seconds: Optional[float] = SHOWN_S) -> Optional[dict]:
        """{"fps", part: (median, p95) ms} over the last `seconds` (None = the whole session), None without results."""
        rows = list(self._rows)
        if seconds is not None:
            since = time.perf_counter() - seconds
            rows = [r for r in rows if r[0] >= since]
        if len(rows) < 3:
            return None
        a = np.array(rows)
        steps = np.diff(a[:, 0])
        out = {"fps": 1.0 / float(np.mean(steps[steps < SILENT_S])) if (steps < SILENT_S).any() else 0.0, "n": len(rows)}
        for k, (key, _label) in enumerate(PARTS, start=1):
            out[key] = tuple(1000.0 * float(v) for v in np.percentile(a[:, k], (50, 95)))
        return out

    def write_report(self, folder: Optional[Path] = None) -> Optional[Path]:
        from ..performer import profile as pf
        from ..performer import report

        found = self.numbers(None)
        if found is None:
            self.services.status("Live-Messbericht: noch keine Ergebnisse gemessen")
            return None
        received = found["n"] + self.dropped
        size = "?" if self.packet is None else "{}x{}".format(*self.packet.resolution)
        lines = [f"Live-Messbericht - {time.strftime('%d.%m.%Y %H:%M')}", f"Ansicht: {self.host.view()}",
                 f"Glätten: {self.level}, Bildgröße {size}", "",
                 f"Gezeigt: {found['n']} Ergebnisse, {found['fps']:.1f} pro Sekunde",
                 f"Übersprungen: {self.dropped} von {received} (Mirai war noch beim Bild davor)", "",
                 "Millisekunden: Mitte / langsamste 5 %"]
        lines += [f"  {label}: {found[key][0]:.0f} / {found[key][1]:.0f}" for key, label in PARTS]
        lines += ["", f"Dazu kommt das Handy selbst (Kamera bis PC), am 17.12.2026 mit etwa {CAMERA_MS} ms gemessen.",
                  f"Gesamt also etwa {found['age'][0] + CAMERA_MS:.0f} ms."]
        try:
            path = report.write(pf.PERFORMER_DIR if folder is None else Path(folder), "live", "\n".join(lines) + "\n",
                                "Messbericht")
        except OSError as exc:
            self.services.status(f"Live-Messbericht nicht geschrieben ({exc.strerror or exc})")
            return None
        self.services.status(f"Live-Messbericht: performers/{report.REPORT_DIR}/{path.name}")
        return path
