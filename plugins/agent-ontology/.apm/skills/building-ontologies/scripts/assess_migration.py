"""Assess only explicitly authorized files. Return positions and signals, never contents."""

import argparse
import json
from pathlib import Path

from constants import MIGRATION_SIGNALS


def assess(root: Path, files: list[str]) -> list[dict]:
    """Restrict reads to named regular files in the selected project."""
    root = root.resolve(strict=True)
    rows = []
    for number, name in enumerate(files, 1):
        row = {"input": number, "status": "unresolved", "signals": []}
        rows.append(row)
        try:
            path = Path(name)
            if path.is_absolute() or ".." in path.parts:
                continue
            target = root / path
            if any(
                p.is_symlink()
                for p in [target, *target.parents]
                if p != root and p.is_relative_to(root)
            ):
                continue
            if not target.is_file() or target.stat().st_size > 2_000_000:
                continue
            text = target.read_text(encoding="utf8").replace("\\", "/")
        except (OSError, UnicodeError):
            continue
        signals = [
            k for k, terms in MIGRATION_SIGNALS.items() if any(t in text for t in terms)
        ]
        row["signals"] = signals
        if (
            "agent-memory/.apm/skills/building-ontologies" in text
            or "agent-memory/skills/building-ontologies" in text
        ):
            row["status"] = "incompatible"
        elif "agent-memory" in text and "agent-ontology" in text:
            row["signals"].append("verify ownership")
        elif "import" in signals:
            row["status"] = "update recommended"
        elif signals:
            row["status"] = "unchanged"
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("files", nargs="+")
    args = parser.parse_args()
    try:
        print(json.dumps(assess(args.root, args.files), indent=2))
    except (OSError, RuntimeError):
        parser.exit(1, "Unable to read selected root.\n")
