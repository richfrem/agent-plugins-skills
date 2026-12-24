# Training datasets

Export approved question and answer examples as chat JSONL for fine-tuning. This is separate from the RDF, SQL and viewer outputs and never changes them.

## Contents

[When to use it](#when-to-use-it) · [Workflow](#workflow) · [Selection file](#selection-file) · [What is left out](#what-is-left-out) · [Split](#split) · [Output](#output) · [Limits](#limits)

## When to use it

Use it to teach a model **how to answer from supplied evidence**: cite it, state versions and conditions, and say when it is not enough. Keep facts that change in the ontology and retrieve them at question time. Do not turn every relationship into a training row, and treat a saved or generated answer as a draft until a person approves it.

## Workflow

1. If audience, classification or evidence rights are not settled, run the [publication interview](sharing/README.md#publication-interview).
2. Run `../building-ontologies/scripts/check_sensitivity.py` on the area.
3. Write the selection file. Get each example's digest and have a person review the example:

   ```sh
   python3 scripts/export_training_data.py digest "$area" "$selection"
   ```

4. The reviewer records `outcome`, `by`, `on` and that `digest` in `review`. An agent never fills in an approval on its own.
5. Build into a new folder outside the area's report folder, then verify it:

   ```sh
   python3 scripts/export_training_data.py build "$area" "$selection" "$destination"
   python3 scripts/export_training_data.py verify "$destination"
   ```

6. Read `exclusions.json`. Use `--strict` to exit 1 when anything was excluded; the folder is still written.
7. Hand the folder to `fine-tuning-language-models`, which checks the rows and the manifest again. Moving the data to a cloud GPU or a Hub needs separate approval.

[assets/training-selection.example.json](../assets/training-selection.example.json) works with the bundled `forms-signature-trace` area.

## Selection file

| Field | Meaning |
|---|---|
| `version` | `1` |
| `destination` | `local`, the only supported value |
| `classification` | Ceiling for everything exported: `public`, `internal` or `restricted` |
| `approved_by` | Who approved this export |
| `system` | Optional system message for every row |
| `split` | Optional `by` (`source` or `claim`), `eval_fraction` (0.2 by default) and `seed` |
| `examples` | The list below |

| Example field | Meaning |
|---|---|
| `id` | Unique and safe to show |
| `kind` | `grounded` (answered by the evidence), `qualified` (depends on a version, environment or dispute) or `abstention` (the evidence is not enough) |
| `question`, `answer` | The text to train on |
| `claims` | Claim ids. Their excerpts become the evidence in the question, numbered in this order. An abstention cites the evidence that falls short |
| `classification` | Of this example, no lower than its evidence |
| `generated_by` | `human` or `llm` |
| `group` | Optional scenario name; examples with the same name stay together in the split |
| `split` | Optional `train` or `eval`, to keep an earlier split when adding examples |
| `review` | `outcome` (`validated` or `corrected`), `by`, `on` and `digest` |

## What is left out

One bad example does not stop the export. Each exclusion lists every reason:

| Reason | Fix |
|---|---|
| `not_approved` | Record a human review |
| `changed_since_review` | The example, a cited claim or the system message changed: review it again |
| `unknown_claim`, `unreviewed_claim`, `stale_evidence`, `superseded_claim` | Correct the claim in `building-ontologies`, or cite another |
| `undisclosed_dispute` | Cite both sides, and let the answer say they disagree |
| `missing_excerpt` | Add the quote to the claim |
| `restricted_evidence`, `above_ceiling`, `sensitive_text` | Remove the material, or get authority for a higher ceiling |
| `duplicate_row`, `malformed_example` | Remove or repair the example |

Exclusions that could disclose something give only the position in the list.

## Split

Whole groups go to one side, so held-out questions test something new. Examples are related when they share a claim, an excerpt, a `group`, a nearly identical question or, by default, a source. An area with few sources may form a single group, and the export then stops. Add examples from other sources, or accept shared sources with `"by": "claim"`.

The same selection and area always give the same files. Adding examples can move groups; pin `split` to prevent that.

## Output

| File | Content |
|---|---|
| `train.jsonl`, `eval.jsonl` | `{"messages": [...]}` rows, nothing else |
| `provenance.jsonl` | Per row: example, claims, source revisions, review, classification, group and row hash |
| `exclusions.json` | What was left out and why |
| `manifest.json` | Versions, classification, snapshot and selection hashes, split settings, counts and file hashes |

Handle the whole folder, and any model trained on it, at the manifest's classification. Provenance names reviewers and sources: share it only with people cleared for the area.

## Limits

- The near-duplicate check compares words, not meaning. Use `group` for paraphrases.
- The sensitivity check finds patterns and restricted names. A person must still read the text.
- `verify` finds changes and overlap. It cannot prove who approved something.
