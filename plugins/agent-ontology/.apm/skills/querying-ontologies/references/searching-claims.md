# Searching claims

Use claim search for a plain-language question. It ranks every visible claim in the area. A `--query` lookup returns the claims of one concept, so it suits a name you already know.

## Steps

1. Search with the question as asked.
2. Search again with two or three short rewordings: the technical term, the opposite option, the setting or policy name. In the pilot this helped more than changing the ranking method.
3. Read the best results of **each** search. Do not keep only claims that appear in several.
4. Check the cited source at its revision before stating a fact. A high rank is a lead, not proof.
5. Follow links with `--op trace-impact` when the question is about dependencies.
6. If a part is still unsupported, look in `sources.yaml` for a registered source that covers it and read that source. Then report what is missing.

```bash
python3 scripts/query_ontology.py --manifest "$manifest" --op search --query "$question" --max-assertions 15 --json
```

## Reading the results

| Field | Meaning |
|---|---|
| `keyword_rank`, `semantic_rank` | Position in each list. Absent means that list did not find it. |
| `same_evidence_ids` | Other claims resting on the same excerpt, shown once. |
| `disputed`, `conflicts` | Report both sides. |
| `has_human_override` | A person has ruled on this concept. Look it up with `--id` and lead with that decision. |
| `strategy`, `fallback_reason` | What actually ran. Say so if semantic search was asked for but did not run. |

Claims replaced by an override are left out. `stale_visibility` means no evidence may be used until the area is exported again.

## Optional: semantic and hybrid search

Keyword search is the default and needs nothing extra. `--strategy hybrid` alternates keyword results with results that are close in meaning. Try it when the user's words differ from the area's words and rewording has not helped.

It needs a one-time setup. Ask the user first, because it installs packages and downloads a public model of about 65 MB:

```bash
pip install -r requirements-semantic.txt
python3 scripts/semantic_index.py --manifest "$manifest" --download-model
```

- **No second command to remember.** Once the index exists, exporting the area with `publishing-ontologies` refreshes it. Unchanged claims keep their vectors, so only new or edited claims are embedded. The export prints `search_index: refreshed`, or why it was not.
- Questions and claims are embedded on this machine and are not sent anywhere.
- The packages need a Python version that `onnxruntime` supports. In December 2026 that excluded 3.15; 3.13 was tested.
- The index goes to `<area>/outputs/search/` and ignores itself in git. It contains no claim text, but it is derived from claims, so handle it at the area's classification and do not publish it.
- An unrelated question can still return weak matches. If none of them answers it, say the area does not cover it.
- To stop using it, delete `<area>/outputs/search/`.
- If the claims, their visibility or the model change, the index is refused and hybrid falls back to keyword search.
