"""Purpose: Prove that check_vector.py passes a good index and catches each planted fault.

Key Input Dependencies: support.py and the skill's scripts. No model or network.
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

from support import Project

import check_vector
import ingest
from constants import FASTEMBED, FILES, QUESTIONS_NAME, SNAPSHOT

TEXTS = {"a": "Inspections are due every spring.", "b": "Invoices are paid within thirty days.", "sub/c": "Drains and the roof are cleaned."}
QUESTIONS = [{"question": "when are inspections due", "finds": "docs/a.md"}, {"question": "when are invoices paid", "finds": "docs/b.md"},
             {"question": "who cleaned the drains", "finds": "docs/sub/"}]


class CheckVector(Project):
    """One good project, then one fault at a time."""

    def setUp(self) -> None:
        """Build a complete project."""
        super().setUp()
        self.start(FILES, FASTEMBED, SNAPSHOT)
        self.settings["decision"] = "vector_decision.json"
        self.save()
        (self.root / "vector_decision.json").write_text("{}")
        self.ask(QUESTIONS)
        self.write(TEXTS)
        self.call(ingest, "--apply")

    def ask(self, questions: list) -> None:
        """Save the known questions."""
        (self.root / QUESTIONS_NAME).write_text(json.dumps({"p": questions}))

    def check(self, code: int, *args: str) -> str:
        """Run the check."""
        return self.call(check_vector, "--limit", "1", *args, code=code)

    def test_good_index_passes_and_nothing_is_written(self) -> None:
        """Every line is ticked, except those that belong to the user."""
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        out = self.check(0)
        self.assertNotIn("[ ]", out)
        self.assertEqual(out.count("[user]"), 3)
        self.assertEqual({p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}, before)

    def test_wrong_file_fails_and_names_what_was_found(self) -> None:
        """A built index that finds the wrong file is not a pass."""
        self.ask([*QUESTIONS[:2], {"question": "when are inspections due", "finds": "docs/b.md"}])
        self.assertIn("Found instead: docs/a.md", self.check(1))

    def test_similar_folder_name_is_not_a_match(self) -> None:
        """docs/su is not the parent of docs/sub/c.md."""
        self.ask([*QUESTIONS[:2], {"question": "who cleaned the drains", "finds": "docs/su"}])
        self.check(1)

    def test_changed_file_fails(self) -> None:
        """An old index is reported even when the questions still pass."""
        self.write({**TEXTS, "d": "Lifts."})
        self.assertIn("1 missing", self.check(1))

    def test_too_few_questions_or_no_decision_fails(self) -> None:
        """Missing evidence is a failure, not a skip."""
        self.ask(QUESTIONS[:1])
        self.assertIn("1 known questions", self.check(1))
        (self.root / QUESTIONS_NAME).unlink()
        self.assertIn("0 known questions", self.check(1))
        self.ask(QUESTIONS)
        (self.root / "vector_decision.json").unlink()
        self.assertIn("[ ] The reasons", self.check(1))

    def test_unbuilt_index_fails(self) -> None:
        """No search is claimed before there is an index."""
        for path in (self.root / "search-index").iterdir():
            path.unlink()
        self.assertIn("no question was tried", self.check(1))

    def test_misspelled_field_is_refused(self) -> None:
        """A question that cannot be checked stops the run."""
        self.ask([{"question": "x", "find": "docs/a.md"}])
        self.check(1)
        self.assertIn("each entry needs only", self.errors)

    def test_help_works_without_packages(self) -> None:
        """A new user can read the options before installing anything."""
        block = "import runpy, sys; sys.modules['numpy'] = None; sys.path.insert(0, sys.argv[1]); script = sys.argv[2]; "
        for script in ("check_vector.py", "query.py", "vector_consistency_check.py", "ingest.py", "select_files.py"):
            code = block + "sys.argv = [script, '--help']; runpy.run_path(sys.path[0] + '/' + script, run_name='__main__')"
            done = subprocess.run([sys.executable, "-c", code, str(Path(check_vector.__file__).parent), script], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == "__main__":
    unittest.main()
