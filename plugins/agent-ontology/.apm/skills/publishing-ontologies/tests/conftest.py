"""Ensure sibling skill scripts are importable."""

import sys
from pathlib import Path

_SKILLS = Path(__file__).resolve().parents[2]
for _p in (
    _SKILLS / "publishing-ontologies" / "scripts",
    _SKILLS / "building-ontologies" / "scripts",
    _SKILLS / "querying-ontologies" / "scripts",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
