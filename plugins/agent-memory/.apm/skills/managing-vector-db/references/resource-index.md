# Resource index

Owned resources for managing-vector-db. Run commands from the skill root, with the consumer
project selected separately. These are links to canonical files, not copies.

## Contents

- [References](#references)
- [Scripts and verification](#scripts-and-verification)
- [Dependencies](#dependencies)

## References

Start with [workload and model selection](selection.md). Use [generic local workflows](local-indexes.md) with [local profile examples](examples/local-profiles.json). Read [how the scripts fit together](architecture.md) before changing them. The init, bootstrap and launch guides are for Chroma only.

- [references/acceptance-criteria.md](acceptance-criteria.md)
- [references/dependencies.md](dependencies.md)
- [references/diagrams/architecture_sequence.mmd](diagrams/architecture_sequence.mmd)
- [references/diagrams/deployment_model.mmd](diagrams/deployment_model.mmd)
- [references/examples/vector_knowledge_manifest.json](examples/vector_knowledge_manifest.json)
- [references/examples/vector_profiles.json](examples/vector_profiles.json)
- [references/interactive-setup.md](interactive-setup.md)
- [references/rag_design_choices.md](rag_design_choices.md)
- [references/stabilizers/README.md](stabilizers/README.md)
- [references/stabilizers/vector_consistency_check.md](stabilizers/vector_consistency_check.md)
- [references/vector-db-audit.md](vector-db-audit.md)
- [references/vector-db-bootstrap-guide.md](vector-db-bootstrap-guide.md)
- [references/vector-db-cleanup.md](vector-db-cleanup.md)
- [references/vector-db-ingest.md](vector-db-ingest.md)
- [references/vector-db-init-acceptance-criteria.md](vector-db-init-acceptance-criteria.md)
- [references/vector-db-init.md](vector-db-init.md)
- [references/vector-db-launch-acceptance-criteria.md](vector-db-launch-acceptance-criteria.md)
- [references/vector-db-launch.md](vector-db-launch.md)
- [references/vector-db-search-acceptance-criteria.md](vector-db-search-acceptance-criteria.md)
- [references/vector-db-search-fallback-tree.md](vector-db-search-fallback-tree.md)
- [references/vector-db-search.md](vector-db-search.md)

## Scripts and verification

- [Workload selector](../scripts/select_vector.py)
- [Local setup](../scripts/configure_local.py)
- [Profile dispatcher](../scripts/vector.py)
- [Backend interface](../scripts/backend.py)
- [NumPy and SQLite backend](../scripts/local_store.py)
- [Chroma backend](../scripts/chroma_backend.py) and [storage](../scripts/chroma_store.py)
- [File discovery and reading](../scripts/project_files.py)

- [scripts/audit_vector.py](../scripts/audit_vector.py)
- [scripts/cleanup.py](../scripts/cleanup.py)
- [scripts/constants.py](../scripts/constants.py)
- [scripts/ingest.py](../scripts/ingest.py)
- [scripts/ingest_code_shim.py](../scripts/ingest_code_shim.py)
- [scripts/init.py](../scripts/init.py)
- [scripts/query.py](../scripts/query.py)
- [scripts/vector_config.py](../scripts/vector_config.py)
- [scripts/vector_consistency_check.py](../scripts/vector_consistency_check.py)

## Dependencies

- [Local intent](../requirements-local.in) and [local lock](../requirements-local.txt)
- Chroma workflow files follow.

- [Chroma intent](../requirements-chroma.in) and [Chroma lock](../requirements-chroma.txt)
- [requirements.in](../requirements.in)
- [requirements.txt](../requirements.txt)
