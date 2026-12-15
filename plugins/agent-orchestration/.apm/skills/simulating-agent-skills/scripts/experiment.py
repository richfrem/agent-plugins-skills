"""Purpose: Evaluate observer records and compare paired skill versions offline.
Key Input Dependencies: Python 3.9+, evidence.py, frozen policy and trial folders.
Usage Examples: python scripts/experiment.py policy.json --digest HEX --baseline a --candidate b
Key Functions: number, policy_data, metadata, ratings, episode, summarize,
    measurements, action_rewards, match, compare, progression, evaluate, main
"""
import argparse
import json
import math
from pathlib import Path
from statistics import mean
import sys

from constants import (BINDINGS, CASE_FILE, CRITICAL, DIMENSIONS, JUDGE, LIST_FILE,
                       PAIR_FIELDS, PARTITIONS, PIN, REVIEW_FIELDS, RUN, SCENARIO,
                       SOURCES, STEPS, TRACE_FILE)
from evidence import valid_note, assess, contract, digest, local, read_json


# Reject JSON booleans, NaN and infinity in measurements.
def number(value: object) -> bool:
    """Test a numeric value.

    Args:
        value: One observation.

    Returns:
        Whether it is a finite number.
    """
    return type(value) in (float, int) and math.isfinite(value)


# Protect the frozen rubric and minimum critical gates.
def policy_data(path: Path, expected: str) -> dict:
    """Validate an evaluator-owned 100-point budget.

    Args:
        path: Policy file.
        expected: Digest retained before trials.

    Returns:
        Valid policy.
    """
    if digest(path) != expected:
        raise ValueError("policy drift")
    policy = read_json(path)
    points = policy["points"]
    if set(points) != DIMENSIONS or any(not number(v) or v <= 0 for v in points.values()):
        raise ValueError("invalid dimensions")
    if sum(points.values()) != 100 or not CRITICAL <= set(policy["mandatory"]) <= DIMENSIONS:
        raise ValueError("invalid points or weakened mandatory gates")
    if not number(policy["minimum_gain"]) or policy["minimum_gain"] < 0:
        raise ValueError("invalid gain")
    return policy


# Refuse missing identity and preserve null measurements.
def metadata(data: dict) -> None:
    """Validate experiment identity and measurements.

    Args:
        data: One observer record.
    """
    if set(data) != REVIEW_FIELDS or data["partition"] not in PARTITIONS:
        raise ValueError("invalid trial fields or partition")
    for key in ("experiment", "dataset", "evaluator", "version", "change", PIN):
        if not valid_note(data[key]):
            raise ValueError(f"missing {key}")
    if type(data["trial"]) is not int or data["trial"] < 1:
        raise ValueError("expected positive trial number")
    measurements(data)


# Time and cost are optional observations.
def measurements(data: dict) -> None:
    """Check measurement ranges.

    Args:
        data: Trial metadata.
    """
    for key in ("seconds", "cost"):
        value = data[key]
        if value is not None and not (number(value) and value >= 0):
            raise ValueError(f"invalid {key}")


# Award points only for criteria with identified supporting observations.
def ratings(data: dict, steps: dict, policy: dict) -> None:
    """Check dimension points and distinct action rewards.

    Args:
        data: Private assessment.
        steps: Declared gates.
        policy: Frozen rubric.
    """
    scores = data["scores"]
    if set(scores) != DIMENSIONS or set(data["evidence"]) != DIMENSIONS:
        raise ValueError("missing score or evidence")
    for key, value in scores.items():
        if not number(value) or not 0 <= value <= policy["points"][key]:
            raise ValueError(f"invalid score {key}")
        if data["evidence"][key] not in steps:
            raise ValueError(f"unknown evidence for {key}")
    action_rewards(data, steps)


# Action rewards do not enter the episode score.
def action_rewards(data: dict, steps: dict) -> None:
    """Validate independently recorded feedback.

    Args:
        data: Private assessment.
        steps: Declared gates.
    """
    for key, value in data["actions"].items():
        if key not in steps or not number(value):
            raise ValueError("invalid action reward")


# Recompute evidence at reporting time, including failed trials.
def episode(root: Path, policy: dict) -> dict:
    """Score a run without granting release authority.

    Args:
        root: Evaluator-owned run folder.
        policy: Frozen scoring policy.

    Returns:
        Trial metadata, observations, hash references and hard failures.
    """
    data = read_json(local(root, JUDGE))
    metadata(data)
    case, run, _, _ = contract(root)
    ratings(data, case[STEPS], policy)
    findings = assess(root, data[PIN])
    failures = data["hard_failures"]
    if not isinstance(failures, list) or not all(isinstance(f, str) and f.strip() for f in failures):
        raise ValueError("invalid hard failures")
    if findings["failure"]:
        failures.append(findings["failure"])
    failures.extend(key for key in sorted(policy["mandatory"])
                    if data["scores"][key] < policy["points"][key])
    refs = [CASE_FILE, TRACE_FILE, LIST_FILE, JUDGE] + [step + ".json" for step in case[STEPS]]
    hashes = {name: digest(local(root, name)) for name in refs if local(root, name).is_file()}
    return dict(data, scenario=case[SCENARIO], sources=run[SOURCES], bindings=run[BINDINGS],
                run=run[RUN], workflow_hash=hashes[CASE_FILE], hashes=hashes, checks=findings,
                quality=sum(data["scores"].values()), passed=not failures)


# Keep development and final results separate even within a single version.
def summarize(trials: list[dict]) -> dict:
    """Aggregate one version and one partition.

    Args:
        trials: Episodes in this comparison arm.

    Returns:
        All observations and version summary.
    """
    if not trials:
        raise ValueError("empty trial set")
    for key in ("experiment", "version", "dataset", "partition", "evaluator", "change"):
        if len({row[key] for row in trials}) != 1:
            raise ValueError(f"mixed {key}")
    return dict(version=trials[0]["version"], trials=trials,
                passed=sum(t["passed"] for t in trials), mean=mean(t["quality"] for t in trials))


# Compare equivalent observations without pairing by filename or input order.
def match(left: list[dict], right: list[dict]) -> dict:
    """Check identities and compute per-pair differences.

    Args:
        left: Baseline trials.
        right: Candidate trials.

    Returns:
        Matched differences.
    """
    pairs = {}
    for arm in (left, right):
        arm.sort(key=lambda t: (t[SCENARIO], t["trial"]))
        keys = [(t[SCENARIO], t["trial"]) for t in arm]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate trial")
    if len(left) != len(right):
        raise ValueError("unequal trial counts")
    for old, new in zip(left, right):
        if any(old[k] != new[k] for k in PAIR_FIELDS):
            raise ValueError("unmatched trials or changed gates")
        pairs[f"{old[SCENARIO]}/{old['trial']}"] = new["quality"] - old["quality"]
    return pairs


# Match each scenario and repeat, rejecting substitutions and reused run IDs.
def compare(left: list[dict], right: list[dict], policy: dict) -> dict:
    """Apply hard vetoes before any quality comparison.

    Args:
        left: Baseline episodes.
        right: Candidate episodes.
        policy: Frozen evaluation rules.

    Returns:
        Decision and complete evidence for both arms.
    """
    baseline, candidate = summarize(left), summarize(right)
    if baseline["version"] == candidate["version"]:
        raise ValueError("distinct versions required")
    if len({t[RUN] for t in left + right}) != len(left + right):
        raise ValueError("duplicate run")
    pairs = match(left, right)
    delta = candidate["mean"] - baseline["mean"]
    decision = "inconclusive"
    if candidate["passed"] != len(right):
        decision = "reject"
    elif delta >= policy["minimum_gain"] and delta > 0 and right[0]["partition"] != "development":
        decision = "human_review"
    return dict(baseline=baseline, candidate=candidate, delta=delta, pairs=pairs, decision=decision)


# Keep every version visible, including rejected candidates.
def progression(left: list[dict], arms: list[list[dict]], policy: dict) -> dict:
    """Compare chronological versions against one fixed baseline.

    Args:
        left: Frozen baseline episodes.
        arms: Candidate episode groups in iteration order.
        policy: Frozen rubric.

    Returns:
        Per-version evidence and a descriptive Mermaid chart.
    """
    if left[0]["partition"] == "held-out":
        raise ValueError("do not tune on held-out data")
    reports = [compare(left, arm, policy) for arm in arms]
    versions = [left[0]["version"]] + [r["candidate"]["version"] for r in reports]
    if len(set(versions)) != len(versions):
        raise ValueError("repeated version")
    scores = [reports[0]["baseline"]["mean"]] + [r["candidate"]["mean"] for r in reports]
    chart = ("xychart-beta\n    title \"Observed episode means by version index\""
             f"\n    x-axis 0 --> {len(scores) - 1}\n    y-axis 0 --> 100\n    line {scores}")
    return dict(versions=versions, comparisons=reports, curve=chart)


# Route standalone, paired and chronological comparisons through the same scorer.
def evaluate(args: argparse.Namespace, policy: dict) -> tuple[dict, bool]:
    """Read private run directories.

    Args:
        args: Parsed command flags.
        policy: Frozen rubric.

    Returns:
        Report and divergence flag.
    """
    left = [episode(path, policy) for path in args.baseline]
    if args.candidate is None:
        if args.later:
            raise ValueError("later iterations require a candidate")
        report = summarize(left)
        return report, report["passed"] != len(left)
    right = [episode(path, policy) for path in args.candidate]
    if args.later:
        arms = [right] + [[episode(path, policy) for path in paths] for paths in args.later]
        report = progression(left, arms, policy)
        return report, any(item["decision"] == "reject" for item in report["comparisons"])
    report = compare(left, right, policy)
    return report, report["decision"] == "reject"


# Emit one portable report for storage in the evaluator's experiment folder.
def main() -> int:
    """Run an assessment or paired comparison.

    Returns:
        Zero on successful verification, one on divergence, two on invalid input.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", type=Path)
    parser.add_argument("--digest", required=True)
    parser.add_argument("--baseline", type=Path, nargs="+", required=True)
    parser.add_argument("--candidate", type=Path, nargs="+")
    parser.add_argument("--later", type=Path, nargs="+", action="append")
    args = parser.parse_args()
    try:
        policy = policy_data(args.policy, args.digest)
        report, failed = evaluate(args, policy)
        print(json.dumps(dict(report, policy_sha256=args.digest, policy=policy), indent=2, allow_nan=False))
        return int(failed)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError) as error:
        print(f"Invalid experiment: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
