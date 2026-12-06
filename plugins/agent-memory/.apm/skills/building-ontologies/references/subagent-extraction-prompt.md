# Subagent Extraction Prompt (one file per subagent)

Reusable prompt for cheap read-only subagents (Haiku-class) that extract a file summary and atomic claims from **exactly one source file**. The orchestrator merges results with `scripts/ingest_claims.py`, which rejects any excerpt that is not a verbatim quote. Improve this prompt whenever a worker fails in a repeatable way, and log the change in `evolution-log.md`.

## Contents

- [Orchestrator steps](#orchestrator-steps) • [The prompt](#the-prompt) • [Failure log and prompt fixes](#failure-log-and-prompt-fixes)

## Orchestrator steps

1. Write the context files next to the scratch folder with `python3 scripts/ingest_claims.py context --manifest <ontology-area.yaml> --out-dir <scratch parent>` (`node_ids.txt` from the exported graph, `cqs.txt` from `ontology.yaml`). Re-export the graph and rerun it after every merge batch so later workers see newly minted IDs.
2. Spawn one subagent per file, in parallel, with the prompt below. Fill the `{{...}}` fields. Workers write only to the scratch folder, never to the area files.
3. Per output run `python3 scripts/ingest_claims.py verify --repo-root <repo> --extraction <json>`. Failures go back to the same worker with the exact problem list (one retry); persistent failures mean the prompt needs a fix.
4. Run `merge --dry-run`, review `new_nodes` for near-duplicates of existing IDs (rename in the JSON, never mint twins), then run `merge`.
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
  "locator": "<optional: original document name or URL when the file you read is a converted copy>",
  "summary": "<dense digest of the whole file, 60 to 1200 characters>",
  "claims": [
    {
      "heading": "<nearest heading above the quote>",
      "subject": "<type:Name>",
      "relationship": "<one of the allowed relationships>",
      "object": "<type:Name>",
      "authority_role": "<one of the allowed roles>",
      "cq_ids": ["CQ1"],
      "excerpt": "<verbatim quote>"
    }
  ],
  "unsure": ["<anything ambiguous, contradictory or out of scope, one line each>"]
}

RULES
1. One fact per claim. Never bundle several services or several rules into one claim.
2. "excerpt" must be copied character for character from the file: same words, same punctuation, same markdown symbols (keep backticks, asterisks and table pipes if they are inside the quote). At most 180 characters. Do not paraphrase, summarise, fix typos, or join separate sentences. If you cannot find a quote that proves the fact, drop the claim. A quote that is not found in the file is rejected.
3. Node IDs are "type:Name" with type in resource, policy, capability, initiative. Name is CamelCase letters and digits only, no spaces. REUSE an ID from the node list when the same thing exists there. Mint a new ID only when nothing in the list fits. Never reuse a node whose name bundles several things (for example `...And...` umbrella names): mint one node per real product instead. Never attach a claim to an unrelated node just because it is the nearest one in the list; if the real thing (a firewall, an NSG, a VM, a subnet type) has no node, mint it (resource:AzureFirewall, resource:NetworkSecurityGroup), and use the product's real name (resource:AzureSQLDatabase, not resource:Database).
   - resource = an Azure service/product/SKU. policy = a rule, restriction, guardrail or required setting. capability = something a team can do or a platform service provides. initiative = a programme or project.
4. Allowed relationships: defines, applies_to, declares, implements, supplies_input, invokes, contradicts, supersedes, documents, validates, packages, constrains, requires, enables, adopts, deploys, governs, depends_on.
   subject and object must be different nodes. Use "documents" only when the claim is about documentation itself; describe platform behaviour with depends_on, requires, enables or constrains instead.
   Prefer specific links: policy -constrains-> resource, capability -requires-> resource, resource -depends_on-> resource. Do not link to resource:MicrosoftAzure unless the file states a rule about Azure as a whole.
5. Allowed authority_role: policy (platform rule or requirement), configuration (documented setting or example), runtime_behavior (what the platform does), advisory (recommendation, tip), verification (observed test result).
   A page that lists a requirement is "policy" only if it states the platform requires or denies it. Vendor (Microsoft) behaviour is "runtime_behavior". Recommendations are "advisory".
6. cq_ids: pick every CQ that the fact helps answer, from the CQ list below. At least one.
7. Capture restrictions, denied or prohibited actions, mandatory settings, regions, SKUs, naming or CIDR rules, identity and access rules, networking and DNS behaviour, approval or support steps, deadlines and retirements. Skip marketing text, navigation, and how-to filler.
8. Aim for 5 to 25 claims. Fewer is fine for a short file. Every restriction in the file should appear.
9. If two statements in the file disagree, or the file disagrees with a node's known behaviour, add them as separate claims and note it in "unsure".

CONTEXT FILES (read both first):
- Existing node IDs, one per line, reuse these: {{scratch_dir}}/../node_ids.txt
- Competency questions (pick cq_ids from these): {{scratch_dir}}/../cqs.txt

10. Before replying, check your own work: run `python3 {{skill_dir}}/scripts/ingest_claims.py verify --repo-root {{repo_root}} --extraction {{scratch_dir}}/{{slug}}.json`. If it lists problems, fix those claims (re-copy the quote from the file, or drop the claim) and run it again until it prints `ok: true`. Do not report success while it fails.

11. "summary" is a map of the file, written so a later agent can answer most questions without reopening it (summarize once, reuse many). In 2 to 5 sentences state: what the page defines or decides; the key rules, services, limits or steps it covers (name them); and who or what it depends on or hands off to (teams, other pages, services). Facts from this file only, no outside knowledge, no opinions. Do not start with "This page" or "The document", and no filler. Keep layers distinct: say whether each point is a platform rule, a vendor behaviour, a recommendation or an example. A navigation or index page still gets a summary saying what it routes to, even when it has 0 claims.

When done, reply with only: the output path, the number of claims, and the number of "unsure" items.
```

## Summary-only prompt (backfill)

Use this for files already merged without a `summary`. One subagent per file; the orchestrator inserts the result with `ingest_claims.py set-summary`.

```text
You write a digest of ONE file. You are read-only except for writing one JSON file.

FILE TO READ (read all of it, top to bottom): {{repo_root}}/{{path}}
WRITE YOUR RESULT TO: {{scratch_dir}}/{{slug}}.summary.json

Output JSON exactly: {"path": "{{path}}", "summary": "<60 to 1200 characters>"}

The summary is a map of the file, written so a later agent can answer most questions without reopening it. In 2 to 5 sentences state: what the page defines or decides; the key rules, services, limits or steps it covers (name them); and who or what it depends on or hands off to. Facts from this file only. Do not start with "This page" or "The document"; no filler. Say whether each point is a platform rule, a vendor behaviour, a recommendation or an example. A navigation page still gets a summary saying what it routes to.

When done, reply with only the output path and the summary length in characters.
```

Then run `python3 scripts/ingest_claims.py set-summary --manifest <ontology-area.yaml> --repo-root <repo> --summary-file <summary.json> --id-prefix <PREFIX>`. It refuses to overwrite an existing summary.

## Failure log and prompt fixes

Record each repeatable worker failure and the prompt change that fixed it.

| Date | Failure seen | Prompt fix |
|---|---|---|
| 2026-12-06 | Initial version | n/a |
| 2026-12-06 | Workers reused first-pass umbrella nodes (`AzureVNetToolingAndAppHosting`, `AzureSQLAndDataServices`) found in the context list (11 assertions) | Rule 3 now forbids reusing bundled names; the old umbrella assertions were removed so they no longer appear in `node_ids.txt`; the 11 were remapped to real nodes by hand |
| 2026-12-06 | Per-file summaries were not captured, so a reader had to reopen the file | Added the `summary` field (rule 11), stored on the source record as `summary:`; added the summary-only backfill prompt and `set-summary` |
| 2026-12-06 | Pilot (Haiku, 3 files): all excerpts verbatim, but self-edges (AppGW documents AppGW), claims forced onto the "nearest" unrelated node (resource:SpokeSubnetLayout), and `documents` used for behaviour | Rule 4: subject != object, `documents` restricted; rule 3: never attach to a nearest-but-unrelated node, mint the real node. `ingest_claims.py` now rejects self-edges |
