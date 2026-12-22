# Searching claims

## Choose a search

| Goal | Command options | What to expect |
|---|---|---|
| Answer a question or check for a duplicate | `--op ask --query "$question"` | Checks saved questions first. An exact answer that passes checks can skip claim search. Otherwise returns a hybrid claim search. |
| Find supporting claims even when a saved answer exists | `--op search --strategy hybrid --query "$question"` | Searches visible, active claims across concepts. |
| Reproduce a keyword result without embeddings | `--op search --query "$question"` | Keyword search remains the default for direct claim search. |
| Diagnose semantic coverage | `--op search --strategy semantic --query "$question"` | Requires a compatible local index. An unavailable index returns an error. |
| Look up one concept or follow a dependency | `--id "$concept_id"` or `--op trace-impact --id "$concept_id"` | Resolve ambiguous identities before tracing relationships. |

Run from the querying skill folder with the active manifest. For example, to compare an exact phrase with a paraphrase, use the following command.

```sh
python3 scripts/query_ontology.py --manifest "$manifest" --op search --strategy hybrid \
  --query 'Who can grant "supervisor approval"?' --also 'authorization to close a case' \
  --max-assertions 15 --json
```

## How ranking works

1. Keyword search prioritizes exact claim IDs, then complete double-quoted phrases within a single label, alias, value or evidence field. Case and whitespace are normalized. Multiple quoted phrases must each match a field for priority. The `exact_phrase` flag marks these hits. Unquoted terms and adjacent word pairs contribute to BM25.
2. Semantic search compares local embeddings of the question and claim passages. Hybrid alternates keyword and semantic results while preserving exact priorities. Quotes boost matches. They do not exclude other leads. A phrase match alone never authorizes saved-answer reuse.
3. Each `--also` wording runs independently. The command interleaves and deduplicates results into one capped list. For per-wording ranks or a strict comparison run separate searches. Try one or two targeted rewrites only when needed. Retain scope, negation, dates and exceptions.

## Check before answering

- Stop on `stale_visibility`. Do not open cached answers, other indexes or raw sources to bypass it. Request validation and re-export.
- Inspect `strategy` and `fallback_reason` in the search result, under `claims` for an ask. Hybrid may use keywords alone. Saved-question matching reports its own fallback. See [embedding setup](embeddings.md).
- Use `keyword_rank` and `semantic_rank` to investigate a result. Neither is confidence. Check `truncated` and `same_evidence_ids` before concluding a fact is absent. Inspect disputes, conflicting claims and stale citations. Follow human decisions on the relevant concept.
- Confirm each fact against an authorized source revision and locator. Cite the claim ID. Report unknowns explicitly. For educational definitions, use the [learning cards](embeddings.md#learning-questions) separately. Never cite a learning or saved-question ID as an assertion.
- Follow [answering questions](answering-knowledge-questions.md) for reuse decisions and [saving answers](caching-answers.md) only on request.
