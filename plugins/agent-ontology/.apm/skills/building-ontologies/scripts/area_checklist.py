#!/usr/bin/env python3
"""
Purpose:
    Print the one checklist for building or updating an ontology area, from the
    plan to the finished report. Items a script can settle are ticked or left
    open with the reason. The others need judgement and are always shown, so
    nobody has to remember them. A judgement counts only with a recorded result,
    and reopens when the files it was based on change. Items that belong to the
    user cannot be recorded here. Only `--record` and finalize write, and only
    to `checklist.json` in the area.

Key Input Dependencies:
    - PyYAML (`requirements.txt`), area_design.py, workspace.py and constants.py in this folder.

Usage:
    python3 area_checklist.py --manifest <ontology-area.yaml> [--repo-root <repo>] [--open] [--json]
    python3 area_checklist.py --manifest <ontology-area.yaml> --record aliases --result "Compared 40 names; 2 aliases proposed"

Index:
    DONE, OPEN, JUDGE, USER            item states
    BASED_ON                           files each recordable item depends on
    item                               build one checklist row
    _digest                            fingerprint of the files an item depends on
    record                             save the result of a check
    _apply_records                     tick recorded items, or say what made them stale
    _load                              read an optional JSON file
    _facts                             read the area files once
    _from_steps                        turn design gaps into rows
    _plan, _sources, _meaning, _search, _answers, _report  the sections, in working order
    build                              the whole checklist
    to_markdown                        checklist as Markdown
    main                               command line
"""

import argparse
import hashlib
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

from area_design import check_manifest, knowledge_steps, repository_root, search_steps
from constants import EXIT_ERRORS, EXIT_OK, EXIT_UNREADABLE
from ingest_claims import check_quotes
from workspace import MANIFEST_FILENAME, area_file, repository_name, source_path
from yaml_loader import DuplicateKeyError, load_yaml_file, yaml

DONE, OPEN, JUDGE, USER = "done", "open", "judge", "user"
MARKS = {DONE: "[x]", OPEN: "[ ]", JUDGE: "[?]", USER: "[user]"}
RECORD_FILE = "checklist.json"
MIN_RESULT_WORDS = 4
REPORT_KEY = "report"
SKIP_KEY = "answers-skipped"  # the one open item the user may decline
MODEL = ("ontology", "assertions", "aliases")
SOURCE_FILES = "source files"  # stands for every registered local source
EVERYTHING = ("ontology", "sources", "assertions", "overrides", "aliases", MANIFEST_FILENAME, "answers.json",
              "node-kinds.json", "titles.json", "concept_descriptions.json")
# What each result depends on. A change to any of these reopens the item.
BASED_ON: dict[str, tuple[str, ...]] = {
    "changed-sources": ("sources", SOURCE_FILES), "claim-review": ("assertions",), SKIP_KEY: ("assertions", "answers.json"),
    "kinds": (*MODEL, "node-kinds.json"), "names": (*MODEL, "titles.json"), "aliases": MODEL, "duplicates": MODEL,
    "relationships": MODEL, "unconnected": MODEL, "disagreements": MODEL,
    "file-index": ("vector_manifest.json", "vector_questions.json", SOURCE_FILES), "test-questions": (MANIFEST_FILENAME, "assertions"),
    "lookups": ("answers.json", "assertions"), "facts": ("answers.json", "assertions"),
    "sensitive": EVERYTHING, REPORT_KEY: EVERYTHING,
}
QUERYING, PUBLISHING, VECTOR = "querying-ontologies", "publishing-ontologies", "managing-vector-db"


# Keep every row the same shape.
def item(text: str, how: str, state: str = JUDGE, why: str = "", key: str = "") -> dict[str, str]:
    """Return one row. `why` says what a script found; `key` names an item whose result can be recorded."""
    return {"text": text, "how": how, "state": state, "why": why, "key": key}


# Files that do not exist yet are normal in a new area.
def _load(path: Path, empty: Any) -> Any:
    """Return parsed JSON, or `empty` when the file is missing."""
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else empty


# Bind a result to the exact files it was based on.
def _digest(area: Path, repo: Path, key: str) -> str:
    """Return one hash over the files `key` depends on; a missing file counts as a value too."""
    paths: list[Path] = []
    for name in BASED_ON[key]:
        if name == SOURCE_FILES:
            rows = (load_yaml_file(area_file(area, "sources")) or {}).get("sources") or [] if area_file(area, "sources").is_file() else []
            repo_name = repository_name(repo)
            local = (source_path(row.get("locator"), repo_name) for row in rows)
            paths += [repo / item for item in sorted(set(local)) if item and "://" not in item]
        else:
            paths.append(area / name if "." in name else area_file(area, name))
    total = hashlib.sha256()
    for path in paths:
        content = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "missing"
        total.update(f"{path.name}:{content}\n".encode())
    return total.hexdigest()[:16]


# A result must say what was looked at, so a bare "done" is refused.
def record(manifest: Path, repo: Path, key: str, result: str) -> dict[str, Any]:
    """Save the result of one check with today's date and the state of its files."""
    if key not in BASED_ON:
        return {"ok": False, "problem": f"{key!r} cannot be recorded. Choose from: {', '.join(BASED_ON)}. Anything else belongs to a script or the user"}
    if len(result.split()) < MIN_RESULT_WORDS:
        return {"ok": False, "problem": "say what was checked and what was found"}
    area = manifest.resolve().parent
    saved = _load(area / RECORD_FILE, {})
    saved[key] = {"checked_on": date.today().isoformat(), "result": " ".join(result.split()), "based_on": _digest(area, repo, key)}
    (area / RECORD_FILE).write_text(json.dumps(saved, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"ok": True, "recorded": key}


# Never let an old result vouch for changed files.
def _apply_records(sections: dict[str, list[dict[str, str]]], area: Path, repo: Path) -> None:
    """Tick judgement items whose recorded result still applies."""
    saved = _load(area / RECORD_FILE, {})
    waiting = [row for rows in sections.values() for row in rows
               if row["key"] in saved and (row["state"] == JUDGE or row["state"] == OPEN and row["key"] == SKIP_KEY)]
    for row in waiting:
        entry = saved[row["key"]]
        if entry["based_on"] == _digest(area, repo, row["key"]):
            verb = "skipped by the user" if row["key"] == SKIP_KEY else "checked"
            row.update(state=DONE, why=f"{verb} {entry['checked_on']}: {entry['result']}")
        elif row["key"] != SKIP_KEY:
            row["why"] = f"checked {entry['checked_on']}, but its files changed since"


# Read everything once so each section stays simple.
def _facts(manifest: Path) -> dict[str, Any]:
    """Return what the area files say."""
    area = manifest.resolve().parent
    model_file, answers = area_file(area, "ontology"), _load(area / "answers.json", {})
    graph = _load(area_file(area, "graph"), None)
    return {
        "area": area, "manifest": manifest, "checked": check_manifest(manifest), "design": (load_yaml_file(manifest) or {}).get("design"),
        "questions": ((load_yaml_file(model_file) if model_file.is_file() else None) or {}).get("competency_questions") or [],
        "claims": _load(area_file(area, "assertions"), {"assertions": []})["assertions"],
        "answers": answers.get("answers", []) if isinstance(answers, dict) else answers,
        "graph": graph, "fingerprint": ((graph or {}).get("summary") or {}).get("export_fingerprint"),
    }


# Show each gap by name, or one ticked row when there is none.
def _from_steps(steps: list[dict[str, str]], text: str, how: str) -> list[dict[str, str]]:
    """Return one open row for each gap, or a done row."""
    return [item(text, step["do"], OPEN, step["need"]) for step in steps] or [item(text, how, DONE)]


def _plan(f: dict[str, Any]) -> list[dict[str, str]]:
    """Purpose, questions and the agreed design."""
    checked, count = f["checked"], len(f["questions"])
    why = "; ".join(checked["problems"]) or ("" if checked["has_design"] else "no design yet; optional for an older area")
    return [
        item("The design is complete", "area_design.py check; references/area-design.md", OPEN if why else DONE, why),
        item("The user agreed the diagram", "area_design.py diagram", USER),
        item("5-10 competency questions are confirmed", "references/guided-ingestion.md, Stage B",
             DONE if count else OPEN, f"{count} found"),
    ]


def _sources(f: dict[str, Any], repo: Path) -> list[dict[str, str]]:
    """Reading sources and saving claims."""
    ready = f["design"] and f["checked"]["ok"]
    rows = _from_steps(knowledge_steps(f["design"], f["area"], repo), "Every knowledge source has been read", "references/guided-ingestion.md") \
        if ready else [item("Every knowledge source has been read", "references/guided-ingestion.md")]
    quotes = check_quotes(f["manifest"], repo) if f["claims"] else {}
    lost, elsewhere = quotes.get("not_found", []) + quotes.get("source_not_readable", []), quotes.get("source_elsewhere", [])
    detail = "; ".join(filter(None, [f"{len(lost)} not found: {', '.join(lost[:3])}" if lost else "",
                                     f"{len(elsewhere)} not checked: the source is not in this repository" if elsewhere else ""]))
    return rows + [
        item("Sources that changed since last time were found and agreed", "references/refreshing-knowledge.md", key="changed-sources"),
        item("Saved quotes are still in their files", "ingest_claims.py check-quotes", OPEN if lost else DONE, detail),
        item("Someone other than the reader checked the new claims", "references/claim-review-prompt.md", key="claim-review"),
    ]


def _meaning(f: dict[str, Any]) -> list[dict[str, str]]:
    """The analysis that turns facts into an ontology."""
    ends = {str(claim.get(key)) for claim in f["claims"] for key in ("subject", "object")}
    domains = sum(1 for end in ends if end.startswith("domain:"))
    aliases = len(_load(area_file(f["area"], "aliases"), {}))
    return [
        item("Domains are decided", "references/domain-analysis.md", DONE if domains else OPEN, f"{domains} found"),
        item("Each concept has the right kind", "references/domain-analysis.md; node-kinds.json", key="kinds"),
        item("Each concept has one common name", "references/vocabulary-review.md; review_vocabulary.py", key="names"),
        item("Other names for the same thing are recorded as aliases", "references/managing-aliases.md", why=f"{aliases} entries in the alias file", key="aliases"),
        item("No concept is saved twice", "ingest_claims.py twins, before each merge", key="duplicates"),
        item("Each relationship reads as a true sentence, in the right direction", "references/relationship-labels.md; audit_relationships.py", key="relationships"),
        item("Unconnected concepts were looked at", "audit_graph.py: islands and orphans", key="unconnected"),
        item("Disagreements between sources are visible", "references/correcting-knowledge.md", key="disagreements"),
        item("A person reviewed the claims", "Review queue in the report. An agent never records this",
             USER if (waiting := sum(1 for claim in f["claims"] if not claim.get("review"))) else DONE if f["claims"] else OPEN,
             f"{waiting} of {len(f['claims'])} waiting"),
    ]


def _search(f: dict[str, Any], repo: Path) -> list[dict[str, str]]:
    """Search files and lookups."""
    if f["design"] and f["checked"]["ok"]:
        rows = _from_steps(search_steps(f["design"], f["area"], repo), "Search files are built", f"{QUERYING}: references/embeddings.md")
    else:
        built = (f["area"] / "search-index" / "claims.npz").is_file()
        rows = [item("Search files are built", f"{QUERYING}: references/embeddings.md. Optional: ask first", DONE if built else OPEN)]
    return rows + [
        item("The source-file index is current and finds the right files", f"{VECTOR}: check_vector.py --profile source-files", key="file-index"),
        item("The test questions still find their evidence", "area_design.py test", key="test-questions"),
    ]


def _answers(f: dict[str, Any]) -> list[dict[str, str]]:
    """Saved questions and answers."""
    answered = {row.get("cq_id") for row in f["answers"]}
    missing = [q["id"] for q in f["questions"] if q["id"] not in answered]
    by_hand = [row["id"] for row in f["answers"] if not row.get("evidence_digest")]
    old = [row["id"] for row in f["answers"] if row.get("export_fingerprint") != f["fingerprint"]]
    return [
        item("Every competency question has a saved answer", f"{QUERYING}: references/caching-answers.md",
             OPEN if missing or not f["questions"] else DONE, f"missing: {', '.join(missing)}" if missing else ""),
        item("Saved answers were rechecked since the ontology last changed",
             f"{QUERYING}: references/checking-answers.md. Ask the user first; if they decline, --record {SKIP_KEY}",
             OPEN if old else DONE, f"{len(old)} of {len(f['answers'])} need a recheck" if old else "", key=SKIP_KEY),
        item("Each answer was looked up in the claims and in the source-file search, in two wordings", f"{QUERYING}: references/checking-answers.md", key="lookups"),
        item("Every fact has a claim, a file or an opened outside source", f"{QUERYING}: references/checking-answers.md", key="facts"),
        item("Every answer was saved with the script, which updates the question search", "saved_answers.py save",
             OPEN if by_hand else DONE, f"saved another way: {', '.join(by_hand)}" if by_hand else ""),
    ]


def _report(f: dict[str, Any]) -> list[dict[str, str]]:
    """The report and finishing up."""
    leftover = (f["area"] / "scratch").exists()
    return [
        item("Nothing sensitive is in the text", "check_sensitivity.py", key="sensitive"),
        item("The report was rebuilt after the last change", "workflow_gate.py finalize", JUDGE if f["graph"] else OPEN, "" if f["graph"] else "never built", key=REPORT_KEY),
        item("The user was told to reload the report", f"{PUBLISHING}: references/report-viewer.md", USER),
        item("Check results and trial copies were deleted", "Delete scratch/ after reading it", OPEN if leftover else DONE, "scratch/ is still there" if leftover else ""),
        item("The user was told what changed and what still needs a person", "Commit, push or merge only when asked", USER),
    ]


# Put the sections in working order.
def build(manifest: Path, repo: Path) -> dict[str, list[dict[str, str]]]:
    """Return {section: rows}."""
    f = _facts(manifest)
    sections = {"1. Plan": _plan(f), "2. Sources and claims": _sources(f, repo), "3. Meaning: domains, names and relationships": _meaning(f),
                "4. Search and lookups": _search(f, repo), "5. Questions and answers": _answers(f), "6. Report and finish": _report(f)}
    _apply_records(sections, f["area"], repo)
    return sections


def to_markdown(sections: dict[str, list[dict[str, str]]], open_only: bool = False) -> str:
    """Return the checklist as Markdown."""
    lines = ["[x] checked   [ ] still to do   [?] check it, then --record the result   [user] only the user can confirm"]
    for title, rows in sections.items():
        shown = [row for row in rows if not (open_only and row["state"] == DONE)]
        lines += ["", f"## {title}"] if shown else []
        for row in shown:
            lines.append(f"- {MARKS[row['state']]} {row['text']}" + (f" ({row['why']})" if row["why"] else ""))
            if row["state"] != DONE:
                lines.append(f"      {row['how']}" + (f"  → --record {row['key']}" if row["state"] == JUDGE else ""))
    return "\n".join(lines)


# Command line entry point.
def main(argv: list[str] | None = None) -> int:
    """Print the checklist. Open items are normal, so they do not change the exit code."""
    parser = argparse.ArgumentParser(description="The one checklist for building or updating an ontology area.")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path)
    parser.add_argument("--open", action="store_true", help="hide items that are done")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--record", metavar="ITEM", help="save the result of a [?] item; needs --result")
    parser.add_argument("--result", default="", help="what was checked and what was found")
    args = parser.parse_args(argv)
    try:
        repo = (args.repo_root or repository_root(args.manifest)).resolve()
        if args.record:
            saved = record(args.manifest, repo, args.record, args.result)
            print(json.dumps(saved, indent=2))
            return EXIT_OK if saved["ok"] else EXIT_ERRORS
        sections = build(args.manifest, repo)
    except (OSError, ValueError, DuplicateKeyError, yaml.YAMLError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_UNREADABLE
    print(json.dumps(sections, indent=2) if args.json else to_markdown(sections, args.open))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
