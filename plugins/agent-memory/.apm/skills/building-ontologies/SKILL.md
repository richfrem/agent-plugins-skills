---
name: building-ontologies
description: "Builds operational domain ontologies that tie documents, knowledge graphs, MCP tools and skills to one vocabulary, and answers ad hoc questions against existing knowledge areas using deterministic evidence retrieval. Use when defining canonical entities, synonyms, relationships, business rules or guarded state-changing actions, setting up or continuing a named knowledge area, ingesting a repo, PDF, MCP source or schema into a knowledge area, asking 'What do we know about X?' against a knowledge area, or when RAG, graph and tool vocabularies drift apart. Not for general vector search (use managing-vector-db)."
---

# Building Ontologies

Produces one ontology file that the RAG corpus, knowledge graph, MCP tools and skills all share, so a thing has one name everywhere and actions that change state are guarded. Named knowledge areas can be set up, resumed and queried.

## Contents

- [Constraints](#constraints) • [Workflow](#workflow) • [Quick start](#quick-start) • [Verification](#verification) • [References](#references)

## Constraints

1. **Competency questions first.** Confirm 5-10 questions or decisions before modelling. Every entity, attribute, relationship, metric and action carries `serves: [CQ ids]`; delete what serves none.
2. **TBox and ABox stay apart.** The file holds definitions, relationships, rules and actions only. Instance data (real customers, orders, rows) is referenced by `abox.source`, never embedded.
3. **Semantic layer** names the world: canonical entities, `(system, term)` scoped synonyms, one `source_of_truth` per attribute, typed directed relationships, lifecycle states, metrics.
4. **Kinetic layer** names what may change it. Each action maps to one MCP tool, one API or `tool: manual`, with closed-world same-entity `kind: guard` preconditions, a state transition and a human approval gate. `kinetic.actions: []` is valid when nothing changes state.
5. **Axioms are never gates.** `axioms` are open-world meaning. `guards` and `invariants` are strict checks where missing data fails closed: value checks need `min_count >= 1`; explicit absence uses `max_count: 0`.
6. **You draft, a person validates.** Every element carries `evidence` and `status` (`observed`, `reported`, `inferred`). Never set `review` yourself; record only what a human expert decided (`validated`, `corrected` or `rejected`, with `by` and `on`). The CLI cannot verify review freshness.
7. **Never invent** a source of truth, tool name or approver. Ask, or record `unknown` and stop before any action is marked executable.
8. **Keep this skill domain-neutral.** Never put a real project, client, system, repository, person or area detail in the skill, its scripts, defaults, tests, templates or logs. Use the invented order-fulfilment and returns examples and describe a lesson by its general cause. Area facts belong in that area's own files.

## Workflow

| Request | Follow |
|---|---|
| Not sure, or returning to an area | [interactive-guide.md](references/interactive-guide.md): intent menu, source picker, one recommended next action. New to ontologies: offer the [primer](references/ontology-primer.md) |
| New area | Stage A interview in [guided-ingestion.md](references/guided-ingestion.md#guiding-the-user), one question per message, skipping what is answered; then `workspace.py init` ([knowledge-areas.md](references/knowledge-areas.md)) |
| "Continue the ontology for X" | `workspace.py locate`, then `status`; summarize pending work without re-asking for paths. Run `check-revision` when revised sources arrive |
| No live data: manuals, schema, code map, or nothing yet | [schema-first-modeling.md](references/schema-first-modeling.md). Never stall on `abox.source: unknown` |
| Ingest a repo, document, MCP source or schema | [guided-ingestion.md](references/guided-ingestion.md): scope and wait for approval, then extract, verify, review, merge, finalize. Up to 5 files: [small batch](references/interactive-guide.md#small-batches); otherwise a [gated wave](references/interactive-guide.md#gated-waves) |
| Preserve a structured source record during migration | [Evidence snapshots](references/evidence-snapshots.md) with `evidence_snapshot.py` for mapped, revision-bound records |
| Import a verified producer handoff | `structured_handoff.py validate`, then `import`; the producer never writes area companion files directly |
| "Is this current?", "refresh" | [refreshing-knowledge.md](references/refreshing-knowledge.md): detect read-only, agree scope, re-extract. Regenerating alone adds no new knowledge |
| "What do we know about X?" | [answering-knowledge-questions.md](references/answering-knowledge-questions.md): run `query_ontology.py` first. Read-only: cite sources and revisions, separate area facts from interpretation, surface gaps and conflicts |
| Review names, duplicate concepts, aliases or relationship direction | [Vocabulary review](references/vocabulary-review.md), then take identity and meaning questions to the owner |
| "Fix / reconcile X" | [correcting-knowledge.md](references/correcting-knowledge.md): check the primary authority, keep conflict history, re-verify with the same query |

Never commit, push or merge unless asked. To build or extend the model:

1. Copy [ontology-template.yaml](assets/ontology-template.yaml) to the area and fill the semantic layer from confirmed questions only ([semantic-vs-kinetic.md](references/semantic-vs-kinetic.md)). For databases, start from the schema or data dictionary, not a live connection.
2. List the actions the questions imply, including manual steps, with guards, transition and approval ([owl-shacl-patterns.md](references/owl-shacl-patterns.md)).
3. With no live rows, stress-test each action on a scratch synthetic ABox using `check_vertical_slice.py` (happy path matches, adversarial cases do not), trace every question, and log unvalidated assumptions ([schema-first-modeling.md](references/schema-first-modeling.md)).
4. Run `validate_ontology.py` and fix every error before showing the file as done.
5. **After every merge of claims**, run `workflow_gate.py finalize --manifest <area>/ontology-area.yaml`: kinds, titles, validation, audits and export in one call. Then do the `next_steps` that `merge` printed. A merge is finished only when you can explain every new island, orphan and one-link person or organization.
6. Run `python3 scripts/review_vocabulary.py --manifest <area>/ontology-area.yaml` after export. Review every noun group and verb against the schema using [vocabulary review](references/vocabulary-review.md). Report questions nothing serves and elements that serve none; ask which to drop or add.
7. Discover this area's own perspectives and domains with `suggest_perspectives.py`, and have the owner confirm them ([domain-analysis.md](references/domain-analysis.md#discover-perspectives-and-domains-for-this-area)). Never reuse another area's list.
8. Take the expert through the report's Review queue, riskiest first, with specific confirm, correct or reject questions, and record their decisions. Check with `--require-review`; run `--check-promotion` before promoting.

## Quick start

```bash
pip install -r requirements.txt
python3 scripts/workspace.py init --repo . --id order-fulfilment --title "Order fulfilment" --root temp/knowledge-area-order-fulfilment --expect-ignored
cp assets/ontology-template.yaml temp/knowledge-area-order-fulfilment/ontology.yaml
python3 scripts/workflow_gate.py finalize --manifest temp/knowledge-area-order-fulfilment/ontology-area.yaml
python3 scripts/query_ontology.py --manifest temp/knowledge-area-order-fulfilment/ontology-area.yaml --query "Order" --json
python3 scripts/structured_handoff.py validate --manifest <area>/ontology-area.yaml --bundle handoff.json
python3 scripts/structured_handoff.py import --manifest <area>/ontology-area.yaml --bundle handoff.json
```

## Verification

`python3 scripts/validate_ontology.py <area>/ontology.yaml` exits `0` with no errors, `1` with errors and `2` when the file cannot be loaded. Flags and completion criteria: [acceptance-criteria.md](references/acceptance-criteria.md). Sensitive data: build from schema only and run `scripts/check_sensitivity.py --area-dir <area>` before export ([schema-first-modeling.md](references/schema-first-modeling.md#6c-privacy-safe-input-schema-only-no-raw-data)). Maintainers: `pip install -r requirements-dev.txt && python3 -m pytest scripts -q`; routing and task cases are in `evals/`.

## References

- [adding-sources-and-discovery.md](references/adding-sources-and-discovery.md): playbook per source type, human overrides, downstream plugin review.
- [structured handoff schema](assets/structured-handoff.schema.json): validated producer contract for parser and specialist inputs.
- [subagent-extraction-prompt.md](references/subagent-extraction-prompt.md) and [claim-review-prompt.md](references/claim-review-prompt.md): worker and independent reviewer prompts.
- [user-refinements.md](references/user-refinements.md): where each user correction goes (`apply_corrections.py`).
- [resolving-unknowns.md](references/resolving-unknowns.md): look a term up before asking (`lookup_term.py`); inventory ownership filter.
- [managing-aliases.md](references/managing-aliases.md): acronyms, legacy names and name registries (`import_aliases.py`).
- [domain-analysis.md](references/domain-analysis.md): concept classes, kinds, titles, domains, retyping, catches from review.
- [technologies-and-interfaces.md](references/technologies-and-interfaces.md): platforms and services as concepts; bulk clean-up (`relabel_claims.py`, `purge_nodes.py`).
- [relationship-labels.md](references/relationship-labels.md): label contract and wrong-label smells.
- [report-viewer.md](references/report-viewer.md): the offline HTML report, reviewer workflow, area settings, rebuild.
- [ontology-workflow.mmd](references/ontology-workflow.mmd): whole workflow. Per source: [cold start](references/workflows/schema-first-cold-start.mmd), [manuals and wiki](references/workflows/docs-manuals-wiki.mmd), [code and code maps](references/workflows/code-and-codemap.mmd), [spreadsheets and schemas](references/workflows/spreadsheets-and-schemas.mmd), [tickets, design and prior analysis](references/workflows/secondary-and-design-inputs.mmd).
- Worked areas: [order-fulfilment](assets/examples/order-fulfilment/ontology.yaml), [forms-signature-trace](assets/examples/forms-signature-trace/ontology-area.yaml). `/ontology` command: [ontology-command.md](assets/ontology-command.md).
- Templates: [area manifest](assets/workspace-manifest-template.yaml), [aliases](assets/aliases-template.json), [domain model](assets/domain-model-template.md), [domain review prompt](assets/domain-review-prompt.md), [refresh runbook](assets/refresh-runbook-template.md), [override Word](assets/override-template.docx) and [JSON](assets/override-template.json).
- [simulation-rehearsals.md](references/simulation-rehearsals.md): for maintainers; rehearsals and version comparison.
