# Open-World Axioms and Closed-World Guards

## Contents

- [The rule](#the-rule) • [Axioms](#axioms-owl-style) • [Guards and invariants](#guards-and-invariants-shacl-style) • [Choosing](#choosing) • [Exporting](#exporting)

## The rule

OWL reasons under the open-world assumption: a fact you cannot find is unknown, not false. SHACL validates under the closed-world assumption: a fact that is not in the data is missing, and a missing required fact fails. Meaning goes in axioms. Permission to act goes in guards.

## Axioms (OWL-style)

Use for taxonomy and meaning. They allow inference but never block anything.

```yaml
axioms:
  - {id: AX-1, kind: subclass_of, subject: ExpressOrder, object: Order}
  - {id: AX-2, kind: disjoint_with, subject: Order, object: Quote}
  - {id: AX-3, kind: equivalent_to, subject: Client, object: Customer}
```

Allowed `kind` values: `subclass_of`, `equivalent_to`, `disjoint_with`. Subjects and objects are entity ids.

## Guards and invariants (SHACL-style)

- `guard`: checked immediately before one action. Listed in that action's `preconditions`.
- `invariant`: must hold for an entity at all times; checked on any write and on audit.

```yaml
guards:
  - id: G-ORDER-HAS-PAYMENT
    kind: guard
    entity: Order
    path: payment_status
    check: {min_count: 1, in: [captured]}
    message: Order cannot ship without captured payment.
```

Supported `check` keys: `min_count`, `max_count`, `in`, `not_in`, `pattern`, `min`, `max`. At least one is required. Every guard names an `entity` and a `path` (an attribute of that entity) that exist in the semantic layer, and a human-readable `message` shown when it fails.

## Choosing

| Question | Put it in |
|---|---|
| "Is an ExpressOrder an Order?" | axiom |
| "May this order be cancelled now?" | guard on the cancel action |
| "Every order must have a customer." | invariant |
| "What does 'active' mean?" | entity definition and lifecycle state |

If a rule would pass because data is absent, it is in the wrong place; write it as a guard with `min_count: 1`.

## Exporting

The YAML is the source. Generate OWL (Turtle) from `entities`, `relationships` and `axioms`, and SHACL shapes from `guards` and `invariants`, with whatever tooling the project uses (for example rdflib and pySHACL). This skill does not ship an exporter. Before relying on an export, confirm with the user which reasoner and validator will consume it.
