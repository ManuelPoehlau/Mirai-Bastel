"""AD-047 §15: the video lane's pure model - the cell-centred frame <-> x mapping of the track (both ends reachable,
monotonic, a round trip for every frame, also with sub-pixel cells), the off-range side, the tick step, and the lane
state with and without a frame rate."""

from __future__ import annotations

import pytest

import tests._bootstrap  # noqa: F401

from gui import video_lane_model as vm
from mirai.application import Application
from tests._video_fake import FakeBackend

X0 = 100.0


@pytest.mark.parametrize("lo,hi,width", [(0, 1, 870.0), (78, 244, 870.0), (0, 599, 870.0), (0, 599, 300.0),
                                         (0, 2999, 870.0)])
def test_the_mapping_round_trips_and_is_monotonic(lo, hi, width):
    assert vm.frame_at_x(X0, X0, width, lo, hi) == lo
    assert vm.frame_at_x(X0 + width - 1e-6, X0, width, lo, hi) == hi
    assert vm.frame_at_x(X0 - 50.0, X0, width, lo, hi) == lo  # beyond the ends: clamped, the drag stays in range
    assert vm.frame_at_x(X0 + width + 50.0, X0, width, lo, hi) == hi
    for f in range(lo, hi + 1):
        assert vm.frame_at_x(vm.x_of_frame(f, X0, width, lo, hi), X0, width, lo, hi) == f
    previous = lo
    for i in range(0, int(width) * 4):
        f = vm.frame_at_x(X0 + i / 4.0, X0, width, lo, hi)
        assert previous <= f <= hi
        previous = f


def test_both_end_frames_get_a_full_cell():
    lo, hi, width = 78, 244, 870.0
    cell = vm.cell_width(width, lo, hi)
    assert cell == pytest.approx(width / 167)
    assert vm.frame_at_x(X0 + cell - 1e-6, X0, width, lo, hi) == lo
    assert vm.frame_at_x(X0 + cell + 1e-6, X0, width, lo, hi) == lo + 1
    assert vm.frame_at_x(X0 + width - cell + 1e-6, X0, width, lo, hi) == hi
    assert vm.x_of_frame(lo, X0, width, lo, hi) == pytest.approx(X0 + cell / 2)


def test_off_range():
    assert [vm.off_range(f, 78, 244) for f in (77, 78, 244, 245)] == [-1, 0, 0, 1]


def test_tick_step_keeps_the_ticks_apart():
    assert vm.tick_step(167, 870.0) == 2  # 5,2 px per frame
    assert vm.tick_step(40, 870.0) == 1
    assert vm.tick_step(600, 870.0) == 5  # 1,45 px per frame
    assert vm.tick_step(100000, 870.0) == 1000 and vm.tick_step(10**7, 870.0) == vm.TICK_STEPS[-1]
    for n in (2, 167, 600, 3000):
        step = vm.tick_step(n, 870.0)
        assert step * 870.0 / n >= vm.MIN_TICK_PX
    ticks = vm.ticks(78, 244, 870.0)
    assert ticks[0] == (78, False) and ticks[-1][0] == 244 and (80, True) in ticks and (90, True) in ticks and (84, False) in ticks
    assert all(78 <= f <= 244 and f % 2 == 0 for f, _ in ticks)


def test_texts():
    assert vm.range_label(78, 244, True) == "78 - 244" and vm.range_label(0, 599, False) == vm.RANGE_ALL
    assert vm.frame_line_template(599, 20.0) == "Bild 888 / 888 · 88,88 s"


@pytest.fixture
def app() -> Application:
    app = Application()
    app.init_scene("cube")
    room = app._likeness_room
    room.video_backend = FakeBackend
    room.video_availability = lambda: (True, "fake")
    return app


def _video(app, fps=30.0):
    assert app.new_likeness_camera()
    app._likeness_room.video_backend = lambda: FakeBackend(fps=fps)
    assert app.load_likeness_video(0, "clip.mp4")
    for _ in range(4):
        app.update_viewport(0.0)
    return FakeBackend.instances[-1]


def test_the_lane_state(app):
    assert vm.lane_state(app) is None and not vm.visible(app)
    assert app.new_likeness_camera() and app.load_likeness_video(0, "clip.mp4")
    assert vm.lane_state(app) is None  # loading: no lane yet
    for _ in range(4):
        app.update_viewport(0.0)
    st = vm.lane_state(app)
    assert st.stepped and (st.frame, st.last, st.lo, st.hi, st.ranged, st.side) == (0, 599, 0, 599, False, 0)
    assert st.frame_line == "Bild 0 / 599 · 0,00 s" and st.range_label == vm.RANGE_ALL
    assert app.set_likeness_video_range(78, 244)
    st = vm.lane_state(app)
    assert (st.lo, st.hi, st.ranged, st.side, st.range_label) == (78, 244, True, -1, "78 - 244")
    assert app.remove_likeness_video()
    assert vm.lane_state(app) is None


def test_without_a_frame_rate_the_lane_has_no_track(app):
    _video(app, fps=None)
    st = vm.lane_state(app)
    assert st is not None and not st.stepped and st.frame_line == "0,00 s" and app.likeness_video_range() is None
