"""Purpose: Run one scenario through the same commands on every backend.

Key Input Dependencies: requirements-local.txt, plus requirements.txt for the Chroma case, which is skipped without it.
"""
import hashlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import audit_vector
import cleanup
import ingest
import query
import vector
import vector_consistency_check
from constants import COLLECTION, PROJECT_ROOT_ENV, RELATIONAL, SNAPSHOT
from local_store import LocalIndex

TEXTS = {"a": "Inspections are due every spring.", "b": "Invoices are paid within thirty days."}
COMMON = {"records", "missing", "changed", "removed", "profile", "backend"}


def fake_vectors(texts: list[str], size: int) -> np.ndarray:
    """Return a repeatable unit vector per text."""
    rows = [np.random.default_rng(int(hashlib.sha256(t.encode()).hexdigest()[:8], 16)).normal(size=size) for t in texts]
    return np.array([row / np.linalg.norm(row) for row in rows], dtype=np.float32)


class FakeEmbeddings:
    """Stand in for the Chroma embedding model."""

    def __init__(self, **kwargs: object) -> None:
        """Accept the real constructor's arguments."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed passages."""
        return fake_vectors(texts, 16).tolist()

    def embed_query(self, text: str) -> list[float]:
        """Embed a query."""
        return self.embed_documents([text])[0]


class BackendContract(unittest.TestCase):
    """Every backend gives the same answers to the same commands."""

    def prepare(self, backend: str) -> None:
        """Write a profile for one backend in a new project."""
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root, self.backend = Path(tmp.name).resolve(), backend
        learning = self.root / ".agent/learning"
        learning.mkdir(parents=True)
        (self.root / "docs").mkdir()
        (learning / "manifest.json").write_text('{"include": ["docs/"]}')
        settings = {"backend": backend, "manifest": ".agent/learning/manifest.json"} if backend == COLLECTION else {
            "backend": backend, "provider": "fastembed", "records": "records.jsonl", "revision": "1",
            "index": "index" + (".npz" if backend == SNAPSHOT else ".sqlite"), "embedding_model": "BAAI/bge-small-en-v1.5"}
        (learning / "vector_profiles.json").write_text(json.dumps({"default_profile": "p", "profiles": {"p": settings}}))

    def write(self, texts: dict[str, str]) -> None:
        """Make the input hold exactly these texts, as files or as records."""
        if self.backend != COLLECTION:
            rows = [json.dumps({"id": key, "text": text}) for key, text in texts.items()]
            (self.root / "records.jsonl").write_text("\n".join(rows))
            return
        for path in (self.root / "docs").iterdir():
            path.unlink()
        for number, (key, text) in enumerate(texts.items()):
            path = self.root / f"docs/{key}.md"
            path.write_text(text)
            stamp = 1_700_000_000 + int(hashlib.sha256(text.encode()).hexdigest()[:4], 16) + number
            os.utime(path, (stamp, stamp))

    def source(self, key: str) -> str:
        """Return how this backend names a source."""
        return f"docs/{key}.md" if self.backend == COLLECTION else key

    def call(self, module: object, *args: str) -> str:
        """Run a command that should succeed and return its output."""
        out = io.StringIO()
        with patch.object(sys, "argv", ["x", *args]), redirect_stdout(out), redirect_stderr(io.StringIO()):
            self.assertEqual(module.main(), 0, out.getvalue())
        return out.getvalue()

    def api(self, mode: str, *args: str) -> dict:
        """Run vector.py and read its JSON."""
        return json.loads(self.call(vector, mode, "--profile", "p", *args))

    def scenario(self) -> None:
        """Preview, ingest, search, edit, delete and check."""
        self.write(TEXTS)
        self.assertFalse(self.api("ingest")["applied"])
        self.assertEqual(self.api("audit")["missing"], [self.source("a"), self.source("b")])
        self.assertTrue(json.loads(self.call(ingest, "--apply"))["applied"])
        audit = self.api("audit")
        self.assertLessEqual(COMMON, audit.keys())
        self.assertEqual((audit["records"], audit["missing"], audit["changed"], audit["removed"]), (2, [], 0, 0))
        self.assertFalse(self.api("ingest", "--apply")["applied"])

        hit = self.api("query", "--text", TEXTS["b"], "--limit", "1", "--include-text")["hits"][0]
        self.assertLessEqual({"id", "source", "score", "metric", "text"}, hit.keys())
        self.assertEqual((hit["source"], hit["text"]), (self.source("b"), TEXTS["b"]))
        self.assertIn(f"Source: {self.source('b')}\n", self.call(query, TEXTS["b"], "--limit", "1"))

        topic = ["--topic", "docs"] if self.backend == COLLECTION else []
        self.assertIn("Stable: 2/2", self.call(vector_consistency_check, *topic))

        changed = {**TEXTS, "a": "Inspections are now due every autumn."}
        self.write(changed)
        self.assertIn("Changed since:      1", self.call(audit_vector))
        self.assertEqual(self.api("ingest", "--apply")["changed"], 1)
        self.write({"b": TEXTS["b"]})
        self.assertIn(f"[WOULD REMOVE] {self.source('a')}", self.call(cleanup))
        self.assertEqual(self.api("audit")["removed"], 1)
        self.assertTrue(self.api("cleanup", "--apply")["applied"])
        self.assertEqual(self.api("audit")["removed"], 0)

    def test_same_behaviour(self) -> None:
        """Run the scenario on each backend."""
        for backend in (SNAPSHOT, RELATIONAL, COLLECTION):
            with self.subTest(backend=backend):
                self.prepare(backend)
                patches = [patch.dict(os.environ, {PROJECT_ROOT_ENV: str(self.root)}), patch.object(
                    LocalIndex, "encode", lambda _self, texts, **_: fake_vectors(texts, 384))]
                if backend == COLLECTION:
                    if not importlib.util.find_spec("chromadb"):
                        self.skipTest("Chroma is not installed")
                    import chroma_store
                    patches.append(patch.object(chroma_store, "HuggingFaceEmbeddings", FakeEmbeddings))
                for item in patches:
                    item.start()
                try:
                    self.scenario()
                finally:
                    for item in patches:
                        item.stop()

    def test_unsupported_options_are_refused(self) -> None:
        """An option that means nothing to a backend is an error, never ignored."""
        self.prepare(SNAPSHOT)
        self.write(TEXTS)
        with patch.dict(os.environ, {PROJECT_ROOT_ENV: str(self.root)}):
            for module, args in ((ingest, ["--full"]), (ingest, ["--since", "2"]), (vector_consistency_check, ["--topic", "docs"])):
                with self.assertRaisesRegex(SystemExit, "not available for numpy-npz"):
                    self.call(module, *args)


if __name__ == "__main__":
    unittest.main()
