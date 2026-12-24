# Training runbook

## Contents

- [1. Prepare](#1-prepare) • [2. Train on Colab](#2-train-on-colab) • [3. Train locally](#3-train-locally) • [4. Evaluate](#4-evaluate) • [5. Package and publish](#5-package-and-publish)

`$SKILL` is this skill's installed folder. `$COLAB` is the installed folder of `colab-gpu-offload`. Find both by skill name in your agent.

## 1. Prepare

```bash
cp $SKILL/assets/configs/training_config.yaml training_config.yaml      # then edit the copy
python3 $SKILL/scripts/chat_dataset.py data/train.jsonl --eval-file data/eval.jsonl
python3 $SKILL/scripts/train.py --config training_config.yaml --profile colab-l4 --dry-run
```

A dry run prints the resolved config plus a `resolved` section with absolute paths, data hashes and `blockers`. It exits 0 when the data does not exist yet, so read `blockers` before a real run.

## 2. Train on Colab

Ask for approval to use paid compute **and** to send the data to Colab. Follow `colab-gpu-offload` for sessions, waiting and cost.

```bash
python3 $COLAB/scripts/colab_infer_cli.py allocate --session tune --gpu L4
colab install -s tune unsloth pyyaml
colab upload -s tune data/train.jsonl /content/data/train.jsonl
colab upload -s tune training_config.yaml /content/training_config.yaml
colab upload -s tune $SKILL/scripts/train.py /content/train.py
colab upload -s tune $SKILL/scripts/chat_dataset.py /content/chat_dataset.py
echo 'import os,subprocess,sys; os.chdir("/content"); subprocess.check_call([sys.executable,"train.py","--config","training_config.yaml","--profile","smoke"])' \
  | colab exec -s tune --timeout 0
```

Upload `eval_file` and `manifest` too if the config names them. When the smoke run works, repeat with the full profile.

The Colab disk is lost when the session stops. Fetch results with `colab download` (one file at a time), or, with separate approval to publish, set the Hub repository and `data.classification` in the config and add `--push` with `HF_TOKEN` in the session environment. With `--push`, every saved checkpoint is uploaded too.

Stop the session unless you evaluate next: `python3 $COLAB/scripts/colab_infer_cli.py stop --session tune`.

## 3. Train locally

Set up the environment with [windows-wsl-cuda-setup.md](windows-wsl-cuda-setup.md), then:

```bash
python3 $SKILL/scripts/train.py --config training_config.yaml --profile smoke
python3 $SKILL/scripts/train.py --config training_config.yaml --profile cuda-8gb --stage all
```

After an interruption, repeat the training command with `--resume`. Keep the same config and data.

Outputs in `export.output_dir`: `adapter/`, `checkpoints/`, `merged/`, `gguf/` and `run-manifest.json` (or `export-manifest.json` for a merge or GGUF run on its own). Some Unsloth versions add a suffix to the GGUF folder name; read the log for the final path.

## 4. Evaluate

Serve the base model with the adapter attached and send both the same payloads.

```bash
python3 $SKILL/scripts/build_eval_payloads.py --prompts data/eval.jsonl --out-dir out/eval/payloads
M="--session tune --model <base_model> --lora tuned=<adapter_repo>"
python3 $COLAB/scripts/colab_infer_cli.py install $M
python3 $COLAB/scripts/colab_infer_cli.py serve $M
for f in out/eval/payloads/*.json; do n=$(basename "$f" .json)
  python3 $COLAB/scripts/colab_infer_cli.py query $M --payload-json "$f" --output "out/eval/base_$n.txt"
  python3 $COLAB/scripts/colab_infer_cli.py query $M --query-model tuned --payload-json "$f" --output "out/eval/tuned_$n.txt"
done
python3 $COLAB/scripts/colab_infer_cli.py stop --session tune
```

Decide what counts as better before reading the answers. Include prompts for behaviour that must not get worse, such as general knowledge and refusing to guess. For chat rows, the expected answers are in `references.jsonl`.

## 5. Package and publish

```bash
python3 $SKILL/scripts/generate_modelfile.py --gguf out/gguf/<file>.gguf --system-file system.txt --output out/Modelfile
ollama create my-model -f out/Modelfile
```

Publishing is a separate decision. Use `managing-huggingface-assets` with a model card, and check the base model's licence and the data classification first.
