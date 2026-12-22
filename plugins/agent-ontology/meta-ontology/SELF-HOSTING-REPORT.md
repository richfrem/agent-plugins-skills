# Self-Hosting Acceptance Report — `agent-ontology`

Generated using the plugin's own real scripts (`workspace.py`, `workflow_gate.py`, `validate_ontology.py`, `audit_graph.py`, `audit_relationships.py`, `export_ontology_graph.py`, `query_ontology.py`, `check_sensitivity.py`, `suggest_perspectives.py`) against `plugins/agent-ontology/`.

## 1. Outputs Produced

| Artifact | Path | Notes |
|---|---|---|
| Area manifest + viewer perspectives | `temp/knowledge-area-agent-ontology/ontology-area.yaml` | Configures custom perspectives (`architecture`, `agents_roles`, `use_cases`, `governance`, `schema`), `source_categories`, and `viewer.intro.analogy` |
| Canonical TBox ontology | `temp/knowledge-area-agent-ontology/ontology.yaml` | 10 CQs, 10 entity types, 9 relationships, 2 metrics, 2 axioms, 3 guards/invariants, 2 actions; **0 validation errors / 0 warnings** |
| Source inventory | `temp/knowledge-area-agent-ontology/sources.yaml` | 16 real sources across `plugin_docs`, `skills_agents`, `implementation`, `governance_tests` |
| Evidence-backed claims | `temp/knowledge-area-agent-ontology/assertions.json` | 23 claims covering vision, 3 skills, 5 specialist agents, shared core, deps, contracts, use cases, and real gaps |
| JSON graph export | `temp/knowledge-area-agent-ontology/outputs/ontology.graph.json` | 107 nodes, 254 edges (`export_fingerprint: 020f80a5c6c2`, `max_classification: internal`) |
| Interactive HTML/D3 report | `temp/knowledge-area-agent-ontology/outputs/ontology.html` | Offline D3 viewer preserving the 13-node educational **Learn ontologies** tab plus **Overview**, **Explore graph**, **Review queue**, and **Concept details** |
| Graph & relationship audits | `temp/knowledge-area-agent-ontology/scratch/audit-graph.json`, `audit-relationships.json` | 58 concepts (main component 56), 2 TBox metric islands, 0 near-duplicate IDs, 0 relationship smells |

Open locally in a browser: `open temp/knowledge-area-agent-ontology/outputs/ontology.html`

## 2. Deterministic Verification Summary

- **`workflow_gate.py finalize --no-wave --json`**: `ok: true`, `validation_errors: 0`, `validation_warnings: 0`, `near_duplicate_ids: 0`, `smell_claims: 0`, `nodes: 107`, `edges: 254`.
- **Live cross-skill check**: `building-ontologies/scripts/workflow_gate.py` successfully invoked the relocated `publishing-ontologies/scripts/export_ontology_graph.py`.
- **`query_ontology.py --op evidence-gaps`**: `gaps: []` (`plugin_docs: 7`, `skills_agents: 10`, `implementation: 3`, `governance_tests: 3`).
- **`query_ontology.py --op readiness`**: `resource:AgentOntologyPlugin` → `ready: true` (`policy: 2`, `configuration: 3`, `verification: 3`, `conflicts: 0`).
- **`query_ontology.py --op trace-impact --id resource:SharedCoreUtilities`**: traced upstream dependencies from `querying-ontologies` and `publishing-ontologies`.
- **`check_sensitivity.py`**: `0 finding(s)`.

## 3. Semantic Model Quality Review (Self-Model)

- **CQ coverage**: all 10 CQs covered (`CQ1: 3`, `CQ2: 8`, `CQ3: 9`, `CQ4: 4`, `CQ5: 2`, `CQ6: 1`, `CQ7: 3`, `CQ8: 5`, `CQ9: 3`, `CQ10: 7`).
- **Explained islands (2)**: `metric:skill_count` and `metric:registered_agent_count` — expected TBox metric nodes without claim edges.
- **Single-link concepts (4)**: `ArchitectureDiagramSource`, `FusekiIntegrationGuidance`, `PyYAMLRuntimeEnv`, `SemanticAndSqlExports` — legitimate leaf evidence nodes.
- **Perspective balance**: `suggest_perspectives.py` noted `schema` holds 52% of concepts (30/58) because TBox entity/attribute metadata maps to the `schema` family; custom `viewer.perspectives` in `ontology-area.yaml` partitions architecture, agents/roles, use cases, governance, and schema cleanly without modifying viewer code.

## 4. Prioritized Plugin Gaps & Self-Hosting Observations

| Priority | Finding | Category |
|---|---|---|
| High | Bare system `python3` lacked `PyYAML` (required `.venv/bin/python`) | Environment (matches Rule 14) |
| High | Rule 8 (*self-contained skills*) vs sibling imports: all 3 skills must currently be installed together | Architecture / documented trade-off |
| Medium | `workflow_gate.py` in `building-ontologies` invokes `export_ontology_graph.py` in `publishing-ontologies` | Cross-skill runtime coupling (intentional for `finalize` contract) |
| Medium | `diagrams/architecture.svg` has not been re-rendered since 5 agents were added to `diagrams/architecture.mmd` | Stale visual artifact |
| Low | `source.kind` does not include `policy` (only `doc`, `procedure`, `manual`, etc.) — `SRC-DEP-RULE` required `kind: doc` | Schema discovery note |
| Low | `TBox` `metrics` appear as orphan/island nodes in `audit_graph.py` unless referenced by claims | Graph audit signal |
| Low | Apache Jena / Fuseki is documented integration guidance only, not an executable deployer | Intent vs implementation distinction |

## 5. Self-Hosting Experience Notes

- **What worked cleanly:** `workspace.py init`, `validate_ontology.py`, `workflow_gate.py finalize`, `export_ontology_graph.py`, `query_ontology.py` (`trace-impact`, `evidence-gaps`, `readiness`), `check_sensitivity.py`, and `suggest_perspectives.py` all executed end to end on the newly separated 3-skill layout with **zero code changes to the plugin**.
- **What was NOT exercised in this pass:** parallel `ontology-evidence-extractor` wave spawning on every file in `plugins/agent-ontology/`, independent `ontology-claim-reviewer` / `ontology-model-reviewer` subagent invocations, and `exchange.py --rdf` (requires optional `requirements-exchange.txt`).
- **Viewer enhancement needed?** None for this acceptance test — `ontology-area.yaml`'s `viewer.perspectives` and `viewer.intro` delivered the full overview + educational meta-ontology + plugin graph exploration experience using the existing unmodified viewer.
