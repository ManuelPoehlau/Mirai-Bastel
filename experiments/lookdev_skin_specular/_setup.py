"""sys.path bootstrap of the skin-specular study (a copy of `lookdev_progressive/_setup.py`, plus that directory): `drag_cost._paths.ensure_paths` (repo `src/`, the repo root, `examples/`,
`experiments/`), then the experiments this one builds on - `lookdev_diffuse_area` (the RGBA32F capture, `area_math`)
and `lookdev_pcss` (the 32-key reference, `compare`) - and this directory. Import it first in every script."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parent
REPO = EXPERIMENTS.parent

if str(EXPERIMENTS) not in sys.path:
    sys.path.insert(0, str(EXPERIMENTS))

from drag_cost._paths import ensure_paths  # noqa: E402

ensure_paths()
for _p in (EXPERIMENTS / "lookdev_diffuse_area", EXPERIMENTS / "lookdev_pcss", EXPERIMENTS / "lookdev_progressive", HERE):
    if str(_p) not in sys.path:
        sys.path.append(str(_p))
