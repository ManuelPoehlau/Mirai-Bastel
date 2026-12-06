"""AD-046 §3-§4: `Animation`, `Track`, `Key`, `Channel` (CORE_V1_FREEZE §7.1 2026-12-05, Manu „E1–E5 wie empfohlen“) -
contract tests of the value (§8.5).

Pinned here: the defaults, every validation rule of §4 (each refusal raises `ValueError` and leaves the input unchanged),
`with_key` / `without_key` / `without_track` / `with_settings` semantics (insert, replace, the last key removes the track,
an empty `Animation` stays), `remapped` with the dead-object rule (E3), and the `Scene.animation` type check.
"""

from __future__ import annotations

import math

import pytest

import tests._bootstrap  # noqa: F401

from core import Animation, Channel, Key, ObjectId, Scene, Track

JAW = Channel("jaw.open", (7,))
MORPH = Channel("morph", (3,), ObjectId(2))


def _anim() -> Animation:
    return Animation().with_key(JAW, Key(1, 0)).with_key(JAW, Key(24, 70.0, "linear"))


# -- defaults and values ---------------------------------------------------------------------------------------------


def test_defaults_are_24_fps_frames_1_to_48_no_loop_no_tracks():
    anim = Animation()
    assert (anim.fps, anim.start, anim.end, anim.loop, anim.tracks) == (24.0, 1, 48, False, ())
    assert type(anim.fps) is float
    assert Key(5, 3).interp == "smooth" and type(Key(5, 3).value) is float
    assert JAW.object is None and not JAW.dead_object


def test_values_are_frozen_hashable_and_equal_by_value():
    assert _anim() == _anim() and hash(_anim()) == hash(_anim())
    with pytest.raises(AttributeError):
        _anim().fps = 30.0  # type: ignore[misc]
    assert Channel("jaw.open", [7]) == JAW  # a list ref is normalized to a tuple


@pytest.mark.parametrize("make", [
    lambda: Animation(fps=0),
    lambda: Animation(fps=-24),
    lambda: Animation(fps=240.5),
    lambda: Animation(fps=math.inf),
    lambda: Animation(fps=math.nan),
    lambda: Animation(fps=True),
    lambda: Animation(fps="24"),
    lambda: Animation(start=10, end=9),
    lambda: Animation(start=1.0),
    lambda: Animation(end=True),
    lambda: Animation(loop=1),
    lambda: Animation(tracks=(JAW,)),
    lambda: Animation(tracks=(Track(JAW, (Key(1, 0),)), Track(JAW, (Key(2, 0),)))),  # a channel twice
    lambda: Track(JAW, ()),
    lambda: Track(JAW, (Key(2, 0), Key(1, 0))),
    lambda: Track(JAW, (Key(1, 0), Key(1, 5))),
    lambda: Track("jaw.open", (Key(1, 0),)),
    lambda: Track(JAW, ((1, 0, "smooth"),)),
    lambda: Key(1.0, 0),
    lambda: Key(True, 0),
    lambda: Key(1, math.nan),
    lambda: Key(1, math.inf),
    lambda: Key(1, True),
    lambda: Key(1, "3"),
    lambda: Key(1, 0, "bezier"),
    lambda: Key(1, 0, "Smooth"),
    lambda: Channel(""),
    lambda: Channel(3),  # type: ignore[arg-type]
    lambda: Channel("x", (True,)),
    lambda: Channel("x", ("",)),
    lambda: Channel("x", (1.5,)),
    lambda: Channel("x", (1, 2, 3, 4, 5)),
    lambda: Channel("x", 7),  # type: ignore[arg-type]
    lambda: Channel("x", (), 2),  # type: ignore[arg-type]  # an int is not an ObjectId
    lambda: Channel("x", (), ObjectId(2), dead_object=True),
    lambda: Channel("x", (), None, dead_object=1),  # type: ignore[arg-type]
])
def test_invalid_values_are_refused(make):
    with pytest.raises(ValueError):
        make()


def test_valid_edges():
    assert Animation(fps=240).fps == 240.0 and Animation(fps=0.5).fps == 0.5
    assert Animation(start=5, end=5).end == 5 and Animation(start=-10, end=-3).start == -10
    assert Channel("x", (1, "a", 2, "b")).ref == (1, "a", 2, "b")
    assert Channel("x", (), None, dead_object=True).dead_object
    assert Key(-5, -1e9).frame == -5  # frames outside start…end are kept (E4); values are never clamped (D4)
    dead = Channel("morph", (3,), None, dead_object=True)
    assert len(Animation(tracks=(Track(dead, (Key(1, 0),)), Track(dead, (Key(1, 5),)))).tracks) == 2  # §3.4: both kept


# -- pure updates ----------------------------------------------------------------------------------------------------


def test_with_key_creates_the_track_inserts_in_order_and_replaces_at_a_frame():
    anim = Animation().with_key(JAW, Key(24, 70))
    assert anim.track(JAW) == Track(JAW, (Key(24, 70.0),))
    anim = anim.with_key(JAW, Key(1, 0)).with_key(JAW, Key(12, 40))
    assert [k.frame for k in anim.track(JAW).keys] == [1, 12, 24]
    replaced = anim.with_key(JAW, Key(12, 55, "linear"))
    assert replaced.track(JAW).key_at(12) == Key(12, 55.0, "linear") and len(replaced.track(JAW).keys) == 3
    assert anim.track(JAW).key_at(12) == Key(12, 40.0)  # the old value is untouched
    both = anim.with_key(MORPH, Key(1, 0))
    assert [t.channel for t in both.tracks] == [JAW, MORPH]  # insertion order
    assert both.with_key(JAW, Key(30, 1)).tracks[0].channel == JAW  # an edit keeps the track's place


def test_without_key_and_the_last_key_removes_the_track():
    anim = _anim().with_key(MORPH, Key(1, 0))
    less = anim.without_key(JAW, 1)
    assert [k.frame for k in less.track(JAW).keys] == [24]
    gone = less.without_key(JAW, 24)
    assert gone.track(JAW) is None and [t.channel for t in gone.tracks] == [MORPH]
    empty = gone.without_key(MORPH, 1)
    assert empty == Animation() and empty.tracks == ()  # the empty value stays (not None)
    for bad in (lambda: anim.without_key(JAW, 5), lambda: anim.without_key(Channel("lid", ("blink",)), 1)):
        with pytest.raises(ValueError):
            bad()


def test_without_track_and_with_settings():
    anim = _anim()
    assert anim.without_track(JAW) == Animation()
    with pytest.raises(ValueError):
        anim.without_track(MORPH)
    changed = anim.with_settings(fps=30, end=96, loop=True)
    assert (changed.fps, changed.start, changed.end, changed.loop) == (30.0, 1, 96, True)
    assert changed.tracks == anim.tracks and anim.fps == 24.0
    assert anim.with_settings() == anim
    with pytest.raises(ValueError):
        anim.with_settings(start=100)  # after end
    dead = Channel("morph", (3,), None, dead_object=True)
    with pytest.raises(ValueError):
        anim.with_key(dead, Key(1, 0))  # a dead track takes no keys


# -- remap (§3.4, E3) ------------------------------------------------------------------------------------------------


def test_remapped_maps_objects_and_kills_unknown_ones():
    other = Channel("morph", (3,), ObjectId(5))
    anim = _anim().with_key(MORPH, Key(1, 10)).with_key(other, Key(1, 20))
    out = anim.remapped({ObjectId(2): ObjectId(11)})
    assert [t.channel for t in out.tracks] == [
        JAW, Channel("morph", (3,), ObjectId(11)), Channel("morph", (3,), None, dead_object=True)]
    assert [t.keys for t in out.tracks] == [t.keys for t in anim.tracks]  # keys kept (D7)
    assert isinstance(out.tracks[1].channel.object, ObjectId)
    assert out.remapped({}) == out.remapped({}).remapped({ObjectId(99): ObjectId(1)})  # dead stays dead
    assert _anim().remapped({}) == _anim()  # no object references: unchanged


# -- Scene.animation -------------------------------------------------------------------------------------------------


def test_scene_animation_is_checked():
    scene = Scene()
    assert scene.animation is None
    scene.animation = _anim()
    assert scene.animation == _anim()
    for bad in ({"fps": 24}, "x", 0):
        with pytest.raises(TypeError):
            scene.animation = bad
    assert scene.animation == _anim()
    scene.animation = None
    assert scene.animation is None
