---
name: building-ontologies
description: "Build, extend, maintain and validate ontologies. Use for intake, modeling, refreshes, corrections, aliases, overrides and review."
---

# Building Ontologies

Build, maintain, correct and validate one ontology area. Route read-only questions and modernization analysis to `querying-ontologies`, and HTML reports, D3 visualization, exports and sharing to `publishing-ontologies`.

**Where files go.** Ask the user only for the area folder. Inside it, the YAML and JSON files at the top are maintained by people, `report/` holds the generated graph and page, and `search-index/` holds local search files that ignore themselves in Git. `history/` holds records of imports and bulk changes; keep it in Git. `scratch/` holds check results and can be deleted. Existing areas keep the paths in their `ontology-area.yaml`. Never save anything else there, and delete your own trial copies and backups before finishing.

## Contents
- [Constraints](#constraints) • [Workflow](#workflow) • [Quick start](#quick-start) • [Verification](#verification) • [References](#references)

## Constraints
1. **Competency questions first.** Confirm 5-10 questions or decisions before modeling. Every entity, attribute, relationship, metric and action carries `serves: [CQ ids]`; drop what serves none.
2. **TBox and ABox stay apart.** Definitions, relationships, rules and actions live in `ontology.yaml`. Instance rows stay in `abox.source`, never embedded. Optional cached LLM answers live separately in `answers.json` (flagged `llm_generated` until human-validated).
3. **Semantic layer:** canonical entities, `(system, term)` scoped aliases, one `source_of_truth` per attribute, typed directed relationships, lifecycle states and metrics.
4. **Kinetic layer:** each action maps to one MCP tool, API or `tool: manual`, with closed-world same-entity `kind: guard` preconditions, a state transition and a human approval gate (`kinetic.actions: []` is valid).
5. **Axioms are never gates.** `axioms` are open-world meaning. `guards` and `invariants` fail closed: value checks need `min_count >= 1`; explicit absence uses `max_count: 0`.
6. **You draft, a person validates.** Every element carries `evidence` and `status` (`observed`, `reported`, `inferred`). Never set `review` yourself; record only human decisions (`validated`, `corrected` or `rejected`, with `by` and `on`).
7. **Never invent** a source of truth, tool name or approver. Ask, or record `unknown` and stop before marking an action executable.
8. **Domain-neutral skill.** Keep real project, client, system or person details out of this skill, its scripts, defaults, templates and tests.

## Workflow
| Request | Follow |
|---|---|
| "Run the full cycle": build or bring an area fully up to date | [full-cycle.md](references/full-cycle.md) |
| Unsure, or returning to an area | [interactive-guide.md](references/interactive-guide.md); new to ontologies: [ontology-primer.md](references/ontology-primer.md) |
| New area | Stage A interview in [guided-ingestion.md](references/guided-ingestion.md#guiding-the-user), then `workspace.py init` ([knowledge-areas.md](references/knowledge-areas.md)) |
| Know what to do next, or check that nothing was missed | `area_checklist.py --manifest <area>/ontology-area.yaml`. Run it at the start and before finishing ([guide](references/area-design.md#update-an-area)) |
| Design a whole area in one file | [area-design.md](references/area-design.md) (`area_design.py`, [schema](assets/ontology-area.schema.json), [starters](assets/area-types.yaml)) |
| Continue an existing area | `workspace.py locate`, then `status`; run `compare-sources` to see what changed or was never read |
| No live data (manuals, schema, code map, or cold start) | [schema-first-modeling.md](references/schema-first-modeling.md) |
| Ingest sources (repo, doc, MCP, schema) | [guided-ingestion.md](references/guided-ingestion.md); up to 5 files: [small batch](references/interactive-guide.md#small-batches), else [gated wave](references/interactive-guide.md#gated-waves) |
| See which files changed since they were read or loaded for search | `file_status.py` ([refresh guide](references/refreshing-knowledge.md#procedure)) |
| Preserve structured migration records | [evidence-snapshots.md](references/evidence-snapshots.md) (`evidence_snapshot.py`) |
| Import verified producer handoff | `structured_handoff.py validate`, then `import` ([schema](assets/structured-handoff.schema.json)) |
| Upgrade an area built with an older version, or fix a report that mixes old and new | [upgrading-older-areas.md](references/upgrading-older-areas.md) |
| Maintain or refresh an area | [maintaining/README.md](references/maintaining/README.md), [refreshing-knowledge.md](references/refreshing-knowledge.md) |
| Fix, reconcile or override facts | [correcting-knowledge.md](references/correcting-knowledge.md), [user-refinements.md](references/user-refinements.md) (`apply_corrections.py`, `overrides.py`) |
| Review names, aliases, kinds or verbs | [vocabulary-review.md](references/vocabulary-review.md), [managing-aliases.md](references/managing-aliases.md) |
| Read-only Q&A, rule discovery or modernization (existing projects routing here) | Use `querying-ontologies` (no edits to the area) |
| HTML/D3 report, viewer customization or RDF/SQL/scoped sharing | Use `publishing-ontologies` (preserves JSON/HTML contracts) |

Never commit, push or merge unless asked. To build or extend a model:
1. Copy [ontology-template.yaml](assets/ontology-template.yaml) and fill the semantic layer ([semantic-vs-kinetic.md](references/semantic-vs-kinetic.md)) and actions ([owl-shacl-patterns.md](references/owl-shacl-patterns.md)).
2. With no live rows, stress-test actions on a scratch synthetic ABox with `check_vertical_slice.py`.
3. Validate with `validate_ontology.py` and fix every error before presenting.
4. After merging claims, run `workflow_gate.py finalize --manifest <area>/ontology-area.yaml` (runs checks, audits and default export in one call). Inspect `islands`, `orphans`, `off_contract_pairs`, `overloaded_labels`, `smell_claims`, and `with_edge_sentence` (plus `scratch/audit-relationships.json` for details) before showing the HTML.
5. Run `review_vocabulary.py` (check `collisions`, `schema_only`, `graph_only_entities`, and edge directions per [relationship-labels.md](references/relationship-labels.md)), propose area-specific domains/perspectives with `suggest_perspectives.py`, and record human review decisions (`--require-review` / `--check-promotion`).

## Quick start
```bash
pip install -r requirements.txt
python3 scripts/workspace.py init --repo . --id order-fulfilment --title "Order fulfilment" --root temp/knowledge-area-order-fulfilment --expect-ignored
cp assets/ontology-template.yaml temp/knowledge-area-order-fulfilment/ontology.yaml
python3 scripts/workflow_gate.py finalize --manifest temp/knowledge-area-order-fulfilment/ontology-area.yaml
python3 scripts/structured_handoff.py validate --manifest <area>/ontology-area.yaml --bundle handoff.json
python3 scripts/structured_handoff.py import --manifest <area>/ontology-area.yaml --bundle handoff.json
```

## After adding knowledge
Before dispatching claim reviewers, [check for reusable review receipts](references/claim-review-prompt.md#reuse-a-completed-review). The receipt tool rejects reviewer quotes that are absent from the pinned source and reports the affected claim index. Keep source registration and claim verification here. Preview the merge, then validate the updated registry and assertions before publishing. Vector ingestion cannot add facts. Search indexes for claims and saved questions belong to querying-ontologies. Hand the validated area to publishing-ontologies and keep each output separate.

## Verification
`validate_ontology.py <area>/ontology.yaml` exits `0` (clean), `1` (errors), or `2` (unreadable). Completion criteria: [acceptance-criteria.md](references/acceptance-criteria.md). Run `scripts/check_sensitivity.py --area-dir <area>` before export. Maintainers: `python3 -m pytest tests -q` and `evals/`.

## Specialist agents (use only when justified)
Small batches run directly in this skill. Delegate bounded work to `.apm/agents/` when isolation or independent review helps (handoff carries manifest, revision, CQs, IDs, locators, classification):
- **`ontology-evidence-extractor`** — parallel single-file extraction to staging JSON (`subagent-extraction-prompt.md`).
- **`ontology-claim-reviewer`** — independent quote-vs-claim review (`claim-review-prompt.md`). The ingestion guides include this step; a fresh worker can do it instead.
- **`ontology-model-reviewer`** — independent read-only semantic/structural quality review (runs deterministic audits first).

## References
- **Ingestion & modeling:** [adding-sources-and-discovery.md](references/adding-sources-and-discovery.md) · [domain-analysis.md](references/domain-analysis.md) · [technologies-and-interfaces.md](references/technologies-and-interfaces.md) · [relationship-labels.md](references/relationship-labels.md) · [resolving-unknowns.md](references/resolving-unknowns.md)
- **Prompts & workflows:** [subagent-extraction-prompt.md](references/subagent-extraction-prompt.md) · [claim-review-prompt.md](references/claim-review-prompt.md) · [ontology-workflow.mmd](references/ontology-workflow.mmd) · [workflows/](references/workflows/)
- **Templates & migration:** [ontology-template.yaml](assets/ontology-template.yaml) · [workspace-manifest-template.yaml](assets/workspace-manifest-template.yaml) · [aliases-template.json](assets/aliases-template.json) · [override-template.json](assets/override-template.json) · [sources-template.yaml](assets/sources-template.yaml) · [refresh-runbook-template.md](assets/refresh-runbook-template.md) · [migrating-from-agent-memory.md](references/migrating-from-agent-memory.md) · [upgrading-older-areas.md](references/upgrading-older-areas.md)
- **Worked areas & maintenance:** agent-ontology self-model (source checkout only, plugins/agent-ontology/meta-ontology/ontology-area.yaml) · [order-fulfilment](assets/examples/order-fulfilment/ontology.yaml) · [forms-signature-trace](assets/examples/forms-signature-trace/ontology-area.yaml) · [simulation-rehearsals.md](references/simulation-rehearsals.md)
