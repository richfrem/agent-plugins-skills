"""Purpose: Each file keeps the date it was loaded, and `files` reports what is behind.

Key Input Dependencies: the stand-in model and disposable project in support.py.
"""
import json
import unittest

from support import FILES, RELATIONAL, SNAPSHOT, Project

import audit_vector
from backend import open_backend
from constants import FASTEMBED


class FileDates(Project):
    """Load dates survive later syncs and follow only the files that were reloaded."""

    def test_only_reloaded_files_get_a_new_date(self) -> None:
        for store in (SNAPSHOT, RELATIONAL):
            with self.subTest(store=store):
                self.start(FILES, FASTEMBED, store)
                self.write({"a": "one two", "b": "three four"})
                open_backend("p").sync(apply=True)
                first = open_backend("p").files()
                self.assertTrue(all(row["state"] == "current" and row["loaded_on"] for row in first.values()))
                self.write({"a": "one two", "b": "changed words", "c": "new"})
                states = {path: row["state"] for path, row in open_backend("p").files().items()}
                self.assertEqual(states, {"docs/a.md": "current", "docs/b.md": "changed", "docs/c.md": "missing"})
                open_backend("p").sync(apply=True)
                after = open_backend("p").files()
                self.assertEqual(after["docs/a.md"]["loaded_on"], first["docs/a.md"]["loaded_on"])
                self.assertTrue(after["docs/c.md"]["loaded_on"])
                shown = json.loads(self.call(audit_vector, "--profile", "p", "--files"))["files"]
                self.assertEqual(set(shown), {"docs/a.md", "docs/b.md", "docs/c.md"})


if __name__ == "__main__":
    unittest.main()
