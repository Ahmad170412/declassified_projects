"""
PRODUCTION — compatibility entry point (v6.1)
=============================================
The TETRA facade lives in __init__.py; this module exists so the documented
import style works everywhere (docstrings, test_pipeline.py, benchmark/):

    from PRODUCTION import TETRA

It re-exports the same public API as the package root.
"""
from __future__ import annotations

import os
import sys

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from __init__ import TETRA  # noqa: E402
from __init__ import guard_input, guard_output  # noqa: E402
from __init__ import normalize_prompt, layer1, layer2, check_output  # noqa: E402,F401

__all__ = [
    "TETRA",
    "guard_input",
    "guard_output",
    "normalize_prompt",
    "layer1",
    "layer2",
    "check_output",
]
