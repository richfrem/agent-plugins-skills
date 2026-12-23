# Subagent Extraction Prompt (one file per subagent)

Reusable prompt for cheap read-only subagents (Haiku-class) that extract a file summary and atomic claims from **exactly one source file**. The orchestrator merges results with `scripts/ingest_claims.py`, which rejects any excerpt that is not a verbatim quote. Improve this prompt whenever a worker fails in a repeatable way, and log the change in the source repository's `evolution-log.md`.

## Contents

- [Orchestrator steps](#orchestrator-steps) • [The prompt](#the-prompt) • [Failure log and prompt fixes](#failure-log-and-prompt-fixes)

## Orchestrator steps

1. Write the context files next to the scratch folder with `python3 scripts/ingest_claims.py context --manifest <ontology-area.yaml> --out-dir <scratch parent>` (`node_ids.txt` lists each name with the number of claims that use it, `cqs.txt` holds the questions). Re-export the graph and rerun it after every merge batch so later workers see newly minted IDs.
2. Render one prompt file per source with `python3 scripts/ingest_claims.py render-prompt --repo-root <repo> --path <repo-relative file> --scratch-dir <scratch>/<wave>`, then spawn one subagent per file with a one-line instruction to read and follow that file (do not paste the prompt into every call). One worker may take up to three short documents (under about 5 KB each) in turn, one output file each: most of the cost is the shared name list.
   **Code and Terraform need a stronger reader**, or read them yourself. Settings carry little prose, so a cheap model guesses the link (it turned a rule's source address into `depends_on`). Pilot one code file before giving any to cheap workers. Workers write only to the scratch folder, never to the area files. The host allows about 20 concurrent subagents: launch in waves of at most 20 and top up as workers finish.
3. Per output run `python3 scripts/ingest_claims.py verify --repo-root <repo> --extraction <json>`. Failures go back to the same worker with the exact problem list (one retry); persistent failures mean the prompt needs a fix. `verify` checks that quotes exist, not that they support the claim: follow it with the independent [claim review](claim-review-prompt.md).
4. Parallel workers cannot see each other's new IDs, so they mint twins (`PIIRedactionService` / `PiiRedactionService`, the same concept as a resource and a capability). Before merging a wave run `scripts/ingest_claims.py twins --manifest <ontology-area.yaml> --extraction-dir <wave>`, choose one canonical ID per group (it lists only groups with a new name; `--all` shows the rest; prefer the name with the higher count in `node_ids.txt`), write `{old: canonical}` to a JSON map, and apply it with `rename --extraction-dir <wave> --map <map.json>`. Then run `merge --dry-run`, review `new_nodes` for near-duplicates of existing IDs (rename in the JSON, never mint twins), then run `merge`.
   For a source that is not a Git repo (converted PDF, fetched page, schema export), pass `--revision <version or date>` and `--kind <kind>` to `merge` (see the source-types table in [guided-ingestion.md](guided-ingestion.md)).
5. After all files: validate, export, spot-check Q&A (see [adding-sources-and-discovery.md](adding-sources-and-discovery.md)).

## The prompt

```text
You extract facts from ONE file for a knowledge graph. You are read-only except for writing one JSON file.

FILE TO READ (read all of it, top to bottom): {{repo_root}}/{{path}}
WRITE YOUR RESULT TO: {{scratch_dir}}/{{slug}}.json
Besides the file above you may read only the two context files below. Do not run the merge script.

Output JSON exactly like this:
{
  "path": "{{path}}",
  "title": "<the page title>",
  "read_by": "<optional: the model you are, only if you know it>",
  "locator": "<optional: original document name or URL when the file you read is a converted copy>",
  "summary": "<dense digest of the whole file, 60 to 1200 characters>",
  "concept_summaries": {
    "<newly minted type:Name>": "<one succinct plain-English sentence saying what it IS, max 160 chars>"
  },
  "claims": [
    {
      "heading": "<nearest heading above the quote>",
      "subject": "<type:Name>",
      "relationship": "<one of the allowed relationships>",
      "object": "<type:Name>",
      "authority_role": "<one of the allowed roles>",
      "confidence": "<EXTRACTED, INFERRED or AMBIGUOUS>",
      "cq_ids": ["CQ1"],
      "excerpt": "<verbatim quote>"
    }
  ],
  "unsure": ["<anything ambiguous, contradictory or out of scope, one line each>"]
}

RULES
1. One fact per claim. Never bundle several services or several rules into one claim.
2. "excerpt" must be copied character for character from the file: same words, same punctuation, same markdown symbols (keep backticks, asterisks and table pipes if they are inside the quote). At most 180 characters. Do not paraphrase, summarise, fix typos, or join separate sentences. If you cannot find a quote that proves the fact, drop the claim. A quote that is not found in the file is rejected.
3. Node IDs are "type:Name" with type in resource, policy, capability, initiative, organization, role, entity, domain. Name is CamelCase letters and digits only, no spaces. REUSE an ID from the node list when the same thing exists there. Mint a new ID only when nothing in the list fits. The list is NOT a closed set: a missing node is never a reason to drop a fact, so mint the node (for a business area, resource:ReturnsRegister, role:ReturnsClerk and capability:ApproveReturn; examples for infrastructure repos: for Terraform, resource:Terraform and resource:TerraformRemoteState; for pipelines, capability:ReusableDeployWorkflow; for identity, resource:UserAssignedManagedIdentity and capability:GitHubOIDCFederation). Never reuse a node whose name bundles several things (for example `...And...` umbrella names): mint one node per real product instead. Never attach a claim to an unrelated node just because it is the nearest one in the list; if the real thing (a register, an application, a firewall) has no node, mint it, and use its real name (resource:ReturnsRegister, not resource:Spreadsheet; infrastructure example: resource:AzureSQLDatabase, not resource:Database).
   - resource = a deployed software system, application, platform, interface, data store, or shared register (infrastructure example: a cloud service or SKU). policy = a rule, restriction, guardrail or required setting. capability = something a team can do or a system or service provides. initiative = a programme or project.
4. Allowed relationships: defines, applies_to, declares, implements, supplies_input, invokes, contradicts, supersedes, documents, validates, packages, constrains, requires, enables, adopts, deploys, governs, depends_on, part_of.
   subject and object must be different nodes. Use "documents" only when the claim is about documentation itself; describe system or process behaviour with depends_on, requires, enables or constrains instead.
   Prefer specific links: policy -constrains-> resource, capability -requires-> resource, resource -depends_on-> resource. Do not link to a whole vendor or platform node (for example resource:MicrosoftAzure) unless the file states a rule about it as a whole.
5. Allowed authority_role: policy (a rule or requirement set by whoever has authority: a procedure, regulation, business rule or platform rule), configuration (a documented setting, form or spreadsheet column, allowed value, formula or example), runtime_behavior (what a system, platform or vendor product actually does), advisory (recommendation, tip, intended or future state, secondary analysis), verification (an observed result: a test, a deployment check, or a failure or workaround recorded in a ticket).
   A page that lists a requirement is "policy" only if it states that the governing authority (business owner, regulator or platform) requires or denies it. Vendor behaviour is "runtime_behavior". Recommendations are "advisory". In an application or workload repo, what the file says is how that workload is built: use "configuration" or "runtime_behavior", never "policy", unless the file quotes a governing rule. Infrastructure examples: an Azure vendor limit or Terraform provider requirement (for example a priority range, a SKU that is the only valid one, a required subnet delegation, a required NSG rule for a managed service, an azurerm block that must be present) is "runtime_behavior". "policy" needs a rule the file names (a procedure or policy section, a regulation, or for infrastructure an Azure Policy name, "required by the Landing Zone", "denied by policy").
   A project's own decision record is "configuration" even when it says MUST. Use "policy" only if the quote names the outside authority that requires it.
   Never tag these as "policy": service design outputs such as journey maps, blueprints and target-state decks (intended state: "advisory", and never "runtime_behavior" either); previous or process analysis (secondary: "advisory"); ticket and issue patterns (observed symptoms and workarounds: "verification" or "advisory"). A wiki page is "policy" only if the file itself shows it is the authoritative rule; otherwise "advisory", and say so in "unsure". If one of these disagrees with a known policy or runtime_behavior fact, write it as a separate claim and note it in "unsure"; never reword it to agree or treat it as a replacement.
   Spreadsheets and registers: claim column definitions, allowed values and formula rules as "configuration". Never quote or extract a data row.
6. cq_ids: pick every CQ that the fact helps answer, from the CQ list below. At least one.
7. Capture restrictions, denied or prohibited actions, mandatory settings, naming rules, identity and access rules, approval or support steps, hand-offs between roles, (infrastructure files) regions, SKUs, CIDR, networking and DNS behaviour, deadlines and retirements. Skip marketing text, navigation, and how-to filler.
   Application or workload repos: also capture HOW it is built and deployed, because that is the knowledge we keep: the Terraform approach (stack and module layout, remote state and backend, apply and destroy order, wrapper scripts), CI/CD (for example GitHub Actions OIDC, federated credentials, which identity runs what, runners, tunnels, release gates), managed identities (system or user assigned, what they are granted), and the workarounds used for platform constraints. Do not extract specific tfvars values, tenant names, CIDR numbers or secrets.
8. Aim for 5 to 25 claims. Fewer is fine for a short file. Every restriction in the file should appear.
9. If two statements in the file disagree, or the file disagrees with a node's known behaviour, add them as separate claims and note it in "unsure".

CONTEXT FILES (read both first):
- Existing node IDs, one per line, with the number of claims that use each. Reuse these. When two names mean the same thing, take the one with the higher number: {{scratch_dir}}/../node_ids.txt
- Competency questions (pick cq_ids from these): {{scratch_dir}}/../cqs.txt

10. Before replying, check your own work: run `python3 {{skill_dir}}/scripts/ingest_claims.py verify --repo-root {{repo_root}} --extraction {{scratch_dir}}/{{slug}}.json`. If it lists problems, fix those claims (re-copy the quote from the file, or drop the claim) and run it again until it prints `ok: true`. Do not report success while it fails.

11. "summary" is a map of the file, written so a later agent can answer most questions without reopening it (summarize once, reuse many). In 2 to 5 sentences state: what the page defines or decides; the key rules, services, limits or steps it covers (name them); and who or what it depends on or hands off to (teams, other pages, services). Facts from this file only, no outside knowledge, no opinions. Do not start with "This page" or "The document", and no filler. Keep layers distinct: say whether each point is a governing rule, a system or vendor behaviour, a recommendation, an intended future state or an example. A navigation or index page still gets a summary saying what it routes to, even when it has 0 claims.

12. Quality traps seen in pilots. (a) Use the real product name, not a generic one (resource:AzureStorageAccount, not resource:AzureStorage). (b) A troubleshooting symptom, error message or failure playbook step is not a dependency: do not turn it into depends_on or requires. (c) Do not link two nodes just because they appear in the same sentence; the quote must state the relationship. (d) Process facts you cannot place on a node pair (an ordering, a timing wait, a proxy bypass) are still captured: use capability:X -depends_on-> capability:Y or resource:X -depends_on-> resource:Y with a minted node, never leave them only in "unsure".

13. Code, script, workflow, Terraform and HTML files. The same rules apply, with these changes. (a) Capture the approach the file implements, not its values: what it deploys, in what order, with which identity and permissions, what it guards or refuses, and why a comment says it is done that way. Comments, `description` fields, validation messages and `check`/precondition blocks are the best evidence. (b) The excerpt is still one verbatim line or short span from the file (a `.tf` argument line, a workflow `uses:` or `permissions:` line, a script comment or log message); never quote across blocks. In HTML, quote text from inside one tag only, with no tags in the quote. (c) Never extract tenant names, IDs, subscription or tenant GUIDs, CIDR numbers, secrets or other values; name the setting and the rule instead. (d) The summary says what the file does and how it fits the deployment flow. (e) A file with nothing beyond boilerplate gets a summary and 0 claims.

14. Manuals, user guides, procedures and training pages. (a) A page or topic title is a source, not a concept: never mint a node named after the page (for example `capability:…Topic41ReturnsScreen` or `…Procedure`). The subject is the real system, capability or organization the page describes, and the page is the evidence. (b) Node types, beyond resource, policy, capability and initiative: `organization` (an office, team or business unit), `role` (a job such as approver), `entity` (a business object such as an invoice) and `domain` (a subject area). Use `resource` only for software that is deployed or run, or a named shared register people maintain. See domain-analysis.md. (c) Never mint a node for a password, key or token; mention the rule instead.

15. Relationship labels for procedures. A procedure step is part of its procedure: record `step part_of procedure`, never `procedure requires step`. A rule, warning or restriction inside a procedure limits it: use `constrains`, never `applies_to`. `requires` is only for a real prerequisite that must exist or be done first. `applies_to` is the weakest label: use it only when no other label fits. A manual that only names a system or organization is scope, not a link. See relationship-labels.md.

16. "confidence" on every claim: EXTRACTED when the excerpt itself states the link between subject and object; INFERRED when you read the link in from context; AMBIGUOUS when a second reader could reasonably disagree (say why in "unsure"). It describes the link, not how sure you are that the quote is verbatim.

When done, reply with only: the output path, the number of claims, and the number of "unsure" items.
```

## Summary-only prompt (backfill)

Use this for files already merged without a `summary`. One subagent per file; the orchestrator inserts the result with `ingest_claims.py set-summary`.

```text
You write a digest of ONE file. You are read-only except for writing one JSON file.

FILE TO READ (read all of it, top to bottom): {{repo_root}}/{{path}}
WRITE YOUR RESULT TO: {{scratch_dir}}/{{slug}}.summary.json

Output JSON exactly: {"path": "{{path}}", "summary": "<60 to 1200 characters>"}

The summary is a map of the file, written so a later agent can answer most questions without reopening it. In 2 to 5 sentences state: what the page defines or decides; the key rules, services, limits or steps it covers (name them); and who or what it depends on or hands off to. Facts from this file only. Do not start with "This page" or "The document"; no filler. Say whether each point is a governing rule, a system or vendor behaviour, a recommendation, an intended future state or an example. A navigation page still gets a summary saying what it routes to.

When done, reply with only the output path and the summary length in characters.
```

Then run `python3 scripts/ingest_claims.py set-summary --manifest <ontology-area.yaml> --repo-root <repo> --summary-file <summary.json> --id-prefix <PREFIX>`. It refuses to overwrite an existing summary.

## Schema-only prompt (no raw data)

Use this instead of the main prompt when the source is a schema, data dictionary, rule set or pre-analyzed map and the data behind it is sensitive. See [schema-first-modeling.md](schema-first-modeling.md#6c-privacy-safe-input-schema-only-no-raw-data).

```text
You extract STRUCTURE from ONE file. You never see or write data values.
You are read-only except for writing one JSON file.

FILE TO READ: {{repo_root}}/{{path}}
WRITE YOUR RESULT TO: {{scratch_dir}}/{{slug}}.claims.json
Use the same output shape as the main extraction prompt.

Rules:
1. Claims come from names, types, keys, constraints, rule text and documented flows. Never from row values.
2. "excerpt" is structural text only: a table or column name, a constraint, a rule sentence, a role or menu label. At most 180 characters.
3. Never copy a sample value, default value, code literal that identifies a person or case, comment that quotes a record, email address, phone number or id number. If the file holds any, skip that part and add an "unsure" item: "skipped data-bearing text at line N".
4. For pre-analyzed maps, cite the map's own "source_path" and "line" in "locator". Keep "evidence_kind": a menu or button that shows something is visibility, not access control.
5. "confidence" is EXTRACTED only when the structure states the link (a foreign key, a rule naming both sides). Anything read from names alone is INFERRED.

When done, reply with only: the output path, the number of claims, and the number of "unsure" items.
```

Run `python3 scripts/check_sensitivity.py --area-dir <area>` before merging the results.

## Failure log and prompt fixes

Record each repeatable worker failure and the prompt change that fixed it, in general terms: no project, repository or system names.

| Date | Failure seen | Prompt fix |
|---|---|---|
| 2026-12-06 | Initial version | n/a |
| 2026-12-06 | Workers reused first-pass umbrella nodes (names that bundle several services with `And`) found in the context list (11 assertions) | Rule 3 now forbids reusing bundled names; the old umbrella assertions were removed so they no longer appear in `node_ids.txt`; the 11 were remapped to real nodes by hand |
| 2026-12-06 | Per-file summaries were not captured, so a reader had to reopen the file | Added the `summary` field (rule 11), stored on the source record as `summary:`; added the summary-only backfill prompt and `set-summary` |
| 2026-12-06 | Pilot (Haiku, 3 files): all excerpts verbatim, but self-edges (a node documenting itself), claims forced onto the "nearest" unrelated node, and `documents` used for behaviour | Rule 4: subject != object, `documents` restricted; rule 3: never attach to a nearest-but-unrelated node, mint the real node. `ingest_claims.py` now rejects self-edges |
| 2026-12-06 | Wave of 27 Haiku workers: the same concept minted twice across files (one service in three spellings and two node types; names differing only by case or a trailing `Job`); pasting the full prompt into each call was slow; the host capped concurrency at 20 | Added `render-prompt`, `twins` and `rename` subcommands to `ingest_claims.py`; orchestrator steps 2 and 4 use them and launch in waves of 20 |
| 2026-12-06 | Application-repo pilot (3 Haiku files): worker dropped Terraform backend, stack order and CI/CD facts because "no node in the list"; also generic nodes (AzureStorage), a troubleshooting symptom turned into depends_on, and a wrong requires edge from one sentence | Rule 3: node list is not a closed set, mint IaC, pipeline and identity nodes; rule 7: application-repo capture list (approach, not values); new rule 12 quality traps |
| 2026-12-10 | Procedure manuals for one application: 547 steps linked `procedure requires step`, 116 rules linked `applies_to`, 155 manual topics linked `applies_to` a system | Rule 15 (step `part_of`, rule `constrains`, topic is scope); `audit_relationships.py` reports these after each merge |
| 2026-12-17 | Review finding, not a worker failure: rule 15 told workers to mark claims INFERRED, but the output format had no `confidence` field, so the audit reported every claim as weak evidence | `confidence` added to the format and defined in rule 16; `audit_relationships.py` counts claims without one as `unmarked` |
| 2026-12-17 | Review finding, not a worker failure: rules 3 and 5 described only cloud-platform sources, so business procedures, registers, wikis, tickets and service design outputs had no clear node type or authority | Rules 3, 5, 7, 11 and 14 made domain-neutral; rule 5 forbids `policy` for service design, prior analysis and tickets |
| 2026-12-06 | Two files with the same short ID (`docs/README.md` and `README.md`) made `merge` fail with 'source already exists', silently dropping the second file's claims | `merge` now compares locators: a different file gets the full-path ID (`SRC-<P>-DOCS-README-MD`); the same file is still refused as a re-ingest. Check every `ok: false` in a wave, since a collision looks like a re-ingest |
