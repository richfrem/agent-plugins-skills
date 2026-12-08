"""Run the shell guard scripts on POSIX and Windows.

Purpose:
    Git runs hooks with its own sh. On Windows a script cannot be executed directly and a bare
    "bash" resolves to the WSL launcher, so tests must call Git's bash with a forward-slash path.

Key Input Dependencies:
    - git on PATH (Git for Windows supplies bash there)
"""

import os
import shutil
import sys
from pathlib import Path
from typing import List


def bash() -> str:
    """Return the bash executable that git hooks run under."""
    git = shutil.which("git")
    if os.name == "nt" and git:
        for folder in list(Path(git).resolve().parents)[1:3]:
            candidate = folder / "bin" / "bash.exe"
            if candidate.is_file():
                return str(candidate)
    return "bash"


def guard_argv(script: Path) -> List[str]:
    """Argv that runs a guard script the way git would."""
    if os.name == "nt":
        return [bash(), Path(script).as_posix()]
    return [str(script)]


def write_fake_cli(directory: Path, name: str, source: str) -> Path:
    """Write a Python program that PATH lookup and subprocess can run as `name`."""
    if os.name != "nt":
        program = Path(directory) / name
        program.write_text(f"#!{sys.executable}\n{source}", encoding="utf-8")
        program.chmod(0o755)
        return program
    script = Path(directory) / f"{name}_impl.py"
    script.write_text(source, encoding="utf-8")
    launcher = Path(directory) / f"{name}.cmd"
    launcher.write_text(f'@"{sys.executable}" "{script}" %*\n', encoding="utf-8")
    return launcher
