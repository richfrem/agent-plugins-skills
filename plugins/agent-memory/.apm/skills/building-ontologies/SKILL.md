---
name: building-ontologies
description: "Builds operational domain ontologies that tie documents, knowledge graphs, MCP tools and skills to one vocabulary. Use when defining canonical entities, synonyms, relationships, business rules or guarded state-changing actions, or when RAG, graph and tool vocabularies drift apart. Not for populating or querying a graph, or for vector search (use managing-vector-db)."
---

# Building Ontologies

Produces one ontology file that every system shares: the RAG corpus, the knowledge graph, the MCP tools and the skills. It stops the same thing having different names in each system, and it guards actions that change state.

## Contents

- [Constraints](#constraints) • [Quick start](#quick-start) • [Workflow](#workflow) • [Verification](#verification) • [References](#references)

## Constraints

1. **Competency questions first.** Collect 5-10 operational questions or decisions the ontology must answer before modelling anything. Every entity, attribute, relationship, metric and action carries `serves: [CQ ids]`. Anything that serves no question is deleted, not kept "for later".
2. **TBox and ABox stay apart.** The ontology file holds the schema only: definitions, relationships, rules, actions. Instance data (real customers, orders, rows) lives elsewhere and is referenced by `abox.source`. Never embed instances in the file.
3. **Semantic layer** names the world: canonical entities, cross-system synonyms, one `source_of_truth` per attribute, typed directed relationships, lifecycle states, metric definitions.
4. **Kinetic layer** names what may change it: each action maps to one MCP tool or API, lists closed-world preconditions, a post-condition state transition and a human approval gate.
5. **Open-world meaning vs closed-world checks.** `axioms` (subclass, equivalence, disjointness) define meaning and allow inference. `guards` and `invariants` are strict pass/fail checks that must pass before an action runs. Never use an axiom as a gate: missing data is "unknown" under open-world rules and would let the action through.
6. **You draft, a person validates.** Every element carries `evidence` (source citations) and `status` (`observed`, `reported` or `inferred`). The `review` field (`validated`, `corrected` or `rejected`, with who and when) is set only after a human expert has decided; never set it yourself. Report how many elements are unreviewed, and never promote the ontology into a system of record while any are.
7. Never invent a source of truth, tool name or approver. Ask the user, or record `unknown` and stop before any action is marked executable.

## Workflow

1. Interview for the decision the ontology supports, then write the 5-10 competency questions and get the user to confirm them. Do not model further until they are confirmed.
2. Copy [assets/ontology-template.yaml](assets/ontology-template.yaml) to the project and fill the semantic layer from the questions only. See [semantic-vs-kinetic.md](references/semantic-vs-kinetic.md).
3. List the actions the questions imply. For each, write guards, the state transition and the approval gate. See [owl-shacl-patterns.md](references/owl-shacl-patterns.md).
4. Run the validator and fix every error before showing the file as done.
5. Report the questions that no element serves and the elements that serve none; ask the user which to drop or add.
6. Hand the draft to the expert as specific confirm, correct or reject questions, riskiest first. Record their decisions in `review` as the user relays them. Before any promotion, run with `--require-review`; it must exit 0, and rejected or unreviewed elements are left out.

## Quick start

```bash
cp assets/ontology-template.yaml ./ontology.yaml
python3 scripts/validate_ontology.py ./ontology.yaml
```

## Verification

Add `--json` for machine-readable output, `--strict-provenance` to make missing `evidence` or `status` an error, and `--require-review` to make any element without a human review outcome an error (the gate before promoting). Exit code 0 means no errors (warnings may remain), 1 means errors, 2 means the file could not be read. Needs PyYAML (`pip install pyyaml`). The validator checks structure and traceability; it cannot judge whether a definition is correct, so have the domain owner review the entities and guards.

Routing and task-success cases are in `evals/evals.json` and `evals/task-success.json`.

## References

- [semantic-vs-kinetic.md](references/semantic-vs-kinetic.md): the two layers, what goes in each, synonym and source-of-truth rules.
- [owl-shacl-patterns.md](references/owl-shacl-patterns.md): which rule belongs in an axiom and which in a guard, with patterns and how to export to OWL and SHACL.
- [acceptance-criteria.md](references/acceptance-criteria.md): what must hold before the skill's output is called done.
- [assets/ontology-template.yaml](assets/ontology-template.yaml): a working template for an invented example domain.
