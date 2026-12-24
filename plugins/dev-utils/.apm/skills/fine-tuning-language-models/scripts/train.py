#!/usr/bin/env python3
"""
Purpose:
    Fine-tune a LoRA adapter with Unsloth, then optionally merge it to 16-bit
    safetensors and export GGUF. One script for a local CUDA GPU or a Colab runtime,
    driven by a config file and a hardware profile.

Key Input Dependencies:
    - A training config (YAML needs PyYAML; JSON needs nothing). Template:
      assets/configs/training_config.yaml.
    - chat_dataset.py in the same folder (upload both files to a remote runtime).
    - Chat JSONL named by `data.train_file` or --dataset.
    - A CUDA GPU with `unsloth` for real runs. --dry-run needs neither.
    - HF_TOKEN in the environment, only with --push.

Usage:
    python3 train.py --config training_config.yaml --profile smoke --dry-run
    python3 train.py --config training_config.yaml --profile smoke --stage train
    python3 train.py --config training_config.yaml --profile colab-l4 --stage all --push

Precedence: command line, then profile, then the rest of the config.
Relative paths in the config and on the command line resolve from the working directory.
Exit codes: 0 done, 1 invalid dataset, 2 invalid config, arguments or environment.

Index:
    ConfigError                 raised for a problem the user can fix in config or arguments
    read_config, load_config    parse the config and overlay a profile
    apply_arguments             overlay command line values
    inspect_data                validate the dataset files named by the config
    push_problems               reasons why --push is not allowed
    resolve_run                 paths, dataset report and readiness for a run
    precision                   choose bf16 or fp16 from the GPU
    sft_arguments               build the SFTConfig arguments for this TRL version
    train, export               the GPU stages
    write_run_manifest          record inputs and classification next to the outputs
    build_parser, main          command line interface
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import chat_dataset

SKILL_VERSION = "1.0.0"
RUNTIME_KEYS = ("load_in_4bit", "max_seq_length", "max_steps", "max_rows")
REQUIRED_RUNTIME = ("load_in_4bit", "max_seq_length")
REQUIRED = {"lora": ("r", "lora_alpha", "lora_dropout", "target_modules"), "training": ("seed",), "export": ("output_dir",)}
STAGES = ("train", "merge", "gguf")


# User-fixable problems; reported without a traceback.
class ConfigError(Exception):
    """The config, arguments or environment do not allow this run."""


# PyYAML is imported only when a YAML config is used.
def read_config(path: Path) -> dict[str, Any]:
    """Parse a JSON or YAML config file."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read config {path}: {exc.strerror}") from exc
    try:
        if path.suffix == ".json":
            cfg = json.loads(text)
        else:
            try:
                import yaml
            except ImportError as exc:
                raise ConfigError("PyYAML is needed for a YAML config (pip install pyyaml), or use a .json config") from exc
            try:
                cfg = yaml.safe_load(text)
            except yaml.YAMLError as exc:
                raise ConfigError(f"{path} is not valid YAML") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path} is not valid JSON") from exc
    if not isinstance(cfg, dict):
        raise ConfigError(f"{path} must contain a mapping")
    return cfg


# Profile values win over the shared training settings.
def load_config(path: Path, profile: str) -> dict[str, Any]:
    """Load the config, check its sections and overlay the chosen profile."""
    cfg = read_config(path)
    profiles = cfg.get("profiles")
    if not isinstance(profiles, dict) or not isinstance(profiles.get(profile), dict):
        known = ", ".join(sorted(profiles)) if isinstance(profiles, dict) else "none"
        raise ConfigError(f"unknown profile '{profile}' (available: {known})")
    for section, keys in REQUIRED.items():
        values = cfg.get(section)
        missing = [k for k in keys if not isinstance(values, dict) or k not in values]
        if missing:
            raise ConfigError(f"config section `{section}` needs: {', '.join(missing)}")
    overlay = dict(profiles[profile])
    cfg["runtime"] = {k: overlay.pop(k) for k in RUNTIME_KEYS if k in overlay}
    missing = [k for k in REQUIRED_RUNTIME if k not in cfg["runtime"]]
    if missing:
        raise ConfigError(f"profile '{profile}' needs: {', '.join(missing)}")
    cfg["training"] = {**cfg["training"], **overlay}
    cfg["data"] = dict(cfg.get("data") or {})
    return cfg


# Command line values win over everything in the config.
def apply_arguments(cfg: dict[str, Any], a: argparse.Namespace) -> None:
    """Overlay --base-model, --dataset, --eval-file, --dataset-manifest and --output-dir."""
    if a.base_model:
        cfg["base_model"] = a.base_model
    for key, value in (("train_file", a.dataset), ("eval_file", a.eval_file), ("manifest", a.dataset_manifest)):
        if value:
            cfg["data"][key] = str(value)
    if a.output_dir:
        cfg["export"]["output_dir"] = str(a.output_dir)
    if not cfg.get("base_model"):
        raise ConfigError("no base model: set `base_model` or pass --base-model")
    if not cfg["data"].get("train_file"):
        raise ConfigError("no dataset: set `data.train_file` or pass --dataset")
    declared = cfg["data"].get("classification")
    if declared and declared not in chat_dataset.CLASSIFICATIONS:
        raise ConfigError(f"`data.classification` must be one of {', '.join(chat_dataset.CLASSIFICATIONS)}")


# The dataset report also decides the classification of everything derived from it.
def inspect_data(cfg: dict[str, Any]) -> dict[str, Any]:
    """Validate the configured dataset; a file that does not exist yet is reported, not raised."""
    data = cfg["data"]
    paths = {k: Path(data[k]) for k in ("train_file", "eval_file", "manifest") if data.get(k)}
    missing = [str(p.resolve()) for p in paths.values() if not p.is_file()]
    if missing:
        return {"status": "missing", "missing": missing, "classification": data.get("classification")}
    try:
        report = chat_dataset.validate_dataset(paths["train_file"], paths.get("eval_file"), paths.get("manifest"))
    except chat_dataset.DatasetError as exc:
        return {"status": "invalid", "error": str(exc), "classification": data.get("classification")}
    stated = [c for c in (data.get("classification"), report.get("manifest", {}).get("classification")) if c]
    strictest = max(stated, key=chat_dataset.CLASSIFICATIONS.index, default=None)
    return {"status": "valid" if report["valid"] else "invalid", "classification": strictest, **report}


# Publishing is a separate decision from training, bounded by the data classification.
def push_problems(cfg: dict[str, Any], classification: str | None, stages: set[str]) -> list[str]:
    """Return the reasons why --push is not allowed; empty when it is."""
    exp = cfg["export"]
    wanted = [k for k, s in (("hub_adapter_repo", "train"), ("hub_gguf_repo", "gguf")) if s in stages and exp.get(k)]
    problems = []
    if not wanted:
        problems.append("no Hub repository is set for the chosen stage")
    if not os.environ.get("HF_TOKEN"):
        problems.append("HF_TOKEN is not set")
    if classification is None:
        problems.append("the data has no classification: set `data.classification` or use a manifest")
    elif classification == "restricted":
        problems.append("weights derived from restricted data are never pushed by this script")
    elif classification == "internal" and not exp.get("hub_private", True):
        problems.append("weights derived from internal data need `export.hub_private: true`")
    return problems


# Everything known before a GPU is touched.
def resolve_run(cfg: dict[str, Any], stages: set[str], profile: str, push: bool, resume: bool) -> dict[str, Any]:
    """Return absolute paths, the dataset report and what blocks the run."""
    out = Path(cfg["export"]["output_dir"]).resolve()
    data = inspect_data(cfg)
    blockers: list[str] = []
    if "train" in stages and data["status"] != "valid":
        blockers.append(f"dataset is {data['status']}")
    if "train" not in stages and not (out / "adapter").is_dir():
        blockers.append(f"no adapter at {out / 'adapter'}: run --stage train first")
    if resume and not list((out / "checkpoints").glob("checkpoint-*")):
        blockers.append(f"--resume needs a checkpoint in {out / 'checkpoints'}")
    if push:
        blockers.extend(push_problems(cfg, data["classification"], stages))
    return {
        "profile": profile,
        "stages": [s for s in STAGES if s in stages],
        "output_dir": str(out),
        "resume": resume,
        "push": push,
        "dataset": data,
        "blockers": blockers,
    }


# bf16 follows compute capability: torch.cuda.is_bf16_supported() is also true where bf16 is emulated.
def precision() -> tuple[bool, str]:
    """Return (use_bf16, label); native bf16 starts at compute capability 8.0."""
    try:
        import torch
    except ImportError as exc:
        raise ConfigError("PyTorch is not installed: see references/windows-wsl-cuda-setup.md") from exc
    if not torch.cuda.is_available():
        raise ConfigError("CUDA is unavailable: run on a local CUDA GPU or a Colab GPU")
    major, minor = torch.cuda.get_device_capability(0)
    memory = torch.cuda.get_device_properties(0).total_memory / 1024**3
    return major >= 8, f"{torch.cuda.get_device_name(0)} | {memory:.1f} GB | sm_{major}{minor}"


# TRL renames SFTConfig fields between versions, so unknown ones are dropped and reported.
def sft_arguments(cfg: dict[str, Any], out: Path, use_bf16: bool, push: bool, fields: set[str]) -> dict[str, Any]:
    """Return the SFTConfig arguments that this TRL version knows."""
    runtime, exp = cfg["runtime"], cfg["export"]
    kwargs = {
        "output_dir": str(out / "checkpoints"),
        "dataset_text_field": "text",
        "packing": True,
        "bf16": use_bf16,
        "fp16": not use_bf16,
        "report_to": "none",
        "max_steps": runtime.get("max_steps", -1),
        "save_strategy": "steps",
        "max_length" if "max_length" in fields else "max_seq_length": runtime["max_seq_length"],
        **cfg["training"],
        # After the config section, so a `training` key can never turn an upload on.
        "push_to_hub": push,
    }
    if push:
        kwargs.update(
            hub_model_id=exp["hub_adapter_repo"],
            hub_strategy="every_save",
            hub_private_repo=exp.get("hub_private", True),
        )
    if "warmup_ratio" in kwargs and "warmup_ratio" not in fields and "warmup_steps" not in kwargs:
        kwargs["warmup_steps"] = kwargs.pop("warmup_ratio")  # newer Transformers read a value below 1 as a ratio
    dropped = sorted(k for k in kwargs if k not in fields)
    if dropped:
        print(f"Ignoring SFTConfig fields unknown to this TRL version: {dropped}")
    return {k: v for k, v in kwargs.items() if k in fields}


# Stage 1: adapter.
def train(cfg: dict[str, Any], out: Path, use_bf16: bool, push: bool, resume: bool) -> tuple[Any, Any]:
    """Fine-tune a LoRA adapter, save it and return (model, tokenizer)."""
    import dataclasses

    from unsloth import FastLanguageModel  # must be imported before trl so its patches apply
    from datasets import Dataset
    from trl import SFTConfig, SFTTrainer

    runtime, lora, exp = cfg["runtime"], cfg["lora"], cfg["export"]
    push = push and bool(exp.get("hub_adapter_repo"))
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=cfg["base_model"],
        max_seq_length=runtime["max_seq_length"],
        load_in_4bit=runtime["load_in_4bit"],
        dtype=None,
    )
    model = FastLanguageModel.get_peft_model(
        model,
        r=lora["r"],
        lora_alpha=lora["lora_alpha"],
        lora_dropout=lora["lora_dropout"],
        target_modules=lora["target_modules"],
        bias="none",
        use_gradient_checkpointing="unsloth",
        random_state=cfg["training"]["seed"],
    )
    rows, _ = chat_dataset.load_chat_rows(Path(cfg["data"]["train_file"]))
    rows = rows[: runtime.get("max_rows") or None]
    texts = [tokenizer.apply_chat_template(r["messages"], tokenize=False) for r in rows]
    print(f"Training on {len(texts)} rows")
    fields = {f.name for f in dataclasses.fields(SFTConfig)}
    args = SFTConfig(**sft_arguments(cfg, out, use_bf16, push, fields))
    trainer = SFTTrainer(
        model=model, processing_class=tokenizer, train_dataset=Dataset.from_dict({"text": texts}), args=args
    )
    trainer.train(resume_from_checkpoint=resume or None)

    adapter = out / "adapter"
    model.save_pretrained(str(adapter))
    tokenizer.save_pretrained(str(adapter))
    print(f"ADAPTER saved to {adapter}")
    if push:
        private = exp.get("hub_private", True)
        model.push_to_hub(exp["hub_adapter_repo"], private=private)
        tokenizer.push_to_hub(exp["hub_adapter_repo"], private=private)
        print(f"ADAPTER pushed to {exp['hub_adapter_repo']}")
    return model, tokenizer


# Stages 2 and 3: optional packaging.
def export(cfg: dict[str, Any], out: Path, model: Any, tokenizer: Any, stages: set[str], push: bool) -> None:
    """Merge to 16-bit safetensors and/or export quantized GGUF via Unsloth."""
    exp = cfg["export"]
    if "merge" in stages:
        model.save_pretrained_merged(str(out / "merged"), tokenizer, save_method="merged_16bit")
        print(f"MERGED saved to {out / 'merged'}")
    if "gguf" in stages:
        method = exp.get("gguf_quantization", "q4_k_m")
        model.save_pretrained_gguf(str(out / "gguf"), tokenizer, quantization_method=method)
        print(f"GGUF saved to {out / 'gguf'}")
        if push and exp.get("hub_gguf_repo"):
            model.push_to_hub_gguf(
                exp["hub_gguf_repo"], tokenizer, quantization_method=method, private=exp.get("hub_private", True)
            )
            print(f"GGUF pushed to {exp['hub_gguf_repo']}")


# The classification of the data also applies to the weights made from it.
def write_run_manifest(cfg: dict[str, Any], run: dict[str, Any], out: Path) -> None:
    """Write run-manifest.json: resolved config, dataset hashes and classification."""
    out.mkdir(parents=True, exist_ok=True)
    settings = {k: v for k, v in cfg.items() if k != "profiles"}
    record = {"skill_version": SKILL_VERSION, "classification": run["dataset"]["classification"], "run": run, "config": settings}
    name = "run-manifest.json" if "train" in run["stages"] else "export-manifest.json"
    (out / name).write_text(json.dumps(record, indent=2, default=str) + "\n", encoding="utf-8")


# Command line definition.
def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser."""
    p = argparse.ArgumentParser(description="LoRA fine-tune, merge and GGUF export with Unsloth.")
    p.add_argument("--version", action="version",
                   version=json.dumps({"skill_version": SKILL_VERSION, "contract_version": chat_dataset.CONTRACT_VERSION}))
    p.add_argument("--config", type=Path, required=True, help="training config (.yaml or .json)")
    p.add_argument("--profile", default="smoke", help="hardware profile in the config")
    p.add_argument("--stage", default="train", choices=[*STAGES, "all"])
    p.add_argument("--dataset", type=Path, help="chat JSONL; replaces data.train_file")
    p.add_argument("--eval-file", type=Path, help="held-out chat JSONL, checked for overlap; never trained on")
    p.add_argument("--dataset-manifest", type=Path, help="sidecar with `classification` and `files` hashes")
    p.add_argument("--base-model", help="replaces base_model")
    p.add_argument("--output-dir", type=Path, help="replaces export.output_dir")
    p.add_argument("--resume", action="store_true", help="continue from the last checkpoint in the output folder")
    p.add_argument("--push", action="store_true", help="also upload to the configured Hub repositories (needs approval)")
    p.add_argument("--dry-run", action="store_true", help="print the resolved run and exit; no GPU, network or writes")
    return p


# Entry point.
def main(argv: list[str] | None = None) -> int:
    """Resolve the run, then print it (--dry-run) or execute it."""
    a = build_parser().parse_args(argv)
    stages = set(STAGES) if a.stage == "all" else {a.stage}
    try:
        cfg = load_config(a.config, a.profile)
        apply_arguments(cfg, a)
        run = resolve_run(cfg, stages, a.profile, a.push, a.resume)
        invalid = run["dataset"]["status"] == "invalid"
        if a.dry_run:
            print(json.dumps({**cfg, "resolved": run}, indent=2, default=str))
            for blocker in run["blockers"]:
                print(f"NOT READY: {blocker}", file=sys.stderr)
            return 1 if invalid else 0
        if run["blockers"]:
            for blocker in run["blockers"]:
                print(f"ERROR: {blocker}", file=sys.stderr)
            return 1 if invalid and "train" in stages else 2
        use_bf16, label = precision()
        print(f"GPU: {label} | bf16={use_bf16} | base={cfg['base_model']} | profile={a.profile}")
        out = Path(run["output_dir"])
        write_run_manifest(cfg, run, out)
        if "train" in stages:
            model, tokenizer = train(cfg, out, use_bf16, a.push, a.resume)
        else:
            from unsloth import FastLanguageModel

            model, tokenizer = FastLanguageModel.from_pretrained(
                model_name=str(out / "adapter"),
                max_seq_length=cfg["runtime"]["max_seq_length"],
                load_in_4bit=cfg["runtime"]["load_in_4bit"],
            )
        export(cfg, out, model, tokenizer, stages, a.push)
    except ConfigError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
