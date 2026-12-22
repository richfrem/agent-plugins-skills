# Resource index

Owned resources for managing-vector-db. Run commands from the skill root, with the consumer
project selected separately. These are links to canonical files, not copies.

## Contents

- [References](#references)
- [Scripts and verification](#scripts-and-verification)
- [Dependencies](#dependencies)

## References

Start with [workload and model selection](selection.md). Use [generic local workflows](local-indexes.md) with [local profile examples](examples/local-profiles.json). Read [how the scripts fit together](architecture.md) before changing them. The launch guide is for Chroma servers only.

- [references/acceptance-criteria.md](acceptance-criteria.md)
- [references/dependencies.md](dependencies.md)
- [references/diagrams/architecture_sequence.mmd](diagrams/architecture_sequence.mmd)
- [references/diagrams/deployment_model.mmd](diagrams/deployment_model.mmd)
- [references/examples/vector_manifest.json](examples/vector_manifest.json)
- [references/examples/vector_profiles.json](examples/vector_profiles.json)
- [references/interactive-setup.md](interactive-setup.md)
- [references/rag_design_choices.md](rag_design_choices.md)
- [references/stabilizers/README.md](stabilizers/README.md)
- [references/stabilizers/vector_consistency_check.md](stabilizers/vector_consistency_check.md)
- [references/vector-db-audit.md](vector-db-audit.md)
- [references/vector-db-cleanup.md](vector-db-cleanup.md)
- [references/vector-db-ingest.md](vector-db-ingest.md)
- [references/vector-db-launch-acceptance-criteria.md](vector-db-launch-acceptance-criteria.md)
- [references/vector-db-launch.md](vector-db-launch.md)
- [references/vector-db-search-acceptance-criteria.md](vector-db-search-acceptance-criteria.md)
- [references/vector-db-search-fallback-tree.md](vector-db-search-fallback-tree.md)
- [references/vector-db-search.md](vector-db-search.md)

## Scripts and verification

See [what each one does](architecture.md#layers).

- [scripts/select_vector.py](../scripts/select_vector.py)
- [scripts/select_files.py](../scripts/select_files.py)
- [scripts/configure.py](../scripts/configure.py)
- [scripts/migrate_profiles.py](../scripts/migrate_profiles.py)
- [scripts/vector.py](../scripts/vector.py)
- [scripts/ingest.py](../scripts/ingest.py)
- [scripts/query.py](../scripts/query.py)
- [scripts/audit_vector.py](../scripts/audit_vector.py)
- [scripts/cleanup.py](../scripts/cleanup.py)
- [scripts/vector_consistency_check.py](../scripts/vector_consistency_check.py)
- [scripts/index.py](../scripts/index.py)
- [scripts/backend.py](../scripts/backend.py)
- [scripts/preparers.py](../scripts/preparers.py)
- [scripts/embedders.py](../scripts/embedders.py)
- [scripts/stores.py](../scripts/stores.py)
- [scripts/store_exact.py](../scripts/store_exact.py)
- [scripts/store_chroma.py](../scripts/store_chroma.py)
- [scripts/vector_config.py](../scripts/vector_config.py)
- [scripts/vector_types.py](../scripts/vector_types.py)
- [scripts/project_files.py](../scripts/project_files.py)
- [scripts/ingest_code_shim.py](../scripts/ingest_code_shim.py)
- [scripts/console.py](../scripts/console.py)
- [scripts/constants.py](../scripts/constants.py)

## Dependencies

- [Local intent](../requirements-local.in) and [local lock](../requirements-local.txt)
- Chroma workflow files follow.

- [Chroma intent](../requirements-chroma.in) and [Chroma lock](../requirements-chroma.txt)
- [requirements.in](../requirements.in)
- [requirements.txt](../requirements.txt)
