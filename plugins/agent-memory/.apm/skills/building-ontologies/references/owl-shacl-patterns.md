# Open-World Axioms and Closed-World Guards

## Contents

- [The rule](#the-rule) • [Axioms](#axioms-owl-style) • [Guards and invariants](#guards-and-invariants-shacl-style) • [Missing-value rule](#missing-value-rule) • [Choosing](#choosing) • [Exporting](#exporting)

## The rule

OWL reasons under the open-world assumption: a fact you cannot find is unknown, not false. SHACL validates under the closed-world assumption: a fact that is not in the data is missing, and a missing required fact fails. Meaning goes in axioms. Permission to act goes in guards.

## Axioms (OWL-style)

Use for taxonomy and meaning. They allow inference but never block anything. Axioms carry `evidence`, `status`, and (before promotion) `review` just like other elements; rejecting an axiom's `subject` or `object` entity blocks promoting a retained axiom.

```yaml
axioms:
  - {id: AX-1, kind: subclass_of, subject: ExpressOrder, object: Order, evidence: ["sop.md#orders"], status: observed}
  - {id: AX-2, kind: disjoint_with, subject: Order, object: Quote, evidence: ["sop.md#orders"], status: observed}
  - {id: AX-3, kind: equivalent_to, subject: Client, object: Customer, evidence: ["sop.md#customers"], status: observed}
```

Allowed `kind` values: `subclass_of`, `equivalent_to`, `disjoint_with`. Subjects and objects are entity ids.

## Guards and invariants (SHACL-style)

- `guard`: checked immediately before one action on the **same entity**. Listed in that action's `preconditions`.
- `invariant`: must hold for an entity at all times; checked on any write and on audit. Do not list invariants in action `preconditions`.

Cross-entity guards are intentionally deferred until a concrete use case defines traversal, zero/multiple-record behavior, and live-data boundaries.

```yaml
guards:
  - id: G-ORDER-HAS-PAYMENT
    kind: guard
    entity: Order
    path: payment_status
    check: {min_count: 1, in: [captured]}
    message: Order cannot ship without captured payment.
    evidence: ["ops-sop-v2.md#payment-capture"]
    status: observed
```

Supported `check` keys: `min_count`, `max_count`, `in`, `not_in`, `pattern`, `min`, `max`. At least one is required. Every guard names an `entity` and a `path` (an attribute of that entity) that exist in the semantic layer, and a human-readable `message` shown when it fails.

## Missing-value rule

Action preconditions fail closed when required state is absent:

- Any value check (`in`, `not_in`, `pattern`, `min`, `max`) **must** also include `min_count >= 1`. An exclusion check like `not_in: [refunded]` without `min_count: 1` is a validation error, because missing data would otherwise be ambiguous.
- If absence itself is the rule, model it explicitly with `max_count: 0` (with no value operators).

## Choosing

| Question | Put it in |
|---|---|
| "Is an ExpressOrder an Order?" | axiom |
| "May this order be cancelled now?" | guard(s) on the cancel action (e.g., fulfilment and refund state) |
| "Every order must have a customer." | invariant |
| "What does 'active' mean?" | entity definition and lifecycle state |

## Exporting

The YAML is the source. Generate OWL (Turtle) from `entities`, `relationships` and `axioms`, and SHACL shapes from `guards` and `invariants`, with whatever tooling the project uses (for example rdflib and pySHACL). This skill does not ship an exporter. Before relying on an export, confirm with the user which reasoner and validator will consume it.
