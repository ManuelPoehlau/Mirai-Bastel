"""BrushModeController (Brush Mode M1, Manu 2026-11-29; every default `PROVISIONAL`): the Brush Mode's session in the slot,
the per-brush settings and the stroke.

**Input (Manu 2026-11-30, reverses the first rule of 2026-11-29 "no mouse button"): LMB drag = the stroke.** In the mode the
plain LMB (Ctrl and Shift allowed) pressed on the surface and dragged dabs with the *active* brush, the release commits one History
entry. **P / I / S / R only choose the brush** (a key press, no stroke; Ctrl+P / Ctrl+I choose too); Shift is Smooth (below); Ctrl, read per dab, turns
Inflate / Pinch around (Deflate / Spread). Smooth / Relax / Inflate / Pinch are the four brushes (`BRUSHES`); the dab maths
are `topology.smooth_stroke` (unchanged), the Soft field around the hit face is the sticky Soft curve / metric / flow with the
*brush's own* radius.

- **Session** (`BrushModeSession`, owner "brush", exclusive like the Knife): it resolves the brush context itself (the brush
  keys), its `allows` alone answers `can_run` (`BRUSH_ALLOWS`: camera, Undo / Redo between strokes, display, symmetry, the Soft
  keys, mask, SubD and the morph weight hold; transforms, topology and the mode switches are refused silently). The SubD (V)
  and morph (N) keys stay reachable: the session resolves only the brush keys, everything else goes the normal key path.
- **Stroke** (`BrushStroke`, a `GestureSession` held by the session, not in the slot): armed by the LMB press (a change
  journal, the selection snapshot; the symmetry pairing is built at the first dab, so a click costs nothing), it dabs once the
  pointer travelled about one spacing (the first dab sits where the press was) and then every `SPACING` x the brush radius
  on screen along the drag. A click without enough travel changes nothing and records nothing. No plan and no selection are
  needed; the selection is not limited by a stroke.
- **Interruptions:** the pointer leaving the window (`Leave`) breaks the line; a camera change resets the last dab
  (`camera_changed`); losing the window's focus commits what is drawn (`focus_lost`); brush keys are ignored while the
  button is down; Undo / Redo / the symmetry cycle are refused while it is down and run between strokes; **Esc** during a stroke
  rolls it back exactly and *latches* the button until it is released, idle it leaves the mode. A drag that began in the
  viewport stays with the viewport over a panel (the gui layer's rule), a press on a panel never starts a stroke.
- **Shift = Smooth** (Manu 2026-11-30): Shift held at the press makes that stroke a Smooth stroke whatever the active brush
  is (its own radius and strength); the ring shows it while Shift is held.
- **Viewport buttons without Alt** other than the stroke (RMB, MMB, Shift+LMB ...) are inert, with their drag and release; the
  camera chords (Alt+LMB orbit, Alt+Shift+LMB pan) and the plain wheel (zoom) stay.
- **Wheel in the mode:** Shift+wheel = the active brush's radius, Alt+wheel = its strength (Paint / Weight Room convention).
  Outside the mode Shift+wheel still edits the Soft radius.
- **Settings** (`BrushModeSettings`, frozen, session only, not saved): per brush a radius step (the Soft radius table, percent
  of the bounding radius) and a strength (`STRENGTH_STEPS_PERCENT`, 100 % = the constants of `topology.smooth_stroke`; the
  scale is to be finetuned). The *active* brush (`editing`) is the one the panel and the wheel edit and the stroke uses; the
  last key used or the panel legend sets it.
- **Display:** the ring on the drawn surface under the cursor, always on while the mode runs (outer = the radius, inner = the
  radius where the influence is half; dashed while Ctrl turns Inflate / Pinch around; the mirror ring dim under symmetry).
  The Soft bands and the selection hover are hidden (`Application`).
"""

from __future__ import annotations

import dataclasses
import math
import time
from typing import Optional

from core.mesh import MeshChange
from core.operations import MeshDeltaCommand

from ..interaction import commands
from ..interaction.input import BRUSH_CONTEXT
from ..interaction.session import (
    PASS,
    SILENT,
    Drag,
    Hover,
    KeyPress,
    KeyRelease,
    Leave,
    Modifiers,
    Motion,
    Outcome,
    Press,
    Refusal,
    Release,
    RunContext,
    Wheel,
)
from ..morph_isolate import REVERT_DAB_AMOUNT, revert_dab
from ..mesh_geometry import circle_segments, mesh_center_and_radius
from ..soft_selection import RADIUS_STEPS_PERCENT, SoftSettings, SoftSymmetryRefusal, world_radius_for
from ..soft_selection.influence import curve_shape
from ..subdivision import SUBD_COMMANDS
from ..symmetry import mirror_position
from ..symmetry_coordination import symmetry_pairing
from ..topology.inflate_pinch import DeformRefused
from ..topology.offset_build import face_normal
from ..topology.smooth import SmoothRefused
from ..topology.smooth_stroke import (
    DAB_AMOUNT,
    MAX_DABS_PER_EVENT,
    MIN_SPACING_PX,
    SPACING,
    TANGENT_SMOOTHING,
    StrokeDirection,
    dab as smooth_dab,
    inflate_dab,
    pinch_dab,
)
from ..viewport.picking import face_hit_position
from .gestures import GestureSession
from .services import AppServices
from viewport.overlay import TOOL_ACTIVE_LAYER, TOOL_MIRROR_DIM_LAYER, TOOL_PREVIEW_LAYER

SESSION_OWNER = "brush"

#: PROVISIONAL: the time one frame may spend on a stroke's dabs when the window coalesces input (`coalesce_input`): at least
#: one dab per frame always runs, the rest of the way to the pointer is dabbed in the next frames (the stroke trails the
#: pointer under load instead of the frame rate dropping, as the Paint Room's stamp queue).
FRAME_BUDGET_S = 0.008
_UNSET = object()


@dataclasses.dataclass(frozen=True)
class Brush:
    """One brush of the mode: its key, its command in the `brush` context, the classic command whose label and gates it
    shares (`stroke_command`), and what Ctrl turns it into (None = nothing)."""

    id: str
    key: str
    command: str
    stroke_command: str
    label: str
    inverted_label: Optional[str] = None

    @property
    def invertible(self) -> bool:
        return self.inverted_label is not None


#: The legend order of the panel (P Pinch, I Inflate, S Smooth, R Relax).
BRUSHES: tuple[Brush, ...] = (
    Brush("pinch", "P", commands.BRUSH_PINCH, commands.PINCH, "Pinch", "Spread"),
    Brush("inflate", "I", commands.BRUSH_INFLATE, commands.INFLATE, "Inflate", "Deflate"),
    Brush("smooth", "S", commands.BRUSH_SMOOTH, commands.SMOOTH, "Smooth"),
    Brush("relax", "R", commands.BRUSH_RELAX, commands.RELAX, "Relax"),
    # Revert (2026-12-06): gated like Smooth (position-only), writes towards the base of a morph target's editing view
    Brush("revert", "B", commands.BRUSH_REVERT, commands.SMOOTH, "Revert"),
)
BRUSH_BY_ID = {brush.id: brush for brush in BRUSHES}
BRUSH_BY_COMMAND = {brush.command: brush for brush in BRUSHES}

#: PROVISIONAL: strength steps in percent of today's constants (`smooth_stroke.DAB_AMOUNT`, `INFLATE_DAB_FRACTION`,
#: `PINCH_DAB_AMOUNT`); 100 = the constant. Alt+wheel and the panel step along it; the scale gets finetuned later (Manu).
STRENGTH_STEPS_PERCENT: tuple[int, ...] = (10, 25, 50, 75, 100, 125, 150, 200, 300)
DEFAULT_STRENGTH_STEP = STRENGTH_STEPS_PERCENT.index(100)
#: PROVISIONAL: every brush starts at 10 % of the bounding radius (the Soft table's step).
DEFAULT_RADIUS_STEP = RADIUS_STEPS_PERCENT.index(10)

#: What the mode lets through (module docstring); its keys never ask, the session resolves them itself.
BRUSH_ALLOWS = frozenset(
    {
        commands.CANCEL,
        commands.UNDO,
        commands.REDO,
        commands.BRUSH_MODE_TOGGLE,
        *commands.BRUSH_COMMANDS,
        commands.TOGGLE_ORTHO,
        commands.SYMMETRY_CYCLE,
        commands.SOFT_TOGGLE,
        commands.SOFT_CURVE_CYCLE,
        commands.SOFT_METRIC_CYCLE,
        commands.SOFT_CURVE_SHAPE_ROUNDER,
        commands.SOFT_CURVE_SHAPE_SHARPER,
        commands.SOFT_FLOW_LOOP,
        commands.SOFT_FLOW_RING,
        commands.MORPH_WEIGHT_DRAG,
        *commands.MASK_COMMANDS,
        *commands.DISPLAY_COMMANDS,
        *commands.LOOK_COMMANDS,
        *SUBD_COMMANDS,
    }
)
#: Refused while the stroke button is down: History steps (the stroke's journal), the plane the mirrored dab reads, the mask a dab
#: reads, the shown surface a dab is picked on, and a hold key's motion.
_NOT_WHILE_HELD = frozenset(
    {commands.UNDO, commands.REDO, commands.SYMMETRY_CYCLE, commands.MORPH_WEIGHT_DRAG, *commands.MASK_COMMANDS,
     *SUBD_COMMANDS}
)


@dataclasses.dataclass(frozen=True)
class BrushModeSettings:
    """One brush's settings (`SoftSettings` style: frozen, `with_` copies, clamped). `radius_step` indexes
    `soft_selection.RADIUS_STEPS_PERCENT` (percent of the bounding radius), `strength_step` `STRENGTH_STEPS_PERCENT`.
    Session state: not saved, no Undo step. (Not `paint.brush.BrushSettings`, the Paint Room's brush.)"""

    radius_step: int = DEFAULT_RADIUS_STEP
    strength_step: int = DEFAULT_STRENGTH_STEP

    def __post_init__(self) -> None:
        if not 0 <= self.radius_step < len(RADIUS_STEPS_PERCENT):
            raise ValueError(f"radius_step out of range: {self.radius_step!r}")
        if not 0 <= self.strength_step < len(STRENGTH_STEPS_PERCENT):
            raise ValueError(f"strength_step out of range: {self.strength_step!r}")

    @property
    def radius_percent(self) -> int:
        return RADIUS_STEPS_PERCENT[self.radius_step]

    @property
    def strength_percent(self) -> int:
        return STRENGTH_STEPS_PERCENT[self.strength_step]

    @property
    def strength(self) -> float:
        """The multiplier of today's constant (1.0 = 100 %)."""
        return self.strength_percent / 100.0

    def world_radius(self, bounding_radius: float) -> float:
        return world_radius_for(bounding_radius, self.radius_step)

    def with_(self, **changes) -> "BrushModeSettings":
        """A copy with `radius_step` / `strength_step` changed (clamped into their lists)."""
        unknown = set(changes) - {"radius_step", "strength_step"}
        if unknown:
            raise ValueError(f"unknown brush setting: {sorted(unknown)}")
        for name, size in (("radius_step", len(RADIUS_STEPS_PERCENT)), ("strength_step", len(STRENGTH_STEPS_PERCENT))):
            if name in changes:
                changes[name] = max(0, min(int(changes[name]), size - 1))
        return dataclasses.replace(self, **changes)

    def stepped(self, name: str, delta: int) -> "BrushModeSettings":
        return self.with_(**{name: getattr(self, name) + delta})


def inner_fraction(soft: SoftSettings) -> float:
    """Where the influence of `soft`'s curve is half, as a share of the radius from the centre (the inner ring): the curve
    maps t = 1 at the centre .. 0 at the radius to the weight, so this is `1 - t` with `curve(t) = 0.5`."""
    curve = curve_shape(soft.curve, soft.curve_power)
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        if curve(mid) < 0.5:
            lo = mid
        else:
            hi = mid
    return 1.0 - 0.5 * (lo + hi)


class BrushStroke(GestureSession):
    """One brush stroke: a `GestureSession` the Brush Mode session holds (it never enters the slot - the mode's session is
    the slot's), armed by the LMB press and ended by its release, Esc or the focus loss. The hit, spacing, dab and ring logic
    of the former `SmoothGesture` stroke, driven by absolute pointer positions (`move`)."""

    def __init__(self, mode: "BrushModeController", brush: Brush, key: str, anchor) -> None:
        super().__init__(mode.gestures, brush.stroke_command, key, (), (anchor, True))
        self.mode = mode
        self.brush = brush
        self.before: MeshChange | None = None
        self.selection_before: tuple | None = None
        #: the last dab's screen point (the line's reference); None = the line is broken (no point to measure from yet)
        self.last: tuple[float, float] | None = None if anchor is None else (float(anchor[0]), float(anchor[1]))
        #: the pointer travelled one spacing: the stroke exists (before that: a tap, nothing is written)
        self.started = False
        self.moved: set = set()
        self.dabs = 0
        self.skipped: str | None = None
        #: Pinch: the direction tracker, and the first hit still waiting for a direction `(face, point)`
        self.direction: StrokeDirection | None = None
        self.pending: tuple | None = None
        self.pairing = None
        self._paired = False

    @property
    def label(self) -> str:
        return self.brush.label  # Revert shares Smooth's gates, not its name

    # -- arming and ending ---------------------------------------------------------------------------------------

    def begin(self) -> None:
        services = self.services
        self.before = services.scene.mesh.begin_change()
        self.selection_before = services.selection_snapshot()

    @property
    def running(self) -> bool:
        return self.before is not None

    def commit(self) -> bool:
        """The button went up: one History entry when the stroke wrote something; a click (no travel) records nothing."""
        services = self.services
        before, self.before = self.before, None
        if before is None:
            return False
        mesh = services.scene.mesh
        if not self.started:
            mesh.release_change(before)
            return False
        label = f"{self.label} stroke"
        delta = mesh.end_change(before)
        if delta.empty:
            services.status(self.skipped or f"{label}: no change")
            return False
        services.history.push(MeshDeltaCommand(mesh=mesh, delta=delta, description=label))
        services.record_selection_history(self.selection_before)
        note = f" - skipped where {self.skipped}" if self.skipped else ""
        services.commit_status(f"{label} committed ({self.dabs} dabs){note}")
        return True

    def cancel(self) -> bool:
        """Esc: the exact state from before the press, no History entry."""
        services = self.services
        before, self.before = self.before, None
        if before is None:
            return False
        mesh = services.scene.mesh
        if not self.started:
            mesh.release_change(before)
            return False
        mesh.rollback_change(before)
        services.invalidate_picks()
        services.notify_vertices_moved(self.moved)
        services.status(f"{self.label} stroke cancelled")
        return True

    # GestureSession's abstract members: the stroke has no dial, its ends are `commit` / `cancel`.
    def step(self, dx: float, dy: float) -> bool:
        return False

    def release(self) -> None:
        self.commit()

    def abort(self) -> None:
        self.cancel()

    # -- the path ------------------------------------------------------------------------------------------------

    def break_line(self) -> None:
        """The pointer left the surface of the window (a panel, the window edge) or the camera moved: the next point
        starts a new line, nothing is dabbed across the gap."""
        self.last = None

    def move(self, x: float, y: float, deadline: float | None = None) -> bool:
        """The pointer is at (x, y): dab every spacing along the way from the last dab (the Paint Room's Phase 2 rule). Before
        the first dab one spacing of travel is needed; the first dab sits where the press was. All hits of this call are picked
        *first*, from the surface as it stood before its dabs (one GPU ID render per call, not one per dab; a dab moves the
        surface by a fraction of the radius), then the dabs run; with a `deadline` (`time.perf_counter`) they stop after the
        first dab past it. True = the way to (x, y) is done (the caller drops its goal), False = call again next frame."""
        if self.before is None:
            return True
        mode = self.mode
        if self.last is None:
            self.last = (x, y)  # a new reference point (the first motion, or after a break)
            mode.show_ring(x, y, self.brush)
            return True
        lx, ly = self.last
        distance = math.hypot(x - lx, y - ly)
        hit = mode.hit_at(x, y)
        spacing = max(MIN_SPACING_PX, SPACING * mode.screen_radius(hit[1], self.brush)) if hit else 4.0 * MIN_SPACING_PX
        if not self.started and distance < spacing:
            mode.show_ring(x, y, self.brush, hit)
            return True
        first = None
        if not self.started:
            first = mode.hit_at(lx, ly)
        samples = []
        capped = False
        count = int(distance // spacing)
        if count > 0:
            capped = count > MAX_DABS_PER_EVENT
            count = min(count, MAX_DABS_PER_EVENT)
            for i in range(1, count + 1):
                t = i / count if capped else i * spacing / distance
                sx, sy = lx + (x - lx) * t, ly + (y - ly) * t
                samples.append((sx, sy, mode.hit_at(sx, sy)))
        mode.show_ring(x, y, self.brush, hit)  # still the same ID buffer: no second render
        if not self.started:
            self.started = True
            if first is not None:
                self._dab(first)
        done = True
        for index, (sx, sy, sample) in enumerate(samples):
            if sample is not None:
                self._dab(sample)
            self.last = (sx, sy)
            if deadline is not None and index + 1 < len(samples) and time.perf_counter() > deadline:
                done = False  # the rest of the way waits for the next frame
                break
        if done and capped:
            self.last = (x, y)
        return done

    # -- one dab -------------------------------------------------------------------------------------------------

    def _ensure_pairing(self) -> None:
        if not self._paired:  # per stroke, at the first dab (a tap or a stroke with no hit never pays for it)
            self._paired = True
            self.pairing = symmetry_pairing(self.services.scene.mesh)

    def _dab(self, hit) -> None:
        """One dab at `hit` = `(face, point)`. Ctrl (live, also mid-stroke) turns Inflate / Pinch around."""
        services = self.services
        mesh = services.scene.mesh
        face, point = hit
        brush = self.brush
        seeds = mesh.face_vertices(face)
        soft = self.mode.dab_soft(brush)
        strength = self.mode.settings[brush.id].strength
        mask = services.mask_values(seeds)
        sign = -1.0 if (brush.invertible and services.modifiers[1]) else 1.0
        dabs = 1
        try:
            self._ensure_pairing()
            if brush.id in ("smooth", "relax"):
                moved = smooth_dab(mesh, seeds, soft, relax=brush.id == "relax", pairing=self.pairing, mask=mask,
                                   amount=DAB_AMOUNT * strength, pinned=services.smooth_pinned())
            elif brush.id == "revert":
                base = services.morph_base_mesh
                if base is None:
                    return
                moved = revert_dab(mesh, base, seeds, soft, pairing=self.pairing, mask=mask,
                                   amount=REVERT_DAB_AMOUNT * strength)
            elif brush.id == "inflate":
                moved = inflate_dab(mesh, seeds, soft, sign=sign, pairing=self.pairing, mask=mask, strength=strength)
            else:
                moved, dabs = self._pinch_dabs(face, point, soft, sign, strength)
        except (SmoothRefused, DeformRefused, SoftSymmetryRefusal) as exc:
            if self.skipped is None:
                self.skipped = str(exc)
                services.status(f"{self.label} stroke: dab skipped - {exc}")
            return
        self.dabs += dabs
        self.moved |= moved
        services.invalidate_picks()
        services.notify_vertices_moved(moved)

    def _pinch_dabs(self, face, point, soft, sign: float, strength: float):
        """The Pinch stroke's dab(s) for the hit: the first hit waits for a direction (the path's first step), then both dab
        along it. -> (moved, dabs)."""
        services = self.services
        if self.direction is None:
            self.direction = StrokeDirection(TANGENT_SMOOTHING * soft.world_radius)
        tangent = self.direction.advance(point, face_normal(services.query_mesh, face))
        if tangent is None:
            if self.pending is None:
                self.pending = (face, point)
            return set(), 0
        hits = [(face, point)] if self.pending is None else [self.pending, (face, point)]
        self.pending = None
        mesh = services.scene.mesh
        moved: set = set()
        for f, p in hits:
            seeds = mesh.face_vertices(f)
            moved |= pinch_dab(mesh, seeds, soft, centre=self._base_point(f, p), tangent=tangent, sign=sign,
                               pairing=self.pairing, mask=services.mask_values(seeds), strength=strength)
        return moved, len(hits)

    def _base_point(self, face, point):
        """The hit (found on the drawn surface) in the written mesh's space: under a morph mix the face moved by the mean
        displacement of its points between the drawn and the written geometry (0 without a mix)."""
        services = self.services
        base, shown = services.scene.mesh, services.query_mesh
        if shown is base:
            return point
        vertices = base.face_vertices(face)
        shift = [sum(base.vertex_position(v)[i] - shown.vertex_position(v)[i] for v in vertices) / len(vertices)
                 for i in range(3)]
        return (point[0] + shift[0], point[1] + shift[1], point[2] + shift[2])


class BrushModeSession:
    """The mode's session in the slot (module docstring): grabs the brush keys, the viewport buttons and the pointer; holds
    the running `BrushStroke`. `button` is the viewport button that is down (swallowed with its drag and release; a latched
    one - after Esc - included)."""

    owner = SESSION_OWNER
    label = "Brush Mode"
    exclusive = True

    def __init__(self, mode: "BrushModeController") -> None:
        self.mode = mode
        self.stroke: BrushStroke | None = None
        #: the mode's own viewport press is down: its button name (None = none); `latched` = Esc rolled its stroke back, the
        #: rest of the drag draws nothing
        self.button: str | None = None
        self.latched = False
        #: the pointer's latest position while the window coalesces input: the stroke follows it once per frame (`pump`)
        self.goal: tuple[float, float] | None = None

    @property
    def held(self) -> bool:
        return self.button is not None

    # -- the slot protocol ---------------------------------------------------------------------------------------

    def _brush_command(self, input) -> str | None:
        command = self.mode.services.bindings.command_for(input, BRUSH_CONTEXT)
        return command if command in commands.BRUSH_COMMANDS else None

    def grabs(self, event) -> bool:
        if isinstance(event, KeyPress):
            if self._brush_command(event.input) is not None:
                return True
            return self.held and self.mode.services.bindings.command_for(event.input) == commands.CANCEL
        if isinstance(event, Press):
            return event.input.kind == "mouse" and "alt" not in event.input.modifiers and not self.held
        if isinstance(event, Drag):
            return event.command is None and self.held
        if isinstance(event, Release):
            return event.raw and self.held and event.button == self.button
        if isinstance(event, Wheel):
            return "alt" in event.input.modifiers or event.command in (commands.SOFT_RADIUS_UP, commands.SOFT_RADIUS_DOWN)
        return isinstance(event, (Hover, Leave, Modifiers))

    def allows(self, command: str, ctx: RunContext) -> Optional[Refusal]:
        if command not in BRUSH_ALLOWS:
            return SILENT
        if command in _NOT_WHILE_HELD and self.held:
            return SILENT
        if command == commands.BRUSH_MODE_TOGGLE and self.held:
            return SILENT
        return None

    def handle(self, event) -> Outcome:
        if not self.grabs(event):
            return PASS
        mode = self.mode
        if isinstance(event, KeyPress):
            command = self._brush_command(event.input)
            if command is None:
                return self.cancel()  # Esc with the button down
            return self._choose(BRUSH_BY_COMMAND[command])
        if isinstance(event, Press):
            return self._press(event)
        if isinstance(event, Drag):
            cursor = mode.services.cursor
            if self.stroke is not None and cursor is not None:
                if mode.services.coalesce_input:
                    self.goal = (cursor[0], cursor[1])  # one stroke step per frame (`pump`), not one per mouse event
                else:
                    self.stroke.move(cursor[0], cursor[1])
            return True
        if isinstance(event, Release):
            return self._release()
        if isinstance(event, Wheel):
            if "alt" in event.input.modifiers:
                return mode.step_strength(1 if event.input.value == "UP" else -1)
            return mode.step_radius(1 if event.command == commands.SOFT_RADIUS_UP else -1)
        if isinstance(event, Hover):
            if self.stroke is None:
                mode.show_ring(event.x, event.y)
            return True
        if isinstance(event, Leave):
            mode.clear_ring()
            if self.stroke is not None:
                self.stroke.break_line()
            self.goal = None
            return True
        if isinstance(event, Modifiers):
            mode.refresh_ring()
            return False
        return PASS

    # -- the keys choose, the LMB strokes ------------------------------------------------------------------------

    def _choose(self, brush: Brush) -> bool:
        """P / I / S / R (also Ctrl+P / Ctrl+I): this brush becomes the active one. Ignored while the button is down."""
        mode = self.mode
        if self.held:
            return True
        mode.set_editing(brush.id)
        settings = mode.settings[brush.id]
        invert = f"; Ctrl = {brush.inverted_label}" if brush.invertible else ""
        mode.services.status(
            f"{brush.label}: radius {settings.radius_percent} %, strength {settings.strength_percent} % - drag with the"
            f" left mouse button{invert}"
        )
        mode.refresh_ring()
        return True

    def _press(self, event) -> bool:
        mode = self.mode
        services = mode.services
        input = event.input
        self.button = input.value
        self.latched = False
        if input.value != "LEFT" or not input.modifiers <= {"ctrl", "shift"}:
            return True  # the other buttons and chords are inert (Alt chords never get here: the camera's)
        brush = mode.effective_brush()  # Shift at the press: Smooth for this stroke
        if brush.id == "revert" and services.morph_base_mesh is None:
            services.status("Revert: open a morph target's editing view first (Tab on the base)")
            return True
        refusal = services.stroke_refusal(brush.stroke_command)
        if refusal is not None:
            if refusal.text is not None:
                services.status(refusal.text)
            return True
        if services.interaction.holds:
            return True  # a hold key (N: the morph weight) owns the motion
        cursor = (event.x, event.y) if event.x is not None else services.cursor
        stroke = BrushStroke(mode, brush, "LMB", cursor)
        stroke.begin()
        self.stroke = stroke
        if cursor is not None:
            mode.show_ring(cursor[0], cursor[1], brush)
        return True

    def pump(self) -> None:
        """The frame tick: the stroke follows the pointer's latest position within `FRAME_BUDGET_S` (the first dab always runs)."""
        if self.stroke is not None and self.goal is not None:
            if self.stroke.move(self.goal[0], self.goal[1], time.perf_counter() + FRAME_BUDGET_S):
                self.goal = None

    def _release(self) -> bool:
        stroke, self.stroke = self.stroke, None
        self.button = None
        self.latched = False
        goal, self.goal = self.goal, None
        if stroke is not None:
            if goal is not None:
                stroke.move(goal[0], goal[1])  # the way not yet dabbed (at most one event's worth: the dab cap)
            stroke.commit()
            self.mode.services.refresh_hover()
        return True

    def cancel(self) -> bool:
        """Esc with the button down: a running stroke is rolled back exactly and the drag latches (it draws nothing more)
        until the button is let go. True = consumed; False = nothing is down (the app leaves the mode)."""
        if not self.held:
            return False
        stroke, self.stroke = self.stroke, None
        self.latched = True
        self.goal = None
        if stroke is not None:
            stroke.cancel()
        return True

    def commit(self) -> bool:
        return False

    def interrupted(self) -> None:
        """The window lost the focus (the button's release will never arrive): what is drawn is committed, nothing stays down."""
        stroke, self.stroke = self.stroke, None
        self.button = None
        self.latched = False
        self.goal = None
        if stroke is not None:
            stroke.commit()


class BrushModeController:
    """Owns the Brush Mode's session, the per-brush settings and what the session and the panel read (module docstring)."""

    def __init__(self, services: AppServices, gestures) -> None:
        self.services = services
        #: only to construct `GestureSession` (the stroke's base class); the stroke runs through this controller
        self.gestures = gestures
        self.settings: dict[str, BrushModeSettings] = {brush.id: BrushModeSettings() for brush in BRUSHES}
        #: the brush the panel and the wheel edit; the last key used becomes it
        self.editing: str = BRUSHES[0].id
        self.session: BrushModeSession | None = None
        #: the edit object the mode started on (the mode ends when it changes)
        self.obj = None
        self._bounding: tuple | None = None
        self._ring = False

    # -- the mode ------------------------------------------------------------------------------------------------

    @property
    def open(self) -> bool:
        return self.session is not None

    @property
    def held(self) -> bool:
        """The stroke button is down (a stroke runs, or Esc latched it)."""
        return self.session is not None and self.session.held

    @property
    def stroking(self) -> bool:
        return self.session is not None and self.session.stroke is not None

    @property
    def active_brush(self) -> Brush:
        return BRUSH_BY_ID[self.editing]

    def effective_brush(self) -> Brush:
        """The brush the next stroke (and the ring) uses: the active one, or Smooth while Shift is held (Manu 2026-11-30:
        "Shift ist Smooth"; read at the press, the stroke keeps it)."""
        return BRUSH_BY_ID["smooth"] if self.services.modifiers[0] else self.active_brush

    def start(self) -> BrushModeSession:
        session = BrushModeSession(self)
        self.services.interaction.start(session)
        self.session = session
        self.obj = self.services.scene.edit_object
        self._bounding = None
        self.bounding_radius()  # once now, not in the middle of the first stroke (a Python loop over every vertex)
        cursor = self.services.cursor
        if cursor is not None:
            self.show_ring(cursor[0], cursor[1])
        return session

    def stop(self) -> None:
        """The mode ends: a running stroke keeps what it wrote (one entry, as every interrupted gesture), the ring goes."""
        session, self.session = self.session, None
        if session is None:
            return
        session.interrupted()
        self.clear_ring()
        self.services.interaction.end(session)
        self._bounding = None

    def enter(self) -> None:
        """The mode's own part of opening (`Application.open_brush_mode` checked the refusal first): the selection
        hover is hidden (the ring replaces it), the session starts and the Soft bands go (the ring is the display)."""
        services = self.services
        services.set_hovered(None)
        self.start()
        services.soft_preview_refresh()
        services.status(
            "Brush Mode: P Pinch / I Inflate / S Smooth / R Relax choose the brush, drag with the left mouse button ="
            " stroke (one Undo step); Shift = Smooth, Ctrl turns Inflate / Pinch around; Shift+wheel radius, Alt+wheel"
            " strength; Esc / Alt+B leaves"
        )

    def leave(self, status: str | None = "Brush Mode closed") -> bool:
        """The mode ends (a running stroke keeps what it wrote). True = it was open."""
        if not self.open:
            return False
        self.stop()
        self.services.soft_preview_refresh()
        if status is not None:
            self.services.status(status)
        self.services.refresh_hover()
        return True

    def camera_changed(self) -> None:
        """The view moved: the last dab's screen point means nothing on the new view."""
        session = self.session
        if session is not None and session.stroke is not None:
            session.stroke.break_line()
            session.goal = None

    def frame(self) -> None:
        """The window's clock tick (`Application.update_viewport`): a coalesced stroke takes its step for this frame."""
        if self.session is not None:
            self.session.pump()

    def focus_lost(self) -> None:
        if self.session is not None:
            self.session.interrupted()

    # -- the settings --------------------------------------------------------------------------------------------

    def set_settings(self, brush_id: str, **changes) -> bool:
        """The panel's values for one brush (`radius_step`, `strength_step`; clamped). True = something changed."""
        if brush_id not in self.settings:
            raise ValueError(f"unknown brush: {brush_id!r}")
        new = self.settings[brush_id].with_(**changes)
        if new == self.settings[brush_id]:
            return False
        self.settings[brush_id] = new
        self.refresh_ring()
        return True

    def set_editing(self, brush_id: str) -> bool:
        if brush_id not in BRUSH_BY_ID:
            raise ValueError(f"unknown brush: {brush_id!r}")
        if brush_id == self.editing:
            return False
        self.editing = brush_id
        self.refresh_ring()
        return True

    def step_radius(self, delta: int) -> bool:
        """Shift+wheel: the active brush's radius one step (clamped, no wrap). The status line names the brush."""
        brush = self.active_brush
        changed = self.set_settings(brush.id, radius_step=self.settings[brush.id].radius_step + delta)
        settings = self.settings[brush.id]
        self.services.status(f"{brush.label}: radius {settings.radius_percent} % of the object")
        return changed

    def step_strength(self, delta: int) -> bool:
        """Alt+wheel: the active brush's strength one step (clamped, no wrap)."""
        brush = self.active_brush
        changed = self.set_settings(brush.id, strength_step=self.settings[brush.id].strength_step + delta)
        settings = self.settings[brush.id]
        self.services.status(f"{brush.label}: strength {settings.strength_percent} %")
        return changed

    def bounding_radius(self) -> float:
        """The edit mesh's bounding radius, the unit of the radius steps; computed once per mode and mesh."""
        mesh = self.services.scene.mesh
        if self._bounding is None or self._bounding[0] is not mesh:
            self._bounding = (mesh, mesh_center_and_radius(mesh)[1])
        return self._bounding[1]

    def dab_soft(self, brush: Brush) -> SoftSettings:
        """The Soft settings a dab of `brush` uses: the sticky curve / metric / flow, the brush's own radius."""
        step = self.settings[brush.id].radius_step
        return dataclasses.replace(
            self.services.soft_settings, radius_step=step, world_radius=world_radius_for(self.bounding_radius(), step)
        )

    # -- the surface under the cursor ----------------------------------------------------------------------------

    def hit_at(self, x: float, y: float):
        """`(face, point)` under the screen point on the drawn surface, or None."""
        services = self.services
        face = services.pick_face(x, y)
        if face is None:
            return None
        width, height = services.viewport_size
        point = face_hit_position(services.edit_camera, services.query_mesh, face, x, y, width, height)
        return None if point is None else (face, point)

    def screen_radius(self, point, brush: Brush) -> float:
        """The brush radius in pixels at `point` (object space): the spacing's unit."""
        services = self.services
        camera = services.edit_camera
        width, height = services.viewport_size
        _, right, _ = camera.basis()
        radius = self.dab_soft(brush).world_radius
        a = camera.project_to_screen(tuple(point), width, height)
        b = camera.project_to_screen(tuple(p + radius * r for p, r in zip(point, right)), width, height)
        if a is None or b is None:
            return 8.0
        return max(1.0, math.hypot(b[0] - a[0], b[1] - a[1]))

    # -- the ring ------------------------------------------------------------------------------------------------

    def show_ring(self, x: float, y: float, brush: Brush | None = None, hit=_UNSET) -> None:
        """The brush ring on the drawn surface under (x, y) (and its dim mirror under symmetry), else none. `hit` = the
        `hit_at(x, y)` the caller has already (a pick is the expensive part)."""
        services = self.services
        viewport = services.viewport
        if viewport is None:
            return
        brush = brush or self.effective_brush()
        if hit is _UNSET:
            hit = self.hit_at(x, y)
        if hit is None:
            self.clear_ring()
            return
        face, point = hit
        normal = face_normal(services.query_mesh, face)
        soft = self.dab_soft(brush)
        outer = soft.world_radius
        inner = outer * inner_fraction(soft)
        dashed = brush.invertible and services.modifiers[1]

        def ring(centre, n, radius):
            segments = circle_segments(centre, n, radius)
            return segments[::2] if dashed else segments

        segments = {TOOL_PREVIEW_LAYER: ring(point, normal, outer), TOOL_ACTIVE_LAYER: ring(point, normal, inner)}
        definition = services.scene.mesh.symmetry_definition
        if definition is not None:
            mirrored = mirror_position(normal, (0.0, 0.0, 0.0), definition.plane_normal)
            segments[TOOL_MIRROR_DIM_LAYER] = ring(
                mirror_position(point, definition.plane_point, definition.plane_normal), mirrored, outer
            )
        viewport.set_tool_overlay(segments=segments)
        self._ring = True

    def refresh_ring(self) -> None:
        """Draw the ring again at the cursor (a setting or the Ctrl state changed)."""
        cursor = self.services.cursor
        if self.session is not None and cursor is not None and not self.services.interaction.holds:
            self.show_ring(cursor[0], cursor[1])

    def clear_ring(self) -> None:
        if self._ring:
            self._ring = False
            viewport = self.services.viewport
            if viewport is not None:
                viewport.set_tool_overlay()

    # -- what the HUD and the panel read -------------------------------------------------------------------------

    def hud_text(self) -> str:
        brush = self.active_brush
        settings = self.settings[brush.id]
        text = f"Brush Mode · {brush.label} · radius {settings.radius_percent} % · strength {settings.strength_percent} %"
        if brush.invertible and self.services.modifiers[1]:
            text += f" · Ctrl: {brush.inverted_label}"
        return text
