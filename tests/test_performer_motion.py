"""AD-053 §21.1: frame suggestions from the measured motion (`performer.motion`) for the movements MediaPipe's scores do
not see - a real cheek puff, squint and nose sneer are found, a pout is no puff, a take without them says „nicht gefunden“
instead of a random frame - and what the performer room makes of it (`doubt`, candidates, „Alle Vorschläge passen“).
Synthetic faces with a known motion; the thresholds themselves are tuned on a recorded take (AD-053 §21.1)."""

from __future__ import annotations

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401
from gui import performer_model as pm
from mirai.application import Application
from mirai.media.face_mesh import load_face_mesh
from mirai.performer import motion
from mirai.performer import profile as pf
from mirai.performer import scores as sc
from tests import performer_support as ps

NEUTRAL = 40
PUFF, POUT, SQUINT, SNEER = 45, 80, 115, 150  # the first frame of each three-frame hold


def _faces() -> dict:
    C, _T = ps.canon()
    out = {}
    normals = motion._normals(C)
    puff = C.copy()
    puff[list(motion._CHEEKS_OUT)] += 0.6 * normals[list(motion._CHEEKS_OUT)]
    out[PUFF] = puff
    pout = puff.copy()
    pout[list(motion._CORNERS), 1] -= 0.6
    out[POUT] = pout
    for frame, landmarks in ((SQUINT, motion._CHEEKS_UP), (SNEER, motion._WINGS)):
        P = C.copy()
        P[list(landmarks), 1] += 0.5
        out[frame] = P
    return out


def _take(tmp_path, moves, scored=()):
    """A take: neutral, then each of `moves` held for three frames; MediaPipe scores only what `scored` names
    ({frame: {expression: score}})."""
    C, _T = ps.canon()
    faces = _faces()
    n = 170
    at = {f + i: f for f in moves for i in range(3)}
    scored = dict(scored)
    path = ps.write_take(tmp_path / "rom.facemesh.npz", [faces[at[i]] if i in at else C.copy() for i in range(n)],
                         scores=[scored.get(i, {}) for i in range(n)])
    return path


def _search(path, neutral=None):
    asset = load_face_mesh(path)
    rows = None if neutral is None else np.arange(*neutral)
    return motion.search(asset, sc.read_scores(path, asset.frame), np.asarray(asset.face, bool), rows)


def test_each_movement_is_found_at_its_own_frame(tmp_path):
    found = _search(_take(tmp_path, (PUFF, POUT, SQUINT, SNEER)), (0, NEUTRAL))
    for key, frame in (("cheekPuff", PUFF), ("cheekSquint", SQUINT), ("noseSneer", SNEER)):
        assert found[key].sure and frame <= found[key].frame < frame + 3, key


def test_a_pout_is_no_cheek_puff_and_a_missing_movement_is_not_found(tmp_path):
    found = _search(_take(tmp_path, (POUT, SQUINT)))  # without a neutral range: the calmest frames stand in
    assert not found["cheekPuff"].sure and found["cheekPuff"].frame is None
    assert not found["noseSneer"].sure and found["cheekSquint"].sure


def test_a_frame_that_shows_another_movement_is_not_offered_as_a_puff(tmp_path):
    scored = {PUFF + i: {"mouthFrownLeft": 0.8, "mouthFrownRight": 0.8} for i in range(3)}
    assert not _search(_take(tmp_path, (PUFF,), scored), (0, NEUTRAL))["cheekPuff"].sure


def test_a_take_without_head_matrices_has_no_suggestion(tmp_path):
    C, _T = ps.canon()
    path = ps.write_take(tmp_path / "alt.facemesh.npz", [C] * 40, scores=[{}] * 40, with_matrix=False)
    assert _search(path) == {}


# -- the performer room ------------------------------------------------------------------------------------------------


@pytest.fixture
def room(tmp_path, monkeypatch):
    """The room with a take that has a squint and a pout, but no cheek puff and no nose sneer; MediaPipe names the
    squint frame nothing, a smile clearly."""
    monkeypatch.setattr(pf, "PERFORMER_DIR", tmp_path / "performers")
    app = Application()
    app.init_scene("cube")
    app.set_viewport_size(800, 600)
    path = _take(tmp_path, (POUT, SQUINT), {20: {"mouthSmileLeft": 0.9, "mouthSmileRight": 0.9}})
    assert app.load_face_mesh(path), app.status_message
    app.open_performer()
    assert app.performer_action("adopt"), app.status_message
    yield app
    app.shutdown()


def _row(app, key):
    return next(r for r in pm.state(app).rows if r.key == key)


def test_the_room_suggests_the_measured_frame_or_none(room):
    draft = room.performer.draft
    assert draft.pick("mouthSmileLeft")[0] == 20 and room.performer.doubt("mouthSmile", "L") is None
    assert SQUINT <= draft.pick("cheekSquintLeft")[0] < SQUINT + 3
    assert room.performer.doubt("cheekSquint", "L") == "measured"
    assert draft.pick("cheekPuff") is None and draft.pick("noseSneerLeft") is None
    assert "nicht gefunden" in room.status_message
    assert _row(room, "cheekPuff").cells[0].text == "nicht gefunden"


def test_alle_vorschlaege_passen_leaves_an_old_guess_open(room):
    """A guess an older version made (a random frame, origin „vorgeschlagen“) is marked and never waved through."""
    performer = room.performer
    performer._set_draft(performer.draft.with_pick("cheekPuff", 12, pf.SUGGESTED))
    assert performer.doubt("cheekPuff") == "unsure"
    cell = _row(room, "cheekPuff").cells[0]
    assert cell.text.endswith("?") and cell.rgba == pm.WARN_RGBA
    assert room.performer_action("confirm_all")
    assert performer.draft.pick("cheekPuff")[1] == pf.SUGGESTED and performer.draft.pick("mouthSmileLeft")[1] == pf.ARTIST
    assert "Unsicher" in room.status_message
    assert room.performer_action("confirm", "cheekPuff")  # looked at and found good: the artist's word counts
    assert performer.doubt("cheekPuff") is None


def test_the_candidate_button_walks_the_measured_frames(room):
    shown = []
    room.performer.host.seek_seconds = lambda s: shown.append(s) or True
    frames = room.performer.candidates("cheekSquint")
    assert _row(room, "cheekSquint").candidates == 0 or frames
    for _ in range(len(frames) + 1):
        assert room.performer_action("candidate", "cheekSquint")
    t = room.performer.rom.t_ms / 1000.0
    assert shown[0] == pytest.approx(t[frames[0]]) and shown[-1] == shown[0]
    assert room.performer.draft.pick("cheekSquintLeft")[0] in frames  # looking changes no pick


def test_glaetten_is_on_from_the_start():
    app = Application()
    app.init_scene("cube")
    assert app.performer.smooth
    app.shutdown()
