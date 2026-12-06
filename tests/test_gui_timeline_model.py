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
