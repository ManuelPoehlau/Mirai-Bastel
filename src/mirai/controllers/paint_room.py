"""PaintRoomController (AD-037 §8 Phase 2): the Paint Room's session in the slot, the shown paint surface and the strokes.

The room is a configuration of the same window (P-2, the Eye Lab pattern; `Application.open_paint_room` saves and
restores the view state). While it is open one **exclusive session** runs (`PaintRoomSession`, `interaction_owner`
"paint", like the Knife): plain LMB drag paints (P-6 concept; the code default only, no keymap entry before Manu's "Taste
passt"), Alt+LMB still orbits and pans, the Soft radius wheel (Shift+wheel) steps the brush radius and Alt+wheel its
opacity (`commands.PAINT_OPACITY_UP` / `DOWN` in the `paint` binding context). Its `allows` lets through what the room
needs: Undo / Redo (one step per stroke; not while a stroke runs), Cancel, the views and display state, the SubD keys
(P-10: the room paints on whatever is shown), the symmetry cycle and saving.

**A stroke** (`begin` at the press, `step` per drag event, `end` at the release, `cancel` on Esc; Phase 4a, AD-037 §12):
the events only feed the cursor's rays into the stroke's `mirai.paint.dynamics.StrokeQueue`; the path is sampled on the
shown surface (`mirai.paint.surface.PaintSurface`: the SubD surface when SubD shows, else the cage) and placements lie
every `dynamics.spacing` of the stamp diameter in **world arc length** (P-18). `frame()` - once per frame, from
`Application.update_viewport` before the paint display's update - samples and evaluates within a time budget
(`dynamics.frame_budget`: 10 ms, raised by the excess while more than `BACKLOG_S` of work trails the cursor): each
placement is one `mirai.paint.stamp.evaluate` (the round tip exactly as the Phase 2 dab, or the alpha tip's projected
stamp) with its mirror across the mesh's symmetry plane, accumulated in the stroke buffer (`mirai.paint.brush.PaintStroke`).
**The release never evaluates in the event:** the stroke is *finishing* (`finishing`) and the next frames drain the rest
(`FINISH_BUDGET_S`); then the seams of the touched tiles are padded (`surface.seam_pad`) and one History step is pushed -
with the new paint stack, when the object had none (2048² by default, P-5; 1024² the fast option). While finishing,
Undo / Redo / Shift+S / the SubD keys, a new press, saving and closing the room first finish the stroke (`settle`: the
rest is bounded) and then run. Esc restores every touched tile exactly, while stroking and while finishing. Faces
without usable UVs hold no texel: the dab skips them (P-13) and the status line says so when the cursor is on one.

**Randomness** (Phase 4b, AD-037 §13): every stroke draws a **seed** at the press (`new_seed`); placement `i`, stamp
`k` take their jitter, scatter and spray values from `(seed, i, k)` only (`mirai.paint.dynamics.random_values`), so the
frame budget, the event rate and the queue's chunking never change the pattern. The seed is kept with the stroke's
`PaintStrokeCommand` (`seed`, for diagnostics and replay; not in the scene). Undo / Redo restore the recorded tiles and
never draw again.

**Pick** (the eyedropper): the composite's colour at the hit's UV (the albedo, not the lit frame colour); then the
previous tool again (`PROVISIONAL`).

**Channels** (Phase 5, AD-037 §15): the room paints one channel at a time (`channel`, view state; "color" on
opening). A grey channel's stroke paints its value (`values`, `mirai.paint.channels`: a factor, or a height for relief)
as a grey colour; the channel's first stroke adds its first layer ("Rauheit 1", ...) in the same Undo step, as the
object's first stroke makes the stack. Pick reads the active channel's composite.

**Layers** (Phase 3, AD-037 §11): strokes paint on the active layer (`active_layer`; view state, the top one by default),
not on a hidden one; `layer_step` pushes a `mirai.paint.layers` step between strokes; a held opacity slider previews
(`preview_layer`) and makes its one step on release.
"""

from __future__ import annotations

import dataclasses
import math
import secrets
import time
from typing import Optional

import numpy as np

from core import PaintLayer, PaintStack

from ..interaction import commands
from ..interaction.input import PAINT_CONTEXT
from ..interaction.session import (
    PASS,
    SILENT,
    Command,
    Drag,
    Hover,
    KeyPress,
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
from ..mesh_geometry import mesh_center_and_radius
from ..paint import brush as brush_api
from ..paint import channels as channels_api
from ..paint import dynamics as dynamics_api
from ..paint import layers as layers_api
from ..paint import library as library_api
from ..paint import stamp as stamp_api
from ..paint.store import PaintError, PaintStackCommand, tile_box
from ..paint.surface import PaintSurface, mirror, pad_width, seam_pad
from ..scene_objects import CompositeCommand
from ..subdivision import SUBD_COMMANDS
from ..viewport import DisplayMode
from viewport.overlay import TOOL_MIRROR_DIM_LAYER, TOOL_PREVIEW_LAYER
from .services import AppServices

#: The name of the first layer of a new stack (`PROVISIONAL`; a grey channel's: `layers.free_name`).
FIRST_LAYER = "Ebene 1"
#: P-5 (Manu 2026-11-18): 2048² default, 1024² the fast option, 4096² not offered on the reference PC.
RESOLUTIONS = (2048, 1024)
DEFAULT_RESOLUTION = 2048
#: The path's sample step on screen: the spacing in pixels, clamped to this range (`PROVISIONAL`, Phase 4a).
SAMPLE_STEP_PX = (2.0, 6.0)


def new_seed() -> int:
    """A stroke's seed (module docstring: randomness); tests replace it."""
    return secrets.randbits(32)


#: What the room lets through (module docstring); Undo / Redo are refused while a stroke runs (`allows`).
PAINT_ALLOWS = frozenset(
    {
        commands.CANCEL,
        commands.UNDO,
        commands.REDO,
        commands.TOGGLE_ORTHO,
        commands.SYMMETRY_CYCLE,
        commands.SOFT_RADIUS_UP,
        commands.SOFT_RADIUS_DOWN,
        *commands.DISPLAY_COMMANDS,
        *commands.LOOK_COMMANDS,
        *SUBD_COMMANDS,
    }
)


#: Refused while a stroke runs (its press is down): History steps, the plane the mirrored dab reads, the shown surface.
_NOT_WHILE_STROKING = frozenset({commands.UNDO, commands.REDO, commands.SYMMETRY_CYCLE, *SUBD_COMMANDS})


class PaintRoomSession:
    """The room's session in the slot (module docstring)."""

    owner = "paint"
    label = "Paint"
    exclusive = True

    def __init__(self, controller: "PaintRoomController") -> None:
        self._controller = controller
        #: the room's own LMB press is down (its drags and its release are the room's)
        self.pressed = False
        #: a stroke runs (a Pick press, or a press beside the object, has no stroke)
        self.stroking = False

    def grabs(self, event) -> bool:
        if isinstance(event, Press):
            return (event.input.kind == "mouse" and event.input.value == "LEFT" and not event.input.modifiers
                    and not self.pressed)
        if isinstance(event, Drag):
            return event.command is None and self.pressed
        if isinstance(event, Release):
            return event.raw and self.pressed and event.button == "LEFT"
        if isinstance(event, Wheel):
            return event.command != commands.ZOOM  # zoom stays navigation
        if isinstance(event, KeyPress):
            command = self._controller.services.bindings.command_for(event.input)
            # Esc; and while a stroke finishes the keys that wait for it (`handle` finishes it, the key goes on)
            return command == commands.CANCEL or (self._controller.finishing and command in _NOT_WHILE_STROKING)
        return isinstance(event, (Motion, Hover, Leave, Modifiers))

    def allows(self, command: str, ctx: RunContext) -> Optional[Refusal]:
        if command not in PAINT_ALLOWS:
            return SILENT
        if command in _NOT_WHILE_STROKING and (self.stroking or self._controller.finishing):
            return SILENT  # (a key for them while finishing first finishes the stroke in `handle`; `can_run` stays pure)
        return None

    def handle(self, event) -> Outcome:
        if not self.grabs(event):
            return PASS
        controller = self._controller
        if isinstance(event, Press):
            x, y = (event.x, event.y) if event.x is not None else controller.services.cursor or (None, None)
            self.pressed = True
            if x is not None:
                self.stroking = controller.begin(x, y)
            return True
        if isinstance(event, Drag):
            cursor = controller.services.cursor
            if cursor is not None and self.stroking:
                controller.step(*cursor)
            return True
        if isinstance(event, Release):
            self.pressed = False
            if not self.stroking:
                return False
            self.stroking = False
            return controller.end(event.x, event.y)
        if isinstance(event, Wheel):
            return controller.wheel(event.input, event.command)
        if isinstance(event, KeyPress):
            if controller.services.bindings.command_for(event.input) != commands.CANCEL:
                controller.settle()  # the stroke's bounded rest now, then the key's command runs (`can_run`)
                return PASS
            return self.cancel()
        if isinstance(event, (Motion, Hover)):
            if not self.stroking:
                controller.hover(event.x, event.y)
            return False
        if isinstance(event, Modifiers):
            return False
        if isinstance(event, Leave):
            if not self.stroking:
                controller.clear_cursor()
            return False
        return PASS

    def cancel(self) -> bool:
        """Esc: a running or finishing stroke is undone exactly (no History step); without one nothing happens."""
        if not self.stroking:
            return self._controller.cancel_stroke() if self._controller.finishing else False
        self.stroking = False  # the press stays the room's until its release (no new stroke starts on it)
        return self._controller.cancel_stroke()

    def commit(self) -> bool:
        return False


class PaintRoomController:
    def __init__(self, services: AppServices, objects) -> None:
        self.services = services
        #: the object controller (as the Weight Room gets the skeleton, Application split step 1): the room's display
        #: changes need every object's drawn view refreshed (`sync_views`)
        self.objects = objects
        self.brush = brush_api.BrushSettings()
        #: Phase 4c (AD-037 §14): the alphas and brush presets (`set_user_dir`: `~/.mirai_bastel/paint/`) and the preset
        #: the brush came from (view state; the built-in "Runder Pinsel" equals `BrushSettings()`)
        self.library = library_api.PaintLibrary()
        self.preset_id: str | None = library_api.DEFAULT_PRESET
        #: size of a new paint stack (P-5)
        self.resolution = DEFAULT_RESOLUTION
        self.session: PaintRoomSession | None = None
        #: the view state the room restores when it closes (display mode, wire, texture, regions; `Application`'s)
        self.saved_view: dict | None = None
        self.obj = None
        self._surfaces: dict[tuple, PaintSurface] = {}
        self._bounding_radius = 1.0
        self._stroke = None
        self._stack_command = None
        #: the running stroke's sampler and queue (Phase 4a), its surface, alpha, radius, mirror plane, view up, sample
        #: step on screen and the last screen point
        self._queue: dynamics_api.StrokeQueue | None = None
        self._surface = None
        self._image = None
        self._radius = 0.0
        self._definition = None
        self._view_up = None
        self._step_px = SAMPLE_STEP_PX[0]
        self._screen = None
        #: the running stroke's seed (Phase 4b) and the last committed stroke's (tests, diagnostics)
        self._seed = 0
        self.last_seed: int | None = None
        #: the stroke was released and its rest is being evaluated over the next frames
        self.finishing = False
        self._previous_tool = brush_api.TOOL_PAINT
        #: (kind, build seconds) of the last surface built (status line, tests)
        self.last_build: tuple[str, float] | None = None
        #: dabs of the last stroke (tests, the probe)
        self.last_dabs = 0
        #: the layer strokes paint on (view state; `active_layer` falls back to the top one)
        self.active: str | None = None
        #: the stack before a held layer slider's first preview (`preview_layer`) and the stack it shows, None without one
        self._preview_before = None
        self._preview_shown = None
        #: AD-037 §15: the channel strokes paint (view state), the brush value per grey channel, and whether the
        #: Worklight view shows the active channel's composite instead of the colour ("Kanal")
        self.channel = "color"
        self.values = dict(channels_api.DEFAULT_VALUES)
        self.channel_view = False

    @property
    def stroking(self) -> bool:
        """A stroke runs or is finishing (nothing else may change the layer, the stack or the shown surface)."""
        return self.finishing or (self.session is not None and self.session.stroking)

    # -- the room -------------------------------------------------------------------------------------------------

    def start(self, obj, saved_view: dict) -> None:
        """The room opened on `obj` (`Application.open_paint_room` checked it and set the room's view): the session
        starts, the surface is built; `saved_view` comes back from `stop`."""
        services = self.services
        self.obj = obj
        self.saved_view = saved_view
        self.active = None
        self.channel = "color"
        self.channel_view = False
        _, self._bounding_radius = mesh_center_and_radius(obj.mesh)
        self._bounding_radius = self._bounding_radius or 1.0
        self.session = PaintRoomSession(self)
        services.interaction.start(self.session)
        self.surface()

    def stop(self) -> dict | None:
        """The room closes: a running stroke is cancelled, the session ends; returns the view state to restore."""
        if self.session is None:
            return None
        if self.session.stroking:
            self.session.cancel()
        self.settle()
        self.end_preview()
        self.services.interaction.end(self.session)
        self.session = None
        self.clear_cursor()
        for surface in self._surfaces.values():
            surface.close()
        self._surfaces.clear()
        self.obj = None
        saved, self.saved_view = self.saved_view, None
        return saved

    def enter(self) -> None:
        """The room's own part of opening (`Application.open_paint_room` checked the refusal and closed the other
        rooms first): the view state (display mode, wire overlay, texture display, region colours) is saved and set
        for painting - shaded, textured, no wire, no region colours -, the session starts and the shown surface's
        texel map is built (P-10). The composite is read and shown now, not at the first dab."""
        services = self.services
        display = services.display
        saved = {
            "mode": display.mode, "wire": display.wireframe_overlay, "texture": display.show_texture,
            "regions": display.region_tint,
        }
        display.set_mode(DisplayMode.SHADED)
        display.set_wireframe_overlay(False)
        display.show_texture = True
        display.region_tint = False
        services.apply_display()
        self.objects.sync_views()
        services.set_hovered(None)
        obj = services.scene.edit_object
        self.start(obj, saved)
        services.paint_display.prepare(obj, *self.size())
        self.objects.sync_views()
        services.status(self.status_text())

    def leave(self, status: str = "Paint Room closed") -> bool:
        """Close the room: a running stroke is cancelled, the view state as it was when it opened. The paint stays
        (it is the document's). True = it was open."""
        if self.session is None:
            return False
        services = self.services
        obj = self.obj
        state = self.stop()
        services.paint_display.unprepare(obj)
        services.paint_display.view_channel.pop(id(obj), None)
        display = services.display
        display.set_mode(state["mode"])
        display.set_wireframe_overlay(state["wire"])
        display.show_texture = state["texture"]
        display.region_tint = state["regions"]
        services.apply_display()
        self.objects.sync_views()
        services.status(status)
        services.refresh_hover()
        return True

    def status_text(self) -> str:
        """The room's status line: the object, the surface it paints on, the map's build time, faces without texels."""
        surface = self.surface()
        if surface is None:
            return "Paint Room closed"
        text = f"Paint Room: {self.obj.name!r} {self.surface_text()}"
        if self.last_build is not None:
            text += f" (Karte {self.last_build[1]:.2f} s"
            prepared = self.services.paint_display.last_prepare
            if prepared is not None:
                text += f", Basisbild gelesen {prepared[0]:.2f} s, Bild {prepared[1]:.2f} s"
            text += ")"
        if surface.unpaintable:
            faces = "Flächen" if surface.kind == "cage" else "SubD-Flächen"
            text += f"; {surface.unpaintable} {faces} ohne malbare UV-Fläche (UV-Prüfung: SPACE)"
        return text + " - LMB ziehen malt, Shift+Rad Radius, Alt+Rad Deckkraft"

    def size(self) -> tuple[int, int]:
        stack = self.obj.paint if self.obj is not None else None
        return (stack.width, stack.height) if stack is not None else (self.resolution, self.resolution)

    def shown_kind(self) -> str:
        subdivision = self.services.subdivision
        return f"subd{subdivision.level}" if subdivision.active else "cage"

    def surface(self) -> PaintSurface | None:
        """The surface that is shown now (P-10): the SubD preview's derived mesh while it shows, else the edit mesh; built
        on first use per (mesh, size) and kept while the room is open."""
        services = self.services
        if self.obj is None:
            return None
        viewport = services.viewport
        if viewport is not None:
            viewport.sync_cage()  # a dirty SubD provider syncs first (same frame as the draw)
        subdivision = services.subdivision
        provider = subdivision.provider
        if subdivision.active and provider.surface_mesh is not None:
            mesh, kind, hidden = provider.surface_mesh, f"subd{subdivision.level}", provider.hidden_surface_faces()
        else:
            mesh, kind, hidden = services.scene.mesh, "cage", services.hidden_faces()
        width, height = self.size()
        key = (id(mesh), width, height)
        surface = self._surfaces.get(key)
        if surface is None or surface.mesh is not mesh:
            started = time.perf_counter()
            surface = PaintSurface(mesh, width, height, kind, hidden)
            self.last_build = (kind, time.perf_counter() - started)
            for old_key in [k for k, s in self._surfaces.items() if s.mesh is mesh or k[1:] != (width, height)]:
                self._surfaces.pop(old_key).close()
            self._surfaces[key] = surface
        else:
            surface.sync()
            surface.set_hidden(hidden)
        return surface

    def surface_text(self) -> str:
        kind = self.shown_kind()
        where = "dem Käfig" if kind == "cage" else f"der SubD-Fläche (Stufe {kind[4:]})"
        width, height = self.size()
        return f"malt auf {where}, {width}²" if width == height else f"malt auf {where}, {width} x {height}"

    # -- brush settings ---------------------------------------------------------------------------------------------

    def set_brush(self, **changes) -> bool:
        before = self.brush
        tool = changes.get("tool")
        if tool is not None and tool != before.tool and tool == brush_api.TOOL_PICK:
            self._previous_tool = before.tool
        self.brush = before.with_(**changes)
        if self.brush != before:
            self.services.status(self.brush.status_text())
            self._redraw_cursor()
        return self.brush != before

    def set_tip(self, alpha: str | None) -> bool:
        """The tip: None = round, else a library alpha's id (`mirai.paint.library`; unknown: ValueError); the Kreismaske
        stays, invert and contrast start neutral; switching between round and alpha sets that kind's default spacing."""
        tip = self.library.tip(alpha, brush_api.TipSettings(kreismaske=self.brush.tip.kreismaske))
        if alpha == self.brush.tip.alpha:
            tip = dataclasses.replace(self.brush.tip, alpha_name=tip.alpha_name, alpha_hash=tip.alpha_hash)
        before = self.brush
        self.brush = before.with_tip(tip)
        if self.brush != before:
            self.services.status(self.brush.status_text())
            self._redraw_cursor()
        return self.brush != before

    # -- the library (Phase 4c, AD-037 §14) -------------------------------------------------------------------------

    def tip_image(self, brush: brush_api.BrushSettings | None = None):
        """What the brush's tip paints with (`PaintLibrary.image_for`): None = the round tip, or a missing alpha."""
        brush = self.brush if brush is None else brush
        return None if brush.tip.round else self.library.image_for(brush.tip)

    def alpha_missing(self) -> bool:
        """The tip names an alpha the library cannot find: it paints round, the reference stays."""
        return not self.brush.tip.round and self.library.resolve(self.brush.tip) is None

    @property
    def preset(self):
        return self.library.preset(self.preset_id)

    @property
    def brush_changed(self) -> bool:
        """The brush differs from its preset (the panel's "geändert"); without a preset: False."""
        preset = self.preset
        return preset is not None and not preset.matches(self.brush, self.library.keep_size)

    def select_preset(self, preset_id: str) -> bool:
        """The brush takes the preset's values (colour, tool, mirror stay, P-25; the radius too with "Größe behalten",
        P-20). Unknown: refused with a status line."""
        preset = self.library.preset(preset_id)
        if preset is None:
            self.services.status(f"Paint: unbekannter Pinsel {preset_id!r}")
            return False
        self.preset_id = preset.id
        self.brush = preset.apply(self.brush, self.library.keep_size)
        text = f"Pinsel „{preset.name}“ - " + self.brush.status_text()
        if self.alpha_missing():
            text = f"Pinsel „{preset.name}“: Alpha fehlt ({self.brush.tip.label()}) - malt mit der runden Spitze"
        self.services.status(text)
        self._redraw_cursor()
        return True

    def reset_preset(self) -> bool:
        """„Zurücksetzen“: the preset's values again."""
        return self.preset_id is not None and self.select_preset(self.preset_id)

    def save_preset(self) -> bool:
        """„Speichern“: the user preset takes the brush's values (a built-in refuses: „Speichern als …“)."""
        if self.preset_id is None:
            self.services.status("Pinsel-Bibliothek: kein Pinsel gewählt - „Speichern als …“")
            return False
        saved = self.library_call(lambda: self.library.save_preset(self.preset_id, self.brush),
                                  lambda p: f"Pinsel „{p.name}“ gespeichert")
        return saved is not None

    def save_preset_as(self, name: str, category: str = "") -> bool:
        """„Speichern als …“: a new user preset from the brush; the brush now comes from it."""
        saved = self.library_call(lambda: self.library.save_preset_as(name, category, self.brush),
                                  lambda p: f"Pinsel „{p.name}“ gespeichert ({p.path})")
        if saved is not None:
            self.preset_id = saved.id
        return saved is not None

    def duplicate_preset(self, preset_id: str) -> bool:
        return self.library_call(lambda: self.library.duplicate_preset(preset_id),
                                 lambda p: f"Pinsel „{p.name}“ angelegt") is not None

    def rename_preset(self, preset_id: str, name: str) -> bool:
        renamed = self.library_call(lambda: self.library.rename_preset(preset_id, name),
                                    lambda p: f"Pinsel heißt jetzt „{p.name}“")
        if renamed is not None and self.preset_id == preset_id:
            self.preset_id = renamed.id
        return renamed is not None

    def set_preset_category(self, preset_id: str, category: str) -> bool:
        return self.library_call(lambda: self.library.set_preset_category(preset_id, category),
                                 lambda p: f"Pinsel „{p.name}“: Kategorie {p.category}") is not None

    def delete_preset(self, preset_id: str) -> bool:
        """Delete a user preset's file; a brush that came from it keeps its values (no preset any more)."""
        preset = self.library.preset(preset_id)
        done = self.library_call(lambda: self.library.delete_preset(preset_id) or True,
                                 lambda _r: f"Pinsel „{preset.name if preset else preset_id}“ gelöscht")
        if done is not None and self.preset_id == preset_id:
            self.preset_id = None
        return done is not None

    def set_favourite(self, item_id: str, on: bool) -> bool:
        return self.library_call(lambda: self.library.set_favourite(item_id, on) or True,
                                 lambda _r: "Favorit gesetzt" if on else "Favorit entfernt") is not None

    def set_keep_size(self, on: bool) -> bool:
        """„Größe behalten“ (P-20): switching presets keeps the current radius."""
        return self.library_call(lambda: self.library.set_keep_size(on) or True,
                                 lambda _r: "Größe behalten: an" if on else "Größe behalten: aus") is not None

    def import_alpha(self, draft, use: bool = True):
        """„Importieren“ (the import card's `library.ImportDraft`): the normalised alpha into the user folder (the
        same pixels already there: that alpha); `use` sets it as the tip. Returns the `AlphaEntry`, or None (status)."""
        def run():
            return self.library.import_alpha(draft.preview(), draft.name, draft.category)

        result = self.library_call(run, lambda r: (f"Alpha „{r[0].name}“ importiert" if r[1]
                                                    else f"Alpha schon vorhanden: „{r[0].name}“ (gleiche Pixel)"))
        if result is None:
            return None
        if use:
            message = self.services.status_message
            self.set_tip(result[0].id)
            self.services.status(message)  # the import's line, not the brush's
        return result[0]

    def rename_alpha(self, alpha_id: str, name: str) -> bool:
        return self.library_call(lambda: self.library.rename_alpha(alpha_id, name),
                                 lambda e: f"Alpha heißt jetzt „{e.name}“") is not None

    def set_alpha_category(self, alpha_id: str, category: str) -> bool:
        return self.library_call(lambda: self.library.set_alpha_category(alpha_id, category),
                                 lambda e: f"Alpha „{e.name}“: Kategorie {e.category}") is not None

    def delete_alpha(self, alpha_id: str) -> bool:
        """Delete a user alpha's file (a brush using it paints round and says „Alpha fehlt“)."""
        entry = self.library.alpha_entry(alpha_id)
        return self.library_call(lambda: self.library.delete_alpha(alpha_id) or True,
                                 lambda _r: f"Alpha „{entry.name if entry else alpha_id}“ gelöscht") is not None

    def library_call(self, action, done) -> object:
        """Run a library operation; its `LibraryError` (or a file error) becomes the status line, None returned.
        `done(result)` gives the status text of success."""
        try:
            result = action()
        except (library_api.LibraryError, OSError) as exc:
            self.services.status(f"Pinsel-Bibliothek: {exc}")
            return None
        self.services.status(done(result))
        return result

    def set_user_dir(self, path) -> None:
        self.library = library_api.PaintLibrary(path)

    def set_resolution(self, size: int) -> bool:
        """The size of the stack the first stroke makes (P-5; refused once the stack exists). Inside an open room
        the surface, the paint display and the status line follow at once."""
        if size not in RESOLUTIONS:
            raise ValueError(f"resolution one of {RESOLUTIONS}, got {size!r}")
        if self.obj is not None and self.obj.paint is not None:
            self.services.status("Paint: the resolution is set when the first stroke makes the paint (the stack exists)")
            return False
        self.resolution = size
        if self.obj is not None:
            self.surface()
            self.services.paint_display.prepare(self.obj, size, size)
            self.objects.sync_views()
            self.services.status(self.status_text())
        return True

    def wheel(self, input, command) -> bool:
        if command in (commands.SOFT_RADIUS_UP, commands.SOFT_RADIUS_DOWN):
            step = self.brush.radius_step + (1 if command == commands.SOFT_RADIUS_UP else -1)
            return self.set_brush(radius_step=step) or self._at_end()
        paint = self.services.bindings.command_for(input, PAINT_CONTEXT)
        if paint in (commands.PAINT_OPACITY_UP, commands.PAINT_OPACITY_DOWN):
            stepped = self.brush.with_opacity_step(1 if paint == commands.PAINT_OPACITY_UP else -1)
            return self.set_brush(opacity=stepped.opacity) or self._at_end()
        return False  # zoom and the other wheel commands: the app's path (`pointer_scroll`)

    def _at_end(self) -> bool:
        self.services.status(self.brush.status_text())
        return False

    # -- layers (Phase 3) ---------------------------------------------------------------------------------------------

    def active_layer(self) -> str | None:
        """The layer the next stroke paints on: the chosen one while it is in the active channel, else the channel's top
        one (None: the channel has no layer yet - the first stroke makes "Ebene 1" / "Rauheit 1" ...)."""
        stack = self.obj.paint if self.obj is not None else None
        if stack is None:
            return None
        names = [layer.name for layer in stack.channel_layers(self.channel)]
        if not names:
            return None
        return self.active if self.active in names else names[-1]

    def set_active_layer(self, name: str) -> bool:
        stack = self.obj.paint if self.obj is not None else None
        if stack is None or name not in [layer.name for layer in stack.layers] or self.stroking:
            return False
        self.channel = stack.layers[layers_api.index_of(stack, name)].channel
        changed = name != self.active_layer()
        self.active = name
        if changed:
            self.services.status(f"Paint: strokes paint on {name!r}")
        return changed

    def set_channel(self, channel: str) -> bool:
        """The channel strokes paint (refused while a stroke runs). True = changed."""
        if channel not in channels_api.CHANNELS:
            raise ValueError(f"paint channel one of {channels_api.CHANNELS}, got {channel!r}")
        if self.stroking:
            self.services.status("Paint: not while a stroke runs")
            return False
        if channel == self.channel:
            return False
        self.end_preview()
        self.channel = channel
        text = f"Paint: Kanal {channels_api.LABELS[channel]}"
        if channels_api.is_grey(channel):
            text += f" - {channels_api.HINTS[channel]}"
        self.services.status(text)
        return True

    def change_channel(self, channel: str) -> bool:
        """The channel strokes paint. Its composite is prepared (shown by LookDev and the "Kanal" view before its
        first stroke). True = changed."""
        if not self.set_channel(channel):
            return False
        if self.obj is not None:
            self.services.paint_display.prepare(self.obj, *self.size(), channel)
            self.apply_view()
        return True

    def apply_view(self) -> None:
        """Whether the "Kanal" view shows the active channel's composite instead of the colour, for the room's
        object (`Application.paint_view`: "lookdev" / "channel" / "color")."""
        if self.obj is None:
            return
        views = self.services.paint_display.view_channel
        if self.channel_view and self.channel != "color":
            views[id(self.obj)] = self.channel
        else:
            views.pop(id(self.obj), None)
        self.objects.sync_views()

    def set_value(self, value: float) -> bool:
        """The brush value of the active grey channel (clamped to its range)."""
        channel = self.channel
        if not channels_api.is_grey(channel):
            return False
        lo, hi = channels_api.VALUE_RANGES[channel]
        value = float(min(max(value, lo), hi))
        if value == self.values[channel]:
            return False
        self.values[channel] = value
        return True

    def stroke_brush(self) -> brush_api.BrushSettings:
        """The brush a stroke paints with: on a grey channel its colour is the channel's value as grey."""
        if not channels_api.is_grey(self.channel):
            return self.brush
        return self.brush.with_(colour=channels_api.value_colour(self.channel, self.values[self.channel]))

    def layer_step(self, make, active: str | None = None) -> bool:
        """Runs `make()` (a `mirai.paint.layers` function returning a step, or None for "nothing changes") and pushes the
        step as one History entry; `active` becomes the active layer. Refused between nothing and a stroke: while a
        stroke runs, and with a `PaintError` (the status line names it)."""
        services = self.services
        if self.obj is None:
            services.status("Paint layers: open the Paint Room first")
            return False
        if self.stroking:
            services.status("Paint layers: not while a stroke runs")
            return False
        self.end_preview()
        try:
            command = make()
        except PaintError as exc:
            services.status(f"Paint layers: {exc}")
            return False
        if command is None:
            return False
        if isinstance(command, tuple):
            command, active = command
        before = services.selection_snapshot()
        command.redo()
        services.history.push(command)
        services.record_selection_history(before, mesh_step=False, focus=False)
        if active is not None:
            self.active = active
        services.status(command.description)
        return True

    def preview_layer(self, name: str, **values) -> bool:
        """A held slider (opacity): the layer drawn with `values`, no History step until `set_layer_values` (the release)
        or `end_preview`."""
        obj = self.obj
        if obj is None or obj.paint is None or self.stroking:
            return False
        if self._preview_before is None or obj.paint is not self._preview_shown:
            self._preview_before = obj.paint  # a new preview, or the stack changed under it (an Undo): start from now
        try:
            obj.paint = self._preview_shown = layers_api.with_values(self._preview_before, name, **values)
        except PaintError as exc:
            self.services.status(f"Paint layers: {exc}")
            return False
        return True

    def end_preview(self) -> bool:
        """The preview ends without a step: the stack it started from again - unless something else changed the stack
        meanwhile (an Undo), which stays."""
        before, self._preview_before = self._preview_before, None
        shown, self._preview_shown = self._preview_shown, None
        if before is None or self.obj is None or self.obj.paint is not shown:
            return False
        self.obj.paint = before
        return True

    def set_layer_values(self, name: str, **values) -> bool:
        before = self._preview_before if self.obj is not None and self.obj.paint is self._preview_shown else None
        self.end_preview()
        obj = self.obj
        return self.layer_step(lambda: layers_api.set_values(obj, name, before, **values))

    def add_layer(self) -> bool:
        """A transparent layer above the active one in the active channel (the channel's first when it has none; the
        object needs paint already - its first stroke makes it); it becomes the active one."""
        return self.layer_step(lambda: layers_api.add(self.services.paint, self.obj, self.active_layer(), self.channel))

    def delete_layer(self, name: str) -> bool:
        stack = self.obj.paint if self.obj is not None else None
        below = None
        if stack is not None:
            names = [layer.name for layer in stack.channel_layers(self.channel)]
            if name in names and len(names) > 1:
                i = names.index(name)
                below = names[i - 1] if i > 0 else names[1]
        return self.layer_step(lambda: layers_api.delete(self.services.paint, self.obj, name), below)

    def rename_layer(self, name: str, new: str) -> bool:
        return self.layer_step(lambda: layers_api.rename(self.services.paint, self.obj, name, new), new.strip())

    def move_layer(self, name: str, step: int) -> bool:
        """One place up (`step` > 0) or down."""
        return self.layer_step(lambda: layers_api.move(self.obj, name, step))

    def merge_layer_down(self, name: str) -> bool:
        """The layer into the one beneath it (both shown, the same blend); the composite stays the same."""
        stack = self.obj.paint if self.obj is not None else None
        below = None
        if stack is not None:
            names = [layer.name for layer in stack.channel_layers(self.channel)]
            if name in names and names.index(name) > 0:
                below = names[names.index(name) - 1]
        return self.layer_step(lambda: layers_api.merge_down(self.services.paint, self.obj, name), below)

    def clear_layer(self, name: str) -> bool:
        return self.layer_step(lambda: layers_api.clear(self.services.paint, self.obj, name))

    # -- the cursor -------------------------------------------------------------------------------------------------

    def _ray(self, x: float, y: float):
        width, height = self.services.viewport_size
        return self.services.edit_camera.screen_to_ray(x, y, width, height)

    def hit(self, x: float, y: float):
        """(the shown surface, the hit at the screen point or None)."""
        surface = self.surface()
        if surface is None:
            return None, None
        return surface, self._hit_on(surface, x, y)

    def _hit_on(self, surface: PaintSurface, x: float, y: float):
        origin, direction = self._ray(x, y)
        return surface.hit(origin, direction)

    def radius(self) -> float:
        return self.brush.world_radius(self._bounding_radius)

    def hover(self, x: float, y: float) -> None:
        surface, hit = self.hit(x, y)
        self._show_cursor(surface, hit)

    def _redraw_cursor(self) -> None:
        cursor = self.services.cursor
        if self.session is not None and cursor is not None and not self.stroking:
            self.hover(*cursor)

    def _show_cursor(self, surface, hit) -> None:
        viewport = self.services.viewport
        if viewport is None:
            return
        if hit is None:
            viewport.set_tool_overlay()
            return
        radius = self.radius() if self.brush.tool != brush_api.TOOL_PICK else self.radius() * 0.25
        definition = self._mirror_definition()
        image = self.tip_image() if self.brush.tool != brush_api.TOOL_PICK else None
        dyn = self.brush.dynamics
        if image is None or dyn.spray or dyn.orientation == "random":  # (spray, a random turn: the brush circle)
            segments = {TOOL_PREVIEW_LAYER: surface.circle(hit.point, hit.normal, radius)}
            if definition is not None:
                point, normal = mirror(definition, hit.point, hit.normal)
                segments[TOOL_MIRROR_DIM_LAYER] = surface.circle(point, normal, radius)
            viewport.set_tool_overlay(segments=segments)
            return
        # an alpha tip: its oriented rectangle, the circle dimmed (and the mirror's rectangle dimmed)
        normal = np.asarray(hit.normal, dtype=np.float64)
        if dyn.orientation == "surface":
            tangent = stamp_api.surface_tangent(surface, hit.point, hit.normal, radius)
        elif dyn.orientation == "view":
            tangent = None
        else:
            tangent = self._queue.last_tangent if self._queue is not None else None
        t = stamp_api.frame_tangent(normal, tangent, self._camera_up())
        angle = math.radians(self.brush.dynamics.angle)
        t = math.cos(angle) * t + math.sin(angle) * np.cross(normal, t)
        b = np.cross(normal, t)
        dim = surface.circle(hit.point, hit.normal, radius)
        if definition is not None:
            point, _ = mirror(definition, hit.point, hit.normal)
            dim += _rectangle(point, stamp_api.reflect(definition, t), stamp_api.reflect(definition, b), radius, image)
        viewport.set_tool_overlay(segments={TOOL_PREVIEW_LAYER: _rectangle(hit.point, t, b, radius, image),
                                            TOOL_MIRROR_DIM_LAYER: dim})

    def _camera_up(self) -> np.ndarray:
        """The view's up in object space (the view-fixed rule of a click without movement)."""
        _, _, up = self.services.edit_camera.basis()
        return np.asarray(up, dtype=np.float64)

    def clear_cursor(self) -> None:
        viewport = self.services.viewport
        if viewport is not None:
            viewport.set_tool_overlay()

    def _mirror_definition(self):
        if not self.brush.mirror or self.brush.tool == brush_api.TOOL_PICK:
            return None
        return self.services.scene.mesh.symmetry_definition

    # -- strokes ----------------------------------------------------------------------------------------------------

    def _screen_radius(self, point, radius: float | None = None) -> float:
        """The brush radius in pixels at `point` (object space) - the path's sample step's unit."""
        services = self.services
        camera = services.edit_camera
        width, height = services.viewport_size
        _, right, _ = camera.basis()
        radius = self.radius() if radius is None else radius
        a = camera.project_to_screen(tuple(point), width, height)
        b = camera.project_to_screen(tuple(np.asarray(point) + radius * np.asarray(right)), width, height)
        if a is None or b is None:
            return 8.0
        return max(1.0, math.hypot(b[0] - a[0], b[1] - a[1]))

    def begin(self, x: float, y: float) -> bool:
        """The press: a Pick, or a stroke's first ray (its first placement is evaluated at the next frame). True = a
        stroke runs (its drags and release follow)."""
        services = self.services
        obj = self.obj
        if obj is None:
            return False
        self.settle()  # a press while the last stroke finishes: that one first
        surface, hit = self.hit(x, y)
        if hit is None:
            services.status("Paint: nothing of the object under the cursor")
            return False
        if self.brush.tool == brush_api.TOOL_PICK:
            return self._pick(surface, hit)
        self.end_preview()
        if hit.uv is None:
            services.status("Paint: this face has no UVs - it cannot be painted (UV check: SPACE)")
        self._stack_command = None
        channel = self.channel
        if obj.paint is None:
            width, height = self.size()
            first = FIRST_LAYER if channel == "color" else layers_api.free_name(None, channel)
            stack = PaintStack(width, height, (PaintLayer(first, None, channel=channel),))
            self._stack_command = PaintStackCommand(obj, None, stack, "Paint: new paint")
            obj.paint = stack
        elif not obj.paint.channel_layers(channel):  # AD-037 §15: the channel's first stroke makes its first layer
            try:
                command, name = layers_api.add(services.paint, obj, channel=channel)
            except PaintError as exc:
                services.status(f"Paint: {exc}")
                return False
            command.redo()
            self._stack_command = command
            self.active = name
        layer = self.active_layer()
        spec = obj.paint.layers[layers_api.index_of(obj.paint, layer)]
        if not spec.visible:  # (a new stack's layer is visible)
            services.status(f"Paint: the layer {layer!r} is hidden - show it to paint on it")
            return False
        label = "Erase stroke" if self.brush.tool == brush_api.TOOL_ERASE else "Paint stroke"
        if channel != "color":
            label += f" ({channels_api.LABELS[channel]})"
        recorder = services.paint.begin_stroke(obj, layer, label)
        brush = self.stroke_brush()
        self._stroke = brush_api.PaintStroke(recorder, brush)
        self._surface = surface
        self._image = self.tip_image(brush)
        self._radius = radius = self.radius()
        self._definition = self._mirror_definition()
        self._view_up = self._camera_up()
        self._seed = new_seed()
        spacing = brush.dynamics.spacing * 2.0 * radius
        screen = self._screen_radius(hit.point, radius)
        lo, hi = SAMPLE_STEP_PX
        self._step_px = min(max(brush.dynamics.spacing * 2.0 * screen, lo), hi)
        jump = max(2.0 * radius, 6.0 * self._step_px * radius / screen)  # a sample farther: a hit gap (silhouette)
        # placements need the path's direction for an alpha tip (P-21) and for scatter (along / across the stroke)
        directed = self._image is not None or brush.dynamics.scattered
        self._queue = dynamics_api.StrokeQueue(lambda o, d: surface.hit(o, d), spacing, jump,
                                               directed=directed, evaluate=self._evaluate, radius=radius)
        self._queue.add_ray(*self._ray(x, y))
        self._screen = (x, y)
        self._show_cursor(surface, hit)
        return True

    def step(self, x: float, y: float) -> None:
        """A drag event: its ray joins the stroke's path (sampled and evaluated in `frame`); the cursor follows."""
        queue = self._queue
        if queue is None or self._stroke is None or self.finishing or self._screen is None:
            return
        sx, sy = self._screen
        distance = math.hypot(x - sx, y - sy)
        if distance <= 0.0:
            return
        queue.add_ray(*self._ray(x, y), samples=max(1, math.ceil(distance / self._step_px)))
        self._screen = (x, y)
        hit = self._hit_on(self._surface, x, y)  # the stroke's surface: SubD and the view cannot change while it runs
        if hit is not None:
            self._show_cursor(self._surface, hit)

    def _evaluate(self, placement) -> None:
        stamp_api.paint(self._stroke, self._surface, placement, self._radius, self._stroke.settings, self._definition,
                        view_up=self._view_up, image=self._image, seed=self._seed)

    def frame(self) -> int:
        """Once per frame (`Application.update_viewport`): the running or finishing stroke's work within the frame
        budget; a finished stroke makes its History step. Returns the placements evaluated."""
        queue = self._queue
        if queue is None:
            return 0
        evaluated = queue.run(dynamics_api.frame_budget(queue, self.finishing))
        if self.finishing and queue.done:
            self._commit()
        return evaluated

    def end(self, x: float | None = None, y: float | None = None) -> bool:
        """The release: no evaluation here - the stroke is finishing; `frame` drains the rest and makes the History
        step."""
        if self._stroke is None or self._queue is None:
            return False
        self._queue.end_input()
        self.finishing = True
        return True

    def settle(self) -> bool:
        """A finishing stroke's rest evaluated now and its History step pushed (the rest is bounded); True = one was
        finishing."""
        if not self.finishing or self._queue is None:
            return False
        self._queue.run(None)
        self._commit()
        return True

    def _commit(self) -> bool:
        """The finished stroke: seams padded, one History step (with the new stack, if any)."""
        stroke, self._stroke = self._stroke, None
        self._queue = None
        self.finishing = False
        if stroke is None:
            return False
        services = self.services
        recorder = stroke.recorder
        surface = self._surface
        tiles = recorder.tiles
        if tiles:
            width, height = surface.width, surface.height
            boxes = [tile_box(tile, width, height) for tile in tiles]
            dst, src = seam_pad(surface.map, boxes, pad_width(width))
            if dst.size:
                rgba = services.paint.pixels(recorder.obj, recorder.name).reshape(-1, 4)
                recorder.write_texels(dst, rgba[src].copy())
        command = recorder.commit()
        if command is not None:
            command.seed = self._seed
        self.last_seed = self._seed
        self.last_dabs = stroke.dabs
        stack_command, self._stack_command = self._stack_command, None
        if command is None and stack_command is None:
            return False
        if command is None:
            stack_command.undo()  # nothing was painted: no stack (or no new channel layer) either
            return False
        if stack_command is not None:
            command = CompositeCommand([stack_command, command], command.description)
        before = services.selection_snapshot()
        services.history.push(command)
        services.record_selection_history(before, mesh_step=False, focus=False)
        services.paint_display.finish(recorder.obj)
        services.status(f"{command.description}: {stroke.dabs} dab{'s' if stroke.dabs != 1 else ''}"
                        + (" (new paint, " + self._stack_text() + ")" if stack_command is not None else ""))
        return True

    def _stack_text(self) -> str:
        stack = self.obj.paint
        return f"{stack.width} x {stack.height}, layer {self.active_layer()!r}"

    def cancel_stroke(self) -> bool:
        stroke, self._stroke = self._stroke, None
        self._queue = None
        self.finishing = False
        if stroke is None:
            return False
        stroke.recorder.cancel()
        stack_command, self._stack_command = self._stack_command, None
        if stack_command is not None:
            stack_command.undo()
        self.services.status("Paint stroke cancelled")
        return True

    def _pick(self, surface: PaintSurface, hit) -> bool:
        services = self.services
        if hit.uv is None:
            services.status("Pick: this face has no UVs")
            return False
        # the texel of the hit's own surface nearest to the hit (the UV square of the hit point can belong to another
        # island at an island's border)
        near, x = surface.footprint(hit.point, max(self.radius() * 0.25, 1e-9), hit.normal)
        texel = int(near[np.argmin(x)]) if near.size else surface.texel_of_uv(hit.uv)
        if texel < 0:
            services.status("Pick: the UV lies outside 0-1")
            return False
        channel = self.channel
        colour = services.paint_display.colour_at(self.obj, texel, channel) if self.obj.paint is not None else None
        if colour is None:
            colour = self._base_colour(texel)
        if channels_api.is_grey(channel):  # AD-037 §15: the channel's value at the hit
            value = channels_api.byte_to_value(channel, round(colour[0] * 255.0))
            lo, hi = channels_api.VALUE_RANGES[channel]
            self.values[channel] = float(min(max(value, lo), hi))
            self.brush = self.brush.with_(tool=self._previous_tool)
            services.status(f"Pick: {channels_api.LABELS[channel]} {channels_api.value_text(channel, self.values[channel])}"
                            f" - {brush_api.TOOL_LABELS[self.brush.tool]}")
            return False
        self.brush = self.brush.with_(colour=colour, tool=self._previous_tool)
        services.status(f"Pick: colour {tuple(round(c * 255) for c in colour)} - {brush_api.TOOL_LABELS[self.brush.tool]}")
        return False

    def _base_colour(self, texel: int) -> tuple[float, float, float]:
        from ..paint import files

        width, height = self.size()
        if channels_api.is_grey(self.channel):
            base = channels_api.read_base(self.obj, self.channel, width, height)
        else:
            base = files.read_base(self.obj, width, height)
        if isinstance(base, np.ndarray):
            return tuple(float(c) / 255.0 for c in base.reshape(-1, 4)[texel][:3])
        return tuple(float(c) for c in base[:3])


def _rectangle(centre, t, b, radius: float, image) -> list[tuple]:
    """An alpha tip's cursor: its rectangle around `centre` spanned by `t` (width) and `b` (height), as segments."""
    hw, hh = image.half_extents
    c = np.asarray(centre, dtype=np.float64)
    corners = [tuple(float(v) for v in c + radius * (sx * hw * t + sy * hh * b))
               for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    return [(corners[i], corners[(i + 1) % 4]) for i in range(4)]
