"""Purpose: Check the Chroma commands against a real temporary database.

Key Input Dependencies: requirements.txt. Skipped when Chroma is not installed. Embeddings are faked, so no
model is downloaded.
"""
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    import chroma_store
except ImportError as exc:
    raise unittest.SkipTest(f"Chroma dependencies are not installed: {exc}") from exc
import audit_vector
import cleanup
import ingest
import query
import vector_consistency_check as consistency
from backend import open_backend
from constants import PROJECT_ROOT_ENV
from project_files import Manifest, markdown_facts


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
        self.profile = {"manifest": ".agent/learning/manifest.json"}
        self.save_profile()
        for target in (patch.object(chroma_store, "HuggingFaceEmbeddings", FakeEmbeddings),
                       patch.dict(os.environ, {PROJECT_ROOT_ENV: str(self.root)})):
            target.start()
            self.addCleanup(target.stop)
        self.store = open_backend("p").store

    def save_profile(self) -> None:
        """Write the current profile settings."""
        (self.root / ".agent/learning/vector_profiles.json").write_text(
            json.dumps({"default_profile": "p", "profiles": {"p": self.profile}}))

    def run_main(self, module: object, *args: str) -> tuple[int, str]:
        """Run a command and return its exit code and output."""
        out = io.StringIO()
        with patch.object(sys, "argv", ["x", "--profile", "p", *args]), redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = module.main()
        return code or 0, out.getvalue()

    def texts(self) -> list[str]:
        """Return every stored passage in the active index."""
        self.store = open_backend("p").store
        return sorted(self.store.vectors.get()["documents"])

    def parents(self) -> int:
        """Count stored parent passages."""
        return len(list(self.store.parents.yield_keys()))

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
        self.assertIn('"changed": 0', self.run_main(ingest)[1])

    def test_pending_batch_is_written_when_the_last_file_is_skipped(self) -> None:
        """The final file being current must not drop earlier new files."""
        self.run_main(ingest, "--file", "docs/b.md")
        self.run_main(ingest)
        self.assertEqual(self.texts(), ["first text of a", "first text of b"])

    def test_failed_batch_is_reported_undone_and_not_repeated(self) -> None:
        """A failure leaves the old passages, exits 1, and a rerun adds no copies."""
        self.run_main(ingest)
        self.edit("docs/a.md", "second text of a")
        real = chroma_store.Chroma.add_documents

        def partial(store: object, docs: list, **kwargs: object) -> None:
            real(store, docs, **kwargs)
            raise RuntimeError("disk full")

        with patch.object(chroma_store.Chroma, "add_documents", partial):
            code, out = self.run_main(ingest)
        self.assertEqual(code, 1)
        self.assertIn('"failed": 1', out)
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

    def test_cleanup_removes_parents(self) -> None:
        """Preview changes nothing; apply removes both halves of a deleted file."""
        self.run_main(ingest)
        (self.root / "docs/a.md").unlink()
        self.run_main(cleanup)
        self.assertEqual((len(self.texts()), self.parents()), (2, 2))
        self.run_main(cleanup, "--apply")
        self.assertEqual((self.texts(), self.parents()), (["first text of b"], 1))

    def test_model_loads_only_when_needed(self) -> None:
        """Audit and cleanup skip the model; ingestion passes the profile's device."""
        self.profile["device"] = "cuda"
        self.save_profile()
        with patch.object(chroma_store, "HuggingFaceEmbeddings", wraps=FakeEmbeddings) as model:
            self.run_main(audit_vector)
            self.run_main(cleanup)
            model.assert_not_called()
            self.run_main(ingest)
        self.assertEqual(model.call_args.kwargs["model_kwargs"]["device"], "cuda")

    def test_audit_counts_and_failures(self) -> None:
        """Count edited files, and treat an unreadable index as an error."""
        self.assertIn("Missing:            2", self.run_main(audit_vector)[1])
        self.run_main(ingest)
        self.edit("docs/a.md", "second text of a")
        out = self.run_main(audit_vector)[1]
        self.assertIn("Missing:            0", out)
        self.assertIn("Changed since:      1", out)
        with patch.object(chroma_store.ChromaStore, "sources", side_effect=RuntimeError("corrupt")):
            with self.assertRaisesRegex(SystemExit, "corrupt"):
                self.run_main(audit_vector)

    def test_unreachable_server_is_refused(self) -> None:
        """Never write to a local store instead of the configured server."""
        self.profile.update(chroma_host="127.0.0.1", chroma_port=9)
        self.save_profile()
        with self.assertRaisesRegex(SystemExit, "chroma_host"):
            self.run_main(ingest)

    def test_preview_and_full_rebuild(self) -> None:
        """A previewed rebuild deletes nothing, and a missing manifest stops before the purge."""
        self.run_main(ingest)
        self.assertIn('"changed": 2', self.run_main(ingest, "--full", "--preview")[1])
        self.assertEqual(len(self.texts()), 2)
        self.run_main(ingest, "--full")
        self.assertEqual((len(open_backend("p").store.vectors.get()["ids"]), self.parents()), (2, 2))
        (self.root / ".agent/learning/manifest.json").unlink()
        with self.assertRaisesRegex(SystemExit, "Manifest not found"):
            self.run_main(ingest, "--full")
        self.assertEqual(self.parents(), 2)

    def test_rebuild_failure_at_any_step_keeps_the_old_index(self) -> None:
        """Whatever step fails, the old pair stays active and searchable, and nothing new is left behind."""
        self.run_main(ingest)
        self.edit("docs/a.md", "second text of a")
        store = chroma_store.ChromaStore
        before = (self.texts(), self.parents(), self.on_disk())
        steps = {
            "model": (chroma_store, "HuggingFaceEmbeddings"), "collection": (store, "_open_vectors"),
            "passages": (chroma_store.Chroma, "add_documents"), "parents": (chroma_store.EncoderBackedStore, "mset"),
            "count": (store, "sources"), "probe": (store, "search"), "switch": (chroma_store.os, "replace")}
        for step, (owner, name) in steps.items():
            real, calls = getattr(owner, name), []

            def fail(*args: object, **kwargs: object) -> object:
                """Let the old index be opened or read first, then fail."""
                calls.append(name)
                if step in ("collection", "count") and len(calls) == 1:
                    return real(*args, **kwargs)
                raise RuntimeError(f"{step} failed")

            with self.subTest(step=step), patch.object(owner, name, fail):
                with self.assertRaises(SystemExit):
                    self.run_main(ingest, "--rebuild")
                self.assertTrue(calls)
            with self.subTest(step=step):
                self.assertEqual((self.texts(), self.parents(), self.on_disk()), before)
                self.assertIn("Source: docs/a.md", self.run_main(query, "first text of a")[1])

    def on_disk(self) -> tuple[list[str], list[str]]:
        """List every collection and every parent folder or marker."""
        store = open_backend("p").store
        names = sorted(c.name for c in store.client.list_collections())
        return names, sorted(p.name for p in store.data_path.glob("vector_*"))

    def test_rebuild_switches_last_and_keeps_one_previous_index(self) -> None:
        """The marker names the new pair, and only the pair it replaced survives."""
        self.run_main(ingest)
        self.edit("docs/a.md", "second text of a")
        code, out = self.run_main(ingest, "--rebuild")
        result = json.loads(out)
        self.assertEqual((code, result["applied"], result["previous"]),
                         (0, True, {"child": "vector_child_v1", "parent": "vector_parent_v1"}))
        self.assertEqual(self.texts(), ["first text of b", "second text of a"])
        old = chroma_store.ChromaStore(self.root, self.store.settings, names=result["previous"])
        self.assertEqual(sorted(old.vectors.get()["documents"]), ["first text of a", "first text of b"])
        again = json.loads(self.run_main(ingest, "--rebuild")[1])
        self.assertEqual(again["previous"], result["active"])
        self.assertEqual(self.on_disk()[0], sorted([again["active"]["child"], again["previous"]["child"]]))

    def test_rebuild_refuses_bad_input(self) -> None:
        """A misspelled or empty selection changes nothing."""
        self.run_main(ingest)
        for include in (["typo/"], ["docs/", "typo/"], []):
            (self.root / ".agent/learning/manifest.json").write_text(json.dumps({"include": include}))
            with self.subTest(include=include), self.assertRaises(SystemExit):
                self.run_main(ingest, "--rebuild")
        self.assertEqual((len(self.texts()), self.parents()), (2, 2))

    def test_query_keeps_the_source_line(self) -> None:
        """The wiki skill reads `Source:` lines from this output."""
        self.run_main(ingest)
        self.assertIn("\nSource: docs/a.md\n", self.run_main(query, "first text of a", "--limit", "1")[1])

    def test_consistency_compares_whole_paths(self) -> None:
        """A same-named file elsewhere does not count as the source."""
        backend = open_backend("p")
        for source, expected in [("docs/a.md", "OK"), ("other/a.md", "DRIFT")]:
            with patch.object(backend, "query", return_value=[{"source": source}]):
                self.assertEqual(consistency.check(backend, "text", "docs/a.md")[0], expected)
        with patch.object(backend, "query", side_effect=RuntimeError("down")):
            self.assertEqual(consistency.check(backend, "text", "docs/a.md"), ("ERROR", "down"))

    def test_markdown_facts(self) -> None:
        """Keep a paragraph apart from the list that follows it."""
        self.edit("docs/a.md", "---\ntitle: x\n---\n# Heading that is quite long\nA paragraph that is long enough.\n"
                               "- A list item that is long enough.\nshort\n")
        self.assertEqual(markdown_facts(self.root / "docs/a.md"),
                         ["A paragraph that is long enough.", "A list item that is long enough."])

    def test_excludes_are_plain_text(self) -> None:
        """Document the matching rule that the example manifests rely on."""
        manifest = Manifest({"include": ["docs/"], "exclude": ["docs/a"]}, self.root)
        self.assertEqual(manifest.get_files(), ["docs/b.md"])


if __name__ == "__main__":
    unittest.main()
