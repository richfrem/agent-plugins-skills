# Schema-First / Middle-Out Modeling (TBox Without ABox)

Use this workflow when there are **no live production rows** to model from (`abox.source: unknown`). Confirmed competency questions (CQs) set the scope; structural and behavioural artifacts (manuals, procedures, DDL/views, code, pre-analyzed code-map output) supply the evidence. **Pure top-down is the cold-start subset**: no artifacts exist yet, so only CQs, SME interviews and industry standards are available.

## 1. Mode Selection

| Available Inputs | Mode | Path |
|---|---|---|
| CQs + artifacts (manuals, procedures, DDL/views, code, code-map output), no live rows | **Schema-first / middle-out** (primary no-data mode) | Draft the TBox here from the CQs, ingest the artifacts through [guided-ingestion.md](guided-ingestion.md), then reconcile the two |
| CQs + SME interviews / standards only, zero artifacts | **Pure top-down** (cold-start subset) | Follow this file alone; every element is `status: inferred` |
| A whole repo of code or mostly documents, not selected manuals or schemas | **Bottom-up** | Follow [guided-ingestion.md](guided-ingestion.md) |

In schema-first mode, an element that an artifact states directly is `status: observed` with that artifact cited; anything you concluded yourself stays `inferred`. No live rows is not a reason to stall, and it is not a reason to mark everything `inferred`.

If an independent code-analysis pipeline has already produced structured output, ingest that output instead of re-reading the code: see [Pre-analyzed code map](adding-sources-and-discovery.md#7-pre-analyzed-code-map--structured-analysis-json).

## 2. Standards Reuse Before Inventing Terms

Before coining a new entity, attribute, or relationship, check established vocabularies and record what you borrow (without claiming full compliance):
- **Cross-domain:** Schema.org (products, orders, people, events), Dublin Core (documents, dates, creators), SKOS (taxonomies, aliases), PROV-O (provenance, agents, activities).
- **Sector-specific:** FIBO (finance/party-role separation), HL7 FHIR (healthcare), ISO 19100 (geospatial), or the platform vendor's reference model.

## 3. Data-Less SME Elicitation (One Question at a Time)

When no documents exist (cold start), interview the domain owner in 4 short passes (each with a recommended default):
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
   Happy-path records must report `matched: true`; every adversarial record must report `matched: false` with the blocking guard in `failures`. Expectations are per action: a happy-path record for one action may correctly be blocked for another. Read the JSON output, because the script exits `0` even when records are blocked (non-zero means it could not run). Any unexpected outcome means the guards, lifecycle or fixture are wrong: fix and re-run.
4. Trace each competency question by hand against the same records (the script checks guards, not CQ answerability). Fix any missing attribute, ambiguous state, or unanswerable CQ.
5. Record all unvalidated assumptions in `<area>/assumptions.md` (`id`, `element`, `assumption`, `status: UNVALIDATED`, `how_to_verify_with_real_data`).

## 6b. Evidence and the Draft / Promotion Boundary

- **`evidence` in a data-less draft:** cite the artifact and location where one exists (e.g. `["returns-manual.pdf#page=14"]`). On a cold start, replace the template's `<source> (<location>)` placeholders with real provenance, e.g. `["sme-interview:2026-12-17#order-cancellation"]` or `["standard:Schema.org#Order"]`. Pair interview and standards citations with `status: inferred` (or `reported` if a secondary source says so), never `observed`.
- **Draft is done when** base `scripts/validate_ontology.py` exits `0` and `scripts/check_vertical_slice.py` shows the expected matched/blocked results.
- **Promotion stays blocked on purpose:** `--check-promotion` fails until real `tool` / `approver_role` bindings replace `unknown` and a human records `review` decisions. Do not fake either to get a pass.

## 6c. Privacy-Safe Input (Schema Only, No Raw Data)

Use this when the data behind a domain cannot be shown to a model: personal records, case files, health or financial data, or anything above the area's export ceiling. You can still build a useful ontology from the shape of things.

- **What may go in:** DDL and column lists, data dictionaries, constraint and trigger definitions, policy and rule text, form and screen labels, role and menu definitions, and pre-analyzed maps (dependency maps, rule inventories, access evidence) that cite `source_path` and `line` instead of values.
- **What stays out:** rows, sample values, free-text fields, logs, screenshots of real records, and anything that names a person. If a sample is needed to see a shape, a person writes a synthetic one by hand.
- **Redact before reading:** strip default values, check-constraint literals that list real codes of a sensitive kind, and comments that quote records. Keep names and types.
- **Register every source** in `sources.yaml` with an honest `export_classification`. A restricted source can inform the model, but shared text must not name it, its title or its locator.
- **Use the schema-only prompt** in [subagent-extraction-prompt.md](subagent-extraction-prompt.md#schema-only-prompt-no-raw-data). Quotes are structural text only: a column name, a constraint, a rule sentence.
- **Check before export or merge:** `python3 scripts/check_sensitivity.py --area-dir <area>` flags restricted-source references and personal-looking values (email, phone, 9-digit ids, card numbers, plus `sensitivity.forbidden_patterns` in `ontology-area.yaml`). It prints where, never the value. Exit `1` blocks the export until a person fixes or clears it.
- **Check handoff files first:** `python3 scripts/check_handoff.py <map.json>` requires `source_path`, `line` and `evidence_kind` (`visibility` or `enforcement`) on every item, and rejects visibility evidence that claims to enforce access.

A model built this way is **schema-valid** and useful for design, onboarding and impact questions. It is not **promotion-ready** until real bindings and human reviews exist ([acceptance-criteria.md](acceptance-criteria.md#schema-valid-vs-promotion-ready)).

## 7. Real-Data Handoff Loop

When real schemas, exports, or documents later arrive:
1. Register the source in `sources.yaml` and update `abox.source` in `ontology.yaml`.
2. Run `scripts/workspace.py check-revision` / ingest the source via [guided-ingestion.md](guided-ingestion.md).
3. Reconcile `<area>/assumptions.md`: promote confirmed elements from `status: inferred` to `status: observed` with real `evidence` citations; flag contradicted assumptions as conflicts for human review.
