"""Knife session tool — a virtual path of explicit points, resolved at commit (AD-017 §1.7).

Moved (not copied) from `playground/topology_tools/knife.py` in WP-06 Slice B7
(session engine PROMOTED, AD-017 DECIDED). Production (`mirai.application`)
and the Playground (`playground/window.py`, `knife` family) share this one
implementation.

WP-KNIFE-01 S2 (M1, AD-017 addendum 2026-10-01 "One Knife S2", KEEP 2026-10-01):
the session does not cut at every click. It keeps an ordered path of points,
each with an explicit point id `pid`, and the mesh is untouched until commit,
where the Knife's resolver (`knife_resolve.resolve_cross_face`, WP-KNIFE-01 S1)
cuts it and `check_commit` guards History.

WP-KNIFE-01 S3 (PROVISIONAL until Manu's verdict): everything the Knife Face
Lab's Q5 (KEEP 2026-09-30) does *inside one face* — face-interior points (notch,
bent cuts, closed shapes, loops at a point, the last click joined to the nearest
corner at commit), closing a shape by clicking its start, connecting to an
earlier point. The click-time rules are Q5's `plan()` without the planner: a
segment that no face of its two points holds stays refused (cross-face, slice
S4). Where the S2 rules had already decided a vertex/edge-only case differently
from Q5, S2 is kept (decision.md "One Knife S3", open points S3-a/b).

WP-KNIFE-01 S4 (PROVISIONAL until Manu's verdict): a segment whose two points share no
face holding the straight line is planned across faces by the Lab's Q5 planner
(`knife_planner`, moved to `src`) with the camera of the click (`set_view`; without
a view it stays refused): the visible crossings are stored in the path as points
(`crossing=True`), a stretch between them that no face holds is a gap break, so
only the visible part is cut. A click outside the mesh is a point in space (Manu,
2026-10-02, Blender): `{"kind": "space", "position"}`, stored world-space; the
segment from or to it cuts what it crosses, the stretch touching it is a `"space"`
break, and the resolver never sees the space record itself.

Modal tool. Headless-testable (no window code).

Path records (`knife_resolve`'s format): `{"kind": "vertex", "vertex_id"}`,
`{"kind": "edge", "edge_id", "t"}` (t along the edge as it was clicked),
`{"kind": "face", "face_id", "position"}` (an interior click), each with its
`pid`; `{"kind": "break", "reason": "edge"}` before a skipped point;
`{"kind": "break", "reason": "closed", "cyclic": bool}` where a chain was closed
— followed by the closing point again (the *seed*: the next chain starts there);
`{"kind": "break", "reason": "lift"}` where the pen was lifted (WP-KNIFE-01 UX2) —
a chain end without a seed: the next click starts a new chain. WP-KNIFE-01 S4:
planner crossings (`"crossing": True`, a vertex or edge record with the click's
`pid`), `{"kind": "space", "position"}` (a point in space) and the breaks
`{"kind": "break", "reason": "gap"}` (a stretch no face holds: a hole, the border,
a hidden part) and `{"kind": "break", "reason": "space"}` (the stretch from or to a
point in space).

Rules (parity rows P01–P15 / S1–S5, `tests/test_knife_parity.py`; the Q5
differential spec, `experiments/knife_oracle/tests/test_knife_q5_differential.py`):
- The first click places the start point (an interior point too). Every further
  click must share a face with the last point; the segment between them is
  - a **cut** when it lies inside a shared face — for two boundary points the
    F2 chord check (`chord_validity`: inside the face, not along its boundary,
    not out of a concave face), with an interior point Q5's `segment_in_face`;
  - a **skip** when it runs along an existing edge — the neighbour vertex, the
    end of the clicked edge, a second point on the same edge, a straight run of
    boundary edges, or (two boundary points) the session's own earlier cut
    retraced (AQ1, S2-b): accepted, nothing cut, the chain continues from the
    new point, a `{"kind": "break", "reason": "edge"}` record before it;
  - otherwise (no shared face, or no shared face holds the straight line, or an
    end in space — S4): planned across faces with the view's camera — the
    visible crossings in between become points, every stretch between two
    consecutive ones is a cut, a skip or a gap; refused without a view.
- An interior click needs `EDGE_MARGIN_PX` clearance from its face's edges.
- A click on the **start** of the current chain (an own point, or the vertex)
  after at least 3 clicked points of that chain (crossings do not count) **closes** it — it does not commit; the
  path gets a "closed" break and the start again, so the next click continues
  from the closing point. Fewer than 3 points: refused when an interior point is
  involved (Q5), the S2 rule otherwise (S3-a).
- A click on an earlier **boundary** point (own edge point, a vertex on the
  path) connects to that very record and continues from it; an earlier
  **interior** point is refused (not supported yet). The same point twice in a
  row is refused. Crossings and points in space are no earlier points (S4b).
- A chain that starts in space cannot be closed (S4c); `finish_chain()` lifts.
- Pen lift (`lift()`, WP-KNIFE-01 UX2, Artist 2026-10-02): ends the current chain
  without committing; the next click is a start (a fresh point, or an earlier own
  boundary point — the new chain branches off that very record). Right after a
  close the lift takes the seed's place. Nothing to lift (empty, already lifted):
  refused. `finish_chain()` (the double-click's second click) closes the chain
  like a click on its start when it can (>= 3 points) and lifts in any case.
- In-session Undo removes the last click's (or lift's) records, Redo puts them
  back; a new click clears the Redo branch (AD-017 DECIDED 2026-09-22).
- Cancel / Esc: the path is dropped; mesh and History were never touched.
- Commit: resolve, check (`check_commit`: a broken result is taken back as a
  whole), push exactly one `MeshDeltaCommand` ("Knife") if the mesh changed,
  select the cut edges in Edge mode. Nothing changed → no command.
- Under a symmetry definition (AD-SYM-03 §10, slice 6b) the caller hands `begin` a **commit coordinator**
  (`symmetric_commit`, `mirai.symmetric_knife.coordinate_knife`): commit then calls it with the full
  session path, points in space included, instead of resolving itself. It resolves the clipped path once,
  replays the cut mirrored and returns the `KnifeResolution`; `check_commit`, the one `MeshDeltaCommand`
  and the residue follow as above. A refusal (an exception with a true `commit_refusal`) takes the commit
  back: the mesh is the session start, no history, `last_problem` holds the status text. This module
  imports nothing from symmetry; without a coordinator nothing changes.
- With a coordinator the caller also hands `begin` a **session view** (`symmetric_view`,
  `mirai.symmetric_knife.SymmetricKnifeView`, slice 6c): `plan()` asks it whether the path with the click
  added would be refused by the commit's front part (a cut across the plane inside a face, a lost seed, a
  target or a cut face without a mirror partner, a cut on or across the plane or on the other side) and
  then refuses the click with the view's status text (`KnifePlan.refused`), so a refused target never
  enters the path and `accepts()`, `click()` and the hover share one answer (F3 = A). The tool keeps the
  face each cut stretch lies in (`_stretch_faces`, found by the click-time `_link`) for that question.
  Without a view nothing changes.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field

from core.operations.topology import MeshDeltaCommand
from core.selection import SelectionMode
from ..interaction.tool import Tool
from ..regions import inherit_into
from ..viewport.picking import face_point_origin
from .chord_validity import chord_valid_in_polygon
from .face_geometry import GEO_EPS, segment_in_face
from .knife_pick import EDGE_MARGIN_PX
from .knife_planner import View, plan_crossings
from .knife_preview import target_position
from .knife_resolve import (
    KnifeResolution, SessionStart, check_commit, is_break, is_chain_end, resolve_cross_face,
)

# A chain is closed by a click on its start after at least this many points (Q5's MIN_CLOSE_POINTS).
MIN_CLOSE_POINTS = 3

CROSS_FACE = "no shared face holds the cut (cross-face: no camera view)"
TOO_CLOSE = "too close to an edge"
CLOSE_NEEDS = f"closing needs at least {MIN_CLOSE_POINTS} points"
EARLIER_INTERIOR = "connecting to an earlier interior point is not supported yet"
SAME_POINT = "already the last point"
LIFTED = "pen lifted"
NOTHING_TO_LIFT = "nothing to lift"
SPACE_START = "the chain starts in space"


def _is_lift(p: dict) -> bool:
    return p["kind"] == "break" and p.get("reason") == "lift"


def _faces_of(mesh, p: dict) -> set:
    if p["kind"] == "space":
        return set()
    if p["kind"] == "face":
        return {p["face_id"]}
    if p["kind"] == "edge":
        return set(mesh.edge_faces(p["edge_id"]))
    return {f for e in mesh.vertex_edges(p["vertex_id"]) for f in mesh.edge_faces(e)}


@dataclass
class KnifePlan:
    """What a click on a target would do — `accepts()`, `click()` and the status line share it."""

    ok: bool
    reason: str = ""                                   # why refused, or what the click does
    entries: list = field(default_factory=list)        # records the click appends
    start: bool = False                                # the first point of the session
    skip: bool = False                                 # along an existing edge: nothing to cut
    closing: bool = False                              # closes the current chain (no commit)
    cyclic: bool = False                               # ... as one loop (no skipped stretch in it)
    earlier: bool = False                              # connects to an earlier point
    lift: bool = False                                 # ends the chain (pen lift, UX2)
    replaces: int = 0                                  # trailing path records the step takes away
    # WP-KNIFE-01 S4 — what the planner found for this segment (empty for a segment inside one face):
    crossings: list = field(default_factory=list)      # positions of the planned crossings (preview dots)
    lines: list = field(default_factory=list)          # (pos_a, pos_b, "cut" | "skip") along the segment
    skipped: list = field(default_factory=list)        # reason per stretch not cut: "edge" / "gap" / "space"
    hidden: int = 0                                    # crossings hidden behind the surface: not cut
    method: str = ""                                   # "walk" / "plane" / "none"; "" without the planner
    # AD-SYM-03 slice 6c — the symmetric session view's click-time refusal (F3 = A); `reason` is its status text:
    refused: bool = False
    stretches: list = field(default_factory=list)      # (record, record, face) per cut stretch the click adds


class KnifeTool(Tool):
    """Knife modal tool.

    Usage lifecycle:
      knife = KnifeTool()
      knife.activate()
      knife.begin(mesh=..., scene=..., selection=...)
      # during session (the mesh is not changed):
      knife.plan(target)    # what a click would do (KnifePlan), no change
      knife.accepts(target) # would click(target) be accepted?
      knife.hover(target)   # preview info
      knife.click(target)   # add a point to the path
      knife.lift()          # pen lift: end the chain, the next click starts a new one
      knife.finish_chain()  # close the chain if it can, and lift (the double-click)
      knife.undo_step()     # remove the most recent click
      knife.redo_step()     # put the most recently undone click back
      # end session:
      knife.commit()        # resolve the path, push one history entry, residue
      # or:
      knife.cancel()        # drop the path, no history

    Targets: {"kind": "vertex", "vertex_id"}, {"kind": "edge", "edge_id", "t"},
    {"kind": "face", "face_id", "position", "distance_px"} (a `knife_pick` face hit),
    {"kind": "point", "pid"} (one of the session's own clicked points),
    {"kind": "space", "position"} (a point in empty space, `knife_pick.space_point`, S4);
    anything else ({"kind": "outside"}) is refused.

    `set_view(camera, width, height, cache=..., occlusion=...)` gives the camera the next
    hover / click plans a segment across faces with (S4; `Application` sets the live one
    before each); without a view such a segment is refused.
    """

    def _on_activate(self) -> None:
        self._mesh = None
        self._geom = None
        self._scene = None
        self._selection = None
        self._session_before = None
        self._path: list[dict] = []
        # Per accepted click / lift: (records added, records it took away — a lift's replaced seed).
        self._steps: list[tuple[int, list[dict]]] = []
        self._redo: list[tuple[list[dict], list[dict]]] = []   # undone steps, most recent last
        self._pids = itertools.count()
        self._path_edges: list = []
        self._view: View | None = None
        self.last_plan: KnifePlan | None = None
        self.last_resolution: KnifeResolution | None = None
        self.last_problem: str | None = None
        self._symmetric_commit = None
        self._derive = None  # the host follow-up at commit (`_on_begin`)
        self._symmetric_view = None
        self._stretch_faces: dict = {}

    def set_geometry(self, mesh) -> None:
        """MODELING_ON_DEFORMED_SURFACES §15: the mesh whose *positions* the session aims on - the drawn morph mix
        (same IDs and topology as the edit mesh) or None / the edit mesh itself (the rest shape). Every click-time rule
        (margins, chords, the planner, the preview) reads it; the commit cuts the edit mesh, a face point at its rest
        position Σ oⱼ·bⱼ from its origin (on the mix it is the aimed point, Σ oⱼ·pⱼ). Records fixed by earlier clicks
        keep their meaning: an edge `t` and an origin mean the same on both."""
        self._geom = self._mesh if mesh is None else mesh

    def set_view(self, camera, width: int = 1, height: int = 1, *, cache=None, occlusion: bool = True) -> None:
        """The camera the next plans across faces use (S4); `camera=None` = no view. Crossings are fixed
        by the click that stores them — a later view never changes what the path holds."""
        self._view = None if camera is None else View(camera, width, height, cache, occlusion)

    def _on_begin(self, mesh=None, scene=None, selection=None, symmetric_commit=None, symmetric_view=None,
                  derive=None, **_) -> None:
        """`symmetric_commit`: the optional commit coordinator `(mesh, session path, session_before) ->
        KnifeResolution` (AD-SYM-03 §10); `symmetric_view`: the optional click-time view of the same
        symmetry (`.refusal(path, cut_faces)`, slice 6c); `None` = the Knife as it always was. `derive(mesh, change)`:
        the host's view-state follow-up of the cut, run with the region inheritance inside the commit's recording
        (hidden faces stay hidden, `Application._hidden_inherit`)."""
        self._derive = derive
        self._mesh = mesh
        self._geom = mesh
        self._symmetric_commit = symmetric_commit
        self._symmetric_view = symmetric_view
        self._stretch_faces = {}
        self._scene = scene
        self._selection = selection
        # The mesh does not change before the commit (virtual path), so the session start is
        # recorded when the commit begins (`SessionStart`, change journal) - no snapshot at `C`.
        self._session_before = None
        self._path = []
        self._steps = []
        self._redo = []
        self._pids = itertools.count()
        self._path_edges = []
        self.last_plan = None
        self.last_resolution = None
        self.last_problem = None
        print("[KNIFE] session begin (virtual path, mesh unchanged until commit)")

    # -- session state (read-only) ---------------------------------------------------------

    @property
    def path(self) -> list[dict]:
        """The path records in click order, breaks included (copy; the records are shared and
        never changed after the click that adds them) — `knife_resolve`'s record format."""
        return list(self._path)

    @property
    def points(self) -> list[dict]:
        """The placed points in path order; a point clicked again (or a chain's seed) appears again.
        Planner crossings and points in space are records too (S4)."""
        return [p for p in self._path if not is_break(p)]

    @property
    def snap_points(self) -> list[dict]:
        """The session's own clicked mesh points — the own-point snap's candidates: no planner crossing,
        no point in space (Q5: crossings are no snap targets; S4b)."""
        return [p for p in self.points if not p.get("crossing") and p["kind"] != "space"]

    def _chain_start(self) -> int:
        for i in range(len(self._path) - 1, -1, -1):
            if is_chain_end(self._path[i]):
                return i + 1
        return 0

    @property
    def chain_points(self) -> list[dict]:
        """The points of the current (open) chain — after a close, it starts with the closing point."""
        return [p for p in self._path[self._chain_start():] if not is_break(p)]

    @property
    def last_point(self) -> dict | None:
        """The point the next segment starts from; None before the first click and after a lift."""
        if self._path and _is_lift(self._path[-1]):
            return None
        return next((p for p in reversed(self._path) if not is_break(p)), None)

    @property
    def cut_segments(self) -> list[tuple[dict, dict]]:
        """Point pairs that commit will cut: consecutive points of each chain (not across a skip
        break), plus the closing segment of a chain closed as one loop."""
        segs: list[tuple[dict, dict]] = []
        prev = first = None
        for p in self._path:
            if is_chain_end(p):
                if p.get("cyclic") and prev is not None and first is not None and prev is not first:
                    segs.append((prev, first))
                prev = first = None
                continue
            if is_break(p):
                prev = None
                continue
            if prev is not None and prev is not p:
                segs.append((prev, p))
            if first is None:
                first = p
            prev = p
        return segs

    @property
    def path_edges(self) -> list:
        """The edges the committed session cut (the residue); empty before commit."""
        return list(self._path_edges)

    def point_position(self, p: dict):
        """World position of a path record or of a vertex / edge / face / own-point target; None if unknown."""
        if p.get("kind") == "point":
            p = self._point_by_pid(p.get("pid"))
            if p is None:
                return None
        return target_position(self._geom, p)

    # -- acceptance -------------------------------------------------------------------------

    def _point_by_pid(self, pid) -> dict | None:
        if pid is None:
            return None
        return next((p for p in self._path if not is_break(p) and p["pid"] == pid), None)

    def _invalid(self, target: dict | None) -> str | None:
        """Why `target` is no point at all (None: it is one)."""
        kind = target.get("kind") if target else None
        m = self._geom
        if kind == "vertex":
            vid = target.get("vertex_id")
            return None if vid is not None and m.is_valid_vertex(vid) else "invalid vertex"
        if kind == "edge":
            eid, t = target.get("edge_id"), target.get("t", 0.5)
            return None if eid is not None and m.is_valid_edge(eid) and 0.0 < t < 1.0 else "invalid edge point"
        if kind == "face":
            fid = target.get("face_id")
            if fid is None or target.get("position") is None or not m.is_valid_face(fid):
                return "invalid face point"
            dist = target.get("distance_px")
            return None if dist is not None and dist >= EDGE_MARGIN_PX else TOO_CLOSE
        if kind == "point":
            rec = self._point_by_pid(target.get("pid"))
            ok = rec is not None and not rec.get("crossing") and rec["kind"] != "space"
            return None if ok else "invalid own point"
        if kind == "space":
            return None if target.get("position") is not None else "invalid space point"
        return f"no target ({kind})"

    def _point_for(self, target: dict | None) -> dict | None:
        """The path record a click on `target` would add: an existing record for an own point or a
        vertex already on the path (the same point id), a new one (no pid yet) otherwise. Does not
        check the face point margin (`_invalid`)."""
        kind = target.get("kind") if target else None
        m = self._geom
        if kind == "vertex":
            vid = target.get("vertex_id")
            if vid is None or not m.is_valid_vertex(vid):
                return None
            known = [p for p in self.points if p["kind"] == "vertex" and p["vertex_id"] == vid
                     and not p.get("crossing")]   # a planner crossing on a vertex is no click target (Q5)
            chain = self.chain_points
            known.sort(key=lambda p: 0 if chain and p is chain[0] else 1)   # the chain start first (Q5)
            return known[0] if known else {"kind": "vertex", "vertex_id": vid}
        if kind == "edge":
            eid, t = target.get("edge_id"), target.get("t", 0.5)
            if eid is None or not m.is_valid_edge(eid) or not (0.0 < t < 1.0):
                return None
            return {"kind": "edge", "edge_id": eid, "t": t}
        if kind == "face":
            fid, pos = target.get("face_id"), target.get("position")
            if fid is None or pos is None or not m.is_valid_face(fid):
                return None
            record = {"kind": "face", "face_id": fid, "position": tuple(pos)}
            if self._mesh.has_point_layers() or m is not self._mesh:
                # AD-025 §4.1 Phase 5: the point's origin, fixed when it is picked - the barycentric
                # weights of the hit triangle over the click-time face's corners (they stay live for the
                # whole session); a target without one (a host, a headless session) gets the same rule
                # from the face's triangulation. It travels with the record to the resolver.
                origin = target.get("origin")
                record["origin"] = tuple(origin) if origin is not None else face_point_origin(m, fid, record["position"])
            return record
        if kind == "point":
            return self._point_by_pid(target.get("pid"))
        if kind == "space" and target.get("position") is not None:
            return {"kind": "space", "position": tuple(target["position"])}
        return None

    @staticmethod
    def _same(a: dict, b: dict) -> bool:
        if a is b or ("pid" in a and "pid" in b and a["pid"] == b["pid"]):
            return True
        if a["kind"] == b["kind"] == "vertex":
            return a["vertex_id"] == b["vertex_id"]
        if a["kind"] == b["kind"] == "edge":
            return a["edge_id"] == b["edge_id"] and abs(a["t"] - b["t"]) <= GEO_EPS
        return False

    def _chord_valid(self, face, a: dict, b: dict) -> bool:
        """F2 (`chord_validity`) for two path points on `face`'s boundary: an edge point is inserted
        into a copy of the boundary where `split_edge` would put it."""
        m = self._geom
        boundary = m.face_vertices(face)
        edges = m.face_edges(face)
        points, index = [], {}
        for i, vid in enumerate(boundary):
            for key, p in (("a", a), ("b", b)):
                if p["kind"] == "vertex" and p["vertex_id"] == vid:
                    index[key] = len(points)
            points.append(m.vertex_position(vid))
            for key, p in (("a", a), ("b", b)):
                if p["kind"] == "edge" and p["edge_id"] == edges[i]:
                    index[key] = len(points)
                    points.append(target_position(m, p))
        if len(index) < 2:
            return False
        return chord_valid_in_polygon(points, index["a"], index["b"])

    def _link(self, a: dict, b: dict) -> str | None:
        """"cut", "edge" (along an existing edge: skip) or None (refused) for the segment a -> b."""
        return self._link_face(a, b)[0]

    def _link_face(self, a: dict, b: dict) -> tuple[str | None, object]:
        """`_link`'s answer and, for a "cut", the face it lies in: the first shared face (by id) that holds
        it — the same face the answer was decided by (slice 6c: the symmetric view needs its partner)."""
        m = self._geom
        shared = _faces_of(m, a) & _faces_of(m, b)
        if not shared:
            return None, None
        pa, pb = target_position(m, a), target_position(m, b)
        if a["kind"] == "face" or b["kind"] == "face":
            # Q5's rule for a segment with an interior end: the straight line has to lie in a shared face.
            where = {f: segment_in_face(m, f, pa, pb) for f in sorted(shared, key=int)}
            inside = next((f for f, w in where.items() if w == "inside"), None)
            if inside is not None:
                return "cut", inside
            return ("edge" if "boundary" in where.values() else None), None
        if "pid" in a and "pid" in b and any(
            {x["pid"], y["pid"]} == {a["pid"], b["pid"]} for x, y in self.cut_segments
        ):
            return "edge", None  # retracing the session's own cut (AQ1 applied to the session's edges, S2-b)
        ka, kb = a["kind"], b["kind"]
        if ka == "vertex" and kb == "edge" and a["vertex_id"] in m.edge_vertices(b["edge_id"]):
            return "edge", None
        if ka == "edge" and kb == "vertex" and b["vertex_id"] in m.edge_vertices(a["edge_id"]):
            return "edge", None
        if ka == kb == "edge" and a["edge_id"] == b["edge_id"]:
            return "edge", None
        cut = next((f for f in sorted(shared, key=int) if self._chord_valid(f, a, b)), None)
        if cut is not None:
            return "cut", cut
        # Neighbour vertices, or a straight run of boundary edges (R3): nothing to cut.
        if any(segment_in_face(m, f, pa, pb) == "boundary" for f in shared):
            return "edge", None
        return None, None

    def plan(self, target: dict | None) -> KnifePlan:
        """What `click(target)` would do (no change). With a symmetric session view a click the commit's
        front part would refuse is refused here (`KnifePlan.refused`, slice 6c)."""
        return self._guarded(self._plan(target))

    def _plan(self, target: dict | None) -> KnifePlan:
        bad = self._invalid(target)
        if bad is not None:
            return KnifePlan(False, bad)
        point = self._point_for(target)
        last = self.last_point
        if last is None:
            if "pid" in point and point["kind"] == "face":
                return KnifePlan(False, EARLIER_INTERIOR)
            # After a lift an own point starts the chain as that very record (one vertex at commit).
            return KnifePlan(True, "start point", entries=[point], start=True, earlier="pid" in point)
        if "pid" in point:
            return self._plan_existing(point, last)
        if self._same(point, last):
            return KnifePlan(False, SAME_POINT)
        return self._plan_segment(last, point)

    def _plan_existing(self, point: dict, last: dict) -> KnifePlan:
        """A click on a point already on the path (an own point, or a vertex clicked before)."""
        if self._same(point, last):
            return KnifePlan(False, SAME_POINT)
        chain = self.chain_points
        if chain and self._same(point, chain[0]):
            if len([p for p in chain if not p.get("crossing")]) >= MIN_CLOSE_POINTS:
                return self._plan_segment(last, point, closing=True)
            if point["kind"] == "face" or last["kind"] == "face":
                return KnifePlan(False, CLOSE_NEEDS)
            # S2 (S3-a): back on a boundary start after one other boundary point is an ordinary
            # earlier-point click (a retrace is a skip, S2-b) — Q5 refuses it (CLOSE_NEEDS).
        elif point["kind"] == "face":
            return KnifePlan(False, EARLIER_INTERIOR)
        return self._plan_segment(last, point, earlier=True)

    def _plan_segment(self, a: dict, b: dict, *, closing: bool = False, earlier: bool = False) -> KnifePlan:
        m = self._geom
        space = "space" in (a["kind"], b["kind"])
        link, link_face = (None, None) if space else self._link_face(a, b)
        crossings, hidden, method = [], 0, ""
        if link is None:
            # S4: no face holds the straight line (or an end lies in space) — the planner, with the view's
            # camera, finds the visible crossings in between (Q5's `_plan_segment`).
            if self._view is None:
                return KnifePlan(False, CROSS_FACE)
            res = plan_crossings(self._view, m, a, b)
            crossings, hidden, method = res.crossings, res.hidden, res.method
        nodes = [a] + crossings + [b]
        entries: list[dict] = []
        lines: list[tuple] = []
        skipped: list[str] = []
        dots: list = []
        stretches: list[tuple] = []
        left = a                      # the record the stretch starts at (the entry object, once it has one)
        for k in range(1, len(nodes)):
            p, q = nodes[k - 1], nodes[k]
            if "space" in (p["kind"], q["kind"]):
                pair, face = "space", None
            elif len(nodes) == 2:
                pair, face = (link or "gap"), (link_face if link == "cut" else None)
            else:
                pair, face = self._link_face(p, q)
                pair = pair or "gap"
            lines.append((target_position(m, p), target_position(m, q), "cut" if pair == "cut" else "skip"))
            if pair != "cut":
                entries.append({"kind": "break", "reason": pair})
                skipped.append(pair)
            if k == len(nodes) - 1:
                right = b
                entries.append(b)
            else:
                crossing = dict(q, crossing=True)
                crossing.pop("pid", None)   # a new point: its id comes with the click
                right = crossing
                entries.append(crossing)
                dots.append(target_position(m, crossing))
            if pair == "cut" and face is not None:
                stretches.append((left, right, face))
            left = right
        cyclic = False
        if closing:
            chain = self._path[self._chain_start():]
            cyclic = not any(is_break(p) for p in entries) and not any(is_break(p) for p in chain)
            if cyclic:
                entries.pop()  # the closing point is the start already: resolved as a loop at commit
            entries.append({"kind": "break", "reason": "closed", "cyclic": cyclic})
            # The seed of the next chain: the closing point again — the very same record (one point id,
            # one vertex at commit). Without a loop (a skipped stretch) it is also the chain's last point.
            entries.append(b)
        if closing:
            reason = "closed" if cyclic else "closed (with a skipped stretch)"
        elif link == "edge":
            reason = "along an existing edge: skipped"
        else:
            reason = "connects to an earlier point" if earlier else "cut"
        return KnifePlan(True, reason, entries=entries, skip=link == "edge", closing=closing,
                         cyclic=cyclic, earlier=earlier, crossings=dots, lines=lines, skipped=skipped,
                         hidden=hidden, method=method, stretches=stretches)

    def plan_lift(self, close: bool = False) -> KnifePlan:
        """What `lift()` (`close=False`) or `finish_chain()` (`close=True`) would do (no change). A close
        the symmetric session view refuses (the closing segment crosses the plane inside a face, ...) is
        no close: the pen lifts without it, like any close that cannot be made."""
        plan = self._plan_lift(close)
        if plan.closing and plan.ok:
            guarded = self._guarded(plan)
            if guarded.refused:
                return KnifePlan(True, f"{LIFTED} (not closed: {guarded.reason})",
                                 entries=[{"kind": "break", "reason": "lift"}], lift=True)
        return plan

    def _plan_lift(self, close: bool = False) -> KnifePlan:
        path = self._path
        if not path or _is_lift(path[-1]):
            return KnifePlan(False, NOTHING_TO_LIFT, lift=True)
        lift = {"kind": "break", "reason": "lift"}
        if len(path) >= 2 and path[-2].get("reason") == "closed" and not is_break(path[-1]):
            # Right after a close the chain is only its seed: the lift takes the seed's place, so the
            # closed chain is not continued and no seed-only chain reaches the resolver.
            return KnifePlan(True, f"closed; {LIFTED}", entries=[lift], lift=True, replaces=1)
        if not close:
            return KnifePlan(True, LIFTED, entries=[lift], lift=True)
        chain, last = self.chain_points, self.last_point
        if len([p for p in chain if not p.get("crossing")]) < MIN_CLOSE_POINTS:
            why = CLOSE_NEEDS
        elif chain[0]["kind"] == "space":
            why = SPACE_START
        elif self._same(last, chain[0]):
            why = SAME_POINT
        else:
            closing = self._plan_segment(last, chain[0], closing=True)
            if closing.ok:
                # The close's entries without the seed: the pen lifts instead of continuing.
                return KnifePlan(True, f"{closing.reason}; {LIFTED}", entries=closing.entries[:-1] + [lift],
                                 skip=closing.skip, closing=True, cyclic=closing.cyclic, lift=True,
                                 crossings=closing.crossings, lines=closing.lines, skipped=closing.skipped,
                                 hidden=closing.hidden, method=closing.method, stretches=closing.stretches)
            why = closing.reason
        return KnifePlan(True, f"{LIFTED} (not closed: {why})", entries=[lift], lift=True)

    def _guarded(self, plan: KnifePlan) -> KnifePlan:
        """`plan`, or its refusal by the symmetric session view (slice 6c; the plan itself without one).
        The view judges the session path with the click added: new records get provisional point ids
        (the real ones come with `_apply`) and the stretches' faces are the recorded ones plus this
        click's."""
        view = self._symmetric_view
        if view is None or not plan.ok:
            return plan
        fresh: dict = {}
        entries = []
        for p in plan.entries:
            if not is_break(p) and "pid" not in p:
                if id(p) not in fresh:
                    fresh[id(p)] = dict(p, pid=("click", len(fresh)))
                p = fresh[id(p)]
            entries.append(p)
        faces = dict(self._stretch_faces)
        for a, b, face in plan.stretches:
            a, b = fresh.get(id(a), a), fresh.get(id(b), b)
            faces[frozenset((a["pid"], b["pid"]))] = face
        kept = self._path[:len(self._path) - plan.replaces]
        refusal = view.refusal(self._rest_path(kept + entries), faces)
        if refusal is None:
            return plan
        return KnifePlan(False, str(refusal), refused=True)

    def accepts(self, target: dict) -> bool:
        """Would `click(target)` be accepted? Same rules, no change (the preview gate)."""
        return self.plan(target).ok

    def hover(self, target: dict) -> dict:
        """Preview info, no change: {"valid": bool, "target", "start": the last point record or None}.

        Deliberately looser than `click()` / `accepts()` (the Playground `knife` family's preview, F2
        addendum): "valid" = a vertex, an edge point, a face point or an own point the session knows — a
        segment with no shared face (P10), out of a concave face (R5), the same point twice (P13) or a
        face point inside the edge margin is only refused by `click()`. `Application` previews through
        `accepts()`."""
        return {"valid": self._point_for(target) is not None, "target": target, "start": self.last_point}

    def click(self, target: dict) -> bool:
        """Add a point. Returns True if accepted, False if refused (no change); `last_plan` says why."""
        if not self._apply(self.plan(target)):
            return False
        last = self._path[-1]
        print(f"[KNIFE] point {last['pid']} ({last['kind']}): {self.last_plan.reason}; "
              f"points={len(self.points)} cuts={len(self.cut_segments)}")
        return True

    def lift(self) -> bool:
        """Pen lift: end the current chain without committing (an in-session step). False: nothing to lift."""
        return self._apply(self.plan_lift()) and self._print_lift()

    def finish_chain(self) -> bool:
        """The double-click's second click: close the current chain when it can, and lift (one step)."""
        return self._apply(self.plan_lift(close=True)) and self._print_lift()

    def _print_lift(self) -> bool:
        print(f"[KNIFE] {self.last_plan.reason}; points={len(self.points)} cuts={len(self.cut_segments)}")
        return True

    def _apply(self, plan: KnifePlan) -> bool:
        self.last_plan = plan
        if not plan.ok:
            print(f"[KNIFE] rejected: {plan.reason}")
            return False
        for p in plan.entries:
            if not is_break(p) and "pid" not in p:
                p["pid"] = next(self._pids)   # a new point: its id comes with this click
        for a, b, face in plan.stretches:
            self._stretch_faces[frozenset((a["pid"], b["pid"]))] = face
        removed = self._path[len(self._path) - plan.replaces:]
        del self._path[len(self._path) - plan.replaces:]
        self._path.extend(plan.entries)
        self._steps.append((len(plan.entries), removed))
        self._redo.clear()
        return True

    def undo_step(self) -> bool:
        """Remove the most recent click. Returns True if a click was undone."""
        if not self._steps:
            print("[KNIFE] undo_step: nothing to undo")
            return False
        n, removed = self._steps.pop()
        self._redo.append((self._path[-n:], removed))
        del self._path[-n:]
        self._path.extend(removed)
        print(f"[KNIFE] undo_step: points={len(self.points)}")
        return True

    def redo_step(self) -> bool:
        """Put the most recently undone click back. Empty redo branch → no-op."""
        if not self._redo:
            print("[KNIFE] redo_step: nothing to redo")
            return False
        entries, removed = self._redo.pop()
        del self._path[len(self._path) - len(removed):]
        self._path.extend(entries)
        self._steps.append((len(entries), removed))
        print(f"[KNIFE] redo_step: points={len(self.points)}")
        return True

    def _on_update(self, **kwargs) -> None:
        pass

    # -- end of session ------------------------------------------------------------------------

    def _on_commit(self):
        """Resolve the path; returns the MeshDeltaCommand, or None if nothing changed or the
        result was broken and taken back (`last_problem` says why). `last_resolution` holds what
        the resolver did (counts and notes; `empty` for a path without points)."""
        self._redo.clear()
        self.last_problem = None
        # Saved regions: the faces the cuts create join their parents' regions, in the same Undo step.
        derive = self._derive
        on_finish = inherit_into if derive is None else (lambda mesh, change: (inherit_into(mesh, change),
                                                                              derive(mesh, change)))
        start = self._session_before = SessionStart(self._mesh, on_finish=on_finish)
        res = None
        try:
            if self._symmetric_commit is None:
                # Points in space are no mesh points: the resolver gets the path without them, the "space"
                # breaks around them keep every run off the stretch outside the mesh (S4).
                path = self._rest_path(self._path)
                res = resolve_cross_face(self._mesh, [p for p in path if p["kind"] != "space"], start)
                check = check_commit(self._mesh, start)
            else:
                res = self._commit_symmetric()
                if res is None:
                    return None
                check = check_commit(self._mesh, start, res)
        except Exception as exc:
            # `derive` refuses the result (the host's hidden geometry in the way): taken back as a whole
            if not getattr(exc, "commit_refusal", False):
                raise
            start.abandon()
            self.last_resolution = None
            self.last_problem = str(exc)
            print(f"[KNIFE] commit refused ({exc}) -> mesh restored, no history")
            return None
        finally:
            start.abandon()  # no-op once check_commit has ended the recording
        self.last_resolution = res
        self.last_problem = check.problem
        if not check.changed:
            print(f"[KNIFE] commit: {res.applied}/{res.runs} cut(s); "
                  + (f"rolled back ({check.problem})" if check.rolled_back else "nothing changed")
                  + " -> no history")
            return None
        self._path_edges = [e for e in res.path_edges if self._mesh.is_valid_edge(e)]
        print(f"[KNIFE] commit: {res.applied}/{res.runs} cut(s) applied; "
              f"path_edges={[int(e) for e in self._path_edges]} -> 1 history entry")
        cmd = MeshDeltaCommand(mesh=self._mesh, delta=check.delta, description="Knife")
        self._scene.history.push(cmd)
        # Residue (AD-017, DECIDED): select the cut edges, switch to Edge mode
        self._selection.mode = SelectionMode.EDGE
        self._selection.clear()
        self._selection.add(set(self._path_edges))
        return cmd

    def _commit_symmetric(self) -> KnifeResolution | None:
        """The injected coordinator's resolution, or None when it refused. The coordinator takes its own
        mutations back before it raises; the tool does not rely on that for a callable it did not write
        (reverting to the session start is idempotent). Anything but a refusal is a bug and propagates."""
        try:
            return self._symmetric_commit(self._mesh, self._rest_path(self._path), self._session_before)
        except Exception as exc:
            if not getattr(exc, "commit_refusal", False):
                raise
            self._session_before.revert()
            self.last_resolution = None
            self.last_problem = str(exc)
            print(f"[KNIFE] commit refused ({exc}) -> mesh restored, no history")
            return None

    def _rest_path(self, path: list[dict]) -> list[dict]:
        """`path` for the edit mesh (§15, `set_geometry`): unchanged when the session aims on the edit mesh itself;
        otherwise every face point at its rest position Σ oⱼ·bⱼ (a copy, the same copy wherever the record recurs -
        a closed chain's seed is the same record twice). Vertex and edge records mean the same on both meshes."""
        geom, mesh = self._geom, self._mesh
        if geom is None or geom is mesh:
            return list(path)
        copies: dict = {}
        out = []
        for p in path:
            if p.get("kind") == "face":
                q = copies.get(id(p))
                if q is None:
                    origin = p.get("origin")
                    if origin is None:
                        origin = face_point_origin(geom, p["face_id"], p["position"])
                    rest = [mesh.vertex_position(v) for v, _ in origin]
                    position = tuple(sum(w * b[k] for (_, w), b in zip(origin, rest)) for k in range(3))
                    q = copies[id(p)] = dict(p, position=position, origin=tuple(origin))
                p = q
            out.append(p)
        return out

    def _on_cancel(self) -> None:
        """Drop the path. The mesh was never changed; nothing pushed to history."""
        print(f"[KNIFE] cancel: {len(self.points)} point(s) discarded")
        self._path = []
        self._steps = []
        self._redo = []
