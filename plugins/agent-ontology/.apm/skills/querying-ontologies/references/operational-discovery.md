# Explain a service before replacing it

![Sources lead to independent claims, path comparison and owner review](discovery.svg)

[Editable diagram](discovery.mmd) · [Run the pilot](closure-pilot.md) · [Discovery template](../../building-ontologies/assets/discovery-template.yaml) · [Completed annotations](../assets/examples/closure/discovery.yaml)

## Start with a decision

Use the [existing interview and resume flow](../../building-ontologies/references/guided-ingestion.md) and [area manifest](../../building-ontologies/references/knowledge-areas.md). Ask which service, decision, task or change matters first. Confirm jurisdiction, date, release, actors, systems, exclusions and the next question. Reuse prior answers. Documents alone can describe obligations and instructions. Code alone can identify possible behavior. In a mixed review, model each source independently before comparing them. Leave missing steps unknown.

The optional discovery.yaml sits alongside the four canonical files. Only the new command reads it. Run the normal sensitivity, ingestion, human review and finalize steps. Never give the viewer new field requirements. Keep discovery reports separate from the HTML publishing folder. No database, embedding service, cloud model or live connection is involved.

## Inventory and verify

Accept only sanitized, approved local snapshots. Never execute macros, source instructions, SQL or binaries. Reject dumps, INSERT rows, secrets, samples of case data and identifying screenshots before intake. The text check catches only some unsafe markers. Inspect every source, including diagrams, for privacy. Use the strictest classification of the annotations and inputs. The command withholds the entire report above the selected ceiling or when the sidecar understates source sensitivity. Default clearance is public. Run existing graph classification checks separately.

| Input | Locator after the relative filename and # | Review required |
|---|---|---|
| PDF legislation, policies, manuals | page=1/section=4 or page=1 | Poppler pdftotext is optional. Record printed page, file page, authority, edition, dates, clauses, exceptions, footnotes and table references. Inspect column order and graphics against the page. |
| Word DOCX | paragraph=3 or table=2/row=2/cell=2 | Standard library reads top-level body paragraphs and table cells. Record heading and figure manually. Revisions, drawings and embedded objects can leave partial coverage. |
| Procedures, training, interviews, knowledge bases | L1 or L3-L7 in sanitized text or Markdown | Preserve original heading, slide or speaker role. Distinguish an instruction from an assertion of universal behavior. |
| Inventories, contracts, jobs and file layouts | Line range in JSON, YAML, XML, CSV or text | Identify producer, consumer, direction, fields, purpose, owner, trigger, transformation, error handling, retries and upstream validation. |
| Forms, shared code, Java, configuration, SQL and database models | Line range in UTF-8 structural export | Record commit, symbol, schema, model version, call sites, disabled controls, views, defaults, grants, triggers and side effects. No execution or compilation. |

Use one inventory ID per addressable passage. Record the original revision, locator, title and export classification in sources.yaml. Retain a short exact excerpt in assertion evidence_refs. Compute the original SHA-256 locally with `shasum -a 256 FILE` and pin it under hashes after reviewing the passage. The report records original and whitespace-normalized passage hashes, method and quality. Located means the cited block was found. It does not certify complete conversion. Verify printed and electronic page numbers manually.

For scans, encrypted files, old .doc files, binary forms, slide decks and ambiguous figures, obtain an approved local conversion or OCR and retain the original and derivative hashes, converter version, original address and uncertainties in the private inventory. Cite the derivative separately. Missing tools, blank pages and unsupported formats create gaps. Never send records to a converter service.

## Agent review and deterministic checks

1. Ask the agent to extract each statement with exact supporting words, exceptions and a potential counterexample. Use the existing predicates, IDs and evidence revisions. Separate normative authority, procedural instruction, reported belief, implemented logic and independent observation. A test plan is not a runtime observation. Only annotate observed with independent true, a matching release, verification authority and direct test or analysis evidence.
2. Use a stable rule ID for one narrowly defined scenario. Match scope, actor, trigger, preconditions, dates and exceptions before assigning the same rule. Record confidence as EXTRACTED, INFERRED or AMBIGUOUS and explain why. Link annotations by assertion ID. The validator checks citations and structure. Human review determines what words and code mean.
3. Follow every entry through calls, configuration and database constraints. Record alternate branches, approvals, state, deadlines, workarounds, handoffs, failures, rework and terminal results. Give each branch its own path. Use separate step IDs for repeated visits. Mark unknown order explicitly. Record dynamic dispatch or missing callees under unresolved. Distinguish external reachability in boundary from a missing internal dependency. A disabled button does not establish database enforcement.
4. For a write path use entry, optional call steps, write and constraint. Link next to the following assertion ID and finally the terminal. Map each condition to blocks, passes, unknown or outside. Use passes only for an evidenced continuation under that condition. Add rejects for terminating checks. Never infer passage from silence. For procedures without a modeled write chain, keep the individual claims and leave paths empty. Model policy obligations with requires. Record contrary permission as passes and escalate disagreement.
5. Run [the command](closure-pilot.md). Existing retrieval runs first. Review source coverage, missing citations, discrepancies and layer-specific claims. The tool rechecks dates, hashes, revision links, endpoints and unknowns. Multiple repetitions never establish authority. It does not perform whole-program analysis or infer semantic equivalence. Agent interpretations remain subject to challenge.
6. Answer with a conditional conclusion, path and source IDs, supporting passages, confidence rationale, missing dependencies and the next discriminating question. Use --trace with a policy or code source ID to find related items for review. It joins shared conditions rather than proving an edit is necessary.

## Revisions and disposition

Keep separate immutable input and report directories per release. Follow [refresh guidance](../../building-ontologies/references/refreshing-knowledge.md), retain dissent and supersedes links, and re-review affected paths. Use --previous OLD/report.json with the same area, decision, jurisdiction and classification for comparable status changes. Review newly added or removed paths separately. A changed source invalidates the affected annotation until its citation and hash are rechecked.

Every candidate stays pending with a null requirement ID. Separate characterization tests from proposed targets. Ask the authorized owner to preserve, correct, retire, redesign or investigate in a [separate disposition record](../assets/disposition-template.md). Retain the approval reference and link the resulting requirement and acceptance tests only after formal authorization.

## Cross-skill handoffs

Querying stays read-only: it identifies gaps, conflicts and proposed changes. Route authoritative writes, ingestion, annotations, corrections, overrides, validation and refreshes to `building-ontologies`, and authorized output generation to `publishing-ontologies`. Carry the manifest path, revision, relevant concept/assertion IDs, evidence locators and classification ceiling with every handoff. Shared scripts live under `../building-ontologies/scripts/`; do not load `building-ontologies/SKILL.md` solely to execute them.
