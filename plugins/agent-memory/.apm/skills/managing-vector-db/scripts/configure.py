"""Purpose: Add a profile from a saved decision, whatever the input, model or store. Previews unless --apply is given.

Uses only the standard library. Installs nothing, builds nothing and never changes an existing profile.

Key Input Dependencies: a decision saved by select_vector.py and the consumer's profiles file.

Usage:
    python3 configure.py --profile NAME [--input PATH] [--decision FILE] [--index PATH] [--collection NAME] [--apply]

Paths are relative to the project folder. Prepared records need --input; everything else has a default there.

Script/Function Index:
    assemble       build the profile
    git_advice     warn when Git would commit an index, or ignore the profiles
    write_json     replace a file in one step, unless it changed meanwhile
    main           command line
"""
import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from constants import (
    COLLECTION, DECISION_NAME, FILES, FILES_PROFILE, INDEX_FOLDER, MANIFEST_NAME, MODEL_PINS, PROFILE_SCHEMA, PROFILE_VERSION, STORE_SUFFIX, consumer_project_root, profiles_path,
)
from project_files import DEFAULT_EXCLUDES, DEFAULT_EXTENSIONS
from vector_config import read_profiles

DEFAULT_MANIFEST = {
    "description": "Files to index", "include": ["./"], "exclude": DEFAULT_EXCLUDES, "extensions": DEFAULT_EXTENSIONS}


def inside(root: Path, path: str, what: str) -> str:
    """Return a path relative to the project, refusing any outside it."""
    full = (root / path).resolve()
    if not full.is_relative_to(root) or full == root:
        raise ValueError(f"{what} must be inside the project: {path}")
    return full.relative_to(root).as_posix()


def assemble(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    """Check the decision and paths, and return a profile that pins the exact model."""
    decision = json.loads((root / args.decision).read_text(encoding="utf-8"))
    kind, model, provider = decision.get("backend"), decision.get("model"), decision.get("provider")
    if decision.get("version") != PROFILE_VERSION or kind not in (*STORE_SUFFIX, COLLECTION):
        raise ValueError("Expected a decision that chose a store. Resolve a 'review' or lexical result first")
    if (provider, model) not in MODEL_PINS:
        raise ValueError(f"No pinned files for {model} with {provider}")
    files = decision.get("input") == FILES
    if not files and not args.input:
        raise ValueError("Prepared records need --input, the JSONL file to index")
    source = inside(root, args.input or MANIFEST_NAME, "--input")
    index = inside(root, args.index or f"{INDEX_FOLDER}/{args.profile}{STORE_SUFFIX.get(kind, '')}", "--index")
    if not files and not (root / source).is_file():
        raise ValueError(f"Records not found: {source}")
    if kind in STORE_SUFFIX and Path(index).suffix != STORE_SUFFIX[kind]:
        raise ValueError(f"--index must end in {STORE_SUFFIX[kind]}")
    if args.no_text and files:
        raise ValueError("--no-text is only for prepared records, whose text can be found by ID")
    store: dict[str, Any] = {"kind": kind, "path": index}
    if kind == COLLECTION:
        store["collection"] = args.collection or args.profile
    if args.no_text:
        store["store_text"] = False
    return {"decision": inside(root, args.decision, "--decision"),
            "source": {"kind": decision["input"], "manifest" if files else "path": source},
            "embedder": {"provider": provider, "model": model, "revision": MODEL_PINS[provider, model][1]},
            "store": store}


def git_advice(root: Path, index: str) -> list[str]:
    """An index holds the same text as its source, so it must be ignored; the profiles must not be."""
    def ignored(path: str) -> bool | None:
        """Ask Git, or return None outside a repository."""
        done = subprocess.run(["git", "-C", str(root), "check-ignore", "-q", path], capture_output=True, check=False)
        return {0: True, 1: False}.get(done.returncode)

    advice = []
    if Path(index).parts[0] != INDEX_FOLDER and (ignored(index) is False or ignored(f"{index}/x") is False and not Path(index).suffix):
        folder = Path(index).parent.as_posix()
        advice.append(f"Git does not ignore the index. Add this to .gitignore: "
                      f"{(folder if Path(index).suffix and folder != '.' else index)}/".replace("./", "", 1))
    settings = profiles_path(root).relative_to(root).as_posix()
    if ignored(settings):
        advice.append(f"Git ignores {settings}. Commit it, because it is the only record of these choices")
    return advice


def write_json(path: Path, data: dict[str, Any], previous: bytes | None) -> None:
    """Replace the file in one step. Refuse if someone else changed it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write((json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
            tmp.close()
            os.chmod(tmp.name, path.stat().st_mode & 0o777 if path.exists() else 0o644)
            if (path.read_bytes() if path.exists() else None) != previous:
                raise ValueError(f"{path} changed during setup")
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def add(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    """Preview the profile, or add it."""
    path = profiles_path(root)
    previous = path.read_bytes() if path.exists() else None
    data = json.loads(previous) if previous else {"version": PROFILE_SCHEMA, "profiles": {}}
    if data.get("version") != PROFILE_SCHEMA:
        raise ValueError("Run migrate_profiles.py first; the profiles file uses an older version")
    if not args.profile.strip() or args.profile in data["profiles"]:
        raise ValueError(f"Profile '{args.profile}' already exists or has no name. Choose another name")
    entry = assemble(args, root)
    if entry["source"]["kind"] != FILES and args.profile == FILES_PROFILE:
        raise ValueError("Prepared records need --profile, a name that says what they hold")
    others = sorted(item.name for item in (root / INDEX_FOLDER).glob("*") if not item.name.startswith("."))
    if previous:
        for name, other in read_profiles(root)["profiles"].items():
            if all(other["store"].get(key) == entry["store"].get(key) for key in ("path", "collection")):
                raise ValueError(f"Profile '{name}' already uses this index location")
    data["profiles"][args.profile] = entry
    data.setdefault("default_profile", args.profile)
    manifest = root / entry["source"].get("manifest", "")
    creates = entry["source"]["kind"] == FILES and not manifest.exists()
    if args.apply:
        if creates:
            write_json(manifest, DEFAULT_MANIFEST, None)
        write_json(path, data, previous)
        ignore = root / INDEX_FOLDER / ".gitignore"
        if Path(entry["store"]["path"]).parts[0] == INDEX_FOLDER and not ignore.exists():
            ignore.parent.mkdir(exist_ok=True)
            ignore.write_text("*\n", encoding="utf-8")
    return {"path": str(path), "profile": args.profile, "settings": entry, "creates_manifest": creates,
            "other_search_files": others,
            "advice": git_advice(root, entry["store"]["path"]), "applied": args.apply}


def main() -> None:
    """Add one profile."""
    parser = argparse.ArgumentParser(description="Add a vector profile from a saved decision")
    parser.add_argument("--decision", default=DECISION_NAME, help=f"Saved by select_vector.py; default: {DECISION_NAME}")
    parser.add_argument("--profile", default=FILES_PROFILE, help=f"Name of the index; default: {FILES_PROFILE}")
    parser.add_argument("--input", help=f"JSONL file of records, or a manifest of project files; default: {MANIFEST_NAME}")
    parser.add_argument("--index", help=f"New .npz or .sqlite file, or a Chroma folder; default: {INDEX_FOLDER}/PROFILE")
    parser.add_argument("--collection", help="Chroma collection; default: the profile name")
    parser.add_argument("--no-text", action="store_true", help="Records only: keep passage text out of the index")
    parser.add_argument("--apply", action="store_true", help="Write. Without it, only preview")
    args = parser.parse_args()
    try:
        print(json.dumps(add(args, consumer_project_root()), indent=2))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
