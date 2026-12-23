# Refreshing a Knowledge Area

Use this when the user asks whether an area is current, or to refresh or update it from its sources.

## Contents

- [Regenerate or refresh](#regenerate-or-refresh)
- [Procedure](#procedure)
- [Detecting change by source type](#detecting-change-by-source-type)
- [File baselines](#file-baselines)
- [Rules](#rules)

## Regenerate or refresh

- **Regenerate** rebuilds the graph and report from the data already in the area (`export_ontology_graph.py`). It cannot make the knowledge newer.
- **Refresh** goes back to the sources, finds what changed, updates the area data, then regenerates.

Say which one you are doing.

During active delivery, treat refresh as a **continuous bidirectional feedback loop**: teams query the ontology before interviews, workshops, and specs (`querying-ontologies`), then register new deliverables (workshop notes, journey maps, process models, ADRs, code, test results) back as sources through `building-ontologies`, preserving provenance, human overrides, and distinct state labels (documented intent, current implementation, observed behavior, proposed future state, approved future state) before regenerating reports (`publishing-ontologies`). Automated push from external tools (Jira, SharePoint, Figma) is not implemented.

## Procedure

Start and finish with `area_checklist.py`, so nothing after the refresh is missed ([area-design.md](area-design.md#update-an-area)).

1. **Read the area's runbook** if it has one. If not, offer to create one from [refresh-runbook-template.md](../assets/refresh-runbook-template.md).
2. **Detect, read-only.** Run `workspace.py compare-sources --manifest <ontology-area.yaml> --repo-root <repo>` for each repository. It compares every source with the files now, and lists files that were never read, by folder. Use the table below for other source types. Do not switch branches or edit files in source repositories.
   To see search and ontology together, save `managing-vector-db`'s `audit_vector.py --profile NAME --files` to a file in `scratch/`, then run `file_status.py --manifest <ontology-area.yaml> --repo-root <repo> --vector-status <file>`. It lists only files that are behind.
3. **Report** three lists: changed, unchanged and unknown, with the number of assertions each changed source affects (`compare-sources` gives it), and the never-read folders that look relevant.
4. **Agree the scope** with the user and wait. Large areas are refreshed in batches.
   For each changed file, first render its prompt with `ingest_claims.py render-prompt --changes-since <source-id> --manifest <ontology-area.yaml>` so the worker sees only the changed lines. Then run `ingest_claims.py confirm --source-id <source-id>`: if every saved quote still holds it moves the source forward with nothing else to do; if not, it names the claims to revise. Add any new claims with `merge --source-id` after confirming.
5. **Re-extract** only the changed material, following [guided-ingestion.md](guided-ingestion.md).
6. **Record revisions** as described in "Revising an existing source" in [adding-sources-and-discovery.md](adding-sources-and-discovery.md).
7. **Validate, regenerate and spot-check** with `scripts/validate_ontology.py`, `../publishing-ontologies/scripts/export_ontology_graph.py` and `../querying-ontologies/scripts/query_ontology.py` on the affected topics. If the area has search indexes, the export refreshes both (claims and saved questions). Saved answers whose evidence changed are marked for review. Checking them is optional: ask first ([full-cycle.md](full-cycle.md#rules)). Read `search_index` in the output: anything other than `refreshed` means searches use keywords only until it is fixed.
   Also run `ingest_claims.py check-quotes --manifest <ontology-area.yaml> --repo-root <repo>`. It lists claims whose quote is no longer in the file, and separately those it could not check because the source is in another repository (`source_elsewhere`).
8. **Save baselines** for the repositories you refreshed, and update the runbook's last-refreshed record.

## Detecting change by source type

| Source type | Signal |
|---|---|
| Git repository | Commits between the recorded revision and the current one, limited to the recorded path |
| Local files, PDFs, manuals | File hash saved at ingestion, or the document's own version |
| Web pages, vendor documentation | Last-updated date, or a hash of the extracted text |
| Wiki pages and tickets | Page version or last-modified date |
| Database schema or live environment | A new export compared with the saved one |
| Human input and overrides | No automatic signal; use a review date |

If a source has no reliable signal or cannot be reached, report it as **unknown**, never as current. Only repository files have script support (`compare-sources`, `check-freshness`); the other types are checked by hand.

## File baselines

```bash
python3 scripts/workspace.py check-freshness --manifest <ontology-area.yaml> --repo-root <repo>
python3 scripts/workspace.py check-freshness --manifest <ontology-area.yaml> --repo-root <repo> --update-state
```

- Each repository has its own baseline, `source_hashes.<folder-name>.json`, beside the manifest or the configured `paths.file_state`. Two repositories with the same folder name would share one.
- `"baseline_found": false` means there is nothing to compare with: every file is listed as added. Report the result as unknown.
- Save a baseline with `--update-state` only when the area's data matches the files, that is right after ingestion or a completed refresh. A baseline saved at any other time hides earlier changes. Without one, compare recorded revisions instead.
- `--source-id` lists that source's assertions when anything in the repository changed, not only its own file.
- The scan covers the whole repository, so changed files outside the area's scope also appear.

## Rules

- Run setup in small, visible steps. After an interruption, look at what already exists and continue from there.
- A Git worktree is fine: the scripts use the name of the main checkout, not of the worktree folder.
- Keep earlier evidence, conflicts and human review records. Add new assertions; do not rewrite old ones.
- Never set a review outcome.
- A refresh does not authorize commits, pushes or pull requests.
