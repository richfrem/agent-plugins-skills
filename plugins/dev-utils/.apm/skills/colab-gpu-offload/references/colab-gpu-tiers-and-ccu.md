# Google Colab Pro GPU Tiers, CCU Burn Rates & `colab-mcp` Reservation

## 1. Colab Pro / Gemini Pro Plan & CCU
- **Colab Pro**: Includes 100 Compute Units (CCU) per month (units expire after 90 days).
- **Idle time drains CCU**: Connected runtimes burn CCU continuously even when idle—always shut down when finished.
- **No guaranteed reservation**: Pro grants access/priority to higher-tier GPUs, not permanent reservations; if a pool is empty, `create_runtime` may return `FAILED_PRECONDITION` (capacity shortage or quota exhaustion).

## 2. Typical GPU Tiers & Burn Rates
| GPU Tier | VRAM | Typical Burn Rate | Best For |
|---|---|---|---|
| **NVIDIA T4** | 16 GB | ~1.1–1.3 CCU/hr | Light fine-tuning, testing, `fp16` fallback (no native `bf16`) |
| **NVIDIA L4** | 24 GB | ~1.5–1.7 CCU/hr | Mid-sized models, faster inference, `bf16` support |
| **NVIDIA A100** | 40 GB / 80 GB | ~5.5–7.5 CCU/hr | Heavy LLM training, large datasets |

## 3. Connecting & Running via `colab-mcp`
`colab-mcp` is a **browser-bridge MCP** for notebook cells—it does not expose `list_runtimes` or `create_runtime` directly. Instead:
1. **Open browser connection**: Call `open_colab_browser_connection` first. This opens a Google Colab tab (`Connected to the local Colab MCP server`) and unlocks the notebook tools:
   - `get_cells`, `add_code_cell`, `add_text_cell`, `update_cell(cellId, content)`, `run_code_cell(cellId)`, `move_cell`, `delete_cell`.
2. **Select GPU in Colab UI**: In the connected Colab tab, choose **Runtime -> Change runtime type** (e.g., `T4`, `L4`, `A100`) and click **Connect** (human gate: confirm CCU tier before connecting).
3. **Run preflight & workload**: Use `add_code_cell` + `run_code_cell` to run the CUDA/`bf16` preflight check and bounded 15–30 minute jobs.
4. **Teardown**: Disconnect/delete the runtime via **Runtime -> Disconnect and delete runtime** in the Colab UI when finished.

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
