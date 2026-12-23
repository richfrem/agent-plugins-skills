"""Purpose: The rules every index follows, whatever its input, model or store.

A sync makes the index match its input. A search never returns a source that has changed, gone or been excluded since
it was indexed, and says so. An index built with other settings is never searched. A rebuild switches over last.

Key Input Dependencies: one preparer, one embedder and one store, chosen by backend.py.

Script/Function Index:
    Difference     what a sync would do
    VectorIndex    status, files, audit, sync, search, probes and rollback
"""
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Any

import numpy as np

from console import log
from embedders import Embedder
from preparers import Preparer, in_scope, source_digest
from stores import VectorStore
from vector_config import Profile
from vector_types import AuditResult, Hit, Passage, Probe, SearchResult, SourceState, StoreHit, SyncResult

SCHEMA = 1
SOURCES_PER_WRITE = 100
SAME_VECTOR = 0.999
READY, NOT_BUILT, OUT_OF_DATE = "ready", "not built", "out of date"
MISMATCH, MISSING_MODEL = "fingerprint mismatch", "missing model"


class Incomplete(RuntimeError):
    """A strict search was refused because the index does not match its input."""


@dataclass(frozen=True)
class Difference:
    """How the input differs from the index. `touched` sources have a new stamp but the same content."""

    stamps: dict[str, str]
    added: list[str]
    changed: list[str]
    removed: list[str]
    touched: list[str]

    @property
    def stale(self) -> list[str]:
        """Return indexed sources that must not be shown."""
        return sorted([*self.changed, *self.removed])


class VectorIndex:
    """One profile's index."""

    def __init__(self, profile: Profile, preparer: Preparer, embedder: Embedder, store: VectorStore) -> None:
        """Join the three parts."""
        self.profile = profile
        self.preparer = preparer
        self.embedder = embedder
        self.store = store

    def fingerprint(self) -> dict[str, Any]:
        """Return what the profile asks for. An index with any other value needs a rebuild."""
        return {"schema": SCHEMA, "preparer": self.preparer.settings(), "embedder": self.embedder.fingerprint(),
                "store": self.store.fingerprint()}

    def _description(self) -> dict[str, Any]:
        """Return what is written into the index."""
        return {"fingerprint": self.fingerprint(), "manifest": self.preparer.manifest(),
                "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}

    def mismatch(self) -> list[str]:
        """Return the settings that differ from the ones that built the index."""
        if self.store.version is None:
            return []
        built, wanted = self.store.meta().get("fingerprint", {}), self.fingerprint()
        if built.get("schema") != SCHEMA:
            return ["schema"]
        return [f"{part}.{key}" for part in ("preparer", "embedder", "store")
                for key in sorted({*built[part], *wanted[part]}) if built[part].get(key) != wanted[part].get(key)]

    def compare(self, only: Sequence[str] = ()) -> Difference:
        """Compare the input with the index. Only sources with a new stamp are read."""
        stamps = self.preparer.stamps(only)
        indexed = self.store.state() if self.store.version else {}
        changed, touched = [], []
        for source, stamp in stamps.items():
            held = indexed.get(source)
            if held is None or (held.digest and held.stamp == stamp):
                continue
            try:
                same = bool(held.digest) and held.digest == source_digest(self.preparer.read(source))
            except OSError:
                same = False
            (touched if same else changed).append(source)
        return Difference(stamps, sorted(set(stamps) - set(indexed)), sorted(changed),
                          sorted(s for s in indexed if s not in stamps and in_scope(s, only)), sorted(touched))

    def _state(self, difference: Difference, mismatch: list[str]) -> str:
        """Name the most important thing to put right."""
        if mismatch:
            return MISMATCH
        if not self.embedder.available():
            return MISSING_MODEL
        if self.store.version is None:
            return NOT_BUILT
        if difference.added or difference.stale or self.store.meta()["manifest"] != self.preparer.manifest():
            return OUT_OF_DATE
        return READY

    def audit(self) -> AuditResult:
        """Report differences without loading the model or changing anything."""
        difference, mismatch = self.compare(), self.mismatch()
        return AuditResult(self.profile.name, len(difference.stamps), difference.added, difference.changed,
                           difference.removed, self._state(difference, mismatch), mismatch)

    def files(self) -> dict[str, dict[str, str | None]]:
        """Return each file's state and when it was loaded. A file loaded before dates were kept has none."""
        difference = self.compare()
        loaded = self.store.meta().get("loaded_on", {}) if self.store.version else {}
        state = dict.fromkeys(difference.stamps, "current")
        for name, paths in (("missing", difference.added), ("changed", difference.changed), ("removed", difference.removed)):
            state |= dict.fromkeys(paths, name)
        return {path: {"state": state[path], "loaded_on": loaded.get(path)} for path in sorted(state)}

    def status(self) -> dict[str, Any]:
        """Describe the index and its state."""
        settings, audit = self.profile.settings, self.audit()
        pointer = self.store.pointer()
        return {"state": audit.state, "mismatch": audit.mismatch, "sources": audit.sources,
                "missing": len(audit.missing), "changed": len(audit.changed), "removed": len(audit.removed),
                "input": settings["source"], "model": self.embedder.fingerprint(), "store": settings["store"],
                "location": str(self.store.location), "active": self.store.label(pointer.get("active")),
                "previous": self.store.label(pointer.get("previous")),
                "built_at": self.store.meta()["built_at"] if self.store.version else None}

    def _scope(self, only: Sequence[str]) -> list[str]:
        """Make the paths relative to the project, and refuse any outside it."""
        root, paths = self.preparer.root, []
        for path in only:
            full = (root / path).resolve()
            if not full.is_relative_to(root):
                raise ValueError(f"--only must stay inside the project: {path}")
            paths.append(PurePosixPath(full.relative_to(root)).as_posix())
        return paths

    def sync(self, apply: bool = False, only: Sequence[str] = (), rebuild: bool = False, removals_only: bool = False,
             download_model: bool = False) -> SyncResult:
        """Make the index match its input, or show what that would do."""
        only = self._scope(only)
        if rebuild and only:
            raise ValueError("--rebuild covers the whole index; do not combine it with --only")
        self.preparer.require_input()
        mismatch = self.mismatch()
        if mismatch and not rebuild and not removals_only:
            raise ValueError(f"The index was built with other settings ({', '.join(mismatch)}). Use --rebuild")
        difference = self.compare(only)
        if only and not difference.stamps and not difference.removed:
            raise ValueError(f"Nothing in the input or the index is under {', '.join(only)}")
        result = SyncResult(self.profile.name, difference.added, difference.changed, difference.removed, rebuilt=rebuild)
        if removals_only:
            result.added, result.changed = [], []
        if download_model and (removals_only or self.embedder.available()):
            result.ignored.append("--download-model: " + ("removals need no model" if removals_only else "already local"))
        if apply:
            self._apply(result, difference, only, removals_only, download_model)
        return result

    def _apply(self, result: SyncResult, difference: Difference, only: Sequence[str], removals_only: bool,
               download_model: bool) -> None:
        """Carry out a sync."""
        if removals_only:
            if result.removed:
                self.store.write([], np.empty((0, 0)), {}, result.removed, self.store.meta())
                result.applied = True
            return
        if result.rebuilt or difference.added or difference.changed:
            self.embedder.load(download_model)
        if result.rebuilt:
            self._rebuild(result, difference.stamps)
            return
        if self.store.version is None:
            first = self.store.staged()
            first.create({**self._description(), "manifest": None})
            first.activate()
            self.store = first
        self._write(self.store, difference, result, whole=not only)
        result.active = self.store.label(self.store.version)

    def _write(self, store: VectorStore, difference: Difference, result: SyncResult, whole: bool) -> None:
        """Write new and changed sources, in one step where the store allows it. The last step also removes."""
        targets = [*difference.added, *difference.changed]
        size = max(len(targets), 1) if store.capabilities.atomic_write else SOURCES_PER_WRITE
        batches = [targets[start:start + size] for start in range(0, len(targets), size)] or [[]]
        held = store.state() if difference.touched else {}
        old = store.meta()
        loaded = dict(old.get("loaded_on", {}))
        for number, batch in enumerate(batches, 1):
            last = number == len(batches)
            passages, states = self._read(batch, difference.stamps, result)
            if last:
                states |= {s: SourceState(held[s].digest, difference.stamps[s]) for s in difference.touched}
            finished = last and whole and not result.failed
            if not states and not (last and difference.removed) and not (finished and old["manifest"] != self.preparer.manifest()):
                continue
            meta = self._description() if finished else {**old, "built_at": self._description()["built_at"]}
            loaded |= {s: meta["built_at"] for s in batch if s in states}
            for gone in difference.removed if last else ():
                loaded.pop(gone, None)
            meta = {**meta, "loaded_on": loaded}
            try:
                vectors = self.embedder.documents([p.text for p in passages]) if passages else np.empty((0, 0))
                store.write(passages, vectors, states, difference.removed if last else (), meta)
            except Exception as exc:
                log(f"[ERROR] {len(batch)} sources failed: {exc}")
                result.failed += [s for s in batch if s not in result.failed]
                continue
            result.passages += len(passages)
            result.applied = True
            log(f"   ... {min(number * size, len(targets))}/{len(targets)} sources")

    def _read(self, sources: Sequence[str], stamps: dict[str, str], result: SyncResult) -> tuple[list[Passage], dict[str, SourceState]]:
        """Read sources. One that cannot be read is reported and keeps what is indexed."""
        passages, states = [], {}
        for source in sources:
            try:
                found = self.preparer.read(source)
            except OSError as exc:
                log(f"[ERROR] Cannot read {source}: {exc}")
                result.failed.append(source)
                continue
            passages += found
            states[source] = SourceState(source_digest(found), stamps[source])
        return passages, states

    def _rebuild(self, result: SyncResult, stamps: dict[str, str]) -> None:
        """Build a new version, check it, and only then make it active."""
        new = self.store.staged()
        everything = Difference(stamps, sorted(stamps), [], [], [])
        try:
            new.create(self._description())
            self._write(new, everything, result, whole=True)
            if result.failed:
                raise RuntimeError(f"{len(result.failed)} sources failed")
            self._verify(new, stamps, result.passages)
            previous = new.activate()
        except BaseException:
            result.applied = False
            log("[ERROR] Rebuild stopped. The old index is unchanged and still active")
            new.discard()
            raise
        self.store = new
        result.active, result.previous = new.label(new.version), new.label(previous)
        log(f"[OK] Active index: {result.active}. Previous index, kept for rollback: {result.previous or 'none'}")

    def _verify(self, store: VectorStore, stamps: dict[str, str], passages: int) -> None:
        """Refuse a new version that is incomplete or cannot find one of its own passages."""
        state = store.state()
        if store.count() != passages or not passages or set(state) != set(stamps) or not all(s.digest for s in state.values()):
            raise RuntimeError(f"The new index is incomplete: {store.count()} of {passages} passages")
        sample = self.preparer.read(next(iter(stamps)))[0]
        hits = store.search(self.embedder.documents([sample.text])[0], 1, None, ())
        if not hits or hits[0].similarity < SAME_VECTOR:
            raise RuntimeError("The new index cannot find one of its own passages")

    def search(self, text: str, limit: int, group: str | None = None, strict: bool = False) -> SearchResult:
        """Return the best distinct passages that still match the input."""
        difference = self.compare()
        stale, unusable = difference.stale, bool(self.mismatch())
        if unusable:
            stale = sorted(self.store.state())
        complete = not (unusable or stale or difference.added)
        if strict and not complete:
            raise Incomplete(f"The index does not match its input: {len(stale)} stale, {len(difference.added)} missing"
                             + (", and it was built with other settings" if unusable else ""))
        hits = [] if unusable or self.store.version is None else self._best(text, limit, group, stale)
        return SearchResult(hits, complete, stale, difference.added)

    def _best(self, text: str, limit: int, group: str | None, stale: list[str]) -> list[Hit]:
        """Fetch more until there are enough distinct passages or no more to fetch."""
        vector, total, size = self.embedder.query(text), self.store.count(), limit
        while total:
            size = min(size, total)
            found = self.store.search(vector, size, group, stale)
            distinct: dict[str, StoreHit] = {}
            for hit in found:
                distinct.setdefault(hit.context_id, hit)
            if len(distinct) >= limit or len(found) < size or size == total:
                return [self._hit(hit) for hit in list(distinct.values())[:limit]]
            size *= 4
        return []

    def _hit(self, hit: StoreHit) -> Hit:
        """Add the text, from the input if the store does not keep it. Stale sources never get here."""
        text = hit.text
        if text is None:
            text = next((p.context for p in self.preparer.read(hit.source) if p.id == hit.id), "")
        return Hit(hit.id, hit.source, hit.group, hit.similarity, hit.raw_score, hit.raw_metric, text)

    def probes(self, only: Sequence[str] = ()) -> Iterator[Probe]:
        """Yield texts whose search should lead back to their source."""
        return self.preparer.probes(self._scope(only))

    def rollback(self, apply: bool = False) -> dict[str, Any]:
        """Return to the previous version, or show which one that is."""
        pointer = self.store.pointer()
        if apply:
            self.store.rollback()
        elif not pointer.get("previous"):
            raise ValueError("There is no previous index to return to")
        return {"profile": self.profile.name, "from": self.store.label(pointer["active"]),
                "to": self.store.label(pointer["previous"]), "applied": apply}
