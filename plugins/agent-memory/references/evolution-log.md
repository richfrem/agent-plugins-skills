# Evolution Log — Agent Memory

| Date | Tier | Friction / Failure | Patch | Edit Type | Outcome |
|------|------|-------------------|-------|-----------|---------|
| 2026-11-28 | Tier 1 | Adding the `building-ontologies` skill: the spec name `ontology-builder` broke the gerund naming rule, the plugin audit failed without `references/acceptance-criteria.md`, and the first validator was one 150-line function over the coding-conventions length and complexity ceilings. | Named the skill `building-ontologies`, added `references/acceptance-criteria.md`, split the validator into small typed functions and moved constants to `scripts/constants.py`. | New skill | `audit_skill.py` passes in source and installed modes, `audit.py` passes for agent-memory, conventions audit passes 2 of 2. |
