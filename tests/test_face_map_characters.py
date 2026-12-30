"""AD-053 §13 slice 2 (the room through `Application`, headless) on `scenes/Gollum_Head_09_angry_test.mirai.json`:
the batch proposal becomes point layers and `character_set` entries in one Undo step; a re-run overwrites an
untouched `proposed` entry; `kept` survives a re-run; an entry edited outside „behalten“ is promoted to `artist`
and left alone; „Neu holen“ never writes over a protected target (§21.3); binding an existing target by hand, renaming
and unbinding it; proposals out of date after another frame was picked and the one button that fixes them (§21.2); the
preview's jaw, lids and gaze; the „nur Topologie geändert“ group's one confirmation.

Duplicates `test_face_map_room.built`'s module-scoped build (a fixture is not shared across test modules): the full
build runs once more here (~15 s). Synthetic performer data only (`tests.performer_support`)."""

from __future__ import annotations

import json
import time
from dataclasses import replace
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401
from core import LayerKind, MorphDriver, PointLayerInfo
from core.ids import LayerId, VertexId
from gui import face_map_model as fmm
from mirai import character_propose as cp
from mirai import face_mapping as fm
from mirai import morph_drivers as md
from mirai import face_mapping_files as fmf
from mirai.application import Application
from mirai.controllers import face_map_characters as fmc
from mirai.controllers import face_map_room as fr
from mirai.interaction.input import Input
from mirai.media.face_mesh import load_face_mesh
from mirai.performer import profile as pf
from mirai.performer.vocabulary import INDEX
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


def _values(app, layer_id) -> dict:
    return dict(cp.layer_rows(app.scene.mesh, LayerId(int(layer_id))))


def test_neu_holen_never_writes_over_a_kept_target(built, profile_path):
    """§21.3 (2026-12-29): the explicit action used to overwrite it; now the new shape gets a target of its own."""
    app = _opened(built, profile_path)
    room = app.face_map
    assert room.propose_character_set(("mouthSmileLeft",))
    assert room.keep_character("mouthSmileLeft")
    kept = room.mapping.character_set.entry("mouthSmileLeft")
    values, steps = _values(app, kept.layer_id), _steps(app)
    assert room.apply_character_proposal("mouthSmileLeft")
    after = room.mapping.character_set.entry("mouthSmileLeft")
    assert after.state == fm.PROPOSED and after.layer_id != kept.layer_id
    assert after.layer_name == "mouthSmileLeft (2)" and "mouthSmileLeft‹ bleibt" in app.status_message
    assert _values(app, kept.layer_id) == values and _steps(app) == steps + 1
    assert app.key_press(CTRL_Z)
    assert room.mapping.character_set.entry("mouthSmileLeft") == kept
    app.shutdown()


def test_neu_holen_never_writes_over_a_hand_bound_target(built, profile_path):
    """The review's worst find: „Vorschlag übernehmen“ on a hand-assigned target mixed both shapes."""
    app = _opened(built, profile_path)
    room = app.face_map
    lid = app.scene.mesh.add_point_layer(PointLayerInfo("MeinSmile"))
    vid = next(iter(app.scene.mesh.all_vertex_ids()))
    app.scene.mesh.set_layer_value(lid, vid, (1.0, 2.0, 3.0))
    assert room.bind_existing_character("mouthSmileLeft", int(lid))
    assert room.apply_character_proposal("mouthSmileLeft")
    entry = room.mapping.character_set.entry("mouthSmileLeft")
    assert entry.layer_id != int(lid) and _values(app, lid) == {int(vid): (1.0, 2.0, 3.0)}
    app.shutdown()


def test_neu_holen_leaves_nothing_of_the_old_shape_in_an_untouched_proposal(built, profile_path):
    app = _opened(built, profile_path)
    room = app.face_map
    mesh = app.scene.mesh
    assert room.propose_character_set(("mouthSmileLeft",))
    entry = room.mapping.character_set.entry("mouthSmileLeft")
    extra = next(v for v in mesh.all_vertex_ids() if int(v) not in entry.proposal_vertex_ids)
    mesh.set_layer_value(LayerId(entry.layer_id), extra, (0.5, 0.0, 0.0))  # a Loop Insert's point, not in the shape
    assert room.apply_character_proposal("mouthSmileLeft")
    after = room.mapping.character_set.entry("mouthSmileLeft")
    assert after.layer_id == entry.layer_id and int(extra) not in _values(app, after.layer_id)
    assert cp.classify(mesh, after.layer_id, after) == cp.UNTOUCHED
    app.shutdown()


def test_a_deleted_target_is_proposed_again_by_the_batch(built, profile_path):
    app = _opened(built, profile_path)
    room = app.face_map
    assert room.propose_character_set(("mouthSmileLeft",))
    gone = room.mapping.character_set.entry("mouthSmileLeft").layer_id
    app.scene.mesh.remove_point_layer(LayerId(gone))
    room._changed()
    assert next(r[3] for r in room.character_rows() if r[0] == "mouthSmileLeft") == fmc.DEAD
    assert room.propose_character_set()
    assert room.mapping.character_set.entry("mouthSmileLeft").layer_id != gone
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


def test_the_skin_weights_are_no_target(built, profile_path):
    app = _opened(built, profile_path)
    room = app.face_map
    mesh = app.scene.mesh
    skin = next(x for x in mesh.point_layer_ids() if mesh.point_layer_info(x).kind is LayerKind.WEIGHTS)
    names = [name for _lid, name in fmm.character_panel(room).targets]
    assert mesh.point_layer_info(skin).name not in names
    assert not room.bind_existing_character("mouthPucker", int(skin))
    app.shutdown()


def test_unbinding_takes_the_connection_and_leaves_the_target(built, profile_path):
    app = _opened(built, profile_path)
    room = app.face_map
    assert room.propose_character_set(("mouthSmileLeft",))
    entry = room.mapping.character_set.entry("mouthSmileLeft")
    values = _values(app, entry.layer_id)
    assert app.face_map_action("character_unbind", "mouthSmileLeft"), app.status_message
    assert room.mapping.character_set.entry("mouthSmileLeft") is None and _values(app, entry.layer_id) == values
    assert app.key_press(CTRL_Z) and room.mapping.character_set.entry("mouthSmileLeft") == entry
    assert not room.unbind_character("browInnerUp")
    app.shutdown()


def test_a_renamed_target_stays_bound(built, profile_path):
    """It used to drop out of the import without a word."""
    app = _opened(built, profile_path)
    room = app.face_map
    assert room.propose_character_set(("mouthSmileLeft",))
    entry = room.mapping.character_set.entry("mouthSmileLeft")
    app.close_face_map()
    steps = _steps(app)
    assert app._morph.rename_target("Grinsen", LayerId(entry.layer_id)), app.status_message
    assert _steps(app) == steps + 1
    assert room.capture_bindings()[1] == {"mouthSmileLeft": LayerId(entry.layer_id)}
    now = room.mapping.character_set.entry("mouthSmileLeft")
    assert now.layer_name == "Grinsen" and now.state == entry.state and now.proposal_sha256 == entry.proposal_sha256
    assert app.key_press(CTRL_Z)
    assert room.mapping.character_set.entry("mouthSmileLeft") == entry and room.capture_bindings()[1]
    app.shutdown()


def test_a_target_renamed_elsewhere_is_shown_and_connected_again(built, profile_path):
    app = _opened(built, profile_path)
    room = app.face_map
    mesh = app.scene.mesh
    assert room.propose_character_set(("mouthSmileLeft",)) and room.keep_character("mouthSmileLeft")
    entry = room.mapping.character_set.entry("mouthSmileLeft")
    mesh.set_point_layer_info(LayerId(entry.layer_id), PointLayerInfo("Fremd"))  # not through the Morph panel
    room._changed()
    row = next(r for r in fmm.character_panel(room).rows if r.expression == "mouthSmileLeft")
    assert row.can_reconnect and row.word == "umbenannt" and room.capture_bindings()[1] == {}
    assert app.face_map_action("character_reconnect", "mouthSmileLeft")
    now = room.mapping.character_set.entry("mouthSmileLeft")
    assert now == replace(entry, layer_name="Fremd") and len(room.capture_bindings()[1]) == 1
    app.shutdown()


# -- out of date after another frame was picked (§21.2) ----------------------------------------------------------------


def _other_frame(profile_path, tmp_path, name="mouthSmileLeft"):
    """The same profile with another frame - and shape - for `name`, as the performer room builds it after „Hier“."""
    prof = pf.load(profile_path)
    meta = json.loads(json.dumps(prof.meta))
    meta["expressions"][name]["frame"] += 2
    shapes = prof.shapes.copy()
    shapes[INDEX[name]] *= 0.5
    return replace(prof, meta=meta, shapes=shapes, path=None)


def test_a_new_frame_makes_only_its_proposal_out_of_date(built, profile_path, tmp_path):
    app = _opened(built, profile_path)
    room = app.face_map
    assert room.propose_character_set(("mouthSmileLeft", "browInnerUp"))
    assert room.outdated_targets() == {}
    app.performer.profile = _other_frame(profile_path, tmp_path)  # the performer room's profile counts from here on
    assert room.current_profile() is app.performer.profile
    assert list(room.outdated_targets()) == ["mouthSmileLeft"] == list(room.refreshable())
    row = next(r for r in fmm.character_panel(room).rows if r.expression == "mouthSmileLeft")
    assert row.word == "veraltet" and "Bild" in row.tip and row.label == "Lächeln links"
    assert row.tip.encode("latin-1") and row.fetch_tip.encode("latin-1")
    assert room.keep_character("mouthSmileLeft")
    row = next(r for r in fmm.character_panel(room).rows if r.expression == "mouthSmileLeft")
    assert row.word == "Bild geändert" and room.refreshable() == ()  # protected: only told
    assert room.load_performer_profile(profile_path)  # a file loaded here counts until the performer room changes
    assert room.current_profile() is room.performer_profile and room.outdated_targets() == {}
    app.shutdown()


def _refresh(app) -> None:
    assert app.capture_action("refresh_faces"), app.status_message
    t0 = time.perf_counter()
    while app.face_refresh.waiting:
        assert time.perf_counter() - t0 < 120.0
        time.sleep(0.02)
        app.update_viewport(1 / 60)


def test_the_one_button_fetches_the_new_shape_with_the_room_closed(built, profile_path, tmp_path):
    app = _opened(built, profile_path)
    room = app.face_map
    assert room.propose_character_set(("mouthSmileLeft", "browInnerUp"))
    smile, brow = (room.mapping.character_set.entry(n) for n in ("mouthSmileLeft", "browInnerUp"))
    values = _values(app, smile.layer_id)
    app.close_face_map()
    assert not app.capture_action("refresh_faces") and "neuesten Stand" in app.status_message
    app.performer.profile = _other_frame(profile_path, tmp_path)
    assert app.face_refresh.counts() == (1, 0)
    steps = _steps(app)
    _refresh(app)
    assert not app.face_map_open and _steps(app) == steps + 1  # opened for the button, closed again
    now = room.mapping.character_set.entry("mouthSmileLeft")
    assert now.layer_id == smile.layer_id and _values(app, now.layer_id) != values
    assert room.mapping.character_set.entry("browInnerUp") == brow and app.face_refresh.counts() == (0, 0)
    app.shutdown()


def test_the_one_button_leaves_a_sculpted_target_alone_and_the_room_open(built, profile_path, tmp_path):
    app = _opened(built, profile_path)
    room = app.face_map
    assert room.propose_character_set(("mouthSmileLeft",))
    entry = room.mapping.character_set.entry("mouthSmileLeft")
    app.scene.mesh.set_layer_value(LayerId(entry.layer_id), VertexId(entry.proposal_vertex_ids[0]), (9.0, 9.0, 9.0))
    values = _values(app, entry.layer_id)
    app.performer.profile = _other_frame(profile_path, tmp_path)
    _refresh(app)
    assert app.face_map_open and _values(app, entry.layer_id) == values
    assert room.mapping.character_set.entry("mouthSmileLeft").state == fm.CHAR_ARTIST
    assert app.face_refresh.counts() == (0, 0)
    app.shutdown()


def test_another_scene_takes_no_mapping_along(built, profile_path):
    """Two methods called `release` hid the one that drops the document: the old scene's mapping (and an open room)
    stayed behind in the next scene."""
    app = _opened(built, profile_path)
    room = app.face_map
    assert room.propose_character_set(("mouthSmileLeft",))
    app.load_scene("cube")
    assert not app.face_map_open and room.mapping is None and room.derived is None
    assert app.interaction_owner is None and room.outdated_targets() == {} and room.capture_bindings() == (None, {})
    app.shutdown()


# -- the preview on Gollum: jaw, lids and gaze, put back afterwards (P-12) -----------------------------------------------


def test_the_preview_moves_jaw_lids_and_gaze_and_puts_them_back(built, profile_path, tmp_path):
    from tests.test_capture_room import add_eye_columns

    face, _T = ps.canon()
    take = ps.write_take(tmp_path / "offen.facemesh.npz", [face, ps.jaw_open(face, 12.0)], scores=[{}, {}])
    add_eye_columns(take, gaze_x=0.4, closure=0.6)
    app = _opened(built, profile_path)
    room = app.face_map
    assert room.propose_character_set(("mouthSmileLeft",))
    assert app.load_face_mesh(take), app.status_message
    app.face_mesh.index = 1  # the frame with the open mouth
    lids, gaze = app._skeleton.lid_values, app.display.eye_gaze
    assert room.set_character_preview(True)
    assert room.preview_jaw_percent > 10
    assert app._skeleton.lid_values != lids and app.display.eye_gaze != gaze
    control = app.scene.rig.lid_controls[0]
    assert app._skeleton.lid_values.get((control.eye, "blink")) == pytest.approx(100 * (0.6 - 0.1) / 0.75, abs=1.0)
    assert app.eye_gaze_angles()[0] == pytest.approx(35.0 * 0.4, abs=0.5)
    assert room.set_character_preview(False)
    assert app._skeleton.lid_values == lids and app.display.eye_gaze == gaze and room.preview_jaw_percent == 0
    assert room.set_character_preview(True)
    app.close_face_map()
    assert app._skeleton.lid_values == lids and app.display.eye_gaze == gaze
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


# -- a combination corrective in the preview (AD-053 §5.5) ---------------------------------------------------------------


def test_a_combination_corrective_takes_part_in_the_preview(built, profile_path, tmp_path):
    """The previewed smile is stored nowhere, so a target that follows it reads the preview's own weight."""
    face, _T = ps.canon()
    smiling = face + ps.fields()[INDEX["mouthSmileLeft"]]
    take = ps.write_take(tmp_path / "laecheln.facemesh.npz", [face, ps.jaw_open(smiling, 12.0)])
    app = _opened(built, profile_path)
    room, head, mesh = app.face_map, _head(app), app.scene.mesh
    assert room.propose_character_set(("mouthSmileLeft",))
    smile = LayerId(room.mapping.character_set.entry("mouthSmileLeft").layer_id)
    jaw = MorphDriver(md.JAW_OPEN, app.scene.rig.jaw_controls[0].bone)
    link = md.with_second(jaw, MorphDriver(md.MORPH, layer=smile))
    fix = mesh.add_point_layer(PointLayerInfo("Lächeln offen", driver=link))  # test setup only: no Undo step
    app._morph.update_driven()
    provider = app.morph.provider
    assert app.load_face_mesh(take), app.status_message
    app.face_mesh.index = 1
    assert room.set_character_preview(True)
    shown = room.character_preview_result().weights[smile]
    assert shown > 50 and room.preview_jaw_percent > 10
    assert provider.weight(head.id, fix) == round(min(shown, 100) * room.preview_jaw_percent / 100)
    assert provider.manual_weight(head.id, smile) == 0
    assert room.set_character_preview(False)
    assert provider.weight(head.id, fix) == 0
    assert room.set_character_preview(True) and provider.weight(head.id, fix) > 0
    app.close_face_map()
    assert provider.weight(head.id, fix) == 0
    app.shutdown()
