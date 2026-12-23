#!/usr/bin/env python3
"""
Purpose:
    Work with the `design` block of `ontology-area.yaml`: the one place that says
    what an area is for, which knowledge it uses, how it is searched, which skills
    and tools it calls, its guardrails and its test questions. Only `add` writes
    to the area. Nothing here reads sources, builds an index or runs a tool.

Key Input Dependencies:
    - PyYAML (`requirements.txt`), yaml_loader.py, workspace.py and constants.py in this folder.
    - assets/ontology-area.schema.json and assets/area-types.yaml.
    - `test` needs the sibling `querying-ontologies` skill and an exported graph.

Usage:
    python3 area_design.py types
    python3 area_design.py add --manifest <ontology-area.yaml> --type documents
    python3 area_design.py check --manifest <ontology-area.yaml>
    python3 area_design.py diagram --manifest <ontology-area.yaml>
    python3 area_design.py test --manifest <ontology-area.yaml>

Index:
    schema_problems                    check data against the part of JSON Schema our file uses
    starter_types                      read the starter designs
    find_placeholders                  list values that still say [Add ...]
    design_problems                    rules a schema cannot express
    check_manifest                     all problems in one ontology-area.yaml
    add_design                         append a starter design to an area without one
    to_mermaid                         draw the design for approval
    repository_root                    top of the repository that holds the area
    _covers                            whether a design location includes a path
    knowledge_steps                    sources that still need registering
    search_steps                       search files that still need building
    run_tests                          run the test questions against claim search
    main                               command line
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from constants import EXIT_ERRORS, EXIT_OK, EXIT_UNREADABLE
from workspace import area_file, repository_name
from yaml_loader import DuplicateKeyError, load_yaml_file, yaml

SKILL = Path(__file__).resolve().parents[1]
SCHEMA_FILE = SKILL / "assets" / "ontology-area.schema.json"
TYPES_FILE = SKILL / "assets" / "area-types.yaml"
QUERY_SCRIPT = SKILL.parent / "querying-ontologies" / "scripts" / "query_ontology.py"
TYPE_MARKER = re.compile(r"^# ==== type: (\S+)\n", re.MULTILINE)
PLACEHOLDER = "[Add"
JSON_TYPES = {"object": dict, "array": list, "string": str, "boolean": bool}
RESTRICTED = "restricted"
TEST_TIMEOUT_SECONDS = 120


# Check data against the JSON Schema keywords used by ontology-area.schema.json.
def schema_problems(value: Any, schema: dict[str, Any], where: str = "file") -> list[str]:
    """Return plain-language problems; the schema stays the only description of the file."""
    if "const" in schema and value != schema["const"]:
        return [f"{where}: must be {schema['const']!r}"]
    if "enum" in schema and value not in schema["enum"]:
        return [f"{where}: {value!r} is not one of {', '.join(schema['enum'])}"]
    expected = schema.get("type")
    if expected and not isinstance(value, JSON_TYPES[expected]):
        return [f"{where}: must be {expected}"]
    if isinstance(value, str) and len(value.strip()) < schema.get("minLength", 0):
        return [f"{where}: is empty"]
    if isinstance(value, list):
        few = [f"{where}: needs at least {schema['minItems']}"] if len(value) < schema.get("minItems", 0) else []
        return few + [p for i, item in enumerate(value) for p in schema_problems(item, schema.get("items", {}), f"{where}[{i}]")]
    if not isinstance(value, dict):
        return []
    problems = [f"{where}: `{key}` is missing" for key in schema.get("required", []) if key not in value]
    known, extra = schema.get("properties", {}), schema.get("additionalProperties", True)
    for key, item in value.items():
        if key in known or isinstance(extra, dict):
            problems += schema_problems(item, known.get(key, extra), f"{where}.{key}")
        elif extra is False:
            problems.append(f"{where}: `{key}` is not a known field")
    return problems


# Read starters as text so their comments and layout survive.
def starter_types() -> dict[str, str]:
    """Return {type name: YAML text} from assets/area-types.yaml."""
    parts = TYPE_MARKER.split(TYPES_FILE.read_text(encoding="utf-8"))
    return {name: text.strip() + "\n" for name, text in zip(parts[1::2], parts[2::2])}


# Find values nobody has filled in yet.
def find_placeholders(value: Any, where: str = "design") -> list[str]:
    """Return the path of every value that still starts with [Add."""
    if isinstance(value, str):
        return [where] if PLACEHOLDER in value else []
    pairs = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
    return [p for key, item in pairs for p in find_placeholders(item, f"{where}.{key}" if isinstance(value, dict) else f"{where}[{key}]")]


# Check rules that need more than one field.
def design_problems(design: dict[str, Any]) -> list[str]:
    """Return problems in a design that already fits the schema."""
    problems = [f"{where}: still has [Add ...]" for where in find_placeholders(design)]
    knowledge = design["knowledge"]
    for group in ("knowledge", "skills", "tools"):
        names = [row["name"] for row in design.get(group, [])]
        problems += [f"design.{group}: `{name}` is listed twice" for name in sorted({n for n in names if names.count(n) > 1})]
    default = design["guardrails"]["classification"]
    searched = [row for row in knowledge if "search" in row["use"]]
    problems += [f"design.knowledge: `{row['name']}` is restricted, so it cannot be used for search"
                 for row in searched if row.get("classification", default) == RESTRICTED]
    if design["search"]["source_files"] and not searched:
        problems.append("design.search: source_files is true, but no knowledge is marked for search")
    if searched and not design["search"]["source_files"]:
        problems.append("design.search: knowledge is marked for search, but source_files is false")
    problems += [f"design.tools: `{tool['name']}` changes data, so it needs an approver"
                 for tool in design.get("tools", []) if tool["changes_data"] and not tool.get("approver")]
    expected = {test["expect"] for test in design["tests"]}
    problems += [f"design.tests: add a question with expect: {kind}" for kind in ("answered", "not_known") if kind not in expected]
    return problems


# Check a whole area file; an area without a design is still valid.
def check_manifest(manifest: Path) -> dict[str, Any]:
    """Return {ok, has_design, problems} for one ontology-area.yaml."""
    doc = load_yaml_file(manifest)
    problems = schema_problems(doc, json.loads(SCHEMA_FILE.read_text(encoding="utf-8")))
    has_design = isinstance(doc, dict) and "design" in doc
    if has_design and not problems:
        problems = design_problems(doc["design"])
    return {"ok": not problems, "has_design": has_design, "problems": problems}


# Add a starter by appending text, so comments in the file are kept.
def add_design(manifest: Path, type_name: str) -> dict[str, Any]:
    """Append a starter design. Refuse when the area already has one."""
    starters = starter_types()
    if type_name not in starters:
        return {"ok": False, "problems": [f"unknown type {type_name!r}; choose from {', '.join(starters)}"]}
    if "design" in (load_yaml_file(manifest) or {}):
        return {"ok": False, "problems": ["this area already has a design; edit it instead"]}
    text = manifest.read_text(encoding="utf-8").rstrip("\n")
    manifest.write_text(f"{text}\n\n{starters[type_name]}", encoding="utf-8")
    return {"ok": True, "to_fill_in": find_placeholders(yaml.safe_load(starters[type_name])["design"])}


# Draw what the user approves from the same file the checks use.
def to_mermaid(doc: dict[str, Any]) -> str:
    """Return a flowchart of the design."""
    design, lines = doc["design"], ["flowchart LR"]

    def node(nid: str, text: str, shape: str = '["{}"]') -> None:
        """Add one box with safe text."""
        safe = " ".join(str(text).split()).replace('"', "#quot;").replace("<", "#lt;").replace(">", "#gt;")
        lines.append(f"    {nid}{shape.format(safe)}")

    node("area", doc["title"], '{{{{"{}"}}}}')
    node("claims", "Claims with quotes")
    lines.append("    claims --> area")
    if design["search"]["source_files"]:
        node("files", f"Source-file search: {design['search'].get('store', 'undecided')}", '[("{}")]')
        lines.append("    files -. finds passages .-> area")
    for i, row in enumerate(design["knowledge"]):
        node(f"k{i}", f"{row['name']} ({row['kind']}, {row['authority']})", '[("{}")]')
        lines += [f"    k{i} --> {'claims' if use == 'claims' else 'files'}" for use in row["use"] if use == "claims" or design["search"]["source_files"]]
    node("people", design["audience"], '(["{}"])')
    lines.append("    people -->|asks| area")
    node("reviewer", design["reviewer"], '(["{}"])')
    lines.append("    reviewer -->|approves claims| claims")
    for prefix, group in (("s", "skills"), ("t", "tools")):
        for i, row in enumerate(design.get(group, [])):
            node(f"{prefix}{i}", f"{group[:-1].capitalize()}: {row['name']}", '[["{}"]]')
            if row.get("changes_data"):
                node(f"a{i}", f"Approval: {row['approver']}", '{{"{}"}}')
                lines.append(f"    area --> a{i} --> {prefix}{i}")
            else:
                lines.append(f"    area --> {prefix}{i}")
    return "\n".join(lines)


# Use Git when it is there, so locations mean the same as in sources.yaml.
def repository_root(manifest: Path) -> Path:
    """Return the repository that holds the area, or the area folder."""
    area = manifest.resolve().parent
    found = subprocess.run(["git", "-C", str(area), "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=False)
    return Path(found.stdout.strip()) if found.returncode == 0 else area


# Compare locations the way people write them: a folder covers what is inside it.
def _covers(location: str, path: str) -> bool:
    """Return whether `path` is `location` or sits inside it."""
    folder = location.rstrip("/")
    return path == folder or path.startswith((f"{folder}/", f"{folder}#"))


# Find knowledge that is missing on disk or not registered as a source yet.
def knowledge_steps(design: dict[str, Any], area: Path, repo: Path) -> list[dict[str, str]]:
    """Return one step for each knowledge source that needs work."""
    rows = (load_yaml_file(area_file(area, "sources")) or {}).get("sources") or []
    repo_name = repository_name(repo)
    locators = [str(row.get("locator", "")).removeprefix(f"{repo_name}/") for row in rows]
    steps = []
    for row in design["knowledge"]:
        location = row["location"]
        if "://" not in location and not (repo / location).exists():
            steps.append({"need": f"`{row['name']}` was not found at {location}", "do": "Correct the location, or ask where it is"})
        elif "claims" in row["use"] and not any(_covers(location, item) for item in locators):
            steps.append({"need": f"No claims have been taken from `{row['name']}`",
                          "do": f"Follow references/guided-ingestion.md; merge with --kind {row['kind']}"})
    return steps


# Find search files that are missing or do not cover the design.
def search_steps(design: dict[str, Any], area: Path, repo: Path) -> list[dict[str, str]]:
    """Return the search work left; building always waits for the user."""
    steps, index = [], area / "search-index"
    if design["search"]["claims_and_questions"] and not all((index / f"{name}.npz").is_file() for name in ("claims", "questions")):
        steps.append({"need": "Claims and saved questions are not indexed on this computer",
                      "do": "querying-ontologies: references/embeddings.md. Ask before installing or downloading"})
    if not design["search"]["source_files"]:
        return steps
    wanted = [row["location"] for row in design["knowledge"] if "search" in row["use"] and "://" not in row["location"]]
    listing = area / "vector_manifest.json"
    if design["search"].get("store", "undecided") == "undecided" or not listing.is_file():
        steps.append({"need": "The store or the file list for source search is not decided",
                      "do": "managing-vector-db: references/interactive-setup.md. The user chooses. Suggest: " + ", ".join(wanted)})
        return steps
    data = json.loads(listing.read_text(encoding="utf-8"))
    base = (area / data.get("root", ".")).resolve()
    included = [(base / item).resolve() for item in data.get("include", [])]
    for location in wanted:
        target = (repo / location).resolve()
        if not any(target == item or item in target.parents for item in included):
            steps.append({"need": f"{location} is not in vector_manifest.json",
                          "do": "Agree it with the user, add it, then run managing-vector-db ingest.py"})
    if not any(index.glob("source-files*")):
        steps.append({"need": "Source files are not indexed on this computer", "do": "Run managing-vector-db ingest.py --profile source-files"})
    return steps


# Check that search still finds the evidence each question needs.
def run_tests(manifest: Path) -> dict[str, Any]:
    """Run each question that names expected IDs; list the rest for a person or agent to judge."""
    checked = check_manifest(manifest)
    if not checked["ok"] or not checked["has_design"]:
        return {"ok": False, "problems": checked["problems"] or ["the area has no design"]}
    passed, failed, by_hand = [], [], []
    for test in load_yaml_file(manifest)["design"]["tests"]:
        if not test.get("finds"):
            by_hand.append({"question": test["question"], "expect": test["expect"]})
            continue
        run = subprocess.run([sys.executable, str(QUERY_SCRIPT), "--manifest", str(manifest), "--op", "search", "--strategy", "hybrid",
                              "--query", test["question"], "--json"], capture_output=True, text=True, check=False, timeout=TEST_TIMEOUT_SECONDS)
        try:
            packet = json.loads(run.stdout)
        except json.JSONDecodeError:
            packet = {"ok": False, "status": (run.stderr.strip().splitlines() or ["no output"])[-1]}
        found = {row.get(key) for row in packet.get("results", []) for key in ("id", "subject", "object")}
        missing = [item for item in test["finds"] if item not in found]
        if packet.get("ok") and not missing:
            passed.append(test["question"])
        else:
            failed.append({"question": test["question"], "not_found": missing, "search_status": packet.get("status")})
    return {"ok": not failed, "passed": passed, "failed": failed, "judge_by_hand": by_hand}


# Command line entry point.
def main(argv: list[str] | None = None) -> int:
    """Run one command and print JSON, or Mermaid for `diagram`."""
    parser = argparse.ArgumentParser(description="Check, draw and test the design of an ontology area.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("types", help="list the starter designs")
    helps = {"add": "add a starter design to an area", "check": "check ontology-area.yaml", "diagram": "draw the design",
             "test": "run the test questions"}
    for name, text in helps.items():
        command = commands.add_parser(name, help=text)
        command.add_argument("--manifest", type=Path, required=True)
        if name == "add":
            command.add_argument("--type", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "types":
            result: dict[str, Any] = {"ok": True, "types": list(starter_types())}
        elif args.command == "add":
            result = add_design(args.manifest, args.type)
        elif args.command == "test":
            result = run_tests(args.manifest)
        else:
            result = check_manifest(args.manifest)
            if args.command == "diagram" and result["ok"]:
                if result["has_design"]:
                    print(to_mermaid(load_yaml_file(args.manifest)))
                    return EXIT_OK
                result = {"ok": False, "problems": ["the area has no design to draw"]}
    except (OSError, ValueError, DuplicateKeyError, yaml.YAMLError) as exc:
        print(json.dumps({"ok": False, "problems": [str(exc)]}, indent=2))
        return EXIT_UNREADABLE
    print(json.dumps(result, indent=2))
    return EXIT_OK if result["ok"] else EXIT_ERRORS


if __name__ == "__main__":
    sys.exit(main())
