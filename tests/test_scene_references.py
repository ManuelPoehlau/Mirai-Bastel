"""AD-047 §16 (Manu 2026-12-27): the scene file brings the video, the face mesh and the performer room back in a fresh
app - frame, Von/Bis, camera view, presentation, picks, options - by file name only; a missing file is one phrase in the
load status and its entry survives the next save; a broken entry never stops the others. Headless (TraceStore, a fake
video backend), synthetic takes only."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401

from mirai import reference_files as rf
from mirai.application import Application
from mirai.performer import profile as pf
from scene_files import SceneFiles
from tests import performer_support as ps
from tests._video_fake import FakeBackend
from viewport.gl_reference_lines import GLReferenceLines

GL = {"face_mesh_overlay_type": GLReferenceLines}


def _app(available: bool = True) -> Application:
    app = Application()
    app.init_scene("cube", **GL)
    app.frame_scene()
    app.set_viewport_size(800, 600)
    room = app._likeness_room
    room.video_backend = lambda: FakeBackend(size=(640, 480), duration=4.0)
    room.video_availability = lambda: (available, "libmpv fehlt (test)")
    return app


def _ticks(app, n: int = 4) -> None:
    for _ in range(n):
        app.update_viewport(0.0)


def _settle(app) -> None:
    _ticks(app)
    FakeBackend.instances[-1].settle()
    _ticks(app, 2)


def _load(path, **kw) -> tuple[Application, SceneFiles]:
    app = _app(**kw)
    files = SceneFiles(app, gl_types=GL, directory=path.parent)
    assert files.load(path), app.status_message
    return app, files


@pytest.fixture
def setup(tmp_path, monkeypatch):
    """A saved scene: video at frame 25 with a range and looked through, face mesh, performer with unsaved picks."""
    monkeypatch.setattr(pf, "PERFORMER_DIR", tmp_path / "performers")
    FakeBackend.instances.clear()
    takes = tmp_path / "recordings"
    takes.mkdir()
    rom, _plan = ps.rom_take(takes)
    video = takes / "rom_synthetic.mp4"
    video.write_bytes(b"not a real video")
    app = _app()
    assert app.new_likeness_camera() and app.look_through(0)
    assert app.load_likeness_video(0, video)
    _ticks(app)
    assert app.load_face_mesh(rom) and app.open_performer() and app.performer_action("adopt")
    for frame, end in ((0, "start"), (9, "end")):
        assert app.seek_likeness_video_frame(frame)
        _settle(app)
        assert app.performer_action("neutral", end)
    assert app.performer_action("option", "set_size", 16)
    assert app.set_likeness_video_range(5, 90) and app.seek_likeness_video_frame(25)
    _settle(app)
    scene = tmp_path / "scenes" / "s.mirai.json"
    assert app.save_scene_file(scene), app.status_message
    return app, scene, takes, rom


def _section(scene) -> dict:
    return json.loads(scene.read_text(encoding="utf-8"))["view"]["references"]


def test_a_fresh_app_opens_the_scene_with_everything_loaded(setup):
    app, scene, takes, rom = setup
    free = json.loads(scene.read_text(encoding="utf-8"))["view"]["camera"]
    new, _files = _load(scene)
    assert new.status_message == "Scene: s.mirai.json" and new.reference_problems == []
    _settle(new)
    session = new.likeness
    assert session.video.path == takes / "rom_synthetic.mp4" and session.video.frame == 25
    assert new.likeness_video_range() == (5, 90)
    assert session.view.index == 0 and session.view.saved.yaw == pytest.approx(free["yaw"])
    assert new.face_mesh.asset.path == rom and new.face_mesh.index == app.face_mesh.index
    assert new.face_mesh.presentation == app.face_mesh.presentation
    a, b = app.performer, new.performer
    assert b.open and b.draft == a.draft and b.draft.picks and b.dirty  # unsaved picks come back unsaved
    assert b.set_size == 16 and b.rom_loaded()
    assert b.profile.content_sha256 == a.profile.content_sha256
    assert new.save_scene_file(scene) and _section(scene) == _section_of(app, scene)


def _section_of(app, scene) -> dict:
    return json.loads(json.dumps(app._references_section(scene.parent)))


def test_a_saved_profile_comes_back_clean(setup):
    app, scene, _takes, _rom = setup
    assert app.performer_action("save", "Test")
    assert app.save_scene_file(scene)
    new, _files = _load(scene)
    room = new.performer
    assert not room.dirty and room.display_name == "Test" and room.saved_path == app.performer.saved_path
    assert room.profile.content_sha256 == app.performer.profile.content_sha256


def test_missing_files_are_named_and_survive_a_save(setup, tmp_path):
    _app_, scene, takes, _rom = setup
    before = _section(scene)
    shutil.move(takes, tmp_path / "away")
    new, files = _load(scene)
    _ticks(new)
    assert "rom_synthetic.mp4‹ nicht gefunden" in new.status_message
    assert len(new.reference_problems) == 2  # the video; the take once, though the room names it too
    assert new.likeness.video is None and new.face_mesh is None and new.performer.rom is None
    assert files.save() == scene and _section(scene) == {**before, "video": {**before["video"], "looking": False}}
    shutil.move(tmp_path / "away", takes)
    again, _files = _load(scene)
    _settle(again)
    assert again.likeness.video.frame == 25 and again.performer.draft.picks and again.face_mesh is not None


def test_without_libmpv_the_video_entry_stays(setup):
    _app_, scene, _takes, _rom = setup
    new, files = _load(scene, available=False)
    assert "libmpv fehlt (test)" in new.status_message and new.face_mesh is not None
    assert files.save() and _section(scene)["video"]["frame"] == 25


def test_removed_references_leave_the_file(setup):
    _app_, scene, _takes, _rom = setup
    new, files = _load(scene)
    _settle(new)
    assert new.remove_likeness_video() and new.remove_face_mesh()
    assert files.save() and set(_section(scene)) == {"format", "performer"}


def test_deleting_the_camera_drops_or_shifts_a_missing_video(setup):
    _app_, scene, takes, _rom = setup
    (takes / "rom_synthetic.mp4").unlink()
    new, _files = _load(scene)
    assert new.likeness.video_wanted.camera == 0
    new.likeness.video_wanted = rf_wanted = type(new.likeness.video_wanted)(1, takes / "x.mp4")
    assert new.new_likeness_camera() and new.delete_likeness_camera(0)
    assert new.likeness.video_wanted == type(rf_wanted)(0, takes / "x.mp4")
    assert new.delete_likeness_camera(0) and new.likeness.video_wanted is None


def test_a_broken_entry_does_not_stop_the_others(setup):
    _app_, scene, _takes, _rom = setup
    data = json.loads(scene.read_text(encoding="utf-8"))
    data["view"]["references"]["video"]["camera"] = "x"
    data["view"]["references"]["performer"]["picks"] = [[1]]
    scene.write_text(json.dumps(data), encoding="utf-8")
    new, _files = _load(scene)
    assert len(new.reference_problems) == 2 and new.face_mesh is not None and not new.performer.open


def test_unsaved_picks_are_not_replaced_by_another_scene(setup):
    app, scene, _takes, _rom = setup
    draft = app.performer.draft
    data = json.loads(scene.read_text(encoding="utf-8"))
    data["view"]["references"]["performer"]["picks"] = []
    scene.write_text(json.dumps(data), encoding="utf-8")
    app.load_scene("file", scene_path=scene, **GL)
    assert app.performer.draft == draft and "behalten" in "; ".join(app.reference_problems)


def test_a_scene_without_references_has_no_section(tmp_path):
    app = _app()
    scene = tmp_path / "s.mirai.json"
    assert app.save_scene_file(scene)
    assert "references" not in json.loads(scene.read_text(encoding="utf-8"))["view"]


def test_paths_are_relative_inside_the_repository_and_beside_the_scene(tmp_path):
    scenes = rf.REPO_ROOT / "scenes"
    inside = rf.REPO_ROOT / "recordings" / "a.npz"
    assert rf.path_out(inside, scenes) == "../recordings/a.npz"
    assert rf.path_in("../recordings/a.npz", scenes) == inside
    assert rf.path_out(tmp_path / "v" / "a.mp4", tmp_path) == "v/a.mp4"
    assert Path(rf.path_out(tmp_path / "a.mp4", scenes)) == tmp_path / "a.mp4"
    assert rf.path_out(r"D:\Videos\a.mp4", scenes) == r"D:\Videos\a.mp4"
