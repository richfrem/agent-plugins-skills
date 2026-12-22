# Semantic and Kinetic Layers

## Contents

- [Why two layers](#why-two-layers) • [Semantic layer](#semantic-layer) • [Kinetic layer](#kinetic-layer) • [Competency questions](#competency-questions) • [TBox and ABox](#tbox-and-abox) • [Common mistakes](#common-mistakes)

## Why two layers

Retrieval and graphs answer "what is true". Tools and skills change what is true. Mixing them lets a vague definition authorise a real write. Keep the semantic layer descriptive and the kinetic layer guarded.

## Semantic layer

| Element | Required fields | Rule |
|---|---|---|
| `entities` | `id`, `definition`, `serves` | One canonical id per concept (`^[A-Za-z][A-Za-z0-9_-]*$`). The definition says what it is and what it is not. |
| `synonyms` (on an entity) | `term`, `system` | A term may resolve to one entity only. Two entities claiming one term is drift; the validator reports it. |
| `attributes` | `name`, `type`, `source_of_truth`, `serves` | Name the single system, named spreadsheet/register, or owning role/office that wins when sources disagree. Every other copy defers to it. Attribute names are unique per entity. |
| `lifecycle` | `states`, `initial`, `transitions` | Every transition names existing states. Actions refer to these states. |
| `relationships` | `id`, `from`, `to`, `serves` | Directed and typed. `from` and `to` are entity ids. Add `cardinality` when it matters to a guard. |
| `metrics` | `id`, `definition`, `owner`, `serves` | One definition per metric, so a dashboard and an agent compute the same number. |
| `axioms` | `id`, `kind`, `subject`, `object` | Open-world taxonomy/meaning only; never gates. Carries `evidence`, `status`, and `review` for promotion. |

## Kinetic layer

Each `action` has:

- `id`: unique action identifier (`^[A-Za-z][A-Za-z0-9_-]*$`).
- `tool`: the MCP tool or API that performs it (ask for the real name), or `manual` when a person performs it.
- `entity`: the entity it changes.
- `risk`: `low`, `medium` or `high`. High risk or irreversible actions must have boolean `approval.required: true`.
- `preconditions`: ids of same-entity `kind: guard` rules that must all pass first (closed-world; missing data fails). Do not list `kind: invariant` rules here.
- `transition`: `from` and `to` lifecycle states of that entity. Note: declaring a permitted transition is separate from runtime enforcement, which happens at the tool/service boundary.
- `approval`: boolean `required`, and `approver_role` when required (human-in-the-loop).
- `serves`: the competency questions or decisions that justify having the action.

An action with no guard, no transition or no tool is unfinished, not low-risk.

**Human-executed actions (`tool: manual`).** Use this for a procedure step a person carries out, such as updating a register or signing a form. Never invent an API to fill the field. A manual action keeps the same gates: closed-world guards, a lifecycle transition, and `approval.required: true` with an `approver_role` when it is high risk. Name the procedure in `evidence`. `manual` is a resolved binding and can be promoted, so use it only when a source or the owner confirms the step is done by hand; if you do not know how it is done, write `unknown`, which stays blocked at `--check-promotion`.

**No actions.** `kinetic.actions: []` is valid when the ontology is purely semantic or reference and models no state changes. Keep the `kinetic` section itself.

## Competency questions

Write 5-10 questions or decisions, each as `{id, question, decision}`. Examples: "Which orders may be cancelled today?", "Who owns a delayed shipment?". If the user lists more than 10, split the work into separate ontologies. If fewer than 5, the scope is probably still a topic, not a decision; keep interviewing.

Traceability runs both ways: every element points at a question, and every question should be served by at least one element. A question with nothing serving it means the model is missing something.

## TBox and ABox

- TBox: this file. Concepts, rules, permitted actions.
- ABox: the data. Reference it with `abox.source` (a path, graph name or system); the validator rejects `instances`, `individuals` or `data` at the top level.
- Examples inside definitions are fine if invented; real records are not.

## Common mistakes

- Modelling the whole domain "to be complete". Delete anything no question needs.
- Two systems, registers or offices both listed as source of truth for one attribute.
- A guard written as a definition ("a valid order is one that ...") instead of a check on data.
- Writing `not_in` without `min_count: 1`, which would leave missing data ambiguous.
- Marking an action `risk: low` to avoid approval. Decide risk from what breaks if it is wrong, and ask the owner.
