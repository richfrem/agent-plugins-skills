# Ontology Primer

A short introduction for people who have never built an ontology. Examples use an invented returns office.

An **ontology** is an agreed list of the things a business talks about, how they relate, and the rules that apply. Its value is that people, documents and software use the same word for the same thing.

## Contents

- [Nouns: concepts](#nouns-concepts) • [Verbs: relationships](#verbs-relationships) • [Meaning versus gates](#meaning-versus-gates) • [Schema versus data](#schema-versus-data) • [Knowledge graph and evidence](#knowledge-graph-and-evidence) • [Common mistakes](#common-mistakes) • [Learn more](#learn-more)

## Nouns: concepts

Every concept has one ID, written `type:Name`.

| Type | Plain meaning | Example |
|---|---|---|
| `entity` | A business object people create, change or file | `entity:ReturnRequest` |
| `resource` | A system, application, data store or shared register | `resource:ReturnsRegister` |
| `organization` | An office, team or outside body | `organization:ReturnsOffice` |
| `role` | A job someone does, not a named person | `role:ReturnsClerk` |
| `domain` | A subject area that groups concepts | `domain:CustomerReturns` |
| `initiative` | A project or programme | `initiative:ReturnsRedesign` |
| `capability` | Something the business can do, including a procedure | `capability:ApproveReturn` |
| `policy` | A rule someone with authority has set | `policy:ReceiptRequired` |

Other names for the same thing ("RMA", "return form") are recorded as synonyms, so a search for any of them finds one concept.

## Verbs: relationships

A relationship has a direction and a specific meaning. `A relates to B` tells you nothing; these do:

- `capability:CheckReceipt part_of capability:ApproveReturn`: the check is one step of the procedure. Writing `ApproveReturn requires CheckReceipt` would wrongly say the check is something separate that must exist first.
- `policy:ReceiptRequired constrains capability:ApproveReturn`: the rule limits how approval is done. If the policy changes, you can list every procedure it affects.

The wrong verb gives wrong answers later, so the skill audits them. See [relationship-labels.md](relationship-labels.md).

## Meaning versus gates

| | Says | If information is missing |
|---|---|---|
| **Axiom** (open-world) | What words mean: "an online return is a kind of return" | Nothing is concluded; it may simply be unrecorded |
| **Guard** (closed-world) | What must hold before one action: "receipt is attached" | The check fails and the action is blocked |
| **Invariant** (closed-world) | What must hold at all times: "every return has an owner" | The check fails |

Never use an axiom to stop something happening. Only a guard can do that. See [owl-shacl-patterns.md](owl-shacl-patterns.md).

## Schema versus data

- **TBox** (schema): definitions, rules and permitted actions. "A return request has a status." This is `ontology.yaml`.
- **ABox** (data): the real records. "Return 1042 is approved." These stay in your register or database; the ontology only says where they are, in `abox.source`.

You can build and test the schema before any data is available. See [schema-first-modeling.md](schema-first-modeling.md).

## Knowledge graph and evidence

Reading a source produces small **claims**, each one a single fact joining two concepts. Put together, the claims form a **knowledge graph** you can explore and question.

Every claim carries its evidence: which source, which version, and a word-for-word quote. It also records what kind of authority it has, such as a written rule, how a system behaves, or advice. If the manual and the system disagree, both claims stay and are marked as contradicting each other.

A named person can settle a disagreement with a **human override**. It outranks every other source, and the replaced claim is kept, so the history stays visible.

## Common mistakes

Most ontology efforts fail in one of five ways, any one of which is enough to stall the work:

| Mistake | How you'll notice | What to do |
|---|---|---|
| Trying to cover everything | Months go by with nothing anyone can use | Answer a few real questions first, then add more |
| Just a list of names | A category tree with no links or rules | Add how things connect and the rules they follow |
| Never compared with real cases | Fine to start from the structure, but nobody ever holds it up against a real example | Now and then walk through one real case, system setup or document; note the source of any records (`abox.source`), which are optional |
| Nobody uses it | No AI tool, search or report reads it | Give tools a way to look things up, and make them use it |
| Nobody owns it | Definitions slowly go out of date | Name an owner, review regularly, record who approved changes |

The viewer's "Learn ontologies" tab has the same list as the *Common Ontology Errors* topic.

## Learn more

External, vendor-neutral introductions:

- [Ontology Development 101](https://protege.stanford.edu/publications/ontology_development/ontology101.pdf) (Stanford): the classic step-by-step guide; start here.
- [Schema.org: getting started](https://schema.org/docs/gs.html): a widely used everyday vocabulary to borrow from.
- [SKOS Primer](https://www.w3.org/TR/skos-primer/) (W3C): terms, synonyms, and broader or narrower topics.
- [OWL 2 Primer](https://www.w3.org/TR/owl2-primer/) (W3C): formal meaning and open-world reasoning.
- [SHACL](https://www.w3.org/TR/shacl/) (W3C): formal checks on data, the idea behind guards. This is a specification, so use it as a reference.
- [PROV-O](https://www.w3.org/TR/prov-o/) (W3C): recording where information came from. The [PROV Primer](https://www.w3.org/TR/prov-primer/) is easier to read first.

Next: [interactive-guide.md](interactive-guide.md).
