"""
Purpose:
    Tests for `file_status.py`: what is current, behind or never read, for the ontology and the search index.

Key Input Dependencies:
    - file_status.py in `scripts/`; the repository fixture in test_ingest_claims.py.

Usage:
    python3 -m pytest tests/test_file_status.py -q

Index:
    test_rows_show_what_is_behind    each file carries both states
"""

import subprocess
from pathlib import Path

import file_status as fs
import ingest_claims as ic
from test_ingest_claims import _extraction, _make_fixture


def test_rows_show_what_is_behind(tmp_path: Path) -> None:
    """A read file turns behind when edited; an unread one says so; search states come through."""
    repo, manifest = _make_fixture(tmp_path)
    (repo / "docs" / "other.md").write_text("x", encoding="utf-8")
    for args in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "c"]):
        subprocess.run(["git", "-C", str(repo), *args], check=True)
    assert ic.merge_extraction(manifest, repo, _extraction(), "T", "internal", False)["ok"]
    rows = {r["path"]: r for r in fs.file_status(manifest, repo, {"docs/other.md": {"state": "current", "loaded_on": "d"}})}
    assert rows["docs/other.md"]["ontology"] == "never read" and rows["docs/other.md"]["loaded_on"] == "d"
    assert rows["docs/appgw.md"]["search"] == "not indexed"
    (repo / "docs" / "appgw.md").write_text("edited", encoding="utf-8")
    edited = {r["path"]: r for r in fs.file_status(manifest, repo)}["docs/appgw.md"]
    assert edited["changed_on"] == "uncommitted" and edited["ontology"] == "behind" and edited["search"] == "unknown"
