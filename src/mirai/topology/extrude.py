"""Multi-Face-Extrude tool (AP-05; moved from the Playground in WP-06 Slice B9).

Moved (not copied) from `playground/topology_tools/extrude.py`: Production
(`mirai.application`, hold `T`) and the Playground (`playground/window.py`) share
this one implementation. The algorithm is unchanged. What changed is only the
Tool contract: parameterless `__init__`, context (`scene`, `camera`,
`face_ids`) through `begin(**params)`, `TopologyToolError` imported from
`connect_per_face` instead of defined a second time, and the read-only
`total_distance`/`vertex_ids` the Application needs.

Multi-Face-Extrude via Boundary-Edge-Regel: Jede Edge, die zu genau einer
selektierten Face gehört, ist eine Boundary-Edge und bekommt eine Seitenwand.
Edges zwischen zwei selektierten Faces sind intern — keine Wand.

Bei genau 1 selektierter Face ist jede ihrer Edges automatisch Boundary → das
Single-Face-Verhalten ist identisch zum bisherigen Verhalten (echter Refaktor,
keine Parallel-Implementierung).

Normale: pro zusammenhängender Komponente (nicht global) — verhindert, dass
entgegengesetzt orientierte Regionen eine Null-Summe erzeugen und in den
Z-Fallback rutschen. Die Distanz-Referenzachse bleibt global (bekannte,
akzeptierte Ungenauigkeit im entgegengesetzten Fall).

Lifecycle:
    activate()
    begin(scene, camera, face_ids, **_) → Snapshot + Topologie aufgebaut,
                                          Selection auf Result-Faces remapped
                                          (INTERACTING)
    update(dx, dy, w, h)*               → Extrusions-Distanz live
    commit()                            → MeshDeltaCommand → history.push(),
                                          returns frozenset[FaceId] (neue Caps)
    cancel()                            → mesh.rollback_change(before), Selection restore
    deactivate()

Symmetrie (AD-SYM-03 Slice 7): `begin(symmetric_plan=...)` nimmt optional ein Plan-Objekt
(`mirai.symmetric_extrude.SymmetricExtrudePlan`, duck-typed wie `KnifeTool`s `symmetric_commit`; dieses
Modul importiert nichts aus der Symmetrie). Der Plan liefert die Referenz-Normale für die Distanz
(`reference_normal`), platziert die Cap-Vertices spiegelbildlich (`place`), pflegt beim Commit Seam und
Delta (`finish`) und wählt die Selection danach (`residue`). Eine Ablehnung beim Commit erkennt das Tool
an `commit_refusal` auf der Exception: Commit zurückgenommen, keine History, `refusal` trägt den Text.
Ohne Plan ist das Verhalten unverändert.
"""

from __future__ import annotations

from typing import Any

from core import FaceId, VertexId
from core.operations.topology import MeshDeltaCommand
from core.selection import SelectionMode

from ..interaction.tool import Tool
from ..regions import inherit_children_into
from .connect_per_face import TopologyToolError


def _compute_face_normal(
    mesh, boundary: list[VertexId]
) -> tuple[float, float, float]:
    """Newell-Normale für eine beliebige planare Face."""
    nx, ny, nz = 0.0, 0.0, 0.0
    n = len(boundary)
    for i in range(n):
        curr = mesh.vertex_position(boundary[i])
        nxt = mesh.vertex_position(boundary[(i + 1) % n])
        nx += (curr[1] - nxt[1]) * (curr[2] + nxt[2])
        ny += (curr[2] - nxt[2]) * (curr[0] + nxt[0])
        nz += (curr[0] - nxt[0]) * (curr[1] + nxt[1])
    length = (nx * nx + ny * ny + nz * nz) ** 0.5
    if length < 1e-12:
        return (0.0, 0.0, 1.0)
    return (nx / length, ny / length, nz / length)


def _connected_components(
    face_ids: frozenset[FaceId], mesh
) -> list[frozenset[FaceId]]:
    """BFS über Adjazenz-Edges: liefert zusammenhängende Gruppen aus face_ids."""
    remaining = set(face_ids)
    components: list[frozenset[FaceId]] = []
    while remaining:
        start = next(iter(remaining))
        component: set[FaceId] = set()
        queue = [start]
        while queue:
            fid = queue.pop()
            if fid in component:
                continue
            component.add(fid)
            remaining.discard(fid)
            for eid in mesh.face_edges(fid):
                for neighbor in mesh.edge_faces(eid):
                    if neighbor in face_ids and neighbor not in component:
                        queue.append(neighbor)
        components.append(frozenset(component))
    return components


class ExtrudeTool(Tool):
    """Interaktives Multi-Face-Extrude-Tool (Production und Artist Playground).

    Adaptiert aus experiments/mirai_bastel_viewport_V1/viewport/extrude_tool.py,
    aber gegen src/core (nicht den V1-Fork) und mit einem Mesh-History-Command (seit 2026-10-21 MeshDeltaCommand) statt
    V1-eigenem _SnapshotCommand. Verallgemeinert auf beliebige Face-Mengen
    via Boundary-Edge-Regel.
    """

    def __init__(self) -> None:
        super().__init__()
        self._scene = None
        self._camera = None
        self._face_ids: frozenset[FaceId] = frozenset()
        self._normal: tuple[float, float, float] | None = None  # globale Referenz für Distanz-Skalar
        self._vertex_normal: dict[VertexId, tuple[float, float, float]] = {}  # pro Vertex: Komponenten-Normale
        self._original_positions: dict[VertexId, tuple] = {}
        self._old_to_new: dict[VertexId, VertexId] = {}
        self._new_face_ids: frozenset[FaceId] = frozenset()
        # Saved regions: the original face each created wall / cap grew from (they inherit its regions)
        self._face_source: dict[FaceId, FaceId] = {}
        self._before_state = None  # MeshChange (Journal) zwischen begin() und commit()/cancel()
        self._before_sel_mode: SelectionMode | None = None
        self._before_sel_faces: frozenset = frozenset()
        self._total_distance: float = 0.0
        self._symmetric = None  # optionaler Plan (siehe Modul-Docstring)
        self._derive = None  # Folge-Callback des Hosts für neue Faces (`_on_begin`)
        self._refusal: str | None = None

    @property
    def refusal(self) -> str | None:
        """Text der Symmetrie-Ablehnung des letzten `commit()` (None = kein Commit abgelehnt); in diesem
        Fall wurde das Mesh exakt zurückgesetzt und kein History-Eintrag erzeugt."""
        return self._refusal

    @property
    def new_face_ids(self) -> frozenset[FaceId]:
        return self._new_face_ids

    @property
    def total_distance(self) -> float:
        """Signed distance along the reference normal so far (negative = pocket)."""
        return self._total_distance

    @property
    def vertex_ids(self) -> set[VertexId]:
        """The new (cap) vertices, i.e. the ones `update()` moves."""
        return set(self._old_to_new.values())

    # -- Tool hooks ----------------------------------------------------------

    def _on_begin(self, scene, camera, face_ids: set[FaceId], symmetric_plan=None, shown=None, derive=None,
                  **_: Any) -> None:
        # `derive(mesh, change, parents)`: the host's view-state follow-up of new faces (hidden faces stay hidden,
        # `Application._hidden_inherit`), called after the topology is built and again at the commit, inside the
        # recording, with the source face of every wall and cap.
        # Validation first: a refused begin must leave the mesh and the tool untouched.
        mesh = scene.mesh
        face_ids_frozen = frozenset(face_ids)
        # MODELING_ON_DEFORMED_SURFACES §15: the drag maps pixels at the depth where the region is *drawn* (`shown`,
        # the morph mix, same IDs); the mix shifts each point by a constant offset, so the shift is fixed here.
        self._anchor_shift = None
        if shown is not None and shown is not mesh:
            ids = {v for f in face_ids_frozen if mesh.is_valid_face(f) for v in mesh.face_vertices(f)}
            ids = [v for v in ids if shown.is_valid_vertex(v)]
            if ids:
                self._anchor_shift = tuple(
                    sum(shown.vertex_position(v)[k] - mesh.vertex_position(v)[k] for v in ids) / len(ids)
                    for k in range(3)
                )

        if not face_ids_frozen:
            raise TopologyToolError("Mindestens eine Face erforderlich.")
        for fid in face_ids_frozen:
            if not mesh.is_valid_face(fid):
                raise TopologyToolError(f"Ungültige Face: {fid!r}")
            if len(mesh.face_vertices(fid)) < 3:
                raise TopologyToolError("Face benötigt mindestens 3 Vertices.")

        self._scene = scene
        self._camera = camera
        self._symmetric = symmetric_plan
        self._derive = derive
        self._refusal = None

        # Änderungs-Journal vor jeder Mutation (AD-023 H1): Commit -> MeshDelta, Cancel -> Rollback
        self._before_state = mesh.begin_change()
        sel = self._scene.selection
        self._before_sel_mode = sel.mode
        self._before_sel_faces = frozenset(sel.faces)

        # A failure half-way (the Core refusing a face) must not leave half an
        # extrusion behind: the tool stays ACTIVE after a raising begin().
        try:
            self._build_extrusion(mesh, sel, face_ids_frozen)
        except BaseException:
            self._on_cancel()
            raise

    def _build_extrusion(self, mesh, sel, face_ids_frozen: frozenset[FaceId]) -> None:
        self._face_ids = face_ids_frozen

        # Globale Referenz-Normale (für Drag-Distanz-Projektion).
        # Bei entgegengesetzt orientierten Regionen kann die Summe ≈ 0 werden
        # → Fallback Z. Das ist bekannte, akzeptierte Ungenauigkeit: die Geometrie
        # bewegt sich trotzdem korrekt (via _vertex_normal), nur der Distanz-
        # Skalar ist im entgegengesetzten Fall unpräzise.
        nx, ny, nz = 0.0, 0.0, 0.0
        for fid in face_ids_frozen:
            fn = _compute_face_normal(mesh, mesh.face_vertices(fid))
            nx += fn[0]; ny += fn[1]; nz += fn[2]
        length = (nx * nx + ny * ny + nz * nz) ** 0.5
        self._normal = (nx / length, ny / length, nz / length) if length >= 1e-12 else (0.0, 0.0, 1.0)
        if self._symmetric is not None:
            # Gespiegelte Faces heben sich in der Summe auf: unter Symmetrie misst die Seite, auf der
            # gearbeitet wird (X5).
            self._normal = self._symmetric.reference_normal

        # Komponenten-Normale pro zusammenhängender Gruppe.
        # Jeder Vertex bekommt die Normale seiner Komponente. Corner-Case: ein
        # Vertex gehört zu zwei Komponenten über eine gemeinsame Ecke (keine Edge)
        # → letzter Schreibzugriff gewinnt (deterministisch, kommt am Würfel nicht vor).
        components = _connected_components(face_ids_frozen, mesh)
        self._vertex_normal = {}
        for comp in components:
            cnx, cny, cnz = 0.0, 0.0, 0.0
            for fid in comp:
                fn = _compute_face_normal(mesh, mesh.face_vertices(fid))
                cnx += fn[0]; cny += fn[1]; cnz += fn[2]
            clen = (cnx * cnx + cny * cny + cnz * cnz) ** 0.5
            cn = (cnx / clen, cny / clen, cnz / clen) if clen >= 1e-12 else (0.0, 0.0, 1.0)
            for fid in comp:
                for vid in mesh.face_vertices(fid):
                    self._vertex_normal[vid] = cn

        # Union aller Vertices aus allen selektierten Faces (keine Duplikate)
        all_vids: set[VertexId] = set()
        for fid in face_ids_frozen:
            all_vids.update(mesh.face_vertices(fid))

        self._original_positions = {vid: mesh.vertex_position(vid) for vid in all_vids}
        self._total_distance = 0.0

        # Ein neuer Vertex pro altem Vertex - als Kopie (AD-025 Phase 5): in jedem Punkt-Layer
        # bekommt die Cap-Ecke den Wert ihrer Quelle, der Drag bewegt danach nur Positionen.
        self._old_to_new = {}
        self._face_source = {}
        for vid in all_vids:
            self._old_to_new[vid] = mesh.add_vertex(mesh.vertex_position(vid), origin=((vid, 1.0),))

        # UVs (AD-026): der Deckel übernimmt die UVs seiner Original-Face, eine Wand die der
        # Original-Face an ihren beiden Ecken (oben wie unten) - in UV eine Linie, wie Blender sie
        # einer Extrude-Wand gibt; die Textur des Deckels bleibt dadurch unverändert.
        has_uvs = mesh.has_face_uvs()

        # Seitenwände: nur Boundary-Edges (genau 1 angrenzende Face in face_ids_frozen)
        for fid in face_ids_frozen:
            boundary = mesh.face_vertices(fid)
            edges = mesh.face_edges(fid)
            uvs = mesh.face_uvs(fid) if has_uvs else None
            n = len(boundary)
            for i, eid in enumerate(edges):
                adj = mesh.edge_faces(eid)
                in_sel = sum(1 for f in adj if f in face_ids_frozen)
                if in_sel == 1:  # Boundary-Edge → Seitenwand
                    v_curr = boundary[i]
                    v_next = boundary[(i + 1) % n]
                    wall_uvs = None if uvs is None else (uvs[i], uvs[(i + 1) % n], uvs[(i + 1) % n], uvs[i])
                    wall = mesh.add_face(
                        [v_curr, v_next, self._old_to_new[v_next], self._old_to_new[v_curr]],
                        wall_uvs,
                        infer_uvs=False,
                    )
                    self._face_source[wall] = fid

        # Cap-Faces: eine pro Original-Face, auf neue Vertices gemappt
        new_face_ids: set[FaceId] = set()
        for fid in face_ids_frozen:
            new_boundary = [self._old_to_new[vid] for vid in mesh.face_vertices(fid)]
            cap = mesh.add_face(new_boundary, mesh.face_uvs(fid) if has_uvs else None, infer_uvs=False)
            new_face_ids.add(cap)
            self._face_source[cap] = fid

        # Kanten der Original-Region merken, bevor die Faces verschwinden: nur
        # diese dürfen anschließend als Rest-Geometrie bereinigt werden.
        region_edges: set = set()
        for fid in face_ids_frozen:
            region_edges.update(mesh.face_edges(fid))

        # Original-Faces entfernen
        for fid in face_ids_frozen:
            mesh.remove_face(fid)

        self._prune_leftover_geometry(mesh, region_edges, all_vids)

        self._new_face_ids = frozenset(new_face_ids)

        # Selection-Sync: Alle entfernten Faces aus Selection rauswerfen und
        # auf neue Cap-Faces remappen — verhindert tote FaceIds im VBO-Rebuild.
        if sel.mode is SelectionMode.FACE:
            dead = face_ids_frozen & frozenset(sel.faces)
            if dead:
                sel.remove(dead)
                valid_new = {fid for fid in self._new_face_ids if mesh.is_valid_face(fid)}
                if valid_new:
                    sel.add(valid_new)
        if self._derive is not None:  # after the selection sync: the host drops what stays hidden from it
            self._derive(mesh, self._before_state, {f: (src,) for f, src in self._face_source.items()})

    def _on_update(self, dx: float, dy: float, width: int, height: int) -> None:
        if self._normal is None or not self._old_to_new:
            return

        mesh = self._scene.mesh
        anchor = self._face_center_original()
        shift = getattr(self, "_anchor_shift", None)
        if shift is not None:
            anchor = (anchor[0] + shift[0], anchor[1] + shift[1], anchor[2] + shift[2])
        world_delta = self._camera.screen_delta_to_world(
            anchor, dx, dy, width, height
        )
        # Globale Referenz-Normale für den Distanz-Skalar (gemeinsam für alle Komponenten)
        gx, gy, gz = self._normal
        self._total_distance += world_delta[0] * gx + world_delta[1] * gy + world_delta[2] * gz

        placed = {}
        for old_vid in self._old_to_new:
            orig = self._original_positions[old_vid]
            vn = self._vertex_normal[old_vid]  # Komponenten-Normale dieses Vertex
            placed[old_vid] = (
                orig[0] + vn[0] * self._total_distance,
                orig[1] + vn[1] * self._total_distance,
                orig[2] + vn[2] * self._total_distance,
            )
        if self._symmetric is not None:
            placed = self._symmetric.place(placed)  # exakt gespiegelt, Seam-Vertices auf der Ebene (X4)
        for old_vid, new_vid in self._old_to_new.items():
            mesh.set_vertex_position(new_vid, placed[old_vid])

    def _on_commit(self) -> frozenset[FaceId] | None:
        mesh = self._scene.mesh
        if self._symmetric is not None:
            # Seam und Delta vor dem Export: der Endzustand (samt Seam-Definition) ist der History-Zustand.
            try:
                self._symmetric.finish(mesh, self._old_to_new)
            except Exception as exc:
                self._on_cancel()  # was auch schiefging: exakter Vorzustand, keine History
                if not getattr(exc, "commit_refusal", False):
                    raise
                self._refusal = str(exc)
                return None
        change, self._before_state = self._before_state, None
        # Saved regions (PROVISIONAL, Manu 2026-10-25): caps and walls inherit from the face they grew from; written
        # inside the still active recording, so Undo restores the mesh and the regions together.
        inherit_children_into(mesh, {f: (src,) for f, src in self._face_source.items()})
        if self._derive is not None:
            self._derive(mesh, change, {f: (src,) for f, src in self._face_source.items()})
        self._scene.history.push(
            MeshDeltaCommand(mesh=mesh, delta=mesh.end_change(change), description="Extrude")
        )
        sel = self._scene.selection
        sel.clear()
        sel.mode = SelectionMode.FACE
        valid = {fid for fid in self._new_face_ids if mesh.is_valid_face(fid)}
        if self._symmetric is not None:
            valid = set(self._symmetric.residue(mesh, valid))  # Deckel auf den Arbeitsseiten (X8)
        if valid:
            sel.set(valid)
        return self._new_face_ids

    def _on_cancel(self) -> None:
        if self._before_state is not None:
            change, self._before_state = self._before_state, None
            self._scene.mesh.rollback_change(change)
        sel = self._scene.selection
        sel.clear()
        if self._before_sel_mode is not None:
            sel.mode = self._before_sel_mode
        # Nur gültige Face-IDs zurücksetzen (nach dem Rollback sind alte IDs wieder valide)
        mesh = self._scene.mesh
        valid = {fid for fid in self._before_sel_faces if mesh.is_valid_face(fid)}
        if valid:
            sel.set(valid)

    def _on_deactivate(self) -> None:
        self._scene = None
        self._camera = None
        self._face_ids = frozenset()
        self._normal = None
        self._vertex_normal = {}
        self._original_positions = {}
        self._old_to_new = {}
        self._face_source = {}
        self._new_face_ids = frozenset()
        if self._before_state is not None and self._scene is not None:
            self._scene.mesh.release_change(self._before_state)
        self._before_state = None
        self._before_sel_mode = None
        self._before_sel_faces = frozenset()
        self._total_distance = 0.0
        self._symmetric = None
        self._derive = None
        self._refusal = None

    # -- Intern --------------------------------------------------------------

    @staticmethod
    def _prune_leftover_geometry(mesh, region_edges: set, region_vertices: set) -> None:
        """Entfernt die Rest-Geometrie der ursprünglichen Region.

        Mesh.remove_face() lässt freie Edges/Vertices bewusst stehen und der
        Core (eingefroren) hat keine remove_edge/remove_vertex-Primitive. Ohne
        Bereinigung blieben die *inneren* Edges (und innere Vertices) der Region
        als Wireframe ohne Fläche an der Originalposition zurück.

        Es werden ausschließlich Edges aus `region_edges` ohne Face und
        anschließend Vertices aus `region_vertices` ohne Edge entfernt — fremde
        freie Edges (Knife/Connect) bleiben unberührt. Umsetzung über
        `Mesh.delete_edges` (seit 2026-10-21; vorher ein Umweg über
        export_state()/load_state() des ganzen Mesh); IDs übriger Elemente
        bleiben unverändert (AD-001).
        """
        orphan_edges = [e for e in region_edges if not mesh.edge_faces(e)]
        if not orphan_edges:
            return
        # delete_edges entfernt genau diese face-losen Edges und danach kantenlose Endpunkte -
        # das sind Vertices der Region (jede Edge der Region endet in ihr).
        mesh.delete_edges(orphan_edges)

    def _face_center_original(self) -> tuple[float, float, float]:
        positions = list(self._original_positions.values())
        n = len(positions)
        if n == 0:
            return (0.0, 0.0, 0.0)
        return (
            sum(p[0] for p in positions) / n,
            sum(p[1] for p in positions) / n,
            sum(p[2] for p in positions) / n,
        )
