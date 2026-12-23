# Guided Ingestion: From Nothing to a Source in the Ontology

For a process, disputed rule or replacement decision, follow operational discovery (`querying-ontologies` → references/operational-discovery.md) alongside these stages. Start with documents, code or both. Resume the same area and preserve the current review gates.

End-to-end guided runbook for requests like "ingest this repo / PDF / MCP source / schema into the ontology at <place>" or "start an ontology for X". It works whether or not a knowledge area exists yet, and it walks the user through each stage. Everything needed is here and in the linked references; the user should not have to paste a long prompt. Detail for each step lives in [adding-sources-and-discovery.md](adding-sources-and-discovery.md) and [subagent-extraction-prompt.md](subagent-extraction-prompt.md). The master flowchart is [ontology-workflow.mmd](ontology-workflow.mmd); each source type has its own below. If the user is unsure where to start, use [interactive-guide.md](interactive-guide.md).

## Contents

- [Where are we?](#where-are-we) • [Guiding the user](#guiding-the-user) • [Source types](#source-types) • [Inputs to resolve](#inputs-to-resolve) • [Runbook](#runbook) • [Rules that apply every time](#rules-that-apply-every-time) • [Infrastructure-as-code and code repos](#infrastructure-as-code-and-code-repos) • [Finish](#finish)

## Where are we?

Start every session by finding out, with tools, which stage applies; then tell the user in two or three lines where things stand and what comes next.

| Finding | Stage | Next |
|---|---|---|
| No area at the named place, or the user has no place yet | **A. Create the area** | Run the interview below, then `scripts/workspace.py init` |
| Area exists but `ontology.yaml` has no competency questions or has placeholders | **B. Define the questions** | Collect 5-10 CQs; draft the TBox from them only; validate |
| Area and CQs exist, no sources yet | **C. First source** | Inventory sources, choose the first one, then step 1 of the runbook |
| Area with sources; user names a new repo | **D. Add a repo** | Runbook from step 1 |
| Area with sources; repo already ingested at an older revision | **E. Refresh** | Follow [refreshing-knowledge.md](refreshing-knowledge.md) |
| User asks a question or reports a wrong answer | **F. Q&A or correction** | `../../querying-ontologies/references/answering-knowledge-questions.md` or `correcting-knowledge.md` |

Detect with `scripts/workspace.py locate --repo <repo> --name "<area>"` and `status --manifest <path>`. Do not re-ask for paths the manifest already records.

## Guiding the user

Work in short stages and stop at each gate. Interaction rules (from `authoring-skills` `hitl-interaction-design.md`):

- **Explain before you ask, in everyday words.** Say what the step is, what it will change and why it matters, then ask. Do not use a term (claim, source, merge, index, sub-agent) without saying what it means the first time. Say how many questions there are and which one this is.
- **One question at a time**, broad to narrow; tie at most two together when one answer depends on the other. Give an example with each open question.
- **Recommend a default and say why**, so the user can reply "go with that". Use a numbered menu (3-7 options, recommended one marked, last option "Other (describe)") when the choices are discrete, and a small table when options differ on several dimensions (scope, cost, risk).
- **Recap before you act.** Before anything that writes files, creates branches, or spends tokens (creating the area, starting a pilot, fanning out workers), list what you understood and what you will do (paths, scope, worker count and model tier, classification) and ask "does this look right? (yes / adjust)".
- **Show progress between phases:** one line per phase done, what is next, and how many questions remain.
- Never move on after silence, and never invent an answer; record `unknown` and ask.
- **Ask in plain chat, one question per message.** Do not use a multi-question dialog or pop-up: typed answers can be lost and the user then has to repeat a long answer (this happened). If a dialog returns no answer, say so plainly and ask again in chat. Read the user's whole answer, including any typed text, before replying. While the user is mid-explanation or frustrated, reply in one line or not at all; never re-ask what they have already told you.

**This is an interactive interview, and the request can pre-answer it.** Read the user's request and any handoff file they name first. Treat every answer they already gave (area path, classification, reviewer, scope decisions, "go ahead after scoping", batching choice) as settled: restate the ones you will rely on in one line so they can correct you, and ask only the questions still open. A user who supplies every answer gets no interview, but you still stop at the scoping report unless they have explicitly approved a named scope. If an answer in the request conflicts with what you find on disk, ask instead of choosing.

**Stage A: create the area.** Ask these one at a time, in this order, each with a recommended default (skip any already answered):
1. What decisions or questions should this knowledge help answer, and who asks them? (This seeds the competency questions.)
2. Where should the area live: inside which repo and folder, and should that folder be Git-ignored? Recommend a repo-relative folder in the repo that will consume the knowledge (for example `ontology/`), outputs included.
3. What sources exist (repos, documents, MCP knowledge, databases, our own skills), which are the most authoritative, and which are unreadable for now?
4. What export classification applies by default, and are there restricted sources?
5. Who reviews and approves assertions? (A human always sets the `review` outcome; you never do.)
Then run `workspace.py init`, record the answers in the `design` block, and show the user the created paths and the diagram ([area-design.md](area-design.md)). Agree the diagram before reading any source.

**Stage B: define the questions.** Propose 5-10 competency questions from the answers, mark which are general and which are specific to one workload, and ask the user to confirm, change or drop each. Draft `ontology.yaml` from the template using only confirmed questions, run `validate_ontology.py`, and show the user the result. Missing structure is reported, not invented: ask or record `unknown`.

**Stage C: choose the first source.** Present the source inventory ranked by authority and by how many competency questions it can answer, and recommend one to start with. Create an onboarding tracker in the area listing every source, status `NOT_STARTED`, so progress survives across sessions.

**Stage D/E: each repo.** Follow the runbook below. The scoping report is the user's main decision point; present it as a table (folders, file counts, in or out) with your recommendation and the two or three questions that change the outcome.

**After each stage** tell the user: what changed (paths), what was verified and what was not, the open questions, and what you propose next. Keep the tracker current so a new session can resume from it without chat history.

**Updating an existing area.** Start with this, then ask these one at a time, in order, skipping only what the user has already answered. Read-only checks come first, so each question carries real numbers. Open with an overview:

> **Where we are:** [what is done].
> **Next step:** [add missing information to the ontology, load files into the search index, or both], and what each will change.
> **After that:** [the remaining steps].

> An **ontology** is a list of facts about your project, each with the exact sentence it came from. The **search index** helps find passages in your files; it adds no facts. **Saved answers** are written replies to common questions, built from those facts.

1. **What to do.** "Do you want to (A) bring the ontology up to date, or (B) start a new one?"
2. **What to read.** "[N] files have never been read and [M] have changed. Reading them adds facts. Which should I read? (A) all, (B) only some folders, (C) none."
3. **Code.** "Some of those files are program code. Should I read (A) only the parts about [the platform in scope], (B) all of it, or (C) none?"
4. **Privacy.** "New facts will be marked [label], with no names, IDs, keys or passwords. Is that right?"
5. **Where the changes go.** "Git keeps changes on a branch. Should I use [current branch] or make a new one?"
6. **Helpers.** "Reading many files takes a while. May I use small, cheap helper agents, one per file or code folder, with a separate one checking their facts? I would try three files first and show you the results and cost. (A) yes, 10 at a time, (B) yes, 5 at a time, (C) no, I read them myself, which is slower."
7. **Saved answers.** Ask after the reading: "[N] saved answers are older than the facts. Checking them costs extra. Check (A) all, (B) some, or (C) none for now?"

Then repeat the whole plan in a few plain lines and wait for a yes.

**Do not assess a file twice.** `sources.yaml` records each file read: its `revision`, `content_sha256`, `read_on`, `read_by` (put it in the extraction) and `checked_on` (`merge --checked`, after a claim review). A file with no claims is still merged, so it counts as read. Before giving files to workers, leave out those `compare-sources` lists as unchanged and those with a verified draft in the wave folder. A tracker summarizes batches; it does not repeat this per-file record.

## Source types

The stages and gates are the same for every source type; the unit of work, evidence and revision differ. `ingest_claims.py` needs a folder of text files; convert first where needed.

| Source | Prepare | Unit of work | Revision | `merge` flags |
|---|---|---|---|---|
| Git repo (docs) | None; read in place | One file | Git short SHA (automatic) | defaults |
| Git repo (IaC, workflows, code) | None | One stack, module or workflow folder | Git short SHA | defaults; see the IaC section |
| PDF, Word, slide deck | Convert to text or Markdown into a scratch folder (for example with the `converting-pdf-for-agents` skill) and keep page or heading markers | One document, or one chapter for long ones | Document version or date, or SHA-256 prefix | `--revision <v> --kind pdf|manual|training`; set `"locator"` in the extraction to the original file name |
| MCP knowledge source (Microsoft Learn and similar) | Fetch each page to a text file with its URL | One page | Retrieval date | `--revision <date> --kind microsoft_learn|mcp`; `"locator"` is the URL |
| Database schema or data dictionary | Export DDL, dictionary or views to text; no live connection before the user agrees | One schema or table group | Export date | `--revision <date> --kind db_column`; follow `knowledge-areas.md` |
| Pre-analyzed code map / structured analysis JSON (object catalog, typed dependency map, rule and workflow inventory, access evidence, human overrides) | None if it is text JSON; map it with the [generic contract](adding-sources-and-discovery.md#7-pre-analyzed-code-map--structured-analysis-json), do not re-analyze the code | One output file, or one object group for large files | Revision of the analyzed code, or the analysis run date | `--revision <v> --kind manifest` (`code_symbol` for per-object files); set `established_by` per claim |
| Confluence or other wiki pages | Export each page to text or Markdown with its URL and version | One page | Page version or last-modified date | `--revision <v> --kind wiki`; `"locator"` is the page URL |
| Jira or other ticket summaries and issue patterns | Export the query result or pattern summary to text; remove personal details | One pattern or issue group, not one ticket | Export or query date | `--revision <date> --kind ticket`; `"locator"` is the query or ticket key |
| Spreadsheet or register | Write column names, allowed values/dropdowns and formulas to text (a CSV export drops formulas and dropdowns); leave data rows out | One sheet | File date or SHA-256 prefix | `--revision <v> --kind spreadsheet`; `"locator"` is the file and sheet name |
| Service design output (journey map, blueprint, target-state UX deck) | Convert to text; keep board, slide or stage labels | One artifact | Version or date | `--revision <v> --kind service_design` |
| Previous analysis or process analysis | Convert to text | One document, or one chapter for long ones | Document date or version | `--revision <v> --kind analysis` |
| BAE or SME Word override | Not agent extraction | n/a | n/a | Use `scripts/overrides.py` (human decisions only); never `agent_proposed` |

For the five business inputs above, which `authority_role` each may carry is set out in [Business-area inputs](adding-sources-and-discovery.md#8-business-area-inputs-without-a-codebase).

Each group of sources has a focused flowchart and a gated wave mode (see [Gated waves](interactive-guide.md#gated-waves)):

| Wave mode | Flowchart | Use for |
|---|---|---|
| `schema-first` | [schema-first-cold-start.mmd](workflows/schema-first-cold-start.mmd) | Nothing yet |
| `docs` | [docs-manuals-wiki.mmd](workflows/docs-manuals-wiki.mmd) | Manuals, PDFs, wiki pages, document repos |
| `code` | [code-and-codemap.mmd](workflows/code-and-codemap.mmd) | Code and IaC repos, pre-analyzed code maps |
| `spreadsheet` | [spreadsheets-and-schemas.mmd](workflows/spreadsheets-and-schemas.mmd) | Registers, database schemas, data dictionaries |
| `secondary` | [secondary-and-design-inputs.mmd](workflows/secondary-and-design-inputs.mmd) | Tickets, service design, prior analysis |

The excerpt must be a verbatim quote of the converted text. Say so in the scoping report, because PDF-to-text conversion can change spacing and hyphenation; the gate normalises whitespace only.

## Inputs to resolve

Resolve these yourself where you can, and ask only for what is missing:

| Input | How |
|---|---|
| Knowledge area | Path or name from the user; `scripts/workspace.py locate --repo <consuming repo> --name "<area>"` finds the manifest |
| Source | Repo clone path, document, URL or export; for a repo, record `branch`, `rev-parse --short HEAD` and a clean status (fast-forward pull only if the user agrees); for anything else, record version or date and how it was converted |
| Existing coverage | Search the area's `sources.yaml` for the repo name; an earlier shallow seed is replaced or extended, never left as a competing source |
| Context lists | `scripts/ingest_claims.py context --manifest <manifest> --out-dir <scratch>` |
| Id prefix | Short unique prefix per repo (`--id-prefix`); never reuse another repo's |
| Export classification | `public`, `internal` or `restricted`; take it from the area's existing sources for the same org, confirm with the user |
| Source category | Vendor docs, platform guidance, our skills, other repos, or deployment evidence; set the area's own with `viewer.source_categories` (report-viewer.md (`publishing-ontologies` → references/report-viewer.md#area-settings)) and confirm with a query that the source is classified as intended |

## Runbook

For a batch of up to 5 files, check the [small-batch path](interactive-guide.md#small-batches) first. Otherwise start a wave with `scripts/workflow_gate.py init` and record each step as you finish it. The gate refuses steps out of order and lets a later session resume. Wave step ids are in brackets below; they are those of the `docs` mode, and `wave-checklist.md` lists the exact steps for the mode you chose.

1. **Scope first, then stop** (`convert`, `scope`). For a repo, `scripts/discover_repo.py --repo-root <repo>` gives the branch, counts and high-signal files. Report branch, commit, tree and file counts; propose in-scope folders, skip list, emphasis and classification; update the area's onboarding tracker to `SCOPED`. Wait for the user's go-ahead. One repo at a time.
2. **Branches.** New feature branches from a freshly pulled `main`: one for the area data, one for any skill change, one for any consuming-plugin edits. Never commit to `main`.
3. **Pilot** (`pilot`). Run the extraction prompt on three representative files, verify, and fix the prompt (and its failure log) before fanning out.
4. **Fan out** (`fan_out`). One cheap subagent per file (or per unit for code, see below), in parallel batches, each writing JSON to a scratch folder and self-running `verify`. Re-run `context` after each merge batch.
5. **Gate and merge** (`verify`, `twins`, `merge`). Run `verify`, then an independent [claim review](claim-review-prompt.md) of the pilot files, files with `policy` claims and a sample of the rest (fix what you agree with and run `verify` again), then `twins` (after a `rename`, run `verify` again), then `merge --dry-run` and read `new_nodes` for near-duplicates of existing IDs (rename in the JSON), then `merge --require-wave`.
6. **Classify, validate, audit, export, spot-check** (`kinds_titles`, `validate`, `audit_graph`, `audit_relationships`, `export`). Run `workflow_gate.py finalize --manifest <area>/ontology-area.yaml --json`: it runs all five steps, stops at the first failure and records their receipts. Read the two saved audit reports, not just the counts; if you correct a claim, record `merge` again and re-run `finalize`. Then run `query_ontology.py` on the repo's main topics: source categories, gaps, summaries in citations. Record conflicts with `contradicts`; never delete the earlier assertion.
7. **Update the tracker** row with revision, counts, conflicts and skill improvements. Tell the user to reload the area's `report/index.html`. For a repository source, save its file baseline (`workspace.py check-freshness ... --update-state`) and add it to the area's refresh runbook; see [refreshing-knowledge.md](refreshing-knowledge.md).
   If the area has a `vector_manifest.json`, check that it covers the new sources and sync that index with `managing-vector-db`. If it has none, offer full-text search of the sources once, and build it only if the user says yes (`querying-ontologies` → references/embeddings.md#search-the-source-files-too).
8. **Downstream plugin alignment** (see the section in the playbook): review the consuming repo's plugins and edit only what a verbatim-backed assertion supports.
9. **Improve the skill** when a worker or script failed in a repeatable way: fix, add a test, add a row to the source repository's `evolution-log.md`, update the prompt's failure log.

## Rules that apply every time

- Commit, push, open PRs and merge only when the user asks. When asked, write plain commit and PR descriptions without any AI or tool signature unless the user's instructions say otherwise.
- Follow the repo's own rules before git steps (its `AGENTS.md` and any git rules it links to): no stash, no `--no-verify`, never commit machine-local install state, run the pre-push audits.
- Never write `review.outcome`, overrides or human approvals; new assertions stay unreviewed.
- Keep layers apart: vendor behaviour, platform policy, reusable modules, our skills, workload configuration, observed deployment. `policy` only when the source says the platform requires or denies it.
- Do not edit competency questions without asking; propose changes instead.
- Excerpts are verbatim (the script enforces it), claims atomic, one node per real product, locators repo-relative.

## Infrastructure-as-code and code repos

For Terraform, workflow and config files, `scripts/ingest_claims.py pre-extract --repo-root <repo> --path <file>` writes deterministic first claims (through `scripts/extract_iac.py`) for a worker to extend.

Terraform, Bicep, workflows and scripts carry little prose, so a file-per-worker run yields many weak claims. Use these settings:

- **Unit of work:** one worker per stack, module or workflow folder. The worker reads every file in the unit, writes one summary per unit (the unit's main file is the source `path`), and claims only for explicit settings: SKU, mode, region, CIDR, private-endpoint or public-access flags, identity and role assignments, required inputs.
- **Evidence kind:** configuration and `deployment_evidence`, not `policy`. What a module sets is what it deploys, not a platform rule.
- **Variables:** a value taken from a variable default or `tfvars` names the file it came from; if the effective value depends on an environment, say so in `unsure`.
- **Skip:** generated output, lock files, vendored dependencies, assets, test fixtures, UI code unless asked.
- Run the pilot on three units of different kinds (a network module, a stack, a workflow) before fanning out.

## Between batches (self-review, then improve the skill first)

After every wave of workers, and before launching the next, answer these yourself and act on the answers:

1. Did every output pass `verify`, and did I read the claims rather than trust the worker's report?
2. Which facts the user said matter (for example Terraform approach, OIDC, identity, CI/CD) were dropped or are thin? Query the area for them. A thin result means a missing source, not a finished one.
3. Which failures repeated across files (twin nodes, generic names, wrong authority role, symptoms turned into dependencies)? Fix the prompt or add a script, add a test and a row in the source repository's `evolution-log.md`, then re-run one failing file with the new prompt to prove the fix.
4. Did anything need a hand edit in the JSON? If it will happen again, automate it.
5. What did I learn that the next agent needs? Update the handoff file's state, decisions and next sources.

Only then start the next batch.

## Finish

Run `area_checklist.py` and deal with or report each open item ([area-design.md](area-design.md#update-an-area)).

Report what was ingested (counts, new nodes, conflicts, source categories before and after), what the plugin review changed, what was verified and what was not, and the open questions for the user.
