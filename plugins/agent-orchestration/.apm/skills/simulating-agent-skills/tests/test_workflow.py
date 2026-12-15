"""Purpose: Exercise the simulation CLI offline against fixed example evidence.

Key Input Dependencies: Python 3.9+, the simulation CLI and both JSON assets.
Usage Examples: python -B -m unittest discover -s tests
Key Functions:
    WorkflowTests.setUp, replay, test_parallel_checks_in_either_order,
    test_premature_build, test_missing_owner_stop, test_unexpected_write,
    test_wrong_receipt, test_cycle, test_diagram_drift
"""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/simulating_skill_workflows.py"


# Keep each negative case independent.
class WorkflowTests(unittest.TestCase):
    """Check ordering, receipts and graph integrity."""

    # Read fresh fixtures for each test.
    def setUp(self) -> None:
        """Load baseline events and the corresponding workflow."""
        self.case = json.loads((ROOT / "assets/scenario.json").read_text())
        self.trace = json.loads((ROOT / "assets/trace.json").read_text())

    # Run the CLI as a consumer would.
    def replay(self, code: int, *flags: str) -> str:
        """Run outside the skill root and assert the expected exit code.

        Args:
            code: Expected process status.
            *flags: Extra CLI options.

        Returns:
            Combined output for assertions.
        """
        with tempfile.TemporaryDirectory() as folder:
            for name, data in (("case", self.case), ("trace", self.trace)):
                (Path(folder) / name).write_text(json.dumps(data))
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "case", "--trace", "trace", *flags],
                cwd=folder, capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, code, result.stderr + result.stdout)
            return result.stdout + result.stderr

    # Allow reordered independent checks.
    def test_parallel_checks_in_either_order(self) -> None:
        """Allow reordered independent checks."""
        self.assertIn("PASS", self.replay(0))
        events = self.trace["events"]
        events[6], events[7] = events[7], events[6]
        self.assertIn("PASS", self.replay(0))

    # Reject a build before confirmation.
    def test_premature_build(self) -> None:
        """Reject a build before confirmation."""
        events = self.trace["events"]
        events[4], events[5] = events[5], events[4]
        self.assertIn("confirm", self.replay(1))

    # Require the terminal handoff.
    def test_missing_owner_stop(self) -> None:
        """Require the terminal handoff."""
        self.trace["events"].pop()
        self.assertIn("stop", self.replay(1))

    # Reject actions outside the scenario.
    def test_unexpected_write(self) -> None:
        """Reject actions outside the scenario."""
        self.trace["events"].append(["upload", "done"])
        self.assertIn("upload", self.replay(1))

    # Bind confirmation to the right revision.
    def test_wrong_receipt(self) -> None:
        """Bind confirmation to the right revision."""
        self.trace["events"][4][1] = "confirmation_v1"
        self.assertIn("confirm", self.replay(1))

    # Reject a circular dependency.
    def test_cycle(self) -> None:
        """Reject a circular dependency."""
        self.case["steps"]["plan"]["requires"] = ["build"]
        self.assertIn("cycle", self.replay(2))

    # Detect a stale Mermaid file.
    def test_diagram_drift(self) -> None:
        """Detect a stale Mermaid file."""
        self.assertIn("diagram", self.replay(2, "--mmd", "case"))
