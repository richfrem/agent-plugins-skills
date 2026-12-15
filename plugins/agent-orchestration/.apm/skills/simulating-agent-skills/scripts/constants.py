"""Purpose: Field names and identifier constraints for offline workflow fixtures.

Key Input Dependencies: Python 3.9+ standard library only.
Usage Examples: from constants import SCENARIO, STEPS
Key Functions: None. Exports replay fields, evidence keys, file names,
    experiment dimensions, minimum gates and matching rules.
"""

SCENARIO = "scenario"
STEPS = "steps"
REQUIRES = "requires"
EXPECT = "expect"
EVENTS = "events"
IDENTIFIER = r"[A-Za-z][A-Za-z0-9_]*"
RUN_FILE = "run.json"
CASE_FILE = "scenario.json"
TRACE_FILE = "trace.json"
LIST_FILE = "checklist.md"
RUN = "run"
SOURCES = "sources"
BINDINGS = "bindings"
PIN = "pin"
STEP = "step"
FILES = "files"
PASSED = "passed"
OBSERVATION = "observation"
DIGEST = r"[0-9a-f]{64}"
JUDGE = "judge.json"
DIMENSIONS = {"requirements", "workflow", "structure", "function", "quality",
              "regression", "efficiency", "recovery"}
CRITICAL = {"workflow", "structure", "function", "regression"}
PARTITIONS = {"development", "validation", "held-out"}
PAIR_FIELDS = ("experiment", "dataset", "evaluator", "partition", "model", "seed", "trial",
               "scenario", "workflow_hash", "sources", "bindings")
REVIEW_FIELDS = {"experiment", "dataset", "evaluator", "partition", "version", "trial",
                 "model", "seed", "seconds", "cost", "pin", "change", "hard_failures",
                 "actions", "scores", "evidence"}
