"""The photo marks tool „Merkpunkte setzen“ (AD-042 §20.3, M5a = audit roadmap L3; texts and look `PROVISIONAL`).

A session in the interaction slot (AD-027), like the bone chain: `owner "likeness_marks"`, not exclusive, started from
the panel (no key until „Taste passt“). It runs in the camera view only (`Application.leave_camera_view` ends it, so a
fixed camera's navigation, the SPACE row, a scene load or the Eye Lab end it cleanly) and may switch cameras
(`Application.likeness_refusal` lets it through): it always works on the camera looked through.

- **It grabs** the plain LMB press (no modifier: Alt+LMB orbit / pan, Shift / Ctrl clicks go on as they were), the raw
  drag steps and the raw release of a press it took, hover, leave and Shift / Ctrl / Alt changes (for the hover look).
- **A press** within `likeness_marks.PICK_PX` of a mark takes that mark (the nearest); otherwise on the photo it
  places the panel's current name there (an existing mark of that name moves); off the photo or without a name it is
  refused with a status line. While the button is down the taken mark follows the pointer (clamped to the photo).
- **The release** of a press that placed a new mark moves the current name on to the next name without a mark on this
  photo, so a row of points is click, click, click.
- **Esc** while a mark is held puts it back (a new one is removed); otherwise Esc ends the tool. No Undo (audit E2 = A,
  Manu 2026-12-09: „Wie die Kameras (ohne Strg+Z)“).
- **The click target** (AD-042 §21.6, M5b; the panel's „Klick auf: Foto · Modell“, `LikenessSession.mark_target`): with
  `model` the same press / drag / release / Esc work on the **model points** instead - a press near a drawn model point
  takes it, else on the edit object's surface it places the current name there (`LikenessRoom.place_model_point_at`),
  a held point slides along the surface under the pointer, and the release of a new one moves on to the next name
  without a model point. Placing or dragging a point clears its `tracked` flag. Each target only takes its own points.
- **`allows`**: Cancel, Undo / Redo (they do not touch marks), navigation, the display and look keys and the window
  keys; everything else is refused silently - no tool runs underneath.
"""

from __future__ import annotations

from typing import Optional

from .. import likeness_marks as marks_math
from .. import likeness_points as points_math
from ..interaction import commands
from ..interaction.session import (
    PASS,
    SILENT,
    Drag,
    Hover,
    Leave,
    Modifiers,
    Outcome,
    Press,
    Refusal,
    Release,
    RunContext,
)

OWNER = "likeness_marks"

MARKS_ALLOWS = frozenset(
    {
        commands.CANCEL,
        commands.UNDO,
        commands.REDO,
        commands.ORBIT,
        commands.PAN,
        commands.ZOOM,
        commands.TOGGLE_ORTHO,
        *commands.DISPLAY_COMMANDS,
        *commands.LOOK_COMMANDS,
        *commands.WINDOW_COMMANDS,
    }
)


class PhotoMarksSession:
    owner = OWNER
    label = "Merkpunkte"
    exclusive = False

    def __init__(self, room, end) -> None:
        self.room = room
        self.services = room.services
        self._end = end  # `Application`'s: leaves the slot
        self.pressed = False  # the LMB press is ours until its release
        self.held: Optional[str] = None  # the mark following the pointer
        self.held_before: Optional[tuple[float, float]] = None  # its place before the press, None = new
        self.placed = False  # the press placed the current name (the release moves on to the next name)
        self.hover: Optional[str] = None
        self.held_target = points_math.PHOTO  # what the held name is: a photo mark or a model point (§21.6)

    # -- the slot protocol ---------------------------------------------------------------------------

    def grabs(self, event) -> bool:
        if isinstance(event, Press):
            inp = event.input
            return inp.kind == "mouse" and inp.value == "LEFT" and not self.pressed and not inp.modifiers
        if isinstance(event, Drag):
            return event.command is None and self.pressed
        if isinstance(event, Release):
            return event.raw and self.pressed and event.button == "LEFT"
        return isinstance(event, (Hover, Leave, Modifiers))

    def allows(self, command: str, ctx: RunContext) -> Optional[Refusal]:
        return None if command in MARKS_ALLOWS else SILENT

    def handle(self, event) -> Outcome:
        if not self.grabs(event):
            return PASS
        if isinstance(event, Press):
            x, y = (event.x, event.y) if event.x is not None else (self.services.cursor or (None, None))
            self.pressed = True
            if x is not None:
                self.press(x, y)
            return True
        if isinstance(event, Drag):
            cursor = self.services.cursor
            if self.held is not None and cursor is not None:
                self.follow(*cursor)
            return False
        if isinstance(event, Release):
            if self.held is not None:
                self.follow(event.x, event.y)
            return self.release()
        if isinstance(event, Hover):
            return False if self.pressed else self._set_hover(self._under(event.x, event.y))
        if isinstance(event, Modifiers):
            return False
        return False if self.pressed else self._set_hover(None)  # Leave

    def cancel(self) -> bool:
        """Esc: a held mark goes back where it was (a new one is removed); otherwise the tool ends."""
        name = self._revert()
        if name is not None:
            self.services.status(f"Merkpunkt ›{name}‹: zurück")
            return True
        return self.end()

    def commit(self) -> bool:
        return self.end()

    def end(self, quiet: bool = False) -> bool:
        """The tool leaves the slot; a mark still held goes back first."""
        self._revert()
        self.hover = None
        self.pressed = False
        self._end(self)
        if not quiet:
            self.services.status("Merkpunkte: fertig")
        return True

    def _revert(self) -> Optional[str]:
        name, before = self.held, self.held_before
        if name is None:
            return None
        self.held = self.held_before = None
        self.placed = False
        if self.held_target == points_math.MODEL:
            points = self.room.session.model_points
            if before is None:
                points.pop(name, None)
            else:
                points[name] = before
            return name
        index = self._index()
        if index is not None:
            marks = self.room.session.cameras[index].marks
            if before is None:
                marks.pop(name, None)
            else:
                marks[name] = before
        return name

    @property
    def target(self) -> str:
        return self.room.session.mark_target

    def target_changed(self) -> None:
        """The panel switched the click target: nothing is hovered any more (a held name cannot exist - the panel is
        not reachable while the button is down)."""
        self.hover = None

    # -- the work ------------------------------------------------------------------------------------

    def _index(self) -> Optional[int]:
        view = self.room.session.view
        return None if view is None else view.index

    def _under(self, x: float, y: float) -> Optional[str]:
        if self.target == points_math.MODEL:
            return marks_math.nearest(self.room.model_point_px(), x, y)
        index = self._index()
        if index is None:
            return None
        return marks_math.nearest(self.room.mark_points(index), x, y)

    def _set_hover(self, name: Optional[str]) -> bool:
        changed = name != self.hover
        self.hover = name
        return changed

    def press(self, x: float, y: float) -> bool:
        if self.target == points_math.MODEL:
            return self._press_model(x, y)
        self.held_target = points_math.PHOTO
        room, session, services = self.room, self.room.session, self.services
        index = self._index()
        if index is None:
            return False
        cam = session.cameras[index]
        if cam.photo is None:
            services.status("Merkpunkte: diese Kamera hat kein Foto")
            return False
        taken = marks_math.nearest(room.mark_points(index), x, y)
        if taken is not None:
            self.held, self.held_before, self.placed = taken, cam.marks[taken], False  # the next name stays
            services.status(f"Merkpunkt ›{taken}‹: ziehen (Esc = zurück)")
            return True
        name = session.mark_current
        if name is None:
            services.status("Merkpunkte: erst im Panel einen Namen wählen")
            return False
        uv = room.uv_at(index, x, y)
        if uv is None or not marks_math.inside(*uv):
            services.status("Merkpunkte: der Klick liegt nicht auf dem Foto")
            return False
        self.held, self.held_before, self.placed = name, cam.marks.get(name), True
        room.place_mark(index, name, *uv)
        return True

    def _press_model(self, x: float, y: float) -> bool:
        """AD-042 §21.6: a press with the click target „Modell“."""
        room, session, services = self.room, self.room.session, self.services
        self.held_target = points_math.MODEL
        refusal = room.model_refusal()
        if refusal is not None:
            services.status(refusal)
            return False
        taken = marks_math.nearest(room.model_point_px(), x, y)
        if taken is not None:
            before = session.model_points[taken]
            self.held, self.held_before, self.placed = taken, before, False
            services.status(f"Modellpunkt ›{taken}‹: ziehen (Esc = zurück)")
            return True
        name = session.mark_current
        if name is None:
            services.status("Modellpunkte: erst im Panel einen Namen wählen")
            return False
        hit = room.model_hit(x, y)
        if hit is None:
            services.status("Modellpunkte: der Klick liegt nicht auf dem Modell")
            return False
        self.held, self.held_before, self.placed = name, session.model_points.get(name), True
        room.place_model_point(name, services.scene.edit_object_id, hit[1])
        return True

    def follow(self, x: float, y: float) -> None:
        if self.held is not None and self.held_target == points_math.MODEL:
            hit = self.room.model_hit(x, y)  # off the surface the point stays where it was
            if hit is not None:
                self.room.place_model_point(self.held, self.services.scene.edit_object_id, hit[1])
            return
        index = self._index()
        if index is None or self.held is None:
            return
        uv = self.room.uv_at(index, x, y)
        if uv is None:
            return
        u, v = (min(1.0, max(0.0, c)) for c in uv)
        self.room.place_mark(index, self.held, u, v)

    def release(self) -> bool:
        self.pressed = False
        name, placed = self.held, self.placed
        self.held = self.held_before = None
        self.placed = False
        if name is None:
            return False
        session = self.room.session
        index = self._index()
        if self.held_target == points_math.MODEL:
            point = session.model_points.get(name)
            if point is not None:
                point.tracked = False  # placed or dragged by hand: looked at (§21.5)
            if placed:
                nxt = marks_math.next_unset(session.mark_names, session.model_points, name)
                session.mark_current = nxt
                following = f"nächster: ›{nxt}‹" if nxt is not None else "alle Namen haben einen Modellpunkt"
                self.services.status(f"Modellpunkt ›{name}‹ gesetzt · {following}")
            else:
                self.services.status(f"Modellpunkt ›{name}‹ verschoben")
        elif placed and index is not None:
            nxt = marks_math.next_unset(session.mark_names, session.cameras[index].marks, name)
            session.mark_current = nxt
            following = f"nächster: ›{nxt}‹" if nxt is not None else "alle Namen gesetzt"
            self.services.status(f"Merkpunkt ›{name}‹ gesetzt · {following}")
        else:
            self.services.status(f"Merkpunkt ›{name}‹ verschoben")
        self.hover = name
        return True

    def hint(self) -> str:
        current = self.room.session.mark_current
        what = f"›{current}‹" if current is not None else "erst einen Namen im Panel wählen"
        if self.target == points_math.MODEL:
            return f"Modellpunkte: Klick aufs Modell setzt {what} · Punkt ziehen verschiebt · Esc = fertig"
        return f"Merkpunkte: Klick aufs Foto setzt {what} · Punkt ziehen verschiebt · Esc = fertig"
