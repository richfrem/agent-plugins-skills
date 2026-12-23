"""Purpose: Turn project files or prepared records into passages. Knows nothing about models or stores.

Key Input Dependencies: project_files (manifest, readers), langchain-text-splitters for project files only.

Script/Function Index:
    in_scope           whether a source lies under one of the given paths
    source_digest      hash of everything a reader or a model would see for one source
    split_text         split one file's text into passages
    Preparer           the interface
    FilePreparer       project files chosen by a manifest
    RecordPreparer     prepared JSONL records
"""
import hashlib
import json
from abc import ABC, abstractmethod
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

from project_files import DEFAULT_EXTENSIONS, load_manifest, load_summaries, markdown_facts, read_file
from vector_types import Passage, Probe

SEPARATORS = ["\n\n", "\n", " ", ""]
SIZES = {"parent_size": 2000, "parent_overlap": 200, "child_size": 400, "child_overlap": 50}


def digest_of(value: Any) -> str:
    """Return a SHA-256 of any JSON value."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def in_scope(source: str, only: Sequence[str]) -> bool:
    """Say whether a source is one of the paths or lies inside one. No paths means everything."""
    return not only or any(path in ("", ".") or source == path or source.startswith(path + "/") for path in only)


def source_digest(passages: Sequence[Passage]) -> str:
    """Hash one source's passages, so an edit is noticed and a changed timestamp alone is not."""
    return digest_of([[p.id, p.text, p.context, p.group] for p in passages])


def split_text(source: str, text: str, sizes: dict[str, int]) -> list[Passage]:
    """Split one file's text into parent passages, and those into smaller search passages."""
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    parents = RecursiveCharacterTextSplitter(
        chunk_size=sizes["parent_size"], chunk_overlap=sizes["parent_overlap"], separators=SEPARATORS)
    children = RecursiveCharacterTextSplitter(
        chunk_size=sizes["child_size"], chunk_overlap=sizes["child_overlap"], separators=SEPARATORS)
    passages: list[Passage] = []
    for number, parent in enumerate(parents.split_text(text if text.strip() else source)):
        key = digest_of([source, number, parent])[:32]
        for child in children.split_text(parent):
            passages.append(Passage(f"{source}#{len(passages):04d}", source, child, parent, key))
    return passages


class Preparer(ABC):
    """Reads one profile's input."""

    root: Path  # source names are relative to this folder

    @abstractmethod
    def settings(self) -> dict[str, Any]:
        """Return the settings that shape passages. Changing them needs a rebuild."""

    @abstractmethod
    def manifest(self) -> str:
        """Return a hash of what is selected. Changing it needs only a sync."""

    @abstractmethod
    def stamps(self, only: Sequence[str] = ()) -> dict[str, str]:
        """Return each selected source with a cheap value that changes when the source might have."""

    @abstractmethod
    def read(self, source: str) -> list[Passage]:
        """Return a source's passages now."""

    @abstractmethod
    def probes(self, only: Sequence[str] = ()) -> Iterator[Probe]:
        """Yield texts whose search should lead back to their source."""

    @abstractmethod
    def require_input(self) -> None:
        """Raise if the selection is empty or broken, so a mistake cannot empty an index."""


class FilePreparer(Preparer):
    """Split project files into parent passages, and those into smaller search passages."""

    def __init__(self, settings: dict[str, Any], root: Path, name: str) -> None:
        """Read the manifest. Summaries come from a paired profile, if there is one."""
        self.sizes = {key: int(settings.get(key, default)) for key, default in SIZES.items()}
        self.selection = load_manifest(root / settings["manifest"], root)
        self.root = self.selection.project_root
        self.summaries = load_summaries(root, name)

    def settings(self) -> dict[str, Any]:
        """Return the passage sizes."""
        return {"kind": "files", **self.sizes}

    def manifest(self) -> str:
        """Hash the parts of the manifest that choose files."""
        chosen = self.selection
        parts = [chosen.include_dirs, chosen.exclude_patterns, chosen.extensions or DEFAULT_EXTENSIONS]
        return digest_of(parts + [chosen.data["root"]] if "root" in chosen.data else parts)

    def _summary(self, source: str) -> str | None:
        """Return the optional summary that is embedded with a file."""
        return (self.summaries.get(source) or {}).get("summary")

    def stamps(self, only: Sequence[str] = ()) -> dict[str, str]:
        """Use size, modified time and summary, without opening files."""
        found = {}
        for source in self.selection.get_files(only):
            try:
                info = (self.root / source).stat()
            except FileNotFoundError:
                continue
            found[source] = f"{info.st_size}:{info.st_mtime_ns}:{digest_of(self._summary(source))[:8]}"
        return found

    def read(self, source: str) -> list[Passage]:
        """Split one file. A blank file is represented by its name, so it never looks unindexed."""
        return split_text(source, read_file(self.root / source, self._summary(source)), self.sizes)

    def probes(self, only: Sequence[str] = ()) -> Iterator[Probe]:
        """Yield each fact in the selected Markdown notes."""
        for source in self.stamps(only):
            if source.endswith(".md"):
                for number, fact in enumerate(markdown_facts(self.root / source)):
                    yield Probe(f"{source}#{number}", fact, source)

    def require_input(self) -> None:
        """Refuse a missing folder or an empty selection."""
        self.selection.require_input()


class RecordPreparer(Preparer):
    """Use JSONL records as they are: `id`, `text`, and optional `group`, `source` and `context`."""

    def __init__(self, settings: dict[str, Any], root: Path, name: str) -> None:
        """Read and check every record."""
        self.root = root
        self.sources: dict[str, list[Passage]] = {}
        seen = set()
        with (root / settings["path"]).open(encoding="utf-8") as stream:
            for number, line in enumerate(stream, 1):
                item = json.loads(line)
                key, text, group = item["id"], item["text"], item.get("group", "")
                source, context = item.get("source", key), item.get("context", text)
                if not all(isinstance(value, str) for value in (key, text, group, source, context)):
                    raise ValueError(f"Invalid fields at row {number}")
                if not key.strip() or not text.strip() or not source.strip() or key in seen:
                    raise ValueError(f"Empty or duplicate record at row {number}")
                seen.add(key)
                self.sources.setdefault(source, []).append(
                    Passage(key, source, text, context, digest_of([source, context if context != text else key])[:32], group))
        self.digests = {source: source_digest(passages) for source, passages in self.sources.items()}

    def settings(self) -> dict[str, Any]:
        """Records are already split, so nothing shapes them."""
        return {"kind": "records"}

    def manifest(self) -> str:
        """Records have no manifest."""
        return ""

    def stamps(self, only: Sequence[str] = ()) -> dict[str, str]:
        """Use the content itself, which is already in memory."""
        return {source: digest for source, digest in self.digests.items() if in_scope(source, only)}

    def read(self, source: str) -> list[Passage]:
        """Return a source's records."""
        return self.sources[source]

    def probes(self, only: Sequence[str] = ()) -> Iterator[Probe]:
        """Yield every record."""
        for source in self.stamps(only):
            for passage in self.sources[source]:
                yield Probe(passage.id, passage.text, source)

    def require_input(self) -> None:
        """Refuse an empty file."""
        if not self.sources:
            raise ValueError("Empty input cannot replace an index")
