# Managing Aliases

An alias maps another name for a system, term or concept (acronym, full name, legacy name, document spelling) to one canonical node. Use aliases so search, Q&A and the graph find one node however a source spells it.

## Contents

- [When to use](#when-to-use) • [File format](#file-format) • [Workflow](#workflow) • [Importing a registry](#importing-a-registry) • [Rules](#rules) • [Verify](#verify)

## When to use

- The same system appears under several names across sources (e.g. `CEIS`, `Civil Electronic Information System`).
- A node was renamed or duplicated and one id should replace another.
- An organisation keeps a name registry (an app inventory or alias mapping) that is relevant to this area.

An alias source belongs to one area. Do not assume a registry fits another ontology; check that its systems actually appear in the area before importing.

## File format

`<area>/aliases.json` (see [assets/aliases-template.json](../assets/aliases-template.json)). Keys are node ids; values are lists of `{literal_form, predicate}`.

- `exact`: same thing. Used by `query_ontology.py` for an exact-match tier and exported on graph nodes as `aliases`.
- `related`: weak hint. Exported as `weak_aliases`; never merges nodes.
- An entry with `replaced_by`, or a `literal_form` containing `:`, maps an old node id to a canonical id when `ingest_claims.py` merges.

Aliases never create nodes or assertions. They only add names to nodes that already exist.

## Workflow

1. Decide whether the area needs aliases: list the systems and the spellings seen in sources.
2. Copy the template to `<area>/aliases.json`, or edit the existing file by hand for a few names.
3. For a registry, run `scripts/import_aliases.py` (below).
4. Register the registry in the area's source list (what it is, its revision or hash).
5. Validate, re-export the graph and check with a search by alias.

## Importing a registry

```bash
python3 scripts/import_aliases.py --area-dir <area> --source <registry.json> [<more.json> ...] --dry-run
python3 scripts/import_aliases.py --area-dir <area> --source <registry.json> [<more.json> ...]
```

Accepted registry shapes: a list, or an object holding a list under `aliases`, `entries`, `applications` or `systems`. Entry keys: canonical `canonicalName` / `canonical` / `name`; acronym `acronym` / `abbreviation`; variants `matchNames` / `aliases` / `variants` / `synonyms`.

- A node is matched only when its bare id equals an entry's compacted canonical name or acronym. Variants are added to the matched node and never select one.
- A name claimed by more than one entry is printed under `ambiguous` and skipped. Resolve it by hand in `aliases.json`.
- Existing entries are kept; re-running is idempotent. Always `--dry-run` first.

## Rules

- Prefer a few reliable `exact` aliases over many guesses. Use `related` when unsure.
- Do not alias a document section or topic to a system; sections are sources, not systems.
- Never invent an expansion. If an acronym is unknown, leave it out and ask.
- Aliases are drafted by the agent; they are not human-validated.

## Verify

```bash
python3 scripts/validate_ontology.py --manifest <area>/ontology-area.yaml --strict-provenance
python3 scripts/export_ontology_graph.py --manifest <area>/ontology-area.yaml
python3 scripts/query_ontology.py --manifest <area>/ontology-area.yaml --query "<an alias>" --json
```

The search for an alias should return the canonical node.
