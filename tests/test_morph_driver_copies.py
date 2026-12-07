"""AD-045 slice 2 (§14.1.4, §14.5 R3 / R5): every copy of a morph target carries its driver unchanged - rename, split,
Attach, the object mirror (the Core copies the value as it is; a side flip is later app behaviour) and save / load
through the app; Duplicate still refuses an object with targets (no copy to make). Headless (`Application` with its
trace viewport)."""

from __future__ import annotations

import tests._bootstrap  # noqa: F401

from core import BoneId, MorphDriver, ObjectTransform, PointLayerInfo, SelectionMode
from core.serialization import DRIVER_FORMAT_VERSION, scene_to_dict
from mirai import morph_targets
from mirai.interaction import commands
from mirai.mesh_assembly import NAME_SEPARATOR as SEP
from tests.test_application_delete_dissolve import _select
from tests.test_attach import _app, _part, _select as _select_objects
from tests.test_morph_isolate import _setup

LID_L = MorphDriver("lid_upper", BoneId(4))


def _drive(mesh, lid, driver: MorphDriver | None = LID_L) -> None:
    """Test setup (no Undo step): link the target as slice 3's panel will."""
    info = mesh.point_layer_info(lid)
    mesh.set_point_layer_info(lid, PointLayerInfo(info.name, info.kind, info.new_point, driver))


def _target(obj, name: str = "Wiggle"):
    lid = obj.mesh.add_point_layer(PointLayerInfo(name))
    for vid in obj.mesh.all_vertex_ids()[:3]:
        obj.mesh.set_layer_value(lid, vid, (0.1, 0.0, 0.0))
    _drive(obj.mesh, lid)
    return lid


def _drivers(mesh) -> dict:
    return {mesh.point_layer_info(lid).name: mesh.point_layer_info(lid).driver for lid in mesh.point_layer_ids()}


def test_rename_keeps_the_driver():
    app, mesh, lid, _ = _setup()
    _drive(mesh, lid)
    assert app.rename_morph_target("Lid zu L", lid), app.status_message
    assert mesh.point_layer_info(lid).name == "Lid zu L" and mesh.point_layer_info(lid).driver == LID_L


def test_split_gives_the_new_target_the_same_driver():
    app, mesh, lid, ids = _setup()
    _drive(mesh, lid)
    _select(app, SelectionMode.VERTEX, set(ids[:5]))
    assert app.split_morph_selection(), app.status_message
    new = app.morph_current_target
    assert new != lid and morph_targets.morph_target_ids(mesh) == [lid, new]
    assert mesh.point_layer_info(new).driver == LID_L == mesh.point_layer_info(lid).driver
    assert app.dispatch_command(commands.UNDO)
    assert morph_targets.morph_target_ids(mesh) == [lid] and mesh.point_layer_info(lid).driver == LID_L


def test_attach_carries_the_driver_of_a_source_target():
    app = _app()
    dst = app.scene.edit_object
    ear = _part(app, "Ear", ObjectTransform(translation=(3.0, 0.0, 0.0)))
    _target(ear)
    plain = _part(app, "Horn", ObjectTransform(translation=(-3.0, 0.0, 0.0)))
    plain_lid = _target(plain, "Bend")
    _drive(plain.mesh, plain_lid, None)
    _select_objects(app, ear, plain)
    assert app.dispatch_command(commands.ATTACH), app.status_message
    assert _drivers(dst.mesh) == {f"Ear{SEP}Wiggle": LID_L, f"Horn{SEP}Bend": None}
    assert app.dispatch_command(commands.UNDO)
    assert _drivers(ear.mesh) == {"Wiggle": LID_L}
    assert app.dispatch_command(commands.REDO)
    assert _drivers(dst.mesh)[f"Ear{SEP}Wiggle"] == LID_L


def test_duplicate_refuses_an_object_with_targets_as_before():
    """Duplicate has no copy rule for point layers yet (it refuses, unchanged), so it has no driver to lose."""
    app = _app()
    edit = app.scene.edit_object
    _target(edit, "Lid zu L")
    app.dispatch_command(commands.SET_OBJECT_MODE)
    app.selection.objects = {edit.id}
    count = len(app.scene.objects)
    assert app.duplicate_objects() is False and "morph targets" in app.status_message
    assert len(app.scene.objects) == count


def test_the_object_mirror_copies_the_driver_unchanged():
    app = _app()
    edit = app.scene.edit_object
    _target(edit, "Lid zu L")
    app.dispatch_command(commands.SET_OBJECT_MODE)
    app.selection.objects = {edit.id}
    mirrored = app.mirror_copy("X")
    assert mirrored is not None, app.status_message
    assert _drivers(mirrored.mesh) == {"Lid zu L": LID_L}  # the left eye's bone still: no side flip in the Core (R3)


def test_the_app_saves_a_driver_as_format_20_and_loads_it(tmp_path):
    app = _app()
    edit = app.scene.edit_object
    _target(edit, "Lid zu L")
    assert scene_to_dict(app.scene)["version"] == DRIVER_FORMAT_VERSION
    path = tmp_path / "driven.mirai.json"
    assert app.save_scene_file(path), app.status_message
    other = _app()
    other.load_scene("file", scene_path=path)
    assert _drivers(other.scene.edit_object.mesh) == {"Lid zu L": LID_L}
