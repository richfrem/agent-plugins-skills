# Interactive Guide: What Do You Want to Do?

Front door for new and returning users. Use it when the request does not already say what to do. If it does, skip the menu and go straight to the matching row.

## Contents

- [Intent menu](#intent-menu) • [What do you have?](#what-do-you-have) • [Where things live](#where-things-live) • [What next?](#what-next) • [Small batches](#small-batches) • [Gated waves](#gated-waves)

## Intent menu

Ask one question, in plain chat, and recommend an option. Do not use a pop-up dialog. If the user is new to ontologies, offer [ontology-primer.md](ontology-primer.md) in one line; do not make them read it.

> What would you like to do? If you're not sure, I'd go with 6.
>
> 1. Start a new knowledge area
> 2. Add a source to an existing area
> 3. Check whether an area is up to date, or refresh it
> 4. Ask a question about what an area knows (nothing is changed)
> 5. Fix a conflict, an out-of-date claim or a gap
> 6. Not sure: look at my workspace and tell me what to do next
> 7. Run the full cycle: bring everything up to date

| Choice | Go to | Ask next |
|---|---|---|
| 1 | [guided-ingestion.md](guided-ingestion.md), Stage A | Which decisions should it help with? Then [What do you have?](#what-do-you-have) |
| 2 | [What do you have?](#what-do-you-have), then [guided-ingestion.md](guided-ingestion.md) | Which one source first? |
| 3 | [refreshing-knowledge.md](refreshing-knowledge.md) | Which area? |
| 4 | `querying-ontologies` → references/answering-knowledge-questions.md | What is the question? |
| 5 | [correcting-knowledge.md](correcting-knowledge.md) | Which claim or topic looks wrong? |
| 6 | [What next?](#what-next) | Nothing; inspect first, then recommend one action |
| 7 | [full-cycle.md](full-cycle.md) | Nothing; look first, then interview |

## Human authority roles

Record only real human authorities relevant to the task (one person may fill multiple roles). Never invent authority or infer approval from a job title:

- Domain subject matter expert • Business process owner • Policy or legislative authority • Application or technical system owner • Data steward • Information security or privacy authority • Modernization decision-maker • Publication or disclosure authority

Human-only review decisions (`review` outcomes) and overrides (`overrides.json`) remain authoritative over agent drafts and specialist findings.

## What do you have?

Match what the user names in their own words. With several sources, start with the one that has the most authority and run one wave at a time.

| They have | Mode | Wave (`--mode`) | `--kind` |
|---|---|---|---|
| Nothing yet | Pure top-down cold start | [`schema-first`](workflows/schema-first-cold-start.mmd) | none |
| Manuals, PDFs, procedures, training | Schema-first / middle-out | [`docs`](workflows/docs-manuals-wiki.mmd) | `manual`, `pdf`, `procedure`, `training` |
| Confluence or other wiki | Schema-first / middle-out | [`docs`](workflows/docs-manuals-wiki.mmd) | `wiki` |
| Excel register or list | Schema-first / middle-out | [`spreadsheet`](workflows/spreadsheets-and-schemas.mmd) | `spreadsheet` |
| Database schema or data dictionary | Schema-first / middle-out | [`spreadsheet`](workflows/spreadsheets-and-schemas.mmd) | `db_column` |
| Jira issue patterns | Schema-first / middle-out | [`secondary`](workflows/secondary-and-design-inputs.mmd) | `ticket` |
| Service design blueprint or journey map | Schema-first / middle-out | [`secondary`](workflows/secondary-and-design-inputs.mmd) | `service_design` |
| Prior or process analysis | Schema-first / middle-out | [`secondary`](workflows/secondary-and-design-inputs.mmd) | `analysis` |
| Pre-analyzed code-map JSON | Schema-first / middle-out | [`code`](workflows/code-and-codemap.mmd) | `manifest`, `code_symbol` |
| Code or infrastructure repo | Bottom-up | [`code`](workflows/code-and-codemap.mmd) | `code_symbol`, `manifest` |
| MCP knowledge source, such as vendor documentation | Schema-first / middle-out | [`docs`](workflows/docs-manuals-wiki.mmd) | `microsoft_learn`, `mcp` |
| A named expert's decision (Word or JSON override) | Not ingested | none; use `scripts/overrides.py` | none |
| A repo of mostly documents | Bottom-up | [`docs`](workflows/docs-manuals-wiki.mmd) | `doc` |

Schema-first sources still need confirmed competency questions before any claim is merged. How much authority each source carries is set out in [adding-sources-and-discovery.md](adding-sources-and-discovery.md#8-business-area-inputs-without-a-codebase).

## Where things live

| What | Where | Who changes it |
|---|---|---|
| **Inputs**: manuals, exports, code-map JSON, spreadsheets | Where the user keeps them, outside the area | Nobody; read-only. Converted text goes in a scratch folder |
| **Area definition**: `ontology-area.yaml`, `ontology.yaml` | Area folder | You draft, a person reviews |
| **Evidence**: `sources.yaml`, `assertions.json` | Area folder | `ingest_claims.py merge` |
| **Human decisions**: `overrides.json` | Area folder | A named person, through `overrides.py`; never overwritten by ingestion |
| **Wave record**: `wave-state.json`, `wave-checklist.md`, `waves/` | Area folder | `workflow_gate.py` only |
| **Outputs**: `report/ontology.graph.json`, `report/index.html` | Area folder | `export_ontology_graph.py`; never edit by hand |
| **Search indexes** (optional): `search-index/` | Area folder, ignored by git | Built by `querying-ontologies`. Never publish |

**Git-ignored or committed?** Use a Git-ignored root (for example `temp/knowledge-area-<id>`) for trials, or when any source is restricted or holds personal details. Use a committed folder (for example `ontology/`) when a team will review and reuse the area. Check an ignored root with `git check-ignore`, and pass `--expect-ignored` to `workspace.py init`. Moving from ignored to committed is the user's decision.

## What next?

For the full list of what is left, run `area_checklist.py` ([area-design.md](area-design.md#update-an-area)). To pick one next action, run these read-only checks, then recommend **one** action: the first row that applies.

```bash
python3 scripts/workspace.py locate --repo <repo> --name "<area>"
python3 scripts/workspace.py status --manifest <area>/ontology-area.yaml
python3 scripts/workflow_gate.py status --area-dir <area> --json
python3 scripts/validate_ontology.py <area>/ontology.yaml --json
python3 scripts/audit_graph.py --manifest <area>/ontology-area.yaml --json
python3 scripts/audit_relationships.py --manifest <area>/ontology-area.yaml --json
```

`workflow_gate.py status` exits `2` when the area has no wave; that is normal. `audit_graph.py` needs an exported graph, so skip it when `workspace.py status` shows `present.graph` is false.

| # | What you see | Recommend |
|---|---|---|
| 1 | No area found | Start one (menu option 1) |
| 2 | `present.ontology` is false, or no confirmed questions | Agree 5-10 competency questions |
| 3 | Wave shows `changed_sources` | Agree scope again, then `init --reconfirm` |
| 4 | Wave has `stale` or `ready` steps | Finish the first ready step |
| 5 | Validator errors | Fix them before adding anything |
| 6 | `sources_count` is 0 | Add the source with the most authority, or run the `schema-first` wave if there is none |
| 7 | `near_duplicate_ids` | Merge the twins; they split evidence for one concept |
| 8 | `unanchored_manuals` or `system_islands` | Say which system each manual is about (`source-anchors.json`), then re-export |
| 9 | `smell_claims` above 0 | Correct the relationship labels |
| 10 | `domain_nodes` is 0 | Propose domains ([domain-analysis.md](domain-analysis.md)) |
| 11 | A question in `question_coverage` has few or no claims | Find a source that answers it |
| 12 | None of the above | Open the Review queue in `report/index.html` and take the expert through the riskiest items |

Tell the user what you found in two lines, the one action you recommend and why, and ask whether to go ahead.

## Small batches

For up to 5 files finished in one session, such as a few manuals and a spreadsheet, skip the pilot, the fan-out and the wave:

1. Confirm the competency questions, scope and classification with the user.
2. Extract each file with the [standard prompt](subagent-extraction-prompt.md), then run `ingest_claims.py verify`.
3. Have a fresh worker do the [claim review](claim-review-prompt.md) on every file. Fix what you agree with and verify again.
4. Run `ingest_claims.py twins`, then `merge --dry-run` and read `new_nodes`, then `merge`.
5. Run `python3 scripts/workflow_gate.py finalize --manifest <area>/ontology-area.yaml --json` and read both saved audit reports.

Every evidence rule still applies: verbatim quotes, the right `authority_role`, no data rows in the ontology, and no review outcome set by you.

**Use a gated wave instead** for more than 5 files, several repos, work that may span sessions, sources that may change meanwhile, or a code map that brings human decisions. Also use one for tickets, service design or prior analysis at any size: only the wave's `authority_gate` stops their claims being merged as `policy`.

If the area has a wave from earlier work, `finalize` refuses, because the new claims changed its files. Pass `--no-wave` once you have checked that this merge is not part of that wave.

## Gated waves

A wave is one bounded batch of work. `scripts/workflow_gate.py` keeps it in order and lets a new session resume it.

```bash
python3 scripts/workflow_gate.py init   --area-dir <area> --mode docs --sources <file> [<file> ...]
python3 scripts/workflow_gate.py record --area-dir <area> --step scope --artifact <scope note> --observation "<what happened>"
python3 scripts/workflow_gate.py status --area-dir <area>
python3 scripts/workflow_gate.py finalize --manifest <area>/ontology-area.yaml --json
python3 scripts/workflow_gate.py verify --area-dir <area>
```

- Record a step right after you have checked its result. Bind the real output with `--artifact` (repeatable): the report, the extraction JSON, the merged files. `wave-checklist.md` lists each step and what it needs.
- After `merge` (and `overrides` in `code` mode), `finalize` runs and records every step from `kinds_titles` to `export`. It saves the audits in `<area>/scratch/`; its receipts show that the audits ran, not that you read them. `--max-classification`, `--omit-restricted` and `--html-payload` are passed to the export. The single scripts still work if you need one step.
- Add `--require-wave` to `ingest_claims.py merge`, and to `export_ontology_graph.py` if you run the final export yourself. They then refuse to write before their turn, and merge accepts only files bound by the `verify` receipt. Without the flag these scripts work as before, so an ad-hoc single-source merge needs no wave.
- If `twins` leads to renames, or a correction changes `assertions.json`, the affected receipts go stale. Redo and record from the first stale step.
- If a source changes mid-wave, work stops until the user agrees scope again. `init --reconfirm` then re-pins the sources, and every step must be recorded again.
- `init --replace` archives the current wave in `waves/` and starts another. Ask first if the current one is unfinished.

**What a receipt proves:** that the steps ran in order and the files have not changed since. It does not prove that a claim is right or that a person approved it. For `scope`, write down the user's actual words and never invent an approval. If the user asks to skip a step, explain what it protects; if they still decide to, work without the wave and say so in the report. Do not record a receipt for something that did not happen.
