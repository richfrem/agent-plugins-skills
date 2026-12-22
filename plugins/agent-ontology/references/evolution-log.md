# agent-ontology evolution log

## 2026-12-22: stale graph could return evidence that was no longer visible

- **Cause:** the query took its visible set from the exported graph. When a source was later reclassified or removed, the registry update was skipped but the graph record stayed. The only signal was a timestamp warning.
- **Fix:** both query entry points now compare the graph's sources with the current registry and export ceiling, and return `stale_visibility` with no evidence when a source is above the ceiling, missing or unverifiable.
- **Lesson:** a freshness warning is not an access control. Check visibility against current records before any search or ranking.
- **Test fixtures:** a fixture graph must list the same sources as its `sources.yaml`.
- **Still open:** `answers.json` and already generated HTML can keep text from a source that was reclassified later.

## 2026-12-22: saved answers could carry hidden evidence into the HTML

- **Cause:** the exporter filtered sources and claims by classification but embedded every entry of `answers.json`.
- **Fix:** an answer that cites a claim missing from the export is withheld and reported as `answers_withheld`. In a reduced export, answers with no citations are withheld too.
- **Limits:** the exporter cannot judge wording, so a person still reads answers before a release. Copies already shared are not changed.
