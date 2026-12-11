"""Transform-Tools: gemeinsame Basis für RotateTool/ScaleTool.

Pfad (analog MoveTool, production):

    Command.Rotate / Command.Scale
        ↓
    RotateTool / ScaleTool  (dieses Paket)
        ↓
    RotateOperation / ScaleOperation (src/core, per ADR-001 promoviert)
        ↓
    Mesh / History

Verantwortlichkeiten (INPUT_COMMAND_TOOL_CONTRACT.md §2):

- Das Tool besitzt temporären Interaktionszustand (betroffene Vertex-IDs,
  feste Rotationsachse bzw. Scale-Achsenmaske, kumulierte Drag-Eingabe) und
  übersetzt Pointer-Deltas in semantische Transform-Schritte. Die
  persistente Domain-Mutation macht ausschließlich die Core-Operation —
  keine zweite Mutationslogik im Tool.
- Der Pivot (Selection Center = Zentroid, oder explizit über
  begin(vertex_ids=..., pivot=...)) wird von der Operation in begin() fix
  gesetzt und während der Interaktion nicht verschoben (V1_SPEC §4).

Produktions-Tools haben bewusst einen parameterlosen `__init__` (WP-04
Gate-4-Design): `scene`, `camera` und `vertex_ids` kommen über den
Interaktions-Kontext in `_on_begin(scene=..., camera=..., vertex_ids=...)`.
Konkrete Tools implementieren nur `_create_operation()` und ihre
Gesten-Interpretation (Update-Abbildung); die Snapshot-/Commit-/Cancel-
Maschinerie liegt hier.
"""

from __future__ import annotations

import math
from typing import Any

from core import Mesh, OperationContext, Selection, SelectionMode, VertexId
from core.operations.transform import SeamConstraintError

from ...mask import mask_symmetric_influence, mask_weights, unblocked
from ...soft_selection import compute_influence, primary_pivot, symmetric_influence
from ..tool import Tool, ToolStateError
from .selection_helpers import (
    _VertexSelectionView,
    resolve_symmetry,
    selection_normal,
    symmetric_default_pivot,
)

_WORLD_AXES = {
    # Einzelachsen.
    "x": (1.0, 0.0, 0.0),
    "y": (0.0, 1.0, 0.0),
    "z": (0.0, 0.0, 1.0),
    # Ebenen (AD-009): als Achsenmaske — beide Komponenten bleiben frei, die
    # jeweils dritte wird gesperrt. Für ScaleTool/MoveTool direkt als Maske
    # verwendbar (komponentenweise, da Weltachsen orthogonale Einheitsvektoren
    # sind). Für RotateTool NICHT direkt verwendbar — dort bedeutet "Ebene"
    # "Rotation um die Flächennormale", eine einzelne Richtung, keine Maske;
    # siehe die eigene Auflösung in rotate.py.
    "xy": (1.0, 1.0, 0.0),
    "yz": (0.0, 1.0, 1.0),
    "xz": (1.0, 0.0, 1.0),
}


def axis_component(axis: str) -> tuple[float, float, float]:
    """Liefert Weltachsenvektor für Achse ("x", "y", "z").

    Wirft ValueError für unbekannte Achsen. "normal" wird hier nicht
    verarbeitet — siehe _resolve_space() für Normal-Auflösung.
    """
    axis_lower = axis.lower()
    if axis_lower in _WORLD_AXES:
        result = _WORLD_AXES[axis_lower]
        # Nur Einzelachsen zurückgeben, keine Ebenen.
        if result.count(1.0) == 1:
            return result
    raise ValueError(f"axis_component(): unbekannte Achse '{axis}' (erwartet 'x', 'y', 'z')")


def plane_component(plane: str) -> tuple[float, float, float]:
    """Liefert Ebenenmaske für Ebene ("xy", "yz", "xz").

    Eine Ebenenmaske hat zwei 1.0-Komponenten (frei) und eine 0.0 (gesperrt).
    Wirft ValueError für unbekannte Ebenen.
    """
    plane_lower = plane.lower()
    if plane_lower in _WORLD_AXES:
        result = _WORLD_AXES[plane_lower]
        # Nur Ebenen zurückgeben, keine Einzelachsen.
        if result.count(1.0) == 2:
            return result
    raise ValueError(f"plane_component(): unbekannte Ebene '{plane}' (erwartet 'xy', 'yz', 'xz')")


# Plane-to-axis mapping für RotateTool: in Ebene XY rotieren = um Z-Achse rotieren.
_PLANE_ROTATION_AXES: dict[str, tuple[float, float, float]] = {
    "xy": (0.0, 0.0, 1.0),  # Rotation in der XY-Ebene → um Z
    "yz": (1.0, 0.0, 0.0),  # Rotation in der YZ-Ebene → um X
    "xz": (0.0, 1.0, 0.0),  # Rotation in der XZ-Ebene → um Y
}


# -- AD-021 M2-1 (E-8, L-5): Weltachsen-Constraints für ein platziertes Objekt -------------
#
# Die Tools rechnen in Mesh-Koordinaten (= Objektraum). Bekommen sie eine `ObjectSpaceCamera`
# (`mirai.object_space`), sind Deltas und Blickachsen schon Objektraum; nur die *Weltachsen*
# der Constraints X/Y/Z (AD-012 Default `world`) müssen noch herübergedreht werden. Eine
# `OrbitCamera` hat diese Methoden nicht: dann bleibt alles exakt wie bisher.


def object_axis(camera, axis: tuple[float, float, float]) -> tuple[float, float, float]:
    """Eine Weltachse als Objektraum-Achse (Rᵀ·a); ohne Objekt-Kamera unverändert."""
    convert = getattr(camera, "axis_to_object", None)
    return tuple(axis) if convert is None else convert(axis)  # type: ignore[return-value]


def world_masked_delta(camera, delta, mask) -> tuple[float, float, float]:
    """Achsen-/Ebenenmaske (AD-009) auf ein Delta, in **Welt** angewendet: Objektraum-Delta nach
    Welt, Maske, zurück. Ohne Objekt-Kamera die bisherige komponentenweise Maske."""
    to_world = getattr(camera, "delta_to_world", None)
    if to_world is None:
        return tuple(component * m for component, m in zip(delta, mask))  # type: ignore[return-value]
    world = to_world(delta)
    return camera.delta_to_object(tuple(component * m for component, m in zip(world, mask)))


def world_axes_basis(camera):
    """Die drei Weltachsen im Objektraum (orthonormal, AD-014-`basis`) oder None ohne Objekt-Kamera."""
    if getattr(camera, "axis_to_object", None) is None:
        return None
    return tuple(camera.axis_to_object(e) for e in ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)))


def _normalize(v: tuple[float, float, float]) -> tuple[float, float, float]:
    """Normalize a vector."""
    x, y, z = v
    length = (x * x + y * y + z * z) ** 0.5
    if length < 1e-12:
        return (0.0, 0.0, 0.0)
    return (x / length, y / length, z / length)


def _cross(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    """Cross product a × b."""
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _face_tangent_basis(
    mesh: Mesh, selection: Selection, derived_geometry
) -> tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]:
    """Derive orthonormal basis (normal, tangent_x, tangent_y) for single-face selection.

    Requires:
    - selection.mode == SelectionMode.FACE
    - exactly one face in selection.faces

    Tangent basis is right-handed:
    - tangent_x: normalized direction of first edge of the face (winding-order-deterministic)
    - tangent_y: normal × tangent_x
    - normal: face normal (from selection_normal)

    Returns (normal, tangent_x, tangent_y) — all unit vectors, orthonormal.
    Raises ValueError if selection is not a single face or if normal is degenerate.
    """
    if selection.mode != SelectionMode.FACE:
        raise ValueError(
            f"_face_tangent_basis() requires FACE mode, got {selection.mode}."
        )
    if len(selection.faces) != 1:
        raise ValueError(
            f"_face_tangent_basis() requires exactly one face, got {len(selection.faces)}."
        )

    # Get the face
    face_id = list(selection.faces)[0]
    face_verts = mesh.face_vertices(face_id)
    if len(face_verts) < 2:
        raise ValueError(f"Face {face_id} has fewer than 2 vertices (degenerate).")

    # Get the normal
    normal = selection_normal(derived_geometry, mesh, selection, SelectionMode.FACE)
    normal_length = (normal[0] ** 2 + normal[1] ** 2 + normal[2] ** 2) ** 0.5
    if normal_length < 1e-12:
        raise ValueError(
            "Normal for single face is zero (degenerate). Cannot derive tangent basis."
        )

    # Get the first edge (from first vertex to second vertex)
    v0 = mesh.vertex_position(face_verts[0])
    v1 = mesh.vertex_position(face_verts[1])
    edge = (v1[0] - v0[0], v1[1] - v0[1], v1[2] - v0[2])
    tangent_x = _normalize(edge)

    if (tangent_x[0] ** 2 + tangent_x[1] ** 2 + tangent_x[2] ** 2) < 1e-12:
        raise ValueError(
            f"First edge of face {face_id} is degenerate (zero length)."
        )

    # Compute tangent_y = normal × tangent_x (right-handed)
    tangent_y = _cross(normal, tangent_x)
    tangent_y = _normalize(tangent_y)

    return (normal, tangent_x, tangent_y)


def _project_out(v: tuple[float, float, float], n: tuple[float, float, float]) -> tuple[float, float, float]:
    d = v[0] * n[0] + v[1] * n[1] + v[2] * n[2]
    return (v[0] - d * n[0], v[1] - d * n[1], v[2] - d * n[2])


#: Object-space up of the Normal frame's reference X (Mirai is Y-up: camera `world_up`).
_UP = (0.0, 1.0, 0.0)


def _selection_tangent_basis(
    mesh: Mesh, selection: Selection, derived_geometry
) -> tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]:
    """Orthonormal (normal, tangent_x, tangent_y) of any component selection (Manu 2026-12-11: local X/Y/Z for
    several faces / edges / vertices, as in 3ds Max).

    One face: `_face_tangent_basis` (unchanged). Otherwise Z = the averaged `selection_normal`, and X:
    - the reference, Blender's up-vector rule (`createSpaceNormal`, transform_orientations.cc; Mirai is Y-up):
      X = up × Z, horizontal — as if looking at the surface head-on: X right, Y up, Z towards you. It turns
      continuously with the normal (the earlier "least aligned object axis" jumped at 45°, Manu 2026-12-11).
      Z (anti)parallel to up (a top / bottom cap): X = object X;
    - edges: their dominant direction in that plane (length-weighted 2D structure tensor, sign towards the
      reference X, else the reference Y), so one edge, an edge ring or a long loop gives X along the edges; when
      no direction dominates (the four edges around a quad) the reference stays.
    Y = Z × X. Raises ValueError when the normals cancel out or the selection is not a component selection.
    """
    if selection.mode == SelectionMode.FACE and len(selection.faces) == 1:
        return _face_tangent_basis(mesh, selection, derived_geometry)
    if selection.mode not in (SelectionMode.FACE, SelectionMode.EDGE, SelectionMode.VERTEX):
        raise ValueError(f"_selection_tangent_basis() needs a component selection, got {selection.mode}.")
    normal = selection_normal(derived_geometry, mesh, selection, selection.mode)
    if normal[0] ** 2 + normal[1] ** 2 + normal[2] ** 2 < 1e-12:
        raise ValueError("Normal of the selection is zero (normals cancel out). Cannot derive a tangent basis.")

    u = _cross(_UP, normal)
    if u[0] ** 2 + u[1] ** 2 + u[2] ** 2 < 1e-12:
        u = _project_out((1.0, 0.0, 0.0), normal)
    u = _normalize(u)
    tangent_x = u
    if selection.mode == SelectionMode.EDGE and selection.edges:
        v = _cross(normal, u)
        a = b = c = 0.0
        for eid in selection.edges:
            ea, eb = mesh.edge_vertices(eid)
            pa, pb = mesh.vertex_position(ea), mesh.vertex_position(eb)
            d = (pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2])
            du = d[0] * u[0] + d[1] * u[1] + d[2] * u[2]
            dv = d[0] * v[0] + d[1] * v[1] + d[2] * v[2]
            a, b, c = a + du * du, b + du * dv, c + dv * dv
        spread = ((a - c) ** 2 + 4.0 * b * b) ** 0.5
        if a + c > 1e-12 and spread > 0.1 * (a + c):
            theta = 0.5 * math.atan2(2.0 * b, a - c)
            cu, cv = math.cos(theta), math.sin(theta)
            if cu < -1e-9 or (abs(cu) <= 1e-9 and cv < 0.0):  # towards the reference X, else its Y
                cu, cv = -cu, -cv
            tangent_x = _normalize((cu * u[0] + cv * v[0], cu * u[1] + cv * v[1], cu * u[2] + cv * v[2]))
    tangent_y = _normalize(_cross(normal, tangent_x))
    return (normal, tangent_x, tangent_y)


def _resolve_space(
    space: str | None,
    derived_geometry=None,
    mesh: Mesh | None = None,
    selection: Selection | None = None,
    axis: str | None = None,
    for_rotation: bool = False,
) -> tuple[float, float, float]:
    """Auflösen von Raum-Parametern mit optionalem Achsen-Modifier (WP-03C).

    Flache Strings (backward compat):
        "x", "y", "z", "xy", "yz", "xz", "normal" → wie bisher

    Orthogonale (space, axis)-Parameter (WP-03C):
        space="world", axis="x"/...   → Weltachse
        space="normal", axis=None/"z" → Single-direction normal (existing)
        space="normal", axis="x"/"y"  → Tangent basis (`_selection_tangent_basis`)

    Backward compat: flache Strings werden automatisch zu (space, axis) übersetzt.
    """
    if space is None:
        raise ValueError("_resolve_space(): space=None wird vom Aufrufer explizit behandelt.")

    key = space.lower()

    # Backward compat: translate flat strings to (space, axis) form
    # "x"/"y"/"z" → space="world", axis="x"/"y"/"z"
    # "xy"/"yz"/"xz" → space="world", axis="xy"/"yz"/"xz"
    # "normal" → space="normal", axis="z" (default)
    if axis is None:
        if key in ("x", "y", "z", "xy", "yz", "xz"):
            space = "world"
            axis = key
        elif key == "normal":
            axis = "z"  # default: single-direction normal
        else:
            # Unknown string, let it fail below
            space = key
            axis = None

    # Now process (space, axis) form
    space_lower = space.lower()
    axis_lower = axis.lower() if axis else None

    # World space
    if space_lower == "world":
        if axis_lower in ("x", "y", "z"):
            return axis_component(axis_lower)
        elif axis_lower in ("xy", "yz", "xz"):
            if for_rotation:
                return _PLANE_ROTATION_AXES[axis_lower]
            else:
                return plane_component(axis_lower)
        else:
            raise ValueError(
                f"_resolve_space(space='world', axis='{axis}'): "
                f"axis muss 'x'/'y'/'z' oder 'xy'/'yz'/'xz' sein."
            )

    # Normal space
    if space_lower == "normal":
        if derived_geometry is None or mesh is None or selection is None:
            raise ValueError(
                "space='normal' erfordert derived_geometry, mesh und selection."
            )

        # Single-direction normal (axis="z" or None)
        if axis_lower in (None, "z"):
            mode = selection.mode
            if mode is None:
                raise ValueError("Selection hat keinen aktiven Mode für Normal-Berechnung.")
            result = selection_normal(derived_geometry, mesh, selection, mode)
            length = (result[0] ** 2 + result[1] ** 2 + result[2] ** 2) ** 0.5
            if length < 1e-12:
                raise ValueError(
                    "Normal aus Selection ist Null. Kann nicht "
                    "um Null-Achse rotieren/verschieben/skalieren."
                )
            return result

        # Tangent basis (axis="x" or "y")
        if axis_lower in ("x", "y"):
            normal, tangent_x, tangent_y = _selection_tangent_basis(mesh, selection, derived_geometry)
            return tangent_x if axis_lower == "x" else tangent_y

        # Normal-space plane constraints (WP-03D) — axis="xy"/"yz"/"xz"
        # for_rotation=True:  return the axis to rotate around (perpendicular to the plane)
        # for_rotation=False: return the vector to exclude (subtract from delta)
        # Mapping: "xy" excludes normal, "yz" excludes tangent_x, "xz" excludes tangent_y.
        # Both rotation and exclusion use the same perpendicular vector; the caller's
        # _on_update decides how to apply it.
        if axis_lower in ("xy", "yz", "xz"):
            normal, tangent_x, tangent_y = _selection_tangent_basis(mesh, selection, derived_geometry)
            if axis_lower == "xy":
                return normal
            elif axis_lower == "yz":
                return tangent_x
            else:  # "xz"
                return tangent_y

        raise ValueError(
            f"_resolve_space(space='normal', axis='{axis}'): "
            f"axis muss None/'z' (single-normal), 'x'/'y' (tangent) oder 'xy'/'yz'/'xz' (Ebene) sein."
        )

    raise ValueError(
        f"_resolve_space(): unbekannter space='{space}' "
        f"(erlaubt: 'world', 'normal' mit axis='x'/'y'/'z')."
    )


class TransformTool(Tool):
    """Gemeinsame Basis der interaktiven Rotate-/Scale-/Move-Tools.

    Lifecycle-Zustellung (ToolManager, unverändert):

        activate()  → Tool bereit (keine Interaktion)
        begin(scene=..., camera=..., vertex_ids=..., [space=...], [pivot=...],
              [derived_geometry=...], [soft=SoftSettings]) →
                    Operation.begin() mit fixem Pivot
        update(dx, dy, width, height)* → Operation.update(Schritt)
        commit()    → Operation.commit()  (genau eine History-Grenze)
        cancel()    → Operation.cancel()  (exakter Vorzustand, keine History)
        deactivate()→ Rückkehr nach IDLE, ohne die History zu berühren

    Space-Parameter-Kontrakt (AD-012):
    ------------------------------------
    Alle drei Transform-Tools (Rotate, Move, Scale) akzeptieren einen optionalen
    `space`-Parameter in begin(), der die Transformations-Richtung oder -Einschränkung
    definiert:

    space=None
        → unkonstraniert (Bildebenen-basiert für Move, Kamera-Achse für Rotate,
          uniform für Scale — Vorgabe-Verhalten).
    space="x" | "y" | "z"
        → Einzelachsen-Weltraum-Constraint (Weltachse durch den Pivot).
        Rotate: dreht um diese Achse.
        Move: bewegt nur entlang dieser Achse.
        Scale: skaliert nur entlang dieser Achse.
    space="xy" | "yz" | "xz"
        → Ebenen-Constraint (zwei Achsen frei, eine gesperrt).
        Rotate: dreht um die Senkrechte (xy → z, yz → x, xz → y).
        Move/Scale: arbeitet in dieser Ebene.
    space="normal"
        → Normale der aktuellen Selection (erfordert derived_geometry, mesh, selection).
        Rotate: dreht um die Normal-Richtung.
        Move: bewegt entlang der Normale.
        Scale: skaliert entlang der Normale.
    """

    def __init__(self) -> None:
        super().__init__()
        self._scene = None
        self._camera = None
        self._operation = None
        self._vertex_ids: set[VertexId] = set()
        # The seeds of a running Soft gesture (None without Soft): what `reweight()` re-begins from.
        self._soft_seeds: frozenset[VertexId] | None = None

    # -- Beobachtbarkeit für Tests/Integration -------------------------------

    @property
    def operation(self):
        return self._operation

    @property
    def vertex_ids(self) -> set[VertexId]:
        """Von dieser Interaktion betroffene Vertex-IDs (Live-Daten)."""
        return set(self._vertex_ids)

    @property
    def is_soft_gesture(self) -> bool:
        """A begun Soft gesture is running: `reweight()` applies."""
        return self.is_interacting and self._soft_seeds is not None

    @property
    def soft_seeds(self) -> frozenset[VertexId]:
        """The seeds of the running Soft gesture (empty without one)."""
        return self._soft_seeds or frozenset()

    def reweight(self, soft) -> set[VertexId]:
        """Live Soft radius / Loop-Ring balance (AD-020 "Live radius", "Loop / Ring flow", `PROVISIONAL`): the running
        gesture continues with the influence of `soft` (the caller keeps metric/curve of the gesture and changes
        only the radius or the flow balance).

        The Core op fixes its weights at `begin()` and steps incrementally, so it is not reweighted in place:
        it is cancelled (exact start geometry, no History), a new op begins on that start geometry with the
        same seeds and the same pivot - the influence is computed by the same `begin()` path as the first
        one - and the gesture's accumulated intent is replayed as one step (`_replay`). Each call starts from
        the start geometry, so radius steps never accumulate. Returns the vertices whose position may have
        changed (old ∪ new influenced set)."""
        if not self.is_soft_gesture:
            raise ToolStateError("reweight() needs a running Soft gesture.")
        touched = set(self._vertex_ids)
        pivot = self._operation.pivot
        self._operation.cancel()
        self._operation = None
        self._begin_soft(self._scene, set(self._soft_seeds), soft, pivot, {"pivot": pivot})
        self._replay()
        return touched | self._vertex_ids

    # -- Hooks ------------------------------------------------------------------

    def _on_begin(
        self, scene=None, camera=None, vertex_ids=None, **params: Any
    ) -> None:
        self._mask = params.get("mask") or {}  # Mask Geometry: `mirai.mask`; fixed for the gesture
        selected = unblocked(vertex_ids or (), self._mask)
        if not selected:
            raise ValueError("TransformTool.begin() benötigt mindestens einen Vertex.")
        self._scene = scene
        self._camera = camera
        # Symmetrie (AD-SYM-02 §2.4, wie MoveTool): Partner werden mitbetroffen;
        # ohne explizites `pivot` ist der Pivot der Zentroid der eigenen Auswahl, pro
        # Seite (Artist-Verdikt 2026-10-03, `symmetric_default_pivot`; Rückfall auf
        # Auswahl ∪ Partner bei einem Seam-Vertex). Ein gegebener Pivot gilt
        # unverändert - die Operation spiegelt ihn für die Partner.
        pivot = params.get("pivot")
        op_params: dict[str, Any] = {"pivot": pivot}
        soft = params.get("soft")
        self._soft_seeds = None
        if soft is not None:
            self._begin_soft(scene, selected, soft, pivot, op_params)
            self._soft_seeds = frozenset(selected)
            return
        vertex_ids, symmetry = resolve_symmetry(scene.mesh, selected)
        if symmetry is not None:
            if pivot is None:
                op_params["pivot"] = symmetric_default_pivot(
                    scene.mesh, selected, vertex_ids, symmetry
                )
            op_params["symmetry"] = symmetry
        self._begin_operation(scene, vertex_ids, op_params)

    def _begin_soft(self, scene, selected, soft, pivot, op_params) -> None:
        if scene.mesh.symmetry_definition is not None:
            self._begin_symmetric_soft(scene, selected, soft, pivot, op_params)
            return
        # Soft Selection (WP-SOFT-01 S2a, AD-020 §4.1, `PROVISIONAL`): the influence
        # is computed here from the seeds, the pivot is the centroid of the seeds
        # (never of the influenced set), the affected set is the influenced set.
        influence = compute_influence(
            scene.mesh, selected, soft.world_radius, metric=soft.metric, curve=soft.curve,
            curve_power=soft.curve_power, flow_ratio=soft.flow_ratio,
        )
        influence = mask_weights(influence, selected, self._mask)
        if not influence:
            raise ValueError("TransformTool.begin() benötigt mindestens einen gültigen Vertex.")
        op_params["influence"] = influence
        if pivot is None:
            pivot = primary_pivot(scene.mesh, selected)
        op_params["pivot"] = pivot
        self._begin_operation(scene, set(influence), op_params)

    def _begin_symmetric_soft(self, scene, selected, soft, pivot, op_params) -> None:
        """Symmetric Soft (AD-SYM-04 SS2, `PROVISIONAL`): weights and categories from
        `symmetric_influence` (refuses with `SoftSymmetryRefusal` before anything moves).

        D-3 (AD-SYM-05 §8, review R-10): the pivot is the plain symmetric R/S default — the
        centroid of the own selection, mirrored for the partners (KEEP 2026-10-03); only a
        *selected* seam vertex triggers the fallback, and its set is seeds ∪ partners, never the
        influenced set (else the fallback pivot would move with the radius). Falloff seam
        vertices slide in the plane (P-a) and take no part in either seam check."""
        field = symmetric_influence(
            scene.mesh, selected, soft.world_radius, metric=soft.metric, curve=soft.curve,
            curve_power=soft.curve_power, flow_ratio=soft.flow_ratio,
        )
        field = mask_symmetric_influence(field, self._mask)
        if not field.weights:
            raise ValueError("TransformTool.begin() benötigt mindestens einen gültigen Vertex.")
        symmetry = field.symmetry_params(scene.mesh)
        if pivot is None:
            pivot = symmetric_default_pivot(
                scene.mesh, set(field.seeds), set(field.seeds | field.partners), symmetry
            )
        op_params["pivot"] = pivot
        op_params["influence"] = field.weights
        op_params["symmetry"] = symmetry
        self._begin_operation(scene, set(field.weights), op_params)

    def _begin_operation(self, scene, vertex_ids: set[VertexId], op_params: dict[str, Any]) -> None:
        self._vertex_ids = vertex_ids
        context = OperationContext(
            target=scene.mesh,
            selection=_VertexSelectionView(vertex_ids),
            history=scene.history,
            params=op_params,
        )
        operation = self._create_operation(context)
        operation.begin()  # wirft SeamConstraintError bei Seam-Pivot abseits der Ebene
        self._operation = operation

    def _restart_operation(self) -> None:
        """Cancel the op (exact start geometry, no History) and begin a new one on the same vertices with the
        same params (weights, symmetry, pivot) - for a caller that then applies its whole intent as one step
        (`_replay`). Cheaper than `reweight`: nothing is recomputed."""
        params = dict(self._operation.context.params)
        self._operation.cancel()
        self._operation = None
        self._begin_operation(self._scene, self._vertex_ids, params)

    def _refuse_if_seam_unsafe(self, keeps_plane) -> None:
        """INV-8: Seam-Vertices dürfen die Ebene nie verlassen - sichtbar ablehnen
        (SeamConstraintError, vor der ersten Bewegung), nie still driften.
        `keeps_plane(normal)` beantwortet, ob die gewählte Geste die Ebene erhält."""
        symmetry = self._operation.context.params.get("symmetry")
        if symmetry is None or not symmetry["seam_vertex_ids"]:
            return
        if not keeps_plane(symmetry["plane_normal"]):
            self._operation.cancel()  # exakter Vorzustand, keine History
            self._operation = None
            raise SeamConstraintError(self._seam_refusal_message)

    _seam_refusal_message = "Seam-Vertex würde die Symmetrieebene verlassen"

    def _on_commit(self) -> Any:
        command = self._operation.commit()
        self._operation = None
        self._soft_seeds = None
        return command

    def _on_cancel(self) -> None:
        self._operation.cancel()
        self._operation = None
        self._soft_seeds = None

    def _on_deactivate(self) -> None:
        self._scene = None
        self._camera = None

    # -- Von konkreten Tools zu implementieren ------------------------------------

    def _create_operation(self, context: OperationContext):
        """Erzeugt die konkrete Core-Operation für diese Interaktion."""
        raise NotImplementedError

    def _replay(self) -> None:
        """Apply the gesture's accumulated intent to the freshly begun op as one step (`reweight`)."""
        raise NotImplementedError