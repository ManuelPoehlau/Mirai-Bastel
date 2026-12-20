"""The Face Mapping preview stage (AD-051 §2 item 5, E-5): a temporary H7 stage between the morph stage and the skin
stage that shows the head at `input + residual offset` - the retargeted expression in rest space, before the skin - and
never writes a scene mesh.

The chain is `morph -> face map preview -> skin -> SubD` (`surface_chain.SurfaceChain`): the stage's input is the morph
mix of the head (the `Jaw_Open` corrective the jaw drives, AD-051 §6.2) or the head's own mesh; the skin stage then poses
the stage's surface with the preview's temporary jaw value. So each of the three contributions is applied once: the
rigid jaw by the skin, Gollum's soft tissue by the morph stage, the performer's residual here.

The room sets the offsets (`show(object_id, vids, D)`: VertexIds and an (n, 3) array of rest-space offsets) or clears
them (`clear()`); the stage is wanted only while it has offsets for the edit object. The surface is a `SurfacePositions`
over the head's topology: its own layout over the base, or mirroring the mix's slots when the input is the mix (as the
skin stage mirrors it), so the skin stage can mirror this one in turn. Every sync rewrites all rows (input + offset;
a few thousand rows, one NumPy pass) and reports only the rows that changed (`_owner_write_slots`).
"""

from __future__ import annotations

from typing import Callable, Optional

import numpy as np

from .surface_positions import SurfacePositions


class FaceMapPreviewProvider:
    """H7 provider of the preview stage (module docstring)."""

    def __init__(self, scene_of: Callable) -> None:
        self._scene_of = scene_of
        self.object_id = None
        self._vids: tuple = ()
        self._D: Optional[np.ndarray] = None
        #: the shown surface (None = not shown)
        self.surface_mesh: Optional[SurfacePositions] = None
        self.surface_topology_changed = False
        self.wire_follows_surface = True
        self.entry_surfaces: dict = {}
        self.entry_moved: dict = {}
        self.entry_topology_changed: set = set()
        self._surface: Optional[SurfacePositions] = None
        self._input = None
        self._watch = None
        self._slots = None  # ascending slots of `_vids` in the surface
        self._order = None  # row order of `_vids` that gives the ascending slots
        self._dirty = False
        #: syncs that rebuilt the surface / patched it (tests)
        self.rebuilds = 0

    # -- the room's side ------------------------------------------------------------------------------------------

    def show(self, object_id, vids, D) -> None:
        """Show `input + D` for the head `object_id` (`vids` its VertexIds in the rows of `D`)."""
        D = np.array(D, dtype=np.float64).reshape(-1, 3)
        vids = tuple(vids)
        if len(vids) != len(D):
            raise ValueError("one offset row per vertex")
        if object_id != self.object_id or vids != self._vids:
            self._drop()
        self.object_id, self._vids, self._D = object_id, vids, D
        self._dirty = True

    def clear(self) -> None:
        if self._D is None and self.object_id is None:
            return
        self.object_id, self._vids, self._D = None, (), None
        self._drop()
        self._dirty = True

    @property
    def offsets(self) -> Optional[np.ndarray]:
        return self._D

    def wants_surface(self) -> bool:
        if self._D is None:
            return False
        scene = self._scene_of()
        return scene.edit_object_id == self.object_id and self.object_id in scene.objects

    # -- H7 ---------------------------------------------------------------------------------------------------------

    @property
    def dirty(self) -> bool:
        if self._dirty:
            return True
        watch = self._watch
        return watch is not None and not watch.peek().is_empty()

    @dirty.setter
    def dirty(self, value: bool) -> None:
        self._dirty = bool(value)

    def _drop(self) -> None:
        if self._watch is not None:
            self._watch.close()
        self._watch = self._surface = self._input = self._slots = self._order = None
        self.surface_mesh = None

    def reset(self) -> None:
        """A new scene: nothing shown."""
        self.object_id, self._vids, self._D = None, (), None
        self._drop()
        self._dirty = True

    def _input_rows(self, mesh) -> np.ndarray:
        """The input's positions in the rows of `_vids` (ascending-slot order)."""
        vids = [self._vids[i] for i in self._order]
        if isinstance(mesh, SurfacePositions):
            return mesh.P[mesh.table_slots(vids)]
        return np.array([mesh.vertex_position(v) for v in vids], dtype=np.float64).reshape(-1, 3)

    def sync(self, mesh, selection) -> set:
        self._dirty = False
        self.surface_topology_changed = False
        if not self.wants_surface():
            self._drop()
            return set()
        base = self._scene_of().objects[self.object_id].mesh
        rebuilt = False
        if self._surface is not None:
            change = self._watch.take()
            if (self._input is not mesh or self._surface.base is not base or change.edges or change.faces
                    or any(not base.is_valid_vertex(v) or v not in self._surface._index for v in change.vertices)):
                self._drop()  # a topology edit or another input: a new surface (the room re-snaps and re-shows)
        if self._surface is None:
            if any(not base.is_valid_vertex(v) for v in self._vids):
                return set()  # the offsets name vertices that went: wait for the room to show new ones
            layout = mesh if isinstance(mesh, SurfacePositions) and mesh.base is base else None
            surface = SurfacePositions(base, layout=layout)
            slots = surface.table_slots(list(self._vids))
            self._order = np.argsort(slots, kind="stable")
            self._slots = np.asarray(slots)[self._order]
            self._surface, self._input = surface, mesh
            self._watch = mesh.watch()
            rebuilt = True
            self.rebuilds += 1
        rows = self._input_rows(mesh) + self._D[self._order]
        surface = self._surface
        self.surface_mesh = surface
        if rebuilt:
            surface._owner_set_slots(self._slots, rows)
            return set()
        changed = surface._owner_write_slots(self._slots, rows)
        return surface._owner_moved(changed)

    def position_rows(self) -> Optional[np.ndarray]:
        """The shown positions in the rows of `vids` as given to `show` (None while not shown)."""
        if self.surface_mesh is None:
            return None
        out = np.empty((len(self._vids), 3))
        out[self._order] = self.surface_mesh.P[self._slots]
        return out
