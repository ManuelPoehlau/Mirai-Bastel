"""LookdevRoom (AD-038 §2): the LookDev room's session state - a configuration of the same window, like the Paint Room,
but **without** an interaction session (LookDev changes no gesture, LD-D1 / LD-D2).

It holds:
- `saved_view` - the display values the room changed (`mode`, `wire`, `regions`, `tier`), None while closed;
- `studio` - the session studio (`viewport.lookdev_optics.LookdevState`; Portrait by default, kept across closing and
  opening in one session);
- `preview` - the materials a held slider shows `{ObjectId: LookMaterial}` (§18, LD-2). The material itself is
  document data since LD-2: `SceneObject.look` (Core, saved as v15, one Undo step per change through
  `ObjectLookCommand`), so it travels with Duplicate, mirror copy, Detach and the scene file. The preview is drawn
  instead of `obj.look` until the release commits (or ends) it; a scene load / reset drops it, a deleted object loses
  its row (`prune`). An object without a look is Neutral (§15 Q3);
- `last_image` - the path the last "Bild speichern" wrote (§18.4), None before;
- `preparing` - True between `open_lookdev` and the first LookDev frame while the room's programs are compiled behind
  the status line (§9);
- `area` - AD-039 §9 (S6): the panel's „Bereich“ the material controls edit, None = „Ganzes Objekt“ (`SceneObject.look`),
  else a region name (that region's entry in `SceneObject.look_regions`). View state of the session, like the studio;
  the held preview belongs to it (a new area drops the preview).

AD-040 (LD-3a): the quality manager's state (`quality`, `activity`, `auto`, `ceiling`, ...) - a machine setting and
the room's activity, never document or view state.

R-1 (§2.2) by construction: opening and closing write only these and the display fields in `saved_view`.
`look_draw` resolves an object's `LookDraw` from the object (never from the Worklight packet: no selection tint,
independent of the texture toggle, §3.3). AD-039 S7: with the material's maps that pass `look_maps.drawable` - on an
object with UVs only. AD-039 S6: with the object's region materials whose region exists in its mesh (a missing region is
skipped: drawn as the object's material), in their order, each with its region's faces.

Since the Application split, step 1 (2026-12-08, SOURCE_ARCHITECTURE §2): the room also runs itself - entering and
leaving (`enter` / `leave`), the shader preparation, the studio, effect and quality setters, the quality manager's tick
(`quality_step`), the material and „Bereich“ edits and „Bild speichern“. `Application` keeps only what spans rooms or
views: `open_lookdev` (one room at a time, the refusal), `frame_lookdev` (navigation), what holds the room Interactive
(`_quality_held`) and its thin public entry points. The object controller is passed in (as the Weight Room gets the
skeleton): the room syncs its views and commits looks through it.
"""

from __future__ import annotations

import dataclasses
import os
import time
from pathlib import Path

from viewport.lookdev_quality import AutoTier, IdleCeiling, RefineScheduler

from ..lookdev_material import LookMaterial, fallback, region_material, with_region, wrap_rgb
from ..lookdev_presets import DEFAULT_PRESET, preset as studio_preset
from ..lookdev_quality_settings import DEFAULTS as QUALITY_DEFAULTS
from ..viewport import DisplayMode

#: AD-038 §18 (LD-2): "Bild speichern" of a scene that has no file yet (gitignored; with a file: `<stem>_lookdev/`
#: beside it)
LOOKDEV_IMAGE_DIR = Path(__file__).resolve().parents[3] / "lookdev_images"


class LookdevRoom:
    #: The LookDev frames shown before the room's programs compile, so the status line is on screen during the stall.
    PREPARE_FRAMES = 2
    #: (low, high) of the studio's numeric values; a value outside is refused with a status line
    STUDIO_RANGES = {"rotation": (-360.0, 360.0), "env_intensity": (0.0, 8.0), "exposure": (-6.0, 6.0)}
    LIGHT_RANGES = {"intensity": (0.0, 10.0), "azimuth": (-360.0, 360.0), "elevation": (-90.0, 90.0),
                    "kelvin": (2500.0, 10000.0), "size": (0.0, 1.0)}

    def __init__(self, services, objects) -> None:
        self.services = services
        self.objects = objects
        self.saved_view: dict | None = None
        self.studio = studio_preset(DEFAULT_PRESET)
        #: the light the L hold turns (key / fill / rim; the panel's selection), view state of the session
        self.active_light = "key"
        self.preview: dict = {}
        self.last_image = None  # the last "Bild speichern" file (§18.4)
        self.preparing = False
        self.area: str | None = None  # AD-039 §9: the panel's „Bereich“ (None = „Ganzes Objekt“)
        # AD-040 (LD-3a): the quality manager - the machine setting (`mirai.lookdev_quality_settings`, read from
        # `quality_path`, None = in memory only; never saved with the scene), the activity tracker (exists only while
        # the room is open, Q4), Auto, the idle ceiling, the tick clock Auto's pace reads and the (state, tier) of the
        # configuration last handed to the viewport. `quality_step` drives them, once per tick.
        self.quality_path = None
        self.quality = QUALITY_DEFAULTS
        self.activity = None
        self.auto = AutoTier()
        self.ceiling = IdleCeiling()
        self.quality_clock = 0.0
        self.quality_frame = None
        # AD-046 §17: None, or how the playblast wants its pictures drawn (`_offline_step`)
        self.offline: str | None = None
        self.offline_ready = False
        # AD-040 §15.3 (LD-3b Stage 2): when the next refinement sample is due, the seconds since the refinement began
        # (the crossfade, the status line's „Fertig – 8 Samples, 0.6 s“) and the seconds it took to converge.
        self.scheduler = RefineScheduler()
        self.refine_clock = 0.0
        self.refine_took = None

    @property
    def open(self) -> bool:
        return self.saved_view is not None

    def start(self, saved_view: dict) -> None:
        self.saved_view = dict(saved_view)

    def stop(self) -> dict:
        saved, self.saved_view = self.saved_view, None
        self.preparing = False
        return saved

    def clear(self) -> None:
        """A scene load / reset: every object is new, a held preview goes (the studio stays unless the file has
        `view.lookdev`). AD-039 §9: the „Bereich“ goes back to „Ganzes Objekt“."""
        self.preview.clear()
        self.area = None

    def prune(self) -> None:
        objects = self.services.scene.objects
        for oid in [oid for oid in self.preview if oid not in objects]:
            del self.preview[oid]

    def committed(self, obj) -> LookMaterial:
        """The object's look (`SceneObject.look`), or Neutral with its `ObjectMaterial.base_color` as the colour."""
        from viewport.gl_render_store import DEFAULT_BASE_COLOR

        if obj.look is not None:
            return obj.look
        return fallback(obj.material.base_color if obj.material is not None else None, DEFAULT_BASE_COLOR)

    def material(self, obj) -> LookMaterial:
        """What the room draws for `obj` as a whole: a held slider's preview (in „Ganzes Objekt“), else
        `committed(obj)`."""
        row = self.preview.get(obj.id) if self.area is None else None
        return row if row is not None else self.committed(obj)

    @staticmethod
    def region_entry(obj, name: str):
        """AD-039 §9: `obj`'s `RegionLook` for region `name`, or None."""
        return next((entry for entry in obj.look_regions if entry.region == name), None)

    @staticmethod
    def has_region(obj, name: str) -> bool:
        regions = obj.mesh.face_regions
        return regions is not None and regions.get(name) is not None

    def committed_area(self, obj, area: str | None = None) -> LookMaterial:
        """The committed material of `area` (None = the object's, `committed`): the region's entry, or - before it has
        one - the object's material without its maps (a new region starts from what it shows now)."""
        if area is None:
            return self.committed(obj)
        entry = self.region_entry(obj, area)
        return entry.look if entry is not None else region_material(self.committed(obj))

    def area_material(self, obj) -> LookMaterial:
        """What the panel shows for `obj` in the current area: the held preview, else `committed_area`."""
        row = self.preview.get(obj.id)
        return row if row is not None else self.committed_area(obj, self.area)

    def drawn_regions(self, obj) -> tuple:
        """`obj`'s region entries as the room draws them: `look_regions` with a held preview of the current area in
        its place (or last, while it has no entry yet and a slot is free)."""
        entries = obj.look_regions
        row = self.preview.get(obj.id) if self.area is not None else None
        if row is not None:
            try:
                entries = with_region(entries, self.area, row)
            except ValueError:  # a fifth region: not drawn (its commit is refused with the reason)
                pass
        return entries

    def albedo_source(self, obj):
        """The albedo map of `obj`: its paint composite while painted, else its texture path; None without UVs."""
        if not obj.mesh.has_face_uvs():
            return None
        paint = self.services.paint_display
        if paint.shows(obj):
            return paint.texture(obj)
        return obj.texture

    def look_draw(self, obj):
        from .. import look_maps

        material = self.material(obj)
        uvs = obj.mesh.has_face_uvs()
        maps = material.maps if material.maps is not None and uvs else None
        extra = {}
        if maps is not None:
            extra = dict(roughness_map=look_maps.drawable(maps.roughness), normal_map=look_maps.drawable(maps.normal),
                         translucency_map=look_maps.drawable(maps.translucency),
                         normal_strength=maps.normal_strength, normal_green_down=maps.normal_green_down)
        if uvs:
            extra.update(self.painted_maps(obj))
        regions, faces = [], []
        mesh_regions = obj.mesh.face_regions
        for entry in self.drawn_regions(obj):
            region = mesh_regions.get(entry.region) if mesh_regions is not None else None
            if region is not None:  # AD-039 §9: a missing region is ignored
                regions.append(self._draw(obj, entry.look))
                faces.append(region.faces)
        return self._draw(obj, material, regions=tuple(regions), region_faces=tuple(faces), **extra)

    def painted_maps(self, obj) -> dict:
        """AD-037 §15: the LookDraw values of `obj`'s painted grey channels - each channel the Paint Room shows (it has
        layers, or the room prepared it) as its live composite, in place of the loaded map it starts from, with the
        painted scale (128 = the material's value)."""
        from ..paint.channels import PAINTED_MAP_SCALE

        paint = self.services.paint_display
        out = {}
        for channel in ("roughness", "translucency", "specular", "relief"):
            if not paint.shows(obj, channel):
                continue
            live = paint.texture(obj, channel)
            if live is None:
                continue
            out[f"{channel}_map"] = live
            if channel != "relief":
                out[f"{channel}_map_scale"] = PAINTED_MAP_SCALE
        return out

    def _draw(self, obj, material: LookMaterial, **extra):
        from viewport.lookdev_pass import LookDraw

        albedo = self.albedo_source(obj) if material.albedo_source == "texture" else None
        return LookDraw(base_color=material.base_color, roughness=material.roughness, specular=material.specular,
                        wrap_rgb=wrap_rgb(material), backscatter=material.backscatter,
                        backscatter_color=material.backscatter_color, albedo=albedo, **extra)

    # -- entering and leaving (AD-038 §2; the room switch around them is `Application.open_lookdev`'s) -------------

    def enter(self) -> None:
        """The room's own part of opening: `mode` Shaded, no wire, no region colours, the eye tier "full" - saved for
        the exit. Camera, textures, light rig and selection are not touched (LD-D4), nor pose, morph, gaze or SubD
        (R-1). The programs the room draws compile before the first LookDev frame, behind a status line (§9)."""
        services = self.services
        display = services.display
        saved = {"mode": display.mode, "wire": display.wireframe_overlay, "regions": display.region_tint,
                 "tier": display.eye_tier}
        display.set_mode(DisplayMode.SHADED)
        display.set_wireframe_overlay(False)
        display.region_tint = False
        display.eye_tier = "full"
        self.start(saved)
        services.apply_display()
        self.objects.sync_views()  # the LookDraws, no selection tint (LD-D3)
        services.set_hovered(None)
        viewport = services.viewport
        self.start_quality()
        if viewport is not None:
            # AD-039: the effects its programs need, the studio its environment cube shows; AD-040 §5: every
            # configuration the quality manager can reach
            self.push_effects(self.studio)
        if viewport is not None and viewport.lookdev_prepare_needed():
            self.preparing = self.PREPARE_FRAMES
            services.status("LookDev: Shader werden vorbereitet …")
        else:
            self.apply_shading()
            services.status(self.status_text())
            self.feature_status()

    def prepare_step(self) -> None:
        """Per tick while preparing: wait the frames that show the status line, then compile and switch. A cube
        rebuild never shares a call with the accumulator's first compile (`Viewport.prepare_lookdev`, AD-039 §28
        addendum); if one is still pending after the other, one more preparing cycle follows before the room shows
        the new frame."""
        self.preparing -= 1
        if self.preparing > 0:
            return
        start = time.perf_counter()
        viewport = self.services.viewport
        if viewport is not None:
            self.push_effects(self.studio)
        count = viewport.prepare_lookdev() if viewport is not None else 0
        seconds = time.perf_counter() - start
        if viewport is not None and viewport.lookdev_accum_deferred():
            self.preparing = self.PREPARE_FRAMES
            self.services.status("LookDev: Shader werden vorbereitet …")
            return
        self.apply_shading()
        if count:
            self.services.status(f"{self.status_text()} ({count} Shader in {seconds:.1f} s vorbereitet)")
        else:  # AD-039 §8: only the environment cube was prefiltered (a studio preset switch)
            self.services.status(f"{self.status_text()} (Umgebung in {seconds:.2f} s vorbereitet)")
        self.feature_status()

    def feature_status(self) -> None:
        """AD-039 §2.2: a P3 feature this GL context lacks turns its effect off; its status line is shown once."""
        viewport = self.services.viewport
        notices = viewport.take_lookdev_notices() if viewport is not None else []
        if notices:
            self.services.status(" · ".join(notices))

    def leave(self, status: str | None = "LookDev closed") -> bool:
        """Close the room: the display values as they were when it opened, the Worklight again. The session studio and
        materials stay for the next opening. True = it was open."""
        if not self.open:
            return False
        services = self.services
        saved = self.stop()
        self.preview.clear()  # a held material preview ends without a step
        self.stop_quality()
        display = services.display
        display.set_mode(saved["mode"])
        display.set_wireframe_overlay(saved["wire"])
        display.region_tint = saved["regions"]
        display.eye_tier = saved["tier"]
        self.apply_shading()
        services.apply_display()
        self.objects.sync_views()  # every LookDraw cleared: the entries are exactly today's
        if status is not None:
            services.status(status)
        services.refresh_hover()
        return True

    def apply_shading(self) -> None:
        """The viewport's shading from the room: "lookdev" with the session studio while open and prepared."""
        viewport = self.services.viewport
        if viewport is None:
            return
        if self.open and not self.preparing:
            viewport.set_shading("lookdev", self.studio)
        elif self.open and viewport.shading == "lookdev":
            pass  # AD-039 §2.1: an effect's programs compile behind the status line; the frame before stays until then
        elif viewport.shading != "worklight":
            viewport.set_shading("worklight")

    def status_text(self) -> str:
        return f"LookDev: Studio {self.studio.preset!r} - Material und Studio werden mit der Szene gespeichert"

    # -- the studio (AD-038 §6): view state - no Undo, saved in `view.lookdev` (§18) --------------------------------

    def set_studio_state(self, state) -> bool:
        """The session studio. AD-039 §8: a new studio *content* (a preset) whose environment cube is not prefiltered
        yet takes the I-10 path - the frame before stays one frame with the status line, then the prefilter (12 ms +
        the copy's 17-24 ms on the reference PC, §11.1 run 5). True = it waits for that."""
        viewport = self.services.viewport
        self.studio = state
        if self.open and not self.preparing and viewport is not None and viewport.shading == "lookdev":
            self.push_effects(state)
            if viewport.lookdev_prepare_needed():
                self.preparing = self.PREPARE_FRAMES
                self.services.status("LookDev: Umgebung wird vorbereitet …" if viewport.lookdev_cube_needed()
                                     else "LookDev: Shader werden vorbereitet …")
                return True
        self.apply_shading()
        return False

    def set_studio_preset(self, name: str) -> bool:
        """Pick a studio preset (`mirai.lookdev_presets`): lights, environment, exposure, background; the P3 effect
        switches stay. True = changed."""
        from .. import lookdev_presets

        try:
            state = lookdev_presets.preset(name)
        except ValueError as exc:
            self.services.status(str(exc))
            return False
        # AD-039 §2.1: the effect switches are the room's, not the preset's - a preset switch keeps them
        state = dataclasses.replace(state, effects=self.studio.effects)
        if state == self.studio:
            return False
        if not self.set_studio_state(state):
            self.services.status(f"LookDev: Studio {name!r}")
        return True

    def set_studio(self, **changes) -> bool:
        """Change the session studio: `rotation` (degrees about the vertical; lights and environment together),
        `env_intensity`, `exposure` (EV), `tone_curve` ("reinhard" / "clamp"), `follow_camera` ("Licht folgt Kamera"),
        `background` ((bottom rgb, top rgb), display values as picked), `background_gradient`. Rotation, intensity and
        exposure are uniforms: SH9 is never re-projected for them. True = changed."""
        state = self.studio
        for name, value in changes.items():
            bounds = self.STUDIO_RANGES.get(name)
            if bounds is not None and not (bounds[0] <= float(value) <= bounds[1]):
                self.services.status(f"LookDev: {name} needs {bounds[0]:g} .. {bounds[1]:g}")
                return False
        if "background" in changes:
            bottom, top = changes["background"]
            changes["background"] = (tuple(float(c) for c in bottom), tuple(float(c) for c in top))
            if not all(0.0 <= c <= 1.0 for colour in changes["background"] for c in colour):
                self.services.status("LookDev: background colours need 0 .. 1")
                return False
        try:
            wanted = dataclasses.replace(state, **changes)
        except (TypeError, ValueError) as exc:
            self.services.status(f"LookDev: {exc}")
            return False
        if wanted == state:
            return False
        self.set_studio_state(wanted)
        return True

    def set_light(self, which: str, **changes) -> bool:
        """Change the key, fill or rim of the session studio: `on`, `intensity`, `azimuth`, `elevation`, `kelvin`,
        `size` (the highlight's softness). Directions are in the studio's frame (fixed to the world, LD-D5). True =
        changed."""
        from viewport.lookdev_optics import LIGHT_NAMES

        if which not in LIGHT_NAMES:
            self.services.status(f"LookDev: light {which!r} is not one of {', '.join(LIGHT_NAMES)}")
            return False
        for name, value in changes.items():
            bounds = self.LIGHT_RANGES.get(name)
            if bounds is not None and not (bounds[0] <= float(value) <= bounds[1]):
                self.services.status(f"LookDev: {which} {name} needs {bounds[0]:g} .. {bounds[1]:g}")
                return False
        state = self.studio
        try:
            light = dataclasses.replace(getattr(state, which), **changes)
        except TypeError as exc:
            self.services.status(f"LookDev: {exc}")
            return False
        if light == getattr(state, which):
            return False
        self.set_studio_state(dataclasses.replace(state, **{which: light}))
        return True

    def set_active_light(self, which: str) -> bool:
        """The light the L hold turns (the panel's selection beside each light). True = changed."""
        from viewport.lookdev_optics import LIGHT_NAMES

        if which not in LIGHT_NAMES or which == self.active_light:
            return False
        self.active_light = which
        self.services.status(f"LookDev: {which.capitalize()} aktiv - L halten und die Maus bewegen dreht es")
        return True

    def drag_light(self, dx: float, dy: float, degrees_per_pixel: float) -> bool:
        """The L hold in the room: mouse motion turns the active light - dx its azimuth, dy its elevation, in the
        studio's frame, with the Worklight's sign and rate (moving right turns the light right in the default view).
        The azimuth wraps into -180..180, the elevation stops at ±90. A switched-off light is switched on. View state,
        no Undo. True = changed."""
        which = self.active_light
        light = getattr(self.studio, which)
        azimuth = (light.azimuth + dx * degrees_per_pixel + 180.0) % 360.0 - 180.0
        elevation = max(-90.0, min(90.0, light.elevation + dy * degrees_per_pixel))
        changed = self.set_light(which, azimuth=azimuth, elevation=elevation, on=True)
        if changed:
            self.services.status(f"LookDev {which.capitalize()}: Azimut {azimuth:+.1f}° · Höhe {elevation:+.1f}°")
        return changed

    def set_effect(self, name: str, on: bool) -> bool:
        """AD-039 §2.1: switch one P3 effect (`viewport.lookdev_optics.LookdevEffects`: `shadow`). View state like the
        studio (no Undo, saved in `view.lookdev.effects`); the panel's block „Effekte“. A switch whose programs are not
        compiled yet takes the I-10 path (AD-038 §17.2): the frame before stays one frame with the status line, then
        the compile. True = changed."""
        from viewport.lookdev_optics import LookdevEffects

        if name not in LookdevEffects.names():
            self.services.status(f"LookDev: no effect {name!r} ({', '.join(LookdevEffects.names())})")
            return False
        state = self.studio
        wanted = dataclasses.replace(state, effects=dataclasses.replace(state.effects, **{name: bool(on)}))
        if wanted == state:
            return False
        self.studio = wanted
        viewport = self.services.viewport
        if self.open and not self.preparing and viewport is not None:
            self.push_effects(wanted)
            if viewport.lookdev_prepare_needed():
                self.preparing = self.PREPARE_FRAMES
                self.services.status("LookDev: Shader werden vorbereitet …")
                return True
        self.apply_shading()
        self.feature_status()
        return True

    # -- the quality manager (AD-040, LD-3a): a machine setting, the activity state, Auto --------------------------

    def set_quality_path(self, path: str | Path | None) -> None:
        """AD-040 §8.2: where the quality settings live (`main.py`: `~/.mirai_bastel/lookdev_quality.json`); read once
        here, written on every change. None = in memory only (tests, the probes)."""
        from .. import lookdev_quality_settings

        self.quality_path = Path(path) if path is not None else None
        self.quality = lookdev_quality_settings.load(self.quality_path)

    def set_quality(self, **changes) -> bool:
        """AD-040 §8.1: the block „Qualität“ - `tier` (auto / hoch / mittel / entwurf), `refine` („In Ruhe
        verfeinern“), `idle_tier` (hoch / maximal / maximal64 / maximal128, §15.14), `wait` (0.1-2 s), `drag_updates`
        (every / every_2nd / frozen, the key map while a caster is dragged, Q-LD3-1). A machine setting: written to the
        settings file, never to the scene, `view.lookdev` or Undo. Refused while an interaction owns the input. A
        setting whose programs are not compiled yet takes the I-10 path (the frame before stays with the status line).
        True = changed."""
        from .. import lookdev_quality_settings

        refusal = self.material_refusal()
        if refusal is not None:
            self.services.status(refusal.replace("LookDev material", "LookDev Qualität"))
            return False
        if "wait" in changes:
            from viewport.lookdev_quality import clamp_wait

            changes["wait"] = clamp_wait(changes["wait"])
        try:
            wanted = dataclasses.replace(self.quality, **changes)
        except (TypeError, ValueError) as exc:
            self.services.status(f"LookDev Qualität: {exc}")
            return False
        if wanted == self.quality:
            return False
        before, self.quality = self.quality, wanted
        lookdev_quality_settings.save(self.quality_path, wanted)
        if (before.refine, before.idle_tier) != (wanted.refine, wanted.idle_tier):
            self.ceiling.reset()  # AD-040 §4.2: the drops belong to the idle configuration they measured
        if wanted.tier == "auto" and before.tier != "auto":
            self.auto.reset()  # Auto starts at Hoch (§2.2)
        if self.activity is not None:
            self.activity.wait = wanted.wait
        viewport = self.services.viewport
        if self.open and not self.preparing and viewport is not None and viewport.shading == "lookdev":
            self.push_effects(self.studio)
            if viewport.lookdev_prepare_needed():
                self.preparing = self.PREPARE_FRAMES
                self.services.status("LookDev: Shader werden vorbereitet …")
        return True

    def quality_tier(self) -> str:
        """The interactive tier in force: the chosen one, or Auto's."""
        return self.auto.tier if self.quality.tier == "auto" else self.quality.tier

    def quality_key(self) -> tuple:
        """What of the quality settings the frame signature holds (AD-040 §3.1) - never the activity state or the
        ceiling's drops, which are derived from the signature and the measurements."""
        q = self.quality
        return (self.quality_tier(), q.refine, q.idle_tier, q.drag_updates)

    def start_quality(self) -> None:
        """A room entry: a new activity tracker, Auto at Hoch, no drops (AD-040 §2.2 / §3.2 / §4.2)."""
        from viewport.lookdev_quality import ActivityTracker

        self.activity = ActivityTracker(self.quality.wait)
        self.auto.reset()
        self.ceiling.reset()
        self.scheduler.reset()
        self.refine_clock, self.refine_took = 0.0, None
        self.quality_frame = None

    def stop_quality(self) -> None:
        """The room closes: no tracker, no configuration, no timing - the Worklight has none of them (Q4)."""
        self.activity = None
        self.quality_frame = None
        viewport = self.services.viewport
        if viewport is not None:
            viewport.set_lookdev_config(None, reachable=())
            viewport.lookdev_timing = False

    def push_effects(self, state) -> None:
        """The room's effects and studio for the next compile (AD-039) and every configuration the quality manager can
        reach with them (AD-040 §5: `prepare_lookdev` compiles the union)."""
        from viewport.lookdev_quality import reachable

        viewport = self.services.viewport
        viewport.set_lookdev_effects(state.effects, state.studio)
        q = self.quality
        viewport.set_lookdev_reachable(reachable(q.tier, state.effects, viewport.lookdev_features(), q.refine,
                                                 q.idle_tier, q.drag_updates, state.key.size))

    def quality_step(self, dt: float, held: bool) -> None:
        """AD-040 §3.2 / §4: once per tick while the room shows LookDev, after the refreshes and `Viewport.sync` (the
        signature sees this tick's mesh state): the GPU times that arrived feed Auto (Interactive frames only, Q8) or the
        idle ceiling; the tracker advances on the frame signature; the configuration for the next frame is resolved.
        AD-040 §15.3 (LD-3b Stage 2): with refinement the tracker counts the samples the viewport accumulated, the
        scheduler says when the next one is due (the Refine times feed it), and the crossfade runs from the tick that
        entered Refine. `held` (`Application._quality_held`): something outside the room holds it Interactive."""
        from viewport.lookdev_quality import (CONVERGED, INTERACTIVE, MAX_BANDS, REFINE, accumulation_available,
                                              band_count, ceiling_ms, crossfade, resolve)

        viewport, q = self.services.viewport, self.quality
        if self.activity is None:
            self.start_quality()
        self.quality_clock += max(0.0, float(dt))
        viewport.lookdev_timing = True
        # AD-040 §15.14.6 / §15.17.5: 200 ms for the jittered-key tiers - the longest block of GPU work; §15.19: a sample
        # of the jittered key is drawn in up to MAX_BANDS such blocks before the ceiling drops it
        block_ms = ceiling_ms(q.idle_tier)
        banded = (q.idle_tier != "hoch" and "key_samples" not in self.ceiling.drops
                  and accumulation_available(viewport.lookdev_features()))
        self.ceiling.limit_ms = block_ms * (MAX_BANDS if banded else 1)
        for tag, ms in viewport.take_lookdev_gpu_times():
            if not isinstance(tag, tuple):
                continue  # a frame drawn without the room's configuration
            state, tier, refine, *band = tag
            if state == INTERACTIVE and q.tier == "auto":
                self.auto.feed(ms, tier, self.quality_clock)
            elif state in (REFINE, CONVERGED) and refine and q.refine:
                if band:
                    ms = self.scheduler.feed_band(ms, *band)
                    if ms is None:
                        continue
                self.ceiling.feed(ms)
                self.scheduler.feed(ms)
        if q.tier == "auto" and self.auto.available and viewport.lookdev_timer_available() is False:
            self.auto.unavailable()  # AD-040 §4.1: Auto holds Mittel
        tier = self.quality_tier()
        features = viewport.lookdev_features()
        signature = viewport.lookdev_signature(self.services.viewport_size, self.quality_key())
        key_size = self.studio.key.size  # AD-040 §15.4: Maximal's sample count follows the key's size
        if self.offline is not None:
            self._offline_step(tier, features, signature)
            return
        idle = resolve(tier, self.studio.effects, features, q.refine, REFINE, q.idle_tier, self.ceiling.drops,
                       q.drag_updates, key_size)
        done = viewport.lookdev_samples() if idle.samples > 1 else None
        self.activity.samples = idle.samples if done is not None else 1
        was_idle = self.activity.idle
        state = self.activity.step(signature, held, dt, done)
        config = resolve(tier, self.studio.effects, features, q.refine, state, q.idle_tier, self.ceiling.drops,
                         q.drag_updates, key_size)
        if not self.activity.idle:
            self.refine_clock, self.refine_took = 0.0, None
            self.scheduler.restart()
        elif was_idle:
            self.refine_clock += max(0.0, float(dt))
        if state == CONVERGED and self.refine_took is None:
            self.refine_took = self.refine_clock
        elif state == REFINE:
            self.refine_took = None
        self.scheduler.bands = band_count(self.scheduler.last_ms, block_ms) if banded and config.key_samples else 1
        sample = state == REFINE and config.samples > 1 and self.scheduler.due(self.quality_clock)
        self.quality_frame = (state, tier)
        # AD-040 §15.2: the signature as the key turns the stored frame on (a still room composites it); §15.3: with
        # samples, the due flag and the crossfade
        viewport.set_lookdev_config(config, tag=(state, tier, q.refine), key=signature, sample=sample,
                                    fade=crossfade(self.refine_clock) if self.activity.idle else 1.0,
                                    bands=self.scheduler.bands)

    def _offline_step(self, tier: str, features, signature) -> None:
        """AD-046 §17: the playblast's pictures instead of the room's activity states. "fast" = the tier Hoch in every
        picture, never a stored one; "fine" = the idle frame, one sample per draw without the scheduler's pauses, until
        `offline_ready`: the mean holds all samples of this very signature. The idle ceiling's drops are left out (nobody
        waits for a frame here, and without the jittered key fill and rim are not occluded, AD-040 §15.17)."""
        from viewport.lookdev_quality import REFINE, SETTLING, resolve

        viewport, q = self.services.viewport, self.quality
        key_size = self.studio.key.size
        if self.offline == "fine":
            config = resolve(tier, self.studio.effects, features, True, REFINE, q.idle_tier, (),
                             q.drag_updates, key_size)
            self.offline_ready = config.samples <= 1 or viewport.lookdev_refined(signature, config)
            viewport.set_lookdev_config(config, key=signature, sample=True)
        else:
            config = resolve("hoch", self.studio.effects, features, False, SETTLING, q.idle_tier, (), q.drag_updates,
                             key_size)
            viewport.set_lookdev_config(config)

    def activity_state(self) -> str | None:
        """AD-040 §3.2: the room's activity state (interactive / settling / refine / converged), None while closed."""
        return self.activity.state if self.activity is not None else None

    def quality_status(self) -> str:
        """AD-040 §8.1: the block's status line („Interaktiv – Mittel (Auto: 14 ms > 12 ms)“, „Ruhe – Maximal“)."""
        from viewport.lookdev_quality import INTERACTIVE, accumulation_available, status_line

        q, viewport = self.quality, self.services.viewport
        state = self.activity.state if self.activity is not None else INTERACTIVE
        config = viewport.lookdev_config if viewport is not None else None
        progress = None
        samples = viewport.lookdev_samples() if viewport is not None else None
        if self.activity is not None and config is not None and config.samples > 1 and samples is not None:
            took = self.refine_took if self.refine_took is not None else self.refine_clock
            progress = (samples, config.samples, took)  # the samples in the mean the room shows
        features = viewport.lookdev_features() if viewport is not None else None
        return status_line(state, self.quality_tier(), self.auto if q.tier == "auto" else None, q.refine,
                           q.idle_tier, self.ceiling, progress, accumulation_available(features))

    def effect_tiers(self) -> dict:
        """AD-040 §8.1: per effect held back by the configuration in force, where it is drawn („aktiv in: Hoch, Maximal“
        / „in Ruhe“) - an effect not held back has no entry."""
        from viewport.lookdev_quality import held_back

        viewport = self.services.viewport
        config = viewport.lookdev_config if viewport is not None and self.open else None
        if config is None:
            return {}
        q = self.quality
        features = viewport.lookdev_features()
        return held_back(config, self.studio.effects, features, q.tier, q.refine, q.idle_tier)

    def effect_reasons(self) -> dict:
        """Why each P3 effect is greyed in the panel (None = available): a feature this context lacks, or the effect
        it needs being off (`lookdev_optics.effect_reasons`)."""
        from viewport.lookdev_optics import effect_reasons

        viewport = self.services.viewport
        features = viewport.lookdev_features() if viewport is not None else None
        return effect_reasons(self.studio.effects, features)

    # -- the materials (AD-038 §7): document data since LD-2 (`SceneObject.look`, one Undo step each) ---------------

    def material_targets(self) -> list:
        """The objects a material change applies to: the selected objects in mode `4` (eyes and References left out -
        an eye keeps its own panel), else the edit object."""
        from core import ObjectState

        scene = self.services.scene
        chosen = [scene.objects[oid] for oid in sorted(self.objects.highlighted(), key=int) if oid in scene.objects]
        if not chosen:
            chosen = [scene.edit_object]
        return [obj for obj in chosen
                if obj.eye is None and obj.state is not ObjectState.REFERENCE and obj.state is not ObjectState.GROUP]

    def set_wire(self, on: bool) -> bool:
        """The wire overlay inside the room (the panel's "Wire"); closing the room restores the value from before."""
        display = self.services.display
        if bool(on) == display.wireframe_overlay:
            return False
        display.set_wireframe_overlay(bool(on))
        self.services.apply_display()
        return True

    def set_flat(self, on: bool) -> bool:
        """Flat inside the room (the panel's "Flat"; the display mode Flat / Shaded): the skin is drawn with one normal
        per polygon. Closing the room restores the mode from before. True = changed."""
        display = self.services.display
        if bool(on) == (display.mode is DisplayMode.FLAT_SHADED):
            return False
        display.set_mode(DisplayMode.FLAT_SHADED if on else DisplayMode.SHADED)
        self.services.apply_display()
        self.display_changed()
        return True

    def display_changed(self) -> None:
        """After a display change while open (the panel's "Flat", a display-mode key): a Flat program not compiled yet
        takes the I-10 path (one frame with the status line, then the compile) instead of a hitch in the draw."""
        viewport = self.services.viewport
        if self.open and not self.preparing and viewport is not None and viewport.lookdev_prepare_needed():
            self.preparing = self.PREPARE_FRAMES
            self.services.status("LookDev: Shader werden vorbereitet …")

    def eye_selected(self) -> bool:
        """An eye is among the selected objects (the panel says its values stay in the panel "Auge")."""
        objects = self.services.scene.objects
        return any(objects[oid].eye is not None for oid in self.objects.highlighted() if oid in objects)

    def material_refusal(self) -> str | None:
        owner = self.services.interaction_owner
        if owner is not None:
            return f"LookDev material: not while the {owner} interaction runs"
        return None

    def _targets_or_status(self) -> list | None:
        refusal = self.material_refusal()
        if refusal is not None:
            self.services.status(refusal)
            return None
        targets = self.material_targets()
        if not targets:
            self.services.status("LookDev material: no object (eyes keep the panel Auge)")
            return None
        return targets

    # AD-039 §9 (S6): the panel's „Bereich“ - „Ganzes Objekt“ (None: `SceneObject.look`) or a face region of the targets
    # (its entry in `SceneObject.look_regions`). The material controls edit the area; the maps stay the object's.

    def area_choices(self) -> list[tuple[str, bool, bool]]:
        """The regions the „Bereich“ offers for the material targets: `(name, has an entry, missing)` - the targets'
        mesh regions in their order, then entries whose region no target's mesh has any more (missing: kept, not
        drawn)."""
        targets = self.material_targets()
        names: list[str] = []
        for obj in targets:
            regions = obj.mesh.face_regions
            names += [r.name for r in (regions.regions if regions is not None else ()) if r.name not in names]
        for obj in targets:
            names += [entry.region for entry in obj.look_regions if entry.region not in names]
        return [(name, any(self.region_entry(obj, name) is not None for obj in targets),
                 not any(self.has_region(obj, name) for obj in targets)) for name in names]

    def set_area(self, name: str | None) -> bool:
        """The „Bereich“ the material controls edit: None = „Ganzes Objekt“, else a region the targets have (or had:
        an entry of a missing region). View state, no Undo; a held preview ends. True = changed."""
        if name is not None and name not in [choice[0] for choice in self.area_choices()]:
            self.services.status(f"LookDev Bereich: keine Region {name!r} an der Auswahl")
            return False
        if name == self.area:
            return False
        self.end_material_preview()
        self.area = name
        self.objects.sync_views()
        self.services.status("LookDev Bereich: Ganzes Objekt" if name is None else f"LookDev Bereich: Region {name!r}")
        return True

    def _area_targets_or_status(self) -> list | None:
        """The material targets of the current area: every target for „Ganzes Objekt“, else those whose mesh has the
        region or that have its entry (None + status line when none)."""
        targets = self._targets_or_status()
        area = self.area
        if targets is None or area is None:
            return targets
        targets = [obj for obj in targets if self.has_region(obj, area) or self.region_entry(obj, area) is not None]
        if not targets:
            self.services.status(f"LookDev Bereich {area!r}: keine Auswahl hat diese Region")
            return None
        return targets

    def _commit(self, targets: list, make, label: str) -> bool:
        """One Undo step for the current area: `make(obj)` is the area's new material (None = none: the object's look
        removed, or the region's entry). A fifth region refuses the whole step with the reason."""
        from .. import lookdev_material

        area = self.area
        if area is None:
            return self.objects.commit_looks([(obj, obj.look, make(obj)) for obj in targets], label)
        changes = []
        for obj in targets:
            try:
                changes.append((obj, obj.look_regions, lookdev_material.with_region(obj.look_regions, area, make(obj))))
            except ValueError as exc:
                self.services.status(f"{exc} ({obj.name!r})")
                self.objects.sync_views()
                return False
        return self.objects.commit_looks(changes, f"{label} · {area}", field="look_regions")

    def move_region(self, step: int) -> bool:
        """AD-039 §9: the current area's entry one place up (`step` -1: drawn under the later ones) or down (+1: over
        them) on every target that has it; one Undo step. True = changed."""
        from .. import lookdev_material

        area = self.area
        if area is None:
            self.services.status("LookDev: erst einen Bereich wählen")
            return False
        targets = self._area_targets_or_status()
        if targets is None:
            return False
        self.preview.clear()
        changes = [(obj, obj.look_regions, lookdev_material.moved_region(obj.look_regions, area, step))
                   for obj in targets]
        changed = self.objects.commit_looks(changes, f"LookDev Reihenfolge · {area}", field="look_regions")
        if changed:
            self.services.status(f"LookDev Bereich {area!r} {'nach oben' if step < 0 else 'nach unten'}"
                                 " (bei Überlappung gewinnt der untere)")
        return changed

    def set_material(self, name: str) -> bool:
        """Give the material targets the preset `name` (`mirai.lookdev_material`): `SceneObject.look`, one Undo step,
        saved with the scene (AD-038 §18, LD-2). AD-039 §9: in a region's „Bereich“ the region's entry (added last
        when it has none; at most four). True = changed."""
        from .. import lookdev_material

        try:
            material = lookdev_material.preset(name)
        except ValueError as exc:
            self.services.status(str(exc))
            return False
        targets = self._area_targets_or_status()
        if targets is None:
            return False
        self.preview.clear()
        # AD-039 §10: a preset has no maps; the object's maps stay (like an eye preset keeps its images)
        area = self.area
        changed = self._commit(
            targets, (lambda obj: lookdev_material.keep_maps(material, obj.look)) if area is None else
            (lambda obj: material), f"LookDev {name}")
        if changed:
            where = "" if area is None else f" (Region {area!r})"
            self.services.status(f"LookDev material {name!r}{where}: {', '.join(repr(o.name) for o in targets)}")
        return changed

    def set_map(self, kind: str, path: str | Path | None) -> bool:
        """AD-039 §10 (S7): the material targets' `kind` map ("roughness" / "normal" / "translucency") is the image at
        `path` (stored absolute, copied beside the scene on save), None removes it; one Undo step for all targets. A
        target without a look gets the Neutral fallback with the map. Refused with the reason (status line) for a
        missing file, an unknown format or an image above `look_maps.MAX_SIZE`. The maps use the object's UVs; an
        object without UVs keeps the map but draws without it. True = changed."""
        from .. import look_maps, lookdev_material

        if kind not in look_maps.KINDS:
            self.services.status(f"LookDev map: one of {', '.join(look_maps.KINDS)}, not {kind!r}")
            return False
        label = look_maps.LABELS[kind]
        note = ""
        if path is not None:
            path = Path(os.path.abspath(path))
            if not path.is_file():
                self.services.status(f"LookDev {label}: {path} nicht gefunden")
                return False
            result = look_maps.check(path)
            if not result.usable:
                self.services.status(f"LookDev {label}: {path.name}: {result.problem}")
                return False
            note = f" ({result.note})" if result.note else ""
        targets = self._targets_or_status()
        if targets is None:
            return False
        self.preview.clear()
        value = None if path is None else str(path)
        changes = [(obj, obj.look, lookdev_material.with_map(self.committed(obj), kind, value)) for obj in targets]
        changes = [(obj, before, after) for obj, before, after in changes if (before.maps if before else None)
                   != after.maps]
        changed = self.objects.commit_looks(changes, f"LookDev {label}")
        if changed:
            names = ", ".join(repr(obj.name) for obj, _, _ in changes)
            what = "entfernt" if path is None else path.name + note
            no_uvs = [obj.name for obj, _, _ in changes if not obj.mesh.has_face_uvs()]
            self.services.status(f"LookDev {label} {what}: {names}"
                                 + (f" - ohne UVs nicht sichtbar: {', '.join(no_uvs)}" if no_uvs else ""))
        return changed

    def _values(self, targets: list, changes: dict) -> dict | None:
        """`{oid: material}` of the targets' committed materials with `changes` (None + status line = refused)."""
        from ..lookdev_material import with_values

        try:
            return {obj.id: with_values(self.committed_area(obj, self.area), **changes) for obj in targets}
        except (TypeError, ValueError) as exc:
            self.services.status(f"LookDev material: {exc}")
            return None

    def set_material_values(self, **changes) -> bool:
        """Change values of the targets' material (`base_color`, `albedo_source`, `roughness`, `specular`, `wrap`,
        `backscatter`, `backscatter_color`; AD-039 §10 the normal map's `normal_strength` and `normal_green_down`, on
        targets that have maps); the preset name stays, marked "angepasst" (not for the map values). One Undo step (a
        slider's release); a held preview ends. AD-039 §9: in a region's „Bereich“ its entry (created from what the region
        shows). True = changed."""
        targets = self._area_targets_or_status()
        if targets is None:
            self.end_material_preview()
            return False
        updated = self._values(targets, changes)
        self.preview.clear()
        if updated is None:
            self.objects.sync_views()
            return False
        changed = self._commit(targets, lambda obj: updated[obj.id], "LookDev material")
        if not changed:
            self.objects.sync_views()  # the preview (if any) is gone: the committed values again
        return changed

    def preview_material_values(self, **changes) -> bool:
        """A held slider or colour picker (AD-038 §7 / §18): the targets drawn with `changes`, nothing in the document
        changes, no Undo step - until `set_material_values` (the release) or `end_material_preview`. True = the drawing
        changed."""
        if self.material_refusal() is not None:
            return False
        targets = self.material_targets()
        area = self.area
        if area is not None:
            targets = [obj for obj in targets if self.has_region(obj, area) or self.region_entry(obj, area) is not None]
        if not targets:
            return False
        updated = self._values(targets, changes)
        if updated is None:
            return False
        preview = self.preview
        if all(preview.get(oid) == m for oid, m in updated.items()) and len(preview) == len(updated):
            return False
        preview.clear()
        preview.update(updated)
        self.objects.sync_views()
        return True

    def end_material_preview(self) -> bool:
        """The preview ends without a step: the committed materials again. True = a preview was shown."""
        if not self.preview:
            return False
        self.preview.clear()
        self.objects.sync_views()
        return True

    def reset_material(self) -> bool:
        """"Zurücksetzen": the targets lose their look (`SceneObject.look = None`) and draw the Neutral fallback again;
        one Undo step. AD-039 §9: in a region's „Bereich“ the region loses its entry (it draws the object's material
        again); the other regions' entries stay either way. True = changed."""
        targets = self._area_targets_or_status()
        if targets is None:
            return False
        self.preview.clear()
        area = self.area
        changed = self._commit(targets, lambda obj: None, "LookDev reset")
        if changed:
            names = ", ".join(repr(o.name) for o in targets)
            self.services.status(f"LookDev material: {names} Neutral (kein Material)" if area is None
                                 else f"LookDev Region {area!r}: {names} wieder mit dem Material des Objekts")
        return changed

    # -- „Bild speichern“ (AD-038 §18, LD-2) --------------------------------------------------------------------

    def image_path(self) -> Path:
        """Where "Bild speichern" writes: `<scene stem>_lookdev/<stem>_<date-time>.png` beside the scene file, else
        `lookdev_images/` in the repository (gitignored); a number is added when the name exists."""
        from .. import texture_files

        scene_path = self.services.scene_path
        stem = "lookdev" if scene_path is None else texture_files.scene_stem(scene_path)
        folder = LOOKDEV_IMAGE_DIR if scene_path is None else scene_path.parent / f"{stem}_lookdev"
        name = f"{stem}_{time.strftime('%Y%m%d-%H%M%S')}"
        path, n = folder / f"{name}.png", 2
        while path.exists():
            path, n = folder / f"{name}_{n}.png", n + 1
        return path

    def save_image(self, path: str | Path | None = None) -> bool:
        """"Bild speichern": a PNG of the current LookDev view **without overlays** (no wire, gizmo, HUD or panels), at
        window resolution - written in the next frame (one extra render of the meshes into the back buffer,
        `glReadPixels`, then the normal frame). A screenshot of what the room shows, not a render export (P5). Nothing
        in the document changes. True = requested."""
        if not self.open:
            self.services.status("LookDev image: only inside the LookDev room")
            return False
        if self.preparing:
            self.services.status("LookDev image: the room is still preparing its shaders")
            return False
        viewport = self.services.viewport
        if viewport is None:
            self.services.status("LookDev image: no viewport")
            return False
        target = Path(os.path.abspath(path)) if path is not None else self.image_path()
        viewport.request_capture(lambda rgba: self._write_image(target, rgba))
        self.services.status("LookDev image: wird gespeichert …")
        return True

    def _write_image(self, path: Path, rgba) -> None:
        from ..iris_import import encode_png

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_bytes(encode_png(rgba))
            os.replace(tmp, path)
        except OSError as exc:
            self.services.status(f"LookDev image: not written ({exc})")
            return
        self.last_image = path
        self.services.status(f"LookDev image saved: {path} ({rgba.shape[1]}×{rgba.shape[0]}) – "
                             f"{self._capture_state_text()}")

    def _capture_state_text(self) -> str:
        """AD-040 §7: what the saved image shows - the configuration in force when it was rendered („interaktiv
        (Hoch)“, „Ruhe (Maximal)“); LD-3b (§15.5) adds the refinement's progress: „Ruhe (Maximal, verfeinert 8/8)“,
        „Ruhe (Hoch, Verfeinerung 3/8)“, or „Ruhe (Maximal, ohne Verfeinerung)“ when a backdrop photo behind made the
        capture render."""
        from viewport.lookdev_quality import CONVERGED, REFINE, TIER_LABELS

        frame = self.quality_frame
        if frame is None:
            return "interaktiv"
        state, tier = frame
        q = self.quality
        if state in (REFINE, CONVERGED):
            name = TIER_LABELS[q.idle_tier if q.refine else tier]
            viewport = self.services.viewport
            config = viewport.lookdev_config if viewport is not None else None
            if not q.refine or config is None or config.samples <= 1:
                return f"Ruhe ({name})"
            refined = viewport.capture_refined
            if refined is None:
                return f"Ruhe ({name}, ohne Verfeinerung)"
            n, total = refined
            return f"Ruhe ({name}, verfeinert {n}/{total})" if n >= total else \
                f"Ruhe ({name}, Verfeinerung {n}/{total})"
        return f"interaktiv ({TIER_LABELS[tier]})"
