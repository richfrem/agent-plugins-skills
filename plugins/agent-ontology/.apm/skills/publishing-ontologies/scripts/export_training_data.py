#!/usr/bin/env python3
"""
Purpose:
    Write curated, evidence-backed question and answer examples from a knowledge area as
    chat JSONL for model fine-tuning: train.jsonl, eval.jsonl, provenance.jsonl,
    manifest.json and exclusions.json. Local files only; the area is never changed.
    Contract and selection format: references/training-datasets.md.

Key Input Dependencies:
    - An area folder (`ontology-area.yaml`, ontology, sources, assertions, optional overrides).
    - A selection JSON file with human-approved examples that cite claim ids.
    - exchange.py here; assertions.py, check_sensitivity.py, constants.py, overrides.py,
      validate_ontology.py and yaml_loader.py from ../building-ontologies/scripts. PyYAML.

Usage:
    python3 export_training_data.py digest AREA SELECTION
    python3 export_training_data.py build AREA SELECTION NEW_FOLDER [--strict]
    python3 export_training_data.py verify FOLDER

Exit codes: 0 done, 1 examples excluded with --strict or verify failed, 2 invalid input.

Index:
    SelectionError       raised when the area or the selection cannot be used at all
    Area, load_area      validated area content and the claims visible at the ceiling
    check_selection      validate the selection settings
    evidence_for         excerpts of the cited claims, in a stable order
    build_row            the chat messages for one example
    example_digest       fingerprint a reviewer approves
    exclusion_reasons    every reason to leave one example out
    screen               split the selection into usable rows and exclusions
    question_words       normalised words of a question
    cluster              group rows that must stay on the same side of the split
    assign_splits        choose train or eval for each group
    write_dataset        write one new folder, or nothing
    build, verify        the two main commands
    digests              print the digest of each example for review
    build_parser, main   command line interface
"""

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

_SELF_SCRIPTS = Path(__file__).resolve().parent
_BUILDING_SCRIPTS = _SELF_SCRIPTS.parents[1] / "building-ontologies" / "scripts"
for _p in (_SELF_SCRIPTS, _BUILDING_SCRIPTS):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from assertions import filter_by_classification, load_and_validate_assertions
from check_sensitivity import restricted_markers, scan_text
from constants import CLASSIFICATION_RANK, RETAINED_OUTCOMES
from exchange import digest, unique_fields
from overrides import validate_overrides_doc
from validate_ontology import is_valid_date, validate
from yaml_loader import load_yaml_file

EXPORTER_VERSION = 1
CONTRACT_VERSION = 1
KINDS = ("grounded", "qualified", "abstention")
GENERATION_METHODS = ("human", "llm")
SPLITS = ("train", "eval")
SPLIT_BASES = ("source", "claim")
NEAR_DUPLICATE = 0.8
DATA_FILES = ("train.jsonl", "eval.jsonl", "provenance.jsonl", "exclusions.json")
SELECTION_KEYS = {"version", "destination", "classification", "approved_by", "system", "split", "examples"}
EXAMPLE_KEYS = {"id", "kind", "question", "answer", "claims", "classification", "generated_by", "group", "split", "review"}


# Problems with the whole input; problems with one example become exclusions instead.
class SelectionError(Exception):
    """The area or the selection cannot be used."""


# Area content needed to judge an example.
@dataclass
class Area:
    """Validated claims and sources, and which claims are visible at the ceiling."""

    area_id: str
    claims: dict[str, dict[str, Any]]
    sources: dict[str, dict[str, Any]]
    visible: set[str]
    superseded: set[str]
    markers: dict[str, str]
    patterns: dict[str, re.Pattern[str]]
    snapshot: str
    reserved: list[Path]
    disputes: dict[str, set[str]] = field(default_factory=dict)


# Load with the same validators as the other exporters, then apply the ceiling.
def load_area(folder: Path, ceiling: str) -> Area:
    """Read and validate an area; raise SelectionError when any file is invalid."""
    manifest = load_yaml_file(folder / "ontology-area.yaml")
    paths = {k: (folder / v).resolve() for k, v in manifest["paths"].items() if isinstance(v, str)}
    paths.setdefault("overrides", (folder / "overrides.json").resolve())
    inputs = [paths[k] for k in ("ontology", "sources", "assertions")]
    if not all(p.is_relative_to(folder.resolve()) and p.is_file() for p in inputs):
        raise SelectionError("the area needs ontology, sources and assertions files inside its folder")
    if validate(load_yaml_file(paths["ontology"])).errors:
        raise SelectionError("the ontology is not valid")
    sources, claims, errors = load_and_validate_assertions(paths["sources"], paths["assertions"])
    if errors:
        raise SelectionError("the sources or assertions are not valid")
    overrides: list[dict[str, Any]] = []
    if paths["overrides"].is_file():
        doc = json.loads(paths["overrides"].read_text(encoding="utf-8"))
        if validate_overrides_doc(doc):
            raise SelectionError("the overrides are not valid")
        overrides = doc.get("overrides", [])
        inputs.append(paths["overrides"])
    _, visible, _ = filter_by_classification(sources, claims, ceiling, omit_restricted=True)
    sensitivity = manifest.get("sensitivity") or {}
    area = Area(
        area_id=str(manifest["id"]),
        claims={c["id"]: c for c in claims},
        sources=sources,
        visible={c["id"] for c in visible},
        superseded={str(a) for o in overrides if o.get("status") == "active"
                    for a in o.get("supersedes_assertion_ids") or []},
        markers=restricted_markers(list(sources.values()), ceiling),
        patterns={f"forbidden_pattern[{i}]": re.compile(p)
                  for i, p in enumerate(sensitivity.get("forbidden_patterns") or [])},
        snapshot=digest([hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs]),
        reserved=[paths[k].parent for k in ("graph", "report") if k in paths],
    )
    for claim in claims:
        target = str(claim.get("object", ""))
        if claim["relationship"] == "contradicts" and target.startswith("assertion:"):
            other = target.removeprefix("assertion:")
            area.disputes.setdefault(claim["id"], set()).add(other)
            area.disputes.setdefault(other, set()).add(claim["id"])
    return area


# Settings that apply to the whole export.
def check_selection(doc: Any) -> dict[str, Any]:
    """Return the selection, or raise SelectionError naming the setting to fix."""
    if not isinstance(doc, dict) or set(doc) - SELECTION_KEYS:
        raise SelectionError(f"the selection may only contain: {', '.join(sorted(SELECTION_KEYS))}")
    split = doc.get("split") or {}
    fraction = split.get("eval_fraction", 0.2) if isinstance(split, dict) else None
    system = doc.get("system")
    checks = {
        "version": doc.get("version") == 1,
        "destination (must be `local`)": doc.get("destination") == "local",
        "classification": doc.get("classification") in CLASSIFICATION_RANK,
        "approved_by": isinstance(doc.get("approved_by"), str) and doc["approved_by"].strip(),
        "system": system is None or (isinstance(system, str) and system.strip()),
        "split": isinstance(split, dict) and not set(split) - {"by", "eval_fraction", "seed"}
        and split.get("by", "source") in SPLIT_BASES,
        "split.eval_fraction (above 0, at most 0.5)": type(fraction) is float and 0 < fraction <= 0.5,
        "examples": isinstance(doc.get("examples"), list) and doc["examples"],
    }
    wrong = [name for name, ok in checks.items() if not ok]
    if wrong:
        raise SelectionError(f"missing or invalid in the selection: {', '.join(wrong)}")
    ids = [e.get("id") for e in doc["examples"] if isinstance(e, dict) and isinstance(e.get("id"), str)]
    if len(ids) != len(set(ids)):
        raise SelectionError("example ids must be unique")
    return {**doc, "split": {"by": split.get("by", "source"), "eval_fraction": fraction, "seed": str(split.get("seed", "0"))}}


# Order follows the example's claim list, so reviewers control the numbering.
def evidence_for(example: dict[str, Any], area: Area) -> list[dict[str, Any]]:
    """Return one record per distinct excerpt behind the cited claims."""
    found: list[dict[str, Any]] = []
    for claim_id in example["claims"]:
        for ref in area.claims[claim_id]["evidence_refs"]:
            item = {k: ref.get(k) for k in ("source_id", "revision", "excerpt")}
            if item not in found:
                found.append(item)
    return found


# The model learns to answer from supplied evidence, not to memorise facts.
def build_row(example: dict[str, Any], area: Area, system: str | None) -> dict[str, Any]:
    """Return {"messages": [...]} for one example."""
    lines = [f"[{i}] (revision {e['revision']}) {e['excerpt']}" for i, e in enumerate(evidence_for(example, area), 1)]
    question = "Evidence:\n" + "\n".join(lines) + f"\n\nQuestion: {example['question']}"
    messages = [{"role": "user", "content": question}, {"role": "assistant", "content": example["answer"]}]
    return {"messages": [{"role": "system", "content": system}, *messages] if system else messages}


# Approval covers this exact content; any later change to it needs a new review.
def example_digest(example: dict[str, Any], area: Area, system: str | None) -> str:
    """Return the digest of the row, its labels and the full cited claims."""
    labels = {k: example.get(k) for k in ("id", "kind", "classification", "generated_by", "group")}
    return digest({"row": build_row(example, area, system), "labels": labels,
                   "claims": [area.claims[c] for c in example["claims"]]})


# Shape first: later checks rely on these fields.
def _is_malformed(example: Any) -> bool:
    """Return True when an example lacks a usable field."""
    if not isinstance(example, dict) or set(example) - EXAMPLE_KEYS:
        return True
    claims = example.get("claims")
    return not (
        all(isinstance(example.get(k), str) and example[k].strip() for k in ("id", "question", "answer"))
        and example.get("kind") in KINDS
        and example.get("generated_by") in GENERATION_METHODS
        and example.get("classification") in CLASSIFICATION_RANK
        and isinstance(claims, list) and claims
        and all(isinstance(c, str) for c in claims) and len(set(claims)) == len(claims)
        and example.get("split", "train") in SPLITS
        and isinstance(example.get("group", ""), str)
    )


# Claim checks: visible, reviewed, current and not one side of an open dispute.
def _claim_reasons(example: dict[str, Any], area: Area) -> set[str]:
    """Return the reasons that come from the cited claims."""
    reasons: set[str] = set()
    cited = set(example["claims"])
    rank = CLASSIFICATION_RANK[example["classification"]]
    for claim_id in cited:
        claim = area.claims[claim_id]
        own = [claim[k] for k in ("classification", "export_classification") if k in claim]
        used = [area.sources[r["source_id"]]["export_classification"] for r in claim["evidence_refs"]]
        if claim_id not in area.visible or any(CLASSIFICATION_RANK.get(c, 2) > rank for c in own + used):
            reasons.add("restricted_evidence")
        if claim["review_state"] not in RETAINED_OUTCOMES:
            reasons.add("unreviewed_claim")
        if claim["needs_re_review"]:
            reasons.add("stale_evidence")
        if claim_id in area.superseded:
            reasons.add("superseded_claim")
        against = area.disputes.get(claim_id, set())
        if against - cited or (claim.get("status") == "disputed" and not against):
            reasons.add("undisclosed_dispute")
        if any(not str(r.get("excerpt") or "").strip() for r in claim["evidence_refs"]):
            reasons.add("missing_excerpt")
    return reasons


# All reasons are collected, so one review round can fix an example.
def exclusion_reasons(example: Any, area: Area, selection: dict[str, Any]) -> list[str]:
    """Return why an example is left out; empty when it can be used."""
    if _is_malformed(example):
        return ["malformed_example"]
    if any(c not in area.claims for c in example["claims"]):
        return ["unknown_claim"]
    reasons = _claim_reasons(example, area)
    if CLASSIFICATION_RANK[example["classification"]] > CLASSIFICATION_RANK[selection["classification"]]:
        reasons.add("above_ceiling")
    review = example.get("review")
    review = review if isinstance(review, dict) else {}
    if review.get("outcome") not in RETAINED_OUTCOMES or not str(review.get("by") or "").strip() \
            or not is_valid_date(review.get("on")):
        reasons.add("not_approved")
    elif review.get("digest") != example_digest(example, area, selection.get("system")):
        reasons.add("changed_since_review")
    shown = [m["content"] for m in build_row(example, area, selection.get("system"))["messages"]]
    shown += [example["id"], example.get("group", "")]
    if any(scan_text(text, area.markers, area.patterns) for text in shown):
        reasons.add("sensitive_text")
    return sorted(reasons)


# Exclusions list positions, not ids or text, when naming the example could disclose something.
def screen(selection: dict[str, Any], area: Area) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (usable records, exclusions)."""
    kept: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, example in enumerate(selection["examples"]):
        reasons = exclusion_reasons(example, area, selection)
        row = None
        if not reasons:
            row = build_row(example, area, selection.get("system"))
            if digest(row) in seen:
                reasons = ["duplicate_row"]
        if reasons or row is None:
            named = not {"malformed_example", "sensitive_text", "restricted_evidence", "above_ceiling"} & set(reasons)
            excluded.append({"index": index, **({"id": example["id"]} if named else {}), "reasons": reasons})
            continue
        seen.add(digest(row))
        kept.append({"example": example, "row": row, "evidence": evidence_for(example, area)})
    return kept, excluded


# Word sets make reordered or lightly reworded questions comparable.
def question_words(text: str) -> frozenset[str]:
    """Return the lower-case words of a question."""
    return frozenset(re.findall(r"\w+", text.lower()))


# Union-find over everything that would leak from training into evaluation.
def cluster(kept: list[dict[str, Any]], by: str) -> list[list[int]]:
    """Return groups of row indexes that share a claim, excerpt, group, question or (by source) source."""
    parent = list(range(len(kept)))

    def root(i: int) -> int:
        """Return the representative of row `i`."""
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    owners: dict[tuple[str, str], int] = {}
    words = [question_words(k["example"]["question"]) for k in kept]
    for i, item in enumerate(kept):
        example = item["example"]
        keys = [("claim", c) for c in example["claims"]]
        keys += [("excerpt", " ".join(e["excerpt"].lower().split())) for e in item["evidence"]]
        if by == "source":
            keys += [("source", e["source_id"]) for e in item["evidence"]]
        if example.get("group"):
            keys.append(("group", example["group"]))
        for key in keys:
            parent[root(i)] = root(owners.setdefault(key, i))
        for j in range(i):
            both = words[i] | words[j]
            if not both or len(words[i] & words[j]) / len(both) >= NEAR_DUPLICATE:
                parent[root(i)] = root(j)
    groups: dict[int, list[int]] = {}
    for i in range(len(kept)):
        groups.setdefault(root(i), []).append(i)
    return list(groups.values())


# Hash order makes the choice repeatable without depending on the order of the file.
def assign_splits(kept: list[dict[str, Any]], settings: dict[str, Any]) -> None:
    """Set `split` and `cluster` on every record; whole groups move together."""
    free: list[tuple[str, list[int]]] = []
    held_out = 0
    for members in cluster(kept, settings["by"]):
        name = digest([settings["seed"], min(kept[i]["example"]["id"] for i in members)])[:16]
        pinned = {kept[i]["example"]["split"] for i in members if "split" in kept[i]["example"]}
        if len(pinned) > 1:
            raise SelectionError("related examples are pinned to both train and eval")
        for i in members:
            kept[i].update(cluster=name, split=next(iter(pinned), "train"))
        if pinned == {"eval"}:
            held_out += len(members)
        elif not pinned:
            free.append((name, members))
    target = max(1, round(len(kept) * settings["eval_fraction"]))
    for _, members in sorted(free):
        if held_out + len(members) <= target:
            held_out += len(members)
            for i in members:
                kept[i]["split"] = "eval"
    if not held_out and len(free) > 1:  # every group is larger than the target: take the smallest
        for i in min(free, key=lambda f: (len(f[1]), f[0]))[1]:
            kept[i]["split"] = "eval"
    if {k["split"] for k in kept} != set(SPLITS):
        raise SelectionError(
            "cannot make separate train and eval sets: the usable examples need at least two unrelated groups "
            "(add examples from other sources, or set split.by to `claim`)"
        )


# ASCII escapes keep every row on one line for any reader.
def _jsonl(rows: list[dict[str, Any]]) -> str:
    """Return rows as JSON Lines."""
    return "".join(json.dumps(r, ensure_ascii=True) + "\n" for r in rows)


# A finished folder appears in one step; a failure leaves nothing behind.
def write_dataset(out: Path, kept: list[dict[str, Any]], excluded: list[dict[str, Any]], meta: dict[str, Any], area: Area) -> dict[str, Any]:
    """Write the dataset folder and return its manifest."""
    kept = sorted(kept, key=lambda k: digest(k["row"]))
    provenance: list[dict[str, Any]] = []
    texts: dict[str, str] = {}
    for split in SPLITS:
        rows = [k for k in kept if k["split"] == split]
        texts[f"{split}.jsonl"] = _jsonl([k["row"] for k in rows])
        for line, item in enumerate(rows, start=1):
            example = item["example"]
            provenance.append({
                "id": example["id"], "split": split, "line": line, "row_sha256": digest(item["row"]),
                "cluster": item["cluster"], "kind": example["kind"], "classification": example["classification"],
                "generated_by": example["generated_by"], "review": example["review"],
                "claims": [{"id": c, "review_state": area.claims[c]["review_state"], "sha256": digest(area.claims[c])}
                           for c in example["claims"]],
                "sources": sorted({(e["source_id"], e["revision"]) for e in item["evidence"]}),
            })
    texts["provenance.jsonl"] = _jsonl(provenance)
    texts["exclusions.json"] = json.dumps({"excluded": excluded}, indent=2) + "\n"
    manifest = {
        **meta,
        "counts": {**{s: sum(k["split"] == s for k in kept) for s in SPLITS}, "excluded": len(excluded)},
        "files": {name: hashlib.sha256(text.encode()).hexdigest() for name, text in texts.items()},
    }
    temp = Path(tempfile.mkdtemp(dir=out.parent))
    try:
        for name, text in {**texts, "manifest.json": json.dumps(manifest, indent=2) + "\n"}.items():
            (temp / name).write_bytes(text.encode())
        temp.rename(out)
    except BaseException:
        shutil.rmtree(temp, ignore_errors=True)
        raise
    return manifest


# Main command.
def build(folder: Path, selection_doc: Any, out: Path) -> dict[str, Any]:
    """Export the approved examples to a new folder and return the manifest."""
    selection = check_selection(selection_doc)
    area = load_area(folder, selection["classification"])
    target = out.resolve()
    if out.exists() or not target.parent.is_dir():
        raise SelectionError("the output must be a new folder inside an existing one")
    if any(target.is_relative_to(r) for r in area.reserved):
        raise SelectionError("the output must be outside the area's report and graph folders")
    kept, excluded = screen(selection, area)
    if not kept:
        reasons = sorted({r for e in excluded for r in e["reasons"]})
        raise SelectionError(f"no example can be used ({', '.join(reasons)})")
    assign_splits(kept, selection["split"])
    meta = {
        "contract_version": CONTRACT_VERSION, "exporter_version": EXPORTER_VERSION, "area": area.area_id,
        "classification": selection["classification"], "destination": "local", "approved_by": selection["approved_by"],
        "snapshot_sha256": area.snapshot, "selection_sha256": digest(selection_doc), "split": selection["split"],
    }
    return write_dataset(target, kept, excluded, meta, area)


# Independent check of a finished folder.
def verify(folder: Path) -> list[str]:
    """Return the problems found in an exported folder."""
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    files = manifest.get("files", {})
    if set(files) != set(DATA_FILES) or {p.name for p in folder.iterdir()} != {*DATA_FILES, "manifest.json"}:
        return ["the folder does not contain exactly the expected files"]
    problems = [f"{n} changed after export" for n, h in files.items()
                if hashlib.sha256((folder / n).read_bytes()).hexdigest() != h]
    if problems:
        return problems

    def rows(name: str) -> list[dict[str, Any]]:
        """Return the parsed lines of one file."""
        return [json.loads(line) for line in (folder / name).read_text(encoding="utf-8").split("\n") if line]

    provenance = rows("provenance.jsonl")
    seen: dict[str, dict[str, set[str]]] = {}
    for split in SPLITS:
        mine = [p for p in provenance if p["split"] == split]
        if [digest(r) for r in rows(f"{split}.jsonl")] != [p["row_sha256"] for p in mine]:
            problems.append(f"{split}.jsonl does not match its provenance")
        seen[split] = {"clusters": {p["cluster"] for p in mine}, "claims": {c["id"] for p in mine for c in p["claims"]},
                       "sources": {s[0] for p in mine for s in p["sources"]}}
    names = ["clusters", "claims"] + (["sources"] if manifest["split"]["by"] == "source" else [])
    return problems + [f"train and eval share {n}" for n in names if seen["train"][n] & seen["eval"][n]]


# Reviewers copy the digest into `review.digest` once they approve the example.
def digests(folder: Path, selection_doc: Any) -> list[dict[str, Any]]:
    """Return the current digest of every well-formed example."""
    selection = check_selection(selection_doc)
    area = load_area(folder, selection["classification"])
    return [{"id": e["id"], "digest": example_digest(e, area, selection.get("system"))} for e in selection["examples"]
            if not _is_malformed(e) and all(c in area.claims for c in e["claims"])]


# Command line definition.
def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser."""
    p = argparse.ArgumentParser(description="Export approved ontology examples as chat JSONL.")
    commands = p.add_subparsers(dest="command", required=True)
    for name, text in (("digest", "print the digest a reviewer approves"), ("build", "write a new dataset folder")):
        c = commands.add_parser(name, help=text)
        c.add_argument("area", type=Path)
        c.add_argument("selection", type=Path)
        if name == "build":
            c.add_argument("output", type=Path)
            c.add_argument("--strict", action="store_true", help="exit 1 when any example was excluded")
    commands.add_parser("verify", help="check a dataset folder").add_argument("output", type=Path)
    return p


# Entry point.
def main(argv: list[str] | None = None) -> int:
    """Run one command and return the exit code."""
    a = build_parser().parse_args(argv)
    try:
        if a.command == "verify":
            problems = verify(a.output)
            print(json.dumps({"ok": not problems, "problems": problems}, indent=2))
            return int(bool(problems))
        selection = json.loads(a.selection.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
        if a.command == "digest":
            print(json.dumps(digests(a.area, selection), indent=2))
            return 0
        manifest = build(a.area, selection, a.output)
    except SelectionError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError, re.error) as exc:
        # The message could quote private content, so only the kind of error is shown.
        print(f"ERROR: the input could not be read ({type(exc).__name__})", file=sys.stderr)
        return 2
    print(json.dumps(manifest, indent=2))
    return int(a.strict and manifest["counts"]["excluded"] > 0)


if __name__ == "__main__":
    sys.exit(main())
