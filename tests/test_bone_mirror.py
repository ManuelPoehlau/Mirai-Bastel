"""AD-041 slice 4: L/R bone pairs, bone mirroring and the mirrored weight write (`mirai.bone_mirror`,
`controllers.skeleton`, the Weight Room, the two panels' models).

Pinned, pure (no app): the side tokens and the partner's name (German names, `.L`/`.R`, `_L`/`_R`, `Left`/`Right`, case
styles); the geometric check of a pair (`max(seam tolerance, 1 % of the length)`), `MISPLACED` / `NO_PARTNER` / `NO_SIDE`;
mirroring a bone (head, tail, a roll whose frame is the mirror image up to the handedness flip, twice = the original,
a tilted plane too); the mirror plan (a chain, the parent rule, an existing partner updated, the refusals); the pair write
rule `set_pair_weight` (W1-W4 and at most four keys on random values, the total, the equal halves, the parents).

Pinned, in the app on `scenes/Gollum_Head_rigging_test` (the acceptance of the slice): the lid bone "Lid_Oben_Links" with
its head on the left eyeball's centre mirrors to "Lid_Oben_Rechts" (head on the right eyeball's centre, parent "Hals",
mirrored roll, one Undo step); "Auge_Links" / "Auge_Rechts" are a pair; a brush stroke on the left lid under symmetry
writes the right lid bone exactly mirrored (Add / Subtract / Replace / Smooth, a stroke across the plane, the seam rule
W-12); fill and set weight and "Aufräumen" keep it exactly mirrored; "Gewichte spiegeln (L → R)" gives the same result as
painting under symmetry in one Undo step; a bone without a partner stays refused with the AD text; it all survives Undo /
Redo, save / load and a Loop Insert across the lid.
"""

from __future__ import annotations

import dataclasses
import math
import random
from pathlib import Path

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401
from core import Bone, BoneId, Rig, SelectionMode
from core.mesh import LayerKind, Mesh
from core.rig import rest_frame
from gui import bone_model as bm_model
from gui import weight_model as wm_model
from mirai import bone_mirror as bm
from mirai import object_space
from mirai.skin_weights import bone_share, parent_function, set_bone_weight
from mirai.skinning import BonePose, skin_layer
from mirai.symmetry import CorrespondenceState, vertex_correspondence
from tests.interaction_trace import CTRL_Y, CTRL_Z, ESC, HEIGHT, OVERLAYS, WIDTH, Driver, _frame, key
from tests.mesh_invariants import assert_layer_invariants
from tests.rig_support import FALLOFF, SHIFT_S, WEIGHT, hold, weights

SCENE = Path(__file__).resolve().parent.parent / "scenes" / "Gollum_Head_rigging_test.mirai.json"
TOL = 1e-9


# -- pure: names ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name,partner,side", [
    ("Wange_Links", "Wange_Rechts", 0), ("Wange_Rechts", "Wange_Links", 1),
    ("Eye.L", "Eye.R", 0), ("Eye.R", "Eye.L", 1), ("Arm_L", "Arm_R", 0), ("Arm_R", "Arm_L", 1),
    ("Hand Left", "Hand Right", 0), ("Hand Right", "Hand Left", 1),
    ("lid_links", "lid_rechts", 0), ("LID_RECHTS", "LID_LINKS", 1), ("Lid.l", "Lid.r", 0), ("Lid_LEFT", "Lid_RIGHT", 0),
    ("Auge_Links", "Auge_Rechts", 0), ("Lid_Oben_Rechts", "Lid_Oben_Links", 1),
])
def test_the_side_tokens_and_the_partner_name(name, partner, side) -> None:
    split = bm.split_side(name)
    assert split is not None and split.side == side
    assert bm.partner_name(name) == partner
    assert bm.partner_name(partner) == name  # an involution


@pytest.mark.parametrize("name", ["Hals", "Kiefer", "Left", "L", "Links", "Wange", "Auge_Links2", "Lid_Oben", "Arm-L", "ArmL",
                                  "Bone 1", "Eye_Lid", "Wange_Linke"])
def test_a_name_without_a_side_token_has_no_partner(name) -> None:
    assert bm.split_side(name) is None and bm.partner_name(name) is None


# -- pure: pairs ------------------------------------------------------------------------------------------------------


def _rig(*bones) -> Rig:
    rig = Rig()
    ids = {}
    for name, parent, head, tail, *roll in bones:
        rig, bid = rig.with_new_bone(name, head, tail, parent=None if parent is None else ids[parent],
                                     roll=roll[0] if roll else 0.0)
        ids[name] = bid
    return rig


def _id(rig, name):
    return next(b.id for b in rig.bones if b.name == name)


def test_pair_states_and_the_geometric_check() -> None:
    plane = bm.WORLD_YZ
    rig = _rig(
        ("Hals", None, (0, 0, 0), (0, 1, 0)),
        ("Wange_Links", "Hals", (-1, 1, 0.5), (-1.5, 0.5, 0.7)),
        ("Wange_Rechts", "Hals", (1, 1, 0.5), (1.5, 0.5, 0.7)),
        ("Stirn_Links", "Hals", (-1, 2, 0.5), (-1.5, 2.5, 0.7)),
        ("Stirn_Rechts", "Hals", (1, 2, 0.5), (1.9, 2.5, 0.7)),       # same name pattern, not mirrored
        ("Nase_Links", "Hals", (-0.2, 1.5, 1.0), (-0.3, 1.2, 1.2)),   # no Nase_Rechts
        ("Ohr", "Hals", (-2, 1, 0), (-2.5, 1, 0)),                    # off the plane, no side in the name
    )
    info = {b.name: bm.pair_info(rig, b.id, plane, TOL) for b in rig.bones}
    assert info["Hals"].state is bm.PairState.ON_PLANE and info["Hals"].partner == _id(rig, "Hals") and info["Hals"].ok
    assert info["Wange_Links"].state is bm.PairState.PAIR and info["Wange_Links"].partner == _id(rig, "Wange_Rechts")
    assert info["Wange_Rechts"].state is bm.PairState.PAIR and info["Wange_Rechts"].partner == _id(rig, "Wange_Links")
    assert info["Wange_Links"].ok and not info["Nase_Links"].ok
    assert info["Stirn_Rechts"].state is bm.PairState.MISPLACED and info["Stirn_Links"].state is bm.PairState.MISPLACED
    assert "liegt nicht gespiegelt" in info["Stirn_Links"].note and "'Stirn_Rechts'" in info["Stirn_Links"].note
    assert info["Nase_Links"].state is bm.PairState.NO_PARTNER and "'Nase_Rechts'" in info["Nase_Links"].note
    assert info["Ohr"].state is bm.PairState.NO_SIDE
    for name in ("Nase_Links", "Ohr", "Stirn_Links"):  # the AD §6 refusal, every case
        text = bm.symmetry_refusal_text(info[name])
        assert text is not None and "Shift+S" in text
    assert "braucht Spiegel-Knochen – ‚Knochen spiegeln‘ im Bone-Panel" in bm.symmetry_refusal_text(info["Nase_Links"])
    assert bm.symmetry_refusal_text(info["Wange_Links"]) is None and bm.symmetry_refusal_text(info["Hals"]) is None


def test_the_pair_tolerance_is_a_percent_of_the_bone_length() -> None:
    plane = bm.WORLD_YZ
    for off, state in ((0.004, bm.PairState.PAIR), (0.02, bm.PairState.MISPLACED)):  # a bone of length ~1.0
        rig = _rig(("A_Links", None, (-1, 0, 0), (-1, 1, 0)), ("A_Rechts", None, (1 + off, 0, 0), (1, 1, 0)))
        assert bm.pair_info(rig, _id(rig, "A_Links"), plane, TOL).state is state
        assert bm.pair_info(rig, _id(rig, "A_Rechts"), plane, TOL).state is state  # symmetric in the two bones
    # the seam tolerance wins on a tiny bone
    rig = _rig(("A_Links", None, (-1, 0, 0), (-1, 0.0001, 0)), ("A_Rechts", None, (1.0005, 0, 0), (1, 0.0001, 0)))
    assert bm.pair_info(rig, _id(rig, "A_Links"), plane, 1e-3).state is bm.PairState.PAIR
    assert bm.pair_info(rig, _id(rig, "A_Links"), plane, 1e-9).state is bm.PairState.MISPLACED


def test_all_pairs_lists_each_pair_once_left_token_first() -> None:
    rig = _rig(
        ("Hals", None, (0, 0, 0), (0, 1, 0)),
        ("Wange_Rechts", "Hals", (1, 1, 0.5), (1.5, 0.5, 0.7)),   # created first: still listed as (left, right)
        ("Wange_Links", "Hals", (-1, 1, 0.5), (-1.5, 0.5, 0.7)),
        ("Lid.R", "Hals", (1, 2, 0), (1, 2.5, 0)), ("Lid.L", "Hals", (-1, 2, 0), (-1, 2.5, 0)),
    )
    pairs = bm.all_pairs(rig, bm.WORLD_YZ, TOL)
    names = [(rig.bone(a).name, rig.bone(b).name) for a, b in pairs]
    assert names == [("Wange_Links", "Wange_Rechts"), ("Lid.L", "Lid.R")]


# -- pure: mirroring a bone ---------------------------------------------------------------------------------------------


def _columns(bone: Bone):
    rows, _ = rest_frame(bone)
    return [tuple(rows[i][c] for i in range(3)) for c in range(3)]


def _random_plane(rng) -> bm.MirrorPlane:
    n = np.array([rng.uniform(-1, 1) for _ in range(3)])
    n /= np.linalg.norm(n)
    return bm.MirrorPlane(tuple(rng.uniform(-1, 1) for _ in range(3)), tuple(n))


@pytest.mark.parametrize("seed", range(6))
def test_mirroring_a_bone_mirrors_head_tail_and_the_frame_and_twice_is_the_original(seed) -> None:
    rng = random.Random(seed)
    plane = bm.WORLD_YZ if seed == 0 else _random_plane(rng)
    for _ in range(20):
        head = tuple(rng.uniform(-2, 2) for _ in range(3))
        tail = tuple(rng.uniform(-2, 2) for _ in range(3))
        bone = Bone(BoneId(0), "B_Links", None, head, tail, rng.uniform(-math.pi, math.pi))
        h, t, roll = bm.mirror_bone_geometry(bone, plane)
        mirrored = dataclasses.replace(bone, head=h, tail=t, roll=roll)
        assert h == pytest.approx(plane.reflect(head), abs=1e-12) and t == pytest.approx(plane.reflect(tail), abs=1e-12)
        (x, y, z), (mx, my, mz) = _columns(bone), _columns(mirrored)
        assert my == pytest.approx(plane.reflect_direction(y), abs=1e-9)  # the bone's direction mirrors
        assert mz == pytest.approx(plane.reflect_direction(z), abs=1e-9)  # z mirrors
        assert mx == pytest.approx(tuple(-c for c in plane.reflect_direction(x)), abs=1e-9)  # x flips (handedness)
        h2, t2, roll2 = bm.mirror_bone_geometry(mirrored, plane)
        again = dataclasses.replace(mirrored, head=h2, tail=t2, roll=roll2)
        assert h2 == pytest.approx(head, abs=1e-12) and t2 == pytest.approx(tail, abs=1e-12)
        assert math.isclose(math.cos(roll2 - bone.roll), 1.0, abs_tol=1e-9)  # the roll, modulo 2 pi
        assert np.allclose(_columns(again), _columns(bone), atol=1e-9)


def test_a_bone_with_roll_zero_in_the_xz_plane_mirrors_to_roll_zero_and_a_roll_to_its_negative() -> None:
    for roll in (0.0, 0.4, -1.1):
        bone = Bone(BoneId(0), "B_Links", None, (-0.17, 0.49, 0.2), (-0.18, 0.5, 0.39), roll)
        _, _, mirrored = bm.mirror_bone_geometry(bone, bm.WORLD_YZ)
        assert mirrored == pytest.approx(-roll, abs=1e-12)


# -- pure: the mirror plan --------------------------------------------------------------------------------------------


def _chain_rig() -> Rig:
    return _rig(
        ("Hals", None, (0, 0, 0), (0, 1, 0)),
        ("Arm_Links", "Hals", (-0.5, 1, 0), (-1.5, 1, 0), 0.2),
        ("Unterarm_Links", "Arm_Links", (-1.5, 1, 0), (-2.5, 0.8, 0.1)),
        ("Hand_Links", "Unterarm_Links", (-2.5, 0.8, 0.1), (-3.0, 0.7, 0.1)),
    )


def test_mirroring_a_chain_makes_the_partners_with_mirrored_parents() -> None:
    rig = _chain_rig()
    plane = bm.WORLD_YZ
    plan = bm.plan_mirror(rig, _id(rig, "Arm_Links"), plane, TOL)
    assert plan.refusal is None and [s.name for s in plan.steps] == ["Arm_Rechts", "Unterarm_Rechts", "Hand_Rechts"]
    result = bm.apply_plan(rig, plan)
    assert result.created == ("Arm_Rechts", "Unterarm_Rechts", "Hand_Rechts") and not result.updated
    new = result.rig
    parents = {b.name: (None if b.parent is None else new.bone(b.parent).name) for b in new.bones}
    assert parents["Arm_Rechts"] == "Hals"  # an on-plane parent stays
    assert parents["Unterarm_Rechts"] == "Arm_Rechts" and parents["Hand_Rechts"] == "Unterarm_Rechts"
    assert len({b.name for b in new.bones}) == len(new.bones) == 7
    for left in ("Arm", "Unterarm", "Hand"):  # every pair is a pair now
        info = bm.pair_info(new, _id(new, f"{left}_Links"), plane, TOL)
        assert info.state is bm.PairState.PAIR and new.bone(info.partner).name == f"{left}_Rechts"
    # a bone along X references its roll to the world Z axis (rest_frame): there x flips relative to the reference, roll' = pi - roll
    assert math.cos(new.bone(_id(new, "Arm_Rechts")).roll - (math.pi - 0.2)) == pytest.approx(1.0, abs=1e-12)


def test_the_mirror_of_a_parent_that_exists_is_the_new_bones_parent_else_the_same_parent() -> None:
    rig = _chain_rig()
    plane = bm.WORLD_YZ
    # the right arm exists: the forearm hangs under it
    with_arm = bm.apply_plan(rig, bm.plan_mirror(rig, _id(rig, "Arm_Links"), plane, TOL)).rig
    rig2 = _rig(("Hals", None, (0, 0, 0), (0, 1, 0)), ("Arm_Links", "Hals", (-0.5, 1, 0), (-1.5, 1, 0)),
                ("Arm_Rechts", "Hals", (0.5, 1, 0), (1.5, 1, 0)),
                ("Lid_Links", "Arm_Links", (-1.0, 1.1, 0), (-1.2, 1.3, 0)))
    plan = bm.plan_mirror(rig2, _id(rig2, "Lid_Links"), plane, TOL)
    new = bm.apply_plan(rig2, plan).rig
    assert new.bone(_id(new, "Lid_Rechts")).parent == _id(new, "Arm_Rechts") and not plan.shared_parents
    # the arm's partner exists: the forearm (and the hand) of the mirrored branch hang under it
    plan = bm.plan_mirror(with_arm, _id(with_arm, "Unterarm_Links"), plane, TOL)
    new = bm.apply_plan(with_arm, plan).rig
    assert new.bone(_id(new, "Unterarm_Rechts")).parent == _id(new, "Arm_Rechts") and not plan.shared_parents
    assert new.bone(_id(new, "Hand_Rechts")).parent == _id(new, "Unterarm_Rechts")
    # no mirror of the parent yet: the same parent, and the plan says so
    lonely = _rig(("Arm_Links", None, (-0.5, 1, 0), (-1.5, 1, 0)), ("Hand_Links", "Arm_Links", (-1.5, 1, 0), (-2, 1, 0)))
    plan = bm.plan_mirror(lonely, _id(lonely, "Hand_Links"), plane, TOL)
    assert plan.shared_parents == ("Arm_Links",)
    new = bm.apply_plan(lonely, plan).rig
    assert new.bone(_id(new, "Hand_Rechts")).parent == _id(new, "Arm_Links")


def test_an_existing_partner_is_updated_not_duplicated() -> None:
    rig = _rig(("Hals", None, (0, 0, 0), (0, 1, 0)), ("Lid_Links", "Hals", (-1, 1, 0), (-1.2, 1.3, 0.1), 0.3),
               ("Lid_Rechts", None, (5, 5, 5), (5, 6, 5)))  # somewhere else, no parent
    plan = bm.plan_mirror(rig, _id(rig, "Lid_Links"), bm.WORLD_YZ, TOL)
    result = bm.apply_plan(rig, plan)
    assert result.updated == ("Lid_Rechts",) and not result.created
    assert len(result.rig.bones) == 3 and result.rig.bone_id_counter == rig.bone_id_counter  # no new id
    right = result.rig.bone(_id(rig, "Lid_Rechts"))
    assert right.head == (1.0, 1.0, 0.0) and right.tail == (1.2, 1.3, 0.1) and right.roll == pytest.approx(-0.3)
    assert right.parent == _id(rig, "Hals") and right.id == _id(rig, "Lid_Rechts")
    # run again: nothing changes
    again = bm.apply_plan(result.rig, bm.plan_mirror(result.rig, _id(rig, "Lid_Links"), bm.WORLD_YZ, TOL))
    assert again.unchanged == ("Lid_Rechts",) and not again.created and not again.updated and again.rig == result.rig


def test_the_mirror_plan_refusals() -> None:
    rig = _rig(("Hals", None, (0, 0, 0), (0, 1, 0)), ("Ohr", "Hals", (-1, 1, 0), (-1.5, 1, 0)),
               ("Arm_Links", "Hals", (-0.5, 1, 0), (-1.5, 1, 0)), ("Hand", "Arm_Links", (-1.5, 1, 0), (-2, 1, 0)),
               ("Kopf_Links", "Hals", (-1, 2, 0), (-1, 3, 0)), ("Kopf_Rechts", "Kopf_Links", (1, 2, 0), (1, 3, 0)),
               ("Mitte", "Arm_Links", (0, 1.2, 0), (0, 1.8, 0)))
    plane = bm.WORLD_YZ
    plan = bm.plan_mirror(rig, _id(rig, "Ohr"), plane, TOL)
    assert plan.refusal == "Name braucht eine Seite (_Links …): 'Ohr'" and not plan.steps
    plan = bm.plan_mirror(rig, _id(rig, "Arm_Links"), plane, TOL)  # a descendant without a side
    assert plan.refusal is not None and "'Hand'" in plan.refusal and "_Links" in plan.refusal
    plan = bm.plan_mirror(rig, _id(rig, "Hals"), plane, TOL)  # on the plane
    assert plan.refusal is not None and "Symmetrie-Ebene" in plan.refusal
    plan = bm.plan_mirror(rig, _id(rig, "Kopf_Links"), plane, TOL)  # both sides in the branch
    assert plan.refusal is not None and "'Kopf_Rechts'" in plan.refusal
    # a descendant on the plane is its own mirror: left alone
    rig3 = _rig(("Arm_Links", None, (-0.5, 1, 0), (-1.5, 1, 0)), ("Mitte", "Arm_Links", (0, 1.2, 0), (0, 1.8, 0)),
                ("Ring_Links", "Mitte", (-0.2, 1.5, 0), (-0.3, 1.6, 0)))
    plan = bm.plan_mirror(rig3, _id(rig3, "Arm_Links"), plane, TOL)
    assert plan.refusal is None and [s.name for s in plan.steps] == ["Arm_Rechts", "Ring_Rechts"]
    assert plan.on_plane == (_id(rig3, "Mitte"),)
    new = bm.apply_plan(rig3, plan).rig
    assert new.bone(_id(new, "Ring_Rechts")).parent == _id(new, "Mitte")
    # a re-parent that would make a cycle is a ValueError, not a broken rig
    cyc = _rig(("Lid_Rechts", None, (1, 1, 0), (1, 2, 0)), ("Lid_Links", "Lid_Rechts", (-1, 1, 0), (-1, 2, 0)))
    plan = bm.plan_mirror(cyc, _id(cyc, "Lid_Links"), plane, TOL)
    with pytest.raises(ValueError):
        bm.apply_plan(cyc, plan)


# -- pure: the pair write rule ----------------------------------------------------------------------------------------


def _value(rng, keys, total=None):
    ks = rng.sample(keys, rng.randint(0, min(4, len(keys))))
    ws = [rng.random() for _ in ks]
    s = sum(ws)
    scale = (rng.random() if total is None else total) / s if s else 0.0
    return tuple(sorted((k, w * scale) for k, w in zip(ks, ws) if w * scale > 0.0))


def _parent_of(parents):
    return lambda k: parents.get(k)


@pytest.mark.parametrize("seed", range(5))
def test_set_pair_weight_keeps_w1_to_w4_and_splits_the_total_equally(seed) -> None:
    rng = random.Random(seed)
    parents = {1: 0, 2: 0, 3: 1, 4: 2, 5: None, 6: 5, 7: 1}
    parent_of = _parent_of(parents)
    for _ in range(300):
        value = _value(rng, [0, 1, 2, 3, 4, 5, 6, 7])
        a, b = rng.choice([(1, 2), (3, 4), (6, 7), (7, 3)])
        total = rng.choice([0.0, 1.0, rng.random(), rng.random()])
        out = bm.set_pair_weight(value, a, b, total, parent_of)
        shares = dict(out)
        assert len(out) <= 4 and [k for k, _ in out] == sorted(k for k, _ in out)
        assert all(w > 0.0 for _, w in out) and sum(shares.values()) <= 1.0 + 1e-9
        assert shares.get(a, 0.0) == shares.get(b, 0.0) == pytest.approx(total / 2.0, abs=1e-12)
        if len(value) < 3 and total > 0.0:  # nothing was dropped: the others kept their proportions when raised
            old_total = bone_share(value, a) + bone_share(value, b)
            if total > old_total:
                others = {k: w for k, w in value if k not in (a, b)}
                scale = (1.0 - total) / (1.0 - old_total)
                for k, w in others.items():
                    if w * scale > 0.0:
                        assert shares[k] == pytest.approx(w * scale, abs=1e-12)
                    else:
                        assert k not in shares


def test_set_pair_weight_examples() -> None:
    parent_of = _parent_of({1: 0, 2: 0})
    # raise from nothing: the object's share shrinks, the pair splits the total
    assert bm.set_pair_weight((), 1, 2, 0.6, parent_of) == ((1, 0.3), (2, 0.3))
    # (S, 0) -> the same total shared: the mirror op at a seam vertex, idempotent
    shared = bm.set_pair_weight(((1, 0.8),), 1, 2, 0.8, parent_of)
    assert shared == ((1, 0.4), (2, 0.4))
    assert bm.set_pair_weight(shared, 1, 2, 0.8, parent_of) == shared
    # lower: the freed share goes to the parent (the same parent for both), the rest is untouched
    out = dict(bm.set_pair_weight(((1, 0.3), (2, 0.3), (5, 0.2)), 1, 2, 0.2, parent_of))
    assert out == pytest.approx({0: 0.4, 1: 0.1, 2: 0.1, 5: 0.2})
    # lower to 0: the pair is gone and the parent holds it
    assert dict(bm.set_pair_weight(((1, 0.3), (2, 0.3)), 1, 2, 0.0, parent_of)) == pytest.approx({0: 0.6})
    # different parents: half each; a root pair: the object's share
    assert dict(bm.set_pair_weight(((1, 0.5), (2, 0.5)), 1, 2, 0.0, _parent_of({1: 8, 2: 9}))) == pytest.approx({8: 0.5, 9: 0.5})
    assert bm.set_pair_weight(((1, 0.5), (2, 0.5)), 1, 2, 0.0, _parent_of({})) == ()
    # four keys: the pair keeps two, the two largest others stay, the dropped share goes to them and the object proportionally
    out = dict(bm.set_pair_weight(((3, 0.1), (4, 0.2), (5, 0.3), (6, 0.1)), 1, 2, 0.2, _parent_of({})))
    assert out == pytest.approx({1: 0.1, 2: 0.1, 4: 0.2, 5: 0.3})  # (the object keeps 0.3 of the remainder)
    with pytest.raises(ValueError):
        bm.set_pair_weight((), 1, 2, 1.5, parent_of)


# -- the Gollum scene -------------------------------------------------------------------------------------------------


def _share(value, bone):
    return bone_share(value, int(bone))


def gollum(driver=Driver) -> Driver:
    d = driver("cube")
    app = d.app
    app.load_scene("file", scene_path=SCENE, **OVERLAYS)
    app.set_viewport_size(WIDTH, HEIGHT)
    _frame(app)
    app.camera.set_view(0.0, 0.15)
    app.update_viewport(0)
    return d


def _eye(app, name):
    return next(o for o in app.scene.objects.values() if o.name == name)


def _bone(app, name):
    return next(b for b in app.scene.rig.bones if b.name == name)


def _click_on(d, point, jitter=(0.0, 0.0)):
    x, y = d.app.camera.project_to_screen(point, WIDTH, HEIGHT)
    d.motion(x + jitter[0], y + jitter[1])
    d.click(x + jitter[0], y + jitter[1])


def lid_bone(d: Driver, roll: float = 0.0) -> BoneId:
    """"Lid_Oben_Links" made with the chain tool under "Hals": its head snapped to the left eyeball's centre."""
    app = d.app
    hals = _bone(app, "Hals")
    centre = object_space.pivot_world(_eye(app, "Auge_Links"))
    app.select_bone(hals.id)
    assert app.start_bone_chain()
    _click_on(d, centre, jitter=(4.0, -3.0))
    assert app._skeleton.chain.anchor == centre
    _click_on(d, (centre[0] - 0.01, centre[1] + 0.12, centre[2] + 0.1))
    app.end_bone_chain()
    bone = app.scene.rig.bones[-1]
    assert bone.head == centre and bone.parent == hals.id
    assert app.rename_bone(bone.id, "Lid_Oben_Links")
    if roll:
        assert app.edit_bone(bone.id, roll=roll)
    return bone.id


def lid_pair(d: Driver, roll: float = 0.0) -> tuple[BoneId, BoneId]:
    left = lid_bone(d, roll)
    assert d.app.mirror_bones(left)
    return left, _bone(d.app, "Lid_Oben_Rechts").id


def assert_mirrored(mesh, left, right, exact: bool = True) -> int:
    """Every vertex's (left, right) shares are the swapped shares of its partner; a seam vertex holds equal halves. Returns
    the number of vertices that carry either bone."""
    w = weights(mesh)
    carrying = 0
    for v, c in vertex_correspondence(mesh).items():
        a, b = _share(w.get(v, ()), left), _share(w.get(v, ()), right)
        carrying += bool(a or b)
        if c.state is CorrespondenceState.PAIRED:
            pv = w.get(c.partner, ())
            same = (lambda x, y: x == y) if exact else (lambda x, y: math.isclose(x, y, abs_tol=1e-12))
            assert same(_share(pv, right), a) and same(_share(pv, left), b), (v, c.partner)
        elif c.state is CorrespondenceState.SEAM:
            assert a == b, v
    return carrying


def eye_vertex(app, dx=0.0, dy=0.06, dz=0.12, side=-1.0):
    """The mesh vertex nearest to a point above the (left, side -1) eyeball's centre."""
    mesh = app.scene.mesh
    c = object_space.pivot_world(_eye(app, "Auge_Links" if side < 0 else "Auge_Rechts"))
    target = np.array([c[0] + dx, c[1] + dy, c[2] + dz])
    ids = list(mesh.all_vertex_ids())
    P = np.array([mesh.vertex_position(v) for v in ids])
    return ids[int(np.argmin(np.sum((P - target) ** 2, axis=1)))]


def screen_of(app, v) -> tuple[float, float]:
    x, y = app.camera.project_to_screen(tuple(app.scene.mesh.vertex_position(v)), WIDTH, HEIGHT)
    assert app._weight_room.hit(x, y) is not None
    return x, y


def stroke(d, x, y, steps: int = 5, dx: float = 4.0, release: bool = True) -> None:
    d.motion(x, y)
    d.press()
    for i in range(1, steps + 1):
        d.motion(x + dx * i, y)
    if release:
        d.release()


def room(d: Driver, bone: BoneId, **brush) -> None:
    app = d.app
    d.tap(key("1"))
    app.select_bone(bone)
    assert app.open_weight_room(), app.status_message
    app.set_weight_brush(**{"radius_step": 8, "flow": 1.0, **brush})


# -- the acceptance: the lid bone and its mirror ----------------------------------------------------------------------


def test_the_eye_bones_of_the_scene_are_a_pair() -> None:
    d = gollum()
    app = d.app
    left, right = _bone(app, "Auge_Links"), _bone(app, "Auge_Rechts")
    assert left.head[0] < 0.0 < right.head[0]  # the scene's "Links" lies at -X: the names decide, not the sign
    skeleton = app._skeleton
    assert skeleton.pair_info(left.id).state is bm.PairState.PAIR and skeleton.pair_info(left.id).partner == right.id
    assert skeleton.pair_info(right.id).partner == left.id
    assert skeleton.pair_info(_bone(app, "Hals").id).state is bm.PairState.ON_PLANE
    assert bm.all_pairs(app.scene.rig, skeleton.mirror_plane(), skeleton.mirror_tolerance()) == [(left.id, right.id)]
    app.select_bone(left.id)
    assert app.bone_pair_text == "Paar: 'Auge_Rechts'"


def test_a_lid_bone_mirrors_to_the_other_eyeball_with_the_same_parent_and_a_mirrored_roll() -> None:
    d = gollum()
    app = d.app
    left_id = lid_bone(d, roll=0.4)
    app.select_bone(left_id)
    assert "braucht Spiegel-Knochen" in app.bone_pair_text and app.bone_mirror_blocker is None
    history = len(app.history)
    assert app.mirror_bones()
    assert len(app.history) == history + 1  # one Undo step
    left, right = app.scene.rig.bone(left_id), _bone(app, "Lid_Oben_Rechts")
    centre = object_space.pivot_world(_eye(app, "Auge_Rechts"))
    assert math.dist(right.head, centre) <= TOL  # the right eyeball's centre
    assert right.parent == _bone(app, "Hals").id == left.parent
    assert right.roll == pytest.approx(-0.4, abs=1e-12)
    (x, y, z), (mx, my, mz) = _columns(left), _columns(right)
    plane = app._skeleton.mirror_plane()
    assert my == pytest.approx(plane.reflect_direction(y), abs=1e-9) and mz == pytest.approx(plane.reflect_direction(z), abs=1e-9)
    assert math.dist(right.tail, plane.reflect(left.tail)) <= TOL
    assert app.current_bone == left_id  # the current bone does not change
    assert app._skeleton.pair_info(left_id).state is bm.PairState.PAIR and app.bone_pair_text == "Paar: 'Lid_Oben_Rechts'"
    assert not app.status_message.startswith("Knochen spiegeln:") or "neu: 'Lid_Oben_Rechts'" in app.status_message
    # Undo takes the bone away, Redo brings the very same one back
    rig_after = app.scene.rig
    d.tap(CTRL_Z)
    assert [b.name for b in app.scene.rig.bones].count("Lid_Oben_Rechts") == 0
    d.tap(CTRL_Y)
    assert app.scene.rig == rig_after
    # a second time: nothing to do
    assert not app.mirror_bones() and "schon gespiegelt" in app.status_message and len(app.history) == history + 1


def test_an_existing_partner_follows_the_source_when_mirrored_again() -> None:
    d = gollum()
    app = d.app
    left, right = lid_pair(d, roll=0.2)
    assert app.edit_bone(left, roll=0.9, tail=tuple(c + 0.02 for c in app.scene.rig.bone(left).tail))
    assert app._skeleton.pair_info(left).state is bm.PairState.MISPLACED
    assert "liegt nicht gespiegelt" in app.bone_pair_text
    n = len(app.scene.rig.bones)
    assert app.mirror_bones(left)
    assert len(app.scene.rig.bones) == n and "aktualisiert: 'Lid_Oben_Rechts'" in app.status_message
    assert app._skeleton.pair_info(left).state is bm.PairState.PAIR
    assert app.scene.rig.bone(right).roll == pytest.approx(-0.9, abs=1e-12)


def test_mirroring_bones_is_refused_with_the_reasons() -> None:
    d = gollum()
    app = d.app
    app.select_bone(_bone(app, "Hals").id)
    assert "Symmetrie-Ebene" in app.bone_mirror_blocker and not app.mirror_bones()
    left = lid_bone(d)
    assert app.rename_bone(left, "Lid_Oben")
    app.select_bone(left)
    assert app.bone_mirror_blocker == "Name braucht eine Seite (_Links …): 'Lid_Oben'"
    assert app.rename_bone(left, "Lid_Oben_Links")
    app.select_bone(left)
    app._skeleton.set_pose({left: BonePose(translation=(0.0, 0.0, 0.01))})
    assert app.posed and "posed" in app.bone_mirror_blocker
    before = app.scene.rig
    assert not app.mirror_bones() and app.scene.rig == before


# -- brush strokes under symmetry -------------------------------------------------------------------------------------


def lid_room(operation="add", **brush):
    d = gollum()
    left, right = lid_pair(d)
    room(d, left, operation=operation, **brush)
    return d, left, right


def test_a_stroke_on_the_left_lid_under_symmetry_paints_the_right_lid_exactly_mirrored() -> None:
    d, left, right = lid_room()
    app = d.app
    mesh = app.scene.mesh
    assert app.weight_paint_blocker is None
    before = weights(mesh)
    history = len(app.history)
    x, y = screen_of(app, eye_vertex(app))
    stroke(d, x, y)
    assert len(app.history) == history + 1  # one Undo step
    painted = assert_mirrored(mesh, left, right)
    assert painted >= 10
    w = weights(mesh)
    lefts = {v for v, val in w.items() if _share(val, left) > 0.0 and _share(val, right) == 0.0}
    rights = {v for v, val in w.items() if _share(val, right) > 0.0 and _share(val, left) == 0.0}
    assert lefts and rights and len(lefts) == len(rights)  # a side each, none across the plane
    assert all(mesh.vertex_position(v)[0] < 0.0 for v in lefts) and all(mesh.vertex_position(v)[0] > 0.0 for v in rights)
    # the rest of the weights (Kiefer, Hals) follow the write rule: W1-W4 hold everywhere
    assert_layer_invariants(mesh)
    d.tap(CTRL_Z)
    assert weights(mesh) == before
    d.tap(CTRL_Y)
    assert assert_mirrored(mesh, left, right) == painted


@pytest.mark.parametrize("operation,value", [("subtract", 1.0), ("replace", 0.35), ("smooth", 1.0)])
def test_every_operation_keeps_the_pair_exactly_mirrored(operation, value) -> None:
    d, left, right = lid_room(operation="add", flow=0.8, radius_step=9)
    app = d.app
    mesh = app.scene.mesh
    x, y = screen_of(app, eye_vertex(app))
    stroke(d, x, y, steps=6)
    base = assert_mirrored(mesh, left, right)
    app.set_weight_brush(operation=operation, value=value, flow=0.6)
    snapshot = weights(mesh)
    stroke(d, x + 6, y + 2, steps=6)
    assert weights(mesh) != snapshot, operation
    assert assert_mirrored(mesh, left, right) > 0 and base > 0
    assert_layer_invariants(mesh)
    for _ in range(2):  # both strokes back: nothing of the lid is left
        d.tap(CTRL_Z)
    assert not any(_share(val, left) or _share(val, right) for val in weights(mesh).values())


def test_esc_rolls_a_pair_stroke_back_exactly() -> None:
    d, left, right = lid_room()
    app = d.app
    mesh = app.scene.mesh
    before = weights(mesh)
    history = len(app.history)
    x, y = screen_of(app, eye_vertex(app))
    stroke(d, x, y, release=False)
    app._weight_room.frame()
    assert weights(mesh) != before
    d.tap(ESC)
    assert weights(mesh) == before and len(app.history) == history


def seam_vertex_in_front(app):
    mesh = app.scene.mesh
    seam = [v for v, c in vertex_correspondence(mesh).items() if c.state is CorrespondenceState.SEAM]
    return max(seam, key=lambda v: (mesh.vertex_position(v)[2], mesh.vertex_position(v)[1]))


def test_a_stroke_across_the_plane_is_exactly_mirrored_and_a_seam_vertex_shares_the_pair_total() -> None:
    """W-12: at a seam vertex the pair's total is written as one bone and split equally; the vertices beside it take the
    bone of their own side last, so the whole dab is the mirror image of itself."""
    d, left, right = lid_room(radius_step=11, flow=1.0)
    app = d.app
    mesh = app.scene.mesh
    seam = seam_vertex_in_front(app)
    x, y = screen_of(app, seam)
    stroke(d, x, y, steps=2)
    assert_mirrored(mesh, left, right)
    value = mesh.layer_value(skin_layer(mesh), seam)
    assert _share(value, left) == _share(value, right) > 0.0
    assert _share(value, left) + _share(value, right) == pytest.approx(1.0, abs=1e-9)  # Add, full strength: total 1
    # beside the seam, each side's own bone is the larger one
    w = weights(mesh)
    for v, c in vertex_correspondence(mesh).items():
        if c.state is CorrespondenceState.PAIRED and (_share(w.get(v, ()), left) or _share(w.get(v, ()), right)):
            own, other = (left, right) if mesh.vertex_position(v)[0] < 0.0 else (right, left)
            assert _share(w[v], own) >= _share(w[v], other), v


def test_the_pair_write_applies_the_own_sides_bone_last() -> None:
    d = gollum()
    app = d.app
    left, right = lid_pair(d)
    mesh = app.scene.mesh
    pair = app._skeleton.pair_write(mesh, left)
    assert pair is not None and (pair.bone, pair.partner) == (left, right)
    u = next(v for v, p in pair.mirror.items() if mesh.vertex_position(v)[0] < 0.0)
    pu = pair.mirror[u]
    assert pair.order(u) == (right, left) and pair.order(pu) == (left, right)
    assert pair.write((), u, 1.0, 1.0) == ((int(left), 1.0),)  # both raised to 1: the vertex's own bone wins
    assert pair.write((), pu, 1.0, 1.0) == ((int(right), 1.0),)
    assert pair.write((), u, 0.3, None) == ((int(left), 0.3),) and pair.write((), u, None, 0.2) == ((int(right), 0.2),)
    assert app._skeleton.pair_write(mesh, _bone(app, "Hals").id) is None  # a bone on the plane has no pair write


# -- fill, set weight, clean -------------------------------------------------------------------------------------------


def select_around(app, v, radius=0.035):
    mesh = app.scene.mesh
    p = np.array(mesh.vertex_position(v))
    chosen = {u for u in mesh.all_vertex_ids() if np.linalg.norm(np.array(mesh.vertex_position(u)) - p) < radius}
    app.selection.mode = SelectionMode.VERTEX
    app.selection.vertices = chosen
    return chosen


def test_fill_from_a_selection_writes_the_partner_bone_mirrored() -> None:
    d = gollum()
    app = d.app
    left, right = lid_pair(d)
    d.tap(key("1"))
    app.select_bone(left)
    mesh = app.scene.mesh
    chosen = select_around(app, eye_vertex(app))
    assert all(mesh.vertex_position(u)[0] < 0.0 for u in chosen)  # one side only: under symmetry no refusal now
    history = len(app.history)
    assert app.fill_weights_value(12.0), app.status_message
    assert len(app.history) == history + 1 and "gespiegelt" in app.status_message
    assert assert_mirrored(mesh, left, right) >= 2 * len(chosen)
    w = weights(mesh)
    assert all(_share(w[u], left) > 0.0 for u in chosen)  # the selection carries the bone
    assert not any(_share(w.get(u, ()), right) for u in chosen)
    d.tap(CTRL_Z)
    assert not any(_share(val, left) or _share(val, right) for val in weights(mesh).values())


def test_set_weight_with_and_without_soft_mirrors_the_partner() -> None:
    d = gollum()
    app = d.app
    left, right = lid_pair(d)
    d.tap(key("1"))
    app.select_bone(left)
    mesh = app.scene.mesh
    chosen = select_around(app, eye_vertex(app))
    assert app.set_weight_value(0.6), app.status_message
    assert assert_mirrored(mesh, left, right) == 2 * len(chosen)
    w = weights(mesh)
    assert all(_share(w[u], left) == pytest.approx(0.6) for u in chosen)
    d.tap(key("o"))  # Soft on: the plain field of the selection, its mirror image on the other side
    assert app.soft_settings.enabled
    assert app.set_weight_value(0.9), app.status_message
    assert assert_mirrored(mesh, left, right) > 2 * len(chosen)
    assert_layer_invariants(mesh)


def test_a_selection_on_the_seam_shares_the_pair_total_equally() -> None:
    d = gollum()
    app = d.app
    left, right = lid_pair(d)
    d.tap(key("1"))
    app.select_bone(left)
    mesh = app.scene.mesh
    seam = seam_vertex_in_front(app)
    app.selection.mode = SelectionMode.VERTEX
    app.selection.vertices = {seam}
    assert app.set_weight_value(0.8), app.status_message
    value = mesh.layer_value(skin_layer(mesh), seam)
    assert _share(value, left) == _share(value, right) == pytest.approx(0.4)  # the total 0.8, shared
    assert_mirrored(mesh, left, right)


def test_clean_keeps_a_symmetric_weight_set_exactly_symmetric() -> None:
    d, left, right = lid_room(flow=0.07, radius_step=10)  # a weak stroke: many small residues at the rim
    app = d.app
    mesh = app.scene.mesh
    x, y = screen_of(app, eye_vertex(app))
    stroke(d, x, y, steps=8)
    w = weights(mesh)
    small = [v for v, val in w.items() if 0.0 < _share(val, left) < 0.01]
    assert small
    assert_mirrored(mesh, left, right)
    history = len(app.history)
    assert app.clean_weights_value(0.01), app.status_message
    assert len(app.history) == history + 1
    after = weights(mesh)
    assert not any(0.0 < _share(val, left) < 0.01 or 0.0 < _share(val, right) < 0.01 for val in after.values())
    assert assert_mirrored(mesh, left, right) > 0
    assert_layer_invariants(mesh)


def test_clean_is_mirror_equivariant_on_mirrored_hierarchies() -> None:
    """"Aufräumen" needs no pair rule: a cut only lowers, the cuts of a vertex commute, so a vertex and its partner (the
    same shares with the bones swapped) clean to mirror images - also when equal shares tie and the bones' keys differ in
    order (the smaller key goes first on one side and the larger on the other)."""
    from mirai.skin_weights import clean_value

    parents = {0: None, 1: 0, 2: 0, 3: 1, 4: 2, 5: 3, 6: 4, 7: None, 8: 7}  # 1/2, 3/4, 5/6 are pairs; 0, 7, 8 are not
    swap = {1: 2, 2: 1, 3: 4, 4: 3, 5: 6, 6: 5, 0: 0, 7: 7, 8: 8}
    parent_of = parents.get
    rng = random.Random(2)
    values = [0.002, 0.004, 0.004, 0.006, 0.009, 0.0095, 0.3, 0.2]  # many equal small shares
    checked = 0
    for _ in range(20000):
        a = tuple(sorted((k, rng.choice(values)) for k in rng.sample(list(parents), rng.randint(1, 4))))
        if sum(w for _, w in a) > 1.0:
            continue
        b = tuple(sorted((swap[k], w) for k, w in a))
        mirrored_clean = tuple(sorted((swap[k], w) for k, w in clean_value(a, 0.01, parent_of)))
        assert mirrored_clean == clean_value(b, 0.01, parent_of), (a, b)
        checked += 1
    assert checked > 10000


def test_the_held_fill_and_set_weight_keys_mirror_too() -> None:
    """The keys `7` and `8` (hold + mouse) run the same gestures as the panel's buttons: a pair writes its partner."""
    d = gollum()
    app = d.app
    left, right = lid_pair(d)
    d.tap(key("1"))
    app.select_bone(left)
    mesh = app.scene.mesh
    chosen = select_around(app, eye_vertex(app))
    d.motion(WIDTH * 0.5, HEIGHT * 0.5)
    history = len(app.history)
    hold(d, FALLOFF, ((20, 0), (10, 0)))
    assert len(app.history) == history + 1 and "gespiegelt" in app.status_message, app.status_message
    assert assert_mirrored(mesh, left, right) >= 2 * len(chosen)
    d.tap(CTRL_Z)
    hold(d, WEIGHT, ((90, 0),))
    assert len(app.history) == history + 1 and "gespiegelt" in app.status_message, app.status_message
    assert assert_mirrored(mesh, left, right) == 2 * len(chosen)


def test_the_eye_links_keep_working_and_a_mirror_never_pulls_an_eye_bone_off_its_eyeball() -> None:
    """AD-036: an eye follows its eye bone only while the bone's head is the eyeball's centre. The scene's eye bones are a
    pair, so mirroring one says "already mirrored"; if the left bone is moved, mirroring it would move the right bone's head
    off the right eyeball - refused as a whole."""
    d = gollum()
    app = d.app
    for name in ("Auge_Links", "Auge_Rechts"):
        app.selection.mode = SelectionMode.OBJECT
        app.selection.objects = {_eye(app, name).id}
        assert app.link_selected_to_bone(_bone(app, name).id), app.status_message
    links = {n: _eye(app, n).bone for n in ("Auge_Links", "Auge_Rechts")}
    d.tap(key("1"))
    app.select_bone(_bone(app, "Auge_Links").id)
    rig = app.scene.rig
    assert not app.mirror_bones() and "schon gespiegelt" in app.status_message and app.scene.rig == rig
    assert app.bone_mirror_blocker is None  # (the button is on; the operation finds nothing to do)
    left = _bone(app, "Auge_Links")
    assert app.edit_bone(left.id, head=tuple(c + 0.002 for c in left.head))  # the left eye bone moved (rest edit)
    rig = app.scene.rig
    history = len(app.history)
    assert not app.mirror_bones() and "Augenknochen" in app.status_message
    assert app.scene.rig == rig and len(app.history) == history  # nothing was touched
    assert {n: _eye(app, n).bone for n in links} == links
    # a lid bone beside the eyes mirrors as ever, the links stay
    d.tap(CTRL_Z)
    lid = lid_bone(d)
    assert app.mirror_bones(lid)
    assert {n: _eye(app, n).bone for n in links} == links


# -- "Gewichte spiegeln (L → R)" --------------------------------------------------------------------------------------


def test_mirroring_the_weights_gives_the_result_of_painting_under_symmetry_in_one_undo_step() -> None:
    d, left, right = lid_room()
    app = d.app
    mesh = app.scene.mesh
    x, y = screen_of(app, eye_vertex(app))
    base = weights(mesh)
    stroke(d, x, y)
    painted_symmetric = weights(mesh)
    d.tap(CTRL_Z)
    assert weights(mesh) == base
    for _ in range(3):  # X -> Y -> Z -> off
        d.tap(SHIFT_S)
    assert mesh.symmetry_definition is None
    assert app.weights_mirror_blocker() is not None and "Shift+S" in app.weights_mirror_blocker()
    stroke(d, x, y)
    one_sided = weights(mesh)
    assert any(_share(val, left) for val in one_sided.values()) and not any(_share(val, right) for val in one_sided.values())
    d.tap(SHIFT_S)  # symmetry X again
    assert mesh.symmetry_definition is not None and app.weights_mirror_blocker() is None
    history = len(app.history)
    assert app.mirror_weights_value(), app.status_message
    assert len(app.history) == history + 1  # one Undo step
    assert weights(mesh) == painted_symmetric
    assert not app.mirror_weights_value() and "nichts zu ändern" in app.status_message and len(app.history) == history + 1
    d.tap(CTRL_Z)
    assert weights(mesh) == one_sided
    d.tap(CTRL_Y)
    assert weights(mesh) == painted_symmetric


def test_mirroring_the_weights_shares_the_total_at_the_seam_and_is_idempotent() -> None:
    d = gollum()
    app = d.app
    left, right = lid_pair(d)
    mesh = app.scene.mesh
    lid = skin_layer(mesh)
    seam = seam_vertex_in_front(app)
    d.tap(key("1"))
    mesh.set_layer_value(lid, seam, ((int(left), 0.6),))
    app.select_bone(left)
    assert app.mirror_weights_value(), app.status_message
    value = mesh.layer_value(lid, seam)
    assert _share(value, left) == _share(value, right) == pytest.approx(0.3)
    assert not app.mirror_weights_value()  # idempotent: nothing left to do


def test_mirroring_the_weights_of_every_pair_and_its_refusals() -> None:
    """Pairs are written one after the other by the write rule (path dependent, AD-028 §3.4): vertices that carry one pair
    bone each come out as exact mirror images (a vertex with two pair bones takes them in turn)."""
    d = gollum()
    app = d.app
    left, right = lid_pair(d)
    mesh = app.scene.mesh
    lid = skin_layer(mesh)
    eye_l, eye_r = _bone(app, "Auge_Links").id, _bone(app, "Auge_Rechts").id
    v, v2 = eye_vertex(app), eye_vertex(app, dy=-0.06, dz=0.1)
    corr = vertex_correspondence(mesh)
    pv, pv2 = corr[v].partner, corr[v2].partner
    d.tap(key("1"))
    for u in (v, v2, pv, pv2):  # a clean base: nothing but the object's share
        mesh.set_layer_value(lid, u, ())
    mesh.set_layer_value(lid, v, ((int(left), 0.3),))
    mesh.set_layer_value(lid, v2, ((int(eye_l), 0.4),))
    app.select_bone(_bone(app, "Hals").id)  # a bone on the plane: no counterpart
    assert "Symmetrie-Ebene" in app.weights_mirror_blocker() and not app.mirror_weights_value()
    assert app.weights_mirror_blocker(True) is None
    history = len(app.history)
    assert app.mirror_weights_value(all_pairs=True), app.status_message
    assert len(app.history) == history + 1  # all pairs, one Undo step
    assert mesh.layer_value(lid, pv) == ((int(right), 0.3),) and mesh.layer_value(lid, pv2) == ((int(eye_r), 0.4),)
    assert_mirrored(mesh, left, right) and assert_mirrored(mesh, eye_l, eye_r)
    # a lone bone without a partner: refused with the reason
    lone = app.scene.rig.with_new_bone("Wange_Links", (-0.3, 0.3, 0.3), (-0.4, 0.2, 0.4))[0]
    app.scene.rig = lone
    app.select_bone(_bone(app, "Wange_Links").id)
    assert "braucht Spiegel-Knochen" in app.weights_mirror_blocker() and not app.mirror_weights_value()
    # symmetry off: the plane is not known to the mesh
    app.select_bone(left)
    for _ in range(3):
        d.tap(SHIFT_S)
    assert "Shift+S" in app.weights_mirror_blocker()


# -- refusals and symmetry off ----------------------------------------------------------------------------------------


def test_a_bone_without_a_partner_stays_refused_under_symmetry_and_paints_with_it_off() -> None:
    d = gollum()
    app = d.app
    mesh = app.scene.mesh
    left = lid_bone(d)  # no mirror yet
    room(d, left)
    blocker = app.weight_paint_blocker
    assert blocker is not None and "braucht Spiegel-Knochen – ‚Knochen spiegeln‘ im Bone-Panel" in blocker
    assert "Lid_Oben_Rechts" in blocker and "Shift+S" in blocker
    history = len(app.history)
    x, y = screen_of(app, eye_vertex(app))
    stroke(d, x, y)
    assert len(app.history) == history and app.status_message.startswith("Weight Room: ")
    assert app.weight_room_text.endswith("gesperrt")
    # the fill and the set weight say the same
    d.tap(key("1"))
    select_around(app, eye_vertex(app))
    assert not app.fill_weights_value(10.0) and "braucht Spiegel-Knochen" in app.status_message
    # a partner that is not mirrored
    assert app.close_weight_room()
    assert app.mirror_bones(left)
    right = _bone(app, "Lid_Oben_Rechts")
    assert app.edit_bone(right.id, tail=tuple(c + 0.05 for c in right.tail))
    app.select_bone(left)
    assert "liegt nicht gespiegelt" in app._skeleton.symmetry_refusal(left)
    assert not app.set_weight_value(0.5) and "liegt nicht gespiegelt" in app.status_message
    # symmetry off: the bone paints on its own
    for _ in range(3):
        d.tap(SHIFT_S)
    assert app.weight_room_refusal() is None and app._skeleton.symmetry_refusal(left) is None
    assert app.open_weight_room()
    app.set_weight_brush(radius_step=8, flow=1.0)
    stroke(d, x, y)
    w = weights(mesh)
    assert any(_share(v, left) for v in w.values()) and not any(_share(v, right.id) for v in w.values())


def test_a_bone_on_the_plane_still_paints_both_sides_with_itself() -> None:
    """Unchanged by slice 4: the jaw bone writes itself at the partner vertices, no pair is involved."""
    d = gollum()
    app = d.app
    kiefer = _bone(app, "Kiefer").id
    room(d, kiefer, flow=0.5)
    assert app.weight_paint_blocker is None and app._skeleton.pair_write(app.scene.mesh, kiefer) is None
    app.select_bone(kiefer)
    v = eye_vertex(app, dy=-0.2, dz=0.2)
    x, y = screen_of(app, v)
    stroke(d, x, y)
    w = weights(app.scene.mesh)
    for u, c in vertex_correspondence(app.scene.mesh).items():
        if c.state is CorrespondenceState.PAIRED:
            assert w.get(u) == w.get(c.partner)


# -- the panels' models -----------------------------------------------------------------------------------------------


def test_the_panels_models_show_the_pair_and_run_the_two_actions() -> None:
    d = gollum()
    app = d.app
    left = lid_bone(d)
    app.select_bone(left)
    st = bm_model.state(app)
    assert "braucht Spiegel-Knochen" in st.pair_text and st.mirror_blocker is None
    assert st.weights_mirror_blocker is not None  # no partner yet
    assert bm_model.mirror_bones(app)
    st = bm_model.state(app)
    assert st.pair_text == "Paar: 'Lid_Oben_Rechts'" and st.weights_mirror_blocker is None
    assert st.weights_mirror_all_blocker is None
    assert app.open_weight_room()
    ws = wm_model.state(app)
    assert ws.pair_text == "Paar: 'Lid_Oben_Rechts'" and ws.mirror_blocker is None and ws.mirror_all_blocker is None
    history = len(app.history)
    assert not wm_model.mirror_weights(app)  # nothing painted: nothing to mirror
    assert len(app.history) == history
    app.select_bone(_bone(app, "Hals").id)
    ws = wm_model.state(app)
    assert "liegt auf der Symmetrie-Ebene" in ws.pair_text and "Symmetrie-Ebene" in ws.mirror_blocker


# -- the scenario: Undo / Redo, save / load, a Loop Insert across the lid ---------------------------------------------


def run_lid_scenario(tmp_path, driver=Driver) -> None:
    d = gollum(driver)
    app = d.app
    mesh = app.scene.mesh
    start_state = ({k: v for k, v in mesh.export_state().items() if not k.endswith("_counter")}, app.scene.rig)
    start_depth = len(app.history)
    left, right = lid_pair(d, roll=0.3)
    assert app.open_weight_room()
    app.select_bone(left)
    app.set_weight_brush(radius_step=9, flow=1.0)
    x, y = screen_of(app, eye_vertex(app))
    stroke(d, x, y, steps=6)
    painted = assert_mirrored(mesh, left, right)
    assert painted >= 10
    d.tap(key("1"))
    assert app.close_weight_room()

    # a Loop Insert across the lid: an edge between two weighted vertices of the left lid; symmetry replays it on the right
    d.tap(key("2"))
    lid = skin_layer(mesh)
    carrying = {v for v, val in mesh.layer_items(lid) if _share(val, left) > 0.0}
    edge = next(e for e in sorted(mesh.all_edge_ids(), key=int)
                if set(mesh.edge_vertices(e)) <= carrying and all(mesh.vertex_position(v)[0] < -0.05 for v in mesh.edge_vertices(e)))
    ref = Mesh.from_state(mesh.export_state())
    app.selection.mode = SelectionMode.EDGE
    app.selection.edges = {edge}
    d.tap(key("i"))
    assert app.status_message.startswith("Loop Insert"), app.status_message
    new = [v for v in mesh.all_vertex_ids() if not ref.is_valid_vertex(v)]
    assert len(new) >= 4
    assert_layer_invariants(mesh)
    assert assert_mirrored(mesh, left, right) > painted  # the new points carry both lids, exactly mirrored
    mids = {}
    for e in ref.all_edge_ids():
        a, b = ref.edge_vertices(e)
        mids[tuple(x * 0.5 + y * 0.5 for x, y in zip(ref.vertex_position(a), ref.vertex_position(b)))] = (a, b)
    blended = [v for v in new if tuple(mesh.vertex_position(v)) in mids]
    assert blended
    for v in blended:  # the edge blend of §3.5 at the middle of an edge, for both lids
        a, b = mids[tuple(mesh.vertex_position(v))]
        for bone in (left, right):
            expected = 0.5 * _share(ref.layer_value(skin_layer(ref), a), bone) + 0.5 * _share(ref.layer_value(skin_layer(ref), b), bone)
            assert _share(mesh.layer_value(lid, v), bone) == pytest.approx(expected, abs=1e-12)

    end = (mesh.export_state(), app.scene.rig)
    depth = len(app.history) - start_depth
    for _ in range(depth):
        d.tap(CTRL_Z)
    assert ({k: v for k, v in mesh.export_state().items() if not k.endswith("_counter")}, app.scene.rig) == start_state
    for _ in range(depth):
        d.tap(CTRL_Y)
    assert (mesh.export_state(), app.scene.rig) == end

    path = tmp_path / "lid.mirai.json"
    assert app.save_scene_file(path), app.status_message
    app.load_scene("file", scene_path=path, **OVERLAYS)
    loaded = app.scene.mesh
    assert loaded.export_state() == end[0] and app.scene.rig == end[1]
    assert assert_mirrored(loaded, left, right) > painted
    pairs = bm.all_pairs(app.scene.rig, app._skeleton.mirror_plane(), app._skeleton.mirror_tolerance())
    assert (left, right) in pairs and len(pairs) == 2  # the eyes and the lids


def test_the_lid_scenario_survives_undo_redo_save_load_and_a_loop_insert(tmp_path) -> None:
    run_lid_scenario(tmp_path)


def test_can_run_is_pure_through_the_lid_scenario(tmp_path) -> None:
    """AD-027 E5 (iv) on this scenario, as for the jaw: every command from every source asked twice after every event - the
    same answer, the same observation."""
    from tests.test_interaction_structure import _PurityDriver

    run_lid_scenario(tmp_path, _PurityDriver)
