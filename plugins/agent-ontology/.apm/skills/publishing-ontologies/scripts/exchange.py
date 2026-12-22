"""Build immutable, policy-selected views of a knowledge area."""

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
from graphlib import TopologicalSorter
from pathlib import Path
from typing import Any, TypedDict
from urllib.parse import quote

_SELF_SCRIPTS = Path(__file__).resolve().parent
_BUILDING_SCRIPTS = _SELF_SCRIPTS.parents[1] / "building-ontologies" / "scripts"
for _p in (_SELF_SCRIPTS, _BUILDING_SCRIPTS):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import exchange_store as store
from assertions import load_and_validate_assertions
from constants import (
    CHECK_KEYS,
    CLASSIFICATION_RANK,
    EXCHANGE_FIELDS,
    EXCHANGE_PROFILES,
    EXCHANGE_VERSION,
    MATCH_TYPES,
    RETAINED_OUTCOMES,
)
from validate_ontology import validate
from yaml_loader import load_yaml_file


def encode(value: Any) -> str:
    """Return canonical JSON: sorted keys, no spaces."""
    return json.dumps(
        value,
        sort_keys=True,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
    )


def digest(value: Any) -> str:
    """Return the SHA-256 of the canonical JSON."""
    return hashlib.sha256(encode(value).encode()).hexdigest()


def require(condition: object) -> None:
    """Raise ValueError unless `condition` is truthy."""
    if not condition:
        raise ValueError("invalid release")


def segment(value: Any) -> str:
    """Return a non-empty string quoted as one URL path segment."""
    require(isinstance(value, str) and value.strip() and value not in (".", ".."))
    return quote(value, safe="")


def unique(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Return rows by ID; IDs must be unique."""
    result = {row["id"]: row for row in rows}
    require(len(rows) == len(result))
    return result


class Projection(TypedDict):
    base: str
    version: int
    profile: str
    classification: str
    terms: dict[str, dict]
    claims: dict[str, dict]
    sources: dict[str, dict]


def project(area: Path, policy: dict) -> Projection:
    """Select only reviewed fields. Never copy free-form records into the vocabulary."""
    manifest = load_yaml_file(area / "ontology-area.yaml")

    def path(key: str) -> Path:
        """Return a declared path, which must stay inside the area."""
        file = (area / manifest["paths"][key]).resolve()
        require(file.is_relative_to(area.resolve()))
        return file

    doc = load_yaml_file(path("ontology"))
    require(not validate(doc).errors)
    policy = json.loads(encode(policy))
    require(
        set(policy)
        <= {
            "namespace",
            "owner",
            "publisher",
            "review",
            "release",
            "classification",
            "profile",
            "terms",
            "claims",
            "approvedDigest",
        }
    )
    require(manifest["schema_version"] == 1)
    for field in ("owner", "publisher"):
        require(isinstance(policy[field], str) and policy[field].strip())
    ns = policy["namespace"]
    require(re.fullmatch(r"https://[A-Za-z0-9.-]+(?:/[A-Za-z0-9._~-]+)*", ns))
    base = ns + "/" + segment(manifest["id"]) + "/"
    profile = policy["profile"]
    ceiling = CLASSIFICATION_RANK[policy["classification"]]
    require(profile in EXCHANGE_PROFILES and policy["review"] == "approved")
    model = {
        k: policy[k]
        for k in (
            "namespace",
            "owner",
            "publisher",
            "review",
            "release",
            "classification",
            "profile",
        )
    }
    model.update(
        version=EXCHANGE_VERSION,
        base=base,
        versionIRI=base + "release/" + segment(policy["release"]),
        terms={},
        claims={},
        sources={},
    )
    sem = doc["semantic"]
    rows = {
        **sem,
        "guards": doc["kinetic"]["guards"],
        "attributes": [
            dict(a, entity=e["id"], id=e["id"] + "." + a["name"])
            for e in sem["entities"]
            for a in e.get("attributes", [])
        ],
    }
    catalog = unique(
        [dict(r, category=k) for k in EXCHANGE_FIELDS for r in rows.get(k, [])]
    )
    terms = model["terms"]

    def allowed(row: dict[str, Any]) -> None:
        """Require an approved row at or below the release classification."""
        require(
            CLASSIFICATION_RANK[row["classification"]] <= ceiling
            and row["review"] == "approved"
        )

    for key, p in sorted(unique(policy["terms"]).items()):
        allowed(p)
        require(
            set(p)
            <= {
                "id",
                "review",
                "classification",
                "labels",
                "aliases",
                "definition",
                "deprecated",
                "replacement",
            }
        )
        r = catalog[key]
        require(r["review"]["outcome"] in RETAINED_OUTCOMES)
        for classification in ("classification", "export_classification"):
            if classification in r:
                require(
                    CLASSIFICATION_RANK[r[classification]]
                    <= CLASSIFICATION_RANK[p["classification"]]
                )
        if "check" in r:
            require(set(r["check"]) <= CHECK_KEYS)
        cat = r["category"]
        t = terms[key] = {
            "category": cat,
            "iri": base + "term/" + segment(key),
            "classification": p["classification"],
            "status": r["status"],
        }
        for field in EXCHANGE_FIELDS[cat]:
            if field != "definition" or p.get("definition") == r.get(field):
                t[field] = r[field]
        if "definition" in p:
            require(t.get("definition") == p["definition"])
        t["labels"] = p.get("labels", {"en": key})
        t["aliases"] = sorted(p.get("aliases", []), key=encode)
        require(
            t["labels"] and len({l.lower() for l in t["labels"]}) == len(t["labels"])
        )
        for lang, label in list(t["labels"].items()) + [
            (a["lang"], a["text"]) for a in t["aliases"]
        ]:
            require(
                re.fullmatch("[a-z]{2,3}(-[A-Za-z0-9]+)*", lang)
                and isinstance(label, str)
                and label.strip()
            )
        require(all(set(a) == {"lang", "text"} for a in t["aliases"]))
        for f in ("deprecated", "replacement"):
            if f in p:
                t[f] = p[f]
        require(type(t.get("deprecated", False)) is bool)
    require(terms)
    if profile == "vocabulary":
        require(not policy.get("claims"))
    replacements = TopologicalSorter()
    for key, t in terms.items():
        for f in ("from", "to", "entity", "subject", "object"):
            if f in t:
                require(terms[t[f]]["category"] == "entities")
        if "replacement" in t:
            target = t["replacement"]
            require(t["deprecated"] and terms[target]["category"] == t["category"])
            replacements.add(key, target)
        if t["category"] == "guards":
            attr = t["entity"] + "." + t["path"]
            require(attr in terms or terms[t["path"]].get("from") == t["entity"])
    replacements.prepare()
    require(path("sources").is_file() or not path("assertions").exists())
    if path("assertions").is_file():
        json.loads(
            path("assertions").read_text(encoding="utf8"),
            object_pairs_hook=unique_fields,
        )
    sources, claims, errors = load_and_validate_assertions(
        path("sources"), path("assertions")
    )
    require(
        not errors
        and all(
            s["export_classification"] in CLASSIFICATION_RANK for s in sources.values()
        )
    )
    if profile == "evidence":
        require(path("sources").is_file() and path("assertions").is_file())
        selected = unique(policy["claims"])
        index = unique(claims)
        for key, p in sorted(selected.items()):
            allowed(p)
            require(set(p) == {"id", "review", "classification"})
            c = index[key]
            require(not c["needs_re_review"] and c["review_state"] in RETAINED_OUTCOMES)
            for classification in ("classification", "export_classification"):
                if classification in c:
                    require(
                        CLASSIFICATION_RANK[c[classification]]
                        <= CLASSIFICATION_RANK[p["classification"]]
                    )
            claim = model["claims"][key] = {
                k: c[k]
                for k in (
                    "subject",
                    "relationship",
                    "object",
                    "value",
                    "confidence",
                    "status",
                    "review_state",
                    "authority_role",
                    "established_by",
                )
                if k in c
            }
            claim.update(
                classification=p["classification"],
                iri=base + "claim/" + segment(key),
                evidence=[],
            )
            for ref in c["evidence_refs"]:
                sid = ref["source_id"]
                s = sources[sid]
                require(
                    CLASSIFICATION_RANK[s["export_classification"]]
                    <= CLASSIFICATION_RANK[p["classification"]]
                    and ref["revision"] == s["revision"]
                )
                model["sources"][sid] = {
                    "iri": base
                    + "source/"
                    + segment(sid)
                    + "/"
                    + segment(ref["revision"]),
                    "revision": ref["revision"],
                    "classification": s["export_classification"],
                }
                claim["evidence"].append(sid)
            claim["evidence"].sort()
        for c in model["claims"].values():
            for v in (c["subject"], c.get("object", "")):
                if v.startswith("assertion:"):
                    require(v[10:] in selected)
                if v.startswith("source:"):
                    require(v[7:] in model["sources"])
    if policy.get("approvedDigest") is not None:
        require(policy["approvedDigest"] == digest(model))
    return model


def hashes(folder: Path) -> dict[str, str]:
    """Return the SHA-256 of every release file except the manifest."""
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in folder.iterdir()
        if p.name != "manifest.json"
    }


def build(area: Path, policy: dict[str, Any], out: Path, rdf: bool = False, strict: bool = False) -> str:
    """Write one release folder and return its digest; nothing is left behind on failure."""
    paths = load_yaml_file(area / "ontology-area.yaml")["paths"]
    # External publishers may enumerate every JSON file in their output tree.
    for key in ("graph", "report"):
        if key in paths:
            require(
                not out.resolve().is_relative_to((area / paths[key]).resolve().parent)
            )
    m = project(area, policy)
    report = {
        "mapped": sorted(m["terms"]),
        "extension": [
            "status",
            "classification",
            "scoped claim fields",
            "directed endpoints",
        ],
        "unsupported": {
            "actions": "application approvals and transitions",
            "inverse": "inverse cardinalities",
        },
        "excluded": [
            "unselected records",
            "examples",
            "paths",
            "excerpts",
            "instances",
            "metrics",
            "lifecycle",
            "scoped synonyms unless explicitly approved",
            "review identities",
            "other source fields",
        ],
    }
    require(not out.exists())
    temp = Path(tempfile.mkdtemp(dir=out.parent))
    try:
        if rdf:
            import exchange_rdf

            exchange_rdf.write(temp, m, report)
        else:
            report["excluded"].append("RDF and shapes disabled")
        if strict:
            require(rdf and not set(report["unsupported"]).intersection(m["terms"]))
        store.sqlite(temp / "snapshot.db", m)
        report["sqlParity"] = True
        (temp / "fidelity.json").write_text(encode(report))
        (temp / "registry.json").write_text(encode(m))
        (temp / "manifest.json").write_text(
            encode(
                {
                    "mapping": EXCHANGE_VERSION,
                    "profile": m["profile"],
                    "inputDigest": digest(m),
                    "files": hashes(temp),
                }
            )
        )
        temp.rename(out)
    except BaseException:
        shutil.rmtree(temp)
        raise
    return digest(m)


def release(folder: Path) -> Projection:
    """Load a release after checking its files and digest."""
    meta = json.loads((folder / "manifest.json").read_text())
    m = json.loads((folder / "registry.json").read_text())
    require(
        meta["mapping"] == EXCHANGE_VERSION
        and meta["profile"] == m["profile"]
        and meta["files"] == hashes(folder)
        and digest(m) == meta["inputDigest"]
        and m["version"] == EXCHANGE_VERSION
    )
    return m


def compare(a: Projection, b: Projection) -> dict[str, list[str]]:
    """Return added, retired, changed and breaking term IDs from release `a` to `b`."""
    require(a["base"] == b["base"] and a["profile"] == b["profile"])
    old, new = a["terms"], b["terms"]
    common = old.keys() & new.keys()
    retired = (old.keys() - new.keys()) | {
        k for k in common if new[k].get("deprecated") and not old[k].get("deprecated")
    }
    changed = {k for k in common if old[k] != new[k]}
    return {
        "added": sorted(new.keys() - old.keys()),
        "retired": sorted(retired),
        "changed": sorted(changed),
        "breaking": sorted(
            retired
            | {
                k
                for k in changed
                if any(
                    old[k].get(f) != new[k].get(f)
                    for f in set(old[k]) | set(new[k])
                    if f not in ("labels", "aliases")
                )
            }
        ),
    }


def federation(registry: dict[str, Any], models: list[Projection]) -> dict[str, Any]:
    """Return approved cross-area mappings as triples, plus the stale ones."""
    from rdflib import SKOS, Graph, URIRef

    graph = Graph()
    require(registry["version"] == EXCHANGE_VERSION)
    areas = {m["base"]: m for m in models}
    require(
        len(areas) == len(models)
        and all(
            m["profile"] == "vocabulary"
            and CLASSIFICATION_RANK[m["classification"]]
            <= CLASSIFICATION_RANK[registry["classification"]]
            for m in models
        )
    )
    deps = registry["dependencies"]
    require(
        set(deps) == set(areas) and all(set(v) <= set(areas) for v in deps.values())
    )
    TopologicalSorter(deps).prepare()
    checksums = {key: digest(model) for key, model in areas.items()}
    decisions = {}
    alerts = []
    for i, row in enumerate(registry["mappings"]):
        if row["review"] != "approved":
            continue
        require(
            row["rationale"].strip() and row["predicate"] in MATCH_TYPES,
        )
        nodes = []
        for base, key, checksum in (row["source"], row["target"]):
            m = areas[base]
            t = m["terms"].get(key)
            if not t or t.get("deprecated") or checksum != checksums[base]:
                alerts.append(i)
                break
            nodes.append(URIRef(t["iri"] + "/concept"))
        else:
            pair = tuple(sorted(nodes))
            require(decisions.setdefault(pair, row["predicate"]) == row["predicate"])
            graph.add((nodes[0], SKOS[row["predicate"]], nodes[1]))
    return {
        "stale": alerts,
        "turtle": "".join(sorted(graph.serialize(format="nt").splitlines(True))),
    }


def unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Build a JSON object, refusing duplicate keys."""
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def main() -> int:
    """Run one release command."""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in (
        "build",
        "lookup",
        "postgres",
        "check",
        "compare",
        "federate",
        "verify",
    ):
        p = sub.add_parser(name)
        p.add_argument("path", type=Path)
        if name == "build":
            p.add_argument("policy", type=Path)
            p.add_argument("output", type=Path)
            p.add_argument("--rdf", action="store_true")
            p.add_argument("--strict", action="store_true")
        if name == "lookup":
            p.add_argument("kind", choices=("alias", "neighbors", "evidence"))
            p.add_argument("value")
            p.add_argument("--postgres", action="store_true")
        if name in ("check", "compare"):
            p.add_argument("other", type=Path)
        if name == "federate":
            p.add_argument("folders", type=Path, nargs="+")
    a = parser.parse_args()
    if a.cmd == "build":
        result = build(
            a.path,
            json.loads(a.policy.read_text(), object_pairs_hook=unique_fields),
            a.output,
            a.rdf,
            a.strict,
        )
    elif a.cmd == "federate":
        result = federation(
            json.loads(a.path.read_text(), object_pairs_hook=unique_fields),
            [release(f) for f in a.folders],
        )
    else:
        m = release(a.path)
        if a.cmd == "check":
            import exchange_rdf

            result = exchange_rdf.check(a.path, a.other)
        elif a.cmd == "compare":
            result = compare(m, release(a.other))
        elif a.cmd == "postgres":
            result = store.postgres(m, digest(m))
        elif a.cmd == "lookup" and a.postgres:
            result = store.postgres(m, digest(m), (a.kind, a.value))
        else:
            db = store.sqlite3.connect(
                (a.path / "snapshot.db").resolve().as_uri() + "?mode=ro", uri=True
            )
            try:
                if a.cmd == "verify":
                    store.parity(db, m)
                    result = {"sqlParity": True}
                else:
                    result = store.lookup(db, a.kind, a.value)
            finally:
                db.close()
    print(encode(result))
    return int(
        isinstance(result, dict)
        and (result.get("conforms") is False or bool(result.get("stale")))
    )


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ImportError:
        sys.exit(
            "Install optional packages with python -m pip install -r requirements-exchange.txt"
        )
    except Exception:  # noqa: BLE001 - backend errors may contain credentials or private paths
        sys.exit(
            "Exchange failed. Check validated inputs, unique IDs, scope, dependencies, destination and database configuration."
        )
