# vector_consistency_check.py

**Works with every backend.** Start with the [usage guide](README.md). The [script](../../scripts/vector_consistency_check.py) is the source of truth.

| Name | Purpose |
|---|---|
| `check(backend, text, source)` | Search for one text and return `OK`, `DRIFT` or `ERROR`, with details |
| `backend.probes(topic)` | Yield the texts to check. Each backend supplies its own |

A source matches only when the whole path or ID is the same, so a `README.md` in another folder does not count.
