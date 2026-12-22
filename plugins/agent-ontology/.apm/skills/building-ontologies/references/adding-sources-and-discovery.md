# Onboarding Sources & Incremental Graph Construction

## Contents

- [Core rule: mine claims, never just list sources](#core-rule-mine-claims-never-just-list-sources) • [Onboarding by source type](#onboarding-by-source-type) • [Incremental construction loop](#incremental-construction-loop) • [Downstream plugin alignment](#downstream-plugin-alignment) • [Pattern & conflict discovery checklist](#pattern--conflict-discovery-checklist) • [Revising an existing source](#revising-an-existing-source) • [Anti-patterns](#anti-patterns)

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
1. Query the MCP server through its sanctioned read-only tool for the specific concept or gap (e.g., filling an empty vendor-documentation category on a Concept Page).
2. Register the retrieved document in `sources.yaml` with `kind: microsoft_learn` (or `kind: mcp` / `kind: sharepoint`), the canonical `https://...` URL as `locator` (so the HTML viewer renders a clickable link), and the retrieval date or page `ms.date` (`YYYY-MM-DD`) as `revision`.
3. Never fabricate MCP responses or citations; if a source is unreachable, leave the gap explicit and record an `unresolved_note`.

### 4. Database schema, data dictionary, or approved export
1. Start from DDL, migrations, views, or an approved export (`kind: db_column`, `revision: <migration-id>`).
2. Separate **where a value is stored** (schema) from **what it means** (procedure/owner) and **when it transitions** (application code).

### 5. Human / BAE override (Precedence #1)
1. Generate a Word template for the domain: `python3 scripts/overrides.py create-docx --out <area>/overrides-bae.docx --domain <domain>` (blank [Word](../assets/override-template.docx) and [JSON](../assets/override-template.json) templates are also in `assets/`).
   The sample row is `withdrawn`. The BAE replaces it with their own decision and name and sets the status to `active`; export rejects an active override that names an `ASN-EXAMPLE-` id or an unknown assertion.
2. After the BAE edits the Word table, extract into `overrides.json`: `python3 scripts/overrides.py extract-docx --docx <area>/overrides-bae.docx --out <area>/overrides.json --domain <domain>`.
3. Re-export the graph; active overrides automatically take #1 precedence on Concept Pages and resolve superseded conflicts.

### 6. Ad-hoc single source or portal observation
When a user spots a single new service, portal banner, or doc page (for example via Microsoft Learn MCP) and wants it added and linked without running a multi-wave repo onboarding:
1. Run `python3 scripts/ingest_claims.py context --manifest <area>/ontology-area.yaml --out-dir <scratch>` so you reuse existing canonical node IDs and CQs.
2. Save the fetched doc text (or observation note) as a `.md`/`.txt` file inside a scratch folder (`<scratch>/msl/<slug>.md`).
3. Write one extraction JSON (`<scratch>/msl/<slug>.json`) with `"path": "<slug>.md"`, `"locator": "<canonical https:// URL or observation locator>"`, `"summary"`, `"concept_summaries"`, and atomic `"claims"` with verbatim `<= 180` char excerpts linking new nodes to existing concepts.
4. Run `verify` and `merge` passing `--repo-root <scratch>/msl`, `--kind microsoft_learn` (or `mcp`), `--revision <ms.date or YYYY-MM-DD>`, and `--id-prefix MSL`:
   ```bash
   python3 scripts/ingest_claims.py verify --repo-root <scratch>/msl --extraction <scratch>/msl/<slug>.json
   python3 scripts/ingest_claims.py merge --manifest <area>/ontology-area.yaml --repo-root <scratch>/msl --extraction <scratch>/msl/<slug>.json --id-prefix MSL --classification public --kind microsoft_learn --revision <YYYY-MM-DD> --dry-run
   ```
   Re-run without `--dry-run`, then run `workflow_gate.py finalize --manifest <area>/ontology-area.yaml` (see [small batches](interactive-guide.md#small-batches)) and spot-check with `query_ontology.py`.

### 7. Pre-analyzed code map / structured analysis JSON

Use this when an independent code-analysis pipeline has already produced structured output: an object catalog, typed dependency map, business-rule or workflow inventory, access evidence, or human overrides. This skill depends only on the shape of those artifacts, never on the tool that made them. The consuming project owns any converter; keep tool-specific paths and field names out of this skill.

**Mapping contract**

| Upstream artifact | Becomes | `established_by` | `authority_role` |
|---|---|---|---|
| Catalog objects and node summaries | `resource:` / `entity:` nodes; summaries to `concept_descriptions.json`; alternate names to `aliases.json` | `parser` | `configuration` |
| Typed dependency edges with `source_path` + `source_line` | One atomic `assertions.json` edge each | `parser` | `runtime_behavior` |
| Extracted business rules and workflows | `policy:` / `capability:` nodes | `agent_proposed` | `runtime_behavior` when the rule is read from code; `policy` only when a governing document states it |
| Menu, screen or UI visibility by role | `role:` nodes and edges | `parser` | `configuration` |
| Verified runtime or database enforcement by role | `role:` nodes and edges | `parser` | `runtime_behavior` |
| Human overrides and expert decisions | `overrides.json` (precedence #1) | n/a | `human_override` |

**Rules**

- **Edges:** skip structural container membership (a container merely holding its parts) and edges the upstream marked suppressed. Keep unresolved or dynamic targets as explicit gaps in the area's tracker; never guess a target node. An edge without a path and line is a gap too, not a `parser` fact.
- **Static is not observed:** `runtime_behavior` here means what the code is written to do. Only a test or deployment observation is `verification`.
- **Rules and workflows:** never auto-validate. Leave `review` unset even if the upstream pipeline marked its own output approved.
- **Access:** being able to see a menu item is not permission to act. Never merge a visibility claim and an enforcement claim into one assertion; where only visibility is known, record enforcement as a gap.
- **Overrides:** copy only decisions that name a person and a date (`decided_by`, `decided_on`); ask about the rest. Map `target_id` to a node in this area and `supersedes_assertion_ids` to this area's assertion IDs, then run `python3 scripts/overrides.py validate --overrides <area>/overrides.json`. Re-ingestion never overwrites an existing entry; if the upstream decision changed, show both to the user.

**Procedure**

1. Register the analysis output with the revision of the code it analyzed. If that revision is older than the current code, say so in the scoping report.
2. Write extraction JSON per file and run `scripts/ingest_claims.py verify`, then `merge --dry-run`, then `merge`. Set `"established_by": "parser"` on each parser claim (the default is `agent_proposed`). `excerpt` must be verbatim from the file named in `path` (the analysis JSON); put the original `<source_path>:<source_line>` in the claim's `heading` so the code location survives.
3. `concept_summaries` in the extraction fills `concept_descriptions.json` without replacing existing text. Add alternate names as described in [managing-aliases.md](managing-aliases.md). A catalog object that no claim mentions does not become a graph node; leave it out unless a CQ needs it.

**Reconcile policy against code**

Ingest the business manuals, procedures and training into the same area (`policy` / `advisory`), using the same canonical node IDs as the code claims, then export and compare each concept a CQ depends on:

```bash
python3 ../querying-ontologies/scripts/query_ontology.py --manifest <area>/ontology-area.yaml --op compare-control --id <type:Name> --json
```

`result.layers` puts `policy`, `runtime_behavior`, `configuration` and `advisory` claims side by side (with `verification` and `other`). The command groups claims; it does not judge them. `result.conflicts` lists only disagreements already recorded, so when the layers disagree, add a `contradicts` assertion that points at the other assertion (`assertion:<ID>`), re-export, and re-run. An empty layer is a finding too: a rule no code enforces, or behaviour no document describes. Take each drift to a human; do not pick the winner.

### 8. Business-area inputs without a codebase

A business area with no custom software is ingested the same way as any other. What differs is how much authority each input carries:

| Input (`--kind`) | Revision | Allowed `authority_role` | Rule |
|---|---|---|---|
| Confluence / wiki page (`wiki`) | Page version or last-modified date | `policy` only if the owner confirms the space is authoritative; otherwise `advisory` | Record who confirmed the space. A draft, meeting note or personal page is always `advisory`. |
| Jira summary or issue pattern (`ticket`) | Export or query date | `verification` for an observed failure or workaround; otherwise `advisory` | **Never `policy`.** A workaround shows what people do, not what the rule allows. |
| Spreadsheet / register (`spreadsheet`) | File date or SHA-256 prefix | `configuration` | Take column definitions, allowed values/dropdowns and formula rules into the TBox and claims. Data rows stay in the ABox: point `abox.source` at the file. |
| Service design output (`service_design`) | Version or date | `advisory` | Target or intended state. Never current-state `policy` or `runtime_behavior`. |
| Previous or process analysis (`analysis`) | Document date or version | `advisory` | Secondary source. TBox elements resting on it are `status: reported`, never `observed`, until you re-check the primary authority and cite that instead. |

- Where one of these disagrees with a verified `policy` or `runtime_behavior` claim, keep both and record `relationship: contradicts`. Never overwrite the verified claim.
- `status` belongs to `ontology.yaml` elements. Claims in `assertions.json` have no `status`; `--kind analysis` on their source is what marks them secondary.
- Steps people carry out by hand become actions with `tool: manual`; see [semantic-vs-kinetic.md](semantic-vs-kinetic.md#kinetic-layer).
- Ticket exports and registers often hold personal information. Agree the `export_classification` with the user first, and never quote a data row or a person's details in an excerpt.

## Incremental construction loop

Follow these steps every time a new source is onboarded into an existing knowledge area. The end-to-end process map is in [ontology-workflow.mmd](ontology-workflow.mmd).

0. **Scoping gate (one repo/source at a time):** before mining, record the branch, commit SHA, folder tree and file counts, propose the in-scope folders, and confirm scope and emphasis with the user. Never batch several repos without approval. If an `onboarding-tracker.md` exists in the area, update the repo's status.
1. **Locate the area** without re-asking for output paths:
   ```bash
   python3 scripts/workspace.py locate --repo <repo-root> --name "<area-name>"
   ```
2. **Inspect the new source deeply** (read every in-scope file in full; for large doc sets of 30-50 files, fan out parallel read-only research subagents that return exact path, heading and verbatim excerpts of at most 180 characters; verify each excerpt you cite with `grep -F` against the file at the recorded revision; note exact `revision`, `locator`, and `export_classification`). Excerpts in `evidence_refs` must be verbatim quotes, never paraphrases.
3. **Append to `sources.yaml`** with unique IDs (`^[A-Za-z][A-Za-z0-9_-]*$`). Never delete unrelated existing sources. Give every source a `summary:` (60-1200 characters, a dense digest of the whole file: what it defines, its key rules or components, what it depends on). The summary is a map so later readers need not reopen the file; it never replaces `evidence_refs`, which still need verbatim excerpts. For many files use [subagent-extraction-prompt.md](subagent-extraction-prompt.md) (one file per subagent) and merge with `scripts/ingest_claims.py`, which writes the summary and claims together and rejects non-verbatim quotes.
4. **Append atomic claims to `assertions.json`** — one fact per assertion, one concrete node per concept (never umbrella nodes that bundle several services), each with `cq_ids`, `subject`, `relationship`, `object`/`value`, `evidence_refs: [{source_id, revision, excerpt}]`, `established_by`, and `authority_role`.
5. **Update `ontology.yaml` only if needed** to add new canonical TBox entities, attributes, guards, or actions serving a competency question.
6. **Classify, validate, audit and regenerate outputs at the recorded manifest paths:**
   ```bash
   python3 scripts/workflow_gate.py finalize --manifest <area>/ontology-area.yaml --json
   ```
7. **Report delta:** newly added concepts/edges, newly closed evidence-category gaps, newly surfaced contradictions, and remaining unresolved gaps.
8. **Downstream plugin alignment:** check whether the consuming repo's plugins, skills and references need updating because of what was learned (see below).

## Downstream plugin alignment

The ontology is only useful if the skills that guide people agree with it. After every onboarding or correction, review the plugins in the repo that owns the knowledge area (the repo holding `ontology-area.yaml`, for example its `plugins/<name>/` skills and references):

1. **Find the candidates.** List the plugin skills and references that cover the topics the new claims touch (grep the plugin for the new node names, service names and rule keywords).
2. **Compare.** For each candidate, read it against the new `policy` and `runtime_behavior` assertions and the contradiction list from the delta. Classify each finding as: *gap* (a new platform rule or limit the plugin never mentions), *inconsistency* (the plugin says something an assertion contradicts or supersedes), or *stale* (a revision, date, SKU or name that has changed).
3. **Edit conservatively.** Fix only what an assertion with a verbatim excerpt supports. Where evidence conflicts (for example the platform says Prevention but a deployed repo uses Detection), state both and mark the point unverified; do not pick a winner. Mark your own inferences as inferences.
4. **Use a separate branch.** Make plugin edits on their own feature branch or worktree in the consuming repo, apart from the ontology data branch, so each can be reviewed alone.
5. **Check and report.** Run the plugin's own tests and `audit_skill.py`. Compare any audit failure against the unedited copy so you do not take blame for, or hide, an existing failure. Add the list of edited files, with the assertion IDs behind each, to the delta report; if nothing needed changing, say so.

## Source summaries

`sources.yaml` entries accept an optional `summary` string. It is shown on the source node and beside each supporting citation in the viewer, and returned as `source_summary` by `query_ontology.py`. Rules:

- Written from the file itself, after reading all of it; never from the filename.
- Names the concrete rules, services, limits and hand-offs, keeps platform rule / vendor behaviour / recommendation distinct, and carries no filler.
- Regenerate it when the source `revision` changes; a stale summary is worse than none. Backfill earlier sources with the summary-only prompt and `ingest_claims.py set-summary`.

## Pattern & conflict discovery checklist

- **Shared constraints across repos** (same policy enforced by Terraform module, skill rule, and CI workflow).
- **Version or config drift** (workload pins an older module/action tag than the reference repo).
- **Capability vs. adoption gaps** (module supports a feature, vision calls for it, workload doesn't configure it yet—or lacks live deployment proof).
- **Source-category gaps** (e.g., Concept Page shows **Our Skills** evidence but zero vendor or platform-guidance citations).

## Revising an existing source

To find which sources changed, start with [refreshing-knowledge.md](refreshing-knowledge.md). For each changed source:

1. Update `revision` in `sources.yaml`.
2. Run `python3 scripts/workspace.py check-revision --manifest <path> --source-id <id> --new-revision <rev>`.
3. Preserve prior `evidence_refs` (old revision) and prior `review` records; `export_ontology_graph.py` automatically marks affected assertions `needs_re_review: true`.
4. When a revised source or newly onboarded document exposes a contradiction or stale claim in owned docs/guardrails, switch to [correcting-knowledge.md](correcting-knowledge.md) to verify primary authority, reconcile authorized sources, preserve supersession history, and re-verify via Q&A.

## Anti-patterns

- **Repo-name link dumps:** lumping multiple repos into one generic assertion instead of extracting concrete claims from each file.
- **Conflating layers:** treating a reusable module's variable as proof that a workload configured or deployed it.
- **Overwriting conflicts or BAE overrides:** never overwrite `overrides.json` during automated re-mining, and never hide contradictions—record `relationship: contradicts` until a human/BAE resolves it.
