"""Purpose: Find project files, read them as searchable text and split notes into facts. No backend code.

Key Input Dependencies: a manifest JSON (include, exclude, extensions), ingest_code_shim for source code, and an
optional consumer-owned RLM summary cache named in .agent/learning/rlm_profiles.json.

Script/Function Index:
    Manifest           list the files a manifest selects
    load_manifest      read a manifest file
    load_summaries     read optional per-file summaries
    read_file          return one file as searchable text
    markdown_facts     split a note into sentences worth checking
"""
import json
import os
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Dict, List, Sequence

import ingest_code_shim
from console import log

DEFAULT_EXTENSIONS = [".md", ".txt", ".py", ".json", ".yaml", ".yml", ".sql", ".xml"]
CODE_EXTENSIONS = (".py", ".js", ".ts", ".tsx", ".xml", ".sql")
MIN_FACT_LENGTH = 20


class Manifest:
    """
    Wraps the raw manifest JSON dict and provides file discovery methods.
    """

    def __init__(self, data: Dict[str, Any], project_root: Path) -> None:
        """
        Initialize the Manifest.

        Args:
            data: Parsed JSON dictionary.
            project_root: Root path of the project.
        """
        self.data = data
        self.project_root = project_root
        self.include_dirs: List[str] = data.get("include", [])
        self.exclude_patterns: List[str] = data.get("exclude", [])
        self.extensions: List[str] = data.get("extensions", DEFAULT_EXTENSIONS)

    def _is_excluded(self, rel_path: str) -> bool:
        """Check whether any exclude text appears in the path. Wildcards are not supported."""
        for pattern in self.exclude_patterns:
            if pattern in rel_path:
                return True
        return False

    def _start_points(self, only: Sequence[str]) -> List[Path]:
        """Return the paths to walk: the included ones, narrowed to `only` so a small scope stays cheap."""
        included = [self.project_root / path for path in self.include_dirs]
        if not only:
            return included
        return [wanted if wanted.is_relative_to(path) else path
                for wanted in (self.project_root / item for item in only) for path in included
                if wanted.is_relative_to(path) or path.is_relative_to(wanted)]

    def _walk(self, start: Path) -> Iterator[str]:
        """Yield file names under a folder, without entering folders whose whole content is excluded."""
        for folder, children, names in os.walk(start):
            place = Path(folder).relative_to(self.project_root)
            children[:] = [child for child in children if not self._is_excluded((place / child).as_posix() + "/")]
            yield from ((place / name).as_posix() for name in names if name.endswith(tuple(self.extensions)))

    def get_files(self, only: Sequence[str] = ()) -> List[str]:
        """Return the selected files, relative to the project. `only` narrows them to some paths."""
        listed = {Path(item).as_posix() for item in self.include_dirs}
        found = set()
        for start in self._start_points(only):
            name = start.relative_to(self.project_root).as_posix()
            if start.is_dir():
                found.update(self._walk(start))
            elif start.is_file() and (name in listed or name.endswith(tuple(self.extensions))):
                found.add(name)
        return sorted(name for name in found if not self._is_excluded(name))

    def require_input(self) -> None:
        """Refuse a manifest that selects nothing or names a missing folder, so a typing error cannot empty an index."""
        gone = [path for path in self.include_dirs if not (self.project_root / path).exists()]
        if gone:
            raise ValueError(f"The manifest includes paths that do not exist: {gone}")
        if not self.get_files():
            raise ValueError("The manifest selects no files")


def load_manifest(path: Path, root: Path) -> Manifest:
    """Read a manifest. A missing or broken one is an error, not an empty project."""
    if not path.is_file():
        raise ValueError(f"Manifest not found at {path}")
    return Manifest(json.loads(path.read_text(encoding="utf-8")), root)


def load_summaries(root: Path, profile_name: str) -> Dict[str, dict]:
    """Read optional paired summaries from the consumer's configured cache."""
    profiles_path = root / ".agent" / "learning" / "rlm_profiles.json"
    try:
        profiles = json.loads(profiles_path.read_text(encoding="utf-8"))
        profile = profiles.get("profiles", {}).get(profile_name, {})
        if not profile.get("cache"):
            return {}
        cache_path = (root / profile["cache"]).resolve()
        entries = {}
        if cache_path.is_file():
            legacy = json.loads(cache_path.read_text(encoding="utf-8"))
            entries.update({k if k.endswith(".md") else k + ".md": v for k, v in legacy.items()})
        cache_dir = cache_path.with_suffix("")
        if cache_dir.is_dir():
            for note in cache_dir.rglob("*.md"):
                body = note.read_text(encoding="utf-8")
                if not body.startswith("---\n") or "\n---" not in body:
                    continue
                header, summary = body.split("\n---", 1)
                metadata = dict(line.split(":", 1) for line in header.splitlines()[1:] if ":" in line)
                entry = {k.strip(): v.strip().strip('"').strip("'") for k, v in metadata.items()}
                entry["summary"] = summary.strip().removeprefix("# Summary").strip()
                entries[note.relative_to(cache_dir).as_posix()] = entry
        return entries
    except (OSError, ValueError, TypeError, KeyError):
        return {}


def read_file(path: Path, summary: str | None = None) -> str:
    """Return a file's text. Code is outlined first; code that cannot be parsed is read as plain text."""
    content = ""
    if path.suffix.lower() in CODE_EXTENSIONS:
        try:
            content = ingest_code_shim.convert_code_file(path)
        except (ValueError, SyntaxError) as exc:
            log(f"[WARN] Reading {path.name} as plain text: {exc}")
    content = content or path.read_text(encoding="utf-8", errors="replace")
    if summary:
        content = f"--- RLM SUPER-RAG CONTEXT ---\n{summary}\n---------------------------\n\n{content}"
    return content


def markdown_facts(path: Path) -> List[str]:
    """Return each paragraph and list item longer than 20 characters, without headings or front matter."""
    text = path.read_text(encoding="utf-8", errors="replace")
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    facts: List[str] = []
    paragraph: List[str] = []

    def close() -> None:
        """Store the paragraph read so far."""
        facts.append(" ".join(paragraph))
        paragraph.clear()

    for line in map(str.strip, text.splitlines()):
        if not line or line.startswith(("#", "```")):
            close()
        elif re.match(r"[-*+]\s", line):
            close()
            facts.append(line[1:].strip())
        else:
            paragraph.append(line)
    close()
    return [fact for fact in facts if len(fact) > MIN_FACT_LENGTH]
