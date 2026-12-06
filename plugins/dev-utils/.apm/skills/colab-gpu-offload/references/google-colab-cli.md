# Headless Google Colab CLI (`google-colab-cli`)

Official CLI (`googlecolab/google-colab-cli` v0.8.1+) for provisioning, querying, and tearing down Colab GPU runtimes from a terminal or agent **without** browser copy-paste or `colab-mcp` `list_changed` limitations.

## Contents

- [1. Installation & OAuth2 Authentication](#1-installation--oauth2-authentication)
- [2. Key CLI Commands & Flags](#2-key-cli-commands--flags)
- [3. Agent Rules & Gotchas](#3-agent-rules--gotchas)
- [4. Typical Headless Workflow](#4-typical-headless-workflow)
- [5. GPU Allocation Latency & Capacity (503)](#5-gpu-allocation-latency--capacity-503)

## 1. Installation & OAuth2 Authentication

Requires Linux or macOS. Authenticates via personal **OAuth2** (`InstalledAppFlow`, token cached in OS keyring) on first command—no `gcloud` CLI or GCP ADC needed for personal Colab Pro.

```bash
uv tool install google-colab-cli
colab usage   # verifies OAuth2 and prints CCU balance + burn rate (e.g. T4: 1.32/hr)
```

*(Note: `--auth=adc` + `--public-api` targets GCP `colaboratory.googleapis.com`; default `--auth=oauth2` works with personal Google / Colab Pro accounts. Run `colab whoami` to inspect active email/scopes on 401/403.)*

## 2. Key CLI Commands & Flags

| Command | Purpose | Verified Syntax |
|---|---|---|
| `colab usage` | Show CCU balance, burn rate, and active assignments | `colab usage` |
| `colab sessions` | List active server-side sessions (auto-prunes stale) | `colab sessions` |
| `colab new` | Allocate named runtime (`T4`, `L4`, `G4`, `A100`, `H100`, `--high-mem`) | `colab new -s poc-t4 --gpu T4` |
| `colab exec` | Execute local file or piped stdin on persistent kernel (`--timeout` default 30s; `0` = no limit) | `colab exec -s poc-t4 -f job.py --timeout 0` |
| `colab run` | One-shot `new` + `exec` + `stop` (use `--keep` to retain; script output on `stdout`, `[colab]` on `stderr`) | `colab run --gpu T4 --timeout 0 job.py` |
| `colab install` | Install packages on active VM (`uv pip install --system`) | `colab install -s poc-t4 huggingface_hub` |
| `colab upload` / `download` / `ls` | Transfer or list files (`/content/...`) | `colab download -s poc-t4 /content/out.json .` |
| `colab log` | Inspect events or export session history as `.ipynb` / `.md` | `colab log -s poc-t4 -o session.ipynb` |
| `colab url` | Print/open browser URL attached to an existing CLI session | `colab url -s poc-t4` |
| `colab restart-kernel` | Reset kernel state without releasing VM | `colab restart-kernel -s poc-t4` |
| `colab stop` | Release VM (always run when done) | `colab stop -s poc-t4` or `colab stop --all` |
| `colab skill` | Print the CLI's full bundled `SKILL.md` | `colab skill` |

## 3. Agent Rules & Gotchas

- **No `-c` flag on `colab exec`**: Use `-f <script.py>` or pipe via stdin (`echo 'print(1)' | colab exec -s poc-t4`).
- **Always name sessions (`-s <name>`)**: Omitting `-s` generates a random 6-hex name; isolate parallel runs with `--config /tmp/colab-agent.json`.
- **Kernel state persists across `colab exec` calls**: Imports, variables, and `subprocess.Popen` background servers stay alive in `/content` until `colab restart-kernel` or `colab stop`.
- **Set `--timeout 0` (or `>= 300`)** on `exec`/`run` for model downloads or builds (default is `30.0`s).
- **Do not run interactive TTY commands from an agent**: Never call `colab repl`, bare `colab ssh` (without `-- CMD`), `colab auth`, or `colab drivemount` from an automated agent—they expect a TTY and hang.

## 4. Typical Headless Workflow

1. Check CCU balance: `colab usage`.
2. Provision & run:
   - Persistent multi-step session: `colab new -s poc-t4 --gpu T4` -> `colab exec -s poc-t4 -f setup.py --timeout 0` -> `colab exec -s poc-t4 -f query.py`.
   - Single-shot ephemeral job (auto-tears down even on error): `colab run --gpu T4 --timeout 0 job.py > out.json`.
3. Export notebook if needed (`colab log -s poc-t4 -o run.ipynb`) and verify teardown (`colab stop --all && colab sessions`).
4. **Reusable inference CLI runner**: [scripts/colab_infer_cli.py](../scripts/colab_infer_cli.py) mirrors the browser notebook as one-at-a-time steps that *wait* (minutes) instead of exiting:

   ```bash
   R=scripts/colab_infer_cli.py; M="--session poc --gpu L4,T4 --model nisten/qwen2.5-coder-7b-abliterated-128k-AWQ --quantization awq"
   python3 $R allocate $M --max-wait 1800 --retry-interval 300   # waits for capacity, one request in flight
   python3 $R install  $M                                        # uv + vllm
   python3 $R serve    $M                                        # 127.0.0.1:8090, waits for /v1/models
   python3 $R query    $M --payload-json /tmp/payload.json --output /tmp/reply.json
   python3 $R stop     $M                                        # always run; confirms 0 sessions
   # or: python3 $R run $M --payload-json ... (all steps + try/finally stop)
   ```

   Engine `auto`: `--gguf-file` -> `llama_cpp`; otherwise `vllm` on any CUDA tier (T4 runs AWQ/GPTQ in `float16`). TPU is rejected: abliterated models ship as AWQ/GPTQ/GGUF, which need CUDA.

*(Verified Dec 5, 2026: `colab new -s cli-l4-test --gpu L4` -> `colab exec` CUDA/`bf16` preflight -> `colab stop -s cli-l4-test` -> `colab sessions` completed headlessly in `55s` with `NVIDIA L4 22.0 GB | bf16: True` and `No active sessions found on server`.)*

## 5. GPU Allocation Latency & Capacity (503)

Colab Pro / Gemini Pro grants *access* to L4/A100, not a reservation. Observed Dec 5, 2026 (same account, same day):

- `colab new --gpu L4` succeeded in under a minute once (55s smoke test), then failed 3 times in a row with `HTTP 503 while allocating L4` after **~3m10s each** (0 CCU spent, no session created). The browser UI was blocked at the same time, so this is pool capacity, not a CLI bug.
- Later the same day, `colab_infer_cli.py allocate --gpu L4,T4` got an L4 on the first request in **94s** (session billing 2.73 CCU/hr once allocated). Capacity comes and goes: waiting works, hammering does not.
- Full step-runner run on that L4 (abliterated 7B AWQ): `install` 27s (`vllm 0.34.0`), `serve` 269s first boot, `query` ~6s each, `stop` 2s; 1.15 CCU total.
- **First A100 run** (Dec 5, 2026): `allocate --gpu A100` succeeded on the first request in **164s**; the Standard shape was an **A100-SXM4-40GB** (39.5 GB usable, sm_80) billing **9.59 CCU/hr**; `install` 25s; `/content` had 249 GB free. Do not assume 80 GB: read the preflight line from `install` before choosing the model precision.
- **Large models on a 40 GB A100**: a ~30B bf16 checkpoint (~61 GB) does not fit; serve with `--quantization fp8` (on-the-fly weight-only FP8, ~half the weight memory, bf16 compute) and a bounded `--max-model-len` (e.g. 16384). Expect the first `serve` to be dominated by the weight download; give `--ready-timeout 1800`.
- **30B fp8 first serve took 635s** (weight download + compile); queries then ran 3.5–20s each.
- **Idle sessions are reclaimed**: the first A100 session was gone ~35 min after its last query (vLLM still running in the background does not count as activity; billing simply stopped). Start the query batch immediately after `serve` and keep it running; check `colab sessions` before a batch.
- **A100 capacity is intermittent**: later the same day, 4 requests over 25 min (and a second round) all returned HTTP 503 at ~193s each, 0 CCU spent. Raise `--max-wait` (e.g. 3600) or schedule for later; switching to L4 means a smaller model and needs approval.
- Expect each step to be slow: allocation (1–3+ min), `uv pip install vllm` (~10s–1 min), first vLLM boot (2–4 min incl. weight download, `torch.compile`, flashinfer JIT). Only the query itself is fast (~9s).

Operating mode for agents:

1. **One step at a time**: `colab new` -> `colab exec` install -> `colab exec` launch server -> `colab exec` query; run each long step in the background and report its result before starting the next. The kernel (and the backgrounded server) persists between `exec` calls.
2. **On 503**: `colab_infer_cli.py allocate` keeps waiting — one request at a time, `--retry-interval` (default 300s) between rounds, up to `--max-wait` (default 1800s). Do not launch parallel or rapid-fire `colab new` calls, and do not request via CLI while the user is connecting in the browser. Fallback order (`--gpu L4,T4`) stays on cheaper/equal tiers unless the user approves a costlier one (A100/H100).
3. **Always verify** `colab sessions` / `colab usage` after a failure: a failed allocation should leave 0 active assignments.
