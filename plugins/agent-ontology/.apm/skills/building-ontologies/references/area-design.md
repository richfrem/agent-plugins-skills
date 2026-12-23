# Designing an area in one file

`ontology-area.yaml` can hold the whole design of an area: what it is for, which knowledge it uses, how that is searched, which skills and tools it calls, its guardrails and its test questions. The [schema](../assets/ontology-area.schema.json) describes every field. The `design` block is optional, so older areas keep working.

## Contents

- [What goes where](#what-goes-where) • [Create a design](#create-a-design) • [Interview](#interview) • [Knowledge](#knowledge) • [The analysis still happens](#the-analysis-still-happens) • [Update an area: the checklist](#update-an-area) • [Test questions](#test-questions)

## What goes where

| File | Holds |
|---|---|
| `ontology-area.yaml` → `design` | The plan: purpose, knowledge, search, skills, tools, guardrails, tests |
| `ontology.yaml` | The model and its competency questions |
| `sources.yaml`, `assertions.json` | Sources already read, and the claims taken from them |
| `vector_manifest.json`, `vector_profiles.json` | Search settings, owned by `managing-vector-db` |

The design never counts as evidence. Listing knowledge there does not add a fact.

## Create a design

1. Pick a starter from `area_design.py types`: `documents`, `legacy-application` or `skills-and-tools`.
2. Add it with `area_design.py add`. It refuses if the area already has a design.
3. Fill in every `[Add ...]` with the user, using the interview below.
4. Run `check` and fix each problem. `finalize` runs the same check and stops on a problem.
5. Run `diagram`, show it to the user and ask what is wrong or missing. Change the file and draw again until they agree. **Read no sources before that.**

```bash
python3 scripts/area_design.py add     --manifest <area>/ontology-area.yaml --type documents
python3 scripts/area_design.py check   --manifest <area>/ontology-area.yaml
python3 scripts/area_design.py diagram --manifest <area>/ontology-area.yaml
```

## Interview

Ask one question at a time, in plain chat. Skip what the user or the files already answer. Offer the default.

| Ask | Default | Field |
|---|---|---|
| Which decisions should this help with? | None | `purpose` |
| Who asks the questions? | None | `audience` |
| Who approves claims? | `unknown` | `reviewer` |
| Which documents, code or systems hold the answers? | Folders named by the user | `knowledge` |
| Which of them set the rules, and which only describe or suggest? | `primary` | `knowledge[].authority` |
| Should people also be able to search the text of those files? | Yes, unless restricted | `knowledge[].use`, `search.source_files` |
| Which store should hold that search? | `undecided`, until the user chooses with `managing-vector-db` | `search.store` |
| Should it call other skills or tools? Does any of them change data? | The ontology skills only | `skills`, `tools` |
| How sensitive is the content? | `internal` | `guardrails.classification` |
| What should it not answer? | None | `guardrails.out_of_scope` |
| What would you ask it first? What should it say it does not know? | None | `tests` |

Never invent a reviewer, approver, tool or location. A tool that changes data needs an approver. Listing a tool does not give permission to run it.

## Knowledge

Each entry has a `kind`, which is the `--kind` later given to `ingest_claims.py merge`, and a `location`: a path from the top of the repository, or a URL.

| `use` | What happens |
|---|---|
| `claims` | The source is read and facts are saved with exact quotes |
| `search` | Its text goes into the source-file index, to find passages |

Use both for most sources. Restricted knowledge cannot be used for search. A URL has to be saved as a file before its text can be searched.

## The analysis still happens

The design says what to read. It does not say what the ontology will contain. Domains, common names, aliases and relationships come from studying the sources, and no field or script replaces that. Section 3 of the [checklist](#update-an-area) lists each decision and its guide. Propose each one with its evidence, and let a person decide.

Do not put domains, names or aliases in the design before reading the sources. If the user already uses certain terms, treat them as a starting point to check.

## Update an area

Run the checklist at the start, after each batch of work and before you say you are finished. It is the only checklist: it covers the plan, sources, meaning, search, answers and report.

```bash
python3 scripts/area_checklist.py --manifest <area>/ontology-area.yaml          # add --open to hide finished items
```

| Mark | Meaning |
|---|---|
| `[x]` | Checked by a script, or by you with a recorded result that still applies |
| `[ ]` | Still to do. The next line says how |
| `[?]` | Needs judgement. Do the check, then record what you found |
| `[user]` | Only the user can confirm it. Ask; it cannot be recorded |

```bash
python3 scripts/area_checklist.py --manifest <area>/ontology-area.yaml --record aliases --result "Compared 40 names; 2 aliases proposed to the owner"
```

- **Evidence, not a promise.** Say what was checked and what was found, including problems. Never record a check you did not do.
- **Results expire.** Each one is tied to the files it was based on. When they change, the item opens again.
- Results are kept in `checklist.json` in the area, with the date, so the next session can carry on. They are not approvals and never replace a person's review.
- Show the user the open items and agree which to do.

For an area without a design, add one from what is already there. Take the knowledge from `sources.yaml` and the search settings from the vector files. Ask only for what is missing.

## Test questions

Include at least one question the area answers and one it does not know.

| `expect` | Checked how |
|---|---|
| `answered`, with `finds` | `test` searches the claims and fails if a listed claim or concept ID is not returned |
| `answered` without `finds`, `not_known`, `out_of_scope` | Listed for you to ask and judge |

```bash
python3 scripts/area_design.py test --manifest <area>/ontology-area.yaml
```

A pass means search still finds the evidence. It does not mean the answer is right: check answers with `querying-ontologies` → references/checking-answers.md.
