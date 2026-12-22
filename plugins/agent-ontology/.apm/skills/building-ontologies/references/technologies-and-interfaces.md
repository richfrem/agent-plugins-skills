# Technologies, interfaces and competency questions

Lessons from an earlier area. Read this before mining a platform list, a service catalogue or an application inventory into an area, and before editing the competency questions.

## Technologies and interfaces as concepts

- **One node per product**, `resource:<Name>`, kind `platform` (OracleForms, ORDS, JBoss, OracleDatabase). Merge spelling variants ("JBOSS", "Java JBOSS", "JBOSS 7.4") into one node and put the reported version in the description, not the id. Keep a technology out of the id of the system that uses it.
- **Link from the system**: `resource:<System> depends_on resource:<Technology>`. Do not invent technology-to-technology links (Forms `part_of` Fusion Middleware) unless a source states them.
- **Interfaces** (SOAP services, REST or ORDS modules, APIs, integrations) are `resource` nodes of kind `interface`, linked `part_of` the integration or system that exposes them and `depends_on` what they call. One node per documented service or module, not one per URL.
- **Evidence**: write one reported fact per line into a Markdown evidence file and quote that line as the excerpt, so `ingest_claims.py verify` passes. Label it reported, not runtime-verified.
- **Leave out** hostnames, gateway URLs, environment tags, license plates, contacts and vendor staff. A string that carries one of these is skipped, not trimmed.
- **Only attach to systems already in the area** unless you intend to add the system. Otherwise each integration record becomes a near-orphan node with a single link.

## Setting kinds

`assign_kinds.py` proposes a kind from the id and rewrites `node-kinds.json` on every run. Its baseline is domain-neutral. For an IT inventory, opt in to product names with `kinds: {preset: it-systems}` in `ontology-area.yaml`; for any domain, add your own `kinds.rules` (`{type, kind, pattern}`), which run first. It also recognises names ending in `WS`, `Service`, `WebServices`, `Endpoint` or `RestModule`, but a name pattern cannot know everything. For any other id, set the kind **and add the id to `locked`** in `node-kinds.json`; unlocked kinds are overwritten by the next run. A script that sets kinds must do the same.

## Competency questions

- `validate_ontology.py` requires 5 to 10 questions and every element should serve at least one; adding an 11th fails validation. To add a topic, widen or merge an existing question.
- Ids are stable. When two questions are merged, retire one id and retag its claims (`cq_ids`) and the `serves` lists of model elements to the survivor. Do not renumber the rest.
- `audit_graph.py` prints claims per question. A question with few or no claims is not yet answerable; a question that most claims point at is probably too broad.
- Word each question so the ontology can answer it. Do not ask for facts the area does not hold (for example "which system is authoritative") until claims exist; put them in the review question instead.

## Cleaning up after bulk changes

- `audit_relationships.py` finds wrong labels; `relabel_claims.py --assertions <file> [--apply]` repairs the step, rule and topic patterns (a topic that only names a system becomes `documents`; a rule topic becomes `constrains`).
- `purge_nodes.py --area-dir <area> [--apply]` drops scope-only manual topic or slide nodes and records them in `history/purge-ledger.json` so the change can be reversed.
- Back the area up first; both tools are dry runs until `--apply`. The other bulk scripts (`retype_nodes.py`, `apply_corrections.py`, `apply_domains.py`, `assign_kinds.py`, `import_aliases.py`, the `suggest_*` writers) are the reverse: they write unless you pass `--dry-run`.
