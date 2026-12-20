# Preserving structured evidence across a migration

Use this workflow for a producer with a record-based JSON revision and an explicit field profile. It supplements the [structured handoff](../assets/structured-handoff.schema.json). Ordinary structured imports remain available. Confirm the selected area, scope, permissions and classification first. Use an isolated area for rehearsals.

## Design and ownership

The producer owns the source format, validation, reference semantics, mapping profile and original projections. This skill owns reconstruction, comparison and import through the existing structured receiver. Each snapshot is an internal evidence index alongside the manifest. It can include sensitive diagram text, identifiers and source locators. Keep it at the source's most restrictive classification, out of published exports. Preserve source files and revisions separately. The snapshot does not archive external binaries.

A fact addresses a field by its typed JSON path, retains list order and binds its native predicate to the source value. Empty containers and null are distinct from absent fields. Links retain direction, parent context, source path, citation and qualifier. A link in this index can be unknown, inferred or proposed. It never confers approval or executable permission. Any given identity is local to its collection, parent and snapshot. Resolve cross-source identity through [vocabulary review](vocabulary-review.md). Preserve an enduring business identity separately from dated evidence about it.

Model the selected questions first. For example, the same question about who authorized a change can apply to deployments or account requests. Select existing classes and allowed predicates before proposing new ones. A producer's relationship wording describes evidence. A governed ontology relationship requires its own type check, citation and review. A recorded approval step does not satisfy an actual approval gate.

## Profile contract

- `fields` maps dot-delimited field paths to nonempty evidence predicates. Omit array indices. Declare containers and leaves. Populated containers are represented by their descendant paths.
- `dynamic` lists open maps whose keys are data. Nested map keys and positions remain in fact paths, including punctuation.
- `identity_collections` lists arrays with unique local string IDs under `id`. `references` maps a field containing an ID array to a sibling collection of the parent. For example `tasks.after` can target `tasks` with predicate `requires`.
- `relations` maps a collection of triples to the literal field names for source, target, predicate and the common endpoint collection. Unresolved references stop conversion.
- `citations` and `qualifier` name the locator and uncertainty fields. `scope` lists record properties required to match the bundle scope. Map additional evidence sources in their owning adapters.
- The bundle revision must equal SHA-256 of the record serialized by Python JSON with sorted keys, ASCII escaping and compact separators. Keep the profile and bundle with their revision. A changed profile creates a separate snapshot.

## Run and verify

Run from the skill with the selected file paths. Use the snapshot filename returned by import relative to the manifest's directory.

```sh
python3 scripts/evidence_snapshot.py import --manifest "$MANIFEST" --bundle "$BUNDLE" --record "$RECORD" --profile "$PROFILE" --dry-run
python3 scripts/evidence_snapshot.py import --manifest "$MANIFEST" --bundle "$BUNDLE" --record "$RECORD" --profile "$PROFILE"
python3 scripts/evidence_snapshot.py check --snapshot "$SNAPSHOT" --record "$RECORD" --profile "$PROFILE" --manifest "$MANIFEST" --bundle "$BUNDLE"
python3 scripts/evidence_snapshot.py query --snapshot "$SNAPSHOT" --predicate "$PREDICATE"
python3 scripts/evidence_snapshot.py restore --snapshot "$SNAPSHOT"
```

Import preflights reconstruction before calling the existing importer. The second command performs the merge once. Do not separately import the same bundle. The operation spans multiple files, so a post-write failure requires inspection and a rerun before closure. No transaction rollback is implied. Exit 1 means a failed comparison or rejected handoff. Exit 2 means a malformed input or processing error. A dry run creates no snapshot.

For historical snapshots omit both manifest and bundle from check. Including both checks the **latest** import's assertion fingerprints, sources, pending overrides, alias proposals, gaps and bundle receipt. Human decisions remain under existing review rules. Existing preferred descriptions can differ from producer text. Reconcile those differences separately. Restore emits the original JSON to stdout. Never overwrite supplied evidence.

## Retirement boundary

Reconstruction proves source preservation. It does not prove native ontology coverage. Require the same competency answers through ordinary area queries, dated views, human decision preservation and rendering parity before retiring a specialist adapter. Run finalize, review any identity conflicts or omitted links, and verify the output classification. Do not equate an unchanged count or a matching snapshot digest with semantic approval.
