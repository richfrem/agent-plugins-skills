# Retrieval design choices

Start with [the interview](selection.md). Separate text preparation, encoding, storage, ranking and evidence verification. Record independent settings for each collection.

| Input | Preparation | Retrieval and verification |
|---|---|---|
| File collections with parent context | Chroma workflow splits searchable passages and preserves parent IDs | Match children and inspect the source parent |
| Curated records | [Local adapters](local-indexes.md) accept authorized passages and stable IDs | Rank by exact cosine and resolve IDs to source records |
| Structured evidence | Keep visibility, overrides and citations with the owner | Compare lexical, semantic and combined rankings under the same budget |
| Saved questions | Index eligible wording separately | Similarity suggests a candidate. Verify scope and supporting evidence before reuse |

Keep exact identifiers and explicit constraints. When vocabulary differs, test paraphrases. If relevant passages arrive too low, compare reranking approaches before increasing infrastructure. Measure wrong matches and missing facts alongside recall. Never treat generated text as evidence.

Changing stores requires a new destination and a verified cutover. Changing the embedding model, tokenizer or preparation also requires re-embedding. Preserve a rollback profile and never reuse one backend's internal files in another.

See [workflow](diagrams/architecture_sequence.mmd) and [deployment options](diagrams/deployment_model.mmd).
