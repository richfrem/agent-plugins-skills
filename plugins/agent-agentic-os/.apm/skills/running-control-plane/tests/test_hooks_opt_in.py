#!/usr/bin/env python3
"""
test_hooks_opt_in.py
=====================================
Purpose:
    The Agentic OS plugin hooks are on demand, like the control plane: with no
    `context/control-plane-mode` saying `enabled` they must do nothing, in any project.

Key Input Dependencies:
    - ../../../hooks/{session_start,update_memory}.py and ../../../hooks/scripts/{turn_evolution_guard,post_run_metrics}.py
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parents[3] / "hooks"
SCRIPTS = ["session_start.py", "update_memory.py", "scripts/turn_evolution_guard.py", "scripts/post_run_metrics.py"]


def _project(tmp_path: Path) -> Path:
    """A git repo with a logic change under src/ and an Agentic-OS-looking context/ folder (the worst case)."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x = 1\n")
    (tmp_path / "context").mkdir()
    (tmp_path / "context" / "events.jsonl").write_text("")
    return tmp_path


def _run(script: str, project: Path, both: bool = False) -> str:
    proc = subprocess.run([sys.executable, str(HOOKS / script)], cwd=project, input=json.dumps({"cwd": str(project)}),
                          env={**os.environ, "CLAUDE_PROJECT_DIR": str(project)}, capture_output=True, text=True,
                          timeout=20, check=False)
    assert proc.returncode == 0, proc.stderr
    return (proc.stdout + proc.stderr).strip() if both else proc.stdout.strip()


@pytest.mark.parametrize("script", SCRIPTS)
@pytest.mark.parametrize("mode", [None, "disabled", ""])
def test_hook_is_inert_unless_enabled(tmp_path: Path, script: str, mode) -> None:
    project = _project(tmp_path)
    if mode is not None:
        (project / "context" / "control-plane-mode").write_text(mode)
    out = _run(script, project)
    assert out in ("", '{"continue": true}'), out
    assert (project / "context" / "events.jsonl").read_text() == "", "hook wrote an event without opt-in"
    assert not (project / "context" / "memory").exists()


def test_evolution_guard_speaks_when_enabled(tmp_path: Path) -> None:
    project = _project(tmp_path)
    (project / "plugins" / "p").mkdir(parents=True)
    (project / "plugins" / "p" / "x.py").write_text("y = 2\n")
    (project / "context" / "control-plane-mode").write_text("enabled\n")
    assert "MECHANICAL" in _run("scripts/turn_evolution_guard.py", project, both=True)
