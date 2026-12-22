"""Purpose: The Chroma implementation of VectorBackend. It indexes project files chosen by a manifest.

Key Input Dependencies: a Chroma profile with a `manifest`, project_files (reading), chroma_store (storage).

Script/Function Index:
    ChromaBackend    ingest, query, audit, cleanup and probes for project files
"""
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

from langchain_core.documents import Document

from backend import IngestOptions, VectorBackend, log
from chroma_store import ChromaSettings, ChromaStore
from project_files import Manifest, load_manifest, load_summaries, markdown_facts, read_file
from vector_config import Profile

# Chroma can change the last digit of a stored number, so times are compared to the nearest millisecond.
SAME_TIME = 0.001


class ChromaBackend(VectorBackend):
    """Split project files into passages and search them in Chroma."""

    supported = frozenset({"full", "since", "file", "folder", "topic"})
    ingest_writes_by_default = True

    def __init__(self, profile: Profile) -> None:
        """Read the settings and open the store."""
        super().__init__(profile)
        if not profile.settings.get("manifest"):
            raise ValueError(f"Profile '{profile.name}' has no manifest path")
        self.settings = ChromaSettings.from_profile(profile.settings)
        self.store = ChromaStore(profile.root, self.settings)

    def _manifest(self) -> Manifest:
        """Load the manifest the profile names."""
        return load_manifest(self.profile.root / self.profile.settings["manifest"], self.profile.root)

    def _targets(self, options: IngestOptions) -> list[str]:
        """Return the files to consider."""
        manifest = self._manifest()
        if options.file:
            path = (self.profile.root / options.file).resolve()
            if not path.is_file() or not path.is_relative_to(self.profile.root):
                raise ValueError(f"File not found in the project: {options.file}")
            return [path.relative_to(self.profile.root).as_posix()]
        if options.folder:
            return manifest.get_files_in_folder(options.folder)
        if options.since:
            return manifest.get_files_modified_since(datetime.now() - timedelta(hours=options.since))
        return manifest.get_files()

    def _is_current(self, source: str, indexed: dict[str, dict[str, Any]]) -> bool:
        """Say whether the indexed copy has the file's modified time."""
        path = self.profile.root / source
        if source not in indexed or not path.exists():
            return False
        modified = path.stat().st_mtime
        return all(time is not None and abs(time - modified) < SAME_TIME for time in indexed[source]["times"])

    def ingest(self, options: IngestOptions) -> dict[str, Any]:
        """Index new files, replace changed ones and leave the rest alone."""
        self.require_supported(full=options.full, since=options.since, file=options.file, folder=options.folder,
                               download_model=options.download_model)
        if options.full and (options.since or options.file or options.folder):
            raise ValueError("--full rebuilds everything; do not combine it with --since, --file or --folder")
        if options.full:
            self._manifest().require_input()
        targets = [t.replace("\\", "/") for t in self._targets(options)]
        indexed = self.store.sources()
        changed = targets if options.full else [t for t in targets if not self._is_current(t, indexed)]
        result = {"profile": self.profile.name, "backend": self.profile.backend, "records": len(targets),
                  "changed": len(changed), "removed": 0, "failed": 0, "chunks": 0, "applied": False}
        if not options.apply or not changed:
            return result
        summaries = load_summaries(self.profile.root, self.profile.name)
        if options.full:
            return self._rebuild(changed, summaries, result)
        self._write_all(self.store, changed, indexed, summaries, result)
        result["applied"] = result["failed"] < len(changed)
        return result

    # The old index stays active and untouched until the new one is complete and checked.
    def _rebuild(self, sources: list[str], summaries: dict, result: dict[str, Any]) -> dict[str, Any]:
        """Build a new index beside the old one, check it, then switch to it."""
        new = self.store.staged()
        try:
            self._write_all(new, sources, {}, summaries, result)
            if result["failed"]:
                raise RuntimeError(f"{result['failed']} files failed")
            new.verify(result["chunks"])
            previous = new.activate()
        except BaseException:
            log("[ERROR] Rebuild stopped. The old index is still active")
            new.discard()
            raise
        self.store = new
        log(f"[OK] Active index: {new.names}. Previous index kept for rollback: {previous}")
        return {**result, "applied": True, "active": new.names, "previous": previous}

    def _write_all(self, store: ChromaStore, sources: list[str], indexed: dict, summaries: dict, result: dict[str, Any]) -> None:
        """Write files in batches."""
        size = self.settings.batch_size
        for start in range(0, len(sources), size):
            self._write(store, sources[start:start + size], indexed, summaries, result)
            log(f"   ... {min(start + size, len(sources))}/{len(sources)} files")

    # The store undoes a failed batch, so a file is never half indexed. Old passages go only after new ones are in.
    def _write(self, store: ChromaStore, sources: list[str], indexed: dict, summaries: dict, result: dict[str, Any]) -> None:
        """Write one batch of files and count the outcome."""
        documents = []
        for source in sources:
            path = self.profile.root / source
            summary = (summaries.get(source) or {}).get("summary")
            try:
                documents.append(Document(page_content=read_file(path, summary), metadata={
                    "source": source, "type": path.suffix.lstrip("."), "last_modified": path.stat().st_mtime,
                    "has_rlm_context": bool(summary)}))
            except OSError as exc:
                log(f"[ERROR] Cannot read {source}: {exc}")
                result["failed"] += 1
        if not documents:
            return
        try:
            result["chunks"] += store.add(documents)
        except Exception as exc:
            log(f"[ERROR] Batch of {len(documents)} files failed: {exc}")
            result["failed"] += len(documents)
            return
        for document in documents:
            old = indexed.get(document.metadata["source"])
            if old:
                store.delete(old)

    def query(self, text: str, limit: int, group: str | None = None, include_text: bool = False) -> list[dict[str, Any]]:
        """Return the closest passages. The score is a distance, so lower is better."""
        self.require_supported(group=group)
        hits = self.store.search(text, limit)
        return hits if include_text else [{k: v for k, v in hit.items() if k != "text"} for hit in hits]

    def _gone(self, indexed: dict[str, dict[str, Any]]) -> list[str]:
        """Return indexed files that no longer exist."""
        return sorted(s for s in indexed if not (self.profile.root / s).exists())

    def audit(self) -> dict[str, Any]:
        """Compare the manifest's files with the index. The model is not loaded."""
        files, indexed = self._manifest().get_files(), self.store.sources()
        return {"profile": self.profile.name, "backend": self.profile.backend, "records": len(files),
                "missing": [f for f in files if f not in indexed],
                "changed": sum(not self._is_current(f, indexed) for f in files), "removed": len(self._gone(indexed))}

    def cleanup(self, apply: bool = False) -> dict[str, Any]:
        """Remove passages of files that no longer exist."""
        indexed = self.store.sources()
        gone = self._gone(indexed)
        if apply:
            for source in gone:
                self.store.delete(indexed[source])
        return {"profile": self.profile.name, "backend": self.profile.backend, "removed": len(gone), "sources": gone,
                "applied": bool(apply and gone)}

    def probes(self, topic: str | None = None) -> Iterator[tuple[str, str, str]]:
        """Yield each fact in a folder of Markdown notes."""
        folder = (self.profile.root / (topic or "")).resolve()
        if not topic or not folder.is_dir() or not folder.is_relative_to(self.profile.root):
            raise ValueError("--topic must be a folder of Markdown notes inside the project")
        for note in sorted(folder.rglob("*.md")):
            source = note.relative_to(self.profile.root).as_posix()
            for number, fact in enumerate(markdown_facts(note)):
                yield f"{source}#{number}", fact, source
