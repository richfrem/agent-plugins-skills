# agent-ontology evolution log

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
