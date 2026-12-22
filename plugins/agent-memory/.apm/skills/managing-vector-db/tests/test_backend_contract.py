"""Purpose: Run one scenario through the same commands for every input, embedding library and store.

Key Input Dependencies: requirements-chroma.txt. Set VECTOR_TESTS_REQUIRE_ALL=1 to fail, not skip, without Chroma.
"""
import dataclasses
import importlib.util
import itertools
import json
import os
import unittest
from collections.abc import Callable
from unittest.mock import patch

from support import MODEL, OTHER_MODEL, STORES, FakeModel, Project, cosine

import audit_vector
import cleanup
import ingest
import query
import vector
import vector_consistency_check
from backend import open_backend
from constants import COLLECTION, FASTEMBED, FILES, RECORDS, RELATIONAL, SENTENCE_TRANSFORMERS, SNAPSHOT
from vector_types import Hit

A, B = "Inspections are due every spring.", "Invoices are paid within thirty days."
TEXTS = {"a": A, "b": B, "sub/c": "Spring inspections cover the roof and the drains."}
QUERY = "when are inspections due"
EXACT = 0.0001


def every_combination(test: Callable) -> Callable:
    """Run a test for all 2 inputs x 2 libraries x 3 stores."""
    def run(self: "Contract") -> None:
        """Start a new project for each combination."""
        for source, provider, store in itertools.product((FILES, RECORDS), (FASTEMBED, SENTENCE_TRANSFORMERS), STORES):
            with self.subTest(source=source, provider=provider, store=store):
                if store == COLLECTION and not importlib.util.find_spec("chromadb"):
                    self.assertFalse(os.environ.get("VECTOR_TESTS_REQUIRE_ALL"), "Chroma is not installed")
                    self.skipTest("Chroma is not installed")
                FakeModel.seen, FakeModel.broken, self.missing_model = [], False, False
                self.start(source, provider, store)
                self.write(TEXTS)
                test(self)
    run.__doc__, run.__name__ = test.__doc__, test.__name__
    return run


class Contract(Project):
    """Callers cannot tell which parts a profile uses."""

    def api(self, mode: str, *args: str, code: int = 0) -> dict:
        """Run vector.py and read its JSON."""
        out = self.call(vector, mode, "--profile", "p", *args, code=code)
        return json.loads(out) if out else {}

    def search(self, text: str = QUERY, *args: str) -> dict:
        """Search and return the result."""
        return self.api("query", "--text", text, *args)

    def sources(self, text: str = QUERY) -> list[str]:
        """Return the sources of the hits."""
        return [hit["source"] for hit in self.search(text)["hits"]]

    def names(self, *keys: str) -> list[str]:
        """Return source names."""
        return [self.name(key) for key in keys]

    def state(self) -> str:
        """Return the profile's state."""
        return self.api("status")["profiles"]["p"]["state"]

    @every_combination
    def test_previews_until_applied(self) -> None:
        """No command writes without --apply."""
        before = sorted(self.root.rglob("*"))
        for module, args in ((ingest, ()), (ingest, ("--rebuild",)), (vector, ("sync", "--profile", "p")), (cleanup, ())):
            self.call(module, *args)
            self.assertEqual([p for p in sorted(self.root.rglob("*")) if "chroma" not in str(p) and p.name not in ("search-index", "p")], before)
        preview = self.api("sync")
        self.assertEqual((preview["added"], preview["applied"]), (self.names("a", "b", "sub/c"), False))
        self.assertEqual(self.state(), "not built")
        result = json.loads(self.call(ingest, "--apply"))
        self.assertEqual((result["added"], result["applied"]), (self.names("a", "b", "sub/c"), True))
        self.assertEqual(self.state(), "ready")
        self.assertFalse(json.loads(self.call(ingest, "--apply"))["applied"])

    @every_combination
    def test_hits_have_one_shape_and_direction(self) -> None:
        """Similarity is the calculated cosine, best first, whatever the store returns."""
        self.api("sync", "--apply")
        result = self.search()
        self.assertEqual((result["complete"], result["stale_sources"], result["missing_sources"]), (True, [], []))
        fields = {field.name for field in dataclasses.fields(Hit)}
        for hit in result["hits"]:
            self.assertEqual(hit.keys(), fields)
            text = {self.name(key): value for key, value in TEXTS.items()}[hit["source"]]
            self.assertEqual(hit["text"], text)
            self.assertAlmostEqual(hit["similarity"], cosine("search_query: " + QUERY, "search_document: " + text), delta=EXACT)
        scores = [hit["similarity"] for hit in result["hits"]]
        self.assertEqual((len(scores), scores), (3, sorted(scores, reverse=True)))
        self.assertEqual(result["hits"][0]["source"], self.name("a"))
        self.assertTrue(all(text.startswith(("search_document: ", "search_query: ")) for text in FakeModel.seen))
        ids = {hit["source"]: hit["id"] for hit in result["hits"]}
        self.api("sync", "--rebuild", "--apply")
        self.assertEqual({hit["source"]: hit["id"] for hit in self.search()["hits"]}, ids)

    @every_combination
    def test_readable_output_is_stable(self) -> None:
        """Other skills read these lines."""
        self.call(ingest, "--apply")
        out = self.call(query, B, "--limit", "1")
        self.assertIn(f"\nSource: {self.name('b')}\n", out)
        self.assertTrue(out.startswith("Status: complete\n"))
        self.assertIn("Stable: 3/3", self.call(vector_consistency_check))
        self.assertIn("Stable: 1/1", self.call(vector_consistency_check, "--only", "docs/sub"))
        self.write({**TEXTS, "a": "Something else is written here now."})
        self.assertIn("Changed since:      1", self.call(audit_vector))
        self.assertTrue(self.call(query, B).startswith("Status: partial (1 stale, 0 missing)\n"))

    @every_combination
    def test_limit_counts_distinct_passages(self) -> None:
        """Asking for two gives two, and never more than exist."""
        self.api("sync", "--apply")
        self.assertEqual([len(self.search(QUERY, "--limit", n)["hits"]) for n in ("1", "2", "9")], [1, 2, 3])

    @every_combination
    def test_out_of_date_sources_are_left_out_and_reported(self) -> None:
        """Changed, deleted, excluded and new input never gives an old or silent answer."""
        self.api("sync", "--apply")
        self.write({"a": "Inspections are now due every autumn.", "b": B, "d": "Inspections of lifts are due."})
        result = self.search()
        self.assertEqual([hit["source"] for hit in result["hits"]], self.names("b"))
        self.assertEqual((result["complete"], result["stale_sources"], result["missing_sources"]),
                         (False, self.names("a", "sub/c"), self.names("d")))
        self.assertEqual(self.state(), "out of date")
        self.assertEqual(self.api("query", "--text", QUERY, "--strict", code=1), {})
        self.call(query, QUERY, "--strict", code=3)
        self.assertIn("2 stale, 1 missing", self.errors)

    @every_combination
    def test_one_sync_adds_changes_and_removes(self) -> None:
        """Only edited input is embedded again."""
        self.api("sync", "--apply")
        FakeModel.seen = []
        self.write({"a": "Inspections are now due every autumn.", "b": B, "d": "Lifts."})
        result = self.api("sync", "--apply")
        self.assertEqual((result["added"], result["changed"], result["removed"]),
                         (self.names("d"), self.names("a"), self.names("sub/c")))
        self.assertEqual(sorted(FakeModel.seen), ["search_document: Inspections are now due every autumn.",
                                                  "search_document: Lifts."])
        self.assertEqual((self.state(), sorted(self.sources())), ("ready", self.names("a", "b", "d")))

    @every_combination
    def test_scope_limits_changes_and_removals(self) -> None:
        """--only touches nothing outside its path, even when the names begin alike."""
        texts = {**TEXTS, "sub/e": "Drains are inspected.", "subway/f": "Trains are inspected."}
        self.write(texts)
        self.api("sync", "--apply")
        self.write({"b": B, "sub/c": "The roof is inspected twice."})
        for command in ((cleanup, "--only", "docs/sub"), (ingest, "--only", "docs/sub/")):
            self.call(*command, "--apply")
        audit = self.api("audit")
        self.assertEqual((audit["removed"], audit["changed"], audit["missing"]), (self.names("a", "subway/f"), [], []))
        self.assertEqual(set(open_backend("p").store.state()), set(self.names("a", "b", "sub/c", "subway/f")))
        self.call(ingest, "--only", "docs/a.md", "--apply")
        self.assertEqual(self.api("audit")["removed"], self.names("subway/f"))
        self.call(ingest, "--only", "../outside", code=1)
        self.call(ingest, "--only", "docs/typo", code=1)

    @every_combination
    def test_cleanup_only_removes_and_needs_no_model(self) -> None:
        """Preview lists, apply deletes, and nothing is embedded."""
        self.api("sync", "--apply")
        self.write({"a": A, "b": "Edited but not synced."})
        FakeModel.seen, self.missing_model = [], True
        self.assertIn(f"[WOULD REMOVE] {self.name('sub/c')}", self.call(cleanup))
        self.assertEqual(self.api("audit")["removed"], self.names("sub/c"))
        self.assertIn(f"[REMOVED] {self.name('sub/c')}", self.call(cleanup, "--apply"))
        audit = self.api("audit")
        self.assertEqual((audit["removed"], audit["changed"], FakeModel.seen), ([], self.names("b"), []))

    @every_combination
    def test_bad_input_cannot_empty_an_index(self) -> None:
        """An empty selection is refused."""
        self.api("sync", "--apply")
        self.write({})
        for args in ((), ("--rebuild",)):
            self.call(ingest, *args, "--apply", code=1)
        self.write(TEXTS)
        self.assertEqual((self.state(), len(self.sources())), ("ready", 3))

    @every_combination
    def test_changed_model_is_a_mismatch_until_rebuilt(self) -> None:
        """Vectors from two models are never compared or mixed."""
        self.api("sync", "--apply")
        self.settings["embedder"]["model"] = OTHER_MODEL
        self.save()
        status = self.api("status")["profiles"]["p"]
        self.assertEqual(status["state"], "fingerprint mismatch")
        self.assertLessEqual({"embedder.model", "embedder.revision", "embedder.dimensions"}, set(status["mismatch"]))
        FakeModel.seen = []
        result = self.search()
        self.assertEqual((result["hits"], result["complete"], result["stale_sources"], FakeModel.seen),
                         ([], False, self.names("a", "b", "sub/c"), []))
        self.call(query, QUERY, "--strict", code=3)
        self.call(ingest, "--apply", code=1)
        self.assertIn("--rebuild", self.errors)
        self.api("sync", "--rebuild", "--apply")
        self.assertEqual((self.state(), len(self.sources())), ("ready", 3))
        self.assertEqual(open_backend("p").store.meta()["fingerprint"]["embedder"]["model"], OTHER_MODEL)

    @every_combination
    def test_missing_model_changes_nothing(self) -> None:
        """Nothing is downloaded or lost without permission."""
        self.missing_model = True
        self.assertEqual(self.state(), "missing model")
        self.call(ingest, "--apply", code=1)
        self.assertIn("--download-model", self.errors)
        self.api("sync", "--apply", "--download-model")
        self.missing_model = False
        self.assertEqual(self.state(), "ready")
        self.missing_model = True
        self.call(ingest, "--rebuild", "--apply", code=1)
        self.missing_model = False
        self.assertEqual((self.state(), len(self.sources())), ("ready", 3))

    @every_combination
    def test_failed_rebuild_keeps_the_old_index(self) -> None:
        """Whatever step fails, the active index still answers and nothing new is left."""
        self.api("sync", "--apply")
        cls, index = type(open_backend("p").store), type(open_backend("p"))
        before = (open_backend("p").store.pointer(), self.files())
        for owner, step in ((cls, "create"), (FakeModel, "embed"), (cls, "write"), (index, "_verify"), (cls, "_point_to")):
            with self.subTest(step=step):
                with patch.object(owner, step, side_effect=RuntimeError(f"{step} failed")):
                    self.call(ingest, "--rebuild", "--apply", code=1)
                self.assertEqual((open_backend("p").store.pointer(), self.files()), before)
                self.assertEqual((self.state(), len(self.sources())), ("ready", 3))

    def files(self) -> list[str]:
        """List the versions on disk."""
        store = open_backend("p").store
        extra = [item.name for item in store.client.list_collections()] if store.kind == COLLECTION else []
        folder = store.location if store.kind == COLLECTION else store.location.parent
        return sorted(extra + [p.name for p in folder.iterdir() if p.name.startswith("p")])

    @every_combination
    def test_failed_sync_is_repaired_by_the_next(self) -> None:
        """A failure is reported, old text is not served, and a rerun finishes the work."""
        self.api("sync", "--apply")
        self.write({**TEXTS, "a": "Inspections are now due every autumn."})
        FakeModel.broken = True
        self.assertEqual(self.api("sync", "--apply", code=1)["failed"], self.names("a"))
        FakeModel.broken = False
        self.assertNotIn(self.name("a"), self.sources())
        self.assertEqual(self.api("sync", "--apply")["changed"], self.names("a"))
        self.assertEqual((self.state(), len(self.sources())), ("ready", 3))

    @every_combination
    def test_rollback_returns_to_the_previous_index(self) -> None:
        """One previous version is kept, named and usable."""
        self.api("sync", "--apply")
        self.call(vector, "rollback", "--profile", "p", code=1)
        first = self.api("status")["profiles"]["p"]["active"]
        rebuilt = self.api("sync", "--rebuild", "--apply")
        self.assertEqual(rebuilt["previous"], first)
        self.assertFalse(self.api("rollback")["applied"])
        self.assertEqual(self.api("rollback", "--apply")["to"], first)
        self.assertEqual((self.state(), len(self.sources())), ("ready", 3))
        self.api("rollback", "--apply")
        self.assertEqual(self.api("sync", "--rebuild", "--apply")["previous"], rebuilt["active"])
        self.assertNotIn(first.rsplit("/", 1)[-1], self.files())


class Differences(Project):
    """Rules that belong to one kind of input, still the same on every store."""

    def each_store(self, source: str, **extra: object) -> object:
        """Yield each installed store with a synced index."""
        for store in STORES:
            if store != COLLECTION or importlib.util.find_spec("chromadb"):
                with self.subTest(store=store):
                    self.start(source, FASTEMBED, store, **extra)
                    self.write(TEXTS)
                    self.call(ingest, "--apply")
                    yield store

    def test_newly_excluded_files_disappear(self) -> None:
        """Changing the manifest needs only a sync, and hides a file at once."""
        for _ in self.each_store(FILES):
            self.select(exclude=("a.md",))
            result = open_backend("p").search(QUERY, 5)
            self.assertEqual((result.stale_sources, result.complete), ([self.name("a")], False))
            self.assertNotIn(self.name("a"), [hit.source for hit in result.hits])
            self.assertEqual(open_backend("p").audit().state, "out of date")
            FakeModel.seen = []
            self.call(ingest, "--apply")
            self.assertEqual((open_backend("p").audit().state, FakeModel.seen), ("ready", []))

    def test_touched_file_is_not_embedded_again(self) -> None:
        """A new modified time alone is not a change."""
        for _ in self.each_store(FILES):
            os.utime(self.root / "docs/a.md", (5, 5))
            FakeModel.seen = []
            self.assertTrue(open_backend("p").search(QUERY, 5).complete)
            result = json.loads(self.call(ingest, "--apply"))
            self.assertEqual((result["changed"], len(FakeModel.seen)), ([], 1))
            self.assertEqual(open_backend("p").compare().touched, [])

    def test_missing_folder_is_refused(self) -> None:
        """A misspelled folder cannot remove the files it used to hold."""
        for _ in self.each_store(FILES):
            self.select(include=("docs/", "typo/"))
            for module, args in ((ingest, ()), (ingest, ("--rebuild",)), (cleanup, ())):
                self.call(module, *args, "--apply", code=1)
            self.assertEqual(len(open_backend("p").store.state()), 3)

    def test_unreadable_file_keeps_its_passages(self) -> None:
        """A read error is not a deletion."""
        for _ in self.each_store(FILES):
            self.write({**TEXTS, "a": "Changed text."})
            with patch("preparers.read_file", side_effect=PermissionError("locked")):
                self.assertEqual(json.loads(self.call(ingest, "--apply", code=1))["failed"], [self.name("a")])
            self.assertIn(self.name("a"), open_backend("p").store.state())

    def test_blank_file_does_not_stay_missing(self) -> None:
        """An empty file must not make every answer incomplete."""
        for _ in self.each_store(FILES):
            self.write({**TEXTS, "blank": ""})
            self.call(ingest, "--apply")
            self.assertEqual(open_backend("p").audit().state, "ready")

    def test_long_file_is_shown_with_its_context(self) -> None:
        """Search passages are small, readers see the larger passage once, and the limit still fills."""
        for _ in self.each_store(FILES):
            self.write({"a": "\n\n".join(f"Paragraph {n} about topic{n}. " + "filler words here " * 20 for n in range(40)), "b": B})
            self.call(ingest, "--apply")
            hits = open_backend("p").search("topic7 filler words", 5).hits
            self.assertEqual(len({hit.text for hit in hits}), 5)
            self.assertIn("topic7.", hits[0].text)
            self.assertGreater(len(hits[0].text), 400)

    def test_group_filter(self) -> None:
        """Only that group is searched."""
        for _ in self.each_store(RECORDS):
            hits = open_backend("p").search(QUERY, 5, group="b").hits
            self.assertEqual([hit.source for hit in hits], [self.name("b")])

    def test_text_can_stay_out_of_a_record_index(self) -> None:
        """Hits are the same with and without stored text, and the text is not on disk."""
        for _ in self.each_store(RECORDS):
            kept = open_backend("p").search(QUERY, 5).hits
            for keep in (True, False):
                self.settings["store"]["store_text"] = keep
                self.save()
                self.call(ingest, "--rebuild", "--apply")
                self.call(ingest, "--rebuild", "--apply")
                blob = b"".join(p.read_bytes() for p in (self.root / "search-index").rglob("*") if p.is_file())
                if keep or STORES[self.settings["store"]["kind"]] != STORES[COLLECTION]:
                    self.assertEqual(b"Invoices are paid" in blob, keep)
            self.assertEqual([(h.id, h.text) for h in open_backend("p").search(QUERY, 5).hits], [(h.id, h.text) for h in kept])

    def test_text_cannot_be_left_out_for_files(self) -> None:
        """Files need stored text."""
        self.start(FILES, FASTEMBED, RELATIONAL, store_text=False)
        self.write(TEXTS)
        self.call(ingest, code=1)
        self.assertIn("store_text", self.errors)

    def test_removed_options_name_their_replacement(self) -> None:
        """An old command stops with advice instead of doing something else."""
        self.start(FILES, FASTEMBED, SNAPSHOT)
        for option in ("--full", "--since=24", "--file", "--folder"):
            self.call(ingest, option, code=2)
            self.assertIn("was removed. Use", self.errors)

    def test_commands_never_name_a_part(self) -> None:
        """Only the registry knows which parts exist."""
        scripts = os.path.dirname(vector.__file__)
        for name in ("ingest", "query", "cleanup", "audit_vector", "vector", "vector_consistency_check", "index"):
            with open(f"{scripts}/{name}.py", encoding="utf-8") as stream:
                text = stream.read().lower()
            for word in ("chroma", "sqlite", "npz", "fastembed", "store_exact"):
                self.assertNotIn(word, text, name)

    def test_model_name_is_part_of_the_vectors(self) -> None:
        """The two test models really differ."""
        self.assertNotEqual(MODEL, OTHER_MODEL)


if __name__ == "__main__":
    unittest.main()
