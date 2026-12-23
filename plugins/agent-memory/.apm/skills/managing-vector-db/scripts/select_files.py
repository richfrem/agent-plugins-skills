"""Purpose: Suggest which project files to index, or show what the saved manifest selects. Previews unless --apply is given.

Lists folders, never single files, so new files in them are picked up by the next sync. Files that Git ignores are
left out. Files may sit outside the main folder, but never outside its repository.

Key Input Dependencies: the consumer's main folder, and Git when there is a repository.

Usage:
    python3 select_files.py                               # show what the saved manifest selects, or suggest one
    python3 select_files.py --start ../src --start README.md [--type .md --type .py] [--exclude drafts/] [--apply]

Script/Function Index:
    git_lines    run a read-only Git listing
    suggest      build a manifest from starting paths
    passages_in  count the search passages the files would make
    describe     count the selected files by folder and type, and the types left out
    main         command line
"""
import argparse
import json
import os
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

from console import show
from constants import MANIFEST_NAME, consumer_project_root
from preparers import SIZES, split_text
from project_files import DEFAULT_EXCLUDES, DEFAULT_EXTENSIONS, Manifest, load_manifest, read_file, repository_top


def git_lines(folder: Path, *options: str) -> list[str]:
    """Return the paths Git lists, relative to the folder."""
    done = subprocess.run(["git", "-C", str(folder), "ls-files", "-z", *options], capture_output=True, text=True, check=True)
    return [line for line in done.stdout.split("\0") if line]


def suggest(main_folder: Path, starts: list[str], types: list[str], excludes: list[str]) -> dict[str, Any]:
    """Return a manifest for the starting paths. Paths are given relative to the main folder."""
    places = [Path(os.path.normpath(main_folder / start)) for start in starts]
    missing = [str(place) for place in places if not place.exists()]
    if missing:
        raise ValueError(f"Not found: {missing}")
    top, base = repository_top(main_folder), main_folder
    if not all(place.is_relative_to(main_folder) for place in places):
        if top is None or not all(place.is_relative_to(top) for place in places):
            raise ValueError("Files to index must be in the main folder or in its Git repository")
        base = top
    include = [place.relative_to(base).as_posix() + ("/" if place.is_dir() else "") for place in places]
    data: dict[str, Any] = {"description": "Files to index"}
    if base != main_folder:
        data["root"] = Path(os.path.relpath(base, main_folder)).as_posix()
    data.update(include=include, exclude=[*DEFAULT_EXCLUDES, *excludes], extensions=types or DEFAULT_EXTENSIONS)
    if top is not None:
        chosen = Manifest(data, base)
        ignored = git_lines(base, "--others", "--ignored", "--exclude-standard", "--directory", "--", *include)
        data["exclude"] += [path for path in ignored if chosen.get_files([path])]
    return data


def passages_in(root: Path, files: list[str]) -> int | str:
    """Count passages with the default sizes, without building anything. The store decision needs this number."""
    try:
        return sum(len(split_text(name, read_file(root / name), SIZES)) for name in files)
    except ModuleNotFoundError as exc:
        return f"not counted: install the packages first ({exc.name} is missing)"


def describe(selection: Manifest) -> dict[str, Any]:
    """Count what is selected, and name the file types in the same folders that are not."""
    files = selection.get_files()
    everything = Manifest({**selection.data, "extensions": [""]}, selection.project_root).get_files()
    folders = Counter("/".join(Path(name).parent.parts[:6]) or "." for name in files)
    return {"root": str(selection.project_root), "files": len(files), "passages": passages_in(selection.project_root, files),
            "by_type": dict(Counter(Path(name).suffix for name in files).most_common()),
            "by_folder": dict(sorted(folders.items())),
            "types_left_out": dict(Counter(Path(name).suffix or Path(name).name
                                           for name in set(everything) - set(files)).most_common())}


def main() -> None:
    """Suggest a manifest, or describe the saved one."""
    parser = argparse.ArgumentParser(description="Choose the project files to index")
    parser.add_argument("--start", action="append", default=[], metavar="PATH",
                        help="Folder or file to index, relative to the main folder. Subfolders are included. Repeatable")
    parser.add_argument("--type", action="append", default=[], metavar=".EXT", help="File type to index. Repeatable")
    parser.add_argument("--exclude", action="append", default=[], metavar="TEXT", help="Leave out paths containing this text")
    parser.add_argument("--apply", action="store_true", help="Save a new manifest. An existing one is never replaced")
    args = parser.parse_args()
    root = consumer_project_root()
    path = root / MANIFEST_NAME
    try:
        if path.exists():
            if args.apply or args.start:
                raise ValueError(f"{path} exists. Edit it, then run this command without options to see what it selects")
            show({"manifest": str(path), "saved": True, **describe(load_manifest(path, root))})
            return
        data = suggest(root, args.start or ["."], args.type, args.exclude)
        selection = Manifest(data, (root / data.get("root", ".")).resolve())
        selection.require_input()
        if args.apply:
            with path.open("x", encoding="utf-8") as stream:
                stream.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        show({"manifest": str(path), "saved": args.apply, "suggestion": data, **describe(selection)})
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
