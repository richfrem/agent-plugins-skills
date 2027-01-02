#!/usr/bin/env python3
"""
Local model inventory, verification, safe cleanup, download helper, and loopback chat.

Purpose:
    Discover downloaded local LLM weights (GGUF shards and MLX snapshots) under a
    root directory (default ~/models), probe installed local inference runtimes
    (llama-server, splash, mlx_lm, hf), compute SHA-256 checksums, preview pinned
    Hugging Face downloads, safely preview/remove model folders (refusing symlinks),
    and send bounded chat prompts directly to a loopback OpenAI-compatible server
    without requiring cli-agent.

Key Input Dependencies:
    - Python 3.10+ standard library only (no third-party imports).
    - Optional external binaries detected via PATH: llama-server, splash, hf, mlx_lm.
    - Optional API key file passed via --api-key-file for authenticated chat.

Usage:
    python3 scripts/local_models.py list [--models-dir ~/models] [--json]
    python3 scripts/local_models.py backends [--json]
    python3 scripts/local_models.py hash <path>
    python3 scripts/local_models.py download --repo REPO --revision REV --dest DIR --format gguf|mlx [--file FILE]
    python3 scripts/local_models.py remove <path> [--yes]
    python3 scripts/local_models.py chat --port 8090 --model NAME --prompt "..." [--api-key-file PATH]

Function Index:
    _dir_size() - Sum regular file sizes inside a directory without following symlinks.
    _classify_model_dir() - Identify GGUF, MLX, or empty model folder metadata.
    discover_models() - Walk a models root and return structured model entries.
    probe_backends() - Check installed local inference runtimes and auth support.
    sha256_file() - Stream SHA-256 digest of a single file.
    hash_target() - Compute SHA-256 digests for a file or directory of weights.
    build_download_command() - Build a safe pinned hf download command list.
    remove_model_path() - Dry-run or delete a model directory after symlink safety checks.
    send_chat() - Send one chat completion request to a loopback OpenAI-compatible server.
    build_parser() - Construct the argparse CLI parser.
    main() - CLI entry point.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

CHUNK_SIZE = 1024 * 1024
DEFAULT_MODELS_DIR = Path.home() / "models"
WEIGHT_SUFFIXES = (".gguf", ".safetensors")


# Sum regular file bytes without following symlinks so reported sizes stay truthful.
def _dir_size(path: Path) -> int:
    """Return total byte size of regular files under a directory.

    Args:
        path: Directory to inspect.

    Returns:
        Total size in bytes.
    """
    total = 0
    for root, _, files in os.walk(path, followlinks=False):
        for name in files:
            candidate = Path(root) / name
            if not candidate.is_symlink():
                total += candidate.stat().st_size
    return total


# Classify a directory as gguf, mlx, or empty based on weight files present.
def _classify_model_dir(directory: Path) -> dict[str, Any] | None:
    """Inspect a single directory and return model metadata if relevant.

    Args:
        directory: Candidate model directory.

    Returns:
        Structured metadata dict, or None if no model weights or config exist.
    """
    if not directory.is_dir() or directory.is_symlink():
        return None
    children = [p for p in directory.iterdir() if not p.name.startswith(".")]
    ggufs = sorted(p.name for p in children if p.is_file() and p.suffix == ".gguf")
    safetensors = sorted(p.name for p in children if p.is_file() and p.suffix == ".safetensors")
    has_config = any(p.is_file() and p.name == "config.json" for p in children)
    if ggufs:
        return {
            "path": str(directory),
            "format": "gguf",
            "files": len(ggufs),
            "first_file": ggufs[0],
            "size_bytes": _dir_size(directory),
            "backends": ["llama-server", "splash (M3+)"],
        }
    if safetensors or (has_config and any(p.suffix == ".safetensors" for p in directory.rglob("*.safetensors"))):
        return {
            "path": str(directory),
            "format": "mlx",
            "files": len(safetensors),
            "first_file": safetensors[0] if safetensors else "",
            "size_bytes": _dir_size(directory),
            "backends": ["mlx_lm.server (no auth)", "splash (M3+)"],
        }
    return None


# Discover downloaded GGUF and MLX model directories up to three levels deep.
def discover_models(models_dir: Path = DEFAULT_MODELS_DIR) -> list[dict[str, Any]]:
    """Scan a models root directory for GGUF and MLX model folders.

    Args:
        models_dir: Root directory to scan (default ~/models).

    Returns:
        List of discovered model metadata dictionaries sorted by path.
    """
    if not models_dir.is_dir():
        return []
    found: list[dict[str, Any]] = []
    visited: set[Path] = set()
    for root, dirs, _ in os.walk(models_dir, followlinks=False):
        current = Path(root)
        # Skip Python virtual environments and hidden caches.
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in ("mlx-env", "venv", "__pycache__"))
        if any(parent in visited for parent in current.parents):
            continue
        meta = _classify_model_dir(current)
        if meta is not None:
            found.append(meta)
            visited.add(current)
            dirs[:] = []
    return sorted(found, key=lambda item: item["path"])


# Report available local inference runtimes and whether they support native API key auth.
def probe_backends() -> dict[str, dict[str, Any]]:
    """Probe PATH for local inference servers and Hugging Face CLI.

    Returns:
        Mapping of runtime name to availability, path, and auth metadata.
    """
    specs = {
        "llama-server": {"native_auth": True, "secure_agent_host_ok": True, "formats": ["gguf"]},
        "splash": {"native_auth": True, "secure_agent_host_ok": True, "formats": ["gguf", "mlx"]},
        "mlx_lm.server": {"native_auth": False, "secure_agent_host_ok": False, "formats": ["mlx"]},
        "hf": {"native_auth": None, "secure_agent_host_ok": None, "formats": ["download"]},
    }
    results: dict[str, dict[str, Any]] = {}
    for name, info in specs.items():
        binary = shutil.which(name)
        results[name] = {"installed": binary is not None, "path": binary, **info}
    return results


# Stream a file in 1 MiB chunks to compute its SHA-256 hex digest.
def sha256_file(path: Path) -> str:
    """Compute the SHA-256 hex digest for a single file.

    Args:
        path: File path to hash.

    Returns:
        Lowercase SHA-256 hex string.
    """
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


# Compute SHA-256 digests for a weight file or all weight files inside a directory.
def hash_target(target: Path) -> dict[str, str]:
    """Hash one file or all GGUF/safetensors files under a directory.

    Args:
        target: File or directory path.

    Returns:
        Mapping of relative/file name to SHA-256 hex digest.
    """
    if not target.exists():
        raise FileNotFoundError(f"path not found: {target}")
    if target.is_file():
        return {target.name: sha256_file(target)}
    hashes: dict[str, str] = {}
    for item in sorted(target.iterdir()):
        if item.is_file() and not item.is_symlink() and item.suffix in WEIGHT_SUFFIXES:
            hashes[item.name] = sha256_file(item)
    return hashes


# Construct a safe pinned Hugging Face download command (excluding *.py for MLX).
def build_download_command(
    repo: str,
    revision: str,
    dest: Path,
    model_format: str,
    filename: str | None = None,
) -> list[str]:
    """Build a pinned `hf download` command without executing it.

    Args:
        repo: Hugging Face repository ID (owner/name).
        revision: Pinned commit SHA or tag.
        dest: Local target directory.
        model_format: Either 'gguf' or 'mlx'.
        filename: Optional single GGUF file to download.

    Returns:
        Command argument list ready for user review and execution.
    """
    cmd = ["hf", "download", repo]
    if filename:
        cmd.append(filename)
    cmd.extend(["--revision", revision, "--local-dir", str(dest)])
    if model_format == "mlx":
        cmd.extend(["--exclude", "*.py"])
    return cmd


# Safely preview or delete a model directory, refusing symlinks and missing targets.
def remove_model_path(target: Path, confirm: bool = False) -> dict[str, Any]:
    """Preview or delete a local model folder safely.

    Args:
        target: Model directory to remove.
        confirm: Delete only when True; otherwise return dry-run summary.

    Returns:
        Result dictionary with action, size, and symlink safety status.
    """
    if not target.exists() and not target.is_symlink():
        raise FileNotFoundError(f"path not found: {target}")
    if target.is_symlink():
        raise ValueError(f"refusing to remove symlink: {target}")
    if target.is_dir():
        for root, dirs, files in os.walk(target, followlinks=False):
            for name in (*dirs, *files):
                if (Path(root) / name).is_symlink():
                    raise ValueError(f"refusing to remove directory containing symlink: {Path(root) / name}")
        size = _dir_size(target)
        if confirm:
            shutil.rmtree(target)
            return {"action": "removed", "path": str(target), "size_bytes": size}
        return {"action": "dry_run", "path": str(target), "size_bytes": size}
    size = target.stat().st_size
    if confirm:
        target.unlink()
        return {"action": "removed", "path": str(target), "size_bytes": size}
    return {"action": "dry_run", "path": str(target), "size_bytes": size}


# Send one bounded chat completion request to a loopback OpenAI-compatible server.
def send_chat(
    port: int,
    model: str,
    prompt: str,
    api_key_file: Path | None = None,
    max_tokens: int = 256,
    timeout: int = 60,
) -> str:
    """Send a single user prompt to `http://127.0.0.1:<port>/v1/chat/completions`.

    Args:
        port: Loopback TCP port of the running model server.
        model: Model identifier expected by the server.
        prompt: User message text.
        api_key_file: Optional path to a file containing the Bearer API key.
        max_tokens: Maximum tokens to generate.
        timeout: Request timeout in seconds.

    Returns:
        Assistant response text.
    """
    headers = {"Content-Type": "application/json"}
    if api_key_file is not None:
        key = api_key_file.read_text(encoding="utf-8").strip()
        headers["Authorization"] = f"Bearer {key}"
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
    }).encode("utf-8")
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request("POST", "/v1/chat/completions", body=body, headers=headers)
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", errors="replace")
        if resp.status >= 400:
            raise RuntimeError(f"server returned HTTP {resp.status}: {raw[:300]}")
        data = json.loads(raw)
        return str(data["choices"][0]["message"]["content"])
    finally:
        conn.close()


# Build the CLI argument parser with one subcommand per lifecycle task.
def build_parser() -> argparse.ArgumentParser:
    """Build the argparse parser for local model management commands.

    Returns:
        Configured ArgumentParser.
    """
    parser = argparse.ArgumentParser(description="Manage downloaded local LLM models.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="list downloaded GGUF and MLX models")
    p_list.add_argument("--models-dir", type=Path, default=DEFAULT_MODELS_DIR)
    p_list.add_argument("--json", action="store_true")

    p_back = sub.add_parser("backends", help="probe installed local runtimes")
    p_back.add_argument("--json", action="store_true")

    p_hash = sub.add_parser("hash", help="compute SHA-256 digests for model weights")
    p_hash.add_argument("path", type=Path)

    p_dl = sub.add_parser("download", help="preview a safe pinned hf download command")
    p_dl.add_argument("--repo", required=True)
    p_dl.add_argument("--revision", required=True)
    p_dl.add_argument("--dest", type=Path, required=True)
    p_dl.add_argument("--format", choices=("gguf", "mlx"), required=True)
    p_dl.add_argument("--file", default=None)

    p_rm = sub.add_parser("remove", help="dry-run or delete a model folder (refuses symlinks)")
    p_rm.add_argument("path", type=Path)
    p_rm.add_argument("--yes", action="store_true")

    p_chat = sub.add_parser("chat", help="send one prompt to a loopback model server")
    p_chat.add_argument("--port", type=int, required=True)
    p_chat.add_argument("--model", required=True)
    p_chat.add_argument("--prompt", required=True)
    p_chat.add_argument("--api-key-file", type=Path, default=None)
    p_chat.add_argument("--max-tokens", type=int, default=256)
    return parser


def _fmt_gb(num_bytes: int) -> str:
    """Format byte counts cleanly in GiB."""
    return f"{num_bytes / (1024 ** 3):.1f} GiB"


def main(argv: list[str] | None = None) -> int:
    """Execute the requested CLI subcommand.

    Args:
        argv: Optional argument list (defaults to sys.argv[1:]).

    Returns:
        Exit status code (0 on success).
    """
    args = build_parser().parse_args(argv)
    if args.command == "list":
        items = discover_models(args.models_dir.expanduser())
        if args.json:
            print(json.dumps(items, indent=2))
        elif not items:
            print(f"No GGUF or MLX models found under {args.models_dir}.")
        else:
            for item in items:
                print(f"{item['format']:4s}  {_fmt_gb(item['size_bytes']):>9s}  {item['path']}  [{', '.join(item['backends'])}]")
        return 0
    if args.command == "backends":
        info = probe_backends()
        if args.json:
            print(json.dumps(info, indent=2))
        else:
            for name, row in info.items():
                status = row["path"] if row["installed"] else "not installed"
                auth = "" if row["native_auth"] is None else (" (native auth)" if row["native_auth"] else " (NO native auth)")
                print(f"{name:14s}  {status}{auth}")
        return 0
    if args.command == "hash":
        print(json.dumps(hash_target(args.path.expanduser()), indent=2))
        return 0
    if args.command == "download":
        cmd = build_download_command(args.repo, args.revision, args.dest.expanduser(), args.format, args.file)
        print(" ".join(cmd))
        return 0
    if args.command == "remove":
        result = remove_model_path(args.path.expanduser(), confirm=args.yes)
        print(json.dumps(result, indent=2))
        return 0
    if args.command == "chat":
        print(send_chat(args.port, args.model, args.prompt, args.api_key_file, args.max_tokens))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
