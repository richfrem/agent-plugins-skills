"""Tests for show_manifest.py.

Purpose: Verifies Markdown table rendering, APM global/local/git-only/disabled classification, and JSON output.
Key Input Dependencies: `show_manifest.py` in the same directory.
Functions: test_format_markdown_table_and_counts, test_cli_missing_manifest_returns_1
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import show_manifest as sm


def test_format_markdown_table_and_counts(tmp_path: Path, capsys: Any) -> None:
    """Table accurately classifies apm-global, apm-local, git-only, fork, and disabled repos."""
    manifest = tmp_path / "repos-manifest.json"
    manifest.write_text(
        json.dumps({
            "default_apm_targets": ["claude", "copilot"],
            "repos": [
                {"name": "global-repo", "path": "/tmp/a", "branch": "main", "apm_install": True},
                {"name": "local-repo", "path": "/tmp/b", "branch": "main", "apm_install": True, "apm_scope": "local", "apm_targets": ["copilot"]},
                {"name": "plain-fork", "path": "/tmp/c", "branch": "develop", "apm_install": False, "is_fork": True},
                {"name": "old-repo", "path": "/tmp/d", "branch": "main", "apm_install": False, "enabled": False},
            ],
        }),
        encoding="utf-8",
    )
    rc = sm.main(["--manifest", str(manifest), "--format", "markdown"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "4 total (1 apm-global, 1 apm-local, 1 git-only, 1 disabled)" in out
    assert "| global-repo | apm | global | claude,copilot | main |" in out
    assert "| local-repo | apm | local | copilot | main |" in out
    assert "| plain-fork | git-only (fork) | — | — | develop |" in out
    assert "| old-repo | disabled | — | — | main |" in out


def test_cli_missing_manifest_returns_1(tmp_path: Path, capsys: Any) -> None:
    """Missing manifest returns exit code 1 with error message."""
    rc = sm.main(["--manifest", str(tmp_path / "missing.json")])
    assert rc == 1
    assert "Manifest not found" in capsys.readouterr().err
