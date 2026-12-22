"""Purpose: NumPy and SQLite implementations of VectorBackend over approved, pre-chunked JSONL records.

Both score every vector exactly. NumPy rewrites one archive; SQLite updates rows and scans one vector at a time.
Use only the local dependency lock.

Key Input Dependencies: NumPy, FastEmbed, sqlite3, constants and prefiltered records.

Script/Function Index:
    load_records    read and check the JSONL input
    Snapshot        store vectors in a NumPy archive
    SQLiteStore     store vectors in SQLite rows
    LocalIndex      compare, embed and search records in either store
    LocalBackend    the VectorBackend methods for both stores
"""
import hashlib
import heapq
import json
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from typing import Any, Iterator

import numpy as np

from backend import IngestOptions, VectorBackend
from constants import (
    LOCAL_BATCH, LOCAL_FORMAT, LOCAL_PROVIDER, LOCAL_SUFFIX, MODEL_OPTIONS, MODEL_PREFIXES, RELATIONAL, SNAPSHOT,
    model_cache,
)
from vector_config import Profile

Row = tuple[str, str, str, np.ndarray]


def load_records(path: Path) -> dict[str, tuple[str, str]]:
    """Require unique string IDs and nonblank text. Group is an optional filter."""
    records = {}
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            item = json.loads(line)
            key, text, group = item["id"], item["text"], item.get("group", "")
            if not all(isinstance(x, str) for x in (key, text, group)):
                raise ValueError(f"Invalid fields at row {number}")
            if not key.strip() or not text.strip() or key in records:
                raise ValueError(f"Empty or duplicate record at row {number}")
            records[key] = (text, group)
    if not records:
        raise ValueError("Empty input cannot replace an index")
    return records


class Snapshot:
    """Store normalized vectors in a private, atomically replaced archive."""

    def __init__(self, path: Path) -> None:
        """Bind this store to a single collection path."""
        self.path = path

    def rows(self, group: str | None = None) -> Iterator[Row]:
        """Reject unrelated archives before a read or replacement."""
        with np.load(self.path, allow_pickle=False) as data:
            if str(data["format"]) != LOCAL_FORMAT:
                raise ValueError("Unknown archive format")
            for key, digest, tag, vector in zip(data["ids"], data["hashes"], data["groups"],
                                                data["vectors"], strict=True):
                if group is None or group == tag:
                    yield str(key), str(digest), str(tag), vector

    def sync(self, rows: Iterator[Row], removed: set[str]) -> None:
        """Consume the complete replacement before switching readers."""
        ids, hashes, groups, vectors = zip(*rows)
        with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as tmp:
            try:
                np.savez(tmp, format=LOCAL_FORMAT, ids=ids, hashes=hashes,
                         groups=groups, vectors=np.stack(vectors))
                tmp.close()
                os.replace(tmp.name, self.path)
            finally:
                Path(tmp.name).unlink(missing_ok=True)


class SQLiteStore:
    """Transactional row updates and exact scoring after optional group filtering."""

    def __init__(self, path: Path) -> None:
        """Bind this store to a single collection path."""
        self.path = path

    def rows(self, group: str | None = None) -> Iterator[Row]:
        """Use a read-only connection even for an audit."""
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
            query = "SELECT id, digest, tag, vector FROM local_vectors"
            cursor = db.execute(query) if group is None else db.execute(query + " WHERE tag = ?", (group,))
            for key, digest, tag, blob in cursor:
                yield key, digest, tag, np.frombuffer(blob, dtype="<f4")

    def sync(self, rows: Iterator[Row], removed: set[str]) -> None:
        """Apply changes in one transaction, rolling back on embedding failure."""
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS local_vectors "
                       "(id TEXT PRIMARY KEY, digest TEXT, tag TEXT, vector BLOB)")
            db.executemany("DELETE FROM local_vectors WHERE id = ?", ((key,) for key in removed))
            db.executemany("INSERT OR REPLACE INTO local_vectors VALUES (?, ?, ?, ?)",
                           ((key, digest, tag, vec.astype("<f4").tobytes())
                            for key, digest, tag, vec in rows))


class LocalIndex:
    """Bind a text model and approved records to either storage implementation."""

    def __init__(self, store: Snapshot | SQLiteStore, source: Path, model: str, revision: str) -> None:
        """Compare the current approved inputs to the selected index."""
        self.store = store
        self.records = load_records(source)
        self.model = model
        self.dim = dict(MODEL_OPTIONS.values())[model]
        self.hashes = {
            key: hashlib.sha256(json.dumps([LOCAL_FORMAT, model, revision, key, value]).encode()).hexdigest()
            for key, value in self.records.items()
        }
        self.current = {}
        if store.path.exists():
            for key, digest, tag, vec in store.rows():
                if key in self.current or vec.shape != (self.dim,) or not np.isfinite(vec).all():
                    raise ValueError("Invalid index. Choose a new output path.")
                if self.hashes.get(key) == digest and self.records[key][1] != tag:
                    raise ValueError("Index group differs from the approved record")
                self.current[key] = digest
        self.removed = self.current.keys() - self.records.keys()
        self.changed = {k for k, v in self.hashes.items() if self.current.get(k) != v}

    def encode(self, texts: list[str], query: bool = False, download: bool = False) -> np.ndarray:
        """Load FastEmbed lazily, apply model task prefixes and normalize vectors."""
        if not hasattr(self, "_encoder"):
            from fastembed import TextEmbedding
            self._encoder = TextEmbedding(self.model, cache_dir=str(model_cache()),
                                          local_files_only=not download)
        prefix = MODEL_PREFIXES[self.model][0 if query else 1]
        method = self._encoder.query_embed if query else self._encoder.embed
        result = np.asarray(list(method([prefix + text for text in texts])), dtype=np.float32)
        norms = np.linalg.norm(result, axis=1, keepdims=True)
        if result.shape != (len(texts), self.dim) or not np.isfinite(norms).all() or (norms == 0).any():
            raise ValueError("Invalid embedding batch")
        return result / norms

    def updates(self, download: bool) -> Iterator[Row]:
        """Reuse unchanged snapshot rows. SQLite retains them in place."""
        if isinstance(self.store, Snapshot) and self.store.path.exists():
            for row in self.store.rows():
                if row[0] not in self.changed and row[0] not in self.removed:
                    yield row
        keys = sorted(self.changed)
        for offset in range(0, len(keys), LOCAL_BATCH):
            batch = keys[offset:offset + LOCAL_BATCH]
            vectors = self.encode([self.records[k][0] for k in batch], download=download)
            for key, vector in zip(batch, vectors, strict=True):
                yield key, self.hashes[key], self.records[key][1], vector

    def search(self, text: str, limit: int, group: str | None) -> list:
        """Reject stale records before scoring and break score ties by stable ID."""
        if self.changed or self.removed:
            raise ValueError("Missing or stale index. Audit and ingest before searching.")
        query = self.encode([text], query=True)[0]
        ranked = heapq.nsmallest(limit, ((-float(vec @ query), key)
                                         for key, _, _, vec in self.store.rows(group)))
        return [dict(id=key, score=-score) for score, key in ranked]


class LocalBackend(VectorBackend):
    """Index one JSONL file of prepared records in the store the profile names."""

    supported = frozenset({"download_model", "group"})

    def __init__(self, profile: Profile) -> None:
        """Check paths and ownership, then compare the records with the index."""
        super().__init__(profile)
        settings, root = profile.settings, profile.root
        if settings["provider"] != LOCAL_PROVIDER:
            raise ValueError("Unsupported local embedding provider")
        self.source = (root / settings["records"]).resolve()
        self.target = (root / settings["index"]).resolve()
        if not all(p.is_relative_to(root) for p in (self.source, self.target)) or self.source == self.target:
            raise ValueError("Choose distinct input and index paths inside the consumer root")
        if self.target.suffix != LOCAL_SUFFIX[profile.backend] or not settings["revision"].strip():
            raise ValueError("Check index extension and embedding revision")
        if any(other.get("index") and (root / other["index"]).resolve() == self.target
               for other in profile.siblings.values()):
            raise ValueError("Index destination is shared by multiple profiles")
        store = {SNAPSHOT: Snapshot, RELATIONAL: SQLiteStore}[profile.backend](self.target)
        self.index = LocalIndex(store, self.source, settings["embedding_model"], settings["revision"])

    def _summary(self) -> dict[str, Any]:
        """Describe the profile and what differs from its input."""
        return {"profile": self.profile.name, "backend": self.profile.backend, "source": str(self.source),
                "index": str(self.target), "records": len(self.index.records), "changed": len(self.index.changed),
                "removed": len(self.index.removed)}

    def _sync(self, download: bool = False) -> None:
        """Write additions, changes and removals together."""
        self.target.parent.mkdir(parents=True, exist_ok=True)
        self.index.store.sync(self.index.updates(download), self.index.removed)

    def ingest(self, options: IngestOptions) -> dict[str, Any]:
        """Make the index match the records file, including removals."""
        self.require_supported(full=options.full, since=options.since, file=options.file, folder=options.folder)
        pending = bool(self.index.changed or self.index.removed)
        if options.apply and pending:
            self._sync(options.download_model)
        return {**self._summary(), "failed": 0, "applied": options.apply and pending}

    def query(self, text: str, limit: int, group: str | None = None, include_text: bool = False) -> list[dict[str, Any]]:
        """Return the closest records. The score is a cosine, so higher is better."""
        hits = []
        for hit in self.index.search(text, limit, group):
            hits.append({**hit, "source": hit["id"], "metric": "cosine"})
            if include_text:
                hits[-1]["text"], hits[-1]["group"] = self.index.records[hit["id"]]
        return hits

    def audit(self) -> dict[str, Any]:
        """Compare record hashes with the index. The model is not loaded."""
        return {**self._summary(), "missing": sorted(self.index.records.keys() - self.index.current.keys())}

    def cleanup(self, apply: bool = False) -> dict[str, Any]:
        """Remove index entries whose record is gone."""
        if apply and self.index.changed:
            raise ValueError("Ingest pending changes before cleanup")
        gone = sorted(self.index.removed)
        if apply and gone:
            self._sync()
        return {**self._summary(), "sources": gone, "applied": bool(apply and gone)}

    def probes(self, topic: str | None = None) -> Iterator[tuple[str, str, str]]:
        """Yield every record; searching its text should find its own ID."""
        self.require_supported(topic=topic)
        for key, (text, _group) in self.index.records.items():
            yield key, text, key
