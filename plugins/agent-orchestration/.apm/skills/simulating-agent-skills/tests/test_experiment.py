"""Purpose: Check paired reports against genuine file and trace changes.
Key Input Dependencies: Python 3.9+, assets/policy.json and experiment.py.
Usage Examples: python -B -m unittest discover -s tests
Key Functions: ExperimentTests.setUp, trial, report, test_veto, test_policy,
    test_unmatched, test_history, test_missing_evidence
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


# Test the consumer's command against two separately sealed observations.
class ExperimentTests(unittest.TestCase):
    """Verify hard gates and paired experiment identity."""

    # Freeze policy and independent case inputs before ratings.
    def setUp(self) -> None:
        """Arrange two comparable trials with different rewards."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.policy = (ROOT / "assets/policy.json").read_bytes()
        (self.root / "policy.json").write_bytes(self.policy)
        self.trial("baseline", 0)
        self.trial("candidate", 5)

    # The small task still requires actual evidence and a checked row.
    def trial(self, version: str, efficiency: int) -> None:
        """Write a fixed observed episode.

        Args:
            version: Version identifier.
            efficiency: Points awarded for efficiency.
        """
        path = self.root / version
        path.mkdir()
        sha = hashlib.sha256(b"evidence").hexdigest()
        (path / "input").write_bytes(b"evidence")
        (path / "output").write_bytes(b"evidence")
        case = {"scenario": "one", "steps": {"inspect": {"requires": [], "expect": "ok"}}}
        run = {"run": version, "sources": {"input": sha}, "bindings": {"inspect": ["output"]}}
        for name, data in [("scenario", case), ("run", run),
                           ("trace", {"scenario": "one", "events": [["inspect", "ok"]]})]:
            (path / (name + ".json")).write_text(json.dumps(data))
        pin = subprocess.check_output([sys.executable, "-B", str(ROOT / "scripts/evidence.py"),
                                       str(path), "--seal"], text=True).strip()
        (path / "checklist.md").write_text("- [x] 1. inspect / ok")
        (path / "inspect.json").write_text(json.dumps(
            dict(pin=pin, step="inspect", passed=True, files={"output": sha}, observation="matched")))
        scores = json.loads(self.policy)["points"]
        scores["efficiency"] = efficiency
        record = dict(experiment="demo", dataset="v1", evaluator="v1", partition="validation",
                      version=version, trial=1, model="offline", seed=None, seconds=None, cost=None,
                      pin=pin, change=version, hard_failures=[], actions={"inspect": 1},
                      scores=scores, evidence={name: "inspect" for name in scores})
        (path / "judge.json").write_text(json.dumps(record))

    # Always retain failed trial evidence in the command output.
    def report(self, status: int) -> dict:
        """Run the comparison.

        Args:
            status: Expected exit code.

        Returns:
            Structured comparison when available.
        """
        result = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/experiment.py"),
                                 "policy.json", "--digest", hashlib.sha256(self.policy).hexdigest(),
                                 "--baseline", "baseline", "--candidate", "candidate"],
                                cwd=self.root, text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, status, result.stderr + result.stdout)
        return json.loads(result.stdout) if result.stdout else {}

    def test_veto(self) -> None:
        """A perfect rubric cannot offset a changed output."""
        self.assertEqual(self.report(0)["delta"], 5)
        (self.root / "candidate/output").write_bytes(b"corrupt")
        self.assertEqual(self.report(1)["decision"], "reject")

    def test_policy(self) -> None:
        """Reject modified weights even if the schema still parses."""
        (self.root / "policy.json").write_bytes(self.policy + b" ")
        self.report(2)

    def test_unmatched(self) -> None:
        """Keep validation and final cases separate."""
        path = self.root / "candidate/judge.json"
        path.write_text(path.read_text().replace("validation", "held-out"))
        self.report(2)

    def test_history(self) -> None:
        """Preserve unknown measurements and trial evidence."""
        report = self.report(0)
        self.assertIsNone(report["candidate"]["trials"][0]["cost"])
        self.assertEqual(report["decision"], "human_review")

    def test_missing_evidence(self) -> None:
        """Reject unsupported ratings."""
        path = self.root / "candidate/judge.json"
        data = json.loads(path.read_text())
        data["evidence"]["function"] = "absent"
        path.write_text(json.dumps(data))
        self.report(2)
