"""Purpose: Exercise checklist enforcement with the bundled trace.

Key Input Dependencies: Python 3.9+, CLI, assets/scenario.json and assets/trace.json.
Usage Examples: python -B -m unittest discover -s tests
Key Functions: ChecklistTests.test_completion
"""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMMAND = [sys.executable, "-B", str(ROOT / "scripts/simulating_skill_workflows.py"),
           str(ROOT / "assets/scenario.json")]


# Check the public CLI against a temporary checklist.
class ChecklistTests(unittest.TestCase):
    """Require a complete one-to-one mapping from plan to completed rows."""

    # Change one property at a time while keeping the observed trace valid.
    def test_completion(self) -> None:
        """Reject omitted, duplicated, unchecked and empty rows."""
        rows = subprocess.check_output(COMMAND, text=True).splitlines()
        done = [row.replace("[ ]", "[x]") for row in rows]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "checklist.md"
            command = COMMAND + ["--trace", str(ROOT / "assets/trace.json"),
                                 "--checklist", str(path)]
            for content, status in [(done, 0), (done[:-1], 1), (done + done[:1], 1),
                                    (rows, 1), ([], 1)]:
                with self.subTest(content=content):
                    path.write_text("\n".join(content), encoding="utf-8")
                    result = subprocess.run(command, capture_output=True, check=False)
                    self.assertEqual(result.returncode, status, result.stderr)
