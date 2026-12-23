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
    python3 ingest_claims.py render-prompt --repo-root <repo> --path <repo-relative file> --scratch-dir <dir> [--slug <slug>] [--review]
    python3 ingest_claims.py twins --manifest <ontology-area.yaml> --extraction-dir <dir>
    python3 ingest_claims.py rename [--extraction-dir <dir>] [--assertions <area>/assertions.json] --map <rename-map.json>
    python3 ingest_claims.py pre-extract --repo-root <repo> --path <repo-relative file> [--cq CQ1] [--out <file.json>]
    python3 ingest_claims.py check-quotes --manifest <ontology-area.yaml> --repo-root <repo>
    python3 ingest_claims.py merge --manifest <ontology-area.yaml> --repo-root <reference-repos/repo> --extraction <file.json> --id-prefix PCTD [--classification public] [--kind doc] [--revision <v>] [--allow-twins] [--require-wave] [--dry-run] [--json]
    python3 ingest_claims.py merge ... --source-id SRC-README   # add claims to a file that is already registered

Index:
    MAX_EXCERPT_CHARS                  verbatim excerpt length cap
    normalize_text                     collapse whitespace so quotes survive line wrapping
    slugify                            stable ID fragment from a repo-relative path
    verify_extraction                  return problems for one extraction (no writes)
    build_records                      turn a verified extraction into source + assertion records
    check_quotes                       report saved quotes that are no longer in their source files
    set_summary                        backfill a summary onto an already-merged source
    write_context                      write node_ids.txt and cqs.txt for subagents
    render_prompt                      write one worker prompt file from the reference prompt block
    find_twins                         list near-duplicate node IDs across extractions and the area
    rename_nodes                       apply an ID rename map to extractions and drop self-edges
    rename_in_assertions               apply an ID rename map to an area's assertions.json
    _attach_to_source                  point new claims at a source that is already registered
    merge_extraction                   append records to the area files (or dry-run)
    main                               CLI entry point
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import textwrap
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from constants import (  # noqa: E402
    ALLOWED_CLAIM_NODE_TYPES,
    ASSERTION_RELATIONSHIPS,
    AUTHORITY_ROLES,
    CONFIDENCE_VALUES,
    ESTABLISHED_BY_VALUES,
    EXPORT_CLASSIFICATIONS,
    HUMAN_AUTHORITY_ROLE,
    HUMAN_ESTABLISHED_BY,
    IDENTIFIER_PATTERN,
    MAX_SOURCE_SUMMARY_CHARS,
    SOURCE_KINDS,
)
from workspace import area_file, elsewhere, repository_name, source_path

MAX_EXCERPT_CHARS = 180
AFTER_MERGE_STEPS = [
    "After an inventory source, first run filter_inventory_scope.py to drop systems of out-of-scope owners.",
    "Run workflow_gate.py finalize --manifest <area>/ontology-area.yaml (kinds, titles, validate, audits, export); in a wave, record merge first.",
    "Read both saved audit reports: check islands, orphans, weak_systems, near_duplicate_ids and smells for the new nodes.",
    "For each new organization or role with one link, run lookup_term.py in the manuals and link it to the procedures, systems or documents it takes part in.",
    "If you changed any claim, run finalize again (in a wave, record merge again first).",
    "Add a row to the catches table in references/domain-analysis.md for anything the audit found.",
]
MIN_SUMMARY_CHARS = 60
CONTEXT_NODE_TYPES = frozenset({"resource", "policy", "capability", "initiative", "organization", "role", "domain"})
PROMPT_REFERENCE = "references/subagent-extraction-prompt.md"
REVIEW_PROMPT_REFERENCE = "references/claim-review-prompt.md"
REVIEW_DIR = "reviews"
PROMPT_BLOCK_PATTERN = r"## The prompt\n\n```text\n(.*?)\n```"
TWIN_MIN_NAME_LENGTH = 8
TWIN_LENGTH_SLACK = 6
TWIN_MIN_WORD_OVERLAP = 0.75
TWIN_MIN_WORDS = 3
CAMEL_WORD_PATTERN = r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+"
NODE_ID_PATTERN = re.compile(r"^[a-z][a-z_]*:[A-Za-z][A-Za-z0-9_-]*$")
CQ_PATTERN = re.compile(r"^CQ(?:[A-Za-z0-9_-]+)$")
_SPACE_RUN = re.compile(r"\s+")


# Collapse whitespace (including NBSP) so wrapped lines still match a quote.
def normalize_text(text: str) -> str:
    """Return `text` with every whitespace run collapsed to one space."""
    return _SPACE_RUN.sub(" ", text.replace(" ", " ")).strip()


# Build a stable ID fragment from a repo-relative path.
def slugify(path: str, full: bool = False) -> str:
    """Return an uppercase ID fragment such as `AZURE-APPLICATION-GATEWAY`.

    The short form drops the extension and a leading `docs/`. `full=True` keeps both, so
    `docs/README.md` and `README.md` (or `a.tf` and `a.sh`) get different IDs; it is the
    fallback when the short form is already taken by a different file.
    """
    stem = path
    if not full:
        stem = re.sub(r"\.[A-Za-z0-9]+$", "", stem)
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
        val = str(claim.get(key, ""))
        if not NODE_ID_PATTERN.match(val):
            problems.append(f"{where}: `{key}` must look like `type:Name` (got {claim.get(key)!r})")
        else:
            prefix = val.split(":", 1)[0]
            if prefix not in ALLOWED_CLAIM_NODE_TYPES and prefix != "assertion":
                problems.append(f"{where}: NOT_IN_SCHEMA `{key}` type {prefix!r} is not in {sorted(ALLOWED_CLAIM_NODE_TYPES)}")
    if claim.get("subject") == claim.get("object"):
        problems.append(f"{where}: subject and object are the same node ({claim.get('subject')})")
    if claim.get("relationship") not in ASSERTION_RELATIONSHIPS:
        problems.append(f"{where}: invalid relationship {claim.get('relationship')!r}")
    if claim.get("authority_role") not in AUTHORITY_ROLES:
        problems.append(f"{where}: invalid authority_role {claim.get('authority_role')!r}")
    if "established_by" in claim and claim["established_by"] not in ESTABLISHED_BY_VALUES:
        problems.append(f"{where}: invalid established_by {claim.get('established_by')!r}")
    if claim.get("authority_role") == HUMAN_AUTHORITY_ROLE or claim.get("established_by") == HUMAN_ESTABLISHED_BY:
        problems.append(f"{where}: an extraction cannot record a human decision; use overrides.py or apply_corrections.py")
    if "confidence" in claim and claim["confidence"] not in CONFIDENCE_VALUES:
        problems.append(f"{where}: invalid confidence {claim.get('confidence')!r}")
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
    return f"{repository_name(repo_root)}/{extraction['path']}"


# Find 1-based line number of `excerpt` in `raw_text`, or None if wrapped/unmatched.
def _find_line_start(raw_text: str, excerpt: str) -> int | None:
    """Return 1-based starting line number of `excerpt` inside `raw_text`."""
    idx = raw_text.find(excerpt)
    if idx != -1:
        return raw_text.count("\n", 0, idx) + 1
    norm_excerpt = normalize_text(excerpt)
    for lineno, line in enumerate(raw_text.splitlines(), start=1):
        if norm_excerpt in normalize_text(line):
            return lineno
    return None


# Short SHA-256 digest of normalized file text for content-drift detection.
def _content_sha256(raw_text: str) -> str:
    """Return 12-char hex SHA-256 of normalized `raw_text`."""
    return hashlib.sha256(normalize_text(raw_text).encode("utf-8")).hexdigest()[:12]


# Load area-level aliases.json replacement map (old_id -> canonical_id) if present.
def _load_replacement_map(manifest: Path) -> dict[str, str]:
    """Return {retired_or_alias_id: canonical_id} from `aliases.json` next to `manifest`."""
    aliases_path = area_file(manifest.resolve().parent, "aliases")
    if not aliases_path.exists():
        return {}
    raw = json.loads(aliases_path.read_text(encoding="utf-8"))
    repl: dict[str, str] = {}
    for canonical, entries in (raw if isinstance(raw, dict) else {}).items():
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if isinstance(entry, dict) and isinstance(entry.get("replaced_by"), str) and isinstance(entry.get("literal_form"), str):
                repl[entry["literal_form"]] = entry["replaced_by"]
            elif isinstance(entry, dict) and entry.get("predicate") == "exact" and isinstance(entry.get("literal_form"), str) and ":" in entry["literal_form"]:
                repl[entry["literal_form"]] = canonical
    return repl


# Turn a verified extraction into one source plus its assertions.
def build_records(
    extraction: dict[str, Any], repo_root: Path, id_prefix: str, classification: str, revision: str,
    kind: str = "doc", full_slug: bool = False, replacement_map: dict[str, str] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build the `sources.yaml` entry and `assertions.json` entries for one file."""
    slug = slugify(extraction["path"], full=full_slug)
    source_id = f"SRC-{id_prefix}-{slug}"
    target = (repo_root / extraction["path"]).resolve()
    raw_text = target.read_text(encoding="utf-8", errors="replace") if target.is_file() else ""
    source: dict[str, Any] = {
        "id": source_id,
        "title": extraction.get("title") or extraction["path"],
        "kind": kind,
        "locator": _locator(extraction, repo_root),
        "revision": revision,
        "export_classification": classification,
    }
    if raw_text:
        source["content_sha256"] = _content_sha256(raw_text)
    if isinstance(extraction.get("summary"), str) and extraction["summary"].strip():
        source["summary"] = " ".join(extraction["summary"].split())
    repl = replacement_map or {}
    assertions: list[dict[str, Any]] = []
    num = 0
    today = date.today().isoformat()
    for claim in extraction["claims"]:
        subj = repl.get(claim["subject"], claim["subject"])
        obj = repl.get(claim["object"], claim["object"])
        if subj == obj:
            continue
        num += 1
        ref: dict[str, Any] = {"source_id": source_id, "revision": revision, "excerpt": claim["excerpt"]}
        if claim.get("heading"):
            ref["heading"] = claim["heading"]
        line_start = _find_line_start(raw_text, claim["excerpt"]) if raw_text else None
        if line_start is not None:
            ref["line_start"] = line_start
        rec: dict[str, Any] = {
            "id": f"ASN-{id_prefix}-{slug}-{num:02d}",
            "subject": subj,
            "relationship": claim["relationship"],
            "object": obj,
            "established_by": claim.get("established_by", "agent_proposed"),
            "authority_role": claim["authority_role"],
            "cq_ids": claim["cq_ids"],
            "evidence_refs": [ref],
            "created_on": today,
            "updated_on": today,
        }
        for key in ("confidence", "label", "description"):
            if claim.get(key):
                rec[key] = claim[key]
        assertions.append(rec)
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


# Map source id to locator, so a short-ID clash between two different files can be told from a re-ingest.
def _source_locators(sources_file: Path) -> dict[str, str]:
    """Return {source id: locator} from `sources.yaml`."""
    import yaml

    rows = yaml.safe_load(sources_file.read_text(encoding="utf-8"))["sources"] or []
    return {s["id"]: str(s.get("locator", "")) for s in rows}


def _append_registry_entry(text: str, source: dict[str, Any]) -> str:
    """Preserve list indentation and adjacent keys. Validate the prospective document."""
    import yaml

    doc = yaml.safe_load(text)
    sequence = next(value for key, value in yaml.compose(text).value if key.value == "sources")
    entries = doc["sources"] or []
    doc["sources"] = [*entries, source]
    if not entries:
        return yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=1000)
    if sequence.flow_style:
        end = sequence.end_mark.index - 1
        separator = " " if text[:end].rstrip().endswith(",") else ", "
        candidate = text[:end] + separator + json.dumps(source, ensure_ascii=False) + text[end:]
    else:
        end = sequence.end_mark.index
        if text[end - sequence.end_mark.column:end].isspace():
            end -= sequence.end_mark.column
        item = yaml.safe_dump([source], sort_keys=False, allow_unicode=True, width=1000)
        prefix = text[:end]
        candidate = prefix + ("" if prefix.endswith("\n") else "\n")
        candidate += textwrap.indent(item, " " * sequence.start_mark.column) + text[end:]
    if yaml.safe_load(candidate) != doc:
        raise ValueError("Cannot preserve existing source registry")
    return candidate


# Quotes are only safe under the recorded revision if the file is still the same.
def _attach_to_source(
    source_id: str, path: str, repo_root: Path, sources_file: Path, assertions_file: Path,
    assertions: list[dict[str, Any]],
) -> list[str]:
    """Point `assertions` at a registered source and number them after its claims; return problems."""
    import yaml

    rows = yaml.safe_load(sources_file.read_text(encoding="utf-8"))["sources"] or []
    source = next((s for s in rows if s["id"] == source_id), None)
    if source is None:
        return [f"source {source_id} is not registered"]
    if source_path(source.get("locator"), repository_name(repo_root)) != path:
        return [f"source {source_id} is {source.get('locator')}, not {path}"]
    revision = str(source["revision"])
    same = subprocess.run(["git", "-C", str(repo_root), "diff", "--quiet", revision, "--", path], capture_output=True)
    if same.returncode != 0:
        return [f"{path} changed after revision {revision} of {source_id}, or that revision is unknown; "
                "revise the source first (adding-sources-and-discovery.md, Revising an existing source)"]
    used = {a["id"] for a in json.loads(assertions_file.read_text(encoding="utf-8"))["assertions"]}
    for claim in assertions:
        stem, number = claim["id"].rsplit("-", 1)
        n = int(number)
        while f"{stem}-{n:02d}" in used:
            n += 1
        claim["id"] = f"{stem}-{n:02d}"
        used.add(claim["id"])
        for ref in claim["evidence_refs"]:
            ref.update(source_id=source_id, revision=revision)
    return []


# Record when a registered file was read and checked, so it is not assessed again.
def _stamp_source(text: str, source_id: str, fields: dict[str, str]) -> str:
    """Set `fields` on one `sources` entry, keeping the rest of the file as written."""
    import yaml

    sequence = next(value for key, value in yaml.compose(text).value if key.value == "sources")
    expected = yaml.safe_load(text)
    index = next(i for i, row in enumerate(expected["sources"]) if row["id"] == source_id)
    if all(expected["sources"][index].get(key) == value for key, value in fields.items()):
        return text
    expected["sources"][index].update(fields)
    node = sequence.value[index]
    if node.flow_style:
        candidate = yaml.safe_dump(expected, sort_keys=False, allow_unicode=True, width=1000)
    else:
        start, end = node.start_mark.index, node.end_mark.index
        pad = " " * node.start_mark.column
        lines = text[start:end].rstrip().split("\n")
        lines = [line for line in lines if not any(line.startswith(f"{pad}{key}:") for key in fields)]
        lines += [f"{pad}{key}: {json.dumps(value)}" for key, value in fields.items()]
        rest = text[start:end][len(text[start:end].rstrip()):]
        candidate = text[:start] + "\n".join(lines) + rest + text[end:]
    if yaml.safe_load(candidate) != expected:
        raise ValueError("Cannot preserve existing source registry")
    return candidate


# A change that leaves every saved quote in place needs no new reading.
def confirm_source(manifest: Path, repo_root: Path, source_id: str, checked: bool = False) -> dict[str, Any]:
    """Move a source to the current commit when all its quotes still hold; otherwise list what broke."""
    paths = _area_context(manifest)[0]
    import yaml

    rows = yaml.safe_load(paths["sources"].read_text(encoding="utf-8"))["sources"] or []
    source = next((s for s in rows if s["id"] == source_id), None)
    if source is None:
        return {"ok": False, "problems": [f"source {source_id} is not registered"]}
    path = source_path(source.get("locator"), repository_name(repo_root))
    target = repo_root / path
    if not target.is_file():
        return {"ok": False, "problems": [f"{path} is not a file in this repository"]}
    if subprocess.run(["git", "-C", str(repo_root), "diff", "--quiet", "HEAD", "--", path], capture_output=True).returncode:
        return {"ok": False, "problems": [f"{path} has uncommitted changes; commit them first"]}
    text = target.read_text(encoding="utf-8", errors="replace")
    body = normalize_text(text)
    claims = json.loads(paths["assertions"].read_text(encoding="utf-8"))["assertions"]
    lost = [c["id"] for c in claims for ref in c.get("evidence_refs", [])
            if ref.get("source_id") == source_id and normalize_text(str(ref.get("excerpt", ""))) not in body]
    if lost:
        return {"ok": False, "problems": [f"quotes no longer in {path}: {', '.join(lost)}; revise these claims"]}
    today = date.today().isoformat()
    fields = {"revision": _repo_revision(repo_root), "content_sha256": _content_sha256(text), "read_on": today}
    if checked:
        fields["checked_on"] = today
    paths["sources"].write_text(_stamp_source(paths["sources"].read_text(encoding="utf-8"), source_id, fields), encoding="utf-8")
    return {"ok": True, "source_id": source_id, **fields}


# Give a worker only what is new, so a small edit does not cost a full reading.
def changes_note(manifest: Path, repo_root: Path, source_id: str, path: str) -> str:
    """Return prompt text holding the diff since the source's recorded revision."""
    import yaml

    rows = yaml.safe_load(_area_context(manifest)[0]["sources"].read_text(encoding="utf-8"))["sources"] or []
    source = next((s for s in rows if s["id"] == source_id), None)
    if source is None:
        raise ValueError(f"source {source_id} is not registered")
    done = subprocess.run(["git", "-C", str(repo_root), "diff", "-U5", str(source["revision"]), "--", path],
                          capture_output=True, text=True)
    if done.returncode or not done.stdout.strip():
        raise ValueError(f"no changes to {path} since revision {source['revision']}")
    return ("\nONLY WHAT CHANGED: this file was read before. Do not read it all again. Take claims only from the added "
            "lines below (those starting with +), quoting them without the +. Removed lines are context, not facts. "
            "If nothing new is stated, return an empty claims list.\n\n" + done.stdout)


# Append records to the area files, or only report what would change.
def merge_extraction(
    manifest: Path, repo_root: Path, extraction: dict[str, Any], id_prefix: str,
    classification: str, dry_run: bool, revision: str | None = None, kind: str = "doc",
    allow_twins: bool = False, attach_to: str | None = None, checked: bool = False,
) -> dict[str, Any]:
    """Verify then append one extraction; return a result summary (never partial writes).

    `revision` overrides the Git revision for sources that are not Git repos (converted PDFs,
    web exports); `kind` is a `SOURCE_KINDS` value. `attach_to` adds the claims to that
    registered source. The source is stamped with `read_on`, `read_by` when the extraction
    names its reader, and `checked_on` when `checked` says a second reader reviewed the claims.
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
    repl = _load_replacement_map(manifest)
    source, assertions = build_records(
        extraction, repo_root, id_prefix, classification, revision, kind, replacement_map=repl
    )
    locators = _source_locators(paths["sources"])
    if attach_to:
        problems = _attach_to_source(
            attach_to, extraction["path"], repo_root, paths["sources"], paths["assertions"], assertions
        )
        if problems:
            return {"ok": False, "problems": problems}
        source["id"] = attach_to
    elif source["id"] in source_ids:
        if locators.get(source["id"]) == source["locator"]:
            return {"ok": False, "problems": [f"source {source['id']} already exists; pass --source-id to add claims to it"]}
        # Same short ID, different file (for example docs/README.md vs README.md): use the full-path ID.
        source, assertions = build_records(
            extraction, repo_root, id_prefix, classification, revision, kind, full_slug=True, replacement_map=repl
        )
        if source["id"] in source_ids:
            return {"ok": False, "problems": [f"source {source['id']} already exists; pass --source-id to add claims to it"]}
    used = {n for a in assertions for n in (a["subject"], a["object"])}
    known_nodes = set(nodes)
    if paths["assertions"].exists():
        raw_asns = json.loads(paths["assertions"].read_text(encoding="utf-8"))
        for asn in raw_asns.get("assertions", []) if isinstance(raw_asns, dict) else []:
            if isinstance(asn, dict):
                for key in ("subject", "object"):
                    if isinstance(asn.get(key), str):
                        known_nodes.add(asn[key])
    existing_by_key = {(n.split(":", 1)[0], _node_key(n)): n for n in known_nodes if ":" in n}
    suggested_renames = {
        n: existing_by_key[(n.split(":", 1)[0], _node_key(n))]
        for n in sorted(used - known_nodes)
        if ":" in n and (n.split(":", 1)[0], _node_key(n)) in existing_by_key
    }
    if suggested_renames and not allow_twins:
        return {
            "ok": False,
            "problems": [
                f"exact-key twin node(s) detected: {suggested_renames}; rename or pass --allow-twins"
            ],
            "suggested_renames": suggested_renames,
        }
    result = {
        "ok": True, "source_id": source["id"], "assertions": len(assertions),
        "new_nodes": sorted(used - nodes), "dry_run": dry_run,
        "next_steps": AFTER_MERGE_STEPS,
    }
    import yaml

    today = date.today().isoformat()
    stamp = {"read_on": today}
    reader = extraction.get("read_by")
    if isinstance(reader, str) and reader.strip():
        stamp["read_by"] = " ".join(reader.split())
    if checked:
        stamp["checked_on"] = today
    try:
        registry = paths["sources"].read_text(encoding="utf-8")
        if attach_to:
            registry = _stamp_source(registry, attach_to, stamp)
        else:
            registry = _append_registry_entry(registry, {**source, **stamp})
    except (ValueError, yaml.YAMLError) as exc:
        return {"ok": False, "problems": [str(exc)]}
    if dry_run:
        return result
    doc = json.loads(paths["assertions"].read_text(encoding="utf-8"))
    paths["sources"].write_text(registry, encoding="utf-8")
    doc["assertions"].extend(assertions)
    paths["assertions"].write_text(json.dumps(doc, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    csums = extraction.get("concept_summaries")
    if isinstance(csums, dict) and csums:
        desc_path = manifest.resolve().parent / "concept_descriptions.json"
        existing = json.loads(desc_path.read_text(encoding="utf-8")) if desc_path.exists() else {}
        changed = False
        for cid, desc in csums.items():
            if isinstance(cid, str) and isinstance(desc, str) and desc.strip() and not existing.get(cid):
                existing[cid] = desc.strip()
                changed = True
        if changed:
            desc_path.write_text(json.dumps(existing, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return result


# A quote can go out of date without its claim being wrong, so this reports and changes nothing.
def check_quotes(manifest: Path, repo_root: Path) -> dict[str, Any]:
    """Compare every saved quote with the current file; formatting marks alone are reported separately."""
    import yaml

    area = manifest.parent
    rows = yaml.safe_load(area_file(area, "sources").read_text(encoding="utf-8"))["sources"] or []
    repo_name = repository_name(repo_root)
    locators = {s["id"]: source_path(s.get("locator"), repo_name) for s in rows}
    outside = elsewhere({s["id"]: s.get("locator") for s in rows}, repo_root)
    texts: dict[str, str | None] = {}

    def plain(text: str) -> str:
        return normalize_text(re.sub(r"[`*]", "", text))

    exact, formatting, missing, unreadable, not_here = 0, [], [], [], []
    for claim in json.loads(area_file(area, "assertions").read_text(encoding="utf-8"))["assertions"]:
        for ref in claim.get("evidence_refs", []):
            source, quote = ref.get("source_id"), ref.get("excerpt")
            if not quote:
                continue
            if source not in texts:
                path = repo_root / locators.get(source, "")
                files = sorted(path.rglob("*.md")) if locators.get(source) and path.is_dir() else [path]
                readable = [f for f in files if f.is_file()]
                texts[source] = "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in readable) if readable else None
            body = texts[source]
            if body is None:
                (not_here if source in outside else unreadable).append(claim["id"])
            elif normalize_text(quote) in normalize_text(body):
                exact += 1
            elif plain(quote) in plain(body):
                formatting.append(claim["id"])
            else:
                missing.append(claim["id"])
    return {"ok": not missing and not unreadable, "exact": exact, "formatting_only": formatting,
            "not_found": missing, "source_not_readable": unreadable, "source_elsewhere": not_here}


# Backfill `summary` onto an already-merged source, by repo-relative file path.
def set_summary(manifest: Path, repo_root: Path, payload: dict[str, Any], id_prefix: str) -> dict[str, Any]:
    """Insert `summary` under the matching source in `sources.yaml` without reformatting the file."""
    paths, _cqs, _nodes, source_ids = _area_context(manifest)
    problems = _check_summary(payload.get("summary"), required=True)
    path = payload.get("path")
    if not isinstance(path, str) or not (repo_root / path).is_file():
        problems.append(f"path does not resolve to a file inside the repo root: {path}")
    source_id = f"SRC-{id_prefix}-{slugify(str(path))}"
    locator = f"{repository_name(repo_root)}/{path}"
    locators = _source_locators(paths["sources"])
    full_id = f"SRC-{id_prefix}-{slugify(str(path), full=True)}"
    if locators.get(source_id) != locator and locators.get(full_id) == locator:
        source_id = full_id  # the short ID belongs to a different file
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
    """Write `node_ids.txt` (each name with how many claims use it) and `cqs.txt` for workers; return counts."""
    import yaml

    paths, _cqs, nodes, _sources = _area_context(manifest)
    ontology = yaml.safe_load(paths["ontology"].read_text(encoding="utf-8"))
    cq_lines = [f"{q['id']}: {q.get('question') or q.get('text')}" for q in ontology["competency_questions"]]
    canonical_aliases = set(_load_replacement_map(manifest).values())
    node_ids = sorted(n for n in (nodes | canonical_aliases) if n.split(":")[0] in CONTEXT_NODE_TYPES)
    uses = Counter(claim.get(field) for claim in json.loads(paths["assertions"].read_text(encoding="utf-8"))["assertions"]
                   for field in ("subject", "object"))
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "node_ids.txt").write_text("".join(f"{node}\t{uses[node]}\n" for node in node_ids), encoding="utf-8")
    (out_dir / "cqs.txt").write_text("\n".join(cq_lines) + "\n", encoding="utf-8")
    return {"nodes": len(node_ids), "cqs": len(cq_lines)}


# Render the reference worker prompt for one file.
def render_prompt(repo_root: Path, path: str, scratch_dir: Path, slug: str | None = None,
                  review: bool = False) -> Path:
    """Write `<scratch_dir>/prompts/<slug>.txt` from the prompt block and return its path.

    With `review`, render the claim review prompt to `<slug>.review.txt`; the extraction must exist.
    """
    reference = Path(__file__).resolve().parent.parent / (REVIEW_PROMPT_REFERENCE if review else PROMPT_REFERENCE)
    block = re.search(PROMPT_BLOCK_PATTERN, reference.read_text(encoding="utf-8"), re.S)
    if not block:
        raise ValueError(f"no prompt block found in {reference}")
    slug = slug or slugify(path).lower()
    if review:
        extraction = scratch_dir / f"{slug}.json"
        if not extraction.is_file():
            raise ValueError(f"no extraction to review at {extraction}")
        (scratch_dir / REVIEW_DIR).mkdir(exist_ok=True)
    text = block.group(1).replace("python3 {{skill_dir}}", f"{sys.executable} {{{{skill_dir}}}}")
    values = {"repo_root": repo_root, "path": path, "scratch_dir": scratch_dir, "slug": slug,
              "skill_dir": Path(__file__).resolve().parent.parent}
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", str(value))
    out = scratch_dir / "prompts" / (f"{slug}.review.txt" if review else f"{slug}.txt")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    return out


# Normalised form used to spot twin node IDs.
def _node_key(node_id: str) -> str:
    """Lower-case the name part of a `type:Name` ID and drop non-alphanumerics."""
    return re.sub(r"[^a-z0-9]", "", node_id.split(":", 1)[-1].lower())


# CamelCase words of a node name, lower-cased.
def _node_words(node_id: str) -> frozenset[str]:
    """Return the set of lower-cased CamelCase words in the name part of a node ID."""
    return frozenset(w.lower() for w in re.findall(CAMEL_WORD_PATTERN, node_id.split(":", 1)[-1]))


# Find near-duplicate node IDs.
def find_twins(manifest: Path, extraction_dir: Path, everything: bool = False) -> list[list[str]]:
    """Return groups of node IDs that look like the same thing minted twice.

    Workers run in parallel and cannot see each other's new IDs, so the same
    concept can arrive as `PIIRedactionService` and `PiiRedactionService`, or as
    a resource and a capability. Groups match on the normalised name, or when one
    name contains the other and they differ by at most TWIN_LENGTH_SLACK characters, or when their CamelCase word sets overlap by at least TWIN_MIN_WORD_OVERLAP (catches an inserted word).
    Only groups with a name that is new in `extraction_dir` are returned, unless `everything` is set.
    """
    _paths, _cqs, nodes, _sources = _area_context(manifest)
    ids = {n for n in nodes if n.split(":")[0] in CONTEXT_NODE_TYPES}
    known = set(ids)
    for file in sorted(extraction_dir.glob("*.json")):
        for claim in json.loads(file.read_text(encoding="utf-8")).get("claims", []):
            ids.update((claim["subject"], claim["object"]))
    ordered = sorted(ids)
    groups: list[set[str]] = []
    for node in ordered:
        for other in ordered:
            if node >= other:
                continue
            a, b = _node_key(node), _node_key(other)
            close = len(a) >= TWIN_MIN_NAME_LENGTH and (a in b or b in a) and abs(len(a) - len(b)) <= TWIN_LENGTH_SLACK
            wa, wb = _node_words(node), _node_words(other)
            shared = len(wa & wb) / max(len(wa), len(wb)) if wa and wb else 0.0
            overlap = min(len(wa), len(wb)) >= TWIN_MIN_WORDS - 1 and max(len(wa), len(wb)) >= TWIN_MIN_WORDS and shared >= TWIN_MIN_WORD_OVERLAP
            if a == b or close or overlap:
                merged = [g for g in groups if node in g or other in g]
                for group in merged:
                    groups.remove(group)
                groups.append({node, other}.union(*merged))
    return [sorted(g) for g in sorted(groups, key=sorted) if everything or g - known]


# Apply a rename map to every extraction in a folder.
def rename_nodes(extraction_dir: Path, rename_map: dict[str, str]) -> dict[str, int]:
    """Rewrite IDs in claims and `concept_summaries`; drop claims that become self-edges. Change nothing if a file is broken."""
    changed = dropped = 0
    payloads = {}
    for file in sorted(extraction_dir.glob("*.json")):
        try:
            payloads[file] = json.loads(file.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise ValueError(f"{file} is not valid JSON, so nothing was renamed: {exc}") from exc
    for file, payload in payloads.items():
        kept = []
        touched = False
        for claim in payload.get("claims", []):
            for field in ("subject", "object"):
                if claim[field] in rename_map:
                    claim[field] = rename_map[claim[field]]
                    touched = True
            if claim["subject"] == claim["object"]:
                dropped += 1
                touched = True
                continue
            kept.append(claim)
        summaries = payload.get("concept_summaries")
        if isinstance(summaries, dict) and rename_map.keys() & summaries.keys():
            moved = {rename_map[old]: text for old, text in summaries.items() if old in rename_map}
            payload["concept_summaries"] = moved | {name: text for name, text in summaries.items() if name not in rename_map}
            touched = True
        if touched:
            payload["claims"] = kept
            file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
            changed += 1
    return {"files_changed": changed, "claims_dropped": dropped}


# Apply a rename map to an area's assertions.json.
def rename_in_assertions(assertions_file: Path, rename_map: dict[str, str]) -> dict[str, int]:
    """Rewrite subject and object IDs in `assertions_file`; drop claims that become self-edges.

    Used after a merge, when twins only show up across files. Output keeps the
    writer's `ensure_ascii=True` format so the diff shows only the renames.
    """
    doc = json.loads(assertions_file.read_text(encoding="utf-8"))
    today = date.today().isoformat()
    renamed = dropped = merged_dups = 0
    kept: list[dict[str, Any]] = []
    seen_keys: dict[tuple[str, str, str, str], tuple[dict[str, Any], bool]] = {}
    for record in doc.get("assertions", []):
        touched = False
        for field in ("subject", "object"):
            if record.get(field) in rename_map:
                record[field] = rename_map[record[field]]
                renamed += 1
                touched = True
        if touched:
            record["updated_on"] = today
        if record.get("subject") == record.get("object"):
            dropped += 1
            continue
        key = (
            str(record.get("subject", "")),
            str(record.get("relationship", "")),
            str(record.get("object", "")),
            str(record.get("authority_role", "")),
        )
        # Only the rename may merge claims; two claims that already shared a link keep their own IDs.
        if "object" in record and key in seen_keys and (touched or seen_keys[key][1]):
            existing = seen_keys[key][0]
            existing["cq_ids"] = sorted(set(existing.get("cq_ids", [])) | set(record.get("cq_ids", [])))
            existing.setdefault("evidence_refs", []).extend(record.get("evidence_refs", []))
            existing["updated_on"] = today
            merged_dups += 1
            continue
        if "object" in record:
            seen_keys.setdefault(key, (record, touched))
        kept.append(record)
    doc["assertions"] = kept
    assertions_file.write_text(json.dumps(doc, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    out = {"ids_renamed": renamed, "assertions_dropped": dropped}
    if merged_dups:
        out["duplicates_collapsed"] = merged_dups
    return out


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
    quotes = sub.add_parser("check-quotes", help="find saved quotes that are no longer in their source files")
    quotes.add_argument("--manifest", required=True, type=Path)
    quotes.add_argument("--repo-root", required=True, type=Path)
    ctx = sub.add_parser("context")
    ctx.add_argument("--manifest", required=True, type=Path)
    ctx.add_argument("--out-dir", required=True, type=Path)
    rp = sub.add_parser("render-prompt")
    rp.add_argument("--repo-root", required=True, type=Path)
    rp.add_argument("--path", required=True)
    rp.add_argument("--scratch-dir", required=True, type=Path)
    rp.add_argument("--slug", default=None)
    rp.add_argument("--changes-since", metavar="SOURCE_ID", help="send only what changed since this source was read")
    rp.add_argument("--manifest", type=Path, help="needed with --changes-since")
    rp.add_argument("--review", action="store_true", help="render the claim review prompt for an existing extraction")
    conf = sub.add_parser("confirm", help="move a changed source forward when all its quotes still hold")
    conf.add_argument("--manifest", required=True, type=Path)
    conf.add_argument("--repo-root", required=True, type=Path)
    conf.add_argument("--source-id", required=True)
    conf.add_argument("--checked", action="store_true", help="a second reader looked at the change")
    tw = sub.add_parser("twins")
    tw.add_argument("--manifest", required=True, type=Path)
    tw.add_argument("--extraction-dir", required=True, type=Path)
    tw.add_argument("--all", action="store_true", help="also list groups that hold no new name")
    rn = sub.add_parser("rename")
    rn.add_argument("--extraction-dir", type=Path, help="folder of extraction JSON files to rewrite")
    rn.add_argument("--assertions", type=Path, help="an area's assertions.json to rewrite (after a merge)")
    rn.add_argument("--map", required=True, type=Path, help="JSON object of old node ID -> canonical node ID")
    pe = sub.add_parser("pre-extract", help="deterministically pre-extract IaC/config claims")
    pe.add_argument("--repo-root", required=True, type=Path)
    pe.add_argument("--path", required=True, help="repo-relative path to structured file")
    pe.add_argument("--cq", action="append", default=None, help="competency question ID (repeatable)")
    pe.add_argument("--out", type=Path, default=None, help="optional output JSON path")
    merge = sub.choices["merge"]
    merge.add_argument("--id-prefix", required=True)
    merge.add_argument("--classification", default="internal", choices=sorted(EXPORT_CLASSIFICATIONS), help="default: internal")
    merge.add_argument("--dry-run", action="store_true")
    merge.add_argument("--revision", default=None, help="revision for non-Git sources (date, version, hash)")
    merge.add_argument("--kind", default="doc", choices=sorted(SOURCE_KINDS))
    merge.add_argument("--allow-twins", action="store_true", help="skip exact-key twin node pre-merge check")
    merge.add_argument("--source-id", default=None, help="add the claims to this registered source")
    merge.add_argument("--checked", action="store_true", help="a second reader reviewed these claims; records `checked_on`")
    merge.add_argument("--require-wave", action="store_true", help="refuse unless the area's wave gate allows this merge")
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
    if args.command == "confirm":
        result = confirm_source(args.manifest, args.repo_root, args.source_id, args.checked)
        print(json.dumps(result))
        return 0 if result["ok"] else 1
    if args.command == "check-quotes":
        result = check_quotes(args.manifest, args.repo_root)
        print(json.dumps(result, indent=2))
        return 0 if result["ok"] else 1
    if args.command == "context":
        print(json.dumps(write_context(args.manifest, args.out_dir)))
        return 0
    if args.command == "render-prompt":
        try:
            if args.changes_since and not args.manifest:
                raise ValueError("--changes-since needs --manifest")
            note = changes_note(args.manifest, args.repo_root, args.changes_since, args.path) if args.changes_since else ""
            prompt = render_prompt(args.repo_root, args.path, args.scratch_dir, args.slug, args.review)
            if note:
                with open(prompt, "a", encoding="utf-8") as handle:
                    handle.write(note)
            print(prompt)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        return 0
    if args.command == "twins":
        print(json.dumps({"twin_groups": find_twins(args.manifest, args.extraction_dir, args.all)}, indent=2))
        return 0
    if args.command == "rename":
        mapping = json.loads(args.map.read_text(encoding="utf-8"))
        if not args.extraction_dir and not args.assertions:
            print("give --extraction-dir and/or --assertions", file=sys.stderr)
            return 2
        result = {}
        if args.extraction_dir:
            try:
                result["extractions"] = rename_nodes(args.extraction_dir, mapping)
            except ValueError as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 2
        if args.assertions:
            result["assertions"] = rename_in_assertions(args.assertions, mapping)
        print(json.dumps(result))
        return 0
    if args.command == "pre-extract":
        from extract_iac import pre_extract_structured

        payload = pre_extract_structured(args.repo_root, args.path, cq_ids=args.cq)
        rendered = json.dumps(payload, indent=2) + "\n"
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(rendered, encoding="utf-8")
        else:
            print(rendered, end="")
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
        if args.require_wave:
            from workflow_gate import blocked_reason

            reason = blocked_reason(args.manifest.resolve().parent, "merge", verified_file=args.extraction)
            if reason:
                print(f"merge blocked by wave gate: {reason}", file=sys.stderr)
                return 1
        result = merge_extraction(
            args.manifest, args.repo_root, extraction, args.id_prefix,
            args.classification, args.dry_run, args.revision, args.kind, args.allow_twins,
            args.source_id, args.checked,
        )
    print(json.dumps(result, indent=2) if args.json else result)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
