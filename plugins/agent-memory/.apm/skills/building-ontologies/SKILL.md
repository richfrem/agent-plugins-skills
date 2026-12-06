---
name: building-ontologies
description: "Builds operational domain ontologies that tie documents, knowledge graphs, MCP tools and skills to one vocabulary. Use when defining canonical entities, synonyms, relationships, business rules or guarded state-changing actions, or when RAG, graph and tool vocabularies drift apart. Not for populating or querying a graph, or for vector search (use managing-vector-db)."
---

# Building Ontologies

Produces one ontology file that every system shares: the RAG corpus, the knowledge graph, the MCP tools and the skills. It stops the same thing having different names in each system, and it guards actions that change state.

## Contents

- [Constraints](#constraints) • [Workflow](#workflow) • [Quick start](#quick-start) • [Verification](#verification) • [References](#references)

## Constraints

1. **Competency questions first.** Collect 5-10 operational questions or decisions the ontology must answer before modelling anything. Every entity, attribute, relationship, metric and action carries `serves: [CQ ids]`. Anything that serves no question is deleted, not kept "for later".
2. **TBox and ABox stay apart.** The ontology file holds the schema only: definitions, relationships, rules, actions. Instance data (real customers, orders, rows) lives elsewhere and is referenced by `abox.source`. Never embed instances in the file.
3. **Semantic layer** names the world: canonical entities, cross-system synonyms, one `source_of_truth` per attribute, typed directed relationships, lifecycle states, metric definitions.
4. **Kinetic layer** names what may change it: each action maps to one MCP tool or API, lists closed-world same-entity `kind: guard` preconditions, a post-condition state transition and a human approval gate.
5. **Open-world meaning vs closed-world checks.** `axioms` (subclass, equivalence, disjointness) define meaning and allow inference. `guards` and `invariants` are strict pass/fail checks where missing data fails closed: value checks (`in`, `not_in`, `pattern`, `min`, `max`) require `min_count >= 1`, and explicit absence uses `max_count: 0`. Never use an axiom as a gate.
6. **You draft, a person validates.** Every element (including axioms) carries `evidence` and `status` (`observed`, `reported` or `inferred`). The `review` field (`validated`, `corrected` or `rejected`, with `by` and `on`) is set only after a human expert decides; never set it yourself. Review records are application data whose freshness the CLI cannot yet verify.
7. Never invent a source of truth, tool name or approver. Ask the user, or record `unknown` and stop before any action is marked executable.

## Workflow

1. Interview for the decision the ontology supports, then write the 5-10 competency questions and get the user to confirm them. Do not model further until they are confirmed.
2. Copy [assets/ontology-template.yaml](assets/ontology-template.yaml) to the project and fill the semantic layer from the questions only. See [semantic-vs-kinetic.md](references/semantic-vs-kinetic.md).
3. List the actions the questions imply. For each, write same-entity guards, the state transition and the approval gate. See [owl-shacl-patterns.md](references/owl-shacl-patterns.md).
4. Run the validator and fix every error before showing the file as done.
5. Report the questions that no element serves and the elements that serve none; ask the user which to drop or add.
6. Hand the draft to the expert as specific confirm, correct or reject questions, riskiest first. Record their decisions in `review` as the user relays them. Use `--require-review` to verify every element has a recorded decision, and `--check-promotion` before promoting: isolated rejected items may be omitted, but any retained item depending on an excluded or unreviewed item—or carrying placeholder evidence—blocks promotion.

## Quick start

```bash
pip install -r requirements.txt
cp assets/ontology-template.yaml ./ontology.yaml
python3 scripts/validate_ontology.py ./ontology.yaml
```

## Verification

Flags:
- `--json`: machine-readable report (`{ok, review, errors, warnings}`, plus `promotion` only when `--check-promotion` is passed; exit `2` load errors also emit JSON).
- `--strict-provenance`: missing `evidence` or `status` is an error, not a warning.
- `--require-review`: every reviewable element must have a recorded `review` outcome (including `rejected`).
- `--check-promotion`: promotion gate—omits isolated `rejected` items, fails if any item is unreviewed, if any retained item has missing/placeholder evidence, or if any retained item depends directly or transitively on an excluded/blocked item.

Exit codes: `0` no errors (warnings may remain), `1` shape/semantic/review/promotion errors, `2` file read, missing PyYAML, or YAML parse/duplicate-key error. The validator checks structure, traceability and promotion rules; it cannot judge domain truth or review freshness, so have the domain owner review the entities and guards.

Routing and task-success cases are in `evals/evals.json` and `evals/task-success.json`.

## References

- [semantic-vs-kinetic.md](references/semantic-vs-kinetic.md): the two layers, what goes in each, synonym and source-of-truth rules.
- [owl-shacl-patterns.md](references/owl-shacl-patterns.md): open-world axioms vs closed-world guards, missing-value rules, and OWL/SHACL export notes.
- [acceptance-criteria.md](references/acceptance-criteria.md): what must hold before the skill's output is called done.
- [assets/ontology-template.yaml](assets/ontology-template.yaml): a working template for an invented example domain.
