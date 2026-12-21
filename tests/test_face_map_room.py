"""AD-051 §12 (the room through `Application`, headless) on `scenes/Gollum_Head_09_angry_test.mirai.json`: open / close
restore the view and never write the scene; a drag is one Undo step, Esc none, Undo refused while dragging; every panel
action is one step and the selection mirror keeps pace; re-propose keeps artist entries; the preview never changes the
value (A-5: anchors in Neutral only); the exact-pair confirmation of A-4 through Undo; the sidecar through a real save
and load (ObjectId remap by index, a duplicate name, Save As, the saved view is the restored one); the background build
(stale result dropped, a new build started, close cancels, results applied on the main thread); the A-6 jaw corrective
toggle; re-snapped anchors open read-only until „Alle prüfen“.

One full build runs per module (`built`, ~15 s); the other tests reuse its derived data through the document cache, as
the room does across a close and re-open. Manu's Head_14 runs only when `MIRAI_FACE_MAP_SCENE` names it (opt-in, §14)."""

from __future__ import annotations

import json
import os
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401
from core import MorphDriver
from core.ids import VertexId
from mirai import face_mapping as fm
from mirai import face_mapping_files as fmf
from mirai import morph_drivers as md
from mirai import view_state
from mirai.application import Application
from mirai.controllers import face_map_room as fr
from mirai.interaction.input import Input

ROOT = Path(__file__).resolve().parents[1]
SCENE = ROOT / "scenes" / "Gollum_Head_09_angry_test.mirai.json"
HEAD_INDEX = 7  # the head's place in the file's object list (file id 9)

pytestmark = pytest.mark.skipif(not SCENE.exists(), reason="the Gollum Head_09 scene is not in this checkout")

LMB = Input("mouse", "LEFT", frozenset())
ESC = Input("key", "ESCAPE")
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
    """One proposal + full build on Head_09 through the app (the room's own path): its mapping and cache."""
    app = _app()
    assert app.scene.edit_object is _head(app)
    assert app.face_map_refusal() is None, app.face_map_refusal()
    assert app.open_face_map()
    _wait(app)
    room = app.face_map
    assert room.badge() == fr.BADGE_FULL, app.status_message
    assert room.applied_in and set(room.applied_in) == {"MainThread"}  # AD-051 §9.1: applied on the main thread
    out = {"mapping": room.mapping, "cache": dict(room.document.cache), "build_s": room.last_build_s}
    app.close_face_map()
    app.shutdown()
    return out


def _opened(built, path: Path = SCENE) -> Application:
    """A fresh app with the built document (cache reused: no build)."""
    app = _app(path)
    head = _head(app)
    mapping = replace(built["mapping"], object_id=head.id)
    app.face_map.set_document(fmf.FaceMapDocument(mapping, fmf.OK, cache=dict(built["cache"])))
    assert app.open_face_map(), app.status_message
    room = app.face_map
    assert room.badge() == fr.BADGE_FULL and not room.worker.busy
    return app


def _steps(app) -> tuple:
    return len(app.history), len(app._selection_undo_stack)


def _scene_text(app) -> str:
    from core.serialization import scene_to_dict

    return json.dumps(scene_to_dict(app._morph.document_scene()), sort_keys=True)


def _vid_near(head, point) -> VertexId:
    best = min(head.mesh.all_vertex_ids(), key=lambda v: float(np.linalg.norm(np.asarray(head.mesh.vertex_position(v))
                                                                               - np.asarray(point))))
    return best


def _corners_at_rule(room, rule) -> tuple:
    """The proposal's vertex of `rule` as single-corner anchor corners."""
    row = room.proposal["rows"][rule]
    return ((VertexId(int(room.target.vids[row])), 1.0),)


# -- the build (shared) ------------------------------------------------------------------------------------------------


def test_the_proposal_has_every_rule_and_no_violation(built):
    mapping = built["mapping"]
    fm.check_invariants(mapping)
    assert [c.rule for c in mapping.correspondences] == [m[0] for m in fm.MARKERS]
    assert all(c.origin == fm.AUTO for c in mapping.correspondences)
    assert built["build_s"] is not None


# -- open / close (AD-051 §5): view state only, the scene untouched ----------------------------------------------------


def test_open_close_restores_the_view_and_never_writes_the_scene(built):
    app = _app()
    head = _head(app)
    jaw = app.scene.rig.jaw_controls[0].bone
    app.set_jaw_value(jaw, 30)  # a posed view the room puts to rest and back
    scene_before = _scene_text(app)
    view_before = view_state.capture(app)
    app.face_map.set_document(fmf.FaceMapDocument(replace(built["mapping"], object_id=head.id), fmf.OK,
                                                  cache=dict(built["cache"])))
    assert app.open_face_map()
    room = app.face_map
    assert app.jaw_values.get(jaw) == 0  # at rest
    assert app.face_map_action("preview", fr.SYN_STRETCHED) and room.preview_jaw_percent > 50
    app.update_viewport(1 / 60)
    assert app.face_map_preview.offsets is not None and app._query_cage() is not None
    app.face_map_action("corrective", False)
    app.face_map_action("compare", True)
    app.face_map_action("compare", False)
    cid = room.mapping.by_name("Nasenspitze").id
    assert app.face_map_action("disable", cid) and app.face_map_action("enable", cid)
    assert _scene_text(app) == scene_before  # the mapping, its preview and its jaw are not the scene
    app.close_face_map()
    assert app.face_map_preview.offsets is None and app._morph.driven_filter is None
    assert view_state.capture(app) == view_before
    assert _scene_text(app) == scene_before
    app.shutdown()


def test_refusals_name_the_reason(built):
    app = _app()
    eye = next(o for o in app.scene.objects.values() if o.eye is not None)
    app.scene.edit_object_id = eye.id
    assert "Auge" in app.face_map_refusal()
    assert not app.open_face_map() and not app.face_map_open
    app.shutdown()


# -- Undo / Redo (A-3, AD-051 §7) ---------------------------------------------------------------------------------


def test_a_drag_is_one_step_esc_none_and_undo_waits_for_the_release(built):
    app = _opened(built)
    room = app.face_map
    app.update_viewport(1 / 60)
    cid = room.mapping.by_name("Mundwinkel R").id
    partner = room.mapping.by_name("Mundwinkel L").id
    before = room.mapping
    steps = _steps(app)
    x, y = room.anchor_px()[cid]

    app.pointer_press(LMB, x, y)
    assert room.dragging
    app.pointer_drag(4, 3, x + 4, y + 3)
    assert room.mapping != before
    assert not app.key_press(CTRL_Z) or room.dragging  # refused while the button is down
    assert _steps(app) == steps and room.dragging
    app.key_press(ESC)
    assert not room.dragging and room.mapping == before and _steps(app) == steps
    app.pointer_release("LEFT", x + 4, y + 3)
    assert _steps(app) == steps and app.face_map_open  # the release after Esc changes nothing

    app.pointer_press(LMB, x, y)
    app.pointer_drag(4, 3, x + 4, y + 3)
    app.pointer_drag(4, 3, x + 8, y + 6)
    app.pointer_release("LEFT", x + 8, y + 6)
    after = room.mapping
    assert _steps(app) == (steps[0] + 1, steps[1] + 1)
    moved = after.entry(cid)
    assert moved.origin == fm.ARTIST and moved.target != before.entry(cid).target
    if app.scene.edit_object.mesh.symmetry_definition is not None:
        assert after.entry(partner).target != before.entry(partner).target  # the partner in the same step
    assert room.badge() == fr.BADGE_QUICK and room.last_quick_s is not None

    assert app.key_press(CTRL_Z)
    assert room.mapping == before and room.badge() == fr.BADGE_FULL
    assert app.key_press(CTRL_Y)
    assert room.mapping == after and room.badge() == fr.BADGE_QUICK
    app.shutdown()


def test_each_action_is_one_step_and_repropose_keeps_artist_entries(built):
    app = _opened(built)
    room = app.face_map
    m0 = room.mapping
    nose = m0.by_name("Nasenspitze").id
    brow = m0.by_name("Braue Mitte R")
    steps = _steps(app)

    def one_more(result=True):
        nonlocal steps
        assert result
        assert _steps(app) == (steps[0] + 1, steps[1] + 1)
        steps = _steps(app)

    one_more(app.face_map_action("disable", nose))
    assert nose in {c.id for c in room.mapping.correspondences if not c.enabled}
    assert room.pairs().points and 1 not in [p.landmark for p in room.pairs().points]
    one_more(app.face_map_action("enable", nose))
    one_more(app.face_map_action("remove", nose))
    assert room.mapping.entry(nose) is None
    # a new correspondence: landmark 205 onto the old nose anchor's vertex (the inset pick, then the click's anchor)
    one_more(room.add_at(205, m0.entry(nose).target.corners, m0.entry(nose).target.rest))
    added = room.mapping.correspondences[-1]
    assert added.source.index == 205 and added.id == m0.next_id  # ids only grow
    # an artist anchor (a place = what a drag's release commits) and an automatic one moved
    one_more(room.place(brow.id, _corners_at_rule(room, "brow_in_R")))
    assert room.mapping.entry(brow.id).origin == fm.ARTIST and room.differs.get(brow.id)
    lid_up = m0.by_name("Oberlid R")
    one_more(room.place(lid_up.id, _corners_at_rule(room, "lid_lo_R")))
    one_more(app.face_map_action("repropose", lid_up.id))  # „Vorschlag übernehmen“ for one entry
    assert room.mapping.entry(lid_up.id).target == m0.entry(lid_up.id).target
    cheek = m0.by_name("Wange L")
    one_more(room.place(cheek.id, _corners_at_rule(room, "cheek_R")))
    # an automatic entry away from today's proposal (as a re-snap after a topology edit leaves it; origin stays AUTO)
    nose_wing = room.mapping.by_name("Nasenflügel R")
    old = fm.TargetAnchor(((int(_corners_at_rule(room, "ala_L")[0][0]), 1.0),),
                          tuple(room.target.V[room.proposal["rows"]["ala_L"]]))
    one_more(room._push(room.mapping.with_entry(replace(nose_wing, target=old)), "test: an old automatic anchor"))
    one_more(app.face_map_action("repropose"))  # „Neu vorschlagen“: automatic entries only, the artist ones stay
    assert room.mapping.entry(nose_wing.id).target == m0.entry(nose_wing.id).target
    assert room.mapping.entry(brow.id).target != m0.entry(brow.id).target
    assert room.mapping.entry(cheek.id).origin == fm.ARTIST
    assert room.mapping.entry(added.id) == added
    for _ in range(10):
        assert app.key_press(CTRL_Z)
    assert room.mapping == m0
    app.shutdown()


def test_the_preview_never_changes_the_value_and_anchors_move_in_neutral_only(built):
    app = _opened(built)
    room = app.face_map
    app.update_viewport(1 / 60)
    before, steps = room.mapping, _steps(app)
    cid = before.by_name("Kinnspitze").id
    neutral_px = room.anchor_px()[cid]
    assert app.face_map_action("preview", fr.SYN_STRETCHED)
    app.update_viewport(1 / 60)
    stretched_px = room.anchor_px()[cid]
    assert np.hypot(*np.subtract(stretched_px, neutral_px)) > 2.0  # the anchor follows the shown face
    x, y = stretched_px
    app.pointer_press(LMB, x, y)  # A-5: a press in a preview switches to Neutral, no drag, no step
    app.pointer_release("LEFT", x, y)
    assert room.preview == fr.NEUTRAL and not room.dragging
    assert room.mapping == before and _steps(app) == steps
    for choice in (fr.SYN_COMPRESSED, fr.SYN_STRETCHED):
        room.set_preview(choice)
        result = room.preview_result()
        assert result is not None and np.all(np.isfinite(result.residual))
    assert room.mapping == before and _steps(app) == steps
    app.shutdown()


# -- A-4: the exact-pair confirmation (AD-051 §6.1) ------------------------------------------------------------------


def test_a_wrong_group_anchor_is_excluded_until_confirmed_and_a_new_anchor_drops_the_confirmation(built):
    app = _opened(built)
    room = app.face_map
    upper = room.mapping.by_name("Oberlippe innen")
    assert room.look(upper) == fr.LOOK_AUTO and not room.violations
    assert room.place(upper.id, _corners_at_rule(room, "stomion_lo"))  # the upper inner lip on the lower lip
    assert upper.id in room.violations and room.look(room.mapping.entry(upper.id)) == fr.LOOK_WARN
    assert upper.id in room.excluded() and 13 not in [p.landmark for p in room.pairs().points]
    assert app.face_map_action("confirm", upper.id)
    confirmed = room.mapping
    assert not room.violations and room.look(confirmed.entry(upper.id)) == fr.LOOK_CONFIRMED
    assert 13 in [p.landmark for p in room.pairs().points]
    partner_free = [c for c in confirmed.correspondences if c.confirmation is not None]
    assert [c.id for c in partner_free] == [upper.id]  # nothing else confirmed with it
    assert room.place(upper.id, _corners_at_rule(room, "lip_lo_out"))  # another lower-lip anchor: a new pair
    assert upper.id in room.violations
    assert app.key_press(CTRL_Z)
    assert room.mapping == confirmed and not room.violations
    app.shutdown()


# -- the sidecar through a real save and load (AD-051 §8) ----------------------------------------------------------------


def test_save_and_load_resolve_the_head_by_index_with_a_duplicate_name(built, tmp_path):
    app = _opened(built)
    room = app.face_map
    head = _head(app)
    other = list(app.scene.objects.values())[0]
    other.name = head.name  # a second object with the head's name: the index decides
    cid = room.mapping.by_name("Mundwinkel L").id
    room.place(cid, _corners_at_rule(room, "mouth_R"))
    jaw = app.scene.rig.jaw_controls[0].bone
    room.set_preview(fr.SYN_STRETCHED)  # the preview's jaw is view state: the file keeps the restored one
    assert app.jaw_values.get(jaw) > 0
    path = tmp_path / "head.mirai.json"
    assert app.save_scene_file(path), app.status_message
    sidecar = fmf.sidecar_path(path)
    assert sidecar.is_file()
    saved_mapping = room.mapping
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["view"]["jaw"] == room.saved_view["patch"]["jaw"]
    profile = json.loads(sidecar.read_text(encoding="utf-8"))
    assert profile["target"]["object_index"] == HEAD_INDEX
    assert profile.get("derived") == {}  # artist intent only (Phase 1 keeps derived data in memory)
    app.close_face_map()
    app.shutdown()

    again = _app(path)
    doc = again.face_map.document
    assert doc is not None and doc.state == fmf.OK, doc and doc.reasons
    head2 = _head(again)
    assert doc.mapping.object_id == head2.id
    assert replace(doc.mapping, object_id=None) == replace(saved_mapping, object_id=None)
    # Save As: beside the new path; the old sidecar stays as it was
    old_text = sidecar.read_text(encoding="utf-8")
    other_path = tmp_path / "copy" / "head_v2.mirai.json"
    assert again.save_scene_file(other_path)
    assert fmf.sidecar_path(other_path).is_file() and sidecar.read_text(encoding="utf-8") == old_text
    again.shutdown()


def test_a_scene_without_mapping_writes_no_sidecar(tmp_path):
    app = _app()
    path = tmp_path / "plain.mirai.json"
    assert app.save_scene_file(path)
    assert not fmf.sidecar_path(path).exists()
    app.shutdown()


# -- the background build (AD-051 §9.1) ----------------------------------------------------------------------------


def test_a_stale_build_is_dropped_and_a_new_one_starts_and_close_cancels(built):
    app = _app()
    head = _head(app)
    cache = {k: v for k, v in built["cache"].items() if k not in ("derived", "prints")}  # the proposal only
    app.face_map.set_document(fmf.FaceMapDocument(replace(built["mapping"], object_id=head.id), fmf.OK, cache=cache))
    assert app.open_face_map()
    room = app.face_map
    assert room.worker.busy and room.derived is None and room.badge() == fr.BADGE_NONE
    first_hash = room.inputs_hash()
    cid = room.mapping.by_name("Nasenspitze").id
    assert app.face_map_action("disable", cid)  # an edit while the build runs
    assert room.inputs_hash() != first_hash
    room.worker.wait(timeout=120.0)  # the first build (of the old value) finishes
    app.update_viewport(1 / 60)
    assert room.derived is None and room.applied_in == []  # dropped, never shown
    assert room.worker.busy and room.worker.job.inputs_sha256 == room.inputs_hash()  # a build of the value now
    app.close_face_map()  # close cancels
    room.worker.wait(timeout=60.0)
    result = room.worker.poll()
    assert result is not None and result.cancelled and result.value is None
    assert room.derived is None and room.applied_in == []
    app.shutdown()


def test_a_drag_during_the_build_never_shows_the_old_result_over_the_new_value(built):
    """The poll in `frame` applies only a result whose inputs hash equals the current value's."""
    app = _opened(built)
    room = app.face_map
    stale = room.derived
    cid = room.mapping.by_name("Nasenspitze").id
    assert app.face_map_action("disable", cid)
    assert room.badge() == fr.BADGE_QUICK  # the quick tier for the edit
    fake = wk_result(stale)
    room.worker.poll = lambda: fake  # a finished full build of the old value arrives
    room.frame()
    del room.worker.poll
    assert room.derived is not stale and room.derived.inputs_sha256 == room.inputs_hash()
    assert room.worker.busy  # a new full build for the current value
    app.close_face_map()
    app.shutdown()


def wk_result(derived):
    from mirai.face_retarget import worker as wk

    return wk.JobResult(wk.BUILD, derived.inputs_sha256, derived, seconds=1.0)


# -- A-6: the Jaw_Open corrective in the preview ----------------------------------------------------------------------


def test_the_jaw_corrective_follows_the_preview_jaw_and_off_holds_it_at_zero(built):
    app = _app()
    head = _head(app)
    jaw = app.scene.rig.jaw_controls[0].bone
    lid = app.create_morph_target("Jaw_Open")
    assert lid is not None, app.status_message
    assert app.set_morph_driver(MorphDriver(md.JAW_OPEN, jaw), lid), app.status_message
    provider = app.morph.provider
    shown_before = provider.weight(head.id, lid)  # the scene opens with its saved jaw
    app.face_map.set_document(fmf.FaceMapDocument(replace(built["mapping"], object_id=head.id), fmf.OK,
                                                  cache=dict(built["cache"])))
    assert app.open_face_map()
    room = app.face_map
    assert room.jaw_corrective  # default ON
    room.set_preview(fr.SYN_STRETCHED)
    percent = room.preview_jaw_percent
    assert percent > 50 and provider.weight(head.id, lid) == percent
    assert app.jaw_values.get(jaw) == percent  # the jaw is posed once, by the control (the residual has no rigid jaw)
    assert app.face_map_action("corrective", False)
    assert provider.weight(head.id, lid) == 0
    assert app.face_map_action("corrective", True)
    assert provider.weight(head.id, lid) == percent
    app.face_map_action("corrective", False)
    app.close_face_map()  # the filter goes with the room; the saved jaw drives the corrective again
    assert app._morph.driven_filter is None and room.jaw_corrective is False
    assert provider.weight(head.id, lid) == shown_before
    app.set_jaw_value(jaw, 40)
    assert provider.weight(head.id, lid) == 40
    app.shutdown()


# -- re-snapped anchors (design §7.3) ----------------------------------------------------------------------------------


def test_anchors_on_lost_vertices_are_resnapped_tracked_and_read_only_until_check_all(built):
    app = _app()
    head = _head(app)
    mapping = replace(built["mapping"], object_id=head.id)
    gone = [replace(c, target=fm.TargetAnchor(((999_999, 1.0),), c.target.rest)) for c in mapping.correspondences
            if c.target is not None][:10]
    doc = fmf.FaceMapDocument(mapping.with_entries(gone), fmf.OK, cache=dict(built["cache"]))
    app.face_map.set_document(doc)
    assert app.open_face_map()
    room = app.face_map
    tracked = [c for c in room.mapping.correspondences if c.tracked]
    assert len(tracked) == len(gone) and room.read_only and doc.dirty
    for c in tracked:
        assert c.target.corners[0][0] != 999_999
        assert np.linalg.norm(np.subtract(c.target.rest, mapping.entry(c.id).target.rest)) < 0.05 * room.eye_r
        assert room.look(c) == fr.LOOK_TRACKED
    app.update_viewport(1 / 60)
    steps = _steps(app)
    x, y = room.anchor_px()[tracked[0].id]
    app.pointer_press(LMB, x, y)
    app.pointer_release("LEFT", x, y)
    assert not room.dragging and _steps(app) == steps
    assert app.face_map_action("check_all")
    assert not room.read_only and _steps(app) == (steps[0] + 1, steps[1] + 1)
    app.shutdown()


# -- the panel's model (headless) ---------------------------------------------------------------------------------


def test_the_panel_model_reads_the_room_and_the_menu_row_toggles(built):
    from gui import face_map_model as fmm

    app = _opened(built)
    room = app.face_map
    state = fmm.state(app)
    assert state.open and state.has_mapping and state.badge == fr.BADGE_FULL and state.corrective
    assert [r.name for r in state.rows] == [c.name for c in room.mapping.correspondences]
    assert all(r.look == fr.LOOK_AUTO for r in state.rows)
    upper = room.mapping.by_name("Oberlippe innen")
    room.place(upper.id, _corners_at_rule(room, "stomion_lo"))
    row = next(r for r in fmm.state(app).rows if r.cid == upper.id)
    assert row.look == fr.LOOK_WARN and row.reason and row.word == fmm.LOOK_WORDS[fr.LOOK_WARN]
    assert fmm.menu_label(app) == fmm.MENU_CLOSE and fmm.toggle(app) and not app.face_map_open
    assert fmm.menu_label(app) == fmm.MENU_OPEN and not fmm.state(app).open
    app.shutdown()


# -- Phase 2: regions (AD-052 §12) -----------------------------------------------------------------------------------


def _regions_room(built):
    app = _opened(built)
    room = app.face_map
    assert app.face_map_action("mode", fr.MODE_REGIONS) and room.mode == fr.MODE_REGIONS
    assert room.region_proposal is not None and (room.region_proposal >= 0).sum() > 1000
    return app, room


def _face_px(room, name):
    """Window pixel and face index of the front-most face proposed as `name` near its region's centre."""
    from mirai.face_retarget import regions as rgn

    codes = room.face_codes()
    idx = np.flatnonzero(codes == rgn.CODE[name])
    cen = room._rest_centroids()[idx]
    i = int(idx[np.argmin(np.linalg.norm(cen - cen.mean(0), axis=1))])
    w, h = room.services.viewport_size
    return room.services.edit_camera.project_to_screen(tuple(room._rest_centroids()[i]), w, h), i


def _shown_residual(app):
    return None if app.face_map_preview.offsets is None else np.array(app.face_map_preview.offsets)


def test_a_region_stroke_is_one_step_esc_none_and_needs_no_rebuild(built):
    app, room = _regions_room(built)
    (x, y), i = _face_px(room, "cheek_R")
    fid = room.target.fids[i]
    room.set_active_region("nose")
    before, steps, badge = room.mapping, _steps(app), room.badge()
    app.pointer_press(LMB, x, y)
    app.pointer_drag(3, 0, x + 3, y)
    assert room.mapping.regions.override_of().get(fid) == "nose"  # shown while painting
    assert not app.key_press(CTRL_Z)  # no Undo in the middle of a stroke
    app.key_press(ESC)  # Esc during the stroke: nothing
    assert room.mapping == before and _steps(app) == steps
    app.pointer_release("LEFT", x + 3, y)
    assert _steps(app) == steps
    app.pointer_press(LMB, x, y)
    app.pointer_drag(3, 0, x + 3, y)
    app.pointer_release("LEFT", x + 3, y)
    after = room.mapping
    assert _steps(app) == (steps[0] + 1, steps[1] + 1)
    assert after.regions.override_of().get(fid) == "nose"
    assert int(room.face_codes()[i]) == fm.REGION_NAMES.index("nose")
    assert room.badge() == badge == fr.BADGE_FULL and not room.worker.busy  # no „Neu anpassen nötig“
    assert app.key_press(CTRL_Z) and room.mapping == before
    assert app.key_press(CTRL_Y) and room.mapping == after
    app.close_face_map()
    app.shutdown()


def test_strength_lock_link_and_reset_are_one_step_each_and_show_at_once(built):
    app, room = _regions_room(built)
    room.set_preview(fr.SYN_STRETCHED)
    plain = _shown_residual(app)
    steps = _steps(app)
    for value in (0.8, 0.3, 0.0):  # a slider drag: live values, one step at the release
        assert app.face_map_action("gain", "brow_R", value, True)
    assert _steps(app) == steps and room.mapping.regions.gain("brow_L") == 0.0  # linked by default (B-2)
    assert not np.array_equal(_shown_residual(app), plain)  # shown at once, no rebuild
    assert app.face_map_action("gain_commit")
    assert _steps(app) == (steps[0] + 1, steps[1] + 1) and room.badge() == fr.BADGE_FULL and not room.worker.busy
    assert app.face_map_action("lock", "lid_upper_R", True)
    assert room.mapping.regions.locked("lid_upper_L") and _steps(app)[0] == steps[0] + 2
    f, hold = room.region_field()
    assert np.all(f[hold] == 0.0)
    shown = app.face_map_preview.offsets
    assert np.abs(np.asarray(shown)[hold]).max() <= 1e-9  # the locked lids do not move
    assert app.face_map_action("link", False) and _steps(app)[0] == steps[0] + 3
    assert app.face_map_action("gain", "brow_R", 1.2)  # one step without a drag
    assert room.mapping.regions.gain("brow_L") == 0.0 and _steps(app)[0] == steps[0] + 4
    assert app.face_map_action("link", True)  # switching on: L takes R's values
    assert room.mapping.regions.gain("brow_L") == 1.2
    fm.check_region_invariants(room.mapping.regions)
    (x, y), _i = _face_px(room, "cheek_R")
    room.set_preview(fr.NEUTRAL)
    app.pointer_press(LMB, x, y)
    app.pointer_release("LEFT", x, y)
    n = _steps(app)[0]
    assert room.mapping.regions.overrides and app.face_map_action("reset_regions") and _steps(app)[0] == n + 1
    assert not room.mapping.regions.overrides
    for _ in range(7):
        assert app.key_press(CTRL_Z)
    assert room.mapping.regions == fm.RegionIntent()
    app.close_face_map()
    app.shutdown()


def test_a_full_rebuild_keeps_every_correction(built):
    app, room = _regions_room(built)
    (x, y), i = _face_px(room, "cheek_L")
    room.set_active_region("chin")
    app.pointer_press(LMB, x, y)
    app.pointer_release("LEFT", x, y)
    corrections = room.mapping.regions
    assert corrections.override_of()
    assert room.request_build()
    _wait(app)
    assert room.badge() == fr.BADGE_FULL and room.mapping.regions == corrections
    assert int(room.face_codes()[i]) == fm.REGION_NAMES.index("chin")
    app.close_face_map()
    app.shutdown()


def test_corrections_follow_a_split_and_a_dead_face_is_reattached(built):
    from core.ids import FaceId

    app, room = _regions_room(built)
    head = _head(app)
    (_x, _y), i = _face_px(room, "cheek_R")
    fid = room.target.fids[i]
    regions = room.mapping.regions.with_overrides({fid: ("nose", tuple(room._rest_centroids()[i]))})
    room.document.mapping = room.mapping.with_regions(regions)
    app.close_face_map()
    mesh = head.mesh
    boundary = list(mesh.face_vertices(FaceId(fid)))
    assert len(boundary) >= 4
    change = mesh.begin_change()
    _verts, _edges, a, b = mesh.split_face(FaceId(fid), boundary[0], boundary[2])
    app._hidden_inherit(mesh, change, push=False)  # the journal hook every topology edit runs
    mesh.end_change(change)
    over = room.mapping.regions.override_of()
    assert over.get(int(a)) == "nose" and over.get(int(b)) == "nose"  # both children
    # a dead id in a loaded profile: re-attached to the live face nearest its rest centroid
    j = (i + 7) % len(room.target.fids)
    target_fid = room.target.fids[j]
    centroid = tuple(np.asarray([mesh.vertex_position(v) for v in mesh.face_vertices(FaceId(target_fid))]).mean(0))
    dead = room.mapping.regions.without_overrides().with_overrides({999999: ("chin", centroid)})
    room.document.mapping = room.mapping.with_regions(dead)
    assert app.open_face_map(), app.status_message
    assert room.region_reattached == 1 and room.mapping.regions.override_of() == {target_fid: "chin"}
    app.close_face_map()
    app.shutdown()


def test_a_region_session_writes_no_scene_and_no_polygroups(built, tmp_path):
    app = _app()
    head = _head(app)
    scene_before = _scene_text(app)
    groups_before = repr(head.mesh.face_regions)
    app.face_map.set_document(fmf.FaceMapDocument(replace(built["mapping"], object_id=head.id), fmf.OK,
                                                  cache=dict(built["cache"])))
    assert app.open_face_map()
    room = app.face_map
    app.face_map_action("mode", fr.MODE_REGIONS)
    app.face_map_action("gain", "cheek_R", 0.5)
    app.face_map_action("lock", "chin", True)
    (x, y), _i = _face_px(room, "forehead")
    app.pointer_press(LMB, x, y)
    app.pointer_release("LEFT", x, y)
    app.face_map_action("region_display", "effect")
    app.update_viewport(1 / 60)
    regions = room.mapping.regions
    app.close_face_map()
    assert _scene_text(app) == scene_before and repr(head.mesh.face_regions) == groups_before
    path = tmp_path / "head.mirai.json"
    assert app.save_scene_file(path), app.status_message
    app.shutdown()
    again = _app(path)
    assert again.face_map.document.mapping.regions == regions  # strengths, locks and corrections come back
    again.shutdown()


def test_the_region_panel_model_and_the_display(built):
    from gui import face_map_model as fmm

    app, room = _regions_room(built)
    rp = fmm.state(app).regions
    assert rp.mode == fr.MODE_REGIONS and rp.refusal is None and rp.link
    assert len(rp.rows) == len(fm.REGION_NAMES) - sum(n.endswith("_L") for n in fm.REGION_NAMES)
    assert next(r for r in rp.rows if r.name == "brow_R").label == "Braue"
    heat = room.region_heat
    assert app._soft_shading_overlay is None or app._soft_shading_overlay.heat is heat
    assert len(heat.colors) == 3 * len(heat.tris) and heat.pending()
    app.face_map_action("region_display", "off")
    assert app._soft_shading_overlay is None or app._soft_shading_overlay.heat is None
    app.face_map_action("mode", fr.MODE_MAP)
    assert room.mode == fr.MODE_MAP and fmm.state(app).regions.mode == fr.MODE_MAP
    app.close_face_map()
    app.shutdown()


def test_the_lid_sliders_and_the_camera_view_work_beside_the_room(built):
    """Manu 2026-12-21 (Praxistest): the other panels were locked in the room. The lid sliders move beside it (to lock
    the lids and pose them by hand for a comparison), not during a drag; the jaw stays the preview's; the camera view
    can be entered; closing puts the lids back."""
    from mirai import lid_controls

    app, room = _regions_room(built)
    lids_before = app.lid_values
    assert app.pose_value_blocker is None
    control = app.scene.rig.lid_controls[0]
    assert app.set_lid_value((control.eye, "upper"), 40), app.status_message
    assert app.set_lid_value(lid_controls.BLINK, 30), app.status_message
    assert app._skeleton.lid_channels()  # the shown pose has the lids
    assert app.jaw_value_blocker is not None and "Vorschau" in app.jaw_value_blocker
    assert not app.set_jaw_value(app.scene.rig.jaw_controls[0].bone, 30)
    (x, y), _i = _face_px(room, "cheek_R")
    app.pointer_press(LMB, x, y)
    assert app.pose_value_blocker is not None and not app.set_lid_value(lid_controls.BLINK, 10)
    assert app.likeness_refusal() is not None
    app.pointer_release("LEFT", x, y)
    assert app.new_likeness_camera() and app.look_through(0), app.status_message
    assert app.face_map_open
    app.pointer_press(LMB, x, y)  # the brush still paints in the camera view
    app.pointer_release("LEFT", x, y)
    assert room.mapping.regions.overrides
    assert app.leave_camera_view() and app.face_map_open
    app.close_face_map()
    assert app.lid_values == lids_before
    app.shutdown()


# -- Manu's scene (opt-in) ---------------------------------------------------------------------------------------------


@pytest.mark.skipif(not os.environ.get("MIRAI_FACE_MAP_SCENE"), reason="set MIRAI_FACE_MAP_SCENE to a local scene (head: MIRAI_FACE_MAP_HEAD, default Gollum_Kopf)")
def test_a_local_scene_opens_proposes_and_builds():
    path = Path(os.environ["MIRAI_FACE_MAP_SCENE"])
    app = Application()
    app.init_scene("cube")
    app.set_viewport_size(1200, 800)
    app.load_scene("file", scene_path=str(path))
    name = os.environ.get("MIRAI_FACE_MAP_HEAD", "Gollum_Kopf")
    head = next((o for o in app.scene.objects.values() if o.name == name), None)
    if head is not None:
        app.scene.edit_object_id = head.id
    assert app.face_map_refusal() is None, app.face_map_refusal()
    t0 = time.perf_counter()
    assert app.open_face_map()
    _wait(app, timeout=600.0)
    room = app.face_map
    print(f"open+proposal+build {time.perf_counter() - t0:.1f} s, build {room.last_build_s:.1f} s, "
          f"{len(room.mapping.correspondences)} entries, violations {sorted(room.violations)}")
    assert room.badge() == fr.BADGE_FULL
    app.shutdown()
