#!/usr/bin/env python3
"""
Purpose:
    Report whether this machine can fine-tune (NVIDIA CUDA) or only run inference.

Key Input Dependencies:
    - PyTorch, if installed. Nothing else; no network access.

Usage:
    python3 verify_ml_environment.py [--min-vram-gb 7.5]

Prints JSON on stdout and advice on stderr. Exit code 0 always: the report is the result.

Index:
    check_environment   collect the machine profile
    advice              one next step for the profile
    main                command line interface
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import sys
from typing import Any

DEFAULT_MIN_VRAM_GB = 7.5


# Collect facts only; the recommendation follows from them.
def check_environment(min_vram_gb: float = DEFAULT_MIN_VRAM_GB) -> dict[str, Any]:
    """Return the machine profile and its training readiness."""
    status: dict[str, Any] = {
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "is_apple_silicon": platform.system() == "Darwin" and platform.machine() == "arm64",
        "cuda_available": False,
        "device_name": None,
        "device_count": 0,
        "vram_gb": 0.0,
        "pytorch_version": None,
        "unsloth_installed": importlib.util.find_spec("unsloth") is not None,
    }
    try:
        import torch
    except ImportError:
        pass
    else:
        status["pytorch_version"] = torch.__version__
        if torch.cuda.is_available():
            memory = torch.cuda.get_device_properties(0).total_memory / 1024**3
            status.update(
                cuda_available=True,
                device_count=torch.cuda.device_count(),
                device_name=torch.cuda.get_device_name(0),
                vram_gb=round(memory, 2),
            )
    enough = status["cuda_available"] and status["vram_gb"] >= min_vram_gb
    status["ready_for_training"] = bool(enough and status["unsloth_installed"])
    status["recommended_role"] = "training_and_inference" if enough else "inference"
    return status


# Keep the advice out of the JSON so stdout stays parseable.
def advice(status: dict[str, Any]) -> str:
    """Return one next step for this machine."""
    if status["ready_for_training"]:
        return f"Ready: {status['device_name']} ({status['vram_gb']} GB)."
    if status["recommended_role"] == "training_and_inference":
        return "The GPU is large enough, but `unsloth` is not installed (references/windows-wsl-cuda-setup.md)."
    if status["cuda_available"]:
        return "The GPU has too little memory for the default profiles. Use a smaller model or a Colab GPU."
    return "No CUDA GPU. Train on WSL2/Linux with NVIDIA, or on Colab through `colab-gpu-offload`."


# Entry point.
def main(argv: list[str] | None = None) -> int:
    """Print the profile as JSON and the advice on stderr."""
    p = argparse.ArgumentParser(description="Check fine-tuning readiness of this machine.")
    p.add_argument("--min-vram-gb", type=float, default=DEFAULT_MIN_VRAM_GB)
    status = check_environment(p.parse_args(argv).min_vram_gb)
    print(json.dumps(status, indent=2))
    print(advice(status), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
