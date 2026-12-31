# Local LLM CLI Dispatch

Dispatches bounded tasks directly to local inference runners — either `llama-server` at `http://localhost:8089` or native Apple Silicon MLX (`mlx-lm`) at `http://127.0.0.1:8080/v1` — with no routing proxy, no cloud API, and 2–5s typical response.

> **Apple Silicon Reference**: For native Apple Silicon Metal acceleration using MLX (`mlx-community/Qwen2.5-Coder-7B-Instruct-4bit`, 4.43 GB RAM footprint), see [local-mlx-apple-silicon.md](local-mlx-apple-silicon.md).

## Constraints & Requirements

- **Prerequisites**: Server must be active (`curl -s http://localhost:8089/health` for llama-server, or `curl -s http://127.0.0.1:8080/v1/models` for MLX).
- **Latency Threshold**: Mode B validation requires sub-5s latency for typical bounded prompts.
- **Token Budget**: Keep prompts lean (<2,000 tokens) and instructions specific; default `max_tokens=120`.
- **Sub-Agent Isolation**: Because `--cli llama` dispatches HTTP requests directly without CLI-level sandboxing, you must append the verbatim isolation instruction to the prompt:
  > "You are operating as an isolated sub-agent. Do NOT use tools. Do NOT access filesystem. Only use the provided input."

## Workflow

1. **Health Check**: `curl -s http://localhost:8089/health` must return `{"status":"ok"}`; otherwise start `python3 scripts/run_server.py`.
2. **Select Persona**: Choose a persona file from `<personas>/` (see SKILL.md *Personas*), or `/dev/null` for none.
3. **Dispatch**: Run `scripts/run_agent.py` with `--cli llama` and a bounded `--max-tokens`.
4. **Inspect**: Verify exit 0 and that the output file contains the completed response.

## Dispatch Syntax

```bash
python3 scripts/run_agent.py <PERSONA_FILE> <INPUT_FILE> <OUTPUT_FILE> "<INSTRUCTION>" --cli llama
```

## Verification & Smoke Test

Validate server health and run the `/dev/null` smoke test:

```bash
# 1. Health check
curl -s http://localhost:8089/health

# 2. Smoke test (/dev/null inputs, expect fast response <= 5s)
python3 scripts/run_agent.py /dev/null /dev/null /tmp/test.md "Say hello in one word." --cli llama
cat /tmp/test.md
```

## Example

```bash
python3 scripts/run_agent.py <personas>/refactor-expert.md target.py review.md "List top 3 issues concisely." --cli llama
```

## Pairing Codex CLI with Local `llama-server` (Interactive / Workspace-Write)

When you want Codex CLI's tool loop (`-s workspace-write -a on-request`) backed by a local `llama-server` instead of cloud OpenAI auth:

1. **Start `llama-server` on `127.0.0.1`** with a single large context slot (`--parallel 1`, Q8 KV cache) and **omit `--reasoning off`** (Codex sends `reasoning_effort=low`, which clashes with `--reasoning off` in Qwen's Jinja template and triggers HTTP 500):

```bash
KEYDIR="$HOME/.cache/local-audit-model"
mkdir -p "$KEYDIR" && chmod 700 "$KEYDIR"
[ -f "$KEYDIR/key" ] || (umask 077; openssl rand -hex 32 > "$KEYDIR/key")

llama-server \
  --model ~/models/audit/qwen4-cyber/Qwen4-35B-A3B-Cyber-Q4_K_M-00001-of-00002.gguf \
  --host 127.0.0.1 --port 8090 --api-key-file "$KEYDIR/key" \
  --no-webui --offline --jinja --flash-attn on \
  -ctk q4_0 -ctv q4_0 -ngl 99 -c 131072 --parallel 1
```
*(Using `q4_0` KV cache at `-c 131072` keeps roughly the same ~1.5–2 GB KV footprint as `q8_0` at `65536`, avoiding swap pressure when containers run alongside `llama-server`.)*

2. **Isolate `CODEX_HOME` and declare the context window** so Codex does not fall back to `~/.codex/auth.json` (ChatGPT account error: *"model is not supported when using Codex with a ChatGPT account"*) and auto-compacts before hitting `context_limit`:

```bash
CODEX_DIR="$HOME/.cache/local-audit-model/codex-home"
mkdir -p "$CODEX_DIR"
cat > "$CODEX_DIR/config.toml" <<'TOML'
model = "qwen4-cyber"
model_provider = "local_llama"
model_context_window = 131072
model_auto_compact_token_limit = 100000

[model_providers.local_llama]
name = "Local llama-server"
base_url = "http://127.0.0.1:8090/v1"
env_key = "LOCAL_AUDIT_KEY"
requires_openai_auth = false
TOML
```

3. **Use a thin `./run-codex.sh` wrapper** in the target workspace (`exec codex -C "$(cd "$(dirname "$0")" && pwd)" -s workspace-write -a on-request "$@"`). Because `codex` accepts `[PROMPT]` directly, you can launch a clean, workspace-scoped session per task in one command and append inline hints without editing the prompt file:

```bash
cd /path/to/workspace
./run-codex.sh "Follow the instructions and rules in prompts/01-task.md exactly. Stay strictly read-only, mask all credentials, and write the report to results/01-result.md."
```

For **non-interactive / orchestrated runs** (`codex exec`) inside a workspace that is not a git repository (such as an external audit folder), add `--skip-git-repo-check`:

```bash
CODEX_HOME="$CODEX_DIR" LOCAL_AUDIT_KEY="$(cat "$HOME/.cache/local-audit-model/key")" \
codex exec --skip-git-repo-check -C /path/to/workspace -s workspace-write "<bounded read-only prompt>"
```

- Always scope to **one task per fresh session** (`-C <workspace>` avoids sandbox write-outside-workspace retries that exhaust context).
- Review every command before approving (`-a on-request`); never point this mode at production environments.
