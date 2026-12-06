#!/usr/bin/env python3
"""
Purpose:
    Deterministic gate between per-file claim extractions (usually produced by
    cheap read-only subagents) and a knowledge area's `sources.yaml` and
    `assertions.json`. Verifies that every excerpt is a verbatim quote of the
    source file, validates relationships, roles, node IDs and competency
    question IDs, then appends one source per file and atomic assertions.
    Nothing is ever written unless the whole extraction passes.

Key Input Dependencies:
    - PyYAML (`requirements.txt`) for `merge` only; `verify` uses the standard library.
    - constants.py in this folder.
    - An extraction JSON per source file (schema in
      references/subagent-extraction-prompt.md).

Usage:
    python3 ingest_claims.py verify --repo-root <reference-repos/repo> --extraction <file.json> [--json]
    python3 ingest_claims.py set-summary --manifest <ontology-area.yaml> --repo-root <repo> --summary-file <file.json> --id-prefix PCTD
    python3 ingest_claims.py context --manifest <ontology-area.yaml> --out-dir <scratch>
    python3 ingest_claims.py merge --manifest <ontology-area.yaml> --repo-root <reference-repos/repo> --extraction <file.json> --id-prefix PCTD [--classification public] [--dry-run] [--json]

Index:
    MAX_EXCERPT_CHARS                  verbatim excerpt length cap
    normalize_text                     collapse whitespace so quotes survive line wrapping
    slugify                            stable ID fragment from a repo-relative path
    verify_extraction                  return problems for one extraction (no writes)
    build_records                      turn a verified extraction into source + assertion records
    set_summary                        backfill a summary onto an already-merged source
    write_context                      write node_ids.txt and cqs.txt for subagents
    merge_extraction                   append records to the area files (or dry-run)
    main                               CLI entry point
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from constants import (  # noqa: E402
    ASSERTION_RELATIONSHIPS,
    AUTHORITY_ROLES,
    EXPORT_CLASSIFICATIONS,
    IDENTIFIER_PATTERN,
    MAX_SOURCE_SUMMARY_CHARS,
    SOURCE_KINDS,
)

MAX_EXCERPT_CHARS = 180
MIN_SUMMARY_CHARS = 60
CONTEXT_NODE_TYPES = frozenset({"resource", "policy", "capability", "initiative"})
NODE_ID_PATTERN = re.compile(r"^[a-z][a-z_]*:[A-Za-z][A-Za-z0-9_-]*$")
CQ_PATTERN = re.compile(r"^CQ\d+$")
_SPACE_RUN = re.compile(r"\s+")


# Collapse whitespace (including NBSP) so wrapped lines still match a quote.
def normalize_text(text: str) -> str:
    """Return `text` with every whitespace run collapsed to one space."""
    return _SPACE_RUN.sub(" ", text.replace(" ", " ")).strip()


# Build a stable ID fragment from a repo-relative path.
def slugify(path: str) -> str:
    """Return an uppercase ID fragment such as `AZURE-APPLICATION-GATEWAY`."""
    stem = re.sub(r"\.[A-Za-z0-9]+$", "", path)
    stem = re.sub(r"^docs/", "", stem)
    return re.sub(r"[^A-Za-z0-9]+", "-", stem).strip("-").upper()


# Check one claim and return its problems.
def _check_claim(idx: int, claim: Any, body: str, known_cqs: set[str]) -> list[str]:
    """Validate a single claim mapping against the source text."""
    where = f"claims[{idx}]"
    if not isinstance(claim, dict):
        return [f"{where}: must be an object"]
    problems: list[str] = []
    for key in ("subject", "object"):
        if not NODE_ID_PATTERN.match(str(claim.get(key, ""))):
            problems.append(f"{where}: `{key}` must look like `type:Name` (got {claim.get(key)!r})")
    if claim.get("subject") == claim.get("object"):
        problems.append(f"{where}: subject and object are the same node ({claim.get('subject')})")
    if claim.get("relationship") not in ASSERTION_RELATIONSHIPS:
        problems.append(f"{where}: invalid relationship {claim.get('relationship')!r}")
    if claim.get("authority_role") not in AUTHORITY_ROLES:
        problems.append(f"{where}: invalid authority_role {claim.get('authority_role')!r}")
    cqs = claim.get("cq_ids")
    if not isinstance(cqs, list) or not cqs or any(c not in known_cqs for c in cqs):
        problems.append(f"{where}: cq_ids must be a non-empty subset of {sorted(known_cqs)}")
    excerpt = claim.get("excerpt")
    if not isinstance(excerpt, str) or not excerpt.strip():
        return problems + [f"{where}: missing excerpt"]
    if len(excerpt) > MAX_EXCERPT_CHARS:
        problems.append(f"{where}: excerpt is {len(excerpt)} chars (max {MAX_EXCERPT_CHARS})")
    if normalize_text(excerpt) not in body:
        problems.append(f"{where}: excerpt is not a verbatim quote of the file: {excerpt[:70]!r}")
    return problems


# Check the per-file summary a worker writes alongside its claims.
def _check_summary(summary: Any, required: bool) -> list[str]:
    """Return problems for a missing, too-short or too-long `summary`."""
    if not isinstance(summary, str) or not summary.strip():
        return ["missing `summary` (dense digest of the whole file)"] if required else []
    size = len(summary.strip())
    if size < MIN_SUMMARY_CHARS:
        return [f"summary is {size} chars (min {MIN_SUMMARY_CHARS}); say what the file defines and requires"]
    if size > MAX_SOURCE_SUMMARY_CHARS:
        return [f"summary is {size} chars (max {MAX_SOURCE_SUMMARY_CHARS})"]
    return []


# Verify one extraction against the file it claims to quote.
def verify_extraction(extraction: dict[str, Any], repo_root: Path, known_cqs: set[str]) -> list[str]:
    """Return a list of problems; an empty list means the extraction is safe to merge."""
    path = extraction.get("path")
    claims = extraction.get("claims")
    if not isinstance(path, str) or not isinstance(claims, list):
        return ["extraction needs string `path` and list `claims`"]
    target = (repo_root / path).resolve()
    if repo_root.resolve() not in target.parents or not target.is_file():
        return [f"path does not resolve to a file inside the repo root: {path}"]
    body = normalize_text(target.read_text(encoding="utf-8", errors="replace"))
    problems = _check_summary(extraction.get("summary"), required=bool(claims))
    for idx, claim in enumerate(claims):
        problems.extend(_check_claim(idx, claim, body, known_cqs))
    return problems


# Read the short git SHA of the reference repo.
def _repo_revision(repo_root: Path) -> str:
    """Return `git rev-parse --short HEAD` for `repo_root`."""
    out = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", "--short", "HEAD"],
        check=True, capture_output=True, text=True,
    )
    return out.stdout.strip()


# Locator recorded on the source: the original document if the extraction names one, else repo/path.
def _locator(extraction: dict[str, Any], repo_root: Path) -> str:
    """Return the extraction's own `locator` (for example a PDF name or URL) or `<repo>/<path>`."""
    declared = extraction.get("locator")
    if isinstance(declared, str) and declared.strip() and "/Users/" not in declared:
        return " ".join(declared.split())
    return f"{repo_root.name}/{extraction['path']}"


# Turn a verified extraction into one source plus its assertions.
def build_records(
    extraction: dict[str, Any], repo_root: Path, id_prefix: str, classification: str, revision: str,
    kind: str = "doc",
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build the `sources.yaml` entry and `assertions.json` entries for one file."""
    slug = slugify(extraction["path"])
    source_id = f"SRC-{id_prefix}-{slug}"
    source = {
        "id": source_id,
        "title": extraction.get("title") or extraction["path"],
        "kind": kind,
        "locator": _locator(extraction, repo_root),
        "revision": revision,
        "export_classification": classification,
    }
    if isinstance(extraction.get("summary"), str) and extraction["summary"].strip():
        source["summary"] = " ".join(extraction["summary"].split())
    assertions: list[dict[str, Any]] = []
    for num, claim in enumerate(extraction["claims"], start=1):
        ref: dict[str, str] = {"source_id": source_id, "revision": revision, "excerpt": claim["excerpt"]}
        if claim.get("heading"):
            ref["heading"] = claim["heading"]
        assertions.append({
            "id": f"ASN-{id_prefix}-{slug}-{num:02d}",
            "subject": claim["subject"],
            "relationship": claim["relationship"],
            "object": claim["object"],
            "established_by": "agent_proposed",
            "authority_role": claim["authority_role"],
            "cq_ids": claim["cq_ids"],
            "evidence_refs": [ref],
        })
    return source, assertions


# Load existing node IDs and competency question IDs for an area.
def _area_context(manifest: Path) -> tuple[dict[str, Any], set[str], set[str], set[str]]:
    """Return (manifest paths, known CQ IDs, known node IDs, existing source IDs)."""
    import yaml  # lazy: `verify` must run on a bare interpreter

    area = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    base = manifest.parent
    paths = {key: base / rel for key, rel in area["paths"].items()}
    ontology = yaml.safe_load(paths["ontology"].read_text(encoding="utf-8"))
    cqs = {str(q.get("id")) for q in ontology.get("competency_questions", []) if isinstance(q, dict)}
    cqs = {c for c in cqs if CQ_PATTERN.match(c)}
    nodes: set[str] = set()
    if paths["graph"].exists():
        graph = json.loads(paths["graph"].read_text(encoding="utf-8"))
        nodes = {n["id"] for n in graph.get("nodes", [])}
    sources = yaml.safe_load(paths["sources"].read_text(encoding="utf-8"))["sources"] or []
    return paths, cqs, nodes, {s["id"] for s in sources}


# Append records to the area files, or only report what would change.
def merge_extraction(
    manifest: Path, repo_root: Path, extraction: dict[str, Any], id_prefix: str,
    classification: str, dry_run: bool, revision: str | None = None, kind: str = "doc",
) -> dict[str, Any]:
    """Verify then append one extraction; return a result summary (never partial writes).

    `revision` overrides the Git revision for sources that are not Git repos (converted PDFs,
    web exports); `kind` is a `SOURCE_KINDS` value.
    """
    if kind not in SOURCE_KINDS:
        return {"ok": False, "problems": [f"kind {kind!r} is not one of {sorted(SOURCE_KINDS)}"]}
    paths, cqs, nodes, source_ids = _area_context(manifest)
    problems = verify_extraction(extraction, repo_root, cqs)
    if problems:
        return {"ok": False, "problems": problems}
    try:
        revision = revision or _repo_revision(repo_root)
    except (subprocess.CalledProcessError, OSError):
        return {"ok": False, "problems": ["not a Git repo; pass --revision (a date, version or SHA-256 prefix)"]}
    source, assertions = build_records(extraction, repo_root, id_prefix, classification, revision, kind)
    if source["id"] in source_ids:
        return {"ok": False, "problems": [f"source {source['id']} already exists; remove it first to re-ingest"]}
    used = {n for a in assertions for n in (a["subject"], a["object"])}
    result = {
        "ok": True, "source_id": source["id"], "assertions": len(assertions),
        "new_nodes": sorted(used - nodes), "dry_run": dry_run,
    }
    if dry_run:
        return result
    import yaml

    with paths["sources"].open("a", encoding="utf-8") as handle:
        handle.write(yaml.safe_dump([source], sort_keys=False, allow_unicode=True, width=1000))
    doc = json.loads(paths["assertions"].read_text(encoding="utf-8"))
    doc["assertions"].extend(assertions)
    paths["assertions"].write_text(json.dumps(doc, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    return result


# Backfill `summary` onto an already-merged source, by repo-relative file path.
def set_summary(manifest: Path, repo_root: Path, payload: dict[str, Any], id_prefix: str) -> dict[str, Any]:
    """Insert `summary` under the matching source in `sources.yaml` without reformatting the file."""
    paths, _cqs, _nodes, source_ids = _area_context(manifest)
    problems = _check_summary(payload.get("summary"), required=True)
    path = payload.get("path")
    if not isinstance(path, str) or not (repo_root / path).is_file():
        problems.append(f"path does not resolve to a file inside the repo root: {path}")
    source_id = f"SRC-{id_prefix}-{slugify(str(path))}"
    if source_id not in source_ids:
        problems.append(f"no merged source {source_id}; merge its claims first")
    if problems:
        return {"ok": False, "problems": problems}
    text = paths["sources"].read_text(encoding="utf-8")
    pattern = re.compile(rf"(^- id: {re.escape(source_id)}\n(?:  .*\n)*?)(?=- id: |\Z)", re.M)
    match = pattern.search(text)
    if not match or "  summary:" in match.group(1):
        return {"ok": False, "problems": [f"{source_id}: record not found or already has a summary"]}
    import yaml

    line = yaml.safe_dump({"summary": " ".join(payload["summary"].split())}, allow_unicode=True, width=1000)
    paths["sources"].write_text(text[:match.end(1)] + "  " + line + text[match.end(1):], encoding="utf-8")
    return {"ok": True, "source_id": source_id}


# Write the context files subagents read before extracting.
def write_context(manifest: Path, out_dir: Path) -> dict[str, int]:
    """Write `node_ids.txt` and `cqs.txt` for workers; return counts."""
    import yaml

    paths, _cqs, nodes, _sources = _area_context(manifest)
    ontology = yaml.safe_load(paths["ontology"].read_text(encoding="utf-8"))
    cq_lines = [f"{q['id']}: {q.get('question') or q.get('text')}" for q in ontology["competency_questions"]]
    node_ids = sorted(n for n in nodes if n.split(":")[0] in CONTEXT_NODE_TYPES)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "node_ids.txt").write_text("\n".join(node_ids) + "\n", encoding="utf-8")
    (out_dir / "cqs.txt").write_text("\n".join(cq_lines) + "\n", encoding="utf-8")
    return {"nodes": len(node_ids), "cqs": len(cq_lines)}


# Build the CLI parser.
def _parser() -> argparse.ArgumentParser:
    """Return the argument parser for `verify` and `merge`."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("verify", "merge"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--repo-root", required=True, type=Path)
        cmd.add_argument("--extraction", required=True, type=Path)
        cmd.add_argument("--manifest", required=(name == "merge"), type=Path)
        cmd.add_argument("--json", action="store_true")
    setter = sub.add_parser("set-summary")
    setter.add_argument("--manifest", required=True, type=Path)
    setter.add_argument("--repo-root", required=True, type=Path)
    setter.add_argument("--summary-file", required=True, type=Path)
    setter.add_argument("--id-prefix", required=True)
    ctx = sub.add_parser("context")
    ctx.add_argument("--manifest", required=True, type=Path)
    ctx.add_argument("--out-dir", required=True, type=Path)
    merge = sub.choices["merge"]
    merge.add_argument("--id-prefix", required=True)
    merge.add_argument("--classification", default="public", choices=sorted(EXPORT_CLASSIFICATIONS))
    merge.add_argument("--dry-run", action="store_true")
    merge.add_argument("--revision", default=None, help="revision for non-Git sources (date, version, hash)")
    merge.add_argument("--kind", default="doc", choices=sorted(SOURCE_KINDS))
    return parser


# CLI entry point.
def main(argv: list[str] | None = None) -> int:
    """Run `verify` or `merge`; exit 0 ok, 1 problems, 2 unreadable input."""
    args = _parser().parse_args(argv)
    if args.command == "set-summary":
        payload = json.loads(args.summary_file.read_text(encoding="utf-8"))
        result = set_summary(args.manifest, args.repo_root, payload, args.id_prefix)
        print(json.dumps(result))
        return 0 if result["ok"] else 1
    if args.command == "context":
        print(json.dumps(write_context(args.manifest, args.out_dir)))
        return 0
    try:
        extraction = json.loads(args.extraction.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"unreadable extraction: {exc}", file=sys.stderr)
        return 2
    if args.command == "verify":
        problems = verify_extraction(extraction, args.repo_root, {f"CQ{i}" for i in range(1, 11)})
        result: dict[str, Any] = {"ok": not problems, "problems": problems}
    else:
        if not re.match(IDENTIFIER_PATTERN, args.id_prefix):
            print("invalid --id-prefix", file=sys.stderr)
            return 2
        result = merge_extraction(args.manifest, args.repo_root, extraction, args.id_prefix,
                                  args.classification, args.dry_run, args.revision, args.kind)
    print(json.dumps(result, indent=2) if args.json else result)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
