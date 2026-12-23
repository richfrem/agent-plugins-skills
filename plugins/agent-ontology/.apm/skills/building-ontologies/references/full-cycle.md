# Run the full cycle

Use this when the user asks to run the full cycle, or to build or bring an area fully up to date. It spans `building-ontologies`, `querying-ontologies`, `publishing-ontologies` and, for file search, `managing-vector-db`. A request only to redraw the report is not a cycle: it adds no knowledge.

## Contents

[Start](#start) · [Steps](#steps) · [Rules](#rules)

## Start

1. **Look first, change nothing.** For an existing area run `area_checklist.py --open`, `workspace.py compare-sources` and, with a file-search index, `file_status.py` ([refreshing-knowledge.md](refreshing-knowledge.md#procedure)). For a new area use Stage A of [guided-ingestion.md](guided-ingestion.md#guiding-the-user).
2. **Tell the user where things stand** in a few plain lines: what changed, what was never read, what is behind in the ontology and in search, and how many saved answers are out of date.
3. **Interview**, one question at a time: the [questions for an existing area](guided-ingestion.md#guiding-the-user). Repeat the plan and wait for a yes.

## Steps

Show the step and `X of Y` progress as work finishes.

| # | Step | Skill and guide | Ask the user? |
|---|---|---|---|
| 1 | Read new files; for changed files send only the changed lines, then `confirm` | [refreshing-knowledge.md](refreshing-knowledge.md), [guided-ingestion.md](guided-ingestion.md) | scope, helpers |
| 2 | Check the claims with a second reader, merge (`--checked`), finalize | [claim-review-prompt.md](claim-review-prompt.md) | only for disagreements |
| 3 | Propose other names for new items; record the confirmed ones | [managing-aliases.md](managing-aliases.md) | uncertain names |
| 4 | Sync search, run the test questions | `managing-vector-db`; `area_design.py test` | no |
| 5 | Saved answers | `querying-ontologies` → references/checking-answers.md | **yes, or record the skip** |
| 6 | Sensitive-text check, rebuild the report, open it and check it works | `publishing-ontologies` | no |
| 7 | Finish: deal with or report each checklist item, delete `scratch/`, list what is left and any gaps in the skills | [area-design.md](area-design.md#update-an-area) | no |

## Rules

- Ask before step 5: "[N] saved answers are older than the facts. Check all, some, or none for now?" For none or some, run `area_checklist.py --record answers-skipped --result "<how many and why>"`.
- Never report the cycle as complete while a step is unfinished or unreported.
- Do not commit, push or merge unless asked.
