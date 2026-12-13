"""Morph-target cost probe with the real GL backend (AD-025 Phase 3 and Phase 5, 2026-10-27).

Usage (from the repo root, Windows and Linux alike; opens a hidden pyglet window):
    python experiments/drag_cost/probe_morph_gl.py
    python experiments/drag_cost/probe_morph_gl.py --assets head_basemesh --steps 300
    python experiments/drag_cost/probe_morph_gl.py --assets examples/meshes/gollum_20k.obj
    python experiments/drag_cost/probe_morph_gl.py --only-topology      # the Phase 5 rows only
    python experiments/drag_cost/probe_morph_gl.py --only-phase4        # Phase 4: 1 / 10 targets, with SubD
    python experiments/drag_cost/probe_morph_gl.py --memory             # Phase 4: layer memory, no window
    python experiments/drag_cost/probe_morph_gl.py --only-skin          # AD-028: pose steps of a jaw-like region
    python experiments/drag_cost/probe_morph_gl.py --only-picking       # §15: hover on the mix, weight step with a selection
    python experiments/drag_cost/probe_morph_gl.py --only-pose-picking --assets scenes/Gollum_Head_rigging_test.mirai.json
                                                                        # §16: hover / pose step / weight step in a pose
    python experiments/drag_cost/probe_morph_gl.py --only-lids          # AD-043 §7.3: lid slider steps (Gollum_Head_09)
    python experiments/drag_cost/probe_morph_gl.py --only-jaw           # AD-044 §11: jaw slider / curve steps (Gollum_Head_09)
    python experiments/drag_cost/probe_morph_gl.py --only-posed-view    # AD-045 §7: a stroke on the posed view (Gollum_Head_09)
    python experiments/drag_cost/probe_morph_gl.py --only-gaze          # AD-048 §7.4: gaze correctives (Gollum_Head_09, 87.5k)

Headless container: prefix with `xvfb-run -a`.

What it measures, in the window's own chain (`Application` -> `Viewport` -> `GLRenderStore`, the
`GL_TYPES` of `src/main.py`), per asset and per target occupancy (15 % / 100 % of the points carry an
offset; the offsets are a smooth bump):

- `weight step`  one +/-1 % weight step as the hold-N drag makes it: `pointer_motion` (sets the weight)
                 + `update_viewport` (claims the H7 slot, the provider patches the mix, `Viewport.sync`
                 uploads it). The Phase 3 bar: <= 16.7 ms p95 on head and man_with_shoes on the
                 reference PC; gollum_20k "usable" (H5c).
- `(draw)`       `Viewport.render()` + `glFinish()` of that frame (a software rasteriser is not GPU time).
- `first show`   the step from 0 % to 1 % (builds the evaluated surface once).
- `tap N`        0 % -> the last weight (the evaluated surface is kept; its GL buffers are rebuilt).
- `view commit`  Tab into the editing view, a W drag of the front-most region (36 points), and the
                 release: the time of the release (the offset write through `TranslatingHistory`) and
                 of the frame after it.
- `apply`        Ctrl+A in `4` on the placed base with its target (positions + `map_vector_layers`).
- `topology`     (Phase 5) Knife commit (Enter after edge -> interior -> interior -> edge on the front-most
                 quad), Loop Insert (`I` on its edge), Extrude (hold T, drag, release: the whole gesture)
                 and Collapse (its edge), each as the operation's own call and the frame after it, first
                 without a target, then with one target (offsets on 100 % of the points) dialled in at
                 60 % (the mix is rebuilt on the new topology in the frame after). Every run is undone.

- `targets`      (Phase 4) per asset, 1 and 10 targets with offsets on 15 % (each target its own region) or
                 100 % of the points, every target but the current one at 50 %: the hold-N weight step of the
                 current one, without SubD and with the SubD preview on (level 2, the stage chain morph ->
                 SubD of the mixed cage). gollum_20k: SubD refuses (> 25,000 faces at level 1).
- `memory`       (Phase 4, `--memory`, no window) the traced memory of 10 / 50 targets with offsets on 15 % / 100 %
                 of the points, a per-element write of one dense target under one recording, a bulk frame change
                 (`map_vector_layers`, the Apply-transform write) of all of them under one recording plus five
                 watches (time, traced peak, journal records) and its Undo. Defaults: gollum_20k and gollum.

- `skin`         (AD-028 §5.4, `--only-skin`) per asset and region (the lowest-Y 5 / 15 / 100 % of the points; 70 %
                 of the region on the jaw bone alone, 30 % shared with its child bone): the pose step as the hand
                 makes it - pose mode (`5`), E held, one mouse move (the bone gesture sets the pose) + the frame (the
                 skin stage patches the posed surface, `Viewport.sync` uploads it) - plain, with one morph target
                 (offsets on 15 % of the points) dialled in at 60 %, and with the SubD preview on (level 2; head
                 and body: gollum_20k is over SubD's face limit). The AD-028 P-1 bar: <= 16.7 ms p95 on head and
                 body for a region <= 15 % on the reference PC; gollum_20k "usable, not fluid" (H5c).

- `picking`      (MODELING_ON_DEFORMED_SURFACES §15, `--only-picking`) per asset, one target with offsets on 100 %
                 of the points: hover (a sweep of 120 cursors over the middle of the viewport, `pointer_motion` +
                 the frame) in vertex / edge / face mode at 0 % (the rest cage, as before) and at 60 % (the ID
                 pass and the overlays on the mix), GPU path; and the hold-N weight step with 40 selected vertices
                 shown at 0 -> 100 % (since §15 the selection overlay follows the mix every step).

- `pose picking` (MODELING_ON_DEFORMED_SURFACES §16, `--only-pose-picking`; an asset may be a `.mirai.json` scene with
                 its own rig - the jaw is bone 2 - else the jaw-like rig of the skin rows, region 15 %): hover (the
                 120-cursor sweep, GPU path) at rest and with the jaw posed open (the ID pass and the overlays on the
                 posed surface); the pose step as the hand makes it (pose mode, E held) with nothing selected and with
                 40 selected vertices (since §16 the selection overlay follows the pose every step); and the hold-8
                 weight step with the 40 selected vertices in the pose (the posed cage follows every weight write).
                 Compare with the same probe on the commit before §16 ("before" = the rest cage).

- `lids`         (AD-043 §7.3, `--only-lids`; default asset `scenes/Gollum_Head_09_rigging_02.mirai.json`) 200 slider steps
                 (a sweep 2 % -> 100 % -> 2 % in 2 % steps) through `Application.set_lid_value(..., quiet=True)` - what
                 the panel's slider does while dragged - plus the frame (the skin stage patches the lid points,
                 `Viewport.sync` uploads them); the draw separately. Rows: `Oberlid L`, `Blinzeln L`, `Blinzeln` (both
                 eyes). A scene with lid controls is measured as saved; one without gets a probe setup through the
                 same API (left eye: upper lid 38 deg, lower lid 9 deg about the bone's X, captured, „Rechts aus Links“).
                 Bar: <= 16.7 ms p95 including the draw (the reference PC decides).

- `jaw`          (AD-044 §11, `--only-jaw`; the same default asset) 200 steps each, the frame as for `lids`, the draw
                 separately. Rows: `Oeffnen` (the sweep 2 % -> 100 % -> 2 % through `set_jaw_value(..., quiet=True)`,
                 what the panel's slider does while dragged) and `Gleit-Verlauf` (at „Öffnen“ 70 %, a sweep of the curve
                 0 -> 100 -> 0 through `preview_jaw_curve`, the panel's live preview). A scene with a jaw control is
                 measured as saved; one without gets a probe setup through the same API (`Kiefer`: 23 deg about the
                 bone's X, a slide of 0.012 down and 0.03 forward in world terms, captured).
                 Bar: <= 16.7 ms p95 including the draw (the reference PC decides).

- `posed view`   (AD-045 §7 slice 1, `--only-posed-view`; the same default asset and jaw setup as `jaw`) the edit object's
                 first target, its second at 40 %: Tab into the editing view at rest and with the jaw „Öffnen“ at 70 %
                 (the view in the pose), a W drag of the front-most 36 points, its release (the offset write through
                 `TranslatingHistory`; posed: through each point's skin map) and the frame after it, `--reps` runs each,
                 undone; then, with the posed view open, the „Öffnen“ sweep of `jaw` (each step re-derives the whole
                 view) against the same sweep with the view closed.

- `rest cross`   (C1 of the animation audit 2026-12-05, `--only-rest-cross`; default assets the Gollum_Head_09 scene and
                 the 87.5k fixture `experiments/drag_cost/fixtures/gollum_87k.obj`) what a jaw animation that passes
                 through 0 % costs: when the shown pose becomes the rest, the skin stage drops its surfaces and the next
                 non-zero value builds them again. Every value goes through `set_jaw_value(..., quiet=True)` (the path an
                 animation would use), then the frame (setter / tick = `update_viewport` / draw split). A scene keeps
                 its jaw setup (`jaw`); an `.obj` gets the jaw-like rig of the skin rows (region 15 %) and the same probe
                 jaw control on its `Jaw` bone. Rows: `posed step` (70 <-> 72 %, `--steps` steps: the reference),
                 `rest->posed` (0 -> 70 %) and `posed->rest` (70 -> 0 %), `--reps` each, and `playback` (a 24-frame
                 triangle 0 -> 69 -> 0 % in 6 % steps, `--reps` loops: one crossing per loop). Each row counts the
                 surface `RenderMesh` objects built new (`rebuilt`; `by` names the edit surface with the chain's stages
                 then, or an entry surface). Bar for `playback`: 41.7 ms (24 fps) incl. draw. A second line names the SubD
                 state and the stages at rest (C1 finding 4). AD-046 §12.4 adds `clock playback`: the same triangle as
                 jaw keys (1 / 12 / 24, linear, loop), played through the animation clock (`update_viewport(1/24)`,
                 with the C1 surface hold); acceptance `rebuilt 0` after the first frame, max close to a posed step.
                 AD-046 §14.3 adds `clock blink` (the jaw triangle plus a keyed `Blinzeln` 0 / 100 / 0 %, the Gollum
                 scene's left lid with a probe closure) and `clock morph` / `morph no hold` (a keyed weight 0 / 60 / 0 %
                 alone, with and without the morph stage's C1 hold: does a 0 <-> non-zero weight rebuild the mix?).

- `gaze` (AD-048 §7.4, `--only-gaze`; default the Gollum_Head_09 scene and the 87.5k fixture): on the Gollum scene two
                 gaze correctives on the head („Blick Schläfe L“, „Blick Nase R“, a smooth bump each) - `gaze pad`
                 (the pad swept -45 … 45 … -45° in 5° steps: each correctives crosses 0 %), the same with the head as
                 an entry (`gaze pad entry`: the tongue is the edit object, so only the §7.3 hold keeps the head's mix),
                 `gaze camera` (Blinzeln L at 50 % - a pose from the lids - and a camera gaze while the camera orbits),
                 `clock gaze` (a keyed gaze 0 / -45 / 30° at 1 / 12 / 24 with the jaw triangle and Blinzeln 0 / 100 / 0 %
                 through the animation clock), `clock gaze follow` (the same with the left upper lid following the gaze
                 0.5 up / 0.9 down and the pitch keyed 0 / -30 / 20°, AD-048 slice 3). The 87.5k fixture has no eyes: `gaze weight 87.5k` drives the same path
                 (`show_pose` -> `update_driven` -> the §7.3 hold) with a stand-in gaze source on the probe's jaw bone,
                 the corrective crossing 0 % every 6 frames; `... no hold` the same without the hold. Each row counts
                 new surface `RenderMesh` objects (`rebuilt`; acceptance 0). Bars 16.7 ms (a pad / camera step) and
                 41.7 ms (24 fps).

Numbers from a container must be labelled as such (`docs/architecture/REFERENCE_HARDWARE.md` §4); only
the reference PC decides the 16.7 ms bar. Output is plain ASCII.
"""

from __future__ import annotations

import argparse
import gc
import math
import random
import sys
import time
import tracemalloc
from pathlib import Path

_EXPERIMENTS_DIR = Path(__file__).resolve().parent.parent
if str(_EXPERIMENTS_DIR) not in sys.path:
    sys.path.insert(0, str(_EXPERIMENTS_DIR))

from drag_cost._paths import REPO_ROOT, ensure_paths  # noqa: E402

ensure_paths()

from drag_cost.probe_drag_gl import HEIGHT, WIDTH, Stats, grow_region, machine_info  # noqa: E402

DEFAULT_ASSETS = ("head_basemesh", "man_with_shoes_basemesh", "examples/meshes/gollum_20k.obj")
MEMORY_ASSETS = ("examples/meshes/gollum_20k.obj", "examples/meshes/gollum.obj")
MEMORY_COUNTS = (10, 50)
PHASE4_COUNTS = (1, 10)
DEFAULT_STEPS = 200
DEFAULT_REPS = 5
TOPOLOGY_OPS = ("knife", "loop insert", "extrude", "collapse")
OCCUPANCIES = (15, 100)
THRESHOLD_P95_MS = 16.7
PLAYBACK_P95_MS = 41.7  # one frame at 24 fps (animation audit 2026-12-05, D8)
REST_CROSS_ASSETS = ("scenes/Gollum_Head_09_rigging_02.mirai.json", "experiments/drag_cost/fixtures/gollum_87k.obj")
GAZE_ASSETS = REST_CROSS_ASSETS
SKIN_REGIONS = (5, 15, 100)
SKIN_VARIANTS = ("plain", "morph 60 %", "SubD L2")
LIDS_ASSET = "scenes/Gollum_Head_09_rigging_02.mirai.json"


def resolve_mesh(name: str) -> Path:
    from loaders.assets import asset_names, asset_path

    if name in asset_names():
        return Path(asset_path(name))
    path = Path(name)
    if not path.is_absolute():
        path = REPO_ROOT / path
    if not path.is_file():
        raise SystemExit(f"unknown asset or file: {name!r}; known: {', '.join(asset_names())}")
    return path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Morph-target cost of the real GL chain (AD-025 Phases 3 and 5)")
    parser.add_argument("--assets", nargs="+", default=list(DEFAULT_ASSETS),
                        help="registry names or .obj paths (default: head, body, gollum_20k)")
    parser.add_argument("--steps", type=int, default=DEFAULT_STEPS, help="weight steps per row")
    parser.add_argument("--reps", type=int, default=DEFAULT_REPS, help="runs per topology operation (Phase 5)")
    parser.add_argument("--only-topology", action="store_true", help="skip the Phase 3 weight / view rows")
    parser.add_argument("--only-phase4", action="store_true",
                        help="Phase 4 rows only: weight steps with 1 / 10 targets (15 / 100 %%), with and without SubD")
    parser.add_argument("--targets", type=int, nargs="+", default=list(PHASE4_COUNTS),
                        help="target counts of the Phase 4 rows (default 1 10)")
    parser.add_argument("--no-subd", action="store_true", help="Phase 4 rows without the SubD variant")
    parser.add_argument("--only-skin", action="store_true",
                        help="AD-028: pose steps of a jaw-like region (5 / 15 / 100 %%), plain, with a target, with SubD")
    parser.add_argument("--only-picking", action="store_true",
                        help="MODELING_ON_DEFORMED_SURFACES §15: hover on the mix and the weight step with a selection")
    parser.add_argument("--only-pose-picking", action="store_true",
                        help="§16 rows: hover / pose step / weight step with the rig posed")
    parser.add_argument("--only-lids", action="store_true",
                        help="AD-043 §7.3: lid slider steps (Oberlid L, Blinzeln L, Blinzeln); default the Gollum_Head_09 scene")
    parser.add_argument("--only-jaw", action="store_true",
                        help="AD-044 §11: jaw steps (Oeffnen, Gleit-Verlauf preview); default the Gollum_Head_09 scene")
    parser.add_argument("--only-rest-cross", action="store_true",
                        help="animation audit C1: jaw rest <-> posed transitions and a playback triangle through 0 %%;"
                             " default the Gollum_Head_09 scene and the 87.5k fixture")
    parser.add_argument("--only-posed-view", action="store_true",
                        help="AD-045: a stroke on the morph view in the pose, the jaw sweep with that view open")
    parser.add_argument("--only-gaze", action="store_true",
                        help="AD-048 §7.4: gaze correctives - pad sweep, camera orbit in a pose, keyed gaze on the clock;"
                             " default the Gollum_Head_09 scene and the 87.5k fixture (stand-in source)")
    parser.add_argument("--memory", action="store_true",
                        help="Phase 4: layer memory and journal cost only (no window; default assets gollum_20k, gollum)")
    return parser


def _key(value, *mods):
    from mirai.interaction.input import Input

    return Input("key", value, frozenset(mods))


def build_app(path: Path):
    import pyglet

    import main as src_main
    from mirai.application import Application

    window = pyglet.window.Window(width=WIDTH, height=HEIGHT, visible=False)
    app = Application()
    if path.suffix == ".json":  # a scene file (with its rig and weights)
        app.init_scene("cube", **src_main.GL_TYPES)
        app.load_scene("file", scene_path=path, **src_main.GL_TYPES)
        app.camera.set_view(0.0, 0.1)
    else:
        app.init_scene("obj", obj_path=path, **src_main.GL_TYPES)
    app.frame_scene()
    app.set_viewport_size(WIDTH, HEIGHT)
    app.update_viewport(0.0)
    return window, app


def fill_target(app, occupancy: int, lid=None, rank: int = 0) -> int:
    """A smooth bump on `occupancy` % of the points (the ones nearest a seed point: the front-most one, or
    for `rank` k > 0 the k-th of the points sorted by z, x - another region per target)."""
    mesh = app.scene.mesh
    lid = mesh.point_layer_ids()[0] if lid is None else lid
    ids = mesh.all_vertex_ids()
    if rank:
        ordered_seeds = sorted(ids, key=lambda v: (mesh.vertex_position(v)[2], mesh.vertex_position(v)[0], int(v)))
        seed = ordered_seeds[(len(ordered_seeds) - 1 - rank * len(ordered_seeds) // 13) % len(ordered_seeds)]
    else:
        seed = max(ids, key=lambda v: (mesh.vertex_position(v)[2], int(v)))
    sp = mesh.vertex_position(seed)
    ordered = sorted(ids, key=lambda v: math.dist(mesh.vertex_position(v), sp))
    chosen = ordered[: max(1, len(ids) * occupancy // 100)]
    reach = math.dist(mesh.vertex_position(chosen[-1]), sp) or 1.0

    def write():
        for v in chosen:
            r = math.dist(mesh.vertex_position(v), sp) / reach
            mesh.set_layer_value(lid, v, (0.0, 0.02 * (1.0 - r * r) + 1e-6, 0.05 * (1.0 - r * r) + 1e-6))

    app.apply_mesh_change("probe offsets", lambda: write() or set())
    return len(chosen)


def frame(app):
    from pyglet import gl

    start = time.perf_counter()
    app.update_viewport(0.0)
    mid = time.perf_counter()
    app.viewport.render()
    gl.glFinish()
    return (mid - start) * 1000.0, (time.perf_counter() - mid) * 1000.0


def weight_rows(app, steps: int) -> tuple[Stats, Stats, float]:
    from mirai.morph_targets import DRAG_PIXELS_PER_PERCENT

    app.set_morph_weight(0)
    frame(app)
    n = _key("n")
    app.key_press(n)
    start = time.perf_counter()
    app.pointer_motion(400, 300, DRAG_PIXELS_PER_PERCENT, 0.0)
    _, draw = frame(app)
    first = (time.perf_counter() - start) * 1000.0 - draw
    samples, draws = [], []
    direction = 1.0
    for i in range(steps):
        if app.morph_weight >= 100:
            direction = -1.0
        elif app.morph_weight <= 1:
            direction = 1.0
        t0 = time.perf_counter()
        app.pointer_motion(400, 300, direction * DRAG_PIXELS_PER_PERCENT, 0.0)
        _, draw = frame(app)
        samples.append((time.perf_counter() - t0) * 1000.0 - draw)
        draws.append(draw)
    app.key_release(n)
    return Stats.of(samples), Stats.of(draws), first


def ab_row(app, reps: int = 4) -> Stats:
    """Tap N: 0 % -> the last weight (the surface is kept, its GL buffers are rebuilt)."""
    n = _key("n")
    samples = []
    app.set_morph_weight(60)
    frame(app)
    for _ in range(reps):
        for _ in range(2):
            t0 = time.perf_counter()
            app.key_press(n)
            app.key_release(n)
            _, draw = frame(app)
            if app.morph_weight:
                samples.append((time.perf_counter() - t0) * 1000.0 - draw)
    return Stats.of(samples)


def view_commit_row(app, reps: int = 5) -> tuple[Stats, Stats]:
    releases, frames = [], []
    for _ in range(reps):
        app.key_press(_key("tab"))
        frame(app)
        region = grow_region(app.scene.mesh, 36)
        app.selection.set(set(region))
        app.viewport.on_selection_changed()
        w = _key("w")
        app.key_press(w)
        for i in range(10):
            app.pointer_motion(400 + i, 300, 2.0, 1.0)
        frame(app)
        t0 = time.perf_counter()
        app.key_release(w)
        releases.append((time.perf_counter() - t0) * 1000.0)
        frames.append(frame(app)[0])
        app.key_press(_key("tab"))
        frame(app)
    return Stats.of(releases), Stats.of(frames)


def apply_row(app) -> float:
    from core import ObjectTransform
    from mirai import object_space

    obj = app.scene.edit_object
    obj.transform = ObjectTransform(
        translation=(0.3, 0.0, 0.0), rotation=object_space.axis_angle_rotation((0.0, 1.0, 0.0), 0.4), scale=1.5
    )
    app._placement_changed()
    app.key_press(_key("4"))
    app.selection.objects = {obj.id}
    t0 = time.perf_counter()
    ok = app.dispatch_command("ApplyTransform")
    elapsed = (time.perf_counter() - t0) * 1000.0
    if not ok:
        raise RuntimeError(app.status_message)
    app.key_press(_key("z", "ctrl"))
    app.key_press(_key("1"))
    return elapsed


# -- Phase 5: topology edits with a target ------------------------------------------------------------


def _front_quad(mesh):
    """The quad with the front-most centroid (deterministic)."""
    def key(f):
        pts = [mesh.vertex_position(v) for v in mesh.face_vertices(f)]
        return (sum(p[2] for p in pts) / len(pts), -int(f))

    return max((f for f in mesh.all_face_ids() if len(mesh.face_vertices(f)) == 4), key=key)


def _select(app, mode, ids):
    from core import SelectionMode

    sel = app.selection
    sel.mode = getattr(SelectionMode, mode)
    sel.clear()
    sel.add(set(ids))
    app.viewport.on_selection_changed()


def _run_op(app, op: str) -> float:
    """One operation through the app's keys; returns the ms of its own call (the Knife: Enter; Extrude:
    the whole hold-drag-release gesture). Raises when it did not push exactly one history entry."""
    mesh = app.scene.mesh
    face = _front_quad(mesh)
    edge = mesh.face_edges(face)[0]
    history = len(app.history)
    if op == "knife":
        # The session's clicks go to the tool directly (on small faces a screen click would snap to a
        # vertex); Enter then runs the app's commit: resolver, Core, check, history, residue, sync.
        from viewport.derived import triangulate_mesh_face

        edges = mesh.face_edges(face)
        centres = [tuple(sum(mesh.vertex_position(v)[k] for v in tri) / 3.0 for k in range(3))
                   for tri in triangulate_mesh_face(mesh, face)]
        app.selection.clear()
        app.key_press(_key("c"))
        knife = app._knife.tool
        targets = [{"kind": "edge", "edge_id": edges[0], "t": 0.4}]
        targets += [{"kind": "face", "face_id": face, "position": c, "distance_px": 100.0} for c in centres]
        targets.append({"kind": "edge", "edge_id": edges[2], "t": 0.6})
        for target in targets:
            if not knife.click(target):
                raise RuntimeError(f"knife: click refused ({knife.last_refusal if hasattr(knife, 'last_refusal') else target})")
        t0 = time.perf_counter()
        app.key_press(_key("enter"))
    elif op == "extrude":
        _select(app, "FACE", {face})
        t = _key("t")
        t0 = time.perf_counter()
        app.key_press(t)
        for i in range(6):
            app.pointer_motion(400 + 3 * i, 300 - 2 * i, 3.0, -2.0)
        app.key_release(t)
    else:
        _select(app, "EDGE", {edge})
        t0 = time.perf_counter()
        app.dispatch_command("LoopInsert" if op == "loop insert" else "Collapse")
    elapsed = (time.perf_counter() - t0) * 1000.0
    if len(app.history) != history + 1:
        raise RuntimeError(f"{op}: {app.status_message}")
    return elapsed


def topology_rows(app, reps: int) -> dict:
    """op -> (Stats of the call, Stats of the frame after); each run undone (Undo not timed). The cursor
    is over the viewport first, as in use: a commit then refreshes the hover with a GPU pick of the new
    topology, which is part of the call (≈ 20 ms on head in the container); without a cursor that pick
    is skipped and the rows are not comparable."""
    app.pointer_motion(WIDTH / 2, HEIGHT / 2, 0.0, 0.0)
    out = {}
    for op in TOPOLOGY_OPS:
        calls, frames = [], []
        for _ in range(reps):
            calls.append(_run_op(app, op))
            frames.append(sum(frame(app)))
            app.key_press(_key("z", "ctrl"))
            frame(app)
        out[op] = (Stats.of(calls), Stats.of(frames))
    return out


# -- Phase 4: weight steps with several targets, with and without SubD ---------------------------------


def phase4_rows(path: Path, steps: int, counts, subd: bool) -> list[str]:
    """Per target count and occupancy: a fresh app, `count` targets (each a bump on its own region, or on
    every point), every target but the current one dialled in at 50 %, then the hold-N drag of the current
    one (`weight_rows`) - without SubD and, when `subd`, with the SubD preview on (level 2, the stage chain
    morph -> SubD). A level the preview refuses (gollum_20k: > 25,000 faces already at level 1) is reported."""
    lines = []
    for count in counts:
        for occupancy in OCCUPANCIES:
            window, app = build_app(path)
            for _ in range(count):
                app.key_press(_key("n", "ctrl"))
            lids = app.scene.mesh.point_layer_ids()
            stored = sum(fill_target(app, occupancy, lid, rank) for rank, lid in enumerate(lids))
            for lid in lids[:-1]:
                app.set_morph_weight(50, lid)
            frame(app)
            label = f"{path.stem:<26} {len(app.scene.mesh.all_vertex_ids()):>6} V  {count:>2} target{'s' if count > 1 else ' '} x {occupancy:>3} % ({stored:>7})"
            for with_subd in (False, True) if subd else (False,):
                if with_subd:
                    if not app.subdivision.set_view("cage") or (frame(app) and app.subdivision.provider.surface_mesh is None):
                        lines.append(f"{label}  + SubD L{app.subdivision.level}: refused ({app.status_message})")
                        continue
                step, draw, first = weight_rows(app, steps)
                verdict = "ok" if step.p95 <= THRESHOLD_P95_MS else "OVER"
                what = f"+ SubD L{app.subdivision.level}" if with_subd else "no SubD  "
                lines.append(f"{label}  {what}  weight step {step.text()}  [{verdict}]  (draw p50 {draw.p50:.2f})")
            window.close()
    return lines


# -- Phase 4: memory of many targets (no window) --------------------------------------------------


def _support(mesh, occupancy: int, rng) -> list:
    """`occupancy` % of the points, a contiguous patch around a random point (a facial target is local)."""
    ids = mesh.all_vertex_ids()
    if occupancy >= 100:
        return ids
    seed = mesh.vertex_position(rng.choice(ids))
    ordered = sorted(ids, key=lambda v: math.dist(mesh.vertex_position(v), seed))
    return ordered[: max(1, len(ids) * occupancy // 100)]


def _traced() -> int:
    gc.collect()
    return tracemalloc.get_traced_memory()[0]


def memory_rows(path: Path) -> list[str]:
    from core import PointLayerInfo
    from core.operations import record_mesh_change
    from mirai.scene_factory import build_core_scene_from_obj

    mib = 1024.0 * 1024.0
    lines = []
    for count in MEMORY_COUNTS:
        for occupancy in OCCUPANCIES:
            mesh = build_core_scene_from_obj(path).mesh
            rng = random.Random(count * 1000 + occupancy)
            supports = [_support(mesh, occupancy, rng) for _ in range(count)]
            tracemalloc.start()
            before = _traced()
            lids = []
            for k, support in enumerate(supports):
                lid = mesh.add_point_layer(PointLayerInfo(f"T{k}"))
                lids.append(lid)
                for v in support:
                    mesh.set_layer_value(lid, v, (rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)))
            held = _traced() - before
            tracemalloc.stop()  # timings untraced (tracing slows Python allocations several-fold)
            # a per-element write of one dense target under one recording (the editing view's commit, an import)
            values = [(v, (rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))) for v in mesh.all_vertex_ids()]
            t0 = time.perf_counter()
            delta, _ = record_mesh_change(mesh, lambda: [mesh.set_layer_value(lids[0], v, d) for v, d in values] and None)
            write_ms = (time.perf_counter() - t0) * 1000.0
            del delta, values
            # the bulk frame change (Apply transform) of every target under one recording + five watches
            watches = [mesh.watch() for _ in range(5)]
            rotate = ((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
            t0 = time.perf_counter()
            change = mesh.begin_change()
            mesh.map_vector_layers(rotate)
            delta = mesh.end_change(change)
            bulk_ms = (time.perf_counter() - t0) * 1000.0
            t0 = time.perf_counter()
            mesh.apply_delta(delta, reverse=True)
            undo_ms = (time.perf_counter() - t0) * 1000.0
            del delta
            for watch in watches:
                watch.take()
            tracemalloc.start()
            base = _traced()
            tracemalloc.reset_peak()
            change = mesh.begin_change()
            mesh.map_vector_layers(rotate)
            delta = mesh.end_change(change)
            peak = tracemalloc.get_traced_memory()[1] - base
            kept = _traced() - base
            tracemalloc.stop()
            records = sum(len(r) for r in delta.layer_values.values())
            for watch in watches:
                watch.close()
            stored = sum(len(s) for s in supports)
            lines.append(
                f"{path.stem:<12} {len(mesh.all_vertex_ids()):>6} V  {count:>2} targets x {occupancy:>3} %"
                f" ({stored:>8} values): held {held / mib:7.1f} MiB | one dense target written, 1 recording"
                f" {write_ms:7.1f} ms | bulk map {bulk_ms:7.1f} ms, peak {peak / mib:6.1f} MiB, kept {kept / mib:6.1f} MiB,"
                f" {len(delta.layer_whole)} whole + {records} per-element records | undo {undo_ms:6.1f} ms"
            )
            del mesh, delta, change
            gc.collect()
    return lines


# -- AD-028: pose steps of a skinned jaw-like region ---------------------------------------------------------


def rig_region(app, share: int) -> int:
    """The jaw-like rig (AD-028 §5.4's region rule): the lowest-Y `share` % of the points weighted - the lower 70 %
    of them fully to the jaw bone, the upper 30 % half jaw, half its child bone - written through the host entry
    in one step; the jaw from above the region's centre down to it, the child below. Returns the weighted count."""
    from core import PointLayerInfo
    from core.mesh import LayerKind
    from core.rig import Rig

    mesh = app.scene.mesh
    ids = sorted(mesh.all_vertex_ids(), key=lambda v: (mesh.vertex_position(v)[1], int(v)))
    region = ids[: max(1, len(ids) * share // 100)]
    full = len(region) * 70 // 100
    pts = [mesh.vertex_position(v) for v in region]
    centre = tuple(sum(p[i] for p in pts) / len(pts) for i in range(3))
    top = max(p[1] for p in pts)
    low = min(p[1] for p in pts)
    span = max(top - low, 1e-3)
    rig, jaw = Rig().with_new_bone("Jaw", (centre[0], top + 0.3 * span, centre[2]), centre)
    rig, tip = rig.with_new_bone("Tip", centre, (centre[0], low, centre[2] + 0.2 * span), parent=jaw)
    app.scene.rig = rig

    def write():
        lid = mesh.add_point_layer(PointLayerInfo("Skin", LayerKind.WEIGHTS))
        for i, v in enumerate(region):
            mesh.set_layer_value(lid, v, ((int(jaw), 1.0),) if i < full else ((int(jaw), 0.5), (int(tip), 0.5)))

    app.apply_mesh_change("probe weights", lambda: write() or set())
    app._skeleton.current = jaw
    return len(region)


def pose_rows(app, steps: int) -> Stats:
    """`steps` pose steps: pose mode, E held (the dial about the view axis from a point right of the jaw's head),
    one mouse move each (back and forth) + the frame."""
    app.pointer_motion(560, 300, 0.0, 0.0)
    app.key_press(_key("5"))
    e = _key("e")
    app.key_press(e)
    app.pointer_motion(560, 296, 0.0, -4.0)
    frame(app)
    samples = []
    for i in range(steps):
        dy = -4.0 if (i // 20) % 2 == 0 else 4.0
        t0 = time.perf_counter()
        app.pointer_motion(560, 296, 0.0, dy)
        _, draw = frame(app)
        samples.append((time.perf_counter() - t0) * 1000.0 - draw)
    app.key_release(e)
    if not app.posed:
        raise RuntimeError(f"pose rows: not posed ({app.status_message})")
    app.key_press(_key("6"))  # rest
    app.key_press(_key("5"))  # pose mode off
    frame(app)
    return Stats.of(samples)


def skin_rows(path: Path, steps: int) -> list[str]:
    lines = []
    for share in SKIN_REGIONS:
        for variant in SKIN_VARIANTS:
            window, app = build_app(path)
            count = rig_region(app, share)
            if variant == "morph 60 %":
                app.key_press(_key("n", "ctrl"))
                fill_target(app, 15, app.morph_current_target)
                app.set_morph_weight(60)
            elif variant == "SubD L2":
                if not app.subdivision.set_view("cage") or app.subdivision.level != 2:  # level 2 = the default
                    lines.append(f"{path.stem:<26} region {share:>3} % SubD L2: refused ({app.status_message})")
                    window.close()
                    continue
                frame(app)
                if app.subdivision.provider.surface_mesh is None:
                    lines.append(f"{path.stem:<26} region {share:>3} % SubD L2: refused ({app.status_message})")
                    window.close()
                    continue
            frame(app)
            step = pose_rows(app, steps)
            verdict = "ok" if step.p95 <= THRESHOLD_P95_MS else "OVER"
            lines.append(
                f"{path.stem:<26} {len(app.scene.mesh.all_vertex_ids()):>6} V  region {share:>3} % ({count:>6})"
                f"  {variant:<10}  pose step {step.text()}  [{verdict}]"
            )
            window.close()
    return lines


def _header(args) -> list[str]:
    from pyglet.gl import gl_info

    lines = machine_info(gl_info.get_version_string(), gl_info.get_renderer())
    if args.only_skin:
        lines.append(f"Skin probe (AD-028 §5.4), {args.steps} pose steps per row; bar {THRESHOLD_P95_MS} ms p95")
    elif args.only_lids:
        lines.append(f"Lid probe (AD-043 §7.3), {args.steps} slider steps per row; bar {THRESHOLD_P95_MS} ms p95 incl. draw")
    elif args.only_jaw:
        lines.append(f"Jaw probe (AD-044 §11), {args.steps} steps per row; bar {THRESHOLD_P95_MS} ms p95 incl. draw")
    elif args.only_rest_cross:
        lines.append(f"Rest-cross probe (animation audit C1, 2026-12-05), {args.steps} posed steps, {args.reps} transitions"
                     f" / playback loops per row; bars {THRESHOLD_P95_MS} ms (step), {PLAYBACK_P95_MS} ms (24 fps) incl. draw")
    elif args.only_gaze:
        lines.append(f"Gaze probe (AD-048 §7.4), {args.steps} steps per row, {args.reps} clock loops; bars {THRESHOLD_P95_MS} ms"
                     f" (pad / camera step), {PLAYBACK_P95_MS} ms (24 fps) incl. draw; acceptance rebuilt 0")
    elif args.only_posed_view:
        lines.append(f"Posed view probe (AD-045 §7), {args.reps} strokes per row, {args.steps} jaw steps per row;"
                     f" bar {THRESHOLD_P95_MS} ms p95 incl. draw for the steps")
    else:
        lines.append(f"Morph probe (AD-025 Phases 3, 4 and 5), {args.steps} weight steps per row; bar {THRESHOLD_P95_MS} ms p95;"
                     f" {args.reps} runs per topology row")
    return lines


def picking_rows(path: Path, steps: int) -> list[str]:
    """§15 rows (module docstring, `picking`)."""
    from core import SelectionMode

    window, app = build_app(path)
    name, count = path.stem, len(app.scene.mesh.all_vertex_ids())
    app.key_press(_key("n", "ctrl"))
    fill_target(app, 100)
    lines = []
    cursors = [(250 + (i % 12) * 25.0, 200 + (i // 12) * 20.0) for i in range(120)]
    for weight in (0, 60):
        app.set_morph_weight(weight)
        frame(app)
        cells = []
        for mode in (SelectionMode.VERTEX, SelectionMode.EDGE, SelectionMode.FACE):
            app.selection.mode = mode
            samples = []
            for x, y in cursors:
                t0 = time.perf_counter()
                app.pointer_motion(x, y)
                _, draw = frame(app)
                samples.append((time.perf_counter() - t0) * 1000.0 - draw)
            cells.append(f"{mode.name.lower()} {Stats.of(samples).text()}")
        cage = "mix" if app.viewport.cage_mesh is not None else "rest"
        lines.append(f"{name:<26} {count:>6} V  hover at {weight:>2} % ({cage}, GPU {app._gpu_pick_mesh() is not None}): "
                     + " | ".join(cells))
    app.selection.mode = SelectionMode.VERTEX
    app.selection.set(set(grow_region(app.scene.mesh, 40)))
    app.viewport.on_selection_changed()
    step, draw, _ = weight_rows(app, steps)
    verdict = "ok" if step.p95 <= THRESHOLD_P95_MS else "OVER"
    lines.append(f"{name:<26} {count:>6} V  weight step with 40 selected vertices {step.text()}  [{verdict}]"
                 f"  (draw p50 {draw.p50:.2f})")
    window.close()
    return lines


def _open_jaw(app, degrees: float = 30.0) -> None:
    """The jaw bone (the scene's bone 2, else the probe rig's jaw) turned about X: positive opens the mouth."""
    from core import BoneId
    from mirai.skinning import BonePose

    rig = app.scene.rig
    jaw = BoneId(1) if rig.has_bone(BoneId(1)) and len(rig.bones) > 1 else rig.bones[0].id
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    app._skeleton.set_pose({jaw: BonePose(rotation=((1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c)))})
    app._skeleton.current = jaw


def pose_weight_rows(app, steps: int) -> tuple[Stats, Stats]:
    """`steps` hold-8 weight steps of the current bone in the pose (one mouse move each, back and forth) + the frame;
    returns (step, draw)."""
    e = _key("8")
    app.pointer_motion(560, 300, 0.0, 0.0)
    app.key_press(e)
    app.pointer_motion(560, 300, 4.0, 0.0)
    frame(app)
    samples, draws = [], []
    for i in range(steps):
        dx = 4.0 if (i // 20) % 2 == 0 else -4.0
        t0 = time.perf_counter()
        app.pointer_motion(560, 300, dx, 0.0)
        _, draw = frame(app)
        samples.append((time.perf_counter() - t0) * 1000.0 - draw)
        draws.append(draw)
    app.key_release(e)
    return Stats.of(samples), Stats.of(draws)


def pose_picking_rows(path: Path, steps: int, zero_morph: bool = False) -> list[str]:
    """§16 rows (module docstring, `pose picking`). `zero_morph`: every morph target of the scene at 0 %, so the
    rest rows are the plain edit mesh (no mix as cage)."""
    from core import SelectionMode
    from mirai.morph_targets import morph_target_ids

    window, app = build_app(path)
    name, count = path.stem, len(app.scene.mesh.all_vertex_ids())
    if app.scene.rig is None:
        rig_region(app, 15)
    if zero_morph:
        for lid in morph_target_ids(app.scene.mesh):
            app.set_morph_weight(0, lid)
        name += " (morph 0 %)"
    else:
        name += " (as saved)"
    lines = []
    cursors = [(250 + (i % 12) * 25.0, 200 + (i // 12) * 20.0) for i in range(120)]

    def hover(label: str) -> None:
        frame(app)
        cells = []
        for mode in (SelectionMode.VERTEX, SelectionMode.EDGE, SelectionMode.FACE):
            app.selection.mode = mode
            samples = []
            for x, y in cursors:
                t0 = time.perf_counter()
                app.pointer_motion(x, y)
                _, draw = frame(app)
                samples.append((time.perf_counter() - t0) * 1000.0 - draw)
            cells.append(f"{mode.name.lower()} {Stats.of(samples).text()}")
        cage = "rest" if app.viewport.cage_mesh is None else "posed" if app.posed else "mix"
        lines.append(f"{name:<26} {count:>6} V  hover {label} ({cage}, GPU {app._gpu_pick_mesh() is not None}): "
                     + " | ".join(cells))

    hover("at rest")
    _open_jaw(app)
    hover("jaw open")
    app._skeleton.set_pose({})
    frame(app)
    app.selection.mode = SelectionMode.VERTEX
    for selected in (0, 40):
        if selected:
            app.selection.set(set(grow_region(app.scene.mesh, selected)))
            app.viewport.on_selection_changed()
        step = pose_rows(app, steps)
        verdict = "ok" if step.p95 <= THRESHOLD_P95_MS else "OVER"
        lines.append(f"{name:<26} {count:>6} V  pose step, {selected:>2} selected {step.text()}  [{verdict}]")
    _open_jaw(app)
    frame(app)
    step, draw = pose_weight_rows(app, steps)
    verdict = "ok" if step.p95 <= THRESHOLD_P95_MS else "OVER"
    lines.append(f"{name:<26} {count:>6} V  weight step in the pose, 40 selected {step.text()}  [{verdict}]"
                 f"  (draw p50 {draw.p50:.2f})")
    window.close()
    return lines


def _probe_lid_setup(app) -> str:
    """The scene's lid controls as saved; without any, a probe setup through the `Application` API (module docstring)."""
    from mirai import lid_controls as lc
    from mirai.skinning import BonePose

    rig = app.scene.rig
    if rig.lid_controls:
        return "as saved"
    ids = {b.name: b.id for b in rig.bones}
    eye, up, lo = ids["Bone_Auge_Links"], ids["Bone_Upper_Lid_Left"], ids["Bone_Lower_Lid_Left"]
    ok = app.assign_lid_bones(eye, up, lo)
    app._skeleton.set_pose({up: BonePose(rotation=lc.rodrigues((1.0, 0.0, 0.0), math.radians(38.0))),
                            lo: BonePose(rotation=lc.rodrigues((-1.0, 0.0, 0.0), math.radians(9.0)))})
    ok = ok and app.capture_lid_closed(eye) and app.mirror_lid_control(eye)
    if not ok:
        raise SystemExit(f"lid probe setup refused: {app.status_message}")
    app.set_lid_value((eye, "blink"), 0)
    return "probe setup: upper 38 deg, lower 9 deg, mirrored"


def lid_rows(path: Path, steps: int) -> list[str]:
    """AD-043 §7.3 rows (module docstring, `lids`)."""
    from mirai import lid_controls as lc

    window, app = build_app(path)
    name, count = path.stem, len(app.scene.mesh.all_vertex_ids())
    setup = _probe_lid_setup(app)
    left = next(c for c in app.scene.rig.lid_controls if lc.side_label(app.scene.rig, c.eye) == "L")
    sweep = list(range(2, 101, 2)) + list(range(98, 1, -2))
    lines = [f"{name:<26} {count:>6} V  lid controls: {setup}"]
    for label, slot in (("Oberlid L", (left.eye, "upper")), ("Blinzeln L", (left.eye, "blink")), ("Blinzeln", lc.BLINK)):
        app.set_lid_value(slot, 0, quiet=True)
        frame(app)
        rest = {v: app.scene.mesh.vertex_position(v) for v in app.scene.mesh.all_vertex_ids()}
        samples, draws, totals = [], [], []
        for i in range(steps):
            t0 = time.perf_counter()
            app.set_lid_value(slot, sweep[i % len(sweep)], quiet=True)
            _, draw = frame(app)
            total = (time.perf_counter() - t0) * 1000.0
            samples.append(total - draw)
            draws.append(draw)
            totals.append(total)
        app.set_lid_value(slot, 100, quiet=True)
        frame(app)
        surface = app.skin.provider.surface_mesh
        moved = 0 if surface is None else sum(
            1 for v, p in rest.items() if math.dist(surface.vertex_position(v), p) > 1e-9)
        app.set_lid_value(slot, 0, quiet=True)
        frame(app)
        step, draw, total = Stats.of(samples), Stats.of(draws), Stats.of(totals)
        verdict = "ok" if total.p95 <= THRESHOLD_P95_MS else "OVER"
        lines.append(f"{name:<26} {label:<10} ({moved:>4} points moved)  step {step.text()}  | draw p50 {draw.p50:6.2f}"
                     f" p95 {draw.p95:6.2f}  | step + draw p95 {total.p95:6.2f}  [{verdict}]")
    window.close()
    return lines


def _probe_jaw_setup(app, bone_name: str = "Kiefer") -> tuple:
    """The scene's jaw control as saved; without one, a probe setup through the `Application` API (module docstring)."""
    from core.rig import rest_frame
    from mirai import lid_controls as lc
    from mirai.skinning import BonePose

    rig = app.scene.rig
    if rig.jaw_controls:
        return rig.jaw_controls[0].bone, "as saved"
    jaw = next(b.id for b in rig.bones if b.name == bone_name)
    rb, _ = rest_frame(rig.bone(jaw))
    world = (0.0, -0.012, 0.03)
    local = tuple(sum(rb[k][i] * world[k] for k in range(3)) for i in range(3))  # R_b^T * world
    ok = app.assign_jaw_bone(jaw)
    app._skeleton.set_pose({jaw: BonePose(rotation=lc.rodrigues((1.0, 0.0, 0.0), math.radians(23.0)), translation=local)})
    if not (ok and app.capture_jaw_open(jaw)):
        raise SystemExit(f"jaw probe setup refused: {app.status_message}")
    app.set_jaw_value(jaw, 0)
    return jaw, "probe setup: 23 deg, slide 0.012 down / 0.03 forward"


def jaw_rows(path: Path, steps: int) -> list[str]:
    """AD-044 §11 rows (module docstring, `jaw`)."""
    window, app = build_app(path)
    name, count = path.stem, len(app.scene.mesh.all_vertex_ids())
    jaw, setup = _probe_jaw_setup(app)
    sweep = list(range(2, 101, 2)) + list(range(98, 1, -2))
    curve_sweep = list(range(0, 101, 2)) + list(range(98, 0, -2))
    lines = [f"{name:<26} {count:>6} V  jaw control: {setup}"]

    def opening(i):
        app.set_jaw_value(jaw, sweep[i % len(sweep)], quiet=True)

    def curve(i):
        app.preview_jaw_curve(jaw, curve_sweep[i % len(curve_sweep)] / 100.0)

    for label, start, step_fn in (("Oeffnen", 0, opening), ("Gleit-Verlauf", 70, curve)):
        app.set_jaw_value(jaw, 0, quiet=True)
        frame(app)
        rest = {v: app.scene.mesh.vertex_position(v) for v in app.scene.mesh.all_vertex_ids()}
        app.set_jaw_value(jaw, start, quiet=True)
        frame(app)
        samples, draws, totals = [], [], []
        for i in range(steps):
            t0 = time.perf_counter()
            step_fn(i)
            _, draw = frame(app)
            total = (time.perf_counter() - t0) * 1000.0
            samples.append(total - draw)
            draws.append(draw)
            totals.append(total)
        app.preview_jaw_curve(jaw, None)
        app.set_jaw_value(jaw, 100, quiet=True)
        frame(app)
        surface = app.skin.provider.surface_mesh
        moved = 0 if surface is None else sum(
            1 for v, p in rest.items() if math.dist(surface.vertex_position(v), p) > 1e-9)
        app.set_jaw_value(jaw, 0, quiet=True)
        frame(app)
        step, draw, total = Stats.of(samples), Stats.of(draws), Stats.of(totals)
        verdict = "ok" if total.p95 <= THRESHOLD_P95_MS else "OVER"
        lines.append(f"{name:<26} {label:<13} ({moved:>4} points moved)  step {step.text()}  | draw p50 {draw.p50:6.2f}"
                     f" p95 {draw.p95:6.2f}  | step + draw p95 {total.p95:6.2f}  [{verdict}]")
    window.close()
    return lines


def _surface_render_meshes(app) -> set:
    """Ids of the skin stage's surface `RenderMesh` objects now (the edit surface and every entry surface)."""
    vp = app.viewport
    meshes = list(vp.entry_surface_render_meshes.values())
    if vp.surface_render_mesh is not None:
        meshes.append(vp.surface_render_mesh)
    return {id(rm) for rm in meshes}


def _chain_names(app) -> str:
    """The surface chain's wanted stages now (`morph`, `skin`, `subd`; AD-046 C1 finding 4: which provider rebuilt)."""
    names = {id(app.morph.provider): "morph", id(app.skin.provider): "skin", id(app.subdivision.provider): "subd"}
    return "+".join(names.get(id(stage), "?") for stage in app.surface_chain.active()) or "none"


def _rebuilt_by(app, before_edit, before_entries) -> list[str]:
    """Which surface `RenderMesh` objects are new since `before_*`: `edit:<stages>` and / or `entry` (one tag each)."""
    vp = app.viewport
    tags = []
    edit = vp.surface_render_mesh
    if edit is not None and id(edit) != before_edit:
        tags.append(f"edit:{_chain_names(app)}")
    if {id(rm) for rm in vp.entry_surface_render_meshes.values()} - before_entries:
        tags.append("entry")
    return tags


def rest_cross_rows(path: Path, steps: int, reps: int) -> list[str]:
    """Animation audit C1 rows (module docstring, `rest cross`)."""
    window, app = build_app(path)
    name, count = path.stem, len(app.scene.mesh.all_vertex_ids())
    if app.scene.rig is None:
        weighted = rig_region(app, 15)
        jaw, setup = _probe_jaw_setup(app, "Jaw")
        setup = f"jaw-like rig, region 15 % ({weighted} points); {setup}"
    else:
        jaw, setup = _probe_jaw_setup(app)
    subd = app.subdivision
    lines = [f"{name:<26} {count:>6} V  jaw control: {setup}",
             f"{name:<26} SubD view {subd.view} level {subd.level}; surface stages at rest {_chain_names(app)}"]
    by: dict[str, list] = {}

    def _parts():
        vp = app.viewport
        edit = vp.surface_render_mesh
        return (None if edit is None else id(edit)), {id(rm) for rm in vp.entry_surface_render_meshes.values()}

    def step(value: int) -> tuple[float, float, float, int]:
        before = _surface_render_meshes(app)
        parts = _parts()
        t0 = time.perf_counter()
        app.set_jaw_value(jaw, value, quiet=True)
        setter = (time.perf_counter() - t0) * 1000.0
        tick, draw = frame(app)
        by.setdefault("row", []).extend(_rebuilt_by(app, *parts))
        return setter, tick, draw, len(_surface_render_meshes(app) - before)

    def clock_step() -> tuple[float, float, float, int]:
        """One app tick of 1/24 s through the animation clock (AD-046 §12.4): the evaluation is inside the tick."""
        from pyglet import gl

        before = _surface_render_meshes(app)
        parts = _parts()
        t0 = time.perf_counter()
        app.update_viewport(1.0 / 24.0)
        mid = time.perf_counter()
        app.viewport.render()
        gl.glFinish()
        tick, draw = (mid - t0) * 1000.0, (time.perf_counter() - mid) * 1000.0
        by.setdefault("row", []).extend(_rebuilt_by(app, *parts))
        return 0.0, tick, draw, len(_surface_render_meshes(app) - before)

    def settle(value: int) -> None:
        app.set_jaw_value(jaw, value, quiet=True)
        frame(app)
        frame(app)

    def row(label: str, samples: list, bar: float) -> str:
        setters, ticks, draws = ([s[i] for s in samples] for i in range(3))
        totals = [s[0] + s[1] + s[2] for s in samples]
        rebuilt = sum(s[3] for s in samples)
        total = Stats.of(totals)
        verdict = "ok" if total.p95 <= bar else "OVER"
        tags = by.pop("row", [])
        who = ", ".join(f"{tag} x{tags.count(tag)}" for tag in sorted(set(tags)))
        return (f"{name:<26} {label:<14} n {len(samples):>4}  setter p50 {Stats.of(setters).p50:6.2f}"
                f"  | tick {Stats.of(ticks).text()}  | draw p50 {Stats.of(draws).p50:6.2f}"
                f"  | total {total.text()}  rebuilt {rebuilt:>3}  [{verdict} {bar:g} ms]" + (f"  by {who}" if who else ""))

    settle(70)
    lines.append(row("posed step", [step(72 if i % 2 == 0 else 70) for i in range(steps)], THRESHOLD_P95_MS))
    up, down = [], []
    for _ in range(reps):
        settle(0)
        up.append(step(70))
        frame(app)
        down.append(step(0))
    lines.append(row("rest->posed", up, PLAYBACK_P95_MS))
    lines.append(row("posed->rest", down, PLAYBACK_P95_MS))
    triangle = list(range(0, 70, 6)) + list(range(69, 0, -6))  # 0 … 66, 69 … 3: 24 frames, one crossing per loop
    settle(0)
    played = [step(v) for _ in range(reps) for v in triangle]
    lines.append(row("playback", played, PLAYBACK_P95_MS))
    settle(0)
    by.pop("row", None)
    # AD-046 §12.4: the same triangle as keys (0 % at 1, 69 % at 12, 0 % at 24, linear), played through the animation
    # clock with the C1 surface hold; the first frame may build the surfaces, every later one must not (`rebuilt 0`)
    from core.animation import Key
    from mirai.animation.channels import jaw_channel

    channel = jaw_channel(jaw)
    for frame_no, value in ((1, 0), (12, 69), (24, 0)):
        app.set_animation_frame(frame_no)
        app.set_jaw_value(jaw, value, quiet=True)
        app.key_jaw_open(jaw)
    track = app.scene.animation.track(channel)
    app.scene.animation = app.scene.animation.with_key(channel, Key(1, 0.0, "linear")).with_key(
        channel, Key(12, track.key_at(12).value, "linear"))
    app.set_animation_settings(fps=24, start=1, end=24, loop=True)
    app.set_animation_frame(1)
    frame(app)
    app.play_animation()
    first = clock_step()
    by.pop("row", None)
    clocked = [clock_step() for _ in range(reps * 24 - 1)]
    app.pause_animation()
    lines.append(row("clock playback", clocked, PLAYBACK_P95_MS)
                 + f"  (first frame: tick {first[1]:.2f} ms, rebuilt {first[3]})")

    def clock_row(label: str) -> str:
        app.set_animation_frame(1)
        frame(app)
        app.play_animation()
        first = clock_step()
        by.pop("row", None)
        samples = [clock_step() for _ in range(reps * 24 - 1)]
        app.pause_animation()
        return row(label, samples, PLAYBACK_P95_MS) + f"  (first frame: tick {first[1]:.2f} ms, rebuilt {first[3]})"

    def linear_keys(channel, values) -> None:
        animation = app.scene.animation
        for frame_no, value in zip((1, 12, 24), values):
            animation = animation.with_key(channel, Key(frame_no, float(value), "linear"))
        app.scene.animation = animation

    # AD-046 §14.3: `clock blink` - the jaw triangle with a keyed `Blinzeln` beside it (0 / 100 / 0 %, the probe's
    # left lid setup: 27 deg about the upper lid's X, captured); only for a scene with the Gollum lid bones
    from mirai import lid_controls as lc
    from mirai.animation.channels import lid_channel, morph_channel
    from mirai.skinning import BonePose

    names = {b.name: b.id for b in app.scene.rig.bones}
    if {"Bone_Auge_Links", "Bone_Upper_Lid_Left"} <= set(names):
        eye, upper = names["Bone_Auge_Links"], names["Bone_Upper_Lid_Left"]
        if app.scene.rig.lid_control(eye) is None:
            app.assign_lid_bones(eye, upper, None)
            app._skeleton.set_pose({upper: BonePose(rotation=lc.rodrigues((1.0, 0.0, 0.0), math.radians(27.0)))})
            app.capture_lid_closed(eye)
            app.set_lid_value(lc.BLINK, 0, quiet=True)
        linear_keys(lid_channel(lc.BLINK), (0, 100, 0))
        by.pop("row", None)
        lines.append(clock_row("clock blink"))
    else:
        lines.append(f"{name:<26} clock blink    skipped: no Gollum lid bones")
    # AD-046 §14.1: `clock morph` - a keyed weight alone (0 / 60 / 0 %, the other tracks removed) through the clock:
    # does a 0 <-> non-zero weight rebuild the morph stage's surface? (`hold morph` on = the §15 hold, off = without)
    from core.animation import Animation

    app._animation.release_hold()
    app.scene.animation = Animation(fps=24.0, start=1, end=24, loop=True)
    app.set_animation_frame(1)
    lid = app.create_morph_target("Probe")
    linear_keys(morph_channel(app.scene.edit_object.id, lid), (0, 60, 0))
    held = app._animation.hold_morph
    by.pop("row", None)
    lines.append(clock_row("clock morph"))
    app._animation.hold_morph = lambda objects: held(frozenset())  # the measurement without the hold
    app._animation.release_hold()
    by.pop("row", None)
    lines.append(clock_row("morph no hold"))
    app._animation.hold_morph = held
    window.close()
    return lines


def _posed_view_commit(app, reps: int) -> tuple[Stats, Stats, int]:
    """`reps` W strokes of the front-most 36 points on the open view: release and the frame after it; each undone."""
    releases, frames, written = [], [], 0
    view = app._morph.view
    for _ in range(reps):
        region = grow_region(app.scene.mesh, 36)
        app.selection.set(set(region))
        app.viewport.on_selection_changed()
        w = _key("w")
        app.key_press(w)
        for i in range(10):
            app.pointer_motion(400 + i, 300, 2.0, 1.0)
        frame(app)
        t0 = time.perf_counter()
        app.key_release(w)
        releases.append((time.perf_counter() - t0) * 1000.0)
        frames.append(frame(app)[0])
        written = view.last_written
        app.key_press(_key("z", "ctrl"))
        frame(app)
    return Stats.of(releases), Stats.of(frames), written


def posed_view_rows(path: Path, steps: int, reps: int) -> list[str]:
    """AD-045 §7 slice 1 rows (module docstring, `posed view`)."""
    from core import SelectionMode
    from mirai.morph_targets import morph_target_ids

    window, app = build_app(path)
    name = path.stem
    jaw, setup = _probe_jaw_setup(app)
    base = app.scene.edit_object
    count = len(base.mesh.all_vertex_ids())
    lids = morph_target_ids(base.mesh)
    app._morph.select_target(lids[0])
    if len(lids) > 1:
        app._morph.set_weight(40, lids[1])
    app.selection.mode = SelectionMode.VERTEX
    lines = [f"{name:<26} {count:>6} V  jaw control: {setup}; {len(lids)} targets, the second at 40 %"]
    for label, opening in (("rest", 0), ("posed", 70)):
        app.set_jaw_value(jaw, opening, quiet=True)
        frame(app)
        t0 = time.perf_counter()
        app.key_press(_key("tab"))
        opened = (time.perf_counter() - t0) * 1000.0
        frame(app)
        posed = app._morph.view.context is not None
        release, after, written = _posed_view_commit(app, reps)
        lines.append(f"{name:<26} view {label:<5} (posed: {posed!s:<5}) Tab {opened:6.1f} ms  W stroke ({written} offsets):"
                     f" release {release.text()}  frame after {after.text()}")
        app.key_press(_key("tab"))
        frame(app)
    sweep = list(range(2, 101, 2)) + list(range(98, 1, -2))
    for label, open_view in (("Oeffnen, view closed", False), ("Oeffnen, posed view", True)):
        app.set_jaw_value(jaw, 70, quiet=True)
        frame(app)
        if open_view:
            app.key_press(_key("tab"))
            frame(app)
        samples, draws, totals = [], [], []
        for i in range(steps):
            t0 = time.perf_counter()
            app.set_jaw_value(jaw, sweep[i % len(sweep)], quiet=True)
            _, draw = frame(app)
            total = (time.perf_counter() - t0) * 1000.0
            samples.append(total - draw)
            draws.append(draw)
            totals.append(total)
        if open_view:
            app.key_press(_key("tab"))
            frame(app)
        step, draw, total = Stats.of(samples), Stats.of(draws), Stats.of(totals)
        verdict = "ok" if total.p95 <= THRESHOLD_P95_MS else "OVER"
        lines.append(f"{name:<26} {label:<22} step {step.text()}  | draw p50 {draw.p50:6.2f} p95 {draw.p95:6.2f}"
                     f"  | step + draw p95 {total.p95:6.2f}  [{verdict}]")
    window.close()
    return lines


def _bump(app, lid, centre, radius: float) -> None:
    """A smooth bump (outward along +Z) of the edit mesh's points within `radius` of `centre` on target `lid`."""
    mesh = app.scene.mesh

    def write():
        for v in mesh.all_vertex_ids():
            r = math.dist(mesh.vertex_position(v), centre) / radius
            if r < 1.0:
                mesh.set_layer_value(lid, v, (0.0, 0.0, 0.004 * (1.0 - r * r) + 1e-6))

    app.apply_mesh_change("probe gaze offsets", lambda: write() or set())


def gaze_rows(path: Path, steps: int, reps: int) -> list[str]:
    """AD-048 §7.4 rows (module docstring, `gaze`)."""
    from pyglet import gl

    from core import MorphDriver
    from core.animation import Key
    from mirai import bone_links, eye_gaze
    from mirai import lid_controls as lc
    from mirai import morph_drivers as md
    from mirai.animation.channels import gaze_channels, jaw_channel, lid_channel

    window, app = build_app(path)
    name, count = path.stem, len(app.scene.mesh.all_vertex_ids())
    lines: list[str] = []

    def tick(advance: float = 0.0) -> tuple[float, float]:
        t0 = time.perf_counter()
        app.update_viewport(advance)
        mid = time.perf_counter()
        app.viewport.render()
        gl.glFinish()
        return (mid - t0) * 1000.0, (time.perf_counter() - mid) * 1000.0

    def measure(label: str, action, n: int, bar: float, advance: float = 0.0) -> str:
        setters, ticks, draws, totals, rebuilt = [], [], [], [], 0
        for i in range(n):
            before = _surface_render_meshes(app)
            t0 = time.perf_counter()
            action(i)
            setter = (time.perf_counter() - t0) * 1000.0
            t, dr = tick(advance)
            rebuilt += len(_surface_render_meshes(app) - before)
            setters.append(setter)
            ticks.append(t)
            draws.append(dr)
            totals.append(setter + t + dr)
        total = Stats.of(totals)
        verdict = "ok" if total.p95 <= bar else "OVER"
        return (f"{name:<26} {label:<17} n {n:>4}  setter p50 {Stats.of(setters).p50:6.2f}  | tick {Stats.of(ticks).text()}"
                f"  | draw p50 {Stats.of(draws).p50:6.2f}  | total {total.text()}  rebuilt {rebuilt:>3}  [{verdict} {bar:g} ms]")

    rig = app.scene.rig
    eyes = {} if rig is None else bone_links.gaze_bones(rig, app._objects.gaze_eyes())
    sweep = [float(y) for y in list(range(-45, 46, 5)) + list(range(40, -41, -5))]
    if len(eyes) >= 2:
        names = {b.name: b.id for b in rig.bones}
        left, right = names["Bone_Auge_Links"], names["Bone_Auge_Rechts"]
        head = app.scene.edit_object
        targets = []
        for label, kind, bone in (("Blick Schlaefe L", md.GAZE_TEMPORAL, left), ("Blick Nase R", md.GAZE_NASAL, right)):
            lid = app.create_morph_target(label)
            centre = eye_gaze.eye_center(eyes[bone])
            _bump(app, lid, centre, 2.5 * eyes[bone].transform.scale)
            app.set_morph_driver(MorphDriver(kind, bone), lid)
            targets.append(lid)
        lines.append(f"{name:<26} {count:>6} V  two gaze correctives on {head.name!r}; posed by the pad: "
                     f"{app.set_eye_gaze_angles(0.0, 0.0) and app.gaze_posed}")
        app.set_eye_gaze_angles(sweep[0], 0.0)
        tick()
        lines.append(measure("gaze pad", lambda i: app.set_eye_gaze_angles(sweep[i % len(sweep)], 0.0),
                             steps, THRESHOLD_P95_MS))
        tongue = next((o for o in app.scene.objects.values() if o.name == "Tongue ZBrush"), None)
        if tongue is not None:
            app._objects.set_edit_object(tongue.id)
            tick()
            lines.append(measure("gaze pad entry", lambda i: app.set_eye_gaze_angles(sweep[i % len(sweep)], 0.0),
                                 steps, THRESHOLD_P95_MS))
            app._objects.set_edit_object(head.id)
        # a camera orbit with a gaze in a pose from the lids (Blinzeln L 50 %, the probe closure of `clock blink`)
        upper = names["Bone_Upper_Lid_Left"]
        if rig.lid_control(left) is None:
            from mirai.skinning import BonePose

            app.assign_lid_bones(left, upper, None)
            app._skeleton.set_pose({upper: BonePose(rotation=lc.rodrigues((1.0, 0.0, 0.0), math.radians(27.0)))})
            app.capture_lid_closed(left)
        app.set_lid_value(lc.BLINK, 50, quiet=True)
        app.set_eye_gaze(mode="camera")
        orbit = [math.radians(a) for a in list(range(-60, 61, 6)) + list(range(54, -55, -6))]
        tick()
        lines.append(measure("gaze camera", lambda i: app.camera.set_view(orbit[i % len(orbit)], 0.1),
                             steps, THRESHOLD_P95_MS))
        app.set_lid_value(lc.BLINK, 0, quiet=True)
        # a keyed gaze with the jaw triangle and Blinzeln through the clock (AD-046 §12.4)
        jaw, _ = _probe_jaw_setup(app)
        from core.animation import Animation

        animation = app.scene.animation or Animation(fps=24.0, start=1, end=24, loop=True)
        yaw, pitch = gaze_channels()
        for frame_no, (g, j, b) in zip((1, 12, 24), ((0.0, 0, 0), (-45.0, 69, 100), (30.0, 0, 0))):
            animation = (animation.with_key(yaw, Key(frame_no, g, "linear")).with_key(pitch, Key(frame_no, 0.0, "linear"))
                         .with_key(jaw_channel(jaw), Key(frame_no, float(j), "linear"))
                         .with_key(lid_channel(lc.BLINK), Key(frame_no, float(b), "linear")))
        app.scene.animation = animation
        app.set_animation_settings(fps=24, start=1, end=24, loop=True)
        app.set_animation_frame(1)
        tick()
        app.play_animation()
        tick(1.0 / 24.0)
        lines.append(measure("clock gaze", lambda i: None, reps * 24 - 1, PLAYBACK_P95_MS, advance=1.0 / 24.0))
        app.pause_animation()
        # AD-048 slice 3: the same clock with the upper lid following the gaze (0.5 up / 0.9 down) and the pitch keyed
        # 0 / -30 / 20° - the lid bone turns every frame, faded by Blinzeln
        app.set_lid_follow(left, "upper", (0.5, 0.9))
        for frame_no, p in zip((1, 12, 24), (0.0, -30.0, 20.0)):
            animation = animation.with_key(pitch, Key(frame_no, p, "linear"))
        app.scene.animation = animation
        app.set_animation_frame(1)
        tick()
        app.play_animation()
        tick(1.0 / 24.0)
        lines.append(measure("clock gaze follow", lambda i: None, reps * 24 - 1, PLAYBACK_P95_MS, advance=1.0 / 24.0))
        app.pause_animation()
    else:
        # the stand-in: a gaze kind on the probe's jaw bone, its angle set per frame (no eyes in this fixture)
        if rig is None:
            rig_region(app, 15)
        jaw, _ = _probe_jaw_setup(app, "Jaw")
        lid = app.create_morph_target("Probe gaze")
        fill_target(app, 15, lid)
        app.set_morph_driver(MorphDriver(md.GAZE_TEMPORAL, jaw), lid)
        state = {"side": 0.0}
        objects = app._objects
        objects.gaze_source = lambda with_angles=True: md.GazeAngles(
            frozenset({jaw}), True, {jaw: (state["side"], 0.0)} if with_angles else {})
        objects.gaze_poses = lambda: True
        sides = [0.0, 0.0, 10.0, 25.0, 40.0, 25.0, 10.0, 0.0, 0.0, 0.0, 0.0, 0.0]  # crosses 0 % every 6 frames

        def drive(i: int) -> None:
            state["side"] = sides[i % len(sides)]
            app._skeleton.show_pose()

        lines.append(f"{name:<26} {count:>6} V  stand-in gaze source on the probe jaw (no eyes); corrective on 15 %")
        drive(2)
        tick()
        lines.append(measure("gaze weight 87.5k", drive, steps, PLAYBACK_P95_MS))
        app.morph.provider.set_gaze_hold(frozenset())
        provider_hold = app.morph.provider.set_gaze_hold
        app.morph.provider.set_gaze_hold = lambda objects_: provider_hold(frozenset())
        lines.append(measure("... no hold", drive, min(steps, 48), PLAYBACK_P95_MS))
    window.close()
    return lines


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.memory:
        assets = args.assets if args.assets != list(DEFAULT_ASSETS) else list(MEMORY_ASSETS)
        lines = [f"Morph probe (AD-025 Phase 4): point-layer memory and journal cost, Python {sys.version.split()[0]}"]
        for path in (resolve_mesh(a) for a in assets):
            lines += memory_rows(path)
        print("\n".join(lines))
        return 0
    if (args.only_lids or args.only_jaw or args.only_posed_view) and args.assets == list(DEFAULT_ASSETS):
        args.assets = [LIDS_ASSET]
    if args.only_rest_cross and args.assets == list(DEFAULT_ASSETS):
        args.assets = list(REST_CROSS_ASSETS)
    if args.only_gaze and args.assets == list(DEFAULT_ASSETS):
        args.assets = list(GAZE_ASSETS)
    paths = [resolve_mesh(a) for a in args.assets]
    lines = []
    if args.only_rest_cross:
        for path in paths:
            rows = rest_cross_rows(path, args.steps, args.reps)
            if not lines:
                lines = _header(args)
            lines += rows
        print("\n".join(lines))
        return 0
    if args.only_gaze:
        for path in paths:
            rows = gaze_rows(path, args.steps, args.reps)
            if not lines:
                lines = _header(args)
            lines += rows
        print("\n".join(lines))
        return 0
    if args.only_posed_view:
        for path in paths:
            rows = posed_view_rows(path, args.steps, args.reps)
            if not lines:
                lines = _header(args)
            lines += rows
        print("\n".join(lines))
        return 0
    if args.only_lids or args.only_jaw:
        for path in paths:
            rows = lid_rows(path, args.steps) if args.only_lids else jaw_rows(path, args.steps)
            if not lines:
                lines = _header(args)
            lines += rows
        print("\n".join(lines))
        return 0
    if args.only_skin:
        for path in paths:
            rows = skin_rows(path, args.steps)
            if not lines:
                lines = _header(args)
            lines += rows
        print("\n".join(lines))
        return 0
    if args.only_pose_picking:
        for path in paths:
            rows = pose_picking_rows(path, args.steps) + pose_picking_rows(path, args.steps, zero_morph=True)
            if not lines:
                lines = _header(args)
            lines += rows
        print("\n".join(lines))
        return 0
    if args.only_picking:
        for path in paths:
            rows = picking_rows(path, args.steps)
            if not lines:
                lines = _header(args)
            lines += rows
        print("\n".join(lines))
        return 0
    if args.only_phase4:
        for path in paths:
            rows = phase4_rows(path, args.steps, args.targets, not args.no_subd)
            if not lines:
                lines = _header(args)
            lines += rows
        print("\n".join(lines))
        return 0
    for path in paths:
        window, app = build_app(path)
        if not lines:
            lines = _header(args)
        count = len(app.scene.mesh.all_vertex_ids())
        plain = topology_rows(app, args.reps)
        app.key_press(_key("n", "ctrl"))
        for occupancy in () if args.only_topology else OCCUPANCIES:
            stored = fill_target(app, occupancy)
            step, draw, first = weight_rows(app, args.steps)
            verdict = "ok" if step.p95 <= THRESHOLD_P95_MS else "OVER"
            lines.append(
                f"{path.stem:<26} {count:>6} V  offsets {occupancy:>3} % ({stored:>6})  weight step {step.text()}"
                f"  [{verdict}]  (draw p50 {draw.p50:.2f})  first show {first:.1f} ms"
            )
        if not args.only_topology:
            lines.append(f"{path.stem:<26} tap N 0 % -> 60 %: {ab_row(app).text()}")
            release, after = view_commit_row(app)
            lines.append(f"{path.stem:<26} view commit (36 points): release {release.text()}  frame after {after.text()}")
            lines.append(f"{path.stem:<26} apply transform with one target: {apply_row(app):.1f} ms")
            lines += phase4_rows(path, args.steps, args.targets, not args.no_subd)
        stored = fill_target(app, 100)
        app.set_morph_weight(60)
        frame(app)
        layered = topology_rows(app, args.reps)
        for op in TOPOLOGY_OPS:
            (c0, f0), (c1, f1) = plain[op], layered[op]
            lines.append(
                f"{path.stem:<26} {op:<11} no target: call {c0.text()} frame {f0.p50:.1f}"
                f" | one target ({stored} offsets, 60 %): call {c1.text()} frame {f1.p50:.1f}"
            )
        window.close()
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
