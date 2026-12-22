# Choosing storage and an embedding model

## Contents

- [Interview](#interview)
- [Storage decision tree](#storage-decision-tree)
- [Model decision tree](#model-decision-tree)
- [Record and verify](#record-and-verify)

## Interview

When a user already has a complete profile, skip the decision script unless comparing alternatives. Use existing profiles, supplied constraints and measured data first. Ask one missing question at a time in the current conversation. Explain trade-offs in workload terms. Skip setup for a routine operation on a known profile.

1. What should a successful search find? Collect a representative question, a paraphrase, an exact identifier and a near miss. Does the task need meaning or only exact words?
2. Which project, profile, folders, files or approved structured records should be imported? Identify exclusions, allowed classifications, stable IDs and the unit to return. Preview eligible counts and representative IDs. Never feed unfiltered exports or saved answers into an evidence collection.
   Ask what the user expects from the report that is absent from its claims. Inventory definitions, explanatory cards and alternate question wordings separately. One saved answer can have multiple search phrases. Measure actual passages per collection and combined memory. Do not assume an existing index covers all visible content.
3. Where should each index live? Resolve the absolute input and output paths, distinguish a persistent checkout from temporary storage, check existing ownership and ignore rules. Keep derived data outside the intake scope and release bundles. Separate profiles by access boundary. A group filter is not authorization.
4. Estimate passage count after splitting, typical token length, languages, hardware, memory available for the matrix after model and runtime overhead, and latency goal. For uncertain sizes sample first. Never infer a hard limit from document count.
5. How often do records change? Can a single writer refresh after publication, or must edits be transactional? Ask about simultaneous writers, SQL joins, exact ranking, approximate search, offline operation and permitted model downloads.
6. Preview the proposed backend, model, provider, revision, inputs, destination, dependencies and refresh trigger. Preserve existing choices unless migration was requested. Resolve collisions before writes. Never silently change a model in a populated index.

## Storage decision tree

Evaluate in order. An existing consumer with its own validated format retains ownership. Use its supported lifecycle after checking compatibility, even when the archive extension matches.

| Requirement | Recommendation | Limit |
|---|---|---|
| Exact identifiers or phrases alone | Lexical search in the consumer | No vectors required |
| Multiple simultaneous writers | Consider a localhost Chroma service for filtered approximate search | With exact ranking, SQL requirements or no service permission, review serialization or another service |
| Metadata-filtered approximate nearest neighbors | Chroma collections | Check recall against exact neighbors and verify provider compatibility |
| Frequent row changes, relational filtering, or a matrix larger than the budget | SQLite with bounded exact scoring | One writer. This adapter filters by group. Arbitrary joins and sqlite-vec need separate integration |
| One writer, periodic rebuild, exact scores fit memory | NumPy NPZ | Reuses unchanged vectors but rewrites the snapshot. Budget for copies during refresh |

Raw float32 bytes = records × dimensions × 4. Allow additional space for strings, working arrays and the model. Benchmark refresh and retrieval with real counts before committing to a latency target. See [NumPy archives](https://numpy.org/doc/stable/reference/generated/numpy.savez.html), [SQLite workload guidance](https://www.sqlite.org/whentouse.html) and [Chroma clients](https://docs.trychroma.com/docs/run-chroma/clients).

## Model decision tree

Choose the retrieval task and model independently of storage. For short English Q&A try BGE first. For cross-language questions test E5. For long English passages test chunking first, then Nomic. Long multilingual, specialized code, or strict domain requirements require a benchmark before adoption. These are candidates, not a universal leaderboard.

| Candidate and model card | Float32 dimensions | Check before enabling |
|---|---:|---|
| [BGE small English v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) | 384 | Short English questions and passages. Test near duplicates and qualifiers |
| [Multilingual E5 large](https://huggingface.co/intfloat/multilingual-e5-large) | 1024 | Check model memory, language coverage and query versus passage prefixes |
| [Nomic Embed Text v1.5](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5) | 768 | Confirm effective tokenizer limit in the deployed runtime and search task prefixes |

Review license, model revision, actual provider support and offline availability. LangChain integrates the legacy Chroma workflow with sentence-transformers. The local adapters use FastEmbed. Matching model names do not guarantee compatible tokenizer settings, pooling or vector dimensions. Update the profile revision and rebuild when any of these change.

## Record and verify

Run from the skill directory. Use the measured count and a conservative matrix budget in MiB. Inspect the report before saving.

```sh
python3 scripts/select_vector.py --language english --passage short --matching paraphrases \
  --records 2000 --matrix-mib 64 --updates batch --access single-writer \
  --search exact --deployment local-only
```

Use `--help` for alternatives. Add `--save PATH` to create a new decision JSON in an existing private directory. Store per profile and reload its inputs on resume. This recommendation does not activate a profile. Keep input and destination in the operational profile or consumer manifest. A review outcome blocks automatic setup.

Compare keyword, semantic and hybrid results on the same held-out questions and top-k budget. Review relevant hits, missed facts, wrong matches, unsupported answers, cold latency and refresh cost. A similar saved question needs scope and evidence checks before reuse. If a pilot fails, keep the existing configuration.
