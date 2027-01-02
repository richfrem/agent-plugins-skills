---
name: using-digital-brain
plugin: agent-memory
description: >
  Works with the owner's partitioned SQLite Digital Brain (`knowledge` and `personal`)
  backed by local FastEmbed semantic search and linked to richfrem/secure-agent-host.
  Use when capturing, searching, reviewing, onboarding repos into, or setting up the
  owner's Digital Brain across local Mac tools or Hermes. Not for generic repo vector
  indexes (use managing-vector-db), Obsidian vaults/wikis (use managing-obsidian-vaults),
  per-file repo summary ledgers (use managing-rlm-cache), or procedural agent session
  memory (use memory-management).
allowed-tools: Bash, Read, Write
---

# Using Digital Brain (`using-digital-brain`)

Coordinates the owner's partitioned SQLite Digital Brain (`~/DigitalBrain/knowledge/brain.sqlite` and `~/DigitalBrain/personal/brain.sqlite`) alongside its companion envelope repository: [richfrem/secure-agent-host](https://github.com/richfrem/secure-agent-host).

## Contents

- [Constraints](#constraints) • [How It Differs](#how-it-differs) • [Workflow](#workflow) • [Quick Start](#quick-start) • [Verification](#verification) • [References](#references)

## Constraints

1. **Strict partition separation:** `knowledge` (non-personal repos, work, projects, ideas, research) and `personal` (private notes, health, investing) live in separate SQLite databases with separate vector stores (`recall/vectors.sqlite`). Never mix partitions or run combined search.
2. **Hermes sandbox boundary:** Hermes writes only to its Zone 3 working copy (`/sandbox/hermes-data/library/brain.sqlite`). Host pulls plain text one-way into `knowledge/brain.sqlite`. Read-only Hermes search over `knowledge` and `personal` goes through the planned host-side endpoint (`mode=ro`, top-K snippets, logged, rate-limited — ADR `0034`).
3. **Local-only embeddings:** Use offline `FastEmbed` (`BAAI/bge-small-en-v1.5`, 384-dim float32, `local_files_only=True`). Never send Digital Brain content to cloud embedding APIs.
4. **No duplicate code:** The canonical SQLite engine (`knowledge_store.py`, `knowledge_vectors.py`, `knowledge_search.py`), Hermes receipt bridge, and `brain_web.py` live in `secure-agent-host`. Do not fork or copy them into `agent-memory`.
5. **No private data in repos:** Never commit Digital Brain records, receipts, or personal notes into git.

## How It Differs

| Skill | Scope |
| :--- | :--- |
| **`using-digital-brain`** *(this skill)* | Owner's partitioned library (`knowledge` & `personal`) linked to `secure-agent-host` |
| `managing-vector-db` | Generic repo vector backend selector/index (NPZ / SQLite / ChromaDB) — no partitions or receipts |
| `managing-obsidian-vaults` | Markdown vaults, wikis, Canvas, and graph views (optional browsing layer only) |
| `managing-rlm-cache` | Per-file summary ledger cache for repo files |
| `memory-management` | Procedural 3-layer agent session memory (not owner library history) |

## Workflow

1. **Pick one partition** (`--knowledge` or default `personal`) before capturing, searching, or curating.
2. **Local Mac operations:** Run `managing-digital-brain`'s `knowledge.py` from `secure-agent-host` (see [setup-and-architecture.md](references/setup-and-architecture.md)).
3. **Local zero-AI browsing (Mac only):** Open `view.html` or run `brain_web.py` on `127.0.0.1` (`mode=ro`, not remote — ADR `0024`).
4. **Onboarding other repos/projects (planned):** Follow the partition rules in [setup-and-architecture.md](references/setup-and-architecture.md) so non-personal docs go to `knowledge/` only.

## Quick Start

1. Check `~/DigitalBrain/knowledge/brain.sqlite` and its separate `recall/vectors.sqlite` exist.
2. Run `knowledge.py` from the `secure-agent-host` repo root (commands and setup in [setup-and-architecture.md](references/setup-and-architecture.md)).
3. Select exactly one partition (`--knowledge` or default `personal`) per operation.

## Verification

- Confirm partition identity: `sqlite3 ~/DigitalBrain/knowledge/brain.sqlite "SELECT * FROM meta;"` returns `partition|knowledge`.
- Confirm vector store exists and stays separate: `~/DigitalBrain/knowledge/recall/vectors.sqlite`.
- Never mark `personal/brain.sqlite` live until created and verified locally.

## References

- [Setup, architecture linkages, ADRs, and diagrams](references/setup-and-architecture.md)
- Companion repo: [richfrem/secure-agent-host](https://github.com/richfrem/secure-agent-host)
