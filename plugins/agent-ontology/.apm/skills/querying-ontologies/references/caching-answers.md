# Saving answers in answers.json

Use this when the user wants an answer saved to the report, or pastes a prompt from **Ask & explore** in a mode that saves the answer. For a plain question, answer in chat and save nothing.

## Checklist

Do all of these each time an answer is added or changed. For everything else an area needs, run the full checklist (`building-ontologies` → scripts/area_checklist.py):

- [ ] Every fact has a source, and the answer was checked ([checking-answers.md](checking-answers.md)).
- [ ] It was saved with `saved_answers.py save`. This writes `answers.json` and updates the question vectors.
- [ ] The save output says `question_index: refreshed`. If not, tell the user that search uses words only.
- [ ] The HTML report was regenerated with `publishing-ontologies`. The page holds its own copy of the answers and shows old ones until then. After several answers, do this once at the end.
- [ ] The new or changed answer appears in the page. Ask the user to use **Reload report**.

## What you may change

Only `<area>/answers.json`, and the HTML regenerated from it. Keep `ontology.yaml`, `sources.yaml`, `assertions.json` and `overrides.json` read-only. If the question needs new evidence, record the gap and hand it to `building-ontologies`.

## 1. Look for an existing answer

Run `--op ask` ([how to read it](answering-knowledge-questions.md)). It compares the question with every saved one by exact wording, keywords, phrases and, when set up, meaning. Judge the candidates with [answer-reuse-prompt.md](../assets/answer-reuse-prompt.md). Also check the competency questions in `ontology.yaml`.

- **Validated entry:** never overwrite it. If it looks wrong, tell the user.
- **Same question, still sound:** reuse it and state its status.
- **Same question, out of date:** update that entry and keep its `id`.
- **New question:** add an entry with a new, unique `id`. Set `cq_id` only for a competency question.

**"Current" is a weak signal.** `export_fingerprint` covers the ontology name, version, classification ceiling and the node and edge IDs. It does not cover claim text, evidence, review status, conflicts or overrides. `evidence_digest` does, for the claims an answer cites. Answers saved before it existed are always sent to review: open their `claim_ids` and check that they still support the answer.

## 2. Gather evidence

- Inspect the hybrid claims returned by `--op ask`. If a fact is missing, try a quoted phrase or a focused rewording ([searching-claims.md](searching-claims.md)). Use a short `--query` lookup for a named concept.
- Try the area's own words and common synonyms before reporting a gap.
- Do not rely on `--cq` alone. Claims are often tagged unevenly, so relevant evidence can sit under another question or none. Search by topic too.
- If the packet looks cut off, raise `--max-assertions`. The separate concept lookup also supports `--max-relationships`.
- Look for conflicts and overrides on every concept you cite.

## 3. Write the entry

Follow `publishing-ontologies` → assets/answers.schema.json. Plain text only.

- Start `summary` with the direct answer. Use `table`, `bullets` or `sections` only where they help.
- List in `claim_ids` only claims that support what you wrote.
- Say whether something is required by policy, set in configuration or observed. A design document does not prove that something is running.
- If the ontology answers only part of the question, say which part. Put the rest in `gap_note`, with the source that would close it.
- Every fact needs a source: a claim, a file, or, for general knowledge, an outside source you opened. A model's training is not a source, and a title or link from memory is not a citation. Put general knowledge in a section headed "General background, not from this ontology", with the title, link and date read. If you cannot open a source, leave the fact out and name it in `gap_note`.
- Leave out `status`, `export_fingerprint` and `evidence_digest`. The save script writes them.

Put the entry in a JSON file outside the area and save it:

```bash
python3 scripts/saved_answers.py save --manifest "$manifest" --entry "$entry_file"
```

An existing `id` updates that entry. The script refuses missing or unknown fields, claims that are hidden or replaced, a duplicate question under another `id`, and any change to a validated answer. It then updates the question embeddings and leaves the claim embeddings alone. Saving stamps the evidence as checked, so never save an old answer again without checking its claims.

## 4. Check it

The save script checks the entry it saves. The exporter does not validate this file against the schema. It does withhold from the HTML any answer that cites a claim missing from the export, and lists it under `answers_withheld`. In a reduced export it also withholds answers with no `claim_ids`. It cannot tell whether the wording itself gives something away. Before exporting:

1. Read each answer for restricted or personal detail that its cited claims do not cover.
2. If the file was edited by hand, run this check. It needs no extra packages:

```sh
python3 - "$area" <<'PY'
import json, pathlib, sys
area = pathlib.Path(sys.argv[1])
load = lambda name: json.loads((area / name).read_text(encoding="utf-8"))
raw = load("assertions.json")
known = {c["id"] for c in (raw["assertions"] if isinstance(raw, dict) else raw)}
answers = load("answers.json")["answers"]
ids = [a.get("id") for a in answers]
problems = [f"duplicate id: {i}" for i in sorted({str(i) for i in ids if ids.count(i) > 1})]
for a in answers:
    problems += [f"{a.get('id')}: missing {k}" for k in ("id", "question", "summary", "status") if not a.get(k)]
    problems += [f"{a.get('id')}: unknown claim {c}" for c in a.get("claim_ids", []) if c not in known]
print("\n".join(problems) or f"{len(answers)} answers OK")
sys.exit(bool(problems))
PY
```

This checks required fields and claim IDs, not the full schema. If `jsonschema` is available, validate against the schema as well.

## 5. Regenerate and confirm

Use `publishing-ontologies` to regenerate the same HTML file the user is viewing, with the same classification options as before. `answers.json` must sit beside `ontology-area.yaml`; the exporter ignores a different path in the manifest.

Then confirm that:
- the new question appears once, with its table, gaps and claim links
- the graph JSON has no change caused by the answer
- no other answer changed

Tell the user the answer, its gaps and where it was saved. Ask them to use **Reload report**.
