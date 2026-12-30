"""Pure logic of the section „Stauchung und Dehnung“ and its graph (`gui.strain_model`): texts, legend, axes, curves.
Headless: `pytest tests/test_gui_strain_model.py -q`."""

import tests._bootstrap  # noqa: F401
import numpy as np
import pytest

from gui import area_model as am
from gui import strain_model as sm
from gui import timeline_model as tm
from mirai import strain


def test_percent_texts():
    assert [sm.percent(v) for v in (0.424, -0.07, 0.001, None, float("nan"))] == ["+42 %", "-7 %", "0 %", "-", "-"]
    assert sm.pointer_line(None).endswith("-") and "+42 %, quer dazu -12 %" in sm.pointer_line((0.42, -0.12))


def test_every_text_can_be_drawn_by_the_default_font():
    texts = [v for k, v in vars(sm).items() if k.isupper() and isinstance(v, str)]
    texts += [sm.cost_line(1.25), *sm.area_lines(strain.Summary(np.ones(1), np.zeros(1), np.ones(1), 0.3), 0.3)]
    from mirai import strain_lines as sl
    from mirai.controllers import strain as ctl

    texts += [line.label for line in sl.LINES] + [v for k, v in vars(sl).items() if k.startswith("TEXT_")]
    texts += [v for k, v in vars(ctl).items() if k.startswith("HINT_")]
    for text in texts:
        text.encode("latin-1")


def test_the_legend_runs_from_blue_over_grey_to_orange():
    cells = sm.legend(0.3)
    assert len(cells) == 24
    assert cells[0][2] > cells[0][0] and cells[-1][0] > cells[-1][2] and np.ptp(cells[12]) < 0.1


def test_the_section_stands_where_deformation_is_worked_on():
    for area in (am.MODELLING, am.SKINNING, am.ANIMATION):
        assert "strain" in [s.key for s in am.SECTIONS[area]]


def test_the_graph_stands_on_the_strip_and_the_zones_above_it():
    bottom = tm.zone_bottom_inset(40.0, True, False)
    x, y, w, h = sm.graph_rect(1500, 900, bottom)
    strip = tm.strip_rect(1500, 900, 40.0)
    assert y + h <= strip[1] and x == strip[0] and w == strip[2]
    assert 900 - sm.graph_inset(bottom, True) <= y and sm.graph_inset(bottom, False) == bottom


def test_the_axis_shows_zero_and_whole_tens():
    assert sm.value_span([[]]) == (-0.1, 0.1)
    assert sm.value_span([[0.01, np.nan], [0.34]]) == pytest.approx((0.0, 0.4))
    assert sm.value_span([[-0.22], [0.3]]) == pytest.approx((-0.3, 0.3))


def test_a_curve_breaks_where_nothing_was_measured():
    box = (100.0, 0.0, 90.0, 10.0)
    runs = sm.polylines([1, 2, 3, 4, 6, 7], [0.0, 1.0, np.nan, 0.5, 0.5, 0.5], 1, 10, 0.0, 1.0, box)
    assert [len(r) for r in runs] == [2, 1, 2]
    assert runs[0] == [(100.0, 10.0), (110.0, 0.0)]
    assert [len(r) for r in sm.polylines([1, 4, 7], [0, 0, 0], 1, 10, -1, 1, box, gap=3)] == [3]
    assert sm.polylines([], [], 1, 10, 0, 1, box) == [] and sm.polylines([5], [np.nan], 1, 10, 0, 1, box) == []


def test_a_long_take_keeps_its_peaks():
    frames = np.arange(1, 5001)
    values = np.zeros(5000)
    values[3210] = 1.0
    (run,) = sm.polylines(frames, values, 1, 5000, 0.0, 1.0, (0.0, 0.0, 300.0, 100.0))
    assert len(run) < 1500 and min(y for _, y in run) == 0.0
    assert [x for x, _ in run] == sorted(x for x, _ in run)


def test_dashes_cover_the_curve_with_gaps():
    strokes = sm.dashes([(0.0, 0.0), (18.0, 0.0), (18.0, 9.0)], on=5.0, off=4.0)
    length = sum(np.hypot(q[0] - p[0], q[1] - p[1]) for p, q in strokes)
    assert length == pytest.approx(15.0) and strokes[0] == ((0.0, 0.0), (5.0, 0.0))


def test_frame_and_value_under_the_pointer():
    assert [sm.frame_at(x, 1, 11, 100.0, 100.0) for x in (0, 100, 154, 156, 999)] == [1, 1, 6, 7, 11]
    frames, values = np.array([1, 4, 7]), np.array([0.1, np.nan, 0.3])
    assert sm.value_at(frames, values, 1) == pytest.approx(0.1)
    assert sm.value_at(frames, values, 4, 1) is None and sm.value_at(frames, values, 5, 3) == pytest.approx(0.3)
    assert sm.value_at([], [], 3) is None
