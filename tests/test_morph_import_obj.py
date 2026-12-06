"""OBJ als Morph-Ziel (Manu 2026-12-03): die Punkte einer verformten OBJ-Datei werden die Offsets eines neuen Ziels.

Headless: die reine Rechnung (`mirai.morph_import`), dann der App-Weg (`Application.import_morph_target`) mit Export ->
Verformen -> Import, den Ablehnungen (andere Punktzahl, andere Faces, identisch, Ansicht offen) und Undo/Redo samt Regler.
"""

from __future__ import annotations

import tests._bootstrap  # noqa: F401

import pytest

from core import PointLayerInfo
from gui import morph_model
from mirai import morph_import, morph_targets
from mirai.interaction import commands
from tests.test_application_delete_dissolve import _app
from tests.test_morph_multi import CTRL_N, TAB


def _export(app, path):
    assert app.export_obj(path)
    return path.read_text().splitlines()


def _deform(lines, moves: dict[int, tuple[float, float, float]]):
    """The exported OBJ with `v` records (0-based file index) moved by a vector."""
    out, i = [], 0
    for line in lines:
        if line.startswith("v "):
            x, y, z = (float(t) for t in line.split()[1:4])
            dx, dy, dz = moves.get(i, (0.0, 0.0, 0.0))
            line = f"v {x + dx!r} {y + dy!r} {z + dz!r}"
            i += 1
        out.append(line)
    return "\n".join(out) + "\n"


def test_name_is_free_and_trimmed():
    assert morph_import.import_name(set(), "mund_offen") == "mund offen"
    assert morph_import.import_name({"smile"}, "smile") == "smile 2"
    assert morph_import.import_name({"smile", "smile 2"}, "smile") == "smile 3"
    assert len(morph_import.import_name(set(), "x" * 100)) <= 64
    assert morph_import.import_name(set(), "___") == "Import"


def test_import_an_exported_and_sculpted_file(tmp_path):
    app = _app(4)
    mesh = app.scene.mesh
    ids = list(mesh.all_vertex_ids())
    lines = _export(app, tmp_path / "base.obj")
    sculpted = tmp_path / "Lächeln_offen.obj"
    sculpted.write_text(_deform(lines, {2: (0.0, 0.0, 0.5), 5: (0.25, -0.5, 0.0)}), encoding="utf-8")
    depth = len(app.history._undo_stack)

    lid = app.import_morph_target(sculpted)
    assert lid is not None, app.status_message
    assert morph_targets.morph_target_ids(mesh) == [lid]
    assert mesh.point_layer_info(lid).name == "Lächeln offen"
    offsets = {v: tuple(d) for v, d in mesh.layer_items(lid) if tuple(d) != (0.0, 0.0, 0.0)}
    assert set(offsets) == {ids[2], ids[5]}  # only what moved: no export rounding noise in the others
    assert offsets[ids[2]] == pytest.approx((0.0, 0.0, 0.5), abs=1e-6)
    assert offsets[ids[5]] == pytest.approx((0.25, -0.5, 0.0), abs=1e-6)
    assert app.morph_current_target == lid
    assert app.morph_weight == 100  # it shows
    assert len(app.history._undo_stack) == depth + 1  # one step

    app.dispatch_command(commands.UNDO)
    assert morph_targets.morph_target_ids(mesh) == []
    app.dispatch_command(commands.REDO)
    assert morph_targets.morph_target_ids(mesh) == [lid]
    assert {r[0]: r[2] for r in app.morph_target_rows()} == {lid: 100}  # the slider comes back with it


def test_world_space_file_is_read_through_the_object_transform(tmp_path):
    app = _app(4)
    obj = app.scene.edit_object
    obj.transform = obj.transform.__class__(translation=(10.0, 0.0, 0.0), rotation=obj.transform.rotation, scale=1.0)
    lines = _export(app, tmp_path / "b.obj")  # world space: shifted by 10
    plain = tmp_path / "same.obj"
    plain.write_text("\n".join(lines) + "\n")
    assert app.import_morph_target(plain) is None and "equals the base" in app.status_message  # export -> import = zero
    moved = tmp_path / "moved.obj"
    moved.write_text(_deform(lines, {0: (0.0, 1.0, 0.0)}))
    lid = app.import_morph_target(moved)
    assert lid is not None
    ids = list(app.scene.mesh.all_vertex_ids())
    assert tuple(app.scene.mesh.layer_value(lid, ids[0])) == pytest.approx((0.0, 1.0, 0.0), abs=1e-6)


def test_a_file_that_is_not_this_mesh_is_refused_before_anything_changes(tmp_path):
    app = _app(4)
    mesh = app.scene.mesh
    lines = _export(app, tmp_path / "b.obj")
    depth = len(app.history._undo_stack)

    fewer = tmp_path / "fewer.obj"  # a points-only file with one point too few: the faces are not even needed
    fewer.write_text("\n".join(l for l in lines if l.startswith("v "))[: -len(next(l for l in reversed(lines) if l.startswith("v ")))] .rstrip("\n") + "\n")
    assert app.import_morph_target(fewer) is None and "points" in app.status_message

    other_faces = tmp_path / "faces.obj"
    faces = [i for i, l in enumerate(lines) if l.startswith("f ")]
    swapped = list(lines)
    swapped[faces[0]], swapped[faces[-1]] = "f 1 2 5 4 3", swapped[faces[0]]  # a face that is not in the mesh
    other_faces.write_text("\n".join(swapped) + "\n")
    assert app.import_morph_target(other_faces) is None and "faces" in app.status_message

    assert app.import_morph_target(tmp_path / "missing.obj") is None and "missing.obj" in app.status_message
    garbage = tmp_path / "garbage.obj"
    garbage.write_text("f 1 2 3\n")
    assert app.import_morph_target(garbage) is None
    assert morph_targets.morph_target_ids(mesh) == [] and len(app.history._undo_stack) == depth


def test_refused_in_the_editing_view_and_at_the_target_limit(tmp_path):
    app = _app(4)
    lines = _export(app, tmp_path / "b.obj")
    f = tmp_path / "t.obj"
    f.write_text(_deform(lines, {1: (0.0, 0.0, 1.0)}))
    assert app.key_press(CTRL_N), app.status_message
    assert morph_model.state(app).can_import
    depth = len(app.history._undo_stack)
    assert app.key_press(TAB), app.status_message  # the target's editing view
    assert not morph_model.state(app).can_import
    assert app.import_morph_target(f) is None and "base only" in app.status_message
    assert app.key_press(TAB)
    assert len(app.history._undo_stack) == depth

    mesh = app.scene.mesh
    while len(morph_targets.morph_target_ids(mesh)) < morph_targets.MAX_TARGETS:
        mesh.add_point_layer(PointLayerInfo(f"x{len(mesh.point_layer_ids())}"))
    assert not morph_model.state(app).can_import
    assert app.import_morph_target(f) is None and "most it can have" in app.status_message


def test_names_are_made_free_and_an_explicit_one_is_checked(tmp_path):
    app = _app(4)
    lines = _export(app, tmp_path / "b.obj")
    f = tmp_path / "pose.obj"
    f.write_text(_deform(lines, {1: (0.0, 0.0, 1.0)}))
    a = app.import_morph_target(f)
    b = app.import_morph_target(f)
    names = [app.scene.mesh.point_layer_info(x).name for x in (a, b)]
    assert names == ["pose", "pose 2"]
    assert app.import_morph_target(f, name="pose") is None and "name" in app.status_message
    assert app.import_morph_target(f, name="Mund") is not None
