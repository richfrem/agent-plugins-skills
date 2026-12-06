# Adding Sources & Multi-Source Discovery

## Contents

- [Core rule: mine claims, never just list repos](#core-rule-mine-claims-never-just-list-repos) • [How to add a new source](#how-to-add-a-new-source) • [Pattern & conflict discovery checklist](#pattern--conflict-discovery-checklist) • [Revising an existing source](#revising-an-existing-source) • [Anti-patterns](#anti-patterns)

## Core rule: mine claims, never just list repos

Registering a repository name in `sources.yaml` is only inventory. A knowledge graph becomes useful only when the agent **digs into each source** to extract specific, evidence-backed claims:

- **Concepts & resource types:** exact entities, Azure/cloud resource types, schemas, or APIs named in the source.
- **Constraints & policy guardrails:** rules that forbid or require specific configurations (e.g., `public_network_access_enabled = false`, `ignore_changes = [private_dns_zone_group]`, `/bcgovhealthcheck`).
- **Distinction of claim layers:** separate **platform guidance** (`policy`), **reusable module capability** (`configuration`), **workload configuration** (`configuration`), **runtime behavior** (`runtime_behavior`), and **observed deployment/test result** (`verification`).
- **Cross-source patterns & contradictions:** where two repos reinforce the same constraint, pin different module versions, or disagree on architecture or paths.

## How to add a new source

When expanding an existing knowledge area with a new repo, document, skill, schema, or API contract:

1. **Locate the existing area** without re-asking for paths:
   ```bash
   python3 scripts/workspace.py locate --repo <repo-root> --name "<area-name>"
   ```
2. **Inspect the new source deeply** before editing any manifest:
   - Capture the exact `revision` (Git short SHA, document version, or migration ID) and exact `locator` (`repo/path/file#Lstart-Lend` or `path/file.py::symbol`).
   - Assign `export_classification` (`public`, `internal`, or `restricted`).
3. **Append to `sources.yaml`** with a stable `id` (matching `^[A-Za-z][A-Za-z0-9_-]*$`). Never delete or overwrite unrelated existing sources.
4. **Add atomic assertions in `assertions.json`:**
   - One focused claim per assertion (`subject` → `relationship` → `object` or `value`), linked to the competency question(s) it serves in `cq_ids`.
   - Bind every `evidence_refs` item to `{source_id, revision, excerpt}`.
   - Set `established_by` honestly (`parser` for direct code/config/schema reads, `agent_proposed` for cross-document synthesis, `human_authored` for SME statements).
   - If a link is missing (for example, no live deployment receipt), add an explicit `unresolved_note` stating what evidence would establish it.
5. **Update `ontology.yaml` only when new canonical entities, attributes, guards, or actions are required** to answer a competency question. Keep TBox lean.
6. **Validate and regenerate outputs at the saved manifest paths:**
   ```bash
   python3 scripts/validate_ontology.py <area>/ontology.yaml
   python3 scripts/export_ontology_graph.py --manifest <area>/ontology-area.yaml
   ```
7. **Report what changed:** list new patterns uncovered, new contradictions (`relationship: contradicts`), and remaining unresolved gaps for human review.

## Pattern & conflict discovery checklist

When mining multiple repos into one knowledge area, explicitly look for:
- **Shared constraints across repos** (same policy enforced by Terraform module, skill rule, and CI workflow).
- **Version or config drift** (workload pins an older module/action tag than the reference repo).
- **Capability vs. adoption gaps** (module supports a feature, vision calls for it, but workload does not configure it yet—or configures it without deployment proof).
- **Unresolved operational boundaries** (external CLI, manual `workflow_dispatch`, or live cloud state not captured in Git).

## Revising an existing source

When a previously registered source moves to a new revision:
1. Update `revision` in `sources.yaml`.
2. Run `scripts/workspace.py check-revision --manifest <path> --source-id <id> --new-revision <rev>` to list every affected assertion.
3. Keep prior `evidence_refs` (at the old revision) and prior `review` records intact until a human re-reviews; `export_ontology_graph.py` automatically flags affected assertions with `needs_re_review: true` in JSON and HTML.

## Anti-patterns

- **Repo-name link dumps:** lumping 4–5 repos into one generic assertion instead of extracting concrete claims from each.
- **Conflating layers:** treating a reusable module's input variable as proof that a workload configured or deployed it.
- **Overwriting conflicts:** silently picking one repo over another instead of recording both with `relationship: contradicts`.
