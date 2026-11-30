"""Test bootstrap: the experiment's own path setup (`_setup.py`: repo `src/`, `experiments/`, `lookdev_diffuse_area`,
`lookdev_pcss`, this directory). Run from the repo root, only when named (AGENTS.md §8a):

    python -m pytest experiments/lookdev_progressive/tests -q                # headless rows; GL rows skip without display
    xvfb-run -a python -m pytest experiments/lookdev_progressive/tests -q    # all
"""

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parents[1]
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import _setup  # noqa: E402,F401
