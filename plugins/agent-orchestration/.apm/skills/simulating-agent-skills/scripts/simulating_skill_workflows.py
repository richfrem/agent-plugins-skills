"""Purpose: Plan an offline skill rehearsal or replay a recorded trace. No tool execution.

Key Input Dependencies:
    Python 3.9+ standard library, constants.py, scenario JSON and optional trace or Mermaid.
Usage Examples:
    python scripts/simulating_skill_workflows.py assets/scenario.json --trace assets/trace.json
    python scripts/simulating_skill_workflows.py assets/scenario.json --render
Key Functions:
    unique_fields, load, check_id, dependencies, plan, diagram, parse_event, replay,
    checklist, verify, main
Output:
    Checklist, Mermaid or verdict on stdout. Exit 0 success, 1 divergence, 2 input error.
"""

import argparse
from graphlib import CycleError, TopologicalSorter
import json
from pathlib import Path
import re
import sys

from constants import EVENTS, EXPECT, IDENTIFIER, REQUIRES, SCENARIO, STEPS


# Protect against silent key replacement.
def unique_fields(pairs: list[tuple]) -> dict:
    """Reject duplicate JSON keys before they can hide a gate.

    Args:
        pairs: JSON object entries.

    Returns:
        A mapping with unique keys.
    """
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result


# Keep the evaluator inputs separate.
def load(path: Path, field: str) -> dict:
    """Read a strictly shaped scenario or trace.

    Args:
        path: Input file.
        field: Required payload key.

    Returns:
        Parsed envelope.
    """
    data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields)
    if not isinstance(data, dict) or set(data) != {SCENARIO, field}:
        raise ValueError(f"expected scenario and {field}")
    check_id(data[SCENARIO])
    return data


# Keep fixture labels safe to render.
def check_id(value: object) -> None:
    """Limit labels to portable identifiers.

    Args:
        value: Candidate label.

    Raises:
        ValueError: If the label is invalid.
    """
    if not isinstance(value, str) or not re.fullmatch(IDENTIFIER, value):
        raise ValueError(f"invalid identifier: {value!r}")


# Separate malformed gate definitions from cyclic dependencies.
def dependencies(name: str, step: dict, steps: dict) -> list[str]:
    """Validate one gate.

    Args:
        name: Gate identifier.
        step: Gate definition.
        steps: All declared gates.

    Returns:
        Required predecessor identifiers.
    """
    check_id(name)
    if not isinstance(step, dict) or set(step) != {REQUIRES, EXPECT}:
        raise ValueError(f"{name}: expected requires and expect")
    check_id(step[EXPECT])
    deps = step[REQUIRES]
    if not isinstance(deps, list):
        raise ValueError(f"{name}: requires must be a list")
    for dep in deps:
        check_id(dep)
        if dep not in steps:
            raise ValueError(f"{name}: unknown dependency {dep}")
    if len(set(deps)) != len(deps):
        raise ValueError(f"{name}: duplicate dependency")
    return deps


# Validate all dependencies before emitting a checklist.
def plan(steps: dict) -> list[tuple[str, ...]]:
    """Return ready groups after checking dependencies and rejecting cycles.

    Args:
        steps: Required gates by identifier.

    Returns:
        Groups that can each run concurrently.
    """
    if not isinstance(steps, dict) or not steps:
        raise ValueError("steps must be a nonempty object")
    graph = TopologicalSorter()
    for name, step in steps.items():
        deps = dependencies(name, step, steps)
        graph.add(name, *deps)
    try:
        graph.prepare()
    except CycleError as error:
        raise ValueError(f"cycle: {error.args[1]}") from error
    groups = []
    while graph.is_active():
        ready = graph.get_ready()
        groups.append(ready)
        graph.done(*ready)
    return groups


# Derive the diagram from the same rules as replay.
def diagram(steps: dict) -> str:
    """Generate the canonical Mermaid view including isolated nodes.

    Args:
        steps: Validated gates.

    Returns:
        Mermaid flowchart source.
    """
    lines = ["flowchart TD"]
    for name, step in steps.items():
        lines.append(f'    n_{name}["{name} / {step[EXPECT]}"]')
        for dep in step[REQUIRES]:
            lines.append(f"    n_{dep} --> n_{name}")
    return "\n".join(lines)


# Validate observation syntax independently of the expected outcome.
def parse_event(event: object) -> tuple[str, str]:
    """Read an observed step and result.

    Args:
        event: One entry from the trace.

    Returns:
        Validated identifiers.
    """
    if not isinstance(event, list) or len(event) != 2:
        raise ValueError("each event needs a step and an observation")
    name, observation = event
    check_id(name)
    check_id(observation)
    return name, observation


# Accept any topological order and require exact observations.
def replay(case: dict, trace: dict, *, prefix: bool = False) -> str:
    """Return the first divergence, or an empty string for complete evidence.

    Args:
        case: Validated scenario.
        trace: Observer event log.
        prefix: Allow an incomplete checkpoint for resume only.

    Returns:
        First failure message or an empty string.
    """
    if trace[SCENARIO] != case[SCENARIO]:
        raise ValueError("scenario mismatch")
    steps = case[STEPS]
    events = trace[EVENTS]
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    seen = set()
    for event in events:
        name, observation = parse_event(event)
        if name not in steps or name in seen:
            return f"unexpected or repeated step {name}"
        missing = sorted(set(steps[name][REQUIRES]) - seen)
        if missing:
            return f"{name} requires {missing}"
        if observation != steps[name][EXPECT]:
            return f"{name}: observed {observation}, expected {steps[name][EXPECT]}"
        seen.add(name)
    missing = sorted(set(steps) - seen)
    return f"missing {missing}" if missing and not prefix else ""


# Generate and validate the same ordered list of required rows.
def checklist(steps: dict, groups: list[tuple[str, ...]], checked: bool) -> str:
    """Format a canonical checklist.

    Args:
        steps: Validated gates.
        groups: Dependency layers.
        checked: Whether every row must be marked complete.

    Returns:
        Markdown list with one row per gate.
    """
    mark = "x" if checked else " "
    return "\n".join(
        f"- [{mark}] {index}. {name} / {steps[name][EXPECT]}"
        for index, group in enumerate(groups, 1) for name in group
    )


# Never accept checkbox state as a substitute for observed events.
def verify(case: dict, groups: list[tuple[str, ...]], args: argparse.Namespace) -> int:
    """Check evidence and optional completed checklist together.

    Args:
        case: Scenario under review.
        groups: Validated execution layers.
        args: Trace and optional checklist paths.

    Returns:
        Zero for complete matching evidence, one for divergence.
    """
    problem = replay(case, load(args.trace, EVENTS))
    if not problem and args.checklist:
        actual = args.checklist.read_text(encoding="utf-8-sig").rstrip()
        if actual != checklist(case[STEPS], groups, True):
            problem = "incomplete or altered checklist"
    print(case[SCENARIO], f"FAIL {problem}" if problem else "PASS")
    if not problem:
        print("Recorded workflow only. Execution and output correctness remain unverified.", file=sys.stderr)
    return int(bool(problem))


# Keep CLI output suitable for redirection.
def main() -> int:
    """Print a checklist, render a diagram or verify a trace.

    Returns:
        Exit status for the selected operation.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path)
    parser.add_argument("--mmd", type=Path, help="check an existing generated diagram")
    parser.add_argument("--checklist", type=Path, help="require all generated rows checked")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--trace", type=Path, help="replay observed events")
    mode.add_argument("--render", action="store_true", help="print Mermaid")
    args = parser.parse_args()
    if args.checklist and not args.trace:
        parser.error("--checklist requires --trace")
    try:
        case = load(args.scenario, STEPS)
        steps = case[STEPS]
        groups = plan(steps)
        view = diagram(steps)
        if args.mmd and args.mmd.read_text(encoding="utf-8-sig").strip() != view:
            raise ValueError("diagram differs from scenario")
        if args.trace:
            return verify(case, groups, args)
        print(view if args.render else checklist(steps, groups, False))
        return 0
    except (ValueError, OSError) as error:
        print(f"Invalid input: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
