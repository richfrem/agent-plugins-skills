#!/usr/bin/env python3
"""
Purpose:
    Write an Ollama Modelfile for a fine-tuned GGUF model.

Key Input Dependencies:
    - The GGUF path or `hf.co/<repo>` reference for the FROM line (not opened by this script).
    - Optional text files with the system prompt and the chat template.

Usage:
    python3 generate_modelfile.py --gguf out/gguf/model.gguf --output out/Modelfile
    python3 generate_modelfile.py --gguf model.gguf --system-file system.txt --output Modelfile
    python3 generate_modelfile.py --gguf model.gguf --template-file t.txt --stop "<end_of_turn>" --output Modelfile

The built-in template is ChatML. A model family with another template needs --template-file
and its own --stop values. Exit codes: 0 done, 2 unusable input.

Index:
    CHATML_TEMPLATE, CHATML_STOPS   built-in ChatML values
    quoted                          wrap text in a Modelfile triple-quoted string
    generate_modelfile              return the Modelfile text
    build_parser, main              command line interface
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

CHATML_TEMPLATE = (
    "{{ if .System }}<|im_start|>system\n{{ .System }}<|im_end|>\n{{ end }}"
    "<|im_start|>user\n{{ .Prompt }}<|im_end|>\n<|im_start|>assistant\n"
)
CHATML_STOPS = ("<|im_start|>", "<|im_end|>")


# Modelfile strings have no escape for a triple quote, so such text cannot be written safely.
def quoted(text: str) -> str:
    """Return `text` as a triple-quoted Modelfile string."""
    if '"""' in text or text.endswith('"'):
        raise ValueError('text must not contain """ or end with a double quote')
    return f'"""{text}"""'


# Pure function so callers can test the text.
def generate_modelfile(
    gguf: str,
    system: str | None = None,
    template: str = CHATML_TEMPLATE,
    stops: tuple[str, ...] = CHATML_STOPS,
    num_ctx: int = 4096,
    temperature: float = 0.7,
    top_p: float = 0.9,
) -> str:
    """Return the Modelfile text."""
    if not gguf.strip() or "\n" in gguf:
        raise ValueError("the GGUF reference must be one non-empty line")
    if any('"' in s or "\n" in s for s in stops):
        raise ValueError("stop values must be one line without double quotes")
    parts = [f"FROM {gguf}", f"TEMPLATE {quoted(template)}"]
    if system:
        parts.append(f"SYSTEM {quoted(system)}")
    parameters = [f'PARAMETER stop "{s}"' for s in stops]
    parameters += [f"PARAMETER temperature {temperature}", f"PARAMETER top_p {top_p}", f"PARAMETER num_ctx {num_ctx}"]
    return "\n\n".join([*parts, "\n".join(parameters)]) + "\n"


# Command line definition.
def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser."""
    p = argparse.ArgumentParser(description="Generate an Ollama Modelfile.")
    p.add_argument("--gguf", "-g", required=True, help="GGUF path or hf.co reference")
    p.add_argument("--output", "-o", type=Path, required=True)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--system", "-s", help="system prompt")
    group.add_argument("--system-file", type=Path)
    p.add_argument("--template-file", type=Path, help="chat template in Ollama syntax (default: ChatML)")
    p.add_argument("--stop", action="append", help="stop value, repeatable (default: ChatML markers)")
    p.add_argument("--ctx", "-c", type=int, default=4096)
    p.add_argument("--temperature", type=float, default=0.7)
    p.add_argument("--top-p", type=float, default=0.9)
    return p


# Entry point.
def main(argv: list[str] | None = None) -> int:
    """Write the Modelfile and return the exit code."""
    a = build_parser().parse_args(argv)
    try:
        if a.template_file and not a.stop:
            raise ValueError("--template-file needs at least one --stop value")
        text = generate_modelfile(
            a.gguf,
            a.system_file.read_text(encoding="utf-8").strip() if a.system_file else a.system,
            a.template_file.read_text(encoding="utf-8") if a.template_file else CHATML_TEMPLATE,
            tuple(a.stop) if a.stop else CHATML_STOPS,
            a.ctx,
            a.temperature,
            a.top_p,
        )
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(text, encoding="utf-8")
    print(f"Wrote {a.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
