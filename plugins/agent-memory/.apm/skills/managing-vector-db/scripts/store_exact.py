"""Purpose: Stores that compare a query with every vector: one NumPy archive, or rows in SQLite.

Key Input Dependencies: NumPy and Python's sqlite3.

Script/Function Index:
    ExactStore     versioned files and exact ranking
    NpzStore       one archive, replaced as a whole
    SQLiteStore    rows, changed in one transaction
"""
import heapq
import json
import os
import sqlite3
import tempfile
from abc import abstractmethod
from collections.abc import Collection, Iterator, Sequence
from contextlib import closing
from pathlib import Path
from typing import Any

import numpy as np

from constants import RELATIONAL, SNAPSHOT, STORE_SUFFIX
from stores import VectorStore
from vector_types import Capabilities, Passage, SourceState, StoreHit

# id, source, group, context_id, text
Row = tuple[str, str, str, str, str | None]


class ExactStore(VectorStore):
    """Shared by the two file formats."""

    capabilities = Capabilities(exact=True, atomic_write=True, server=False)

    def __init__(self, settings: dict[str, Any], root: Path) -> None:
        """Check the file type."""
        super().__init__(settings, root)
        if self.location.suffix != STORE_SUFFIX[self.kind]:
            raise ValueError(f"store.path must end in {STORE_SUFFIX[self.kind]}")

    def path_of(self, version: str) -> Path:
        """Put the version before the suffix, so a file with the plain name is never touched."""
        return self.location.with_name(f"{self.location.stem}.{version}{self.location.suffix}")

    @property
    def file(self) -> Path:
        """Return this version's file."""
        return self.path_of(self.version)

    def delete_version(self) -> None:
        """Delete this version's file."""
        self.file.unlink(missing_ok=True)

    @abstractmethod
    def rows(self) -> Iterator[tuple[Row, np.ndarray]]:
        """Yield every row with its vector."""

    def search(self, vector: np.ndarray, limit: int, group: str | None, exclude: Collection[str]) -> list[StoreHit]:
        """Score every vector. Equal scores are ordered by ID."""
        skip = set(exclude)
        best = heapq.nsmallest(limit, (
            (-float(stored @ vector), row) for row, stored in self.rows()
            if row[1] not in skip and (group is None or row[2] == group)), key=lambda item: (item[0], item[1][0]))
        return [StoreHit(row[0], row[1], row[2], row[3], -score, -score, "cosine", row[4]) for score, row in best]


class NpzStore(ExactStore):
    """Vectors and a JSON table in one private archive."""

    kind = SNAPSHOT

    def _load(self) -> tuple[dict[str, Any], np.ndarray]:
        """Read the table and vectors."""
        with np.load(self.file, allow_pickle=False) as data:
            return json.loads(data["table"].tobytes()), data["vectors"]

    def _save(self, table: dict[str, Any], vectors: np.ndarray) -> None:
        """Write a new archive, then replace the old one."""
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.file.parent, delete=False) as tmp:
            try:
                np.savez(tmp, table=np.frombuffer(json.dumps(table).encode("utf-8"), dtype=np.uint8), vectors=vectors)
                tmp.close()
                os.replace(tmp.name, self.file)
            finally:
                Path(tmp.name).unlink(missing_ok=True)

    def create(self, meta: dict[str, Any]) -> None:
        """Write an archive without passages."""
        self._save({"meta": meta, "states": {}, "rows": [], "contexts": {}}, np.empty((0, 0), dtype=np.float32))

    def meta(self) -> dict[str, Any]:
        """Return the description."""
        return self._load()[0]["meta"]

    def state(self) -> dict[str, SourceState]:
        """Return each source's digest and stamp."""
        return {source: SourceState(*state) for source, state in self._load()[0]["states"].items()}

    def count(self) -> int:
        """Return the number of passages."""
        return len(self._load()[0]["rows"])

    def rows(self) -> Iterator[tuple[Row, np.ndarray]]:
        """Yield every row with its vector."""
        table, vectors = self._load()
        for row, vector in zip(table["rows"], vectors, strict=True):
            yield (*row, table["contexts"].get(row[3])), vector

    def write(self, passages: Sequence[Passage], vectors: np.ndarray, states: dict[str, SourceState],
              remove: Collection[str], meta: dict[str, Any]) -> None:
        """Rewrite the archive with the changes."""
        table, old = self._load()
        gone = {p.source for p in passages} | set(remove)
        kept = [number for number, row in enumerate(table["rows"]) if row[1] not in gone]
        rows = [table["rows"][number] for number in kept] + [[p.id, p.source, p.group, p.context_id] for p in passages]
        parts = [part for part in (old[kept] if kept else None, vectors if len(passages) else None) if part is not None]
        contexts = {**table["contexts"], **({p.context_id: p.context for p in passages} if self.keep_text else {})}
        used = {row[3] for row in rows}
        kept_states = {source: state for source, state in table["states"].items() if source not in set(remove)}
        self._save({"meta": meta, "rows": rows, "contexts": {key: text for key, text in contexts.items() if key in used},
                    "states": {**kept_states, **{s: [state.digest, state.stamp] for s, state in states.items()}}},
                   np.concatenate(parts) if parts else np.empty((0, 0), dtype=np.float32))


class SQLiteStore(ExactStore):
    """Rows changed in place, in one transaction."""

    kind = RELATIONAL

    def _read(self, sql: str) -> list[tuple]:
        """Run a query on a read-only connection."""
        with closing(sqlite3.connect(self.file.as_uri() + "?mode=ro", uri=True)) as db:
            return db.execute(sql).fetchall()

    def create(self, meta: dict[str, Any]) -> None:
        """Create the tables in a private file."""
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.touch(mode=0o600)
        with closing(sqlite3.connect(self.file)) as db, db:
            db.execute("CREATE TABLE meta (value TEXT)")
            db.execute("CREATE TABLE sources (source TEXT PRIMARY KEY, digest TEXT, stamp TEXT)")
            db.execute("CREATE TABLE contexts (id TEXT PRIMARY KEY, source TEXT, text TEXT)")
            db.execute("CREATE TABLE passages (id TEXT PRIMARY KEY, source TEXT, tag TEXT, context TEXT, vector BLOB)")
            db.execute("CREATE INDEX by_source ON passages (source)")
            db.execute("INSERT INTO meta VALUES (?)", (json.dumps(meta),))

    def meta(self) -> dict[str, Any]:
        """Return the description."""
        return json.loads(self._read("SELECT value FROM meta")[0][0])

    def state(self) -> dict[str, SourceState]:
        """Return each source's digest and stamp."""
        return {source: SourceState(digest, stamp) for source, digest, stamp in self._read("SELECT * FROM sources")}

    def count(self) -> int:
        """Return the number of passages."""
        return self._read("SELECT count(*) FROM passages")[0][0]

    def rows(self) -> Iterator[tuple[Row, np.ndarray]]:
        """Yield rows one at a time, so the whole index is never in memory."""
        with closing(sqlite3.connect(self.file.as_uri() + "?mode=ro", uri=True)) as db:
            for *row, blob in db.execute("SELECT p.id, p.source, p.tag, p.context, c.text, p.vector "
                                         "FROM passages p LEFT JOIN contexts c ON c.id = p.context"):
                yield tuple(row), np.frombuffer(blob, dtype="<f4")

    def write(self, passages: Sequence[Passage], vectors: np.ndarray, states: dict[str, SourceState],
              remove: Collection[str], meta: dict[str, Any]) -> None:
        """Apply every change, or none."""
        gone = [(source,) for source in {p.source for p in passages} | set(remove)]
        with closing(sqlite3.connect(self.file)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for table in ("passages", "contexts"):
                db.executemany(f"DELETE FROM {table} WHERE source = ?", gone)
            db.executemany("DELETE FROM sources WHERE source = ?", [(source,) for source in remove])
            db.executemany("INSERT INTO passages VALUES (?, ?, ?, ?, ?)", (
                (p.id, p.source, p.group, p.context_id, vector.astype("<f4").tobytes())
                for p, vector in zip(passages, vectors, strict=True)))
            if self.keep_text:
                db.executemany("INSERT OR IGNORE INTO contexts VALUES (?, ?, ?)",
                               ((p.context_id, p.source, p.context) for p in passages))
            db.executemany("INSERT OR REPLACE INTO sources VALUES (?, ?, ?)",
                           ((source, state.digest, state.stamp) for source, state in states.items()))
            db.execute("UPDATE meta SET value = ?", (json.dumps(meta),))
