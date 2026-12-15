"""Purpose: Exercise checkpoint and evidence checks in disposable folders.
Key Input Dependencies: Python 3.9+, the replay CLI and evidence.py.
Usage Examples: python -B -m unittest discover -s tests
Key Functions: EvidenceTests.setUp, run_check, test_resume, test_stale,
    test_recovery, test_contract, test_operations
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/evidence.py"


# Use real on-disk bytes so a matching trace alone cannot pass.
class EvidenceTests(unittest.TestCase):
    """Test negative controls independently of domain tooling."""

    # Set up a frozen two-stage workflow and independent observations.
    def setUp(self) -> None:
        """Build a valid run from fixed observations."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.events = [["review", "confirmed"], ["check", "valid"]]
        self.rows = ["- [x] 1. review / confirmed", "- [x] 2. check / valid"]
        self.steps = {"review": {"requires": [], "expect": "confirmed"},
                      "check": {"requires": ["review"], "expect": "valid"}}
        self.case = {"scenario": "edit", "steps": self.steps}
        self.run = {"run": "trial1", "sources": {"original": hashlib.sha256(b"a").hexdigest()},
                    "bindings": {"review": ["plan"], "check": ["output"]}}
        for name in ("original", "plan", "output"):
            (self.root / name).write_bytes(b"a")
        for name, data in [("scenario.json", self.case), ("run.json", self.run),
                           ("trace.json", {"scenario": "edit", "events": self.events})]:
            (self.root / name).write_text(json.dumps(data))
        (self.root / "checklist.md").write_text("\n".join(self.rows))
        self.pin = self.run_check(0, "--seal").strip()
        for step, name in [("review", "plan"), ("check", "output")]:
            receipt = {"pin": self.pin, "step": step, "passed": True,
                       "files": {name: hashlib.sha256(b"a").hexdigest()}, "observation": "inspected"}
            (self.root / (step + ".json")).write_text(json.dumps(receipt))

    # Keep the same CLI boundary as a consumer.
    def run_check(self, status: int, *args: str) -> str:
        """Check the command status.

        Args:
            status: Expected exit code.
            *args: Options for this run.

        Returns:
            Standard output.
        """
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), str(self.root), *args],
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, status, result.stderr + result.stdout)
        return result.stdout

    def test_resume(self) -> None:
        """An interrupted run may resume only with a valid prefix."""
        trace = self.root / "trace.json"
        full = trace.read_bytes()
        trace.write_text(json.dumps({"scenario": "edit", "events": self.events[:1]}))
        self.run_check(1, "--pin", self.pin)
        self.assertIn("check", self.run_check(0, "--pin", self.pin, "--checkpoint"))
        (self.root / "plan").write_bytes(b"revision")
        self.run_check(1, "--pin", self.pin, "--checkpoint")
        (self.root / "plan").write_bytes(b"a")
        trace.write_bytes(full)
        self.run_check(0, "--pin", self.pin)

    def test_stale(self) -> None:
        """Change the original, approval subject and output one at a time."""
        for name in ("original", "plan", "output"):
            path = self.root / name
            path.write_bytes(b"changed")
            self.run_check(1, "--pin", self.pin)
            path.write_bytes(b"a")

    def test_recovery(self) -> None:
        """Missing, stale and failed receipts must block completion."""
        path = self.root / "check.json"
        original = path.read_bytes()
        path.rename(self.root / "backup")
        self.run_check(1, "--pin", self.pin)
        for change in [{"pin": "old"}, {"passed": False}, {"files": {}}]:
            path.write_text(json.dumps({**json.loads(original), **change}))
            self.run_check(1, "--pin", self.pin)
        path.write_bytes(original)
        self.run_check(0, "--pin", self.pin)
        (self.root / "checklist.md").write_text("")
        self.run_check(1, "--pin", self.pin)

    def test_contract(self) -> None:
        """Reject drift and unknown dependencies."""
        path = self.root / "scenario.json"
        path.write_text(json.dumps(self.case, indent=2))
        self.run_check(1, "--pin", self.pin)
        self.steps["check"]["requires"] = ["missing"]
        path.write_text(json.dumps(self.case))
        self.run_check(2, "--seal")

    def test_operations(self) -> None:
        """Duplicate and unauthorized events are hard failures."""
        for extra in (self.events[0], ["publish", "attempt"]):
            (self.root / "trace.json").write_text(json.dumps(
                {"scenario": "edit", "events": self.events + [extra]}))
            self.run_check(1, "--pin", self.pin)
