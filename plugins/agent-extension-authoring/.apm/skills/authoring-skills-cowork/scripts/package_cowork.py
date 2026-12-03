"""
Lightweight Cowork ZIP Packager
===============================

Purpose:
    Audit a Cowork skill or ``appPackage/`` plugin and package it into a clean
    ``.zip`` archive using only Python stdlib ``zipfile``, excluding ``evals/``,
    ``tests/``, and ``__pycache__/``.

Key Input Dependencies:
    - ``cowork_constants.py`` and ``audit_cowork.py`` in ``scripts/``.

Key Functions:
    - package_to_zip: Validate target and write deterministic ZIP archive.
    - main: CLI entry point.

Output:
    Validated ``.zip`` archive and JSON summary on stdout.
"""

import argparse
import json
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import cowork_constants as cc  # noqa: E402
from audit_cowork import audit_target  # noqa: E402


def _should_skip(rel_path: Path) -> bool:
    """Return True if rel_path belongs to source-only or cache folders."""
    if any(part in cc.NON_PACKAGE_DIRS or part in cc.IGNORED_DIRS for part in rel_path.parts):
        return True
    if rel_path.suffix.lower() in cc.IGNORED_SUFFIXES:
        return True
    return False


def package_to_zip(target_dir: Path, output_zip: Path, overwrite: bool = False) -> Dict[str, Any]:
    """Validate target_dir via audit_target and write a Cowork-ready ZIP archive.

    Args:
        target_dir: Path to skill folder or ``appPackage/`` plugin directory.
        output_zip: Destination ``.zip`` file path.
        overwrite: Allow replacing an existing ZIP file.

    Returns:
        Summary dict with archive path, type, and archived file list.
    """
    if output_zip.exists() and not overwrite:
        raise FileExistsError(f"Output ZIP already exists (pass --overwrite): {output_zip}")

    report = audit_target(target_dir, strict=False)
    if not report["passed"]:
        errors = [f for f in report["findings"] if f["severity"] == "error"]
        raise ValueError(f"Audit failed with {len(errors)} error(s): {errors[0]['message']}")

    output_zip.parent.mkdir(parents=True, exist_ok=True)
    archived: List[str] = []
    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for item in sorted(target_dir.rglob("*")):
            if item.is_dir():
                continue
            rel = item.relative_to(target_dir)
            if _should_skip(rel):
                continue
            arcname = rel.as_posix()
            zf.write(item, arcname=arcname)
            archived.append(arcname)

    return {
        "status": "packaged",
        "type": report["type"],
        "output_zip": str(output_zip),
        "file_count": len(archived),
        "files": archived,
    }


def main() -> int:
    """CLI entry point for lightweight Cowork ZIP packaging."""
    parser = argparse.ArgumentParser(description="Validate and zip a Cowork skill or appPackage.")
    parser.add_argument("--target", required=True, help="Path to skill folder or appPackage/ directory")
    parser.add_argument("--output", required=True, help="Output .zip path")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing ZIP")
    args = parser.parse_args()

    result = package_to_zip(Path(args.target), Path(args.output), overwrite=args.overwrite)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
