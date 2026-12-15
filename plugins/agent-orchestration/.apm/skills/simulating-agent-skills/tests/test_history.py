"""Purpose: Exercise version history, private evidence and critical vetoes.
Key Input Dependencies: Python 3.9+, test_experiment.py and CLI.
Usage Examples: python -B -m unittest discover -s tests
Key Functions: HistoryTests.test_curve, test_hard_failure, setUp, tearDown
"""
import hashlib
import json
import subprocess
import sys
import unittest

import test_experiment as fixtures


# Reuse the two sealed fixtures without changing the baseline tests.
class HistoryTests(unittest.TestCase):
    """Ensure reporting preserves experimental boundaries."""

    def setUp(self) -> None:
        """Initialize a private two-version experiment."""
        self.fixture = fixtures.ExperimentTests()
        self.fixture.setUp()

    def tearDown(self) -> None:
        """Release temporary files."""
        self.fixture.doCleanups()

    # Compare a third version using a fresh digest.
    def test_curve(self) -> None:
        """Generate an ordered curve for three comparable versions."""
        self.fixture.trial("later", 2)
        output = subprocess.check_output(
            [sys.executable, "-B", str(fixtures.ROOT / "scripts/experiment.py"),
             "policy.json", "--digest", hashlib.sha256(self.fixture.policy).hexdigest(),
             "--baseline", "baseline", "--candidate", "candidate", "--later", "later"],
            text=True, cwd=self.fixture.root)
        self.assertIn("line [95, 100, 97]", json.loads(output)["curve"])

    # Make critical failure independent of all numerical dimensions.
    def test_hard_failure(self) -> None:
        """Reject an otherwise perfect score with a missed approval."""
        path = self.fixture.root / "candidate/judge.json"
        data = json.loads(path.read_text())
        data["hard_failures"] = ["approval skipped"]
        path.write_text(json.dumps(data))
        self.assertEqual(self.fixture.report(1)["decision"], "reject")
