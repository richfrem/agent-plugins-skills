# Prepare a governed local release

## Contents

[Constraints](#constraints) · [Publication interview](#publication-interview) · [Quick start](#quick-start) · [Workflow](#workflow) · [Verification](#verification)

## Constraints

Default to local vocabulary. Never assume a reviewed definition grants publication rights. Do not distribute, write to shared services or activate unapproved mappings.

## Publication interview

For routine regeneration of an existing authorized output, reuse its established manifest and policy. For new publication requirements, ask one question at a time, skipping anything already answered:

1. Who is the intended audience (executives, business experts, technical teams, AI agents or external systems)?
2. What is the purpose (understanding, exploration, reporting, interoperability, integration or archival snapshot)?
3. Which output formats are required?
   - **Executable in this skill:** offline HTML/D3 (`export_ontology_graph.py`), default JSON graph, learning pages (`export_learning_page.py`), RDF/Turtle, OWL, SKOS, SHACL, JSON-LD, SQLite, PostgreSQL, federation/mapping validation (`exchange.py`), and chat JSONL training data from approved examples (`export_training_data.py`, [training-datasets.md](../training-datasets.md)).
   - **Documented integration guidance only (not deployed here):** Apache Jena / Fuseki loopback hosting and external service deployment (`../exchange-services.md`).
4. What classification ceiling and authorization apply?
5. May evidence excerpts, provenance, source locators and internal annotations be included?
6. What downstream compatibility requirements exist (default JSON/HTML contracts, stable IDs)?
7. Local offline publication or an external service (never deploy externally without explicit authorization)?
8. One-time snapshot or recurring publication?

## Quick start

Run these commands from the `publishing-ontologies` skill directory (`scripts/exchange.py`; shared core utilities resolve automatically from sibling `../building-ontologies/scripts/`). Read [semantic-interoperability.md](../semantic-interoperability.md). Confirm namespace, selected IDs, approval, clearance and a fresh destination separate from existing outputs. These commands build and verify the SQLite projection.

```sh
python3 scripts/exchange.py build "$area" "$policy" "$destination"
python3 scripts/exchange.py verify "$destination"
```

## Workflow

1. Confirm the active source release and check dependency closure. Use the evidence profile only when explicitly authorized. Keep disputes as claims. Preserve source revisions, supplied confidence and review state.
2. Add --rdf to build for semantic output with optional extras. Inspect fidelity before using shapes. Keep procedural approvals in the application. Use check for local Turtle instances.
3. Compare releases by stable IDs. For federation or services load [exchange-services.md](../exchange-services.md). Require a reviewed rationale and current checksums. Never chain close matches or infer equivalence from spelling.
4. Verify the release manifest, parity, approved scope and excluded identifiers. An unsupported selected translation needs review. Keep failed runs separate from accepted snapshots.

## Verification

Give the local path, digest, limitations and remaining owner decisions. Leave authoritative YAML and JSON unchanged. A server deployment is a separate action.
