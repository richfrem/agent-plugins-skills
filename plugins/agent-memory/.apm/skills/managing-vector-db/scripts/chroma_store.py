"""Purpose: Chroma storage: small search passages in a collection, larger parent passages on disk.

Used only by chroma_backend.py. The embedding model loads on the first write or search, so audits and cleanup
do not need it.

Key Input Dependencies: requirements.txt (chromadb, LangChain, sentence-transformers) and Chroma profile settings.

Script/Function Index:
    ChromaSettings    Chroma-only profile settings and their defaults
    ChromaStore       open, write, search, list, delete, and build a replacement beside the active index
"""
import json
import os
import shutil
from dataclasses import dataclass, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import chromadb
from chromadb.config import Settings
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

from backend import log

# LangChain moved these classes between releases.
try:
    from langchain.storage import EncoderBackedStore, LocalFileStore
except ImportError:
    try:
        from langchain_classic.storage.encoder_backed import EncoderBackedStore
        from langchain_classic.storage.file_system import LocalFileStore
    except ImportError:
        from langchain_community.storage import EncoderBackedStore, LocalFileStore

WRITE_BATCH = 5000
SEPARATORS = ["\n\n", "\n", " ", ""]


@dataclass(frozen=True)
class ChromaSettings:
    """Settings read from a Chroma profile."""

    child_collection: str = "vector_child_v1"
    parent_collection: str = "vector_parent_v1"
    chroma_host: str = ""
    chroma_port: int = 8110
    chroma_data_path: str = ".vector_data"
    embedding_model: str = "nomic-ai/nomic-embed-text-v1.5"
    device: str = "cpu"
    batch_size: int = 100
    parent_chunk_size: int = 2000
    parent_chunk_overlap: int = 200
    child_chunk_size: int = 400
    child_chunk_overlap: int = 50

    @classmethod
    def from_profile(cls, profile: dict[str, Any]) -> "ChromaSettings":
        """Take known settings from a profile and default the rest."""
        return cls(**{f.name: type(f.default)(profile[f.name]) for f in fields(cls)
                      if profile.get(f.name) is not None})


def _doc_to_bytes(doc: Document) -> bytes:
    """Serialize a parent passage as JSON."""
    return json.dumps({"page_content": doc.page_content, "metadata": doc.metadata}).encode("utf-8")


def _bytes_to_doc(raw: bytes) -> Document:
    """Read a parent passage back."""
    data = json.loads(raw.decode("utf-8"))
    return Document(page_content=data.get("page_content", ""), metadata=data.get("metadata", {}))


class ChromaStore:
    """One pair of child and parent collections."""

    def __init__(self, root: Path, settings: ChromaSettings, client: Any = None, names: dict[str, str] | None = None) -> None:
        """Open the active pair, or the named pair, without loading the model."""
        self.root = root
        self.settings = settings
        self.data_path = (root / settings.chroma_data_path).resolve()
        self.client = client or self._connect()
        self.marker = self.data_path / f"{settings.child_collection}.active.json"
        self.names = names or self._pointer()["active"]
        self._vectors: Chroma | None = None
        self.parents = self._open_parents()

    def _pointer(self) -> dict[str, Any]:
        """Read which pair is active. Without a marker it is the pair named in the profile."""
        if self.marker.is_file():
            return json.loads(self.marker.read_text(encoding="utf-8"))
        return {"active": {"child": self.settings.child_collection, "parent": self.settings.parent_collection}}

    def staged(self) -> "ChromaStore":
        """Return a store for a new, empty pair. Loads the model first, so a missing model changes nothing."""
        version = f"__{datetime.now(timezone.utc):%Y%m%dT%H%M%S}_{uuid4().hex[:6]}"
        model = self.vectors.embeddings
        store = ChromaStore(self.root, self.settings, self.client, {
            "child": self.settings.child_collection + version, "parent": self.settings.parent_collection + version})
        try:
            store._vectors = store._open_vectors(model)
        except Exception:
            store.discard()
            raise
        return store

    def verify(self, chunks: int) -> None:
        """Refuse a pair that is incomplete or cannot find one of its own passages."""
        collection = self._collection()
        stored = collection.count() if collection else 0
        parents = {parent for entry in self.sources().values() for parent in entry["parents"]}
        if stored != chunks or not chunks or parents != set(self.parents.yield_keys()):
            raise RuntimeError(f"The new index is incomplete: {stored} of {chunks} passages, {len(parents)} parents")
        sample = collection.peek(1)["documents"][0]
        if not any(sample in hit["text"] for hit in self.search(sample, 10)):
            raise RuntimeError("The new index cannot find its own passage")

    def activate(self) -> dict[str, str]:
        """Make this pair active by replacing the marker file. Return the pair it replaced, kept for rollback."""
        pointer = self._pointer()
        temporary = self.marker.with_suffix(".tmp")
        temporary.write_text(json.dumps({"active": self.names, "previous": pointer["active"]}, indent=2), encoding="utf-8")
        try:
            os.replace(temporary, self.marker)
        finally:
            temporary.unlink(missing_ok=True)
        if pointer.get("previous"):
            try:
                ChromaStore(self.root, self.settings, self.client, pointer["previous"]).discard()
            except Exception as exc:
                log(f"[WARN] Could not delete the older index {pointer['previous']}: {exc}")
        return pointer["active"]

    def discard(self) -> None:
        """Delete this pair, unless it is the active one."""
        if self._pointer()["active"] == self.names:
            return
        if self._collection():
            self.client.delete_collection(self.names["child"])
        shutil.rmtree(self.data_path / self.names["parent"], ignore_errors=True)

    def _connect(self) -> Any:
        """Return a client. An unreachable server is never replaced by a local store."""
        host, port = self.settings.chroma_host, self.settings.chroma_port
        if not host:
            self.data_path.mkdir(parents=True, exist_ok=True)
            log(f"[DIR] Using in-process Chroma at {self.data_path}")
            return chromadb.PersistentClient(path=str(self.data_path), settings=Settings(anonymized_telemetry=False))
        try:
            client = chromadb.HttpClient(host=host, port=port)
            client.heartbeat()
        except Exception as exc:
            raise RuntimeError(f"Chroma server {host}:{port} is not reachable ({exc}). Start it, or set chroma_host "
                               "to an empty string to work in process") from exc
        return client

    def _open_parents(self) -> EncoderBackedStore:
        """Open the folder of parent passages."""
        folder = self.data_path / self.names["parent"]
        folder.mkdir(parents=True, exist_ok=True)
        return EncoderBackedStore(store=LocalFileStore(str(folder)), key_encoder=lambda key: key,
                                  value_serializer=_doc_to_bytes, value_deserializer=_bytes_to_doc)

    @property
    def vectors(self) -> Chroma:
        """Return the searchable collection, loading the embedding model on first use."""
        if self._vectors is None:
            model = HuggingFaceEmbeddings(
                model_name=self.settings.embedding_model,
                model_kwargs={"device": self.settings.device, "trust_remote_code": True},
                encode_kwargs={"normalize_embeddings": True})
            self._vectors = self._open_vectors(model)
        return self._vectors

    def _open_vectors(self, model: Any) -> Chroma:
        """Open the searchable collection with a loaded model."""
        return Chroma(client=self.client, collection_name=self.names["child"], embedding_function=model)

    def _collection(self) -> Any:
        """Return the raw collection, or None if nothing has been indexed yet."""
        if self.names["child"] not in {c.name for c in self.client.list_collections()}:
            return None
        return self.client.get_collection(self.names["child"], embedding_function=None)

    def sources(self) -> dict[str, dict[str, Any]]:
        """Return chunk IDs, parent IDs and indexed modified time for every source."""
        collection = self._collection()
        found = collection.get(include=["metadatas"]) if collection else {"ids": [], "metadatas": []}
        result: dict[str, dict[str, Any]] = {}
        for key, meta in zip(found["ids"], found["metadatas"], strict=True):
            meta = meta or {}
            if not meta.get("source"):
                continue
            entry = result.setdefault(meta["source"], {"ids": [], "parents": set(), "times": set()})
            entry["ids"].append(key)
            entry["parents"].add(meta.get("parent_id"))
            entry["times"].add(meta.get("last_modified"))
        return result

    def add(self, documents: list[Document]) -> int:
        """Split, embed and store documents. Return the number of search passages."""
        sizes = self.settings
        parent_splitter = RecursiveCharacterTextSplitter(
            chunk_size=sizes.parent_chunk_size, chunk_overlap=sizes.parent_chunk_overlap, separators=SEPARATORS)
        child_splitter = RecursiveCharacterTextSplitter(
            chunk_size=sizes.child_chunk_size, chunk_overlap=sizes.child_chunk_overlap, separators=SEPARATORS)
        parents, children = [], []
        for parent in parent_splitter.split_documents(documents):
            parent_id = str(uuid4())
            parents.append((parent_id, parent))
            for child in child_splitter.split_documents([parent]):
                child.metadata["parent_id"] = parent_id
                children.append(child)
        vectors = self.vectors
        keys = [str(uuid4()) for _ in children]
        try:
            self.parents.mset(parents)
            for start in range(0, len(children), WRITE_BATCH):
                vectors.add_documents(children[start:start + WRITE_BATCH], ids=keys[start:start + WRITE_BATCH])
        except Exception:
            self.delete({"ids": keys, "parents": {key for key, _ in parents}})
            raise
        return len(children)

    def search(self, text: str, limit: int) -> list[dict[str, Any]]:
        """Return the closest passages with their parent text, one per parent. Lower distance is closer."""
        hits, seen = [], set()
        for child, distance in self.vectors.similarity_search_with_score(text, k=limit):
            parent_id = child.metadata.get("parent_id")
            if parent_id and parent_id in seen:
                continue
            seen.add(parent_id)
            parent = self.parents.mget([parent_id])[0] if parent_id else None
            hits.append({"id": parent_id, "source": child.metadata.get("source", "unknown"), "score": float(distance),
                         "metric": "distance", "text": (parent or child).page_content,
                         "has_rlm_context": bool(child.metadata.get("has_rlm_context"))})
        return hits

    def delete(self, entry: dict[str, Any]) -> None:
        """Delete one entry returned by `sources`: its search passages and their parents."""
        collection = self._collection()
        for start in range(0, len(entry["ids"]) if collection else 0, WRITE_BATCH):
            collection.delete(ids=entry["ids"][start:start + WRITE_BATCH])
        self.parents.mdelete(sorted(p for p in entry["parents"] if p))
