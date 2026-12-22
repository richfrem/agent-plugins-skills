"""Compare two disposable publication directories without exposing payloads."""

import argparse
import hashlib
import json
from pathlib import Path


def inventory(directory: Path) -> dict:
    """Hash every regular file in an explicitly scoped output directory."""
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError
    result = {}
    for path in directory.rglob("*"):
        if path.is_symlink():
            raise ValueError
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError
        with path.open("rb") as stream:
            digest = hashlib.sha256()
            for chunk in iter(lambda: stream.read(65536), b""):
                digest.update(chunk)
        result[path.relative_to(directory)] = digest.digest()
    if not result or not any(p.suffix == ".json" for p in result):
        raise ValueError
    return result


def compare(before: Path, after: Path) -> dict:
    """Count additions, removals and byte changes for identical source inputs."""
    if before.samefile(after):
        raise ValueError
    old, new = inventory(before), inventory(after)
    return {
        "identical": old == new,
        "added": len(new.keys() - old.keys()),
        "removed": len(old.keys() - new.keys()),
        "changed": sum(old[p] != new[p] for p in old.keys() & new.keys()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    try:
        report = compare(args.before, args.after)
    except (OSError, ValueError):
        parser.exit(
            2,
            "Supply separate, readable publication directories with JSON and no links.\n",
        )
    print(json.dumps(report))
    raise SystemExit(0 if report["identical"] else 1)
