# Embeddings: setup, refresh and troubleshooting

Embeddings let the skill match text by meaning. They are optional. Without them, claims and saved questions are matched by words and phrases.

A small local model (`BAAI/bge-small-en-v1.5`) makes them. A chat model cannot, and there is no prompt to write. Questions, claims and answers are not sent anywhere.

## Two indexes, kept apart

| File in `<area>/search-index/` | Holds | Used to |
|---|---|---|
| `claims.npz` | Every visible claim with its evidence | Find evidence for an answer |
| `questions.npz` | The wording of each saved question whose claims are all visible | Find a question that was already answered |

Saved answers are generated text. They never go into `claims.npz`, so an old answer cannot become evidence for a new one.

## Set up once per area

Ask the user first. This installs packages and downloads a public model of about 65 MB.

```bash
pip install -r requirements-semantic.txt
python3 scripts/semantic_index.py --manifest "$manifest" --download-model
```

The area must have been exported first. In December 2026 the packages did not support Python 3.15; 3.13 was tested. Use the same Python for later exports, or they cannot refresh the indexes.

## Refresh

| Event | What happens |
|---|---|
| An answer is saved with `saved_answers.py save` | `questions.npz` is updated. `claims.npz` is not touched. |
| The area is exported | Both are updated, if `claims.npz` exists. Only new or changed text is embedded. |
| `answers.json` is edited by hand | Nothing breaks. Missing questions are embedded in memory until the next save or export. |
| The indexes are lost | Run `semantic_index.py --manifest "$manifest"` |

## Troubleshooting

| Message | Do this |
|---|---|
| `fallback_reason` is set | Read it. Results came from words only. Tell the user if it affects the answer. |
| `search_index: not refreshed` | Usually the export ran in a Python without the packages. Run it again with the right one. |
| `semantic_unavailable` | `--strategy semantic` has no fallback. Use `hybrid`, or fix the setup. |
| `stale_visibility` | Not an embedding problem. Validate and export the area again. |

## Handling

- The folder ignores itself in git. The files hold no readable text, but they are derived from the area. Treat them at its classification and never publish them.
- To stop using embeddings, delete `<area>/search-index/`.

## Learning questions

For a definition or concept, read the matching card in `overview.learning.nodes` of the exported graph. There are few cards, so they need no index. Cite a card as educational guidance, never as a claim ID.
