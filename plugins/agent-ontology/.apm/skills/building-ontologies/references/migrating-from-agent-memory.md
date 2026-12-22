# Moving from agent-memory to agent-ontology

Use `plugins/agent-ontology/.apm/skills/` for all ontology work. Update project instructions and agent handoffs to select the skill for the task.

| Skill | Responsibilities |
|---|---|
| [building-ontologies](../SKILL.md) | Build, extend, refresh, correct, override and validate |
| [querying-ontologies](../../querying-ontologies/SKILL.md) | Retrieve evidence, reconcile rules, trace workflows and analyze modernization |
| [publishing-ontologies](../../publishing-ontologies/SKILL.md) | Generate HTML, visualize, export and share vocabularies |

Replace `plugins/agent-memory/.apm/skills/building-ontologies` with `plugins/agent-ontology/.apm/skills/building-ontologies` in source paths, CI and wrappers. Keep building-ontologies available for the shared scripts. Agent Memory is independent.

For this path change, leave areas, IDs, evidence, overrides and published JSON and HTML unchanged. To bring an older area up to the current report afterwards, follow [upgrading-older-areas.md](upgrading-older-areas.md). Script names and arguments are unchanged. Keep optional reports outside legacy publication directories.

## Read-only assessment

With explicit project authorization, run this from the building-ontologies directory. Supply only approved relative filenames. Results identify inputs by position and flag possible references for manual review.

```sh
python3 scripts/assess_migration.py --root "$project" apm.yml apm.lock.yaml README.md
```

## Copyable assessment prompt

I previously used building-ontologies from agent-memory. Assess this project's readiness for agent-ontology in read-only mode. Read the migration guide and verify actual installation paths. Inventory skill selections, pinned versions, invocation names, scripts, templates, overrides, knowledge areas and external JSON-to-HTML publishing dependencies. Identify the source revision and distinguish installed files from project-owned content.

Give me a table of current references, verified equivalents, affected behavior and necessary edits. Identify anything that can stay unchanged. Propose an isolated test using copies and synthetic fixtures. Include checks for a cited query, preserved overrides, JSON compatibility and HTML rendering. Provide exact reversible commands grounded in the available installer version. Flag unknowns. Do not install, edit, refresh, regenerate, publish or move anything during this assessment.
