"""AD-053 §13 slice 2 (the room through `Application`, headless) on `scenes/Gollum_Head_09_angry_test.mirai.json`:
the batch proposal becomes point layers and `character_set` entries in one Undo step; a re-run overwrites an
untouched `proposed` entry; `kept` survives a re-run; an entry edited outside „behalten“ is promoted to `artist`
and left alone; „Vorschlag übernehmen“ overwrites a protected entry explicitly; binding an existing target by hand;
the „nur Topologie geändert“ group's one confirmation.

Duplicates `test_face_map_room.built`'s module-scoped build (a fixture is not shared across test modules): the full
build runs once more here (~15 s). Synthetic performer data only (`tests.performer_support`)."""

from __future__ import annotations

import time
from dataclasses import replace
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401
from core import PointLayerInfo
from core.ids import LayerId, VertexId
from mirai import character_propose as cp
from mirai import face_mapping as fm
from mirai import face_mapping_files as fmf
from mirai.application import Application
from mirai.controllers import face_map_room as fr
from mirai.interaction.input import Input
from mirai.media.face_mesh import load_face_mesh
from mirai.performer import profile as pf
from tests import performer_support as ps

ROOT = Path(__file__).resolve().parents[1]
SCENE = ROOT / "scenes" / "Gollum_Head_09_angry_test.mirai.json"
HEAD_INDEX = 7  # the head's place in the file's object list (file id 9), as in test_face_map_room.py

pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum Head_09 scene is not in this checkout")

CTRL_Z = Input("key", "z", frozenset({"ctrl"}))
CTRL_Y = Input("key", "y", frozenset({"ctrl"}))


def _app(path: Path = SCENE) -> Application:
    app = Application()
    app.init_scene("cube")
    app.set_viewport_size(1200, 800)
    app.load_scene("file", scene_path=str(path))
    return app


def _head(app):
    return list(app.scene.objects.values())[HEAD_INDEX]


def _wait(app, timeout=120.0) -> None:
    room = app.face_map
    t0 = time.perf_counter()
    while room.worker.busy or room._pending_propose or room._repropose is not None:
        assert time.perf_counter() - t0 < timeout, "the build did not finish"
        time.sleep(0.02)
        app.update_viewport(1 / 60)
    app.update_viewport(1 / 60)


@pytest.fixture(scope="module")
def built():
    """One proposal + full build on Head_09 through the app: its mapping and cache, reused (no rebuild)."""
    app = _app()
    assert app.open_face_map(), app.status_message
    _wait(app)
    room = app.face_map
    assert room.badge() == fr.BADGE_FULL, app.status_message
    out = {"mapping": room.mapping, "cache": dict(room.document.cache)}
    app.close_face_map()
    app.shutdown()
    return out


@pytest.fixture(scope="module")
def profile_path(tmp_path_factory):
    """A synthetic performer profile saved to disk (every movement picked, AD-053 slice 1 fixtures)."""
    tmp = tmp_path_factory.mktemp("cs_perf")
    path, plan = ps.rom_take(tmp)
    asset = load_face_mesh(path)
    prof = pf.build(ps.picked_draft(plan), asset, rom_sha256=pf.file_sha256(path), display_name="Test")
    return pf.save(prof, tmp / "Test.performer.npz")


def _opened(built, profile_path) -> Application:
    app = _app()
    head = _head(app)
    mapping = replace(built["mapping"], object_id=head.id)
    app.face_map.set_document(fmf.FaceMapDocument(mapping, fmf.OK, cache=dict(built["cache"])))
    assert app.open_face_map(), app.status_message
    room = app.face_map
    assert room.badge() == fr.BADGE_FULL and not room.worker.busy
    assert room.load_performer_profile(profile_path)
    return app


def _steps(app) -> int:
    return len(app.history)


# -- the batch proposal, one Undo step -------------------------------------------------------------------------------


def test_propose_creates_layers_and_entries_in_one_undo_step(built, profile_path):
    app = _opened(built, profile_path)
    room = app.face_map
    mesh = app.scene.mesh
    before = _steps(app)
    assert room.propose_character_set(("mouthSmileLeft", "browInnerUp"))
    assert _steps(app) == before + 1
    smile = room.mapping.character_set.entry("mouthSmileLeft")
    assert smile is not None and smile.state == fm.PROPOSED and smile.has_proposal
    assert smile.layer_id in [int(x) for x in mesh.point_layer_ids()]
    assert cp.classify(mesh, smile.layer_id, smile) == cp.UNTOUCHED
    assert room.mapping.character_set.entry("browInnerUp") is not None
    assert app.key_press(CTRL_Z)
    assert room.mapping.character_set.entry("mouthSmileLeft") is None
    assert smile.layer_id not in [int(x) for x in mesh.point_layer_ids()]
    assert app.key_press(CTRL_Y)
    assert room.mapping.character_set.entry("mouthSmileLeft").layer_id == smile.layer_id
    app.shutdown()


def test_rerun_overwrites_an_untouched_proposed_entry_in_place(built, profile_path):
    app = _opened(built, profile_path)
    room = app.face_map
    assert room.propose_character_set(("mouthSmileLeft",))
    first = room.mapping.character_set.entry("mouthSmileLeft")
    assert room.propose_character_set(("mouthSmileLeft",))
    second = room.mapping.character_set.entry("mouthSmileLeft")
    assert second.layer_id == first.layer_id and second.proposal_sha256 == first.proposal_sha256
    app.shutdown()


def test_rows_lists_every_picked_name_even_without_an_entry(built, profile_path):
    app = _opened(built, profile_path)
    room = app.face_map
    rows = room.character_rows()
    names = {n for n, _picked, _e, _s in rows}
    assert "mouthSmileLeft" in names and all(e is None for n, _p, e, _s in rows if n != "mouthSmileLeft")
    assert room.propose_character_set(("mouthSmileLeft",))
    picked_row = next(r for r in room.character_rows() if r[0] == "mouthSmileLeft")
    assert picked_row[3] == cp.UNTOUCHED
    app.shutdown()


def test_character_rows_caches_classify_until_something_actually_changes(built, profile_path, monkeypatch):
    """Manu 2026-12-28: the panel crawled after accepting the batch - `classify()` hashes a layer's whole value set,
    and the GUI polls `character_rows()` (and, before this fix, `topology_only_names()` separately) every frame."""
    app = _opened(built, profile_path)
    room = app.face_map
    assert room.propose_character_set(("mouthSmileLeft", "browInnerUp"))
    calls = []
    real_classify = cp.classify

    def counting(*a, **kw):
        calls.append(1)
        return real_classify(*a, **kw)

    monkeypatch.setattr(cp, "classify", counting)
    room.character_rows()
    after_first = len(calls)
    assert after_first > 0
    room.character_rows()
    room.character_rows()
    room.topology_only_names()
    assert len(calls) == after_first, "unchanged rows must not re-hash the layers"
    assert room.keep_character("mouthSmileLeft")
    room.character_rows()
    assert len(calls) > after_first, "a real mutation (here: behalten) must invalidate the cache"
    app.shutdown()


# -- protection: kept / artist survive, a drifted proposal is promoted ------------------------------------------------


def test_kept_entry_survives_a_batch_rerun(built, profile_path):
    app = _opened(built, profile_path)
    room = app.face_map
    assert room.propose_character_set(("mouthSmileLeft",))
    assert room.keep_character("mouthSmileLeft")
    kept = room.mapping.character_set.entry("mouthSmileLeft")
    assert kept.state == fm.KEPT
    assert not room.propose_character_set(("mouthSmileLeft",))  # nothing to do: protected
    assert room.mapping.character_set.entry("mouthSmileLeft") == kept
    app.shutdown()


def test_an_edited_proposed_entry_is_promoted_to_artist_and_left_alone(built, profile_path):
    app = _opened(built, profile_path)
    room = app.face_map
    assert room.propose_character_set(("mouthSmileLeft",))
    entry = room.mapping.character_set.entry("mouthSmileLeft")
    mesh = app.scene.mesh
    lid = LayerId(entry.layer_id)
    vid = entry.proposal_vertex_ids[0]
    mesh.set_layer_value(lid, VertexId(vid), (9.0, 9.0, 9.0))  # simulates an artist edit made outside this room
    assert room.propose_character_set(("mouthSmileLeft",))  # promotes instead of overwriting
    promoted = room.mapping.character_set.entry("mouthSmileLeft")
    assert promoted.state == fm.CHAR_ARTIST
    assert dict(cp.layer_rows(mesh, lid)).get(vid) == (9.0, 9.0, 9.0)  # untouched by the re-run
    app.shutdown()


def test_apply_character_proposal_overwrites_a_protected_entry_explicitly(built, profile_path):
    app = _opened(built, profile_path)
    room = app.face_map
    assert room.propose_character_set(("mouthSmileLeft",))
    assert room.keep_character("mouthSmileLeft")
    before = room.mapping.character_set.entry("mouthSmileLeft")
    assert room.apply_character_proposal("mouthSmileLeft")
    after = room.mapping.character_set.entry("mouthSmileLeft")
    assert after.state == fm.PROPOSED and after.layer_id == before.layer_id
    app.shutdown()


# -- binding an existing target by hand --------------------------------------------------------------------------


def test_bind_existing_character_creates_an_artist_entry_without_a_proposal(built, profile_path):
    app = _opened(built, profile_path)
    room = app.face_map
    mesh = app.scene.mesh
    lid = mesh.add_point_layer(PointLayerInfo("HandSmile"))  # an existing hand-made target (test setup only)
    assert room.bind_existing_character("mouthPucker", int(lid))
    entry = room.mapping.character_set.entry("mouthPucker")
    assert entry.state == fm.CHAR_ARTIST and not entry.has_proposal and entry.layer_name == "HandSmile"
    assert cp.classify(mesh, entry.layer_id, entry) == cp.EDITED  # nothing to compare a hand bind against
    app.shutdown()


# -- "nur Topologie geändert" (AD-053 §5.3) --------------------------------------------------------------------------


def test_topology_only_group_is_confirmed_as_one_action(built, profile_path):
    app = _opened(built, profile_path)
    room = app.face_map
    assert room.propose_character_set(("mouthSmileLeft",))
    entry = room.mapping.character_set.entry("mouthSmileLeft")
    mesh = app.scene.mesh
    lid = LayerId(entry.layer_id)
    new_vid = next(v for v in mesh.all_vertex_ids() if int(v) not in entry.proposal_vertex_ids)
    mesh.set_layer_value(lid, new_vid, (0.01, 0.01, 0.0))  # a Loop Insert's interpolated point (test setup only)
    assert room.topology_only_names() == ("mouthSmileLeft",)
    assert room.confirm_topology_only()
    assert room.topology_only_names() == ()
    confirmed = room.mapping.character_set.entry("mouthSmileLeft")
    assert int(new_vid) in confirmed.proposal_vertex_ids
    assert cp.classify(mesh, lid, confirmed) == cp.UNTOUCHED
    app.shutdown()
