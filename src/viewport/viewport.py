"""Viewport — Fassade, die RenderMesh + Overlay + Camera-Bindung zu einer
einzigen Integrationsstelle für `src.mirai`/Entry-Points zusammenfasst.

Diese Klasse ist bewusst dünn: Sie enthält KEINE eigene Update-Logik
(das lebt in `RenderMesh`/`DerivedGeometry`/`SelectionOverlay`), sondern nur
Verdrahtung + einen stabilen Aufrufpfad:

    viewport.on_vertices_moved({vid, ...})   # nach einer Core-Operation
    viewport.on_topology_changed()           # nach add_face/split_edge/...
    viewport.on_selection_changed()          # nach selection.set(...)/toggle(...)
    viewport.on_camera_changed()             # nach camera.orbit()/pan()/dolly()
    viewport.sync()                          # einmal pro Frame vor dem Draw
    viewport.render()                        # Draw-Call (nur mit GL-Backend sinnvoll)

Punkt-Overlay (WP-06 B2b, AD-018 §7 Addendum): `sync()` berechnet die
Weltpositionen der Punkt-Layer (`SelectionOverlay.point_layers()`) neu, wenn
sich Selektion/Hover, Vertex-Positionen oder Topologie geändert haben, und
hält sie in `point_positions` (auch headless beobachtbar). Ist ein
`point_overlay_type` übergeben (z. B. `GLPointOverlay`), werden sie dorthin
weitergereicht und in `render()` nach dem Mesh gezeichnet. Das Base-Mesh
wird dabei nie neu aufgebaut.

Display (WP-06 B5a, E36-E40): `set_display(show_faces, show_edges, flat)` ist
die schlichte Setter-API — der Viewport kennt kein `DisplayState` (das lebt
in `src.mirai`). Flat Shading und Polygon-Offset reicht er per Duck-Typing an
den Store weiter (`set_draw_style`, nur `GLRenderStore`). Edges sind ein
eigenes Linien-Overlay: `sync()` berechnet `edge_segments` neu, wenn Vertices
bewegt wurden oder die Topologie sich geändert hat — und nur, solange Edges
sichtbar sind (Zähler `line_overlay_rebuilds`). Ein `line_overlay_type`
(z. B. `GLLineOverlay`) bekommt sie und zeichnet sie in `render()` zwischen
Mesh und Punkten. Kann das Overlay den Wire aus den GL-Buffern des RenderMesh zeichnen,
das ihn zeigt (`GLLineOverlay.draw_mesh_wire`, Audit 2026-11-10 §I.2), entfällt dieser
Neuaufbau ganz: der Wire liest die Positionen des Mesh-Buffers über dessen Edge-Slots, und
`edge_segments` wird nur noch beim Lesen berechnet (Tests, Diagnose).

Edge-/Face-Auswahl (WP-06 B5b, E44/E45): `sync()` berechnet mit den Punkten
auch `line_layers` (gehoverte/selektierte Edges als Segmente) und
`face_layers` (gehoverte/selektierte Faces als Dreiecke) aus
`SelectionOverlay` neu — gleiche Dirty-Auslöser wie die Punkte. Ein
`face_overlay_type` (z. B. `GLTriangleOverlay`) bekommt die Dreiecke, die
Edge-Layer gehen an dasselbe `line_overlay` wie die Wire-Segmente.
Zeichenreihenfolge: Mesh → Wire → Faces → Edges → Tool-Linien → Zusatz-Overlays
(H1) → Punkte.

Tool-Layer (WP-06 B7, Knife-Session): `set_tool_overlay(points, segments)`
nimmt fertige Weltpositionen für `overlay.TOOL_LAYERS` entgegen (der
Viewport kennt kein Knife) und reicht sie sofort an Punkt- bzw. Linien-
Overlay weiter; sichtbar headless in `tool_point_layers`/`tool_line_layers`.
Gezeichnet werden sie nach den Selection-Layern (Linien: Pfad-Edges mit
Depth-Test, Preview ohne; Punkte wie alle Punkte ohne Depth-Test). AD-SYM-03
Slice 6c: `overlay.TOOL_SYMMETRY_LAYERS` (Spiegelseite, nicht geschnittener Teil,
abgelehntes Hover-Ziel) laufen über denselben Weg; der Viewport kennt auch dafür
weder Knife noch Symmetrie, nur Layer-Namen, Farben und Tiefenverhalten.

Zusatz-Overlays (WP-SYM-LAB-03 H1): `add_overlay(o)` hängt ein Overlay eines
Hosts an (z. B. die Marker des Symmetry Lab); der Viewport kennt weder seine
Layer noch seine Farben. Vertrag (Duck-Typing): `o.sync(mesh, selection)` läuft
in `sync()`, wenn seit dem letzten `sync()` Selektion/Hover, Vertex-Positionen
oder Topologie gemeldet wurden, beim ersten `sync()` nach `add_overlay` oder
wenn `o.dirty` gesetzt ist (das Overlay setzt `dirty` selbst zurück);
`o.draw(camera_uniforms)` läuft in `render()` nach den Tool-Linien und vor dem
Punkt-Overlay. Ohne Zusatz-Overlay ändert sich nichts.

Objekt-Einträge (AD-021 M1, §4.4 "Drawing"): `set_object_entry(key, mesh, base_color)`
zeichnet ein weiteres Mesh (ein anderes Objekt der Scene) als eigenen `RenderMesh` - ohne
`SelectionOverlay` und ohne Punkt-/Linien-/Flächen-Overlays, denn die Selection hält nackte
IDs des Edit-Objekts, die in einem anderen Mesh gleichlautende Elemente aufleuchten ließen
(AD-021 F-2, review R-5). `self.mesh` bleibt das Mesh des Edit-Objekts; nur dessen Eintrag
trägt die Overlays. Der Schlüssel ist für den Viewport opak (die App nimmt die ObjectId);
`base_color` (None = Standardfarbe) ist der einzige Look-Parameter. Gezeichnet nach dem Edit-Mesh,
mit `show_faces` wie dieses.

Platzierung (AD-021 M2-1, E-9): `set_model_matrix(m)` setzt die Objekt -> Welt-Matrix des
Edit-Objekts (None = Identität). Das Mesh bekommt sie als Uniform; alle Overlays des Edit-
Objekts (Punkte, Linien, Flächen, Tool-Layer, Zusatz-Overlays) zeichnen mit `view·model` statt
`view` - ihre Positionen bleiben Objektraum wie das Mesh, keine Overlay-Shader-Änderung. Jeder
Objekt-Eintrag hat seine eigene Matrix (`set_object_entry(..., model_matrix=)`).

Edit-Objekt wechseln (AD-021 M2-4, E-14): `set_edit_mesh(mesh, model_matrix)` baut den Eintrag
mit den Overlays für ein anderes Mesh neu auf; `self.mesh` ist danach dieses Mesh.

Referenz-Anzeige (AD-021 M2-0, §7.3): ein Eintrag mit `ignores_wireframe=True` wird auch im
Wireframe gezeichnet (RD-3); `alpha < 1` zeichnet ihn als Ghost (RD-1) - nach allen opaken
Einträgen, geblendet, ohne Depth-Write, damit das Edit-Objekt darin sichtbar bleibt.

Worklight (Shading Lab, in die App übernommen 2026-10-15): `set_light(rig)` setzt ein
`light_rig.LightRig`; `render()` löst es pro Frame mit der gebundenen Kamera auf
(`light_uniforms()`) und reicht die Uniforms per Duck-Typing (`set_light_uniforms`, nur
`GLRenderStore`) an das Edit-Mesh und alle Objekt-Einträge. Start: "Raitt 2:1", Kamera.
Glanz (2026-10-23, `material.py`): `set_surface_finish(finish)` legt Specular/Glossiness in jedes
Material, das der Viewport bindet (Edit-Mesh, Ersatzfläche, Objekt-Einträge) - ein Material-Update,
keine Geometrie. Material pro Objekt (AD-024 §4): `set_object_entry(..., finish=)` und
`set_edit_base_color(color, finish=)` geben einem Eintrag einen eigenen Glanz (None = der von
`set_surface_finish`); `set_surface_finish` setzt alle Einträge auf den neuen Glanz zurück, der Host
gibt danach die eigenen wieder.

Ersatzfläche (AD-013 Addendum H7, 2026-10-16): `set_surface_provider(p)` lässt einen Host
die Flächen des Edit-Mesh durch ein eigenes, daraus abgeleitetes Mesh ersetzen (z. B. die
Subdivision-Vorschau des SubD Lab); der Viewport kennt kein Verfahren. Vertrag (Duck-Typing):
`p.sync(mesh, selection) -> set[VertexId]` läuft in `sync()` bei denselben Auslösern wie die
Zusatz-Overlays (H1) und gibt die bewegten Vertices von `p.surface_mesh` zurück; `p.surface_mesh`
(ein `core.Mesh`, eine schreibgeschützte Sicht mit dessen Abfrage-API und `watch()` - seit 2026-11-11 (O1)
die Morph-Mischung und die Pose als Positionstabelle über der Topologie des Edit-Mesh -, oder None = aus) ist
danach das zu zeichnende Mesh - ein anderes Objekt als beim letzten `sync()` heißt neu aufbauen. Gelesen werden
nur Abfragen (Topologie, `vertex_position`, UVs) und das Journal; der Viewport schreibt nie hinein. Optional
(2026-11-13, O3 Stufe 2, AD-032 §11.3): hat das Flächen-Mesh `position_array()` / `table_slots()` und das Journal
`slot_moves()`, übernimmt der RenderMesh bewegte Positionen als Arrays statt einzeln (`render_mesh.py`); die bewegte
Menge darf dann eine schreibgeschützte Menge sein, die ihre IDs erst beim Lesen bildet - der Viewport kopiert sie nicht. Der
Viewport besitzt dafür einen `RenderMesh` ohne `SelectionOverlay` mit Kamera, Material, Licht, Flat/Smooth
und Matrix des Edit-Mesh und zeichnet ihn bei `show_faces` an dessen Stelle. Wire, Auswahl, Tool- und Zusatz-Overlays bleiben auf dem
Edit-Mesh (dem Käfig), Picking ist nicht betroffen (außer über die Käfig-Quelle, unten). Kamera-Änderungen erreichen die Fläche in
jedem `sync()` wie die Objekt-Einträge, ohne den Provider zu fragen. Ohne Provider ändert sich nichts.
Optional (2026-10-23, SubD in Production): `p.surface_topology_changed` True nach `p.sync(...)` heißt
"dasselbe Mesh-Objekt, Topologie in place geändert" - der Viewport markiert dann die Topologie des
Flächen-RenderMesh (inkrementeller Abgleich über das Journal, AD-023) statt nur bewegter Vertices.
Die Ersatzfläche zeichnet immer mit Polygon-Offset (Host-Linien liegen auf ihr), und mit
`p.replaces_wire` True lässt `render()` den Wire des Edit-Mesh weg, solange die Fläche gezeichnet wird
(der Host zeigt die Kanten selbst, `wire_drawn()`).
Optional (2026-10-27, Morph-Ziel in Production, AD-025 §15): `p.wire_follows_surface` True heißt, die Ersatzfläche hat
dieselben IDs und Kanten wie das Edit-Mesh, nur andere Positionen (die Morph-Mischung) - dann zeichnet der Wire die Kanten
an den Positionen der Ersatzfläche, solange es eine gibt. Auswahl, Hover und Picking folgen ihr nur über die
Käfig-Quelle (2026-11-03, unten).
Optional (2026-10-27, AD-025 Phase 5): `p.entry_topology_changed` (Menge von Eintrags-Schlüsseln) heißt dasselbe wie
`surface_topology_changed` für die Ersatzflächen der Objekt-Einträge (H7-E).

Anzeige-Zustand auf der Ersatzfläche (2026-11-04, Audit Hide/Show + Region Colours; AD-013 H7-Notiz): jede Fläche, die für
das Edit-Mesh gezeichnet wird, zeigt dessen Hide / Isolate (`set_hidden`) und Regionsfarben (`set_face_tints`), gleich welcher
Provider sie liefert. Eine ID-identische Fläche (`p.wire_follows_surface` True: die Morph-Mischung, die Pose) bekommt die
Mengen des Edit-Mesh unverändert; eine abgeleitete (SubD) über `p.set_hidden(vertices, faces)` / `p.hidden_key` /
`p.hidden_surface_faces()` / `p.surface_face_tints(tints)` (Provenienz). Ein neu gesetzter Provider erfährt die aktuelle
versteckte Menge sofort (`set_surface_provider`), und jeder neue Flächen-RenderMesh bekommt beides neu - auch für dasselbe
Flächen-Mesh. Picking folgt derselben Menge (`gpu_pick_mesh`).

H7-E (2026-10-17, Morph Lab): Ersatzfläche auch für **Objekt-Einträge**. Optional liest der Viewport nach
`p.sync(...)` `p.entry_surfaces` (`dict[key, Mesh]`, `key` wie bei `set_object_entry`) und `p.entry_moved`
(`dict[key, set[VertexId]]`, bewegte Vertices je Mesh; fehlt ein Key, gilt "neu aufgebaut/unverändert"). Für jeden
Key mit vorhandenem Eintrag zeichnet der Viewport an dessen Stelle einen eigenen `RenderMesh` des Ersatz-Meshes mit
Kamera, Material, Matrix, Alpha und Flat/Smooth des Eintrags (jeden Frame nachgeführt); ein Key ohne Eintrag oder ein
Eintrag ohne Ersatz wird wie bisher gezeichnet. Fehlt das Attribut, ändert sich nichts.

Käfig-Quelle (2026-11-03, MODELING_ON_DEFORMED_SURFACES §15, AD-013 H7-R2-Addendum): `set_cage_source(fn)`
gibt dem Viewport eine Funktion, die nach dem Provider-Sync den **gezeigten Käfig** liefert - ein Mesh (oder eine
Sicht mit dessen Abfrage-API, s. o.) mit den IDs und der Topologie des Edit-Mesh an den gezeichneten Positionen
(die Morph-Mischung, seit 2026-11-17 in einer Pose die gepostete Fläche, §16) oder None
(= das Edit-Mesh selbst). Ist einer gesetzt, lesen Auswahl-, Hover-, Kanten- und Flächen-Overlays seine
Positionen (`overlay_mesh()`), ebenso Zusatz-Overlays mit `follows_cage = True`; der GPU-Pick zeichnet sein
ID-Buffer aus diesem Käfig (`gpu_pick_mesh()`: der RenderMesh der Ersatzfläche, wenn sie der Käfig ist, sonst
ein eigener, nie gezeichneter RenderMesh, z. B. unter SubD). Der Käfig wird nie zurückgeschrieben. Ohne Quelle
oder mit None ändert sich nichts.

Kein Fenster-/Event-Loop-Code hier (siehe Paket-Docstring in `__init__.py`).
"""

from __future__ import annotations

import weakref
from contextlib import contextmanager
from dataclasses import replace

from core import Mesh, Selection, VertexId

from .gl_line_overlay import WIRE_LAYER
from .overlay import (
    HOVER_LAYER,
    SELECTED_LAYER,
    TOOL_ACTIVE_LAYER,
    TOOL_CLIPPED_LAYER,
    TOOL_LAYERS,
    TOOL_MIRROR_DIM_LAYER,
    TOOL_MIRROR_LAYER,
    TOOL_MIRROR_PREVIEW_LAYER,
    TOOL_PREVIEW_LAYER,
    TOOL_REFUSED_LAYER,
    SelectionOverlay,
)

#: Zeichenreihenfolge der Tool-Linien (später = oben): das, was nicht geschnitten wird, unter allem;
#: Pfad und Spiegelpfad (mit Depth-Test); dann alles ohne Depth-Test (Preview, Spiegel-Preview, gedimmte
#: Spiegelseite) und zuletzt die abgelehnte Vorschau.
_TOOL_LINE_DRAW_ORDER = (
    TOOL_CLIPPED_LAYER,
    TOOL_MIRROR_LAYER,
    TOOL_ACTIVE_LAYER,
    TOOL_MIRROR_DIM_LAYER,
    TOOL_MIRROR_PREVIEW_LAYER,
    TOOL_PREVIEW_LAYER,
    TOOL_REFUSED_LAYER,
)
#: Tool-Layer, deren Linien auf den Faces liegen (Depth-Test) und deshalb den Polygon-Offset brauchen.
_TOOL_DEPTH_TESTED_LINES = (TOOL_ACTIVE_LAYER, TOOL_MIRROR_LAYER, TOOL_CLIPPED_LAYER)
from .gl_render_store import DEFAULT_BASE_COLOR

#: AD-038 §4.1: the key of the edit object in `Viewport._uv_requests` (entry keys are the host's opaque keys).
EDIT_KEY = ("viewport", "edit")


def _mat4_mul(a: list[float], b: list[float]) -> list[float]:
    """a·b für spaltenweise 4x4-Matrizen (GL-Konvention wie die Kamera-Matrizen)."""
    out = [0.0] * 16
    for col in range(4):
        for row in range(4):
            out[col * 4 + row] = sum(a[k * 4 + row] * b[col * 4 + k] for k in range(4))
    return out
from .backdrop import BEHIND as BACKDROP_BEHIND
from .backdrop import FRONT as BACKDROP_FRONT
from .eye_pass import EyeDisplay, EyeDraw
from .lookdev_pass import LookDraw
from .light_rig import DEFAULT_PRESET, PRESETS, SPACE_WORLD, LightRig, resolve
from .material import DEFAULT_FINISH, Material, SurfaceFinish
from .render_mesh import RenderMesh
from .resource_store import ResourceStore, TraceStore
from .wireframe import edge_segments


@contextmanager
def _banded(rect, band: int, bands: int):
    """AD-040 §15.19: the scissor on band `band` of `bands` of the viewport rectangle; one band changes nothing. The
    passes inside that render elsewhere (maps, cube, tables) switch the scissor off and back on themselves."""
    if bands <= 1:
        yield
        return
    from pyglet import gl

    from .lookdev_quality import band_rows

    first, rows = band_rows(rect[3], band, bands)
    was, box = bool(gl.glIsEnabled(gl.GL_SCISSOR_TEST)), (gl.GLint * 4)()
    gl.glGetIntegerv(gl.GL_SCISSOR_BOX, box)
    gl.glEnable(gl.GL_SCISSOR_TEST)
    gl.glScissor(rect[0], rect[1] + first, rect[2], rows)
    try:
        yield
    finally:
        gl.glScissor(*box)
        (gl.glEnable if was else gl.glDisable)(gl.GL_SCISSOR_TEST)


class Viewport:
    """Dünne Integrationsfassade für den Viewport v0.2."""

    def __init__(
        self,
        mesh: Mesh,
        selection: Selection | None = None,
        store_type: type[ResourceStore] = TraceStore,
        point_overlay_type: type | None = None,
        line_overlay_type: type | None = None,
        face_overlay_type: type | None = None,
    ) -> None:
        self.mesh = mesh
        self.selection = selection if selection is not None else Selection()
        self.overlay = SelectionOverlay(self.selection)
        self._store_type = store_type
        self.render_mesh = RenderMesh(
            mesh, overlay=self.overlay, store_type=store_type
        )
        # AD-021 M1: Render-Einträge der anderen Objekte (Schlüssel -> RenderMesh), ohne Overlay.
        self.object_entries: dict = {}
        # AD-021 M2-0: je Eintrag (alpha, ignores_wireframe).
        self._entry_display: dict = {}
        # AD-033: the entries that are eyes (key -> `eye_pass.EyeDraw`), the eye view state and the pass (created on
        # the first eye drawn; with no eye nothing of it exists and the Worklight draws exactly as before).
        self._eye_entries: dict = {}
        self.eye_display = EyeDisplay()
        self._eye_pass = None
        # AD-021 M2-1: Objekt -> Welt des Edit-Objekts (None = Identität).
        self.model_matrix: list[float] | None = None
        # AD-038 §4.1 (C3): the keys (`EDIT_KEY`, entry keys) whose drawn RenderMesh keeps its triangle UVs for a pass
        # other than the Worklight; applied where the material is handed over, so a SubD / morph / pose surface created
        # later gets it too. Empty in the Worklight: every RenderMesh then has today's resources.
        self._uv_requests: set = set()
        # AD-038 §3: "worklight" (today's draw) or "lookdev" (set only by the LookDev room through `Application`). The
        # LookDev pass, its frame and the LookDraws exist only once the room set them; with "worklight" `render()` is
        # today's code plus one string comparison.
        self.shading = "worklight"
        self._capture_request = None  # AD-038 §18: the next render()'s capture callback ("Bild speichern")
        self.meshes_only = False  # AD-046 §17: no overlays, and a capture's picture is the frame shown (the playblast records)
        self._capture_backdrop = False  # AD-042 §7.4: whether that capture draws the backdrop photo
        self._capturing = False
        # AD-042 §7: the likeness camera's photo, gate and passepartout (None = nothing of it is drawn; the frames are
        # today's). The pass exists once a backdrop was drawn.
        self._backdrop = None
        self._backdrop_pass = None
        # AD-042 §19 (M4a): the model's outline over the photo, from the depth buffer (None = not drawn)
        self._outline = None
        self._outline_pass = None
        self._frame_depth = None  # LookDev's stored frame when it holds this frame's depth (AD-042 §19.4)
        self.lookdev_state = None
        self._lookdev_pass = None
        self._edit_look: LookDraw | None = None
        self._entry_looks: dict = {}
        self._lookdev_frame_cache = None  # (studio state, camera basis with "Licht folgt Kamera"), its frame dict
        # AD-040 §15.4 / §15.14: ((key, size, count), the disc's directions, intensity scale, the highlight's sets)
        self._key_sample_cache = None
        self._occ_sample_cache = None  # AD-040 §15.17: (lights' signature, [fill directions, rim directions])
        # AD-039 §2.1: the P3 effects the next LookDev frame draws (the room sets them before its programs compile).
        self._lookdev_effects = None
        # AD-039 §8: the studio content the next frame's environment cube shows (set with the effects by the room, so a
        # preset switch prefilters behind the status line before the frame draws it).
        self._lookdev_studio = None
        # AD-039 §9 (S6): per drawn RenderMesh the key its triangle material slots were last set for (a SubD surface maps
        # its faces through `face_parent`: done again only when the regions or the surface's topology change).
        self._material_slot_keys = weakref.WeakKeyDictionary()
        # AD-040 (LD-3a): the quality manager's render configuration for the next LookDev frame (None = the frame of
        # AD-039: every effect as switched, the P3 map and cube), the configurations the room can reach (the compile's
        # union, None = the effects in force only), the next frame's GPU timer tag, and whether the room times frames.
        # The room (`Application`) sets them; with `shading == "worklight"` none of them is read.
        self._lookdev_config = None
        self._lookdev_reachable = None
        # AD-039 §28 addendum (2026-12-07): `prepare_lookdev` set this when it skipped the accumulator's first compile
        # because a cube rebuild ran in the same call - `LookdevRoom.prepare_step` loops once more for it.
        self._lookdev_accum_deferred = False
        self._lookdev_tag = None
        self.lookdev_timing = False
        # AD-040 §15.2 (LD-3b Stage 1): the room's frame signature for this tick (`set_lookdev_config(key=...)`); None =
        # no stored frame (every caller without the quality manager draws as before).
        self._lookdev_key = None
        # AD-040 §15.3 (LD-3b Stage 2): a refinement sample is due (set by the room's scheduler, kept until a draw takes
        # one), the crossfade from the last frame (0 → 1), and what the last capture saved ((n, N) of the mean it read
        # back, None = a render).
        self._lookdev_sample_due = False
        self._lookdev_bands = 1  # AD-040 §15.19
        self._lookdev_fade = 1.0
        self.capture_refined = None
        # Optional (None = headless/TraceStore: es entsteht kein GL-Objekt).
        self.point_overlay = (
            point_overlay_type() if point_overlay_type is not None else None
        )
        self.point_positions: dict[str, list[tuple[float, float, float]]] = {}
        # Punkte, Edge- und Face-Highlight teilen sich die Dirty-Auslöser
        # (Selektion/Hover, Vertex-Move, Topologie).
        self._selection_overlays_dirty = True
        self.line_layers: dict[str, list] = {}
        self.face_overlay = (
            face_overlay_type() if face_overlay_type is not None else None
        )
        self.face_layers: dict[str, list] = {}
        self._edge_highlight = False
        self.line_overlay = (
            line_overlay_type() if line_overlay_type is not None else None
        )
        self._edge_segments: list = []
        #: Hide / Isolate (`set_hidden`); `_surface_hidden_key` / `_surface_tint_key` = what the surface RenderMesh last got
        self.hidden_vertices: frozenset = frozenset()
        self.hidden_faces: frozenset = frozenset()
        self._surface_hidden_key = None
        #: Saved regions' colours (`mirai.regions.region_tints`, pushed by the host) and whether they are drawn
        self.region_tint: bool = True
        self._face_tints: dict = {}
        self._tint_version = 0
        self._surface_tint_key = None
        self._edges_dirty = True
        self.tool_point_layers: dict[str, list] = {layer: [] for layer in TOOL_LAYERS}
        self.tool_line_layers: dict[str, list] = {layer: [] for layer in TOOL_LAYERS}
        # H1: Zusatz-Overlays eines Hosts; frisch angehängte syncen beim
        # nächsten `sync()` in jedem Fall.
        self.extra_overlays: list = []
        #: Counts the vertex-move / topology notifications (and edit-mesh switches): a host that caches
        #: something derived from the vertex positions (the gizmo pivot) re-derives when it changes.
        self.geometry_revision = 0
        self._extra_overlays_dirty = False
        # H7: Ersatzfläche eines Hosts und ihr RenderMesh (None = das Edit-Mesh wird gezeichnet).
        self.surface_provider = None
        self.surface_render_mesh: RenderMesh | None = None
        # H7-E: Ersatzflächen für Objekt-Einträge (Schlüssel wie `object_entries`).
        self.entry_surface_render_meshes: dict = {}
        # Käfig-Quelle (Modul-Docstring): None = keine; `cage_mesh` = der zuletzt gelieferte Käfig
        self._cage_source = None
        self.cage_mesh: Mesh | None = None
        self._cage_watch = None
        #: ein nie gezeichneter RenderMesh des Käfigs für das ID-Buffer-Picking, wenn die Ersatzfläche nicht der
        #: Käfig ist (SubD zeigt die glatte Fläche), und das Journal, aus dem er nachgezogen wird
        self._cage_render_mesh: RenderMesh | None = None
        self._cage_rm_watch = None
        # Startzustand = DisplayState-Default (Shaded, kein Overlay).
        self.show_faces = True
        self.show_edges = False
        self.flat = False
        # Worklight (light_rig): pro Frame in `render()` aufgelöst und an alle Stores gegeben.
        self.light_rig: LightRig = PRESETS[DEFAULT_PRESET]
        # Glanz (material.py): Teil jedes Materials, das der Viewport bindet.
        self.surface_finish: SurfaceFinish = DEFAULT_FINISH

    # -- Display (WP-06 B5a, E36) ----------------------------------------------

    def set_display(self, show_faces: bool, show_edges: bool, flat: bool) -> None:
        """Setzt, was gezeichnet wird. Kein Rebuild der Base-Geometrie; die
        Edge-Segmente folgen beim nächsten `sync()`, falls sie veraltet sind."""
        self.show_faces = bool(show_faces)
        self.show_edges = bool(show_edges)
        self.flat = bool(flat)
        self._apply_draw_style()

    def set_light(self, rig: LightRig) -> None:
        """Setzt das Worklight (`light_rig.LightRig`). Reiner Draw-Zustand: keine Ressource,
        kein Upload; im Bezugsraum Kamera folgt es der Kamera bei jedem `render()`."""
        self.light_rig = rig

    def set_surface_finish(self, finish: SurfaceFinish) -> bool:
        """Glanz aller Flächen (`material.SurfaceFinish`): ein Material-Update je RenderMesh
        (`material_updates`), keine Geometrie. True = geändert."""
        if finish == self.surface_finish:
            return False
        self.surface_finish = finish
        current = self.render_mesh.material
        color = current.color if current is not None else DEFAULT_BASE_COLOR
        self.bind_material(Material(color, finish, getattr(current, "texture", None)))
        for entry in self.object_entries.values():
            if entry.material is not None:
                entry.bind_material(Material(entry.material.color, finish, getattr(entry.material, "texture", None)))
                entry.mark_material_dirty()
        # Ersatzflächen der Einträge übernehmen das neue Material in `_follow_entry`.
        return True

    def light_uniforms(self) -> dict:
        """Die Licht-Uniforms für die gebundene Kamera (headless beobachtbar). Eine Kamera ohne
        `basis()` kann kein Kamera-Licht tragen; dann steht das Licht in der Welt."""
        rig = self.light_rig
        camera = self.render_mesh.camera
        if getattr(camera, "basis", None) is None:
            rig = rig.with_(space=SPACE_WORLD)
        return resolve(rig, camera)

    # -- Objekt-Einträge (AD-021 M1) -------------------------------------------

    def set_object_entry(
        self,
        key,
        mesh: Mesh,
        base_color: tuple[float, float, float] | None = None,
        *,
        model_matrix: list[float] | None = None,
        alpha: float = 1.0,
        ignores_wireframe: bool = False,
        finish: SurfaceFinish | None = None,
        texture: str | None = None,
        eye: EyeDraw | None = None,
        look: LookDraw | None = None,
    ) -> bool:
        """Legt den Eintrag `key` für `mesh` an oder aktualisiert Farbe, Glanz (None = der von
        `set_surface_finish`), Matrix und Anzeige. Ein anderes Mesh unter demselben Schlüssel ersetzt
        den Eintrag. True = etwas hat sich geändert. Nie mit `SelectionOverlay` (Modul-Docstring).
        AD-033: `eye` = the entry is an eye, drawn by the eye pass while `eye_display.preview` is on.
        AD-038: `look` = the entry's LookDev material, drawn by the LookDev pass while `shading == "lookdev"`."""
        color = tuple(base_color) if base_color is not None else DEFAULT_BASE_COLOR
        finish = self.surface_finish if finish is None else finish
        display = (float(alpha), bool(ignores_wireframe))
        entry = self.object_entries.get(key)
        if entry is not None and entry.mesh is not mesh:
            self.remove_object_entry(key)
            entry = None
        changed = False
        if entry is None:
            entry = RenderMesh(mesh, overlay=None, store_type=self._store_type)
            camera = self.render_mesh.camera
            if camera is not None:
                entry.bind_camera(camera)
                entry.mark_camera_dirty(aspect=self.render_mesh.aspect)
            self.object_entries[key] = entry
            if key in self._uv_requests:
                entry.set_uvs_requested(True)
            changed = True
        if self._entry_display.get(key) != display:
            self._entry_display[key] = display
            self._apply_entry_style(key, entry)
            changed = True
        if entry.model_matrix != (list(model_matrix) if model_matrix is not None else None):
            entry.set_model_matrix(model_matrix)
            changed = True
        material = entry.material
        if (
            material is None or material.color != color or getattr(material, "finish", None) != finish
            or getattr(material, "texture", None) != texture
        ):
            entry.bind_material(Material(color, finish, texture))
            entry.mark_material_dirty()
            changed = True
        if self._eye_entries.get(key) != eye:
            if eye is None:
                self._eye_entries.pop(key, None)
            else:
                self._eye_entries[key] = eye
            changed = True
        if self._entry_looks.get(key) != look:
            if look is None:
                self._entry_looks.pop(key, None)
            else:
                self._entry_looks[key] = look
            self._request_uvs(key, look is not None and look.needs_uvs)
            if look is None or not look.regions:
                self._release_material_slots(key)
            changed = True
        return changed

    def set_edit_look(self, look: LookDraw | None) -> bool:
        """AD-038 §3.3: the edit object's LookDev material (None = none: the Worklight draws it). True = changed."""
        if look == self._edit_look:
            return False
        self._edit_look = look
        self._request_uvs(EDIT_KEY, look is not None and look.needs_uvs)
        if look is None or not look.regions:
            self._release_material_slots(EDIT_KEY)
        return True

    def _release_material_slots(self, key) -> None:
        """AD-039 §9: a key whose LookDraw has no regions (or none at all: the room closed) keeps no slot buffer, on
        its RenderMesh and the surface drawn in its place - the Worklight has exactly today's resources."""
        if key == EDIT_KEY:
            meshes = (self.render_mesh, self.surface_render_mesh)
        else:
            meshes = (self.object_entries.get(key), self.entry_surface_render_meshes.get(key))
        for rm in meshes:
            if rm is not None:
                self._sync_material_slots(rm, None, False)

    def set_shading(self, shading: str, state=None) -> None:
        """AD-038 §3.1: "worklight" or "lookdev" with its studio (`lookdev_optics.LookdevState`). Pure draw state."""
        if shading not in ("worklight", "lookdev"):
            raise ValueError(f"shading: {shading!r}")
        self.shading = shading
        self.lookdev_state = state if shading == "lookdev" else None
        if self.lookdev_state is not None:
            self._lookdev_effects = self.lookdev_state.effects
            self._lookdev_studio = self.lookdev_state.studio

    def set_lookdev_effects(self, effects, studio=None) -> None:
        """AD-039 §2.1: the P3 effects (`lookdev_optics.LookdevEffects`) the next LookDev frame and `prepare_lookdev`
        use - set by the room before a compile, so the frame before it still shows the previous state. `studio` (AD-039
        §8): the studio content (`lookdev_optics.Studio`) the next frame's cube shows (None = unchanged)."""
        self._lookdev_effects = effects
        if studio is not None:
            self._lookdev_studio = studio

    def lookdev_effects(self, wanted: bool = True):
        """The effects in force: switched on, their feature present (`lookdev_features`, probed once per context the
        first time an effect needs it), their dependency on (`lookdev_optics.effective`). `wanted` = the ones the room
        set for the next compile (`set_lookdev_effects`); False = the ones of the drawn studio state (the frame)."""
        from .lookdev_optics import EFFECT_FEATURE, LookdevEffects, effective

        effects = self._lookdev_effects if wanted else None
        if effects is None:
            effects = self.lookdev_state.effects if self.lookdev_state is not None else LookdevEffects()
        features = None
        # AD-039 §2.2: the maps (regions) need their check only when a drawn material has a map (regions): else nothing
        # is probed
        needed = [name for name in EFFECT_FEATURE
                  if getattr(effects, name) and (name != "maps" or self._lookdev_maps())
                  and (name != "regions" or self._lookdev_regions())]
        if needed and hasattr(self.render_mesh.store, "vertex_list"):
            features = self.lookdev_pass.feature_report()
        elif self._lookdev_pass is not None:
            features = self._lookdev_pass.features
        return effective(effects, features)

    def _lookdev_maps(self) -> bool:
        """AD-039 §10: a LookDraw (the edit object's or an entry's) has a map path."""
        looks = [self._edit_look, *self._entry_looks.values()]
        return any(look is not None and look.map_paths() for look in looks)

    def _lookdev_regions(self) -> bool:
        """AD-039 §9: a LookDraw (the edit object's or an entry's) has region materials."""
        looks = [self._edit_look, *self._entry_looks.values()]
        return any(look is not None and look.regions for look in looks)

    def _sync_material_slots(self, rm, look, on: bool) -> None:
        """AD-039 §9 (S6): the triangle material slots of the drawn RenderMesh `rm` for `look`'s regions - by FaceId
        on the object's mesh and the ID-identical posed / morphed surfaces, through the provider's `face_parent`
        mapping (`surface_face_values`) on a derived (SubD) surface. None (the buffer freed) when the regions are off
        or the look has none: then the object draws one material."""
        if not hasattr(rm, "set_triangle_material_slots"):
            return
        if not on or look is None or not look.regions:
            if rm.triangle_material_slots:
                rm.set_triangle_material_slots(None)
            self._material_slot_keys.pop(rm, None)
            return
        from .lookdev_optics import face_material_slots

        provider = self.surface_provider
        derived = (rm is self.surface_render_mesh and provider is not None
                   and not getattr(provider, "wire_follows_surface", False)
                   and getattr(provider, "surface_face_values", None) is not None)
        key = (look.region_faces, id(rm.mesh), provider.hidden_key if derived else None)
        if self._material_slot_keys.get(rm) == key:
            return
        self._material_slot_keys[rm] = key
        slots = face_material_slots(look.region_faces)
        rm.set_triangle_material_slots(provider.surface_face_values(slots) if derived else slots)

    def lookdev_features(self):
        """This context's P3 feature report, or None before an effect needed it (the panel's reasons)."""
        return self._lookdev_pass.features if self._lookdev_pass is not None else None

    def take_lookdev_notices(self) -> list[str]:
        """The status lines of missing P3 features (AD-039 §2.2), each handed out once."""
        if self._lookdev_pass is None or not self._lookdev_pass.notices:
            return []
        notices, self._lookdev_pass.notices = self._lookdev_pass.notices, []
        return notices

    @property
    def lookdev_pass(self):
        """The LookDev pass (created on the first LookDev frame)."""
        if self._lookdev_pass is None:
            from .lookdev_pass import LookdevPass

            self._lookdev_pass = LookdevPass()
        return self._lookdev_pass

    @staticmethod
    def _casts_key_shadow(rm, look) -> bool:
        """AD-039 §4: a skin object with a LookDraw that is not a Ghost casts the key's shadow. The eyes join the
        casters in `_render_lookdev` (§25, Q-P3-5 revised) - only beside a casting skin."""
        return look is not None and getattr(rm.store, "alpha", 1.0) >= 1.0

    def _lookdev_programs(self) -> tuple[list, list]:
        """The programs the next LookDev frame draws: ([skin program keys (albedo map, env spec, shadow, dual lobe,
        thickness[, roughness map, normal map, translucency map[, cube env[, regions]]])], [eye program arguments +
        (ld_shadow, area_diffuse, soft_centre, wrap, occlusion)]). AD-040 §15.12.4: a reachable configuration with the
        whole jittered key (`key_samples`) adds the SOFT_CENTRE variant of every eye with a look (its samples'
        program), and §15.14
        the skin's KEY_SPEC_SET variant (AD-049: only with the pass's `area_spec` off - with it every skin key is its
        AREA_SPEC variant, which the samples draw too).
        AD-039 §5:
        the eyes receive the key's shadow when `shadow` and `eye_shadow` are in force and something casts it. AD-039
        §10: a LookDraw's maps with `maps` in force on a mesh with UVs."""
        from .eye_optics import eye_wrap
        from .lookdev_pass import LookdevPass, occ_thickness_available

        skin, eyes, eye_keys = [], [], []
        env_spec = self._lookdev_pass.env_spec if self._lookdev_pass is not None else True
        if self._lookdev_pass is not None:
            area_spec = self._lookdev_pass.area_spec
            occlusion = self._lookdev_pass.occlusion
        else:
            from .lookdev_pass import area_spec_default, occlusion_default

            area_spec = area_spec_default()
            occlusion = occlusion_default()
        drawn = [(self.surface_render_mesh or self.render_mesh, self._edit_look)] if self.show_faces else []
        for key in self._entry_draw_order():
            eye = self._eye_entries.get(key) if self.eye_display.preview else None
            if eye is not None and key not in self.entry_surface_render_meshes:
                eyes.append((self.eye_pass.variant(eye, self.eye_display), eye_wrap(eye.spec.look)[0] > 0.0))
                continue
            drawn.append((self.entry_surface_render_meshes.get(key, self.object_entries[key]),
                          self._entry_looks.get(key)))
        casts = any(self._casts_key_shadow(rm, look) for rm, look in drawn)
        sampled = self._lookdev_key_sample_masks()
        # AD-040 §5: the union over every configuration the room can reach (each a mask of the effects in force)
        for effects in self._lookdev_masks():
            cube = effects.cube and env_spec
            shadow = effects.shadow
            for rm, look in drawn:
                if look is not None:
                    uvs = rm.mesh.has_face_uvs()
                    maps = look.map_paths() if effects.maps and uvs else {}
                    regions = effects.regions and bool(look.regions)
                    skin.append(LookdevPass.program_key(look.albedo_source(regions) is not None and uvs, env_spec,
                                                        shadow, effects.dual_lobe, effects.thickness,
                                                        "roughness" in maps, "normal" in maps, "translucency" in maps,
                                                        cube, regions, effects.area_diffuse, effects.soft_shadow,
                                                        "specular" in maps, "relief" in maps, self.flat, False,
                                                        area_spec))
                    if effects in sampled and not area_spec:  # AD-040 §15.14: the samples' skin (KEY_SPEC_SET)
                        skin.append(LookdevPass.program_key(look.albedo_source(regions) is not None and uvs,
                                                            env_spec, shadow, effects.dual_lobe, effects.thickness,
                                                            "roughness" in maps, "normal" in maps,
                                                            "translucency" in maps, cube, regions,
                                                            effects.area_diffuse, effects.soft_shadow,
                                                            "specular" in maps, "relief" in maps, self.flat, True))
                    if effects in sampled and shadow and occlusion and casts:  # AD-040 §15.17: OCCLUSION
                        skin.append(LookdevPass.program_key(look.albedo_source(regions) is not None and uvs,
                                                            env_spec, shadow, effects.dual_lobe, effects.thickness,
                                                            "roughness" in maps, "normal" in maps,
                                                            "translucency" in maps, cube, regions,
                                                            effects.area_diffuse, effects.soft_shadow,
                                                            "specular" in maps, "relief" in maps, self.flat,
                                                            not area_spec, area_spec, True,
                                                            effects.thickness and occ_thickness_available()))
            eye_shadow = shadow and effects.eye_shadow and casts
            eye_keys.extend(e + (eye_shadow, effects.area_diffuse, False, wrap, False) for e, wrap in eyes)
            if effects in sampled:  # AD-040 §15.12.4 the soft highlight's centre (a look), AD-039 §29 the occlusion
                eye_keys.extend(e + (eye_shadow, effects.area_diffuse, e[2], wrap, eye_shadow and occlusion)
                                for e, wrap in eyes)
        return sorted(set(skin)), sorted(set(eye_keys))

    def _lookdev_key_sample_masks(self) -> list:
        """AD-040 §15.4: the effect masks of the reachable configurations that move the whole key per sample."""
        from .lookdev_quality import intersect

        wanted = self.lookdev_effects()
        return [intersect(wanted, c.effects) for c in (self._lookdev_reachable or ()) if c.key_samples]

    def _lookdev_masks(self) -> list:
        """AD-040 §5: the effects of each configuration the room can reach (`set_lookdev_config`'s `reachable`), each
        within the effects in force (`lookdev_effects()`); without a quality manager the effects in force alone."""
        from .lookdev_quality import intersect

        wanted = self.lookdev_effects()
        if not self._lookdev_reachable:
            return [wanted]
        masks = []
        for config in self._lookdev_reachable:
            mask = intersect(wanted, config.effects)
            if mask not in masks:
                masks.append(mask)
        return masks

    def set_lookdev_config(self, config, reachable=None, tag=None, key=None, sample: bool = False,
                           fade: float = 1.0, bands: int = 1) -> None:
        """AD-040 (LD-3a): the quality manager's `lookdev_quality.RenderConfig` for the next LookDev frame (None = the
        frame of AD-039), the configurations the room can reach for `prepare_lookdev`'s union (None = unchanged; ()
        = the effects in force only), and the tag the frame's GPU time is returned with (`take_lookdev_gpu_times`).
        Render state only: the frame draws `config.effects` within the effects in force (never one switched off, Q2).
        AD-040 §15.2: `key` = this tick's `lookdev_signature(size, quality)` turns the stored frame on: while the
        signature and `config` are the ones the stored frame was taken under, the LookDev step composites it instead of
        drawing the meshes. None (every caller without the quality manager) = never composite; the stored frame is
        dropped. AD-040 §15.3: with a key and `config.samples > 1` the step refines - `sample` = the room's scheduler
        says a sample is due (kept until a draw renders one), `fade` = the crossfade from the last frame (0 → 1). §15.19: a
        sample begun now is drawn in `bands` bands, one per due flag."""
        self._lookdev_config = config
        if reachable is not None:
            self._lookdev_reachable = tuple(reachable)
        self._lookdev_tag = tag
        self._lookdev_key = key
        refining = key is not None and config is not None and config.samples > 1
        self._lookdev_sample_due = refining and (self._lookdev_sample_due or bool(sample))
        self._lookdev_fade = float(fade) if refining else 1.0
        self._lookdev_bands = max(1, int(bands)) if refining else 1
        if key is None and self._lookdev_pass is not None:
            for resource in (self._lookdev_pass.stored, self._lookdev_pass.accum):
                if resource is not None:
                    resource.invalidate()

    def set_lookdev_reachable(self, reachable) -> None:
        """AD-040 §5: the configurations the room can reach (`prepare_lookdev` compiles their union; () = the effects
        in force only)."""
        self._lookdev_reachable = tuple(reachable)

    @property
    def lookdev_config(self):
        return self._lookdev_config

    def take_lookdev_gpu_times(self) -> list:
        """AD-040 §4.1: `[(tag, ms)]` of the LookDev frames whose GPU time arrived since the last call (no wait)."""
        timer = self._lookdev_pass.gpu_timer if self._lookdev_pass is not None else None
        return timer.take() if timer is not None else []

    def lookdev_samples(self) -> int | None:
        """AD-040 §15.3: the samples in the refinement's mean the last draw showed or added to (None = no mean: no
        accumulator, or none started). The room's tracker counts Refine by it."""
        accum = self._lookdev_pass.accum if self._lookdev_pass is not None else None
        if accum is None or accum.key is None:
            return None
        return accum.n

    def lookdev_refined(self, signature, config) -> bool:
        """The refinement's mean holds all of `config`'s samples of the frame `signature` - not merely that many: ticks can
        outrun the draws, and the mean is then still the frame before's (AD-046 §17)."""
        accum = self._lookdev_pass.accum if self._lookdev_pass is not None else None
        return accum is not None and accum.key == (signature, config) and accum.n >= config.samples

    def lookdev_timer_available(self) -> bool | None:
        """AD-040 §4.1: this context has `timer_query` (None = not probed yet)."""
        features = self.lookdev_features()
        return None if features is None else bool(features.timer_query)

    def lookdev_signature(self, size=None, quality=None) -> tuple:
        """AD-040 §3.1: a key of everything the next LookDev frame reads, built from the objects the draw reads - the
        camera's `camera_uniforms` (the camera's values without a GL store) and `size` (the framebuffer); per drawn
        RenderMesh its id, revisions, model matrix and display (alpha), with its LookDraw (material, regions, maps) and
        the revision of a live paint texture it shows, or its EyeDraw; the studio state (lights, effects), the eye
        display, the effects in force, the feature report and `quality` - the room's key of its quality settings (the
        tier in force, refinement, ...), never the activity state: the state is derived from this key, so it must not
        feed it. AD-040 §15.2: also the backdrop photo drawn behind the meshes (`_backdrop_signature`) and the Worklight
        draw's values for the objects the room draws without a LookDraw (light rig, finish, flat, region tint).
        O(objects), no GL. Overlays (wire, hover, HUD, panels) are not part of it. Layout: `size` is element 1 and
        `quality` the last (`_stored_frame_key` rebuilds the signature from them)."""
        store = self.render_mesh.store
        camera = self.render_mesh.camera
        if hasattr(store, "uniform_data"):
            view = tuple(store.uniform_data("camera_uniforms"))
        else:
            view = tuple(sorted((k, v) for k, v in vars(camera).items() if k != "camera_revision")) \
                if camera is not None else ()
        objects = []
        if self.show_faces:
            rm = self.surface_render_mesh or self.render_mesh
            objects.append(("edit", self._mesh_signature(rm), self._look_signature(self._edit_look)))
        eye_preview = self.eye_display.preview
        for key in self._entry_draw_order():
            eye = self._eye_entries.get(key) if eye_preview else None
            if eye is not None and key not in self.entry_surface_render_meshes:
                objects.append((key, self._mesh_signature(self.object_entries[key]), eye))
                continue
            rm = self.entry_surface_render_meshes.get(key, self.object_entries[key])
            objects.append((key, self._mesh_signature(rm), self._look_signature(self._entry_looks.get(key)),
                            self._entry_display.get(key)))
        env_spec = self._lookdev_pass.env_spec if self._lookdev_pass is not None else True
        worklight = (self.light_rig, self.surface_finish, self.flat, self.region_tint)
        return (view, size, tuple(objects), self.lookdev_state, self._lookdev_effects, self.eye_display,
                self.show_faces, env_spec, self._backdrop_signature(), worklight, self.lookdev_features(), quality)

    def _backdrop_signature(self):
        """AD-040 §15.2: the backdrop photo `_render_lookdev` draws behind the meshes (AD-042 §7.2) - its serial (never
        the pixels), corners, opacity, placement and wipe; None when no photo is drawn there (none, or in front: an
        overlay). AD-047 §2: a video's texture keys on its frame serial (a playing video changes it every frame)."""
        backdrop = self._backdrop
        if backdrop is None or not backdrop.has_image or backdrop.placement != BACKDROP_BEHIND:
            return None
        return (backdrop.image_serial, backdrop.corners, backdrop.opacity, backdrop.placement, backdrop.wipe)

    def _lookdev_stored(self):
        """AD-040 §15.2: the stored frame this LookDev step may use - None without the room's key, in a capture's extra
        render, headless, or without the `stored_frame` feature."""
        if self._lookdev_key is None or self._capturing or not self._backdrop_gl():
            return None
        return self.lookdev_pass.stored_frame()

    def _lookdev_accum(self):
        """AD-040 §15.3: the accumulator this LookDev step refines with - None unless the room's configuration asks for
        samples (`samples > 1`, refinement on and the context's `accum_rgba16f`) and a stored frame is in use."""
        config = self._lookdev_config
        if config is None or config.samples <= 1:
            return None
        return self.lookdev_pass.accumulator()

    def _untone(self) -> bool:
        """AD-040 §15.3: the accumulator undoes the tone curve (Reinhard); with the diagnostic „clamp“ it decodes only."""
        state = self.lookdev_state
        return state is None or state.tone_curve != "clamp"

    @contextmanager
    def _jittered(self, offset, rect):
        """AD-040 §15.3: every drawn store's `camera_uniforms` with the projection moved by `offset` pixels, for this
        draw only - restored right after, so the picker, the signature and the overlays (`overlay_camera_uniforms`
        builds its own from the camera) never see it. (0, 0) changes nothing."""
        from .lookdev_quality import jitter_projection

        if offset == (0.0, 0.0):
            yield
            return
        width, height = rect[2], rect[3]
        stores = {}
        for rm in (self.render_mesh, self.surface_render_mesh, *self.object_entries.values(),
                   *self.entry_surface_render_meshes.values()):
            if rm is not None and hasattr(rm.store, "swap_uniform"):
                stores[id(rm.store)] = rm.store
        saved = []
        try:
            for store in stores.values():
                data = store.uniform_data("camera_uniforms")
                if len(data) != 32:
                    continue
                moved = list(data[:16]) + jitter_projection(data[16:], offset[0], offset[1], width, height)
                saved.append((store, store.swap_uniform("camera_uniforms", moved)))
            yield
        finally:
            for store, old in saved:
                store.swap_uniform("camera_uniforms", old)

    def _refine_step(self, drawn, light, stored, accum, key, rect) -> None:
        """AD-040 §15.3, one LookDev step while the room refines: the mean composited (crossfaded from the last frame,
        with sample 0's depth) - after drawing one more jittered sample when one is due, or always when the mean does not
        hold this step's signature and configuration (a change since the tick: sample 0 again). Sample 0 is unjittered;
        its depth replaces the stored frame's (whose colour, the last frame the room showed, starts the crossfade). A
        change of the stores' polygon offsets alone (the wire, an edge highlight: they move the depth, not the colour)
        takes the depth again with one unjittered render and keeps the mean. AD-040 §15.4 (Stage 3): with
        `config.key_samples` sample k also moves the whole key to direction k of its disc (`_key_sample`). §15.19: a
        sample in bands draws and adds one band per step; its maps render with the first one. Sample 0 in bands needs
        the stored frame to be this very view's (its colour is shown and its depth kept meanwhile), else it is whole."""
        from .lookdev_quality import sample_offset

        config = self._lookdev_config
        mean_key, offsets = key[:2], key[2]
        untone = self._untone()
        holds = accum.holds(mean_key, rect)
        if holds and accum.depth_key != offsets:
            self._timed_lookdev(drawn, light)
            self._take_depth(stored, key, rect)
            accum.depth_key = offsets
            accum.composite(stored, self._lookdev_fade, untone)
            return
        if holds and (accum.n >= config.samples or not self._lookdev_sample_due):
            self._show_mean(stored, accum, untone)
            return
        if not holds:
            accum.start(mean_key, rect)
        index = accum.n
        band, bands = accum.band
        if band == 0:
            bands = self._lookdev_bands
            if index == 0 and not (stored.valid and stored.rect == tuple(rect) and stored.key[0] == key[0]
                                   and stored.key[2] == offsets):
                bands = 1
        key_sample = self._key_sample(index, config.samples) if config.key_samples else None
        occ_sample = self._occ_sample(index, config.samples) if key_sample is not None else None
        with self._jittered(sample_offset(index) if config.jitter else (0.0, 0.0), rect), \
                _banded(rect, band, bands):
            self._timed_lookdev(drawn, light, key_sample, occ_sample, (band, bands))
        if index == 0:
            if bands == 1:
                self._take_depth(stored, key, rect)
            accum.depth_key = offsets
        accum.add(untone, (band, bands))
        self._lookdev_sample_due = False
        self._show_mean(stored, accum, untone)

    def _show_mean(self, stored, accum, untone: bool) -> None:
        """The mean - or, while the bands of sample 0 are still arriving (§15.19), the last frame the room showed."""
        if accum.n > 0:
            accum.composite(stored, self._lookdev_fade, untone)
        else:
            stored.composite()

    def _key_sample(self, index: int, count: int) -> tuple:
        """AD-040 §15.4 / §15.12 / §15.14: sample `index` of `count`'s key - (its direction on the key's disc, the
        intensity scale 2 / (1 + cos sigma), the directions its skin highlight averages: row `index` of
        `key_spec_sets`) - around the frame's key (`lookdev_frame()`, never changed by a sample). The disc's directions
        and sets are computed once per key, size and count. AD-049: with the pass's `area_spec` (the skin's highlight
        is the whole disc's LTC integral in every sample) only (direction, scale) - no sets (they cost ~80 ms)."""
        from .lookdev_optics import key_cap_directions, key_sample_scale, key_spec_sets

        frame = self.lookdev_frame()
        centre, size = tuple(frame["u_ld_light_dir"][0]), float(frame["u_ld_light_size"][0])
        point_spec = not self.lookdev_pass.area_spec
        cache = self._key_sample_cache
        if cache is None or cache[0] != (centre, size, count, point_spec):
            cache = self._key_sample_cache = ((centre, size, count, point_spec),
                                              key_cap_directions(centre, size, count), key_sample_scale(size),
                                              key_spec_sets(centre, size, count) if point_spec else None)
        if cache[3] is None:
            return cache[1][index % count], cache[2]
        return cache[1][index % count], cache[2], cache[3][index % count]

    def _occ_sample(self, index: int, count: int):
        """AD-040 §15.17: sample `index` of `count`'s fill and rim directions - direction k of each light's disc (the
        key's Vogel spiral, `key_cap_directions`, around the frame's fill / rim) - and which of the two are lit; None
        when the pass does not occlude (`LookdevPass.occlusion`). Cached per lights, sizes and count. AD-039 §29: third
        (index, count), from which the eyes' environment directions follow."""
        if not self.lookdev_pass.occlusion:
            return None
        from .lookdev_optics import key_cap_directions

        frame = self.lookdev_frame()
        dirs = frame["u_ld_light_dir"]
        sizes = frame["u_ld_light_size"]
        colours = frame["u_ld_light_color"]
        signature = tuple((tuple(dirs[i]), float(sizes[i])) for i in (1, 2)) + (count,)
        cache = self._occ_sample_cache
        if cache is None or cache[0] != signature:
            cache = self._occ_sample_cache = (signature, [key_cap_directions(dirs[i], float(sizes[i]), count)
                                                          for i in (1, 2)])
        on = tuple(any(float(c) > 0.0 for c in colours[i]) for i in (1, 2))
        return (cache[1][0][index % count], cache[1][1][index % count]), on, (index % count, count)

    def _timed_lookdev(self, drawn, light, key_sample=None, occ_sample=None, band=(0, 1)) -> None:
        """`_render_lookdev` inside the room's GPU timer (AD-040 §4.1), tagged with the room's state; one band of a
        sample (§15.19) with (band, bands) after it."""
        timer = self.lookdev_pass.timer() if self.lookdev_timing and not self._capturing else None
        timed = timer is not None and timer.begin(
            self._lookdev_tag + band if band[1] > 1 and isinstance(self._lookdev_tag, tuple) else self._lookdev_tag)
        try:
            self._render_lookdev(drawn, light, key_sample, occ_sample)
        finally:
            if timed:
                timer.end()

    @staticmethod
    def _take_depth(stored, key, rect) -> None:
        """AD-040 §15.3: the unjittered frame's depth into the stored frame; its colour stays (the crossfade's start)
        when it holds a frame of this rectangle, else this frame's colour is taken too (under `key`)."""
        same = stored.valid and stored.rect == tuple(rect)
        stored.store(stored.key if same else key, rect, colour=False)

    def _stored_frame_key(self, drawn) -> tuple:
        """AD-040 §15.2: what a stored frame must have been taken under: the frame signature rebuilt now from the
        room's size and quality (a draw may follow input after the tick that built the room's key: pyglet schedules
        the redraw apart from the app's tick), the `RenderConfig`, and the stores' polygon offset - not a render input
        of the signature (the wire and an edge highlight switch it), but it moves the stored depth the overlays test
        against."""
        key = self._lookdev_key
        stores = (drawn, *self.object_entries.values(), *self.entry_surface_render_meshes.values())
        offsets = tuple(bool(getattr(rm.store, "polygon_offset", False)) for rm in stores)
        return (self.lookdev_signature(key[1], key[-1]), self._lookdev_config, offsets)

    @staticmethod
    def _mesh_signature(rm) -> tuple:
        model = rm.model_matrix
        return (id(rm), rm.layout_revision, rm.content_revision, tuple(model) if model is not None else None)

    @staticmethod
    def _look_signature(look) -> tuple:
        """A LookDraw and the revisions of the live textures it shows (AD-040 §3.1: the paint has no other counter)."""
        if look is None:
            return (None,)
        live = tuple(getattr(d.albedo, "revision", None) for d in (look, *look.regions))
        # AD-037 §15: a painted channel's live map has the same counter
        maps = tuple(getattr(source, "revision", None) for source in look.map_paths().values())
        return (look, live + maps)

    def lookdev_prepare_needed(self) -> bool:
        """AD-038 §9: a GL viewport whose next LookDev frame would compile a program first."""
        if not hasattr(self.render_mesh.store, "vertex_list"):
            return False
        skin, eyes = self._lookdev_programs()
        cached = self._lookdev_pass.programs if self._lookdev_pass is not None else {}
        eye_cache = self._eye_pass.programs if self._eye_pass is not None else {}
        display = self.eye_display
        return (any(k not in cached for k in skin)
                or any(self.eye_pass.program_key(display, *e[:5], lookdev=True, ld_shadow=e[5], area_diffuse=e[6],
                                                 soft_centre=e[7], wrap=e[8], occlusion=e[9])
                       not in eye_cache
                       for e in eyes)
                or (any(e[3] and e[6] for e in eyes)  # AD-039 §26: the iris's disc-mean bake
                    and (self._eye_pass is None or self._eye_pass._table_area_program is None))
                or (any(e[3] and e[7] for e in eyes)  # AD-040 §15.4: a point sample's plain bake
                    and (self._eye_pass is None or self._eye_pass._table_program is None))
                or self._lookdev_cube_studio(skin) is not None
                or self._lookdev_accum_unprepared()
                or self._lookdev_sample_map_unprepared()
                or self._lookdev_occ_maps_unprepared())

    def _lookdev_accum_unprepared(self) -> bool:
        """AD-040 §5 / §15.3: the room can refine with samples (a reachable configuration has `samples > 1`) and the
        accumulator's programs are not compiled yet - unless the context is known to lack the accumulator."""
        if not any(config.samples > 1 for config in (self._lookdev_reachable or ())):
            return False
        passes = self._lookdev_pass
        if passes is None or passes.features is None:
            return True
        if not (passes.features.accum_rgba16f and passes.features.stored_frame):
            return False
        return passes.accum is None or not passes.accum.compiled

    def _lookdev_sample_map_unprepared(self) -> bool:
        """AD-040 §5 / §15.4: a reachable configuration moves the whole key per sample, the shadow is in force, and the
        samples' map (its depth program and texture) does not exist yet."""
        if not any(effects.shadow for effects in self._lookdev_key_sample_masks()):
            return False
        passes = self._lookdev_pass
        return passes is None or passes.sample_map is None or not passes.sample_map.prepared

    def _lookdev_occ_maps_unprepared(self) -> bool:
        """AD-040 §15.17: as `_lookdev_sample_map_unprepared`, for the samples' fill / rim atlas (only while the pass
        occludes)."""
        if not any(effects.shadow for effects in self._lookdev_key_sample_masks()):
            return False
        passes = self._lookdev_pass
        if passes is not None and not passes.occlusion:
            return False
        if passes is None or passes.occ_maps is None or not passes.occ_maps.prepared:
            return True
        eyes = self.eye_display.preview and any(key not in self.entry_surface_render_meshes
                                                for key in self._eye_entries)
        return eyes and (passes.eye_env is None or not passes.eye_env.prepared)

    def lookdev_cube_needed(self) -> bool:
        """AD-039 §8: the next LookDev frame would prefilter the environment cube first (a GL viewport only)."""
        return hasattr(self.render_mesh.store, "vertex_list") and self._lookdev_cube_studio() is not None

    def _lookdev_cube_studio(self, skin=None):
        """AD-039 §8: the studio content the next frame's cube must be prefiltered for (a skin program with
        `CUBE_ENV` is drawn and the pass's cube does not hold that content yet), else None."""
        if skin is None:
            skin = self._lookdev_programs()[0]
        studio = self._lookdev_studio
        if studio is None and self.lookdev_state is not None:
            studio = self.lookdev_state.studio
        if studio is None or not any(len(key) >= 9 and key[8] for key in skin):
            return None
        cube = self._lookdev_pass.cube if self._lookdev_pass is not None else None
        return None if cube is not None and cube.holds(studio) else studio

    def prepare_lookdev(self) -> int:
        """Compile the programs the next LookDev frame draws (the room's entry, once per process, §9). Returns how many
        were compiled."""
        if not hasattr(self.render_mesh.store, "vertex_list"):
            return 0
        skin, eyes = self._lookdev_programs()
        passes = self.lookdev_pass
        before = len(passes.programs) + len(self.eye_pass.programs)
        studio = self._lookdev_cube_studio(skin)
        if studio is not None:  # AD-039 §8: the cube's prefilter (and its copy) behind the same status line
            passes.env_cube().update(studio)
        for key in skin:
            passes.program(*key)
        for level, fit, look, iris, sclera, ld_shadow, area_diffuse, soft_centre, wrap, occlusion in eyes:
            self.eye_pass.program(self.eye_display, level, fit, look, iris, sclera, lookdev=True, ld_shadow=ld_shadow,
                                  area_diffuse=area_diffuse, soft_centre=soft_centre, wrap=wrap, occlusion=occlusion)
            if iris and area_diffuse:  # AD-039 §26: the iris's disc-mean bake, before the frame
                self.eye_pass.table_program(area=True)
            if iris and soft_centre:  # AD-040 §15.4: a point sample (size 0) bakes the plain table
                self.eye_pass.table_program(area=False)
        compiled = 0
        if self._lookdev_sample_map_unprepared():  # AD-040 §15.4: the samples' map and its depth program
            compiled += 1 if passes.sample_shadow().prepare() else 0
        if self._lookdev_occ_maps_unprepared():  # AD-040 §15.17: the fill / rim atlas and its depth program
            compiled += 1 if passes.occlusion_maps().prepare() else 0
            if eyes:  # AD-039 §29
                compiled += 1 if passes.eye_env_maps().prepare() else 0
        accum_due = self._lookdev_accum_unprepared()
        # AD-040 §15.3, never with a cube rebuild in the same call (AD-039 §28 addendum, 2026-12-07): a studio preset's
        # first rebuild and the accumulator's first compile landed in one call once the two conditions could both be
        # true together - untested on the reference PC when §28 was fixed. Studio is None here when the cube held
        # already, or didn't need one this call; `_lookdev_accum_deferred` tells `LookdevRoom.prepare_step` to loop once
        # more so the accumulator's turn, if any, still follows, alone.
        self._lookdev_accum_deferred = accum_due and studio is not None
        if accum_due and studio is None:
            passes.feature_report()
            accum = passes.accumulator() if passes.features.stored_frame else None
            compiled += 2 if accum is not None and accum.prepare() else 0
        return len(passes.programs) + len(self.eye_pass.programs) - before + compiled

    def lookdev_accum_deferred(self) -> bool:
        """AD-039 §28 addendum: the last `prepare_lookdev` skipped the accumulator's first compile because a cube
        rebuild ran in the same call - one more preparing cycle is needed before the room is ready."""
        return self._lookdev_accum_deferred

    def lookdev_frame(self) -> dict:
        """The LookDev frame dict for the bound camera (`lookdev_optics.frame_uniforms`), resolved again only when the
        studio changes (or the camera, with "Licht folgt Kamera")."""
        from .lookdev_optics import frame_uniforms

        state, camera = self.lookdev_state, self.render_mesh.camera
        basis = getattr(camera, "basis", None)
        key = (state, tuple(basis()) if state.follow_camera and basis is not None else None)
        cached = self._lookdev_frame_cache
        if cached is None or cached[0] != key:
            cached = self._lookdev_frame_cache = (key, frame_uniforms(state, camera))
        return cached[1]

    def set_eye_display(self, **changes) -> EyeDisplay:
        """AD-033 §6: the eye view state (`preview`, `reflection`, `refraction`, `tier`) - not saved, no Undo."""
        self.eye_display = replace(self.eye_display, **changes)
        return self.eye_display

    # -- the backdrop (AD-042 §7) ----------------------------------------------------------------------------------

    @property
    def backdrop(self):
        """The `Backdrop` drawn now (None = none), also headless."""
        return self._backdrop

    def set_backdrop(self, backdrop) -> None:
        """A photo behind the meshes, a gate and a passepartout over them (`viewport.backdrop.Backdrop`), or None.
        A new `image_serial` uploads once on the next draw; None (or no image - also an external texture, AD-047 §2)
        frees the uploaded photo's texture now."""
        self._backdrop = backdrop
        bp = self._backdrop_pass
        if bp is not None and (backdrop is None or backdrop.image is None):
            bp.drop_image()

    @property
    def backdrop_pass(self):
        """The backdrop's GL pass (created on first use; GL objects only on its first draw)."""
        if self._backdrop_pass is None:
            from .backdrop_pass import BackdropPass

            self._backdrop_pass = BackdropPass()
        return self._backdrop_pass

    def _backdrop_gl(self) -> bool:
        """A GL store draws the backdrop; headless (TraceStore) it is state only."""
        from .gl_render_store import GLRenderStore

        return issubclass(self._store_type, GLRenderStore)

    @property
    def outline(self):
        """The `Outline` drawn now (None = none), also headless (AD-042 §19.3)."""
        return self._outline

    def set_outline(self, outline) -> None:
        """The model's outline over the photo (`viewport.outline.Outline`), or None; None frees the depth copy's texture
        now (GL context required when there is one)."""
        self._outline = outline
        if outline is None and self._outline_pass is not None:
            self._outline_pass._drop_texture()

    @property
    def outline_pass(self):
        """The outline's GL pass (created on first use; GL objects only on its first draw)."""
        if self._outline_pass is None:
            from .outline_pass import OutlinePass

            self._outline_pass = OutlinePass()
        return self._outline_pass

    def _outline_depth(self) -> int:
        """AD-042 §19.4: LookDev's stored depth texture when it holds this frame's viewport, else 0 (the pass copies)."""
        stored = self._frame_depth
        if stored is None or not stored.valid or not stored.depth:
            return 0
        from .lookdev_stored import viewport_rect

        return stored.depth if stored.rect == viewport_rect() else 0

    def take_outline_notices(self) -> list[str]:
        """AD-042 §19.4: the status line of a failed depth copy, handed out once."""
        if self._outline_pass is None or not self._outline_pass.notices:
            return []
        notices, self._outline_pass.notices = self._outline_pass.notices, []
        return notices

    def _draw_backdrop_image(self, placement: str = BACKDROP_BEHIND) -> None:
        """The photo in its slot (AD-042 §7.2 behind the meshes, §18.2 in front of them): drawn only in the slot of
        its placement; skipped in a capture unless it asked for it (§7.4; a capture draws no overlay slot, so a front
        photo is never in one)."""
        backdrop = self._backdrop
        if backdrop is None or not backdrop.has_image or backdrop.placement != placement:
            return
        if self._capturing and not self._capture_backdrop:
            return
        if self._backdrop_gl():
            self.backdrop_pass.draw_image(backdrop)

    @property
    def eye_pass(self):
        """The eye pass (created on first use; GL objects only once an eye is drawn)."""
        if self._eye_pass is None:
            from .eye_pass import EyePass

            self._eye_pass = EyePass()
        return self._eye_pass

    def remove_object_entry(self, key) -> bool:
        """Entfernt den Eintrag `key` und gibt seine GPU-Objekte frei. True = es gab ihn."""
        entry = self.object_entries.pop(key, None)
        self._entry_display.pop(key, None)
        self._eye_entries.pop(key, None)
        self._entry_looks.pop(key, None)
        self._uv_requests.discard(key)
        self._release_entry_surface(key)
        if entry is None:
            return False
        release = getattr(entry.store, "release", None)
        if release is not None:
            release()
        return True

    def _request_uvs(self, key, on: bool) -> None:
        """AD-038 §4.1: keep (or stop keeping) the triangle UVs of `key`'s RenderMesh and of the surface drawn in its
        place. Set when a LookDraw gains or loses an albedo source, never per frame."""
        if on == (key in self._uv_requests):
            return
        if on:
            self._uv_requests.add(key)
        else:
            self._uv_requests.discard(key)
        if key == EDIT_KEY:
            for rm in (self.render_mesh, self.surface_render_mesh):
                if rm is not None:
                    rm.set_uvs_requested(on)
            return
        entry = self.object_entries.get(key)
        if entry is not None:
            entry.set_uvs_requested(on)
        rm = self.entry_surface_render_meshes.get(key)
        if rm is not None:
            rm.set_uvs_requested(on)

    def _apply_entry_style(self, key, entry: RenderMesh) -> None:
        set_draw_style = getattr(entry.store, "set_draw_style", None)
        if set_draw_style is not None:
            alpha, _ = self._entry_display.get(key, (1.0, False))
            # Auf Objekt-Einträgen liegen keine Linien: kein Polygon-Offset.
            set_draw_style(flat=self.flat, polygon_offset=False, alpha=alpha)
        rm = self.entry_surface_render_meshes.get(key)
        set_draw_style = getattr(rm.store, "set_draw_style", None) if rm is not None else None
        if set_draw_style is not None:
            alpha, _ = self._entry_display.get(key, (1.0, False))
            set_draw_style(flat=self.flat, polygon_offset=False, alpha=alpha)

    def entry_drawn(self, key) -> bool:
        """Wird der Eintrag im aktuellen Display-Modus gezeichnet (AD-021 M2-0, RD-3)?"""
        _, ignores_wireframe = self._entry_display.get(key, (1.0, False))
        return self.show_faces or ignores_wireframe

    def _entry_draw_order(self) -> list:
        """Opake Einträge zuerst, Ghosts danach (RD-1); innerhalb in Anhänge-Reihenfolge."""
        drawn = [key for key in self.object_entries if self.entry_drawn(key)]
        opaque = [k for k in drawn if self._entry_display.get(k, (1.0, False))[0] >= 1.0]
        ghosts = [k for k in drawn if self._entry_display.get(k, (1.0, False))[0] < 1.0]
        return opaque + ghosts

    # -- Platzierung des Edit-Objekts (AD-021 M2-1) ------------------------------

    def set_edit_mesh(self, mesh: Mesh, model_matrix: list[float] | None = None) -> None:
        """Ein anderes Mesh wird das bearbeitete (AD-021 M2-4, E-14): der Eintrag mit
        `SelectionOverlay` und allen Overlays wird für `mesh` neu aufgebaut (ein Rebuild - die
        alte GPU-Geometrie wird freigegeben), Kamera, Aspect, Material und Anzeige gehen mit;
        Auswahl-, Kanten- und Zusatz-Overlays lesen beim nächsten `sync()` `self.mesh`, die Tool-
        Layer werden geleert. Das bisherige Mesh zeichnet der Aufrufer, wenn er will, als
        Objekt-Eintrag (`set_object_entry`) - der Viewport weiß nichts von Objekten."""
        old = self.render_mesh
        release = getattr(old.store, "release", None)
        if release is not None:
            release()
        self.mesh = mesh
        self.geometry_revision += 1
        self.hidden_vertices = frozenset()  # the caller pushes the new edit mesh's own set
        self.hidden_faces = frozenset()
        self._surface_hidden_key = None
        self._face_tints = {}  # ... and its region colours
        self._surface_tint_key = None
        self.render_mesh = RenderMesh(mesh, overlay=self.overlay, store_type=self._store_type)
        self.render_mesh.set_uvs_requested(EDIT_KEY in self._uv_requests)
        if old.material is not None:
            self.render_mesh.bind_material(old.material)
            self.render_mesh.mark_material_dirty()
        if old.camera is not None:
            self.render_mesh.bind_camera(old.camera)
            self.render_mesh.mark_camera_dirty(aspect=old.aspect)
        self.model_matrix = None
        self.set_model_matrix(model_matrix)
        self._edge_highlight = False
        self._apply_draw_style()
        self.set_tool_overlay()
        self._selection_overlays_dirty = True
        self._edges_dirty = True
        self._extra_overlays_dirty = True

    def set_model_matrix(self, matrix: list[float] | None) -> None:
        """Objekt -> Welt des Edit-Objekts (None = Identität): Mesh-Uniform und `view·model`
        für alle Overlays (Modul-Docstring)."""
        self.model_matrix = list(matrix) if matrix is not None else None
        self.render_mesh.set_model_matrix(self.model_matrix)
        if self.surface_render_mesh is not None:
            self.surface_render_mesh.set_model_matrix(self.model_matrix)

    def world_camera_uniforms(self) -> list[float]:
        """`view` + `proj` without a model matrix: for overlays whose points are already world
        coordinates (the object-level gizmo)."""
        return self.render_mesh._camera_uniforms()

    def overlay_camera_uniforms(self) -> list[float]:
        """Die Kamera-Uniforms der Overlays des Edit-Objekts: `view·model` + `proj`."""
        uniforms = self.render_mesh._camera_uniforms()
        if self.model_matrix is None:
            return uniforms
        return _mat4_mul(uniforms[:16], self.model_matrix) + list(uniforms[16:])

    # -- Zusatz-Overlays (WP-SYM-LAB-03 H1) ------------------------------------

    def add_overlay(self, overlay) -> None:
        """Hängt ein Host-Overlay an (Vertrag: Modul-Docstring). Gezeichnet
        wird in Anhänge-Reihenfolge."""
        self.extra_overlays.append(overlay)
        self._extra_overlays_dirty = True

    def remove_overlay(self, overlay) -> bool:
        """Takes a host overlay off again (AD-050: the face-mesh reference is session-only). True = it was attached."""
        if overlay not in self.extra_overlays:
            return False
        self.extra_overlays.remove(overlay)
        return True

    # -- Käfig-Quelle (2026-11-03, MODELING_ON_DEFORMED_SURFACES §15) -------------

    def set_cage_source(self, source) -> None:
        """`source()` -> der gezeigte Käfig (Modul-Docstring) oder None; `None` als Quelle = keine."""
        self._cage_source = source
        self._selection_overlays_dirty = True
        self._extra_overlays_dirty = True
        self._edges_dirty = True

    def overlay_mesh(self) -> Mesh:
        """Das Mesh, dessen Positionen die Overlays des Edit-Objekts zeigen: der Käfig, sonst das Edit-Mesh."""
        return self.cage_mesh if self.cage_mesh is not None else self.mesh

    def sync_cage(self) -> Mesh | None:
        """Bringt den Käfig sofort auf den Stand (ein Pick zwischen einer Operation und dem nächsten Frame)
        und gibt ihn zurück; None ohne Quelle oder ohne Käfig. Ohne Quelle geschieht nichts."""
        if self._cage_source is None:
            return None
        provider = self.surface_provider
        if provider is not None and getattr(provider, "dirty", False):
            self._sync_surface()
        else:
            self._sync_surface_display_state()  # a pick right after Hide reads the surface's own RenderMesh
        self._follow_cage()
        return self.cage_mesh

    def _follow_cage(self) -> bool:
        """Liest die Quelle; True = der gezeigte Käfig hat sich geändert (ein anderes Mesh, oder seit dem letzten
        Aufruf bewegt / gepatcht) - dann folgen Overlays, Wire und alles, was an Positionen hängt."""
        cage = self._cage_source() if self._cage_source is not None else None
        changed = False
        if cage is not self.cage_mesh:
            if self._cage_watch is not None:
                self._cage_watch.close()
            self.cage_mesh = cage
            self._cage_watch = cage.watch() if cage is not None else None
            if cage is None or (self._cage_render_mesh is not None and self._cage_render_mesh.mesh is not cage):
                self._release_cage_render_mesh()
            changed = True
        elif cage is not None and not self._cage_watch.take().is_empty():
            changed = True
        if changed:
            self.geometry_revision += 1
            self._selection_overlays_dirty = True
            self._extra_overlays_dirty = True
            self._edges_dirty = True
        return changed

    def _release_cage_render_mesh(self) -> None:
        rm, self._cage_render_mesh = self._cage_render_mesh, None
        if self._cage_rm_watch is not None:
            self._cage_rm_watch.close()
            self._cage_rm_watch = None
        if rm is not None:
            release = getattr(rm.store, "release", None)
            if release is not None:
                release()

    def _cage_pick_render_mesh(self, cage: Mesh) -> RenderMesh:
        """Der RenderMesh, aus dem das ID-Buffer-Picking den Käfig zeichnet: die Ersatzfläche, wenn sie der Käfig ist,
        sonst ein eigener, nie gezeichneter, der aus dem Journal des Käfigs nachgezogen wird."""
        rm = self.surface_render_mesh
        if rm is None or rm.mesh is not cage:
            rm = self._cage_render_mesh
            if rm is None or rm.mesh is not cage:
                self._release_cage_render_mesh()
                rm = self._cage_render_mesh = RenderMesh(cage, overlay=None, store_type=self._store_type)
                self._cage_rm_watch = cage.watch()
                rm.set_hidden(self.hidden_vertices, self.hidden_faces)
            else:
                change = self._cage_rm_watch.take()
                if change.edges or change.faces or any(
                    before is None or not cage.is_valid_vertex(v) for v, before in change.vertices.items()
                ):
                    rm.mark_topology_dirty()
                elif change.vertices:
                    rm.mark_vertices_dirty(set(change.vertices))
                if rm.hidden_vertices != self.hidden_vertices or rm.hidden_faces != self.hidden_faces:
                    rm.set_hidden(self.hidden_vertices, self.hidden_faces)
            camera = self.render_mesh.camera
            if camera is not None and (rm.camera is not camera or self.render_mesh.dirty.camera):
                rm.bind_camera(camera)
            rm.mark_camera_dirty(aspect=self.render_mesh.aspect)
            rm.set_model_matrix(self.model_matrix)
        return rm

    # -- Ersatzfläche (AD-013 H7) ---------------------------------------------

    def set_surface_provider(self, provider) -> None:
        """Setzt den Provider der Ersatzfläche (Vertrag: Modul-Docstring) oder entfernt ihn
        (None, gibt den RenderMesh frei). Er synct beim nächsten `sync()` in jedem Fall."""
        self.surface_provider = provider
        self._extra_overlays_dirty = True
        self._edges_dirty = True  # a provider whose wire follows its surface (or none any more)
        self._surface_hidden_key = None
        self._surface_tint_key = None
        if provider is not None and hasattr(provider, "set_hidden"):
            # A provider installed after a Hide / Show All learns the current set (it only hears `set_hidden` while it
            # sits in the slot): otherwise SubD drew what is hidden, or hid what is shown (audit 2026-11-04, F3).
            provider.set_hidden(self.hidden_vertices, self.hidden_faces)
        if provider is None:
            self._release_surface()

    def _release_surface(self) -> None:
        rm = self.surface_render_mesh
        self.surface_render_mesh = None
        # The next surface RenderMesh starts without hidden faces and colours, even for the same surface mesh (the
        # morph mix is kept at 0 %): the display state is applied to it afresh.
        self._surface_hidden_key = None
        self._surface_tint_key = None
        if rm is not None:
            release = getattr(rm.store, "release", None)
            if release is not None:
                release()

    def _release_entry_surface(self, key) -> None:
        rm = self.entry_surface_render_meshes.pop(key, None)
        if rm is not None:
            release = getattr(rm.store, "release", None)
            if release is not None:
                release()

    def _sync_entry_surfaces(self, *, apply_moved: bool = True) -> None:
        """H7-E: legt die Ersatzflächen der Objekt-Einträge an, baut sie bei einem anderen Mesh neu
        auf und gibt sie frei, wo der Provider keine mehr nennt."""
        provider = self.surface_provider
        wanted = getattr(provider, "entry_surfaces", None) or {}
        moved = getattr(provider, "entry_moved", None) or {}
        patched = getattr(provider, "entry_topology_changed", None) or ()
        for key in list(self.entry_surface_render_meshes):
            if key not in wanted or key not in self.object_entries:
                self._release_entry_surface(key)
        for key, mesh in wanted.items():
            entry = self.object_entries.get(key)
            if entry is None or mesh is None:
                continue
            rm = self.entry_surface_render_meshes.get(key)
            if rm is None or rm.mesh is not mesh:
                self._release_entry_surface(key)
                rm = RenderMesh(mesh, overlay=None, store_type=self._store_type)
                self.entry_surface_render_meshes[key] = rm
                self._follow_entry(key, entry, rm, rebuilt=True)
            elif apply_moved and key in patched:
                rm.mark_topology_dirty()
            elif apply_moved and moved.get(key):
                rm.mark_vertices_dirty(moved[key])  # RenderMesh copies what it keeps (AD-032 §11.1: no set per frame)

    def _follow_entry(self, key, entry: RenderMesh, rm: RenderMesh, *, rebuilt: bool = False) -> None:
        """Hält die Ersatzfläche eines Eintrags mit dessen Kamera, Material, Matrix und Stil gleich."""
        if rebuilt or rm.camera is not entry.camera:
            if entry.camera is not None:
                rm.bind_camera(entry.camera)
            rm.mark_camera_dirty(aspect=entry.aspect)
        if entry.material is not None and rm.material is not entry.material:
            rm.bind_material(entry.material)
            rm.mark_material_dirty()
        if rm.uvs_requested != entry.uvs_requested:
            rm.set_uvs_requested(entry.uvs_requested)
        if rm.model_matrix != entry.model_matrix:
            rm.set_model_matrix(entry.model_matrix)
        if rebuilt:
            self._apply_entry_style(key, entry)

    def _sync_surface(self) -> None:
        moved = self.surface_provider.sync(self.mesh, self.selection)
        self._sync_entry_surfaces()
        mesh = self.surface_provider.surface_mesh
        rm = self.surface_render_mesh
        if getattr(self.surface_provider, "wire_follows_surface", False) and (
            moved or mesh is not (rm.mesh if rm is not None else None)
            or getattr(self.surface_provider, "surface_topology_changed", False)
        ):
            self._edges_dirty = True  # the wire is drawn at the surface's positions (module docstring)
        if mesh is None:
            self._release_surface()
            return
        if rm is None or rm.mesh is not mesh:
            self._release_surface()
            rm = RenderMesh(mesh, overlay=None, store_type=self._store_type)
            self.surface_render_mesh = rm
            if self.render_mesh.camera is not None:
                rm.bind_camera(self.render_mesh.camera)
            rm.mark_camera_dirty(aspect=self.render_mesh.aspect)
            if self.render_mesh.material is not None:
                rm.bind_material(self.render_mesh.material)
                rm.mark_material_dirty()
            rm.set_uvs_requested(self.render_mesh.uvs_requested)
            rm.set_model_matrix(self.model_matrix)
            self._apply_draw_style()
        elif getattr(self.surface_provider, "surface_topology_changed", False):
            # H7 (2026-10-23): dasselbe Mesh-Objekt, Topologie in place gepatcht - der RenderMesh
            # gleicht sie über sein Journal inkrementell ab (AD-023), statt neu aufzubauen.
            rm.mark_topology_dirty()
        elif moved:
            rm.mark_vertices_dirty(moved)  # RenderMesh copies what it keeps (AD-032 §11.1: no set per frame)
        rm.sync()
        self._sync_surface_display_state()

    def _sync_surface_display_state(self) -> None:
        """Hide / Isolate and the region colours of the edit mesh on the surface RenderMesh (module docstring, display
        state): an ID-identical surface (`wire_follows_surface`) takes the edit mesh's own sets, a derived one (SubD)
        the provider's mapping (`hidden_surface_faces`, `surface_face_tints`). Keyed by the RenderMesh, so a new one
        for the same surface mesh is never skipped; cheap when nothing changed."""
        rm = self.surface_render_mesh
        provider = self.surface_provider
        if rm is None or provider is None:
            return
        if getattr(provider, "wire_follows_surface", False):
            key = (id(rm), self.hidden_vertices, self.hidden_faces)
            if key != self._surface_hidden_key:
                self._surface_hidden_key = key
                rm.set_hidden(self.hidden_vertices, self.hidden_faces)
            key = (id(rm), self._tint_version)
            if key != self._surface_tint_key:
                self._surface_tint_key = key
                rm.set_face_tints(self._face_tints)
            return
        hidden_faces = getattr(provider, "hidden_surface_faces", None)
        if hidden_faces is not None:
            key = (id(rm), provider.hidden_key)
            if key != self._surface_hidden_key:
                self._surface_hidden_key = key
                rm.set_hidden(faces=hidden_faces())
        surface_tints = getattr(provider, "surface_face_tints", None)
        if surface_tints is not None:
            key = (id(rm), provider.hidden_key, self._tint_version)
            if key != self._surface_tint_key:
                self._surface_tint_key = key
                rm.set_face_tints(surface_tints(self._face_tints))

    # -- Tool-Layer (WP-06 B7) -------------------------------------------------

    def set_tool_overlay(self, points=None, segments=None) -> None:
        """Ersetzt die Tool-Layer (`TOOL_LAYERS`): `points`/`segments` sind
        `{layer: [...]}`; fehlende Layer bzw. `None` = leer. Reiner
        Overlay-Zustand - keine Base-Geometrie, kein Selection-Bezug."""
        points = points or {}
        segments = segments or {}
        for layer in TOOL_LAYERS:
            self.tool_point_layers[layer] = [tuple(p) for p in points.get(layer, ())]
            self.tool_line_layers[layer] = [tuple(s) for s in segments.get(layer, ())]
            if self.point_overlay is not None:
                self.point_overlay.set_points(layer, self.tool_point_layers[layer])
            if self.line_overlay is not None:
                self.line_overlay.set_segments(self.tool_line_layers[layer], layer=layer)
        self._update_edge_highlight()

    def _update_edge_highlight(self) -> None:
        # Pfad-Edges liegen wie das Edge-Highlight auf den Faces (Polygon-
        # Offset nötig); die Preview-Linie zeichnet ohne Depth-Test.
        edge_highlight = any(self.line_layers.values()) or any(
            self.tool_line_layers[layer] for layer in _TOOL_DEPTH_TESTED_LINES
        )
        if edge_highlight != self._edge_highlight:
            self._edge_highlight = edge_highlight
            self._apply_draw_style()

    def set_face_tints(self, tints) -> None:
        """Saved regions' colours `{FaceId: (r, g, b)}` of the edit mesh (replaces the previous map); a SubD surface
        gets them through its faces' parents. Whether they show is `set_region_tint`."""
        self._face_tints = dict(tints)
        self._tint_version += 1
        self.render_mesh.set_face_tints(self._face_tints)

    def set_region_tint(self, on: bool) -> None:
        """Draw the regions' colours (pure draw state: one uniform per store, no upload)."""
        self.region_tint = bool(on)
        self._apply_draw_style()

    def _apply_draw_style(self) -> None:
        # Polygon-Offset, sobald Linien auf den Faces liegen: Wire (E40) oder
        # ein Edge-Highlight (B5b) - ohne Offset z-fightet die 1-px-Linie mit
        # der Fläche und erscheint nur gestrichelt.
        set_draw_style = getattr(self.render_mesh.store, "set_draw_style", None)
        if set_draw_style is not None:
            set_draw_style(
                flat=self.flat,
                polygon_offset=self.show_faces
                and (self.show_edges or self._edge_highlight),
            )
        for rm in (self.render_mesh, self.surface_render_mesh):
            set_region_tint = getattr(rm.store, "set_region_tint", None) if rm is not None else None
            if set_region_tint is not None:
                set_region_tint(self.region_tint)
        if self.surface_render_mesh is not None:
            set_draw_style = getattr(self.surface_render_mesh.store, "set_draw_style", None)
            if set_draw_style is not None:
                # Immer mit Offset (2026-10-23): Host-Linien liegen exakt auf dieser Fläche (SubD-
                # Isolinien) oder berühren sie; der Viewport sieht sie nicht. Vorher hing der Offset an
                # Wire/Edge-Highlight - ohne Hover z-fighteten die Isolinien und wirkten gestrichelt.
                set_draw_style(flat=self.flat, polygon_offset=self.show_faces)
        for key, entry in self.object_entries.items():
            self._apply_entry_style(key, entry)

    # -- Kamera-Bindung (duck-typed, siehe Paket-Docstring) ------------------

    def bind_camera(self, camera) -> None:
        self.render_mesh.bind_camera(camera)
        # Initiale Kamera-Uniforms sofort bereitstellen (nicht erst nach
        # dem ersten on_camera_changed()).
        self.render_mesh.mark_camera_dirty()
        for entry in self.object_entries.values():
            entry.bind_camera(camera)
            entry.mark_camera_dirty()
        for rm in self.entry_surface_render_meshes.values():
            rm.bind_camera(camera)
            rm.mark_camera_dirty()
        if self.surface_render_mesh is not None:
            self.surface_render_mesh.bind_camera(camera)
            self.surface_render_mesh.mark_camera_dirty()

    def bind_material(self, material) -> None:
        self.render_mesh.bind_material(material)
        self.render_mesh.mark_material_dirty()
        if self.surface_render_mesh is not None:
            self.surface_render_mesh.bind_material(material)
            self.surface_render_mesh.mark_material_dirty()

    def set_edit_base_color(
        self,
        base_color: tuple[float, float, float] | None,
        finish: SurfaceFinish | None = None,
        texture: str | None = None,
    ) -> bool:
        """Grundfarbe (None = Standardfarbe) und Glanz (None = der von `set_surface_finish`) des
        Edit-Mesh und einer H7-Ersatzfläche: die sichtbare Objekt-Auswahl in Modus `4` (2026-10-16)
        und das Material des Edit-Objekts (AD-024), dazu seine Textur (AD-026, None = keine). Kein
        Rebuild; True = geändert."""
        color = tuple(base_color) if base_color is not None else DEFAULT_BASE_COLOR
        finish = self.surface_finish if finish is None else finish
        current = self.render_mesh.material
        if (
            current is not None and tuple(current.color) == color and getattr(current, "finish", None) == finish
            and getattr(current, "texture", None) == texture
        ):
            return False
        if current is None and color == DEFAULT_BASE_COLOR and finish == DEFAULT_FINISH and texture is None:
            return False
        self.bind_material(Material(color, finish, texture))
        return True

    # -- Notifikations-API (aufgerufen von src.mirai nach Core-Mutationen) --

    def on_vertices_moved(self, vertex_ids: set[VertexId]) -> None:
        self.render_mesh.mark_vertices_dirty(vertex_ids)
        if vertex_ids:
            self.geometry_revision += 1
            self._selection_overlays_dirty = True
            self._edges_dirty = True

    def on_topology_changed(self) -> None:
        self.geometry_revision += 1
        self.render_mesh.mark_topology_dirty()
        self._selection_overlays_dirty = True
        self._edges_dirty = True

    def on_selection_changed(self) -> None:
        self.render_mesh.mark_selection_dirty()
        self._selection_overlays_dirty = True

    def on_material_changed(self) -> None:
        self.render_mesh.mark_material_dirty()
        if self.surface_render_mesh is not None:
            self.surface_render_mesh.mark_material_dirty()

    def on_camera_changed(self, aspect: float | None = None) -> None:
        self.render_mesh.mark_camera_dirty(aspect=aspect)
        for entry in self.object_entries.values():
            entry.mark_camera_dirty(aspect=aspect)
        for rm in self.entry_surface_render_meshes.values():
            rm.mark_camera_dirty(aspect=aspect)
        if self.surface_render_mesh is not None:
            self.surface_render_mesh.mark_camera_dirty(aspect=aspect)

    # -- Frame-Lifecycle -----------------------------------------------------

    def sync(self) -> None:
        """Verarbeitet alle seit dem letzten `sync()` markierten Änderungen.
        Muss vor `render()` aufgerufen werden (typischerweise 1x pro Frame)."""
        self.render_mesh.sync()
        for entry in self.object_entries.values():
            entry.sync()
        # Selektion/Hover, Vertex-Move und Topologie setzen alle dieses Flag.
        changed = self._selection_overlays_dirty or self._extra_overlays_dirty
        provider = self.surface_provider
        if provider is not None and (changed or getattr(provider, "dirty", False)):
            self._sync_surface()
        elif self.surface_render_mesh is not None:
            # Kamera/Aspect (kein Provider-Auslöser) kommen wie bei den Objekt-Einträgen jeden Frame an.
            self.surface_render_mesh.sync()
            self._sync_surface_display_state()  # e.g. new region colours without any other trigger
        if self._cage_source is not None and self._follow_cage():
            changed = True  # the overlays sit on the cage (after the provider: it patches the cage)
        if self._selection_overlays_dirty:
            self._sync_selection_overlays()
        if provider is not None and getattr(provider, "entry_surfaces", None):
            # Ein Eintrag, der erst nach dem Provider-Sync entstand, bekommt seine Fläche ohne Auslöser.
            self._sync_entry_surfaces(apply_moved=False)
        for key, rm in self.entry_surface_render_meshes.items():
            self._follow_entry(key, self.object_entries[key], rm)
            rm.sync()
        if self.show_edges and self._edges_dirty and self._wire_render_mesh() is None:
            self._sync_edges()
        for overlay in self.extra_overlays:
            if changed or getattr(overlay, "dirty", False):
                overlay.sync(self.overlay_mesh() if getattr(overlay, "follows_cage", False) else self.mesh, self.selection)
        self._extra_overlays_dirty = False

    def _sync_selection_overlays(self) -> None:
        mesh = self.overlay_mesh()
        self.point_positions = self.overlay.point_layers(mesh)
        if self.point_overlay is not None:
            for layer, positions in self.point_positions.items():
                self.point_overlay.set_points(layer, positions)
        self.line_layers = self.overlay.line_layers(mesh)
        if self.line_overlay is not None:
            for layer, segments in self.line_layers.items():
                self.line_overlay.set_segments(segments, layer=layer)
        self._update_edge_highlight()
        self.face_layers = self.overlay.face_layers(mesh)
        if self.face_overlay is not None:
            for layer, triangles in self.face_layers.items():
                self.face_overlay.set_triangles(layer, triangles)
        self._selection_overlays_dirty = False

    def set_hidden(self, vertex_ids, face_ids=(), resolved=None) -> None:
        """Hide / Isolate (`mirai.hidden`): die versteckten Vertices und Faces (ersetzen die bisherigen Mengen; Regel:
        `hidden_rule` - eine Face mit versteckter Ecke ist versteckt, eine Kante / ein Vertex, wenn alle ihre Faces es
        sind) werden nicht gezeichnet und nicht gepickt; leer zeigt alles. Der Aufrufer sorgt dafür, dass die Auswahl
        nichts Verstecktes enthält. Die Ersatzfläche folgt beim nächsten `sync()` (Modul-Docstring, Anzeige-Zustand):
        eine SubD-Fläche (H7-Provider mit `set_hidden`) versteckt die Teilflächen der versteckten Käfig-Faces, eine
        ID-identische dieselben Elemente. `resolved`: die Mengen für das Edit-Mesh schon aufgelöst (`hidden_rule`)."""
        self.hidden_vertices = frozenset(vertex_ids)
        self.hidden_faces = frozenset(face_ids)
        self.render_mesh.set_hidden(self.hidden_vertices, self.hidden_faces, resolved)
        provider = self.surface_provider
        if provider is not None and hasattr(provider, "set_hidden"):
            provider.set_hidden(self.hidden_vertices, self.hidden_faces)
        self._surface_hidden_key = None
        self._edges_dirty = True
        self._selection_overlays_dirty = True
        self._extra_overlays_dirty = True

    def _wire_mesh(self):
        """The mesh whose positions the wire shows: the replacement surface if the provider says it
        follows (`wire_follows_surface`, same IDs and edges), else the edit mesh."""
        if self.cage_mesh is not None:
            return self.cage_mesh  # the shown cage (`set_cage_source`)
        rm = self.surface_render_mesh
        if rm is not None and getattr(self.surface_provider, "wire_follows_surface", False):
            return rm.mesh
        return self.mesh

    def _wire_render_mesh(self) -> RenderMesh | None:
        """The synced `RenderMesh` of the wire mesh (`_wire_mesh`) when the line overlay can draw the wire from its
        GL buffers (`GLLineOverlay.draw_mesh_wire`): the edit mesh's or the surface's (an ID-identical one, or the
        shown cage when the surface is the cage). None = the segment path (`_sync_edges`): headless, or a cage under
        a derived surface, whose own RenderMesh is synced only for picks."""
        overlay = self.line_overlay
        can_draw = getattr(overlay, "can_draw_mesh_wire", None)
        if can_draw is None:
            return None
        mesh = self._wire_mesh()
        rm = self.render_mesh
        if rm.mesh is not mesh:
            rm = self.surface_render_mesh
            if rm is None or rm.mesh is not mesh:
                return None
        return rm if can_draw(rm) else None

    @property
    def edge_segments(self) -> list:
        """The wire as `(a, b)` world-position pairs, one per shown edge of the wire mesh. Kept per change only on
        the segment path; while the wire is drawn from the mesh's buffers it is computed on read."""
        if self.show_edges and self._wire_render_mesh() is not None:
            return edge_segments(self._wire_mesh(), self.hidden_vertices, self.render_mesh.resolved_hidden.edges)
        return self._edge_segments

    def _sync_edges(self) -> None:
        # E39: voller Neuaufbau pro dirty Frame (für B5a akzeptiert); nur noch ohne GL-Buffer (`_wire_render_mesh`).
        # The wire mesh has the edit mesh's IDs and edges (cage / ID-identical surface): its resolved edges hold.
        self._edge_segments = edge_segments(
            self._wire_mesh(), self.hidden_vertices, self.render_mesh.resolved_hidden.edges
        )
        if self.line_overlay is not None:
            self.line_overlay.set_segments(self._edge_segments)
        self.render_mesh.stats.count("line_overlay_rebuilds")
        self._edges_dirty = False

    def render(self) -> None:
        """Issue Draw-Call (AD-018 §4.3): delegiert an
        `RenderMesh.render(camera)`, mit der bereits über `bind_camera()`
        gebundenen Kamera. No-Op, solange kein GL-Backend (z.B. `GLRenderStore`)
        gebunden ist oder noch keine Kamera gebunden wurde - siehe
        `RenderMesh.render()`/`resource_store.PygletStore`.

        Bleibt bewusst ohne eigenes Kamera-Argument (wie `sync()`), damit
        `src.mirai`/Entry-Points einen stabilen No-Arg-Aufrufpfad behalten;
        die Kamera-Instanz lebt weiterhin ausschließlich in `RenderMesh`
        (Duck-Typing-Bindung, siehe Paket-Docstring)."""
        if self.render_mesh.camera is None:
            return None
        capture, self._capture_request = self._capture_request, None
        if capture is not None:
            # AD-038 §18 (LD-2): one extra render of the meshes (no overlays) into the back buffer, read back, cleared;
            # then the normal frame. Not a render export (P5): what the room shows, at window resolution.
            from pyglet import gl

            from .lookdev_pass import read_back_buffer

            self._capturing = True
            try:
                self._render_meshes()
            finally:
                self._capturing = False
                self._capture_backdrop = False
            rgba = read_back_buffer()
            if self.meshes_only:  # the playblast (AD-046 §17): this picture is the frame the window shows
                capture(rgba)
                return None
            gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
            capture(rgba)
        if self._render_meshes() is None or self.meshes_only:
            return None
        self._render_overlays()

    def request_capture(self, callback, *, backdrop: bool = False) -> None:
        """AD-038 §18: the next `render()` first draws the meshes without overlays, reads them back and calls
        `callback(rgba)` (an `(h, w, 4)` uint8 array, top row first), then draws the normal frame. A second request
        before that frame replaces the first, flag included. AD-042 §7.4: `backdrop` draws the backdrop photo into the
        capture too (the gate never: it is an overlay); "Bild speichern" leaves it off."""
        self._capture_request = callback
        self._capture_backdrop = bool(backdrop)

    def cancel_capture(self) -> None:
        """Forgets a requested capture that no `render()` has made yet."""
        self._capture_request = None
        self._capture_backdrop = False

    @property
    def capture_pending(self) -> bool:
        return self._capture_request is not None

    def _render_meshes(self):
        """The meshes of `render()` (the background first in LookDev); None = nothing is drawn (no camera)."""
        if self.render_mesh.camera is None:
            return None
        self._frame_depth = None
        light = self.light_uniforms()
        surface = self.surface_render_mesh
        drawn = self.render_mesh if surface is None else surface
        for render_mesh in (drawn, *self.object_entries.values(), *self.entry_surface_render_meshes.values()):
            set_light_uniforms = getattr(render_mesh.store, "set_light_uniforms", None)
            if set_light_uniforms is not None:
                set_light_uniforms(light)
        # Reihenfolge (E40, E45, B7, H1): Mesh, Wire, Face-Highlight,
        # Edge-Highlight, Tool-Linien, Zusatz-Overlays, Punkte.
        if self.shading == "lookdev":
            if self._capturing and self._capture_refined():
                return True
            # AD-040 §15.2: unchanged signature and configuration - the stored colour and depth instead of the meshes
            stored = self._lookdev_stored()
            # AD-042 §19.4: on every path below the stored frame ends holding this frame's depth (composited, refined
            # or just stored) - the outline reads it instead of copying
            self._frame_depth = stored
            if stored is not None:
                from .lookdev_stored import viewport_rect

                key, rect = self._stored_frame_key(drawn), viewport_rect()
                accum = self._lookdev_accum()
                if accum is not None:  # AD-040 §15.3: the refinement
                    self._refine_step(drawn, light, stored, accum, key, rect)
                    return True
                if stored.holds(key, rect):
                    stored.composite()
                    return True
            # AD-040 §4.1: the room times the LookDev step (the meshes, not the overlays); a capture's extra render is
            # not timed (it is not a frame the room shows); a composited step is not timed either
            self._timed_lookdev(drawn, light)
            if stored is not None:
                stored.store(key, rect)
        else:
            self._draw_backdrop_image()  # AD-042 §7.2: behind every mesh
            if self.show_faces:
                drawn.render(self.render_mesh.camera)
            eye_preview = self.eye_display.preview
            for key in self._entry_draw_order():
                # AD-033: an eye entry through the eye pass (False = not drawable yet: drawn as usual).
                eye = self._eye_entries.get(key) if eye_preview else None
                if eye is not None and key not in self.entry_surface_render_meshes:
                    if self.eye_pass.draw(self.object_entries[key], eye, light, self.eye_display):
                        continue
                # H7-E: die Ersatzfläche des Eintrags, wenn der Provider eine nennt.
                self.entry_surface_render_meshes.get(key, self.object_entries[key]).render(self.render_mesh.camera)
        return True

    def _capture_refined(self) -> bool:
        """AD-040 §15.5: a capture while the room refines saves the mean it shows (crossfade included), read back - no
        extra render - unless a backdrop photo is drawn behind the meshes and the capture leaves it out (AD-042 §7.4:
        the samples contain it); then the capture renders. Sets `capture_refined` ((n, N), or None for a render)."""
        self.capture_refined = None
        accum = self._lookdev_pass.accum if self._lookdev_pass is not None else None
        config = self._lookdev_config
        stored = self._lookdev_pass.stored if self._lookdev_pass is not None else None
        if (accum is None or config is None or config.samples <= 1 or self._lookdev_key is None or stored is None
                or accum.n <= 0 or (self._backdrop_signature() is not None and not self._capture_backdrop)):
            return False
        from .lookdev_stored import viewport_rect

        drawn = self.render_mesh if self.surface_render_mesh is None else self.surface_render_mesh
        key = self._stored_frame_key(drawn)
        if not accum.holds(key[:2], viewport_rect()) or accum.depth_key != key[2]:
            return False
        accum.composite(stored, self._lookdev_fade, self._untone())
        self.capture_refined = (min(accum.n, config.samples), config.samples)
        return True

    def _render_overlays(self) -> None:
        """The overlays of `render()`, over the meshes."""
        if (
            self.line_overlay is None
            and self.face_overlay is None
            and self.point_overlay is None
            and not self.extra_overlays
            and self._backdrop is None
            and self._outline is None
        ):
            return None
        # Dieselbe Matrix-Quelle wie die `camera_uniforms` des Mesh
        # (gebundene Kamera + synchronisierter Aspect) - kein zweiter
        # Kamera-Matrix-Pfad (WP-06 B2b, E17).
        camera_uniforms = self.overlay_camera_uniforms()
        # Zusatz-Overlays mit `DRAW_UNDER_HIGHLIGHTS` (Soft-Shading, 2026-10-22) liegen unter Wire,
        # Auswahl- und Hover-Markierung, damit diese lesbar oben bleiben.
        for overlay in self.extra_overlays:
            if getattr(overlay, "DRAW_UNDER_HIGHLIGHTS", False):
                overlay.draw(camera_uniforms)
        # AD-042 §7.3, §18.2: the front photo, then the passepartout and the gate line - after the under-highlight
        # extras (they are covered and darkened too), before the wire, the highlights and the points (readable on top)
        self._draw_backdrop_image(BACKDROP_FRONT)
        # AD-042 §19.5: the outline over the front photo, under the passepartout (darkened outside the gate like the
        # model) and under the wire, the highlights and the points
        if self._outline is not None and self._backdrop_gl():
            self.outline_pass.draw(self._outline, camera_uniforms[16:32],
                                   gate=None if self._backdrop is None else self._backdrop.gate,
                                   depth=self._outline_depth())
        if self._backdrop is not None and self._backdrop_gl():
            self.backdrop_pass.draw_gate(self._backdrop)
        if self.line_overlay is not None and self.wire_drawn():
            wire_rm = self._wire_render_mesh()
            if wire_rm is not None:
                self.line_overlay.draw_mesh_wire(wire_rm, camera_uniforms)
            else:
                self.line_overlay.draw(camera_uniforms, layers=(WIRE_LAYER,))
        if self.face_overlay is not None and any(self.face_layers.values()):
            self.face_overlay.draw(camera_uniforms)
        if self.line_overlay is not None and any(self.line_layers.values()):
            self.line_overlay.draw(camera_uniforms, layers=(HOVER_LAYER, SELECTED_LAYER))
        if self.line_overlay is not None and any(self.tool_line_layers.values()):
            self.line_overlay.draw(camera_uniforms, layers=_TOOL_LINE_DRAW_ORDER)
        for overlay in self.extra_overlays:
            if not getattr(overlay, "DRAW_UNDER_HIGHLIGHTS", False):
                overlay.draw(camera_uniforms)
        if self.point_overlay is not None:
            self.point_overlay.draw(camera_uniforms)

    def _render_lookdev(self, drawn: RenderMesh, light: dict, key_sample=None, occ_sample=None) -> None:
        """AD-038 §3.1: `render()`'s loop and order with three steps changed - the background first, every mesh with a
        LookDraw through the LookDev pass, the eyes through the eye pass's LOOKDEV variant. Entries without a LookDraw
        (References, LD-D15 open) keep the Worklight draw. AD-039 S1: with the shadow on, the key's map is brought up
        to date before the background (re-rendered only on a change, `KeyShadow.key`); skin and teeth cast and receive.
        AD-039 S2: with `eye_shadow` as well the eyes receive it - when a skin casts; since §25 they cast beside it. AD-039 S3:
        `dual_lobe` draws the skin's highlight with two lobes (the eyes keep theirs). AD-039 S4: `thickness` reads the
        key's map a second time on the skin (the light through thin parts). AD-039 S7: `maps` draws the materials'
        roughness, normal and translucency maps. AD-039 S5: `cube` reads the studio's reflection on the skin from its
        prefiltered cube, brought up to date before the background (prefiltered only on a studio content change).
        AD-039 S6: `regions` draws the objects' region materials (each drawn RenderMesh's triangle slots brought up to
        date first; off = one material per object, the slots freed). AD-039 S8: `area_diffuse` draws the lights' diffuse
        term on the skin as finite emitters, and since §26 on the eyes as well. AD-039 S9: `soft_shadow` gives the skin's key
        lookups the penumbra of the key's disc and keeps the map at full resolution (the eyes keep their lookup on it).
        AD-040 (LD-3a): with the room's `RenderConfig` the frame draws its effects (within the ones in force), its map
        size and update policy and its cube's sample count - existing defines and instances only.
        AD-040 §15.4 / §15.12 (Stage 3): `key_sample` = (direction, intensity scale[, highlight directions]) draws one
        sample of the whole jittered key - skin and eyes read one new frame dict whose seven key entries describe that
        point light (`key_sample_frame`, size 0; the cached frame is not touched), the key's map is the samples' own
        (`sample_shadow`, full resolution from that direction; the room's map is not rendered), and the eye's soft
        highlight stays on the frame's key (Q-LD3B-6, the SOFT_CENTRE variant). AD-040 §15.14: with the third element
        the skin draws the `KEY_SPEC_SET` variant - the key's highlight as the mean over those directions of the disc,
        diffuse and shadow the sample's point key (the eyes are unchanged). AD-049: without it (the pass's
        `area_spec`) the skin draws its `AREA_SPEC` variant - the frame's whole key highlight from `u_ld_key_area_*`
        (which `key_sample_frame` keeps) times this sample's visibility. AD-040 §15.17: `occ_sample` = ((fill direction,
        rim direction), (fill lit, rim lit)) of the sample (`_occ_sample`): the pass's fill / rim atlas is brought up to
        date from those directions with the key's casters and every skin draws its `OCCLUSION` variant. AD-039 §29: the
        eyes read the same atlas and, for the environment, their own maps (`EyeEnvMaps`) from the sample's third
        element (index, count) - with `eye_shadow` in force, like the key's shadow on them."""
        camera = self.render_mesh.camera
        central = frame = self.lookdev_frame()
        soft_centre = None
        key_spec = False
        if key_sample is not None:
            from .lookdev_optics import key_sample_frame

            direction, scale = key_sample[:2]
            spec_dirs = key_sample[2] if len(key_sample) > 2 else None
            key_spec = spec_dirs is not None
            frame = key_sample_frame(central, direction, scale, 0.0, spec_dirs)
            soft_centre = (central["u_key_dir"], central["u_ld_key_up"], central["u_ld_key_right"], 1.0 / scale)
        passes = self.lookdev_pass
        skins = []  # in draw order: (drawn RenderMesh, its LookDraw, None) or (None, the EyeDraw, the eye entry key)
        if self.show_faces:
            skins.append((drawn, self._edit_look, None))
        eye_preview = self.eye_display.preview
        for key in self._entry_draw_order():
            eye = self._eye_entries.get(key) if eye_preview else None
            if eye is not None and key not in self.entry_surface_render_meshes:
                skins.append((None, eye, key))
                continue
            skins.append((self.entry_surface_render_meshes.get(key, self.object_entries[key]),
                          self._entry_looks.get(key), None))
        shadow = eye_shadow = occlusion = eye_occlusion = None
        effects = self.lookdev_effects(wanted=False)
        config = self._lookdev_config
        if config is not None:  # AD-040 §2: the quality manager's configuration, within the effects in force (Q2)
            from .lookdev_quality import intersect

            effects = intersect(effects, config.effects)
        if effects.shadow:
            casters = [rm for rm, look, eye_key in skins if eye_key is None and self._casts_key_shadow(rm, look)]
            # AD-039 §25 (Q-P3-5 revised): the eyeballs cast too (shrunk, `lookdev_shadow.EYE_CASTER_SCALE`), so a
            # socket open behind a lid rim is closed for the key - only beside a casting skin (an eye alone: S2-5)
            eyes = [self.object_entries[eye_key] for _rm, _look, eye_key in skins
                    if eye_key is not None and getattr(self.object_entries[eye_key].store, "alpha", 1.0) >= 1.0
                    ] if casters else []
            if key_sample is not None:  # AD-040 §15.4: the sample's own map, full resolution (a point key)
                shadow = passes.sample_shadow()
                shadow.update(casters, frame["u_ld_light_dir"][0], 0.0, 0, eyes=eyes)
                if occ_sample is not None and casters and any(occ_sample[1]):  # AD-040 §15.17
                    occlusion = passes.occlusion_maps()
                    occlusion.update_lights(casters, occ_sample[0], occ_sample[1], eyes=eyes)
                if occ_sample is not None and effects.eye_shadow and eyes:  # AD-039 §29
                    environment = None
                    if float(frame["u_ld_env_intensity"]) > 0.0:
                        environment = passes.eye_env_maps()
                        environment.update_environment(casters, eyes, *occ_sample[2])
                    eye_occlusion = tuple(maps if maps is not None and maps.ready else None
                                          for maps in (occlusion, environment))
            else:
                shadow = passes.key_shadow(config.shadow_size if config is not None else None)
                # AD-039 §24: the soft shadow keeps the map at full resolution (its penumbra comes from the blocker
                # distance, not from fewer texels): the key's size 0 for the map. AD-040 §2.2: while Interactive a
                # caster-only change may keep the last map (`shadow_updates`)
                shadow.update(casters, frame["u_ld_light_dir"][0],
                              0.0 if effects.soft_shadow else frame["u_ld_light_size"][0],
                              config.shadow_defer if config is not None else 0, eyes=eyes)
            if effects.eye_shadow and casters:
                eye_shadow = shadow
        cube = None
        skin_drawn = any(look is not None for _rm, look, eye_key in skins if eye_key is None)
        if effects.cube and passes.env_spec and skin_drawn:
            cube = passes.env_cube(config.cube_samples if config is not None else None)
            cube.update(self.lookdev_state.studio)
        for rm, look, eye_key in skins:
            if eye_key is None:
                self._sync_material_slots(rm, look, effects.regions)
        passes.draw_background(*self.lookdev_state.background_colours())
        self._draw_backdrop_image()  # AD-042 §7.2: on the studio background, behind every mesh
        for rm, look, eye_key in skins:
            if eye_key is not None:
                if self.eye_pass.draw(self.object_entries[eye_key], look, light, self.eye_display, lighting=frame,
                                      shadow=eye_shadow, area_diffuse=effects.area_diffuse, soft_centre=soft_centre,
                                      occlusion=eye_occlusion):
                    continue
                rm = self.entry_surface_render_meshes.get(eye_key, self.object_entries[eye_key])
                look = self._entry_looks.get(eye_key)
            if look is None or not passes.draw(rm, look, frame, shadow, effects.dual_lobe, effects.thickness,
                                               effects.maps, cube, effects.regions, effects.area_diffuse,
                                               effects.soft_shadow, self.flat, key_spec, occlusion=occlusion):
                rm.render(camera)

    def wire_drawn(self) -> bool:
        """Zeichnet `render()` den Wire des Edit-Mesh? Nicht, solange eine Ersatzfläche gezeichnet wird,
        deren Provider die Kanten selbst zeigt (`replaces_wire`, H7 2026-10-23)."""
        if not self.show_edges:
            return False
        surface_shown = self.show_faces and self.surface_render_mesh is not None
        return not (surface_shown and getattr(self.surface_provider, "replaces_wire", False))

    # -- GPU-Picking (AD-022 B2-out) --------------------------------------------

    def gpu_pick_mesh(self, *, sync_cage: bool = True):
        """Der `RenderMesh` der Edit-Mesh, synchronisiert, wenn seine Buffer für ein GPU-Picking taugen
        (GL-Store, VertexList, Kamera) - sonst None (headless: CPU-Picker). Synchronisiert vorher alles
        Ausstehende, damit ein Pick direkt nach einer Operation oder einem Undo nie die Buffer des
        vorigen Mesh-Zustands liest (AD-022 §5, Hover-Reihenfolge). Mit einem Käfig (`set_cage_source`) dessen
        RenderMesh: das ID-Buffer zeigt dann die gezeichnete Mischung, nicht die Ruheform (§15)."""
        from .gpu_picker import GpuPicker

        # `sync_cage=False`: the host brought the cage up to date itself (and knows none is due)
        cage = self.sync_cage() if sync_cage else self.cage_mesh
        rm = self.render_mesh if cage is None else self._cage_pick_render_mesh(cage)
        dirty = rm.dirty
        if dirty.topology or dirty.geometry or dirty.camera or rm._model_dirty:
            rm.sync()
        return rm if GpuPicker.can_pick(rm) else None

    @property
    def gpu_picker(self):
        picker = getattr(self, "_gpu_picker", None)
        if picker is None:
            from .gpu_picker import GpuPicker

            picker = self._gpu_picker = GpuPicker()
        return picker

    # -- Zugriff für Tests/Diagnose -------------------------------------------

    @property
    def benchmark_counters(self) -> dict:
        return self.render_mesh.benchmark_counters

    def resource_ids(self) -> dict[str, int]:
        return self.render_mesh.resource_ids()

