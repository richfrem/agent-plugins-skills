"""Purpose: Offline unit checks for selection, profile isolation and local persistence.

Key Input Dependencies: unittest, NumPy and local adapter modules.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from constants import (COLLECTION, ENGLISH, MODEL_CACHE_ENV, MODEL_OPTIONS, PROFILE_PATH, PROJECT_ROOT_ENV,
                       RELATIONAL, REVIEW, SNAPSHOT)
from local_store import LocalIndex, Snapshot
from select_vector import recommend
from backend import IngestOptions, open_backend
from vector import main


class VectorModes(unittest.TestCase):
    """Use disposable inputs and deterministic vectors without model downloads."""

    def setUp(self) -> None:
        """Allocate an isolated consumer root and two distinguishable passages."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.source = self.root / "items.jsonl"
        self.source.write_text('{"id":"a","text":"one"}\n{"id":"b","text":"two","group":"g"}\n')
        self.inputs = dict(language="english", passage="short", matching="paraphrases", updates="batch",
                           access="single-writer", search="exact", deployment="local-only",
                           records=100, matrix_mib=1)

    def test_decisions(self) -> None:
        """Conflicting constraints must not trigger silent fallback."""
        for options, expected in [
            ({}, SNAPSHOT), (dict(records=1000), RELATIONAL), (dict(search="sql"), RELATIONAL),
            (dict(updates="row-updates"), RELATIONAL), (dict(search="filtered-ann"), COLLECTION),
            (dict(access="multi-writer"), REVIEW), (dict(matching="lexical"), None),
            (dict(language="multilingual", passage="long"), REVIEW),
        ]:
            self.assertEqual(recommend(argparse.Namespace(**(self.inputs | options)))["backend"], expected)

    def test_profile_preview_and_merge(self) -> None:
        """Keep unrelated settings and reject collisions on resume."""
        decision = self.root / "decision.json"
        decision.write_text(json.dumps(recommend(argparse.Namespace(**self.inputs))))
        config = self.root / PROFILE_PATH
        config.parent.mkdir(parents=True)
        config.write_text('{"profiles":{"other":{"extra":1}},"default_profile":"other"}')
        command = [sys.executable, str(SCRIPTS / "configure_local.py"), "--decision", str(decision),
                   "--profile", "example", "--records", self.source.name, "--index", "x.npz",
                   "--revision", "v1"]
        env = {**os.environ, PROJECT_ROOT_ENV: str(self.root)}
        subprocess.run(command, env=env, check=True, capture_output=True)
        self.assertNotIn("example", config.read_text())
        command.append("--apply")
        subprocess.run(command, env=env, check=True, capture_output=True)
        data = json.loads(config.read_text())
        self.assertEqual(data["profiles"]["other"]["extra"], 1)
        self.assertEqual(data["default_profile"], "other")
        self.assertNotEqual(subprocess.run(command, env=env, capture_output=True).returncode, 0)

    def test_profile_dispatch(self) -> None:
        """Send an untagged profile to Chroma and fail closed on unknown storage."""
        config = self.root / PROFILE_PATH
        config.parent.mkdir(parents=True)
        config.write_text('{"profiles":{"old":{},"bad":{"backend":"invalid"}}}')
        with patch.dict(os.environ, {PROJECT_ROOT_ENV: str(self.root)}), patch("backend.importlib.import_module") as load:
            open_backend("old")
            self.assertEqual(load.call_args.args[0], "chroma_backend")
            with patch.object(sys, "argv", ["vector", "audit", "--profile", "bad"]):
                with self.assertRaisesRegex(SystemExit, "Unsupported backend"):
                    main()
            self.assertEqual(load.call_count, 1)

    def test_lifecycle(self) -> None:
        """Exercise both storage implementations with the same inputs."""
        for backend, suffix in [(SNAPSHOT, ".npz"), (RELATIONAL, ".sqlite")]:
            with self.subTest(backend=backend):
                self.check_records(backend, suffix)

    def test_model_cache_is_durable(self) -> None:
        """Default outside the system temp folder, which is purged, and honour an override."""
        for override, expected in [(None, Path.home() / ".cache" / "fastembed"), (str(self.root), self.root)]:
            env = {k: v for k, v in os.environ.items() if k != MODEL_CACHE_ENV}
            env |= {MODEL_CACHE_ENV: override} if override else {}
            index = LocalIndex(Snapshot(self.root / "none.npz"), self.source, MODEL_OPTIONS[ENGLISH][0], "1")
            with patch.dict(os.environ, env, clear=True), patch("fastembed.TextEmbedding") as model:
                model.return_value.embed.return_value = np.eye(1, MODEL_OPTIONS[ENGLISH][1])
                index.encode(["one"])
            self.assertEqual(model.call_args.kwargs, dict(cache_dir=str(expected), local_files_only=True))

    def check_records(self, backend: str, suffix: str) -> None:
        """Check preview, retrieval, incremental refresh and stale rejection."""
        original = self.source.read_text()
        profile = dict(backend=backend, provider="fastembed", records=self.source.name,
                       index="index" + suffix, embedding_model=MODEL_OPTIONS[ENGLISH][0], revision="1")

        config = self.root / PROFILE_PATH
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(json.dumps({"profiles": {"demo": profile}}))

        def run(mode: str, apply: bool = False, group: str | None = None) -> dict:
            index = open_backend("demo", self.root)
            if mode == "ingest":
                return index.ingest(IngestOptions(apply=apply))
            if mode == "query":
                return {"hits": index.query("one", 1, group)}
            return index.audit() if mode == "audit" else index.cleanup(apply)

        def encode(texts: list[str], **kwargs: object) -> np.ndarray:
            return np.eye(2, MODEL_OPTIONS[ENGLISH][1], dtype=np.float32)[[int(t != "one") for t in texts]]

        with patch.object(LocalIndex, "encode", side_effect=encode) as mock:
            self.assertFalse(run("ingest")["applied"])
            self.assertTrue(run("ingest", True)["applied"])
            self.assertFalse(run("ingest", True)["applied"])
            self.assertEqual(mock.call_count, 1)
            self.assertEqual(run("query")["hits"][0]["id"], "a")
            self.assertEqual(run("query", group="g")["hits"][0]["id"], "b")
            self.source.write_text(original.replace("two", "new"))
            with self.assertRaises(ValueError):
                run("query")
            run("ingest", True)
            self.assertEqual(mock.call_args.args[0], ["new"])
            self.source.write_text(original.splitlines()[0])
            self.assertEqual(run("cleanup")["removed"], 1)
            self.assertTrue(run("cleanup", True)["applied"])
            self.assertEqual(run("audit")["removed"], 0)
        self.source.write_text(original)
