"""Purpose: Offline unit checks for selection, profile isolation and local persistence.

Key Input Dependencies: requirements-local.txt.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from backend import build, open_backend
from constants import (COLLECTION, ENGLISH, FASTEMBED, FILES, MODEL_CACHE_ENV, MODEL_OPTIONS, PROFILE_PATH,
                       PROJECT_ROOT_ENV, RECORDS, RELATIONAL, REVIEW, SNAPSHOT)
from embedders import FastEmbedder, SentenceTransformerEmbedder
from preparers import FilePreparer
from project_files import load_manifest, read_file
from select_vector import recommend
from vector import main
from vector_config import convert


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

    def test_recommendation_names_the_answer_behind_it(self) -> None:
        """A wrong answer is easy to spot, and the user is asked before anything is built."""
        for options, cause in [(dict(updates="row-updates"), "row-updates"), (dict(search="sql"), "'sql'"),
                               (dict(records=1000), "memory budget")]:
            result = recommend(argparse.Namespace(**(self.inputs | options)))
            self.assertIn(cause, result["reason"])
            self.assertIn("after they choose", result["next_step"])

    def test_standard_name_and_existing_search_files(self) -> None:
        """Project files get one name everywhere, and the preview shows what is already there."""
        (self.root / "search-index").mkdir()
        (self.root / "search-index/claims.npz").write_bytes(b"x")
        env = {**os.environ, PROJECT_ROOT_ENV: str(self.root)}
        command = [sys.executable, str(SCRIPTS / "configure.py")]
        for kind, code in [(FILES, 0), (RECORDS, 2)]:
            (self.root / "vector_decision.json").write_text(json.dumps(recommend(argparse.Namespace(**self.inputs, input=kind))))
            done = subprocess.run([*command, *(["--input", self.source.name] if code else [])], env=env, capture_output=True, text=True)
            self.assertEqual(done.returncode, code)
            if not code:
                shown = json.loads(done.stdout)
                self.assertEqual((shown["settings"]["store"]["path"], shown["other_search_files"]),
                                 ("search-index/source-files.npz", ["claims.npz"]))
        self.assertIn("a name that says what they hold", done.stderr)

    def test_profile_preview_and_merge(self) -> None:
        """Keep unrelated settings and reject collisions on resume."""
        decision = self.root / "decision.json"
        decision.write_text(json.dumps(recommend(argparse.Namespace(**self.inputs))))
        config = self.root / PROFILE_PATH
        config.parent.mkdir(parents=True)
        other = {"extra": 1, "source": {"kind": "files", "manifest": "m.json"}, "store": {"kind": "chroma", "path": "db"},
                 "embedder": {"provider": "fastembed", "model": "x"}}
        config.write_text(json.dumps({"version": 3, "profiles": {"other": other}, "default_profile": "other"}))
        command = [sys.executable, str(SCRIPTS / "configure.py"), "--decision", str(decision),
                   "--profile", "example", "--input", self.source.name, "--index", "x.npz"]
        env = {**os.environ, PROJECT_ROOT_ENV: str(self.root)}
        subprocess.run(command, env=env, check=True, capture_output=True)
        self.assertNotIn("example", config.read_text())
        command.append("--apply")
        subprocess.run(command, env=env, check=True, capture_output=True)
        data = json.loads(config.read_text())
        self.assertEqual(data["profiles"]["other"], other)
        self.assertEqual(data["profiles"]["example"], {
            "decision": "decision.json", "source": {"kind": RECORDS, "path": self.source.name},
            "embedder": {"provider": FASTEMBED, "model": MODEL_OPTIONS[ENGLISH][0],
                         "revision": "aa8f8b060edb00e03bfdd08813a2949946c8ba55"},
            "store": {"kind": SNAPSHOT, "path": "x.npz"}})
        self.assertEqual(data["default_profile"], "other")
        self.assertNotEqual(subprocess.run(command, env=env, capture_output=True).returncode, 0)

    def test_profile_dispatch(self) -> None:
        """Send an untagged older profile to Chroma and fail closed on unknown storage."""
        config = self.root / PROFILE_PATH
        config.parent.mkdir(parents=True)
        config.write_text('{"profiles":{"old":{"manifest":"m.json"},"bad":{"backend":"invalid","index":"x","records":"r"}}}')
        with patch.dict(os.environ, {PROJECT_ROOT_ENV: str(self.root)}), patch("backend.importlib.import_module") as load:
            open_backend("old")
            self.assertEqual([call.args[0] for call in load.call_args_list], ["preparers", "embedders", "store_chroma"])
            with patch.object(sys, "argv", ["vector", "audit", "--profile", "bad"]):
                with self.assertRaisesRegex(SystemExit, "Unsupported store: invalid"):
                    main()
            self.assertEqual(load.call_count, 3)

    def test_model_cache_is_durable(self) -> None:
        """Default outside the system temp folder, which is purged, and honour an override."""
        for override, expected in [(None, Path.home() / ".cache" / "fastembed"), (str(self.root), self.root)]:
            env = {k: v for k, v in os.environ.items() if k != MODEL_CACHE_ENV}
            env |= {MODEL_CACHE_ENV: override} if override else {}
            with patch.dict(os.environ, env, clear=True), patch("huggingface_hub.snapshot_download") as fetch:
                fetch.return_value = str(self.root)
                (self.root / "model_optimized.onnx").touch()
                FastEmbedder({"model": MODEL_OPTIONS[ENGLISH][0]}).locate()
            asked = fetch.call_args.kwargs
            self.assertEqual((asked["cache_dir"], asked["local_files_only"], asked["revision"]),
                             (str(expected), True, "aa8f8b060edb00e03bfdd08813a2949946c8ba55"))

    def test_asks_only_for_files_that_fastembed_caches(self) -> None:
        """Extra patterns would make a model cached by FastEmbed look incomplete."""
        from fastembed import TextEmbedding
        from fastembed.common.model_management import ModelManagement

        embedder = FastEmbedder({"model": MODEL_OPTIONS[ENGLISH][0]})
        with patch("fastembed.common.model_management.snapshot_download", side_effect=OSError) as fetch:
            with self.assertRaises(OSError):
                ModelManagement.download_files_from_huggingface(
                    embedder.repo, str(self.root), extra_patterns=[embedder.files()[-1]], local_files_only=True)
        self.assertLessEqual(set(embedder.files()), set(fetch.call_args.kwargs["allow_patterns"]))
        self.assertTrue(TextEmbedding.list_supported_models())

    def test_partial_model_is_missing(self) -> None:
        """A cached folder without the weights does not count."""
        with patch("huggingface_hub.snapshot_download", return_value=str(self.root)):
            self.assertFalse(FastEmbedder({"model": MODEL_OPTIONS[ENGLISH][0]}).available())

    def test_unpinned_model_is_refused(self) -> None:
        """An unknown model needs an exact revision."""
        with self.assertRaisesRegex(ValueError, "revision"):
            SentenceTransformerEmbedder({"model": "someone/model"})

    def test_repository_code_is_never_run(self) -> None:
        """Load from the pinned folder with remote code refused, whatever the profile says."""
        fake = Mock()
        with patch.dict(sys.modules, sentence_transformers=fake):
            SentenceTransformerEmbedder({"model": "a/b", "revision": "c", "trust_remote_code": True}).open(Path("/x"))
        self.assertIs(fake.SentenceTransformer.call_args.kwargs["trust_remote_code"], False)

    def test_older_profiles_convert(self) -> None:
        """Keep every choice, and drop only what no longer has a meaning."""
        self.assertEqual(convert({"backend": RELATIONAL, "provider": FASTEMBED, "records": "r.jsonl", "index": "x.sqlite",
                                  "embedding_model": "m", "revision": "label", "note": "keep"}),
                         {"source": {"kind": RECORDS, "path": "r.jsonl"}, "embedder": {"provider": FASTEMBED, "model": "m"},
                          "store": {"kind": RELATIONAL, "path": "x.sqlite"}, "note": "keep"})
        new = convert({"manifest": "m.json", "child_collection": "c", "parent_collection": "p", "chroma_data_path": "db",
                       "chroma_host": "", "chroma_port": 9, "child_chunk_size": 10, "device": "cuda", "batch_size": 5})
        self.assertEqual(new, {
            "source": {"kind": FILES, "manifest": "m.json", "child_size": 10},
            "embedder": {"provider": "sentence-transformers", "device": "cuda", "model": MODEL_OPTIONS["long"][0]},
            "store": {"kind": COLLECTION, "collection": "c", "path": "db", "port": 9}})
        self.assertEqual(convert(new), new)

    def test_migration_previews_backs_up_and_runs_once(self) -> None:
        """Rewrite the file only when asked, keeping the old one."""
        config = self.root / PROFILE_PATH
        config.parent.mkdir(parents=True)
        old = '{"version":2,"default_profile":"p","profiles":{"p":{"manifest":"m.json"}}}'
        config.write_text(old)
        env = {**os.environ, PROJECT_ROOT_ENV: str(self.root)}
        command = [sys.executable, str(SCRIPTS / "migrate_profiles.py")]
        subprocess.run(command, env=env, check=True, capture_output=True)
        self.assertEqual(config.read_text(), old)
        for needed in (True, False):
            out = subprocess.run([*command, "--apply"], env=env, check=True, capture_output=True, text=True).stdout
            self.assertEqual(json.loads(out)["applied"], needed)
        self.assertEqual(config.with_name("vector_profiles.json.v2.bak").read_text(), old)
        data = json.loads(config.read_text())
        self.assertEqual((data["version"], data["default_profile"]), (3, "p"))
        self.assertEqual(data["profiles"]["p"]["embedder"]["revision"], "e9b6763023c676ca8431644204f50c2b100d9aab")

    def test_settings_may_sit_beside_the_project_files(self) -> None:
        """Use a visible settings file, find it from a subfolder, name it in status, and refuse two."""
        visible = self.root / "vector_profiles.json"
        visible.write_text('{"version":3,"profiles":{}}')
        (self.root / "sub").mkdir()
        env = {k: v for k, v in os.environ.items() if k != PROJECT_ROOT_ENV}
        command = [sys.executable, str(SCRIPTS / "vector.py"), "status"]
        done = subprocess.run(command, cwd=self.root / "sub", env=env, check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(done.stdout)["settings_file"], str(visible.resolve()))
        hidden = self.root / PROFILE_PATH
        hidden.parent.mkdir(parents=True)
        hidden.write_text(visible.read_text())
        done = subprocess.run(command, cwd=self.root, env=env, capture_output=True, text=True)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("Two settings files found", done.stderr)

    def test_paths_default_to_one_layout(self) -> None:
        """Choosing the project folder is enough: settings are visible and the index is ignored by Git."""
        for kind, options, index in [(SNAPSHOT, {}, "search-index/notes.npz"),
                                     (COLLECTION, {"search": "filtered-ann"}, "search-index/docs")]:
            files = kind == COLLECTION
            inputs = self.inputs | options | ({"input": FILES} if files else {})
            (self.root / "vector_decision.json").write_text(json.dumps(recommend(argparse.Namespace(**inputs))))
            command = [sys.executable, str(SCRIPTS / "configure.py"), "--profile", Path(index).stem, "--apply",
                       *([] if files else ["--input", self.source.name])]
            env = {**os.environ, PROJECT_ROOT_ENV: str(self.root)}
            done = subprocess.run(command, env=env, check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(done.stdout)["settings"]["store"]["path"], index)
        self.assertEqual(sorted(path.name for path in self.root.glob("vector_*")),
                         ["vector_decision.json", "vector_manifest.json", "vector_profiles.json"])
        self.assertEqual((self.root / "search-index/.gitignore").read_text(), "*\n")

    def test_files_are_suggested_then_saved_once(self) -> None:
        """Suggest folders from the same repository, leave out ignored files, and never replace a manifest."""
        area = self.root / "area"
        for name, text in {"src/deep/a.py": "LIMIT = 7\n", "src/flow.mmd": "graph", "src/x.bin": "x", "src/tests/t.py": "x",
                           "src/private/p.md": "x", ".gitignore": "private/\n", "area/notes.md": "n"}.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(text)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        command = [sys.executable, str(SCRIPTS / "select_files.py")]
        env = {**os.environ, PROJECT_ROOT_ENV: str(area)}

        def run(*options: str) -> subprocess.CompletedProcess:
            """Run the command in the area."""
            return subprocess.run([*command, *options], env=env, capture_output=True, text=True)

        shown = json.loads(run("--start", "../src").stdout)
        self.assertEqual((shown["files"], shown["by_type"], shown["types_left_out"]), (2, {".py": 1, ".mmd": 1}, {".bin": 1}))
        self.assertEqual(shown["passages"], 2)
        self.assertEqual(shown["suggestion"]["root"], "..")
        self.assertFalse((area / "vector_manifest.json").exists())
        self.assertEqual(run("--start", "../src", "--apply").returncode, 0)
        self.assertEqual(json.loads(run().stdout)["files"], 2)
        self.assertIn("exists", run("--start", "../src", "--apply").stderr)
        self.assertEqual(FilePreparer({"manifest": "vector_manifest.json"}, area, "p").stamps().keys(),
                         {"src/deep/a.py", "src/flow.mmd"})

    def test_a_manifest_cannot_leave_the_repository(self) -> None:
        """Refuse another project, with or without a repository."""
        area = self.root / "repo/area"
        area.mkdir(parents=True)
        (self.root / "other").mkdir()
        path = area / "vector_manifest.json"
        for repository in (False, True):
            if repository:
                subprocess.run(["git", "init", "-q", str(self.root / "repo")], check=True)
            for data in ({"root": "../..", "include": ["other/"]}, {"include": ["../../other/"]}):
                path.write_text(json.dumps(data))
                with self.assertRaisesRegex(ValueError, "same Git repository|outside"):
                    load_manifest(path, area)
        path.write_text(json.dumps({"root": "..", "include": ["area/"]}))
        self.assertEqual(load_manifest(path, area).project_root, self.root / "repo")

    def test_top_level_python_code_is_searchable(self) -> None:
        """Keep constants and comments, which belong to no function, and name a diagram in words."""
        path = self.root / "c.py"
        path.write_text('"""About."""\nLIMIT = 7\n\n# Explains f.\n@cache\ndef f():\n    return LIMIT\n')
        text = read_file(path)
        self.assertIn("LIMIT = 7", text)
        self.assertIn("# Explains f.\n@cache", text)
        self.assertEqual((text.count("About."), text.count("return LIMIT")), (1, 1))
        diagram = self.root / "order-flow.mmd"
        diagram.write_text("graph LR")
        self.assertIn("Diagram: order flow", read_file(diagram))

    def test_registry_refuses_unknown_names(self) -> None:
        """Name the choices."""
        with self.assertRaisesRegex(ValueError, "Choose one of a, b"):
            build({"b": ("", ""), "a": ("", "")}, "c", "store")


if __name__ == "__main__":
    unittest.main()
