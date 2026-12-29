"""AD-053 §13 slice 3, the pure parts of the capture import: `capture.importer` (take -> sampled tracks: time not
index, held face gaps, jaw / lid / gaze mappings promoted from `track_to_keys.py`, bound vs unbound expressions),
`capture.compose` (import, re-solve, binding conversion), `capture.source` (the layer's provenance text),
`capture.regions` and `capture.sync` (the video ↔ timeline mapping). Synthetic arrays only."""

from __future__ import annotations

import dataclasses
import math
from types import SimpleNamespace

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401
from core.animation import Animation, AnimationLayer, Channel, Key, SampledTrack, Track
from core.ids import BoneId, LayerId, ObjectId
from core.rig import JawControl, LidControl
from mirai.animation import channels as kinds
from mirai.capture import compose, importer, regions, sync
from mirai.capture import source as csrc
from mirai.capture.track_csv import EyeColumns

HEAD = ObjectId(3)
JAW_BONE, EYE_L, EYE_R = BoneId(1), BoneId(5), BoneId(6)


def _rot_x(deg: float):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return ((1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c))


def _rig(jaw_open_deg=20.0, lids=True):
    names = {JAW_BONE: "Kiefer", EYE_L: "Bone_Auge_Links", EYE_R: "Bone_Auge_Rechts"}
    return SimpleNamespace(
        jaw_controls=(JawControl(JAW_BONE, None if jaw_open_deg is None else _rot_x(jaw_open_deg)),),
        lid_controls=(LidControl(EYE_L), LidControl(EYE_R)) if lids else (),
        bone=lambda b: SimpleNamespace(name=names[b]))


def _eyes(n, gaze_x=0.0, gaze_y=0.0, closure=0.1, face=1.0, width=30.0):
    def col(v):
        return np.full(n, float(v)) if np.isscalar(v) else np.asarray(v, dtype=np.float64)
    closure = col(closure)
    return EyeColumns(face=col(face), gaze_x=col(gaze_x), gaze_y=col(gaze_y), closure={"L": closure, "R": closure},
                      eye_width_px=col(width))


def _plan(n=4, fps=30.0, t_ms=None, weights=None, jaw=None, names=("mouthSmileLeft",), face=None, eyes=None,
          rig=None, head=HEAD, bound=None, start=1, offset_s=0.0, **kw):
    t_ms = np.arange(n) * 1000.0 / 30.0 if t_ms is None else np.asarray(t_ms, dtype=np.float64)
    face = np.ones(n, bool) if face is None else np.asarray(face, bool)
    rows = np.nonzero(face)[0]
    weights = np.zeros((len(rows), len(names))) if weights is None else np.asarray(weights, dtype=np.float64)
    jaw = np.zeros(len(rows)) if jaw is None else np.asarray(jaw, dtype=np.float64)
    opts = importer.Options(fps=fps, start=start, offset_s=offset_s, **kw)
    return importer.plan(t_ms=t_ms, face=face, rows=rows, weights=weights, jaw_deg=jaw, names=names, eyes=eyes,
                         rig=_rig() if rig is None else rig, head=head, bound={} if bound is None else bound, opts=opts)


def _sample(plan, kind, ref=None):
    for s in plan.samples:
        if s.channel.kind == kind and (ref is None or s.channel.ref == ref):
            return s
    raise AssertionError(f"no {kind} {ref}")


# -- time, not index --------------------------------------------------------------------------------------------------


def test_frames_cover_the_take_by_its_real_time():
    plan = _plan(n=31, fps=24.0)  # 1 s at 30 fps -> 25 animation frames at 24 fps
    assert plan.frames == 25
    assert all(s.start == 1 and len(s.values) == 25 for s in plan.samples)


def test_values_between_two_rows_are_linear_in_time_with_uneven_steps():
    t = [0.0, 10.0, 100.0]  # VFR: 10 ms then 90 ms
    w = [[0.0], [0.0], [0.9]]
    plan = _plan(n=3, t_ms=t, weights=w, fps=20.0)  # frames at 0, 50, 100 ms
    smile = _sample(plan, kinds.EXPRESSION, ("mouthSmileLeft",))
    assert smile.values == (0.0, 40.0, 90.0)  # 50 ms is 4/9 of the way from 10 to 100 ms: 0.9 · 4/9 = 40 %


def test_rows_without_a_face_hold_the_last_good_value():
    face = [True, True, False, False, True]
    w = [[0.2], [0.4], [0.8]]
    plan = _plan(n=5, fps=30.0, face=face, weights=w)
    smile = _sample(plan, kinds.EXPRESSION, ("mouthSmileLeft",))
    assert smile.values == (20.0, 40.0, 40.0, 40.0, 80.0)


def test_lane_range_and_offset_cut_the_take():
    t = np.arange(61) * 1000.0 / 30.0  # 2 s
    opts = importer.Options(fps=30.0, start=10, offset_s=0.5)
    plan = importer.plan(t_ms=t, face=np.ones(61, bool), rows=np.arange(61), weights=np.zeros((61, 1)),
                         jaw_deg=np.zeros(61), names=("jawOpen",), eyes=None, rig=_rig(), head=HEAD, bound={},
                         opts=opts, last_s=1.0)
    assert plan.frames == 16  # 0.5 … 1.0 s at 30 fps
    assert all(s.start == 10 for s in plan.samples)


# -- jaw, lids, gaze (P-10: the promoted track_to_keys mappings) ------------------------------------------------------


def test_jaw_is_the_split_angle_as_a_share_of_the_controls_open_angle():
    plan = _plan(n=3, jaw=[0.0, 10.0, 30.0], rig=_rig(jaw_open_deg=20.0))
    jaw = _sample(plan, kinds.JAW_OPEN)
    assert jaw.channel == kinds.jaw_channel(JAW_BONE)
    assert jaw.values == (0.0, 50.0, 100.0)  # 30° clamps at 100 %


def test_jaw_without_an_open_pose_is_left_out_with_a_note():
    plan = _plan(n=3, jaw=[0.0, 10.0, 30.0], rig=_rig(jaw_open_deg=None))
    assert not any(s.channel.kind == kinds.JAW_OPEN for s in plan.samples)
    assert any("Kiefer" in note for note in plan.notes)


def test_lids_map_closure_to_blink_percent_and_the_viewers_left_to_the_left_token():
    n = 3
    plan = _plan(n=n, eyes=_eyes(n, closure=[0.1, 0.475, 0.85], face=[1, 1, 0]), face=[True, True, False],
                 weights=np.zeros((2, 1)), jaw=np.zeros(2))
    left = _sample(plan, kinds.LID, (EYE_L, "blink"))
    right = _sample(plan, kinds.LID, (EYE_R, "blink"))
    assert left.values[:2] == (0.0, 50.0)
    assert left.values[2] == 0.0  # no face: open (the script's rule)
    assert right.values == left.values


def test_gaze_is_gain_times_gaze_x_clamped_and_held_while_a_lid_is_closed():
    n = 12
    gx = np.full(n, 0.5)
    gx[6] = -2.0  # on a closed frame: ignored
    closure = np.full(n, 0.1)
    closure[6] = 0.9
    plan = _plan(n=n, eyes=_eyes(n, gaze_x=gx, closure=closure), gaze_smooth=1, hold_pad=0,
                 weights=np.zeros((n, 1)), jaw=np.zeros(n))
    yaw = _sample(plan, kinds.GAZE, (kinds.YAW,))
    assert all(v == pytest.approx(17.5) for v in yaw.values)  # 35 · 0.5, the closed frame held
    wide = _plan(n=n, eyes=_eyes(n, gaze_x=3.0), weights=np.zeros((n, 1)), jaw=np.zeros(n))
    assert max(_sample(wide, kinds.GAZE, (kinds.YAW,)).values) == 45.0


# -- the gaze height (AD-053 §20.1) ------------------------------------------------------------------------------------


def _height(eyes, n, weights=None, **kw):
    plan = _plan(n=n, eyes=eyes, weights=weights, gaze_smooth=1, hold_pad=0, **kw)
    return np.array(_sample(plan, kinds.GAZE, (kinds.PITCH,)).values)


def _with(eyes, **kw):
    return dataclasses.replace(eyes, **{k: np.asarray(v, dtype=np.float64) for k, v in kw.items()})


def test_gaze_height_follows_up_and_down_from_the_neutral_look():
    n = 40
    y = np.full(n, 0.5)  # a constant offset (camera above the eyes) is not a look up
    y[20:25], y[30:35] = 0.9, 0.1
    weights = np.zeros((n, 1))
    weights[20:] = 0.8  # the neutral frames are the ones without an expression
    v = _height(_eyes(n, gaze_y=y), n, weights)
    assert np.allclose(v[:20], 0.0) and np.allclose(v[20:25], 10.0) and np.allclose(v[30:35], -10.0)  # 25 · ±0.4


def test_the_neutral_look_comes_from_the_calm_frames_not_from_the_most_frequent_ones():
    n = 40
    y = np.full(n, -0.4)
    y[:10] = 0.2
    weights = np.full((n, 1), 0.8)
    weights[:10] = 0.0
    assert np.allclose(_height(_eyes(n, gaze_y=y), n, weights)[:10], 0.0)


def test_wide_and_narrow_lids_do_not_move_the_gaze_height():
    n = 40
    gap, y = np.full(n, 0.30), np.full(n, 0.5)
    gap[20:25], y[20:25] = 0.45, 0.5 - 0.65 * 0.5  # wide eyes, looking straight: the landmarks read „down“
    gap[30:35], y[30:35] = 0.15, 0.5 + 0.30 * 0.5  # half-closed: they read „up“
    v = _height(_with(_eyes(n, gaze_y=y), openness=gap), n)
    assert np.allclose(v, 0.0, atol=1e-6)
    raw = _height(_with(_eyes(n, gaze_y=y), openness=gap), n, lid_leak=(0.0, 0.0))
    assert raw[22] < -7.0 and raw[32] > 3.0  # the test bites without the correction


def test_a_look_down_with_lowered_lids_is_not_held_but_a_blink_is():
    n = 40
    y, closure = np.zeros(n), np.full(n, 0.1)
    y[10:20], closure[10:20] = -0.8, 0.6
    y[30:32], closure[30:32] = 1.5, 1.0
    v = _height(_eyes(n, gaze_y=y, closure=closure), n)
    assert np.all(v[10:20] < -15.0)
    assert np.allclose(v[30:32], v[29])


def test_a_lost_iris_is_held():
    n = 40
    y, score = np.zeros(n), np.zeros(n)
    y[10:15] = -1.4  # the landmarks jump, MediaPipe's own score does not
    y[25:30], score[25:30] = -0.4, -0.3  # a real look down: both move
    v = _height(_with(_eyes(n, gaze_y=y), score_y=score), n)
    assert np.allclose(v[10:15], 0.0) and np.allclose(v[25:30], -10.0)


def test_a_csv_without_a_height_writes_no_height_channel():
    plan = _plan(n=5, eyes=_eyes(5, gaze_x=0.2, gaze_y=np.nan))
    refs = [s.channel.ref for s in plan.samples if s.channel.kind == kinds.GAZE]
    assert refs == [(kinds.YAW,)]


def test_no_eyes_in_the_scene_means_no_gaze_channels():
    n = 4
    plan = importer.plan(t_ms=np.arange(n) * 33.3, face=np.ones(n, bool), rows=np.arange(n),
                         weights=np.zeros((n, 1)), jaw_deg=np.zeros(n), names=("jawOpen",), eyes=_eyes(n, 0.3),
                         rig=_rig(), head=HEAD, bound={}, opts=importer.Options(fps=30.0, start=1), has_eyes=False)
    assert not any(s.channel.kind == kinds.GAZE for s in plan.samples)


# -- expressions -----------------------------------------------------------------------------------------------------


def test_bound_names_go_to_their_target_unbound_ones_to_expression_channels():
    names = ("mouthSmileLeft", "browInnerUp")
    plan = _plan(n=2, names=names, weights=[[0.5, 0.25], [1.0, 0.0]], bound={"mouthSmileLeft": LayerId(12)})
    smile = _sample(plan, kinds.MORPH)
    assert smile.channel == kinds.morph_channel(HEAD, 12)
    assert smile.values == (50.0, 100.0)
    brow = _sample(plan, kinds.EXPRESSION, ("browInnerUp",))
    assert brow.channel.object == HEAD and brow.values == (25.0, 0.0)
    assert plan.bound == ("mouthSmileLeft",) and plan.unbound == ("browInnerUp",)
    assert plan.expressions == {12: "mouthSmileLeft"}


def test_without_a_head_there_are_no_expression_channels_and_a_note():
    plan = _plan(n=2, head=None)
    assert not any(s.channel.kind in (kinds.EXPRESSION, kinds.MORPH) for s in plan.samples)
    assert any("Kopf" in note for note in plan.notes)


# -- compose ---------------------------------------------------------------------------------------------------------


def _source(sha="a" * 64, start=1, frames=3, expressions=None, muted_regions=None):
    return csrc.CaptureSource(take_name="take.facemesh.npz", take_sha256=sha, fps=30.0, start=start, frames=frames,
                              expressions={} if expressions is None else expressions,
                              muted_regions={} if muted_regions is None else muted_regions)


def test_new_capture_on_a_scene_without_animation_takes_the_rate_and_covers_the_take():
    plan = _plan(n=91, fps=30.0)  # 3 s
    after, layer_id = compose.new_capture(None, plan, _source(frames=plan.frames))
    assert after.fps == 30.0 and after.start == 1 and after.end == 91
    layer = after.layer(layer_id)
    assert layer.mode == "replace" and layer.outside == "none" and layer.samples == plan.samples
    assert isinstance(csrc.of(layer), csrc.CaptureSource)


def test_new_capture_grows_the_range_but_never_shrinks_it():
    plan = _plan(n=4)
    long = Animation(fps=30.0, start=1, end=500)
    after, _ = compose.new_capture(long, plan, _source())
    assert after.end == 500
    short = Animation(fps=30.0, start=1, end=2)
    assert compose.new_capture(short, plan, _source())[0].end == 4


def test_replace_capture_keeps_id_name_weight_mute_and_channel_weights():
    plan = _plan(n=3)
    animation, layer_id = compose.new_capture(None, plan, _source())
    layer = animation.layer(layer_id)
    jaw = kinds.jaw_channel(JAW_BONE)
    tuned = layer.with_channel_weight(jaw, 0.5)
    animation = animation.with_layer(type(layer)(**{**tuned.__dict__, "weight": 0.7, "muted": True}))
    new_plan = _plan(n=3, jaw=[5.0, 5.0, 5.0])
    after = compose.replace_capture(animation, layer_id, new_plan, _source(sha="b" * 64))
    changed = after.layer(layer_id)
    assert changed.samples == new_plan.samples
    assert (changed.name, changed.weight, changed.muted) == (layer.name, 0.7, True)
    assert changed.channel_weight(jaw) == 0.5
    assert csrc.of(changed).take_sha256 == "b" * 64


def test_binding_converts_the_expression_channel_and_moves_its_weight():
    names = ("browInnerUp",)
    plan = _plan(n=2, names=names, weights=[[0.3], [0.6]])
    animation, layer_id = compose.new_capture(None, plan, _source())
    brow = Channel(kinds.EXPRESSION, ("browInnerUp",), object=HEAD)
    layer = animation.layer(layer_id).with_channel_weight(brow, 0.25)
    animation = animation.with_layer(layer)
    assert compose.unbound_names(animation) == ("browInnerUp",)
    after = compose.convert_expressions(animation, HEAD, {"browInnerUp": LayerId(40)})
    converted = after.layer(layer_id)
    morph = kinds.morph_channel(HEAD, 40)
    assert converted.sample(morph).values == (30.0, 60.0)
    assert converted.sample(brow) is None
    assert converted.channel_weight(morph) == 0.25
    assert csrc.of(converted).expressions == {40: "browInnerUp"}
    assert compose.unbound_names(after) == ()


def test_binding_leaves_other_heads_and_unnamed_expressions_alone():
    plan = _plan(n=2, names=("browInnerUp",), weights=[[0.3], [0.6]])
    animation, _ = compose.new_capture(None, plan, _source())
    assert compose.convert_expressions(animation, ObjectId(99), {"browInnerUp": LayerId(40)}) == animation
    assert compose.convert_expressions(animation, HEAD, {"mouthSmileLeft": LayerId(40)}) == animation
    assert compose.convert_expressions(None, HEAD, {"browInnerUp": LayerId(40)}) is None


def test_one_target_for_two_expressions_takes_the_stronger_value():
    """§21.3: the import used to fail here (two samples on one channel)."""
    plan = _plan(n=2, names=("mouthSmileLeft", "mouthSmileRight"), weights=[[0.3, 0.1], [0.2, 0.6]],
                 bound={"mouthSmileLeft": LayerId(40), "mouthSmileRight": LayerId(40)})
    morphs = [s for s in plan.samples if s.channel.kind == kinds.MORPH]
    assert len(morphs) == 1 and morphs[0].values == (30.0, 60.0)
    assert plan.bound == ("mouthSmileLeft", "mouthSmileRight") and plan.unbound == ()
    assert plan.expressions == {40: "mouthSmileLeft"}
    assert any("teilen sich ein Ziel" in note for note in plan.notes)
    animation, _ = compose.new_capture(None, plan, _source())
    assert compose.unbound_names(animation) == ()


def _bound_capture():
    """A capture layer whose browInnerUp drives target 40, with a hand layer that has a key on it."""
    plan = _plan(n=2, names=("browInnerUp",), weights=[[0.3], [0.6]], bound={"browInnerUp": LayerId(40)})
    animation, layer_id = compose.new_capture(None, plan, _source(expressions=plan.expressions))
    old = kinds.morph_channel(HEAD, 40)
    hand = csrc.HandSource(layer_id, "c" * 64, "take")
    animation = animation.with_new_layer("Hand", "add", tracks=(Track(old, (Key(1, 12.0),)),), source=hand.to_text())
    layer = animation.layer(layer_id).with_channel_weight(old, 0.5)
    return animation.with_layer(layer), layer_id, old


def test_another_target_takes_the_curve_and_the_hand_keys_along():
    animation, layer_id, old = _bound_capture()
    after = compose.convert_expressions(animation, HEAD, {"browInnerUp": LayerId(41)})
    new = kinds.morph_channel(HEAD, 41)
    capture, hand = after.layers
    assert capture.sample(old) is None and capture.sample(new).values == (30.0, 60.0)
    assert capture.channel_weight(new) == 0.5 and csrc.of(capture).expressions == {41: "browInnerUp"}
    assert hand.track(old) is None and hand.track(new).keys == animation.layers[1].track(old).keys


def test_an_unbound_expression_waits_with_its_curve():
    animation, layer_id, old = _bound_capture()
    after = compose.convert_expressions(animation, HEAD, {"browInnerUp": None})
    waiting = Channel(kinds.EXPRESSION, ("browInnerUp",), object=HEAD)
    capture, hand = after.layers
    assert capture.sample(old) is None and capture.sample(waiting).values == (30.0, 60.0)
    assert csrc.of(capture).expressions == {} and compose.unbound_names(after) == ("browInnerUp",)
    assert hand == animation.layers[1]  # the keys stay on the target they were made for
    again = compose.convert_expressions(after, HEAD, {"browInnerUp": LayerId(40)})
    assert again.layer(layer_id) == animation.layer(layer_id)


def test_binding_two_names_to_one_target_keeps_the_second_as_expression():
    plan = _plan(n=2, names=("browInnerUp", "browOuterUpLeft"), weights=[[0.3, 0.1], [0.6, 0.2]])
    animation, layer_id = compose.new_capture(None, plan, _source())
    after = compose.convert_expressions(animation, HEAD, {"browInnerUp": LayerId(40), "browOuterUpLeft": LayerId(40)})
    kinds_left = {s.channel.kind for s in after.layer(layer_id).samples if s.channel.object == HEAD}
    assert kinds_left == {kinds.MORPH, kinds.EXPRESSION}


# -- source ----------------------------------------------------------------------------------------------------------


def test_source_text_round_trips_and_unknown_text_is_no_source():
    src = _source(expressions={7: "jawOpen"})
    assert csrc.parse(src.to_text()) == src and "muted_regions" not in src.to_text()
    muted = _source(muted_regions={"mund": 0.4})
    assert csrc.parse(muted.to_text()) == muted
    hand = csrc.HandSource(3, "c" * 64, "take")
    assert csrc.parse(hand.to_text()) == hand
    for text in ("", "not json", '{"schema": "other/1"}', '{"schema": "mirai-capture-source/1", "role": "x"}'):
        assert csrc.parse(text) is None


def test_earlier_take_marks_a_hand_layer_whose_capture_holds_another_take():
    cap = AnimationLayer(id=1, name="Aufnahme", mode="replace",
                         samples=(SampledTrack(kinds.jaw_channel(JAW_BONE), 1, (1,)),),
                         source=_source(sha="b" * 64).to_text())
    old = AnimationLayer(id=2, name="Hand", mode="add", source=csrc.HandSource(1, "a" * 64).to_text())
    new = AnimationLayer(id=3, name="Hand 2", mode="add", source=csrc.HandSource(1, "b" * 64).to_text())
    animation = Animation(layers=(cap, old, new), next_layer_id=4)
    assert csrc.earlier_take(animation, old) and not csrc.earlier_take(animation, new)
    assert [layer.id for layer, _ in csrc.capture_layers(animation)] == [1]


# -- regions ---------------------------------------------------------------------------------------------------------


def test_regions_group_channels_by_stem_and_kind():
    expressions = {40: "mouthSmileLeft"}
    assert regions.of_channel(kinds.morph_channel(HEAD, 40), expressions) == "mund"
    assert regions.of_channel(Channel(kinds.EXPRESSION, ("browInnerUp",), object=HEAD), {}) == "brauen"
    assert regions.of_channel(kinds.jaw_channel(JAW_BONE), {}) == "kiefer"
    assert regions.of_channel(kinds.lid_channel((EYE_L, "blink")), {}) == "lider"
    assert regions.of_channel(Channel(kinds.GAZE, (kinds.YAW,)), {}) == "blick"
    assert regions.of_channel(Channel(kinds.GAZE, (kinds.PITCH,)), {}) == "blickhoehe"
    assert regions.of_channel(kinds.morph_channel(HEAD, 41), expressions) is None


# -- sync mapping ----------------------------------------------------------------------------------------------------


def test_equal_rates_frame_n_plus_one_is_video_frame_n():
    src = _source(start=1)
    for n in range(1, 50):
        assert sync.video_frame(n, src, 30.0) == n - 1
        assert sync.frame_of_video(n - 1, src, 30.0) == n


@pytest.mark.parametrize("anim_fps, video_fps", [(24.0, 30.0), (25.0, 29.97), (30.0, 60.0)])
def test_animation_to_video_and_back_is_exact_when_the_video_is_finer(anim_fps, video_fps):
    src = csrc.CaptureSource(take_name="t", take_sha256="x", fps=anim_fps, start=5, offset_s=0.4)
    for n in range(5, 400):
        assert sync.frame_of_video(sync.video_frame(n, src, video_fps), src, video_fps) == n


def test_offset_and_start_shift_the_mapping():
    src = csrc.CaptureSource(take_name="t", take_sha256="x", fps=30.0, start=10, offset_s=1.0)
    assert sync.video_frame(10, src, 30.0) == 30
    assert sync.frame_of_video(30, src, 30.0) == 10
