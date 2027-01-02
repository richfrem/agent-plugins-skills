# Integration with `secure-agent-host` and `using-digital-brain`

## Contents

- [Boundary With `secure-agent-host`](#boundary-with-secure-agent-host) • [Links to `secure-agent-host`](#links-to-secure-agent-host) • [Boundary With `using-digital-brain`](#boundary-with-using-digital-brain)

## Boundary With `secure-agent-host`

`managing-local-models` is **generic** (list, hash, download, remove, switch, chat across any repo). When operating inside [richfrem/secure-agent-host](https://github.com/richfrem/secure-agent-host), hand off daemon and security wiring to **`running-agent-sandboxes`**:

- **Mandatory auth:** `secure-agent-host` accepts **only** authenticated local servers (`llama-server`, or `splash` once verified) running under the dedicated `agentmodel` OS account (`127.0.0.1:18001`). Never point it at unauthenticated `ollama` or standalone `mlx_lm.server`.
- **No automatic fallback:** Profile selection in `architecture/baseline.json` is explicit (`preflight_check.py`).
- **Four-account switch:** Stop, update `MODEL_NAME`/`MODEL_FOLDER`/`MODEL_FILE` in `install_four_account_daemons.py`, run `preflight_check.py`, reinstall, start, and verify live `401`/`200` gates.

## Links to `secure-agent-host`

- [Switching models guide (`docs/guides/switching_models.md`)](https://github.com/richfrem/secure-agent-host/blob/main/docs/guides/switching_models.md)
- [Local model requirements (`docs/guides/local_model.md`)](https://github.com/richfrem/secure-agent-host/blob/main/docs/guides/local_model.md)
- [ADR 0013: Backend-agnostic local model server & key handling](https://github.com/richfrem/secure-agent-host/blob/main/architecture/decisions/0013-model-server-and-its-key.md)
- [ADR 0015: Authenticated inference profiles (swappable backends)](https://github.com/richfrem/secure-agent-host/blob/main/architecture/decisions/0015-authenticated-inference-profiles.md)
- [ADR 0028: Local model request limits](https://github.com/richfrem/secure-agent-host/blob/main/architecture/decisions/0028-local-model-request-limits.md)
- [ADR 0038: Optional per-user cloud model fallback](https://github.com/richfrem/secure-agent-host/blob/main/architecture/decisions/0038-optional-cloud-model-fallback.md)

## Boundary With `using-digital-brain`

The `agent-memory` plugin's **`using-digital-brain`** skill covers the partitioned SQLite Digital Brain (`knowledge` and `personal`). Digital Brain embeddings use a small pinned **offline FastEmbed ONNX model** (`BAAI/bge-small-en-v1.5`, ~66 MB, stored under `~/Library/Application Support/secure-agent-host/fastembed-models/`) — **not** the chat LLM weights managed by this skill.
