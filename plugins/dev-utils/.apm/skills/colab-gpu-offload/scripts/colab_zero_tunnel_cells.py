# -*- coding: utf-8 -*-
"""Colab Zero-Tunnel Hugging Face GGUF Server (127.0.0.1:8090).

Lessons-learned playbook for T4 / L4 / A100 / G4 Colab runtimes.
Run each `# %% Step N:` block in order (or via `colab exec -s <name> -f ... --timeout 0`).
"""

# ==============================================================================
# %% Step 1: CUDA & VRAM Preflight
# ==============================================================================
import torch

assert torch.cuda.is_available(), "CUDA unavailable — select a GPU runtime in Colab"
vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
print(
    f"GPU: {torch.cuda.get_device_name(0)} | "
    f"VRAM: {vram_gb:.1f} GB | "
    f"CUDA: {torch.version.cuda} | "
    f"bf16: {torch.cuda.is_bf16_supported()}"
)

# ==============================================================================
# %% Step 2: Install CUDA-Compiled llama-cpp-python & huggingface_hub
# ==============================================================================
# Colab runs Python 3.13, where cu124/cp310 wheels miss and plain pip silently
# installs a CPU-only PyPI wheel (~1.6 tok/s). Force CUDA compilation (~10-11m)
# and restart the session if Step 4 fails to import `llama_cpp`.
#
# !CMAKE_ARGS="-DGGML_CUDA=on" pip install --force-reinstall --no-cache-dir "llama-cpp-python[server]"
# !pip install huggingface_hub

# ==============================================================================
# %% Step 3: Locate Cached Model or Download from Hugging Face
# ==============================================================================
import os
from huggingface_hub import hf_hub_download

REPO_ID = "bartowski/Qwen2.5-Coder-7B-Instruct-abliterated-GGUF"
FILENAME = "Qwen2.5-Coder-7B-Instruct-abliterated-Q4_K_M.gguf"
LOCAL_DIR = "/content/models"
model_path = os.path.join(LOCAL_DIR, FILENAME)

if os.path.exists(model_path):
    print(f"[CACHE FOUND] Model already downloaded at: {model_path}")
else:
    print("[INFO] Model not found locally. Downloading from Hugging Face...")
    model_path = hf_hub_download(
        repo_id=REPO_ID,
        filename=FILENAME,
        local_dir=LOCAL_DIR,
        token=False,  # prevents hang on Colab HF_TOKEN secret prompt
    )
    print(f"[SUCCESS] Downloaded to: {model_path}")

# ==============================================================================
# %% Step 4: Verify llama_cpp & Start Local API Server (127.0.0.1:8090)
# ==============================================================================
import subprocess
import sys
import time
import urllib.request

try:
    import llama_cpp
    print(f"[SUCCESS] llama_cpp imported (version: {llama_cpp.__version__})")
    assert llama_cpp.llama_supports_gpu_offload(), (
        "llama_cpp built WITHOUT CUDA GPU offload — re-run Step 2 with GGML_CUDA=on"
    )
except ImportError as exc:
    raise ImportError(
        "[ERROR] llama_cpp unavailable. Run Step 2 and restart the Colab session."
    ) from exc

log_file_path = "/content/llama_server.log"
env = os.environ.copy()
env["PYTHONPATH"] = os.path.pathsep.join(sys.path)

print("Launching llama_cpp.server on 127.0.0.1:8090...")
with open(log_file_path, "w", encoding="utf-8") as log_file:
    proc = subprocess.Popen(
        [
            sys.executable, "-m", "llama_cpp.server",
            "--model", model_path,
            "--host", "127.0.0.1",
            "--port", "8090",  # never use 8080 (reserved by Colab's internal proxy)
            "--n_gpu_layers", "-1",
            "--n_ctx", "8192",
        ],
        stdout=log_file,
        stderr=subprocess.STDOUT,
        env=env,
    )

for _ in range(30):
    try:
        with urllib.request.urlopen("http://127.0.0.1:8090/v1/models", timeout=2) as r:
            if r.status == 200:
                print("\n[SUCCESS] Server ready on http://127.0.0.1:8090")
                break
    except Exception:
        print(".", end="", flush=True)
        time.sleep(2)
else:
    print("\n[ERROR] Server startup timed out. Server logs:")
    if os.path.exists(log_file_path):
        with open(log_file_path, "r", encoding="utf-8") as lf:
            print(lf.read())
    else:
        print("Log file not generated.")

# ==============================================================================
# %% Step 5: Smoke-Test Query (127.0.0.1:8090)
# ==============================================================================
import json

payload = {
    "model": "local-coder",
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
# %% Step 6: Teardown (Stop Server & Release Colab Runtime)
# ==============================================================================
proc.terminate()
print("[SUCCESS] Stopped local server. Run `colab stop --all` or disconnect runtime.")
