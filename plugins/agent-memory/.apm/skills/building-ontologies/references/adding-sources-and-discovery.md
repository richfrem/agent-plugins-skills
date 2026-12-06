# Onboarding Sources & Incremental Graph Construction

## Contents

- [Core rule: mine claims, never just list sources](#core-rule-mine-claims-never-just-list-sources) • [Onboarding by source type](#onboarding-by-source-type) • [Incremental construction loop](#incremental-construction-loop) • [Pattern & conflict discovery checklist](#pattern--conflict-discovery-checklist) • [Revising an existing source](#revising-an-existing-source) • [Anti-patterns](#anti-patterns)

## Core rule: mine claims, never just list sources

Adding a repository, PDF, or MCP endpoint to `sources.yaml` is only inventory. A knowledge graph becomes useful only when the agent **mines each source deeply** to extract atomic, evidence-backed claims:

- **Concepts & resources:** concrete entities, Azure/cloud resource types, policies/constraints, capabilities, and initiatives.
- **Direct relationships:** connect concepts directly (`policy:X —constrains→ resource:Y`, `capability:A —requires→ resource:Y`, `initiative:Z —adopts→ capability:A`) rather than stopping at a flat list of files.
- **Claim layer separation:** distinguish **platform guidance** (`policy`), **reusable module capability** (`configuration`), **workload configuration** (`configuration`), **runtime behavior** (`runtime_behavior`), **observed deployment/test result** (`verification`), and **human/BAE override** (`human_override` — precedence #1).

## Onboarding by source type

### 1. Git repository (local path or `repos-manifest.json`)
1. Record the repo's exact short commit SHA (`git -C <repo> rev-parse --short HEAD`) as `revision`.
2. Inventory high-signal folders before reading: `architecture/`, `adrs/`, `.apm/skills/*/SKILL.md`, `.apm/skills/*/references/`, `rules/`, `infrastructure/` (`*.tf`), `.github/workflows/`, `architecture-registry.json`, `contracts/`.
3. Register one `sources.yaml` entry per authoritative artifact or subsystem (e.g., `kind: manifest`, `kind: skill`, `kind: code_symbol`, `kind: procedure`, `kind: doc`) with exact `locator` (`<repo>/<path>#Lstart-Lend` or `<repo>/<path>::<symbol>`).
4. Extract atomic `assertions.json` records for each concrete resource, policy constraint, capability, ADR gate, or drift found.

### 2. PDF, Word document, manual, or slide deck
1. Record the document version/date or SHA-256 prefix as `revision`, `kind: pdf` (or `manual`/`training`), and `export_classification`.
2. Extract readable text offline (using `converting-sharepoint-documents`, `pdftotext`, or Python) — never guess contents from filenames.
3. Cite exact page/section/slide locators (`docs/policy.pdf#page=14` or `deck.pptx#slide-8`) in `locator` and short verbatim quotes in `evidence_refs[*].excerpt`.
4. If an older PDF/deck disagrees with live code or policy, record both claims and link them with `relationship: contradicts`.

### 3. MCP knowledge source (e.g., Microsoft Learn MCP, SharePoint MCP, internal API MCP)
1. Query the MCP server through its sanctioned read-only tool for the specific concept or gap (e.g., filling an empty **Microsoft Learn** bucket on a Concept Page).
2. Register the retrieved document in `sources.yaml` with `kind: microsoft_learn` (or `kind: mcp` / `kind: sharepoint`), the canonical `https://...` URL as `locator` (so the HTML viewer renders a clickable link), and the retrieval date or page `ms.date` (`YYYY-MM-DD`) as `revision`.
3. Never fabricate MCP responses or citations; if a source is unreachable, leave the gap explicit and record an `unresolved_note`.

### 4. Database schema, data dictionary, or approved export
1. Start from DDL, migrations, views, or an approved export (`kind: db_column`, `revision: <migration-id>`).
2. Separate **where a value is stored** (schema) from **what it means** (procedure/owner) and **when it transitions** (application code).

### 5. Human / BAE override (Precedence #1)
1. Generate a Word template for the domain: `python3 scripts/overrides.py create-docx --out <area>/overrides-bae.docx --domain <domain>`.
2. After the BAE edits the Word table, extract into `overrides.json`: `python3 scripts/overrides.py extract-docx --docx <area>/overrides-bae.docx --out <area>/overrides.json --domain <domain>`.
3. Re-export the graph; active overrides automatically take #1 precedence on Concept Pages and resolve superseded conflicts.

## Incremental construction loop

Follow these steps every time a new source is onboarded into an existing knowledge area. The end-to-end process map is in [ontology-workflow.mmd](ontology-workflow.mmd).

0. **Scoping gate (one repo/source at a time):** before mining, record the branch, commit SHA, folder tree and file counts, propose the in-scope folders, and confirm scope and emphasis with the user. Never batch several repos without approval. If an `onboarding-tracker.md` exists in the area, update the repo's status.
1. **Locate the area** without re-asking for output paths:
   ```bash
   python3 scripts/workspace.py locate --repo <repo-root> --name "<area-name>"
   ```
2. **Inspect the new source deeply** (read every in-scope file in full; for large doc sets of 30-50 files, fan out parallel read-only research subagents that return exact path, heading and verbatim excerpts of at most 180 characters; verify each excerpt you cite with `grep -F` against the file at the recorded revision; note exact `revision`, `locator`, and `export_classification`). Excerpts in `evidence_refs` must be verbatim quotes, never paraphrases.
3. **Append to `sources.yaml`** with unique IDs (`^[A-Za-z][A-Za-z0-9_-]*$`). Never delete unrelated existing sources.
4. **Append atomic claims to `assertions.json`** — one fact per assertion, one concrete node per concept (never umbrella nodes that bundle several services), each with `cq_ids`, `subject`, `relationship`, `object`/`value`, `evidence_refs: [{source_id, revision, excerpt}]`, `established_by`, and `authority_role`.
5. **Update `ontology.yaml` only if needed** to add new canonical TBox entities, attributes, guards, or actions serving a competency question.
6. **Validate and regenerate outputs at the recorded manifest paths:**
   ```bash
   python3 scripts/validate_ontology.py <area>/ontology.yaml
   python3 scripts/export_ontology_graph.py --manifest <area>/ontology-area.yaml
   ```
7. **Report delta:** newly added concepts/edges, newly closed evidence-category gaps, newly surfaced contradictions, and remaining unresolved gaps.

## Pattern & conflict discovery checklist

- **Shared constraints across repos** (same policy enforced by Terraform module, skill rule, and CI workflow).
- **Version or config drift** (workload pins an older module/action tag than the reference repo).
- **Capability vs. adoption gaps** (module supports a feature, vision calls for it, workload doesn't configure it yet—or lacks live deployment proof).
- **Source-category gaps** (e.g., Concept Page shows **Our Skills** evidence but zero **Microsoft Learn** or **BC Gov Guidance** citations).

## Revising an existing source

1. Update `revision` in `sources.yaml`.
2. Run `python3 scripts/workspace.py check-revision --manifest <path> --source-id <id> --new-revision <rev>`.
3. Preserve prior `evidence_refs` (old revision) and prior `review` records; `export_ontology_graph.py` automatically marks affected assertions `needs_re_review: true`.
4. When a revised source or newly onboarded document exposes a contradiction or stale claim in owned docs/guardrails, switch to [correcting-knowledge.md](correcting-knowledge.md) to verify primary authority, reconcile authorized sources, preserve supersession history, and re-verify via Q&A.

## Anti-patterns

- **Repo-name link dumps:** lumping multiple repos into one generic assertion instead of extracting concrete claims from each file.
- **Conflating layers:** treating a reusable module's variable as proof that a workload configured or deployed it.
- **Overwriting conflicts or BAE overrides:** never overwrite `overrides.json` during automated re-mining, and never hide contradictions—record `relationship: contradicts` until a human/BAE resolves it.
