#!/usr/bin/env python3
"""
Unit tests for scripts/local_models.py.

Purpose:
    Verify model discovery (GGUF and MLX), SHA-256 hashing, pinned download command
    generation (excluding *.py for MLX), dry-run and confirmed removal with symlink
    refusal, and runtime backend probing using isolated temporary directories.

Key Input Dependencies:
    - Python standard library unittest and tempfile.
    - scripts/local_models.py in the parent skill folder.

Usage:
    python3 -m unittest discover -s tests -p "test_*.py"

Function Index:
    LocalModelsTest.test_discover_gguf_and_mlx() - Detect GGUF and MLX folders while skipping venvs.
    LocalModelsTest.test_hash_target() - Compute deterministic SHA-256 digests.
    LocalModelsTest.test_build_download_command_mlx_excludes_py() - Exclude *.py for MLX snapshots.
    LocalModelsTest.test_remove_dry_run_and_confirm() - Preview by default and delete only with confirm=True.
    LocalModelsTest.test_remove_refuses_symlinks() - Refuse direct symlinks and dirs containing symlinks.
    LocalModelsTest.test_probe_backends_auth_flags() - Confirm auth flags match security rules.
"""

from __future__ import annotations

import hashlib
import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "local_models.py"
SPEC = importlib.util.spec_from_file_location("local_models", SCRIPT_PATH)
assert SPEC is not None and SPEC.loader is not None
local_models = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(local_models)


class LocalModelsTest(unittest.TestCase):
    """Isolated unit tests for local_models.py."""

    def test_discover_gguf_and_mlx(self) -> None:
        """Detect GGUF and MLX folders while skipping mlx-env."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gguf_dir = root / "audit" / "qwen-gguf"
            gguf_dir.mkdir(parents=True)
            (gguf_dir / "model-00001-of-00002.gguf").write_bytes(b"gguf-data")

            mlx_dir = root / "audit" / "qwen-mlx"
            mlx_dir.mkdir(parents=True)
            (mlx_dir / "config.json").write_text("{}", encoding="utf-8")
            (mlx_dir / "model.safetensors").write_bytes(b"mlx-data")

            venv_dir = root / "mlx-env"
            venv_dir.mkdir()
            (venv_dir / "ignored.gguf").write_bytes(b"ignore")

            found = local_models.discover_models(root)
            formats = {Path(item["path"]).name: item["format"] for item in found}
            self.assertEqual(formats, {"qwen-gguf": "gguf", "qwen-mlx": "mlx"})

    def test_hash_target(self) -> None:
        """Compute exact SHA-256 digest for weight files inside a folder."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            weight = folder / "a.gguf"
            weight.write_bytes(b"hello-world")
            expected = hashlib.sha256(b"hello-world").hexdigest()
            self.assertEqual(local_models.hash_target(folder), {"a.gguf": expected})

    def test_build_download_command_mlx_excludes_py(self) -> None:
        """Include --exclude *.py for MLX downloads and omit it for GGUF."""
        mlx_cmd = local_models.build_download_command("org/repo", "abc123", Path("/tmp/m"), "mlx")
        self.assertIn("--exclude", mlx_cmd)
        self.assertIn("*.py", mlx_cmd)
        gguf_cmd = local_models.build_download_command("org/repo", "abc123", Path("/tmp/g"), "gguf", "a.gguf")
        self.assertNotIn("--exclude", gguf_cmd)
        self.assertIn("a.gguf", gguf_cmd)

    def test_remove_dry_run_and_confirm(self) -> None:
        """Preserve folder on dry run and remove only when confirm=True."""
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "old-model"
            target.mkdir()
            (target / "m.gguf").write_bytes(b"12345")
            preview = local_models.remove_model_path(target, confirm=False)
            self.assertEqual(preview["action"], "dry_run")
            self.assertTrue(target.exists())
            removed = local_models.remove_model_path(target, confirm=True)
            self.assertEqual(removed["action"], "removed")
            self.assertFalse(target.exists())

    def test_remove_refuses_symlinks(self) -> None:
        """Refuse removing a symlink or a folder containing a symlink."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real = root / "real"
            real.mkdir()
            (real / "w.gguf").write_bytes(b"x")
            link = root / "link"
            link.symlink_to(real)
            with self.assertRaises(ValueError):
                local_models.remove_model_path(link, confirm=True)
            container = root / "container"
            container.mkdir()
            (container / "inner-link").symlink_to(real / "w.gguf")
            with self.assertRaises(ValueError):
                local_models.remove_model_path(container, confirm=True)

    def test_probe_backends_auth_flags(self) -> None:
        """Confirm llama-server/splash allow secure-agent-host and mlx_lm.server does not."""
        info = local_models.probe_backends()
        self.assertTrue(info["llama-server"]["secure_agent_host_ok"])
        self.assertTrue(info["splash"]["secure_agent_host_ok"])
        self.assertFalse(info["mlx_lm.server"]["native_auth"])
        self.assertFalse(info["mlx_lm.server"]["secure_agent_host_ok"])


if __name__ == "__main__":
    unittest.main()
