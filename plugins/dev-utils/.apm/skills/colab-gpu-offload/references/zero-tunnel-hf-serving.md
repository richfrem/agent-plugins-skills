# Zero-Tunnel Hugging Face Serving on Colab (`127.0.0.1`)

Reusable pattern for loading a Hugging Face model on a Google Colab GPU (`T4`, `L4`, `A100`, `G4`) and querying it from an agent (`agy`) via `colab-mcp` **without** `ngrok`, `cloudflared`, or any public tunnel URL.

Ready-to-upload Colab notebooks/scripts:
- **T4 (`llama.cpp` GGUF)**: [assets/colab_zero_tunnel_serve.ipynb](../assets/colab_zero_tunnel_serve.ipynb) (`File -> Upload notebook` in Google Colab) and [scripts/colab_zero_tunnel_cells.py](../scripts/colab_zero_tunnel_cells.py).
- **L4 / A100 / G4 (`vLLM`, recommended)**: [scripts/colab_vllm_serve.py](../scripts/colab_vllm_serve.py) (`!pip install -q uv && !uv pip install --system vllm`, `127.0.0.1:8090`, `"model"` must match `MODEL_ID`).

> **Agent Execution Note**: The cells in `colab_zero_tunnel_serve.ipynb` run **inside the Google Colab GPU kernel**, never locally with `python3`.
> - **If `colab-mcp` cell tools (`add_code_cell`, `run_code_cell`) are active**: read each code cell's `source` from the `.ipynb` and pass it as a Python string to `add_code_cell(content)`.
> - **If `colab-mcp` only exposes `open_colab_browser_connection`**: instruct the user to upload `colab_zero_tunnel_serve.ipynb` via **File -> Upload notebook** in Colab (or copy-paste one cell at a time).

> **Headless alternative**: [scripts/colab_infer_cli.py](../scripts/colab_infer_cli.py) runs the same `vLLM` / `llama.cpp` `127.0.0.1` serving via `google-colab-cli` with no browser (see [google-colab-cli.md](google-colab-cli.md)). For JSON answers, send `response_format: {"type": "json_object"}`; small abliterated models otherwise emit Python `None`/`True`.

## Contents

- [1. Why No Public API or Tunnel Is Needed](#1-why-no-public-api-or-tunnel-is-needed)
- [2. Install CUDA-Compiled `llama-cpp-python` (Avoid CPU Fallback)](#2-install-cuda-compiled-llama-cpp-python-avoid-cpu-fallback)
- [3. Download GGUF & Serve on `127.0.0.1`](#3-download-gguf--serve-on-127001)
- [4. Query from `agy` via `run_code_cell`](#4-query-from-agy-via-run_code_cell)
- [5. Engine Selection (`llama.cpp` vs. `vLLM`)](#5-engine-selection-llamacpp-vs-vllm)

## 1. Why No Public API or Tunnel Is Needed

`colab-mcp` executes notebook cells over Google's authenticated browser proxy and returns cell `stdout` directly to `agy` via `run_code_cell(cellId)`. By running an OpenAI-compatible server bound strictly to `127.0.0.1` inside the Colab kernel:
- The model stays warm in VRAM across multiple `run_code_cell` calls (no 30–90s reload per prompt).
- No port is ever exposed to the public internet.

## 2. Install CUDA-Compiled `llama-cpp-python` (Avoid CPU Fallback)

Colab runs **Python 3.13**, where `cu124`/`cp310` prebuilt wheels miss and plain `pip install` silently falls back to a **CPU-only** PyPI wheel (`~1.6 tok/s`). Force CUDA compilation with `GGML_CUDA=on` (~10–11 min; avoid `-q` so build progress is visible), then assert `llama_supports_gpu_offload()`:

```python
import torch
print("CUDA:", torch.version.cuda, "| GPU:", torch.cuda.get_device_name(0))
```

```bash
!CMAKE_ARGS="-DGGML_CUDA=on -DCMAKE_CUDA_ARCHITECTURES=75" pip install --force-reinstall --no-cache-dir "llama-cpp-python[server]"
!pip install huggingface_hub
```
*(Set `CMAKE_CUDA_ARCHITECTURES` to `75` for T4, `89` for L4, `80` for A100 so `nvcc` does not compile every GPU arch on T4's 2 vCPUs. On L4/A100/G4, prefer `uv pip install --system vllm`—prebuilt wheels install in ~1–2 min with zero C++ compilation.)*

```python
import llama_cpp
assert llama_cpp.llama_supports_gpu_offload(), "Built without CUDA!"
```

## 3. Download GGUF & Serve on `127.0.0.1`

Pull a `.gguf` (or `.safetensors` for `vLLM` on `L4`/`A100`/`G4`) from Hugging Face and start the local server bound to `127.0.0.1`:

```python
import sys, subprocess, time, urllib.request
from huggingface_hub import hf_hub_download

model_path = hf_hub_download(
    repo_id="<hf-org>/<model-gguf-repo>",
    filename="<model-file>.gguf",
    local_dir="/content/models",
    token=False,
)

proc = subprocess.Popen(
    [
        sys.executable, "-m", "llama_cpp.server",
        "--model", model_path,
        "--host", "127.0.0.1",
        "--port", "8090",  # avoid Colab's internal port 8080 proxy
        "--n_gpu_layers", "-1",
        "--n_ctx", "8192",
    ],
    stdout=open("/content/llama_server.log", "w"),
    stderr=subprocess.STDOUT,
)

for _ in range(30):
    try:
        with urllib.request.urlopen("http://127.0.0.1:8090/v1/models", timeout=2) as r:
            if r.status == 200:
                print("llama_cpp.server ready on 127.0.0.1:8090")
                break
    except Exception:
        time.sleep(2)
else:
    print("Server failed to start; check /content/llama_server.log")
```

For `L4` (24 GB+), `A100`, or `G4` with `bf16`/`AWQ` `safetensors`, you can alternatively run `python3 -m vllm.entrypoints.openai.api_server --model <hf-id> --host 127.0.0.1 --port 8000`.

*(Observed on Colab T4, Dec 2026: `Qwen2.5-Coder-7B-Instruct-abliterated-Q4_K_M.gguf` is `4.68 GB` and downloads at `~70.9 MB/s` unauthenticated. Always pass `token=False` for public repos—otherwise `huggingface_hub` triggers Colab's `HF_TOKEN` secret prompt via `google/colab/_message.py` and hangs until `KeyboardInterrupt`.)*
*(Observed on Colab T4, Dec 2026: (1) closing/managing Colab sessions wipes installed packages like `llama-cpp-python` on the reset VM, and (2) always use `sys.executable` instead of `"python3"` in `subprocess.Popen` so Colab does not invoke `/usr/bin/python3` where `pip` packages are absent.)*

## 4. Query from `agy` via `run_code_cell`

Use `add_code_cell` / `update_cell` + `run_code_cell` (or `colab exec`) to POST prompts to `http://127.0.0.1:8090/v1/chat/completions` and print the response to `stdout`. When finished, terminate `proc` and disconnect/delete the Colab runtime.

## 5. Engine Selection (`llama.cpp` vs. `vLLM`)

Pick the inference engine based on GPU architecture, batch size, and model format:

| GPU Tier | Preferred Engine | Key Constraints & Flags |
|---|---|---|
| **T4** (`sm_75`, 15.6 GB) — `batch=1` | **`llama.cpp` (GGUF `Q4_K_M`)** | Better 16 GB VRAM/KV headroom; avoids `bfloat16` errors. |
| **T4** (`sm_75`, 15.6 GB) — `batch > 1` | **`vLLM` (`AWQ` / `GPTQ`)** | Mandatory `dtype="float16"` (no `bf16`/FA2 on `sm_75`; falls back to xFormers/SDPA). Cap `max_model_len=8192`, consider `enforce_eager=True`, avoid `bitsandbytes` and `--cpu-offload-gb`. |
| **L4** (`sm_89`, 24 GB) | **`vLLM` (`bf16` / `AWQ` / `FP8`)** | Best CCU-to-speed ratio: native `bf16`, FP8, FlashAttention-2, and prebuilt wheels (`!pip install -q uv && !uv pip install --system vllm`, ~10–30s). First server boot takes ~2–4m (weights + `torch.compile` ~20s + `flashinfer.jit`), then queries run in seconds. |
| **A100** (`sm_80`, 40/80 GB) / **G4** (96 GB) | **`vLLM` (`bf16` / `AWQ` / `GPTQ`)** | Full FA2 + PagedAttention + continuous batching. On A100, stick to `bf16`/`AWQ`/`GPTQ` (no native FP8 Tensor Cores). |

**Zero-Tunnel Reminder**: Use `vLLM`'s offline Python API (`from vllm import LLM`) or `vllm serve --host 127.0.0.1 --port 8090` inside Colab—never expose `ngrok` or `cloudflared` tunnels.
