"""Hide / Isolate with the border fixed and with symmetry (Manu 2026-12-10, `mirai.hidden`).

- Smooth / Relax keep the border of what is visible fixed, like a mesh border (`HiddenSet.border`).
- Under symmetry a hidden element whose mirror partner is visible is not in the way (`HiddenSet.blocking`): with one
  half hidden (Alt+Shift+H, `HIDE_HALF`) the visible half is edited with symmetry on, the hidden half follows exactly;
  topology edits whose mirror side reaches it are allowed, their new faces there stay hidden (`touches_hidden`,
  `HiddenSet.inherit`; the edits themselves: `test_hidden_topology.py`).
"""

from __future__ import annotations

import tests._bootstrap  # noqa: F401
from core import SelectionMode
from mirai.hidden import HiddenSet, half_faces, mirror_partners, touches_hidden
from mirai.interaction import commands as cmd
from mirai.interaction.input import Input
from mirai.symmetry import mirror_position
from tests.test_application_delete_dissolve import _app, _grid_face, _grid_vertex, _select
from tests.test_symmetric_ops import make_app


def _key(value: str, *modifiers: str) -> Input:
    return Input("key", value, frozenset(modifiers))


S, ALT_H, HIDE_HALF = _key("s"), _key("h", "alt"), _key("h", "alt", "shift")


def _tap(app, key: Input) -> None:
    app.pointer_motion(400.0, 300.0)
    assert app.key_press(key) is True
    app.key_release(Input("key", key.value))


# -- the border of an Isolate stays fixed --------------------------------------------------------


def test_smooth_keeps_the_border_of_the_visible_part_fixed():
    """4x4 grid, the left column of faces hidden: column 1 is now the visible border."""
    app = _app(4)
    mesh = app.scene.mesh
    border, inner = _grid_vertex(app, 2, 1), _grid_vertex(app, 2, 2)
    for v in (border, inner):
        x, y, _ = mesh.vertex_position(v)
        mesh.set_vertex_position(v, (x, y, 1.0))
    app.viewport.on_topology_changed()
    _select(app, SelectionMode.FACE, {_grid_face(app, r, 0) for r in range(4)})
    assert app.key_press(_key("h", "ctrl"))
    hidden = app._hidden
    assert border in hidden.border(mesh) and inner not in hidden.border(mesh)
    _select(app, SelectionMode.VERTEX, {border, inner})
    _tap(app, S)
    assert mesh.vertex_position(border)[2] == 1.0  # fixed like a mesh border
    assert mesh.vertex_position(inner)[2] < 1.0
    _select(app, SelectionMode.VERTEX, {border})
    app.pointer_motion(400.0, 300.0)
    assert not app.key_press(S)
    assert "border" in app.status_message
    assert app.key_press(ALT_H)
    assert not hidden.border(mesh)


def test_border_without_symmetry_is_every_visible_corner_of_a_hidden_face():
    app = _app(4)
    mesh = app.scene.mesh
    hidden = HiddenSet()
    keep = {_grid_face(app, r, c) for r in (1, 2) for c in (1, 2)}
    hidden.isolate_faces(mesh, keep)
    ring = {_grid_vertex(app, r, c) for r in (1, 2, 3) for c in (1, 2, 3)} - {_grid_vertex(app, 2, 2)}
    assert hidden.border(mesh) == ring
    assert hidden.blocking(mesh) == hidden.resolve(mesh)


# -- symmetry with a hidden mirror half ----------------------------------------------------------


def _visible_inner_vertex(app):
    """A vertex of the visible half, off the seam, not on the mesh border, whose partner is hidden."""
    mesh = app.scene.mesh
    resolved = app._hidden.resolve(mesh)
    partner = mirror_partners(mesh)
    for v in mesh.all_vertex_ids():
        p = partner.get(v)
        if p is None or p == v or v in resolved.vertices or p not in resolved.vertices:
            continue
        if all(len(mesh.edge_faces(e)) == 2 for e in mesh.vertex_edges(v)):
            ring = {f for e in mesh.vertex_edges(v) for f in mesh.edge_faces(e)}
            if not ring & resolved.faces:
                return v, p
    raise AssertionError("no visible inner vertex")


def test_hide_half_hides_one_side_and_swaps_on_the_second_press():
    app = make_app("head_basemesh")
    mesh = app.scene.mesh
    assert app.bindings.command_for(HIDE_HALF) == cmd.HIDE_HALF
    app.selection.mode = SelectionMode.FACE
    assert app.key_press(HIDE_HALF)
    first = app._hidden.faces()
    sides = half_faces(mesh, True), half_faces(mesh, False)
    assert first in sides and sides[0] and sides[1]
    assert len(app.history) == 0  # view state
    assert "symmetry stays on" in app.status_message
    assert app.key_press(HIDE_HALF)
    second = app._hidden.faces()
    assert second in sides and second != first
    assert mesh.symmetry_definition is not None
    assert app.key_press(ALT_H) and not app._hidden


def test_hide_half_is_refused_without_symmetry():
    app = make_app("head_basemesh", definition=False)
    assert not app.key_press(HIDE_HALF)
    assert "symmetry" in app.status_message and not app._hidden


def test_hidden_half_is_not_masked_and_has_no_border_at_the_seam():
    app = make_app("head_basemesh")
    mesh = app.scene.mesh
    app.selection.mode = SelectionMode.VERTEX
    assert app.key_press(HIDE_HALF)
    hidden = app._hidden
    assert not hidden.blocking(mesh)  # every hidden element has a visible partner
    assert not hidden.border(mesh)
    v, p = _visible_inner_vertex(app)
    mask = app._mask_values({v})
    assert mask.get(v, 0.0) == 0.0 and mask.get(p, 0.0) == 0.0


def test_smooth_on_the_visible_half_mirrors_onto_the_hidden_half():
    """Before 2026-12-10: "all selected points are masked" (the hidden partner's mask reached the visible side)."""
    app = make_app("head_basemesh")
    mesh = app.scene.mesh
    definition = mesh.symmetry_definition
    app.selection.mode = SelectionMode.VERTEX
    assert app.key_press(HIDE_HALF)
    v, p = _visible_inner_vertex(app)
    x, y, z = mesh.vertex_position(v)
    mesh.set_vertex_position(v, (x, y, z + 0.05))  # a bump to smooth away
    mesh.set_vertex_position(p, mirror_position((x, y, z + 0.05), definition.plane_point, definition.plane_normal))
    app.viewport.on_vertices_moved({v, p})
    before = mesh.vertex_position(v)
    _select(app, SelectionMode.VERTEX, {v})
    _tap(app, S)
    assert mesh.vertex_position(v) != before, app.status_message
    expected = mirror_position(mesh.vertex_position(v), definition.plane_point, definition.plane_normal)
    assert all(abs(a - b) < 1e-9 for a, b in zip(mesh.vertex_position(p), expected))


def test_a_hidden_mirror_half_is_not_in_the_way_of_a_topology_edit():
    """Before 2026-12-10 (second slice) refused: new faces on the hidden side would not have stayed hidden."""
    app = make_app("head_basemesh")
    mesh = app.scene.mesh
    hidden = HiddenSet()
    hidden.hide_faces(half_faces(mesh, True))
    partner = mirror_partners(mesh)
    pairs = [(v, p) for v, p in partner.items() if p != v and hidden.is_hidden_vertex(mesh, p)
             and not hidden.is_hidden_vertex(mesh, v)]
    assert pairs
    assert not any(touches_hidden(mesh, hidden, [v]) for v, _p in pairs)  # its partner lies in the hidden half
    # hidden on both sides (a pair hidden together) is in the way again
    v, p = pairs[0]
    around = {f for e in mesh.vertex_edges(v) for f in mesh.edge_faces(e)}
    hidden.hide_faces(around)
    assert touches_hidden(mesh, hidden, [v]) and touches_hidden(mesh, hidden, [p])
    mesh.symmetry_definition = None
    hidden._changed()
    far = [u for u in mesh.all_vertex_ids() if not touches_hidden(mesh, hidden, [u])]
    assert far  # without symmetry only the neighbourhood counts
    assert touches_hidden(mesh, hidden, [p])  # and every hidden element is in the way
