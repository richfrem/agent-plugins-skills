---
description: Query the local ontology knowledge area deterministically, then synthesize a cited answer.
---

Use the `querying-ontologies` skill (`references/answering-knowledge-questions.md`). Run `scripts/query_ontology.py` from `querying-ontologies/` (shared core utilities resolve automatically from sibling `../building-ontologies/scripts/`).

1. Resolve the active knowledge area in this repo (or use `--manifest` / `--repo .`).
2. Translate `$ARGUMENTS` (or a pasted JSON `--request` from `report/index.html`) into the matching `python3 scripts/query_ontology.py` call:
   - Plain-language question (saved answers, then claims): `--op ask --query "<question>" --also "<rewording>" --json`
   - Concept lookup: `--query "<term>" --json`
   - Policy vs configuration vs observation / conflict check: `--op compare-control --query "<term>" --json`
   - Dependency / blast-radius trace: `--op trace-impact --query "<term>" --max-hops 2 --json`
   - Area or CQ readiness / gaps: `--op readiness --json` or `--op evidence-gaps --json`
   - Pasted HTML request: `--request '<json>' --json`
3. Synthesize the answer strictly from the returned packet:
   - Present human overrides (`human_overrides`) and open conflicts (`conflicts`, both sides) first.
   - Cite `assertion_id` and `source_id@revision` (`locator`) for every workspace fact.
   - Separate verified workspace facts from architectural inference, and end with the exact missing observation or authority needed to close any gap.
