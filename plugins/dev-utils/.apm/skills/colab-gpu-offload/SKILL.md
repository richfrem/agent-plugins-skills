---
name: colab-gpu-offload
plugin: dev-utils
description: >-
  Offloads GPU workloads to Google Colab Compute Units, headless via
  google-colab-cli (preferred) or colab-mcp/browser, with step-by-step
  allocation that waits for capacity, CCU budget approval, CUDA preflight,
  vLLM 127.0.0.1 serving, ephemeral disk persistence, and verified teardown.
  Use when running GPU training, fine-tuning, or inference on Google Colab.
argument-hint: "[preflight|run|teardown]"
allowed-tools: Bash, Read, Write
---

# Colab GPU Offload (`colab-gpu-offload`)

Governed execution backend for offloading GPU workloads to Google Colab Compute Units via `colab-mcp` (`uvx git+https://github.com/googlecolab/colab-mcp`) or headless `google-colab-cli` (`uv tool install google-colab-cli`).

## Constraints

1. **Google / Gemini account required**: Only applicable for users with an authenticated Google / Gemini account with Google Colab access (Colab Pro / CCU required for L4/A100 tiers).
2. **Runtime deduplication**: ALWAYS call `list_runtimes` first to avoid spawning duplicate VMs.
3. **Budget & Human Gate**: Check remaining Colab Compute Units (CCU), state estimated burn rate and GPU tier (`T4` 16GB vs `L4` 24GB), and require explicit human approval before calling `create_runtime`.
4. **Ephemeral disk rule**: Treat `/content` as volatile. Pair with `managing-huggingface-assets` (`hf-download` / `hf-upload`) or Google Drive mount so checkpoints and artifacts are never lost on disconnect.
5. **Pro-tier timeout constraint**: Assume no offline background execution on Pro plans; cap unattended runs to **15–30 minute** bounded jobs.
6. **GPU allocation is slow and not guaranteed**: Getting an L4/A100 can take minutes, and when the pool is empty both the browser (**Change runtime type** hangs or reports unavailable) and the CLI (`colab new` returns HTTP 503 after ~3 min) block. Treat allocation as its own long-running step: run it in the background, report the outcome, and retry or offer another tier (with CCU re-approval) instead of assuming a fast response. See [google-colab-cli.md §5](references/google-colab-cli.md#5-gpu-allocation-latency--capacity-503).
7. **Teardown**: Explicitly verify runtime shutdown/cleanup on completion or unrecoverable error.
8. **Zero-Tunnel Inference**: Serve any in-kernel LLM API strictly on `127.0.0.1` and return results via `run_code_cell` stdout—never expose `ngrok`/`cloudflared` tunnels or send proprietary code to personal Colab VMs.

## Workflow (Headless CLI, preferred)

Run [scripts/colab_infer_cli.py](scripts/colab_infer_cli.py) one step at a time; each step can take minutes, so run it in the background, wait for it to finish, and report before starting the next:

```bash
R=scripts/colab_infer_cli.py; M="--session job --gpu L4,T4 --model <hf-id> [--quantization awq]"
python3 $R allocate $M   # waits for capacity through HTTP 503 (one request in flight)
python3 $R install  $M   # uv + vllm (~30s)
python3 $R serve    $M   # 127.0.0.1:8090, first boot ~2-5 min
python3 $R query    $M --payload-json payload.json --output reply.json   # ~5-10s
python3 $R stop     $M   # always; confirms 0 sessions
```

Verified Dec 5, 2026 on L4: allocate 94s, install 27s, serve 269s, query ~6s, stop 2s, total 1.15 CCU. Engine: `vLLM` on every CUDA tier (T4 = AWQ/GPTQ `float16`); `llama.cpp` only for GGUF; TPU unsupported for quantized models. Always set `response_format: {"type": "json_object"}` when you need JSON back.

## Workflow (Browser / `colab-mcp`, fallback)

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

- [references/colab-gpu-tiers-and-ccu.md](references/colab-gpu-tiers-and-ccu.md) — Colab Pro GPU tiers (`T4`, `L4`, `A100`, `G4`), CCU burn rates, and `colab-mcp` setup.
- [references/google-colab-cli.md](references/google-colab-cli.md) — Headless `google-colab-cli` installation, OAuth2 auth, key commands, the step runner, and GPU allocation latency / HTTP 503 handling.
- [references/zero-tunnel-hf-serving.md](references/zero-tunnel-hf-serving.md) — CUDA `llama-cpp-python` / `vLLM` engine selection, Hugging Face GGUF loading, and `127.0.0.1` inference via `run_code_cell` without tunnels.
- [references/colab-finetuning-stacks.md](references/colab-finetuning-stacks.md) — Single-GPU Unsloth (`packing=True`, QLoRA vs. 16-bit LoRA) vs. Axolotl/LLaMA-Factory/TorchTune.
