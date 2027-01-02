# Backends, Switching, and Chatting

## Contents

- [Choose a Backend](#choose-a-backend) • [Download Safely](#download-safely) • [Serve Each Backend](#serve-each-backend) • [Switch Models](#switch-models) • [Chat With or Without `cli-agent`](#chat-with-or-without-cli-agent) • [Troubleshooting](#troubleshooting)

## Choose a Backend

| Backend | Formats | Hardware / OS | Native API key | Allowed in `secure-agent-host`? |
| :--- | :--- | :--- | :--- | :--- |
| **`llama-server`** | GGUF | Apple Silicon (M1+), Linux, Windows | Yes (`--api-key-file`) | **Yes** (active, verified) |
| **`splash`** | GGUF, MLX | Apple M3+, macOS 26.4+ | Yes (`SPLASH_API_KEY`) | Candidate (`NOT_TESTED`) |
| **`mlx_lm.server`** | MLX | Apple Silicon | **No** | **No** (use only outside `secure-agent-host`) |
| **Ollama** | GGUF | Cross-platform | **No** | **No** (loopback bypassable) |

## Download Safely

Always ask before downloading (state publisher, size, and license). Pin a revision, exclude `*.py` for MLX snapshots, and verify SHA-256 digests:

```bash
# Preview the exact command
python3 scripts/local_models.py download --repo REPO --revision REV --dest ~/models/NAME --format gguf --file FILE.gguf
python3 scripts/local_models.py download --repo REPO --revision REV --dest ~/models/NAME --format mlx

# Verify checksums after download
python3 scripts/local_models.py hash ~/models/NAME
```

Compare every digest against the publisher's checksum before serving. For authenticated Hugging Face snapshots or exponential backoff on rate limits, use the **`managing-huggingface-assets`** skill (`dev-utils`).

## Serve Each Backend

### `llama-server` (GGUF, authenticated)

```bash
KEYFILE="$(mktemp -d)/key"; (umask 077; openssl rand -hex 32 > "$KEYFILE")
llama-server --model ~/models/NAME/PART1.gguf --host 127.0.0.1 --port 8090 \
  --api-key-file "$KEYFILE" --no-webui --offline -c 16384
```

### `splash` (GGUF or MLX, Apple M3+ / macOS 26.4+)

```bash
# GGUF (stable for agent tool calling)
splash serve --model unsloth/Qwen4-35B-A3B-GGUF:UD-Q4_K_M

# MLX (raw Apple Silicon throughput; check for loops at temp 0)
splash serve --model unsloth/Qwen4-35B-A3B-MLX-4bit
```

### `mlx_lm.server` (MLX, standalone dev only — NO API key)

```bash
~/models/mlx-env/bin/python -m mlx_lm.server --model ~/models/NAME --host 127.0.0.1 --port 8091
```

## Switch Models

Stop the currently running server first (Ctrl+C, or `install_four_account_daemons.py stop` for `secure-agent-host`), confirm memory is freed, then start the next model. Never run two large models concurrently.

To reclaim disk space, preview first and only pass `--yes` after confirmation:

```bash
python3 scripts/local_models.py remove ~/models/OLD_MODEL
python3 scripts/local_models.py remove ~/models/OLD_MODEL --yes
```

## Chat With or Without `cli-agent`

- **Without `cli-agent` (direct loopback check):**
  ```bash
  python3 scripts/local_models.py chat --port 8090 --model MODEL --api-key-file "$KEYFILE" --prompt "Hello"
  ```
- **With `cli-agent` (bounded task delegation):** route to `cli=llama` against your running local OpenAI-compatible server using `cli-agent`.

## Troubleshooting

| Symptom | Fix |
| :--- | :--- |
| Unknown architecture | Update `llama.cpp` / `splash` / `mlx-lm` |
| Out of memory or heavy swap | Stop any other model server; try a smaller quant or lower `-c` |
| Empty answers | Model spent its output budget thinking — pass `--reasoning off` |
| `401` | Server and caller are using different API key files |
