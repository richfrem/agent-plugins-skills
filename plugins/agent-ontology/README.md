# Agent Ontology

Use an operational domain ontology to understand how an organization works before changing it. Start with [building-ontologies](.apm/skills/building-ontologies/SKILL.md) for a new knowledge area or an uncertain request. The three skills share the existing scripts, templates and evidence model.

| Request | Skill | Result |
|---|---|---|
| Start with these manuals and five decisions | [building-ontologies](.apm/skills/building-ontologies/SKILL.md) | Validated model and source inventory |
| Reconcile a newer manual with an override | [building-ontologies](.apm/skills/building-ontologies/SKILL.md) | Reviewed change with history |
| What does the policy say? | [querying-ontologies](.apm/skills/querying-ontologies/SKILL.md) | Cited answer without edits |
| Does every path enforce it? | [querying-ontologies](.apm/skills/querying-ontologies/SKILL.md) | Discrepancies and pending owner decisions |
| Generate the existing JSON and HTML | [publishing-ontologies](.apm/skills/publishing-ontologies/SKILL.md) | Local D3 viewer and compatibility check |
| Share only approved terms | [publishing-ontologies](.apm/skills/publishing-ontologies/SKILL.md) | Scoped local release, optional RDF and SQL |

![Three ontology skills share the existing contracts](diagrams/architecture.svg)

## Recover rules before replacing a system

Build an operational domain ontology for institutional knowledge and legacy modernization. Use the same evidence to onboard analysts, preserve knowledge before retirement, trace policy impact, update training, discover integrations and prepare questions for subject matter experts.

![Two closure paths converge on a shared hold check](.apm/skills/querying-ontologies/references/closure.svg)

The [synthetic pilot](.apm/skills/querying-ontologies/references/closure-pilot.md) uses a policy PDF, a Word procedure, training, an interview, an interface inventory, configuration, code and DDL. From this plugin directory run the following with PyYAML and pdftotext installed.

```sh
cd .apm/skills/querying-ontologies
work=$(mktemp -d)
cp -R assets/examples/closure "$work/area"
python3 ../building-ontologies/scripts/workflow_gate.py finalize --manifest "$work/area/ontology-area.yaml" --no-wave
python3 scripts/modernization.py "$work/area" --trace P1 --markdown
```

P1 section 4 covers both paths. F1 checks approval. C1 and B1 route a CLOSE event into D1, where the hold check and D2 schema permit an unapproved write if no hold exists. I1 leaves upstream screening unknown. These are static findings for R1. The [report](.apm/skills/querying-ontologies/assets/examples/closure/report.md) keeps replacement decisions pending and production observation unknown.

Use PyYAML in the core environment. The PDF example uses pdftotext. [Semantic exchange](.apm/skills/publishing-ontologies/references/semantic-interoperability.md) and [server integrations](.apm/skills/publishing-ontologies/references/exchange-services.md) are optional.

## Specialist agents

Use the smallest number of agents needed—run deterministic scripts directly for simple lookups, small batches, and routine exports.

| Agent | Primary skill | When to invoke | Mutation boundary |
|---|---|---|---|
| [ontology-evidence-extractor](.apm/agents/ontology-evidence-extractor.md) | `building-ontologies` | Parallel extraction across large/heterogeneous source batches | Writes assigned staging JSON only |
| [ontology-claim-reviewer](.apm/agents/ontology-claim-reviewer.md) | `building-ontologies` | Independent check of extracted quotes vs claims (policy/disputed/sample) | Writes assigned review JSON only |
| [ontology-model-reviewer](.apm/agents/ontology-model-reviewer.md) | `building-ontologies` | Independent semantic, relationship, and graph-quality review (deterministic-first) | Strictly read-only |
| [ontology-modernization-analyst](.apm/agents/ontology-modernization-analyst.md) | `querying-ontologies` | Complex multi-layer business rule, workflow, and replacement analysis | Strictly read-only |
| [ontology-publication-reviewer](.apm/agents/ontology-publication-reviewer.md) | `publishing-ontologies` | Sensitive/complex release disclosure, fidelity, and compatibility review | Strictly read-only |

Human review outcomes (`review`), overrides (`overrides.json`), modernization dispositions, and publication approvals remain strictly human-owned.

## Existing projects

[Migration guide and assessment prompt](.apm/skills/building-ontologies/references/migrating-from-agent-memory.md) · [Architecture and migration diagrams](diagrams/INDEX.md)

**Install all three skills together.** `querying-ontologies` and `publishing-ontologies` import shared core utilities from `building-ontologies`, and `building-ontologies/scripts/workflow_gate.py` invokes `publishing-ontologies/scripts/export_ontology_graph.py` during `finalize`. Keep the same area, revision and classification across tasks. Store optional reports and releases outside legacy publication directories.
