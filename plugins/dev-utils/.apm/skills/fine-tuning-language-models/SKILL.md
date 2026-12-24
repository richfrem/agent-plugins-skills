---
name: fine-tuning-language-models
plugin: dev-utils
description: >-
  Fine-tunes open language models on chat-format JSONL with a LoRA adapter
  (Unsloth, local CUDA or Colab), then optionally merges, exports GGUF and
  writes an Ollama Modelfile. Use when validating or preparing training JSONL,
  choosing a base model, dry-running or smoke-testing a fine-tune, resuming a
  run, or comparing a base model with its adapter on held-out prompts. Not for
  allocating GPUs or serving models (colab-gpu-offload), Hub transfers
  (managing-huggingface-assets) or prompt writing.
argument-hint: "[validate|dry-run|train|evaluate|package]"
allowed-tools: Bash, Read, Write
---

# Fine-Tuning Language Models (`fine-tuning-language-models`)

Takes a dataset and a config, and produces a LoRA adapter and optional packages. The calling project owns its data, prompts, model names and profiles.

## Contents
[Constraints](#constraints) • [Who does what](#who-does-what) • [Quick start](#quick-start) • [Workflow](#workflow) • [Commands](#commands) • [Verification](#verification) • [References](#references)

## Constraints

1. **Ask before spending or publishing.** Real training, paid compute, and uploads each need the user's explicit approval. Approval for one does not cover the others. Dry runs and validation need none.
2. **Uploads are opt-in.** `train.py` contacts the Hub for uploads only with `--push`. A repository name or token alone never triggers one.
3. **Classification follows the weights.** Adapters, merged models and GGUF files carry the classification of their training data. `--push` is refused for restricted or unclassified data.
4. **No secrets in files or arguments.** `HF_TOKEN` comes from the environment.
5. **One slow step at a time.** Allocation, installs and training take minutes. Finish and report each one before starting the next.
6. **Copy the config template.** Edit a copy in the project, never the installed skill: updates overwrite it.

## Who does what

| Work | Owner |
|---|---|
| Dataset checks, training, merge, GGUF, evaluation payloads, Modelfile | this skill |
| Colab sessions, serving with vLLM, teardown and cost | `colab-gpu-offload` |
| Downloads, uploads and token checks on HuggingFace | `managing-huggingface-assets` |
| Selecting data, personas, evaluation prompts, model cards | the calling project |

## Quick start

Run from the project folder. `$SKILL` is this skill's installed folder. These commands work offline without a GPU:

```bash
python3 $SKILL/scripts/verify_ml_environment.py
python3 $SKILL/scripts/chat_dataset.py $SKILL/assets/examples/train.jsonl --eval-file $SKILL/assets/examples/eval.jsonl
uv run --no-project --with pyyaml python $SKILL/scripts/train.py --config $SKILL/assets/configs/training_config.yaml \
  --profile smoke --dataset $SKILL/assets/examples/train.jsonl --dry-run
```

## Workflow

1. **Configure.** Copy `assets/configs/training_config.yaml` into the project. Pick the model with [choosing-a-base-model.md](references/choosing-a-base-model.md).
2. **Validate.** Run `chat_dataset.py`. Fix every reported line before going on ([dataset-contract.md](references/dataset-contract.md)).
3. **Dry-run.** `train.py --dry-run` shows the resolved paths, profile, data hashes and anything that blocks the run.
4. **Train.** After approval, run `--profile smoke`, then the full profile ([training-runbook.md](references/training-runbook.md)). Use `--resume` after an interruption.
5. **Evaluate.** Build payloads with `build_eval_payloads.py` and send the same ones to the base model and the adapter.
6. **Package, if wanted.** `--stage merge`, `--stage gguf`, then `generate_modelfile.py`. Upload only after separate approval.

## Commands

| Script | Purpose | Exit codes |
|---|---|---|
| `scripts/chat_dataset.py` | Validate data, overlap and manifest | 0 valid, 1 invalid, 2 unreadable |
| `scripts/train.py` | Dry run, train, merge, GGUF | 0 done, 1 invalid data, 2 config or environment |
| `scripts/build_eval_payloads.py` | One request per held-out prompt | 0 done, 1 invalid prompts, 2 unreadable |
| `scripts/generate_modelfile.py` | Ollama Modelfile, ChatML by default | 0 done, 2 unusable input |
| `scripts/verify_ml_environment.py` | What this machine can do | 0 |

## Verification

Work through [acceptance-criteria.md](references/acceptance-criteria.md). Say which gates ran and which still need a GPU: a passing dry run says nothing about training or model quality.

## References
- [dataset-contract.md](references/dataset-contract.md): the JSONL format and the optional manifest.
- [training-runbook.md](references/training-runbook.md): Colab and local training, evaluation, packaging.
- [choosing-a-base-model.md](references/choosing-a-base-model.md): size, licence and template checks.
- [windows-wsl-cuda-setup.md](references/windows-wsl-cuda-setup.md): local CUDA environment.
- [acceptance-criteria.md](references/acceptance-criteria.md): gates from data to teardown.
