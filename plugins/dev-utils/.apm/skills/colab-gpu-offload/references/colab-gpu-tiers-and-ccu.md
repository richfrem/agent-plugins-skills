# Google Colab Pro GPU Tiers, CCU Burn Rates & `colab-mcp` Reservation

## 1. Colab Pro / Gemini Pro Plan & CCU
- **Colab Pro**: Includes 100 Compute Units (CCU) per month (units expire after 90 days).
- **Idle time drains CCU**: Connected runtimes burn CCU continuously even when idle—always shut down when finished.
- **No guaranteed reservation**: Pro grants access/priority to higher-tier GPUs, not permanent reservations; if a pool is empty, `create_runtime` may return `FAILED_PRECONDITION` (capacity shortage or quota exhaustion).

## 2. Typical GPU Tiers & Burn Rates

Burn rates vary; always read the live rate from `colab usage` after allocation. TPUs (`V5E1`, `V6E1`) are not suitable for AWQ/GPTQ/GGUF (abliterated) models, which need CUDA.

| GPU Tier | VRAM | Typical Burn Rate | Best For |
|---|---|---|---|
| **NVIDIA T4** | 16 GB | ~1.1–1.3 CCU/hr | Light fine-tuning, cheap testing, `fp16` / `GGUF Q4_K_M` (no hardware `bf16` tensor cores) |
| **NVIDIA L4** | 24 GB (22.0 GB usable) | ~1.5–2.7 CCU/hr (observed 2.73/hr via `colab usage`, Dec 2026) | Mid-sized models, faster inference, native `bf16` support |
| **NVIDIA A100** | 40 GB / 80 GB (Standard shape observed: `A100-SXM4-40GB`, 39.5 GB usable) | ~5.5–9.6 CCU/hr (observed 9.59/hr, Dec 2026) | Heavy LLM training, large datasets, 30B+ MoE / 32K+ context |
| **NVIDIA G4** | 96 GB | Pro / Pro+ CCU | RTX PRO 6000 Blackwell — large 30B–70B+ `bf16` / `Q8_0` inference |

## 3. Connecting & Running via `colab-mcp`
`colab-mcp` is a **browser-bridge MCP** for notebook cells—it does not expose `list_runtimes` or `create_runtime` directly. Instead:
1. **Open browser connection**: Call `open_colab_browser_connection` first. This opens a Google Colab tab (`Connected to the local Colab MCP server`) and unlocks the notebook tools:
   - `get_cells`, `add_code_cell`, `add_text_cell`, `update_cell(cellId, content)`, `run_code_cell(cellId)`, `move_cell`, `delete_cell`.
2. **Select GPU in Colab UI**: In the connected Colab tab, choose **Runtime -> Change runtime type** (e.g., `T4`, `L4`, `A100`) and click **Connect** (human gate: confirm CCU tier before connecting).
3. **Run preflight & workload**: Use `add_code_cell` + `run_code_cell` to run the CUDA/`bf16` preflight check and bounded 15–30 minute jobs.
4. **Restart vs. Delete**: **Runtime -> Restart session** (`colab restart-kernel`) keeps `/content` and installed `pip` packages intact; **Runtime -> Disconnect and delete runtime** (`colab stop`, or switching GPU type) destroys the VM and wipes everything.
5. **Teardown**: Disconnect/delete the runtime via **Runtime -> Disconnect and delete runtime** in the Colab UI when finished.

## 4. Adding `colab-mcp` to Your MCP Config
Add `"colab-mcp"` to `~/.gemini/config/mcp_config.json` (for `agy` CLI) and/or `~/.gemini/antigravity/mcp_config.json` (for Antigravity IDE), then restart `agy` / reload the IDE:

```json
{
  "mcpServers": {
    "colab-mcp": {
      "command": "uvx",
      "args": ["git+https://github.com/googlecolab/colab-mcp"]
    }
  }
}
```
Requires `uv` (`uvx`) and an authenticated Google / Gemini account with Google Colab access. On startup, only `open_colab_browser_connection` is exposed until you connect a Colab browser tab.
For loading Hugging Face models and querying them via `127.0.0.1` without tunnels, see [zero-tunnel-hf-serving.md](zero-tunnel-hf-serving.md).

## 5. Troubleshooting `colab-mcp` Tool Discovery
- **Only `open_colab_browser_connection` visible after connecting**: Upstream `googlecolab/colab-mcp` registers `get_cells`, `add_code_cell`, `update_cell`, and `run_code_cell` dynamically after the browser WebSocket handshake and emits `notifications/tools/list_changed`. CLI clients that snapshot MCP tool schemas at startup (e.g., `~/.gemini/antigravity-cli/mcp/colab-mcp/`) will not automatically bind those newly unlocked tools mid-session, and restarting the client spawns a new process without a browser connection.
  - **Workaround**: Use a `colab-mcp` build/fork that pre-registers notebook tools at startup (after reviewing its source), or use Google's hosted Colab MCP endpoint (`colaboratory.googleapis.com/mcp`) where supported.
- **No `colab-mcp` tools bound in the active session**: Check `/mcp` in `agy` to confirm the server is enabled and completed initialization before starting the conversation.
- **"Too many active connections" / MCP connection popup on copied tabs**: `colab-mcp` only allows **one** notebook tab to connect to the local MCP server at a time. Close unused tabs/sessions via **Runtime -> Manage sessions** in Colab, and click **Cancel** on the MCP prompt in any secondary tab.

## 6. Headless Execution via `google-colab-cli` (No Browser Tab Needed)
For terminal/agent execution without `colab-mcp` browser-tab limitations (`notifications/tools/list_changed` or single-tab limits), use Google's official **`google-colab-cli`** (`v0.8.1+`), documented in [google-colab-cli.md](google-colab-cli.md):

```bash
uv tool install google-colab-cli
colab usage                            # T4 observed at 1.32/hr
colab new -s my-gpu --gpu T4           # or L4 / A100 / G4
colab exec -s my-gpu -f job.py --timeout 0
colab stop --all
```
