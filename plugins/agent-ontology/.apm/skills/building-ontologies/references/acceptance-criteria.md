# Acceptance Criteria: Building Ontologies

## Contract

- No modelling starts until 5-10 competency questions are written and the user has confirmed them.
- Every entity, attribute, relationship, metric and action lists `serves` with known question ids. Questions that nothing serves are reported to the user, not hidden.
- Identifiers for CQs, entities, attributes, relationships, metrics, axioms, guards and actions are unique within their scope and match `^[A-Za-z][A-Za-z0-9_-]*$` (no separator characters).
- The ontology file holds the schema (TBox) only. Instance data is referenced through `abox.source`, never embedded.
- Each attribute names one `source_of_truth`. A synonym term resolves to one entity.
- Axioms define meaning and are never used as gates. Action `preconditions` reference same-entity `kind: guard` rules only (`kind: invariant` is entity-wide). Guard value checks (`in`, `not_in`, `pattern`, `min`, `max`) require `min_count >= 1` so absent data fails closed; explicit absence uses `max_count: 0`.
- High-risk actions require boolean `approval.required: true` with a named `approver_role`. Tool names, systems of record and approver roles come from the user or are recorded as `unknown`, never invented.
- Every reviewable element (including axioms) has `evidence` and `status`. `review` is empty until a person decides; the agent never sets it. Review age is only checked when `review_max_age_days` is set, and then only as a warning.
- `--require-review` verifies that every reviewable element has a recorded decision (including `rejected`).
- `--check-promotion` enforces promotion eligibility: isolated `rejected` items are omitted (`excluded_ids`), while any unreviewed item, missing/invalid `status`, invalid `review.on` date (`YYYY-MM-DD`), missing/placeholder evidence, unresolved `tool`/`approver_role` (`unknown`/placeholder) on a retained item, or direct/transitive dependency of a retained item on an excluded/blocked item fails with exit `1`.
- Each named knowledge area stores a relative-path `ontology-area.yaml` manifest at the user-chosen root (verifying `git check-ignore` before writing to ignored paths, and storing a local pointer for out-of-root paths so fresh sessions can resume by name). Continuing an area reuses recorded paths, preserves prior evidence and review decisions, and flags assertions affected by revised sources.
- When `ontology-area.yaml` has a `design`, it passes `area_design.py check`, and the user has agreed its diagram before any source is read. A complete design never replaces the analysis of domains, names, aliases and relationships.
- `area_checklist.py` was run before the work was called finished, and every open or `[?]` item was dealt with or reported.
- A refresh reports changed, unchanged and unknown sources; a source with no baseline or no access is never reported as current.
- The validator runs and reports before the file is called done. A pass means structure, traceability and promotion rules hold, not that domain definitions are right.

## Evidence

- `python3 scripts/validate_ontology.py assets/ontology-template.yaml` exits `0` with no errors (placeholder-evidence warnings remain in draft mode).
- `python3 -m pytest tests/test_validate_ontology.py tests/test_workspace.py -q` passes 100%, covering:
  - Structural/type errors (wrong section types, list-valued CQ id, duplicate action/metric/axiom/attribute ids, non-boolean `approval.required`, invalid guard operands, separator characters in ids).
  - Duplicate YAML mapping keys exit `2` (and emit structured JSON under `--json`).
  - Missing-value guard rules (`not_in` without `min_count >= 1` exits `1`; `max_count: 0` alone exits `0`).
  - Precondition scope (invariant or cross-entity guard in `preconditions` exits `1`).
  - Cancellation example validating both `G-NOT-SHIPPED-FOR-CANCEL` (`fulfilment_status`) and `G-NOT-REFUNDED-FOR-CANCEL` (`payment_status`).
  - Isolated rejected item passes `--check-promotion` (exit `0`, listed in `excluded_ids`), while a rejected dependency (`G-PAID-BEFORE-SHIP` rejected with `ship_order` validated) or transitive rejected dependency/axiom endpoint fails `--check-promotion` (exit `1`, listed in `blocked`).
  - `--require-review` exits `0` when all elements have a decision (including rejected) and omits the `promotion` field from `--json` output unless `--check-promotion` is passed.
- `evals/evals.json` routes ontology requests to this skill and sends vector-database, graph-loading and skill-writing requests elsewhere. `evals/task-success.json` scenarios are static: they do not prove model behaviour until run against the intended models.

## Schema-valid vs promotion-ready

Three levels, reported as `readiness` in `--check-promotion --json` output and in the export's `summary.readiness`:

- **`invalid`**: shape or semantic errors. Fix the model.
- **`schema_valid`**: the structure is sound. The only errors are promotion gates: an `unknown` tool or approver, missing review, placeholder evidence, or a blocked dependency. Nothing may run yet, but the model is not broken. A schema-first or data-isolated area usually sits here, by design.
- **`promotion_ready`**: no errors with `--check-promotion`.

The Overview shows the same split in plain words. Never fill in `unknown` bindings or reviews to move a model up a level.

## Privacy and handoff checks

- `scripts/check_sensitivity.py --area-dir <area> [--max-classification internal]` scans `ontology.yaml`, `concept_descriptions.json`, `overrides.json` and `viewer.intro`. Exit `1` on a restricted-source reference or a personal-looking value; findings name the file and path, never the value.
- `scripts/check_handoff.py <file.json>` requires `source_path` (relative), `line` (>= 1) and `evidence_kind` (`visibility` or `enforcement`) per item, and rejects visibility evidence claiming `enforces`, `grants`, `denies` or `blocks`.
- Optional `review_max_age_days` (top level of `ontology.yaml`, or `--review-max-age-days N`) adds a warning per review older than N days. It never fails validation.

## Validator flags and exit codes

- `--json`: machine-readable report `{ok, review, errors, warnings}`, plus `promotion` only with `--check-promotion`; load errors also emit JSON.
- `--strict-provenance`: missing `evidence` or `status` is an error, not a warning.
- `--require-review` and `--check-promotion`: see [Contract](#contract).
- Exit `0`: no errors (warnings may remain). Exit `1`: shape, semantic, review or promotion errors. Exit `2`: unreadable or non-UTF-8 file, missing PyYAML, YAML parse error or duplicate key.

## Report viewer

- Opens offline with zero network requests; fonts and logo are data URIs.
- BC Sans for all text; only BC type-scale sizes; all colours from tokens.
- BC header (logo PNG, correct alt) and the full footer with the Indigenous acknowledgment.
- Graph uses colour plus shape; state rings are dashed or doubled, never colour alone.
- Visible focus ring on every interactive element; tabs follow the WAI-ARIA tabs pattern; every graph action is reachable from the list.
- Lands on Overview, which states promotion status with counts.
- "Learn ontologies" (`#view=learn&node=<id>`) is a split pane: a rail of collapsible sub-menus, one learning node at a time, and a clickable meta-ontology map with a text list of the same links. Nodes come from `publishing-ontologies` → assets/learning-nodes.seed.json in every export (`overview.learning`); the area's worked example sits under the Area proof node. At least three learn-more links stay one click away.
- Mermaid media in the seed is pre-rendered to inline SVG at build time; area diagrams are laid out offline by the same code. Images need `alt`, and only data URIs or relative paths are shown.
- Exactly one `h1`.
- Example claims show readable quotes, never code.
- Explore draws at most 40 concepts by default, with "Show all"; layout stays stable across filter changes.
- Review queue lists every reviewable item sorted by risk and exports CSV.
- No domain-specific strings in the viewer source (`test_viewer_design.py`).
- No real project, client, system or area-specific detail anywhere in the skill or its logs; examples are invented. Reviewed by reading: no script can recognise every project name.

## Optional exchange

- Build and verify scoped releases (`publishing-ontologies` → references/semantic-interoperability.md) for OWL, SKOS, JSON-LD, SHACL and SQLite. Check the fidelity report before use.
- Replay PostgreSQL and Fuseki integrations (`publishing-ontologies` → references/exchange-services.md) only on disposable resources. Default finalize and query remain local.

## Not covered

- Running a reasoner, verifying cryptographic review freshness, enforcing live runtime approvals, and managing production graph databases are outside this skill. Exporting and querying the area's own `ontology.graph.json` is in scope.
