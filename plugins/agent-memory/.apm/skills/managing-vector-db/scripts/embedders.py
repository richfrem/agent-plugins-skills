"""Purpose: Turn text into unit-length vectors with a pinned model. Knows nothing about files or stores.

Models are found by exact commit in a local cache and loaded from that folder. Nothing is downloaded unless asked,
and no code from a model repository is run.

Key Input Dependencies: huggingface-hub, and FastEmbed or sentence-transformers for the chosen provider.

Script/Function Index:
    ModelMissing                    the model is not in the local cache
    Embedder                        find, identify and run a model
    FastEmbedder                    ONNX models on the CPU
    SentenceTransformerEmbedder     PyTorch models on a chosen device
"""
import os
from abc import ABC, abstractmethod
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from constants import DEVICE_ENV, EMBED_BATCH, MODEL_OPTIONS, MODEL_PINS, MODEL_PREFIXES, model_cache

UNIT_TOLERANCE = 1e-12
FASTEMBED_FILES = ("config.json", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json",
                   "preprocessor_config.json")


class ModelMissing(RuntimeError):
    """The pinned model is not in the local cache."""


class Embedder(ABC):
    """One pinned model."""

    provider = ""

    def __init__(self, settings: dict[str, Any]) -> None:
        """Read the profile. Models without a built-in pin need a revision, and may set prefixes."""
        self.model = settings["model"]
        repo, pin = MODEL_PINS.get((self.provider, self.model), (self.model, None))
        self.repo = repo
        self.revision = settings.get("revision") or pin
        if not self.revision:
            raise ValueError(f"Set embedder.revision to an exact commit of {self.model}")
        prefixes = settings.get("prefixes") or MODEL_PREFIXES.get(self.model, ("", ""))
        self.query_prefix, self.document_prefix = prefixes
        self.dimensions = settings.get("dimensions") or dict(MODEL_OPTIONS.values()).get(self.model)
        self.device = os.environ.get(DEVICE_ENV) or settings.get("device") or "cpu"
        self._loaded: Any = None

    def fingerprint(self) -> dict[str, Any]:
        """Return everything that decides what a vector means. The device does not."""
        return {"provider": self.provider, "model": self.model, "revision": self.revision,
                "dimensions": self.dimensions, "prefixes": [self.query_prefix, self.document_prefix]}

    @abstractmethod
    def files(self) -> list[str]:
        """Return the file patterns to fetch. The last one is the weights."""

    @abstractmethod
    def cache(self) -> str | None:
        """Return the model folder, or None for the library's own durable default."""

    @abstractmethod
    def open(self, folder: Path) -> Any:
        """Load the model from a folder."""

    @abstractmethod
    def encode(self, texts: list[str]) -> Any:
        """Return one vector per text, prefixes already added."""

    def locate(self, download: bool = False) -> Path:
        """Return the pinned model's folder. Fetch it only when allowed."""
        from huggingface_hub import snapshot_download
        from huggingface_hub.errors import LocalEntryNotFoundError

        try:
            folder = Path(snapshot_download(self.repo, revision=self.revision, cache_dir=self.cache(),
                                            allow_patterns=self.files(), local_files_only=not download))
        except LocalEntryNotFoundError as exc:
            raise ModelMissing(self._missing()) from exc
        if not any(folder.glob(self.files()[-1])):
            raise ModelMissing(self._missing())
        return folder

    def _missing(self) -> str:
        """Say which model is missing and what to do."""
        return (f"{self.model} at {self.revision[:12]} is not in the local {self.provider} cache. "
                "Approve the download, then sync with --download-model")

    def available(self) -> bool:
        """Say whether the model is in the cache, without loading it."""
        try:
            self.locate()
        except ModelMissing:
            return False
        return True

    def load(self, download: bool = False) -> None:
        """Load the model once."""
        if self._loaded is None:
            self._loaded = self.open(self.locate(download))

    def documents(self, texts: Sequence[str]) -> np.ndarray:
        """Embed passages in batches."""
        batches = [self._embed([self.document_prefix + text for text in texts[start:start + EMBED_BATCH]])
                   for start in range(0, len(texts), EMBED_BATCH)]
        return np.concatenate(batches)

    def query(self, text: str) -> np.ndarray:
        """Embed one query."""
        return self._embed([self.query_prefix + text])[0]

    def _embed(self, texts: list[str]) -> np.ndarray:
        """Check the model's output and make every vector unit length."""
        self.load()
        rows = np.asarray(self.encode(texts), dtype=np.float32)
        if rows.ndim != 2 or len(rows) != len(texts) or (self.dimensions and rows.shape[1] != self.dimensions):
            raise ValueError(f"{self.model} returned vectors of an unexpected shape {rows.shape}")
        lengths = np.linalg.norm(rows, axis=1, keepdims=True)
        if not np.isfinite(lengths).all() or (lengths < UNIT_TOLERANCE).any():
            raise ValueError(f"{self.model} returned an invalid vector")
        return rows / lengths


class FastEmbedder(Embedder):
    """Run an ONNX model with FastEmbed."""

    provider = "fastembed"

    def _description(self) -> dict[str, Any]:
        """Return FastEmbed's own record of the model."""
        from fastembed import TextEmbedding

        for item in TextEmbedding.list_supported_models():
            if item["model"].lower() == self.model.lower():
                return item
        raise ValueError(f"FastEmbed does not support {self.model}")

    def files(self) -> list[str]:
        """Return what FastEmbed itself fetches. Asking for more would reject models it has already cached."""
        item = self._description()
        return [*FASTEMBED_FILES, *item["additional_files"], item["model_file"]]

    def cache(self) -> str | None:
        """Return the FastEmbed folder. Its own default is a temp folder that the system empties."""
        return str(model_cache())

    def open(self, folder: Path) -> Any:
        """Load from the pinned folder."""
        from fastembed import TextEmbedding

        return TextEmbedding(self.model, specific_model_path=str(folder))

    def encode(self, texts: list[str]) -> Any:
        """Embed a batch."""
        return list(self._loaded.embed(texts))


class SentenceTransformerEmbedder(Embedder):
    """Run a PyTorch model with sentence-transformers."""

    provider = "sentence-transformers"

    def files(self) -> list[str]:
        """Return configuration and weights, and no code."""
        return ["*.json", "*.txt", "*.model", "model.safetensors"]

    def cache(self) -> str | None:
        """Use the Hugging Face cache, which HF_HOME can move."""
        return None

    def open(self, folder: Path) -> Any:
        """Load from the pinned folder, refusing repository code."""
        from sentence_transformers import SentenceTransformer

        return SentenceTransformer(str(folder), device=self.device, trust_remote_code=False, local_files_only=True)

    def encode(self, texts: list[str]) -> Any:
        """Embed a batch."""
        return self._loaded.encode(texts, show_progress_bar=False)
