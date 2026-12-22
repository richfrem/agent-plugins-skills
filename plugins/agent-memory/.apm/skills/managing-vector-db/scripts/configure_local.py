"""Purpose: Preview a local profile from an interview result and merge only new names.

Uses only the standard library. Does not install, ingest, or change the default.

Key Input Dependencies: Standard library, selector decision and consumer profile JSON.
"""
import argparse
import json
import os
import tempfile
from pathlib import Path

from constants import (
    LOCAL_PROVIDER, LOCAL_SUFFIX, MODEL_PREFIXES, PROFILE_PATH, PROFILE_SCHEMA,
    PROFILE_VERSION, consumer_project_root,
)


def assemble(args: argparse.Namespace, root: Path) -> dict:
    """Check the chosen input and reserve an unused consumer-owned output path."""
    decision = json.loads(args.decision.read_text(encoding="utf-8"))
    backend = decision["backend"]
    if decision["version"] != PROFILE_VERSION or backend not in LOCAL_SUFFIX:
        raise ValueError("Expected an approved local selection")
    if decision["model"] not in MODEL_PREFIXES or not args.revision.strip() or not args.profile.strip():
        raise ValueError("Check local model, profile and revision")
    source = (root / args.records).resolve()
    target = (root / args.index).resolve()
    if not source.is_file() or target.exists() or target.suffix != LOCAL_SUFFIX[backend]:
        raise ValueError("Choose an existing input file and a new matching index destination")
    return dict(backend=backend, records=str(source.relative_to(root)), index=str(target.relative_to(root)),
                provider=LOCAL_PROVIDER, embedding_model=decision["model"], revision=args.revision)


def merge(args: argparse.Namespace, root: Path, entry: dict) -> None:
    """Ensure existing names, paths, defaults and unknown settings survive."""
    path = root / PROFILE_PATH
    previous = path.read_bytes() if path.exists() else None
    data = json.loads(previous) if previous is not None else dict(version=PROFILE_SCHEMA, profiles={})
    profiles = data["profiles"]
    if args.profile in profiles:
        raise ValueError("Existing profile. Choose another name or resume without setup")
    for other in profiles.values():
        if other.get("index") and (root / other["index"]).resolve() == root / entry["index"]:
            raise ValueError("Destination already assigned")
    profiles[args.profile] = entry
    print(json.dumps(dict(path=str(path), profile=args.profile, settings=entry), indent=2))
    if not args.apply:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write((json.dumps(data, indent=2) + "\n").encode())
            tmp.close()
            if (path.read_bytes() if path.exists() else None) != previous:
                raise ValueError("Profiles changed during setup")
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def main() -> None:
    """Process an explicit local profile request."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decision", type=Path, required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--records", required=True)
    parser.add_argument("--index", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    root = consumer_project_root()
    try:
        merge(args, root, assemble(args, root))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
