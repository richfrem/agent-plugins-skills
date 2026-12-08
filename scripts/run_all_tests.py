#!/usr/bin/env python3
"""
run_all_tests.py
================

Purpose:
    Run every test folder in this repository separately, with the home directory redirected to a
    temporary folder so a badly isolated test cannot touch the real ~/.apm, ~/.ssh or ~/.gitconfig.

Key Input Dependencies:
    - git (lists the tracked test files) and pytest

Usage:
    python scripts/run_all_tests.py [path-filter ...]
"""

import os
import shutil
import site
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
NO_TESTS = 5  # pytest exit code for a folder with test-named files but no tests


def test_folders(filters: list[str]) -> list[str]:
    """Return the folders holding tracked test files, optionally filtered by substring."""
    listing = subprocess.run(["git", "ls-files", "*.py"], cwd=REPO_ROOT, capture_output=True, text=True, check=True)
    folders = {
        str(Path(line).parent.as_posix())
        for line in listing.stdout.splitlines()
        if Path(line).name.startswith("test_") or Path(line).stem.endswith("_test")
    }
    return sorted(f for f in folders if not filters or any(x in f for x in filters))


def isolated_environment(home: Path) -> dict[str, str]:
    """Environment whose HOME (POSIX) and USERPROFILE (Windows) point at an empty folder."""
    gitconfig = Path.home() / ".gitconfig"
    if gitconfig.is_file():
        shutil.copy2(gitconfig, home / ".gitconfig")
    return {
        **os.environ,
        "PYTHONUSERBASE": site.getuserbase(),  # keep user-installed packages importable
        "HOME": str(home),
        "USERPROFILE": str(home),
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def main() -> int:
    """Run each folder and print one summary line per folder; return 1 if any folder failed."""
    failed = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        env = isolated_environment(Path(home))
        for folder in test_folders(sys.argv[1:]):
            result = subprocess.run(
                [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", "-rfE", folder],
                cwd=REPO_ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            lines = result.stdout.strip().splitlines()
            print(f"{folder}: {lines[-1].strip('= ') if lines else 'no output'}", flush=True)
            if result.returncode not in (0, NO_TESTS):
                failed.append(folder)
                print("\n".join(x for x in lines if x.startswith(("FAILED", "ERROR"))), flush=True)
    print(f"\nFailing folders: {len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
