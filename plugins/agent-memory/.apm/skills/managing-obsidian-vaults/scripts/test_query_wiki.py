"""Purpose: Check that every outcome of semantic search is reported as what it is.

Key Input Dependencies: Python standard library and the sibling query_wiki.py. A small script stands in for query.py.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("query_wiki.py")
HIT = "Source: raw/billing.md"


class SemanticOutcomes(unittest.TestCase):
    """Run the command against a wiki whose names never match the search term."""

    def setUp(self) -> None:
        """Create one concept and its source map."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "wiki").mkdir()
        (self.root / "meta").mkdir()
        (self.root / "wiki/invoices.md").write_text("# Invoices\nPaid within thirty days.\n")
        self.map = self.root / "meta/agent-memory.json"
        self.map.write_text('{"x/raw/billing.md": {"concept": "invoices", "source_file": "raw/billing.md"}}')

    def ask(self, output: str | None, code: int = 0, term: str = "money owed", *flags: str) -> tuple[int, str]:
        """Search with a stand-in that prints this output. None means semantic search is not configured."""
        env = {k: v for k, v in os.environ.items() if k != "AGENT_MEMORY_VECTOR_QUERY"}
        if output is not None:
            fake = self.root / "fake.py"
            fake.write_text(f"import sys\nprint({output!r})\nprint('it broke', file=sys.stderr)\nsys.exit({code})\n")
            env["AGENT_MEMORY_VECTOR_QUERY"] = str(fake)
        done = subprocess.run([sys.executable, str(SCRIPT), "--wiki-root", str(self.root), term, *flags],
                              env=env, capture_output=True, text=True, check=False)
        return done.returncode, done.stdout

    def outcome(self, *args: object, **kwargs: object) -> tuple[int, str, str]:
        """Return the exit code, status and detail."""
        code, out = self.ask(*args, "--json", **kwargs) if len(args) > 2 else self.ask(*args, 0, "money owed", "--json")
        found = json.loads(out)["semantic"]
        return code, found["status"], found["detail"]

    def test_successful_outcomes(self) -> None:
        """Complete, partial, empty and unknown results differ."""
        for output, expected in [
            (f"Status: complete\n{HIT}", (0, "ok", "")),
            (f"Status: partial (2 stale, 1 missing)\n{HIT}", (0, "partial", "2 stale, 1 missing")),
            (HIT, (0, "ok", "completeness unknown: older query.py")),
            ("Status: empty", (1, "empty", "")),
            ("Status: empty (3 stale, 0 missing)", (1, "empty", "3 stale, 0 missing")),
            ("Status: complete\nSource: raw/other.md", (1, "ok", "none of 1 sources is a wiki concept")),
            (None, (1, "not_configured", "")),
        ]:
            with self.subTest(output=output):
                self.assertEqual(self.outcome(output), expected)

    def test_failures_are_not_empty_results(self) -> None:
        """A failed query, a missing script and a missing map exit 3 and say why."""
        self.assertEqual(self.outcome("", 1, "money owed"), (3, "error", "exit code 1: it broke"))
        code, out = self.ask("", 1)
        self.assertEqual(code, 3)
        self.assertIn("Semantic search failed: exit code 1: it broke", out)
        self.assertNotIn("No concept found", out)
        self.map.unlink()
        code, status, detail = self.outcome(f"Status: complete\n{HIT}")
        self.assertEqual((code, status), (3, "error"))
        self.assertIn("agent-memory.json", detail)
        env = {**os.environ, "AGENT_MEMORY_VECTOR_QUERY": str(self.root / "gone.py")}
        done = subprocess.run([sys.executable, str(SCRIPT), "--wiki-root", str(self.root), "money owed"], env=env,
                              capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 3)
        self.assertIn("query script not found", done.stdout)

    def test_failure_is_shown_beside_a_keyword_match(self) -> None:
        """Keyword search still answers, and the reader is warned."""
        code, out = self.ask("", 1, "thirty days")
        self.assertEqual(code, 0)
        self.assertIn("[WARN] Semantic search failed", out)
        self.assertIn("[WIKI] invoices", out)

    def test_name_match_skips_semantic_search(self) -> None:
        """A name match needs no semantic search."""
        self.assertEqual(self.outcome("", 1, "invoices")[:2], (0, "skipped"))


if __name__ == "__main__":
    unittest.main()
