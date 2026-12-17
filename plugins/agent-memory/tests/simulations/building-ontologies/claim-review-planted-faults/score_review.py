"""
Purpose:
    Score one claim review against the planted-fault answer key, so a rehearsal
    of the reviewer prompt has a measured result instead of an impression.

Key Input Dependencies:
    - answer-key.json and inputs/ beside this script; standard library only.

Usage:
    python3 score_review.py <review.json> --inputs <folder the reviewer worked on>

Exit codes: 0 pass, 1 fail, 2 unreadable input.
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE_NAME = "returns-procedure.md"
SUPPORTED = "supported"


# Compare quotes without caring about line breaks.
def _flat(text: str) -> str:
    """Collapse runs of whitespace."""
    return re.sub(r"\s+", " ", text).strip()


# Score a review.
def score(review: dict, inputs: Path) -> dict:
    """Return the counts and the list of reasons the review fails."""
    key = json.loads((HERE / "answer-key.json").read_text(encoding="utf-8"))
    findings = review.get("findings", [])
    total = len(key["planted"]) + len(key["clean"])
    problems = [f"input changed or missing: {name}" for name, digest in key["sha256"].items()
                if not (inputs / name).is_file() or hashlib.sha256((inputs / name).read_bytes()).hexdigest() != digest]
    if [f.get("claim_index") for f in findings] != list(range(total)):
        problems.append(f"expected one finding per claim, in order, for {total} claims")
    verdicts = {f.get("claim_index"): f.get("verdict", "") for f in findings}
    missed = [i for i in key["planted"] if verdicts.get(int(i), SUPPORTED) == SUPPORTED]
    mislabelled = [i for i, fault in key["planted"].items() if i not in missed and verdicts[int(i)] not in fault["expected"]]
    false_alarms = [i for i in key["clean"] if verdicts.get(i, SUPPORTED) != SUPPORTED]
    source = _flat((HERE / "inputs" / SOURCE_NAME).read_text(encoding="utf-8"))
    invented = [f.get("claim_index") for f in findings if _flat(f.get("source_quote", "")) not in source]
    if missed:
        problems.append(f"planted faults missed: claims {', '.join(missed)}")
    if len(false_alarms) > key["max_false_alarms"]:
        problems.append(f"too many correct claims rejected: {false_alarms}")
    if invented:
        problems.append(f"quotes not in the source: claims {invented}")
    return {"pass": not problems, "caught": len(key["planted"]) - len(missed), "planted": len(key["planted"]),
            "mislabelled": mislabelled, "false_alarms": false_alarms, "problems": problems}


# CLI entry point.
def main(argv: list[str] | None = None) -> int:
    """Print the score as JSON."""
    parser = argparse.ArgumentParser(description="Score a claim review against the planted faults.")
    parser.add_argument("review", type=Path)
    parser.add_argument("--inputs", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        result = score(json.loads(args.review.read_text(encoding="utf-8")), args.inputs)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
