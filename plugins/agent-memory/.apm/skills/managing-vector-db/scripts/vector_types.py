"""Purpose: The values that pass between preparers, embedders, stores and commands. No behaviour.

Key Input Dependencies: Python standard library.

Script/Function Index:
    Passage, Probe                        what a preparer produces
    SourceState, StoreHit, Capabilities   what a store reports
    Hit, SearchResult                     what a search returns
    SyncResult, AuditResult               what a sync and an audit return
"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Passage:
    """One piece of text to embed. `context` is what a reader is shown; passages can share it."""

    id: str
    source: str
    text: str
    context: str
    context_id: str
    group: str = ""


@dataclass(frozen=True)
class Probe:
    """Text that a search should lead back to `source`."""

    label: str
    text: str
    source: str


@dataclass(frozen=True)
class SourceState:
    """What the index holds for one source. The digest is empty if the source was only partly written."""

    digest: str
    stamp: str


@dataclass(frozen=True)
class StoreHit:
    """A match as a store sees it. Text is None when the store does not keep text."""

    id: str
    source: str
    group: str
    context_id: str
    similarity: float
    raw_score: float
    raw_metric: str
    text: str | None


@dataclass(frozen=True)
class Capabilities:
    """Facts about a store, for information. Commands never branch on them."""

    exact: bool
    atomic_write: bool
    server: bool


@dataclass(frozen=True)
class Hit:
    """One result. `similarity` is a cosine on every store: higher is better."""

    id: str
    source: str
    group: str
    similarity: float
    raw_score: float
    raw_metric: str
    text: str


@dataclass(frozen=True)
class SearchResult:
    """Hits, best first. Stale sources never appear in the hits."""

    hits: list[Hit]
    complete: bool
    stale_sources: list[str]
    missing_sources: list[str]


@dataclass
class SyncResult:
    """What a sync did, or would do. The lists hold sources."""

    profile: str
    added: list[str]
    changed: list[str]
    removed: list[str]
    failed: list[str] = field(default_factory=list)
    passages: int = 0
    rebuilt: bool = False
    applied: bool = False
    ignored: list[str] = field(default_factory=list)
    active: str | None = None
    previous: str | None = None


@dataclass(frozen=True)
class AuditResult:
    """How the index differs from its input."""

    profile: str
    sources: int
    missing: list[str]
    changed: list[str]
    removed: list[str]
    state: str
    mismatch: list[str]
