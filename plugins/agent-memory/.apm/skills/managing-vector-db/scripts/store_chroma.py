"""Purpose: Keep vectors in a Chroma collection and the passages shown to readers in a folder beside it.

Chroma receives finished vectors and never runs a model. One write is not atomic, so new entries are added under new
keys before old ones go. A source that was only partly written is reported without a digest, and the next sync repairs it.

Key Input Dependencies: chromadb and NumPy.

Script/Function Index:
    ChromaStore    an in-process database, or a server on this machine
"""
import json
import shutil
from collections import Counter
from collections.abc import Collection, Sequence
from pathlib import Path
from typing import Any

import chromadb
import numpy as np
from chromadb.config import Settings

from console import log
from constants import COLLECTION
from stores import MARKER_SUFFIX, VectorStore
from vector_types import Capabilities, Passage, SourceState, StoreHit

WRITE_BATCH = 5000
READ_BATCH = 5000
DEFAULT_PORT = 8110


class ChromaStore(VectorStore):
    """One collection and one folder per version."""

    kind = COLLECTION

    def __init__(self, settings: dict[str, Any], root: Path) -> None:
        """Connect on first use, so listing profiles never creates a database."""
        self.name = settings["collection"]
        super().__init__(settings, root)
        self.host = settings.get("host") or ""
        self.capabilities = Capabilities(exact=False, atomic_write=False, server=bool(self.host))
        self._connection: list[Any] = []

    def marker(self) -> Path:
        """Keep the marker inside the database folder, one per collection."""
        return self.location / f"{self.name}{MARKER_SUFFIX}"

    def path_of(self, version: str) -> str:
        """Return the collection name, which is also the folder name."""
        return f"{self.name}-{version}"

    @property
    def folder(self) -> Path:
        """Return the folder of passages shown to readers."""
        return self.location / self.path_of(self.version)

    @property
    def client(self) -> Any:
        """Return the connection. An unreachable server is never replaced by a local database."""
        if not self._connection:
            self._connection.append(self._connect())
        return self._connection[0]

    def _connect(self) -> Any:
        """Open the server or the in-process database."""
        if not self.host:
            self.location.mkdir(parents=True, exist_ok=True)
            return chromadb.PersistentClient(path=str(self.location), settings=Settings(anonymized_telemetry=False))
        port = int(self.settings.get("port") or DEFAULT_PORT)
        try:
            client = chromadb.HttpClient(host=self.host, port=port, settings=Settings(anonymized_telemetry=False))
            client.heartbeat()
        except Exception as exc:
            raise RuntimeError(f"Chroma server {self.host}:{port} is not reachable ({exc}). Start it, or set store.host "
                               "to an empty string to work in process") from exc
        return client

    @property
    def collection(self) -> Any:
        """Return this version's collection."""
        return self.client.get_collection(self.path_of(self.version), embedding_function=None)

    def delete_version(self) -> None:
        """Delete the collection and its folder."""
        name = self.path_of(self.version)
        if name in {item.name for item in self.client.list_collections()}:
            self.client.delete_collection(name)
        shutil.rmtree(self.folder, ignore_errors=True)

    def create(self, meta: dict[str, Any]) -> None:
        """Create an empty collection that ranks by cosine distance."""
        self.client.create_collection(self.path_of(self.version), embedding_function=None,
                                      configuration={"hnsw": {"space": "cosine"}}, metadata={"index": json.dumps(meta)})
        self.folder.mkdir(parents=True)

    def meta(self) -> dict[str, Any]:
        """Return the description."""
        return json.loads(self.collection.metadata["index"])

    def _entries(self, sources: Collection[str] | None = None) -> dict[str, list[tuple[str, dict[str, Any]]]]:
        """Return the keys and details of every passage, or of some sources' passages, by source."""
        collection, found = self.collection, {}
        where = None if sources is None else {"source": {"$in": sorted(sources)}}
        for start in range(0, collection.count() if sources is None or sources else 0, READ_BATCH):
            page = collection.get(include=["metadatas"], limit=READ_BATCH, offset=start, where=where)
            if not page["ids"]:
                break
            for key, details in zip(page["ids"], page["metadatas"], strict=True):
                found.setdefault(details["source"], []).append((key, details))
        return found

    def state(self) -> dict[str, SourceState]:
        """Return each source's digest and stamp. The digest is empty if any passage is missing or left over."""
        result = {}
        for source, entries in self._entries().items():
            details = entries[0][1]
            whole = all(d["digest"] == details["digest"] and d["count"] == len(entries) for _, d in entries)
            result[source] = SourceState(details["digest"] if whole else "", details["stamp"])
        return result

    def count(self) -> int:
        """Return the number of passages."""
        return self.collection.count()

    def write(self, passages: Sequence[Passage], vectors: np.ndarray, states: dict[str, SourceState],
              remove: Collection[str], meta: dict[str, Any]) -> None:
        """Add new entries, then delete the ones they replace. A failed addition is undone."""
        collection, entries = self.collection, self._entries(set(states) | set(remove))
        written = {p.source for p in passages}
        counts = Counter(p.source for p in passages)
        old = {key: details["context"] for s in written | set(remove) for key, details in entries.get(s, [])}
        new = {f"{p.id}@{states[p.source].digest[:12]}": p.context_id for p in passages}
        keys = list(new)
        try:
            self._write_contexts(passages)
            for start in range(0, len(passages), WRITE_BATCH):
                part = passages[start:start + WRITE_BATCH]
                collection.upsert(
                    ids=keys[start:start + WRITE_BATCH], embeddings=vectors[start:start + WRITE_BATCH],
                    documents=[p.text for p in part] if self.keep_text else None,
                    metadatas=[{"id": p.id, "source": p.source, "group": p.group, "context": p.context_id,
                                "digest": states[p.source].digest, "stamp": states[p.source].stamp,
                                "count": counts[p.source]} for p in part])
        except Exception:
            self._delete(new, old)
            raise
        self._delete(old, new)
        for source in set(states) - written:
            pairs = entries.get(source, [])
            collection.update(ids=[key for key, _ in pairs],
                              metadatas=[{**details, "stamp": states[source].stamp} for _, details in pairs])
        collection.modify(metadata={"index": json.dumps(meta)})

    def _write_contexts(self, passages: Sequence[Passage]) -> None:
        """Save the text shown to readers, once per context."""
        if self.keep_text:
            for key, text in {p.context_id: p.context for p in passages}.items():
                (self.folder / key).write_text(text, encoding="utf-8")

    def _delete(self, entries: dict[str, str], keep: dict[str, str]) -> None:
        """Delete entries, given as key and context, and their text, except whatever `keep` still uses."""
        keys = sorted(set(entries) - set(keep))
        for start in range(0, len(keys), WRITE_BATCH):
            self.collection.delete(ids=keys[start:start + WRITE_BATCH])
        for context in set(entries.values()) - set(keep.values()):
            (self.folder / context).unlink(missing_ok=True)

    def search(self, vector: np.ndarray, limit: int, group: str | None, exclude: Collection[str]) -> list[StoreHit]:
        """Return the nearest passages. The search is approximate."""
        rules = ([{"group": group}] if group is not None else []) + ([{"source": {"$nin": sorted(exclude)}}] if exclude else [])
        found = self.collection.query(
            query_embeddings=[vector.tolist()], n_results=limit, include=["metadatas", "distances"],
            where=None if not rules else rules[0] if len(rules) == 1 else {"$and": rules})
        hits = []
        for details, distance in zip(found["metadatas"][0], found["distances"][0], strict=True):
            hits.append(StoreHit(details["id"], details["source"], details["group"], details["context"],
                                 1 - float(distance), float(distance), "cosine-distance", self._context(details["context"])))
        return sorted(hits, key=lambda hit: (-hit.similarity, hit.id))

    def _context(self, key: str) -> str | None:
        """Return saved text."""
        if not self.keep_text:
            return None
        try:
            return (self.folder / key).read_text(encoding="utf-8")
        except FileNotFoundError:
            log(f"[WARN] Passage text {key} is missing. Rebuild the index")
            return None
