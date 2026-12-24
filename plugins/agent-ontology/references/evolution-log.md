# agent-ontology evolution log

## 2026-12-23: training data from approved examples

- **Need:** projects wanted fine-tuning data from an ontology. Turning claims or generated answers straight into rows would train on unreviewed, stale or restricted material, and random splits would put the same evidence in training and evaluation.
- **Change:** `export_training_data.py` exports only examples a person approved. The approval is tied to a digest of the example and its claims, so later changes need a new review. Related examples stay on one side of the split, and every exclusion is listed with its reasons.
- **Kept:** the graph, viewer and exchange outputs are unchanged. The rows follow the contract of `fine-tuning-language-models`; the two plugins share only files.

## 2026-12-22: lessons from refreshing a large area in a Git worktree

An area with several hundred sources was refreshed in full, with cheap readers, a separate reviewer and new search indexes.

| Friction seen | Change |
|---|---|
| In a worktree every saved quote was reported missing, because the folder has another name than the repository | `repository_name` uses the main checkout's name wherever a locator is written or read |
| Sources in other repositories were counted as lost quotes | `check-quotes` lists them apart (`source_elsewhere`), and the checklist says how many were not checked |
| Changed sources had to be compared one at a time, and files added since were invisible | `workspace.py compare-sources` sorts all sources and lists never-read files by folder |
| `merge` registered sources as public unless told otherwise | The default is `internal` |
| Readers picked a rarely used twin of a common name | `node_ids.txt` shows how many claims use each name |
| `twins` listed the whole area, nearly all false alarms | It shows only groups with a new name; `--all` shows the rest |
| `rename` stopped on a half-written file after changing others, and left old descriptions behind | It reads every file first, names the broken one, changes nothing, and moves descriptions too |
| Readers called a project's own decisions policy | The prompt has a rule for decision records |
| Cheap readers got a third of the links in a Terraform file wrong | The guide asks for a stronger reader for code |
| A reviewer could not list a folder | The review guide asks for exact file names |
| Titles took names apart ("V Net", "I Ds", "On401") | `suggest_titles.py` keeps known names and plural codes whole and sets status codes apart |
| One long silent setup command was interrupted and left half a setup | The refresh guide asks for small visible steps and says to resume from what exists |

## 2026-12-22: one design file and schema for a whole area

- **Cause:** the plan for an area was spread over several files and the chat. Nothing listed its knowledge, search, skills and test questions together, so updating an area meant following several guides by hand.
- **Fix:** an optional `design` block in `ontology-area.yaml`, a schema for the whole file, three starters and `area_design.py` to check, draw and test it. `finalize` stops when a design has a problem. Areas without one are unaffected.
- **Kept:** the design lists what to read, not what the ontology will say. The analysis of domains, names, aliases and relationships is still done from the sources.
- **One checklist:** reminders were spread over many guides. `area_checklist.py` prints them all in working order, ticks what a script can check, and always shows the items that need judgement. The three skills and `finalize` point to it.
- **Evidence, not promises:** an item that needs judgement is ticked only with a recorded result. The result is tied to the files it was based on and expires when they change. Decisions that belong to the user cannot be recorded by an agent. The idea comes from the skill-simulation protocol: a ticked box is not proof, and an old check must not vouch for new files.
- **Borrowed from:** another skill that builds everything from one checked design file and shows a diagram for approval first.

## 2026-12-22: Checking saved answers, tested on real questions

A cheap worker checked each saved answer with one shared prompt: one answer first, then two batches, with the prompt fixed between batches. Every saved answer needed a correction. A new question was then answered with the finished process.

| Friction seen | Change |
|---|---|
| No process for checking an answer | `checking-answers.md`, `answer-review-prompt.md` and `saved_answers.py review-prompt` |
| New facts from a registered file had to be edited into JSON by hand | `ingest_claims.py merge --source-id` |
| `rename` merged claims it had not touched, and one lost its ID | It now merges only claims the rename changed |
| Nothing showed whether saved quotes still match their files | `ingest_claims.py check-quotes` |
| A claim said the opposite of its quote, and workers proposed too many claims | The prompt asks for a true sentence, shows a good and a bad example, and allows at most three |
| Facts came from model training, with no source | Every fact needs a claim, a file or an opened outside source |
| "Stale graph" did not say what had changed | The warning names the newer inputs |
| Guides disagreed on claim review and on where to start with documents; the federation command named the wrong inputs | Guides aligned with each other and with the code |
| The prompt copied from the report told agents to edit `answers.json` by hand | It is shorter and points to the skill's steps |
| An answer about another skill had no claims, because that skill was not a registered source | Its guides and selection script are now sources and are in the file search list; the answer cites them |
| A relative `--repo-root` saved `..` as the repository name, so the file could not be opened later | Merge saves the folder's real name, and a test covers it |
| The report kept showing old answers | The saving checklist ends with regenerating it |

## 2026-12-22: the self-model lagged behind the plugin, and source files were not searchable

- **Cause:** claims were not refreshed after new features merged. The search indexes held claims and saved questions, and nothing said that the source files themselves were not included.
- **Fix:** added ten quoted claims for the new features and moved changed sources to the current revision. Older claims on those sources are now marked for re-review. The guides now offer full-text search of the sources through `managing-vector-db`, with its file list in the area folder.
- **Lesson:** ask which files should be searchable while setting up an area, and save the answer beside it.

## 2026-12-22: examples and exporter now follow the area layout

- **Cause:** example areas name their own paths, so copies kept creating the old folder. The exporter wrote nothing and reported success when an area named no outputs.
- **Fix:** both examples write to `report/`, and the closure example names its real location. The exporter now fails and says what to set when it has nowhere to write.
- **Contract test:** expects `report/` for the closure example and still checks that an older area keeps its own paths.

## 2026-12-22: removed the old self-hosting report

- **Cause:** a report from a one-time test run sat among the maintained ontology files and pointed at temporary paths that no longer apply.
- **Fix:** deleted the report and its README link. Test-run reports do not belong in an ontology area.

## 2026-12-22: stale graph could return evidence that was no longer visible

- **Cause:** the query took its visible set from the exported graph. When a source was later reclassified or removed, the registry update was skipped but the graph record stayed. The only signal was a timestamp warning.
- **Fix:** both query entry points now compare the graph's sources with the current registry and export ceiling, and return `stale_visibility` with no evidence when a source is above the ceiling, missing or unverifiable.
- **Lesson:** a freshness warning is not an access control. Check visibility against current records before any search or ranking.
- **Test fixtures:** a fixture graph must list the same sources as its `sources.yaml`.
- **Still open:** `answers.json` and already generated HTML can keep text from a source that was reclassified later.

## 2026-12-22: claims were only reachable through one concept

- **Cause:** lookup ranks concepts and returns claims for the top one, so broad questions missed relevant claims.
- **Fix:** `--op search` ranks every visible claim with keyword ranking (BM25, standard library only) after the same visibility check.
- **Still open:** no meaning-based matching; common words in a question can outrank the subject. Measure misses before adding embeddings.

## 2026-12-22: optional semantic and hybrid claim search

- **Added:** `--strategy semantic|hybrid`, a local vector index and pinned optional requirements. Keyword search stays the default.
- **Pilot:** one area, 6 questions, 34 needed facts, 15 results. Hybrid found more facts than keyword search from a single question. After two rewordings the two were level. Small sample, tuned and measured on the same questions.
- **Lesson:** rewording a question helped more than changing the ranking method.
- **Lesson:** reciprocal rank fusion buried claims that were strong in only one list. Alternating between lists did better here.
- **Still open:** test on fresh questions with a human judge, and score written answers, before changing the default.

## 2026-12-22: semantic index lifecycle, tested on the plugin's own ontology first

- **Added:** export refreshes an existing index; unchanged claims reuse their vectors; an existing `.gitignore` is kept.
- **Why reuse was needed:** a full build of about 6,400 claims took about a minute on several cores, too much to repeat on every export.
- **Pilot, 41 claims, 10 fresh questions:** answers scored 3.5 with keyword search, 7.5 with hybrid, 9 with hybrid and rewordings. On a 6,400-claim area, written answers scored the same with keyword and hybrid; rewording was what helped. One AI judge, small samples. Keyword stays the default.
- **Fusion:** reciprocal rank fusion and alternating were close on fresh questions (alternating 8, RRF 7 of 22; 16 and 14 with rewordings; equal on the small area). Kept alternating. Exact IDs come first in both.
- **Cut-off:** 0.63, tuned on one large area, dropped half the right answers in a small one. Now 0.55.
- **Lesson:** search cannot find what was never recorded. Three questions answered in the plugin's own references had no claim in its ontology.
- **Still open:** `export_fingerprint` does not change when claim text changes, and answers cached from a source that is later restricted stay in the HTML.

### Known failing publishing tests (not caused by this work)

| Test | Cause | Proposed fix |
|---|---|---|
| `test_first_page_has_one_h1_and_safe_links` | Outdated count. `overview.js` now builds three tabs, each with its own heading; only one tab shows at a time. | Check one heading per tab |
| `test_tabs_aria_valid` | Outdated count. The page has 7 tabs and 7 matching panels; the test expects 6. | Compare tabs with panels instead of a fixed number |
| `test_meta_mermaid_in_sync_and_preview_ignored` | Real gap. The root `.gitignore` still names the old `building-ontologies/outputs/` folder, so the generated page in `publishing-ontologies/outputs/` could be committed. | Add the new folder to `.gitignore` |

CI does not run this plugin's skill tests, so these went unnoticed.

## 2026-12-22: saved answers could carry hidden evidence into the HTML

- **Cause:** the exporter filtered sources and claims by classification but embedded every entry of `answers.json`.
- **Fix:** an answer that cites a claim missing from the export is withheld and reported as `answers_withheld`. In a reduced export, answers with no citations are withheld too.
- **Limits:** the exporter cannot judge wording, so a person still reads answers before a release. Copies already shared are not changed.

## 2026-12-22: saved questions were matched by reading, with no check that they still held

- **Added:** `--op ask` compares a new question with the saved ones by exact wording, keywords, phrases and meaning, checks the closest three, then searches claims. `saved_answers.py save` stores an answer and updates `questions.npz` only.
- **Pilot, 17 saved questions, 34 rewordings written by another model:** the right question was in the top three for 26 with words alone and for 34 with embeddings. It came first for 18 and 25.
- **Lesson:** similarity cannot decide that two questions are the same. Near-misses scored a median of 0.81 and true rewordings 0.77. The script marks only identical wording as the same; the agent confirms the rest.
- **Fix:** `export_fingerprint` misses changed claim text, so saved answers now carry an `evidence_digest` of the claims they cite. Older answers without one go to review.
- **Lesson:** a script that saves one entry must not rewrite the others. The first version changed character escaping across the whole file.
- **Confirmation prompt:** on the same 34 rewordings and 34 near-misses, a small model using the prompt sorted all 68 correctly. The same model family wrote the questions, so treat this as an optimistic result.

## 2026-12-22: source ingestion and educational coverage
- Existing indented source lists broke after an unindented append. Preview and merge now parse the prospective registry before writing.
- Native claims and saved questions missed explanatory material. Added opt-in publication of common cards and a separate verified learning handoff. No learning text becomes claim evidence.
- Installed copies could not resolve source-tree and sibling documentation links. Named the owning skills and relative resources without editing installed copies.
- Prioritize complete quoted phrases in saved-question and claim retrieval. Clarify hybrid search defaults, independent source review, and publication exclusions. Keep educational evidence separate and retain generated answer status.

## 2026-12-22: punctuation hid exact IDs and quoted phrases
- **Cause:** search compared whole words, so `ASN-1?` was not the claim ID, and `"closure policy."` kept its full stop as part of the phrase.
- **Fix:** sentence punctuation around an ID or a quoted phrase is dropped before matching. Marks inside the text, such as `C++`, are kept.
- **Lesson:** test search with text as people type it, including quotes, brackets and question marks.
- **Cleanup:** five older scripts gained type hints and docstrings with no behaviour change. The generated preview's new folder is now git-ignored, which fixes `test_meta_mermaid_in_sync_and_preview_ignored`.

## 2026-12-22: contract tests failed the conventions check
- **Cause:** `test_public_contract.py` and `strict_reader.py` lacked headers, type hints and docstrings. Agents may not edit protected tests, so the failure stayed.
- **Fix:** added them with the owner's approval. A syntax-tree comparison confirmed the test logic is unchanged.

## 2026-12-22: outdated counts in two publishing tests
- **Cause:** the tests used fixed numbers of tabs and headings, and the page later gained tabs. The failing heading count also hid a second failure: a code comment contained the banned word `innerHTML`.
- **Fix:** with the owner's approval, the tests now check that each tab matches its panel and has one main heading. The comment was reworded; the `innerHTML` check is unchanged.
- **Lesson:** test the relationship, not a fixed count. After fixing one failed assertion, run the test again, because later assertions had not run.

## 2026-12-22: one folder per purpose

- **Problem:** `outputs/` mixed the shareable report with private search files, trial copies and backups. A second learning index added more files for a few short cards.
- **Fix:** an area now has three parts. The top level holds the files people maintain. `report/` holds the generated graph and page. `search-index/` holds local search files and ignores itself in git. The learning index is removed; agents read the cards from the graph.
- **Migration:** areas that name their own graph and report paths keep working. Move `outputs/search/*.npz` to `search-index/`, or build them again.
- **Changed checks:** only the expected paths in tests of the defaults.
- **Lesson:** group files by purpose, not by the tool that made them, and do not index something small enough to read.

## 2026-12-22: review every file against the new layout

- **Problem:** eight parallel reviewers read all the skill files. Ten scripts opened fixed file names, so an area that renames its files in the manifest was partly ignored. One audit still used the old default graph path. Several guides named old tabs, paths and test folders.
- **Fix:** scripts find area files with one helper, `workspace.area_file`. `scratch/` now ignores itself in git. The guides match the scripts.
- **Lesson:** when a manifest can name a file, never open it by a fixed name.

## 2026-12-22: keep records in history/

- **Problem:** imports and bulk changes saved ledgers, proposals and snapshots beside the maintained files. A large area had more than 40 of them.
- **Fix:** new records go in `history/`. Records an older version left at the top are still found and updated there, so no area needs moving.
- **Changed checks:** four tests expect the new folder.

### 2026-12-23 — Reuse independent claim reviews

Repeated ingestion could dispatch reviewers for the same extraction because saved verdicts had no input binding. The building-ontologies skill now pins the source, extraction and review rubric before dispatch and checks a timestamped receipt before assigning a repeat review. Assertion ingestion records creation and update dates, and validation accepts undated legacy records.

### 2026-12-23 — Verify quotes in review findings

A review round returned source quotes with punctuation and Markdown differences. The review receipt tool now rejects nonverbatim finding quotes and reports the claim index before recording or reusing a receipt.
