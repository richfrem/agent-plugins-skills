---
name: colab-gpu-offload
plugin: dev-utils
description: >-
  Offloads GPU workloads to Google Colab Compute Units via colab-mcp with
  runtime deduplication, CCU budget approval, CUDA preflight checks, ephemeral
  disk persistence, and bounded timeouts. Use when running GPU training,
  fine-tuning, or inference on Google Colab.
argument-hint: "[preflight|run|teardown]"
allowed-tools: Bash, Read, Write
---

# Colab GPU Offload (`colab-gpu-offload`)

Governed execution backend for offloading GPU workloads to Google Colab Compute Units via `colab-mcp` (`uvx git+https://github.com/googlecolab/colab-mcp`).

## Constraints

1. **Google / Gemini account required**: Only applicable for users with an authenticated Google / Gemini account with Google Colab access (Colab Pro / CCU required for L4/A100 tiers).
2. **Runtime deduplication**: ALWAYS call `list_runtimes` first to avoid spawning duplicate VMs.
2. **Budget & Human Gate**: Check remaining Colab Compute Units (CCU), state estimated burn rate and GPU tier (`T4` 16GB vs `L4` 24GB), and require explicit human approval before calling `create_runtime`.
3. **Ephemeral disk rule**: Treat `/content` as volatile. Pair with `managing-huggingface-assets` (`hf-download` / `hf-upload`) or Google Drive mount so checkpoints and artifacts are never lost on disconnect.
4. **Pro-tier timeout constraint**: Assume no offline background execution on Pro plans; cap unattended runs to **15–30 minute** bounded jobs.
5. **Teardown**: Explicitly verify runtime shutdown/cleanup on completion or unrecoverable error.

## Workflow

1. **Connect & Select GPU**: Call `open_colab_browser_connection`. After confirming CCU burn rate with the user, either the user or the `browser` subagent (`/browser`) selects the GPU tier (**Runtime -> Change runtime type**: `T4`, `L4`, `A100`, `G4`) and connects in the Colab browser tab.
2. **Mandatory Preflight Cell**: Before downloading weights or datasets, execute a diagnostic cell verifying:
   ```python
   import torch
   assert torch.cuda.is_available(), "CUDA unavailable"
   print(torch.cuda.get_device_name(0), torch.cuda.get_device_properties(0).total_memory)
   print("bf16:", torch.cuda.is_bf16_supported())  # enforce fp16 fallback on T4
   ```
3. **Execute Bounded Job**: Run the workload in 15–30 minute bounded chunks, persisting checkpoints to Hugging Face (`managing-huggingface-assets`) or Drive.
4. **Teardown**: Shut down/delete the runtime and verify via `list_runtimes` on completion or unrecoverable error.

## References

- [references/colab-gpu-tiers-and-ccu.md](references/colab-gpu-tiers-and-ccu.md) — Colab Pro GPU tiers, CCU burn rates, and `colab-mcp` `runtimeSpec` reservation.
