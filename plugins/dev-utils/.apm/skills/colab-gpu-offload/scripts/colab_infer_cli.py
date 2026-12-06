# -*- coding: utf-8 -*-
"""Reusable headless Colab inference runner via `google-colab-cli`.

Mirrors the browser notebook flow as separate, slow, one-at-a-time steps:

    allocate  -> wait (minutes) until a GPU session exists; on HTTP 503 keep waiting
                 and re-request one at a time until --max-wait elapses
    install   -> install the engine (vllm via uv, or CUDA llama-cpp-python)
    serve     -> launch the server on 127.0.0.1:<port> and wait until /v1/models answers
    query     -> send one OpenAI chat-completions payload, print the model reply
    stop      -> tear down the session and confirm `colab sessions` is empty
    run       -> all of the above with guaranteed try/finally teardown

Every step prints timestamped progress to stderr. The kernel (and the background
server) persists between `colab exec` calls, so steps can be run one by one.

Engine routing (`--engine auto`): `--gguf-file` -> llama_cpp; everything else -> vllm
(including T4 with AWQ/GPTQ in float16). TPU is not supported: abliterated community
models ship as AWQ/GPTQ/GGUF, which need a CUDA GPU.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

GPUS = ["T4", "L4", "G4", "A100", "H100"]


def log(msg: str) -> None:
    """Print a timestamped progress line to stderr."""
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


def run_colab(args: list[str]) -> str:
    """Run a `colab` CLI command and return stdout, surfacing stderr on failure."""
    res = subprocess.run(["colab", *args], text=True, capture_output=True)
    if res.returncode != 0:
        raise RuntimeError(f"`colab {' '.join(args)}` failed ({res.returncode}):\n{(res.stderr or res.stdout).strip()}")
    return res.stdout


def session_exists(session: str) -> bool:
    """Return True if a named session is already active (avoids duplicate VMs)."""
    try:
        return session in run_colab(["sessions"])
    except RuntimeError:
        return False


def allocate(session: str, gpus: list[str], max_wait: int, interval: int) -> str:
    """Wait until a GPU session is allocated.

    Each `colab new` call itself blocks for minutes (~3 min before Colab answers 503).
    Requests are strictly sequential: never more than one in flight. Between failed
    rounds we sleep `interval` seconds, until `max_wait` seconds have elapsed.
    """
    if session_exists(session):
        log(f"Session '{session}' already active; reusing it.")
        return "existing"
    start = time.monotonic()
    attempt = 0
    while True:
        for gpu in gpus:
            attempt += 1
            elapsed = int(time.monotonic() - start)
            log(f"Requesting {gpu} for '{session}' (attempt {attempt}, {elapsed}s elapsed; each request can take minutes)...")
            t0 = time.monotonic()
            try:
                run_colab(["new", "-s", session, "--gpu", gpu])
                log(f"ALLOCATED {gpu} after {int(time.monotonic() - t0)}s (total {int(time.monotonic() - start)}s).")
                return gpu
            except RuntimeError as exc:
                msg = str(exc)
                if "503" not in msg:
                    raise
                log(f"{gpu} unavailable (HTTP 503 after {int(time.monotonic() - t0)}s).")
        remaining = max_wait - int(time.monotonic() - start)
        if remaining <= 0:
            raise RuntimeError(f"No capacity for {gpus} within {max_wait}s ({attempt} requests). Try later or another tier.")
        pause = min(interval, remaining)
        log(f"Waiting {pause}s before next request ({remaining}s of --max-wait left)...")
        time.sleep(pause)


def exec_remote(session: str, code: str, timeout: int = 0) -> str:
    """Execute Python code on the persistent remote Colab kernel."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tmp:
        tmp.write(code)
        tmp_path = tmp.name
    try:
        return run_colab(["exec", "-s", session, "-f", tmp_path, "--timeout", str(timeout)])
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def resolve_engine(engine: str, gguf_file: str | None) -> str:
    """Resolve `auto`: GGUF -> llama_cpp, otherwise vllm (any CUDA GPU incl. T4)."""
    if engine != "auto":
        return engine
    return "llama_cpp" if gguf_file else "vllm"


PREFLIGHT = '''import torch
assert torch.cuda.is_available(), "CUDA unavailable"
major, minor = torch.cuda.get_device_capability(0)
mem = round(torch.cuda.get_device_properties(0).total_memory / 1024**3, 1)
print(f"GPU: {torch.cuda.get_device_name(0)} | {mem} GB | sm_{major}{minor} | native bf16: {major >= 8}")
'''


def build_install(engine: str) -> str:
    """Remote code: install the inference engine."""
    if engine == "vllm":
        return PREFLIGHT + '''import subprocess, sys, time
t0 = time.time()
subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "uv"])
subprocess.check_call(["uv", "pip", "install", "--system", "-q", "vllm"])
import vllm
print(f"vllm {vllm.__version__} installed in {time.time() - t0:.0f}s")
'''
    return PREFLIGHT + '''import os, subprocess, sys, time
t0 = time.time()
env = os.environ.copy()
env["CMAKE_ARGS"] = f"-DGGML_CUDA=on -DCMAKE_CUDA_ARCHITECTURES={major}{minor}"
subprocess.check_call([sys.executable, "-m", "pip", "install", "--no-cache-dir", "llama-cpp-python[server]", "huggingface_hub"], env=env)
import llama_cpp
assert llama_cpp.llama_supports_gpu_offload(), "llama_cpp built without CUDA!"
print(f"llama-cpp-python built in {time.time() - t0:.0f}s")
'''


def build_serve(engine: str, model: str, gguf_file: str | None, dtype: str, quant: str | None,
                max_len: int, port: int, ready_timeout: int, loras: list[str] | None = None,
                max_lora_rank: int = 64) -> str:
    """Remote code: launch the server in the background and wait until it answers."""
    if engine == "vllm":
        quant_args = f'"--quantization", {quant!r},' if quant else ""
        if loras:  # name=hf_repo_or_path; query with "model": name (base stays addressable by its id)
            quant_args += f' "--enable-lora", "--max-lora-rank", "{max_lora_rank}", "--lora-modules", *{loras!r},'
        launch = f'''dtype = {dtype!r}
if dtype == "auto":
    dtype = "bfloat16" if (major >= 8 and {quant!r} not in ("awq", "gptq")) else "float16"
print(f"engine=vllm dtype={{dtype}} model={model!r}")
cmd = [sys.executable, "-m", "vllm.entrypoints.openai.api_server", "--model", {model!r},
       "--host", "127.0.0.1", "--port", "{port}", "--dtype", dtype, {quant_args}
       "--max-model-len", "{max_len}", "--gpu-memory-utilization", "0.90"]
log_path = "/content/vllm_server.log"
'''
    else:
        launch = f'''import os
from huggingface_hub import hf_hub_download
model_path = hf_hub_download(repo_id={model!r}, filename={gguf_file!r}, local_dir="/content/models", token=False)
cmd = [sys.executable, "-m", "llama_cpp.server", "--model", model_path, "--host", "127.0.0.1",
       "--port", "{port}", "--n_gpu_layers", "-1", "--n_ctx", "{max_len}"]
log_path = "/content/llama_server.log"
'''
    return PREFLIGHT + f'''import subprocess, sys, time, urllib.request
{launch}
subprocess.run("fuser -k {port}/tcp", shell=True, capture_output=True)
time.sleep(2)
subprocess.Popen(cmd, stdout=open(log_path, "w"), stderr=subprocess.STDOUT)
t0 = time.time()
while time.time() - t0 < {ready_timeout}:
    try:
        with urllib.request.urlopen("http://127.0.0.1:{port}/v1/models", timeout=2) as r:
            if r.status == 200:
                print(f"READY on http://127.0.0.1:{port} after {{time.time() - t0:.0f}}s")
                break
    except Exception:
        pass
    if int(time.time() - t0) % 30 < 5:
        print(f"...server starting ({{time.time() - t0:.0f}}s; first boot downloads weights + compiles)", flush=True)
    time.sleep(5)
else:
    raise RuntimeError("Server not ready:\\n" + "".join(open(log_path).readlines()[-30:]))
'''


def build_query(payload: dict, port: int) -> str:
    """Remote code: query 127.0.0.1:<port> and print the reply content."""
    return f'''import json, time, urllib.request
req = urllib.request.Request("http://127.0.0.1:{port}/v1/chat/completions",
    data={json.dumps(payload)!r}.encode("utf-8"), headers={{"Content-Type": "application/json"}})
t0 = time.time()
with urllib.request.urlopen(req, timeout=300) as resp:
    out = json.loads(resp.read().decode("utf-8"))
print(f"__ELAPSED__ {{time.time() - t0:.2f}}s")
print(out["choices"][0]["message"]["content"])
'''


def stop(session: str) -> None:
    """Tear down the session and confirm nothing is left running."""
    log(f"Stopping session '{session}'...")
    subprocess.run(["colab", "stop", "-s", session], check=False)
    log(run_colab(["sessions"]).strip())


def load_payload(args: argparse.Namespace) -> dict:
    """Load the chat payload (or a READY probe) and pin the model id."""
    if args.payload_json:
        payload = json.loads(Path(args.payload_json).read_text(encoding="utf-8"))
    else:
        payload = {"temperature": 0.0, "messages": [{"role": "user", "content": "Reply with ONLY the word READY."}]}
    payload["model"] = args.query_model or (args.model if not args.gguf_file else payload.get("model", args.model))
    return payload


def do_query(args: argparse.Namespace) -> None:
    """Run the query step and optionally save the reply."""
    out = exec_remote(args.session, build_query(load_payload(args), args.port), timeout=300)
    lines = out.strip().splitlines()
    if lines and lines[0].startswith("__ELAPSED__"):
        log(f"Query answered in {lines[0].split()[1]}")
        lines = lines[1:]
    text = "\n".join(lines).strip()
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    print(text)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=["allocate", "install", "serve", "query", "stop", "run"])
    p.add_argument("--session", default="colab-infer")
    p.add_argument("--gpu", default="L4", help=f"Tier or comma-separated fallback order ({', '.join(GPUS)}), e.g. L4 or L4,T4.")
    p.add_argument("--max-wait", type=int, default=1800, help="allocate: total seconds to keep waiting for capacity (default 30 min).")
    p.add_argument("--retry-interval", type=int, default=300, help="allocate: seconds between rounds after HTTP 503 (default 5 min).")
    p.add_argument("--engine", default="auto", choices=["auto", "vllm", "llama_cpp"])
    p.add_argument("--model", default="Qwen/Qwen2.5-Coder-7B-Instruct")
    p.add_argument("--gguf-file", default=None, help="GGUF filename (selects llama_cpp).")
    p.add_argument("--dtype", default="auto", choices=["auto", "bfloat16", "float16"])
    p.add_argument("--quantization", default=None, choices=[None, "awq", "gptq", "fp8"], help="fp8 = on-the-fly weight quantization (fits ~30B bf16 models on a 40 GB A100).")
    p.add_argument("--max-model-len", type=int, default=4096)
    p.add_argument("--port", type=int, default=8090)
    p.add_argument("--ready-timeout", type=int, default=900, help="serve: seconds to wait for /v1/models (default 15 min).")
    p.add_argument("--lora", action="append", default=None, metavar="NAME=REPO",
                   help="serve (vllm): attach a LoRA adapter, repeatable; query it with --query-model NAME.")
    p.add_argument("--max-lora-rank", type=int, default=64)
    p.add_argument("--query-model", default=None, help="query: model name to address (a --lora NAME); defaults to --model.")
    p.add_argument("--payload-json", default=None, help="query: OpenAI chat-completions payload JSON.")
    p.add_argument("--output", default=None, help="query: save the model reply here.")
    a = p.parse_args()

    gpus = [g.strip().upper() for g in a.gpu.split(",") if g.strip()]
    if bad := [g for g in gpus if g not in GPUS]:
        p.error(f"unsupported --gpu {bad}; TPU is not supported for quantized/abliterated models")
    engine = resolve_engine(a.engine, a.gguf_file)
    if a.lora and engine != "vllm":
        p.error("--lora requires the vllm engine")
    if engine == "llama_cpp" and not a.gguf_file:
        p.error("--gguf-file is required for llama_cpp")

    t0 = time.monotonic()
    if a.step == "allocate":
        allocate(a.session, gpus, a.max_wait, a.retry_interval)
    elif a.step == "install":
        log(f"Installing {engine} (can take minutes)...")
        print(exec_remote(a.session, build_install(engine)))
    elif a.step == "serve":
        log(f"Launching {engine} with {a.model} (first boot can take 2-5 min)...")
        print(exec_remote(a.session, build_serve(engine, a.model, a.gguf_file, a.dtype, a.quantization,
                                                 a.max_model_len, a.port, a.ready_timeout, a.lora, a.max_lora_rank)))
    elif a.step == "query":
        do_query(a)
    elif a.step == "stop":
        stop(a.session)
    else:  # run: every step, always tear down
        allocate(a.session, gpus, a.max_wait, a.retry_interval)
        try:
            log(f"Installing {engine}...")
            print(exec_remote(a.session, build_install(engine)), file=sys.stderr)
            log("Launching server...")
            print(exec_remote(a.session, build_serve(engine, a.model, a.gguf_file, a.dtype, a.quantization,
                                                     a.max_model_len, a.port, a.ready_timeout, a.lora, a.max_lora_rank)), file=sys.stderr)
            do_query(a)
        finally:
            stop(a.session)
    log(f"Step '{a.step}' finished in {int(time.monotonic() - t0)}s.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
