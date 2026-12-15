"""Purpose: Verify offline receipts against an externally retained run digest.
Key Input Dependencies: Python 3.9+, constants.py, simulating_skill_workflows.py,
    run.json, scenario.json, trace.json, checklist.md and per-step receipts.
Usage Examples: python scripts/evidence.py scratch --seal
    python scripts/evidence.py scratch --pin HEX [--checkpoint]
Key Functions: read_json, digest, local, validate_bindings, contract, check_files, receipt, valid_note,
    assess, finish, main
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

from constants import (BINDINGS, CASE_FILE, DIGEST, EVENTS, FILES, LIST_FILE, JUDGE,
                       OBSERVATION, PASSED, PIN, REQUIRES, RUN, RUN_FILE, SOURCES,
                       STEP, STEPS, TRACE_FILE)
from simulating_skill_workflows import check_id, checklist, load, plan, replay, unique_fields


# Enforce one value per key in all observer data.
def read_json(path: Path) -> dict:
    """Read a JSON object.

    Args:
        path: Evidence file.

    Returns:
        Unambiguous object.
    """
    data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields)
    if not isinstance(data, dict):
        raise ValueError(f"object required in {path.name}")
    return data


# Stream large originals without retaining document contents.
def digest(path: Path) -> str:
    """Hash a file.

    Args:
        path: Existing artifact.

    Returns:
        SHA-256 hex digest.
    """
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            result.update(chunk)
    return result.hexdigest()


# Reject escaped and absolute paths, including links outside the run.
def local(root: Path, name: str) -> Path:
    """Resolve a run-local file.

    Args:
        root: Run folder.
        name: Relative artifact name.

    Returns:
        Confined path.
    """
    if not isinstance(name, str) or not name or Path(name).anchor or ":" in name:
        raise ValueError("expected a relative file")
    path = (root / name).resolve()
    path.relative_to(root.resolve())
    return path


# Validate the receipt map before reading any observer files.
def validate_bindings(root: Path, run: dict, case: dict) -> None:
    """Require one nonempty binding per stage.

    Args:
        root: Run directory.
        run: Frozen binding map.
        case: Workflow definition.
    """
    if not isinstance(run[BINDINGS], dict) or set(run[BINDINGS]) != set(case[STEPS]):
        raise ValueError("bind every step")
    for step, names in run[BINDINGS].items():
        if step.lower() + ".json" in (RUN_FILE, CASE_FILE, TRACE_FILE, JUDGE):
            raise ValueError("reserved receipt name")
        if not isinstance(names, list) or not names:
            raise ValueError("each gate needs evidence")
        for name in names:
            local(root, name)
        if len(set(names)) != len(names):
            raise ValueError("duplicate artifact")


# Pin all stage bindings and the original inputs before dispatch.
def contract(root: Path) -> tuple:
    """Validate workflow and receipt requirements.

    Args:
        root: Observer folder.

    Returns:
        Case, run, dependency groups and contract digest.
    """
    case = load(local(root, CASE_FILE), STEPS)
    groups = plan(case[STEPS])
    if len(set(map(str.casefold, case[STEPS]))) != len(case[STEPS]):
        raise ValueError("ambiguous receipt names")
    run = read_json(local(root, RUN_FILE))
    if set(run) != {RUN, SOURCES, BINDINGS}:
        raise ValueError("expected run, sources and bindings")
    check_id(run[RUN])
    if not isinstance(run[SOURCES], dict) or not run[SOURCES]:
        raise ValueError("original source hashes required")
    for name, value in run[SOURCES].items():
        local(root, name)
        if not isinstance(value, str) or not re.fullmatch(DIGEST, value):
            raise ValueError("invalid source hash")
    validate_bindings(root, run, case)
    hashes = digest(root / CASE_FILE) + digest(root / RUN_FILE)
    return case, run, groups, hashlib.sha256(hashes.encode()).hexdigest()


# Re-read current bytes instead of trusting reported file names.
def check_files(root: Path, claims: dict) -> str:
    """Compare observed file hashes.

    Args:
        root: Run folder.
        claims: Relative path to expected hash.

    Returns:
        First missing, empty or changed file, if any.
    """
    for name, expected in claims.items():
        path = local(root, name)
        if not path.is_file() or not path.stat().st_size or digest(path) != expected:
            return f"missing, empty or changed artifact {name}"
    return ""


# Exclude empty and non-text observations.
def valid_note(note: object) -> bool:
    """Check human-readable evidence.

    Args:
        note: Observer statement.

    Returns:
        True for nonblank text.
    """
    return isinstance(note, str) and bool(note.strip())


# Validate the observer's decision for this exact run and artifact set.
def receipt(root: Path, pin: str, step: str, names: list) -> str:
    """Check one stage receipt.

    Args:
        root: Run folder.
        pin: Frozen digest.
        step: Observed gate.
        names: Required artifact names.

    Returns:
        Failure message or empty string.
    """
    path = local(root, step + ".json")
    if not path.is_file():
        return f"missing receipt {step}"
    record = read_json(path)
    if record.get(PIN) != pin or record.get(STEP) != step:
        return f"stale receipt {step}"
    if record.get(PASSED) is not True or not valid_note(record.get(OBSERVATION)):
        return f"unverified step {step}"
    files = record.get(FILES)
    if not isinstance(files, dict) or set(files) != set(names):
        return f"incomplete evidence {step}"
    return check_files(root, files)


# Check prefixes before continuing and all mandatory gates at completion.
def assess(root: Path, pin: str, checkpoint: bool = False) -> dict:
    """Collect scoped findings without executing any target.

    Args:
        root: Observer folder.
        pin: Previously saved digest.
        checkpoint: Permit partial progress.

    Returns:
        Explicit findings and any ready steps.
    """
    case, run, groups, actual = contract(root)
    result = {"contract": actual == pin, "trace": None, "execution": None,
              "artifact_correctness": None, "artifact_integrity": None, "agent_behavior": None, "production_readiness": None,
              "checkpoint": checkpoint, "complete": False, "ready": [], "failure": ""}
    if actual != pin:
        return dict(result, failure="contract changed")
    trace_path = local(root, TRACE_FILE)
    if not trace_path.is_file():
        return dict(result, failure="missing trace")
    trace = load(trace_path, EVENTS)
    problem = replay(case, trace, prefix=checkpoint)
    result["trace"] = not problem
    if problem:
        return dict(result, failure=problem)
    seen = [event[0] for event in trace[EVENTS]]
    problem = check_files(root, run[SOURCES])
    for step in seen:
        problem = problem or receipt(root, pin, step, run[BINDINGS][step])
    result["artifact_integrity"] = not problem
    if problem:
        return dict(result, failure=problem)
    return finish(root, result, case, groups, seen)


# A prefix is never a completed checklist.
def finish(root: Path, result: dict, case: dict, groups: list, seen: list) -> dict:
    """Report eligible actions or validate completion.

    Args:
        root: Trial folder.
        result: Findings so far.
        case: Workflow contract.
        groups: Dependency groups.
        seen: Receipt-verified steps.

    Returns:
        Scoped replay result.
    """
    if result["checkpoint"]:
        result["ready"] = [key for key, rule in case[STEPS].items()
                           if key not in seen and set(rule[REQUIRES]).issubset(seen)]
        return result
    path = local(root, LIST_FILE)
    if not path.is_file() or path.read_text(encoding="utf-8-sig").rstrip() != checklist(case[STEPS], groups, True):
        return dict(result, failure="missing or altered checklist")
    return dict(result, complete=True)


# Never issue a production verdict from this command.
def main() -> int:
    """Run the verifier.

    Returns:
        Zero for requested check, one for divergence or two for input error.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--seal", action="store_true")
    action.add_argument("--pin")
    parser.add_argument("--checkpoint", action="store_true")
    args = parser.parse_args()
    try:
        if args.seal:
            if args.checkpoint:
                raise ValueError("checkpoint needs a pin")
            _, run, _, pin = contract(args.root)
            problem = check_files(args.root, run[SOURCES])
            print(problem or pin)
            return int(bool(problem))
        if not re.fullmatch(DIGEST, args.pin):
            raise ValueError("invalid digest")
        report = assess(args.root, args.pin, args.checkpoint)
        print(json.dumps(report))
        return int(bool(report["failure"]))
    except (ValueError, OSError) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
