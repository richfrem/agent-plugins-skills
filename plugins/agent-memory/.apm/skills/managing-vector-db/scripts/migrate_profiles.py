"""Purpose: Rewrite an older profiles file in the current format. Previews unless --apply is given.

Older profiles also work without this, because they are converted each time they are read. No index is touched.

Key Input Dependencies: vector_config (conversion), configure (safe writing), the consumer's profiles file.

Script/Function Index:
    migrate    convert every profile and pin its model
    main       command line
"""
import argparse
import json
import shutil
from pathlib import Path
from typing import Any

from configure import write_json
from constants import MODEL_PINS, PROFILE_SCHEMA, consumer_project_root, profiles_path
from vector_config import read_profiles


def migrate(root: Path, apply: bool) -> dict[str, Any]:
    """Return the new file's content. With apply, back up the old file and replace it."""
    path = profiles_path(root)
    previous = path.read_bytes() if path.is_file() else None
    data = {**read_profiles(root), "version": PROFILE_SCHEMA}
    for profile in data["profiles"].values():
        embedder = profile["embedder"]
        pin = MODEL_PINS.get((embedder["provider"], embedder.get("model")))
        if pin:
            embedder.setdefault("revision", pin[1])
        profile.setdefault("decision", None)
    needed = json.loads(previous).get("version") != PROFILE_SCHEMA
    backup = path.with_name(f"{path.name}.v{json.loads(previous).get('version', 0)}.bak")
    if apply and needed:
        if backup.exists():
            raise ValueError(f"A backup already exists: {backup}")
        shutil.copy2(path, backup)
        write_json(path, data, previous)
    return {"path": str(path), "needed": needed, "applied": apply and needed,
            "backup": str(backup) if apply and needed else None, "result": data,
            "next": "Every index must be built again with a sync. Old index files are left in place."}


def main() -> None:
    """Preview or migrate."""
    parser = argparse.ArgumentParser(description="Convert vector profiles to the current format")
    parser.add_argument("--apply", action="store_true", help="Write. Without it, only preview")
    args = parser.parse_args()
    try:
        print(json.dumps(migrate(consumer_project_root(), args.apply), indent=2, ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
