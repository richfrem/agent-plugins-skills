"""Purpose: Check the Chroma commands against a real temporary database.

Key Input Dependencies: requirements.txt. Skipped when Chroma is not installed. Embeddings are faked, so no
model is downloaded.
"""
import hashlib
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    import audit_vector
    import cleanup
    import ingest
    import operations
    import vector_consistency_check as consistency
except (ImportError, SystemExit) as exc:
    raise unittest.SkipTest(f"Chroma dependencies are not installed: {exc}") from exc
from vector_config import Manifest


class FakeEmbeddings:
    """Return a repeatable vector per text."""

    def __init__(self, **kwargs: object) -> None:
        """Accept the real constructor's arguments."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Hash each text into eight numbers."""
        return [[b / 255 for b in hashlib.sha256(t.encode()).digest()[:8]] for t in texts]

    def embed_query(self, text: str) -> list[float]:
        """Embed a query like a document."""
        return self.embed_documents([text])[0]


class ChromaWorkflow(unittest.TestCase):
    """Run ingest, cleanup and audit on disposable files."""

    def setUp(self) -> None:
        """Create two notes, a profile and a database."""
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "docs").mkdir()
        for name in ("a", "b"):
            (self.root / f"docs/{name}.md").write_text(f"first text of {name}")
        learning = self.root / ".agent/learning"
        learning.mkdir(parents=True)
        (learning / "manifest.json").write_text('{"include": ["docs/"], "extensions": [".md", ".py", ".xml"]}')
        (learning / "vector_profiles.json").write_text(
            '{"default_profile": "p", "profiles": {"p": {"manifest": ".agent/learning/manifest.json"}}}')
        for target in [patch.object(operations, "HuggingFaceEmbeddings", FakeEmbeddings),
                       *(patch.object(m, "PROJECT_ROOT", self.root) for m in (ingest, cleanup, audit_vector, consistency))]:
            target.start()
            self.addCleanup(target.stop)
        self.db = operations.VectorDBOperations(str(self.root))

    def run_main(self, module: object, *args: str) -> tuple[int, str]:
        """Run a command and return its exit code and output."""
        out = io.StringIO()
        with patch.object(sys, "argv", ["x", "--profile", "p", *args]), redirect_stdout(out):
            code = module.main()
        return code or 0, out.getvalue()

    def texts(self) -> list[str]:
        """Return every stored passage."""
        return sorted(self.db.vectorstore.get()["documents"])

    def parents(self) -> int:
        """Count stored parent passages."""
        return len(list(self.db.store.yield_keys()))

    def edit(self, name: str, text: str) -> None:
        """Change a file and move its modified time forward."""
        path = self.root / name
        stamp = path.stat().st_mtime + 10
        path.write_text(text)
        os.utime(path, (stamp, stamp))

    def test_changed_file_replaces_its_old_chunks(self) -> None:
        """An edit is picked up once, and the old passages go."""
        self.assertEqual(self.run_main(ingest, "--since", "24")[0], 0)
        self.edit("docs/a.md", "second text of a")
        self.run_main(ingest, "--since", "24")
        self.assertEqual(self.texts(), ["first text of b", "second text of a"])
        self.assertEqual(self.parents(), 2)
        self.assertIn("Skipped: 2", self.run_main(ingest)[1])

    def test_pending_batch_is_written_when_the_last_file_is_skipped(self) -> None:
        """The final file being current must not drop earlier new files."""
        self.run_main(ingest, "--file", "docs/b.md")
        self.run_main(ingest)
        self.assertEqual(self.texts(), ["first text of a", "first text of b"])

    def test_failed_batch_is_reported_undone_and_not_repeated(self) -> None:
        """A failure leaves the old passages, exits 1, and a rerun adds no copies."""
        self.run_main(ingest)
        self.edit("docs/a.md", "second text of a")
        real = operations.VectorDBOperations.ingest_documents

        def partial(db: object, docs: list) -> dict:
            real(db, docs)
            raise RuntimeError("disk full")

        with patch.object(operations.VectorDBOperations, "ingest_documents", partial):
            code, out = self.run_main(ingest)
        self.assertEqual(code, 1)
        self.assertIn("Failed: 1", out)
        self.assertEqual(self.texts(), ["first text of a", "first text of b"])
        self.assertEqual(self.parents(), 2)
        self.assertEqual(self.run_main(ingest)[0], 0)
        self.assertEqual(self.texts(), ["first text of b", "second text of a"])

    def test_unparseable_source_is_indexed_as_text(self) -> None:
        """Index the file itself, never a parser's error message."""
        (self.root / "docs/bad.py").write_text("print 'old python'")
        (self.root / "docs/bad.xml").write_text("<open>words")
        self.run_main(ingest)
        self.assertIn("print 'old python'", self.texts())
        self.assertIn("<open>words", self.texts())
        self.assertFalse([t for t in self.texts() if "rror" in t])

    def test_cleanup_removes_parents_and_uses_the_profile_device(self) -> None:
        """Preview changes nothing; apply removes both halves of a deleted file."""
        self.run_main(ingest)
        (self.root / "docs/a.md").unlink()
        self.run_main(cleanup)
        self.assertEqual((len(self.texts()), self.parents()), (2, 2))
        with patch.object(cleanup, "VectorDBOperations", wraps=operations.VectorDBOperations) as made:
            self.run_main(cleanup, "--apply")
        self.assertIn("device", made.call_args.kwargs)
        self.assertEqual((self.texts(), self.parents()), (["first text of b"], 1))

    def test_audit_fails_when_it_cannot_read_the_collection(self) -> None:
        """An unreadable collection is an error, not zero gaps."""
        self.assertEqual(self.run_main(audit_vector)[0], 0)
        with patch.object(operations.VectorDBOperations, "_init_stores"):
            self.db.chroma_client.delete_collection("vector_child_v1")
            with self.assertRaisesRegex(SystemExit, "Failed to query"):
                self.run_main(audit_vector)

    def test_unreachable_server_is_refused(self) -> None:
        """Never write to a local store instead of the configured server."""
        with self.assertRaisesRegex(SystemExit, "chroma_host"):
            operations.VectorDBOperations(str(self.root), chroma_host="127.0.0.1", chroma_port=9)

    def test_consistency_compares_whole_paths(self) -> None:
        """A same-named file elsewhere does not count as the source."""
        fact = consistency.extract_fact_atoms(self.root / "docs/a.md")
        self.assertEqual(fact, [])
        self.edit("docs/a.md", "A sentence long enough to be checked.")
        fact = consistency.extract_fact_atoms(self.root / "docs/a.md")[0]
        for source, expected in [("docs/a.md", "STABLE"), ("other/a.md", "DRIFT_DETECTED")]:
            with patch.object(self.db, "query", return_value=[{"source": source}]):
                self.assertEqual(consistency.run_consistency_check(fact, self.db).status.value, expected)
        with patch.object(self.db, "query", side_effect=RuntimeError("down")):
            self.assertEqual(consistency.run_consistency_check(fact, self.db).status.value, "ERROR")

    def test_excludes_are_plain_text(self) -> None:
        """Document the matching rule that the example manifests rely on."""
        manifest = Manifest({"include": ["docs/"], "exclude": ["docs/a"]}, self.root)
        self.assertEqual(manifest.get_files(), ["docs/b.md"])


if __name__ == "__main__":
    unittest.main()
