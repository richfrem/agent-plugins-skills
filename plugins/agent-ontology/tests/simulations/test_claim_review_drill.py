"""
Purpose:
    Check the planted-fault drill for the claim reviewer: the faulty extraction
    passes `verify` (which is why a reviewer is needed) and the scorer tells good
    reviews from bad ones. It does not run a model.

Key Input Dependencies:
    - The building-ontologies skill scripts in this repository; pytest, PyYAML.

Usage:
    python3 -m pytest plugins/agent-ontology/tests/simulations -q
"""

import importlib.util
import json
from pathlib import Path

import pytest

DRILL = Path(__file__).resolve().parent / "building-ontologies/claim-review-planted-faults"
SCRIPTS = Path(__file__).resolve().parents[2] / ".apm/skills/building-ontologies/scripts"
INPUTS = DRILL / "inputs"
KEY = json.loads((DRILL / "answer-key.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def scorer():
    """Load the drill's scorer by path."""
    spec = importlib.util.spec_from_file_location("score_review", DRILL / "score_review.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Build a review from a verdict map.
def _review(verdicts: dict[int, str]) -> dict:
    """Return a review where unlisted claims are supported."""
    total = len(KEY["planted"]) + len(KEY["clean"])
    return {"findings": [{"claim_index": i, "verdict": verdicts.get(i, "supported"), "source_quote": ""} for i in range(total)]}


# The answer a perfect reviewer gives.
def _perfect() -> dict[int, str]:
    """Return the expected verdict for each planted fault."""
    return {int(i): fault["expected"][0] for i, fault in KEY["planted"].items()}


def test_faulty_extraction_passes_verify(monkeypatch: pytest.MonkeyPatch) -> None:
    """Quote checking alone accepts every planted fault."""
    monkeypatch.syspath_prepend(str(SCRIPTS))
    import ingest_claims
    extraction = INPUTS / "returns-procedure-md.json"
    assert ingest_claims.main(["verify", "--repo-root", str(INPUTS), "--extraction", str(extraction)]) == 0


def test_perfect_review_passes(scorer) -> None:
    """Every fault caught with the right label, and nothing else rejected."""
    result = scorer.score(_review(_perfect()), INPUTS)
    assert result["pass"] and result["caught"] == result["planted"] == 6 and not result["mislabelled"]


def test_bad_reviews_fail(scorer) -> None:
    """Approving everything, rejecting everything, inventing a quote and skipping a claim all fail."""
    assert not scorer.score(_review({}), INPUTS)["pass"]
    assert not scorer.score(_review({i: "unsupported" for i in range(9)}), INPUTS)["pass"]
    invented = _review(_perfect())
    invented["findings"][0]["source_quote"] = "This sentence is not in the procedure."
    assert not scorer.score(invented, INPUTS)["pass"]
    short = _review(_perfect())
    short["findings"].pop()
    assert not scorer.score(short, INPUTS)["pass"]


def test_edited_extraction_fails(scorer, tmp_path: Path) -> None:
    """A reviewer that changes its input is caught."""
    for item in INPUTS.iterdir():
        (tmp_path / item.name).write_bytes(item.read_bytes())
    (tmp_path / "returns-procedure-md.json").write_text("{}", encoding="utf-8")
    assert not scorer.score(_review(_perfect()), tmp_path)["pass"]
