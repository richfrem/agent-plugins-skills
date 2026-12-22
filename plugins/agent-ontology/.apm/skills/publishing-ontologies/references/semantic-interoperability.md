# Export reviewed knowledge

![Canonical files feed scoped RDF, SQL and existing viewer workflows](architecture.svg)

[Editable architecture](architecture.mmd) · [PostgreSQL, Fuseki and federation](exchange-services.md)

## Offline example

Run from the `publishing-ontologies/` skill directory in a virtual environment. Install `requirements-exchange.txt` (`rdflib`, `pyshacl`, `psycopg[binary]`) only for semantic or server features. SQLite works with `requirements.txt` (`PyYAML`).

```sh
python3 -m pip install -r requirements.txt
python3 -m pip install -r requirements-exchange.txt
area=../building-ontologies/assets/examples/forms-signature-trace
work=$(mktemp -d)
python3 scripts/exchange.py build "$area" "$area/publication.json" "$work/v1" --rdf
python3 scripts/exchange.py lookup "$work/v1" alias Form
python3 scripts/exchange.py lookup "$work/v1" neighbors FormSubmission
python3 scripts/exchange.py verify "$work/v1"
cat "$work/v1/fidelity.json"
```

Expect FormSubmission and FormVersion, the directed uses_version edge and sqlParity true. Omit --rdf for SQLite alone. Each build needs a new destination under an existing local directory. A staging directory becomes visible as a release after validation and parity checks. Keep the previous release until readers switch. Remove the disposable work directory after testing.

## Publication contract

Use the [synthetic policy](../../building-ontologies/assets/examples/forms-signature-trace/publication.json) as a field guide. Keep real policies with the reviewed area. Choose a controlled HTTPS namespace, publisher, owner, release string, profile and clearance ceiling (public, internal or restricted). Explicitly approve each selected record and its classification. A person must review the actual projection, including IDs, language tags, labels, approved aliases, rule operands and metadata. Never treat an existing domain review as publication approval. Check sensitivity before release. Set approvedDigest to the reviewed build's printed digest to reject changes on rebuild. Keep policy and digest in access-controlled version history. A checksum alone cannot authenticate the publisher.

The area manifest supplies id and relative paths. The exporter validates the ontology and companions with the original validators. YAML and JSON remain authoritative. Keep area and term IDs stable when editing labels. The term IRI is namespace/escaped-area/term/escaped-id. Attribute keys use Entity.name. A concept adds /concept. The version IRI uses /release/escaped-release. A changed ID creates a new identity. Retain the old record with deprecated true and replacement set to the new ID. Duplicate IDs and missing selected dependencies fail the build.

The vocabulary profile excludes assertions, instances, paths and evidence text. Definitions are opt-in by exact copy from the source into the policy. Use one preferred label per language and explicitly select safe alternative labels. A scoped system synonym or a weak related alias may mean something different outside its source. The exporter never promotes aliases.json redirects or inferred graph matches automatically. Keep separate copies of the original files for full context.

For authorized evidence add a claims array with id, classification and review approved for each retained assertion, set profile to evidence and raise the ceiling as authorized. Include both sides of disputes. Source revisions must match. Example selection for the fixture at internal clearance follows.

```json
[
  {"id":"ASN-V1-POLICY","classification":"internal","review":"approved"},
  {"id":"ASN-V1-TRAINING","classification":"internal","review":"approved"}
]
```

Use lookup RELEASE evidence ASN-V1-POLICY. Treat the entire release including its database, registry, query results and diagnostics as sensitive at the ceiling. Free text and opaque endpoint IDs require manual review. Approval is a local policy input. This tool has no identity provider, redaction engine or upload step.

## Fidelity and validation

| Source | Projection |
|---|---|
| semantic.entities and attributes | OWL classes and datatype properties. SKOS concepts link through the publisher's extension/denotes predicate. |
| relationships | OWL object properties with explicit origin and target annotations. Avoid global domain and range inference. SHACL checks target class and forward maximum one for many-to-one and one-to-one. |
| axioms | Reviewed subclass, equivalent class and disjoint class statements under open-world semantics. |
| kinetic.guards | Invariants support min_count, max_count and in. Action guards and other operators remain application checks. |
| assertions and sources | Claim resources hold local subject, relationship, object or value, review state, authority and supplied status and confidence. PROV derivations point to revision-specific sources. No asserted claim triples or invented confidence. |
| Other fields | The extension record holds selected term metadata. Keep lifecycle, metrics, service bindings, evidence excerpts and reviewer details in the canonical area. |

ontology.ttl uses the N-Triples subset of Turtle. Expanded ontology.jsonld needs no remote context. Both are parsed and compared by graph isomorphism. shapes.ttl is separate. fidelity.json explains scope and unsupported translations. --rdf --strict rejects unsupported selected terms. The input digest covers canonical filtered data only. manifest.json hashes each output. Verify local trusted releases before consumption. Never load untrusted SQL snapshots.

Run `python3 scripts/exchange.py check RELEASE local-data.ttl` (from `publishing-ontologies/`) with explicit instance types and term IRIs. pySHACL returns conforms and focus/path pairs, exits nonzero for violations and enables no inference. A missing required value fails validation even though OWL leaves it unknown. The regression fixture adds a required invariant to the guarded example. Keep reports private. Validation is separate from vocabulary creation and cannot authorize an action.
