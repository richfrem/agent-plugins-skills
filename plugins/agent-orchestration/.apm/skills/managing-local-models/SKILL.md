---
name: managing-local-models
plugin: agent-orchestration
description: >
  Discovers, lists, hashes, downloads, removes, switches, and chats with locally hosted
  LLM weights (GGUF and MLX) across llama-server, Splash, and mlx_lm.server, with or
  without cli-agent. Use when the user asks what local models are installed, to download
  or remove a model, switch models, set up llama-server/Splash/MLX, or chat with a local
  model. Not for dispatching tasks to an already-running backend (use cli-agent),
  operating the secure-agent-host LaunchDaemon envelope (use running-agent-sandboxes),
  or querying the Digital Brain (use using-digital-brain).
allowed-tools: Bash, Read, Write
---

# Managing Local Models (`managing-local-models`)

Manages local LLM files on disk (default `~/models`) and helps set up, switch, and chat with one local model server at a time across GGUF and MLX formats.

## Contents

- [Constraints](#constraints) • [How It Differs](#how-it-differs) • [Workflow](#workflow) • [Quick Start](#quick-start) • [Verification](#verification) • [References](#references)

## Constraints

1. **One large model at a time:** Stop the active model server before starting another so unified memory does not exhaust or swap heavily.
2. **Loopback only:** Bind local model servers to `127.0.0.1` (or a restricted Unix socket) — never `0.0.0.0`.
3. **Never download untrusted code:** Exclude `*.py` when downloading MLX snapshots, pin revisions, and verify SHA-256 checksums before use.
4. **Confirm before destructive actions:** `remove` is dry-run by default, refuses symlinks, and requires explicit `--yes` after user confirmation.
5. **Respect envelope auth rules:** Unauthenticated `ollama` and standalone `mlx_lm.server` must **never** be used inside `secure-agent-host` (see [secure-agent-host-integration.md](references/secure-agent-host-integration.md)).

## How It Differs

| Skill | Scope |
| :--- | :--- |
| **`managing-local-models`** *(this skill)* | Inventory, download, hash, remove, backend setup, switching, and quick chat with local models |
| `cli-agent` | Dispatches bounded tasks to already-running backends (cloud or local `cli=llama`) |
| `running-agent-sandboxes` | Operates `secure-agent-host`'s four-account `agentmodel` LaunchDaemon, relay, and preflight |
| `managing-huggingface-assets` | Generic Hugging Face Hub uploads/downloads with rate-limit backoff (use for HF auth/sync workflows) |
| `using-digital-brain` | Works with the partitioned SQLite Digital Brain (uses FastEmbed ONNX, not the chat model) |

## Workflow

1. **List installed models and backends:** Run `python3 scripts/local_models.py list` and `backends`.
2. **Download / verify:** Preview with `download` (confirm publisher, size, license), or use `managing-huggingface-assets` for authenticated HF snapshots with rate-limit backoff, then verify with `hash`.
3. **Switch & serve:** Stop the current server, start the chosen backend (`llama-server`, `splash`, or `mlx_lm.server` outside `secure-agent-host`) using [backends-and-switching.md](references/backends-and-switching.md).
4. **Chat:** Use `python3 scripts/local_models.py chat` directly (no `cli-agent` needed), or route bounded tasks via `cli-agent` (`cli=llama`).
5. **Remove:** Preview with `remove <path>`, then run with `--yes` only after confirmation.

## Quick Start

```bash
python3 scripts/local_models.py list
python3 scripts/local_models.py backends
python3 scripts/local_models.py hash ~/models/audit/qwen4-original/UD-Q4_K_M
python3 scripts/local_models.py download --repo REPO --revision REV --dest ~/models/MODEL --format gguf --file FILE.gguf
python3 scripts/local_models.py remove ~/models/OLD_MODEL
python3 scripts/local_models.py chat --port 8090 --model MODEL --prompt "Say hello in one sentence."
```

## Verification

- `python3 -m unittest discover -s tests -p "test_*.py"` passes inside this skill folder.
- Every downloaded weight file has its SHA-256 recorded and checked before serving.

## References

- [Backends, switching, and chat guide (`llama-server`, `splash`, `mlx_lm.server`)](references/backends-and-switching.md)
- [`secure-agent-host` and `using-digital-brain` integration](references/secure-agent-host-integration.md)
