# Digital Brain Setup, Architecture Linkages & Diagrams

How `agent-memory`'s **`using-digital-brain`** skill connects to the companion repository [richfrem/secure-agent-host](https://github.com/richfrem/secure-agent-host).

## Contents

- [Three Databases & Trust Boundaries](#three-databases--trust-boundaries) • [Setup Checklist](#setup-checklist) • [Key ADRs in `secure-agent-host`](#key-adrs-in-secure-agent-host) • [Architecture Diagrams](#architecture-diagrams) • [Planned Work](#planned-work)

## Three Databases & Trust Boundaries

| Database | Zone | Purpose | Access |
| :--- | :--- | :--- | :--- |
| `~/DigitalBrain/knowledge/brain.sqlite` | Zone 1: Restricted | Non-personal repos, work, projects, ideas, research | Local CLI (`--knowledge`), `brain_web.py` (`127.0.0.1`, Mac only), one-way pull from Hermes, planned RO search endpoint (`0034`) |
| `~/DigitalBrain/personal/brain.sqlite` | Zone 1: Restricted | Private notes (health, investing, personal) | Local CLI (default); planned RO search endpoint (`0034`). **Not yet created on disk** |
| `/sandbox/hermes-data/library/brain.sqlite` | Zone 3: Sandbox | Hermes's read/write working copy | Hermes `/idea`, `/research`, `/search`, `/show` only; replicated one-way to `knowledge` |

Each Zone 1 database pairs with its own rebuildable `recall/vectors.sqlite` (`FastEmbed` `BAAI/bge-small-en-v1.5`, 384 float32 dims, `local_files_only=True`).

## Setup Checklist

1. Clone [richfrem/secure-agent-host](https://github.com/richfrem/secure-agent-host).
2. Read the design and plan:
   - Design: [`architecture/digital_brain.md`](https://github.com/richfrem/secure-agent-host/blob/main/architecture/digital_brain.md)
   - Plan: [`docs/planning/digital_brain.md`](https://github.com/richfrem/secure-agent-host/blob/main/docs/planning/digital_brain.md)
   - Live status: [`docs/planning/status.md`](https://github.com/richfrem/secure-agent-host/blob/main/docs/planning/status.md)
3. Follow the `managing-digital-brain` skill inside `secure-agent-host` to install `brain-venv`, verify the local FastEmbed ONNX model path, and register `WatchPaths` auto-ingest (`knowledge_schedule.py`).
4. Run queries and curation against one explicit partition at a time (`--knowledge` or default `personal`).

## Key ADRs in `secure-agent-host`

- [0019: Persistent assistant and owner workspace](https://github.com/richfrem/secure-agent-host/blob/main/architecture/decisions/0019-persistent-assistant-and-owner-workspace.md) — 15-min plain-text pull + daily `.tar.gz` backup/restore
- [0023: Digital Brain storage](https://github.com/richfrem/secure-agent-host/blob/main/architecture/decisions/0023-digital-brain-storage.md) — 3-database separation of concerns
- [0024: Local-only Digital Brain viewer](https://github.com/richfrem/secure-agent-host/blob/main/architecture/decisions/0024-local-digital-brain-viewer.md) — `brain_web.py` on Mac loopback (`127.0.0.1`, not remote)
- [0025: SQLite vector backend](https://github.com/richfrem/secure-agent-host/blob/main/architecture/decisions/0025-sqlite-vector-backend.md) — per-partition `vectors.sqlite`
- [0026: Local FastEmbed embedding model](https://github.com/richfrem/secure-agent-host/blob/main/architecture/decisions/0026-local-fastembed-embedding-model.md) — `BAAI/bge-small-en-v1.5`, offline ONNX
- [0027: Hermes sandbox library and search](https://github.com/richfrem/secure-agent-host/blob/main/architecture/decisions/0027-hermes-sandbox-library-and-search.md) — shared engine inside Zone 3
- [0032: Prompt-injection defense in depth](https://github.com/richfrem/secure-agent-host/blob/main/architecture/decisions/0032-prompt-injection-defense-in-depth.md) — 6 containment layers incl. read-only search boundary
- [0033: Digital Brain partition naming](https://github.com/richfrem/secure-agent-host/blob/main/architecture/decisions/0033-digital-brain-partition-naming.md) — `knowledge` and `personal`
- [0034: Read-only Digital Brain search for Hermes](https://github.com/richfrem/secure-agent-host/blob/main/architecture/decisions/0034-read-only-digital-brain-search-for-hermes.md) — host-side `mode=ro` endpoint for both partitions (not yet built)

## Architecture Diagrams

All diagrams are maintained in `secure-agent-host/architecture/diagrams/`:

- [Logical view (`digital_brain.png`)](https://github.com/richfrem/secure-agent-host/blob/main/architecture/diagrams/digital_brain.png)
- [Physical view (`digital_brain_physical.png`)](https://github.com/richfrem/secure-agent-host/blob/main/architecture/diagrams/digital_brain_physical.png)
- [Capture & recall sequence (`digital_brain_sequence.png`)](https://github.com/richfrem/secure-agent-host/blob/main/architecture/diagrams/digital_brain_sequence.png)
- [User ↔ Hermes flows (`digital_brain_hermes_usage.png`)](https://github.com/richfrem/secure-agent-host/blob/main/architecture/diagrams/digital_brain_hermes_usage.png)
- [One-way host sync (`digital_brain_sync.png`)](https://github.com/richfrem/secure-agent-host/blob/main/architecture/diagrams/digital_brain_sync.png)
- [Local vs. remote use cases (`digital_brain_local_vs_remote.png`)](https://github.com/richfrem/secure-agent-host/blob/main/architecture/diagrams/digital_brain_local_vs_remote.png)
- [Whole-host overview (`overview.png`)](https://github.com/richfrem/secure-agent-host/blob/main/architecture/diagrams/overview.png)
- [Attack directions (`attack_directions.png`)](https://github.com/richfrem/secure-agent-host/blob/main/architecture/diagrams/attack_directions.png)

## Planned Work

- Create and test `~/DigitalBrain/personal/brain.sqlite`.
- Build the Zone 2 host-side read-only search endpoint (`mode=ro`, top-K snippets, audited, rate-limited) and update Hermes `/search` to query either `knowledge` or `personal` separately (ADR `0034`).
- Design onboarding for ingesting other local Mac repositories and project folders into `knowledge/` without mixing in `personal/`.
