# Relationship labels

An edge should read as a sentence: subject, a label that says what the link does for that pair of types, object. Run `scripts/audit_relationships.py --manifest <ontology-area.yaml>` after every merge and fix what it reports.

## What a good edge looks like

Two sources set the bar.

**A hand-built phrase map (one source text analysed word by word).** Every edge carried a label specific to the two things it joined (`exceeds_limit`, `triggers_step_3`, `bounded_to_review`), so a reader knew what the link meant without opening the source. Each box also named its type (verb, quantifier, rule, principle, outcome), and the page ended with one plain-language sentence for the whole. Copy the habits, not the labels:

1. The label depends on the type pair. The same label between other types means something else.
2. Each edge can be said in one sentence a clerk would accept: "Rule 3 limits the Order Details procedure."
3. The authority for the edge is visible (the excerpt and source).
4. A short composite meaning sits above the parts.

**NVIDIA Auto Ontology (`reference-repos\auto-ontology`).** Its modeling reference (`skills\nvidia-ontology-management\references\modeling.md`) gives every relationship a contract: source and target, direction and business role, expected multiplicity, key and null behaviour, observed coverage, approved query direction and known fan-out risk, validity and version, and source evidence. It also says a matching name is not proof of a join, and a non-empty answer does not certify meaning. We have no database, so use the parts that carry over: direction, business role, evidence and validity. Add multiplicity (one parent procedure, many steps) where the manuals state it.

## Rules

- One label, one meaning per type pair. If a label covers many type pairs with different meanings, it is a catch-all. Split it.
- Direction reads subject to object as a sentence. A step belongs to a procedure, so `step part_of procedure`. Do not record it as `procedure requires step`.
- `requires` means a real prerequisite (you cannot do A until B exists or is done). Decomposition, order and mere mention are not prerequisites.
- `applies_to` is the weakest label. Use it only when no other label fits, and say in the edge sentence what it applies to and how.
- A manual topic that only names a system is scope, not a relationship between the system and a capability. Record it as `documents`, and mark it INFERRED unless the excerpt says so. If the topic is really a rule ("Do not…", "Always…"), make it a `policy` and use `constrains`.
- Confidence follows the excerpt. EXTRACTED means the excerpt states the link. INFERRED means we read it in. AMBIGUOUS means a second reader could disagree.
- An inferred link is stronger when a second source agrees. Auto Ontology stores an inferred link only after a check passes (the join returns rows). Our equivalent is a second source or a lookup in `lookup_term.py`.
- Certified or reviewed marks a human looked. It changes nothing about how the graph is queried. Never set it on our behalf.

## Contract by type pair

These are the defaults in `scripts/audit_relationships.py` (`CONTRACT`, plus the `part_of` rule in `off_contract`). A pair outside the list is not an error, it is a review item.

| Label | Subject types | Object types | Reads as |
|---|---|---|---|
| `part_of` | same type as the object, or role to organization | same type, or organization | "belongs to", "is a step of", "is a team in" |
| `constrains` | policy | capability, resource, entity, role, organization | "limits", "is a rule for" |
| `governs` | organization, policy, role | organization, domain, capability, resource, role, entity | "has authority over" |
| `implements` | resource, organization, capability | capability, policy, initiative, entity | "carries out", "delivers" |
| `enables` | resource, capability, organization, initiative | capability, entity, resource, organization, initiative | "makes possible", "creates" |
| `depends_on` | resource, capability, initiative | resource, capability, entity | "cannot run without" |
| `requires` | capability, initiative, role | capability, resource, entity, role, policy | "needs first" (a prerequisite, not a step) |
| `supplies_input` | resource, capability, entity, organization | resource, capability, entity | "sends data to" |
| `applies_to` | any | any | catch-all; avoid |

## Wrong labels the audit finds by name shape

| Smell | Pattern | Use instead |
|---|---|---|
| `step_as_requires` | `capability:XProcedure requires capability:XProcedureStepN` | `step part_of procedure` |
| `rule_as_applies_to` | `policy:…RuleN applies_to capability:…Procedure` | `constrains` |
| `topic_scope_as_applies_to` | `…TopicN applies_to resource/organization` | `documents`; `constrains` when the topic is a rule (`policy:`) |

## Other checks

- **Reciprocal pairs.** Two systems that each `supplies_input` or `depends_on` the other are often two flows, so name each flow in the edge sentence, or one of them is reversed.
- **Weak evidence.** If most claims of a label that carry a confidence are not EXTRACTED, the label is being used as a guess. Fix the extraction prompt, not the claims one by one. Claims with no confidence are reported as unmarked; that says nothing about their strength.
- **Edge sentence.** A claim may carry an optional `description`: one plain sentence saying what the link means. The audit reports how many claims have one. Write it for the claims a reviewer will see first, such as capability groupings and links between organizations.
- **Display names.** Auto Ontology tells the model to use CamelCase term names, but it stores a separate user-friendly label with spaces. Do the same: the id is for linking, the label is the source's own wording (see `suggest_titles.py`).
- **Placeholders.** When Auto Ontology cannot name a term it stores a placeholder and marks its generation status `fallback`. Treat our name-only descriptions and `…ProcedureResultN` nodes the same way: they are placeholders that need a person.

## Workflow

1. Run the audit. Fix the smells at the source (the mining script or the extraction prompt) so the next merge does not bring them back.
2. For off-contract pairs, read the excerpt and either relabel, retype one end (`retype_nodes.py`) or drop the claim.
3. Re-run after the merge. Compare the counts with the last run.
4. Never set `review.outcome`. People validate.
