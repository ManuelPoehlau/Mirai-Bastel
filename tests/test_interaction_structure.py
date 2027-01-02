"""AD-027 §6 E5: the structure the interaction layer restructuring left behind, checked from the code.

(i)   `Application.__init__` sets no modal field: every field is in the non-modal set of AD-027 §3.1 below
      (modal state lives in the slot's sessions and hold keys);
(ii)  `controllers/` and `interaction/session.py` import nothing from `mirai.application`, and a controller reaches
      the app only through `AppServices`' public members (`services.py` alone holds `_app`);
(iii) every command has exactly one handler in the command table; the rest are named here with where they run;
(iv)  `can_run` is pure: two calls give the same answer and change no observation.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

import pytest

import tests._bootstrap  # noqa: F401
from mirai import application as application_module
from mirai.application import Application
from mirai.interaction import commands
from mirai.interaction.input import Input
from mirai.interaction.session import RunContext
from tests import interaction_trace as trace
from tests import test_interaction_scenarios as scenarios

_SRC = Path(application_module.__file__).resolve().parent

#: AD-027 §3.1: what `Application` may hold besides the slot - by kind. A new field belongs to one of these kinds
#: (or to a controller); a modal one (non-default only while an interaction runs) belongs in a session or hold key.
NON_MODAL_FIELDS = {
    # document state and the core structures
    "scene", "selection", "history", "_selection_undo_stack", "_selection_redo_stack", "_last_undo_redo_mesh_step",
    # construction and wiring: the slot, the services, the controllers, the command table, mode policies (stage 7)
    "interaction", "_services", "_gestures", "_objects", "_symmetry", "_morph", "_knife", "_pointer_tools", "_skeleton",
    "_paint_room", "_lookdev",  # AD-038: the LookDev room (view configuration, no interaction session)
    "_weight_room",  # AD-041: the Weight Room controller (its session runs in the slot)
    "_face_map",  # AD-051: the Face Mapping room controller (its session runs in the slot)
    "face_map_preview",  # AD-051 §2 item 5: the preview stage of the surface chain (view state)
    "_eyes",  # AD-033/035/036: the Eye Room (view configuration, presets, gaze, iris import; no interaction session)
    "_animation",  # AD-046: the animation controller (current frame, playback; key edits are History)
    "_brush",  # Brush Mode M1: the mode's controller (its session runs in the slot; the stroke is the session's)
    "_face_mesh",  # AD-050: the face-mesh reference (view data, no interaction session; a scene names its file)
    "_face_mesh_wanted", "reference_problems",  # AD-047 §16: a scene file's missing face mesh; its load status phrases
    "_face_mesh_overlay",  # AD-050: its viewport overlay (created with it)
    "_face_mesh_overlay_type",  # AD-050: the GL sink from `GL_TYPES` (like the other `*_overlay_type` wiring)
    "_performer",  # AD-053 slice 1: the performer room controller (no interaction session: it takes no viewport input)
    "_performer_overlays",  # AD-053 slice 1: its three host overlays while open (view only, like `_face_mesh_overlay`)
    "_playblast",  # AD-046 §17: the playblast controller (its session runs in the slot)
    "_strain",  # deformation diagnostics 2026-12-30: stretch / compression colours, face lines (view state, no session)
    "_strain_overlays",  # their two host overlays while the lines are on (view only)
    "_capture",  # AD-053 slice 3: the capture import and the video sync (no interaction session; edits are History)
    "_live",  # AD-053 §24 (trial): the live performer (view state, no interaction session, nothing stored)
    "_curve_edit",  # AD-046 §18: the curve tools (no state; edits are History)
    "_likeness_room",  # AD-042: the Likeness Room controller (view state, no interaction session; Application split
    # step 4, 2026-12-09 - its `.session`, the `LikenessSession`, is read directly by the camera-view code that stays)
    "_handlers", "_mode_policies", "tool_manager", "bindings", "keymap_load",
    # view state: camera, display, the viewport and its sinks and caches, picking
    "camera", "display", "viewport", "viewport_width", "viewport_height", "_look_row_index", "_pick_cache",
    "gpu_picking", "_loaded_view", "scene_path", "subdivision", "morph", "skin", "surface_chain", "_soft_overlay", "_soft_bands", "_soft_shading_overlay",
    "_soft_shading", "_weight_view", "_mask_overlay", "_tints_seen", "gizmo_enabled", "_gizmo_cache", "_gizmo_frame_cache",
    # input tracking and the hover (AD-019 `PointerGestures` included: navigation owns no keys, H2-R2)
    "pointer", "_cursor", "_press_point", "_shift_held", "_ctrl_held", "_alt_held", "coalesce_hover", "_hover_stale",
    # navigation and views
    "_orbit_virtual", "_view_name", "_ortho_auto",
    # Dynamic Orbit Focus (docs/WP_DYNAMIC_ORBIT_FOCUS.md): the worked area, its watch, the orbit anchor
    "dynamic_orbit_focus", "_orbit_focus", "_focus_tracker", "_orbit_anchor",
    # sticky settings
    "_soft", "gizmo_size_name", "tweak_command", "group_mask",
    # protection state per object (Mask, Hide, the active Polygroup) - not mesh data, no History
    "_masks", "_hiddens", "_active_regions",
    # AD-037: the paint pixels (document data beside `SceneObject.paint`), what painted objects show (derived) and the UV
    # check while it shows (view state)
    "paint", "paint_display", "_uv_check",
    # the status line and the AD-013 H2 host hooks
    "status_message", "status_serial", "command_gate", "_hover_suspended",
}

#: Commands that are not `Application`'s to run from the table, and where they run instead.
NOT_IN_TABLE = {
    # the window's own keys (`src/main.py`)
    **{command: "window" for command in commands.WINDOW_COMMANDS},
    # pointer clicks and drags (AD-019 `PointerGestures` -> `_execute_click` / `_execute_drag`)
    commands.SELECT: "click", commands.SELECT_ADD: "click", commands.SELECT_REMOVE: "click",
    commands.SELECT_TOGGLE: "click", commands.REGION_CLICK: "click",
    commands.SELECT_DRAG: "drag", commands.SELECT_DRAG_ADD: "drag", commands.SELECT_DRAG_REMOVE: "drag", commands.TWEAK: "drag",
    commands.ORBIT: "navigation", commands.PAN: "navigation", commands.ZOOM: "navigation",
    # resolved by the Knife session in its own context (AD-017)
    commands.KNIFE_COMMIT: "knife", commands.KNIFE_LIFT: "knife", commands.KNIFE_MIRROR_VARIANT: "knife",
    # resolved by the Brush Mode's session in its own context (the key down arms the stroke itself)
    **{command: "brush" for command in commands.BRUSH_COMMANDS},
    # resolved by the Paint Room's session in its own context (AD-037 §8 Phase 2)
    commands.PAINT_OPACITY_UP: "paint", commands.PAINT_OPACITY_DOWN: "paint",
    # bound or declared, no `Application` handler (a key press returns False, as before)
    commands.CLEAR_SELECTION: "none", commands.SPLIT_EDGE: "none", commands.ARTICULATION_RESTORE: "none",
}


def _class(module, name: str) -> ast.ClassDef:
    tree = ast.parse(inspect.getsource(module))
    return next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name)


def test_i_application_init_sets_only_non_modal_fields() -> None:
    init = next(f for f in _class(application_module, "Application").body
                if isinstance(f, ast.FunctionDef) and f.name == "__init__")
    fields = set()
    for node in ast.walk(init):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id == "self":
                    fields.add(target.attr)
    assert fields - NON_MODAL_FIELDS == set(), "a new Application field: modal state belongs in the slot (AD-027 §3.1)"
    assert NON_MODAL_FIELDS - fields == set(), "stale entries in NON_MODAL_FIELDS"


def _layer_files() -> list[Path]:
    return sorted((_SRC / "controllers").glob("*.py")) + [_SRC / "interaction" / "session.py"]


@pytest.mark.parametrize("path", _layer_files(), ids=lambda p: p.name)
def test_ii_the_layer_imports_nothing_of_the_application(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            assert not (module == "application" or module.endswith(".application")), (path.name, module)
            assert not any(alias.name == "application" for alias in node.names), path.name
        if isinstance(node, ast.Import):
            assert not any(alias.name.endswith("application") for alias in node.names), path.name


@pytest.mark.parametrize("path", sorted((_SRC / "controllers").glob("*.py")), ids=lambda p: p.name)
def test_ii_controllers_use_only_public_services(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Attribute):
            continue
        if path.name != "services.py":
            assert node.attr != "_app", f"{path.name}: only AppServices holds the app"
        owner = node.value
        named_services = (isinstance(owner, ast.Name) and owner.id == "services") or (
            isinstance(owner, ast.Attribute) and owner.attr == "services"
        )
        if named_services:
            assert not node.attr.startswith("_"), f"{path.name}: services.{node.attr}"


def test_iii_every_command_has_exactly_one_handler() -> None:
    app = Application()  # the table asserts one handler per command while it is built
    every = {value for name, value in vars(commands).items() if name.isupper() and isinstance(value, str)}
    table = set(app._handlers)
    assert table & set(NOT_IN_TABLE) == set()
    assert table | set(NOT_IN_TABLE) == every, "a command without a handler or a NOT_IN_TABLE entry"


_CONTEXTS = (RunContext("key", Input("key", "w")), RunContext("api"), RunContext("click"), RunContext("drag"),
             RunContext("wheel"), RunContext("ui", operands=False))


class _PurityDriver(trace.Driver):
    """After every event: every command from every source, asked twice - the same answer, the same observation as
    before the questions."""

    def _record(self, label, call):
        result = super()._record(label, call)
        app = self.app
        before = trace.observe(app, result)
        first = [app.can_run(command, ctx) for command in _EVERY for ctx in _CONTEXTS]
        second = [app.can_run(command, ctx) for command in _EVERY for ctx in _CONTEXTS]
        assert first == second, label
        assert trace.observe(app, result) == before, label
        return result


_EVERY = sorted({value for name, value in vars(commands).items() if name.isupper() and isinstance(value, str)})


@pytest.mark.parametrize(
    "scenario",
    [
        "test_v1_a_held_pivot_takes_esc_and_move_stays_armed",
        "test_v7_a_held_pivot_takes_the_click_under_the_open_preview_and_esc_closes_the_preview",
        "test_knife_session_commits_one_entry_and_a_second_session_cancels",
        "test_wer_with_a_one_shot_constraint_ctrl_snap_shift_fine_and_alt_orbit",
        "test_box_paint_and_lasso_select_and_esc_cancels_a_box",
        "test_morph_view_tab_w_n_drag_undo_and_back",
        "test_object_gestures_in_mode_4_with_a_mirror_pair",
    ],
)
def test_iv_can_run_is_pure(scenario: str, monkeypatch) -> None:
    monkeypatch.setattr(scenarios, "make_driver", _PurityDriver)
    getattr(scenarios, scenario)()
