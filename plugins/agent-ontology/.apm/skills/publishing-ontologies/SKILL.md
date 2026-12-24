---
name: publishing-ontologies
description: "Publish ontology JSON, HTML and D3 visualizations, verify downstream compatibility, export scoped vocabularies, share semantic or SQL snapshots, and export approved examples as fine-tuning JSONL."
---

# Publishing Ontologies

Generate default JSON graph exports, offline HTML/D3 reports and learning pages, verify downstream consumer compatibility, and produce scoped semantic/SQL releases and federation mappings.

Generated files go in the area folder: `report/` for the graph and page, `search-index/` for local search files. An existing area keeps the paths in its `ontology-area.yaml`. Create no other folders.

## Contents
- [Constraints](#constraints) • [Workflow](#workflow) • [Quick start](#quick-start) • [Verification](#verification) • [References](#references)

## Constraints
1. **Read-only on facts.** Never modify authoritative ontology YAML/JSON or overrides during publication.
2. **Preserve contracts.** Keep each area's existing file names and paths (defaults `report/ontology.graph.json`, `report/index.html`), IDs, ordering, provenance and default full payload for downstream compatibility. Optional `<area>/answers.json` embeds into the HTML report only (`LLM generated` / `Current` vs `Stale` badges + `Copy prompt` button on CQ cards), leaving `ontology.graph.json` byte-identical.
3. **Classification & authorization.** Inspect definitions, overrides, examples and diagnostics for sensitive material before publishing; source filtering alone cannot clear free text. Write only authorized local outputs—never upload or replace external publications automatically.
4. **Separate optional releases.** Keep analysis reports, RDF/SQL releases, mappings and databases outside legacy consumer output directories.

## Workflow
| Request | Follow |
|---|---|
| Offline HTML/D3 report, viewer tabs, customization or learning pages | [report-viewer.md](references/report-viewer.md) (`export_ontology_graph.py`) |
| Scoped RDF, OWL, SKOS, SHACL, JSON-LD or SQLite snapshots | [sharing/README.md](references/sharing/README.md) and [semantic-interoperability.md](references/semantic-interoperability.md) (`exchange.py`) |
| PostgreSQL, Fuseki, Apache Jena or federation mappings | [exchange-services.md](references/exchange-services.md) |
| Approved question and answer examples as chat JSONL for fine-tuning | [training-datasets.md](references/training-datasets.md) (`export_training_data.py`) |
| Downstream JSON/HTML regression check | `scripts/check_publication.py` |

### Search indexes (optional)
- **First time:** offer it once, when users ask questions in words the area does not use. With the user's agreement, set it up as described in `querying-ontologies` (`querying-ontologies` → references/embeddings.md).
- **After that:** every export of the area's own graph refreshes the existing claim and saved-question indexes. Report `search_index` from the output. A failed refresh never fails the export; searches fall back to keywords.
- Never include `search-index/` in a release.

### Viewer report steps
1. For supplied exports, read as delivered; for a pending merge, finalize in `building-ontologies` first.
2. Run `../building-ontologies/scripts/check_sensitivity.py` and review free text; use `--omit-restricted` only when omissions are authorized.
3. Compare JSON and output set against an approved snapshot for identical inputs.
4. Open local HTML and verify Overview, Knowledge graph, search, Sources & evidence, Claim filter, a citation and Concept details work offline.

**Working on the whole area?** Follow `building-ontologies` → references/full-cycle.md, which ends with its checklist (scripts/area_checklist.py).

## Quick start
Owned exporters, D3 viewer toolchain, assets and exchange scripts live in this skill (shared core modules `constants.py`, `yaml_loader.py`, `validate_ontology.py`, `assertions.py`, `overrides.py`, `promotion.py` resolve from sibling `../building-ontologies/scripts/` without loading `building-ontologies/SKILL.md`).

**Runtime prerequisites:** `requirements.txt` (`PyYAML`) for exporters; `requirements-exchange.txt` (`rdflib`, `pyshacl`, `psycopg[binary]`) for optional RDF/SHACL/PostgreSQL; `package.json` (`d3 ^7.9.0`, `d3-shape ^3.2.0`, `esbuild ^0.25.0`) only to rebuild `assets/viewer-template.html`. `check_publication.py` is stdlib-only.

```sh
# Default JSON + offline HTML/D3 export
python3 scripts/export_ontology_graph.py --manifest "$manifest" --max-classification "$ceiling"

# Scoped SQLite/RDF release (add --rdf for OWL/SKOS/SHACL/JSON-LD)
python3 scripts/exchange.py build "$area" "$policy" "$destination"
python3 scripts/exchange.py verify "$destination"

# Byte-equality regression check
python3 scripts/check_publication.py "$baseline_outputs" "$candidate_outputs"
```

## Verification
Confirm `check_publication.py` exits `0` for identical-input regressions (`1` = drift, `2` = invalid inputs) and that evidence links resolve in the viewer. Report exact artifact names, classification ceiling and any omissions. Route factual corrections back to `building-ontologies`.

## Specialist routing
Routine authorized exports run directly via `scripts/export_ontology_graph.py` or `scripts/exchange.py`. For new publication requirements use the [publication interview](references/sharing/README.md#publication-interview). For sensitive or complex releases, run **`ontology-publication-reviewer`** (`agents/ontology-publication-reviewer.md` in this plugin) before release; route factual defects to `building-ontologies` and missing analytical evidence to `querying-ontologies`.

## References
- **Viewer & presentation:** [report-viewer.md](references/report-viewer.md) · [meta-ontology.mmd](references/meta-ontology.mmd) · [package.json](package.json)
- **Scoped releases & exchange:** [sharing/README.md](references/sharing/README.md) · [semantic-interoperability.md](references/semantic-interoperability.md) · [exchange-services.md](references/exchange-services.md) · [training-datasets.md](references/training-datasets.md) · [requirements-exchange.in](requirements-exchange.in)
- **Diagrams:** [architecture.svg](references/architecture.svg) ([source](references/architecture.mmd)) · [federation.svg](references/federation.svg) ([source](references/federation.mmd))
