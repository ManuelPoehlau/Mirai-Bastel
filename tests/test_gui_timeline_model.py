"""AD-046 §12.3: `gui.timeline_model` (pure) - the strip's place above the HUD and the zones ending above it, the key
marks on the scrub slider (none outside start…end, E4), the diamond of each key state (D2's three states and D7's dead
one look different), and `timeline_state` / `key_click` against a stand-in app."""

from __future__ import annotations

import tests._bootstrap  # noqa: F401
from core.animation import Animation, Channel
from gui import timeline_model as tm
from gui.zone_layout import MARGIN


def test_the_strip_sits_above_the_hud_and_the_zones_end_above_it():
    x, y, w, h = tm.strip_rect(1024, 768, 30)
    assert (x, w, h) == (MARGIN, 1024 - 2 * MARGIN, tm.STRIP_HEIGHT)
    assert y + h == 768 - 30 - MARGIN
    assert tm.zone_bottom_inset(30, True) == 30 + tm.STRIP_HEIGHT + MARGIN and tm.zone_bottom_inset(30, False) == 30


def test_tick_fractions():
    assert tm.tick_fraction(1, 1, 49) == 0.0 and tm.tick_fraction(49, 1, 49) == 1.0 and tm.tick_fraction(25, 1, 49) == 0.5
    assert tm.tick_fraction(0, 1, 49) is None and tm.tick_fraction(50, 1, 49) is None
    assert tm.tick_fraction(5, 5, 5) == 0.0


def test_every_key_state_has_its_own_look():
    looks = {state: tm.diamond(state) for state in (tm.KEYED, tm.ANIMATED, tm.MODIFIED, tm.DEAD, tm.NONE)}
    assert len({(d.filled, d.color) for d in looks.values()}) == 5
    assert looks[tm.KEYED].filled and not looks[tm.ANIMATED].filled
    assert tm.diamond("unknown") == looks[tm.NONE]
    assert tm.play_label(True) == "Pause" and tm.play_label(False) == "Play"


class _App:
    def __init__(self):
        self.interaction_owner = None
        self.animation_frame = 7
        self.animation_playing = False
        self.calls = []

    def animation_settings(self):
        return Animation(fps=30, start=1, end=60, loop=True)

    def animation_tracks(self):
        live = Channel("jaw.open", (1,))
        dead = Channel("gaze", ("yaw",))
        return ((live, "Kiefer Öffnen", True, (1, 24, 90)), (dead, "gaze yaw", False, (3,)))

    def key_jaw_open(self, bone):
        self.calls.append(("key", bone))
        return True

    def delete_jaw_open_key(self, bone):
        self.calls.append(("delete", bone))
        return True


def test_timeline_state_and_key_click():
    app = _App()
    st = tm.timeline_state(app)
    assert (st.frame, st.start, st.end, st.fps, st.loop, st.playing, st.busy) == (7, 1, 60, 30.0, True, False, None)
    assert st.ticks == (1, 24, 90)  # live tracks only; 90 lies outside and gets no mark (tick_fraction)
    assert [label for _, label in st.dead] == ["gaze yaw"]
    app.interaction_owner = "transform"
    assert tm.timeline_state(app).busy is not None
    assert tm.key_click(app, 5, False) and tm.key_click(app, 5, True)
    assert app.calls == [("key", 5), ("delete", 5)]


def test_the_video_lane_sits_on_the_strip_or_on_the_hud_and_the_zones_end_above_it():
    """AD-047 §15: the video lane is its own window right above the strip (LANE_GAP), or where the strip would sit
    while it is closed; the zones end MARGIN above the topmost of the two."""
    w, h, hud = 1200.0, 1920.0, 30.0
    strip = tm.strip_rect(w, h, hud)
    assert strip == (MARGIN, h - hud - MARGIN - tm.STRIP_HEIGHT, w - 2 * MARGIN, tm.STRIP_HEIGHT)  # unchanged
    on_strip = tm.video_lane_rect(w, h, hud, True)
    assert on_strip[1] + on_strip[3] == strip[1] - tm.LANE_GAP
    assert (on_strip[0], on_strip[2], on_strip[3]) == (strip[0], strip[2], tm.VIDEO_LANE_HEIGHT)
    alone = tm.video_lane_rect(w, h, hud, False)
    assert alone[1] + alone[3] == strip[1] + strip[3]
    for strip_open, video_open, top in ((False, False, h - hud), (True, False, strip[1]),
                                        (False, True, alone[1]), (True, True, on_strip[1])):
        zone_bottom = h - tm.zone_bottom_inset(hud, strip_open, video_open) - MARGIN
        assert zone_bottom == top - MARGIN, (strip_open, video_open)
    assert tm.zone_bottom_inset(hud, True) == tm.zone_bottom_inset(hud, True, False)


def test_the_track_list_groups_ranges_and_marks():
    from core.animation import Key, SampledTrack, Track
    from mirai.controllers.animation import StoredTrack

    jaw, dead, name = Channel("jaw.open", (1,)), Channel("gaze", ("yaw",)), Channel("expression", ("smile",))
    app = _App()
    app.stored_animation_tracks = lambda: (
        StoredTrack(2, "Aufnahme", SampledTrack(name, 5, (1.0, 2.0, 3.0)), "Ausdruck", False),
        StoredTrack(0, "Basis", Track(jaw, (Key(-4, 0), Key(7, 1), Key(90, 2))), "Kiefer ‚Öffnen‘", True),
        StoredTrack(0, "Basis", Track(dead, (Key(3, 0),)), "gaze yaw", False))
    capture, base = groups = tm.track_groups(app)
    assert (capture.name, base.name, len(base.lines)) == ("Aufnahme", "Basis", 2)
    assert capture.lines[0].span == (5, 7) and capture.lines[0].waiting and not base.lines[1].waiting
    assert [line.here for line in base.lines] == [True, False] and base.lines[0].count_text == "3 Keys"
    assert base.lines[0].label == "Kiefer 'Öffnen'"  # the panel font is Latin-1
    lo, hi = tm.lane_range(groups, 1, 60)
    assert (lo, hi) == (-4, 90)  # keys outside the range can be seen, so they can be deleted
    assert tm.mark_at(110.0, base.lines[0].frames, lo, hi, 940.0) == 7
    assert tm.mark_at(130.0, base.lines[0].frames, lo, hi, 940.0) is None and tm.mark_at(0, (), lo, hi, 940.0) is None


def test_the_track_list_sits_on_the_strip_and_the_zones_end_above_it():
    w, h, hud = 1200.0, 900.0, 30.0
    for video in (False, True):
        below = tm.video_lane_rect(w, h, hud, True) if video else tm.strip_rect(w, h, hud)
        rect = tm.tracks_rect(w, h, hud, video, 200.0)
        assert rect[1] + rect[3] == below[1] - tm.LANE_GAP
        assert h - tm.zone_bottom_inset(hud, True, video, 200.0) == rect[1]
    assert tm.tracks_height((), h) < tm.tracks_height((tm.TrackGroup(0, "Basis", (None,) * 99),), h) == h * 0.35


def test_the_curve_view_zooms_around_the_mouse_and_keeps_every_peak():
    """AD-046 §18."""
    view = tm.zoomed((1, 1001), 251.0, 1.0, 1, 1001)
    assert view == (51, 851) and (251 - view[0]) / 800 == 0.25
    assert tm.zoomed(view, 251.0, -50.0, 1, 1001) == (1, 1001)
    a, b = tm.zoomed((1, 1001), 1.0, 99.0, 1, 1001)
    assert (a, b) == (1, 1 + tm.CURVE_LEAST)
    groups = tm.curve_frames((1, 2000), 600.0)
    assert len(groups) <= 600 and [f for g in groups for f in g] == list(range(1, 2001))
    assert tm.value_range([None]) == (-0.5, 0.5)
    low, high = tm.value_range([10.0, 90.0])
    assert low < 0 and high > 90
    assert tm.tracks_height((), 900.0, True) > tm.CURVE_HEIGHT
