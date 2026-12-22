"""Reconcile reviewed path annotations without changing knowledge-area artifacts."""

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

_SELF_SCRIPTS = Path(__file__).resolve().parent
_BUILDING_SCRIPTS = _SELF_SCRIPTS.parents[1] / "building-ontologies" / "scripts"
for _p in (_SELF_SCRIPTS, _BUILDING_SCRIPTS):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from assertions import validate_assertions, validate_sources
from constants import (
    CLASSIFICATION_RANK,
    CONFIDENCE_VALUES,
    DISCOVERY_DISPOSITIONS,
    DISCOVERY_EFFECTS,
    DISCOVERY_LAYERS,
    DISCOVERY_STAGES,
)
from discovery_sources import inspect_source
from overrides import validate_overrides_doc
from query_ontology import query_knowledge_area
from validate_ontology import validate
from workspace import DEFAULT_PATHS
from yaml_loader import load_yaml_file


def require(ok: object) -> None:
    """Raise ValueError unless `ok` is truthy."""
    if not ok:
        raise ValueError("Invalid discovery contract")


def index(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Return rows by ID; IDs must be unique and well formed."""
    result = {r["id"]: r for r in rows}
    require(
        len(result) == len(rows)
        and all(re.fullmatch("[a-zA-Z][a-zA-Z0-9_-]*", k) for k in result)
    )
    return result


def analyze(area: Path, ceiling: str = "public", trace: str | None = None) -> dict[str, Any]:
    """Join canonical records to a scoped sidecar and recompute each route independently."""
    manifest = area / "ontology-area.yaml"
    paths = {**DEFAULT_PATHS, **(load_yaml_file(manifest).get("paths") or {})}
    spec = load_yaml_file(area / "discovery.yaml")
    scope = spec["scope"]
    require(
        spec["version"] == 1
        and all(
            scope[k]
            for k in (
                "service",
                "decision",
                "jurisdiction",
                "date",
                "release",
                "roles",
                "systems",
                "exclusions",
                "questions",
            )
        )
    )
    when = date.fromisoformat(str(scope["date"]))

    def file(k: str) -> Path:
        """Return a declared path, which must stay inside the area."""
        p = (area / paths[k]).resolve()
        require(p.is_relative_to(area.resolve()))
        return p

    require(not validate(load_yaml_file(file("ontology"))).errors)
    sources, errors = validate_sources(load_yaml_file(file("sources")))
    require(not errors)
    if CLASSIFICATION_RANK[spec["classification"]] > CLASSIFICATION_RANK[
        ceiling
    ] or any(
        CLASSIFICATION_RANK[s["export_classification"]]
        > CLASSIFICATION_RANK[spec["classification"]]
        for s in sources.values()
    ):
        return {
            "coverage": "withheld",
            "reason": "Review classification or prepare a separate sanitized area.",
        }
    packet = query_knowledge_area(spec["query"], manifest=manifest)
    claims = json.loads(file("assertions").read_text())["assertions"]
    assertions = index(claims)
    # Validate intact references even when an inventoried source was removed.
    valid = [
        a for a in claims if all(r["source_id"] in sources for r in a["evidence_refs"])
    ]
    enriched, errors = validate_assertions({"assertions": valid}, sources)
    require(not errors)
    stale = {
        a["id"]
        for a in enriched
        if a["needs_re_review"] or a["review_state"] == "rejected"
    }
    # An existing human disposition takes precedence over an older annotation.
    if file("overrides").is_file():
        overrides = json.loads(file("overrides").read_text())
        require(not validate_overrides_doc(overrides))
        for decision in overrides["overrides"]:
            if decision["status"] == "active":
                stale.update(decision.get("supersedes_assertion_ids", []))
    coverage = {}
    cache = {}
    passages = {}
    for key, s in sorted(sources.items()):
        row = inspect_source(area, s, cache)
        passages[key] = row.pop("passage", "")
        row.update(
            locator=s["locator"],
            revision=s["revision"],
            classification=s["export_classification"],
            kind=s["kind"],
        )
        if row["quality"] == "located" and row["original"] != spec["hashes"].get(key):
            row["quality"] = "stale"
        coverage[key] = row
    rules = index(spec["rules"])
    paths = index(spec["paths"])
    facts = index(spec["claims"])
    index(spec["candidates"])
    active = {}
    layers = {k: [] for k in DISCOVERY_LAYERS}
    gaps = {}
    for key, f in facts.items():
        require(
            f["confidence"] in CONFIDENCE_VALUES and set(f["paths"]) <= paths.keys()
        )
        a = assertions.get(key)
        layer = f["layer"]
        require(
            layer in layers
            and all(
                f[k]
                for k in (
                    "actor",
                    "trigger",
                    "preconditions",
                    "action",
                    "result",
                    "exceptions",
                    "confidence",
                    "rationale",
                    "scope",
                )
            )
        )
        require(
            set(f["effects"]) <= rules.keys()
            and set(f["effects"].values()) <= set(DISCOVERY_EFFECTS)
        )
        if not a or key in stale:
            gaps[key] = "missing, superseded, stale or rejected assertion"
            continue
        refs = a["evidence_refs"]
        if any(
            coverage.get(r["source_id"], {}).get("quality") != "located"
            or not r.get("excerpt")
            or " ".join(r["excerpt"].split()) not in passages[r["source_id"]]
            for r in refs
        ):
            gaps[key] = "missing, incomplete or stale citation"
            continue
        if (
            f["scope"] != scope["jurisdiction"]
            or f.get("release", scope["release"]) != scope["release"]
            or not date.fromisoformat(str(f["start"]))
            <= when
            <= date.fromisoformat(str(f["end"]))
        ):
            gaps[key] = "out of scope"
            continue
        if layer == "observed":
            require(
                f.get("independent") is True
                and a["authority_role"] == "verification"
                and all(
                    sources[r["source_id"]]["kind"] in ("test", "analysis")
                    for r in refs
                )
            )
        if layer == "observed" and f.get("release") != scope["release"]:
            gaps[key] = "unverified observation release"
            continue
        if layer == "implemented":
            require(f.get("release") == scope["release"])
        if f["confidence"] == "AMBIGUOUS":
            gaps[key] = "ambiguous interpretation requires review"
            continue
        if layer == "normative":
            require(a["authority_role"] == "policy")
        active[key] = {
            **f,
            "authority": a["authority_role"],
            "review": a.get("review", {}).get("outcome", "unreviewed"),
            "sources": [r["source_id"] for r in refs],
        }
        layers[layer].append(key)
    matrix = []
    workflow = []
    differences = []
    candidates = []
    for name, p in paths.items():
        steps = p["steps"]
        require(steps and len(steps) == len(set(steps)) and set(steps) <= facts.keys())
        chain = [facts[s] for s in steps]
        require(
            all(
                f["layer"] == "implemented" and f["stage"] in DISCOVERY_STAGES
                for f in chain
            )
        )
        require(len(chain) >= 2 and all(name in f["paths"] for f in chain))
        require(
            p["order"] in ("known", "unknown") and isinstance(p["unresolved"], list)
        )
        require(
            chain[0]["stage"] == "entry"
            and chain[-1]["stage"] == "constraint"
            and chain[-2]["stage"] == "write"
        )
        require(all(f["next"] == n for f, n in zip(chain, steps[1:] + [p["terminal"]])))
        for k in steps:
            if k in active:
                for condition in active[k].get("rejects", []):
                    require(active[k]["effects"][condition] == "blocks")
                    workflow.append(
                        {
                            "path": name,
                            "from": k,
                            "to": "Rejected",
                            "condition": condition,
                            "evidence": k,
                        }
                    )
            workflow.append(
                {
                    "path": name,
                    "from": k,
                    "to": facts[k]["next"] if p["order"] == "known" else "UnknownOrder",
                    "condition": facts[k]["preconditions"]
                    if k in active
                    else "unknown",
                    "evidence": k if k in active else "unknown",
                }
            )
        for rid, rule in rules.items():
            applicable = [
                k
                for k in active
                if rid in active[k]["effects"] and name in active[k]["paths"]
            ]
            policy = [
                k
                for k in applicable
                if active[k]["layer"] == "normative"
                and active[k]["effects"][rid] == "requires"
            ]
            dissenting_policy = [
                k
                for k in applicable
                if active[k]["layer"] == "normative"
                and active[k]["effects"][rid] == "passes"
            ]
            effects = [
                active.get(k, {}).get("effects", {}).get(rid, "unknown") for k in steps
            ]
            if "outside" in effects:
                state = "out of scope"
            elif "unknown" in effects or p["order"] != "known" or p["unresolved"]:
                state = "unknown"
            elif "blocks" in effects:
                state = "blocks"
            elif set(effects) == {"passes"}:
                state = "passes"
            else:
                state = "unknown"
            status = "unknown"
            if policy and dissenting_policy:
                status = "unknown"
            elif state == "out of scope":
                status = state
            elif state == "unknown" and "blocks" in effects:
                status = "partial"
            elif policy and state == "blocks":
                status = "supported"
            elif policy and state == "passes":
                status = "contradicted"
            elif not policy and not dissenting_policy and state == "blocks":
                status = "undocumented candidate"
            dissent = [
                k
                for k in applicable
                if active[k]["layer"] in ("reported", "procedural")
                and active[k]["effects"][rid] == "blocks"
                and state == "passes"
            ]
            row = {
                "path": name,
                "rule": rid,
                "condition": rule["condition"],
                "authority": policy or "unknown",
                "conflictingAuthority": dissenting_policy,
                "local": state,
                "status": status,
                "steps": steps,
                "overstatements": dissent,
                "unresolved": p["unresolved"],
                "boundary": p["boundary"],
                "observed": [k for k in applicable if active[k]["layer"] == "observed"]
                or "unknown",
            }
            matrix.append(row)
            if status != "supported" or dissent:
                differences.append(row)
    for c in spec["candidates"]:
        require(
            c["disposition"] in DISCOVERY_DISPOSITIONS
            and all(
                c[k]
                for k in (
                    "owner",
                    "risk",
                    "question",
                    "given",
                    "when",
                    "then",
                    "id",
                    "category",
                )
            )
        )
        links = [
            r for r in matrix if r["rule"] == c["rule"] and r["path"] in c["paths"]
        ]
        require(len(links) == len(c["paths"]) > 0)
        require(
            set(c)
            == {
                "id",
                "rule",
                "paths",
                "owner",
                "risk",
                "question",
                "disposition",
                "category",
                "given",
                "when",
                "then",
            }
        )
        candidates.append(
            {
                **c,
                "current": [r["local"] for r in links],
                "sourceClaims": sorted(
                    {
                        k
                        for r in links
                        for k in r["steps"]
                        + list(
                            r["authority"] if isinstance(r["authority"], list) else []
                        )
                        if k in active
                    }
                ),
                "approval": "pending",
                "requirementId": None,
            }
        )
    flows = [f["flow"] | {"claim": k} for k, f in active.items() if "flow" in f]
    report = {
        "area": load_yaml_file(manifest)["id"],
        "classification": spec["classification"],
        "scope": scope,
        "retrieval": packet.get("status", "unknown"),
        "coverage": coverage,
        "gaps": gaps,
        "layers": {k: v or "unknown" for k, v in layers.items()},
        "claims": active,
        "workflow": workflow,
        "flows": flows,
        "matrix": matrix,
        "discrepancies": differences,
        "candidates": candidates,
    }
    if trace:
        seeds = [k for k, f in active.items() if trace in f["sources"] or trace == k]
        relevant = {r for k in seeds for r in active[k]["effects"]}
        report["reviewOnly"] = sorted(
            {
                sid
                for f in active.values()
                if relevant.intersection(f["effects"])
                for sid in f["sources"]
            }
        )
    return report


def changes(previous: dict[str, Any], current: dict[str, Any]) -> list[dict[str, Any]]:
    """Compare equivalent decisions without carrying old evidence into a new scope."""
    require(
        previous["area"] == current["area"]
        and previous["classification"] == current["classification"]
    )
    require(
        all(
            previous["scope"][k] == current["scope"][k]
            for k in ("jurisdiction", "service", "decision")
        )
    )
    prior = {(r["path"], r["rule"], r["condition"]): r for r in previous["matrix"]}
    delta = []
    for row in current["matrix"]:
        old = prior.get((row["path"], row["rule"], row["condition"]))
        if old and old["status"] != row["status"]:
            delta.append(
                {
                    "path": row["path"],
                    "rule": row["rule"],
                    "before": old["status"],
                    "after": row["status"],
                    "previousRelease": previous["scope"]["release"],
                }
            )
    return delta


def markdown(report: dict[str, Any]) -> str:
    """Present the same decision, coverage and trace information as the JSON packet."""
    if "matrix" not in report:
        return report["reason"]
    scope = report["scope"]
    lines = [
        "# " + scope["decision"],
        "",
        f"{scope['service']} · {scope['jurisdiction']} · {scope['date']} · {scope['release']} · {report['classification']}",
        "",
        "## Contents",
        "",
        "[Rules](#rule-by-path) · [Discrepancies](#discrepancies-and-unknowns) · [Workflow](#workflow) · [Information flow](#information-flow) · [Evidence](#evidence-by-layer) · [Coverage](#source-coverage) · [Replacement review](#replacement-review)",
        "",
        "## Rule by path",
        "",
        "|Path|Condition|Policy|Local check|Assessment|Overstatements|Observed|",
        "|---|---|---|---|---|---|---|",
    ]

    def names(value: object) -> str:
        """Return a list as comma-separated text."""
        return ", ".join(value) or "—" if isinstance(value, list) else str(value)

    for r in report["matrix"]:
        lines.append(
            "|"
            + "|".join(
                names(r[k])
                for k in (
                    "path",
                    "condition",
                    "authority",
                    "local",
                    "status",
                    "overstatements",
                    "observed",
                )
            )
            + "|"
        )
    lines.extend(["", "## Discrepancies and unknowns", ""])
    for r in report["discrepancies"]:
        lines.append(
            f"- **{r['path']} / {r['rule']}** {r['status']}. Inspect {names(r['steps'])}. {r['boundary']}. Unresolved calls {names(r['unresolved'])}. Contrary authority {names(r['conflictingAuthority'])}."
        )
    for section, title in (("workflow", "Workflow"), ("flows", "Information flow")):
        lines.extend(["", "## " + title, "", chr(96) * 3 + "mermaid", "flowchart LR"])
        emitted = set()
        for edge in report[section]:
            label = edge.get("claim", edge.get("evidence"))
            for k in ("from", "to"):
                require(re.fullmatch("[A-Za-z][A-Za-z0-9_-]*", edge[k]))
            if edge["to"] == "Rejected":
                label += " " + edge["condition"]
            line = f"    {edge['from']} -->|{label}| {edge['to']}"
            if line not in emitted:
                lines.append(line)
                emitted.add(line)
        lines.append(chr(96) * 3)
    for f in report["flows"]:
        lines.append(
            f"- {f['claim']} · {f['trigger']} · {names(f['fields'])} · upstream validation {f['validation']}"
        )
    lines.extend(["", "## Evidence by layer", ""])
    for layer, ids in report["layers"].items():
        lines.append("### " + layer.title())
        lines.append("")
        if ids == "unknown":
            lines.append("Unknown")
        else:
            for k in ids:
                f = report["claims"][k]
                lines.append(
                    f"- **{k}** ({names(f['sources'])}) {f['result']} — {f['confidence']} · {f['rationale']} · {f['review']}"
                )
        lines.append("")
    lines.extend(
        ["## Source coverage", "", "|ID|Revision|Locator|Quality|", "|---|---|---|---|"]
    )
    for key, v in report["coverage"].items():
        lines.append(f"|{key}|{v['revision']}|{v['locator']}|{v['quality']}|")
    for k, v in report["gaps"].items():
        lines.append(f"- {k} — {v}")
    lines.extend(
        [
            "",
            "## Replacement review",
            "",
            "All decisions are pending. No requirement IDs have been assigned.",
            "",
        ]
    )
    for c in report["candidates"]:
        current = ", ".join(
            f"{path} ({state})" for path, state in zip(c["paths"], c["current"])
        )
        lines.extend(
            [
                f"### {c['id']} · {c['category']} · {c['disposition']}",
                "",
                f"{c['owner']} — {c['question']} Risk — {c['risk']}.",
                "",
                f"Current checks — {current}. Evidence {names(c['sourceClaims'])}.",
                "",
                f"**Given** {c['given']}\n\n**When** {c['when']}\n\n**Then** {c['then']}.",
                "",
            ]
        )
    for delta in report.get("changes", []):
        lines.append(
            f"- {delta['path']} / {delta['rule']} was {delta['before']} in {delta['previousRelease']} and is now {delta['after']}."
        )
    if "reviewOnly" in report:
        lines.append("Review for impact only — " + names(report["reviewOnly"]))
    return "\n".join(lines) + "\n"


def main() -> int:
    """Print the reconciliation report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("area", type=Path)
    parser.add_argument("--trace")
    parser.add_argument("--previous", type=Path)
    parser.add_argument(
        "--max-classification", choices=CLASSIFICATION_RANK, default="public"
    )
    parser.add_argument("--markdown", action="store_true")
    args = parser.parse_args()
    report = analyze(args.area, args.max_classification, args.trace)
    if args.previous and "matrix" in report:
        report["changes"] = changes(json.loads(args.previous.read_text()), report)
    print(
        markdown(report)
        if args.markdown
        else json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2)
    )
    return int("matrix" not in report)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001 - never echo sensitive evidence
        sys.exit(
            "Cannot reconcile. Check source inventory, canonical validation, scope, path links and discovery annotations."
        )
