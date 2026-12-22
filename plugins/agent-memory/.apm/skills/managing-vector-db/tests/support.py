"""Purpose: Shared test helpers: a stand-in model and a disposable project. Only model loading is faked.

Key Input Dependencies: NumPy and the skill's scripts.
"""
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import embedders
from constants import (COLLECTION, FILES, LONG, MODEL_OPTIONS, PROJECT_ROOT_ENV, RECORDS, RELATIONAL,
                       SNAPSHOT)

MODEL, SIZE = MODEL_OPTIONS[LONG]
OTHER_MODEL, OTHER_SIZE = MODEL_OPTIONS["english"]
STORES = {SNAPSHOT: "index/p.npz", RELATIONAL: "index/p.sqlite", COLLECTION: "index"}


def word_vector(text: str, size: int) -> np.ndarray:
    """Count words, so texts that share words are closer. Not unit length, to prove that callers fix that."""
    vector = np.zeros(size, dtype=np.float32)
    for word in re.findall(r"\w+", text.lower()):
        vector[int(hashlib.sha256(word.encode()).hexdigest()[:8], 16) % size] += 3
    return vector


def cosine(first: str, second: str, size: int = SIZE) -> float:
    """Return the similarity that a store should report."""
    a, b = word_vector(first, size), word_vector(second, size)
    return float(a @ b / np.linalg.norm(a) / np.linalg.norm(b))


class FakeModel:
    """Stand in for a loaded model of either library, recording the texts it is given."""

    seen: list[str] = []
    broken = False

    def __init__(self, size: int) -> None:
        """Fix the vector size."""
        self.size = size

    def embed(self, texts: list[str]) -> list[np.ndarray]:
        """Embed as FastEmbed does."""
        if FakeModel.broken:
            raise RuntimeError("embedding failed")
        FakeModel.seen += texts
        return [word_vector(text, self.size) for text in texts]

    def encode(self, texts: list[str], **_: object) -> np.ndarray:
        """Embed as sentence-transformers does."""
        return np.array(self.embed(texts))


class Project(unittest.TestCase):
    """A temporary project with one profile named p."""

    def setUp(self) -> None:
        """Fake the model files and loading."""
        FakeModel.seen, FakeModel.broken = [], False
        self.missing_model = False

        def locate(embedder: embedders.Embedder, download: bool = False) -> Path:
            """Pretend that the model is in the cache."""
            if self.missing_model and not download:
                raise embedders.ModelMissing(embedder._missing())
            return Path()

        self.enterContext(patch.object(embedders.Embedder, "locate", locate))
        for cls in (embedders.FastEmbedder, embedders.SentenceTransformerEmbedder):
            self.enterContext(patch.object(cls, "open", lambda embedder, _folder: FakeModel(embedder.dimensions)))

    def start(self, source: str, provider: str, store: str, **extra: object) -> None:
        """Create a new project for one combination."""
        self.enterContext(tmp := tempfile.TemporaryDirectory(ignore_cleanup_errors=True))
        self.root = Path(tmp.name).resolve()
        self.enterContext(patch.dict(os.environ, {PROJECT_ROOT_ENV: str(self.root)}))
        self.source, self.clock = source, 1_700_000_000
        (self.root / ".agent/learning").mkdir(parents=True)
        (self.root / "docs").mkdir()
        self.settings = {
            "source": {"kind": FILES, "manifest": "manifest.json"} if source == FILES else {"kind": RECORDS, "path": "r.jsonl"},
            "embedder": {"provider": provider, "model": MODEL},
            "store": {"kind": store, "path": STORES[store], **({"collection": "p"} if store == COLLECTION else {}), **extra}}
        self.select()
        self.save()

    def select(self, include: tuple[str, ...] = ("docs/",), exclude: tuple[str, ...] = ()) -> None:
        """Write the manifest."""
        (self.root / "manifest.json").write_text(json.dumps({"include": include, "exclude": exclude, "extensions": [".md"]}))

    def save(self) -> None:
        """Write the profiles file."""
        (self.root / ".agent/learning/vector_profiles.json").write_text(
            json.dumps({"version": 3, "default_profile": "p", "profiles": {"p": self.settings}}))

    def write(self, texts: dict[str, str]) -> None:
        """Make the input hold exactly these texts. A name with a slash is in a subfolder."""
        if self.source == RECORDS:
            rows = [{"id": self.name(key), "text": text, "group": key[0]} for key, text in texts.items()]
            (self.root / "r.jsonl").write_text("\n".join(map(json.dumps, rows)))
            return
        for path in sorted((self.root / "docs").rglob("*.md")):
            if path.relative_to(self.root).as_posix() not in map(self.name, texts):
                path.unlink()
        for key, text in texts.items():
            path = self.root / self.name(key)
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists() or path.read_text() != text:
                self.clock += 10
                path.write_text(text)
                os.utime(path, (self.clock, self.clock))

    def name(self, key: str) -> str:
        """Return a source's name, the same for files and records."""
        return f"docs/{key}.md"

    def call(self, module: object, *args: str, code: int = 0) -> str:
        """Run a command, check its exit code and return its output."""
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", ["x", *args]), redirect_stdout(out), redirect_stderr(err):
            try:
                found = module.main() or 0
            except SystemExit as exc:
                found = exc.code if isinstance(exc.code, int) else 1
                print(exc.code, file=err)
        self.errors = err.getvalue()
        self.assertEqual(found, code, out.getvalue() + self.errors)
        return out.getvalue()
