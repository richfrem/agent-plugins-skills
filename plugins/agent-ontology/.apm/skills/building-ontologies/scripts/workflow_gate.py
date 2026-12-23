#!/usr/bin/env python3
"""
Purpose:
    Plan one bounded ingestion or modeling wave as a dependency graph, and
    record a receipt for each finished step. A receipt binds the files that
    were observed, the pinned sources and the prerequisite receipts by SHA-256,
    so a skipped, out-of-order or out-of-date step is refused.

    Receipts prove order and file identity. They do not prove that a file's
    content is right or who approved it; read the files and ask the user.

    `finalize` runs every step after a merge in one call, wave or no wave.

Key Input Dependencies:
    - Python standard library; `finalize` also needs PyYAML and the scripts in FINALIZE_STEPS.
    - constants.py in this folder (the wave definitions).

Usage:
    python3 workflow_gate.py init --area-dir <area> --mode docs --sources manual.md wiki.md
    python3 workflow_gate.py record --area-dir <area> --step scope --artifact scope.md --observation "User approved both files"
    python3 workflow_gate.py status --area-dir <area> [--json]
    python3 workflow_gate.py verify --area-dir <area>
    python3 workflow_gate.py init --area-dir <area> --mode docs --sources manual.md wiki.md --reconfirm
    python3 workflow_gate.py init --area-dir <area> --mode code --sources map.json --replace
    python3 workflow_gate.py finalize --manifest <area>/ontology-area.yaml [--json] [--no-wave]

Index:
    GateError                          refused operation (exit 1)
    StateError                         missing or unreadable wave state (exit 2)
    file_digest, object_digest         SHA-256 of a file or of canonical JSON
    plan_layers                        topological layers; rejects cycles and unknown steps
    mode_steps                         built-in step list for one mode
    area_path                          resolve an "@key" or relative path in the area
    stored_path                        path as saved in the state (relative to the area)
    load_state, save_state             read and atomically write the wave state
    _write_atomic                      replace a text file in one step
    _receipt_digest                    identify a receipt by what it binds
    evaluate                           compute passed, stale and ready steps from disk
    _step_problem                      why one receipt no longer holds, if it does not
    render_checklist                   canonical Markdown checklist
    pin_sources                        hash the sources of a new wave
    init_wave                          start, re-confirm or replace a wave
    _check_authority_roles             refuse policy claims in a secondary wave
    record_step                        write one receipt
    verify_wave                        list every reason a wave is not complete
    blocked_reason                     point-of-action check used by merge and export
    _finalize_wave                     decide whether finalize records receipts, or refuse
    _run_script                        call one skill script in this process
    finalize_area                      kinds, titles, validation, audits and export after a merge
    _finalize_failure                  summary of a run that stopped early
    _format_status                     text summary of the status
    build_parser, main                 command line interface
"""

import argparse
import contextlib
import hashlib
import importlib
import io
import json
import os
import re
import sys
from datetime import datetime, timezone
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from typing import Any

from area_checklist import REPORT_KEY, record
from area_design import check_manifest, repository_root
from constants import (
    AUTHORITY_GATE_STEP,
    EXIT_ERRORS,
    EXIT_OK,
    EXIT_UNREADABLE,
    EXPORT_CLASSIFICATIONS,
    SECONDARY_AUTHORITY_ROLES,
    VERIFY_STEP,
    WAVE_ARCHIVE_DIR,
    WAVE_CHECKLIST_FILE,
    WAVE_MODE_COLD_START,
    WAVE_MODES,
    WAVE_SCHEMA_VERSION,
    WAVE_STATE_FILE,
)

MANIFEST_FILENAME = "ontology-area.yaml"
DEFAULT_AREA_PATHS = {
    "ontology": "ontology.yaml", "sources": "sources.yaml", "assertions": "assertions.json",
    "graph": "report/ontology.graph.json", "report": "report/index.html",
}
# Steps that `finalize` runs and, inside a wave, records.
FINALIZE_STEPS = ("kinds_titles", "validate", "audit_graph", "audit_relationships", "export")


class GateError(Exception):
    """The gate refuses the operation."""


class FinalizeError(Exception):
    """A finalize step failed; the steps after it did not run."""

    # Keep the step and its details for the summary.
    def __init__(self, step: str, details: Any) -> None:
        """Remember which step failed and why."""
        super().__init__(f"{step}: {details}")
        self.step, self.details = step, details


class StateError(Exception):
    """The wave state is missing, unreadable or not one this version understands."""


# Hash a file's bytes.
def file_digest(path: Path) -> str:
    """Return the SHA-256 hex digest of `path`."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


# Hash a JSON value in one canonical form.
def object_digest(value: Any) -> str:
    """Return the SHA-256 hex digest of `value` as sorted compact JSON."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


# Validate a dependency map and group it into layers.
def plan_layers(requires: dict[str, list[str]]) -> list[list[str]]:
    """Return steps grouped by dependency layer; raise ValueError on a cycle or unknown prerequisite."""
    for step, deps in requires.items():
        for dep in deps:
            if dep not in requires:
                raise ValueError(f"step '{step}' has unknown prerequisite '{dep}'")
    sorter = TopologicalSorter(requires)
    try:
        sorter.prepare()
    except CycleError as exc:
        raise ValueError(f"steps form a cycle: {' -> '.join(exc.args[1])}") from exc
    layers: list[list[str]] = []
    order = list(requires)
    while sorter.is_active():
        ready = sorted(sorter.get_ready(), key=order.index)
        layers.append(ready)
        sorter.done(*ready)
    return layers


# Expand one built-in mode.
def mode_steps(mode: str) -> dict[str, dict[str, Any]]:
    """Return {step id: {requires, files, task}} for `mode` in declared order."""
    if mode not in WAVE_MODES:
        raise StateError(f"unknown wave mode '{mode}'")
    return {sid: {"requires": list(req), "files": list(files), "task": task} for sid, req, files, task in WAVE_MODES[mode]}


# Resolve a required file named in a wave definition.
def area_path(area: Path, name: str) -> Path:
    """Return the path for `name`; "@key" reads `paths.<key>` from the area manifest."""
    if not name.startswith("@"):
        return area / name
    key = name[1:]
    manifest = area / MANIFEST_FILENAME
    if manifest.is_file():
        block = re.search(r"^paths:[ \t]*\n((?:[ \t]+.*\n?)+)", manifest.read_text(encoding="utf-8"), re.M)
        match = re.search(rf"^[ \t]+{re.escape(key)}:[ \t]*(.+?)[ \t]*$", block.group(1), re.M) if block else None
        if match:
            return area / match.group(1).strip("'\"")
    return area / DEFAULT_AREA_PATHS[key]


# Save paths so that the area and its inputs can move together.
def stored_path(area: Path, path: Path) -> str:
    """Return `path` relative to `area` in POSIX form (absolute when on another drive)."""
    try:
        return Path(os.path.relpath(path.resolve(), area.resolve())).as_posix()
    except ValueError:
        return path.resolve().as_posix()


# Read the wave state and refuse one whose steps were altered.
def load_state(area: Path) -> dict[str, Any]:
    """Return the parsed wave state for `area`."""
    path = area / WAVE_STATE_FILE
    if not path.is_file():
        raise StateError(f"no wave in {area}; run `workflow_gate.py init`")
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise StateError(f"unreadable {WAVE_STATE_FILE}: {exc}") from exc
    if not isinstance(state, dict) or state.get("schema_version") != WAVE_SCHEMA_VERSION:
        raise StateError(f"{WAVE_STATE_FILE} has an unsupported schema_version")
    if not isinstance(state.get("sources"), dict) or not isinstance(state.get("receipts"), dict):
        raise StateError(f"{WAVE_STATE_FILE} needs `sources` and `receipts` objects")
    if state.get("steps_digest") != object_digest(mode_steps(str(state.get("mode")))):
        raise StateError("the wave steps differ from this version of the skill; start again with `init --replace`")
    return state


# Replace a text file without leaving a half-written one behind.
def _write_atomic(path: Path, text: str) -> None:
    """Write `text` to `path` through a temporary sibling."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


# Save the state and the checklist that mirrors it.
def save_state(area: Path, state: dict[str, Any]) -> None:
    """Write the wave state, then regenerate the checklist."""
    _write_atomic(area / WAVE_STATE_FILE, json.dumps(state, indent=2, sort_keys=True) + "\n")
    _write_atomic(area / WAVE_CHECKLIST_FILE, render_checklist(state, evaluate(area, state)))


# Identify a receipt by what it binds, not by when it was written.
def _receipt_digest(receipt: dict[str, Any]) -> str:
    """Return the digest of a receipt without its timestamp."""
    return object_digest({k: v for k, v in receipt.items() if k != "recorded_at"})


# Explain why a recorded step no longer holds.
def _step_problem(
    area: Path, step: dict[str, Any], receipt: dict[str, Any], state: dict[str, Any], passed: set[str],
) -> str | None:
    """Return the first reason `receipt` is stale, or None when it is still valid."""
    if receipt.get("sources_digest") != object_digest(state["sources"]):
        return "sources were re-confirmed after this step"
    for dep in step["requires"]:
        if dep not in passed:
            return f"prerequisite '{dep}' is not passed"
        if receipt.get("requires", {}).get(dep) != _receipt_digest(state["receipts"][dep]):
            return f"prerequisite '{dep}' was recorded again"
    artifacts = receipt.get("artifacts") or {}
    if not artifacts:
        return "receipt binds no file"
    for rel, digest in artifacts.items():
        path = area / rel
        if not path.is_file():
            return f"file missing: {rel}"
        if file_digest(path) != digest:
            return f"file changed: {rel}"
    return None


# Compare the receipts with what is on disk now.
def evaluate(area: Path, state: dict[str, Any]) -> dict[str, Any]:
    """Return changed sources and the passed, stale, ready and pending steps."""
    steps = mode_steps(state["mode"])
    changed = [
        rel for rel, digest in sorted(state["sources"].items())
        if not (area / rel).is_file() or file_digest(area / rel) != digest
    ]
    passed: set[str] = set()
    stale: dict[str, str] = {}
    for layer in plan_layers({sid: s["requires"] for sid, s in steps.items()}):
        for sid in layer:
            receipt = state["receipts"].get(sid)
            if receipt is None:
                continue
            problem = f"pinned source changed: {changed[0]}" if changed else _step_problem(area, steps[sid], receipt, state, passed)
            if problem:
                stale[sid] = problem
            else:
                passed.add(sid)
    ready = [] if changed else [sid for sid, s in steps.items() if sid not in passed and passed.issuperset(s["requires"])]
    return {
        "mode": state["mode"],
        "changed_sources": changed,
        "passed": [sid for sid in steps if sid in passed],
        "stale": stale,
        "ready": ready,
        "pending": [sid for sid in steps if sid not in passed and sid not in ready and sid not in stale],
        "complete": not changed and len(passed) == len(steps),
    }


# Produce the checklist from the same definitions the gate enforces.
def render_checklist(state: dict[str, Any], report: dict[str, Any]) -> str:
    """Return the canonical Markdown checklist for the current state."""
    steps = mode_steps(state["mode"])
    lines = [
        f"# Wave checklist: {state['mode']}", "",
        "Generated by `scripts/workflow_gate.py`. Do not edit: ticking a box here records nothing.", "",
        "Pinned sources:", "",
    ]
    lines += [f"- `{rel}` ({digest[:12]})" for rel, digest in sorted(state["sources"].items())] or ["- none (cold start)"]
    lines += ["", "Steps:", ""]
    number = 0
    for layer in plan_layers({sid: s["requires"] for sid, s in steps.items()}):
        for sid in layer:
            number += 1
            mark = "x" if sid in report["passed"] else " "
            after = f" (after {', '.join(steps[sid]['requires'])})" if steps[sid]["requires"] else ""
            lines.append(f"- [{mark}] {number}. `{sid}`: {steps[sid]['task']}{after}")
    return "\n".join(lines) + "\n"


# Hash the inputs of a wave.
def pin_sources(area: Path, mode: str, sources: list[Path]) -> dict[str, str]:
    """Return {stored path: digest}; only a cold start may have no sources."""
    if not sources and mode != WAVE_MODE_COLD_START:
        raise GateError(f"mode '{mode}' needs at least one --sources file")
    for path in sources:
        if not path.is_file():
            raise GateError(f"source is not a file: {path}")
    return {stored_path(area, path): file_digest(path) for path in sources}


# Start a wave, or change an existing one only when told how.
def init_wave(area: Path, mode: str, sources: list[Path], reconfirm: bool = False, replace: bool = False) -> dict[str, Any]:
    """Create the state; `reconfirm` re-pins sources, `replace` archives the old wave first."""
    if not area.is_dir():
        raise GateError(f"area folder does not exist: {area}")
    pinned = pin_sources(area, mode, sources)
    path = area / WAVE_STATE_FILE
    if reconfirm:
        state = load_state(area)
        if state["mode"] != mode:
            raise GateError(f"the current wave is '{state['mode']}'; use --replace to change mode")
        state["sources"] = pinned
    else:
        if path.exists():
            if not replace:
                raise GateError("a wave already exists; use `status` to resume, --reconfirm for changed sources or --replace")
            archive = area / WAVE_ARCHIVE_DIR
            archive.mkdir(exist_ok=True)
            os.replace(path, archive / f"wave-{len(list(archive.glob('wave-*.json'))) + 1:03d}.json")
        state = {
            "schema_version": WAVE_SCHEMA_VERSION, "mode": mode, "sources": pinned,
            "steps_digest": object_digest(mode_steps(mode)), "receipts": {}, "history": [],
        }
    save_state(area, state)
    return evaluate(area, state)


# Stop a ticket, design or analysis claim from being recorded as a rule.
def _check_authority_roles(paths: list[Path]) -> None:
    """Raise GateError unless every claim in `paths` has a role allowed for secondary sources."""
    for path in paths:
        try:
            claims = json.loads(path.read_text(encoding="utf-8"))["claims"]
            roles = [(i, claim.get("authority_role")) for i, claim in enumerate(claims)]
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, AttributeError) as exc:
            raise GateError(f"{path} is not an extraction JSON with `claims`") from exc
        for idx, role in roles:
            if role not in SECONDARY_AUTHORITY_ROLES:
                raise GateError(f"{path.name} claims[{idx}]: authority_role {role!r} is not allowed for a secondary source")


# Turn one observed result into a receipt.
def record_step(area: Path, step: str, artifacts: list[Path], observation: str) -> dict[str, Any]:
    """Record `step`; raise GateError when its prerequisites, sources or files do not allow it."""
    state = load_state(area)
    steps = mode_steps(state["mode"])
    if step not in steps:
        raise GateError(f"'{step}' is not a step of mode '{state['mode']}'; steps: {', '.join(steps)}")
    if not observation.strip():
        raise GateError("--observation must say what was observed")
    report = evaluate(area, state)
    if report["changed_sources"]:
        raise GateError(f"pinned source changed: {', '.join(report['changed_sources'])}; agree scope again, then `init --reconfirm`")
    missing = [dep for dep in steps[step]["requires"] if dep not in report["passed"]]
    if missing:
        raise GateError(f"'{step}' needs these steps first: {', '.join(missing)}")
    bound: dict[str, str] = {}
    for path in artifacts:
        if not path.is_file() or not path.stat().st_size:
            raise GateError(f"artifact is missing or empty: {path}")
        bound[stored_path(area, path)] = file_digest(path)
    for name in steps[step]["files"]:
        rel = stored_path(area, area_path(area, name))
        if rel not in bound:
            raise GateError(f"'{step}' must bind {rel}; add it with --artifact")
    if step == AUTHORITY_GATE_STEP:
        _check_authority_roles(artifacts)
        unchecked = [rel for rel in state["receipts"][VERIFY_STEP]["artifacts"] if rel not in bound]
        if unchecked:
            raise GateError(f"'{step}' must cover every verified extraction; missing: {', '.join(unchecked)}")
    if step in state["receipts"]:
        state["history"].append({"step": step, **state["receipts"][step]})
    state["receipts"][step] = {
        "artifacts": bound,
        "observation": observation.strip(),
        "requires": {dep: _receipt_digest(state["receipts"][dep]) for dep in steps[step]["requires"]},
        "sources_digest": object_digest(state["sources"]),
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    save_state(area, state)
    return evaluate(area, state)


# Decide whether the whole wave may be called done.
def verify_wave(area: Path) -> list[str]:
    """Return every reason the wave is not complete; an empty list means it is."""
    state = load_state(area)
    report = evaluate(area, state)
    problems = [f"pinned source changed: {rel}" for rel in report["changed_sources"]]
    problems += [f"stale step '{sid}': {why}" for sid, why in report["stale"].items()]
    problems += [f"missing receipt: '{sid}'" for sid in mode_steps(state["mode"]) if sid not in state["receipts"]]
    checklist = area / WAVE_CHECKLIST_FILE
    if not checklist.is_file() or checklist.read_text(encoding="utf-8") != render_checklist(state, report):
        problems.append(f"{WAVE_CHECKLIST_FILE} does not match the recorded state")
    return problems


# Let a writing script check the gate before it writes.
def blocked_reason(area: Path, step: str, verified_file: Path | None = None) -> str | None:
    """Return why `step` may not run now, or None; `verified_file` must be bound by the verify receipt."""
    try:
        state = load_state(area)
        steps = mode_steps(state["mode"])
        report = evaluate(area, state)
    except (StateError, OSError) as exc:
        return str(exc)
    if step not in steps:
        return f"mode '{state['mode']}' has no '{step}' step"
    if report["changed_sources"]:
        return f"pinned source changed: {', '.join(report['changed_sources'])}"
    missing = [dep for dep in steps[step]["requires"] if dep not in report["passed"]]
    if missing:
        return f"these steps are not passed: {', '.join(missing)}"
    if verified_file is not None:
        bound = state["receipts"].get(VERIFY_STEP, {}).get("artifacts", {})
        if not verified_file.is_file() or bound.get(stored_path(area, verified_file)) != file_digest(verified_file):
            return f"{verified_file} is not one of the files bound by the '{VERIFY_STEP}' receipt"
    return None


# Decide whether the closing steps belong to a wave that is ready for them.
def _finalize_wave(area: Path, no_wave: bool) -> bool:
    """Return True to record receipts; raise GateError when the area's wave is not ready to close."""
    if no_wave or not (area / WAVE_STATE_FILE).is_file():
        return False
    state = load_state(area)
    steps = mode_steps(state["mode"])
    if not set(FINALIZE_STEPS) <= set(steps):
        return False  # a cold start merges nothing, so it has no closing steps
    report = evaluate(area, state)
    if report["changed_sources"]:
        raise GateError(f"pinned source changed: {', '.join(report['changed_sources'])}; agree scope again, then `init --reconfirm`")
    needed = {dep for step in FINALIZE_STEPS for dep in steps[step]["requires"]} - set(FINALIZE_STEPS)
    missing = [sid for sid in steps if sid in needed and sid not in report["passed"]]
    if missing:
        why = "; ".join(f"{sid} ({report['stale'].get(sid, 'no receipt')})" for sid in missing)
        raise GateError(f"finalize needs these steps first: {why}. Record them, or pass --no-wave if this merge is not part of the wave")
    return True


# Run another script of this skill (or sibling publishing-ontologies) without starting a new process.
def _run_script(step: str, module: str, *args: object) -> str:
    """Return what `module`.main printed; raise FinalizeError when it fails."""
    pub_scripts = Path(__file__).resolve().parents[2] / "publishing-ontologies" / "scripts"
    if pub_scripts.is_dir() and str(pub_scripts) not in sys.path:
        sys.path.insert(0, str(pub_scripts))
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = importlib.import_module(module).main([str(a) for a in args])
    except Exception as exc:  # a malformed area file must end as a reported step, not a traceback
        raise FinalizeError(step, f"{module}.py: {type(exc).__name__}: {exc}") from exc
    if code == EXIT_OK:
        return out.getvalue()
    details: Any = (err.getvalue() or out.getvalue()).strip()
    with contextlib.suppress(json.JSONDecodeError):
        details = json.loads(details)
    raise FinalizeError(step, details)


# Do everything that follows a merge in one call.
def finalize_area(manifest: Path, export_flags: tuple[str, ...] = (), no_wave: bool = False) -> dict[str, Any]:
    """Run the closing steps in order, stop at the first failure and return a compact summary."""
    if not manifest.is_file():
        raise StateError(f"no manifest at {manifest}")
    area = manifest.parent
    in_wave = _finalize_wave(area, no_wave)

    # Receipts are written as each step passes, so a failed run keeps the steps before it.
    def done(step: str, artifacts: list[Path], observation: str) -> None:
        """Record `step` when a wave is active."""
        if in_wave:
            record_step(area, step, artifacts, f"finalize: {observation}")

    # Save the full report; the summary only counts findings.
    def audit(step: str, module: str) -> tuple[dict[str, Any], Path]:
        """Run an audit and return its report and file."""
        text = _run_script(step, module, "--manifest", manifest, "--json")
        path = area / "scratch" / f"{step.replace('_', '-')}.json"
        path.parent.mkdir(exist_ok=True)
        ignore = path.parent / ".gitignore"
        if not ignore.exists():
            ignore.write_text("*\n", encoding="utf-8")
        _write_atomic(path, text)
        return json.loads(text), path

    design = check_manifest(manifest)
    if design["has_design"] and not design["ok"]:
        raise FinalizeError("design", design["problems"])
    _run_script("kinds_titles", "assign_kinds", "--area-dir", area)
    _run_script("kinds_titles", "suggest_titles", "--area-dir", area)
    done("kinds_titles", [area / "node-kinds.json", area / "titles.json"], "kinds and titles written")
    ontology = area_path(area, "@ontology")
    checked = json.loads(_run_script("validate", "validate_ontology", ontology, "--json"))
    done("validate", [ontology], f"0 errors, {len(checked['warnings'])} warnings")
    export_args = ("--manifest", manifest, *export_flags)
    preview = json.loads(_run_script("preview_export", "export_ontology_graph", *export_args))
    if not preview["out_json"]:
        raise FinalizeError("preview_export", "the manifest has no `paths.graph`, so the audit would read nothing or an old graph")
    graph, graph_file = audit("audit_graph", "audit_graph")
    done("audit_graph", [graph_file], f"{graph['islands']} islands, {len(graph['near_duplicate_ids'])} near-duplicate ids; report saved")
    labels, labels_file = audit("audit_relationships", "audit_relationships")
    done("audit_relationships", [labels_file], f"{labels['smell_claims']} claims with a wrong-label smell; report saved")
    final = json.loads(_run_script("export", "export_ontology_graph", *export_args, *(["--require-wave"] if in_wave else [])))
    done("export", [area_path(area, "@graph"), area_path(area, "@report")], f"{final['nodes']} nodes, {final['edges']} edges")
    record(manifest, repository_root(manifest), REPORT_KEY, f"finalize rebuilt the report with {final['nodes']} concepts")
    return {
        "ok": True, "validation_errors": 0, "validation_warnings": len(checked["warnings"]),
        "islands": graph["islands"], "orphans": len(graph["orphans"]),
        "near_duplicate_ids": len(graph["near_duplicate_ids"]), "smell_claims": labels["smell_claims"],
        "off_contract_pairs": len(labels.get("off_contract", [])),
        "overloaded_labels": len(labels.get("overloaded_labels", [])),
        "with_edge_sentence": labels.get("with_edge_sentence", 0),
        "nodes": final["nodes"], "edges": final["edges"], "wave_recorded": in_wave,
        **({"search_index": final["search_index"]} if final.get("search_index") else {}),
        "reports": [stored_path(area, graph_file), stored_path(area, labels_file)],
        "next_step": "Run area_checklist.py for what is left",
    }


# Describe a failed run in the same shape as a good one.
def _finalize_failure(exc: FinalizeError) -> dict[str, Any]:
    """Return the summary for the step that stopped finalize."""
    found = exc.details.get("errors", []) if isinstance(exc.details, dict) else []
    return {
        "ok": False, "failed_step": exc.step,
        "validation_errors": len(found) if exc.step == "validate" else 0,
        "details": found or exc.details,
    }


# Build the command line parser.
def build_parser() -> argparse.ArgumentParser:
    """Return the CLI parser with init, record, status, verify and finalize."""
    parser = argparse.ArgumentParser(description="Plan a wave and gate its steps with receipts.")
    sub = parser.add_subparsers(dest="command", required=True)
    cmds = {name: sub.add_parser(name, help=text) for name, text in (
        ("init", "start a wave and pin its sources"), ("record", "record one finished step"),
        ("status", "show passed, stale and ready steps"), ("verify", "check that the wave is complete"),
    )}
    for cmd in cmds.values():
        cmd.add_argument("--area-dir", required=True, type=Path, help="knowledge area folder")
    init = cmds["init"]
    init.add_argument("--mode", required=True, choices=sorted(WAVE_MODES))
    init.add_argument("--sources", nargs="*", default=[], type=Path, help="input files to pin")
    existing = init.add_mutually_exclusive_group()
    existing.add_argument("--reconfirm", action="store_true", help="re-pin changed sources; every step must be recorded again")
    existing.add_argument("--replace", action="store_true", help="archive the current wave and start a new one")
    record = cmds["record"]
    record.add_argument("--step", required=True)
    record.add_argument("--artifact", required=True, action="append", type=Path, help="observed file (repeatable)")
    record.add_argument("--observation", required=True, help="what was observed, in plain words")
    cmds["status"].add_argument("--json", action="store_true")
    final = sub.add_parser("finalize", help="after a merge: kinds, titles, validation, audits and export in one call")
    final.add_argument("--manifest", required=True, type=Path, help="the area's ontology-area.yaml")
    final.add_argument("--json", action="store_true")
    final.add_argument("--no-wave", action="store_true", help="this merge is not part of the area's wave; record no receipts")
    final.add_argument("--max-classification", choices=sorted(EXPORT_CLASSIFICATIONS), help="passed to the export")
    final.add_argument("--omit-restricted", action="store_true", help="passed to the export")
    final.add_argument("--html-payload", choices=["full", "slim"], help="passed to the export")
    return parser


# Summarize the wave for a person.
def _format_status(report: dict[str, Any]) -> str:
    """Return a short text summary of `report`."""
    lines = [f"Mode: {report['mode']}", f"Complete: {'yes' if report['complete'] else 'no'}",
             f"Passed: {', '.join(report['passed']) or 'none'}"]
    lines += [f"Stale: {sid} ({why})" for sid, why in report["stale"].items()]
    if report["changed_sources"]:
        lines.append(f"Blocked: sources changed: {', '.join(report['changed_sources'])}. Agree scope again, then init --reconfirm.")
    lines.append(f"Ready next: {', '.join(report['ready']) or 'none'}")
    return "\n".join(lines)


# Command line entry point.
def main(argv: list[str] | None = None) -> int:
    """Run one subcommand; exit 0 ok, 1 refused or incomplete, 2 missing or unreadable state."""
    args = build_parser().parse_args(argv)
    try:
        if args.command == "finalize":
            flags = [x for name in ("max_classification", "html_payload") if getattr(args, name)
                     for x in (f"--{name.replace('_', '-')}", getattr(args, name))]
            flags += ["--omit-restricted"] if args.omit_restricted else []
            try:
                summary = finalize_area(args.manifest, tuple(flags), args.no_wave)
            except FinalizeError as exc:
                summary = _finalize_failure(exc)
            text = "\n".join(f"{key}: {value}" for key, value in summary.items())
            print(json.dumps(summary, indent=2) if args.json else text)
            return EXIT_OK if summary["ok"] else EXIT_ERRORS
        if args.command == "verify":
            problems = verify_wave(args.area_dir)
            print(json.dumps({"ok": not problems, "problems": problems}, indent=2))
            return EXIT_ERRORS if problems else EXIT_OK
        if args.command == "init":
            report = init_wave(args.area_dir, args.mode, args.sources, args.reconfirm, args.replace)
        elif args.command == "record":
            report = record_step(args.area_dir, args.step, args.artifact, args.observation)
        else:
            report = evaluate(args.area_dir, load_state(args.area_dir))
    except GateError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return EXIT_ERRORS
    except (StateError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_UNREADABLE
    print(json.dumps(report, indent=2) if getattr(args, "json", False) else _format_status(report))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
