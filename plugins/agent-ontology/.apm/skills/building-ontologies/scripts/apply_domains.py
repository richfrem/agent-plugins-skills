"""Record an area's confirmed domains and link each member concept to its domain.

    python3 apply_domains.py --area-dir <area> --domains <domains.json> [--member-types resource,capability,policy] [--dry-run]

A domain is a defined area of responsibility inside the knowledge area (see references/domain-analysis.md, "Discover
perspectives and domains for this area"). The agent finds the area's own domains and a person confirms them; this tool
then applies them deterministically. `domains.json`:

    {"schema_version": "1.0.0", "domains": [
      {"id": "domain:Networking", "label": "Networking and connectivity", "definition": "One plain sentence.",
       "words": ["subnet", "dns"], "ids": ["resource:SomeSpecificConcept"], "exclude_ids": ["policy:Other"]}]}

Rules, read from the concept ids only:
  - A concept joins the FIRST listed domain whose `words` match a word of its id (CamelCase split, lower case) or whose
    `ids` list names it, and that does not list it in `exclude_ids`. Order the domains from most to least specific.
  - Only the member types are considered (default resource, capability, policy). A concept with no match stays unassigned
    and is reported, so gaps are visible instead of silently forced into a domain.
  - Each link is one `part_of` claim, `established_by: agent_proposed`, `confidence: INFERRED`, that reuses the first
    evidence reference of a claim the member already has. The evidence shows the member exists; membership is the
    agent's inference, so a person reviews it. Nothing here sets a review outcome.
  - Claims this tool wrote earlier (ids starting `ASN-DOM-`) are replaced, so the run can be repeated after the domain
    list changes. Definitions go to `concept_descriptions.json` and labels to `titles.json`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from workspace import area_file

PREFIX = "ASN-DOM-"
DEFAULT_MEMBER_TYPES = ("resource", "capability", "policy")


# Split a concept name into lower-case words (CamelCase, digits and acronyms).
def words_of(node_id: str) -> set[str]:
    """Return the lower-case words of the name part of `node_id`."""
    name = node_id.split(":", 1)[-1]
    return {w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z][a-z]+|[a-z]+|\d+", name)}


# Pick the first domain a concept belongs to, or None.
def assign(node_id: str, domains: list[dict[str, Any]]) -> str | None:
    """Return the id of the first matching domain for `node_id`, or None when none match."""
    words = words_of(node_id)
    for d in domains:
        if node_id in d.get("exclude_ids", []):
            continue
        if node_id in d.get("ids", []) or words & {w.lower() for w in d.get("words", [])}:
            return d["id"]
    return None


# First evidence reference and cq ids of any claim that already mentions the node.
def own_evidence(claims: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Map each node id to the first (evidence_ref, cq_ids) found on a claim that names it."""
    found: dict[str, dict[str, Any]] = {}
    for c in claims:
        if str(c.get("id", "")).startswith(PREFIX) or not c.get("evidence_refs"):
            continue
        for key in ("subject", "object"):
            node = c.get(key)
            if node and node not in found:
                found[node] = {"ref": c["evidence_refs"][0], "cq_ids": c.get("cq_ids") or ["CQ1"]}
    return found


# Build the claims, descriptions and report for one run.
def build(
    claims: list[dict[str, Any]], domains: list[dict[str, Any]], member_types: tuple[str, ...]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Return (new_claims, report) for the member concepts found in `claims`."""
    nodes = sorted({c[k] for c in claims for k in ("subject", "object") if c.get(k)})
    evidence = own_evidence(claims)
    new, counts, unassigned, no_evidence = [], Counter(), [], []
    domain_ids = {d["id"] for d in domains}
    for node in nodes:
        if node.split(":", 1)[0] not in member_types or node in domain_ids:
            continue
        dom = assign(node, domains)
        if dom is None:
            unassigned.append(node)
            continue
        ev = evidence.get(node)
        if ev is None:
            no_evidence.append(node)
            continue
        digest = hashlib.sha1(f"{node}|{dom}".encode()).hexdigest()[:10]
        new.append({
            "id": f"{PREFIX}{digest}", "label": f"{node.split(':', 1)[1]} is part of {dom.split(':', 1)[1]}",
            "cq_ids": ev["cq_ids"], "subject": node, "relationship": "part_of", "object": dom,
            "evidence_refs": [ev["ref"]], "established_by": "agent_proposed", "authority_role": "advisory",
            "confidence": "INFERRED",
        })
        counts[dom] += 1
    return new, {"members": dict(counts), "unassigned": len(unassigned), "no_evidence": len(no_evidence),
                 "unassigned_sample": unassigned[:15]}


def load(path: Path, default: Any) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def save(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# Command line entry point.
def main(argv: list[str] | None = None) -> int:
    """Apply the domains to the area; with --dry-run only report."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--area-dir", required=True, type=Path)
    ap.add_argument("--domains", required=True, type=Path)
    ap.add_argument("--member-types", default=",".join(DEFAULT_MEMBER_TYPES))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    spec = json.loads(args.domains.read_text(encoding="utf-8"))
    domains = spec["domains"]
    bad = [d.get("id") for d in domains if not str(d.get("id", "")).startswith("domain:") or not d.get("definition")]
    if bad:
        print(f"Each domain needs an id starting `domain:` and a definition: {bad}", file=sys.stderr)
        return 2
    path = area_file(args.area_dir, "assertions")
    doc = load(path, {"schema_version": "1.0.0", "assertions": []})
    claims = doc["assertions"] if isinstance(doc, dict) else doc
    kept = [c for c in claims if not str(c.get("id", "")).startswith(PREFIX)]
    new, report = build(kept, domains, tuple(t for t in args.member_types.split(",") if t))
    for dom, n in sorted(report["members"].items(), key=lambda kv: -kv[1]):
        print(f"  {dom:<36}{n:>6}")
    print(f"Unassigned: {report['unassigned']}  No evidence to reuse: {report['no_evidence']}")
    if report["unassigned_sample"]:
        print("  e.g.", ", ".join(report["unassigned_sample"][:8]))
    if args.dry_run:
        return 0
    out = kept + new
    save(path, {**doc, "assertions": out} if isinstance(doc, dict) else out)
    desc = load(args.area_dir / "concept_descriptions.json", {})
    titles = load(args.area_dir / "titles.json", {})
    for d in domains:
        desc[d["id"]] = d["definition"]
        titles[d["id"]] = d.get("label") or d["id"].split(":", 1)[1]
    save(args.area_dir / "concept_descriptions.json", desc)
    save(args.area_dir / "titles.json", titles)
    print(f"Wrote {len(new)} part_of claims for {len(domains)} domains.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
