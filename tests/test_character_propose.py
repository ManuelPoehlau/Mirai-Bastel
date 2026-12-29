"""AD-053 §5.3, §13 slice 2 (headless): the batch proposal (`character_propose.propose`, `retargeter.frame` per
performer shape) against the real Head_09 correspondence, and the re-run / protection check
(`character_propose.classify`) against a synthetic point layer - untouched, "nur Topologie geändert" (only gained
vertices, a Loop Insert) and edited (protected). Synthetic performer data only (`tests.performer_support`); no
person, no MediaPipe."""

from __future__ import annotations

import json
import types
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401
from core import PointLayerInfo
from core.ids import VertexId
from core.serialization import scene_from_dict
from mirai import character_propose as cp
from mirai import face_mapping as fm
from mirai import face_mapping_files as fmf
from mirai.controllers import face_map_room as fr
from mirai.face_retarget import canonical
from mirai.face_retarget import retargeter as rt
from mirai.face_retarget.target import target_arrays
from mirai.media.face_mesh import load_face_mesh
from mirai.performer import profile as pf
from mirai.performer.solver import Settings
from tests import performer_support as ps
from tests.subdivision_meshes import cube_mesh

ROOT = Path(__file__).resolve().parent.parent
SCENE = ROOT / "scenes" / "Gollum_Head_09_angry_test.mirai.json"
HEAD = "Gollum_backup_noscale1 ZBrush"


@pytest.fixture(scope="module")
def head09():
    scene = scene_from_dict(json.loads(SCENE.read_text(encoding="utf-8")))
    head = next(o for o in scene.objects.values() if o.name == HEAD)
    target = fr.snapshot(scene, head)
    C, T = canonical.load()
    proposal = rt.propose(target)
    mapping = fm.from_proposal({k: target.vids[r] for k, r in proposal["rows"].items()},
                               {target.vids[r]: target.V[r] for r in proposal["rows"].values()})
    pairs = fr.pair_set(mapping, target.row_of())
    derived = rt.build(target, C, T, pairs, rt.Algorithm(), proposal=proposal)
    return dict(target=target, derived=derived, mapping=mapping)


@pytest.fixture(scope="module")
def profile(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("cp_perf")
    path, plan = ps.rom_take(tmp)
    asset = load_face_mesh(path)
    return pf.build(ps.picked_draft(plan), asset, rom_sha256=pf.file_sha256(path), display_name="Test")


# -- propose (AD-053 §5.3, §13 slice 2) --------------------------------------------------------------------------


def test_propose_builds_one_proposal_per_picked_name_by_default(head09, profile):
    out = cp.propose(head09["derived"], head09["target"], profile)
    assert set(out) == set(profile.picked()) and set(profile.picked())  # the synthetic ROM take picks every name
    one = out["mouthSmileLeft"]
    assert one.expression == "mouthSmileLeft"
    assert one.offsets and all(len(v) == 3 and all(isinstance(c, float) for c in v) for v in one.offsets.values())
    assert one.vertex_ids() == tuple(sorted(one.offsets))
    assert 0.0 <= one.jaw_fraction <= 1.0


def test_propose_names_restricts_the_batch(head09, profile):
    out = cp.propose(head09["derived"], head09["target"], profile, names=("mouthSmileLeft", "browInnerUp"))
    assert set(out) == {"mouthSmileLeft", "browInnerUp"}


def test_propose_is_deterministic_and_hashable(head09, profile):
    a = cp.propose(head09["derived"], head09["target"], profile, names=("mouthSmileLeft",))["mouthSmileLeft"]
    b = cp.propose(head09["derived"], head09["target"], profile, names=("mouthSmileLeft",))["mouthSmileLeft"]
    assert a.content_sha256() == b.content_sha256()
    assert a.offsets == b.offsets


def test_different_expressions_give_different_proposals(head09, profile):
    out = cp.propose(head09["derived"], head09["target"], profile, names=("mouthSmileLeft", "browDownLeft"))
    assert out["mouthSmileLeft"].content_sha256() != out["browDownLeft"].content_sha256()


def test_offsets_sha256_rounds_and_sorts_before_hashing():
    rows_a = [(2, (0.1, 0.0, 0.0)), (1, (0.0, 0.1, 0.0))]
    rows_b = [(1, (0.0, 0.1 + 1e-9, 0.0)), (2, (0.1, 0.0, 0.0))]  # reordered, within rounding
    assert cp.offsets_sha256(rows_a) == cp.offsets_sha256(rows_b)
    assert cp.offsets_sha256(rows_a) != cp.offsets_sha256([(1, (0.0, 0.2, 0.0)), (2, (0.1, 0.0, 0.0))])


# -- classify: re-run / protection (AD-053 §5.3) -----------------------------------------------------------------


def _make_layer(mesh, values: dict, name: str = "T"):
    lid = mesh.add_point_layer(PointLayerInfo(name))
    for vid, value in values.items():
        mesh.set_layer_value(lid, VertexId(int(vid)), value)
    return lid


def _entry_for(mesh, lid, vertex_ids: tuple, state: str = fm.PROPOSED) -> fm.CharacterSetEntry:
    full = cp.layer_sha256(mesh, lid)
    own = cp.layer_sha256(mesh, lid, vertex_ids)
    return fm.CharacterSetEntry("x", int(lid), mesh.point_layer_info(lid).name, state, full, own, "perf",
                                proposal_vertex_ids=tuple(vertex_ids))


def test_classify_untouched_when_the_layer_still_matches_the_proposal():
    mesh = cube_mesh()
    lid = _make_layer(mesh, {0: (0.1, 0.0, 0.0), 1: (0.0, 0.2, 0.0)})
    entry = _entry_for(mesh, lid, (0, 1))
    assert cp.classify(mesh, lid, entry) == cp.UNTOUCHED


def test_classify_topology_only_when_a_loop_insert_only_added_vertices():
    mesh = cube_mesh()
    lid = _make_layer(mesh, {0: (0.1, 0.0, 0.0), 1: (0.0, 0.2, 0.0)})
    entry = _entry_for(mesh, lid, (0, 1))
    mesh.set_layer_value(lid, VertexId(2), (0.05, 0.05, 0.0))  # the interpolated value of a new point
    assert cp.classify(mesh, lid, entry) == cp.TOPOLOGY_ONLY


def test_classify_edited_when_an_original_point_changed():
    mesh = cube_mesh()
    lid = _make_layer(mesh, {0: (0.1, 0.0, 0.0), 1: (0.0, 0.2, 0.0)})
    entry = _entry_for(mesh, lid, (0, 1))
    mesh.set_layer_value(lid, VertexId(0), (0.9, 0.0, 0.0))  # the artist reshaped it
    assert cp.classify(mesh, lid, entry) == cp.EDITED


def test_classify_edited_when_an_original_point_was_reset_to_rest():
    mesh = cube_mesh()
    lid = _make_layer(mesh, {0: (0.1, 0.0, 0.0), 1: (0.0, 0.2, 0.0)})
    entry = _entry_for(mesh, lid, (0, 1))
    mesh.set_layer_value(lid, VertexId(0), (0.0, 0.0, 0.0))  # back to rest: gone from `layer_items`
    assert cp.classify(mesh, lid, entry) == cp.EDITED


def test_classify_edited_without_a_proposal_bound_by_hand():
    mesh = cube_mesh()
    lid = _make_layer(mesh, {0: (0.1, 0.0, 0.0)})
    entry = fm.CharacterSetEntry("x", int(lid), mesh.point_layer_info(lid).name, fm.CHAR_ARTIST)
    assert not entry.has_proposal
    assert cp.classify(mesh, lid, entry) == cp.EDITED


def test_layer_rows_lists_only_stored_values():
    mesh = cube_mesh()
    lid = _make_layer(mesh, {0: (0.1, 0.0, 0.0), 3: (0.0, 0.0, 0.3)})
    assert dict(cp.layer_rows(mesh, lid)) == {0: (0.1, 0.0, 0.0), 3: (0.0, 0.0, 0.3)}


# -- what a proposal was measured from (§21.2) ------------------------------------------------------------------------


def _proposed(profile, name, sha="a" * 64):
    return fm.CharacterSetEntry(name, 1, name, fm.PROPOSED, "b" * 64, "b" * 64, sha, (), performer_pick=cp.pick_of(profile, name))


def test_a_proposal_is_out_of_date_once_another_frame_is_picked(profile):
    entry = _proposed(profile, "mouthSmileLeft")
    assert entry.performer_pick is not None and cp.outdated(entry, profile, "c" * 64) is None  # another profile file,
    # the same picks: still good
    meta = json.loads(json.dumps(profile.meta))
    frame = meta["expressions"]["mouthSmileLeft"]["frame"]
    meta["expressions"]["mouthSmileLeft"]["frame"] = frame + 3
    changed = replace(profile, meta=meta)
    assert cp.outdated(entry, changed) == f"stammt aus Bild {frame}, gewählt ist jetzt Bild {frame + 3}"
    assert cp.outdated(_proposed(profile, "browInnerUp"), changed) is None  # the others keep fitting


def test_an_older_sidecar_without_the_pick_compares_the_whole_profile(profile):
    entry = replace(_proposed(profile, "mouthSmileLeft"), performer_pick=None)
    assert cp.outdated(entry, profile, "a" * 64) is None
    assert "Darsteller-Profil" in cp.outdated(entry, profile, "c" * 64)
    by_hand = fm.CharacterSetEntry("mouthSmileLeft", 1, "x", fm.CHAR_ARTIST)
    assert cp.outdated(by_hand, profile, "c" * 64) is None  # nothing was proposed


def test_the_pick_survives_the_sidecar_and_a_broken_one_is_ignored(profile):
    entry = _proposed(profile, "mouthSmileLeft")
    raw = json.loads(json.dumps(entry.to_dict()))
    assert fm.CharacterSetEntry.from_dict(raw) == entry
    raw["performer_pick"] = {"frame": "x"}
    assert fm.CharacterSetEntry.from_dict(raw).performer_pick is None
    del raw["performer_pick"]
    old = fm.CharacterSetEntry.from_dict(raw)
    assert old.performer_pick is None and "performer_pick" not in old.to_dict()


# -- the session-only Gollum preview (P-12, decided) -------------------------------------------------------------


def _preview_room(mesh, target, mapping, profile, asset, row) -> fr.FaceMapRoom:
    """A `FaceMapRoom` with only what `character_preview_result` touches set up - no `Application`, no session (the
    method reads the scene, the document and the host's face-mesh reference, nothing else)."""
    room = fr.FaceMapRoom.__new__(fr.FaceMapRoom)
    room._init_characters()
    room.character_preview = True
    room.target = target
    room.document = fmf.FaceMapDocument(mapping, fmf.OK)
    room.performer_profile = profile
    room.head = types.SimpleNamespace(mesh=mesh)
    room.services = types.SimpleNamespace(scene=types.SimpleNamespace(rig=None, objects={"H": room.head}))
    room.host = types.SimpleNamespace(face_mesh=lambda: types.SimpleNamespace(asset=asset, index=row),
                                      live_profile=lambda: None, solve_settings=lambda: Settings())
    return room


@pytest.fixture(scope="module")
def smile_take(tmp_path_factory):
    """(asset, plan): the same synthetic ROM take used to build `profile` - at `plan["mouthSmile"]` the smile is
    held, browInnerUp is not."""
    tmp = tmp_path_factory.mktemp("cp_preview")
    path, plan = ps.rom_take(tmp)
    return load_face_mesh(path), plan


def test_character_preview_mixes_bound_targets_by_their_solved_weight(profile, smile_take):
    asset, plan = smile_take
    mesh = cube_mesh()
    smile_lid = _make_layer(mesh, {0: (1.0, 0.0, 0.0)}, "S")
    brow_lid = _make_layer(mesh, {1: (0.0, 1.0, 0.0)}, "B")
    character_set = fm.CharacterSet("arkit-33/1", (
        fm.CharacterSetEntry("mouthSmileLeft", int(smile_lid), "S", fm.PROPOSED, "a" * 64, "a" * 64, "p"),
        fm.CharacterSetEntry("browInnerUp", int(brow_lid), "B", fm.PROPOSED, "b" * 64, "b" * 64, "p"),
    ))
    mapping = fm.FaceMapping(object_id="H").with_character_set(character_set)
    vids = [int(v) for v in mesh.all_vertex_ids()]
    V = np.array([mesh.vertex_position(v) for v in mesh.all_vertex_ids()], dtype=float)
    target = target_arrays(vids, V, [], (), None)
    room = _preview_room(mesh, target, mapping, profile, asset, plan["mouthSmile"])
    shown = room.character_preview_result()
    assert shown is not None and shown.offsets.shape == target.V.shape
    D = shown.offsets
    row_of = target.row_of()
    assert D[row_of[0], 0] > 0.5  # the smile dominates at its own held frame
    assert D[row_of[1], 1] < 0.3  # browInnerUp was not performed there


def test_character_preview_lets_the_stronger_expression_move_a_shared_target(profile, smile_take):
    """§21.3: one target for the left and the right smile - never both on top of each other (as the import)."""
    asset, plan = smile_take
    mesh = cube_mesh()
    lid = _make_layer(mesh, {0: (1.0, 0.0, 0.0)}, "S")
    character_set = fm.CharacterSet("arkit-33/1", tuple(
        fm.CharacterSetEntry(n, int(lid), "S", fm.CHAR_ARTIST) for n in ("mouthSmileLeft", "mouthSmileRight")))
    mapping = fm.FaceMapping(object_id="H").with_character_set(character_set)
    vids = [int(v) for v in mesh.all_vertex_ids()]
    V = np.array([mesh.vertex_position(v) for v in mesh.all_vertex_ids()], dtype=float)
    target = target_arrays(vids, V, [], (), None)
    room = _preview_room(mesh, target, mapping, profile, asset, plan["mouthSmile"])
    moved = room.character_preview_result().offsets[target.row_of()[0], 0]
    weights = room._frame_fit[0]
    assert len(weights) == 2 and moved == pytest.approx(max(weights))


def test_character_preview_is_none_outside_the_preview_or_without_a_take(profile, smile_take):
    asset, plan = smile_take
    mesh = cube_mesh()
    lid = _make_layer(mesh, {0: (1.0, 0.0, 0.0)})
    character_set = fm.CharacterSet("arkit-33/1", (
        fm.CharacterSetEntry("mouthSmileLeft", int(lid), "S", fm.PROPOSED, "a" * 64, "a" * 64, "p"),))
    mapping = fm.FaceMapping(object_id="H").with_character_set(character_set)
    vids = [int(v) for v in mesh.all_vertex_ids()]
    V = np.array([mesh.vertex_position(v) for v in mesh.all_vertex_ids()], dtype=float)
    target = target_arrays(vids, V, [], (), None)
    room = _preview_room(mesh, target, mapping, profile, asset, plan["mouthSmile"])
    room.character_preview = False
    assert room.character_preview_result() is None
    room.character_preview = True
    room.host.face_mesh = lambda: None
    assert room.character_preview_result() is None
