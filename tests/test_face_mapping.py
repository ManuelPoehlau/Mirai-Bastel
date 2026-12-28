"""AD-051 §12 (data and file, headless, fast): the `FaceMapping` value (invariants, the exact-pair confirmation of §6.1),
the profile (round trip, unknown keys kept, concept C parsed and refused), and the sidecar lifecycle of §8 against fake
objects (the validation rows of design §7.3 that need no maths, refused / unreadable / head deleted / Save As). The
ObjectId remap through a real scene load is in `test_face_map_room.py`."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401
from mirai import face_mapping as fm
from mirai import face_mapping_files as fmf
from mirai.controllers import face_map_room as fr

CANON = "c" * 64


def _mapping(object_id="H") -> fm.FaceMapping:
    rows = {rule: 100 + i for i, (rule, *_r) in enumerate(fm.MARKERS) if rule != "cheek_L"}
    rest = {v: (float(v), 0.0, 0.0) for v in rows.values()}
    return fm.from_proposal(rows, rest, object_id=object_id)


# -- the value ----------------------------------------------------------------------------------------------------


def test_a_proposal_has_one_auto_entry_per_rule_and_ids_only_grow():
    m = _mapping()
    assert len(m.correspondences) == len(fm.MARKERS) and m.next_id == len(fm.MARKERS) + 1
    assert m.by_name("Wange L").missing and m.by_name("Wange L").origin == fm.AUTO
    fm.check_invariants(m)
    removed = m.removed(m.by_name("Nasenspitze").id)
    added, entry = removed.added("Punkt 205", fm.SourceRef.landmark(205), fm.TargetAnchor(((7, 1.0),), (1.0, 2.0, 3.0)))
    assert entry.id == m.next_id and added.next_id == m.next_id + 1  # the removed id is never reused
    with pytest.raises(fm.ProfileError):
        added.added("Punkt 205", fm.SourceRef.landmark(206), None)  # names unique (and only proposals lack an anchor)


def test_weights_must_be_finite_nonnegative_and_sum_to_one():
    with pytest.raises(fm.ProfileError):
        fm.TargetAnchor(((1, 0.5), (2, 0.4)), (0.0, 0.0, 0.0))
    with pytest.raises(fm.ProfileError):
        fm.TargetAnchor(((1, -0.5), (2, 1.5)), (0.0, 0.0, 0.0))
    a = fm.TargetAnchor.make(((1, 0.3), (2, 0.3), (3, 0.4000000001)), (0, 0, 0))
    assert abs(sum(w for _v, w in a.corners) - 1.0) < 1e-12


def test_partners_by_suffix():
    m = _mapping()
    assert m.partner(m.by_name("Mundwinkel R").id).name == "Mundwinkel L"
    assert m.partner(m.by_name("Nasenspitze").id) is None


def test_a_confirmation_holds_for_exactly_its_pair():
    m = _mapping()
    e = m.by_name("Oberlippe innen")
    confirmed = e.confirm()
    assert confirmed.confirmed and confirmed.origin == fm.ARTIST
    moved = confirmed.with_target(fm.TargetAnchor(((999, 1.0),), (9.0, 0.0, 0.0)))
    assert not moved.confirmed and moved.confirmation is None
    back = moved.with_target(confirmed.target)
    assert not back.confirmed  # bringing the anchor back does not bring the confirmation back (§6.1)
    assert not confirmed.with_source(fm.SourceRef.landmark(14)).confirmed
    # a stale stored confirmation (a hand-edited file) does not count
    stale = replace(confirmed, target=fm.TargetAnchor(((5, 1.0),), (0.0, 0.0, 0.0)))
    assert not stale.confirmed
    with pytest.raises(AssertionError):
        fm.check_invariants(m.with_entry(stale))
    # L confirmation does not carry to R
    left = m.by_name("Oberlid L").confirm()
    m2 = m.with_entry(left)
    assert m2.by_name("Oberlid L").confirmed and not m2.by_name("Oberlid R").confirmed


# -- the profile --------------------------------------------------------------------------------------------------


def test_profile_round_trip_keeps_unknown_keys():
    m = _mapping()
    raw = m.intent_dict()
    raw["future_key"] = {"a": 1}
    raw["correspondences"][0]["region"] = "nose"
    back = fm.FaceMapping.from_intent(json.loads(json.dumps(raw)), object_id="H")
    assert back.intent_dict() == raw
    assert back == fm.FaceMapping.from_intent(back.intent_dict(), object_id="H")


def test_concept_c_is_parsed_kept_and_left_out_with_a_message():
    m = _mapping()
    raw = m.intent_dict()
    raw["correspondences"].append({"id": m.next_id, "name": "Frei", "source": {"kind": "surface",
                                   "corners": [[1, 0.2], [2, 0.3], [3, 0.5]]}, "group": "none",
                                   "target": {"corners": [[5, 1.0]], "rest": [0, 0, 0]}, "origin": "artist"})
    raw["next_id"] = m.next_id + 1
    back = fm.FaceMapping.from_intent(raw)
    entry = back.by_name("Frei")
    assert entry.source.kind == fm.SURFACE and back.intent_dict()["correspondences"][-1]["source"]["kind"] == "surface"
    assert fr.unsupported(entry) == fr.SURFACE_REFUSED
    row_of = {v: i for i, v in enumerate(range(0, 200))}
    pairs = fr.pair_set(back, row_of)
    assert all(p.landmark != 1 or len(p.rows) for p in pairs.points)
    assert len(pairs.points) == len([c for c in back.correspondences if c.target is not None]) - 1


def test_inputs_hash_ignores_names_but_sees_anchors():
    m = _mapping()
    e = m.by_name("Nasenspitze")
    renamed = m.with_entry(replace(e, name="Spitze"))
    moved = m.with_entry(e.with_target(fm.TargetAnchor(((5, 1.0),), (0.0, 0.0, 0.0))))
    h = fm.inputs_sha256(m, {}, {}, CANON)
    assert fm.inputs_sha256(renamed, {}, {}, CANON) == h != fm.inputs_sha256(moved, {}, {}, CANON)


# -- the character set (AD-053 §5.3) ---------------------------------------------------------------------------------


def _char_entry(expression="mouthSmileLeft", layer_id=41, state=fm.PROPOSED, vertex_ids=(7, 9)) -> fm.CharacterSetEntry:
    return fm.CharacterSetEntry(expression, layer_id, "Smile_L", state, "p" * 64, "q" * 64, "r" * 64,
                                proposal_vertex_ids=vertex_ids)


def test_character_entries_are_unique_by_expression_and_states_are_checked():
    cs = fm.CharacterSet("arkit-33/1", (_char_entry(),))
    with pytest.raises(fm.ProfileError):
        fm.CharacterSet("arkit-33/1", (_char_entry(), _char_entry()))
    with pytest.raises(fm.ProfileError):
        fm.CharacterSetEntry("x", 1, "X", state="bogus")
    assert cs.entry("mouthSmileLeft").layer_id == 41 and cs.entry("nope") is None
    assert cs.by_layer(41)[0].expression == "mouthSmileLeft" and cs.by_layer(99) == ()


def test_character_entry_round_trips_through_to_dict_from_dict():
    e = _char_entry()
    again = fm.CharacterSetEntry.from_dict(e.to_dict())
    assert again == e
    bound = fm.CharacterSetEntry("mouthPucker", 7, "Pucker", fm.CHAR_ARTIST)  # no proposal, no vertex ids
    assert fm.CharacterSetEntry.from_dict(bound.to_dict()) == bound
    assert not bound.has_proposal and e.has_proposal


def test_character_set_with_entry_replaces_by_expression_and_without_drops_it():
    cs = fm.CharacterSet("arkit-33/1", (_char_entry(),))
    kept = cs.with_entry(replace(cs.entry("mouthSmileLeft"), state=fm.KEPT))
    assert kept.entry("mouthSmileLeft").state == fm.KEPT and len(kept.entries) == 1
    added = cs.with_entry(_char_entry("mouthSmileRight", 42))
    assert {e.expression for e in added.entries} == {"mouthSmileLeft", "mouthSmileRight"}
    assert added.without("mouthSmileLeft").entry("mouthSmileLeft") is None


def test_character_set_to_dict_is_none_when_empty_and_round_trips_through_from_dict():
    assert fm.CharacterSet().to_dict() is None
    assert fm.CharacterSet.from_dict(None) == fm.CharacterSet()
    cs = fm.CharacterSet("arkit-33/1", (_char_entry(),))
    assert fm.CharacterSet.from_dict(cs.to_dict()) == cs


def test_character_set_is_not_in_intent_and_never_enters_the_inputs_hash():
    m = _mapping()
    h = fm.inputs_sha256(m, {}, {}, CANON)
    with_cs = m.with_character_set(fm.CharacterSet("arkit-33/1", (_char_entry(),)))
    assert "character_set" not in with_cs.intent_dict()
    assert fm.inputs_sha256(with_cs, {}, {}, CANON) == h
    assert with_cs.character_set.entry("mouthSmileLeft") is not None and m.character_set == fm.CharacterSet()


# -- regions (AD-052 §4, §8) -------------------------------------------------------------------------------------


def _regions() -> fm.RegionIntent:
    r = fm.RegionIntent().with_gain("brow_R", 0.4).with_lock("lid_upper_R", True)
    return r.with_overrides({12: ("cheek_R", (1.0, 2.0, 3.0)), 7: (fm.REGION_NONE, (0.0, 0.0, 0.0))})


def test_linked_sides_stay_equal_and_unlinked_sides_split():
    r = _regions()
    fm.check_region_invariants(r)
    assert r.gain("brow_L") == 0.4 and r.locked("lid_upper_L")
    assert dict(r.gains).keys() == {"brow_R", "brow_L"}  # only gains ≠ 1 are stored
    apart = r.with_link(False).with_gain("brow_R", 1.2)
    assert apart.gain("brow_R") == 1.2 and apart.gain("brow_L") == 0.4
    back = apart.with_link(True)  # switching the link on: L takes R's values (AD-052 §7)
    assert back.gain("brow_L") == 1.2 and back.locked("lid_upper_L")
    fm.check_region_invariants(back)
    assert r.with_gain("brow_R", 9.0).gain("brow_R") == fm.GAIN_MAX and r.with_gain("nose", -1).gain("nose") == 0.0
    assert r.with_gain("brow_R", 1.0).gains == ()  # back to 1: no entry


def test_region_values_are_validated():
    with pytest.raises(fm.ProfileError):
        fm.RegionIntent(gains=(("brow_R", 1.6),))
    with pytest.raises(fm.ProfileError):
        fm.RegionIntent(locks=frozenset({"ear"}))
    with pytest.raises(fm.ProfileError):
        fm.RegionIntent(overrides=(fm.RegionOverride(1, "nose", (0, 0, 0)), fm.RegionOverride(1, "chin", (0, 0, 0))))


def test_overrides_are_sorted_replaced_and_reset_per_region():
    r = _regions()
    assert [o.face for o in r.overrides] == [7, 12]
    r2 = r.with_overrides({12: ("nose", (1.0, 2.0, 3.0))})
    assert r2.override_of() == {7: "none", 12: "nose"}
    assert r2.without_overrides("nose").override_of() == {7: "none"}
    assert r2.without_overrides().overrides == ()
    assert r2.without_overrides(faces={7}).override_of() == {12: "nose"}


def test_the_regions_block_round_trips_and_a_phase_1_file_has_none():
    m = _mapping().with_regions(_regions())
    raw = json.loads(json.dumps(m.intent_dict()))
    assert raw["regions"]["table"] == fm.REGION_TABLE and raw["regions"]["link_sides"] is True
    back = fm.FaceMapping.from_intent(raw, object_id="H")
    assert back == m and back.intent_dict() == raw
    phase1 = _mapping()
    assert "regions" not in phase1.intent_dict()  # a default value writes nothing new
    plain = fm.FaceMapping.from_intent(phase1.intent_dict())
    assert plain.regions == fm.RegionIntent() and plain.regions.gain("chin") == 1.0 and not plain.regions.locks


def test_unknown_region_names_are_kept_verbatim_and_ignored():
    raw = _mapping().with_regions(_regions()).intent_dict()
    raw["regions"]["gains"]["ear_R"] = 0.5
    raw["regions"]["locks"].append("ear_L")
    raw["regions"]["overrides"].append({"face": 99, "region": "ear_R", "rest_centroid": [0, 0, 0]})
    raw["regions"]["future"] = 1
    back = fm.FaceMapping.from_intent(json.loads(json.dumps(raw)))
    assert back.regions.unknown_names() == ("ear_L", "ear_R")
    assert back.regions.gain("ear_R") == 1.0 and 99 not in back.regions.override_of()
    raw["regions"]["locks"].sort()  # the locks are a set: written sorted
    assert back.intent_dict()["regions"] == raw["regions"]  # written back unchanged


def test_a_newer_table_version_is_ignored_and_kept():
    raw = _mapping().with_regions(_regions()).intent_dict()
    raw["regions"]["table_version"] = fm.REGION_TABLE_VERSION + 1
    back = fm.FaceMapping.from_intent(json.loads(json.dumps(raw)))
    r = back.regions
    assert not r.readable and r.gain("brow_R") == 1.0 and not r.locked("lid_upper_R") and r.override_of() == {}
    assert back.intent_dict()["regions"] == raw["regions"]


def test_regions_never_enter_the_inputs_hash():
    m = _mapping()
    h = fm.inputs_sha256(m, {}, {}, CANON)
    assert fm.inputs_sha256(m.with_regions(_regions()), {}, {}, CANON) == h


# -- the sidecar (§8) ---------------------------------------------------------------------------------------------


@dataclass
class Obj:
    name: str
    topo: str = "T"
    rest: str = "R"
    rig: str = "G"


def _prints(obj):
    return {"topology_sha256": obj.topo, "rest_sha256": obj.rest, "rig_sha256": obj.rig}


def _block(objects):
    def block(index, oid):
        obj = dict(objects)[oid]
        return {"object_index": index, "object_name": obj.name, "eye_objects": [], **_prints(obj)}
    return block


def _save(path, doc, objects):
    return fmf.write(path, doc, [oid for oid, _ in objects], _block(objects), {"name": "hybrid", "version": 1}, CANON)


def _scene(tmp_path, name="s.mirai.json"):
    p = tmp_path / name
    p.write_text("{}", encoding="utf-8")
    return p


def test_sidecar_path_follows_the_scene_name(tmp_path):
    assert fmf.sidecar_path(tmp_path / "Gollum_Head_14.mirai.json").name == "Gollum_Head_14.facemap.json"
    assert fmf.sidecar_path(tmp_path / "x.json").name == "x.facemap.json"


def test_no_sidecar_no_document(tmp_path):
    assert fmf.read(_scene(tmp_path), [("A", Obj("Kopf"))], _prints, CANON) is None


def test_round_trip_by_index_with_duplicate_names(tmp_path):
    scene = _scene(tmp_path)
    objects = [("a", Obj("Kopf", topo="X")), ("b", Obj("Kopf")), ("c", Obj("Auge"))]
    doc = fmf.FaceMapDocument(_mapping(object_id="b"), fmf.NEW, dirty=True)
    assert _save(scene, doc, objects) is None and not doc.dirty
    raw = json.loads(fmf.sidecar_path(scene).read_text(encoding="utf-8"))
    assert raw["schema"] == fm.SCHEMA and raw["target"]["object_index"] == 1 and "object_id" not in json.dumps(raw)
    # a load gives new ids in the file's order: the index decides, the name is only a check
    loaded = fmf.read(scene, [("A2", Obj("Kopf", topo="X")), ("B2", Obj("Kopf")), ("C2", Obj("Auge"))], _prints, CANON)
    assert loaded.state == fmf.OK and loaded.mapping.object_id == "B2"
    assert loaded.mapping.correspondences == doc.mapping.correspondences


def test_validation_rows_that_need_no_maths(tmp_path):
    scene = _scene(tmp_path)
    objects = [("a", Obj("Kopf"))]
    _save(scene, fmf.FaceMapDocument(_mapping(object_id="a"), fmf.NEW), objects)
    read = lambda obj: fmf.read(scene, [("n", obj)], _prints, CANON)  # noqa: E731
    assert read(Obj("Kopf")).state == fmf.OK
    rest = read(Obj("Kopf", rest="R2"))
    assert rest.state == fmf.REVIEW and "Form geändert" in rest.reasons[0]
    topo = read(Obj("Kopf", topo="T2"))
    assert topo.state == fmf.REVIEW and "Topologie geändert" in topo.reasons[0] and topo.mapping is not None
    rig = read(Obj("Kopf", rig="G2"))
    assert rig.state == fmf.REVIEW and "Rig geändert" in rig.reasons[0]
    renamed = read(Obj("Anderer Name"))  # same topology: still this head
    assert renamed.state == fmf.OK
    other = read(Obj("Anderer", topo="T9"))
    assert other.state == fmf.REFUSED and other.mapping is None and "anderen Kopf" in other.reasons[0]
    canon = fmf.read(scene, [("n", Obj("Kopf"))], _prints, "d" * 64)
    assert canon.state == fmf.REVIEW and "MediaPipe-Modell" in canon.reasons[0]


def test_a_refused_profile_is_kept_and_written_back_unchanged(tmp_path):
    scene = _scene(tmp_path)
    _save(scene, fmf.FaceMapDocument(_mapping(object_id="a"), fmf.NEW), [("z", Obj("Zahn")), ("a", Obj("Kopf"))])
    before = fmf.sidecar_path(scene).read_text(encoding="utf-8")
    doc = fmf.read(scene, [("x", Obj("Zahn"))], _prints, CANON)  # index 1 is gone
    assert doc.state == fmf.REFUSED and doc.mapping is None
    note = _save(scene, doc, [("x", Obj("Zahn"))])
    assert "unverändert" in note
    assert json.loads(fmf.sidecar_path(scene).read_text(encoding="utf-8")) == json.loads(before)


def test_an_unreadable_sidecar_is_kept_and_renamed_only_for_a_new_mapping(tmp_path):
    scene = _scene(tmp_path)
    path = fmf.sidecar_path(scene)
    path.write_text("{ not json", encoding="utf-8")
    doc = fmf.read(scene, [("a", Obj("Kopf"))], _prints, CANON)
    assert doc.state == fmf.UNREADABLE and "nicht lesbar" in doc.reasons[0]
    assert _save(scene, doc, [("a", Obj("Kopf"))]) is None
    assert path.read_text(encoding="utf-8") == "{ not json"  # a save leaves it alone
    doc.mapping = _mapping(object_id="a")  # the artist made a new mapping
    note = _save(scene, doc, [("a", Obj("Kopf"))])
    assert "unreadable" in note and fmf.unreadable_path(scene).read_text(encoding="utf-8") == "{ not json"
    assert json.loads(path.read_text(encoding="utf-8"))["schema"] == fm.SCHEMA
    wrong = _scene(tmp_path, "w.mirai.json")
    fmf.sidecar_path(wrong).write_text(json.dumps({"schema": "mirai-face-mapping/9"}), encoding="utf-8")
    assert fmf.read(wrong, [("a", Obj("Kopf"))], _prints, CANON).state == fmf.UNREADABLE


def test_head_deleted_writes_the_last_binding_unchanged(tmp_path):
    scene = _scene(tmp_path)
    objects = [("z", Obj("Zahn")), ("a", Obj("Kopf"))]
    doc = fmf.FaceMapDocument(_mapping(object_id="a"), fmf.NEW)
    _save(scene, doc, objects)
    binding = dict(doc.binding)
    note = _save(scene, doc, [("z", Obj("Zahn"))])
    assert "Kopf fehlt" in note
    assert json.loads(fmf.sidecar_path(scene).read_text(encoding="utf-8"))["target"] == binding


def test_save_as_writes_beside_the_new_path_and_leaves_the_old(tmp_path):
    old = _scene(tmp_path)
    objects = [("a", Obj("Kopf"))]
    doc = fmf.FaceMapDocument(_mapping(object_id="a"), fmf.NEW)
    _save(old, doc, objects)
    first = fmf.sidecar_path(old).read_text(encoding="utf-8")
    (tmp_path / "other").mkdir()
    new = _scene(tmp_path / "other", "copy.mirai.json")
    doc.mapping = doc.mapping.removed(1)
    _save(new, doc, objects)
    assert fmf.sidecar_path(new).is_file() and fmf.sidecar_path(old).read_text(encoding="utf-8") == first


def test_character_set_round_trips_through_the_sidecar(tmp_path):
    scene = _scene(tmp_path)
    objects = [("a", Obj("Kopf"))]
    cs = fm.CharacterSet("arkit-33/1", (_char_entry(),))
    doc = fmf.FaceMapDocument(_mapping(object_id="a").with_character_set(cs), fmf.NEW)
    _save(scene, doc, objects)
    raw = json.loads(fmf.sidecar_path(scene).read_text(encoding="utf-8"))
    assert raw["character_set"]["entries"][0]["expression"] == "mouthSmileLeft"
    loaded = fmf.read(scene, [("A2", Obj("Kopf"))], _prints, CANON)
    assert loaded.state == fmf.OK and loaded.mapping.character_set == cs


def test_a_mapping_without_a_character_set_writes_none_of_it(tmp_path):
    scene = _scene(tmp_path)
    objects = [("a", Obj("Kopf"))]
    doc = fmf.FaceMapDocument(_mapping(object_id="a"), fmf.NEW)
    _save(scene, doc, objects)
    raw = json.loads(fmf.sidecar_path(scene).read_text(encoding="utf-8"))
    assert "character_set" not in raw
    loaded = fmf.read(scene, [("A2", Obj("Kopf"))], _prints, CANON)
    assert loaded.mapping.character_set == fm.CharacterSet()
