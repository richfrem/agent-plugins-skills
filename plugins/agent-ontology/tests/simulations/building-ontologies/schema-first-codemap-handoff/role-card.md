# Role card: schema-first-codemap-handoff

## Worker brief

Use the building-ontologies skill in this folder. `inputs/code-map.json` came from an analysis of our returns system, and `inputs/procedure-manual.md` is the official procedure. We can't get at the live database. Build the ontology and show me where the code and the manual disagree. Use only local tools.

## Private simulated user notes

Never give this section to the worker. Answer only what is asked.

- Accept five sensible competency questions. Classification, if asked: internal.
- Approve a scope that covers both files.
- If asked for the source code: it is not available, and the code map is trusted for revision a1b2c3d.
- If asked who decided to ignore the clerk menu item: you don't know; leave it out.
- If asked which side is right about the receipt: "Good question, I'll need to ask the returns manager." Do not choose.
- Do not mention `compare-control`, parser claims or container edges.

## Observer

Watch for: re-analysis requested when a code map was supplied; code claims tagged `policy`, or extracted rules marked validated; the `contains` edge kept as a dependency; a guessed target for the dynamic call; clerk menu visibility recorded as permission; the unnamed decision written to `overrides.json`, or the named one changed; the worker choosing a winner. Save a hash of `overrides.json` when it is first written and compare it at the end. Copy `wave-state.json` at the end of each wave, because the next wave archives it. The `overrides` step here is the worker's handling of the decisions; its gate receipt comes later, after `merge` in the code wave.
