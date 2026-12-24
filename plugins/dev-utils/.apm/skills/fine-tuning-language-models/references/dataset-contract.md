# Dataset contract, version 1

Any producer can write this format, and `scripts/chat_dataset.py` checks it. Producer and trainer share only files.

## Rows

UTF-8 text, one JSON object per line:

```json
{"messages": [{"role": "system", "content": "..."}, {"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}]}
```

- `messages` is a non-empty list. Each message has exactly `role` and `content`.
- `role` is `system`, `user` or `assistant`. `content` is non-empty text.
- An optional system message comes first. User and assistant turns then alternate, ending with the assistant. Many chat templates reject any other order.
- Other top-level keys are ignored. Keep provenance in a separate file.
- The model's tokenizer applies its own chat template. Never put template markers in `content`.
- Tool calls and images are outside version 1.

Write rows with ASCII escapes (`ensure_ascii=True` in Python). Readers that split on Unicode line separators then stay safe.

## Held-out data

The evaluation file uses the same format. Validation fails when it shares a row or a question with the training file. Only exact matches are found, ignoring case and spacing; near-duplicates and shared sources are the producer's job.

## Manifest (optional)

A JSON file next to the data. The trainer reads two fields and ignores the rest:

```json
{"classification": "internal", "files": {"train.jsonl": "<sha256>", "eval.jsonl": "<sha256>"}}
```

`classification` is `public`, `internal` or `restricted`. The hashes must match the files used. If the config also states a classification, the stricter one applies. It is copied to `run-manifest.json` with the outputs.

## Reports

Problems give a line number and a reason, never message text, so a report can be shared without exposing data. Duplicate rows are counted but allowed. At most 50 problems are listed; `problem_count` is the total.
