# Top-Down Modeling: Data-Less & Middle-Out Construction

Use this workflow when building an ontology with **zero existing data, databases, or sample records** (pure top-down), or when combining confirmed competency questions with partial policy/domain docs before schemas arrive (middle-out).

## 1. Mode Selection

| Available Inputs | Mode | Path |
|---|---|---|
| CQs + domain expert / policy intent only | **Top-down** | Follow this file; set `abox.source: unknown`, `status: inferred` |
| Repos, schemas, PDFs, or exports exist | **Bottom-up** | Follow [guided-ingestion.md](guided-ingestion.md) |
| CQs + partial docs, data arrives later | **Middle-out** | Draft TBox here first, then ingest sources and reconcile |

## 2. Standards Reuse Before Inventing Terms

Before coining a new entity, attribute, or relationship, check established vocabularies and record what you borrow (without claiming full compliance):
- **Cross-domain:** Schema.org (products, orders, people, events), Dublin Core (documents, dates, creators), SKOS (taxonomies, aliases), PROV-O (provenance, agents, activities).
- **Sector-specific:** FIBO (finance/party-role separation), HL7 FHIR (healthcare), ISO 19100 (geospatial), or the platform vendor's reference model.

## 3. Data-Less SME Elicitation (One Question at a Time)

When no documents exist, interview the domain owner in 4 short passes (each with a recommended default):
1. **Entities & boundaries:** What are the core nouns, and what is each *not* (e.g., `Order` vs `Quote`)?
2. **Lifecycles & transitions:** Which states does each core entity move through, and what is the `initial` state?
3. **Rules & kinetic gates:** Which actions change state, what must hold *before* they run (`guard`), what must *always* hold (`invariant`), and who approves high-risk actions?
4. **Authority & synonyms:** For each attribute, which system/team is the single `source_of_truth` (or `unknown`), and what other names do teams use?

## 4. Formalization, Naming & Gloss Rules

- **Canonical naming:** `PascalCase` for `entities` (`OrderItem`), `snake_case` for `attributes`, `relationships`, `metrics`, and `actions` (`payment_status`, `cancel_order`), and prefixed IDs for `CQ1..CQ10`, `AX-1`, `G-*`, `INV-*`.
- **Unambiguous gloss:** Every `definition` must state genus + differentia (what it *is* and what it is *not*).
- **Relationship semantics:** Always set `from`, `to`, and `cardinality` (`one-to-one`, `one-to-many`, `many-to-many`). Where inverse, transitive, or symmetric behavior matters to a CQ or guard, state it explicitly in the relationship's `definition` (e.g., "Transitive: if A part_of B and B part_of C, then A part_of C").

## 5. Over-Abstraction Guardrails

- **No deep hierarchies:** Keep `subclass_of` depth <= 2 unless a deeper split is required to answer a specific CQ or scope a guard.
- **No premature generalization:** Never invent abstract supertypes (`BaseEntity`, `AbstractRecord`, `Thing`) unless at least 2 concrete entities share a CQ-driven attribute or guard.
- **No speculative modeling:** Do not add "might need later" attributes, states, or entities. If it serves no CQ, delete it.

## 6. Synthetic Stress-Testing & Assumption Tracking

Because no real ABox exists yet, test the draft TBox against **synthetic instances** before expert review:
1. Create `<area>/scratch/synthetic-abox.json` (never embed instances in `ontology.yaml`). Shape expected by `scripts/check_vertical_slice.py`; each record's `lifecycle_state` must equal the action's `transition.from` to pass, and other keys are guard `path` attributes:
   ```json
   {"records": [{"id": "ORD-1", "lifecycle_state": "paid", "payment_status": "captured"}]}
   ```
2. Include at least **1 happy-path record** and **2 adversarial edge cases** per action (e.g., missing required attribute to test fail-closed `min_count: 1`, wrong `lifecycle_state`, disallowed value, boundary numeric value).
3. For **each modeled action**, run:
   ```bash
   python3 scripts/check_vertical_slice.py \
     --ontology <area>/ontology.yaml \
     --abox <area>/scratch/synthetic-abox.json \
     --action <action_id>
   ```
   Happy-path records must report `matched: true`; every adversarial record must report `matched: false` with the blocking guard in `failures`. Any other outcome means the guards or lifecycle are wrong: fix the TBox and re-run.
4. Trace each competency question by hand against the same records (the script checks guards, not CQ answerability). Fix any missing attribute, ambiguous state, or unanswerable CQ.
5. Record all unvalidated top-down assumptions in `<area>/assumptions.md` (`id`, `element`, `assumption`, `status: UNVALIDATED`, `how_to_verify_with_real_data`).

## 6b. Evidence and the Draft / Promotion Boundary

- **`evidence` in a data-less draft:** replace the template's `<source> (<location>)` placeholders with real provenance, e.g. `["sme-interview:2026-12-17#order-cancellation"]` or `["standard:Schema.org#Order"]`. Pair with `status: inferred` (or `reported` if a secondary source says so), never `observed`.
- **Draft is done when** base `scripts/validate_ontology.py` exits `0` and `scripts/check_vertical_slice.py` shows the expected matched/blocked results.
- **Promotion stays blocked on purpose:** `--check-promotion` fails until real `tool` / `approver_role` bindings replace `unknown` and a human records `review` decisions. Do not fake either to get a pass.

## 7. Real-Data Handoff Loop

When real schemas, exports, or documents later arrive:
1. Register the source in `sources.yaml` and update `abox.source` in `ontology.yaml`.
2. Run `scripts/workspace.py check-revision` / ingest the source via [guided-ingestion.md](guided-ingestion.md).
3. Reconcile `<area>/assumptions.md`: promote confirmed elements from `status: inferred` to `status: observed` with real `evidence` citations; flag contradicted assumptions as conflicts for human review.
