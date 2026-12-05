# -*- coding: utf-8 -*-
"""Colab Zero-Tunnel vLLM Server (L4 / A100 / G4, 127.0.0.1:8090).

Preferred over llama.cpp on L4 (sm_89), A100 (sm_80), and G4: installs via
prebuilt wheels in ~1-2 min with native bfloat16 and FlashAttention-2.
"""

# ==============================================================================
# %% Step 1: GPU Preflight & Fast vLLM Install
# ==============================================================================
import torch

assert torch.cuda.is_available(), "CUDA unavailable — select L4, A100, or G4 in Colab"
major, minor = torch.cuda.get_device_capability(0)
vram_gb = round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 1)
print(f"Device: {torch.cuda.get_device_name(0)} | VRAM: {vram_gb} GB | sm_{major}{minor} | bf16: {torch.cuda.is_bf16_supported()}")
if major < 8:
    print(f"sm_{major}{minor} (T4): no native bf16 -> using float16; prefer an AWQ/GPTQ model")

# In Colab, uncomment and run:
# !pip install -q uv
# !uv pip install --system vllm

# ==============================================================================
# %% Step 2: Launch vLLM OpenAI-Compatible Server (127.0.0.1:8090)
# ==============================================================================
import os
import subprocess
import sys
import time
import urllib.request

MODEL_ID = "Qwen/Qwen2.5-Coder-7B-Instruct"  # or abliterated safetensors/AWQ repo
LOG_FILE = "/content/vllm_server.log"

subprocess.run("fuser -k 8090/tcp", shell=True, capture_output=True)
time.sleep(2)

env = os.environ.copy()
env["PYTHONPATH"] = os.path.pathsep.join(sys.path)

print(f"Launching vLLM ({MODEL_ID}) on 127.0.0.1:8090...")
with open(LOG_FILE, "w", encoding="utf-8") as log_file:
    proc = subprocess.Popen(
        [
            sys.executable, "-m", "vllm.entrypoints.openai.api_server",
            "--model", MODEL_ID,
            "--host", "127.0.0.1",
            "--port", "8090",  # avoid Colab's internal port 8080 proxy
            "--dtype", "bfloat16" if major >= 8 else "float16",
            "--max-model-len", "4096",
            "--gpu-memory-utilization", "0.90",
        ],
        stdout=log_file,
        stderr=subprocess.STDOUT,
        env=env,
    )

# Wait for vLLM startup (~2-4m on first L4 boot: weights ~4s, torch.compile ~20s, flashinfer.jit ~1-2m)
for i in range(120):
    try:
        with urllib.request.urlopen("http://127.0.0.1:8090/v1/models", timeout=2) as r:
            if r.status == 200:
                print("\n[SUCCESS] vLLM ready on http://127.0.0.1:8090")
                break
    except Exception:
        if i % 10 == 0:
            print(f"{i * 2}s elapsed...")
        time.sleep(2)
else:
    print("\n[ERROR] vLLM startup timed out. Last 30 log lines:")
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, "r", encoding="utf-8") as lf:
            print("".join(lf.readlines()[-30:]))

# ==============================================================================
# %% Step 3: Smoke-Test Query (Note: vLLM requires "model" == MODEL_ID)
# ==============================================================================
import json

payload = {
    "model": MODEL_ID,
    "temperature": 0.0,
    "messages": [{"role": "user", "content": "Reply with ONLY the word READY."}],
}
req = urllib.request.Request(
    "http://127.0.0.1:8090/v1/chat/completions",
    data=json.dumps(payload).encode("utf-8"),
    headers={"Content-Type": "application/json"},
)
with urllib.request.urlopen(req, timeout=60) as resp:
    print(json.loads(resp.read().decode("utf-8"))["choices"][0]["message"]["content"])

# ==============================================================================
# %% Step 4: Teardown
# ==============================================================================
proc.terminate()
print("[SUCCESS] Stopped vLLM server. Disconnect/delete Colab runtime to stop CCU burn.")
