"""AD-053 slice 1 in `Application`, headless (TraceStore, a fake video backend, the production GL overlay types without
drawing): the performer room's lifecycle, adopting the ROM take with MediaPipe's suggestions, the neutral range and the
picks from the video, the room-local history (Ctrl+Z / Ctrl+Y step the room, never the scene), the side-by-side faces
(tracked left, rebuilt right; equal at a picked frame, the jaw given back), the gap view and the strip from the worker,
save / load into a folder outside Git, the refused close with unsaved changes, and the isolation (no scene object, no
scene History entry, no animation). Synthetic takes only (`tests.performer_support`)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

import tests._bootstrap  # noqa: F401

from gui import area_model as am
from gui import performer_model as pm
from mirai.application import Application
from mirai.interaction.input import Input
from mirai.media.face_mesh import load_face_mesh
from mirai.performer import gap
from mirai.performer import profile as pf
from mirai.performer.vocabulary import BY_KEY, CORE_16, MOVEMENTS, NAMES
from tests import performer_support as ps
from tests._video_fake import FakeBackend
from viewport.gl_gap_points import GLGapPoints
from viewport.gl_reference_lines import GLReferenceLines

CTRL_Z = Input("key", "z", frozenset({"ctrl"}))
CTRL_Y = Input("key", "y", frozenset({"ctrl"}))
REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def app(tmp_path, monkeypatch) -> Application:
    monkeypatch.setattr(pf, "PERFORMER_DIR", tmp_path / "performers")
    app = Application()
    app.init_scene("cube", face_mesh_overlay_type=GLReferenceLines)
    app.frame_scene()
    app.set_viewport_size(800, 600)
    FakeBackend.instances.clear()
    room = app._likeness_room
    room.video_backend = lambda: FakeBackend(size=(640, 480), duration=4.0)
    room.video_availability = lambda: (True, "fake")
    return app


def _ticks(app, n: int = 2) -> None:
    for _ in range(n):
        app.update_viewport(0.0)


def _video(app):
    assert app.new_likeness_camera()
    index = app.likeness.active
    assert app.look_through(index)
    assert app.load_likeness_video(index, "rom_synthetic.mp4"), app.status_message
    _ticks(app, 4)
    return FakeBackend.instances[-1]


def _seek(app, backend, frame: int) -> None:
    assert app.seek_likeness_video_frame(frame)
    backend.settle()
    _ticks(app, 1)


def _rom_ready(app, tmp_path):
    path, plan = ps.rom_take(tmp_path)
    backend = _video(app)
    assert app.load_face_mesh(path), app.status_message
    app.performer.set_option("smooth", False)  # exact values here: the synthetic peaks last a few frames only
    assert app.open_performer()
    assert app.performer_action("adopt"), app.status_message
    return path, plan, backend


def _with_neutral(app, backend):
    _seek(app, backend, 0)
    assert app.performer_action("neutral", "start")
    _seek(app, backend, 9)
    assert app.performer_action("neutral", "end")


# -- lifecycle and the section ----------------------------------------------------------------------------------------


def test_the_section_lives_in_the_animation_area_and_the_room_opens_and_closes(app):
    assert "performer" in [s.key for s in am.SECTIONS[am.ANIMATION]]
    assert am.ROOM_HOMES["performer"] == (am.ANIMATION, "performer")
    assert not app.performer_open and pm.state(app).open is False
    history = len(app.history)
    assert app.open_performer() and app.performer_open
    tracked, rebuilt, points = app._performer_overlays
    assert isinstance(tracked, GLReferenceLines) and isinstance(points, GLGapPoints)
    assert all(o in app.viewport.extra_overlays for o in (tracked, rebuilt, points))
    assert not tracked.visible  # nothing to show yet
    assert app.close_performer() and not app.performer_open
    assert app._performer_overlays is None
    assert not any(o in app.viewport.extra_overlays for o in (tracked, rebuilt, points))
    assert len(app.history) == history


def test_adopting_without_a_face_mesh_or_matrices_is_refused(app, tmp_path):
    assert app.open_performer()
    assert not app.performer_action("adopt")
    assert "Face Mesh laden" in app.status_message
    C, _T = ps.canon()
    bare = ps.write_take(tmp_path / "bare.facemesh.npz", [C] * 4, with_matrix=False)
    assert app.load_face_mesh(bare)
    assert not app.performer_action("adopt")
    assert "Kopfmatrizen" in app.status_message


# -- adopt, suggestions, neutral, picks -----------------------------------------------------------------------------------


def test_adopting_the_rom_take_suggests_the_score_peaks(app, tmp_path):
    _path, plan, _backend = _rom_ready(app, tmp_path)
    room = app.performer
    for m in MOVEMENTS:
        for n in m.names:
            assert room.draft.pick(n) == (plan[m.key], pf.SUGGESTED), n
    assert room.dirty and "Vorschläge" in app.status_message
    st = pm.state(app)
    assert st.rom_loaded and st.has_scores and st.neutral is None
    assert st.rows[0].cells[0].text.startswith("Bild ")
    assert room.profile is None and "neutralen Bereich" in (room.profile_error or "")


def test_neutral_range_and_picks_come_from_the_video_and_the_history_is_the_rooms_own(app, tmp_path):
    _path, plan, backend = _rom_ready(app, tmp_path)
    room = app.performer
    scene_history = len(app.history)
    _with_neutral(app, backend)
    assert room.draft.neutral == (0, 9)
    assert room.profile is not None and room.profile.picked() == NAMES
    smile = plan["mouthSmile"]
    assert app.performer_action("step", "mouthSmile", 1)
    assert room.draft.pick("mouthSmileLeft") == (smile + 1, pf.ARTIST)
    backend.settle()
    _ticks(app, 1)
    assert app.face_mesh.source_frame() == smile + 1  # the video follows the pick
    _seek(app, backend, plan["cheekPuff"] + 1)
    assert app.performer_action("pick_current", "cheekPuff")
    assert room.draft.pick("cheekPuff") == (plan["cheekPuff"] + 1, pf.ARTIST)
    # Ctrl+Z / Ctrl+Y: the room's steps, never the scene's
    assert app.key_press(CTRL_Z)
    assert room.draft.pick("cheekPuff") == (plan["cheekPuff"], pf.SUGGESTED)
    assert app.key_press(CTRL_Z)
    assert room.draft.pick("mouthSmileLeft") == (smile, pf.SUGGESTED)
    assert app.key_press(CTRL_Y)
    assert room.draft.pick("mouthSmileLeft") == (smile + 1, pf.ARTIST)
    assert len(app.history) == scene_history
    for _ in range(5):
        app.key_press(CTRL_Z)
    assert room.draft.neutral is None and not room.can_undo()
    assert not app.key_press(CTRL_Z) and "nichts" in app.status_message
    assert len(app.history) == scene_history


def test_split_off_gives_each_side_its_own_frame_and_confirm_keeps_the_frame(app, tmp_path):
    _path, plan, backend = _rom_ready(app, tmp_path)
    room = app.performer
    _with_neutral(app, backend)
    assert app.performer_action("split", "mouthSmile", False)
    assert app.performer_action("step", "mouthSmile", -1, "R")
    assert room.draft.pick("mouthSmileRight") == (plan["mouthSmile"] - 1, pf.ARTIST)
    assert room.draft.pick("mouthSmileLeft") == (plan["mouthSmile"], pf.SUGGESTED)
    assert len(pm.state(app).rows[[m.key for m in MOVEMENTS].index("mouthSmile")].cells) == 2
    assert app.performer_action("confirm", "noseSneer")
    assert room.draft.pick("noseSneerLeft") == (plan["noseSneer"], pf.ARTIST)
    assert app.performer_action("confirm_all")
    assert all(o == pf.ARTIST for _n, _f, o in room.draft.picks)
    assert app.performer_action("clear_pick", "cheekPuff")
    assert "cheekPuff" not in room.profile.picked()
    room.set_option("set_size", 33)
    assert "cheekPuff" in room.missing_names() and "cheekPuff" not in room.active_names()


def test_picks_need_the_rom_take_loaded(app, tmp_path):
    _path, plan, backend = _rom_ready(app, tmp_path)
    _with_neutral(app, backend)
    C, _T = ps.canon()
    other = ps.write_take(tmp_path / "other.facemesh.npz", [C] * 20)
    assert app.load_face_mesh(other)
    assert not app.performer.rom_loaded()
    assert not app.performer_action("step", "mouthSmile", 1)
    assert "Bewegungs-Aufnahme geladen" in app.status_message
    assert app.performer.rom is not None  # kept while another take is loaded


# -- the side-by-side view and the gaps ------------------------------------------------------------------------------------


def test_the_rebuilt_face_matches_the_tracked_one_at_a_picked_frame(app, tmp_path):
    _path, plan, backend = _rom_ready(app, tmp_path)
    room = app.performer
    _with_neutral(app, backend)
    _seek(app, backend, plan["mouthSmile"])
    v = room.view
    assert v is not None and v.row == plan["mouthSmile"]
    off = np.array([room.offset_cm, 0.0, 0.0])
    d = (v.tracked + off) - (v.rebuilt - off)
    assert np.abs(d).max() < 0.1 and np.sqrt((d * d).sum(1).mean()) < 0.02  # the 16 overlap a little at the mouth
    assert v.weights["mouthSmileLeft"] == pytest.approx(1.0, abs=0.05)
    assert set(v.weights) == set(NAMES)  # „Satz 33“ is the default (Manu 2026-12-27)
    tracked, rebuilt, points = app._performer_overlays
    assert tracked.visible and rebuilt.visible and not points.visible
    assert np.allclose(tracked.positions, v.tracked) and np.allclose(rebuilt.positions, v.rebuilt)
    assert tracked.positions[:, 0].mean() < 0 < rebuilt.positions[:, 0].mean()  # tracked left, rebuilt right
    assert app.performer_action("option", "offset_cm", 20.0)
    _ticks(app, 1)
    assert tracked.positions[:, 0].mean() < -15.0
    assert app.performer_action("option", "side_by_side", False)
    _ticks(app, 1)
    assert not tracked.visible and not rebuilt.visible


def test_the_gap_view_colours_points_and_the_worker_fills_the_strip(app, tmp_path):
    _path, plan, backend = _rom_ready(app, tmp_path)
    room = app.performer
    _with_neutral(app, backend)
    assert app.performer_action("option", "set_size", 16)
    _ticks(app, 1)
    assert set(room.view.weights) == set(CORE_16)
    assert app.performer_action("option", "gaps_on", True)
    _seek(app, backend, plan["mouthRollLower"])  # not in the 16: its region shows red
    _ticks(app, 1)
    points = app._performer_overlays[2]
    assert points.visible
    red = points.points("gap_red")
    assert red, "the unexplained lower lip shows red"
    lip = gap.REGIONS.index("lip_lower")
    assert room.view.gaps[lip] > gap.RED_AT
    room.worker.wait(60)
    _ticks(app, 1)
    assert room.strip is not None and room.strip.error is None
    fps = app.likeness.video.fps
    cells = room.strip_cells(0, 30, fps)
    assert len(cells) == 31 and all(c is not None and c[0] == gap.GREEN for c in cells[:10])  # the neutral start
    worst = room.strip_cells(plan["mouthRollLower"], plan["mouthRollLower"], fps)[0]
    assert worst[0] == gap.RED
    assert "Lücke" in pm.strip_tooltip(worst)
    # 33 names: the rolled lip is explained, the strip is recomputed
    assert app.performer_action("option", "set_size", 33)
    _ticks(app, 1)
    assert room.view.gaps[lip] < gap.YELLOW_AT
    room.worker.wait(60)
    _ticks(app, 1)
    assert room.strip_cells(plan["mouthRollLower"], plan["mouthRollLower"], fps)[0][0] == gap.GREEN


def test_smoothing_comes_from_the_worker_and_changes_nothing_on_a_clean_take(app, tmp_path):
    """„Glätten“ runs on its own, also with „Lücken“ off (Manu 2026-12-28: „glätten dauert immer scheinbar ewig, da
    steht immer nur, "rechnet..."“ - it ran only inside the strip's job)."""
    _path, plan, backend = _rom_ready(app, tmp_path)
    room = app.performer
    _with_neutral(app, backend)
    _seek(app, backend, plan["mouthSmile"])
    before = room.view.weights["mouthSmileLeft"]
    assert not room.gaps_on
    assert app.performer_action("option", "smooth", True)
    # Not ready until a tick takes the result; the worker's progress itself races the test (it may already be done).
    assert not room.filtered_ready()
    _ticks(app, 1)
    room.filter_worker.wait(60)
    _ticks(app, 2)
    assert room.filtered_ready() and room.filter_progress == 1.0
    assert not room.worker.busy and room.strip is None  # no strip was needed for it
    after = room.view.weights["mouthSmileLeft"]
    assert after != before and 0.5 < after <= before  # a 3-frame hold is softened, not lost
    _seek(app, backend, 4)
    assert room.view.weights["mouthSmileLeft"] < 0.05  # the neutral stays neutral
    assert app.performer_action("option", "gaps_on", True)  # the strip then uses the filtered landmarks
    _ticks(app, 1)
    room.worker.wait(60)
    _ticks(app, 1)
    assert room.strip is not None and room.strip.key[-1] is True and room.strip.filtered is None


# -- save, load, close ------------------------------------------------------------------------------------------------------


def test_save_load_and_the_refused_close(app, tmp_path):
    path, plan, backend = _rom_ready(app, tmp_path)
    room = app.performer
    _with_neutral(app, backend)
    assert not app.close_performer()  # unsaved: refused once
    assert app.performer_open and pm.state(app).close_asked
    assert not app.performer_action("save", "  ")
    assert app.performer_action("save", "Test Darsteller")
    saved = pf.PERFORMER_DIR / "Test_Darsteller.performer.npz"
    assert saved.is_file() and not room.dirty
    assert pm.state(app).profiles == (("Test_Darsteller", str(saved)),)
    prof = pf.load(saved)
    assert prof.meta["rom_take"]["sha256"] == pf.file_sha256(path)
    assert prof.meta["rom_take"]["file"] == path.name
    assert prof.content_sha256 == room.profile.content_sha256
    assert app.close_performer() and not app.performer_open
    # a fresh room: load the profile, adopt its own ROM take -> its picks again, nothing unsaved
    assert app.open_performer()
    room = app.performer
    assert app.performer_action("load", str(saved))
    assert room.profile is not None and room.profile.content_sha256 == prof.content_sha256
    assert app.performer_action("adopt")
    assert room.draft == prof.draft() and not room.dirty
    assert room.profile.content_sha256 == prof.content_sha256


def test_discard_and_close(app, tmp_path):
    _rom_ready(app, tmp_path)
    assert not app.close_performer()
    assert app.close_performer(force=True)
    assert not app.performer_open


def test_the_room_touches_no_scene_data(app, tmp_path):
    objects = len(app.scene.objects)
    _path, plan, backend = _rom_ready(app, tmp_path)
    _with_neutral(app, backend)
    app.performer_action("option", "gaps_on", True)
    app.performer.worker.wait(60)
    _ticks(app, 2)
    assert len(app.scene.objects) == objects
    assert app.scene.animation is None or not app.scene.animation.tracks
    assert len(app.history) == 0


def test_performers_and_capture_caches_are_git_ignored():
    text = (REPO / ".gitignore").read_text(encoding="utf-8")
    assert "/performers/" in text and "*.capture/" in text
    assert pf.PERFORMER_DIR.name == "performers"


def test_the_panel_state_is_latin1(app, tmp_path):
    _path, plan, backend = _rom_ready(app, tmp_path)
    _with_neutral(app, backend)
    st = pm.state(app)
    texts = [st.profile_line, st.frame_line, st.strip_line, pm.HINT_TAKE, pm.OPEN]
    texts += [r.label for r in st.rows] + [c.text for r in st.rows for c in r.cells]
    for t in texts:
        assert all(ord(ch) < 256 for ch in t), t
    assert BY_KEY["mouthSmile"].label == "Lächeln"


def test_a_scene_load_keeps_the_room_and_moves_its_overlays_to_the_new_viewport(app, tmp_path):
    _path, plan, backend = _rom_ready(app, tmp_path)
    _with_neutral(app, backend)
    old = app._performer_overlays
    app.init_scene("cube", face_mesh_overlay_type=GLReferenceLines)
    assert app.performer_open and app.performer.profile is not None  # the profile is not scene data
    new = app._performer_overlays
    assert new is not None and new is not old
    assert all(o in app.viewport.extra_overlays for o in new)
    _ticks(app, 1)
    assert app.performer.view is None  # the face mesh was the session's: nothing to show until one is loaded


def test_a_profile_of_the_older_cut_is_rebuilt_from_its_own_rom_take_and_asks_to_be_saved(app, tmp_path):
    path, plan, backend = _rom_ready(app, tmp_path)
    room = app.performer
    _with_neutral(app, backend)
    assert app.performer_action("save", "Alt")
    saved = pf.PERFORMER_DIR / "Alt.performer.npz"
    new = pf.load(saved)
    assert not new.outdated and new.meta["build"] == pf.BUILD
    old = pf.PerformerProfile({k: v for k, v in new.meta.items() if k != "build"}, new.neutral, new.shapes * 1.5,
                              new.masks, new.noise)  # as slice 1 wrote it: no build number, other shapes
    pf.save(old, saved)
    # loaded while its ROM take is adopted: rebuilt at once, unsaved
    assert app.performer_action("load", str(saved))
    assert not room.profile.outdated and room.profile.content_sha256 == new.content_sha256
    assert room.dirty and "neu berechnet" in app.status_message
    assert app.performer_action("save", "Alt") and not room.dirty
    # loaded while another take is the ROM take: kept as it is until its own ROM take is adopted again
    pf.save(old, saved)
    (tmp_path / "other").mkdir()
    other, _plan = ps.rom_take(tmp_path / "other", seed=11)
    assert app.load_face_mesh(other) and app.performer_action("adopt")
    assert app.close_performer(force=True) and app.open_performer()  # its suggestions discarded
    room = app.performer
    assert app.performer_action("load", str(saved)) and room.profile.outdated
    assert "ältere Rechnung" in app.status_message
    assert app.load_face_mesh(path) and app.performer_action("adopt")
    assert not room.profile.outdated and room.profile.content_sha256 == new.content_sha256
    assert room.dirty and "speichern" in app.status_message


def test_the_gap_report_says_which_regions_go_red_when_and_with_which_expression(app, tmp_path):
    _path, plan, backend = _rom_ready(app, tmp_path)
    room = app.performer
    _with_neutral(app, backend)
    assert not app.performer_action("report")  # no strip yet
    assert "Lücken" in app.status_message
    assert app.performer_action("option", "set_size", 16)
    assert app.performer_action("option", "gaps_on", True)
    _ticks(app, 1)
    room.worker.wait(60)
    _ticks(app, 1)
    assert app.performer_action("report")
    files = sorted((pf.PERFORMER_DIR / "reports").glob("*_Luecken_*.txt"))
    assert len(files) == 1 and "reports" in app.status_message
    text = files[0].read_text(encoding="utf-8")
    assert "Aufnahme: rom_synthetic.facemesh.npz" in text and "Satz 16" in text
    for part in ("== 1. Regionen", "== 2. Ausdrücke", "== 3. Rote Strecken", "== 4. Wann im Verlauf",
                 "== 5. Kopfhaltung", "Kopf nachführen an"):
        assert part in text
    region_lines = text.split("== 1. Regionen")[1].split("== 2.")[0].strip().splitlines()[1:]
    assert len(region_lines) == 21
    # the rolled lower lip is not in the 16: its hold is a red stretch, red in the lower lip
    stretches = text.split("== 3. Rote Strecken")[1]
    f = plan["mouthRollLower"]
    assert any(f"Bild {a}-" in stretches for a in (f - 1, f, f - 2)) and "Unterlippe" in stretches
