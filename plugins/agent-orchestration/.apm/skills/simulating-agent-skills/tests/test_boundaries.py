"""Purpose: Check evidence scope, path confinement and invalid policies.
Key Input Dependencies: Python 3.9+, test_evidence.py and test_experiment.py.
Usage Examples: python -B -m unittest discover -s tests
Key Functions: BoundaryTests.test_missing_trace, test_scope, test_escape, test_mandatory
"""
import json
import unittest

import test_evidence
import test_experiment


# Validate trust boundaries in existing fixtures with disposable input changes.
class BoundaryTests(unittest.TestCase):
    """Keep live execution and file integrity conclusions independent."""

    def test_missing_trace(self) -> None:
        """Require a trace even when all observer receipts exist."""
        fixture = test_evidence.EvidenceTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        (fixture.root / "trace.json").rename(fixture.root / "saved")
        fixture.run_check(1, "--pin", fixture.pin)

    def test_scope(self) -> None:
        """A full evidence pass cannot infer live execution or correctness."""
        fixture = test_evidence.EvidenceTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        report = json.loads(fixture.run_check(0, "--pin", fixture.pin))
        self.assertTrue(report["complete"])
        for field in ("execution", "agent_behavior", "artifact_correctness", "production_readiness"):
            self.assertIsNone(report[field])

    def test_escape(self) -> None:
        """Require all evidence within the evaluator folder."""
        fixture = test_evidence.EvidenceTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        fixture.run["bindings"]["review"] = ["../external"]
        (fixture.root / "run.json").write_text(json.dumps(fixture.run))
        fixture.run_check(2, "--seal")

    def test_mandatory(self) -> None:
        """Keep mandatory checks even with a newly pinned policy."""
        fixture = test_experiment.ExperimentTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        policy = json.loads(fixture.policy)
        policy["mandatory"] = []
        fixture.policy = json.dumps(policy).encode()
        (fixture.root / "policy.json").write_bytes(fixture.policy)
        fixture.report(2)
