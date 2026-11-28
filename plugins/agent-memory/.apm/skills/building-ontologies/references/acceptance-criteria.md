# Acceptance Criteria: Building Ontologies

## Contract

- No modelling starts until 5-10 competency questions are written and the user has confirmed them.
- Every entity, attribute, relationship, metric and action lists `serves` with known question ids. Questions that nothing serves are reported to the user, not hidden.
- The ontology file holds the schema (TBox) only. Instance data is referenced through `abox.source`, never embedded.
- Each attribute names one `source_of_truth`. A synonym term resolves to one entity.
- Axioms define meaning and are never used as gates. Every action lists closed-world guards as preconditions, a lifecycle transition and an approval decision; high-risk actions require human approval with a named role.
- Tool names, systems of record and approver roles come from the user or are recorded as unknown. They are never invented.
- Every element has `evidence` and `status`. `review` is empty until a person decides; the agent never sets it. Rejected and unreviewed elements are not promoted, and the unreviewed count is reported.
- The validator runs and reports before the file is called done. A pass means structure and traceability only, not that the definitions are right.

## Evidence

- `python3 scripts/validate_ontology.py assets/ontology-template.yaml` exits 0 with no errors.
- Each of these mutations of the template exits 1 with a matching error: embedded `instances`, fewer than 5 questions, an action without preconditions, a high-risk action without approval, a term shared by two entities, a transition missing from the lifecycle.
- Missing `evidence` or `status` warns, or errors with `--strict-provenance`. A bad `status`, a bad `review.outcome`, a review without `by` and `on`, or a corrected or rejected review without a `note` is an error. `--require-review` exits 1 while any element has no review outcome.
- A question that no element serves produces a warning and exit 0.
- `evals/evals.json` routes ontology requests to this skill and sends vector-database, graph-loading and skill-writing requests elsewhere. `evals/task-success.json` scenarios are static: they do not prove model behaviour until run against the intended models.

## Not covered

- Exporting to OWL or SHACL, running a reasoner and populating or querying a graph are outside this skill.
