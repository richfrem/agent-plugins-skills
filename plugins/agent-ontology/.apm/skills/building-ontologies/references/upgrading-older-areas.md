# Upgrading an area built with an older version

Use this when an area still works but was built before the three-skill split, or when its report mixes old and new page styles. The upgrade changes how the knowledge is presented. It does not re-read sources or change claims.

For skill paths and installation, do [migrating-from-agent-memory.md](migrating-from-agent-memory.md) first. For changed sources, use [refreshing-knowledge.md](refreshing-knowledge.md) as a separate job.

## Contents
- [What changes](#what-changes) • [1. Prepare](#1-prepare) • [2. Regenerate](#2-regenerate) • [3. Fix labels](#3-fix-labels) • [4. Move saved questions](#4-move-saved-questions) • [5. Check](#5-check) • [6. Report](#6-report)

## What changes

| In the older area | After the upgrade |
|---|---|
| `ontology.yaml`, `sources.yaml`, `assertions.json`, `overrides.json` | Unchanged |
| The graph and report named in `ontology-area.yaml` | Same paths, regenerated |
| No `node-kinds.json` | Created by `finalize` |
| `titles.json` missing or short | Extended by `finalize`; existing labels can change, so review the diff |
| `qa_catalogue.json` | Moved to `answers.json` |
| Competency questions with no saved answer | Answered in `answers.json` |
| No `design` in `ontology-area.yaml` | Added with the owner, if they want it ([area-design.md](area-design.md#update-an-area)) |
| `ontology-area.yaml` | New `overview.sections` for the main page; `viewer.family_labels`; outdated text in `overview` |
| Commands and runbooks naming the old skill | Point to building, querying or publishing |

## 1. Prepare

1. Work on a branch of the project that owns the area, starting from its latest main branch.
2. Check that all three skills are installed from the same release. An old installed copy produces an old page.
3. Copy the whole area to a scratch folder. This is the baseline for step 5.
4. Record the baseline's node, edge and conflict counts and its `summary.export_fingerprint`.
5. `finalize` writes audit reports to the area's `scratch/` folder, which ignores itself in Git and can be deleted.
6. Search the project for the old skill path and script commands: agent instructions, slash commands, runbooks and CI.

## 2. Regenerate

From the building-ontologies directory:

```sh
python3 scripts/validate_ontology.py "$area/ontology.yaml"
python3 scripts/check_sensitivity.py --area-dir "$area"
python3 scripts/workflow_gate.py finalize --manifest "$area/ontology-area.yaml" --no-wave
```

`--no-wave` is for this case: no new sources are being ingested. Fix validation errors before going on. Keep the output paths, because people may have links to the report.

## 3. Fix labels

- Read the `titles.json` diff. Look for broken acronyms and for old labels that changed. Correct them in `titles.json`.
- Read the counts in `node-kinds.json`. If a kind is wrong for one concept, correct it and add the ID to `locked`. If a whole group is wrong, add a rule to the `kinds` block in the manifest.
- Older areas often set `viewer.family_labels` for `resource`, `capability` and `policy` only. Concepts now also appear as `application`, `rule`, `function` and others. Add labels for those, or the page falls back to generic words.
Run `finalize` again after these edits.

**Main page.** Older areas have no `overview.sections`, so their Overview shows only counts, review status and findings. After step 4, write the sections from the saved answers, using the format in report-viewer.md (`publishing-ontologies` → references/report-viewer.md#main-page-content). Remove typed counts. Check each existing finding against current claims, because an "unresolved" card may since have been answered.

## 4. Move saved questions

A leftover `qa_catalogue.json` is the usual cause of a page that looks half old. The exporter still reads it and shows its entries as old-style cards beside the new list.

Map each entry to `publishing-ontologies` → assets/answers.schema.json:

| `qa_catalogue.json` | `answers.json` |
|---|---|
| `id`, `question` | Same |
| `answer` | `summary`, plus `table`, `bullets` or `sections` if that reads better |
| `citations` | `claim_ids`; confirm each one exists in `assertions.json` |
| `open_gaps` (a list) | `gap_note` (one text; join the items) |
| `asked_on` | `generated_on` |
| (none) | `status: "llm_generated"`, `generated_by`, `export_fingerprint` |

- Move the wording as it is. Rewrite an answer only after checking it against the evidence again.
- Set the current fingerprint only on answers you have checked. Otherwise leave it out or keep the old one.
- Never mark an entry `validated`. Only a person does that.
- Once every entry is moved and compared, ask the owner before deleting `qa_catalogue.json`. Until it is gone, the old cards stay.

Then answer each competency question, using its exact text and its `cq_id`. Follow `querying-ontologies` → references/caching-answers.md, including its checks. Export again so the page picks up the answers.

## 5. Check

Compare with the baseline. The JSON will not be byte-identical, because labels and kinds changed.

- [ ] Node IDs, edges, conflicts and claims match the baseline
- [ ] `export_fingerprint` matches; a difference means the name, version, classification ceiling or an ID changed
- [ ] `ontology.yaml`, `sources.yaml`, `assertions.json` and `overrides.json` have no diff
- [ ] Human decisions and overrides are all still there
- [ ] Every old question is in `answers.json`, and `qa_catalogue` is empty in the graph once the old file is removed
- [ ] The cache checks in `caching-answers.md` pass
- [ ] The Overview has its narrative sections, and every finding opens current evidence
- [ ] Every tab opens in a browser, with no old cards, generic type names or console errors
- [ ] The project's updated commands run as written

## 6. Report

Run `area_checklist.py` first and deal with or report each open item ([area-design.md](area-design.md#update-an-area)).

Tell the owner what changed, what stayed the same and where the report is. State these separately:

- **Source age.** A regenerated page can still describe old sources. List the sources that changed since their recorded revision, and those you could not check. Agree the scope before refreshing any.
- **Review.** Saved answers stay `llm_generated` until a person validates them.

Commit only when asked.
