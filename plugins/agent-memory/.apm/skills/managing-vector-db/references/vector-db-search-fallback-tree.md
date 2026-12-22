# Retrieval recovery by backend

1. Resolve the consumer root, scope and named profile. If the backend is unknown, stop and [inspect the selection](selection.md). Never silently change storage, model or classification. An existing untagged legacy profile uses Chroma.
2. For application-owned indexes, use the owner's audit and refresh workflow. If visibility is uncertain, return no evidence. When only embeddings are unavailable report any lexical fallback explicitly.
3. For [local adapters](local-indexes.md), check the local dependency lock, input readability, output ownership, model cache and revision. Run a read-only audit. Preview sync and review any removals before applying. If dimensions or format changed, use a fresh destination.
4. For Chroma, verify the configured manifest and collection. Check the Chroma dependency lock for LangChain or SQLite runtime errors. Only server profiles need [localhost service diagnostics](vector-db-launch.md). Do not start a server for an in-process collection. An unreachable server stops the command; it never falls back to a local store.
5. On zero results report the profile, authorized scope, filters and coverage gaps. Check a known positive example and distinguish an unavailable index from a genuine miss. Never inspect backing files as a search shortcut.
