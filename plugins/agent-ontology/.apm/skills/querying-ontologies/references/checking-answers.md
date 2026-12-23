# Checking answers

**Never start checking saved answers without asking.** Say how many are out of date and let the user choose all, some or none. A skip is recorded in the area checklist (`building-ontologies` → references/full-cycle.md).

Use this to check saved answers, or to check a new answer before the user relies on it. Use the scripts named here. Do not write one-off scripts for these steps.

## 1. Get both searches ready

- **Claims and saved questions:** `scripts/semantic_index.py` ([embeddings.md](embeddings.md)).
- **Source files:** the `managing-vector-db` skill, if the area has a source-file index. Run its `ingest.py` first, so changed files are read again, then search with its `query.py`. Without that index, search the files listed in `sources.yaml` directly, and say so in the result.

## 2. Check one answer

Fill in the [prompt](../assets/answer-review-prompt.md). Use `--id` for a saved answer or `--question` for a new one. `--file-search` is the full `query.py` command, without the search words.

```bash
python3 scripts/saved_answers.py review-prompt --manifest "$manifest" --id "$answer_id" --repo-root "$repo" \
  --out-dir "$work/$answer_id" --file-search "python3 $vector_skill/scripts/query.py --profile source-files --limit 5"
```

Follow `prompt.md` yourself, or give it to a subagent if the user agreed to subagents. Always pick a cheap, small model for this work, whichever the host offers. The calling agent checks the result, so the worker does not need to be a strong model. If a cheap worker keeps failing in the same way, fix the prompt before trying a stronger model. The worker proposes; it changes nothing in the area.

When checking many answers, do one first, check its result and fix the prompt. Then run the rest in batches the user agreed to, one answer per worker, and fix the prompt again between batches.

## 3. Check the worker's result

Follow the list at the end of the prompt file. Reject any fact without a claim, a file or an opened outside source. A search result is a lead, not evidence: open the file.

## 4. Save

| Result | Do this |
|---|---|
| `keep` | Save the same entry again. This records the evidence you checked. |
| `update` or `new` | Save the new entry. |
| A needed fact has no claim | Add the worker's `claims-*.json` with `building-ontologies` (`ingest_claims.py merge`, with `--source-id` for a file that is already registered), then run `workflow_gate.py finalize`. Add the new claim IDs to the entry and save it. |
| The answer is `validated` | Do not save. Show the user what looks wrong. |

```bash
python3 scripts/saved_answers.py save --manifest "$manifest" --entry "$entry_file"
```

Remove `generated_on`, `status`, `export_fingerprint` and `evidence_digest` from the entry first. The script writes them, but it keeps an old `generated_on` if you leave it in, and the answer then looks older than its last check.

This also updates the question vectors. Save only answers you have checked ([caching-answers.md](caching-answers.md)).

## 5. Refresh the report

After the last answer, regenerate the page once with `publishing-ontologies`, then do the checks in [caching-answers.md](caching-answers.md#5-regenerate-and-confirm).
