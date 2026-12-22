# Review names and directed relationships

Run `python3 scripts/review_vocabulary.py --manifest <area>/ontology-area.yaml` after export and again after corrections. It prints JSON. Keep it at the area's full internal classification because it joins the full assertions and pending proposals even if the graph was filtered. Successful execution means the inventory loaded. It does not approve the model.

## Review all nouns by type

1. Read each group in `nouns` with the owner. Compare title, definition, kind, approved schema meaning, system-scoped synonyms, graph aliases, weak hints and pending proposals. Display titles can be generated. Never infer approval from their presence.
2. Triage `technical_labels`, `collisions`, `scope_conflicts`, `proposal_conflicts` and `unmatched_proposals`. Compare examples and counterexamples, identifier scope, lifecycle, cardinality and the competency questions. Two names can denote the same concept without sharing a word. Compare across groups even when no collision was found.
3. Explain `schema_only` and `graph_only_entities`. Check filtering, folded identities and stale exports before proposing a new class. A physical table might implement a domain entity or several of them.
4. For each candidate record both source locators and revisions, concept IDs, kind, proposed preferred noun, scope, alternative terms, rationale, counterevidence and the owner's decision in the existing area review process. Use the owner's domain language for the preferred noun. Keep stable IDs. Source authority for a field value does not decide the preferred title.

## Decide what the link means

| Evidence | Representation after human confirmation |
|---|---|
| Two interchangeable names in the same scope | One concept and an exact alias |
| A name is equivalent only in one system | A scoped semantic synonym with system and term |
| Ambiguous word, partial overlap or uncertain identity | Keep separate pending evidence, use a related search hint only if justified |
| Different concepts connected by an operation | A typed, directed relationship with evidence |
| Two existing IDs appear equivalent | Investigate all incoming and outgoing edges before an explicit identity migration |

For example, a procedure may call an order a purchase. Check whether both include cancelled orders and have the same identity. A return refers to an order and can occur several times. It needs a relationship, even if a service interview loosely calls both a request. Never promote a producer's exact proposal automatically. A colon-bearing alias can redirect an ID during ingestion. Follow [managing aliases](managing-aliases.md) and [corrections](correcting-knowledge.md).

## Read each verb as a sentence

Compare `schema_verbs` (domain relations with cardinality) against `verbs` (individual evidence claims) and the existing `relationship_audit`. The two vocabularies serve different purposes. Check each subject, verb and object against the cited revision, intended direction, allowed endpoint types, operation, cardinality and applicable time. A compatible type pair is only a structural check. Review unclassified pairs, possible reversals, weak evidence and overly general verbs using [relationship labels](relationship-labels.md). Resolve missing endpoints against export scope. A literal value assertion is not an object edge.

Return a list of reviewed groups, questionable sentences with claim IDs, proposed corrections and open questions. Record decisions through the existing workflow, rerun finalize and compare the inventory. Test retrieval with the preferred noun and each approved alternate spelling. Never write a decision on someone's behalf.
