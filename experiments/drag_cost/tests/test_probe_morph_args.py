"""Argument handling and import boundary of the morph probe (AD-025 Phases 3, 4 and 5) - headless: no pyglet,
no window (the probe imports pyglet and `src/main.py` lazily)."""

from __future__ import annotations

import ast
import inspect

import pytest

from drag_cost import probe_morph_gl as probe
from drag_cost._paths import REPO_ROOT


def test_defaults_are_head_body_and_gollum_20k():
    args = probe.build_parser().parse_args([])
    assert args.assets == list(probe.DEFAULT_ASSETS) and args.steps == probe.DEFAULT_STEPS
    assert args.reps == probe.DEFAULT_REPS and args.only_topology is False
    assert probe.resolve_mesh("head_basemesh").name == "head_basemesh.obj"
    assert probe.resolve_mesh("examples/meshes/gollum_20k.obj") == REPO_ROOT / "examples/meshes/gollum_20k.obj"


def test_an_unknown_mesh_exits_with_the_known_names():
    with pytest.raises(SystemExit, match="head_basemesh"):
        probe.resolve_mesh("no_such_mesh")


def test_imports_only_src_examples_and_its_own_folder():
    tree = ast.parse(inspect.getsource(probe))
    modules = {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    modules |= {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert modules <= {"__future__", "argparse", "gc", "math", "random", "sys", "time", "tracemalloc", "pathlib",
                       "drag_cost", "loaders",
                       "pyglet", "main", "mirai", "core", "viewport"}


def test_topology_rows_cover_the_phase5_operations():
    args = probe.build_parser().parse_args(["--only-topology", "--reps", "3"])
    assert args.only_topology and args.reps == 3
    assert probe.TOPOLOGY_OPS == ("knife", "loop insert", "extrude", "collapse")


def test_phase4_rows_and_memory_mode():
    args = probe.build_parser().parse_args([])
    assert args.targets == [1, 10] and not args.only_phase4 and not args.no_subd and not args.memory
    args = probe.build_parser().parse_args(["--only-phase4", "--targets", "1", "10", "--no-subd"])
    assert args.only_phase4 and args.targets == [1, 10] and args.no_subd
    assert probe.build_parser().parse_args(["--memory"]).memory
    assert probe.MEMORY_COUNTS == (10, 50) and probe.OCCUPANCIES == (15, 100)
    assert probe.resolve_mesh(probe.MEMORY_ASSETS[1]).name == "gollum.obj"


def test_skin_rows_mode():
    """AD-028 §5.4: `--only-skin` - pose steps of a jaw-like region of 5 / 15 / 100 %, plain, with a target and with
    SubD level 2."""
    args = probe.build_parser().parse_args(["--only-skin"])
    assert args.only_skin and not args.only_phase4 and args.assets == list(probe.DEFAULT_ASSETS)
    assert probe.SKIN_REGIONS == (5, 15, 100)
    assert probe.SKIN_VARIANTS == ("plain", "morph 60 %", "SubD L2")


def test_rest_cross_rows_default_to_the_gollum_scene_and_the_dense_fixture():
    """Animation audit C1 (2026-12-05): `--only-rest-cross` measures the jaw's rest <-> posed transitions."""
    args = probe.build_parser().parse_args(["--only-rest-cross", "--reps", "4"])
    assert args.only_rest_cross and args.reps == 4 and args.assets == list(probe.DEFAULT_ASSETS)
    assert [probe.resolve_mesh(a) for a in probe.REST_CROSS_ASSETS] == [REPO_ROOT / a for a in probe.REST_CROSS_ASSETS]
    assert probe.PLAYBACK_P95_MS == 41.7
