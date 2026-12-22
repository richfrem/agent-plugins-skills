# Agent Ontology

**Institutional knowledge discovery, organizational understanding, knowledge preservation, and legacy system modernization.**

Organizations rarely suffer from a lack of information—they suffer from **fragmented knowledge**: policies live in PDFs, procedures in manuals and wikis, rules inside legacy code and stored procedures, exceptions in staff memory, and integrations in undocumented config. **Agent Ontology** brings those fragments together into one **operational domain ontology**: a shared, evidence-backed model of how an organization actually works before you change or replace it.

> **What this is (and is not):** `agent-ontology` is **not** primarily a conventional database ontology, transactional data query engine, or SPARQL interface. Querying, RDF, OWL, SKOS, SHACL, SQL projections, and D3 visualization are **supporting capabilities**—not the central product objective.

```mermaid
flowchart LR
    S["Fragmented sources<br/>(policies, manuals, wikis,<br/>code, DDL, interfaces, experts)"] --> B["building-ontologies<br/>Ingest, model, validate,<br/>overrides & review"]
    B --> M[("Operational domain ontology<br/>Evidence-backed YAML/JSON")]
    M --> Q["querying-ontologies<br/>Rules, workflows, policy-vs-code,<br/>impact & modernization"]
    M --> P["publishing-ontologies<br/>HTML/D3 reports, JSON, RDF/OWL,<br/>SKOS, SHACL, SQL & sharing"]
```

![Three ontology skills and five specialist agents share the existing contracts](diagrams/architecture.svg)

---

## Knowledge discovery without production data

You can build a valuable operational ontology **without accessing live transactional records**. Policies, procedures, manuals, training decks, application source code, database schemas, stored procedures, triggers, interface definitions, code maps, and authorized expert interviews are enough to recover terms, rules, workflows, and discrepancies.

- **Static findings vs. runtime behavior:** Code and DDL show what *can* happen, not what *was* observed in production. Keep missing layers explicitly `unknown`.
- **Legacy behavior is not a requirement:** Never automatically treat existing implementation behavior as an approved requirement for a replacement system. Record owner dispositions as `pending` until formally authorized.

---

## Primary use cases

Each use case marks whether it is **Executable today** (dedicated script/workflow in this plugin), **Supported workflow** (uses existing ontology modeling/query/review steps), or **Illustrative application** (example domain use; no separate specialized adapter implied).

| # | Use case | How `agent-ontology` helps | Status |
|---|---|---|---|
| 1 | **Institutional knowledge discovery** | Combine policies, legislation, procedures, manuals, training, wikis, and expert knowledge into one evidence-backed model | Executable today ([`building-ontologies`](.apm/skills/building-ontologies/SKILL.md)) |
| 2 | **Legacy application modernization** | Analyze source code, Oracle Forms exports/code maps, DDL, stored procedures, triggers, and APIs to recover rules before replacement | Supported workflow (`building` + `querying`) |
| 3 | **Undocumented business rules** | Surface rules embedded in code or database constraints that are missing from policy or manuals | Executable today (`modernization.py`) |
| 4 | **Policy and implementation reconciliation** | Compare normative policy, documented procedure, reported testimony, implemented logic, and observed runtime behavior | Executable today (`compare-control`, `modernization.py`) |
| 5 | **Business process reconstruction** | Map workflows, lifecycle states, exception paths, handoffs, roles, and responsibilities across teams and systems | Supported workflow (`building` + `querying`) |
| 6 | **Institutional knowledge preservation** | Capture operational knowledge, provenance, and decisions before experienced staff retire or systems are decommissioned | Executable today ([`building-ontologies`](.apm/skills/building-ontologies/SKILL.md), `evidence_snapshot.py`) |
| 7 | **Analyst and developer onboarding** | Give new team members a navigable, cited picture of domain terms, systems, processes, and dependencies | Executable today (`export_ontology_graph.py`, `export_learning_page.py`) |
| 8 | **Terminology and semantic reconciliation** | Track scoped `(system, term)` aliases, conflicting definitions, acronyms, and homonyms without false equivalence | Executable today (`import_aliases.py`, `review_vocabulary.py`) |
| 9 | **Application and integration landscape discovery** | Model how applications, databases, APIs, interfaces, and capabilities depend on one another | Executable today (`trace-impact`, `audit_graph.py`) |
| 10 | **AI agent and capability discovery** | Model existing agents, skills, MCP tools, APIs, and their links to processes, responsibilities, and sources | Illustrative application (uses existing entity/capability types) |
| 11 | **Policy and change impact analysis** | Trace how proposed changes ripple across rules, workflows, systems, interfaces, training, and roles | Executable today (`query_ontology.py --op trace-impact`) |
| 12 | **Modernization requirements discovery** | Separate genuine business requirements from legacy constraints, defects, and historical choices with pending owner dispositions | Executable today (`modernization.py`, `disposition-template.md`) |
| 13 | **Human knowledge refinement** | Interactive interviews, expert validation, corrections, Word/JSON overrides, and conflict history | Executable today (`apply_corrections.py`, `overrides.py`) |
| 14 | **Executive and stakeholder understanding** | Accessible offline HTML/D3 reports, learning pages, diagrams, and interactive exploration | Executable today ([`publishing-ontologies`](.apm/skills/publishing-ontologies/SKILL.md)) |
| 15 | **Knowledge interoperability** | Share approved scopes via JSON, HTML/D3, RDF/Turtle, OWL, SKOS, SHACL, JSON-LD, SQLite, and PostgreSQL | Executable today (`exchange.py`); Fuseki/Jena documented as integration guidance |

---

## The three skills

| Skill | Owns | When to use |
|---|---|---|
| [building-ontologies](.apm/skills/building-ontologies/SKILL.md) | Intake, competency questions, ingestion, modeling, validation, refresh, human corrections, overrides, and shared core utilities | Starting a new area, onboarding sources, reconciling authoritative facts, recording expert review |
| [querying-ontologies](.apm/skills/querying-ontologies/SKILL.md) | Read-only retrieval, dependency/impact tracing, rule discovery, workflow reconstruction, policy-vs-code comparison, modernization analysis | Answering cited questions, investigating discrepancies, preparing pending modernization dispositions |
| [publishing-ontologies](.apm/skills/publishing-ontologies/SKILL.md) | JSON graph & offline HTML/D3 viewer, learning pages, compatibility checks, RDF/OWL/SKOS/SHACL/JSON-LD, SQLite/PostgreSQL projections, federation | Generating authorized reports, verifying consumer compatibility, building scoped releases |

---

## Specialist agents

Use the smallest number of agents needed—run deterministic scripts directly for simple lookups, small batches, and routine exports.

| Agent | Primary skill | When to invoke | Mutation boundary |
|---|---|---|---|
| [ontology-evidence-extractor](.apm/agents/ontology-evidence-extractor.md) | [`building-ontologies`](.apm/skills/building-ontologies/SKILL.md) | Parallel extraction across large/heterogeneous source batches | Writes assigned staging JSON only |
| [ontology-claim-reviewer](.apm/agents/ontology-claim-reviewer.md) | [`building-ontologies`](.apm/skills/building-ontologies/SKILL.md) | Independent check of extracted quotes vs claims (policy/disputed/sample) | Writes assigned review JSON only |
| [ontology-model-reviewer](.apm/agents/ontology-model-reviewer.md) | [`building-ontologies`](.apm/skills/building-ontologies/SKILL.md) | Independent semantic, relationship, and graph-quality review (deterministic-first) | Strictly read-only |
| [ontology-modernization-analyst](.apm/agents/ontology-modernization-analyst.md) | [`querying-ontologies`](.apm/skills/querying-ontologies/SKILL.md) | Complex multi-layer business rule, workflow, and replacement analysis | Strictly read-only |
| [ontology-publication-reviewer](.apm/agents/ontology-publication-reviewer.md) | [`publishing-ontologies`](.apm/skills/publishing-ontologies/SKILL.md) | Sensitive/complex release disclosure, fidelity, and compatibility review | Strictly read-only |

Human review outcomes (`review`), overrides (`overrides.json`), modernization dispositions, and publication approvals remain strictly human-owned.

---

## Worked examples

### Can a case close without supervisor approval? (synthetic modernization pilot)

![Two closure paths converge on a shared hold check](.apm/skills/querying-ontologies/references/closure.svg)

The [closure pilot](.apm/skills/querying-ontologies/references/closure-pilot.md) combines a policy PDF, a Word procedure, a training slide, an interview, an interface inventory, batch config, Java/PLSQL code, and SQL DDL. Run it offline with `PyYAML` and `pdftotext` installed:

```sh
cd .apm/skills/querying-ontologies
work=$(mktemp -d)
cp -R assets/examples/closure "$work/area"
python3 ../building-ontologies/scripts/workflow_gate.py finalize --manifest "$work/area/ontology-area.yaml" --no-wave
python3 scripts/modernization.py "$work/area" --trace P1 --markdown
```

P1 section 4 requires supervisor approval for all closures. F1 checks approval on screen, while C1/B1 route a nightly CLOSE event into D1, where the hold check and D2 schema allow an unapproved write if no hold exists. I1 leaves upstream screening unknown. The [generated report](.apm/skills/querying-ontologies/assets/examples/closure/report.md) keeps replacement decisions `pending` and production observation `unknown`.

Other shipped examples:
- [agent-ontology (self-hosting meta-ontology)](meta-ontology/ontology-area.yaml) — living, queryable model of this plugin (skills, 5 specialist agents, shared core, deps, contracts, all 15 use cases, and real gaps). Paired with the bundled educational [learning-nodes.seed.json](.apm/skills/publishing-ontologies/assets/learning-nodes.seed.json).
- [order-fulfilment](.apm/skills/building-ontologies/assets/examples/order-fulfilment/ontology.yaml) — semantic/kinetic layers, action guards, and synthetic ABox vertical slice.
- [forms-signature-trace](.apm/skills/building-ontologies/assets/examples/forms-signature-trace/ontology-area.yaml) — conflicting sources, human override resolution, and scoped exchange policy (`publication.json`).

## Meta-ontology & self-hosting knowledge resource

**Open prebuilt snapshot:** [meta-ontology/report/index.html](meta-ontology/report/index.html) (offline HTML/D3 explorer — generated directly from the canonical files in `meta-ontology/`).

One canonical model serves humans (interactive HTML/D3), AI agents (deterministic `query_ontology.py`), maintainers (incremental refresh & overrides), and acceptance testing. Mandatory execution rules stay in `SKILL.md` and operational references—if the meta-ontology disagrees with current code or `SKILL.md`, trust the authoritative files and refresh the meta-ontology.

The canonical meta-ontology files (`ontology-area.yaml`, `ontology.yaml`, `sources.yaml`, `assertions.json`, `answers.json`) live in `plugins/agent-ontology/meta-ontology/`, with the generated graph and page in `report/` and local search files in the ignored `search-index/`, in the repository (single source of truth; no duplicate copies, no fourth skill). Note that APM deploys only `.apm/skills/` and `.apm/agents/`, so installed-only consumers should reference the repository copy or copy `meta-ontology/` to a working folder.

**Generate & open the interactive HTML (from a disposable copy):**
```sh
work=$(mktemp -d)
cp -R meta-ontology "$work/area"
python3 .apm/skills/building-ontologies/scripts/workflow_gate.py finalize --manifest "$work/area/ontology-area.yaml" --no-wave
open "$work/area/report/index.html"   # Overview, Learn ontologies (13 topics), Explore graph, Review queue
```

For the education-only page without the self-model, run `python3 scripts/export_ontology_graph.py --meta-only` from `publishing-ontologies/`.

**Representative requests:**
- *Explain ontology fundamentals / what does `agent-ontology` do?* → `querying-ontologies` against `agent-ontology/ontology-area.yaml`
- *Which skill handles human corrections? / Show dependencies between the three skills.* → `query_ontology.py --op trace-impact`
- *Refresh the meta-ontology / add research on ontology design patterns / refine a definition or diagram.* → `building-ontologies` (`refreshing-knowledge.md`, `correcting-knowledge.md`, `overrides.py`) and `publishing-ontologies` (`viewer.perspectives` before touching shared viewer code)
- *Investigate docs-vs-code gaps or repeat the self-hosting acceptance scenario.* → opt-in run of [SELF-HOSTING-REPORT.md](meta-ontology/SELF-HOSTING-REPORT.md) workflow; deterministic validators stay separate from agent-assisted review.

**Same pattern for other products/platforms:** copy this workspace approach to model **Agentic OS**, **Oracle Forms Workbench**, **Forensic Code Auditor**, **Azure Landing Zone**, or legacy business applications without hardcoding `agent-ontology` specifics.

---

## Publication & interoperability capabilities

- **Executable in `publishing-ontologies`:** default `ontology.graph.json` and offline `ontology.html` (D3.js + BC Design System), standalone learning pages, byte-equality regression checks (`check_publication.py`), scoped RDF/Turtle, OWL, SKOS, SHACL, JSON-LD, SQLite, PostgreSQL projections, and federation/mapping verification (`exchange.py`).
- **Documented integration guidance only:** Apache Jena / Fuseki loopback hosting and external service deployment ([exchange-services.md](.apm/skills/publishing-ontologies/references/exchange-services.md)).
- **Dependencies:** `requirements.txt` (`PyYAML`) in each skill; `requirements-exchange.txt` (`rdflib`, `pyshacl`, `psycopg[binary]`) and `package.json` (`d3`, `d3-shape`, `esbuild`) in `publishing-ontologies`.

---

## Existing projects & installation

[Migration guide and assessment prompt](.apm/skills/building-ontologies/references/migrating-from-agent-memory.md) · [Upgrade an older area](.apm/skills/building-ontologies/references/upgrading-older-areas.md) · [Architecture and migration diagrams](diagrams/INDEX.md)

**Install all three skills together.** `querying-ontologies` and `publishing-ontologies` import shared core utilities from `building-ontologies`, and `building-ontologies/scripts/workflow_gate.py` invokes `publishing-ontologies/scripts/export_ontology_graph.py` during `finalize`. Keep the same area, revision, and classification across tasks. Store optional reports and releases outside legacy publication directories.
