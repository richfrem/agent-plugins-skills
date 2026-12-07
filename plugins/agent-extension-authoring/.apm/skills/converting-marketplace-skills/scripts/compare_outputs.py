#!/usr/bin/env python3
"""Run one command against a source skill and its converted copy, then compare outputs.

Purpose:
    Proves behavioural parity. The command runs twice; {skill} is replaced with the
    skill directory and {out} with a fresh output directory under --workdir.
    Line endings and generated GUIDs are ignored. The command executes skill code,
    so only run it on skills you have read.

Usage Examples:
    python compare_outputs.py --source <skill> --converted temp/converted-skills/<name> \
        --workdir temp/converted-skills/outputs -- \
        python {skill}/scripts/render.py --input data.json --out-dir {out}

Function Index:
    - normalize(path)
    - run_once(command, skill_dir, out_dir)
    - compare_trees(left, right)
    - main(argv)
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

GUID_RE = re.compile(rb"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def normalize(path: Path) -> bytes:
    """Return file bytes with line endings and GUIDs neutralised."""
    return GUID_RE.sub(b"GUID", re.sub(rb"\r+\n", b"\n", path.read_bytes()))


def run_once(command: list[str], skill_dir: Path, out_dir: Path) -> None:
    """Run the command for one skill copy.

    Raises:
        RuntimeError: If the command exits non-zero.
    """
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)
    argv = [a.replace("{skill}", str(skill_dir)).replace("{out}", str(out_dir)) for a in command]
    if argv[0] in ("python", "python3"):
        # Windows would otherwise pick the base interpreter and miss this environment's packages.
        argv[0] = sys.executable
    proc = subprocess.run(argv, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    if proc.returncode != 0:
        raise RuntimeError(f"command failed ({proc.returncode}) for {skill_dir}")


def compare_trees(left: Path, right: Path) -> list[tuple[str, bool]]:
    """Return (relative path, matches) for every file found in either tree."""
    names = sorted(
        {p.relative_to(root).as_posix() for root in (left, right) for p in root.rglob("*") if p.is_file()}
    )
    return [
        (n, (left / n).is_file() and (right / n).is_file() and normalize(left / n) == normalize(right / n))
        for n in names
    ]


def main(argv: list[str] | None = None) -> int:
    """Return 0 only if both runs produce the same, non-empty set of outputs."""
    parser = argparse.ArgumentParser(description="Compare source and converted skill outputs.")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--converted", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, required=True, help="Receives original/ and converted/.")
    parser.add_argument("command", nargs="+", help="Command after '--', using {skill} and {out}.")
    args = parser.parse_args(argv)
    left, right = args.workdir.resolve() / "original", args.workdir.resolve() / "converted"
    try:
        run_once(args.command, args.source.resolve(), left)
        run_once(args.command, args.converted.resolve(), right)
    except (RuntimeError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    results = compare_trees(left, right)
    for name, same in results:
        print(f"{'SAME' if same else 'DIFF'}  {name}")
    if not results:
        print("Error: the command wrote nothing to {out}; nothing was compared.", file=sys.stderr)
    return 0 if results and all(same for _, same in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
