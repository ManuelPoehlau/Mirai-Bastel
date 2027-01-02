"""The face workflow's steps (AD-030 §16): done / missing / out of date, and the one next step."""

from types import SimpleNamespace

import tests._bootstrap  # noqa: F401

from gui import area_model as am
from gui import face_steps as fs
from gui import morph_model as mm
from mirai.controllers import capture as cap


def _app(mesh=None, profile=None, rom=None, dirty=False, head=None, bound=None, targets=0, layers=(), stale=None,
         busy=False, waiting=False):
    return SimpleNamespace(
        face_mesh=mesh, performer=SimpleNamespace(rom=rom, dirty=dirty, profile=profile),
        face_map=SimpleNamespace(current_profile=lambda: profile, capture_bindings=lambda: (head, bound or {})),
        face_refresh=SimpleNamespace(waiting=waiting, counts=lambda: (targets, len(stale or {}))),
        capture=SimpleNamespace(busy=busy, layer_rows=lambda: [(x, cap.CAPTURE, None) for x in layers],
                                stale_layers=lambda: stale or {}))


PROFILE = SimpleNamespace(picked=lambda: ("browInnerUp", "cheekPuff"))


def _next(**kw):
    found = fs.steps(_app(**kw))
    return fs.next_step(found)[0], [s.state for s in found.values()]


def test_the_steps_are_the_first_sections_in_the_order_of_work():
    numbered = [s for s in am.SECTIONS[am.ANIMATION] if s.step]
    assert [s.step for s in numbered] == [1, 2, 3, 4]
    assert am.SECTIONS[am.ANIMATION][:4] == tuple(numbered)
    assert [s.key for s in numbered] == list(fs.steps(_app()))


def test_the_next_step_is_the_first_missing_one():
    assert _next()[0] == "video"
    assert _next(mesh=1)[0] == "performer"
    assert _next(mesh=1, profile=PROFILE)[0] == "face_map"
    assert _next(mesh=1, profile=PROFILE, head=7)[0] == "face_map"  # a mapping without targets
    assert _next(mesh=1, profile=PROFILE, head=7, bound={"cheekPuff": 1})[0] == "capture"


def test_out_of_date_comes_first_and_a_take_on_the_timeline_needs_no_earlier_step():
    ready = dict(head=7, bound={"cheekPuff": 1}, layers=(1,))
    assert _next(**ready) == (None, [fs.MISSING, fs.MISSING, fs.DONE, fs.DONE])
    assert _next(**ready, targets=3)[0] == "face_map"
    assert _next(**ready, stale={1: "x"})[0] == "capture"
    assert _next(busy=True)[0] == "capture"


def test_every_text_fits_the_panel_font():
    for kw in (dict(), dict(rom=1), dict(mesh=1, profile=PROFILE, dirty=True), dict(head=1), dict(head=1, targets=2),
               dict(layers=(1,), stale={1: "x"}), dict(busy=True), dict(waiting=True)):
        for step in fs.steps(_app(**kw)).values():
            (step.text + step.tip + step.todo).encode("latin-1")


def test_morph_rows_are_grouped_by_region_and_searched():
    def row(name, expression=None, region=None):
        return mm.MorphRow(1, name, 0, False, False, False, expression=expression,
                           region=region or mm.region_of(name, None))

    rows = (row("Brows_Up"), row("Target 2", "Lächeln links", "mund"), row("Angry"))
    assert [(k, [r.name for r in found]) for k, _t, found in mm.groups(rows)] == [
        ("brauen", ["Brows_Up"]), ("mund", ["Target 2"]), (mm.OWN, ["Angry"])]
    assert [k for k, _t, _f in mm.groups(rows, "läch")] == ["mund"]
    assert [k for k, _t, _f in mm.groups(rows, "brauen")] == ["brauen"]
    assert mm.groups(rows, "xyz") == ()
