---
name: building-ontologies
description: "Builds operational domain ontologies that tie documents, knowledge graphs, MCP tools and skills to one vocabulary, and answers ad hoc questions against existing knowledge areas using deterministic evidence retrieval. Use when defining canonical entities, synonyms, relationships, business rules or guarded state-changing actions, setting up or continuing a named knowledge area, ingesting a repo, PDF, MCP source or schema into a knowledge area, asking 'What do we know about X?' against a knowledge area, or when RAG, graph and tool vocabularies drift apart. Not for general vector search (use managing-vector-db)."
---

# Building Ontologies

Produces one ontology file that every system shares: the RAG corpus, the knowledge graph, the MCP tools and the skills. It stops the same thing having different names in each system, guards actions that change state, and supports setting up and resuming named knowledge areas.

## Contents

- [Constraints](#constraints) • [Workflow](#workflow) • [Quick start](#quick-start) • [Verification](#verification) • [References](#references)

## Constraints

1. **Competency questions first.** Collect 5-10 operational questions or decisions the ontology must answer before modelling anything. Every entity, attribute, relationship, metric and action carries `serves: [CQ ids]`. Anything that serves no question is deleted, not kept "for later".
2. **TBox and ABox stay apart.** The ontology file holds the schema only: definitions, relationships, rules, actions. Instance data (real customers, orders, rows) lives elsewhere and is referenced by `abox.source`. Never embed instances in the file.
3. **Semantic layer** names the world: canonical entities, `(system, term)` scoped synonyms, one `source_of_truth` per attribute, typed directed relationships, lifecycle states, metric definitions.
4. **Kinetic layer** names what may change it: each action maps to one MCP tool or API, lists closed-world same-entity `kind: guard` preconditions, a post-condition state transition and a human approval gate.
5. **Open-world meaning vs closed-world checks.** `axioms` (subclass, equivalence, disjointness) define meaning and allow inference. `guards` and `invariants` are strict pass/fail checks where missing data fails closed: value checks (`in`, `not_in`, `pattern`, `min`, `max`) require `min_count >= 1`, and explicit absence uses `max_count: 0`. Never use an axiom as a gate.
6. **You draft, a person validates.** Every element (including axioms) carries `evidence` and `status` (`observed`, `reported` or `inferred`). The `review` field (`validated`, `corrected` or `rejected`, with `by` and `on`) is set only after a human expert decides; never set it yourself. Review records are application data whose freshness the CLI cannot yet verify.
7. Never invent a source of truth, tool name or approver. Ask the user, or record `unknown` and stop before any action is marked executable.

## Workflow

1. **Set up or resume the knowledge area** (see [knowledge-areas.md](references/knowledge-areas.md)):
   - *Route by mode:* **Top-down** (no data, schemas, or docs yet → follow [top-down-modeling.md](references/top-down-modeling.md)), **Bottom-up** (existing repos, schemas, or docs → follow [guided-ingestion.md](references/guided-ingestion.md)), or **Middle-out** (draft TBox from CQs + standards first, then ingest available sources and reconcile). Never stall if `abox.source` is `unknown`.
   - *First run:* Ask three things—(a) 5-10 competency questions, (b) available sources across procedures, manuals, training, SharePoint/PDFs, code, APIs, database schemas/exports, and skills (or 'none yet' for pure top-down; registering unreadable sources for later), and (c) where the area lives. Verify Git-ignored roots with `git check-ignore` and initialize `ontology-area.yaml` via `scripts/workspace.py init`.
   - *Continue ("continue the ontology for X"):* Run `scripts/workspace.py locate` and `status` to reopen the manifest (including inside Git-ignored roots or via local pointer), summarize pending work without re-asking for paths, and run `check-revision` when revised sources arrive so earlier evidence and reviews are preserved while changed claims are flagged.
   - *Guided ingestion ("ingest this repo, PDF, MCP source or schema into the ontology at <place>", "start an ontology for X"):* Follow [guided-ingestion.md](references/guided-ingestion.md): work out which stage applies (no area yet, no questions yet, first source, add a repo, refresh), guide the user through each gate, scope first and wait for approval, then pilot, one cheap subagent per file (or per unit for infrastructure code), verified merge, plugin alignment review, and skill improvements. Never commit, push or merge unless asked.
   - *Refresh ("is this current?", "refresh / update the ontology"):* Follow [refreshing-knowledge.md](references/refreshing-knowledge.md): detect read-only, report changed, unchanged and unknown sources, agree scope, then re-extract and regenerate. Regenerating alone does not make knowledge newer.
   - *Answer ad hoc questions ("What do we know about X?"):* Keep Q&A read-only (do not edit competency questions). Resolve the target area via `--manifest` or `--repo [--area]`, run `scripts/query_ontology.py --query "<short term>" --json` first, and synthesize a concise chat answer citing exact sources/revisions, separating workspace facts from domain interpretation, and surfacing category gaps, conflicts, or stale citations. See [answering-knowledge-questions.md](references/answering-knowledge-questions.md).
   - *Correct conflicts, stale claims, or gaps ("fix / reconcile X"):* When Q&A surfaces a contradiction or stale source, verify against primary authority, fix authorized source docs/guardrails (with a regression test), record separate scoped assertions preserving prior conflict history (never fabricating human validation), regenerate graph/HTML, and re-verify via the same Q&A query. See [correcting-knowledge.md](references/correcting-knowledge.md).
2. Copy [assets/ontology-template.yaml](assets/ontology-template.yaml) to the area's ontology path and fill the semantic layer from the confirmed questions only. See [semantic-vs-kinetic.md](references/semantic-vs-kinetic.md). For databases, start from schema/data dictionary/views before any live connection.
3. List the actions the questions imply. For each, write same-entity guards, the state transition and the approval gate. See [owl-shacl-patterns.md](references/owl-shacl-patterns.md).
3b. **Synthetic stress-test (when no real data exists):** Write a scratch synthetic ABox (happy path + adversarial edge cases) in `<area>/scratch/synthetic-abox.json`, trace every CQ against it, run `scripts/check_vertical_slice.py --ontology <area>/ontology.yaml --abox <area>/scratch/synthetic-abox.json --action <id>` per action (happy path `matched: true`, adversarial `matched: false`), and log unvalidated `status: inferred` assumptions for future data arrival. See [top-down-modeling.md](references/top-down-modeling.md).
4. Run the validator and fix every error before showing the file as done.
5. Report the questions that no element serves and the elements that serve none; ask the user which to drop or add.
5b. **Discover the area's perspectives and domains** (see [domain-analysis.md](references/domain-analysis.md#discover-perspectives-and-domains-for-this-area)): run `scripts/suggest_perspectives.py`, read the area's questions and largest groups of concepts, propose domains and report perspectives in the area's own words, and have the owner confirm them. Never reuse another area's list.
6. Hand the draft to the expert as specific confirm, correct or reject questions, riskiest first. Open the report's Review queue and take the expert through it riskiest first; record their decisions in `review` as the user relays them. Use `--require-review` to verify every element has a recorded decision, and `--check-promotion` before promoting: isolated rejected items may be omitted, but any retained item depending on an excluded or unreviewed item—or carrying missing/placeholder evidence or unresolved bindings—blocks promotion.

## Quick start

```bash
pip install -r requirements.txt
python3 scripts/workspace.py init --repo . --id order-fulfilment --title "Order fulfilment" --root temp/knowledge-area-order-fulfilment --expect-ignored
cp assets/ontology-template.yaml temp/knowledge-area-order-fulfilment/ontology.yaml
python3 scripts/validate_ontology.py temp/knowledge-area-order-fulfilment/ontology.yaml
python3 scripts/export_ontology_graph.py --manifest temp/knowledge-area-order-fulfilment/ontology-area.yaml
python3 scripts/query_ontology.py --manifest temp/knowledge-area-order-fulfilment/ontology-area.yaml --query "Order" --json
```

## Verification

Flags on `scripts/validate_ontology.py`:
- `--json`: machine-readable report (`{ok, review, errors, warnings}`, plus `promotion` only when `--check-promotion` is passed; exit `2` load errors also emit JSON).
- `--strict-provenance`: missing `evidence` or `status` is an error, not a warning.
- `--require-review`: every reviewable element must have a recorded `review` outcome (including `rejected`).
- `--check-promotion`: promotion gate—omits isolated `rejected` items, fails if any item is unreviewed, if any retained item has missing/invalid `status`, missing/placeholder evidence, or unresolved `tool`/`approver_role`, or if any retained item depends directly or transitively on an excluded/blocked item.

Exit codes: `0` no errors (warnings may remain), `1` shape/semantic/review/promotion errors, `2` file read/UTF-8, missing PyYAML, or YAML parse/duplicate-key error.

Routing and task-success cases are in `evals/evals.json` and `evals/task-success.json`. Run the tests with `pip install -r requirements-dev.txt && python3 -m pytest scripts -q`.

## References

- [ontology-workflow.mmd](references/ontology-workflow.mmd): end-to-end Mermaid workflow diagram covering workspace setup/resume, pre-mining scoping gate, deep-read source onboarding, validation/export, read-only Q&A, conflict correction, and continuous skill improvement.
- [knowledge-areas.md](references/knowledge-areas.md): first-run interview, workspace manifest, Git-ignored discovery, continuation workflow, and database schema-first modeling.
- [top-down-modeling.md](references/top-down-modeling.md): data-less (schema-first) and middle-out workflow, standards reuse, SME elicitation, naming/gloss rules, over-abstraction guardrails, synthetic ABox stress-testing, and real-data handoff.
- [answering-knowledge-questions.md](references/answering-knowledge-questions.md): deterministic retrieval (`scripts/query_ontology.py`, including `--op` and `--request`) and read-only evidence synthesis for ad hoc user questions ("What do we know about X?") without modifying competency questions; `/ontology` template in [assets/ontology-command.md](assets/ontology-command.md).
- [refreshing-knowledge.md](references/refreshing-knowledge.md): detecting changed sources by type, per-repository file baselines and the refresh procedure; per-area [refresh-runbook-template.md](assets/refresh-runbook-template.md).
- [correcting-knowledge.md](references/correcting-knowledge.md): 5-step correction, source maintenance, and continuous improvement workflow when Q&A uncovers stale claims, conflicting guidance, or missing evidence.
- [adding-sources-and-discovery.md](references/adding-sources-and-discovery.md): step-by-step playbook to onboard a Git repo, PDF/manual, MCP knowledge source (e.g. Microsoft Learn), DB schema, or BAE Word override and incrementally grow the graph and ontology, then review the consuming repo's plugins for needed updates.
- [managing-aliases.md](references/managing-aliases.md): creating and managing `aliases.json` (acronyms, full and legacy names), importing a name registry with `scripts/import_aliases.py`, and [assets/aliases-template.json](assets/aliases-template.json).
- [domain-analysis.md](references/domain-analysis.md): deciding what class each concept is, discovering the area's own perspectives and domains with `scripts/suggest_perspectives.py` and applying confirmed domains with `scripts/apply_domains.py`, (resource, organization, role, capability, entity, domain, policy, initiative), the sector and jurisdiction domain-decomposition review (prompt in [assets/domain-review-prompt.md](assets/domain-review-prompt.md)), re-running it after each ingest wave, and applying an approved `{old: new}` map with `scripts/retype_nodes.py` (merges need `--allow-merge`; writes `retype-ledger.json`). Fill missing summaries with `scripts/suggest_descriptions.py`. Template: [assets/domain-model-template.md](assets/domain-model-template.md). Plain Palantir-style classes (things, actions, rules, goals) and kinds via `scripts/assign_kinds.py` are described there.
- [technologies-and-interfaces.md](references/technologies-and-interfaces.md): mining platforms, databases, web services and REST modules as concepts, setting kinds (and `locked`), the 5 to 10 competency-question limit, and `relabel_claims.py` and `purge_nodes.py` for cleaning up after bulk changes.
- [relationship-labels.md](references/relationship-labels.md): what a good edge label looks like, the label contract per node-type pair, and `scripts/audit_relationships.py --manifest <ontology-area.yaml>` (type-pair matrix, catch-all labels, wrong-label smells such as a step linked with `requires`, off-contract pairs, reciprocal pairs, weak evidence). Run it after every merge.
- [resolving-unknowns.md](references/resolving-unknowns.md): look a term up before asking the user; `scripts/lookup_term.py --area-dir <area> --term "<term>"` shows what the ontology and the source documents say, then decide from the text and record it.
- Scope: `scripts/filter_inventory_scope.py --area-dir <area> --inventory <app-inventory.json> --source-prefix <inventory-source-id-prefix> --allow-ministry <CODE>` drops inventory-only systems from owners outside the allowed list unless an allowed owner's record lists them or a manual supports them (`--dry-run` first; writes `scope-filter.json`). Run it after every inventory ingest.
- After every merge: `ingest_claims.py merge` prints `next_steps`; do them (kinds, titles, validate, export, `audit_graph.py`, link each one-link organization or role via `lookup_term.py`, catches row). A merge is not finished until the audit shows no new islands, orphans or one-link people and organizations you can explain.
- Titles: `scripts/suggest_titles.py --area-dir <area> [--retype-out map.json]` writes `titles.json` so the viewer shows "Do Not Use Browser X in the Warehouse" instead of the squashed id (it reads the real topic name from the description, drops `TopicNN` and `Procedure`, shows `StepN` as "step N"). Topics whose title reads as a rule (Do not, Never, Always, Must, Policy) are listed in `--retype-out` as a capability-to-policy map for `retype_nodes.py`. Run it after `assign_kinds.py`, before export.
- [user-refinements.md](references/user-refinements.md): where each user correction goes; `scripts/apply_corrections.py add` records names, definitions, aliases and links deterministically as human-override claims.
- [guided-ingestion.md](references/guided-ingestion.md): guided end-to-end runbook, with or without an existing area: stage check, user questions at each gate, scoping, branches, pilot, fan-out, rules, infrastructure-as-code settings.
- [subagent-extraction-prompt.md](references/subagent-extraction-prompt.md): reusable one-file-per-subagent prompt (and summary-only backfill prompt) for cheap models; its output is gated by `scripts/ingest_claims.py` (`verify`, `merge`, `set-summary`, `context`), which rejects non-verbatim excerpts and stores a per-source `summary`.
- [semantic-vs-kinetic.md](references/semantic-vs-kinetic.md): the two layers, what goes in each, synonym and source-of-truth rules.
- [owl-shacl-patterns.md](references/owl-shacl-patterns.md): open-world axioms vs closed-world guards, missing-value rules, and OWL/SHACL export notes.
- [acceptance-criteria.md](references/acceptance-criteria.md): what must hold before the skill's output is called done.
- [assets/ontology-template.yaml](assets/ontology-template.yaml): working ontology template for an invented example domain.
- [assets/workspace-manifest-template.yaml](assets/workspace-manifest-template.yaml): relative-path knowledge-area manifest template.
- [assets/override-template.docx](assets/override-template.docx) & [assets/override-template.json](assets/override-template.json): BAE/SME Word & JSON override templates (`scripts/overrides.py create-docx | extract-docx | validate`); active human overrides take #1 precedence in exported JSON and HTML.
- [report-viewer.md](references/report-viewer.md): the report's four tabs (Overview, Explore graph, Review queue, Concept details), the reviewer workflow, design rules, rebuild and verify.
- [assets/viewer-template.html](assets/viewer-template.html): prebuilt offline report in the B.C. Design System style (rebuilt from `scripts/viewer/` using skill-root `package.json` + `package-lock.json`; zero Node/CDN at runtime).
